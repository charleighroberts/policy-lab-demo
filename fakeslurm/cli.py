"""The commands, with the options this project uses and SLURM's output layout."""
import argparse
import os
import sys
import time
from pathlib import Path

from fakeslurm import core

SHORT_STATE = {"PENDING": "PD", "RUNNING": "R", "COMPLETED": "CD", "FAILED": "F", "CANCELLED": "CA", "TIMEOUT": "TO"}


def clock(seconds):
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    return f"{hours:02}:{rest // 60:02}:{rest % 60:02}"


def elapsed(job):
    if job["start_time"] is None:
        return 0
    return (job["end_time"] or time.time()) - job["start_time"]


def stamp(value):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(value)) if value else "Unknown"


def id_list(text):
    try:
        return [int(part.split(".")[0]) for part in text.split(",") if part]
    except ValueError:
        raise SystemExit(f"error: Invalid job id: {text}")


# ---------- sbatch ----------

def sbatch_options():
    parser = argparse.ArgumentParser(prog="sbatch", add_help=False)
    parser.add_argument("-J", "--job-name")
    parser.add_argument("-o", "--output")
    parser.add_argument("-t", "--time")
    parser.add_argument("--gres")
    parser.add_argument("-D", "--chdir")
    parser.add_argument("--parsable", action="store_true")
    # Accepted and ignored, so real job scripts don't need editing: there is one node and one partition.
    for flag in ("-p", "--partition", "--mem", "-c", "--cpus-per-task", "-N", "--nodes", "-n", "--ntasks",
                 "-A", "--account", "--mail-user", "--mail-type", "-e", "--error", "--qos"):
        parser.add_argument(flag, dest="ignored")
    return parser


def sbatch(argv, out):
    parser = sbatch_options()
    options, rest = parser.parse_known_args(argv)
    if not rest:
        raise SystemExit("sbatch: error: a job script is required")
    script, script_args = rest[0], rest[1:]
    if not Path(script).is_file():
        raise SystemExit(f"sbatch: error: Unable to open file {script}")
    # Options on the command line win over #SBATCH lines in the script, as in SLURM.
    from_script, _ = parser.parse_known_args(core.script_directives(script))
    for name in ("job_name", "output", "time", "gres", "chdir"):
        if getattr(options, name) is None:
            setattr(options, name, getattr(from_script, name))

    job_id = core.submit(
        script, script_args,
        name=options.job_name or Path(script).name,
        output_pattern=options.output or "slurm-%j.out",
        gpus=core.parse_gres(options.gres) if options.gres else 0,
        time_limit=core.parse_time(options.time) if options.time else core.DEFAULT_TIME_LIMIT,
        workdir=options.chdir or os.getcwd(),
    )
    print(job_id if options.parsable else f"Submitted batch job {job_id}", file=out)
    return 0


# ---------- squeue ----------

def squeue(argv, out):
    parser = argparse.ArgumentParser(prog="squeue", add_help=False)
    parser.add_argument("-j", "--jobs", "--job")
    parser.add_argument("-h", "--noheader", action="store_true")
    parser.add_argument("-u", "--user")
    options = parser.parse_args(argv)
    rows = core.jobs(job_ids=id_list(options.jobs) if options.jobs else None, states=core.ACTIVE)
    layout = "{:>18} {:>9} {:>8} {:>8} {:>2} {:>10} {:>6} {}"
    if not options.noheader:
        print(layout.format("JOBID", "PARTITION", "NAME", "USER", "ST", "TIME", "NODES", "NODELIST(REASON)"), file=out)
    for job in rows:
        if options.user and job["user"] != options.user:
            continue
        where = core.NODE if job["state"] == "RUNNING" else "(Resources)"
        print(layout.format(job["id"], core.PARTITION, job["name"][:8], job["user"][:8], SHORT_STATE[job["state"]],
                            clock(elapsed(job))[3:] if elapsed(job) < 3600 else clock(elapsed(job)), 1, where), file=out)
    return 0


# ---------- sacct ----------

SACCT_FIELDS = {
    "jobid": ("JobID", 12, lambda job: str(job["id"])),
    "jobname": ("JobName", 10, lambda job: job["name"]),
    "partition": ("Partition", 10, lambda job: core.PARTITION),
    "user": ("User", 9, lambda job: job["user"]),
    "state": ("State", 10, lambda job: job["state"]),
    "exitcode": ("ExitCode", 8, lambda job: f"{job['exit_code'] or 0}:0"),
    "elapsed": ("Elapsed", 10, lambda job: clock(elapsed(job))),
    "start": ("Start", 19, lambda job: stamp(job["start_time"])),
    "end": ("End", 19, lambda job: stamp(job["end_time"])),
    "submit": ("Submit", 19, lambda job: stamp(job["submit_time"])),
}


def sacct(argv, out):
    parser = argparse.ArgumentParser(prog="sacct", add_help=False)
    parser.add_argument("-j", "--jobs")
    parser.add_argument("-n", "--noheader", action="store_true")
    parser.add_argument("-P", "--parsable2", action="store_true")
    parser.add_argument("-X", "--allocations", action="store_true")  # this stand-in has no job steps anyway
    parser.add_argument("-o", "--format", default="JobID,JobName,Partition,State,ExitCode")
    options = parser.parse_args(argv)
    fields = []
    for name in options.format.split(","):
        key = name.split("%")[0].strip().lower()
        if key not in SACCT_FIELDS:
            raise SystemExit(f"sacct: error: Invalid field requested: \"{name}\"")
        fields.append(SACCT_FIELDS[key])
    rows = core.jobs(job_ids=id_list(options.jobs) if options.jobs else None)
    if options.parsable2:
        if not options.noheader:
            print("|".join(title for title, _, _ in fields), file=out)
        for job in rows:
            print("|".join(value(job) for _, _, value in fields), file=out)
    else:
        if not options.noheader:
            print(" ".join(f"{title:>{width}}" for title, width, _ in fields), file=out)
            print(" ".join("-" * width for _, width, _ in fields), file=out)
        for job in rows:
            print(" ".join(f"{value(job)[:width]:>{width}}" for _, width, value in fields), file=out)
    return 0


# ---------- scancel, sinfo ----------

def scancel(argv, out):
    if not argv:
        raise SystemExit("scancel: error: No job identification provided")
    core.cancel([job_id for arg in argv for job_id in id_list(arg)])
    return 0


def sinfo(argv, out):
    used, total = core.gpus_in_use(), core.total_gpus()
    state = "idle" if used == 0 else "alloc" if used >= total else "mix"
    layout = "{:<10} {:<6} {:<11} {:<6} {:<6} {:<10} {}"
    print(layout.format("PARTITION", "AVAIL", "TIMELIMIT", "NODES", "STATE", "GRES", "NODELIST"), file=out)
    print(layout.format(core.PARTITION + "*", "up", "1:00:00", 1, state, f"gpu:{total}", core.NODE), file=out)
    return 0


COMMANDS = {"sbatch": sbatch, "squeue": squeue, "sacct": sacct, "scancel": scancel, "sinfo": sinfo}


def main(argv, out=None):
    out = out or sys.stdout
    if not argv or argv[0] in ("-h", "--help"):
        print("usage: python -m fakeslurm {sbatch|squeue|sacct|scancel|sinfo} [options]", file=out)
        return 0
    command, rest = argv[0], argv[1:]
    if command == "_run":  # used by the queue itself to run one job
        core.run_job(int(rest[0]))
        return 0
    if command not in COMMANDS:
        raise SystemExit(f"fakeslurm: unknown command {command!r}")
    return COMMANDS[command](rest, out)
