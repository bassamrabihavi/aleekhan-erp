# PHASE_09 / 09.1 — Decision inputs (DRAFT): DEC-020 and new proposals N9-1 … N9-12

Status: DRAFT. Nothing here decides anything. Recommendations are «فقط پیشنهاد». Final DEC ids are assigned when the
numbering is settled with the other phases. Register: `DECISION_REGISTER.csv` DEC-020 (P0, gate Phase-9, PROPOSED,
owner Commercial + FG warehouse); DEC-019 (P0, gate Phase-8) is asked by PHASE_08, not here.
Defaults (DEC-068): a recommended option may be applied after two hours only where this file does not say "not
defaultable". Where a recommendation is looser than another option, the stricter one is built until the employer
answers.

## DEC-020 (P0) — when is a serial closed, and what proves the customer received the goods?
**ANSWERED by the employer (card, 2026-12-22 17:33 UTC): option (b), not the recommended (a): the serial closes by itself
when the full quantity has left the factory; a later return re-opens it.** In the decision log as APPROVED (b07e5bb).
My reading, not said by the employer: closing does not wait for store discrepancies; goods reported refused or lost
re-open the serial like a return; the customer's receipt can still be recorded but is optional; a return that is still open keeps the serial open even when
the full quantity has left again.
Facts: STATE_EVENT has CUSTOMER_RECEIVED before RECONCILED; DOMAIN "complete serial only with reconciled delivered
qty"; page 27 separates closing production from closing the delivery commitment; Gate: open until fully delivered.
- (a) **Delivered = the customer's receipt is recorded for the full quantity (date and quantity; a signed paper or photo
  attached when there is one). The system then marks the serial DELIVERED by itself. Commercial closes it with one
  click when every shipment of it is reconciled and there is no open return or discrepancy (C9-15).** Recommended.
- (b) The serial closes by itself when the full quantity has left the factory; no customer confirmation. Fast, but a
  shortage or refusal found later re-opens closed work.
- (c) As (a), but a signed paper is compulsory for each delivery. Strongest proof; serials stay open when paper is late.
Not defaultable: a time after which a delivery without an answer counts as received (needs the employer's number; until
then no such rule exists).
Blocks nothing any more. `closeSerial` and `reopenSerial` are dropped.

## N9-1 = DEC-108 (P0) — who does what
**ANSWERED by the employer (card, 2026-12-22 17:31 UTC): option (b), not the recommended (a). No new roles: the material
warehouse roles of DEC-094 also run finished goods and dispatch.** Mapping: `warehouse_officer` does what (a) gives
`fg_officer`; `warehouse_manager` does what (a) gives `fg_manager`. Unchanged, because it does not come from this
question: Commercial issues the sales document (21_28 QA 27), QC alone grades and holds, nobody approves his own entry
(DEC-032). In the decision log as DEC-108 (b07e5bb).
Effect to watch: one person can now receive material and ship product. What still separates duties is the second person
at the sales document, counts, discrepancies and wrong receipts.
- (a) **New roles `fg_officer` (receive, count, move, pick, dispatch) and `fg_manager` (resolve discrepancies, approve
  counts and opening stock, reverse a dispatch or receipt, reconcile). `fg_officer` also hands goods blocked by QC to rework or scrap, only on QC's
  disposition. Commercial enters the sales document, authorises returns and
  closes serials. QC alone decides grade and hold. Nobody approves his own entry.** Recommended.
- (b) The material warehouse roles of DEC-094 also run finished goods. Fewer people, but one person then holds both
  ends of the factory's stock.
Blocks every PHASE_09 operation (deny by default).

## N9-2 = DEC-107 (P0) — which Rahkaran documents are needed, and how they are checked
**ANSWERED by the employer (card, 2026-12-22 17:30 UTC): receipt side (a), only the sales issue is required before
dispatch; a missing Rahkaran receipt is listed as a warning. This also covers re-inspected returns.
Commercial enters the sales issue, the warehouse checks it (N9-1). In the
decision log as DEC-107.**
Facts: no dispatch without ERP documentation (PHASE_09); Rahkaran is read only; no sales export profile exists yet.
- (a) **Dispatch: a sales issue (حواله) number and quantity per serial is required; Commercial types it, the warehouse
  compares it with the goods and confirms. One document may cover several partial shipments, never more than its
  quantity. Receipt: the Rahkaran receipt number may be added later; goods without it can still be shipped but are
  listed as "document missing".** Recommended.
- (b) As (a), but goods without a matched Rahkaran receipt cannot be shipped either (as the page 26 picture suggests).
Difference to know: (a) is looser than (b), and page 26 shows the Rahkaran match before «قابل ارسال».
- (c) Wait for an import of sales documents from Rahkaran. No typing, but dispatch stops until PHASE_12.
Not asked, because the rules work in every case: a document may cover one truck or a whole order (it is drawn per line by
as many shipments as needed), and its key is year + number, so numbers may restart each year or not.
Blocks nothing any more.

## N9-3 = DEC-128 (P1) — more or fewer pieces than ordered
**ANSWERED by the employer (card, 2026-12-23 04:31 UTC): option (a).** It confirms the default applied at 00:32 UTC and is the
rule already built.
- (a) **Never more than ordered. Fewer: the serial stays open until the rest is sent or Commercial lowers the order with
  an approved change request.** Recommended. Lowering a released order is not possible today (C9-14) and needs a
  DEC-059 extension; until then the serial simply stays open.
- (b) A percentage tolerance per customer (needs the employer's numbers).
Blocks nothing (the strict rule is INV-09-05).

## N9-4 (P0, depends on DEC-019) — grade at dispatch
- (a) **Dispatch asks PHASE_08 one question: may this release go to this serial? Until DEC-019 is approved nothing is
  picked or dispatched: the DEC-058 answer says the required grade is free text without comparison until then.**
  Recommended.
- (b) The warehouse decides case by case. Contradicts "QC grade cannot be overridden".
Question: many orders have the required quality as free text (DEC-058). What applies when it is empty? Not asked here:
PHASE_08 built the same refusal and asks where the required grade is set (DEC-019 Q4).
Until answered: an order without a required grade is refused for dispatch — not defaultable to "anything goes".
**State 2026-12-24.** The employer answered Q1 (same or higher grade ships), Q2 for products (A+ > A > B > C), Q3 (criteria
per customer) and Q6 (permit for a lower grade). The engine asks exactly these. Q5 and Q7 are open and closed by refusal.
**Q4 (where the required grade is set) is open too, but it is not closed by refusal alone:** the required grade is the free
text of the order (`required_quality_requirement`). When the text is exactly the code of an approved product grade, it is
compared and the goods may leave; this is the default of PHASE_08 ("exact match only"), not an answer of the employer.
An empty text or any other text is refused (GRADE_NOT_ELIGIBLE). DEC-019 itself is still OPEN in the log, so
**`dispatch.shipment.pick` and `dispatch.shipment.dispatch` are given to nobody before it is APPROVED**; the product answers
403 until then. The contract marks both operations `x-aleekhan-blocked-by: DEC-019`, and a test fails when one of the two
permissions is seeded while DEC-019 is not APPROVED (REV-1901).

## N9-5 = DEC-125 (P1) — goods that come back
**ANSWERED by the employer (card, 2026-12-22 19:58 UTC): option (a): quarantine, then QC again.** In the decision log; the contract gate is lifted.
- (a) **Commercial authorises; the warehouse receives them into quarantine; QC inspects again; only then can they be
  shipped. The quantity counts as not delivered again, so the serial re-opens.** Recommended.
- (b) Returned goods go straight back into stock. Faster, bypasses QC.
A serial re-opens by itself when a return is authorised (DEC-020); authorising it is Commercial's act, with a reason.
Second question, ANSWERED by the employer (card, 2026-12-23 04:45 UTC): sending returned or lost goods again needs a new
sales document; a departure recorded by mistake keeps its own.
Blocks nothing any more.

## N9-6 = DEC-129 (P1) — correcting a dispatch or a receipt entered by mistake
**ANSWERED by the employer (card, 2026-12-23 04:33 UTC): option (b), not the recommended (a). It replaces the provisional
(a).** `reverseDispatch` and `reverseFgReceipt` are dropped; a wrong entry goes through a return, quarantine, a new count and QC.
My reading: Commercial authorises it for a departure (as for every return), the warehouse manager for a receipt, because no
customer is involved.
- (a) **Before the customer's receipt, the warehouse manager reverses it with a reason; both entries stay visible.
  After it, only a return.** Recommended.
- (b) No reversal, always a return.
The same rule for a wrong receipt count: the manager reverses it while the goods are still in the store.
Blocks nothing any more.

## N9-7 = DEC-109 (P0) — stock and deliveries from before the system
**ANSWERED by the employer (card, 2026-12-22 19:54 UTC): option (b), not the recommended (a). It replaces the provisional
(a) of 19:36 UTC. The system starts with new production only; older goods are shipped outside it.**
Removed for it: opening counts, earlier deliveries (4 operations), the request for a QC release without a batch (C9-16).
Follow-up R9-3 **ANSWERED by the employer (card, 2026-12-23 06:06 UTC): option (a), as recommended.** Orders already half
delivered are entered with the remaining quantity only; the delivered part stays outside the system.
- (a) **A counted opening list: finished goods per serial, approved by the manager, shippable only after QC has recorded
  a release; and for open serials the quantity already delivered, entered by Commercial and approved by a second
  person.** Recommended.
- (b) Start with new production only; older goods are shipped outside the system.
Blocks nothing any more.

## N9-8 = DEC-130 (P1) — what may travel together, and swapping between orders
**ANSWERED by the employer (card, 2026-12-23 04:33 UTC): option (a).** It is the rule already built.
- (a) **One shipment = one customer, several serials and orders allowed. Goods made for one serial are not given to
  another.** Recommended.
- (b) As (a), and Commercial may move equal goods between two serials of the same customer.
Blocks nothing (strict rule built).

## N9-9 = DEC-132 (P1) — content of the delivery proof
**ANSWERED by the employer (card, 2026-12-23 04:56 UTC): option (a).** It is what the contract already has.
- (a) **Date, quantity per line, optional file; the receiver's name is optional and visible only to Commercial and the
  warehouse. No telephone number or address.** Recommended.
- (b) Date and quantity only.
Blocks nothing beyond DEC-020.

## N9-10 = DEC-126 (P1) — warehouse count differs from QC
**ANSWERED by the employer (card, 2026-12-22 19:59 UTC): option (a).** In the decision log; the contract gate is lifted.
- (a) **Fewer: the counted number is received and a discrepancy is opened for the rest, resolved by the manager. More:
  refused, back to QC.** Recommended.
- (b) Nothing is received until both agree.
Blocks nothing any more.

## N9-11 = DEC-131 (P2) — periodic count of finished goods
**ANSWERED by the employer (card, 2026-12-23 04:49 UTC): option (a).**
- (a) **Same as the material count: blind, approved by another person, difference posted with a reason.** Recommended.
Blocks nothing any more.
**Follow-up (F-2), PROVISIONAL (DEC-068 default) from 2027-01-02, 12:10 UTC, recorded 12:39 UTC:** card of 10:10 UTC, no answer after two
hours; recommended option (a). While a count is open, the book quantity of its place is hidden from whoever started it or
counts in it, in every answer, until the submit. Other option: (b) only the count dialog shows no number (as before). Reversible
with `FG_COUNT_HIDES_STOCK = False`. The card stays open and a later answer wins. Logged as DEC-188 PROVISIONAL (PHASE_06 branch, 5fa42c9d).
**Follow-up (cancel), card of 2027-01-02, 14:15 UTC, open:** (a) who started a count cancels it while it has no line, with a
reason; recommended and built in 09.7d, reversible (migration 0911). (b) No cancel: enter a line, submit, and the manager
rejects. No answer after two hours: (a) is PROVISIONAL (DEC-068 default) from 2027-01-02, 16:15 UTC, recorded 16:52 UTC. The
card stays open and a later answer wins. Logged as DEC-190.

## N9-12 = DEC-127 (P1) — goods lost on the way
**ANSWERED by the employer (card, 2026-12-22 20:01 UTC): option (a), still owed.** In the decision log; the contract gate is lifted. The rules already count it this way (`LineFlow.lost`).
- (a) **Still owed to the customer: the serial stays open and the pieces are produced or sent again, unless the order is
  lowered.** Recommended.
- (b) Settled with the customer outside the system; the serial counts as complete with a recorded loss.
Blocks nothing any more.

## N9-13 = DEC-148 (P1) — a sales document number is entered again with other content
**APPROVED: option (a)** (employer, card 2026-12-24 04:38 UTC; applied by default since 2026-12-23 21:00 UTC).
- (a) **The second entry is refused and the first document is stopped until the difference is resolved.** Recommended.
- (b) Only the second entry is refused; the first document stays usable.
Blocks nothing: (a) is built.

## N9-14 = DEC-155 (P2) — who corrects a wrongly recorded delivered quantity
**ANSWERED 2026-12-30 13:16 UTC (card): (a), the warehouse manager, with a reason. APPROVED, replaces the provisional default.** The card did not ask whether he may correct his own entry (REV-1904) nor about a correction after RECONCILED; both stay as built and open.
**PROVISIONAL: option (a)** (DEC-068 default; card asked 2026-12-24 13:57 UTC; still open, a later answer wins).
- (a) **The warehouse manager, with a reason; the old numbers stay in the history.** Recommended.
- (b) Nobody: the recorded number never goes down, and a mistake is settled only the way of a return.
**To ask with this card (REV-1904): may the manager correct a delivery result that he recorded himself?** DEC-032 says that
nobody approves his own entry; the card does not say whether a correction counts as an approval. Today a person who holds
both roles (`warehouse_officer`, `warehouse_manager`) can record 4 and then correct it to 3, with a reason; both numbers and
his name stay in the history. If the answer is no, a second person must make the correction, and with only one person on duty
the wrong number waits. Recommended: no, another manager corrects it; the rule is then one check. Not built, and not applied
by default: it waits for the answer.
Blocks nothing: (a) is built.

## N9-15 = DEC-157 (P2) — a departure that is recorded late
**ANSWERED 2026-12-30 16:14 UTC (card): (a), recorded with its real time and a reason. APPROVED, replaces the provisional default.** How many days late an entry may be was not asked.
**PROVISIONAL: option (a)** (DEC-068 default; card asked 2026-12-24 16:57 UTC, unanswered at 18:57 UTC; still open, a later
answer wins).
- (a) **Recorded with its real time and a reason; the person who recorded it stays visible.** Recommended.
- (b) Only on the same day; after midnight it is refused.
**Limit of (a), to say with the card (REV-1903):** the time may not lie before the moment the sales document was matched in
the system. Goods that left earlier (system down, work on paper) cannot be entered with their true hour: the system refuses
it, also with a reason, and the person has to enter a later time. The reason is the only place for the true hour. The limit
proves that no goods left without a matched document (DEC-107). Question: is it accepted? If not, an exception for an outage
needs its own rule (who, with what proof). No rule was changed.
Blocks nothing: (a) is built.

## N9-16 (P1) — lost pieces that are found later
**NOT ASKED YET** (REV-1902). The DEC number is given when the card is sent. Nothing is built.
Facts: N9-12 = DEC-127 says that lost pieces are still owed to the customer. The system then lets a replacement be planned.
Today a lost piece that turns up has a way back only while nothing else has happened: the manager corrects the delivery
result (N9-14) and the piece counts as delivered or as on the way again. This way is closed when the shipment is RECONCILED or
a replacement for it was planned or sent. A return cannot be opened either, because goods come back only from accepted pieces
or pieces on the way. **The piece then lies in the factory or at the carrier and in no book.** Example: 8 sent, 6 received,
2 lost, settled; one week later the carrier brings the 2 back.
- (a) **A return of its own kind "found": Commercial authorises it, with a reason and at most as many pieces as were recorded
  lost and not found yet; the warehouse counts them into quarantine; QC inspects; good pieces go into stock of the same
  serial.** The same way as every other return (DEC-125). The loss stays in the history. The found pieces cover the
  replacement that is still owed; when a replacement has left already, the serial has pieces too many, which stay in stock
  (N9-8: goods of one serial are not given to another). Recommended.
- (b) Found pieces stay outside the system: a note on the shipment, and the goods are scrapped or sold outside it. Nothing to
  build, but real goods without a book, and they can be shipped without QC.
- (c) A shipment is settled only when no loss is open. Then a correction stays possible longer, but one lost parcel keeps the
  shipment open for ever, and after a replacement the gap is still there.
Consequence of waiting: such pieces are kept apart by hand and are in no stock list. No goods leave wrongly.
Blocks nothing in the build. Needed before the pilot. Not defaultable by us: until the employer has seen the card, no rule exists.

## Order of asking
Open: the cards of N9-14 (with the question about one's own entry) and N9-15 (with its limit); then N9-16. N9-4 waits for
DEC-019 (PHASE_08).
