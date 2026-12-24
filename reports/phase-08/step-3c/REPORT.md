# PHASE_08 step 08.3c — Inspection of a material lot before its release (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.3, third part: incoming material inspection, DEC-151
COMMIT SHA: 907585ae (on 938aacda)
BRANCH/PR: claude/project-thread-30sdj2
STATUS: tables, services, guard in the release of PHASE_06; no HTTP route, no grant
LAST MIGRATION NOW: 0807_phase08_incoming_inspection (PHASE_09's 0900 depends on 0806: move it to 0807 at the merge)
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```
The same working tree also holds the fixes of the second engine review (REV-1340 - 1345): `reports/phase-08/step-3b/REPORT.md` section 13.

## 1. Decision
DEC-151 **APPROVED (a)**, employer card 2026-12-24 08:13 UTC: every material needs a recorded inspection before it is released from the quarantine; he may exempt groups later. DEC-015 is APPROVED since 2026-12-23 10:32 UTC; our documents say so now.

## 2. What was built
| Part | Content |
|---|---|
| Migration 0807 | **Four new tables**: `quality_lot_inspection`, `quality_lot_measurement`, `quality_lot_defect`, `quality_lot_evidence`, their rules, and the rules on the holds and lots of PHASE_06 |
| `quality/services/lots.py` | start, value, defect, file, submit, cancel, decide (RELEASE, KEEP_ON_HOLD, REJECT_LOT) |
| `warehouse/holds.py`, `warehouse/ports.py` | `release_quality_hold` asks Quality first, for a release and a rejection, and refuses with `LOT_INSPECTION_REQUIRED` naming DEC-151. Without Quality connected nothing is released |

**Why new tables:** `quality_inspection` (0804) needs a serial, an order version, the grade of a customer and whole pieces. A lot has none of these, and its quantity is a decimal in its own unit.

**Ways around it that are closed:** the hold page, a second or later hold, a direct UPDATE of the hold or of the lot, a remnant of a lot that is not released, a lot that grew after its inspection.
The database keeps the rule for every writer. What stays open is listed in section 6.

## 3. INTERIM rules (cautious choices of this step, not employer decisions)
The full list of nine is in `PHASE_08_INTEGRATION_NOTES.md` §34. The ones with the most effect:
1. No release without an approved standard of the material. **This stops every material until its standard is registered.**
2. Every characteristic of the standard has a value, and none lies outside its limits.
3. The inspected quantity is recorded: more than zero, at most what lies in the lot. No sample size.
4. A hold that came later, or more stock in the lot, needs a new inspection.

Exempt groups are only noted: there is no list and no switch.

## 4. Edited files of other phases
| File | Reason |
|---|---|
| `warehouse/holds.py`, `warehouse/ports.py` (new) | the guard of DEC-151 |
| `warehouse/reads.py` | `lock_lot`, `lock_hold` for Quality, with the right `qa.material_hold.read` |
| `warehouse/refusals.py`, `warehouse/w6common.py` | the new reason and the names of the new database rules |
| `tests/test_phase06_{engine_services,engine_races,schema,engine_pure}.py`, `tests/test_api_phase06_contract.py`, `tests/golden/phase06_refusals.golden.json` | a lot needs an inspection before its release; the new reason |
| `engine/events.py`, `tests/golden/event_catalogue.golden.json`, `apps.py`, `models.py` | seven new events, the connection, the models |
| `tests/test_schema.py` | the four new tables in the table list |
| `ops/db/grants.sql`, `ops/db/roles_check.sh`, `ruff.toml` | the new tables; one lint exception for the model file |

Not touched: `openapi-draft.yaml`, `CONTRACT_VERSION`, `ERROR_CODES.md`, `handoff/`, `control/`, shared registers. Their texts are in the notes §35 - §37.

## 5. Results (`logs/`)
| Check | Result | Log |
|---|---|---|
| ruff, format (repo root) | clean | 01 |
| mypy (658 files) | clean | 02 |
| makemigrations --check | no changes | 03 |
| all PHASE_08 tests without races | 431 passed | 04 |
| all PHASE_08 race tests | 59 passed | 05 |
| all PHASE_06 tests, with migrations and races | 383 passed, 3 deselected by the project settings | 14 |
| all PHASE_07 tests except its migration tests | 910 passed | 07 |
| contracts, events, table list | 6036 passed, **1 failed**: the table list did not know the four new tables | 08a |
| the table list test file after its edit (only this file was repeated) | 5 passed | 08b |
| migrations back to 0057 and forward again | no difference | 09 |
| mutation of DEC-151: 35 rules | all 35 detected, in two runs | 10, 10b |
| `roles_check.sh` | 427 passed, 0 failed | 12 |
| secret scan | no finding | 13 |

All runs were made on the final tree with the fixes of the second engine review, except the mutation of DEC-151: its copy was taken before those fixes, which change none of the files it weakens.

## 6. Not run, not certain
- Not run: the full suite (DEC-083); the tests of PHASE_01 - 05 except contracts, events and the table list; the migration tests of PHASE_07; the frontend; end-to-end tests.
- **On this branch no received lot can be released through HTTP** until step 08.4 routes the inspection. Demonstrations, seeds and end-to-end tests that release a lot will stop there.
- Material that production returns into a RELEASED lot stays released. A lot written RELEASED at once by a direct INSERT is stopped only when it is a remnant; no service does that.
- The new reason is missing in `openapi-draft.yaml` and `ERROR_CODES.md` until the texts are merged; two PHASE_06 tests read it from the planned file until then.
- Every standard, defect and lot in the tests is synthetic.

## 7. Questions
1. Employer: must every material have an approved standard before it can be released (INTERIM rule 1)?
2. Employer: does a hold that is put on a released lot later need a new inspection (INTERIM rule 4)?
3. Employer: which groups of materials are exempt, if any?
4. Employer: is a case (NCR) compulsory for a critical defect? Asked on a card on 2026-12-24; not built.
5. With one quality manager who inspects himself, nobody can decide on that lot. Who is the second person?

## 8. Rollback
Revert the commit after migrating back to 0806. 0807 refuses its reverse while an inspection of a lot exists.
