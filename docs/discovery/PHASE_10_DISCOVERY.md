# PHASE_10 / 10.1 — Discovery & Contract (Cost, HR & BI)

Status: DRAFT, prepared **ahead of the formal start** (2026-12-22) at the employer's request to work on several phases in
parallel. PHASE_10 is NOT ACTIVE: it depends on PHASE_04 and PHASE_05 (accepted), PHASE_07 and PHASE_09 (not accepted).
No step state is recorded and no Gate is requested. Nothing here is a migration, engine code or an approved rule.
Phase file: `handoff/03_PHASE_PLAN/PHASE_10.md`. Pages (`UI_PAGE_PHASE_MAP.csv`): 34 (pricing), 35 (management report),
37 (staff performance), 38 (skills and pay). None of the four mockups is signed off.
Base commit read: `0277598` (PHASE_06 branch, step 06.4). Private sources: `ALEEKHAN_PRIVATE_DIR` is not set on this
machine; no private file was opened. **No rate, price, salary, target, margin or KPI value is invented here.**

**Temporary ids.** The PHASE_06 thread owns the shared DEC / C / R / migration numbering. This document uses `P10-D*`
(new decisions), `P10-C*` (conflicts), `P10-R*` (risks) and `INV-10-*` (invariants) until the numbers are assigned. The
shared registers, `openapi-draft.yaml` and the permission matrix are not edited; the contract is in its own file.

Abbreviations: `P34`/`P35` = `handoff/08_UI_AND_UX/DESIGN_CATALOG_52/29_36_commercial_planning_admin/`; `P37`/`P38` =
`…/37_44_hr_workflow_docs_data/`; `TC/0x` = `handoff/10_REFERENCE_SPECS/time_capacity_v1/0x_*`; `ROLES` =
`handoff/05_SECURITY/ROLE_PERMISSION_MATRIX_FA.md`; `SEC` = `handoff/05_SECURITY/SECURITY_BASELINE_FA.md`.

Companions: `PHASE_10_DECISION_PACKET_DRAFT.md` (decisions and questions), `docs/api/phase10-planned.yaml` (contract),
`backend/platform_core/tests/test_api_contract_planned_phase10.py` (contract rules).

## 1. Acceptance cases
| ID | Scenario → expected | Level | Where it lands |
|---|---|---|---|
| FIN-01 | pricing cost derived from approved versions → trace to inputs | P1 | every cost line names its input revision and quantity (INV-10-03, -04) |
| HR-01 | unauthorized salary read via API → denied / field redacted | P0 | separate `hr.payroll.*` permissions and endpoints; no pay field in any other schema (INV-10-07) |
| WIP-03 (PHASE_07) | rework credit duplicate → no double SWU / quantity | P0 | PHASE_10 only reads the PHASE_07 credit ledger, never re-credits (INV-10-10) |
| AI-01 (PHASE_11) | prompt injection asks for payroll → blocked and logged | P0 | payroll is reachable only with the two payroll read permissions; no service account holds them |
| TC15 | the same completion event sent twice → credited once | P0 | owned by PHASE_07; consumed here |
| TC20 | technical admin / operator calls pay or confidential performance API → 403 + audit | P0 | INV-10-07, -08 |
| P34 QA | quote issued, then material price changes → issued quote fixed, new draft version | DRAFT | INV-10-05 |
| P34 QA | validity expired → revalidation needed | DRAFT | §6.3 |
| P35 QA | KPI from a stale source → source time and warning shown | DRAFT | INV-10-12 |
| P35 QA | collection report without finance data → "unknown", never an estimate | DRAFT | INV-10-13 |
| P37 QA | uncontrolled time not deducted without an approved reason; original target never overwritten; no pay in the supervisor's response | DRAFT | INV-10-09, -11, -07 |
| P38 QA | pay path passes performance review, HR and management; requester ≠ approver; AI never changes pay; no pay without permission | DRAFT | §6.4 |

Phase Gate: (a) dashboard traceable to the ledger; (b) unapproved SWU default refused; (c) salary RBAC / ABAC;
(d) source-to-number reproducibility. Trace: §11.

## 2. What can be built before PHASE_07 and PHASE_09
This split decides the order of the ahead-of-start work.

| Part | Reads from | Can start now? |
|---|---|---|
| Rate revisions (labour, machine, overhead) with approval and effective date | PHASE_04 `engineering_resource_class` | **Yes** |
| Material price revisions | PHASE_04 `material_item`, `material_uom` | **Yes** |
| Standard cost of one style at a given quantity | PHASE_04 BOM aggregate and published time standards | **Yes**; result is `INCOMPLETE` where no published time exists |
| Quote revisions (draft → issued, immutable) | standard cost, PHASE_02 customer | **Yes** |
| Skill level, certificate, training record | PHASE_05 `workforce_member`, `workforce_skill_validity` | **Yes** |
| Confidential pay record and pay change request | PHASE_05 `workforce_member`, PHASE_01 approvals | **Yes** for structure and access rules; blocked by DEC-022 for use |
| Metric dictionary, lineage, freshness | all accepted phases | **Yes**; metrics on orders, commitments and capacity only |
| Variance of actual against standard cost | both sides complete | No |
| Actual material cost | PHASE_06 issue / return ledger, PHASE_07 consumption and scrap | No |
| Actual labour and machine cost, SWU, page 37 performance | PHASE_07 activity and quantity ledger | No |
| Quality metrics (first-pass yield, defects, grades) | PHASE_08 | No (PHASE_08 is not a listed dependency, see P10-C12) |
| On-time delivery, cost of shipped serials | PHASE_09 reconciled deliveries | No |

## 3. Conflicts
Status words as in `CONFLICTS.md`.

| ID | Conflict | Sources | Resolution |
|---|---|---|---|
| P10-C1 | The phase file calls the rate entity `CostRateRevision`; P34 splits it into `LaborRateVersion`, `MaterialPriceVersion`, overhead | `PHASE_10.md`; P34 `DATA_MODEL.md` | PROPOSED: `CostRateRevision` for labour / machine / overhead, separate `MaterialPriceRevision` because its owner is Supply, not Finance (P34 permissions). |
| P10-C2 | P34 «HR: مالک نرخ واقعی حقوق» suggests the labour cost rate comes from salaries; `TC/06` says costing keeps an aggregate rate; the phase rule is "no employee pay exposure" | as cited | RESOLVED (employer card 2026-12-22 17:29 UTC, DEC-021 (c), not the recommended (a)): labour rates are computed from the real pay of the members of each skill group. Machine and overhead rates stay entered by Finance. The computation runs inside HR; costing receives only the group rate and the run id. |
| P10-C3 | A rate for a class with one or two people reveals their pay even when labelled aggregate | derived from C2 | Approved 2026-12-24 (fewer than 3 people) → P10-D8. This conflicts with DEC-022 (Finance sees no individual pay): in a group of one the rate is that person's pay. PROPOSED safe default: a small group is flagged, and its rate, its cost lines and any total from which it can be subtracted are shown only to readers with `hr.payroll.read`. The group size is an owner parameter; one member is always small. |
| P10-C4 | Skill level: PHASE_05 stores TRAINED / LEARNER per resource class; page 38 uses levels 1 to 5 with certificates | `workforce/models.py`; P38 | PROPOSED (P10-D6): keep the PHASE_05 row as the only thing scheduling reads; add level, certificate and training as HR detail that refers to it. A level never makes a LEARNER schedulable. |
| P10-C5 | PHASE_05 forbids pay, contact and performance columns in the roster (DEC-086 APPROVED, INV-05-14) | `workforce/models.py` | RESOLVED: PHASE_10 adds separate tables in a separate module; `workforce_member` stays unchanged. |
| P10-C6 | SWU: 60 person-minutes is only a proposal. DEC-012 (b) APPROVED: no fixed value yet, decide before PHASE_07 | DEC-012; `TC/03`; `ENGINE_CONTRACT.json` | OPEN, owned by the PHASE_07 thread. PHASE_10 reads the approved scale revision; without one every SWU figure answers `RULE_NOT_APPROVED` (Gate b). |
| P10-C7 | P35 shows «تحقق خروجی استاندارد ۸۶٪», P37 shows targets and percentages | prototypes | RESOLVED (precedence 5): sample numbers, never seeded or shown. |
| P10-C8 | Page 37 needs an SWU target per person; no document says who sets it or how | P37 | OPEN → P10-D5. |
| P10-C9 | Page 37 names individuals; `TC/06` says individual KPIs need quality, stoppage and resource context and are no automatic basis for pay or discipline | P37; `TC/06` | OPEN → P10-D5. PROPOSED: always shown with context; no ranking list; no automatic link to a pay request. |
| P10-C10 | Currency: P34 offers rial and toman | P34 | OPEN → P10-D2. PROPOSED: stored in rial only; toman is a display option, always labelled. |
| P10-C11 | On-time delivery: P35 asks for both "whole orders" and "weighted by quantity" | P35 | PROPOSED: two separate metrics with separate ids, never one blended figure. |
| P10-C12 | P35 / P37 show quality acceptance, but PHASE_08 is not in the PHASE_10 dependency list | `PHASE_10.md`; P35; P37 | PROPOSED: quality metrics stay `UNAVAILABLE` until PHASE_08 is accepted. If the employer wants them at the PHASE_10 Gate, PHASE_08 becomes a real dependency. |
| P10-C13 | P35 `data_quality_score` as a percent; no rule for computing it exists | P35 `DESIGN_CONTRACT.json` | PROPOSED: no score. Show coverage counts ("n of m operations have a published time") and freshness. |
| P10-C14 | P35 `POST /analytics/query` is a free query endpoint | P35 `API_CONTRACT.md` | PROPOSED: a query names a published metric and allowed dimensions only; no free expression, so field permissions cannot be bypassed. |
| P10-C15 | P37 / P38 API names use a Persian path segment and generic `/commands/…` | P37 `API_CONTRACT.md` | PROPOSED: repository convention, plural nouns plus `POST /{resource}/{id}/{action}` (as C-202). |
| P10-C16 | `engine/redaction.py` refuses outbox payloads with money or pay keys, but only for key names it knows: `pay_value`, `value_rial`, `total_rial` or `margin_rial` would pass | `engine/redaction.py` `is_sensitive_key` | RESOLVED by naming: every pay field contains `salary` and every money field contains `amount`, `price` or `unit_cost`, all known to the guard. A contract test checks each field against `is_sensitive_key`; 10.2 applies the same test to column names. Free-text fields that may quote money (`margin_basis`, reasons, notes) are kept out of audit values. Events still carry ids only. |
| P10-C17 | With those names audit snapshots are redacted, so an audit row does not show the old and new price | `engine/redaction.py` | PROPOSED: revisions are immutable rows, so history is in the revision table; the audit row names the revision id. |
| P10-C18 | «سود و حاشیه» / margin appears in P35 (قیمت × تیراژ) but no margin rule or permission exists | P35; `readiness_legacy_audit_v1/ACCEPTANCE_TESTS_FA.md` | OPEN → P10-D4. PROPOSED: margin has its own field permission and is absent from a response without it. |
| P10-C19 | ROLES gives CEO "R aggregate only as approved" and IT Admin "X salary data by default"; the employer is owner and main admin (DEC-003) | ROLES; DEC-003 | RESOLVED (employer message 2026-12-22 16:47 UTC): the owner may see individual pay. Reading needs fresh MFA and is logged like every other reader. Seeing is not approving: a decision still needs the approver role. System administrators other than the owner see nothing. |
| P10-C20 | Waste appears in the BOM (gross consumption) and again as «پرت و ریسک» in the P34 cost table | PHASE_04 waste rules; P34 | PROPOSED: material cost uses gross BOM consumption, so waste is counted once; "risk" is a separate, named overhead driver only if DEC-021 approves one. |
| P10-C21 | A cost line shows amount and minutes, so any reader of the breakdown can compute the labour rate, while Commercial should not see rates | derived from P34 permissions | PROPOSED: field permission `costing.breakdown.read`; without it `Estimate.lines` is absent. The lines add up to the total, so they also need `costing.margin.read` (P10-C23). |
| P10-C22 | P34 lists tooling, packaging and a fixed cost spread over the order quantity; no document says how they are charged | P34 `cost_breakdown` and cost table | DEC-021, approved 2026-12-24 (10.3c): part of the overhead rate, without a line of their own; the estimate names them. Packaging that is in the BOM is counted as material only. |
| P10-C23 | Margin = price − unit cost, so a reader of both can compute it without the margin permission | derived | PROPOSED: unit and total cost are absent from the estimate without `costing.margin.read`; such a reader sees status and quoted price only. |
| P10-C24 | ROLES gives Finance "R approved payroll subset"; the recommended DEC-022 (a) gives Finance no individual pay | ROLES; packet | Employer message 2026-12-22 16:47 UTC read as "the owner, but not Finance". Finance gets no individual pay; the reading was told to the employer and can be corrected by a grant. |

## 4. Ownership
| Unit | Writes | Reads | Never |
|---|---|---|---|
| Finance / Costing | labour, machine and overhead rate revisions; estimates | material prices, BOM and time totals | individual pay unless DEC-022 names Finance; material prices |
| Supply | material price revisions | own prices | rates, quotes |
| Commercial | quote drafts, issue after approval | quotes; cost and margin only with permission (P10-C23) | rates, cost breakdown (P10-C21) |
| HR | skill levels, certificates, training, pay records, pay requests | performance summary | approving its own request |
| Production | performance context (stoppage reasons, via PHASE_07) | own line's performance; the amount of a pay request waiting for the production manager (DEC-022) | any other pay figure |
| Owner | last stage of a pay change (DEC-022, 2026-12-23) | individual pay (MFA, logged) | a request about himself |
| Management | — | metrics, aggregate cost | individual pay unless DEC-022 names them |
| IT admin | — | job health | pay, prices, rates |

## 5. Data table (proposed for 10.2)
Common rules: UUID key, audit columns, `row_version`; money `numeric(24,4)` in rial; minutes and quantities `numeric`;
no float. Sensitivity: S2 operational, S3 confidential, **S4 pay**.

| Table | Key columns | Constraints | Class |
|---|---|---|---|
| `costing_rate_card` | code, kind (LABOUR / MACHINE / OVERHEAD), rate_unit, resource_class FK NULL, driver NULL | UNIQUE(code); LABOUR ⇒ class kind SKILL; MACHINE ⇒ class kind MACHINE_CLASS; OVERHEAD ⇒ driver set | S3 |
| `costing_rate_revision` | card FK, revision_no, amount_rial ≥ 0, effective_from, effective_to NULL, status, proposed_by, decided_by / at, reason | UNIQUE(card, revision_no); no overlapping APPROVED periods (exclusion); decided_by ≠ proposed_by; once APPROVED only `effective_to` and `status` may change, once, set by the superseding revision; overlap is checked over APPROVED and SUPERSEDED rows so a past date still finds one row | S3 |
| `hr_labour_rate_run` / `_input` | run: resource_class FK (SKILL), pay_as_of, member_count ≥ 1, total_minutes > 0, rule_version, input_hash, small_group, reveals_pay (1005); input: run FK, member FK, pay_record FK, minutes > 0 | immutable; member_count = number of inputs; one input per member; each pay record in force on pay_as_of; no pay value stored in clear; LABOUR rate revisions must name a run of their class, other kinds none | **S4** |
| `costing_material_price_revision` | material FK, uom FK, amount_rial ≥ 0, basis, effective_from / to, valid_until NULL, supplier FK NULL, status, proposed_by, decided_by / at | as above per (material, uom, basis) | S3 |
| `costing_estimate` | estimate_no, style_revision FK, bom_revision FK, opc_revision FK, quantity > 0, as_of date, status, completeness, input_hash, rule_version, total_amount_rial NULL | total NULL ⇔ completeness = INCOMPLETE; immutable after CALCULATED | S3 |
| `costing_estimate_line` | estimate FK, component, source_kind, source_id, source_revision, input_qty, input_unit, rate_revision FK / price_revision FK NULL, amount_rial NULL, problem NULL | amount NULL ⇔ problem set; immutable | S3 |
| `costing_quote` / `costing_quote_revision` | quote_no, customer FK; revision_no, estimate FK, unit_price_rial, margin_amount_rial (signed), margin_basis, valid_until, status, issued_by / at | one ISSUED per quote; ISSUED row immutable except its later status; issued_by ≠ created_by | S3 |
| `costing_material_cost_snapshot` | serial FK, material FK, issued / returned / consumed / scrapped qty, price_revision FK, amount_rial NULL, ledger watermark | phase-file entity `MaterialCostSnapshot`; **waits for PHASE_06 acceptance and PHASE_07 consumption**; immutable | S3 |
| `costing_actual_snapshot` / `_line` | serial FK, as_of, ledger watermarks, completeness | phase-file entity `ActualCost`; **not before PHASE_07 / 09**; immutable; its operations are added to the contract then | S3 |
| `costing_variance` | estimate FK, actual snapshot FK, component, `price_variance_amount_rial`, `quantity_variance_amount_rial` (signed) | **waits for the actual snapshot**; same component on both sides; no figure if either side is incomplete | S3 |
| `hr_skill_assessment` | skill_validity FK, level 1–5, assessed_on, review_due NULL, assessed_by, status | CHECK level; decided by another person | S3 |
| `hr_certificate` | member FK, resource_class FK, title, issued_on, valid_until NULL, document FK NULL, status | valid_until ≥ issued_on | S3 |
| `hr_training_record` | member FK, title, start / end, result, document FK NULL | end ≥ start | S3 |
| `hr_pay_record` | member FK, salary_value (encrypted at rest), effective_from, source_request FK, created_by | each record starts after the member's newest one, the end is derived in a view; insert only by an APPROVED request; append-only | **S4** |
| `hr_pay_change_request` / `_decision` | member FK, proposed_salary_value (encrypted), reason, effective_from, status, requested_by; decision: stage, decided_by / at, note | stages in order; every decider ≠ requester and ≠ each other | **S4** |
| `hr_pay_change_cancellation` (10.3m) | request FK, reason, status, requested_by, decided_by / at, note | one open per request; only before the start date; decider ≠ requester of either, ≠ the person | **S4** |
| `hr_pay_access_log` | actor, member FK, purpose, at, request_id | append-only; written in the same transaction as the read | S4 |
| `hr_performance_target` / `_revision` | member or line, period, original SWU, adjusted SWU, reason, approved_by | original immutable; **not before PHASE_07** | S3 |
| `analytics_metric` / `_revision` | code, name_fa, formula_key, formula_text, unit, required_sources, allowed_dimensions, owner_unit, status, proposed_by, decided_by / at | one PUBLISHED revision per metric; published revision immutable | S2 |
| `analytics_metric_snapshot` / `_lineage` | metric_revision FK, dimensions, period, value NULL, state, coverage, source watermarks, input_hash; lineage: source_type, source_id, contribution | value NULL ⇔ state ≠ OK; immutable; no pay table may be a source | S2/S3 |

## 6. State machines (proposed)
### 6.1 Rate and material price revision
`PROPOSED → APPROVED → SUPERSEDED`; `PROPOSED → REJECTED`. Approval by another person with fresh MFA. A new
approved revision sets the end date and SUPERSEDED status of the previous one, nothing else; past estimates keep their revision.
### 6.2 Estimate
`DRAFT → CALCULATED → REVIEWED → SUPERSEDED`. Completeness is separate: `COMPLETE`, `INCOMPLETE` (with one problem per
missing input). An `INCOMPLETE` estimate shows its known lines but no total.
### 6.3 Quote revision
`DRAFT → REVIEWED → ISSUED → EXPIRED | REVISED | WITHDRAWN`. Issue needs a COMPLETE, REVIEWED estimate, a validity date
and an approver other than the author. After expiry a new offer with fresh prices is needed; nothing is extended in
place. The rule holds per customer and style revision, not per quote (P10-D10 = DEC-176, answered): the estimate is
dated and calculated after the last valid day. Before the end an
offer may be prolonged once on the old estimate; the next time it needs an estimate calculated after that renewal (10.3r, DEC-176, PROVISIONAL).
Withdrawing an offer after its last valid day makes it EXPIRED. An estimate
of a future day is not used for a quote.
### 6.4 Pay change request
`DRAFT → PERFORMANCE_REVIEW → HR_REVIEW → MANAGEMENT_APPROVAL → APPROVED → EFFECTIVE`; any stage `→ REJECTED`;
`DRAFT → WITHDRAWN`; `APPROVED → CANCELLED` before the start date, asked by HR and approved by the owner (10.3m, P10-D11). `submitPayChangeRequest` leaves DRAFT; `EFFECTIVE` is reached when the pay record is inserted on
its effective date. Writes answer without the pay value, because idempotency records store response bodies. No service account can create or decide one (AI never changes pay). Persons: DEC-022.
### 6.5 Metric revision
`PROPOSED → APPROVED → PUBLISHED → RETIRED`; `PROPOSED → REJECTED`. Publishing a new revision retires the previous
one; `retireMetricRevision` retires without a successor. A changed formula is a new revision; old snapshots keep the old revision and
show its number.
### 6.6 Events (ids and revision numbers only)
`CostRateApproved`, `MaterialPriceApproved`, `EstimateCalculated`, `QuoteIssued`, `SkillAssessmentApproved`,
`CertificateExpired`, `MetricPublished`. Pay requests emit **no** outbox event; their history is in the HR tables.

## 7. Invariants (engine and database; tested from 10.2)
- **INV-10-01** Material, labour, machine and overhead are separate components; a person-minute is never priced with a
  machine rate or the reverse. Waiting time has no line of its own (DEC-021: in the overhead rate).
- **INV-10-02** The amount of an approved revision is never edited; at most one is valid per key and date.
- **INV-10-03** Every cost line names the exact source revision, quantity, unit and rate or price revision.
- **INV-10-04** Same inputs → same `input_hash` and same amounts, independent of row order.
- **INV-10-05** An issued quote never changes when a price, rate, BOM or time changes.
- **INV-10-06** A missing price, rate, unit conversion or published time is a named problem and removes the total; it is
  never replaced by zero, an average or an expired value.
- **INV-10-07** Pay values exist only in `hr_pay_*` tables and only in responses of `hr.payroll.*` operations; they are
  absent from logs, audit values, events, metrics, search and exports.
- **INV-10-16** A labour rate names the run that produced it; the run names its pay records, so the rate can be recomputed.
  Inputs are readable only with `hr.payroll.read`. A labour rate is never typed in by hand.
- **INV-10-08** Every read of an individual pay value writes one access-log row; if the log cannot be written, the read
  fails. A refused attempt is audited too.
- **INV-10-09** Time is removed from a performance denominator only with an approved stoppage reason.
- **INV-10-10** PHASE_10 never credits work; SWU = PHASE_07 credited minutes ÷ approved scale revision.
- **INV-10-11** The original target is immutable; a change is a revision with a reason and an approver.
- **INV-10-12** Every metric shows its revision, period, source watermarks and state (`OK`, `STALE`, `UNAVAILABLE`,
  `NOT_APPROVED`).
- **INV-10-13** Order value is never labelled as collected money; without a finance source the metric is `UNAVAILABLE`.
- **INV-10-14** Every metric value can be opened down to the source rows the reader may see; hidden rows are counted,
  not listed.
- **INV-10-15** PHASE_10 writes to no table of another module.

## 8. Refusal reasons (under existing top-level codes; `ErrorCode` unchanged)
| Reason | Top-level code |
|---|---|
| `REQUIRED`, `INVALID`, `RATE_PERIOD_OVERLAP`, `PRICE_PERIOD_OVERLAP`, `RATE_CLASS_MISMATCH`, `CERTIFICATE_DATES_INVALID`, `PAY_START_NOT_AFTER_LATEST`, `METRIC_DIMENSION_NOT_ALLOWED`, `METRIC_SOURCE_NOT_ALLOWED`, `LABOUR_GROUP_EMPTY`, `LABOUR_PAY_MISSING`, `LABOUR_DATA_PENDING`, `LABOUR_ASSIGNMENT_MISSING`, `LABOUR_CALENDAR_NOT_APPROVED`, `LABOUR_SHORT_DAY`, `LABOUR_NO_MINUTES` | `VALIDATION_FAILED` |
| `STATE_NOT_ALLOWED`, `CARD_ALREADY_EXISTS`, `PERIOD_ALREADY_USED`, `ESTIMATE_INCOMPLETE`, `ESTIMATE_NOT_REVIEWED`, `ESTIMATE_OUTDATED` (10.3d), `MASTER_NOT_ACTIVE` (10.3d), `QUOTE_EXPIRED`, `QUOTE_RENEWAL_USED` (10.3r, DEC-176), `QUOTE_ISSUED_IMMUTABLE`, `PAY_REQUEST_STAGE_ORDER`, `PAY_MEMBER_INACTIVE` (10.3k, P10-D12), `PAY_CANCEL_TOO_LATE` and `PAY_CANCEL_PENDING` (10.3m, P10-D11), `METRIC_NOT_PUBLISHED`, `LABOUR_RUN_BUSY` (10.3e), `LABOUR_DATA_CHANGED` (10.3e), `LABOUR_RUN_TIME_LIMIT` (10.3e) | `STATE_TRANSITION_NOT_ALLOWED` |
| `ESTIMATE_REVIEW_BY_OWNER`, `ESTIMATE_REVIEW_BY_FINANCE` (10.3h, P10-D16): the caller may review, but not this estimate; no reason is given | `ACCESS_DENIED` |
| `COSTING_METHOD_NOT_APPROVED`, `SKILL_LEVEL_NOT_APPROVED`, `METRIC_DIMENSION_NOT_LISTED`, `METRIC_SOURCE_NOT_LISTED`; later, with PHASE_07: `SWU_SCALE_NOT_APPROVED` | `RULE_NOT_APPROVED` |
| `APPROVER_IS_MAKER`, `PAY_STAGE_ALREADY_DECIDED`, `OWN_RECORD` | `SELF_APPROVAL_FORBIDDEN` |

The list is that of the code (10.4, tested). `PAY_ACCESS_NOT_APPROVED` was dropped: DEC-022 is answered, and without a role
every operation answers `ACCESS_DENIED`.

## 9. UI binding (all DRAFT; sign-off needed before 10.5)
| Page | Element | Binding | Note |
|---|---|---|---|
| 34 | quantity, technical basis, currency | `createEstimate` | «نمونه مشابه» and «تخمین بدون OPC» REJECTED: they would hide missing data |
| 34 | cost table per unit | `getEstimate` lines | one row per component; missing input shown as text, not zero |
| 34 | cost against quantity chart | several estimates | only quantities the user asked for; no interpolation |
| 34 | version comparison, issue | `listQuotes`, `issueQuoteRevision` | issued rows read-only |
| 35 | KPI cards, trend, reports | `queryMetric` | state and source time on every card |
| 35 | «فروش/وصول» | `UNAVAILABLE` | no finance source |
| 35 | drill-down | `getMetricLineage` | respects the reader's scope |
| 37 | whole page | `getPerformanceSummary` | LATER, needs PHASE_07; until then an explicit "no production data yet" state |
| 38 | skill table | `listSkillAssessments` | level next to validity |
| 38 | pay box | `getMemberPay` | without permission the box shows only «دسترسی محدود»; no hidden value in the response |
| 38 | requests table | `listPayChangeRequests` | own stage only |

Prototype API names map as follows: `/costing/estimates`, `/costing/quotes` and `…/issue` kept; `/analytics/query` →
`queryMetric`; `/analytics/lineage/{metric}/{snapshot}` → `getMetricLineage`; `GetEmployeeSkills`, `GetSkillValidity` →
`listSkillAssessments`; `RequestSalaryReview`, `SubmitHRReview`, `ApproveSalaryChange` → `createPayChangeRequest`,
`submitPayChangeRequest`, `decidePayChangeRequest`; `GetTargetHistory`, `RequestTargetRevision`, `ApproveTargetRevision` → LATER (PHASE_07).

## 10. Risks
| ID | Risk | L | I | Mitigation | Owner |
|---|---|---|---|---|---|
| P10-R1 | No operation has a published standard time yet (DEC-011 method sheet unsigned), so every real estimate is INCOMPLETE | H | H | show it plainly; ask for the method sheet; never fill with averages | Employer + Engineering |
| P10-R2 | No verified rate or price exists (register DEC-021) | H | H | entry screens first; values only from Finance / Supply | Finance + Supply |
| P10-R3 | Pay leaks through a side path (log, export, metric, small group) | M | H | field names known to the redaction guard (P10-C16), INV-10-07 contract and database tests, small-group warning, 10.7 privacy tests | Implementer + Reviewer |
| P10-R9 | Finance learns a person's pay from the rate of a small skill group (follows from DEC-021 (c)) | H | H | P10-D8 hiding rule, small-group flag, test that subtraction does not reveal it | Employer + HR |
| P10-R4 | PHASE_06 / 07 / 09 change tables this design reads | H | M | only read models at the boundary; rebase and re-check at the formal start | PHASE_10 thread |
| P10-R5 | Migrations written early collide with other phases | H | M | temporary numbers; renumber after 09 is merged | PHASE_10 thread |
| P10-R6 | Individual performance figures used as automatic discipline | M | H | P10-D5; context always shown; no ranking | Employer + HR |
| P10-R7 | Encryption key for pay values lost or stored in the repository | L | H | key outside the repository, restore test in 10.7 | IT |
| P10-R8 | Mockups change after the UI is built | M | M | sign-off before 10.5 | Employer |

## 11. Gate trace (planned)
| Gate item | Proof | Step |
|---|---|---|
| (a) dashboard traceable to ledger | lineage test: sum of contributions = shown value | 10.3 / 10.6 |
| (b) unapproved SWU refused | `SWU_SCALE_NOT_APPROVED` test with no approved scale | 10.3 / 10.4 |
| (c) salary RBAC / ABAC; HR-01, TC20 | every role × every payroll operation; contract scan for pay fields | 10.1 (contract) / 10.4 / 10.7 |
| variance (phase file) | component-by-component test on synthetic complete pairs | after PHASE_07 / 09 |
| (d) reproducibility; FIN-01 | recompute from stored revisions gives the same hash and amounts | 10.3 |

## 11a. Open points found in 10.2 (settle before 10.3)
| Point | Handling |
|---|---|
| A small-group rate is one person's pay in clear in `costing_rate_revision` and derivable from estimates | P10-D8; the hiding rule is a 10.3 / 10.4 requirement |
| Labour rate = run result, completeness of the group, learners, minutes basis | 10.3 engine; the minutes basis is asked with DEC-021 follow-ups |
| `input_hash` of a run must not cover pay values, they could be guessed from it | 10.3 rule: hash ids, dates and minutes only |
| A wrong approved rate cannot be replaced by one with the same start date | 10.3: a correction starts on a later date; ask Finance if that is enough |
| An approved pay request starting on or before the newest record can never take effect; an INCOMPLETE estimate can never be superseded | 10.3: refuse the first at request time; allow the second |
| A STALE metric keeps no value, but page 35 shows the old value with a warning | open after 10.4: needs a migration (guard of 10.2) before 10.5 shows it |
| A person may request or decide their own pay or skill | 10.3: refuse (`SELF_APPROVAL_FORBIDDEN`) |
| Completing a training has no operation; one metric snapshot is one dimension combination | done in 10.4: `completeTrainingRecord`, list of values |
| The read-only database role gets SELECT on pay tables (`ops/db/grants.sql` line 137) | revoke when the migrations are merged, at the latest in 10.7 |

## 12. Out of scope
Statutory payroll, tax, insurance and payslips; invoices and collections; accounting entries; any write to Rahkaran; AI
recommendations on pay (PHASE_11); attendance devices.
