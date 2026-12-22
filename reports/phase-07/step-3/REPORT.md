# PHASE_07 step 07.3, part A — Pure production engine

```
PROJECT: Aleekhan
PHASE: PHASE_07
STEP: 07.3 part A (rules without a database)
COMMIT SHA: 2c03b17 (reviewed, PASS); Rework 1 on top of it: not committed yet, the orchestrator commits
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
its test. No migration, model, setting, service, route or screen. No other existing module, no `handoff/` and no shared register
changed by the implementer; commit 2c03b17 also contains the decision register of the orchestrator
(`control/decisions/PHASE_07_WORKAHEAD_DECISIONS.md`).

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

## 4. Test evidence (`logs/`, state after Rework 1)
| Command | Result | Log |
|---|---|---|
| `ruff check .`, `ruff format --check .` | PASS, 804 files | `ruff.txt` |
| `mypy .` (backend) | PASS, 508 files | `mypy.txt` |
| both engine test files | 150 passed, 25.84 s | `pytest-engine-phase07.txt` |
| property tests with 20 times the runs: 1 200 oracle routes, 5 000 orders, 8 000 graphs, plus 2 fixed-seed coverage tests | 5 passed, 373 s | `pytest-properties-campaign.txt` |
| planned contract of PHASE_07 | 28 passed | `pytest-contract-planned-phase07.txt` |
| contract files `-m "not django_db"` | 114 passed, 1111 deselected | `pytest-contract-static-all.txt` |
| all backend tests without a database | 905 passed, 6 skipped (private or scanner fixtures), 7160 deselected | `pytest-backend-no-db.txt` |
| `tools/secret_scan.py` | PASS, 0 findings | `secret_scan.txt` |
| REPORT.json against the schema | valid | `report-json-schema.txt` |

- **Unit-level oracle:** follows each physical piece and compares finished quantity, waiting units per edge, room per
  operation, attainable quantity and allowance. The allowance is also shown to be minimal: one less, and the plan is missed.
- **Mutation checks:** 14 switched-off rules are each noticed, and the same run is clean with all rules on. Two checks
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
approved" and used by tests only. N7-1 and N7-5 are APPROVED (a) by the employer (2026-12-22); (b) and (c) of N7-5 are not
built. N7-2, N7-3, N7-4, N7-6, DEC-018 open. N7 ids are not `DEC-###`, so such a refusal carries the id in `detail`, `decision_id` stays null.

## 8. Risks
- **The release check may refuse real routes.** Unclear operations without a part, and routes with several ends, are refused
  rather than guessed; Rework 1 makes this much rarer. How many real packages are affected is unknown here; to be counted before the pilot (P07-R-02, P07-R-03).
- In the middle of a section the join may record units that are not ready; a count cannot see it (discovery 7.2.1).

## 9. Rollback
Delete the new files and revert three changed ones. No data, no migration.

## 10. What part B and 07.2 need
Listed in discovery 6, 7.3.2, 15; in short: a withdrawal row per scrap entry and branch, the sum rule for scrap in
requests, the lifecycle edges of `machines.EDGES`, the `MOVES` check, `lock_order`, `device_event_id` as posting key, a
lock and a cross-order sum per returned-goods source id, and DB triggers that repeat `book.RULES`.

## 11. Review request
PASS of part A as work ahead. Check first: 7.2.1 and its oracle, the refused route shapes, section 5 of this report.

## 12. Rework 1 (REV-0931 to 0937)
| Issue | What was done | Regression test |
|---|---|---|
| REV-0931, 0932 | The unit of an operation without a part follows from its place (discovery 7.2.1): kit, part of the operation before, set, or product. Pieces out of one kit are different units. The reviewer's case (10 kits, 1 body and 1 lining spoiled) now allows 9 | the two cases, two waiting steps, all four families of TC/01 as one line and with parallel part work |
| REV-0933 | A branch is not switched on or off once an operation of its section has a quantity; also refused when the choice would change the multiplier of a used operation | `test_rev_0933_…`, `test_a_choice_that_changes_the_unit_…` |
| REV-0934 | Offline scrap carries `passed_operation_ids` (engine and contract), part of the content hash | `test_rev_0934_…` |
| REV-0935 | Release tries every combination of alternatives and skips, at most 64; failing ones are reported in `refused_choices`, not refused | `test_rev_0935_…`, `test_the_skips_tried_…` |
| REV-0936 | Code unchanged (reworked units do not count); discovery 7.4 and N7-2 now say the same | 8 + 2 gives 8 |
| REV-0937 | Commit, N7-1 and N7-5 corrected in report, discovery, decision inputs, packet, contract markers and policy text | contract test compares with the register |

**Where the rule goes beyond the direction given**
- **A child part is its own piece until it was brought in.** With the kit as common start, the zip and the pocket it will go into,
  or the sole and the lasted shoe, would have counted as one unit. The BAG and SHOE routes were refused because of this;
  the family tests found it.
- **An operation without a part between works on parts** is accepted only while "put together" and "only a set" count the same;
  otherwise `OPERATION_UNIT_UNCLEAR` with what to correct. A single part with quantity 1 is taken as that part.
- **A section needs every operation of one chain to share the unit with every operation of the others.** Before, a chain that
  went on with a different part was counted too low.
- **An operation without a part behind handles (2) counts sets of two**, not single handles; the release warning lists it.

**Independent source for the oracle.** In the test over arbitrary graphs, units, multipliers and sections come from `PartsView`,
which looks at the parts only. It was written by the same implementer from the same definition of a kit, so it proves the
code, not the definition. The definition is for the reviewer and for engineering to confirm. Of 30 000 random graphs 15 559
were accepted (2 614 with a kit, 2 213 with a section) and the two implementations agreed on all of them (separate
count, not a stored log).

**Limits.** Warnings, derived units and refused choices of the release check have no field in the planned contract yet: part B
needs one in the answer of `releaseWorkOrder`. The 64 combinations take about 2.5 to 3.5 s on a synthetic route of 280 operations
and should run before the locks are taken. The TC/01 quantities and parts are synthetic; no real package was tried.
