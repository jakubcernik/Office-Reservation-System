# C08 — Baseline, Test Cases, and Change Evidence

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
- The code and expected results are implemented and test-verified in the current working tree, based on the frozen commit above. The working tree has not been committed.
- An independent human peer review and office-manager confirmation of the 14-day policy remain open; see the [change card](intent-and-change.md#decision-and-review).
