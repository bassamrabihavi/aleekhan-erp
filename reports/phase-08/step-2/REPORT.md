# PHASE_08 step 08.2 — Database, independent part (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.2, partial scope
COMMIT SHA: df5bbc5; rework 1: bf895c9
BRANCH/PR: claude/project-thread-30sdj2
STATUS: PARTIAL by design - the tables that need nothing from PHASE_07 / PHASE_09 and no change of PHASE_06
TIME OF REPORT (UTC): 2026-12-23
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose and limits
Database layer of the quality core: grades, defect codes, sampling plans, customer standards, NCR / CAPA, defect reports, deviation permits.
Touched at DB level: QC-03 (no closure without evidence and verification), QC-01 (grade order, shape of a permit).
- **Work-ahead.** PHASE_06 / 07 are not accepted. A PASS of this step is no phase start. `control/PROJECT_STATUS.json` was not touched.
- **Not built:** inspections, QC submissions, dispositions, release record, product holds, returns, permission seed (N8-1), and the permit use ledger
  (needs the release record of PHASE_07 and the shipment line of PHASE_09).
- **Nothing is seeded.** The decided grades A+ > A > B > C are typed in and approved by a second person; no migration records an approval.
- Migration names are temporary (`PHASE_08_INTEGRATION_NOTES.md` §2).

## 2. Actual changes
- Models: `backend/platform_core/quality/` (`common.py`, `models.py`, 19 tables), registered in `platform_core/models.py`.
- Migrations: `0057_wa08a_quality_core` (19 CreateModel), `0057_wa08b_quality_core_guards` (18 `phase08_*` functions, 94 triggers, one
  exclusion constraint, FK names), `0057_wa08c_quality_core_rollback_guard` (reverse refused, `PHASE08_ROLLBACK_REFUSED`, while a row exists).
- Tests: `phase08_names.py` (all migration names), `test_phase08_schema.py` (34), `test_phase08_db_races.py` (6),
  `test_phase08_migrations.py` (3); factories `devtools/phase08_factories.py`.
- Existing files: `engine/events.py` and golden `event_catalogue.golden.json` (migration head), head / table expectations in
  `test_schema.py`, `test_phase03/04/05/06_migrations.py`, `test_phase06_matrix.py`; `ops/db/grants.sql`, `ops/db/roles_check.sh`,
  `backend/scripts/db_roundtrip.sh`, `ruff.toml`.
- 08.1 documents (requested with this step): `PHASE_08_DISCOVERY.md` revision 7, `PHASE_08_DECISION_INPUTS.md`, `PHASE_08_DECISION_PACKET_DRAFT.md`,
  `docs/api/planned/phase-08.yaml` 0.7.0-planned, `test_api_contract_planned_phase08.py` (33). New: `PHASE_08_INTEGRATION_NOTES.md`.

## 3. Changes requested after the first version
| Request | Done |
|---|---|
| DEC-019 Q3: per customer only (employer, 2026-12-22 19:55 UTC) | `quality_spec.customer_id` NOT NULL; no general or family standard. Optional product type = our proposal, inside one customer; a customer never has both levels approved (`ck_quality_spec_revision_one_level`, serialised on the customer row, race-tested), so none is a fallback. The operations that give a grade wait for the customer's approved criteria (409 `NO_APPROVED_SPEC`), not for Q3 |
| REV-1208 | no EXHAUSTED in table, triggers or contract; "used up" = remaining quantity 0, derived |
| REV-1209 | remaining = permitted − Σ not withdrawn releases that name the permit; dispatch moves use inside the release's quantity (DISCOVERY §4.2b, contract `permit_quantity_rule`, tested on both review examples). `deviation_permit_id` is chosen by the user, never filled in. The DB check comes with the release table |
| New production only; submission source | `work_batch_id` never null, opening-stock point closed; `source_kind` / `source_id` replace `customer_return_id` on the submission. The return mark of a release record keeps its name |

## 4. Data integrity
| Table | Key constraints |
|---|---|
| `quality_grade` | UNIQUE(applies_to, code); one APPROVED product grade per rank; rank for products only, compulsory at approval; approver ≠ author; frozen after PROPOSED |
| `quality_defect` | UNIQUE(code); severity frozen by the approval; approver ≠ author |
| `quality_sample_plan`, `_revision`, `_rule` | one APPROVED revision per plan; decider ≠ author, ≠ submitter; rows only in DRAFT; ranges of one class never overlap (EXCLUDE) |
| `quality_spec`, `_revision`, `_characteristic`, `_grade_criterion` | customer NOT NULL; UNIQUE(customer, product type) with NULL as a value, UNIQUE(customer, material); approval needs approved grades and sampling plan; limits ordered, unit with a limit |
| `quality_ncr`, `_defect`, `_transition`, `_evidence` | exactly one subject (lot or serial); step columns fit the state; way back, P08-INV-26, evidence, separate persons, linked hold released before closing; history written by the database only |
| `quality_capa_action`, `quality_capa_check` | one live answer per failed action; approved with the plan; DONE needs evidence; checker ≠ owner, ≠ doer |
| `quality_defect_report`, `_evidence` | LINKED ⇔ case; triage once; CLEAN files |
| `quality_deviation_permit`, `_approval` | both grades ⇔ GRADE_DIFFERENCE, accepted lower than required; a revision compulsory; quantity > 0, PIECE / PAIR, window; approver ≠ requester |

Append-only: evidence, history, checks, approvals. No DELETE on masters, revisions, cases, actions, reports, permits.

## 5. Verification (`reports/phase-08/step-2/logs/`, PostgreSQL 16.16 local, related tests only, DEC-083)
The table is the first version (commit df5bbc5). Its logs were replaced by those of the rework, except row 7; the current results are in §11.
| # | Command | Outcome | Log |
|---|---|---|---|
| 1 | `ruff check .`, `ruff format --check .` | PASS, 505 files | `01_ruff.log` |
| 2 | `mypy .` | PASS, 505 files | `02_mypy.log` |
| 3 | `makemigrations --check --dry-run`, `check` | PASS, no changes | `03_makemigrations_check.log` |
| 4 | pytest: new schema, race, migration and contract tests | PASS, 76 passed | `05_pytest_phase08.log` |
| 5 | pytest: static contract files after the last contract edit | PASS, 119 passed | `12_pytest_contract_static.log` |
| 6 | pytest: `test_schema`, PHASE_06 schema / races / matrix, integration events | PASS, 65 passed | `06_pytest_related.log` |
| 7 | pytest: PHASE_03 – 06 migration tests | PASS, 25 passed | `07_pytest_migrations_phase03_06.log` |
| 8 | head → `0057_phase06_count_entry_mark` → head | PASS: equal to a fresh PHASE_06 schema, 0 lines; head equal, 0 of 41063 lines | `08_migrate_roundtrip.log` |
| 9 | `ops/db/roles_check.sh` | PASS, 307 passed, 0 failed | `09_roles_check.log` |
| 10 | `backend/scripts/db_roundtrip.sh` | PASS, ROUNDTRIP OK, schema diff empty | `10_db_roundtrip.log`, `roundtrip/` |
| 11 | mutation: 15 rule triggers dropped, 4 row locks removed, one at a time | PASS, 19 of 19 detected | `11_mutation.log` |
| 12 | OpenAPI validation, collision with PHASE_07 ebb2820, PHASE_09 c578b08, PHASE_11 b2d13ab | PASS, no collision | `13_openapi_validate.log` |
| 13 | `tools/secret_scan.py` | PASS, 0 findings | `04_secret_scan.log` |

Row 11 covers the hand-written rule triggers, not the generic ones (touch, no-delete, append-only, life cycle, frozen content). An earlier run found one
trigger on `quality_defect_report` that no test needed; CHECKs and the terminal trigger already gave its result, so it was removed.
Not run: full suite, frontend, Playwright (no UI), golden tests (no factory criteria exist here).

## 6. Security evidence
- Runtime role: no DELETE on 10 tables, no UPDATE / DELETE on 5 append-only tables, no INSERT into the case history, no trigger or constraint change;
  the whole path of standard, case and permit runs as that role (`09_roles_check.log`).
- No permission is seeded, no operation is routed: nobody can use these tables through the platform.
- Synthetic data only; logs pass through `tools/redact_paths.py`.

## 7. Decisions
- Applied, employer: DEC-019 Q1, Q2 (products), Q3 (per customer only).
- Guards on proposals, each changed by one new migration (`PHASE_08_INTEGRATION_NOTES.md` §7): N8-2, N8-6, N8-8, second person for approvals, narrowing by
  product type. Open: DEC-019 Q4 – Q7 and the material list, N8-1 … N8-9.

## 8. Deviations from the discovery text of 08.1
1. No style column on the standard (table and contract).
2. An approved product grade must have a rank; the plan approver is also not the case author; the checker is also not the doer.
3. One effectiveness check per action; `criterion_no` added; evidence rows name the action or check they belong to.
4. Content never changes in the same statement as a transition. (The first version concluded that nobody approves what he changed himself. That was
   wrong, REV-1220: an earlier edit was not seen. Corrected in §11.) The PHASE_06 profile revisions use the older
   `phase03_frozen_content`, which allows it (finding for PHASE_06).
5. Migration name `0057_wa08…` instead of `0057p08a…`: `ck_outbox_event_schema_migration_fmt` accepts only `NNNN_name`.
6. No audit / outbox event types yet (08.3, as PHASE_06 did).

## 9. Risks and open questions
- **Every active customer needs approved criteria before his products can be released** (P08-R-02).
- **Materials (employer):** a received lot has no customer. Under Q3 a material standard names a customer too; a factory standard for materials is not assumed.
- May HOLD, REWORK and SCRAP be decided for a customer without a standard? The contract says yes, only grading refuses; to confirm.
- Goods under a permit that are blocked in the store and reworked keep their room on the permit until the release is withdrawn (strict side).
- May one person approve a permit in two capacities? Not refused by the database (Q6).
- A PROPOSED code typed by mistake can be edited but not removed. An empty standard can be approved in the database; the engine must refuse it.
- If PHASE_06 adds a migration, file a must be re-pointed.

## 10. Rollback
`python manage.py migrate platform_core 0057_phase06_count_entry_mark` (refused while a `quality_*` row exists), then revert the commit.

## 11. Rework after REVIEW.md (REV-1220 – REV-1226, uncommitted, base b5bf1a5)
Changed: `quality/models.py`, `0057_wa08a_quality_core`, `0057_wa08b_quality_core_guards`, `devtools/phase08_factories.py`, `test_phase08_schema.py`,
`test_phase08_db_races.py`. The migration names did not change, so the PHASE_03 – 06 migration run was not repeated (row 7 of §5 is still the old run).

| Issue | Change | Tests |
|---|---|---|
| REV-1220 | New column `content_editors` on grade, defect, sampling and standard revision, case, action and permit. The database adds everybody who writes the content or a child row, and refuses the decision of anybody in the list (`ck_*_decided_by_editor`; the approvals of a permit and of a plan check it too). A child row must name its writer. A row is removed only after its parent was written in the same transaction, so the remover is known | `test_rev1220_*` (the four probes), race test for the removal |
| REV-1221 | VERIFIED needs a verification file added after the last plan approval; the database sets the time | `test_rev1221_*` |
| REV-1222 | A permit is approved only while its window is not over and its named standard is a product standard, APPROVED, not ended, of the customer of the serial's order. A named package must be one of the serial's style revision | `test_rev1222_*`, race with a retirement |
| REV-1223 | Grade and defect: approver columns are set exactly when the row is not PROPOSED | `test_rev1223_*` |
| REV-1224 | A sampling row for every class may not overlap a row for one class (refused, not "the specific one wins") | sampling range test |
| REV-1225 | A MATERIAL defect is refused on a serial case and the reverse. `effective_from` is compulsory at approval | `test_rev1225_*` |
| REV-1226 | Step columns of an action and a permit are written once; the defect code was added after the wider mutation run found the same gap | `test_rev1226_*`, `test_defect_severity_is_frozen_by_the_approval` |
| No gap between standards (coordinator) | New `effective_to`. Periods of one standard never overlap (`ex_quality_spec_revision_in_force`, instead of "one APPROVED"). The old revision stays APPROVED and in force until the new one starts | `test_rev1225_an_approved_standard_...`, race of two approvals |

REV-1227 is for the orchestrator (decision log).

**Limits that remain.** The database knows only the person a statement names (`created_by` / `updated_by`); a wrong name is not detected. That the approver
column equals `updated_by` is not enforced. For rejecting or revoking a permit the editors are excluded by the engine only.

**Consequence of REV-1222.** Goods inspected under a revision that has ended since cannot get a new permit that names it.

Results after the last edit of the code; `logs/`:
| Check | Outcome | Log |
|---|---|---|
| `ruff check .`, `ruff format --check .` from the repository root | PASS, 826 files | `01_ruff.log` |
| `mypy .` | PASS, 525 files | `02_mypy.log` |
| `makemigrations --check --dry-run`, `check` | PASS, no changes | `03_makemigrations_check.log` |
| `tools/secret_scan.py` | PASS, 0 findings | `04_secret_scan.log` |
| new schema, race, migration and contract tests | PASS, 89 passed | `05_pytest_phase08.log` |
| `test_schema`, PHASE_06 schema / races / matrix, integration events | PASS, 65 passed | `06_pytest_related.log` |
| head → `0057_phase06_count_entry_mark` → head | PASS, 0 lines; head equal, 0 of 41282 lines | `08_migrate_roundtrip.log` |
| `ops/db/roles_check.sh` | PASS, 307 passed, 0 failed | `09_roles_check.log` |
| `backend/scripts/db_roundtrip.sh` | PASS, ROUNDTRIP OK, schema diff empty | `10_db_roundtrip.log`, `roundtrip/` |
| mutation: 33 triggers (now with the step-column triggers), 4 lock removals | PASS, 37 of 37 detected | `11_mutation.log` |
| OpenAPI validation and collision check | PASS | `13_openapi_validate.log` |
| static contract tests | PASS, 119 passed | `12_pytest_contract_static.log` |

The first mutation run of the rework missed two: the step columns of a defect code (test added) and the row lock in `phase08_ncr_defect_guard`. The new
editor trigger takes the same lock before it, so one lock alone is not needed; the script now removes both together. The race test then had to use the
author of the case as the writer, because for any other writer the update of the case waits by itself.
Logs 06, 08 and 09 are from before the last changes, which touched only `test_phase08_schema.py` and `test_phase08_db_races.py`.
Database objects now: 19 tables, 20 `phase08_*` functions, 105 triggers, two exclusion constraints (§2 gives the first version).

## 12. Later changes of the schema, made with 08.4 (uncommitted, base 8c1ff2a)
Edited in place in the unmerged `0057_wa08a` / `0057_wa08b`. A database that applied the earlier version goes back to `0057_phase06_count_entry_mark` first.
Results: `reports/phase-08/step-4/REPORT.md` §5; the logs of this step stay as they were.
- **Materials** (employer card, 2026-12-23 04:32 UTC): `customer` is NULL for a material standard and compulsory for a product standard; one standard per
  material (`ck_quality_spec_customer_by_subject`, `uq_quality_spec_material_scope`).
- **REV-1241:** new function `phase08_grade_guard` with its trigger: A+, A, B, C are never retired, nor a grade that an approved standard uses, now or
  later. The approval of a standard share-locks its grades, so both cannot pass each other (race test).
- **REV-1240:** the permit guard also compares the product type of the serial and the period of the standard with the window of the permit.
- **DEC-019 Q6** (employer card, 2026-12-23 04:34 UTC): a permit for a lower grade becomes APPROVED only with the consent file and with approvals QA and
  COMMERCIAL of two different people; a second approval by the same person is refused. This closes the question of §9 about two capacities for this kind.
- Now 21 `phase08_*` functions and one trigger more than in §11 (106).
