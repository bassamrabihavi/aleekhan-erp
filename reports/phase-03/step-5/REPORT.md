# PHASE_03 step 03.5 — UI

Machine: work-windows. Commits `b467785..0b438ba` after `f670426` (IN_PROGRESS). Implementer: `aleekhan-implementer`; verification re-run by the orchestrator on `0b438ba` (fidelity and E2E on `e21f670`; `0b438ba` changes one backend test file only).

## Inputs
`handoff/03_PHASE_PLAN/PHASE_03.md` (03.5: pages 7–14 and 17 over the 03.4 API, Farsi RTL, responsive 1440/1180/768/390, honest states), approved mockups in `docs/ui/MOCKUP_SIGNOFF.md`, DEC-061 (≥95% fidelity, G-1 centring), DEC-062 + amendments (2026-12-08, 2026-12-15), DEC-063, DEC-064, DEC-067, 03.4 REVIEW (REV-0341..0343). Acceptance ENG-01..ENG-05.

## Scope delivered
- `deeeb5d`, `d2669f2`, `1bac164`, `81ae145`, `af523f3`, `1ea8c57`, `c634667`, `c6277b2`, `ddb1494`: pages **7** (DXF extraction), **8** (die bank and die codes), **9** (die record), **10** (fabrication/supply), **11** (cliche bank and conflicts), **12** (cliche record and approval), **13** (jigs), **14** (skiving), **17** (technical package; release locked «در دست ساخت — فاز ۴», DEC-063) over the 03.4 API (`src/api/phase03.ts`). Tablet/phone arrangements, keyboard reach, axe AA contrast, no endless loading when nothing is selected, later-phase data shown as unavailable.
  - Server bugs found by E2E and fixed: die list search 500 (mixed text types), DXF register links a style revision, approve-current guarded without style link.
- `4e2e5ef` REV-0341/0342/0343 (carried from 03.4).
- Fidelity harness for PHASE_03 (`b467785`, `e03be5d`), each orchestrator-reviewed and re-frozen (`2e730b5`, `c2d9afc`); `aab27fe` (structure-crop rule) reverted in `fa01219` because it matched more regions than authorised. Freeze check: 0 non-OK (`reports/phase-03/step-5/fidelity/FROZEN_SHA256.txt`).
- `9c0f802` employer decisions 2026-12-15 (DECISION_LOG): DEC-062 amendment and DEC-061 exception for page 08 at 390 px (UIP-005 in `control/UI_POLISH_BACKLOG.md`).
- `e21f670` DEC-062 amendment: migration **0036_dec062_engineering_read_rights** — `engineering_officer` and `engineering_approver` get read-only `platform.document.read` (cap S2, least privilege: engineering documents are S2) and `identity.product.read`; roles to matrix 3.1; reversible. E2E seed drops the extra roles (each user holds only its approved role). Matrix doc §10.
- `0b438ba` PHASE_02 privacy test allows exactly the 0036 in-scope grant (found by the orchestrator full run).

## Evidence — orchestrator re-run (`reports/phase-03/step-5/logs/orchestrator/`)
| Check | Result | Log |
|---|---|---|
| ruff check + format (302 files) | PASS | `ruff.log` |
| full backend pytest (private dir unset) | 4609 passed, 2 skipped (clamd 1, PHASE_02 golden 1), 0 failed | `pytest_full.log`, `pytest_full.xml` |
| first full run on `e21f670` | 1 failed (privacy grants test) → fixed in `0b438ba` | (superseded) |
| migration round trip incl. 0036 (up, zero, up, schema diff) | ROUNDTRIP OK, diff empty | `roundtrip.log`, `roundtrip/` |
| frontend lint, tsc (app + e2e config), vitest | PASS; vitest 112/112 | `frontend_checks.log` |
| E2E (fresh `test_` DB, msedge): ENG-01..05, pages 13/14/17, denied roles, keyboard + PHASE_00..02 suites | 40 passed; backend-down 1 passed | `e2e.log` |
| fidelity, `FIDELITY_ENFORCE=1`, 14 pages × 4 widths | 55/56 page-widths ≥95%; page 08 @390 = 90.0% (DEC-061 exception 2026-12-15); run exits 1 on that page by design | `fidelity.log`, `fidelity/BASELINE.md`, `fidelity/baseline.json`, `fidelity/shots/` |

Page minimums: 07 96.1, 08 90.0 (390 only; 97.0/96.8/95.9 at 1440/1180/768), 09 95.5, 10 95.6, 11 96.0, 12 95.4, 13 95.3, 14 95.5, 17 95.8; PHASE_02 pages 01/02/04/29/33 all ≥95.2.

## Not in this step
Die-code rule activation, extraction job runner, tracker/cliche import (03.6); confirm-fit picker; toolroom location CRUD.

## Risks / open
1. Page 08 @390 below 95% (accepted exception, UIP-005): re-measure and fix before the PHASE_03 Gate packet.
2. `platform.document.read` cap S2 for the engineering roles is the orchestrator's least-privilege reading; the decision text does not name a cap. S3 documents stay hidden from these roles.
3. UI polish items deferred to the polish phase (phone card paging, scroll caps, clamped leads, viewer refused on page 7).
4. Structure (SSIM) sub-scores are low on some hand-spec pages; totals still ≥95%.

## Rollback
`manage.py migrate platform_core 0035`, then revert `0b438ba..b467785` (UI and harness commits; decisions stay in the log).
