VERDICT: PASS
PHASE/STEP: PHASE_03 / 03.5 — UI (review round 2, rework R1)   COMMIT: 40db586 (code). Evidence is in 9da5eb5. Rework range: c10988f, edd579e, 40db586 (+ 8690b80 for REV-0345).
Reviewer: aleekhan-reviewer (independent, read-only). This verdict is advisory until DEC-036 is APPROVED; the employer confirms it.

## What I re-ran myself (this session, work-windows, HEAD 2c65c24; `git diff 40db586 9da5eb5 -- backend frontend` is empty)
| Command | Result |
|---|---|
| `ruff check .` / `ruff format --check .` (backend) | `All checks passed!` / `302 files already formatted` |
| `mypy .` (strict) | `Success: no issues found in 302 source files` |
| `manage.py makemigrations --check --dry-run` (test DB reachable on the env-file port) | `No changes detected` |
| `pytest test_api_phase03_flows.py test_api_phase03_contract.py test_phase03_migrations.py` (real PostgreSQL) | `360 passed in 558.23s`. This includes the new `test_rev0344_row_after_one_full_page_is_reachable_by_cursor_and_by_server_search` and the extended fabrication test. |
| `npm run lint` / `npm run typecheck` / `vitest run` | exit 0 / exit 0 / `Tests 116 passed (116)`, including `phase03.paging.test.tsx` |
| `jsonschema.validate(REPORT.json, REPORT_SCHEMA.json)` | `VALID` |
| `tools/secret_scan.py` | `findings=0 -> PASS` |
| `sha256sum -c fidelity/FROZEN_SHA256.txt` | 0 non-OK; `git diff ee80e99 40db586 -- frontend/e2e` is empty (the harness is unchanged) |
| full backend suite, E2E, fidelity | **Not re-run by me** because of time. I checked the committed logs instead (below). |

## Committed evidence I checked
- `pytest_full.log`/`.xml`: `4607 passed, 5 skipped`, `PYTEST_EXIT=0`. The xml shows `tests=4612 failures=0 errors=0`, timestamp 15:34, after the 40db586 commit at 15:30. Each skip has a reason.
- `e2e.log:58`: build commit `40db586cc947`; `:2553` `40 passed`; `:2587` backend-down `1 passed`.
- `fidelity.log`/`BASELINE.md:8-24`: 55 of 56 page-widths are ≥95%. Page 08 @390 is 90.0%, the existing DEC-061 exception (UIP-005), and the run exits 1 on it as designed.
- `mypy.log` and `makemigrations.log` exist and are bound to commit 40db586 (REV-0346).

## Closure of R1 issues
- REV-0344 ✔ closed.
  - **Lists with a cursor pager:**
    - die bank `DiesPage.tsx:683,808`
    - cliche bank `ClichesPage.tsx:56,144`
    - cliche conflicts `ClichesPage.tsx:223,236`
    - jigs `ToolsPage.tsx:235,366`, where status, `jig_type` and `q` are sent to the server
    - fabrication `FabricationPage.tsx:53,155`
    - tool copies by `fabrication_request_id` `FabricationPage.tsx:373,385`
    - DXF candidates `DiesPage.tsx:82,226`
  - **Pickers:** all use the server-paged `SearchPicker` (`components/SearchPicker.tsx`, `q` + `next_cursor` + «موارد بیشتر»):
    - product `phase03Shared.tsx:72`
    - style `:87`
    - DXF `:110`, `DiesPage.tsx:160`
    - skiving plan `ToolsPage.tsx:513`
    - package `:741`
    - package item `lib/p3pickers.ts`
    - location `FabricationPage.tsx:445`
  - **Exports:** they read every page (`lib/paging.ts` `fetchAllPages`). Over 500 pages the export is refused, never cut.
  - **Short histories:** they show an honest `PartialNote` when the server has more rows.
  - **Backend additions:** the additions (`eng_views.py:1086-1090` `jig_type`, `:1126-1133` `by_type`, `flow_views.py:540-542`) are additive, documented in the openapi draft, and protected by permission tests (`test_api_phase03_flows.py:1455-1462,1537-1541`).
  - **Regression test:** `frontend/src/phase03.paging.test.tsx:141-250` stubs fetch only and renders the real pages. It shows the last row is reachable in the die bank (and the CSV has all rows), the cliche bank, the product picker (including `q`) and the package-item picker.
- REV-0345 ✔ closed: REPORT.json validates (re-run above; `logs/orchestrator/report_schema.log`).
- REV-0346 ✔ closed: `logs/orchestrator/mypy.log` and `makemigrations.log` exist. My re-run agrees with both.

## CHECKS
- R01 ✔ The rework touches only PHASE_03 pages, the shared picker/paging helpers and additive PHASE_03 API filters (`git diff --stat ee80e99 40db586`, 21 files). There are no other phases and no new pages.
- R02 ✔ No new business rule.
  - The `jig_type` filter is an exact match on stored free text, and `by_type` is the stored labels with counts. Neither is an invented list.
  - DEC-063 and DEC-065 behaviour is unchanged.
- R03 ✔ There are no migrations in the rework, and `makemigrations --check` shows `No changes detected`. The 0036 round trip from R0 still applies (`roundtrip.log`).
- R04 ✔ The rework adds no stock or serial writes; it changes read paths only.
- R05 n/a This is a UI step, and the engine is unchanged in the rework.
- R06 ✔ The new filters and counts keep the same `required_action`. The tests show 403 for `employee` and the engineering projection (`test_api_phase03_flows.py:1455-1462,1538-1541`).
- R07 ✔ Fidelity after the rework holds at 55/56 ≥95% with the decided 08@390 exception (`BASELINE.md:16`). E2E 40+1 passed on 40db586. Honest partial notes are used where a list is read as one page.
- R08 ✔ `secret_scan` PASS.
  - The grep over the rework's non-image files found no passwords or private paths, other than a pre-existing decision-log mention of a folder name.
  - All test data is synthetic (`SYN-…`, products `9xxx`).
  - The golden log says the path is not logged.
- R09 ✔ PHASE_02 data is still read through `/identity/*` (`phase03Shared.tsx:72,87`). There are no cross-module writes.
- R10 n/a The import belongs to 03.6.
- R11 n/a There is no new job or perf path. Exports are bounded by `MAX_EXPORT_PAGES`.
- R12 ✔ Lint, type, unit, API and contract tests reproduced by me. E2E and fidelity are evidenced against the build commit. REPORT.json validates.
- R13 ✔ The REPORT «Rework R1» section lists the known limits, the openapi draft is amended additively (0.10.0 note), and DECISION_LOG records the employer's S2 confirmation (8690b80).
- R14 n/a This is left to the employer at Gate time.

## ISSUES
- REV-0347 [P3] `frontend/src/pages/ToolsPage.tsx:463-468` — when the plan's approved revision is older than the 20 newest, the page falls back to the newest revision.
  - **Problem:** skiving reads only the 20 newest revisions. If the current approved revision is older than those, `shown` falls back to the newest revision, which may be a draft. The status chip and the check «نسخه نمایش‌داده‌شده تأییدشده است» are honest. However, the page can then suggest the plan has no approved revision. This is disclosed in the REPORT as a known limit.
  - **Repro:** a plan with more than 20 revisions whose approved revision is older than the 20 newest.
  - **Expected fix (polish/later):** read `current_revision_id` by id when it is not in the loaded page.
  - **Regression test:** a vitest with 21 revisions where the approved one is the oldest.
  - **Not blocking.**
- REV-0348 [P3] The style and document pickers in the DXF register dialog can page but not search, because the PHASE_02 endpoints have no `q`. Every row is reachable through «موارد بیشتر». This is disclosed.
  - **Expected fix:** add `q` to those PHASE_02 endpoints, or put it in the polish backlog.
  - **Regression test:** none now.
  - **Not blocking.**

## EMPLOYER ATTENTION
- مشکل فهرست‌های بلند (REV-0344) برطرف شد: همه فهرست‌های فاز ۳ صفحه‌بندی دارند و انتخابگرها در سرور جستجو می‌کنند. یک آزمون کوتاه پیشنهاد می‌شود: یک تیغه یا محصول را که در صفحه اول نیست جستجو کنید و انتخاب کنید.
- استثنای صفحه ۸ در عرض موبایل (۹۰٪) هنوز باز است و پیش از بسته Gate فاز ۳ باید دوباره سنجیده شود (UIP-005).
- دو مورد جزئی (P3) برای فاز ظاهرسازی یا بعد ثبت شد: نمایش نسخه لیویس وقتی بیش از ۲۰ نسخه وجود دارد، و نبودِ جستجو در انتخاب استایل و سند.
