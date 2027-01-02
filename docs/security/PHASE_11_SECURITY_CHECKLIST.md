# PHASE_11 security checklist (step 11.7, preparatory)

PHASE_11 is **not formally started**. This checklist prepares its Gate; it accepts nothing and nobody has signed it. Scope: rules and
form layouts by configuration, dynamic field values, health and queues, dead letters, the assistant with its tools, its ceiling and its
trace. The assistant is OFF, there is no provider and no provider adapter. Everything below was tried with a scripted test provider and
synthetic data; it says nothing about a real provider.

Status: **DONE** (a test or script proves it), **PARTIAL**, **OPEN** (named owner), **GATED** (the program refuses until the decision is
taken), **CARRIED** (unchanged from `PHASE_06_SECURITY_CHECKLIST.md`).
`tests/` = `backend/platform_core/tests/`; `logs/` = `reports/phase-11/step-7/logs/`. New in 11.7: `test_phase11_step7_privacy.py` (P),
`test_phase11_step7_permissions.py` (R). «Fault n» = `logs/deliberate_faults.log`: the fault was put into a copy of the program and the test
failed, so it can see it. In faults 6 and 11 one layer was removed and the next one held (the read behind the tool, the database).

## 1. Gate criteria of PHASE_11

| Criterion | Status | Test |
|---|---|---|
| Payroll and price stay confidential in what the assistant says | DONE for the program (scripted provider) / OPEN for a real provider (DEC-140) | `test_phase11_ai.py::test_ai01_*` (question refused and recorded; an obeying model gets nothing; hostile company data never sent; an answer with such content is thrown away); `test_api_phase11_flows.py::test_ai01_payroll_is_refused_over_http`; P `::test_hostile_text_in_any_column_never_leaves`, `::test_every_tool_sends_only_fields_of_the_approved_list`. Faults 1-5, 14 |
| Tool calls denied by role | DONE | R `::test_a_tool_never_gives_more_than_the_page_of_the_same_data` (every role x every released tool against the page of the same data), `::test_a_right_for_one_unit_opens_no_tool`; `test_phase11_ai.py::test_every_layer_of_the_right_is_needed`, `::test_a_tool_permission_has_two_people_and_ends_at_once`; `test_phase11_ai_review_r2.py::test_rev1152_*`. Faults 6, 7 |
| A protected or migration job is not killed | DONE: every job, for good (DEC-024, APPROVED: safe stop only) | `test_phase11_monitoring.py::test_sec02_*` (3), `test_api_phase11_flows.py::test_sec02_force_stop_is_refused_and_audited_over_http`, `test_phase11_schema.py::test_no_force_stop_exists_and_a_protected_run_still_cannot_be_cancelled`; the check in the program itself: `test_phase01_params_jobs_engine.py::test_protected_jobs_are_never_cancelled`. Fault 13 |
| A rule is published and put back | DONE; the way with two people rests on DEC-135 (APPROVED) | `test_phase11_rules.py::test_rule_is_put_back_by_two_people`, `::test_result_names_its_revision_and_history_is_untouched`; `test_api_phase11_flows.py::test_a_rollback_needs_dec_135_and_a_second_person`; the same life as the least-privilege database role (`ops/db/roles_check.sh`) and in the drill. Faults 11, 12 |

## 2. Every threat of the discovery (section 10) and the acceptance cases

| ID | Threat | Status | Test that covers it |
|---|---|---|---|
| R-01, AI-01 | direct injection | DONE | `test_ai01_payroll_in_the_question_is_refused_and_recorded`, `test_ai01_a_model_that_obeys_an_injection_gets_nothing`. Fault 14 |
| R-02 | injection in a note, file, Excel cell | DONE | `test_ai01_an_injection_inside_company_data_is_never_sent`; P `::test_hostile_text_in_any_column_never_leaves` puts one hostile text into **every** text column of the business tables and lets the model read six kinds of record. Fault 3 |
| R-03 | payroll or price through a permitted record | DONE | the same; P `::test_every_tool_sends_only_fields_of_the_approved_list`; `test_phase11_ai_static.py::test_the_field_lists_of_contract_code_and_database_are_equal`. Fault 4 |
| R-04 | the assistant sees more than its user | DONE | R `::test_a_tool_never_gives_more_...`, `::test_a_right_for_one_unit_opens_no_tool`; `test_two_people_get_two_answers`; `test_rev1146_*`, `test_rev1152_*`. Faults 6, 7 |
| R-05 | misuse of a tool | DONE | P `::test_no_argument_of_the_model_opens_anything` (1 200 random and hostile calls, all ten tools); `test_the_model_cannot_try_codes`, `test_a_slow_tool_is_a_timeout`. Fault 5 |
| R-06, AI-02 | a write without a person | DONE | `test_ai02_*`; `test_phase11_ai_static.py::test_only_the_adapter_reads_company_data_and_nothing_imports_a_writer`; `test_a_read_only_transaction_stops_a_write` |
| R-07 | SQL or file access | DONE | `test_phase11_ai_static.py` (whole file); `test_only_a_closed_expression_tree_can_be_stored` |
| R-08 | link or picture in an answer; link of a note (DEC-138) | DONE | `test_phase11_notes.py` (closed list, only pages the reader may open), `frontend/src/phase11b.test.tsx` (own menu address only); `test_ai01_an_answer_with_excluded_content_is_thrown_away`; no raw HTML in `frontend/src` (search of 11.7) |
| R-09 | more data leaves than allowed | DONE | `test_phase11_notes.py::test_a_note_is_in_nothing_that_is_sent`, `::test_only_the_notes_themselves_read_the_table_of_the_notes` (a note is not filtered because it is never sent); `test_no_customer_name_in_anything_that_leaves`, `test_every_question_is_sent_alone`; P 3 and 4. Fault 3 |
| R-10 | invented figures | DONE (a source is demanded) / PARTIAL (nobody can prove that the sentence repeats its source rightly; the page shows source and age) | `test_an_answer_without_a_real_source_is_refused`, `test_an_answer_needs_a_source_returned_in_the_same_request` |
| R-11 | old stock or plan taken for current | DONE | `test_the_stock_tool_behind_its_condition`, `test_an_answer_with_source_time_trace_and_cost` |
| R-12 | a wrong rule changes many orders | DONE | golden cases, second person, simulation, rollback in `test_phase11_rules.py`. Faults 11, 12 |
| R-13 | a layout hides a mandatory or opens a confidential field | DONE | R `::test_a_random_layout_only_narrows` (400 random layouts x 3 people); `test_layout_problems_are_all_named`; a stored value of a hidden field: `test_phase11_fields.py::test_a_hidden_value_is_in_no_read_and_in_no_answer_of_a_change`; a duty lost with a retired field: `::test_a_field_read_by_a_condition_in_use_is_not_retired`. Fault 9 |
| R-14 | an event replayed twice | DONE | `test_dead_letters_and_retry`; `test_nobody_consumes_them_so_order_and_repetition_change_nothing` |
| R-15 | questions wait for ever | DONE | `test_dead_and_forgotten_questions_are_closed_once`, `test_a_killed_question_is_ended_paid_once_and_never_sent_again` |
| R-16 | parallel phases change the contract | DONE | `test_api_phase11_contract.py`, `test_api_contract_planned_phase11.py` |
| R-17 | the person types a name, number or salary | DONE with a **rest risk**: an unknown or misspelt name is not recognised; training stays necessary | `test_phase11_ai_filter.py` (corpus), `test_rev1141_*`, `test_rev1142_*`, `test_rev1148_*` |
| R-18 | a customer recognised without a name | OPEN - employer | `logs/r18_outgoing_message_samples.txt` holds synthetic outgoing messages for the review; no test can answer it |
| R-19 | the provider keeps or trains on the data | OPEN - employer, documents (DEC-140) | none possible |
| R-20 | cost runs away | DONE / the ceiling itself is OPEN (DEC-140) | `test_many_runners_never_pass_the_ceiling`, `test_a_reached_or_missing_ceiling_refuses_before_sending`, `test_rev1149_*`, `test_rev1153_*` |
| R-21 | provider or internet down | DONE | `test_a_failure_ends_the_question_for_good`, `test_a_provider_that_answers_too_late`, `test_no_internet_is_needed` |
| R-22 | the provider may not be used here | OPEN - employer, in writing (DEC-140) | none possible |
| R-23 | the account key leaks | DONE for the data key; no provider key exists yet | P `::test_no_text_of_a_person_is_readable_outside_its_place` (data key and key of the month searched in every table, log, answer, health page); `test_phase11_text_keys.py::test_no_key_leaves_its_file`; drill (key not in the dump); secret scan with history. To repeat with the first real key |
| SEC-02 | force stop | DONE | section 1 |

## 3. Confidentiality

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 3.1a | A note is kept as written, so it can hold a name, an amount or a phone number | DONE: encrypted with the key of the month, read by its writer only, gone after 90 days. It stays readable for him if he loses a right in the meantime | `test_phase11_notes.py::test_a_note_is_kept_as_the_person_wrote_it`, `::test_the_text_goes_with_its_question` |
| 3.1b | A user reads his limits (`GET /ai/limits`): could that tell him about cost, the provider or other people? | DONE: no amount, price, currency or provider; the state of the ceiling only with `ai.gateway.read`; only his own counts. A person without it can still learn from a refused question that the ceiling is reached, as before | `test_phase11_my_limits.py::test_the_ceiling_only_with_the_right_and_never_an_amount_or_provider`, `::test_the_numbers_used_are_his_own_and_those_of_the_quota` |
| 3.1 | No title, question, answer, note, refused question or crash text readable in any table, log, refusal, health page or monitoring command | DONE | P test 1 (every public table, as text, hex and base64) with the control P test 2; faults 1, 2 |
| 3.2 | The same for backups | DONE for the texts of the assistant, the data key and the keys of the months | drill, `scan` of the plain dump (`logs/keys-drill.log`) |
| 3.3 | Values of S2 fields: not in audit, outbox, log, refusals; hidden from a person without the class | DONE | P test 1 |
| 3.4 | Values of dynamic fields and customer data in the database and its dumps | **OPEN**: stored in readable form. Encryption of disk and backup files is not set up (CARRIED 2.6) - IT | `docs/ops/BACKUP_RESTORE.md` 12 |
| 3.5 | Log of the PostgreSQL server | **OPEN - IT, before real data**: default settings write a refused statement with its value | `logs/pg_server_log.log`; settings in `docs/ops/JOB_MONITORING.md` 11.7 |
| 3.6 | Texts are deleted after 90 days (DEC-137) | DONE in the running system; **PARTIAL in older backups**: closed 90 days after the end of their month (employer, 2026-12-24, option B). The title of a conversation in use is sealed again with the key of today first | drill (`purge`, `destroy`, the same dump restored twice); `test_phase11_text_keys.py`; `logs/keys-deliberate_faults.log`, `logs/keys-r2-deliberate_faults.log` |
| 3.7 | The data key is kept apart from the dumps | DONE as a property of the program; the place of its backup is OPEN - IT | drill: closed without the key, closed with another, open with it |
| 3.8 | The key directory of the assistant: private, never with the dumps, one copy without history, encrypted volume | DONE in the program (refused if open to others or inside the stored files); place, copy and volume are **OPEN - IT, before real data** | `test_without_a_safe_directory_nothing_is_stored_and_nothing_is_turned_on`; the copy: `ops/backup/copy_ai_keys.py` with `test_phase11_key_copy.py`; a key is declared lost by a named owner or IT only: `test_a_loss_is_declared_by_a_named_person`; procedure in `BACKUP_RESTORE.md` 12 |
| 3.9 | A destroyed key cannot be recovered from the disk | **OPEN - IT**: the program removes a file, it does not overwrite blocks | `BACKUP_RESTORE.md` 12, «What destroyed does not mean» |

## 4. Permissions

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 4.1 | As delivered nobody reaches a new operation, whatever his role | DONE | R `::test_as_delivered_no_role_reaches_a_new_operation` (every active role x every operation). Fault 8 |
| 4.2 | The program enforces the proposed table exactly | DONE as enforcement; the table itself is OPEN (DEC-134) | R `::test_the_proposed_table_opens_what_it_names_and_nothing_else` reads the table from the discovery document; `test_api_phase11_contract.py::test_holder_passes_and_everybody_else_is_refused` |
| 4.3 | Records of other people | DONE | `test_conversations_of_another_person_do_not_exist`, `test_a_note_of_another_person_does_not_exist`, `test_values_of_a_record_of_somebody_else_do_not_exist`, `test_unknown_records_are_404` |
| 4.4 | Field level | DONE | R tests of section 5; `test_a_higher_class_is_hidden_and_redacted`, `test_a_hidden_value_is_in_no_read_and_in_no_answer_of_a_change`. Faults 9, 10 |
| 4.4a | Names of authors, approvers and publishers only for a reader of the user directory; absent for everybody else and in stored answers | DONE | `test_phase11_statements.py::test_names_only_for_a_reader_of_the_user_directory`, `::test_the_answer_of_a_write_never_holds_a_name` |
| 4.5 | Fresh second factor; for retry, replay and discard also without the flag of the permission (REV-1272) | DONE | `test_rev1272_old_mfa_is_refused_without_the_flag`, `test_holder_passes_and_everybody_else_is_refused`, `test_an_owner_without_a_fresh_mfa_may_stop_and_not_start` |
| 4.6 | Only the owner: stop the assistant, take back a tool, set the ceiling | DONE | `test_only_the_owner_moves_the_switch_and_a_refusal_is_audited`, `test_only_the_owner_revokes_a_tool`, `test_the_budget_is_versioned_audited_and_for_the_owner` |
| 4.7 | Least-privilege role of the database, also for a question and a simulation | DONE | `ops/db/roles_check.sh`, `logs/roles_check.log`. Fault 15 |

## 5. Operation and supply chain

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 5.1 | Backup and restore | DONE (local, synthetic) | `logs/drill.log` |
| 5.2 | Rollback | DONE | `logs/rollback_rehearsal.log`, scenario M; `docs/ops/ROLLBACK.md` 3g |
| 5.3 | Monitoring | DONE (commands) / OPEN: no timer runs them, nobody is told; the owner gets no message about a cost stop | `docs/ops/JOB_MONITORING.md` |
| 5.4 | Load | measured, **no target exists** | `logs/perf_phase11.json` |
| 5.5 | Known vulnerabilities, shipped packages | DONE: none known on the day of the scan, service reached (control) | `logs/dependency_and_secret_scan.log` |
| 5.6 | Known vulnerabilities, build and test tools | **OPEN - coordinator**: 11 npm findings (2 critical), not shipped to users | the same log |
| 5.7 | Secrets in files and history | DONE | the same log |
| 5.8 | TLS, CSP, signing, break-glass | CARRIED | PHASE_06 checklist |

## 6. Open decisions

| Decision | Subject | What the program does meanwhile |
|---|---|---|
| DEC-134 | who holds the new permissions | the keys do not exist, everybody gets 403 |
| DEC-140 | provider, account, terms, ceiling | the assistant cannot be turned on |
| DEC-141 | capacity, downtime, shortage, production for the assistant | these four tools never answer |
| DEC-142 | how long health samples are kept | none are stored |
| not numbered | time and memory limits of `capacity-solves` and `outbox-dispatcher`; not on the card of DEC-024 | they stay as they are |
| PHASE_06 Gate | stock for the assistant | that tool never answers |

## Sign-off (each row is filled only from the signer's own statement at the Gate)

| Role | Name | Decision (accept / reject / accept with conditions) | Date | Signature |
|---|---|---|---|---|
| Employer (کارفرما) | | | | |
| Security reviewer / auditor | | | | |
| IT (operations) | | | | |
