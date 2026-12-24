# PHASE_10 / 10.6 — scheduled jobs, events of other phases (part without PHASE_07 and 09)
1. IDENTITY: branch `claude/project-thread-nqm510`, **working tree on a80d198, not committed**. Ahead of the formal start; no lock, no status
   change. Machine: cloud, no private sources; synthetic data only.
2. SCOPE: approved pay changes take effect on their start day; certificates and quotes expire after their last valid day; retry,
   recovery and monitoring; which events of other phases PHASE_10 needs. Not in scope: everything that reads PHASE_07 / 09.
3. CHANGES
   - New `jobs/sweeps.py`: one transaction per record; a failing record is logged by id and the rest goes on. Before, the certificate sweep was one
     transaction for all, and the pay sweep stopped after its first 500 persons when one of them failed.
   - New `jobs/phase10.py` and command `run_phase10_jobs`: which job is due, waiting time, dead runs, health. New quote sweep in
     `costing/quotes.py`; `hr/pay.py` and `hr/skills.py` use the shared sweep.
   - Shared code, additive: `jobs/service.py` (three job types; the log names the error type; a sweep may give its own error code; a run that
     was closed as dead ends without an exception) and `job_status` (block `phase10_jobs`, reason `PHASE10_JOB_STALE`).
   - `ops/jobs/run_phase10_jobs.sh`, `ops/systemd/aleekhan-phase10-jobs.{service,timer}`, runbook `docs/ops/PHASE_10_JOBS.md`, `PHASE_10_EVENTS.md`,
     `PHASE_10_TABLES.md`. Pins of the migration head in earlier tests and in the event golden file.
4. MIGRATIONS: `1006_phase10_jobs` seeds three job types, no schema change. Unavoidable: a job run refers to a job type, and types are
   only seeded by migrations. Reverse removes the types and their runs, as 0018 and 0029 do; audit rows stay. Tested down and up.
5. TEST EVIDENCE: table below. The full suite and the frontend were not run.
6. DEMO: `logs/smoke_script.log` (script on a migrated throw-away database: two due pay changes applied, second pass finds nothing).
7. CONSUMERS: **none built**. PHASE_10 copies no data of another module; each calculation reads the owning tables. The reason for each
   event family is in `docs/integration/PHASE_10_EVENTS.md`.
8. LEFT OUT
   - Maximum age of a metric source (P10-D7): no number, no STALE by age. No metric job either: the lists of approved sources are empty.
   - Staging and conflict queue: PHASE_10 imports nothing.
9. OWN CHOICES: a pass every 5 minutes; retry after 5, 10, 20 ... 160 minutes, then every 4 hours, without end; a run counts as dead after
   30 minutes; a job runs once a day even with nothing due, so the monitoring sees that it lives; draft and reviewed quotes do not expire.
10. KNOWN LIMITS
   - The timer is a template: nothing runs until IT installs it. Units were not installed.
   - Not run under the restricted database role (`ops/db/roles_check.sh` belongs to all phases): for 10.7.
   - The crash is simulated by ending the run inside a transaction, not by killing a process.
   - A quote is shown as ISSUED between midnight and the first pass; a certificate is shown as EXPIRED at once.
   - `WAITING_FOR_RETRY` has exit code 0; the alarm comes from `job_status --fail-on warn`.
11. OPEN QUESTIONS FOR THE EMPLOYER: (a) may an estimate whose BOM, OPC, time or price was replaced since still be reviewed and quoted?
    (b) may a prepared quote be issued to a customer who was deactivated since? Today both are possible without a notice. (c) P10-D12: the
    approved pay change of a person who has left takes effect. (d) P10-D7: the age from which a source is too old.
12. TO MERGE LATER INTO SHARED FILES: `JOB_MONITORING.md` (runbook), `EVENT_CATALOGUE.md` (head), `ROLLBACK.md` (1006), `roles_check.sh`
    (`run_phase10_jobs`), `CHANGELOG.md`.
13. ROLLBACK: stop the timer, migrate to 1005, revert the changes.
14. REVIEW REQUEST: retry and dead-run rules in `jobs/phase10.py`, the change of `run_job`, the list of consumers not built.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff check, ruff format --check, mypy, makemigrations --check | all clean |
| `pytest_1_phase10_jobs.log` | the new job tests (21), PHASE_10 API access and contract, PHASE_01 API flows | 54 passed |
| `pytest_2_migrations_matrix_events.log` | migrations of PHASE_02 to 06, matrix 06 and 10, integration events | **1 failed**, 69 passed |
| `pytest_2b_matrix_after_the_fix.log` | the file with that failure after the fix | 19 passed |
| `pytest_3_phase10_engine_schema.log` | PHASE_10 schema, services, races, metrics, labour | 234 passed |
| `pytest_4_jobs_ops_of_other_phases.log` | jobs, ops, schema and contract tests of PHASE_01 to 05, PHASE_10 pure and pay API | **1 failed**, 440 passed |
| `pytest_4b_the_failed_test_with_PG_variables.log` | the failed test again, with `PG*` variables instead of `DATABASE_URL` | 1 passed |
| `smoke_script.log` | migrate, script twice, job_status, 1006 down and up | exit codes 0 |

The failure in log 2 was real but in a test: it expected the head to stay when the reverse of 1005 is refused; now 1006 has gone back by
then. The test names 1005 itself now. The failure in log 4 is the environment: `test_ops_script_runs_one_worker_pass_at_a_time` gives its script the test database in `PGDATABASE`, which
a set `DATABASE_URL` overrides, so the script looked into the empty default database. No code was changed for it.
First run of the new tests: 2 of 21 failed by mistakes in the tests themselves (triggers off outside a transaction, a wrong attribute); corrected
before the logged run, and that first run has no log.

Committed as `7c68303`; the orchestrator re-ran jobs, matrix, services and races (`logs/orch_*.log`).
