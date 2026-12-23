# PHASE_07 step 07.3, part A — Pure production engine

```
PROJECT: Aleekhan
PHASE: PHASE_07
STEP: 07.3 part A (rules without a database)
COMMIT SHA: 2c03b17 (part A), ebb2820 (Rework 1, reviewed: REWORK); 0abc11f (Rework 2), 5267ec3 (section 14, reviewed: REWORK); 7f4bf3c (Rework 3, section 15, merge 30a2d6f); section 16: d8c1c8e
BRANCH/PR: claude/project-thread-w4pp16 (based on ba99835)
STATUS: PARTIAL — WORK AHEAD, phase NOT formally started, PHASE_06 not accepted; part B: services in section 20, fe044ff
TIME OF REPORT (UTC): 2026-12-23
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
that place. Finished, attainable and allowance then follow the pieces. Which operations share a unit: section 13 (Rework 2).
Other shapes are refused at release, naming the operations (discovery 7.2.1).

Two points differ from the preferred solution or go further:
- The loss is recorded **with its place**, not only as a number. A plain sum is right only at the end; before that it is
  wrong for what may still be taken in and for the allowance of single operations. Price: the person who records scrap in
  a section says which parallel operations the unit had passed (`passed_operation_ids`), unless only one answer is possible.
- **Several last operations are refused** (`LAST_OPERATION_UNCLEAR`), so the reviewer's literal route needs a closing step.
  Without any loss, 5 packed and 5 tagged may be ten different bags; no count can tell the finished quantity.

## 4. Test evidence (`logs/`, state after Rework 2)
| Command | Result | Log |
|---|---|---|
| `ruff check .`, `ruff format --check .` | PASS, 806 files | `ruff.txt` |
| `mypy .` (backend) | PASS, 510 files | `mypy.txt` |
| the three engine test files | 214 passed, 40.38 s | `pytest-engine-phase07.txt` |
| campaign, 20 times the runs, on 4 cores: 1 200 oracle routes, 5 000 orders, 12 000 random processes, 300 runs per hand-written route | 2 + 2 + 45 + 9 passed, longest core 200 s | `pytest-properties-campaign.txt` |
| planned contract of PHASE_07 | 28 passed | `pytest-contract-planned-phase07.txt` |
| contract files `-m "not django_db"` | 114 passed, 1111 deselected | `pytest-contract-static-all.txt` |
| all backend tests without a database | 969 passed, 6 skipped (private or scanner fixtures), 7160 deselected | `pytest-backend-no-db.txt` |
| `tools/secret_scan.py` | PASS, 0 findings | `secret_scan.txt` |
| REPORT.json against the schema | valid | `report-json-schema.txt` |

- **Unit-level oracle:** follows each physical piece and compares finished quantity, waiting units per edge, room per
  operation, attainable quantity and allowance. The allowance is also shown to be minimal: one less, and the plan is missed.
- **Mutation checks:** 13 switched-off rules (properties) and 6 cases of the route rule are each noticed, and the same run is clean with all rules on. Two checks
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
Every command is atomic in the book and has a permanent key. No personal data, no credit figure (DEC-113 open:
`creditable_first_pass` is a quantity). All test values are synthetic. No secret.

## 7. Decisions
N7-k = DEC-(111+k). Open items are an explicit `Policy`; without one the engine answers RULE_NOT_APPROVED with the
`decision_id`. DEC-112 and DEC-116 are APPROVED (a) by the employer (2026-12-22). DEC-115 (a) is PROVISIONAL since 2026-12-23
00:33 UTC (DEC-068), reversible. DEC-113, 114, 117 and DEC-018 are open; `RECOMMENDED` is for tests only.

## 8. Risks
- **The release check may refuse real routes.** Unclear operations without a part, and routes with several ends, are refused
  rather than guessed; Rework 2 refuses more than Rework 1 did. How many real packages are affected is unknown here; to be counted before the pilot (P07-R-02, P07-R-03).
- In the middle of a section the join may record units that are not ready; a count cannot see it (discovery 7.2.1).

## 9. Rollback
Delete the new files and revert the changed ones. No data, no migration.

## 10. What part B and 07.2 need
Listed in discovery 6, 7.3.2, 15; in short: a withdrawal row per scrap entry and branch, the sum rule for scrap in
requests, the lifecycle edges of `machines.EDGES`, the `MOVES` check, `lock_order`, `device_event_id` as posting key, a
lock and a cross-order sum per returned-goods source id, and DB triggers that repeat `book.RULES`.

## 11. Review request
PASS of part A as work ahead. Check first: 7.2.1 and its oracle, the refused route shapes, section 5 of this report.

## 12. Rework 1 (REV-0931 to 0937)
**Corrected by Rework 2 (REV-0945):** the statements below about "counted" routes held only for the implementer's own definition
and for BOMs that engineering does not accept. The unit rules, `PartsView` and the figures of this section are replaced.

| Issue | What was done | Regression test |
|---|---|---|
| REV-0931, 0932 | The unit of an operation without a part follows from its place (discovery 7.2.1): kit, part of the operation before, set, or product. Pieces out of one kit are different units. The reviewer's case (10 kits, 1 body and 1 lining spoiled) now allows 9 | the two cases, two waiting steps, the families of TC/01 (then with a BOM that engineering does not accept) |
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

## 13. Rework 2 (REV-0941 to 0945)
**Rule (discovery 7.2.1).** What flows into an operation stays in its unit, whatever part it names. Parallel operations after a
common operation that made or joined something work on one unit. Only a common kit (an operation without a part, before any
work on parts) leads to different units, and only when every cut part of the BOM has an operation of its own. What is not
stated counts as one unit, with a warning that names the operations; where that has no countable shape it is refused.
After something was made, work on one of several pieces of a unit is refused.

| Issue | What was done | Regression test |
|---|---|---|
| REV-0941 | the rule above; `m` may only rise after a kit | routes 02, 13, 20, 39, 40: 10 bags, one spoiled at each of two operations = 8; two handles of two bags |
| REV-0942 | "an operation without a part after a single part is that part" is removed (kept for WAIT) | route 36 = 8 |
| REV-0943 | two parts named behind a made part are one unit; a kit stays accepted | routes 38, 41, 42 = 8; the strip as a kit (23 corrected) |
| REV-0944 | warning `COUNTED_AS_ONE_UNIT` names the parallel operations, `PART_WITHOUT_OPERATION` the BOM parts | routes 16 and 03 |
| REV-0945 | corrected in discovery 7.2.1, 7.3, 7.7 and in section 12 | - |

**Reviewer's routes** (`phase07_shop.py`, written from the physical process; 04 left out, its BOM is not valid; none too high):

| Result | As written | BOM lists only parts with an operation |
|---|---|---|
| right in every run | 24: 02, 06, 07, 09, 10, 12 to 15, 18 to 20, 22, 24, 25, 27, 28, 31, 34, 36 to 40 | 34 |
| too low, with warning | 4: 03, 16, 17, 29 | 2: 16, 17 |
| refused, `OPERATION_UNIT_UNCLEAR` | 8: 01, 05, 08, 11, 21, 30, 32, 33 | 0 |
| refused, `OPERATION_ON_BUILT_IN_PART` | 3: 23, 26, 35 | 3; right once corrected |

Route 07 was given a valid BOM (a pocket assembly with front and zip). What engineering writes for the refused ordinary ones:
an operation for every cut part (the eight), no part on a strip that is only material (23), the assembly once pieces are
fixed (26), one check per part instead of one for the set (35). For 16 and 17: the part on each parallel operation.

**Fixtures.** Every BOM in the engine tests has cut parts as leaves; a test checks this for the hand-written routes, the families
and 500 random ones. `PartsView`, `made_from` and the arbitrary graphs are removed: they shared the definition of the engine.

**Known limit, too high** (an unnamed cutting step taken for a kit): closed in section 14.

**Found on the way.** A box that only joins at packing made a route with a kit start refused ("two starts on one unit"); the
product now leaves out parts worked on beside it.

**Changed outputs for part B.** Policy keys are DEC ids; `IN_FORCE` = approved + provisional; `decision_id` is filled and
`ProposalNotApproved` is gone; two new warnings and `Route.assumed` / `Route.unnamed`; units and multipliers of operations
without a part can differ from ebb2820; more routes are refused. Do not keep multipliers computed with ebb2820.

## 14. Integration with the database part (after merge 2bfe7d2)
Commits: 3b38bf9 (07.2 part A), 0abc11f (engine Rework 2), 2bfe7d2 (merge). Committed as 5267ec3. **The kit
confirmation of this section is replaced by section 15.**

- **Kits are confirmed.** `releaseWorkOrder` carries `confirmed_kit_operation_ids`, exactly the derived ones; otherwise
  `KIT_NOT_CONFIRMED` names the difference. `getWorkOrderRouteCheck` answers refusal, warnings, derived units, refused choices and
  `kits_to_confirm`. Who confirmed is stored in `production_work_order_kit` (report 07.2, section 12). An honest person does not
  confirm a cutting step, so the case that gave 9 instead of 8 is not released; a false confirmation still gives 9 (tested).
  Routes 41 and 42 are refused as written and right once the cut names its part. The random processes no longer leave the case out.
- **DEC-114 is PROVISIONAL (a)** in `IN_FORCE`, contract and documents. DEC-113, DEC-117 and DEC-018 stay open. The contract
  test reads decisions as `N7-k` or `DEC-nnn`, from the work-ahead register or the decision log.
- **Contract:** 102 operations, 93 paths, 87 refusal reasons, 16 operations wait for open proposals.
- **Limit.** The 64 combinations of optional operations stay; a batch that leads to another kit is checked again.
- **For decision, not done.** Now that kits are confirmed, "every cut part has its own operation" only protects against a careless
  confirmation. Without it the eight routes refused with `OPERATION_UNIT_UNCLEAR` would probably be accepted; not tested.

| Check | Result | Log |
|---|---|---|
| engine (pure, properties, routes) | 215 passed | `pytest-engine-phase07.txt` |
| planned contract / static contract | 29 / 115 passed | `pytest-contract-planned-phase07.txt`, `pytest-contract-static-all.txt` |
| backend without database | 975 passed, 6 skipped | `pytest-backend-no-db.txt` |
| campaign, scale 20, with the new rule | 58 passed | `pytest-properties-campaign.txt` |
| ruff, format, mypy (524 files), secret scan | pass, 0 findings | `ruff.txt`, `mypy.txt`, `secret_scan.txt` |

## 15. Rework 3 (REV-0951 to 0953)
| Issue | What was done | Regression test |
|---|---|---|
| REV-0951 | The person no longer confirms kits but every place where the count uses *separate pieces* (`separate.py`). Not exactly confirmed: `SEPARATE_PIECES_NOT_CONFIRMED` names missing and extra pairs, at release and per batch | routes 50 to 53, PCK-010 with a ready-made body (58): honest person: not released; everything confirmed: 9 instead of 8; written correctly: 8. Common cutting (54) is confirmed and right |
| REV-0952 | A BOM part without an operation is the warning `PART_WITHOUT_OPERATION` | routes 01, 05, 08, 11, 21, 30, 32, 33 accepted and right; 03 and 29 right instead of too low |
| REV-0953 | Text corrected; `attainable_qty` says in the contract that it can be too high inside a section | 5 bodies, 4 zips, 4 handles, mixed: attainable was too high on the way, finished never |
| Text of the refusal | two parallel groups in a row: "put a joining step (for example a check) between them" | `test_two_parallel_groups_after_one_another_need_a_joining_step` |

**The question.** One line per pair of branches: "from these two operations on, until they come together, the two sides never work on
the same physical piece". Stored is the first operation of each side. BAG has 5 lines, PCK 4, BLT 2, SHOE 6, each as one line 0.
**Why it is enough.** Every pair of parallel operations is either one unit inside a section or covered by a line; no line can be
left out. Argument in `separate.py` and discovery 7.2.1, tested on 120 arbitrary graphs (1 440 in the campaign) and on all named routes.

**Beyond the review: several pieces of one product.** "Paint handle" on a bag that comes in with both handles on counts 2 per bag; one
handle of bag A and one of bag B are then two bags, the engine said one. No parallel operation is involved, so the pair
question alone does not cover it. A second kind of line, `PIECES`, names the operation and the one that puts the pieces together. It
fits the same table, **but these two operations are not parallel: a database guard must not demand that.**

**When the pair is not true** the order is not released. Engineering names the same part, or the assembly, on both sides: one unit. Two
starts need one common operation first. Limit: that common operation must come *directly* before both. If something else lies
between (PCK-010, then the slots, then the gluing), the route is refused and the text asks for a check of the body.

**Random processes.** Two oracles, one honest person who answers from the objects:

| 1 500 processes each, 25 runs, physics and final checks of the reviewer | Separate pieces | One ready-made part |
|---|---|---|
| too high | **0** | **0** |
| right in every run | 1 253 | 1 081 |
| too low, with warning | 0 | 5 |
| not released, a pair is not true | 0 | 61 |
| refused, `SHARED_UNIT_ROUTE_NOT_SUPPORTED` / `OPERATION_UNIT_UNCLEAR` | 247 / 0 | 250 / 103 |

The same generator is now in the repository (`random_process`), with a third kind: a ready-made part that several starts take.

| Check | Result | Log |
|---|---|---|
| engine (pure, properties, routes) | 420 passed in 58 s | `pytest-engine-phase07.txt` |
| campaign, scale 12, four cores | 1 527 passed | `pytest-properties-campaign.txt` |
| reviewer's physics with the honest person | table above | `reviewer-oracle-honest-person.txt` (script not in the repository) |
| planned contract / static contract | 31 / 117 passed | `pytest-contract-planned-phase07.txt`, `pytest-contract-static-all.txt` |
| backend without database | 1 182 passed, 6 skipped | `pytest-backend-no-db.txt` |
| ruff, format (827 files), secret scan | pass, 0 findings | `ruff.txt`, `secret_scan.txt` |
| mypy (525 files) | **5 errors**, all in `phase07_factories.py`, `test_phase07_guards.py`, `test_phase07_db_equivalence.py`: they still use the kit interface and are changed by the database part | `mypy.txt` |

Database tests were not run here. Measured once: a synthetic route of 283 operations with 20 branches gives 200 lines in 2.0 s.

## 16. Integration with the database part and three decisions
- The database part uses the new interface; the 5 mypy errors of section 15 are gone (525 files clean).
- DEC-113, DEC-114 and DEC-115 are APPROVED (a), 2026-12-23. `policy.APPROVED` holds them; nothing is PROVISIONAL now. Text and markers in the
  contract, the discovery and the decision documents follow. No counting rule changed.
- DEC-113 (a) confirms the careful reading of `creditable_first_pass`: only first-pass good work earns. It returns a quantity. The SWU
  number is open, so every earned figure stays `NOT_DECIDED`. `reviseShiftTarget` (person-minutes) no longer waits: 15 pending operations.
- The equivalence test against the database found no engine error; it found one in a guard (step 2, section 13).
- Engine and planned contract: 451 passed; backend without a database: 1 182 passed, 6 skipped (`reports/phase-07/step-2/logs/64_rw1_*.log`).

## 17. Settled units of a reversed receipt (`RECEIPT_REVERSED`)
Commit: dd86c8f. Confirmed by PHASE_08 and PHASE_09 by thread message, 2026-12-23 (after this commit).
- **Gap.** Receipts 60 and 40, the 40 wrong and reversed. Units Quality then sends to rework or scrap had no way out: the disposition cannot
  be reversed while the 60 are received. Reversal of a whole disposition stays as it was.
- **Engine.** `open_returned_goods(..., source_receipt=)` with the new source kind. `settled` and `dealt_with` (received + settled) stand in
  every place where a net receipt counts: receivable, receipts, reversal of a disposition, undo and scrap, split, merge, FG_RECEIVED, closing.
  `sent_back` leaves settled units out. No new refusal code; the golden file is unchanged.
- **Refusals.** No receipt named `REQUIRED`; named for another kind, unknown or of another batch `INVALID`; not reversed `STATE_NOT_ALLOWED`;
  above the receipt `RETURN_EXCEEDS_RETURNED_QTY`; received again before `GOODS_ALREADY_RECEIVED`; release taken back before
  `DISPOSITION_REVERSED`. A receipt after the settlement: `RECEIPT_EXCEEDS_RELEASED`.
- **Contract and discovery.** `GoodsSourceKind`, texts of `WorkBatch`, finished-goods and returned-goods rule; sections 6, 7, 8, 15, 16.
- **Not clear, left as for STORE_BLOCKED:** `short_qty` stays 0 and no replacement is possible when settled units are scrap.

| Check | Result | Log |
|---|---|---|
| engine (pure, properties, routes) and planned contract; example 100 / 60 + 40 included | 463 passed | `70_settle_engine_contract.log` |
| settlement rules switched off: 3 in the random runs, 3 in the unit tests | all noticed (in the same run) | same |
| database against engine | step 2, section 14 | `reports/phase-07/step-2/logs/72_settle_equivalence_*.log` |

## 18. DEC-117 (a) APPROVED; contract fields
Commit: 48d022b.
- `policy.APPROVED` holds DEC-117 (a), 2026-12-23 06:06 UTC; only DEC-018 was still "recommended" then. The engine reverses; **the service checks who and
  until when** (discovery 7.3.2, contract `reversal_rule`, reason `REVERSAL_WINDOW_CLOSED`). 14 operations still waited for a proposal at this commit; DEC-118 followed (section 19).
- `WorkBatch` has `fg_settled_qty` and `source_receipt_id`.
- Discovery section 15: confirmation of both phases, GRADE_ERROR through STORE_BLOCKED, the release record of the good part (asked of PHASE_08, not
  confirmed), and the open point that an order can close as complete although settled scrap was never delivered.
- Test: the final figures are the same whether the rework is settled before or after the good pieces are received again.

| Check | Result | Log |
|---|---|---|
| engine and planned contract; static contract | 465 passed; 119 passed | `80_dec117_engine_contract.log` |

## 19. DEC-118 (a) in the contract and the documents
Commit: b892fc9. No engine change.
- The three handover operations no longer wait (11 pending operations left). `handover_rule` describes who closes, who decides and the marker.
- Event `production.shift.handed_over` also carries `same_person`, so that the production manager can be told.
- Discovery 7.3.2: open point for 07.4 with a proposed rule, not built: which shift an entry belongs to, and what applies when none was opened.
- DEC-018: the offline part was asked 2026-12-23 06:36 UTC; APPROVED (a) at 06:40 UTC (section 20).

| Check | Result | Log |
|---|---|---|
| planned contract | 34 passed | `90_dec118_contract.log` |

## 20. Part B: review leftovers, DEC-146 and the services
Commit: fe044ff. No HTTP. Nothing of the factory is seeded or assumed.

**Leftovers.** REV-0982, 0983, 0993: texts corrected (step 2 and 3 reports, discovery, decision documents, docstring of
`WorkOrderSeparatePair`). DEC-018 offline part (a) is in the policy; the replay code stays switched off. REV-0992: step 2, section 17.
DEC-113 to DEC-117 are open in the approved-rule registry (`engine/rules.py`).

**DEC-146 (a), closes REV-0981 and REV-0991.** `short_qty` counts what a wrong, reversed receipt lost as scrap; closing then needs a reason.
Only `RECEIPT_REVERSED`, back to a STANDARD batch over reversed receipts. `STORE_BLOCKED` is unchanged (open question below).

**Services** (`production/`, about 5 000 lines; the engine stays the only place for quantity rules).

| Module | Commands |
|---|---|
| `interfaces`, `reads` | the nine functions of discovery section 15, inside the caller's transaction |
| `ports` | Quality, finished goods, material; nothing connected: refused, or start blocked |
| `orders` | create, route check, release (`check_release_confirmed` before any lock), hold, resume, close |
| `batches` | create, line, route decision, split, merge |
| `floor` | start, pause, resume, close; output, scrap, station rework, rework plan / start / completion, QC submission, reversal (DEC-117, strict shift rule) |
| `approvals` | line split and replacement: request, decision, withdraw / cancel |
| `transfers` | handover between lines: propose, receive, withdraw |
| `shifts` | open, target, handover, accept / dispute (DEC-118) |
| `lists` | reasons: propose, retire; stations: create, change |
| `waiting` | 18 commands of DEC-018 and DEC-119 to 124 answer `RULE_NOT_APPROVED` after the permission check; `cancel_work_order` (DEC-123) in `orders` |

Handover: complete sets only; the receiving line takes in at most what it accepted from each sending line, also after a split or merge. This is a
service rule, the database does not repeat it.

**Not built.** Everything of DEC-119 to 124 and about material; labels, devices, offline; bundles (not in the task); HTTP; list and detail reads.

**Existing files touched outside `production/`:** `engine/rules.py`, `engine/events.py`, goldens of events and refusals, `EVENT_CATALOGUE.md`,
and the pins in `test_engine_rules_state.py` and `test_api_phase06_contract.py` (registry now holds DEC-113 to 117).

| Check | Result | Log |
|---|---|---|
| orders, batches, floor | 47 passed | `100_services_orders_floor.log` |
| approvals, transfers, shifts, lists, store | 45 passed | `100_services_approvals_shifts.log` |
| walk release to receipt; 6 random runs, services against the bare engine | 7 passed | `100_services_walk.log` |
| cross-phase services with two-session races | 45 passed | `100_services_interfaces_races.log` |
| engine and planned contract | 465 passed, 4 failed: `settle()` of the property test closed short orders without the reason DEC-146 asks for | `101_engine_contract.log` |
| property tests after correcting `settle()`, which now counts the loss itself | 19 passed | `102_engine_properties_rerun.log` |
| approvals and transfers after a last change (no handover on a closed order) | 11 passed | `102_approvals_rerun.log` |
| registries; matrix, roles, route parity | 135; 4 540 passed | `101_registries.log`, `101_matrix_roles.log` |
| backend without a database | 1 199 passed, 6 skipped, 1 failed: pin of the registry | `103_backend_no_db.log` |
| that file after the pin was extended | 12 passed | `104_backend_no_db_rerun_failed.log` |
| ruff, format, mypy (559 files), check, makemigrations, secret scan | pass | `103_static.log`, `104_backend_no_db_rerun_failed.log` |

Races are tested for the cross-phase services only, not for each floor command; every writer takes the audit lock and the order first.

**For the employer**
1. `STORE_BLOCKED` scrap was received but never delivered. Does the reasoning of DEC-146 hold there too?
2. An order closed while such goods were still in rework stays CLOSED without a reason if they are scrapped later. May the lost pieces be
   made again? Refused today.
3. Reversal: with no shift opened only the production manager corrects, and while the shift is open he may not. Opening a shift late opens
   the window again. Is that wanted?
4. Only the supervisor starts work for others or with a second person.
5. DEC-119 to DEC-124, the rest of DEC-018, the SWU number.

**Technical**
1. The guard of `0020` refuses ALLOCATED to IN_PRODUCTION of a serial, so the first start does not set it.
2. Shoe lasts and other tools without a register, and operations with two machine classes, cannot start: their state cannot be read.
3. The skill rule is applied to each person; `min_persons` is not enforced; an operator's `own` grant is not bound to his line.
4. PHASE_08 must pass `scrap_confirmed=True` for scrap. The phase that calls checks its own right; Production checks `production.batch.read`.
5. The contract lacks `route_decisions` (create batch), `line_split_request_id` (split) and `from_good` (scrap); `bundle_id` at a start is not
   stored. `HANDOVER_PENDING` and `WIP_NOT_DISPOSED` have no described use.
6. Closing an order needs the material-return read, so no real order can close before 07.6.

## 21. Rework 5 (REV-1001 to REV-1010)
Commit: 26f3c38; the first part of it is in the WIP commit 0868475. Migrations 0700 and 0701 edited in place.

| Issue | Answer |
|---|---|
| REV-1001 | A shift is opened only on its own calendar day (Asia/Tehran; `SHIFT_NOT_TODAY`, `ck_production_shift_instance_today`). The handover is decided by the supervisor of the first shift opened on the line for a **later day**, never on the day of the shift; service and `phase07_handover_guard`. No handover before the shift has begun (service). Nobody replaces an absent supervisor: packet, part 4, question 6 |
| Way out | New `withdrawShift`: only who opened the shift, on that day, with a reason, while no target, presence or handover hangs on it and no handover of the line was decided since. The row stays as WITHDRAWN and counts as never opened. It follows DEC-117 (a) (own wrong entry, same shift) and changes no supervisor. Guard `phase07_shift_withdraw_guard`, event `production.shift.withdrawn` |
| REV-1002 | Opening a past shift is refused, by the same two rules. A shift nobody hands over still stays open for corrections: question 8 |
| REV-1003 | (a) What the other line accepted is neither reversed nor scrapped by the sender, nor is its release taken back (`UNITS_HANDED_OVER`: scrap, rework completion, reversal of an entry or a disposition). (b) The free sets are read again at acceptance (`COMPLETE_SETS_EXCEEDED`). (c) While a handover is open the lines of the batch do not change and it is not merged. An approved replacement of sets the receiving line spoiled can still follow |
| REV-1004 | Handover and submission read the holds of the material lots too, ON_HOLD and UNKNOWN. A hold of the order alone stops neither: said in discovery 8.1 |
| REV-1005 | The five cross-phase writes need `production.batch.read` **and** the right named by the port (below). The decider of a disposition, of its reversal and of returned goods must not have submitted the units (`DECIDER_IS_SUBMITTER`, 403). Receipts carry no such rule: there nobody judges own work |
| REV-1006 | Solved by the build of DEC-119 (step 4): stops and `approveReasonCode` work. Section 20 of this report was wrong to list DEC-119 as open in "Not built" and "For the employer" 5; only the list of reasons (F-3) is open. `DECISIONS_ADDENDUM.csv` is not touched, it belongs to the PHASE_06 thread |
| REV-1007 | `accept` and `approve` take true or false only, otherwise `INVALID` |
| REV-1008 | Resuming checks again that every person and the station are ACTIVE |
| REV-1009 | Closing is refused while an activity of the order is not closed (`BATCH_HAS_OPEN_WORK`). Batches of returned goods are exempt, as for the quantities (DEC-146) |
| REV-1010 | Packet, part 4, question 7. No code |

**Rights to agree with PHASE_08 and PHASE_09** (`production/ports.py`; the names are those of their planned contracts):

| Port field | Value | Used by |
|---|---|---|
| `QualityPort.rights.decide` | `quality.qc_disposition.decide` | `apply_quality_disposition`, `open_returned_goods_rework` |
| `QualityPort.rights.reverse` | `quality.qc_disposition.reverse` | `reverse_quality_disposition` |
| `FinishedGoodsPort.receipt_rights.receive` | `fg.receipt.post` | `apply_fg_receipt` |
| `FinishedGoodsPort.receipt_rights.reverse` | `fg.receipt.return` | `reverse_fg_receipt` |

A port that names no right is `INTERFACE_NOT_CONNECTED`. To confirm with PHASE_09: `closeReturn` (planned for `dispatch.return.receive`)
books goods in again through `apply_fg_receipt`, so those people need `fg.receipt.post` too. `production_qc_submission` and
`production_fg_receipt` did not change.

**Consequence of REV-1003.** A count that both sides confirmed wrongly has no correction command now: packet, question 9.

**Races.** `test_phase07_floor_races.py`: 14 two-session cases of the floor commands (last unit twice, good against spoiled, same key,
undo against submission and handover, closed work, line change against start, split against output, rework and replacement once,
last set taken in once, receipt against scrap, one opening of a shift).

| Check | Result | Log |
|---|---|---|
| floor commands, their races, orders | 64 passed | `110_rw5_floor.log` |
| cross-phase services, their races, store | 73 passed | `110_rw5_interfaces.log` |
| shifts, approvals and transfers, walk | 35 passed | `110_rw5_shifts.log` |
| shifts and floor over HTTP | 20 passed | `110_rw5_http.log` |
| engine and planned contract | 469 passed | `110_rw5_engine.log` |
| migrations, matrix, event catalogue | 25 passed | `110_rw5_migrations.log` |
| guards, schema | 68 passed, 1 failed: the partial unique constraint no longer covers the foreign key to the line; index `ix_psi_line` added | `110_rw5_guards.log` |
| the group of the database races and equivalence | not run, a wrong file name in the call | `110_rw5_dbraces.log` |
| static checks | 2 ruff and 2 mypy errors, in the unfinished `performance.py` of step 4 only | `110_rw5_static.log` |

All of it again on the final tree, together with step 4 (`reports/phase-07/step-4/logs/`): guards and schema 69 passed (`phase07_guards.log`), races
and cross-phase 74 passed (`phase07_races.log`), equivalence and walk 92 passed (`phase07_equivalence.log`), static checks pass
(`ruff.txt`, `mypy.txt`). Not run: UI, full CI (DEC-083).

## 22. After round 6 (REV-1016 to REV-1020)
Commit: not committed yet. Tests and logs: `reports/phase-07/step-4/REPORT.md`, section 11.

| Issue | What was done | Test |
|---|---|---|
| REV-1016 P2 | Release, new batch and start read the serial under its lock and refuse a cancelled one (`SERIAL_CANCELLED`, also in `start_blockers`); the database refuses release and start too, a new batch only the service. **Correction to the review:** the normal way is closed today. Commercial and the guard of 0023 refuse a cancellation once the order is released to planning (`CANCEL_AFTER_RELEASE`), and a work order needs exactly that release. The rule stands for the day a decision opens it; the tests therefore write the cancelled line without the guards of PHASE_02 | `test_nothing_new_begins_for_a_cancelled_customer_order`, `test_the_cancelled_customer_order_and_the_first_start` (two sessions, both orders) |
| REV-1017 P3 | After an accepted count neither end of a step between the two lines moves to another line (`UNITS_HANDED_OVER`). Stricter than needed after a split: the count belongs to all parts, so the part whose units were not handed over stays too | `test_steps_between_two_lines_stay_after_a_count` |
| REV-1018 P3 | Every minute counts once per row: worked, rework and excluded | `test_two_works_at_once_count_each_minute_once` |
| REV-1019 P3 | Packet, part 4: items 4 and 5 are questions with options; the introduction says that no answer is recorded. DEC-123 carries the question about a released order that was not started | none |
| REV-1020 P3 | Solved with REV-1027 | step 4 |

What one line accepted from another is now in `production/handed.py` (moved from `transfers.py`, no change of its rules).

**Rights confirmed by PHASE_08 and PHASE_09** (discovery, section 15): both Quality rights for `quality_manager` only; `fg.receipt.post` for `warehouse_officer`, also for `closeReturn`;
`fg.receipt.return` for `warehouse_manager`. Matrix 0703 grants `production.batch.read` to both warehouse roles (tested). `quality_manager` does not exist here:
the migration of PHASE_08 that creates it must grant it `production.batch.read`, otherwise its dispositions are refused. The test doubles still use existing roles.
