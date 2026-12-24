# PHASE_08 step 08.2b — Database, product part (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.2, second part: the tables that other phases wait for
COMMIT SHA: ea4ed56; the rework (section 10) PENDING on 7660262 + merge of 1382cc0
BRANCH/PR: claude/project-thread-30sdj2
STATUS: tables and database rules only; no engine, no operation, no connected port
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```
The findings REV-1280 - REV-1286 of the integration review were done in the same run: `reports/phase-08/step-2/REPORT.md` §15.

## 1. What was built
| Migration | Content |
|---|---|
| `0804_phase08_product_quality` | 17 tables with CHECK, UNIQUE, foreign keys and indexes |
| `0805_phase08_product_quality_guards` | 36 functions and their triggers (30 before the rework) |
| `0806_phase08_product_quality_rollback_guard` | refuses the reverse while a product quality table holds a row (`PHASE08_PRODUCT_ROLLBACK_REFUSED`) |

Tables: product inspection with measurements, defect rows and grades; QC disposition with lines and reversal; `quality_release_record` (UUID key `id`); product hold; permit use ledger;
return notice with its records, return re-inspection, return disposition with parts; blocked-goods disposition; files.
Nothing is seeded. List, ERD text and notes for PHASE_07 / PHASE_09: `docs/discovery/PHASE_08_INTEGRATION_NOTES.md` §20 - §25.

## 2. Rules the database enforces
- **Sums**: released + rework + scrap + held never exceed what a submission holds; a decision on held pieces takes at most the held pieces; the parts of a return equal the counted quantity.
- **DEC-145**: without an approved sampling table that the standard names, the inspected quantity equals all open pieces; only inspected pieces are decided.
- **One grade per record**; a grade only from the approved standard of the customer that the inspection pinned, and only at the final gate or for a return.
- **Permit**: a lower grade needs a matching permit in force; Σ of the not withdrawn releases minus given-back pieces ≤ permit quantity (REV-1209).
- **People**: who worked on an inspection (or edited its draft) does not decide it, reverse it, withdraw or correct its records, or decide on its blocked goods.
- **Release record**: content never changes; withdrawn only with net received zero, no open return and nothing that names it (section 10); ON_HOLD exactly while an active hold exists.
- **Written whole**: lines, records and parts are accepted only in the transaction of their decision; a correction covers the whole withdrawn quantity.
- **Lock order**: work order, work batch, release record, permit, stock balance.

## 3. Design decisions to confirm
1. Incoming (lot) inspection is not built: N8-4 is open and it was not in the brief.
2. The records of a return are those of its notice (one list). Every return needs a notice.
3. A sampling table counts only when the customer's standard names it.
4. A permit is compared with the grade that the order requires at the release, not with the copy in the inspection.
5. `closed_for_receipt_quantity` needs a held record with at least one received piece and gives **no** room back to a permit. The cautious reading; nobody decided it.
6. A correction replaces the whole withdrawn or closed quantity and needs a file.
7. An invalid or unchecked calibration is recorded truthfully and refuses nothing (N8-7).

## 4. Known limits
- PHASE_09 has no tables on this branch (it has 0900 - 0902 on its own): return, receipt and shipment line ids are plain UUIDs, and a record that comes from a customer return has no receipt that the database can see.
- Shipping without a permit is not visible to our tables, nor is a receipt that is taken back after its goods left the store; the stock ledger of PHASE_09 has to stop it, and has to take a receipt back only while its goods are in the store.
- Whether the releaser may withdraw his own release is not specified; it is not refused.
- A raw UPDATE of a release record locks the record before its batch. Two of them may deadlock; the sum is never wrong. The engine must lock the batch first.

## 5. Edited files of other phases
| File | Reason |
|---|---|
| `tests/test_schema.py` | list of tables: the 17 new ones |
| `tests/test_phase01_schema.py` | REV-1280: the block that expected document rights for four quality and commercial roles is removed; the original comparison stands again |
| `tests/test_phase07_migrations.py` | the 17 new tables in the list of what a rollback removes |
| `engine/events.py`, `tests/golden/event_catalogue.golden.json` | migration head 0806 |
| `ops/db/grants.sql`, `ops/db/roles_check.sh`, `ruff.toml` | rights and probes of the new tables; DJ001 exception for the new model file |

## 6. Results (`reports/phase-08/step-2b/logs/`)
| Check | Result | Log |
|---|---|---|
| ruff, format, mypy, makemigrations --check, secret scan (final tree) | clean | 01, 02, 03, 11 |
| All PHASE_08 tests, planned contract, event catalogue | 334 passed | 04 |
| Product schema and race tests after the last test changes | 66 passed | 04b |
| PHASE_01-03 schema and access | 273 passed (1) | 05a |
| PHASE_04-05 schema, migrations, privacy | 160 passed | 05b |
| PHASE_06 matrix, schema, migrations, engine, races, reads, API | 234 passed, **3 failed** (1) (2) | 06a |
| PHASE_07 | 787 passed, 1 failed (1) (3) | 06b |
| Migration tests of PHASE_03, 06, 07, after the fixes | 16 passed | 06c |
| Contracts, route parity, BOLA | 6073 passed (1) | 07 |
| Round trip to 0703 and to 0057_phase06: schema and matrix rows | 0 differences | 08 |
| `db_roundtrip.sh` (all migrations to zero and up again) | exit 0 | 08b |
| `roles_check.sh` | 418 passed, 0 failed (4) | 09 |
| Mutation: 76 weakened rules of 0801, 0805 and the engine | 72 detected at first, the other 4 after the tests were strengthened | 10 (two halves), 10b |

1. Ran before 0804 was rewritten (§7). The schema dump is identical before and after (log 12), so these were not repeated.
2. The same three fail on a clean export of 31b1ca7 (`step-2/logs/rework1280/06c`): DEC-015 and DEC-016 are APPROVED now. They belong to PHASE_06 and were not edited.
3. The table list of the rollback test did not know the 17 new tables. Fixed; it passes in 06c.
4. The product factory got one more test option after this run; `roles_check.sh` does not use it.

## 7. Found and corrected while testing
- **0804 was slow**: 217 single operations, 61 s forward and 185 s back; the 90 s limit of the PHASE_07 rollback test showed it. Constraints and indexes are now inside `CreateModel` (28 operations): 10 s and
  19 s, same schema.
- **roles_check probe**: the test data of a released package switches triggers off, which the app role may not do. The admin now prepares the order line and package; everything of PHASE_08 runs as the app role. No right was widened.
- **Test of the matrix rollback refusal**: when 0803 refuses, the empty tables of 0804 - 0806 are already gone. The test says so now, and so does the rollback text.
- **Mutation**: three tests did not see a weakened rule (sampling table silent about one class, a retired standard with an open window, a refused delivery with room left). The rules were right; the tests are stronger.
  The fourth mutant was hidden because the database gives the same answer as the engine.

First runs, with their failures, are in `logs/first_runs/`. `logs/merge07/` belongs to the earlier merge.

## 8. Not run
Full suite (DEC-083), frontend and Playwright tests, golden tests with factory data (`ALEEKHAN_PRIVATE_DIR` not set). Mutation did not weaken every one of the 30 functions' rules.

## 9. Open questions
1. Does a quantity closed for receipt give room back to a permit?
2. May the person who released a record withdraw it?
3. The interim rules of section 10: a count above the notice, a higher grade by correction, the inspector who lifts the hold, a grade only with every value.
4. N8-4 (incoming inspection), N8-5 (who decides), N8-7 (effect of an invalid calibration).

## 10. Rework 1 (REVIEW.md, REV-1290 - REV-1300)
**INTERIM** = a cautious choice given by the orchestrator, **not an employer decision**. The list for the employer: `PHASE_08_INTEGRATION_NOTES.md` §25.

| Finding | What changed | Test |
|---|---|---|
| REV-1290 | A record is never withdrawn (so neither corrected nor its decision reversed) once a returned part, a permit use or a blocked-goods decision names it. INTERIM: a record of goods that a customer sent back is never withdrawn. The permit sum subtracts give-backs only of records that are not withdrawn | `test_rev1290_*` (4), race withdrawal / shipment both ways |
| REV-1291 | INTERIM: a count above the notice is refused. Also refused: more than was received or shipped (as far as it is visible) and not gone already. Closing for receipt leaves out what came back. One wrong-receipt return per receipt | `test_rev1291_*` (3), race of two counts |
| REV-1292 | One function `phase08_record_balance` for all sums of a record. An undecided return keeps its room, otherwise it could never be decided | `test_rev1292_*`, `test_a_counted_return_keeps_its_room_…` |
| REV-1293 | One match rule `phase08_permit_fits` for release and dispatch, with the grade required now | `test_rev1293_*` |
| REV-1294 | `quality_inspection.open_quantity`, written by the database at the submission; a decision covers at most that | `test_rev1294_*` |
| REV-1295 | Tests for the five rules. The sixth (correction after a reversal) is needed now, because a correction may come later; it has its test | `test_rev1295_*` (4) |
| REV-1296 | `content_editors` of a draft inspection count as inspectors. INTERIM: the inspector of the goods does not lift their hold | `test_rev1296_*` (2) |
| REV-1297 | INTERIM: a final grade needs a value for every characteristic of the standard and none outside its limits that was not replaced; `NOT_JUDGED` only where the standard has no limit | `test_rev1297_*` (2) |
| REV-1298 | `phase08_lock_batches`: all orders, then all batches | `test_rev1298_*` (the lock function; a deadlock of two returns was not produced) |
| REV-1299 | A record withdrawn alone may be corrected later, whole | `test_rev1299_*` |
| REV-1300 | `quality/services/releases.py` returns state, closed and receivable quantity under the row lock; `QcRelease` of PHASE_07 carries state and receivable quantity and `apply_fg_receipt` refuses with its existing codes. Not connected yet | `test_rev1300_*` through `apply_fg_receipt` |
| Recommendation | INTERIM: a correction never gives a higher grade | `test_a_correction_never_gives_a_higher_grade` |

**Conservation test** (`test_no_sequence_makes_pieces_out_of_nothing`): random steps (decision, reversal, withdrawal, correction, split, receipt, receipt taken back, shipment, hold, blocked goods, returns of four origins),
many with quantities that must be refused. A model that counts the pieces itself checks after every step: not decided + usable + shipped + scrapped or sent to rework ≤ submitted, and no permit covers more than its
quantity. 14 seeds in the suite. For shipments without a permit the model plays the store of PHASE_09. **Too wide a claim, corrected in section 11:** at this time no rework came back in it, and two sums were read from the
functions under test.

**Found by these tests, not in the review:** a correction that comes later was at first not checked for being whole (the check ran only on the replaced record). Fixed.

**Edited code of other phases:** `production/ports.py` (two fields with defaults), `production/interfaces.py` (two refusals in `apply_fg_receipt`). PHASE_07 confirmed them (section 11).
**0804 and 0805 were changed in place**: databases that hold the old version have to be created again.

### Results of the merge and the rework
Logs: `logs/merge0060/` = the merge alone, before the rework; `logs/rework1290/` = the final tree.

| Check | Result | Log |
|---|---|---|
| ruff, format, mypy, makemigrations --check, secret scan | clean | `rework1290/` 01, 02, 03, 11; `merge0060/` 01, 02, 03, 11 |
| All PHASE_08 tests, event catalogue, table list | 330 passed, **1 failed** (1) | `rework1290/04` |
| PHASE_08 matrix and migrations after the fix | 28 passed | `rework1290/04b` |
| All PHASE_07 tests | 876 passed, **1 failed** (1) | `rework1290/06` |
| All PHASE_06 tests | 378 passed, **4 failed** (1) | `rework1290/05` |
| The four PHASE_06 / PHASE_07 files with those 5 failures, after the fix | 92 passed | `rework1290/05b` |
| PHASE_01-05 schema, migrations, privacy, access | 276 passed, merge alone (2) | `merge0060/10` |
| Contracts of all phases, route parity, BOLA, rule registry | 7041 passed, merge alone | `merge0060/07` |
| Contracts, route parity, BOLA, rule registry, schema lists | 6019 passed, final tree | `rework1290/07` |
| Round trip to 0703 and to 0057_phase06: schema and matrix rows | 0 differences, both trees | `merge0060/08`, `rework1290/08` |
| `db_roundtrip.sh` (to zero and up again) | exit 0, both trees | `merge0060/08b`, `rework1290/08b` |
| `roles_check.sh` | 418 passed, 0 failed, both trees | `merge0060/09`, `rework1290/09` |
| Mutation, rules of the rework | 35 of 35 detected | `rework1290/10a` |
| Mutation, the earlier rules again | 92 of 92 detected; with 10a all 110 weakened rules are covered (17 in both) | `rework1290/10` |
| Conservation test with 250 seeds | passed once by hand, **no log kept**; the suite runs 14 seeds | - |

1. The expected values of these tests were older than the merged matrices (owner 6.0 instead of 6.1; quality roles and the hold release missing; PHASE_07 counted grants of matrix 8.0). Only the tests were changed; the
   whole files ran again, the whole suites did not.
2. The parts that the last grant touches were repeated on the final tree, see below.

### One more grant after these runs: `production.batch.read`
Matrix 8.0 now gives `production.batch.read` to `quality_manager` (`EXTRA_GRANTS` of 0803): PHASE_07 refuses a disposition or its reversal by a caller who may not read the batch. `qa_inspector` has it since
matrix 7.0. `qc_inspector` does not have it and nothing that exists asks him for it; to decide with the inspection screens. 0806 stays the last migration.
Run again on the tree with this grant (rows 01, 02, 03, 08, 08b, 09 and 11 above are these runs as well):

| Check | Result | Log (`rework1290/`) |
|---|---|---|
| Matrix PHASE_08 | 24 passed | 12a |
| Matrix PHASE_07 | 6 passed, **1 failed**: it lists every holder of the PHASE_07 rights; the new cell is written into the test, then 7 passed | 12b, 12d |
| Matrix and privacy PHASE_06 | 41 passed | 12c |
| Contracts PHASE_07, PHASE_08, planned contracts, route parity | 5988 passed | 12e |
| Migration tests PHASE_03 and 05 | 10 passed | 12f |
| Migration tests PHASE_04 and 06 | 18 passed | 12g |
| Migration tests PHASE_07 | 2 passed | 12h |
| Migration tests PHASE_08 | 4 passed | 12i |
| Role versions, schema lists, privacy PHASE_03-05, contract PHASE_06 | 251 passed | 12j |

Not run again, because the grant does not touch them: product tables, engines, races, mutation, API flows (04, 05, 06, 07, 10, 10a).

**The three PHASE_06 tests that were red before** (`test_withheld_permissions_are_exactly_…`, `test_every_phase06_operation_needs_…`, `test_contract_markers_equal_…`) are green: `rework1290/05` and `05b`.

**Edited tests of other phases in this run**

| File | Reason |
|---|---|
| `phase06_world.py`, `test_api_phase06_contract.py`, `test_phase06_matrix.py`, `test_phase06_step7_privacy.py` | matrix 6.1 and 8.0 together: `qa.material_hold.release` belongs to `quality_manager`, nothing is withheld, the quality roles exist |
| `test_phase06_engine_services.py` | the registry test compares only the decisions that PHASE_06 gates ask for |
| `test_phase07_matrix.py` | the expected grants after a reverse are calculated without matrix 8.0; `quality_manager` is one more holder of `production.batch.read` |
| `test_phase01_schema.py`, `test_phase01_step5_backend.py`, `test_api_phase02_integration_access.py` | merge conflicts (role versions, migration heads) |
| `test_phase03_migrations.py`, `test_phase04_migrations.py`, `test_phase05_migrations.py`, `test_phase06_migrations.py`, `test_phase01_step7_dec056_v13.py`, `test_schema.py` | merge conflicts: head is now PHASE_08, owner has matrix 8.0, the table list holds PHASE_07 and PHASE_08 |

**Not run:** full suite (DEC-083); frontend unit tests, type check and Playwright (no `node_modules`; four frontend and document places still say that the hold release is withheld, text in the integration notes §19);
backup drill and rollback rehearsal scripts (`drill_verify_phase06.py` was edited and **not executed**); golden tests with factory data; a real deadlock of two returns.

## 11. Rework 2 (REVIEW_R2.md, REV-1310 - REV-1314)
| Finding | What changed | Test |
|---|---|---|
| REV-1310 | At commit a reversal needs Production's reversal of the same decision with the same id. Also new: a decision is booked by Production in its own transaction, with the same pieces (P08-INV-31) | (a), (b), (c), both reversals in one transaction, another id, not booked or booked differently: `test_rev1310_*` (5); concurrent: reversal and returning rework both ways, reversal without Production |
| REV-1311 | The conservation test has a step where rework comes back and is decided again, and reverses any decision, 40 % of the times without Production. Undecided, held and usable pieces are counted from the rows and from what the test did itself, by no function of 0805 | `test_no_sequence_makes_pieces_out_of_nothing` |
| REV-1312 | Notes §24: both points marked as sent to PHASE_09, and the new in-place change of 0805 | - |
| REV-1313 (a) | Resolved: a receipt that is taken back after the count still counts for this return. The count waits for the lock of the batch | `test_rev1313_a_counted_return_*` (2), race |
| REV-1313 (b) | Resolved: the shipment of a record with a permit is booked also when the order needs no permit any more, so the pieces can come back | `test_rev1313_a_shipment_*` |
| REV-1314 | The three frontend files, and the matching step of `e2e/phase06.spec.ts`. **Not changed: `openapi-draft.yaml`, PHASE_06 checklist** (integration) | type check, lint, 211 unit tests |
| PHASE_07 | Repeated receipt; reading order of the locks; receivable quantity | `test_a_booked_receipt_*`, `test_the_receivable_quantity_*`, race withdrawal / receipt |

**The repeated receipt**: our tables never let a release be withdrawn while a receipt under it stands. The test therefore repeats it under a held release, and with a port that answers "withdrawn".

**The same class once more: what Quality can undo while Production depends on it**
| Fact of Quality | Can it be undone | Result |
|---|---|---|
| QC decision, any gate and outcome | yes, whole | REV-1310, fixed: only with Production |
| QC decision that Production books after we took it back | was possible | **Found here, fixed**: booked in the same transaction or not at all |
| Held pieces of a decision, decided later | the first decision not | refused before already (`…_reversal_held_decided`) |
| Release record: withdrawal, also of the decision | yes | refused while net received ≠ 0, a return is open or anything names it; receipt and withdrawal wait on the batch |
| Correction of a record | a withdrawal with replacement | same conditions; whole; the decision stands |
| Split (part closed for receipt) | never opened again | closed at most what is not received, returned, blocked or shipped |
| Hold | lifted | takes nothing back; a receipt that is booked already stands, new ones are refused by the port |
| Return decision, blocked-goods decision | never (append only; issued quantity only grows) | rework or scrap that Production opened from it cannot lose its reason |
| Notice that ends without goods | never opened again | nothing in Production comes from it |
| Inspection cancelled | only before its decision | nothing in Production comes from it |

**Not visible to our tables**, in the hands of the port or of the other phase: a raw receipt under a held or withdrawn record (the port refuses); Production reversing a decision alone (its command asks for our
right and only our engine calls it. Corrected by REV-1320: after the reversal alone our release record stays valid, so a permit use is still accepted under it, and with a second booking by Production alone the pieces are doubled; the earlier text "blocked, not doubled" was wrong); the quantity with which rework of returned or blocked goods is opened (our engine must pass exactly the decided part). The conservation test covers one gate
and rework from QC decisions; the middle gate has its own test, rework of returned goods has none yet.

### Results
Logs: `logs/rework1310/` (tree e2896af6 + this rework; the first two lines of each log name command and tree).

| Check | Result | Log |
|---|---|---|
| ruff, format, mypy, makemigrations --check | clean | 01, 02, 03 |
| Product schema, rework, races | 106 passed | 04 |
| Rework and races after two tests were strengthened | 53 passed | 04e |
| Other PHASE_08 schema and race tests, matrix, table list, event catalogue | 107 passed | 04b |
| PHASE_08 engine and API | 128 passed | 04d |
| Migration tests PHASE_08 and PHASE_07 | 6 passed | 04c |
| Round trip to 0703 and to 0057_phase06 | 0 differences | 08 |
| `db_roundtrip.sh` | exit 0 | 08b |
| `roles_check.sh` | 418 passed, 0 failed | 09 |
| Mutation, 120 weakened rules | **118 detected, 2 missed**; the two tests were strengthened, then 5 of 5 | 10, 10b |
| Conservation test with 250 seeds | passed | 13 |
| Frontend type check, lint, all unit tests | clean, 211 passed (1) | 20 |
| Secret scan | 0 findings | 11 |

1. In a copy outside the repository, with Node 22; the project asks for Node 24.

The two missed ones: a reversal under another id (the test failed for a missing booking, not for the id), and a count without the lock of the record (two counts wait on the batch now; a decision on blocked goods needs the lock).

**Not run:** full suite (DEC-083); PHASE_01 - 06 and the PHASE_07 suite except its migration tests (their code did not change); Playwright (one step of `phase06.spec.ts` was edited); backup drill; golden tests with factory data; a real deadlock of two returns.
