# PHASE_08 step 08.3e — Hold page, material without a standard, shipped quantity, faster migrations (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.3, fifth part: REV-1350 to 1358, DEC-156 (PROVISIONAL), request of PHASE_09, speed of the migrations
COMMIT SHA: ef286087 (on 8a51c8e5 and the merge of 7c6fbcf0)
BRANCH/PR: claude/project-thread-30sdj2
STATUS: services and database rules; no HTTP route, no grant
LAST MIGRATION: still 0807_phase08_incoming_inspection. 0804, 0805 and 0807 changed in place: create every database anew
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

## 1. Merge of origin/claude/project-thread-w4pp16
Staged in the working tree, not committed: **7c6fbcf0**. PHASE_06 up to 887d637 (contract 0.21.0-draft), PHASE_07 with page 51 and DEC-154. The tests ran on b1c741d4; 7c6fbcf0 adds only reviews, three logs and one decision line, no code.
- 10 conflicts, both sides kept. `goods_decision` is connected, `quality.blocked_goods.hand_over` is supplied through the port, and our test of the held-pieces refusal is turned round (`test_a_start_goes_on_beside_held_pieces`).
- **PHASE_07 asks `quality.blocked_goods.hand_over` of every caller** for goods that were in the store. So the quality manager needs it too when he decides a return with a wrong grade or a wrong receipt. It is only proposed (notes §30), seeded nowhere; the tests give it to their own role.
- Two of our tests did not fit the merged code and are adapted: the matrix test gave every role to one person, but the hall screen (`hall_display`, DEC-121) must be alone; the migration test of PHASE_07 now measures its own part, so our additions to its expectations are gone.
- The staged merge already holds the faster 0804 and 0807 (section 5), because it was tested with them. The schema is the same.

## 2. Findings of the review of 08.3c
| Finding | Done |
|---|---|
| REV-1350 | While an inspection of a lot is open, the hold page refuses RELEASE and REJECT_LOT and names the id of that inspection. It decides on no inspection and chooses no case any more. The same in the database for a rejection |
| REV-1351 | Declared: report 08.3c sections 2, 6 and 7, notes §34. Nothing changed in PHASE_06; question to the employer |
| REV-1352 | A lot with a hold that ended as a rejection is never RELEASED, also not by a direct write |
| REV-1353 | Falls away with REV-1350: every decision on an inspection needs the right of Quality |
| REV-1354 | Who worked on the newest inspection of a lot does not reject it, engine and database (INTERIM) |
| REV-1355 | Another person may reject a lot that became empty while its inspection is a draft; the draft can then be cancelled, also with a critical finding |
| REV-1356 | Each refusal names whose rule it is. DEC-151 stands only at a missing inspection, the cautious rules say "interim rule". Docstrings corrected |
| REV-1357 | The port answers how many pieces are really posted out (`GoodsDecision.posted`), and Production opens no more |
| REV-1358 | a) no defect is larger than the lot, compared at the submission; b) and c) named in notes §34 and §35 |

**Different from the expected fix of REV-1357:** the port keeps the decided quantity in `qty` and gives the posted one in a new field. Production compares the decided quantity in every call, so answering only the posted one would refuse every posting in several parts.

## 3. Material without a standard: DEC-156, PROVISIONAL (b)
**Default of the 2-hour rule (DEC-068); the card is unanswered since 2026-12-24 13:29 UTC. It is not an employer decision.**
- The inspector writes the result down (`written_result`, compulsory at the submission, only without a standard).
- The quality manager gives a reason for the release (`without_standard_reason`, only for RELEASE).
- The lot carries the mark "without standard" until an approved standard of its material is in force. The mark is derived by the database, not stored. A remnant has the mark of its parent.
- All other rules stay: recorded inspection, another person, critical defect, case, holds and quantity.
- Taking it back is one line in 0807 (notes §39).

## 4. Shipped quantity of a return (PHASE_09)
`returns.request_reinspection` takes `shipped_quantities`: release record id and pieces, fixed with the request and part of its content. A decision above it is refused per release record before anything is written, in the engine and in 0805.
**The list is compulsory for goods that were shipped, so PHASE_09 must send it from the merge on.** It is refused for a wrong receipt and a wrong grade. INTERIM: more counted than shipped is refused at the request, because such a return could never be decided.

## 5. Speed of the migrations
Django renders the models again for every separate operation. 0807 had 60 operations, now 10; 0804 had 28, now 24. The dumps of the schema before and after are identical (57169 lines, 0 different). No time limit was raised.

| Step | before | after |
|---|---|---|
| forward, whole chain | 161 s | 103 s |
| back over 0807 | 71 s | 7 s |
| back over 0804 - 0806 | 48 s | 21 - 29 s |
| back over 0800 - 0803 | 23 s | 18 - 26 s |
| back over 0700 - 0703 (**PHASE_07**, not changed) | 50 s | 40 - 48 s |
| back over 0051 - 0061 (PHASE_06, not changed) | not measured | 31 s |
| back over 0046 - 0050 (PHASE_05, not changed) | not measured | 24 s |
| back over 0039 - 0045 (PHASE_04, not changed) | not measured | 18 s |
| back over 0030 - 0038 (PHASE_03, not changed) | not measured | 28 s |
| the 5 migration tests of PHASE_08 | 644 s | 229 s |

**Per migration** (one run over the whole chain, `logs/speed/whole_chain.log`; migrations under 2 s in total are summed). "State before" is Django rebuilding the models up to that point, "the step" is the reverse itself:

| Migration | forward | backward: state before | backward: the step | operations |
|---|---|---|---|---|
| `0030_phase03_engineering_schema` | 6.5 s | 9.0 s | 7.8 s | 52 |
| `0037_phase03_integration` | 3.5 s | 4.3 s | 2.8 s | 22 |
| `0038_dec073_dxf_run_retry` | 1.7 s | 1.6 s | 1.0 s | 10 |
| `0039_phase04_schema` | 5.7 s | 6.9 s | 8.3 s | 29 |
| `0044_package_release_pins` | 1.8 s | 0.8 s | 1.2 s | 12 |
| `0046_phase05_schema` | 8.9 s | 11.4 s | 10.9 s | 39 |
| `0050_phase05_integration` | 1.4 s | 1.0 s | 0.4 s | 5 |
| `0051_phase06_schema` | 8.1 s | 14.7 s | 10.7 s | 30 |
| `0056_phase06_unlotted_opening` | 1.7 s | 1.6 s | 0.8 s | 7 |
| `0700_phase07_schema` | 17.7 s | 23.5 s | 24.0 s | 49 |
| `0800_phase08_quality_core` | 7.1 s | 6.8 s | 10.9 s | 19 |
| `0804_phase08_product_quality` | 11.9 s | 10.0 s | 10.9 s | 24 |
| `0807_phase08_incoming_inspection` | 3.7 s | 2.8 s | 3.5 s | 10 |

Others, together: 11.7 s

- The largest step left is **0700 of PHASE_07** (47.5 s back, a quarter of the whole way down to 0029). It has 49 operations, 45 of them tables, so there is nothing to fold as in 0807.
- **Why a single test still takes 150 to 280 s:** a migration test of PHASE_03 to 05 goes back through all later phases and forward again. That is about 198 s back from 0807 to 0029, and nearly all of it is Django rebuilding models, not the database. Ours (0800 - 0807) are about 49 s of it, before the change about 142 s. No single step is wrong any more; the chain is long, and each new phase makes it longer.
- Proposal, not built: the tests of PHASE_03 to 06 keep the database at their own head for the test (as the migration test of PHASE_07 does for its timing), or run in one database that goes back once. This belongs to those phases.
- Times come from a machine with other tests running; ranges are several measurements.

## 6. Edited files of other phases
| File | Reason |
|---|---|
| `warehouse/holds.py`, `ports.py`, `w6common.py` | the hold page decides on no inspection; the refusal carries its text; names of the new database rules |
| `production/ports.py`, `production/interfaces.py` | optional field `posted` and its limit (REV-1357). **To be told to PHASE_07** |
| `tests/test_phase06_engine_services.py`, `test_phase06_engine_races.py` | the inspection is decided before the hold page lifts the hold |
| `tests/test_phase07_interfaces.py` | one new test of the limit |

Not touched beyond the merge: `openapi-draft.yaml`, `CONTRACT_VERSION`, `ERROR_CODES.md`, `handoff/`, `control/`, the shared registers, every REVIEW file.

## 7. Results
"Merge" = the staged merge alone; "all" = with this step. Both on b1c741d4, a copy of the working tree. Logs: `logs/merge/` and `logs/`.

| Check | Result | Log |
|---|---|---|
| all: ruff, format, mypy (674 files), makemigrations --check, secret scan; in the working tree | clean, no changes, no finding | 01 |
| all: PHASE_08 without migrations, races and conservation; planned contract, table list, events | 483 passed | 03 |
| all: PHASE_08 races | 60 passed | 04 |
| all: migration tests of PHASE_08 | 5 passed | 05 |
| all: migration tests of PHASE_07, after the adaptation | 3 passed | 05b |
| all: conservation, 80 seeds | passed | 06 |
| all: PHASE_06 without migrations and privacy | 352 passed, 3 deselected by the project settings | 07 |
| all: mutation, 31 weakened rules | all 31 detected | 08 |
| all: PHASE_07 ports, held pieces, matrix | 56 passed | 09 |
| all: the other PHASE_07 tests without migrations | 927 passed | 10 |
| all: migrations back to 0703 and 0057 and forward | no difference in schema, roles, permissions, grants | 11 |
| all: `roles_check.sh` | 433 passed, 0 failed | 12 |
| merge: static checks | clean; secret scan was run on the working tree only | merge/01 |
| merge: ports | 141 passed | merge/02 |
| merge: matrices, table list, privacy, contracts, events, pure | 685 passed, **1 failed**: our matrix test and `hall_display` | merge/03 |
| merge: that file again | 23 passed, **1 failed**: a mistake in my first correction. Corrected; it passes in 03 | merge/03b |
| merge: other PHASE_08, other PHASE_07, PHASE_06 | 313, 739 and 133 passed | merge/04, 05, 06 |
| merge: migration tests of PHASE_07 and 08 | 7 passed, **1 failed**: our old additions to the PHASE_07 test. Removed; it passes in 05b | merge/07 |
| merge: migration tests of PHASE_03 to 06 | 28 passed (1 h 30 min) | merge/08_migrations |
| merge: frontend copy: typecheck, lint, vitest | clean, 302 passed | merge/08_frontend |

`test_decided_proposals_are_no_longer_pending`, red since the last merge, passes now.

## 8. Not run, not certain
- Not run: the full suite (DEC-083); end-to-end tests; the migration tests of PHASE_03 to 06 with this step (only on the merge; the chain itself was run in 11); the tests of PHASE_01 to 05 beyond contracts, privacy, table list and migrations.
- `logs/merge/` was run on copies while the two corrected tests were still wrong; both corrected tests were run with this step on top, not on the merge alone.
- No test shows that a quality manager without `quality.blocked_goods.hand_over` is refused in `decideReturnDisposition`; PHASE_07 tests the right on its own service.
- Whether PHASE_09's shipped number is net of earlier returns of the same shipment line is not known. Quality takes it as given.
- Lots carry the mark "without standard" only in the engine: no page shows it yet.
- The frontend was checked on the merge; this step changes no file of it.

## 9. Questions
1. Employer (DEC-156, still open): may a material without an approved standard be released as described in section 3?
2. Employer (REV-1351): when a count finds more of a released material than the book says, is it stopped until a new inspection? Proposal: yes.
3. Employer (REV-1354): may an inspector reject a lot that he inspected himself? Proposal and interim rule: no.
4. PHASE_09: is the shipped quantity net of earlier returns?
5. PHASE_07: does it accept `quality.blocked_goods.hand_over` for the quality manager as well, and the field `posted`?

## 10. Rollback
Migrate back to 0803 (refused while quality rows exist), then revert the commit.
