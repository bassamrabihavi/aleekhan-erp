# PHASE_10 step 10.5k — group time, deputy rule, renewal of an offer, end of a fresh MFA

```
PROJECT: Aleekhan
PHASE: PHASE_10 (work ahead of the formal start)
STEP: 10.5k
COMMIT SHA: c5b859d5 (base 444abbe3; this step was measured uncommitted, the orchestrator enters its commit)
BRANCH/PR: claude/project-thread-nqm510
STATUS: done and self-checked; waits for the orchestrator and the review
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm; no private source used; every value is synthetic and labelled
```

## 1. Scope
Only `frontend/`, `docs/ui/PHASE_10_UI.md` and this report. No backend, migration, dependency or permission change.

| Point | Result | Test |
|---|---|---|
| REV-1592: `style_time_group_id` (10.3o) | The line has the label «زمان استاندارد گروه», the words of page 20, beside «زمان تخمینی» where both apply; a sentence below the table explains it | unit; browser TIME-02 with a real group of the engine, axe, pictures at four widths |
| REV-1593, REV-1611: a deputy who holds a stage (10.3p) | Page 46 states the rule before sending, in both orders, with reason and way out; only for the whole factory, as the server does. `PAY_DEPUTY_HOLDS_STAGE` has its text wherever the code comes | unit: notice and refusal in both orders; browser: both notices |
| `QUOTE_RENEWAL_USED` (10.3r) | The rule (once on the same figures, then a fresh estimate for a longer validity) and the next step: a fresh estimate, or no later last day | unit; browser QUOTE-02: first renewal issued, second one refused by the real server |
| A hint about renewing on page 34 | There was none, so nothing had to agree. None was added | – |
| REV-1552: `mfa_fresh_until` (10.3q) | Used in `mfaEnds()` of `lib/amounts10.ts` only; the fixed 15 minutes are gone. Null = not fresh; field missing = not known, nothing shown. The clock of the computer still does not matter | unit: windows of 5 and 60 minutes, null, missing, computer 3 and 20 minutes ahead; browser REVIEW-01 |

## 2. Measured tree and checks
Worktree of 444abbe3 with the delivered `frontend/`. **Not a clean-commit run.** sha256 of `git diff HEAD -- frontend backend`: `91caf561f1c8…` before and after the first round.
After it only `e2e/phase10.spec.ts` was changed (see below); lint, type check and the phase10 suite were run again on the delivered tree (sha256 of `git diff HEAD -- .` in `frontend/`: `308d15744815…`).

| Command (from `frontend/`) | Outcome | Log |
|---|---|---|
| `npm run lint` (delivered tree) | exit 0 | `logs/lint.log` |
| `npm run typecheck` (delivered tree) | exit 0 | `logs/typecheck.log` |
| `npm test`: 23 files, 432 passed | exit 0 | `logs/vitest.log` |
| `npm run build` | exit 0 | `logs/build.log` |
| `p10_fit_css.py --check` | exit 0 | `logs/fit_css_check.log` |
| `scripts/e2e.sh`, `e2e/phase01.spec.ts --trace off`: 11 passed, backend-down 1 passed | exit 0 | `logs/e2e_phase01.log` |
| `scripts/e2e.sh`, `e2e/phase10.spec.ts --trace off`, twice in a row (delivered tree): 25 passed, backend-down 1 passed each | exit 0 | `logs/e2e_phase10.log`, `logs/e2e_phase10_repeat.log` |
| `scripts/fidelity.sh`, pages 34, 35, 37, 38 in one run: 30 rows x 4 widths, all >= 95 | exit 0 | `logs/fidelity.log`, `fidelity/BASELINE.md` |

- **On the old source** 7 of the new or changed unit tests fail (`logs/new_tests_on_old_source.log`).
- **Two failed runs of the phase10 suite before.**
  1. TIME-01 (`logs/failed_e2e_phase10_run1.log`): a wrong number of rows that I had put into the test; taken back.
  2. PAY-03 (`logs/failed_e2e_phase10_run2.log`): «unread answers», one estimate of the cost officer. The scan for pay values was not reached in that run, so it proves nothing about them. A call was still under way when the test loaded the next page.
     That gap is older than this step. The helper `go` now waits for the calls under way (3 s at most). The check in PAY-03 is unchanged and as strict as before.

## 3. Fidelity
Lowest cell: **95.3%** (`34-hidden`). Page 46 is not in the harness: axe and pictures at four widths.

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 96.9% | 98.0% | 97.5% | 98.2% | 96.9% | yes |
| 34-new COMPLETE, made through the UI, not reviewed | 96.9% | 97.9% | 97.5% | 98.3% | 96.9% | yes |
| 34-toman the estimate of 34, amounts shown in toman | 97.0% | 98.0% | 97.5% | 98.3% | 97.0% | yes |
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
| 38 HR officer, list not asked for | 97.3% | 97.7% | 98.1% | 98.2% | 97.3% | yes |
| 38-list HR officer, list of requests | 97.4% | 97.8% | 97.7% | 97.9% | 97.4% | yes |
| 38-pm production manager, list not asked for | 97.9% | 98.0% | 98.7% | 98.6% | 97.9% | yes |
| 38-pm-list production manager, requests at his stage | 97.3% | 97.5% | 98.3% | 98.3% | 97.3% | yes |
| 38-hrm-list HR manager, list of requests | 96.8% | 97.1% | 97.7% | 98.1% | 96.8% | yes |
| 38-owner-list owner, list of requests | 97.5% | 97.7% | 98.4% | 98.5% | 97.5% | yes |
| 38-deputy-list deputy of the production manager, the request about him | 95.4% | 95.5% | 98.4% | 98.4% | 95.4% | yes |
| 38-run [simulated] only hr.labour_rate.run | 98.1% | 98.2% | 98.9% | 98.9% | 98.1% | yes |

## 4. Not run, limits, doubts
- Not run: the other browser suites, fidelity of other pages, a clean-commit run; the refusal of a deputy in a browser (unit only, in both orders).
- `mfa_fresh_until` is used before the owner of the shared contract has reviewed it. If it is withdrawn, `mfaEnds()` shows no such amounts (not known), it does not fall back to 15 minutes.
- `SessionInfo.mfa_fresh_until` is typed as optional, because the other answers with a session do not carry it.
- The renewal rule is PROVISIONAL (DEC-176, second question). Another answer of the employer changes one text here.
- A group time is visible in the lines only, by label, not by the name of the group: the answer has its id only.
