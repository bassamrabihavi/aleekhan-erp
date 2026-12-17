# PHASE_03 Trace Map (step 03.8)

**Scope sources**
- `handoff/03_PHASE_PLAN/PHASE_03.md`: DB domain, backend/API, engine rules, steps 03.1–03.8, cross-cutting requirements, Gate, mandatory outputs.
- Acceptance cases with `minimum_phase` 3 (ENG-01..ENG-05): `handoff/06_TEST_AND_ACCEPTANCE/GLOBAL_ACCEPTANCE_CASES.csv`.
- UI pages 7, 8, 9, 10, 11, 12, 13, 14, 17: `handoff/08_UI_AND_UX/UI_PAGE_PHASE_MAP.csv`.
- Decisions in `control/decisions/DECISION_LOG.md` from 2026-12-03 to 2026-12-16.

Each row runs: requirement → implementing files → tests → evidence → review → status.

**Status values**
- **DONE:** implemented, with evidence and a review PASS.
- **PARTIAL:** part done; the rest is named with an owner.
- **EMPLOYER:** needs an employer action, answer or signature; agents cannot close it.
- **CARRIED:** deliberately left to a later phase or to the staging server, with the reason.
- **PROVISIONAL:** rests on a DEC-068 default; the employer confirms or changes it.

Counts are copied from the cited logs; nothing is estimated. Test paths are under `backend/platform_core/tests/` unless stated.

## Evidence sets
- **C7** = full local CI on `e0db294` (03.7), `bash tools/ci_local.sh`, machine cloud-vm, PostgreSQL 16: `reports/phase-03/step-7/logs/`. `summary.md`: 13/13 PASS; tree ids of backend, frontend, tools, ops, docs equal `e0db294` (reviewer checked).
- **C6** = the same on `86bce2e` (03.6): `reports/phase-03/step-6/logs/`, 13/13 PASS.
- **C8** = full local CI on `5cf5daa` (03.8; code = `519913d`): `reports/phase-03/step-8/logs/ci/`. Result: `13/13 stages PASS`.
- **C7-shots** = `reports/phase-03/step-7/screenshots/` (179 PNG; 44 of them PHASE_03 = 11 sets × 4 widths).
- **F5** = fidelity run on `40db586`: `reports/phase-03/step-5/fidelity/BASELINE.md`, `step-5/logs/orchestrator/fidelity.log`.
- **Gn** = private golden runs on work-windows (counts only): `step-3/logs/orchestrator/pytest_golden_phase03.log` (also 03.4, 03.5 re-runs).
- **Sn** = per-step evidence `reports/phase-03/step-n/logs/` plus the reviewer re-runs in `step-n/REVIEW*.md`.
- **O8** = orchestrator evidence of 03.8: `step-8/logs/rc371b_roles_check.json` (before the REV-0371 fix: 129 passed, 1 failed — the workflow probe) and `rc371_roles_check.json` (after: 130 passed, 0 failed).

## C7 results (latest complete run)
| Stage | Log | Result |
|---|---|---|
| lint | `01_lint.log` | PASS |
| type (mypy strict) | `02_type.log` | PASS |
| tools | `03_tools.log` | PASS |
| unit / integration | `04_unit.log` | PASS: 2340 passed, 7 skipped, 16 deselected |
| migration up / zero / up + makemigrations --check | `05_migration.log` | PASS |
| API contract | `06_contract.log` | PASS: 18 passed |
| authorization | `07_authz.log` | PASS: 2461 passed |
| frontend (lint, typecheck, vitest, build) | `08_frontend.log` | PASS: vitest 116/116 |
| E2E (real backend) | `09_e2e.log` | PASS: 40 passed + backend-down 1 |
| perf (PHASE_00..03) | `10_perf.log`, `perf_phase03.json` | PASS |
| security | `11_security.log` | PASS: secret scan full history 303 commits 0; pip-audit runtime 0; npm 0 |
| ops | `12_ops.log` | PASS: roles 129/129; drill PASS; rehearsal failures 0 |
| artifacts | `13_artifacts.log` | PASS |

C8 on `519913d`: `lint, type, tools, unit (2340 passed, 7 skipped), migration, contract (18), authz (2461), frontend (116/116), e2e (40 + 1), perf, security, ops (roles 130/130), artifacts: all PASS`.

## 1. Phase sections (PHASE_03.md)
| # | Requirement | Implementing files | Tests | Evidence | Review | Status |
|---|---|---|---|---|---|---|
| D1 | DXFArtifact (SHA-256, units as read, one CURRENT_APPROVED per style revision + purpose) | `engineering/models.py`, `dxf.py`, 0030/0031 | `test_phase03_engine_services.py::test_dxf_register_same_bytes_aliases_and_approve_by_registrant_supersedes`, `::test_dxf_register_refuses_unclean_or_other_upload_types`; `test_api_phase03_flows.py::test_dxf_register_same_bytes_approve_current_and_queue_extraction` | C7 `04_unit.log` | 03.2–03.4 PASS | DONE (DEC-029: registrant may approve) |
| D2 | Candidate (red ACI 1 + historical grouping, warnings, source hash) | `engineering/dxf_parse.py`, `candidates.py`, `dxf_jobs.py` | `test_phase03_engine_pure.py::test_parser_*`, `test_phase03_engine_services.py::test_extraction_run_publishes_candidates_only_on_success_and_never_a_code` | C7; G3 | 03.3 PASS | DONE |
| D3 | TrackerLink (tracker rows read-only, link + review) | `engineering/tracker_import.py`, `tracker_rules.py`, 0037 | `test_api_phase03_flows.py::test_tracker_links_are_suggested_confirmed_once_and_revoked`, `test_phase03_engine_services.py::test_tracker_links_suggest_confirm_one_per_row_and_revoke`, `test_phase03_integration_imports.py` | C7 | 03.3/03.6 PASS | DONE (DEC-007 C) |
| D4 | Die + die code (14-digit text, reserve/confirm, re-issue) | `engineering/die_codes.py`, `diecode.py`, 0031/0035 | `test_phase03_schema.py::test_die_code_is_refused_without_an_active_rule_and_equals_its_segments`, `test_api_phase03_flows.py::test_die_code_reserve_guard_owner_exception_confirm_sod_and_near_duplicate_warning`, `::test_die_code_reissue_after_cancel_only_by_engineering_approver_with_reason`, races | C7; G3 1049/1049 | 03.3 R2 / 03.4 PASS | DONE (DEC-008 B + amendment) |
| D5 | Cliche (+ variants, conflicts) | `engineering/cliches.py`, `cliche_import.py` | `test_phase03_engine_services.py::test_cliche_conflict_disputes_blocks_and_keep_as_separate_resolves`, `test_phase03_integration_imports.py::test_cliche_import_conflict_queue_and_no_destructive_overwrite` | C7; G3 (12 codes → 12 conflicts) | 03.3/03.6 PASS | DONE (DEC-009 A) |
| D6 | Jig, SkivingPlan | `engineering/tools.py` | `test_api_phase03_flows.py::test_skiving_revision_regions_are_text_and_f_label_is_not_converted`; E2E pages 13/14 | C7 | 03.3–03.5 PASS | DONE; F label → thickness **refused** (DEC-065 OPEN) |
| D7 | EngineeringRevision (released revision immutable) | `engineering/changes.py`, 0031 frozen-content guard | `test_phase03_engine_services.py::test_revision_approval_supersedes_and_keeps_the_old_revision_immutable`, `::test_revision_maker_cannot_approve_and_skiving_conversion_is_not_decided` | C7 | 03.3 PASS | DONE |
| D8 | FabricationRequest (six stages, one role each) | `engineering/fabrication.py`, `supply_*` | `test_api_phase03_flows.py::test_six_fabrication_stages_one_role_each_receipt_without_double_count`, `test_phase03_engine_services.py::test_six_stages_receipt_by_toolroom_only_and_fit` | C7; E2E ENG-05 | 03.3–03.5 PASS | DONE |
| D9 | ToolLocationProjection (from toolroom events) | `engineering/projection.py`, `integration/dispatcher.py` | `test_phase03_integration_jobs.py::test_dead_lettered_projection_event_records_compensation_and_rebuild_repairs` | C7 | 03.6 PASS (REV-0337 closed) | DONE |
| D10 | Source provenance, migration/commit, backward compatibility | raw values + row no + formula flag + file hash (0037); outbox `schema_migration`; additive contract 0.9.0 → 0.10.0-draft (breaking removals of planned-only ops documented in 03.4) | `test_api_contract_planned_phase03.py`, contract tests | C7 `06_contract.log` | 03.1/03.4/03.6 PASS | DONE |
| B1 | Sandbox parse / jobs | `dxf_parse.py` (pure, limits), `dxf_jobs.py` (retries, RUN_STALE), DEC-073 retry | `test_phase03_engine_pure.py::test_parser_limits_are_enforced`, `test_phase03_integration_jobs.py`, `test_phase03_dec071_dec073.py` | C7 | 03.6/03.7 PASS | PARTIAL: parse runs in the app process, no OS sandbox (CARRIED to the ADR-001 worker) |
| B2 | Candidate review | `candidates.py`, page 7 | `test_api_phase03_flows.py::test_candidate_triage_proposes_a_draft_die_without_a_code_and_registers_it`; E2E ENG-02 | C7 | 03.4/03.5 PASS | DONE |
| B3 | Tracker reconciliation | tracker links + imports + freshness | see D3 | C7 | 03.6 PASS | DONE |
| B4 | Tool / cliche detail | pages 9, 12 | E2E ENG-03/ENG-04 | C7, C7-shots | 03.5 PASS | DONE |
| B5 | Versioned approval | revisions + maker-checker + MFA | `test_api_phase03_flows.py::test_die_revision_maker_checker_owner_exception_and_412`, `test_phase03_engine_services.py::test_mfa_is_required_for_approvals` | C7 | 03.4 PASS | DONE |
| B6 | Tool fabrication workflow | see D8 | E2E ENG-05 | C7 | 03.5 PASS | DONE |
| E1 | Read-only DXF parsing, red ACI 1, historical grouping | `dxf_parse.py` | `test_phase03_engine_pure.py::test_parser_groups_red_contours_with_their_texts_and_hashes_the_source`, `::test_parser_no_red_entity_warns_and_returns_no_candidate` | C7; G3 | 03.3 PASS | DONE |
| E2 | Tracker code / description workflow | `tracker_rules.py`, `die_codes.py` | `test_phase03_golden_harness.py::test_dec008_replay_of_the_tracker_code_register` | G3 1049/1049 | 03.3 R2 PASS | DONE (server-side path: REV-0361 **PARTIAL**) |
| E3 | Geometry warnings | `dxf_parse.py` warnings (`SMALL_GROUP_DROPPED`, `BYLAYER_RED_NOT_RESOLVED`, …) | `test_phase03_engine_pure.py::test_parser_small_groups_are_dropped_with_a_warning`, `::test_parser_reports_unknown_units_never_assumes_millimetres` | C7; G3 | 03.3 PASS | DONE |
| E4 | Never auto-issue an ERP tool code | parser never returns a code; reserve/confirm only | `test_phase03_engine_pure.py::test_parser_never_proposes_a_code_and_summary_is_counts_and_hashes_only` | C7 | 03.3 PASS | DONE |
| E5 | Every rule has a golden test and an owner; unknown → block | DEC-065/066/067 → explicit refusals (`RULE_NOT_APPROVED`, `WATCHED_FOLDER_NOT_DECIDED`, `AT_RISK_NOT_DECIDED`) | `test_phase03_engine_pure.py::test_open_decisions_are_rule_not_approved` | C7 | 03.3 PASS | DONE |

## 2. Steps 03.1–03.8
| Step | Commit | Report | Review | Rework |
|---|---|---|---|---|
| 03.1 Discovery & Contract | 82d991b | `step-1/REPORT.md` | `step-1/REVIEW.md` PASS | 0 |
| 03.2 Database | ab40ec3 | `step-2/REPORT.md` | `step-2/REVIEW.md` PASS | 0 |
| 03.3 Domain Engine | 24746aa | `step-3/REPORT.md` | `step-3/REVIEW_R1.md` REWORK (REV-0333 P1) → `REVIEW.md` PASS | 1 |
| 03.4 Backend/API | a93ae95 | `step-4/REPORT.md` | `step-4/REVIEW.md` PASS | 0 |
| 03.5 UI | 40db586 | `step-5/REPORT.md` | `step-5/REVIEW_R1.md` REWORK (REV-0344 P1) → `REVIEW_R2.md` PASS | 1 |
| 03.6 Integration | 86bce2e | `step-6/REPORT.md` | `step-6/REVIEW.md` PASS | 0 |
| 03.7 Security & Ops | e0db294 | `step-7/REPORT.md` | `step-7/REVIEW.md` PASS | 0 |
| 03.8 Report & Review | 519913d | `step-8/REPORT.md` | (this review) | — |

All reviewer verdicts are advisory until DEC-036 is approved.

## 3. Cross-cutting requirements
| Area | Evidence | Status |
|---|---|---|
| DB: migration + FK/check/index + audit/outbox + rollback | 0030–0038; round trips S2–S5, C6/C7 `05_migration.log`; rehearsal E/F (C7 `12_ops.log`); `test_phase03_step7_ops.py::test_rev0362_*` | DONE; reverses with business rows are refused by design → restore from backup (**EMPLOYER** acknowledges) |
| API: OpenAPI compatibility, idempotency, auth, errors | `docs/api/openapi-draft.yaml` 0.10.0-draft; `test_api_phase03_contract.py::test_every_write_requires_an_idempotency_key`, `::test_every_versioned_write_requires_if_match`; C7 `06_contract.log`, `07_authz.log` | DONE |
| UI: RTL, 4 sizes, a11y, role-sensitive, real screenshots | C7-shots; E2E axe checks, keyboard test, viewer/employee denial; F5 | DONE, except UIP-005 (page 08 @390 = 90.0%, DEC-061 exception; re-measured on 5cf5daa: still 90.0%; pages 10/12 @390 = 94.8% on Linux Chromium, REV-0382) |
| ENGINE: deterministic contract, golden tests, traceability | G3; property tests; private DXF determinism | PARTIAL: see G1 |
| SEC: RBAC/ABAC, threat analysis, redaction, secure logs, scan | `docs/security/PHASE_03_SECURITY_CHECKLIST.md`; `test_phase03_step7_privacy.py`, `test_phase03_step7_pii.py`; C7 `11_security.log`; REV-0373 redaction (519913d) | DONE (sign-off **EMPLOYER**) |
| QA: unit / integration / E2E / race / property / migration / security + independent evidence | C6, C7, per-step reviewer re-runs (lint/type/tools, `pytest -k phase03` 522 passed / 5 skipped in 03.6, 32 new tests and roles 129/129 in 03.7) | DONE; GitHub CI on PG 17 not linked (REV-0363) |

## 4. Gate criteria (PHASE_03.md «Gate پذیرش»)
| # | Criterion | Evidence | Status |
|---|---|---|---|
| G1 | Golden DXF extracted expected rows | Private DXF (3 files): deterministic parse, units from the header (`$INSUNITS` 5 = cm), candidates 4 / 92 / 24 with warnings (G3, counts only). Expected candidates are asserted on synthetic drawings (`test_phase03_engine_pure.py::test_parser_groups_red_contours_with_their_texts_and_hashes_the_source`; E2E ENG-01: 3 candidate rows). No engineering-approved expected list for the real files exists. | **PARTIAL / EMPLOYER**: engineering confirms the counts (or supplies an expected list) |
| G2 | Latest tracker linkage | DEC-008 replay 1049/1049 (G3); golden run only from the APPLIED batch with the rule's hash (`test_phase03_engine_services.py::test_golden_run_only_from_the_rules_own_applied_tracker_batch`, `test_phase03_integration_imports.py::test_golden_run_replays_the_imported_register_and_counts_invalid_formula_outputs`); tracker links suggested / confirmed once / revoked | **PARTIAL**: server-side import → golden → activation never run on the private tracker (REV-0361, Gate precondition) |
| G3 | No destructive overwrite | `test_phase03_integration_imports.py::test_tracker_dry_run_then_apply_is_idempotent_and_never_overwrites`, `::test_a_newer_tracker_never_overwrites_the_registry`, `::test_tracker_apply_failure_rolls_back_and_can_be_applied_again`; `test_phase03_engine_services.py::test_staging_rows_untouched`; legacy codes never corrected (`test_phase03_schema.py::test_legacy_codes_keep_their_exception_and_are_never_corrected`) | DONE |
| G4 | Cliche conflict block | `test_phase03_integration_imports.py::test_cliche_import_conflict_queue_and_no_destructive_overwrite`; `test_api_phase03_flows.py::test_cliche_conflict_keep_as_separate_and_customer_artwork_is_commercial_only`; `test_phase03_engine_services.py::test_fabrication_of_a_cliche_needs_customer_artwork`; E2E ENG-04 (UI disabled, server refuses); G3 12 → 12 | DONE |
| G5 | Engineering / Commercial / Supply / Warehouse responsibility tested | `test_phase03_step7_privacy.py` (20 roles × 112 operations = matrix); `test_api_phase03_flows.py::test_six_fabrication_stages_one_role_each_receipt_without_double_count`; `test_phase03_engine_services.py::test_cliche_artwork_is_commercial_only`, `::test_toolroom_moves_and_inspection_are_the_only_way_out_of_quarantine`; E2E ENG-05 (supply never posts a receipt) | DONE |
| G6 | No known open Critical/P0 | P1s REV-0333, REV-0344 closed; none open (section 8) | DONE |
| G7 | No mandatory test FAIL / unexplained SKIP | 7 skips with reasons (private golden ×5 without `ALEEKHAN_PRIVATE_DIR`, clamd, Planning golden file) | DONE, but the private golden must still run (G2) |
| G8 | Migrations reversible or approved compensation | round trips; rehearsal E/F; refusals by design | DONE (**EMPLOYER** acknowledges) |
| G9 | Permission matrix approved | v3.0 (DEC-062) + amendments 2026-12-08, 2026-12-15 (v3.1); v3.2 rests on DEC-073 (a) **PROVISIONAL** | PARTIAL: **EMPLOYER** confirms DEC-073 |
| G10 | CI report linked to the commit | C7 tree ids = e0db294; C8 on 5cf5daa (code = 519913d) `tree ids match (backend, frontend, tools, ops, docs, .github = 5cf5daa)`; GitHub CI PG 17 green on aa5454d: https://github.com/bassamrabihavi/aleekhan-erp/actions/runs/49963869433 (REV-0363 closed) | DONE |
| G11 | Real, non-demo UI | every page on the real API; later-phase blocks «در دست ساخت» without numbers; synthetic data labelled | DONE |
| G12 | Whole scope traceable | this file | DONE |
| G13 | Employer and auditor acceptance; checklist signed | sign-off rows blank on purpose | **EMPLOYER** |

## 5. Acceptance cases (minimum_phase 3)
| Case | Expected | Tests | Status |
|---|---|---|---|
| ENG-01 red ACI 1 die geometry selection | candidates + warnings with source hash | `test_phase03_engine_pure.py::test_parser_groups_red_contours_with_their_texts_and_hashes_the_source`, `::test_parser_small_groups_are_dropped_with_a_warning`; G3; E2E «ENG-01» | DONE |
| ENG-02 DXF to tracker workflow | ERP code only via tracker workflow, never the parser | `::test_parser_never_proposes_a_code_and_summary_is_counts_and_hashes_only`; `test_phase03_engine_services.py::test_die_code_without_active_rule_is_rule_not_approved`; E2E «ENG-02», «ENG-03» | DONE |
| ENG-03 revision changes to tool | previous released revision immutable | `test_phase03_engine_services.py::test_revision_approval_supersedes_and_keeps_the_old_revision_immutable`; 0031 frozen-content guard | DONE |
| ENG-04 cliche same code, conflicting dimensions | flag for manual decision | G4 tests; E2E «ENG-04» | DONE |
| ENG-05 non-approved tool location change | warehouse confirmation required | `test_phase03_engine_services.py::test_six_stages_receipt_by_toolroom_only_and_fit`, `::test_toolroom_moves_and_inspection_are_the_only_way_out_of_quarantine`; E2E «ENG-05» | DONE (DEC-064 minimal toolroom) |

## 6. UI pages
| Page | Implementation (route) | Screenshots (C7-shots) | Fidelity F5 min | Status |
|---|---|---|---|---|
| 7 DXF extraction | `DiesPage.tsx` `DxfPage` (`/engineering/dxf`) | `phase03-page07-dxf-*` | 96.1 | DONE |
| 8 Die bank and coding | `DiesPage.tsx` `DieRegistryPage` (`/engineering/dies`) | `phase03-page08-dies-viewer-*`, `phase03-page08-dies-near-duplicate-*` | 90.0 (@390 only) | DONE with UIP-005 exception |
| 9 Die record | `DieDetailPage.tsx` (`/engineering/dies/{id}`) | `phase03-page09-die-record-*` | 95.5 | DONE |
| 10 Fabrication and supply | `FabricationPage.tsx` (`/supply/fabrication`) | `phase03-page10-fabrication-*` | 95.6 | DONE |
| 11 Cliche bank | `ClichesPage.tsx` `ClicheRegistryPage` (`/engineering/cliches`) | `phase03-page11-cliches-*` | 96.0 | DONE (browser import disabled with reason, DEC-072 a PROVISIONAL) |
| 12 Cliche record and approval | `ClichesPage.tsx` `ClicheDetailPage` | `phase03-page12-cliche-record-*` | 95.4 | DONE |
| 13 Jigs | `ToolsPage.tsx` `JigsPage` (`/engineering/jigs`) | `phase03-page13-jigs-*` | 95.3 | DONE |
| 14 Skiving | `ToolsPage.tsx` `SkivingPage` (`/engineering/skiving`) | `phase03-page14-skiving-*` | 95.5 | DONE (UIP-006: older approved revision fallback) |
| 17 Technical package | `ToolsPage.tsx` `PackagesPage` (`/engineering/packages`) | `phase03-page17-package-*` | 95.8 | DONE (release locked «در دست ساخت — فاز ۴», DEC-063) |
| Denied roles | nav + server 403 | `phase03-forbidden-employee-dies-*` | — | DONE |

No rule-admin page (DEC-071 b PROVISIONAL), no browser tracker/cliche upload (DEC-072 a), no retry button on page 7 (API only).

## 7. Decisions relevant to PHASE_03
- APPROVED: DEC-007 C, DEC-008 B (+ amendment 2026-12-08 re-issue), DEC-009 A, DEC-029 A, DEC-061 (+ G-1, + page 08 @390 exception 2026-12-15), DEC-062 v3.0 (+ amendments 2026-12-08, 2026-12-15 ×2), DEC-064, DEC-068. REJECTED: DEC-063.
- PROVISIONAL (DEC-068 default, asked 2026-12-15 16:46 UTC, applied 2026-12-16): DEC-069 (a), DEC-070 (a), DEC-071 (b), DEC-072 (a), DEC-073 (a) — packet `control/decisions/DEC-069_PACKET.md`.
- OPEN (refused explicitly in code): DEC-065, DEC-066, DEC-067.

## 8. Review issues raised in PHASE_03
- **P1, closed:** REV-0333 (03.3 name key), REV-0344 (03.5 paging).
- **P2, closed:** REV-0311, 0312, 0323, 0334, 0335, 0341, 0345; REV-0371, REV-0372 (closed in 519913d, review pending).
- **P2, open:** REV-0361 (private golden evidence, Gate precondition).
- **P3, closed:** REV-0313, 0314, 0321, 0324, 0336, 0337, 0338, 0339, 0340, 0342, 0343, 0346, 0362; REV-0373 (519913d, review pending).
- **P3, to the UI polish backlog:** REV-0347 (UIP-006), REV-0348 (UIP-007).
- **P3, open:** REV-0363 (GitHub CI PG 17), REV-0364 (merge PR 1 + reconcile Aio-Prog).
- **REV-0322 [P2]:** DECISION_LOG records the employer answer of 2026-12-08 (owner keeps no cliche-approval / package-release cell); reviews 03.3/03.7 and checklist §7 still call it open → **EMPLOYER** confirms closure.

## 9. Mandatory outputs
| Output | Where |
|---|---|
| CHANGELOG | `CHANGELOG.md` PHASE_03 section (03.2, 03.5 and 03.8 entries added in 03.8) |
| Migration IDs | 0030–0038 (`docs/db/ERD.md` §8.1; rows 0035–0038 added in 03.8) |
| Updated ERD / OpenAPI | `docs/db/ERD.md` §8; `docs/api/openapi-draft.yaml` 0.10.0-draft; `docs/api/API_RUNTIME.md` §15–17 |
| Diff | `git diff ddeea3a 519913d` (source: 141 files under backend/frontend) |
| tests.xml / logs | C6/C7 `pytest-*.xml`, per-step `pytest_full.xml`; C8 `step-8/logs/ci/pytest-*.xml` |
| Security artifacts | C7 `secret_scan.json`, `pip_audit_runtime.json`, SBOMs; `docs/security/PHASE_03_SECURITY_CHECKLIST.md` |
| UI screenshots | C7-shots; F5 shots |
| Recorded conflicts | `docs/discovery/PHASE_03_DISCOVERY.md` C-77..C-103; private import counts in G3 (12 cliche conflicts) |
| Evidence links | this file |
| Signed checklist | **EMPLOYER** (blank sign-off rows) |
| New decisions | `control/decisions/DECISION_LOG.md` 2026-12-03..16 |
| Rollback | `docs/ops/ROLLBACK.md` §3c, `PHASE_REPORT.md` §8, each step's REPORT |
