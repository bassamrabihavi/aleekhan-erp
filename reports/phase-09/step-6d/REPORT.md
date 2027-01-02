# PHASE_09 step 09.6d — REV-1951 and REV-1952, and the sixth merge (WORK-AHEAD)

PHASE/STEP: PHASE_09 / 09.6 follow-up
STATUS: IN_REVIEW (advisory; PHASE_09 is not formally started)
COMMIT SHA: the commit "[PHASE_09][09.6] REV-1951/1952"; base b3fdae8d. The merge of PHASE_08 beea2c7c is 595ef2d8.
IMPLEMENTER: aleekhan-implementer subagent (logs 01-10). VERIFICATION: orchestrator (diff and migration read; logs of step-7-merge2).

## Scope
- REV-1952: a serial in work whose open operations do not fit into the horizon no longer makes the run INFEASIBLE. Its fixed work stays, the rest is left out with HARD CAPACITY_INSUFFICIENT, no date and no commitment.
- REV-1951: new migration `0910_phase09_frozen_allocations` (temporary number). The two allocation guards of 0047 accept a use of a machine that is out of use only when it repeats a frozen one of the version that the run started from.
- REV-1953: `roles_check.sh` refuses a database name outside its own prefix (in 595ef2d8).
- REV-1954: report of 09.7 corrected.
- Merge: notes section 40. Design of the two fixes: section 41.

## Evidence
| Check | Result | Log (step-6d) |
|---|---|---|
| new tests on the old code | 12 failed as intended, 4 passed | 01 |
| PHASE_09 migrations | 13 passed | 02 |
| planning, machine, PHASE_05 pure, services, races | 85 passed | 03 |
| PHASE_05 schema and races | 42 passed | 04 |
| PHASE_05 integration, API contract and flows | 209 passed | 05 |
| events, PHASE_09 schema, DEC-011 | 74 passed, 1 failed (count of functions); passes in 10 | 06, 10 |
| migrations PHASE_05, PHASE_08 | 5 / 5 passed | 07, 08 |
| static | clean | 09 |

Sixth merge, on 595ef2d8 (orchestrator, `reports/phase-09/step-7-merge2/logs/`): PHASE_09 engine 388, migrations 17, races 169, schema 155, API and contracts 191; PHASE_08 product 170; matrices and events 65; planning 97; PHASE_07 126 passed (logs 01-09). vitest 407 passed.
Log 10 was ended by its time limit; the same files run one by one in logs 1003-1006, already with 0910.

## Rollback
Reverse 0910 (never refused), revert the commit.
