# PHASE_10 / 10.3k — owner's review with a fresh MFA, `may_review`, no pay change of an inactive person
1. IDENTITY: main tree on 226dda5, **not committed**. Backend and documents only. Synthetic data only.
2. SCOPE: REV-1461 to REV-1464, `may_review`, P10-D12 (b) (employer, 2026-12-30). P10-D18 is not built; 0064 of PHASE_06 is not merged.
3. REVIEW ISSUES
   - **REV-1461**: a review by the owner needs the fresh MFA of `hr.payroll.read`, checked under the lock. 401 `MFA_REQUIRED`, state unchanged, not kept for the key. The wrong
     reviewer is refused before that. The finance manager needs none, as before. No audit row for this 401 (as elsewhere in costing).
   - **REV-1462**: audit row and stored refusal are one transaction. If it fails, the caller gets the failure, the key is released and the repetition is refused and recorded.
     Same change for the refusals on pay, which had the same gap. `engine/idempotency.py` got an optional argument for it; other callers are unchanged.
     A direct call of `estimates.review_estimate`, past the command layer, still writes no row.
   - **REV-1463**: `review_by` and `may_review` are absent without `costing.margin.read`.
   - **REV-1464**: checklist 2.3, T2, T10; the rollback of 1007 belongs together with that of the code.
4. `may_review` in getEstimate and listEstimates: role fits, not the maker, CALCULATED, COMPLETE, not outdated (list: not `known_outdated`). A stale MFA does not make it false.
5. P10-D12
   - Inactive = `workforce_member.status` is not ACTIVE. 409 `PAY_MEMBER_INACTIVE` on create, submit and APPROVE at each stage. REJECT and withdraw work.
   - Whoever may not know the request gets the answer of an unknown id; nobody else is told first about the state of the person.
   - **A change approved before keeps its approval and gets its pay record on its start date**, though the person is inactive. Nothing can stop it (P10-D11 is not answered).
   - Deactivation first: the waiting step is refused. Approval first: it stays, the next one is refused. Tested through the engine and with the database lock alone.
6. MIGRATION `1009_phase10_inactive_member_pay`: one function, three triggers; the same rule for every way into the tables. Forward changes and refuses no row. Reverse removes the rule only.
7. KNOWN LIMITS
   - The refusal is kept for the `Idempotency-Key`: after a reactivation a new key is needed.
   - A submitted request of an inactive person stays open until somebody rejects it; nobody is told.
   - The production manager learns from the refusal that the person of a request waiting for him is inactive.
   - The page is not changed yet and tells the commercial officer something wrong until it is (see hand-back).
   - Not run: full suite, frontend, e2e, performance, general drill, flow tests of other phases that use the idempotency engine.
8. ROLLBACK: migrate to 1008 and revert the code; either order is safe.
9. REVIEW REQUEST: `run_idempotent(refused=)`, `refusals_recorded`, the lock order in 1009.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff, ruff format, mypy (602 files), makemigrations --check | clean |
| `first_run_contract.log` | pytest contract and schema, first run | **1 failed**, 77 passed: the new reason was missing in the discovery list |
| `01_reviewer_pay.log` | pytest reviewer, inactive person, HR services and races, idempotency | 115 passed |
| `02_api.log` | pytest contract, access, pay API, security | 47 passed |
| `03_matrix.log` | pytest matrix and pay role with 1004 to 1009 down and up | 33 passed |
| `04_engine.log` | pytest costing engine, outdated, races, bases, labour rates | 169 passed |
| `05_jobs_schema.log` | pytest jobs, schema, disclosure, HR rules | 149 passed |
| `06_migr_03_05.log` | pytest migration round trips of phases 03 and 05 | 10 passed |
| `07_pins.log` | pytest pins, schema, privacy, events of phases 01 to 06 | 424 passed |
| `08_matrix06_dec011.log` | pytest matrix of phase 06, DEC-011 | 33 passed |
| `09_migr_04_06.log` | pytest migration round trips of phases 04 and 06 | 18 passed |
| `roles_check.log` | ops/db/roles_check.sh, DATABASE_URL unset | 392 passed, 0 failed |
| `phase10_drill.log` | ops/backup/phase10_drill.sh, DATABASE_URL unset | 32 passed, 0 failed |
