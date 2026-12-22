# PHASE_10 / 10.1 — Discovery & Contract
1. IDENTITY: branch `claude/project-thread-nqm510`, base `0277598` (PHASE_06 head), commit `4fbb3f1` (rework R1 of `276cf33`). **Ahead of the formal
   start**: PHASE_10 is not ACTIVE, no lock was taken and no status was changed. Machine: cloud, no private sources.
2. SCOPE: phase file 10.1; pages 34, 35, 37, 38; FIN-01, HR-01, TC15, TC20. Docs, contract and one test file only.
3. CHANGES: `docs/discovery/PHASE_10_DISCOVERY.md`, `docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md`,
   `docs/api/phase10-planned.yaml` (42 planned operations on 32 paths, not routed),
   `backend/platform_core/tests/test_api_contract_planned_phase10.py`.
   Shared registers, `openapi-draft.yaml`, the permission matrix and CHANGELOG are untouched on purpose: another thread
   owns them while phases run in parallel. They are updated when numbers are assigned (temporary ids P10-*).
4. MIGRATIONS: none.
5. TEST EVIDENCE (from `backend/`, `logs/`):
   - `pytest -q platform_core/tests/test_api_contract_planned_phase10.py`: 10 passed (`pytest-contract-phase10.txt`)
   - `ruff check . && ruff format --check .`: pass (`ruff.txt`); `mypy` on the new file: pass (`mypy.txt`)
   - `python3 tools/secret_scan.py`: 0 findings (`secret_scan.txt`)
   - Not run: database, golden, Playwright and full suite (no runtime code changed).
6. DEMO: none (contract only).
7. DECISIONS: DEC-022 (P0) answered 2026-12-22 16:47 UTC: (a) plus the owner, without Finance; DEC-021 and P10-D1..D7 not asked yet. SWU scale is owned by
   PHASE_07. No rate, price, pay, margin or target value was invented.
8. ROLLBACK: revert the commit.
9. REVIEW REQUEST: PASS as advisory; formal step state waits for the phase start.
10. NEXT: tables for the parts independent of PHASE_07 / 09 (discovery §2).
11. REWORK R1: REV-1001 fields renamed so the redaction guard knows them, with a test; REV-1002 material cost snapshot and
    variance mapped and deferred; REV-1003 tooling, packaging and fixed cost added, incomplete until DEC-021; REV-1004
    Finance difference recorded; REV-1005 pay writes answer without the value; REV-1006 signed margin, cost hidden without
    the margin permission; REV-1007 submit and retire operations, REJECTED state; REV-1008 changeable columns, decimals and
    rate unit stated; REV-1009 wider pay-word test.
12. AFTER R2 PASS: REV-1010..1013 fixed in a follow-up commit (state-to-operation test of REV-1012 is left for 10.3); 10 tests pass.
