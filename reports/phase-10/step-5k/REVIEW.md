VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.5k  COMMIT: c5b859d5 (base 444abbe3), reviewed at branch head 54edaa21 (no change of frontend/ or docs/ui after c5b859d5)
ADVISORY: work ahead of the formal start; control/, lock, shared registers and openapi-draft.yaml untouched by this step.

No P0, P1 or P2. Three P3. One of them (REV-1642) answers the question about 10.3s: **yes, one page text becomes wrong when 10.3s lands**.

OWN RUNS (clean tree, 2027-01-02)
| Run | Result |
|---|---|
| fidelity page 34; then 35, 37, 38 | rc=0 twice; 30 rows x 4 widths, lowest 95.3% (`34-hidden`, 1440) |
| `e2e/phase10.spec.ts` | 25 passed, backend-down 1 passed, first attempt |
| `e2e/phase01.spec.ts` | 11 passed, backend-down 1 passed |
| `vitest run` | 23 files, 432 passed |
| lint, typecheck, `p10_fit_css.py --check`, `secret_scan.py` | exit 0 / exit 0 / up to date / 0 findings |
| new tests on the five source files of 444abbe3 (copy outside the repo) | 7 failed, 197 passed: as reported |
| own browser probe, real server, page 46: deputy role for the production manager; stage role for a deputy | notice shown before sending in both; both refused (409) with the Persian text, "nothing stored" and the way out; no assignment result shown |
| own unit probe: window lowered from 60 to 5 minutes while amounts are open, then a new read | amounts stay until minute 60 (REV-1641) |

FIDELITY (own measurement; 1440 / 1180 / 768 / 390 / min)
| Row | 1440 | 1180 | 768 | 390 | min | >= 95% |
|---|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 96.9% | 98.0% | 97.5% | 98.2% | 96.9% | yes |
| 34-new COMPLETE, made through the UI, not reviewed | 96.9% | 97.9% | 97.5% | 98.3% | 96.9% | yes |
| 34-toman the estimate of 34, amounts shown in toman | 97.0% | 98.0% | 97.5% | 98.2% | 97.0% | yes |
| 34-labour INCOMPLETE: no labour rate | 97.1% | 97.9% | 97.4% | 98.2% | 97.1% | yes |
| 34-overhead INCOMPLETE: no overhead rate | 97.0% | 98.0% | 97.4% | 98.0% | 97.0% | yes |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 97.0% | 98.0% | 97.4% | 98.0% | 97.0% | yes |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.1% | 98.0% | 97.4% | 98.2% | 97.1% | yes |
| 34-hidden finance manager, hidden labour rate: no amount | 95.3% | 96.1% | 97.6% | 98.5% | 95.3% | yes |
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
| 38-list HR officer, list of requests | 97.4% | 97.8% | 97.7% | 97.9% | 97.4% | yes |
| 38-pm production manager, list not asked for | 97.9% | 98.0% | 98.7% | 98.6% | 97.9% | yes |
| 38-pm-list production manager, requests at his stage | 97.3% | 97.5% | 98.3% | 98.3% | 97.3% | yes |
| 38-hrm-list HR manager, list of requests | 96.8% | 97.1% | 97.7% | 98.1% | 96.8% | yes |
| 38-owner-list owner, list of requests | 97.5% | 97.7% | 98.4% | 98.5% | 97.5% | yes |
| 38-deputy-list deputy of the production manager, the request about him | 95.4% | 95.5% | 98.4% | 98.4% | 95.4% | yes |
| 38-run [simulated] only hr.labour_rate.run | 98.1% | 98.2% | 98.9% | 98.9% | 98.1% | yes |

POINTS
- Renewal text against the present server (10.3r, `costing/quotes.py` `_renewal`): right. It compares with every offer issued since the estimate was calculated, for the customer and style, in any quantity; so does the text.
- Renewal text after 10.3s (per quantity, against the offer issued just before; described in DEC-176 "Built in 10.3r" points 1-2): the reason («فقط یک بار با همان ارقام») and the paragraph in `docs/ui/PHASE_10_UI.md:79-80` stay true. The **second way out is wrong**, see REV-1642.
- Group time: the sentence agrees with `estimate_inputs.py` `standard()`: a group is asked only when the operation has no published standard of its own, and the source id is that of the reused standard.
- Deputy rule: shown for the whole-factory scope only, as `identity/roles.py:330` does.
- `mfa_fresh_until`: one server function serves the gate and the session answer. Null, missing field and a wrong PC clock behave as the report says.
- The changed helper `go` waits for open calls and does not weaken PAY-03: the "unread answers" check and its role filter are unchanged and still fail on any unread answer.
- The 390 picture of `quote-renewal-used` shows the reason but not the next step, which is lower in the scrolling dialog. The test asserts it, so this is a limit of the picture only.

CHECKS:
- R01 scope ✔ 14 files outside reports, all in `frontend/` and `docs/ui/PHASE_10_UI.md` (`git diff --stat 444abbe3 c5b859d5`)
- R02 no invented rule ✔ texts follow DEC-176 (PROVISIONAL), P10-D18/D20, DEC-011; the page counts no renewals and decides nothing
- R03 data integrity ✔ no write path changed; a refused renewal and a refused assignment say that nothing was stored
- R04 migrations n/a no backend or migration in the diff
- R05 tests ✔ own runs above; the two earlier failed runs are disclosed with logs
- R06 permissions ✔ no permission changed; both deputy refusals come from the server (own probe); PAY-03 passed
- R07 UI ✔ 30 rows x 4 widths >= 95% (own run); axe in the two new browser tests; pictures at four widths viewed at 390
- R08 field level ✔ null or unknown freshness shows no amount (`amounts10.ts` `mfaEnds`, `admit`); limit in REV-1641
- R09 ownership ✔ the group label is the one of page 20 (`GROUP_STANDARD_LABEL`); the new session field is read in `mfaEnds()` only
- R10 contract ✔ optional `mfa_fresh_until` and `style_time_group_id` as the server sends them (0.24.0-draft); shared contract owner's review still open, disclosed
- R11 audit n/a no change
- R12 privacy ✔ no seeded pay marker and no MFA secret in the step's files or my logs (grep); pictures viewed hold synthetic cost amounts only
- R13 static ✔ see own runs
- R14 n/a left to the employer

EARLIER ISSUES
- REV-1552 page half: closed (rest in REV-1641, REV-1643). REV-1592: closed. REV-1593 and REV-1611: closed. REV-1624: closed for 10.3r; the wording must follow 10.3s (REV-1642).
- REV-1612 stays: `step-5j/REPORT.md` still calls 6e99a929 the base. The header of 5k is right.

ISSUES:
- REV-1641 [P3] frontend/src/lib/amounts10.ts `admit` (`until: Math.max(state.until, ends)`) — a lowered MFA window does not count while amounts are open, although the comment ("counts at once") and docs/ui/PHASE_10_UI.md:137 ("counts from the next read on") say so. — repro: open at window 60, lower to 5, read the estimate again within the 5 minutes; the amounts stay until minute 60. They were rightly given at the time, so nothing new leaks. — expected fix: let the latest session answer set the end, or say in both texts that a shorter window counts from the next opening. — regression test required: window lowered between two reads.
- REV-1642 [P3] frontend/src/lib/labels10.ts, next step of `QUOTE_RENEWAL_USED` — «آخرین روز اعتبار را دیرتر از پیشنهادهای صادرشده همین مشتری برای این استایل نگذارید» is wrong once 10.3s is in. Then only the offer issued just before, in the same quantity, counts. Somebody who follows the text and takes a day up to that of an offer in another quantity, or of an older longer offer, is refused again. — expected fix, together with 10.3s: «آخرین روز اعتبار را دیرتر از پیشنهاد قبلی همین مشتری برای همین استایل و همین تعداد نگذارید». In the same edit, «با همان ارقام» could say «با همان برآورد یا برآوردی پیش از آن تمدید»: another selling price does not help, but the present words let one think so. — regression test required: the label test names the quantity and the previous offer. **Must not be forgotten when 10.3s is merged.**
- REV-1643 [P3] frontend/src/auth/StepUpDialog.tsx:31 — the dialog still says «حداکثر ۱۵ دقیقه پیش», a fixed text for a value that can be changed (`mfa_step_up_window_minutes`). Older than this step; it is the last fixed 15 minutes in the page code. — expected fix: leave the number out. — regression test required: the dialog text holds no fixed number of minutes.

EMPLOYER ATTENTION: تصمیم تازه‌ای برای این گام لازم نیست. قاعده «تمدید پیشنهاد فقط یک بار» هنوز پیش‌فرض موقت است و پاسخ شما می‌تواند متن صفحه را تغییر دهد. پذیرش نهایی (R14) با شماست.
