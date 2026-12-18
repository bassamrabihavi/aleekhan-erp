# PHASE REPORT — PHASE_04 BOM, OPC & Time Study

```
PROJECT: Aleekhan
PHASE: PHASE_04 (ساختار مواد، قطعه، مسیر عملیات، استاندارد زمان)
COMMIT SHA: 7df109b27ebd58890552e53fbd02f0577e75e31b (application code under the full CI of §5a). Gate candidate = the final 04.8 commit recorded in `control/PROJECT_STATUS.json` (adds only the fidelity harness, the redactor and docs after 7df109b; `frontend/src`, `backend` unchanged)
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE — GATE PENDING (employer), with Gate preconditions open (section 7)
TIME OF REPORT (UTC): 2026-12-18
IMPLEMENTER: Claude Code (aleekhan-implementer); verification and reports by the orchestrator; machine cloud-vm (ALEEKHAN_PRIVATE_DIR not set)
SOURCE BASELINE: handoff v1.0; PHASE_03 accepted 2026-12-17 04:46 UTC; no private source read in PHASE_04 (Gate (b) owed on Aio-Prog); DECISION_LOG up to 2026-12-17 19:41 UTC
```

## 1. Purpose & acceptance IDs
PHASE_04 builds the engineering product structure and the time-study base:
- a minimal material master (items, aliases, unit groups and approved conversions) fed read-only from the Rahkaran item list;
- BOM per style revision: node tree (multilevel), unbounded lines per material role, colour / finish / print, net quantity and waste with its source, copy lineage;
- OPC operation graphs (DAG, parallel levels, waits without person minutes, resource classes, shoe route confirmation);
- time studies with append-only raw observations, corrections and exclusions, and time standards (draft → approve → publish);
- the technical package release (DEC-075 rule set) that pins the checked BOM / OPC revisions, and the read-only production sheet / cut list (PRD.Form / listGH) built from those pins;
- the legacy BOM workbook dry run with a proposed column map (apply closed) and the Gate (b) harness.

Acceptance: BOM-01, BOM-02, OPC-01, TIME-01, TIME-02 are DONE (`TRACE_MAP.md` §5.1). Pages 5, 6, 15, 16 and the page-17 release are built (§6). Gate item (b) "BOM/DXF sample reconciliation" is **PARTIAL** (owed on Aio-Prog, §7). The single full CI on one commit (DEC-083) is **PASS 13/13 on 7df109b** (§5a).

## 2. Actual changes (whole phase)
- **DB:** migrations 0039–0045, all reversible (several reverses are refused by design once business rows exist — §8).
  - 0039: 26 new tables (`material_*`, `engineering_*` BOM / OPC / time / production sheet); 0040: guards (draft-only children, frozen decided revisions, OPC cycle trigger under a per-revision advisory lock, append-only observations, SoD, standard needs an APPROVED policy); 0041: seed (7 material roles, 2 disabled sources).
  - 0042: matrix v4.0 (25 permissions, roles `time_study_observer`, `production_manager`; owner exception 13 → 19 pairs, DEC-074); 0043: package release guard + counter kinds BM / OP / TS / ST / PS; 0044: release pins (REV-0431); 0045: column-map table, both PHASE_04 sources enabled, job type `bom_import_dry_run`.
  - Speed pass `cd53bc0`: migrations 0004 / 0007 / 0019 / 0030 restructured (indexes / constraints inside `CreateModel`), **identical schema** (pg_dump byte-identical at every target and after a full reverse; `reports/phase-04/speed/schema_diff.txt`); migration-reverse tests 747.74 s → 326.19 s (`reports/phase-04/speed/timing.txt`). Applied databases are not affected.
- **Engine:** `backend/platform_core/material/` (units, aliases, items, `rahkaran_import.py`) and `backend/platform_core/engineering/` (`bom.py`, `bom_aggregate.py`, `opc.py`, `opc_graph.py`, `time_study.py`, `time_standards.py`, `release.py`, `production_sheets.py`, `reconciliation.py`, `bom_workbook_import.py`, `gate_b_extract.py`, `phase04_reference.py`, `phase04_read.py`, `phase04_refusals.py`); 49 refusal reasons; 60 new event types (45 in 04.3, 11 in 04.4, 4 in 04.6).
- **API:** contract 0.11.0-draft (planned, 04.1) → **0.12.0-draft**: 100 PHASE_04 operations on 79 paths implemented (`backend/platform_core/api/phase04/`); permission per action, fresh MFA on 7 business approvals, If-Match / ETag, Idempotency-Key, cursor pagination, request id, rate limit, problem+json. Six operations answer 409 `RULE_NOT_APPROVED` by the approved options (approveTimePolicy, approveTimeStandard, publishTimeStandard — DEC-011; approveOperationTemplate — DEC-010 (a); approveWasteRule, applyBomImport — DEC-031 (a)).
  - **Contract note:** 0.12.0 is not purely additive versus 0.11.0 — some request schemas were tightened to the engine rules and `listBomAttributeValues` requires `kind`; `releaseTechnicalPackage` now applies the DEC-075 rule set (was always 409). The PHASE_04 operations had no client before 04.5.
- **UI:** pages 5 / 6 (`ProductionSheetPage`), 15 (`BomPage`), 16 (`OpcPage`, `TimeStudyPage`), `MaterialsPage`, page 17 release with pins; Persian RTL; 1440 / 1180 / 768 / 390; keyboard; axe; closed actions show their reason.
- **Integration:** Rahkaran item list import (console only, layout JSON outside the repo, never guessed; staging, conflicts, retries with backoff, compensation, freshness only on apply); legacy BOM workbook dry run (proposed map, decided by another person with MFA, apply closed); Gate (b) extract checker.
- **Ops/Security:** `docs/security/PHASE_04_SECURITY_CHECKLIST.md`; privacy / PII / perf tests; BOM dry-run monitoring (`BOM_DRY_RUN_STALE`, `BOM_DRY_RUN_RETRY_NEEDED`) with a race-safe stale sweep (REV-0471, 04.8); roles check 180 / 0; drill + rollback rehearsal G / H; `--reuse-db` reseed fix.
- **04.8 pre-gate fixes:** fidelity specs + fit CSS for pages 5 / 6 / 15 / 16 (REV-0452), 0045 reverse refused while dry-run job runs exist (REV-0461), column-map MFA test (REV-0462), OPC 768 actions (REV-0453), no If-Match fallback to 0 (REV-0454), race-safe stale sweep (REV-0471), `runserver_e2e` closes DB connections per request, page 17 mockup structure restored.

Details per step are in `step-1..8/REPORT.md`; commits in `CHANGELOG.md` (PHASE_04 section, 04.8 lists the step commits). Source diff of the phase: `git diff d9dff7a 7df109b -- backend frontend` = 159 files, +54588 / −13579 lines (the deletions are mostly the folded migrations of the speed pass).

## 3. Data integrity
- **No proposed value in a release.** Release refused without an APPROVED BOM and OPC, with an UNKNOWN waste, with a time value that is not PUBLISHED, or by the package maker; the release pins the exact BOM / OPC revisions it checked (write-once DB guard); production sheets use only the pins.
- **Unknown is never 0:** NULL quantities / waste block the aggregate and approval with one reason per line; `resolveTimeStandard` answers `NO_APPROVED_STANDARD` — never 0, never a family average.
- **Units:** conversions only inside a unit group or by a material-specific approved factor; PIECE never counts as PAIR (TC17); quantities are decimals, never floats.
- **Lineage:** decided BOM / OPC revisions and their children frozen (DB triggers); copy lineage (DEC-078); raw observations append-only, corrections as new gapless rows; issued sheet snapshot + hash; standard approval refused when the included sample set changed (`STANDARD_SAMPLE_STALE`).
- **Codes:** Rahkaran material codes are text in their own namespace (numeric cells never padded, a renamed code becomes a dispute, never an overwrite); product / die codes stay 14-digit strings.
- **Concurrency:** OPC cycle guard under an advisory lock (two concurrent edges cannot close a cycle); version conflict on concurrent dependency edits; concurrent Rahkaran imports create each item once; concurrent stale sweeps close a dry run once (REV-0471).
- **No private data:** everything synthetic; Gate (b) golden is SKIPPED with its reason on cloud-vm (never faked).

## 4. Security evidence
- **Permissions:** matrix v4.0 (DEC-074 (a) APPROVED) = seed for 22 roles × 25 permissions; every role × 100 PHASE_04 operations over HTTP (10 roles in `test_api_phase04_contract.py`, the other 12 in `test_phase04_step7_privacy.py`); fresh MFA on the 7 business approvals; maker ≠ checker on every approval.
- **Privacy:** observer A vs B (object scope); no operator identity (DEC-080 (b)); no cost / price / salary / wage column or property; no export (CSV injection N/A); raw private content never leaves its evidence columns (`test_phase04_step7_pii.py`).
- **Final log:** observations, corrections and audit append-only at the DB; no DELETE in the contract; decided column map final; DELETE revoked from the app role.
- **Scans (04.7, C7):** secret scan 0 findings; pip-audit runtime no known vulnerabilities; npm audit 0 (`step-7/logs/ci/11_security.log`); reviewer re-ran the secret scan with history on `8e0afd0`: findings 0.
- **DB roles:** `roles_check.sh` 180 / 0 incl. 0042–0045 objects and the PHASE_04 runtime as the app role (`step-7/logs/ci/12_ops.log`; reviewer re-run on `8e0afd0`).
- **Checklist:** `docs/security/PHASE_04_SECURITY_CHECKLIST.md` (threat table + sections 1–8). Sign-off rows blank for the Gate.

## 5. Test evidence
Per step (every number from the cited log):

| Step | Evidence | Result | Log |
|---|---|---|---|
| 04.1 | contract tests | 36 passed (planned PHASE_04 9) | `step-1/logs/pytest-contract-all.txt` |
| 04.2 | unit (clean worktree of 538826f) | 2384 passed, 7 skipped | `step-2/logs/rerun_538826f/04_unit.log` |
| 04.2 | migration round trip | ROUNDTRIP OK, schema diff EMPTY | `step-2/logs/05_migration.log` |
| 04.3 | full CI on 3c9cc9a (clean worktree) | 12/13 stages PASS; unit 1 failed (test isolation, fixed f19f40f), 2662 passed, 8 skipped; authz 3251; contract 18; E2E 40 + 1; ops drill + rehearsal PASS | `step-3/logs/ci_3c9cc9a/summary.md` |
| 04.3 | re-run of the isolation fix (ordered, polluting rows first) | 50 passed | `step-3/logs/rework3_pytest.log` |
| 04.4 | contract / parity / flow files | 3974 passed | `step-4/logs/05_pytest.log` |
| 04.5 | E2E (real backend) / vitest | 47 passed + backend-down 1; 140 passed | `step-5/logs/e2e_run/09_e2e.log`, `step-5/logs/fix_vitest.log` |
| 04.6 | related / migrations / ops-integration | 139 passed, 1 skipped (Gate b); 8 passed; 84 passed | `step-6/logs/impl_pytest_related.log`, `impl_pytest_migrations.log`, `impl_pytest_ops_integration.log` |
| 04.7 | security + ops stages | PASS; roles 180 / 0; drill PASS; rehearsal A–H 0 failures | `step-7/logs/ci/summary.md` |
| 04.7 | related (fresh DB) / reuse-db after flush / perf | 285 passed; 257 passed; perf 4 tests (BOM aggregate p95 ≈ 148 ms) | `step-7/logs/pytest_step7_related.log`, `pytest_reuse_db_after_flush.log`, `perf_phase04.json` |
| 04.8 | targeted pytest (15 files) | 156 passed | `step-8/logs/fix-pytest-related.log` |
| 04.8 | pytest PHASE_04 sets a / b | 212 passed; 43 passed (file lists not recorded) | `step-8/logs/pytest-phase04-a.log`, `pytest-phase04-b.log` |
| 04.8 | E2E phase03 + phase04 specs / phase04 spec | 15 passed / 7 passed | `step-8/logs/fix-e2e-phase03-phase04.log`, `e2e-phase04.log` |
| 04.8 | vitest / lint / typecheck / build / ruff / mypy / makemigrations | 141 passed; all exit 0 | `step-8/logs/fix-*.log` |
| 04.8 | fidelity, 18 pages, two consecutive runs on 7df109b + the REV-0481 harness fix (frontend tree `bebaad01`) | both rc=0, max delta 0.22 points; 11 pages ≥ 95 % at every width; below: 05 (all widths), 06 (all), 16 (all), 15 @1180 (94.8), 08 @390 (87.7), 10 / 12 @390 (94.8) | `step-8/fidelity/run1/`, `run2/` (`fidelity-run*.log`), `step-8/fidelity/BASELINE.md` (= run1) |

The skipped tests are the private golden tests (no `ALEEKHAN_PRIVATE_DIR` on cloud-vm), the clamd scanner test and the Gate (b) golden. They are never faked.

**Environment:** cloud-vm, PostgreSQL 16.15 (CI: 17), Chromium 158.0.8127.88 (bundled), node 22 / 24, Python 3.12.

### 5a. Full CI on 7df109b
**Done:** commit 7df109b, clean detached worktree, `reports/phase-04/step-8/logs/ci_7df109b/` — all 13 stages PASS: unit 2719 passed / 8 skipped (with reasons) in 14.6 min, e2e 47 + 1 passed, migration ROUNDTRIP OK, ops (roles, drill, rehearsal A–H) PASS, security (secret scan, pip-audit, npm audit) PASS. Closes REV-0423, REV-0438, REV-0451 (clean checkout of one commit).
- commit `7df109b27ebd58890552e53fbd02f0577e75e31b`; machine cloud-vm; PostgreSQL 16.15; worktree 0 modified tracked files (`summary.md`: "0/0 = exactly the commit"); tree ids per directory in `summary.md`.
- log folder: `reports/phase-04/step-8/logs/ci_7df109b/` (`summary.md`, `summary.tsv`, one log per stage, junit XML — redacted with XML-safe tokens and parseable since the 04.8 rework, REV-0485).
- GitHub CI on PostgreSQL 17: not run for this commit.

The mapping is in `TRACE_MAP.md`.

## 6. Demo / UI snapshots
- Screenshots of the PHASE_04 views at 1440 / 1180 / 768 / 390 from the real-backend E2E: `reports/phase-04/step-5/screenshots/` (40 PNG: pages 5, 6, 15 ×3 views, 16 ×2 views, materials, 17 release, employee "forbidden"). Taken with the backend tree of `af48e0c` (REV-0451). The §5a CI run wrote its E2E screenshots into its throw-away worktree only; they are not committed, so no screenshot set of the Gate commit is claimed here.
- Fidelity shots and scores (18 pages, 1440 / 390 side by side): `reports/phase-04/step-8/fidelity/` (`BASELINE.md`, `METHOD_AND_EXCEPTIONS.md`, `shots/` from run1, `run1/`, `run2/`).
- The employer's hands-on UAT is described in `reports/phase-04/UAT_HOWTO_FA.md` (added with `status.py test-add` after the 04.8 PASS).

## 7. Issues / decisions
- **Gate preconditions (open):**
  - **Full CI (§5a)** on one commit (DEC-083) — PASS 13/13 on 7df109b.
  - **Gate (b) on Aio-Prog:** engineering prepares and signs the PRD279 / BOM-0279 extract; `test_phase04_gate_b_golden.py` runs with `ALEEKHAN_PRIVATE_DIR` (0 skipped), log committed (`docs/integration/GATE_B_AIO_PROG.md`).
  - **DEC-061 fidelity exceptions (employer card pending; two 18-page runs, run1 / run2):** page 05 93.7 / 91.5 / 92.4 / 91.1–91.3; page 06 94.1–94.2 / 91.1–91.2 / 92.5 / 81.0; page 16 93.6 / 93.6 / 94.6 / 93.7 (1440 / 1180 / 768 / 390); page 15 @1180 94.8 (shell top bar only) — UIP-008..011, "PROPOSED exception". PHASE_03 pages: 08 @390 87.7 (UIP-005 accepted at 90.0, proposed update), 10 / 12 @390 94.8 (REV-0382, UIP-012 / UIP-013).
  - **Run-to-run drift (REV-0481), cause found and fixed in the harness only:** (1) the built page was sometimes measured inside the shell's 230 ms padding transition after a viewport change (page 29 @390: 93.5 vs 97.6 % on one tree, identical screenshots) — the harness now emulates `prefers-reduced-motion` and waits for a stable layout; (2) with `frontend/node_modules` symlinked outside the Vite root, Vazirmatn is refused (403) and the page falls back to a system font (05 / 06 @768 ≈ 83 / 80 instead of 92.4 / 92.5, the reviewer's values) — the harness now fails instead of scoring. Score weights and threshold unchanged. Evidence: `step-8/logs/fidelity_investigation/`.
  - **Page 08 @390 (REV-0482), measured:** on `519913d` (PHASE_03 Gate code and seed) with the same environment and the reduced-motion fix it scores 90.0 % (twice); adding the one approved die the PHASE_04 seed creates makes it 87.7 % (the 7df109b value) — one more list row moves the regions below it. Page 33 @390 is 98.2 % on both commits (the earlier 95.7 % was the transition race). Without the fix, 519913d gave 90.0 then 87.7 % for page 08. Evidence: `step-8/logs/fidelity_compare_519913d/`. Employer: keep the exception at 87.7 % or fix before the Gate.
- **PROVISIONAL (DEC-068 default), employer to confirm or change:**
  - DEC-081: exclusions refused after a study is CLOSED (asked 13:31 UTC, applied 15:32 UTC).
  - DEC-082: released package pinned to its BOM / OPC revisions; a newer revision needs a new release. **Timing (REV-0437):** asked 16:05 UTC, the implementing code `3c9cc9a` was committed 16:47 UTC, the PROVISIONAL record `6a29e9d` 18:19 UTC — the code anticipated the 2-hour default (reversible).
  - **REV-0436 (part of DEC-082):** after a newer BOM / OPC revision is APPROVED, the released package keeps issuing production sheets from the now SUPERSEDED pinned revisions until it is released again. Reviewer recommendation: block sheet issue until re-release (one-line engine + guard change). Employer chooses.
- **REV-0443 (DEC-079 (a)):** the approved option asks for an immutable snapshot **+ PDF**; no PDF renderer exists (`/production-sheets/{id}/pdf` → 404; UI disabled with the reason). Employer: implement before the Gate, or record an explicit deferral (recommendation: defer to the print-parity UAT, C-134, with a decision record).
- **Closed by the approved options (refused explicitly, not gaps):** time policy approve, standard approve / publish (until the DEC-011 method sheet is signed — employer's signature), generic operation template approval (DEC-010 (a)), waste-rule approval and legacy BOM apply (DEC-031 (a)).
- **Open:** no HTTP operation for the column-map decision (engine entry point `decide_column_map` only; contract item, REV-0463); DEC-016 (retirement of Rahkaran items missing from a newer file: counted only); BOM node edit / OPC operation edit / observer picker / attribute pickers not built (04.5 §4); production line «نامشخص (فاز ۵)»; main JS bundle 935.29 kB (REV-0455); `REPORT.json` missing for 04.3 / 04.5 / 04.7 (REV-0472); `tools/redact_paths.py` no longer replaces generic account names such as "root" inside evidence keys (REV-0473, fixed in the 04.8 rework; older logs not rewritten); stale `0.10.0-draft` in a vitest mock (REV-0403).
- **Carried to staging/production:** break-glass, TLS / CSP / encrypted backups, artifact signing, scheduler and worker isolation, RPO / RTO.
- **Private-source facts (§7 A–G of `docs/discovery/PHASE_04_DECISION_INPUTS.md`):** Rahkaran export headers / units / kinds (needed for the layout JSON), real BOM / consumption workbook structure, PSD.py (DEC-037 names it; not in the registry) — on Aio-Prog.

## 8. Rollback
- **Before production data:** `python manage.py migrate platform_core 0038_dec073_dxf_run_retry` (round trips in `test_phase04_migrations.py`, rehearsal H), then revert the PHASE_04 commits. The speed-pass restructure (`cd53bc0`) needs no data action: the schema is identical and applied migrations are not re-run.
- **Refusals by design (no silent delete):**
  - 0045 is refused while a column map exists **or, since 04.8 (REV-0461), while any `bom_import_dry_run` job run exists** (before 04.8 the reverse deleted those job runs silently);
  - 0043 is refused once BOM / OPC / study numbers were drawn (`ck_number_counter_kind`);
  - 0042 is refused while a user holds a v4.0 role;
  - 0041 is refused while PHASE_04 rows exist.
  The way back with PHASE_04 data is restore from backup (`docs/ops/ROLLBACK.md` §3d, `docs/ops/BACKUP_RESTORE.md` §9; rehearsal G / H).
- **04.8 fixes only:** `git revert 7df109b 715eb72 85e5b6f` (the REV-0461 change touches only the reverse function of 0045; no new migration).

## 9. Review request
The 04.8 review covers this report, `TRACE_MAP.md`, `UAT_HOWTO_FA.md`, the Gate packet and commits `85e5b6f`, `715eb72`, `7df109b`, rework `e3930d1` (fidelity harness determinism, redactor) and the REV-0487/0488/0489 fix commit. Gate decision: employer (never defaulted, DEC-068).

## 10. Next step (proposal only)
After the open Gate preconditions (§7) and Gate acceptance: PHASE_05, as the employer starts it.
