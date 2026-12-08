# Architecture

How the system is built, who owns what, and why. The architecture baseline is v0.4; it was checked against specification v0.5, and the booking-horizon change added no architecture-level change.

**Docs:** [README](../README.md) · [Specification](specification.md) · Architecture · [Detailed design](detailed-design.md) · [Evidence](evidence.md) · [Risks and plan](risks.md)

## Contents

1. [Summary](#1-summary)
2. [Stack](#2-stack)
3. [Layers and rules](#3-layers-and-rules)
4. [Drivers](#4-drivers)
5. [Decision ADR-01](#5-decision-adr-01)
6. [Views](#6-views)
7. [Who guards which rule](#7-who-guards-which-rule)
8. [Change records](#8-change-records)

## 1. Summary

- One Django application, one web process, one database.
- The **service layer** is the only code that changes `Reservation.status`.
- E-mail is behind one module. A failed e-mail never changes a reservation.
- Time-driven work (expiry, no-show release, e-mail retry) runs from one management command started by cron. There is no worker and no message queue.

## 2. Stack

| Area | Choice |
| --- | --- |
| Language, framework | Python, Django 5.1 |
| Database | PostgreSQL (Supabase) through `DATABASE_URL`; SQLite when the variable is empty |
| UI | Django templates, plain HTML and CSS, a little JavaScript for the floor plan |
| Login | Django users and groups; group `Office Manager` |
| Administration | Django admin: resources and users. Existing reservations are read-only there. |
| Notifications | Django e-mail; console backend unless `EMAIL_HOST` is set |
| Scheduling | cron runs `manage.py run_scheduled_jobs` |

## 3. Layers and rules

```
reservations/
├── controllers/   requests, forms              may import: services, models
├── services/      state changes, rules, reads  may import: models, integrations
├── integrations/  e-mail delivery              may import: models
├── models/        Resource, Reservation, FailedNotification
├── templates/, static/                         pages
└── management/commands/                        seed_demo_data, run_scheduled_jobs
```

| Rule | Text | Check |
| --- | --- | --- |
| **RULE-1** | Only `services/` changes `Reservation.status`. | `tests/test_architecture.py` scans the code |
| **RULE-2** | Only `integrations/notifications.py` defines notification delivery. | same test |
| **RULE-3** | Layers import only downwards (table above). | same test, `LayerDirectionTests` |

Code outside `services/` imports from the package `reservations.services`, not from its modules.

Services by file:

| File | Content |
| --- | --- |
| `lifecycle.py` | create, confirm, cancel, check in; row locks; notify after commit |
| `approvals.py` | approve, reject, list of pending requests |
| `expiry.py` | scheduled changes: `EXPIRED`, `NO_SHOW`, `COMPLETED` |
| `rules.py` | allocation rules shared by confirm and approve |
| `permissions.py` | who is an office manager |
| `availability.py`, `floor_plan.py` | read queries |

## 4. Drivers

| ID | Driver | Source | Question for the architecture |
| --- | --- | --- | --- |
| D1 | Conflicts at the same moment | BR-02, REQ-04 | Where is the one binding decision made? |
| D2 | Approval outlives the request that started it | OP-05, BR-05 | Who owns the pending state and the later change? |
| D3 | E-mail can fail | REQ-13 | Does a failed e-mail change the result? Who retries? |
| D4 | Two roles | OP-05 | Where is the one place that says "this user may approve"? |
| D5 | Time | BR-06, BR-10 | Who owns the changes that happen without a user? |

## 5. Decision ADR-01

**Question:** Where does the delayed approval workflow live: inside the application, or in a separate worker or service?

| Criterion | A: inside the application (chosen) | B: separate worker or service |
| --- | --- | --- |
| BR-02 (D1) | one owner and one transaction | checked in two processes; needs a distributed lock or idempotent messages |
| Delayed approval (D2) | the state is a database row; the same service changes it later | the worker owns the state; a protocol between the two and its failures |
| Operation | one process, one database | second runtime, queue, monitoring |
| Testing | whole scenario in one test | integration test across the boundary |

**Decision:** A. Approval state and BR-02 belong to the same reservation, so one owner keeps them consistent without a distributed lock. A project of this size does not need a second service.

**Accepted downsides:** approval load goes through the web process and cannot be scaled alone.

**Update, 6 Dec 2026.** Two downsides from the first version are gone, as the reopen conditions asked: expiry is now proactive, and e-mails are retried. Both run from `run_scheduled_jobs`, started by cron. This is the same code base and the same service layer (RULE-1 still holds), so option A stays. The price: correct state after midnight and at 10:00 now depends on cron being set up (risk R-05 in [Risks](risks.md)).

**Reopen when:** more application instances run; e-mail needs a delivery guarantee stronger than 5 attempts; approval becomes a bottleneck.

## 6. Views

### Context

```mermaid
flowchart LR
    EMP(["Employee"])
    MGR(["Office Manager"])
    CRON(["cron"])
    SYS["Reservation System"]
    MAIL(["E-mail server"])

    EMP -->|"reserve, cancel, check in"| SYS
    MGR -->|"approve, reject"| SYS
    CRON -->|"run_scheduled_jobs"| SYS
    SYS -->|"e-mail"| MAIL
```

Login is Django's own, inside the system. There is no external identity provider.

### Static structure

```mermaid
flowchart TB
    subgraph RS["Reservation System"]
        WEB["Controllers<br/>requests and forms"]
        CMD["run_scheduled_jobs<br/>command"]
        RM["Service layer<br/>owns Reservation.status,<br/>rules, permissions"]
        NI["Notification integration<br/>e-mail, retry queue"]
    end
    DB[("Database")]
    MAIL(["E-mail server"])

    WEB --> RM
    CMD --> RM
    RM --> DB
    RM -->|"after commit"| NI
    NI --> DB
    NI --> MAIL
```

### Who owns each state change

Every change is decided by the service layer. The table says who may ask for it.

| Change | Asked by |
| --- | --- |
| create `DRAFT` | owner |
| `DRAFT → CONFIRMED` / `PENDING_APPROVAL` | owner |
| `PENDING_APPROVAL → CONFIRMED` / `REJECTED` | office manager |
| `PENDING_APPROVAL` / `DRAFT → EXPIRED` | scheduled job |
| `CONFIRMED → NO_SHOW` | scheduled job |
| `CONFIRMED → COMPLETED` | scheduled job |
| `DRAFT` / `PENDING_APPROVAL` / `CONFIRMED → CANCELLED` | owner |
| set `checked_in_at` | owner |

### Runtime

```mermaid
flowchart TB
    subgraph P1["Web process (Django)"]
        A["controllers + services + integrations"]
    end
    subgraph P2["cron, short-lived process"]
        B["manage.py run_scheduled_jobs<br/>same services"]
    end
    DB[("PostgreSQL (Supabase)")]
    MAIL(["E-mail server"])

    A --> DB
    B --> DB
    A --> MAIL
    B --> MAIL
```

### Sequence: request, competing booking, approval

```mermaid
sequenceDiagram
    actor EMP as Employee
    actor MGR as Office Manager
    participant WEB as Controllers
    participant RM as Service layer
    participant DB as Database
    participant NI as Notification integration

    EMP->>WEB: Reserve (resource needs approval)
    WEB->>RM: create_reservation
    RM->>DB: insert DRAFT, lock rows, check rules
    RM->>DB: commit PENDING_APPROVAL
    RM->>NI: notify "requested approval"
    Note over NI: a failure is stored for retry,<br/>the reservation does not change

    Note over DB: meanwhile someone else gets<br/>CONFIRMED for the same resource and day

    MGR->>WEB: Approve
    WEB->>RM: decide_approval(approve=True)
    RM->>DB: lock rows, check rules again
    alt rules fail
        RM-->>MGR: refused with the reason, request stays pending
    else rules pass
        RM->>DB: commit CONFIRMED
        RM->>NI: notify "approved"
        RM-->>MGR: approved
    end
```

### Domain model

```mermaid
classDiagram
    class User {
        username
        email
    }
    class Resource {
        name
        resource_type
        is_active
        requires_approval
    }
    class Reservation {
        reservation_date
        status
        resource_type
        checked_in_at
    }
    class FailedNotification {
        action
        attempts
        last_error
    }
    User "1" --> "0..*" Reservation : owns
    Resource "1" --> "0..*" Reservation : is booked by
    Reservation "1" --> "0..*" FailedNotification : waits for retry
```

`Reservation.resource_type` is a copy of the resource's type. It exists only so the BR-08 unique index can use it. The type of a resource cannot be changed after creation.

Logic lives in service functions, not in methods on the models, and there is no repository class. The C03 design diagram that showed them was never built; see tag `c08`.

## 7. Who guards which rule

Measured in C04, see [Evidence](evidence.md#3-concurrency-measurement).

| Rule | First guard (PostgreSQL) | Last guard (any database) |
| --- | --- | --- |
| BR-02 one user per resource and day | row lock on the **resource**, then the rule check | unique index `unique_confirmed_resource_date` |
| BR-08 one desk per user and day | row lock on the **user**, then the rule check | unique index `unique_confirmed_desk_user_date` |
| BR-04 parking needs a desk | row lock on the user, then the rule check | none |

`lock_for_allocation` takes all three locks (reservation, resource, user) in one query. SQLite has no row locks, so only the indexes hold there. PostgreSQL is the declared environment for concurrency.

The cost: bookings of the same resource, or by the same user, are handled one after another. Bookings of different resources by different users do not wait.

## 8. Change records

| When | Change | Why | Effect on behaviour |
| --- | --- | --- | --- |
| C02 | SQLite → PostgreSQL on Supabase, chosen by `DATABASE_URL` | The database must be reachable from more than one machine | none; only `settings.py` changed |
| C03 | Notifications moved to their own module, best effort | A failed notification must not change the result (D3) | none |
| after C03 | Flat files split into packages | `services.py` and `views.py` grew too large | none |
| C04 | Lock on the resource row made explicit | The lock was a side effect of `select_related`; measurement showed it is what orders competing bookings | none |
| C05 | Notification sent after commit | It was sent inside the transaction, so a rollback could still announce a change | fixed defect |
| after C06 | Packages renamed to layers: `controllers`, `services`, `models`, `integrations`; RULE-3 added | Reads like a usual Django MVC application | none |
| after C06 | BR-08 with a lock on the user row | A user could hold several desks on one day | fixed defect |
| 6 Dec 2026 | Scheduled command; e-mail with retry queue; check-in; BR-08 index; reservations read-only in admin | Plan from the C08 status report | new behaviour, specification v0.4 |
| 8 Dec 2026 | Configurable booking horizon enforced at draft creation and confirmation | CR-01 / BR-12; existing reservations remain unaffected | new guard; no schema change |

File and line references in the C03 text point to tag `c03`. That text, including the AS-IS mapping of the confirm scenario, is in tag `c08`: `docs/c03-architecture.md` and `docs/architecture-and-decisions.md`.
