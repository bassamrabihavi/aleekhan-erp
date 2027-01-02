# PHASE_09 step 09.7d — a count started by mistake can be cancelled (WORK-AHEAD)

PHASE/STEP: PHASE_09 / 09.7 follow-up
STATUS: IN_REVIEW (advisory; PHASE_09 is not formally started)
COMMIT SHA: the commit "[PHASE_09][09.7d]"; base f0f48e49
DECISION: employer card of 2027-01-02, 14:15 UTC, still open; built with the recommended option. No DEC id yet.
IMPLEMENTER: aleekhan-implementer subagent (logs 01-13). VERIFICATION: orchestrator (logs 30-41; migration, engine, API and ops diff read; pictures looked at).

## Scope
Who started a finished-goods count may cancel it while it is OPEN and has no line, with a reason. Last state CANCELLED, nothing posted, no approval. Migration `0911_phase09_count_cancel` (temporary number); `POST /fg/counts/{count_id}/cancel` (52 operations, 45 paths); page 26. Permission `fg.count.manage`, nothing seeded. Notes: section 43.

## Evidence
| Check | Result | Log |
|---|---|---|
| all PHASE_09 tests without races, migrations and perf, part a | 366 passed, 1 failed | 30 |
| the failed one (an assertion without `hidden_by_count`), corrected | 1 passed | 33 |
| the same, part b, with the event catalogue | 317 passed | 31 |
| all PHASE_09 races | 172 passed | 32 |
| migrations 09 forward and back | 8 + 6 passed, 1 failed on a wrong name in the test, passed in 12 | 09, 10, 12 |
| E2E phase09 | exit 0 | 40 |
| fidelity pages 26 and 27, enforced | exit 0 | 41 |
| vitest | 410 passed | 07 |
| lint, typecheck, ruff, mypy, makemigrations --check | clean | 05, 06, 13 |

**Correction of 09.7b and 09.7c.** Three tests compared the engine's views with the contract and did not know the field `hidden_by_count`, which the API adds: in `test_phase09_stock_engine_services`, `test_phase09_delivery_engine` and `test_phase09_engine_services`. They were red on cef90330, a60e8af9 and f0f48e49. Those steps had not run these files, and their reports did not say so. Product code was not affected.

## Outstanding
`drill.sh` (now expects 12 rows) and `rollback_rehearsal.sh` were changed and not run. They run after the merge of PHASE_08, which changes the migrations again.

## Rollback
Reverse 0911. It is refused (`PHASE09_ROLLBACK_REFUSED`) while a cancelled count exists.
