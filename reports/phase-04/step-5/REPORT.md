# PHASE_04 step 04.5 — UI

```
PROJECT: Aleekhan
PHASE: PHASE_04
STEP: 04.5
COMMIT SHA: 664b273 (3085eb0 pages + 664b273 E2E fixes)
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE
TIME OF REPORT (UTC): 2026-12-17T21:05Z
IMPLEMENTER: Claude Code (aleekhan-implementer subagent); verification by the orchestrator
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set
```

## 1. Purpose & acceptance IDs
Pages 5 / 6 (production sheet), 15 (BOM), 16 (OPC + time study), materials, and page 17 release with pinned
revisions. Cases in UI: BOM-01 / BOM-02, OPC-01 (cycle refusal shown), TIME-01 (no approved standard shown, never 0),
TIME-02 (four durations), 05_06 QA / 13_20 QA 15–16 UI parts, Security (denied roles, SoD hides approve for the maker).

## 2. Actual changes
- New pages `BomPage`, `OpcPage`, `TimeStudyPage`, `MaterialsPage`, `ProductionSheetPage`; api / queries / labels for
  PHASE_04; routes `#/engineering/{bom,opc,time-studies,materials,production-sheets}`; nav gated by permissions.
- Page 17: DEC-075 rule set replaces the old lock text; real release (If-Match + MFA); pinned BOM / OPC shown.
- Closed actions show their reason, never a fake success: standard approve / publish and policy approve (DEC-011
  «برگه روش مطالعه زمان امضا نشده»), template approve (DEC-010), waste-rule approve and import apply (DEC-031); sheet PDF
  disabled with the message that no PDF exists (REV-0443).
- E2E fixes (664b273), real UI bugs: wide tables hidden on phones (now scroll), dialog Escape after a refused submit,
  resource-class list used page_size 200 (refused; now pages through), chip contrast 4.49 → passing, sheet header
  overflow at 390, sheet totals showed an id instead of the material.

## 3. Verification (DEC-083: related tests per step)
- `logs/e2e_run/09_e2e.log`: e2e stage **47 passed** (40 existing + 7 phase04) + backend-down 1 passed, 0 HTTP 500.
- vitest 12 files / **140 passed**, lint, typecheck, build exit 0 (`logs/fix_*.log`); 3 earlier vitest runs green
  (`impl_vitest_*.log`).
- Screenshots: 40 (`screenshots/phase04-*`, 10 views × 1440 / 1180 / 768 / 390); `shots4` fails if a page is wider than
  the viewport; axe checks in every phase04 test.

## 4. Open
- No DEC-061 fidelity specs for pages 5 / 6 / 15 / 16 yet.
- BOM node edit / OPC operation edit, people picker for observers, attribute pickers on lines: not built.
- Sheet PDF (REV-0443), production line «نامشخص» (PHASE_05).
- Main JS bundle 925 kB (build warning).

## 5. Rollback
Frontend only; revert 664b273 and 3085eb0.
