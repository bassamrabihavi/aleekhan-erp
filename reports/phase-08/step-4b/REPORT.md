# PHASE_08 step 08.4b — HTTP API of inspection, decision, release, returns and material lots (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.4, second part
COMMIT SHA: PENDING (on 67258190)
BRANCH/PR: claude/project-thread-30sdj2
STATUS: every service of the engine that a person uses is reachable over HTTP; no UI
LAST MIGRATION: NEW, 0808_phase08_matrix_v81 (rows only). PHASE_09 must depend on it
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

## 1. Result
- 39 operations are new; 101 of the 104 planned ones are routed, on 82 paths.
- **A received lot is inspected and released through HTTP**, by the roles of the product: inspector `qa_inspector`, decision `quality_manager`.
- Not routed: `getEffectiveQualitySpec` (DEC-019 Q5 is open), `getQualitySummary` and `listQualityActivity` (no service).
- The five calls of PHASE_09 inside its own transaction have no route (notes §31, §41).

## 2. How it is built
- Views hold no rule. `quality/services/both_kinds.py` finds out whether an id is an inspection of products or of a lot; the permission is asked first.
- `listInspections` shows both kinds in one list, with one cursor over two tables.
- `decideBlockedGoods` refuses a hold that belongs to another release than the one in the path (new argument of `blocked.decide_blocked`).
- Two routes are new in the contract: the files of an inspection. The quality manager has no right on documents and could not open the evidence that he decides on.

## 3. Contract
`docs/api/planned/phase-08.yaml` is aligned; the list is in notes §43. One schema `Inspection` serves both kinds: a product is counted (integer), a lot is measured (decimal text), and the field of the other kind is `null` in an answer and refused by name in a request.
`openapi-draft.yaml`, `CONTRACT_VERSION` and the shared registers are not touched; the texts are in notes §46.

## 4. Permissions: matrix 8.1
13 permissions, no new role, nobody assigned. **DEC-143 settles only who records and who decides.** The other eight cells are proposals with one reason each in notes §42; they need the answer of the employer.
- 0808 stops with `PHASE08_MATRIX_VERSION_CONFLICT` when a role is at another version than expected, so it never replaces a newer matrix of PHASE_06 or PHASE_07.
- `inspection.record` cannot separate the two inspectors. The product inspector cannot touch a lot; the material inspector can inspect products.
- A quality manager without `blocked_goods.hand_over` is refused in `decideReturnDisposition` with rework of a wrong grade or a wrong receipt, and nothing is written. **For goods that a customer sent back he is not refused**: Production asks there for the right to decide.

## 5. Tests
`test_api_phase08_products.py` proves for each of the 19 new writes, on a real record: refused without the right (every role that lacks it), stale version 412, same key and body gives the stored answer, same key with another body 422, wrong state afterwards. Exception: a measurement, a defect, the start of an inspection of products or a return, a grade proposal and a decision on blocked goods may be repeated with a new key, so there is no wrong state to show.
"Own inspection" is refused with 403 for the decision on a lot, on pieces and on a return, for the reversal, the withdrawal and the correction; "own hold" and "own decision" for lifting a hold and ending blocked goods.

| Check | Result | Log |
|---|---|---|
| ruff, format, mypy, makemigrations, secret scan | clean | `logs/01_static.log` |
| API of PHASE_08, contract tests, events | 165 passed | `logs/03_pytest_api.log` |
| other PHASE_08 tests | 379 passed | `logs/04_pytest_phase08.log` |
| the two test files that changed last: lot inspection (46), product races (18) | passed | `logs/04b`, `04c` |
| races of PHASE_08 and of the lot holds of PHASE_06 | 74 passed | `logs/05_pytest_races.log` |
| matrices, seeded roles and schemas of PHASE_01 to 08 | 229 passed | `logs/06_pytest_matrix.log` |
| privacy tests of PHASE_01 to 06 | 158 passed (before the review points; nothing it reads changed) | `logs/07_pytest_privacy.log` |
| migration tests of PHASE_03 to 08 | 36 passed (three runs) | `logs/08a`, `08b`, `08c` |
| back to 0703 and 0057 and forward | no difference | `logs/09_migrate_roundtrip.log` |
| `ops/db/roles_check.sh` | 435 passed, 0 failed | `logs/10_roles_check.log` |
| conservation, 80 seeds | passed | `logs/11_conservation.log` |
| API of PHASE_06 and 07, their services | 293 passed | `logs/12_pytest_phase06_07_api.log` |
| mutation: API layer and the review points | 27 weakened rules, all detected; one had to be repeated (13b), because the mutation itself was invalid SQL | `logs/13_mutation.log`, `13b` |

The full suite was not run (DEC-083). The machine restarted once during the runs; what it cut off was run again from the beginning.

The first run of `roles_check.sh` had one failure (`logs/10a_roles_check_unsorted.log`): an older check of PHASE_08 compared a list that was sorted by a constant, so its order was accidental. The two grants were right; the check now sorts by the name of the right.

## 6. Changes in tests of other phases
Only the versions of the seven roles (8.0 or 7.0 to 8.1) and the added permissions. The tests that said "nobody has these rights" now say who has them.

## 7. Review points of c59afcc7 (REV-1360 to 1364)
`shipped_quantities` is GROSS and Quality subtracts (decision of the coordinator). Text for PHASE_09: notes §31; summary: notes §45. 0804, 0805 and 0807 are changed in place, so **a database that applied them must be created anew**.

| Point | What was done |
|---|---|
| REV-1360 | All returns of one shipment line together never count more than left on it, and per release record never get more pieces decided. Another gross number for a record already named on the line is refused. Engine and 0805 use one function (`phase08_line_exceeded`) under a lock per line. The probe (3 of 5, three times, then "9 shipped") is a test; so are the race of two requests and that of two decisions. Commands of the engine wait for each other at the audit chain already; the lock of the line is what a writer past the engine waits at, and a test holds it alone |
| REV-1361 | The cautious reading, marked INTERIM: a lot inspected by a standard that has ended since needs a new inspection (`STANDARD_ENDED`). No other rule contradicts it. The code did not do this before; code and text now agree |
| REV-1362 | Tests of both time conditions of the mark: a standard of a later day, one that never came into force, one that ended before the inspection, one that ended after it |
| REV-1363 | `decideReturnDisposition` asks for `quality.blocked_goods.hand_over` before any work; the 403 names the right in `detail` |
| REV-1364 | A lot that became empty after the submission is not released on that inspection (`LOT_EMPTY`, INTERIM). Keeping the hold and rejecting the lot stay possible |

- No legitimate case speaks against REV-1360. PHASE_09 confirmed (through the coordinator) that it sends the plain number per release of a shipment line and never changes it.
- One rule was added to the decision: it cannot give away pieces that another open return of the same line needs, because that return could never be decided then.
- Limit: with three or more lists of a line that overlap only partly, a request can pass and one of its decisions be refused later. Never too many pieces are decided.
- REV-1365 (record of DEC-156 in the decision log) belongs to the coordinator.

## 8. Gaps
- Files of release records, holds and reversals cannot be opened through Quality yet.
- An inspection of products that names no standard starts without one, also when one is in force. The page must send it.
- A reverse that is refused at 0807 or 0804 has already taken 0808 away: migrate forward again (notes §46).
- DEC-156 (release of a lot without a standard) is PROVISIONAL by DEC-068 and labelled so in the contract.

## 9. Questions
1. Employer: the eight proposed cells of notes §42.
2. Employer: DEC-156, REV-1351 and REV-1354 are still open.
