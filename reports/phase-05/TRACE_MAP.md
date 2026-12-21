# PHASE_05 Trace Map (step 05.8)

**Scope sources**
- `handoff/03_PHASE_PLAN/PHASE_05.md`: DB domain, backend/API/UI, engine rules, steps 05.1–05.8, cross-cutting requirements, Gate, mandatory outputs.
- Acceptance cases with `minimum_phase` 5 (PLAN-01 … PLAN-04) and TIME-01 (PHASE_04, consumer side): `handoff/06_TEST_AND_ACCEPTANCE/GLOBAL_ACCEPTANCE_CASES.csv`.
- Special packs as listed in `docs/discovery/PHASE_05_DISCOVERY.md` §1: TC08–TC14, TC19, TC24 (`handoff/10_REFERENCE_SPECS/time_capacity_v1/07_TEST_ACCEPTANCE_FA.md`), Security 7–8 (`handoff/10_REFERENCE_SPECS/time_capacity_v1/06_SECURITY_PRIVACY_FA.md`), 29_36 QA rows 30–32 (`handoff/08_UI_AND_UX/DESIGN_CATALOG_52/29_36_commercial_planning_admin/QA_TESTS.md`), 45_52 QA 51 (`handoff/08_UI_AND_UX/DESIGN_CATALOG_52/45_52_ai_security_pilot/QA_TESTS.md`).
- UI pages 3, 30, 31, 32, 33 (PHASE_02 + PHASE_05), 51 (PHASE_05 + PHASE_07): `handoff/08_UI_AND_UX/UI_PAGE_PHASE_MAP.csv`.
- Decisions in `control/decisions/DECISION_LOG.md` from 2026-12-19 to 2026-12-21.

Each row runs: requirement → implementing files → tests → evidence → review → status.

**Status values**
- **DONE:** implemented, with evidence and a review PASS.
- **PARTIAL:** part done; the rest is named with an owner.
- **EMPLOYER:** needs an employer action, answer or signature; agents cannot close it.
- **CARRIED:** deliberately left to a later phase or to the staging server, with the reason.
- **PROVISIONAL:** rests on a DEC-068 default; the employer confirms or changes it.

Counts are copied from the cited logs; nothing is estimated. Test paths are under `backend/platform_core/tests/` unless
stated; `file::test` names were checked to exist by a script (end of this file). E2E tests are cited by the start of
their title in `frontend/e2e/phase05.spec.ts`; vitest by the start of the `it(...)` title in `frontend/src/phase05.test.tsx`.

## Evidence sets
- **CF** = full local CI (`bash tools/ci_local.sh`, 13 stages) on one commit before the Gate packet (DEC-083): **CI 13/13 PASS on 7a6348b (unit 3060 passed / 8 skipped with reason / 0 failed; frontend 175; e2e 56+1; logs/ci_7a6348b/summary.md)** — planned folder `reports/phase-05/step-8/logs/ci_7a6348b/`.
- **S1** = 05.1: `reports/phase-05/step-1/logs/` — planned contract `11 passed`, static contract `75 passed, 833 deselected`, orchestrator DB contract run `908 passed` (`orchestrator-pytest-contract-db.log`).
- **S2** = 05.2 incl. rework 1: `reports/phase-05/step-2/logs/` — schema `35 passed`; migrations `16 passed` + 1 failed then fixed (`05b_…` `1 passed`); matrix / contract `229 passed`; `922 passed` + 1 failed then fixed (`07b_…` `11 passed`); roles `222 / 0`; `10_db_roundtrip.log` ROUNDTRIP OK; orchestrator `139 passed`; rework 1 (`rework1/`): `40 passed`, roundtrip schema diff EMPTY, roles `223 / 0`, mutation without `FOR SHARE` 2 failed (proves the race tests).
- **S3** = 05.3 incl. rework 1: `reports/phase-05/step-3/logs/` — `59 passed`, `64 passed`, `3 passed`, orchestrator `96 passed`, pip-audit runtime PASS; rework 1 `100 passed` + `30 passed` (`rework1/`).
- **S4** = 05.4: `reports/phase-05/step-4/logs/` — API contract files `4983 passed` (`pytest_api_contracts.log`), engine files `105 passed` (`pytest_phase05_engine.log`), orchestrator `4141 passed`, OpenAPI valid 0.14.0-draft.
- **S5** = 05.5: `reports/phase-05/step-5/logs/` — vitest `174 passed`, E2E real backend `56 passed` + backend-down `1 passed` (`e2e.log`, orchestrator `orch_03_e2e.log` same), fidelity `2 passed`.
- **S6** = 05.6: `reports/phase-05/step-6/logs/` — related backend `1137 passed, 2 failed` then fixed (`pytest_rerun_fixed.log` `6 passed`), other-phase consumers `89 passed`, orchestrator `343 passed`, vitest `175 passed`, E2E `56 + 1 passed`, fidelity `2 passed`.
- **S7** = 05.7: `reports/phase-05/step-7/logs/` — CI `security` + `ops` stages PASS (`ci/summary.md`; measured on `1223b9b` + the uncommitted 05.7 work, 20 modified files listed there): secret scan findings=0, licences 32 / 30 pass / 2 reviewed / 0 fail, pip-audit runtime 0, npm audit 0, roles `234 / 0`, drill PASS, rehearsal A–J failures 0; related `392 passed`; perf `3 passed` (`perf_phase05.json`); orchestrator `57 passed`; tools `52` OK; vitest `175 passed`; E2E `56 + 1 passed`.
- **F7** = fidelity, 23 pages × 1440 / 1180 / 768 / 390: `reports/phase-05/step-7/fidelity/BASELINE.md` (all ≥ 95 %; min 95.0 page 16 @768), shots `step-7/fidelity/shots/`; same picture in `step-5/fidelity/BASELINE.md` (reviewer re-ran it, `step-5/REVIEW.md`) and `step-6/fidelity/BASELINE.md`.
- **SC** = screenshots `reports/phase-05/step-7/screenshots/phase05-*` (24 PNG: tower, programs, scenario-whatif, schedule, calendar, machines × 4 widths); also `step-5/`, `step-6/`.
- **Rn** = the reviewer re-runs in `reports/phase-05/step-n/REVIEW.md`.

## 1. Phase sections (PHASE_05.md)
| # | Requirement | Implementing files | Tests | Evidence | Review | Status |
|---|---|---|---|---|---|---|
| D1 | Season / Month / Week program, versions | `planning/programs.py`, 0046 / 0047 | `test_phase05_schema.py::test_program_child_lies_inside_its_parent_and_code_is_text`, `::test_program_version_maker_checker_one_approved_and_frozen_after_draft`; `test_phase05_engine_services.py::test_program_versions_lifecycle_and_qa30_forecast_consumption`; E2E «PLAN-01 (page 30)», «PLAN-01b (page 30)» | S2; S3; S5 | 05.2–05.5 PASS | DONE (DEC-090 **PROVISIONAL**) |
| D2 | Demand, Forecast, consumption | `planning/programs.py` (`match_consumption`, `preview_consumption`, `apply_consumption`, `demand_buckets`), `planning_demand_v` | `test_phase05_engine_pure.py::test_qa30_forecast_10000_order_2000_total_stays_10000`, `::test_property_consumption_never_exceeds_forecast_or_order`; `test_phase05_schema.py::test_plan01_consumption_once_per_line_never_beyond_forecast_and_append_only`, `::test_demand_view_lists_confirmed_lines_of_released_orders_only`; `test_api_phase05_flows.py::test_program_versions_forecast_consumption_and_aggregate_demand` | S2; S3; S4 | 05.2–05.4 PASS | DONE (DEC-089 **PROVISIONAL**; consumption reversal undecided) |
| D3 | Commit | `planning/apply.py`, `phase05_commitment_guard` | `test_phase05_engine_services.py::test_gate_e_apply_commits_a_version_with_tentative_commitments_only`; `test_phase05_schema.py::test_gate_e_firm_commitment_needs_eligible_run_published_standards_and_released_package` | S2; S3 | 05.2/05.3 PASS | DONE (TENTATIVE only today, §4 G-e) |
| D4 | Shift, Calendar | `resources/calendars.py`, `planning/calendar_windows.py`, `planning/capacity.py` | `test_phase05_engine_pure.py::test_syn_shift_minus_undecided_break_in_tehran_wall_time`, `::test_syn_night_shift_crosses_midnight_and_its_break_falls_on_the_next_day`, `::test_crew_rotation_follows_the_cycle_from_valid_from`, `::test_exceptions_holiday_short_day_extra_day_and_validity`; `test_phase05_engine_services.py::test_calendar_revision_content_lifecycle_and_supersede`; `test_api_phase05_flows.py::test_calendar_revision_content_approval_and_working_windows`; E2E «CAL-01 (calendar editor)» | S3; S4; S5 | 05.3–05.5 PASS | DONE mechanism; **real values EMPLOYER** (DEC-013 / DEC-034); SHORT_DAY hours unspecified → day excluded |
| D5 | Skill, roster, absences | `workforce/roster.py`, 0047 exclusions | `test_phase05_schema.py::test_skill_validity_class_kind_maker_checker_and_no_overlap`, `::test_absences_and_shift_assignments_never_overlap_for_one_member`; `test_api_phase05_flows.py::test_lines_roster_skills_absences_and_the_line_scope`; `test_phase05_line_scope_races.py::test_absence_record_is_refused_when_the_member_moves_line_before_the_lock` | S2; S4; S6 | 05.2/05.4/05.6 PASS | DONE (DEC-086 **PROVISIONAL**) |
| D6 | Machine, downtime | `maintenance/register.py`, 0047 machine guard | `test_phase05_schema.py::test_machine_class_kind_slots_maker_checker_and_downtime_intervals`; `test_phase05_db_races.py::test_retire_first_then_committed_allocation_waits_and_is_refused`; `test_api_phase05_flows.py::test_machine_register_slots_downtime_and_release`; E2E «MNT-01 (page 51)» | S2; S4; S5 | 05.2/05.4/05.5 PASS | DONE (DEC-087 **PROVISIONAL**) |
| D7 | CapacityScenario, ScheduleVersion | `planning/scenarios.py`, `runs.py`, `apply.py`, 0047 schedule-version guard | `test_phase05_schema.py::test_scenario_kind_is_immutable_and_repair_needs_the_committed_base`, `::test_gate_b_schedule_version_only_from_an_approved_committable_run_with_approved_calendars`; `test_phase05_engine_services.py::test_repair_carries_frozen_operations_and_supersedes_the_version` | S2; S3 | 05.2/05.3 PASS | DONE |
| D8 | Source provenance, migration / commit, backward compatibility | contract 0.12.0 → 0.15.0-draft; `planning_input_signal` (0050); schema head in `engine/events.py` | `test_api_phase05_contract.py::test_phase05_operations_are_implemented_except_the_two_kept_planned`, `test_phase05_migrations.py::test_0050_reverse_to_0049_and_forward_restore_the_same_schema_and_catalogue` | S1; S4; S6 | 05.1/05.4/05.6 PASS | DONE; **note:** 0.14.0 reshaped 0.13.0 planned schemas (no client yet), `step-4/REPORT.md` §2 |
| B1 | Scenario solver API / worker | `api/phase05/capacity_views.py`, `planning/runs.py`, `management/commands/run_capacity_solves.py`, `ops/jobs/run_capacity_solves.sh` | `test_api_phase05_contract.py::test_solver_runs_are_asynchronous`; `test_api_phase05_flows.py::test_worker_command_status_and_stale_runs`; `test_phase05_integration.py::test_ops_script_runs_one_worker_pass_at_a_time` | S4; S6 | 05.4/05.6 PASS | PARTIAL: Celery not wired (ADR-001 D4); systemd units are templates (**CARRIED**, IT on staging) |
| B2 | Gantt UI | `frontend/src/pages/SchedulePage.tsx`, `phase05Shared.tsx`, `phase05Gantt.ts` | vitest «is a keyboard-reachable region», «paints a bar label only when it fits»; E2E «SOLVE-01 (pages 32 -> 31)» | S5; S6; SC | 05.5/05.6 PASS | DONE |
| B3 | Resource reassignment approvals | `planning/scenarios.py` (transfers), `planning/read_models.py` | `test_phase05_engine_services.py::test_gate_c_resource_transfer_effect_on_both_lines`; `test_phase05_schema.py::test_gate_c_transfer_approval_needs_effects_of_a_succeeded_run_of_its_scenario`; `test_api_phase05_flows.py::test_what_if_transfers_estimates_cancel_and_fasttrack` | S2–S4 | 05.2–05.4 PASS | DONE (DEC-091 **PROVISIONAL**) |
| B4 | Warning on unknown standards | `planning/snapshot.py`, `planning/refusals.py` (`NO_APPROVED_STANDARD`) | `test_phase05_engine_services.py::test_unknown_time_standard_blocks_commit_candidates_and_warns_in_what_if`; vitest «unknown minutes are marked, never shown as 0» | S3; S5 | 05.3/05.5 PASS | DONE |
| B5 | Downtime / capacity read model | `planning/capacity.py` (`compute_available`, `downtime_cuts`, `absence_cuts`), `api/phase05/capacity_views.py` | `test_phase05_engine_services.py::test_capacity_read_model_counts_approved_calendars_only`; `test_phase05_step7_privacy.py::test_per_person_capacity_only_with_the_roster_read_right`; E2E «MNT-01 (page 51)» (`machine-effect`) | S3; S5; S7 | 05.3/05.5/05.7 PASS | PARTIAL: no backend test asserts the minutes removed by a downtime (implemented in `downtime_cuts`; UI effect asserted by E2E) |
| E1 | Forecast dedup | `planning/programs.py` (`lines_overlap`, `FORECAST_LINE_OVERLAP`) | `test_phase05_engine_pure.py::test_rev0531_overlapping_forecast_lines_are_detected_and_never_matched`, `::test_rev0531_non_overlapping_lines_count_the_excess_once_as_firm`; `test_phase05_engine_services.py::test_rev0531_overlapping_forecast_lines_are_refused_and_the_excess_counts_once`, `::test_rev0536_firm_counts_every_matching_order_even_after_the_line_is_exhausted`, `::test_rev0539_a_consumed_order_that_no_longer_matches_is_flagged_stale_and_not_subtracted` | S3; S4; S6 | 05.3 R2 / 05.4 / 05.6 PASS | DONE (overlap rule **PROVISIONAL**, REV-0535) |
| E2 | Finite resource constraints | `planning/solver.py` (NoOverlap), `check_plan`, 0047 exclusions | see §4 G-a | S2; S3 | 05.2/05.3 PASS | DONE |
| E3 | OR-Tools timeouts | `planning/solver.py` (`map_status`), `planning/runs.py` | `test_phase05_engine_pure.py::test_tc14_status_mapping_a_limit_never_reports_optimal`; `test_phase05_schema.py::test_tc14_solver_honesty_time_limit_never_optimal_and_gap_stored` | S2; S3 | 05.2/05.3 PASS | DONE |
| E4 | FastTrack anti-starvation | `planning/fasttrack.py` | `test_phase05_engine_services.py::test_fasttrack_is_simulated_in_what_if_only_and_approval_stays_closed`; `test_phase05_schema.py::test_plan04_fasttrack_one_open_request_impact_run_and_maker_checker`; `test_api_phase05_contract.py::test_closed_fasttrack_approval_answers_rule_not_approved`; E2E «FT-01 (page 31)» | S2–S5 | 05.2–05.5 PASS | PARTIAL: approval **closed** (DEC-014, `RULE_NOT_APPROVED`); cap / ageing / freeze values **EMPLOYER** |
| E5 | Donor loss | `planning/runs.py` (transfer effects), `read_models.py` | `test_phase05_engine_services.py::test_gate_c_resource_transfer_effect_on_both_lines` | S3 | 05.3 PASS | DONE (`late_serials` per line approximate, `step-3/REPORT.md` §7) |
| E6 | Schedule repair | `planning/scenarios.py` (REPAIR), `planning/apply.py`, `planning/integration.py` (repair needs) | `test_phase05_engine_services.py::test_repair_carries_frozen_operations_and_supersedes_the_version`; `test_phase05_integration.py::test_a_new_committed_version_closes_the_old_needs_and_carries_over_those_that_still_apply` | S3; S6 | 05.3/05.6 PASS | DONE (no UI for the repair-need queue) |
| E7 | Every rule has a golden test and an owner; unknown → block | `planning/refusals.py` (42 reasons, owner per violation), goldens `phase05_refusals.golden.json`, `phase05_solver_syn.golden.json` | `test_phase05_engine_pure.py::test_refusal_catalogue_matches_golden`, `::test_every_violation_has_an_owner_and_a_persian_message`, `::test_solver_golden_syn_instance_is_optimal_reproducible_and_checked` | S3; S4 | 05.3/05.4 PASS | DONE (synthetic goldens; no private-source golden exists for PHASE_05) |

## 2. Steps 05.1–05.8
| Step | Commit(s) | Report | Review | Rework |
|---|---|---|---|---|
| 05.1 Discovery & Contract | `00e560a` | `step-1/REPORT.md` (+ `.json`) | `step-1/REVIEW.md` PASS | 0 |
| 05.2 Database | `8b3beb5`, rework `91c13f1` | `step-2/REPORT.md` (+ `.json`; `commit_sha` there is `8b3beb5`) | `step-2/REVIEW.md` R1 REWORK (REV-0521 P1, 0522 P2, 0523, 0524) → R2 PASS on `91c13f1` | 1 |
| 05.3 Domain Engine | `2bee979`, rework `64c71cc` | `step-3/REPORT.md` (+ `.json`; `commit_sha` there is `2bee979`) | `step-3/REVIEW.md` R1 REWORK (REV-0531 P1, 0532 P2, 0533, 0534) → R2 PASS on `64c71cc` | 1 |
| 05.4 Backend/API | `0a0b87a` | `step-4/REPORT.md` (+ `.json`) | `step-4/REVIEW.md` PASS | 0 |
| 05.5 UI | `816ff6e` | `step-5/REPORT.md` (+ `.json`) | `step-5/REVIEW.md` PASS | 0 |
| 05.6 Integration | `43a6b4f` | `step-6/REPORT.md` (+ `.json`) | `step-6/REVIEW.md` PASS | 0 |
| 05.7 Security & Ops | `62fdf31` | `step-7/REPORT.md` (+ `.json`) | `step-7/REVIEW.md` PASS | 0 |
| 05.8 Report & Review | report / docs commit (orchestrator) | `step-8/REPORT.md` (+ `.json`) | (this review) | — |

`REPORT.json` exists for every step. Verdicts by the independent reviewer (DEC-036); Gate acceptance is the employer's.

## 3. Cross-cutting requirements
| Area | Evidence | Status |
|---|---|---|
| DB: migration + FK/check/index + audit/outbox + rollback | 0046–0050; `test_phase05_migrations.py` (5 tests: round trips 0046–0049 and 0050, refusals with rows, with a v5.0 role holder, with a signal); `test_phase05_schema.py::test_phase05_constraint_index_and_trigger_names_follow_convention`, `::test_phase05_every_fk_is_indexed_minutes_numeric_and_stamps_utc`; S2 `10_db_roundtrip.log`; S7 rehearsal I / J (`step-7/logs/ci/rollback/phase05_I.json`, `phase05_J_forward.json`) | DONE; reverses with business rows are refused by design → restore from backup (**EMPLOYER** acknowledges) |
| API: OpenAPI compatibility, idempotency, auth, errors | `docs/api/openapi-draft.yaml` 0.15.0-draft (103 PHASE_05 operations on 80 paths, 101 routed, 2 PLANNED; `step-8/logs/openapi_phase05_count.log`); `test_api_phase05_contract.py::test_every_write_requires_an_idempotency_key`, `::test_every_versioned_write_requires_if_match`, `::test_unknown_record_read_is_404_never_500`, `::test_request_body_specs_equal_the_openapi_request_schemas` | DONE; **note:** 0.14.0 not purely additive vs. 0.13.0 planned schemas |
| UI: RTL, 4 sizes, a11y, role-sensitive, real screenshots | SC; E2E axe in 7 of 9 phase05 tests (`step-5/REPORT.md` §3); E2E «denied roles»; F7 | DONE (F7 all ≥ 95 %); REV-0553 Gregorian `datetime-local` inputs open |
| ENGINE: deterministic contract, golden tests, traceability | single CP-SAT worker, seed 5303; `test_phase05_engine_pure.py::test_solver_golden_syn_instance_is_optimal_reproducible_and_checked`, `::test_snapshot_hash_is_canonical`, `::test_property_every_plan_has_zero_person_and_machine_overlap` | DONE (synthetic) |
| SEC: RBAC/ABAC, threat analysis, redaction, secure logs, scan | `docs/security/PHASE_05_SECURITY_CHECKLIST.md` §0; `test_phase05_step7_privacy.py`, `test_phase05_step7_pii.py`; S7 `ci/11_security.log` | DONE (sign-off **EMPLOYER**; psycopg LGPL exception: auditor) |
| QA: unit / integration / E2E / race / property / migration / security + independent evidence | S1–S7, R1–R7; races `test_phase05_engine_races.py::test_result_write_waits_bounded_for_a_machine_lock_and_keeps_nothing`, `test_phase05_db_races.py::test_committed_allocation_first_then_retire_waits_and_is_refused`, `test_phase05_line_scope_races.py::test_downtime_record_is_refused_when_the_machine_moves_line_before_the_lock`, `test_phase05_integration.py::test_concurrent_consumers_raise_one_open_need_per_version_reason_and_serial` | PARTIAL until CF (one full CI on one clean commit, DEC-083) |

## 4. Gate criteria (PHASE_05.md «Gate پذیرش»)
| # | Criterion | Code | Tests | Evidence | Status |
|---|---|---|---|---|---|
| G-a | Zero person / machine overlap | `planning/solver.py` (NoOverlap per person and machine slot), `check_plan`, 0047 `ex_planning_committed_allocation_overlap` / `ex_planning_resource_allocation_overlap`, `phase05_allocation_resource_check` (slots ≤ approved, `FOR SHARE`) | `test_phase05_engine_pure.py::test_property_every_plan_has_zero_person_and_machine_overlap`, `::test_checker_finds_double_booking_wrong_window_missing_operation_and_precedence`, `::test_frozen_operations_keep_their_resources_busy`; `test_phase05_engine_services.py::test_gate_a_run_through_the_job_writes_allocations_without_any_overlap`; `test_phase05_schema.py::test_gate_a_no_resource_slot_overlap_within_a_run_and_estimates_only_unverified`, `::test_gate_a_committed_version_has_no_overlap_and_rows_only_while_unsealed`; `test_phase05_db_races.py::test_retire_first_then_committed_allocation_waits_and_is_refused` | S2 (+ rework 1); S3; R2 | DONE |
| G-b | WHAT_IF output separate from Commit | `planning/runs.py` (`decide_scenario_run`), `planning/apply.py`, `ck_planning_scenario_run_applied_committable`, `phase05_schedule_version_guard` | `test_phase05_engine_services.py::test_gate_d_what_if_is_never_approved_for_commit_nor_applied`; `test_phase05_schema.py::test_run_approval_is_never_by_the_scenario_creator_and_what_if_is_never_applied`, `::test_gate_b_schedule_version_only_from_an_approved_committable_run_with_approved_calendars`; vitest «labels a WHAT_IF result as never committing»; E2E «SCEN-01 (page 32)» | S2; S3; S5; SC `phase05-scenario-whatif-*` | DONE (the engine test names use the 05.3 lettering "gate_d" for this item) |
| G-c | Resource transfer effect on both lines | `planning/scenarios.py`, `planning/runs.py` (effects donor / receiver / net), 0047 transfer guard | `test_phase05_engine_services.py::test_gate_c_resource_transfer_effect_on_both_lines`; `test_phase05_schema.py::test_gate_c_transfer_approval_needs_effects_of_a_succeeded_run_of_its_scenario`; `test_api_phase05_flows.py::test_what_if_transfers_estimates_cancel_and_fasttrack` | S2–S4 | DONE (DEC-091 **PROVISIONAL**) |
| G-d | Timeout / cancel scenario safe | `planning/solver.py` (cancel polling, `map_status`), `planning/runs.py` (`cancel_scenario_run`, `fail_stale_runs`, short result transaction with `lock_timeout`), `jobs.service.cancel_for_owner` | `test_phase05_engine_services.py::test_gate_b_cancel_queued_running_and_after_the_search_keeps_nothing`, `::test_gate_b_time_limit_never_reports_optimal_and_a_stale_lease_fails_the_run`; `test_phase05_engine_pure.py::test_cancel_before_and_during_the_search_stops_without_a_plan`, `::test_tc14_status_mapping_a_limit_never_reports_optimal`; `test_phase05_schema.py::test_gate_d_cancelled_or_failed_run_keeps_no_allocation`; `test_phase05_engine_races.py::test_no_lock_is_held_during_the_search`, `::test_result_write_waits_bounded_for_a_machine_lock_and_keeps_nothing`; `test_api_phase05_flows.py::test_worker_command_status_and_stale_runs` | S2; S3 (+ rework 1, REV-0533); S4 | DONE (engine test names use the 05.3 lettering "gate_b" for this item) |
| G-e | Unapproved data never makes a firm commitment | `phase05_commitment_guard`, `planning/runs.py` (`firm_blockers`), `planning/snapshot.py` (PUBLISHED standards only, estimates only in WHAT_IF_UNVERIFIED, `TECHNICAL_DEFAULT_RULE_SET`) | `test_phase05_engine_pure.py::test_gate_e_unapproved_inputs_never_make_a_run_firm_eligible`; `test_phase05_engine_services.py::test_gate_e_apply_commits_a_version_with_tentative_commitments_only`, `::test_unknown_time_standard_blocks_commit_candidates_and_warns_in_what_if`; `test_phase05_schema.py::test_gate_e_firm_commitment_needs_eligible_run_published_standards_and_released_package`, `::test_estimates_exist_only_in_what_if_unverified_scenarios`; vitest «distinguishes TENTATIVE and FIRM commitments»; E2E «SOLVE-01 (pages 32 -> 31)» (TENTATIVE only) | S2; S3; S5 | DONE as refusal; **EMPLOYER:** a FIRM commitment on real data needs DEC-013 values + DEC-088 values + PUBLISHED standards (DEC-011 method sheet); today every commitment is TENTATIVE |
| G-f | No known open Critical / P0 | P1 REV-0521, REV-0531 closed; no P0 / P1 open (§8) | — | R2; R3 | DONE |
| G-g | No mandatory test FAIL / unexplained SKIP | no PHASE_05 golden needs private files; earlier-phase private goldens skip with a reason | — | CF: **CI 13/13 PASS on 7a6348b (unit 3060 passed / 8 skipped with reason / 0 failed; frontend 175; e2e 56+1; logs/ci_7a6348b/summary.md)** | PASS |
| G-h | Migrations reversible or approved compensation | round trips; rehearsal I / J; refusals by design (0048 with PHASE_05 rows or `capacity_solve` job runs, 0049 with a v5.0 role holder, 0050 with a signal / need) | `test_phase05_migrations.py::test_reverse_is_refused_while_phase05_rows_exist_and_the_database_stays_at_the_head`, `::test_0049_reverse_is_refused_while_a_user_holds_a_v50_role`, `::test_0050_reverse_is_refused_while_a_planning_signal_exists` | S2; S7 `12_ops.log` | DONE (**EMPLOYER** acknowledges) |
| G-i | Permission matrix approved | v5.0 seeded by 0049 under DEC-084 **PROVISIONAL** | `test_phase05_schema.py::test_matrix_v50_permissions_equal_the_planned_operations_with_the_same_mfa_flag`, `::test_matrix_v50_grants_are_the_section_13_cells_and_no_user_is_assigned`; `test_phase05_step7_privacy.py::test_migrated_phase05_grants_and_flags_equal_the_seed_constant`; `test_api_phase05_contract.py::test_role_by_operation_grid_of_matrix_v5` | S2; S4; S7 | **EMPLOYER** (confirm DEC-084) |
| G-j | CI report linked to the commit | CF on one commit | — | **CI 13/13 PASS on 7a6348b (unit 3060 passed / 8 skipped with reason / 0 failed; frontend 175; e2e 56+1; logs/ci_7a6348b/summary.md)** | PASS |
| G-k | Real, non-demo UI | real API on every page; closed actions show their reason; synthetic data labelled; WHAT_IF zone «تعهد نمی‌سازد» | E2E phase05 (9 tests) | S5–S7; SC | DONE (page 33 capacity section not built, §6) |
| G-l | Whole scope traceable | this file | — | — | DONE |
| G-m | Employer and auditor acceptance; checklist signed | sign-off rows blank on purpose | — | `docs/security/PHASE_05_SECURITY_CHECKLIST.md` | **EMPLOYER** |

## 5. Acceptance cases
### 5.1 GLOBAL_ACCEPTANCE_CASES (minimum_phase 5, + TIME-01)
| Case | Expected | Tests | Evidence | Status |
|---|---|---|---|---|
| PLAN-01 forecast promoted to commitment | zero double demand count | `test_phase05_engine_pure.py::test_qa30_forecast_10000_order_2000_total_stays_10000`, `::test_rev0531_non_overlapping_lines_count_the_excess_once_as_firm`, `::test_property_consumption_never_exceeds_forecast_or_order`; `test_phase05_engine_services.py::test_rev0531_overlapping_forecast_lines_are_refused_and_the_excess_counts_once`; `test_phase05_schema.py::test_plan01_consumption_once_per_line_never_beyond_forecast_and_append_only`; E2E «PLAN-01 (page 30)» | S2; S3; S5 | DONE (DEC-089, REV-0535 **PROVISIONAL**) |
| PLAN-02 shared machine scheduled twice | solver rejects conflict | see G-a; `test_phase05_engine_pure.py::test_checker_finds_double_booking_wrong_window_missing_operation_and_precedence` (`RESOURCE_DOUBLE_BOOKED`) | S2; S3 | DONE |
| PLAN-03 resource moved to destination | donor effect calculated and approved | see G-c (`TRANSFER_EFFECT_NOT_COMPUTED` refusal) | S3; S4 | DONE |
| PLAN-04 FastTrack long-running orders | no starvation and audit | `test_phase05_engine_services.py::test_fasttrack_is_simulated_in_what_if_only_and_approval_stays_closed`; `test_phase05_schema.py::test_plan04_fasttrack_one_open_request_impact_run_and_maker_checker`; E2E «FT-01 (page 31)» | S3; S5 | PARTIAL: audit DONE; "no starvation" not testable while approval is closed (DEC-014; cap / ageing / freeze values **EMPLOYER**) |
| TIME-01 (consumer side) | unapproved standard cannot commit capacity | `test_phase05_engine_services.py::test_unknown_time_standard_blocks_commit_candidates_and_warns_in_what_if` | S3 | DONE |

### 5.2 Time / capacity cases (TC/07)
| Case | Tests | Status |
|---|---|---|
| TC08 shared machine | see G-a / PLAN-02 | DONE |
| TC09 transfer | see G-c / PLAN-03 | DONE |
| TC10 skill eligibility | `planning/snapshot.py` (APPROVED TRAINED validities covering the whole horizon; a LEARNER is never a substitute); `test_phase05_engine_pure.py::test_no_candidate_means_unscheduled_never_an_invented_resource` (no skilled person → unscheduled) | PARTIAL: no dedicated test for an expired or LEARNER skill found by this trace |
| TC11 maintenance | `planning/capacity.py::downtime_cuts`; `test_api_phase05_flows.py::test_machine_register_slots_downtime_and_release`; E2E «MNT-01 (page 51)» | PARTIAL: see B5 (minutes removed by a downtime not asserted in a backend test) |
| TC12 shift calendar | `test_phase05_engine_pure.py::test_crew_rotation_follows_the_cycle_from_valid_from`, `::test_window_algebra_merge_subtract_clip`; `test_phase05_engine_services.py::test_capacity_read_model_counts_approved_calendars_only` | DONE (synthetic calendar; real values **EMPLOYER**, DEC-013 / DEC-034) |
| TC13 WIP / holding | `test_phase05_engine_services.py::test_tool_and_rack_requirements_are_not_modelled_and_labelled`; unverified constraints MATERIAL / QUALITY_HOLD / WIP_PROGRESS (`test_phase05_schema.py::test_gate_e_firm_commitment_needs_eligible_run_published_standards_and_released_package`) | CARRIED: material / QC hold PHASE_06 / 08 (C-164, C-165); tool capacity not modelled (C-167) |
| TC14 solver timeout | see G-d | DONE |
| TC19 proposed vs approved capacity | `test_phase05_engine_services.py::test_unknown_time_standard_blocks_commit_candidates_and_warns_in_what_if`; vitest «labels a WHAT_IF result as never committing»; E2E «SCEN-01 (page 32)» | DONE |
| TC24 end-to-end | E2E «SOLVE-01 (pages 32 -> 31)» (scenario → solve → approve → apply → schedule) | PARTIAL: PHASE_05 segment only; production / QC / SWU are PHASE_07 / 08 |

### 5.3 29_36 QA (pages 30–32)
| QA | Tests / evidence | Status |
|---|---|---|
| 30 forecast 10000 + firm 2000 → total 10000 | `test_phase05_engine_pure.py::test_qa30_forecast_10000_order_2000_total_stays_10000` | DONE |
| 30 free stock of A not counted for A+ / reserved + free not double counted | — | CARRIED (PHASE_06, C-163) |
| 31 FastTrack keeps the cutting queue and the freeze | `test_phase05_engine_pure.py::test_frozen_operations_keep_their_resources_busy`; `test_phase05_engine_services.py::test_repair_carries_frozen_operations_and_supersedes_the_version` | PARTIAL: freeze window value not approved (DEC-088, 0 today); FastTrack approval closed |
| 31 shared machine, no double booking | see G-a | DONE |
| 32 two workers moved → both lines change, net computed | see G-c | DONE |
| 32 Scenario Draft does not change the live plan | see G-b | DONE |

### 5.4 45_52 QA 51 (PHASE_05 part)
| Item | Tests | Status |
|---|---|---|
| breakdown affects the capacity calendar | E2E «MNT-01 (page 51)»; `planning/capacity.py::downtime_cuts` | PARTIAL (see B5) |
| machine state change evaluated against the plan | `test_phase05_db_races.py::test_committed_allocation_first_then_retire_waits_and_is_refused`; `test_api_phase05_flows.py::test_machine_register_slots_downtime_and_release` (`MACHINE_IN_COMMITTED_SCHEDULE`) | DONE |
| expired measuring instrument not valid for QC | — | CARRIED (PHASE_07 / 08, C-158) |
| four widths, right sidebar, no unwanted overflow | SC `phase05-machines-*`; F7 page 51 | DONE |

### 5.5 Security tests (time_capacity 06)
| # | Test | Tests | Status |
|---|---|---|---|
| 7 | solver timeout / kill is never an approved scenario | see G-d; `test_phase05_schema.py::test_tc14_solver_honesty_time_limit_never_optimal_and_gap_stored` | DONE |
| 8 | calendar conflict never forced to release by an unauthorised role | `test_phase05_schema.py::test_calendar_revision_maker_checker_content_and_one_approved_per_date`; `test_phase05_step7_privacy.py::test_mfa_operations_need_a_fresh_step_up_over_http`; no override operation exists in the contract | DONE |
| 10 | API access analysis per route / version / resource, IDOR | `test_phase05_step7_privacy.py::test_every_routed_phase05_path_and_method_is_an_implemented_contract_operation`, `::test_scope_every_role_and_every_phase05_operation`; `test_phase05_line_scope_races.py::test_absence_cancel_is_refused_when_the_member_moves_line_before_the_lock` | DONE |
| 3 | technical admin gets no confidential HR data | `test_phase05_schema.py::test_inv_05_14_no_swu_cost_price_salary_or_hr_column`; `test_phase05_step7_privacy.py::test_no_hr_contact_or_reason_column_in_the_roster_tables`, `::test_no_personal_property_and_no_export_in_phase05_responses` | DONE |
| 6 | CSV formula injection in export | `test_phase05_step7_privacy.py::test_no_personal_property_and_no_export_in_phase05_responses` | N/A: PHASE_05 has no export (C-199) |

## 6. UI pages
| Page | Implementation (route) | Screenshots (SC) | Fidelity F7 (1440 / 1180 / 768 / 390) | Status |
|---|---|---|---|---|
| 3 Planning control tower | `PlanningTowerPage.tsx` (`#/planning`) | `phase05-tower-*` | 96.9 / 97.0 / 96.5 / 96.2 | DONE (PHASE_06 / 07 parts honest «در دست ساخت»; AT_RISK threshold undecided) |
| 30 Programs | `ProgramsPage.tsx` (`#/planning/programs`) | `phase05-programs-*` | 97.9 / 98.4 / 97.6 / 98.5 | DONE (aggregate BOM / net requirement closed, DEC-015) |
| 31 Detailed schedule | `SchedulePage.tsx` (`#/planning/schedule`) | `phase05-schedule-*` | 97.2 / 97.9 / 98.3 / 98.8 | DONE (freeze chip «تصویب نشده»; repair-need queue not shown) |
| 32 Capacity simulator | `ScenariosPage.tsx` (`#/planning/scenarios`) | `phase05-scenario-whatif-*` | 96.9 / 97.1 / 97.4 / 97.6 | DONE (staff slider rejected C-155; SWU DEC-012; REV-0538 «—» for non-roster readers) |
| 33 Order / engineering changes | unchanged (`#/changes`) | — | 98.0 / 95.7 / 98.8 / 98.3 (PHASE_02 page) | PARTIAL: C-184 capacity section of `getChangeRequestImpact` not built |
| 51 Machines (PHASE_05 part) | `MachinesPage.tsx` (`#/maintenance/machines`) | `phase05-machines-*` | 96.8 / 97.6 / 97.8 / 97.4 | DONE (calibration / orders / spare parts PHASE_07 / 08) |
| Calendar editor (no catalogue page) | `CalendarsPage.tsx` (`#/resources/calendars`) | `phase05-calendar-*` | not measured (no mockup) | DONE (rotation kept on copy, not editable) |
| Denied roles | nav + server 403 / 404 | E2E «denied roles» | — | DONE |

Mockup sign-off for pages 3 / 30 / 31 / 32 / 51 (DEC-061, requested in `docs/discovery/PHASE_05_DISCOVERY.md` §8): no record in `docs/ui/MOCKUP_SIGNOFF.md` — **EMPLOYER**.

## 7. Decisions relevant to PHASE_05
- APPROVED earlier and used here: DEC-011 (a) (standards closed until the method sheet is signed), DEC-036, DEC-061, DEC-083.
- PROVISIONAL (DEC-068 default): PHASE_05 start (2026-12-19 10:52 UTC); DEC-084 … DEC-093 option (a), DEC-013 / DEC-014 / DEC-034 option (a), DEC-012 option (b) (card 2026-12-19 11:38 UTC, applied 13:42 UTC, `control/decisions/DEC-084_PHASE05_PACKET.md`); REV-0538 and REV-0560 choices (DECISION_LOG 2026-12-21).
- Pending employer answers (asked in chat 2026-12-21): factory calendar / shift values (DEC-013 / DEC-034 questions).
- OPEN, later phases: DEC-015, DEC-016, DEC-017 (PHASE_06), DEC-033 (PROPOSED).

## 8. Review issues raised in PHASE_05
- **P1, closed:** REV-0521 (05.2, `91c13f1`), REV-0531 (05.3, `64c71cc`).
- **P2, closed:** REV-0522 (`91c13f1`), REV-0532 (`64c71cc`), REV-0560 (05.6 review, fixed in `62fdf31`), REV-0562 of the 05.7 review (decision-log entry, `7d87c8a`).
- **P3, closed:** REV-0523 (`91c13f1`), REV-0524 (05.3), REV-0525 (05.3; confirmed in 05.7), REV-0533, REV-0534 (`64c71cc`), REV-0535, REV-0536 (`0a0b87a`), REV-0537, REV-0539, REV-0551, REV-0552, REV-0554 (`43a6b4f`), REV-0538, REV-0561 (`62fdf31`).
- **P3, open:** REV-0501 / REV-0502 (05.1 log notes), REV-0526 (no more in-place edits of 0046–0050 once applied to a shared / pilot DB), REV-0540 (stray file outside the repo, delete by hand), REV-0553 (Gregorian `datetime-local` inputs), REV-0562 of the 05.6 review (screenshot build stamp = parent commit), REV-0563 of the 05.6 review (package supersede "different route" covered by a monkeypatch only), REV-0563 of the 05.7 review (note only).
- **Numbering note:** REV-0562 and REV-0563 were used in both the 05.6 and the 05.7 review for different items; they are cited above with their step.

## 9. Mandatory outputs
| Output | Where |
|---|---|
| CHANGELOG | `CHANGELOG.md` PHASE_05 section (05.4, 05.5, 05.6 and 05.8 entries added in 05.8) |
| Migration IDs | 0046–0050 (`docs/db/ERD.md` §10.1; row 0050 added in 05.8) |
| Updated ERD / OpenAPI | `docs/db/ERD.md` §10; `docs/api/openapi-draft.yaml` 0.15.0-draft; `docs/api/API_RUNTIME.md` §20–22 |
| Diff | `git diff 94fe727 7a6348b -- backend frontend` (128 files, +46726 / −760; `step-8/logs/phase_diff.log`) |
| tests.xml / logs | per-step logs S1–S7; CF junit XML: **CI 13/13 PASS on 7a6348b (unit 3060 passed / 8 skipped with reason / 0 failed; frontend 175; e2e 56+1; logs/ci_7a6348b/summary.md)** |
| Security artifacts | S7 `step-7/logs/ci/secret_scan.json`, `pip_audit_runtime.json`, `licences.json`, `roles/roles_check.json`; `docs/security/PHASE_05_SECURITY_CHECKLIST.md` |
| UI screenshots | SC; F7 shots (`reports/phase-05/step-7/fidelity/shots/`, 46 JPG: 23 pages × 1440 / 390) |
| Recorded conflicts | `docs/discovery/PHASE_05_DISCOVERY.md` §3 C-146 … C-200; risks R-77 … R-94 (`docs/discovery/RISKS.md`) |
| Evidence links | this file |
| Signed checklist | **EMPLOYER** (blank sign-off rows) |
| New decisions | `control/decisions/DECISION_LOG.md` 2026-12-19 / 2026-12-21; `control/decisions/DEC-084_PHASE05_PACKET.md` |
| Rollback | `docs/ops/ROLLBACK.md` §3e, `docs/ops/BACKUP_RESTORE.md` §10, `PHASE_REPORT.md` §8, each step's REPORT |

## Path check
Every backticked repository path and every `file::test` in this file was resolved by a script on 2026-12-21 (paths
with `step-n/`, `logs/`, short module names or a trailing `*` are relative and were resolved against
`reports/phase-05/`, `backend/platform_core/` or a glob); E2E titles were matched as substrings of
`frontend/e2e/phase05.spec.ts` and vitest titles of `frontend/src/phase05.test.tsx`. Result:
`reports/phase-05/step-8/logs/trace_map_path_check.log`.
