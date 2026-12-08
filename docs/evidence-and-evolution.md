# Change, release, and validation evidence (C08–C12)

This record separates the observed baseline from the post-change result. Expected outcomes are derived from the accepted rules, not copied from the program's output.

## 0. Frozen baseline

| Item | Observed value |
| --- | --- |
| Commit / branch | `2c8b9eb3accaef06c55f84f41351974a3464be1d` / `main` |
| Specification / schema | v0.4 / migrations through `reservations.0003_checkin_desk_guard_notifications` |
| Runtime | Python 3.13.2, Django 5.1.15 |
| Database | Isolated SQLite `:memory:` database; migrations applied in the same process; no shared or production data |
| Baseline test command | `.venv\Scripts\python.exe manage.py test` (94 tests, OK, 2 skipped); C08 page scenarios executed by `scripts/c08_baseline_check.py` |
| Baseline setup | `tc_alice`, `tc_bob`, active desks `A01` and `A02`; all reservations cover whole local dates. The script resets only its database. |

The exact commit and runtime were read before the change. The baseline C08 script ran twice, and both runs produced identical results. Its `stored()` function re-read persisted rows through a separate ORM query. This is database-backed evidence, not a raw SQL or browser-network test.

## TC-C08-01 — Far-ahead booking was accepted (baseline)

**Test basis:** old OP-01 / REQ-01 in specification v0.4: dates from today onward were accepted without an upper limit.  
**Preconditions:** isolated migrated database; Alice and Bob; active, unreserved desks `A01` and `A02`.  
**Expected before run:** a +60-day booking succeeds; a second reservation by Alice for another desk on +1 day succeeds (different date, so BR-08 does not apply).

| # | Action | Expected before execution | Actual after execution |
| --- | --- | --- | --- |
| 1 | Reset users, desks, and reservations. | No reservation rows. | `stored: []`. |
| 2 | Alice submits the Reserve page for `A01`, today + 60 days. | Redirect and success; one confirmed row. | HTTP 302, “Desk A01 reserved for 2027-02-06.” |
| 3 | Read persisted reservations. | Alice / A01 / +60 / `CONFIRMED`. | `('tc_alice', 'A01', 60, 'CONFIRMED')`. |
| 4 | Alice submits for `A02`, today + 1 day. | Success; the dates differ. | HTTP 302, “Desk A02 reserved for 2026-12-09.” |
| 5 | Read persisted reservations. | Two confirmed rows, each on its requested date. | Both rows were present and `CONFIRMED`. |

**Verdict:** PASS on the baseline, twice. This is the observed limitation CR-01 changes.

## TC-C08-02 — A second user could not reserve an occupied desk (baseline regression)

**Test basis:** BR-02 / REQ-03 in specification v0.4.  
**Preconditions:** same isolated setup as TC-C08-01.  
**Expected before run:** Alice can confirm `A01` for +1 day; Bob's attempt for the same resource and date is refused, and no Bob reservation is persisted.

| # | Action | Expected before execution | Actual after execution |
| --- | --- | --- | --- |
| 1 | Reset and have Alice reserve `A01`, today + 1 day. | One confirmed row for Alice. | HTTP 302; `('tc_alice', 'A01', 1, 'CONFIRMED')`. |
| 2 | Bob submits for `A01` on the same day. | Refusal with the BR-02 conflict message. | HTTP 302; “The selected resource is already confirmed for that date.” |
| 3 | Read persisted rows after refusal. | Alice's row unchanged; no Bob row in any state. | Only Alice's confirmed row remained. |
| 4 | Reset and repeat the scenario. | Same refusal and persisted state. | Second run matched the first. |

**Verdict:** PASS on the baseline, twice. The exact test runner summary was 94 tests, OK, 2 skipped; the dedicated C08 script printed both actual traces above.

### Reproducing the baseline-only C08 script

Run only against an isolated in-memory database; the script intentionally resets its tables.

```powershell
$env:DATABASE_URL = 'sqlite:///:memory:'
@'
from django.core.management import call_command
call_command("migrate", verbosity=0)
exec(open("scripts/c08_baseline_check.py", encoding="utf-8").read())
'@ | .\.venv\Scripts\python.exe manage.py shell
```

After the horizon is implemented, TC-C08-01's +60-day expected result changes to refusal; this script records the **before** behaviour and is not a post-change acceptance test.

## Change implementation and verification

### New acceptance tests

| Requirement | Test / actual result |
| --- | --- |
| +14 boundary succeeds | `test_last_day_of_the_horizon_can_be_reserved` — PASS |
| +15 create refused, no row | `test_date_beyond_the_horizon_is_refused_without_storing_a_reservation` — PASS |
| Existing/admin draft beyond limit cannot confirm | `test_existing_draft_beyond_the_horizon_cannot_be_confirmed` — PASS |
| Existing pending request beyond limit can still be approved | `test_existing_pending_request_beyond_the_horizon_can_be_approved` — PASS |
| Existing confirmed reservation beyond limit can still be cancelled | `test_existing_confirmed_reservation_beyond_the_horizon_can_be_cancelled` — PASS |
| Environment setting moves the boundary | `test_configured_horizon_moves_the_boundary` — PASS |
| Availability UI does not offer Reserve out of range; date input advertises max | `test_availability_page_hides_reserve_action_outside_the_horizon` — PASS |
| Reserve page refuses an over-limit submission | `test_reserve_page_refuses_a_date_beyond_the_horizon` — PASS |
| JSON endpoint refuses an over-limit draft | `test_booking_beyond_the_horizon_is_rejected` — PASS |

The focused command
`.venv\Scripts\python.exe manage.py test reservations.tests.test_booking_horizon reservations.tests.test_walking_skeleton reservations.tests.test_views_reservations reservations.tests.test_availability`
ran **26 tests, OK**. The final full command `.venv\Scripts\python.exe manage.py test` ran **103 tests, OK, 2 skipped**. `manage.py makemigrations --check --dry-run` reported **No changes detected**, and `manage.py check` reported **no issues**.

### Regression and evidence limits

- The complete post-change SQLite suite is recorded in [Evidence](evidence.md#1-current-test-result).
- SQLite skips the two PostgreSQL concurrency tests; this change did not run against PostgreSQL or Supabase.
- HTTP behavior was exercised through Django's test client. No manual browser, real SMTP, production database, or clean-checkout CI evidence is claimed.
- The C08 implementation was committed as `9b51912e77306fd0c57d4cc4df23549031e4a323`; the C09 verification tooling and evidence below are subsequent changes.
- An independent human peer review and office-manager confirmation of the 14-day policy remain open; see the [change card](intent-and-change.md#decision-and-review).

## C09 — Integration, CI, and Release Record

### C08 decision and scope

The implementation follows CR-01 option A from the C08 card. However, that card explicitly has no independent peer reviewer: the owner had been listed as their own reviewer and that entry was withdrawn. Therefore C09's prerequisite of an actually reviewed C08 decision is **BLOCKED**. This implementation and its automated evidence do not retroactively count as peer approval.

| Item | Observed value |
| --- | --- |
| C08 analysis baseline | `2c8b9eb3accaef06c55f84f41351974a3464be1d` |
| C08 implementation commit / C09 before | `9b51912e77306fd0c57d4cc4df23549031e4a323` (`C08 Done`, local `main` and published `origin/main` at inspection) |
| C09 implementation / tooling commit | `263f2f83185208894bad976c5ed80fd76bd5e534` (`Add C09 release verification and CI`). The verification ran on the committed source in an isolated clone as well as in the original checkout. |
| Scope | CR-01 / BR-12: inclusive 14-day default for new drafts and draft confirmations; existing reservations unchanged. No database schema delta. |
| Runtime / dependency lock | Python 3.13.2, Django 5.1.15; `requirements-lock.txt` pins the direct and transitive package versions. |
| Database / config | SQLite schema through reservation migration `0003`; test settings forced to isolated SQLite; smoke test uses a separately migrated temporary SQLite file. `BOOKING_HORIZON_DAYS` defaults to 14. No secrets. |

### Automated check and integration result

The project is Django and has no separate compiled build artifact. `scripts/verify_release.py` is the single repeatable build/check/test/smoke command; the database migration and real HTTP request are explicit steps.

| Test ID | Accepted oracle | Exact command / data | Expected | Actual | Result / evidence |
| --- | --- | --- | --- | --- | --- |
| C09-INT-01 | AC-01/02/03; after successful service return a new DB read sees +14 `CONFIRMED`; +15 refusal leaves no row. | `python scripts/verify_release.py`; `BookingHorizonPersistenceTests` uses Django `TransactionTestCase`, SQLite, real ORM transactions and committed-state reads. | +14 committed `CONFIRMED`; +15 not stored. | Both assertions passed on the actual SQLite test database. | PASS, full command exit code 0. |
| C09-SMOKE-01 | A cleanly migrated application starts and answers its HTTP route. | Same command; migrate a temporary SQLite file, start Django `runserver`, GET `/`. | HTTP 200; no use of developer/shared DB. | All current migrations applied; `GET /` returned HTTP 200; temp DB and server cleaned up. | PASS, full command exit code 0. |
| C08-TC-01 | Baseline +60-day booking was possible; after change it must be refused. | Baseline run recorded above; post-change boundary and refusal tests in `test_booking_horizon.py`. | Old result reproduced before; AC-02 after. | Baseline actuals are recorded in TC-C08-01. Post-change +15 and +60 service boundary are covered; the original page script is explicitly baseline-only. | Baseline PASS; new behavior PASS. |
| C08-TC-02 | BR-02 conflict refusal preserves the existing confirmed row. | `python manage.py test`; dedicated baseline trace in TC-C08-02. | Only first user's confirmed row persists. | Baseline script observed this twice; full regression suite passes after CR-01. | PASS. |
| C09-ALL | All tests actually run by the automation pass. | `.venv\Scripts\python.exe scripts\verify_release.py`, Python 3.13.2. | System check and migration check clean; full suite green; smoke works. | 104 tests, OK; 2 PostgreSQL-only concurrency tests skipped on SQLite; `manage.py check` clean; `makemigrations --check --dry-run` reported no changes; migration and HTTP smoke passed. | PASS, exit code 0. |

The automated command's output was observed directly in the terminal during this run. At this original evidence capture, the workflow had not yet been pushed; the later hosted runs are recorded in the C09 follow-up below.

Recorded output excerpt from the author-run clean clone (commit above):

```text
Python 3.13.2; installed requirements-lock.txt successfully
System check identified no issues (0 silenced).
No changes detected
Found 104 test(s).
Ran 104 tests in 60.775s
OK (skipped=2)
All migrations through reservations.0003_checkin_desk_guard_notifications applied
GET http://127.0.0.1:57056/: HTTP 200
Release verification passed.
Process exit code: 0
```

The two skipped tests require PostgreSQL row locking; no PostgreSQL pass is inferred from this SQLite run.

### Automation and reproducibility

- Added `.github/workflows/ci.yml`, which runs on push and pull request with locked dependencies, then invokes `scripts/verify_release.py`. Its first published version requested Python 3.13.2; the C09 follow-up records the runner failure and correction to Python 3.13.
- A one-command local check is documented in README: install `requirements-lock.txt`, then run `python scripts/verify_release.py`.
- A fresh clone was created at `%TEMP%\ors-c09-clean-263f2f8`, checked out exact commit `263f2f83185208894bad976c5ed80fd76bd5e534`, given a new Python 3.13.2 virtual environment, and installed only from `requirements-lock.txt`. `scripts\verify_release.py` then passed: 104 tests (2 PostgreSQL-only skips), migrations, checks, and HTTP 200 smoke; command exit code 0. This verifies clean-checkout reproduction by the author, **not** by a second team member.
- The hosted follow-up below confirms installation from the lock on the GitHub Ubuntu 26.04 runner using Python 3.13.18.

### Review, artifact, recovery, and decision

| Item | Status |
| --- | --- |
| Documentation review | **PASS** — independent collaborator `ondaaak` approved PR #5, which changed this evidence document; details below. |
| CR-01 implementation / C08 decision review | **NOT EVIDENCED** by PR #5: its only changed file was this documentation, not the application code or original change decision. Automated tests and documentation approval are not substitutes. |
| Clean checkout | Author's fresh clone PASS as recorded above; the required independent teammate reproduction is **BLOCKED** until a teammate runs the README command and records their actual result. |
| CI | Hosted run **PASS** on commit `6e4d295`; see the C09 CI follow-up below. |
| Artifact identity | C09 source/tooling commit: `263f2f83185208894bad976c5ed80fd76bd5e534`; tested in the author clone. Django has no compiled build artifact. No source archive or RC tag is issued while the review gate is open. |
| Schema / migration | Reservation schema remains at `0003`; no new migration. |
| Rollback | Reverting the application change needs no schema rollback. Reservations already made while the horizon is active remain valid records; restoring code does not delete or rewrite them. |
| Known limitations | Two concurrency tests were skipped on SQLite; no post-change PostgreSQL/Supabase run, SMTP test, deployment, or human review of the CR-01 implementation/C08 decision is claimed. The documentation review is recorded below. |
| Release decision | **HOLD** — owner: project team / release owner not assigned. Reasons: CR-01/C08 decision review is not evidenced; teammate clean checkout not performed; 14-day policy not confirmed. Reconsider after those evidence items are completed. |

### C09 CI follow-up — 2026-12-08

| Event | Observed result |
| --- | --- |
| Initial hosted run | [Run 48117960674](https://github.com/jakubcernik/Office-Reservation-System/actions/runs/48117960674), commit `64631fe`: failed at `actions/setup-python@v5` because Python `3.13.2` was unavailable for Ubuntu 26.04. |
| Correction | Commit `6e4d295` changed the workflow request to Python `3.13`, allowing setup-python to select an available patch release. |
| Hosted rerun | [Run 48118927724](https://github.com/jakubcernik/Office-Reservation-System/actions/runs/48118927724), commit `6e4d295`: **PASS** on Ubuntu 26.04 with Python 3.13.18; dependency installation, checks, all 104 tests (2 PostgreSQL-only skips), migrations, and HTTP smoke (200) passed. |

## C10 — Local operational scenarios

**Tested commit:** `6e4d2953003f8e613822844e662aaa453d828165`.

**Isolation/data:** temporary SQLite database under `%TEMP%\ors-operational-20261208-6e4d295`; three synthetic users and desks `OPS-A`, `OPS-B`, `OPS-C`; dates 2026-12-09 and 2026-12-10. No project or shared database was used. Expected results below were the assertions set before each operation.

| Situation | Expected before run → actual result | Verification | Logs / is a log needed? |
| --- | --- | --- | --- |
| Successful confirmation | Confirm Alice's draft for `OPS-A` on 2026-12-09; POST redirects, page says confirmed, row becomes `CONFIRMED` → **PASS**; POST `/reservations/2/confirm/` returned 302, redirected page 200 with “Reservation confirmed.” | Independent ORM read: row 2 = `CONFIRMED`. | Runserver access log showed the POST and 302, not the database state. No success-event log is required for correctness; persistence was checked separately. |
| Collision refusal | Confirm Carol's draft for occupied `OPS-B` on 2026-12-09; show the domain message, preserve Bob's confirmation, keep Carol's draft → **PASS**; redirected page showed “already confirmed for that date.” | ORM reads: row 1 (Bob) stayed `CONFIRMED`; row 3 (Carol) stayed `DRAFT`. | Access log showed the POST/302; no error log was emitted for the expected domain refusal. This is appropriate absent a separate audit requirement; the response and state check are sufficient. |
| Database fault and recovery | Make only the isolated test process's SQLite path unopenable, then attempt to confirm Alice's `OPS-C` draft; expect HTTP 500 and no reservation mutation → **PASS**; response was 500. The failure occurred while loading the database-backed session, before the reservation view/service or transaction ran. | Restored the valid test DB configuration and re-read rows: row 4 remained `DRAFT`, row 2 remained `CONFIRMED`. The draft was retried only after this check. | `django.request` logged timestamp `2026-12-08 18:38:25,971`, path `/reservations/4/confirm/`, and `django.db.utils.OperationalError: unable to open database file`; traceback locates it in session loading/authentication. This gives time, component/operation, error type, and 500 response. |
| Restart | Stop and start the healthy local server against the same DB; expect the earlier confirmation to persist and a new operation to succeed → **PASS**. After restart the login page returned 200 and confirming row 4 redirected with 302; final page returned 200 with “Reservation confirmed.” | Fresh ORM read before retry: row 2 `CONFIRMED`, row 4 `DRAFT`; after the request row 4 was `CONFIRMED`. Final rows: Bob/OPS-B/Dec 9 `CONFIRMED`; Alice/OPS-A/Dec 9 `CONFIRMED`; Carol/OPS-B/Dec 9 `DRAFT`; Alice/OPS-C/Dec 10 `CONFIRMED`. | Access output recorded login and POST/302/GET 200 at `18:39:26`. No explicit durable application start/stop event appeared; readiness was verified by HTTP 200. Process lifecycle should be captured by a service supervisor if durable start/stop auditing is needed. |

Relevant log excerpts only:

```text
[08/Dec/2026 18:38:25] "POST /reservations/2/confirm/ HTTP/1.1" 302 0
[08/Dec/2026 18:38:25] "POST /reservations/3/confirm/ HTTP/1.1" 302 0
2026-12-08 18:38:25,971 ERROR django.request Internal Server Error: /reservations/4/confirm/
django.db.utils.OperationalError: unable to open database file
[08/Dec/2026 18:39:26] "POST /reservations/4/confirm/ HTTP/1.1" 302 0
```

**Conclusion:** expected access requests and normal domain refusals need not be error logs; an audit trail would be a separate policy. The database failure was diagnosed from the timestamped Django error and traceback, while reservation states were established by database reads, not inferred from logs. The development server's observed request output is transient console output, not a retained log file. The temporary test database and synthetic data were removed after recording these results.

## C11 — Validation plan (prepared, not executed)

| Item | Prepared basis |
| --- | --- |
| Product snapshot | `221159d64679ccb5f94d3b46ab3ef476507b40be` (`main`), Python 3.13.2, Django 5.1.15; repository: [jakubcernik/Office-Reservation-System](https://github.com/jakubcernik/Office-Reservation-System). |
| Plan revision | C11 draft 1. Four product-specific protocols and blank observation records are in [c11-validation-plan.md](c11-validation-plan.md); handout-only prompts are separated in [c11-participant-materials.md](c11-participant-materials.md). |
| Setup preflight | On a temporary SQLite DB, `manage.py check`, migrations, and `seed_demo_data --desks 3 --parking-spots 1` succeeded; the seed contained A01–A03, P01, VED-01, P-VIP and zero reservations. The database was removed after the setup check. This validates preparation only, not participant tasks. |
| Study results | **NOT RUN at C11 preparation.** No participant observations, interview answers, acceptance decisions, or pilot outcomes were claimed; method selection was pending at that point. |
| Template note | The worked example `C11_Worked_Example_CZ_EN.html` was reviewed. The linked empty CZ/EN templates were not present in the local Downloads or repository directories; the plan follows the assignment and worked-example structure. |

## C12 — Observed user tasks (Method A)

| Item | Status |
| --- | --- |
| Selected method | **A — observed user tasks**, using the prepared employee tasks to examine completion of a desk reservation and cancellation against persisted state. Protocol and participant card: [c11-validation-plan.md](c11-validation-plan.md) and [c11-participant-materials.md](c11-participant-materials.md). |
| Participant | **P1**, a friend outside the project team who had not used the application and consented to participate. P1 took the employee role from Card A; classify as a proxy because employment/representativeness was not established. No identifying details were recorded. |
| Tested version and date | User reports the session took place on **2026-12-08** against the latest commit, `9cac6f3e039a1408b03169742c96eebb7359ffdf` (`main`). |
| Starting data | T1=`2026-12-10`, T2=`2026-12-11` (Europe/Prague). User reports using the local clone after migrations and the A1/A2 starting conditions. Exact seed command, database type, account setup, and reservation IDs were not provided for this record. |
| A1 — reserve A01/T1 | User reports P1 completed the A01 reservation and independently checked the stored state and availability, reaching the same outcome as the C11 criterion: `CONFIRMED`, A01 unavailable on T1. Exact UI wording, task time, action sequence, and P1's completion statement were not provided for this record. |
| A2 — cancel A02/T2 | User reports P1 cancelled the A02 reservation and independently checked the stored state and availability, reaching the same outcome as the C11 criterion: `CANCELLED`, A02 available on T2. Exact UI wording, task time, action sequence, and P1's completion statement were not provided for this record. |
| Help and evidence source | Help was not reported. This record is based on the facilitator's account of P1's session; no raw observation sheet, screenshot, or database output was provided here. |
| Finding and decision | The reported outcomes support that the two tested operations reached the intended reservation states in this run. Keep both workflows; retain the exact wording, timings, assistance, and readback output in future sessions to strengthen the evidence. |
| Limitations | One employee-role proxy and one reported session do not establish population usability, production reliability, concurrency behavior, or all booking rules. Missing verbatim observations and raw state output limit independent audit of this report. |

### Independent review record — PR #5

| Item | Observed result |
| --- | --- |
| Pull request | [#5 — Update evidence and evolution documentation with CI workflow details and test results](https://github.com/jakubcernik/Office-Reservation-System/pull/5); merged 2026-12-08. |
| Author / reviewer | Author `jakubcernik`; independent collaborator `ondaaak` submitted **APPROVED** with “Accepting.” at 2026-12-08 17:46:41 UTC. |
| Reviewed commit and scope | `18de095a72c021f2b34ec4d5a7b17395af514bd1`; one changed file, `docs/evidence-and-evolution.md` (39 additions, 7 deletions), including the C09 hosted-CI follow-up and C10 operational evidence. No inline review threads were recorded. |
| Disposition | **PASS for the documentation changes in PR #5.** This does not establish that the CR-01 implementation or original C08 decision received independent review; those remain open unless separately reviewed. |
| Automated review | Codex's PR comment reports review completed with no findings on `18de095`; this is recorded separately and is not counted as independent human approval. |
