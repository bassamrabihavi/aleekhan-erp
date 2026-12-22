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
| FG-01 | partial 3 of 10, then 7 of 10 → serial closed only after full delivery | P0 | INV-09-05, -07; after 3: PARTIALLY_DELIVERED and 7 outstanding; after 7 and the customer's receipt: DELIVERED; CLOSED by the DEC-020 rule |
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
| FGStockLedger → `fg_stock_ledger`, `fg_stock_balance` | FG warehouse | append-only postings; balance per serial × QC release × location | no negative, no double count (hard guardrail) | N9-7, N9-11 |
| Location → `fg_location` | FG warehouse | code, name, STORAGE or QUARANTINE | — | none |
| Discrepancy → `fg_receipt_discrepancy` | FG warehouse | QC released quantity against counted quantity | «عدم تطبیق سند و شمارش … مانع بستن» (page 26) | N9-10 |
| SalesDocument → `dispatch_sales_document`, `…_line` | Commercial | Rahkaran sales issue (حواله) as typed or imported evidence with a quantity per serial | issue by Commercial, delivery by Warehouse (21_28 QA 27) | N9-2 |
| DispatchOrder / ShipmentLine → `dispatch_shipment`, `…_line`, `dispatch_pick` | FG warehouse | shipment of one customer, lines per serial × QC release | states of STATE_EVENT `Shipment` | N9-8 |
| DeliveryProof → `dispatch_delivery_proof` | FG warehouse / Commercial | customer's receipt: date, quantity per line, file | file optional in 21_28 data model | DEC-020, N9-9 |
| Return → `dispatch_return`, `…_line` | Commercial authorises, FG receives, QC decides | goods coming back | states RETURN_PENDING → RECONCILED | N9-5 |
| SerialCloseout → `dispatch_serial_closeout` | Commercial | closing (and authorised re-opening) of the delivery commitment | «بستن Serial تولید با بستن تعهد تحویل متفاوت است» (page 27) | DEC-020 |

Not in PHASE_09: grading, holds, deviation permits (PHASE_08); production batches (PHASE_07); invoice, price, freight
cost, customer credit (PHASE_10); full reconciliation with Rahkaran sales exports and legacy history (PHASE_12).

## 3. Conflicts
| ID | Conflict | Sources | Resolution |
|---|---|---|---|
| C9-1 | Paths `/fg/receipts`, `/dispatch/shipments` against `/finished-goods/receipts/commands/…` | STATE_EVENT; 21_28 API | PROPOSED: `/fg/…` and `/dispatch/…`, as already bound in MOCK_UI_BINDING l.44; action style of the repository, no `/commands/` |
| C9-2 | The Rahkaran receipt reference is optional in the page 26 data model, but the page flow puts «تطبیق راهکاران» before «موجودی قابل ارسال», and PHASE_09 says no dispatch without ERP documentation | 21_28 DATA_MODEL 26; preview 26; PHASE_09 engine line | OPEN → **N9-2**. The dispatch-side document is required in every option; only the receipt-side one is a question |
| C9-3 | A sales document could be limited to one shipment (unique document key) — but the Gate case itself may use one document of 10 for shipments of 3 and 7 | FG-01, FG-02; 21_28 QA 26 | PROPOSED: the document **line** is unique, shipments draw from it, Σ drawn ≤ document quantity (INV-09-06). A repeated message finds the existing record |
| C9-4 | STATE_EVENT `Shipment` has no cancel, no reversal and no "left without problem" state between DISPATCHED and RECONCILED | STATE_EVENT l.10 | PROPOSED: add CANCELLED (before departure) and an authorised reversal DISPATCHED → PICKED (N9-6) |
| C9-5 | `ProductionBatch … → FG_RECEIVED` is a PHASE_07 state caused by a PHASE_09 fact | STATE_EVENT l.8; R09 module ownership | PROPOSED: PHASE_09 emits `fg.receipt.confirmed`; PHASE_07 moves its own batch. Agreement with PHASE_07 pending |
| C9-6 | `Serial` row belongs to Identity, but PARTIALLY_DELIVERED / DELIVERED / CLOSED come from dispatch; also the order states PARTIAL_FULFILLED / FULFILLED / CLOSED | STATE_TRANSITIONS §5.4; `commercial/models.py` OrderStatus | PROPOSED: narrow functions in the owning modules (as `cancel_serial` today), called inside the dispatch transaction; no direct table write |
| C9-7 | A serial can be partly delivered while the rest is still in production; the machine shows one line of states | STATE_TRANSITIONS §5.4 | PROPOSED: PARTIALLY_DELIVERED does not stop production postings; "production finished" is PHASE_07's own fact |
| C9-8 | An approved `QTY_CHANGE` or `CANCEL_LINE` could lower the order below what has already left | DEC-059; `commercial/changes.py` | PROPOSED: Commercial's apply step asks PHASE_09 for the net shipped quantity under the order lock and refuses below it (`QTY_BELOW_SHIPPED`). Change in PHASE_02 code, made in 09.6 |
| C9-9 | Quality hold may be set while the goods are being picked | QC-02 | PROPOSED: pick and dispatch lock the QC release row; an event alone is not enough. Asked of PHASE_08 |
| C9-10 | `Product grade by QC; cannot be overridden` against a dispatch clerk choosing a grade on the shipment line (21_28 field `grade_id` required) | STATE_EVENT; 21_28 DATA_MODEL 27 | RESOLVED (STATE_EVENT): the grade is read from the QC release, never entered |
| C9-11 | Proof of delivery holds a receiver's name or signature = personal data, while events may not carry it | STATE_EVENT events rule | PROPOSED: only in the document store (sensitivity S2) and one masked field; never in events, logs or exports (N9-9) |
| C9-12 | Orders already partly delivered before the system starts would never reach "fully delivered" | FG-01 | OPEN → **N9-7** (opening stock and earlier deliveries) |
| C9-13 | Material warehouse locations exist (`warehouse_location`, PHASE_06) while the data model says `warehouse.bin` | 21_28 DATA_MODEL 26 | PROPOSED: separate `fg_location` (other owner and permission), same reasoning as C-221 |

## 4. What PHASE_09 needs from other phases (sent to both threads on 2026-12-22, answers pending)
| From | Needed | Reason |
|---|---|---|
| PHASE_07 | batch id; one batch = one serial; whole-number quantities in the order line's unit; PHASE_07 owns ALLOCATED → IN_PRODUCTION and FG_RECEIVED; no refusal on PARTIALLY_DELIVERED | receipts, C9-5, C9-7 |
| PHASE_08 | QC release record (batch, serial, one actual grade, immutable quantity); its state (ACTIVE / ON_HOLD / WITHDRAWN) readable under a row lock; one function "may this release be shipped for this serial" covering grade order and permits; holds that also apply after receipt; re-inspection of returns | INV-09-02, -04, N9-4, N9-5 |
| PHASE_02 | functions for serial / order delivery states; the check of C9-8 | C9-6, C9-8 |

If either phase answers differently, §5 and the fragment change before 09.2. Nothing in 09.2 with a foreign key to
those tables is written until their schemas are committed.

## 5. Data table (for 09.2)
Conventions of the repository: UUID key, `created/updated_at/by`, `row_version` except append-only tables, audit row and
outbox event in the same transaction. **Quantities are integers** (piece or pair, the unit of the order line; a single
shoe of a pair is not representable and is refused as a unit).

| Table | Key columns | Constraints |
|---|---|---|
| `fg_location` | code, name_fa, kind, status | UNIQUE(code); retire refused while balance > 0 |
| `fg_receipt` | receipt_no, qc_release FK, serial FK, batch FK, counted_qty, location FK, counted_by/at, erp_document_ref, erp_matched_by/at | UNIQUE(receipt_no); CHECK counted_qty > 0; Σ counted per release ≤ released qty (trigger under release lock) |
| `fg_receipt_discrepancy` | qc_release FK, released_qty, counted_qty, state, resolution, resolved_by/at, reason | one OPEN per release (partial UNIQUE); CHECK resolved_by ≠ counted_by |
| `fg_stock_ledger` | transaction_id, kind, serial FK, qc_release FK, qty > 0, from/to location FK, shipment_line / receipt / return / count FK, reverses_entry FK, reason, recorded_by | append-only; CHECK kind ↔ from/to; UNIQUE(shipment_line, pick) for DISPATCH and UNIQUE(reverses_entry) |
| `fg_stock_balance` | serial, qc_release, location, on_hand_qty, picked_qty | PK of the three; CHECK 0 ≤ picked ≤ on_hand; written only by the ledger trigger |
| `fg_count`, `fg_count_line` | count_no, blind, status; expected and counted | approver ≠ counter |
| `dispatch_sales_document` | source (MANUAL / RAHKARAN_IMPORT), fiscal_year, document_no (text), customer FK, state, entered_by, matched_by/at | UNIQUE(fiscal_year, document_no); CHECK matched_by ≠ entered_by |
| `dispatch_sales_document_line` | document FK, line_no, serial FK, qty > 0, drawn_qty | UNIQUE(document, line_no); CHECK 0 ≤ drawn_qty ≤ qty |
| `dispatch_shipment` | shipment_no, customer FK, state, planned_date, dispatched_at/by | UNIQUE(shipment_no) |
| `dispatch_shipment_line` | shipment FK, line_no, serial FK, order_line FK, document_line FK, qty > 0, received_qty, refused_qty, lost_qty | UNIQUE(shipment, line_no); CHECK received + refused + lost ≤ qty (§6.2); later returns are in `dispatch_return_line` |
| `dispatch_pick` | shipment_line FK, qc_release FK, location FK, qty > 0 | Σ per line = line qty when PICKED |
| `dispatch_delivery_proof` | shipment FK (UNIQUE while valid), received_on, document FK NULL, receiver_name_masked | personal data, C9-11 |
| `dispatch_return`, `…_line` | return_no, shipment_line FK, qty > 0, reason, state, received_by/at, qc_release FK NULL (after re-inspection) | Σ returned ≤ qty that reached the customer or left |
| `dispatch_serial_closeout` | serial FK, seq, action (CLOSE / REOPEN), quantities at that moment, decided_by, reason | append-only; UNIQUE(serial, seq) |

Provisional migration order: M9-1 schema without foreign keys to PHASE_07/08 is **not** useful (every receipt needs a QC
release), so 09.2 waits for their tables.

## 6. Invariants and quantity rules
### 6.1 Invariants (engine and database)
- **INV-09-01** The ledger is append-only and the balance is its exact sum; `on_hand ≥ 0`, `0 ≤ picked ≤ on_hand`.
- **INV-09-02** Σ received per QC release ≤ quantity released by QC. More pieces than QC released are refused.
- **INV-09-03** No stock without a receipt (or an approved opening / count) and no dispatch from anything but stock.
- **INV-09-04** A pick and a dispatch need, at that moment and under lock: QC release ACTIVE; grade allowed by
  PHASE_08; serial not CANCELLED / CLOSED; order not ON_HOLD / CANCELLED; location not QUARANTINE; the
  receipt-side ERP match if N9-2 demands it.
- **INV-09-05** For every serial, 0 ≤ net shipped ≤ ordered quantity of the current order version, under parallel
  dispatches (lock order: order line → document line → QC release → balance).
- **INV-09-06** One document line is one record; Σ dispatched from it ≤ its quantity; importing or typing it again
  changes nothing if identical and raises a conflict if different. No ERP message posts stock.
- **INV-09-07** DELIVERED only if delivered = ordered and nothing is in transit or being returned; CLOSED only from
  DELIVERED (DEC-020). A return after that takes the serial out of DELIVERED.
- **INV-09-08** Every posting command = one transaction with idempotency key, audit row and outbox event.
- **INV-09-09** No price, address, telephone or receiver name in events and logs.

### 6.2 Quantities of one serial
Per shipment line: `shipped`, and of those `received` (accepted by the customer), `refused` (came back before
acceptance), `lost`. Later returns of accepted goods: `returned`.
- in transit = shipped − received − refused − lost
- delivered = Σ received − Σ returned + deliveries recorded from before the system (N9-7)
- net shipped = delivered + in transit
- outstanding = ordered − net shipped

Example (Gate): ordered 10. Ship 3 → in transit 3, outstanding 7. Customer receives 3 → delivered 3,
PARTIALLY_DELIVERED. Ship 7, received 7 → delivered 10, outstanding 0, DELIVERED.
Refused, returned and lost goods raise the outstanding quantity again: the customer is still owed them unless
Commercial lowers the order through a change request (N9-3, N9-5).

## 7. State machines (PROPOSED)
### 7.1 Shipment
| From | To | Command | Who (N9-1) | Guard |
|---|---|---|---|---|
| — | DRAFT | `createShipment` | dispatch officer, Commercial | one customer; lines ≤ outstanding |
| DRAFT | DOCUMENT_MATCHED | `matchShipmentDocument` | dispatch officer | every line has a document line with enough undrawn quantity, same serial and customer; matcher ≠ person who entered the document |
| DOCUMENT_MATCHED | PICKED | `pickShipment` | dispatch officer | INV-09-04; picks = line quantity |
| DOCUMENT_MATCHED, PICKED | DRAFT | `reopenShipmentDraft` | dispatch officer | reason; picks released |
| PICKED | DISPATCHED | `dispatchShipment` | dispatch officer | INV-09-04, -05, -06 checked again; the only command that takes goods out of stock |
| DRAFT, DOCUMENT_MATCHED, PICKED | CANCELLED | `cancelShipment` | dispatch officer | reason; picks released |
| DISPATCHED | PICKED | `reverseDispatch` | dispatch manager (MFA) | goods never left; no customer receipt; mirror ledger entries (N9-6) |
| DISPATCHED | CUSTOMER_RECEIVED | `confirmCustomerReceipt` | per DEC-020 / N9-9 | received = shipped on all lines |
| DISPATCHED | RETURN_PENDING | `confirmCustomerReceipt` with a shortfall | same | the difference must be refused or lost |
| CUSTOMER_RECEIVED | RETURN_PENDING | `authorizeReturn` | Commercial | reason |
| CUSTOMER_RECEIVED, RETURN_PENDING | RECONCILED | `reconcileShipment` | dispatch manager | every piece accounted for; no open return |

A return authorised after RECONCILED does not re-open the shipment; it is its own record against the line.

### 7.2 Return
`AUTHORIZED → RECEIVED_IN_QUARANTINE → REINSPECTED → CLOSED`; `AUTHORIZED → CANCELLED`. Received goods go into a
QUARANTINE location. After QC they get a new QC release (shippable again), or stay blocked for rework or scrap, which
PHASE_08 decides.

### 7.3 Serial (dispatch part of STATE_TRANSITIONS §5.4) and order
Recomputed inside every dispatch, receipt and return transaction: `IN_PRODUCTION | ALLOCATED → PARTIALLY_DELIVERED`
(the customer has received something, even if it all came back later) `→ DELIVERED` (INV-09-07) `→ CLOSED` (`closeSerial`, DEC-020). `DELIVERED → PARTIALLY_DELIVERED` after a
return. `CLOSED → DELIVERED | PARTIALLY_DELIVERED` only by an authorised re-opening. A serial with goods in transit and
none delivered keeps its earlier state. Order: PARTIAL_FULFILLED when any line has delivered goods, FULFILLED when every
live line is DELIVERED or CLOSED, CLOSED when every live line is CLOSED.

### 7.4 Discrepancy and count
Discrepancy: `OPEN → RESOLVED` (recounted / goods found / confirmed missing). Count: as PHASE_06 §8.5.

### 7.5 Events
`fg.receipt.confirmed`, `fg.discrepancy.opened`, `fg.stock.adjusted`, `dispatch.shipment.dispatched`,
`dispatch.shipment.reversed`, `dispatch.shipment.customer_received`, `dispatch.shipment.reconciled`,
`dispatch.return.received`, `dispatch.serial.delivered`, `dispatch.serial.closed`, `dispatch.serial.reopened`.
Consumed: PHASE_08 release / hold events, only to refresh lists; the binding check is the lock (C9-9).

## 8. Refusal reasons (under existing top-level codes; `ErrorCode` unchanged)
`QC_RELEASE_NOT_ACTIVE`, `QC_HOLD_ACTIVE`, `GRADE_NOT_ELIGIBLE`, `RECEIPT_EXCEEDS_RELEASE`, `ERP_DOCUMENT_REQUIRED`,
`ERP_DOCUMENT_CONFLICT`, `DOCUMENT_QTY_EXCEEDED`, `DOCUMENT_SERIAL_MISMATCH`, `SHIP_EXCEEDS_ORDER`, `STOCK_NOT_AVAILABLE`,
`ORDER_ON_HOLD`, `SERIAL_NOT_SHIPPABLE`, `LOCATION_IN_QUARANTINE`, `PICK_INCOMPLETE`, `SHIPMENT_HAS_OPEN_RETURN`,
`RECEIPT_QTY_MISMATCH`, `RETURN_EXCEEDS_DELIVERED`, `SERIAL_NOT_FULLY_DELIVERED`, `QTY_BELOW_SHIPPED`.

## 9. UI binding (pages 26 and 27)
| Mockup element | Binding | Status |
|---|---|---|
| 26 KPI «آماده دریافت» / «موجودی قابل ارسال» / «مغایرت دریافت» / «رسیدهای امروز» | `getFgSummary` | BOUND |
| 26 flow QC → اعلام → شمارش → تطبیق راهکاران → قابل ارسال | receipt state derived from the record | BOUND; the fourth step depends on N9-2 |
| 26 table سریال، بچ، گرید، تأیید QC، شمارش انبار، رسید راهکاران، وضعیت | `listFgReceipts`, `listReceivableReleases` | BOUND |
| 26 ring «۷۴٪ تطبیق فیزیکی و اسنادی» | `getFgSummary.matched_receipts` / `total_receipts` | BOUND as counts; hidden when the total is 0 |
| 26 «ثبت دریافت فیزیکی» | `postFgReceipt` | BOUND |
| 27 KPI درخواست‌ها / ارسال کامل / ارسال جزئی / مسدود کیفی | `getDispatchSummary` | BOUND |
| 27 flow and «کنترل پیش از خروج» | shipment state + `checkShipmentEligibility` | BOUND; «صدور فاکتور» REJECTED here (PHASE_10, no invoice data) |
| 27 table ارسال، مشتری، سریال، گرید، تعداد، حواله، وضعیت | `listShipments` | BOUND |
| 27 «ایجاد برنامه ارسال» | `createShipment` | BOUND |
| «افزودن نمونه» | — | REJECTED (demo only) |
| Added, not in the mockup: outstanding per serial, returns, closing a serial, counts | `listOpenCommitments`, returns, `getSerialCloseout`, counts | needs the employer's look before 09.5 |

Every list has loading, empty, error, no-permission and stale states; phone shows cards.

## 10. Risks
| ID | Risk | L | I | Mitigation |
|---|---|---|---|---|
| R9-1 | PHASE_07 / 08 define other records than assumed here | M | H | §4 sent now; no foreign key before their schema is committed |
| R9-2 | Goods leave physically before the system knows (paper habit), so stock is wrong | H | H | short dispatch flow, daily list "picked, not dispatched", count (N9-11) |
| R9-3 | Finished goods and deliveries from before go-live are missing, so serials never close | H | H | N9-7 before the pilot |
| R9-4 | Sales document typed wrongly | M | M | second person matches; conflict record; later import (PHASE_12) |
| R9-5 | Customer confirmation never arrives and serials stay open for months | M | M | DEC-020 option decides; list of deliveries without confirmation by age |
| R9-6 | Two dispatches of the same serial at once exceed the order | M | H | INV-09-05 locks, race test |
| R9-7 | Grade rule duplicated in two modules drifts | M | H | one function in PHASE_08 |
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
