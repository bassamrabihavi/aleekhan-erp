VERDICT: PASS
PHASE/STEP: PHASE_06 / 06.2 (Database) COMMIT: ba9fbb5 (rework 1; 09bb429 only fills report sha + status)
REVIEW ROUND: R2 (after rework cycle 1). REVIEWER: aleekhan-reviewer (independent, read-only), machine cloud-vm, no ALEEKHAN_PRIVATE_DIR, 2026-12-22

## R1 summary (commit 3d3ef04, VERDICT REWORK)
- REV-0611 [P1] a GAP-allocated RECEIPT entry could still be reversed (GAP stayed lowered / closable); TOCTOU in the allocation guard ("not reversed" check before the lot lock).
- REV-0612 [P2] DB guards pinning a recommended option of OPEN decisions (DEC-016 etc.) not recorded as PROVISIONAL.
- REV-0613 [P3] REPORT §6 said "nothing PROVISIONAL", contradicting DECISION_LOG.

## R2 re-run by the reviewer (targeted, not taken from the report)
| Command | Result |
|---|---|
| R1 probe `/tmp/rev062/probe/test_probe_rev062.py` (copied temporarily into tests, removed afterwards) | now FAILS as intended: `IntegrityError ck_warehouse_stock_ledger_reversal_allocated_receipt: RECEIPT_ALLOCATED_TO_GAP` at the reversal; GAP cannot be closed through a reversed receipt |
| `pytest --create-db` probe + `test_phase06_schema.py` `test_phase06_db_races.py` `test_phase06_migrations.py` `test_phase06_matrix.py` (PG 16, fresh `test_rev062r2_*` DB) | 1 failed (the probe, expected) / 46 passed in 204 s |
| `ruff check .` / `ruff format --check .` / `mypy .` (backend) | All checks passed / 464 files already formatted / Success, 464 files |
| `manage.py makemigrations --check --dry-run` | No changes detected |
| fresh DB `migrate` -> `pg_dump -s` A -> `migrate platform_core 0050` (0 `phase06%` functions) -> `migrate` -> dump B | diff = only the 2 random `\restrict` token lines of pg_dump; schema identical; `RECEIPT_ALLOCATED_TO_GAP` present at head |
| Mutation evidence `logs/19_mutation_rev0611.log` (implementer) | old guard: 3 new tests fail; lock-after-check mutant: reversal-first race fails; fixed: 3 pass - consistent with my code reading |

## CHECKS
- R01 ✔ rework diff touches only `0052_phase06_db_guards.py` (2 functions), two phase06 test files, docs/report/logs and one DECISION_LOG entry (`git show --stat ba9fbb5`); no engine/API/UI.
- R02 ✔ no new business rule: reversal of an allocated receipt is *refused* (safe blocked behaviour), GAP re-open left to DEC-098 (0052 l.33-37, l.723-727); PROVISIONAL guards listed in DECISION_LOG.md l.489-495, REPORT §6 items 3-7, PHASE_06_DISCOVERY.md §4.1.
- R03 ✔ PK/FK/CHECK/guards unchanged except the fix; migrate up / 0050 / up re-run with identical schema; makemigrations clean.
- R04 ✔ REV-0611 closed: REVERSAL locks the lot `FOR UPDATE` before reading the original (0052 l.678-685) and refuses a RECEIPT with any allocation (l.723-727); allocation guard locks the entry's lot `FOR UPDATE` before the "not reversed" EXISTS (l.872-882). Lock order gap->lot (allocation) vs lot->balances (reversal) has no cycle; allocation table is APPEND_ONLY (0052 l.95) so the refusal cannot be bypassed by deleting allocations. Both race orders tested (`test_phase06_db_races.py::test_rev0611_*`, passed).
- R05 n/a engine is 06.3.
- R06 n/a API is 06.4; matrix unchanged in rework (`test_phase06_matrix.py` passed).
- R07 n/a no UI in 06.2.
- R08 ✔ no privilege change in the rework; roles_check log `17_roles_check_rw1.log` passed=279 failed=0 (R1 reviewer re-run gave the same on the unchanged grants); diff grep for password/e-mail/private paths: only roles_check check names and "NOLOGIN, no password".
- R09 ✔ guards still write only `warehouse_*` tables; read-only use of the lot/ledger/allocation tables of the same module.
- R10 ✔ (DB part) unchanged since R1 (snapshot/raw-cell guards; `test_wh01_*`, `test_wh05_*` passed).
- R11 ✔ rollback unchanged; down/up re-run above; REPORT §8 still valid.
- R12 ✔ every claimed rework result reproduced above (except full `db_roundtrip.sh` and roles_check, not re-run in R2 because the rework changes neither; logs 17/18 present).
- R13 ✔ REV-0612/0613 closed: REPORT §6 now lists the PROVISIONAL items aligned with DECISION_LOG; ERD §11, CHANGELOG, discovery §4.1 updated in ba9fbb5.
- R14 n/a left to the employer at Gate time.

## ISSUES
- none P0/P1/P2 open.
- REV-0614 [P3] backend/platform_core/migrations/0052_phase06_db_guards.py — the rework edits an already pushed migration in place (3d3ef04 is on `origin/claude/project-thread-gezt1z`, not on main, no tag). Any DB that applied the R1 version of 0052 (dev/test DB of either machine) keeps the old `phase06_ledger_post` / `phase06_gap_allocation_guard`. Repro: `git branch -a --contains 3d3ef04`. Expected fix: none in code if no persistent DB applied it; otherwise re-create those DBs (or `migrate platform_core 0051 && migrate`) before 06.3 work; confirm in the 06.3 brief. Regression test: none.

## Notes
- The lock design relies on READ COMMITTED (REPORT §7 states it); 06.3 must not run these paths under REPEATABLE READ/SERIALIZABLE without retry.
- Golden tests not applicable to a DB-only step and no private dir on this machine (not faked).

EMPLOYER ATTENTION:
- اشکال REV-0611 رفع شد: رسیدی که به یک کسری (GAP) تخصیص یافته دیگر قابل برگشت نیست، پس کسری با رسید اشتباه بسته نمی‌شود. اینکه بعداً برگشت مجاز شود و کسری دوباره باز شود، تصمیم شماست (DEC-098، باز).
- چند قاعدهٔ پایگاه داده که گزینهٔ پیشنهادی تصمیم‌های باز را اجرا می‌کنند (مثل DEC-016: «فایل قدیمی‌تر راهکاران پذیرفته نمی‌شود» و «تأییدکننده غیر از بارگذار») موقت ثبت شده‌اند و در بستهٔ Gate فاز ۶ برای تأیید شما می‌آیند.
