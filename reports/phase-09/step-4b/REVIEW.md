VERDICT: PASS (advisory; work-ahead, PHASE_09 is not formally started, DEC-036 open)
PHASE/STEP: PHASE_09 / 09.4 part B   COMMIT: a8bbd92a (base 4db8a656), report 9c9ff91f
REVIEWED: 2026-12-24, detached worktree at 9c9ff91f, database test_p09_mc0. Findings REV-1911 to 1915: 1 x P2, 4 x P3, no P0/P1.

CONDITION: REV-1911 has to be closed before any migration seeds `dispatch.shipment.read` or `dispatch.delivery.confirm` / `.correct`. REV-1901 stays open as known; it is not judged again here.

## CHECKS
"Own" = run by the reviewer in the worktree. "Log" = read, not repeated.

- R01 ✔ `git show --stat a8bbd92a`: only `api/phase09`, one comment in `api/urls.py`, tests, fragment, notes and logs. No change in `dispatch/`, `migrations/`, `authz/`, `handoff/`, `control/`.
- R02 ✔ No new business rule. The one rule of the API layer (who sees `expected_qty`) is stricter than the engine and is written in notes section 31 and in the contract.
- R03 n/a No migration (own diff; `makemigrations --check` in log 01).
- R04 ✔ Own, all 30 writes over HTTP: the same key gives the same answer and `ETag` with `Idempotent-Replayed`, and writes nothing more; the key is never shared with another person; on another record 404 or 422. A stale version is 412 for each of the 21 writes on a record, nothing written.
- R05 n/a No engine change. Log 05: 249 passed.
- R06 ✔ 50 operations = 50 routes = `dispatch.commands.ACTION` (`urls.py` read against the fragment, own; `test_every_operation_is_routed_or_named_with_a_reason`, log 13). Permission, scope and MFA per operation: read in `test_api_phase09_contract.py`, 7 operations need the fresh factor, as in the fragment (log 13: 161 passed). Own answers were checked against the fragment: no deviation.
- R07 n/a No UI step.
- R08 ✔ with REV-1911 to 1914. In the product every operation is 403 (`test_in_the_product_every_operation_is_403`, log 13). No internal name in any own error body, also not in the 500 answers. Secret scan 0 findings (log 01).
- R09 ✔ The views call `dispatch/services` only. No model write in `api/phase09`.
- R10 n/a No import in this step.
- R11 ✔ Query counts per page are tested; the two lists that ask more per row are named in the report. Not measured with real quantities.
- R12 ✔ Logs 11 to 13 carry the commit and the exit code; 20 of their tests repeated (own): passed. `ruff` on `api` and the PHASE_09 API tests, `mypy` of `api/phase09`: clean (own).
- R13 ✔ Fragment, notes section 31 and the texts for the shared registers are there. See REV-1915.
- R14 n/a Left to the employer.

## WHAT WAS PROBED BEYOND THE TESTS
- All 30 writes: 13 broken bodies each (null, list, broken JSON, NaN, wrong content type, lone surrogate, a number of 5,000 digits, deep nesting), an unknown field, a stale version. Only the deep nesting gave a 5xx (REV-1912).
- Every field of every request body with 23 wrong or extreme values, among them the years 1 and 9999: no 5xx, no answer outside the contract.
- All lists: tampered cursors, filters and page sizes. Only a NUL in the cursor gave a 5xx (REV-1913). `If-None-Match` is always 200.
- Blind count: every answer, list, replay and refusal that a counter without the right to approve can get, before the submit, after it and after the rejection. None holds the book quantity or the warning of the engine. One gap for a person with both rights (REV-1914).

## THE GAPS NAMED IN THE REPORT
Named honestly. The stock list during a blind count, the 403 of `issueBlockedStock` for the planned role, the queries per row and the serial status are all true and described without softening. The report does not say that `uncounted_release_ids` tells the counter after the submit which goods he missed; the notes do, with the reason.

## ISSUES
- **REV-1911 [P2]** `backend/platform_core/dispatch/services/reads.py:245` (engine line, reached through `getShipment`)
  - Problem: `policy.can(caller, action)` is asked without a record, so a grant for one org unit counts. Everything else in PHASE_09 asks for a GLOBAL grant. A person who may read everywhere and may confirm only in one unit sees the masked name of the receiver.
  - Repro: `qa_inspector` GLOBAL plus `commercial_officer` with scope ORG_UNIT. `GET /dispatch/shipments/{id}` gives `receiver_name_masked: "س*** ر***"`; `POST …/confirm-customer-receipt` by the same person is 404. Without the second role the name is null.
  - Expected fix: ask with the global record scope, as `count_views` does (`P.can(caller, action, GLOBAL)`).
  - Regression test required: this person gets null.
- **REV-1912 [P3]** `backend/platform_core/api/phase09/common.py:79` (`request.data`; shared, not made by this step)
  - Problem: a JSON body with 20,000 nested lists (40 KB) ends in `RecursionError` and 500 instead of 400. All 30 writes; `POST /warehouse/locations` of PHASE_06 does the same. Only for a signed-in person with the permission; nothing is written and the body shows nothing internal.
  - Repro: `POST /dispatch/shipments` with `"["*20000 + "]"*20000`.
  - Expected fix: one place for the whole API, a JSON parser that turns `RecursionError` into 400.
  - Regression test required: one write, 400.
- **REV-1913 [P3]** `backend/platform_core/api/pagination.py:73` (shared; `except` does not catch `DataError`); new here for `listFgStock`, also `listFgLocations`
  - Problem: a cursor whose position holds a NUL ends in 500. The module promises 400 for every tampered cursor. Lists ordered by a text column are affected.
  - Repro: `GET /fg/stock?cursor=cD0lMDA=` (`p=%00`).
  - Expected fix: refuse a position that `storable` refuses, in `decode_cursor`.
  - Regression test required: 400 with `INVALID_CURSOR`.
- **REV-1914 [P3]** `backend/platform_core/api/phase09/stock_views.py:38-43`
  - Problem: the makers are compared per count, but two counts of one location may run at once. A person with both rights who has an own OPEN count of the location reads `expected_qty` in the submitted count of somebody else, and then counts.
  - Repro: `wo` and `wo2` submit a count of location A (books 7). `all` starts a count of A and calls `getFgCount` on the first one: `expected_qty` = 7.
  - Expected fix: also hide it from the makers of an OPEN count of the same location, or name it in notes section 31 beside the gap of the stock list. Both belong to the same question of the matrix, because today the same person can read the stock list.
  - Regression test required if it is hidden.
- **REV-1915 [P3]** `backend/platform_core/api/phase09/common.py:8-10`, notes sections 18.3 and 31
  - Problem: the text says that a refusal (4xx) is the stored answer of its key. That is true only for refusals of the engine. A wrong shape (400), 404 by scope and the checks of the headers come before the key is claimed, so the same key with a corrected body then runs.
  - Repro: any write with an extra field (400), then the right body with the same key: 200 or 201.
  - The behaviour is safe, and "a new key after every refusal" stays right for page 26. Expected fix: one sentence in both places. No test required.

## EMPLOYER ATTENTION
- (بدون فوریت، همراه با تصویب ماتریس دسترسی) در «شمارش کور»، انباردار عدد دفتری را در خود شمارش نمی‌بیند، ولی می‌تواند آن را در فهرست موجودی ببیند. آیا هنگام شمارش، موجودی آن محل از او پنهان شود؟ پیشنهاد: بله.
- هیچ‌کدام از این عملیات هنوز در سامانه برای کسی باز نیست. پذیرش نهایی (R14) با شماست.
