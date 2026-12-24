# PHASE_10 step 10.5 — UI (pages 34, 35, 37, 38)

```
PROJECT: Aleekhan
PHASE: PHASE_10 (work ahead of the formal start)
STEP: 10.5
COMMIT SHA: ca4d977 (rework; first delivery 7b87dd5, WIP 81899d7)
BRANCH/PR: claude/project-thread-nqm510
STATUS: second review PASS (REVIEW.md, advisory); its REV-1228 to REV-1230 are closed in step 10.5b
TIME OF REPORT (UTC): 2026-12-23
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm; no private source used; every demo / E2E value is synthetic and labelled
```

## 1. Scope
Pages 34 (with rates and material prices), 35, 37 and 38, their menu entries and guards. Notes with every adapted
prototype element, the missing pick-list permissions and the API gaps: `docs/ui/PHASE_10_UI.md`. No backend change, no
migration, no new dependency, no widened permission.

## 2. Verification of the first delivery (7b87dd5; superseded by section 5)
| Command (from `frontend/`) | Outcome | Log |
|---|---|---|
| `npm run lint` | exit 0 | `logs/lint.log` |
| `npm run typecheck` | exit 0 | `logs/typecheck.log` |
| `npm test`: 17 files, 228 passed (`phase10.test.tsx`: 36) | exit 0 | `logs/vitest.log` |
| `npm run build` | exit 0 | `logs/build.log` |
| `python3 e2e/fidelity/tools/p10_fit_css.py --check` | exit 0 | `logs/fit_css_check.log` |
| `scripts/e2e.sh` with `e2e/phase10.spec.ts`: 16 passed, backend-down 1 passed | exit 0 | `logs/e2e.log` |
| `FIDELITY_ENFORCE=1 scripts/fidelity.sh`: 34 pages x 4 widths, all >= 95 | exit 0 | `logs/fidelity_all.log` |
| the same with `FIDELITY_P34_INCOMPLETE=1 FIDELITY_PAGES=34` | exit 0 | `logs/fidelity_p34_incomplete.log` |

Orchestrator, own runs: lint and typecheck exit 0, build exit 0, e2e 16 + 1 passed (`logs/orch_*.log`). Unit tests: the first
run had 1 failure of 228 («disappears by itself after the short time»). Cause: the test moved the fake clock before React had
registered the countdown; the page itself was right. Two tests now flush that effect first; 18 of 18 repeated runs of the file
in parallel passed, then the whole set: 228 passed. Fidelity was not measured again by the orchestrator.

**Correction (REV-1221).** The INCOMPLETE row above was called "today's real state". That was wrong. Today a labour rate,
often a machine rate and a material price are missing too; the reviewer measured 92.8 to 93.2 for those states at 768 and
390, below the limit. The folder `fidelity-p34-incomplete` is removed (it is in the git history); its log stays.

Playwright's server lines (`[WebServer]`) are removed from the e2e and fidelity logs; the logs are redacted.

| Page | 1440 | 1180 | 768 | 390 | min |
|---|---|---|---|---|---|
| 34 (complete synthetic estimate) | 97.5 | 98.4 | 97.9 | 98.3 | 97.5 |
| 34 (INCOMPLETE, one case: every rate and price present, only the cost policy open) | 95.1 | 95.7 | 95.4 | 95.7 | 95.1 |
| 35 | 97.4 | 98.0 | 98.3 | 98.8 | 97.4 |
| 37 | 97.1 | 97.7 | 97.7 | 97.7 | 97.1 |
| 38 | 96.8 | 97.4 | 98.0 | 98.0 | 96.8 |

The 30 earlier pages stay at or above 95; the lowest is page 16 with 95.0, as in 06.5.

## 3. Limits of the evidence
- COMPLETE estimates exist only because the seed sets the open cost policy in its own process (TEST-ONLY). The server
  keeps it open; the suite asserts that an estimate made in the UI is INCOMPLETE.
- Page 35 OK / STALE / UNAVAILABLE and lineage, and the error states, are `[simulated]` on rewritten answers.
- «Hidden tab», «blur» and «focus» are dispatched events, not a real screen lock.
- The pay test for a role with skills but without pay rewrites `/me/permissions`; no real role has that combination.
- No screenshot shows a pay value, not even an invented one.
- `owner_admin` holds `hr.payroll.read` in matrix v10.0. «The administrator never sees pay» is tested with `it_ops`.

## 4. Rollback
Revert the 10.5 commits. They touch the frontend, `docs/ui/PHASE_10_UI.md` and this folder only.

## 5. Rework after the first review (REV-1221 to REV-1227)
| Issue | Change | Test |
|---|---|---|
| REV-1221 | the reasons are in a native `<details>`, closed at first, one line for any number of reasons; short names stay in the cost rows; unknown codes are shown generically; texts that were cut at 390 / 768 fit now | unit (1 and 5 reasons, unknown code), e2e PRICE-01 (Enter / Space), six fidelity states of page 34 in every run |
| REV-1222 | margin basis without an amount is «ناقص», both absent «دسترسی محدود» | unit |
| REV-1223 | «same request, no duplicate» only for writes; own texts for reads and for the logged pay read | unit (texts; 503 on a pay view) |
| REV-1224 | «معتبر» only when every material line has an amount | unit |
| REV-1225 | the style id field disappears only when the style comes from the chosen BOM | unit (BOM permission, list 403) |
| REV-1226 | full fidelity run on the final tree, named below | `logs/r1_fidelity_all.log` |
| REV-1227 | STALE text: a source was already stale at the calculation | unit, e2e REP-02 |

**Measured tree.** A separate worktree at `e249e89` plus the uncommitted rework files of `frontend/` (sha256 of
`git diff HEAD -- frontend`: `6ef5cea845e5…`, the same before and after the run; the file list is in `fidelity/BASELINE.md`).
The `frontend/` files are identical to those in the main tree at hand-over. All checks below ran on that tree. The backend
WIP commit `b16a253` is NOT in it: nothing in this table was tested against that backend. The second review then ran unit, browser and fidelity checks
on the clean tree `7cc8dd1` (it contains `ca4d977` and the 10.3b backend); results and the one gate failure of page 34
(REV-1228) are in `REVIEW.md`.

| Command (from `frontend/`) | Outcome | Log |
|---|---|---|
| `npm run lint` | exit 0 | `logs/r1_lint.log` |
| `npm run typecheck` | exit 0 | `logs/r1_typecheck.log` |
| `npm test`: 17 files, 235 passed | exit 0 | `logs/r1_vitest.log` |
| `npm run build` | exit 0 | `logs/r1_build.log` |
| `python3 e2e/fidelity/tools/p10_fit_css.py --check` | exit 0 | `logs/r1_fit_css_check.log` |
| `bash scripts/e2e.sh` with `e2e/phase10.spec.ts`: 16 passed, backend-down 1 passed | exit 0 | `logs/r1_e2e.log` |
| `FIDELITY_ENFORCE=1 bash scripts/fidelity.sh`: 34 pages, 39 result rows x 4 widths, all >= 95 | exit 0 | `logs/r1_fidelity_all.log` |

| Page | 1440 | 1180 | 768 | 390 | min |
|---|---|---|---|---|---|
| 34 complete (TEST-ONLY policy in the seed) | 97.1 | 98.2 | 97.8 | 98.2 | 97.1 |
| 34-policy: only the cost policy open | 97.4 | 98.2 | 97.7 | 98.1 | 97.4 |
| 34-labour: also no labour rate | 97.2 | 98.1 | 97.5 | 98.0 | 97.2 |
| 34-inputs: also no labour rate, machine rate, material price | 97.2 | 98.2 | 97.6 | 98.0 | 97.2 |
| 34-one `[simulated]`: one reason | 97.4 | 98.3 | 97.8 | 98.2 | 97.4 |
| 34-all `[simulated]`: all seven reasons | 97.3 | 98.4 | 98.0 | 98.1 | 97.3 |
| 35 | 97.4 | 98.0 | 98.3 | 98.7 | 97.4 |
| 37 | 97.1 | 97.7 | 97.7 | 97.7 | 97.1 |
| 38 | 96.8 | 97.4 | 98.2 | 98.0 | 96.8 |

The lowest cell of the 30 earlier pages is page 16 at 768 with 95.0; the earlier pages were not changed.

**Limits.** The scores are of the page as it opens; with the reasons opened by the user the calculator panel is taller and
was not scored. In `34-one` and `34-all` only the opened estimate is rewritten, so the version list still shows the seeded
figure. Wide tables (versions at 768; skills, certificates, training, material prices at 390) scroll sideways inside
their panel, so their last columns are partly outside until scrolled.

Committed as `ca4d977` after the orchestrator re-ran part of the checks (`logs/*orch*`).
