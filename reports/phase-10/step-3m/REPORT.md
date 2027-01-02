# PHASE_10 / 10.3m — an approved pay change can be cancelled before its start date
1. IDENTITY: worktree at 440d804 with 10.3l staged; this step is on top, **not staged, not committed**. Backend, ops and documents. Synthetic data only.
2. SCOPE: P10-D11 (a), answered by the employer 2026-12-30 16:14 UTC. Not built: P10-D19. PHASE_06 0064 is not merged.
3. HOW IT WORKS
   - `POST /hr/pay-change-requests/{id}/cancel` with a reason: any HR officer, for a change he may read, not about himself. The change stays APPROVED.
   - `.../cancellation/decide` with a note and a fresh MFA: the owner; for a change about the owner another owner or his deputy of 10.3l, who sees the change again only while the cancellation waits.
   - Not decided by who asked for the cancellation, who asked for the change, or the person concerned. Who approved the change may decide. APPROVE: CANCELLED for good. REJECT: stays APPROVED, may be asked again.
   - Both steps only while the start date is later than today in Tehran. On and after it: 409 `PAY_CANCEL_TOO_LATE`. Nobody decided in time: the change takes effect, the cancellation says LAPSED.
   - Also for an inactive person. The same start date is free again for a new change.
   - Reason and note: only in their row and in the logged view; not in audit, events or stored answers. Audit: `cancel_request`, `cancel_approve`, `cancel_reject` with ids and stage; no event.
4. MIGRATION `1012_phase10_pay_cancellation`: table `hr_pay_change_cancellation`, end state CANCELLED. The database enforces state, date (its own clock, after the row lock), people, one open cancellation, and that only an approved
   cancellation leads to CANCELLED. No permission added, matrix stays v10.3. Forward changes no row. Reverse restores the schema exactly; **refused while a cancellation exists**, because without it a cancelled change would take effect.
5. RACE WITH THE PAY JOB: both take the lock of the unit of work, and in the database the row of the change. Cancellation first: the job finds nothing. Job first: refused. Midnight between check and write: an ordinary 409.
6. LABOUR RATES: a cancelled change was in no rate and is in none. A run reads pay records up to a day that is not in the future, and a change has no record before its start date. No rate, run or
   estimate has to be made again. It also no longer refuses a run as "due but not applied".
7. ALSO: a duplicate `description` in the contract (submit, from 10.3k) is merged; the rollback table of the jobs document names 1010 and 1012.
8. KNOWN LIMITS
   - Nobody is told that a cancellation waits or that the start date is near.
   - HR cannot take a cancellation back; the owner has to refuse it.
   - Another approved change of the same person stays as it is.
   - The rules in section 3 that the answer does not name are our own choices, listed in the packet.
   - Not run: full suite, frontend, e2e, performance, general drill. The pages do not know the new fields yet.
   - Earlier runs of the role check failed in 2 checks because I gave the database a name that the seed refuses; the log here is the run with a right name.
9. ROLLBACK: migrate to 1011 and revert the code, in this order, while no cancellation exists.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff, ruff format, mypy (609 files), makemigrations --check | clean |
| `first_run_01_cancellation_pay.log` | pytest pay, first run | **1 failed**, 117 passed: list of pay operations in a test |
| `first_run_02_api.log` | pytest contract and API, first run | **3 failed**, 70 passed: two counts of operations; a test over the limit of 30 pay writes a minute |
| `first_run_04_labour_jobs_schema.log` | pytest schema, first run | **2 failed, 1 error**, 225 passed: two lists of tables and columns in tests |
| `01_cancellation_pay.log` | pytest cancellation, deputies, HR services, races, rules, inactive person | 118 passed |
| `02_api.log` | pytest contract, access, pay API, security, known and empty | 73 passed |
| `03_matrix.log` | pytest matrix, pay role, estimated time with 1004 to 1012 down and up | 41 passed |
| `04_labour_jobs_schema.log` | pytest labour rates, disclosure, costing rules, jobs, schema, metrics | 227 passed |
| `05_migr_03_05.log` | pytest migration round trips of phases 03 and 05 | 10 passed |
| `06_pins.log` | pytest pins, schema, privacy, events of phases 01 to 06, matrix 06, DEC-011 | 437 passed |
| `07_migr_04_06.log` | pytest migration round trips of phases 04 and 06 | 18 passed |
| `08_cancellation_again.log` | pytest cancellation again, with one more test | 21 passed |
| `roles_check.log` | ops/db/roles_check.sh, DATABASE_URL unset | 403 passed, 0 failed |
| `phase10_drill.log` | ops/backup/phase10_drill.sh, DATABASE_URL unset | 32 passed, 0 failed |
