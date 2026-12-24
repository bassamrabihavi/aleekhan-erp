VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.3f (advisory)
COMMIT: a4d7c4b (diff base 14ff604, backend/ and docs/; worktree at 455fe62, backend unchanged since)

No P0, P1 or P2. Three P3. The backend part of REV-1371 and REV-1374 is done; REV-1371 closes when page 34 uses the new read.

CHECKS
- R01 ✔ scope: two reads and one field. No migration, no permission, `createEstimate` unchanged.
- R02 ✔ rules: P10-D15 stands in the packet as PROVISIONAL (asked 2026-12-24 15:05 UTC, applied 17:12 UTC, more than 2 hours later). Details are marked "our own choices until the employer answers". He still has to answer.
- R03 ✔ R04 n/a: reads only, nothing stored. The answer of `createEstimate` has no `basis`, so none is kept for replays.
- R05 ✔ ruff check, ruff format --check, mypy (572 files), makemigrations --check: clean, own run.
- R06 ✔ `GET /costing/estimate-bases` and `getEstimate.basis` need `costing.estimate.manage`, held by the cost officer alone. The repo test tries every seeded role; it passed in my run. BOM, OPC, product and material lists stay 403 for him. Without the global scope the list is empty.
- R07 n/a no UI.
- R08 ✔ see "What it shows" and "Mark".
- R09 ✔ reads other modules, writes none.
- R10 ✔ own runs: 104 passed (bases, outdated, contract, access, known and empty) + 2 temporary probes, deleted afterwards. Not run: matrix, engine, labour and security tests (implementer: 154 passed), full suite, frontend.
- R11 ✔ changed tests: pinned numbers of operations; `kinds()` in test_phase10_outdated now also checks in every world that the mark never says more than the kinds. Stronger, not weaker.
- R12 ✔ contract 10.9.0-draft, API_RUNTIME, matrix and packet agree with the code. One limit is described too narrowly: REV-1403.
- R13 ✔ synthetic data only.
- R14 left to the employer.

WHAT IT SHOWS
- Three ids, names of product type, category, product and style, their numbers, and numbers and revisions of BOM and OPC. No material, operation, time, quantity, customer or person.

LIST AGAINST `createEstimate` AND `outdated_kinds`
- Same filter object (`ACTIVE_STYLE`) in the list and in `outdated_kinds`; at most one approved BOM and OPC per style revision by the database (`uq_..._one_approved`), so one row per style revision is complete.
- The repo test tries every combination of its worlds: offered = accepted and not outdated in style, BOM or OPC. `createEstimate` accepts more (replaced revisions); that is stated and such an estimate cannot be offered.

MARK `known_outdated`
- Never true without a kind: own random probe, 70 worlds with 3 estimates each, up to 3 random changes (rate, price, last valid day, standard, flag, BOM, OPC, style), dates in the past, today and in the future, judged on 3 days: 630 comparisons, 560 marked, all with a kind; 48 up to date, none marked. 22 outdated without a mark, all INCOMPLETE estimates, which cannot be offered anyway.
- It tells nobody a rate or pay: one yes / no per estimate, the same for every reader and for every cause, also when a rate is replaced by one with the same amount. Commercial roles could already read the kinds by opening each estimate, so the list says less, only faster. That some rate was replaced can be guessed from many marks at once; not which, how much or whose.

SEARCH AND PAGES
- Part of a name or number, with ي/ك and small letters made equal; `%` is plain text; NUL, empty and more than 100 characters are 400. Pages of 7 over 100 rows: every row once.

QUERIES WITH 100 DIFFERENT BASES (own measurement, the gap in the report)
| Call | Rows | Queries | Time |
|---|---|---|---|
| listEstimates, page of 1 | 1 | 36 | 60 ms |
| listEstimates, 100 different bases | 100 | 36 | 66 ms |
| the same for a commercial reader | 100 | 33 | 59 ms |
| listEstimateBases, page of 1 / of 100 | 1 / 100 | 12 / 12 | 31 / 37 ms |
| mark alone, 100 estimates of today or before | 100 | 3 | 12 ms |
| mark alone, 100 estimates of 100 different **future** days | 100 | 201 | 521 ms |

The number does not grow with the bases. It grows with future days: REV-1401.

ISSUES
- REV-1401 [P3] backend/platform_core/costing/outdated.py:171 — the loop asks 2 queries for every different future `as_of` on the page; the docstring says "a few queries for all of them". 100 future days: 201 queries, 0.5 s; a page of 200 would be about twice that. `createEstimate` accepts any future day, and every reader of the list pays for it. Few estimates will have a future day, hence P3. — Fix: compare with the day in the database (`Greatest(today, estimate.as_of)`), one query for all. — Regression test: the number of queries with 5 different future days equals that with one.
- REV-1402 [P3] backend/platform_core/costing/read.py:43 — the row shows product type and category, but `q` does not search them, and two words from different columns (product number and style number, or product and style name) find nothing. A number typed with Persian digits finds nothing either (the shared search does not convert them). In a long list the officer must know one exact part, and the order is by id, not by name. — Repro: `q` = name of the type, or "product_no style_no": 0 rows. — Fix: search type and category too and let every word match some column, or say in the UI what is searched. — Regression test: these searches.
- REV-1403 [P3] backend/platform_core/costing/outdated.py:158, docs/api/API_RUNTIME.md ("Mark in the list") — the named limits are not all: an INCOMPLETE estimate can also be outdated without a mark when a used standard without a usable time is flagged, or a price that had already expired is replaced or changed. Harmless, because `false` is documented as no proof and such an estimate cannot be offered. — Repro: random probe above, 22 cases (all INCOMPLETE; the causes named here are from reading the code). — Fix: one half sentence: "and other changes of an incomplete estimate". — Test: none.

OPEN WORK, NOT AN ISSUE OF THIS STEP
- Page 34 does not use `estimate-bases`, `basis` or `known_outdated` yet. Until then the cost officer still types ids.

EMPLOYER ATTENTION
- هنوز پاسخ شما لازم است: کارشناس بها محصول، BOM و OPC را فقط با نام و شماره انتخاب کند (بدون دیدن محتوا)؟ این حالت موقت فعال شده است.
- مدیر مالی و واحد بازرگانی این نام‌ها را در برآورد نمی‌بینند و فقط شناسه می‌بینند. اگر باید ببینند، بگویید.
