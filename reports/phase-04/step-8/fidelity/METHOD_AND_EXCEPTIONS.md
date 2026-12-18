# 04.8 - DEC-061 fidelity of the 18 measured pages: method, reproducibility, final runs and exception candidates

Rework 1 of 04.8 (REV-0481 / REV-0482 / REV-0486). Machine cloud-vm (Linux), node v24.22.3 (`/opt/node24`),
Playwright 1.64.1 with bundled Chromium 158.0.8127.88 (`PLAYWRIGHT_BROWSERS_PATH=/tmp/pwb`), PostgreSQL 16.15, a real
`frontend/node_modules` directory (not a symlink), one throw-away database per run (dropped by the harness).

**Measured tree.** Commit `7df109b` plus the REV-0481 harness change (`frontend/e2e/fidelity/fidelity.spec.ts`,
`score.ts`, `score.vitest.ts`, `README.md`; no app code, no score weight, no threshold changed). The frontend git tree
id of the measured working tree is `bebaad01d1cedca5d96f2b63066503ad16727519`; the backend tree is the one of `7df109b`
(`25bc6646…`). After the orchestrator commits the harness change, `git rev-parse <commit>:frontend` must give
`bebaad01…`; the run logs print both ids and the `git status` of the tree. `BASELINE.md` therefore says
`Working tree: modified (… the four harness files …)` and `Commit 7df109b27ebd`.

Files:
- `run1/`, `run2/`: two consecutive 18-page runs (`BASELINE.md`, `baseline.json`, `fidelity-runN.log` with the
  environment header). `BASELINE.md` / `baseline.json` / `shots/` in this folder are run1.
- `../logs/fidelity_investigation/` (with `INDEX.txt`): the runs that found the drift.
- `../logs/fidelity_compare_519913d/` (with `INDEX.txt`): pages 08 / 33 on the PHASE_03 Gate code.
- Superseded: `../logs/fix-fidelity-all18.log` (the earlier baseline, measured on `715eb72` + uncommitted work with the
  transition race below; kept as history only).

## Why earlier numbers did not reproduce (REV-0481) - cause found

1. **Layout transition (real nondeterminism in the harness).** The app shell animates its content padding
   (`.shell--nav .app`, 230 ms) when the width class changes. The harness changes the viewport (1440 -> 1180 -> 768 ->
   390) and could measure the region boxes inside that transition. Two runs of the same tree gave page 29 @390 = 93.5 %
   and 97.6 %; the screenshots of both runs were byte-identical, only the layout IoU differed (investigation runs a / b).
   Fix: the built page is scored with `prefers-reduced-motion: reduce` (the app's own switch in `tokens.css`, all
   durations 0), and every width waits until the content box and the page size are equal in two samples 100 ms apart.
   With the fix, runs c / d and run1 / run2 agree to within 0.22 points (residual: dynamic content of pages 05 / 06 in
   the structure crops).
2. **Brand font not loaded (environment).** With `frontend/node_modules` as a symlink to another checkout (a git
   worktree sharing packages), Vite answers the Vazirmatn file with 403 ("outside of Vite serving allow list") and the
   page silently falls back to a system font. Pages 05 / 06 @768 then score 83.3 / 80.3 instead of 92.4 / 92.5 (run e)
   - the same values as the reviewer's runs (83.1 / 80.4). Fix: the harness now fails the run with «Vazirmatn font not
   loaded» (run f) instead of scoring a page in the wrong font.

The mockup side was not affected (its specs are stored; its structure crops were identical in every run).

## Method (unchanged scoring; `frontend/e2e/fidelity/README.md`)

- Score per page per width = 0.30 presence + 0.25 layout (IoU >= 0.5) + 0.20 form checks + 0.10 structure
  (blurred SSIM) + 0.15 style; extra sections above / between mockup regions cost 5 % each. Threshold 95 % at
  1440 / 1180 / 768 / 390 (`THRESHOLD`, unchanged, never loosened).
- Pages 5 / 6: specs extracted from `05_06_prd_listgh/production_sheet.html` (sha256-pinned); page 6 is the same file
  after a click on its listGH tab. Pages 15 / 16: hand specs from the 13_20 contact sheet, as pages 13 / 14 / 17.
- Data: the fidelity seed only (synthetic, labelled SYN).

## Final scores (run1 / run2; one number = equal in both)

| Page | 1440 | 1180 | 768 | 390 | min | >= 95 % everywhere? |
|---|---|---|---|---|---|---|
| 01 | 95.9 | 95.7 | 95.8 | 95.7 | 95.7 | yes |
| 02 | 96.2 | 96.0 | 95.7 | 95.8 / 95.9 | 95.7 | yes |
| 04 | 96.6 | 96.7 | 95.1 | 95.9 | 95.1 | yes |
| 29 | 98.2 | 98.4 | 97.9 | 97.6 | 97.6 | yes |
| 33 | 98.0 | 95.7 | 98.8 | 98.2 | 95.7 | yes |
| 07 | 97.7 | 97.2 | 97.5 | 96.1 | 96.1 | yes |
| 08 | 96.8 | 96.8 | 96.1 / 96.2 | **87.7** | 87.7 | no |
| 09 | 96.1 | 95.7 | 96.3 | 95.4 | 95.4 | yes |
| 10 | 96.2 | 96.5 / 96.4 | 96.3 | **94.8** | 94.8 | no |
| 11 | 97.2 | 97.0 | 96.9 | 96.9 | 96.9 | yes |
| 12 | 96.8 | 96.6 | 96.3 | **94.8** | 94.8 | no |
| 13 | 95.9 | 95.4 | 95.6 | 95.4 | 95.4 | yes |
| 14 | 96.8 | 96.2 | 95.8 | 95.4 | 95.4 | yes |
| 17 | 97.2 | 96.7 | 95.7 | 96.3 | 95.7 | yes |
| 05 PRD.Form | **93.7** | **91.5** | **92.4** | **91.1 / 91.3** | 91.1 | no |
| 06 listGH | **94.1 / 94.2** | **91.1 / 91.2** | **92.5** | **81.0** | 81.0 | no |
| 15 BOM editor | 96.8 | **94.8** | 95.8 / 95.7 | 95.8 | 94.8 | no (1180 only) |
| 16 OPC | **93.6** | **93.6** | **94.6** | **93.7** | 93.6 | no |

Every page x width below 95 % (16 cells, 7 pages), with what the scorer reports (run1):

| Cell | Score | What is missing / misplaced |
|---|---|---|
| 05 @1440 / 1180 / 768 / 390 | 93.7 / 91.5 / 92.4 / 91.1 | presence 0.90-0.91 (snapshot fields, item 2); shell `topbar-date` (1440, 1180) and `topbar-user` (1180, 768, 390) misplaced |
| 06 @1440 / 1180 / 768 / 390 | 94.1 / 91.1 / 92.5 / 81.0 | presence 0.92-0.94 (item 2); shell top bar as page 05; at 390 `cut-head` misplaced and structure 0 (item 3) |
| 16 @1440 / 1180 / 768 / 390 | 93.6 / 93.6 / 94.6 / 93.7 | presence 0.97 (item 4); `topbar-date` misplaced (1440, 1180); `tasks` misplaced (390); structure 0.55-0.63 |
| 15 @1180 | 94.8 | only the shell `topbar-date` misplaced (item 1) |
| 08 @390 | 87.7 | `responsibilities` misplaced; structure 0 (UIP-005: the phone mockup is the desktop table overflowing the phone) |
| 10 @390, 12 @390 | 94.8, 94.8 | structure sub-score 0.48 only; everything else 100 % (REV-0382: Edge re-measure on Aio-Prog) |

## PHASE_03 pages compared with the PHASE_03 Gate (REV-0482)

Same environment as run1 / run2, a throw-away clone of `519913d` (PHASE_03 Gate code, its own harness and seed):

| Run on 519913d | 08 @390 | 33 @390 |
|---|---|---|
| harness unchanged, run 1 / run 2 | 90.0 / 87.7 | 98.2 / 98.2 |
| + reduced motion only, run 1 / run 2 | 90.0 / 90.0 | 98.2 / 98.2 |
| + reduced motion + one extra approved die in the seed (what the PHASE_04 seed adds) | 87.7 | - |

- The PHASE_03 Gate values (08 @390 90.0, 33 @390 98.2) reproduce on the PHASE_03 code in this environment; without
  the fix page 08 alternated between 90.0 and 87.7 (the transition race).
- Page 08 @390 on `7df109b` is 87.7 because the PHASE_04 part of the fidelity seed creates one more approved die
  (`f3.approved_die`, for the released package): one more row in the die list moves `coding-steps` / `responsibilities`
  down (`responsibilities` IoU 0.69 -> 0.48, below 0.5). The page code is unchanged. This is a measured cause, not a
  reading: `../logs/fidelity_compare_519913d/p3die.log` and `p3die-harness-patch.diff`.
- Page 33 @390 is 98.2 on both commits; the earlier 95.7 (and the reviewer's 93.2) were the transition race.

## Exception candidates (not decided - employer card pending, GATE_PACKET_FA.md §4-د)

1. **Shared shell top bar** (05, 06, 15, 16): the built top bar has its date chip / user in other places than the 05_06
   and 13_20 catalogue top bars. Changing the shared shell would move every other page. Page 15 @1180 misses only this.
2. **Data the DEC-079 sheet snapshot does not hold** (05, 06): print header «برند», «نماینده مشتری», «کد پروژه
   راهکاران», «نوع محصول»; order card «شماره پیوست», «کد استایل مشتری», «شماره قرارداد», «فصل سفارش», «دسته‌بندی»,
   «وضعیت WBS02»; review «متریال‌های نمونه»; listGH columns «توضیحات تیغه», «لیست قطعات آستر», «جنس آستر»,
   «توضیحات». Showing them needs new fields (a business decision); they are not invented.
3. **Page 06 @390, structure 0**: the mockup listGH table has an inline `min-width:1200px`, so no mockup region falls
   inside the captured phone viewport and every structure crop is missing (scored 0, never a free pass).
4. **Page 16**: filter «شناسه محصول / سریال» (an OPC belongs to a style revision) and the column «وضعیت» (operations have
   no own status) do not exist in the data model.
5. **Page 08 @390**: the accepted UIP-005 exception (90.0) no longer covers the measured 87.7 (cause above).
6. **Pages 10 / 12 @390**: 94.8, as at the PHASE_03 Gate (REV-0382 open).

Backlog entries (`control/UI_POLISH_BACKLOG.md`), all "PROPOSED exception, pending employer card" unless accepted:
UIP-005 (08, accepted at 90.0; update to 87.7 proposed), UIP-008 (05), UIP-009 (06), UIP-010 (16), UIP-011 (15 @1180),
UIP-012 (10 @390), UIP-013 (12 @390).
