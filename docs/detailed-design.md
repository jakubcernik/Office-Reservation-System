# Detailed design: Confirm Reservation

Design of the one unit the course asks to design in detail (C05): confirming a reservation.

**Docs:** [README](../README.md) · [Specification](specification.md) · [Architecture](architecture.md) · Detailed design · [Evidence](evidence.md) · [Risks and plan](risks.md)

## Contents

1. [Scope](#1-scope)
2. [Responsibilities and owners](#2-responsibilities-and-owners)
3. [Contracts](#3-contracts)
4. [Sequence](#4-sequence)
5. [Decision table](#5-decision-table)
6. [Design decisions](#6-design-decisions)
7. [Left to the code](#7-left-to-the-code)

## 1. Scope

| Item | Value |
| --- | --- |
| Unit | Confirm Reservation, inside the service layer |
| Code | `services/lifecycle.py`: `create_reservation`, `create_draft`, `confirm_reservation`, `lock_for_allocation`, `allocate`, `notify_after_commit`. `services/rules.py`: `ensure_can_allocate`. |
| Requirements | REQ-01, REQ-03, REQ-04, REQ-05, REQ-07 |
| Rules | BR-02, BR-04, BR-05, BR-07, BR-08, BR-12 |

Outside the unit: the manager's decision (`services/approvals.py`), cancel, check-in. Approval uses the same `lock_for_allocation`, `ensure_can_allocate`, `allocate` and `notify_after_commit`.

## 2. Responsibilities and owners

| # | Responsibility | Owner | Why there |
| --- | --- | --- | --- |
| R1 | Allow the change only for the owner and only from `DRAFT` | `confirm_reservation` | only the service layer changes the state (RULE-1) |
| R2 | Check the allocation rules | `ensure_can_allocate` | one function for confirm and approve (BR-07); it only reads, so it is easy to test alone |
| R3 | Choose the target state, `CONFIRMED` or `PENDING_APPROVAL` | `confirm_reservation` | BR-05 |
| R4 | Store `CONFIRMED` and survive a race | `lock_for_allocation`, `allocate`, two unique indexes | two requests can pass the check at the same moment |
| R5 | Announce the change only after it is stored | `notify_after_commit` → `notify_reservation_event` | when to announce is the service's decision; how to deliver is the integration's |
| R6 | Leave nothing behind after a failure in the one-click flow | `create_reservation` | create and confirm must be one atomic step |

## 3. Contracts

```
ensure_can_allocate(reservation) -> None

Before:  resource and user are loaded; the caller holds the locks from lock_for_allocation
After:   nothing is written
Fails with ReservationError, first failed check wins:
  1. "The selected resource is no longer active."
  2. "The selected resource is already confirmed for that date."   BR-02
  3. "You already have a desk reserved for that date."             BR-08
  4. "Parking requires a confirmed desk reservation ..."           BR-04
```

```
confirm_reservation(reservation, *, actor) -> Reservation

Before:  the reservation exists
After:   CONFIRMED, or PENDING_APPROVAL when resource.requires_approval;
         one notification is scheduled for the commit
On failure: the state stays as it was, nothing is announced
Fails with ReservationError:
  - "You can only confirm your own reservation."
  - "Only draft reservations can be confirmed."
  - "That day is already over."
  - every failure of ensure_can_allocate
  - a lost race on a database index, reported with the BR-02 or BR-08 message
```

```
lock_for_allocation(reservation) -> Reservation      call inside a transaction

Returns the freshly loaded reservation. The rows of the reservation, its resource
and its user stay locked until the transaction ends. No effect on SQLite.
```

```
allocate(reservation) -> None                        call inside a transaction, after the rule check

Stores CONFIRMED. A desk for today stored after the 10:00 deadline is checked in
at the same time. An IntegrityError from an index becomes ReservationError,
so callers never see a database error.
```

## 4. Sequence

One-click flow: the user reserves a parking spot that needs no approval.

```mermaid
sequenceDiagram
    participant V as controller
    participant L as lifecycle
    participant R as rules
    participant DB as database
    participant N as notifications

    V->>L: create_reservation(user, resource, date)
    Note over L,DB: transaction starts
    L->>DB: insert Reservation (DRAFT)
    L->>DB: lock_for_allocation: lock reservation, resource, user
    L->>L: actor is owner? state is DRAFT?
    L->>R: ensure_can_allocate
    R->>DB: active? taken? second desk? desk for parking?
    alt a rule fails
        R-->>L: ReservationError
        Note over L,DB: rollback, the draft is gone (R6)
        L-->>V: ReservationError
    else rules pass
        L->>DB: allocate: update to CONFIRMED (indexes checked)
        L->>L: notify_after_commit("confirmed")
        Note over L,DB: commit
        L->>N: notify_reservation_event("confirmed")
        N-->>L: sent, or stored for retry (result ignored)
        L-->>V: Reservation (CONFIRMED)
    end
```

## 5. Decision table

| Owner | State | Day over | Active | Taken | Second desk | Parking without desk | Needs approval | Result |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| no | – | – | – | – | – | – | – | error "your own reservation" |
| yes | not `DRAFT` | – | – | – | – | – | – | error "Only draft" |
| yes | `DRAFT` | yes | – | – | – | – | – | error "already over" |
| yes | `DRAFT` | no | no | – | – | – | – | error "no longer active" |
| yes | `DRAFT` | no | yes | yes | – | – | – | error "already confirmed" |
| yes | `DRAFT` | no | yes | no | yes | – | – | error "already have a desk" |
| yes | `DRAFT` | no | yes | no | no | yes | – | error "Parking requires" |
| yes | `DRAFT` | no | yes | no | no | no | yes | `PENDING_APPROVAL` |
| yes | `DRAFT` | no | yes | no | no | no | no | `CONFIRMED` |

Before allocation checks, a draft beyond `localdate() + BOOKING_HORIZON_DAYS` is refused with `ReservationError`; the boundary is inclusive. `create_draft` applies the same guard, while approval and existing non-draft reservations are unaffected (DD-10).

## 6. Design decisions

The tests refer to these IDs; see [Evidence](evidence.md#4-detailed-design-verification).

| ID | Decision |
| --- | --- |
| DD-1 | Only a `DRAFT` can be confirmed. Any other state stays unchanged. |
| DD-2 | `ensure_can_allocate` only checks. It never writes. |
| DD-3 | Checks run in a fixed order (active, taken, second desk, parking) and the first failure is reported. For BR-04 only the user's **own confirmed** desk on the **same day** counts. |
| DD-4 | Rules are checked **before** the approval branch. A taken resource cannot even be requested. |
| DD-5 | Competing allocations of one resource wait on the resource row lock; the second is refused by the rule check. If two ever pass together, the database index decides and the loser gets `ReservationError`. The same holds for BR-08 with the user row lock and its index. |
| DD-6 | The notification goes out after the commit. After a rollback there is none. A failed delivery does not change the result. |
| DD-7 | In the one-click flow nothing stays in the database after an error. |
| DD-8 | The owner check is part of `confirm_reservation` (argument `actor`), the same way as in cancel and check-in. Added 6 Dec 2026; before that the controller did it. |
| DD-9 | A day that is over cannot be confirmed. Added 6 Dec 2026. |
| DD-10 | New drafts and draft confirmations stop at `localdate() + BOOKING_HORIZON_DAYS`, inclusive. The check is in the service, so every caller is covered; manager approval and operations on reservations created before the rule are not limited. |

## 7. Left to the code

- exact error texts (tests check only the key part);
- the shape of ORM queries;
- the wording of e-mails and log lines;
- SQLite, used for development and default tests, has no row locks; only the indexes hold there.
