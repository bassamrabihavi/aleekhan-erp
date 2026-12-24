# PHASE_08 step 08.3d — A critical defect makes a case (NCR) compulsory (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.3, fourth part: compulsory case, DEC-153
COMMIT SHA: de8caf34 (on 2a8262d4 and the merge of 3d03c126)
BRANCH/PR: claude/project-thread-30sdj2
STATUS: services and database rules; no HTTP route, no grant
LAST MIGRATION: still 0807_phase08_incoming_inspection. 0804, 0805 and 0807 changed in place: create every database anew
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

## 1. Decision
DEC-153 **APPROVED (a)**, employer card 2026-12-24 11:33 UTC: a critical defect makes a case (NCR) compulsory. Until a case is opened, no decision about those goods can be recorded. Opened is enough, it need not be closed.

## 2. What was built
| Goods | Engine | Database |
|---|---|---|
| product inspection | every line of `decide` names the case | `ck_quality_disposition_line_case` (0805) |
| return | `decide_return` has `ncr_id` (new column) | `ck_quality_return_disposition_case`, `…_part_case` (0804, 0805) |
| blocked goods | `decide_blocked`, when the named defect is critical | `ck_quality_blocked_goods_disposition_case` (0805) |
| material lot | `decide_incoming_inspection` has `ncr_id` (new column), also for KEEP_ON_HOLD | `ck_quality_lot_inspection_case`, `ck_quality_lot_inspection_ncr` (0807) |
| hold page of the warehouse | takes the only open case of the lot and records it; refuses without one or with several | `ck_warehouse_quality_hold_case` for a rejection (0807) |

The case is open and of the same serial or the same lot. New reason `NCR_REQUIRED` (409 `STATE_TRANSITION_NOT_ALLOWED`). Counted are findings in the inspection, in another inspection of the same submitted pieces, in an inspection of the lot since its last release, and a critical code that only the decision names. Details: integration notes §38.

## 3. INTERIM (cautious, not decided by the employer)
1. A critical entry that its inspector replaced needs a case as well.
2. The case need not name the defect nor be CRITICAL itself: an older open case of the same serial is enough.
3. A case that was closed between two decisions on the same pieces does not cover the second one.

## 4. N7-13b and our N8-7
N7-13b (part of DEC-124, employer card 2026-12-24 11:33:38) answers **one part** of N8-7: a calibration without its certificate counts, with the warning «بدون گواهی». It does not say what a missing, expired or failed calibration does to a measurement. N8-7 stays open; no gate and no code changed.

## 5. Edited files of other phases
None beyond the merge. The hold page keeps its reason `LOT_INSPECTION_REQUIRED`; the detail names `NCR_REQUIRED` or `NCR_NOT_NAMED`.

## 6. Results (`logs/`)
| Check | Result | Log |
|---|---|---|
| ruff, format, mypy (669 files), makemigrations --check | clean, no changes | 01 |
| the new test file, lot inspection, engine review 1, pure, planned contract, table list; final text with the number DEC-153 | 146 passed | 02 |
| first run of the new and changed tests | 253 passed, 2 failed: two mistakes in the new tests, corrected | 00 |
| all PHASE_08 tests without races, migrations and conservation; planned contract, table list, events | 467 passed | 03 |
| all PHASE_08 race tests | 59 passed | 04 |
| migration tests of PHASE_08, 06, 05, 04 and 03 | 33 passed (2 h 32 min) | 05 |
| conservation, 80 seeds | passed | 06 |
| PHASE_06 tests without migrations, matrix and privacy (these: merge logs) | 339 passed, 3 deselected by the project settings | 07 |
| mutation: 26 weakened rules | 25 detected, 1 not | 08 |
| the one that was missed, after one more assertion | detected | 08b |
| PHASE_07 tests without migrations | 933 passed, 1 failed: comes with the merged branch (step 3c report, section 9) | 09 |
| migrations back to 0703 and to 0057 and forward again | no difference in schema, roles, permissions, grants | 11 |
| ops/db/roles_check.sh | 431 passed, 0 failed | 12 |
| secret scan | no finding | 13 |

The long runs (03 to 12) were made before the number DEC-153 was written into comments and database messages; that change touches text only, and 01, 02 and 13 were made after it.

## 7. Not run, not certain
- Not run: the full suite (DEC-083); PHASE_01 - 05 except contracts, table list and their migration tests as listed; the migration tests of PHASE_07; end-to-end tests; the frontend on this slice (no file of it changed).
- A decider on blocked goods who names no defect is not asked for a case; the system cannot see the defect there.
- `NCR_REQUIRED` is only in the planned contract; the texts for the shared files are in the notes §38.
- A decision and the closing of its case at the same moment are not ordered by a lock. Either order is allowed by the rule, because the case need only be open when the decision is written.

## 8. Questions
1. Employer: does a critical entry that turned out to be wrong and was replaced need a case (INTERIM 1)?
2. Employer: must the case be about this very defect, or is any open case of the same serial or lot enough (INTERIM 2)?

## 9. For the next run (not started here)
- `reports/phase-08/step-3c/REVIEW.md`: REV-1350 to 1358. REV-1350 and 1353 to 1355 change `HoldGuard` in `services/lots.py`, which this step changed too: the hold page now also takes and records the case. If the page refuses while an inspection waits, that part of this step falls away.
- Release of a material without a standard: the strict rule still stands.
- PHASE_07 at 6fa6ee29 and the shipped quantity of PHASE_09: not merged.

## 10. Rollback
Migrate back to 0803 (refused while quality rows exist), then revert the commit.
