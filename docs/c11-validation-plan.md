# C11 — Reservation System validation plan

- **Plan revision:** C11 draft 1, preparation only
- **Product snapshot:** `221159d64679ccb5f94d3b46ab3ef476507b40be` (`main`)
- **C11 status:** preparation completed. C12 Method A was later run with external participant P1; results are recorded in [evidence-and-evolution.md](evidence-and-evolution.md).

## 0. Shared study context

| Item | Plan |
| --- | --- |
| Product | [Office Reservation System](https://github.com/jakubcernik/Office-Reservation-System), specification v0.5, product snapshot above. |
| Runtime | Local preparation environment: Python 3.13.2 and Django 5.1.15; dependencies are pinned in `requirements-lock.txt`. |
| Intended users | Employees reserve their own office desk and, if needed, parking by calendar day. An Office Manager manages approval-gated resources and decides pending requests. |
| Main user goal | Secure the right resource for the intended day and know whether it is actually confirmed—not merely whether a form was submitted. |
| Actual interface | Django web UI: availability and floor plan at `/`, “My reservations” at `/mine/`, and manager requests at `/approvals/`. Registration is at `/accounts/register/`. The interface is English (`en-us`). |
| Actual state contract | A normal resource is confirmed immediately when reserved. A resource marked as requiring approval becomes `PENDING_APPROVAL`; only an Office Manager can approve it to `CONFIRMED` or reject it. Only `CONFIRMED` blocks availability. Employees may cancel their own future `DRAFT`, `PENDING_APPROVAL`, or `CONFIRMED` reservation. Parking requires the same user's confirmed desk on the same day. |
| Date rules | Reservations cover whole local dates. Set `T1 = Europe/Prague local date + 2 days` and `T2 = local date + 3 days`; write the resulting ISO dates on the session sheet before the session. Both are safely within the default inclusive 14-day booking horizon. |
| Participant | Prefer an employee or office administrator familiar with office planning. If a student from another team participates, record them as a **proxy**, not a representative customer. Do not generalize one person's result to all employees. |
| User documentation | There is no separate end-user manual. Participants receive only the relevant card in [c11-participant-materials.md](c11-participant-materials.md) and can use visible UI labels/messages. `README.md`, the specification, source code, and this internal plan are not participant instructions. |
| Independent outcome check | The observer records the participant's belief and visible message separately from a private read-only DB read of reservation ID, owner, resource, date, status, and (where relevant) `checked_in_at`; also query availability for that date. A toast, redirect, or participant statement alone does not establish persistence. |
| Privacy and boundary | Use synthetic usernames, blank email addresses, and no real employee or reservation data. Do not send real email. A short local study tests the selected tasks on this snapshot; it does not establish production reliability, population usability, or formal customer acceptance. |

### Isolated setup and reset

Use the existing application; add no UI, feature, or cloud dependency. Keep the study database outside the repository. Set the environment **before every management command** so `.env` or the default `db.sqlite3` cannot point the study at ordinary project data.

Windows PowerShell from the repository root:

```powershell
# Only on a fresh checkout:
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt

$studyDir = Join-Path $env:TEMP ("ors-c11-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $studyDir | Out-Null
$dbPath = Join-Path $studyDir "study.sqlite3"
$env:DATABASE_URL = "sqlite:///$($dbPath.Replace('\','/'))"
$env:DJANGO_USE_SQLITE = "false"
$env:DJANGO_DEBUG = "true"
$env:DJANGO_ALLOWED_HOSTS = "127.0.0.1,localhost"
$env:EMAIL_HOST = ""

.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py migrate --noinput
.\.venv\Scripts\python.exe manage.py seed_demo_data --desks 3 --parking-spots 1
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Use `createsuperuser` only for a synthetic bootstrap account `c11_setup_admin`; it is not a participant. Register `c11_employee` and `c11_manager` through `/accounts/register/`, then use `/admin/` to add `c11_manager` to the `Office Manager` group. The application allows that group to decide requests without making the participant a site superuser. Leave all test email addresses blank and keep `EMAIL_HOST` empty. The seed command should create `A01`–`A03`, `P01`, `VED-01` (approval required), and `P-VIP` (approval required), with zero reservations unless explicitly prepared below. The C11 setup preflight on an isolated temporary database observed exactly these six resources and zero reservations; it was then removed. This is a setup check only, **not** a user-study result.

Make a fresh isolated database for each method/session from the same empty setup. Prepare only the rows specified by that method. Do not use `seed_demo_data --force`, reset while anyone is using the app, or run the study against the repository's ordinary `db.sqlite3` or a shared database. After preserving the required evidence, stop the server and delete only that session's explicit temporary directory.

For private readback, use a read-only Django shell query after the participant finishes:

```python
from reservations.models import Reservation
from reservations.services import available_resources_for_date

Reservation.objects.filter(pk=reservation_id).values(
    "id", "user__username", "resource__name", "reservation_date", "status", "checked_in_at"
).first()
list(available_resources_for_date(session_date).values_list("name", flat=True))
```

Never show the internal query, IDs, hidden criteria, or this plan to participants.

## A — Observed user tasks

**Validation question:** Can an employee complete ordinary reserve and cancel work in the existing UI, and does their belief about “done” match the persisted state?

**Procedure:** Use one ordinary employee account and one isolated DB copy. Prepare `A02` as that employee's confirmed reservation for `T2`; leave `A01` free for `T1`. Give only card A. Observe without directing the participant. If they ask for help, answer only what is needed to continue and record the exact help. Do not reset between the two independent dates.

**Participant material:** Card A in [c11-participant-materials.md](c11-participant-materials.md); it names the role, resource, dates, and goals, not the button or expected state.

**Predeclared criteria and interpretation:**

| Task | Success criterion, set before the session |
| --- | --- |
| A1 — arrange `A01` for `T1` | The matching row is `CONFIRMED`, the participant says they believe the reservation is complete, and the resource is absent from another user's availability for `T1`. Record direct assistance separately; assisted completion is not independent completion. |
| A2 — plans change for `T2` | The participant's `A02` row is `CANCELLED`, `A02` is again available for `T2`, and the participant believes the place was released. |

For each task, report the three outcomes separately: persisted state, participant belief, and whether help was required. Time is descriptive only; no arbitrary time threshold is a pass/fail criterion.

**C12 evidence form — P1, employee-role proxy:**

| Session pseudonym / task | Start–finish / elapsed | Observed actions, pauses, errors | Help (exact words) | Participant's completion statement | Private row / availability readback | Interpretation |
| --- | --- | --- | --- | --- | --- | --- |
| P1 / A1 | Not recorded | Facilitator reports P1 reserved A01 for T1 and reached the same overall result. Exact action sequence and UI wording not recorded. | Not recorded | Exact statement not recorded | Facilitator reports independent readback: `CONFIRMED`; A01 unavailable on T1. Raw output not provided for this record. | Reported state matched the expected result; experience details are incomplete. |
| P1 / A2 | Not recorded | Facilitator reports P1 cancelled A02 for T2 and reached the same overall result. Exact action sequence and UI wording not recorded. | Not recorded | Exact statement not recorded | Facilitator reports independent readback: `CANCELLED`; A02 available on T2. Raw output not provided for this record. | Reported state and resource release matched; experience details are incomplete. |

**Limit:** One participant demonstrates only their performance on these tasks. A proxy does not establish how representative employees would behave or explain why a difficulty occurred.

## B — Structured interview plus product use

**Validation question:** What does an employee expect when arranging an office day, and do the UI's labels and actual approval workflow match those expectations?

**Procedure:** On a fresh empty DB copy, conduct the five questions below before showing the product probe. Ask neutral follow-ups such as “Can you tell me more?” Do not correct answers or explain reservation states. Then hand over the product probe on `VED-01` for `T1`; stop when the participant says the arrangement is done. Leave any resulting request pending until the evidence is recorded.

**Participant material:** The five questions and probe are in card B. Do not disclose the hidden expected `PENDING_APPROVAL` state.

**Questions and response rule:**

1. “Tell me about the last time you planned an office day. What did you need to arrange?”
2. “How do you decide which desk or parking spot to use?”
3. “What information tells you that a reservation is complete?”
4. “What would you expect to happen after submitting a request for a resource marked ‘Approval needed’?”
5. “When plans change after a reservation, what would you expect the system to show?”

Record a short verbatim quote or clearly marked paraphrase for each answer, then separately record the researcher's interpretation. Use a participant pseudonym; do not record contact details or audio without explicit consent.

**Criteria / interpretation:** There is no interview pass/fail. Compare the participant's stated meaning of “complete” with (1) their observed stopping point, (2) the visible message/status, and (3) the independent DB state. For the probe, the product contract predicts an approval-required `VED-01` request is `PENDING_APPROVAL`, not allocated; test whether the participant understands what remains to happen. A mismatch is a finding to describe, not proof that all users misunderstand it.

**Evidence form (leave blank until C12):**

| Question / probe | Quote or observation | Expected meaning inferred (separate) | Participant's belief | Private actual state / UI evidence | Match, mismatch, or unclear |
| --- | --- | --- | --- | --- | --- |
| B1 | [not observed] | [after session] | [not observed] | n/a | [after session] |
| B2 | [not observed] | [after session] | [not observed] | n/a | [after session] |
| B3 | [not observed] | [after session] | [not observed] | n/a | [after session] |
| B4 | [not observed] | [after session] | [not observed] | n/a | [after session] |
| B5 | [not observed] | [after session] | [not observed] | n/a | [after session] |
| VED-01 probe | [not observed] | [after session] | [not observed] | NOT RUN | [after session] |

**Limit:** Interview answers express one person's expectations, not product correctness or prevalence. The probe supplies functional evidence only for the one observed path.

## C — Scenario-based acceptance assessment

**Validation question:** Do the outcomes of a normal desk booking and an approval-gated request meet the stated office-work needs, and does a real execution satisfy the product criteria?

**Procedure:** A proxy employee/office manager reviews two scenario cards and discusses suitability against their work context. Keep their opinion separate from the predeclared technical oracle. If C is selected for C12, execute C2 on a fresh isolated DB with separate employee and manager accounts: seed an employee's `PENDING_APPROVAL` request for `VED-01` on `T2`, sign in as the manager, and approve through `/approvals/`. Verify state and availability independently. Do not call the proxy's opinion formal customer acceptance.

**Participant material:** Cards C1/C2 plus the neutral review questions are in the participant file. Do not show the acceptance table below.

**Scenarios and predeclared criteria:**

| Scenario | User-purpose criterion | Product acceptance criterion and live evidence |
| --- | --- | --- |
| C1 — Employee needs a desk at `A01` for `T1` | They need to plan an office day with a usable desk. | A matching reservation reaches `CONFIRMED`; the employee sees it in My reservations; `A01` is absent from another user's availability for `T1`. |
| C2 — Office Manager handles an approved `VED-01` request for `T2` | An employee has requested a desk that explicitly requires approval; the business decision is already to approve it. | Before action the row is `PENDING_APPROVAL` and visible on `/approvals/`; the manager's approval changes that row to `CONFIRMED`; the employee can see the final state and the resource no longer appears available to another user. |

Ask: “Would this outcome support the work you need to do?”, “What information would you need before relying on this result?”, and “What assumption or exception is missing?” Record acceptance, objection, or uncertainty in the proxy's words. Separately mark each product criterion `MET`, `NOT MET`, or `NOT ASSESSED` only after a live run; until C12, all are `NOT RUN`.

**Evidence form (leave blank until C12):**

| Scenario | Proxy view / objection (verbatim) | Executed? | Expected state | Independent actual state and availability | Criterion |
| --- | --- | --- | --- | --- | --- |
| C1 | [not observed] | NOT RUN | [as above] | NOT RUN | NOT ASSESSED |
| C2 | [not observed] | NOT RUN | [as above] | NOT RUN | NOT ASSESSED |

**Limit:** A proxy assessment is not contractual acceptance. Two scenarios do not cover concurrency, every permission, notification delivery, or all booking rules.

## D — Short realistic pilot

**Validation question:** Can an employee use the connected desk-and-parking workflow, then adapt it when plans change, without losing the booking they still need?

**Procedure:** On a fresh empty DB copy, use an ordinary employee account; `A01` and `P01` are active and free on `T1`. Hand the participant card D. Do not mention the parking prerequisite or tell them which control to use. After they say the initial plan is complete, give the change card. Observe the complete story, including whether the participant discovers and recovers from an invalid order without coaching.

**Participant material:** One work story and one timed change card appear in the participant file.

**Predeclared interpretation:** The intended final state is the employee's `A01/T1` reservation `CONFIRMED`, the employee's `P01/T1` reservation `CANCELLED`, `A01` unavailable to others, and `P01` available again. Record each event and any correction separately. The pilot meets these scenario criteria only if the final states and availability are correct and the participant can explain which arrangement remains; report coached completion separately.

**Observe and debrief:** Capture action sequence, time by stage, messages/errors, navigation between Availability and My reservations, assistance, the participant's own “done” statement, and whether desk/parking states match their belief. Ask: “How did you decide your office-day plan was complete?”, “What changed when your travel plans changed?”, and “What would you check before leaving this system?”

**Evidence form (leave blank until C12):**

| Stage | Participant belief / observed action | Help or error | Reservation IDs and readback | Availability readback |
| --- | --- | --- | --- | --- |
| Arrange desk and parking | [not observed] | [not observed] | NOT RUN | NOT RUN |
| Receive changed plan | [not observed] | [not observed] | NOT RUN | NOT RUN |
| Finish and debrief | [not observed] | [not observed] | NOT RUN | NOT RUN |

**Limit:** A short, scripted pilot is not long-term office use. It does not test real competition for desks, capacity, email delivery, or production reliability; one proxy cannot represent all employees.

## C11 completion boundary

This section records the C11 preparation snapshot, when method selection was still pending. C12 selected Method A and ran it with P1; the report and limitations are in [evidence-and-evolution.md](evidence-and-evolution.md). Methods B, C, and D were not run.
