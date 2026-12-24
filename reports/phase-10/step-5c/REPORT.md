# PHASE_10 step 10.5c — UI for outdated estimates and inactive customers (10.3d)

```
PROJECT: Aleekhan
PHASE: PHASE_10 (work ahead of the formal start)
STEP: 10.5c
COMMIT SHA: 91351c5 (measured before the commit as working tree on 1b502d4)
BRANCH/PR: claude/project-thread-nqm510
STATUS: done and self-checked; waits for the orchestrator and the review
TIME OF REPORT (UTC): 2026-12-24
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm; no private source used; every value is synthetic and labelled
```

## 1. Scope
- **Page 34:** «این برآورد قدیمی است؛ عوض شده: …» with the kinds in Persian; review disabled with the reason; one button «محاسبه دوباره با همین مبنا و
  تعداد». It is the button of the form while nothing in it is edited. With another style, BOM or OPC revision in force it is closed and asks for «مبنای دیگر»,
  because the server would accept the old basis and the result would be outdated again. The price card says «قدیمی» instead of «معتبر».
- **Offers:** new draft, new revision, review and issue open the estimate and warn early where the role holds `costing.estimate.read`.
- **Refusals:** `ESTIMATE_OUTDATED` shows one line per kind and the next step; `MASTER_NOT_ACTIVE` says that the customer is not active. «نرخ» stays general.
- **Freshness:** after such a refusal, and after the approval of a rate or material price, the estimates are read again.
- **Texts:** no text of these pages or of `docs/ui` said "to be confirmed" about Finance and pay. The confirmation is now noted in `docs/ui/PHASE_10_UI.md`.
- **Found on the way:** the link to more versions stood below the table and made the page longer from the 16th version on; it is now the last row of the table.

Shared file changed: `src/components/ActionError.tsx` (field of `ESTIMATE_OUTDATED` as a Persian name). No backend, migration, dependency or permission change.

## 2. Measured tree and checks
Worktree at `1b502d4` plus the uncommitted `frontend/` files. sha256 of `git diff HEAD -- frontend backend`: `09a093937dc0…`, the same before the first and
after the last command. **Not a clean-commit run.**

| Command (from `frontend/`) | Outcome | Log |
|---|---|---|
| `npm run lint` | exit 0 | `logs/lint.log` |
| `npm run typecheck` | exit 0 | `logs/typecheck.log` |
| `npm test`: 17 files, 280 passed | exit 0 | `logs/vitest.log` |
| `npm run build` | exit 0 | `logs/build.log` |
| `python3 e2e/fidelity/tools/p10_fit_css.py --check` | exit 0 | `logs/fit_css_check.log` |
| `bash scripts/e2e.sh` with `e2e/phase10.spec.ts`: 18 passed, backend-down 1 passed | exit 0 | `logs/e2e.log` |
| `FIDELITY_ENFORCE=1 bash scripts/fidelity.sh`: 34 pages, 52 result rows x 4 widths, all >= 95 | exit 0 | `logs/fidelity_all.log` |

New e2e QUOTE-02: an offer is drafted and reviewed; supply replaces the price through the UI; the issue is refused with «قیمت مواد»; Finance cannot review the
other estimate of that basis; the cost officer calculates again (a double click is one request); a new revision on the fresh estimate is issued.

Failed runs before that:
- `logs/fidelity_first_run_page34_failed.log`, `logs/fidelity_second_run_page34_failed.log`: the warning pushed the panels down (lowest cell 93.0, then
  94.6). It is now one line, taken from the scrolling cost table. No weight, threshold or tolerance was changed.
- `logs/e2e_failed_test_filter.log`: a filter for the quantity 750 also matched a cost figure of the new synthetic rows; it now matches the cell exactly.

| Page | 1440 | 1180 | 768 | 390 | min |
|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 97.1 | 98.1 | 97.8 | 98.1 | 97.1 |
| 34-new COMPLETE, made through the UI, not reviewed | 97.1 | 98.1 | 97.8 | 98.2 | 97.1 |
| 34-labour INCOMPLETE: no labour rate | 97.2 | 98.1 | 97.6 | 98.1 | 97.2 |
| 34-overhead INCOMPLETE: no overhead rate | 97.1 | 98.1 | 97.6 | 98.0 | 97.1 |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 97.1 | 98.1 | 97.5 | 97.9 | 97.1 |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.2 | 98.1 | 97.6 | 98.1 | 97.2 |
| 34-hidden finance manager, hidden labour rate: no amount | 95.3 | 96.2 | 97.9 | 98.4 | 95.3 |
| 34-commercial commercial officer, no breakdown | 96.8 | 97.8 | 97.4 | 98.0 | 96.8 |
| 34-outdated outdated: a price and a rate were replaced | 97.5 | 98.6 | 98.0 | 98.4 | 97.5 |
| 34-outdated-fin finance manager, outdated, review closed | 95.6 | 96.6 | 98.0 | 98.5 | 95.6 |
| 34-empty [simulated] no estimate and no quote yet | 96.8 | 97.6 | 98.1 | 98.1 | 96.8 |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.3 | 98.4 | 97.9 | 98.0 | 97.3 |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.3 | 98.2 | 97.7 | 98.0 | 97.3 |
| 35 گزارش‌ها و داشبورد مدیریتی | 97.4 | 98.0 | 98.3 | 98.7 | 97.4 |
| 37 عملکرد کارکنان و خطوط | 97.1 | 97.7 | 97.7 | 97.7 | 97.1 |
| 38 HR officer, list not asked for | 97.0 | 97.6 | 98.3 | 98.2 | 97.0 |
| 38-list HR officer, list of requests | 96.8 | 97.3 | 98.0 | 98.0 | 96.8 |
| 38-pm production manager, list not asked for | 97.3 | 97.8 | 98.3 | 98.2 | 97.3 |
| 38-pm-list production manager, requests at his stage | 96.7 | 97.2 | 97.9 | 98.0 | 96.7 |
| 38-hrm-list HR manager, list of requests | 96.3 | 96.8 | 97.9 | 98.1 | 96.3 |
| 38-owner-list owner, list of requests | 96.9 | 97.6 | 98.0 | 98.2 | 96.9 |
| 38-run [simulated] only hr.labour_rate.run | 97.5 | 98.0 | 98.5 | 98.5 | 97.5 |

The other 30 pages: lowest cell page 16 at 768 with 95.0, then 24 and 05 at 390 with 95.1. `fidelity/shots` holds the pictures of pages 34 and 38 only, `screenshots` those of
estimates and offers.

## 3. Limits
- `34-overhead` and `34-inputs` are now also outdated: the overhead rate exists since the day after. The seed moved its first day to yesterday, so that an estimate of
  yesterday can be complete.
- `MASTER_NOT_ACTIVE` is covered by a unit test only, `RATE`, `BOM` and the other kinds by unit tests and fidelity states; the e2e flow replaces a price.
- `34-empty`, `34-all`, `34-old` and `38-run` are simulated answers. The e2e suites of other phases were not run.

## 4. Open
- Lists carry no `outdated_kinds`: an outdated estimate is seen only after it is opened or chosen.
- The commercial roles cannot calculate; they are sent to the cost officer. Nobody is notified when an estimate of an open offer becomes outdated.
- The open points of `../step-5b/REPORT.md` stay.

## 5. Rollback
Revert the commit of this step (frontend, `docs/ui/PHASE_10_UI.md`, this folder).
