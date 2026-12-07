# DSU Policy Lab simulation (personal demo build)

A web app where you respond to a political or cyber crisis, round by round.
Each round you write your move, then see what a hawkish and a dovish AI agent
did and how a grader scored all three of you. At the end you get your results
and a PDF report.

Live demo: https://mountainbluebells.com/AISLURMproject/

## Where this came from

This is my own copy of a team project for CSC 470 (Software Engineering) at
Dakota State University, for the DSU Policy Lab. I copied the team's app as it
stood on 2026-12-01 (team commit `5f420c3`) and finished it on my own so there
is a version anyone can try. It is not the team's official version.

Credit for what I started from:

- **Johnathan McPherson**: every page design and its CSS, the page scripts,
  and the magic-link sign-in (`accounts/magic_links.py`, the sign-in tests).
- **Sandesh Dhakal**: serving the pages with Django and the status API.
- **Charleigh Roberts** (me): the test environment (`tests/support`, the
  Django test runner setup).
- The course's deployment tooling by the instructor is not included here.

What I added in this copy: the whole simulation (`simulation/`), the scenario
picker, the results page and PDF report, the admin site, guest, Google and
developer sign-in, running without Docker, and the tests for all of it.

## Pages I added

John designed the look of the sign-in, round, scores and results pages. On the
team's version those three simulation pages were mockups with placeholder
text. This table shows what I built or changed.

| Address | Page | What I did |
| --- | --- | --- |
| `/scenarios` | Choose a scenario | **New page.** Pick a scenario and which agents to play against. |
| `/main` | Your move | Wired John's design to real data: the round, the scenario text, the move box, earlier rounds' scores. |
| `/main/submitted` | Round scores | Wired John's design to real data: your move, each agent's move, the grader's scores and feedback. Waits while agents are still working. |
| `/results` | Final results | Wired John's design to real data: averages, scores by round, the rubric breakdown. |
| `/results/report.pdf` | Report | **New.** The PDF download. |
| `/auth/dev-login` | Developer sign-in | **New page.** The passcode form. |
| `/cluster` | Job queue | **New page**, admins only. Live `sinfo`, `squeue` and `sacct` output. |
| `/admin/` | Admin site | **New.** Django's admin, set up for scenarios, rounds and runs. |
| `/` | Sign-in | Added the guest, Google and developer options to John's page. |

Behind the pages I also added four shared page parts (`pages/_head.html`,
`_header.html`, `_popups.html`, `_rail_history.html`) so the header, the
honest "demo build" label and the popups are written once.

## What is real and what is a stand-in

| Part | In this build |
| --- | --- |
| Pages, rounds, scores, results, report | Real |
| The AI agents' moves | **Prepared answers**, written ahead of time and stored with each scenario round. No AI runs. |
| The SLURM cluster | **A stand-in** (`fakeslurm/`). Each move is a real job submitted with `sbatch` and watched with `sacct`, but the "cluster" is this computer with two pretend GPUs, and the job returns the prepared answer. |
| The grader | **A set of rules** (`simulation/grader.py`). It counts whether a move names actions, timing, who is briefed, and what is held back. It cannot judge whether a move is wise. |
| Models on a real GPU cluster | **Not connected.** The app already talks to SLURM's commands, so pointing `SLURM_COMMAND` at a real cluster is the remaining step, plus a real model in `simulation/jobs/agent_move.py`. |

Every page says this under the header.

## Run it

Needs Python 3.13 or newer. No Docker.

```sh
python -m venv .venv
.venv\Scripts\activate          # Windows.  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # then set DJANGO_DEBUG=1 for a local run
python serve.py
```

Open http://127.0.0.1:8000 and press **Try the demo as a guest**.

`serve.py` reads `.env`, brings the database up to date (a SQLite file,
`db.sqlite3`), and serves the app with Waitress.

## The stand-in SLURM scheduler

SLURM is the program that hands out time on a shared GPU cluster: you submit a
job, it waits in a queue until a GPU is free, runs, and you ask how it went.
`fakeslurm/` copies that on one computer so the app's SLURM code has something
to talk to:

```sh
python -m fakeslurm sinfo                 # the one pretend node and its GPUs
python -m fakeslurm sbatch job.py         # "Submitted batch job 1001"
python -m fakeslurm squeue                # waiting (PD) and running (R) jobs
python -m fakeslurm sacct                 # every job from the last day
python -m fakeslurm scancel 1001
```

- Jobs are real, short processes started from a job script with `#SBATCH` lines.
- Only as many run at once as there are pretend GPUs (`FAKE_SLURM_GPUS`, 2 by
  default). The rest wait as `PENDING` and start by themselves when one frees up.
- It has no background service, so it uses no memory while idle. Its only
  storage is one small database file and the job logs in `slurm-spool/`, which
  are cleared after a day.

Set `AGENT_BACKEND=slurm` in `.env` to make every agent move a job. Admins then
get a **Cluster** link in the header showing `sinfo`, `squeue` and `sacct` live.

## Ways to sign in

Each is switched on in `.env` (see `.env.example`).

| Way in | Who it is for | Setting |
| --- | --- | --- |
| Guest | Anyone. One throwaway account per visitor, deleted after two days. | `DJANGO_GUEST_ACCESS=1` |
| Google | Anyone with a Google account. | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` |
| Developer | Me. A passcode opens one fixed admin account at `/auth/dev-login`. Ten wrong tries lock it for ten minutes. | `DJANGO_DEV_LOGIN_CODE` (12+ characters) |
| Magic link | DSU students (`@dsu.edu`, `@trojans.dsu.edu`). The team's original sign-in. Needs a mail server. | `DJANGO_MAGIC_LINKS=1` and the mail settings |
| Site handoff | Visitors already signed in to the site this app sits inside. | `SSO_SHARED_SECRET` |

Admins (the developer account, and Google addresses listed in
`DJANGO_ADMIN_EMAILS`) get an **Admin** link in the header. There they can add
and edit scenarios, rounds and the prepared answers, and see who has played.

## Tests

```sh
python manage.py test tests --settings tests.settings
```

164 tests: the team's sign-in tests, plus mine for the simulation, the
grader, each way of signing in, the stand-in SLURM scheduler, and running
under a folder of another site.

## Layout

```
app/          settings, routes, sign-in page view
accounts/     users and every way of signing in
simulation/   scenarios, runs, the agent back ends, the job script, the grader, the report
fakeslurm/    the stand-in SLURM scheduler
pages/        HTML templates; pages/assets has the CSS, scripts and logo
tests/        unit and integration tests
serve.py      starts the app
```
