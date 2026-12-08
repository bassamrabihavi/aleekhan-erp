VERDICT: PASS
PHASE/STEP: PHASE_03 / 03.3 — Domain Engine (rework round 2)   COMMIT: 24746aa (code head; range acb23ba..a329856, evidence a329856)
Reviewer: aleekhan-reviewer (independent, read-only). Advisory until DEC-036 is APPROVED; the employer confirms.
Previous review: REVIEW_R1.md (REWORK: REV-0333 P1, REV-0334..0338).

## Reviewer re-runs (this session, work machine)
| Command | Result |
|---|---|
| `ruff check .` + `ruff format --check .` (repo root, .venv) | `All checks passed!` / `444 files already formatted` |
| `mypy .` (backend, strict) | `Success: no issues found in 291 source files` |
| `manage.py makemigrations --check --dry-run` (settings_test) | `No changes detected` (24746aa only changes a field comment in models.py:857-859) |
| `pytest test_phase03_engine_pure.py test_phase03_golden_harness.py` with ALEEKHAN_PRIVATE_DIR set | `54 passed`; tracker replay line: `checkable 1049, formula_matched 1049, mismatch 0, reproduces_all_checkable true, skipped 12, complete false`, keyed with `engine diecode.excel_name_key` |
| `pytest test_phase03_engine_services.py test_phase03_engine_races.py test_phase03_migrations.py` | 32 ERROR at DB setup: no PostgreSQL reachable from the reviewer session (same as R1 and 03.2). This is not a code fault. The DB claims rest on the committed junit, see below. |
| `jsonschema.validate(REPORT.json, REPORT_SCHEMA.json)` | VALID |
| privacy: `git grep -F "$ALEEKHAN_SRC_PASSWORD" a329856`, `git grep "$ALEEKHAN_PRIVATE_DIR"`, xlsx/xlsm/dxf in `git diff --name-only acb23ba a329856` | 0 / 0 / 0. The junit hostname is redacted (`<host>`). |

Committed evidence checked:
- `logs/orchestrator/pytest_full.xml`:
  - Totals: `tests=3323 failures=0 errors=0 skipped=5`. The timestamp is 2026-12-08T11:11:18, after the code commit 24746aa at 11:10:35.
  - All 9 `test_phase03_engine_races` cases are present by name.
  - The new REV-0333 tests (`test_sequence_name_key_is_excel_text_no_folding[...]` x5, `..._case_insensitive_and_refuses_blank_or_too_long`) are present.
  - `pytest_full.log` reports 3318 passed and 5 skipped, each with a reason.
- `logs/orchestrator/pytest_golden_phase03.log` (11:11) matches my own run exactly.
- `logs/orchestrator/roundtrip.log` (10:40) predates 24746aa. It is still valid because 24746aa makes no schema change (re-checked with makemigrations above).

## Rework verification
- REV-0333 [P1] CLOSED.
  - One key is used everywhere: `diecode.excel_name_key` (diecode.py:151-160), via `name_key` (:164-172), which the issue uses (die_codes.py:362).
  - `replay` has no `key_fn` and uses the same key (diecode.py:280-298). `record_golden_run` calls that replay (die_codes.py:196).
  - The harness test-only key is removed. The harness now asserts on the engine replay itself (test_phase03_golden_harness.py:217-218, :243, :278).
  - `rule_spec` is v3 with `name_key: EXCEL_TEXT_CASEFOLD`, and v1/v2 specs are refused (test_phase03_engine_pure.py:211-222).
  - Regression tests:
    - ي/ی, ك/ک, extra space, trailing space and ZWNJ each give a new first occurrence (pure.py:224-241).
    - A DB issue with a double space gets sequence 03 (services.py:369-392).
  - Real data: 1049/1049 reproduced with the engine key, re-run by me.
  - Name truncation to 200 characters is replaced by an explicit refusal (diecode.py:170-171), so two names are never merged.
  - `normalise_name` remains only for display and candidate/link suggestion. It is applied symmetrically on both sides (candidates.py:256-258, tracker_rules.py:114-123) and never drives a code.
- REV-0338 [P3] CLOSED. The per-test junit is committed (see above).
- REV-0334, REV-0336, REV-0337 deferred to 03.4/03.6 (REPORT.md:46). They are tracked and still open, and must be closed in those steps.
- REV-0335 is still an open employer question (REPORT.md:47). The current behaviour is refusal, which is safe: no code is guessed or duplicated.

## CHECKS
- R01 ✔ Scope is unchanged since R1: engine, tests, docs and migration 0034. No API or UI. The 24746aa diff touches only diecode.py, a models.py comment, tests and docs.
- R02 ✔
  - The DEC-008 engine now follows the live formula's comparison semantics, as DECISION_LOG requires. REV-0333 is closed, and real data reproduces 1049/1049 with the engine key.
  - Open decisions are refused, not guessed (DEC-065/066/067/009 refusals as in R1).
  - The REV-0335 behaviour is a refusal pending the employer's answer, not an invented rule.
- R03 ✔ Migration 0034 is reversible, and the round trip schema diff is empty (roundtrip.log). 24746aa adds no migration (`No changes detected`). The race tests pass by name in pytest_full.xml.
- R04 ✔ Audit and outbox are unchanged. The golden run records counts only (die_codes.py:196-205). Idempotent issue and receipts are as in R1.
- R05 ✔ Pure and property tests for the key, the DB reuse test with a near-duplicate name, and the golden harness asserting the engine's own result are all present.
- R06 n/a No API in 03.3. Service-level `authorize` and SoD are unchanged (die_codes.py:184, :216-218).
- R07 n/a There is no UI in this step.
- R08 ✔ No secrets, private paths or raw files are in the range. Golden logs hold only counts and hashes. The junit host is redacted.
- R09 ✔ Unchanged from R1. The REV-0337 interim direct projection write is still tracked for 03.6.
- R10 n/a The importer and reconcile belong to 03.6.
- R11 n/a Perf and ops belong to 03.7.
- R12 ✔ lint, mypy, makemigrations, pure tests and golden were reproduced by me. The DB tests are evidenced by the per-test junit, timestamped after the code head. I could not re-run them locally because no DB was reachable.
- R13 ✔ CHANGELOG.md:509-511, STATE_TRANSITIONS.md:584-586, ERROR_CODES.md:156 (reuse key semantics) are updated. REPORT.md:27/44 now correctly attributes 1049/1049 to the engine key.
- R14 n/a This is left to the employer at Gate time.

## ISSUES
- REV-0339 [P3] backend/platform_core/engineering/die_codes.py:362 (issue path)
  - Problem: names that differ only in ي/ی, ك/ک, ZWNJ or a stray space now silently get a new sequence. This is correct per the formula, but a typing slip in the die name produces a second code for the same physical die without any hint. R1 suggested keeping the normalised key as a warning, and this was not done.
  - Fix: in 03.4/03.5, return a non-blocking `NEAR_DUPLICATE_DIE_NAME` warning when another register row of the same product and material has an equal `normalise_name` but a different `excel_name_key`. Show it on the issue screen. This must not change the sequence.
  - Regression test required: issuing for "تیغه  اول" when "تیغه اول" exists returns the warning and still the formula sequence.
- REV-0340 [P3] backend/platform_core/engineering/diecode.py:160
  - Problem: `str.casefold()` folds more than Excel's case-insensitive compare (for example ß→ss and some ligatures), so `excel_name_key` is not exactly Excel for such characters. There is no impact on the observed Persian data (1049/1049).
  - Fix: use `.lower()`, or document the deviation next to REPORT risk 4 (COUNTIFS edge cases).
  - Regression test required: a pure test pinning the chosen behaviour for "ß"/"SS".

Carried, still open (not re-raised):
- REV-0334 → 03.4/03.6. The golden run must come from the server-side reader, with a hash and row-count check.
- REV-0335: employer question.
- REV-0336 → 03.6.
- REV-0337 → 03.6.
- REV-0322: owner cells question.
- REV-0324 → 03.7.

## EMPLOYER ATTENTION
- قانون کد تیغه اکنون دقیقاً مثل فرمول اکسل فعلی کار می‌کند و هر ۱۰۴۹ کد فرمولی جدول پیگیری را بازتولید می‌کند. پس اگر نام یک تیغه حتی با «ي/ی» یا یک فاصلهٔ اضافه فرق کند، کد جدید می‌گیرد. پیشنهاد: هنگام صدور، سیستم فقط هشدار «نام مشابه» نشان دهد (REV-0339).
- سؤال باز (REV-0335): اگر کد رزروشدهٔ یک تیغه لغو شود، برای همان تیغه چه شود؟ همان کد دوباره استفاده شود، شمارهٔ بعدی داده شود، یا مهندسی با ثبت دلیل تصمیم بگیرد؟ تا تصمیم شما، صدور دوباره رد می‌شود.
- فعال‌سازی قانون کد هنوز ممکن نیست. ۱۲ ردیف فرمولی نوع محصول (T) ندارند و جدول «نوع محصول → T» باید از مهندسی برسد.
