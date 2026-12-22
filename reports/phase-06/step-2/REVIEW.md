VERDICT: REWORK
PHASE/STEP: PHASE_06 / 06.2 (Database) COMMIT: 3d3ef04 (4e05dfd only fills report sha + status)
REVIEWER: aleekhan-reviewer (independent, read-only), machine cloud-vm, no ALEEKHAN_PRIVATE_DIR, 2026-12-22

## Re-run by the reviewer (not taken from the report)
| Command | Result |
|---|---|
| `ruff check .` + `ruff format --check .` (backend) | All checks passed; 464 files already formatted |
| `mypy .` (backend) | Success: no issues found in 464 source files |
| `manage.py makemigrations --check --dry-run` | No changes detected |
| `pytest --create-db test_phase06_schema.py test_phase06_db_races.py test_phase06_migrations.py test_phase06_matrix.py` (PG 16, fresh `test_` DB) | 43 passed in 217 s |
| `manage.py migrate platform_core 0050` then `migrate` on that DB, `pg_dump -s` before/after | 0054..0051 unapplied OK; 0 PHASE_06 tables, 0 `phase06_%` functions at 0050; re-apply OK; schema diff 0 lines (25 770 lines compared) |
| `ops/db/roles_check.sh` (throw-away DB) | passed=279 failed=0 |
| Probe (reviewer-only test file outside the repo, transactional, synthetic factories) | see REV-0611: GAP closed through a reversed receipt |

Not re-run (DEC-083 / brief): full suite (implementer log `04_pytest_related.log` shows 4614 passed), `db_roundtrip.sh` (my own 0050 round trip above covers the PHASE_06 part), golden tests (no private dir; correctly reported as not run).

## CHECKS
- R01 ✔ scope = 06.2 DB layer only: 27 tables (0051), guards/view (0052), empty rollback guard (0053), matrix v6.0 (0054, DEC-094 APPROVED a, DECISION_LOG.md l.485); no engine/API/UI code; 0051 alters no existing table (only AddField is `importprofile.current_revision`, 0051 l.4102).
- R02 ✔ (with REV-0612) DEC-094 approved; other P0 decisions stay OPEN; engineering choices recorded PROVISIONAL in DECISION_LOG.md l.487; but some DB guards already pin an option of an OPEN decision (REV-0612).
- R03 ✘ PK/FK/UNIQUE/CHECK/index, names and migrate up/down are fine (re-run above, `test_phase06_schema.py` 24 passed, races 8 passed); the WH-04 guard has a hole (REV-0611).
- R04 ✘ stock ledger locking is sound (lot FOR SHARE -> reservation/line FOR UPDATE -> balances FOR UPDATE ordered by location, 0052 l.665-775; 8 race tests pass); GAP allocation vs. receipt reversal is not atomic/consistent (REV-0611). Audit/outbox tables reused unchanged; PHASE_06 event types are 06.3 (report §7) - acceptable for a DB step.
- R05 n/a engine is 06.3.
- R06 n/a for API (06.4); matrix side: 37 permissions, 130 grants, 0 assignments, BA => MFA + SoD, verified by `test_phase06_matrix.py` (8 passed) and roles_check probes.
- R07 n/a no UI in 06.2.
- R08 ✔ app role: no DELETE on 19 tables, no UPDATE/DELETE on 8 append-only tables, no trigger disable, permission flags not updatable (roles_check re-run 279/0); no secrets/PII/private paths in the diff (grep of `git show 3d3ef04` for password/home/email patterns: only test-check names, NOLOGIN roles).
- R09 ✔ new tables only under `warehouse_*`, `supply_*` (supply module), `integration_*`; guards only read `identity_serial`, `engineering_technical_package`, `material_item`, `platform_import_batch`; no write to another owner's table (0052 grep: ALTER only for constraint renames of PHASE06_TABLES).
- R10 ✔ (DB part) raw cells with formula text, insert only while batch RECEIVED/STAGED, append-only (`phase06_source_cell_guard`, `test_wh05_*` passed); snapshot only from `rahkaran_excel`, one per batch, one ACCOUNTED per source (partial UNIQUE `uq_warehouse_source_snapshot_one_current`).
- R11 ✔ (DB part) reverse of 0053/0054 refused while PHASE_06 data / v6.0 role holders exist (`test_phase06_migrations.py`, `test_phase06_matrix.py` passed); rollback instructions in REPORT §8.
- R12 ✔ every claimed DB result reproduced by the reviewer (table above); logs present under `reports/phase-06/step-2/logs/`.
- R13 ✔ `docs/db/ERD.md` §11, `CHANGELOG.md` 06.2, `docs/security/PERMISSION_MATRIX_DRAFT.md` §14 updated in the commit; minor inconsistency REV-0613.
- R14 n/a left to the employer at Gate time.

## ISSUES
- REV-0611 [P1] backend/platform_core/migrations/0052_phase06_db_guards.py l.699-712 (`phase06_ledger_post`, REVERSAL branch) and l.841-879 (`phase06_gap_allocation_guard`) — a RECEIPT ledger entry that is already allocated to a GAP can still be reversed, and the GAP keeps the lowered `qty_open` (it never rises again). Result: a GAP is closed by a receipt that was declared wrong = the "fake physical receipt" WH-04 (P0) forbids, and INV-06-07 / the guard's own rule "allocation names a not reversed RECEIPT" (l.857) only holds at allocation time. Second path: the "not reversed" EXISTS check (l.857) runs before the lot `FOR UPDATE` (l.862), so a concurrent uncommitted reversal is not seen (TOCTOU) even though both later serialise on the lot row. Repro (reviewer probe, synthetic factories, transactional): GAP qty 6 -> `received_lot("6")` -> `allocate(gap, entry, "6")` -> `post("REVERSAL", lt, "6", from_location=where, reverses_entry=entry)` succeeds -> `qty_open = 0` -> `UPDATE ... state='CLOSED'` succeeds. Expected fix (no new business rule): the DB refuses a REVERSAL of a RECEIPT entry that has any `warehouse_gap_receipt_allocation` row (e.g. `ck_warehouse_stock_ledger_reversal_allocated_receipt`), taking the same lot lock as the allocation guard; and the allocation guard locks the lot (or the receipt entry) BEFORE checking "not reversed". Whether an allocated receipt may be reversed with the GAP re-opened is a business choice (DEC-098 / N6-5) and must not be invented here. Regression tests required: single-session test in `test_phase06_schema.py` (reversal of an allocated receipt refused, GAP unchanged) and a race test in `test_phase06_db_races.py` (reversal vs. allocation of the same receipt entry: the second waits and is refused).
- REV-0612 [P2] 0052 l.882-918 (`phase06_snapshot_guard`, l.904 and l.910) — `SNAPSHOT_OLDER_THAN_CURRENT` (never account an older export) and "accounted by someone other than the uploader" are hard DB rules while DEC-016 is OPEN; option (b) of the packet (`control/decisions/DEC-094_PHASE06_PACKET.md` l.61, "the last imported file always wins") contradicts the first, option (a) ("accepted automatically") is only compatible if a system actor accounts it. The report says "nothing is PROVISIONAL from this step" (REPORT.md §6). Expected fix: list these two guards (and the other guards that follow a recommended option of an OPEN decision, e.g. cycle-count approver != counter, lot initial state) explicitly as PROVISIONAL engineering choices in DECISION_LOG and the PHASE_06 Gate packet, with "reverse = new migration" if the employer picks another option. Regression test: none beyond existing `test_wh01_*`; doc change only.
- REV-0613 [P3] reports/phase-06/step-2/REPORT.md §6 vs control/decisions/DECISION_LOG.md l.487 — the report says nothing from 06.2 is PROVISIONAL, the log records the WITHHELD grants and QA BA+SoD as PROVISIONAL (confirm at Gate). Expected fix: align the report (§6/§7) with the log. No test.

## Notes (not issues)
- WITHHELD grants (5 permissions, 0054 l.166-175) deviate from the 0049 pattern but are the stricter, reversible choice and are recorded; fine for the Gate packet.
- `makemigrations --check` prints a RuntimeWarning about the missing dev DB; harmless.
- Reviewer used PGUSER=postgres; the first test attempt without it failed on connection (environment, not code).

EMPLOYER ATTENTION:
- یک اشکال داده‌ای پیدا شد (REV-0611): اگر رسیدی که یک کسری (GAP) را بسته، بعداً برگشت (Reversal) بخورد، کسری همچنان بسته می‌ماند. اصلاح فنی: برگشت چنین رسیدی رد شود. اینکه «آیا رسیدِ تخصیص‌یافته اجازهٔ برگشت دارد و کسری دوباره باز شود؟» تصمیم شماست (DEC-098) و فعلاً حدس زده نمی‌شود.
- سیاست اعتبار خروجی راهکاران (DEC-016) هنوز باز است؛ پایگاه داده الان «فایل قدیمی‌تر پذیرفته نمی‌شود» و «تأییدکننده غیر از بارگذار است» را اجرا می‌کند. این باید به‌عنوان موقت در بستهٔ Gate بیاید.
