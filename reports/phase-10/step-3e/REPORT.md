# PHASE_10 / 10.3e — names for HR, labour rate runs without the write lock, review items, final approvals
1. IDENTITY: branch `claude/project-thread-nqm510`, **working tree on 91351c5**, not committed. Ahead of the formal start; no lock, no status
   change. Cloud machine, no private sources; synthetic data only.
2. SCOPE: P10-D14; REV-1336 (`step-7/REVIEW.md`); REV-1321, 1323, 1324, 1325 (`step-3d/REVIEW.md`); "PROVISIONAL" after the final approval of
   2026-12-24 08:23 UTC.
3. CHANGES
   - **P10-D14 without migration 1007.** `resource.workforce.read` opens the whole roster (line, crew, account, proposed and rejected
     skills) and all shift assignments; `engineering.opc.read` opens every OPC with operations, times and requirements. Both are clearly
     more than names. Instead three reads under permissions the roles already hold: `GET /hr/members`, `GET /hr/skill-groups`
     (`hr.skill.read`: HR officer and manager only) and `GET /costing/skill-groups` (`costing.rate.propose`: cost officer only). Matrix stays v10.1.
   - **REV-1336.** `hr/labour_runs.py`: reading, decrypting and comparing happen before the audit chain lock; under it group, pay records,
     minutes and visible runs are read again and must be equal, otherwise 409 `LABOUR_DATA_CHANGED`. One run calculates at a time
     (409 `LABOUR_RUN_BUSY` at once), 20 s at most (409 `LABOUR_RUN_TIME_LIMIT`), 6 runs a minute per person (429). The hiding rule itself
     is unchanged. Shared code: optional `prepare` in `engine/idempotency.run_idempotent`, `transient` on engine errors (such a refusal
     is not kept for the key). Nothing changes for other callers.
   - **REV-1321** exact comparison with `input_hash`. **REV-1324** an amount above the technical limit stays missing in both calculations.
     **REV-1325** race tests customer and style. **REV-1323** wording.
   - Contract 10.8.0-draft, API_RUNTIME, tables, discovery, packet, matrix document.
4. MIGRATIONS: none.
5. TEST EVIDENCE (`logs/`): table below. Not run: full suite, tests and migration tests of phases 01 to 09, frontend, e2e.
6. DEMO: none.
7. DECISIONS: P10-D14, P10-D1, D8, set-up, overhead contents: answered by the employer. Our own choice: how a run works (packet, 10.3b no. 9).
8. KNOWN LIMITS
   - While a run is being stored, other writes still wait for the second reading: up to 0.25 s measured.
   - If other writes hold the lock when a run is ready, the next run may start before the first is stored; it is then refused with
     `LABOUR_DATA_CHANGED` and has to be sent again. It is never judged without the first.
   - The cost officer has no names of machine groups, styles, BOMs and OPCs: not asked.
   - `outdated_kinds` names a very small factor change only when nothing else is outdated; the estimate is refused either way.
9. ROLLBACK: revert the changes; no stored data depends on them.
10. REVIEW REQUEST: `_read` against everything a run depends on; the gap between the two transactions; exposure of the three new reads.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff check, ruff format --check, mypy, makemigrations --check | clean |
| `pytest_a_labour_matrix_hr_jobs_one_failure.log` | labour, matrix with migrations down and up, HR, races, jobs, disclosure, idempotency, platform | **1 failed**, 377 passed: a pinned number of list operations |
| `pytest_b_api_engine_schema_one_failure.log` | contracts, API, costing engine and races, outdated, metrics, schema | **1 failed**, 253 passed: a pinned number of list operations |
| `pytest_c_two_files_one_failure.log` | the two files after correcting the numbers | **1 failed**, 35 passed: the list of services in the same test was short |
| `pytest_d_two_corrected_files.log` | the two files again | 36 passed |
| `perf_before_same_probe.json`, `perf_after.json` | one run, 300 people; small writes sent all the time meanwhile | table below |

| 300 people | Run before / after | Longest wait of another write before / after |
|---|---|---|
| groups of 30, 3 years of monthly runs | 0.42 / 0.54 s | 0.39 / 0.08 s |
| groups of 60, 3 years | 2.57 / 4.52 s | 2.54 / 0.14 s |
| groups of 60, 5 years | 4.60 / 5.19 s | 4.54 / 0.25 s |

"Before" = code of 91351c5 with the new probe. The run itself is slower because the small writes work at the same time.

## Orchestrator's own checks (2026-12-24, before the commit)
- `logs/orch_static.log`: ruff, format, mypy, makemigrations clean. `logs/orch_b.log`: 163 passed.
- `logs/orch_a.log`: 184 passed, 1 failed. The test searched stored rows for the digits "4711" and a random UUID held them; no name was
  stored. It now searches for "Name 4711": `logs/orch_a_rerun.log`.
- Decision: the three narrow reads are accepted instead of the two wide permissions; no migration 1007.
