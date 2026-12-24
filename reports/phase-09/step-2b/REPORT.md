# PHASE_09 step 09.2 part B — finished goods stock and delivery, database only (WORK-AHEAD)

PHASE/STEP: PHASE_09 / 09.2 part B (part A: `reports/phase-09/step-2`)
STATUS: IN_REVIEW (advisory; PHASE_09 is not formally started)
COMMIT SHA: becc236 (B1: 17402bc, B2: 0f3b373, rework 1: becc236), base e862084
IMPLEMENTER: aleekhan-implementer subagent. VERIFICATION: orchestrator, logs 01-05 on 0f3b373, logs 11-15 on becc236.

## Scope
- B1, migrations 0903-0905: receipt, discrepancy, stock ledger, balance, blind count.
- B2, migrations 0906-0908: pick, departure, delivery proof and results, returns of five origins, closing and re-opening history of a serial. The later
  shipment states, refused by the database since part A, are open now, each with its proof.
- Not built: engine, API, UI, permissions, events. Nothing is reachable by a user.
- Contract: `docs/discovery/PHASE_09_DISCOVERY.md` sections 5 to 7. Chosen readings, lock order and duties of the engine: `PHASE_09_INTEGRATION_NOTES.md` sections 27, 28.

## Gate cases on this level
3 of 10, then 7 of 10; one departure per pick; a serial is closed only when nothing is outstanding and is opened again by a return; goods on QC hold are neither
picked nor shipped (also in a race). Tests: `test_phase09_delivery_schema.py`, `test_phase09_delivery_races.py`, `test_phase09_stock_schema.py`, `test_phase09_stock_races.py`.

## Evidence
| Check | Result | Log |
|---|---|---|
| ruff, format, mypy (688 files), makemigrations --check, secret scan | clean, 0 findings | logs/01_static.log |
| delivery schema and races | 82 passed | logs/02_pytest_delivery.log |
| stock schema and races, part A schema, shared schema | 94 passed | logs/03_pytest_stock.log |
| engine and API of part A, contracts, events | 312 passed | logs/04_pytest_part_a.log |
| PHASE_09 and PHASE_08 migrations, reverse and forward | 11 passed | logs/05_pytest_migrations.log |
| roles_check.sh (implementer, before the commit) | 452 passed, 0 failed | logs/06_roles_check.log |
| db_roundtrip.sh zero, head, zero, head (implementer, before the commit) | OK, no schema difference | logs/07_db_roundtrip_tail.log |

Reported by the implementer, not repeated: every rule of 0907 disabled one at a time was caught by a test. Of about 50 hand-made changes four survived; the implementer judges them
redundant. These runs were before the last fix (a deadlock of the commit check, closed by narrowing it to shipments that have left).

## Known failures and tests not run
- `test_phase07_migrations.py::test_reverse_leaves_nothing_…` fails only on its limit of 90 s (its schema assertions pass; 89 s before B1, 100 s with B1). PHASE_07 changes
  the test (its answer of 2026-12-24 11:48 UTC).
- Migration tests of PHASE_03 to 07 were not run on 0906-0908. With B1: 03, 04, 05 and 06 passed (reported by the implementer).
- One guard in PHASE_08's 0805 changed after d1b113c (their 938aacd); it comes with the next merge.

## Gaps
- **The serial status belongs to PHASE_02 and refuses the delivery steps today.** Without that function goods can leave only once: after a re-opening nothing
  puts the status back. It has to be written before the engine is usable (C9-6, C9-14).
- A changed order quantity demands its closeout only at the next command on the serial.
- `DB_RULES` of the engine does not know the names of 0904 and 0907.

## Open for the employer
- Correcting a recorded delivery result downwards: asked by card 2026-12-24 about 13:58 UTC, recommended: warehouse manager with a reason. Today the database refuses it.
- Later: who corrects a wrong Rahkaran receipt number; whether a surplus found in a count is booked as a receipt; a step for insurance or damage after a loss.

## Rework 1 (REV-0970 to 0976 of PHASE_09; commit becc236)
| REV | Change |
|---|---|
| 0970 | `ck_fg_stock_ledger_within_return`: under the lock of the return, in every state, no entry beyond what the return names |
| 0971 | `ck_fg_stock_ledger_surplus_restores`: a surplus only restores what counts took out before. Pieces beyond that were never received: reject the count, receive them, count again (technical decision of the orchestrator) |
| 0972 | one function locks order lines, sorted by their own id; the draw trigger no longer runs after a departure |
| 0973 | `ck_dispatch_return_within_release`: quantity per shipment line and release |
| 0974 | departure on the same day (Tehran), not before the match, not in the future; cause and person of a closeout proved by the row that caused it, limits in notes section 28 |
| 0975 | nothing of a release leaves while Production took a receipt of it back alone; asked PHASE_07 for a guard |
| 0976 | the shortfall of a wrong-grade return is a discrepancy of its own |

| Check on becc236 | Result | Log |
|---|---|---|
| static checks, secret scan | clean, 0 findings | logs/11_static_r1.log |
| delivery schema and races | 95 passed | logs/12_pytest_delivery_r1.log |
| stock schema and races, part A schema, shared schema | 95 passed | logs/13_pytest_stock_r1.log |
| part A engine and races, events | 166 passed | logs/14_pytest_part_a_r1.log |
| PHASE_09 migrations | 7 passed | logs/15_pytest_migrations_r1.log |
| roles_check.sh, db_roundtrip.sh (implementer) | 452 passed; round trip OK | logs/16, 17 |
| mutation of 0904 and 0907 (implementer) | 132 of 132 rules killed; 71 finer changes, 5 survive, listed in section D | logs/08_mutation.log |

Known gap: if QC decides more pieces under a release than left under it, the return waits in quarantine. PHASE_08 is asked to refuse such a decision.
