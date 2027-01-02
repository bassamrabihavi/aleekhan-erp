# PHASE_09 / 09.1 — Discovery & Contract (Finished Goods & Dispatch)

Status: DRAFT for review (2026-12-22). No migration, no wired code, no approved business rule; no data is read or
changed by this step.
Phase file: `handoff/03_PHASE_PLAN/PHASE_09.md` («انبار محصول، ارسال جزئی و بستن سریال»). Pages: 26 (انبار محصول),
27 (ارسال). Neither mockup is signed off.

**Work-ahead status.** PHASE_09 depends on PHASE_02 (ACCEPTED), PHASE_07 and PHASE_08 (not started). The phase is NOT
formally started: the employer asked on 2026-12-22 for several phases to be worked on in parallel (project chat 16:31
and 16:33 UTC). This branch therefore prepares only what does not need the results of PHASE_07 / 08. Formal start, step
states, the work lock, `control/PROJECT_STATUS.json` and the Gate keep their order and are not touched here.

**Temporary ids.** DEC, conflict, risk and migration numbers are shared with PHASE_06/07/08/10/11, which run at the same
time. This document uses `N9-x` (proposals), `C9-x` (conflicts), `R9-x` (risks), `INV-09-xx` (invariants) and `M9-x`
(migrations). They get final numbers when the phase starts. For the same reason the planned API lives in its own
fragment, `docs/api/planned/phase-09.yaml`, and the shared registers (`openapi-draft.yaml`, `CONFLICTS.md`,
`DATA_TABLE.md`, `STATE_TRANSITIONS.md`, `MOCK_UI_BINDING.md`, `RISKS.md`, `PERMISSION_MATRIX_DRAFT.md`, `CHANGELOG.md`)
are not edited. Merging them is the first task after the formal start (§12).

**Sources.** Base: branch `claude/project-thread-gezt1z` at `0277598` (PHASE_06 / 06.4). Written on a cloud machine
without `ALEEKHAN_PRIVATE_DIR`: no private factory file was opened. No quantity, grade, tolerance, deadline, customer
or document number is invented. Page texts of 26 / 27 were read from `previews/contact_25_28.jpg` (the prototype's
`assets/` are not in the repository), so small print was read from a low-resolution picture.

Abbreviations: `21_28` = `handoff/08_UI_AND_UX/DESIGN_CATALOG_52/21_28_production_quality/`; `DOMAIN`, `STATE_EVENT`,
`ROLES`, `ARCH` as in PHASE_06_DISCOVERY.

Companions: `PHASE_09_DECISION_INPUTS.md`, `PHASE_09_DECISION_PACKET_DRAFT_FA.md`, `docs/api/planned/phase-09.yaml`,
test `backend/platform_core/tests/test_api_contract_planned_phase09.py`.

## 1. Acceptance cases
| ID | Scenario → expected | Level | Where it lands |
|---|---|---|---|
| FG-01 | partial 3 of 10, then 7 of 10 → serial closed only after full delivery | P0 | INV-09-05, -07; after 3 have left: PARTIALLY_DELIVERED and 7 outstanding; after the other 7 have left: DELIVERED and CLOSED at once. "Fully delivered" means "has left the factory" here (DEC-020, C9-15) |
| FG-02 | repeated ERP dispatch message → no duplicate stock reduction | P0 | INV-09-06: stock leaves only through the `dispatchShipment` command; an ERP document is evidence and never posts stock; the same document twice is one record |
| QC-02 | product on QC hold → shipping blocked | P0 | INV-09-04, checked under lock at pick **and** at dispatch |
| QC-01 | required against actual grade → customer rule enforced | P0 | rule owned by PHASE_08 (DEC-019); PHASE_09 only asks it (N9-4) |
| ID-02 / ID-03 | one serial per order line | P0 | PHASE_02; a shipment may hold several serials (N9-8) |
| 21_28 QA 26 | QC release and physical count stay independent; every receipt enters the ledger before dispatch; double receipt refused by idempotency and external document key | DRAFT | INV-09-01, -02, -03 |
| 21_28 QA 27 | sales document (Commercial) and sales delivery (Warehouse) separated; held stock not in a firm plan; partial shipment keeps outstanding and total exact | DRAFT | N9-1, INV-09-04, -05 |

Gate (`PHASE_09.md`): 3/10 then 7/10 correct; repeated document does not reduce twice; serial open until fully
delivered; QA hold not shippable. Trace in §11.

## 2. Scope per entity
| Entity → proposed table | Owner | Content | Decided by contract | Open |
|---|---|---|---|---|
| FGReceipt → `fg_receipt` | FG warehouse | physical count of goods released by QC, put into a location | count independent of QC (21_28 rule); FG owns the count, QC owns the grade | N9-1, N9-10 |
| FGStockLedger → `fg_stock_ledger`, `fg_stock_balance` | FG warehouse | append-only postings; balance per serial × (QC release or open return) × location | no negative, no double count (hard guardrail) | N9-11 |
| Location → `fg_location` | FG warehouse | code, name, STORAGE or QUARANTINE | — | none |
| Discrepancy → `fg_receipt_discrepancy` | FG warehouse | QC released quantity against counted quantity | «عدم تطبیق سند و شمارش … مانع بستن» (page 26) | N9-10 |
| SalesDocument → `dispatch_sales_document`, `…_line` | Commercial | Rahkaran sales issue (حواله) as typed or imported evidence with a quantity per serial | issue by Commercial, delivery by Warehouse (21_28 QA 27) | N9-2 |
| DispatchOrder / ShipmentLine → `dispatch_shipment`, `…_line`, `dispatch_pick` | FG warehouse | shipment of one customer, lines per serial × QC release | states of STATE_EVENT `Shipment` | N9-8 |
| DeliveryProof → `dispatch_delivery_proof` | FG warehouse / Commercial | customer's receipt: date, quantity per line, file; optional, nothing waits for it (DEC-020) | file optional in 21_28 data model | N9-9 |
| Return → `dispatch_return`, `…_line` | Commercial authorises, FG receives, QC decides | goods coming back | states RETURN_PENDING → RECONCILED | N9-5 |
| SerialCloseout → `dispatch_serial_closeout` | the system | history of closing and re-opening of the delivery commitment, both automatic | «بستن Serial تولید با بستن تعهد تحویل متفاوت است» (page 27) | DEC-020 |

Not in PHASE_09: grading, holds, deviation permits (PHASE_08); production batches (PHASE_07); invoice, price, freight
cost, customer credit (PHASE_10); full reconciliation with Rahkaran sales exports and legacy history (PHASE_12).

## 3. Conflicts
| ID | Conflict | Sources | Resolution |
|---|---|---|---|
| C9-1 | Paths `/fg/receipts`, `/dispatch/shipments` against `/finished-goods/receipts/commands/…` | STATE_EVENT; 21_28 API | PROPOSED: `/fg/…` and `/dispatch/…`, as already bound in MOCK_UI_BINDING l.44; action style of the repository, no `/commands/` |
| C9-2 | The Rahkaran receipt reference is optional in the page 26 data model, but the page flow puts «تطبیق راهکاران» before «موجودی قابل ارسال», and PHASE_09 says no dispatch without ERP documentation | 21_28 DATA_MODEL 26; preview 26; PHASE_09 engine line | DECIDED by the employer (card, 2026-12-22 17:30 UTC, N9-2): the sales issue is required, the Rahkaran receipt is not; a missing receipt is only listed as a warning |
| C9-3 | A sales document could be limited to one shipment (unique document key) — but the Gate case itself may use one document of 10 for shipments of 3 and 7 | FG-01, FG-02; 21_28 QA 26 | PROPOSED: the document **line** is unique, shipments draw from it, Σ drawn ≤ document quantity (INV-09-06). A repeated message finds the existing record |
| C9-4 | STATE_EVENT `Shipment` has no cancel, no reversal and no "left without problem" state between DISPATCHED and RECONCILED | STATE_EVENT l.10 | PROPOSED: add CANCELLED (before departure) only. No reversal: the employer decided that a wrong entry goes the way of a return (N9-6 b, DEC-129) |
| C9-5 | `ProductionBatch … → FG_RECEIVED` is a PHASE_07 state caused by a PHASE_09 fact | STATE_EVENT l.8; R09 module ownership | PROPOSED: the receipt transaction calls PHASE_07's service, which moves its own batch (INV-09-13); `fg.receipt.confirmed` is for other readers. Agreed with PHASE_07 on 2026-12-22 |
| C9-6 | `Serial` row belongs to Identity, but PARTIALLY_DELIVERED / DELIVERED / CLOSED come from dispatch; also the order states PARTIAL_FULFILLED / FULFILLED / CLOSED | STATE_TRANSITIONS §5.4; `commercial/models.py` OrderStatus | PROPOSED: narrow functions in the owning modules (as `cancel_serial` today), called inside the dispatch transaction; no direct table write |
| C9-7 | A serial can be partly delivered while the rest is still in production; the machine shows one line of states | STATE_TRANSITIONS §5.4 | PROPOSED: PARTIALLY_DELIVERED does not stop production postings; "production finished" is PHASE_07's own fact |
| C9-8 | An approved `QTY_CHANGE` or `CANCEL_LINE` could lower the order below what has already left | DEC-059; `commercial/changes.py` | PROPOSED: Commercial's apply step asks PHASE_09 for the net shipped quantity under the order lock and refuses below it (`QTY_BELOW_SHIPPED`). Change in PHASE_02 code, made in 09.6 |
| C9-9 | Quality hold may be set while the goods are being picked | QC-02 | PROPOSED: pick and dispatch lock the QC release row; an event alone is not enough. Asked of PHASE_08 |
| C9-10 | `Product grade by QC; cannot be overridden` against a dispatch clerk choosing a grade on the shipment line (21_28 field `grade_id` required) | STATE_EVENT; 21_28 DATA_MODEL 27 | RESOLVED (STATE_EVENT): the grade is read from the QC release, never entered |
| C9-11 | Proof of delivery holds a receiver's name or signature = personal data, while events may not carry it | STATE_EVENT events rule | PROPOSED: only in the document store (sensitivity S2) and one masked field; never in events, logs or exports (N9-9) |
| C9-12 | Orders already partly delivered before the system starts would never reach "fully delivered" | FG-01 | DECIDED by the employer (card, 2026-12-22 19:54 UTC, N9-7 b): the system starts with new production only; older goods are shipped outside it, and half-delivered orders do not close in it. See R9-3 |
| C9-14 | After the first partial departure the order would become PARTIAL_FULFILLED. In that state today's code allows no change request (`commercial/changes.py` `check_kind_allowed`), no ON_HOLD (`HOLDABLE`, migration 0020), and the remaining pieces leave firm demand (`planning_demand_v`, migration 0047) | code of PHASE_02 / 05 | PROPOSED: PHASE_09 does not write any order status until PHASE_02 / 05 accept PARTIAL_FULFILLED for hold, quantity change and demand of the **outstanding** quantity. These changes ship together in 09.6. Until then the order stays RELEASED_TO_PLAN, which can still be held. Lowering a released order also needs a DEC-059 extension: `QTY_CHANGE` is not in `AFTER_RELEASE_KINDS`, so N9-3 (a) and N9-12 depend on it |
| C9-15 | DOMAIN "complete serial only with **reconciled** delivered qty" against STATE_TRANSITIONS, where DELIVERED is only a quantity fact | DOMAIN FG row; STATE_TRANSITIONS §5.4 | DECIDED by the employer (DEC-020, 2026-12-22): a serial closes when its full quantity has left the factory, without waiting for the customer or for reconciliation. This is looser than the DOMAIN text and than the plain wording of FG-01 and the Gate ("after full delivery"); the Gate packet has to say so. A later return, refusal or loss re-opens it |
| C9-16 | Opening stock would need a QC release without a work batch | PHASE_08_DISCOVERY §4.4 | CLOSED by N9-7 (b): there is no opening stock of finished goods |
| C9-13 | Material warehouse locations exist (`warehouse_location`, PHASE_06) while the data model says `warehouse.bin` | 21_28 DATA_MODEL 26 | PROPOSED: separate `fg_location` (different goods and permission; the same people since N9-1), same reasoning as C-221 |

## 4. What PHASE_09 needs from other phases
Sent to both threads on 2026-12-22. **PHASE_08 accepted all points the same day** (16:54 UTC; table names follow its 08.1
review); it also reports the employer's DEC-019 answer of 16:46 UTC: same or higher grade ships, a lower one only with a
deviation permit. PHASE_09 keeps DEC-019 as a gate until that answer is in the decision log. **PHASE_07 accepted its
points the same day** (17:02 UTC, branch `claude/project-thread-w4pp16`); its service is called inside our
receipt transaction (INV-09-13, revised 17:23 UTC). PHASE_07's committed text
names these services. PHASE_09 only hands the goods to QC.
**Re-inspection request, agreed (17:32 UTC):** sent once per return after the goods are counted into quarantine,
idempotent on the return id: return id, shipment line id (for a wrong receipt: receipt id instead, agreed with PHASE_08 on 2026-12-23), serial id, original QC release ids, counted quantity, unit,
origin (REFUSED / AFTER_ACCEPTANCE / the two entry errors), reason, received at; no customer name or contact. Answer: per part a disposition
(RELEASED / REWORK / SCRAP) and quantity, summing to the counted quantity; a RELEASED part has a new release that names
the return id (INV-09-10). PHASE_08 reports the employer's grade order A+, A, B, C (17:30 UTC); it holds the ranks,
PHASE_09 only calls its function. A count of 0 sends no request; the return closes at the count. The count and the request are one transaction.
**Agreed with PHASE_08 (2026-12-23 06:27 UTC):** `returnFgReceipt` and `returnWronglyGradedStock` send a notice in their own
transaction (return id, receipt id if any, release ids, received quantity), because the counted quantity is not known yet.
From then until the request is decided, or a count of 0 ends the notice, PHASE_08 blocks withdrawal and correction of
those releases. A wrong grade found after a correct receipt: INV-09-14.
Agreed at 17:10 UTC: PHASE_08 refuses to withdraw or correct a
release once goods were received under it (a wrong receipt first goes back as a return, N9-6) or partly dispatched (the rest goes on
hold). The release unit must equal the order line's unit, else refused. PHASE_08 reports (2026-12-23) that grade criteria
are kept per customer: products of a customer without a registered standard get no grade and no release, so PHASE_09 has
nothing to receive for them.

| From | Needed | Reason |
|---|---|---|
| PHASE_07 | batch id; one batch = one serial; whole-number quantities in the order line's unit; PHASE_07 owns ALLOCATED → IN_PRODUCTION and FG_RECEIVED; no refusal on PARTIALLY_DELIVERED | receipts, C9-5, C9-7 |
| PHASE_08 | QC release record (batch, serial, one actual grade, immutable quantity); its state (ACTIVE / ON_HOLD / WITHDRAWN) readable under a row lock; one function "may this release be shipped for this serial" covering grade order and permits; holds that also apply after receipt; re-inspection of returns | INV-09-02, -04, N9-4, N9-5 |
| PHASE_02 | functions for serial / order delivery states; a call to recompute them when an approved change alters the ordered quantity (INV-09-07); the check of C9-8; hold and quantity change on a partly delivered order | C9-6, C9-8, C9-14 |
| PHASE_05 | firm demand of the outstanding quantity of a partly delivered order | C9-14 |

If either phase answers differently, §5 and the fragment change before 09.2. Nothing in 09.2 with a foreign key to
those tables is written until their schemas are committed (parts A and B: §5).

## 5. Data table (for 09.2)
Conventions of the repository: UUID key, `created/updated_at/by`, `row_version` except append-only tables, audit row and
outbox event in the same transaction. **Quantities are integers** (piece or pair, the unit of the order line; a single
shoe of a pair is not representable and is refused as a unit).

| Table | Key columns | Constraints |
|---|---|---|
| `fg_location` | code, name_fa, kind, status | UNIQUE(code); retire refused while balance > 0 |
| `fg_receipt` | receipt_no, qc_release FK, serial FK, batch FK, counted_qty, location FK, counted_by/at, erp_document_ref, erp_matched_by/at | UNIQUE(receipt_no); CHECK counted_qty > 0; release ACTIVE and not from a return; quantity limit INV-09-02 (trigger under release lock) |
| `fg_receipt_discrepancy` | qc_release FK, released_qty, counted_qty, state, resolution, resolved_by/at, reason | one OPEN per release (partial UNIQUE); CHECK resolved_by ≠ counted_by |
| `fg_stock_ledger` | transaction_id, kind, serial FK, qc_release FK NULL (NULL only for returned goods waiting in quarantine), qty > 0, from/to location FK, shipment_line / receipt / return / count FK, reason, recorded_by | append-only; CHECK kind ↔ from/to; UNIQUE(shipment_line, pick) for DISPATCH: a shipment leaves once |
| `fg_stock_balance` | serial, qc_release or return, location, on_hand_qty, picked_qty | UNIQUE of the three; exactly one of release / return; picked = 0 for a return; CHECK 0 ≤ picked ≤ on_hand; written only by the ledger trigger |
| `fg_count`, `fg_count_line` | count_no, blind, status; expected and counted; `counted_by` = the signed-in user | approver ≠ any counter |
| `dispatch_sales_document` | source (MANUAL / RAHKARAN_IMPORT), fiscal_year, document_no (normalised text), document_no_raw, customer FK, state, entered_by, matched_by/at | UNIQUE(fiscal_year, document_no) among documents that are not CANCELLED (a wrong one frees its number; one in use is never cancelled); CHECK matched_by ≠ entered_by; not cancelled while a live shipment uses it |
| `dispatch_sales_document_line` | document FK, line_no, serial FK, qty > 0, drawn_qty | UNIQUE(document, line_no); CHECK 0 ≤ drawn_qty ≤ qty |
| `dispatch_shipment` | shipment_no, customer FK, state, planned_date, dispatched_at/by | UNIQUE(shipment_no) |
| `dispatch_shipment_line` | shipment FK, line_no, serial FK, order_line FK, document_line FK, qty > 0, received_qty, refused_qty, lost_qty | UNIQUE(shipment, line_no); CHECK received + refused + lost ≤ qty (§6.2); later returns are in `dispatch_return` |
| `dispatch_pick` | shipment_line FK, qc_release FK, location FK, qty > 0 | Σ per line = line qty when PICKED |
| `dispatch_delivery_proof` | shipment FK (UNIQUE while valid), received_on, document FK NULL, receiver_name_masked | personal data, C9-11 |
| `dispatch_return`, `dispatch_return_outcome` | return_no, shipment_line FK, receipt FK or graded qc_release FK (exactly one), origin (REFUSED / AFTER_ACCEPTANCE / DISPATCH_ENTRY_ERROR / RECEIPT_ENTRY_ERROR / GRADE_ERROR), qty > 0, counted_qty, reason, state, received_by/at; lines after re-inspection: disposition, qty, new qc_release FK NULL | counted ≤ qty; per line and origin: counted (or authorised, before the count) ≤ refused, ≤ received, or ≤ in transit (`return_refusals`); Σ dispositions = counted |
| `dispatch_serial_closeout` | serial FK, seq, action (CLOSE / REOPEN), cause, quantities at that moment, triggered_by | append-only; UNIQUE(serial, seq) |

**Build order (2026-12-23 07:45 UTC).** PHASE_07 has committed and reviewed its batch and receipt tables; PHASE_08 has reviewed its
quality core, but not the QC release record. So 09.2 is built in two parts:
- **Part A, built and reviewed on 2026-12-23** (advisory PASS, `reports/phase-09/step-2/`): `fg_location`, `dispatch_sales_document`, `dispatch_sales_document_line`, `dispatch_shipment`,
  `dispatch_shipment_line`. They need PHASE_02 only. The database refuses every shipment state after DOCUMENT_MATCHED,
  because nothing can prove a pick or a departure yet (fails closed).
- **Part B, after the QC release record is committed and reviewed:** receipt, discrepancy, ledger, balance, count, pick, delivery proof, return, closeout,
  and the opening of the later shipment states with their guards.

## 6. Invariants and quantity rules
### 6.1 Invariants (engine and database)
- **INV-09-01** The ledger is append-only and the balance is its exact sum; `on_hand ≥ 0`, `0 ≤ picked ≤ on_hand`.
- **INV-09-02** For every QC release, everything that ever entered stock under it (receipts + count surplus +
  goods put back by `closeReturn` −
  receipts sent back as wrong entries, by the part that was not there, and count shortages) ≤ the quantity QC released. More is refused, whatever the source; so the
  RELEASED part of a return can never exceed the new release.
- **INV-09-03** No stock without a receipt (or an approved count) and no dispatch from anything but stock.
- **INV-09-04** A pick and a dispatch need, at that moment and under lock: QC release ACTIVE; grade allowed by
  PHASE_08; serial IN_PRODUCTION or PARTIALLY_DELIVERED; order RELEASED_TO_PLAN or PARTIAL_FULFILLED; location not QUARANTINE; sales
  document MATCHED, for the same customer and serial; a missing Rahkaran receipt does not block (N9-2). Any other
  or unknown value blocks.
- **INV-09-05** For every serial, 0 ≤ net shipped ≤ ordered quantity of the current order version, under parallel
  dispatches (lock order: order line → document line → QC release → deviation permit → balance; with several lines, all
  rows of one kind in id order before the next kind).
- **INV-09-06** One document line is one record; Σ drawn from it ≤ its quantity, where a line is drawn from the moment it
  is matched (§6.3); importing or typing it again
  changes nothing if identical and raises a conflict if different. No ERP message posts stock. A CANCELLED document is out of
  this comparison: its number may be entered again (applied by default and confirmed by the employer with all provisional items, 2026-12-24 08:23 UTC; the user is warned; no live shipment uses it).
- **INV-09-07** (DEC-020) A serial is CLOSED exactly when outstanding = 0 and no return of its shipment lines is open (a receipt or a wrongly graded release sent back does not count). The system does
  this in the transaction that makes it true and undoes it in the transaction that makes it false (return authorised,
  goods refused or lost, departure found to be a wrong entry, ordered quantity changed; and closed
  again when a return is closed or cancelled and nothing is outstanding). Nobody closes or re-opens by hand. Goods under way count as gone; the
  customer's receipt, reconciliation and store discrepancies do not hold a serial open.
- **INV-09-08** Every posting command = one transaction with idempotency key, audit row and outbox event.
- **INV-09-11** A dispatch of a grade that needs a deviation permit books the used quantity through PHASE_08's function in
  the same transaction, per permit, QC release, and shipment line; after a departure recorded by mistake PHASE_08
  gives it back with its QC decision on the return, not at our `closeReturn`, for the quantity that did not really leave (agreed 2026-12-23). If
  the permit no longer covers the quantity, the dispatch is refused (`GRADE_NOT_ELIGIBLE`). A returned piece needs
  coverage again.
- **INV-09-12** Goods blocked by QC leave the store only through `issueBlockedStock`, on a PHASE_08 disposition (REWORK or
  SCRAP) and never more than it says. They are not a delivery: serial quantities do not change. The event is
  `fg.stock.issued_blocked`; rework is opened by PHASE_08 / 07 (`open_returned_goods_rework`, source STORE_BLOCKED). Reworked goods come back
  under a new release, and the old release gets no room back (INV-09-02).
- **INV-09-13** A receipt calls PHASE_07 in the same transaction (`apply_fg_receipt`); sending a wrong receipt back calls
  `reverse_fg_receipt` for the whole receipt, and closing that return books the released part again with
  `apply_fg_receipt` under the new QC release, so pieces that were never there stay receivable;
  the second call passes the original qc_submission_id (PHASE_07, 2026-12-23). REWORK or SCRAP:
  **agreed by PHASE_07 and PHASE_08 (2026-12-23), built and tested since 09.3b:** no disposition is taken back;
  PHASE_08 calls `open_returned_goods_rework` with source RECEIPT_REVERSED for the rework and the scrap part, and PHASE_07
  deducts them from `receivable_quantity`. Works with a second, correct receipt in the batch. Example: 40 sent back, 25
  good, 5 rework, 10 never there: 35 stay receivable, 25 are booked again, 10 stay open; the 5 come later from the rework
  batch with its own submission and release. Until built such a return stays in quarantine (fails closed). `returnFgReceipt` changes no
  serial quantity, so it locks no order line;
  a refusal there undoes everything. Receivable per release = the smaller of what is left of the release and what is left
  of the batch (`receivable_quantity`: packing after the last QC gate can spoil released units). Units spoiled that way
  stay unreceived and are settled as a discrepancy, SPOILED_AFTER_RELEASE. Lock order: batch → QC release → deviation permit → balance (permit added by PHASE_08, 2026-12-23).
- **INV-09-14** (agreed with PHASE_08, 2026-12-23) A wrong grade found after a correct receipt: PHASE_08 puts the release ON_HOLD, then
  `returnWronglyGradedStock` moves all its goods still in the store into a return of origin GRADE_ERROR. The received
  quantity was right, so PHASE_07 is not called and the receipt stays; pieces already shipped keep the old release. After
  QC, `closeReturn` puts the good part back under its new release; REWORK / SCRAP as for goods from a customer. Fewer
  pieces counted than the books say open a discrepancy; more are refused. Serial quantities do not change. **Open with
  PHASE_08:** pieces of that release that were not received yet; the hold blocks their receipt (fails closed).
- **INV-09-10** Goods that came back are kept under their return, not under the old QC release. They leave quarantine only
  through `closeReturn` with the disposition QC gave, and their new release can never be received again by
  `postFgReceipt`.
- **INV-09-09** No price, address, telephone or receiver name in events and logs.

### 6.2 Quantities of one serial
Per shipment line: `shipped`, and of those `received` (accepted by the customer), `refused` (came back before
acceptance, or never left: N9-6), `lost`. Later returns of accepted goods: `returned`.
- in transit = shipped − received − refused − lost
- delivered = Σ received − Σ returned
- net shipped = delivered + in transit
- outstanding = ordered − net shipped

Here "delivered" is what the customer is known to have received; the serial status follows outstanding, not this number.
Example (Gate): ordered 10. Ship 3 → in transit 3, outstanding 7, PARTIALLY_DELIVERED. Ship 7 → outstanding 0, CLOSED.
Later 2 come back → outstanding 2, PARTIALLY_DELIVERED again until 2 more have left.
By this arithmetic refused, returned and lost goods are owed again. For returned and refused goods this follows from
"serial open until fully delivered"; for **lost** goods it is the employer's answer (DEC-127).

All lines of one shipment are judged together: Σ per serial against outstanding, Σ per document line against what is
left of it.

### 6.3 Effect of each event
| Event | FG stock | Document drawn | In transit | Delivered | Outstanding |
|---|---|---|---|---|---|
| match document | — | + | — | — | — |
| back to draft / cancel before departure | picks freed | − | — | — | — |
| pick | picked + | — | — | — | — |
| dispatch | − | — | + | — | − |
| departure recorded by mistake, return authorised (N9-6) | — | — | — | — | — |
| its goods counted | + counted, in quarantine | − counted | − counted | — | + counted |
| receipt recorded by mistake (N9-6) | − from storage, then + the counted number in quarantine | — | — | — | — |
| customer received | — | — | − | + | — |
| refused at delivery | — | — (*) | − | — | + |
| lost (N9-12) | — | — (*) | − | — | + |
| return authorised | — | — | — | — | — |
| returned after acceptance, arrived | + in quarantine | — (*) | — | − counted | + counted |
| refused goods arrived | + in quarantine | — | — | — | — (already counted as refused) |
| return closed, QC released | quarantine → storage | — | — | — | — |
| blocked goods issued to rework or scrap | − | — | — | — | — |
| return closed, rework or scrap | − | — | — | — | — |

(*) Not given back: sending returned, refused or lost goods again needs a further sales document. A departure recorded by
mistake gives its counted quantity back, so the same document is used again (employer, 2026-12-23 04:45 UTC; "refused"
goods are my reading, the card named returned and lost ones). Nothing is freed before the count: pieces that are not found
stay in transit and can be reported as received or lost. Fewer pieces arriving than authorised: only the counted ones change anything; the rest stays with the
customer (after acceptance) and may be authorised again. Refused pieces that never arrive are lost goods, still
owed (DEC-127): their return is counted with what arrived (0 is
allowed) and closed. Pieces nobody has accounted for stay in transit.

## 7. State machines (PROPOSED)
### 7.1 Shipment
Roles per N9-1, answered (b) by the employer on 2026-12-22: the material warehouse roles also run finished goods.

| From | To | Command | Who (N9-1) | Guard |
|---|---|---|---|---|
| — | DRAFT | `createShipment` | warehouse officer, Commercial | one customer; lines ≤ outstanding |
| DRAFT | DOCUMENT_MATCHED | `matchShipmentDocument` | warehouse officer | every line has a document line with enough undrawn quantity, same serial and customer; matcher ≠ person who entered the document |
| DOCUMENT_MATCHED | PICKED | `pickShipment` | warehouse officer | INV-09-04; picks = line quantity |
| DOCUMENT_MATCHED, PICKED | DRAFT | `reopenShipmentDraft` | warehouse officer, Commercial | reason; picks released |
| PICKED | DISPATCHED | `dispatchShipment` | warehouse officer | INV-09-04, -05, -06 checked again; the only command that takes goods out of stock |
| DRAFT, DOCUMENT_MATCHED, PICKED | CANCELLED | `cancelShipment` | warehouse officer, Commercial | reason; picks released |
| DISPATCHED | CUSTOMER_RECEIVED | `confirmCustomerReceipt` | Commercial, warehouse officer | optional (DEC-020), for any lines, repeatable; the state changes when every piece of every line is accounted for and no return is open |
| DISPATCHED | RETURN_PENDING | `confirmCustomerReceipt` with refused or lost pieces | same | at once, also while other pieces are unaccounted for; the system opens one return with origin REFUSED per refused line |
| DISPATCHED, CUSTOMER_RECEIVED | RETURN_PENDING | `authorizeReturn` | Commercial | reason; quantity ≤ what can still come back of that line, per origin: received − returned, or in transit for a wrong entry, less what is authorised and not yet counted |
| RETURN_PENDING | (stays) | `confirmCustomerReceipt` | same | the rest of the pieces can still be reported |
| CUSTOMER_RECEIVED, RETURN_PENDING | RECONCILED | `reconcileShipment` | warehouse manager | every piece accounted for; no open return |

A return authorised after RECONCILED does not re-open the shipment; it is its own record against the line. Because the
receipt is optional, a shipment may stay DISPATCHED for good. A return from such a shipment starts with
`confirmCustomerReceipt` for that line only, so that refused goods and goods returned after acceptance stay apart; no
other line needs a receipt.

### 7.2 Return
`AUTHORIZED → RECEIVED_IN_QUARANTINE → REINSPECTED → CLOSED`; `AUTHORIZED → CANCELLED`. Received goods go into a
QUARANTINE location without any QC release, so nothing can move or pick them (INV-09-10). `closeReturn` posts QC's
result: RELEASED (new release, to storage), REWORK or SCRAP (out of stock). The decision is PHASE_08's. Reworked goods
come back like new production: QC release, then `postFgReceipt`. A departure or receipt recorded by mistake is
corrected here too (N9-6 b): origin DISPATCH_ENTRY_ERROR for pieces still in transit, counted in `refused` as far as they are
found when the return is counted; origin RECEIPT_ENTRY_ERROR for a whole receipt, and GRADE_ERROR for a release (INV-09-14), both sent back by the warehouse manager. Only a return of origin AFTER_ACCEPTANCE can be
cancelled, which frees its quantity; the others cannot. Goods under a return are outside stock counts; their
count is the one in `receiveReturn`.

### 7.3 Serial (dispatch part of STATE_TRANSITIONS §5.4) and order
Recomputed inside every transaction that changes these quantities: `IN_PRODUCTION → PARTIALLY_DELIVERED`
once a departure is recorded (also if it all came back or was a wrong entry: intended, the history stays visible); `→ DELIVERED → CLOSED` in one step when INV-09-07 holds;
`CLOSED → PARTIALLY_DELIVERED` when it no longer holds. The machine of STATE_TRANSITIONS has no way out of CLOSED; PHASE_02 has to add it (C9-6).
Order (only after C9-14 is solved): PARTIAL_FULFILLED when anything has left, FULFILLED when every live line is CLOSED,
and back when one re-opens. Closing the order itself was not asked and is not automatic here.

### 7.4 Discrepancy and count
Receipt: a wrong receipt is corrected by `returnFgReceipt` (whole receipt into quarantine, counted again, QC again), only
while all its goods are still in stock and unpicked. Discrepancy: `OPEN → RESOLVED` (recounted / goods found / confirmed missing / spoiled after release / receipt returned: sending a receipt back closes the discrepancy it opened). Count: as PHASE_06 §8.5.

### 7.5 Events
`fg.receipt.confirmed`, `fg.receipt.reversed` (sent when a wrong receipt goes back; both carry receipt id, work_batch_id, qc_submission_id, QC release id, serial
id, qty and unit), `fg.discrepancy.opened`, `fg.stock.adjusted`,
`fg.stock.issued_blocked` (QC disposition id, QC release id, serial id, kind REWORK / SCRAP, qty, unit),
`dispatch.return.reinspection_requested` (the request of §4), `dispatch.shipment.dispatched`,
`dispatch.shipment.customer_received`, `dispatch.shipment.reconciled`,
`dispatch.return.received`, `dispatch.serial.delivered`, `dispatch.serial.closed`, `dispatch.serial.reopened`. Since DEC-020 `dispatch.serial.delivered` and
`…closed` are sent when the last goods leave, so they may still be on the way.
Consumed: PHASE_08 release / hold events, only to refresh lists; the binding check is the lock (C9-9).
As built (09.3 part B): ids and states only, so no event carries a quantity or a unit; a consumer reads the ledger. The list of the stock side is in the notes, section 29.
The delivery side also sends `dispatch.shipment.picked`, `…delivery_recorded`, `…delivery_corrected`, `…return_pending` and `dispatch.return.authorized`, `…closed`, `…cancelled`; the list per command is in section 30.

## 8. Refusal reasons (under existing top-level codes; `ErrorCode` unchanged)
`QC_RELEASE_NOT_ACTIVE`, `QC_HOLD_ACTIVE`, `GRADE_NOT_ELIGIBLE`, `RECEIPT_EXCEEDS_RELEASE`, `ERP_DOCUMENT_REQUIRED`,
`ERP_DOCUMENT_CONFLICT`, `DOCUMENT_QTY_EXCEEDED`, `DOCUMENT_SERIAL_MISMATCH`, `SHIP_EXCEEDS_ORDER`, `STOCK_NOT_AVAILABLE`,
`ORDER_ON_HOLD`, `SERIAL_NOT_SHIPPABLE`, `LOCATION_IN_QUARANTINE`, `PICK_INCOMPLETE`, `SHIPMENT_HAS_OPEN_RETURN`,
`RECEIPT_QTY_MISMATCH`, `RETURN_EXCEEDS_DELIVERED`, `RETURN_NOT_REINSPECTED`, `SALES_DOCUMENT_NOT_VALID`,
`SALES_DOCUMENT_IN_USE`, `RECEIPT_ALREADY_RETURNED`, `DISPOSITION_QTY_EXCEEDED`, `QTY_BELOW_SHIPPED`.
As in the other modules (09.4): `REQUIRED`, `INVALID`, `CODE_ALREADY_EXISTS`, `STATE_NOT_ALLOWED`, `APPROVER_IS_MAKER`.
Added with the stock engine (09.3 part B): `LOCATION_NOT_EMPTY`, `GOODS_NOT_RECEIVED`, `COUNT_EMPTY`, `COUNT_STALE`, `COUNT_SURPLUS_NOT_RECEIVED`.

## 9. UI binding (pages 26 and 27)
| Mockup element | Binding | Status |
|---|---|---|
| 26 KPI «آماده دریافت» / «موجودی قابل ارسال» / «مغایرت دریافت» / «رسیدهای امروز» | `getFgSummary` | BOUND |
| 26 flow QC → اعلام → شمارش → تطبیق راهکاران → قابل ارسال | receipt state derived from the record | BOUND; the fourth step is a warning, not a condition (N9-2) |
| 26 table سریال، بچ، گرید، تأیید QC، شمارش انبار، رسید راهکاران، وضعیت | `listFgReceipts`, `listReceivableReleases` | BOUND |
| 26 ring «۷۴٪ تطبیق فیزیکی و اسنادی» | `getFgSummary.matched_receipts` / `total_receipts` | BOUND as counts; hidden when the total is 0 |
| 26 «ثبت دریافت فیزیکی» | `postFgReceipt` | BOUND |
| 27 KPI درخواست‌ها / ارسال کامل / ارسال جزئی / مسدود کیفی | `getDispatchSummary` | BOUND |
| 27 flow and «کنترل پیش از خروج» | shipment state + `checkShipmentEligibility` | BOUND; «صدور فاکتور» REJECTED here (PHASE_10, no invoice data) |
| 27 table ارسال، مشتری، سریال، گرید، تعداد، حواله، وضعیت | `listShipments` | BOUND |
| 27 «ایجاد برنامه ارسال» | `createShipment` | BOUND |
| «افزودن نمونه» | — | REJECTED (demo only) |
| Added, not in the mockup: outstanding per serial, returns, closing history of a serial, counts | `listOpenCommitments`, returns, `getSerialCloseout`, counts | needs the employer's look before 09.5 |

Every list has loading, empty, error, no-permission and stale states; phone shows cards.

## 10. Risks
| ID | Risk | L | I | Mitigation |
|---|---|---|---|---|
| R9-1 | PHASE_07 / 08 define other records than assumed here | M | H | §4 sent now; no foreign key before their schema is committed |
| R9-2 | Goods leave physically before the system knows (paper habit), so stock is wrong | H | H | short dispatch flow, daily list "picked, not dispatched", count (N9-11) |
| R9-3 | An order that was half delivered before go-live shows its full quantity as owed: it never closes, and planning would ask to produce the delivered pieces again | H | H | follows from N9-7 (b). DECIDED by the employer (card, 2026-12-23 06:06 UTC, option a): such orders are entered with the remaining quantity only. Belongs in the pilot data-entry checklist |
| R9-4 | Sales document typed wrongly | M | M | second person matches; conflict record; later import (PHASE_12) |
| R9-5 | A serial is closed although the customer got fewer or damaged goods and nobody reports it (DEC-020 option b) | M | M | re-opens by itself on return, refusal or loss; list of departures without a recorded receipt, by age, as information |
| R9-6 | Two dispatches of the same serial at once exceed the order | M | H | INV-09-05 locks, race test |
| R9-7 | Grade rule duplicated in two modules drifts | M | H | one function in PHASE_08 |
| R9-9 | A document number typed differently (spaces, Persian digits, leading zero, wrong year) counts as another document | M | M | normalised key, raw text kept, warning on similar numbers of the same customer; the order limit still holds |
| R9-8 | Parallel branches collide in shared files | H | M | temporary ids, own fragment, merge list §12 |

## 11. Gate trace
| Gate item | Rule | Test planned |
|---|---|---|
| 3/10 and 7/10 correct | §6.2, INV-09-05 | 09.3 golden + property; 09.5 E2E |
| repeated document no double reduction | INV-09-06, -08 | 09.3 golden; 09.2 unique and race tests; 09.6 replay |
| serial open until fully delivered | INV-09-07 | 09.3 golden |
| QA hold not shippable | INV-09-04 | 09.2 trigger and race with PHASE_08 table |

## 12. After the formal start
1. Give final DEC / C / R / migration numbers. 2. Merge the fragment into `openapi-draft.yaml` and bump the version.
3. Add pointer rows to the shared registers and the permission matrix. 4. Re-check §4 against committed PHASE_07 / 08
schemas. 5. Then 09.2.
