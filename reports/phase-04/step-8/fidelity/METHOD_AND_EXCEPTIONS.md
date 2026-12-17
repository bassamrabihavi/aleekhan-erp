# 04.8 REV-0452 - DEC-061 fidelity of PHASE_04 pages 5, 6, 15, 16: method, run and exception candidates

Machine: cloud-vm. Date 2026-12-17. Built from the uncommitted worktree on top of `d1bfb852a357` (the `commit`
field of `baseline.json` / `BASELINE.md` is that base commit; the CSS / page changes of this step are not in it yet).

## Method (unchanged PHASE_03 harness; `frontend/e2e/fidelity/README.md`, section "PHASE_04 pages")

- Score per page per width = 0.30 presence + 0.25 layout (IoU >= 0.5) + 0.20 form checks + 0.10 structure
  (blurred SSIM) + 0.15 style; extra sections above / between mockup regions cost 5 % each. Threshold 95 % at
  1440 / 1180 / 768 / 390 (`THRESHOLD`, unchanged).
- Pages 5 / 6: specs extracted from `05_06_prd_listgh/production_sheet.html` (sha256-pinned); page 6 is the same file
  after a click on its listGH tab (`mockup_click`). Shell `SHELL_05_06`. Not-region list in each spec's `excluded`
  (prototype captions, demo JSON / save buttons, the editable demo row controls - the built sheet is read-only,
  DEC-079 (a), C-106).
- Pages 15 / 16: hand specs from the 13_20 contact sheet (bottom row; `SHEET_FRAMES` "15" / "16",
  `tools/p04_hand_specs.py`), exactly as pages 13 / 14 / 17 in 03.5.
- Data: the fidelity seed only (synthetic, labelled SYN; a 10-line APPROVED BOM with the mockup's row mix
  1 main + 5 extra + 2 lining, an APPROVED six-operation OPC, one issued production sheet).
- Fit CSS: `src/styles/phase04.css` (block REV-0452, production sheet) and the generated
  `src/styles/phase04-fit.css` (pages 15 / 16).

## Run

The single 18-page run (`npm run fidelity`) could not finish on this machine: the dev server of the E2E stack
(`runserver_e2e`, threaded, `CONN_MAX_AGE` 60) keeps one PostgreSQL connection per request thread, and during the
long run they reach `max_connections` 100 ("FATAL: sorry, too many clients already"; observed with pg_stat_activity:
95 connections of the run's database at the failure). This is not caused by this step.
The batch with the PHASE_04 pages and pages 11-14, 17 ran green (`FIDELITY_PAGES=05,06,15,16,13,14,17,11,12`,
log `../logs/fidelity-run-batch-p04.log`) and produced `BASELINE.md` / `baseline.json` / `shots/` here. The PHASE_02
pages and pages 07-10 were then not re-run: the shared PostgreSQL server went down (connection refused,
`pg_lsclusters`: down, at 23:53 UTC); logs `../logs/fidelity-run-batch-p02.log`, `../logs/fidelity-run-batch-p03a.log`.

## Scores (this run, `baseline.json`)

| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 05 PRD.Form | 93.7 | 91.5 | 92.4 | 91.1 |
| 06 listGH | 94.2 | 91.1 | 92.4 | 81.0 |
| 15 BOM editor | 96.8 | 94.8 | 95.8 | 95.8 |
| 16 OPC | 93.6 | 93.6 | 94.6 | 93.7 |

Before the fit (first measurement, same harness): 05 61.8 / 56.6 / 55.5 / 60.3; 06 65.3 / 58.4 / 62.8 / 59.0;
15 86.5 / 84.5 / 79.0 / 81.1; 16 84.0 / 80.0 / 76.0 / 83.9.

## Exception candidates (numbers from this run; not decided, for the orchestrator / employer)

All content regions of 05 / 06 / 15 / 16 are in place (IoU >= 0.5) at every width except where listed. What is left:

1. **Shared shell top bar** (all four pages): the built top bar has its date chip / user at other positions than the
   05_06 and 13_20 catalogue top bars (`topbar-date` IoU 0.00-0.36, page 5 / 6 also `topbar-user` at 1180 / 768 /
   390). One region of 13-15 = 1.7-1.9 points of layout. Changing the shared shell would move every other page.
2. **Data the DEC-079 sheet snapshot does not hold** (presence, 05 0.90-0.91, 06 0.92-0.94): print header
   «برند», «نماینده مشتری», «کد پروژه راهکاران», «نوع محصول»; order card «شماره پیوست», «کد استایل مشتری»,
   «شماره قرارداد», «فصل سفارش», «دسته‌بندی», «وضعیت WBS02»; review «متریال‌های نمونه» (shown as «ردیف‌های
   متریال»); listGH columns «توضیحات تیغه», «لیست قطعات آستر», «جنس آستر», «توضیحات». Showing them would need new
   header / cut-row fields (a business decision); they are not invented.
3. **Page 06 at 390: structure 0.00** - the mockup's listGH table has an inline `min-width:1200px`, so the mockup
   page is 1212 px wide at 390; the harness captures an overflowing RTL page from its left origin, so no mockup
   region falls inside the captured viewport and every structure crop is missing (scored 0, never a free pass).
   Without that the 390 score would be about 87 (structure ~0.6 like 768); the remaining gap is items 1-2.
4. **Page 16**: filter «شناسه محصول / سریال» (no such filter: an OPC belongs to a style revision) and the table
   column «وضعیت» (operations have no own status) are absent (presence 0.97); structure 0.55-0.63 of the contact
   sheet picture.
5. **Page 15 at 1180: 94.8** - the only miss is the shell `topbar-date` (item 1).

## Seen in the same run, not caused by this step

Page 17 (package page, `ToolsPage.tsx`, not changed here): 96.5 / 92.9 / 91.3 / 92.0 against 97.1 / 96.6 / 95.8 /
96.2 in `reports/phase-03/step-8/fidelity/` - KPI / visual label «سریال هدف» missing and tasks / process shifted
since the 04.5 page-17 change (pinned BOM / OPC rows). Page 12 at 390: 94.8 (the same as 03.8).
