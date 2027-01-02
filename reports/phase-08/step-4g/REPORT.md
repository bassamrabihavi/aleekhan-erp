# PHASE_08 step 08.4g — small points of the 08.4d/e review, plain texts on page 24 (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.4, seventh part
COMMIT SHA: PENDING (this commit, local, not pushed)
BRANCH/PR: claude/project-thread-30sdj2 (on 39896d35)
STATUS: the three review points and the texts are done
LAST MIGRATION: unchanged, 0809 (only its header text changed; no new database needed)
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

## 1. What was done
| Point | What was done |
|---|---|
| REV-1390 | The gap has a name in notes §47 ("Not covered"): a remnant stays free when its parent is held or rejected later. The sentence in §54 and the header of 0809 no longer claim more. The rule is not built |
| REV-1391 | Three tests: the inspection of the parent alone, the quarantine of the parent alone, a cancelled inspection of the parent |
| REV-1392 | Notes §47 names `INSPECTION_MISSING` for a remnant that was never inspected itself |
| Texts of page 24 | No permission names and no decision numbers any more, also in error messages, dialogs and the stock-time banner. A new test reads the sources of all PHASE_08 pages and fails when one comes back |

Error messages still show the error code and the request number; support needs them.

`ActionError`, `ReasonDialog` and the stock-time banner have a new switch `plain`. The pages of other phases do not use it and look as before; they still show such codes.

## 2. Tests
| Check | Result | Log |
|---|---|---|
| ruff, format, mypy, makemigrations, secret scan | clean | `logs/01_static.log` |
| tsc, eslint, unit tests (PHASE_08, PHASE_06, shared components) | 86 passed | `logs/02_frontend.log` |
| count tests and migrations | 25 passed | `logs/03_pytest_count.log` |
| mutation of the rules behind the new tests | 3 weakened rules, all detected | `logs/04_mutation.log` |
| Playwright, pages of PHASE_06 and PHASE_08 | 16 passed, backend-down 1 passed | `logs/05_playwright.log` |
| fidelity of page 24 | 96.23 / 95.77 / 96.27 / 95.37 % (1440 / 1180 / 768 / 390) | `logs/06_fidelity_page24.md` |

The full suite was not run (DEC-083).

## 3. Open
Question for the employer: should remnants stop too when their lot is held or rejected later? Proposal: yes.
