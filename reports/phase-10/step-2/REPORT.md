# PHASE_10 / 10.2 — Database (parts independent of PHASE_07 / 09)
1. IDENTITY: branch `claude/project-thread-nqm510`, commit `df02e27` (with WIP `acdce34`), base `0277598`. **Ahead of the formal
   start**; no lock, no status change. Machine: cloud, no private sources.
2. SCOPE: 20 tables for costing, HR and metrics. Not included: actual cost, material cost snapshot, variance and performance
   targets (wait for PHASE_07 / 09), permission matrix, engine, API, UI.
3. CHANGES: `platform_core/costing`, `hr`, `analytics`; test factories; `docs/db/PHASE_10_TABLES.md`; planned contract (43
   operations); migration-head pins in existing tests; discovery and packet with the employer's answers.
4. MIGRATIONS (temporary numbers): `1001_phase10_schema`, `1002_phase10_db_guards`, `1003_phase10_rollback_guard`. Nothing seeded;
   no existing table, trigger or function changed.
5. TEST EVIDENCE (`logs/`): PHASE_10 schema and contract 54 passed (04); related sets 68 passed (06a) and 79 passed (06b);
   ruff, mypy, makemigrations --check pass (01 to 03).
   Round trip from zero: empty diff, but on the earlier 18-table version (05). The current 20 tables rely on the 0056 <-> 1003
   round-trip test in log 04. Full suite not run (DEC-083).
6. DEMO: none.
7. DECISIONS: DEC-022 answered in words (owner sees pay); "Finance does not" is our narrower reading, not yet confirmed; DEC-021 answered (c); P10-D9 answered (a); P10-D8 asked. Open
   points: discovery section 11a.
8. ROLLBACK: `migrate platform_core 0056`; refused while PHASE_10 rows exist.
9. REVIEW REQUEST: PASS (advisory).
10. NEXT: 10.3 engine for standard cost.
11. AFTER REVIEW: REV-1021..1030 fixed in place in 1001 / 1002 with regression tests; what is left for 10.3 is listed in
    `docs/db/PHASE_10_TABLES.md` section 4. Logs `r1_*`: PHASE_10 schema and contract 64 passed, schema sets 156 passed,
    privacy sets 164 passed, identity 15 passed. Migration sets 06a / 06b not rerun (only PHASE_10 objects changed).
