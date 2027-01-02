# PHASE_08 step 08.5a — page 24, quality of materials and quarantine (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.5, first page
COMMIT SHA: f84afcce
BRANCH/PR: claude/project-thread-30sdj2 (on f03f7f93; a first state was saved as a67990c7)
STATUS: page 24 complete on the real API
LAST MIGRATION: unchanged, 0809
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

## 1. What the page does
It is the page of PHASE_06, extended, on the mockup that the employer approved (DEC-163).
- The inspector chooses a lot that waits, starts its inspection, records values against the standard, corrects them, records defects, attaches files and sends it.
- The quality manager decides with MFA: release, keep on hold, reject. After a critical defect he must choose an open case, and he sees every critical entry that was replaced.
- A material without a standard needs the written result and the reason; its lot carries «بدون استاندارد».
- Refusals are in Persian. What a role may not do is a disabled button with the reason. Lists without data say so; a figure that could not be read is "—".

## 2. Fidelity
| Width | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| Score (threshold 95) | 96.2 % | 95.7 % | 96.2 % | 95.3 % |

`FIDELITY_ENFORCE=1` passes, no exception was added. The spec was extended only with labels of the mockup; its boxes are unchanged. **The margin at 390 is small.** With other synthetic texts it moved by about 0.05 points between runs.

## 3. Tests
| Check | Result | Log |
|---|---|---|
| tsc, eslint, build | clean | `logs/01_unit.log` |
| related unit tests (20 new ones for this page) | 131 passed | `logs/01_unit.log` |
| Playwright, real stack, `--trace off`: page 24 (4 tests) and PHASE_06 (12) | 16 passed; axe without findings | `logs/02_e2e.log` |
| Fidelity, enforced | passed | `logs/03_fidelity.log`, `fidelity/` |

Screenshots at the four widths: `screenshots/phase08-{materials,inspection,decision}-*.png`. The installed browser is build 1243; this Playwright asks for 1248, so it ran through links to the installed one.
The first browser runs failed and led to one correction in the page: after a saved value the form cleared itself only when the list had been read again, and could wipe what was typed in between.
**A test of PHASE_06 was already broken:** QA-01 fails on c077b910 too and hid the seven tests behind it. Corrected (a reload).
The full suite was not run (DEC-083).

## 4. Gaps, all said openly on the page (notes §55)
- Supplier: no receipt has one (DEC-104).
- The four cards A+ to C of the mockup show lots per quality status, because the list of material grades is open (DEC-019 Q2).
- The mark and the last inspection are not in the lot read. The page joins them (limit 5000 inspections; a remnant shows its parent's mark only when both are on the same page of the table).
- Page 50 is not built; a small form opens the case.
- The snapshot box of PHASE_06 stays although the mockup has none.

## 5. Questions to the employer
1. May quality people see names of materials (`material.master.read`) and the freshness of the stock (`warehouse.snapshot.read`)? Today they see a short id. Nothing was granted.
2. Who uploads the photos of an inspection is still open (08.4d, question 1).
