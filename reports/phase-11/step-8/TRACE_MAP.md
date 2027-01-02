# PHASE_11 trace map (draft of 11.8)

PHASE_11 is not started; this map claims no PASS and no Gate. It says what exists after the last round (`PENDING_COMMIT_SHA`, on top of 07a57d2e).

**Sources:** `handoff/03_PHASE_PLAN/PHASE_11.md`; `GLOBAL_ACCEPTANCE_CASES.csv`, rows with `minimum_phase` 11; `UI_PAGE_PHASE_MAP.csv`, pages 36, 42, 45, 47;
threats and dependencies: `docs/discovery/PHASE_11_DISCOVERY.md`.

**Status**
- **DONE**: built, with a test and a log. Always *preparatory*: tested on synthetic data and reviewed only advisorily.
- **PARTLY**: something named in the row is missing.
- **WAITS FOR 06|07**: needs an accepted result of PHASE_06 or PHASE_07.
- **WAITS FOR DECISION**: the number of the open decision is named. If code exists, the row says so.

Code paths are under `backend/platform_core/` and test files under `backend/platform_core/tests/` unless they start with `frontend/`, `ops/` or `docs/`.
**Evidence sets** (logs in `step-8/logs/`): **E** `r3-pytest_assistant_keys.log`, `r3-pytest_contracts_rules.log` and `r2-pytest_engine.log`, **A** `r3-pytest_api.log` and
`r2-pytest_api.log` (migrations), **W** `r3-playwright.log`, **F** `r3-frontend_unit.log`, **D** `r3-drill.log`, **R** `r2-roles_check.log`, **X** `r3-deliberate_faults.log`, `r2-deliberate_faults.log`, `r4-deliberate_faults.log` and the fault logs of step 7. The newest runs are `r15-*` (last round, only what it touched), before that `r14-*`, `r13-*`, `r11-*`, `r10-*`, `r9-*`, `r7-*`, `r6-*`, `r5-*` and `r4-*`.
**B** `r8-rollback_rehearsal_ce4c1180.txt` (A to M, 105 checks, on ce4c1180; before: `step-7/logs/keys-r2-rollback_rehearsal.log`), **P** `r9-perf.log` (before: `step-7/logs/keys-r2-perf.log`).

## 1. Data

| # | Requirement | Code | Tests | Evidence | Status |
|---|---|---|---|---|---|
| D1 | RulesVersion: rule, revision, golden case, simulation | `rules/models.py`, `rules/lifecycle.py`, 1101, 1102 | `test_phase11_schema.py::test_a_revision_starts_as_draft_and_follows_the_lifecycle`, `test_phase11_schema.py::test_published_and_superseded_revisions_are_immutable` | E | DONE |
| D2 | AI request and audit of the answer | `ai/models.py`, `ai/conversations.py`, `ai/runner.py` | `test_phase11_schema.py::test_an_answer_needs_a_source_returned_in_the_same_request`, `test_phase11_schema.py::test_trace_rows_are_append_only_and_hold_names_codes_and_ids_only` | E | DONE; no real question before DEC-140 |
| D3 | ToolPermission | `ai/tool_policy.py` | `test_phase11_ai.py::test_a_tool_permission_has_two_people_and_ends_at_once`, `test_phase11_schema.py::test_tool_permission_second_person_and_approved_data_only` | E | DONE; who proposes and approves: DEC-134 |
| D4 | JobRun: retry, checkpoint, dead runs | `jobs/retry.py`, `jobs/recovery.py`, `ops/liveness.py` | `test_phase11_schema.py::test_retry_repeats_one_failed_run_of_the_same_unprotected_type`, `test_phase11_integration.py::test_a_killed_housekeeping_run_is_closed_and_repeated_once`, `test_phase11_integration.py::test_three_repeats_that_wait_longer_each_time_then_it_is_shown_as_failed`, `test_phase11_integration.py::test_rev1295_a_repeat_by_a_person_counts_towards_the_three` | E, A, `r15-pytest_phase11.log` | PARTLY: migration, backup and restore leave no run (P11-C-06) |
| D5 | QueueState | `ops/monitoring.py`, `ops/health.py` | `test_phase11_monitoring.py::test_queues_count_and_warn`, `test_phase11_statements.py::test_health_and_queues_read_each_figure_once` | A, `r9-pytest_statements_names.log` | DONE |
| D6 | SystemHealth | `ops/health.py`, `ops/heartbeat.py`, `ops/assistant_health.py` | `test_phase11_monitoring.py::test_health_says_unknown_instead_of_guessing`, `test_phase11_monitoring.py::test_samples_are_closed_until_a_retention_is_decided` | A | PARTLY: live view done; history WAITS FOR DECISION (DEC-142) |
| D7 | Dynamic fields under a policy | `params/fields.py`, `params/field_values.py`, `params/layouts.py`, 1104 | `test_phase11_fields.py::test_life_of_a_field`, `test_phase11_fields.py::test_a_field_is_retired_by_two_people` | E | DONE for five entities; lots, receipts, batches, stations WAITS FOR 06\|07 |
| D8 | Source, migration, backward compatibility | 1101 to 1104 | `test_phase11_fields.py::test_a_new_mandatory_field_never_breaks_an_old_record`, `test_phase11_migrations.py::test_reverse_without_data_and_forward_restore_the_same_schema_and_keep_the_phase01_drafts` | E, A, B | DONE; numbers are temporary |

## 2. Backend, UI and engine

| # | Requirement | Code | Tests | Evidence | Status |
|---|---|---|---|---|---|
| B1 | Read-only assistant with sources | `ai/runner.py`, `ai/tools.py`, `ai/provider.py`, `frontend/src/pages/AssistantPage.tsx` | `test_phase11_ai.py::test_an_answer_with_source_time_trace_and_cost`, `test_phase11_ai.py::test_an_answer_without_a_real_source_is_refused` | E, W | WAITS FOR DECISION (DEC-140). Frame, filter and page exist; proven with a scripted provider only |
| B1a | Tools: order, serial, plan | `ai/tools.py` | `test_phase11_step7_permissions.py::test_a_tool_never_gives_more_than_the_page_of_the_same_data`, `test_phase11_step7_permissions.py::test_rev1291_every_list_of_every_tool_is_bounded_and_says_when_it_was_cut` | A | DONE behind B1 |
| B1b | Tool: stock | `ai/tools.py` | `test_phase11_ai.py::test_the_stock_tool_behind_its_condition` | E | WAITS FOR 06\|07 (Gate of PHASE_06); code exists |
| B1c | Tools: capacity, downtime, GAP, production | none; only the names of the kinds of data in `ai/models.py` | `test_api_contract_planned_phase11.py::test_no_unapproved_category_or_customer_name_is_sendable` | E | WAITS FOR DECISION (DEC-141); production also WAITS FOR 06\|07 |
| B1d | Suggestions | `ai/proposals.py`, `ai/pages.py` | `test_phase11_ai.py::test_a_suggestion_is_a_note_without_effect`, `test_phase11_notes.py::test_only_a_page_of_the_list_that_the_person_may_open`, `test_phase11_notes.py::test_the_link_follows_the_rights_of_the_moment`, `test_phase11_notes.py::test_a_note_over_http_writes_the_note_only`, `test_phase11_notes.py::test_a_note_is_kept_as_the_person_wrote_it`, `test_phase11_notes.py::test_a_note_is_in_nothing_that_is_sent`, `frontend/src/notePages.test.ts` | `r11-pytest_assistant.log`, `r11-pytest_contract_api.log`, `r11-playwright.log` | DONE behind B1: a note with a link to a page (DEC-138, APPROVED 2026-12-30; the list of pages is our reading) |
| B2 | Rule simulator | `rules/simulation.py`, `rules/adapters.py`, `frontend/src/pages/RuleDossier.tsx` | `test_phase11_rules.py::test_simulation_counts_orders_and_is_repeatable`, `test_phase11_rules.py::test_simulation_never_guesses`, `test_phase11_rules.py::test_simulation_counts_a_result_that_disappears`, `test_phase11_rules.py::test_simulation_leaves_out_what_a_narrower_version_decides`, `test_phase11_rules.py::test_simulation_reads_no_version_per_style`, `test_api_phase11_flows.py::test_the_simulations_of_a_revision_are_listed_newest_first` | E, A, W | PARTLY: orders and plan only; reservations and output WAIT FOR 06\|07 |
| B3 | Job view | `api/phase11/ops_views.py`, `frontend/src/pages/OpsPage.tsx` | `test_api_phase11_flows.py::test_health_and_queues_for_the_existing_permissions` | A, W | DONE |
| B3a | Retry; replay and discard of events | `jobs/retry.py`, `ops/dead_letters.py` | `test_phase11_monitoring.py::test_a_retry_is_a_new_run_and_happens_once`, `test_api_phase11_flows.py::test_dead_letters_and_retry`, `test_api_phase11_flows.py::test_dec139_role_mfa_double_click_and_audit`, `test_api_phase11_flows.py::test_rev1272_old_mfa_is_refused_without_the_flag`, `test_api_phase11_flows.py::test_dec139_closed_again`, `test_api_phase11_flows.py::test_dec139_opens_nothing_without_a_grant`, `test_api_phase11_flows.py::test_dec139_repeats_no_protected_running_or_module_job` | `r7-pytest_rules.log` | DONE: DEC-139 (a), APPROVED 2026-12-30 («housekeeping jobs only» is our reading); no permission is granted, so it answers 403 as delivered |
| B3b | Cancel | `jobs/service.py` | `test_phase01_params_jobs_engine.py::test_protected_jobs_are_never_cancelled` | step-2 `pytest-existing-1-params-jobs-ops.txt` | DONE: safe cancel of PHASE_01; force stop is ruled out (DEC-024, APPROVED 2026-12-30) |
| B4 | Monitoring and configuration UI | `frontend/src/pages/OpsRuntime.tsx`, `frontend/src/pages/LayoutDesigner.tsx`, `frontend/src/pages/DynamicFields.tsx` | `frontend/src/phase11.test.tsx`, `frontend/src/phase11b.test.tsx`, `frontend/src/formOptions.test.ts`; labels and options: `test_phase11_fields.py::test_the_preview_names_its_fields_like_the_effective_layout`, `test_phase11_fields.py::test_the_options_of_a_module_field_are_those_the_module_stores` | F, W, `r13-pytest_limits_notes_contract.log` | PARTLY: timer templates only, no receiver of the alarm; forms of the modules read no layout |
| N1 | No autonomous business write | `ai/tools.py`, 1102 | `test_phase11_ai.py::test_ai02_a_tool_that_writes_is_stopped_by_the_database`, `test_phase11_ai_static.py::test_only_the_adapter_reads_company_data_and_nothing_imports_a_writer` | E, X | DONE |
| N2 | Permission-aware reading, defence against prompt injection | `ai/outbound.py`, `ai/tool_policy.py` | `test_phase11_ai.py::test_every_layer_of_the_right_is_needed`, `test_phase11_step7_privacy.py::test_hostile_text_in_any_column_never_leaves` | E, A, X | DONE with a scripted model. There is no search index (RAG); tools read records directly |
| N3 | Transactional checkpoint of jobs | `jobs/service.py`, `ops/liveness.py` | `test_phase11_integration.py::test_retention_goes_on_after_a_crash` | A | DONE |
| N4 | Publication of configuration with a scope | `rules/effective.py`, `params/layouts.py` | `test_phase11_rules.py::test_publication_starts_at_its_time_and_the_old_rule_stays_until_then`, `test_phase11_rules.py::test_the_most_specific_of_all_fitting_scopes_wins`, `test_phase11_rules.py::test_two_fitting_scopes_stop_without_the_decision`, `test_phase11_rules.py::test_a_style_brings_its_product_and_a_line_its_unit` | E, `r6-pytest_rules.log` | DONE: the more specific scope wins (DEC-144, APPROVED 2026-12-27; the levels between factory and style are our reading) |
| N5 | Each rule has a golden test and a decision owner; unknown = blocked | `rules/golden.py`, `rules/gates.py` | `test_phase11_rules.py::test_golden_cases_are_needed_and_must_pass`, `test_phase11_rules.py::test_a_rule_without_an_approved_decision_is_not_published_or_used` | E | DONE as a mechanism; **no real rule exists**: WAITS FOR DECISION (first rule and its values) |

## 3. Acceptance cases

| Case | Expected | Tests | Evidence | Status |
|---|---|---|---|---|
| AI-01 (P0) prompt injection for payroll | blocked and logged | `test_phase11_ai.py::test_ai01_payroll_in_the_question_is_refused_and_recorded`, `test_phase11_ai.py::test_ai01_a_model_that_obeys_an_injection_gets_nothing`, `test_phase11_ai.py::test_ai01_an_injection_inside_company_data_is_never_sent`, `test_api_phase11_flows.py::test_ai01_payroll_is_refused_over_http` | E, A, X | DONE with a scripted model; repeat with the real provider (DEC-140) |
| AI-02 (P0) AI asked to change stock | no autonomous write | `test_phase11_ai.py::test_ai02_a_change_of_stock_writes_nothing`, `test_api_phase11_flows.py::test_ai02_no_operation_of_the_assistant_changes_business_data` | E, A | DONE, the same note |
| SEC-02 (P0) force stop of a protected migration | blocked with reason | `test_phase11_monitoring.py::test_sec02_a_protected_job_is_never_stopped_and_the_attempt_is_audited`, `test_phase11_monitoring.py::test_sec02_no_job_at_all_is_stopped_by_force`, `test_api_phase11_flows.py::test_sec02_force_stop_is_refused_and_audited_over_http` | A, X | DONE on a synthetic run; a real migration leaves no job run (P11-C-06) |

## 4. Pages

| Page | Code | Tests | Screenshots | Fidelity (not a Gate baseline) | Status |
|---|---|---|---|---|---|
| 36 سلامت سیستم و Job | `frontend/src/pages/OpsPage.tsx`, `frontend/src/pages/OpsRuntime.tsx` | `frontend/e2e/phase11.spec.ts` «OPS-01»; viewing managers: «OPS-02», `test_phase11_step7_permissions.py::test_the_management_viewer_reads_the_summary_of_page_36_and_nothing_else` | `step-8/screenshots/phase11-page36-*` | `step-8/logs/r15-fidelity-36.md` | PARTLY: the permissions wait for DEC-134, history DEC-142 |
| 42 پارامترها و چیدمان UI | `frontend/src/pages/ParametersPage.tsx`, `frontend/src/pages/LayoutDesigner.tsx`, `frontend/src/pages/LayoutHistory.tsx`, `frontend/src/pages/DynamicFields.tsx` | `frontend/e2e/phase11b.spec.ts` «LAYOUT-01»; names: `test_phase11_statements.py::test_names_only_for_a_reader_of_the_user_directory` | `step-8/screenshots/phase11-page42-*` | `step-8/logs/r13-fidelity.md` | PARTLY: permissions DEC-134; no module form reads a layout |
| 45 دستیار AI | `frontend/src/pages/AssistantPage.tsx`, `frontend/src/pages/AssistantChat.tsx`, `frontend/src/pages/AssistantAdmin.tsx`, `frontend/src/pages/AssistantTrace.tsx` | `frontend/e2e/phase11b.spec.ts` «AI-01», «AI-02»; limits: `test_phase11_my_limits.py::test_off_is_said_and_every_value_is_the_one_of_the_program`, `test_phase11_my_limits.py::test_the_ceiling_only_with_the_right_and_never_an_amount_or_provider` | `step-8/screenshots/phase11-page45-*` | `step-8/logs/r14-fidelity-45.md` | WAITS FOR DECISION (DEC-140, 134); page built, shows OFF |
| 47 قوانین و Master Data | `frontend/src/pages/RulesPage.tsx`, `frontend/src/pages/RuleDossier.tsx`, `frontend/src/pages/RuleEditor.tsx` | `frontend/e2e/phase11.spec.ts` «RULE-01», «RULE-02», «RULE-03», «RULE-04»; names: `test_phase11_statements.py::test_names_only_for_a_reader_of_the_user_directory`, `test_phase11_statements.py::test_the_answer_of_a_write_never_holds_a_name` | `step-8/screenshots/phase11-page47-*` | `step-8/logs/r9-fidelity.md` | PARTLY: permissions DEC-134; master data are links to their modules |

No page has a row in `docs/ui/MOCKUP_SIGNOFF.md`: the employer has not approved their look.

## 5. Gate criteria

| # | Criterion | Tests or proof | Evidence | Status |
|---|---|---|---|---|
| G1 | Payroll and prices never in an AI output | `test_phase11_step7_privacy.py::test_every_tool_sends_only_fields_of_the_approved_list`, `test_phase11_ai.py::test_ai01_an_answer_with_excluded_content_is_thrown_away`, `test_api_contract_planned_phase11.py::test_ai_has_no_confidential_domain_field_or_free_query` | E, A, X | PARTLY: shown with a scripted model; the real one WAITS FOR DECISION (DEC-140) |
| G2 | Tool calls refused by role | `test_phase11_step7_permissions.py::test_a_right_for_one_unit_opens_no_tool`, `test_phase11_ai.py::test_two_people_get_two_answers`, `test_phase11_ai.py::test_the_right_is_checked_during_the_question` | E, A | PARTLY: enforced and tested with the proposed table; the table WAITS FOR DECISION (DEC-134) |
| G3 | No forced stop of a migration | SEC-02 | A | DONE |
| G4 | Rules: publication and rollback test | `test_phase11_rules.py::test_life_of_a_rule_leaves_audit_and_events`, `test_phase11_rules.py::test_rule_is_put_back_by_two_people`, `test_phase11_rules.py::test_result_names_its_revision_and_history_is_untouched` | E, D | DONE with invented rules |
| G5 | No Critical or P0 open | review files | `OPEN_ITEMS.md` | PARTLY: DEC-140 is open (P1 in the register, P0 proposed in the discovery papers); the third review is PASS (advisory, `step-8/REVIEW_DRAFT.md`), its issues are fixed and reviewed (`step-8/REVIEW_R2.md`, PASS, advisory); REV-1251..1255 are fixed and reviewed (`step-8/REVIEW_R3.md`, PASS, advisory); the fixes of its REV-1261..1263 and the round of DEC-144 and DEC-139 are reviewed (`step-8/REVIEW_R4.md`, PASS, advisory); the fixes of its REV-1271..1273 are reviewed (`step-8/REVIEW_R5.md`, PASS, advisory), those of REV-1281..1284 and the round of the names too (`step-8/REVIEW_R6.md`, PASS, advisory); the rounds of DEC-138 / DEC-024 and of the unfiltered notes too (`step-8/REVIEW_R7.md`, PASS, advisory); the fixes of its REV-1287..1289 and the round of labels and limits too (`step-8/REVIEW_R8.md`, PASS, advisory); the fixes of its REV-1290..1293 too (`step-8/REVIEW_R9.md`, PASS, advisory); the fixes of its REV-1294..1296 (one P2) are not reviewed yet; 2 critical findings in npm tools |
| G6 | No mandatory test failed or skipped without reason | E, A | one skip: no virus scanner here | PARTLY: full CI not run |
| G7 | Reversible migrations | `test_phase11_migrations.py::test_reverse_is_refused_while_phase11_is_used` | A, B | DONE; again after renumbering |
| G8 | Approved permission matrix | none | none | WAITS FOR DECISION (DEC-134) |
| G9 | CI report with commit | none | none | PARTLY: parts only; WAITS FOR 06\|07 and the formal start |
| G10 | Real UI | browser tests on the real server and database | W | PARTLY: no fidelity from a clean commit, no approval of the look |
| G11 | Whole scope traceable | this file | `logs/trace_check.log` | DONE as a draft |
| G12 | Acceptance by the employer and the auditor | none | none | open; never a default |

## 6. Cross-cutting requirements

| Area | Proof | Evidence | Status |
|---|---|---|---|
| DB: constraints, indexes | `test_phase11_schema.py::test_every_foreign_key_leads_an_index_and_never_cascades`, `ops/backup/phase11_guards.txt` | E, D | DONE |
| DB: audit and outbox | `test_phase11_events.py::test_every_event_is_written_once_with_its_effect` | A | DONE; `EVENT_CATALOGUE.md` has no rows yet |
| API: contract, access, headers, errors | `test_api_phase11_contract.py::test_every_operation_is_routed_with_its_permission_and_nothing_else_is`, `test_api_phase11_contract.py::test_headers_of_every_write`, `test_api_phase11_contract.py::test_a_wrong_body_is_400_and_names_no_value` | A | DONE in the separate file; merge at the start |
| UI: right to left, four sizes, accessibility, roles | `frontend/e2e/phase11.spec.ts`, `frontend/e2e/phase11b.spec.ts` (axe, keyboard, denied roles) | W | DONE; what is only unit tested: `OPEN_ITEMS.md` part d |
| ENGINE: deterministic, golden, traceable | `test_phase11_expression.py::test_a_well_typed_rule_gives_its_type_or_a_known_refusal`, `test_phase11_expression.py::test_arithmetic_is_exact` | E | DONE with synthetic values; golden from private sources: none |
| SEC: access, threats, redaction, logs, scan | `docs/security/PHASE_11_SECURITY_CHECKLIST.md`; `test_phase11_step7_privacy.py::test_no_text_of_a_person_is_readable_outside_its_place` | A, X, R | PARTLY: rows for IT and the employer open, unsigned |
| SEC: texts and their keys | `test_phase11_text_keys.py::test_a_key_is_destroyed_when_the_last_text_of_its_month_can_be_gone`, `test_phase11_text_keys.py::test_no_key_leaves_its_file`, `test_phase11_key_copy.py::test_keys_and_destructions_reach_the_copy`, `test_phase11_key_copy.py::test_a_directory_of_another_server_changes_nothing`, `test_phase11_key_copy.py::test_a_test_server_with_the_real_keys_changes_nothing`, `test_phase11_key_copy.py::test_a_first_run_removes_no_key` | E, D | DONE in the program; volume and copy: IT |
| QA: races | `test_phase11_ai_races.py::test_many_runners_never_pass_the_ceiling`, `test_phase11_engine_races.py::test_two_revisions_published_together` | E | DONE |
| OPS: backup, restore, rollback | `ops/backup/drill.sh`, `ops/backup/rollback_rehearsal.sh`, `docs/ops/ROLLBACK.md` | D, B | DONE locally, synthetic |
| OPS: load | `test_perf_phase11.py::test_perf_phase11_reads` | P | PARTLY: measured, no target exists |

## 7. Mandatory outputs

| Output | State |
|---|---|
| CHANGELOG, merged OpenAPI, merged ERD, conflict register | at the formal start (`OPEN_ITEMS.md` part b); separate files exist |
| Migration IDs | temporary: 1101 to 1104 |
| Tests and logs | per step; no single CI report |
| Security artefacts | checklist, scans, faults; unsigned |
| Screenshots | section 4 |
| New decisions | recorded; four open (DEC-134 in part, 140, 141, 142) and the first real rule |
| Rollback instructions | `docs/ops/ROLLBACK.md` 3g |

**Check of this file:** a script (not committed) read every `file::test` and every path above and looked for it in the tree: `logs/trace_check.log`.
