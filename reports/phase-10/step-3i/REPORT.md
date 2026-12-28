# PHASE_10 / 10.3i — merge of PHASE_06 and DEC-011 (d09c1d5)
1. IDENTITY: worktree `/tmp/wt110`, detached at 5bebc88; merge of `origin/claude/project-thread-gezt1z` at d09c1d5, in the index, **not committed**. Synthetic data only.
2. SCOPE: the merge and what it changes for PHASE_10. `control/`, `openapi-draft.yaml` and migrations below 1001 only as the merge brings them.
3. CONFLICTS, both sides kept: `engine/events.py`, event golden, nine test files of phases 01 and 03 to 06, `ActionError.tsx`. The new lookup of Persian texts
   (`lib/errorLabels.ts`) now also knows the reasons of PHASE_10; none of them has another text than before.
4. MIGRATIONS
   - 1001 depends on `0063_dec011_time_method`. 1002 to 1004, 1006 and 1007 are unchanged.
   - 1005: the way back puts `production_manager` on **6.3**, not 6.0, because 0062 moved him. Otherwise a rollback would have left a wrong version.
   - `planning_manager` (6.3) is in no migration of PHASE_10; 1004 touches neither role. The guards for the owner are still those of 0060.
5. DEC-011 AND THE LABOUR MINUTE
   - **A standard labelled as an estimate is priced like a measured one today.** It is PUBLISHED, so our cost estimate is COMPLETE. The line names the standard and its
     revision; neither line nor estimate says that it was not measured. A new test records this.
   - No rule of ours is broken: INV-10-03 asks for the exact source (named), INV-10-06 for a published time (it is one), and DEC-011 forbids an estimate as a delivery
     commitment, not as a price. So nothing was changed; the gap is named in the contract and the table document. A label would be a new field of the line.
   - A measured standard that replaces it makes the cost estimate outdated, like any other new standard.
   - Person minutes now contain the allowance (5 or 7 %), also the set-up minutes of people; machine minutes do not. With a new standard labour and overhead are higher by that much.
   - A new revision of a die, jig or cliche now flags the standards of its operations by itself. PHASE_10 does not use flagged minutes (`TIME_STANDARD_MISSING`), so such a style
     has no complete cost estimate until engineering publishes a new standard. This rule of ours is old; it will apply more often.
6. KNOWN LIMITS: not run: full suite, e2e, performance, general drill, rollback rehearsal.
7. ROLLBACK: `git merge --abort` before the commit.
8. REVIEW REQUEST: `PREVIOUS_VERSIONS` of 1005; section 5.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff, ruff format, mypy (598 files), makemigrations --check | clean |
| `pytest_matrix_pins.log` | pytest matrix with 1004 to 1007 down and up, schema, jobs, pins of phases 01 to 06, events | 345 passed |
| `pytest_engine_api_first_run.log` | pytest engine, contract, API, security, pay; first run | **1 failed**, 227 passed: my new test looked for a word that is also the name of another field |
| `pytest_phase04_dec011_first_run.log` | pytest DEC-011, PHASE_04 engine, contract, privacy; first run | **1 failed**, 296 passed: head and role version pinned without PHASE_10 |
| `pytest_failed_files_rerun.log` | pytest the corrected files again | 99 passed |
| `pytest_contracts_03_05_06.log` | pytest contracts of phases 03, 05, 06, flows of 04, engine of 06, rule registry | 737 passed |
| `pytest_migrations_03_to_06.log` | pytest migration round trips of phases 03 to 06 | 28 passed |
| `roles_check.log` | ops/db/roles_check.sh | 386 passed, 0 failed |
| `phase10_drill.log` | ops/backup/phase10_drill.sh | 32 passed, 0 failed |
| `frontend_static.log` | frontend tsc and eslint (src, e2e) | clean |
| `vitest.log` | frontend vitest | 370 passed |
