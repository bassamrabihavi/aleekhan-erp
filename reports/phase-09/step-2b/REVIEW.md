VERDICT: PASS

PHASE/STEP: PHASE_09 / 09.2 part B (work-ahead, database only), round 2 COMMIT: becc236 (diff against 0f3b373)
SCOPE: advisory. Not a phase start, not a PASS of the whole step 09.2, not a Gate acceptance.
No P0 or P1 is open. One P2 (REV-0977) is open: close it before the engine of part B is built.

# Round 2

Reviewer's own runs (own databases, dropped afterwards):
- delivery, stock, part A schema and shared schema: 190 passed (95 + 95, as reported). PHASE_09 migrations, part A races, engine services and races, events: 173 passed (7 + 166, as reported).
- ruff, format, mypy (688 files), `makemigrations --check`: clean.
- All first-round reproductions again, plus new ones (below), outside the repository.
- Stress: 8 runs with one serial (6 connections, 25 random steps each) and 3 runs with two serials of one order in crossed line order (6 connections, 16 steps). Balances, picks, drawn quantity,
  shipped goods and closeout computed again from the rows: no difference. No deadlock (round 1: 2 in 11 runs).
- Read, not repeated: `roles_check.sh` (452 passed, 0 failed), `db_roundtrip.sh`, the mutation log.

| Issue of round 1 | Result | Evidence (own reproduction) |
|---|---|---|
| REV-0970 [P1] | CLOSED | The later entry is refused by `ck_fg_stock_ledger_within_return`; the return is then counted normally |
| REV-0971 [P2] | CLOSED | The count of 10 with 6 received is refused. Reject, receive 4, count again: 10 are then counted back after a customer return and after a wrong grade |
| REV-0972 [P2] | CLOSED | Delivery against departure: both succeed. Two serials in crossed order: no deadlock |
| REV-0973 [P2] | CLOSED | "3 pieces of a release of which 1 left" is refused at REINSPECTED. Rest: REV-0978 |
| REV-0974 [P3] | CLOSED | 2001, yesterday, before the match and the future are refused; a false cause with a foreign person is refused. The day rule itself: REV-0979 |
| REV-0975 [P3] | PARTLY | Closed for a receipt of ours; not for the second booking of a returned receipt: REV-0977 |
| REV-0976 [P3] | CLOSED | Both discrepancies stand side by side, both OPEN |

What the changes could have broken:
- Removed `ck_dispatch_return_last_receipt`: sound. A surplus only restores, so goods here plus goods shipped never exceed the receipts that stand. Tried with a shortage of 4, 2 shipped, one receipt sent back,
  the shortage found again: the last receipt is still refused (`ck_dispatch_return_goods_in_stock`).
- Lock order: every command takes all order lines of the shipment in one order; the draw trigger does nothing after the departure. The engine of part A locks order lines sorted before it writes lines
  (`dispatch/services/shipments.py`, `_write_lines`). Raw line INSERTs in another order still deadlock, so a new command must do the same (notes §28 say so).
- Count rule: a piece found in another place is accepted only after its shortage is posted, as notes §27 say.

CHECKS:
- R01 ✔ Only the seven issues; no route, permission or seed (`git diff --stat 0f3b373 becc236`).
- R02 ✔ with REV-0979: the day rule is a chosen reading and stands as open question 4 in notes §28.
- R03 ✔ 7 migration tests re-run: reverse and forward restore the schema and the old function texts.
- R04 ✔ The stress runs and the reproductions above. Audit and outbox belong to the engine (not built).
- R05 ✔ Unchanged; an order without a known grade ships nothing.
- R06 n/a No API.
- R07 n/a No UI.
- R08 ✔ Log 16: 452 passed; log 11: secret scan 0 findings.
- R09 ✔ The guards write only `dispatch_*` and `fg_*`.
- R10 n/a No import.
- R11 ✔ The reverse is refused while a row exists (test re-run).
- R12 ✔ Counts reproduced; the mutation claim has a log now (08_mutation.log), survivors named with reasons.
- R13 ✔ Notes §27 and §28 follow the code, except the sentence named in REV-0977.
- R14 n/a Left to the employer at the Gate.

ISSUES:
- REV-0977 [P2] backend/platform_core/migrations/0907_phase09_delivery_guards.py:390 (`ck_dispatch_pick_receipt_stands`) — The rule joins `fg_receipt`, so it does not see the second booking of a returned receipt (its id is
  the id of the outcome, there is no `fg_receipt` row).
  Repro (done, committed): receipt sent back, counted, released again, closed; Production takes that second booking back alone; 4 pieces are picked and leave; QC withdraws the new release. Result: release WITHDRAWN,
  goods shipped under it, 6 left in stock. The notes say that nothing of such a release is picked or leaves.
  Why not P1: it needs a reversal by Production alone, for which no command exists. Expected fix: look at `production_fg_receipt` by `qc_release_id`: reversed and no `dispatch_return` names its receipt id.
  Regression test required: yes.
- REV-0978 [P3] 0907:633 and notes §28 — Two ends without a way out, both failing closed. (a) QC decides more pieces under a release than left: the return stays in quarantine for ever, because the decision of PHASE_08 stands
  (named in the notes; PHASE_08 is asked). (b) Not named: a wrong grade is counted 9 of 10, later the tenth piece is found. It cannot be counted in (`ck_fg_stock_ledger_surplus_restores`) nor received (receivable is 0,
  entered is 10). (b) was refused before the rework too. Expected fix: keep (a) open until PHASE_08 answers, add (b) to the notes. Regression test required: with the solution.
- REV-0979 [P3] 0907:474 (`ck_dispatch_shipment_departure_time`) — The contract has the field `left_at` (`ShipmentDispatchRequest`), but the database accepts only today. A lorry that leaves at 23:50 and is entered at 00:10 can be
  recorded only with a false time. This is stricter than round 1 asked. It fails closed and is written down as open question 4. Expected fix: ask the employer before the engine is built, then follow the answer in rule
  and contract text. Regression test required: yes, with the answer.

EMPLOYER ATTENTION:
- این PASS مشورتی و فقط برای بخش پایگاه داده است؛ شروع رسمی فاز ۹ نیست و فعلاً چیزی برای تست شما وجود ندارد.
- یک پرسش (فوری نیست): اگر خروج کامیون همان روز ثبت نشد (مثلاً خروج ۲۳:۵۰ و ثبت ۰۰:۱۰)، ثبت با ساعت واقعی مجاز باشد؟ پیشنهاد: بله، با نام ثبت‌کننده و دلیل. الان سیستم آن را نمی‌پذیرد.

# Round 1 (0f3b373): REWORK

VERDICT: REWORK

PHASE/STEP: PHASE_09 / 09.2 part B (work-ahead, database only) COMMIT: 0f3b373 (B1 17402bc, B2 0f3b373), diff against e862084
SCOPE: advisory. Not a phase start, not a PASS of the whole step 09.2, not a Gate acceptance.
One P1 is open (REV-0970). Its fix is small. The main path holds: 3 of 10 then 7 of 10, one departure per pick, holds, limits, closing and re-opening.

Reviewer's own runs (own databases, dropped afterwards):
- delivery, stock, part A schema and shared schema tests: 176 passed (82 + 94, as reported).
- PHASE_09 and PHASE_08 migrations (reverse and forward), part A races, engine services, engine races, rules, integration events: 213 passed.
- ruff, format, mypy (688 files), `makemigrations --check`: clean.
- Not repeated: `roles_check.sh` and `db_roundtrip.sh` (read from logs 06, 07), the API tests of log 04, the mutation runs of the implementer (no log, so not evidenced).
- Probes outside the repository: 11 stress runs, each 6 connections with 25 random steps (match, pick, departure, cancel, reopen, return, count, answer, loss, move, hold). After each run
  the balance, `picked_qty`, `drawn_qty`, shipped goods and closeout were computed again from the rows: no difference in any run. Two runs had a deadlock (REV-0972).

CHECKS:
- R01 ✔ Only database, models, builders, tests, grants and notes; no route, permission or seed (`git diff --stat e862084 0f3b373`).
- R02 ✔ Readings are listed as readings (notes §27, §28); the open question on correcting a result is marked as open, the database refuses it.
- R03 ✘ REV-0970, REV-0972. Reverse and forward: see the runs above.
- R04 ✘ REV-0970: goods leave the ledger without a counterpart. Audit and outbox belong to the engine (not built).
- R05 ✔ Grade, permit, hold and document are proved again at the departure (0907 `phase09_prove_goods`); an order without a known grade ships nothing.
- R06 n/a No API.
- R07 n/a No UI.
- R08 ✔ Log 06: 452 passed, 0 failed; no DELETE on 8 tables, no UPDATE or DELETE on 3 append-only tables, no SECURITY DEFINER. Secret scan 0 findings (log 01).
- R09 ✔ The guards write only `dispatch_*` and `fg_*`; tables of other phases are read and locked.
- R10 n/a No import.
- R11 ✔ The reverse is refused while a row exists (`test_phase09_migrations.py`).
- R12 ✔ for the test counts above. The mutation claim has no log.
- R13 ✔ with gaps: REV-0971, REV-0972 and REV-0975 are not in the notes.
- R14 n/a Left to the employer at the Gate.

ISSUES:
- REV-0970 [P1] backend/platform_core/migrations/0907_phase09_delivery_guards.py:845 (`phase09_unproven_ledger_kind_closed`, RECEIPT_RETURN) and :1066 (`phase09_check_return`) — More
  goods than the return names can leave the stock, in a later transaction. The sum is compared only when a row of `dispatch_return` changes; an INSERT into the ledger alone starts no check.
  The unique rule is per place, so another place is free.
  Repro (done, committed): release of 10; receipts of 6 (place a) and 4 (place b); the receipt of 4 is sent back; later one more RECEIPT_RETURN entry of 4 for the same return from the other place, by
  the same person, is accepted. Stock is 2 instead of 6. After that the count of the return is refused for ever (`ck_dispatch_return_taken_out`). The ledger is append-only, so nothing can repair it.
  No engine writes this today, but the rule "in the same transaction, all of them" is exactly what this step claims to prove.
  Expected fix: under the lock of the return, refuse an entry when the sum of its RECEIPT_RETURN entries would exceed `qty` (or a deferred check on the ledger).
  Regression test required: yes, with a real commit between the two entries.
- REV-0971 [P2] 0904_phase09_fg_stock_guards.py:385 (COUNT_IN) with 0907 `phase09_return_guard` — Goods booked in by a count can be shipped or sent back, but not all of them can be counted back.
  PHASE_08 knows only the 6 received pieces (`phase08_returnable`).
  Repro (done, only normal commands): release of 10, received 6, count finds 10, approved. (a) Ship 10, the customer returns 10: the count of 10 is refused
  (`ck_quality_return_reinspection_counted`), and a receipt of the other 4 is refused too (`ck_fg_receipt_within_release`). (b) Hold, wrong grade: 10 leave the stock, the count of 10 is refused. Such a
  return cannot be cancelled, so 4 real pieces stay outside the books.
  Expected fix: settle it with PHASE_08 and Production (for example: a surplus within the release is booked as a receipt, open question 2 of notes §27). Until then refuse the surplus or refuse sending back more
  than can be counted, and write it down. Regression test required: yes, both paths.
- REV-0972 [P2] 0901_phase09_dispatch_core_guards.py:487, :515 (`phase09_shipment_draw`) with 0907:1122 — Two ordinary commands deadlock although both keep the order of notes §28. The draw
  trigger runs at every change of state, also for CUSTOMER_RECEIVED, RETURN_PENDING and RECONCILED, and locks the document line. The closeout and the commit check then lock the order line. A pick or
  departure takes them the other way round.
  Repro (done, every time): session 1 records the customer's answer for shipment 1 up to its commit; session 2 records the departure of shipment 2 (same serial, same document): `deadlock detected`. No sum is wrong.
  By reading, not reproduced: the commit check sorts by `serial_id`, the departure by the id of the order line; with two serials in both shipments this can deadlock too.
  Expected fix: no draw after the departure (nothing changes there; the count of a wrong departure has its own trigger), one sort key for order lines, or the order line first in §28.
  Regression test required: yes, delivery against departure.
- REV-0973 [P2] 0907:1097 (`ck_dispatch_return_requested`) and :588 — For a line that left under several releases only the names of the releases are checked, not the quantity of each.
  Repro (done): 3 pieces left under release A, 1 under B; a return of 3 is decided as "3 of B" and closed. PHASE_08 cannot see this (it knows shipped pieces only under a permit); the ledger here can.
  Effect: origin and grade history are wrong, and B gets less room for its later returns.
  Expected fix: at REINSPECTED or CLOSED, per release: decided pieces of all returns of the line ≤ pieces dispatched under it. Regression test required: yes.
- REV-0974 [P3] 0907 `phase09_unproven_state_closed` (`ck_dispatch_shipment_departure_facts`) and :975 — Accepted: a departure dated 2001, long before its pick and document match; a CLOSE with the cause
  RETURN_CANCELLED and an unrelated `triggered_by` at a departure. Expected fix: `dispatched_at` not before `document_matched_at` (if a later entry of an earlier departure is wanted, ask the
  employer); write in the notes that cause and person of a closeout are the engine's duty. Regression test required: yes for the date.
- REV-0975 [P3] docs/discovery/PHASE_09_INTEGRATION_NOTES.md §27 "Not provable" — Only the booking without our row is named, not the reversal without our return. Repro (done): Production takes the receipt back
  alone; QC then withdraws the release; 10 pieces stay in our balance and can never move or be sent back. A pick is refused, so it fails closed. Expected fix: name it, and ask PHASE_07 for a guard or a
  reconciliation check. Regression test required: no.
- REV-0976 [P3] `uq_fg_receipt_discrepancy_one_open` — A short count of a wrong grade is refused while the discrepancy of a short receipt of the same release is OPEN. It works after the manager resolves the first one.
  Repro (done): received 6 of 10 as final, hold, sent back, counted 5. Expected fix: a line in notes §28 and a reason in the engine. Regression test required: no.

For the coordinator: the numbers REV-0970 and REV-0971 are also used in `reports/phase-07/step-2/REVIEW.md`; name the phase when you cite them.

EMPLOYER ATTENTION:
- این نتیجه مشورتی است و شروع رسمی فاز ۹ نیست. فعلاً چیزی برای تست شما وجود ندارد.
- یک اشکال مهم در محافظ‌های پایگاه داده پیدا شد (خروج کالا بیش از مقدار برگشت). اصلاح آن فنی است و تصمیمی از شما نمی‌خواهد.
- یک پرسش برای بعد: اگر در شمارش انبار محصول، کالای بیشتری از رسیدها پیدا شد (در حد آزادشده کیفیت)، به‌عنوان رسید ثبت شود؟ پیشنهاد: بله.
