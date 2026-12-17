# REPORT — PHASE_03 / 03.8 Report & Review

```
PROJECT: Aleekhan
PHASE: PHASE_03
STEP: 03.8
COMMIT SHA: 519913d (pre-gate fixes); report/docs commit by the orchestrator
BRANCH/PR: claude/project-thread-gezt1z (PR 1)
STATUS: COMPLETE (Gate preconditions open: REV-0361, REV-0363, REV-0364)
TIME OF REPORT (UTC): 2026-12-16
IMPLEMENTER: orchestrator for 519913d; aleekhan-implementer for the phase reports, ERD rows and CHANGELOG entries; machine cloud-vm
SOURCE BASELINE: handoff v1.0; 03.7 PASS (e0db294, review bec8e3b); DECISION_LOG 2026-12-16
```

## 1. Purpose & acceptance
Step text: report template, git commit hash, migrations, test results, UI snapshots, Trace Map and issues; **STOP** and wait for PASS/REWORK/BLOCKED.

**Deliverables:**
- `reports/phase-03/PHASE_REPORT.md` and `.json`
- `reports/phase-03/TRACE_MAP.md`
- `reports/phase-03/GATE_PACKET_FA.md`
- `reports/phase-03/UAT_HOWTO_FA.md` (proposed T-005)
- this report and `REPORT.json`

## 2. Actual changes
**Pre-gate review fixes, 519913d (orchestrator; from the 03.7 review):**
- **REV-0371 [P2]:** `backend/platform_core/workflow/instances.py` `_lock` now uses `select_for_update(of=("self",))`. Before, the plain `FOR UPDATE` over the `select_related("definition")` join needed UPDATE on `platform_workflow_definition`, which the app role does not have. Step completion, wait, resume, cancel, compensate and fail all failed under least privilege.
  - Regression probe in `ops/db/roles_check.sh`: "workflow step completion + cancel as the app role" (a synthetic ACTIVE definition is created by the admin; start, two step completions and a cancel run as the app role).
  - Before the fix: 129 passed, 1 failed (that probe) — `logs/rc371b_roles_check.json`. After: 130 passed, 0 failed — `logs/rc371_roles_check.json`. Both on PostgreSQL 16.15.
  - The other join-locks named by the reviewer (`integration/imports.py`, `engineering/tracker_import.py`, `documents/service.py`, `params/service.py`) were not changed; they lock tables the app role may update.
- **REV-0372 [P2]:** six evidence paths in `docs/security/PHASE_03_SECURITY_CHECKLIST.md` now point to existing files (`logs/12_ops.log` sections, `11_security.log`, `secret_scan.json`, `01_lint.log`, `pip_audit_runtime.json`). Item 5.4 now states the full-history scan (303 commits at e0db294).
- **REV-0373 [P3]:** `tools/ci_local.sh` passes every `*.log/*.json/*.err/*.txt` in stage sub-folders through `tools/redact_paths.py`; the committed rollback logs of 03.6 (B, D) and 03.7 (B, D, E, F) were re-redacted. `grep -rl /home/user reports/phase-03/` now finds only `step-7/REVIEW.md` (the reviewer's own text, which quotes the path).

**Report and docs (this step):**
- Phase report, Trace Map, Gate packet and UAT how-to (deliverables above).
- `docs/db/ERD.md` §8.1: rows for migrations 0035–0038 from their docstrings (the section listed 0030–0034 only); title range 0030–0038.
- `CHANGELOG.md`: 03.2 and 03.5 entries (missing before; built from their reports) and a 03.8 entry with the step commits.

No migration in 03.8.

## 3. Data integrity
No data path changed except the workflow lock scope; the instance row is still locked (concurrency unchanged). No real data used in this step.

## 4. Security evidence
- roles_check with the new probe: 130/130 (after), 129/130 (before) — `logs/rc371*_roles_check.json`.
- Sub-folder log redaction (REV-0373); no home path left in `reports/phase-03/` evidence files (grep above).
- `handoff/` and `control/` untouched by the report work.
- CI security stage on 5cf5daa (code = 519913d): `PASS (secret scan 308 commits: 0 findings; pip-audit runtime 0; npm audit 0)`.

## 5. Test evidence
| Check | Result | Log |
|---|---|---|
| roles_check before REV-0371 fix | 129 passed, 1 failed (workflow probe) | `logs/rc371b_roles_check.json` |
| roles_check after REV-0371 fix | 130 passed, 0 failed | `logs/rc371_roles_check.json` |
| Full local CI on 5cf5daa (code = 519913d), 13 stages | `13/13 stages PASS` | `logs/ci/summary.md` |
| unit / integration | `2340 passed, 7 skipped` | `logs/ci/04_unit.log` |
| migration round trip | `PASS` | `logs/ci/05_migration.log` |
| contract / authz | `18 passed` / `2461 passed` | `logs/ci/06_contract.log`, `07_authz.log` |
| frontend / E2E | `vitest 116/116, lint, typecheck, build PASS` / `40 passed + backend-down 1 passed` | `logs/ci/08_frontend.log`, `09_e2e.log` |
| perf / security / ops / artifacts | `PASS` / `PASS (secret scan 308 commits: 0 findings; pip-audit runtime 0; npm audit 0)` / `PASS (roles 130/130, drill PASS, rehearsal 0 failures)` / `PASS` | `logs/ci/10..13_*.log` |

The implementer of the report work ran no DB test (a full CI run was in progress on the same PostgreSQL). It only checked the two JSON reports against `handoff/04_AGENT_WORKFLOW/REPORT_SCHEMA.json`.

## 6. Demo
Proposed T-005 (`reports/phase-03/UAT_HOWTO_FA.md`), added with `status.py test-add` after the 03.8 PASS. The orchestrator prepares the synthetic UAT environment when the employer is ready.

## 7. Issues / decisions
Employer items at the Gate (`GATE_PACKET_FA.md` §4):
- REV-0361 private golden run on Aio-Prog (precondition, command in the packet);
- DEC-069..073 PROVISIONAL (a, a, b, a, a) — confirm or change;
- open question: does the DXF retry need fresh MFA (recommendation: no);
- checklist signature (employer + auditor);
- REV-0364 merge PR 1 and reconcile Aio-Prog after `e9479bd` before the tag; REV-0363 GitHub CI on PG 17;
- G1: engineering confirms the DXF candidate counts (4 / 92 / 24) or supplies an expected list;
- rollback boundary; re-measured on 5cf5daa (Linux Chromium): page 08 @390 still 90.0% (UIP-005, DEC-061 exception); pages 10 and 12 @390 = 94.8% (structure sub-score only; were 95.9%/95.4% on Edge at 40db586; code unchanged) — Gate precondition REV-0382: official re-measure in Edge on Aio-Prog or employer exception; REV-0322 (answered in DECISION_LOG 2026-12-08, still listed open by reviews).

Found while writing the reports (not fixed here):
- `docs/api/API_RUNTIME.md` says the admin runs the DEC-071 rule operations "from the API docs page"; no such page is served.

## 8. Rollback
`git revert 519913d` (workflow lock, roles_check probe, checklist paths, CI redaction) and revert the report/docs commit. No migration.

## 9. Review request
PASS requested, against R01–R14.

## 10. Next step
**STOP:** the employer's Gate decision for PHASE_03, after the preconditions REV-0361, REV-0363, REV-0364.

## Addendum (d04983b, after the first draft)
- Fidelity re-measure on `5cf5daa` (cloud-vm, Linux Chromium 158): `step-8/fidelity/BASELINE.md`. Page 08 @390 90.0% (UIP-005); pages 10 and 12 @390 94.8% (structure sub-score only) — REV-0382, Gate precondition: official re-measure in Edge on Aio-Prog or employer exception.
- `frontend/e2e/system-status.spec.ts` (PHASE_00 test only): the readiness request-id assertion raced with a second readiness call (GitHub run 49935828906 on `5cf5daa`, 1 failed); now the shown id must be one of the real request ids. Re-run by the 03.8 reviewer: E2E 40 + 1 passed.
