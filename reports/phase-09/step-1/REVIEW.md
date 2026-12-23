VERDICT: PASS (round 4, advisory)
PHASE/STEP: PHASE_09 / 09.1 — Discovery & Contract (work-ahead, phase not formally started)    COMMIT: eeca1c2 (diff against 2859dd9)
REVIEWER: aleekhan-reviewer (independent, read-only on code), 2026-12-23, cloud, no ALEEKHAN_PRIVATE_DIR, no PostgreSQL. No P0 or P1 open. REV9-26, -27 and -28 (P2) must be closed before 09.2 / 09.3 build on these texts. Rounds 3, 2 and 1 are kept below.

CHECKS (round 4):
- R01 ✔ `git diff --stat 2859dd9 eeca1c2`: 12 files, all PHASE_09 or this report folder; status file, lock, handoff and shared registers untouched.
- R02 ✔ Every answer compared with the decision log (branch gezt1z, 40e6fe5): DEC-020, 107, 108, 109 (b), 125 to 128 (a), 129 (b), 130, 131, 132 (a) agree in option and time. The 04:45 answer on new sales documents is only in DECISION_LOG.md:528 (REV9-29 d). DEC-019 is still OPEN there and is still a gate here.
- R03 ✔ Design only, no migration. Gaps: REV9-26, REV9-28.
- R04 ✔ No in-place reversal is left in contract or machine (test); a wrong entry is a mirrored return. Gap: REV9-27.
- R05 ✔ Reviewer probes: a departure recorded by mistake re-opens the serial; opening stock, earlier deliveries and ALLOCATED are gone; DEC-019 gates pick and dispatch. Gaps: REV9-26, REV9-28.
- R06 ✔ 48 operations, 41 paths, 63 schemas, 4 MFA permissions counted by the reviewer; merged contract validates; roles per permission agree with DEC-108.
- R07 n/a No UI.
- R08 ✔ `tools/secret_scan.py` findings=0 (reviewer run); no personal, money or contact data seen in the diff.
- R09 ✔ No direct write to other modules. The wrong-receipt route does not fit PHASE_07's committed interface: REV9-27.
- R10 n/a. R11 n/a.
- R12 ✔ Reviewer re-run: 46 passed (11 + 35), ruff clean, 496 files formatted, mypy clean on 4 files; same as the logs. Full suite, database and UI not run, as declared.
- R13 ✔ REPORT §11 to §13 match the diff. Stale header and summary: REV9-29.
- R14 n/a Left to the employer at Gate time.

ROUND 3 ISSUES: REV9-20 closed (`x-aleekhan-planned-roles`, test). REV9-21 closed (return per line, refusal opens its return at once). REV9-22 and REV9-23 no longer apply (DEC-109 b removed both functions). REV9-24 closed (all ids in the log). REV9-25 closed; the consequence of (f) returns as REV9-27.

ISSUES (new):
- REV9-26 [P2] docs/discovery/PHASE_09_DISCOVERY.md:203, :216-219, :250; docs/api/planned/phase-09.yaml:2222-2225 — a departure "recorded by mistake" gives the whole authorised quantity back to outstanding and to the sales document at authorisation, before anybody counts. The shortfall rule is written for refused goods only ("lost, still owed"). For this origin, pieces that are not found most likely did leave. The permit is treated differently: given back only at settlement, for what did not leave (:159-161). — repro: ordered 10, departure 10, all 10 authorised as DISPATCH_ENTRY_ERROR, only 3 found: outstanding stays 10 and the document has 10 again; `quantity_refusals` for 10 more returns `()`, so up to 17 pieces leave against 10 ordered, against DEC-128 (a). P2, not P1, because nothing is wired and dispatch is gated by DEC-019. — expected fix: on counting, the uncounted part goes back to "in transit" and is drawn from the document again, and the freed quantity cannot be used before the count; or give back only the counted part. Same rule for stock, document, serial and permit. — regression test required: authorised 10, counted 3.
- REV9-27 [P2] docs/discovery/PHASE_09_DISCOVERY.md:168-171 (INV-09-13), :89-91; REPORT.md §13 — closing a RECEIPT_ENTRY_ERROR return books the released part with `apply_fg_receipt` under the new QC release. PHASE_07's committed interface (branch w4pp16, 1c90978) refuses this: a receipt needs a submission and a disposition of a final gate (PHASE_07_DISCOVERY.md:849-850, `book.py` `receive`, `QC_RELEASE_UNKNOWN`), and a release from a return has neither. REWORK or SCRAP fails too: units sent back must be ≤ the net received quantity of the batch (P07-INV-17, :472), which is 0 after `reverse_fg_receipt` when this was its only receipt. "A refusal there undoes everything", so the return can never be closed and the goods stay in quarantine. PHASE_08's committed text (8c1ff2a, §4.2b, §4.4) still names `reverseDispatch`, a request with a shipment line only, and two origins. The report cites PHASE_08's acceptance in messages, and nothing from PHASE_07. It fails closed. — expected fix: agree the second booking and the rework / scrap case with PHASE_07 (which receipt id, submission and disposition count), record it in §4 as open until both texts are committed. — regression test required (09.3 / 09.6): wrong receipt of 10, 8 found, closed as RELEASED, REWORK and SCRAP.
- REV9-28 [P2] backend/platform_core/dispatch/rules.py:134-145 — `already_returned` "counts every return of the line that is not cancelled, arrived or not". Used as written it refuses valid returns. (1) `in_transit` is already reduced by an earlier entry-error return, so that is subtracted twice: line of 10, first 4, then 3 of the remaining 6 → `RETURN_EXCEEDS_DELIVERED`. (2) Origins are mixed: received 6, 4 corrected earlier as an entry error, return of 3 accepted pieces → refused. (3) Authorised 5, only 2 arrived, closed: §6.3 (:217-218) says the other 3 may be authorised again; the rule refuses unless the counted quantity is used. The test passes `already_returned=0` for the entry error, so it does not show this. — expected fix: count per origin, the counted quantity once the return is counted and the authorised one before; nothing for pieces still in transit. State the same in the contract (phase-09.yaml:2220-2222) and in the table constraint. — regression test required: the three cases.
- REV9-29 [P3] stale or incomplete text —
  (a) PHASE_09_DECISION_INPUTS.md:134, :136 and phase-09.yaml:1097, :1103: the N9-11 gate stays "until it has a DEC id"; it is DEC-131 now. N9-8 (:112) is DEC-130 and N9-9 (:119) is DEC-132; the ids are missing.
  (b) Same file :88, :131, :143-145: "Blocks", "Not defaultable" and "until answered a lost quantity cannot be recorded" contradict the answers above them. PHASE_09_DISCOVERY.md:191 still calls lost goods "a proposal".
  (c) PHASE_09_DISCOVERY.md:236 (guard of `authorizeReturn`) and :129 (Σ per origin) omit the limit for DISPATCH_ENTRY_ERROR, "at most what is in transit", which :250 and the contract have.
  (d) The answer of 04:45 UTC has no row in DECISION_LOG.csv. The card label passed to this review reads «فقط برای کالای برگشتی» and does not name lost goods; the log and these texts do. PHASE_09_DISCOVERY.md:216 also adds refused goods. Say which part is reading.
  (e) After a departure that never happened, the serial stays PARTIALLY_DELIVERED although nothing left (`ever_shipped`, reviewer probe). State this as intended or correct it.
  (f) `returnFgReceipt` and its closing touch the serial and the batch, but INV-09-05 orders from the order line and INV-09-13 from the batch; no single order covers both. PHASE_07 also locks the work order first.
  (g) REPORT.md:6, :8 and REPORT.json:2 still name 00c068f and "have not confirmed"; REPORT.json:14 says "other N9-x open … N9-12 not defaultable", against REPORT.md:112. REPORT.md:21 says 15 conflicts, there are 16; "Every N9 question is answered" is not true for N9-4.

EMPLOYER ATTENTION:
- شروع رسمی فاز ۹ هنوز ثبت نشده است؛ این کار فقط آماده‌سازی است.
- برای اطلاع (DEC-109): سفارش‌هایی که قبل از شروع سیستم نصفه تحویل شده‌اند، در سیستم کامل بدهکار دیده می‌شوند. قبل از پایلوت باید روش ورود آن‌ها (مثلاً فقط با تعداد باقی‌مانده) را تأیید کنید.
- تأیید کوتاه: برای ارسال دوبارهٔ کالای گم‌شده یا پذیرفته‌نشده در محل مشتری هم، مثل کالای برگشتی، حوالهٔ جدید لازم است؟
- تا ثبت نهایی جدول گرید (DEC-019) هیچ ارسالی ممکن نیست.

---

# Round 3 (commit 2859dd9) — kept as written

VERDICT: PASS (round 3, advisory)
PHASE/STEP: PHASE_09 / 09.1 — Discovery & Contract (work-ahead, phase not formally started)    COMMIT: 2859dd9 (diff against 00c068f)
REVIEWER: aleekhan-reviewer (independent, read-only on code), 2026-12-22, cloud, no ALEEKHAN_PRIVATE_DIR, no PostgreSQL. No P0 or P1 open. REV9-20 … REV9-24 (P2) must be closed before 09.2 / 09.3 build on these texts. Rounds 2 and 1 are kept below.

CHECKS (round 3):
- R01 ✔ `git diff --stat 00c068f 2859dd9`: 13 files, all PHASE_09 or this report folder; status file, lock, handoff and shared registers untouched.
- R02 ✔ Answers N9-1 (b), N9-2 (a), DEC-020 (b) are marked as answers, N9-7 as PROVISIONAL, and the thread's own reading of DEC-020 is labelled as such. Only DEC-107 (N9-2) is evidenced in a decision log (7c98ab2, branch gezt1z); the others: REV9-24.
- R03 ✔ Design only, no migration. Gaps: REV9-22, REV9-25.
- R04 ✔ Release limit now includes goods put back from returns; receipt reversal, blocked-goods issue and permit use are planned as one transaction each (INV-09-02, -11, -12, -13).
- R05 ✔ Rules match DEC-020 (b): reviewer probes gave 3 of 10 → PARTIALLY_DELIVERED, 3 + 7 left → CLOSED, return / refusal / loss → open again. Removing the receipt-document input matches DEC-107; the sales document still blocks. DEC-019 still gates pick and dispatch in rules.py and contract.
- R06 ✔ 53 operations, 46 paths, 66 schemas, 6 MFA permissions confirmed; merged contract validates; no `closeSerial` / `reopenSerial` left. Wrong role text: REV9-20.
- R07 n/a No UI.
- R08 ✔ `tools/secret_scan.py` findings=0 (reviewer run); no personal, money or contact data seen in the diff.
- R09 ✔ No direct write to other modules. PHASE_08's text (67339e5) confirms most of the agreement. PHASE_07's committed text (1e48a7d) does not yet: REV9-25.
- R10 n/a. R11 n/a.
- R12 ✔ Reviewer re-run: 44 passed (9 + 35), ruff clean, 496 files formatted, mypy clean on 4 files; same as the logs. Full suite, database and UI not run, as declared.
- R13 ✔ REPORT §9 / §10 match the diff. Rest: REV9-24, REV9-25.
- R14 n/a Left to the employer at Gate time.

ROUND 2 ISSUES: REV9-15 closed (INV-09-02, `ReturnCloseRequest`, §4). REV9-16 closed by DEC-107 for the document side; opening stock has another blocker, REV9-22. REV9-17 closed for the remainder in transit; side effect REV9-21. REV9-18 and REV9-19 closed.

ISSUES:
- REV9-20 [P2] docs/api/planned/phase-09.yaml:1228 (`enterSalesDocument`), :1333, :2107 (`authorizeReturn`), :2322, :2460 (`proposeEarlierDelivery`) — all 53 operations say "N9-1, answered: material warehouse roles", also those that PHASE_09_DECISION_INPUTS.md:27-37 and DISCOVERY §7.1 leave with Commercial. Seeding the matrix from the contract would let the warehouse enter the sales document and authorise returns, against 21_28 QA 27. — repro: list the description of every `x-aleekhan-permission`. — expected fix: name the role per permission (Commercial, `warehouse_officer`, `warehouse_manager`); both roles where the machine says so (`createShipment`, `confirmCustomerReceipt`). — regression test required: Commercial-only permissions are not described as warehouse permissions.
- REV9-21 [P2] PHASE_09_DISCOVERY.md:226-234; phase-09.yaml:1965-1970; rules.py:54 — returns do not work with the optional customer receipt. (1) §7.1 says a return from a DISPATCHED shipment starts with `confirmCustomerReceipt` "for that line", but the state leaves DISPATCHED only when every piece of every line is accounted for, and `authorizeReturn` starts only from CUSTOMER_RECEIVED. In a shipment of two lines, a return on line 1 needs a receipt for line 2 that nobody has reported; so the employer's "a later return re-opens it" is not reachable without a false record. (2) The contract opens a REFUSED return as soon as a refused quantity is given; §7.1 opens it only at DISPATCHED → RETURN_PENDING. With 7 received, 2 refused and 1 unknown, the serial is open again but the 2 pieces have no return to arrive under. — expected fix: allow a return per line once that line's received quantity covers it, whatever the shipment state; open the REFUSED return when the refusal is recorded; align the three texts. — regression test required: both cases.
- REV9-22 [P2] PHASE_09_DECISION_INPUTS.md:91-101; PHASE_09_DISCOVERY.md:75; phase-09.yaml:3017 (`FgCountLineRequest`) — the N9-7 (a) default cannot be carried out for opening stock. A count line and the ledger need a QC release, but PHASE_08_DISCOVERY.md:248-249 (branch 30sdj2, 67339e5, 17:38 UTC) says its release needs a work batch and an inspection, which such goods do not have, and that no operation creates one, "to be settled when N9-7 is answered". The default was applied at 19:36 UTC without recording this. It fails closed. — expected fix: add the conflict to §3 / §4, agree with PHASE_08 / 07 on a release without a batch, and mention it to the employer. — regression test required (09.3): opening stock from inspection to dispatch.
- REV9-23 [P2] phase-09.yaml:2460, :2519; PHASE_09_DISCOVERY.md:119 (§5 `dispatch_earlier_delivery`), §6.3 — an approved earlier delivery can now close a serial by itself, but it cannot be corrected (no reversal, no state after APPROVED), and goods from it cannot come back, because a return needs a shipment line. A typing error of 10 for 1 closes the serial for good. §6.3 has no row for it, and `approveEarlierDelivery` does not state the limit "at most outstanding" (SHIP_EXCEEDS_ORDER). — expected fix: a two-person correction with a mirror record; say how such goods are returned; add the row and the limit. — regression test required: correction re-opens the serial.
- REV9-24 [P2] PHASE_09_DECISION_INPUTS.md:11, :28, :92; REPORT.md §6 — DEC-020 (b), N9-1 (b) and the PROVISIONAL N9-7 are in no decision log on any fetched branch, while DEC-068 asks for the log entry when a default is applied, and REPORT §6 lists them as answered without saying so. This review could not verify those card answers from a committed record. — expected fix: the coordinator logs them with ids and times; the report says "not yet logged". The gates in the contract rightly stay until then. — regression test: none.
- REV9-25 [P3] small gaps and stale text —
  (a) PHASE_09_DISCOVERY.md:150: INV-09-07 omits changes of the ordered quantity and approved earlier deliveries as triggers, although the contract has both causes (phase-09.yaml:4062), and §4 (l.100) does not ask PHASE_02 to call the recomputation. The `cause` list has no value for closing a serial when its return is closed (replacement already sent: reviewer probe gives PARTIALLY_DELIVERED with one open return, CLOSED without it).
  (b) An open return keeps a serial open even when the full quantity has left again. That is a reading too, but DECISION_INPUTS "My reading" does not list it.
  (c) l.34, l.77: FG-01 and the Gate say "closed only after full delivery"; now "left" counts as delivered. C9-15 records the conflict with DOMAIN only. `dispatch.serial.delivered` is sent while goods are still under way; say so for its readers.
  (d) `EligibilityResult` (:2867) and `FgStockRow` (:3510) carry only refusal reasons, so the warning "Rahkaran receipt missing" of DEC-107 is not visible at dispatch, nor anywhere for opening stock and returns.
  (e) l.114: `fg_receipt` has no reversal columns, and the fate of a discrepancy opened by a reversed receipt is not stated.
  (f) l.85 calls the rework of customer returns an open item of PHASE_07; its text 1e48a7d has solved it. INV-09-13 (l.163) names service calls as agreed, while that text still consumes `fg.receipt.*` events and has none of these names. Note that it is agreed in messages only.
  (g) DECISION_INPUTS l.46-47 still says DEC-107 needs an id and that "who enters" is open, against l.31; its priority is P0 here and P1 in the addendum. The Persian draft l.57 still names «مدیر انبار محصول», a role that no longer exists.

EMPLOYER ATTENTION:
- شروع رسمی فاز ۹ هنوز ثبت نشده است؛ این کار فقط آماده‌سازی است.
- برای اطلاع (DEC-020): با جواب شما، سریال با خروج کل تعداد بسته می‌شود، حتی اگر کالا هنوز در راه باشد. مرجوعی باز، سریال را تا تعیین تکلیف باز نگه می‌دارد؛ اگر این برداشت درست نیست بگویید.
- تأیید لازم (N9-7): موجودی و ارسال‌های قبل از سیستم فعلاً با پیش‌فرض موقت «الف» است. برای تأیید QC موجودی اول دوره هنوز راهی در سیستم طراحی نشده است.
- تصمیم لازم (N9-12): کالای گم‌شده در راه هنوز به مشتری بدهکار است؟
- تا ثبت نهایی جدول گرید (DEC-019) هیچ ارسالی ممکن نیست.

---

# Round 2 (commit 00c068f) — kept as written

VERDICT: PASS (round 2, advisory)
PHASE/STEP: PHASE_09 / 09.1 — Discovery & Contract (work-ahead, phase not formally started)    COMMIT: 00c068f (rework 1e4b2bb + 00c068f, diff against 1805452; report cb285aa)
REVIEWER: aleekhan-reviewer (independent, read-only on code), 2026-12-22, cloud, no ALEEKHAN_PRIVATE_DIR. No P0 or P1 open. The P2 issues below must be closed before 09.2 / 09.3 build on these texts. Round 1 is kept below.

CHECKS (round 2):
- R01 ✔ `git diff --stat 1805452 HEAD`: only the PHASE_09 files and this report folder; status file, lock, handoff and shared registers untouched.
- R02 ✔ Lost goods, reconciliation and the receipt-side document are now put to the employer (DECISION_INPUTS N9-12, DEC-020, N9-2) and labelled as proposals.
- R03 ✔ Design only. Limits per release, return origin, repeatable departure and two-user approvals are planned (DISCOVERY §5). Gap: REV9-15.
- R04 ✔ Returned goods sit under their return, not under a release (INV-09-10); only `closeReturn` takes them out.
- R05 ✔ Unknown serial status, missing, entered, cancelled or conflicting sales document all block (reviewer read rules.py:151-194; tests pass). Open decisions gate pick, dispatch and customer receipt.
- R06 ✔ 53 operations, 46 paths, 65 schemas confirmed; the merged contract validates. No reference to the two removed operations remains in docs or backend.
- R07 n/a No UI.
- R08 ✔ `tools/secret_scan.py` findings=0 (reviewer run). No request schema takes a typed `…_by` (tested).
- R09 ✔ No direct write to other modules; needed PHASE_02 / 05 changes are listed in §4. PHASE_07 / 08 agreement is still pending, as reported.
- R10 n/a. R11 n/a.
- R12 ✔ Reviewer re-run: 42 passed (9 + 33), ruff, format (496 files) and mypy clean; same as the logs. Full suite, database and UI not run, as declared.
- R13 ✔ REPORT §6a matches the diff, except where noted below.
- R14 n/a Left to the employer at Gate time.

ROUND 1 ISSUES:
- REV9-01 closed: allow-list, test over all `SerialStatus` values and unknown ones; ALLOCATED is explained in INV-09-04.
- REV9-02 closed: `moveFgStock` excludes goods under a return, `postFgReceipt` excludes releases from a return, re-keying postings exist. Rest: REV9-15.
- REV9-03 closed: INV-09-04, `DispatchFacts` and `cancelSalesDocument` cover it; a line is drawn from the match.
- REV9-04 closed: whole shipment summed per serial and per document line; missing key = nothing left; negative limits refused.
- REV9-05 closed: §6.3, `dispatch_seq`, return origin, counted ≤ authorised. The refused example gives outstanding 3. Rest: REV9-17.
- REV9-06 closed. Side effect: REV9-16.
- REV9-07 closed: the three texts and the machine say nothing ships before DEC-019.
- REV9-08 closed: opening is an approved count; earlier delivery is proposed and approved by two users.
- REV9-09 closed: N9-12, C9-15, `close_refusals`.
- REV9-10 closed: normalised key, raw text kept, warning on similar numbers; the remaining risk is R9-9.
- REV9-11 closed: C9-14, §4.
- REV9-12 closed. REV9-13 closed. REV9-14 closed except REV9-18.

ISSUES (new, all from the rework):
- REV9-15 [P2] DISCOVERY INV-09-02 l.120; phase-09.yaml `ReturnCloseRequest` — the release limit does not cover returned goods put back by `closeReturn`. The list in INV-09-02 (receipts, opening, count surplus) omits RETURN_RELEASED, and the close request does not say Σ RELEASED ≤ quantity of the new release. Read by the list, a new release of 3 fully used by `closeReturn` still leaves room for a count surplus of 3. Also, the whole scheme depends on PHASE_08 marking a release as "from return X", which §4 does not ask for. — expected fix: add RETURN_RELEASED to the limit, add the check to `closeReturn`, and ask PHASE_08 for the link. — regression test required (09.3).
- REV9-16 [P2] DISCOVERY INV-09-04; rules.py `receipt_document_missing`; N9-2 / N9-7 — with the strict receipt rule as default, two kinds of goods can never ship: opening stock (count, no `fg_receipt`) and re-inspected returns (new release, never received by `postFgReceipt`). `matchReceiptDocument` needs a receipt, so there is nothing to match. It fails closed. — expected fix: state which document counts for each origin (for example the original receipt for a return), or that they wait for N9-2; mention it to the employer in N9-2 / N9-7. — regression test required (09.3).
- REV9-17 [P2] phase-09.yaml `CustomerReceiptRequest` against N9-12 — the request needs received + refused + lost = shipped, while N9-12 says that until answered lost pieces "stay in transit". If 7 of 10 arrive and 3 are lost, the 7 cannot be recorded, or the clerk books the 3 as refused, which raises outstanding without the N9-12 answer. §6.3 has the same bypass: refused goods that never arrive become a "recorded missing quantity" that is already owed. — expected fix: allow a partial receipt with a remainder in transit (and its shipment state), or say clearly that the whole receipt waits; treat refused-but-missing under N9-12. — regression test required.
- REV9-18 [P3] return details — `cancelReturn` may cancel a system-opened REFUSED return, after which those pieces have no way back; Σ qty per origin does not say whether cancelled returns and the uncounted rest of a return free the quantity; the path of REWORK goods back into stock is not described; `FgCountLineRequest` requires a release, so goods under a return cannot be counted. In the Persian draft, item 7 omits the question about a new sales document for re-sending, and item 5 (b) differs from N9-4 (b).
- REV9-19 [P3] stale text — DISCOVERY §2 still gives the balance as serial × QC release × location, and §5 `dispatch_shipment_line` still says later returns are in `dispatch_return_line`, which now holds dispositions; §7.1 lists the reversal as a normal transition while rules.py leaves it out until N9-6.

EMPLOYER ATTENTION:
- شروع رسمی فاز ۹ هنوز ثبت نشده است؛ این کار فقط آماده‌سازی است.
- تصمیم لازم (N9-2): ارسال بدون تطبیق رسید محصول در راهکاران مجاز است؟ تا جواب شما مجاز نیست؛ با این حالت، موجودی اول دوره و مرجوعی هم فعلاً قابل ارسال نیستند.
- تصمیم لازم (N9-12): کالای گم‌شده در راه هنوز به مشتری بدهکار است؟
- تصمیم‌های DEC-019 (جدول گرید) و DEC-020 (بستن سریال) باز است و قبل از DEC-019 هیچ ارسالی ممکن نیست.

---

# Round 1 (commit 1805452) — kept as written

VERDICT: REWORK
PHASE/STEP: PHASE_09 / 09.1 — Discovery & Contract (work-ahead, phase not formally started)    COMMIT: 1805452 (report in e376e92)
REVIEWER: aleekhan-reviewer (independent, read-only on code), 2026-12-22, cloud, no ALEEKHAN_PRIVATE_DIR. Advisory verdict (DEC-036). REV9-xx are temporary numbers.

CHECKS:
- R01 ✔ Scope: `git show --stat 1805452` = 8 new files only; status file, lock, `handoff/` and shared registers untouched. `rules.py` is 09.3 work done early; it is disclosed (REPORT §1) and imported by tests only. Formal start is still required.
- R02 ✘ Most open rules are labelled as proposals, but REV9-06, -07 and -09 present or default rules that no source supports.
- R03 ✘ Design only, no migration. The planned constraints have gaps: REV9-02, -04, -05, -08.
- R04 ✘ Append-only ledger, idempotency, audit and outbox are planned (DISCOVERY §6.1), but a returned or opening quantity can enter stock twice (REV9-02, REV9-08).
- R05 ✘ Gate examples 3/10 and 7/10 reproduce. The rules fail open on an unknown serial status (REV9-01) and have no input for the dispatch document's state (REV9-03).
- R06 ✘ 51 operations, 44 paths, 62 schemas confirmed; the merged contract validates; every operation has a permission; If-Match and Idempotency-Key are tested. Gaps: REV9-02, -03, -08.
- R07 n/a No UI in this step. Binding of pages 26 / 27 compared with `previews/contact_25_28.jpg`; no contradiction seen at that resolution.
- R08 ✔ Reviewer run of `tools/secret_scan.py`: findings=0. No money, address or telephone property; receiver name optional and masked. No personal data seen in the diff. Four-eyes gap is in REV9-08.
- R09 ✔ Owner functions instead of direct writes to PHASE_02/07/08 tables (C9-5, C9-6, C9-8). Agreement of PHASE_07 / 08 is not evidenced; the report says it is pending.
- R10 n/a No integration code; Rahkaran is read only. Document identity: REV9-10.
- R11 n/a No operations change.
- R12 ✔ Reviewer re-run: `pytest` on the 2 new files 29 passed (7 + 22); `ruff check .` passed; `ruff format --check .` 496 files; `mypy` on the 4 files, no issues. Matches the logs. Full suite, database and UI not run, and declared as such.
- R13 ✔ Shared registers deliberately not edited; merge list in DISCOVERY §12.
- R14 n/a Left to the employer at Gate time.

ISSUES:
- REV9-01 [P1] backend/platform_core/dispatch/rules.py:147-170 — the serial status is checked against a deny-list, although the docstring says "Unknown states block (deny by default)". An unknown, empty or future hold status lets goods go. — repro: `dispatch_refusals` with otherwise good facts and `serial_status` = `""`, `"UNKNOWN"` or `"ON_HOLD"` returns `()`. — expected fix: allow-list of the statuses that may ship, as already done for the order; decide explicitly whether ALLOCATED is in it. — regression test required: unknown, empty and every `SerialStatus` value.
- REV9-02 [P1] docs/api/planned/phase-09.yaml:619 (`moveFgStock`), :2130 (`receiveReturn`); DISCOVERY §7.2 l.162 — returned goods can leave without re-inspection. A returned piece enters QUARANTINE with a mandatory `qc_release_id`; before re-inspection only the original release exists, and it is normally still ACTIVE. `moveFgStock` allows leaving QUARANTINE "only with an ACTIVE release", so it passes, and then INV-09-04 passes too. The operation is not blocked by N9-5. Also, the new release after re-inspection appears as receivable: `postFgReceipt` could receive the same pieces a second time, and no ledger kind re-keys stock from the old to the new release. — repro: dispatch, customer receipt, authorise and receive a return, `moveFgStock` QUARANTINE → STORAGE, pick, dispatch: no stated rule refuses. — expected fix: returned stock is not covered by the original release; only the closing of a re-inspected return takes it out of quarantine; define the re-keying posting and exclude such releases from `postFgReceipt`. — regression test required: both paths refused.
- REV9-03 [P1] docs/api/planned/phase-09.yaml:1266 (`cancelSalesDocument`), :1717 (`dispatchShipment`), :3711; rules.py:136-144; DISCOVERY INV-09-04 / -06 — nothing requires the dispatch document to be still valid when goods leave. Cancel is refused only "once anything was drawn", while INV-09-06 counts only dispatched quantity; so a document matched to a PICKED shipment can be cancelled, or go to CONFLICT, and dispatch re-checks only the quantity. This breaks "No dispatch without … ERP documentation" (PHASE_09.md). `DispatchFacts` has only the receipt-side document. — repro: match, pick, cancel the document, dispatch: no stated rule refuses. — expected fix: document MATCHED (not CANCELLED / CONFLICT), same customer and serial, is part of the locked check at pick and dispatch and an input of the rules; refuse cancelling a document used by a live shipment; state when a quantity is drawn. — regression test required: missing, cancelled and conflicting document.
- REV9-04 [P2] rules.py:173-184; DISCOVERY §5 l.104 — `quantity_refusals` judges one line alone, and one shipment may hold two lines of the same serial or document line. The need to aggregate is not stated in the function. — repro: two lines of 6, outstanding 10, document 10, drawn 0: both return `()`, 12 of 10. A negative `document_drawn` is accepted too. — expected fix: judge the shipment's sum per serial and per document line, or make them unique per shipment; validate all inputs. — regression test required.
- REV9-05 [P2] DISCOVERY §5 l.98, l.107; §6.2; §7.1 — quantity life cycle is incomplete or contradictory. (1) UNIQUE(shipment_line, pick) for DISPATCH blocks a second dispatch after DISPATCHED → PICKED reversal. (2) Whether reversed, refused, lost or returned pieces free the document's drawn quantity is not said; if they do not, owed goods need a new document, which nobody is asked. (3) Refused pieces have no way back into stock: `returned` means goods after acceptance, while §5 lets a return cover goods that merely "left"; `authorizeReturn` starts only from CUSTOMER_RECEIVED. If refused pieces are booked as `returned`, they are subtracted twice (ship 10, received 7, refused 3, returned 3 → outstanding 6 instead of 3) and excess may ship. (4) No bound on `ReturnReceiveRequest.counted_qty` against the authorised quantity. — expected fix: one table with the effect of each event on stock, drawn, delivered and outstanding; a separate path for refused goods. — regression test required: reverse then dispatch again; refused then re-shipped.
- REV9-06 [P2] PHASE_09_DECISION_INPUTS.md:6, :30-39 — "each recommended option only refuses more or records more" is false. N9-2 (a) lets goods leave without a matched Rahkaran receipt, which is looser than (b), than the page 26 flow (match before "dispatchable"), and possibly than the phase rule. DEC-068 could apply it after 2 hours on this wrong statement, and the Persian draft does not tell the employer that the page shows the stricter order. — expected fix: correct the sentence, mark N9-2 receipt side as not defaultable (or default to the strict option), and tell the employer about the difference.
- REV9-07 [P2] PHASE_09_DECISION_INPUTS.md:47-53 against phase-09.yaml:1600, :1717 and DECISION_LOG.md:201 — grade before DEC-019 is contradictory. N9-4 (a) lets an exact match pass until DEC-019 is approved; the contract blocks pick and dispatch until DEC-019 is approved; the recorded DEC-058 answer says the required grade is free text "with no comparison, until DEC-019". The Persian draft (item 5) does not mention exact match or offer options. — expected fix: no comparison and no dispatch before DEC-019 unless the employer changes it; align the three texts.
- REV9-08 [P2] phase-09.yaml:666, :945, :2452, :2661, :3104 — stock and deliveries that enter outside a receipt are under-controlled. INV-09-02 limits receipts only, so an OPENING plus a receipt on the same release, or a COUNT_IN, can exceed what QC released. `counted_by` is typed by the poster, so "poster is not the counter" can be bypassed. `recordEarlierDelivery` "needs a second person" but has one call, no record of who entered it and no approve operation; it can make a serial DELIVERED. — expected fix: one limit per release over all sources; draft and approve by two authenticated users. — regression test required.
- REV9-09 [P2] DISCOVERY §6.2 l.140, §7.3; DECISION_INPUTS DEC-020 — rules not put to the employer. Lost goods are "still owed" with a reference to N9-3 / N9-5, which do not ask about loss. DOMAIN says "complete serial only with **reconciled** delivered qty", but DELIVERED / CLOSED never require the shipments to be RECONCILED, and option (a) does not say so. DEC-020 (a) also needs "no open discrepancy", which is missing from INV-09-07 and has no refusal reason. — expected fix: ask about lost goods; add reconciliation to the close guard or record the conflict; align the guard and reasons.
- REV9-10 [P2] rules.py:187-191; test_phase09_rules_pure.py:124-126 — document identity is raw text. `0042`, Persian digits, a trailing space, or a wrong year are separate documents, each giving its own quantity, so the document limit can be bypassed by a typing difference (the order limit still holds). — expected fix: normalise digits and spaces, keep the raw text, and warn on near-duplicates (leading zeros, other year) with the same customer and serial. — regression test required.
- REV9-11 [P2] DISCOVERY §3 (C9-8), §7.3; DECISION_INPUTS N9-3 — missing conflict with PHASE_02 / 05 code. After the first partial delivery the order becomes PARTIAL_FULFILLED. In that state no change request is possible (`commercial/changes.py:246`, migration 0020 `ck_commercial_cr_order_state`), the order cannot be put ON_HOLD (`models.py:126`, 0020 `ck_commercial_order_transition`), and the remaining pieces leave firm demand (`planning_demand_v`, 0047:1108). So N9-3 (a) "Commercial lowers the order" does not work, and ORDER_ON_HOLD cannot stop the remaining 7 of 10. — expected fix: record the conflict and the needed PHASE_02 / 05 changes in §3 and §4.
- REV9-12 [P3] rules.py:44-58 — DISPATCHED → PICKED (N9-6) is marked only by a comment and runs, while the contract answers RULE_NOT_APPROVED; pick / dispatch have no DEC-019 gate in the machine either. — expected fix: gate them, or state that the caller must.
- REV9-13 [P3] small contradictions — INV-09-04 omits DELIVERED serials and orders not yet released, which rules.py refuses; DECISION_INPUTS "Blocks" lists omit `enterSalesDocument` (N9-2), `postFgReceipt` (N9-10) and `closeReturn` (N9-5), which the contract blocks; `postFgReceipt` does not say whether an ON_HOLD / WITHDRAWN release may be received; the eligibility and `dispatchable_qty` reads do not say what they show while the grade rule is undecided (should be not eligible).
- REV9-14 [P3] PHASE_09_DECISION_PACKET_DRAFT_FA.md (last paragraph) — small items are announced "with the same recommendation" without options; N9-6 is a stock correction right and should be asked. The draft also omits "nobody approves his own entry" and who reconciles.

No P0. Three P1 (REV9-01, -02, -03). Nothing is wired, so no stock is at risk today; they must be fixed before 09.2 / 09.3 build on these texts.

EMPLOYER ATTENTION:
- شروع رسمی فاز ۹ هنوز ثبت نشده است؛ این کار فقط آماده‌سازی است.
- تصمیم لازم: آیا کالا بدون تطبیق رسید محصول در راهکاران می‌تواند ارسال شود؟ طرح صفحهٔ ۲۶ تطبیق را قبل از «قابل ارسال» نشان می‌دهد.
- تصمیم لازم: کالایی که در راه گم می‌شود، هنوز به مشتری بدهکاریم؟
- تصمیم لازم: شرط بستن سریال (DEC-020)، و جدول گرید (DEC-019) که تا تأیید آن ارسال ممکن نیست.
