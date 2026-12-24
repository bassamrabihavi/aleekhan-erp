# PHASE_10 step 10.5b — UI for the labour rate run, hiding rule, overhead and pay approvers (10.3b)

```
PROJECT: Aleekhan
PHASE: PHASE_10 (work ahead of the formal start)
STEP: 10.5b
COMMIT SHA: none yet; working tree on d90f183
BRANCH/PR: claude/project-thread-nqm510
STATUS: done and self-checked; waits for the orchestrator and the review
TIME OF REPORT (UTC): 2026-12-24
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm; no private source used; every value is synthetic and labelled
```

## 1. Scope
- **Page 34, rates:** a labour rate is proposed from a run and has no amount field; a hidden rate shows «پنهان» with its general
  reason; proposal and decision say that the amount is computed, never typed, and approved unseen. Overhead has the fixed driver
  «دقیقه کار».
- **Page 34, estimate:** overhead line and «نرخ سربار ثبت نشده»; a text for an estimate closed by a hidden rate.
- **Page 38:** «محاسبه نرخ گروه مهارت» for HR with every `LABOUR_*` refusal, the first missing day and the members the server names;
  meaning of the pay value; approval path production manager, HR manager, owner; the page opens with `hr.payroll_request.read` or
  `hr.labour_rate.run` alone.
- **Review of 10.5:** REV-1228 to REV-1231 (section 3).

Shared files changed: `src/api/client.ts` (`ApiError.detailDate`: only an ISO date at the end of `detail`), `src/lib/nav.ts`,
`src/test/fetchStub.ts`. No backend change, migration, dependency or permission change by this step.
Notes, API gaps and missing permissions: `docs/ui/PHASE_10_UI.md`.

## 2. Measured tree and checks
Separate worktree at `d90f183` plus the uncommitted `frontend/` files of this step and the uncommitted backend rework
(REV-1241 to REV-1244) as it stood in the main tree. sha256 of `git diff HEAD -- frontend backend` (new file included):
`c2376ffe877a…`, the same before and after the fidelity run; file list in `fidelity/BASELINE.md`. **No clean-commit run exists.**

| Command (from `frontend/`) | Outcome | Log |
|---|---|---|
| `npm run lint` | exit 0 | `logs/lint.log` |
| `npm run typecheck` | exit 0 | `logs/typecheck.log` |
| `npm test`: 17 files, 257 passed | exit 0 | `logs/vitest.log` |
| `npm run build` | exit 0 | `logs/build.log` |
| `python3 e2e/fidelity/tools/p10_fit_css.py --check` | exit 0 | `logs/fit_css_check.log` |
| `bash scripts/e2e.sh` with `e2e/phase10.spec.ts`: 17 passed, backend-down 1 passed | exit 0 | `logs/e2e.log` |
| `FIDELITY_ENFORCE=1 bash scripts/fidelity.sh`: 34 pages, 47 result rows x 4 widths, all >= 95 | exit 0 | `logs/fidelity_all.log` |

After `vitest`, `build`, the CSS check and `e2e`, one line of the fidelity harness changed (retry of a reset connection in the simulated
states); lint, typecheck and fidelity ran after it. The e2e suites of other phases were not run.

**A failed run before that:** `logs/fidelity_first_run_page03_failed.log`, exit 1. Page 03 scored 95.0 / 91.6 / 87.2 / 85.6. The new seed gave each
person of the skill groups a production line, so page 03 listed 11 lines instead of 4. The fidelity run does not need these groups and no longer seeds
them. **The cause in page 03 is not fixed:** with about 11 lines it is below 95 % (PHASE_05 page, outside this step).

| Page | 1440 | 1180 | 768 | 390 | min |
|---|---|---|---|---|---|
| 34 complete (TEST-ONLY policy in the seed) | 97.1 | 98.1 | 97.7 | 98.2 | 97.1 |
| 34-policy INCOMPLETE: only the cost policy open (overhead rate approved) | 97.3 | 98.2 | 97.6 | 98.1 | 97.3 |
| 34-labour INCOMPLETE: policy and labour rate | 97.1 | 98.0 | 97.5 | 98.0 | 97.1 |
| 34-overhead INCOMPLETE: policy and overhead rate | 97.1 | 98.0 | 97.4 | 98.0 | 97.1 |
| 34-inputs INCOMPLETE: policy, labour, machine and overhead rate, material price | 97.1 | 98.1 | 97.5 | 98.0 | 97.1 |
| 34-one [simulated] INCOMPLETE: one line, one reason | 97.4 | 98.3 | 97.8 | 98.2 | 97.4 |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.3 | 98.4 | 97.9 | 98.0 | 97.3 |
| 34-hidden [simulated] INCOMPLETE: hidden labour rate, no amount | 97.5 | 98.4 | 97.7 | 98.4 | 97.5 |
| 34-commercial [simulated] INCOMPLETE: a role without the breakdown | 97.5 | 98.5 | 97.7 | 98.4 | 97.5 |
| 35 گزارش‌ها و داشبورد مدیریتی | 97.4 | 98.0 | 98.3 | 98.7 | 97.4 |
| 37 عملکرد کارکنان و خطوط | 97.1 | 97.7 | 97.7 | 97.7 | 97.1 |
| 38 HR officer, list not asked for | 96.9 | 97.6 | 98.3 | 98.2 | 96.9 |
| 38-list HR officer, list of requests | 96.5 | 97.0 | 98.3 | 98.2 | 96.5 |
| 38-pm production manager, list not asked for | 97.3 | 97.8 | 98.4 | 98.2 | 97.3 |
| 38-pm-list production manager, requests at his stage | 96.8 | 97.4 | 98.4 | 97.8 | 96.8 |
| 38-owner-list owner, list of requests | 97.0 | 97.7 | 98.4 | 98.4 | 97.0 |
| 38-run [simulated] only hr.labour_rate.run | 97.5 | 98.0 | 98.5 | 98.5 | 97.5 |

The other 30 pages: lowest cell page 16 at 768 with 95.0, then 05 and 24 at 390 with 95.1.

## 3. Issues of the 10.5 review
| Issue | Change | Test |
|---|---|---|
| REV-1228 | approved overhead rate in the seed (`34-policy`: one reason); new state `34-overhead` without one (two reasons); README table | the enforced run above |
| REV-1229 | page 38 and its menu entry for the production manager; "approvers not named" removed | unit; e2e PAY-02: production manager, HR manager and owner decide one stage each |
| REV-1230 | forms and texts for labour and overhead rates, fixed driver, notice before deciding a hidden rate, RATE_MISSING names overhead | unit; e2e RATE-01 (machine), RATE-02 (labour, overhead) |
| REV-1231 | header and clean-tree sentence in `../step-5/REPORT.md` | none |

REV-1243 of the backend is followed: a request about the production manager is not in his list and is 404 by id; the owner sees his own and gets
`OWN_RECORD` when he decides (e2e PAY-02).

## 4. Limits
- States marked `[simulated]` rewrite the server's answer or the permissions. Page 38 scores are without an open dialog or a run result.
- The thinnest region is the request list of `38-list` at 390: it must stay a small scroll box (two rows visible) to keep its place.
- Wide tables scroll sideways inside their panel on phones.
- No screenshot shows a pay value, not even a synthetic one.

## 5. Open
- HR has no `engineering.opc.read`: the skill group of a run is typed by id. HR has no list of runs: the result is shown once.
- cost_officer has no `engineering.opc.read` for the group of a new card. Names of people need `resource.workforce.read`
  (HR, production manager and owner see short ids).
- A request about the production manager or the owner waits for a second holder of the role.
- Page 03 with many production lines (section 2).

## 6. Rollback
Revert the commit of this step (frontend, `docs/ui/PHASE_10_UI.md`, this folder, the wording in `../step-5/REPORT.md`).

Committed as `4143d10`. Orchestrator, own runs on that code: lint, typecheck, npm test (257 passed), build (`logs/orch_lint_types_unit_build.log`).
