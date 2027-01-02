# PHASE_09 step 09.6b — follow-ups of the 09.6 review and two gaps of the store (WORK-AHEAD)

PHASE/STEP: PHASE_09 / 09.6 follow-up
STATUS: IN_REVIEW (advisory; PHASE_09 is not formally started)
COMMIT SHA: 76a7b43c, base 46e92906 (last verified state; 40473055 between them is the same work, saved unfinished)
IMPLEMENTER: aleekhan-implementer subagent (logs 01-18). VERIFICATION: orchestrator (logs 30-42, code and migration read).

## Scope
- REV-1941 .. 1946 of reports/phase-09/step-6/REVIEW.md. Table with change and proving test: notes section 37.
- Store: goods list of a place without quantities for the blind count (`listFgCountGoods`); `serial_number` in discrepancies, ledger, returns and count lines.
- Migration 0909 edited in place (temporary number, never released). SNAPSHOT_VERSION 2.
- Files of PHASE_02 and PHASE_05 are touched: commercial/{changes,models,ports}.py, api/phase02/serializers.py, planning/{programs,snapshot,apply}.py, pages 29 and 33.

## Evidence
| Check | Result | Log |
|---|---|---|
| races: delivery engine, delivery, delivery status (orchestrator) | 89 passed | 30 |
| races: PHASE_09 db, engine, stock; PHASE_02; PHASE_05 (orchestrator) | 90 passed | 31 |
| delivery planning, delivery status, PHASE_09 migrations and schema (orchestrator) | 88 passed | 32 |
| PHASE_09 API, contracts (orchestrator) | 89 passed | 33 |
| migrations PHASE_05 / PHASE_07 + 08 (orchestrator) | 5 / 8 passed | 34, 35 |
| Playwright phase09 (orchestrator) | 22 passed; backend-down 1 passed | 40 |
| Playwright phase02 (orchestrator) | 10 passed; backend-down 1 passed | 41 |
| fidelity 26, 27, 29, 33, enforced at 95% (orchestrator) | 2 passed | 42 |
| new tests on the code of 46e92906 | 11 failed, 1 passed (older test) | 07 |
| PHASE_05 / PHASE_02 / PHASE_09 engine and stock | 298 / 429 / 382 passed | 08, 09, 16 |
| contracts and schemas | 257 passed, 1 failed; passes in 18 | 17, 18 |
| vitest; lint; typecheck and build; static | 387 passed; clean | 10-13 |

Logs of failed first runs are kept: 02 and 03 (repeats 14, 15, 18), 04 (repeat 10).
Two of the 11 failures in log 07 prove little: the one about older departures failed on a fixture error, repaired since and not repeated on the old code; the one about version-1 runs failed with a KeyError.

## Not run
The full suite (DEC-083), golden tests with private files, the other E2E suites, migrations of PHASE_02, 03, 04 and 06, Edge, real phones.

## Open questions (notes section 37)
Book quantities in other windows during a blind count; who closes an approved request of a fulfilled order; frozen operations of a delivered serial.

## Rollback
Reverse 0909 (refused while a delivery state exists), revert the commits. Approved runs that are not applied are made again once.
