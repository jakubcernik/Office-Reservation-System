# Office Reservation System

A Django web application for booking office desks and parking spots by the day.

## Contents

- [What it does](#what-it-does)
- [Documentation](#documentation)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Scheduled jobs](#scheduled-jobs)
- [Tests](#tests)
- [Project layout](#project-layout)
- [Course deliverables](#course-deliverables)

## What it does

- Shows free desks and parking spots for a day, as a list and as a floor plan.
- Books a resource with one click. Some resources need approval by an office manager.
- Lets the owner cancel a reservation and check in on the day.
- Releases desks nobody checked in to by 10:00.
- Attempts an e-mail notification for each reservation change when the owner has an e-mail address; delivery depends on mail configuration.

Main rules: one user per resource and day, one desk per user and day, parking only with a desk.

## Documentation

| Document | Read it when you want to know |
| --- | --- |
| [Specification](docs/specification.md) | what the system must do: operations, states, rules |
| [Architecture](docs/architecture.md) | how it is built and why |
| [Detailed design](docs/detailed-design.md) | how confirming a reservation works inside |
| [Evidence](docs/evidence.md) | what was tested and measured |
| [Risks and plan](docs/risks.md) | what can go wrong and what is still open |
| [C08 change card](docs/intent-and-change.md) | why the booking horizon changed and what it affects |
| [Change and validation evidence (C08–C12)](docs/evidence-and-evolution.md) | baseline, CI/release decision, operational checks, and C12 results |
| [C11 validation plan](docs/c11-validation-plan.md) and [participant cards](docs/c11-participant-materials.md) | the four prepared methods and handout-only prompts |
| Assessments: [of our project](docs/assessments/c06-our-project-by-edugrid.md), [written by us](docs/assessments/c06-rent-a-partner-by-us.md) | what the C06 peer reviews found |

The same documents as a web page: open `docs/index.html` through a web server, for example `python -m http.server` in the repository root and then `http://127.0.0.1:8000/docs/`. The page loads its Markdown renderer from jsDelivr, so internet access is needed to render the documents.

## Requirements

- Python 3.12 or 3.13. On Python 3.14 Django 5.1 cannot render templates.
- Nothing else for local use. PostgreSQL is optional.

## Quick start

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo_data
python manage.py createsuperuser
python manage.py runserver
```

Windows:

```powershell
.\scripts\first-run.ps1    # first time: venv, packages, migrations, optional superuser
.\.venv\Scripts\python.exe manage.py seed_demo_data
.\scripts\run.ps1          # every next start
```

Open `http://127.0.0.1:8000/`. Admin is at `/admin/`.

`seed_demo_data` creates 12 desks, 6 parking spots and two resources that need approval (`VED-01`, `P-VIP`). Add `--demo-user <username>` to create sample reservations for an existing user.

## Configuration

Settings come from environment variables or from a git-ignored `.env` file in the project root. All are optional.

| Variable | Meaning | Default |
| --- | --- | --- |
| `DATABASE_URL` | PostgreSQL connection string, for example Supabase | local `db.sqlite3` |
| `DJANGO_USE_SQLITE` | `true` forces SQLite even when `DATABASE_URL` is set | `false` |
| `DJANGO_SECRET_KEY` | secret key | insecure development key |
| `DJANGO_DEBUG` | `true` or `false` | `true` |
| `DJANGO_ALLOWED_HOSTS` | host names separated by commas | empty |
| `EMAIL_HOST` | SMTP server. When empty, e-mails are printed to the console. | empty |
| `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` | SMTP details | `587`, empty, empty, `true` |
| `DEFAULT_FROM_EMAIL` | sender address | `office-reservations@localhost` |
| `TEST_DATABASE_URL` | PostgreSQL server for tests, see [Tests](#tests) | SQLite |
| `BOOKING_HORIZON_DAYS` | maximum days ahead that a new reservation or draft may be created/confirmed | `14` |

### Supabase

1. Create a project on [supabase.com](https://supabase.com).
2. Copy **Project Settings → Database → Connection string → URI** into `.env` as `DATABASE_URL`.
3. Run `python manage.py migrate`, then `createsuperuser` and optionally `seed_demo_data`.

Things that go wrong:

- Replace the whole `[YOUR-PASSWORD]` placeholder, brackets included.
- Characters such as `@ # : / [ ]` in the password must be percent-encoded in the URL.
- Use the **session pooler** string (host `*.pooler.supabase.com`, port `5432`).

To see which database is in use:

```bash
python manage.py shell -c "from django.db import connection; print(connection.vendor, connection.settings_dict['HOST'])"
```

## Scheduled jobs

One command does all time-driven work:

```bash
python manage.py run_scheduled_jobs
```

| Job | Effect |
| --- | --- |
| Expire requests | approval requests and drafts whose day is over become `EXPIRED` |
| Release no-shows | from 10:00, today's desks without check-in become `NO_SHOW`, with the same user's parking |
| Complete past days | used reservations of past days become `COMPLETED` |
| Retry e-mails | e-mails that failed are sent again, 5 attempts in total |

The state-maintenance jobs can be rerun; each invocation also retries queued e-mails once. A failed message stops after 5 total send attempts, so do not run the command in a tight loop to monitor mail failures. Schedule it after midnight and at 10:00 (server time zone Europe/Prague):

```cron
5 0 * * *  cd /path/to/project && .venv/bin/python manage.py run_scheduled_jobs >> jobs.log 2>&1
0 10 * * * cd /path/to/project && .venv/bin/python manage.py run_scheduled_jobs >> jobs.log 2>&1
```

Without cron nothing expires and no desk is released. Nothing breaks: a reservation whose day is over cannot be approved, confirmed or cancelled either way.

## Tests

```bash
python manage.py test
```

The default run uses SQLite and skips the two concurrency tests. To run everything on PostgreSQL, point `TEST_DATABASE_URL` to a server of your own. The test runner creates and drops its own `test_...` database there. Never use the shared Supabase database.

```bash
docker run -d --rm --name ors-pg -e POSTGRES_HOST_AUTH_METHOD=trust -p 127.0.0.1:54329:5432 postgres:16
TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:54329/postgres python manage.py test
docker stop ors-pg
```

Results are recorded in [Evidence](docs/evidence.md).

### Release verification

The locked dependency set and one-command release check use Python 3.13.2.
Windows (after creating `.venv` with `scripts\first-run.ps1`):

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe scripts\verify_release.py
```

macOS / Linux:

```bash
.venv/bin/python -m pip install -r requirements-lock.txt
.venv/bin/python scripts/verify_release.py
```

The script runs Django system checks, verifies there are no uncommitted model migrations, executes the full test suite against its isolated SQLite test database, migrates a separate temporary SQLite database, starts the real Django HTTP server, and requests `/`. The temporary smoke database is removed afterwards. It does not use `.env`, a shared database, credentials, or SMTP. GitHub Actions runs the same script on pushes and pull requests (`.github/workflows/ci.yml`); see the [C09 release record](docs/evidence-and-evolution.md#c09--integration-ci-and-release-record) for the observed local result and the limits of the current CI evidence.

## Project layout

```
reservations/
├── controllers/     request handlers and forms
├── services/        every reservation state change, rules, read queries
├── integrations/    e-mail delivery and retry
├── models/          Resource, Reservation, FailedNotification
├── templates/       pages
├── management/      commands: seed_demo_data, run_scheduled_jobs
└── tests/
office_reservation_system/   Django settings and URLs
docs/                        documentation and its web page
scripts/                     Windows helper scripts
```

A layer imports only the layers below it. Three architecture rules are checked by `reservations/tests/test_architecture.py`; see [Architecture](docs/architecture.md#3-layers-and-rules).

## Course deliverables

The project is coursework for SWI. Where each part lives:

| Course step | Location |
| --- | --- |
| C01 Project frame | [Specification, section 1](docs/specification.md#1-project-frame) |
| C02 Specification and approval change | [Specification](docs/specification.md) |
| C03 Architecture | [Architecture](docs/architecture.md) |
| C04 Quality and measurement | [Evidence, section 3](docs/evidence.md#3-concurrency-measurement) |
| C05 Detailed design | [Detailed design](docs/detailed-design.md), [Evidence, section 4](docs/evidence.md#4-detailed-design-verification) |
| C06 Assessment | [of our project](docs/assessments/c06-our-project-by-edugrid.md), [written by us](docs/assessments/c06-rent-a-partner-by-us.md), [Evidence, section 7](docs/evidence.md#7-findings-and-what-we-did) |
| C07 Risks | [Risks and plan](docs/risks.md) |
| C08 Controlled change | [Change card](docs/intent-and-change.md), [baseline and verification evidence](docs/evidence-and-evolution.md) |
| C08 Status report | `docs/ORS_C08_Project_Status.pptx` (Czech, state on 1 Nov 2026) |
| C09 Integration and release verification | [Release verification instructions](#release-verification), [CI and release evidence](docs/evidence-and-evolution.md#c09--integration-ci-and-release-record) |
| C10 Operational scenarios | [Operational evidence](docs/evidence-and-evolution.md#c10--local-operational-scenarios) |
| C11 Validation preparation | [Internal plan](docs/c11-validation-plan.md), [participant materials](docs/c11-participant-materials.md) |
| C12 Validation | [Method A results and limitations](docs/evidence-and-evolution.md#c12--observed-user-tasks-method-a) |
| CP1 walking skeleton | `POST /reservations`, `reservations/tests/test_walking_skeleton.py` |

Assignment and templates from the course: `docs/SWI_C07_C08_Assignment_CZ_EN_FINAL.html`, `docs/SWI_C08_Project_Status_NEW_CLEAN.pptx`.

Git tags `v0.2`, `c03`, `c05`, `c06`, `c08` mark the state handed in at each step. The original Czech documents are in tag `c08`.
