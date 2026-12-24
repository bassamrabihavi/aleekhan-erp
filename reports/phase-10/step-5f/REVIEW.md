VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.5f, second review R2 (ahead of the formal start, advisory) COMMIT: da379e0 (diff base 12ba9c2, frontend/ and docs/ui); measured on the clean tree 7ae9939, which adds only the report of 10.8

REV-1416 to REV-1419 are closed. No open issue in this step. P10-D15 stays PROVISIONAL.

## R2 own runs (databases `test_rev105r8_*` dropped)
| Command | Result |
|---|---|
| lint, typecheck | exit 0 each |
| `npx vitest run` | exit 0, 20 files, 354 passed |
| `scripts/e2e.sh`, `e2e/phase10.spec.ts` | exit 0, 20 passed, backend-down 1 passed |
| `FIDELITY_ENFORCE=1 FIDELITY_PAGES=34` | exit 0, 16 states x 4 widths, lowest cell 95.1 |

| State | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 34 COMPLETE, reviewed | 96.9% | 98.0% | 97.5% | 98.2% |
| 34-new COMPLETE, made through the UI, not reviewed | 96.9% | 98.0% | 97.5% | 98.2% |
| 34-toman the estimate of 34, amounts shown in toman | 96.9% | 98.0% | 97.5% | 98.2% |
| 34-labour INCOMPLETE: no labour rate | 97.1% | 98.0% | 97.4% | 98.2% |
| 34-overhead INCOMPLETE: no overhead rate | 96.9% | 98.0% | 97.4% | 98.0% |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 96.9% | 98.0% | 97.3% | 97.9% |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.0% | 98.0% | 97.4% | 98.1% |
| 34-hidden finance manager, hidden labour rate: no amount | 95.1% | 96.0% | 97.6% | 98.5% |
| 34-commercial commercial officer, no breakdown | 96.7% | 97.7% | 97.3% | 98.0% |
| 34-outdated outdated: a price and a rate were replaced | 97.3% | 98.5% | 97.7% | 98.5% |
| 34-outdated-fin finance manager, outdated, review closed | 95.4% | 96.5% | 97.7% | 98.5% |
| 34-replaced outdated: a newer BOM revision, calculate on the present basis | 96.9% | 98.3% | 97.5% | 95.7% |
| 34-nobasis [simulated] outdated, the style has no approved basis now | 96.9% | 98.3% | 97.5% | 95.7% |
| 34-empty [simulated] no estimate and no quote yet | 96.8% | 97.6% | 98.1% | 98.1% |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.1% | 98.2% | 97.6% | 98.1% |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.1% | 98.1% | 97.5% | 98.0% |

- REV-1416 ✔ Enter in the search box only searches; nothing can be used while the typed word is not the searched one (`PricingBasis.tsx`, unit test, PRICE-03).
- REV-1417 ✔ no rows of an earlier opening or search are kept (`gcTime: 0`). A failed or running repeated question closes the rows on the screen, an error has a retry. A failed next page keeps the good rows. Two unit tests; read, not tried again in a browser by me.
- REV-1418 ✔ at 390 the mark stands under the number in the first column and the unit cost stays in sight (PRICE-03, own screenshot viewed). The field «مبنای فنی» still cuts the name; the full name is in the line details. Accepted.
- REV-1419 ✔ header and `REPORT.json` name 55604e3. The rework is named as a working tree on 12ba9c2; its commit is da379e0.
- Search hint ✔ several words, type and category, Persian digits; PRICE-03 searches that way on the real server.
- Margin to the 95 % rule: `34-hidden` at 1440 is now 95.1 (95.3 before the merge of PHASE_06). It passes. The next change on this page can push it below.

CHECKS (R2): R01 ✔ frontend/, docs/ui, one line of the security checklist (part of REV-1432). R02 to R04, R06, R08, R09 ✔ as in R1, no change of rules, requests or permissions. R05 n/a. R07 ✔ table above, screenshot, axe in PRICE-03. R10 ✔ REV-1417 closed. R11 ✔ synthetic data only. R12 ✔ own runs on a clean commit. R13 ✔ reported scores match mine within 0.1 point. R14 n/a left to the employer.

EMPLOYER ATTENTION: unchanged, see R1 (P10-D15).

---
# R1 (55604e3), kept below

VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.5f (ahead of the formal start, advisory) COMMIT: 55604e3; diff base 455fe62, frontend/ and docs/ui; measured on the clean tree 55604e3

No P0, P1 or P2. REV-1371 and REV-1374 are closed. Four P3 are new. P10-D15 is only PROVISIONAL: if the employer answers "stay closed", this step must be changed back.

## Own runs (clean tree 55604e3, databases `test_rev105r7_*` dropped)
| Command | Result |
|---|---|
| lint, typecheck, `vite build`, `p10_fit_css.py --check` | exit 0 each |
| `npx vitest run` | exit 0, 17 files, 314 passed |
| `scripts/e2e.sh`, `e2e/phase10.spec.ts` | exit 0, 20 passed, backend-down 1 passed |
| `FIDELITY_ENFORCE=1 FIDELITY_PAGES=34` | exit 0, 16 states x 4 widths, lowest cell 95.3 |
| `tools/secret_scan.py` | 0 findings |
| two temporary probes with a real cost officer (removed) | see "Points asked for" |

Pages 35 and 38 were not measured: the only new style is `.p10bases`, used in the new dialog alone. Both probe runs ended red at their last part, a check of «موارد بیشتر»: my
probe did not get that button on the screen. The results below were printed before that.

| State | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 34 COMPLETE, reviewed | 97.1% | 98.1% | 97.8% | 98.2% |
| 34-new COMPLETE, made through the UI, not reviewed | 97.1% | 98.1% | 97.8% | 98.3% |
| 34-toman the estimate of 34, amounts shown in toman | 97.1% | 98.2% | 97.8% | 98.2% |
| 34-labour INCOMPLETE: no labour rate | 97.2% | 98.1% | 97.6% | 98.2% |
| 34-overhead INCOMPLETE: no overhead rate | 97.1% | 98.0% | 97.5% | 98.0% |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 97.1% | 98.0% | 97.4% | 98.0% |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.2% | 98.1% | 97.6% | 98.2% |
| 34-hidden finance manager, hidden labour rate: no amount | 95.3% | 96.2% | 97.9% | 98.5% |
| 34-commercial commercial officer, no breakdown | 96.8% | 97.7% | 97.4% | 98.1% |
| 34-outdated outdated: a price and a rate were replaced | 97.5% | 98.6% | 98.0% | 98.5% |
| 34-outdated-fin finance manager, outdated, review closed | 95.5% | 96.6% | 98.0% | 98.6% |
| 34-replaced outdated: a newer BOM revision, calculate on the present basis | 97.0% | 98.4% | 97.7% | 95.8% |
| 34-nobasis [simulated] outdated, the style has no approved basis now | 97.1% | 98.4% | 97.7% | 95.8% |
| 34-empty [simulated] no estimate and no quote yet | 96.8% | 97.6% | 98.1% | 98.1% |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.3% | 98.4% | 97.9% | 98.1% |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.3% | 98.2% | 97.7% | 98.1% |

## Points asked for
- **Present basis and quantity:** calculated again from an outdated estimate of 41 pieces, compared with the database: a new BOM; a new OPC; a new style revision with its own BOM
  and OPC. Each new estimate has the present ids, quantity 41 and an empty `outdated_kinds`. The step's own e2e covers only the BOM.
- **Slow answer about the present basis:** the button is closed, the page says that it is searching, Enter in the quantity sends nothing.
- **Replaced between display and click:** the old, matching combination is sent; the new estimate is shown as outdated at once, and the next click uses the present one.
- **Combinations:** style, BOM and OPC always come from one row of the server, so revisions of different styles cannot be mixed. The database allows one active revision per style
  and one approved BOM and OPC per revision. In the picker an older or not intended row can still be used: REV-1416, REV-1417.
- **The mark:** shown only for `known_outdated: true` or the kinds of the opened estimate. Nothing is shown for `false`, and no text says «به‌روز» or «جاری» about an estimate. The
  notes at the table and at the offer say that only certain cases have the mark. In the probe the replaced ones were marked and the fresh one not.
- **Texts:** they name what changed, what is used now and why nothing can be calculated. A failed question is not shown as "none" on the page; in the picker see REV-1417.
- **Phone:** the new states are complete and readable at 390, both buttons in one row, the picker fits with its buttons in sight. The lower score (95.8) comes from the added lines.
  The mark itself is out of sight: REV-1418.

CHECKS:
- R01 ✔ 15 files in frontend/ and docs/ui; no backend, handoff or control change.
- R02 ✔ follows P10-D15 option (a), recorded as PROVISIONAL (DEC-068 default); names and numbers only, for the cost officer only (e2e: the commercial officer sees no names).
- R03 ✔ a double click makes one estimate (PRICE-03); old estimates stay.
- R04 ✔ ids from one server row; an outdated estimate is still refused by the server for review and offers (QUOTE-02).
- R05 n/a no migration.
- R06 ✔ the list is asked for only with `costing.estimate.manage` (unit test); nothing under `/engineering/` is requested (PRICE-03).
- R07 ✔ fidelity table, axe in three new states, screenshots viewed at 1440 and 390.
- R08 ✔ no contents of BOM or OPC on the page; the kind `RATE` still names no rate.
- R09 ✔ public API only.
- R10 ✘ minor: REV-1417. The other errors have a text and a retry.
- R11 ✔ secret scan 0; synthetic data only; no MFA secret in the logs of this step.
- R12 ✔ own runs above, on a clean commit.
- R13 ✔ reported scores match mine within 0.1 point, counts equal; header see REV-1419.
- R14 n/a left to the employer.

Earlier issues: REV-1371 closed (provisional rule). REV-1374 closed. REV-1386 closed: 5e names 9625a13.

ISSUES:
- REV-1416 [P3] `frontend/src/pages/PricingBasis.tsx:32` — Enter in the search box uses the row chosen before, although another term has just been typed: until the search starts (0.3 s) the old rows are still in the form. Repro (probe): choose a row, type another term, press Enter at once; the dialog closes with the old row. Expected: Enter in the search box does not submit, or nothing can be used while `q.trim() !== term`. Regression test required: unit, choose, type, Enter.
- REV-1417 [P3] `frontend/src/pages/PricingBasis.tsx:37` — when the list was read before and the new request fails, the dialog shows the old rows under «نسخه جاری» with no error (`isError` counts only without rows; by reading, the same for a failed «موارد بیشتر»). Repro (probe): open and close the picker, replace the BOM, answer 503, open again: old row, no error, usable. The estimate was made on the replaced BOM. It is marked as outdated at once and no offer can use it, hence P3. While a slow answer is awaited the old rows can be used too. Expected: show the error with a retry also above rows, and use a row only after a successful answer of this opening. Regression test required: unit with a failing second request.
- REV-1418 [P3] `frontend/src/pages/PricingPage.tsx:403` — at 390 the column with the mark «قدیمی» is outside the versions table's visible part, so the list looks unmarked until it is scrolled sideways; the note below speaks of a mark that is not in sight. The field «مبنای فنی» also cuts the name before the BOM number. Repro: `phase10-pricing-basis-replaced-390-mobile.png`. Expected: at 390 a mark in the first column, for example beside the number. Regression test required: e2e at 390, mark inside the visible part.
- REV-1419 [P3] `reports/phase-10/step-5f/REPORT.md:7`, `REPORT.json` — the header names no commit and `commit_sha` is the base 455fe62. Expected: 55604e3. Regression test: none.

Known limit, documented, no issue: bases of estimates that are not open stand in the field by short id, also replaced ones and without a mark. A calculation on one is shown as outdated afterwards.

EMPLOYER ATTENTION:
- پرسش P10-D15 هنوز پاسخ شما را لازم دارد: کارشناس بها محصول، BOM و OPC را فقط با نام و شماره انتخاب می‌کند و محتوای آن‌ها را نمی‌بیند. این حالت موقت فعال شده است. اگر موافق نیستید، این بخش برگردانده می‌شود.
- اگر استایلی اکنون BOM و OPC تأییدشده نداشته باشد، برآورد تازه ممکن نیست تا مهندسی یکی را تأیید کند.
