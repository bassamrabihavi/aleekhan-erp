# Round 5

VERDICT: REWORK
PHASE/STEP: PHASE_07 / 07.3 part B — services without the warehouse, DEC-146 in engine and guards, REV-0992 (WORK AHEAD, phase not formally started)    COMMIT: 29db7d5
REVIEWER: aleekhan-reviewer (independent, read-only on code), round 5, 2026-12-23, cloud-vm, PostgreSQL 16, ALEEKHAN_PRIVATE_DIR not set.
MEANING: one P1 (REV-1001): the approved rule of the handover (DEC-118) can be bypassed on the same day, and one early opening locks the right person out for good. Quantities, idempotency, scope and locking held in every attempt.

CHECKS:
- R01 ✔ `git diff --stat 2c492b5 HEAD`: PHASE_07 services, 0701, registries, documents. The PHASE_06 and frontend files in the range come from the merged main line and were not reviewed. No HTTP, as reported.
- R02 ✘ DEC-118 is not held (REV-1001). DEC-112, 114, 115, 116 and 146 are held; DEC-117 in its strict reading, except REV-1002. Nothing of the factory is seeded.
- R03 ✔ migrations test and registry test: 20 passed. The DEC-146 and REV-0992 guards also refuse direct SQL.
- R04 ✔ 317 passed in one clean run (all PHASE_07 DB tests except migrations). Own races: 19 orchestrated two-session cases and 8 free sessions at once; balance equals ledger, nothing negative, no deadlock. Each of 8 floor commands writes audit and outbox; a refused one writes neither.
- R05 ✔ engine and planned contract 469 passed; backend without DB 1 200 passed, 6 skipped; own receipt and route simulations ran without a failure. No golden test with factory figures (none approved, private sources not on this machine).
- R06 n/a no API in this part. Services: 7 writes tried by 11 roles, a supervisor of another line (404) and another operator of the same line (404 or 403).
- R07 n/a no UI. R10 n/a no import. R11 n/a here.
- R08 ✔ `tools/secret_scan.py` findings=0; synthetic data only. Cross-phase right: REV-1005.
- R09 ✔ writes only to `production_*`; other phases are read through ports or existing reads.
- R12 ✔ ruff check, ruff format (559 files), mypy (559 files): pass.
- R13 ✘ DEC-119 is shown as open although the same commit records it as APPROVED (REV-1006).
- R14 n/a left to the employer at Gate time.

EARLIER ISSUES:
- REV-0981, REV-0991 closed. A reversed receipt that ended as scrap, at once or after rework: short 1, closing without a reason is `REQUIRED` in the service and in plain SQL, with a reason it closes.
- REV-0992 closed. Line of a used operation: refused by the service (`PARALLEL_LINE_NEEDS_SPLIT_APPROVAL`), and by SQL both to NULL and to another line.
- REV-0982, REV-0983 closed (texts, policy DEC-018 = a, docstring).
- REV-0993 closed as wording. The confirmation by PHASE_08 / 09 rests on a cited thread message that is not in the repository; I could not check it.

ISSUES:
- REV-1001 [P1] backend/platform_core/production/shifts.py `open_shift`, `next_shift`, `decide_handover`; 0701 `phase07_handover_guard` — the handover can be accepted on the same day by the person who gave it, and the right receiver is locked out. N7-7 / DEC-118 (a) says the supervisor of the **next working day** accepts or disputes. — repro: the supervisor opens today's shift, opens **tomorrow's** shift today, submits today's handover and accepts it at once: ACCEPTED, `same_person` true. Tomorrow's real supervisor gets `SHIFT_ALREADY_OPEN` when he opens and `ACCESS_DENIED` when he decides. No command changes the supervisor of a shift or takes an opening back. The database guard allows the same. A shift 40 days ahead can also be opened and handed over today. — expected fix: no shift is opened before its business day (or a short lead before its start, named as an assumption); no decision before the next shift has begun; no handover of a shift that has not begun; a way to correct a wrong opening or an absent supervisor, or that question put to the employer. Hold the first two in the database as well. — regression test required: the four cases above by service, the decision also by SQL. `test_phase07_shifts.py` itself opens tomorrow's shift today and must change.
- REV-1002 [P2] shifts.py `open_shift` with floor.py `_reversal_right` — a shift of 40 days ago can be opened today. Its window then covers old entries and is OPEN, so operator and supervisor correct what DEC-117 (a) leaves to the production manager. A shift that nobody hands over also stays open for corrections without end. The report names late opening as employer question 3 but leaves it possible meanwhile. — expected fix: until he answers, refuse the opening of a past business day, or let such a shift not open the window. — regression test required.
- REV-1003 [P2] transfers.py `receive_transfer`, `_handed`; floor.py `reverse_entry` — an accepted handover is not tied to the goods. — repro (a): 3 sets handed over and accepted; the sender reverses his 3 painted units (allowed), makes 3 others, and the receiving line takes them in without a handover or a count. (b): 3 proposed, the sender reverses them, the receiver still gets ACCEPTED for 3 that do not exist. (c): the receiving operations move to a third line, or the batch is merged, while a handover is open; it is still accepted for the old line or batch. The engine keeps every quantity right, so this is not P1; the record of who counted what is wrong. — expected fix: compare with the free sets again at receipt; refuse a reversal or scrap at the sender below what was accepted; refuse line change and merge while a handover is open, or withdraw it. — regression test required: (a), (b), (c).
- REV-1004 [P2] transfers.py `not_on_hold`, floor.py `submit_to_quality` — only the hold of the batch is read. Discovery 8.1 says a hold that arrives during work stops start, resume, **handover and submission**, and its table includes the material lot. — repro: lot ON_HOLD, batch CLEAR: a start is refused (`LOT_ON_QUALITY_HOLD`), `submitToQuality` succeeds. Handover uses the same check (read, not run). While the *order* is on hold a submission also succeeds; the text does not say clearly whether it may. — expected fix: read the lot holds too, and state the order case in 8.1. — regression test required: both commands, ON_HOLD and UNKNOWN.
- REV-1005 [P2] interfaces.py (`READ` for all five writes) — any reader of a batch passes the only check. — repro: `management_viewer`, `planning_officer`, `warehouse_officer` and `line_supervisor` each decided units through `apply_quality_disposition`. Not reachable today: no HTTP and no caller. — expected fix: see view 1; before PHASE_08 or PHASE_09 is connected. — regression test required: a reader without the deciding right is refused.
- REV-1006 [P2] waiting.py l. 17–20, p7common.py, lists.py, REPORT.md 20, REPORT.json, DECISIONS_ADDENDUM.csv l. 85 — DEC-119 is APPROVED (a) since 10:34:20 UTC, and the title of fe044ff says so. The services still answer "not decided", and the report still asks the employer. — effect: `approveReasonCode` is blocked, so no reason becomes ACTIVE and pause, scrap and rework cannot be used at all. — expected fix: build the approval of reasons and the line stop, or say "decided, not built yet" with the step that builds it. The list F-3 stays with the employer. — regression test required.
- REV-1007 [P3] approvals.py `decide_line_split`, shifts.py `decide_handover` — any value other than `True` is a final negative decision: `approve=1` gives REJECTED; `accept=1`, `"true"` or `None` gives DISPUTED. — expected fix: refuse what is not a boolean (`INVALID`). — regression test required.
- REV-1008 [P3] floor.py `resume_activity` — a person set INACTIVE after the pause goes on working; a new start with him is refused. The station is not read again either (read, not run). — expected fix: same checks as at the start. — regression test required.
- REV-1009 [P3] orders.py `close_work_order` — an order closes with two activities still RUNNING, and their time runs on after the closing. They can still be closed. — expected fix: refuse, or say in discovery 8 that it is meant. — regression test required.
- REV-1010 [P3] floor.py `_start_scope` — an operator of one line starts work on another line, because `own` is not bound to a line. The report says so. Matrix v7.0 says only "own", so this is a question, not a defect. — expected fix: ask the employer. — regression test: after the answer.

THE TWO VIEWS ASKED FOR:
1. **Cross-phase writes check only `production.batch.read`.** Fine as a division of work, too weak as the only lock. Production should require the named right of the deciding phase inside `once` (one for dispositions, one for receipts), so that a caller that forgets its check fails closed. Production should also refuse a decider who submitted the units, or state that PHASE_08 guarantees it. `STORE_BLOCKED` and `RECEIPT_REVERSED` source ids are taken on trust; only a customer return is read back. Settle this in the contract before the ports are connected.
2. **The transfer limit only in the services.** Acceptable. The database already holds what must never break (no unit above its input, no negative stock), and the handover limit depends on route, lines, splits and merges, which would be costly to repeat in triggers. It serialises correctly: 5 made, 3 handed over, two sessions for the last one, the second got `TRANSFER_NOT_RECEIVED`. Two conditions: REV-1003 is fixed, and nothing but these services writes the ledger.

NOTES:
- The report says the floor commands were not raced. I raced them: last unit twice, same key with same and other content, output against scrap, split and close, undo against submission and handover, line change against start, rework and receipt twice. All refused or answered as they should. Please add some of them to the suite; mine are not in the repository.
- With nothing connected a start, a receipt and closing are refused; nothing is presented as real.

NOT CHECKED: PHASE_06 and frontend files in the range; the schema round trip beyond the migrations test; the 4 540 matrix and role tests; load and lock waiting time with many terminals; REPEATABLE READ; every command against every role (7 of about 40 writes); two-session races of approvals, reasons and stations; any real factory package, calendar or skill record.

EMPLOYER ATTENTION:
- این بخش هنوز صفحه‌ای برای تست شما ندارد و فاز ۷ رسما شروع نشده است.
- تصمیم شما این بود که تحویل شیفت را سرپرست روز کاری بعد تأیید کند. الان می‌شود همان روز تأییدش کرد؛ این باید اصلاح شود و تصمیم تازه‌ای نمی‌خواهد.
- یک سؤال: اگر سرپرستی که شیفت بعد را باز کرده غایب شد، چه کسی تحویل را تأیید کند؟ پیشنهاد: مدیر تولید سرپرست آن شیفت را با ذکر دلیل عوض کند.

---

# Round 4

ROUND 4 VERDICT: PASS
PHASE/STEP: PHASE_07 / 07.3 part A — pure production engine (WORK AHEAD, phase not formally started)    COMMIT: 2c492b5
REVIEWER: aleekhan-reviewer (independent, read-only on code), round 4, 2026-12-23, cloud-vm (no PostgreSQL used, ALEEKHAN_PRIVATE_DIR not set). Guards and migrations (07.2) are not reviewed here.
MEANING: the rules without a database are good enough to build part B on. This does not pass step 07.3, does not start PHASE_07, closes no acceptance case and opens no Gate. No P0/P1 is open. One P2 (REV-0981) must be settled before `closeWorkOrder` is built; two P3 are text.

CHECKS:
- R01 ✔ `git diff --stat 5267ec3 HEAD`: in `production/` only the engine files and `models.py` (07.2); tests, PHASE_07 documents, planned contract.
- R02 ✔ policy.py `APPROVED` = DEC-113 to 117 (a), as in PHASE_07_WORKAHEAD_DECISIONS.md. DEC-018 is not in force. The effect of settled scrap on the shortage is named as undecided: REV-0981.
- R03 n/a here (07.2).
- R04 ✔ (engine half) no unit counted too high after honest confirmation; received + settled never above what exists: see below.
- R05 ✔ Unit, property and random tests re-run; own oracles agree. No golden test with factory figures (none approved).
- R06 ✔ (contract) planned contract test passes; who may undo and until when is left to the service and said so (discovery 7.3.2).
- R07 n/a No UI.
- R08 ✔ secret_scan findings=0; synthetic data only.
- R09 ✔ The engine files import no Django and write nothing.
- R10 n/a. R11 n/a.
- R12 ✔ Re-run: ruff check and format pass (827 files); mypy 525 files, no issue; engine + planned contract 465 passed, as reported; backend without DB 1 196 passed, 6 skipped (the newest stored log says 1 182, from before the last two commits).
- R13 ✔ Discovery and contract follow the engine. Stale lines: REV-0982.
- R14 n/a Left to the employer at Gate time.

ROUND 3 ISSUES:
- REV-0951 closed. The question is now the fact the count uses. Routes 50, 51 and 52 are asked and the honest answer is "not true", so they are not released; common cutting (54) is confirmed and right. Two starts are asked as well.
- REV-0952 closed. The eight routes are accepted and right in 60 of 60 runs each; 03 and 29 are right instead of too low.
- REV-0953 closed (discovery 7.2.1 and the contract say when `attainable` can be too high).

OWN EVIDENCE (own scripts, not in the repository):
1. **Is every separation asked?** About 39 500 random routes of three kinds (separate pieces; a ready-made part out of the kit; a ready-made part taken by several starts), with optional steps, up to 16 skip combinations each. 30 223 were accepted. Every pair of parallel operations was either one unit in a section or inside a confirmed line; every operation on several pieces had its `PIECES` line; no line could be left out; no batch was refused after a complete confirmation.
2. **Is the count right after an honest answer?** The answer comes from the physical objects, not from the engine. 2 903 plays of random routes with random optional steps, 6 runs each, with loss, finishing and replacement: **0 too high**, 0 plans missed after replacement, 2 too low with a warning. 32 routes were not released because a pair was not true.
3. **All my named routes** (48): none too high unless an untrue pair is confirmed (50, 51, 52). Refused: 04 and 07 (BOM that the system does not allow), 23, 26, 35 (text says what to write), 55 (my own route has two ends). 16 and 17 too low, with a warning.
4. **Settled units.** Own model in which every finished piece has a place (free, store, quarantine, gone). 20 000 random orders with receipts, reversals, settlement to rework or scrap, second receipts, taking a release back, and the same again on the reworked batches. `net_received` and `receivable` equalled the pieces after every step; no settlement above what exists was accepted (145 067 tries refused); no honest settlement was refused (40 961); no release was taken back while its goods were in the store.

ISSUES:
- REV-0981 [P2] backend/platform_core/production/status.py `short_qty`, `close_order` — settled **scrap** is no shortage. — repro: 100 released, receipts 60 and 40, the 40 reversed and settled as SCRAP. The order closes again with 60 received, `short_qty` 0 and **no reason asked**; the batch is FG_RECEIVED; a replacement is refused (`RETURN_BATCH_NOT_ALLOWED`). The docstring says short = "what the order can no longer deliver", and discovery 8 says nothing is hidden from Planning and Commercial. Unlike STORE_BLOCKED, these goods were never validly received. Not P1: nothing is counted too high, `fg_settled_qty` shows it, and the report names it as open. — expected fix: put it to the employer with a recommendation (count settled scrap as short and ask for a reason at closing; whether it may be made again is a second question); until then at least ask for the reason. — regression test required: this example, with rework instead of scrap as the counter-example.
- REV-0982 [P3] docs/discovery/PHASE_07_DISCOVERY.md (l. 96, 124, 588, 680, 693), docs/api/planned/phase-07.yaml, PHASE_07_DECISION_INPUTS.md, REPORT.md 18 — DEC-118 is still "asked" or "open", although the register has it APPROVED (a) since 06:31 UTC and the title of commit 48d022b says so. — expected fix: with the next commit. — regression test: the contract test that compares with the register should catch it.
- REV-0983 [P3] policy.py `RECOMMENDED` (DEC-018 = "b") — PHASE_07_DECISION_INPUTS.md recommends (b) only as direction, with (a) for the start of the pilot, and the register says the default after 2 hours is (a). — expected fix: when (a) comes into force, set it in `IN_FORCE` and let the offline tests choose (b) explicitly. The docstring of `WorkOrderSeparatePair` also describes only `PARALLEL`, not `PIECES`. — regression test: none.

FOR PART B:
- The screen must show the full sentence of each line, with both sides and the exceptions; a bare pair of ids cannot be answered honestly.
- A wrong settlement cannot be undone (`RETURN_IN` is not reversible). Ask for confirmation before SCRAP.
- `create_batch` has no key of its own. Before the pilot, count the refused packages and the lines per package over all released ones.

NOT CHECKED: database guards, migrations, races and the equivalence test (07.2, other review); the campaign at scale 12; settlement together with split, merge or offline replay; the speed of the route check; any real factory package.

EMPLOYER ATTENTION:
- این بخش هنوز صفحه‌ای برای تست شما ندارد و فاز ۷ رسما شروع نشده است.
- یک سؤال بعدا از شما پرسیده می‌شود: اگر کالایی به اشتباه رسید انبار خورده باشد و بعد کنترل کیفیت آن را ضایعات اعلام کند، آیا سفارش باید «کسری» نشان دهد؟ پیشنهاد: بله، و بستن سفارش با ذکر دلیل باشد.

---

# Round 3 (5267ec3) and earlier history

ROUND 3 VERDICT: REWORK
PHASE/STEP: PHASE_07 / 07.3 part A — pure production engine (WORK AHEAD, phase not formally started)    COMMIT: 5267ec3 (engine rework 2 = 0abc11f; kit confirmation = 5267ec3)
REVIEWER: aleekhan-reviewer (independent, read-only on code), round 3, 2026-12-23, cloud-vm (no PostgreSQL used, ALEEKHAN_PRIVATE_DIR not set). The database part (07.2) is not reviewed here.
MEANING: REV-0941 to 0945 are closed and the counting rule is right when the pieces that leave a kit are separate pieces. One P1 is left: the person is asked the wrong question. "Nothing is cut or joined here" can be true and the count is still too high. The repair is small: the question, not the counting rule. After it, the rule "every cut part has an operation of its own" can become a warning.

HISTORY:
- Round 1 (2c03b17): PASS, REV-0931 to 0937. Its statement "no route is counted too high" was wrong.
- Round 2 (ebb2820): REWORK, REV-0941 to 0943 (P1), 0944 and 0945 (P3).
- Round 3 (5267ec3): REWORK, REV-0951 (P1), 0952 (P2), 0953 (P3).

CHECKS:
- R01 ✔ `git diff --stat ebb2820 HEAD` for `production/`, PHASE_07 tests, discovery, contract, reports: in scope. `models.py`, guards and DB tests belong to 07.2.
- R02 ✔ policy.py: APPROVED holds DEC-116 only; DEC-114 and DEC-115 are marked PROVISIONAL (DEC-068); DEC-117 and DEC-018 are in RECOMMENDED only.
- R03 n/a here (database part: other review).
- R04 ✘ Finished 9 where 8 bodies exist, after an honest confirmation (REV-0951).
- R05 ✘ The tests cover a *false* confirmation, not a true one that is still counted too high (REV-0951).
- R06 ✔ (contract) planned contract test passes. The meaning of the confirmation must change (REV-0951).
- R07 n/a No UI.
- R08 ✔ secret_scan findings=0; synthetic data only.
- R09 ✔ The engine files import no Django and write nothing.
- R10 n/a. R11 n/a.
- R12 ✔ Re-run: ruff check and format pass (825 files); mypy 524 files, no issue; engine + planned contract 244 passed (215 + 29, as reported); backend without DB 975 passed, 6 skipped, as reported. The campaign at scale 20 was not repeated.
- R13 ✘ Discovery 7.2.1: the definition of a kit contradicts its confirmation (REV-0951); "the total stays right" is not always true (REV-0953).
- R14 n/a Left to the employer at Gate time.

ROUND 2 ISSUES (my own routes, not the rewritten ones):
- REV-0941 closed: 02, 13, 15, 20, 27, 39 right in 200 of 200 runs; 26 (work on one of two fixed handles) refused with a useful text; 03 only too low, with warnings.
- REV-0942 closed: 36 right in 200 of 200 runs.
- REV-0943 closed: 38 right in 200 of 200 runs, warning names both operations.
- REV-0944 closed: 16 warns with `COUNTED_AS_ONE_UNIT` and both operations.
- REV-0945 closed: the text now limits the claim to the tested routes.

INDEPENDENT ORACLE (own scripts, not in the repository). 41 earlier routes, 8 new ones, and random processes of my own generator (2 to 4 parts, joins, parallel work with material coming in, nested assembly, parts named in any permitted way; 25 runs each). Two kinds of process, 1 500 each: (a) every part leaves the kit as its own piece; (b) one part comes in ready made and is worked on directly.

| Random processes | Current rule | Scratch copy without "every cut part has its own operation" |
|---|---|---|
| (a) separate pieces: too high | **0** | **0** |
| (a) too low, warned | 43 | 0 |
| (a) refused, `OPERATION_UNIT_UNCLEAR` | 280 | 0 |
| (a) refused, `SHARED_UNIT_ROUTE_NOT_SUPPORTED` | 195 | 247 |
| (a) right in every run | 982 | 1 253 |
| (b) one ready-made part: too high | **38** | **58** |

One further process of kind (b) did not reach the plan after replacement, in both columns; not analysed.

OPINION ON THE PROPOSAL "every cut part has an operation of its own":
- **Yes, it can become a warning, but only together with REV-0951.** When the confirmed statement is true in the sense "separate pieces", I found no too-high count without the rule: 0 of 1 500 random processes; routes 01, 05, 08, 11, 21, 30, 32 and 33 are all accepted and right in 200 of 200 runs; 03 and 29 become right instead of too low.
- **Not with today's question.** The rule catches some of the ready-made cases by luck (route 52: right with the rule, too high without). It does not catch them all (routes 50, 51), so it is no protection to rely on.
- This is testing, not a proof. The reason it holds: two parallel operations can share a piece only if that piece existed before both, and the corrected statement excludes exactly that.

REFUSALS IN PRACTICE:
- Acceptable: 23 (a strip named as a part), 26 and 35 (one of several pieces): the text says what to write. Two parallel groups directly after one another on one unit (`SHARED_UNIT_ROUTE_NOT_SUPPORTED`): a joining step between them solves it, but the text does not say so.
- Not acceptable for long: the eight routes above. See REV-0952.

ISSUES:
- REV-0951 [P1] docs/api/planned/phase-07.yaml (`KitConfirmation`, `confirmed_kit_operation_ids`), route.py `_KIT`, models.py `WorkOrderKit`, discovery 7.2.1 — the releasing person states "nothing is cut or joined there". What the count needs is something else: that parallel operations behind the kit do not work on the same piece. — repro: material and a **ready-cut** body are checked [no part] → edge paint of the body [body] and gluing the lining onto it [lining] in parallel → assembly → QC → pack; 10 bags, one spoiled at each. Nothing is cut or joined at the check, so the honest answer is yes. Result: attainable and finished 9, 8 bodies are left; the only warning is `OPERATION_WITHOUT_PART` for the check. Every BOM part has an operation, so the rule above does not help. TC/01 has such a start: PCK-010 "receive part and material". — the opposite error: discovery 7.2.1 counts "common cutting" and "a strip" as kits, and they are counted right (route 54), but there something **is** cut, so an honest person cannot confirm; one cutting operation for several parts (SHOE-020) cannot name one part either. — also without a kit: two starts, [body] and [lining], that both work on one ready-made body are counted apart, and nobody is asked. — expected fix: ask for the fact that is used. Best: the route check lists the pairs of parallel operations that are counted as *separate pieces* (the mirror of `COUNTED_AS_ONE_UNIT`), two starts included, and the person confirms that these never work on the same piece. At least: change the statement to "each part leaves here as its own piece; operations behind it that name different parts never work on the same piece". Cutting then is allowed. If the statement is not true, engineering names the same part or the assembly on both. — regression test required: this route, 51 (zip then paint, lining in parallel), common cutting confirmed, two starts on one piece.
- REV-0952 [P2] route.py `_shared_pairs` (`missing`) — a BOM part without an operation (bought in, cut elsewhere, forgotten) stops the release of ordinary routes of bag, belt and shoe, although it has nothing to do with the operations named. If the part is bought in, engineering would have to invent an operation. — expected fix: with or after REV-0951, turn the refusal into the warning `PART_WITHOUT_OPERATION` and count the pieces apart. Not before REV-0951. — regression test required: the eight routes; route 52 must be answered by the new statement.
- REV-0953 [P3] discovery 7.2.1 "What a count cannot see … the total stays right" — not always. — repro: zip and handles go onto one body in parallel, 5 bodies, 4 sets of each; if the zips go on bodies 1 to 4 and the handles on 2 to 5, 3 bags can be made. The engine says attainable 4, the join would accept a false fourth, and the order stays open until the half-finished bodies are changed or scrapped. — expected fix: say this in the text, and at the terminal prefer pieces that already passed the other branch. — regression test: none.

FOR PART B: do not build the confirmation screen or store confirmations with today's wording. The points from round 2 stay (key for `create_batch`, count the refused packages before the pilot).

EMPLOYER ATTENTION:
- فعلا تصمیمی از شما لازم نیست و چیزی برای تست آماده نشده است.
- شمارش اصلاح شده و درست است. فقط سؤالی که هنگام آزادسازی سفارش از مسئول پرسیده می‌شود باید دقیق‌تر شود: «آیا این کارهای هم‌زمان روی قطعه‌های جدا انجام می‌شود؟»
- پس از این اصلاح، بسیاری از مسیرهای عادی کیف، کمربند و کفش که الان رد می‌شوند پذیرفته خواهند شد.
