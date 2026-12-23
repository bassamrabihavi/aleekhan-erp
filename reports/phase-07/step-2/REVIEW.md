VERDICT: REWORK
PHASE/STEP: PHASE_07 / 07.2 part A (Database, no warehouse links; work ahead, phase NOT started) COMMIT: 3b38bf9 + 5267ec3 (HEAD)
REVIEW ROUND: R1. REVIEWER: aleekhan-reviewer (independent, no code edited), machine cloud-vm, PostgreSQL 16, no ALEEKHAN_PRIVATE_DIR, 2026-12-23
SCOPE: counting rules of `route.py` / `book.py` are left to the 07.3 reviewer. Part B (tables with warehouse links) is not judged.

One P1 stands in the way: an approval for two lines also lets a third, unapproved line run. The rest of the guard work held up under direct SQL, races and load.

## Re-run by the reviewer (HEAD exported to a separate folder, own databases, all dropped afterwards)
| Command | Result |
|---|---|
| `pytest` `test_phase07_guards.py` `test_phase07_guards_flows.py` | 41 passed |
| `pytest` `test_phase07_db_races.py` `_schema.py` `_matrix.py` `test_schema.py` | 28 passed |
| `pytest test_phase07_migrations.py` | 2 passed |
| `pytest test_phase07_db_equivalence.py` (default seeds) | 64 passed |
| `pytest` PHASE_01-05 `_schema`, `test_phase03_step7_privacy`, `test_phase06_matrix`, `test_api_phase02_integration_access` | 234 passed |
| `ruff check` / `ruff format --check` / `mypy` / `makemigrations --check` | passed / 524 formatted / 524 files, no issues / no changes |
| `backend/scripts/db_roundtrip.sh` | ROUNDTRIP OK, schema diff empty (46108 lines); after 0057: 0 tables, 0 functions, 0 DEC-112 permissions |
| `ops/db/roles_check.sh` | passed=341 failed=0 |
| Renumber trial 0700-0703 -> 0058-0061 by ERD section 1, then PHASE_07 schema / migrations / matrix, PHASE_06 migrations and the event catalogue test | 39 passed |
| Own probes: 24 direct writes against the guards, 13 more as the runtime role, 4 two-session runs | results below |

Not re-run: the 94 switched-off rules, the 400-seed equivalence, PHASE_03-05 migration tests, PHASE_06 engine (logs present, read only).

## Load (missing in the report; measured here)
`pgbench`, one OUTPUT of 1 unit per transaction (posting + ledger entry + all deferred checks) as the runtime role. 4 CPUs shared with other test runs, `fsync=off`, so a real disk adds its commit time. Route of 30 operations unless stated.

| Case | Average latency | Postings per second |
|---|---|---|
| no triggers (baseline) | 0.6 ms | 1770 |
| 1 session, 8 operations | 3.4 ms | 295 |
| 1 session, 30 operations | 3.5 ms | 287 |
| 8 sessions, 40 orders | 6.5 ms | 1237 |
| 8 sessions, one order | 25 ms | 320 |
| 40 sessions, one order | 157 ms | 254 |
| 1 session, one order with over 9 000 entries | 3.1 ms | 324 |

Cost does not grow with the ledger or visibly with the route. The order lock is no practical limit: one order takes about 250-320 postings per second. The factory's real volume is unknown, so this is capacity, not a pass against a target. Only OUTPUT was measured; split, merge and closing were not.

## CHECKS
- R01 ✔ tables, guards, rights and tests of 07.2 only; no service, API or UI (`git show --stat 3b38bf9 5267ec3`). Warehouse tables left to part B as agreed.
- R02 ✘ no station, reason, device, limit or number is seeded (0702 `forward` is empty; factories are marked SYNTHETIC). But the approval of DEC-114 (a) is applied more widely than it was given: REV-0961, REV-0962.
- R03 ✘ keys, checks, up / down and rollback guard proven above; one foreign key without a usable index: REV-0969.
- R04 ✘ balance, ceiling, edge, receipts, reversal, posting key, append-only and frozen route all refused my direct writes. Open: REV-0961 to REV-0967.
- R05 n/a engine is 07.3.
- R06 n/a no API. `uq_production_posting_key`, `opening_key`, `receipt_id`, `reversal_id`, `device_event_id` are unique; same-key race passed.
- R07 n/a no UI.
- R08 ✔ matrix v7.0 equals discovery section 9: 44 permissions, 33 granted, 11 withheld, nothing for `owner_admin`, nobody assigned (`test_phase07_matrix.py`, read and re-run). The runtime role completes real postings and cannot write balances, delete history, create temporary tables or switch triggers off. Classification gap: REV-0970.
- R09 ✔ guards write only `production_*`; engineering, resource and maintenance stops are only read.
- R10 n/a no source import.
- R11 ✔ load above; rollback refused with data (`test_phase07_migrations.py`). Offline check slows with history: REV-0969.
- R12 ✔ every result I repeated matches the report. No full CI by DEC-083.
- R13 ✘ ERD section 5 states P07-INV-07 as enforced, and section 6 does not list the gaps of REV-0962 to REV-0966; REV-0968, REV-0971.
- R14 n/a left to the employer at Gate time.

Earlier phases: changes to their tests only move the newest migration and the role versions to 7.0; no assertion was removed without a replacement.

## ISSUES
- REV-0961 [P1] backend/platform_core/migrations/0701_phase07_db_guards.py, `phase07_operation_guard`, block "P07-INV-07" — the guard only asks whether the NEW line is in an APPROVED split. It does not ask whether the line already working is in the same split. An approval for lines B and C therefore lets B run beside A, and then C as well: three lines on an approval for two. This is a Gate condition ("two lines with permission") and the ERD says the database enforces it. No direct SQL trick is needed, `assignBatchLine` would do it.
  Repro: `Shop(6,2,2,2)`; "cut" of batch 0 on line A; APPROVED split with shares B and C for "cut"; set "cut" of batch 1 to B, then of batch 2 to C. Both are ACCEPTED.
  Expected fix: every other live line of that operation and the new line are shares of one APPROVED request that names the operation.
  Regression test required: yes (B+C approved while A runs; two separate approvals A+B and B+C; the approved pair still passes).
- REV-0962 [P2] same file, `phase07_line_split_deferred` and `phase07_operation_guard` — the approved quantity per line has no effect. Shares of 999 + 999 on an order of 4 were ACCEPTED, and nothing compares a share with the batches put on that line.
  Expected fix: refuse shares above the order quantity and batches above the share of their line, or list it in ERD section 6 as a duty of the service. Regression test required: yes, if enforced.
- REV-0963 [P2] same file, `phase07_activity_guard` — an activity can stand at a station of another line than its operation. With the operation on line A, work at a station of B was ACCEPTED. With no line set, two batches ran the same operation at stations of A and B without any approval. The work itself therefore bypasses P07-INV-07.
  Expected fix: a started activity with a station needs the line of its operation, and that line must be set. Regression test required: yes.
- REV-0964 [P2] backend/platform_core/production/models.py, `OfflineEvent`, `OfflineConflict` — ACCEPTED: an OUTPUT event APPLIED without a posting (the terminal is told "saved", no quantity exists); two events naming one posting; an OUTPUT conflict APPLIED without posting or quantity, by the person who recorded it. This touches the Gate condition "offline safe" and P07-INV-14. Not reachable while DEC-018 is open.
  Expected fix: OUTPUT / SCRAP that is APPLIED has a posting; one posting belongs to one event; the same for the conflict; the resolver is not the author. Regression test required: yes.
- REV-0965 [P2] same file, `ActivityParticipant`; 0701 `phase07_participant_guard` — person-time can be counted twice. ACCEPTED: the same person at 0-2 h and 1-3 h in one activity; person-time until hour 9 in an activity closed at hour 1.
  Expected fix: no overlapping stretches of one person inside one activity; no end after the activity's end. Overlap between two activities stays a flag, as designed. Regression test required: yes.
- REV-0966 [P3] 0701 `phase07_batch_guard`, `phase07_ledger_post` — ACCEPTED: a batch CANCELLED while work on it is RUNNING; an OUTPUT that names a CLOSED activity. Expected fix: refuse, or list in ERD section 6. Regression test required: if enforced.
- REV-0967 [P3] 0701 `phase07_link_deferred` — conservation of a split is judged only at the link. After `SET CONSTRAINTS ALL IMMEDIATE` behind the link, a lone SPLIT_OUT was ACCEPTED and 2 of 4 good units vanished (P07-INV-06). Needs direct SQL; the normal write order is safe. Expected fix: repeat the check for SPLIT_* / MERGE_* entries in `phase07_ledger_deferred`. Regression test required: yes.
- REV-0968 [P3] docs/db/PHASE_07_ERD.md section 4 — "the row triggers lock the batch after the order" is not true for an UPDATE of a batch: PostgreSQL locks the row before the trigger runs. A batch status change without a prior order lock against a posting gave `deadlock detected`; with the order locked first (as `production/locks.py` demands) both passed. No data is damaged. Expected fix: say that commands without a posting (route decision, line, status) must lock the order first. Regression test required: with the 07.4 services.
- REV-0969 [P3] backend/platform_core/production/models.py, `OfflineEvent.Meta.indexes` — `device` is the only PHASE_07 foreign key without a full index; the unique key is partial (`APPLIED`), and `phase07_offline_guard` cannot use it. With 300 000 events each insert read the whole table (25-45 ms, growing), while holding the device lock. Expected fix: index on (`device`, `device_seq`). Regression test required: foreign-key index test must not count partial indexes.
- REV-0970 [P3] docs/db/PHASE_07_ERD.md, 0703 `SENSITIVITY` — only `production.performance.read` is marked S3, "working times of a person". The same raw times are in `production_activity_participant` (read by `production.activity.read`), and presence in `production_shift_presence` (the planned API calls it S3). Neither is classified, and the read-only role sees both. Expected fix: classify these columns in the ERD and state who may read them in 07.4 (with DEC-120). Regression test required: none now.
- REV-0971 [P3] docs/db/PHASE_07_ERD.md section 1, reports/phase-07/step-2/REPORT.md — 0700 and 0701 were edited in place after 3b38bf9, and the later renumbering also changes applied names. The plan does not say that databases which applied 0700-0703 must be recreated or rolled back to 0057 first. The report header still says "section 12: not committed yet"; it is 5267ec3. Expected fix: one line each. Regression test required: none.

## Notes
- The guards rely on READ COMMITTED, as in PHASE_06.
- "Same transaction" is judged by the PostgreSQL transaction number. After a restore into a new server these numbers start again, so for old postings this is a weaker second net.

EMPLOYER ATTENTION:
- یک اشکال مهم پیدا شد: اگر کار هم‌زمان روی دو خط تأیید شود، خط سومی هم می‌تواند بدون تأیید همان کار را انجام دهد. باید پیش از ادامه اصلاح شود. تصمیمی از شما لازم نیست.
- اجازهٔ کار روی دو خط (DEC-114) و تولید جایگزین ضایعات (DEC-115) هنوز موقت است و پیش از Gate تأیید شما را می‌خواهد.
- این بخش هنوز صفحه‌ای برای آزمایش شما ندارد.
