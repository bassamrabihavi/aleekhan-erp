VERDICT: REWORK (advisory: work-ahead, PHASE_08 not formally started, DEC-036 open)
PHASE/STEP: PHASE_08 / 08.2b (product tables) and the REV-1280..1286 fixes    COMMIT: ea4ed56 (parent 31b1ca7; 6190f9e adds only the sha)
REVIEWER: aleekhan-reviewer (independent, no source change), 2026-12-23. Probes and mutations in a scratch copy, synthetic data. ALEEKHAN_PRIVATE_DIR not set.

Two P1: the tables accept release records for more pieces than were submitted, and more shipped pieces than a permit allows. Both were reproduced on PostgreSQL with the deferred checks run and
no trigger switched off (scripts: `/tmp/p08/rev_probes/`, not in the repository). The rest of the work is solid: the claims in the report that I re-ran are true, the migrations are reversible, and REV-1280..1285 are closed.
No engine or port uses these tables yet, so nothing is wrong in running data. They must be right before PHASE_09 puts a foreign key on the release record.

## A. REV-1280..1286
| Finding | Result |
|---|---|
| REV-1280 | Closed. No document right left for the four roles; files only through the case or permit, CLEAN, at most S2, audited; other files 404. Code read, HTTP test passed. |
| REV-1281 | Closed. Engine and trigger both refuse who opened, edited, contained, analysed, owned or did an action. Not covered, and declared: who only planned an action. |
| REV-1282 | Closed. An owner without the right is refused at creation and change. |
| REV-1283 | Closed. The refusal says what to do. |
| REV-1284 | Closed. 2dc13b2, DEC-145 and DEC-147 are named; the wrong commit title is corrected in the text. |
| REV-1285 | Closed. I removed each rule again: both are now detected. |
| REV-1286 | Open as agreed, waits for the PHASE_06 migration. |

## B. CHECKS
- R01 ✔ `git diff 31b1ca7 ea4ed56 -- control handoff` is empty. Edits in tests of other phases are declared and justified; the removed block in `test_phase01_schema.py` restores the original comparison.
- R02 ✔ with the questions below. No grade, criterion, sampling number or limit is seeded. Undecided points are named as open.
- R03 ✘ REV-1290, REV-1291. Otherwise: own round trip to 0703 and to 0057: 0 lines of difference (schema and matrix rows). Keys, checks and indexes present; UUID key for PHASE_09.
- R04 ✘ REV-1290, REV-1291, REV-1292. Locks are taken before the sums are read; append-only and terminal rules hold.
- R05 ✘ DEC-145 can be undercut once a sampling table exists (REV-1294). Without a table it holds.
- R06 ✔ for the four new file operations. The product tables have no API.
- R07 n/a
- R08 ✔ `roles_check.sh`: 418 passed, 0 failed, run by me: no DELETE on the 17 tables, no UPDATE on the 11 append-only ones. Secret scan: log read only.
- R09 ✔ No write to a table of another phase; PHASE_07 rows are read and locked in the agreed order.
- R10 n/a. R11 ✔ rollback guard refuses while a row exists (test passed).
- R12 ✔ with REV-1295. Figures in the report that I re-ran are reproducible.
- R13 ✔ Discovery, notes and report agree with the code, except the points below.
- R14 n/a Left to the employer at Gate time.

## C. ISSUES
- REV-1290 [P1] `backend/platform_core/migrations/0805_phase08_product_quality_guards.py`, `phase08_release_record_guard` (withdrawal branch, permit sum) and `phase08_return_holds` — a release record can be withdrawn, and corrected, after its goods came back and were released again, or after they were shipped under its permit. The guard looks at open notices, RECEIPT_ENTRY_ERROR and PHASE_07 receipts only. It ignores our own return parts and permit uses. A record from a customer return never has a receipt, so nothing stops it. The permit sum also leaves out a withdrawn record but still subtracts what it gave back.
  — repro (all accepted):
  (a) submit and release 10 (r1), receive; return 10, new record r2; return r2, new record r3; withdraw r2 and correct it: r3 and the correction are both ACTIVE, 20 pieces from 10.
  (b) permit 10: r1 10 shipped by mistake and returned (r2), the same again (r3), withdraw r2, release 10 more (r4): r3 and r4 are both shipped, 20 on a permit of 10.
  (c) permit 10: return record of 5 shipped, then withdrawn, then 10 more released and shipped: 15 on a permit of 10.
  (d) r1 received 10, 5 released again after GRADE_ERROR, receipt taken back, count zero, r1 withdrawn and corrected: 15 active from 10.
  — expected fix: no withdrawal, correction or reversal of a record that any return part, permit use or blocked-goods decision names; subtract give-backs only of records that are not withdrawn. Until PHASE_09 exists, consider refusing the withdrawal of every CUSTOMER_RETURN record, because its receipt cannot be seen.
  — regression test required: (a) to (d), and a race of withdrawal against a permit use.
- REV-1291 [P1] same file, `phase08_return_reinspection_guard`, `phase08_return_part_guard`, `closed_for_receipt` branch — a return is limited by the whole record, not by what was received or noticed, and the pieces never received stay open on the old record. The report declares a part of this as "not specified"; it is not a safe state.
  — repro (all accepted):
  (a) release 10, receive 3, notice 3, count 10, release 10 again, then receive the other 7: 20 active from 10.
  (b) the same with GRADE_ERROR, then close 7 for receipt and correct them: 17 new pieces. The closing does not subtract what already came back.
  (c) one receipt of 5, taken back once, named by two RECEIPT_ENTRY_ERROR returns: 10 released again for 5 pieces. `receipt_id` is not unique.
  — expected fix: refuse a count above the noticed quantity until the employer decides; where the receipts are visible, also above the received quantity; subtract returned parts when closing; one RECEIPT_ENTRY_ERROR return per receipt.
  — regression test required: (a), (b), (c).
- REV-1292 [P2] same file, `phase08_blocked_goods_guard`, `phase08_return_part_guard`, `phase08_permit_use_guard` — blocked goods, returned parts and shipped pieces of one record are each limited by its quantity, but never together. — repro: record 10, blocked-goods scrap 10 posted out, then GRADE_ERROR return of 10 released again: accepted. Or scrap 10, lift the hold, ship 10 under the permit: accepted. The stock ledger of PHASE_09 should stop the second half; it does not exist yet. — expected fix: one sum per record under its row lock: issued or open blocked goods + returned parts + closed part ≤ quantity, and permit use ≤ quantity − blocked goods. — regression test required: both.
- REV-1293 [P2] same file, `phase08_permit_use_guard` — shipping checks only state and window of the permit. Discovery §4.2a / P08-INV-12 asks for the whole match rule again at dispatch, including the grade the order requires now. — repro: order A, permit A to B, release 5; the required grade becomes A+ (set directly in the test); USE 5 is accepted. — expected fix: the same match rule at USE, or state clearly that only the booking service checks it, with a test there. — regression test required: yes.
- REV-1294 [P2] same file, `phase08_disposition_line_guard` — with a sampling table the decision is not tied to the quantity that the sample was drawn for. — repro: submission 50; 48 released, 2 held; second inspection of the 2; the first decision is reversed; the second inspection now releases 50. Not reachable before a factory table is approved. — expected fix: keep the open quantity at submission and decide at most that. — regression test required: yes.
- REV-1295 [P2] `backend/platform_core/tests/test_phase08_product_schema.py` — 6 of 14 further rules can be removed without a red test (54 passed each): a permit for another standard; a permit for another technical package; more given back than shipped; closing with nothing received; closing while a return holds the record; a correction after a reversal (this one looks redundant, the same-transaction rule also stops it). — expected fix: tests for the first five; drop or test the sixth. — regression test required: those tests.
- REV-1296 [P2] same guard file, `phase08_worked_on_inspection`, `phase08_product_hold_guard` — two gaps in "nobody decides on his own inspection" (DEC-143). (a) A person who edits the DRAFT (quantity, note) is recorded only in `updated_by` and may then decide it. Cases have `content_editors` for this. (b) Who inspected the goods may lift the hold on them; withdrawing or correcting is refused to him. — repro: both accepted. — expected fix: record the editors and count them as workers; refuse (b), or get an answer that it is allowed. — regression test required: both.
- REV-1297 [P3] same file, inspection and measurement guards — a FINAL A+ and its release are accepted for an inspection without any value, and for one whose visual result is NON_CONFORMING recorded as NOT_JUDGED. The report does not say so. — expected fix: name it as a duty of the 08.3 engine (every characteristic answered, judgement compulsory where a limit exists), or a database rule. — regression test required: in 08.3.
- REV-1298 [P3] same file, `phase08_return_disposition_guard` — takes order, batch, order, batch in ascending batch id. A serial may have a second work order after the first is closed; then an order is locked after a batch, against the agreed order. Two such returns can deadlock; the sums stay right. Found by reading, not reproduced. — expected fix: all orders first, then all batches. — regression test required: yes.
- REV-1299 [P3] same file — a record withdrawn without a correction in the same transaction is a dead end while another record of the same decision is received: no later correction, and no reversal. The pieces can then be decided by nobody. — repro: 5 + 5 released, the first received, the second withdrawn alone. — expected fix: a later correction or a new inspection for this case, or refuse a lone withdrawal then. — regression test required: yes.
- REV-1300 [P3] `production/ports.py` (`QcRelease`), notes §24 — the tables of PHASE_07 accept a receipt under a WITHDRAWN record, and of a closed part under a held one; the port result carries neither state nor closed quantity. PHASE_09 has to check both under the record lock (agreed). — expected fix: when the port is connected, return state and receivable quantity and refuse there. — regression test required: a joint test with PHASE_09.

## D. The seven design decisions and the open questions
| Point | Judgement |
|---|---|
| 1 no incoming inspection | Safe. N8-4 is for the employer. |
| 2 one record list, every return has a notice | Safe. |
| 3 a sampling table counts only when the standard names it | Safe: otherwise everything is inspected. |
| 4 permit compared with the grade required at the release | Right. Do the same at dispatch (REV-1293). |
| 5 closed quantity gives no room back | Safe: it can only refuse too much. Employer, not urgent. |
| 6 correction replaces the whole quantity, with a file | Quantity rule is safe. But the same person may release, withdraw and correct A to A+ without a new inspection (reproduced). **Employer.** |
| 7 invalid calibration refuses nothing | Truthfully recorded, not blocking. **Employer (N8-7)** before real use. |
| May the releaser withdraw | Safe alone, it only stops goods. Together with a correction see 6. |
| Count above the notice | **Not safe as built** (REV-1291). Refuse until decided. |
| Product hold and blocked goods not compared with received quantity | Not safe alone (REV-1292). |

## E. Run by me
| Check | Result |
|---|---|
| all `test_phase08_*.py` and the PHASE_08 API contract | 262 passed |
| planned contract, PHASE_01 schema, table list, PHASE_07 migrations, integration events | 90 passed |
| the three PHASE_06 reds on a clean export of 31b1ca7 | **claim confirmed**: 3 failed, 122 passed, the same three tests, because DEC-015 and DEC-016 are APPROVED |
| the same two files on this commit | 3 failed (the same), 122 passed |
| ruff check, ruff format, mypy (614 files), makemigrations --check | clean |
| round trip 0703 and 0057, both with a fresh comparison database | 0 lines |
| roles_check.sh | 418 passed, 0 failed |
| own mutations: 14 rules of 0805 | 8 detected, 6 missed (REV-1295) |
| own mutations: 2 rules of REV-1285 | 2 detected |
| own probes | 18 scenarios, results in section C and D |

## F. Not run
Full suite (DEC-083); other PHASE_06 and PHASE_07 tests, PHASE_02 to 05, route parity and BOLA (logs read); `db_roundtrip.sh`; the 76 mutations of the implementer; secret scan; frontend; golden tests with factory data.
No own concurrency probe: races judged from the code and the implementer's race tests, which passed here.

EMPLOYER ATTENTION:
- اگر هنگام برگشت، تعداد شمرده‌شده بیشتر از تعداد اعلام‌شده باشد چه شود؟ پیشنهاد: ثبت نشود تا اختلاف روشن شود.
- آیا مدیر کیفیت می‌تواند گرید کالایی را که خودش آزاد کرده، بدون بازرسی دوباره بالا ببرد؟ پیشنهاد: نه؛ بازرسی دوباره یا تأیید نفر دوم لازم باشد.
- آیا بازرس همان کالا می‌تواند توقف آن را بردارد؟ پیشنهاد: نه.
- اگر کالیبراسیون ابزار معتبر نباشد، نتیجهٔ بازرسی پذیرفته شود؟ (N8-7، هنوز باز)
