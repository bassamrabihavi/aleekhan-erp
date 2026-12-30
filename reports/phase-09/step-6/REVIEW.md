VERDICT: PASS (advisory; work-ahead, PHASE_09 is not formally started, DEC-036 open)
PHASE/STEP: PHASE_09 / 09.6   COMMIT: 2cc58226..4973ebb9 (engine and 0909: 811c4b33), report fed6c923
REVIEWED: 2026-12-30, detached worktree at fed6c923, throw-away databases. Findings REV-1941 to 1946: 2 x P2, 4 x P3, no P0/P1.

CONDITION: REV-1941 and REV-1942 have to be closed before any migration seeds `dispatch.shipment.dispatch`. Until then nobody can record a departure in the product, so no order reaches these states. This is the reason why wrong planning figures do not make this a REWORK.

## CHECKS
"Own" = run by the reviewer in the worktree. "Log" = read, not repeated. "Probe" = a temporary test, not kept.

- R01 ✔ `git diff 2cc58226 4973ebb9 --stat`: no change in `handoff/` or `control/`. The changes in PHASE_02 / 05 / 06 are those that C9-6, C9-7 and C9-14 name. The CSS fix of the list of orders (PHASE_02) is small and named in the report.
- R02 ✔ DEC-020, DEC-127 and DEC-128 are APPROVED (`DECISION_LOG.md:514`, `:523`, `:527`) and applied as written. The six open questions are refused by the service; nothing sets an order to CLOSED.
- R03 ✔ with REV-1944. `test_phase09_migrations.py` own: 10 passed (reverse word for word, refused while a delivery state exists, the replaced texts are the newest). `makemigrations --check` own: no change.
- R04 ✔ Status, order, closeout, audit and event are written in one transaction; a forgotten step is refused at the commit. Own: status and races 41 passed, with the chain lock and with row locks alone.
- R05 ✘ in part: REV-1941, REV-1942. The rest own: 3/10 and 7/10, return, replacement, loss, hold and lower quantity are right.
- R06 ✔ No new endpoint. `test_api_phase09_delivery_flows.py` own: passed; `test_api_phase02_contract.py` own: passed. The new 409 reason is still to be written in the shared contract (notes section 35).
- R07 ✔ with REV-1945. Log 69: 22 + 1 passed, with axe on the new form. Three of the twelve screenshots looked at (390 and 768): RTL, inside the page, Persian labels. Playwright was not repeated.
- R08 ✔ Log 47: 485 passed as the application role, also no false state, no disabled trigger, no replaced function. No secret or real data found in the report and its logs. `quantity_changed` works with the right to apply the change request, as intended.
- R09 ✔ Commercial does not import the store (`commercial/ports.py`); the store changes serial and order only through `commercial/fulfilment.py`.
- R10 n/a No import.
- R11 ✔ The orders are locked before their lines. Rollback is described and guarded.
- R12 ✔ Own: 51 + 95 + 394 passed (the last: PHASE_02 orders, changes, contract and PHASE_05 services). Ruff, format and mypy clean. Failed logs are kept and explained. vitest and eslint: log only.
- R13 ✔ with REV-1946. Notes section 35 is complete for the shared registers.
- R14 n/a Left to the employer.

## ISSUES
- REV-1941 [P2] `planning/programs.py:707-733` (`demand_buckets`) — **a lowered quantity makes the total demand too small, and nothing says so.** 09.6 is the first way to lower a released order line. The ledger row of the forecast keeps the old quantity (10), and the bucket takes all of it as valid because the line still matches. This is the silent under-statement that REV-0539 excluded for lines that leave the demand.
  Repro (probe): forecast 25, order 10 consumed, 3 left, lowered to 5 → consumed 10, stale 0, firm 2, remaining 15, total **17**. Right is remaining 20 and total 22. A new preview has no row that could repair it.
  Fix: a ledger row is valid up to the present ordered quantity of its line; the rest is `consumed_stale` with the flag. The ledger itself stays. Test: the repro, and a second lowering.
- REV-1942 [P2] `planning/snapshot.py:303-319` (`_extra_rows`) — **planning still takes the full ordered quantity of a serial that has left.** A serial with frozen operations in the committed plan comes back into a run although it is no longer demand, with `ln.quantity`. Its operations that are not frozen are planned again for all pieces, and `apply` can give it a new commitment. A partly delivered serial outside the scope of the scenario also gets 10 and not 7 (by reading). This is against "a line that owes nothing is not in it" in the notes.
  Repro (probe): committed plan of two operations, the first frozen; the line taken out of the demand by a test double, as after FULFILLED → the second operation is planned with 60 person-minutes, that is all 10 pieces.
  Fix: use what is still owed; with 0 keep only the frozen operations and make no commitment. Test: a delivered and a partly delivered serial, each with one frozen and one open operation.
- REV-1943 [P3] `commercial/changes.py:252`, `:466` — a change request that is open when the last goods leave can still be approved on the FULFILLED order, but never applied. An approved one cannot be withdrawn and stays until it expires (30 days); if goods come back meanwhile, it blocks a new request.
  Repro (probe): HOLD submitted, the last 7 leave, approve → APPROVED; apply → `STATE_NOT_ALLOWED`; withdraw → refused. Fix: refuse the approval with the reason, or close such requests when the order is fulfilled (needs a rule). Test: the repro.
- REV-1944 [P3] `0909`, `forward` — older departures are not brought along. "Follows with the next command" is not enough: (a) a serial that is fully delivered and RECONCILED may get no further command, so it stays IN_PRODUCTION and in the firm demand with its full quantity (by reading); (b) if its order is on hold, that command is refused.
  Repro of (b) (probe, older state written with triggers off): held order, serial IN_PRODUCTION, 3 pieces out, customer answers → `ck_dispatch_order_status_follows`. Only development and test databases can have such rows today. Fix: bring the states along in `forward`, or refuse the migration while such rows exist, and say so in the notes. Test: a departure at 0908, then forward.
- REV-1945 [P3] `OrdersPage.tsx`, `ChangesPage.tsx:446` — the order says «تحویل بخشی», but neither the order nor the form for a lower quantity says how many pieces have left. The user has to guess the lowest number, and the refusal does not name it. The list also offers lines whose quantity cannot be changed. Fix: show the quantity that has left per line and offer only partly delivered lines. Test: the form with two lines.
- REV-1946 [P3] documentation — (a) `demand_buckets` still says that the total "never under-states demand silently", see REV-1941. (b) `REPORT.json` has status PARTIAL, `REPORT.md` has IN_REVIEW. (c) In `commercial/models.py` the labels of PARTIAL_FULFILLED and FULFILLED still say "later phase". Fix with the next change.

## EMPLOYER ATTENTION
- شش سؤال باز است و سامانه تا پاسخ شما آن‌ها را رد می‌کند یا کاری نمی‌کند: چه کسی سفارش را می‌بندد؛ افزودن تعداد پس از ارسال؛ کم‌کردن تعداد سریالی که هنوز چیزی از آن نرفته؛ تغییر سفارشِ کامل ارسال‌شده؛ تکلیف قطعه‌های در حال تولید پس از کم‌کردن تعداد؛ برنامه‌ریزی دوباره پس از هر ارسال.
- ثبت خروج کالا نباید پیش از رفع REV-1941 و REV-1942 فعال شود، چون عدد تقاضا و برنامه تولید نادرست می‌شود.
