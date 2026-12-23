VERDICT: PASS
PHASE/STEP: PHASE_06 / 06.5 (UI pages 18, 19, 20, 24, 43, 44, 49) — round 2 (rework R1) COMMIT: b19b437 (fix; report sha commit e706d92); round 1: b7b5cf2
REVIEWER: aleekhan-reviewer (independent, read-only on source) — 2026-12-23
ROUND 1: REWORK (REV-0651 P1, REV-0652 P2, REV-0653 P3, REV-0654 P3) — superseded by this file; history in git (6810efe)

CHECKS:
- R01 ✔ Scope unchanged. `git show --stat b19b437` touches frontend/src (queries06.ts, 7 PHASE_06 pages, engTemplate.tsx `Visual` optional `aside`, phase06.css), the new phase06.paging.test.tsx and reports only. No backend, migration or OpenAPI change.
- R02 ✔ No new rule. «قبول‌شده امروز» is now "since 00:00 Asia/Tehran" via the existing `tehranMidnight` (MaterialQaPage.tsx, REV-0653). This is a display definition, stated in the KPI note. No business threshold is involved.
- R03 n/a No DB change.
- R04 n/a No write path changed.
- R05 n/a No engine change.
- R06 ✔ New reads use only documented list params (`cursor`, and `material_id` / `quality_status` on /warehouse/lots: openapi-draft.yaml lots params; backend/platform_core/api/phase06/stock_views.py:105 filters `material_id`).
- R07 ✔ REV-0651 is closed:
  - Browsable tables are cursor-paged with `P6Pager` («صفحه N · ردیف‌های بیشتری هست»): StockPage lots, counts, remnants and ledger; GapPage list; MaterialQaPage lot table; ImportsPage batches, staging rows and snapshots.
  - Whole-list figures and pickers use `useAllPages` / `useAllCount` (lib/queries06.ts): QA and GAP KPIs; separation picker, hold KPI, GAPs and reservations; reconciliation list, findings and snapshot picker; profiles; count Lot picker. These follow `next_cursor` and refuse past the cap (TooManyPages → «—»), never cut.
  - The page 43 «۲۰ دسته اخیر» KPIs are deliberately recent-only and labelled so.
  - REV-0652 is closed: `MaterialPicker` names the BOM line and switches the panel (SeparationPage.tsx). The 1440 screenshot shows «ماده منتخب: چرم فرعی 2064a60f».
  - REV-0653 is closed: labels now match the counts.
- R08 ✔ A grep of logs/rework1_* and REPORT.* for home paths and password assignments found nothing. Synthetic data only.
- R09 ✔ Frontend only.
- R10 ✔ Unchanged from round 1 (raw cells 409 DEC-101, stale banner).
- R11 n/a
- R12 ✔ Reproduced on this machine:
  - `npm run lint` rc=0; `npm run typecheck` rc=0; `vitest run` 16 files / 192 tests passed; `p06_fit_css.py --check` "up to date".
  - Regression tests: I copied src/phase06.paging.test.tsx into a worktree of b7b5cf2 and it fails there (5 failed / 1 passed). The report says 3/3 for its REV-0651 subset; my run also counts the 2 REV-0652 tests. So the tests catch the old behaviour.
  - `E2E_DB=rev065r2_e2e E2E_SPECS=e2e/phase06.spec.ts npm run e2e`: 11 passed + backend-down 1 passed, rc=0.
  - `E2E_DB=rev065r2_fid FIDELITY_ENFORCE=1 FIDELITY_OUT=/tmp/rev065r2/fid npm run fidelity`: 2 passed, rc=0, 30 pages × 4 widths, every min ≥ 95. New pages: 49 95.3, 18 95.3, 19 95.2, 20 95.2, 24 95.0 (390: 95.04), 43 95.4, 44 96.7. Lowest earlier page: 16 95.0 (768: 95.02).
  - DEC-061 holds at 1440/1180/768/390. Threshold and weights are not in the diff.
- R13 ✔ REPORT.md §8 documents the rework, including the failed first fidelity run at page 18/390 (93.6) and its fix. REV-0654 is closed: §1 WH-01 now says the single-accounted invariant is backend evidence (06.3/06.4).
- R14 n/a Left to the employer at Gate time.

ISSUES (round 2):
- REV-0651 / 0652 / 0653 / 0654: CLOSED (evidence above).
- REV-0655 [P3] frontend/src/pages/StockPage.tsx (lot table filters «Hold» / «نزدیک انقضا»).
  - The «نزدیک انقضا» sort and the «Hold» client filter (ON_HOLD|QUARANTINE, while the server query is ON_HOLD only) act on the visible 50-row page only. QUARANTINE lots never appear under «Hold», and "nearest expiry" is per page, not global. This predates the rework.
  - Expected fix: send the filter/sort to the server, or label it «همین صفحه» as the QA search now does.
  - Regression test: a vitest for the label or the server params. Not blocking.
- REV-0656 [P3] Fidelity margins are at the threshold edge: page 24 at 390 is 95.04 in my run (the report says 95.1), and page 16 at 768 is 95.02. The run-to-run variation is about ±0.1. No action is required now, but any later layout change on 16/24 must re-run fidelity.

EMPLOYER ATTENTION:
- اشکال اصلی دور قبل (خواندن فقط صفحهٔ اول فهرست‌ها) اصلاح شد. فهرست‌ها حالا دکمهٔ صفحهٔ بعد دارند و عددهای خلاصه از کل داده شمرده می‌شوند. تصمیم تجاری تازه‌ای لازم نیست.
- آزمون کاربری (UAT) پیشنهادی: در صفحهٔ «پرونده GAP» یا «QA مواد» با بیش از ۵۰ ردیف، دکمهٔ صفحهٔ بعد را بزنید و ببینید عدد بالای صفحه با کل فهرست یکی است.
- امتیاز شباهت به ماکت در صفحهٔ ۲۴ (عرض ۳۹۰) و صفحهٔ ۱۶ (عرض ۷۶۸) دقیقاً روی مرز ۹۵ است. قبول است، ولی هر تغییر ظاهری بعدی در این دو صفحه باید دوباره سنجیده شود.
