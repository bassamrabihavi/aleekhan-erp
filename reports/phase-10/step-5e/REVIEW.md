VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.5e (ahead of the formal start, advisory) COMMIT: e612bec and 9625a13; diff base 60d4716, frontend/ and docs/ui; measured on the clean tree 9625a13

No P0, P1 or P2 in this step. REV-1372, 1373 and 1375 are closed, REV-1374 in part. REV-1371 (P2, of 10.5d) is still open: it waits for the employer (P10-D15) and must be closed before the Gate.

## Own runs (clean tree 9625a13, databases `test_rev105r6_*` dropped)
| Command | Result |
|---|---|
| lint, typecheck, `p10_fit_css.py --check` | exit 0 each |
| `vite build` | "built", no error in the output |
| `npx vitest run` | exit 0, 17 files, 308 passed |
| `scripts/e2e.sh`, `e2e/phase10.spec.ts` | exit 0, 19 passed, backend-down 1 passed |
| `FIDELITY_ENFORCE=1 FIDELITY_PAGES=34` | exit 0, 14 states x 4 widths, lowest cell 95.3 |
| `FIDELITY_ENFORCE=1 FIDELITY_PAGES=35,38` | exit 0, 1 + 7 states x 4 widths, lowest cell 96.4 |
| `tools/secret_scan.py` | 0 findings |
| two temporary probes with real sessions (removed) | see "Points asked for" |

A first run of page 34 was stopped by my own 10 minute limit and gave no score; the row above is the complete second run.

| State | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 34 COMPLETE, reviewed | 97.0% | 98.1% | 97.8% | 98.3% |
| 34-new COMPLETE, made through the UI, not reviewed | 97.1% | 98.1% | 97.8% | 98.3% |
| 34-toman the estimate of 34, amounts shown in toman | 97.1% | 98.2% | 97.8% | 98.3% |
| 34-labour INCOMPLETE: no labour rate | 97.2% | 98.1% | 97.6% | 98.2% |
| 34-overhead INCOMPLETE: no overhead rate | 97.1% | 98.0% | 97.5% | 98.0% |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 97.0% | 98.0% | 97.4% | 98.0% |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.2% | 98.1% | 97.6% | 98.2% |
| 34-hidden finance manager, hidden labour rate: no amount | 95.3% | 96.2% | 97.9% | 98.5% |
| 34-commercial commercial officer, no breakdown | 96.7% | 97.8% | 97.4% | 98.1% |
| 34-outdated outdated: a price and a rate were replaced | 97.4% | 98.6% | 98.0% | 98.5% |
| 34-outdated-fin finance manager, outdated, review closed | 95.5% | 96.6% | 98.0% | 98.6% |
| 34-empty [simulated] no estimate and no quote yet | 96.8% | 97.6% | 98.1% | 98.1% |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.2% | 98.4% | 97.9% | 98.1% |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.3% | 98.2% | 97.7% | 98.1% |
| 35 گزارش‌ها و داشبورد مدیریتی | 97.4% | 98.0% | 98.3% | 98.7% |
| 38 HR officer, list not asked for | 97.3% | 97.7% | 98.1% | 98.2% |
| 38-list HR officer, list of requests | 97.1% | 97.4% | 97.7% | 97.7% |
| 38-pm production manager, list not asked for | 97.3% | 97.8% | 98.3% | 98.2% |
| 38-pm-list production manager, requests at his stage | 96.7% | 97.2% | 97.9% | 97.8% |
| 38-hrm-list HR manager, list of requests | 96.4% | 96.9% | 97.7% | 97.9% |
| 38-owner-list owner, list of requests | 96.8% | 97.6% | 98.0% | 97.9% |
| 38-run [simulated] only hr.labour_rate.run | 97.5% | 98.0% | 98.5% | 98.5% |

## Points asked for
Probe method: every figure with a unit in the text, `title` and `aria-label` of the page, in rial and again in toman, compared one by one.

- **Switch in another tab:** page 34 with the line details open: 32 of 32 amounts changed figure and unit together, exactly divided by 10. One rate row likewise. Switching back gives the same page; a senseless stored value counts as rial.
- **Material prices:** 3 of 3 amounts agree after a reload with the other choice.
- **Switch while a dialog is open:** the draft of an offer changes price and margin together (220,005 rial / 22,000.5 toman; margin 45,875 rial / 4,587.5 toman). In the new-offer dialog the typed text and both readings stay as they are.
- **Rounded shares:** rounded to a whole rial first, marked «≈» with the title «گردشده به ریال», then divided by 10. Same unit rule, documented. By reading `perUnit`.
- **Column heads and screen readers:** the head follows the choice («تومان / واحد»), rate cards too. Titles and labels were part of the comparison. axe clean in toman mode (CUR-01).
- **Nothing in toman reaches the server:** in toman mode the request for a new offer carried `"unit_price_rial":"220005"`, the typed text. No request of the cost officer in CUR-01 contains the choice.
- **Always rial:** a withdrawn offer in toman mode shows rial in its row and dialog (CUR-01). Expired and replaced use the same `fixedOffer` (by reading and unit test). Pay on page 38 does not use the choice (reading of `HrPay.tsx`); its entry field says «ریال» with toman stored (probe).
- **Commercial manager, hidden labour rate:** page text and HTML contain no word about a hidden rate, privacy or pay. The server's answer for that estimate has no amounts and no field that gives a reason. He can see only that amounts are missing, as intended.

CHECKS:
- R01 ✔ 19 files, all in frontend/ and docs/ui; no backend, handoff or control change.
- R02 ✔ follows the employer card of 2026-12-24 on P10-D2. That issued offers and pay stay in rial is stated on the page or in the docs.
- R03 ✔ rial text stays the amount of record; `tomanOf` works on text without rounding (unit tests with 18 digits and more, four decimals, negative).
- R04 ✔ only display changed; requests as before (probe, CUR-01).
- R05 n/a no migration.
- R06 ✔ no permission change; texts for margin without breakdown are right (CUR-01, probe with a real commercial manager).
- R07 ✔ fidelity table above, axe, screenshots viewed in toman mode at 1440 and 390.
- R08 ✔ no hint of a hidden labour rate, see above; pay checks PAY-01 to PAY-03 passed in my run.
- R09 ✔ public API only.
- R10 ✔ text that is no number falls back to rial with its unit; blocked storage is caught (reading).
- R11 ✔ secret scan 0; synthetic data only; no MFA secret found in the logs of this step.
- R12 ✔ own runs above, on a clean commit.
- R13 ✔ reported scores match mine within 0.1 point; test counts equal; see REV-1386.
- R14 n/a left to the employer.

Earlier issues:
- REV-1371 [P2] open, not built, waits for P10-D15.
- REV-1372 closed (CUR-01 and probe).
- REV-1373 closed (reading and unit tests: filter, lists, proposal, pay box, requests, decision dialog; not in e2e).
- REV-1374 [P3] in part: the opened outdated estimate has the chip «قدیمی», and a line says that the list does not show it. Marks for the other rows need the server.
- REV-1375 closed for the headers of 5c and 5d.

ISSUES:
- REV-1386 [P3] `reports/phase-10/step-5e/REPORT.md:7`, `REPORT.json` — the rework is committed as 9625a13, but the header names only "working tree on 7a083de" and `commit_sha` is 7a083de, the base. The text says honestly that it was no clean-commit run. Repro: read the header. Expected: name 9625a13 in both. Regression test: none.

EMPLOYER ATTENTION:
- پرسش P10-D15 هنوز باز است: وقتی فرمول یا روش ساخت محصول عوض می‌شود، کارشناس بها باید شناسه‌ها را دستی وارد کند. تا پاسخ شما این بخش ساخته نمی‌شود و پیش از پذیرش فاز باید بسته شود.
- آیا برای کسی که دیگر فعال نیست می‌توان درخواست تغییر حقوق ثبت کرد؟ سامانه الان فقط علامت «غیرفعال» نشان می‌دهد و جلوی آن را نمی‌گیرد.
- آیا مدیر مالی می‌تواند برآوردی را بازبینی کند که هیچ مبلغی از آن را نمی‌بیند؟
- انتخاب ریال یا تومان در مرورگر می‌ماند، نه در حساب کاربر. روی رایانه مشترک، نفر بعدی انتخاب قبلی را می‌بیند؛ واحد همیشه کنار مبلغ نوشته شده است.
