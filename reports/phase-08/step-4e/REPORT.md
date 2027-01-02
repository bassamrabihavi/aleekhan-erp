# PHASE_08 step 08.4e — review points of 08.4c (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.4, fifth part
COMMIT SHA: beea2c7c
BRANCH/PR: claude/project-thread-30sdj2 (on c077b910)
STATUS: REV-1380 to 1383 are answered; no UI page
LAST MIGRATION: unchanged, 0809. 0807 and 0809 changed in place: create every database anew
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

## 1. Review points
| Point | What was done |
|---|---|
| REV-1380 | A remnant follows the lot that it was cut from, at any depth. New function `phase08_lot_under_inspection` (0807): true if the lot or one of its ancestors has quarantine status, had an incoming quarantine or has an inspection that was not cancelled. The count (0809) asks it to hold the remnant, the release rule (0807) asks it to refuse the end of a hold without a decided inspection. A remnant whose parents never were in quarantine nor inspected stays free (INTERIM rule 7). **PROVISIONAL, part of DEC-162** |
| REV-1381 | One test: an approved standard of another customer, or for another kind of product, makes no standard compulsory |
| REV-1382 | One test approves a surplus count over HTTP: 200, lot ON_HOLD, body as in the contract |
| REV-1383 | DEC-162 in all texts (notes, migrations, exception, comments). A count that is refused with `LOT_INSPECTION_REQUIRED` gets its own Persian text; the same code on other fields keeps the old one |

## 2. To know
- **The review is wrong on one right.** REV-1382 says that `warehouse_manager` may not apply a hold. He may (`qa.material_hold.apply`). The test takes that right away from him, so it still proves that the count holds the lot without it.
- A consequence of REV-1380: a hold for any other reason on such a remnant can also not be ended without an inspection. It is tested and stands in notes §53.
- A database that applied 0807 or 0809 before keeps the old rule.

## 3. Tests
| Check | Result | Log |
|---|---|---|
| ruff, format, mypy, makemigrations, secret scan | clean | `logs/01_static.log` |
| tsc, eslint, label test | 4 passed | `logs/02_frontend.log` |
| API of PHASE_06 and 08, contract, lot races | 233 passed, **1 failed** | `logs/03_pytest_api.log` |
| product API and product engine, after the fix | 66 passed | `logs/03b_pytest_api_count.log` |
| engine, schema, services | 265 passed | `logs/04_pytest_engine.log` |
| migrations, matrix | 33 passed | `logs/05_pytest_migrations.log` |
| down and up again to 0703 and to 0057, compared with a fresh database | 0 lines of difference | `logs/06_migrate_roundtrip.log` |
| `ops/db/roles_check.sh` | 437 passed, 0 failed | `logs/07_roles_check.log` |
| mutation | 7 weakened rules, all detected | `logs/08_mutation.log` |

**The failure** was in the new HTTP test, not in the code: it assumed the missing right of the point above. A first mutation run was invalid, because its test database was still in use; the log is the complete second run.
The full suite was not run (DEC-083).

## 4. Questions to the employer
None new. DEC-162, now with the remnant, is still open.
