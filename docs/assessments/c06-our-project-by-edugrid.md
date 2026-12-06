# C06 assessment of our project, by team EduGrid

The peer assessment form team EduGrid filled in about the Office Reservation System. English summary of the Czech original (tag `c08`, `docs/SWI_C06_Assessment_Form_Vyplnene.md`).

**Docs:** [README](../../README.md) · [Evidence](../evidence.md) · [The assessment we wrote](c06-rent-a-partner-by-us.md)

## Contents

- [Basics](#basics)
- [Checklist](#checklist)
- [Findings](#findings)
- [Our answers](#our-answers)

## Basics

| Item | Value |
| --- | --- |
| Assessing team | EduGrid |
| Assessed project | Office Reservation System |
| Assessed tag | `c06` |
| Date | 26 Oct 2026 |

## Checklist

Answers: YES / PARTLY / NO / N/A. Every item was answered **YES**.

| ID | Question | Evidence named by the assessors |
| --- | --- | --- |
| B1 | Same identified baseline for docs, code and tests | baselines v0.1 and v0.2 in the specification; tests run against tag `c06`; handover section in the README |
| B2 | Product or tests can be run | 66 tests OK on SQLite; PostgreSQL run through `TEST_DATABASE_URL` |
| R1 | Operation has input, precondition and postcondition (OP-03) | trigger, preconditions, resulting state and state change are written |
| R2 | Business rule is unambiguous (BR-02) | no two `CONFIRMED` for one resource and day; check plus database index |
| R3 | Operation and rule agree with the state model | state diagram matches OP-03 and BR-02 |
| R4 | Implementation follows the specification | `confirm_reservation`, `ensure_can_allocate`, `allocate`; C05 tests |
| R5 | Suitable verification evidence exists | three named tests and the C04 measurement |
| A1 | Responsibility and owner are explicit | the service layer owns all state changes |
| A2 | Code ownership matches the architecture | state changes only in the services; `test_architecture.py` |
| A3 | Interaction matches the real call path | sequence diagram matches controller → confirm → allocate → notify after commit |
| A4 | Decision matches the implementation (ADR-01) | no approval worker; expiry on read; notifications in their own module |
| Q1 | Criterion can be evaluated | threads, rounds and expected results are exact |
| Q2 | Measurement uses the right context | PostgreSQL 15; skipped on SQLite |
| Q3 | Decision follows the measurement | explicit resource lock plus index passes all 10 rounds |
| D1 | Design intent is explicit | responsibilities, contract, algorithm, order of checks |
| D2 | Design matches the implementation | explicit lock, read-only rule check, notify after commit |
| D3 | Tests can be derived from the design | `test_confirmation_dd.py` covers DD-1 to DD-7 |
| D4 | Branches, boundaries, states and failures are verified | inactive resource, conflict, parking rule, race, rollback, notification, wrong states |
| D5 | The chosen test has a meaningful expected result | lost race: one `CONFIRMED`, the other gets `ReservationError` |

## Findings

| ID | Claim | Expected | Observed | Result |
| --- | --- | --- | --- | --- |
| F1 | The UI follows the v0.2 state diagram | create and confirm are separate steps | the UI does both in one action (v0.3) | verified finding |
| F2 | Notification is sent after commit | `transaction.on_commit` is used | the original code notified inside the transaction | verified finding |
| F3 | The database index holds concurrency | the index catches conflicts | on PostgreSQL the resource lock decides; the index is the last guard | verified finding |

## Our answers

| Finding | Answer | Action |
| --- | --- | --- |
| F1 | accepted | no change; the one-click flow is a documented team decision |
| F2 | accepted | fixed with `notify_after_commit` |
| F3 | accepted | explicit `lock_for_allocation` kept as the binding place |

Details and commits: [Evidence, section 7](../evidence.md#7-findings-and-what-we-did).
