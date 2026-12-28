# PHASE_08 step 08.4c — merge of PHASE_07, files, standard, Persian texts, count that raises a released lot (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.4, third part
COMMIT SHA: PENDING (merge alone: 7c5baf5e, local, not pushed)
BRANCH/PR: claude/project-thread-30sdj2
STATUS: the four points of the brief are built; no UI
LAST MIGRATION: NEW, 0809_phase08_count_raises_released_lot (a trigger and two functions, no row). PHASE_09 must depend on it
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

## 1. The merge (7c5baf5e, a commit of its own)
`612dd5e9` exactly, not the newer tip of that branch. Head 0063, matrix 6.3, contract 0.22.0-draft.
- Kept from our side: `QcRelease.state`, `receivable_qty` and the two checks in `apply_fg_receipt`. Our `goods_decision` already answers one row per outcome and source batch.
- **Nothing had to move in 0800, 0803 and 0808.** 0062 gives 6.3 only to `production_manager` and `planning_manager`, and 0703 takes both to 7.0. 0703 is still the last migration of PHASE_07.
- Beyond the conflicts only the pinned head in tests changed (`test_phase04_dec011.py`).

## 2. What was built on top
| Point | Result |
|---|---|
| Files | Release records, product holds and reversals: list and download, 6 read operations (107 of 110 routed). Who may read the record opens its files and no other |
| Inspection without a standard | **Refused** (400 `REQUIRED` at `spec_revision_id`) while the customer has one in force, for products and returns. The lot side lets the system name it, because a material has one standard. Here that would answer DEC-019 Q5 (which revision a running order uses), which is open. Without a standard in force it starts as before |
| Persian texts | `frontend/src/lib/labels08.ts`: all 92 reasons and `LOT_INSPECTION_REQUIRED`. `errorLabels.ts` asks it last; a test proves that no text of an earlier phase changes |
| REV-1351 | see section 3 |

## 3. REV-1351: PROVISIONAL (a) by DEC-068, not an employer decision
An approved count that adds quantity to a RELEASED lot puts the whole lot on hold in the same transaction and suspends its reservations. Only a new inspection that is decided frees it, and the approver of the count cannot lift the hold. A count that lowers or confirms changes nothing. Pieces found at one place and missing at another of the same lot are no surplus.
- The rule is one database function (0809). The warehouse asks for it through the port; a deferred trigger refuses every other writer.
- `warehouse/postings.py` got one line in `approve_count` and one in the opening count, which posts differences on released lots as well. The change for PHASE_06 is described in notes §47.
- **A lot that never was in quarantine and was never inspected is not held** (INTERIM rule 7): it has no earlier inspection that the surplus could go past, and rule 7 would let the hold be lifted at once. After its first inspection it follows the rule.
- To take it back: reverse 0809 and let `HoldGuard.raised_by_count` answer nothing. Lots on hold by then stay on hold.

## 4. Tests
| Check | Result | Log |
|---|---|---|
| merge alone: schemas, matrices, interfaces | 460 passed | `logs/merge_01_schemas.log` |
| merge alone: API and contracts | 1393 passed | `logs/merge_02_api_contracts.log` |
| merge alone: PHASE_08, services of PHASE_06 | 319 passed | `logs/merge_03_phase08.log` |
| merge alone: migrations | 55 passed, 1 failed (pinned head); after the fix that file 20 passed | `logs/merge_04`, `merge_05` |
| ruff, format, mypy, makemigrations, secret scan | clean | `logs/01_static.log` |
| frontend: typecheck, lint, tests | 351 passed | `logs/02_frontend.log` |
| API, contracts, events | 1456 passed | `logs/03_pytest_api.log` |
| PHASE_08 | 393 passed, 1 failed; after the fix 82 passed | `logs/04`, `04b` |
| races of PHASE_08 and PHASE_06 | 75 passed | `logs/05_pytest_races.log` |
| PHASE_06: services, schema, API | 202 passed, 1 failed; repeated, passed | `logs/06`, `07b` |
| PHASE_06: reads, integration, operations, privacy, races | 70 passed | `logs/12_pytest_phase06_other.log` |
| matrices, seeded roles, schemas | 154 passed, 1 failed; after the fix 40 passed (with the API flows of PHASE_06) | `logs/07`, `07b` |
| migrations of PHASE_03 to 08 | 56 passed | `logs/08_pytest_migrations.log` |
| back to 0703 and 0057 and forward | no difference | `logs/09_migrate_roundtrip.log` |
| `ops/db/roles_check.sh` | 437 passed, 0 failed | `logs/10_roles_check.log` |
| conservation, 80 seeds | passed | `logs/11_conservation.log` |
| mutation | 15 weakened rules, all detected | `logs/13_mutation.log` |

**The three failures of the working tree:**
- `test_reads_scope_and_paging`: a real error of this step. A decision has no `created_at`, so the internal list of decisions could not be sorted. Corrected in `quality/services/reads.py`.
- `test_the_reverse_of_v81_...`: the test compared the schema with that of the head, which now has 0809. It compares with 0808 now.
- `test_rahkaran_import_snapshot_...` (PHASE_06): chance. It looks for "1234" anywhere in the answer, and this time a random id contained it. Not changed; PHASE_06 should look at the values instead.

The full suite was not run (DEC-083).

## 5. Gaps
- A remnant is a lot of its own and never was in quarantine: a surplus on it is free although its parent was inspected.
- A released lot also grows when a lowering adjustment is reversed or when production returns material. The card speaks of counts only, so nothing holds it then.
- The compulsory standard is a rule of the service, not of the database.
- No route tells a page which standard is in force (`getEffectiveQualitySpec`, not in this round).
- The commercial manager reads release records (proposal 5 of notes §42), so he can open the evidence of a withdrawal or correction as well.

## 6. Questions
1. Employer: REV-1351, card of 2026-12-25 01:32 UTC. If (a) stays: do a reversal, a return from production and a remnant follow the same rule?
2. Unchanged: the eight proposed cells of notes §42, DEC-156, REV-1354.
