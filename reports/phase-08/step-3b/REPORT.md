# PHASE_08 step 08.3b — Engine of the product part, slice 1 (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.3, second part: inspection, QC decision, release record, hold, returns, blocked goods, permit use
COMMIT SHA: 53ee25b6 (slice 1); da06f6d8 (rework 1320); 938aacda (rework 1330); PENDING (second engine review)
BRANCH/PR: claude/project-thread-30sdj2
STATUS: services inside the process, connected to Production; no HTTP route, no grant, no migration
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

## 1. Decisions applied
| Decision | State | Effect here |
|---|---|---|
| N8-5 (a) = DEC-150 | **APPROVED**, employer card 2026-12-24 04:36 UTC | its gate is open |
| N8-2 (a) = DEC-149 | **APPROVED**, employer message 2026-12-24 08:23 UTC ("what went ahead provisionally is approved") | gate open; one severity per defect; a critical defect holds the work. No defect code is shipped |
| DEC-019 Q1, Q2 (products), Q3, Q6; DEC-143, DEC-145 | decided earlier | applied |
| N8-4 (a): every material needs a recorded inspection before its release | **decided**, employer card 2026-12-24 08:13 UTC, no DEC number yet | not built, the next slice (it changes the release of PHASE_06) |
| N8-7, DEC-019 Q4, Q5, Q7 | open | no command applies them. A calibration state is recorded and refuses nothing; the inspector names the standard, the system chooses none |

## 2. What was built (`backend/platform_core/quality/`)
| File | Content |
|---|---|
| `services/inspections.py` | start (submission or return), value, defect, files, submit, cancel, propose grades |
| `services/dispositions.py` | QC decision and its reversal, booked by Production under the same id in the same transaction (P08-INV-31) |
| `services/records.py` | withdraw, correct, split of a partly received record under a hold |
| `services/holds.py` | apply and lift; `quality_hold_state` answers for a work batch |
| `services/returns.py`, `blocked.py`, `permit_use.py` | what PHASE_09 will call inside its transaction, and the decisions of the quality manager |
| `services/product_reads.py`, `reads.py`, `files.py` | the reads |
| `production_port.py`, `apps.py` | Quality is the port of Production from start-up on |
| `gates.py`, `refusals.py`, `machines.py`, `pure.py`, `commands.py`, `engine/events.py` | gates, 27 reasons, state machines, lock order, 27 events |

A refusal in any part leaves nothing: no row, audit, event or stored answer. Lock order P08-INV-27. Events carry ids and states only.
**Outside tests every command and read answers `ACCESS_DENIED`**: the 13 permissions of 0803 `LATER` are neither seeded nor granted. Proposal text: `PHASE_08_INTEGRATION_NOTES.md` §30.

## 3. Rules that are not employer decisions
The five INTERIM rules of the notes §25 stay INTERIM. New, also INTERIM (notes §26):
- (Gone with rework 1320: one held piece or one product hold no longer holds the whole work batch, section 11.)
- A record of which a part was replaced and under which nothing is received any more is not withdrawn or corrected alone (0805 allows it only behind a receipt).

DEC-149: an inspection with a critical finding releases nothing and is not cancelled; the batch is free again only by the decision of another person (section 12).
The recommended option also named a case (NCR); it is **not** enforced.

## 4. Not connected or not possible yet
| What | Answer today |
|---|---|
| Rework or scrap of goods that a customer sent back | `INTERFACE_NOT_CONNECTED` (Production asks PHASE_09), nothing written |
| Rework or scrap after a wrong grade | works since rework 1330 (source STORE_BLOCKED) |
| Release of the goods in these cases, and wrong receipts with all outcomes | work |
| The caller of `blocked.goods_issued` | needs `quality.qc_disposition.decide` and `production.batch.read` in Production until PHASE_07 checks the recorded decision instead (agreed 2026-12-24) |
| Hold state of a material lot for an operator | UNKNOWN without `qa.material_hold.read`, which blocks; matters once the material port is connected |

## 5. Found while testing
- A correction after the reversal of its decision came out with the name of a database rule instead of a reason. It is now `DISPOSITION_ALREADY_REVERSED`; the conservation run fails on any such name.
- A withdrawal or correction of a split record without a receipt had no clear reason. Now `RELEASE_RECORD_IN_USE`.

## 6. Edited files of other phases
| File | Reason |
|---|---|
| `tests/test_phase07_floor_services.py` | `test_nothing_connected_means_no_start` now disconnects the ports itself, because Quality is connected at start-up. The assertions are the same |
| `engine/events.py`, `tests/golden/event_catalogue.golden.json` | 27 new events of Quality |
| `apps.py` | connects the port |

`docs/api/planned/phase-08.yaml` was adapted (gates, reasons). `openapi-draft.yaml`, `CONTRACT_VERSION`, `handoff/`, `control/` and the shared registers were not touched; their texts are in the notes §27 - §29.

## 7. Results (`logs/`; the tests ran on databases created for them)
| Check | Result | Log |
|---|---|---|
| ruff, format (repo root); mypy (649 files); makemigrations --check | clean | 01, 02, 03 |
| All PHASE_08 tests without races | 369 passed | 04 |
| All PHASE_08 race tests, 14 of them new against the services of PHASE_07 | 53 passed | 05 |
| Conservation through the engine, 80 seeds (6 in the suite) | passed, 423 decisions, 72 reversals, 178 returns, 2349 refused commands | 06 |
| All PHASE_07 tests except its migration tests | 909 passed, **1 failed** (section 6, first row) | 07a |
| That file after its edit | 30 passed | 07b |
| Contracts, events, table list | 6037 passed | 08 |
| Mutations of 46 engine rules | 33 detected, 13 not | 09 |
| The held-pieces mutant after a stronger conservation run | detected | 09b |
| Secret scan | no finding | 10 |

The 12 mutants that stay undetected: in one (a second inspection that also finds a critical defect) the other inspection holds the batch by itself, so nothing changes. For the other 11 the named test still gets the reason it expects,
because a second check gives it: the rules of 0805, which have their own mutations in step-2b. Analysed and tested in rework 1320 (section 11).

## 8. Not run, not proven
- Not run: the full suite (DEC-083), the tests of PHASE_01 - 06 except the contract and event tests, the migration tests of PHASE_07, `roles_check.sh` and the migration round trip (no migration, grant or script changed).
- PHASE_09 is played by the tests: its return, its receipts, its shipments and the pieces in its store. No test runs against its code.
- The conservation run plays shipments without a permit itself, as in step-2b.
- No golden data of the factory: every standard, grade criterion and defect is synthetic.

## 9. Questions
1. Answered by DEC-150: a held piece stops only itself. PHASE_07 still has to change one rule (section 11).
2. Employer: is a case (NCR) compulsory for a critical defect? The text of the approved option says so; it is not enforced.
3. Answered by PHASE_07: STORE_BLOCKED with our decision.
4. Agreed: the officer who hands over, with `quality.blocked_goods.hand_over` (proposed, not granted). PHASE_07 builds its side.
5. Done: N8-5 is DEC-150. In this tree the register does not list DEC-149 and DEC-150 yet.

## 10. Rollback
Revert the commit. Slice 1 has no migration; reworks 1320 and 1330 changed 0805 in place, so databases that applied an earlier state are recreated. Rows written by these services stay and are read by the database rules of 0805.

## 11. Rework 1320 (2026-12-24, on 46fdb2e5)
| Point | Result | Test |
|---|---|---|
| REV-1320 | 0805 (changed in place, no new migration) refuses a decision of ours whose booking Production has already reversed. The case "Production reverses alone" cannot be refused by our tables; it is written down in the notes §24 and §25, the sentence in the step-2b report is corrected | `test_rev1320_*` (2) |
| REV-1321 | Notes §25: no table checks the rework or scrap quantity of returned and blocked goods. The engine passes exactly the decided part | `test_rev1321_production_gets_exactly_the_decided_parts`; the conservation run compares all opened batches |
| REV-1322 | Source and submission of a booking; the test helper with several gates and batches; middle gate and rework of returned goods in the conservation run | `test_rev1322_*`, conservation |
| REV-1323 | Quality manager and another role on the material QA page. `API_RUNTIME.md` line 673 is on the integration list (notes §19) | 2 new in `phase06.wiring.test.tsx` |
| Hold scope (DEC-150) | Held pieces stop only themselves, a product hold stops its own record, a critical defect stops the batch (DEC-149, PROVISIONAL) | `test_held_pieces_stop_only_themselves`, `test_a_critical_defect_stops_the_good_pieces_as_well` |

**Not reached yet: starting the next operation with the good pieces.** The port can express the rule and answers CLEAR, but Production has a rule of its own: `production/start.py` refuses every start and resume in a batch with one held piece
(`or f.units_held > 0`). Transfer, packing and receipt of the good pieces work. PHASE_07 has to drop that condition (notes §32); not worked around. `test_production_itself_still_refuses_a_start_beside_held_pieces` pins today's behaviour.
A limit that stays: Production does not know which packed pieces belong to a record on hold; they can be packed or handed over inside, but not received.

**The 11 engine rules behind which 0805 stands.** In all 11 the database refuses with the same reason but without the field, so the user would not see what to correct. The engine names it, and the tests now check that:
| Rule | What only the engine tells |
|---|---|
| defect code not approved | `defect_id` |
| more pieces than undecided; a middle gate proposes a grade | `lines` |
| permit for the same grade; two lines above what a permit has left | `lines[n].deviation_permit_id` |
| grade that the standard does not name | `lines[0].grade_id` |
| correction to a higher grade; correction quantity | `replacements[n].grade_id`; `replacements` |
| parts of a return do not add up; record of another return | `parts`; `parts[0].original_release_record_id` |
| who inspected decides (INV-11) | the explanation that inspector and decider are the same person |

The 12th (a second inspection that also finds a critical defect does not clear the batch) stays undetected: that inspection holds the batch by itself, so the result is the same.

### Results (`logs/rework1320/`)
| Check | Result | Log |
|---|---|---|
| ruff, format (repo root); mypy (649 files); makemigrations --check | clean | 01, 02, 03 |
| All PHASE_08 tests without races | 376 passed, **1 failed**: the conservation run with its 6 seeds never split a record, which it demands. No sum was wrong | 04a |
| Conservation with 6 seeds after the edit: "split" weighs more, eight rare steps are demanded only from 40 seeds on | passed; the other 376 were not run again | 04b |
| All PHASE_08 race tests | 53 passed | 05 |
| Conservation, 80 seeds, after the first part of that edit (withdraw and correct joined the rare steps later; no effect from 40 seeds on) | passed, 452 decisions, 180 reworks, 7 of returned goods, 27 splits, 2449 refused commands | 06 |
| All PHASE_07 tests except its migration tests | 910 passed | 07 |
| Contracts, events, table list | 6037 passed | 08 |
| Migrations back to 0057 and forward again | no difference | 09 |
| Mutations: 48 engine rules, 3 rules of 0805 | 47 of 48 (the equivalent one above), 3 of 3 | 10, 11 |
| Frontend type check, lint, unit tests | clean, 213 passed | 12 |
| Secret scan | no finding | 13 |

### Not run
The full suite (DEC-083), the tests of PHASE_01 - 06 except contracts and events, the migration tests of PHASE_07, `roles_check.sh` (no grant changed), end-to-end tests of the UI. The frontend checks ran with node 22; the project asks for 24.

## 12. Rework 1330 (2026-12-24, on da06f6d8)
| Point | Result | Test (`test_phase08_product_engine_review.py`) |
|---|---|---|
| REV-1330 | The hold of a critical defect ends only by a standing decision of another person, and not while a piece of that submission is held. Submitting an inspection or replacing the entry ends nothing; whoever found it decides on no other inspection of the same pieces. The old test is turned round | `test_rev1330_*` (4) |
| REV-1331 | `decideReturnDisposition` checks the version of the inspection as well, `decideBlockedGoods` that of the hold. The version of a case follows its actions, checks and linked reports, so plan approval, verification and closing check them. All commands looked at: notes §26 | `test_rev1331_*` (3) |
| REV-1332 | At most the pieces that Quality can see in the store, in the engine and in 0805. Written decision: the rest of such a decision cannot be ended; PHASE_09 has to refuse to take back a receipt that an open decision needs (notes §31) | `test_rev1332_*`, raw rows in `test_inv25_*`, `test_rev1290_*` |
| REV-1333 | An inspection with a critical finding is not cancelled, for a return either, also after the entry was replaced | `test_rev1333_*` |
| REV-1334 | PHASE_07 has been asked; `start.py` not touched. Packing pieces of a held record is not wanted, Production cannot tell them apart; their receipt stays refused (notes §32) | - |
| REV-1335 | Defect code of blocked goods (now also in 0805), reversal without a file, correction by the inspector | `test_rev1335_*` (3) |
| REV-1336 | A case that is closed or of another serial is refused on a decision line, a hold and blocked goods | `test_rev1336_*` |
| REV-1337 | Whoever handed the pieces in decides nothing about them later | `test_rev1337_*` |
| REV-1338 | UNKNOWN instead of 403 for a lot | `test_rev1338_*` |
| REV-1339 | Notes, discovery (revision 16), decision inputs, planned contract | contract tests |

**Decisions:** the gate of N8-2 (DEC-149) moved from provisional to approved. The INTERIM rules (notes §25, §26) stay INTERIM. N8-4 is recorded as decided and not built.
**Port:** `production.ports.goods_decision(disposition_id)` and `quality_rights().hand_over`. It returns one row per outcome and source batch, not a single row, because a return can have several.
**Opened:** rework and scrap after a wrong grade; it works against the code of PHASE_07 on this branch. `CUSTOMER_RETURN` stays closed (`INTERFACE_NOT_CONNECTED`), it needs PHASE_09.
0805 changed in place once more; no new migration.

**The long conservation run** (`PHASE08_CONSERVATION_SEEDS=80`, about 7 minutes) is needed because the 6 seeds of the suite do not demand the rare steps. Make it with at least 40 seeds before every Gate and after every change of the product engine or of 0804 - 0806.

### Results (`logs/rework1330/`)
| Check | Result | Log |
|---|---|---|
| ruff, format (repo root); mypy (650 files); makemigrations --check | clean | 01, 02, 03 |
| All PHASE_08 tests without races | 393 passed | 04 |
| All PHASE_08 race tests | 53 passed | 05 |
| Conservation, 80 seeds | passed, 457 decisions, 186 reworks, 28 decisions on blocked goods, 23 wrong grades, 32 splits, 2412 refused commands | 06 |
| All PHASE_07 tests except its migration tests | 910 passed | 07 |
| Contracts, events, table list | 6037 passed | 08 |
| Migrations back to 0057 and forward again | no difference | 09 |
| Mutations of the new rules: 18 in the engine, 2 in 0805 | all detected. In the first run one was not applied (its text occurred twice); it was corrected and run alone | 10, 10b, 11 |
| Secret scan | no finding | 13 |

The mutation scripts are beside the logs. The 48 mutations of rework 1320 were not repeated.
### Not run, not certain
- Not run: the full suite (DEC-083), the tests of PHASE_01 - 06 except contracts and events, the migration tests of PHASE_07, `roles_check.sh` (no grant changed), the frontend (unchanged).
- The parts of PHASE_09 are still played by the tests. That it checks its own stock and refuses such a receipt reversal are duties on paper only.
- PHASE_07 has not built its side of `goods_decision` yet, so no test runs against it.
- A critical finding takes no lock on the batch: a start at the same moment counts as earlier.
- A return with a critical finding can only go to rework or scrap as a whole.

## 13. Second engine review (`REVIEW_R2.md`, 2026-12-24, on 938aacda; commit 907585ae, in one tree with step 08.3c)
| Point | Result | Test |
|---|---|---|
| REV-1340 | After a reversal in the submission only an inspection that was **submitted later** ends the critical hold, so the bad piece brings the hold back. The reversal also raises the version of an open inspection (DRAFT or SUBMITTED); the reverser does not become its editor. Stricter than asked in one case: when the manager decides on the inspection from before the reversal with its new version, the hold still stays, because that inspection never covered the piece | `test_rev1340_*` (A with SCRAP and REWORK, A2 with DRAFT and SUBMITTED), one race |
| REV-1341 | New command `endBlockedGoodsDisposition` (`blocked.end_blocked`), new state ENDED with person, time and reason: ends the part that is not posted out. Another person than decider, inspector and who handed the pieces in. Nothing is booked, the hold stays its own step, and whoever ended the part does not lift it. `blocked` in the balance then counts only what was posted out | `test_rev1341_*` (probe B, raw rows, race), step "end" in the conservation run |
| REV-1342 | Text for PHASE_07 in the notes §32: compare per outcome and source batch, RELEASED rows open nothing. **Not built here** | PHASE_07 |
| REV-1343 | Whoever found the critical defect takes no decision on these pieces back either | `test_rev1343_*` |
| REV-1344 | `product_reads.replaced_criticals`, for lots too; `Inspection.replaced_critical_defect_ids` in the planned contract; the page must warn (notes §33) | `test_rev1344_*`, one lot test |
| REV-1345 | Rule and Gate list text for the long run in the notes §25; "returned goods handed in" and "end" are demanded from 40 seeds on; an earlier clean decision ends no later hold | `test_rev1345_*`, conservation |

**INTERIM, not employer decisions:** ending the rest of a decision on blocked goods (REV-1341), who may do it, and who may not lift the hold after it. A customer return with one critical piece goes to rework or scrap as a whole: the strict rule stays, the question is in the notes §26.
**0804 and 0805 changed in place** (three columns, one state, the balance, two guards). Databases that applied an earlier state must be created again. No new migration for this part; the last one is 0807 (step 08.3c).

### Results (`logs/rework_r2/`)
| Check | Result | Log |
|---|---|---|
| Conservation, 80 seeds | passed: 459 decisions, 85 reversals, 38 decisions on blocked goods, 13 ended, 25 times returned goods handed in, 2318 refused commands | 06 |
| Mutations of the new rules: 13 in the services, 5 in 0805 | all detected | 10 |

The other checks ran once for both parts, on this tree: `../step-3c/logs/` (PHASE_08 431 passed, races 59, PHASE_06 383, PHASE_07 910, contracts, round trip, roles, static checks; one test of the table list failed first and passes after its edit).

### Not run, not certain
- Not run: the full suite (DEC-083), the tests of PHASE_01 - 05 except contracts, events and the table list, the migration tests of PHASE_07, the frontend. The mutations of the earlier reworks were not repeated.
- Quality cannot see whether ended pieces are really gone. If they still lie in the store, a third step by another person (lifting the hold) makes them usable again. PHASE_09 must confirm the stock before the command is served (notes §31).
- Asking the stock already when the decision is made needs a port of PHASE_09. Not built.
