# PHASE_04 Trace Map (step 04.8)

**Scope sources**
- `handoff/03_PHASE_PLAN/PHASE_04.md`: DB domain, backend/API, engine rules, steps 04.1–04.8, cross-cutting requirements, Gate (a)–(e), mandatory outputs.
- Acceptance cases with `minimum_phase` 4 (BOM-01, BOM-02, OPC-01, TIME-01, TIME-02): `handoff/06_TEST_AND_ACCEPTANCE/GLOBAL_ACCEPTANCE_CASES.csv`.
- Special packs (as listed in `docs/discovery/PHASE_04_DISCOVERY.md` §1): 05_06 QA 1–16 (`handoff/08_UI_AND_UX/DESIGN_CATALOG_52/05_06_prd_listgh/QA_TESTS.md`), 13_20 QA 15–16 (`handoff/08_UI_AND_UX/DESIGN_CATALOG_52/13_20_engineering_supply/QA_TESTS.md`), TC01–TC07 / TC18 / TC19 / TC21 (`handoff/10_REFERENCE_SPECS/time_capacity_v1/07_TEST_ACCEPTANCE_FA.md`), Security 1–4, 6 (`handoff/10_REFERENCE_SPECS/time_capacity_v1/06_SECURITY_PRIVACY_FA.md`).
- UI pages 5, 6, 15, 16 (+ page 17 release): `handoff/08_UI_AND_UX/UI_PAGE_PHASE_MAP.csv`.
- Decisions in `control/decisions/DECISION_LOG.md` from 2026-12-17 to 2026-12-18.

Each row runs: requirement → implementing files → tests → evidence → review → status.

**Status values**
- **DONE:** implemented, with evidence and a review PASS.
- **PARTIAL:** part done; the rest is named with an owner.
- **EMPLOYER:** needs an employer action, answer or signature; agents cannot close it.
- **CARRIED:** deliberately left to a later phase or to the staging server, with the reason.
- **PROVISIONAL:** rests on a DEC-068 default; the employer confirms or changes it.

Counts are copied from the cited logs; nothing is estimated. Test paths are under `backend/platform_core/tests/` unless stated; `file::test` names were checked to exist by a script (end of this file). E2E tests are cited by the start of their title in `frontend/e2e/phase04.spec.ts`.

## Evidence sets
- **CF** = full local CI (`bash tools/ci_local.sh`, 13 stages) on one commit before the Gate packet (DEC-083): **commit 7df109b, clean detached worktree, `reports/phase-04/step-8/logs/ci_7df109b/` — all 13 stages PASS: unit 2719 passed / 8 skipped (with reasons) in 14.6 min, e2e 47 + 1 passed, migration ROUNDTRIP OK, ops (roles, drill, rehearsal A–H) PASS, security (secret scan, pip-audit, npm audit) PASS**
- **C3** = full local CI on `3c9cc9a` (04.3 rework 2, contains the 04.4 API), clean worktree: `reports/phase-04/step-3/logs/ci_3c9cc9a/`. `summary.md`: 12 stages PASS, unit `1 failed, 2662 passed, 8 skipped, 16 deselected` (test isolation in `test_phase02_migration_0029.py`, fixed in `f19f40f`; ordered re-run `50 passed`, `reports/phase-04/step-3/logs/rework3_pytest.log`); contract `18 passed`; authz `3251 passed`; frontend vitest `121 passed`; E2E `40 passed` + `1 passed`; ops `drill PASS`, `rehearsal PASS (failures: 0)`.
- **C2** = clean worktree of `538826f` (04.2): `reports/phase-04/step-2/logs/rerun_538826f/` — unit `2384 passed, 7 skipped`; E2E 40 + 1 passed. Run A (13bfc71) for the other stages: `reports/phase-04/step-2/logs/summary.md`.
- **C7** = `security` + `ops` stages on `836f12c` + uncommitted 04.7 work (REV-0473: dirty worktree): `reports/phase-04/step-7/logs/ci/` — secret scan 0, pip-audit runtime 0, npm audit 0; roles `180 / 0`, drill PASS, rehearsal A–H 0 failures. Re-run by the 04.7 reviewer on the commit `8e0afd0` (`step-7/REVIEW.md`).
- **E5** = E2E of 04.5: `reports/phase-04/step-5/logs/e2e_run/09_e2e.log` — `47 passed` + backend-down `1 passed` (backend tree of `af48e0c`, REV-0451; the reviewer re-ran on `664b273`: phase04 7/7 green).
- **E8** = 04.8 E2E: `reports/phase-04/step-8/logs/e2e-phase04.log` (`7 passed`, phase04 spec) and `reports/phase-04/step-8/logs/fix-e2e-phase03-phase04.log` (`15 passed`, phase03 + phase04 specs, after `7df109b`).
- **T8** = 04.8 targeted pytest: `reports/phase-04/step-8/logs/fix-pytest-related.log` (`156 passed`, 15 files listed in the log), `pytest-phase04-a.log` (`212 passed`), `pytest-phase04-b.log` (`43 passed`; the file lists of a / b are not recorded in the logs); vitest `141 passed` (`fix-vitest.log`); lint / typecheck / build / ruff / mypy / makemigrations exit 0 (`fix-*.log`).
- **S5** = screenshots of 04.5: `reports/phase-04/step-5/screenshots/` (40 PNG, 10 views × 1440 / 1180 / 768 / 390).
- **F8** = fidelity, 18 pages, two consecutive runs on 7df109b + the REV-0481 harness fix (max delta 0.22 points): `reports/phase-04/step-8/fidelity/BASELINE.md` (= run1), `run1/`, `run2/` (logs `fidelity-run1.log`, `fidelity-run2.log`), `METHOD_AND_EXCEPTIONS.md`; drift investigation `step-8/logs/fidelity_investigation/`, PHASE_03 comparison `step-8/logs/fidelity_compare_519913d/`.
- **SP** = speed pass (migration layout of 0004 / 0007 / 0019 / 0030): `reports/phase-04/speed/schema_diff.txt` (pg_dump byte-identical at 0003 / 0004 / 0007 / 0019 / 0030 / head and after reverse), `timing.txt` (747.74 s → 326.19 s).
- **Rn** = the reviewer re-runs in `reports/phase-04/step-n/REVIEW.md`.

## 1. Phase sections (PHASE_04.md)
| # | Requirement | Implementing files | Tests | Evidence | Review | Status |
|---|---|---|---|---|---|---|
| D1 | Part / Assembly / BOM (node tree per style revision, lines per role) | `engineering/bom_models.py`, `bom.py`, `bom_aggregate.py`, 0039/0040 | `test_phase04_schema.py::test_bom_02_one_root_parent_in_same_revision_parts_are_leaves`, `test_phase04_engine_services.py::test_bom02_multilevel_aggregate_through_the_engine`, `test_api_phase04_flows.py::test_bom_tree_lines_validation_approval_and_reads` | C3; R2–R4 | 04.2–04.4 PASS | DONE |
| D2 | MaterialRole (unbounded roles, catalogue seed) | 0041 seed, `engineering/phase04_reference.py` | `test_phase04_schema.py::test_seed_is_the_seven_handoff_roles_and_two_disabled_sources`, `test_api_phase04_flows.py::test_reference_roles_attributes_resource_classes_and_templates` | C3 | 04.2/04.4 PASS | DONE |
| D3 | Consumption / Waste rules | `engineering/bom.py` (waste source RULE / LINE / UNKNOWN), waste-rule tables | `test_phase04_engine_services.py::test_bom_waste_rule_source_needs_an_approved_rule_dec031`, `test_api_phase04_flows.py::test_waste_rules_and_legacy_import_stay_closed_dec031` | C3 | 04.3/04.4 PASS | DONE; waste-rule **approval closed** (DEC-031 (a) APPROVED) |
| D4 | OPC DAG | `engineering/opc_models.py`, `opc.py`, `opc_graph.py`, 0040 cycle trigger | `test_phase04_engine_pure.py::test_opc_cycle_property_matches_the_closure_reference`, `test_phase04_schema.py::test_opc_01_two_concurrent_edges_cannot_close_a_cycle` | C3 | 04.2/04.3 PASS | DONE |
| D5 | Study / RawObservation (append-only, corrections, no operator identity) | `engineering/time_models.py`, `time_study.py`, 0040 | `test_phase04_schema.py::test_inv_04_11_observation_append_only_exclusion_and_corrections`, `test_phase04_engine_services.py::test_time_observations_append_only_idempotent_no_identity` | C3 | 04.2/04.3 PASS | DONE (DEC-080 (b)) |
| D6 | StandardTimeRevision (draft → approve → publish) | `engineering/time_standards.py` | `test_phase04_engine_services.py::test_time_standard_draft_approve_publish_and_resolution`, `::test_standard_approval_is_refused_when_the_included_sample_set_changed` | C3 | 04.3 PASS | DONE; approve / publish **closed until the DEC-011 method sheet is signed** (EMPLOYER) |
| D7 | Source provenance, migration / commit, backward compatibility | provenance columns (0039, immutable in 0040), import hash, outbox `schema_migration`; contract 0.11.0 → 0.12.0-draft | `test_phase04_integration.py::test_item_list_dry_run_then_apply_staging_conflicts_freshness_and_idempotency`, `test_api_phase04_contract.py::test_every_phase04_operation_is_implemented_and_nothing_is_planned` | C3 `06_contract.log` | 04.1/04.4/04.6 PASS | DONE; contract **not purely additive** in 0.12.0 (tightened request schemas, `listBomAttributeValues` requires `kind`; see §3) |
| B1 | BOM edit / version & aggregate API | `api/phase04/` (BOM views) | `test_api_phase04_flows.py::test_bom_tree_lines_validation_approval_and_reads`; E2E «BOM-01 / BOM-02 (page 15)» | C3; E5; E8 | 04.4/04.5 PASS | DONE (node edit UI not built, 04.5 §4) |
| B2 | OPC graph validation | `opc_graph.py`, `api/phase04/` (OPC views) | `test_api_phase04_flows.py::test_opc_graph_operations_resources_and_approval_dec010`; E2E «OPC-01 (page 16)» | C3; E5 | 04.4/04.5 PASS | DONE |
| B3 | Study capture / approval UI | `frontend/src/pages/TimeStudyPage.tsx` | E2E «TIME-01 / TIME-02»; `frontend/src/phase04.test.tsx` "time study (sub-view of page 16)" | E5; T8 vitest | 04.5 PASS | DONE (approve / publish visibly closed, DEC-011) |
| B4 | PRD.Form / listGH read-only generation | `engineering/production_sheets.py`, `api/phase04/sheet_views.py`, `frontend/src/pages/ProductionSheetPage.tsx` | `test_phase04_engine_services.py::test_production_sheet_only_for_a_released_package_hash_and_supersede`, `test_api_phase04_flows.py::test_release_through_the_0304_endpoint_and_production_sheet_dec075_dec079`; E2E «release (page 17, DEC-075)» | C3; E5; E8 | 04.3–04.5 PASS | PARTIAL: JSON snapshot + hash; **PDF not built** (REV-0443, DEC-079 (a)) |
| E1 | Multilevel BOM, no double count | `bom_aggregate.py` | `test_phase04_engine_pure.py::test_bom02_hand_computed_multilevel_example`, `::test_bom02_property_aggregate_equals_the_occurrence_walk` | C3 | 04.3 PASS | DONE |
| E2 | Variable material roles, colour / finish / waste | `bom.py`, `bom_aggregate.py` | `test_phase04_engine_pure.py::test_bom02_colours_and_units_are_never_added_together`, `test_phase04_engine_services.py::test_bom01_lines_per_role_unbounded_and_labels_derived` | C3 | 04.3 PASS | DONE |
| E3 | Dependency graph | `opc_graph.py` | `test_phase04_engine_pure.py::test_parallel_operations_share_a_level`, `::test_would_close_cycle_equals_adding_the_edge` | C3 | 04.3 PASS | DONE |
| E4 | Person / machine / wait time separation | `time_study.py`, `time_standards.py` | `test_phase04_engine_pure.py::test_time02_five_durations_stay_separate_and_never_sum`, `test_phase04_schema.py::test_tc02_step4_observation_validation_and_time02_separate_durations` | C3 | 04.2/04.3 PASS | DONE |
| E5 | Every rule has a golden test and an owner; unknown → block | refusal catalogue (49 reasons), `phase04_refusals.py`; closed rules `RULE_NOT_APPROVED` | `test_phase04_engine_pure.py::test_refusal_catalogue_matches_golden`, `::test_closed_rules_are_rule_not_approved_with_their_decision`; `test_api_phase04_contract.py::test_closed_operations_answer_rule_not_approved_with_the_engine_reason` | C3 | 04.3/04.4 PASS | DONE; private golden for Gate (b) **SKIPPED** here (§4 G-b) |

## 2. Steps 04.1–04.8
| Step | Commit(s) | Report | Review | Rework |
|---|---|---|---|---|
| 04.1 Discovery & Contract | `04a77e6` | `step-1/REPORT.md` (+ `.json`) | `step-1/REVIEW.md` PASS | 0 |
| 04.2 Database | `0566e60`, `13bfc71`, `538826f` | `step-2/REPORT.md` (+ `.json`) | `step-2/REVIEW.md` PASS | 0 (two in-step reworks before review) |
| 04.3 Domain Engine | `0459ae3`, `5b9e0f9`, `3c9cc9a` (0044), `f19f40f` | `step-3/REPORT.md` | review 1 on `5b9e0f9` REWORK (REV-0431 P1) → `step-3/REVIEW.md` PASS on `f19f40f` | 1 |
| 04.4 Backend/API | **`15c1f6a` and `4d18ecd`** (REV-0442: the modified 04.4 files went into `15c1f6a`, labelled `[04.3]`; the new files are in `4d18ecd`); pinned fields `3c9cc9a` | `step-4/REPORT.md` (+ `.json`) | `step-4/REVIEW.md` PASS | 0 |
| Speed pass (migration layout) | `cd53bc0` | `reports/phase-04/speed/` | covered by the 04.5 review tree and the CF run | — |
| 04.5 UI | `3085eb0`, `664b273` | `step-5/REPORT.md` | `step-5/REVIEW.md` PASS | 0 |
| 04.6 Integration | `ba8bf83` | `step-6/REPORT.md` (+ `.json`) | `step-6/REVIEW.md` PASS | 0 |
| 04.7 Security & Ops | `8e0afd0` | `step-7/REPORT.md` | `step-7/REVIEW.md` PASS | 0 |
| 04.8 Report & Review | `85e5b6f`, `715eb72`, `7df109b` (+ report commit) | `step-8/REPORT.md` (+ `.json`) | (this review) | — |

All reviewer verdicts are advisory until DEC-036 is approved. `REPORT.json` is missing for 04.3, 04.5 and 04.7 (REV-0472).

## 3. Cross-cutting requirements
| Area | Evidence | Status |
|---|---|---|
| DB: migration + FK/check/index + audit/outbox + rollback | 0039–0045; `test_phase04_migrations.py` (9 tests: round trips 0039–0041, 0042–0043, 0044, 0045; refusals); SP; rehearsal G/H (C7 `12_ops.log`); `test_phase04_schema.py::test_phase04_constraint_and_index_names_follow_convention` | DONE; reverses with business rows are refused by design → restore from backup (**EMPLOYER** acknowledges) |
| API: OpenAPI compatibility, idempotency, auth, errors | `docs/api/openapi-draft.yaml` 0.12.0-draft (317 paths / 386 operations, `reports/phase-04/step-4/logs/03_openapi.log`); `test_api_phase04_contract.py::test_every_write_requires_an_idempotency_key`, `::test_every_versioned_write_requires_if_match`, `::test_unknown_record_read_is_404_never_500` | DONE; **note:** 0.12.0 tightened some request schemas to the engine rules and made `kind` required on `listBomAttributeValues` (not purely additive; the PHASE_04 operations had no client before 04.5) |
| UI: RTL, 4 sizes, a11y, role-sensitive, real screenshots | S5; E2E axe checks + keyboard test + denied roles; F8 | PARTIAL: pages 5 / 6 / 16 and 15 @1180 below 95 % (UIP-008..010, **EMPLOYER** card pending); page 08 @390 87.7 % < accepted 90.0 % |
| ENGINE: deterministic contract, golden tests, traceability | refusal golden; hypothesis property tests (`test_phase04_engine_pure.py`); content hash | PARTIAL: Gate (b) private golden not run (§4) |
| SEC: RBAC/ABAC, threat analysis, redaction, secure logs, scan | `docs/security/PHASE_04_SECURITY_CHECKLIST.md`; `test_phase04_step7_privacy.py`, `test_phase04_step7_pii.py`; C7 `11_security.log` | DONE (sign-off **EMPLOYER**) |
| QA: unit / integration / E2E / race / property / migration / security + independent evidence | C3, C2, E5, E8, T8, R1–R7; race tests `test_phase04_engine_services.py::test_concurrent_dependency_edits_one_wins_the_other_gets_a_version_conflict`, `test_phase04_integration.py::test_two_concurrent_imports_with_the_same_codes_create_each_item_once`, `test_phase04_step8_stale_sweep.py::test_two_concurrent_sweeps_close_the_stale_run_once` | PARTIAL until CF (one full CI on one commit, DEC-083; REV-0423 / REV-0438 / REV-0451 / REV-0473) |

## 4. Gate criteria (PHASE_04.md «Gate پذیرش»)
| # | Criterion | Code | Tests | Evidence | Status |
|---|---|---|---|---|---|
| G-a | No proposed time / consumption in a Release without approval | `engineering/release.py` (DEC-075 rule set), 0043 / 0044 package guard | `test_phase04_engine_services.py::test_release_refused_without_an_approved_bom`, `::test_release_refused_without_an_approved_opc`, `::test_release_refused_when_the_bom_waste_is_unknown`, `::test_release_refused_when_a_time_value_is_not_published_and_allowed_without_one`, `::test_release_refused_for_the_package_maker`; `test_phase04_engine_pure.py::test_gate_a_release_shows_only_published_time_values`; `test_api_phase03_flows.py::test_package_release_runs_the_release_rules_and_change_impact_marks_at_risk_undecided`; `test_phase04_schema.py::test_production_sheet_cannot_be_issued_without_a_released_package`; E2E «release (page 17, DEC-075)» | C3; E5; E8; S5 `phase04-page17-package-released-*` | DONE |
| G-b | BOM / DXF sample reconciliation | `engineering/reconciliation.py` (DEC-077 (a) comparator, outside release), `engineering/gate_b_extract.py` | `test_phase04_engine_pure.py::test_bom_dxf_comparator_dec077_a`; `test_phase04_integration.py::test_gate_b_extract_is_checked_strictly_and_feeds_the_comparator`; `test_phase04_gate_b_golden.py::test_gate_b_bom_dxf_reconciliation_golden` (**SKIPPED** without `ALEEKHAN_PRIVATE_DIR`, never faked) | R6, R7 (skip reason printed) | **PARTIAL / EMPLOYER**: engineering prepares and signs the PRD279 / BOM-0279 extract; run on Aio-Prog per `docs/integration/GATE_B_AIO_PROG.md`; log under `reports/phase-04/step-8/logs/` |
| G-c | DAG cycle check | `opc_graph.py`, 0040 `phase04_opc_dependency_guard` (advisory lock) | `test_phase04_engine_pure.py::test_opc_cycle_property_matches_the_closure_reference`, `::test_would_close_cycle_equals_adding_the_edge`; `test_phase04_schema.py::test_opc_01_self_loop_cycle_and_cross_revision_edges_are_refused`, `::test_opc_01_two_concurrent_edges_cannot_close_a_cycle`; `test_phase04_engine_services.py::test_opc_graph_cycle_parallel_wait_and_resources`; E2E «OPC-01 (page 16)» | C3; E5; S5 `phase04-page16-opc-draft-*` | DONE |
| G-d | Unit group and shoe pair | `material/units.py`, `opc.py` (shoe route confirmation), 0040 unit-group CHECKs | `test_phase04_engine_pure.py::test_tc17_two_pieces_are_never_two_pairs`, `::test_cross_group_needs_a_material_specific_factor`; `test_phase04_schema.py::test_inv_04_08_uom_conversion_groups_copied_cross_group_needs_material`, `::test_bom_revision_lineage_output_unit_and_one_approved_per_style_revision`; `test_phase04_engine_services.py::test_conversion_proposal_decision_and_group_rule`, `::test_opc_submit_approve_guards_and_shoe_route_confirmation` | C3 | DONE |
| G-e | Immutable lineage | 0040 frozen / append-only triggers, 0044 write-once pins, DEC-078 copy lineage, sheet hash | `test_phase04_schema.py::test_inv_04_05_decided_bom_revision_and_its_children_are_frozen`, `::test_inv_04_11_observation_append_only_exclusion_and_corrections`; `test_phase04_engine_services.py::test_bom_sod_supersede_and_copy_lineage_dec078`, `::test_rev0431_db_guard_pins_are_set_on_release_approved_and_write_once`, `::test_rev0431_release_pins_bom_opc_and_a_later_approval_does_not_reach_the_sheet`; `test_phase04_engine_pure.py::test_content_hash_is_canonical`; `test_phase04_step7_privacy.py::test_raw_observations_corrections_and_audit_are_append_only_at_the_db` | C3; C7 rehearsal | DONE (DEC-082 **PROVISIONAL**; REV-0436 sheet behaviour **EMPLOYER**) |
| G-f | No known open Critical / P0 | P1 REV-0431 closed; no P0 / P1 open (§8) | — | R3 | DONE |
| G-g | No mandatory test FAIL / unexplained SKIP | skips with reasons: private golden harness (no `ALEEKHAN_PRIVATE_DIR`), clamd, Gate (b) golden | — | C3 `04_unit.log` (8 skipped); CF `reports/phase-04/step-8/logs/ci_7df109b/04_unit.log` (8 skipped, reasons printed) | PARTIAL until CF; Gate (b) owed on Aio-Prog |
| G-h | Migrations reversible or approved compensation | round trips; rehearsal G / H; refusals by design (0041 with rows, 0042 with a v4.0 role holder, 0043 with drawn numbers, 0045 with a column map or a dry-run job run) | `test_phase04_migrations.py::test_0045_reverse_is_refused_while_a_dry_run_job_run_exists` and siblings | C7 `12_ops.log`; R7 | DONE (**EMPLOYER** acknowledges) |
| G-i | Permission matrix approved | v4.0 = DEC-074 (a) APPROVED 2026-12-17 10:56 UTC (0042) | `test_phase04_step7_privacy.py::test_migrated_phase04_grants_equal_the_seed_constant`, `test_api_phase04_contract.py::test_role_by_operation_grid_of_matrix_v4` | C3 `07_authz.log` | DONE |
| G-j | CI report linked to the commit | CF on one commit | — | `reports/phase-04/step-8/logs/ci_7df109b/summary.tsv` | DONE |
| G-k | Real, non-demo UI | real API on every page; closed actions show their reason; synthetic data labelled; production line «نامشخص (فاز ۵)» | E2E phase04 (7 tests) | E5; E8; S5 | DONE |
| G-l | Whole scope traceable | this file | — | — | DONE |
| G-m | Employer and auditor acceptance; checklist signed | sign-off rows blank on purpose | — | `docs/security/PHASE_04_SECURITY_CHECKLIST.md` | **EMPLOYER** |

## 5. Acceptance cases
### 5.1 GLOBAL_ACCEPTANCE_CASES (minimum_phase 4)
| Case | Expected | Tests | Evidence | Status |
|---|---|---|---|---|
| BOM-01 unbounded material roles | correct qty, colours, waste and units | `test_phase04_engine_services.py::test_bom01_lines_per_role_unbounded_and_labels_derived`, `::test_bom_unknown_values_block_submission_one_reason_each`; `test_phase04_schema.py::test_bom_01_any_number_of_lines_per_role`, `::test_bom_line_quantities_waste_source_and_resolution_checks`; E2E «BOM-01 / BOM-02 (page 15)» | C3; E5; S5 `phase04-page15-bom-*` | DONE |
| BOM-02 multilevel components | parent / child, no double count | `test_phase04_engine_pure.py::test_bom02_hand_computed_multilevel_example`, `::test_bom02_property_aggregate_equals_the_occurrence_walk`, `::test_bom02_unknown_values_block_the_aggregate_and_name_the_lines`; `test_phase04_engine_services.py::test_bom02_multilevel_aggregate_through_the_engine` | C3; E5 | DONE |
| OPC-01 operation dependency cycle | prevent approval | see G-c; `test_api_phase04_flows.py::test_opc_graph_operations_resources_and_approval_dec010` (409 `OPC_DEPENDENCY_CYCLE`) | C3; E5 | DONE |
| TIME-01 unapproved standard cannot commit capacity | blocked with explicit reason | `test_phase04_engine_services.py::test_time_standard_draft_approve_publish_and_resolution` (`NO_APPROVED_STANDARD`, never 0); `test_api_phase04_flows.py::test_time_study_observations_standards_and_policy_dec011_dec080`; E2E «TIME-01 / TIME-02» | C3; E5; S5 `phase04-page16-time-study-*` | DONE (capacity itself is PHASE_05) |
| TIME-02 labour / machine / wait stored separately | no sum-as-single duration | `test_phase04_engine_pure.py::test_time02_five_durations_stay_separate_and_never_sum`; `test_phase04_schema.py::test_tc02_step4_observation_validation_and_time02_separate_durations`; `test_api_phase04_contract.py::test_durations_stay_separate_no_money_field_and_no_export` | C3; E5 | DONE |

### 5.2 Time-study cases (TC/07)
| Case | Tests | Status |
|---|---|---|
| TC01 no fake time | `test_phase04_engine_services.py::test_time_standard_draft_approve_publish_and_resolution`; `test_api_phase04_flows.py::test_time_study_observations_standards_and_policy_dec011_dec080` | DONE (commit itself PHASE_05) |
| TC02 correct units, separate durations | `test_phase04_schema.py::test_tc02_step4_observation_validation_and_time02_separate_durations`; `test_phase04_engine_pure.py::test_observation_validation_refusals` | DONE |
| TC03 simultaneous persons (sum of real person-seconds) | `test_phase04_engine_pure.py::test_time02_five_durations_stay_separate_and_never_sum` | DONE |
| TC04 outlier only with reason / approval, raw kept | `test_phase04_engine_services.py::test_exclusion_is_refused_after_the_study_is_closed_or_cancelled`; `test_phase04_schema.py::test_inv_04_11_observation_append_only_exclusion_and_corrections`; `test_phase04_privacy_grid.py::test_grid_scope` (observer holds no review right) | DONE (DEC-081 **PROVISIONAL**) |
| TC05 versioned standard (v1 snapshot stays) | `test_phase04_schema.py::test_one_published_standard_per_exact_scope`; `test_phase04_engine_services.py::test_standard_approval_is_refused_when_the_included_sample_set_changed` | PARTIAL: plans / re-planning are PHASE_05; publication closed (DEC-011) |
| TC06 setup per batch kept separate | `test_phase04_engine_pure.py::test_time02_five_durations_stay_separate_and_never_sum` | DONE (engine); schedule use PHASE_05 |
| TC07 drying wait without person / machine minutes | `test_phase04_engine_services.py::test_opc_graph_cycle_parallel_wait_and_resources` | DONE |
| TC18 standard conditional on the style (no family average) | `test_phase04_engine_services.py::test_time_standard_draft_approve_publish_and_resolution` (`NO_APPROVED_STANDARD`, "never a family average") | DONE |
| TC19 proposed vs approved shown, commit disabled | `frontend/src/phase04.test.tsx` "time study (sub-view of page 16)"; E2E «TIME-01 / TIME-02» (approve / publish closed) | PARTIAL: management capacity view is PHASE_05 |
| TC21 SoD on approval | `test_phase04_schema.py::test_dec011_standard_approval_needs_an_approved_policy_and_separate_people`; `test_phase04_engine_services.py::test_time_policy_approval_stays_closed_until_the_method_sheet_is_signed` | DONE (approval closed until the DEC-011 method sheet is signed — **EMPLOYER**) |

### 5.3 05_06 QA (PRD.Form / listGH)
| QA | Tests / evidence | Status |
|---|---|---|
| 1 header from the serial, leading zeros | `test_phase04_engine_services.py::test_production_sheet_only_for_a_released_package_hash_and_supersede`; E2E «release (page 17, DEC-075)» | PARTIAL: synthetic only; real header vs Excel in UAT; header fields missing from the snapshot (UIP-008) |
| 2–3 lines per role 0 / 5 / 10 / 12, no hard limit | `test_phase04_schema.py::test_bom_01_any_number_of_lines_per_role`; `test_phase04_engine_services.py::test_bom01_lines_per_role_unbounded_and_labels_derived` | DONE |
| 4 same code twice with other usage allowed; conflicting identity refused | `test_phase04_schema.py::test_bom_line_slot_unique_deferrable_and_same_material_twice_allowed`, `::test_material_code_unique_among_live_items_disputed_duplicates_kept`; `test_phase04_integration.py::test_a_newer_file_never_merges_or_overwrites_and_disputes_a_renamed_code` | DONE |
| 5 alias only by an approver; Finglish shown as a suggestion | `test_phase04_engine_services.py::test_alias_resolution_conflict_is_never_auto_resolved`; `test_phase04_engine_pure.py::test_fold_normalises_persian_arabic_spacing_digits_and_case`; `test_api_phase04_flows.py::test_material_master_match_aliases_and_conversions`; E2E «materials» | DONE |
| 6 grade eligibility | — | CARRIED (PHASE_06/08, C-132) |
| 7 change after release only via revision | `test_phase04_engine_services.py::test_rev0431_release_pins_bom_opc_and_a_later_approval_does_not_reach_the_sheet` | DONE (DEC-082 **PROVISIONAL**, REV-0436) |
| 8 listGH parts 1..N with die / print / crop / qty; source columns kept | `test_phase04_engine_services.py::test_production_sheet_only_for_a_released_package_hash_and_supersede` | PARTIAL: four listGH columns not in the snapshot (UIP-009) |
| 9 14-digit product / die codes | `test_api_phase04_contract.py::test_material_codes_are_text_and_product_codes_code14`; `test_phase04_schema.py::test_material_codes_are_text_and_no_code14_column_in_phase04` | DONE (codes themselves: PHASE_02 / PHASE_03) |
| 10 WH import | — | CARRIED (PHASE_06, C-136); the Rahkaran item list has control totals: `test_phase04_integration.py::test_item_list_dry_run_then_apply_staging_conflicts_freshness_and_idempotency` |
| 11 widths / touch | S5 (1440 / 1180 / 768 / 390) | PARTIAL: 1920 / 1366 / 1024 / 820 not measured |
| 12 two users, optimistic locking | `test_api_phase04_contract.py::test_every_versioned_write_requires_if_match`; `test_phase04_engine_services.py::test_concurrent_dependency_edits_one_wins_the_other_gets_a_version_conflict` | DONE |
| 13 offline terminal | — | CARRIED (later phase) |
| 14 kill import / print / projection, no half commit | `test_phase04_integration.py::test_apply_failure_rolls_back_is_recorded_and_the_same_batch_applies_later`, `::test_bom_dry_run_failures_retries_and_compensation`; `test_phase04_step8_stale_sweep.py::test_slow_run_swept_meanwhile_discards_its_result_without_error` | PARTIAL: no print job (no PDF) |
| 15 print parity with Excel | — | OPEN / **EMPLOYER**: PDF not built (REV-0443); UAT comparison (C-134) |
| 16 consumption with per-material waste and approved units | `test_phase04_engine_pure.py::test_bom02_hand_computed_multilevel_example`; `test_phase04_engine_services.py::test_bom_waste_rule_source_needs_an_approved_rule_dec031` | PARTIAL: waste-rule approval closed (DEC-031 (a)); line waste with reason works |

### 5.4 13_20 QA 15–16
| Item | Tests | Status |
|---|---|---|
| 15: synonyms / Finglish, canonical + raw | `test_phase04_engine_pure.py::test_fold_normalises_persian_arabic_spacing_digits_and_case`; `test_api_phase04_flows.py::test_material_master_match_aliases_and_conversions` | DONE |
| 15: code ≠ title conflict | `test_phase04_integration.py::test_a_newer_file_never_merges_or_overwrites_and_disputes_a_renamed_code`; `test_phase04_engine_services.py::test_alias_resolution_conflict_is_never_auto_resolved` | DONE |
| 15: waste / unit independent per line; multilevel | `test_phase04_schema.py::test_bom_line_quantities_waste_source_and_resolution_checks`; `test_phase04_engine_pure.py::test_bom02_hand_computed_multilevel_example` | DONE |
| 16: DAG, parallel operations | see G-c; `test_phase04_engine_pure.py::test_parallel_operations_share_a_level` | DONE |
| 16: wait without person minutes; several resources at once | `test_phase04_engine_services.py::test_opc_graph_cycle_parallel_wait_and_resources`; `test_phase04_schema.py::test_opc_children_frozen_after_submit_and_resource_requirements` | DONE |
| 16: line by Planning | — | CARRIED (PHASE_05; page shows «نامشخص (فاز ۵)») |

### 5.5 Security tests 1–4, 6 (time_capacity 06)
| # | Test | Tests | Status |
|---|---|---|---|
| 1 | operator A cannot see / change operator B's time | `test_phase04_step7_privacy.py::test_observer_b_never_writes_into_the_study_of_observer_a`; `test_phase04_schema.py::test_observation_recorded_only_while_collecting_by_owner_or_listed_observer` | DONE (no operator identity stored, DEC-080 (b)) |
| 2 | planner cannot call `TimeStandard.publish` | `test_phase04_step7_privacy.py::test_every_other_role_gets_exactly_the_phase04_operations_the_matrix_grants`, `::test_mfa_operations_need_a_fresh_step_up_over_http`; `test_api_phase04_contract.py::test_role_by_operation_grid_of_matrix_v4` | DONE |
| 3 | technical admin gets no salary / confidential data | `test_phase04_step7_privacy.py::test_no_cost_price_salary_or_wage_column_in_phase04_tables`, `::test_no_cost_or_salary_property_and_no_export_in_phase04_responses`; `test_phase04_schema.py::test_inv_04_16_no_cost_price_or_salary_column_and_dec080_no_operator_identity` | DONE |
| 4 | final time log not deletable without audit | `test_phase04_step7_privacy.py::test_contract_has_no_delete_for_observations_or_corrections`, `::test_raw_observations_corrections_and_audit_are_append_only_at_the_db` | DONE |
| 6 | CSV formula injection neutralised in export | `test_api_phase04_contract.py::test_durations_stay_separate_no_money_field_and_no_export` | N/A: PHASE_04 has no export (re-check when one is added) |

## 6. UI pages
| Page | Implementation (route) | Screenshots (S5) | Fidelity F8 (1440 / 1180 / 768 / 390) | Status |
|---|---|---|---|---|
| 5 Production sheet PRD.Form | `ProductionSheetPage.tsx` (`#/engineering/production-sheets`) | `phase04-page05-prd-form-*` | 93.7 / 91.5 / 92.4 / 91.1 | PARTIAL: below 95 % (UIP-008, **EMPLOYER** card); PDF disabled with reason (REV-0443) |
| 6 listGH cut list | same page, tab «لیست قطعات برش (listGH)» | `phase04-page06-listgh-*` | 94.1 / 91.1 / 92.5 / 81.0 | PARTIAL: UIP-009 |
| 15 BOM editor | `BomPage.tsx` (`#/engineering/bom`) | `phase04-page15-bom-viewer-*`, `phase04-page15-bom-draft-*`, `phase04-page15-bom-copy-compare-*` | 96.8 / 94.8 / 95.8 / 95.8 | PARTIAL: 1180 only (shell top bar) |
| 16 OPC + time study | `OpcPage.tsx` (`#/engineering/opc`), `TimeStudyPage.tsx` (`#/engineering/time-studies`) | `phase04-page16-opc-draft-*`, `phase04-page16-time-study-*` | 93.6 / 93.6 / 94.6 / 93.7 (OPC) | PARTIAL: UIP-010 |
| Materials (no catalogue page number) | `MaterialsPage.tsx` (`#/engineering/materials`) | `phase04-materials-aliases-*` | not measured (no mockup) | DONE |
| 17 Technical package release | `ToolsPage.tsx` `PackagesPage` (`#/engineering/packages`) | `phase04-page17-package-released-*` | 97.2 / 96.7 / 95.7 / 96.3 | DONE (DEC-075; pins shown) |
| Denied roles | nav + server 403 | `phase04-forbidden-employee-bom-*` | — | DONE |

Screenshots S5 were taken on a worktree whose backend tree was `af48e0c` (REV-0451); CF must produce E2E + screenshots from a clean checkout of the Gate commit. Earlier-phase pages in F8: 08 @390 87.7 % (accepted exception was 90.0 %; measured cause: the extra die of the PHASE_04 seed, `step-8/logs/fidelity_compare_519913d/`), 10 / 12 @390 94.8 % (REV-0382), 33 @390 98.2 % (as at the PHASE_03 Gate).

## 7. Decisions relevant to PHASE_04
- APPROVED (employer 2026-12-17 10:56 UTC, after PROVISIONAL 07:28 UTC): DEC-010 (a), DEC-011 (a), DEC-031 (a), DEC-074 (a), DEC-075 (a), DEC-076 (a), DEC-077 (a), DEC-078 (a), DEC-079 (a), DEC-080 (b) — packet `control/decisions/DEC-010_PACKET.md`.
- APPROVED: DEC-083 (2026-12-17 19:41 UTC: targeted tests per step, one full CI before the Gate).
- PROVISIONAL (DEC-068 default): DEC-081 (asked 13:31 UTC, applied 15:32 UTC: exclusions refused after CLOSED); DEC-082 (asked 16:05 UTC, code `3c9cc9a` committed 16:47 UTC, PROVISIONAL recorded 18:19 UTC in `6a29e9d` — **the code anticipated the default by ~1 h 18 min, REV-0437**; released package pinned, newer revision needs a new release).
- Pending employer card: DEC-061 fidelity exceptions for pages 5 / 6 / 16 (and 15 @1180, 08 @390).
- OPEN (refused explicitly in code): DEC-016 (retirement of Rahkaran items missing from a newer file: counted only).

## 8. Review issues raised in PHASE_04
- **P1, closed:** REV-0431 (04.3, release pins, `3c9cc9a`).
- **P2, closed:** REV-0432, REV-0433 (04.3); REV-0461 (`85e5b6f`); REV-0471 (`7df109b`, review pending); REV-0452 (fidelity measured in 04.8; exceptions pending EMPLOYER).
- **P2, open:** REV-0436 (DEC-082 sheet behaviour after a newer approved revision: **EMPLOYER**); REV-0443 (sheet PDF of DEC-079 (a): implement or record a deferral — **EMPLOYER**); REV-0451 (E2E + screenshots from a clean checkout of the Gate commit → CF).
- **P3, closed:** REV-0401, REV-0402, REV-0421, REV-0422, REV-0434, REV-0435, REV-0441, REV-0444 (the uncommitted migration edits became `cd53bc0`), REV-0453, REV-0454, REV-0462, REV-0464 (step-6 `REPORT.json` exists).
- **P3, open:** REV-0403 (stale `0.10.0-draft` in a vitest mock), REV-0404 (process), REV-0423 / REV-0438 (one full CI on one commit → CF), REV-0437 (disclosed in §7 and the Gate packet), REV-0442 (named in §2), REV-0455 (main JS bundle 935.29 kB, `step-8/logs/fix-build.log`), REV-0463 (description fixed in 04.7; no HTTP operation for the column-map decision), REV-0472 (`REPORT.json` of 04.3 / 04.5 / 04.7), REV-0473 (CI on a dirty worktree → CF; `tools/redact_paths.py` replaces the account name "root" inside evidence keys).

## 9. Mandatory outputs
| Output | Where |
|---|---|
| CHANGELOG | `CHANGELOG.md` PHASE_04 section (04.5, 04.6 and 04.8 entries added in 04.8) |
| Migration IDs | 0039–0045 (`docs/db/ERD.md` §9.1; row 0045 added in 04.8); restructured 0004 / 0007 / 0019 / 0030 with identical schema (SP) |
| Updated ERD / OpenAPI | `docs/db/ERD.md` §9; `docs/api/openapi-draft.yaml` 0.12.0-draft; `docs/api/API_RUNTIME.md` §18–19 |
| Diff | `git diff d9dff7a 7df109b -- backend frontend` (159 files, +54588 / −13579; the deletions are mostly the folded migrations of the speed pass) |
| tests.xml / logs | C3 `pytest-*.xml`; C2 `rerun_538826f/pytest-*.xml`; per-step logs; CF `reports/phase-04/step-8/logs/ci_7df109b/pytest-*.xml` |
| Security artifacts | C7 `secret_scan.json`, `pip_audit_runtime.json`; C3 SBOMs; `docs/security/PHASE_04_SECURITY_CHECKLIST.md` |
| UI screenshots | S5; F8 shots (`reports/phase-04/step-8/fidelity/shots/`, 36 JPG: 18 pages × 1440 / 390) |
| Recorded conflicts | `docs/discovery/PHASE_04_DISCOVERY.md` C-104 … C-145; Rahkaran conflict kinds in `docs/integration/README.md` §12 |
| Evidence links | this file |
| Signed checklist | **EMPLOYER** (blank sign-off rows) |
| New decisions | `control/decisions/DECISION_LOG.md` 2026-12-17 |
| Rollback | `docs/ops/ROLLBACK.md` §3d, `PHASE_REPORT.md` §8, each step's REPORT |

## Path check
Every backticked repository path and every `file::test` in this file was resolved by a script on 2026-12-18 (paths with
`step-n/`, `logs/`, short module names like `bom.py` or a trailing `*` are relative and were resolved against
`reports/phase-04/`, `backend/platform_core/` or a glob); E2E titles were matched as substrings of `frontend/e2e/phase04.spec.ts`.
