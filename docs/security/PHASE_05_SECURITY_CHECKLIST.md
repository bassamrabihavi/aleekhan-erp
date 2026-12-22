# PHASE_05 security checklist (step 05.7)

Baseline: `handoff/05_SECURITY/SECURITY_BASELINE_FA.md` (OWASP ASVS 5.0.0 as review reference - **not a claim of
certification**). PHASE_05 scope: season / month / week programs with forecast lines and forecast consumption
(DEC-089, DEC-090), firm demand, lines, calendars (DEC-013, DEC-034), the planning roster with skills, planned
absences and shift assignments (DEC-086), machines with approved slots and downtimes (DEC-087), capacity
scenarios, resource transfers (DEC-091), planning estimates, the OR-Tools CP-SAT solver worker (`capacity_solve`),
run approval and apply to a COMMITTED schedule version with TENTATIVE commitments (DEC-085, DEC-088), FastTrack
(DEC-014, closed), the 05.6 planning input consumer with its repair-need queue; matrix v5.0 (DEC-084). No
deployment server yet (DEC-045 A): deployment items stay OPEN with their owner named, as in the PHASE_01 - PHASE_04
checklists.

Status values: **DONE** (evidence exists), **PARTIAL** (part done, rest named), **OPEN** (gap, listed in the
05.7 report), **CARRIED** (unchanged since `docs/security/PHASE_04_SECURITY_CHECKLIST.md`), **PROVISIONAL** (rests
on a DEC-068 default decision; a later employer answer wins), **REVIEW** (a recorded technical assessment the
auditor confirms or rejects at the Gate), **N/A** (the surface does not exist in PHASE_05).

Evidence paths are repository files. `tests/` = `backend/platform_core/tests/`; `logs/` =
`reports/phase-05/step-7/logs/` (redacted; written by the 05.7 runs; `logs/ci/` = the `security` and `ops` stages
of `tools/ci_local.sh`). The test runs, counts and measured numbers are in the 05.7 report and its logs.

## 0. Threat analysis of the PHASE_05 surfaces (STRIDE, delta to `THREAT_MODEL_DELTA_00.6_00.7.md`)

| Surface | Threat | Control in place | Evidence | Residual |
|---|---|---|---|---|
| Solver DoS: model size and run time | a huge horizon / instance or a long time limit ties up the worker host; a runaway search starves the web workers | horizon at most 92 days (`HORIZON_TOO_LONG`, snapshot `MAX_HORIZON_DAYS`, the capacity read window the same 92 days); time limit 1..300 s, default 30 s (`TIME_LIMIT_OUT_OF_RANGE`; TECHNICAL DEFAULT until DEC-088 values); objective weights that would overflow are refused (`MODEL_TOO_LARGE`), never silently changed; one search worker, fixed seed; the search runs outside any transaction and holds no row lock, the result is one short transaction with `lock_timeout` 5 s (`RESOURCE_LOCK_TIMEOUT`, nothing kept); the worker is a separate oneshot pass (flock: one pass per host), **05.7**: systemd template bounds the pass (`MemoryMax=4G`, `CPUQuota=200%`, `TasksMax=64`; a killed pass leaves the run RUNNING and the next pass fails it `RUN_STALE` after the lease) | `tests/test_phase05_engine_services.py::test_viewer_cannot_create_or_run_scenarios` (`HORIZON_TOO_LONG`), `::test_gate_a_run_through_the_job_writes_allocations_without_any_overlap` (`RUN_ALREADY_ACTIVE`, `TIME_LIMIT_OUT_OF_RANGE`), `::test_gate_b_time_limit_never_reports_optimal_and_a_stale_lease_fails_the_run`; `tests/test_phase05_engine_pure.py::test_weights_dominate_and_overflow_is_model_too_large`; `tests/test_phase05_engine_races.py::test_no_lock_is_held_during_the_search`, `::test_result_write_waits_bounded_for_a_machine_lock_and_keeps_nothing` (REV-0525); `tests/test_phase05_step7_privacy.py::test_capacity_window_and_scenario_horizon_are_bounded`; `tests/test_phase05_step7_ops.py::test_worker_template_bounds_the_solver_pass`; `tests/test_perf_phase05.py::test_perf_solver_mid_size_instance_within_the_time_limit` (`logs/perf_phase05.json`) | no cap on the number of operations per snapshot (bounded by real released orders in 92 days); memory / CPU limits are TECHNICAL DEFAULTS for IT to confirm on staging |
| Scenario spam (queue flooding) | many scenarios / runs queued to delay real planning | `planning.scenario.manage` only for `planning_officer`, `planning_manager`, `line_supervisor` (LINE scope); one active run per scenario (`RUN_ALREADY_ACTIVE`, partial UNIQUE INV-05-16); idempotent start (same key = same run); per-principal rate limit on every endpoint incl. `startScenarioRun` (429 `RATE_LIMITED`, `Retry-After`; the throttled request queues nothing); worker batch of 5 per pass, oldest first; monitoring `CAPACITY_SOLVE_BACKLOG` (oldest QUEUED > 15 min) and `CAPACITY_SOLVE_STALE`; every start audited with its user | `tests/test_phase05_step7_ops.py::test_scenario_run_starts_are_rate_limited_per_principal`; `tests/test_phase05_schema.py::test_inv_05_16_one_active_run_per_scenario_and_kind_copied`; `tests/test_api_phase05_flows.py::test_scenario_run_queue_approve_apply_commitments_and_control_tower`; `tests/test_phase05_integration.py::test_job_status_reports_the_capacity_solver_queue_and_its_verdicts` | no per-user cap on QUEUED runs across scenarios (proposal below, needs an owner) |
| Run approval and apply (MFA, SoD) | the creator approves his own run; a WHAT_IF result becomes a commitment; apply without a fresh second factor; a technical default rule set yields a FIRM date | approval `planning.scenario.approve` (`owner_admin`, `planning_manager`) with fresh MFA, never by the scenario creator (`APPROVER_IS_SCENARIO_CREATOR`, DB CHECK), warnings acknowledged explicitly; apply `planning.schedule.apply` (`planning_officer`, `planning_manager`) with fresh MFA, input hash re-checked (`INPUT_SNAPSHOT_STALE`); WHAT_IF kinds are never approved for commit nor applied (Gate d); commitments TENTATIVE until the firm-commit rule set is approved (DEC-085 (a)); every approval in matrix v5.0 carries MFA + BA + maker-checker | `tests/test_phase05_step7_privacy.py::test_migrated_phase05_grants_and_flags_equal_the_seed_constant` (threat rows), `::test_mfa_operations_need_a_fresh_step_up_over_http`; `tests/test_phase05_schema.py::test_run_approval_is_never_by_the_scenario_creator_and_what_if_is_never_applied`, `::test_gate_e_firm_commitment_needs_eligible_run_published_standards_and_released_package`; `tests/test_phase05_engine_services.py::test_gate_d_what_if_is_never_approved_for_commit_nor_applied`, `::test_gate_e_apply_commits_a_version_with_tentative_commitments_only`, `::test_apply_refuses_a_run_whose_inputs_changed_or_that_is_not_approved`; `ops/backup/drill_verify_phase05.py` (after restore) | DEC-085 / DEC-088 PROVISIONAL (section 7) |
| Admin rights (DEC-003) | the admin role used as a planner / applier or reading roster data beyond need | `owner_admin` holds exactly the seven PHASE_05 approvals of the OA column (program, scenario run, transfer, FastTrack, calendar, skill, machine slots; DB guard grows to exactly 26 pairs) and no manage, apply, estimate, absence or roster-manage right; maker != checker applies to him; `it_ops`, `security_auditor`, `employee` hold no PHASE_05 permission | `tests/test_phase05_step7_privacy.py::test_migrated_phase05_grants_and_flags_equal_the_seed_constant`; `tests/test_phase05_schema.py::test_owner_business_approvals_are_exactly_the_policy_list` | DEC-084 PROVISIONAL |
| Line scope (line supervisor) | a supervisor of line 1 reads / writes the roster, absences, machines or downtimes of line 2; a record moved to another line between check and write | LINE scope = ORG_UNIT grant on `resource_line.org_unit_id`; lists filtered, objects outside answer 404; **05.6 REV-0537**: the scope is checked again on the locked row (a concurrent move answers 404, nothing written) | `tests/test_api_phase05_flows.py::test_lines_roster_skills_absences_and_the_line_scope`; `tests/test_phase05_line_scope_races.py` (4 race tests); `tests/test_phase05_step7_privacy.py::test_per_person_capacity_only_with_the_roster_read_right` (supervisor sees its line only) | - |
| Roster minimal personal data (DEC-086 (a)) | HR / contact / salary data collected in the planning roster; an absence reason stored; the person label leaking into events, audit, logs, run snapshots or other screens | the roster entry is a display label (may be a pseudonym), optional user link, home line, crew - no HR, contact, salary, performance column; an absence stores kind and interval only (no reason column); events and audit carry ids / statuses only; run snapshots, allocations and the control tower use ids; roster reads need `resource.workforce.read` | `tests/test_phase05_step7_pii.py::test_roster_label_and_absence_never_leave_their_place` (marker label renamed through the engine, absence, downtime, run over HTTP + worker command, approval, apply, consumer; every public table, every log record, every console output and the reads of six roles searched: the label only in `workforce_member` and the roster read of a holder); `tests/test_phase05_step7_privacy.py::test_no_hr_contact_or_reason_column_in_the_roster_tables`, `::test_no_personal_property_and_no_export_in_phase05_responses`; `tests/test_phase05_schema.py::test_inv_05_14_no_swu_cost_price_salary_or_hr_column`, `::test_absence_kind_only_and_interval_half_open` | - |
| Capacity data exposure (REV-0538) | management / maintenance see per-person daily minutes (net of absences) and so infer who is absent when | **05.7 (least privilege, matrix v5.0 intent: roster read only for PO, PLM, PM, LSUP, OA)**: `getAvailableCapacity` lists `persons` only for the lines on which the caller also holds `resource.workforce.read`; otherwise those entries are left out and one WARNING `PERSONS_NOT_VISIBLE` says so (line and machine totals stay); the scenario page shows "—" with the reason instead of a misleading 0 | `tests/test_phase05_step7_privacy.py::test_per_person_capacity_only_with_the_roster_read_right` (every capacity reader: OA / PO / PLM / PM persons, MGT / MNT none + warning, LINE-scoped supervisor own line only); `frontend/e2e/phase05.spec.ts` "denied roles" (viewer KPI); OpenAPI `getAvailableCapacity` description | the totals of a line with one person still reveal that person's minutes (aggregate inference; accepted as capacity data, auditor to confirm) |
| Planning input consumer (05.6) | a lost upstream event silently leaves a stale committed schedule; a discarded dead letter keeps an alarm forever; the consumer writes other modules | consumer writes only planning tables (append-only signals, lifecycle-guarded needs); compensation records the loss (`INPUT_UNKNOWN`, `INPUT_DELIVERY_FAILED` need); **05.7 REV-0560**: the owner's audited discard (`platform.outbox.discard`, reason mandatory) closes the lost input, the repair need stays OPEN for the planner; **REV-0561**: monitoring counts on the same database alias | `tests/test_phase05_step7_ops.py::test_a_discarded_dead_letter_clears_the_lost_input_but_keeps_the_repair_need`, `::test_a_dead_letter_neither_replayed_nor_discarded_still_alarms`, `::test_capacity_solve_health_passes_using_to_the_lost_input_count`; `tests/test_phase05_integration.py::test_dead_letter_records_the_lost_input_raises_a_need_and_a_replay_restores_freshness`, `::test_db_guards_signals_are_append_only_and_decided_needs_are_frozen` | - |
| Committed schedule integrity (Gate a) | two operations on one person / machine slot at the same time; a committed row rewritten or deleted | CP-SAT NoOverlap + independent checker before writing (`RESOURCE_DOUBLE_BOOKED`); DB exclusion on committed allocations; committed instances / allocations append-only (triggers + REVOKE); machine retire vs commit race serialised | `tests/test_phase05_engine_pure.py::test_property_every_plan_has_zero_person_and_machine_overlap`; `tests/test_phase05_schema.py::test_gate_a_committed_version_has_no_overlap_and_rows_only_while_unsealed`; `tests/test_phase05_db_races.py`; `ops/backup/drill_verify_phase05.py` (`committed_allocations_never_overlap_per_resource` after restore); `ops/db/roles_check.sh` | - |
| CSV / spreadsheet injection | formula injection through an export | **N/A**: PHASE_05 has no export operation and no csv / spreadsheet response media type | `tests/test_phase05_step7_privacy.py::test_no_personal_property_and_no_export_in_phase05_responses` | re-check when an export is added |

Proposal (not implemented, needs an owner): a per-user cap on QUEUED / RUNNING runs across scenarios (e.g. 3) with
a new refusal code; today the rate limit, the one-run-per-scenario rule, the role list and the backlog alarm bound
the queue.

## 1. Identity, authorization, approvals

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1.1 | Deny by default, every PHASE_05 operation x every seeded role, exactly per matrix v5.0 | DONE | `tests/test_api_phase05_contract.py::test_role_by_operation_grid_of_matrix_v5` (9 roles) + `tests/test_phase05_step7_privacy.py::test_every_other_role_gets_exactly_the_phase05_operations_the_matrix_grants` (the other 16 roles; 101 operations each: 403 `ACCESS_DENIED` without the grant, never 401 / 403 / 5xx with it, responses validated against the contract); `::test_scope_every_role_and_every_phase05_operation` |
| 1.2 | Route parity: every implemented contract operation is routed with its permission, and no PHASE_05 route / method exists outside the contract | DONE | `tests/test_api_phase05_contract.py::test_every_phase05_operation_is_routed_with_its_contract_permission`; `tests/test_phase05_step7_privacy.py::test_every_routed_phase05_path_and_method_is_an_implemented_contract_operation` (101 = 101) |
| 1.3 | Permission matrix equal to the seed (v5.0, DEC-084 PROVISIONAL) | DONE / PROVISIONAL | `docs/security/PERMISSION_MATRIX_DRAFT.md` section 13; `tests/test_phase05_step7_privacy.py::test_migrated_phase05_grants_and_flags_equal_the_seed_constant` (25 roles x 29 permissions == `0049.GRANTS`, MFA / BA / SoD flags == `0049.PERMISSIONS`); `tests/test_phase05_schema.py::test_matrix_v50_grants_are_the_section_13_cells_and_no_user_is_assigned` |
| 1.4 | Fresh MFA for the eight approvals and `planning.schedule.apply` | DONE | `tests/test_phase05_step7_privacy.py::test_every_mfa_operation_has_holders_and_the_contract_flag`, `::test_mfa_operations_need_a_fresh_step_up_over_http` (holders `owner_admin`, `planning_manager`, `planning_officer`, `production_manager` -> 401 `MFA_REQUIRED`); `tests/test_api_phase05_contract.py::test_business_approvals_require_fresh_mfa_and_permissions_share_the_flag` |
| 1.5 | Maker-checker on program version, calendar revision, skill, machine slots, transfer, estimate, run approval | DONE | DB CHECKs + engine: `tests/test_phase05_schema.py::test_program_version_maker_checker_one_approved_and_frozen_after_draft`, `::test_calendar_revision_maker_checker_content_and_one_approved_per_date`, `::test_skill_validity_class_kind_maker_checker_and_no_overlap`, `::test_machine_class_kind_slots_maker_checker_and_downtime_intervals`, `::test_run_approval_is_never_by_the_scenario_creator_and_what_if_is_never_applied`; drill invariant `calendars_and_skills_decided_by_another_person` |
| 1.6 | Admin != business approval (DEC-003) | DONE | section 0 "Admin rights" |
| 1.7 | Per-record scope (BOLA / IDOR): unknown / out-of-scope ids answer 404; line scope re-checked on the locked row | DONE | `tests/test_api_phase05_contract.py::test_unknown_record_read_is_404_never_500`, `::test_unknown_record_write_is_404_or_a_body_error_never_500`; section 0 "Line scope" |
| 1.8 | Rule gates stay closed whatever the grant (FastTrack approval DEC-014, firm commitments DEC-085) | DONE | `tests/test_api_phase05_contract.py::test_closed_fasttrack_approval_answers_rule_not_approved`; `tests/test_phase05_engine_services.py::test_fasttrack_is_simulated_in_what_if_only_and_approval_stays_closed` |
| 1.9 | Emergency (break-glass) access | OPEN (CARRIED, before production, DEC-054 A) | PHASE_02 checklist 1.11 |

## 2. Personal data, confidentiality, redaction

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 2.1 | Roster label and absence data stay in the roster (no leak to API reads of other screens, logs, events, audit, run snapshots, monitoring output) | DONE | section 0 "Roster minimal personal data" |
| 2.2 | Per-person capacity only for roster readers (REV-0538) | DONE | section 0 "Capacity data exposure" |
| 2.3 | No HR / contact / salary / reason column and no such response property; no money / SWU field (DEC-012) | DONE | `tests/test_phase05_step7_privacy.py::test_no_hr_contact_or_reason_column_in_the_roster_tables`, `::test_no_personal_property_and_no_export_in_phase05_responses`; `tests/test_api_phase05_contract.py::test_minutes_stay_separate_no_money_or_swu_field_and_db_aligned_nullability` |
| 2.4 | Outbox payloads S1 only (ids, statuses); job monitoring prints counts / ages / codes only | DONE | `engine/events.py` PHASE_05 specs ("never the label"); `tests/test_phase05_step7_ops.py::test_capacity_solve_block_carries_counts_and_codes_only`; PII test (no marker in `platform_outbox_event`, `platform_audit_event`, `platform_job_run`) |
| 2.5 | No real factory data in the repository (DEC-060 / DEC-046, R-38): every line, shift, person, skill, machine, duration is synthetic | DONE | `devtools/phase05_factories.py`, `devtools/phase05_engine.py`, `tests/phase05_world.py` (labelled «محیط آزمایشی — داده ساختگی», year 2030); secret scan `logs/ci/11_security.log` |
| 2.6 | HTTPS / TLS, CSP, encrypted backups | OPEN / PARTIAL (CARRIED) | PHASE_02 checklist 2.8 - staging server (DEC-042, DEC-045 A) |

## 3. Data integrity of PHASE_05

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 3.1 | Zero person / machine overlap (Gate a) in runs and the committed schedule | DONE | section 0 "Committed schedule integrity" |
| 3.2 | WHAT_IF output separate from commitments (Gate b / d); TENTATIVE only under technical defaults (Gate e) | DONE | section 0 "Run approval and apply"; drill invariants `what_if_output_never_committed`, `no_firm_commitment_under_a_technical_default_rule_set` |
| 3.3 | Transfer effects on both lines (Gate c) | DONE | `tests/test_phase05_engine_services.py::test_gate_c_resource_transfer_effect_on_both_lines`; `tests/test_phase05_schema.py::test_gate_c_transfer_approval_needs_effects_of_a_succeeded_run_of_its_scenario` |
| 3.4 | Timeout / cancel safe: a time limit never reports OPTIMAL; cancel keeps nothing | DONE | `tests/test_phase05_engine_services.py::test_gate_b_cancel_queued_running_and_after_the_search_keeps_nothing`, `::test_gate_b_time_limit_never_reports_optimal_and_a_stale_lease_fails_the_run`; `tests/test_phase05_engine_pure.py::test_tc14_status_mapping_a_limit_never_reports_optimal` |
| 3.5 | Forecast consumption never beyond the forecast (append-only ledger) | DONE | `tests/test_phase05_schema.py::test_plan01_consumption_once_per_line_never_beyond_forecast_and_append_only`; `tests/test_phase05_engine_pure.py::test_property_consumption_never_exceeds_forecast_or_order` |
| 3.6 | Optimistic concurrency and idempotency on every PHASE_05 write; rate limits | DONE | `tests/test_api_phase05_contract.py::test_every_write_requires_an_idempotency_key`, `::test_every_versioned_write_requires_if_match`; `tests/test_api_phase05_flows.py::test_rate_limit_and_request_id_on_a_phase05_read`; `tests/test_phase05_step7_ops.py::test_scenario_run_starts_are_rate_limited_per_principal` |
| 3.7 | Audit + outbox in the same unit of work for every PHASE_05 write | DONE | `tests/test_phase05_engine_services.py::test_every_phase05_catalogued_event_has_a_service_test`; drill: audit hash chain verifies after restore |

## 4. Import safety

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 4.1 | PHASE_05 imports | N/A | PHASE_05 adds no file import; upstream data comes through the outbox consumer (section 0) |

## 5. Application / supply chain

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 5.1 | SQL injection / XSS / CSRF | DONE (CARRIED) | ORM + parameterised SQL, ruff `S` (`logs/ruff.log`); React escaping; session auth with CSRF |
| 5.2 | SCA / dependency scan (incl. the 05.3 solver dependencies ortools, protobuf, pandas, numpy, absl-py, immutabledict) | see the 05.7 report | `pip-audit` runtime lock (`logs/ci/pip_audit_runtime.json`, `logs/ci/11_security.log`); `npm audit --omit=dev` (same log) |
| 5.3 | Licences of the shipped dependencies | DONE / REVIEW | `tools/licence_check.py` + `tools/licence_policy.json` (`logs/ci/licences.json`, `logs/ci/11_security.log`; unit tests `tools/tests/test_licence_check.py`): ortools Apache-2.0, protobuf BSD-3-Clause, pandas BSD-3-Clause, numpy BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0, absl-py Apache-2.0, immutabledict MIT; frontend vazirmatn OFL-1.1; **REVIEW**: psycopg / psycopg-binary LGPL-3.0-only (driver since PHASE_00, used unmodified; assessment recorded in the policy file for the auditor) |
| 5.4 | Repository rule: only versions released >= 14 days before the pin date | DONE (CARRIED) | `backend/requirements.txt` notes (ortools 9.15.6755 released 2026-01-14, pinned 2026-12-19); `tools/lock_runtime.py --check` (`logs/ci/11_security.log`) |
| 5.5 | Secret scan (tree + history) | DONE | `tools/secret_scan.py --history` (`logs/ci/11_security.log`, `logs/ci/secret_scan.json`) |
| 5.6 | Artifact signing, container image scan | OPEN / N/A (CARRIED) | release pipeline with the staging server |

## 6. Operations

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 6.1 | Least-privilege DB role covers the PHASE_05 tables incl. 0050, the 0049 / 0050 objects and the PHASE_05 runtime | DONE | `ops/db/grants.sql` (**05.7**: REVOKE UPDATE, DELETE on `planning_input_signal`, DELETE on `planning_repair_need` - a gap of 05.6); `ops/db/roles_check.sh` PHASE_05 sections incl. the runtime as the app role (`seed_phase05`: roster, solver run, approval, apply, absence, downtime, consumer; `run_capacity_solves`, `job_status`) (`logs/ci/12_ops.log`, `logs/ci/roles/roles_check.json`); `docs/ops/DB_ROLES.md` |
| 6.2 | Backup + restore drill incl. PHASE_05 tables, invariants and counts before / after | DONE (local, synthetic) | `ops/backup/drill.sh` + `drill_seed.py` (`seed_phase05`) + `drill_verify_phase05.py`; `logs/ci/drill/phase05_before.json` / `phase05_after.json`; `docs/ops/BACKUP_RESTORE.md` section 10 |
| 6.3 | Rollback rehearsal of 0046-0050 on populated DBs (refusal by design, consistent state, forward again) | DONE | `ops/backup/rollback_rehearsal.sh` scenarios I and J (`logs/ci/rollback/rehearsal_report.json`, `phase05_I.json`, `phase05_J_forward.json`); pytest twins `tests/test_phase05_migrations.py`; `docs/ops/ROLLBACK.md` section 3e |
| 6.4 | Job monitoring of the solver worker and the planning input consumer | DONE (commands, templates) / OPEN (scheduler on staging; CARRIED) | `job_status` block `capacity_solve` (reasons `CAPACITY_SOLVE_STALE`, `CAPACITY_SOLVE_BACKLOG`, `PLANNING_INPUT_LOST`); REV-0560 / REV-0561 (section 0); `ops/jobs/run_capacity_solves.sh`, `ops/systemd/aleekhan-capacity-solves.{service,timer}`; runbook `docs/ops/JOB_MONITORING.md` "05.7 additions" |
| 6.5 | Performance evidence (TECHNICAL DEFAULT budgets, not SLA) | DONE (evidence) | `tests/test_perf_phase05.py` (pure solver on 160 operations / 30 persons / 6 machines within the 30 s limit + grace, checker clean; worker run end to end; six list / read endpoints p95); `logs/perf_phase05.json`, `logs/perf_phase05.log` |
| 6.6 | RPO / RTO on staging | PARTIAL (CARRIED) | DEC-004 (1 h / 4 h); only the small synthetic drill is measured locally |

## 7. Decisions resting on a DEC-068 default and open questions

PROVISIONAL (DEC-068 default; `control/decisions/DECISION_LOG.csv`). Each must be listed in the PHASE_05 Gate
packet; a later employer answer wins (rework): DEC-084 (matrix v5.0), DEC-085 (TENTATIVE only), DEC-086 (roster
minimal), DEC-087 (machine slots), DEC-088 (objective order, technical default values), DEC-089 (consumption),
DEC-090 (program approval), DEC-091 (transfers), DEC-013 / DEC-034 (calendar ownership). DEC-014 (FastTrack)
stays closed (`RULE_NOT_APPROVED`).

Recorded in 05.7 without a new decision (least privilege inside matrix v5.0, reversible): REV-0538 per-person
capacity only for roster readers; REV-0560 an owner's discard of a dead letter closes the lost input (the repair
need stays). The employer may still decide otherwise (e.g. an explicit acknowledge step) - a later answer wins.

## 8. Gate evidence pack (SECURITY_BASELINE 5)

RBAC / ABAC: 1.1-1.8 | PII / redaction: 2.1-2.5 | threat analysis: section 0 | secret scan: 5.5 | SCA /
licences: 5.2-5.4 | identifiers / integrity: 3.1-3.7 | DB roles: 6.1 | backup / rollback: 6.2, 6.3 | monitoring:
6.4 | perf: 6.5 | sample redacted logs: `logs/`.

Known open items: 1.9 break-glass, 2.6 TLS / CSP / encrypted backups, 5.6 artifact signing, 6.4 scheduler on
staging, 6.6 RPO/RTO on staging (all CARRIED); the per-user run queue cap (section 0 proposal); the PROVISIONAL
decisions of section 7; 5.3 REVIEW of the psycopg LGPL assessment. No P0/P1 identified by the implementer; the
reviewer decides.

## Sign-off (each row is filled only from the signer's own statement at the Gate; the orchestrator records it)

| Role | Name | Decision (accept / reject / accept with conditions) | Date | Signature |
|---|---|---|---|---|
| Employer (کارفرما) | | | | |
| Security reviewer / auditor | | | | |
| IT (operations) | | | | |
