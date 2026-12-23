# PHASE_10 / 10.4 — API
1. IDENTITY: branch `claude/project-thread-nqm510`, commit `5d62f62`, base `2ca90d3`. **Ahead of the formal start**; no lock, no
   status change. Machine: cloud, no private sources.
2. SCOPE: 43 of 44 operations of `docs/api/phase10-planned.yaml`. Left out: `getPerformanceSummary` (waits for PHASE_07).
   `createLabourRateRun` is routed and always refused (minutes basis open; REV-1081).
3. CHANGES: `platform_core/api/phase10/`; pay throttles; small list and view fixes in the services; contract 10.4.0-draft;
   shared files: `api/urls.py`, `api/throttling.py`, `settings.py`, `.env.example`, `docs/api/API_RUNTIME.md`, and a named
   exception for PHASE_10 paths in the route-parity test, to be removed when the contract is merged with the main one.
4. MIGRATIONS: none.
5. TEST EVIDENCE (`logs/`), orchestrator runs: API 29 passed (12_orch_api), engine sets 108 passed (12_orch_engine), contract and
   settings 55 passed (12_orch_contract). After them one variable in a test was renamed (secret scan false positive) and that
   file re-run: 12 passed (13). Implementer runs: route and contract parity 4,843 passed (06), costing 82 (07), HR, metrics and
   schema 131 (08), PHASE_01 to 06 contract and privacy 1,198 (10); log 09 shows 159 passed and 1 FAILED (`.env.example` lacked
   two variables), fixed and that file re-run: 24 passed (11). Full suite not run (DEC-083).
6. DEMO: none. No PHASE_10 permission is seeded, so every operation answers 403 on a real database.
7. DECISIONS: P10-D1 (a) four roles and P10-D8 (a) are PROVISIONAL (DEC-068 default); roles are not seeded in this step.
8. KNOWN LIMITS: a STALE metric shows no last value and a line without a usable standard does not name its operation (both need
   a migration); with DEBUG on, a Django error report built from a pay crash is not masked (the API never sends one, and DEBUG
   is off in production).
9. ROLLBACK: revert the commit; no schema change.
10. REVIEW REQUEST: PASS (advisory); also check REV-1082, 1084, 1085, 1101, 1102 from 10.3 (commit `72074e5`).
