# PHASE_06 security checklist (step 06.7)

Baseline: `handoff/05_SECURITY/SECURITY_BASELINE_FA.md` (OWASP ASVS 5.0.0 as review reference - **not a claim of
certification**). PHASE_06 scope: storage locations, material lots with quality status and QA holds, the stock
ledger and balances, moves, reversals, blind cycle counts and the unlotted opening (DEC-095 (c)), separations,
reservations, issues, returns and GAP cases (gated by their open decisions), supply requisitions / orders / ETA
history, the Rahkaran stock workbook import (import profiles with four-eyes mapping revisions, raw cells, staging,
snapshots, reconciliation findings; Rahkaran read-only, ADR-001), the 06.6 warehouse input consumer with its input
need queue; matrix v6.0 (DEC-094 APPROVED). No deployment server yet (DEC-045 A): deployment items stay OPEN with
their owner named, as in the PHASE_01 - PHASE_05 checklists.

Status values: **DONE** (evidence exists), **PARTIAL** (part done, rest named), **OPEN** (gap, listed in the
06.7 report), **CARRIED** (unchanged since `docs/security/PHASE_05_SECURITY_CHECKLIST.md`), **PROVISIONAL** (rests
on a DEC-068 default decision; a later employer answer wins), **REVIEW** (a recorded technical assessment the
auditor confirms or rejects at the Gate), **GATED** (the operation exists and answers `RULE_NOT_APPROVED` until its
decision is taken), **N/A** (the surface does not exist in PHASE_06).

Evidence paths are repository files. `tests/` = `backend/platform_core/tests/`; `logs/` =
`reports/phase-06/step-7/logs/` (redacted; written by the 06.7 runs; `logs/ci/` = the `security` and `ops` stages
of `tools/ci_local.sh`). The test runs, counts and measured numbers are in the 06.7 report and its logs.

## 0. Threat analysis of the PHASE_06 surfaces (STRIDE, delta to `THREAT_MODEL_DELTA_00.6_00.7.md`)

| Surface | Threat | Control in place | Evidence | Residual |
|---|---|---|---|---|
| Workbook import DoS | a huge / crafted workbook ties up a web worker or the database | the file is a CLEAN quarantined document revision (SEC-03) bounded by `document_upload_max_bytes` (DEC-053) and `MAX_FILE_BYTES` 50 MiB; SHA-256 must equal `expected_sha256`; `openpyxl` read-only, `keep_vba=False`, `keep_links=False`, formulas never evaluated; at most `MAX_ROWS_PER_BATCH` staging rows; one batch per file hash; per-principal rate limit; **06.7**: 5 000-row synthetic workbook measured end to end | `tests/test_phase06_engine_services.py::test_import_refuses_unmapped_headers_missing_sheet_and_unreadable_files_writing_nothing`; `tests/test_api_phase06_flows.py::test_rate_limit_and_request_id_on_a_phase06_read`; `tests/test_perf_phase06.py::test_perf_phase06_large_workbook_import` (`logs/perf_phase06.json`) | no explicit cap on the uncompressed size / cell count before the cells are held in memory (proposal below) |
| Sensitive workbook column (DEC-103 (a), INV-06-12) | the price column of the Rahkaran workbook stored, staged, logged or returned | columns mapped `IGNORED_SENSITIVE` are never stored as raw cells nor staged; no price / cost / tax / value / salary / contact column in any PHASE_06 table; event payloads carry ids / statuses only | `tests/test_phase06_step7_privacy.py::test_raw_cells_only_for_raw_readers_and_the_price_column_is_never_stored` (sentinel value searched in every public table, every response and every log record); `tests/test_phase06_engine_services.py::test_synthetic_golden_import_keeps_raw_cells_and_formulas_and_never_the_price`, `::test_no_phase06_event_payload_carries_a_quantity_code_name_or_price`; `tests/test_phase06_schema.py::test_inv_06_12_no_price_cost_tax_value_salary_or_contact_column`; drill invariant `raw_cells_kept_and_the_sensitive_column_never_stored` | - |
| Rahkaran write-back (ADR-001) | the platform writes to Rahkaran or treats Rahkaran figures as warehouse postings | Rahkaran sources are READ_ONLY; the import writes only `integration_*` / `platform_import_*` rows and a STAGED snapshot; snapshot accounting is gated by DEC-016; reconciliation lists differences and never adjusts; only the warehouse posts receipts | `tests/test_api_phase06_contract.py::test_only_warehouse_posts_receipts_and_rahkaran_stays_read_only`; `tests/test_phase06_engine_services.py::test_reconciliation_lists_differences_only_and_never_adjusts`; `tests/test_phase06_integration.py::test_import_raises_snapshot_conflicts_once_and_the_gates_stay_closed`; drill invariant `rahkaran_stock_source_read_only` | - |
| Four-eyes / SoD | one person maps and approves an import profile revision, counts and approves a count, uploads and accounts a snapshot, holds and releases a lot | DB CHECKs + engine refusals (`APPROVER_IS_MAKER`, `SELF_APPROVAL_FORBIDDEN`, `COUNT_APPROVER_IS_COUNTER`); a count approver must have counted nothing; matrix v6.0 SoD pairs; **06.7**: proven over HTTP for one person holding both duties | `tests/test_phase06_step7_privacy.py::test_one_person_with_both_duties_never_approves_his_own_profile_revision_or_count`; `tests/test_phase06_engine_services.py::test_profile_revisions_reject_and_retire_with_four_eyes`, `::test_count_approver_counter_maker_and_stale_count`, `::test_uploader_never_accounts_his_snapshot`, `::test_qa_release_is_four_eyes_and_reject_lot_rejects_every_hold`; `tests/test_phase06_schema.py::test_import_profile_revision_maker_checker_one_approved_and_current_is_approved`, `::test_count_adjustment_needs_an_approved_count_whose_approver_counted_nothing`; `tests/test_phase06_matrix.py::test_separation_of_duty_pairs_hold_in_the_section_14_cells_and_the_grants`; drill invariant `profile_revisions_and_counts_decided_by_another_person` | - |
| Fresh MFA | an approval done with a stolen session | every MFA-flagged v6.0 permission answers 401 `MFA_REQUIRED` without a fresh step-up; holders `owner_admin`, `qa_inspector`, `warehouse_manager` | `tests/test_phase06_step7_privacy.py::test_every_mfa_operation_has_holders_and_the_contract_flag`, `::test_mfa_operations_need_a_fresh_step_up_over_http`; `tests/test_api_phase06_contract.py::test_business_approvals_require_fresh_mfa_and_permissions_share_the_flag`; `tests/test_api_phase06_flows.py::test_quality_hold_release_needs_another_inspector_with_fresh_mfa` | - |
| WITHHELD permissions (DEC-094; v6.1 / v6.2 in 06.8) | `qa.material_hold.release`, `supply.requirement.run` used before their owner / operation exists (`warehouse.issue.post` / `warehouse.opening.post`: granted by matrix v6.1, 0060, after DEC-015 (a) was APPROVED; `warehouse.receipt.post`: granted by matrix v6.2, 0061, after DEC-017 (b) was APPROVED) | granted to nobody (0054, kept by 0060 / 0061: the requirement run's only operation is PLANNED; QA release per DEC-143 for the PHASE_08 `quality_manager` role); the operations answer 403 to every role of their matrix cell; a gate whose registry line is removed closes again (`RULE_NOT_APPROVED`) | `tests/test_phase06_step7_privacy.py::test_withheld_operations_are_refused_to_every_role_of_their_cell`; `tests/test_phase06_matrix.py::test_withheld_permissions_are_exactly_those_whose_every_operation_is_blocked_by_an_open_decision`; `tests/test_phase06_engine_services.py::test_every_gated_operation_answers_rule_not_approved_and_writes_nothing`; drill invariant `matrix_v60_withheld_granted_to_nobody` | - |
| Blind count | the counter sees the system figure and copies it | expected quantity and variance are returned only to holders of `warehouse.count.approve` (`owner_admin`, `warehouse_manager`); the counter sees counted figures only | `tests/test_phase06_step7_privacy.py::test_blind_count_figures_only_for_the_count_approvers`; `tests/test_api_phase06_flows.py::test_blind_cycle_count_is_approved_by_a_manager_with_fresh_mfa` | - |
| Raw cells / formula text (DEC-101) | workbook content beyond the mapped fields read by any warehouse role | raw cells (value, type, formula text) only for `integration.raw_cell.read` (`owner_admin`, `warehouse_manager`, `data_integration_officer`); page size at most 100 | `tests/test_phase06_step7_privacy.py::test_raw_cells_only_for_raw_readers_and_the_price_column_is_never_stored`; `tests/test_api_phase06_contract.py::test_raw_cells_bounds_and_stale_banner_fields` | DEC-101 still listed open by `status.py brief` (raw cell storage follows option (a) of the 06.3 report) |
| Stock integrity | negative stock, double count, a balance changed outside the ledger, a held lot reserved / issued | append-only ledger; balances only through the 0052 triggers; per-material stock lock; idempotent postings; holds suspend reservations | `tests/test_phase06_schema.py::test_inv_06_02_balances_are_the_exact_sum_of_random_postings`, `::test_gate_c_negative_stock_is_refused_on_move_and_count_out_and_nothing_changes`, `::test_wh03_held_or_quarantined_lot_is_never_reserved_or_issued_and_a_hold_suspends_first`; `tests/test_phase06_db_races.py`; `tests/test_phase06_engine_races.py`; drill invariants `lot_balances_equal_the_ledger`, `no_negative_stock_and_no_reservation_beyond_stock` | - |
| Warehouse input consumer and import failures (06.6, REV-0661) | a lost upstream event silently leaves stale separations / requirements; a failed import is forgotten because its record rolled back with the 503 | consumer writes only warehouse input tables (append-only signals, lifecycle-guarded needs); a dead letter records a lost input and raises a need; **06.7 REV-0661**: the give-up record (FAILED audit + `platform.integration.import_failed`) is written after the request transaction rolled back, so a 503 leaves exactly one committed failure row; **REV-0662**: no 40001 retry inside an outer transaction; **06.7**: `job_status` `warehouse_inputs` block with `WAREHOUSE_INPUT_LOST`, `WAREHOUSE_INPUT_BACKLOG`, `RAHKARAN_IMPORT_FAILED` | `tests/test_phase06_step7_ops.py::test_http_503_leaves_exactly_one_committed_import_failure_and_the_queue_shows_it`, `::test_a_nested_permanent_failure_is_recorded_once_after_the_rollback`, `::test_a_serialization_failure_is_not_retried_inside_an_outer_transaction`, `::test_warehouse_inputs_block_reports_retries_dead_letters_and_lost_inputs`, `::test_warehouse_inputs_health_counts_on_the_given_database`; `tests/test_phase06_integration.py::test_dead_letter_records_the_lost_input_raises_a_global_need_and_a_replay_restores_freshness`, `::test_db_guards_append_only_signal_frozen_needs_target_and_one_open_need` | a successful retry leaves no record (only give-ups are visible) |
| Admin rights (DEC-003) | the admin role used as warehouse / QA / supply operator | `owner_admin` decides exactly the PHASE_06 approvals of the OA column (five in v6.0, + the opening balance in v6.1 = six) and posts no receipt / move / issue; `it_ops`, `security_auditor`, `employee` hold no PHASE_06 permission | `tests/test_phase06_matrix.py::test_owner_decides_exactly_the_six_phase06_approvals_and_no_other_technical_role_can`; `tests/test_phase06_step7_privacy.py::test_migrated_phase06_grants_and_flags_equal_the_seed_constant` | - |
| CSV / spreadsheet injection | formula injection through an export | **N/A**: PHASE_06 has no export operation; imported formula text is stored as text and never evaluated | `tests/test_phase06_engine_services.py::test_synthetic_golden_import_keeps_raw_cells_and_formulas_and_never_the_price` | re-check when an export is added |

Proposal (not implemented, needs an owner): a bound on the cell count / uncompressed size of an import workbook
(e.g. a `MAX_CELLS` refusal before the cells are held in memory). Today the file size limit, the row cap, the
role list (DIO, WHM, OA) and the rate limit bound the work; 5 000 rows took about 16 s locally (06.7 report).

Not found (reported, not implemented): a field rule that hides material labels from warehouse roles. Matrix v6.0
(section 14) and the contract contain no such rule; warehouse roles need the material label to work. If the
employer wants one, it is a new decision; the field-level rules that exist are blind count figures, raw cells /
formula text and the sensitive column (rows above).

## 1. Identity, authorization, approvals

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1.1 | Deny by default, every PHASE_06 operation x every seeded role, exactly per matrix v6.0 | DONE | `tests/test_api_phase06_contract.py::test_role_by_operation_grid_of_matrix_v6` (12 roles incl. the five v6.0 roles) + `tests/test_phase06_step7_privacy.py::test_every_other_role_is_refused_every_phase06_operation` (the other 18 seeded roles; every operation answers 403); `::test_scope_every_role_and_every_phase06_operation` |
| 1.2 | Route parity: every implemented contract operation is routed with its permission, and no PHASE_06 route / method exists outside the contract | DONE | `tests/test_api_phase06_contract.py::test_every_phase06_operation_is_routed_with_its_contract_permission`; `tests/test_phase06_step7_privacy.py::test_every_routed_phase06_path_and_method_is_an_implemented_contract_operation` |
| 1.3 | Permission matrix equal to the seed (v6.0, DEC-094 APPROVED) | DONE | `docs/security/PERMISSION_MATRIX_DRAFT.md` section 14; `tests/test_phase06_step7_privacy.py::test_the_five_v60_roles_hold_exactly_their_section_14_column`, `::test_migrated_phase06_grants_and_flags_equal_the_seed_constant`; `tests/test_phase06_matrix.py::test_migrated_v60_rows_roles_and_grants_equal_the_seed_constants` |
| 1.4 | Fresh MFA for the MFA-flagged approvals | DONE | section 0 "Fresh MFA" |
| 1.5 | Maker-checker on profile revisions, counts, snapshot accounting, QA release, lot grade, requisitions | DONE | section 0 "Four-eyes / SoD"; `tests/test_phase06_engine_services.py::test_lot_grade_is_set_by_another_person_than_the_lot_creator`; `tests/test_phase06_schema.py::test_supply_requisition_maker_checker_order_line_eta_history_and_received_view` |
| 1.6 | WITHHELD permissions granted to nobody and refused | DONE | section 0 "WITHHELD permissions" |
| 1.7 | Admin != business approval (DEC-003) | DONE | section 0 "Admin rights" |
| 1.8 | Per-record scope (BOLA / IDOR): unknown ids answer 404, never 500 | DONE | `tests/test_api_phase06_contract.py::test_unknown_record_read_is_404_never_500`, `::test_unknown_record_write_is_404_or_a_body_error_never_500`; `tests/test_api_phase06_flows.py::test_unknown_lot_is_404_and_requirement_run_404` |
| 1.9 | Rule gates stay closed whatever the grant (DEC-016, DEC-017, DEC-096 - DEC-098, DEC-106 ...) | GATED | `tests/test_phase06_engine_services.py::test_every_gated_operation_answers_rule_not_approved_and_writes_nothing`, `::test_r1_every_packet_blocked_operation_is_refused_by_its_own_decision_writing_nothing`, `::test_r1_packet_and_contract_pending_p0_decisions_are_all_gated` |
| 1.10 | Emergency (break-glass) access | OPEN (CARRIED, before production, DEC-054 A) | PHASE_02 checklist 1.11 |

## 2. Personal data, confidentiality, redaction

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 2.1 | Sensitive workbook column never stored / staged / logged / returned | DONE | section 0 "Sensitive workbook column" |
| 2.2 | Field-level privacy: blind count figures, raw cells / formula text | DONE | section 0 "Blind count", "Raw cells" |
| 2.3 | No money / price / salary / contact column or response property | DONE | `tests/test_phase06_schema.py::test_inv_06_12_no_price_cost_tax_value_salary_or_contact_column`; `tests/test_api_phase06_contract.py::test_no_money_field_and_quantities_are_text_with_a_unit` |
| 2.4 | Outbox payloads S1 only (ids, statuses); job monitoring prints counts / ages / codes only | DONE | `tests/test_phase06_engine_services.py::test_no_phase06_event_payload_carries_a_quantity_code_name_or_price`; `tests/test_phase06_integration.py::test_phase06_events_with_downstream_delivery_are_catalogued_s1_and_acknowledged_today`; `tests/test_phase06_step7_ops.py::test_warehouse_inputs_block_reports_retries_dead_letters_and_lost_inputs` (no id / hash in the output); the import give-up is logged with codes only |
| 2.5 | No real factory data in the repository (DEC-060 / DEC-046): every material, lot, location, workbook and quantity is synthetic | DONE | `tests/phase06_world.py`, `devtools/phase06_engine.py` (year 2030, labelled synthetic), `tests/test_perf_phase06.py` (generated workbook); secret scan `logs/ci/11_security.log` |
| 2.6 | HTTPS / TLS, CSP, encrypted backups | OPEN / PARTIAL (CARRIED) | PHASE_02 checklist 2.8 - staging server (DEC-042, DEC-045 A) |

## 3. Data integrity of PHASE_06

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 3.1 | Balances = ledger; no negative stock; no double reservation / issue | DONE | section 0 "Stock integrity" |
| 3.2 | One snapshot per Rahkaran batch, accounted by another person, never older (WH-01) | DONE / GATED (accounting DEC-016) | `tests/test_phase06_schema.py::test_wh01_one_snapshot_per_rahkaran_batch_accounted_by_another_person_never_older`; `tests/test_phase06_engine_services.py::test_snapshot_accounting_is_gated_dated_four_eyes_and_never_older`; drill invariant `one_rahkaran_batch_per_file_and_snapshots_of_validated_batches` |
| 3.3 | Raw cells kept exactly and immutable (WH-05) | DONE | `tests/test_phase06_schema.py::test_wh05_raw_cells_keep_value_type_and_formula_exactly_and_never_change` |
| 3.4 | GAP closes only by warehouse receipts (WH-04); only the warehouse manager cancels, with a reason (DEC-098 (a), matrix v6.2 `warehouse.gap.cancel`) | DONE | `tests/test_phase06_schema.py::test_wh04_gap_falls_only_by_warehouse_receipts_and_closes_at_zero`; `tests/test_phase06_engine_services.py::test_gap_closes_only_by_receipts_and_is_never_reopened`; `tests/test_api_phase06_flows.py::test_reserve_is_gated_and_a_gap_can_be_raised_but_not_closed`; `tests/test_phase06_matrix.py::test_migrated_v62_gap_cancel_row_and_grant` |
| 3.5 | Unlotted opening once, replaced by group counts only, never serving a graded line (DEC-095 (c)) | DONE | `tests/test_phase06_engine_services.py::test_dec095c_unlotted_opening_from_the_accounted_snapshot_once`, `::test_dec095c_unlotted_lot_never_serves_a_graded_line`, `::test_rev0641_a_movement_after_the_count_makes_the_wave_stale_writing_nothing` |
| 3.6 | Optimistic concurrency and idempotency on every PHASE_06 write; rate limits | DONE | `tests/test_api_phase06_contract.py::test_every_write_requires_an_idempotency_key`, `::test_every_versioned_write_requires_if_match`; `tests/test_api_phase06_flows.py::test_rate_limit_and_request_id_on_a_phase06_read` |
| 3.7 | Audit + outbox in the same unit of work for every PHASE_06 write; failure records survive the HTTP rollback (REV-0661) | DONE | `tests/test_phase06_engine_services.py::test_every_catalogued_phase06_event_is_asserted_in_this_file`; `tests/test_phase06_step7_ops.py::test_http_503_leaves_exactly_one_committed_import_failure_and_the_queue_shows_it`; drill: audit hash chain verifies after restore |

## 4. Import safety

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 4.1 | Only CLEAN quarantined files, hash pinned, no macro / link / formula evaluation | DONE | section 0 "Workbook import DoS"; `integration/phase06_import.py` (`read_sheet`) |
| 4.2 | Mapping revision approved by another person before any import (`PROFILE_NOT_APPROVED`) | DONE | `tests/test_phase06_engine_services.py::test_profile_revisions_reject_and_retire_with_four_eyes`; `tests/test_phase06_schema.py::test_import_profile_revision_decision_changes_only_the_decision` |
| 4.3 | Unmapped headers, missing sheet, unreadable file refused writing nothing | DONE | `tests/test_phase06_engine_services.py::test_import_refuses_unmapped_headers_missing_sheet_and_unreadable_files_writing_nothing` |
| 4.4 | Transient failures retried with bounded backoff, the give-up recorded once and visible | DONE | `tests/test_phase06_integration.py::test_import_retries_transient_failures_with_backoff_and_records_the_give_up`; section 0 "Warehouse input consumer and import failures" |
| 4.5 | Cell-count / uncompressed-size bound | OPEN (proposal, section 0) | - |

## 5. Application / supply chain

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 5.1 | SQL injection / XSS / CSRF | DONE (CARRIED) | ORM + parameterised SQL, ruff `S` (`logs/ruff.log`); React escaping; session auth with CSRF |
| 5.2 | SCA / dependency scan (incl. openpyxl for the workbook import) | see the 06.7 report | `pip-audit` runtime lock (`logs/ci/pip_audit_runtime.json`, `logs/ci/11_security.log`); `npm audit --omit=dev` (same log) |
| 5.3 | Licences of the shipped dependencies | DONE / REVIEW (CARRIED) | `tools/licence_check.py` + `tools/licence_policy.json` (`logs/ci/licences.json`, `logs/ci/11_security.log`); **REVIEW**: psycopg / psycopg-binary LGPL-3.0-only (assessment in the policy file for the auditor) |
| 5.4 | Repository rule: only versions released >= 14 days before the pin date | DONE (CARRIED) | `tools/lock_runtime.py --check` (`logs/ci/11_security.log`) |
| 5.5 | Secret scan (tree + history) | DONE | `tools/secret_scan.py --history` (`logs/ci/11_security.log`, `logs/ci/secret_scan.json`) |
| 5.6 | Artifact signing, container image scan | OPEN / N/A (CARRIED) | release pipeline with the staging server |

## 6. Operations

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 6.1 | Least-privilege DB role covers the PHASE_06 tables incl. 0058 / 0059 and the PHASE_06 runtime | DONE | `ops/db/grants.sql` (**06.7**: REVOKE UPDATE, DELETE on `warehouse_input_signal`, DELETE on `warehouse_input_need` - a gap of 06.6); `ops/db/roles_check.sh` PHASE_06 sections incl. the runtime as the app role (`seed_phase06`, `job_status`, `outbox_status`) (`logs/ci/12_ops.log`, `logs/ci/roles/roles_check.json`); `docs/ops/DB_ROLES.md` |
| 6.2 | Backup + restore drill incl. PHASE_06 tables, invariants and counts before / after | DONE (local, synthetic) | `ops/backup/drill.sh` + `drill_seed.py` (`seed_phase06`) + `drill_verify_phase06.py`; `logs/ci/drill/phase06_before.json` / `phase06_after.json`; `docs/ops/BACKUP_RESTORE.md` section 11 |
| 6.3 | Rollback rehearsal of 0051-0059 on populated DBs (refusal by design, consistent state, forward again) | DONE | `ops/backup/rollback_rehearsal.sh` scenarios K and L (`logs/ci/rollback/rehearsal_report.json`); pytest twins `tests/test_phase06_migrations.py`, `tests/test_phase06_matrix.py`; `docs/ops/ROLLBACK.md` section 3f |
| 6.4 | Job monitoring of the warehouse input consumer and the Rahkaran import | DONE (commands) / OPEN (scheduler on staging; CARRIED) | `job_status` block `warehouse_inputs` (section 0); runbook `docs/ops/JOB_MONITORING.md` "06.7 additions" |
| 6.5 | Performance evidence (TECHNICAL DEFAULT budgets, not SLA) | DONE (evidence) | `tests/test_perf_phase06.py` (stock list, paged lots with held filter and sort, ledger, availability, reconciliation findings, 5 000-row synthetic workbook import); `logs/perf_phase06.json`, `logs/perf_phase06.log` |
| 6.6 | RPO / RTO on staging | PARTIAL (CARRIED) | DEC-004 (1 h / 4 h); only the small synthetic drill is measured locally |

## 7. Decisions resting on a DEC-068 default and open questions

PROVISIONAL (DEC-068 default; `control/decisions/DECISION_LOG.csv`), to be listed in the PHASE_06 Gate packet; a
later employer answer wins: DEC-015. APPROVED by the employer: DEC-094 (matrix v6.0), DEC-095 (c) (unlotted
opening). Open and kept closed in code (`RULE_NOT_APPROVED` / WITHHELD), per `status.py brief` on 2026-12-23:
DEC-016, DEC-017, DEC-033, DEC-096 - DEC-106. 06.7 opens no decision.

## 8. Gate evidence pack (SECURITY_BASELINE 5)

RBAC / ABAC: 1.1-1.9 | PII / redaction: 2.1-2.5 | threat analysis: section 0 | secret scan: 5.5 | SCA /
licences: 5.2-5.4 | identifiers / integrity: 3.1-3.7 | import safety: 4.1-4.5 | DB roles: 6.1 | backup /
rollback: 6.2, 6.3 | monitoring: 6.4 | perf: 6.5 | sample redacted logs: `logs/`.

Known open items: 1.10 break-glass, 2.6 TLS / CSP / encrypted backups, 5.6 artifact signing, 6.4 scheduler on
staging, 6.6 RPO/RTO on staging (all CARRIED); 4.5 workbook cell bound (proposal); the open decisions of
section 7; 5.3 REVIEW of the psycopg LGPL assessment. No P0/P1 identified by the implementer; the reviewer decides.

## Sign-off (each row is filled only from the signer's own statement at the Gate; the orchestrator records it)

| Role | Name | Decision (accept / reject / accept with conditions) | Date | Signature |
|---|---|---|---|---|
| Employer (کارفرما) | | | | |
| Security reviewer / auditor | | | | |
| IT (operations) | | | | |
