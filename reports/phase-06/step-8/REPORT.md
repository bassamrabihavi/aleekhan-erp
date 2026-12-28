# REPORT — PHASE_06 / 06.8 Report & Review

```
PROJECT: Aleekhan
PHASE: PHASE_06
STEP: 06.8
COMMIT SHA: 887d637 (06.8 rework 1, the last code commit; full CI and final fidelity ran on it). Later commits change only `control/` (DEC-155, DEC-156 PROVISIONAL defaults from PHASE_08/09) and these reports
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE. Full CI 13/13 PASS on 887d637 (section 5). All ten PHASE_06 P0 decisions APPROVED. Only Gate precondition left: the employer's own Gate acceptance (GATE_PACKET_FA.md §4)
TIME OF REPORT (UTC): 2026-12-24
IMPLEMENTER: Claude Code (aleekhan-implementer; documents only in this update); verification by the orchestrator; machine cloud-vm (ALEEKHAN_PRIVATE_DIR not set)
SOURCE BASELINE: handoff v1.0; 06.7 PASS (8e328ce); 06.8 wiring in step-8/WIRING.md; DECISION_LOG up to 2026-12-24 (final approval 08:23 UTC, DEC-152 11:35 UTC)
```

## 1. Purpose & acceptance
Step text (PHASE_06.md 06.8): report template, git commit hash, migrations, test results, UI snapshots, Trace Map and
issues; **STOP** and wait for PASS / REWORK / BLOCKED.

**Deliverables:**
- `reports/phase-06/PHASE_REPORT.md` and `.json`
- `reports/phase-06/TRACE_MAP.md`
- `reports/phase-06/GATE_PACKET_FA.md` (Persian, for the employer)
- this report and `REPORT.json`
- `reports/phase-06/step-8/WIRING.md`: the wiring of the employer's approved decisions after 06.7 (code commits
  `90c3aa3` … `000b4cc`, then rework 1 `887d637`, see §2)

## 2. Actual changes
**Code after the 06.7 PASS (wiring, described in `WIRING.md`, verified by the orchestrator per part):**
- Gates opened for every approved P0 (DEC-015, 016, 095, 097, then 017, 096, 098, 101, 106): no implemented PHASE_06
  operation answers 409 `RULE_NOT_APPROVED` any more.
- Contract 0.18.0 → 0.19.0 → **0.20.0-draft**: 87 PHASE_06 operations on 74 paths, 69 implemented, 18 PLANNED, 0
  with `x-aleekhan-blocked-by` (`logs/docs_final_openapi_count.log`).
- Matrix v6.1 (`0060_dec015_matrix_v61`: issue, opening) and v6.2 (`0061_dec017_matrix_v62`: `warehouse.receipt.post`
  for warehouse officer / manager; new `warehouse.gap.cancel` for the warehouse manager only). Still WITHHELD:
  `supply.requirement.run`, `qa.material_hold.release`.
- `allocateGapReceipt` + `listGapReceiptCandidates` (DEC-098 (a)): a GAP falls only by receipts and closes
  automatically at zero; page-19 dialog «تخصیص رسید».
- DEC-017 (b): `manage.py propose_exact_unit_factors` proposes ft → m and ft² → m²; a second person approves.
- REV-0956 shared hardening (`7a48187`).
- UI: real calls for receipt, return, opening, reserve, issue, GAP allocation / cancel, grade, raw cells, snapshot
  accounting and reconciliation.
- `38b24a9`: test-seed helper reads before it relabels (found by PHASE_11; roles_check 292 / 0).
- `000b4cc`: page 24 / 18 / 16 styling for the fidelity margin (frontend only).
- `38cac85` also carried a PHASE_05 change from the PHASE_07 thread (REV-1101): the page-3 phone fix of commit
  `6c0582fa` (PHASE_07 07.5 rework 1), three files - `frontend/src/pages/PlanningTowerPage.tsx` (LineLoad: the four
  fullest lines, the unknown ones before them, a count of hidden lines and «all» on request),
  `frontend/src/styles/phase05.css` and `frontend/src/phase05.test.tsx` (vitest «page 3 with many lines (REV-1058)»).
  The three files at `38cac85` are identical to `6c0582fa`. It was reviewed in the PHASE_07 thread (REV-1058), not in
  PHASE_06. Final fidelity of page 03 on `887d637` (`fidelity_final_887/BASELINE.md`): 97.08 / 97.07 / 96.68 / 96.21
  (1440 / 1180 / 768 / 390), all ≥ 95. History, superseded by that run: 97.1 / 97.1 / 96.7 / 96.3
  (`logs/fidfix_fidelity_all30_BASELINE.md`) and the rework-1 re-measure 97.1 / 97.1 / 96.7 / 96.2
  (`logs/rw1_fidelity_p31_p03_BASELINE.md`).

**06.8 rework 1 (REV-1100 … REV-1102; `WIRING.md` «Rework 1»):**
- Contract **0.21.0-draft**: the six `x-aleekhan-provisional-by` markers left after the employer's approval of
  2026-12-24 08:23 UTC (`approveCalendarRevision` DEC-034, `approveProgramVersion` DEC-090, `registerMachine` /
  `approveMachineSlots` DEC-087, `approveResourceTransfer` DEC-091, `approveFastTrackRequest` DEC-014) are now
  `x-aleekhan-decided-by`. Operation texts that still called an APPROVED decision PROVISIONAL now say APPROVED. Open
  parts are listed in `implemented_phase05.open_parts`. `CONTRACT_VERSION` and the version pins are 0.21.0-draft.
  No path, schema, permission or error code changed. Behaviour is unchanged: `approveFastTrackRequest` still answers
  409 `RULE_NOT_APPROVED`.
- New regression tests: `test_api_contract.py::test_no_provisional_marker_names_an_approved_decision` (whole
  document) and `::test_no_operation_or_schema_text_calls_an_approved_decision_provisional`; vitest
  `frontend/src/decisions.approved.test.ts`.
- UI labels: page «تقویم‌ها» no longer says «DEC-034 موقت». It says approved, and that overtime is not counted until
  its rule is given. Page 31 and `CLOSED5` name the open part of DEC-014 (FastTrack limit and freeze period) as the
  reason the approval is closed.
- Backend docstrings / comments of PHASE_05 modules: APPROVED instead of PROVISIONAL (no runtime change).

**This document update (no code):** the four phase documents and this report now carry the full CI result, the final
fidelity, the approved decisions, the wiring, the known limits and DEC-152. Out-of-repo check scripts (not committed)
wrote `logs/docs_final_*.log`.

`control/`, `handoff/` and application code untouched by this update.

## 3. Data integrity
No code in this update. Phase-level evidence: `PHASE_REPORT.md` §3, `TRACE_MAP.md` §3–§4.

## 4. Security evidence
- Full CI security stage on `887d637`: secret scan findings=0; licences packages=32 pass=30 reviewed=2 fail=0;
  pip-audit runtime lock no known vulnerabilities; npm audit 0 (`logs/ci_final/11_security.log`). Ops stage: roles
  passed=292 failed=0, backup / restore drill PASS, rollback rehearsal PASS with failures 0 (`logs/ci_final/12_ops.log`).
  The earlier separate roles check of the read-first fix (292 / 0, `logs/rolescheck_fix.log`) is history. The psycopg
  LGPL-3.0 exception still needs the auditor's sign-off.
- No private source read; no password, customer, price or salary data in the documents.
- `handoff/` and `control/` untouched.

## 5. Test evidence
| Check | Result | Log |
|---|---|---|
| Full CI (`tools/ci_local.sh`, all 13 stages) on ONE commit `887d637`, clean worktree (batch 1 lint, type, tools, unit; batch 2 migration … artifacts) | 13/13 PASS, exit 0 | `logs/ci_final/summary.tsv` + one log per stage |
| CI unit | 3486 passed, 8 skipped (7 private golden files not on cloud-vm, 1 clamd), 26 deselected | `logs/ci_final/04_unit.log` |
| CI migration | ROUNDTRIP OK, schema diff empty, No changes detected | `logs/ci_final/05_migration.log` |
| CI contract | OpenAPI 0.21.0-draft valid; 20 passed | `logs/ci_final/06_contract.log` |
| CI authz | 4631 passed | `logs/ci_final/07_authz.log` |
| CI frontend | vitest 19 files, 229 passed; build OK | `logs/ci_final/08_frontend.log` |
| CI e2e | 68 passed + backend-down 1 passed | `logs/ci_final/09_e2e.log` |
| CI perf | 3 passed | `logs/ci_final/10_perf.log` |
| CI security / ops / artifacts | see §4; artifacts: commit 887d637, modified tracked files 0, SBOM python + frontend | `logs/ci_final/11_security.log`, `12_ops.log`, `13_artifacts.log` |
| Final enforced fidelity on `887d637`, clean tree, 30 pages × 4 widths | all ≥ 95; lowest page 16 @768 = 95.20; PHASE_06 mins 18 95.27, 19 95.34, 20 95.35, 24 95.84, 43 95.39, 44 96.74, 49 95.33; page 03 min 96.21 | `fidelity_final_887/BASELINE.md`, `fidelity_final_887/baseline.json`, `fidelity_final_887/run_tail.log` |
| History (superseded by the 887d637 run): enforced fidelity, 30 pages, on `07013c9` | FAIL: one cell, page 24 @390 = 94.999 | `fidelity_final/BASELINE.md`, `fidelity_final/run_tail.log` |
| History (superseded by the 887d637 CI): `000b4cc` (frontend only): lint / typecheck | exit 0 / exit 0 | `logs/fidfix_lint.log`, `logs/fidfix_typecheck.log` |
| `000b4cc`: vitest | 18 files, 225 passed | `logs/fidfix_vitest.log` |
| `000b4cc`: E2E phase06 + phase04 | 19 passed + backend-down 1 passed | `logs/fidfix_e2e_phase06_phase04.log` |
| History (superseded by the 887d637 run): `000b4cc` enforced fidelity, 30 pages × 4 widths | exit 0; every page ≥ 95; min 95.17 (page 05 @390); PHASE_06 mins 18 95.30, 19 95.36, 20 95.35, 24 95.84, 43 95.36, 44 96.76, 49 95.34 | `logs/fidfix_fidelity_all30.log`, `logs/fidfix_fidelity_all30_BASELINE.md`, `logs/fidfix_fidelity_all30_baseline.json` |
| Wiring checks (related tests per part, DEC-083) | see `WIRING.md` §5, §7, «Hardening», «Final wiring», «Gap fixes», «GAP allocation», «Fidelity fix» | `logs/wiring_*`, `uiwiring_*`, `hardening_*`, `final_wiring_*`, `gapfix_*`, `gapalloc_*`, `fidfix_*` |
| OpenAPI PHASE_06 count (read only) on `000b4cc` | 0.20.0-draft; 87 operations on 74 paths; 69 implemented; 18 PLANNED; 0 blocked | `logs/docs_final_openapi_count.log` |
| Rework 1: pytest, all contract test files (8 files) | 1207 passed | `logs/rw1_pytest_contract.log` |
| Rework 1: pytest, engine rules / state, PHASE_06 + PHASE_05 engine pure, event catalogue, PHASE_05 schema / privacy / flows | 219 passed | `logs/rw1_pytest_engine_phase05.log` |
| Rework 1: pytest, the other test files whose comments changed (PHASE_01 … 04 schema / authz / privacy) | 208 passed | `logs/rw1_pytest_edited_tests.log` |
| Rework 1: the new contract tests and the PHASE_05 contract test on a copy with one marker put back | 2 failed (as intended); contract restored | `logs/rw1_regression_mutation.log` |
| Rework 1: ruff check / ruff format --check / mypy platform_core / makemigrations --check | exit 0 / 513 formatted / no issues in 505 files / No changes detected | `logs/rw1_ruff_check.log`, `rw1_ruff_format.log`, `rw1_mypy.log`, `rw1_makemigrations_check.log` |
| Rework 1: frontend lint / typecheck / vitest | exit 0 / exit 0 / 19 files, 229 passed | `logs/rw1_fe_lint.log`, `rw1_fe_typecheck.log`, `rw1_fe_vitest.log` |
| Rework 1: vitest guard on a copy with the old «DEC-034 موقت» label | 1 failed (as intended); label restored | `logs/rw1_vitest_mutation.log` |
| Rework 1: E2E `E2E_SPECS=e2e/phase05.spec.ts`, DB `e2e_068v_p05` | 9 passed + backend-down 1 passed | `logs/rw1_e2e_phase05.log` |
| Rework 1: fidelity `FIDELITY_ENFORCE=1 FIDELITY_PAGES=31,03`, DB `e2e_068v_fid` | 2 passed, exit 0; 31: 97.1 / 97.7 / 98.3 / 98.7; 03: 97.1 / 97.1 / 96.7 / 96.2 | `logs/rw1_fidelity_p31_p03.log`, `logs/rw1_fidelity_p31_p03_BASELINE.md` |
| `PHASE_REPORT.json` and this `REPORT.json` against `REPORT_SCHEMA.json` (rework-1 docs update) | see log | `logs/rw1_docs_report_schema_check.log` (earlier: `logs/docs_final_report_schema_check.log`) |
| `TRACE_MAP.md` paths, `file::test` names, E2E and vitest titles (rework-1 docs update) | see log | `logs/rw1_docs_trace_map_path_check.log` (earlier: `logs/docs_final_trace_map_path_check.log`) |
| JSON syntax (`python3 -m json.tool`) and placeholder grep (rework-1 docs update) | see log | `logs/rw1_docs_json_tool.log`, `logs/rw1_docs_placeholder_grep.log` |

The final fidelity run and the full CI both ran on `887d637` with a clean tree. The older fidelity run of `000b4cc`
(history) was measured on `07013c9` plus the three frontend files that became `000b4cc` (its BASELINE header lists them). The implementer of the first document update ran no pytest, no Playwright and no DB job;
the rework-1 rows above were run by the rework-1 implementer (cloud-vm, logs `logs/rw1_*`).

## 6. Demo
DEC-152 (employer, 2026-12-24 11:35 UTC): the employer's hands-on tests move to the pilot; Claude runs the UAT steps.
Hands-on testing of the PHASE_06 pages is done by Claude through `frontend/e2e/phase06.spec.ts` (12 tests, real backend,
synthetic data; `logs/fidfix_e2e_phase06_phase04.log`). This is not employer UAT and is never recorded as an employer
PASS. The Gate still needs the employer's own acceptance. Screenshots: `reports/phase-06/step-5/screenshots/`.

## 7. Issues / decisions
- **Decisions:** all PHASE_06 P0 APPROVED: DEC-094 (a), DEC-095 (c) (2026-12-22); DEC-015 (a), DEC-016 (c), DEC-097
  (a) (2026-12-23); DEC-096 (a), DEC-098 (a), DEC-017 (b), DEC-101 (a), DEC-106 (a) (2026-12-24).
- **Provisional items:** all employer-facing provisional items were approved by the employer on 2026-12-24 08:23 UTC
  (DEC-014, 034, 081, 082, 087, 088, 090, 091, 092, 093, 121, 123, 135, 149). Rework 1 brought the contract, code and
  UI labels in line (REV-1100). Parts never defaulted stay open and are shown as open: the DEC-014 FastTrack limit and
  freeze period (approval closed), the DEC-088 parameter values and DEC-034 overtime (not counted until its rule is
  given). The DEC-016 snapshot age is a labelled TECHNICAL_DEFAULT. DEC-144 (a) has been PROVISIONAL since 14:44 UTC as a
  PHASE_11 default. It does not affect PHASE_06.
- **Gate:** the only precondition left is the employer's own Gate acceptance. With it the employer confirms the items
  that have no DEC record of their own (06.2 engineering choices, DEC-095 (c) Q1–Q4, mockup sign-off of the seven
  pages, checklist signatures and the psycopg exception): `GATE_PACKET_FA.md` §4-ب.
- **Still open, touching PHASE_06:** DEC-099, 100, 102, 103, 104 (P1 OPEN), DEC-105 (P2 OPEN), DEC-033 (P1 PROPOSED).
- **Known limits:** `PHASE_REPORT.md` §7 (PLANNED operations, m → ft, first-receipt lookup, redundant `closeGapCase`,
  snapshot age, PHASE_08 QA permissions, in-place amendments, ERD row of 0061).
- **Earlier inconsistencies of the first 06.8 report:** the stale headers, the step-2 `review_request`, the DEC-015
  labels, the WITHHELD rationale, CHANGELOG 06.5 / 06.6 and ERD rows were fixed in the wiring (`WIRING.md` §1, §3, §4).
  REV-0671 is superseded by the full CI on 887d637. The decision sections of `step-3/REPORT.md` and `step-7/REPORT.md` describe
  the state at their time (DEC-015 "pending" / "PROVISIONAL"); this report supersedes them. REV-0601 remains (P3).

## 8. Rollback
Revert the 06.8 report commit (documents only). Code rollback of the wiring: `PHASE_REPORT.md` §8.

## 9. Review request
PASS requested against R01–R14.

## 10. Next step
**STOP:** the 06.8 review, then the employer's Gate decision for PHASE_06.
