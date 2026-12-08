# C08 / CR-01 — Controlled Change Card

The change is a booking horizon for new reservations. The limit is a business rule, not a new workflow or database state.

## Baseline and request

| Item | Baseline / decision |
| --- | --- |
| Before revision | `2c8b9eb3accaef06c55f84f41351974a3464be1d` on `main`; specification v0.4; latest reservation migration `0003_checkin_desk_guard_notifications` |
| Runtime and test setup | Python 3.13.2, Django 5.1.15; isolated in-memory SQLite, migrations applied by the test run; no credentials or shared database |
| Request source | Office Manager role, represented by the project team. The team still needs to confirm the stakeholder need and the 14-day value. |
| Concrete need | A desk reserved weeks ahead "just in case" is blocked for colleagues who need to plan their week. A no-show release on the day does not solve this planning problem. |
| Old accepted behaviour | Any date from today onward could be booked. TC-C08-01 and TC-C08-02 were re-run against the baseline; actuals are in [evidence-and-evolution](evidence-and-evolution.md). |
| New behaviour | Allow new drafts and draft confirmations through today + 14 calendar days, inclusive. |
| In scope | Reserve page, JSON draft endpoint, and later confirmation of a draft, including a draft created through Django admin. |
| Out of scope | Per-role limits, quotas, a redesigned date picker, and invalidating reservations that already exist. |

## Acceptance conditions

“Today” means `timezone.localdate()` in `Europe/Prague`.

| ID | Kind | Observable condition |
| --- | --- | --- |
| AC-01 | Positive | A new reservation through today + 14 days succeeds when the other rules pass. |
| AC-02 | Negative | A new reservation for today + 15 days or later is refused with the configured limit in the message; no row remains. |
| AC-03 | Boundary | Today + 14 is allowed; today + 15 is refused. |
| AC-04 | Regression | BR-02, BR-04, BR-08, and BR-11 retain their existing behaviour. |
| AC-05 | Existing data | Reservations created before this change and beyond the limit keep their state and remain operable. In particular, an existing pending request can be approved and an existing confirmed reservation can be cancelled. |
| AC-06 | All entry points | The JSON endpoint cannot create an over-limit draft, and a draft created outside that endpoint cannot be confirmed after the change. |

## Impact analysis

Method: trace AC-02 from the state-changing service functions through the actual callers, data model, configuration, UI, tests, and release setup. Evidence reviewed: [lifecycle service](../reservations/services/lifecycle.py), [availability controller](../reservations/controllers/availability.py), [JSON controller](../reservations/controllers/api.py), reservation admin, current specification and baseline test run.

| Dimension / exact artifact | Verdict and reason | Required delta / verification | Owner and evidence |
| --- | --- | --- | --- |
| Requirement / BR-12 | CHANGE: there was no upper date bound. | Specify inclusive local-date boundary and default. | Project owner; spec v0.5 and `test_last_day_of_the_horizon_can_be_reserved`. |
| State model | NO IMPACT: no new state or transition. | Keep the diagram; rejected attempts leave a draft absent or unchanged. | `test_date_beyond_the_horizon_is_refused_without_storing_a_reservation`; `test_existing_draft_beyond_the_horizon_cannot_be_confirmed`. |
| Architecture / ownership | CHECK: Reserve, JSON, and admin-created drafts must all reach the same service guard before confirmation. | Enforce in `create_draft` and `confirm_reservation`; do not put the rule only in a controller. | Service-layer ownership retained; JSON, page, and direct-draft tests. |
| Detailed design | CHANGE: confirmation gains a horizon guard; draft creation must reject too. | Record DD-10 and guard order; verify at the service boundary. | `test_booking_horizon.py`. |
| Persistence / schema | CHECK: rows beyond the new limit already exist and must remain valid. | No migration; explicitly preserve old pending and confirmed rows. | Far pending request approval and far confirmed reservation cancellation tests. |
| API / permissions | CHECK: both HTTP entry points are user-facing, but only managers can decide an approval. | Return the ordinary API error for an over-limit draft; keep manager approval independent of the new-booking guard. | JSON endpoint test; existing approval tests plus AC-05 case. |
| Configuration | CHANGE: avoid burying 14 in service code. | `BOOKING_HORIZON_DAYS`, integer environment setting, default 14, document it. | `override_settings` boundary test; README configuration table. |
| Availability UI | CHECK: far dates may still be inspected, but must not offer a Reserve action. | Set date input `max`, show the configured limit, omit Reserve actions outside the window. | `test_availability_page_hides_reserve_action_outside_the_horizon`. |
| Existing tests / CI | CHANGE: concurrency fixtures used +30 to +60 days and the walking skeleton used 2099. | Move unrelated test dates inside the limit; run the full suite. | Full SQLite suite; PostgreSQL-only concurrency remains unrun here. |
| Scheduled jobs | NO IMPACT: jobs process existing dates and states, not future booking eligibility. | No code change. | Existing scheduled-job suite is part of full run. |
| Release / recovery | CHECK: deployment needs the new environment variable only if overriding the default. | No migration; default is backwards-compatible configuration. | `manage.py check`, `makemigrations --check --dry-run`; no schema changes. |
| User / operations | CHECK: users with genuine needs more than 14 days ahead will be refused. | Announce the limit; a manager can change the environment setting if the stakeholder approves. | Explicit residual risk R-06; independent stakeholder confirmation is still open. |

## Options matrix

| Option | Meets AC-02/03? | Benefit | Cost, failure mode, and rollback | Verification |
| --- | --- | --- | --- | --- |
| A. Configurable 14-day horizon in the service (accepted) | Yes | Small, consistent rule for every entry point; no data migration. | Legitimate long-range plans are blocked. Increase the value with configuration; removing the rule entirely requires a code rollback. | +14/+15 boundaries, direct draft, JSON and page tests; regression suite. |
| B. Per-user quota of future desk reservations | No | Could reduce heavy-user blocking. | Does not prevent one reservation weeks ahead; requires concurrent counting and an additional policy. | Quota and concurrency tests would still not satisfy the requested date boundary. |
| C. No code change | No | No implementation or release cost. | A no-show is only released at 10:00 on the reserved day; planning need remains. | TC-C08-01 continues to demonstrate the undesired +60-day booking. |

Inaction is not an adequate compensation: releasing an unused desk on the day is too late for colleagues planning their week.

## Decision and review

| Item | Decision |
| --- | --- |
| Decision | ACCEPT option A, as recorded for CR-01 by the project owner. |
| Reason | It is the smallest option that satisfies the explicit date boundary and protects all entry points. |
| Owner | Jakub Černík (existing project decision record). |
| Peer challenge | NOT DONE. The earlier record named the decision owner as reviewer; that is not an independent review and is withdrawn. A teammate must challenge the 14-day assumption before this coursework item can claim full peer-review completion. |
| Stakeholder confirmation | OPEN. The source role and the 14-day value still need confirmation from the team acting as office managers. |

## C09 implementation handoff

| Item | Handoff |
| --- | --- |
| Before | Commit `2c8b9eb3accaef06c55f84f41351974a3464be1d`; TC-C08-01 and TC-C08-02 both passed on isolated SQLite. |
| Delta | Guard `create_draft` and `confirm_reservation`; configurable `BOOKING_HORIZON_DAYS`; availability-page date limit and hint; specification v0.5, BR-12, and DD-10. |
| New verification | +14 accepted; +15 refused; no row after refused create; direct far draft cannot confirm; old far request can be approved; old far reservation can be cancelled; setting override moves the boundary. |
| Regression | TC-C08-02, booking/approval/availability tests, and complete SQLite suite. |
| State | IMPLEMENTED and VERIFIED in this working tree. No migration. Human peer review, stakeholder sign-off, PostgreSQL run, and clean-checkout CI remain NOT VERIFIED. |
