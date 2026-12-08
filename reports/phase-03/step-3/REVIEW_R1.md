VERDICT: REWORK
PHASE/STEP: PHASE_03 / 03.3 — Domain Engine   COMMIT: d33fb26 (code head; step range acb23ba..94b4de2, evidence 94b4de2)
Reviewer: aleekhan-reviewer (independent, read-only). Advisory until DEC-036 is APPROVED; the employer confirms.

## Reviewer re-runs (this session, machine work-windows)
| Command | Result |
|---|---|
| `ruff check .` + `ruff format --check .` (repo root, .venv) | `All checks passed!` / `443 files already formatted` |
| `mypy .` (backend, strict) | `Success: no issues found in 291 source files` |
| `jsonschema.validate(REPORT.json, handoff/04_AGENT_WORKFLOW/REPORT_SCHEMA.json)` | VALID |
| `pytest test_phase03_engine_pure.py test_phase03_engine_services.py test_phase03_engine_races.py test_phase03_migrations.py` | 44 passed (pure/property); 32 DB tests ERROR: `psycopg ConnectionTimeout` (no PostgreSQL reachable from the reviewer sandbox, same as the 03.2 review). Not a code fault, but the DB-backed claims rest on committed logs only. |
| `pytest --collect-only` (whole backend) | `3316/3327 tests collected (11 deselected)` = 3311 passed + 5 skipped in `logs/orchestrator/pytest_full.log`; the 9 REV-0323 race tests are collected. |
| privacy: `git grep -F "$ALEEKHAN_SRC_PASSWORD" 94b4de2` | 0 files; no .xlsx/.dxf/private path in the diff |

Committed evidence checked:
- `logs/orchestrator/pytest_full.log`: 3311 passed, 5 skipped with reasons. The run ended about 10:20, after the last code commit d33fb26 (10:00:10). There is no junit XML, so per-test results (for example the race tests) are not visible: REV-0338.
- `logs/orchestrator/roundtrip.log`: up, zero, up; `schema diff: EMPTY (17740 lines compared)`; `ROUNDTRIP OK`; `schema_diff.txt` is 0 bytes. 0034 is a reversible CHECK widening (0034_phase03_engine_numbers.py:36-38).
- `logs/orchestrator/pytest_golden_phase03.log`: 3 passed, counts and hashes only. The DEC-008 replay shows `excel_key` matched 1049/1049 checkable, but **`normalised_key_info` matched 1036/1049 with 13 mismatches**, and `complete: false` for both: REV-0333.

## CHECKS
- R01 ✔ The step contains only engine code, tests, docs and one numbering migration, with no API routing and no UI. Release is locked (packages.py:331-341, DEC-063). Deferred items are listed in REPORT.md:30-31.
- R02 ✘ Open decisions are refused, not guessed:
  - DEC-065: tools.py:184-188.
  - DEC-066: dxf.py:488-494.
  - DEC-067: changes.py:74-76.
  - DEC-009 dismiss: cliches.py:273-277.

  But the DEC-008 engine does not follow the approved rule on real data. DECISION_LOG.md:339-340 requires reproduction of "every formula-built code". The engine's own key reproduces only 1036/1049: REV-0333. Two rules were also introduced without a decision. A cancelled code permanently blocks its die (REV-0335). A 2-row synthetic golden run is enough to activate the rule (REV-0334).
- R03 ✔ Migration 0034 is reversible, and the round trip shows an empty diff. Concurrency is handled as follows:
  - Receipts lock the request row (toolroom/services.py:174) and sum the existing receipts against the requested quantity (:185-194).
  - Die-code issue takes a per-product advisory lock (die_codes.py:270-275, :326) and re-checks idempotency under the lock (:327-332).
  - Race tests exist (test_phase03_engine_races.py, 9 cases, real threads on separate connections). Their pass result is evidenced only by the aggregate log.
- R04 ✔ Writes go through `unit_of_work` with `record(...)` (audit + outbox). The event catalogue grew 97 → 179 and its golden file is updated. Receipts are idempotent (services.py:162-180) and die-code issue is idempotent (die_codes.py:316-332). Receipts never double count: quarantined copies are excluded from `received_quantity` (:238-242).
- R05 ✘ Unit, property and golden tests are present. However, the golden assertion is made with a test-only key (`_excel_text`, test_phase03_golden_harness.py:145-151, :253, :296), not with the key the engine issues with (die_codes.py:362 → `normalise_name`): REV-0333. The DXF golden checks determinism and counts only, not "expected rows" (the Gate wording, PHASE_03.md:36). This is acceptable for 03.3 but must be closed before the Gate.
- R06 n/a No API in 03.3 (03.4). At service level, every action calls `authorize(...)` first. MFA is tested (test_mfa_is_required_for_approvals), and so are SoD between confirmer and issuer and between activator and maker (die_codes.py:221, :438).
- R07 n/a There is no UI in this step.
- R08 ✔ No secrets or raw private data are in the diff. The golden output is counts and SHA-256 only. Legacy XLSM/VBA files are not opened. SAST/SCA belong to 03.7. ezdxf 1.4.5 is pinned in the lock file.
- R09 ✔ (with REV-0337) Toolroom changes request status only along the edges listed in STATE_TRANSITIONS §6.8 (lines 526-527). It also refreshes `engineering_tool_location_projection` directly in its own transaction (services.py:120-124). This is a documented interim until the 03.6 consumer exists.
- R10 n/a The importer and reconcile belong to 03.6. The golden harness reads private sources read-only, in memory.
- R11 n/a Perf and ops belong to 03.7.
- R12 ✘ The DB tests could not be reproduced by the reviewer (no DB). The orchestrator log has no per-test artifact (REV-0338). The headline golden number is not the engine's own result (REV-0333).
- R13 ✔ ERROR_CODES, EVENT_CATALOGUE, STATE_TRANSITIONS §6.12, ERD, DATA_TABLE and CHANGELOG are updated. One caveat: REPORT.md:27 presents "1049/1049" without the 1036/1049 of the engine key.
- R14 n/a This is left to the employer at Gate time.

## ISSUES
- REV-0333 [P1] backend/platform_core/engineering/die_codes.py:196,362; engineering/diecode.py:146,262; tests/test_phase03_golden_harness.py:253-254,296; REPORT.md:27
  - Problem: the engine issues and records the golden run with `normalise_name`. That function maps Arabic ي/ك to Persian, turns ZWNJ into a space, collapses whitespace and casefolds. On the real tracker that key reproduces only 1036 of the 1049 checkable formula codes (13 mismatches, logged indexes 1653, 1685, 1686, 2433-2444). The 1049/1049 that the test asserts and the report presents comes from `_excel_text`, a key used only in the test (casefold only) that the engine never uses.
  - Consequences:
    - (a) The engine proposes different sequences or reuse than the approved live formula (DEC-008 B) for names that differ only in these characters.
    - (b) `record_golden_run` on the real tracker would store matched != total, so the rule can never be activated.
    - (c) The evidence claim is misattributed.
  - Repro: `logs/orchestrator/pytest_golden_phase03.log`, field `normalised_key_info`.
  - Expected fix:
    - Use one occurrence key for issue, `record_golden_run` and the harness assertion. The Excel-equivalent key keeps DEC-008 B. Keep the normalised key only as a near-duplicate warning, or obtain an explicit employer decision to deviate from the formula.
    - Correct REPORT.md/REPORT.json.
  - Regression test required:
    - The golden harness asserts with the engine's own key function.
    - A pure test with two names that differ only by ي/ی, ZWNJ or a double space shows the same sequence as the formula.
- REV-0334 [P2] engineering/die_codes.py:175-205,223; tests/test_phase03_engine_services.py:333-339
  - Problem: `record_golden_run` accepts any caller-supplied rows, and the only activation guard is `golden_matched == golden_total > 0`. A 2-row synthetic list activates a rule (the test does exactly this). Nothing binds the run to the tracker file (`source_workbook_sha256` is stored but not compared), and nothing checks that the run covered every formula row. The DEC-008 activation condition can therefore be met with invented evidence.
  - Fix: in 03.4/03.6, the golden run must be produced only by the server-side tracker reader. Store the hash of the file read and its formula-row count, and refuse activation when the hash differs from `source_workbook_sha256`. The service must not be exposed with client rows.
  - Regression test required: activation refused for a run whose source hash or formula-row count does not match.
- REV-0335 [P2] engineering/die_codes.py:377-384 (with `_used` :278-300 counting CANCELLED rows)
  - Problem: after `cancel_die_code`, re-issuing a code for the same die (same product, material and name) is always refused with `DIE_CODE_IN_REGISTRY`. ERROR_CODES.md:156 says "an engineer decides", but no action exists for that decision, so the die can never get a code unless it is renamed. This is an undecided business consequence: the live formula would simply repeat the code.
  - Fix: surface this to the employer as a short question, then implement the answer: re-use the cancelled code, issue the next sequence, or provide an explicit override action with a reason and audit.
  - Regression test required: cancel → re-issue follows the decided behaviour.
- REV-0336 [P3] engineering/die_codes.py:292
  - Problem: the register order is `created_at, id`. `created_at` is `db_default=Now()`, which is the transaction time, and `id` is a random UUID, so all rows imported in one transaction lose their sheet order. First-occurrence counting with mixed legacy and formula semantics depends on order (see REPORT risk 3).
  - Fix: in 03.6, store the source row order (and the formula/static flag) on imported codes and order by it.
  - Regression test required: import of rows in one transaction keeps their register order.
- REV-0337 [P3] backend/platform_core/toolroom/services.py:120-124
  - Problem: toolroom writes the engineering-owned read model `engineering_tool_location_projection` directly. The ERD says it is fed by toolroom outbox events (ERD.md:465).
  - Fix: switch to the outbox consumer in 03.6 and remove the direct write.
  - Regression test required: the projection is rebuilt only from events (idempotent by event_id).
- REV-0338 [P3] reports/phase-03/step-3/logs/orchestrator/pytest_full.log
  - Problem: the log is a dot-only summary with no junit XML (03.2 had `pytest.xml`). The REV-0323 race tests and the other DB tests cannot be traced to a recorded pass by name, and the reviewer sandbox cannot reach PostgreSQL.
  - Fix: re-run with `--junitxml=logs/orchestrator/pytest.xml` (or `-rA` for the PHASE_03 files) and commit the file.
  - Regression test: none.

Carried items still open (not re-raised): REV-0322 (owner cells question), REV-0324 (roles_check.sh → 03.7). REV-0323 is addressed by test_phase03_engine_races.py; its pass is pending per-test evidence (REV-0338).

## EMPLOYER ATTENTION
- قانون کد تیغه (DEC-008): موتور برای مقایسهٔ نام تیغه‌ها «ي/ی»، «ك/ک»، نیم‌فاصله و فاصلهٔ اضافه را یکی می‌کند، اما فرمول اکسل این کار را نمی‌کند. به همین دلیل ۱۳ کد واقعی جدول پیگیری با موتور بازتولید نمی‌شود. پیش‌فرض: موتور دقیقاً مثل فرمول فعلی رفتار کند. اگر یکسان‌سازی نام‌ها را می‌خواهید، این تغییر قانون است و تصمیم شما لازم است.
- اگر کد رزروشدهٔ یک تیغه لغو شود، الان دیگر هیچ‌وقت برای همان تیغه کد صادر نمی‌شود. باید تعیین کنید چه شود: همان کد دوباره استفاده شود، شمارهٔ بعدی داده شود، یا مهندسی با ثبت دلیل تصمیم بگیرد.
- فعال‌سازی قانون کد هنوز ممکن نیست. ۱۲ ردیف فرمولی جدول نوع محصول (T) ندارند و جدول «نوع محصول → T» باید از مهندسی برسد.
