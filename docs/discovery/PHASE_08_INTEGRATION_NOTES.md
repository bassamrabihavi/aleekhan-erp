# PHASE_08 / 08.2 (independent part) — integration notes

Work-ahead: PHASE_08 is not formally started. Built 2026-12-22 / 23 on `cloud-vm` without `ALEEKHAN_PRIVATE_DIR` from
`PHASE_08_DISCOVERY.md` revision 7 (§4.2a, §4.2b, §5, §6, §11). No shared register was edited; the texts below are pasted by the
orchestrator when PHASE_06 is accepted and PHASE_08 is started. Evidence: `reports/phase-08/step-2/REPORT.md`.

## 1. What exists
19 `quality_*` tables, 22 `phase08_*` functions, no quality record, and the permission matrix of the routed operations (file d, §19).
Since 08.2b also the 17 tables of the product part (0804 - 0806), without engine and operations: §20 - §25.

## 2. Numbers (integrated on 2026-12-23)
The branch holds PHASE_06 up to 0061 (contract 0.21.0-draft) and PHASE_07 with 0700 - 0703. PHASE_08 follows the same convention (hundreds = phase):
`0800_phase08_quality_core` (depends on `0703_phase07_matrix_v70`), `0801_phase08_quality_core_guards`, `0802_phase08_rollback_guard`,
`0803_phase08_matrix_v80`, `0804_phase08_product_quality`, `0805_phase08_product_quality_guards`, `0806_phase08_product_quality_rollback_guard`. The former names 0057_wa08a - d appear only in old logs and reports.

If the numbers change once more: `git mv` the files, their `dependencies`, `backend/platform_core/tests/phase08_names.py` (all tests read it),
`SCHEMA_MIGRATION_HEAD` in `engine/events.py` and its golden file, `ensure_phase08_catalogue` in `devtools/phase08_factories.py`. When PHASE_07 renumbers, only the
`dependencies` line of our first migration changes: `phase08_names.BEFORE` and `backend/scripts/db_roundtrip.sh` read it from there. A name keeps the form `NNNN_name` (`ck_outbox_event_schema_migration_fmt`). A database that
applied the old names is reversed first.

Matrix labels: version 8.0, `DECISION` DEC-143 (N8-1), `PREVIOUS_VERSIONS` = what the PHASE_07 matrix leaves (`qa_inspector` and `operator_terminal` 7.0,
`owner_admin` 6.1, `commercial_manager` 6.0). A matrix migration above this one restores its versions in the same way.

## 3. Text for `docs/db/ERD.md` (new section)
> ## PHASE_08 tables, independent part (step 08.2)
>
> Owning module `quality_*`. Every FK is PROTECT and leads an index. Quantities are `numeric(24,6)` or integers, never
> float. No new 14-digit column (serial and material are FKs). Seeds nothing: no grade, criterion, defect code, sample
> size, limit, permission or role.
>
> ```
> quality_grade (PRODUCT with rank | MATERIAL without; PROPOSED -> APPROVED -> RETIRED; second person approves;
>     never retired: A+, A, B, C and a grade that an approved standard uses)
> quality_defect (code UNIQUE; same life cycle)
> quality_sample_plan 1-N quality_sample_plan_revision (one APPROVED) 1-N quality_sample_plan_rule
>     (ranges never overlap: EXCLUDE; a row for every class counts for each class)
> quality_spec (PRODUCT: one customer, all his products or one product type | MATERIAL: one per material, no customer;
>     never approved on both product levels)
>     1-N quality_spec_revision (APPROVED periods never overlap: EXCLUDE; -> sampling revision, -> source document)
>         1-N quality_spec_characteristic, 1-N quality_spec_grade_criterion -> quality_grade
> quality_ncr (subject MATERIAL_LOT | SERIAL; OPEN -> CONTAINED -> INVESTIGATED <-> ACTION_APPROVED -> VERIFIED ->
>     CLOSED; optional warehouse_quality_hold)
>     1-N quality_ncr_defect -> quality_defect      1-N quality_ncr_transition (append-only, written by the database)
>     1-N quality_ncr_evidence (append-only, CLEAN document revision)
>     1-N quality_capa_action (supersedes a NOT_EFFECTIVE action) 1-1 quality_capa_check (append-only)
> quality_defect_report (optional serial; REPORTED -> LINKED_TO_NCR | DISMISSED) 1-N quality_defect_report_evidence
> quality_deviation_permit (serial, kind, revision or package, grades only for GRADE_DIFFERENCE, quantity, window;
>     DRAFT -> SUBMITTED -> APPROVED | REJECTED; APPROVED -> EXPIRED | REVOKED; "used up" is derived, no state)
>     1-N quality_deviation_permit_approval (append-only)
> ```

## 4. Text for `CHANGELOG.md`
> ### 08.2 Database, independent part (work-ahead)
> - Added: migrations `<a>` (19 `quality_*` tables), `<b>` (22 `phase08_*` functions, triggers, two exclusion
>   constraints), `<c>` (rollback guard, seeds nothing); models `backend/platform_core/quality/`; test factories
>   `devtools/phase08_factories.py`; tests `test_phase08_schema.py`, `test_phase08_db_races.py`,
>   `test_phase08_migrations.py`; PHASE_08 sections of `ops/db/grants.sql`, `ops/db/roles_check.sh`,
>   `backend/scripts/db_roundtrip.sh`.
> - Changed: migration head in `engine/events.py`, the event catalogue golden file and the PHASE_03 – 06 migration tests.
> - Not included: inspections, submissions, dispositions, release record, product holds, returns, permit use ledger,
>   permissions of operations that are not routed.

## 5. Text for the ops documents
- `docs/ops/ROLLBACK.md`: "`<c>` refuses its reverse (`PHASE08_ROLLBACK_REFUSED`) while any `quality_*` row exists: the
  rows are quality evidence. Without rows the reverse to the previous head is clean."
- `docs/ops/DB_ROLES.md`: "PHASE_08: no DELETE on the ten master, revision, case, action, report and permit tables;
  evidence, checks and approvals append-only; no INSERT on `quality_ncr_transition` (written by the SECURITY DEFINER
  trigger `phase08_ncr_history_writer`). The rows of a DRAFT revision and the defects of an OPEN case keep DELETE; the
  triggers limit it."

## 6. What the later steps must add
- Permit use ledger and release record: **tables and rules built in 08.2b (§20)**; the text below is kept for the engine step.
- **Permit use ledger** `quality_deviation_permit_use`: needs the release record (PHASE_07) and the shipment line
  (PHASE_09). USE stays inside the quantity of the release record. GIVE_BACK is written by our decision on the return of a wrong entry, for the
  counted quantity, in every state of the permit (DISCOVERY §4.2b); there is no dispatch reversal.
  **Agreed with PHASE_09 (2026-12-23):** one booking call per shipment with all its lines; permits locked in ascending id; the function never locks an
  order line, a sales document line or a stock balance.
- **Release record** (PHASE_07 step): `deviation_permit_id` NULL, immutable, set exactly for a grade lower than required; trigger under the
  permit row lock: Σ (quantity − given back) of the not withdrawn records that name the permit ≤ permit quantity. `quality.pure.remaining_quantity`
  knows no given-back quantity yet; it gets it in that step. This is the only formula for what is left
  (REV-1209); there is no EXHAUSTED state to add (REV-1208). `work_batch_id` NOT NULL.
- **Batch**: `quality_ncr.subject_kind` WORK_BATCH / QC_SUBMISSION and the batch reference of a defect report widen a
  CHECK and add nullable FKs.
- **08.3 lock rule**: a command that changes a case and its actions locks the case row first, then the actions. The
  child triggers share-lock the case; locking an action first can deadlock with a plan approval.
- **08.3**: audit and outbox event types (§7 of the discovery), error codes from the rule names in the messages.

- **08.4**: show `content_editors` only to those who read the record (it holds user ids). Every statement that changes content must set `updated_by`;
  rows of a draft are deleted only after the draft itself was updated in the same transaction (`ck_*_delete_names_editor`).

## 7. Guards that rest on a PROPOSED rule
Each is changed by one new migration that re-creates the named function or constraint; no data change is needed.

| Rule | Status | Where |
|---|---|---|
| Narrowing of a customer's standard by product type; never both levels approved | our proposal | `phase08_spec_guard`, `phase08_spec_revision_guard` (`ck_quality_spec_revision_one_level`) |
| A grade used by an approved standard is not retired (REV-1241) | our safeguard | `phase08_grade_guard` (`ck_quality_grade_not_in_use`) |
| Only an APPROVED defect code is recorded on a case | N8-2, proposed | `phase08_ncr_defect_guard` |
| Way back, plan approver, answer to a failed action, settled actions | our method around the N8-6 answer (decided: a corrective action done, evidence, verifier did not act) | `phase08_ncr_guard`, `phase08_capa_guard` |
| Permit approver is not the requester; approval capacities of the kinds that are not about a grade | N8-8, proposed | `phase08_*permit*` functions |
| Second person for grade, defect, sampling and standard approval; nobody decides what he edited | proposed | CHECK constraints, `phase08_editors`, `phase08_child_editor` (`content_editors`) |
| A permit names a standard revision that is APPROVED and not over, of the customer of the order, of the product type of the serial or of all types, with a period that overlaps the window of the permit | proposed (follows from the match rule) | `phase08_permit_guard` |
| A sampling row for every class and one for a single class may not cover the same quantity | proposed | `ex_quality_sample_plan_rule_range` |

Decided by the employer: grade order A+ > A > B > C; "same or higher grade is free"; criteria per customer only (DEC-019 Q3, 2026-12-22
19:55 UTC: `quality_spec.customer_id` compulsory for a product standard, no fallback);
one factory standard per material, without a customer (employer card, 2026-12-23 04:32 UTC: `ck_quality_spec_customer_by_subject`, `uq_quality_spec_material_scope`).
A permit for a lower grade needs consent and the approvals QA and COMMERCIAL of two people (DEC-019 Q6, employer card, 2026-12-23 04:34 UTC:
`ck_quality_deviation_permit_consent`, `…_two_approvers`, `…_approval_two_people`).
The four product grades are therefore not retired without a new decision (`ck_quality_grade_decided_not_retired`). The grades are entered as PROPOSED
rows and approved by a second person in the system; no migration records an approval.

---

# PHASE_08 / 08.3 (independent part) — integration notes

The engine: `backend/platform_core/quality/{commands,gates,inputs,machines,pure,refusals}.py` and `quality/services/`. No migration,
no permission, no route. Nothing outside `quality/` calls it.

## 8. Rule gates and their names
`quality/gates.py`; `APPROVED_GATES` holds DEC-019-Q6 (employer card, 2026-12-23 04:34 UTC), N8-3 = DEC-145 (card, 06:31 UTC), N8-6 = DEC-147 (card, 10:32 UTC), N8-5 = DEC-150 (card, 2026-12-24 04:36 UTC) and N8-2 = DEC-149 (employer message, 2026-12-24 08:23 UTC: what went ahead provisionally is approved).
`PROVISIONAL_GATES` is empty. Opening one = one reviewed commit that adds its key; before that, compare the code behind it with
the decision (`gates.IMPLEMENTED` = the recommended option, **not approved**). When the N8 proposals get DEC ids: rename the keys in
`GATE_REASON`, `OPERATION_GATES`, `CONDITIONAL_GATES`, `IMPLEMENTED`; the refusal then carries `decision_id`.

| Gate | Closes | Refusal reason |
|---|---|---|
| DEC-019-Q2-MATERIAL | `approveQualityGrade` (material_grade) | `GRADE_POLICY_NOT_DECIDED` |
| DEC-019-Q6 (**open**, decided) | nothing any more; `approveDeviationPermit` if the entry is removed | `DEVIATION_POLICY_NOT_DECIDED` |
| N8-2 (**open**, decided, DEC-149) | nothing any more; `approveDefectCode` if the entry is removed | `DEFECT_MASTER_NOT_DECIDED` |
| N8-5 (**open**, decided) | nothing any more; the nine operations of the QC hand-over if the entry is removed | `QC_HANDOVER_NOT_DECIDED` |
| N8-3 (**open**, decided) | nothing any more; `approveSamplePlanRevision` if the entry is removed | `SAMPLING_NOT_DECIDED` |
| N8-6 (**open**, decided) | nothing any more; `approveNcrAction`, `verifyNcr`, `closeNcr`, `cancelApprovedCapaAction`, `recordCapaEffectiveness` if the entry is removed | `NCR_POLICY_NOT_DECIDED` |
| N8-8 | `approveDeviationPermit` (kind_not_grade) | `DEVIATION_KIND_NOT_DECIDED` |

A product grade code other than A+ / A / B / C, or with another rank, is refused `PRODUCT_GRADE_NOT_DECIDED` (DEC-019 Q2); it has no switch.

## 9. Text for `docs/engine/ERROR_CODES.md` (section PHASE_08)
> No new top-level code. The reason is in `errors[].code`; pinned by `tests/golden/phase08_refusals.golden.json`.
> All are listed in `refusal_reasons` of `docs/api/planned/phase-08.yaml`.
>
> | Top-level code | Reasons |
> |---|---|
> | `VALIDATION_FAILED` | `REQUIRED`, `INVALID`, `CODE_ALREADY_EXISTS`, `SPEC_SCOPE_ALREADY_EXISTS`, `SAMPLE_RANGES_OVERLAP`, `UNIT_MISMATCH`, `LIMITS_NOT_ORDERED`, `MATERIAL_GRADE_HAS_NO_RANK`, `SUBJECT_REFERENCE_MISMATCH`, `VALIDITY_WINDOW_INVALID`, `DEVIATION_GRADES_MISSING`, `DEVIATION_GRADES_NOT_LOWER`, `DEVIATION_REVISION_MISSING`, `ACTION_OWNER_CANNOT_COMPLETE` |
> | `STATE_TRANSITION_NOT_ALLOWED` | `STATE_NOT_ALLOWED`, `SPEC_REVISION_IMMUTABLE`, `SPEC_WITHOUT_CRITERIA`, `REVISION_OLDER_THAN_APPROVED`, `SAMPLE_PLAN_EMPTY`, `NO_APPROVED_SPEC`, `SPEC_AMBIGUOUS`, `SPEC_LEVEL_CONFLICT`, `SAMPLE_PLAN_NOT_APPROVED`, `GRADE_NOT_APPROVED`, `GRADE_IS_DECIDED`, `GRADE_IN_USE`, `DEFECT_CODE_NOT_APPROVED`, `LOT_HOLD_NOT_ACTIVE`, `REQUIRED_GRADE_NOT_MAPPED`, `GRADE_NOT_RANKED`, `QUALITY_GRADE_NOT_ELIGIBLE`, `NCR_CONTAINMENT_MISSING`, `NCR_EVIDENCE_MISSING`, `NCR_NOT_VERIFIED`, `NCR_HOLD_STILL_ACTIVE`, `CAPA_ACTION_MISSING`, `CAPA_NOT_EFFECTIVE`, `CAPA_ACTION_NOT_ANSWERED`, `CAPA_ALREADY_ANSWERED`, `DEVIATION_NOT_VALID`, `DEVIATION_DOES_NOT_MATCH`, `DEVIATION_PERMIT_NOT_NAMED`, `DEVIATION_QUANTITY_EXCEEDED`, `DEVIATION_APPROVAL_MISSING`, `DEVIATION_CONSENT_MISSING`, `UPSTREAM_PHASE_NOT_AVAILABLE` |
> | `FILE_NOT_RELEASED` | `EVIDENCE_NOT_CLEAN` |
> | `SELF_APPROVAL_FORBIDDEN` | `APPROVER_IS_MAKER`, `CANCELLER_IS_ACTION_OWNER`, `VERIFIER_IS_ACTION_OWNER`, `VERIFIER_WORKED_ON_CASE`, `APPROVER_ALREADY_APPROVED` |
> | `ACCESS_DENIED` | `DEVIATION_CAPACITY_NOT_HELD` |
> | `RULE_NOT_APPROVED` | `GRADE_POLICY_NOT_DECIDED`, `PRODUCT_GRADE_NOT_DECIDED`, `DEVIATION_POLICY_NOT_DECIDED`, `DEVIATION_KIND_NOT_DECIDED`, `DEFECT_MASTER_NOT_DECIDED`, `SAMPLING_NOT_DECIDED`, `NCR_POLICY_NOT_DECIDED` |

## 10. Text for `docs/integration/EVENT_CATALOGUE.md` (section PHASE_08)
> Producer `platform_core.quality`, version 1, S1: ids and states only. `*.approved` of grade, standard, sampling, defect and permit, and the
> case events keep the names of the discovery §7. There is no `quality.deviation_permit.used`: what is left of a permit is derived.
>
> | Event | Payload | Meaning |
> |---|---|---|
> | `quality.capa_action.approved` | id, ncr_id, state | action approved with its plan |
> | `quality.capa_action.cancelled` | id, ncr_id, state | action cancelled |
> | `quality.capa_action.changed` | id, ncr_id, state | planned action changed |
> | `quality.capa_action.done` | id, ncr_id, state | action done, evidence attached |
> | `quality.capa_action.effective` | id, ncr_id, state | action checked: effective |
> | `quality.capa_action.not_effective` | id, ncr_id, state | action checked: not effective, needs an answer |
> | `quality.capa_action.planned` | id, ncr_id, state | action planned |
> | `quality.defect.approved` | id, status | defect code approved (gated by N8-2) |
> | `quality.defect.changed` | id, status | proposed defect code changed |
> | `quality.defect.proposed` | id, status | defect code proposed |
> | `quality.defect.retired` | id, status | defect code retired (final) |
> | `quality.defect_report.created` | id, ncr_id, status | defect reported from the shop floor (no QC result) |
> | `quality.defect_report.dismissed` | id, ncr_id, status | defect report dismissed with a note |
> | `quality.defect_report.linked` | id, ncr_id, status | defect report linked to a non-conformity case |
> | `quality.deviation_permit.approval_recorded` | id, serial_id, state | one of the needed approvals recorded (lower grade: DEC-019 Q6) |
> | `quality.deviation_permit.approved` | id, serial_id, state | deviation permit approved (lower grade: DEC-019 Q6; other kinds gated by N8-8) |
> | `quality.deviation_permit.changed` | id, serial_id, state | draft of a deviation permit changed |
> | `quality.deviation_permit.created` | id, serial_id, state | deviation permit drafted |
> | `quality.deviation_permit.expired` | id, serial_id, state | window of the permit is over (system) |
> | `quality.deviation_permit.rejected` | id, serial_id, state | deviation permit rejected |
> | `quality.deviation_permit.revoked` | id, serial_id, state | deviation permit revoked |
> | `quality.deviation_permit.submitted` | id, serial_id, state | deviation permit submitted for approval |
> | `quality.grade.approved` | id, status | grade code approved by a second person |
> | `quality.grade.proposed` | id, status | grade code proposed |
> | `quality.grade.retired` | id, status | grade code retired (final) |
> | `quality.ncr.action_approved` | id, state | action plan approved by a second person (N8-6) |
> | `quality.ncr.changed` | id, state | open case changed |
> | `quality.ncr.closed` | id, state | case closed with evidence (N8-6; final) |
> | `quality.ncr.contained` | id, state | case contained |
> | `quality.ncr.investigated` | id, state | root cause recorded |
> | `quality.ncr.opened` | id, state | non-conformity case opened |
> | `quality.ncr.plan_reopened` | id, state | case back to analysis: an action failed or was cancelled after approval |
> | `quality.ncr.verified` | id, state | effect verified by the quality manager (N8-6) |
> | `quality.sample_plan.created` | id | sampling plan created (header) |
> | `quality.sample_plan_revision.approved` | id, sample_plan_id, status | sampling plan revision approved by a second person (N8-3) |
> | `quality.sample_plan_revision.changed` | id, sample_plan_id, status | draft of a sampling plan revision changed |
> | `quality.sample_plan_revision.drafted` | id, sample_plan_id, status | sampling plan revision drafted |
> | `quality.sample_plan_revision.rejected` | id, sample_plan_id, status | sampling plan revision rejected |
> | `quality.sample_plan_revision.submitted` | id, sample_plan_id, status | sampling plan revision submitted for approval |
> | `quality.sample_plan_revision.superseded` | id, sample_plan_id, status | sampling plan revision replaced by a newer approved one |
> | `quality.spec.created` | id | quality standard of a customer or of a material created (header) |
> | `quality.spec_revision.approved` | id, spec_id, status | standard revision approved; the one before it stays in force until this one starts |
> | `quality.spec_revision.changed` | id, spec_id, status | draft of a standard revision changed |
> | `quality.spec_revision.drafted` | id, spec_id, status | standard revision drafted |
> | `quality.spec_revision.rejected` | id, spec_id, status | standard revision rejected |
> | `quality.spec_revision.retired` | id, spec_id, status | standard revision retired; in force until now, or never if it had not started |
> | `quality.spec_revision.submitted` | id, spec_id, status | standard revision submitted for approval |
> | `quality.spec_revision.superseded` | id, spec_id, status | standard revision replaced by a newer approved one |
> | `quality.spec_revision.window_changed` | id, spec_id, status | end of an approved standard revision set or moved, by its successor or by a planned retirement |

## 11. Text for `CHANGELOG.md`
> ### 08.3 Domain engine, independent part (work-ahead)
> - Added: use cases for grade codes, customer standards, sampling plans, defect codes, defect reports, NCR, CAPA and deviation permits; pure
>   rules for the grade comparison (DEC-019 Q1), the permit match, what is left of a permit and lot eligibility; the hold state read for
>   PHASE_07; 49 event types; refusal reasons (golden).
> - Closed until decided: three of the six rule gates (section 8); DEC-019 Q6, N8-3 and N8-6 are decided. Who may use them: 08.4 matrix.
> - Not included: inspections, submissions, dispositions, release records, product holds, returns, API, UI.

## 12. For the later steps and other phases
- **08.4 API**: map `If-Match` to `expected_version`. The service stores its own idempotency record under a derived key, so the API layer can keep the
  same HTTP key. Reads (`services/reads.py`) use `limit` / `offset`; the contract uses a cursor.
- **Permissions**: §19. `permits.CAPACITY_ROLES` maps QA to `quality_manager` and COMMERCIAL to `commercial_manager` (DEC-019 Q6). `quality.capa.complete`, `quality.defect_report.create` / `.read` work with the grant mode OWN.
- **Expiry job**: `permits.expire_due` needs a job definition (seed). Validity never depends on it.
- **PHASE_06**: `pure.eligible(lot, line)` answers exactly as `warehouse.pure.lot_refusal` (tested over all combinations). Not wired.
  `holds.quality_hold_state` uses the public read `warehouse.reads.lot_quality_status`; an active hold wins over a status that says released.
- **PHASE_07**: `quality_hold_state(work_batch_id=...)` answers UNKNOWN, which blocks, until product holds exist. The caller needs
  `qa.material_hold.read` for the lot part: `line_supervisor` and `operator_terminal` do not hold it.
- **Wrong dispatch or receipt** (employer card, 2026-12-23 04:33 UTC): DISCOVERY §4.2c, all findings closed with PHASE_09 and PHASE_07. The return step must build: the notice (blocks
  withdrawal, correction and reversal), the request at the count, rework and scrap with RECEIPT_REVERSED and the receipt id, the original disposition on the new release of
  the good part, and origin GRADE_ERROR (release ON_HOLD). Open: the source_kind of a GRADE_ERROR, and its pieces that were not received yet.
- **Lock order**, agreed by PHASE_08 and PHASE_09 (2026-12-23): work batch, QC release record, deviation permit, stock balance. Permit booking: §6.

---

# PHASE_08 / 08.4 (independent part) — integration notes

The API: `backend/platform_core/api/phase08/`, 47 paths with 62 operations. Who may use them: §19. Evidence: `reports/phase-08/step-4/REPORT.md`.

## 13. One factory standard per material
**DECIDED (employer card, 2026-12-23 04:32 UTC):** one factory standard per material, the same for all customers. Product standard: customer compulsory (DEC-019 Q3).
Material standard: customer NULL, one per material. For `control/decisions`: answer to the sub-question of DEC-019 Q3.

## 14. How the contract tests see the routes
`test_api_contract.py::test_route_parity_with_openapi` compares every routed url with the implemented paths of `openapi-draft.yaml`, and
`validate_response` looks an operation up there. `openapi-draft.yaml` and `CONTRACT_VERSION` were not edited, so the smallest change was:
- `tests/openapi_contract.py`: the table `WORK_AHEAD` has one line per phase that is served ahead (07 and 08, one mechanism since the merge of 4407f21): its planned file, the marker of a
  routed path (`x-aleekhan-served: work-ahead` in phase-07.yaml, `x-aleekhan-status: implemented-work-ahead` in phase-08.yaml) and the addresses it may serve. `$ref` is resolved in the file of the operation.
- `tests/test_api_contract.py`: for every line: at least one path is served, none is in the main file or in the file of another phase, every address has an allowed beginning, and a path
  without the marker fails when it is routed. The routes equal the implemented paths of the main file plus the marked ones.

**When a phase is merged into `openapi-draft.yaml`:** move its path items and components, remove the markers, raise the contract version, delete its line in `WORK_AHEAD`, and let its contract
test read `oc.spec()`. After the last one `WORK_AHEAD`, `ahead_spec`, `work_ahead_paths` and `_document_of` go.

## 15. Independent operations that are not routed
(`listDeviationUses` is routed since 08.4b, §41; the other three stay.)

| Operation | Reason |
|---|---|
| `getEffectiveQualitySpec` | which revision a running order uses is DEC-019 Q5 (open); no service |
| `listDeviationUses` | the use ledger needs the release record (PHASE_07) and the shipment line (PHASE_09) |
| `getQualitySummary`, `listQualityActivity` | no read service in 08.3; most figures need PHASE_07 |

## 16. Text for `docs/api/API_RUNTIME.md` (section PHASE_08; §46 adds the rest)
> `/quality/…`: grade codes, standards, sampling plans, defect codes, defect reports, NCR, CAPA, deviation permits. Reads: cursor pages, `ETag` on a
> single record. Writes: `Idempotency-Key`; an existing record also `If-Match`. Closed rules answer 409 `RULE_NOT_APPROVED` with the reason in
> `errors[0].code`; `decision_id` is filled only for DEC-019, the N8 proposals are named in `detail`.
> `work_batch_id`, `qc_submission_id`, `inspection_id` and `product_hold_id` are refused with 409 `UPSTREAM_PHASE_NOT_AVAILABLE` while they carry a value.

## 17. Text for `CHANGELOG.md`
> ### 08.4 API, independent part (work-ahead)
> - Added: `backend/platform_core/api/phase08/` (47 paths, 62 operations), tests `test_api_phase08_contract.py`, `test_api_phase08_flows.py`.
> - Changed: a material standard is one per material and has no customer (employer, 2026-12-23); `quality/services/reads.py` `visible()`; the
>   contract tests read the planned PHASE_08 file for its routed paths; `approveSamplePlanRevision` takes a note only.
> - Fixed (review of 08.3): a decided grade and a grade in use are not retired; a permit fits the product type and the period of its standard;
>   a permit for a lower grade is approved by quality and commercial, two people, with consent (DEC-019 Q6, employer 2026-12-23);
>   broken text and times outside 2000 – 2199 answer 400; `retireQualitySpecRevision` takes a later `effective_to`, so a customer changes the level of
>   his standards without a gap.
> - Not included: every operation that needs inspections, submissions, dispositions, release records, product holds or returns; UI.

Two new refusal reasons (`GRADE_IS_DECIDED`, `GRADE_IN_USE`, §9), no new top-level code and no new event type.

## 18. For the later steps
- **Permit figures**: `reserved_quantity` and `dispatched_quantity` are 0 in `api/phase08/serializers.py` because no release record exists; replace
  them when it does. `missing_capacities` follows DEC-019 Q6 for a lower grade and the proposal N8-8 for other kinds.
- **PHASE_07 fields** (`later=` in `case_views.py`): stay refused. The engine keeps no batch, submission, inspection or product hold on a report or a case; a decision or a hold names its case instead.
- **Material standards** cannot be approved before the material grade list (DEC-019 Q2) is decided: a standard needs criteria on approved grades.
- There is no read of the approved standard of a material yet (`approved_standard` asks for a customer); the incoming inspection needs one.
- **Other phases (proposal, not changed here):** the shared idempotency hash of the request body cannot encode a lone surrogate, so such a text ends as
  500 in the APIs of other phases. PHASE_08 refuses it first (`api/phase08/common.py`); one check in the shared body handling would serve all.

---

# PHASE_08 — permission matrix (N8-1)

## 19. Text for `docs/security/PERMISSION_MATRIX_DRAFT.md` (new section, after the one of PHASE_07)
> **Matrix v8.0, DEC-143 (N8-1): employer card, 2026-12-23 06:06 UTC.** Migration `0803_phase08_matrix_v80`: 28 permissions `quality.*` of the 62 routed operations,
> two new BUSINESS roles `qc_inspector` «بازرس محصول» and `quality_manager` «مدیر کیفیت», no user assigned. Moved on to the version: `owner_admin`,
> `commercial_manager` (6.0), `qa_inspector`, `operator_terminal` (7.0). No general document right (REV-1280): the consent file of a permit and the files of a case
> are read through their record (`quality.deviation.read`, `quality.ncr.read`; linked, CLEAN, S2 at most, downloads audited). Grants of earlier versions do not change. The table and the 11 cells where the narrower
> right was taken: `PHASE_08_DISCOVERY.md` §10. The owner reads and decides nothing (DEC-003); the exception list of the owner is unchanged.

For the other registers:
- `control/decisions`: N8-1 = DEC-143. N8-3 = DEC-145 APPROVED (card, 2026-12-23 06:31 UTC): every product is inspected until a sampling table of the factory is registered and approved. N8-6 = DEC-147 APPROVED (card, 2026-12-23 10:32 UTC): a case closes only when at least one corrective action was done and the quality manager, who did not carry it out, verifies its effect with evidence. Open: number format, waiting period, who verifies when he worked on the case himself (refused for everybody who did, REV-1281), whether people outside quality may own actions (REV-1282: today refused at the assignment, because they cannot complete them). Open rest of N8-1: who decides when the quality manager himself worked on
  the case, and the cells of §10.
- `docs/ops/ROLLBACK.md`: "`0803_phase08_matrix_v80` refuses its reverse (`PHASE08_MATRIX_ROLLBACK_REFUSED`) while `qc_inspector` or `quality_manager` has an assignment, also an ended one.
  Reversing it takes the quality rights away from all roles and puts the four re-used roles back on their previous version."
- `CHANGELOG.md`: "Added: permission matrix of the routed quality operations (N8-1); tests `test_phase08_matrix.py`; a PHASE_08 matrix block in `ops/db/roles_check.sh`."
- PHASE_06 (its request, 2026-12-23): `qa.material_grade.set` moved from `qa_inspector` to `quality_manager`; `qa.material_hold.release` goes to
  `quality_manager` and to nobody else (REV-1286, closed with the merge of 0060; before it was withheld). He also got `warehouse.stock.read` and `qa.material_hold.read`: he decides on both.
  Text of `openapi-draft.yaml` ("matrix v6.0" of `setLotGrade` and `releaseQualityHold`) and of `PERMISSION_MATRIX_DRAFT.md` section 14 to be updated by the orchestrator:
  replace every "WITHHELD / granted to nobody" for `qa.material_hold.release` by "granted to `quality_manager` alone (matrix 8.0, DEC-143); whoever applied the hold may not release it".
  The same text stands in `frontend/src/api/phase06.ts` (`WITHHELD6`), `MaterialQaPage.tsx`, `phase06.gating.test.ts` and `PHASE_06_SECURITY_CHECKLIST.md` line 31. The UI test compares it with
  `openapi-draft.yaml`, so the four change together; the three frontend files are corrected (REV-1314), together with the test text and the QA-01 step of `e2e/phase06.spec.ts`. **Left for the integration: `openapi-draft.yaml`, the PHASE_06 checklist and `docs/api/API_RUNTIME.md` line 673 ("`qa.material_hold.release` (DEC-143: the PHASE_08 `quality_manager` role) stay withheld").** Until then the
  contract text and the UI differ in this point. The page has no release action yet; the quality manager sees the disabled button with that reason.
- PHASE_07: matrix 8.0 gives `production.batch.read` to `quality_manager` as well (its disposition port asks for it); `PERMISSION_MATRIX_DRAFT.md`, row `production.batch.read`: add him. Not given to `qc_inspector` (DISCOVERY §10).
- PHASE_06 UI: the refusal text of the grade form names the quality manager; the end-to-end spec QA-01 sets the grade as `quality_manager` (edited, not run here).
- Every matrix migration above this one must restore its versions in the same way; the migration tests of PHASE_03 – 07 read `phase08_names` (V80, V81, `PERMISSIONS`, `MOVED_ON`).

---

# PHASE_08 / 08.2b (product part) — integration notes

## 20. What exists, and where the built form differs from the design
17 tables (0804), 36 `phase08_*` functions with their triggers (0805), a rollback guard (0806); models `quality/product_models.py`; factories
`devtools/phase08_product_factories.py`. **No engine, no operation, no event, no connected port**: `quality_hold_state` still answers UNKNOWN for a batch. Seeds nothing.

- Incoming (lot) inspection has its own tables since 08.3c (migration 0807, §34).
- A return names its original records through its notice; there is one list, not two. Every return needs a notice.
- An inspection copies the required grade of the order, the order version, the standard in force and the sampling table when it is created. The database compares them with the source.
- The required grade that a permit is compared with is the one that the order asks for at the release, not the copied one.
- A sampling table is used only when the standard of the customer names it. Without one all open pieces are inspected (DEC-145, `ck_quality_inspection_quantity`).
- A correction replaces the whole withdrawn or closed quantity and needs a file. It may come later than a withdrawal (REV-1299). It never gives a higher grade (INTERIM).
- `closed_for_receipt_quantity` (wrong grade found while a part is not received): only on a held record of which at least one piece was received; received or gone + returned after a wrong receipt + closed ≤ quantity.
  It does not give room back to a permit. That is the cautious reading; nobody decided it.
- A record that comes from a customer return has no receipt that the database can see, because PHASE_09 has no table. It is never withdrawn or corrected (INTERIM, REV-1290).
- **One sum per record** (`phase08_record_balance`, P08-INV-29): blocked goods, returned parts, permit use, wrong receipts and closed quantity. Shipping without a permit is not in our tables; the stock ledger of PHASE_09 has to stop it.
- Who worked on an inspection (created, edited the draft, submitted, measured, recorded a defect or file, proposed a grade) does not decide it, reverse it, withdraw or correct its records, decide on its blocked goods or lift the hold of the goods (the last one INTERIM).
  Whether the person who released a record may also withdraw it is not specified; it is not refused.
- An invalid calibration is recorded truthfully and refuses nothing (N8-7 open; what N7-13b answers of it: §38).
- A final grade needs a value for every characteristic and none outside its limits (INTERIM, P08-INV-30). `NOT_JUDGED` is accepted only where the standard has no limit.
- **INTERIM = a cautious choice of this step, not an employer decision.** The list for the employer is in §25.

## 21. Text for `docs/db/ERD.md` (after §3)
> ```
> quality_inspection (PRODUCT -> production_qc_submission | RETURN -> quality_return_reinspection; DRAFT -> SUBMITTED -> DECIDED | CANCELLED; one open per subject;
>     -> quality_spec_revision, -> quality_sample_plan_revision NULL)
>     1-N quality_measurement      1-N quality_inspection_defect      1-N quality_grade_result (PROPOSED | FINAL)
>     1-1 quality_disposition (number per submission) 1-N quality_disposition_line (RELEASED | REWORK | SCRAP | HOLD; from UNDECIDED | HELD)
>         1-1 quality_disposition_reversal (whole, once)
> quality_release_record (one grade, one whole quantity, never changes; ACTIVE <-> ON_HOLD -> WITHDRAWN; -> work batch, submission, disposition, inspection,
>     deviation permit NULL, replaced record NULL; customer_return_id without FK)
>     1-N quality_product_hold (one ACTIVE)      1-N quality_blocked_goods_disposition (OPEN -> ISSUED | ENDED)
>     1-N quality_deviation_permit_use (USE per shipment line | GIVE_BACK per return; append-only; shipment_line_id without FK)
> quality_return_notice 1-N quality_return_notice_record -> quality_release_record
> quality_return_reinspection (REQUESTED <-> IN_INSPECTION -> DECIDED; one per return) 1-1 quality_return_disposition 1-N quality_return_disposition_part
> quality_product_evidence (append-only; CLEAN document revision of one inspection, defect row, reversal, release record or product hold)
> ```

## 22. Text for `CHANGELOG.md`
> ### 08.2b Database, product part (work-ahead)
> - Added: migrations `0804_phase08_product_quality` (17 tables), `0805_phase08_product_quality_guards` (36 functions, triggers), `0806_phase08_product_quality_rollback_guard`;
>   tests `test_phase08_product_schema.py`, `test_phase08_product_rework.py` (with a conservation test over random sequences), `test_phase08_product_races.py`; the product tables in `ops/db/grants.sql` and `ops/db/roles_check.sh`.
> - Changed: migration head in `engine/events.py` and the event catalogue golden file; table list of `test_schema.py`.
> - Not included: engine, operations, events, ports, incoming inspection.

## 23. Text for the ops documents
- `docs/ops/ROLLBACK.md`: "`0806_phase08_product_quality_rollback_guard` refuses its reverse (`PHASE08_PRODUCT_ROLLBACK_REFUSED`) while a product quality table holds a row. Without rows the reverse is clean. A reverse to below 0803
  that the matrix refuses (`PHASE08_MATRIX_ROLLBACK_REFUSED`) has by then removed the empty tables of 0804 - 0806: run `migrate` forward again."
- `docs/ops/DB_ROLES.md`: "Product quality tables: no DELETE on any; measurements, defect rows, grade results, dispositions with their lines and reversals, permit use, notice records, return
  dispositions with their parts and files are append-only (no UPDATE)."

## 24. For PHASE_07 and PHASE_09
- **Foreign keys of PHASE_09**: to `quality_release_record.id` (UUID). Our `customer_return_id`, `return_id`, `receipt_id`, `shipment_line_id` are plain ids until their tables exist;
  the migration that creates those tables, or one of ours after it, adds the keys.
- **Lock order**: work order, work batch, QC release record, deviation permit, stock balance; several rows of one kind in ascending id. `phase08_lock_batches` takes all orders, then all batches.
- **Receipt (REV-1300).** The tables of PHASE_07 alone accept a receipt under a held or withdrawn record and of a closed part. `quality.services.releases.release_facts(id)` locks the record and returns state,
  closed and **receivable** quantity; `quality.services.releases.qc_release(id)` is the answer for the port. For that `production.ports.QcRelease` got `state` (default ACTIVE) and `receivable_qty` (default: not told), and
  `apply_fg_receipt` refuses with `STATE_NOT_ALLOWED` / `RECEIPT_EXCEEDS_RELEASED`. **PHASE_07 confirmed it (2026-12-24)** with three conditions, each tested:
  a booked receipt repeats its result when the release is held or reported as withdrawn; state and receivable quantity are read under the lock of the record, after work order and batches; the quantity is what is open now,
  earlier receipts counted once. The port is not connected yet; the joint test does it for itself.
- **For PHASE_09 to do**: take a receipt back only while its goods are still in the store; ship without a permit, block and return only what the stock ledger holds; name the records of a notice in ascending id;
  **book a permit use for every shipped piece of a record that names a permit**, also when the order asks for a lower grade by now (REV-1313: then it is accepted without a valid permit). Without the entry the pieces can never come back.
- **Sent to PHASE_09 (2026-12-24, by the orchestrator, REV-1312)**: "received + closed ≤ quantity" is not enough, returned, blocked and wrongly received pieces count too: use `release_facts(...).receivable_quantity`; and
  0804 / 0805 changed in place, so databases that merged 6190f9e must be created again. 0805 changed once more with REV-1310 - 1313: the same holds for databases that merged 376003f. 0806 is still the last migration.
  PHASE_09 has tables 0900 - 0902 on its own branch; both duties above are in its Discovery (`returnFgReceipt`, INV-09-03 / -04).
- **A receipt of goods that wait in a counted return** (REV-1313): `returnFgReceipt` should be refused, the goods are in quarantine and not in stock. If it happens all the same, our decision stays possible.
- **QC decision and Production (REV-1310, P08-INV-31)**: the engine calls `apply_quality_disposition` / `reverse_quality_disposition` in the same transaction with the ids of our rows; at commit the database refuses
  a decision that is not booked with the same pieces, and a reversal that Production did not take back under the same id.
- **Never alone (REV-1320), for PHASE_07 to confirm**: only the engine of Quality calls `apply_quality_disposition` and `reverse_quality_disposition`, always with its own row in the same transaction. Both check a right, not the caller,
  so another caller could do it. A reversal by Production alone leaves our decision and its release records valid while the pieces are undecided again: a permit use is still accepted under them, and with a second lone booking the pieces count
  twice. 0805 refuses a new decision of ours whose booking Production has already reversed; it cannot refuse a reversal that touches no table of ours. Repair: our own reversal with the same id. Question to PHASE_07: a rule on its side that
  refuses a booking or a reversal without our row, or is this sentence enough? 0805 changed in place once more: databases that merged an earlier state must be created again. 0806 is still the last migration.
- **0805 changed in place again (rework 1330: quantity and defect code of blocked goods)**: databases that applied an earlier state must be created again.
- **0804 and 0805 changed in place once more (second engine review, REV-1341: a decision on blocked goods can be ended)**: three columns and the state ENDED in `quality_blocked_goods_disposition`. Databases that applied an earlier 0804 or 0805 must be created again.
- A raw UPDATE of a release record locks the record before the trigger can lock its batch. Two such statements may deadlock; they never give a wrong sum. The engine locks the batch first.
- The reversal of a disposition has its own UUID; it is the id that the PHASE_07 reversal stores.

## 25. For the later steps
- Engine: write a disposition, its lines and its records in one transaction; the same for a reversal with its withdrawals and a return decision with its parts. The database refuses anything later.
- **Never call Production alone** (REV-1320, §24): a job, an import or a repair script goes through the services of Quality.
- **No table checks the quantity of rework and scrap for returned and blocked goods (REV-1321)**: `decideReturnDisposition` and `blocked.goods_issued` hand a number to Production, and nothing compares it with the decided part. The engine passes exactly
  the decided part (`test_rev1321_production_gets_exactly_the_decided_parts`, the check of the opened batches in the conservation test). Whoever changes these two calls keeps those tests.
- **Long conservation run (REV-1345), a rule for every phase that touches it.** `test_phase08_product_engine_conservation.py` runs 6 seeds in the suite and then does **not** demand that the rare steps occur. Whoever changes `quality/services/`,
  0804, 0805 or the QC, receipt and rework postings of Production runs it with **80 seeds, never fewer than 40**, before the review, and puts the log into the report:
  `PHASE08_CONSERVATION_SEEDS=80 python -m pytest -q -s platform_core/tests/test_phase08_product_engine_conservation.py`. From 40 seeds on it fails when one of these steps did not occur: split, withdraw, correct, issue, end, every kind of return, returned goods handed in.
  A report without this log says "long run NOT RUN".
  Text for the Gate list of PHASE_08 (and of PHASE_07 and PHASE_09 when they are merged): "[ ] Conservation run with at least 40 seeds on the Gate commit: passed, log attached. The short run of the test suite does not count."
- Engine: a record withdrawn without its correction leaves its pieces without a release until the correction comes; show such records.
- Done in 08.3b: `reserved_quantity` and `dispatched_quantity` of a permit (§18), and the given-back quantity in `quality.pure.remaining_quantity`.
- Open for the employer or PHASE_09: does a closed quantity give room back to a permit; may the releaser withdraw his own release.
- N8-2 = DEC-149, APPROVED (option a): fixed defect list approved by the quality manager, one severity per defect, a critical defect always holds the work. Applied since step 08.3b (§26).
- **INTERIM rules to confirm** (applied now, none is an employer decision):
  1. a count above the notice is refused until the difference is settled;
  2. a correction never gives a higher grade; that needs a new inspection;
  3. who inspected the goods does not lift their hold;
  4. no final grade without a value for every characteristic of the customer's standard, nor with a value outside its limits; the number of values per characteristic and the effect of a found defect are open;
  5. a record of goods that a customer sent back is never withdrawn; one receipt is corrected by one return.

---

# PHASE_08 / 08.3b (engine of the product part) — integration notes

## 26. What exists
Services in `backend/platform_core/quality/services/`, no HTTP route: `inspections.py`, `dispositions.py`, `records.py`, `holds.py`, `returns.py`, `blocked.py`, `permit_use.py`, reads in `product_reads.py`.
`quality/production_port.py` is connected to `production.ports` by `PlatformCoreConfig.ready()`. No migration. No permission is seeded or granted: outside tests every command and read answers `ACCESS_DENIED`.

| Decision | What it opens here |
|---|---|
| N8-5 **decided**, option (a), employer card 2026-12-24 04:36 UTC, DEC-150 | product inspection, QC decision and its reversal, release record, lifting a hold, returns, blocked goods |
| N8-2 = DEC-149, **APPROVED (a)** (employer message, 2026-12-24 08:23 UTC: what went ahead provisionally is approved) | `approveDefectCode`; one severity per defect code; a critical defect holds the work. No defect code is shipped |
| N8-4 = **DEC-151 APPROVED (a)**, employer card 2026-12-24 08:13 UTC: every material needs a recorded inspection before its release, groups may be exempted later | the inspection of a material lot and the release guard in PHASE_06: step 08.3c, §34 |
| N8-7, DEC-019 Q4 and Q5 | nothing: a calibration state is recorded and refuses nothing, no accreditation, **the system chooses no standard** (the inspector names the revision) |

What "a critical defect holds the work" does (DEC-149, `pure.critical_refusal`, `goods.critical_batch`): no piece is released on that inspection, and an inspection with such a finding is not cancelled, of a product or of a return.
The work batch answers ON_HOLD until **another person has decided** (REV-1330): no piece of that submission is open any more; or a later inspection without a critical finding is decided and no piece of the submission is held; or the entry
was wrong, was replaced, and the inspection itself is decided. Submitting an inspection ends nothing, nor does replacing the entry. A decision that is reversed counts no more. **After a reversal in the submission only an inspection that was submitted later ends the hold** (REV-1340): the pieces that came back were covered by no inspection before it.
The reversal also raises the version of an open inspection of the submission, so nobody decides on the old picture. Held pieces are not told apart, so every held piece of the
submission keeps the hold. Whoever inspected with such a finding decides on no other inspection of the same pieces and takes no decision on them back (REV-1343).
- A critical defect makes a case (NCR) compulsory: DEC-153, built in step 08.3d, §38.
- **INTERIM, a question for the employer (second engine review)**: a return with a critical finding can only go to rework or scrap, the whole count, the good pieces too: a return is decided once, and its inspection releases nothing. The strict rule stays until he answers.
  The question: may the good pieces of such a return be released after a new inspection, without rework, as in production (DEC-150)?
- Recording a critical finding takes no lock on the batch: a start at the same moment counts as earlier.

**What a hold stops (DEC-150, rework 1320):** held pieces stop only themselves, an active product hold stops its own release record, a critical defect stops the whole work batch. The former INTERIM rule 6 (any of the three stops the batch) is gone.

**One more INTERIM rule (cautious, no employer decision)**, added to the five of §25:
  6. a record of which a part was replaced, and under which nothing is received any more, is neither withdrawn nor corrected alone (0805 closes a part only behind a receipt). The rest is received first, or the decision is reversed.

**Who decides (REV-1337, follows the rule of Production for the first decision, no employer decision):** whoever handed the pieces in to Quality decides nothing about them later: withdrawal, correction, lifting a hold, blocked goods, return.

**What a decision has seen (REV-1331).** `If-Match` is the version of the row that carries everything the decider looks at:
| Command | Version | Result |
|---|---|---|
| `decideReturnDisposition` | return **and** its inspection (`inspection_version`) | fixed |
| `decideBlockedGoods` | the hold; every decision raises it | fixed |
| `approveNcrAction`, `verifyNcr`, `closeNcr` | the case; every write of an action, a check and a linked report raises it | fixed |
| `decideQcDisposition`, `reverseQcDisposition` | the inspection; every write of its content raises it, and a reversal in the same submission (REV-1340) | fixed |
| `withdrawReleaseRecord`, `correctReleaseRecord` | the record; holds and the closed part raise it | was right |
| `releaseProductHold` | the hold | was right |
| `endBlockedGoodsDisposition` | the decision; every posting raises it | new |
| approve, reject, revoke a permit | the permit; each approval raises it, the consent is a fixed document revision, standard and window are read live | was right |
| approve, reject, retire standards and sampling tables; grades, defect codes, reports, actions | their own version; edits of rows raise it | was right |
| `applyProductHold` | none on purpose: stopping is always possible | - |
| calls of PHASE_09 (§31) | idempotent on their own ids, they decide nothing | - |

## 27. Text for `docs/engine/ERROR_CODES.md` (add to the rows of §9)
> | Top-level code | Reasons |
> |---|---|
> | `VALIDATION_FAILED` | `QUANTITY_SUM_MISMATCH`, `HELD_UNITS_ALREADY_HELD`, `RELEASE_NOT_OF_RETURN`, `SCRAP_NOT_CONFIRMED` |
> | `STATE_TRANSITION_NOT_ALLOWED` | `INSPECTION_NOT_DRAFT`, `INSPECTION_NOT_SUBMITTED`, `INSPECTION_ALREADY_OPEN`, `INSPECTED_QUANTITY_INVALID`, `SUBMISSION_NOTHING_OPEN`, `MEASUREMENTS_INCOMPLETE`, `MEASUREMENT_OUTSIDE_LIMITS`, `CRITICAL_DEFECT_HOLDS_WORK`, `QUALITY_GATE_NOT_FINAL`, `DISPOSITION_EXCEEDS_UNDECIDED`, `DISPOSITION_EXCEEDS_HELD`, `DISPOSITION_ALREADY_REVERSED`, `DISPOSITION_IN_USE`, `RELEASE_RECORD_WITHDRAWN`, `RELEASE_RECORD_IN_USE`, `CORRECTION_GRADE_HIGHER`, `PRODUCT_ON_HOLD`, `RELEASE_NOT_ON_HOLD`, `BLOCKED_GOODS_STILL_OPEN`, `BLOCKED_GOODS_QUANTITY_EXCEEDED`, `RETURN_ALREADY_DECIDED`, `RETURN_REQUEST_CONTENT_DIFFERS`, `RETURN_QUANTITY_EXCEEDED` |
> | `SELF_APPROVAL_FORBIDDEN` | `HOLD_RELEASED_BY_APPLIER` |
> | `RULE_NOT_APPROVED` | `QC_HANDOVER_NOT_DECIDED` (only while the gate of N8-5 is closed) |
>
> A refusal of Production inside a quality command keeps its own reason, except those with the same meaning here: `DECIDER_IS_SUBMITTER` becomes `APPROVER_IS_MAKER`; goods that moved on become `DISPOSITION_IN_USE`.

## 28. Text for `docs/integration/EVENT_CATALOGUE.md` (add to the table of §10)
> Ids and states only; no quantity, grade, measured value or text.
>
> | Event | Payload | Meaning |
> |---|---|---|
> | `quality.blocked_goods_disposition.decided` | id, release_record_id, state | blocked goods go to rework or scrap |
> | `quality.blocked_goods_disposition.issued` | id, release_record_id, state | blocked goods posted out and handed to production |
> | `quality.blocked_goods_disposition.ended` | id, release_record_id, state | the part that cannot be posted out ended by another person, nothing is booked |
> | `quality.deviation_permit.use_booked` | id, serial_id, state | shipped pieces booked on the permit (PHASE_09 calls) |
> | `quality.disposition.recorded` | id, inspection_id, qc_submission_id | QC decision recorded and booked by production (QualityDispositionRecorded) |
> | `quality.disposition.reversed` | id, inspection_id, qc_submission_id | QC decision taken back whole, with its release records |
> | `quality.inspection.cancelled` | id, serial_id, status | inspection cancelled |
> | `quality.inspection.decided` | id, serial_id, status | inspection decided by another person |
> | `quality.inspection.defect_found` | id, serial_id, status | defect recorded |
> | `quality.inspection.evidence_attached` | id, serial_id, status | file attached |
> | `quality.inspection.grades_proposed` | id, serial_id, status | actual grades proposed |
> | `quality.inspection.measured` | id, serial_id, status | value recorded |
> | `quality.inspection.started` | id, serial_id, status | inspection of a submission or of a return started |
> | `quality.inspection.submitted` | id, serial_id, status | inspection submitted, content frozen |
> | `quality.product_hold.applied` | id, release_record_id, status | product hold applied |
> | `quality.product_hold.ended_with_record` | id, release_record_id, status | product hold ended with its release record |
> | `quality.product_hold.released` | id, release_record_id, status | product hold lifted by another person |
> | `quality.release_record.created` | id, serial_id, state | release record created |
> | `quality.release_record.held` | id, serial_id, state | release record held |
> | `quality.release_record.hold_released` | id, serial_id, state | hold of the release record lifted |
> | `quality.release_record.part_closed` | id, serial_id, state | part that is not received closed for receipt, because its grade was wrong |
> | `quality.release_record.withdrawn` | id, serial_id, state | release record withdrawn |
> | `quality.return_notice.announced` | id, serial_id | goods came back: their release records stay as they are |
> | `quality.return_notice.ended` | id, serial_id | nothing was counted, the notice ended |
> | `quality.return_reinspection.decided` | id, serial_id, state | return decided by the quality manager |
> | `quality.return_reinspection.inspection_cancelled` | id, serial_id, state | inspection of a return cancelled, the request waits again |
> | `quality.return_reinspection.requested` | id, serial_id, state | counted goods of a return wait for their inspection |
> | `quality.return_reinspection.started` | id, serial_id, state | inspection of a return started |

## 29. Text for `CHANGELOG.md` and the decision register
- CHANGELOG: "08.3b engine of the product part (work-ahead, no route): inspection, QC decision booked by Production in the same transaction, release records, product holds, returns, blocked goods and permit use as services; Quality connected to `production.ports`."
- Decisions: N8-5 = **DEC-150 APPROVED** (employer card, 2026-12-24 04:36 UTC, option (a)): production submits a counted quantity; QC divides it into good, rework, held and scrap; every reworked piece is inspected again. DEC-149 = N8-2, **APPROVED (a)** (employer message, 2026-12-24 08:23 UTC: what went ahead provisionally is approved). N8-4 = **DEC-151 APPROVED (a)** (employer card, 2026-12-24 08:13 UTC).
- `RISKS.md`: "Until PHASE_09 is connected, rework and scrap of goods that a customer sent back answer `INTERFACE_NOT_CONNECTED`."

## 30. Proposal of the later grants (**built as matrix 8.1 in 0808, APPROVED: §42**)
Follows DEC-143 (inspectors inspect, the quality manager decides) and DEC-003 (the owner reads).

| Permission | Proposed holder |
|---|---|
| `quality.inspection.read` | `qc_inspector`, `qa_inspector`, `quality_manager`, `owner_admin` |
| `quality.inspection.record` | `qc_inspector` (products), `qa_inspector` (materials) |
| `quality.actual_grade.propose` | `qc_inspector` |
| `quality.product_hold.apply` | `qc_inspector`, `quality_manager` (stopping is always possible) |
| `quality.product_hold.read`, `quality.release_status.read` | `qc_inspector`, `quality_manager`, `commercial_manager`, `owner_admin` |
| `quality.product_hold.release`, `quality.qc_disposition.decide`, `quality.qc_disposition.reverse`, `quality.release_record.withdraw`, `quality.release_record.correct` (all with MFA) | `quality_manager` alone |
| `quality.incoming_inspection.decide` (MFA) | `quality_manager` alone (§36) |
| `quality.blocked_goods.hand_over` (new, no MFA proposed) | `warehouse_officer`, `warehouse_manager`; `quality_manager` for the returns he decides (§32) |
| `quality.summary.read` | with its operation |

- The engine needs no `production.batch.read` for an inspector. Whether `qc_inspector` sees the work batch is open.
- **Who hands blocked goods over (agreed with PHASE_07, 2026-12-24)**: the officer who posts them out, with `quality.blocked_goods.hand_over`. Production checks the recorded decision (`ports.goods_decision`) instead of a right to decide.
  The caller of `blocked.goods_issued` needs `quality.blocked_goods.hand_over` and `production.batch.read`, and no right to decide.
- With one quality manager, an inspection that he worked on himself cannot be decided (open part of N8-1).

## 31. What PHASE_09 calls (inside its own transaction, no permission of our own)
| Call | Rule |
|---|---|
| `returns.announce(caller, return_id, release_record_ids, received_quantity, receipt_id=None)` | before a wrong receipt is taken back. Same id and content: same answer |
| `returns.request_reinspection(caller, return_id, origin, counted_quantity, reason, received_at, shipment_line_id=None, shipped_quantities=None)` | after the count; a wrong receipt is taken back by then; a wrongly graded record is held by then |
| `returns.counted_zero(caller, return_id)` | nothing was there: the records are free again |
| `blocked.goods_issued(caller, blocked_goods_disposition_id, issued_quantity)` | `issued_quantity` is the **total** posted out so far; Production gets exactly the difference |
| `permit_use.book_use(caller, lines)` | once per shipment, all lines, before the stock balance is locked |

**`shipped_quantities` (new, asked for by PHASE_09):** a list of (release record id, pieces that left **on this shipment line** under it), fixed with the request and never changed.
- **The number is GROSS (decided by the coordinator, REV-1360): everything that left on the line under that record. PHASE_09 subtracts nothing.** Quality subtracts, because it holds every earlier request of a line and does it under a lock.
- Compulsory for REFUSED, AFTER_ACCEPTANCE and DISPATCH_ENTRY_ERROR, refused for RECEIPT_ENTRY_ERROR and GRADE_ERROR, where nothing was shipped. **A call without it is refused (`REQUIRED`), so PHASE_09 must send it from the merge on.**
- Only records of the notice (`RELEASE_NOT_OF_RETURN`), each once, whole pieces, at most the quantity of the record. A record that is not listed shipped nothing. The counted quantity is at most the sum (`RETURN_QUANTITY_EXCEEDED`), otherwise the return could never be decided (INTERIM).
- It is part of the content: the same return id with another list answers `RETURN_REQUEST_CONTENT_DIFFERS`.
- `decideReturnDisposition` gives no record more pieces back than its number, all its parts together (`RETURN_QUANTITY_EXCEEDED`, before anything is written; database `ck_quality_return_disposition_part_shipped`).
- **All returns of one shipment line together** (all three origins that name a line, engine and 0805):
  - the counted quantities never exceed the gross sum (`RETURN_QUANTITY_EXCEEDED` at `counted_quantity`; database `ck_quality_return_reinspection_line_sum`);
  - per release record the decided parts never exceed its gross number (`RETURN_QUANTITY_EXCEEDED`; `ck_quality_return_disposition_part_shipped`);
  - a request that gives another gross number for a record already named on that line is refused (`RETURN_REQUEST_CONTENT_DIFFERS` at `shipped_quantities`; `ck_quality_return_reinspection_line_gross`).
- A list may leave out a record of the line that its notice does not name; what the other lists say about it still counts. So the sum is also taken for the records of every single list, and a decision cannot give away pieces that another open return needs (`RETURN_QUANTITY_EXCEEDED` at `parts`; `ck_quality_return_disposition_line_sum`).
  Limit: with three or more lists that overlap only partly, a request can pass and one of its decisions be refused later. The decided pieces are never too many.
- **PHASE_09 must keep the number of a line as it was first booked, also after a correction of the dispatch** (confirmed by PHASE_09 through the coordinator, 2026-12-25). A corrected (smaller) number is refused; pieces that never left come back as `DISPATCH_ENTRY_ERROR` and use up the gross number like any return. A count of zero writes no request and uses up nothing.
- Lock: after the batches and the notice, before the release records and permits, an advisory lock per shipment line (`phase08_lock_shipment_line`). PHASE_09 takes no lock with that key.
- The older limit per release record over all returns stays beside it.
- 0804 (column `quality_return_reinspection.shipped_quantities`) and 0805 (guards) are changed in place: databases that applied an earlier state must be created again.

Not connected yet, so refused and nothing written: rework and scrap of `CUSTOMER_RETURN` (`INTERFACE_NOT_CONNECTED`, the finished-goods port). A wrong receipt goes to Production with source RECEIPT_REVERSED, the decision as its id and the receipt.
A wrong grade goes with source STORE_BLOCKED and the decision as its id; the receipt of the source batch stays (agreed with PHASE_07; works with its code on this branch).

**Blocked goods, for PHASE_09 (REV-1332).** A decision takes at most what Quality can see in the store: received, and not blocked, returned or shipped under a permit. 0805 checks the same. Two duties stay with PHASE_09:
- **Check your own stock when the decision is made, and again before posting out**: shipments without a permit are not in our tables. A port for the first check is still to build with PHASE_09; until then a decision can name pieces that are gone.
- **Refuse to take a receipt back while pieces of it are in an open decision on blocked goods.**

**The way out when pieces are not there any more (REV-1341, INTERIM, no employer decision):** `blocked.end_blocked` (`endBlockedGoodsDisposition`, right `quality.qc_disposition.decide` with MFA) ends the part that is not posted out, with a reason.
- Not the person who decided, nor who inspected or handed in the pieces. Whoever ended it does not lift the hold of these goods. So with an own inspector and one who applies the hold, two people with the right to decide are enough.
- It books nothing: posted pieces stay posted, the ended ones get no release, no room and no rework. The release record stays ON_HOLD until its hold is lifted as its own step. From then on `blocked` in the balance counts only what was posted out,
  so shipped pieces can come back from the customer.
- After it `goods_issued` with a higher total is refused (`STATE_NOT_ALLOWED`); PHASE_09 then rolls its posting back. `ports.goods_decision` answers only the posted quantity (`qty`), and at any time how much is posted (`posted`, §32).
- Quality cannot see whether the pieces are really gone. **PHASE_09, once connected, must confirm that before the command is served**: pieces that still lie in the store are posted out, not ended.

## 32. For PHASE_07
- Quality is connected at start-up. `quality_hold_state` answers for a work batch without a permission of its own, because the operator who starts work has none for quality. The lot part needs `qa.material_hold.read`; without it the answer is UNKNOWN, which blocks (REV-1338). To agree before the material port is connected: whose right counts at the start of an operator.
- **DEC-150 on the side of Production is built** (merge of 2026-12-24): a held piece stops no start or resume of the others; it is no work, it is not handed over and not received (`test_phase07_held.py`, `test_a_start_goes_on_beside_held_pieces`).
- **Packing or handing over pieces of a held release record is not wanted**, but Production cannot tell these pieces from the good ones of the batch, so nothing stops it inside the factory. The safe answer stays: their receipt into the
  finished-goods store is refused, and withdrawal and correction stay possible. Packed pieces can no longer be taken back into QC (`DISPOSITION_IN_USE`).
- **New in the port, for `open_returned_goods_rework`**: `ports.goods_decision(disposition_id)` returns the recorded decision: `disposition_id`, `decided_by`, `outcome`, `serial_id`, `source_work_batch_id`, `qty`, `in_force`.
  It is a tuple with **one row per outcome and source batch**, because a decision on a return can have several; empty when the id is not ours. `in_force` is always true today: decisions of these two kinds are never taken back.
  `quality_rights().hand_over` = `quality.blocked_goods.hand_over`.
- **Built in `open_returned_goods_rework` (REV-1342, merge of 2026-12-24)**: Production reads `goods_decision` and compares outcome, source batch, serial and the sum; all calls together open at most the decided pieces of that outcome. RELEASED rows open nothing.
  For blocked goods the decided quantity is not the limit but what is really posted out (REV-1357): `GoodsDecision.posted` (new, optional; `None` = the whole `qty`) carries it, because `goods_issued` posts in several parts and Production compares `returned_qty` with the decided quantity in every call. `_within` in `production/interfaces.py` opens at most `posted`. So a lone call to Production opens no piece that is still in the store. The person who decided is asked "not your own submission", not the caller.
- **`quality.blocked_goods.hand_over` is asked of every caller for STORE_BLOCKED and RECEIPT_REVERSED.** For a return (GRADE_ERROR, RECEIPT_ENTRY_ERROR) the caller is the quality manager inside `decideReturnDisposition`, so he needs this right as well (§30). For a CUSTOMER_RETURN Production still asks for `quality.qc_disposition.decide`.
- Production's own commands still ask for `production.batch.read` when a decision is booked.

## 33. Contract points for step 08.4 (`docs/api/planned/phase-08.yaml`)
- `submitInspection` needs `inspected_quantity`; the bodies of a return part and of blocked goods need `scrap_confirmed`.
- `decideReturnDisposition`: `If-Match` is the version of the return, `inspection_row_version` in the body that of its inspection. `decideBlockedGoods`: `If-Match` is the version of the **hold** (REV-1331).
- A decision has no version: `If-Match` of `reverseQcDisposition` is the version of its inspection. A measurement and a defect row return the version of the inspection and their own id.
- **The decision page shows a critical entry that its inspector replaced (REV-1344)**: `Inspection.replaced_critical_defect_ids` (service `product_reads.replaced_criticals`, for a lot with `kind="lot_inspection"`), next to both rows of `listInspectionDefects`.
  The decision confirms the replacement and ends the hold, so the decider must have seen it; a warning in the page, not only a row in the list.
- `endBlockedGoodsDisposition`: `If-Match` is the version of the **decision** (§31).
- The contract names `INSTRUMENT_NOT_CALIBRATED`; it is never given while N8-7 is open.
- `correctReleaseRecord` also covers the part of a held record that is not received yet.

---

# PHASE_08 / 08.3c (inspection of a material lot) — integration notes

## 34. What exists, and which rules are INTERIM
DEC-151 APPROVED (a), employer card 2026-12-24 08:13 UTC: every material needs a recorded inspection before it is released from the quarantine; he may exempt groups later.
**New last migration of PHASE_08: `0807_phase08_incoming_inspection`.** PHASE_09's 0900 depends on 0806: move its dependency to 0807 at the merge, otherwise the graph has two leaves.

Four new tables, because `quality_inspection` (0804) needs a serial, an order version, the grade of a customer and whole pieces: `quality_lot_inspection`, `quality_lot_measurement`, `quality_lot_defect`, `quality_lot_evidence`.
Models `quality/lot_models.py`; services `quality/services/lots.py`; reads `lot_inspection` in `reads.py` / `product_reads.py` / `files.py`; builders `devtools/phase08_lot_factories.py`. No route, no seed, nothing granted.

| Rule | Source |
|---|---|
| no release without a recorded inspection of this very lot | DEC-151 |
| criteria = the one factory standard of the material in force at the start; the system names it | employer card 2026-12-23 04:32 UTC |
| the decider worked neither on the inspection nor on an inspection of the lot that found a critical defect | DEC-143, DEC-149 |
| a critical defect: not cancelled, not released on that inspection | DEC-149 |
| after a critical defect every decision names an open case of the lot | DEC-153, §38 |
| who applied a hold does not lift it | PHASE_06, unchanged |
| a material without an approved standard: written result, reason of the quality manager, mark "without standard" | **DEC-156 APPROVED (b)**, employer card 2026-12-30; §39 |

**INTERIM (cautious choices of this step, not decided by the employer):**
1. The standard that the inspection names must be in force when the hold is lifted. If it ended since (retired, or replaced by a newer revision), a new inspection is necessary: `INSPECTION_OUTDATED`, `STANDARD_ENDED` in the detail (REV-1361).
   The same holds when the inspection names no standard and one came into force since (`STANDARD_CAME_LATER`, §39). A lot that is released already stays released.
2. Every characteristic of the standard has a value and none lies outside its limits. There is no permit for a material yet.
3. The inspected quantity is recorded: more than zero, at most what lies in the lot. No sample size; DEC-145 speaks of products only.
4. An inspection covers the holds that were ACTIVE when it was submitted. A hold that came later needs a new inspection, also on a lot that was released before.
5. More stock in the lot than at the submission needs a new inspection. A lot that became empty after the submission is not released on it (`INSPECTION_OUTDATED`, `LOT_EMPTY` in the detail, REV-1364); keeping the hold and rejecting the lot stay possible.
6. A submitted inspection is decided, never cancelled. KEEP_ON_HOLD ends it; the lot then needs a new one.
7. A lot that never was in quarantine is free, until somebody inspects it: then the result counts. A remnant is free only when the lot that it was cut from is (REV-1380, PROVISIONAL, part of DEC-162; §53).
8. A rejection needs no inspection, but never goes past an open one: a draft is finished or cancelled, a submitted inspection is decided on the page of Quality (REV-1350).
   One exception: a draft of a lot that became empty (the wrong receipt was taken back). It cannot be submitted, and with a critical finding not cancelled, so another person rejects the lot; the draft is cancelled after that (REV-1355).
9. A material standard needs at least one characteristic instead of a grade criterion, because the list of material grades is open (DEC-019 Q2).
10. Who worked on the newest inspection of a lot does not reject it, also after another person decided to keep it (REV-1354; engine and database). Question to the employer.
11. No defect is larger than what lies in the lot, compared at the submission (REV-1358 a).

**Only noted, not built:** exempt groups of materials (no list exists, none is invented, there is no switch); a grade in the decision (the list of material grades is open, DEC-019 Q2); the effect of an invalid calibration (N8-7).
**Not covered:**
- ~~A released lot can grow by an approved count~~ (DEC-162 = REV-1351): since 08.4c the whole lot is held until a new inspection, **PROVISIONAL**; §47.
- **The goods can be exchanged while the sum does not grow** (REV-1358 b): 10 inspected, 4 come in, 10 go out, and the 4 were never seen. Rule 5 compares the sum, not the ledger entries.
- A part returned from production into a lot that is RELEASED stays released (PHASE_06 rule, no quarantine is involved).
- A lot written RELEASED at once by a direct INSERT is only stopped when it is a remnant; the services never do that.

## 35. For PHASE_06
- Merge of 2026-12-24 (final `0061_dec017_matrix_v62`, contract 0.20.0-draft): DEC-017, DEC-096, DEC-098, DEC-101 and DEC-106 are APPROVED. 0803 still replaces the newest version of every role it touches (6.2 and 7.0) and its reverse puts exactly these back.
  Page 23 (`MaterialQaPage.tsx`): the inspector sees the grade read-only and no release; the quality manager sets the grade. Its release form is not built, because a release needs an inspection first (DEC-151).
- `release_quality_hold` asks Quality through `warehouse/ports.py`, after it locked the hold and the lot. Without Quality nothing is released or rejected. The refusal is `LOT_INSPECTION_REQUIRED` (409); its detail names the exact cause and whose rule it is (DEC-151, DEC-149, DEC-153, or "interim rule"); a person who inspected gets `APPROVER_IS_MAKER` (403).
- **The hold page decides on no inspection any more** (REV-1350). While one is open, RELEASE and REJECT_LOT are refused and the detail names its id; the page links to it. `decideIncomingInspection` calls the same `release_quality_hold` after it recorded the decision. `InspectionPort.decided` is gone, `refusal` returns `ports.Refusal(detail, own_work)`.
  What is left for the hold page: a second hold that the decided inspection covers, a lot that never was in quarantine, a rejection without an open inspection.
- **Label for the pages of lots (DEC-156, §39)**: `quality.services.lots.without_standard(lot ids)` returns those that carry the mark "without standard". Proposed: show it on pages 21 - 24 wherever the quality state of a lot is shown. Not built in PHASE_06.
- Persian texts: done in 08.4c. `frontend/src/lib/labels08.ts` names `LOT_INSPECTION_REQUIRED` and every reason of Quality; `errorLabels.ts` asks it last, so no text of an earlier phase changes (§48).
- `warehouse/reads.py` has `lock_lot` and `lock_hold` (right `qa.material_hold.read`).
- The database keeps the rule for every other writer: `ck_warehouse_quality_hold_inspected`, `ck_warehouse_material_lot_inspected`, `ck_warehouse_material_lot_remnant_of_released`, `ck_warehouse_quality_hold_inspection_waits`, `ck_warehouse_quality_hold_rejected_by_other`, `ck_warehouse_material_lot_rejected_hold`.
- Text for `docs/engine/ERROR_CODES.md` (§ PHASE_06 refusal reasons) and `phase06_refusal_reasons` of `openapi-draft.yaml`: "`LOT_INSPECTION_REQUIRED` | 409 `STATE_TRANSITION_NOT_ALLOWED` | the lot is or was in quarantine and has no recorded inspection that allows its release (DEC-151); `releaseQualityHold`".
  Until then two PHASE_06 tests read it from `docs/api/planned/phase-08.yaml` (`refusal_reasons_added_to_phase06`); remove that when the texts are in.
- `openapi-draft.yaml`, `releaseQualityHold`: add "a lot of the quarantine needs a recorded inspection (DEC-151)".
- **UI and seeds:** releasing a lot in a demonstration or an end-to-end test now needs an inspection first. The routes exist since 08.4b (§41).

## 36. Texts and proposals
- Grants (granted by matrix 8.1, 0808; §42): `quality.incoming_inspection.decide` to `quality_manager` alone, with MFA; `quality.inspection.record` and `quality.inspection.read` to `qa_inspector` as well. `qa.material_hold.release` already belongs to `quality_manager` (matrix 8.0); RELEASE and REJECT_LOT of an inspected lot need both, because the hold page decides on no inspection (this ends REV-1353).
  Every write into the inspection of a lot also needs `qa.material_hold.read` (start, measurement, defect, file, submit, cancel, decide; until 08.4d the three in the middle did not ask it, REV-1370), which `qa_inspector` and `quality_manager` have and `qc_inspector` has not: he stays with products.
- `docs/engine/ERROR_CODES.md` §9: "`INSPECTION_OUTDATED` | 409 | the inspection does not cover this hold or the lot grew"; "`INCOMING_POLICY_NOT_DECIDED` | 409 `RULE_NOT_APPROVED` | gate N8-4, open since DEC-151".
- `docs/integration/EVENT_CATALOGUE.md` §10: `quality.lot_inspection.started`, `.measured`, `.defect_found`, `.evidence_attached`, `.submitted`, `.decided`, `.cancelled`; payload id, material_lot_id, status.
- `docs/db/ERD.md`: material lot 1—n lot inspection 1—n measurement / defect / evidence; lot inspection n—1 standard revision; the decision names one hold.
- `CHANGELOG.md`: "08.3c inspection of a material lot (work-ahead, no route): migration 0807, services, and the guard of DEC-151 in `release_quality_hold`."
- DEC-015 is APPROVED (a) since 2026-12-23 10:32 UTC: corrected in our documents and in the planned contract.

## 37. Contract points for step 08.4
- `IncomingInspectionCreateRequest` has no `sample_size` any more; `spec_revision_id` only confirms the standard.
- Five operations serve both kinds of inspection (measurement, defect, evidence, submit, cancel). The view finds the kind by the id; the ids never collide.
- For a lot `inspected_quantity` and the quantity of a defect are decimal text, `supersedes_lot_defect_id` names the replaced row, and the answer has no serial and no required grade. The schema `Inspection` is settled since 08.4b (§43).
- `actual_grade_text` stays refused while the list of material grades is open (DEC-019 Q2); the service has no such argument.

---

# PHASE_08 / 08.3d (compulsory case after a critical defect) — integration notes

## 38. The rule, where it stands, and N8-7
**DEC-153, APPROVED (a), employer card 2026-12-24 11:33 UTC:** a critical defect makes a case (NCR) compulsory. Until a case is opened, no decision about those goods is recorded. Opened is enough.

| Decision | Names the case | Database rule |
|---|---|---|
| `dispositions.decide` (every line) | on the line | `ck_quality_disposition_line_case` |
| `returns.decide_return` | once, new column `quality_return_disposition.ncr_id` | `ck_quality_return_disposition_case`, `ck_quality_return_disposition_part_case` |
| `blocked.decide_blocked` | once | `ck_quality_blocked_goods_disposition_case` |
| `lots.decide_incoming_inspection`, also KEEP_ON_HOLD | once, new column `quality_lot_inspection.ncr_id` | `ck_quality_lot_inspection_case` |
| `release_quality_hold` of PHASE_06 (hold page) | cannot, and decides on no inspection (§35); a rejection after a decision to keep the lot needs an open case of it | `ck_warehouse_quality_hold_case` |

- The case is not CLOSED and is of the same serial or the same lot; a case of a lot covers no pieces. The reason is `NCR_REQUIRED` (409); a case that is closed or of other goods answers `SUBJECT_REFERENCE_MISMATCH` as before.
- It counts: a critical finding in the inspection itself; in another inspection of the same submitted pieces; in an inspection of the lot since its last release; and a critical defect code that only the decision names.
- For blocked goods only the named code is visible: the pieces were released before, with a case if one was needed. A decider who names no defect is not asked for a case.
- Taking a decision back, lifting a product hold and ending the rest of a blocked decision name no case: they decide nothing new about the defect.
- The hold page refuses with `LOT_INSPECTION_REQUIRED`; the detail says `NCR_REQUIRED` (no open case).

**INTERIM (cautious, not decided by the employer):**
1. A critical entry that its inspector replaced needs a case as well. Otherwise he alone could spare the goods the case.
2. The case need not name the defect, nor have the severity CRITICAL. An older open case of the same serial is enough.
3. A case closed between two decisions on the same pieces covers the second one no more: a new case is needed.

**Migrations:** no new one. 0804 (column), 0805 and 0807 (functions, triggers, column) are changed in place; the last migration stays `0807_phase08_incoming_inspection`. **Every database that has 0804 to 0807 must be created anew.**

**Texts:**
- `docs/engine/ERROR_CODES.md` §9: "`NCR_REQUIRED` | 409 `STATE_TRANSITION_NOT_ALLOWED` | a critical defect was found: open a case (NCR) for these goods and name it in the decision (DEC-153)".
- `docs/db/ERD.md`: return decision n—0..1 case; lot inspection n—0..1 case.
- `CHANGELOG.md`: "08.3d a critical defect makes a case compulsory before any decision (work-ahead, no route)."
- UI (08.5): after a critical finding the decision page offers "open a case" before the decision, and shows the case number.

**N8-7 and N7-13b.** PHASE_07's N7-13b (part of DEC-124, APPROVED (a), employer card 2026-12-24 11:33:38; `control/decisions/PHASE_07_WORKAHEAD_DECISIONS.md`): a calibration is recorded without its certificate and the instrument shows «بدون گواهی»; the maintenance officer uploads it later.
- It answers one part of N8-7: a missing certificate alone does not make an instrument uncalibrated and stops no measurement. Our state follows the calibration record, so nothing changes in the code; the page should show the same warning beside the measurement.
- It does not answer what a missing, expired or failed **calibration** does to a measurement. N8-7 stays open and no gate changes.

---

# PHASE_08 / 08.3e (hold page, material without a standard, shipped quantity) — integration notes

## 39. Material without a standard (DEC-156, APPROVED)
**DEC-156 APPROVED, option (b)**, employer card of 2026-12-30 (from 2026-12-24 until then it was a default of DEC-068).

| Step | Rule |
|---|---|
| start | no approved standard in force: `spec_revision_id` stays empty; values cannot be recorded |
| submit | `written_result` is compulsory (3 to 2000 characters) and frozen with the inspection; refused when there is a standard |
| decide RELEASE | `without_standard_reason` is compulsory (3 to 500 characters), beside the note; refused with a standard and for KEEP_ON_HOLD and REJECT_LOT |
| mark | `phase08_lot_without_standard(lot)`, in the engine `lots.without_standard(ids)`: the last release was decided without a standard and no approved standard of the material came into force since that inspection was started |

- Everything else of DEC-151, DEC-143, DEC-149 and DEC-153 holds: a recorded inspection by another person, a critical defect stops the release, a case is named.
- The mark is derived. It goes away when the standard is in force, without a write, and does not come back when that standard ends (INTERIM). A standard approved for a later day removes it on that day. A remnant has the mark of its parent.
- INTERIM: a standard that came into force after the start of the inspection is used: `INSPECTION_OUTDATED` (`STANDARD_CAME_LATER` in the detail), new inspection. Lots released before stay released; they are not inspected again.
- Neither text appears in a log or an event.
- **To change it later** (nothing leaves without a standard): one line in `phase08_lot_release_refusal` (0807) answers `NO_APPROVED_SPEC` again; the two columns stay empty. Lots released until then keep their mark.
- `docs/db/ERD.md`: `quality_lot_inspection` has `written_result`, `without_standard_reason`; `quality_return_reinspection` has `shipped_quantities` (JSON object: release record id to pieces).
- `CHANGELOG.md`: "08.3e the hold page decides on no inspection; material without a standard (DEC-156); shipped quantity per release record of a return; faster migrations (work-ahead, no route)."
- UI (08.5): the inspection page of such a lot asks for the written result instead of values; the decision page says «این ماده استاندارد تأییدشده ندارد» and asks for the reason; the list of lots shows «بدون استاندارد».

## 40. Speed of the migrations
Django renders the models again for every separate operation. 0807 had 60 operations, now 10; 0804 had 28, now 24. Indexes and constraints stand inside `CreateModel`. The schema is the same (dumps compared).
0700 of PHASE_07 has the same shape (49 operations, 45 `CreateModel`); its reverse is the slowest single step left. It belongs to PHASE_07.

---

# PHASE_08 / 08.4b (HTTP API of inspection, decision, release, holds, returns, blocked goods and lots) — integration notes

## 41. What exists
**`0808_phase08_matrix_v81`** (rows only, no table). It was the last migration of PHASE_08 until 08.4c; **now it is `0811_phase08_matrix_v82` (§68), and PHASE_09 depends on 0811**, otherwise the graph has two leaves.
`SCHEMA_MIGRATION_HEAD`, the golden event catalogue, `phase08_names.py` and `ensure_phase08_catalogue` follow it.

- 39 operations are new over HTTP: `api/phase08/inspection_views.py`, `release_views.py`, `product_serializers.py`. Together 101 operations on 82 paths; 104 operations on 85 paths were planned (since 08.4c: 107 and 110, §48).
- A received lot is inspected and released through HTTP (`test_api_phase08_products.py`, with the roles of the product).
- Planned and not routed: `getEffectiveQualitySpec` (DEC-019 Q5), `getQualitySummary`, `listQualityActivity` (no service).
- **No route, because PHASE_09 calls them inside its transaction** (§31): `returns.announce`, `request_reinspection`, `counted_zero`, `blocked.goods_issued`, `permit_use.book_use`.
- `quality/services/both_kinds.py` finds the kind of an inspection by its id; the permission is asked before the id is looked at. Views hold no rule.

## 42. Matrix 8.1: APPROVED
**DEC-143 settles:** the two inspectors record, only the quality manager decides, nobody decides on his own inspection. That covers `inspection.record` (QAI, QCI) and QM alone for `incoming_inspection.decide`, `qc_disposition.decide`, `qc_disposition.reverse`.
**Everything else is APPROVED by the employer exactly as listed here, 2026-12-30 16:14 UTC.** Before that it was a proposal of PHASE_08. No user is assigned, so nobody uses it before he assigns the roles.
In the catalogue only the four permissions that DEC-143 settles carry `decision_id` DEC-143. The nine others carry DEC-166, the number of the approval of 2026-12-30 (REV-1373). 0808 was changed in place for it: create every database anew.
**One right was added later: `quality.evidence.upload` (QAI, QCI, QM; no MFA), DEC-169, APPROVED (a), card 2027-01-02 07:19 UTC (§61).** It makes 14 permissions.

| No. | Cell | Granted | Reason |
|---|---|---|---|
| 1 | `inspection.read` | OA, QAI, QCI, QM | who inspects or decides must open the record; the owner reads (DEC-003) |
| 2 | `actual_grade.propose` | QCI | the product inspector saw the pieces; the final grade is the decision of QM |
| 3 | `product_hold.apply` | QCI, QM | stopping goods is always the safe side and changes no quality decision |
| 4 | `product_hold.read` | OA, QCI, QM, CM | the commercial manager must know why goods do not ship |
| 5 | `release_status.read` | OA, QCI, QM, CM | the same, and he approves permits for a lower grade (DEC-019 Q6) |
| 6 | `product_hold.release` (MFA) | QM | lifting a hold makes goods shippable again, so it counts as a decision; never the person who applied it |
| 7 | `release_record.withdraw`, `release_record.correct` (MFA) | QM | they change what a decision released |
| 8 | `blocked_goods.hand_over` | `warehouse_officer`, `warehouse_manager`, QM | the officer posts the goods out; QM needs it because the decision on a wrong receipt or a wrong grade hands the goods over itself (§32) |

- `inspection.record` is one permission: it cannot separate material from products. QCI can only read the inspection of a lot and writes nothing into it, because every such command also asks `qa.material_hold.read`, which he has not (REV-1370, closed in 08.4d); nothing stops QAI from inspecting products. If the employer wants that separated, the permission is split in two.
- Not granted to anybody new: `production.batch.read` (QCI has none), a read for the warehouse, for production and for planning. `quality.summary.read` is not seeded.
- `hand_over` has no MFA: the decision before it had it, and Production checks the recorded decision.
- For a **customer return** Production asks `qc_disposition.decide`, not `hand_over` (`production/interfaces.py`). So a quality manager without `hand_over` is refused for GRADE_ERROR and RECEIPT_ENTRY_ERROR with rework or scrap, and is not for goods that a customer sent back. Both are tested.
- 0808 moves `owner_admin`, `qa_inspector`, `commercial_manager`, `qc_inspector`, `quality_manager` from 8.0 and the two warehouse roles from 7.0 to 8.1. **It refuses (`PHASE08_MATRIX_VERSION_CONFLICT`) when a role is at another version**, so a newer matrix of PHASE_06 or PHASE_07 is never overwritten; whoever merges one sets `PREVIOUS_VERSIONS` of 0808 to it.
- The reverse gives the former versions back and is not refused while people hold the roles: no role and no assignment goes away (0803 still refuses).

## 43. Contract changes (`docs/api/planned/phase-08.yaml`)
- `Inspection` serves both kinds. Every field is always there; what the kind does not have is `null`. A product has `inspected_quantity` (integer), a lot `inspected_quantity_text` and `lot_quantity_text` (decimal text) with `uom`. `InspectionDefect` has `quantity` and `quantity_text` in the same way. The field of the other kind is refused by name.
- New schema `InspectionSubmitRequest`; `written_result` and `without_standard_reason` are DEC-156 (APPROVED 2026-12-30).
- `supersedes_inspection_defect_id` names the replaced entry of both kinds.
- **New: `listInspectionFiles`, `downloadInspectionFile`.** The quality manager has no right on documents (REV-1280) and could not open the evidence that he decides on.
- New filter `awaiting_correction` of `listReleaseRecords`: withdrawn alone, no correction yet.
- `scrap_confirmed` in a return part and in a blocked-goods decision (`SCRAP_NOT_CONFIRMED`).
- ETag: measurement, defect, grades and disposition answer with the version of the **inspection**; `decideReturnDisposition` with that of the return; `decideBlockedGoods` takes the version of the hold and answers with its own; `correctReleaseRecord` with that of the old record. `getReleaseStatus` and `getGradeAllowance` are computed and have none.
- `decideBlockedGoods` refuses a hold of another release than the one in the path (`SUBJECT_REFERENCE_MISMATCH`).
- `actual_grade_text` answers 409 `RULE_NOT_APPROVED` (`GRADE_POLICY_NOT_DECIDED`): DEC-019 Q2 of materials is open.

## 44. Gaps
- Closed in 08.4c (§48): the files of release records, product holds and reversals; an inspection of products that names no standard while one is in force.
- No route tells the page which standard is in force (`getEffectiveQualitySpec`, DEC-019 Q5): it filters `listQualitySpecs`.
- **Closed by DEC-169 (§61): the quality people upload these files themselves.** Until 08.5c: the compulsory file of a reversal and of a correction needs a second department (REV-1371). `reverseQcDisposition` and `correctReleaseRecord` ask for at least one file, but no quality role may upload (`POST /documents` answers 403 to `quality_manager`, `qa_inspector` and `qc_inspector`). Today a `document_controller` registers the document first, with owner entity `quality_disposition` and the id of the decision, or `quality_release_record` and the id of the release record, and uploads the file; once the scan calls it CLEAN, the quality manager names it. The same way serves every other quality file (`quality_ncr`, `quality_deviation_permit`, `quality_inspection`, `quality_lot_inspection`, `quality_product_hold`).
  Question to the employer: may quality people upload the evidence of their own records? Nothing is granted until he answers.
- `apply_hold`, the notice of a return and the issue of blocked goods need PHASE_09 before they mean something in the store.

## 45. Review points of 08.3e (REV-1360 to 1364)
0804 (index `ix_qrreq_shipment_line_id`), 0805 and 0807 are changed in place: **every database that applied them must be created anew.** The last migration stays 0808.
- REV-1360: §31. REV-1361 and REV-1364: §34, rules 1 and 5, both INTERIM. REV-1362: tests of the two time conditions of the mark (§39), no change of the rule.
- REV-1363: `decideReturnDisposition` asks `quality.blocked_goods.hand_over` itself, before any work, when a wrong receipt or a wrong grade sends pieces to rework or scrap. The 403 names the right in `detail`; Production still checks it too.

## 46. Texts
- `docs/api/API_RUNTIME.md`: "`/quality/inspections`, `/qc-submissions`, `/release-records`, `/product-holds`, `/return-reinspections`, `/blocked-goods-dispositions`, `/release-status`, `/grade-allowance`: inspection of products, returns and material lots, the decision of the quality manager, release, hold and return. Decisions need fresh MFA and another person than the inspector (403 `SELF_APPROVAL_FORBIDDEN`). `/quality/inspections` lists both kinds; its cursor is opaque like every other."
- `docs/security/PERMISSION_MATRIX_DRAFT.md` (after the text of §19): "**Matrix v8.1 (0808), DEC-143:** 13 permissions, no new role; the table of §42 of the integration notes. The cells that DEC-143 does not settle are APPROVED as listed (2026-12-30 16:14 UTC)."
- `docs/ops/ROLLBACK.md`: "`0808_phase08_matrix_v81` is reversible at any time: it takes the 13 permissions away and gives the seven roles their former version. A reverse beyond it that is refused because quality rows exist leaves it reversed (every migration is its own transaction): migrate forward again, otherwise nobody inspects or decides."
- `CHANGELOG.md`: "08.4b HTTP API of inspection, disposition, release records, product holds, returned and blocked goods, permit uses and material lots (work-ahead): 39 operations; matrix 8.1 (0808)."

# PHASE_08 / 08.4c (count that raises a released lot, files, standard, Persian texts) — integration notes

## 47. A count that adds quantity to a released lot (REV-1351 = DEC-162): PROVISIONAL (a)
**PROVISIONAL by the 2-hour rule DEC-068; the employer card of 2026-12-25 01:32 UTC is unanswered. Not an employer decision.** Number: DEC-162.

**Rule:** when an approved count adds quantity to a RELEASED material lot, the whole lot is held until a new inspection is recorded and decided. A count that lowers or confirms the quantity changes nothing.

| What | Where |
|---|---|
| which lots | one function in the database, `phase08_lots_raised_by_count(count)` (0809), read by the engine too: RELEASED, under the inspection rule (`phase08_lot_under_inspection` of 0807: the lot, or one that it was cut from, was in quarantine or has an inspection that is not cancelled), and the adjustments of this count for the lot add up to more than zero |
| the hold | `QUALITY_HOLD`, reason in Persian, applied by the approver of the count, in the same transaction; active reservations of the lot are suspended as with every hold |
| the way out | the existing rules of 0807: the inspection from before the count does not cover the hold (`INSPECTION_OUTDATED`; a remnant that was never inspected itself: `INSPECTION_MISSING`), and who applied the hold does not lift it. So the approver of the count cannot free the lot |
| every other writer | deferred trigger `ck_warehouse_stock_ledger_count_raise_held` (0809): such an entry is not committed while the lot is still RELEASED |

**Change for PHASE_06** (small, for its owner to read):
- `warehouse/postings.py`: one line `holds.hold_raised_lots(uow, caller, c.pk)` after the posting in `approve_count`, and the same line in `_post_physical_opening`: an opening count of a material posts its differences there, also on lots that were released before.
- `warehouse/holds.py`: the body of `apply_quality_hold` that writes the hold is now `_apply(...)`, unchanged; new `hold_raised_lots`. It asks for no `qa.material_hold.apply`, because the hold follows from the count.
- `warehouse/ports.py`: `InspectionPort.raised_by_count(cycle_count_id)` answers lot -> reason. Quality not connected = a count with differences is refused (`LOT_INSPECTION_REQUIRED`), like the release.
- `warehouse/w6common.py`: the rule of 0809 is answered as `LOT_INSPECTION_REQUIRED`.
- Events: `qa.material_hold.applied`, `warehouse.reservation.suspended` and the change of the lot come with such a count. No new event type, no quantity, no name in any of them.
- Texts for `openapi-draft.yaml`: `approveCountAdjustment` and `postOpeningBalance`: "a released lot that got more is put on hold until a new inspection (DEC-162, PROVISIONAL)". Page 22/24: tell the approver after such a count that the lot waits for an inspection.

**INTERIM rule 7 stands:** a lot that never was in quarantine and was never inspected is free, so a surplus does not hold it. Reason: such a lot has no earlier inspection that the surplus could go past, and rule 7 would let the hold be lifted at once. After its first inspection it follows the rule.

**Not covered:**
- A lot also grows by the reversal of an adjustment that had lowered it and by a return from production; nothing holds it then. The card speaks of counts only.
- **A remnant stays free when the lot that it was cut from is held or rejected later (REV-1390).** Neither the hold nor the rejection of a lot touches or names its remnants; the quality manager has to hold each of them himself. This was the behaviour of PHASE_06. **Changed by DEC-170, APPROVED (a), card 2027-01-02 07:26 UTC: they stop with the lot (§62).**
- Two places of one lot are added up: 6 found here and 4 there of 10 is no surplus.

**To take it back:** reverse 0809 and let `HoldGuard.raised_by_count` (`quality/services/lots.py`) answer `{}`. Lots that are on hold by then stay on hold until they are inspected.

## 48. Files, standard, Persian texts
- **Six new read operations** (107 of 110 operations routed, 88 of 91 paths): `listReleaseRecordFiles`, `downloadReleaseRecordFile`, `listProductHoldFiles`, `downloadProductHoldFile`, `listQcDispositionFiles`, `downloadQcDispositionFile`. Who may read the record opens its files and no other (REV-1280): `quality.release_status.read`, `quality.product_hold.read`, `quality.inspection.read`.
  A file belongs to the record when it is attached, or when the document was registered with it as owner entity (`quality_release_record`, `quality_product_hold`, `quality_disposition`). The files of a decision are those of its reversal; the evidence of the goods is with the inspection.
  Consequence of line 5 of §42: the commercial manager reads release records, so he opens the evidence of a withdrawal or correction too.
- **A product or return inspection that names no standard while the customer has one in force is refused** (400, `REQUIRED` at `spec_revision_id`). The lot side lets the system name it, because a material has exactly one factory standard. Here that would answer DEC-019 Q5 (which revision a running order uses), which is open. Without a standard in force the inspection starts as before: the goods can be held, reworked or scrapped, never graded. Rule of the service, not of the database.
- **Persian texts:** `frontend/src/lib/labels08.ts`, all reasons of `quality/refusals.py` and `LOT_INSPECTION_REQUIRED`. `src/errorLabels.phase08.test.ts` fails when a reason has no text, and when a text of an earlier phase would change.

## 49. Merge of PHASE_07 (`612dd5e9`: PHASE_06 up to 0063, matrix 6.3, contract 0.22.0-draft)
- 0062 gives version 6.3 only to `production_manager` and `planning_manager`, and 0703 takes both to 7.0. So `PREVIOUS_VERSIONS` of 0803 and 0808 stay as they are, and 0800 keeps its dependency on 0703, which is still the last migration of PHASE_07 (0700 depends on 0063).
- Kept from our side in `production/interfaces.py` and `ports.py`: `QcRelease.state` and `receivable_qty` and the two checks of `apply_fg_receipt`. `goods_decision` of our port already answers one row per outcome and source batch.

## 50. Texts
- `docs/ops/ROLLBACK.md`: "`0809_phase08_count_raises_released_lot` is reversible at any time (a trigger and two functions, no row). Lots that it put on hold stay on hold."
- `docs/engine/ERROR_CODES.md` (row `LOT_INSPECTION_REQUIRED`): "also when a count would raise a released lot and Quality is not connected; `approveCountAdjustment`, `postOpeningBalance`".
- Decision register: "DEC-162 (REV-1351), PROVISIONAL (a) by DEC-068: a count that adds quantity to a released lot holds the whole lot until a new inspection. Card of 2026-12-25 01:32 UTC, unanswered."
- `CHANGELOG.md`: "08.4c a count that raises a released lot holds it (0809, PROVISIONAL); files of release records, holds and reversals; an inspection names the standard in force; Persian texts of the refusal reasons of Quality."

# PHASE_08 / 08.4d (review points of 08.4b, employer answers of 2026-12-30) — integration notes

## 51. What changed
- REV-1370: §36, §42. REV-1371: §44 and the contract; one test takes the real way over HTTP. REV-1372: tests only. REV-1373: §42.
- **0807 (comments) and 0808 (`decision_id` of nine rows) are changed in place.** No structure and no grant changes. A database that applied 0808 keeps DEC-143 on the nine rows; create it anew.
- DEC-156 is APPROVED (b), DEC-163 is APPROVED (mockups of pages 24, 25 and 50 as shown). DEC-162 stays PROVISIONAL.

## 52. Texts
- Decision register: DEC-156 APPROVED (b) and DEC-163 APPROVED, both 2026-12-30.
- `docs/ui/MOCKUP_SIGNOFF.md`: pages 24, 25 and 50 (PHASE_08), APPROVED as shown (DEC-163), G-1 applies, 2026-12-30.
- `docs/security/PERMISSION_MATRIX_DRAFT.md` (matrix 8.1): "the eight cells are APPROVED (2026-12-30 16:14 UTC); DEC-166; four of the 13 permissions carry DEC-143".
- `CHANGELOG.md`: "08.4d the product inspector writes nothing into the inspection of a lot; provenance of matrix 8.1; tests for five rules."

# PHASE_08 / 08.4e (review points of 08.4c) — integration notes

## 53. What changed
- **REV-1380: a remnant follows the lot that it was cut from. PROVISIONAL, part of DEC-162, no employer decision.** One function in the database says which lots are under the inspection rule, `phase08_lot_under_inspection(lot)` (0807): the lot, or a lot that it was cut from at any depth, is or was in quarantine or has an inspection that is not cancelled. The release (0807) and the count (0809) both ask it.
  - A count that adds to such a remnant holds the remnant, not its parent and not its siblings. The hold ends with an inspection of the remnant itself.
  - **Consequence beyond counts:** a hold that somebody applies to such a remnant for another reason also needs an inspection now. Before, another person lifted it without one. The same holds for a remnant that was cut before its parent was inspected.
  - A remnant whose parents never were in quarantine and never inspected stays free (rule 7).
- 0807 and 0809 are changed in place; create every database anew.
- REV-1381: tests only. REV-1382: one test over HTTP. REV-1383: DEC-162 is named wherever REV-1351 was; a count that is refused because Quality cannot hold the lot has its own Persian text (`REASON8_AT` in `labels08.ts`, chosen by the field `count`).

## 54. Texts
- Decision register, DEC-162: add "a remnant of an inspected lot follows the same rule (REV-1380)".
- `docs/ops/ROLLBACK.md`, row 0809: unchanged. To take back only the part of the remnants: let `phase08_lot_under_inspection` look at the lot itself and not at its parents.
- `CHANGELOG.md`: "08.4e a count that adds to a remnant of an inspected lot holds the remnant, and its hold ends only with its own inspection (PROVISIONAL, DEC-162). A later hold or rejection of the lot does not reach its remnants."

# PHASE_08 / 08.5a (page 24 on the real API) — integration notes

## 55. Page 24, quality of materials and quarantine
`frontend/src/pages/MaterialQaPage.tsx` is still the one page 24; the inspection itself is `pages/lotInspection.tsx`. Mockup: DEC-163, G-1.
- **The end of a hold is a real call now** (`releaseMaterialHold`), withheld from roles without `qa.material_hold.release`, and waiting while an inspection is open: then the decision ends it.
- **Gaps that the page says openly instead of showing a sample:**
  - No receipt names a supplier (DEC-104): "not recorded".
  - The list of material grades is open (DEC-019 Q2). The four cards of the mockup show A+ to C; here they show the lots per quality status. A material standard has no customer.
  - The lot read has the mark "without standard" since 08.5c (§63), for everybody who may read the lot. It does not have its last inspection: the page joins all inspections itself (limit 5000, above it "—").
  - `qa_inspector` and `quality_manager` have no `material.master.read` and no `warehouse.snapshot.read`: they saw a short material id instead of its name, and no freshness of the stock. **Closed in 08.5e (§68).**
  - Files: the inspector and the quality manager upload them on the page (§61); before that only document control could.
  - A form on page 24 opens a case, because a critical defect needs one; the case itself is on page 50 (§65).
- `e2e/phase06.spec.ts` QA-01 expected the open page of a second person to change without a reload. It failed on c077b910 too; it reloads now. The seven tests behind it run again.

## 56. Texts
- `CHANGELOG.md`: "08.5a page 24 records, submits and decides the inspection of a material lot."
- `frontend/e2e/fidelity/README.md`: changed here (row of page 24).

# PHASE_08 / 08.4f (requests of PHASE_09, answer on §42) — integration notes

## 57. What changed
- **New port `quality/ports.py` (`StorePort`): Quality asks, PHASE_09 answers.** Quality never imports `dispatch` (a test reads the sources). Both questions are asked under the lock of the release record.

| Question | Asked by | Answer that refuses | PHASE_09 not connected |
|---|---|---|---|
| `free_in_store(release_record_id) -> int` | `decideBlockedGoods` | fewer than the quantity: `BLOCKED_GOODS_QUANTITY_EXCEEDED` at `quantity` | Quality's own count alone decides, as before. A refusal would stop the whole operation, and no goods leave without PHASE_09 |
| `blocked_pieces_gone(blocked_goods_disposition_id) -> bool` | `endBlockedGoodsDisposition` | a piece of the release is still there, also a picked one: `BLOCKED_GOODS_STILL_IN_STORE` | **refused**, `UPSTREAM_PHASE_NOT_AVAILABLE`: nothing can have left, so there is nothing to end |

  Both limits of the first question count: the smaller one wins.
- **For PHASE_09 at the next merge:** add to `PlatformCoreConfig.ready` a `quality.ports.connect(...)` with an object that has these two methods. `dispatch.partners` has both functions with the same names and parameters in the same place, so a thin class is enough.
- **Effect to know:** until PHASE_09 is connected, an open decision on blocked goods cannot be finished at all, and so its hold cannot be lifted. That was true for the posting before, too.
- **`releaseProductHold` refuses while a return for a wrong grade is open** (`GRADED_RETURN_STILL_OPEN`, service and 0805 `ck_quality_product_hold_graded_return_open`): from the notice until the decision, or until a count of zero.
  - The notice does not name its origin. Before the count, an open notice **without a receipt** is a wrong grade, because PHASE_09 announces shipped goods in the same transaction that requests their inspection (`receive_return`). **If PHASE_09 ever announces shipped goods earlier, this must change** (then the notice needs the origin). Holds are then kept too long, never too short.
  - Other returns do not keep a hold.
- Two new reasons: `BLOCKED_GOODS_STILL_IN_STORE`, `GRADED_RETURN_STILL_OPEN` (both 409). They cannot occur inside a command of PHASE_09; its test that reads `refusals.py` still has to know them.
- **0805 and 0808 (comments, one constant) are changed in place;** create every database anew.
- §42 is APPROVED as listed; its number is DEC-166.

## 58. Texts
- Decision register: "Grants of matrix 8.1 (PHASE_08 notes §42), APPROVED by the employer exactly as listed, 2026-12-30 16:14 UTC."
- `docs/engine/ERROR_CODES.md`: the two reasons above, `STATE_TRANSITION_NOT_ALLOWED`.
- `CHANGELOG.md`: "08.4f Quality asks the store before it decides on blocked goods and before it ends such a decision; a hold stays until a wrong-grade return is decided; matrix 8.1 approved."

# PHASE_08 / 08.5b (page 25 on the real API) — integration notes

## 59. Page 25, final quality control and grading
Route `/qa/products`, `frontend/src/pages/ProductQcPage.tsx`; mockup: top-left render of `contact_25_28.jpg`, G-1. No backend change.

| File | What is in it |
|---|---|
| `pages/qualityInspection.tsx` | shared by pages 24 and 25: values, defects, files, submission, cases. `pages/lotInspection.tsx` keeps only what is about lots |
| `pages/qcInspection.tsx`, `qcParts.tsx`, `lib/qcSplit.ts` | start with a standard, proposed grades, the split of a quantity, reversal, returned goods |
| `pages/qcRelease.tsx` | holds, withdrawal, correction, blocked goods |
| `pages/QaEvents.tsx` | the list of recent events of both pages |

- **The page chooses no standard.** The inspector names it, because nothing decides which standard a running order uses. The list shows every approved product standard, not only those of the customer: the submission does not name its customer.
- **Gaps in rights, nothing was granted:**
  - `qc_inspector` has no `production.batch.read`. He saw a short id instead of the numbers of batch and serial. **Closed in 08.5f (§68).**
  - `qc_inspector` has no `maintenance.instrument.read`. **He cannot record a characteristic for which the standard requires an instrument, so he cannot submit such an inspection.** Closed by 0811, block `instruments` (§68), if the employer confirms it; without it the form says so.
- **Waits for PHASE_09:** rework and scrap of returned goods are refused (`INTERFACE_NOT_CONNECTED`); the end of a decision on blocked goods too (§57). The page shows the refusal in Persian.
- Deviation permits are requested and approved on page 50, and cases are worked on there (§65). The decision here takes approved permits.
- The page joins submissions, inspections and releases itself (limit 5000 each, above it "—") and reads the number of each serial and its required grade one by one. Proposal: serial number, batch number, customer and required grade as fields of the submission read.
- «مغایرت گرید» counts released pieces whose grade is lower than the order asked for when the goods were inspected.
- The person brings the file for a reversal, a correction or the end of a hold in the same dialog (§61).
- The case is asked for after a critical defect in any inspection of the same submission, as the server does (`phase08_critical_seen`).
- `e2e/phase07_server.py`: its double had replaced the whole Quality port since Quality is connected (08.3), and every decision on that server answered 500. It now answers only the question before a start; all else goes to the real port. The application was never affected.
- `e2e/phase08qc-seed.ts` releases package, order and batch through their real services. The builder of the backend tests skips guards and rightly refuses outside a test database.

## 60. Texts
- `CHANGELOG.md`: "08.5b page 25 inspects, grades and decides finished products, holds and withdraws releases, and decides returned goods."
- `frontend/e2e/fidelity/README.md`: changed here (section PHASE_08).

# PHASE_08 / 08.5c (own files, remnants, review points of page 24) — integration notes

## 61. Quality people upload their own files (DEC-169, APPROVED (a), employer card 2027-01-02 07:19 UTC)
| Point | How |
|---|---|
| right | `quality.evidence.upload`: QAI, QCI, QM. In the matrix 8.1 by **changing 0808 in place**: the matrix is not merged, so one version stays one list. No right on documents was given to anybody |
| operations | `POST` on the six `/files` paths that exist (inspection, case, permit, decision, release record, product hold); `multipart/form-data`, field `file` only; 202 with the line of the list |
| the rest | `documents.service.add_owned_document`, unchanged: size, type, encryption, quarantine, virus scan, audit, one new document that names the record |
| who | `quality/services/uploads.py`, under the lock of the record: who works on it while it is written; who may decide on it, and did not work on it, while the decision is open. Everybody else: 403 `RECORD_NOT_YOURS`, or 404 when he may not read the record. Afterwards: 409 |
| before the scan is over | the list shows the file with `scan_status` to who uploaded it, to nobody else. Nobody opens, attaches or names it until it is CLEAN |

- A decision already taken is append-only. `uploadDispositionFile` therefore serves its **reversal**, and ends when it is reversed.
- Audit action `quality.evidence.upload`: ids and the SHA-256, never a file name. No new event.
- New reason `RECORD_NOT_YOURS` (`ACCESS_DENIED`).

## 62. Remnants stop with their lot (DEC-170, APPROVED (a), employer card 2027-01-02 07:26 UTC; REV-1390)
Migration **0810** (three triggers, no row) and 0807 in place.

| Case | What happens |
|---|---|
| a lot is put on hold (by a person, or by a count, DEC-162) or rejected | every remnant of it that is RELEASED and lies in the store gets its own `QUALITY_HOLD` in the same transaction; its reservations are suspended as those of the lot |
| remnants of remnants | the same, at any depth |
| a remnant that stands already | keeps its own hold. An inspection that was submitted before the stop no longer frees it (`PARENT_STOPPED_LATER`) |
| the lot is rejected after its hold | remnants that were freed in between stop again |
| the end | each remnant is inspected and decided by itself. Also when the lot was never under the inspection rule |
| a piece that comes back from production as a remnant after the stop | starts in quarantine, as in PHASE_06; the database refuses any other start (0807) |
| a remnant that was empty at the stop | gets no hold, because nobody could end a hold on nothing. A count that finds stock holds it (0809). A reversal that would bring stock back is refused (`LOT_ON_QUALITY_HOLD`) until somebody puts it on hold |
| lots stopped before 0810 | nothing is done backwards |

- **Another quality manager has to free them.** The person who stopped the lot counts as the one who applied the holds of its remnants, and DEC-143 lets nobody end his own hold.
- **No deadlock between services** (corrected in 08.5e, REV-1413): every command takes the one lock of the audit chain first (`engine/uow.py`), so a count and a hold wait for each other. The real fault was REV-1410: one count that raised a lot and its remnant held the remnant twice and failed. Closed, §67.
- A remnant cut from a remnant that is free only because it was empty at the stop starts in quarantine too (trigger `trg_warehouse_material_lot_p08_start`, 0810 in place). No service does this today.

**Changes in files of PHASE_06 (to be taken over there):**
- `warehouse/holds.py`: `_stop_remnants`, called after a hold is applied and after `REJECT_LOT`; `_cause`.
- `warehouse/ports.py`: two questions, `remnants_to_stop(lot)` and `without_standard(ids)`; `Refusal.cause`.
- `warehouse/w6common.py`: two rules of 0810.
- `api/phase06/serializers.py`: `without_standard` in the lot.
- Not connected: no remnant is named, and 0810 refuses to stop a lot past a free remnant.

**To take it back:** reverse 0810 and let `HoldGuard.remnants_to_stop` answer `{}`. Remnants on hold by then stay so until they are inspected.

## 63. Review points of page 24 (REV-1400 to 1406)
- **REV-1400:** no DEC number, permission or machine word in a text, tooltip or label of page 24, the parts of PHASE_06 included; a test renders the page for five kinds of reader. Two texts of `phase06Shared.tsx` and one of `api/phase06.ts` changed for all pages that use them. **DEC numbers stay on the other pages of PHASE_06** (`GateNote`, the long freshness line, page 49): not touched here, proposal.
- **REV-1401:** a refused release or rejection names its cause as the second entry of `errors` at `hold`. The list is `hold_release_causes` in the contract. The first entry is unchanged.
- **REV-1402:** the lot read has `without_standard` (`true`, `false`, or `null` while Quality is not connected). Pages 24 and 49 show it.
- **REV-1403:** the count holds open holds and inspections that wait; a part that this person may not read makes "—" with a sentence. Holds name their lot.
- **REV-1404:** the case is asked for after a critical defect in any inspection since the lot was last released.
- **Contract:** the field and the causes belong to operations of PHASE_06. They are written in `phase-08.yaml` (`fields_added_to_phase06`), and `tests/openapi_contract.py` adds them to the schema. `openapi-draft.yaml` is unchanged; whoever merges moves them there.

## 64. Texts
- Decision register: DEC-169 and DEC-170 are entered; add "built in PHASE_08 / 08.5c (0808 in place, 0810)".
- `docs/security/PERMISSION_MATRIX_DRAFT.md` (matrix 8.1): `quality.evidence.upload`, QAI, QCI, QM, DEC-169.
- `docs/engine/ERROR_CODES.md`: `RECORD_NOT_YOURS`, `ACCESS_DENIED`.
- `docs/ops/ROLLBACK.md`: "0810 is reversible at any time (triggers and functions, no row). Remnants that it stopped stay on hold."
- `CHANGELOG.md`: "08.5c quality people upload their own files; remnants stop with their lot; the lot read carries the mark «بدون استاندارد»; the hold page says the real cause of a refusal."

# PHASE_08 / 08.5d (page 50 on the real API) — integration notes

## 65. Page 50, nonconformity, CAPA and deviation permits
Route `/qa/nonconformity`, `frontend/src/pages/NonconformityPage.tsx`; mockup: `45_52_ai_security_pilot/index.html?page=50` (DEC-163), G-1. No backend change, no grant.

| File | What is in it |
|---|---|
| `lib/caseFlow.ts` | the seven steps, who does the next one, why somebody cannot. It explains; the server decides |
| `pages/ncrCase.tsx`, `caseForm.tsx` | one case with its actions, files and steps; the form of a case, one for pages 24, 25 and 50 |
| `pages/permitParts.tsx` | request, consent of the customer, approvals, rejecting, revoking, uses |
| `lib/qaLinks.ts` | `/qa/nonconformity/{case}/from/{place}`: from a waiting decision to the case and back. Only addresses of pages 24 and 25 are accepted as the way back |

- **Pages 24 and 25** say after a critical defect that a case is needed. The case is opened there with severity and defect filled in, and the decision is reached again from the case.
- **Kinds of permits:** only a grade below the order. The other three are named as "no rule yet" and cannot be chosen (N8-8). The technical package as the basis of a permit is not offered.
- **Sending a request without the consent** is allowed by the server, but such a request can only be rejected. The page does not offer it and says why.
- **The list of files to tick** shows the file name too, on pages 24, 25 and 50: all files of one record have the same title.
- **Gaps in rights, nothing was granted:**
  - Inspectors have no `platform.identity.user.read`: an action cannot be given to somebody else, its owner is always the person who plans it, and people are shown as "you" or "another colleague".
  - `commercial_manager` has no `quality.ncr.read` and no `quality.spec.read`: he sees no cases, and not which standard a permit names. He can open the consent and approve.
  - `qc_inspector` has no `production.batch.read` and no `warehouse.stock.read`: no lots. He sees the numbers of serials since 08.5f (§68). `qa_inspector` has no `quality.deviation.read`: no permits.
- Who contained and who analysed a case is in the read since 08.5e (§67), and the page warns before sending. **Still only the server knows who edited a case.**
- The page reads whole lists (limit 5000, above it "—") for its figures; the two tables are paged by the server (§70). Serials to choose come from the submissions of Production, newest first, all of them with their numbers (§68). The list of standards shows all customers, as on page 25.
- A permit shows pieces as dispatched only when PHASE_09 is connected.
- The list of requests and permits is not in the mockup and stands below it.

## 66. Texts
- `CHANGELOG.md`: "08.5d page 50 carries a nonconformity from containment to closing, and deviation permits from the request to the revoking; pages 24 and 25 lead to the case and back."
- `frontend/e2e/fidelity/README.md`: changed here (title, row of page 50).

# PHASE_08 / 08.5e (review points REV-1410 to 1415, names, who worked on a case) — integration notes

## 67. What changed
| Point | How |
|---|---|
| REV-1410 (P1) | `warehouse/holds.py` `hold_raised_lots`: after the lock, a lot that is no longer RELEASED is skipped. **File of PHASE_06**, to be taken over there |
| REV-1411 | A list that cannot be read, or that passes the limit of 5000, says so (`pages/notRead.tsx`) and is never "nothing there": pages 24, 25, 50, their dialogs, the choices of instrument, code, case, lot and serial. Counts become "—", the state of a row "unknown", and no start is offered |
| REV-1412 | `quality/services/uploads.py` `_may_decide`: the same question as the decision. **For lots slightly stricter:** who found a critical defect in another inspection of the lot may still reject or keep it, but brings no file for that |
| REV-1413 | 0810 in place (§62), text of §62 corrected |
| REV-1414 | Page 25 compares with the grade that the order asks for **now**, and says when it changed since the start. Unreadable earlier defects are named as the reason why no decision can be sent |
| REV-1415 | Persian words, list below. The file chooser of pages 24, 25 and 50 is Persian |
| names and numbers | DEC-187 and DEC-189, §68 |
| who worked on a case | read `Ncr`: `contained_by`, `contained_at`, `investigated_by`, `investigated_at` (planned contract). Page 50 warns that person beforehand |

**English words that stay, because the mockup carries them:**
- (QA), (QC) and CAPA in names of pages and menu; "QC" in two labels of page 25; on page 50 "NCR", "(Containment)", "CAPA", "(Critical)", "(Major)", "(Minor)", "(Deviation)", "(Deviation Permit)". Page 50 stands at 95.3 % at 1180 and would fall below 95 %.
- "Traceability" on page 25 only: without it the page measured 95.0 % at 1180, with it 95.2 %. Page 24 says «ردیابی».
- "Hold کیفی" on the other pages of PHASE_06, and "Hold" on page 49 (mockup): not touched.

## 68. Matrix 8.2 (0811): read rights for the quality pages
Two blocks in `BLOCKS`; delete one line before the merge to remove a block. Pinned in `test_phase08_matrix.py` and `roles_check.sh`.

| Block | Cells | State |
|---|---|---|
| `material_names` | `material.master.read` for QAI, QCI, QM | **DEC-187, PROVISIONAL** (DEC-068 default). Code, name, units and other spellings; no stock, price, supplier or customer. It also shows the menu entry "materials and units" |
| `instruments` | `maintenance.instrument.read` for QCI | **DEC-189, PROVISIONAL** (DEC-068 default). QAI has it since 0703 |

**Asked for, not granted, because the existing right opens more:**

| Wish | Existing right | What it would open | Instead |
|---|---|---|---|
| freshness of stock | `warehouse.snapshot.read` | every movement of every item in Rahkaran | none needed: `GET /warehouse/availability` carries the freshness, and QAI and QM may read it already. QCI has no right on stock, and page 25 shows none |
| numbers of batches | `production.batch.read` | boards, quantities and work orders of Production | field `batch_no` in `GET /quality/qc-submissions` (08.5f) |
| numbers of serials | `identity.serial.read` | customer, order and ordered quantity | field `serial_number` in the same read |

**The two fields (08.5f; DEC-189, PROVISIONAL).** No grant and no migration.
- **Who sees them:** who inspects products (`quality.actual_grade.propose`, held by QCI alone), and who may read every batch in Production anyway (QAI, QM). For everybody else, today `owner_admin`, both are `null`. One function decides: `quality/services/product_reads.py` `sees_numbers`.
- **What is not there:** customer, order, work order, board. The doors of Production and Identity stay shut for QCI (403); tests pin both.
- **Pages 25 and 50** take every number from this one read: lists, releases, holds, returns, cases, permits, choices and titles. The page asks Production for single batches only when the list of hand-overs cannot be read (08.5g).
- **A short id stays** where a serial was never handed over to quality control (a case or permit written for it through the API), and for releases, returns, cases and permits when the list of hand-overs cannot be read or passes 5000. The numbers of releases stay for who may read batches: then page 25 asks Production for each batch shown (08.5g).
- **No file of PHASE_07 is changed.** The list asks for a factory-wide right already, so a check per line was not needed.
- **To take it back:** let `sees_numbers` ask only for `production.batch.read`; the pages then show short ids to the inspector again.

## 69. Texts
- Decision register: DEC-187 is `material_names`, DEC-189 is `instruments` and the two fields of §68, both PROVISIONAL; add "built in PHASE_08 / 08.5e (0811) and 08.5f".
- `docs/security/PERMISSION_MATRIX_DRAFT.md`: "Matrix 8.2 (0811): `material.master.read` for qa_inspector, qc_inspector, quality_manager; `maintenance.instrument.read` for qc_inspector. DEC-187, DEC-189."
- `docs/ops/ROLLBACK.md`: "0811 is reversible at any time (four cells); the three roles go back to matrix 8.1."
- `CHANGELOG.md`: "08.5e a count that raises a lot and its remnant can be approved again; the quality pages say when something could not be read; names of materials and instruments for the quality roles; who contained and analysed a case is visible."
- `CHANGELOG.md`: "08.5f the product inspector sees the numbers of batch and serial on pages 25 and 50 (DEC-189)."

# PHASE_08 / 08.5g (review points REV-1420 to 1424 of page 50) — integration notes

## 70. What changed
| Point | How |
|---|---|
| REV-1420 | `GET /quality/ncrs` and `GET /quality/deviation-permits` take `open_only` and `q` (planned contract). Page 50 pages both tables on the server, 50 rows each; the permit table starts with what waits (DRAFT, SUBMITTED). Figures are counted over whole lists, not over the page in sight |
| REV-1421 | `quality/services/permits.py`, when a permit is sent and at **each** approval: the grade of the permit equals the grade that the order asks for now (DEC-019 Q1); one consent, compared by content, is never used on permits of two customers (DEC-019 Q6), also refused when a draft is written. A rejected permit frees its file. Page 50 says in the draft and in the approval that the order has changed |
| REV-1422 | Three whole rows at 1440; count and the way to further rows in the head of the panel; on the phone also that columns follow to the side |
| REV-1423 | §65 and §68 here, report of 08.5e |
| REV-1424 | Rule unchanged. The help names exactly who is shut out: who opened, edited, contained or analysed the case, and the owner or doer of an action. The warning in a case names the same people except the editor, whom only the server knows. Who only planned an action for a colleague may check its effect |

- **What a search finds:** the number of the record for everybody; the serial number only for who may see it (`reads.NUMBER_RIGHTS` or `identity.serial.read`); the lot number only with `warehouse.stock.read`. So a search tells nobody which goods a case is about. `NUMBER_RIGHTS` is the one list for this and for the two fields of §68.
- **An order without a known grade:** its permit cannot be sent or approved (`REQUIRED_GRADE_NOT_MAPPED`), as the release refuses already.
- No migration, no grant, no file of another phase.

## 71. Texts
- `docs/api/ERROR_CODES.md`: reasons of `STATE_TRANSITION_NOT_ALLOWED` (409): `DEVIATION_ORDER_GRADE_CHANGED`, `DEVIATION_CONSENT_OF_OTHER_CUSTOMER`.
- **PHASE_09:** a test there that reads the list of `quality/refusals.py` has to know these two reasons.
- `CHANGELOG.md`: "08.5g page 50 reaches every case and permit by paging and search; a deviation permit is compared with the order when it is sent and approved; one customer's consent is not used for another."
