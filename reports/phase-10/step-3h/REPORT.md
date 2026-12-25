# PHASE_10 / 10.3h — the owner reviews an estimate whose amounts are hidden from Finance (P10-D16 (a))
1. IDENTITY: branch `claude/project-thread-nqm510`, **working tree on e954692**, not committed. No lock, no status change. Synthetic data only.
2. SCOPE: P10-D16 option (a), PROVISIONAL (DEC-068 default, 2026-12-24 23:25 UTC). Server only; no frontend. P10-D17 not touched.
3. CHANGES
   - **Rule** (`costing/views.review_by`): OWNER when `shows_cost`, the function that hides the amounts on read, says no for what the role
     finance manager sees (`access.FINANCE_VIEW`); else FINANCE. Used by the read and, freshly inside the locked transaction, by the review.
   - **Review** (`costing/estimates.py`): order is permission, note, record, version, maker, **reviewer**, state, completeness, outdated. So the wrong
     reviewer gets one and the same refusal whatever the state is. The role that gives the permission decides, not the person.
   - **Refusals**: 403 `ACCESS_DENIED` with `ESTIMATE_REVIEW_BY_OWNER` or `ESTIMATE_REVIEW_BY_FINANCE`; no cause in the text. Each leaves one audit row
     `costing.estimate.review` / DENIED (as the refusals on pay do; the other refusals of costing are not audited and stay so).
   - **Read**: `review_by` in `getEstimate` and `listEstimates`; no further query.
   - Contract 10.10.0-draft, matrix document v10.2, packet, discovery (names of refusals), tables, API_RUNTIME.
4. MIGRATIONS: new `1007_phase10_owner_review` (matrix v10.2): four grants (`costing.estimate.review`, `.estimate.read`, `.margin.read`, `.breakdown.read`), owner 10.1 -> 10.2. **1001 to 1006 unchanged.** The review is maker ≠ checker only,
   none is a business approval, so the 34 approvals of the owner and the three guards stay. Reverse removes all four, also while people hold the role.
5. TEST EVIDENCE: table below. Not run: full suite, frontend, e2e, performance, the general drill and rollback rehearsal.
6. DEMO: none.
7. DECISIONS: our own choices are in the packet, P10-D16.
8. KNOWN LIMITS
   - **The owner now opens every estimate with total, unit cost and lines**, also those Finance reviews. Follow-up decision of the orchestrator, recorded in
     P10-D16 as our reading of (a), not a separate answer. Amounts with a hidden rate also need `hr.payroll.read` (his since 1004) with a fresh
     MFA. No rates, prices or offers.
   - Logging was there and did not change: each read or list that shows hidden amounts writes one audit row `costing.restricted_rate.read` (run ids), and
     for a group of one also a row in `hr_pay_access_log`. A read of an ordinary estimate, or of a hidden one without the amounts, is not logged.
   - If the owner made the estimate, a second holder of the owner role is needed.
   - Same gap in offers, unchanged: the commercial manager reviews and issues an offer on such an estimate without margin and margin basis;
     the commercial officer never sees them; Finance and the owner see no offers.
   - `review_by` = OWNER tells every reader of estimates, also the commercial officer, that some labour rate in it is hidden.
   - A stored run never changes, so a rate becomes hidden only by a new threshold; the race test switches the guard off for that.
9. ROLLBACK: revert the changes; `migrate platform_core 1006`.
10. REVIEW REQUEST: `_right_reviewer`; the order of the checks; the three reads of the owner and their logging.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff check, ruff format --check, mypy, makemigrations --check | clean |
| `pytest_reviewer_first_run_summary.log` | the new test file, first run | **1 failed**, 10 passed: test wrote outside a transaction |
| `pytest_engine_api_two_failures_summary.log` | reviewer, engine, races, outdated, bases, contract, access, API, security | **2 failed**, 216 passed: two older tests let Finance review a hidden estimate |
| `pytest_corrected_files_rerun.log` | engine services, outdated, reviewer after the correction | 100 passed |
| `pytest_matrix_schema_pins.log` | matrix with 1007 down and up, schema, jobs, pins of phases 01 to 06, events | 312 passed |
| `pytest_migrations_05_06.log` | migration round trips of phases 05, 06 | 14 passed |
| `pytest_migrations_03_to_06_one_failure_summary.log` | phases 03 to 06 | **1 failed**, 27 passed: a list of later grants did not know 1007 |
| `pytest_migrations_03_rerun.log` | phase 03 after the correction | 5 passed |
| `roles_check.log`, `phase10_drill.log` | `ops/db/roles_check.sh`, `ops/backup/phase10_drill.sh` | 384 and 32 passed, 0 failed |

Follow-up (the three reads), all on the final code:

| Log | Command | Result |
|---|---|---|
| `static_r1.log` | ruff check, ruff format --check, mypy, makemigrations --check | clean |
| `pytest_reviewer_r1_two_failures_summary.log` | reviewer tests, first run | **2 failed**, 11 passed: the test did not expect the set-up line |
| `pytest_matrix_a_r1.log` | reviewer (13 tests), matrix with 1007 down and up, schema, jobs, pins | 196 passed |
| `pytest_matrix_b_r1.log` | pins of phases 02, 03, 05, events | 129 passed |
| `pytest_engine_api_r1.log` | engine, races, outdated, bases, contract, access, security | 207 passed |
| `pytest_phase03_migrations_r1.log` | the migration test that lists the grants | 1 passed |
| `roles_check_r1_wrong_env.log` | `ops/db/roles_check.sh` with `DATABASE_URL` set | **exit 1**: wrong database, refused, nothing created |
| `roles_check_r1.log` | the same without it | 384 passed, 0 failed |
