# Evidence

What was actually run and measured, and what we did with each finding. A claim counts as verified only when a test with a known expected result was executed.

**Docs:** [README](../README.md) · [Specification](specification.md) · [Architecture](architecture.md) · [Detailed design](detailed-design.md) · Evidence · [Risks and plan](risks.md)

## Contents

1. [Current test result](#1-current-test-result)
2. [Tests by operation](#2-tests-by-operation)
3. [Concurrency measurement](#3-concurrency-measurement)
4. [Detailed design verification](#4-detailed-design-verification)
5. [Architecture rule checks](#5-architecture-rule-checks)
6. [December 2026 work](#6-december-2026-work)
7. [Findings and what we did](#7-findings-and-what-we-did)
8. [Evidence gaps](#8-evidence-gaps)
9. [Tags](#9-tags)
10. [Change request CR-01: test cases](#10-change-request-cr-01-test-cases)
11. [C08 controlled change implementation](#11-c08-controlled-change-implementation)

## 1. Current test result

Latest run: 8 Dec 2026 in the working tree based on C08 implementation commit `9b51912e77306fd0c57d4cc4df23549031e4a323`. Historical results from 6 Dec remain below.

| Run | Command | Result |
| --- | --- | --- |
| Latest local verification | `.venv\Scripts\python.exe scripts\verify_release.py` | 104 tests, OK, 2 skipped (the concurrency tests need PostgreSQL); migration, Django checks, and HTTP smoke test passed |
| Baseline SQLite, 6 Dec 2026 | `python manage.py test` | 94 tests, OK, 2 skipped |
| PostgreSQL 16, local container, 6 Dec 2026 | `TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:54329/postgres python manage.py test` | 94 tests, OK; this was before CR-01 |
| Migration on existing rows, 6 Dec 2026 | PostgreSQL 16: migrate to `0002`, insert a confirmed desk and parking for a past day and for tomorrow, migrate to `0003` | applied; `resource_type` copied to all four rows; the past two became `COMPLETED`, the future two stayed `CONFIRMED` |

Python 3.13.2 and Django 5.1.15 were used for the latest run. Python 3.12 was used for the historical runs. On Python 3.14 Django 5.1 fails to render templates and 15 view tests error; see the [README](../README.md#requirements).

Earlier counts: 44 (C02), 47 (C03), 58 (C05), 66 (C06), 71 (C08).

## 2. Tests by operation

Test names are in `reservations/tests/`.

| Operation | Success | Refusal or edge |
| --- | --- | --- |
| OP-01 Create | `test_one_action_creates_a_confirmed_reservation`, `test_reserve_button_creates_a_confirmed_reservation`, `test_last_day_of_the_horizon_can_be_reserved` | `test_nothing_is_left_behind_when_the_check_fails`, `test_inactive_resource_cannot_be_reserved`, `test_parking_still_requires_a_confirmed_desk`, `test_second_desk_on_the_same_day_is_refused`, `test_past_day_cannot_be_reserved`, `test_date_beyond_the_horizon_is_refused_without_storing_a_reservation`, `test_reserve_page_refuses_a_date_beyond_the_horizon` |
| OP-01 JSON endpoint | `test_post_creates_reservation_and_returns_its_id` | `test_anonymous_request_is_rejected`, `test_invalid_input_is_rejected`, `test_booking_beyond_the_horizon_is_rejected` |
| OP-02 Availability | `test_confirmed_reservation_removes_resource_from_availability` | `test_draft_does_not_block_availability`, `test_pending_approval_does_not_block_availability`, `test_inactive_resource_is_never_offered`, `test_invalid_date_falls_back_to_today`, `test_availability_page_hides_reserve_action_outside_the_horizon` |
| OP-03 Confirm | `test_create_and_confirm_desk_reservation`, `test_parking_can_be_confirmed_after_desk` | `test_cannot_confirm_overlapping_resource`, `test_parking_requires_confirmed_desk`, `test_only_a_draft_can_be_confirmed`, `test_only_the_owner_can_confirm`, `test_confirming_someone_elses_reservation_is_refused`, `test_past_reservation_cannot_be_confirmed_or_cancelled`, `test_existing_draft_beyond_the_horizon_cannot_be_confirmed` |
| OP-04 Cancel | `test_cancelling_confirmed_frees_the_resource`, `test_draft_can_be_cancelled`, `test_owner_can_withdraw_a_pending_request`, `test_cancelling_the_desk_cancels_the_parking_of_that_day` | `test_only_owner_can_cancel`, `test_already_cancelled_reservation_is_rejected`, `test_finished_state_cannot_be_cancelled` |
| OP-05 Approval | `test_manager_approves_the_request`, `test_manager_rejects_the_request`, `test_member_of_the_office_manager_group_can_decide`, `test_existing_pending_request_beyond_the_horizon_can_be_approved` | `test_regular_user_cannot_decide_about_approval`, `test_second_request_for_the_same_resource_and_day_cannot_be_approved`, `test_approval_rechecks_the_parking_rule`, `test_expired_request_cannot_be_approved` |
| OP-06 Check-in | `test_owner_checks_in_on_the_day`, `test_check_in_button_checks_in` | `test_check_in_is_refused_for_strangers_other_days_and_parking` |
| Job: expiry | `test_command_expires_requests_without_anyone_opening_a_page`, `test_request_expires_when_its_day_is_over` | `test_pages_no_longer_expire_requests`, `test_command_expires_forgotten_drafts_silently` |
| Job: no-show release | `test_desk_without_check_in_is_released_with_its_parking`, `test_released_desk_can_be_booked_by_someone_else`, `test_missed_morning_run_is_caught_up_the_next_day` (also covers `COMPLETED`) | `test_nothing_is_released_before_the_deadline`, `test_checked_in_late_booked_and_future_desks_are_kept`, `test_taking_a_released_desk_back_counts_as_check_in` |
| E-mail and retry | `test_reserving_sends_an_email_to_the_owner`, `test_failed_email_is_queued_and_sent_by_the_retry` | `test_user_without_email_gets_no_message_and_no_retry`, `test_retry_gives_up_after_the_last_attempt`, `test_failed_notification_keeps_the_reservation_confirmed` |
| Admin lock | `test_new_reservation_is_always_a_draft` | `test_existing_reservation_cannot_be_changed`, `test_resource_type_is_fixed_after_creation` |

## 3. Concurrency measurement

**Quality concern Q-1:** when several people book the same resource for the same day at the same moment, exactly one gets it. The others get a clear refusal and nothing is left behind. Source: REQ-04, BR-02, driver D1.

### Criterion

| Item | Value |
| --- | --- |
| Load | 20 users book the same desk and day through `create_reservation`, the same path as the Reserve button. All threads hold an open connection and one barrier releases them together. |
| Repeats | 10 rounds, each on another day |
| Environment | PostgreSQL, local server, isolation READ COMMITTED |
| **Passes when** | in **every** round: exactly 1 `CONFIRMED`, 19 `ReservationError`, no other exception, exactly 1 `CONFIRMED` row and 0 `DRAFT` rows in the database |

SQLite orders writers with a lock on the whole file, so it would measure another system. The test is skipped there.

Test: `reservations/tests/test_quality_concurrency.py`. Refusals are counted by what stopped the attempt: the rule check (`refused_by_check`) or a database index (`refused_by_index`).

### Runs for BR-02 (same resource)

| Run | What was measured | Result | Criterion |
| --- | --- | --- | --- |
| M0, 22 Oct | original code | 10/10 rounds: 1 confirmed, 19 by check, 0 by index | met, but the index never fired. Suspicion: the attempts did not really meet. |
| probe | thread timing | all threads released within 4 ms; only the first passed the check, the rest waited for its commit | cause found: `select_for_update().select_related(...)` also locked the **resource row**. A side effect ordered the attempts, not the index. |
| A | control: lock only the reservation row, keep the index | 10/10 rounds: 1 confirmed; the index stopped 2–18 attempts per round | met; the attempts really meet and the index works as a guard |
| B | control: lock only the reservation row, drop the index | **4–17 confirmed in every round** | **not met**; the rule check alone does not hold |
| M1, 22 Oct | final: explicit lock on the resource row and the index, PostgreSQL 15 | 10/10 rounds: 1 confirmed, 19 by check; 32–49 ms per round | **met** |
| M1, 6 Dec | same test after the December changes, PostgreSQL 16 | 10/10 rounds: 1 confirmed, 19 by check; about 120 ms per round on a shared host | **met** |

Runs A and B were temporary patches. They are not in the repository, because B fails by definition.

**Decision:** the lock on the resource row in `lock_for_allocation` is the binding place for BR-02. The unique index stays as the last guard. Before the measurement the lock existed only by accident and anyone could have removed it without noticing.

### Runs for BR-08 (same user, different desks)

Test `test_one_desk_per_user_and_day`: one user, 20 threads, 20 different desks, one day.

| Run | Result |
| --- | --- |
| 1 Nov: lock on the user row, no index | 1 confirmed, 19 by check |
| 1 Nov, control: no lock on the user row, no index | **7 confirmed**; the rule check alone does not hold |
| 6 Dec: lock on the user row and index `unique_confirmed_desk_user_date` | 1 confirmed, 19 by check |
| 6 Dec, control: no lock on the user row, index kept | 1 confirmed, 13 by check, 6 by index; the index holds the rule alone |

### Limits

- Measured on local PostgreSQL only, never on Supabase. This is risk R-02 in [Risks](risks.md).
- The criterion is about correctness. Speed under real network latency was not measured.

## 4. Detailed design verification

Design: [Detailed design](detailed-design.md). Tests: `reservations/tests/test_confirmation_dd.py` unless another file is named.

| Decision | What must hold | Level | Test |
| --- | --- | --- | --- |
| DD-1 | only `DRAFT` can be confirmed; five other states stay unchanged | unit | `test_only_a_draft_can_be_confirmed` |
| DD-2 | the rule check writes nothing | unit | `test_rule_check_passes_without_changing_the_reservation` |
| DD-3 | inactive is reported before the parking rule | unit | `test_inactive_resource_is_reported_before_the_parking_rule` |
| DD-3 | a conflict is reported before the parking rule | unit | `test_conflict_is_reported_before_the_parking_rule` |
| DD-3 | someone else's desk, a desk on another day and a pending desk do not count for BR-04 | unit | `test_parking_rule_ignores_desks_that_do_not_count` |
| DD-4 | a taken resource cannot be requested for approval | component | `test_taken_resource_cannot_be_requested_for_approval` |
| DD-5 | a lost race on the BR-02 index becomes `ReservationError`; one `CONFIRMED` stays | component | `test_allocate_turns_a_lost_race_into_a_reservation_error` |
| DD-5 | a lost race on the BR-08 index becomes `ReservationError` | component | `test_allocate_turns_a_second_desk_into_a_reservation_error` |
| DD-5 | 20 competing attempts end with exactly one `CONFIRMED` | component, PostgreSQL | `test_quality_concurrency.py`, both tests |
| DD-6 | the notification waits for the commit | component | `test_notification_waits_for_the_commit` |
| DD-6 | nothing is announced after a rollback | component | `test_rolled_back_confirmation_is_not_announced` |
| DD-6 | a failed delivery keeps `CONFIRMED` | component | `test_failed_notification_keeps_the_reservation_confirmed` |
| DD-7 | no `DRAFT` stays after an error | component | `test_lifecycle.py` `test_nothing_is_left_behind_when_the_check_fails` |
| DD-8 | only the owner can confirm; checked in the service | unit | `test_only_the_owner_can_confirm` |

Why two of these are component tests: the lost-race tests depend on the real unique index, and a mock would not prove it. They call `allocate` without the rule check, like the second request in a race.

**Design and code mismatches found in C05:**

| Decision | Was it implemented? | Action |
| --- | --- | --- |
| DD-6 notify after commit | no; the notification was sent inside the transaction and went out even after a rollback | code fixed with `transaction.on_commit` |
| owner check in the service | partly; only the controller checked | deferred in C05, done 6 Dec 2026 (DD-8) |
| C03 class diagram with a repository and methods on the entity | no | design updated: logic is in service functions |

## 5. Architecture rule checks

`reservations/tests/test_architecture.py`, 4 tests, all pass.

| Rule | How it was proven that the check can fail |
| --- | --- |
| RULE-1 only services change the state | a temporary `r.status = ...` and `.update(status=...)` outside `services/` were both reported |
| RULE-2 only one module delivers notifications | same test file |
| RULE-3 layers import downwards | a temporary module in `services/` importing `controllers` made the test fail |

The December changes add two state changes (`EXPIRED` by job, `NO_SHOW`) and both are in `services/expiry.py`. RULE-1 passes.

## 6. December 2026 work

Items from the C08 status report, with the "done when" condition from the report.

| Item | Done when | Evidence | Status |
| --- | --- | --- | --- |
| P1 Owner check in the service | a test proves a foreign reservation cannot be confirmed | `test_only_the_owner_can_confirm` (service), `test_confirming_someone_elses_reservation_is_refused` (page) | **done** |
| P2 State read-only in admin | a test proves the state cannot be changed in admin | `test_existing_reservation_cannot_be_changed` (POST returns 403), `test_new_reservation_is_always_a_draft` | **done** |
| P3 Concurrency on Supabase | the test passes 10 of 10 on Supabase | none; no Supabase test project was available | **open** |
| P4 Specification of check-in and nightly expiry | new states are described and drawn | [Specification](specification.md) sections 3 to 6 and 8 | **done** |
| Check-in by 10:00 | – | `CheckInTests`, 9 tests | **done** |
| E-mail with retry | – | `NotificationEmailTests`, 4 tests | **done** |
| Expiry at night, not on page load | – | `ScheduledJobsTests`, 3 tests | **done** |
| Database guard: one desk per day | – | `test_allocate_turns_a_second_desk_into_a_reservation_error`; control run in section 3 | **done** |

### State model review

A review of the state diagram on 6 Dec 2026 found six gaps. All were closed the same day.

| Gap | Fix | Test |
| --- | --- | --- |
| `CONFIRMED` never ended: not final, and no way out after the day | new final state `COMPLETED`, set by the nightly job | `test_missed_morning_run_is_caught_up_the_next_day` |
| A `DRAFT` created outside the UI stayed forever | drafts expire with their day | `test_command_expires_forgotten_drafts_silently` |
| Time was never checked: a past day could be reserved, confirmed and cancelled | all three are refused | `PastDayTests`, 2 tests |
| A released desk could be taken back at once and was then never released | a desk booked for today after 10:00 counts as checked in | `test_taking_a_released_desk_back_counts_as_check_in` |
| Cancelling a desk kept the parking; a no-show released it | cancelling a confirmed desk cancels the parking of that day | `test_cancelling_the_desk_cancels_the_parking_of_that_day` |
| A request for a past day could still be cancelled before the nightly job, ending `CANCELLED` instead of `EXPIRED` | closed by the past-day check | `test_past_reservation_cannot_be_confirmed_or_cancelled` |

Behaviour that changed on purpose:

- Confirming someone else's reservation now ends with an error message and a redirect, the same as cancel. Before it was HTTP 403.
- A request whose day is over keeps the state `PENDING_APPROVAL` until the nightly job runs. It is hidden from the approvals page and cannot be approved or cancelled in the meantime.
- Cancelling a confirmed desk now also cancels the owner's confirmed parking for that day.
- A reservation whose day is over can no longer be cancelled.
- Existing reservations cannot be edited in Django admin at all, not only their state. Changing the user, resource or day of a confirmed reservation would skip the same rules.

## 7. Findings and what we did

### C06 assessment by team EduGrid (26 Oct 2026, tag `c06`)

Form: [assessments/c06-our-project-by-edugrid.md](assessments/c06-our-project-by-edugrid.md). All checklist items were YES. Three findings, all reproduced by us on `c06` on 1 Nov 2026.

| | Claim | Observed | Decision | Closed by |
| --- | --- | --- | --- | --- |
| F1 | the UI follows the v0.2 state diagram: create and confirm are two steps | the Reserve button does both in one transaction | accepted, **no change**: a documented team decision (v0.3) | – |
| F2 | notification is sent after commit | before C05 it was sent inside the transaction | accepted, fixed | commit `e0673ab`; DD-6 tests |
| F3 | the unique index holds BR-02 under concurrency | on PostgreSQL the resource row lock decides; the index is the last guard | accepted, fixed | commit `a3cfb3f`; explicit lock; texts corrected |

### Our own findings

| When | Finding | Action |
| --- | --- | --- |
| C02 | Specification allowed cancelling a draft, code did not | code fixed to follow the specification |
| C02 | Expiry ran inside the decision transaction, so a refused decision rolled it back | split; since Dec 2026 expiry is a separate job |
| C06 | README named a walking-skeleton test that did not exist | endpoint `POST /reservations` and 3 tests added |
| C06 | "Concurrency is covered by a test" was claimed with no such test | measurement in section 3 added, claims corrected |
| C06 | Order of rule checks differed between the design and the specification diagrams | code and design aligned with the specification |
| C06 | BR-04 did not say what happens when the desk is cancelled later | scope written down: checked at confirmation and approval only |
| C06 | Tag `v0.2` named in the evidence did not exist; tag `c03` pointed to the wrong commit | tags created and moved |
| after C06 | **F4:** one user could hold several desks on one day | new rule BR-08, commit `53f72bc`; database index added Dec 2026 |
| C08 | Reservation state could be changed by hand in Django admin (risk R-01) | reservations read-only in admin, Dec 2026 |

## 8. Evidence gaps

- Concurrency was never measured on Supabase (P3, risk R-02).
- The December changes were not run against the Supabase database. Migration `0003` adds a unique index; it fails if the data already holds two confirmed desks of one user on one day. Check before deploying; the query is in [Risks](risks.md#before-deploying-migration-0003).
- Real SMTP delivery was not tested. Tests use Django's in-memory mail backend.
- No test runs the scheduled command through real cron.
- At the C08 evidence snapshot, one browser path had been clicked through (reserve a desk, check in, see it on My reservations; SQLite, 6 Dec 2026). A later C12 report records reserve/cancel tasks with an external participant; see [C12 evidence](evidence-and-evolution.md#c12--observed-user-tasks-method-a). Exact timings, verbatim observations, and raw state output were not supplied for that report. Other pages are covered by tests only.

## 9. Tags

| Tag | Commit | Content |
| --- | --- | --- |
| `v0.2` | `e90a2af` | approval process |
| `c03` | `cd4d180` | architecture, 47 tests |
| `c05` | `e0673ab` | detailed design, 58 tests |
| `c06` | `a3cfb3f` | assessed baseline, 66 tests |
| `c08` | `ac5c351` | status report baseline, 71 tests |

## 10. Change request CR-01: test cases

Test cases for [CR-01 Booking horizon](specification.md#11-change-request-cr-01-booking-horizon). They record the behaviour **before** the change. The expected results were written before the run; the actual results were filled in after it.

| Item | Value |
| --- | --- |
| Baseline | commit `6bce0af` on `main`; specification v0.4; schema migration `reservations.0003` |
| Runtime | Python 3.12, Django 5.1, PostgreSQL 16 in a local container, empty migrated database |
| Command | `DATABASE_URL=postgresql://postgres@127.0.0.1:54329/postgres python manage.py shell < scripts/c08_baseline_check.py` |
| Interface | the real pages: login and the Reserve form, `POST /reservations/create/` |
| Independent check | SQL query on the database after the run (below) |
| Roles and data | employees `tc_alice`, `tc_bob`; desks `A01`, `A02`, active, no approval needed; whole days, server date in Europe/Prague |

### TC-C08-01 Booking far ahead is accepted

Test basis: OP-01 and REQ-01 in specification v0.4. They refuse only a day that is over; there is no upper limit. This is the limitation CR-01 is about.

| # | Action | Expected, written before the run | Actual, after the run |
| --- | --- | --- | --- |
| 1 | Reset: delete reservations, create both users and both desks | no reservation stored | `[]`, as expected |
| 2 | `tc_alice` reserves `A01` for today + 60 days | accepted: redirect (302) and the message "... reserved for ..." | 302, "Desk A01 reserved for 2027-02-04." |
| 3 | Read the stored reservations | one row: `tc_alice`, `A01`, +60 days, `CONFIRMED` | `('tc_alice', 'A01', 60, 'CONFIRMED')` |
| 4 | `tc_alice` reserves `A02` for today + 1 day | accepted the same way; the two desks are on different days, so BR-08 does not apply | 302, "Desk A02 reserved for 2026-12-07." |
| 5 | Read the stored reservations | two rows, both `CONFIRMED` | both rows `CONFIRMED` |

Verdict: **PASS** (run 6 Dec 2026, twice with the same result). The system accepts a booking 60 days ahead. That matches the accepted specification and is the behaviour CR-01 wants to change.

### TC-C08-02 A second user cannot take a confirmed desk

Test basis: BR-02 and REQ-03 in specification v0.4. This must still hold after CR-01.

| # | Action | Expected, written before the run | Actual, after the run |
| --- | --- | --- | --- |
| 1 | Reset as above, then `tc_alice` reserves `A01` for today + 1 day | accepted | 302, "Desk A01 reserved for 2026-12-07." |
| 2 | Read the stored reservations | one row: `tc_alice`, `A01`, +1 day, `CONFIRMED` | `('tc_alice', 'A01', 1, 'CONFIRMED')` |
| 3 | `tc_bob` reserves `A01` for the same day | refused with the message "The selected resource is already confirmed for that date." | 302 back to the page with exactly that message |
| 4 | Read the stored reservations | unchanged: only the row of `tc_alice`; no row of `tc_bob` in any state | only `('tc_alice', 'A01', 1, 'CONFIRMED')` |
| 5 | Repeat steps 1 to 4 after a reset | the same results | second run identical |

Verdict: **PASS** (run 6 Dec 2026, twice with the same result).

Database after the run, read with `psql` and not through the application:

```
 username | name | days_ahead |  status
----------+------+------------+-----------
 tc_alice | A01  |          1 | CONFIRMED
```

Not covered:

- The SQL query shows only the final state, after TC-C08-02. The states in between were read by the script through the ORM.
- Requests went through Django's test client inside the process, not through a browser and a network socket.
- Two users pressing Reserve at the same moment is a separate test: [section 3](#3-concurrency-measurement).
- This section is the original baseline record. The baseline was re-run before implementation and the change is now implemented; see [C08 evidence](evidence-and-evolution.md) for the frozen commit, updated actuals, and post-change results.

## 11. C08 controlled change implementation

CR-01 adds BR-12, a configurable inclusive 14-day booking horizon for new drafts and draft confirmations. The current SQLite suite passes; two PostgreSQL-only concurrency tests remain skipped and no post-change PostgreSQL or Supabase result is claimed.

Detailed evidence, including step-by-step baseline expected/actual results and the implementation tests, is in [C08 evidence and evolution](evidence-and-evolution.md). The decision, impact matrix, options, and open peer-review condition are in the [change card](intent-and-change.md).
