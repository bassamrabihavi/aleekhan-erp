# PHASE_03 step 03.1 — Discovery & Contract

Machine: work-windows. Commits: 3fa930b (carried PHASE_02 items), 5e39286 (discovery & contract), 79542f8 (evidence).

## Scope delivered
- `docs/discovery/PHASE_03_DISCOVERY.md`: entities (DXFArtifact, DieCandidate, TrackerLink, Die, Cliche, Jig, SkivingPlan, EngineeringRevision/ECR, FabricationRequest, ToolLocationProjection, technical package/Release), ownership per unit, conflicts **C-77..C-103**.
- `docs/discovery/PHASE_03_DECISION_INPUTS.md`: inputs for DEC-007, DEC-008 (P0), DEC-009, DEC-029 (P1); proposed new decisions N-1..N-6 (permission matrix v3.0, tooling-only partial release, toolroom scope, skiving F-number table, watched-folder infrastructure, "at risk" definition).
- DATA_TABLE (INV-03-01..10), STATE_TRANSITIONS §6, ERD §8 (DRAFT), MOCK_UI_BINDING §8 (pages 7–14, 17), RISKS R-48..R-60, PERMISSION_MATRIX_DRAFT §9 (PROPOSED v3.0), API_RUNTIME §15.
- OpenAPI **0.9.0-draft**: 85 planned operations on 71 paths (step 03.4, not routed); additive only; contract test `test_api_contract_planned_phase03.py` (also rejects duplicate YAML keys).
- No migrations; no real data touched; no legacy code executed.

## Carried PHASE_02 items (authorised in the PHASE_02 Gate note / DEC-061 G-1)
- G-1: tables (th/td) and KPI/counter cards centre-aligned on all built pages.
- Page 33 «درخواست‌های باز» = SUBMITTED + APPROVED-not-applied; DRAFT shown as its own count (`ChangeRequestCounts.draft`); `cancel_open` uses the same open set.

## Evidence (`reports/phase-03/step-1/logs/`)
- Backend: 3205 passed, 2 skipped (clamd; golden file not set) — `pytest_full_not_perf.log`; first run 2 failures from a duplicate YAML key, fixed — `pytest_full_not_perf_run1_2failed.log`; contract re-run 360 passed.
- ruff / format / mypy (257 files) clean; OpenAPI validates.
- Frontend lint, typecheck, vitest 99 passed.
- Full e2e: 32 + 1 (backend-down) passed — `e2e_full.log`; screenshots `reports/phase-03/step-1/screenshots/`.
- DEC-061 fidelity (frozen harness, sha OK): all PHASE_02 pages ≥ 95% at all widths (min 95.2 page 4 @768, 95.5 page 33 @1180) — `fidelity_enforce.log`, `fidelity/BASELINE.md`.
- Secret scan: 0 findings.

## Open
1. Private engineering sources (die tracker workbooks, cliche workbook, DXF files, AutoJ-BoM.py) are **not present** on this machine (`ALEEKHAN_PRIVATE_DIR` holds only Planning). The golden facts listed in DECISION_INPUTS §7 cannot be read yet; the decision questions wait for them.
2. G-1 not applied to page-1 date/later cards and key/value meta lists (interpretation; confirm with employer if needed). The frozen fidelity harness does not check G-1.
3. Decision packets DEC-007/008/009/029 will be written by the orchestrator after the private facts are read.
