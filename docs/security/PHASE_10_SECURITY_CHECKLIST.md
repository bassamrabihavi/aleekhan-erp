# PHASE_10 security checklist (step 10.7)

**Prepared, not signed.** Covers what exists of PHASE_10: rates, material prices, estimates, offers, skills, pay, labour rate runs, metrics
(all closed) and the scheduled jobs. What needs PHASE_07 or 09 is not built. The phase is ahead of its formal start; no server exists yet.

Status: **DONE** (evidence exists), **PARTIAL**, **OPEN**, **ACCEPT?** (a remaining risk that a person has to accept or reject; the
employer's approval of the provisional decisions on 2026-12-24 08:23 UTC is a decision on the rules, **not** an acceptance of these risks). `tests/` = `backend/platform_core/tests/`, `logs/` = `reports/phase-10/step-7/logs/`.

## 1. Threats

| # | Attacker and route | Control | Evidence | Remaining risk |
|---|---|---|---|---|
| T1 | Somebody without the right reads a person's pay through the application | only two operations answer with a value: right, fresh MFA, stated purpose, one log row each; everything else has no value | `tests/test_api_phase10_pay.py::test_a_pay_value_is_only_in_the_two_views`, `::test_each_view_is_logged_once_with_its_purpose`; `tests/test_phase10_matrix.py::test_pay_is_read_by_hr_and_the_owner_and_decided_by_the_named_roles_only` | whoever may read pay can write it down. The purpose is typed and nobody checks it |
| T2 | **An account that can read all pay, stolen or misused: the owner (`owner_admin`), every HR officer (`hr_officer`) and every HR manager (`hr_manager`)** | fresh MFA, 30 views a minute, a log row the application cannot change or delete | `docs/security/PHASE_10_PERMISSION_MATRIX.md` (`hr.payroll.read`); the tests of T1; `tests/test_phase10_step7_security.py::test_the_privileges_name_every_table_of_the_phase`; `logs/r3_roles_check.log` | **ACCEPT?** **One such account is enough to read the pay of everybody**: 300 people in about 10 minutes. No alarm is raised and nobody is told; the log only helps if somebody reviews it (3.7). The owner is the main administrator as well |
| T3 | One person changes pay alone, **above all whoever holds the owner's account** | three stages, three different people, none of them the requester or the person concerned; engine and database. Against the owner's account: fresh MFA; each reset needs a reason, ends the sessions of that user and is in the audit | `tests/test_phase10_schema.py::test_nobody_decides_an_own_pay_request_or_two_stages`; `tests/test_phase10_matrix.py::test_one_person_with_two_roles_decides_one_stage_and_never_his_own_request`; `docs/security/PERMISSION_MATRIX_DRAFT.md` (`reset_password`, `reset_mfa`: only `owner_admin`) | **ACCEPT?** **Whoever holds the owner's account can change pay alone.** He resets the password and the MFA of the HR officer, the production manager and the HR manager, signs in as each of them, and gives the last approval himself. The system sees four different people. Nothing prevents it. What shows it: the audit actions `platform.identity.user.reset_password` and `platform.identity.user.reset_mfa` shortly before a pay change, if somebody other than the owner reads them (`security_auditor`), and that these people can no longer sign in. Also: without a link between roster entry and user the system cannot see that a request is about the decider himself |
| T4 | Finance computes a person's pay from labour rates | a rate of 1 or 2 people, or one that differs from a visible one by fewer than 3 people, is hidden; so are all sums made with it | `tests/test_phase10_labour.py` (attacks), `tests/test_phase10_disclosure.py::test_an_attack_is_seen_in_any_order` | **ACCEPT?** **Whoever knows some pay already can still do it**: his own, that of colleagues, or who got which fixed allowance (REV-1245, `::test_accepted_limit_known_fixed_amounts_that_differ_per_person`). In a group of similar people the average is close to the pay of each. The rule itself is approved (P10-D8, 2026-12-24) |
| T5 | Somebody guesses pay from stored fingerprints, ciphertext length, error texts or a refused request | keyed fingerprint bound to person and key; one length for all values; refusals are logged and limited | `tests/test_phase10_hr_services.py::test_a_guess_of_somebody_else_cannot_be_compared`; `tests/test_phase10_schema.py::test_rev1026_the_ciphertext_length_does_not_show_the_number_of_digits`; `tests/test_api_phase10_pay.py::test_a_second_value_with_a_known_key_is_audited_and_limited` | none known |
| T6 | **Shared tables show whose pay was read or changed**: audit pages (owner and security auditor), database (application and read-only role) | no value, no name, no purpose in the audit row; `hr_pay_access_log` and the stored answers (`platform_idempotency_record`) are closed to the read-only role | `logs/r3_roles_check.log`; `tests/test_phase10_step7_security.py::test_the_audit_pages_tell_whose_pay_was_read_but_no_value_and_no_name` | **ACCEPT?** The id of the person, the reader, the stage and the times are visible there. The read-only role can join the id with the roster and gets the name. |
| T7 | Database access with the read-only role | no SELECT on pay, labour rate runs, the four costing tables with a hidden rate, and the stored answers, which repeat rates and prices for up to 24 hours | `logs/r3_roles_check.log` (also: a labour rate from pay is in no table this role may read), `logs/r3_drill.log` (after a restore) | a new table is open to it from `migrate` until `grants.sql` has run: one deploy step |
| T8 | Server or database administrator, the holder of the backup role, or a stolen backup | pay is encrypted; the keys are not in the database and not in the backup. The backup role reads this database only, writes nothing and sees no password hash | `logs/r3_drill.log`: entered values are not in the dump, neither as text nor in hex; wrong and missing key give nothing; the backup role is refused every write. `logs/r3_roles_check.log` | **ACCEPT?** whoever has the server has data **and** keys and can read all pay without a log row. **As database superuser he can also change pay past the three stages, and switch off the triggers that protect the pay records, the access log and the audit.** The holder of the backup role reads all other data in clear (names, prices, audit) and pay encrypted; with the keys he reads pay too. Backups are not encrypted yet (OPEN, see 3.4). A lost key loses the pay for good |
| T9 | The web process is taken over | no DELETE on any table of the phase, no UPDATE on pay records, decisions, access log, runs, estimate lines and metric values; no change of triggers | `logs/r3_roles_check.log` | the process has the keys, so an attacker inside it can decrypt pay and leave out the log row |
| T10 | Commercial staff learn cost or margin; Finance or Supply see more than they need | fields are left out by right, not only hidden on the page; breakdown only for cost and finance; margin also for the commercial manager | `tests/test_api_phase10_access.py::test_hidden_fields_are_absent_and_a_restricted_figure_is_logged`; `tests/test_phase10_matrix.py::test_each_role_can_do_its_operations_and_no_other` | price minus margin is the cost: the commercial manager knows it, by design |
| T11 | A wrong or manipulated rate, price or offer | proposed and approved by two people; approved figures never change; an offer needs a reviewed estimate, a reviewer and an issuer other than the author, fresh MFA | `tests/test_phase10_schema.py::test_proposer_never_decides_and_a_decision_is_complete`, `::test_an_issued_quote_is_frozen_except_its_later_status_and_is_the_only_one` | **ACCEPT?** **The overhead rate cannot be checked by the system**: Finance types it with a reason, it contains tooling, packaging, waiting and fixed cost as well, and it is in every estimate. A wrong one gives wrong costs that look complete. Material prices are typed too. A hidden labour rate is approved without seeing the amount |
| T12 | An offer on outdated figures, or to a customer who was deactivated | refused at draft, review and issue; issue decides under lock (10.3d, P10-D13) | `tests/test_phase10_outdated.py::test_every_step_refuses_an_outdated_estimate_and_issue_decides`, `::test_no_offer_for_a_customer_who_is_not_active`; `tests/test_phase10_engine_races.py::test_an_issue_waits_for_a_customer_or_style_that_is_being_closed_and_is_refused`; `reports/phase-10/step-3d/REVIEW.md` (PASS) | an offer that is already issued stays valid until its last day. If prices never change, it can be renewed without end (REV-1084, open) |
| T13 | Pay or a figure per person through a metric | lists of sources and dimensions are empty, nobody may define a metric; pay and cost tables are refused by the database | `tests/test_phase10_schema.py::test_lineage_is_complete_closed_and_never_a_pay_table`; `tests/test_phase10_matrix.py::test_the_database_holds_the_golden_matrix_and_nobody_is_assigned` | must be looked at again when the first source is approved (P10-D5, P10-D7) |
| T14 | Leak through logs, error reports, events, jobs, exports | values are masked in error reports; no event about pay; jobs log ids, counts and error types; there is no export | `tests/test_api_phase10_pay.py::test_a_crash_shows_no_value`; `tests/test_phase10_jobs.py::test_no_value_and_no_name_in_audit_events_job_rows_logs_and_output`; `tests/test_phase10_step7_security.py::test_there_is_no_export` | text typed as reason or note may contain a value: it is stored in clear. Tell the users |
| T15 | The system is slowed down or stopped | rate limits on every route; pay has its own; pages of at most 100. A labour rate run calculates outside the write lock (10.3e): one at a time, 20 s at most, 6 a minute per person | `tests/test_phase10_step7_security.py::test_every_route_is_limited_per_person_and_pay_has_limits_of_its_own`; `tests/test_phase10_hr_races.py::test_another_write_does_not_wait_for_the_calculation_and_a_second_run_is_refused`, `::test_a_run_over_the_time_limit_stores_nothing`; `reports/phase-10/step-3e/logs/perf_after.json` | other writes still wait while a run is stored: up to 0.25 s measured with 300 people. A second run at the same time is refused and must be sent again |

## 2. Rights and data

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 2.1 | Every operation asks for its permission; without one 403 | DONE | `tests/test_api_phase10_access.py::test_without_a_role_every_operation_is_403`, `::test_each_operation_needs_its_own_permission_and_a_fresh_mfa` |
| 2.2 | Foreign or unknown records answer 404 | DONE | `::test_outside_the_global_scope_a_list_is_empty_and_the_rest_404`; `tests/test_api_phase10_contract.py::test_an_unknown_record_is_404` |
| 2.3 | Permission matrix v10.1 | DONE; approved by the employer 2026-12-24 08:23 UTC (P10-D1) | `docs/security/PHASE_10_PERMISSION_MATRIX.md`; `tests/test_phase10_matrix.py` |
| 2.4 | Who may see pay: HR and owner, not Finance | decided: employer card 2026-12-24 07:20 UTC (DEC-022) | matrix document, "From a decision or the packet" |
| 2.5 | Append-only and no deletion, in triggers and in privileges | DONE | `ops/db/grants.sql`, `logs/r3_roles_check.log` |
| 2.6 | No real person, pay, rate or price in the repository | DONE | synthetic data only; `logs/ci/11_security.log` |
| 2.7 | How long pay, access log and certificates are kept | OPEN | no rule exists; nothing is ever deleted |

## 3. Operation

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 3.1 | Secret scan, licences, known vulnerabilities of the shipped packages | DONE | `logs/ci/11_security.log` |
| 3.2 | Restore of PHASE_10 rows, pay with the right, a wrong and no key | DONE on small synthetic data | `ops/backup/phase10_drill.sh`, `logs/r3_drill.log` |
| 3.3 | Rollback: down to 0061 (before the merge of PHASE_06: 0057) without rows, refused with rows, forward again | DONE | `logs/r3_drill.log`, `../step-3g/logs/`, `logs/db_roundtrip.log` |
| 3.4 | Encrypted backups, second copy of the data keys, TLS | OPEN | needs the server and IT |
| 3.5 | Jobs are monitored | DONE (command) / OPEN (timer is not installed) | `docs/ops/PHASE_10_JOBS.md`; `tests/test_phase10_jobs.py` |
| 3.6 | Performance | DONE on synthetic volume, technical limits | `tests/test_perf_phase10.py`; reads and jobs `logs/perf_phase10.json`; labour rate runs `reports/phase-10/step-3e/logs/perf_after.json` |
| 3.7 | Regular review of who read pay, and of password and MFA resets | OPEN | the rows exist; no page for the pay log and no responsible person. It must not be the owner alone (T3) |
| 3.8 | Recovery time with real volume | OPEN | staging server |

## 4. Before real pay is entered
1. The employer accepts or rejects T2, T3, T4, T6, T8 and T11.
2. The data keys exist in the secret store and in a second place; backups are encrypted.
3. The backup runs with the role of `ops/db/backup_role.sql`. `grants.sql` runs in the same deploy step as `migrate`; the timer of the jobs is installed.
4. The roster entries of the production manager and the owner are linked to their users.
5. Somebody other than the owner is named who reviews the access log and the audit rows of password and MFA resets.

## Sign-off (each row is filled only from the signer's own statement)

| Role | Name | Decision (accept / reject / accept with conditions) | Date | Signature |
|---|---|---|---|---|
| Employer (کارفرما) | | | | |
| Security reviewer / auditor | | | | |
| IT (operations) | | | | |
