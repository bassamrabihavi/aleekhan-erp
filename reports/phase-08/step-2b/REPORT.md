# PHASE_08 step 08.2b — Database, product part (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.2, second part: the tables that other phases wait for
COMMIT SHA: PENDING (base 31b1ca7)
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
| `0805_phase08_product_quality_guards` | 30 functions and their triggers |
| `0806_phase08_product_quality_rollback_guard` | refuses the reverse while a product quality table holds a row (`PHASE08_PRODUCT_ROLLBACK_REFUSED`) |

Tables: product inspection with measurements, defect rows and grades; QC disposition with lines and reversal; `quality_release_record` (UUID key `id`); product hold; permit use ledger;
return notice with its records, return re-inspection, return disposition with parts; blocked-goods disposition; files.
Nothing is seeded. List, ERD text and notes for PHASE_07 / PHASE_09: `docs/discovery/PHASE_08_INTEGRATION_NOTES.md` §20 - §25.

## 2. Rules the database enforces
- **Sums**: released + rework + scrap + held never exceed what a submission holds; a decision on held pieces takes at most the held pieces; the parts of a return equal the counted quantity.
- **DEC-145**: without an approved sampling table that the standard names, the inspected quantity equals all open pieces; only inspected pieces are decided.
- **One grade per record**; a grade only from the approved standard of the customer that the inspection pinned, and only at the final gate or for a return.
- **Permit**: a lower grade needs a matching permit in force; Σ of the not withdrawn releases minus given-back pieces ≤ permit quantity (REV-1209).
- **People**: who worked on an inspection does not decide it, reverse it, withdraw or correct its records, or decide on its blocked goods.
- **Release record**: content never changes; withdrawn only with net received zero and no return that holds it; ON_HOLD exactly while an active hold exists.
- **Written whole**: lines, records, parts and corrections are accepted only in the transaction of their decision.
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
- PHASE_09 has no tables: return, receipt and shipment line ids are plain UUIDs, and a record that comes from a customer return has no receipt that the database can see.
- A count above the noticed quantity is not refused, and blocked goods are not compared with the net received quantity: not specified.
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
3. What happens when a return counts more pieces than its notice says?
4. N8-4 (incoming inspection), N8-5 (who decides), N8-7 (effect of an invalid calibration).
