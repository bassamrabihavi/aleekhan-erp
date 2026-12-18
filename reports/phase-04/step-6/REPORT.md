# PHASE_04 step 04.6 — Integration

```
PROJECT: Aleekhan
PHASE: PHASE_04
STEP: 04.6
COMMIT SHA: ba8bf83
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE
TIME OF REPORT (UTC): 2026-12-17T21:30Z
IMPLEMENTER: Claude Code (aleekhan-implementer subagent); verification per DEC-083 (related tests)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set
```

## 1. Purpose
Sources and events of PHASE_04 only: Rahkaran item list (read-only Excel, DEC-076 (a)), legacy BOM workbook dry run
with a proposed column map (apply closed, DEC-031 (a)), Gate (b) harness ready for Aio-Prog. No direct write into
another module.

## 2. Actual changes
- `material/rahkaran_import.py` + command `import_rahkaran_items` (hash-pinned file, operator layout JSON — never
  guessed; staging → validation → dry run / apply; transient DB errors retried with backoff; failed apply fully
  compensated, batch stays VALIDATED, `IMPORT_APPLY_FAILED` in job_status; freshness only on success; one apply at a time;
  new code → IMPORTED_UNVERIFIED; code/name mismatch → DISPUTED, never merged; numeric code cells never padded; conflict
  queue keys without values; retirement of missing items deferred to DEC-016).
- `engineering/bom_workbook_import.py` + job / command `bom_import_dry_run` (retries, stable failure codes, proposed map
  only on exact label matches, unmapped cells kept), `decide_column_map()` (MFA, SoD, If-Match, final); apply still
  `RULE_NOT_APPROVED` even after a CONFIRMED map (tested).
- `engineering/gate_b_extract.py` strict extract check; golden test SKIPS without the private dir, FAILS on an invalid
  extract; `docs/integration/GATE_B_AIO_PROG.md`.
- Migration `0045_phase04_integration` (column-map table with constraints in CreateModel options, triggers, both
  sources enabled, job type; reverse refused while a column map exists). 4 new events; schema head 0045.
- No new cross-module consumer needed (documented in `docs/integration/README.md` §12).

## 3. Verification (logs in `logs/`)
ruff / format, mypy (381 files), makemigrations clean; pytest related **139 passed, 1 skipped** (Gate b, reason
printed); phase04 migrations **8 passed** incl. 0045 round trip; ops / integration **84 passed** on a fresh DB.
Note: the ops / integration set with `--reuse-db` after transactional flushes fails (seed rows gone) — pre-existing
test-order fragility, to be covered by the full CI before the Gate.

## 4. Open
- OpenAPI `BomImport` description still says counts stay 0 (contract text update in 04.8).
- No HTTP / UI for the column-map decision (needs a contract item).
- Unit declarations and item kinds come from the operator layout; real lists pending Aio-Prog §7 C.
- Gate (b) must run on Aio-Prog.

## 5. Rollback
`migrate platform_core 0044` (refused while a column map exists), revert ba8bf83.
