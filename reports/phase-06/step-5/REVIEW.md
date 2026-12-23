VERDICT: REWORK
PHASE/STEP: PHASE_06 / 06.5 (UI pages 18, 19, 20, 24, 43, 44, 49) COMMIT: b7b5cf2 (branch claude/project-thread-gezt1z; report sha commit e0d7d1d)
REVIEWER: aleekhan-reviewer (independent, read-only on source) — 2026-12-23

CHECKS:
- R01 ✔ Scope: all 7 pages are mapped to PHASE_06 in handoff/08_UI_AND_UX/UI_PAGE_PHASE_MAP.csv (18/19/20/49 PHASE_06; 24/43/44 PHASE_06;PHASE_08/12). Page 24 inspections (PHASE_08) are disabled with a reason (MaterialQaPage.tsx:76,103). `git show --stat b7b5cf2` touches frontend, scripts/e2e.sh and reports only. No backend, migration or OpenAPI change.
- R02 ✔ No invented rules. Gated ops stay real calls and show the 409 with the decision id (GATED6/WITHHELD6 in api/phase06.ts). Priority/«بحرانی» shown as «—» with the reason (GapPage.tsx:93). Material grades not invented (DEC-096). No price/tax. Free qty comes from the backend, which zeroes non-RELEASED lots (backend/platform_core/warehouse/snapshots.py:367).
- R03 n/a No DB/migration change in this commit.
- R04 n/a No serial/stock write path changed. UI writes use send6 with idempotency key + If-Match (api/phase06.ts). E2E STOCK-01 shows cycle count four-eyes on the real backend.
- R05 n/a No engine change.
- R06 ✔ The UI uses openapi 0.17.0-draft ops only. Permission gating per action (PERM6 = matrix v6.0, nav gated by permission). The server stays authoritative: E2E "denied roles" passes against the real backend.
- R07 ✘ RTL, 4 widths, loading/error/empty/stale states, keyboard and axe are evidenced (my re-run: 11/11 phase06 E2E pass, screenshots reviewed: stock-1440 and separation-390 are RTL and use synthetic data). **But** lists, pickers and KPIs read only the first page and have no pager or truncation notice (REV-0651, P1; same defect class as REV-0344 P1 in 03.5).
- R08 ✔ No secrets/PII. A grep of reports/phase-06/step-5/{logs,REPORT.*} for home paths, password assignments and e-mail addresses found nothing. No raw/private files in the commit. MFA step-up is used for count approve / mapping approve / sign-off / grade (E2E). The seed-only DEC-016 gate is confined to the seed process (e2e/phase06-seed.ts:61-68,105) and is disclosed in REPORT §5. The server keeps 409 (REC-01).
- R09 ✔ Frontend only. No direct writes; every mutation goes through the module APIs.
- R10 ✔ (UI part) Raw cells are a real call, refused with 409 DEC-101 (IMP-01). The stale banner shows FRESH/STALE/UNKNOWN + TECHNICAL_DEFAULT + SAME_AS_OF (E2E test 8, labelled simulated).
- R11 n/a No ops/SLA change. The fidelity time limit was raised 900→1800 s (fidelity.spec.ts:28). This is a run-time limit only. THRESHOLD, weights and tolerances are not in the diff.
- R12 ✔ Reproduced myself on this machine. `npm run lint` rc=0. `npm run typecheck` rc=0. `vitest run` 15 files / 186 tests passed. `E2E_DB=rev065_e2e E2E_SPECS=e2e/phase06.spec.ts npm run e2e` gave phase06 11 passed + backend-down 1 passed, rc=0. `E2E_DB=rev065_fid FIDELITY_ENFORCE=1 FIDELITY_OUT=/tmp/rev065/fid npm run fidelity` gave 2 passed, rc=0: 30 pages, every min ≥ 0.95 (new: 49 .953, 18 .953, 19 .952, 20 .952, 24 .951, 43 .954, 44 .967), matching REPORT §3 (DEC-061 satisfied at 1440/1180/768/390). DEC-083 related-only scope respected.
- R13 ✔ frontend/e2e/fidelity/README.md has a PHASE_06 section. phase06-fit.css is generated, and `p06_fit_css.py --check` is logged (logs/fit_css_check.log). The hand-spec method is the same as PHASE_03/04 (tools/p06_hand_specs.py), and the by-eye boxes are disclosed.
- R14 n/a Left to the employer at Gate time.

ISSUES:
- REV-0651 [P1] PHASE_06 lists, pickers and KPIs cap silently at one page (no `next_cursor` handling, no pager, no truncation notice). Sites:
  - frontend/src/pages/StockPage.tsx:75 (stock table, 50 lots), :79 (cycle counts, 20), :83 (remnants, 20), :230 (ledger, 20) and :427. The last one is the cycle-count Lot picker (100): a Lot beyond the first 100 in the location cannot be counted.
  - MaterialQaPage.tsx:52/:57. The QA lot table and the holds list are capped at 100, and the KPIs «کالا در انتظار بازرسی», «کالا قرنطینه» and «قبول‌شده امروز» are counted from that truncated page (:63-65,:81-83).
  - GapPage.tsx:47. GAP list capped at 100. The KPIs «GAP باز», «وعده تغییر یافته» and «در انتظار تأیید انبار» are computed from it (:92-95).
  - SeparationPage.tsx:46 (separations, 50); :65 (the «Hold کیفی» KPI counts held lots only within the first 100 of each status, so it can under-report held material, WH-03 display); :78; :84.
  - ReconciliationPage.tsx:59 and :70. Findings are capped at 100, so findings past 100 cannot be seen or decided before sign-off.
  - ImportsPage.tsx:58, :62, :311 and :380.
  - Repro: seed >100 lots (or >100 GAPs / findings) and open #/qa/materials or #/warehouse/gaps. Only 100 rows show, the KPI shows ≤100, and nothing tells the user more exist. StockPage's `useCount` (:55-59) already does this correctly with fetchAllOptions/TooManyPages.
  - Expected fix:
    - Tables get the project Pager (lib/paging + `Pager`, as in ChangesPage.tsx:139) or an explicit «more rows exist» notice.
    - Pickers (count Lot) use the cursor-following picker (as in ImportsPage.tsx:234-254).
    - KPIs use either full paging via fetchAllOptions (refusing on TooManyPages) or a server count, and show «—» or «نامشخص» when they can't be counted. Never show a truncated number.
  - Regression test required: E2E or vitest with a mocked next_cursor for at least the QA KPIs, the GAP list and the count Lot picker, asserting that the second page is reachable and that the KPIs are not truncated.
- REV-0652 [P2] frontend/src/pages/SeparationPage.tsx:93-95,168-174. The panel «نمای موجودی ماده منتخب» (selected material) always shows free/reserved/GAP for `lines[0]` only. The user cannot select a material, and the panel does not say which material it is.
  - Repro: a separation with ≥2 BOM lines. The panel shows the figures of line 1 as if they described the selection.
  - Expected fix: name the material in the panel, or make it follow the selected/hovered row.
  - Regression test required: vitest asserting the material label/selection.
- REV-0653 [P3] frontend/src/pages/MaterialQaPage.tsx:83-84. Two KPI labels do not match what is counted.
  - «کالا قرنطینه» counts ACTIVE holds, not QUARANTINE lots.
  - «قبول‌شده امروز» is a rolling 24 h window, not "today" (the notes do say «Hold فعال» and «۲۴ ساعت»).
  - Expected fix: align the label to the count, or the count to the label.
  - Regression test: none required beyond a label assertion.
- REV-0654 [P3] reports/phase-06/step-5/REPORT.md §1. WH-01 is in GLOBAL_ACCEPTANCE_CASES.csv as "snapshot imports twice → single accounted snapshot". The report presents WH-01 as the freshness banner. The UI only displays it, and the single-accounted invariant is a backend property (docs/discovery/PHASE_06_DISCOVERY.md:50).
  - Expected fix: in the report, say what the UI evidences for WH-01 and that the invariant itself is evidenced in 06.3/06.4.
  - Regression test: n/a.

Re-review scope after the fix: REV-0651 (P1) must be closed with a regression test. Re-run lint, typecheck, vitest, phase06 E2E, and fidelity for 18/19/24/43/44/49 (a pager may change the layout; it must stay ≥95 at 4 widths).

EMPLOYER ATTENTION:
- تصمیم تجاری جدیدی لازم نیست. اشکال اصلی (REV-0651) فنی است: فهرست‌ها و شمارنده‌های این صفحه‌ها فقط صفحهٔ اول داده (۲۰ تا ۱۰۰ ردیف) را می‌خوانند. وقتی دادهٔ واقعی بیشتر شود، بقیهٔ ردیف‌ها بی‌صدا دیده نمی‌شوند و عددها کمتر از واقعیت نشان داده می‌شوند. این اشکال باید پیش از آزمون کاربری اصلاح شود.
- آزمون کاربری (UAT) پس از اصلاح پیشنهاد می‌شود: در صفحهٔ کسری‌ها (GAP) یا QA مواد، با فهرست بلند، ردیف‌های صفحهٔ دوم را پیدا کنید.
- فاصلهٔ امتیاز شباهت به ماکت (fidelity) در صفحه‌های ۱۸، ۱۹، ۲۰ و ۲۴ کم است (حداقل ۹۵٫۱ تا ۹۵٫۳). هم‌اکنون قبول است، ولی تغییرات بعدی ممکن است آن را زیر ۹۵ ببرد.
