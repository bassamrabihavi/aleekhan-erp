# PHASE_10 step 10.5f — the basis of an estimate by name (P10-D15), mark of outdated estimates in lists

```
PROJECT: Aleekhan
PHASE: PHASE_10 (work ahead of the formal start)
STEP: 10.5f
COMMIT SHA: 55604e3 (first delivery, measured as working tree on 455fe62); rework of section 6: working tree on 12ba9c2
BRANCH/PR: claude/project-thread-nqm510
STATUS: done and self-checked; waits for the orchestrator and the review
TIME OF REPORT (UTC): 2026-12-24
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm; no private source used; every value is synthetic and labelled
```

## 1. Scope
The UI of 10.3f (contract 10.9.0-draft). P10-D15 is PROVISIONAL (DEC-068 default). No backend, migration, dependency or permission change.

| Point | Result |
|---|---|
| REV-1371: «مبنای دیگر» | One list on `/costing/estimate-bases` with a search on the server and «موارد بیشتر», instead of two lists and typed ids. `pickBom` and `pickOpc` are removed. Only a row in sight can be used; a refused list is an error with a retry |
| REV-1371: outdated by a style, BOM or OPC revision | The page finds the present basis of the same style, names its BOM and OPC and offers «محاسبه دوباره با مبنای جاری». The quantity is kept; one request for a double click. Empty answer: «این استایل اکنون مبنای تأییدشده‌ای ندارد». A failed question can be asked again and is not shown as «none» |
| `basis` by name | In the field «مبنای فنی» and in «ردیف‌های محاسبه» of the opened estimate; absent = short ids as before |
| REV-1374 | «قدیمی» for `known_outdated: true` in the versions table, in the choice of an estimate for an offer and at an offer that is still open; nothing for `false`. Both places say that only certain cases have the mark. The opened estimate goes by its own `outdated_kinds` |

## 2. Measured tree and checks
Worktree at `455fe62` plus the uncommitted `frontend/` files. sha256 of `git diff HEAD -- frontend backend`: `2bfd74bd51ac…`, the same before the first and after the last
command. **Not a clean-commit run.**

| Command (from `frontend/`) | Outcome | Log |
|---|---|---|
| `npm run lint` | exit 0 | `logs/lint.log` |
| `npm run typecheck` | exit 0 | `logs/typecheck.log` |
| `npm test`: 17 files, 314 passed | exit 0 | `logs/vitest.log` |
| `npm run build` | exit 0 | `logs/build.log` |
| `python3 e2e/fidelity/tools/p10_fit_css.py --check` | exit 0 | `logs/fit_css_check.log` |
| `bash scripts/e2e.sh` with `e2e/phase10.spec.ts`: 20 passed, backend-down 1 passed | exit 0 | `logs/e2e.log` |
| `FIDELITY_ENFORCE=1 FIDELITY_PAGES=34,35,38 bash scripts/fidelity.sh`: 24 rows x 4 widths, all >= 95 | exit 0 | `logs/fidelity_all.log` |

- **e2e PRICE-03 (REV-1371):** a real cost officer searches a basis, picks it with the keyboard, calculates; its BOM is replaced; he calculates again on the present one. The two requests carry
  the old and the new BOM id, no id is typed and nothing under `/engineering/` is asked for. The old estimate is marked in the list and in the offer of a real commercial officer, the
  fresh one is not. Then the BOM ends without another one. axe and four widths. **The BOM is replaced by a seed step in the test database, not through the pages of PHASE_04.**
- **Failed runs before that:** the first e2e run failed on a mistake in the new test (it took the wrong estimate for the new one). The second found a real fault: the name of the present
  basis was hidden on small screens (`logs/e2e_failed_basis_hidden_on_small_screens.log`); fixed. One new unit test failed after a change of the text order; its pattern was corrected.
- **Unit tests replaced, not only added:** the typed-id test of REV-1225 and the three «another basis is asked for» tests of 10.5c described the behaviour that this step removes.

Two states of page 34 are new, so it has sixteen: `34-replaced` (seeded) and `34-nobasis` (simulated empty answer).

| Page | 1440 | 1180 | 768 | 390 | min |
|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 97.0 | 98.1 | 97.7 | 98.2 | 97.0 |
| 34-new COMPLETE, made through the UI, not reviewed | 97.0 | 98.0 | 97.7 | 98.2 | 97.0 |
| 34-toman the estimate of 34, amounts shown in toman | 97.1 | 98.1 | 97.7 | 98.2 | 97.1 |
| 34-labour INCOMPLETE: no labour rate | 97.2 | 98.0 | 97.5 | 98.2 | 97.2 |
| 34-overhead INCOMPLETE: no overhead rate | 97.0 | 98.0 | 97.5 | 98.0 | 97.0 |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 97.0 | 98.0 | 97.4 | 98.0 | 97.0 |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.2 | 98.1 | 97.6 | 98.2 | 97.2 |
| 34-hidden finance manager, hidden labour rate: no amount | 95.3 | 96.1 | 97.8 | 98.5 | 95.3 |
| 34-commercial commercial officer, no breakdown | 96.7 | 97.7 | 97.3 | 98.0 | 96.7 |
| 34-outdated outdated: a price and a rate were replaced | 97.4 | 98.5 | 97.9 | 98.5 | 97.4 |
| 34-outdated-fin finance manager, outdated, review closed | 95.5 | 96.5 | 97.9 | 98.6 | 95.5 |
| 34-replaced outdated: a newer BOM revision, calculate on the present basis | 97.0 | 98.3 | 97.6 | 95.8 | 95.8 |
| 34-nobasis [simulated] outdated, the style has no approved basis now | 97.0 | 98.3 | 97.6 | 95.8 | 95.8 |
| 34-empty [simulated] no estimate and no quote yet | 96.8 | 97.6 | 98.1 | 98.1 | 96.8 |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.2 | 98.3 | 97.8 | 98.1 | 97.2 |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.3 | 98.2 | 97.7 | 98.1 | 97.3 |
| 35 گزارش‌ها و داشبورد مدیریتی | 97.4 | 98.0 | 98.3 | 98.7 | 97.4 |
| 38 HR officer, list not asked for | 97.3 | 97.7 | 98.1 | 98.2 | 97.3 |
| 38-list HR officer, list of requests | 97.1 | 97.4 | 97.7 | 97.7 | 97.1 |
| 38-pm production manager, list not asked for | 97.3 | 97.8 | 98.3 | 98.2 | 97.3 |
| 38-pm-list production manager, requests at his stage | 96.8 | 97.2 | 97.9 | 97.9 | 96.8 |
| 38-hrm-list HR manager, list of requests | 96.4 | 96.9 | 97.7 | 97.9 | 96.4 |
| 38-owner-list owner, list of requests | 96.9 | 97.6 | 98.0 | 97.9 | 96.9 |
| 38-run [simulated] only hr.labour_rate.run | 97.5 | 98.0 | 98.5 | 98.5 | 97.5 |

No weight, threshold or tolerance was changed. Other pages and the e2e suites of other phases were not run: no file shared with them changed.

## 3. Limits
- Estimates that were not opened stand in the field «مبنای فنی» with short ids: the list answer has no names of the basis. A basis chosen there may be replaced; the page
  says so only after the calculation, when the new estimate is outdated.
- `known_outdated: false` is no proof; opening the estimate decides.
- Finance and the commercial roles see ids as before.

## 4. Open
- P10-D15 is provisional. If the employer answers «stay closed», the list is refused and the former id fields must come back.
- An outdated estimate whose style has no approved basis has no next step on this page; engineering has to approve one.

## 5. Rollback
Revert the commit of this step (frontend, `docs/ui/PHASE_10_UI.md`, this folder).

## 6. Rework: `REVIEW.md` REV-1416 to REV-1419, and the search of 10.3g

| Issue | Result |
|---|---|
| REV-1416 | Fixed. Enter in the search box searches at once and never uses a row; while the typed word is not the searched one, nothing can be used |
| REV-1417 | Fixed. No row of an earlier opening or search is kept. An error stands above the rows with a retry. After a failed or while a repeated question is awaited the rows cannot be used, and the page says that the list is not fresh. A failed «موارد بیشتر» leaves the good rows usable |
| REV-1418 | Fixed. The mark stands at the number in the first column; on a phone it is under the number, because beside it it pushed the unit cost out of sight (seen in the first screenshot). The field «مبنای فنی» still cuts the long name at 390; the full name is in «ردیف‌های محاسبه» |
| REV-1419 | Fixed: 55604e3 in the header and in `REPORT.json` |
| 10.3g | The hint of the picker says: one or more words, also of the type and category, Persian digits |

Each of the three unit tests of REV-1416 and REV-1417 was seen to fail with its fix taken out (tried by hand, no log). PRICE-03 now searches with several words and Persian digits, presses Enter, and
checks at 390 that the mark and the unit cost are inside the visible part of the table.

Checks: worktree at `12ba9c2` (with PHASE_06) plus the uncommitted `frontend/` files, sha256 of `git diff HEAD -- frontend backend` `bffc7ac973a8…`, the same before the first and after the last
command. **Not a clean-commit run.**

| Command (from `frontend/`) | Outcome | Log |
|---|---|---|
| `npm run lint` | exit 0 | `logs/rework/lint.log` |
| `npm run typecheck` | exit 0 | `logs/rework/typecheck.log` |
| `npm test`: 20 files, 354 passed | exit 0 | `logs/rework/vitest.log` |
| `npm run build` | exit 0 | `logs/rework/build.log` |
| `python3 e2e/fidelity/tools/p10_fit_css.py --check` | exit 0 | `logs/rework/fit_css_check.log` |
| `bash scripts/e2e.sh` with `e2e/phase10.spec.ts`: 20 passed, backend-down 1 passed | exit 0 | `logs/rework/e2e.log` |
| `FIDELITY_ENFORCE=1 bash scripts/fidelity.sh`: 34 pages, 55 result rows x 4 widths, all >= 95 | exit 0 | `logs/rework/fidelity_all.log` |

| Page | 1440 | 1180 | 768 | 390 | min |
|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 96.9 | 98.0 | 97.5 | 98.2 | 96.9 |
| 34-new COMPLETE, made through the UI, not reviewed | 96.9 | 98.0 | 97.5 | 98.2 | 96.9 |
| 34-toman the estimate of 34, amounts shown in toman | 96.9 | 98.0 | 97.5 | 98.2 | 96.9 |
| 34-labour INCOMPLETE: no labour rate | 97.1 | 98.0 | 97.4 | 98.2 | 97.1 |
| 34-overhead INCOMPLETE: no overhead rate | 97.0 | 98.0 | 97.4 | 98.0 | 97.0 |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 97.0 | 98.0 | 97.3 | 97.9 | 97.0 |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.0 | 98.0 | 97.4 | 98.2 | 97.0 |
| 34-hidden finance manager, hidden labour rate: no amount | 95.2 | 96.0 | 97.6 | 98.5 | 95.2 |
| 34-commercial commercial officer, no breakdown | 96.7 | 97.7 | 97.3 | 98.1 | 96.7 |
| 34-outdated outdated: a price and a rate were replaced | 97.3 | 98.5 | 97.7 | 98.5 | 97.3 |
| 34-outdated-fin finance manager, outdated, review closed | 95.4 | 96.5 | 97.7 | 98.5 | 95.4 |
| 34-replaced outdated: a newer BOM revision, calculate on the present basis | 96.9 | 98.3 | 97.5 | 95.7 | 95.7 |
| 34-nobasis [simulated] outdated, the style has no approved basis now | 96.9 | 98.3 | 97.5 | 95.7 | 95.7 |
| 34-empty [simulated] no estimate and no quote yet | 96.8 | 97.6 | 98.1 | 98.1 | 96.8 |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.1 | 98.2 | 97.6 | 98.1 | 97.1 |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.1 | 98.1 | 97.5 | 98.0 | 97.1 |
| 35 گزارش‌ها و داشبورد مدیریتی | 97.4 | 98.0 | 98.3 | 98.7 | 97.4 |
| 37 عملکرد کارکنان و خطوط | 97.1 | 97.7 | 97.7 | 97.7 | 97.1 |
| 38 HR officer, list not asked for | 97.3 | 97.7 | 98.1 | 98.2 | 97.3 |
| 38-list HR officer, list of requests | 97.1 | 97.4 | 97.7 | 97.7 | 97.1 |
| 38-pm production manager, list not asked for | 97.3 | 97.8 | 98.3 | 98.2 | 97.3 |
| 38-pm-list production manager, requests at his stage | 96.7 | 97.2 | 97.9 | 97.9 | 96.7 |
| 38-hrm-list HR manager, list of requests | 96.5 | 97.0 | 97.7 | 97.9 | 96.5 |
| 38-owner-list owner, list of requests | 96.9 | 97.6 | 98.0 | 97.9 | 96.9 |
| 38-run [simulated] only hr.labour_rate.run | 97.5 | 98.0 | 98.5 | 98.5 | 97.5 |

Pages of the earlier phases after the merge:

| Page | 1440 | 1180 | 768 | 390 | min |
|---|---|---|---|---|---|
| 01 مرکز کنترل سریال — نمای خلاصه (hand spec) | 95.9 | 95.7 | 95.8 | 95.7 | 95.7 |
| 02 مرکز کنترل سریال — تب سفارش (hand spec) | 96.3 | 96.1 | 95.8 | 95.9 | 95.8 |
| 04 ردیابی محصولات و استایل‌ها | 96.6 | 96.7 | 95.8 | 95.9 | 95.8 |
| 29 ثبت سفارش و کدگذاری | 98.1 | 98.4 | 97.9 | 97.6 | 97.6 |
| 33 تغییرات سفارش | 97.9 | 95.7 | 98.8 | 98.3 | 95.7 |
| 07 استخراج و شناسایی تیغه از DXF | 97.7 | 97.2 | 97.4 | 96.1 | 96.1 |
| 08 بانک تیغه‌ها و کدگذاری راهکاران | 97.2 | 97.3 | 97.2 | 96.7 | 96.7 |
| 09 پرونده فنی و سوابق تیغه | 96.1 | 95.7 | 96.3 | 95.4 | 95.4 |
| 10 درخواست ساخت و پیگیری تأمین تیغه | 96.2 | 96.5 | 96.3 | 96.0 | 96.0 |
| 11 بانک کلیشه‌ها و کنترل مشخصات | 97.2 | 97.0 | 96.9 | 96.9 | 96.9 |
| 12 پرونده فنی و گردش تأیید کلیشه | 96.8 | 96.5 | 96.3 | 95.4 | 95.4 |
| 13 مدیریت مقر و جیگ (hand spec) | 96.0 | 95.4 | 95.6 | 95.4 | 95.4 |
| 14 نقشه و عملیات لیویس (hand spec) | 96.8 | 96.3 | 95.8 | 95.4 | 95.4 |
| 17 بسته فنی و آزادسازی مهندسی (hand spec) | 97.0 | 96.5 | 95.7 | 96.3 | 95.7 |
| 05 برگه تولید پویا PRD.Form | 96.5 | 96.6 | 96.0 | 95.2 | 95.2 |
| 06 فهرست قطعات برش listGH | 97.3 | 96.9 | 96.7 | 96.1 | 96.1 |
| 15 ویرایشگر BOM و کنترل معنایی (hand spec) | 96.5 | 96.5 | 95.6 | 95.8 | 95.6 |
| 16 مسیر عملیات و OPC (hand spec) | 95.6 | 95.8 | 95.2 | 96.1 | 95.2 |
| 03 اتاق کنترل برنامه‌ریزی | 97.2 | 97.2 | 96.7 | 96.2 | 96.2 |
| 30 برنامه سفارش‌های فصلی، ماهانه و هفتگی | 97.8 | 98.4 | 97.6 | 98.5 | 97.6 |
| 31 زمان‌بندی تفصیلی و صف عملیات | 97.1 | 97.8 | 98.3 | 98.7 | 97.1 |
| 32 شبیه‌ساز ظرفیت و تخصیص منابع | 96.9 | 97.1 | 97.4 | 97.6 | 96.9 |
| 51 نگهداری ماشین‌ها و کالیبراسیون | 96.7 | 97.6 | 97.8 | 97.4 | 96.7 |
| 49 موجودی، شمارش دوره‌ای و مرجوعی مواد | 97.7 | 95.3 | 96.0 | 95.5 | 95.3 |
| 18 جداسازی و رزرو مواد (hand spec) | 96.5 | 95.5 | 95.6 | 95.3 | 95.3 |
| 19 کسری‌ها و پرونده GAP (hand spec) | 95.8 | 95.5 | 96.0 | 95.3 | 95.3 |
| 20 نیازسنجی و تأمین تجمیعی (hand spec) | 95.7 | 95.6 | 95.4 | 95.7 | 95.4 |
| 24 تضمین کیفیت مواد و قرنطینه (QA) (hand spec) | 96.4 | 96.0 | 95.8 | 96.0 | 95.8 |
| 43 مرکز ورود فایل‌های راهکاران | 97.7 | 98.3 | 95.4 | 96.3 | 95.4 |
| 44 مرکز مغایرت و تطبیق اطلاعات | 96.8 | 97.5 | 97.6 | 97.6 | 96.8 |

No weight, threshold or tolerance was changed here. The merge itself brought changes of the harness from PHASE_06 (`score.ts`, `fidelity.spec.ts`); they are not part of this step.
The e2e suites of other phases were not run on the merged tree.
