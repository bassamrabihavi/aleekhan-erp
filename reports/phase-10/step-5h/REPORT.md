# PHASE_10 step 10.5h — hidden amounts end with the MFA, `may_review`, inactive person, roles that read pay

```
PROJECT: Aleekhan
PHASE: PHASE_10 (work ahead of the formal start)
STEP: 10.5h
COMMIT SHA: 440d804 (base; holds the unfinished part of this step as ba65088; the rest was measured uncommitted)
BRANCH/PR: claude/project-thread-nqm510
STATUS: done and self-checked; waits for the orchestrator and the review
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm; no private source used; every value is synthetic and labelled
```

## 1. Scope
Frontend, docs/ui and this report. No backend, migration, dependency or permission change. P10-D16 and P10-D17 are PROVISIONAL.

| Point | Result |
|---|---|
| REV-1496 | The amounts end at `mfa_verified_at` + 15 minutes, read from `GET /auth/session`. An answer that comes later enters cache and screen without them. Session not readable = not shown |
| REV-1497 | The rule follows the permissions (margin and pay), not the reviewer role; offers are covered too: margin and its basis on a hidden estimate go, an ordinary margin stays |
| REV-1498 | Comments and page notes corrected: shown at once after a login, several log rows are one visit, a row is no proof of a deliberate view. For these people the focus of the window makes no read any more |
| REV-1499 | Hidden tab, print and end of the session take them away; only «دیدن مبلغ‌ها» brings them back, without a code while the MFA is fresh |
| REV-1500 | Commit in the report of 10.5g corrected to 5df3963 |
| `may_review`, REV-1512 | Decides about the button; the list of own estimates in the page is removed. Without `review_by`: neither line nor button |
| 401 on the owner's review | Step-up, then the same request with the same key. If the amounts ended meanwhile they are read again before it is sent |
| `PAY_MEMBER_INACTIVE` (P10-D12) | Text and next step; warning before submit and decision; rejecting and withdrawing a draft stay open. New key after the refusal |
| REV-1479 | Role that reads pay: warning before and explanation after, in its own words, from the permissions of the role |

New file: `frontend/src/lib/amounts10.ts`.

## 2. Measured tree and checks
Worktree with the delivered `frontend/` on the **backend of 21436ed** (10.3k, reviewed). sha256 of `git diff HEAD -- frontend backend`: `77a01f7ac116…` before and after. **Not a clean-commit run.**

| Command (from `frontend/`) | Outcome | Log |
|---|---|---|
| `npm run lint` | exit 0 | `logs/lint.log` |
| `npm run typecheck` | exit 0 | `logs/typecheck.log` |
| `npm test`: 23 files, 393 passed | exit 0 | `logs/vitest.log` |
| `npm run build` | exit 0 | `logs/build.log` |
| `p10_fit_css.py --check` | exit 0 | `logs/fit_css_check.log` |
| `scripts/e2e.sh`, `e2e/phase01.spec.ts --trace off` (SecurityPage): 10 passed, backend-down 1 passed | exit 0 | `logs/e2e_phase01.log` |
| `scripts/e2e.sh`, `e2e/phase10.spec.ts --trace off`: 21 passed, backend-down 1 passed | exit 0 | `logs/e2e_phase10.log` |
| the same with the backend of 440d804 (unfinished 10.3l): 21 passed, backend-down 1 passed | exit 0 | `logs/e2e_phase10_head_backend.log` |
| `scripts/fidelity.sh`, pages 34, 35, 37, 38: 28 rows x 4 widths, all >= 95 | exit 0 | `logs/fidelity.log`, `fidelity/BASELINE.md` |

- **Failed runs before that.** One run of the phase10 suite failed in PAY-03, "unread answers" (`logs/failed_unread_answer.log`): the helper `go` changed the hash and reloaded at once, so an
  answer of the cost officer's page was cut off. This race is older than this step. My first repair, over `about:blank`, broke the "back" check of PAY-01 twice (`logs/failed_helper_about_blank.log`). Now `go`
  reads the answers so far and loads once. The check itself is unchanged. Also failed while writing: a wrong import in a seed helper, and an assignment in the PHASE_01 suite that the next test met; both were mistakes in new test code, logs not kept.
- **Tests replaced:** the 15-minute test of 10.5g, the "maker refused once" test, and the text «سامانه جلوی این تصمیم را نمی‌گیرد», which P10-D12 made false.

## 3. Fidelity
Lowest cell: **95.2** (`34-hidden` at 1440). Page 46 (SecurityPage) is not in the fidelity harness, so it has no measured cell; it has axe and pictures at four widths.

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 96.9% | 98.0% | 97.5% | 98.2% | 96.9% | yes |
| 34-new COMPLETE, made through the UI, not reviewed | 96.9% | 97.9% | 97.5% | 98.2% | 96.9% | yes |
| 34-toman the estimate of 34, amounts shown in toman | 96.9% | 98.0% | 97.5% | 98.2% | 96.9% | yes |
| 34-labour INCOMPLETE: no labour rate | 97.1% | 98.0% | 97.4% | 98.2% | 97.1% | yes |
| 34-overhead INCOMPLETE: no overhead rate | 97.0% | 98.0% | 97.4% | 98.1% | 97.0% | yes |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 96.9% | 98.0% | 97.4% | 98.0% | 96.9% | yes |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.0% | 98.0% | 97.4% | 98.1% | 97.0% | yes |
| 34-hidden finance manager, hidden labour rate: no amount | 95.2% | 96.1% | 97.6% | 98.5% | 95.2% | yes |
| 34-owner owner, his estimate to review, amounts not shown yet | 95.7% | 96.5% | 96.0% | 96.8% | 95.7% | yes |
| 34-owner-finance owner, an estimate that Finance reviews | 95.9% | 96.9% | 96.1% | 96.7% | 95.9% | yes |
| 34-owner-open owner, the same estimate after a fresh MFA | 96.0% | 96.8% | 96.1% | 96.8% | 96.0% | yes |
| 34-commercial commercial officer, no breakdown | 96.7% | 97.7% | 97.3% | 98.0% | 96.7% | yes |
| 34-outdated outdated: a price and a rate were replaced | 97.3% | 98.5% | 97.7% | 98.5% | 97.3% | yes |
| 34-outdated-fin finance manager, outdated, review closed | 95.4% | 96.5% | 97.7% | 98.5% | 95.4% | yes |
| 34-replaced outdated: a newer BOM revision, calculate on the present basis | 97.0% | 98.2% | 97.4% | 95.7% | 95.7% | yes |
| 34-nobasis [simulated] outdated, the style has no approved basis now | 96.9% | 98.3% | 97.5% | 95.7% | 95.7% | yes |
| 34-empty [simulated] no estimate and no quote yet | 96.9% | 97.6% | 98.1% | 98.1% | 96.9% | yes |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.1% | 98.2% | 97.6% | 98.1% | 97.1% | yes |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.1% | 98.1% | 97.6% | 98.1% | 97.1% | yes |
| 35 گزارش‌ها و داشبورد مدیریتی | 97.4% | 98.0% | 98.3% | 98.7% | 97.4% | yes |
| 37 عملکرد کارکنان و خطوط | 97.1% | 97.7% | 97.7% | 97.7% | 97.1% | yes |
| 38 HR officer, list not asked for | 97.3% | 97.7% | 98.1% | 98.2% | 97.3% | yes |
| 38-list HR officer, list of requests | 97.1% | 97.4% | 97.7% | 97.7% | 97.1% | yes |
| 38-pm production manager, list not asked for | 97.3% | 97.8% | 98.3% | 98.2% | 97.3% | yes |
| 38-pm-list production manager, requests at his stage | 96.8% | 97.3% | 97.9% | 97.8% | 96.8% | yes |
| 38-hrm-list HR manager, list of requests | 96.5% | 97.0% | 97.7% | 97.9% | 96.5% | yes |
| 38-owner-list owner, list of requests | 96.9% | 97.6% | 98.0% | 97.9% | 96.9% | yes |
| 38-run [simulated] only hr.labour_rate.run | 97.5% | 98.0% | 98.5% | 98.5% | 97.5% | yes |

Harness, weights and threshold are unchanged. No picture is kept of a state with amounts that only a reader of pay may see.

## 4. Gaps and doubts
1. Reading page 34 still makes log rows without a click. Asking only on request needs a server change (REV-1498).
2. Up to 15 minutes on screen, the pay box 30 seconds: open for the employer.
3. The 15 minutes are a constant in the page. If the parameter `mfa_step_up_window_minutes` is changed, the page does not follow.
4. Closed with "its maker does not review it" is what is left when `may_review` is false and no other reason is visible; the server sends no reason of its own.
5. That a fresh assignment of `hr_officer` really waits is tested on the server (10.3j) and here with a stubbed answer; the browser test stops before sending.
6. The combinations of several roles are unit tests, not browser tests. Print and hidden tab are simulated events.
7. A pay change approved before the person left still takes effect; the page does not show that. The cancelling of an approved change (P10-D11) and the deputies of 10.3l have no page yet.

Not run: other browser suites, fidelity of the other pages and on the backend of 440d804, a clean-commit run, a real phone or printer, a screen reader.
