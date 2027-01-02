# PHASE_09 step 09.7e — PHASE_08 56c992fe merged, the store answers Quality (WORK-AHEAD)

PHASE/STEP: PHASE_09 / 09.6 and 09.7 follow-up
STATUS: IN_REVIEW (advisory; PHASE_09 is not formally started)
COMMITS: merge 53943732 (10 text conflicts, both sides kept; 0900 depends on 0811), a1656ba9 (store port), and the commit of this report (one test, documents)
IMPLEMENTER: aleekhan-implementer subagent (port; logs in `step-7e/logs`). VERIFICATION: orchestrator (logs in `step-7-merge3/logs`, diff of the port read).

## Scope
- `dispatch/quality_port.py` implements `quality.ports.StorePort` and is connected once in `PlatformCoreConfig.ready`. It takes no lock; Quality holds the release record, and so does every stock command of ours.
- Notes: section 44. No migration of our own, no permission.
- DEC-190 (cancel of a count) is PROVISIONAL since 16:15 UTC by the two-hour rule.

## Evidence
| Check | Result | Log |
|---|---|---|
| all PHASE_08 tests on the merge | 627 passed, 1 failed | merge3/01 |
| the failed one: it compared the schema across the reverse of 0811 and did not expect a phase on top. Corrected in the test, with the event catalogue | 46 passed | merge3/03 |
| schema, contract, privacy, blind, planning of PHASE_09 | see log | merge3/04 |
| store port and its races | 29 and 16 passed | step-7e/01, 05 |
| PHASE_09 engine, flows, races, migrations | 109, 30, 44, 15 passed; 222 passed and 1 failed in 06, then 91 passed in 11 | step-7e/02, 04, 08, 09, 06, 11 |
| PHASE_08 around blocked goods, port connected | 97 and 94 passed | step-7e/03, 07 |
| E2E phase08, phase08qc (10 cases, among them the changed QC-05) | passed | merge3/10 |
| E2E phase09 | 23 and 1 passed | merge3/14 |
| fidelity 24, 25, 26, 27, 29, 33, enforced | exit 0 | merge3/11 |
| drill with 0911 | 37 PASS, 0 FAIL | merge3/12 |
| rollback rehearsal with 0911 and back to 0811 | see log | merge3/13 |
| lint, typecheck, vitest, ruff, mypy | clean, 542 passed | step-7e/10, 12 |

Log merge3/10 also holds one failed phase09 case. I had started the specs of both phases on one database, and the goods released by phase08qc were added to a figure that phase09 reads. Log 14 is phase09 alone, as it always ran.

## Open
- P2: no page shows the id of a decision on blocked goods, and page 26 asks for it. PHASE_08 is asked to show it on page 25.
- REV-1961 waits for PHASE_07.
