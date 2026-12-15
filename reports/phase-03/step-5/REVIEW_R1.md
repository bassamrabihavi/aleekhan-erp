VERDICT: REWORK
PHASE/STEP: PHASE_03 / 03.5 — UI   COMMIT: ee80e99 (report). Code range b467785..0b438ba; E2E and fidelity ran on e21f670.
Reviewer: aleekhan-reviewer (independent, read-only). This verdict is advisory until DEC-036 is APPROVED; the employer confirms it.

## What I re-ran myself (this session, work-windows, HEAD 72c3074)
| Command | Result |
|---|---|
| `ruff check backend` / `ruff format --check backend` | `All checks passed!` / `302 files already formatted` |
| `mypy .` (backend, strict) | `Success: no issues found in 302 source files`. This is not in the orchestrator evidence table. |
| `manage.py makemigrations --check --dry-run` (ALEEKHAN_ENV=test) | `No changes detected`. The migration-history check gave a connection-timeout warning because no DB was reachable. |
| `npm run lint` / `npm run typecheck` (app + node config) / `vitest run` | exit 0 / exit 0 / `Test Files 8 passed, Tests 112 passed` |
| `sha256sum -c fidelity/FROZEN_SHA256.txt` | 0 non-OK. `git diff aab27fe~1 fa01219 -- frontend/e2e/fidelity` is empty, so the revert is exact. |
| `tools/secret_scan.py` | `findings=0 -> PASS` |
| `jsonschema.validate(REPORT.json, handoff/04_AGENT_WORKFLOW/REPORT_SCHEMA.json)` | **INVALID**: `'PASS_WITH_EXCEPTION' is not one of ['PASS','FAIL','SKIPPED']` at `test_evidence[5].outcome`. This is REV-0345. |
| backend pytest, migration round trip, E2E, fidelity | **Not reproduced.** 127.0.0.1:5432 refused the connection (connect_ex = 10061): no PostgreSQL is reachable from the reviewer session, the same as in the 03.2–03.4 reviews. I checked the committed evidence instead (below). |

## Committed evidence I checked
- `logs/orchestrator/pytest_full.xml`: `tests=4611 failures=0 errors=0 skipped=2`. The run started at 12:13:42, after the commit time of 0b438ba (12:13:16).
  - It contains these tests by name: `test_0036_adds_exactly_four_read_grants_and_reverses_cleanly`, `test_dec062_amendment_engineering_roles_read_documents_and_products_only`, `test_die_list_search_over_name_and_text_description`, `test_near_duplicate_warning_ignores_cancelled_codes`, `test_die_code_list_pages_a_cancelled_and_reissued_pair_once_each` and `test_migrated_grants_equal_the_seed_constants`.
  - Each skip has a reason: clamd 1, PHASE_02 golden 1.
- `roundtrip.log`: up to 0036, then zero (0036 unapplied), then up again; `schema diff: EMPTY`, `ROUNDTRIP OK`.
- `e2e.log`: build commit e21f67097e63; `40 passed`; backend-down `1 passed`. ENG-01..05, pages 13/14/17, denied roles and keyboard are each listed as `ok` (lines 1280–2247).
- `fidelity.log` + `fidelity/BASELINE.md`: 55 of 56 page-widths are ≥95%. Page 08 at 390 is 90.0%, and the run exits 1 on it as designed. That exception is decided (DECISION_LOG.md 2026-12-15, UIP-005).
- `screenshots/`: 40 PHASE_03 page screenshots (10 scenes × 4 widths) plus forbidden/state scenes. I opened page 17 @1440 and page 08 @390. RTL, the test-data banner and the locked Release button are visible.

## CHECKS
- R01 ✔ Pages 7–14 and 17 only (`frontend/src/pages/EngineeringRoute.tsx:9-34`, matching PHASE_03.md:6 and :22).
  - Pages 15/16/18–20 are disabled chips marked «در دست ساخت» (`components/Phase03.tsx:128-154`).
  - The extras are the backend fixes found by E2E (`api/phase02/common.py:72`, `eng_views.py:737`), REV-0341..0343, and migration 0036. Each is tied to a logged decision or a regression test.
- R02 ✔ The UI invents no rules.
  - Open decisions are shown as `NotDecided` (e.g. DEC-065 «تبدیل F» is hard `ok:false` in `ToolsPage.tsx:516`, and DEC-065 is OPEN in the status file).
  - Release is locked per DEC-063 (`ToolsPage.tsx:738-741`).
  - KPIs are server counts only (`lib/p3format.ts:5-10`).
  - The S2 cap in 0036 is the orchestrator's least-privilege reading of a decision that names no cap. It is disclosed (REPORT risk 2, matrix §10); see EMPLOYER ATTENTION.
- R03 ✔ Migration 0036 is additive, exact-inverse reversible and owner-only for the trigger bypass (`migrations/0036_...py:46-90`). The isolated reverse/forward test and the full round trip passed (committed logs).
- R04 ✔ The step adds no new stock or serial write paths. Die-code ordering is made unique with `("code","id")` (REV-0341), with a paging regression test.
- R05 n/a This is a UI step. The engine only changed `near_duplicate_codes` (it now excludes CANCELLED rows), and a test covers that.
- R06 ✔ The UI goes only through the 03.4 API (`src/api/phase03.ts`).
  - The new grants are read-only with no MFA/BA/SoD flags (`test_phase03_migrations.py:249-280`).
  - `platform.document.download` is not granted (matrix §10).
- R07 ✘ RTL, 4 widths, loading/error/forbidden/empty/stale (`components/DataView.tsx:38-63`), keyboard and axe AA are all evidenced.
  - **But** every PHASE_03 list and picker reads only the first page and has no pager and no truncation notice (REV-0344).
- R08 ✔ `secret_scan` PASS.
  - The private-path, password and account-name grep over the non-PNG files of ee80e99 shows only `/api/v1/admin/users/<uuid>` API paths.
  - The junit hostname is redacted.
  - The devtools v3.1 seeder runs on the test DB only, using the same pattern as v3.0.
- R09 ✔ PHASE_02 data is read through the identity API (`pages/phase03Shared.tsx:55-63`). There is no cross-module write.
- R10 n/a The tracker and cliche import is 03.6.
- R11 n/a The perf smoke is deselected as in earlier steps, and there is no new job.
- R12 ✘ E2E ran against a real backend on a fresh `test_` DB. However, REPORT.json does not validate against the handoff schema (REV-0345), and mypy/makemigrations are missing from the orchestrator evidence table (I re-ran both: OK).
- R13 ✔ The matrix doc is §10 v3.1, DECISION_LOG.md/.csv cover both 2026-12-15 decisions, UI_POLISH_BACKLOG has UIP-005, and MOCKUP_SIGNOFF is updated.
- R14 n/a This is left to the employer at Gate time.

## ISSUES
- REV-0344 [P1] PHASE_03 lists and pickers cap silently at one page.
  - **Where:**
    - Die bank `frontend/src/pages/DiesPage.tsx:652` (`page_size: 50`)
    - Cliches `ClichesPage.tsx:53` (100)
    - Jigs `ToolsPage.tsx:228` (100; the search box filters on the client over those 100 only, `:236`)
    - Skiving `:456` and packages `:671` (100)
    - Fabrication `FabricationPage.tsx:48` (50)
    - DXF artifacts `DiesPage.tsx:53` (50)
    - Package item picker `ToolsPage.tsx:888-892` (first 100 ACTIVE dies/cliches/jigs/plans, no search)
    - Product picker `pages/phase03Shared.tsx:57` (first 100 products, no search)
  - **Problem:** none of these reads `page.next_cursor`, and none shows a pager or a "showing N of M" note. `grep next_cursor` over the PHASE_03 pages returns nothing, while PHASE_02 pages use `<Pager>` (`ProductsPage.tsx:117`).
    - Once 03.6 imports the die tracker (DEC-008 replay: 1049 codes), page 8 will show 50 dies while its KPI says more. «خروجی فهرست» exports only those 50 (`DiesPage.tsx:672`).
    - A die, cliche, jig or plan beyond row 100 cannot be added to a technical package.
    - A product beyond row 100 cannot be chosen when registering a DXF or creating a package or skiving plan.
    - This is an incomplete list shown as if complete (honest-state rule) and a functional block on real data volumes.
  - **Repro:** seed more than 100 products (or more than 50 dies) on the test stack, then open `#/engineering/dies` and the package «افزودن نسخه» dialog. Rows after the first page cannot be reached.
  - **Expected fix:**
    - Cursor paging (the existing `Pager`/cursor hook) on every PHASE_03 list.
    - Server-side search (`q`) or a paged, searchable picker for the product, style and package-item selects.
    - The jig search must go to the server or be labelled as page-local.
    - The export must say it covers the visible page, or export all pages.
  - **Regression test required:** E2E (or vitest with the API stubbed at the HTTP boundary) that seeds >page_size rows and shows that the last row is reachable in the die bank, the cliche bank and the product/package-item pickers. Fidelity stays ≥95% (page 08@390 exception unchanged).
- REV-0345 [P2] `reports/phase-03/step-5/REPORT.json` `test_evidence[5].outcome = "PASS_WITH_EXCEPTION"`.
  - **Problem:** that value is not in the schema enum `PASS|FAIL|SKIPPED` (`handoff/04_AGENT_WORKFLOW/REPORT_SCHEMA.json`).
  - **Repro:** `jsonschema.validate(REPORT.json, REPORT_SCHEMA.json)`.
  - **Expected fix:** use `FAIL` (the run exits 1) with the DEC-061 exception named in the command or notes text, or `PASS` plus an explicit exception note. Either way the file must validate.
  - **Regression test required:** schema validation of REPORT.json in the evidence (command + VALID).
- REV-0346 [P3] The orchestrator evidence table (REPORT.md "Evidence") has no backend mypy-strict or `makemigrations --check` line, although 03.4 had both. My re-run passed both (see above).
  - **Expected fix:** add both logs to `logs/orchestrator/` on the rework run.
  - **Regression test required:** none.

## EMPLOYER ATTENTION
- در تصمیم ۲۰۲۶-۱۲-۱۵ (حق خواندن برای نقش‌های مهندسی)، سقف حساسیت اسناد بیان نشده بود. هماهنگ‌کننده سقف S2 را انتخاب کرده است. نتیجه این است که اسناد S3 برای مهندسی دیده نمی‌شود. اگر این درست است، تأیید کنید؛ اگر نه، سقف را اعلام کنید.
- استثنای صفحه ۸ در عرض موبایل (۹۰٪) ثبت شده است. باید پیش از بسته Gate فاز ۳ دوباره اندازه‌گیری شود (UIP-005).
- آزمون کاربری (UAT) لازم نیست تا REV-0344 اصلاح شود. بعد از اصلاح، یک آزمون کوتاه پیشنهاد می‌شود: پیدا کردن یک تیغه یا محصول در فهرست بلند.
