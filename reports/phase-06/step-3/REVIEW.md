VERDICT: PASS
PHASE/STEP: PHASE_06 / 06.3 (Domain Engine) COMMIT: 3afb13d (rework cycle 1; 4095e67 only fills report sha + status)
REVIEW ROUND: R2. REVIEWER: aleekhan-reviewer (independent, read-only), machine cloud-vm, no ALEEKHAN_PRIVATE_DIR, 2026-12-22

## R1 summary (on b309221, VERDICT REWORK)
- REV-0631 [P1] grade recording, raw-cell display, GAP close ran ungated; opening/reserve gated only by DEC-015/017.
- REV-0632 [P2] receipt (and move/return) replay fingerprint incomplete (same key + other lot_no replayed).
- REV-0633 [P2] DEC-095..106 mislabelled "DEC-068 default" although never asked.
- REV-0634 [P2] same-date snapshot refused and freshness UNKNOWN, both deviating from DEC-016 (c) wording.
- REV-0635 [P3] negative offset/limit on raw cells reached a queryset slice.

## R2 resolution of R1 issues (verified in the diff and by tests)
| Issue | Status | Evidence |
|---|---|---|
| REV-0631 | fixed | `warehouse/gates.py` OPERATION_GATES: `postOpeningBalance` (DEC-015, DEC-095), `reserveSeparation` (+DEC-097, DEC-096), new `setLotGrade` DEC-096, `closeGapCase`/`cancelGapCase` DEC-098, `listRawCells` DEC-101; calls right after `authorize` in `holds.py:208`, `gaps.py:210,236`, `phase06_import.py:604`. All 16 gated operations have exactly one `require_operation` call in non-test code (grep). Tests `test_r1_every_packet_blocked_operation_is_refused_by_its_own_decision_writing_nothing` (incl. my R1 probe: grade not written), `test_r1_opening_only_dec015_does_not_open_the_unasked_dec095_096_097_rules`, `test_r1_packet_and_contract_pending_p0_decisions_are_all_gated` passed |
| REV-0632 | fixed | `postings.py` `guard_replay` now compares a full canonical request per scope (`receipt_doc`/`receipt_line_doc` incl. lot_no, lot_kind, expiry, owner, nominal/usable, tag, supply order line, received_at UTC, external_ref, note; `move_doc` by lot; `return_doc`; `reversal_doc`; `opening_doc`; `issue_doc`) rebuilt from stored rows (`stored_doc`). Tests `test_r1_receipt_replay_with_any_other_field_is_a_payload_mismatch` (11 field changes + extra line -> 422, nothing written, same instant in another TZ replays) and `test_r1_move_return_reversal_issue_replays_compare_every_field` passed |
| REV-0633 | fixed | `gates.py` docstring + `PROVISIONAL_LABEL` "recommended option implemented behind its closed gate; not yet asked", `DECISION_STATE`; REPORT §6 relabelled; DECISION_LOG.md l.498 records "DEC-095..DEC-106 not yet asked" |
| REV-0634 | fixed (option (c) followed literally, as R1 allowed) | migration `0055_phase06_snapshot_same_as_of.py` (function body only, `as_of >` / `>=`, reverse = frozen 0052 body); `snapshots.py` flags `SAME_AS_OF` in audit `after.flags`, `snapshot_flags()`, banner; freshness uses the seeded 24 h `TECHNICAL_DEFAULT` of 0006 with `threshold_basis`/`threshold_configured=false`/`blocked_by_decisions=["DEC-016"]`; accounting still gated by DEC-016. Both sub-questions moved into DEC-016 (REPORT §6 Q3, DECISION_LOG l.498) |
| REV-0635 | fixed | `phase06_import.py:605-608` offset >= 0, 1 <= limit <= 100, bool/str refused -> 400 VALIDATION_FAILED; test at `test_phase06_engine_services.py:807-816` |

## Re-run by the reviewer (not taken from the report)
Env: `PGHOST=127.0.0.1 PGPORT=5432 PGUSER=postgres ALEEKHAN_ENV=test`, unique `ALEEKHAN_TEST_DB_NAME=test_rev063_r2*`, `--create-db`, venv `.venv`, PG 16.
| Command | Result |
|---|---|
| `ruff check .` + `ruff format --check .` (repo) | All checks passed / 769 files already formatted |
| `mypy platform_core` | Success: no issues found in 474 source files |
| `manage.py makemigrations --check --dry-run` | No changes detected |
| pytest engine pure + services + races + integration_events + redaction_persian + log_redaction + engine_rules_state (DB r2c) | 252 passed in 160 s, exit 0 |
| pytest phase06_migrations (reverse to 0050 and forward to 0055 head) + phase06_matrix + api_contract_planned_phase06 (DB r2d) | 24 passed in 177 s, exit 0 |
| pytest phase06_schema + phase06_db_races (DB r2e) | 35 passed in 147 s, exit 0 |
| pytest phase05_migrations (head pin 0055) (DB r2f) | 5 passed in 433 s, exit 0 |
| phase03/04 migration tests | not re-run by me (29 min); the diff only moves the head pin 0054 -> 0055; implementer log `logs/13_r1_pytest_phase03_05_migrations_head.log` 19 passed. My first combined run was killed by my own 1500 s timeout (not a failure) |
| Diff grep for passwords / e-mails / private paths / workbook names | none; `git status` clean after the review |

## CHECKS
- R01 ✔ diff limited to the five REV fixes (`git show --stat 3afb13d`, 33 files: warehouse/integration engine, one function-only migration, tests, docs, report/logs); no API view, no UI, no `handoff/` edit, status changed via 4095e67 only.
- R02 ✔ every operation the DEC-094 packet lists as blocked is now gated by its own OPEN decision (`gates.py:49-69`); registry stays empty, so nothing runs un-asked; labels no longer claim a default (REV-0633). DEC-016 (c) is implemented only behind the DEC-016 gate.
- R03 ✔ 0055 changes only the `phase06_snapshot_guard()` body, reversible (verbatim 0052 reverse SQL), migrations reverse/forward test passed (r2d); makemigrations clean.
- R04 ✔ idempotency now full-payload per scope under the existing advisory lock (`postings.guard_replay`), mismatches 422 and write nothing (tests assert `counts() == before`); race tests passed (r2c).
- R05 ✔ refusal golden regenerated (62 reasons + 9 gates, `tests/golden/phase06_refusals.golden.json`); per-decision closed-registry tests.
- R06 ✔ `authorize()` still first, then the gate, then input validation (`holds.py:207-208`, `gaps.py:209-210`, `phase06_import.py:603-604`).
- R07 n/a no UI in 06.3.
- R08 ✔ raw cells (formula text) now behind permission AND DEC-101 gate; no new event fields with qty/code/name/price (`test_no_phase06_event_payload_carries_a_quantity_code_name_or_price` passed); no PII in diff/logs.
- R09 ✔ writes only warehouse_*/integration phase06 tables; nothing to Rahkaran.
- R10 ✔ same-date export flagged not refused, older refused (DB + engine agree, `snapshots.py:214-220`, 0055); freshness basis labelled.
- R11 n/a perf/ops is 06.7.
- R12 ✔ reproduced: 316 tests passed on my runs; private golden tests correctly reported as not run.
- R13 ✔ `docs/engine/ERROR_CODES.md`, `docs/integration/EVENT_CATALOGUE.md`, `CHANGELOG.md` updated; REPORT "Rework cycle 1" section matches the diff.
- R14 n/a left to the employer at Gate time.

## ISSUES (no P0/P1 open)
- REV-0636 [P3] `backend/platform_core/warehouse/gates.py` `DECISION_STATE["DEC-015"] = "ASKED_PENDING"` and REPORT §6 table "asked ... pending" — DECISION_LOG.md l.497 records DEC-015 PROVISIONAL (DEC-068 default) at 12:31 UTC, before commit 3afb13d (12:34). The gate staying closed is the safe side (log says it opens in 06.4 with contract alignment), but the state text is stale. Expected fix: in 06.4 set DEC-015 to PROVISIONAL when its registry line is opened. Regression test: the 06.4 gate-opening test asserts the state label.
- REV-0637 [P3] `backend/platform_core/tests/test_phase06_engine_services.py:1214-1260` — the receipt mismatch test changes 11 fields but not `owner_kind` / `owner_customer_id` / `supply_order_id` / `supply_order_line_id`, which `receipt_doc` does compare. Expected fix: add those cases (06.4 or next touch). Regression test: same key + other owner / supply order line -> 422.

## EMPLOYER ATTENTION
- گام ۰۶.۳ پس از اصلاح قبول شد (نظر مشورتی بازبین). ثبت گرید، نمایش سلول‌های خام، بستن GAP، موجودی افتتاحیه و رزرو هر کدام تا تصمیم خودش قفل است.
- در DEC-016 باید دو نکته را تعیین کنید: فایل دوم راهکاران با همان تاریخ پذیرفته شود و فقط علامت بخورد (الان همین ساخته شده)، یا رد شود؟ تا وقتی حد قدمت را نداده‌اید، ۲۴ ساعت پیش‌فرض فنی با برچسب نمایش داده شود (الان همین ساخته شده)؟ حد واقعی چند ساعت است؟
- DEC-095 تا DEC-106 هنوز از شما پرسیده نشده‌اند و باید یکی‌یکی پرسیده شوند.
