VERDICT: PASS
PHASE/STEP: PHASE_03 / 03.4 — Backend/API   COMMIT: a93ae95 (code head; range 666aad2..0ad5ac1, evidence 0ad5ac1)
Reviewer: aleekhan-reviewer (independent, read-only). Advisory until DEC-036 is APPROVED; the employer confirms.

## Reviewer re-runs (this session, work-windows)
| Command | Result |
|---|---|
| `ruff check ..` / `ruff format --check ..` | `All checks passed!` / `456 files already formatted` |
| `mypy .` (backend, strict) | `Success: no issues found in 301 source files` |
| `manage.py makemigrations --check --dry-run` (settings_test) | `No changes detected` |
| `pytest test_phase03_golden_harness.py test_phase03_engine_pure.py` (ALEEKHAN_PRIVATE_DIR set) | `54 passed` |
| `pytest test_api_phase03_contract.py test_api_phase03_flows.py test_phase03_migrations.py ...` | The non-DB contract tests passed. The first DB test raised `OperationalError: connection timeout expired`. No PostgreSQL is reachable from the reviewer session, the same as in the 03.2 and 03.3 reviews. This is not a code fault. |
| `jsonschema.validate(REPORT.json, REPORT_SCHEMA.json)` | VALID (commit a93ae95) |
| privacy: password string, private path, xlsx/xlsm/dxf in the range | 0 / 0 / 0 files. The junit hostname is redacted (`<host>`). |

Committed evidence checked:
- `logs/orchestrator/pytest_full.xml`: `tests=4606 failures=0 errors=0 skipped=5`, timestamp 16:47:10. That is after the code commit a93ae95 at 16:45:59.
  - It contains every test in test_api_phase03_flows by name, including `test_die_code_reissue_after_cancel_only_by_engineering_approver_with_reason`, `test_concurrent_reservations_of_one_die_give_exactly_one_code`, `test_rate_limit_per_principal_on_phase03_endpoints` and `test_record_scope_outside_global_is_404_and_empty_lists`.
  - It also contains the parametrised `[reissueDieCode]` cases (idempotency, If-Match, 404, employee, viewer), `test_cancelled_die_code_comes_back_only_as_the_linked_reissue_row` and `test_0035_reissue_columns_guard_and_reverse`.
- `pytest_full.log`: 4601 passed and 5 skipped, each with a reason.
- `roundtrip.log`: migrations applied through 0035, `schema diff: EMPTY`, `ROUNDTRIP OK`.
- `pytest_golden_phase03.log`: 3 passed. It matches my own run.

## CHECKS
- R01 ✔ The work matches PHASE_03.md:21: permission, rate limit, ETag/If-Match, cursor pagination, request-id, OpenAPI 0.10.0-draft and real tests.
  - Routes cover pages 7–14 and 17 only (phase03/urls.py).
  - The extras are recorded and decided: the REV-0335 re-issue (DEC-008 amendment, DECISION_LOG.csv last row) and the REV-0339/0340 carry-overs.
  - No UI and no importer.
- R02 ✔ No rule is invented.
  - Re-issue is engineering_approver only (0033 matrix: `engineering.die_code.issue` = ENGA). It needs MFA and a mandatory reason, and is never automatic: a plain reserve still refuses with `DIE_CODE_IN_REGISTRY` (flows test :601-609).
  - DEC-063 release lock, DEC-067 at-risk marker and the DEC-008 `RULE_NOT_APPROVED` guard are kept (common.py:39, flows :462-471).
- R03 ✔ Migration 0035:
  - The partial unique constraint keeps one non-cancelled row per code. A trigger refuses any repeat of a code that is not the linked re-issue of a CANCELLED parent with the same code, die and key.
  - `reissue_of` is OneToOne + PROTECT, the new columns are immutable, and there is a CHECK on reason/provenance.
  - Reversible: round trip OK. The documented reverse refusal after use is intended (REPORT.md:37).
  - Weakness: the die-codes list ordering is no longer unique (REV-0341).
- R04 ✔ Writes run inside `idempotent_response`. Engine audit + outbox share that transaction (common.py:48-58).
  - Re-issue: audit `engineering.die_code.reissue` with reason and before-state, plus exactly one outbox `engineering.die_code.reissued` (flows :669-680).
  - Replay returns the same body with `Idempotent-Replayed: true` (:665-666).
  - A concurrent reserve gives exactly one code (:703-720).
  - A parallel re-issue is covered by the product advisory lock, OneToOne `reissue_of` and the partial unique constraint. There is no dedicated race test (REPORT risk 5; P3, acceptable).
- R05 ✔ The engine change is limited to `reissue_die_code` and `_active_rule_and_segment`. The live formula must still give the same code, else `REISSUE_CODE_CHANGED`. The golden replay is unchanged (54 passed, re-run by me). Refusal goldens were updated (phase03_refusals.golden.json +12).
- R06 ✔
  - Contract: every operation is routed with its contract permission (`test_every_phase03_operation_is_routed_with_its_contract_permission`), and the seeded permissions equal the operations and MFA flags.
  - Writes: Idempotency-Key and If-Match are required on every write (parametrised).
  - Record scope: BOLA returns 404 and empty lists (flows :1432-1445).
  - Fields: rule internals are hidden (`prefix_segment`/`rule_spec` absent, flows :557).
  - No HTTP path writes a die-code rule (REV-0334, contract test :241).
  - The OpenAPI diff vs 0.9.1 is documented: CHANGELOG.md:550-556, API_RUNTIME.md §17.
- R07 n/a There is no UI in 03.4.
- R08 ✔
  - MFA step-up is tested on re-issue (`MFA_REQUIRED` 401, flows :621-622).
  - The employee has no access to any PHASE_03 route, and anonymous and no-permission callers are denied on every route (junit).
  - The privacy scan is clean.
  - The rate limit is per principal, with 429 and Retry-After (flows :1421-1429).
- R09 ✔ The API layer has no direct ORM writes (`grep .objects.create|.save(|.update(` in api/phase03 → 0). All writes go through the engineering/toolroom engine services.
- R10 n/a The import, reconcile and staging work belongs to 03.6.
- R11 n/a Performance belongs to 03.7. The scans in SimilarDiesView and DieCountsView are recorded as risk 1 and must be measured in 03.7.
- R12 ✔
  - I reproduced lint, mypy, makemigrations, the pure tests and golden.
  - The DB/API tests are evidenced by the per-test junit, timestamped after the code head, and by the round trip log. I could not re-run them because no DB was reachable.
- R13 ✔ The docs are updated:
  - CHANGELOG.md:550+
  - API_RUNTIME.md:414-419
  - ERROR_CODES.md
  - STATE_TRANSITIONS.md
  - EVENT_CATALOGUE.md, with `SCHEMA_MIGRATION_HEAD` = 0035 (events.py:46)
  - The module docstring is stale (REV-0342).
- R14 n/a This is left to the employer at Gate time.

## Rework/carry-over verification
- REV-0335: CLOSED. Implemented per the DEC-008 amendment and tested end to end (flows :576-700).
- REV-0339: CLOSED. The non-blocking `NEAR_DUPLICATE_DIE_NAME` warning is returned, and the formula sequence is unchanged (flows :494-499).
- REV-0340: CLOSED. casefold is kept, documented (diecode.py:157-161) and pinned (test_phase03_name_key.py:13-17).
- REV-0334: half closed. No HTTP write path exists. The server-side reader and the activation stay with 03.6.
- REV-0336 and REV-0337 → 03.6. REV-0324 → 03.7. All still open.

## ISSUES
- REV-0341 [P2] backend/platform_core/api/phase03/eng_views.py:735 — `DieCodesView` paginates with `ordering=("code",)`.
  - Problem: since 0035, `code` is no longer unique, because a CANCELLED row and its re-issue share a code. This breaks the rule in pagination.py:11 and common.py:92 ("last field must be unique"). PostgreSQL may return the two rows in either order, so a page boundary between them can duplicate or drop a row.
  - Repro: reserve, cancel and re-issue one code, then list `GET /engineering/die-codes?page_size=1` across pages several times.
  - Fix: `ordering=("code", "id")`.
  - Regression test required: a cancelled + re-issued pair is listed with page_size=1 and every id appears exactly once.
- REV-0342 [P3] backend/platform_core/api/phase03/eng_views.py:9-11 — the module docstring still says a cancelled reservation is never re-issued ("REV-0335 pending the employer"). This contradicts `ReissueDieCodeView`.
  - Fix: update the text.
  - No test needed.
- REV-0343 [P3] backend/platform_core/engineering/die_codes.py:632 — `near_duplicate_codes` does not filter by status, so CANCELLED codes are listed in the warning. The warning says «رزرو را لغو کنید» even when the near-duplicate is itself cancelled.
  - Fix: limit it to RESERVED/CONFIRMED (and legacy), or return each row's status in the warning.
  - Regression test required: a cancelled near-duplicate is not reported, or is reported with its status.

No P0/P1 issues. REV-0341 should be fixed together with 03.5 (the page 9 list uses it) or before the Gate.

## EMPLOYER ATTENTION
- بازصدور کد تیغهٔ لغوشده طبق تصمیم شما پیاده شد. فقط «تأییدکنندهٔ مهندسی» با دلیل اجباری و MFA می‌تواند آن را انجام دهد. همان کد قبلی برمی‌گردد و ثبت ممیزی دارد. تأیید نهایی کد بازصدورشده با فرد دیگری است. بررسی کاربری‌اش در UAT گام 03.5 انجام می‌شود.
- اگر قانون کد بعداً عوض شود و کد دیگری بدهد، بازصدور رد می‌شود (`REISSUE_CODE_CHANGED`) و تصمیمش با مهندسی است. فعلاً تصمیم تازه‌ای لازم نیست.
