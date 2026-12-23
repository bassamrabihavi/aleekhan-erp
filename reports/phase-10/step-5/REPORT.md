# PHASE_10 step 10.5 — UI (pages 34, 35, 37, 38)

```
PROJECT: Aleekhan
PHASE: PHASE_10 (work ahead of the formal start)
STEP: 10.5
COMMIT SHA: 7b87dd5 (first part in WIP commit 81899d7)
BRANCH/PR: claude/project-thread-nqm510
STATUS: COMPLETE, verified by the orchestrator (pending review)
TIME OF REPORT (UTC): 2026-12-23
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm; no private source used; every demo / E2E value is synthetic and labelled
```

## 1. Scope
Pages 34 (with rates and material prices), 35, 37 and 38, their menu entries and guards. Notes with every adapted
prototype element, the missing pick-list permissions and the API gaps: `docs/ui/PHASE_10_UI.md`. No backend change, no
migration, no new dependency, no widened permission.

## 2. Verification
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

Playwright's server lines (`[WebServer]`) are removed from the e2e and fidelity logs; the logs are redacted.

| Page | 1440 | 1180 | 768 | 390 | min |
|---|---|---|---|---|---|
| 34 (complete synthetic estimate) | 97.5 | 98.4 | 97.9 | 98.3 | 97.5 |
| 34 (INCOMPLETE, today's real state) | 95.1 | 95.7 | 95.4 | 95.7 | 95.1 |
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
