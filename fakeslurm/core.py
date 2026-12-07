"""A stand-in for the SLURM job scheduler, small enough to run on a laptop.

Real SLURM hands out time on a shared GPU cluster: you submit a job script
with `sbatch`, it waits in a queue until a GPU is free, runs, and you ask
`squeue` or `sacct` how it is doing. This copies that behaviour for one
pretend node with a few pretend GPUs:

- jobs are real processes on this computer, started from a job script;
- only as many run at once as there are pretend GPUs, the rest wait (PENDING);
- states and command output look like SLURM's.

There is no background service. The queue moves forward whenever any command
runs and whenever a job finishes, so it uses no memory while idle. Everything
it remembers is one small SQLite file in the spool folder.
"""
import json
import os
import shlex
import signal
import sqlite3
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

PARTITION = "gpu"
NODE = "fake-gpu01"
FIRST_JOB_ID = 1001
DEFAULT_TIME_LIMIT = 60 * 60
KEEP_FINISHED_SECONDS = 24 * 60 * 60
ACTIVE = ("PENDING", "RUNNING")

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    user TEXT NOT NULL,
    script TEXT NOT NULL,
    args TEXT NOT NULL,
    workdir TEXT NOT NULL,
    output TEXT NOT NULL,
    gpus INTEGER NOT NULL,
    time_limit INTEGER NOT NULL,
    state TEXT NOT NULL,
    submit_time REAL NOT NULL,
    start_time REAL,
    end_time REAL,
    exit_code INTEGER,
    pid INTEGER
);
"""


def home():
    """The spool folder: the job database and, by default, job output."""
    path = Path(os.environ.get("FAKESLURM_HOME") or Path(__file__).resolve().parent.parent / "slurm-spool")
    path.mkdir(parents=True, exist_ok=True)
    return path


def total_gpus():
    return max(1, int(os.environ.get("FAKESLURM_GPUS") or "2"))


def python_exe():
    """The interpreter for child processes. Under pythonw (no console) on
    Windows, use python.exe beside it so children have working output."""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and exe.with_name("python.exe").exists():
        return str(exe.with_name("python.exe"))
    return str(exe)


def quiet_flags():
    """Windows: don't flash a console window for each child process."""
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


@contextmanager
def database():
    """One exclusive transaction, so two commands can't both hand out the same GPU."""
    connection = sqlite3.connect(home() / "jobs.sqlite3", timeout=15, isolation_level=None)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(SCHEMA)
        connection.execute(
            "INSERT OR IGNORE INTO sqlite_sequence(name, seq) "
            "SELECT 'jobs', ? WHERE NOT EXISTS (SELECT 1 FROM sqlite_sequence WHERE name = 'jobs')",
            (FIRST_JOB_ID - 1,),
        )
        yield connection
        connection.execute("COMMIT")
    except BaseException:
        connection.execute("ROLLBACK")
        raise
    finally:
        connection.close()


# ---------- Reading a job script ----------

def parse_time(value):
    """SLURM time limits: MM, MM:SS, HH:MM:SS or D-HH:MM:SS. Returns seconds."""
    days, _, rest = value.rpartition("-")
    parts = [int(part) for part in rest.split(":")]
    if days:
        parts = (parts + [0, 0])[:3]
        hours, minutes, seconds = parts
    elif len(parts) == 1:
        hours, minutes, seconds = 0, parts[0], 0
    elif len(parts) == 2:
        hours, minutes, seconds = 0, parts[0], parts[1]
    else:
        hours, minutes, seconds = parts[:3]
    return int(days or 0) * 86400 + hours * 3600 + minutes * 60 + seconds


def parse_gres(value):
    """gpu, gpu:2 or gpu:a100:2. Returns how many GPUs."""
    parts = value.split(":")
    if parts[0] != "gpu":
        return 0
    return int(parts[-1]) if parts[-1].isdigit() else 1


def script_directives(script):
    """The `#SBATCH --option=value` lines at the top of a job script."""
    options = []
    for line in Path(script).read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("#SBATCH"):
            options += shlex.split(stripped[len("#SBATCH"):])
        elif stripped and not stripped.startswith("#"):
            break  # SLURM stops reading at the first line of real code
    return options


def interpreter_for(script):
    """Run Python job scripts with this Python. Anything else needs a shell."""
    first = Path(script).read_text(encoding="utf-8").splitlines()[:1]
    shebang = first[0] if first and first[0].startswith("#!") else ""
    if "python" in shebang or str(script).endswith(".py"):
        return [python_exe()]
    if os.name == "nt":
        raise SystemExit("sbatch: error: on Windows the stand-in only runs Python job scripts")
    return shlex.split(shebang[2:]) if shebang else ["/bin/sh"]


# ---------- The queue ----------

def submit(script, args, name, output_pattern, gpus, time_limit, workdir=None):
    """Put a job in the queue and return its number. In the output name,
    %j becomes the job number and %x the job name, as in SLURM."""
    if gpus > total_gpus():
        # Real SLURM rejects a request no node could ever satisfy.
        raise SystemExit("sbatch: error: Batch job submission failed: Requested node configuration is not available")
    workdir = Path(workdir or os.getcwd()).resolve()
    with database() as db:
        cursor = db.execute(
            "INSERT INTO jobs (name, user, script, args, workdir, output, gpus, time_limit, state, submit_time) "
            "VALUES (?, ?, ?, ?, ?, '', ?, ?, 'PENDING', ?)",
            (name, os.environ.get("USERNAME") or os.environ.get("USER") or "user", str(Path(script).resolve()),
             json.dumps(list(args)), str(workdir), gpus, time_limit, time.time()),
        )
        job_id = cursor.lastrowid
        output = Path(output_pattern.replace("%j", str(job_id)).replace("%x", name))
        if not output.is_absolute():
            output = workdir / output
        db.execute("UPDATE jobs SET output = ? WHERE id = ?", (str(output), job_id))
        advance(db)
    return job_id


def kill(pid):
    if not pid:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, **quiet_flags())
        else:
            os.kill(pid, signal.SIGKILL)
    except (OSError, ValueError):
        pass


def advance(db):
    """Move the queue forward: time out stuck jobs, start waiting ones, tidy old ones."""
    now = time.time()
    for job in db.execute("SELECT * FROM jobs WHERE state = 'RUNNING'").fetchall():
        # The runner enforces the limit itself; this catches a runner that died.
        if now - job["start_time"] > job["time_limit"] + 15:
            kill(job["pid"])
            db.execute("UPDATE jobs SET state = 'TIMEOUT', end_time = ?, exit_code = 1 WHERE id = ?", (now, job["id"]))

    free = total_gpus() - (db.execute("SELECT COALESCE(SUM(gpus), 0) FROM jobs WHERE state = 'RUNNING'").fetchone()[0])
    for job in db.execute("SELECT * FROM jobs WHERE state = 'PENDING' ORDER BY id").fetchall():
        if job["gpus"] > free:
            break  # first come, first served: later jobs don't jump the queue
        runner = subprocess.Popen(
            [python_exe(), "-m", "fakeslurm", "_run", str(job["id"])],
            cwd=str(Path(__file__).resolve().parent.parent),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env={**os.environ, "FAKESLURM_HOME": str(home())},
            **quiet_flags(),
        )
        db.execute("UPDATE jobs SET state = 'RUNNING', start_time = ?, pid = ? WHERE id = ?", (now, runner.pid, job["id"]))
        free -= job["gpus"]

    old = db.execute("SELECT id, output FROM jobs WHERE end_time IS NOT NULL AND end_time < ?",
                     (now - KEEP_FINISHED_SECONDS,)).fetchall()
    for job in old:
        Path(job["output"]).unlink(missing_ok=True)
        db.execute("DELETE FROM jobs WHERE id = ?", (job["id"],))


def run_job(job_id):
    """What a pretend GPU does: run the job script, write its output file, record how it ended."""
    with database() as db:
        job = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if job is None or job["state"] != "RUNNING":
        return
    output = Path(job["output"])
    output.parent.mkdir(parents=True, exist_ok=True)
    environment = {
        **os.environ,
        "SLURM_JOB_ID": str(job_id),
        "SLURM_JOB_NAME": job["name"],
        "SLURM_JOB_PARTITION": PARTITION,
        "SLURMD_NODENAME": NODE,
        "SLURM_SUBMIT_DIR": job["workdir"],
        "CUDA_VISIBLE_DEVICES": ",".join(str(n) for n in range(job["gpus"])),
        "PYTHONUNBUFFERED": "1",
    }
    state, exit_code = "FAILED", 1
    try:
        with open(output, "w", encoding="utf-8") as log:
            child = subprocess.Popen(
                interpreter_for(job["script"]) + [job["script"]] + json.loads(job["args"]),
                cwd=job["workdir"], env=environment, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                **quiet_flags(),
            )
            try:
                exit_code = child.wait(timeout=job["time_limit"])
                state = "COMPLETED" if exit_code == 0 else "FAILED"
            except subprocess.TimeoutExpired:
                kill(child.pid)
                child.wait()
                log.write(f"\nslurmstepd: error: *** JOB {job_id} CANCELLED DUE TO TIME LIMIT ***\n")
                state, exit_code = "TIMEOUT", 1
    except OSError as error:
        output.write_text(f"slurmstepd: error: could not run the job script: {error}\n", encoding="utf-8")
    with database() as db:
        # Only if nobody cancelled it meanwhile.
        db.execute("UPDATE jobs SET state = ?, exit_code = ?, end_time = ? WHERE id = ? AND state = 'RUNNING'",
                   (state, exit_code, time.time(), job_id))
        advance(db)  # a GPU just came free


def cancel(job_ids):
    with database() as db:
        for job_id in job_ids:
            job = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if job is None:
                print(f"scancel: error: Kill job error on job id {job_id}: Invalid job id specified", file=sys.stderr)
            elif job["state"] in ACTIVE:
                kill(job["pid"])
                db.execute("UPDATE jobs SET state = 'CANCELLED', end_time = ?, exit_code = 0 WHERE id = ?",
                           (time.time(), job_id))
        advance(db)


def jobs(job_ids=None, states=None):
    """Jobs as rows, oldest first, after moving the queue forward."""
    with database() as db:
        advance(db)
        rows = db.execute("SELECT * FROM jobs ORDER BY id").fetchall()
    return [
        row for row in rows
        if (not job_ids or row["id"] in job_ids) and (not states or row["state"] in states)
    ]


def gpus_in_use():
    return sum(row["gpus"] for row in jobs(states=("RUNNING",)))
