VERDICT: PASS
PHASE/STEP: PHASE_07 / 07.3 part A — pure production engine (WORK AHEAD, phase not formally started)    COMMIT: 2c03b17 (parent ba99835)
REVIEWER: aleekhan-reviewer (independent, read-only on code), round 1, 2026-12-22, cloud-vm (no PostgreSQL, ALEEKHAN_PRIVATE_DIR not set).
MEANING: the rules without a database are good enough to build part B on. It closes no acceptance case, does not pass step 07.3, does not start PHASE_07 and opens no Gate. No P0/P1 is open. Two P2 (REV-0931, REV-0932) must be settled before `releaseWorkOrder` is built in part B; five P3 are open.

CHECKS:
- R01 ✔ `git show --stat 2c03b17`: new package `production/`, its tests, PHASE_07 documents, planned contract, this report, one register file in control/decisions/. handoff/, PROJECT_STATUS.json and openapi-draft.yaml untouched. No existing module imports the package.
- R02 ✔ Open decisions are an explicit `Policy`; without one the engine answers RULE_NOT_APPROVED (policy.py). No factory value assumed; offline limits not given = every event to the queue (re-run). N7-1 and N7-5 (a) agree with the engine; the employer cards themselves are not in the repository, only the register entry.
- R03 n/a No table or migration in part A. Concurrency and triggers are not evidenced.
- R04 ✔ (engine half) atomic, append-only, permanent keys: see BREAK ATTEMPTS. Outbox and audit belong to part B.
- R05 ✔ Unit, property and mutation tests re-run. No golden test with factory figures (none approved, disclosed). Limits: REV-0931, 0932.
- R06 ✔ (contract) planned test 27 passed; 12 new reasons in contract, golden file and discovery. Gap: REV-0934.
- R07 n/a No UI.
- R08 ✔ secret_scan findings=0; synthetic data only; refusal texts carry no person or serial.
- R09 ✔ No Django import and no foreign write in `production/`.
- R10 n/a No integration.
- R11 n/a No ops change.
- R12 ✔ Re-run: ruff pass; mypy 508 files; both engine files + planned contract 152 passed (125 + 27, as reported); backend without DB 879 passed, 6 skipped, as reported; property file at 6 times the runs 17 passed. My wider selection (`not django_db`, without `not perf`) also ran one PHASE_05 performance test, which failed because it needs PostgreSQL; the log shows that perf was left out.
- R13 ✔ Discovery 7, 8 and the contract updated. Stale lines: REV-0937.
- R14 n/a Left to the employer at Gate time.

BREAK ATTEMPTS (own throw-away scripts, not in the repository):
- 1 500 random orders of 120 commands, 3 routes (parallel paint/stamp, strip to handles to pieces, gate as last operation), legal and illegal commands, all recomputed from the entries. Nothing broken: good output of the last operation never above the order; net receipts ≤ good; balances = entries, none negative; split and merge conserve every operation and bucket; a CLOSED order took no quantity on STANDARD batches; completing rework never raised the creditable quantity; a refused command changed nothing.
- 8 596 replays of an earlier accepted command (postings, dispositions, receipts and their reversals): no change of state.
- 4 000 runs with individual bags on 2 – 3 parallel branches, scrap at any place, with and without replacement: waiting units on every edge, attainable and final quantity equal the physical bags each time. The REV-0915 example gives the right answer.
- Offline: same id once; other content rejected; same device number, older time, wrong clock, work after CLOSE go to the queue.

RELEASE CHECK AGAINST TC/01 (the main practical risk), 32 route forms tried:
- Accepted: all four families as one line without parts; bag, belt, shoe and pocket routes whose operations name their part (handles 2, uppers / linings / soles 2, zip and pocket sub-assembly, keeper on strap, left and right parts, gate on a part, paint and stamp in parallel, optional steps skipped).
- Reasonable refusals: several last operations; work on one of two handles after assembly (passes when recorded on the whole bag); 5 slots onto 2 faces (passes with a joining step of quantity 1).
- **Not reasonable:** a whole-product first step (BAG-010, SHOE-010, common cutting) before work on parts. TC/01 starts every family this way. See REV-0931 and REV-0932.
- Judgement: no route is counted too high, and engineering can correct each one, so this is no P1. As it stands, many real packages would be stopped or need a change after release (ECR / ECO). How many is unknown.

ISSUES:
- REV-0931 [P2] backend/platform_core/production/route.py `build_route` (OPERATION_ON_BUILT_IN_PART), `_shared_pairs` (OPERATION_UNIT_UNCLEAR) — an operation without a part is always taken as the finished, assembled product, also at the start of the route. Ordinary routes are refused with a wrong explanation ("one of several parts already built in"), while discovery 7.2.1 promises only a warning for "operations before work on parts". — repro: prep (no part) → cut body (1) and cut handle (2) → assembly → QC → pack: refused. The same for prep → uppers (2) / linings (2), which concerns every shoe, and for a belt sheet lamination before keepers (2). Two WAIT steps without a part (edge drying of body and of handle): OPERATION_UNIT_UNCLEAR. — workarounds that pass: name the part on each operation, or kind SETUP for a material check. — expected fix: before anything was put together, treat a whole-product step as a material set (like the strip), let WAIT take the part of its predecessor; or keep the refusal with its own reason that says what to correct. Correct 7.2.1 either way. — regression test required: the TC/01 routes of all four families, as one line and with parallel part work, as named release cases.
- REV-0932 [P2] same place, `_shared_pairs` / `_sections` — if all quantities are 1, the same route is accepted but body and lining count as the **same** unit. — repro: prep (no part) → cut body (1), cut lining (1) → assembly, 10 kits; spoil 1 body and 1 lining. 9 bodies and 9 linings exist, the engine refuses the 9th lining and the 9th bag; attainable = 8. Without the prep step it says 9. The release shows OPERATION_WITHOUT_PART, but nothing says that good pieces will be blocked. The property tests cannot see it: the arbitrary-graph test takes its sections from the engine. Not P1: too low, never too high, with a warning. — expected fix: with REV-0931; at least show the sections found at release for confirmation. — regression test required: this example, and an oracle that decides from the parts, not from `route.sections`, which pieces are one unit.
- REV-0933 [P3] book.py `decide_route` — discovery 7.2 wants the choice before the first quantity of the operation **and its section**; the code looks only at the operation. — repro: cut → a, optional b → join; b skipped, cut 10, scrap 1 at a, then b set to EXECUTE: accepted, b may record 10 although 9 units exist, P07-INV-19 is broken. The finished quantity stayed right in my run. — expected fix: refuse when any operation of a new or changed section has quantity. — regression test required: yes.
- REV-0934 [P3] offline.py `OfflineEvent`, docs/api/planned/phase-07.yaml `OfflineEvent` — scrap captured offline cannot carry `passed_operation_ids`; inside a section it goes to the queue whenever the place is not clear. Safe, but nowhere stated. — expected fix: add the field, also to the content hash, or state the limit. — regression test required: offline scrap in a section.
- REV-0935 [P3] route.py `check_release` — alternatives are tried, skipping an optional operation is not. — repro: gate → pack, tag → optional closing step: released, but a batch that skips it gets LAST_OPERATION_UNCLEAR. — expected fix: also try each optional operation skipped and warn. — regression test required: yes.
- REV-0936 [P3] book.py `creditable_first_pass` against discovery 7.4 — the text counts the first arrival of a unit in GOOD, the code never counts a reworked unit: 8 good + 2 good after rework gives 8, by the text 10. No double credit in either. — expected fix: one wording, settled with N7-2; until then the text should say what the code does. — regression test required: this example.
- REV-0937 [P3] stale text — REPORT.md and REPORT.json: commit PENDING, N7-1 PROVISIONAL, N7-5 "being asked", control/ "not changed"; discovery lines 117, 121, 480 and 495 still show both as open or provisional. — expected fix: with the next commit. — regression test: none.

EARLIER ISSUES:
- REV-0915 closed for real same-unit work (oracle, own run). What is left of it is REV-0932.
- REV-0916 rule closed (`locks.lock_order`, tested); the concurrency tests stay open for part B.
- REV-0918 closed in the engine. REV-0920 closed.
- REV-0917 still open: DECISION_LOG was not changed by this commit.

FOR PART B: `create_batch` has no key of its own, so the service must make a repeated request harmless. Before the pilot, run the release check over all released packages and report the number refused.

EMPLOYER ATTENTION:
- این بخش فقط قواعد محاسبه است؛ هنوز صفحه یا پایگاه داده‌ای برای تست شما ندارد. فاز ۷ هم رسماً شروع نشده است.
- پیش از پایلوت، مهندسی باید در مسیر تولید هر محصول مشخص کند هر عملیات روی کدام قطعه است (بدنه، دسته، رویه و ...). بدون آن، سامانه شروع بعضی سفارش‌ها را نمی‌پذیرد.
- طبق انتخاب ثبت‌شده برای N7-5، مهارت افراد خط پایلوت باید پیش از روز اول ثبت شود؛ بدون آن، عملیاتی که مهارت می‌خواهد شروع نمی‌شود.
- تصمیم‌های N7-2، N7-3، N7-4، N7-6 و DEC-018 هنوز باز هستند و یکی‌یکی از شما پرسیده می‌شوند.
