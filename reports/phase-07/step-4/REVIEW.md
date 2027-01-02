VERDICT: PASS

PHASE/STEP: PHASE_07 / 07.2 part B, 07.3 and 07.4 part 12, with the merge of PHASE_06 up to ad6651a (step review, not a Gate), review round 7. COMMIT: 9ed4494d, judged as `git diff 7bfb88d9 9ed4494d -- backend docs ops control`.

No P0 or P1. Five P2 and seven P3. **PASS means: this part is sound enough to go on with. It does not mean that 07.2, 07.3 or 07.4 may be recorded as complete:** see "What is still missing". REV-2141 to REV-2144 come first; REV-2145 before the system is used with real orders.

Why no P1: the stock of the warehouse is never touched, Production can never use or ask back more than was counted, and the wrong figures found err to the low side. They refuse something true; they do not allow something false. REV-2143 is the one exception, and it gives no quantity.

## CHECKS (round 7)

**1. Merge of PHASE_06.** OK. `git diff ad6651a 9ed4494d` is empty for engineering, planning, warehouse, 0064 and the HTTP layer of PHASE_04 and 06. 0700 follows 0064; matrix 7.0 starts from 6.4 for the two managers, the two engineering roles stay on 6.4. Production reads no time standard, so the style groups change nothing in it. Tests of 0064, matrix and the way back rerun.

**2. Stock.** OK. Production only reads `warehouse_stock_ledger`; its two links are foreign keys. One ISSUE entry gives one delivery (UNIQUE and trigger).

**3. Balance.** Rerun of the random model of the implementer (6 seeds) passes, but that model deducts as the code does and so cannot see REV-2141. Own cases:
- use, waste, mirror, request, cancelled request, return with and without a request, as a remnant, return reversed before and after its event: right.
- short count that the warehouse then corrects; a delivery taken back before its count: **wrong, REV-2141**.

**4. Two sessions.** OK. Every command takes the lock of the audit chain first, so they run one after another. Own pairs: return of the warehouse against use, both orders (first 8 then 7 of 12: the use is refused; the other order leaves −3, shown as `overdrawn_qty`, known as P07-C-11); count against the event of another delivery; retiring an item against its use. The 8 race tests of the material and the service races rerun.

**5. Events.** OK with REV-2145 and REV-2148. RETURN before ISSUE, each again and again: one delivery, no second effect. Lost events block and hide nothing, as written.

**6. Rights and line scope.** OK. Own probe with all 30 roles except the hall screen on the three reads: only line supervisor, production manager, warehouse officer and warehouse manager (all others 403). The supervisor of line 2 cannot count for a batch of line 1, use there or take its entries back; line 1 cannot use or return a delivery named for line 2 only. A request on a delivery named for both lines can be cancelled by either supervisor (by design). Who issued does not count, also by SQL.

**7. Closing.** OK. An open request and an uncounted delivery stop it; the open request also in the database. After the closing: REV-2147.

**8. Measured or calculated.** `getBatchMaterialUse` is right: `CALCULATED` with null for use and waste. The list of deliveries is not: REV-2146. No waste figure, percentage or reason is seeded or invented; the list of measured items is empty after the migration, and nobody can fill it.

**9. Two operations beyond the contract.** Justified: without `getBatchMaterialUse` nobody finds an entry or sees the label of DEC-122, without `reverseMaterialConsumption` a wrong entry stays for good. Rights and window are those of every other correction. Both are in the contract.

**10. Strict readings.** They can stop normal work: REV-2142, REV-2144, REV-2145.

**11. Pause reasons.** OK. Exactly the five of the employer, ACTIVE, source DEC-119 with his time, `outside_operator_control` NULL, in no figure of a person; the way back is refused once one was changed (tests rerun).

**12. Earlier issues.** REV-2101, REV-2102, REV-2105 closed (tests rerun, diff read). REV-2103 closed on the server; page 28 belongs to step 5. REV-2104: the old sections are right, the same fault is back: REV-2152.

- R01 OK. R02 OK with REV-2144 (readings not in the register). R03 OK: back and forward rerun. R04 OK with REV-2141, REV-2143. R05 OK. R06 OK. R07 n/a here (step 5). R08 OK, doubles only, no personal data in the new events. R09 OK: only own tables are written; the task goes through the service of its owner. R10 n/a. R11: REV-2150, load not measured. R13: REV-2152. R14 left to the employer.
- R12, run by me on a private copy, own databases `test_r7h_*` (dropped), all passed: material, its races and HTTP, reasons, late stops, matrix, schema 89; migrations of PHASE_07, style groups, engine, rules, start for, stand-in, orders, stops, planned contract 279; HTTP contract of PHASE_07, NUL, shifts over HTTP, service races 79; own probes 28 cases. ruff and format clean.
- Only read in the logs (exit 0, `logs/part12`, `logs/merge0064`): round trip (49 023 lines, difference empty), roles of the database (375), mypy, makemigrations, secret scan, contracts and route parity (1301; 6960 and 1 failure, corrected and rerun), privacy (186; 357), database rules (62), PHASE_06 services (87), migrations of 03 to 06, the other service tests, frontend.

## What is still missing before each step can be recorded as complete

**07.2 Database**
- REV-2141 in `phase07_material_left`.
- Final numbers of the four migrations; they are still marked temporary and are edited in place.
- The text of `PHASE_07_ERD.md` in `ERD.md`.
- `step-2/REPORT.json` names no commit and describes part A; `step-2/REVIEW.md` judges part A only and has to point to this round for part B.

**07.3 Domain engine**
- REV-2142, REV-2143, REV-2144.
- The employer's answers on the strict readings, and on who names the measured items. Until then no use and no waste can be recorded at all.
- DEC-158 and DEC-159 are still PROVISIONAL.
- Quality and finished goods have no real module behind their ports (PHASE_08, PHASE_09). If the step is recorded without them, this must be written as an accepted limit.
- No golden test with figures of the factory. The phase file asks for an owner and a golden test for every rule: get the figures or write the exception down.
- `step-3/REPORT.json` is PARTIAL and names e981e51.

**07.4 Backend/API**
- REV-2146 to REV-2150, or a written reason to leave each.
- No operation fills the list of measured items (`name_measured_material` has no route). Needed as soon as the employer says who does it.
- Labels, devices and offline conflicts wait for DEC-018, cancelling for DEC-123, earned minutes for the SWU number: list them as left out on purpose.
- Merge of the planned contract into `openapi-draft.yaml`.
- REV-2152.

REV-2145 belongs to 07.6.

## ISSUES (round 7)

- REV-2141 [P2] `backend/platform_core/migrations/0701_phase07_db_guards.py:2850` (`phase07_material_left`, second balance) — what never arrived is deducted twice: once because the count was lower, and again when the warehouse corrects its book with a RETURN, which is its only correction of an ISSUE. — repro (done): (a) issued 12, counted 10, warehouse returns the missing 2: left is 8, although 10 lie on the floor; using 9 is refused. After 2 more were issued and counted, 12 are there and only 10 can be used. (b) 8 counted; a second delivery of 4 from the same lot goes back before its count; that delivery still has to be counted (`uncounted` stays true), and the truthful count 0 puts both rows at −4. It also blocks requests for a return, so it concerns every item, not only measured ones. — expected fix: returns reduce first the part of the lot that was issued but not counted as received; only the rest reduces what is usable. And a delivery that went back whole needs no count, also beside another delivery of its lot. Correct the test model too, so that it starts from what physically lies there. — regression test required.
- REV-2142 [P2] `backend/platform_core/production/materials.py:513` (`accept_issued_material`, `ISSUE_ALREADY_ACCEPTED`) — a count typed wrongly stops the order for good. Nobody can correct it, not even the production manager; the only way out is to issue material that does not exist. — repro (done): 12 issued, 1.2 typed: `MATERIAL_NOT_ACCEPTED`; counting 12 is refused. Report 23.5 says that a count cannot be corrected, not what follows from it. — expected fix: one correction with a reason and another person or the production manager, first count kept, never below what was already used or asked back (as DEC-158 does between lines). Who may is a question to the employer. — regression test required.
- REV-2143 [P2] `backend/platform_core/production/materials.py:227`, `:211` (`OwnMaterial.material_accepted`, `traced`) — material that went back whole before the work began still counts as accepted. — repro (done): both items counted in full, both returned in full, left 0 and 0: the start is allowed and the genealogy data say complete, with lots that were never used. — expected fix: until the first quantity was made, count what came in less what went back; lots that went back whole are not named as material of the batch, or are marked. Leftovers returned later must still not stop anything. — regression test required.
- REV-2144 [P2] `backend/platform_core/production/materials.py:99` (`MaterialRules.uncounted_stops_start`), `production/floor.py:374` (`resume_activity`) — one later delivery, for example an extra metre, stops every new start of the whole order on all lines until it is counted, and nobody who is paused can resume, not even after a personal pause. Likewise cutting cannot begin while the last small item for packing is missing. These readings are ours, they are only in the discovery, not in the register with a number, and the employer was not asked. — repro (done): order counted in full and running, operator pauses for a personal reason, 1 more unit is issued: resume and another start give `MATERIAL_NOT_ACCEPTED`. — expected fix: work that already began is not stopped by a later delivery; put the four readings to the employer with a recommendation and register them (DEC-068). — regression test required.
- REV-2145 [P2, before use with real orders; 07.6] `backend/platform_core/production/integration.py:10` — issues posted before the consumer existed never become a delivery: their events are acknowledged, and the replay command takes dead letters only. Every order with such an issue can neither start nor close. The report says so and moves it to 07.6; no tool exists. — repro (done): events set to ACKED, 0 deliveries, `uncounted` true, start refused. Calling the handler by hand makes them correctly. — expected fix: an audited command that runs `issued` for every ISSUE entry without a delivery, safe to repeat, and a figure of such entries in the health check. — regression test required.
- REV-2146 [P3] `backend/platform_core/api/phase07/material_views.py:93` (`receipts`), `docs/api/planned/phase-07.yaml` (`ProductionMaterialReceipt`, `BatchMaterialItem`) — (a) for an item nobody measures the list of deliveries says `consumed_qty` "0", `waste_qty` "0" and everything available. Today that is every item, and "waste 0" looks measured; `getBatchMaterialUse` rightly says null. (b) `calculated_qty` contains the waste rate of the BOM (`separation_requirements`: net × (1 + waste)) and the contract does not say so; whoever compares it with the real use takes it for the net need. — repro: (a) done, (b) by reading. — expected fix: null for items that are not measured; name the waste rate in the contract. — regression test required.
- REV-2147 [P3] `backend/platform_core/production/materials.py:358`, `:406` (`_still_open`, `issued`) — deliveries without an end: (a) the warehouse can issue to a serial whose order is CLOSED; the delivery can neither be counted nor asked back; (b) a delivery that went back whole stays PENDING in the list of what waits for a count. — repro (done). — expected fix: show both as "nothing to count", or give them a state; tell the warehouse that the order is closed. — regression test required.
- REV-2148 [P3] `backend/platform_core/production/materials.py:431` (`returned`) — goods brought first and the request written afterwards, as happens on the floor: the request stays OPEN, holds the quantity a second time and stops the closing until it is cancelled. — repro (done): 12 counted, 3 returned, then 3 asked back: OPEN, left 6 instead of 9. — expected fix: at the request, point to a return of the same quantity that no request answers, and let him join it or go on. — regression test required.
- REV-2149 [P3] `backend/platform_core/api/phase07/serializers.py:233` (`genealogy`) — `complete` is true although a batch of the order names no material. — repro (done): two batches, the delivery named for one: complete true, one of two batches in `materials`. — expected fix: every batch with quantity, or every live batch, has its lots named. — regression test required.
- REV-2150 [P3] `backend/platform_core/production/preview.py:122` (`start_blockers`) — 12 queries for each batch in the lists of pages 21 and 22 and in the work of the operator. Response times were not measured again. — repro (done): counted for one batch. — expected fix: read the facts for a whole page at once and measure again. — a test with a fixed number of queries.
- REV-2151 [P3] `backend/platform_core/api/phase07/material_views.py:96` (`available_qty`) — two deliveries of one lot each show the same shared rest. — repro (done): 6 and 6 counted, 4 returned without a request, 8 on the floor: both rows say 6. Use is limited correctly; whoever adds the rows gets 12. — expected fix: say so in the contract and never add them on the page, or give the figure of the lot apart. — no test, unless the figure changes.
- REV-2152 [P3] `reports/phase-07/step-4/REPORT.json:4`, `REPORT.md` section 23 — `commit_sha` is 7bfb88d9 and part 12 is "not committed"; the code is 284707f2 and 9ed4494d. Third return of REV-1218. — expected fix: name them. — no test.

NOT CHECKED: pages (step 5; another reviewer), full CI (DEC-083), load, response times, backup drill and rollback rehearsal with the new tables, conversion between units with real items, real modules of PHASE_08 and PHASE_09.

## EMPLOYER ATTENTION (round 7)

این‌ها پرسش است و یکی‌یکی باید پرسیده شود:
۱. اگر سرپرست در شمارش مواد اشتباه تایپ کند، چه کسی اجازه اصلاح دارد؟ الان هیچ‌کس ندارد و آن سفارش شروع نمی‌شود.
۲. آیا کار باید تا رسیدن و شمارش همه مواد کل سفارش صبر کند، یا با مواد همان مرحله شروع شود؟
۳. چه کسی مشخص می‌کند کدام کالاها چرم، آستر یا پستایی است؟ تا آن وقت مصرف واقعی و ضایعات ثبت نمی‌شود.
۴. دلیل‌های ضایعات مواد چیست؟
۵. DEC-158 و DEC-159 هنوز موقت است.

---

# Round 6

ROUND 6 VERDICT: PASS

PHASE/STEP: PHASE_07 / 07.4 parts 10 and 11 (step review, not a Gate), review round 6. COMMIT: 7bfb88d9, judged as `git diff 4d3d5894 7bfb88d9 -- backend docs ops control`.

No P0, P1 or P2. Five P3. REV-1941, REV-1942 and REV-1943 are closed; REV-1944 is closed for part 9 and back for part 11 (REV-2104). Probes and tests ran on a private copy with own databases (`test_r6f_*`, dropped); only this file was changed.

## CHECKS (round 6)

**1. Earlier issues.**
- REV-1941 closed. Own probe: a late stop recorded without an end names a machine stop that begins today; ending it at the moment that one began is refused (`INVALID`, `ended_at`), one microsecond later it is accepted. The same by SQL: `ck_production_downtime_late_machine`.
- The PHASE_05 half (machine released earlier afterwards) is closed for the figures: `performance._stood_then`. What is left: REV-2102, REV-2103.
- REV-1942 closed: helpers, list of users and every list with `search_q` answer 400. Other text filters: REV-2105.
- REV-1943 closed: DEC-160, 161 and 164 are in `policy.APPROVED`, `engine/rules.py`, `GATE_REASON`, the contract and the texts; 158 and 159 stay PROVISIONAL. Their entries in `DECISION_LOG` are on the PHASE_06 branch and were not judged.

**2. Figures of a person.** OK.
- Own model that counts minute by minute, 25 random days: work, up to seven late stops inside and outside his control, with and without a machine, the machine released later or before the stop, voided stops. Worked, excluded and undecided minutes were equal every time.
- DEC-165: of the six seeded reasons only the quality problem stays with the person; `undecided` is 0 (test for each reason rerun). A minute covered by a quality stop and by another stop counts as excluded (by reading).
- Seen, older rule (P07-INV-12), no issue: a stop recorded **in time** that names a machine also takes the minutes of the machine. When that machine is released with a time of yesterday, today falls from 60 to 0 minutes and yesterday keeps the minutes until the release.

**3. Who reads a username now.** As the report says, no more. Probe with every role except the hall screen, three people of one name on two lines; number of usernames seen:
- list of people: owner, planning officer, planning manager and production manager all three; line supervisor only his own line (2, the other supervisor 1).
- presence: line supervisor and production manager. Helpers: supervisor of that line only.
- operator, management viewer, maintenance, Quality and all others: none. Figures of a person and list of shifts carry none. Candidates for a supervisor: production manager only (test rerun).
- New for planning officer, planning manager, production manager and line supervisor: before, they saw no username there.

**4. NUL.** Every collection read of the contracts with every query parameter as `a\0b` and every role (15 024 requests): no `q` answers 500; eight exact filters do: REV-2105.

**5. Migrations.** OK. 0701 and 0702 edited in place, PHASE_07 is not released. Back and forward (`test_phase07_migrations.py`) rerun. An older development database lacks the trigger and keeps NULL for the reasons; the report says it is made anew.

- R01 OK: three small changes outside PHASE_07 (list of people, list of users, shared search), additive and named. R02 OK. R03 OK. R04 OK with REV-2102, REV-2103. R05 OK, no new write. R06 OK. R07 n/a (step 5). R08 OK. R09 OK: `namesakes.py` lies in `workforce`, PHASE_05 does not depend on PHASE_07. R10 OK, doubles only. R11: one query for the list of people (test rerun), response times from the log. R13: REV-2104. R14 left to the employer.
- R12, run by me, all passed: late stops, reasons, start for, stand-in, own line, people 74; database rules, floor races, stops, shifts, boards, rules state, engine, matrix, schema, planned contract 306; HTTP of PHASE_07 (floor, shifts, contract) and the flows of PHASE_01, 02 and 05 115; migrations 3. ruff, format, makemigrations, secret scan clean; mypy clean except for my own probe files.
- Only read in the logs (part 11, exit 0): round trip, roles of the database (360), shared contracts and route parity (5804), privacy (259), PHASE_05 whole (218), PHASE_03 and 04 over HTTP, response times (3), service races, PHASE_07 services not named above.

## ISSUES (round 6)

- REV-2101 [P3] `backend/platform_core/workforce/namesakes.py:39` (`name_mark`) — people with one name still look alike in three cases, because only accounts with status ACTIVE are compared and spaces are compared as typed. — repro (done), two people "زهرا محمدی" of another line, `helpers`: (a) both accounts CREATED, that is before the first sign-in, as most workers will be when the system starts: no mark for either, although the supervisor can choose both; (b) one has no account: no mark for the other one either; (c) one name typed with two spaces, which a page shows as one: no mark. — expected fix: compare with every person in the list who can be chosen (roster ACTIVE, also without an account) and every account that is not DISABLED; treat several spaces as one. — regression test required.
- REV-2102 [P3] `backend/platform_core/production/downtimes.py:282`, `:167` — a late stop that still runs, whose machine is then released with a time not after its beginning, can no longer be ended with any time: `INVALID` on `ended_at`. The supervisor cannot cancel it either (`REVERSAL_WINDOW_CLOSED`); it stays OPEN, and blocks every later late stop of the line, until the production manager cancels it. The text blames the end, and the contract names this case only for the figures. — repro (done): late stop from minute 60 without an end, naming a machine that stands; Maintenance releases it at minute 30; `resolve` with and without `ended_at`. — expected fix: allow the end when the machine was released before the stop (the figures ignore it already), or refuse with a reason that says "the production manager cancels it" and write it in `late_stop_rule`. — regression test required.
- REV-2103 [P3] `backend/platform_core/production/performance.py:118` (`_stood_then`) — a late stop that gives no minutes any more looks like any other in the list, and nobody is told; the minutes of the person fall without a sign. The report says so itself (21.2, 1). — repro (done): excluded minutes of the day 120, after the release 0, the row of the stop unchanged. — expected fix: a field in `listProductionDowntimes`, for example "its machine did not stand then", shown on page 28, so that the production manager can void it and record the right one. — regression test required.
- REV-2104 [P3] `reports/phase-07/step-4/REPORT.json:4`, `REPORT.md` section 21 — `commit_sha` is 5d8d6863 and part 11 is "not committed when written"; the code judged is 7bfb88d9. Same fault as REV-1218 and REV-1944. — expected fix: name 7bfb88d9. — no test.
- REV-2105 [P3] `backend/platform_core/api/phase02/identity_views.py:911` (`value`), `phase02/commercial_views.py:94` (`external_po_number`), `phase03/eng_views.py:1213` (`jig_type`), `phase04/material_views.py:55` (`material_kind`), `phase01/document_views.py:77` (`entity_id`), `phase06/import_views.py:92` and `:176` (`source_code`), `phase06/stock_views.py:122` (`lot_no`) — a NUL gives 500, the same fault as REV-1942. Older than this change and not in its scope. — repro (done): GET with `?value=a%00b` and so on. — expected fix: one check for all query parameters in one place, for example in the base view, 400 `INVALID`. — regression test required.

NOT CHECKED: pages (step 5), full CI (DEC-083), load, reads with an id in the path for NUL, the DECISION_LOG on the PHASE_06 branch, real modules of PHASE_08 and PHASE_09.

## EMPLOYER ATTENTION (round 6)

- پاسخ شما درباره دلیل‌های توقف اجرا شده است: فقط دقیقه‌های «مشکل کیفیت» در آمار خود فرد می‌ماند.
- وقتی دو نفر هم‌نام باشند، نام کاربری آن‌ها کنار اسمشان دیده می‌شود. سرپرست خط (فقط خط خودش و نتیجه جست‌وجوی نیروی کمکی)، مدیر تولید، مدیر و کارشناس برنامه‌ریزی و مدیر سیستم آن را می‌بینند.
- دو قاعده هنوز موقت است و پیش از تأیید نهایی فاز، نظر شما را می‌خواهد: برگرداندن شمارش اشتباه بین دو خط (DEC-158) و ثبت دیرهنگام توقف خط (DEC-159).

---

# Round 5

ROUND 5 VERDICT: PASS

PHASE/STEP: PHASE_07 / 07.4 parts 7 to 9 (work ahead, not a Gate), review round 5. COMMIT: 4d3d5894, judged as `git diff 624015da 4d3d5894 -- backend docs ops control`.

No P0 and no P1. One P2 (REV-1941, a rest of REV-1217) and three P3. DEC-160, DEC-161 and "Late stop entered wrongly" are APPROVED (employer cards 2026-12-30, register) and the code follows them. DEC-158 and DEC-159 are still PROVISIONAL. Probes and tests ran on a private copy with own databases (`test_r5d_*`, dropped); only this file was changed.

## CHECKS (round 5)

**1. Earlier issues.**
- REV-1215 closed: `_within` counts both kinds; both orders tested (rerun).
- REV-1216 closed: own random walk, 8 seeds of 140 tries (cut, paint, stamp, undo on both sides, give, take, dispute, send back), 48 counts sent back while running, 8 of them larger than their own count. After every step the handed sets were between 0 and what the sender made and the receiver never used more than came; at the end nothing stayed on the receiving line. The limit "right count is zero" is stated openly.
- REV-1217 **not fully closed**: closed for a stop recorded with its end, open for one recorded without: REV-1941.
- REV-1218: the sections name their commits, the JSON is behind again: REV-1944.

**2. Own line (DEC-160).** OK. Start, rework and resume check it behind the locks; there is one place that creates an activity (`floor.py:238`). An operator cannot start for or together with a helper, and a helper cannot start for a local (probe: refused). Moved, lent, ended and not begun assignments, no line, supervisor of another line: tests rerun.

**3. Absent supervisor (DEC-161).** OK. Production manager only, written reason, only while a handover waits; not who handed over, not a production manager, not a disabled account. Named and named back again: works, the audit has both. Withdrawing against naming, both orders: the second gets `VERSION_CONFLICT`; naming against deciding: race test rerun. By SQL the reason cannot be changed and the four columns cannot be cleared.

**4. Voiding a late stop.** OK. Production manager only, once, reason, version; the first entry stays; the figures leave it out (every reader of the table checked). A stop ended by the line at the same moment is voided afterwards; two new stops for the freed time: one is refused. By SQL: no DELETE, no insert as VOIDED, no change afterwards.

**5. Two reads.** Rights OK: another line and an operator 404, production manager 403; planning manager, planning officer, owner_admin and maintenance officer 403 (probe). At most 20 names, wildcards are plain text, the searched words are not in the access log. One fault: REV-1942.

**6. Idempotency.** OK: replay gives the same answer, one audit row and one event (tests rerun). After the stored answer is gone a repeated versioned command gets 412 and changes nothing, as in the earlier rounds.

**7. Migrations.** OK. `sqlmigrate` of 0700 as one step and as single steps: identical forward (648 lines) and back (50). 0703 to 0063 and forward again: dumps identical (47 578 lines), no `phase07_` object left at 0063. The merge parts fit: 0700 follows 0063, matrix 7.0 starts from 6.3 (matrix tests rerun).

- R01 OK. R02 OK: readings of ours are listed for the employer. R03, R04 OK with REV-1941. R05 OK. R06 OK. R07 n/a here (step 5). R08 OK with REV-1942. R09 OK. R10 OK, doubles only. R11: load not checked. R13: REV-1943, REV-1944. R14 left to the employer.
- R12, run by me, all passed: own line, stand-in, start for, late stops, send back, interfaces, stops, shifts, boards, people 157; floor races, guards, matrix, schema, engine, floor services, HTTP, planned contract, migrations of PHASE_07 336; corrections, other races, guard flows, approvals, display, held pieces, route parity 5598. ruff, format, mypy (618 files), makemigrations clean.
- Own `db_roundtrip.sh`: ended by my own time limit after the way back to 0063 had passed, so its final comparison is taken from the log.
- Only read in the logs (part 9, exit 0): `roundtrip.log`, `roles_check.log` (360), `contracts.log` (6746), `privacy.log` (188), `schema_matrix_all.log` (231).

## ISSUES (round 5)

- REV-1941 [P2] `backend/platform_core/production/downtimes.py:157` (`_at_that_time`, called only when the stop is recorded; `_end` at 248 does not), `backend/platform_core/migrations/0701_phase07_db_guards.py:2527` — a late stop recorded **without** an end may name a machine stop that begins later; when the line then ends it before that machine stop began, nothing checks again (the trigger is AFTER INSERT only). The figures are read from the machine stop, so another day changes. — repro (done): machine stop since today's shift began; production manager records a late stop two days ago, no `ended_at`, naming it; supervisor resolves it with `ended_at` = start + 5 minutes: accepted, and today's `excluded_min` of the worker goes from 0 to 60. Voiding the stop puts it right. — expected fix: when a late stop with `machine_downtime_id` gets its end, require the overlap with [started_at, ended_at), in the service and in the database (also on UPDATE to RESOLVED). — regression test required.
- REV-1942 [P3] `backend/platform_core/production/startfor.py:61` (`helpers`) — a NUL character in `q` gives 500 (`DataError`), the class of fault REV-1028 closed. — repro (done): GET `/production/lines/{id}/helpers?q=a%00b` as supervisor of the line: 500. `getStartNeeds` answers 400. — expected fix: 400 `INVALID` on `q`, for example with `storable` (`api/parsers.py:29`). By reading only, not tried: `q` of the list of users (`api/phase01/identity_views.py:77`, not part of this change) looks the same. — regression test required.
- REV-1943 [P3] `backend/platform_core/production/policy.py:90` (`PROVISIONAL`), `production/refusals.py:227` (`UNNUMBERED`), `docs/api/planned/phase-07.yaml:11069` (`own_line_rule`, `supervisor_rule`, `void_stop_rule`), `docs/discovery/PHASE_07_DISCOVERY.md`, `PHASE_07_DECISION_PACKET_DRAFT.md` — the three rules approved on 2026-12-30 still stand as PROVISIONAL without a number, a refusal would name DEC-068, and they are not in the approved-rule registry (`engine/rules.py`). Behaviour is right. DEC-160 and DEC-161 are not in `DECISION_LOG` and the addendum either; voiding has no DEC number. — expected fix: move them to `APPROVED` and the registry with their numbers, give voiding a number, correct the texts, before the Gate. — the existing switch tests follow.
- REV-1944 [P3] `reports/phase-07/step-4/REPORT.json:4` — `commit_sha` is 546f6521 and part 9 (a8efa262) is missing; the three rules are named PROVISIONAL or not at all. Same fault as REV-1218. — expected fix: bring it level with `REPORT.md` section 19. — no test.

NOT CHECKED: pages (step 5), full CI (DEC-083), load, the real modules of PHASE_08 and PHASE_09, the merged parts of PHASE_06 themselves, migrations of 03 to 06, contracts and privacy of other phases (logs only).

## EMPLOYER ATTENTION (round 5)

- هر سه پاسخ شما (شروع کار فقط روی خط خودش، سرپرست جایگزین، ابطال توقف اشتباه) در سیستم رعایت شده است.
- دو قاعده هنوز موقت است و تأیید شما را می‌خواهد: برگرداندن شمارش اشتباه بین دو خط (DEC-158) و ثبت دیرهنگام توقف خط به دست مدیر تولید (DEC-159).

---

# Round 4

ROUND 4 VERDICT: PASS

PHASE/STEP: PHASE_07 / 07.4 part 5 and the goods_decision change (work ahead, not a Gate), review round 4. COMMIT: 624015da, judged as `git diff b1c741d4 624015da -- backend docs ops`. The merge 1945d56f has no conflict and brings nothing in these folders; its two conflicts are in `frontend/`.

No P0 and no P1. One P2 (REV-1215) and three P3. Own probes ran on a private copy with own databases (`test_r7s_*`); only this file was changed.

## CHECKS (round 4)

**1. Earlier issues.** All closed.
- REV-1182: presence, target and cancelling a stop refuse everybody but the production manager after the day (code read, tests rerun).
- REV-1183: the marker and a refusal that was asked about end in the year 9999. `begin` compares only `expires_at <= now`, `purge_expired` only takes what has run out; nothing else reads the column. So other writes keep their 24 hours. New effect: every closed key leaves a row for good. The versioned commands still need a permanent trace before a purge is scheduled; the docstring says so, nothing schedules it.
- REV-1184: every document id gives 400. REV-1163, REV-1165: all four stop writes of PHASE_05 give `COMMAND_CANCELLED`; a release ahead of the server clock gives 400.
- REV-1185: the old sections are corrected, but the same fault is back in section 16: REV-1218.

**2. Count sent back.** OK with REV-1216.
- Random walk, 14 seeds of 110 tries each (cut, paint, stamp, close, hand over, receive, dispute, send back, undo and scrap on both sides), 43 counts sent back: after every step the sum of handed sets was right, never more than the sender made, no operation of the receiver below zero.
- Two sessions: receiving a second handover against sending back the first; sending back against the undo of the sender; a split against sending back: figures right, balances equal the ledger. Use against sending back, and twice at once: race tests rerun.
- Zero count: a dispute, nothing handed over. An activity that already runs counts and scraps nothing after the count went back.
- Day boundary: one microsecond before midnight the supervisor may and the production manager not; at midnight the other way round.
- Database: no DELETE, no change after SENT_BACK, no start as ACCEPTED or SENT_BACK. By SQL, 3 of 3 sets went back although 2 were used; migration 0701 says openly that this limit is a rule of the service.

**3. Late stop.** OK with REV-1217.
- Supervisor, operator and another line are refused; reason, past and first day of the line are enforced (tests rerun).
- Two sessions: late over late, and late over an ordinary stop recorded at the same moment, both `STOP_OVERLAPS`. After a cancellation at the same moment it is accepted. The database refuses an overlap too, for marked stops only.
- Figures of the day follow; overlapping spans are joined, never counted twice. Mark: `recorded_late`, `late_reason`, `recorded_at`, audit; it cannot be removed by SQL.
- The line may end a late stop that still runs with a time inside the past day (tried). The report says that ending stays with the line.

**4. Returned goods.** Decided (per row), posted out and received hold: `posted` 0 or -1 opens nothing; with 5 decided and 3 received the fourth is refused, also as scrap and under a second decision; `returned_qty` below the sum of the rows is refused, a larger one gives no room. One gap: REV-1215.

**5. PHASE_05.** OK: four calls to the other `write`, one new refusal. The changed test keeps its meaning (release in the past, and the future one refused); the count of 65 events stays, the five prefixes left out belong to PHASE_07.

**6. Hook for PHASE_09.** OK: there is no `phase09_factories` on this branch, so `taken_back` only runs the action. Every use was compared with the old text; no check was dropped. It was not tried with PHASE_09 here.

- R01, R02 OK: both new rules are PROVISIONAL (DEC-068), one line each, and refuse when switched off. R03, R04 OK. R05 OK: HTTP repetition of the new writes rerun. R06 OK. R07 n/a here. R08 OK: `line_id` and `status` only narrow what the caller sees. R09 OK. R10 with REV-1215. R11: load not checked. R12 below. R13: REV-1218. R14 left to the employer.
- R12, reruns, all passed: new files and interfaces 63; HTTP, stops, shifts, corrections, certificates, maintenance 102; guards, store, engine, PHASE_05 services, rules, planned contract, boards, approvals, schema 340; races 39; migrations of PHASE_07 (0700 to 0703 back and forward) 3. ruff, format, mypy (608 files), makemigrations clean.

## ISSUES (round 4)

Numbers: REV-1201 to 1214 are used on the branches of PHASE_08, 10 and 11, so these start at REV-1215.

- REV-1215 [P2] `production/interfaces.py:472` (`_within`) — the limit of a decision is counted per `source_kind`. The same decision handed over once as STORE_BLOCKED and once as RECEIPT_REVERSED opens twice its quantity; the book and `_others` also count per kind. The gap is older than this change. The PHASE_08 code on its branch uses one kind per decision, so today nothing reaches it. — repro: two receipts of 2, one reversed; decision REWORK 2; `open_returned_goods_rework` with each kind: both succeed, 4 opened. — expected fix: in `_within` count over both kinds, `source_kind__in=(STORE_BLOCKED, RECEIPT_REVERSED)`. — regression test required.
- REV-1216 [P3] `production/transfers.py:252` — if the receiver sends back first and then takes back a wrong entry of his own, those sets stay on his line for good: the row is SENT_BACK (`STATE_NOT_ALLOWED`), a later count returns only its own number, and the sender gets `UNITS_HANDED_OVER`. In the other order it works. — repro: 5 accepted, 2 used, sent back (3), entry of 2 undone: 2 sets stay, also after a new count of 3 was sent back. — expected fix: say on page 28 and in the contract "first take back wrong entries, then send back"; or let the next sending back between the two lines take the rest. — regression test required if changed.
- REV-1217 [P3] `production/downtimes.py:135` (`_machine_stop`) — a late stop may name a machine stop of quite another time. The figures are read from the machine stop, so another day changes and the day of the late stop does not; the overlap check looks at the typed times. The loose link is older. — repro: late stop of 5 minutes two days ago, naming a machine stop that began today: 0 to 60 excluded minutes today (the test was made to treat the work as work on that machine). — expected fix: for a late stop require that the machine stop overlaps `started_at` to `ended_at`. — regression test required.
- REV-1218 [P3] `reports/phase-07/step-4/REPORT.md:361`, `REPORT.json` — "not committed yet", and `commit_sha` 1945d56f is the merge before the code. — expected fix: 31f55abd and 624015da. — no test.

NOT CHECKED: pages and the two frontend conflicts, full CI (DEC-083), load, a real virus scanner, the real modules of PHASE_08 and PHASE_09, contracts and matrix of other phases, migrations 03 to 06, database round trip and roles script (their logs were read: all exit 0), the machine-stop API group of PHASE_05.

## EMPLOYER ATTENTION (round 4)

- دو قاعده هنوز موقت است و تأیید شما را می‌خواهد: برگرداندن شمارش اشتباه بین دو خط، و ثبت دیرهنگام توقف خط به دست مدیر تولید.
- توقف دیرهنگامی که پایان آن هم ثبت شده و اشتباه بوده، پس گرفته نمی‌شود. آیا مدیر تولید بتواند آن را لغو کند؟

---

# Round 3

ROUND 3 VERDICT: PASS

PHASE/STEP: PHASE_07 / 07.4 parts 2 to 4: DEC-124, display account (DEC-121), stop reasons, held pieces, returned goods, closing of keys, DEC-154, merges with PHASE_06 (work ahead, not a Gate), review round 3. COMMIT: b1c741d4 (diff from 05edf0d3^)

No P0 and no P1. One P2 needs a question to the employer or a small change (REV-1182); three P3. Own probes and test runs on a private copy with own databases (`test_r7n_*`); only this file was changed.

## CHECKS (round 3)

**1. Maintenance (DEC-124).** OK.
- Rights: `maintenance.order.manage` and `.instrument.manage` for `maintenance_officer` only; Quality reads the instruments (matrix test).
- State rules, versions, permanent keys, two sessions, audit and database rules: code read, `test_phase07_maintenance.py` and `test_phase07_certificates.py` rerun. A repeated upload whose request record was deleted adds no document and no file.
- Upload: always a new document of that calibration. With a certificate attached the officer still gets 403 on the document list, the document and its revisions. Two uploads at once: one certificate, one file, the other gets `STATE_NOT_ALLOWED`. NUL and path parts in the name are removed; `a.pdf.exe` gives 415.
- The older way, a certificate id in `recordCalibration`, takes any clean document: REV-1184.

**2. Display account.** OK; no way out found.
- Outcome of a command, HEAD and OPTIONS on batches: 403. The rerun test opens every routed operation: only the six named ones answer.
- Session taken outside with a forged `X-Forwarded-For` of the factory: 403 `NETWORK_POLICY_DENIED`.
- `account_kind` by PATCH: 400; by SQL refused, like the code of the role and the break-glass mark. Another role for it, its role for a person, a second permission in the role, position, roster, task: refused by service and database (tests rerun).
- Disabling: next request 401. It stands in the list of accounts, marked DISPLAY.

**3. Stop reasons.** OK. The six in the words of the employer, naming DEC-119. `outside_operator_control` stays NULL and its minutes are shown apart. `needs_machine` of the machine failure is a rule of ours and marked so. Nothing for pauses, scrap, rework or waste.

**4. Held pieces.** OK. Option (b) of DEC-150, "one bad piece stops the batch", was not chosen, so (a) carries it. TC13 holds: hold or unknown hold of the batch, hold of a lot, and missing material stop start and resume with the reason (tests rerun). The register line of DEC-150 here does not say it in words; PHASE_08's decision inputs do.

**5. Returned goods.** OK against test doubles. Name of the right and port agree with the PHASE_08 branch (`quality/production_port.py`). An empty right, another outcome, serial or batch, a reversed decision and more than decided are refused; the submitter is compared with the person who decided. Not tried with the real Quality module.

**6. Closing a key.** OK within 24 hours: the closing and a late write never both succeeded.
- By reading: both take the audit chain lock first; `complete` compares the version of the record, so a request that lost its lease rolls back. 24 pairs at the same moment, lease and lost claim rerun.
- The key of another person: NOT_RECORDED, his record untouched, nothing learned.
- After the lease: closed, or RECORDED when the write was inside its transaction. After 24 hours: REV-1183.
- Every write of PHASE_07 goes through `write()` (all views read; the upload tried: 409 `COMMAND_CANCELLED`, no file left). An invalid body is refused before that and writes nothing. The machine stops of PHASE_05 on page 51 are refused too, with 422 `IDEMPOTENCY_KEY_REUSED`.

**7. DEC-154.** OK for entries of the ledger, not for other records of the day: REV-1182. One microsecond before and at 24:00 Asia/Tehran, a shift past midnight, late handover: rerun. `reverse_entry` is the only way to reverse an entry on the floor. The moment is the clock of the database behind the locks.

**8. Merges.** OK. All resolutions read with `--remerge-diff`: both sides kept, no check weaker; the double text check is gone, the remaining one still refuses. Matrix 7.0 starts from 6.2, nothing of 6.1 and 6.2 is lost, the way back gives 6.2 and 6.1 again. The open failure of DEC-090 named in the report is closed by b1c741d4.

- R01 OK: changes to other phases are additive and listed in 14.5. R02 OK with REV-1182. R03 OK: 0700 to 0703 back and forward (`test_phase07_migrations.py`); round trip up, zero, up: schema difference empty (47 257 lines), nothing of PHASE_07 left at 0061. R04, R05 OK. R06 OK. R07 n/a here (second reviewer). R08 OK. R09 OK: `add_owned_document` is a door of the documents module. R10 OK, doubles only. R11: load not checked. R13: REV-1185. R14 left to the employer.
- R12, reruns: new test files 103 passed; matrix, schema and rules 145; migrations of PHASE_07 3; HTTP, planned contract, guards, races 135; PHASE_06 flows, privacy, identity 63; contracts and authorisation 346; roles check 358 passed, 0 failed; ruff, format, mypy, makemigrations clean.

## ISSUES (round 3)

- REV-1182 [P2] `production/shifts.py:317`, `production/downtimes.py:211` — after the end of the day of a shift nobody handed over, the supervisor still changes its presence and cancels its stops. The answer of the employer speaks of «ثبت‌های آن روز» (the records of that day), the register of "the day's entries". The report calls it a reading of ours (section 15), but the packet does not ask it. — repro: open shift moved to yesterday (`corrected_by` = PRODUCTION_MANAGER); as supervisor POST `/presence` 200, POST `/downtimes/{id}/cancel` 200. — expected fix: ask the employer; until he answers use the stricter reading, `turn_of(shift, now)` in `record_presence` and `cancel_downtime`. Ending a stop that still runs stays with the line. — regression test required.
- REV-1183 [P3] `production/closed_keys.py:77` — a closed key opens again after 24 hours. The code says "it never will be"; the contract does say 24 hours. — repro: close a key, let its record expire: the late request gives 201 and books the piece; the same after `purge_expired`. Also, once the record of a finished versioned command is purged, the outcome is NOT_RECORDED although it was done (named in the report; no job purges today). — expected fix: give the marker a much later `expires_at`, correct the wording, and note at `purge_expired` that it must not be scheduled before the versioned commands are solved. — regression test required.
- REV-1184 [P3] `production/maintenance.py:447` — `recordCalibration` takes any clean document as the certificate, also one already used for another instrument. The warning «بدون گواهی» then disappears. — repro: the id of a drawing for two instruments: `certificate_state` ATTACHED twice. The page always sends null. — expected fix: refuse an id here, the upload is the way; or accept only a document of type `calibration_certificate` that is not used yet. — regression test required.
- REV-1185 [P3] `reports/phase-07/step-4/REPORT.md:181,247,321`, `REPORT.json` — sections 13 to 15 say "not committed yet"; the JSON names commit e981e51 and DEC-121 as PROVISIONAL; the merges db05c514 and b1c741d4 are not described. — expected fix: commit ids, decisions and the two merges. — no test.

NOT CHECKED: pages (second reviewer), full CI (DEC-083), realistic load, a real virus scanner, the real modules of PHASE_08 and PHASE_09, the full service and engine groups of PHASE_07, migrations of PHASE_03 to 06, the boundary of the day with a really moved server clock (the clock was replaced in the test).

## EMPLOYER ATTENTION (round 3)

- شیفتی که تحویل داده نشده: بعد از پایان روز، «حضور افراد» و «لغو توقف» آن روز را هم فقط مدیر تولید تغییر دهد، یا سرپرست هم بتواند؟ الان سرپرست می‌تواند. پیشنهاد: فقط مدیر تولید.
- آیا هر یک از شش دلیل توقف، خارج از اختیار اپراتور است؟ تا پاسخ شما، دقیقه‌های آن جدا نشان داده می‌شود.

---

# Round 2

ROUND 2 VERDICT: PASS

PHASE/STEP: PHASE_07 / 07.4 HTTP API without the warehouse part, and the later changes to 07.3 (work ahead, not a Gate), review round 2. COMMIT: 36c5f07 (code e981e51)

REV-1026 to REV-1032 and REV-1016 to REV-1020 are closed. No P0, P1 or P2 is open; four P3 are new. Nothing of 07.3 was reopened. Probes ran on a private copy with own databases; only this file was changed.

## CHECKS (round 2)

**REV-1026 to REV-1032**
- REV-1026 closed. All 14 keyed operations repeated over HTTP after every stored answer was deleted: same status, same record, one audit row, no new ledger, posting, batch, activity, transfer, submission, rework, replacement, split or outbox row. The same after the transfer was received, the works closed and the order put on hold, with the old If-Match. Other content gives 422; another person 422, or 403/400 where he may not do it at all. Presence, target and station (same title, `{}`, same status) again without a change: 200, 201, 200. The audit row is `production.<command>.no_change` with the id of the record.
- REV-1027/1020 closed. `recorded_by` on a batch on two lines: null for Quality and for the supervisor of the other line; shown to the own supervisor, the production manager and the person himself.
- REV-1028 closed. NUL and lone surrogate: 400 in hold reason, stop note, handover note, station title; ids in lists 400; query parameters no 500. Free JSON objects and lists of texts are declared as not covered.
- REV-1029 closed (read). REV-1030 closed: figures are read 50 at a time (read; test rerun; times not measured again).
- REV-1031 closed for the reported case. Safe for the data: the limit comes from records and only refuses. It is marked as an assumption in the discovery and in the report, but not in the code and not as a question to the employer, and it refuses a real case: REV-1042.
- REV-1032 closed: `roles_check.sh` rerun, 352 passed, 0 failed.

**REV-1016 to REV-1019 (07.3)**
- REV-1016 closed. With a cancelled serial, release, new batch and start answer 409 `SERIAL_CANCELLED`, and `start_blockers` shows it. The claim of the implementer is right: on a released order both cancel kinds give `CANCEL_AFTER_RELEASE`; by direct SQL the order, the line and the serial were each refused by the guards of 0023; `cancel_serial` has one caller, behind the same check.
- REV-1017 closed. Before a count the steps move freely; after it neither end moves to a third line (409 `UNITS_HANDED_OVER`), and the sender cannot reverse the counted units. The report states openly that a split part that was never handed over stays too: REV-1043.
- REV-1018 closed: two works at once for 6 minutes count 6, not 12. REV-1019 closed (read): both items are questions with options.
- `production/handed.py`: same rules as before in `transfers.py`, plus the new check (diff read).

**Merge 5ae5512.** Own comparison on one database at 0060 and at 0703: all 656 role grants and all 199 permissions of v6.1 are there unchanged; 94 grants and 44 permissions are new, all `production.*` or `maintenance.*`; 7 of the 44 are granted to nobody. Back to 0060: both lists equal to the start. The diff against the PHASE_06 side changes tests and scripts of other phases only by additions; no check is weaker.

**DEC-121.** PROVISIONAL everywhere (code, contract, decisions, reports); in no place APPROVED. `policy.PROVISIONAL`, not `APPROVED`. The board shows line, state, alerts, shift title and time; the percent is null and `NOT_DECIDED`; no person, serial, batch, order or customer in the answer. Seen by production manager and line supervisor (own lines) only; operator, Quality, management, owner, IT and employee get 403. Not building a display account is right: DEC-052 is approved.

- R01 OK: PHASE_07 files, the shared text check, `rules.py` and additive test changes; the rest came with the merge.
- R02 OK with REV-1042: percent, SWU and reasons are not invented.
- R03 OK, R04 OK: probes above.
- R05 OK: REV-1026 closed; a changed payload is refused.
- R06 OK: matrix comparison; route parity and BOLA rerun. The full write grid of round 1 was not repeated.
- R07 n/a: no screen in this step.
- R08 OK: `recorded_by` and the board.
- R09 OK: module ownership unchanged; `handed.py` stays inside production.
- R10 OK, rerun: HTTP, planned contract, rule state 131 passed; PHASE_07 services, floor, races, guards, engine, migrations, matrix 826; contracts 1253; PHASE_06 matrix and API, privacy, parity, BOLA 5717. ruff, format, mypy clean (590 files).
- R11 OK: round trip up, to zero, up: equal, 46 856 lines.
- R12 OK: roles check above.
- R13 OK: no personal or factory data seen in the diff; the secret scan was not repeated.
- R14 left to the employer at Gate time.

## ISSUES (round 2)

- REV-1041 [P3] `backend/platform_core/production/boards.py:134` — a stop that names only a machine (no station, no activity) shows the whole line as STOPPED. The text of the same function and the report say that a stopped machine of a running line is only an alert. — repro: open shift, stop with `machine_downtime_id`, station and activity null: state STOPPED, alerts STOP_OPEN and MACHINE_DOWN. — expected fix: count a stop as one of the line only if it names no machine either, or correct the text and ask it with DEC-121. — regression test required.
- REV-1042 [P3] `production/downtimes.py:69` — a real stop of yesterday cannot be recorded once today's shift is open and yesterday's is handed over (tried with a pending handover; closed by reading). — repro: hand over yesterday, open today, stop from yesterday noon: 400 `INVALID`; before today's shift is opened it is 201. The docstring does not call the limit an assumption, and part 4 of `PHASE_07_DECISION_PACKET_DRAFT.md` does not ask it. — expected fix: add the question to the packet with a recommendation and mark the code. — regression test: after the answer.
- REV-1043 [P3] `production/handed.py:113` — after a split, a part whose units were never handed over cannot move to a third line, because the count of its sister part holds for all parts. Quantities stay safe; a supervisor may be stuck in practice. — repro: 4 units, 1 counted by the other line, split 1 uncut unit, move its last steps: 409 `UNITS_HANDED_OVER`. — expected fix: tie the count to the part that holds the units, or describe the way out in the operating text. — regression test required if changed.
- REV-1044 [P3] `docs/api/planned/phase-07.yaml:4672` — the description of `getPublicLineBoard` says "no role holds it before the PHASE_07 permission matrix is seeded"; v7.0 grants it to two roles. — expected fix: correct the text when the contract is next touched. — no test.

NOT CHECKED: full CI (DEC-083), screens, realistic load and board times, the race of a cancellation against a release (closed in Commercial today), the full write grid of round 1, golden figures, the exact point at which the renumbered migrations will be merged, text inside free JSON objects.

## EMPLOYER ATTENTION (round 2)

- تابلوی سالن (DEC-121) فقط موقت اجرا شده و هنوز تأیید شما را ندارد. برای نمایش روی تلویزیون سالن، حساب جدا لازم است که با DEC-052 (نبود حساب مشترک) نمی‌خواند؛ تصمیم با شماست.
- توقفی که دیروز رخ داده و ثبت نشده، بعد از باز شدن شیفت امروز قابل ثبت نیست. آیا مدیر تولید بتواند آن را دیرتر ثبت کند؟

---

# Round 1

ROUND 1 VERDICT: REWORK

PHASE/STEP: PHASE_07 / 07.4 HTTP API without the warehouse part (work ahead, not a Gate), review round 1. COMMIT: 4407f21

One P1 is open (REV-1026). Permissions, record scope and personal figures held in every probe. All probes ran on a private copy of the commit with own databases; nothing in the tree was changed except this file.

## CHECKS

- R01 OK: `git diff 168d950 HEAD` holds PHASE_07 files plus small additive changes in `serials.py`, `events.py`, `rules.py`, `api/urls.py` and five test files. The merged PHASE_06 step 06.6 is not judged here. `openapi-draft.yaml` and `CONTRACT_VERSION` are not changed by PHASE_07.
- R02 OK: `standard_state` NOT_DECIDED and earned minutes null (`serializers.py`, `NO_EARNED`); no reason, station or SWU seeded; DEC-018, 121, 123, 124 stay closed; DEC-119 (a) and DEC-120 (c) are applied as decided.
- R03 OK: ALLOCATED to IN_PRODUCTION by SQL refused before work exists; back to ALLOCATED, CANCELLED and DELIVERED refused after the start. A reversed output left the person's count correct (2, not 3).
- R04 OK: refused calls of the write grid (62 operations, 33 callers) wrote no audit, outbox, ledger or posting row. A repeated key never counted twice (one OUTPUT entry, one batch).
- R05 NOT OK: a repetition answers 500 over HTTP, REV-1026. Missing and malformed key and version: 428, 400, 412 (`test_every_write_needs_a_key_and_a_version`, rerun).
- R06 OK: own grid with real records and valid bodies: all 62 write operations against 33 callers (every ACTIVE role, supervisor and operator of another line, a colleague of the same line) and without a session. Without the permission 403, without a session 401, other line 404, colleague's work 404. The only 403 for holders are the maker-only rules (withdraw split, withdraw shift, decide handover). The six MFA operations and the personal figures answer 401 MFA_REQUIRED without fresh MFA.
- R07 n/a: no screen in this step.
- R08 OK with REV-1027: 19 reads with real records against 14 callers; lists and single records agree, also for a batch on two lines. Figures of a person: himself, line supervisor, production manager, management_viewer; all others 403 or 404.
- R09 OK: other modules are written only through their own service (`mark_in_production`). The checks for other phases are not weaker: `validate_response` is the same without `doc`; `/production/` and `/maintenance/` paths marked work-ahead must be absent from the main contract and present in the planned one; the privacy test skips only those.
- R10 OK, rerun: HTTP and planned contract 81 passed; people, stops, boards, walk, matrix, migrations 51; privacy, route parity, PHASE_06 contract, rule state 180; permission parity, BOLA, PHASE_06 matrix 5406; contracts of PHASE_02 to 05 and schema 976. ruff, format, mypy (583 files) clean.
- R11 OK: round trip up, to zero, up again: schema difference empty (46 844 lines).
- R12 NOT OK outside this step: `ops/db/roles_check.sh` passed 339, failed 2, REV-1032 (tables of 06.6).
- R13 OK with REV-1027: presence event holds line and shift only; the audit names the member, not the answer; no event payload holds the member id. No personal or factory data found in the diff; secret scan of the report not repeated.
- R14 left to the employer at Gate time.

Also seen: rate limit works (429, Retry-After 60, per person) and all 88 routes use the default throttles. Query counts are equal for 1 and 10 batches (27 to 37). Bad cursors, page sizes, ids, dates, numbers and bodies answer 400.

## ISSUES

- REV-1026 [P1] `backend/platform_core/api/phase07/common.py:131` with `production/p7common.py:313,319`, `production/shifts.py:213,285`, `production/lists.py:242` — every "nothing to do" path of the services answers 500 over HTTP. The service rolls back its inner unit of work, and the outer one of `idempotent_response` then raises `EngineContractError: a write must append at least one audit event`. — Repro, all with a valid new request: (a) `recordShiftPresence` with the same list again: 500; (b) `reviseShiftTarget` with the same target and reason: 500; (c) `updateProductionStation` with an unchanged title or `{}`: 500; (d) `recordOperationOutput`, `startOperation`, `createWorkBatch` with the same key after the 24 h key record is gone: 500 instead of the first result. The permanent key (`p7common.once`) is built for exactly that case, and all keyed commands share the path. No double count occurs. — Expected fix: answer the existing result with the contract's success status, for example with `audit_noop` as PHASE_03 and 04 do. — Regression test required: over HTTP, one test per no-change path, and every keyed operation repeated after its `IdempotencyRecord` is deleted.
- REV-1027 [P2] `api/phase07/serializers.py:415`, `floor_views.py:154` — the ledger shows `recorded_by` with quantity, time and activity of every entry to `qa_inspector` and, for a batch on two lines, to the supervisor of the other line. Output per person can be added up from it, though DEC-120 (c) names only the person, his line supervisor, the production manager and management. The value is a user id without a name, and QA holds no workforce permission. The report does not mention it. — Repro: QA, `GET /production/batches/{id}/ledger-entries`: OUTPUT 1, `recorded_by` = the operator. — Expected fix: give `recorded_by` only to callers who may see that person's figures, or have the employer confirm it. — Regression test required.
- REV-1028 [P3] `api/phase01/common.py:348` (shared, older than this step) — a NUL character or a lone surrogate in a text field gives 500, seen on hold reason, stop note, handover note and `defect_code` (NUL only). — Expected fix: 400 in the shared validator. — Regression test required.
- REV-1029 [P3] `reports/phase-07/step-4/REPORT.md` section 2, `api/phase07/shift_views.py:1-4` — the report says 13 operations answer 409 `RULE_NOT_APPROVED`. For real roles only `lookUpBundleLabel` does; the other 12 need a withheld permission, so every role gets 403. The module text still says presence and figures wait for DEC-120. — Expected fix: correct both texts. — No test.
- REV-1030 [P3] `production/boards.py:62,139` — the line board and own-work list compute figures for all open batches before cutting to the limit. Measured once with 201 small batches of one order, on a shared machine: own work 813 ms, line board 690 ms, order progress 773 ms. — Expected fix: measure with a realistic load before the pilot. — Load test required then.
- REV-1031 [P3] `production/downtimes.py:61` — a stop may start at any past time; `0001-01-01T00:00:00Z` answered 201. — Expected fix: a lower bound, chosen with the employer or tied to a record such as the shift. — Regression test required.
- REV-1032 [P2, belongs to PHASE_06 step 06.6] `ops/db/roles_check.sh`, `ops/db/grants.sql` — `warehouse_input_signal` and `warehouse_input_need` (migration 0058) are missing from both files, so the application role keeps the DELETE or UPDATE privilege there; the script fails 2 checks. The tables do have guard triggers. PHASE_07 did not cause it; the report of 07.4 does not list this script. — Expected fix: in the PHASE_06 thread, add both tables to the grants and the probed lists. — Regression: the script itself.

NOT CHECKED: full CI (DEC-083), migrations of PHASE_02 to 06 and the PHASE_01 contract (not rerun), the race, guard, engine and equivalence groups (second reviewer, 07.3), screens, golden figures, realistic load. In the write grid some holders reached a business refusal, not a success (close order, assign line, merge, route decision, ask replacement, cancel replacement, open shift); their success is covered by the rerun HTTP tests.

## EMPLOYER ATTENTION

- کنترل کیفیت در دفتر تعداد می‌بیند هر ثبت را کدام کاربر زده است (فقط شناسه، بدون نام). طبق DEC-120 آمار هر نفر را فقط خودش، سرپرست خط، مدیر تولید و مدیریت می‌بینند. پیشنهاد: این شناسه برای کنترل کیفیت پنهان شود.
- مدت نگهداری آمار افراد و حضور هنوز تعیین نشده است.
