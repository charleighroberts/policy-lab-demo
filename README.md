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
- The team also includes Abdul Muiz Shahid and Blen Asgedom. The course's
  deployment tooling by the instructor is not included here.

What I added in this copy: the whole simulation (`simulation/`), the scenario
picker, the results page and PDF report, the admin site, guest, Google and
developer sign-in, running without Docker, and the tests for all of it.

## What is real and what is a stand-in

| Part | In this build |
| --- | --- |
| Pages, rounds, scores, results, report | Real |
| The AI agents' moves | **Prepared answers**, written ahead of time and stored with each scenario round. No AI runs. |
| The grader | **A set of rules** (`simulation/grader.py`). It counts whether a move names actions, timing, who is briefed, and what is held back. It cannot judge whether a move is wise. |
| Models on a GPU cluster through SLURM | **Not written.** `simulation/agents.py` has the interface a real back end would fill in, and says what it would need. |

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

146 tests: the team's sign-in tests, plus mine for the simulation, the
grader, each way of signing in, and running under a folder of another site.

## Layout

```
app/          settings, routes, sign-in page view
accounts/     users and every way of signing in
simulation/   scenarios, runs, the agent back end, the grader, the report
pages/        HTML templates; pages/assets has the CSS, scripts and logo
tests/        unit and integration tests
serve.py      starts the app
```
