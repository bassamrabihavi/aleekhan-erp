# PHASE_04 step 04.1 — Discovery & Contract

```
PROJECT: Aleekhan
PHASE: PHASE_04
STEP: 04.1
COMMIT SHA: (not committed by the implementer; the orchestrator commits and fills it in) — base d9dff7a
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE (documents + planned contract); private-source facts PENDING (see 7)
TIME OF REPORT (UTC): 2026-12-17T05:22Z
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose & acceptance IDs
Discovery and contract for BOM, OPC and time study (pages 5, 6, 15, 16). Acceptance cases traced in
`docs/discovery/PHASE_04_DISCOVERY.md` §1 / §7: BOM-01, BOM-02, OPC-01, TIME-01, TIME-02 (all P0) and the Gate items
(a) no proposed time / consumption in a Release, (b) BOM/DXF sample reconciliation, (c) DAG cycle check, (d) unit group
and shoe pair, (e) immutable lineage. Out of scope: everything listed in
`x-aleekhan-conventions.out_of_scope_phase_04` (stock / WH import, capacity / line assignment, operator terminal,
HR / cost, AutoBOM engine, any write to Rahkaran or legacy workbooks).

**Private-source gap (honest statement):** this step ran on `cloud-vm` without `ALEEKHAN_PRIVATE_DIR`. No BOM or
consumption workbook, Planning PRD.Form / listGH, AutoJ-BoM.py, PSD.py, report workbook, time-study sheet or DXF was
read. Nothing in these documents is derived from their contents; where the handoff catalogue (`05_06_prd_listgh`,
`13_20_engineering_supply`) or the registry describes them, that is cited. The questions that need the files are in
`PHASE_04_DECISION_INPUTS.md` §7 (groups A–G) for the work machine (Aio-Prog); answers go to a new
`docs/discovery/PHASE_04_SOURCE_FACTS.md` (structure and counts only).

## 2. Actual changes
New:
- `docs/discovery/PHASE_04_DISCOVERY.md` — scope per entity, conflicts **C-104 … C-145 (42)**, decided vs open,
  ownership per unit, interfaces to PHASE_02 (products / styles / style revisions / orders / serials, PAIR unit
  DEC-058) and PHASE_03 (dies, cliches, DXF artifacts, skiving, technical package release lock «فاز ۴»), Gate trace.
- `docs/discovery/PHASE_04_DECISION_INPUTS.md` — DEC-010, DEC-011 (P0), DEC-031 (P1): inputs, options a/b/c with
  consequences, recommendation (a) each; other register decisions; new proposals **N-1 … N-7** (matrix v4.0, release
  rule set, minimal material master, BOM↔DXF reconciliation, BOM per style revision, production sheet issue, observation
  personal data); §7 private-source questions A–G.
- `docs/discovery/PHASE_04_DECISION_PACKET_DRAFT.md` — packet text for DEC-010 / DEC-011 / DEC-031 in the
  DEC-069_PACKET format (recommended options approval-gated, nothing auto-released; asked-time placeholders for the
  orchestrator).
- `backend/platform_core/tests/test_api_contract_planned_phase04.py` — 9 tests pinning the planned contract.
- `reports/phase-04/step-1/` — this report, REPORT.json, `logs/`.

Modified:
- `docs/api/openapi-draft.yaml` 0.10.0-draft → **0.11.0-draft**, additive only (checked programmatically: every
  pre-existing path, component, tag and convention entry is byte-equal after parsing; `git diff --patience` shows 2
  changed lines: `version` and `summary`). Adds **100 planned operations on 79 paths** (materials 11, bom 35, opc 23,
  time-study 25, production-sheet 6; `x-aleekhan-step: '04.4'`), 112 schemas, 21 parameters, 5 tags, a 0.11.0
  description paragraph, `x-aleekhan-conventions.planned_phase04` and `out_of_scope_phase_04`.
- `backend/platform_core/api/views.py` — `CONTRACT_VERSION = "0.11.0-draft"`.
- `backend/platform_core/tests/test_api_phase03_contract.py` — "nothing is planned" relaxed to "no PHASE_03 path is
  planned"; version assertion 0.11.0-draft (same pattern as 03.1 did for the PHASE_02 test).
- `docs/discovery/CONFLICTS.md` (pointer section), `DATA_TABLE.md` (PHASE_04 tables + **INV-04-01 … INV-04-16**),
  `STATE_TRANSITIONS.md` §7, `docs/db/ERD.md` §9 (DRAFT), `MOCK_UI_BINDING.md` §9 (pages 5, 6, 15, 16 + catalogue
  API traceability), `RISKS.md` **R-61 … R-76 (16)**, `docs/security/PERMISSION_MATRIX_DRAFT.md` §12 (PROPOSED v4.0,
  not seeded), `docs/api/API_RUNTIME.md` §18, `CHANGELOG.md`.

No migration, no engine / view / UI code, no fixture, no real data.

Contract facts for 04.4: blocked (409 `RULE_NOT_APPROVED`): `approveOperationTemplate`, `approveOpcRevision` (DEC-010);
`approveTimeStandard`, `publishTimeStandard`, `approveTimePolicy` (DEC-011); `applyBomImport`, `approveWasteRule`
(DEC-031). Pending a new proposal (`x-aleekhan-pending-proposal`): `getBomDxfReconciliation` (N-4),
`issueProductionSheet` (N-6). MFA permissions (7): `material.alias.approve`, `material.uom_conversion.approve`,
`engineering.bom.approve`, `engineering.opc.approve`, `engineering.time_standard.approve`,
`engineering.time_standard.publish`, `engineering.time_policy.approve`. Side-effect-free POSTs (5):
`suggestMaterialMatch`, `validateBomRevision`, `validateOpcGraph`, `evaluateTimeStudy`, `previewProductionSheet`.
`releaseTechnicalPackage` (implemented) unchanged — still refused until N-2.

## 3. Data integrity (design only, no DDL in this step)
Planned in DATA_TABLE / ERD §9: revisions immutable after approval (trigger), append-only raw observations with
separate corrections, DAG edges only inside one OPC revision, unit-group CHECKs and approved-only conversions,
mandatory waste source, `null` = unknown (never 0), Rahkaran material codes as text (namespace `rahkaran_item`), product
/ die codes stay `Code14`; every write idempotent + audit + outbox (INV-04-01 … 16).

## 4. Security evidence
- Every planned operation requires the session and a proposed permission; none public (contract test). No role holds
  a PHASE_04 permission until matrix v4.0 is decided (N-1).
- Business approvals carry MFA step-up; one MFA flag per permission (contract test).
- No cost / price / salary / wage field in any PHASE_04 schema; durations separate (contract test). No operator identity
  in observations until N-7.
- Secret scan (working tree incl. untracked): 0 findings — `logs/secret_scan.txt`. Logs passed through
  `tools/redact_paths.py`.

## 5. Test evidence (`reports/phase-04/step-1/logs/`; run on cloud-vm, PostgreSQL 16, Python 3.12)
| Command | Result | Log |
|---|---|---|
| `ruff check .` + `ruff format --check .` | PASS | `ruff.txt` |
| `mypy .` (strict, backend) | PASS (325 source files) | `mypy.txt` |
| `DJANGO_SETTINGS_MODULE=aleekhan.settings_test manage.py makemigrations --check --dry-run` | PASS "No changes detected" (warning: dev DB `aleekhan_dev` absent, history check skipped) | `makemigrations-check.txt` |
| OpenAPI validation (ci_local contract stage command) | PASS: 3.1.0, 0.11.0-draft, 317 paths, 386 operations | `openapi-validate.txt` |
| `pytest -q platform_core/tests/test_api_contract_planned_phase04.py` | 9 passed | `pytest-contract-planned-phase04.txt` |
| `pytest -q platform_core/tests/test_api_contract*.py` | 36 passed | `pytest-contract-all.txt` |
| `pytest -q platform_core/tests/test_api_phase03_contract.py` (edited) | 357 passed | `pytest-phase03-contract.txt` |

Not run (by instruction / not applicable): full backend suite, frontend lint / vitest, E2E, Playwright screenshots
(no UI change), migration round-trip (no migration), golden tests (no private sources on this machine — not faked).
During the work two test-authoring defects were found and fixed before the recorded runs (the duration-field names in
the new test; a money-word regex that matched `serial_id`).

## 6. Demo
Nothing for the employer to try in this step (documents + planned contract). `GET /api/v1/version` reports
`contract_version: 0.11.0-draft` after deploy.

## 7. Issues / decisions
- **DEC-010 (P0)**, **DEC-011 (P0)**, **DEC-031 (P1)**: OPEN; packet text in `PHASE_04_DECISION_PACKET_DRAFT.md`
  (recommendation (a) each, reversible, approval-gated) — the orchestrator writes the control packet and asks.
- New proposals N-1 … N-7 need DEC ids from the orchestrator; N-1 (matrix v4.0) is needed before 04.2 seeds anything.
- Private-source facts §7 A–G must be read on Aio-Prog; Gate item (b) cannot be evidenced before that (R-61).
- `PSD.py` is named in DEC-037 but is in neither the source registry nor the intake (question D.2).
- Page 6 column «کروین» meaning not confirmed (mapped provisionally to `crop_direction`; question B.4).

## 8. Rollback
Docs / contract / tests only: revert the step commit. No data, no migration.

## 9. Review request
PASS requested. Check: additivity of the OpenAPI change (`git diff --diff-algorithm=patience --stat`), the blocked /
pending / MFA sets in `test_api_contract_planned_phase04.py`, that no recommendation activates a rule without an
approver, and that no private-source content appears.

## 10. Next step (proposal only)
04.2 Database after N-1 / N-3 / N-5 answers (or their PROVISIONAL defaults under DEC-068); §7 facts read on Aio-Prog.
