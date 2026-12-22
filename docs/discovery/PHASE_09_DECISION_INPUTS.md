# PHASE_09 / 09.1 — Decision inputs (DRAFT): DEC-020 and new proposals N9-1 … N9-11

Status: DRAFT. Nothing here decides anything. Recommendations are «فقط پیشنهاد». Final DEC ids are assigned when the
numbering is settled with the other phases. Register: `DECISION_REGISTER.csv` DEC-020 (P0, gate Phase-9, PROPOSED,
owner Commercial + FG warehouse); DEC-019 (P0, gate Phase-8) is asked by PHASE_08, not here.
Defaults: each recommended option only refuses more or records more, and can be changed later without data loss, except
where marked "not defaultable".

## DEC-020 (P0) — when is a serial closed, and what proves the customer received the goods?
Facts: STATE_EVENT has CUSTOMER_RECEIVED before RECONCILED; DOMAIN "complete serial only with reconciled delivered
qty"; page 27 separates closing production from closing the delivery commitment; Gate: open until fully delivered.
- (a) **Delivered = the customer's receipt is recorded for the full quantity (date and quantity; a signed paper or photo
  attached when there is one). The system then marks the serial DELIVERED by itself. Commercial closes it with one
  click when there is no open return or discrepancy.** Recommended.
- (b) The serial closes by itself when the full quantity has left the factory; no customer confirmation. Fast, but a
  shortage or refusal found later re-opens closed work.
- (c) As (a), but a signed paper is compulsory for each delivery. Strongest proof; serials stay open when paper is late.
Not defaultable: a time after which a delivery without an answer counts as received (needs the employer's number; until
then no such rule exists).
Blocks: `confirmCustomerReceipt`, `closeSerial`, `reopenSerial`.

## N9-1 (P0) — who does what
- (a) **New roles `fg_officer` (receive, count, move, pick, dispatch) and `fg_manager` (resolve discrepancies, approve
  counts and opening stock, reverse a dispatch, reconcile). Commercial enters the sales document, authorises returns and
  closes serials. QC alone decides grade and hold. Nobody approves his own entry.** Recommended.
- (b) The material warehouse roles of DEC-094 also run finished goods. Fewer people, but one person then holds both
  ends of the factory's stock.
Blocks every PHASE_09 operation (deny by default).

## N9-2 (P0) — which Rahkaran documents are needed, and how they are checked
Facts: no dispatch without ERP documentation (PHASE_09); Rahkaran is read only; no sales export profile exists yet.
- (a) **Dispatch: a sales issue (حواله) number and quantity per serial is required; Commercial types it, the warehouse
  compares it with the goods and confirms. One document may cover several partial shipments, never more than its
  quantity. Receipt: the Rahkaran receipt number may be added later; goods without it can still be shipped but are
  listed as "document missing".** Recommended.
- (b) As (a), but goods without a matched Rahkaran receipt cannot be shipped either (as the page 26 picture suggests).
- (c) Wait for an import of sales documents from Rahkaran. No typing, but dispatch stops until PHASE_12.
Questions: is one document issued per truck or per order? Do numbers restart each year?
Blocks: `matchShipmentDocument`, `matchReceiptDocument`, `dispatchShipment`.

## N9-3 (P1) — more or fewer pieces than ordered
- (a) **Never more than ordered. Fewer: the serial stays open until the rest is sent or Commercial lowers the order with
  an approved change request.** Recommended.
- (b) A percentage tolerance per customer (needs the employer's numbers).
Blocks nothing (the strict rule is INV-09-05).

## N9-4 (P0, depends on DEC-019) — grade at dispatch
- (a) **Dispatch asks PHASE_08 one question: may this release go to this serial? Until DEC-019 is approved only an exact
  match of actual and required grade passes; anything else needs a QC deviation permit.** Recommended.
- (b) The warehouse decides case by case. Contradicts "QC grade cannot be overridden".
Question: many orders have the required quality as free text (DEC-058). What applies when it is empty?
Until answered: an order without a required grade is refused for dispatch — not defaultable to "anything goes".
Blocks: `pickShipment`, `dispatchShipment`.

## N9-5 (P1) — goods that come back
- (a) **Commercial authorises; the warehouse receives them into quarantine; QC inspects again; only then can they be
  shipped. The quantity counts as not delivered again, so the serial leaves DELIVERED.** Recommended.
- (b) Returned goods go straight back into stock. Faster, bypasses QC.
A closed serial is re-opened only by Commercial's manager with a reason.
Blocks: `authorizeReturn`, `receiveReturn`.

## N9-6 (P1) — correcting a dispatch entered by mistake
- (a) **Before the customer's receipt, the warehouse manager reverses it with a reason; both entries stay visible.
  After it, only a return.** Recommended.
- (b) No reversal, always a return.
Blocks: `reverseDispatch`.

## N9-7 (P0) — stock and deliveries from before the system
- (a) **A counted opening list: finished goods per serial, approved by the manager, shippable only after QC has recorded
  a release; and for open serials the quantity already delivered, entered by Commercial and approved by a second
  person.** Recommended.
- (b) Start with new production only; older goods are shipped outside the system.
Not defaultable: the real quantities.
Blocks: `postFgOpening`, `recordEarlierDelivery`.

## N9-8 (P1) — what may travel together, and swapping between orders
- (a) **One shipment = one customer, several serials and orders allowed. Goods made for one serial are not given to
  another.** Recommended.
- (b) As (a), and Commercial may move equal goods between two serials of the same customer.
Blocks nothing (strict rule built).

## N9-9 (P1) — content of the delivery proof
- (a) **Date, quantity per line, optional file; the receiver's name is optional and visible only to Commercial and the
  warehouse. No telephone number or address.** Recommended.
- (b) Date and quantity only.
Blocks nothing beyond DEC-020.

## N9-10 (P1) — warehouse count differs from QC
- (a) **Fewer: the counted number is received and a discrepancy is opened for the rest, resolved by the manager. More:
  refused, back to QC.** Recommended.
- (b) Nothing is received until both agree.
Blocks: `resolveFgDiscrepancy`.

## N9-11 (P2) — periodic count of finished goods
- (a) **Same as the material count: blind, approved by another person, difference posted with a reason.** Recommended.
Blocks: `approveFgCount`.

## Order of asking
N9-1, N9-2, DEC-020, N9-7, N9-4 (after DEC-019), then N9-10, N9-5, N9-3, N9-6, N9-8, N9-9, N9-11.
