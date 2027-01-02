# PHASE_08 step 08.5c — own files, remnants that stop with their lot, review points of page 24 (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.5 (review points of 08.5a and 08.4f, DEC-169, DEC-170)
COMMIT SHA: 8abfa958
BRANCH/PR: claude/project-thread-30sdj2, on 003fc4c9; local, not pushed
STATUS: complete
LAST MIGRATION: 0810_phase08_remnants_stop_with_the_lot (new); 0807 and 0808 changed in place: create every database anew
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

Page 25 is not part of this commit. Its files were in the working tree while the tests ran.

## 1. Review points (notes §63)
| Point | Result |
|---|---|
| REV-1400 | No DEC number, permission or machine word in a text, tooltip or label of page 24. A test renders the page for inspector, manager, warehouse reader, a reader of holds only and a person without rights, with its dialogs. It found one more: `SAME_AS_OF` |
| REV-1401 | The server names the cause of a refused release or rejection as the second entry of `errors` at `hold` (16 causes, in the contract). The page says it in Persian, and a refused rejection has its own sentence |
| REV-1402 | The lot read has `without_standard`. Pages 24 and 49 show the mark to everybody who sees the lot; table and dialog use this one source |
| REV-1403 | The count holds open holds and waiting inspections only, 0 when nothing is open. A part that cannot be read makes "—" with a sentence. Holds name their lot |
| REV-1404 | The case is asked for after a critical defect in any inspection since the last release |
| REV-1405 | The subtitle is shorter and whole at every width. **The margin at 390 stays small:** 95.5 % in the run of this report, 95.3 % in a later one (before: 95.2 to 95.3) |
| REV-1406 | DEC-166 in the report of 08.4f and in notes §57; the text of `BLOCKED_GOODS_QUANTITY_EXCEEDED` corrected |

## 2. DEC-169, own files (notes §61)
- One new right, `quality.evidence.upload`, for the two inspectors and the quality manager. It stands in the matrix 8.1, by changing **0808 in place**. No document right was given.
- Six operations on the existing `/files` paths. The file goes through the existing document service: same limits, encryption, virus scan and audit.
- Who works on a record brings files while it is written; who may decide brings them while the decision is open. Somebody else's record: 403 or 404. A decided record: 409.
- Until the scan is over only the uploader sees the file, and nobody can open or use it. Used on page 24 here, and on page 25.

## 3. DEC-170, remnants (notes §62, with the change for PHASE_06)
- A lot that is held or rejected stops all its free remnants in the store in the same transaction, **at any depth**, each with its own hold. Reservations are suspended. Service and database refuse the same, each tested alone.
- **A piece that returns after the stop starts in quarantine.** A reversal that would bring stock back to a free, empty remnant is refused.
- **A second quality manager is needed to free the remnants**, because who stopped the lot applied their holds too (DEC-143).
- Lots that were stopped before 0810 are left as they are.

## 4. Tests
| Check | Result | Log |
|---|---|---|
| ruff, format, mypy, `makemigrations --check`, secret scan | clean | `01_static.log` |
| tsc, eslint, all unit tests | clean, 411 passed (page 25 included), run again after clearing a stale test cache that had hidden five files from the text check | `02_frontend.log` |
| uploads, contract, matrix, migrations | 121 passed, 1 failed: a wrong count in the matrix test. Corrected; that file then 28 passed | `03_*.log`, `03b_*.log` |
| lots, remnants, counts, PHASE_06 engine and contract | 262 passed | `04_*.log` |
| API of PHASE_08, store port, races | 73 passed | `05_*.log` |
| PHASE_06 reads, flows, matrix, migrations, races; documents; events | 119 passed, 1 skipped (no ClamAV), 1 failed: the golden file had the old last migration. Corrected; that file then 17 passed | `06_*.log`, `06b_*.log` |
| product schema, engine services, PHASE_06 privacy, integration, operations | 160 passed | `07_*.log` |
| Migration round trip to 0703 and 0057 | 0 lines of difference | `08_*.log` |
| `roles_check.sh`, one check added | 438 passed | `09_*.log` |
| Five weakened rules | all detected | `10_mutation.log` |
| Playwright PHASE_06, page 24, page 25 | 22 passed, 1 with the backend stopped | `11_playwright.log` |
| Fidelity page 24, enforced | 96.1 / 95.7 / 96.2 / 95.5 % at 1440 / 1180 / 768 / 390 | `12_fidelity.log`, `fidelity/` |

The committed state alone, without page 25, was checked in a copy: tsc and eslint clean, 392 passed. Browser and fidelity ran with page 25 in the tree.
One fault was found and corrected on the way: 0810 refused a transaction in which a hold came and ended again before a remnant was cut.
The full suite was not run (DEC-083). In the browser tests the named test double scans the files; the real scanner was not run.

## 5. Open
- **DEC numbers are still shown on the other pages of PHASE_06** (for example page 49). Proposal: clean them with the same test.
- If a count raises a lot and its remnant at the same moment as somebody holds the lot, PostgreSQL may end one of the two; it is then repeated. Not tested.
- Files of a case and of a permit can be uploaded through the API; their pages (50, permits) do not exist yet.
- DEC-162 stays PROVISIONAL.
