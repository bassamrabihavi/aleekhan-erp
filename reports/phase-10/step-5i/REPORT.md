# PHASE_10 step 10.5i — deputies, estimated times, cancellation of an approved pay change

```
PROJECT: Aleekhan
PHASE: PHASE_10 (work ahead of the formal start)
STEP: 10.5i
COMMIT SHA: 2cac301 (base; this step was measured uncommitted, the orchestrator enters its commit)
BRANCH/PR: claude/project-thread-nqm510
STATUS: done and self-checked; waits for the orchestrator and the review
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm; no private source used; every value is synthetic and labelled
```

## 1. Scope
Frontend, docs/ui, this report and the commit line of the report of 10.5h. No backend, migration, dependency or permission change. Contract 10.13.0-draft.

| Point | Result |
|---|---|
| Deputies (P10-D18), REV-1527 | `waiting_for` in plain words in list and view, nothing for null. «تصمیم» for a deputy when the server says DEPUTY at his stage. Page 38 works with this role alone: his requests, nothing else |
| Names of the 2 roles and 2 permissions | Persian names come from the server; page 46 shows them (browser test) |
| First-holder approval (DEC-055) | That button is on page 39 (WorkPage), not on SecurityPage. It is not offered for these roles; both pages say that a second person approves. Other roles keep it |
| Third deputy (P10-D20) | Texts are made from the name of the stage's holder. Needs one line: the permission in `DEPUTY_PERM` (`lib/payDeputy.ts`) and `PERM10` |
| `estimated_time` (DEC-011) | true «زمان تخمینی», null «نوع زمان ثبت نشده», false nothing: estimate, lines, list, offers, choice of an estimate. The badge opens its explanation. Nothing is blocked |
| Cancellation (P10-D11) | HR asks with a reason (APPROVED, starts after today in Tehran, none open); owner or deputy decides with note and MFA; the answers are written out. Row, request and decision say that asking stops nothing and when the change starts |
| Reason and note | Only in the logged view, under its rules (30 s, hide, leave, print). Browser test: in no other answer and not on the page after closing |
| `PAY_CANCEL_TOO_LATE`, `PAY_CANCEL_PENDING` | Text and next step; the list is read again |
| REV-1529 | CANCELLED and a stage the page does not know are drawn in list and view; only the four open stages count as open |
| REV-1530 [P3] | Waiting cancellations first, with the days left. No notification (needs the server) |
| REV-1551 | The age of the MFA is the difference of two server times; the clock of the computer is not used. Too old asks for the code; not readable has its own text; left asks again without a code |
| REV-1552 | **No answer carries the window.** Missing: `mfa_fresh_until` in `GET /auth/session`. Until then `mfa_step_up_window_minutes` must not be lowered below 15 |
| REV-1553 | Commits in the report of 10.5h: ba65088 and fb2781f |

Page 38 also changed a little for everybody: the notice «مهارت و آموزش برای نقش شما باز نیست» stands below the table, and the rule line of the skills panel at its lower edge, as in the prototype.

New file: `frontend/src/lib/payDeputy.ts`.

## 2. Measured tree and checks
Worktree of 2cac301 with the delivered `frontend/`. sha256 of `git diff HEAD -- frontend backend`: `22e9a1182595…` before and after all runs. **Not a clean-commit run.**

| Command (from `frontend/`) | Outcome | Log |
|---|---|---|
| `npm run lint` | exit 0 | `logs/lint.log` |
| `npm run typecheck` | exit 0 | `logs/typecheck.log` |
| `npm test`: 23 files, 412 passed | exit 0 | `logs/vitest.log` |
| `npm run build` | exit 0 | `logs/build.log` |
| `p10_fit_css.py --check` | exit 0 | `logs/fit_css_check.log` |
| `scripts/e2e.sh`, `e2e/phase01.spec.ts --trace off`: 11 passed, backend-down 1 passed | exit 0 | `logs/e2e_phase01.log` |
| `scripts/e2e.sh`, `e2e/phase10.spec.ts --trace off`: 24 passed, backend-down 1 passed | exit 0 | `logs/e2e_phase10.log` |
| `scripts/fidelity.sh`, pages 34, 35, 37, 38: 30 rows x 4 widths, all >= 95 | exit 0 | `logs/fidelity.log`, `fidelity/BASELINE.md` |

- **Tests for REV-1551** (computer 3 and 20 minutes ahead, session 503) fail with the old `amounts10.ts` and pass now. The one for a longer window on the server passed with the old file too.
- **Simulated.** In PAY-05 the list answer is changed so that the page offers a cancellation that is pending or too late; both refusals are the real server's. The clocks of REV-1551 are unit tests, not a browser run.
- **Failed runs before that.** First fidelity run: `34-labour` and `34-waiting` at 768 (94.9) and `38-deputy-list` at 1440 (94.8) under 95 (`logs/failed_fidelity_first_run.log`). A note below the list of page 34 was removed, and the skills panel aligned as above.
  A deputy's menu has 4 entries and the mockup's 8; nothing was added to the menu, no weight or threshold changed. In the phase10 suite PAY-05 failed twice: at 390 px the wider buttons
  covered 2 px of a name (padding reduced), and one mistake in the new test. In the PHASE_01 suite the new test expected a button that the owner has no permission for. These logs were not kept.

## 3. Fidelity
Lowest cell: **95.3%** (`34-hidden` at 1440). New states: `34-estimated`, `38-deputy-list`. Pages 39 and 46 are not in the harness, so they have no measured cell; both have axe and pictures at four widths.

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 96.9% | 98.0% | 97.5% | 98.3% | 96.9% | yes |
| 34-new COMPLETE, made through the UI, not reviewed | 96.9% | 97.9% | 97.5% | 98.3% | 96.9% | yes |
| 34-toman the estimate of 34, amounts shown in toman | 97.0% | 98.0% | 97.5% | 98.3% | 97.0% | yes |
| 34-labour INCOMPLETE: no labour rate | 97.1% | 97.9% | 97.4% | 98.2% | 97.1% | yes |
| 34-overhead INCOMPLETE: no overhead rate | 97.0% | 98.0% | 97.4% | 98.0% | 97.0% | yes |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 97.0% | 98.0% | 97.4% | 98.0% | 97.0% | yes |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.1% | 98.0% | 97.4% | 98.2% | 97.1% | yes |
| 34-hidden finance manager, hidden labour rate: no amount | 95.3% | 96.1% | 97.6% | 98.6% | 95.3% | yes |
| 34-owner owner, his estimate to review, amounts not shown yet | 95.7% | 96.5% | 96.0% | 96.8% | 95.7% | yes |
| 34-owner-finance owner, an estimate that Finance reviews | 95.9% | 96.9% | 96.1% | 96.7% | 95.9% | yes |
| 34-owner-open owner, the same estimate after a fresh MFA | 96.0% | 96.8% | 96.1% | 96.8% | 96.0% | yes |
| 34-commercial commercial officer, no breakdown | 96.7% | 97.7% | 97.3% | 98.1% | 96.7% | yes |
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
| 38-list HR officer, list of requests | 97.4% | 97.8% | 97.7% | 97.7% | 97.4% | yes |
| 38-pm production manager, list not asked for | 97.9% | 98.0% | 98.7% | 98.6% | 97.9% | yes |
| 38-pm-list production manager, requests at his stage | 97.3% | 97.5% | 98.3% | 98.3% | 97.3% | yes |
| 38-hrm-list HR manager, list of requests | 96.8% | 97.1% | 97.7% | 97.9% | 96.8% | yes |
| 38-owner-list owner, list of requests | 97.5% | 97.7% | 98.4% | 98.4% | 97.5% | yes |
| 38-deputy-list deputy of the production manager, the request about him | 95.4% | 95.5% | 98.3% | 98.4% | 95.4% | yes |
| 38-run [simulated] only hr.labour_rate.run | 98.1% | 98.2% | 98.9% | 98.9% | 98.1% | yes |

## 4. Not run, limits, doubts
- Not run: the other browser suites, fidelity of other pages, a clean-commit run, the real third deputy.
- On a phone the note of an open cancellation is in the status column and needs sideways scrolling; the button «تصمیم لغو» is in sight, and the dialog repeats the text.
- «تأیید لغو» is preselected, like in every decision dialog, although it cannot be undone; the note is required before sending.
- Page 39 makes two more reads to learn the role of an own waiting assignment. If it cannot read them the button stays and the server refuses.
- The list does not say who asked: an owner who did so sees «تصمیم لغو» and is refused.

## Addition by the orchestrator: the deputy of the HR manager (P10-D20)
Commit of this step: the two commits named `[PHASE_10][10.5i]`. `hr.payroll_hr.deputise` is added to `PERM10` and `DEPUTY_PERM`, with one unit
test at the HR stage and one row in the browser test of page 46. Run again on the code with 10.3n: 161 unit tests of phase10 and the lint and
type checks; before that last test all 413 unit tests; phase01 browser suite 11 + 1 passed (`logs/orch_e2e_phase01.log`), phase10
browser suite 24 + 1 passed (`logs/orch_e2e_phase10.log`). Fidelity was not measured again: no layout changed.
