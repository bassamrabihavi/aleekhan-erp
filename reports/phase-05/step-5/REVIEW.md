VERDICT: PASS
PHASE/STEP: PHASE_05 / 05.5 (UI) COMMIT: 816ff6e (816ff6e1e7633064f96302b2e7f0767dab79273a)
REVIEWER: aleekhan-reviewer (independent, fresh context), 2026-12-21, cloud-vm (ALEEKHAN_PRIVATE_DIR not set; not needed for this step)

Re-run by the reviewer in a clean worktree (`git worktree add --detach /tmp/rev055 816ff6e`; node_modules copied as a real directory; .venv symlinked; PATH=/opt/node24/bin, PLAYWRIGHT_BROWSERS_PATH=/tmp/pwb, PG 127.0.0.1:5432 trust):
- `npm run lint` -> exit 0 (--max-warnings=0)
- `npm run typecheck` -> exit 0
- `npx vitest run` -> 14 files, 174 passed
- `python3 e2e/fidelity/tools/p05_fit_css.py --check` -> "phase05-fit.css up to date", exit 0
- `E2E_DB=aleekhan_e2e_rev055fid FIDELITY_ENFORCE=1 FIDELITY_OUT=/tmp/rev055fid npm run fidelity` -> 2 passed (11.7m), rc=0; BASELINE commit `816ff6e1e763`, threshold 95.0% at every width; 23/23 pages pass
- `E2E_DB=aleekhan_e2e_rev055e2e E2E_SCREENSHOT_DIR=/tmp/rev055shots npm run e2e` -> real backend 56 passed (7.2m), backend-down 1 passed, rc=0; 9 phase05.spec tests among them; throw-away DBs dropped

DEC-061 fidelity, reviewer run (min of 1440/1180/768/390):
| Page | 1440 | 1180 | 768 | 390 | min |
|---|---|---|---|---|---|
| 03 | 96.9 | 97.0 | 96.6 | 96.2 | 96.2 |
| 30 | 97.9 | 98.4 | 97.6 | 98.5 | 97.6 |
| 31 | 97.2 | 97.9 | 98.3 | 98.8 | 97.2 |
| 32 | 97.0 | 97.1 | 97.4 | 97.6 | 97.0 |
| 51 | 96.8 | 97.6 | 97.8 | 97.4 | 96.8 |
The 18 earlier pages all stay >= 95 (lowest: page 16 at 768 = 95.0, unchanged by this step). The figures match REPORT.md §3 within 0.1 (page 30 at 1440: 97.9 here, 98.0 reported).
Harness not loosened: `git show 816ff6e` changes neither `score.ts` nor `structure.ts`. In `config.ts` it only appends `MOCKUPS_P05` (THRESHOLD/WEIGHTS/TOL untouched). In `fidelity.spec.ts` it only adds pages and the seed, and the expected page count goes 18 -> 23.

CHECKS:
R01 ✔ The scope is step 05.5 UI: pages 3/30/31/32/51 plus the calendar editor (MOCK_UI_BINDING §10.7). `git show --stat 816ff6e` shows only frontend/ and reports/ (no backend, no migration). Page 33 is unchanged, as REPORT §1 says.
R02 ✔ No invented rules. The closed decisions are shown as disabled with their reason: `frontend/src/api/phase05.ts:549-552` CLOSED5 (DEC-014 FastTrack approve, DEC-015 material requirements, C-33 layout). There are no SWU figures (DEC-012). The frozen-zone chip reads «تصویب نشده» (screenshot phase05-schedule-1440). The AT_RISK threshold is undecided and the page says so (phase05-tower-768).
R03 n/a No DB or migration change in this commit.
R04 n/a No serial/stock/ledger write path is added. The UI calls the existing 05.4 API, and the server keeps maker≠checker and MFA (exercised in e2e SOLVE-01 / CAL-01, reviewer run passed).
R05 n/a No engine change. The solver runs through `manage.py run_capacity_solves` in e2e.
R06 ✔ All 23 permission codes in `PERM5` (`frontend/src/api/phase05.ts:522-547`) exist in backend/*.py (grep, each ≥3 hits). The forbidden state for denied roles was verified by e2e "Denied roles" (viewer, commercial manager on 32, line supervisor on 30), and that run passed.
R07 ✔ Every page uses DataView for loading/error/forbidden/empty/stale (grep: Tower 13, Programs 5, Schedule 9, Scenarios 6, Machines 7, Calendars 7 uses). Unknown values show «نامشخص» (`frontend/src/lib/labels05.ts:7,74,144`). There are 24 screenshots at 1440/1180/768/390 in `reports/phase-05/step-5/screenshots/`, and `shots5` asserts no horizontal page overflow (`frontend/e2e/phase05-helpers.ts:111-122`). axe runs in 7 of the 9 phase05 tests. The Gantt is keyboard-operable (e2e Enter-on-bar passes). The WHAT_IF output sits in its own dashed zone labelled «تعهد نمی‌سازد» (phase05-schedule-1440, phase05-scenario-whatif-390). Commitments show TENTATIVE only.
R08 ✔ No secrets, passwords, private sources or real customer/salary data in the commit or logs. The grep of reports/phase-05/step-5 finds only the "PGPASSWORD set: no" line, password-change endpoint access lines and test titles. All seed data is synthetic (SYN-*, a «داده ساختگی» banner on every screenshot). RBAC is server-side; PERM5 only hides or disables UI.
R09 ✔ Frontend only. It reads the PHASE_05 API and writes no other module's tables. The seed calls the 05.3/05.4 world builder in the test DB only.
R10 n/a No integration in this step (05.6).
R11 n/a No ops change. The bundle chunk-size warning is pre-existing (REPORT §5).
R12 ✔ The reviewer reproduced e2e on a real backend (56+1 passed), vitest 174, and fidelity 23/23 ≥ 95 (commands above). These match the orchestrator logs `reports/phase-05/step-5/logs/orch_03_e2e.log` (56 passed, 1 passed).
R13 ✔ `frontend/e2e/fidelity/README.md` gained a PHASE_05 section. REPORT.md §4 lists every mockup field without a data source and its owning phase or decision, and §5/§6 list the risks and proposals.
R14 n/a Owner acceptance is the employer's, at Gate time.

ISSUES (none P0/P1):
- REV-0551 [P3] frontend/e2e/phase05-helpers.ts:120 — The full-page evidence screenshots were taken after the page had been scrolled. The fixed app top bar / sidebar is therefore painted mid-page over the content (phase05-schedule-1440-desktop.png: header at y≈360 over the KPI cards), and in phase05-scenario-whatif-390-mobile.png the phone bottom nav sits over the transfer form. This is an evidence artefact, not a product bug. Repro: open those PNGs. Expected fix: `window.scrollTo(0,0)` before `page.screenshot` in shots5. Regression: none required (re-shoot).
- REV-0552 [P3] frontend/src/pages/SchedulePage.tsx (Gantt bars) — At 1440 on page 31, the 3-day window makes the bars so narrow that their labels show as truncated "0" / ".0" (phase05-schedule-1440-desktop.png). The accessible names are intact. Expected: hide the inner label when the bar is narrower than its text, or show it only in the tooltip. Regression: vitest for the narrow-bar label.
- REV-0553 [P3] frontend/src/pages/ScenariosPage.tsx:304,307,643,646; MachinesPage.tsx:274,330 — Native `datetime-local` inputs show Gregorian dates with Latin digits (e.g. 03/04/2030) next to Jalali dates elsewhere on the page. Earlier phases do the same (SecurityPage.tsx:719, TimeStudyPage.tsx:314), so this is a cross-phase consistency item, not a 05.5 regression. Expected: a Jalali date-time input (`jalaliInputToIso` already exists) in a later UI hardening step. Regression: e2e entering a Jalali date.
- REV-0554 [P3] frontend/e2e/phase05-seed.ts — The seed patches `phase05_world._approved_policy` at runtime (test-only). REPORT §6 proposes a backend fix, which is out of scope here. Track it for 05.6/05.7.

EMPLOYER ATTENTION (فارسی، کوتاه):
- فیدلیتی DEC-061 را ممیز مستقل دوباره اجرا کرد: هر ۵ صفحه جدید (۳، ۳۰، ۳۱، ۳۲، ۵۱) در هر چهار عرض بالای ۹۵٪ هستند (کمترین: صفحه ۳ با ۹۶٫۲٪). ۱۸ صفحه قبلی هم همه بالای ۹۵ ماندند و حد آستانه و وزن‌ها دست نخورده است.
- تست UAT پیشنهادی: اتاق کنترل (#/planning)، سناریوی WHAT_IF (#/planning/scenarios) و ثبت توقف ماشین (#/maintenance/machines) با نقش‌های مختلف.
- تصمیم‌های باز که در UI عمداً بسته مانده‌اند: DEC-014 (تأیید مسیر سریع)، DEC-012 (SWU)، DEC-015 (نیاز مواد)، آستانه «در معرض ریسک» و قاعده منطقه فریز (N5-5).
- ورود تاریخ در چند فرم هنوز میلادی است (REV-0553). مشخص کنید آیا برای پایلوت تقویم شمسی در این فرم‌ها الزامی است.
