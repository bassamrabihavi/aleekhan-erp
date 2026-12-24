# PHASE_08 / 08.1 — Decision packet inputs (DRAFT): DEC-019 in seven questions + proposals N8-1 … N8-9

Status: DRAFT inputs for the orchestrator. **Work-ahead: PHASE_08 is not formally started.** Nothing here decides anything. Recommendations
are marked **«فقط پیشنهاد»**. DEC ids are assigned by the orchestrator (this file assigns none).
Register: `handoff/11_PROJECT_MANAGEMENT/DECISION_REGISTER.csv` l.20 — DEC-019, P0, OPEN in the register (Q1, Q3, Q6 and the product part of Q2 are answered, below): grade table A+ / A / B / C and customer deviation permit
per revision; owner QA/QC + Commercial. The spec pack calls the same gap D-06, "blocks the real Quality Gate"
(`DECISIONS_PENDING_FA.md` l.10). Conflicts P08-C-xx: `PHASE_08_DISCOVERY.md` §3.

Written without `ALEEKHAN_PRIVATE_DIR`; no private file was read. **No criterion, defect code, sample size, AQL figure, tolerance or severity
threshold is proposed here. Those are questions for the factory and are never defaulted (DEC-068 can default a method, not a number).**

"Provisional safe?" = may the recommendation be applied under DEC-068 after two unanswered hours without risk: yes only if it adds a restriction
or can be reversed without data loss.

## 1. DEC-019 (P0) — separately answerable questions

### DEC-019 Q1 — when may a product ship if its actual grade differs from the required one? **DECIDED BY THE EMPLOYER**
- **Answer (decision card, 2026-12-22 16:46 UTC, reported by the orchestrator): (a) the same grade or higher ships freely; a lower grade only
  with a deviation permit.** It replaces our recommendation, which was the stricter option (b).
- Options shown: (a) same or higher; (b) exact grade only, any difference needs a permit; (c) per customer.
- Scope: products only. Material lots stay with DEC-096.
- Consequence: the grades need an order (decided, Q2). Until a grade is approved in the system, or when a grade is unknown, the comparison refuses. Higher-grade
  goods can go out for a lower order; quality does not prevent that (P08-R-14).
- Blocks: nothing any more. QC-01 can be shown for a customer once his criteria are approved.

### DEC-019 Q2 — which grades exist, in which order, and are they the same for material and product? **PRODUCT PART DECIDED BY THE EMPLOYER**
- **Answer (decision card, 2026-12-22 17:30 UTC, reported by the orchestrator): product grades are A+ > A > B > C; materials get a separate list.**
  Same as our recommendation.
- Consequence: the four codes and their order are decided data. They are still entered and approved by a second person in the system. Another code or
  another order needs a new decision.
- **Still open: the content of the material list.** Never defaulted; the list has no order (DEC-096). It blocks only the approval of a material grade
  and the grade part of the incoming decision.

### DEC-019 Q3 — what does each grade require, and who writes it? **METHOD DECIDED BY THE EMPLOYER**
- **Answer (decision card, 2026-12-22 19:55 UTC, reported by the orchestrator): (c) only per customer.** It overrides the provisional default (b),
  which DEC-068 had applied at 19:31 UTC.
- Options shown: (a) one factory standard per product family; (b) a standard per family and a separate one for a customer who has his own; (c) only per
  customer.
- Consequence: every product standard names a customer. There is no general or family standard and no fallback. **A customer without an approved standard
  is not graded, so his products are not released.** The gate waits for the approved criteria of that customer, no longer for this question.
- Ours, only a proposal: a customer's standard may be divided by product type; then all types he orders need one (DISCOVERY §5.1).
- Still our proposal: written by QA, approved by a second person, with the customer's document attached.
- **Factory must supply, never defaulted: the criteria, limits and units of each customer.** Questions, one at a time: is there a written standard today,
  and for which customers? Which customers come first?
- **Sub-question, answered (employer card, 2026-12-23 04:32 UTC): materials.** One factory standard per material, the same for all customers. Built in 08.4. The
  orchestrator records the answer in the decision log.

### DEC-019 Q4 — where is the required grade set?
Today it is one free text on the whole order (P08-C-04).
- (a) one grade per order, chosen from the approved list. (b) **per order line, pre-filled from the order; only Commercial sets it.
  Recommended «فقط پیشنهاد»** if orders really mix grades, otherwise (a). (c) keep free text.
- Consequence: (b) changes the accepted PHASE_02 (own change request and migration); (c) leaves texts that match no grade, and those stop.
- Sub-question: what if an order has no grade? Proposal: QC records the grade; release is refused until Commercial states the requirement or
  "no requirement".
- Blocks: correct comparison for mixed orders. Provisional safe? Exact text match, unmatched = stop: yes. Option (b): no.

### DEC-019 Q5 — which version of the standard applies to an order already running?
- (a) always the newest. (b) **the version valid when the technical package was released; later versions apply only by an explicit decision
  per serial. Recommended «فقط پیشنهاد»**. (c) the version valid at the order date.
- Facts: "a change is not retroactive for a released serial" (21_28 `QA_TESTS.md` l.36); the quality spec belongs to the release package
  (DOMAIN l.30). (a) therefore contradicts the handoff.
- Blocks: `getEffectiveQualitySpec`; the `QUALITY_SPEC` item of the package. Provisional safe? Yes: two candidates give AMBIGUOUS, not a guess.

### DEC-019 Q6 — who approves a permit for a lower grade, and must the customer agree? **DECIDED BY THE EMPLOYER**
- **Answer (employer card, 2026-12-23 04:34 UTC, reported by the orchestrator): (b) the quality manager AND the commercial manager, two different people, with the customer's
  written consent attached.** Same as our recommendation.
- Options shown: (a) the quality manager alone; (b); (c) quality, engineering and planning for every permit (page 50 text).
- Built in 08.4: the gate is open for GRADE_DIFFERENCE. Engine and database refuse one person in both capacities and an approval without the file.
- **Still open, never defaulted: the longest window of a permit.** A permit needs a start and an end, but no limit is enforced. Question: how long may a
  permit be valid at most?
- Not part of the answer, default no: may a permit for a lower grade also cover the grades between?
- The other kinds of permit (material, appearance, process) stay closed: N8-8.
- Method, not a question: the person who releases names the permit; what is left = permitted − released under it (DISCOVERY §4.2b).
- Limits already given: one serial, a quantity, a revision, a time window (45_52 `QA_TESTS.md` l.46).

### DEC-019 Q7 — what happens to pieces of a lower grade without a permit?
- (a) always rework. (b) **they stay on hold; the quality manager decides rework, scrap or permit case by case. Recommended «فقط پیشنهاد»**.
  (c) free stock for another order of that grade.
- Consequence: (c) needs finished-goods stock without a serial (PHASE_09, DEC-020) and must not be built now.
- Blocks: no operation by itself (they stay HOLD in the submission). Provisional safe? Yes (nothing leaves).

## 2. New proposals

### N8-1 (P0) = DEC-143 — who inspects, who decides **DECIDED: (a)**
- **Answer of the employer (card, 2026-12-23 06:06 UTC):** inspectors of materials and inspectors of products inspect, the quality manager decides, nobody decides
  on his own inspection. Do not ask again. Built: matrix of the routed operations (DISCOVERY §10).
- Not answered: who decides when the quality manager himself worked on the case. Until then such a case waits for a second person with the role.
- (a) **new roles QC inspector and quality manager next to the existing QA inspector; the inspector never decides on his own inspection; the
  quality manager approves standards, grades, permits and closures (with MFA). Recommended «فقط پیشنهاد»**. (b) one quality role that does
  everything — contradicts "maker-checker … grade" (SEC l.7). (c) the owner decides — admin is not a business approval (DEC-003).
- Open question: who decides when the manager himself inspected? Also the 11 cells of DISCOVERY §10, where the narrower right was taken.
- `qa.material_hold.release` is granted to the quality manager by matrix 8.0 (REV-1286, after the merge of 0060).
- Blocks: nothing any more. Nobody is assigned by a migration.

### N8-2 (P0) — defect list and severity **DECIDED: (a), DEC-149**
- **APPROVED** (employer message, 2026-12-24 08:23 UTC: what went ahead provisionally is approved). Applied before that as a default of DEC-068. The list of the factory and the meaning of the classes are still missing; no code is shipped.
- **DEC-153, APPROVED (a)** (employer card, 2026-12-24 11:33 UTC): a critical defect makes a case (NCR) compulsory; until one is opened, no decision about those goods is recorded. Built in step 08.3d (integration notes §38). Do not ask again.
- (a) **the factory supplies the list; every defect has one class (critical / major / minor), approved by the quality manager; a critical defect
  always needs a hold and a case. Recommended «فقط پیشنهاد»**. (b) free text without a list — no statistics, page 50 not possible.
  (c) the severity is chosen per inspection — the same defect is judged differently.
- Factory must supply: the list, and in its own words what critical, major and minor mean.
- Blocks: nothing any more; without the list of the factory no defect can be recorded.

### N8-3 (P0) — how many pieces are inspected **DECIDED: (a), DEC-145**
- **Answer of the employer (card, 2026-12-23 06:31 UTC):** every product is inspected until a sampling table of the factory is registered and approved. Do not ask again.
- Effect: the gate of `approveSamplePlanRevision` is open, with a second person. Without an approved table the inspected quantity is the submitted quantity.
- (a) **every product is inspected until the factory approves a sampling table; for material the inspector writes down how much he inspected**.
  (b) a factory table by quantity. (c) a named public standard; the factory names the standard and its limits.
- Not decided and not invented: any table, number or limit. The factory registers its own table when it wants one.
- Blocks: nothing any more.

### N8-4 (P1) — material: is an inspection record compulsory before release?
- **DECIDED: (a)** = **DEC-151 APPROVED** (employer card, 2026-12-24 08:13 UTC): every material needs a recorded inspection before its release; groups may be exempted later. Do not ask again.
- **DEC-156, PROVISIONAL (b)** (2-hour rule DEC-068; card unanswered since 2026-12-24 13:29 UTC, not an employer decision): a material without an approved standard may be released after an inspection with a written result; the quality manager gives a reason; the lot is marked "without standard" until its standard is in force. Notes §39.
- Still to ask: (1) is a released material stopped when a count finds more than the book says (REV-1351; proposal: yes); (2) may an inspector reject a lot that he inspected himself (REV-1354; proposal and interim rule: no).
- Built as services in step 08.3c, with the guard in PHASE_06 (integration notes §34 - §37). No list of exempt groups exists.
- (a) **yes for a lot in quarantine: release only from a submitted inspection by another person; QA can later exempt material groups (same list as
  DEC-099). Recommended «فقط پیشنهاد»**. (b) optional; release stays a single PHASE_06 action. (c) only for leather.
- Consequence: under (a) the direct PHASE_06 release needs an agreed guard in PHASE_06; without it the rule could be bypassed.
- Depends on: DEC-015 (APPROVED (a), 2026-12-23 10:32 UTC), DEC-096 (APPROVED (a), 2026-12-24 04:33 UTC) and DEC-099. Blocks: nothing any more, except the grade of a lot (material list, DEC-019 Q2).

### N8-5 (P0) = DEC-150 — hand-over with production **DECIDED: (a)**
- **Answer of the employer (card, 2026-12-24 04:36 UTC):** production submits a counted quantity; QC divides it into good, rework, held and scrap; every reworked piece is inspected again. Do not ask again.
- Follows from it: good pieces do not wait for bad ones. Held pieces stop only themselves, a hold on a release record stops that record; only a critical defect stops the whole batch (DEC-149).
- (a) **production submits a counted quantity; QC divides it into released / rework / hold / scrap so that the parts never exceed it; reworked pieces come
  back under a new number and are inspected again; production books scrap and rework. Recommended «فقط پیشنهاد»**. (b) one result for the whole
  batch — one bad piece stops the batch. (c) QC books production quantities — two owners of one ledger.
- A decision may cover a part; the rest stays undecided. Held units are not final: a later disposition names and moves them (DISCOVERY §4.1). What is released gets a release record per grade; a later hold,
  withdrawal or correction works on that record. Who may lift a hold or withdraw: the quality manager, not the person who applied it.
- Submissions of intermediate gates get a decision but no grade and no release record (P08-C-36).
- A dispatch or receipt entered by mistake also comes back this way (employer card, 2026-12-23 04:33 UTC, PHASE_09; DISCOVERY §4.2c).
- Returned goods are inspected again under the same rules (agreed with PHASE_09, DISCOVERY §4.4); whether returns are accepted this way is asked by PHASE_09
  as N9-5, not here.
- A decision is taken back only as a whole and only before the finished-goods store has received the goods. Goods already in the store are held;
  Quality then decides rework or scrap, and only then may they leave.
- **Interface agreed with both threads, subject to the reviews of those phases** (DISCOVERY §4.4). Mostly technical; the employer only
  confirms "every reworked piece returns to QC".
- Blocks: `startProductInspection`, `decideQcDisposition`, `releaseProductHold`, `withdrawReleaseRecord`, `correctReleaseRecord`,
  `startReturnInspection`, `decideReturnDisposition`, `reverseQcDisposition`, `decideBlockedGoods`.
  Provisional safe? Only after the 07.1 review.

### N8-6 (P1) — non-conformity cases **DECIDED, DEC-147**
- **Answer of the employer (card, 2026-12-23 10:32 UTC):** a case closes only when at least one corrective action was done and the quality manager, who must not be the person who
  carried it out, verifies its effect with evidence. Do not ask again.
- Effect: `approveNcrAction`, `verifyNcr`, `closeNcr`, `recordCapaEffectiveness`, `cancelApprovedCapaAction` are open. A preventive action alone does not close a case.
- Our method around it, not part of the answer: an ineffective action is answered by a new one that names it; an approved action that can no longer be done is cancelled with a reason by
  a second person; the plan is approved by a person who neither planned nor owns an action.
- **Still open:** the number format (INTERIM text); how long to wait before the effect is checked (no number of days is enforced); **who verifies when the quality manager carried out the
  action himself** (refused); whether a case is compulsory for anything but a critical defect; how a case opened by mistake ends; whether the person who recorded the root cause may approve the plan, and whether one person may
  check, verify and close (REV-1244; both allowed today).

### N8-7 (P1) — effect of a missing or expired calibration on a measurement
- **Ownership is not asked here.** The instrument list, certificates and `calibration_state` belong to PHASE_07 (page 51) and are asked there as
  **N7-13**. If N7-13 chooses "leave out", option (a) below stays at its first half.
- (a) **until that list is live, a measurement is stored as "calibration not checked" and shown so; afterwards only an instrument with a valid
  calibration is accepted (expired, failed or never calibrated = refused). Recommended «فقط پیشنهاد»**. (b) warn only, the measurement counts.
  (c) no measurement before the list exists — stops material inspection.
- **Partly answered by N7-13b** (part of DEC-124, employer card 2026-12-24 11:33:38): a calibration without its certificate counts, with the warning «بدون گواهی». Still open: the effect of a missing, expired or failed calibration.
- Blocks: nothing. Provisional safe? Yes, with the label visible.

### N8-8 (P1) — permits for material, appearance and process
- (a) **the same permit form for all kinds; a material or process change also needs engineering; an unlimited change is an engineering change,
  not a permit; a permit has no effect on material reservation until DEC-096 is decided. Recommended «فقط پیشنهاد»**. (b) grade permits only.
  (c) permits also open lots of a lower grade now — contradicts DEC-096 (a).
- Blocks: `approveDeviationPermit` for the three page 50 kinds. Provisional safe? Yes.

### N8-9 (P1) — evidence and reworked pieces
- (a) **a photo or file is compulsory for critical defects, rejected lots, permits and closures; a reworked piece may get any grade it really
  reaches, and its rework history stays visible. Recommended «فقط پیشنهاد»**. (b) a file for every inspection. (c) reworked pieces never get
  the highest grade.
- Consequence: (c) is a commercial rule only the factory can state. Files: PDF / PNG / JPG through the existing quarantined upload.
- Blocks: nothing (a stricter check can be switched on later). Provisional safe? Yes.

## 3. Decisions of other phases that touch PHASE_08
| Decision | State (`DECISION_LOG.csv`) | Effect |
|---|---|---|
| DEC-015 stock meaning | APPROVED (a), employer card 2026-12-23 10:32 UTC | release of a lot |
| DEC-096 exact grade of a lot | APPROVED (a), employer card 2026-12-24 04:33 UTC: exact match only until the material list exists | a permit opens no lot of another grade (N8-8); recording a lot grade waits for the list (DEC-019 Q2) |
| DEC-099 every receipt in quarantine | not yet asked; built with option (a) | N8-4 |
| DEC-058 Q7 order grade is text | default applies | Q4 |
| DEC-020 closing a serial | register PROPOSED | PHASE_09, Q7 (c) |
| N7-13 instruments = DEC-124 | APPROVED (a), 2026-12-24 04:36 UTC; N7-13b (no certificate = warning) APPROVED (a), 11:33:38 | N8-7, only the certificate |
| N9-6 wrong dispatch or receipt | answered (employer card, 2026-12-23 04:33 UTC): through return, quarantine and QC | re-inspection, permit quantity (DISCOVERY §4.2c) |
| N9-5 returns, N9-4 order without grade (PHASE_09 draft) | see PHASE_09 | re-inspection; Q4 sub-question |
| DEC-053 file types and scan | APPROVED | evidence files |

## 4. Summary
| Item | Prio | Recommendation | Blocks use of | Provisional safe? | Content only the factory can give |
|---|---|---|---|---|---|
| DEC-019 Q1 | P0 | **DECIDED: (a) same or higher free, lower with permit** | — | — | — |
| DEC-019 Q2 | P0 | **DECIDED for products: A+ > A > B > C**; material: separate list, content open | material grades only | — | material grade list |
| DEC-019 Q3 | P0 | **DECIDED: (c) per customer only** | grading of a customer without approved criteria | — | criteria and limits per customer; limits per material (one factory standard, DECIDED 2026-12-23 04:32 UTC) |
| DEC-019 Q4 | P0 | (b) per line, if orders mix grades | mixed orders | exact match only | are orders mixed? |
| DEC-019 Q5 | P0 | (b) version at release | effective standard | yes | — |
| DEC-019 Q6 | P0 | **DECIDED: (b) quality + commercial manager, two people, with consent** | — (permits for a lower grade) | — | longest window (open) |
| DEC-019 Q7 | P0 | (b) hold, case by case | — | yes | — |
| N8-1 roles | P0 | **DECIDED: (a) inspectors inspect, the quality manager decides** (2026-12-23 06:06 UTC) | — | — | substitute of the manager |
| N8-2 defects | P0 | **DECIDED: (a)** (2026-12-24 08:23 UTC), DEC-149 | — | — | list, meaning of classes |
| N8-3 sampling | P0 | (a) all pieces first, **DECIDED 2026-12-23 06:31 UTC, DEC-145** | nothing | — | own table, when wanted |
| N8-4 incoming | P1 | **DECIDED: (a) compulsory** (2026-12-24 08:13 UTC), DEC-151; material without a standard: DEC-156 PROVISIONAL (b) | nothing | — | exempt groups (later) |
| N8-5 hand-over | P0 | (a) exact split, **DECIDED 2026-12-24 04:36 UTC, DEC-150** | nothing | — | — |
| N8-6 cases | P1 | **DECIDED 2026-12-23 10:32 UTC, DEC-147** | nothing | — | substitute of the manager, number format, waiting period |
| N8-7 effect of calibration | P1 | (a) label, later refuse | — | yes | — (instrument list: N7-13) |
| N8-8 other permits | P1 | (a) one form | those permits | yes | — |
| N8-9 evidence | P1 | (a) | — | yes | — |

None of these stops building 08.2 core and the 08.3 machines: gates are built closed. All open P0 items stop the Gate.
