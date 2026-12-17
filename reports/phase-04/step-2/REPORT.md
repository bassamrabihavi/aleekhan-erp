# PHASE_04 step 04.2 — Database (schema, guards, seed)

```
PROJECT: Aleekhan
PHASE: PHASE_04
STEP: 04.2
COMMIT SHA: 538826f (step commits 0566e60 schema, 13bfc71 rework-1 0039 layout, 538826f rework-2 REV-0362 test)
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE
TIME OF REPORT (UTC): 2026-12-17T12:35Z
IMPLEMENTER: Claude Code (aleekhan-implementer subagent); verification by the orchestrator
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose & acceptance IDs
Database layer for BOM, OPC, time study, material master and production sheet (ERD §9). Acceptance cases prepared at
DB level: BOM-01 (unbounded lines per role), BOM-02 (node tree), OPC-01 (DB cycle guard `OPC_DEPENDENCY_CYCLE`),
TIME-02 (four separate durations), Gate (c) DAG, (d) unit group / PAIR, (e) immutable lineage. Engine logic, API and
UI are 04.3–04.5.

## 2. Actual changes
- Migrations: `0039_phase04_schema` (26 tables: material_uom / uom_conversion / item / alias; engineering material
  role, colour, finish, print type, waste rule + revision, bom import / revision / node / line, resource class,
  operation template, OPC revision / operation / dependency / resource requirement, time policy / study /
  observation / observation correction / standard, production sheet), `0040_phase04_db_guards` (draft-only children,
  frozen decided revisions, OPC acyclic trigger under per-revision advisory lock, append-only observations without
  operator identity, SoD checks, standard requires APPROVED policy), `0041_phase04_seed_catalogue` (7 material roles, 2
  disabled sources; reverse refused with `PHASE04_ROLLBACK_REFUSED` when PHASE_04 data exists).
- Models: `material/models.py`, `engineering/{bom,opc,time,sheet}_models.py`; factories `devtools/phase04_factories.py`.
- Ops: `ops/db/grants.sql`, `ops/db/roles_check.sh` (167 checks), `backend/scripts/db_roundtrip.sh`.
- Docs: ERD §9, DATA_TABLE, CHANGELOG. Event catalogue golden: schema head 0041.
- Rework 1 (13bfc71): 0039 had 444 operations (147 AddIndex + 266 AddConstraint separate); Django's backward state
  rendering was quadratic (py-spy: `AddIndex.state_forwards → reload_model → render_multiple`), the unit suite sat > 66
  min in one test. 0039 now declares indexes / constraints inside each CreateModel (29 ops). Schema identity proven:
  pg_dump of old vs new at 0041 and after reverse to 0038 identical (sha256 83a973a7… / 75f0f9b1…), round trip identical
  — `logs/rework1_schema_diff.txt`. Migration tests 2377 s → 470 s — `logs/rework1_migration_timing.txt`.
- Rework 2 (538826f): `test_phase03_step7_ops.py` REV-0362 tests assumed the leaf is 0038; they now step down to 0038
  first, then prove reversing 0038 is refused in one transaction (assertions not weakened; sibling test gained a check).

No PHASE_04 permission is seeded in 04.2 (DEC-074 matrix v4.0 is seeded in 04.3, migration 0042).

## 3. Data integrity
Codes as text (`rahkaran_item` namespace; product / die codes stay `Code14`); NULL = unknown, no default waste;
conversions only inside a unit group or material-specific approved factor; PIECE never counts as PAIR; APPROVED /
PUBLISHED rows immutable; observations append-only, corrections as new rows; no cost / price / salary column; no
operator identity column (DEC-080). Tests: `test_phase04_schema.py` (33), `test_phase04_migrations.py`.

## 4. Verification (full `tools/ci_local.sh`, logs in `reports/phase-04/step-2/logs/`)
Run A on 13bfc71 (commit.txt shows 538826f because rework 2 was committed while the run was going; it changed one
test file only): lint, type, tools, migration (ROUNDTRIP OK, schema diff EMPTY 23960 lines), authz (2461 passed),
frontend, perf, security, ops (roles check 167/0, rehearsal PASS), artifacts — PASS.
Run A unit / contract / e2e are **invalid** and kept as `*.runA-invalid.log`: the 04.3 implementer was editing the same
working tree during the run (schema head → 0043, matrix v4.0), which caused `health_ready` 503 and the page-46 E2E
miss; unit had 1 failure fixed by rework 2.
Run B (clean git worktree of 538826f, `logs/rerun_538826f/`): unit **2384 passed, 7 skipped** (skips: private golden
harness ×6 without ALEEKHAN_PRIVATE_DIR, clamd not configured); contract PASS; e2e **40 + 1 passed**. A first e2e
attempt in that worktree failed only the local-font check because node_modules was a symlink outside the Vite root
(`09_e2e.symlink-attempt.log`); with a real copy it passed.

## 5. Security evidence
Secret scan, pip-audit runtime (no known vulnerabilities), SBOMs — run A `11_security.log`. Grants: app role has no
DDL; roles check 167/167 incl. PHASE_04 tables (`12_ops.log`, `roles/roles_check.json`).

## 6. Decisions
DEC-010, DEC-011, DEC-031, DEC-074…DEC-080: applied PROVISIONAL (DEC-068 default) 07:28 UTC, **APPROVED by the
employer 10:56 UTC** (control/decisions/DECISION_LOG.md). 04.2 encodes DEC-031 (a) waste source per line, DEC-080 (b)
no operator identity, DEC-078 lineage columns.

## 7. Risks / open
- R-61: Gate (b) BOM/DXF reconciliation needs private sources (Aio-Prog).
- Earlier schema migrations 0004 / 0007 / 0019 / 0030 have the same one-op-per-index layout (reverse tests 200–300 s
  each); restructuring them would cut the suite further — proposed as a separate step, not done.

## 8. Rollback
`manage.py migrate platform_core 0038` (refused by 0041 while PHASE_04 data exists — by design); then revert the
step commits. Proven by `05_migration.log` and `test_phase04_migrations.py`.
