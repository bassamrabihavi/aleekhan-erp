VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.3r (advisory; work ahead of the formal start) COMMIT: 42a776f3 (parent ea29efef), read at 444abbe3

CHECKS:
- R01 scope ✔ one rule in `costing/quotes.py` `_renewal`, one value in `costing/policy.py`, docs and tests.
- R02 no invented rule ✔ "renew once" is in the packet as PROVISIONAL (DEC-068 default, asked 09:22 UTC, applied 13:20 UTC) and the code says PROVISIONAL. The meaning of "renewal" is the builder's own choice and is listed in the packet. Two consequences of it are not listed: REV-1622, REV-1623.
- R03/R04 data ✔ no migration, no stored offer changes. Issue decides inside the unit of work, which is serial. No database guard (disclosed).
- R05 tests ✔ 9 own renewal scenarios run as probes that print the outcome; results below. The 16 tests of the step and all phase 10 tests were left to the coordinator, as asked.
- R06/R08 permissions ✔ unchanged. The refusal names only `estimate_id`, no date, price or other quote.
- R07 UI: no page change in this commit; text missing, REV-1624.
- R09 ✔ costing module only.
- R10 contract ✔ code in the enum and described in `phase10-planned.yaml`; 409 in draft, review and issue.
- R11 audit ✔ a refusal at issue writes nothing (test in the step, read, not re-run).
- R12 privacy ✔ synthetic data; nothing sensitive in report or logs (grep).
- R13 static ✔ ruff, ruff format, mypy, makemigrations --check: clean.
- R14 left to the employer.

OWN SCENARIOS (days = last valid day counted from today; old estimates unless stated):
| Scenario | Result |
|---|---|
| fresh estimate until 30; then old estimate until 31 / 30 | refused / issued |
| same fresh estimate until 31, then 32 | issued (its one renewal), refused |
| two quotes until 10; A to 20, B to 20, B to 25 | issued, issued, refused |
| renew to 20, shorten to 12, back to 20, then 21 | issued x3, refused |
| offer until 90, then a new estimate until 10, 20, 30 | issued, issued, refused |
| three quantities offered on one day until 30, 20, 10 | all issued |
| the same until 10, 20, 30 | **third refused** (REV-1622) |
| offer until 3650 withdrawn or replaced, then 10, 20, 30, 40, 50 | **all issued** (REV-1623) |
| renewal issued until 19 by mistake, corrected to 20 | refused (REV-1622) |
No gain from a second quote, another quantity or estimates calculated in advance (the last one by reading the code and the step's tests).

ISSUES:
- REV-1622 [P2] backend/platform_core/costing/quotes.py `_renewal` — ordinary offers can be refused. First offers for several quantities with different last days count as renewals of each other, and the result depends on the order: longest first passes, shortest first is refused at the third, and the customer's one real renewal is used up. A renewal with a mistyped day cannot be corrected by one day either. — expected: either compare only offers of the same quantity (then close the way through a slightly different quantity), or keep the rule and say this in the packet and in the page text ("issue the longest first, or calculate again"). A fresh estimate always helps, so nobody is stuck. — regression test: three quantities with rising days, whichever result is chosen.
- REV-1623 [P2] same function — the limit does not work below an earlier long day. If an offer was ever issued with a far last day and then withdrawn or replaced by a shorter one, later prolongations on the same old estimate are not counted until that far day. The report says "No way around it was found". The harm is limited: prices must be unchanged, and a far day may be given directly anyway (P10-D4), but one mistyped year switches the rule off for that customer, style and estimate. — expected: compare with the offers in force at that moment (not withdrawn or replaced), while still counting used renewals; or state it in the packet next to P10-D4. — regression test: long offer withdrawn / replaced, then three prolongations.
- REV-1624 [P3] frontend/src/lib/labels10.ts — no Persian text for `QUOTE_RENEWAL_USED` (named in the report; still missing at 444abbe3). — expected: text and a label test.
- REV-1625 [P3] stale text that contradicts the rule: docs/security/PHASE_10_SECURITY_CHECKLIST.md T12 last cell ("can be renewed without end (REV-1084, open)"); docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md:231-233 ("still open") and 251-254 ("Today it may ... No change is made before the answer"). — expected: bring in line with PROVISIONAL.

EMPLOYER ATTENTION: قاعده «تمدید فقط یک بار با قیمت قبلی» پیش‌فرض موقت است و پاسخ شما هنوز لازم است. اگر برای یک مشتری چند تعداد با تاریخ‌های پایان متفاوت پیشنهاد شود، ممکن است پیشنهاد سوم رد شود و برآورد تازه بخواهد؛ این را هنگام پاسخ در نظر بگیرید. موعد دور (مثلا ده سال) هم هنوز سقفی ندارد.
