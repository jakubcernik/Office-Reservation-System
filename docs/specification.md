# Specification

What the system must do: operations, reservation states and business rules. Current baseline: **v0.5** (8 Dec 2026).

**Docs:** [README](../README.md) · Specification · [Architecture](architecture.md) · [Detailed design](detailed-design.md) · [Evidence](evidence.md) · [Risks and plan](risks.md)

## Contents

1. [Project frame](#1-project-frame)
2. [Glossary](#2-glossary)
3. [Reservation states](#3-reservation-states)
4. [Operations](#4-operations)
5. [Scheduled jobs](#5-scheduled-jobs)
6. [Business rules](#6-business-rules)
7. [Actors and goals](#7-actors-and-goals)
8. [Activity diagrams](#8-activity-diagrams)
9. [Known limits and open questions](#9-known-limits-and-open-questions)
10. [Baseline history](#10-baseline-history)
11. [Change request CR-01: booking horizon](#11-change-request-cr-01-booking-horizon)

## 1. Project frame

| Item | Value |
| --- | --- |
| Domain | Desks and parking spots in company offices |
| Purpose | Employees plan office days without fighting for a desk or a parking spot in the morning |
| Users | **Employee** books and manages own reservations. **Office Manager** manages resources and decides approval requests. |
| Core concepts | Reservation, Resource (desk or parking spot), User |
| External system | E-mail server (notifications) |
| Unknown | Required capacity. The system does not handle capacity planning. |

## 2. Glossary

| Term | Meaning |
| --- | --- |
| Resource | One desk or one parking spot. One user per day at most. |
| Active resource | `Resource.is_active = True`. An inactive resource cannot be booked. |
| Reservation day | The calendar date `reservation_date`. Reservations cover whole days. |
| Allocation | A reservation that blocks the resource for others. Only `CONFIRMED` allocates. |
| Owner | The user who created the reservation. |
| Check-in | The owner states on the day that they really use the desk. |
| Deadline | 10:00 local time (Europe/Prague) on the reservation day. |

## 3. Reservation states

| State | Meaning | Blocks the resource | Final |
| --- | --- | --- | --- |
| `DRAFT` | Created, not confirmed. Not visible in the normal UI flow. Expires when its day is over. | no | no |
| `PENDING_APPROVAL` | Waits for an office manager | no | no |
| `CONFIRMED` | Valid allocation for today or a future day | **yes** | no |
| `REJECTED` | Manager said no | no | yes |
| `EXPIRED` | Nobody decided before the day ended | no | yes |
| `CANCELLED` | Owner gave it up | no | yes |
| `NO_SHOW` | Released because nobody checked in by the deadline | no | yes |
| `COMPLETED` | The day is over and the reservation was used | no | yes |

```mermaid
stateDiagram-v2
    [*] --> DRAFT : create
    DRAFT --> CONFIRMED : confirm [normal resource, rules pass]
    DRAFT --> PENDING_APPROVAL : confirm [resource needs approval, rules pass]
    PENDING_APPROVAL --> CONFIRMED : approve [manager, rules pass again]
    PENDING_APPROVAL --> REJECTED : reject [manager]
    PENDING_APPROVAL --> EXPIRED : nightly job [day is over]
    DRAFT --> EXPIRED : nightly job [day is over]
    CONFIRMED --> CONFIRMED : check in [owner, desk, on the day]
    CONFIRMED --> NO_SHOW : morning job [no check-in by 10 am]
    CONFIRMED --> COMPLETED : nightly job [day is over, was used]
    DRAFT --> CANCELLED : cancel [owner]
    PENDING_APPROVAL --> CANCELLED : cancel [owner]
    CONFIRMED --> CANCELLED : cancel [owner]
    REJECTED --> [*]
    EXPIRED --> [*]
    CANCELLED --> [*]
    NO_SHOW --> [*]
    COMPLETED --> [*]
```

Check-in does not change the state. It sets `checked_in_at` on a `CONFIRMED` reservation.

Every state except `CONFIRMED` for today or later either is final or becomes final by a scheduled job. No change is possible once the day is over (BR-11).

## 4. Operations

All operations need a logged-in user.

### OP-01 Create reservation

- **Goal:** the user books a resource for a day with one click.
- **Trigger:** **Reserve** button, `POST /reservations/create/`.
- **REQ-01:** The system creates a reservation for an existing active resource and a valid date.
- A new reservation may be for today through `BOOKING_HORIZON_DAYS` days ahead (BR-12).
- **Result:** create and confirm (OP-03) run in one transaction. The reservation ends `CONFIRMED`, or `PENDING_APPROVAL` when the resource needs approval. Notification attempts follow REQ-13.
- **Errors:** unknown or inactive resource, invalid date, a day that is over, beyond the booking horizon, or any OP-03 rule fails. Nothing is stored.
- **Code:** `services/lifecycle.py` `create_reservation`, `create_draft`.

A plain `DRAFT` can still be created through the JSON endpoint `POST /reservations` (body `{"resource_id": 1, "reservation_date": "2026-12-08"}`, answer `201 {"reservation_id": 123}`) or in Django admin. It is confirmed later with OP-03.

### OP-02 Check availability

- **Goal:** the user sees which resources are free on a day.
- **Trigger:** availability page, `GET /?date=YYYY-MM-DD`.
- **REQ-02:** The system lists active resources that have no `CONFIRMED` reservation on that day.
- **Result:** a list and a floor plan. No state changes.
- **Errors:** an invalid date falls back to today.
- **Code:** `services/availability.py` `available_resources_for_date`.

### OP-03 Confirm reservation

- **Goal:** a draft becomes a valid allocation.
- **Trigger:** called by OP-01, or **Confirm** on a draft, `POST /reservations/<id>/confirm/`.
- **REQ-03:** The system confirms a `DRAFT` only when its resource is active and no other `CONFIRMED` reservation holds the resource that day. A resource that needs approval gets `PENDING_APPROVAL` instead.
- **REQ-04:** When confirmations conflict at the same moment, at most one becomes `CONFIRMED`.
- **REQ-05:** Parking is confirmed only when the same user has a confirmed desk on the same day.
- **Preconditions:** the reservation is `DRAFT`; the caller is the owner; the day is today or later and no more than `BOOKING_HORIZON_DAYS` ahead.
- **Result:** `CONFIRMED` or `PENDING_APPROVAL`; notification attempts follow REQ-13. A desk confirmed for today after the deadline is checked in at once (BR-10).
- **Errors:** not the owner, not a draft, day is over, beyond the booking horizon, inactive resource, resource taken (BR-02), second desk that day (BR-08), parking without a desk (BR-04). On a failed confirmation the state does not change.
- **Rules:** BR-02, BR-04, BR-05, BR-08, BR-12.
- **Code:** `services/lifecycle.py` `confirm_reservation`, `services/rules.py` `ensure_can_allocate`.

### OP-04 Cancel reservation

- **Goal:** the owner gives up a reservation and frees the resource.
- **Trigger:** **Cancel** or **Withdraw request**, `POST /reservations/<id>/cancel/`.
- **REQ-06:** The system cancels the owner's reservation in state `DRAFT`, `PENDING_APPROVAL` or `CONFIRMED`.
- **Result:** `CANCELLED`. The row stays in the database. Notification attempts follow REQ-13. Cancelling a confirmed desk also cancels the owner's confirmed parking for that day.
- **Errors:** not the owner, any other state (also a second cancel), or the day is over.
- **Rules:** BR-03.
- **Code:** `services/lifecycle.py` `cancel_reservation`.

### OP-05 Decide approval request

- **Goal:** an office manager approves or rejects a request.
- **Trigger:** **Approvals** page, `GET /approvals/`, `POST /approvals/<id>/`.
- **REQ-07:** The system approves a request only when the resource is active and BR-02, BR-04 and BR-08 hold at that moment.
- **REQ-08:** On reject the request becomes `REJECTED`. This cannot be undone.
- **REQ-10:** Only an office manager can decide. Others are refused.
- **Preconditions:** the reservation is `PENDING_APPROVAL`; its day is today or later.
- **Result:** `CONFIRMED` or `REJECTED`; notification attempts follow REQ-13.
- **Errors:** the rules fail (the request stays `PENDING_APPROVAL`), the day is over, another state, not a manager.
- **Rules:** BR-05, BR-06, BR-07.
- **Code:** `services/approvals.py` `decide_approval`.

### OP-06 Check in

- **Goal:** the owner keeps the desk by showing they are in the office.
- **Trigger:** **Check in** button, `POST /reservations/<id>/check-in/`.
- **REQ-11:** The owner can check in to their `CONFIRMED` desk reservation on the reservation day. The system stores the time. The state stays `CONFIRMED`.
- **Errors:** not the owner, not a confirmed desk, another day. A second check-in changes nothing.
- **Rules:** BR-09.
- **Code:** `services/lifecycle.py` `check_in`.

## 5. Scheduled jobs

One command runs all four jobs: `python manage.py run_scheduled_jobs`. Cron starts it; see the [README](../README.md#scheduled-jobs). Pages no longer trigger any of this.

| Job | Requirement | When to run | Code |
| --- | --- | --- | --- |
| Expire requests and drafts | **REQ-09:** A `PENDING_APPROVAL` request becomes `EXPIRED` once its day is over; notification attempts follow REQ-13. A forgotten `DRAFT` expires the same way, without a notification. | shortly after midnight | `services/expiry.py` `expire_stale_approvals` |
| Release no-shows | **REQ-12:** After the deadline, `CONFIRMED` desks without check-in become `NO_SHOW`, together with the same user's `CONFIRMED` parking for that day. Notification attempts follow REQ-13. Days missed by an earlier run are caught up. | at 10:00 | `services/expiry.py` `release_no_shows` |
| Complete past days | **REQ-14:** A `CONFIRMED` reservation that was used becomes `COMPLETED` once its day is over. No e-mail. | shortly after midnight | `services/expiry.py` `complete_past_reservations` |
| Retry e-mails | **REQ-13:** For each state change, attempt an e-mail through the configured backend when the owner has an e-mail address. A missing address creates no mail or retry record. A failed send never changes the reservation and is retried up to 5 total attempts. | every run | `integrations/notifications.py` `retry_failed_notifications` |

## 6. Business rules

| ID | Rule | Enforced by |
| --- | --- | --- |
| **BR-01** Whole days | A reservation covers one calendar day. Two reservations compete when resource and day are the same. | data model |
| **BR-02** One user per resource and day | Two `CONFIRMED` reservations of one resource on one day never exist. Only `CONFIRMED` blocks. | rule check under a lock on the resource row; unique index `unique_confirmed_resource_date` as the last guard |
| **BR-03** Cancelling | Only the owner cancels, only from `DRAFT`, `PENDING_APPROVAL` or `CONFIRMED`, and only until the day is over. It cannot be undone. | `cancel_reservation` |
| **BR-04** Parking needs a desk | Parking is confirmed only when the same user has a confirmed desk that day. The rule is checked at confirmation and approval. When the desk is cancelled or released later, the parking for that day goes with it. | `ensure_can_allocate`, `cancel_reservation`, `release_no_shows` |
| **BR-05** Approval | A resource with `requires_approval` (off by default, set by the manager) is not confirmed directly. Confirming creates a request. | `confirm_reservation` |
| **BR-06** Expiry | A request or a draft expires at the end of its reservation day. A request whose day is over cannot be approved, even before the job marks it `EXPIRED`. | scheduled job; check in `decide_approval` |
| **BR-07** Approval checks again | Approval is a new allocation, so BR-02, BR-04 and BR-08 are checked again. When they fail, the request stays pending so the manager can reject it. | `decide_approval` calls `ensure_can_allocate` |
| **BR-08** One desk per user and day | A user holds at most one confirmed desk per day. Parking does not count. | rule check under a lock on the user row; unique index `unique_confirmed_desk_user_date` as the last guard |
| **BR-09** Check-in | Only desks are checked in, only by the owner, only on the reservation day. | `check_in` |
| **BR-10** No-show release | After 10:00 a desk without check-in is released (`NO_SHOW`). The same user's parking for that day goes with it. A desk confirmed for today after 10:00 counts as checked in, so a released desk cannot be taken back and kept without check-in. | scheduled job `release_no_shows`; `allocate` |
| **BR-11** A day that is over is closed | A past day cannot be reserved, confirmed, approved or cancelled. A used `CONFIRMED` reservation becomes `COMPLETED`. | checks in the services; scheduled job `complete_past_reservations` |
| **BR-12** Booking horizon | New drafts and confirmations are allowed from today through today + `BOOKING_HORIZON_DAYS` (inclusive). The default is 14; the limit is read from configuration. Existing reservations beyond the limit remain valid and can be approved or cancelled. | `create_draft` and `confirm_reservation` |

Office managers are staff accounts or members of the group `Office Manager` (`services/permissions.py`).

## 7. Actors and goals

```mermaid
flowchart LR
    EMP(["Employee"])
    MGR(["Office Manager"])
    CRON(["Scheduler (cron)"])
    MAIL(["E-mail server"])

    subgraph SYS["Reservation system"]
        UC1(("Reserve a resource"))
        UC2(("Check availability"))
        UC4(("Cancel reservation"))
        UC6(("Check in"))
        UC5(("Decide approval request"))
        UC7(("Expire requests,<br/>release no-shows,<br/>retry e-mails"))
    end

    EMP --> UC1
    EMP --> UC2
    EMP --> UC4
    EMP --> UC6
    MGR --> UC5
    MGR --> UC2
    CRON --> UC7

    UC1 -.->|e-mail| MAIL
    UC4 -.->|e-mail| MAIL
    UC5 -.->|e-mail| MAIL
    UC7 -.->|e-mail| MAIL
```

## 8. Activity diagrams

The order of checks below is binding. The first failed check is the one reported.

**Confirm reservation (OP-03)**

```mermaid
flowchart TD
    A([start]) --> O{Caller is the owner?}
    O -->|no| X[Refuse, state unchanged] --> Z([end])
    O -->|yes| C{State is DRAFT?}
    C -->|no| X
    C -->|yes| T{Day is today or later?}
    T -->|no| X
    T -->|yes| D{Resource active?}
    D -->|no| X
    D -->|yes| E{Another CONFIRMED<br/>for resource and day?}
    E -->|yes| X
    E -->|no| F{Desk, and user already<br/>has a desk that day?}
    F -->|yes| X
    F -->|no| G{Parking, and user<br/>has no desk that day?}
    G -->|yes| X
    G -->|no| H{Resource needs approval?}
    H -->|yes| P[Store PENDING_APPROVAL] --> N[Attempt e-mail per REQ-13] --> Z
    H -->|no| I[Store CONFIRMED] --> J{Database indexes pass?}
    J -->|no| X
    J -->|yes| N
```

**Decide approval request (OP-05)**

```mermaid
flowchart TD
    A([start]) --> B{Caller is a manager?}
    B -->|no| X[Refuse, state unchanged] --> Z([end])
    B -->|yes| C{State is PENDING_APPROVAL?}
    C -->|no| X
    C -->|yes| D{Day is today or later?}
    D -->|no| X
    D -->|yes| E{Approve?}
    E -->|no| R[Store REJECTED] --> N[Attempt e-mail per REQ-13] --> Z
    E -->|yes| F{Same rule checks as OP-03 pass?}
    F -->|no| X
    F -->|yes| G[Store CONFIRMED] --> N
```

**Release no-shows (10:00 job)**

```mermaid
flowchart TD
    A([start]) --> B{Local time is 10:00 or later?}
    B -->|yes| C[Find CONFIRMED desks<br/>without check-in,<br/>for today and earlier days]
    B -->|no| C2[Find them for<br/>earlier days only] --> D
    C --> D[Add CONFIRMED parking of the<br/>same users and days]
    D --> E[Store NO_SHOW for each] --> F[Attempt e-mail per REQ-13] --> Z
```

## 9. Known limits and open questions

- **`DRAFT` is not visible in the normal flow.** The UI creates and confirms in one step (decision of 26 Sep 2026). Draft and confirm stay separate in the service layer and can be shown through the JSON endpoint or admin.
- **Jobs need cron.** Without it, requests and used reservations keep their state after their day (they still cannot be approved, confirmed or cancelled) and no desk is released.
- **Check-in is a click, not proof of presence.** The system trusts the user.
- **A late booking counts as check-in.** This also holds when a manager approves a desk request for today after 10:00, although the owner did not click anything.
- **Capacity** is still unknown.
- **Cancel deadline** is the end of the day: whole-day reservations have no start time.

## 10. Baseline history

| Baseline | Date | What changed |
| --- | --- | --- |
| v0.1 | 26 Sep 2026 | Four operations (create, availability, confirm, cancel), BR-01 to BR-04. |
| v0.2 | 26 Sep 2026 | Approval process: OP-05, states `PENDING_APPROVAL`, `REJECTED`, `EXPIRED`, BR-05 to BR-07. Pending requests can be cancelled. |
| v0.3 | 26 Sep 2026 | Reserve with one click: create and confirm in one transaction. A failed check leaves nothing behind. |
| after C06 | 1 Nov 2026 | BR-08 one desk per user and day (found defect). |
| v0.4 | 6 Dec 2026 | Check-in (OP-06, BR-09), no-show release (`NO_SHOW`, BR-10), expiry by a scheduled job instead of on page load, e-mail notifications with retry (REQ-13), database guard for BR-08, owner check for confirm moved into the service. State model review: final state `COMPLETED`, drafts expire, past days are closed (BR-11), cancelling a desk cancels its parking, late booking counts as check-in. |
| **v0.5** | 8 Dec 2026 | CR-01 implemented: configurable 14-day booking horizon for new drafts and confirmations (BR-12); existing reservations are preserved. |

The full Czech text of v0.1 to v0.3, including the impact analysis of the approval change, is in git tag `c08`, file `docs/intent-and-change.md`.

## 11. Change request CR-01: booking horizon

A controlled change (course step C08). **Status: accepted and implemented; independent peer review remains open.** See the [change card](intent-and-change.md) and [baseline/evidence record](evidence-and-evolution.md).

### Request

| Item | Value |
| --- | --- |
| Source | Office Manager role, played by the team. To be confirmed by the team before the decision is final. |
| Need | A desk booked weeks ahead "just in case" is blocked for everyone until 10:00 on that day. Colleagues who plan their week cannot use it. |
| Before | commit `2c8b9eb3accaef06c55f84f41351974a3464be1d`, specification v0.4, schema `reservations.0003`. Any day from today on could be reserved, with no upper limit. Re-run as TC-C08-01 in [C08 evidence](evidence-and-evolution.md). |
| New behaviour | A resource can be reserved at most 14 days ahead. |
| In scope | The Reserve button, the JSON endpoint, confirming a draft. |
| Out of scope | Other limits per role, a quota of reservations per user, a new date picker. Reservations that already exist beyond the limit stay valid. |

### Acceptance conditions

"Today" is the server date in Europe/Prague.

| ID | Kind | Condition |
| --- | --- | --- |
| AC-01 | positive | A reservation for today up to today + 14 days succeeds when all other rules hold. |
| AC-02 | negative | A reservation for today + 15 days or later is refused. Nothing is stored. The message says how far ahead booking is allowed. |
| AC-03 | boundary | Exactly today + 14 is allowed. Exactly today + 15 is refused. |
| AC-04 | regression | BR-02, BR-04, BR-08 and the past-day rule (BR-11) behave as before. |
| AC-05 | existing data | A reservation made earlier for a day beyond the limit keeps its state. It can still be cancelled, approved, checked in and released. |
| AC-06 | all entry points | A draft for a day beyond the limit cannot be created through the JSON endpoint and cannot be confirmed, however it was created. |

### Impact

Method: start from AC-02, find the owner of the decision (`create_draft` and `confirm_reservation` in `services/lifecycle.py`), then follow every caller and every other writer of `Reservation`.

| Area | Impact and why | Verdict | Action | Proof when done |
| --- | --- | --- | --- | --- |
| Specification, rules | New rule BR-12; OP-01 and OP-03 get a new error | CHANGE | write BR-12, extend the two operations, baseline v0.5 | reviewed text |
| State model | No new state and no new transition; only a new guard on create and confirm | NO IMPACT | – | state diagram unchanged |
| Architecture, ownership | The service layer already owns the decision. Writers: Reserve page and JSON endpoint (both through `create_draft`), admin "add" (writes a `DRAFT` without the service). | CHECK | guard also in `confirm_reservation`, so a draft from admin cannot become an allocation | test for a far draft created directly in the database |
| Detailed design | Contract of `confirm_reservation` and the decision table get one more failure | CHANGE | new decision DD-10, new table row | unit test |
| Data, schema | No new column, no migration. Rows beyond the limit may exist. | CHECK | decide their fate: kept (AC-05) | test with a row stored beyond the limit |
| Pages and JSON endpoint | The availability page still offers Reserve for far days; the user would only learn after the click | CHECK | hide the button or show the limit on the page | page test |
| Approval | Approving a request does not apply the limit (AC-05) | CHECK | – | test: far request stored before the change can be approved |
| Configuration | The limit should not be a number hidden in the code | CHANGE | setting `BOOKING_HORIZON_DAYS`, default 14, in the README table | test with a changed setting |
| Existing tests | `test_quality_concurrency` books 30 to 60 days ahead, `test_walking_skeleton` books in 2099. Both would start failing. | CHANGE | move their dates inside the limit | whole suite on SQLite and PostgreSQL |
| Scheduled jobs | They work with today and past days only | NO IMPACT | – | – |
| Release, recovery | No migration; changing the limit uses configuration, while removing the rule requires a code rollback | CHECK | Document the setting and rollback boundary | `makemigrations --check --dry-run`; no migration |
| Users, operation | People who book far ahead today get a refusal | CHECK | announce the limit before release | note in the release record |

### Options

| Option | Meets the conditions? | Benefit | Cost and risk | How to verify |
| --- | --- | --- | --- | --- |
| **A: fixed horizon in the service** | yes | small change in one place; easy to explain; one setting turns it off | someone with a real long-term need (visitor, planned event) is blocked; needs a manager workaround later | boundary tests at +14 and +15; regression TC-C08-02 |
| **B: quota of future desk reservations per user** (for example 10) | no: AC-02 and AC-03 are about days, and one desk can still be blocked two months ahead | fairer to heavy users | needs counting under concurrency, like BR-08; harder to explain | quota tests and a concurrency run |
| **C: no code change** | no | free; check-in already frees unused desks | the desk is free only from 10:00 on the day, too late for planning; the need stays | TC-C08-01 keeps passing, which is the problem |

Doing nothing leaves the need unanswered: the no-show release helps on the day, not during planning.

### Decision

| Item | Value |
| --- | --- |
| Decision | **ACCEPT option A** |
| Reason | It is the only option that meets AC-02 and AC-03, and the smallest one. |
| Owner | Jakub Černík; approved 6 Dec 2026 |
| Peer reviewer, challenged assumption | Independent review not performed. The earlier record named the decision owner as reviewer; that is not independent and is withdrawn. |
| Date | 6 Dec 2026 (owner decision); implementation evidence added 8 Dec 2026 |

### Hand-over to C09

| Item | Content |
| --- | --- |
| Before | commit `6bce0af`; TC-C08-01 and TC-C08-02, both PASS |
| Smallest change | Guard in `create_draft` and `confirm_reservation`; setting `BOOKING_HORIZON_DAYS`; date picker limit and availability-page hint; BR-12 and DD-10 |
| New tests | +14 accepted, +15 refused and nothing stored (page and JSON endpoint); a far draft cannot be confirmed; an existing far reservation can still be cancelled and an existing pending request approved; an overridden setting moves the boundary |
| Regression | TC-C08-02; TC-C08-01 changes: the +60-day attempt is now refused; full SQLite suite |
| State | **IMPLEMENTED and VERIFIED** in the working tree; see [evidence](evidence-and-evolution.md). No schema migration. |
| Open | Independent peer review and stakeholder confirmation that 14 days is right; the owner has not claimed either as complete. |
