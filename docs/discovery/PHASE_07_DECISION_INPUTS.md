# PHASE_07 / 07.1 — Decision inputs (DRAFT): DEC-018 and proposals DEC-112 … DEC-124 (N7-1 … N7-13)

Written 2026-12-22 on `cloud-vm` (no private files). **PHASE_07 is not formally started**; DEC-112 to
DEC-118 are decided: APPROVED (a) by the employer (sections 1 to 7). The SWU number itself stays open (section 2).
Recommendations are «فقط پیشنهاد». Ids are reserved: N7-k = DEC-(111+k). The orchestrator asks the
employer one question at a time (`PHASE_07_DECISION_PACKET_DRAFT.md`). Conflict numbers: `PHASE_07_DISCOVERY.md`
section 3. "Safe as PROVISIONAL" = may be applied after 2 h without an answer (DEC-068) because it is reversible and
contains no factory number.

Technical matters (table design, input rule, event names, permanent keys) are settled in the discovery document as
PROPOSED and are not asked here.

## 1. DEC-112 (P0) — who may do what (permission matrix v7.0)
- **Status.** APPROVED (a) by the employer, 2026-12-22 19:55 (`control/decisions/PHASE_07_WORKAHEAD_DECISIONS.md`).
- **Question.** Who starts, records, splits, corrects and approves on the shop floor?
- **Facts.** ROLES: operator posts station quantity; supervisor reads WIP. All needed roles exist since PHASE_05 / 06.
  Operators have personal accounts, internal network only (DEC-052). Admin is no business approval (DEC-003).
- **Options.** (a) Discovery section 9: operator records his own work, supervisor runs his own line, production manager
  releases and approves, planning manager approves line splits. (b) Supervisors record everything, operators nothing.
  (c) Production manager also approves what he asked for himself.
- **Consequences.** (a) needs every operator to sign in; (b) no per-person time, page 23 is dropped; (c) no second pair
  of eyes, refused by the existing separation check.
- **Recommendation «فقط پیشنهاد»:** (a). Ask with it: is there always a second person to receive a handover from cutting?
- **Blocks:** nothing any more; the rights are seeded in 07.4.

## 2. DEC-113 (P0) — SWU scale and credit for rework and setup (open remainder of DEC-012)
- **Status.** APPROVED (a) by the employer, 2026-12-23 04:32 UTC. **Still open: the SWU number**; no SWU figure is shown until he
  gives it.
- **Question.** What is one SWU, does rework or setup earn any, and how is work of two people shared?
- **Facts.** DEC-012 is APPROVED as (b): the value is not fixed, 60 person-minutes stays a proposal, and scale plus
  rework / setup policy were moved before phase 7 (`DEC-084_PHASE05_PACKET.md` l.109–118). The packet settles no rework
  policy. TC/03: rework must not earn SWU twice; its policy is approved separately. No time standard is published
  (DEC-011), so nothing could be credited today.
- **Options.** (a) Record facts now (pieces, real minutes, rework apart); show no SWU until the scale is confirmed; when
  it is: only first-pass good units earn, rework and setup earn nothing and their minutes are shown separately, two
  people share by their minutes, and pieces made again for scrapped ones earn nothing beyond the planned quantity. (b) As (a), but setup earns its own approved standard. (c) Rework earns SWU for the
  person who did not cause the fault.
- **Settled with it.** A unit that needed rework never counts, only first-pass good work earns: 8 good at once and 2 after
  rework are 8 (discovery 7.4, REV-0936).
- **Consequences.** (a) pages 22, 23, 28, 48 show "waiting" instead of a percent; history can be credited later because
  facts are complete. (c) needs a cause per fault and invites disputes; double credit risk.
- **Recommendation «فقط پیشنهاد»:** (a).
- **Safe as PROVISIONAL:** yes for "no SWU shown, rework earns nothing". **Not defaultable:** the number itself.
- **Blocks:** every SWU and earned figure, until the number is given; the percent on page 48. `getOperatorPerformance`
  shows no earned figure. `reviseShiftTarget` (person-minutes) is free.

## 3. DEC-114 (P0) — one order on two lines at the same time
- **Status.** APPROVED (a) by the employer, 2026-12-23 04:32 UTC.
- **Question.** Who allows it?
- **Facts.** WIP-02 demands permission and trace. DOMAIN gives approval of a line split to Planning. DEC-092
  (PROVISIONAL (a)) moved the subject to phase 7.
- **Options.** (a) Supervisor or planner asks with a reason, planning manager approves (another person, MFA); splitting
  on the same line stays with the supervisor. (b) Production manager approves. (c) Supervisor alone.
- **Consequences.** (a) the plan and the floor stay together; needs the planning manager to be reachable. (b) faster,
  planning learns afterwards. (c) fails the Gate.
- **Recommendation «فقط پیشنهاد»:** (a). **Safe as PROVISIONAL:** yes.
- **Blocks:** nothing any more.

## 4. DEC-115 (P0) — scrap, making pieces again, cutting extra
- **Status.** APPROVED (a) by the employer, 2026-12-23 04:32 UTC.
- **Question.** Who may record scrap, who allows new pieces for scrapped ones, and is cutting extra on purpose allowed?
- **Facts.** WIP-01 refuses more output than input. PHASE_06 reserves at most the BOM need of a serial, so extra leather
  has no path yet (P07-C-12). The BOM has a separate cut quantity per part (P07-C-02). The factory's practice is unknown.
- **Options.** (a) Operator records scrap with a reason; new pieces only after the production manager approves a request,
  at most as many as were scrapped (converted into parts by the BOM and rounded up to whole pieces, discovery 7.3); a
  scrap entry that is being replaced cannot be undone; no cutting extra. (b) As (a), with a limit below which the supervisor approves.
  (c) A fixed extra-cut percentage.
- **Consequences.** (a) each replacement waits for a person; (b) and (c) need a number only the employer can give.
- **Recommendation «فقط پیشنهاد»:** (a), change to (b) when the number is known.
- **Safe as PROVISIONAL:** (a) yes; numbers no. **Blocks:** nothing any more.

## 5. DEC-116 (P0) — what must be ready before work starts
- **Status.** APPROVED (a) by the employer, 2026-12-22 19:58 (`control/decisions/PHASE_07_WORKAHEAD_DECISIONS.md`). (b) and
  (c) are not built.
- **Fixed, not a question.** These always stop the start and no option changes them: tool, die, cliche or last not
  ready; batch or material lot on quality hold, or its hold state unknown; machine stopped; material short or not accepted; no released technical
  package; earlier operation not done; order on hold; a skill record that is expired, revoked or only "learner".
  Sources: TC/03 (ResourceEligibility, «شرایط خاص»), TC/06 l.18–20, TC10, TC13, WIP-01. Table: discovery 8.1.
- **Question.** What happens when (1) the person has **no skill record at all** for an operation that asks for one, and
  (2) there is **no committed plan**?
- **Facts.** (1) The handoff says it stops: a less skilled person does not replace a skilled one because he is free
  (TC/03), qualification is not bypassed (TC/06). Skill records exist since PHASE_05, proposed and approved by two
  people; on day one they may be incomplete, then qualified people would be stopped too. (2) A plan can be committed
  only with published time standards; none exists (P07-C-17), so requiring it stops production today. The handoff demands
  a committed plan for a delivery promise, not for a start.
- **Options.**
  (a) No skill record: stops. No committed plan: warning, supervisor confirms with a reason.
  (b) As (a), but during a start-up period the supervisor may confirm by name that a person without a record can do the
  work; the case goes on a list and the record must follow. **This departs from the handoff** and needs the employer's
  word and an end date.
  (c) Both stop.
- **Consequences.** (a) skill records of the pilot line must be entered before the first day (F-8). (b) starts faster,
  but an unqualified person may be at a machine: a safety risk carried by a named person. (c) production stops today.
- **Recommendation «فقط پیشنهاد»:** (a), it does not contradict the handoff.
- **Blocks:** nothing any more. The skills of the pilot line must be recorded before day one.

## 6. DEC-117 (P0) — correcting a wrong entry
- **Status.** APPROVED (a) by the employer, 2026-12-23 06:06 UTC (asked 05:35).
- **Question.** Who may undo, and until when?
- **Facts.** Gate: undo is audited. A wrong entry stays visible; a counter-entry corrects it.
- **Options.** (a) Operator: own entry, while the shift is open and the next operation has not used the pieces; after
  that the supervisor of the line, after the shift is closed the production manager; always with a reason. (b) Only the
  supervisor. (c) Operator any time.
- **Consequences.** (b) many calls for typing errors; (c) figures of closed shifts move.
- **Recommendation «فقط پیشنهاد»:** (a). **Blocks:** nothing any more. The service checks who and until when (discovery 7.3.2).

## 7. DEC-118 (P0) — handover with one shift a day
- **Status.** APPROVED (a) by the employer, 2026-12-23 06:31 UTC.
- **Question.** To whom is the shift handed over?
- **Facts.** One shift 07:50–17:30, Sunday to Thursday. Page 28 and the Gate require a handover.
- **Options.** (a) End-of-day closing by the supervisor (open pieces, running work, stops, notes); the supervisor of the
  next working day accepts or disputes. If it is the same person this is marked and the production manager sees it.
  (b) No handover, only a daily report. (c) The production manager accepts every day.
- **Consequences.** (b) fails the Gate; (c) daily work for one person and no count on the floor.
- **Recommendation «فقط پیشنهاد»:** (a). **Blocks:** nothing any more.

## 8. DEC-119 (P1) — line stops
- **Question.** Who records a stop, which reasons exist, and which are outside the operator's control?
- **Facts.** Machine stops are recorded in PHASE_05 and stay there. No reason list is known.
- **Options.** (a) Supervisor records line stops, operator pauses his own work with a reason; list proposed by
  supervisors, approved by the production manager. (b) Operators record line stops too. (c) Free text only.
- **Consequences.** (c) no analysis; (b) one stop may be recorded several times.
- **Recommendation «فقط پیشنهاد»:** (a). **Safe as PROVISIONAL:** yes for the way; the list itself no (F-3).
- **APPROVED (a)**, 2026-12-23 10:34 UTC. Built in 07.4. The reasons of a line stop came on 2026-12-24 08:26:36 UTC
  (six, seeded by `0702`). On 2026-12-30 13:48:34 UTC (DEC-165) the employer answered that all of them except «مشکل کیفیت» lie outside the
  operator's control. The five reasons of a pause by the operator came on 2027-01-02
  07:19:37 UTC (seeded by `0702`); whether a pause counts in his figures was not asked. The reasons for scrap, rework and material waste
  stay open (F-3).

## 9. DEC-120 (P1) — personal figures and presence
- **Question.** Who sees the figures of one person, and how long are they kept?
- **Facts.** The handoff contradicts itself: ROLES gives the supervisor anonymised KPIs only; TC/05 «ماتریس حداقل مجوز»
  gives him individual figures of his own line, and page 28 shows a table by operator name. Raw
  piece counts of different operations must not be compared (21_28 QA 28).
- **Options.** (a) Each person sees his own; the supervisor his own line; the production manager all; no ranking, no
  export, no link to pay; presence yes / no without a reason. (b) Supervisor sees only line totals. (c) Management
  too.
- **Consequences.** (b) follows ROLES literally, but line staffing and help for a person become blind; (c) widens
  personal data without a stated need.
- **Recommendation «فقط پیشنهاد»:** (a). It follows TC/05 but not ROLES, so it needs the employer's own
  word; until then the narrower (b).
- **Safe as PROVISIONAL:** only (b). **Not defaultable:** retention period.
- **APPROVED (c)**, 2026-12-23 11:29 UTC: the person, the supervisor of the line, the production manager and management
  (`management_viewer`); no ranking, no export, no link to pay. Built in 07.4. **Blocks:** nothing any more. How long the figures
  are kept stays open (F-10); until then nothing is deleted.

## 10. DEC-121 (P1) — hall board
- **Question.** What does the hall screen show, and how is it signed in?
- **Facts.** Accounts exist only for people; an operator session lasts at most 12 h. Page 48: no salary, price or
  confidential data.
- **Options.** (a) Line name, running / stopped, percent when it exists, alerts, time; a separate read-only display
  account usable only in the factory network and only for this page; a line with one person shows no percent. (b) A
  person signs the screen in every day. (c) Open page without sign-in.
- **Consequences.** (a) needs a small identity extension; (b) a personal session stands open in the hall; (c) breaks
  "every operation needs a session".
- **Recommendation «فقط پیشنهاد»:** (a). **Safe as PROVISIONAL:** yes. **Blocks:** the display account of page 48.
- **APPROVED (a)**, 2026-12-24, with the account of the screen as an exception to DEC-052 (employer card, 08:28:33 UTC). Built:
  discovery 9.1. **Blocks:** nothing any more; the percent waits for the SWU number.

## 11. DEC-122 (P1) — accepting and using material
- **Question.** Is used material measured, or taken from the BOM?
- **Facts.** The warehouse books the issue; Production must not book stock again. Whether offcuts are weighed or
  measured today is unknown.
- **Options.** (a) Supervisor accepts every issue with a count; use is recorded per batch at the end of cutting
  (used / waste / to return), only for materials the factory names; for others the BOM quantity is shown as
  "calculated", never as measured. (b) Measure everything. (c) Accept only, no use recorded.
- **Consequences.** (b) heavy work for thread or glue; (c) no waste figure, returns cannot be checked.
- **Recommendation «فقط پیشنهاد»:** (a). **Safe as PROVISIONAL:** yes; the list of measured materials is F-5.
- **APPROVED (a)**, 2026-12-24 06:54 UTC; measured are leather, lining and upper, each item with its own waste. Built in 07.2 part B
  (discovery 8.3). **Blocks:** nothing any more. Open: the items of the three groups and who names them (F-5), the reasons for waste.

## 12. DEC-123 (P1) — cancelling an order already in production
- **Question.** What happens to pieces already made?
- **Facts.** DEC-093 (PROVISIONAL (a)) keeps cancelling a released order blocked until this phase.
- **Options.** (a) Stay blocked; the order can be put on hold. (b) Production manager cancels after every open piece is
  finished, scrapped or stored under another order, and material is returned. (c) Cancel at once.
- **Consequences.** (b) needs a rule for moving pieces to another order; (c) loses pieces and material.
- **Recommendation «فقط پیشنهاد»:** (a) now, (b) after the pilot. **Safe as PROVISIONAL:** (a) yes.
- **Blocks:** `cancelWorkOrder`.

## 13. DEC-124 (P2) — maintenance orders and calibration
- **Question.** Who owns repair orders and measuring instruments?
- **Facts.** Page 51 is shared (C-157). PHASE_08 needs valid instruments (C-158).
- **Options.** (a) Maintenance officer for both; quality reads. (b) Quality owns instruments. (c) Leave out of phase 7.
- **Consequences.** (c) PHASE_08 has no calibration check. (b) fits if quality already keeps the certificates.
- **Recommendation «فقط پیشنهاد»:** (a). **Safe as PROVISIONAL:** yes.
- **APPROVED (a)**, 2026-12-24 04:36 UTC. Built in 07.4. **Blocks:** nothing any more. The instruments, their certificates and the
  end of each validity come from the factory (F-11); the system proposes no interval.
- **Blocks:** `openMaintenanceOrder`, `registerMeasuringInstrument`, `recordCalibration`.

## 14. DEC-018 (P1, registered) — offline work, labels and devices
- **Status.** Offline part APPROVED (a) by the employer, 2026-12-23 06:40:59 UTC, "for now": nothing is recorded while the hall
  network is down; (b) may be switched on later. Labels, devices and limits are OPEN and asked apart.
- **Question.** What may an operator record without a connection, on which device, and are QR labels used?
- **Facts.** Register: production + IT. WIP-04 demands safe replay. DEC-052: personal accounts, internal network only,
  unknown address = outside; station sign-in with card / PIN (O-C) was left to this decision. Wi-Fi coverage and devices
  are unknown.
- **Options.** (a) No offline work: without a connection nothing is saved and the screen says so. (b) Limited offline
  work on registered factory devices: output, scrap, pause, resume and close of work that was started online, by the
  person signed in; everything doubtful goes to the supervisor. Labels carry a random number, never order or customer
  data; the number can also be typed. Personal sign-in stays. (c) As (b), on private phones too, and with station
  account + card / PIN.
- **Consequences.** (a) simplest, but WIP-04 is met only by refusing; bad where Wi-Fi fails. (b) needs devices, limits
  and a daily look at the queue. (c) contradicts the internal-network rule for phones; card / PIN needs its own security
  design.
- **Recommendation «فقط پیشنهاد»:** (b); start the pilot with (a) until the limits F-4 are given.
- **Safe as PROVISIONAL:** (a) yes. (b) as direction yes, but without limits every offline entry goes to the supervisor.
  **Not defaultable:** clock limit, age limit, devices.
- **Blocks:** `registerTerminalDevice`, `revokeTerminalDevice`, `issueBundleLabel`, `lookUpBundleLabel`,
  `syncOfflineEvents`, `resolveOfflineConflict`.

## 15. Blocking table

| Item | P | Answer needed before | Default allowed | Gate item |
|---|---|---|---|---|
| DEC-112 | P0 | APPROVED (a) | — | matrix |
| DEC-116 (skill record, committed plan) | P0 | APPROVED (a) | — | WIP-01, TC10 |
| DEC-115 | P0 | APPROVED (a) | — | WIP-01 |
| DEC-114 | P0 | APPROVED (a) | — | WIP-02 |
| DEC-113 | P0 | APPROVED (a); the SWU number before any SWU is shown | no number | WIP-03 |
| DEC-117 | P0 | APPROVED (a) | — | undo |
| DEC-118 | P0 | APPROVED (a) | — | handover |
| DEC-018 | P1 | offline APPROVED (a); labels, devices, limits: 07.4 | none for the open parts | WIP-04 |
| DEC-122 | P1 | 07.4 | (a) | material trace |
| DEC-119 | P1 | APPROVED (a) | — (six reasons of a line stop, five of a pause; others open) | — |
| DEC-120 | P1 | APPROVED (c); retention open | none for the retention | privacy |
| DEC-121 | P1 | APPROVED (a), with the account of the screen | — | — |
| DEC-123 | P1 | pilot | (a) | — |
| DEC-124 | P2 | APPROVED (a) | — (list empty) | page 51 |

## 16. Facts only the factory can give

None of these is guessed; the tables stay empty until they come.

| ID | Fact | Needed for |
|---|---|---|
| F-1 | List of stations and their operations; comparison with the old progress workbook (work machine) | stations, page 22 |
| F-2 | Which lines exist, and is cutting a line of its own | lines, handover from cutting |
| F-3 | Reasons for scrap, rework, material waste, and which of those are outside the operator's control (line stops: answered, 2026-12-24 and 2026-12-30, DEC-165; pauses: the five reasons answered, 2027-01-02, but not whether a pause counts in the figures of the person) | DEC-119, DEC-115 |
| F-4 | Tablets, printers, screens; Wi-Fi coverage; largest clock error and age accepted for an offline entry | DEC-018 |
| F-5 | Which materials are measured when used; how offcuts are measured | DEC-122 |
| F-6 | From Engineering: is "cut quantity" the same as the BOM quantity; are left and right shoes separate parts | input rule |
| F-7 | Is there overtime or work on days outside the calendar, and who orders it | shift opening |
| F-8 | Line staffing person by person; who supervises which line, and the deputies | DEC-112, DEC-118 |
| F-9 | One finished order with real figures per operation, agreed as an example for tests | golden tests |
| F-10 | How long personal figures are kept | DEC-120 |
| F-11 | Measuring instruments with certificate and date | DEC-124 |
| F-12 | Number of terminals and entries per day expected | load test |
| F-13 | Who keeps the defect list | PHASE_08, `defect_code` |
| F-14 | Which tools, and which shoe lasts, are not registered in the toolroom yet | tool check before a start (DEC-116) |
