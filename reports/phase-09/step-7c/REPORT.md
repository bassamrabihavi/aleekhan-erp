# PHASE_09 step 09.7c — REV-1959, 1960, 1962, 1963, 1964 (WORK-AHEAD)

PHASE/STEP: PHASE_09 / 09.7 follow-up
STATUS: IN_REVIEW (advisory; PHASE_09 is not formally started)
COMMIT SHA: the commit "[PHASE_09][09.7c]"; base dd004922
IMPLEMENTER: aleekhan-implementer subagent (logs 01-10). VERIFICATION: orchestrator (logs 30-41; diff of `planning/` and `blind.py` read; pictures looked at).

| Finding | Answer |
|---|---|
| REV-1959 | Fixed in `planning/{apply,runs,snapshot,solver}.py`: run and version take the exact start and end of frozen work from the base version; its minutes are rounded outwards for the search, and frozen uses of one resource that share a minute are one block. Whole-minute versions keep snapshot, hash and plan. No stored data changes |
| REV-1960 | Notes section 41: "started" = a frozen operation in the committed plan |
| REV-1961 | Open, named in checklist 2.4 and F-2 and in notes section 42. PHASE_07 has agreed to build the port; we connect it at the merge, before permissions are seeded |
| REV-1962 | Goods of a return are shown, and an open return can be closed by the counter. Goods of a release in the same place stay hidden, also those that came out of a return. New rest in F-2: `refused_qty` of a shipment line can tell the good part of a refused return put back into the counted place |
| REV-1963 | Receive dialog warns without a number |
| REV-1964 | New E2E case and 12 pictures in `screenshots/`. Found while looking at them: the table of returns showed "پنهان" without the reason; the note is added (orchestrator) |

## Evidence
| Check | Result | Log |
|---|---|---|
| blind, privacy, contract, delivery flows | 72 passed | 30 |
| planning: pure, services, races, machine, delivery planning, API flows | 106 passed | 31 |
| lint, typecheck, vitest (after the last edit) | clean, 409 passed | 32, 33, 34 |
| perf of phases 05 and 09 | 4 passed | 35 |
| E2E phase09 | exit 0 | 40 |
| fidelity pages 26 and 27, enforced | exit 0 | 41 |
| new tests on the old planning code | 3 failed, as intended | 04 |
| ruff, mypy, makemigrations --check | clean | 09, 10 |

The pictures were taken again after the last edit. No migration, no permission.

## After the review (PASS, a60e8af9)
- REV-1965: the combination is named in checklist F-2. No code.
- REV-1966: `frozen_uses` joins two uses only when they share one minute; the checker reports a larger overlap. Log 36.

## Rollback
Revert the commit. A version with seconds then fails again when its machine is retired.
