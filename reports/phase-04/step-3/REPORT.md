# PHASE_04 step 04.3 — Domain Engine

```
PROJECT: Aleekhan
PHASE: PHASE_04
STEP: 04.3
COMMIT SHA: 5b9e0f9 (step commit 0459ae3 + rework 5b9e0f9)
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE
TIME OF REPORT (UTC): 2026-12-17T15:40Z
IMPLEMENTER: Claude Code (aleekhan-implementer subagent); verification by the orchestrator
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose & acceptance IDs
Engine (service layer, no HTTP / UI) for material units / aliases / items, BOM, OPC graph, time study and standards,
release guard, production sheets. Cases: BOM-01, BOM-02 (hand-computed multilevel example + property test against an
occurrence walk), OPC-01 (`validate_opc_graph` property test vs Floyd–Warshall, 400 examples; approve refused with
`OPC_DEPENDENCY_CYCLE`), TIME-01 (`resolve_time_standard` → `NO_APPROVED_STANDARD`, never 0 / never family average,
TC01 / TC18), TIME-02 (four durations never summed), Gate (a) release guard (one test per refusal reason), (c) DAG,
(d) unit group / PIECE ≠ PAIR (TC17), (e) lineage. Gate (b) golden harness SKIPS without private sources (DEC-028, never
faked).

## 2. Actual changes
- New engine modules: `material/{units,aliases,items}.py`; `engineering/{phase04_refusals,phase04_common,
  phase04_machines,opc_graph,bom_aggregate,bom,opc,time_study,time_standards,release,production_sheets,
  reconciliation}.py`.
- Migrations: `0042_dec074_matrix_v40` (25 permissions, roles `time_study_observer`, `production_manager`, §12 grants;
  owner business-approval exception 13 → 19 actions; reverse refused while a v4.0 role is assigned),
  `0043_phase04_engine_guards` (package RELEASED needs released_by / at + APPROVED BOM and OPC; DEC-009 check kept;
  counter kinds BM / OP / TS / ST / PS; reverse restores the 0031 function body). RunSQL / RunPython only.
- Events: 45 new PHASE_04 events (catalogue golden regenerated); schema head 0043.
- Reasons: 49 PHASE_04 refusal reasons (`docs/engine/ERROR_CODES.md`, golden `phase04_refusals.golden.json`).
- Follow-ups inside the step: REV-0421 wording (decisions APPROVED), REV-0422 (`sample_set_hash` kept current;
  `STANDARD_SAMPLE_STALE` on approve; exclusions after CLOSED refused `STUDY_CLOSED` — question to employer, see 6),
  every catalogued PHASE_04 event has a service test (meta-test), PHASE_04 role × permission grid
  (`test_phase04_privacy_grid.py`), PHASE_03 HTTP grid extended with the two new roles.
- Rework 5b9e0f9 (from the full CI): (1) matrix v4.0 pushed the permission catalogue above the API page maximum
  (100); page 46 read only page 1 so `business_approval` flags were missing and the second-approval notice was not
  shown (E2E page 46). All option / catalogue lists now page through every cursor (`frontend/src/lib/paging.ts
  fetchAllOptions`, 24 call sites, 5 vitest tests). (2) the planned-contract test asserted DEC-010/011/031 were OPEN;
  it now accepts APPROVED decisions whose approved option keeps the operations closed.

## 3. Data integrity
Every mutation transactional with `expected_version`, idempotent replays, audit + outbox; SoD on approve / publish /
decide; observations append-only, corrections as new rows, no operator identity (DEC-080); approved / published rows
immutable (engine + DB); conversions only approved, inside a group or material-specific.

## 4. Verification
Full `tools/ci_local.sh` on 0459ae3 in a clean worktree (`logs/ci_0459ae3/`): lint, type, tools, migration, contract,
authz, frontend, perf, security, ops, artifacts PASS; unit **1 failed, 2465 passed, 8 skipped** (the planned-contract
test above); e2e 1 failed / 33 passed (page 46 above). After rework 5b9e0f9 (re-run only what failed): the changed test
file 9 passed; frontend lint + typecheck clean, vitest 121 passed; e2e stage **40 + 1 passed** incl. page 46
(`logs/fix/09_e2e.log`). Implementer runs: `followup_pytest.log` 360 passed / 1 skipped on all changed test files;
`roundtrip.log` ROUNDTRIP OK, schema diff EMPTY.

## 5. Security evidence
Secret scan + pip-audit runtime (`ci_0459ae3/11_security.log`); role × permission grid (22 roles × 25 permissions,
MFA on every flagged grant); new roles get 403 on all 112 PHASE_03 operations.

## 6. Decisions & questions
DEC-010/011/031/074–080 APPROVED (employer 10:56 UTC). Approved options keep closed: time policy approve and standard
approve / publish (DEC-011 method sheet not signed), generic template approval (DEC-010 (a)), waste-rule approval and
BOM-import apply (DEC-031 (a)); reconciliation is outside release (DEC-077). Open question to the employer (card,
asked 13:31 UTC, DEC-068 default at 15:31 UTC): exclusions after a study is CLOSED — recommended and implemented:
refused.

## 7. Risks / open
- R-61 Gate (b) needs private sources (Aio-Prog).
- Unit suite now ~33 min; older migrations 0004 / 0007 / 0019 / 0030 slow on reverse (proposal).
- Search pickers (orders customers / products, global search) intentionally read one page (search, not option list).

## 8. Rollback
`migrate platform_core 0041` (0042 refuses while a v4.0 role is assigned; 0043 refuses while new counter kinds have
rows), then revert 5b9e0f9 and 0459ae3.

## 9. Rework after review (REWORK, reports/phase-04/step-3/REVIEW.md)
- REV-0431 [P1] fixed in 3c9cc9a: migration 0044 pins `released_bom_revision` / `released_opc_revision` on release
  (DB guard: RELEASED ⇒ pinned to the APPROVED revisions checked, immutable; sheets must use the pins; rows locked
  FOR UPDATE during release; backfill from the release event). Reviewer's scenario is a regression test. Employer rule
  DEC-082 PROVISIONAL (newer revision needs a new release).
- REV-0432 [P2]: full CI re-run on 3c9cc9a in a clean worktree with nothing else on PG
  (`logs/ci_3c9cc9a/`): lint, type, tools, migration, contract, authz, frontend, e2e (40+1), perf, security, **ops
  PASS (rehearsal complete)**, artifacts PASS; unit 1 failed / 2662 passed / 8 skipped (test isolation in
  `test_phase02_migration_0029.py`: counter rows of 0043 kinds left by earlier tests). Fixed in f19f40f with a shared
  helper `tests/migration_helpers.py`; re-run of the five affected files in one ordered run that first creates the
  polluting rows: **50 passed** (`logs/rework3_pytest.log`). §4 "ops PASS" for 0459ae3 above was not evidenced; the
  evidence is now `ci_3c9cc9a/12_ops.log`.
- REV-0433 [P2]: 04.4 code in 15c1f6a acknowledged; 04.4 has its own report (`reports/phase-04/step-4/REPORT.md`).
- REV-0434 [P3]: vitest preview test waits step by step (3/3 runs green under load). REV-0435 [P3]: matrix note fixed.
Commit for re-review: f19f40f.
