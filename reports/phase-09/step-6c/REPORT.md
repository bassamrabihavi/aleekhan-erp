# PHASE_09 step 09.6c — REV-1947..1949 (WORK-AHEAD)

PHASE/STEP: PHASE_09 / 09.6 follow-up
STATUS: IN_REVIEW (advisory; PHASE_09 is not formally started)
COMMIT SHA: aebcb80e, base eccad197 (notes sections 37 and 38 are in 350c4b9b)
IMPLEMENTER: aleekhan-implementer subagent (logs 01-09). VERIFICATION: orchestrator (logs 30, 31, diff read).

## Scope
- REV-1947: `planning/programs.valid_consumption`. What the ledger holds is weighed per forecast line, not row by row.
- REV-1948: a frozen operation is carried into the next version exactly as it was committed; a serial whose open work cannot be planned stays in with its frozen work only (`carried_only`) and no longer blocks the plan. SNAPSHOT_VERSION 3.
- REV-1949: text of the third open question.
- No migration, no change of a contract.

**An existing expectation of PHASE_05 was changed:** `test_program_versions_forecast_consumption_and_aggregate_demand`. Forecast 25, three orders of 10 consumed 10, 10 and 5, one is cancelled: stale 5 and total 25 (before: stale 10 and total 30). A cancelled order is the same case as one lowered to zero.

## Evidence
| Check | Result | Log |
|---|---|---|
| delivery planning and status, PHASE_05 pure engine (orchestrator) | 81 passed | 30 |
| PHASE_05 API flows, privacy, ops, races, integration (orchestrator) | 58 passed | 31 |
| delivery | 46 passed | 01 |
| PHASE_05 pure and API | 231 passed, 1 failed (the changed expectation); passes in 07 | 02, 07 |
| PHASE_05 services, integration | 23 / 12 passed | 03, 04 |
| new tests on the code of eccad197 | 8 failed, as intended | 05 |

## Not run
Full suite (DEC-083), PHASE_05 performance, schema and migrations (no schema change), frontend, E2E.

## Open (notes section 38)
An order without a ledger row after another gave forecast back; no link between operations of an old and a new route; open work that does not fit the horizon makes the run INFEASIBLE; a retired machine with frozen work (read, not tried).

## Rollback
Revert the commit. Runs that are approved and not applied are made again once.
