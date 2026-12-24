# PHASE_10 step 10.5e — toman for reading (P10-D2)

```
PROJECT: Aleekhan
PHASE: PHASE_10 (work ahead of the formal start)
STEP: 10.5e
COMMIT SHA: e612bec and 9625a13 (first delivery, measured as working tree on 34384a8); rework of section 6: working tree on 7a083de
BRANCH/PR: claude/project-thread-nqm510
STATUS: done and self-checked; waits for the orchestrator and the review
TIME OF REPORT (UTC): 2026-12-24
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm; no private source used; every value is synthetic and labelled
```

## 1. Scope
- **The choice.** «واحد پول» of page 34 stands where the mockup has it and is now usable, also for readers who may not calculate. It counts for page 34, offers, rates,
  material prices and page 35 (there only for a metric in «ریال»; none exists yet). Rates and material prices have the same field, because supply never opens page 34.
- **Remembered** in this browser (`aleekhan.money.unit`), as this frontend does for the pin of the menu. It stays after a logout and holds no data.
- **Arithmetic** on decimal text: the point moves one digit to the left, nothing is rounded. The choice is never sent.
- **Entry** stays in rial with both readings beside it: «۶۱٬۰۰۵ ریال (۶٬۱۰۰٫۵ تومان)». The dialogs that decide a rate or material price, or review or issue an offer, show both too.
- **Always rial:** an offer that is issued, expired, replaced or withdrawn, its margin and its row in the versions table; pay on page 38. The PHASE_10 pages have no export.
- **Texts** that waited for P10-D2 are removed (`labels10.ts`, `PricingPage.tsx`, `docs/ui/PHASE_10_UI.md`).

No backend, migration, dependency or permission change.

## 2. Measured tree and checks
Worktree at `34384a8` plus the uncommitted `frontend/` files. sha256 of `git diff HEAD -- frontend backend`: `9b5b682c2ee0…`, the same before the first and
after the last command. **Not a clean-commit run.**

| Command (from `frontend/`) | Outcome | Log |
|---|---|---|
| `npm run lint` | exit 0 | `logs/lint.log` |
| `npm run typecheck` | exit 0 | `logs/typecheck.log` |
| `npm test`: 17 files, 303 passed | exit 0 | `logs/vitest.log` |
| `npm run build` | exit 0 | `logs/build.log` |
| `python3 e2e/fidelity/tools/p10_fit_css.py --check` | exit 0 | `logs/fit_css_check.log` |
| `bash scripts/e2e.sh` with `e2e/phase10.spec.ts`: 19 passed, backend-down 1 passed | exit 0 | `logs/e2e.log` |
| `FIDELITY_ENFORCE=1 bash scripts/fidelity.sh`: 34 pages, 53 result rows x 4 widths, all >= 95 | exit 0 | `logs/fidelity_all.log` |

- **Unit:** 18-digit and larger amounts, four decimals, less than one toman, negative margin, text that is no number; the unit of each amount; nothing asked from or sent to
  the server; issued and withdrawn offers; entry; another tab; page 35; pay.
- **e2e CUR-01:** choice on page 34, reload, rates, entry, no request with the choice in it, a withdrawn offer in rial, axe.
- **Failed run before that:** `logs/fidelity_failed_state_count.log`. The harness counts the states of page 34 and still expected 13. It is now 14; the synthetic MFA secrets
  are removed from that log.

| Page | 1440 | 1180 | 768 | 390 | min |
|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 97.1 | 98.1 | 97.8 | 98.1 | 97.1 |
| 34-new COMPLETE, made through the UI, not reviewed | 97.1 | 98.1 | 97.8 | 98.2 | 97.1 |
| 34-toman the estimate of 34, amounts shown in toman | 97.1 | 98.2 | 97.8 | 98.1 | 97.1 |
| 34-labour INCOMPLETE: no labour rate | 97.2 | 98.1 | 97.6 | 98.1 | 97.2 |
| 34-overhead INCOMPLETE: no overhead rate | 97.1 | 98.1 | 97.6 | 98.0 | 97.1 |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 97.1 | 98.1 | 97.5 | 97.9 | 97.1 |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.2 | 98.1 | 97.6 | 98.1 | 97.2 |
| 34-hidden finance manager, hidden labour rate: no amount | 95.3 | 96.2 | 97.9 | 98.4 | 95.3 |
| 34-commercial commercial officer, no breakdown | 96.8 | 97.7 | 97.4 | 98.0 | 96.8 |
| 34-outdated outdated: a price and a rate were replaced | 97.5 | 98.6 | 98.0 | 98.4 | 97.5 |
| 34-outdated-fin finance manager, outdated, review closed | 95.6 | 96.6 | 98.0 | 98.5 | 95.6 |
| 34-empty [simulated] no estimate and no quote yet | 96.8 | 97.6 | 98.1 | 98.1 | 96.8 |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.3 | 98.4 | 97.9 | 98.0 | 97.3 |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.3 | 98.2 | 97.8 | 98.0 | 97.3 |
| 35 گزارش‌ها و داشبورد مدیریتی | 97.4 | 98.0 | 98.3 | 98.7 | 97.4 |
| 37 عملکرد کارکنان و خطوط | 97.1 | 97.7 | 97.7 | 97.7 | 97.1 |
| 38 HR officer, list not asked for | 97.3 | 97.7 | 98.1 | 98.2 | 97.3 |
| 38-list HR officer, list of requests | 97.1 | 97.4 | 97.7 | 97.7 | 97.1 |
| 38-pm production manager, list not asked for | 97.3 | 97.8 | 98.3 | 98.2 | 97.3 |
| 38-pm-list production manager, requests at his stage | 96.7 | 97.2 | 97.9 | 97.9 | 96.7 |
| 38-hrm-list HR manager, list of requests | 96.5 | 96.9 | 97.7 | 97.9 | 96.5 |
| 38-owner-list owner, list of requests | 96.9 | 97.6 | 98.0 | 97.9 | 96.9 |
| 38-run [simulated] only hr.labour_rate.run | 97.5 | 98.0 | 98.5 | 98.5 | 97.5 |

The other 30 pages: lowest cell page 16 at 768 with 95.0, then 24 and 05 at 390 with 95.1. No weight, threshold or tolerance was changed.

## 3. Limits
- In toman the column head says «تومان / واحد» where the mockup says «ریال / واحد» (documented in the fidelity README).
- A share per unit that is no whole rial is rounded to a rial, as before, and marked «≈»; the toman figure is that rounded rial divided by 10.
- The conversion on page 35 is covered by a unit test only. The e2e suites of other phases were not run.

## 4. Open
- The choice belongs to the browser, not to the person: on a shared computer the next user sees the last choice. The unit is always written, so no amount is ambiguous.
- The open points of `../step-5d/REPORT.md` stay.

## 5. Rollback
Revert the commit of this step (frontend, `docs/ui/PHASE_10_UI.md`, this folder).

## 6. Rework: `../step-5d/REVIEW.md` REV-1371 to REV-1375

| Issue | Result |
|---|---|
| REV-1371 | **Not built.** Waits for the employer (P10-D15) |
| REV-1372 | Fixed. A reader with margin but without breakdown now reads «در این برآورد نشان داده نمی‌شود» for an estimate without amounts: no claim that the role is closed, and no hint at a rate or at pay. The review dialog is neutral too. Unit test, and CUR-01 with a real commercial manager on a visible and a hidden estimate |
| REV-1373 | Fixed. «(غیرفعال)» stands wherever page 38 names or offers a person: filter, lists, skill proposal, pay box, pay requests. The pay decision dialog says so in a sentence, or says that the status is unknown when the list is closed. The mark informs and does not block. `docs/ui/PHASE_10_UI.md` now says that the server does not check the status. Unit tests |
| REV-1374 | Partly, without a backend change. The opened estimate, if outdated, gets a chip «قدیمی» in its row. A line under the versions table and a hint at the choice for an offer say that lists do not show it and that it is checked on opening. Other outdated estimates stay unmarked in the list until the server offers a mark there |
| REV-1375 | Fixed. The headers of 5c and 5d name 91351c5 and 60d4716, this one names e612bec |

Checks: worktree at `7a083de` plus the uncommitted `frontend/` files, sha256 of `git diff HEAD -- frontend backend` `20d717811d90…`, the same before the first and after the last command.
**Not a clean-commit run.**

| Command (from `frontend/`) | Outcome | Log |
|---|---|---|
| `npm run lint` | exit 0 | `logs/rework/lint.log` |
| `npm run typecheck` | exit 0 | `logs/rework/typecheck.log` |
| `npm test`: 17 files, 308 passed | exit 0 | `logs/rework/vitest.log` |
| `npm run build` | exit 0 | `logs/rework/build.log` |
| `python3 e2e/fidelity/tools/p10_fit_css.py --check` | exit 0 | `logs/rework/fit_css_check.log` |
| `bash scripts/e2e.sh` with `e2e/phase10.spec.ts`: 19 passed, backend-down 1 passed | exit 0 | `logs/rework/e2e.log` |
| `FIDELITY_ENFORCE=1 FIDELITY_PAGES=34,35,38 bash scripts/fidelity.sh`: 22 rows x 4 widths, all >= 95 | exit 0 | `logs/rework/fidelity_all.log` |

An earlier complete run also passed, but the new line had made the versions panel taller: three states of page 34 fell from about 97.6 to 95.2-95.5 at 768.
The versions table now scrolls about 25 px earlier (`p10_fit_css.py`, regenerated CSS), which brought them back; this table is from the run after that.
No weight, threshold or tolerance was changed.

| Page | 1440 | 1180 | 768 | 390 | min |
|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 97.0 | 98.1 | 97.8 | 98.3 | 97.0 |
| 34-new COMPLETE, made through the UI, not reviewed | 97.1 | 98.1 | 97.8 | 98.3 | 97.1 |
| 34-toman the estimate of 34, amounts shown in toman | 97.1 | 98.2 | 97.8 | 98.3 | 97.1 |
| 34-labour INCOMPLETE: no labour rate | 97.2 | 98.1 | 97.6 | 98.2 | 97.2 |
| 34-overhead INCOMPLETE: no overhead rate | 97.1 | 98.0 | 97.5 | 98.0 | 97.1 |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 97.0 | 98.0 | 97.4 | 98.0 | 97.0 |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.2 | 98.1 | 97.6 | 98.2 | 97.2 |
| 34-hidden finance manager, hidden labour rate: no amount | 95.3 | 96.2 | 97.9 | 98.5 | 95.3 |
| 34-commercial commercial officer, no breakdown | 96.7 | 97.7 | 97.4 | 98.1 | 96.7 |
| 34-outdated outdated: a price and a rate were replaced | 97.4 | 98.6 | 97.9 | 98.5 | 97.4 |
| 34-outdated-fin finance manager, outdated, review closed | 95.5 | 96.6 | 97.9 | 98.6 | 95.5 |
| 34-empty [simulated] no estimate and no quote yet | 96.8 | 97.6 | 98.1 | 98.1 | 96.8 |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.2 | 98.4 | 97.9 | 98.1 | 97.2 |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.3 | 98.2 | 97.7 | 98.1 | 97.3 |
| 35 گزارش‌ها و داشبورد مدیریتی | 97.4 | 98.0 | 98.3 | 98.7 | 97.4 |
| 38 HR officer, list not asked for | 97.3 | 97.7 | 98.1 | 98.2 | 97.3 |
| 38-list HR officer, list of requests | 97.1 | 97.4 | 97.7 | 97.7 | 97.1 |
| 38-pm production manager, list not asked for | 97.3 | 97.8 | 98.3 | 98.2 | 97.3 |
| 38-pm-list production manager, requests at his stage | 96.7 | 97.2 | 97.9 | 97.9 | 96.7 |
| 38-hrm-list HR manager, list of requests | 96.4 | 96.9 | 97.7 | 97.9 | 96.4 |
| 38-owner-list owner, list of requests | 96.9 | 97.6 | 98.0 | 97.9 | 96.9 |
| 38-run [simulated] only hr.labour_rate.run | 97.5 | 98.0 | 98.5 | 98.5 | 97.5 |

Limits: only pages 34, 35 and 38 were measured, because no file shared with other phases changed. The e2e suites of other phases were not run. The texts for an inactive person
are covered by unit tests, not by e2e.

Open for the employer: P10-D15; whether a pay request may be made for a person who is no longer active (the server allows it); whether Finance may review an estimate whose amounts are all hidden.
