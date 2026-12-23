# PHASE_08 / 08.2 (independent part) — integration notes

Work-ahead: PHASE_08 is not formally started. Built 2026-12-22 / 23 on `cloud-vm` without `ALEEKHAN_PRIVATE_DIR` from
`PHASE_08_DISCOVERY.md` revision 7 (§4.2a, §4.2b, §5, §6, §11). No shared register was edited; the texts below are pasted by the
orchestrator when PHASE_06 is accepted and PHASE_08 is started. Evidence: `reports/phase-08/step-2/REPORT.md`.

## 1. What exists
19 `quality_*` tables, 18 `phase08_*` functions, no seed, no permission, no API, no audit / outbox event type.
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
>     (ranges of one defect class never overlap: EXCLUDE)
> quality_spec (one customer, NOT NULL; PRODUCT: all his products or one product type | MATERIAL: material; one per scope;
>     never approved on both product levels)
>     1-N quality_spec_revision (one APPROVED; -> sampling revision, -> source document)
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
> - Added: migrations `<a>` (19 `quality_*` tables), `<b>` (18 `phase08_*` functions, triggers, one exclusion
>   constraint), `<c>` (rollback guard, seeds nothing); models `backend/platform_core/quality/`; test factories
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

## 7. Guards that rest on a PROPOSED or PROVISIONAL rule
Each is changed by one new migration that re-creates the named function or constraint; no data change is needed.

| Rule | Status | Where |
|---|---|---|
| Narrowing of a customer's standard by product type; never both levels approved | our proposal | `phase08_spec_guard`, `phase08_spec_revision_guard` (`ck_quality_spec_revision_one_level`) |
| Only an APPROVED defect code is recorded on a case | N8-2, proposed | `phase08_ncr_defect_guard` |
| Way back, plan approver, verifier, answer to a failed action | N8-6, proposed | `phase08_ncr_guard`, `phase08_capa_guard` |
| Permit approver is not the requester; approval capacities | N8-8, proposed | `phase08_*permit*` functions |
| Second person for grade, defect, sampling and standard approval | proposed | CHECK constraints |

Decided by the employer: grade order A+ > A > B > C; "same or higher grade is free"; criteria per customer only (DEC-019 Q3, 2026-12-22
19:55 UTC: `quality_spec.customer_id` NOT NULL, no fallback). The grades are entered as PROPOSED
rows and approved by a second person in the system; no migration records an approval.
