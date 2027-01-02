# PHASE_08 step 08.5e — review points of pages 24 and 25, names for the quality roles (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.5, corrections after reports/phase-08/step-5b/REVIEW.md
COMMIT SHA: 56c992fe (working tree on aabe6ab1)
STATUS: REV-1410 to REV-1415 corrected; two grant blocks; gaps in section 5
LAST MIGRATION: 0811_phase08_matrix_v82 (new); 0810 changed in place: create every database anew
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

## 1. Review points
| Point | Correction | Regression test |
|---|---|---|
| REV-1410 (P1) | after the lock, a count skips a lot that is no longer released | both id orders, one hold each, by service and by HTTP approval |
| REV-1411 (P2) | a list that is unread or longer than 5000 says so; no "nothing there", no count, no start. Same fault found and corrected on pages 24 and 50 | failed read: row, cycle, check, dialogs on all three pages |
| REV-1412 | an upload asks the same question as the decision | critical defect in another inspection; returned goods |
| REV-1413 | a remnant of a remnant that missed the stop starts in quarantine; text on deadlocks corrected | rows written directly |
| REV-1414 | page 25 compares with the grade ordered **now**, and says why a decision is closed | both |
| REV-1415 | Persian words, Persian file chooser on three pages, more margin where possible | page 24 has no English word of the list |

Each of the rules of REV-1410, 1412 and 1413 was switched off once: its test failed each time (`04_weakened_rules.log`).

For a lot the upload is slightly stricter than the decision: who found a critical defect in another inspection of the lot may still reject or keep it, but brings no file for that.

## 2. Rights (0811, two separate blocks; notes §68)
| Block | Given | State |
|---|---|---|
| `material_names` | material master, read: material inspector, product inspector, quality manager | PROVISIONAL, DEC number follows |
| `instruments` | measuring instruments, read: product inspector | **employer card open: confirm or delete the line `instruments` and its tests** |

- **Not given:** snapshot, batch and serial read. They open all movements in Rahkaran, the production boards, or customer and order.
- **Freshness of stock** needs no right: pages take it from the availability read, which the material inspector and the manager have.
- **Proposal:** serial number and batch number as two fields of the submission read. Until then the product inspector sees short ids.
- Side effect: the three roles see the menu entry "materials and units".

## 3. Who worked on a case
`contained_by`, `contained_at`, `investigated_by`, `investigated_at` are in the case read and in the planned contract. Page 50 warns that person beforehand. Who only **edited** a case is still known to the server alone.

## 4. Fidelity (enforced, no exception) and words
| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 24 | 96.1 % | 95.8 % | 96.0 % | 95.1 % |
| 25 | 95.8 % | 95.2 % | 96.6 % | 95.6 % |
| 49 | 97.7 % | 95.3 % | 96.0 % | 95.6 % |
| 50 | 97.4 % | 95.3 % | 98.1 % | 98.8 % |

- **The margin asked for was hardly gained.** Page 25 at 1180 went from 95.1 to 95.2 %, page 24 at 390 **fell** from 95.4 to 95.1 %, because names and Persian words replaced text of the mockup. The grade cards of page 25 are as narrow as in the mockup, and the measure does not count them; widening them would move away from the mockup.
- **English words that stay** because the mockup has them: "Traceability" on page 25 (95.0 % without it), "QC" in two labels there, and on page 50 "NCR", "CAPA", "(Containment)", "(Critical)", "(Major)", "(Minor)", "(Deviation)", "(Deviation Permit)".

## 5. Checks
| Check | Result | Log |
|---|---|---|
| ruff, format, mypy, `makemigrations --check`, secret scan (history not scanned) | clean, 0 findings | `01_static.log` |
| Backend, related files | see below | `02_…`, `03_backend_reruns.log` |
| Migration round trip to 0703 and 0057 | 0 lines of difference, schema and matrix | `05_migrate_roundtrip.log` |
| `roles_check.sh` | 441 passed, 0 failed | `06_roles_check.log` |
| tsc, eslint, build, all unit tests | clean, 484 passed | `07_frontend.log` |
| Playwright pages 24, 25, 50, real stack | 15 passed | `08_playwright.log` |
| Playwright PHASE_06 | 12 passed | `08_playwright.log` |

**Backend:** nine tests failed in the first runs. One was a new test that was wrong; seven pinned the former rights or the former last migration; one (product engine) had been red since 08.5c, because the upload operations were missing in its list. All nine passed when repeated. No product code was changed for them. Afterwards mypy asked for three small corrections, two of them in `uploads.py`; the tests of uploads, remnants and events were run again (45 passed).

**Browser:** two tests failed in the first run. One found a row by a text that the material name now repeats; the other depended on the order of the files. Both tests were corrected.

The headers of four logs in `02_backend_first_runs.log` may say "08.5c working tree on 003fc4c9": the label was old, the tree was this one.

Not run: full suite (DEC-083), the other pages of the fidelity set, a real virus scanner.

## 6. Questions to the employer
1. May the product inspector read the measuring instruments? Proposal: yes. Without it he cannot send an inspection whose standard asks for one.
2. May he see serial and batch numbers, as two fields without customer or order? Proposal: yes.
3. Open from before: N8-8, DEC-162, names of colleagues for an action (08.5d).
