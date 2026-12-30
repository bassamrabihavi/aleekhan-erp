# PHASE_09 step 09.6 — the serial and its order show the delivery (WORK-AHEAD)

PHASE/STEP: PHASE_09 / 09.6 (the part inside the system; sources outside it are only the Rahkaran documents of 09.3/09.4)
STATUS: IN_REVIEW (advisory; PHASE_09 is not formally started)
COMMIT SHA: 4973ebb9, base 2cc58226 (the engine is 811c4b33)
IMPLEMENTER: aleekhan-implementer subagent (logs 30-53). VERIFICATION: orchestrator (logs 60-70, code and migration read).

## Scope
- `commercial/fulfilment.set_delivery_status`: the one door for the delivery states of a serial and its order (C9-6, C9-14, DEC-020).
- Migration 0909 (temporary number): guards, checks at the commit, firm demand of what is still owed, hold and lower quantity of a partly delivered order. It replaces functions of PHASE_02, 05, 06, 07; list in notes section 35.
- UI: labels of the states, the allowed kinds of a change request, the change button of a partly delivered order.
- Test rig: `e2e/phase07_server.py` hid the real Quality connection from every spec; it now passes on what it does not play.
- Found on the way: the list of orders was wider than the page at 768 px with long numbers (PHASE_02); fixed in `pages.css`.

## Evidence
| Check | Result | Log |
|---|---|---|
| status, races, delivery races (orchestrator) | 74 passed | 60 |
| delivery engine, API delivery flows (orchestrator) | 95 passed | 61 |
| PHASE_09 migrations, forward and reverse (orchestrator) | 10 passed | 62 |
| migrations PHASE_08 / 07 / 06 / 05 / 04 / 03+02 | 5 / 3 / 9 / 5 / 9 / 6 passed | 35-40 |
| PHASE_02 | 623 passed, 1 failed; after the fix 412 passed | 41, 49 |
| PHASE_05 / PHASE_07 floor / PHASE_06 / PHASE_08 | 296 / 250 / 113 / 108 passed | 42, 43, 44, 46 |
| contracts, events, matrix, stock engine | 509 passed | 45 |
| PHASE_09 schema | 208 passed, 2 failed; after the fix 149 and 193 passed | 33, 51, 52 |
| roles check as the application role | 485 passed, 0 failed | 47 |
| Playwright phase09 (Gate story and the new order check) | 22 passed; backend-down 1 passed | 69 |
| Playwright phase07 with the changed launcher | 36 passed | 65 |
| fidelity 29 and 33, enforced at 95% | 2 passed, every width at least 95% | 70 |
| ruff, format, mypy, eslint, tsc, vitest | clean; vitest 385 passed | 48, 50 |

Logs of failed runs are kept: 16 (modules were edited during the run; 39 is the repeat), 63 (the launcher), 66 and 67 (768 px), 68 (wrong locator in the new test).

## Not run
The full suite (DEC-083), golden tests with private files, the other E2E suites in full, Edge, real phones. PHASE_02 E2E (10) passed in log 63, before the CSS change.

## Open questions (refused today, notes section 35)
Who closes an order; more pieces after a departure; a lower quantity when nothing has left; any change of a FULFILLED order; pieces in work when a quantity is lowered; whether a departure asks planning for a new schedule.

## Rollback
Reverse 0909 (refused while a delivery state exists), revert the commits.
