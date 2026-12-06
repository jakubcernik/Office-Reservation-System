# C06 assessment of Rent a Partner, by our team

The peer assessment form we filled in about another team's project. English summary of the Czech original (tag `c08`, `docs/SWI_C06_Assessment_Form_CZ_v4.md`).

**Docs:** [README](../../README.md) · [Evidence](../evidence.md) · [The assessment of our project](c06-our-project-by-edugrid.md)

## Contents

- [Basics](#basics)
- [Summary](#summary)
- [Checklist](#checklist)
- [Findings](#findings)
- [Owner answers](#owner-answers)

## Basics

| Item | Value |
| --- | --- |
| Assessing team | Office Reservation System |
| Assessed team | Rent a Partner (Pavel Marszalek, Tobias Janča) |
| Project | <https://github.com/palcat13/SWI-Projekt> |
| Assessed commit | `51111fa` |
| Date | 25 Oct 2026 |

## Summary

The project is done with care. Specification, architecture and detailed design follow each other and match the code. When the team found an error in an older claim, they corrected it with a date and left the old text struck through. We found four things to improve. The most important is F1: when a notification fails, the user gets error 500 although the reservation was confirmed.

We read the code and documents. We did not run the tests ourselves.

## Checklist

Answers: YES / PARTLY / NO / N/A.

| ID | Question | Answer | Comment |
| --- | --- | --- | --- |
| B1 | Same baseline for docs, code and tests | YES | all in commit `51111fa`; later corrections carry a date |
| B2 | Product or tests can be run | PARTLY | README describes install, `pytest`, the architecture check and a demo; commit `4069177` reports 80 passing tests; not run by us |
| R1 | Operation has input, precondition, postcondition (OP-03 confirm) | YES | inputs, preconditions, result and all error answers with HTTP codes |
| R2 | Rule is unambiguous (BR-02 no overlap, REQ-04 concurrency) | YES | exact overlap definition; blocking states listed; one function in the code |
| R3 | Rule agrees with the state model | YES | state table and diagram match, including the approval branch |
| R4 | Implementation follows the specification | YES | same order of checks, same error codes; SQLite `IMMEDIATE` transactions for concurrency |
| R5 | Verification evidence exists | YES | example tests; a test sends two real HTTP requests at once and expects one `409 OVERLAP` |
| A1 | Responsibility and owner are explicit | YES | each responsibility has a module; each state change has an owner |
| A2 | Code ownership matches | PARTLY | true in application code; Django admin can change the state by hand (F2) |
| A3 | Interaction matches the call path | PARTLY | the diagram says the client gets 200 and then the notification is sent; in fact the notification runs before the answer and its error breaks the answer (F1) |
| A4 | Decision matches the implementation | PARTLY | ADR-01 matches; the check script does not see admin (F2); an older decision about login was never updated (F3) |
| Q1 | Criterion can be evaluated | YES | clear result, checked by a test |
| Q2 | Measurement uses the right context | PARTLY | real HTTP requests and a file database: good. Only two requests and an artificial 0.2 s delay; the stated 5 s limit was derived, not measured |
| Q3 | Decision follows the measurement | YES | first run showed error 500 instead of 409; `BEGIN IMMEDIATE` was turned on and measured again |
| D1 | Design intent is explicit (approval policy) | YES | responsibilities with reasons, contract, two named properties |
| D2 | Design matches the implementation | YES | two mismatches found and fixed by the team itself |
| D3 | Tests can be derived from the design | YES | each test is linked to a part of the design |
| D4 | Branches and boundaries are verified | PARTLY | no test for a deadline that expires exactly now (F4) |
| D5 | The chosen test has a meaningful expected result | YES | checks that pending requests split into valid and expired with no rest and no overlap |

The repository has no separate C04 part, so Q1–Q3 assess the closest thing: the concurrency measurement in the ADR-01 appendix.

## Findings

| ID | Finding | Expected | Observed | Result and advice |
| --- | --- | --- | --- | --- |
| F1 | A failed notification gives the user error 500 although the reservation is confirmed | reservation stays confirmed and the user gets 200 | `transaction.on_commit()` is used without `robust=True`; the exception goes up through the view. The user retries and gets 409. The existing test checks only the database. | **verified.** Use `robust=True` or catch and log the error; add a test for the HTTP answer; fix the diagram. |
| F2 | The state can be changed in Django admin outside the lifecycle module | the state cannot be changed elsewhere, or the exception is written down | admin has no read-only fields; the check script scans Python code only | **verified.** Make `status` and related fields read-only in admin, or name admin as an exception. |
| F3 | Without login a customer can approve their own request | identity is checked, or the documents say the rule is not enforced yet | login is off; the client sends the acting user's ID in the request body. The team knows the risk, but the older decision and BR-04 still read as if it were enforced. | **verified, low severity.** Mark the old decision as replaced and add a note to BR-04. |
| F4 | No test for a deadline that expires exactly now | the boundary case is tested | tests use deadlines one hour or one second away; changing `>` to `>=` would pass every test | **verified.** Add a request with the deadline exactly now. |
| F5 | Suspected double booking under concurrency | a lock or a database constraint exists | no row lock and no constraint, but SQLite runs with `IMMEDIATE` transactions, so the second confirmation waits and sees the overlap; a test proves it | **rejected.** The rule holds on SQLite, which the project uses; the limits are documented. |

Finding F2 is the same weakness we later found in our own admin (risk R-01 in [Risks](../risks.md)).

## Owner answers

Not filled in by the assessed team at the time of writing.
