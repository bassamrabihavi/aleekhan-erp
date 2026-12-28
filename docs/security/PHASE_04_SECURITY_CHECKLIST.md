# PHASE_04 security checklist (step 04.7)

Baseline: `handoff/05_SECURITY/SECURITY_BASELINE_FA.md` (OWASP ASVS 5.0.0 as review reference - **not a claim of
certification**). PHASE_04 scope: material master (items, aliases, units and conversions), the Rahkaran item list
import (DEC-076, read-only), BOM per style revision with lineage and the multi-level aggregate (DEC-077, DEC-078),
waste rules (DEC-031: closed until approved), OPC operation graphs (DEC-010), time studies with observations,
corrections and exclusions (DEC-011, DEC-080, DEC-081), time standards and their publication, the technical package
release with BOM / OPC pins (DEC-075, DEC-082) and the read-only production sheet (DEC-079), the legacy BOM workbook
dry run with its column map (DEC-031 (a), 04.6); matrix v4.0 (DEC-074). No deployment server yet (DEC-045 A):
deployment items stay OPEN with their owner named, as in the PHASE_01 - PHASE_03 checklists.

Status values: **DONE** (evidence exists), **PARTIAL** (part done, rest named), **OPEN** (gap, listed in the
04.7 report), **CARRIED** (unchanged since `docs/security/PHASE_03_SECURITY_CHECKLIST.md`), **PROVISIONAL** (rests
on a DEC-068 default decision; a later employer answer wins), **N/A** (the surface does not exist in PHASE_04).

Evidence paths are repository files. `tests/` = `backend/platform_core/tests/`; `logs/` =
`reports/phase-04/step-7/logs/` (redacted; written by the 04.7 runs; `logs/ci/` = the `security` and `ops` stages
of `tools/ci_local.sh`). The test runs, counts and measured numbers are in the 04.7 report and its logs.

## 0. Threat analysis of the PHASE_04 surfaces (STRIDE, delta to `THREAT_MODEL_DELTA_00.6_00.7.md`)

| Surface | Threat | Control in place | Evidence | Residual |
|---|---|---|---|---|
| Time study, observer A vs observer B (TC04) | an observer records into, corrects or flags the observations of a study he is not listed on; an observer decides the exclusion of his own observation | object scope in the engine: only the study owner or a listed observer records (`OBSERVER_NOT_OF_STUDY`), the same check on correct / flag; the observer holds no review right (`ACCESS_DENIED` on the exclusion decision); the decision is the production manager's; DB CHECK: observations only while COLLECTING | `tests/test_phase04_step7_privacy.py::test_observer_b_never_writes_into_the_study_of_observer_a`; `tests/test_phase04_schema.py::test_observation_recorded_only_while_collecting_by_owner_or_listed_observer`; `tests/test_api_phase04_flows.py::test_time_study_observations_standards_and_policy_dec011_dec080` | - |
| Operator identity in observations (DEC-080 (b) APPROVED) | personal data of shop-floor workers collected without HR rules | no operator id / name / personnel column on observations (count only); no such property in any response | `tests/test_phase04_schema.py::test_inv_04_16_no_cost_price_or_salary_column_and_dec080_no_operator_identity`; `tests/test_phase04_step7_privacy.py::test_observer_b_never_writes_into_the_study_of_observer_a` (field check); `ops/backup/drill_verify_phase04.py` (no operator column after restore) | becomes a decision when HR rules exist (later phase) |
| Time standard publication | anyone but planning publishes a standard; approval without an approved method; an estimate used as a commitment | `engineering.time_standard.publish` held by `planning_manager` only (matrix v6.3, migration 0062, DEC-011 signed sheet item 5; was `production_manager` in v4.0; fresh MFA); `planning_officer` holds no approve / publish / review right; DEC-011 (signed 2026-12-24): a time policy is accepted only when it equals the signed sheet (no rating factor, median, 5 / 7 / 7 % allowance on basic time), a MEASURED standard needs 3 measurements of 3 operators, an ESTIMATE never replaces a MEASURED standard and never makes a FIRM commitment; a standard only from a CLOSED study, never starts APPROVED | `tests/test_phase04_step7_privacy.py::test_migrated_phase04_grants_equal_the_seed_constant` (threat rows), `::test_mfa_operations_need_a_fresh_step_up_over_http`; `tests/test_phase04_schema.py::test_standard_only_from_a_closed_study_never_starts_approved`, `::test_dec011_standard_approval_needs_an_approved_policy_and_separate_people`; `tests/test_phase04_dec011.py`; `tests/test_phase04_engine_services.py::test_time_policy_must_equal_the_signed_method_sheet` | - |
| Admin rights (DEC-003, DEC-074 (a) APPROVED) | the admin role used as a business approver, or reading confidential data | `owner_admin` holds exactly the six PHASE_04 business approvals the employer approved explicitly in DEC-074 (OA column; DB guard `ck_role_technical_no_business_approval` grows to exactly 19 pairs) and no observation, review, publish, sheet-issue, BOM / OPC manage right; maker != checker still applies to him (DB CHECKs + engine); `it_ops`, `security_auditor`, `employee` hold no PHASE_04 permission; PHASE_04 stores no cost, price, salary, wage, stock or supplier data at all | `tests/test_phase04_step7_privacy.py::test_migrated_phase04_grants_equal_the_seed_constant`, `::test_no_cost_price_salary_or_wage_column_in_phase04_tables`, `::test_no_cost_or_salary_property_and_no_export_in_phase04_responses`; `backend/platform_core/migrations/0042_dec074_matrix_v40.py` | - |
| Final log: raw observations, corrections, audit, decided column maps | deleting or rewriting the raw evidence a time standard rests on; erasing the audit trail | no DELETE operation for observations / corrections in the contract; DB triggers refuse delete / rewrite of raw observations and corrections (also for the schema owner) and update / delete / truncate of the audit table; corrections are a gapless chain; a decided column map is final (terminal trigger); DELETE revoked from the app role (04.7 adds `engineering_bom_import_column_map`, a 04.6 gap) | `tests/test_phase04_step7_privacy.py::test_contract_has_no_delete_for_observations_or_corrections`, `::test_raw_observations_corrections_and_audit_are_append_only_at_the_db`; `tests/test_phase04_schema.py::test_inv_04_11_observation_append_only_exclusion_and_corrections`; `ops/db/grants.sql`; `ops/db/roles_check.sh` (`logs/ci/12_ops.log` roles section, `logs/ci/roles/roles_check.json`) | - |
| Technical package release (DEC-075 APPROVED, DEC-082 (a) PROVISIONAL) | releasing without an approved BOM / OPC, a later BOM approval silently changing a released package or an issued production sheet | release refused without APPROVED BOM and OPC, with unknown waste, with an unpublished time value or by the package maker; release pins the BOM / OPC revisions (write-once DB guard); the production sheet uses the pinned revisions; a newer revision needs a new release | `tests/test_phase04_engine_services.py::test_release_refused_without_an_approved_bom`, `::test_release_refused_without_an_approved_opc`, `::test_release_refused_when_the_bom_waste_is_unknown`, `::test_release_refused_for_the_package_maker`, `::test_rev0431_release_pins_bom_opc_and_a_later_approval_does_not_reach_the_sheet`, `::test_rev0431_db_guard_pins_are_set_on_release_approved_and_write_once`, `::test_rev0431_db_guard_sheet_uses_the_pinned_revisions`; roles check (guard functions cannot be replaced or disabled by the app role) | DEC-082 is PROVISIONAL (section 7) |
| Rahkaran item list import (DEC-076 (a) APPROVED: console only) | path traversal / repository files, swapped file, macro execution, password leak, reading price / supplier / stock columns, overwriting items, writing to Rahkaran | file and layout JSON outside the repository (`PATH_INSIDE_REPOSITORY`), SHA-256 pinned (`VALIDATION_FAILED` on a mismatch), strict layout never guessed (`LAYOUT_INVALID`), disabled source refused (`SOURCE_DISABLED`), workbook opened read-only / data-only / without VBA or links, password only from `ALEEKHAN_SRC_PASSWORD`, only the layout's columns read, dry run first, idempotent apply, a renamed code becomes a dispute, never an overwrite; source direction `READ_ONLY` with DB CHECK (even the owner cannot set `READ_WRITE`); console prints counts only | `tests/test_phase04_integration.py::test_layout_is_strict_and_never_guessed`, `::test_file_guards_disabled_source_and_console_output_counts_only`, `::test_a_newer_file_never_merges_or_overwrites_and_disputes_a_renamed_code`, `::test_apply_failure_rolls_back_is_recorded_and_the_same_batch_applies_later`, `::test_two_concurrent_imports_with_the_same_codes_create_each_item_once`; `tests/test_phase04_step7_pii.py::test_raw_private_content_never_leaves_its_place`; roles check (owner refused `READ_WRITE`) | no browser upload (by decision) |
| Layout JSON of the Rahkaran export | the layout (column letters of the factory's real export) committed to the repository | the command refuses a layout path inside the repository; tests write the layout to a temporary directory only | `tests/test_phase04_integration.py::test_layout_is_strict_and_never_guessed` (`PATH_INSIDE_REPOSITORY`); `tests/test_phase04_step7_pii.py` (layout in a private-looking temp dir); secret scan `logs/ci/11_security.log` | the real layout lives with the operator on the work machine |
| Legacy BOM workbook dry run (DEC-031 (a), 04.6) | applying unreviewed legacy BOM data; a crashed run leaving the job RUNNING; cell values leaking into logs | upload allow-list + CLEAN scan, SHA-256 re-check of the stored bytes, workbook read without macros; rows staged, a column map PROPOSED, `applyBomImport` stays `RULE_NOT_APPROVED`; the map is decided by another person with fresh MFA and is final; one job run per attempt, transient errors retried, permanent ones FAIL the import with a stable code; **04.7**: the next run finishes stale RUNNING job runs `RUN_STALE`; monitoring reasons `BOM_DRY_RUN_STALE` / `BOM_DRY_RUN_RETRY_NEEDED`; ids and counts only in output | `tests/test_phase04_integration.py::test_bom_dry_run_stages_rows_proposes_a_map_and_apply_stays_closed`, `::test_column_map_decision_maker_checker_final_and_still_no_apply`, `::test_bom_dry_run_failures_retries_and_compensation`, `::test_bom_dry_run_console_prints_counts_only`; `tests/test_phase04_step7_ops.py` (5 monitoring tests) | no HTTP operation for the map decision yet (contract item of 04.6) |
| CSV / spreadsheet injection | formula injection through an export | **N/A**: PHASE_04 has no export operation and no csv / spreadsheet response media type | `tests/test_phase04_step7_privacy.py::test_no_cost_or_salary_property_and_no_export_in_phase04_responses`; `tests/test_api_phase04_contract.py::test_durations_stay_separate_no_money_field_and_no_export` | re-check when an export is added |
| OPC graph and BOM tree writes | cycles created by two concurrent edits, cross-revision edges, DoS by large trees | DB triggers refuse self loops, cycles and cross-revision edges, also for two concurrent edges; version conflict on concurrent dependency edits; perf budgets on large synthetic trees / graphs | `tests/test_phase04_schema.py::test_opc_01_self_loop_cycle_and_cross_revision_edges_are_refused`, `::test_opc_01_two_concurrent_edges_cannot_close_a_cycle`; `tests/test_phase04_engine_services.py::test_concurrent_dependency_edits_one_wins_the_other_gets_a_version_conflict`; `tests/test_perf_phase04.py` (`logs/perf_phase04.json`) | - |

## 1. Identity, authorization, approvals

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1.1 | Deny by default, every PHASE_04 operation x every seeded role, exactly per matrix v4.0 | DONE | `tests/test_api_phase04_contract.py::test_role_by_operation_grid_of_matrix_v4` (10 roles) + `tests/test_phase04_step7_privacy.py::test_every_other_role_gets_exactly_the_phase04_operations_the_matrix_grants` (the other 12 roles; 100 operations each: 403 `ACCESS_DENIED` without the grant, never 401 / `ACCESS_DENIED` / 5xx with it, responses validated against the contract); `::test_scope_every_role_and_every_phase04_operation`; engine grid `tests/test_phase04_privacy_grid.py` |
| 1.2 | Permission matrix approved and equal to the seed (v4.0, DEC-074 (a) APPROVED) | DONE | `docs/security/PERMISSION_MATRIX_DRAFT.md` section 12; `tests/test_phase04_step7_privacy.py::test_migrated_phase04_grants_equal_the_seed_constant` (22 roles x 25 permissions == `0042.GRANTS`); `tests/test_api_phase04_contract.py::test_seeded_phase04_permissions_equal_the_operations_and_mfa_flags`; `tests/test_phase04_schema.py::test_dec074_matrix_v40_is_seeded_as_approved` |
| 1.3 | Fresh MFA for the seven PHASE_04 business approvals (alias, unit conversion, BOM, OPC, time policy, standard approve, standard publish) | DONE | `tests/test_phase04_step7_privacy.py::test_every_mfa_operation_has_holders_and_the_contract_flag`, `::test_mfa_operations_need_a_fresh_step_up_over_http` (holder roles `engineering_approver`, `owner_admin`, `planning_manager`, `production_manager` -> 401 `MFA_REQUIRED`); `tests/test_api_phase04_contract.py::test_business_approvals_require_fresh_mfa_and_permissions_share_the_flag` |
| 1.4 | Maker-checker on every PHASE_04 approval (alias, conversion, BOM, OPC, standard, policy, column map, package release) | DONE | DB CHECKs + engine: `tests/test_phase04_schema.py::test_material_alias_one_approved_meaning_decided_by_another_user`, `::test_dec011_standard_approval_needs_an_approved_policy_and_separate_people`; `tests/test_phase04_engine_services.py::test_conversion_decider_is_never_the_proposer`, `::test_bom_sod_supersede_and_copy_lineage_dec078`, `::test_release_refused_for_the_package_maker`; `tests/test_phase04_integration.py::test_column_map_decision_maker_checker_final_and_still_no_apply` |
| 1.5 | Admin != business approval (DEC-003); owner decides directly only on the DEC-074 pairs | DONE | section 0 "Admin rights" |
| 1.6 | Per-record scope (BOLA / IDOR): unknown / out-of-scope ids answer 404; observer object scope | DONE | `tests/test_api_phase04_contract.py::test_unknown_record_read_is_404_never_500`, `::test_unknown_record_write_is_404_or_a_body_error_never_500`; `tests/test_api_phase04_flows.py::test_record_scope_outside_global_is_404_and_empty_lists`; section 0 "observer A vs B" |
| 1.7 | Rule gates stay closed whatever the grant (waste rule approval, operation template approval, time policy, legacy BOM apply, watched folders) | DONE | `tests/test_api_phase04_contract.py::test_closed_operations_answer_rule_not_approved_with_the_engine_reason`; `tests/test_phase04_engine_pure.py::test_closed_rules_are_rule_not_approved_with_their_decision`; `tests/test_api_phase04_flows.py::test_waste_rules_and_legacy_import_stay_closed_dec031` |
| 1.8 | Console commands: imports under the operator's own account; nothing approves from the console | DONE (CARRIED rule) | `import_rahkaran_items` / `bom_import_dry_run` write staging / evidence only; runbook `docs/ops/JOB_MONITORING.md` "Runbook: PHASE_04 commands" |
| 1.9 | Emergency (break-glass) access | OPEN (CARRIED, before production, DEC-054 A) | PHASE_02 checklist 1.11 |

## 2. Personal data, confidentiality, redaction

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 2.1 | Raw private content stays in its own columns; workbook password, file / layout paths, price / supplier / stock columns of the Rahkaran export, unmapped BOM cells never stored outside their evidence columns or printed | DONE | `tests/test_phase04_step7_pii.py::test_raw_private_content_never_leaves_its_place` (encrypted synthetic Rahkaran export with extra price / supplier / stock columns via the console, dry run + apply; a BOM workbook dry run with a marker in an unmapped cell; a time study; list reads; `job_status` / `outbox_status`; then every row of every public table, every log record and every console output: password / private directory / price / supplier / stock markers found nowhere; item names / codes only in staging rows and the material item, the BOM cell only in its staging row and the import's unmapped cells) |
| 2.2 | No cost / price / salary / wage data in PHASE_04 (tables and responses) | DONE | `tests/test_phase04_step7_privacy.py::test_no_cost_price_salary_or_wage_column_in_phase04_tables`, `::test_no_cost_or_salary_property_and_no_export_in_phase04_responses`; `tests/test_phase04_schema.py::test_inv_04_16_no_cost_price_or_salary_column_and_dec080_no_operator_identity` |
| 2.3 | No operator identity in time observations (DEC-080) | DONE | section 0 "Operator identity" |
| 2.4 | Outbox payloads S1 only (ids, statuses, counts); audit values without file names | DONE | `engine/events.py` PHASE_04 specs; `tests/golden/event_catalogue.golden.json`; same PII test (no marker in `platform_outbox_event` / `platform_audit_event`) |
| 2.5 | No real factory data in the repository (DEC-060 / DEC-046, R-38); private golden runs print counts and hashes only | DONE | synthetic only; `devtools/phase04_engine.py`, the PHASE_04 workbook builders write to temp dirs outside the repo; `tests/test_phase04_gate_b_golden.py` skips without `ALEEKHAN_PRIVATE_DIR` (never faked); secret scan `logs/ci/11_security.log`, `logs/ci/secret_scan.json` |
| 2.6 | HTTPS / TLS, CSP, encrypted backups | OPEN / PARTIAL (CARRIED) | PHASE_02 checklist 2.8 - staging server (DEC-042, DEC-045 A) |

## 3. Data integrity of PHASE_04 identifiers and evidence

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 3.1 | Material codes are text (never numeric); product codes stay 14-digit strings; no `code14` column added in PHASE_04 | DONE | `tests/test_phase04_schema.py::test_material_codes_are_text_and_no_code14_column_in_phase04`; `tests/test_api_phase04_contract.py::test_material_codes_are_text_and_product_codes_code14` |
| 3.2 | Quantities never floats; colours / units never added together; unknown values block (BOM-02) | DONE | `tests/test_phase04_engine_pure.py::test_quantities_are_never_floats`, `::test_bom02_colours_and_units_are_never_added_together`, `::test_bom02_unknown_values_block_the_aggregate_and_name_the_lines`; `tests/test_phase04_schema.py::test_phase04_every_fk_is_indexed_and_quantities_are_numeric` |
| 3.3 | BOM tree: one root, parent in the same revision, decided revisions frozen | DONE | `tests/test_phase04_schema.py::test_bom_02_one_root_parent_in_same_revision_parts_are_leaves`, `::test_inv_04_05_decided_bom_revision_and_its_children_are_frozen`; drill invariant (`ops/backup/drill_verify_phase04.py`) |
| 3.4 | OPC graph acyclic under concurrency | DONE | section 0 "OPC graph and BOM tree writes" |
| 3.5 | Append-only raw observations, corrections, audit; decided column maps final | DONE | section 0 "Final log" |
| 3.6 | Optimistic concurrency and idempotency on every PHASE_04 write; rate limits | DONE | `tests/test_api_phase04_contract.py::test_phase04_mutations_require_idempotency_and_if_match`, `::test_every_write_requires_an_idempotency_key`, `::test_every_versioned_write_requires_if_match`; `tests/test_api_phase04_flows.py::test_rate_limit_per_principal_on_phase04_endpoints` |
| 3.7 | Audit + outbox in the same unit of work for every PHASE_04 write; chain verifies | DONE | `tests/test_phase04_engine_services.py::test_every_phase04_catalogued_event_has_a_service_test`; `tests/test_phase04_step7_privacy.py::test_raw_observations_corrections_and_audit_are_append_only_at_the_db` (chain verifies); `ops/backup/drill.sh` (audit hash chain after restore, `logs/ci/12_ops.log` drill section) |

## 4. Import safety

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 4.1 | Rahkaran export: pinned by SHA-256, path and layout outside the repository, strict layout, macros never run, password from the environment only | DONE | section 0 "Rahkaran item list import" and "Layout JSON" |
| 4.2 | Never overwrite; re-import idempotent; whole apply or nothing; dry run keeps nothing; concurrent imports create each item once | DONE | `tests/test_phase04_integration.py::test_item_list_dry_run_then_apply_staging_conflicts_freshness_and_idempotency`, `::test_a_newer_file_never_merges_or_overwrites_and_disputes_a_renamed_code`, `::test_apply_failure_rolls_back_is_recorded_and_the_same_batch_applies_later`, `::test_two_concurrent_imports_with_the_same_codes_create_each_item_once` |
| 4.3 | Rahkaran stays read-only (no write-back without an ADR) | DONE | source direction `READ_ONLY` + `ck_integration_source_read_only` (the app role cannot drop it, the owner cannot set `READ_WRITE`: `ops/db/roles_check.sh`, `logs/ci/12_ops.log`); `ops/backup/drill_verify_phase04.py` |
| 4.4 | Legacy BOM: dry run only, apply closed (DEC-031 (a)) | DONE | section 0 "Legacy BOM workbook dry run"; drill invariant "legacy BOM never applied" |
| 4.5 | Gate B golden (BOM <-> DXF reconciliation) on private sources prints counts / hashes only | DONE (synthetic) / OPEN (private evidence on the work machine) | `tests/test_phase04_gate_b_golden.py` (skipped without `ALEEKHAN_PRIVATE_DIR`, never faked); `tests/test_phase04_integration.py::test_gate_b_extract_is_checked_strictly_and_feeds_the_comparator` |

## 5. Application / supply chain

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 5.1 | SQL injection / XSS / CSRF | DONE (CARRIED) | ORM + parameterised SQL, ruff `S` (`logs/ruff.log`); React escaping; session auth with CSRF |
| 5.2 | SCA / dependency scan | DONE | `pip-audit` runtime lock: no known vulnerabilities (`logs/ci/pip_audit_runtime.json`, `logs/ci/11_security.log`); `npm audit --omit=dev`: 0 vulnerabilities (same log); runtime lock matches the venv (19 packages). Dev/QA venv: pip 24.0 findings are informational (tooling, not shipped) |
| 5.3 | Repository rule: only versions released >= 14 days before the pin date | DONE (CARRIED) | no runtime dependency changed in PHASE_04; `tools/lock_runtime.py --check` (`logs/ci/11_security.log`) |
| 5.4 | Secret scan (tree + history) | DONE | `tools/secret_scan.py --history` -> findings 0 (2773 text files, 352 commits, 1 allow-listed test literal; `logs/ci/11_security.log`, `logs/ci/secret_scan.json`) |
| 5.5 | Artifact signing, container image scan | OPEN / N/A (CARRIED) | release pipeline with the staging server |

## 6. Operations

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 6.1 | Least-privilege DB role covers the PHASE_04 tables, the 0042-0045 objects and the PHASE_04 runtime | DONE | `ops/db/roles_check.sh` PHASE_04 sections (`logs/ci/12_ops.log` roles section: passed 180, failed 0; `logs/ci/roles/roles_check.json`); `docs/ops/DB_ROLES.md` |
| 6.2 | Backup + restore drill incl. PHASE_04 tables, invariants and counts before / after | DONE (local, synthetic) | `ops/backup/drill.sh` + `drill_seed.py` (`seed_phase04`) + `drill_verify_phase04.py`; `logs/ci/12_ops.log` (drill section), `logs/ci/drill/phase04_before.json` / `phase04_after.json`; `docs/ops/BACKUP_RESTORE.md` section 9 |
| 6.3 | Rollback rehearsal of 0039-0045 on populated DBs (refusal by design, consistent state, forward again) | DONE | `ops/backup/rollback_rehearsal.sh` scenarios G and H (`logs/ci/12_ops.log` rehearsal section, `logs/ci/rollback/rehearsal_report.json`, `logs/ci/rollback/phase04_G.json`, `logs/ci/rollback/phase04_H_forward.json`); pytest twins in `tests/test_phase04_migrations.py`; `docs/ops/ROLLBACK.md` section 3d |
| 6.4 | Job monitoring of the BOM dry run and the Rahkaran import | DONE (commands) / OPEN (scheduler, worker isolation; CARRIED) | `ops.monitoring.bom_dry_run_health` in `outbox_status` / `job_status` (reasons `BOM_DRY_RUN_STALE`, `BOM_DRY_RUN_RETRY_NEEDED`); Rahkaran apply failures as `IMPORT_APPLY_FAILED`; `tests/test_phase04_step7_ops.py`; runbook `docs/ops/JOB_MONITORING.md` "04.7 additions" |
| 6.5 | Performance evidence (TECHNICAL DEFAULT budgets, not SLA) | DONE (evidence) | `tests/test_perf_phase04.py` (BOM aggregate / validation / lines on 521 nodes and 1000 lines, OPC validation on 300 operations / 580 edges, material list / search on 5000 items, observation list on 2000, Rahkaran import of 5000 rows); `logs/perf_phase04.json`, `logs/perf_phase04.log` |
| 6.6 | Test isolation: tests re-create the migration seed rows they need (no dependence on test order with `--reuse-db`) | DONE | `backend/platform_core/devtools/engine_fixtures.py::ensure_migration_seeds`; `tests/test_phase04_step7_ops.py::test_ensure_migration_seeds_recreates_the_seeds_after_a_flush`; `logs/pytest_reuse_db_after_flush.log` |
| 6.7 | RPO / RTO on staging | PARTIAL (CARRIED) | DEC-004 (1 h / 4 h); only the small synthetic drill is measured locally |

## 7. Decisions resting on a DEC-068 default and open questions

PROVISIONAL (DEC-068 default; `control/decisions/DECISION_LOG.csv`). Each must be listed in the PHASE_04 Gate
packet; a later employer answer wins (rework):

| Decision | Applied option | Security / ops effect |
|---|---|---|
| DEC-081 | exclusion request / decision refused after the study is CLOSED (`STUDY_CLOSED`) | the raw log of a closed study cannot be reshaped |
| DEC-082 | a released package pins BOM / OPC; a newer revision needs a new release (0044) | section 0 "Technical package release" |

DEC-010, DEC-011, DEC-031 and DEC-074 - DEC-080 were confirmed by the employer on 2026-12-17 (APPROVED).
Open items carried to the Gate: no HTTP operation for the column-map decision (engine entry point only, contract
item of 04.6); the Gate B private golden evidence (4.5) needs the work machine.

## 8. Gate evidence pack (SECURITY_BASELINE 5)

RBAC / ABAC: 1.1-1.8 | PII / redaction: 2.1-2.5 | threat analysis: section 0 | secret scan: 5.4 | SCA: 5.2, 5.3 |
import safety: 4.1-4.5 | identifiers / evidence: 3.1-3.7 | DB roles: 6.1 | backup / rollback: 6.2, 6.3 |
monitoring: 6.4 | perf: 6.5 | sample redacted logs: `logs/`.

Known open items: 1.9 break-glass, 2.6 TLS / CSP / encrypted backups, 5.5 artifact signing, 6.4 scheduler and
worker-level isolation, 6.7 RPO/RTO on staging (all CARRIED); 4.5 private Gate B evidence; the PROVISIONAL
decisions of section 7. No P0/P1 identified by the implementer; the reviewer decides.

## Sign-off (each row is filled only from the signer's own statement at the Gate; the orchestrator records it)

| Role | Name | Decision (accept / reject / accept with conditions) | Date | Signature |
|---|---|---|---|---|
| Employer (کارفرما) | | | | |
| Security reviewer / auditor | | | | |
| IT (operations) | | | | |
