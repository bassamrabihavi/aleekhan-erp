VERDICT: PASS
PHASE/STEP: PHASE_06 / 06.6 (Integration)   COMMIT: 53b24f7 (branch claude/project-thread-gezt1z; report sha commit 2497956 on top)
REVIEWER: aleekhan-reviewer (independent, fresh context), 2026-12-23. Advisory while DEC-036 is open.

## Reproduced verification (reviewer's own runs, cloud-vm, PG /tmp/pg 127.0.0.1:5432, ALEEKHAN_ENV=test)
- `ruff check .` -> All checks passed; `ruff format --check .` -> 795 files already formatted
- `cd backend && mypy .` -> Success: no issues found in 501 source files
- `manage.py makemigrations --check --dry-run` -> No changes detected
- `python -m openapi_spec_validator docs/api/openapi-draft.yaml` -> OK
- `npm run lint`, `npm run typecheck` -> pass; `npx vitest run src/phase06.paging.test.tsx` -> 8 passed
- pytest (DEC-083 related, `ALEEKHAN_TEST_DB_NAME=test_rev066a --create-db -m "not perf" -x`):
  test_phase06_integration, test_phase06_reads, test_phase06_schema, test_phase06_migrations (0058/0059 up/down,
  refuse-with-rows), test_phase06_engine_services, test_api_phase06_contract, test_phase03_integration_jobs
  -> **220 passed in 324s, rc=0**
- Not re-run by reviewer: the full 1290-test r2 set (49 min) and page-49 fidelity; the implementer logs
  `logs/pytest_related_r2.log` (1290 passed) and `logs/fidelity_page49.log` (rc=0, min 95.4) were read.

## CHECKS
- R01 ✔ scope = PHASE_06.md:23 (staging, retries, backoff, compensation, freshness, conflict queue, no direct
  change of another module) + orchestrator-assigned REV-0655 and the two PHASE_08-thread additions (reads.py, 0059).
  No UI beyond REV-0655 on StockPage; Planning/PHASE_07 consumers only documented (`PUBLISHED_FOR_DOWNSTREAM`).
- R02 ✔ no business rule invented: GAP auto-cancel on order cancel not built (DEC-098/N6-5 open) - only a need is
  raised (warehouse/integration.py handle/targets); "near expiry" is an order, no threshold (stockFilters.ts:1-4);
  DEC-016 accounting gate still 409 (test_import_raises_snapshot_conflicts_once_and_the_gates_stay_closed).
- R03 ✔ 0058: PKs, FK PROTECT with G40 names, UNIQUE (source_event_id, delivery), partial UNIQUE while OPEN with
  NULLS NOT DISTINCT, CHECKs, indexes, append-only/no-delete/terminal/immutable/lifecycle triggers; reverse refused
  with rows; 0059 trigger reversible - all exercised in test_phase06_migrations / test_phase06_schema (passed above).
- R04 ✔ need raise + audit + outbox in one unit of work (record6); concurrent raise converges on one need
  (test_concurrent_raises_of_the_same_need_converge_on_one); redelivery no-op (inbox + UNIQUE); import retry keeps
  batch idempotency by sha (test_import_retries_transient_failures_with_backoff_and_records_the_give_up).
- R05 n/a - no engine algorithm changed (consumer/read model only).
- R06 ✔ 4 new operations in openapi-draft 0.18.0 (validator OK, contract tests pass); resolve = If-Match +
  Idempotency-Key + `warehouse.reservation.confirm` (integration_views.py:149-156); reads `warehouse.stock.read`;
  403 tests in test_http_freshness_queue_and_resolve_are_contract_valid_and_scoped. No new permission.
- R07 ✔ (limited UI change) StockPage now server-side filter/sort (StockPage.tsx diff, stockFilters.ts); vitest +2;
  page-49 fidelity 1440/1180/768/390 rc=0 in logs/fidelity_page49.log and fidelity/shots (implementer evidence).
- R08 ✔ lot_quality_status authorizes before lookup (reads.py: authorize -> uuid6 -> query), 403/400/404 tested;
  import_failed payload = source code, sha256, attempts, value-free error code only; conflict details = ids, count,
  cell refs only (phase06_import.raise_snapshot_conflicts). Grep of reports/phase-06/step-6 for password/salary/PII:
  only "PGPASSWORD set: no (value never printed)". Rahkaran stays read-only.
- R09 ✔ consumer writes only warehouse_input_signal / warehouse_input_need; other modules read-only
  (test_cancelled_serial_raises_one_need_per_target_idempotently_and_changes_nothing); conflict items go through the
  PHASE_00 public API `integration.conflicts.raise_conflict`.
- R10 ✔ raw/formula/hash path of 06.4 unchanged; staging signals; freshness/stale banner + Rahkaran queue
  (test_requirement_run_freshness_and_rahkaran_queue_with_findings). Caveat REV-0661.
- R11 ✔ retries/backoff/dead letter via INTEGRATION_POLICY / APPLY_RETRY_POLICY; compensation never auto-repairs
  (test_dead_letter_records_the_lost_input_raises_a_global_need_and_a_replay_restores_freshness). Job monitoring is 06.7.
- R12 ✔ reproduced above (220 passed); real DB, no mocks except injected `sleep` and a synthetic transient
  OperationalError. Minor log-quality note REV-0663.
- R13 ✔ docs/integration/README.md §14, EVENT_CATALOGUE.md, API_RUNTIME.md §25, golden event catalogue regenerated.
- R14 n/a - owner/employer acceptance at Gate time.

## ISSUES
- REV-0661 [P2] backend/platform_core/integration/phase06_import.py (import_stock_workbook_with_retry /
  record_import_failure; module docstring "a separate unit of work records ...") — on the HTTP path (the main path)
  the give-up audit + `platform.integration.import_failed` event are written inside the request transaction and are
  rolled back with the 503, so the freshness `IMPORT_FAILED` attention never appears for UI imports; the module
  docstring contradicts the function docstring. Acknowledged in REPORT §7. — repro: POST createImportBatch with a
  persistent transient error -> 503; outbox has no import_failed row. — fix (06.7, as proposed): record the failure
  on a separate connection/transaction; correct the docstring. — regression test: HTTP 503 leaves exactly one
  committed import_failed outbox row + FAILED audit and freshness shows IMPORT_FAILED.
- REV-0662 [P3] phase06_import.py import_stock_workbook_with_retry — inside an outer transaction a retry is only a
  savepoint; a 40001 serialization failure under REPEATABLE READ/SERIALIZABLE cannot succeed on retry in the same
  snapshot (retries just add delay). — fix: retry SQLSTATE 40001 only when not in an outer atomic block (or
  document). — regression test: in-atomic 40001 gives up without extra attempts (or documented behaviour asserted).
- REV-0663 [P3] reports/phase-06/step-6/logs/pytest_related_r1.log / r2.log — logs contain only progress dots and
  totals, not the command line / test-file list; the related set is reproducible only from the REPORT table. —
  fix: prefix the exact command and environment (redacted) in each log from 06.7 on. — no test needed.
No P0/P1 issues found.

## EMPLOYER ATTENTION
- رسیدگی به «نیازهای ورودی انبار» (مثلاً سفارش لغو شد ولی تفکیک باز است) با کسانی است که مجوز تأیید رزرو انبار دارند؛ اگر نقش دیگری باید باشد، اعلام کنید.
- لغو خودکار GAP هنگام لغو سفارش ساخته نشده و منتظر تصمیم DEC-098 است؛ فعلاً فقط هشدار ایجاد می‌شود.
- خطای ورود فایل رهکاران از مرورگر فعلاً در صف هشدار ثبت نمی‌ماند (REV-0661، برای گام 06.7).
- تأیید نهایی (R14) در زمان Gate با شماست.
