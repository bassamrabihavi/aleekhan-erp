# PHASE_10 / 10.3j — a role that reads individual pay needs a second approval (P10-D17 (a), REV-1204)
1. IDENTITY: worktree `/tmp/wt110`, on top of the merge of 10.3i, **not committed and not in the index**. Synthetic data only.
2. SCOPE: P10-D17 option (a), PROVISIONAL (DEC-068 default, 2026-12-28 15:05 UTC). Server only.
3. CHANGES
   - **Rule**: second approval when the role holds a business approval (as before) or `hr.payroll.read`. The permission counts, not the name of the role. One database
     function, `phase10_role_needs_second_approval`, is asked by the engine (`identity/roles.py`) and by the guard of the assignment.
   - **Mechanism**: the existing one, unchanged: PENDING_APPROVAL, approver neither grantor nor grantee, fresh MFA, 30 days.
   - **Permission added to a role in use**: refused by a new trigger while somebody holds the role or waits for it, also inside a matrix migration.
   - Matrix document, packet, contract text, tables, API_RUNTIME; four checks in `ops/db/phase10_role_checks.sh`; test helpers ask the same function.
4. MIGRATION `1008_phase10_pay_role_approval`: no permission, grant or matrix version. Forward changes no assignment and refuses while a role that reads pay was assigned
   without approval (first owner exempt). Reverse restores the guard of 0014; waiting assignments keep waiting.
5. OWNER AND ACTIVE ASSIGNMENTS
   - A further owner waited already (business approvals). The first owner from the console needs nobody, as before.
   - Only `hr_officer` changes today. Approved and waiting assignments stay as they are.
6. KNOWN LIMITS
   - **DEC-055 stays**: the owner may approve the first `hr_manager` alone, once, and that role reads pay too. For `hr_officer` it is refused. Open question in the packet.
   - Somebody besides the owner must hold `platform.workflow.approval.decide`, or no HR officer becomes active.
   - The page for roles warns and explains only for business approvals; for `hr_officer` its text is wrong. `createRoleAssignment` in `openapi-draft.yaml` too. Both not touched.
   - Not run: full suite, e2e, performance, general drill, rollback rehearsal; frontend not changed.
7. ROLLBACK: revert; `migrate platform_core 1007`.
8. REVIEW REQUEST: the refusal of 1008, the trigger, the DEC-055 question.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff, ruff format, mypy (600 files), makemigrations --check | clean |
| `pytest_new_tests_first_run_summary.log` | pytest the new test file, first run | **3 failed**, 8 passed: wrong field names in the tests |
| `pytest_rule_and_roles.log` | pytest the new file (11), roles, approvals, DEC-055, DEC-056, races, API flows of PHASE_01 | 146 passed |
| `pytest_phase10_db.log` | pytest matrix with 1004 to 1008 down and up, schema, jobs | 102 passed |
| `pytest_pins.log` | pytest pins of phases 02 to 06, DEC-011, events | 195 passed |
| `pytest_phase10_api.log` | pytest engine, labour, pay, contract, API, security of PHASE_10 | 202 passed |
| `pytest_migrations_05_06.log` | pytest migration round trips of phases 05 and 06 | 14 passed |
| `pytest_migrations_03_04.log` | pytest migration round trips of phases 03 and 04 | 14 passed |
| `roles_check.log` | ops/db/roles_check.sh | 390 passed, 0 failed |
| `phase10_drill.log` | ops/backup/phase10_drill.sh | 32 passed, 0 failed |
