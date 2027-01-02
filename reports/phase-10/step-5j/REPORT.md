# PHASE_10 step 10.5j — small corrections after the review of 10.5i

```
PROJECT: Aleekhan
PHASE: PHASE_10 (work ahead of the formal start)
STEP: 10.5j
COMMIT SHA: 6e99a929 (base bbe9c00a; this step was measured uncommitted, the orchestrator enters its commit)
BRANCH/PR: claude/project-thread-nqm510
STATUS: done and self-checked; waits for the orchestrator and the review
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm; no private source used; every value is synthetic and labelled
```

## 1. Scope
Frontend, docs/ui, this report and the commit lines of the report of 10.5i. No backend, migration, dependency or permission change.

| Point | Result | Test |
|---|---|---|
| REV-1576 | In the decision about a cancellation nothing is chosen; neither the button nor Enter sends anything until one answer is. The other decisions still start at «تأیید» | unit, browser (PAY-05) |
| REV-1577 | Own stage and deputy of another: the line names both. A reader of pay who is a deputy reads that too | unit |
| REV-1578 | The button and the days left go by the server's date: `last_seen_at` of `GET /auth/session`, the source of REV-1551, read with each list. Not readable: the button is offered, no days are counted, the server decides | unit: computer one day ahead, one day behind, session 503 |
| REV-1579 | No time label on material lines | unit |
| REV-1580 | At 640 px and below a mark under the name: «لغو منتظر تصمیم؛ اجرا از …», «جانشین تعیین نشده», «تصمیم‌گیرنده‌ای نیست» | unit; browser at 390: in sight, not covered (cancellation only) |
| REV-1581 | The helper measures after four equal positions in a row, 100 ms apart | the suite itself |
| REV-1582 | Notes, comment and the commits in the report of 10.5i corrected | – |
| REV-1566 | Page 46, when a deputy role is chosen: he should hold none of the three stages, with the reason. Only a text; the page checks nothing | unit, browser (PHASE_01) |

## 2. Measured tree and checks
Worktree of bbe9c00 with the delivered `frontend/`. sha256 of `git diff HEAD -- frontend backend`: `32ccab579487…` before and after all runs. **Not a clean-commit run.**

| Command (from `frontend/`) | Outcome | Log |
|---|---|---|
| `npm run lint` | exit 0 | `logs/lint.log` |
| `npm run typecheck` | exit 0 | `logs/typecheck.log` |
| `npm test`: 23 files, 421 passed | exit 0 | `logs/vitest.log` |
| `npm run build` | exit 0 | `logs/build.log` |
| `p10_fit_css.py --check` | exit 0 | `logs/fit_css_check.log` |
| `scripts/e2e.sh`, `e2e/phase01.spec.ts --trace off`: 11 passed, backend-down 1 passed | exit 0 | `logs/e2e_phase01.log` |
| `scripts/e2e.sh`, `e2e/phase10.spec.ts --trace off`: 24 passed, backend-down 1 passed | exit 0 | `logs/e2e_phase10.log` |
| `scripts/fidelity.sh`, pages 34, 35, 37, 38: 30 rows x 4 widths, all >= 95 | exit 0 | `logs/fidelity.log`, `fidelity/BASELINE.md` |

- **The new and changed unit tests fail on the old source:** 8 of 8 (`logs/new_tests_on_old_source.log`).
- **First run of the phase10 suite failed** in ERR-01, 3 tests not run (`logs/failed_e2e_phase10_first_run.log`). Cause: the test opened `/pricing`, which shows the first estimate of the latest day. Within one day the order follows the
  estimate number, and its last part is random. This time it was an estimate whose style has no approved basis any more, where the button is rightly closed. The test now opens a named estimate. The page was not changed.

## 3. Fidelity
Lowest cell: **95.3%** (`34-hidden`). Page 46 is not in the harness: axe and pictures at four widths.

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 96.9% | 98.0% | 97.5% | 98.2% | 96.9% | yes |
| 34-new COMPLETE, made through the UI, not reviewed | 96.9% | 97.9% | 97.5% | 98.2% | 96.9% | yes |
| 34-toman the estimate of 34, amounts shown in toman | 97.0% | 98.0% | 97.5% | 98.2% | 97.0% | yes |
| 34-labour INCOMPLETE: no labour rate | 97.1% | 98.0% | 97.4% | 98.2% | 97.1% | yes |
| 34-overhead INCOMPLETE: no overhead rate | 97.0% | 98.0% | 97.4% | 98.0% | 97.0% | yes |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 97.0% | 98.0% | 97.4% | 98.0% | 97.0% | yes |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.1% | 98.0% | 97.4% | 98.2% | 97.1% | yes |
| 34-hidden finance manager, hidden labour rate: no amount | 95.3% | 96.1% | 97.6% | 98.5% | 95.3% | yes |
| 34-owner owner, his estimate to review, amounts not shown yet | 95.7% | 96.5% | 96.0% | 96.8% | 95.7% | yes |
| 34-owner-finance owner, an estimate that Finance reviews | 95.9% | 96.9% | 96.1% | 96.7% | 95.9% | yes |
| 34-owner-open owner, the same estimate after a fresh MFA | 96.0% | 96.8% | 96.1% | 96.8% | 96.0% | yes |
| 34-commercial commercial officer, no breakdown | 96.7% | 97.7% | 97.3% | 98.0% | 96.7% | yes |
| 34-outdated outdated: a price and a rate were replaced | 97.3% | 98.5% | 97.7% | 98.5% | 97.3% | yes |
| 34-outdated-fin finance manager, outdated, review closed | 95.4% | 96.5% | 97.7% | 98.4% | 95.4% | yes |
| 34-replaced outdated: a newer BOM revision, calculate on the present basis | 97.0% | 98.2% | 97.4% | 95.7% | 95.7% | yes |
| 34-estimated COMPLETE, an estimated time standard | 96.9% | 97.9% | 97.4% | 98.2% | 96.9% | yes |
| 34-nobasis [simulated] outdated, the style has no approved basis now | 96.9% | 98.3% | 97.5% | 95.7% | 95.7% | yes |
| 34-empty [simulated] no estimate and no quote yet | 96.9% | 97.6% | 98.1% | 98.1% | 96.9% | yes |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.1% | 98.2% | 97.6% | 98.1% | 97.1% | yes |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.1% | 98.1% | 97.5% | 98.1% | 97.1% | yes |
| 35 گزارش‌ها و داشبورد مدیریتی | 97.4% | 98.0% | 98.3% | 98.7% | 97.4% | yes |
| 37 عملکرد کارکنان و خطوط | 97.1% | 97.7% | 97.7% | 97.7% | 97.1% | yes |
| 38 HR officer, list not asked for | 97.4% | 97.7% | 98.1% | 98.2% | 97.4% | yes |
| 38-list HR officer, list of requests | 97.4% | 97.8% | 97.7% | 97.9% | 97.4% | yes |
| 38-pm production manager, list not asked for | 97.9% | 98.0% | 98.7% | 98.6% | 97.9% | yes |
| 38-pm-list production manager, requests at his stage | 97.3% | 97.5% | 98.3% | 98.3% | 97.3% | yes |
| 38-hrm-list HR manager, list of requests | 96.8% | 97.1% | 97.7% | 98.1% | 96.8% | yes |
| 38-owner-list owner, list of requests | 97.5% | 97.7% | 98.4% | 98.5% | 97.5% | yes |
| 38-deputy-list deputy of the production manager, the request about him | 95.4% | 95.5% | 98.4% | 98.4% | 95.4% | yes |
| 38-run [simulated] only hr.labour_rate.run | 98.1% | 98.2% | 98.9% | 98.9% | 98.1% | yes |

## 4. Not run, limits, doubts
- Not run: the other browser suites, fidelity of other pages, a clean-commit run, a browser with a wrong clock (unit tests only), the marks for a missing decider in a browser.
- **"Newest" on page 34 is not exact within one day.** The estimate has no time of creation in the API and its number is random, so the page opens, and the comparison uses, any one of the estimates of that day. Needs a field from the server.
- The day is the server's at the time the list was read, carried on by this computer's running clock.
- The server's date costs one more small read with each list.
- The text of REV-1566 stands on page 46 only, not where the second person approves (page 39).
