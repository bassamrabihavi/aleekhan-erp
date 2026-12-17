# PHASE_04 step 04.4 — Backend / API

```
PROJECT: Aleekhan
PHASE: PHASE_04
STEP: 04.4
COMMIT SHA: 4d18ecd (04.4 code landed in two commits: modified files in 15c1f6a by mistake, new files in 4d18ecd — REV-0433); verified together with 04.3 rework at 3c9cc9a / f19f40f
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE
TIME OF REPORT (UTC): 2026-12-17T19:05Z
IMPLEMENTER: Claude Code (aleekhan-implementer subagent); verification by the orchestrator
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set
```

## 1. Purpose & acceptance IDs
HTTP API for all PHASE_04 operations: permission per action (matrix v4.0), MFA step-up, record scope, rate limit,
ETag / If-Match (row_version), Idempotency-Key replay, cursor pagination, request id, problem+json. Cases: TIME-01 / TIME-02
via API, TC01 / TC18, OPC-01 (409 `OPC_DEPENDENCY_CYCLE`), 05_06 QA API parts, Security 1–4 (role grid, observer vs
reviewer, admin gets no business approval). Security 6 (CSV injection): no PHASE_04 export exists in the contract
(`implemented_phase04.exports` = none), so not applicable.

## 2. Actual changes
- `backend/platform_core/api/phase04/` (views per area, serializers, bodies from the contract, urls), services
  `engineering/phase04_reference.py`, `phase04_read.py`.
- OpenAPI 0.11.0-draft → **0.12.0-draft**: 100 operations on 79 paths implemented (materials 11, bom 35, opc 23,
  time-study 25, production-sheet 6); validator: 317 paths / 386 operations (`logs/03_openapi.log`). Not purely additive:
  `listBomAttributeValues` requires `kind`, some request schemas tightened to engine rules, and
  `releaseTechnicalPackage` now applies the DEC-075 rule set (was always 409). Rework 2 (3c9cc9a) added the pinned
  `released_bom_revision_id` / `released_opc_revision_id` to the package schema.
- Closed by the approved options (409 `RULE_NOT_APPROVED` with engine reason, `x-aleekhan-closed-by`):
  approveTimePolicy, approveTimeStandard, publishTimeStandard (DEC-011), approveOperationTemplate (DEC-010 (a)),
  approveWasteRule, applyBomImport (DEC-031 (a)). approveOpcRevision is open (DEC-010 (a) per style).
- DEC-077 reconciliation = comparator (`part_of_release: false`); DEC-079 sheet issue only for RELEASED packages, built
  from the pinned revisions (DEC-082 provisional).
- 11 new events (237 catalogued). Tests: `test_api_phase04_contract.py` (188), `test_api_phase04_flows.py` (10 DB-backed
  flows); planned-contract test replaced.

## 3. Verification
- Implementer: ruff / mypy (371 files) / makemigrations / openapi PASS; pytest on contract, parity and flow files
  **3974 passed** (`logs/05_pytest.log`).
- Orchestrator full `tools/ci_local.sh` at 3c9cc9a (contains 04.4) in a clean worktree
  (`reports/phase-04/step-3/logs/ci_3c9cc9a/`): lint, type, tools, migration, contract, authz, frontend, e2e, perf,
  security, ops, artifacts **PASS**; unit **1 failed / 2662 passed / 8 skipped** — the failure is a test-isolation
  issue in `test_phase02_migration_0029.py` (counter rows of 0043 kinds left by earlier tests), fixed in f19f40f and
  re-run (see 04.3 report).

## 4. Open
- Production sheet PDF: no renderer decided (`format=pdf` → 404); JSON preview / issue work.
- `form_code` typed by the planner (no parameter source decided, C-133).
- BOM import: staging only (DEC-031 (a)).
- Old engine `packages.release_package` (DEC-063 lock) no longer routed; cleanup later.

## 5. Rollback
No migration in 04.4; revert 4d18ecd and the 04.4 parts of 15c1f6a (contract back to 0.11.0-draft).
