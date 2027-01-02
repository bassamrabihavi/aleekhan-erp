# PHASE_08 step 08.4d — review points of 08.4b and the employer answers of 2026-12-30 (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.4, fourth part
COMMIT SHA: a498dc5a
BRANCH/PR: claude/project-thread-30sdj2 (on aa222187)
STATUS: REV-1370 to 1373 are answered; no UI
LAST MIGRATION: unchanged, 0809. 0807 (comments) and 0808 (nine values of decision_id) changed in place
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

## 1. Review points
| Point | What was done |
|---|---|
| REV-1370 | A measurement, a defect and a file of a lot ask `qa.material_hold.read` too, before anything is read. The product inspector gets 403 on all six writes; his critical defect can no longer stop the material inspector. The probes of the review are the test. He can still read such an inspection |
| REV-1371 | Named as a gap with the owner entities in notes §44 and in the contract of `reverseQcDisposition` and `correctReleaseRecord`. One test goes the real way over HTTP: three quality roles get 403 on `POST /documents`, a document controller registers and uploads, then one reversal and one correction succeed with these files. The scan is the synthetic test scanner, called directly. **Nothing is granted** |
| REV-1372 | Tests for all five rules, `replaced_critical_defect_ids` first (lots and products, one record and the list) |
| REV-1373 | 0808 points to notes §42. DEC-143 stands only on the four permissions that it settles |

**The proposals carry DEC-068.** The older matrices give each permission a decision number, and a PROVISIONAL one when there was no answer. The nine proposed permissions have no number of their own, and the column accepts only `DEC-nnn` and no empty value. So they name DEC-068, the rule for a default without an answer, and code and notes say that it is no decision on the cell. When the eight cells get a number, a small migration writes it.

## 2. Employer answers
DEC-156 is APPROVED (b) everywhere in notes, contract, comments and tests. No user text named its state. DEC-163 (mockups of pages 24, 25, 50) is in the notes; the row for `docs/ui/MOCKUP_SIGNOFF.md` is in notes §52. DEC-162 is now the name of REV-1351 and stays PROVISIONAL.
The decision register in `control/` still says PROVISIONAL for DEC-156 on this branch; it belongs to the coordinator.

## 3. Tests
| Check | Result | Log |
|---|---|---|
| ruff, format, mypy, makemigrations, secret scan | clean | `logs/01_static.log` |
| API of PHASE_06 and 08, contracts, events | 311 passed | `logs/03_pytest_api.log` |
| engine, schema, lot races | 246 passed | `logs/04_pytest_engine.log` |
| matrices, schemas, migrations, services of PHASE_06 | 148 passed, **6 failed** | `logs/05_pytest_matrix.log` |
| matrices of PHASE_06 to 08, migrations of PHASE_07 and 08, API contract, after the fix | 64 passed | `logs/05b_pytest_matrix.log` |
| `ops/db/roles_check.sh` | 437 passed, 0 failed | `logs/07_roles_check.log` |
| mutation | 10 weakened rules, all detected (the last one again after the fix, 08b) | `logs/08_mutation.log`, `08b` |

**The six failures** had one cause: the test factory that seeds the matrix again after a flush wrote DEC-143 on every row, so it no longer agreed with the migration. `devtools/phase03_factories.py` now asks the matrix for the decision of each permission. All six passed afterwards. The first two runs of the table were before this fix; it changes only `decision_id` in test databases.
The full suite was not run (DEC-083).

## 4. To know
- A database that applied 0808 before keeps DEC-143 on the nine rows: create it anew.
- The material inspector can still inspect products (`quality.inspection.record` is one permission, notes §42).

## 5. Questions to the employer
1. May quality people upload the evidence of their own records (REV-1371)? Proposal of the review: yes, only for that record.
2. The eight cells of notes §42.
3. DEC-162 and REV-1354 are still open.
