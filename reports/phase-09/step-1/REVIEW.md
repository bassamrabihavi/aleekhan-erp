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
