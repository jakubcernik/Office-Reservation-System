# Risks and plan

What can still go wrong, what we did about it, and what is left from the C08 action plan. Updated 8 Dec 2026.

**Docs:** [README](../README.md) · [Specification](specification.md) · [Architecture](architecture.md) · [Detailed design](detailed-design.md) · [Evidence](evidence.md) · Risks and plan

## Contents

1. [Overview](#1-overview)
2. [Risk details](#2-risk-details)
3. [Action plan status](#3-action-plan-status)
4. [Open items](#4-open-items)

## 1. Overview

Priority = likelihood × impact, each 1 to 3. 1–2 LOW, 3–4 MEDIUM, 6–9 HIGH. A planned measure does not lower a risk; only a measure with executed evidence does.

| ID | Risk | Before | Measure | Now | Verified |
| --- | --- | --- | --- | --- | --- |
| R-01 | Rules bypassed by editing reservations in Django admin | 2 × 3 HIGH | reservations read-only in admin | 1 × 3 MEDIUM | **yes**, tests |
| R-02 | Row locks behave differently on Supabase; double booking in production | 2 × 3 HIGH | repeat the concurrency test on a Supabase test project | 2 × 3 HIGH | **no**, not done |
| R-03 | New time-driven state changes bypass the rules | 2 × 2 MEDIUM | specify first; changes only in services; tests | 1 × 2 LOW | **yes**, tests and RULE-1 |
| R-04 | A second desk for one user written outside the service | 1 × 2 LOW | unique index in the database | 1 × 1 LOW | **yes**, test and control run |
| R-05 | Cron is not set up or stops; nothing expires, no desk is released, no e-mail is retried | 2 × 2 MEDIUM | approval of old requests is refused without the job; set up cron and watch its output | 2 × 2 MEDIUM | partly |
| R-06 | A legitimate reservation needed more than 14 days ahead is refused | 2 × 2 MEDIUM | visible limit and configurable `BOOKING_HORIZON_DAYS`; confirm policy with office managers | 2 × 2 MEDIUM | partly; code verified, policy not signed off |

Acceptance of the remaining risk is the decision of the owners named below. None of them has signed it off yet.

## 2. Risk details

### R-01 Admin bypass

- **Risk:** an administrator changes a reservation by hand, for example confirms parking without a desk. BR-04, BR-08 and the state diagram are broken.
- **Decision asked in C08:** lock the state in admin, or accept the risk? **Locked.**
- **Measure:** `ReservationAdmin` refuses every change of an existing reservation (`has_change_permission` is false). A reservation added in admin always starts as `DRAFT`. Done 6 Dec 2026 (planned 5 Nov), Vojtěch Korduliak.
- **Evidence:** `test_existing_reservation_cannot_be_changed`, `test_new_reservation_is_always_a_draft`.
- **What remains:** direct writes to the database, which the team does not use. Deleting a reservation in admin is still possible; it frees the resource and breaks no rule.
- **Accepts the remaining risk:** Jakub Černík (pending).
- **Look again when:** a new field or admin action for reservations is added.

### R-02 Supabase concurrency

- **Risk:** concurrency (Q-1) was measured on local PostgreSQL only. Supabase can differ (version, connection pooler). A double booking would break BR-02.
- **Measure:** run `test_quality_concurrency` against a separate Supabase test project, never production. Owner Ondřej Kania, planned 9 Nov 2026. **Not done:** there is no test project.
- **Evidence:** none. The local run passes on PostgreSQL 15 and 16.
- **What limits the damage today:** both rules have a unique index. An index does not depend on lock behaviour, so a double `CONFIRMED` cannot be stored even if the locks fail. What could go wrong is the kind of error the losing user sees.
- **Accepts the remaining risk:** Jakub Černík, after 10 of 10 rounds on Supabase.
- **Look again when:** the database version or pooler settings on Supabase change.

### R-03 New state changes

- **Risk:** check-in and scheduled expiry add state changes driven by time. Written in a hurry, they could skip the rules or live outside the service layer.
- **Measure:** described in the [Specification](specification.md) (states, OP-06, jobs, BR-09, BR-10, diagrams); both changes are in `services/expiry.py`; tests for each change. Owner Jakub Černík, planned 9 Nov 2026, done 6 Dec 2026.
- **Evidence:** `CheckInTests`, `ScheduledJobsTests`, `PastDayTests`; RULE-1 test passes. A review of the state diagram found six gaps, all closed; see [Evidence, section 6](evidence.md#state-model-review).
- **Honest note:** specification and code were written in the same change, not specification first.
- **Accepts the remaining risk:** Vojtěch Korduliak (pending).
- **Look again when:** a new state or a new scheduled change is added.

### R-04 Second desk without a database guard

- **Risk:** BR-08 was held only by the rule check and a row lock. A write outside the service could store a second desk.
- **Measure:** `Reservation.resource_type` (copy of the resource's type) and the unique index `unique_confirmed_desk_user_date`. Done 6 Dec 2026 (planned 23 Nov), Vojtěch Korduliak.
- **Evidence:** `test_allocate_turns_a_second_desk_into_a_reservation_error`; control run without the user lock: 1 confirmed, 6 attempts stopped by the index ([Evidence](evidence.md#3-concurrency-measurement)).
- **Accepts the remaining risk:** Vojtěch Korduliak (pending).
- **Look again when:** code that writes `Reservation` outside `services/` appears.

### R-05 Scheduled jobs depend on cron

- **Risk:** new with the December work. If cron is missing or broken, requests stay `PENDING_APPROVAL` after their day, unused desks are not released at 10:00 and failed e-mails are not retried.
- **Measure in the code:** a request whose day is over cannot be approved and is hidden from the approvals page, with or without the job.
- **Measure still needed:** set up the two cron lines from the [README](../README.md#scheduled-jobs) on the server and keep the command's output in a log.
- **Evidence:** `test_expired_request_cannot_be_approved`. No evidence for cron itself.
- **Owner:** not assigned.
- **Look again when:** the hosting changes.

### R-06 Booking horizon excludes a legitimate long-range need

- **Risk:** the default 14-day limit prevents an employee from booking a genuine planned event or visitor desk further ahead.
- **Measure in the code:** the availability page states the limit; the setting can be changed without a migration or code change.
- **Evidence:** `test_availability_page_hides_reserve_action_outside_the_horizon` and `test_configured_horizon_moves_the_boundary`; see [C08 evidence](evidence-and-evolution.md).
- **Residual risk:** whether 14 days is acceptable is a stakeholder decision, not something tests can prove. Office Manager confirmation is still open, so the risk remains MEDIUM.
- **Owner:** project team acting as Office Managers; not yet assigned to an individual.
- **Look again when:** the team confirms the policy or receives a booking request beyond the horizon.

## 3. Action plan status

From the C08 status report (1 Nov 2026).

| Item | Owner in the plan | Planned | Status |
| --- | --- | --- | --- |
| P1 Move the owner check into the service | Ondřej Kania | 9 Nov | done 6 Dec |
| P2 State read-only in admin | Vojtěch Korduliak | 5 Nov | done 6 Dec |
| P3 Concurrency measurement on Supabase | Ondřej Kania | 9 Nov | **open**, needs a Supabase test project |
| P4 Specification of check-in and nightly expiry | Jakub Černík | 9 Nov | done 6 Dec |
| Check-in by 10:00, else the desk is released | Ondřej Kania | 23 Nov | done 6 Dec |
| E-mail notification with retry | Vojtěch Korduliak | 16 Nov | done 6 Dec |
| Expiry at night, not on page load | Jakub Černík | 16 Nov | done 6 Dec |
| Database guard: one desk per day | Vojtěch Korduliak | 23 Nov | done 6 Dec |

Evidence for every row: [Evidence, section 6](evidence.md#6-december-2026-work). All dates were missed; the work was done in one change on 6 Dec 2026.

Issue I-1 from C08 (owner check only in the controller) is closed by P1.

## 4. Open items

1. **P3 / R-02:** create a Supabase test project and run the concurrency test there.
2. **Deploy:** apply migration `0003` on Supabase after the check below, set up cron, set the e-mail variables.
3. **Sign-off:** owners accept the remaining risks R-01, R-03, R-04.
4. **R-05:** assign an owner.
5. **CR-01 / R-06:** obtain independent peer review and confirm the 14-day value with the Office Manager role.

### Before deploying migration 0003

The migration adds a unique index. It fails when one user already has two confirmed desks on one day (possible in data from before 1 Nov 2026). This query must return no rows:

```sql
SELECT r.user_id, r.reservation_date, count(*)
FROM reservations_reservation r
JOIN reservations_resource s ON s.id = r.resource_id
WHERE r.status = 'CONFIRMED' AND s.resource_type = 'DESK'
GROUP BY r.user_id, r.reservation_date
HAVING count(*) > 1;
```

If it returns rows, cancel the extra reservations first.

The migration also marks every `CONFIRMED` reservation of a past day as `COMPLETED`. Without that, the first run of the no-show job would release the whole history and e-mail every owner.
