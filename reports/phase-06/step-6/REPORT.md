# PHASE_06 step 06.6 — Integration

```
PROJECT: Aleekhan
PHASE: PHASE_06
STEP: 06.6
COMMIT SHA: pending-orchestrator (working tree on top of 40e6fe5, not committed by the implementer)
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE
TIME OF REPORT (UTC): 2026-12-23
IMPLEMENTER: Claude Code (aleekhan-implementer subagent); verification per DEC-083 (related tests)
SOURCE BASELINE: handoff v1.0
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no golden test of this step needs it; all fixtures synthetic)
```

## 1. Purpose and acceptance IDs
PHASE_06.md 06.6: only the relevant sources and events, with staging, retries, backoff, compensation, freshness and a
conflict queue, and no direct change to another module. The pattern is PHASE_05 05.6.

Also in scope:
- REV-0655 (P3, 06.5 review): the StockPage Hold filter and expiry sort.
- Two additions from the PHASE_08 thread, sent by the orchestrator:
  - the public read `warehouse.reads.lot_quality_status`;
  - the import-profile revision decision guard (migration 0059).

Acceptance cases touched:
- WH-01: the Rahkaran snapshot stays single-ACCOUNTED, and accounting stays behind DEC-016.
- WH-03: Hold includes QUARANTINE in the lot list, and lot quality status is readable by other modules.
- WH-05: a raw import retry never creates a second batch, because the sha is the same.

Out of scope: building the downstream Planning (C-246) or PHASE_07 consumers of PHASE_06 events, any UI for
freshness or needs, and the 06.7 job_status block.

## 2. Actual changes
- **Consumer `warehouse.material_inputs`** (`warehouse/integration.py`, `warehouse/integration_models.py`,
  registered in `integration/dispatcher.py`).
  - Subscribes to these upstream events:
    - PHASE_02: order released / changed / cancelled, serial cancelled / snapshot added.
    - PHASE_04: package released / superseded, UoM conversion approved / retired, material item status changed.
    - PHASE_05: schedule version committed, program version approved / superseded.
  - Writes only warehouse tables:
    - `warehouse_input_signal`: staging, append-only, UNIQUE (source_event_id, delivery).
    - `warehouse_input_need`: the conflict queue, partial UNIQUE (reason, target_type, separation, gap_case) while
      OPEN.
  - Needs are raised as follows:
    - serial / order cancel: per open separation and per open GAP case;
    - order change: per open separation;
    - package superseded: only when the separation's BOM revision is no longer the current released one;
    - conversion retired: per open separation with an open line that uses the conversion.
  - Every other kind only marks freshness.
  - It never changes a separation, reservation, GAP case, requirement run or another module's row.
- **Idempotency and delivery.**
  - The inbox (`process_once`) and the signal UNIQUE make a redelivery a no-op.
  - A concurrent raise is absorbed by a savepoint and the UNIQUE (race test, 4 threads, 1 need).
  - Retries use exponential backoff from `INTEGRATION_POLICY`, then dead letter.
- **Compensation.**
  - A dead letter becomes a `DEAD_LETTERED` GLOBAL signal, and freshness reads `INPUT_UNKNOWN` until a replay.
  - For the need-raising kinds, a GLOBAL `INPUT_DELIVERY_FAILED` need is raised.
  - Nothing is auto-repaired. A person resolves or dismisses the need with a reason (`warehouse.reservation.confirm`,
    If-Match + Idempotency-Key).
- **Freshness read model.**
  - Input states: `INPUT_UNKNOWN` / `ACTION_NEEDED` / `PENDING_DELIVERY` / `CURRENT`.
  - Last requirement run: `INPUT_UNKNOWN` / `INPUT_CHANGED` / `CURRENT`.
  - The Rahkaran queue: snapshot banner, import freshness, failures since the last success, staged-not-accounted
    snapshots, open conflict items and open reconciliation findings, with attention codes.
- **Rahkaran import (still read-only)** (`integration/phase06_import.py`).
  - `import_stock_workbook_with_retry` runs each attempt in its own transaction.
  - Transient SQLSTATEs (40001 / 40P01 / 55P03) are retried with `APPLY_RETRY_POLICY`: backoff, jitter keyed by the
    sha.
  - A business refusal is never retried.
  - On give-up, audit `platform.integration.import.failed` and event `platform.integration.import_failed` are
    recorded, and the API answers 503 `DEPENDENCY_UNAVAILABLE`.
  - The UNMATCHED / DISPUTED / MISMATCH lines of a staged snapshot become PHASE_00 conflict items, one per
    (kind, snapshot).
  - No gate is opened.
- **PHASE_06 events with a delivery guarantee.**
  - All 52 PHASE_06 events, plus the 4 new ones, are written to the outbox in the same transaction (S1).
  - The consumer does not consume PHASE_06's own events (test).
  - `PUBLISHED_FOR_DOWNSTREAM` documents the intended consumers:
    - reservation / GAP / separation events → Planning (C-246, proposed);
    - stock issue / return → PHASE_07.
- **Public read `warehouse.reads.lot_quality_status(caller, *, material_lot_id)`** (new `warehouse/reads.py`).
  - Returns `quality_status`, `has_active_hold` and `active_hold_kinds`.
  - Permission `qa.material_hold.read`: 403 before the lot lookup, 404 for an unknown lot, 400 for a malformed id.
  - SELECT only.
- **Migration `0059_phase06_profile_revision_decision_guard`** (PHASE_08 request).
  - New trigger `trg_integration_import_profile_revision_d_decision_only`: an UPDATE that changes `status` may change
    only `status`, `decided_by_id`, `decided_at`, `decision_reason` and the row metadata. Otherwise it fails with
    `ck_integration_import_profile_revision_decision_only`.
  - The 0052 `d_frozen` trigger looked only at OLD.status, so a single PROPOSED→APPROVED UPDATE could also rewrite the
    content.
  - Reverse drops the trigger and its function.
- **REV-0655.**
  - `GET /warehouse/lots` gains `held=true|false` (ON_HOLD + QUARANTINE), `has_expiry` and `sort=newest|expiry`
    (expiry ascending, lots without expiry last, stable by id).
  - StockPage asks the server through `pages/stockFilters.ts`; the client-side filter and sort are removed.
- **API: contract 0.18.0-draft.**
  - New: `getWarehouseInputFreshness`, `listWarehouseInputNeeds`, `getWarehouseInputNeed`,
    `resolveWarehouseInputNeed`.
  - The lots query parameters above.
  - 503 on `createImportBatch`.
  - No new permission (matrix v6.0 unchanged). The OpenAPI file validates.
- **Events.** Added `warehouse.input_need.{raised,resolved,dismissed}` and `platform.integration.import_failed`.
  The golden file was regenerated and the schema head is 0059.
- **Migration `0058_phase06_integration`.**
  - The 2 tables, with FK names per G40.
  - Triggers: append-only on signals; touch / no-delete / terminal / immutable / lifecycle on needs.
  - Reverse is refused while rows exist (`PHASE06_INTEGRATION_ROLLBACK_REFUSED`).
- **Docs.** `docs/integration/README.md` §14, `docs/integration/EVENT_CATALOGUE.md`, `docs/api/API_RUNTIME.md` §25.
- **Tests.**
  - New: `test_phase06_integration.py` (17) and `test_phase06_reads.py` (2).
  - Additions: `test_phase06_schema.py` (decision guard) and `test_phase06_migrations.py` (0058 ×2, 0059 ×1).
  - Updated: HEAD / version constants in phase03-06 migrations, matrix and contract tests; the phase03 registry test;
    the 06.4 catalogue-coverage test (the input_need events are asserted in the integration tests).
  - Frontend: vitest REV-0655 (+2).

## 3. Data integrity
- Signal rows are append-only (trigger) and UNIQUE per (event, delivery).
- Needs have:
  - a partial UNIQUE while OPEN;
  - CHECKs on target and on closed rows (resolver, time, note ≥ 3);
  - immutable identity columns, no delete, and terminal / lifecycle triggers.
- Every need change is audited and emitted through the outbox.
- An import retry re-reads the same CLEAN revision with the same sha, so batch idempotency is unchanged.
- Raw cells and the formula / cached value are preserved as in 06.4.

## 4. Security evidence
- The consumer writes only warehouse tables. Other modules' rows are unchanged (tests).
- Reads (freshness, needs) need `warehouse.stock.read`. Resolve needs `warehouse.reservation.confirm` plus a reason,
  If-Match and Idempotency-Key. Roles without these get 403 (HTTP tests).
- `lot_quality_status` checks `qa.material_hold.read` before any lookup, so there is no id oracle.
- Gates: DEC-016 accounting is still 409 `RULE_NOT_APPROVED` after import with conflicts (test). The integration code
  opens no gate.
- No new permission. Logs are redacted. No private data.

## 5. Test evidence (logs in `logs/`, redacted)
Environment: PG 127.0.0.1:5432 (`PGHOST/PGPORT/PGUSER=postgres`), `ALEEKHAN_ENV=test`, venv `.venv`, node
`/opt/node24/bin`, `PLAYWRIGHT_BROWSERS_PATH=/tmp/pwb`.

| Command | Result | Log |
|---|---|---|
| `ruff check .` / `ruff format --check .` | pass / 794 files formatted | `ruff_check.log`, `ruff_format.log` |
| `cd backend && mypy .` (strict) | Success, 501 files | `mypy.log` |
| `manage.py makemigrations --check --dry-run` | No changes detected | `makemigrations_check.log` |
| `python -m openapi_spec_validator docs/api/openapi-draft.yaml` | OK | `openapi_validate.log` |
| related run r1 (`ALEEKHAN_TEST_DB_NAME=test_066_rel`, `--create-db`): phase06 all + api phase06 contract/flows + api contract + api phase03/04/05 contract + integration_* + phase03 integration jobs + phase05 integration + phase03/04/05 migrations + api phase03 flows + phase03 engine services + step7 ops/pii, `-m "not perf"`; before the PHASE_08 additions | **1285 passed, 1 failed** (06.4 catalogue-coverage test did not know the new input_need events; fixed) | `pytest_related_r1.log` |
| rerun after the fix (`--reuse-db`): the catalogue test + integration + phase06 migrations + api phase06 contract | **142 passed** | `pytest_rerun_fixed.log` |
| related run r2 (`test_066_r2`, `--create-db`), same set after the PHASE_08 additions (adds `test_phase06_reads.py`, decision-guard schema test, 0059 round trip) | **1290 passed**, 0 failed (49 min) | `pytest_related_r2.log` |
| `npm run lint && npm run typecheck` | pass | `frontend_lint_typecheck.log` |
| `npx vitest run` | 16 files, **194 passed** | `vitest_all.log` |
| `E2E_DB=aleekhan_p66fid FIDELITY_PAGES=49 FIDELITY_ENFORCE=1 FIDELITY_OUT=../reports/phase-06/step-6/fidelity npm run fidelity` | rc=0; page 49: 1440 97.6 / 1180 95.4 / 768 96.0 / 390 95.6 (min 95.4, identical to 06.5); weights and threshold unchanged | `fidelity_page49.log`, `fidelity/BASELINE.md` |

Migration up/down:
- 0058: reverse drops the tables and triggers, and forward restores the identical schema. Reverse is refused while a
  signal exists.
- 0059: reverse drops the trigger and function, and forward restores the identical schema.
- The PHASE_06 → 0050 chain still reverses and refuses at 0053 with rows.

All of these are in `test_phase06_migrations.py`, in the related runs.

Not run (DEC-083): the full backend suite, the full E2E, and fidelity of the other pages (no shared UI code changed;
only `StockPage.tsx` and the new `stockFilters.ts`).

## 6. Demo
API only, no new UI. With a test user holding `warehouse.stock.read`:
- `GET /api/v1/warehouse/input-freshness`
- `GET /api/v1/warehouse/input-needs?status=OPEN`

Page 49 (`#/warehouse/stock`): the «Hold» filter now asks `held=true`, and «نزدیک انقضا» asks
`has_expiry=true&sort=expiry`. Both work across pages.

## 7. Issues and decisions
- Proposed (not built):
  - Planning consumption of PHASE_06 reservation / GAP / separation events (C-246);
  - PHASE_07 consumption of stock issue / return.
- Automatic GAP-case cancel on order or serial cancel is not done (DEC-098 / N6-5 are not decided). An input need is
  raised instead. Issued material on cancel belongs to PHASE_07.
- When a request runs over HTTP, the give-up record (audit + `import_failed` event) is written inside the request
  transaction. The 503 response then rolls it back. The engine path (no outer transaction) keeps it. **Proposed:**
  write the failure record through a separate connection/transaction in 06.7.
- Rahkaran conflict items are not closed automatically when a snapshot is superseded or rejected (they are closed by
  hand in the PHASE_00 queue).
- No UI yet for freshness or needs. The job_status block is deferred to 06.7.
- `lot_quality_status` uses `qa.material_hold.read`. If PHASE_08 needs another permission, matrix v6.0 must change
  (employer decision); this step does not change it.
- No P0 business rule was guessed, and no DEC was opened or closed.
- Coordinator decision-card notes were seen as background context (returns via quarantine + QC, count mismatch,
  lost in transit, and others). They are not recorded in `control/decisions` as far as checked, and they were not
  used.

## 8. Rollback
`migrate platform_core 0057_phase06_count_entry_mark`. 0059 reverses freely; 0058 is refused while a signal or need
exists. Then revert the 06.6 commit. No destructive data change.

## 9. Review request
PASS. Check:
- `warehouse/integration.py` (handle / compensate / targets);
- `phase06_import.import_stock_workbook_with_retry`;
- `0058` / `0059`;
- `warehouse/reads.py`;
- `tests/test_phase06_integration.py`;
- the r2 log.

## 10. Next step (proposal only)
06.7: job_status block for the warehouse consumer and import failures, give-up record on its own connection, and a
UI read of the input-need queue if the employer wants it.
