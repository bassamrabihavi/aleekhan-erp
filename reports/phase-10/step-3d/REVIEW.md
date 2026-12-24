VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.3d (advisory, ahead of the formal start)
COMMIT: 301ad81 (diff base b20be78; worktree at 1b502d4). Scope: costing/, hr/disclosure.py (text), docs, tests. Files of 10.5b and 10.7 in the same range were not reviewed here.

No P0 or P1. One P2 and four P3 are open.

CHECKS
- R01 ✔ scope: the step's own diff stays in costing/, the text of hr/disclosure.py, docs and tests. No migration, no control/ change by this step.
- R02 ✔ rules: "no new offer on an outdated estimate, issued offers never change" is in the packet, P10-D13 (card 2026-12-24 04:37 UTC). The rest is marked there as our own choice ("Built in 10.3d", 1-7). Wording elsewhere is stale: REV-1323.
- R03 ✔ integrity: the check runs inside the unit of work at draft, review and issue. Offers already issued stay as they are (test_an_issued_offer_stays_and_is_renewed_only_while_nothing_changed; test_no_offer_for_a_customer_who_is_not_active).
- R04 ✔ races: quotes.py `_usable` reads after the audit chain lock. Repo race test (rate) passes. My own two-connection probes with customer deactivated, style retired and product retired while the issue waits: all refused, revision stays REVIEWED. BOM, OPC, standards and conversions write through `unit_of_work` too (read in the code, not raced by me).
- R05 ✔ static: ruff check, ruff format --check, mypy (571 files), makemigrations --check: clean, own run.
- R06 ✔ permissions: no new permission; getEstimate still asks `costing.estimate.read` first. test_api_phase10_access and test_phase10_matrix pass.
- R07 n/a: backend step, no UI. Missing texts: REV-1322.
- R08 ✔ secrecy: rates and prices are set to zero before the comparison, so for amounts within the limit the answer does not depend on one (exception for old rows: REV-1324). Every rate is `RATE`. Commercial and costing roles get the same kinds. A refused review of an estimate with a replaced labour rate returned only `outdated:RATE` and added no audit or outbox row.
- R09 ✔ ownership: costing reads BOM, OPC, standards, conversions and customers and writes none of them. `estimate_inputs.py` is the code moved out of `estimates.py`.
- R10 ✔ tests, own runs: 140 passed (outdated, races, services, pure, two contract files) + 87 passed (disclosure, access, matrix) + 10 temporary probes, deleted afterwards. Not run: full suite, migration tests, jobs, frontend.
- R11 ✔ changed tests: the two API tests now date the newer price 2098, because it would rightly make their estimate outdated. Not weakened; the refusal has its own tests.
- R12 ✔ documents: contract 10.7.0-draft agrees with the code (kinds compared by a test). Status words: REV-1323.
- R13 ✔ privacy: synthetic data only in tests, report and this file.
- R14 left to the employer at the Gate.

WHAT WAS TRIED ON `outdated.py`
- Correctly named: replaced rate or price (also with the same amount), second price basis, material-specific factor over a general one, another factor, BOM, OPC, standard, inactive style / product / revision, changed rule.
- Correctly silent: later day, rate that starts later, unrelated material / class / conversion, overhead rate that the policy of the test does not use, new conversion with the same factor, estimate of a future day.
- Extreme factors (12 digits before and after the point): no error, `UNIT_CONVERSION`.
- Order of refusals: customer, end of validity (`QUOTE_EXPIRED`), outdated. After the end a later estimate is needed also without a change; before it the renewal works only while nothing changed. REV-1084 stays open.
- REV-1301: the text now names the limit ("Not covered"), limits the 2^-100 claim to given entries, and gives the numbers of the 10.3c review. Resolved.

ISSUES
- REV-1321 [P3] backend/platform_core/costing/outdated.py:77 — a small change of a conversion factor can be missed. `input_qty` is stored with 6 decimals, the amount comes from the exact quantity. — Repro: price per another unit, factor 0.0008 changed to 0.00080004 on 9.9 units: a calculation today gives another total, `outdated_kinds` = []. With very small factors the missed difference can be some percent (0.000001 to 0.00000104: 4 %). Conversions are rarely corrected by so little, hence P3. — Fix: compare the conversion itself (its id or exact factor, or the input hash without the date), or state the limit in the module text and the packet. — Regression test: this factor pair.
- REV-1322 [P2] frontend/src/lib (no entry for `ESTIMATE_OUTDATED`; `outdated_kinds` is not used) — an offer or a review is now refused, but the screens have no Persian text for the reason and do not show the early warning. The report says "No frontend change" but does not list this as open work. — Repro: search both names in frontend/src: nothing. — Fix: text per kind and the warning in the opened estimate, before the Gate; list it as open work. — Regression test: UI test of a refused issue and of the warning.
- REV-1323 [P3] docs/api/API_RUNTIME.md:715, docs/api/phase10-planned.yaml:2601, docs/security/PHASE_10_SECURITY_CHECKLIST.md:24, tests/test_phase10_outdated.py:1, reports/phase-10/step-3d/REPORT.md:14 — still PROVISIONAL or "DEC-068 default from 04:59", although the packet records the employer's answer of 04:37 UTC. — Fix: "decided" for the rule, "our own choice" for the details. — Test: none.
- REV-1324 [P3] backend/platform_core/costing/outdated.py:128 — a rate or price above MAX_AMOUNT (only rows from before that limit; new ones are refused) is "missing" in the stored lines but present after the amounts are zeroed. — Repro: such a rate, new estimate, nothing changed: `RATE` at once, and a new estimate does not help; same for a price. So the answer depends on the amount here, against the module text. No offer is blocked by it, the estimate is incomplete anyway. — Fix: leave such rows out of the inputs in both calculations, or keep "above the limit" when zeroing. — Regression test: both cases give [].
- REV-1325 [P3] backend/platform_core/tests/test_phase10_engine_races.py:127 — only the rate is raced against the issue. Customer and style have no permanent race test (my probes passed). — Fix: add customer deactivated and style retired. — Regression test: these two.

LIMITS TO KNOW (not issues)
- Every replaced rate makes all open drafts with it outdated, also with the same amount. With monthly labour rates that means a new estimate every month.
- Whoever opens an estimate again and again learns when some rate was replaced. Not which, not how much, not whose pay.
- A price that ends during the validity of a new offer is not checked (packet, item 7).

EMPLOYER ATTENTION
- قاعدهٔ «پیشنهاد قیمت تازه فقط با برآورد به‌روز» ساخته شد و پیشنهادهای صادرشده تغییر نمی‌کنند.
- اگر نرخ دستمزد هر ماه عوض شود، برای پیشنهادهایی که هنوز صادر نشده‌اند هر ماه برآورد تازه لازم است، حتی اگر مبلغ نرخ همان باشد.
- اگر قیمت ماده‌ای در میانهٔ مدت اعتبار پیشنهاد تمام شود، سیستم هنگام صدور هشدار نمی‌دهد.
- هنوز باز است: پیشنهادی که اعتبار دارد، تا وقتی چیزی عوض نشده، بدون محدودیت قابل تمدید است.
