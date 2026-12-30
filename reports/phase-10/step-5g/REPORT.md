# PHASE_10 step 10.5g — page 34 shows who reviews an estimate (P10-D16)

```
PROJECT: Aleekhan
PHASE: PHASE_10 (work ahead of the formal start)
STEP: 10.5g
COMMIT SHA: 5df3963 (measured before that as an uncommitted working tree on 8c0aede; corrected in 10.5h, REV-1500)
BRANCH/PR: claude/project-thread-nqm510
STATUS: done and self-checked; waits for the orchestrator and the review
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm; no private source used; every value is synthetic and labelled
```

## 1. Scope
The UI of 10.3h (contract 10.10.0-draft). P10-D16 is PROVISIONAL. No backend, migration, dependency or permission change.

| Point | Result |
|---|---|
| Who reviews | «بازبینی این برآورد با مدیر مالی / مالک است» on every calculated estimate, all widths, for every reader. No reason is given; older texts of page 34 that named the labour rate or pay as the reason are neutral now |
| Button | Only for the role in `review_by`; otherwise closed with the reason. Maker: see the gap in section 4 |
| Refusals | `ESTIMATE_REVIEW_BY_OWNER` and `_BY_FINANCE`: text, next step, the estimate is read again |
| Owner alone | Menu entry and page work. Offers, rate cards, prices and labour runs are absent and are not asked for |
| Amounts for the owner | Absent: «دیدن مبلغ‌ها (با MFA)» stands in place of the review; existing step-up, then read again. The review cannot be sent while the amounts are absent, checked again at sending. They leave the screen after 15 minutes and the cache with the page |
| e2e near line 452 (REV-1267) | Replaced: Finance is not offered it and is refused 403 `ESTIMATE_REVIEW_BY_OWNER`; REVIEW-01: the owner reviews with amounts |

## 2. Measured tree and checks
Worktree at `8c0aede` plus the uncommitted `frontend/` files. **Not a clean-commit run.** HEAD moved to `5bebc88` later; that commit changes one discovery document only.
sha256 of `git diff HEAD -- frontend backend`: `08a6985c4a16…` before and after the full run. Then only the ORDER of two states in `e2e/fidelity/fidelity.spec.ts` changed
(`c3f610955427…`, the delivered tree): lint, typecheck and page 34 were run again on it, the other commands were not.

| Command (from `frontend/`) | Outcome | Log | Tree |
|---|---|---|---|
| `npm run lint` | exit 0 | `logs/lint.log` | delivered |
| `npm run typecheck` | exit 0 | `logs/typecheck.log` | delivered |
| `npm test`: 20 files, 363 passed | exit 0 | `logs/vitest.log` | before the reorder |
| `npm run build` | exit 0 | `logs/build.log` | before the reorder |
| `p10_fit_css.py --check` | exit 0 | `logs/fit_css_check.log` | before the reorder |
| `scripts/e2e.sh`, `e2e/phase10.spec.ts --trace off`: 21 passed, backend-down 1 passed | exit 0 | `logs/e2e.log` | before the reorder |
| `scripts/fidelity.sh`, all pages: 58 rows x 4 widths, all >= 95 | exit 0 | `logs/fidelity_all.log`, `fidelity/full/BASELINE.md` | before the reorder |
| `scripts/fidelity.sh`, page 34: 19 rows x 4 widths, all >= 95 | exit 0 | `logs/fidelity_page34.log`, `fidelity/BASELINE.md` | delivered |

- **Why the reorder:** `34-owner-finance` was measured after the owner's fresh MFA, when the list can hold amounts that only he may see. Its pictures of the full run were deleted;
  the state now comes before the MFA.
- **Failed runs before that (logs not kept):** the PRICE-02 test picked an estimate by quantity only and got the owner's one: it now picks one that Finance reviews. PAY-03 reported an unread answer:
  the new test helper did not read a body to its end; the helper was corrected, the check is unchanged. One fidelity run was cut by my own time limit.
- **Tests replaced:** the unit test of REV-1267 (review without seeing an amount) is removed with the behaviour; the texts of REV-1263 are updated.

## 3. Fidelity of page 34 (delivered tree)
Three states are new: `34-owner`, `34-owner-finance`, `34-owner-open`. Lowest cell: **95.2** (`34-hidden` at 1440). In the full run the lowest is also 95.2: that cell, page 05 at 390, page 16 at 768.

| Page | 1440 | 1180 | 768 | 390 | min | ≥ 95%? |
|---|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 96.9% | 98.0% | 97.5% | 98.3% | 96.9% | yes |
| 34-new COMPLETE, made through the UI, not reviewed | 96.9% | 97.9% | 97.5% | 98.3% | 96.9% | yes |
| 34-toman the estimate of 34, amounts shown in toman | 96.9% | 98.0% | 97.5% | 98.3% | 96.9% | yes |
| 34-labour INCOMPLETE: no labour rate | 97.1% | 98.0% | 97.4% | 98.2% | 97.1% | yes |
| 34-overhead INCOMPLETE: no overhead rate | 97.0% | 98.0% | 97.4% | 98.0% | 97.0% | yes |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 96.9% | 98.0% | 97.4% | 98.0% | 96.9% | yes |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.0% | 98.0% | 97.4% | 98.2% | 97.0% | yes |
| 34-hidden finance manager, hidden labour rate: no amount | 95.2% | 96.1% | 97.6% | 98.6% | 95.2% | yes |
| 34-owner owner, his estimate to review, amounts not shown yet | 95.7% | 96.5% | 96.0% | 96.8% | 95.7% | yes |
| 34-owner-finance owner, an estimate that Finance reviews | 95.9% | 96.9% | 96.1% | 96.7% | 95.9% | yes |
| 34-owner-open owner, the same estimate after a fresh MFA | 96.0% | 96.8% | 96.1% | 96.8% | 96.0% | yes |
| 34-commercial commercial officer, no breakdown | 96.7% | 97.7% | 97.3% | 98.1% | 96.7% | yes |
| 34-outdated outdated: a price and a rate were replaced | 97.3% | 98.5% | 97.7% | 98.5% | 97.3% | yes |
| 34-outdated-fin finance manager, outdated, review closed | 95.4% | 96.4% | 97.7% | 98.4% | 95.4% | yes |
| 34-replaced outdated: a newer BOM revision, calculate on the present basis | 97.0% | 98.2% | 97.4% | 95.7% | 95.7% | yes |
| 34-nobasis [simulated] outdated, the style has no approved basis now | 96.9% | 98.3% | 97.5% | 95.7% | 95.7% | yes |
| 34-empty [simulated] no estimate and no quote yet | 96.8% | 97.6% | 98.1% | 98.1% | 96.8% | yes |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.1% | 98.2% | 97.6% | 98.1% | 97.1% | yes |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.1% | 98.1% | 97.5% | 98.1% | 97.1% | yes |

Weights, threshold and tolerances are unchanged. No picture is kept of `34-owner-open`, and no e2e picture is taken once the owner's amounts are open.

## 4. Gaps and doubts
1. **The maker is not in the answer** (no `created_by`). The page withholds the button only for estimates this user calculated in the same tab, or was refused as maker. After a reload the maker can be offered it once; the server refuses him.
2. `review_by: OWNER` itself tells every reader of estimates that something in it is hidden from Finance. The page adds no reason, but the fact can be inferred.
3. Every read with amounts is logged by the server, also the automatic re-read when the window gets the focus: the log has more rows than deliberate views.
4. The 15 minutes on screen start when the amounts appear, not at the MFA: they can stay up to 15 minutes longer than the server's window.
5. The owner still sees the page title and heading with «پیشنهاد قیمت»; only the parts he cannot read are absent.
6. A person with both roles may review both kinds, as on the server.

Not run: other e2e suites, a clean-commit run, a phone or a screen reader.
