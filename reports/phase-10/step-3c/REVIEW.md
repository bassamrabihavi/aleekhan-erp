VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.3c (advisory: work ahead of the formal start) COMMIT: 592d964 (parent b6c3fa0), worktree at 3e17340

No P0, P1 or P2. REV-1245 to REV-1250 and REV-1262 (backend) are done. Two P3.

EARLIER ISSUES:
- REV-1245 ✔ stated in module, packet and report; the false sentence is corrected; the question to the employer is in the packet. The accepted limit has its own test.
- REV-1246 ✔ fixed. My 6000 worlds: 0 misses (43 before). Nothing was hidden beyond the definition and the pair check. Remainder: REV-1301.
- REV-1247 ✔ fixed. My chain attack with up to 1500 other people and six different rises of C: always hidden, while the others stay visible.
- REV-1248 ✔ fixed. No generator over pay in the changed functions; the new test raises an error at four depths and finds no pay in Django's report.
- REV-1249, REV-1250 ✔ texts corrected.
- REV-1262 ✔ `member_name` is only in the list and the opened request, for whoever may read it.

CHECKS:
- R01 ✔ Only the listed scope. No migration, permission, `control/` or `openapi-draft.yaml` change.
- R02 ✔ Both cost rules are marked PROVISIONAL in code, contract and packet, with the time asked and applied. Own choices are listed ("Built in 10.3c"), also that set-up minutes carry overhead and that Finance must put the four costs into the rate. I saw the packet, not the cards.
- R03, R04 ✔ No schema change; estimate and lines are still written in one transaction.
- R05 ✔ Arithmetic. By hand, with the golden inputs: per product material 23.1 + 1.66665, labour 1.25 x 10 = 12.5, machine 0.5 x 20 = 10, overhead 1.25 x 4 = 5; once per order 6 x 10 + 4 x 20 + 6 x 4 = 164.
  - quantity 1: 23.1 + 1.6667 + 12.5 + 10 + 5 + 164 = 216.2667
  - quantity 1000: 23100 + 1666.65 + 12500 + 10000 + 5000 + 164 = 52430.65; per product 52.4307
  Both equal the engine. An independent calculator (fractions, 1 to 4 operations, set-up, waiting, quantity 1 to 10,000,000): 4000 of 4000 totals and unit costs equal.
- R05 ✔ Limit. With all rates at the maximum: 499,999,999 set-up person-minutes are accepted (total 999,999,998,000,000,000.2, below 10^18), 499,999,999.6 are refused. 20,000 random inputs around the limit: every accepted total is below 10^18, no other error. The refusal still looks at no amount.
- R05 ✔ Old estimates. Amounts, lines and rule are stored, not recomputed; `in_overhead_rate` follows from the stored rule and is empty for rule 3. Under the shipped rule 3 no estimate could be complete, so none can now be offered by mistake.
- R06 ✔ Contract, access and pay API tests pass; `Estimate.in_overhead_rate` and the list row are in the contract.
- R08 ✔ Hidden rate: one restricted labour rate in any line, also only in a set-up line, removes lines, total, unit cost and margin for every reader without `hr.payroll.read`, at every quantity and also when the estimate is incomplete. So there is nothing to subtract or compare. Read in `access.restricted_runs` and `views.estimate`; the test shows that the attack would work with the figures.
- R08 ✔ Name: not in answers of writes, idempotency records, audit, outbox, access log or log lines (test, passed).
- R11 ✔ Time of the hiding rule read from `performance.log`: up to about 3 s in the heavy case, stated as a limit; not measured again by me.
- R12 ✔ Re-run by me: 207 passed (engine, disclosure, labour, races, known-and-empty) and 97 passed (matrix, access, pay, contracts, HR services). ruff, format, mypy, makemigrations clean. The changed tests follow the new rule; "a component without a policy is a named problem" is still tested.
- R13 ✔ Contract, runtime notes, tables, events, matrix, packet and discovery updated.
- R07, R10 n/a. R14 left to the employer.

ISSUES:
- REV-1301 [P3] `backend/platform_core/hr/disclosure.py` (module text "Arithmetic", check 2; `_recognised`) — The text says an unsafe case is missed only if the prime divides a minor. A few other cases remain, when four or more runs are combined, people are missing in some of them and equal changes are not recognised as equal.
  Repro: my random worlds with pay rounded up to 120,000 rial: 1 miss in 3000 (world 575); with rises that are no percentages (8/7, 9/7, 17/13): 3 misses in 3000. With percentages of one or two decimals and the same rounding: 0 in 6000.
  Expected fix: say "recognising the changes can fail" in the module and in the packet's "Not covered". The code may stay.
  Regression test: none needed for a text; if the code is changed, add the rounded case.
- REV-1302 [P3] `docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md` ("Built in 10.3c" 3) — The system cannot see whether an approved overhead rate contains tooling, packaging, waiting and fixed cost. An estimate is now COMPLETE and can be offered although the person who approved the rate was never told this on the screen.
  Expected fix: in the coming UI step show the sentence where the overhead rate is proposed and approved, not only on the estimate; note it as a task for that step.
  Regression test: UI test of that text.

EMPLOYER ATTENTION:
- نرخ سربار باید هزینهٔ ابزار، بسته‌بندی، انتظار و هزینهٔ ثابت سفارش را در خود داشته باشد؛ اگر مالی آن را لحاظ نکند، قیمت همهٔ پیشنهادها کم حساب می‌شود و سیستم متوجه نمی‌شود.
- نرخ سربار باید از تقسیم هزینهٔ سالانه بر همهٔ دقیقه‌های کار، با راه‌اندازی، به دست بیاید.
- راه‌اندازی «یک بار برای هر سفارش» و «چهار هزینه در نرخ سربار» هنوز پیش‌فرض موقت است و تأیید شما را می‌خواهد.
- پرسش REV-1245 (مبلغ ثابت متفاوت برای هر نفر، مثل حق اولاد) هنوز باز است.
