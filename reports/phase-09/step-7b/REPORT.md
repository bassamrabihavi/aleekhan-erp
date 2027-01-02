# PHASE_09 step 09.7b — F-2: the counter does not read the stock of his place (WORK-AHEAD)

PHASE/STEP: PHASE_09 / 09.7 follow-up
STATUS: IN_REVIEW (advisory; PHASE_09 is not formally started)
COMMIT SHA: the commit "[PHASE_09][09.7b]"; base 4eaac57c
DECISION: DEC-188, PROVISIONAL (DEC-068 default; card of 2027-01-02 10:10 UTC is open). Reversible: `FG_COUNT_HIDES_STOCK = False`.
IMPLEMENTER: aleekhan-implementer subagent (logs 01-09). VERIFICATION: orchestrator (logs 30-42, diff of `api/phase09` read).

## Scope
While a finished-goods count is OPEN, whoever started it or has a line in it gets `null` for every quantity of that place and for every sum that tells it, with `hidden_by_count`. Rule, table of answers and what the counter loses: `docs/discovery/PHASE_09_INTEGRATION_NOTES.md` section 42. No migration, no permission, no change in `dispatch/`.

## Evidence
| Check | Result | Log |
|---|---|---|
| blind, privacy, contract (orchestrator) | 51 passed | 30 |
| API flows, store flows, delivery flows (orchestrator) | 55 passed | 31 |
| E2E phase09, backend up and down (orchestrator) | exit 0 | 40 |
| fidelity pages 26 and 27, enforced (orchestrator) | 2 passed | 41 |
| secret scan | 0 findings | 42 |
| perf of phase 09 | 1 passed | 04 |
| vitest | 409 passed | 07 |
| lint, typecheck, ruff, mypy, makemigrations --check | clean | 05, 06, 08, 09 |

Logs 01 and 02 (implementer) hold 4 failures: old assertions without the new field. Adapted, passed in 03, and the same files ran complete and green in 30 and 31. The new texts were not photographed in a browser: no E2E case opens a page while its own user counts.

## Known rest
- An open count has no cancel and no expiry; the submit needs a line. A forgotten count now hides numbers from its starter. Question for the employer: a cancel by the starter while the count has no line.
- The counter cannot close a return of the quarantine place from the page while he counts it.
- Paper, colleagues, memory and trial moves cannot be closed by the system (checklist, F-2).

## Rollback
Set the switch to False, or revert the commit. No data changes.
