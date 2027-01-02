# PHASE_08 step 08.5b — page 25, final quality control and grading (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.5, second page
COMMIT SHA: PENDING (not committed, on top of the local commit of 08.5c)
STATUS: page 25 complete on the real API, with the gaps of section 4
LAST MIGRATION: unchanged, 0810. No backend change
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

## 1. What the page does (`/qa/products`)
- **Inspector:** sees the batches that wait, starts an inspection with the standard he names, records values, defects and files, proposes how many pieces have which grade, and sends it.
- **Quality manager (MFA):** splits the counted pieces into good with a grade per part, rework, held and scrap. He can take the whole decision back with a file.
- **Grades:** the required grade stands beside the actual one. A lower grade is marked «پایین‌تر از سفارش» and goes only with an approved permit.
- **Critical defect:** nothing of that inspection is released, and a case is compulsory, also after a critical defect in an earlier inspection of the same submission.
- **Afterwards:** release records, product holds (another person lifts them), withdrawal, correction, returned goods, blocked goods.
- **Files:** each person uploads his own (DEC-169).

The inspection itself is shared with page 24 (`qualityInspection.tsx`, `evidenceUpload.tsx`). The points of the review of page 24 were applied here too: plain texts, no number when a part cannot be read, serial numbers in every row.

## 2. Fidelity (enforced, no exception)
| Width | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| Score (threshold 95) | 95.6 % | 95.1 % | 96.4 % | 95.5 % |

Spec from the approved mockup (DEC-163), texts of tables and cards centred (G-1). **The margin at 1180 is small.** The sections "releases and holds" and "returned goods" are not in the mockup and stand below it. At 1440 and 1180 the four grade cards do not count as cards, because those of the mockup are smaller than the harness counts.

## 3. Tests
| Check | Result | Log |
|---|---|---|
| tsc, eslint, build, all unit tests | clean, 417 passed | `01_frontend.log` |
| Playwright pages 24 and 25, real stack, `--trace off` | 10 passed, 1 with the backend stopped; axe without findings | `02_playwright.log` |
| Fidelity pages 24, 25, 49 | passed | `03_fidelity.log` |
| Backend | see 08.5c; nothing changed since | |

Screenshots at four widths in `screenshots/`. The full backend suite was not run (DEC-083).

## 4. Gaps, all said on the page (notes §59)
- **An inspector of products cannot send an inspection whose standard requires a measuring instrument**, because he may not read the instruments (`maintenance.instrument.read`).
- He sees a short id instead of the numbers of batch and serial (`production.batch.read`).
- Rework and scrap of returned goods, and the end of a decision on blocked goods, are refused until PHASE_09 is connected.
- No page yet to request and approve a deviation permit, and page 50 is not built.
- The list of standards shows those of all customers, because a submission does not name its customer.

## 5. Questions to the employer
1. May the inspector of products read measuring instruments, and the numbers of batch and serial? Proposal: yes, read only. Nothing was granted.
