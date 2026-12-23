VERDICT: PASS

(Advisory: work-ahead, PHASE_09 is not formally started. Covers part A only; it is not a PASS of the whole step 09.4.)

PHASE/STEP: PHASE_09 / 09.4 part A   COMMIT: b705da7 (base a554a4e), and the fixes of REV-0950..0954 (3efd8bf..a554a4e)   REVIEWED: 2026-12-23, independent reviewer

CHECKS:
- R01 ✔ `git show --stat b705da7`: `api/phase09/`, one include in `api/urls.py`, one docstring in `dispatch/refusals.py`, tests, fragment, notes. No migration, permission seed, `control/` or `handoff/` change. The 33 other operations answer 404 (tested).
- R02 ✔ No new business rule. Strict readings are in INTEGRATION_NOTES §18; unknown values are named in `not_available` / `not_checked`, and `eligible` stays False.
- R03 ✔ No schema change; `makemigrations --check`: "No changes detected" (rerun). Migration up/down not applicable.
- R04 ✔ Record, audit, event and both stored answers commit in one transaction (`api/phase09/common.py` `command`). Same key on another record: 422 (own probe). Normal writes leave no extra `.repeat` audit row (own probe). Audit content: REV-0957.
- R05 ✔ 3/10 + 7/10 over HTTP and FG-02 pass, as far as plans and documents go; no departure exists in part A.
- R06 ✔ 16 operations equal the fragment in permission, body, status and header. Order 429, 401, 403, 428/400, 404, 412, 400 is tested. Contract gaps are P3: REV-0955, -0958.
- R07 n/a no UI.
- R08 ✔ No permission seeded: 403 even for a superuser (tested). An org-unit grant gives 404 and empty lists. CSRF, rate limit and log content are tested. `secret_scan`: 0 findings (rerun, history not scanned). SCA not run (no dependency change). REV-0956 is an error response, not a leak.
- R09 ✔ The API writes only through the dispatch services.
- R10 n/a no import.
- R11 ✔ Own measurement with 200 lines: enter 0.5 s / 872 queries, plan 0.6 s / 876, match 0.6 s / 882, under the global audit lock on a local database. List queries do not grow with the page.
- R12 ✔ Rerun by the reviewer: 77 (PHASE_09 API and contract), 4810 (engine 177 + route parity 4633) and 125 (PHASE_06 contract 116 + planned 9) passed; ruff, format and mypy clean (534 files). The counts equal the report. The report says itself that "11 of 11 faults" and the PHASE_01 – 05 runs have no log: not evidenced. Six own mutations of the API layer: 6 detected.
- R13 ✔ Fragment, DISCOVERY and notes §15 – §18 updated.
- R14 n/a left to the employer at the Gate.

Shared tests: `openapi_contract.py` gets an optional document; without it the checks are the same as before. `test_route_parity_with_openapi` still demands equality and pins the 12 added paths. Not weakened.

Earlier issues: REV-0950, -0951, -0952, -0953 closed (code read, their tests rerun). REV-0954 closed for the reported cases; a rest is in REV-0959.

ISSUES (no P0 / P1 / P2):
- REV-0955 [P3] `docs/api/planned/phase-09.yaml` `OpenCommitment.ordered_qty`, `planned_qty` — maximum 1,000,000, but an order line has no upper limit (`commercial/orders.py` `valid_quantity`). — Repro (run): order line of 1,500,000; `listOpenCommitments` answers 200 with 1500000, which its own schema refuses. — Expected: no maximum for these two, or an agreed limit at the order (not in this phase). — Regression test: required.
- REV-0956 [P3] `api/pagination.py` `paginate_queryset`, reached by `listFgLocations` — a cursor with NUL in its position gives 500, against the module text "never a 404 or a 500". — Repro (run): `cursor` = base64 of `p=%00`; `listShipments` answers 400 for the same cursor. Shared code; other lists ordered by a text (`phase04/opc_views.py`) follow the same path (by reading). JSON nested 100,000 deep gives 500 too (run with `createShipment`); it fails in the shared request handling, before PHASE_09 code. — Expected: 400 for both, in the shared helpers, with the open surrogate defect. — Regression test: required.
- REV-0957 [P3] `dispatch/services/shipments.py` `update_shipment`, `dispatch/services/locations.py` `update_location` — the audit row does not say what changed when only the planned date or the name changes. — Repro (run): two date changes give rows with equal `before` and `after`; a rename gives `{'state': 'ACTIVE'}` twice. The old value is lost. — Expected: `planned_date` and `name_fa` in before / after. — Regression test: required.
- REV-0958 [P3] `api/phase09/views.py` `SalesDocumentView` — the strong `ETag` stays the same while `drawn_qty`, `similar_document_ids` and so the body change. Disclosed (§18.4, contract text), never 304, and `SALES_DOCUMENT_IN_USE` protects the cancel. A proxy or client that follows the HTTP rules may still keep the old body. — Expected: decide in part B whether the version rises with a draw; until then the UI (09.5) reloads and never compares versions. — Regression test: with the change.
- REV-0959 [P3] `dispatch/inputs.py` `_visible` — blank letters still count as visible: document number U+3164 U+3164 or U+2800 is stored (run, 201). Also `fiscal_year` "1300\n" passes the pattern of the contract, because the shared check uses `$` with `search` (run, 201; stored as 1300, no harm). — Expected: refuse the known blank characters; `fullmatch` in the shared check. — Regression test: required.

NOTE for 09.5 (no defect, §18.3): a 412 is also the stored answer of its key. After reloading, the same key with the fresh `If-Match` gives the old 412 again (run). The client must take a new key after every refusal.

EMPLOYER ATTENTION:
- هنوز بی‌پاسخ: اگر شمارهٔ یک حواله با محتوای متفاوت دوباره وارد شود، سند اول تا بررسی متوقف شود؟ امروز ورود دوم رد می‌شود و سند اول قابل تطبیق می‌ماند.
- فعلاً چیزی برای تست کارفرما نیست: صفحه‌ای ساخته نشده و همهٔ مسیرها تا تصویب جدول دسترسی بسته‌اند (403).
