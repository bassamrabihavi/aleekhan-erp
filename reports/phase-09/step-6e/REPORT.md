# PHASE_09 step 09.6e — REV-1956 and REV-1957 (WORK-AHEAD)

PHASE/STEP: PHASE_09 / 09.6 follow-up
STATUS: IN_REVIEW (advisory; PHASE_09 is not formally started)
COMMIT SHA: the commit "[PHASE_09][09.6] REV-1956/1957"; base b183b816
IMPLEMENTER: aleekhan-implementer subagent (logs 01-05). VERIFICATION: orchestrator (diff read; log 17 of step-7-merge2).

## Scope
- REV-1956: a lexicographic first step in `planning/solver.py`: as many started serials as fit together are planned, then the normal objective decides. This is the behaviour since 05.3, except that a started serial that cannot fit no longer stops the run.
- REV-1957: a horizon starts and ends on a whole minute (`VALIDATION_FAILED` / `INVALID`).
- No migration, no change of a contract; the text for the shared contract is in notes section 41.

## Evidence
| Check | Result | Log |
|---|---|---|
| planning pure, services, delivery planning, machine, API flows (orchestrator) | 100 passed | step-7-merge2/logs/17 |
| new tests on the old code | 5 failed, as intended | 01 |
| pure, delivery planning, machine, services, races | 90 passed | 02 |
| integration, API contract and flows | 209 passed, 3 failed (the new test itself); pass in 05 | 03, 05 |
| static | clean | 04 |

REV-1958: log 1004 (PHASE_04 migrations) was ended by its time limit after 6 of 9 tests without a failure and is repeated in two parts. Logs 1003 to 1006 ran on b3fdae8d plus the change that became 0f9ed872, not on the bare merge as their first line says.

## Rollback
Revert the commit.
