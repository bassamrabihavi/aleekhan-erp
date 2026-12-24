VERDICT: PASS (advisory; work-ahead, PHASE_09 is not formally started, DEC-036 open)
PHASE/STEP: PHASE_09 / 09.3 part B   COMMIT: ab140dd4 + dc310d4e (base ab524e8e), report 4db8a656
REVIEWED: 2026-12-24, detached worktree at 4db8a656, databases test_p09_mc0 / mc1. Findings REV-1901 to 1906: 2 x P2, 4 x P3, no P0/P1.

CONDITION: REV-1901 has to be closed before any migration seeds `dispatch.shipment.pick` or `.dispatch`.

## CHECKS
"Own" = run by the reviewer in the worktree. "Log" = read, not repeated.

- R01 ✔ Diff holds the engine of stock, dispatch and returns, guards in 0906/0907, their tests, contract fragment and page 27 type guard. No HTTP route, no permission (`test_nobody_holds_these_permissions_in_the_product`, own). One PHASE_08 test was adapted to the connected port (`test_phase08_product_engine_returns.py:178`): still refused, still nothing written.
- R02 ✔ with REV-1901, 1902, 1903. Quantities follow DEC-020, 107, 125 to 130; DEC-155 and N9-15 are marked PROVISIONAL.
- R03 ✔ 0906/0907 edited in place (temporary numbers, unreleased). Migrations up/down: 7 passed (log 17). `makemigrations --check`: no changes (own).
- R04 ✔ `commands.run`: chain lock, claim, work, audit, event and answer in one transaction. Own random run: 28 seeds, 2,150 commands, 1,065 of them accepted (plan, pick, departure, delivery, correction, all return paths, moves, counts, holds). After every command: ledger = balance, DISPATCH = shipped lines, 0 <= picked <= on hand, outstanding >= 0, closing row = quantities. No violation, and no engine error other than a named refusal (the only raw errors came from the test builder of a QC hold, called twice).
- R05 ✔ with REV-1901. Grade fails closed: unknown required grade, no departure (`phase09_grade_allowed`, 0907). Golden gate story passes (own).
- R06 ✔ Contract fragment tests pass (own). Permission first, then scope, then If-Match; the same key replays, other arguments 422. HTTP is 09.4.
- R07 n/a No UI step. The changed type guard: `phase09.test.tsx` 20 passed, `tsc` clean (own; the report had no log).
- R08 ✔ Receiver name: stored as first letters and `***`; not found in audit, outbox or idempotency rows (own probe). Shown only by `getShipment` to holders of confirm or correct (`reads.py`, `get_shipment`). Secret scan 0 findings (log 01, 12).
- R09 ✔ No direct write to tables of PHASE_07/08; all calls in `partners.py`, checked by `test_no_partner_table_is_written_here` (own). The trigger on `production_fg_receipt` is named in the report as agreed with PHASE_07.
- R10 n/a No import in this step.
- R11 n/a Performance of the summary reads is not measured (notes section 29); due before the pilot.
- R12 ✔ Own: 249 passed (delivery engine, stock engine, part A services); 209 passed and the 2 named errors (pure, contract, events, schema, PHASE_08 returns, delivery races); ruff, format, mypy of `dispatch`: clean. The other race files and delivery/stock schema: logs 14 and 15.
- R13 ✔ Notes 28 to 30, discovery 7.5 and the fragment are updated. CHANGELOG and EVENT_CATALOGUE are deferred to the merge and named as such.
- R14 n/a Left to the employer.

## WHAT WAS PROBED BEYOND THE TESTS
- Concurrency, with the chain lock and with row locks alone: correction against a departure, a new plan against a correction, count of a return against a correction (both orders), approved stock count against a pick, retiring a quarantine place against a count, count of a wrong departure against a delivery. One consistent result each time; the loser gets a named refusal.
- Partial quantities, repeated messages, QC hold before the pick and before the departure: right in the gate story and its races.

## STATEMENTS OF THE REPORT
- **107 PHASE_07 failures: confirmed.** Own run of the six named files: 107 failed, 116 passed, 2 errors. The failures I could trace come from `ck_dispatch_return_follows_reversal` or are follow-ups of it (another message expected, step counters). The control run without the trigger is only the implementer's. The guard is right: without it goods vanish from Production's book with no return. **Both threads must adapt their tests before the merge, else the shared suite is red.**
- PHASE_08's 20 cases: 2 seen in own runs, the rest from logs 09 and 11.
- Serial status not written: true, and named clearly. `dispatch_serial_closeout` was consistent in every probe.
- A QC decision over more pieces than left under a release: confirmed (seed 114). `closeReturn` is refused for good, so the return and the serial stay open. No exit exists until PHASE_08 has the parameter; needed before the pilot.
- **Removal of the DEC-019 gate: acceptable in substance, not secured well enough.** See REV-1901.

## ISSUES
- **REV-1901 [P2]** `backend/platform_core/dispatch/rules.py:46-60`, `docs/api/planned/phase-09.yaml` (pickShipment, dispatchShipment), `tests/test_api_contract_planned_phase09.py:30`, `tests/test_phase09_rules_pure.py:291`
  - Problem: DEC-019 is a P0 decision and still OPEN in `control/PROJECT_STATUS.json`. The gate of the state machine, `x-aleekhan-blocked-by: DEC-019` and both tests of them were removed. "Goes to nobody before DEC-019 is APPROVED" now stands only in prose (N9-4). The contract says "before the matrix is seeded", and a test comment says "DEC-019 is answered". A seed migration could open the departure and no test about DEC-019 would fail.
  - Also: N9-4 calls Q4 (where the required grade is set) "closed by refusal". In fact an order whose free text is exactly a grade code is compared (`phase08_required_grade`; PHASE_08 names this default "exact match only").
  - Repro: search for `DEC-019` in `phase-09.yaml`: no hit. The gate story departs while DEC-019 is OPEN.
  - Why not P1: nobody can hold the two permissions today, and the grade rule fails closed.
  - Expected fix: put the `blocked-by` marker back on both operations; correct the comment and N9-4.
  - Regression test required: fails when one of the two permissions exists in the product while DEC-019 is not APPROVED.
- **REV-1902 [P2]** `backend/platform_core/dispatch/services/returns.py:105`, `services/deliveries.py` (`_deliver`)
  - Problem: pieces reported lost and found later have no way back into the books once the shipment is RECONCILED or a replacement has been planned or sent. This is missing from the report's gaps (REV-0978 covers only the short wrong grade).
  - Repro: ship 8, deliver 6 received and 2 lost, reconcile. `authorizeReturn` with either origin answers RETURN_EXCEEDS_DELIVERED; `correctCustomerReceipt` answers STATE_NOT_ALLOWED.
  - Expected fix: name it as a gap and prepare a question for the employer (for example a return of origin "found"). No rule is to be invented.
  - Regression test required: with the rule, once decided.
- **REV-1903 [P3]** `backend/platform_core/dispatch/services/deliveries.py` (`_departure_time`), 0907 `ck_dispatch_shipment_departure_time`
  - Problem: N9-15 promises the real time of a late departure. Goods that left before their document was matched in the system (outage, paper work) cannot be entered truthfully; the user has to type a later time.
  - Repro: `left_at` = match minus 5 minutes, with a reason: INVALID.
  - Expected fix: say this limit in the N9-15 card.
  - Regression test required: only if the rule changes.
- **REV-1904 [P3]** `backend/platform_core/dispatch/services/deliveries.py` (`correct_customer_receipt`)
  - Problem: a person with both roles can correct the delivery result that he recorded himself. DEC-032 says nobody approves his own entry; DEC-155 does not say whether a correction counts as that.
  - Repro: holder of `warehouse_officer` and `warehouse_manager`: confirm 4, then correct to 3, accepted.
  - Expected fix: ask it with the DEC-155 card.
  - Regression test required: for the answer.
- **REV-1905 [P3]** `backend/platform_core/dispatch/commands.py` (docstring "Lock order"), `services/returns.py` (`receive_return`)
  - Problem: the documented order puts Quality's notice before the QC release, and Quality asks to be called before our stock. `receive_return` locks release and location first, and the notice has no `LOCK_RANK`. No deadlock today: the audit chain lock comes first, and QC cannot decide before the request exists.
  - Repro: read `receive_return` against `quality/services/returns.py:1-3`.
  - Expected fix: correct the text, or the order.
  - Regression test required: none.
- **REV-1906 [P3]** `reports/phase-09/step-3b/REPORT.md`, `REPORT.json`
  - Problem: "107" leaves out the 2 errors of the same run (109 cases). REPORT.json says PARTIAL, REPORT.md says IN_REVIEW.
  - Repro: compare with logs/09_partner_tests.log.
  - Expected fix: correct both.
  - Regression test required: none.

## EMPLOYER ATTENTION
- DEC-019 هنوز باز است. تا تأیید آن، مجوز برداشت و خروج کالا به هیچ‌کس داده نمی‌شود.
- DEC-155 (اصلاح مقدار تحویل): آیا مدیر انبار می‌تواند نتیجه‌ای را که خودش ثبت کرده اصلاح کند؟
- کالایی که «گم‌شده» ثبت شده و بعد پیدا می‌شود، چگونه به انبار برگردد؟ امروز پس از تسویهٔ ارسال یا فرستادن جایگزین، راهی ندارد.
- ثبت دیرهنگام خروج (N9-15): اگر کالا پیش از تطبیق سند در سیستم خارج شده باشد، ساعت واقعی قابل ثبت نیست. آیا این محدودیت پذیرفته است؟

VERDICT: PASS
