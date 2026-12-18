# PHASE_04 step 04.7 — Security & Ops

```
PROJECT: Aleekhan
PHASE: PHASE_04
STEP: 04.7
COMMIT SHA: 8e0afd0
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE
TIME OF REPORT (UTC): 2026-12-17T22:20Z
IMPLEMENTER: Claude Code (aleekhan-implementer subagent); verification per DEC-083
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set
```

## 1. Scope
Secret / dependency scan, privacy and permission tests, perf, backup / rollback, job monitoring and the PHASE_04
security checklist (signature rows blank for employer, auditor, IT).

## 2. Changes
- `docs/security/PHASE_04_SECURITY_CHECKLIST.md` (threat table: observer A vs B, planner cannot publish, admin only the
  DEC-074 approvals and no cost / salary data, final log not deletable, CSV injection n/a, no operator identity DEC-080,
  release pins DEC-082 PROVISIONAL, import file guards, layout JSON outside repo, BOM dry run, concurrency; every cited
  test / path checked to exist).
- Tests: `test_phase04_step7_privacy.py` (23), `test_phase04_step7_pii.py` (1, synthetic encrypted export with extra
  price / supplier / stock columns scanned for leaks), `test_phase04_step7_ops.py` (7), `test_perf_phase04.py` (4).
- Monitoring: `bom_dry_run_health` (`BOM_DRY_RUN_STALE`, `BOM_DRY_RUN_RETRY_NEEDED`) in job_status / outbox_status;
  stale RUNNING dry runs past the lease closed as `RUN_STALE` before a new run (small change to 04.6 code).
- Ops: `REVOKE DELETE` on the column-map table (gap from 04.6); roles check covers 0042–0045 (180 / 0); drill seeds and
  verifies PHASE_04; rollback rehearsal scenarios G (0045 reverse refused with a column map) and H (0045 / 0044 reverse,
  0043 refused by counter kinds, schema = fresh 0043, forward).
- Test-order fix: session reseed + `ensure_migration_seeds()`; factories now match migration seeds (15 tables compared).
- OpenAPI BomImport description text only (still 0.12.0-draft). Docs: JOB_MONITORING, BACKUP_RESTORE §9, ROLLBACK §3d,
  DB_ROLES, CI, CHANGELOG.

## 3. Verification (`logs/`)
- CI `security` stage PASS (`ci/11_security.log`): secret scan 0 findings; pip-audit runtime no vulnerabilities; npm
  audit 0.
- CI `ops` stage PASS in 871 s (`ci/12_ops.log`): roles 180 / 0, drill PASS incl. PHASE_04, rehearsal A–H 0 failures.
  Ran before the stale-run sweep change; after it the roles check (180 / 0) and affected tests (77 passed) were re-run.
- Related tests fresh DB: 285 passed (`pytest_step7_related.log`); `--reuse-db` after a deliberate flush: 257 passed
  (was 30 failures).
- Perf (`perf_phase04.json`): BOM aggregate 521 nodes / 1000 lines p95 ≈ 148 ms; OPC validate 300 ops ≈ 49 ms;
  materials list 5000 ≈ 25 ms; observations 2000 ≈ 33 ms; Rahkaran 5000 rows dry run 7.66 s / apply 2.67 s (budgets
  5000 ms / 300 s).
- ruff, mypy (386 files), makemigrations clean.

## 4. Open
- REV-0461 (04.6): 0045 reverse deletes dry-run job rows — handled in 04.8 rollback notes or a guard.
- Column-map decision has no HTTP operation; Gate (b) needs Aio-Prog; DEC-081 / DEC-082 PROVISIONAL; carried items
  (break-glass, TLS / CSP, encrypted backups, artifact signing, worker isolation, RPO / RTO on staging).

## 5. Rollback
No migration; revert 8e0afd0.
