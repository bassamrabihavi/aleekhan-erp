VERDICT: PASS
PHASE/STEP: PHASE_06 / 06.4 (Backend/API) COMMIT: 5e6b1a5 (rework cycle 1; b0874e6 only fills report sha + status)
REVIEW ROUND: R2 (final). REVIEWER: aleekhan-reviewer (independent, read-only), machine cloud-vm, no ALEEKHAN_PRIVATE_DIR, 2026-12-22

History of this round:
- R2 was first BLOCKED. The reviewer had connected to the Debian `main` cluster: it was down, and once started it requires a password.
- The test server is the separate PG 16 cluster at /tmp/pg/data (trust auth, 127.0.0.1:5432), as the orchestrator explained.
- With that server up, the reviewer re-ran the targeted DB tests itself (below). All passed.

## R1 summary (b82ce5d, VERDICT REWORK)
- REV-0641 [P1]: a group-count replacement (DEC-095 (c) wave) overwrote ledger movements made after the count. The reviewer's probe gave 9 instead of 12.
- REV-0642 [P2]: "group count = truth for received lots and uncounted (lot, place)" was not labelled as an engineering choice pending the employer.
- REV-0643 [P3]: "unlotted opening once for the whole system" was not raised as an employer question.

## Re-run by the reviewer (R2)
Env: `PGHOST=127.0.0.1 PGPORT=5432 PGUSER=postgres ALEEKHAN_ENV=test`, unique `ALEEKHAN_TEST_DB_NAME=test_rev064r2_{a,b,c}`, `--create-db`, venv `.venv`, PG 16. The test DBs were checked after the runs: 0 left.

| Command | Result |
|---|---|
| `ruff check .` + `ruff format --check .` (repo) | All checks passed / 782 files already formatted |
| `mypy platform_core` | Success: no issues found in 485 source files |
| `manage.py makemigrations --check --dry-run` | No changes detected |
| openapi-spec-validator on `docs/api/openapi-draft.yaml` | valid, 0.17.0-draft, 465 paths |
| `pytest -rA test_phase06_engine_races.py` (DB a) | **12 passed**, 94 s. Includes `test_two_replacements_of_one_group_the_second_is_stale`, `test_a_receipt_in_flight_makes_the_replacement_wait_and_then_stale`, `test_a_receipt_waits_for_the_replacement_and_stays` and `test_every_posting_waits_for_the_material_stock_lock_itself` |
| `pytest -rA test_phase06_engine_services.py -k "rev0641 or dec095c"` (DB b) | **12 passed**, 31 deselected, 67 s. Includes `test_rev0641_a_movement_after_the_count_makes_the_wave_stale_writing_nothing[issue/move/receipt/return/reversal]`, `..._without_a_later_movement_the_same_wave_replaces_the_group` and `..._a_receipt_after_the_replacement_stays` |
| `pytest test_phase06_migrations.py::test_0057_reverse_drops_the_count_entry_mark_and_forward_restores_it` + `test_integration_events.py::test_schema_migration_head_is_the_graph_leaf` (DB c) | **2 passed**, 61 s |

Orchestrator log `logs/rw2_orchestrator_db_rerun.log`: 57 passed, exit 0. It records the command on line 1 and every test by name (`-rA`).

Correction to its description: the coordinator's message called the services run the "whole file", but the recorded command passes `-k 'rev0641 or dec095c or race'`, and pytest applies that filter to every file in the run. The counts are consistent with the reviewer's own runs.

## Static review of the rework (diff 1c051a6..5e6b1a5)
- REV-0641 fix, `postings.py`:
  - `submit_count` (l.1173-1186) stores `scope_entry_mark` = the count of ledger entries of the group materials, taken under `lock_materials(group)`. This happens only for `_is_group_wave` (OPENING, scope materials set, no single place).
  - `_replace_group` (l.1631-1637) takes the same lock and refuses `COUNT_STALE` before any write when the mark is NULL or differs.
  - The count is a sound monotonic marker: `warehouse_stock_ledger` is in `APPEND_ONLY` (0052 l.94, BEFORE UPDATE OR DELETE rejected). Count status edges are OPEN>SUBMITTED>APPROVED only (0052 l.310-316), so the mark is written once, at submit. No other code writes `scope_entry_mark` (grep).
- Phantom closure:
  - `StockLedgerEntry.objects.create` has exactly one production call site, `postings.py:390` inside `_post`. `devtools/phase06_factories.py` is test-only.
  - `_post` takes `lock_materials` first (l.378). LotBalance is written only by the ledger trigger (0052 l.546).
  - So a receipt in flight either commits before the wave reads (the count changes, so `COUNT_STALE`) or posts after the wave commits (on top). Both orders are proven by the race tests above.
- Docstring fixed (`postings.py:1610-1629`).
- REV-0642 / REV-0643 are labelled as engineering choices pending the employer in:
  - `gates.py:107-115`;
  - the docstrings `postings.py:1368-1371` and `1409-1412`;
  - the OpenAPI description;
  - REPORT §6a/§7/§8 Q3/Q4;
  - `DECISION_LOG.md:512`.
- Orchestrator extras:
  - `LotGradeRequest.grade_text` max 64 = `GRADE_MAX` (`warehouse/models.py:45`) in both bodies.py and OpenAPI;
  - ERD lot states QUARANTINE/RELEASED/ON_HOLD/REJECTED and hold states ACTIVE/RELEASED/LOT_REJECTED match `models.py:146-150,286-289`.

## CHECKS
- R01 ✔ The diff touches only 06.4 engine/API/contract/docs/tests, plus the 0057 migration that REV-0641 requires, and one DECISION_LOG line written by the orchestrator. No UI. No other phase's code (`git show --stat 5e6b1a5`).
- R02 ✔ No new business rule is presented as decided. COUNT_STALE reuses the existing 06.3 rule (`refusals.py:83`). Q1-Q4 are explicitly PENDING with recommendations (`gates.py:110-115`, REPORT §8).
- R03 ✔ 0057 adds a nullable bigint and a named CHECK that matches the model (`models.py:630-634`). makemigrations is clean. Reverse/forward restores an identical schema (`test_0057_...` passed, DB c). The head pin is the graph leaf (passed, DB c).
- R04 ✔ A movement after the count makes the wave `COUNT_STALE` with nothing written: receipt, issue, return, move and reversal each tested (DB b). A receipt after the replacement stays (12). The race tests cover both orders, and the stock lock alone blocks a posting (DB a, 12 passed).
- R05 ✔ The DEC-016/017/096/097/098/101 gates are unchanged. The DEC-095 PROVISIONAL text only gains the pending-choice labels (`gates.py:107-115`).
- R06 ✔ No route, permission or MFA flag changed (bodies.py has the grade_text length only). Route parity was evidenced in R1 (4585 passed) and is unaffected by this diff.
- R07 n/a Backend step, no UI.
- R08 ✔ No price/cost/salary field was added. Grep of the files changed by 5e6b1a5 for password/secret/home path/source-password env name: only pre-existing CHANGELOG wording about the password feature. Logs carry `~/` paths only.
- R09 ✔ Stock writes still go only through `postings._post` within `unit_of_work`. The stock lock lives in `warehouse/w6common.py`, owned by the warehouse module.
- R10 ✔ Unchanged from R1 (raw cells gated, no price stored, stale banner basis).
- R11 n/a Ops/perf are in 06.7. Note: at most 256 advisory locks per transaction (`w6common.py:153-178`).
- R12 ✔ The reviewer's own targeted runs (26 tests, all passed) match `logs/rw2_orchestrator_db_rerun.log` (57 passed, command and test list recorded).
- R13 ✔ CHANGELOG, `docs/api/API_RUNTIME.md`, the OpenAPI description and the ERD are updated. Head pins moved to 0057 (`engine/events.py:46`, golden catalogue, the phase03/04/05/06 migration tests, the matrix test).
- R14 n/a Left to the employer at Gate time.

## ISSUES
- REV-0641 [P1]: **closed**. Fix verified by the reviewer's re-run (DB a, b).
- REV-0642 [P2]: **closed**. Labelled pending; employer question Q3.
- REV-0643 [P3]: **closed**. Labelled pending; employer question Q4.
- REV-0644 [P3] (raised in this round): **closed**. The `rw1_pytest_*.log` files had no command line, which `logs/rw2_orchestrator_db_rerun.log` now provides. Recommendation for later steps: always put the exact command on line 1 of each log.
- Notes, no issue (to revisit only if the audit chain lock is ever narrowed):
  - `approve_count` checks `COUNT_STALE` before taking the stock lock (REPORT §7).
  - `lock_materials` sorts stripes within one call only.

No P0/P1 remains.

EMPLOYER ATTENTION:
- اشکال مهم REV-0641 اصلاح شد و بازبین با اجرای دوباره تست‌ها آن را تأیید کرد. اگر بعد از شمارش کالایی برسد، خارج شود یا جابه‌جا شود، ثبت شمارش رد می‌شود و هیچ حرکتی پاک نمی‌شود. باید دوباره شمرد.
- چهار سؤال هنوز منتظر شماست. لطفاً یکی‌یکی پرسیده شوند، هر کدام با پیشنهادش:
  - Q1: شمارش موجی فقط گروه کالا باشد؟
  - Q2: افتتاحیه اول در قرنطینه باشد؟
  - Q3: شمارش گروه، لات‌های قبلاً رسیده را هم اصلاح کند؟
  - Q4: افتتاحیه از راهکاران فقط یک بار انجام شود؟
- افتتاحیه از راهکاران هنوز روی داده واقعی قابل استفاده نیست. منتظر تصمیم DEC-016 و اعطای مجوز ثبت افتتاحیه است.
