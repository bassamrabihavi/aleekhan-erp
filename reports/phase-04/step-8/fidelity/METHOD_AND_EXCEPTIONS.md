# 04.8 REV-0452 - DEC-061 fidelity of PHASE_04 pages 5, 6, 15, 16: method, final run and exception candidates

Machine: cloud-vm (Linux, bundled Chromium 158.0.8127.88, PostgreSQL 16.15). Final run 2026-12-18 ~00:13-00:19 UTC,
all 18 built pages in one `npm run fidelity` (`../logs/fix-fidelity-all18.log`, `rc=0`). The `commit` field of
`baseline.json` / `BASELINE.md` is `715eb723be35` = the build commit printed by the harness; the run used the
working tree that became `7df109b` (page 17 structure, `runserver_e2e` per-request DB connections). The heading of
`BASELINE.md` still says "PHASE_02 UI fidelity baseline" (harness template text); the table covers all 18 pages.

History of this file: the first version (2026-12-17, built on `d1bfb852a357`) recorded a 9-page batch only, because
the long 18-page run exhausted PostgreSQL `max_connections` (the E2E dev server kept one connection per request
thread, `CONN_MAX_AGE` 60) and later the shared PostgreSQL went down (`../logs/fidelity-run-batch-p02.log`,
`../logs/fidelity-run-batch-p03a.log`). `7df109b` makes `runserver_e2e` close the DB connection after every request
(`backend/platform_core/management/commands/runserver_e2e.py`, `backend/platform_core/tests/test_runserver_e2e.py`);
during the final run the run's database never held more than 1 connection (`../logs/fix-e2e-db-connections.log`,
sampled every 30 s).

## Method (unchanged PHASE_03 harness; `frontend/e2e/fidelity/README.md`, section "PHASE_04 pages")

- Score per page per width = 0.30 presence + 0.25 layout (IoU >= 0.5) + 0.20 form checks + 0.10 structure
  (blurred SSIM) + 0.15 style; extra sections above / between mockup regions cost 5 % each. Threshold 95 % at
  1440 / 1180 / 768 / 390 (`THRESHOLD`, unchanged, never loosened).
- Pages 5 / 6: specs extracted from `05_06_prd_listgh/production_sheet.html` (sha256-pinned); page 6 is the same file
  after a click on its listGH tab (`mockup_click`). Shell `SHELL_05_06`. Not-region list in each spec's `excluded`
  (prototype captions, demo JSON / save buttons, the editable demo row controls - the built sheet is read-only,
  DEC-079 (a), C-106).
- Pages 15 / 16: hand specs from the 13_20 contact sheet (bottom row; `SHEET_FRAMES` "15" / "16",
  `tools/p04_hand_specs.py`), exactly as pages 13 / 14 / 17 in 03.5.
- Data: the fidelity seed only (synthetic, labelled SYN; a 10-line APPROVED BOM with the mockup's row mix
  1 main + 5 extra + 2 lining, an APPROVED six-operation OPC, a released package, one issued production sheet for a
  fresh confirmed-order serial).
- Fit CSS: `src/styles/phase04.css` (block REV-0452, production sheet) and the generated
  `src/styles/phase04-fit.css` (pages 15 / 16).

## Final scores (18-page run, `BASELINE.md` / `baseline.json`)

PHASE_04 pages:

| Page | 1440 | 1180 | 768 | 390 | min | >= 95 % everywhere? |
|---|---|---|---|---|---|---|
| 05 PRD.Form | 93.7 | 91.5 | 92.4 | 91.2 | 91.2 | no |
| 06 listGH | 94.1 | 91.0 | 92.4 | 81.0 | 81.0 | no |
| 15 BOM editor | 96.8 | 94.8 | 95.8 | 95.8 | 94.8 | no (1180 only) |
| 16 OPC | 93.6 | 93.6 | 94.6 | 91.9 | 91.9 | no |

Before the fit (first measurement, same harness): 05 61.8 / 56.6 / 55.5 / 60.3; 06 65.3 / 58.4 / 62.8 / 59.0;
15 86.5 / 84.5 / 79.0 / 81.1; 16 84.0 / 80.0 / 76.0 / 83.9. The 9-page batch of 2026-12-17 had 16 @390 = 93.7 and
05 @390 = 91.1, 06 @1440 / 1180 = 94.2 / 91.1 (same code for these pages; the difference is run-to-run).

Pages of earlier phases in the same run (below 95 % or changed since `reports/phase-03/step-8/fidelity/BASELINE.md`):

| Page | This run | PHASE_03 Gate measure (5cf5daa) | Note |
|---|---|---|---|
| 08 @390 | **87.7** (presence 100, layout 90.9 - `responsibilities` misplaced, form checks 100, structure 0.0) | 90.0 (form 0.667, structure 0) | below the accepted UIP-005 exception (90.0). `DiesPage.tsx` unchanged since `519913d`. Orchestrator's reading: caused by the PHASE_04 fidelity seed (more dies / packages on the list); not proven by a log here |
| 33 @390 | 95.7 (layout 90 - `revision-effectivity` misplaced; also @1180 95.7) | 98.2 @390, 95.7 @1180 | still >= 95 %; `ChangesPage.tsx` unchanged since `519913d`; same seed reading as page 08 |
| 10 @390, 12 @390 | 94.8, 94.8 | 94.8, 94.8 | unchanged; REV-0382 (Edge re-measure on Aio-Prog or employer exception) still open |
| 17 | 97.2 / 96.7 / 95.7 / 96.3 | 97.1 / 96.6 / 95.8 / 96.2 | 04.5 page-17 change had dropped it to 96.5 / 92.9 / 91.3 / 92.0 (9-page batch); the mockup structure was restored in `7df109b` |

All other pages (01, 02, 04, 07, 09, 11, 13, 14, 29) are >= 95 % at every width.

## Exception candidates (numbers from the final run; not decided - employer card pending)

All content regions of 05 / 06 / 15 / 16 are in place (IoU >= 0.5) at every width except where listed. What is left:

1. **Shared shell top bar** (all four pages): the built top bar has its date chip / user at other positions than the
   05_06 and 13_20 catalogue top bars (`topbar-date` IoU 0.00-0.36; page 16 `topbar-date` misplaced at 1440 / 1180;
   pages 5 / 6 also `topbar-user` at 1180 / 768 / 390). One region of 13-15 = 1.7-1.9 points of layout. Changing the
   shared shell would move every other page. **Page 15 at 1180 (94.8) misses only this region.**
2. **Data the DEC-079 sheet snapshot does not hold** (presence: 05 0.90-0.91, 06 0.92-0.94): print header
   «برند», «نماینده مشتری», «کد پروژه راهکاران», «نوع محصول»; order card «شماره پیوست», «کد استایل مشتری»,
   «شماره قرارداد», «فصل سفارش», «دسته‌بندی», «وضعیت WBS02»; review «متریال‌های نمونه» (shown as «ردیف‌های
   متریال»); listGH columns «توضیحات تیغه», «لیست قطعات آستر», «جنس آستر», «توضیحات». Showing them would need new
   header / cut-row fields (a business decision); they are not invented.
3. **Page 06 at 390: structure 0.00** (81.0) - the mockup's listGH table has an inline `min-width:1200px`, so the
   mockup page is 1212 px wide at 390; the harness captures an overflowing RTL page from its left origin, so no
   mockup region falls inside the captured viewport and every structure crop is missing (scored 0, never a free
   pass). Without that the 390 score would be about 87 (structure ~0.6 like 768); the remaining gap is items 1-2
   and `cut-head` misplaced at 390 (layout 77.8).
4. **Page 16**: filter «شناسه محصول / سریال» (no such filter: an OPC belongs to a style revision) and the table
   column «وضعیت» (operations have no own status) are absent (presence 0.97); at 390 `tasks` and `process` are
   misplaced (layout 85.7, score 91.9); structure 0.55-0.63 of the contact-sheet picture.
5. **Page 15 at 1180: 94.8** - the only miss is the shell `topbar-date` (item 1).

Backlog entries: `control/UI_POLISH_BACKLOG.md` UIP-008 (page 05), UIP-009 (page 06), UIP-010 (page 16), status
"PROPOSED exception, pending employer card". Page 15 @1180 and page 08 @390 (87.7 < accepted 90.0) are named in the
PHASE_04 Gate packet for the same card.
