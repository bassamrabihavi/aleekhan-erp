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
Blocks: `pickShipment`, `dispatchShipment`.

## N9-5 = DEC-125 (P1) — goods that come back
**ANSWERED by the employer (card, 2026-12-22 19:58 UTC): option (a): quarantine, then QC again.** In the decision log; the contract gate is lifted.
- (a) **Commercial authorises; the warehouse receives them into quarantine; QC inspects again; only then can they be
  shipped. The quantity counts as not delivered again, so the serial re-opens.** Recommended.
- (b) Returned goods go straight back into stock. Faster, bypasses QC.
A serial re-opens by itself when a return is authorised (DEC-020); authorising it is Commercial's act, with a reason.
Second question, ANSWERED by the employer (card, 2026-12-23 04:45 UTC): sending returned or lost goods again needs a new
sales document; a departure recorded by mistake keeps its own.
Blocks: `authorizeReturn`, `receiveReturn`, `closeReturn`.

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
Consequence to manage before the pilot: R9-3 (orders already half delivered).
- (a) **A counted opening list: finished goods per serial, approved by the manager, shippable only after QC has recorded
  a release; and for open serials the quantity already delivered, entered by Commercial and approved by a second
  person.** Recommended.
- (b) Start with new production only; older goods are shipped outside the system.
Blocks nothing any more.

## N9-8 (P1) — what may travel together, and swapping between orders
**ANSWERED by the employer (card, 2026-12-23 04:33 UTC): option (a).** It is the rule already built.
- (a) **One shipment = one customer, several serials and orders allowed. Goods made for one serial are not given to
  another.** Recommended.
- (b) As (a), and Commercial may move equal goods between two serials of the same customer.
Blocks nothing (strict rule built).

## N9-9 (P1) — content of the delivery proof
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
Blocks: `postFgReceipt`, `resolveFgDiscrepancy`.

## N9-11 (P2) — periodic count of finished goods
**ANSWERED by the employer (card, 2026-12-23 04:49 UTC): option (a).** The contract keeps its N9-11 gate until it has a DEC id.
- (a) **Same as the material count: blind, approved by another person, difference posted with a reason.** Recommended.
Blocks: `approveFgCount`.

## N9-12 = DEC-127 (P1) — goods lost on the way
**ANSWERED by the employer (card, 2026-12-22 20:01 UTC): option (a), still owed.** In the decision log; the contract gate is lifted. The rules already count it this way (`LineFlow.lost`).
- (a) **Still owed to the customer: the serial stays open and the pieces are produced or sent again, unless the order is
  lowered.** Recommended.
- (b) Settled with the customer outside the system; the serial counts as complete with a recorded loss.
Not defaultable, because it is an agreement with the customer. Until answered a lost quantity cannot be recorded; the
pieces stay "in transit".
Blocks: `confirmCustomerReceipt` with a lost quantity.

## Order of asking
N9-1, N9-2, DEC-020, N9-7, N9-4 (after DEC-019), then N9-10, N9-5, N9-12, N9-3, N9-6, N9-8, N9-9, N9-11.
