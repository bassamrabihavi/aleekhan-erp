VERDICT: PASS (advisory; work-ahead, PHASE_09 is not formally started, DEC-036 open)
PHASE/STEP: PHASE_09 / 09.5 part B   COMMIT: 043be848 (base d7453b9b), report 93e0cf91, reviewed at f926ce7d
REVIEWED: 2026-12-25, detached worktree at f926ce7d, throw-away databases. Findings REV-1921 to 1932: 5 x P2, 7 x P3, no P0/P1.

CONDITION: REV-1921 to 1925 have to be closed before any migration seeds `fg.stock.read`, `fg.count.manage` or `dispatch.shipment.read`. Until then both pages are closed for everybody in the product. This is the reason why P2 findings about untrue or missing information do not make this a REWORK.

## CHECKS
"Own" = run by the reviewer in the worktree. "Log" = read, not repeated.

- R01 ✔ `git show --stat 043be848`: frontend, its tests, fidelity spec and evidence only. No backend, migration, `handoff/` or `control/` change. «افزودن نمونه» and «صدور فاکتور» are not built.
- R02 ✔ No business rule in the browser. Its few checks (short count, lower total, reason for another day) only explain what the server decides again.
- R03 n/a No migration.
- R04 ✔ with REV-1925. Own E2E: the lost departure and the lost plan are repeated with the same key and write once; after a refusal (400, 409, 412) the key is new. The key is not bound to `If-Match`, as in the API.
- R05 n/a No engine change.
- R06 ✔ Every write carries `Idempotency-Key`, and `If-Match` where a record has a version (`queries09.ts:85`). Answers are checked against guards; a missing quantity is a contract error and not 0. `test_api_phase09_store_flows.py` own: 16 passed.
- R07 ✔ with REV-1921 to 1923 and 1926 to 1931. Own E2E 21 passed + 1 passed with the backend stopped; the spec has 25 axe checks; four widths looked at, also dialogs and a location code of 32 characters.
- R08 ✔ with REV-1924. Own: no access before the seed, no call and no menu entry; denied actions are visible, disabled and explained. The receiver is shown masked only. Secret scan own: 0 findings. All data synthetic.
- R09 ✔ The page calls `/fg` and `/dispatch` only. QC is played by the test seed, and the report says so.
- R10 n/a No import. The page says that the Rahkaran numbers are typed and not compared.
- R11 ✔ for what applies. Lists are paged. One chunk is over 500 kB (named in the report).
- R12 ✔ Own: lint and typecheck clean, vitest 250 passed, E2E 21 + 1, fidelity enforced at 95 passed. The seed refuses any database not named `test_…`. See REV-1930 for the phone screenshots.
- R13 ✔ with REV-1932. Notes section 33 and the fidelity README are updated.
- R14 n/a Left to the employer.

## THE NUMBER OF THE FIDELITY RUN
Own run at f926ce7d: page 26 97.1 / 96.4 / 96.7 / 95.6, page 27 96.3 / 95.6 / 96.0 / 95.2. The same as reported.
- The boxes of page 26 were drawn over the mockup: they lie on its panels, also where that costs points. `p09_fit_css.py` gives the committed CSS, `p09_hand_specs.py` gives the committed specs. `page-27.json` is unchanged by this commit, and so are scoring and threshold.
- The labels that must not be built stay required and are counted as missing.
- Only 1440 has a mockup. The other three widths are measured against assumptions. The report says so.
- Page 27, alerts cut to one finding: acceptable. The panel names the full number and where it is («N مورد در بررسی کامل»), and the dialog lists all. Page 26 does the same without saying so: REV-1926.
- Page 24 (94.8 at 1180) belongs to PHASE_06 and is not judged here. Not measured without this commit, so its cause stays the opinion of the implementer.

## SHARED PARTS
`AppShell` (top bar for `/fg/`), `ProductionChips` (chip 26 is a link now, with the title of the mockup) and `nav.ts` change nothing for a page without the right. All changed CSS is under `p3page--ph9` or `p9…` classes that no other page uses; the removed `.p6alerts__more` has no user left.

## ISSUES
"Probe" = a temporary test in the worktree, not kept.

- REV-1921 [P2] `FinishedGoodsPage.tsx:102`, `:270`; `DispatchPage.tsx:87` — **an old figure looks current.** When a later read of the summary fails, the KPI cards and the ring keep the old number without any mark, although the lists carry one and «کنترل داده‌ها» promises «—». After every write the summary is read again, so the case is: goods leave, the read fails, the old stock stays. `Flow` and `Precheck` read their queries in the same way (by reading).
  Repro (probe): summary 200 with 8 pieces, create a location, summary 500 → card still «۸», ring «۱۰۰٪», no stale badge. Page 26 only gets the general line in the alerts, page 27 nothing. Fix: when `isError` with old data, or older than `STALE_AFTER_MS`, show the badge or «—»; the same for the two panels. Test: the repro on both pages.
- REV-1922 [P2] `FinishedGoodsPage.tsx:258`, `:267-281` — **«هشدار بازی نیست» can be false.** The panel reads the first 10 counts, newest first, and counts the waiting ones there. A count that waits behind ten newer ones is not seen, and the number «N شمارش در انتظار تأیید است» is that of one page.
  Repro (probe): 10 approved counts on page one, a submitted one on page two → «هشدار بازی نیست». Fix: a figure in `getFgSummary` or a state filter of `listFgCounts`; until then say «در ۱۰ شمارش آخر» and never «هشدار بازی نیست» while there is a next page. Test: the repro.
- REV-1923 [P2] `deliveryDialogs.tsx:182`, `:202` — **a second result or a correction drops the name of the receiver without a word.** The server stores a new result with the name of that request only. The form keeps the old proof with a checkbox, but does not say that the name goes. A person without `platform.document.read` also starts with that checkbox off (`:159`).
  Repro (probe in the real stack): 4 pieces with a name → «گ*** س***»; then 5 + 2 without a name → the row «گیرنده» is gone. Fix: show the recorded masked name in the form and say that it has to be typed again to stay, or let the API keep it. Test: both dialogs.
- REV-1924 [P2] `p9pickers.ts:33`, used by `CountEntry` in `fgDialogs.tsx` — **the count dialog itself loads the book quantity.** To list the goods it asks `/fg/stock`, and the panel behind it asks `/fg/stock?serial_id=…`. Both answers hold `on_hand_qty` of the location that is being counted, before the first line is written. The screen does not show it. The report names only that a counter can look at page 26.
  Repro (probe in the real stack): start a count of the place with 2 pieces; the browser receives `"on_hand_qty":2` for it. Fix: a list of goods without quantities from the API, and decide with the matrix what a counter may read while his count is open. Test: no answer that the count dialog asks for has a quantity of the books.
- REV-1925 [P2] `queries09.ts` (`useCommand9`), `CountDialog` in `fgDialogs.tsx` — **after a lost answer a count can stay wrong, and the note about it is hidden.** The key of a lost attempt is kept for its content. If other content is written in between, the first content sent again is answered with the stored result and writes nothing. `CountDialog` has no `Replayed`; the note stands on the page behind the modal.
  Repro (probe): count 5 (answer lost, stored), then 6, then 5 → the first and the third request have the same key, the line stays 6, the fields are cleared, no note in the dialog. A blind count with 6 instead of 5 then goes to approval. Fix: forget the kept keys of a path when another write to it succeeds, and show `Replayed` in every dialog of page 26 that stays open. Test: 5 / 6 / 5.
- REV-1926 [P3] `FinishedGoodsPage.tsx:280` — with an open discrepancy and a waiting count, the alert about receipts without a Rahkaran number is left out and nothing says so. Repro (probe): all three open → two lines. Fix: name the rest («و N مورد دیگر»). Test: three alerts.
- REV-1927 [P3] `queries09.ts:128`, `deliveryDialogs.tsx:99`, `:104` — without an answer of the eligibility check, «همین حالا» silently uses the clock of the PC, which `serverNow` is there to avoid. A PC that is late records a wrong departure. Repro (probe): eligibility 500 → the departure is sent with the PC time. Fix: no «همین حالا» until the time of the server is known, with the reason. Test: the repro.
- REV-1928 [P3] `deliveryDialogs.tsx:135`, `dispatchDialogs.tsx:407`, `DispatchPage.tsx:221` — `refused_qty` also has the counted pieces of a departure that was recorded by mistake. The screen calls them «نپذیرفت» / «پذیرفته‌نشده», and the step «تأیید مشتری» becomes «ثبت شد» when nothing is on the way, also if no customer ever answered (by reading, with `_judged` in `services/deliveries.py`). Setting the 2 to 0 in a correction is refused with a text that does not explain it. Fix: say in the form how many come from a wrong departure; tick the step only with a `delivery`. Test: a shipment with a returned wrong entry.
- REV-1929 [P3] `MoveDialog`, `phase09.css` — a long location code makes the dialog 51 px wider than its box at 390 px; the end of the code is cut. Repro (probe): code of 32 letters. Fix: `overflow-wrap: anywhere` for codes in the lead text of the dialogs. Test: a long code in `shots9`.
- REV-1930 [P3] `phase09-helpers.ts` (`shots9`) — the committed phone screenshots are taken while the shell still moves: the content is 347 to 373 px wide instead of 390, different in each picture. Settled it is 390 (measured own), so the page is right and the evidence is not. The pictures also carry the build 9c9ff91f, not 043be848. Fix: wait until the layout is still, as the fidelity run does; take them again with the next change.
- REV-1931 [P3] `phase09-fit.css` (max-height of the table at 390) — on a phone the main table is a window of 150 px: page 27 shows 150 of 1150 px, page 26 cuts its first card. The method is that of page 24 and part A. All rows can be reached (scroll, keyboard), but there is no hint. No mockup asks for it at 390. Fix: no height limit below 600 px, or a visible hint; judge it together with page 24.
- REV-1932 [P3] documentation and focus — (a) notes section 33 say that the counter sees no column at all for `expected_qty: null`; after the submit he sees the column with «به شمارنده نشان داده نمی‌شود» (the screen is right, the note is not). (b) After a pick with the keyboard the button that opened the dialog is gone and the focus falls to `<body>`; Tab and Escape still work (shared `Dialog`). Fix: correct the note; give the focus to the dialog below.

## EMPLOYER ATTENTION
- شمارنده‌ای که مجوز خواندن انبار دارد، عدد دفتری را می‌تواند ببیند. هنگام تصویب ماتریس مجوزها باید تصمیم بگیرید. پیشنهاد: تا پایان شمارش، عدد همان محل برای شمارنده پنهان بماند.
- طرح صفحه‌های ۲۶ و ۲۷ هنوز پیش‌نویس است و فقط برای اندازه ۱۴۴۰ نمونه دارد. اندازه‌های دیگر فرض ماست و باید آن‌ها را ببینید و تأیید کنید.
- برداشت و خروج تا تصمیم DEC-019 بسته می‌ماند.
