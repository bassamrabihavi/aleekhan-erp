# PHASE_10 step 10.5d — names for HR and the cost officer, run refusals, review points of 10.5b

```
PROJECT: Aleekhan
PHASE: PHASE_10 (work ahead of the formal start)
STEP: 10.5d
COMMIT SHA: 60d4716 (measured before the commit as working tree on ee9929b)
BRANCH/PR: claude/project-thread-nqm510
STATUS: done and self-checked; waits for the orchestrator and the review
TIME OF REPORT (UTC): 2026-12-24
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm; no private source used; every value is synthetic and labelled
```

## 1. Scope
- **P10-D14.** Page 38 shows names of people and skill groups to the HR officer and manager (`/hr/members`, `/hr/skill-groups`) and has pickers for them: certificate,
  training, pay request, labour run, proposal of a skill level («person — group»). The cost officer picks the skill group of a labour rate card
  (`/costing/skill-groups`). Roles with the workforce or OPC permission keep these lists. Without an open list, or after a 403: the id, as before.
- **Refusals of the run.** Texts for `LABOUR_RUN_BUSY`, `LABOUR_DATA_CHANGED`, `LABOUR_RUN_TIME_LIMIT` and the 429: nothing was stored, try again.
- **"Provisional".** The UI code of PHASE_10 had no such word. The one mark in `docs/ui/PHASE_10_UI.md` (`p10-standard-cost-4`) now says approved.

| Issue | Change | Test |
|---|---|---|
| REV-1267 | the review dialog says that the amounts are hidden and the review is made without seeing any | unit; e2e RATE-02 (real Finance user, screenshot) |
| REV-1268 | in dialogs the name starts beside its label | e2e PAY-02 at four widths |
| REV-1269 | page 38 at 390: list 200 px high (was 112), actions stay at the edge, number and name are narrower | e2e PAY-02 (production manager, HR manager, owner): whole row fits, buttons in reach, name not covered |
| REV-1270 | an estimate of an older rule: only a new calculation helps | unit |
| REV-1271 | header of `../step-5b/REPORT.md` names 6335c13; its "two rows visible" is corrected | none |

No backend, migration, dependency or permission change. Notes: `docs/ui/PHASE_10_UI.md`.

## 2. Measured tree and checks
Worktree at `ee9929b` plus the uncommitted `frontend/` files. sha256 of `git diff HEAD -- frontend backend`: `bed171faf8b5…`, the same before the first and
after the last command. **Not a clean-commit run.** The uncommitted backend files of another step in the main tree were not in it.

| Command (from `frontend/`) | Outcome | Log |
|---|---|---|
| `npm run lint` | exit 0 | `logs/lint.log` |
| `npm run typecheck` | exit 0 | `logs/typecheck.log` |
| `npm test`: 17 files, 293 passed | exit 0 | `logs/vitest.log` |
| `npm run build` | exit 0 | `logs/build.log` |
| `python3 e2e/fidelity/tools/p10_fit_css.py --check` | exit 0 | `logs/fit_css_check.log` |
| `bash scripts/e2e.sh` with `e2e/phase10.spec.ts`: 18 passed, backend-down 1 passed | exit 0 | `logs/e2e.log` |
| `FIDELITY_ENFORCE=1 bash scripts/fidelity.sh`: 34 pages, 52 result rows x 4 widths, all >= 95 | exit 0 | `logs/fidelity_all.log` |

Failed e2e runs before that:
- `logs/e2e_failed_unapproved_skill.log`: the seeded levels stood on a skill that was not approved, which `/hr/members` does not list. The seed now has two on an approved
  skill and one on a proposed one. The limit is real, see section 3.
- `logs/e2e_failed_name_covered_390.log`: the fixed action column covered the end of the name at 390. Fixed in the styles.

| Page | 1440 | 1180 | 768 | 390 | min |
|---|---|---|---|---|---|
| 34 COMPLETE, reviewed | 97.1 | 98.1 | 97.8 | 98.2 | 97.1 |
| 34-new COMPLETE, made through the UI, not reviewed | 97.1 | 98.1 | 97.8 | 98.2 | 97.1 |
| 34-labour INCOMPLETE: no labour rate | 97.2 | 98.1 | 97.6 | 98.1 | 97.2 |
| 34-overhead INCOMPLETE: no overhead rate | 97.1 | 98.1 | 97.6 | 97.9 | 97.1 |
| 34-inputs INCOMPLETE: no labour, machine and overhead rate, no material price | 97.1 | 98.1 | 97.5 | 97.9 | 97.1 |
| 34-waiting INCOMPLETE: work minutes on a waiting operation, no rule | 97.2 | 98.1 | 97.6 | 98.1 | 97.2 |
| 34-hidden finance manager, hidden labour rate: no amount | 95.3 | 96.2 | 97.9 | 98.4 | 95.3 |
| 34-commercial commercial officer, no breakdown | 96.8 | 97.7 | 97.4 | 98.0 | 96.8 |
| 34-outdated outdated: a price and a rate were replaced | 97.5 | 98.6 | 98.0 | 98.4 | 97.5 |
| 34-outdated-fin finance manager, outdated, review closed | 95.6 | 96.6 | 98.0 | 98.5 | 95.6 |
| 34-empty [simulated] no estimate and no quote yet | 96.8 | 97.6 | 98.1 | 98.1 | 96.8 |
| 34-all [simulated] INCOMPLETE: every reason of the contract | 97.3 | 98.4 | 97.9 | 98.0 | 97.3 |
| 34-old [simulated] an estimate of the older rule: these costs have no rule | 97.3 | 98.2 | 97.7 | 98.0 | 97.3 |
| 35 گزارش‌ها و داشبورد مدیریتی | 97.4 | 98.0 | 98.3 | 98.7 | 97.4 |
| 37 عملکرد کارکنان و خطوط | 97.1 | 97.7 | 97.7 | 97.7 | 97.1 |
| 38 HR officer, list not asked for | 97.3 | 97.7 | 98.1 | 98.2 | 97.3 |
| 38-list HR officer, list of requests | 97.1 | 97.4 | 97.7 | 97.7 | 97.1 |
| 38-pm production manager, list not asked for | 97.3 | 97.8 | 98.3 | 98.2 | 97.3 |
| 38-pm-list production manager, requests at his stage | 96.7 | 97.2 | 97.9 | 97.8 | 96.7 |
| 38-hrm-list HR manager, list of requests | 96.5 | 96.9 | 97.7 | 97.9 | 96.5 |
| 38-owner-list owner, list of requests | 96.9 | 97.6 | 98.0 | 97.9 | 96.9 |
| 38-run [simulated] only hr.labour_rate.run | 97.5 | 98.0 | 98.5 | 98.5 | 97.5 |

The other 30 pages: lowest cell page 16 at 768 with 95.0, then 19 and 24 at 390 with 95.1. No weight, threshold or tolerance was changed.

## 3. Limits
- `/hr/members` has approved skills only: a level on a skill that is not approved, or no longer, shows its short id to HR.
- Machine groups have no names for HR and the cost officer: typed id.
- The three new refusals and the 429 are covered by unit tests with simulated answers, not by e2e.
- `34-empty`, `34-all`, `34-old` and `38-run` are simulated answers. The e2e suites of other phases were not run.

## 4. Open
- May Finance review an estimate with all amounts hidden? The server allows it; the page now says so plainly (REV-1267).
- The other open points of `../step-5b/REPORT.md` and `../step-5c/REPORT.md` stay.

## 5. Rollback
Revert the commit of this step (frontend, `docs/ui/PHASE_10_UI.md`, the corrections in `../step-5b/REPORT.md`, this folder).
