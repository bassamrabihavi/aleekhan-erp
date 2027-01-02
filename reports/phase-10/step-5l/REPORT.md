# PHASE_10 step 10.5l — pay requests in the decision inbox, corrections after the review of 10.5k

```
PROJECT: Aleekhan
PHASE: PHASE_10 (work ahead of the formal start)
STEP: 10.5l
COMMIT SHA: 62bfc882 (base c13be066; this step was measured uncommitted, the orchestrator enters its commit)
BRANCH/PR: claude/project-thread-nqm510
STATUS: done and self-checked; waits for the server part 10.3t, the orchestrator and the review
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm; no private source used; every value is synthetic and labelled
```

## 1. Scope
Only `frontend/`, `docs/ui/PHASE_10_UI.md` and this report. No backend, migration, dependency or permission change.

| Point | Result | Test |
|---|---|---|
| REV-1642 | The next step of `QUOTE_RENEWAL_USED` compares with the offer issued just before for the same customer, style and quantity (10.3s). The rule no longer says «با همان ارقام»: it says that the selling price changes nothing, and that the estimate must be calculated after the renewal | unit; browser QUOTE-02 (first sentence of the rule and the fresh estimate, refusal of the real server) |
| REV-1641 | The latest answer of the session sets the end, also an earlier one. A late answer to an older question is ignored | unit: window lowered while amounts are open, with a late older answer |
| REV-1643 | The dialog of the code has no number of minutes | unit |
| REV-1530 | Page 39: kind in Persian, number and time of `PAY_CHANGE_DECIDE` and `PAY_CANCELLATION_DECIDE`, link to page 38, which asks for the code. No requester line for pay, and none for any item without a requester | unit; browser INBOX-01 **[simulated answer]** |
| Unknown kind or record | «تصمیمی از نوع دیگر» with number and time, no raw code, no link | unit, INBOX-01 |

**Changes that follow from REV-1530**
- `hr.payroll_request.decide` now opens page 39, its tab and its menu entry. Production manager, HR manager and deputies could otherwise not see the inbox. The server still decides what is in it.
- The tab and its heading are called «تصمیم‌های منتظر من» for everybody; the old name listed orders, changes and codes.
- After a decision on page 38 the inbox is read again.

## 2. Measured tree and checks
Worktree of c13be066 with the delivered `frontend/`. sha256 of `git diff HEAD -- frontend backend`: `257feaca33d5…` before and after all runs. **Not a clean-commit run.**

| Command (from `frontend/`) | Outcome | Log |
|---|---|---|
| `npm run lint` | exit 0 | `logs/lint.log` |
| `npm run typecheck` | exit 0 | `logs/typecheck.log` |
| `npm test`: 23 files, 436 passed | exit 0 | `logs/vitest.log` |
| `npm run build` | exit 0 | `logs/build.log` |
| `p10_fit_css.py --check` | exit 0 | `logs/fit_css_check.log` |
| `scripts/e2e.sh`, `e2e/phase01.spec.ts --trace off`: 11 passed, backend-down 1 passed | exit 0 | `logs/e2e_phase01.log` |
| `scripts/e2e.sh`, `e2e/phase02.spec.ts --trace off` (the inbox with real orders, changes and code rules): 10 passed, backend-down 1 passed | exit 0 | `logs/e2e_phase02.log` |
| `scripts/e2e.sh`, `e2e/phase10.spec.ts --trace off`: 26 passed, backend-down 1 passed | exit 0 | `logs/e2e_phase10.log` |
| `scripts/fidelity.sh`, pages 34, 35, 37, 38: 30 rows x 4 widths, all >= 95 | exit 0 | `logs/fidelity.log`, `fidelity/BASELINE.md` |

- On the old source the 5 new or changed unit tests fail (`logs/new_tests_on_old_source.log`).
- No browser suite failed in this step; each ran once.

## 3. Fidelity
Lowest cell: **95.2%** (`34-hidden`). Page 39 is not in the harness: axe and pictures at four widths.
`38-deputy-list` rose from 95.4% to 96.9%, because the menu of a deputy has one entry more.

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 96.9% | 98.0% | 97.5% | 98.2% | 96.9% | yes |
| 34-new COMPLETE, made through the UI, not reviewed | 96.9% | 97.9% | 97.5% | 98.2% | 96.9% | yes |
| 34-toman the estimate of 34, amounts shown in toman | 96.9% | 98.0% | 97.5% | 98.2% | 96.9% | yes |
| 34-labour INCOMPLETE: no labour rate | 97.1% | 97.9% | 97.4% | 98.2% | 97.1% | yes |
| 34-overhead INCOMPLETE: no overhead rate | 97.0% | 98.0% | 97.4% | 98.1% | 97.0% | yes |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 96.9% | 98.0% | 97.4% | 98.0% | 96.9% | yes |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.0% | 98.0% | 97.4% | 98.2% | 97.0% | yes |
| 34-hidden finance manager, hidden labour rate: no amount | 95.2% | 96.1% | 97.6% | 98.5% | 95.2% | yes |
| 34-owner owner, his estimate to review, amounts not shown yet | 95.7% | 96.5% | 96.0% | 96.8% | 95.7% | yes |
| 34-owner-finance owner, an estimate that Finance reviews | 95.9% | 96.9% | 96.1% | 96.7% | 95.9% | yes |
| 34-owner-open owner, the same estimate after a fresh MFA | 96.0% | 96.8% | 96.1% | 96.8% | 96.0% | yes |
| 34-commercial commercial officer, no breakdown | 96.7% | 97.7% | 97.3% | 98.0% | 96.7% | yes |
| 34-outdated outdated: a price and a rate were replaced | 97.3% | 98.5% | 97.7% | 98.5% | 97.3% | yes |
| 34-outdated-fin finance manager, outdated, review closed | 95.4% | 96.5% | 97.7% | 98.5% | 95.4% | yes |
| 34-replaced outdated: a newer BOM revision, calculate on the present basis | 97.0% | 98.2% | 97.4% | 95.7% | 95.7% | yes |
| 34-estimated COMPLETE, an estimated time standard | 96.9% | 97.9% | 97.4% | 98.2% | 96.9% | yes |
| 34-nobasis [simulated] outdated, the style has no approved basis now | 96.9% | 98.3% | 97.5% | 95.7% | 95.7% | yes |
| 34-empty [simulated] no estimate and no quote yet | 96.9% | 97.6% | 98.1% | 98.1% | 96.9% | yes |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.1% | 98.2% | 97.6% | 98.1% | 97.1% | yes |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.1% | 98.1% | 97.5% | 98.1% | 97.1% | yes |
| 35 گزارش‌ها و داشبورد مدیریتی | 97.4% | 98.0% | 98.3% | 98.7% | 97.4% | yes |
| 37 عملکرد کارکنان و خطوط | 97.1% | 97.7% | 97.7% | 97.7% | 97.1% | yes |
| 38 HR officer, list not asked for | 97.3% | 97.7% | 98.1% | 98.2% | 97.3% | yes |
| 38-list HR officer, list of requests | 97.3% | 97.8% | 97.7% | 97.9% | 97.3% | yes |
| 38-pm production manager, list not asked for | 97.9% | 98.1% | 98.7% | 98.6% | 97.9% | yes |
| 38-pm-list production manager, requests at his stage | 97.4% | 97.5% | 98.3% | 98.3% | 97.4% | yes |
| 38-hrm-list HR manager, list of requests | 97.0% | 97.3% | 97.7% | 98.2% | 97.0% | yes |
| 38-owner-list owner, list of requests | 97.5% | 97.7% | 98.4% | 98.5% | 97.5% | yes |
| 38-deputy-list deputy of the production manager, the request about him | 96.9% | 97.0% | 98.4% | 98.4% | 96.9% | yes |
| 38-run [simulated] only hr.labour_rate.run | 98.1% | 98.2% | 98.9% | 98.9% | 98.1% | yes |

## 4. Open, limits, doubts
- **Open: a browser test of the inbox with the real answer of 10.3t.** The pages were built on a made answer with the fields of the brief; the unfinished work of 10.3t was read and uses the same kinds, entity and null requester.
- **Merge with 10.3t, not before.** Without it a pay decider opens the new tab and reads «تصمیمی منتظر شما نیست», which can be false.
- The link leads to the list of page 38, not to the one request: the number has to be found there after «نمایش فهرست». The card says so.
- Not run: the other browser suites, fidelity of other pages (the menu entry is new there for pay deciders), a clean-commit run.
- The renewal rule and the inbox kinds are PROVISIONAL (DEC-068 default).
