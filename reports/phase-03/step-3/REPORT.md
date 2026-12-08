# PHASE_03 step 03.3 — Domain Engine

Machine: work-windows. Commits `b2190d3..24746aa` (9 commits, after `acb23ba` IN_PROGRESS). Implementer: `aleekhan-implementer`; verification re-run by the orchestrator.

## Inputs
`handoff/03_PHASE_PLAN/PHASE_03.md` (03.3), ERD §8, STATE_TRANSITIONS §6, PERMISSION_MATRIX_DRAFT §9 (v3.0), decisions DEC-005/007/008/009/029/059/062 (+2026-12-08 amendment)/063/064; open DEC-065/066/067. Acceptance IDs ENG-01..ENG-05. Carried review item REV-0323 (race tests).

## Scope delivered
- `b2190d3` ezdxf 1.4.5 pinned (requirements + lock; adds fonttools, numpy, pyparsing).
- `5afffed` migration **0034_phase03_engine_numbers** (new counter kinds eng_change / tech_package / fab_request; reversible; 0030–0033 untouched).
- `83fd64a` engine `backend/platform_core/engineering/` (refusals, machines, dxf_parse, diecode, tracker_rules, common, dxf, mirror, tools, die_codes, candidates, cliches, changes, packages, fabrication) + `toolroom/services.py`; 82 new event types (catalogue 97 → 179).
  - ENG-01: read-only DXF parse, red ACI 1 seeds + historical grouping, candidates + geometry warnings, source SHA-256 recorded.
  - ENG-02: the parser never issues a code; die codes only via reserve (engineering_approver) → confirm after Rahkaran creation (confirmer ≠ issuer: SoD flag of `engineering.die_code.issue` in matrix v3.0). No code without an ACTIVE rule revision; activation needs a complete golden run and an activator ≠ creator.
  - ENG-03: released revision immutable. ENG-04 (DEC-009 A): same cliche code with conflicting data → DISPUTED + one conflict; blocks packages/fabrication; only KEEP_AS_SEPARATE (new distinct code) is decided. ENG-05 (DEC-064): physical receipt / moves by toolroom_keeper only.
  - DXF CURRENT_APPROVED/SUPERSEDED per DEC-029 (no maker-checker). Package up to APPROVED; release → `PACKAGE_RELEASE_BLOCKED` «در دست ساخت — فاز ۴» (DEC-063).
  - Open decisions return explicit refusals, nothing guessed: DEC-065 F-label→thickness, DEC-066 `WATCHED_FOLDER_NOT_DECIDED`, DEC-067 `AT_RISK_NOT_DECIDED`.
- `4c16d7f` tests: pure/property (hypothesis), services, **REV-0323 race tests** (parallel receipts never exceed requested qty; parallel die-code issue for one reuse key → one code; contiguous promise/movement seq), private golden harness.
- `709b6ed` docs: `docs/engine/ERROR_CODES.md`, EVENT_CATALOGUE, STATE_TRANSITIONS §6.12, ERD, DATA_TABLE, CHANGELOG.
- `72eadb3` REV-0331 (orchestrator finding): golden replay took T only from the sheet's 1-row lookup → all formula rows skipped. Now T is read from the code when the lookup misses (DEC-008: the T table comes from engineering).
- `d33fb26` REV-0332 (orchestrator finding): the first replay reproduced 1025/1049 formula codes. The orchestrator read the live Sheet3 formulas (shapes only) — sequence = count of first occurrences per **product number** (any T, any material), first occurrence per (product, material, name) on formula rows and per (product, name) on legacy rows; reuse takes the first earlier row's seq. Engine `rule_spec` v2 and the replay now follow it exactly.

## Evidence — orchestrator re-run (`reports/phase-03/step-3/logs/orchestrator/`)
| Check | Result | Log |
|---|---|---|
| ruff check + format, mypy strict (291 files), makemigrations --check | PASS | `lint_mypy.log` |
| full backend pytest (private dir unset) | 3318 passed, 5 skipped (junit: `pytest_full.xml`, race tests by name) (clamd 1, PHASE_02 golden 1, PHASE_03 golden 3) | `pytest_full.log` |
| PHASE_03 golden harness with ALEEKHAN_PRIVATE_DIR (counts/hashes only) | 3 passed: DXF 3 files deterministic; cliche 12 multi-row codes → 12 conflicts; DEC-008 replay with the engine's own name key **1049/1049** checkable formula codes reproduced, 0 mismatch (12 formula rows skipped: no T; 193 blank) | `pytest_golden_phase03.log` |
| migration round trip (up, zero, up, schema diff) | see section below | `roundtrip.log` |

## Not in this step
API/OpenAPI alignment (03.4); tracker/cliche Excel import and Rahkaran reconcile, outbox projection consumer, job runner for extraction (03.6); toolroom location CRUD; opening-count receipts; sandboxed parser process; roles_check.sh for PHASE_03 tables (REV-0324 → 03.7).

## Risks / open
1. Die-code SoD (matrix v3.0): reserve and confirm need two different engineering_approver users.
2. Die codes need the product-type → T table from engineering before any proposal (DEC-008).
3. 03.6 importer must mark formula-built tracker rows; otherwise engine counting can drift where one name has two materials.
4. Excel COUNTIFS edge cases (wildcards, numeric vs text product cells) not modelled; no mismatch observed on real data.
5. Migration tests disable the counter guard trigger on the throw-away test DB to remove synthetic rows (guarded by assert_throwaway_test_db).

## Rollback
`manage.py migrate platform_core 0033`, then revert `24746aa..b2190d3`.

## Rework round 1 (REVIEW_R1.md: REWORK)
- REV-0333 [P1] fixed in `24746aa`: one die-name key everywhere (`diecode.excel_name_key`: exact text, case-insensitive, no ي/ی/space folding, as the live COUNTIFS/MATCH formula — DEC-008 "formalise the live formula"). `rule_spec` v3. Engine, register state, `record_golden_run` and the harness use the same replay; real data 1049/1049, 0 mismatch.
- REV-0338 fixed: full run with `--junitxml` (host redacted) → `logs/orchestrator/pytest_full.xml`.
- Deferred: REV-0334 (golden run only from the server-side tracker reader, hash/row-count check) → 03.4/03.6; REV-0336 (source row order) and REV-0337 (projection via outbox) → 03.6; REV-0324 → 03.7.
- Employer question pending: REV-0335 re-issue after a cancelled reservation (current behaviour: refused, safe default).
