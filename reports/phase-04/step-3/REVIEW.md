VERDICT: PASS
PHASE/STEP: PHASE_04 / 04.3 — Domain Engine    COMMIT: f19f40f (rework commits 3c9cc9a + f19f40f on top of 5b9e0f9; evidence commit 6a88ca9)
REVIEWER: aleekhan-reviewer (independent, fresh context), 2026-12-17, machine cloud-vm (ALEEKHAN_PRIVATE_DIR not set)
HISTORY: review 1 on 5b9e0f9 = REWORK (REV-0431 P1, REV-0432/0433 P2, REV-0434/0435 P3). Review 2 (this file) on f19f40f = PASS.
METHOD: clean worktree `git worktree add /tmp/rv043b f19f40f` (removed afterwards); own DB names `test_rv043b_p04`,
`rv043b_roundtrip` on the shared PG 127.0.0.1:5432; no ports 8000/5173, no Playwright / ci_local e2e. Reviewer logs
outside the repo (/tmp/rv043b_logs, not committed); results quoted below.

## Re-run by the reviewer (on f19f40f)
| Check | Command | Result |
|---|---|---|
| lint | `ruff check . && ruff format --check .` | All checks passed; 566 files already formatted |
| type | `cd backend && mypy .` (repo .venv) | Success: no issues found in 373 source files |
| makemigrations | `ALEEKHAN_ENV=test manage.py makemigrations --check --dry-run` | No changes detected |
| tests (PHASE_04 + affected migration tests, polluting order) | `pytest test_phase04_engine_pure/engine_services/gate_b_golden/privacy_grid/schema/migrations + test_phase02_migration_0029 + test_phase03_migrations + test_phase03_step7_ops + test_integration_events` | 151 passed, 1 skipped (Gate b golden: private samples absent, DEC-028, labelled), rc=0. `test_0029_reverse_and_forward_with_open_requests` passes after the transactional 04.3 service tests created 0043-kind counter rows (the full-suite failure of ci_3c9cc9a) |
| migrations up/down | `ROUNDTRIP_DB=rv043b_roundtrip db_roundtrip.sh` | ROUNDTRIP OK; schema diff EMPTY (24048 lines); "after rollback to 0043: release pin columns 0, guards naming the pins 0"; rollback to 0041 / 0029 clean |
| frontend | `npm run lint && npm run typecheck`; `vitest run` x2 | clean; 121/121 passed both runs |
| secret scan | `tools/secret_scan.py` | findings=0 -> PASS |
| committed CI (3c9cc9a) | `logs/ci_3c9cc9a/*.log` (6a88ca9) | every log ends `# exit code: 0` except 04_unit (1 failed / 2662 passed / 8 skipped = the 0029 isolation failure fixed in f19f40f); 12_ops ends with the drill cleanup + `# exit code: 0`; 13_artifacts `# exit code: 0`; commit.txt = 3c9cc9a |
| f19f40f delta | `git diff --stat 3c9cc9a f19f40f` | test files only (migration_helpers.py + 4 test files) - the CI of 3c9cc9a remains valid for all non-test code |

## CHECKS
- R01 Scope ✔ — rework limited to the release pin (0044, `engineering/release.py`, `production_sheets.py`, model), tests, docs; the pin is also exposed read-only in the PHASE_03 package serializer / `frontend/src/api/phase03.ts` / OpenAPI (3 fields, justified by the fix). 04.4 code that sits under 3c9cc9a (4d18ecd) belongs to 04.4 and is not judged here (REV-0433 closed: separate `reports/phase-04/step-4/REPORT.md`).
- R02 Source of truth ✔ — the post-release rule is DEC-082, recorded PROVISIONAL (DEC-068 default) in `control/decisions/DECISION_LOG.md:448` + ADDENDUM + status; DEC-081 PROVISIONAL unchanged; no other new rule. See REV-0436 (consequence must be stated to the employer) and REV-0437 (timing).
- R03 Database ✔ — 0044: nullable PROTECT FKs + 3 CHECKs (`engineering/models.py:1840-1852`), guard makes pins write-once and equal to the APPROVED BOM/OPC of the same style revision locked FOR SHARE (`0044_package_release_pins.py` PACKAGE_GUARD_SQL), sheet guard requires the pinned pair; backfill from the release outbox payload (tested `test_0044_backfills_…`); reverse restores the 0043/0040/0031 bodies byte-identically (roundtrip + `test_0044_reverse_to_0043_and_forward_…`).
- R04 Transactions ✔ — `release_check(lock_rows=True)` locks the checked BOM/OPC rows FOR UPDATE inside the release `unit_of_work` (`release.py:110-136,181`); proven by `test_rev0431_release_check_locks_the_checked_bom_and_opc_rows` (NOWAIT probe "locked","locked"; read-only check "free"). A concurrent supersede either waits (pin keeps b1) or makes the release refuse (row re-check no longer APPROVED) - never an unchecked pin.
- R05 Engine ✔ — reviewer's REV-0431 scenario is now `test_rev0431_release_pins_bom_opc_and_a_later_approval_does_not_reach_the_sheet` (b2/o2 approved after release -> sheet still b1/o1; new package release pins b2/o2 and supersedes the old sheet); unpinned RELEASED row -> `PACKAGE_NOT_RELEASED` (`test_rev0431_issue_refuses_…`); DB guard cases (`test_rev0431_db_guard_*`). Earlier engine evidence (BOM-02, OPC-01, TIME-01/02, refusal golden) unchanged and green.
- R06 API/permissions ✔ — no permission change; release still `engineering.package.release` (engineering_approver, maker ≠ releaser); the only API path to release is `release.release_technical_package` (`api/phase03/flow_views.py:295`); legacy `packages.release_package` still always refuses (`packages.py:331`).
- R07 UI n/a — engine step; vitest fix only (REV-0434 closed: staged waits, 121/121 twice).
- R08 Security ✔ — secret scan PASS; TEST-ONLY trigger disable in `tests/migration_helpers.py` guarded by `assert_throwaway_test_db`; no raw private data, passwords or home paths in `reports/phase-04/step-3` additions (grep clean).
- R09 Module ownership ✔ — pins are written only by the engineering release use case; sheets read them; no cross-module writes added.
- R10 Integration n/a — `engineering.package.released` payload unchanged; Rahkaran import is 04.6.
- R11 Ops ✔ — `ci_3c9cc9a/12_ops.log` complete (rollback rehearsal drill report + empty fingerprint diff, `# exit code: 0`), `13_artifacts.log` exit 0 (REV-0432 closed).
- R12 Tests/evidence ✔ — REPORT §9 corrects the earlier unevidenced "ops PASS"; full-suite failure on 3c9cc9a disclosed and its fix reproduced by the reviewer (151 passed in polluting order). Minor REV-0438.
- R13 Docs ✔ — CHANGELOG, ERD, ERROR_CODES, EVENT_CATALOGUE, OpenAPI updated in 3c9cc9a; matrix note fixed (REV-0435 closed, `PERMISSION_MATRIX_DRAFT.md:425`).
- R14 Owner acceptance n/a — left to the employer at Gate time.

## ISSUES
- REV-0436 [P2] `backend/platform_core/migrations/0044_package_release_pins.py` SHEET_GUARD_SQL + `engineering/production_sheets.py:125-143` — under DEC-082 as implemented, after b2 is approved the released package keeps issuing production sheets from the now SUPERSEDED b1/o1 (asserted by `test_rev0431_db_guard_sheet_uses_the_pinned_revisions`). The previous review offered the employer "re-release, and no sheet until then"; the recorded DEC-082 text ("a newer revision is used only after a new release") does not say whether sheets continue meanwhile. Reversible and recorded, so not blocking, but the consequence (a BOM that was superseded because it was wrong can still reach the shop floor until re-release) is a business choice. — Repro: the test above. — Fix: state this consequence explicitly in the DEC-082 entry / next Gate packet and ask the employer; if he chooses "block", refuse issue when the pinned revision is no longer APPROVED (one-line engine + guard change). — Regression: a test for whichever option the employer picks.
- REV-0437 [P3] process — DEC-082 asked 16:05 UTC, code implementing the recommended option committed 16:47 UTC (3c9cc9a), PROVISIONAL recorded 18:19 UTC. Implementing before the 2-hour window closed is reversible but anticipates the default; record the order of events honestly in the Gate packet.
- REV-0438 [P3] `reports/phase-04/step-3/logs/` — no full unit-suite run on f19f40f is committed (only the 3c9cc9a run with the 0029 failure and the targeted 50-test run). f19f40f changes tests only and the reviewer's ordered run passes, so this is low risk; include a full `ci_local` unit log on the next CI evidence (04.4/04.5 or Gate).

Previous issues: REV-0431 closed (fix + 5 regression tests, re-run green); REV-0432 closed (complete ops/artifacts logs); REV-0433 closed (04.4 report); REV-0434 closed; REV-0435 closed.

## EMPLOYER ATTENTION
- تصمیم DEC-082 (موقت): پس از انتشار بسته فنی، اگر BOM/OPC نسخه جدید بگیرد، برگه تولید همچنان با نسخه قبلیِ منتشرشده صادر می‌شود تا بسته دوباره منتشر شود. آیا صدور برگه با نسخه جایگزین‌شده مجاز است، یا باید تا انتشار دوباره متوقف شود؟ (پیشنهاد بازبین: متوقف شود.)
- DEC-081 (عدم حذف مشاهده پس از بستن مطالعه زمانی) هنوز موقت است.
- تست طلایی BOM/DXF (Gate ب) روی این ماشین اجرا نشد (منابع خصوصی نیست)؛ باید روی ماشین محل کار اجرا شود.
