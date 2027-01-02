# PHASE_08 step 08.4f — two requests of PHASE_09 and the approved grants (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.4, sixth part
COMMIT SHA: e9623476
BRANCH/PR: claude/project-thread-30sdj2 (on f84afcce)
STATUS: both requests are built and tested with a double of the store; the real store is not on this branch
LAST MIGRATION: unchanged, 0809. 0805 and 0808 changed in place: create every database anew
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

## 1. What was done
| Request | What was done |
|---|---|
| a. Ask the store | New port `quality/ports.py`. `decideBlockedGoods` asks for the free pieces (`BLOCKED_GOODS_QUANTITY_EXCEEDED` if there are fewer); Quality's own count still applies, the smaller number wins. `endBlockedGoodsDisposition` asks whether the pieces are gone (`BLOCKED_GOODS_STILL_IN_STORE` if not). Quality does not import `dispatch`; a test reads the sources |
| b. Wrong-grade return | `releaseProductHold` refuses with `GRADED_RETURN_STILL_OPEN` from the notice until the decision or a count of zero; service and database constraint (0805) |
| Grants of notes §42 | APPROVED (as passed on by the coordinator, 2026-12-30 16:14 UTC) in notes, contract and comments. No grant changed. 0808 writes `decision_id` = DEC-166 (corrected in 08.5c, REV-1406) |

Both new reasons have a Persian text and stand in the contract.

## 2. Without a connected store (this branch)
- **Decide:** works as before, on Quality's own count. A refusal would stop the whole operation, and no goods leave without PHASE_09.
- **End:** refused with `UPSTREAM_PHASE_NOT_AVAILABLE`. **So a decision on blocked goods cannot be finished, and its hold not lifted, until PHASE_09 is connected.** The posting had the same limit before.

## 3. To know
- The notice of a return does not name its origin. An open notice without a receipt is read as a wrong grade, because PHASE_09 announces shipped goods in the same transaction that requests their inspection. If that order changes, the notice needs the origin. Until then a hold could only stay too long, not end too early.
- At the next merge PHASE_09 connects a small class with the two methods in `PlatformCoreConfig.ready`, and its test that reads `refusals.py` must know the two new reasons (notes §57). The two sides have not been tested together.
- A database that applied 0805 before lacks the new constraint.

## 4. Tests
| Check | Result | Log |
|---|---|---|
| ruff, format, mypy, makemigrations, secret scan | clean | `logs/01_static.log` |
| tsc, eslint, label tests | 10 passed | `logs/02_frontend.log` |
| store port, product API, contract | 145 passed | `logs/03_pytest_api.log` |
| store port again, with one test added later | 11 passed | `logs/03b_pytest_store_port.log` |
| product engine | 102 passed | `logs/04_pytest_engine.log` |
| product schema, rework, races, matrix, migrations | 144 passed | `logs/05_pytest_database.log` |
| down and up again, compared with a fresh database | 0 lines of difference | `logs/06_migrate_roundtrip.log` |
| `ops/db/roles_check.sh` | 437 passed, 0 failed | `logs/07_roles_check.log` |
| mutation | 7 weakened rules, all detected | `logs/08_mutation.log` |

`mutation.py` was only reformatted after its run. The full suite was not run (DEC-083).

## 5. Open
No new question to the employer. The number of the grants is DEC-166 (corrected in 08.5c, REV-1406).
