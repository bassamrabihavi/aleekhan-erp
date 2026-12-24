# PHASE_10 step 10.5b — UI for the labour rate run, hiding rule, overhead and pay approvers (10.3b)

```
PROJECT: Aleekhan
PHASE: PHASE_10 (work ahead of the formal start)
STEP: 10.5b
COMMIT SHA: 4143d10 (first delivery, sections 1 to 6); rework of section 7: 6335c13 (measured before the commit as working tree on b20be78)
BRANCH/PR: claude/project-thread-nqm510
STATUS: rework of the review done (6335c13); review R2: PASS, see REVIEW.md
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

The fidelity table and pictures of this first delivery are in commit `4143d10`; the current ones are in section 7.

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
- The thinnest region is the request list of `38-list` at 390: it must stay a small scroll box. Correction (REV-1269): about one row is visible there, not two, and the decision needs sideways scrolling; changed in 10.5d.
- Wide tables scroll sideways inside their panel on phones.
- No screenshot shows a pay value, not even a synthetic one.

## 5. Open
- HR has no `engineering.opc.read`: the skill group of a run is typed by id. HR has no list of runs: the result is shown once.
- cost_officer has no `engineering.opc.read` for the group of a new card. Corrected (REV-1266): production manager and owner DO hold
  `resource.workforce.read`; the page did not ask for the names because it also wanted `hr.skill.read`. Only HR lacks the permission. Solved in section 7.
- A request about the production manager or the owner waits for a second holder of the role.
- Page 03 with many production lines (section 2).

## 6. Rollback
Revert the commit of this step (frontend, `docs/ui/PHASE_10_UI.md`, this folder, the wording in `../step-5/REPORT.md`).

Committed as `4143d10`. Orchestrator, own runs on that code: lint, typecheck, npm test (257 passed), build (`logs/orch_lint_types_unit_build.log`).

## 7. Rework after the review, and the UI of 10.3c
| Issue | Change | Test |
|---|---|---|
| REV-1261 | person's name in the list, the view, the submit / withdraw and the decision dialog; first `member_name` of the request, then the workforce list for whoever holds `resource.workforce.read`; without a name the decision dialog says so and cannot be sent | unit; e2e PAY-02: production manager, HR manager, owner, in row and dialogs |
| REV-1262 | the HR manager reads the name from `member_name` (backend of 10.3c) | e2e PAY-02; fidelity `38-hrm-list` |
| REV-1263 | KPI cards give the hidden rate as the reason to a holder of the breakdown permission | unit; e2e RATE-02 |
| REV-1264 | the run page says that the amount is not shown here and that Finance sees it unless it is hidden | unit |
| REV-1265 | true label of the note, warning against amounts and names; the same for the other notes of these pages | unit |
| REV-1266 | header and cause corrected here and in `docs/ui/PHASE_10_UI.md` | none |
| REV-1302 | notice in the proposal AND the decision of an overhead rate: includes tooling, packaging, waiting, fixed order cost; yearly overhead divided by all labour minutes with set-up | unit; e2e RATE-02 |
| 10.3c | COMPLETE estimates; «در نرخ سربار» from `in_overhead_rate`; set-up once per order; "no approved rule" texts removed | unit; e2e PRICE-01 (complete, and incomplete with a missing rate) |
| `LABOUR_DATA_PENDING` | the two sentences of the brief; an unknown `LABOUR_*` code gets a general text | unit; e2e RATE-02 |

Found by looking at the pictures and fixed: at 768 and 390 the name column of the request list shrank to a few letters per line. e2e PAY-02 now
checks this at all four widths (production manager, owner).

The test-only policy change is gone: every seeded estimate is calculated with the shipped policy.

**Measured tree.** Worktree at `b20be78` plus the uncommitted `frontend/` files; backend as committed. sha256 of `git diff HEAD -- frontend backend`:
`9f0e4dbfa5ff…`, the same before the first and after the last command. **Not a clean-commit run.**

| Command (from `frontend/`) | Outcome | Log |
|---|---|---|
| `npm run lint` | exit 0 | `logs/r1_lint.log` |
| `npm run typecheck` | exit 0 | `logs/r1_typecheck.log` |
| `npm test`: 17 files, 268 passed | exit 0 | `logs/r1_vitest.log` |
| `npm run build` | exit 0 | `logs/r1_build.log` |
| `python3 e2e/fidelity/tools/p10_fit_css.py --check` | exit 0 | `logs/r1_fit_css_check.log` |
| `bash scripts/e2e.sh` with `e2e/phase10.spec.ts`: 17 passed, backend-down 1 passed | exit 0 | `logs/r1_e2e.log` |
| `FIDELITY_ENFORCE=1 bash scripts/fidelity.sh`: 34 pages, 50 result rows x 4 widths, all >= 95 | exit 0 | `logs/r1_fidelity_all.log` |

Failed runs before that:
- `logs/r1_fidelity_first_run_34hidden_failed.log`: `34-hidden` 94.8 at 1440. The finance manager has 4 menu entries, the mockup 8. Nothing was added to the
  menu and no weight changed. The seed now calculates the hidden basis at five quantities like the main one, two texts are shorter, and the
  dashed "no figure" column has a light fill. This row keeps a reserve of only 0.3 points at 1440.
- `logs/r1_e2e_failed_wording.log`: a check still expected the old wording. An earlier run failed on a check that forbade naming people to HR, which the server allows.

| Page | 1440 | 1180 | 768 | 390 | min |
|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 97.1 | 98.1 | 97.8 | 98.2 | 97.1 |
| 34-new COMPLETE, made through the UI, not reviewed | 97.1 | 98.1 | 97.7 | 98.2 | 97.1 |
| 34-labour INCOMPLETE: no labour rate | 97.2 | 98.1 | 97.6 | 98.1 | 97.2 |
| 34-overhead INCOMPLETE: no overhead rate | 97.2 | 98.1 | 97.6 | 98.1 | 97.2 |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 97.2 | 98.2 | 97.6 | 98.1 | 97.2 |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.2 | 98.1 | 97.6 | 98.1 | 97.2 |
| 34-hidden finance manager, hidden labour rate: no amount | 95.3 | 96.2 | 97.9 | 98.4 | 95.3 |
| 34-commercial commercial officer, no breakdown | 96.8 | 97.8 | 97.4 | 98.0 | 96.8 |
| 34-empty [simulated] no estimate and no quote yet | 96.8 | 97.6 | 98.1 | 98.1 | 96.8 |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.3 | 98.4 | 97.9 | 98.0 | 97.3 |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.4 | 98.2 | 97.7 | 98.1 | 97.4 |
| 35 گزارش‌ها و داشبورد مدیریتی | 97.4 | 98.0 | 98.3 | 98.7 | 97.4 |
| 37 عملکرد کارکنان و خطوط | 97.1 | 97.7 | 97.7 | 97.7 | 97.1 |
| 38 HR officer, list not asked for | 96.9 | 97.6 | 98.3 | 98.2 | 96.9 |
| 38-list HR officer, list of requests | 96.8 | 97.3 | 98.0 | 98.0 | 96.8 |
| 38-pm production manager, list not asked for | 97.3 | 97.8 | 98.3 | 98.2 | 97.3 |
| 38-pm-list production manager, requests at his stage | 96.8 | 97.3 | 98.0 | 98.0 | 96.8 |
| 38-hrm-list HR manager, list of requests | 96.3 | 96.8 | 97.9 | 98.1 | 96.3 |
| 38-owner-list owner, list of requests | 96.9 | 97.6 | 98.0 | 98.2 | 96.9 |
| 38-run [simulated] only hr.labour_rate.run | 97.5 | 98.0 | 98.5 | 98.5 | 97.5 |

The other 30 pages: lowest cell page 16 at 768 with 95.0, then 24 at 390 with 95.1.

**Limits.** `34-empty`, `34-all`, `34-old` and `38-run` are simulated answers. The e2e suites of other phases were not run.

**Open**
- Skills, certificates, training and refusals still show short ids to HR (no `resource.workforce.read`).
- The system cannot check that an overhead rate contains the four costs.
- Rule `p10-standard-cost-4` is PROVISIONAL. Blocking a decision without a name is a choice of this UI.
- The other points of section 5 stay open.

Committed as `6335c13`.

Orchestrator, own runs on the combined code `e1a8bbe`: costing and contract 140 passed, security / jobs / HR / matrix / labour 119 passed, frontend lint, types, 268 unit tests and build ok; restore drill and role check see `step-7/logs/orch_*_combined.log`.
