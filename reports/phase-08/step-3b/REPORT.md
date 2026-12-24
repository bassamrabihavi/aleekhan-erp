# PHASE_08 step 08.3b — Engine of the product part, slice 1 (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.3, second part: inspection, QC decision, release record, hold, returns, blocked goods, permit use
COMMIT SHA: PENDING (on d1b113c0)
BRANCH/PR: claude/project-thread-30sdj2
STATUS: services inside the process, connected to Production; no HTTP route, no grant, no migration
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

## 1. Decisions applied
| Decision | State | Effect here |
|---|---|---|
| N8-5 (a) | **decided**, employer card 2026-12-24 04:36 UTC, no DEC number yet | its gate is open |
| N8-2 (a) = DEC-149 | **PROVISIONAL**, default of DEC-068, no employer answer | gate open; one severity per defect; a critical defect holds the work. No defect code is shipped |
| DEC-019 Q1, Q2 (products), Q3, Q6; DEC-143, DEC-145 | decided earlier | applied |
| N8-4, N8-7, DEC-019 Q4, Q5 | open | no command applies them. A calibration state is recorded and refuses nothing; the inspector names the standard, the system chooses none |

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
- One held piece, one active product hold or one critical finding answers ON_HOLD for the **whole work batch**; Production then starts nothing of it. This may be too strict in the shop.
- A record of which a part was replaced and under which nothing is received any more is not withdrawn or corrected alone (0805 allows it only behind a receipt).

PROVISIONAL (DEC-149): a product inspection with a critical finding releases nothing and is not cancelled; the batch is free again when its pieces are decided or a later inspection without such a finding is submitted.
The recommended option also named a case (NCR); it is **not** enforced.

## 4. Not connected or not possible yet
| What | Answer today |
|---|---|
| Rework or scrap of goods that a customer sent back | `INTERFACE_NOT_CONNECTED` (Production asks PHASE_09), nothing written |
| Rework or scrap after a wrong grade | `UPSTREAM_PHASE_NOT_AVAILABLE`: PHASE_07 has not said which source it wants |
| Release of the goods in these cases, and wrong receipts with all outcomes | work |
| The caller of `blocked.goods_issued` | needs `quality.qc_disposition.decide` and `production.batch.read` in Production; which person PHASE_09 passes is open |
| Hold state of a material lot for an operator | needs `qa.material_hold.read`, which he lacks; matters once the material port is connected |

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
because a second check gives it: the rules of 0805, which have their own mutations in step-2b. They were not analysed one by one, so a weakened engine rule of these 11 shows up in no test.

## 8. Not run, not proven
- Not run: the full suite (DEC-083), the tests of PHASE_01 - 06 except the contract and event tests, the migration tests of PHASE_07, `roles_check.sh` and the migration round trip (no migration, grant or script changed).
- PHASE_09 is played by the tests: its return, its receipts, its shipments and the pieces in its store. No test runs against its code.
- The conservation run plays shipments without a permit itself, as in step-2b.
- No golden data of the factory: every standard, grade criterion and defect is synthetic.

## 9. Questions
1. Employer: does one held piece stop the whole work batch, or only that piece?
2. Employer: is a case (NCR) compulsory for a critical defect? DEC-149 itself still waits for his answer.
3. PHASE_07: which source for rework and scrap after a wrong grade?
4. PHASE_07 / PHASE_09: whose right counts when blocked goods are posted out?
5. Register: a DEC number for N8-5.

## 10. Rollback
Revert the commit. No migration. Rows written by these services stay and are read by the database rules of 0805.
