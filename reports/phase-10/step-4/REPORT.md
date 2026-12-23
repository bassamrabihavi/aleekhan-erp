# PHASE_10 / 10.4 — API
1. IDENTITY: branch `claude/project-thread-nqm510`, commit `5d62f62` (API), `f588414` (roles matrix v10.0), `9362034` (merge of PHASE_06), `c8088d9`
   (review fixes; the reviewed commit), base `2ca90d3`. **Ahead of the formal start**; no lock, no
   status change. Machine: cloud, no private sources.
2. SCOPE: 43 of 44 operations of `docs/api/phase10-planned.yaml`. Left out: `getPerformanceSummary` (waits for PHASE_07).
   `createLabourRateRun` is routed and always refused in this step (its rules were answered later, 2026-12-23).
3. CHANGES: `platform_core/api/phase10/`; pay throttles; small list and view fixes in the services; contract 10.4.0-draft;
   shared files: `api/urls.py`, `api/throttling.py`, `settings.py`, `.env.example`, `docs/api/API_RUNTIME.md`, and a named
   exception for PHASE_10 paths in the route-parity test, to be removed when the contract is merged with the main one.
4. MIGRATIONS: `1004` (roles and permissions of matrix v10.0); `1001` now depends on `0057`.
5. TEST EVIDENCE (`logs/`), orchestrator runs: API 29 passed (12_orch_api), engine sets 108 passed (12_orch_engine), contract and
   settings 55 passed (12_orch_contract). After them one variable in a test was renamed (secret scan false positive) and that
   file re-run: 12 passed (13). Implementer runs: route and contract parity 4,843 passed (06), costing 82 (07), HR, metrics and
   schema 131 (08), PHASE_01 to 06 contract and privacy 1,198 (10); log 09 shows 159 passed and 1 FAILED (`.env.example` lacked
   two variables), fixed and that file re-run: 24 passed (11). Full suite not run (DEC-083).
6. DEMO: none. `1004` seeds four roles and assigns nobody, so every operation still answers 403 until the owner assigns one.
7. DECISIONS: P10-D1 (a) four roles and P10-D8 (a) are PROVISIONAL (DEC-068 default).
8. KNOWN LIMITS: a STALE metric shows no last value and a line without a usable standard does not name its operation (both need
   a migration); with DEBUG on, a Django error report built from a pay crash is not masked (the API never sends one, and DEBUG
   is off in production).
9. ROLLBACK: migrate back to 1003 (removes the seeded roles), then revert the commits.
10. REVIEW: R2 PASS (advisory) at `c8088d9`, `REVIEW.md`. Open P3: REV-1202 and 1203 (reverse of `1004`, at renumbering), REV-1204
   (second approval for assigning the HR officer role: question for the employer). Original request: also check REV-1082, 1084, 1085, 1101, 1102 from 10.3 (commit `72074e5`).
