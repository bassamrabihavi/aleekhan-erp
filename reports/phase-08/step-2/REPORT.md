# PHASE_08 step 08.2 — Database, independent part (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.2, partial scope
COMMIT SHA: df5bbc5; rework 1: bf895c9; matrix and integration: 2dc13b2; findings of REVIEW_INTEGRATION.md: PENDING (§15)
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

## 11. Rework after REVIEW.md (REV-1220 – REV-1226; bf895c9)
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

## 12. Later changes of the schema, made with 08.4 (on 8c1ff2a)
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

## 13. Permission matrix of the routed operations (N8-1 = DEC-143; committed with §14 in 2dc13b2)
**Decision:** N8-1, employer card, 2026-12-23 06:06 UTC: inspectors of materials and of products inspect, the quality manager decides, nobody decides on his own
inspection. This replaces "nothing is seeded, nobody can use it" of §1, §6 and §7 for the 58 routed operations.

**Built:** `0057_wa08d_quality_matrix` after `0057_wa08c`. Today `0803_phase08_matrix_v80`, matrix version 8.0, `DEC-143`.
- 28 permissions (10 with MFA, business approval and second person), 59 grants, new roles `qc_inspector` and `quality_manager`, no user assigned. The 13 permissions that only
  operations without a route use are listed as `LATER` in the file and are not seeded.
- Moved on to 8.0: `owner_admin`, `qa_inspector`, `commercial_manager` (from 6.0), `operator_terminal` (from 1.0). Earlier grants are unchanged.
- The reverse is refused (`PHASE08_MATRIX_ROLLBACK_REFUSED`) while one of the two new roles has an assignment, also an ended one. With 0 assignments it restores the exact
  rows of 0057. When a quality row exists, the matrix is reversed first and then file c refuses, as in PHASE_06.
- The six rule gates are unchanged. The owner's list of approvals is unchanged.

| Permission `quality.…` | Roles (own = own records only) |
|---|---|
| grade.read | owner_admin, qa_inspector, qc_inspector, quality_manager, commercial_manager |
| spec / sample_plan / defect / ncr `.read` | owner_admin, qa_inspector, qc_inspector, quality_manager |
| grade / spec / sample_plan `.manage` | qa_inspector |
| defect.manage; ncr.create, ncr.manage, capa.manage; capa.complete (own) | qa_inspector, qc_inspector |
| grade / spec / sample_plan / defect `.approve` (MFA) | quality_manager |
| defect_report.read | owner_admin, qa_inspector, qc_inspector, quality_manager, operator_terminal (own) |
| defect_report.create | qa_inspector, qc_inspector, operator_terminal (own) |
| defect_report.triage | quality_manager |
| ncr.approve_action, .verify, .close; capa.verify_effectiveness (MFA) | quality_manager |
| deviation.read | owner_admin, qc_inspector, quality_manager, commercial_manager |
| deviation.request | qc_inspector |
| deviation.approve (MFA) | quality_manager, commercial_manager |
| deviation.revoke (MFA) | quality_manager |

**Not settled by the answer or the handoff; the narrower right was taken** (11 cells, `PHASE_08_DISCOVERY.md` §10): who drafts standards (only the inspector of materials); no drafting by the
manager; triage only by the manager; no reads for engineering, production, planning and management; nothing for the line supervisor; no standards and no permit request for
commercial; no permit rights for the inspector of materials; no engineering or planning capacity; no completion of an action by an owner outside quality; the operator reads his own reports; the
owner reads everything in the matrix.

**To settle with PHASE_06, not changed:** v6.0 gives `qa.material_grade.set`, a business approval, to `qa_inspector` and plans `qa.material_hold.release` for him. After N8-1 the quality
manager decides on material.

**Other changes**
- Documents and planned contract only, nothing of it is built: source_kind RECEIPT_REVERSED, the notice of PHASE_09, return origin GRADE_ERROR with a third reference
  `graded_release_record_id`, permit quantity returned with our decision, the good part received with the original submission and disposition. All findings of DISCOVERY §4.2c are closed;
  two points stay open there (source_kind for the rework of a GRADE_ERROR; its pieces not received yet). Marked PROPOSED, because the agreement does not name it: a GRADE_ERROR gives permit quantity back
  like the other wrong entries.
- N8-3 recorded as ASKED (2026-12-23, about 06:25 UTC).
- `phase08_world.py`: the engine and API tests use a test-only role `syn_quality_all` on top of the product matrix. The matrix itself is tested in `test_phase08_matrix.py` with the product
  roles only.
- Version and role pins in 14 test files of PHASE_01 – 06 follow the new matrix; the golden event catalogue has the new migration head.
- `ops/db/roles_check.sh`: five probes for the matrix.

**Verification** (`reports/phase-08/step-2/logs/matrix/`)
| Check | Result | Log |
|---|---|---|
| ruff check and format, repository root | PASS (845 files) | 01_ruff.log |
| mypy | PASS (536 files) | 02_mypy.log |
| makemigrations --check, manage.py check | no changes, no issues | 03_makemigrations_check.log |
| all PHASE_08 tests, matrix, planned contract, event catalogue | 257 passed | 04_pytest_phase08.log |
| schema, migration, matrix and privacy tests of PHASE_01 – 06 | 472 passed | 05_pytest_earlier_phases.log |
| contract, route parity, IDOR, PHASE_06 flows, three race files | 6136 passed | 06_pytest_contracts.log |
| head → `0057_phase06_count_entry_mark` → head | 0 lines of schema difference; roles, permissions and grants equal to a fresh 0057, 0 lines | 07_migrate_roundtrip.log |
| roles_check.sh (runtime role) | 312 passed, 0 failed | 08_roles_check.log |
| mutation of the matrix and its guard | 12 of 12 detected | 09_mutation.log |
| secret scan | 0 findings | 10_secret_scan.log |

Not run: full suite (DEC-083), frontend, Playwright, backup drill and rollback rehearsal.

**At integration:** `PHASE_08_INTEGRATION_NOTES.md` §2 (labels and the places that name them) and §19 (texts for the registers).
**Open:** the 11 cells; who decides when the quality manager himself worked on a case; the PHASE_06 grants above; the two points of §4.2c.

## 14. Integration with PHASE_06 and PHASE_07 (part 1; commit 2dc13b2, merge of 168d950 into a807093)

**Numbers.** `0800_phase08_quality_core`, `0801_phase08_quality_core_guards`, `0802_phase08_rollback_guard`, `0803_phase08_matrix_v80`. The migration before them
(`0703_phase07_matrix_v70`) is named in one place, `dependencies` of 0800; the tests and `db_roundtrip.sh` read it from there.

**Conflicts (20 files).** Nothing was taken blindly from one side. A script compared every resolved file with both parents: only texts that this section replaces are gone.
| Files | How resolved |
|---|---|
| `engine/events.py`, golden event catalogue | union: 362 types of PHASE_07 and 407 of ours give 411, none of either side missing; head 0803; four texts changed for N8-3 and N8-6 |
| `models.py`, `test_schema.py`, `ruff.toml`, `grants.sql`, `roles_check.sh`, `engine_fixtures.py` | both blocks, PHASE_07 first, then PHASE_08 |
| `db_roundtrip.sh` | both rollback steps: first to the PHASE_07 head, then to 0059; both function families counted |
| `test_phase01_schema`, `test_api_phase02_integration_access`, `test_phase03_schema`, `test_phase03_step7_privacy`, `test_phase04_schema`, `test_phase05_schema`, `test_phase06_matrix` | role versions combined: 7.0 of PHASE_07, then 8.0 for the four roles that our matrix moves |
| `test_phase03/04/05/06_migrations` | head = 0803; the expected catalogue takes away 8.0 first, then 7.0 |

**Rule changes**
- **N8-1 = DEC-143**, matrix 8.0 on top of 7.0 (`qa_inspector`, `operator_terminal` 7.0 → 8.0; `owner_admin` 6.0, after the merge of 0060 6.1, `commercial_manager` 6.0 → 8.0).
- **Request of PHASE_06:** `qa.material_grade.set` moved from `qa_inspector` to `quality_manager`. `qa.material_hold.release` was WITHHELD in that commit; its recipient is
  `quality_manager`, who holds it since the merge of 0060 (§15, REV-1286). **Correction (REV-1284): the title of commit 2dc13b2 said so too early.** The inspector keeps reading and applying holds.
- **REV-1263:** both permit approvers read the permit and its consent file. `platform.document.read` / `.download`, cap S2, for `qc_inspector`, `quality_manager`, `commercial_manager`.
- **N8-3 decided** (DEC-145, card, 06:31 UTC): a sampling table is approved by a second person; without one the inspected quantity is the submitted quantity (`pure.least_inspected`; the database
  rule follows with the inspection table).
- **N8-6 decided** (DEC-147, card, 10:32 UTC): the five operations are open. New rule: at least one **corrective** action worked; a preventive one alone does not close a case. Checked at the
  verification and already at the plan approval (otherwise a case could get stuck), in the engine and in the database. The database now also refuses a verifier who did an action for its owner.
  Not decided and left open: number format (INTERIM), a waiting period (none is enforced), who verifies when the quality manager carried out the action (403 `VERIFIER_IS_ACTION_OWNER`).
- **REV-1260:** new column `quality_spec_revision.planned_effective_to` = the end that a person gave. When a scheduled successor is retired, the earlier revision gets this end back (or
  none), but not beyond the start of the next approved revision.
- **REV-1261:** tests for the five rules and the sampling plan list. **REV-1262:** documents and step-4 report say that N8-1 is answered.
- `quality_hold_state` uses `warehouse.reads.lot_quality_status`; an active hold wins over a status that says released. Its permission is `qa.material_hold.read`: `line_supervisor` and
  `operator_terminal` do not hold it (note for PHASE_07).

**Not asked for, please confirm**
1. `qa_inspector` also got document read and download (S2): since N8-6 every step of a case needs a file, and no inspector can upload one.
2. `quality_manager` also got `warehouse.stock.read` and `qa.material_hold.read`: without them he cannot open the lot or the hold that he decides on.
3. "Corrective" is taken literally (action kind CORRECTIVE).
4. A document above S2 cannot be opened by these roles; a consent file must not be classified higher.

**Tests of other phases that were edited**, besides the conflicts above
| File | Why |
|---|---|
| `phase06_world.py` | the withheld release goes to the recipient of matrix 8.0; persons `qm` and `both` instead of the second inspector |
| `test_api_phase06_flows.py`, `test_phase06_engine_services.py`, `test_phase06_engine_races.py` | releases and lot grades are done by the quality manager; the four-eyes case uses one person with both roles; new: an inspector gets 403 on a release |
| `test_phase06_matrix.py`, `test_api_phase06_contract.py` | holders of three permissions; `quality_manager` added to the role grid |
| `test_phase01_schema.py` | the document cells of the four roles, as was done for matrix 3.1 |
| `test_phase03_migrations.py` | the given and taken cells in the expected grants |
| `test_phase07_migrations.py`, `test_phase07_matrix.py` | our migrations stand on top: head, tables and versions |
| `frontend/`: `MaterialQaPage.tsx` (one refusal text), `e2e/phase06.spec.ts`, `e2e/phase06-helpers.ts` | the grade is set by the quality manager |

**Verification** (`reports/phase-08/step-2/logs/integration/`)
| Check | Result | Log |
|---|---|---|
| ruff check and format, repository root | PASS (900 files) | 01_ruff.log |
| mypy | PASS (576 files) | 02_mypy.log |
| makemigrations --check, manage.py check | no changes, no issues | 03_makemigrations_check.log |
| all PHASE_08 tests, planned contract, event catalogue | 262 passed | 04_pytest_phase08.log |
| schema, migration, matrix, privacy tests of PHASE_01 – 03 | 272 passed, **1 failed** (`test_seeded_grants_equal_the_approved_matrix_document`: the document cells) | 05a_pytest_phase01_03.log |
| that file after the correction | 31 passed | 05c_pytest_phase01_schema_after_fix.log |
| the same for PHASE_04 – 05 | 160 passed | 05b_pytest_phase04_05.log |
| PHASE_06 matrix, migrations, schema, engine, races, reads, API | 237 passed | 06a_pytest_phase06.log |
| all PHASE_07 tests | 639 passed | 06b_pytest_phase07.log |
| contracts, route parity, IDOR | 6033 passed | 07_pytest_contracts.log |
| head → 0703 → head and head → `0057_phase06_count_entry_mark` → head | 0 lines of difference in schema and in roles, permissions, grants, both targets | 08_migrate_roundtrip.log |
| `db_roundtrip.sh` (all partial rollbacks, zero, up again) | ROUNDTRIP OK | 08b_db_roundtrip.log |
| `roles_check.sh` | 373 passed, **2 failed** | 09_roles_check.log |
| mutation | 23 of 25 detected; the 2 missed ones after correcting one test and one selection: 2 of 2 | 10_mutation.log, 10b_mutation_second_run.log |
| secret scan | 0 findings | 11_secret_scan.log |

**The two failures of `roles_check.sh` are not ours:** the application role may delete rows of `warehouse_input_need` and `warehouse_input_signal` and change the second one (the triggers still refuse it);
the tables of 0058 are missing in `grants.sql` and in the probed lists. The merged commit 168d950 has the same gap. PHASE_06 closed it in its commit 8e328ce (06.7), which is not in
168d950. Not duplicated here, to avoid a second conflict.

**Not run:** full suite (DEC-083); Playwright (the edited spec QA-01 only passed type check and lint, on Node 22 in a scratch copy; the project asks for Node 24); PHASE_01 – 05 engine and flow
tests; backup drill and rollback rehearsal. PHASE_07 has a newer commit (bfa73f6) than the merged 168d950.

## 15. Findings of REVIEW_INTEGRATION.md (REV-1280 – REV-1286)
| Finding | Done | Test |
|---|---|---|
| REV-1280 | The general document rights of the four roles are gone. Files are read through the case or the permit (4 new read operations): read permission of the record, a link, CLEAN, S2 at most, download audited by the document service, any other file 404. `documents/service.py` is unchanged | `test_phase08_matrix.py` (rev1280, rev1263) |
| REV-1281 | Who opened, contained, analysed or edited the case, or owns or carried out one of its actions, may not check an effect, verify or close. Engine (`refuse_who_worked`) and database (`phase08_worked_on_case`) | engine, API and schema tests with one person in both roles |
| REV-1282 | An owner without `quality.capa.complete` is refused when he is named (`ACTION_OWNER_CANNOT_COMPLETE`). Whether people outside quality may own actions stays open | rev1282 |
| REV-1283 | The refusal says what to do: give the earlier revision an end, or retire the standard of the other level | rev1283 |
| REV-1284 | Texts of this report, REPORT.json, the gates and the PHASE_08 documents | - |
| REV-1285 | Two missing tests written (closing without a file in the engine; a planned end only on an APPROVED revision) | both |
| REV-1286 | First nothing changed (withheld). **Closed with the merge of 0060:** matrix 8.0 grants `qa.material_hold.release` to `quality_manager` alone. Whoever applied the hold still may not release it; a case that names a hold can now be closed | `test_phase08_matrix.py` (grid, `test_n86_…[True]`) |

**Gaps of REV-1280, for the orchestrator**
1. Only `document_controller` can create and upload documents. For a case or a permit he registers the file with the record as owner (`quality_ncr`, `quality_deviation_permit`); an inspector cannot upload.
2. At its creation a permit has no id yet: the consent file is attached afterwards with PATCH.
3. The source document of a standard and the files of a defect report have no such read operation; these roles can attach there only a file they may read or uploaded themselves.
4. `owner_admin` has the quality reads and therefore also reads the files of cases and permits.
5. Not covered by REV-1281: a person who only planned an action, without owning or doing it.

**Verification** (`reports/phase-08/step-2/logs/rework1280/`; every entry in REPORT.json, "rework1280"). PHASE_08 268 passed; PHASE_04-05 160; PHASE_07 788; contracts 6073; ruff, mypy, makemigrations and secret scan clean.
- PHASE_01-03: 1 failed. `test_seeded_grants_equal_the_approved_matrix_document` still expected the four document grants that REV-1280 removed. The block is deleted; 273 passed on the final tree (`step-2b/logs/05a`).
- PHASE_06: **3 failed**, all three also on a clean export of 31b1ca7 (`06c`), because DEC-015 and DEC-016 are APPROVED now. One was known; the other two are `test_every_phase06_operation_needs_session_and_a_matrix_v6_permission` and
  `test_contract_markers_equal_the_engine_rule_gates` in `test_api_phase06_contract.py`. They belong to PHASE_06 and were not edited.
- Round trip, `roles_check.sh` and mutation ran once, on the tree that also holds 08.2b: `reports/phase-08/step-2b/REPORT.md` §6.
