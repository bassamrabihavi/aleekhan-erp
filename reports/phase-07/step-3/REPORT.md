# PHASE_07 step 07.3, part A — Pure production engine

```
PROJECT: Aleekhan
PHASE: PHASE_07
STEP: 07.3 part A (rules without a database)
COMMIT SHA: PENDING (recorded by the orchestrator)
BRANCH/PR: claude/project-thread-w4pp16 (based on ba99835)
STATUS: PARTIAL — WORK AHEAD, phase NOT formally started, PHASE_06 not accepted; part B (tables, services) not begun
TIME OF REPORT (UTC): 2026-12-22
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm, ALEEKHAN_PRIVATE_DIR not set, no PostgreSQL used
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose and acceptance IDs
The quantity, state, start, offline and calibration rules of `docs/discovery/PHASE_07_DISCOVERY.md` sections 7 and 8 as pure
functions: WIP-01, WIP-02 (conservation, permission flag), WIP-03, WIP-04. The engine half only; no acceptance case is
closed by this part. Settles REV-0915, 0918, 0920 in the rules, and the lock order of REV-0916.

## 2. Actual changes
New package `backend/platform_core/production/`: `refusals` (R7), `policy`, `route`, `book`, `status`, `start`, `offline`,
`calibration`, `locks`, `machines`. New tests: `test_phase07_engine_pure.py`, `test_phase07_engine_properties.py`, helper
`phase07_world.py`, golden `phase07_refusals.golden.json`. Changed: discovery document, `docs/api/planned/phase-07.yaml`,
its test. No migration, model, setting, service, route or screen. No other existing module, `control/`, `handoff/` or shared
register changed.

## 3. REV-0915: the rule
Parallel operations on the same physical unit are counted only inside a **section** (one fork, plain chains, one join). A
unit scrapped on one branch is **withdrawn** on every other branch, at the place where it stood; the scrap entry carries
that place. Finished, attainable and allowance are then exact. Whether two operations share a unit follows from the BOM.
Other shapes are refused at release, naming the operations (discovery 7.2.1).

Two points differ from the preferred solution or go further:
- The loss is recorded **with its place**, not only as a number. A plain sum is right only at the end; before that it is
  wrong for what may still be taken in and for the allowance of single operations. Price: the person who records scrap in
  a section says which parallel operations the unit had passed (`passed_operation_ids`), unless only one answer is possible.
- **Several last operations are refused** (`LAST_OPERATION_UNCLEAR`), so the reviewer's literal route needs a closing step.
  Without any loss, 5 packed and 5 tagged may be ten different bags; no count can tell the finished quantity.

## 4. Test evidence (`logs/`)
| Command | Result | Log |
|---|---|---|
| `ruff check .`, `ruff format --check .` | PASS, 802 files | `ruff.txt` |
| `mypy .` (backend) | PASS, 508 files | `mypy.txt` |
| both new test files | 125 passed, 23.66 s | `pytest-engine-phase07.txt` |
| property tests with 20 times the runs: 1 200 oracle routes, 5 000 orders, 8 000 graphs | 4 passed, 260 s | `pytest-properties-campaign.txt` |
| planned contract of PHASE_07 | 27 passed | `pytest-contract-planned-phase07.txt` |
| contract files `-m "not django_db"` | 113 passed, 1111 deselected | `pytest-contract-static-all.txt` |
| all backend tests without a database | 879 passed, 6 skipped (private or scanner fixtures), 7160 deselected | `pytest-backend-no-db.txt` |
| `tools/secret_scan.py` | PASS, 0 findings | `secret_scan.txt` |
| REPORT.json against the schema | valid | `report-json-schema.txt` |

- **Unit-level oracle:** follows each physical piece and compares finished quantity, waiting units per edge, room per
  operation, attainable quantity and allowance. The allowance is also shown to be minimal: one less, and the plan is missed.
- **Mutation checks:** 13 switched-off rules are each noticed, and the same run is clean with all rules on. Two checks
  (`NEGATIVE`, `REPLACED`) cannot be noticed alone because another check refuses first; they are second nets.
- Not run: DB tests, migrations, concurrency, UI, golden tests with factory figures (none approved).

## 5. Specification errors found
1. Several last operations: "the smallest" overstates the finished quantity even without scrap. Now refused.
2. "One scrap entry in one live request" blocked the rest of a partly replaced entry for ever. Now: units used ≤ units of the entry.
3. Scrap of a merged batch could not be replaced. Now requested in the batch that took its units over.
4. The rounding example with two tags on a finished bag is a route that cannot be counted (one of several built-in
   parts); replaced by another example. The third graph of the 07.1 simulation is refused for the same kind of reason.
5. An order with quantity that is in no batch could become COMPLETED. Now it cannot.
6. RELEASED → COMPLETED in one step is possible (the first posting scraps everything).
7. The lock order did not name the work order, although its state depends on all batches.

## 6. Data integrity and security
Every command is atomic in the book and has a permanent key. No personal data, no credit figure (N7-2 open:
`creditable_first_pass` is a quantity). All test values are synthetic. No secret.

## 7. Decisions
Open items are an explicit `Policy`; without one the engine answers RULE_NOT_APPROVED. `RECOMMENDED` is labelled "not
approved" and used by tests only. N7-1 PROVISIONAL (a). N7-5 being asked: (a) and (c) are built, (b) is not. N7-2, N7-3,
N7-4, N7-6, DEC-018 open. N7 ids are not `DEC-###`, so such a refusal carries the id in `detail`, `decision_id` stays null.

## 8. Risks
- **The release check may refuse real routes.** Operations without a part, and routes with several ends, are refused rather than
  guessed. How many real packages are affected is unknown here; to be counted before the pilot (P07-R-02, P07-R-03).
- In the middle of a section the join may record units that are not ready; a count cannot see it (discovery 7.2.1).

## 9. Rollback
Delete the new files and revert three changed ones. No data, no migration.

## 10. What part B and 07.2 need
Listed in discovery 6, 7.3.2, 15; in short: a withdrawal row per scrap entry and branch, the sum rule for scrap in
requests, the lifecycle edges of `machines.EDGES`, the `MOVES` check, `lock_order`, `device_event_id` as posting key, a
lock and a cross-order sum per returned-goods source id, and DB triggers that repeat `book.RULES`.

## 11. Review request
PASS of part A as work ahead. Check first: 7.2.1 and its oracle, the refused route shapes, section 5 of this report.
