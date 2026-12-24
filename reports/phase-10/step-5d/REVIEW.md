VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.5c and 10.5d (ahead of the formal start, advisory) COMMIT: 91351c5 (10.5c), 60d4716 (10.5d); diff base 6335c13, frontend/ and docs/ui; measured on the clean tree 60d4716

No P0 or P1. REV-1267 to REV-1271 are closed. One P2 and four P3 are new; the P2 must be closed before the Gate.

## Own runs (clean tree 60d4716, one heavy job at a time, databases `test_rev105r5_*` dropped)
| Command | Result |
|---|---|
| lint, typecheck, `vite build`, `p10_fit_css.py --check` | exit 0 each |
| `npx vitest run` | 17 files, 293 passed |
| `scripts/e2e.sh`, `e2e/phase10.spec.ts` | 18 passed, backend-down 1 passed |
| `FIDELITY_ENFORCE=1 FIDELITY_PAGES=34` | exit 0, 13 states x 4 widths, lowest cell 95.3 |
| `FIDELITY_ENFORCE=1 FIDELITY_PAGES=35,38` | exit 0, 1 + 7 states x 4 widths, lowest cell 96.4 |
| `tools/secret_scan.py` | 0 findings |
| temporary probe with real sessions (removed) | see REV-1371, REV-1372 |

| State | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 34 COMPLETE, reviewed | 97.0% | 98.1% | 97.7% | 98.1% |
| 34-new COMPLETE, made through the UI, not reviewed | 97.1% | 98.1% | 97.8% | 98.2% |
| 34-labour INCOMPLETE: no labour rate | 97.2% | 98.1% | 97.6% | 98.1% |
| 34-overhead INCOMPLETE: no overhead rate | 97.1% | 98.1% | 97.6% | 97.9% |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 97.1% | 98.1% | 97.5% | 97.9% |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.2% | 98.1% | 97.6% | 98.1% |
| 34-hidden finance manager, hidden labour rate: no amount | 95.3% | 96.2% | 97.9% | 98.4% |
| 34-commercial commercial officer, no breakdown | 96.7% | 97.7% | 97.3% | 98.0% |
| 34-outdated outdated: a price and a rate were replaced | 97.5% | 98.6% | 98.0% | 98.4% |
| 34-outdated-fin finance manager, outdated, review closed | 95.6% | 96.6% | 98.0% | 98.5% |
| 34-empty [simulated] no estimate and no quote yet | 96.8% | 97.6% | 98.1% | 98.1% |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.2% | 98.3% | 97.8% | 98.0% |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.3% | 98.2% | 97.7% | 98.0% |
| 35 گزارش‌ها و داشبورد مدیریتی | 97.4% | 98.0% | 98.3% | 98.7% |
| 38 HR officer, list not asked for | 97.3% | 97.7% | 98.1% | 98.2% |
| 38-list HR officer, list of requests | 97.1% | 97.4% | 97.7% | 97.7% |
| 38-pm production manager, list not asked for | 97.3% | 97.8% | 98.3% | 98.2% |
| 38-pm-list production manager, requests at his stage | 96.7% | 97.2% | 97.9% | 97.9% |
| 38-hrm-list HR manager, list of requests | 96.4% | 96.9% | 97.7% | 97.9% |
| 38-owner-list owner, list of requests | 96.9% | 97.6% | 98.0% | 97.9% |
| 38-run [simulated] only hr.labour_rate.run | 97.5% | 98.0% | 98.5% | 98.5% |

The scoring tool and the threshold are unchanged. `34-hidden` keeps a reserve of 0.3 points at 1440.
Not run: fidelity of other pages, e2e of other phases, backend tests, migrations (the reviewed diff has none).

CHECKS:
- R01 ✔ the diff has UI, its tests and docs/ui; the backend of 10.3d and 10.3e is reviewed elsewhere.
- R02 ✔ the rules follow the employer cards of 2026-12-24 (no new offer on an outdated estimate; names view only). Nobody can change a person or a group on these pages.
- R03 ✔ «محاسبه دوباره» sends one request for a double click; key and row version as before (e2e QUOTE-02).
- R04 ✔ the UI only warns; the server refuses. An offer opened before the price changed is refused at issue (QUOTE-02).
- R05 n/a no migration.
- R06 ✔ probe: Finance gets 403 from `/hr/members`, `/hr/skill-groups` and `/costing/skill-groups`; the cost officer gets 200 only from the last one.
- R07 ✔ four widths, axe, screenshots viewed, fidelity table above.
- R08 ✔ see "Points asked for".
- R09 ✔ public API only.
- R10 ✔ every new refusal has a text and a next step; the run's 429 and the three retry refusals are unit-tested with simulated answers only.
- R11 ✔ secret scan 0; synthetic data only.
- R12 ✔ own runs above, on a clean commit.
- R13 ✔ the reported numbers match mine within 0.1 point; headers see REV-1375.
- R14 n/a left to the employer.

## Points asked for
- **Guessing a hidden labour rate:** no text found that helps. The kind is only «نرخ»; the page never says which rate or that a hidden one changed, and the server gives no amount or run with it. After «calculate again» the hidden estimate stays without amounts. This covers texts and answers; the arithmetic of the hiding rule belongs to the backend review.
- **Fallback to ids:** works. Without an open list, or after a 403, the short id or the typed id appears with an explanation (unit tests; e2e with a 403 pick list).
- **Inactive people:** marked in the pickers, not elsewhere: REV-1373.
- **Phone layout of page 38:** two whole requests with name and both buttons are visible at 390 without sideways scrolling (`phase10-pay-production-manager-390-mobile.png`, e2e `wholeRowAt390`). Stage and path need a sideways scroll.

Earlier issues: REV-1267 closed (dialog text, e2e RATE-02). REV-1268 closed (e2e at four widths). REV-1269 closed. REV-1270 closed (unit). REV-1271 closed.

ISSUES:
- REV-1371 [P2] page 34, `BasisDialog` in `frontend/src/pages/PricingPage.tsx` — when a new BOM or OPC revision replaces the old one, the page closes «محاسبه دوباره» and sends the cost officer to «مبنای دیگر». That role may read neither list, so the ids of BOM, style revision and OPC must be typed by hand. This was a known gap; since P10-D13 it is the normal way after every such revision. Probe: `/engineering/boms` 403, `/engineering/opc` 403 for the cost officer. Expected: a names-only read of the current basis of the same style for this role, or a server answer that names the current revisions; the choice of access is the employer's. Regression test required: e2e, cost officer calculates on a replaced BOM without typing an id.
- REV-1372 [P3] `frontend/src/pages/PricingPage.tsx` (`closedNote`) — the commercial manager sees cost totals but no breakdown. For an estimate with a hidden labour rate the KPI cards tell this role «برای نقش شما بسته است», which is not the reason. Probe with a real commercial manager: this text for the hidden estimate, an amount for the visible one. Expected: decide by `costing.margin.read`, not by `costing.breakdown.read`. Regression test required: unit with margin and without breakdown.
- REV-1373 [P3] `frontend/src/pages/HrSkillsPage.tsx` (`names`, `known`, `AssessDialog`), `frontend/src/pages/HrPay.tsx` — «(غیرفعال)» appears only in the pickers of certificate, training, pay request and groups. The person filter, the skill proposal («person — group»), the lists and the pay decision dialog do not show it. `docs/ui/PHASE_10_UI.md` says "the server decides", but by reading the code `create_pay_request` and `create_certificate` do not look at the status, so the mark is the only guard. Expected: the mark at every choice and in the decision dialog, and a true sentence in the notes. Regression test required: unit.
- REV-1374 [P3] `frontend/src/pages/PricingPage.tsx` (`Versions`), `PricingQuotes.tsx` (`estimateLabel`) — an outdated estimate keeps a green «بازبینی‌شده» in the list and in the choice for an offer, because lists have no `outdated_kinds`. The warning comes only after opening or choosing it. Documented by the implementer. Expected: a mark in the list once the server offers a cheap one; until then a line that says that lists do not show it. Regression test required: with the change.
- REV-1375 [P3] `reports/phase-10/step-5c/REPORT.md:7`, `step-5d/REPORT.md:7` — both headers say "not committed when measured" and name no commit. Expected: 91351c5 and 60d4716. Regression test: none.

EMPLOYER ATTENTION:
- وقتی نسخه تازه BOM یا OPC می‌آید، کارشناس بها باید برآورد تازه بسازد، ولی فهرست این نسخه‌ها برای او باز نیست. آیا فقط شماره و نام نسخه‌های جاری را ببیند (پیشنهاد)، بدون محتوای آن‌ها؟
- آیا برای فردی که دیگر فعال نیست می‌توان درخواست تغییر حقوق ساخت؟ اکنون سامانه جلوی آن را نمی‌گیرد.
- پرسش قبلی باز است: آیا مدیر مالی می‌تواند برآوردی را که همه مبلغ‌هایش پنهان است بازبینی کند؟ اکنون می‌تواند و صفحه این را روشن می‌گوید.
