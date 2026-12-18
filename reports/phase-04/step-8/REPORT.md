# REPORT — PHASE_04 / 04.8 Report & Review

```
PROJECT: Aleekhan
PHASE: PHASE_04
STEP: 04.8
COMMIT SHA: 7df109b (pre-gate fixes 85e5b6f, 715eb72, 7df109b); rework REV-0481..0486: harness + redactor commit by the orchestrator (frontend tree bebaad01 measured); report/docs commit by the orchestrator
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE after rework 1 (REV-0481..0486). Full CI on one commit: PASS 13/13 on 7df109b (closed). Gate preconditions still open: Gate (b) on Aio-Prog, the DEC-061 fidelity exception card, employer decisions of GATE_PACKET_FA.md §4
TIME OF REPORT (UTC): 2026-12-18
IMPLEMENTER: Claude Code (aleekhan-implementer; code commits 85e5b6f / 715eb72 / 7df109b, then the phase reports, ERD row, CHANGELOG and ops notes without code); verification by the orchestrator; machine cloud-vm (ALEEKHAN_PRIVATE_DIR not set)
SOURCE BASELINE: handoff v1.0; 04.7 PASS (8e0afd0, review 7766847); DECISION_LOG 2026-12-17 19:41 UTC
```

## 1. Purpose & acceptance
Step text: report template, git commit hash, migrations, test results, UI snapshots, Trace Map and issues; **STOP** and wait for PASS/REWORK/BLOCKED.

**Deliverables:**
- `reports/phase-04/PHASE_REPORT.md` and `.json`
- `reports/phase-04/TRACE_MAP.md`
- `reports/phase-04/GATE_PACKET_FA.md`
- `reports/phase-04/UAT_HOWTO_FA.md`
- this report and `REPORT.json`

## 2. Actual changes
**Pre-gate review fixes (from the 04.5 / 04.6 / 04.7 reviews):**
- **REV-0452 [P2] (`85e5b6f`, `7df109b`):** DEC-061 fidelity specs for pages 5 / 6 (extracted from `05_06_prd_listgh/production_sheet.html`) and 15 / 16 (hand specs from the 13_20 contact sheet), fit CSS (`frontend/src/styles/phase04.css`, `phase04-fit.css`), production sheet layout; final 18-page run `step-8/fidelity/BASELINE.md`. Pages 5 / 6 / 16 and 15 @1180 stay below 95 % — PROPOSED exceptions (`step-8/fidelity/METHOD_AND_EXCEPTIONS.md`, UIP-008..010).
- **REV-0461 [P2] (`85e5b6f`):** the 0045 reverse is refused while any `bom_import_dry_run` job run exists (before: deleted silently); only the reverse function changed; `test_phase04_migrations.py::test_0045_reverse_is_refused_while_a_dry_run_job_run_exists`.
- **REV-0462 [P3] (`85e5b6f`):** `test_phase04_integration.py::test_column_map_decision_is_refused_without_a_fresh_mfa`.
- **REV-0453 / REV-0454 [P3] (`85e5b6f`, `7df109b`):** OPC row actions at 768; no If-Match fallback to 0 (pages 15 / 16 / time study / 17; vitest).
- **REV-0471 [P2] (`7df109b`):** race-safe stale dry-run sweep: `jobs.service.finish_stale` (re-check RUNNING + age under the row lock, `SKIP LOCKED`) and `finish_if_open`; the import's VALIDATED edge and the job run SUCCEEDED commit in one unit of work; a slow run swept meanwhile returns STAGED / `RUN_STALE` without an error; `test_phase04_step8_stale_sweep.py` (5 tests).
- **E2E infrastructure (`7df109b`):** `runserver_e2e` closes the DB connection after every request (the long fidelity run exhausted `max_connections`), `test_runserver_e2e.py`; page 17 mockup structure restored (`ToolsPage.tsx`).
- **`715eb72`:** two logs redacted.

**Report and docs (this step, no code):**
- Phase report, Trace Map, Gate packet and UAT how-to (deliverables above).
- `docs/db/ERD.md` §9.1: row for 0045 (title range 0039–0045).
- `CHANGELOG.md`: 04.5 and 04.6 entries (missing before; built from their reports) and a 04.8 entry with the step commits.
- `docs/ops/JOB_MONITORING.md` (REV-0471 behaviour: "Slow run swept as stale"), `docs/ops/BACKUP_RESTORE.md` §9 (same + REV-0461), `docs/ops/ROLLBACK.md` §3d (0045 row: refused while a dry-run job run exists).
- `reports/phase-04/step-8/fidelity/METHOD_AND_EXCEPTIONS.md` updated to the final 18-page numbers.
- `control/UI_POLISH_BACKLOG.md`: UIP-008 (page 05), UIP-009 (page 06), UIP-010 (page 16) — "PROPOSED exception, pending employer card".

No new migration in 04.8 (0045's reverse function changed in `85e5b6f`).

## 3. Data integrity
REV-0471 keeps the invariant "a VALIDATED legacy BOM import always has a SUCCEEDED dry-run job run" under concurrent sweeps and late finishes (tests above; drill check `ops/backup/drill_verify_phase04.py`). REV-0461 removes the last silent delete from the PHASE_04 reverses. No real data used.

## 4. Security evidence
- No change to permissions or the matrix in 04.8.
- Logs redacted (`715eb72`); the 04.8 logs show `PGPASSWORD set: no (value never printed)`.
- `handoff/` and `control/PROJECT_STATUS.json` untouched by the report work.

## 5. Test evidence
| Check | Result | Log |
|---|---|---|
| targeted pytest (15 files, after `7df109b`) | `156 passed` | `logs/fix-pytest-related.log` |
| pytest PHASE_04 sets a / b (before `7df109b`) | `212 passed` / `43 passed` (file lists not recorded) | `logs/pytest-phase04-a.log`, `logs/pytest-phase04-b.log` |
| E2E phase03 + phase04 specs | `15 passed` (backend-down pass: "No tests found", expected for these specs) | `logs/fix-e2e-phase03-phase04.log` |
| E2E phase04 spec (85e5b6f) | `7 passed` | `logs/e2e-phase04.log` |
| fidelity, 18 pages (superseded, REV-0481: measured on 715eb72 + uncommitted work, with the transition race) | `rc=0` | `logs/fix-fidelity-all18.log` |
| **fidelity, 18 pages, run1 / run2 (rework)** on 7df109b + harness fix (frontend tree `bebaad01`, node v24.22.3, Chromium 158.0.8127.88, real node_modules, own DB per run) | both `2 passed`, rc=0; max delta 0.22 points; below 95 %: 05, 06, 16 (all widths), 15 @1180, 08 / 10 / 12 @390 | `fidelity/run1/fidelity-run1.log`, `fidelity/run2/fidelity-run2.log`; `fidelity/BASELINE.md` = run1 |
| drift investigation (REV-0481) | transition race (29 @390 93.5 vs 97.6, identical screenshots); font blocked with symlinked node_modules (05 / 06 @768 83.3 / 80.3); fixed harness stable; font guard fails the run | `logs/fidelity_investigation/INDEX.txt` |
| PHASE_03 comparison (REV-0482), pages 08 / 33 on 519913d | unchanged harness 08 @390 90.0 then 87.7; + reduced motion 90.0 twice; + one extra seeded die 87.7; 33 @390 98.2 in all | `logs/fidelity_compare_519913d/INDEX.txt` |
| fidelity vitest / lint / typecheck (harness change) | `23 passed` / exit 0 / exit 0 | `logs/rework1-vitest-fidelity.log`, `logs/rework1-lint-typecheck.log` |
| redactor unit tests (REV-0485 / REV-0473) | `tools/tests` 46 passed (incl. 10 redactor tests); ruff `All checks passed!` | `logs/rework1-tools-pytest.log`, `logs/rework1-ruff.log` |
| junit XML of `ci_7df109b` and `step-3/logs/ci_3c9cc9a` | all 6 parse with `xml.etree` | `logs/rework1-junit-parse.log` |
| DB connections during that run | max 1 | `logs/fix-e2e-db-connections.log` |
| vitest / lint / typecheck / build | `141 passed` / exit 0 / exit 0 / exit 0 (main chunk 935.29 kB) | `logs/fix-vitest.log`, `fix-lint.log`, `fix-typecheck.log`, `fix-build.log` |
| ruff / mypy / makemigrations | exit 0 / `no issues found in 387 source files` / `No changes detected` | `logs/fix-ruff.log`, `fix-mypy.log`, `fix-makemigrations.log` |
| **Full CI on one commit (DEC-083)** | **PASS (13/13)** | `logs/ci_7df109b/` |

The implementer of the report work ran no DB test and no Playwright run (a full CI run on `7df109b` was in progress in another worktree). It checked: every backticked path and `file::test` of `TRACE_MAP.md` by a script (0 missing); `PHASE_REPORT.json` and this `REPORT.json` against `handoff/04_AGENT_WORKFLOW/REPORT_SCHEMA.json` (valid).

## 6. Demo
UAT how-to `reports/phase-04/UAT_HOWTO_FA.md`, added with `status.py test-add` after the 04.8 PASS. The orchestrator prepares the synthetic UAT environment on Aio-Prog when the employer is ready.

## 7. Issues / decisions
Employer items at the Gate (`GATE_PACKET_FA.md`):
- Gate acceptance (never defaulted);
- DEC-081 / DEC-082 PROVISIONAL — confirm or change; REV-0436 (sheets from superseded pins until re-release); REV-0437 timing disclosed;
- DEC-061 fidelity exceptions for pages 5 / 6 / 16 / 15 @1180 (UIP-008..011), 08 @390 87.7 % (UIP-005 update), 10 / 12 @390 94.8 % (UIP-012 / 013, REV-0382);
- security checklist signatures (employer, auditor, IT);
- Gate (b) on Aio-Prog (engineering-signed extract);
- REV-0443 sheet PDF: implement or record a deferral.

Found while writing the reports (not fixed here):
- `REPORT.json` is missing for 04.3, 04.5 and 04.7 (REV-0472; REV-0441 / REV-0464 are closed).
- Fixed in the rework: `BASELINE.md` heading (now "UI fidelity baseline (DEC-061) — PHASE_02/03/04 pages", with the measured tree and runtime, REV-0486); page 08 @390 87.7 % is caused by the one extra approved die of the PHASE_04 seed (measured on 519913d), page 33 @390 is 98.2 % (the earlier 95.7 % was the transition race) (REV-0482).
- PHASE_03's UAT (proposed T-005) was never added with `status.py test-add` (only T-001..T-004 exist); the PHASE_04 how-to therefore names no test id.
- `docs/integration/README.md` §12 says "A re-run returns the same map"; since REV-0471 a run swept as stale returns STAGED / `RUN_STALE` (documented in JOB_MONITORING; README not changed).

## 8. Rollback
`git revert 7df109b 715eb72 85e5b6f` (stale sweep, e2e server, page 17, fidelity, 0045 reverse guard, tests), revert the rework commit (fidelity harness, redactor) and the report/docs commit. No new migration.

## 9. Review request
PASS requested, against R01–R14.

## 10. Next step
**STOP:** reviewer re-review of the rework, then the employer's Gate decision for PHASE_04 with the preconditions of `GATE_PACKET_FA.md`.
