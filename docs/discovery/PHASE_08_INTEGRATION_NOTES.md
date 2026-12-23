# PHASE_08 / 08.2 (independent part) — integration notes

Work-ahead: PHASE_08 is not formally started. Built 2026-12-22 / 23 on `cloud-vm` without `ALEEKHAN_PRIVATE_DIR` from
`PHASE_08_DISCOVERY.md` revision 7 (§4.2a, §4.2b, §5, §6, §11). No shared register was edited; the texts below are pasted by the
orchestrator when PHASE_06 is accepted and PHASE_08 is started. Evidence: `reports/phase-08/step-2/REPORT.md`.

## 1. What exists
19 `quality_*` tables, 20 `phase08_*` functions, no seed, no permission, no API, no audit / outbox event type.
Left out on purpose: inspections, QC submissions, dispositions, release record, product holds, returns, permission
seed (N8-1), and the use ledger of a deviation permit (§6).

## 2. Renumbering (one pass, after PHASE_06 is accepted)
1. Rename the three files `0057_wa08a_quality_core`, `0057_wa08b_quality_core_guards`,
   `0057_wa08c_quality_core_rollback_guard` in `backend/platform_core/migrations/` to the next free numbers.
2. `dependencies`: file a → the then current PHASE_06 (or PHASE_07) head; b → a; c → b. If PHASE_06 adds a migration
   before that, Django reports two leaves until a is re-pointed.
3. `backend/platform_core/tests/phase08_names.py`: `BEFORE`, `CORE`, `GUARDS`, `ROLLBACK_GUARD` (all tests read these).
4. `backend/platform_core/engine/events.py` `SCHEMA_MIGRATION_HEAD` and
   `backend/platform_core/tests/golden/event_catalogue.golden.json`: the new name of file c.
5. `backend/scripts/db_roundtrip.sh`: the literal `0057_phase06_count_entry_mark` is the migration before file a;
   change it only if file a gets another dependency.
6. Docstrings of the three files (remove "TEMPORARY NAME").
7. A database that already applied the temporary names: reverse to the migration before a, then migrate again.

The name must keep the form `NNNN_name`: `ck_outbox_event_schema_migration_fmt` refuses an outbox row that names
another form, so `0057p08a_...` as head would make every outbox insert fail. `0057_p08...` would sort before
`0057_phase06...`; hence `0057_wa08...` (wa = work-ahead).

## 3. Text for `docs/db/ERD.md` (new section)
> ## PHASE_08 tables, independent part (step 08.2)
>
> Owning module `quality_*`. Every FK is PROTECT and leads an index. Quantities are `numeric(24,6)` or integers, never
> float. No new 14-digit column (serial and material are FKs). Seeds nothing: no grade, criterion, defect code, sample
> size, limit, permission or role.
>
> ```
> quality_grade (PRODUCT with rank | MATERIAL without; PROPOSED -> APPROVED -> RETIRED; second person approves)
> quality_defect (code UNIQUE; same life cycle)
> quality_sample_plan 1-N quality_sample_plan_revision (one APPROVED) 1-N quality_sample_plan_rule
>     (ranges never overlap: EXCLUDE; a row for every class counts for each class)
> quality_spec (one customer, NOT NULL; PRODUCT: all his products or one product type | MATERIAL: material; one per scope;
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
> - Added: migrations `<a>` (19 `quality_*` tables), `<b>` (20 `phase08_*` functions, triggers, two exclusion
>   constraints), `<c>` (rollback guard, seeds nothing); models `backend/platform_core/quality/`; test factories
>   `devtools/phase08_factories.py`; tests `test_phase08_schema.py`, `test_phase08_db_races.py`,
>   `test_phase08_migrations.py`; PHASE_08 sections of `ops/db/grants.sql`, `ops/db/roles_check.sh`,
>   `backend/scripts/db_roundtrip.sh`.
> - Changed: migration head in `engine/events.py`, the event catalogue golden file and the PHASE_03 – 06 migration tests.
> - Not included: inspections, submissions, dispositions, release record, product holds, returns, permit use ledger,
>   permission seed.

## 5. Text for the ops documents
- `docs/ops/ROLLBACK.md`: "`<c>` refuses its reverse (`PHASE08_ROLLBACK_REFUSED`) while any `quality_*` row exists: the
  rows are quality evidence. Without rows the reverse to the previous head is clean."
- `docs/ops/DB_ROLES.md`: "PHASE_08: no DELETE on the ten master, revision, case, action, report and permit tables;
  evidence, checks and approvals append-only; no INSERT on `quality_ncr_transition` (written by the SECURITY DEFINER
  trigger `phase08_ncr_history_writer`). The rows of a DRAFT revision and the defects of an OPEN case keep DELETE; the
  triggers limit it."

## 6. What the later steps must add
- **Permit use ledger** `quality_deviation_permit_use`: needs the release record (PHASE_07) and the shipment line
  (PHASE_09). USE and GIVE_BACK move inside the quantity of the release record; GIVE_BACK is accepted in every state of the permit.
- **Release record** (PHASE_07 step): `deviation_permit_id` NULL, immutable, set exactly for a grade lower than required; trigger under the
  permit row lock: Σ quantity of the not withdrawn records that name the permit ≤ permit quantity. This is the only formula for what is left
  (REV-1209); there is no EXHAUSTED state to add (REV-1208). `work_batch_id` NOT NULL.
- **Batch**: `quality_ncr.subject_kind` WORK_BATCH / QC_SUBMISSION and the batch reference of a defect report widen a
  CHECK and add nullable FKs.
- **08.3 lock rule**: a command that changes a case and its actions locks the case row first, then the actions. The
  child triggers share-lock the case; locking an action first can deadlock with a plan approval.
- **08.3**: audit and outbox event types (§7 of the discovery), error codes from the rule names in the messages.

- **08.4**: show `content_editors` only to those who read the record (it holds user ids). Every statement that changes content must set `updated_by`;
  rows of a draft are deleted only after the draft itself was updated in the same transaction (`ck_*_delete_names_editor`).

## 7. Guards that rest on a PROPOSED or PROVISIONAL rule
Each is changed by one new migration that re-creates the named function or constraint; no data change is needed.

| Rule | Status | Where |
|---|---|---|
| Narrowing of a customer's standard by product type; never both levels approved | our proposal | `phase08_spec_guard`, `phase08_spec_revision_guard` (`ck_quality_spec_revision_one_level`) |
| Only an APPROVED defect code is recorded on a case | N8-2, proposed | `phase08_ncr_defect_guard` |
| Way back, plan approver, verifier, answer to a failed action | N8-6, proposed | `phase08_ncr_guard`, `phase08_capa_guard` |
| Permit approver is not the requester; approval capacities | N8-8, proposed | `phase08_*permit*` functions |
| Second person for grade, defect, sampling and standard approval; nobody decides what he edited | proposed | CHECK constraints, `phase08_editors`, `phase08_child_editor` (`content_editors`) |
| A permit names a standard revision that is APPROVED and not over, of the customer of the order | proposed (follows from the match rule) | `phase08_permit_guard` |
| A sampling row for every class and one for a single class may not cover the same quantity | proposed | `ex_quality_sample_plan_rule_range` |

Decided by the employer: grade order A+ > A > B > C; "same or higher grade is free"; criteria per customer only (DEC-019 Q3, 2026-12-22
19:55 UTC: `quality_spec.customer_id` NOT NULL, no fallback). The grades are entered as PROPOSED
rows and approved by a second person in the system; no migration records an approval.

---

# PHASE_08 / 08.3 (independent part) — integration notes

The engine: `backend/platform_core/quality/{commands,gates,inputs,machines,pure,refusals}.py` and `quality/services/`. No migration,
no permission, no route. Nothing outside `quality/` calls it.

## 8. Rule gates and their names
`quality/gates.py`, `APPROVED_GATES` is empty. Opening one = one reviewed commit that adds its key; before that, compare the code behind it with
the decision (`gates.IMPLEMENTED` = the recommended option, **not approved**). When the N8 proposals get DEC ids: rename the keys in
`GATE_REASON`, `OPERATION_GATES`, `CONDITIONAL_GATES`, `IMPLEMENTED`; the refusal then carries `decision_id`.

| Gate | Closes | Refusal reason |
|---|---|---|
| DEC-019-Q2-MATERIAL | `approveQualityGrade` (material_grade) | `GRADE_POLICY_NOT_DECIDED` |
| DEC-019-Q6 | `approveDeviationPermit` | `DEVIATION_POLICY_NOT_DECIDED` |
| N8-2 | `approveDefectCode` | `DEFECT_MASTER_NOT_DECIDED` |
| N8-3 | `approveSamplePlanRevision` | `SAMPLING_NOT_DECIDED` |
| N8-6 | `approveNcrAction`, `verifyNcr`, `closeNcr`, `cancelApprovedCapaAction`, `recordCapaEffectiveness` | `NCR_POLICY_NOT_DECIDED` |
| N8-8 | `approveDeviationPermit` (kind_not_grade) | `DEVIATION_KIND_NOT_DECIDED` |

A product grade code other than A+ / A / B / C, or with another rank, is refused `PRODUCT_GRADE_NOT_DECIDED` (DEC-019 Q2); it has no switch.

## 9. Text for `docs/engine/ERROR_CODES.md` (section PHASE_08)
> No new top-level code. The reason is in `errors[].code`; pinned by `tests/golden/phase08_refusals.golden.json`.
> All are listed in `refusal_reasons` of `docs/api/planned/phase-08.yaml`.
>
> | Top-level code | Reasons |
> |---|---|
> | `VALIDATION_FAILED` | `REQUIRED`, `INVALID`, `CODE_ALREADY_EXISTS`, `SPEC_SCOPE_ALREADY_EXISTS`, `SAMPLE_RANGES_OVERLAP`, `UNIT_MISMATCH`, `LIMITS_NOT_ORDERED`, `MATERIAL_GRADE_HAS_NO_RANK`, `SUBJECT_REFERENCE_MISMATCH`, `VALIDITY_WINDOW_INVALID`, `DEVIATION_GRADES_MISSING`, `DEVIATION_GRADES_NOT_LOWER`, `DEVIATION_REVISION_MISSING` |
> | `STATE_TRANSITION_NOT_ALLOWED` | `STATE_NOT_ALLOWED`, `SPEC_REVISION_IMMUTABLE`, `SPEC_WITHOUT_CRITERIA`, `REVISION_OLDER_THAN_APPROVED`, `SAMPLE_PLAN_EMPTY`, `NO_APPROVED_SPEC`, `SPEC_AMBIGUOUS`, `SPEC_LEVEL_CONFLICT`, `SAMPLE_PLAN_NOT_APPROVED`, `GRADE_NOT_APPROVED`, `DEFECT_CODE_NOT_APPROVED`, `LOT_HOLD_NOT_ACTIVE`, `REQUIRED_GRADE_NOT_MAPPED`, `GRADE_NOT_RANKED`, `QUALITY_GRADE_NOT_ELIGIBLE`, `NCR_CONTAINMENT_MISSING`, `NCR_EVIDENCE_MISSING`, `NCR_NOT_VERIFIED`, `NCR_HOLD_STILL_ACTIVE`, `CAPA_ACTION_MISSING`, `CAPA_NOT_EFFECTIVE`, `CAPA_ACTION_NOT_ANSWERED`, `CAPA_ALREADY_ANSWERED`, `DEVIATION_NOT_VALID`, `DEVIATION_DOES_NOT_MATCH`, `DEVIATION_PERMIT_NOT_NAMED`, `DEVIATION_QUANTITY_EXCEEDED`, `DEVIATION_APPROVAL_MISSING`, `DEVIATION_CONSENT_MISSING`, `UPSTREAM_PHASE_NOT_AVAILABLE` |
> | `FILE_NOT_RELEASED` | `EVIDENCE_NOT_CLEAN` |
> | `SELF_APPROVAL_FORBIDDEN` | `APPROVER_IS_MAKER`, `CANCELLER_IS_ACTION_OWNER`, `VERIFIER_IS_ACTION_OWNER`, `APPROVER_ALREADY_APPROVED` |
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
> | `quality.deviation_permit.approval_recorded` | id, serial_id, state | one of the needed approvals recorded (gated by DEC-019 Q6) |
> | `quality.deviation_permit.approved` | id, serial_id, state | deviation permit approved (gated by DEC-019 Q6; other kinds also N8-8) |
> | `quality.deviation_permit.changed` | id, serial_id, state | draft of a deviation permit changed |
> | `quality.deviation_permit.created` | id, serial_id, state | deviation permit drafted |
> | `quality.deviation_permit.expired` | id, serial_id, state | window of the permit is over (system) |
> | `quality.deviation_permit.rejected` | id, serial_id, state | deviation permit rejected |
> | `quality.deviation_permit.revoked` | id, serial_id, state | deviation permit revoked |
> | `quality.deviation_permit.submitted` | id, serial_id, state | deviation permit submitted for approval |
> | `quality.grade.approved` | id, status | grade code approved by a second person |
> | `quality.grade.proposed` | id, status | grade code proposed |
> | `quality.grade.retired` | id, status | grade code retired (final) |
> | `quality.ncr.action_approved` | id, state | action plan approved (gated by N8-6) |
> | `quality.ncr.changed` | id, state | open case changed |
> | `quality.ncr.closed` | id, state | case closed with evidence (gated by N8-6; final) |
> | `quality.ncr.contained` | id, state | case contained |
> | `quality.ncr.investigated` | id, state | root cause recorded |
> | `quality.ncr.opened` | id, state | non-conformity case opened |
> | `quality.ncr.plan_reopened` | id, state | case back to analysis: an action failed or was cancelled after approval |
> | `quality.ncr.verified` | id, state | case verified (gated by N8-6) |
> | `quality.sample_plan.created` | id | sampling plan created (header) |
> | `quality.sample_plan_revision.approved` | id, sample_plan_id, status | sampling plan revision approved (gated by N8-3) |
> | `quality.sample_plan_revision.changed` | id, sample_plan_id, status | draft of a sampling plan revision changed |
> | `quality.sample_plan_revision.drafted` | id, sample_plan_id, status | sampling plan revision drafted |
> | `quality.sample_plan_revision.rejected` | id, sample_plan_id, status | sampling plan revision rejected |
> | `quality.sample_plan_revision.submitted` | id, sample_plan_id, status | sampling plan revision submitted for approval |
> | `quality.sample_plan_revision.superseded` | id, sample_plan_id, status | sampling plan revision replaced by a newer approved one |
> | `quality.spec.created` | id | quality standard of a customer created (header) |
> | `quality.spec_revision.approved` | id, spec_id, status | standard revision approved; the one before it stays in force until this one starts |
> | `quality.spec_revision.changed` | id, spec_id, status | draft of a standard revision changed |
> | `quality.spec_revision.drafted` | id, spec_id, status | standard revision drafted |
> | `quality.spec_revision.rejected` | id, spec_id, status | standard revision rejected |
> | `quality.spec_revision.retired` | id, spec_id, status | standard revision retired; in force until now, or never if it had not started |
> | `quality.spec_revision.submitted` | id, spec_id, status | standard revision submitted for approval |
> | `quality.spec_revision.superseded` | id, spec_id, status | standard revision replaced by a newer approved one |
> | `quality.spec_revision.window_changed` | id, spec_id, status | end of an approved standard revision set or moved by its successor |

## 11. Text for `CHANGELOG.md`
> ### 08.3 Domain engine, independent part (work-ahead)
> - Added: use cases for grade codes, customer standards, sampling plans, defect codes, defect reports, NCR, CAPA and deviation permits; pure
>   rules for the grade comparison (DEC-019 Q1), the permit match, what is left of a permit and lot eligibility; the hold state read for
>   PHASE_07; 49 event types; refusal reasons (golden).
> - Closed until decided: six rule gates (section 8). No permission is seeded, so no command is usable in the product.
> - Not included: inspections, submissions, dispositions, release records, product holds, returns, API, UI.

## 12. For the later steps and other phases
- **08.4 API**: map `If-Match` to `expected_version`. The service stores its own idempotency record under a derived key, so the API layer can keep the
  same HTTP key. Reads (`services/reads.py`) use `limit` / `offset`; the contract uses a cursor.
- **Permission seed (N8-1)**: `quality.*` permissions, roles `quality_manager` / `qc_inspector`, MFA flags as in the contract; replace
  `permits.CAPACITY_ROLES` if the capacities change. `quality.capa.complete`, `quality.defect_report.create` / `.read` work with the grant mode OWN.
- **Expiry job**: `permits.expire_due` needs a job definition (seed). Validity never depends on it.
- **PHASE_06**: `pure.eligible(lot, line)` answers exactly as `warehouse.pure.lot_refusal` (tested over all combinations). Not wired. PHASE_06 has no
  service-level read of one lot (only its API view); `holds.quality_hold_state` therefore checks `warehouse.stock.read` and reads
  `MaterialLot.quality_status`. A small read in PHASE_06 should replace that.
- **PHASE_07**: `quality_hold_state(work_batch_id=...)` answers UNKNOWN, which blocks, until product holds exist. The caller needs
  `warehouse.stock.read` for the lot part; operators may not have it.
- **Lock order**: work batch, QC release record, permit row. The place of the permit row relative to the stock balance is not agreed yet.
