// PHASE_09 operations (docs/api/planned/phase-09.yaml, step 09.4): the finished-goods store of page 26 and the dispatch of
// page 27. There is no price, tax or invoice field. Quantities are whole numbers. What the server does not tell is null
// (`expected_qty` of a blind count, the masked receiver name) and is shown as such, never as 0.
import { ApiError } from "./client";
import { apiRequest, type ApiResponse, type Method, type Query } from "./http";
import { pageOf, shape } from "./phase01";

export const SHIPMENT_STATES = ["DRAFT", "DOCUMENT_MATCHED", "PICKED", "DISPATCHED", "CUSTOMER_RECEIVED", "RETURN_PENDING", "RECONCILED", "CANCELLED"] as const;
export type ShipmentState = (typeof SHIPMENT_STATES)[number];

/** Number of the open count in which this person has a hand: until its submit the quantities of the counted place, and the sums
 * that would tell them, are null. Null = nothing is hidden here. */
export type HiddenByCount = string | null;

export interface ShipmentLine {
  shipment_line_id: string;
  line_no: number;
  serial_id: string;
  serial_number: string;
  order_line_id: string;
  document_line_id: string | null;
  /** State of the linked document now; it can be stopped after the match (DEC-148). */
  document_state: SalesDocument["state"] | null;
  qty: number;
  /** Empty until the goods are picked, as `picks`. */
  actual_grades: string[];
  /** Totals so far. `refused_qty` includes counted pieces of a departure recorded by mistake. */
  received_qty: number;
  refused_qty: number;
  lost_qty: number;
  picks: Pick9[];
}
export interface Pick9 {
  qc_release_id: string;
  location_id: string;
  qty: number | null;
  hidden_by_count: HiddenByCount;
}
export interface Shipment {
  shipment_id: string;
  shipment_no: string;
  customer_id: string;
  state: ShipmentState;
  planned_date: string | null;
  dispatched_at: string | null;
  dispatched_by: string | null;
  late_entry_reason: string | null;
  /** The newest delivery result; the masked name only from getShipment and only for who may confirm or correct. */
  delivery: { received_on: string; document_revision_id: string | null; receiver_name_masked: string | null; corrected: boolean } | null;
  lines: ShipmentLine[];
  row_version: number;
  /** Only in the answer of dispatchShipment. */
  warnings?: string[];
}
/** Net shipped = delivered + in transit; outstanding = ordered - net shipped. */
export interface Quantities9 {
  ordered_qty: number;
  in_transit_qty: number;
  delivered_qty: number;
  net_shipped_qty: number;
  outstanding_qty: number;
}
export interface OpenCommitment {
  serial_id: string;
  serial_number: string;
  order_id: string;
  order_line_id: string;
  customer_id: string;
  required_grade: string | null;
  requested_due_date: string | null;
  ordered_qty: number;
  planned_qty: number;
  quantities: Quantities9;
  /** What the store could give now, without a sales document. */
  dispatchable_qty: number | null;
  hidden_by_count: HiddenByCount;
}
export interface SalesDocumentLine {
  document_line_id: string;
  line_no: number;
  serial_id: string;
  qty: number;
  drawn_qty: number;
}
export interface SalesDocument {
  sales_document_id: string;
  source: "MANUAL" | "RAHKARAN_IMPORT";
  fiscal_year: string;
  document_no: string;
  document_no_raw: string;
  similar_document_ids: string[];
  customer_id: string;
  state: "ENTERED" | "MATCHED" | "CONFLICT" | "CANCELLED";
  lines: SalesDocumentLine[];
  entered_by: string;
  matched_by: string | null;
  row_version: number;
  /** Only in the answer of enterSalesDocument. */
  warnings?: string[];
}
export interface Eligibility {
  shipment_id: string;
  eligible: boolean;
  checked_at: string;
  findings: { shipment_line_id: string; reason: string }[];
  warnings: { shipment_line_id: string; warning: string }[];
  not_checked: string[];
}
export interface FgLocation {
  location_id: string;
  code: string;
  name_fa: string;
  kind: "STORAGE" | "QUARANTINE";
  status: "ACTIVE" | "RETIRED";
  row_version: number;
}

export interface DispatchSummary {
  open_shipments: number;
  complete_shipments: number;
  partial_shipments: number;
  quality_blocked_shipments: number;
  as_of: string;
}

// --- returns and the closing history of a serial
export type Disposition9 = "RELEASED" | "REWORK" | "SCRAP";
export interface DecidedPart {
  disposition: Disposition9;
  qty: number;
  new_qc_release_id: string | null;
}
export interface ReturnOutcome extends DecidedPart {
  to_location_id: string | null;
}
/** As the server tells it: the quantity is null while `hidden_by_count` of the return is set. */
export type Shown<T extends { qty: number }> = Omit<T, "qty"> & { qty: number | null };
export type ReturnOrigin = "REFUSED" | "AFTER_ACCEPTANCE" | "DISPATCH_ENTRY_ERROR" | "RECEIPT_ENTRY_ERROR" | "GRADE_ERROR";
export type ReturnState = "AUTHORIZED" | "RECEIVED_IN_QUARANTINE" | "REINSPECTED" | "CLOSED" | "CANCELLED";
export interface DispatchReturn {
  return_id: string;
  return_no: string;
  shipment_line_id: string | null;
  receipt_id: string | null;
  graded_release_id: string | null;
  serial_id: string;
  serial_number: string;
  origin: ReturnOrigin;
  qty: number | null;
  counted_qty: number | null;
  reason: string;
  state: ReturnState;
  authorized_by: string;
  received_by: string | null;
  /** What QC decided and the store has not posted yet; the close repeats it. */
  decided_parts: DecidedPart[];
  outcomes: Shown<ReturnOutcome>[];
  row_version: number;
  hidden_by_count: HiddenByCount;
}
export interface SerialCloseout {
  serial_id: string;
  serial_number: string;
  serial_status: string;
  quantities: Quantities9;
  open_returns: number;
  open_discrepancies: number;
  history: { seq: number; action: "CLOSE" | "REOPEN"; cause: string; net_shipped_qty: number; triggered_by: string; recorded_at: string }[];
}

// --- the store (page 26)
export interface FgSummary {
  receivable_qty: number | null;
  dispatchable_qty: number | null;
  open_discrepancies: number;
  receipts_today: number;
  matched_receipts: number;
  total_receipts: number;
  as_of: string;
  hidden_by_count: HiddenByCount;
}
export interface ReceivableRelease {
  qc_release_id: string;
  batch_id: string;
  serial_id: string;
  serial_number: string;
  actual_grade: string;
  released_qty: number | null;
  received_qty: number | null;
  receivable_qty: number | null;
  release_state: "ACTIVE" | "ON_HOLD" | "WITHDRAWN";
  hidden_by_count: HiddenByCount;
}
export const RECEIPT_STATES = ["RECEIVED", "ERP_MATCHED", "DISCREPANCY", "RETURNED"] as const;
export type ReceiptState = (typeof RECEIPT_STATES)[number];
export interface FgReceipt {
  receipt_id: string;
  receipt_no: string;
  qc_release_id: string;
  batch_id: string;
  serial_id: string;
  serial_number: string;
  actual_grade: string;
  released_qty: number | null;
  counted_qty: number | null;
  location_id: string;
  erp_document_ref: string | null;
  state: ReceiptState;
  counted_by: string;
  counted_at: string;
  erp_matched_by: string | null;
  row_version: number;
  hidden_by_count: HiddenByCount;
}
export interface FgDiscrepancy {
  discrepancy_id: string;
  qc_release_id: string;
  serial_id: string;
  serial_number: string;
  released_qty: number | null;
  counted_qty: number | null;
  state: "OPEN" | "RESOLVED";
  resolution: string | null;
  reason: string | null;
  resolved_by: string | null;
  row_version: number;
  hidden_by_count: HiddenByCount;
}
export interface FgStockRow {
  serial_id: string;
  serial_number: string;
  qc_release_id: string | null;
  return_id: string | null;
  actual_grade: string | null;
  location_id: string;
  on_hand_qty: number | null;
  picked_qty: number | null;
  dispatchable_qty: number | null;
  blocked_reasons: string[];
  hidden_by_count: HiddenByCount;
}
export interface FgLedgerEntry {
  entry_id: string;
  transaction_id: string;
  kind: string;
  serial_id: string;
  serial_number: string;
  qc_release_id: string | null;
  return_id: string | null;
  qty: number | null;
  from_location_id: string | null;
  to_location_id: string | null;
  shipment_line_id: string | null;
  reason: string | null;
  recorded_by: string;
  recorded_at: string;
  hidden_by_count: HiddenByCount;
}
export interface FgCountLine {
  line_id: string;
  serial_id: string;
  serial_number: string;
  qc_release_id: string;
  location_id: string;
  counted_qty: number | null;
  /** null = not shown to this person (blind count); never a zero. */
  expected_qty: number | null;
  hidden_by_count: HiddenByCount;
}
/** What a counter looks for: no quantity, by contract. */
export interface FgCountGoods {
  serial_id: string;
  serial_number: string;
  qc_release_id: string;
  actual_grade: string;
}
export interface FgCount {
  count_id: string;
  count_no: string;
  state: "OPEN" | "SUBMITTED" | "APPROVED" | "REJECTED" | "CANCELLED";
  location_id: string;
  lines: FgCountLine[];
  uncounted_release_ids: string[] | null;
  started_by: string;
  counted_by: string[];
  decided_by: string | null;
  cancelled_by: string | null;
  cancelled_at: string | null;
  cancel_reason: string | null;
  row_version: number;
}

// ------------------------------------------------------------------------------------------- guards
const texts = (v: unknown): v is string[] => Array.isArray(v) && v.every((x) => typeof x === "string");
const quantities = shape<Quantities9>("ordered_qty", "in_transit_qty", "delivered_qty", "net_shipped_qty", "outstanding_qty");
const shipmentLine = (v: unknown): v is ShipmentLine =>
  shape<ShipmentLine>("shipment_line_id", "line_no", "serial_id", "serial_number", "document_line_id", "document_state", "qty", "received_qty", "refused_qty", "lost_qty", "picks", "actual_grades")(v) && Array.isArray(v.picks) && texts(v.actual_grades);
const shipment = (v: unknown): v is Shipment =>
  shape<Shipment>("shipment_id", "shipment_no", "customer_id", "state", "planned_date", "dispatched_at", "delivery", "lines", "row_version")(v) && Array.isArray(v.lines) && v.lines.every(shipmentLine);
const commitment = (v: unknown): v is OpenCommitment =>
  shape<OpenCommitment>("serial_id", "serial_number", "customer_id", "ordered_qty", "planned_qty", "quantities", "dispatchable_qty", "hidden_by_count")(v) && quantities(v.quantities);
const goodsReturn = (v: unknown): v is DispatchReturn =>
  shape<DispatchReturn>("return_id", "return_no", "serial_id", "serial_number", "origin", "qty", "counted_qty", "state", "decided_parts", "outcomes", "hidden_by_count", "row_version")(v) && Array.isArray(v.decided_parts) && Array.isArray(v.outcomes);
const receipt = shape<FgReceipt>("receipt_id", "receipt_no", "qc_release_id", "serial_id", "serial_number", "actual_grade", "released_qty", "counted_qty", "location_id", "erp_document_ref", "state", "counted_by", "counted_at", "hidden_by_count", "row_version");
const discrepancy = shape<FgDiscrepancy>("discrepancy_id", "qc_release_id", "serial_id", "serial_number", "released_qty", "counted_qty", "state", "resolution", "hidden_by_count", "row_version");
const stockRow = (v: unknown): v is FgStockRow =>
  shape<FgStockRow>("serial_id", "serial_number", "qc_release_id", "return_id", "location_id", "on_hand_qty", "picked_qty", "dispatchable_qty", "blocked_reasons", "hidden_by_count")(v) && texts(v.blocked_reasons);
const release = shape<ReceivableRelease>("qc_release_id", "serial_id", "serial_number", "actual_grade", "released_qty", "received_qty", "receivable_qty", "release_state", "hidden_by_count");
const entry = shape<FgLedgerEntry>("entry_id", "kind", "serial_id", "serial_number", "qty", "recorded_at", "hidden_by_count");
const countLine = shape<FgCountLine>("line_id", "serial_id", "serial_number", "qc_release_id", "counted_qty", "expected_qty", "hidden_by_count");
const countGoods = shape<FgCountGoods>("serial_id", "serial_number", "qc_release_id", "actual_grade");
/** `expected_qty` and `uncounted_release_ids` have to be in the answer: missing is not the same as «not shown». */
const count = (v: unknown): v is FgCount =>
  shape<FgCount>("count_id", "count_no", "state", "location_id", "lines", "uncounted_release_ids", "started_by", "counted_by", "cancelled_by", "cancelled_at", "cancel_reason", "row_version")(v) && Array.isArray(v.lines) && v.lines.every(countLine) && texts(v.counted_by);
const document = (v: unknown): v is SalesDocument =>
  shape<SalesDocument>("sales_document_id", "fiscal_year", "document_no", "document_no_raw", "similar_document_ids", "customer_id", "state", "lines", "entered_by", "row_version")(v) && Array.isArray(v.lines);
const location = shape<FgLocation>("location_id", "code", "name_fa", "kind", "status", "row_version");

export const g9 = {
  shipment,
  shipmentPage: pageOf(shipment),
  commitmentPage: pageOf(commitment),
  document,
  documentPage: pageOf(document),
  location,
  locationPage: pageOf(location),
  /** An answer without `not_checked` is refused: "eligible" alone would hide what nobody checked. */
  eligibility: (v: unknown): v is Eligibility =>
    shape<Eligibility>("shipment_id", "eligible", "checked_at", "findings", "warnings", "not_checked")(v) && texts(v.not_checked) && Array.isArray(v.findings) && Array.isArray(v.warnings),
  dispatchSummary: shape<DispatchSummary>("open_shipments", "complete_shipments", "partial_shipments", "quality_blocked_shipments", "as_of"),
  goodsReturn,
  returnPage: pageOf(goodsReturn),
  closeout: (v: unknown): v is SerialCloseout =>
    shape<SerialCloseout>("serial_id", "serial_number", "serial_status", "quantities", "open_returns", "open_discrepancies", "history")(v) && quantities(v.quantities) && Array.isArray(v.history),
  fgSummary: shape<FgSummary>("receivable_qty", "dispatchable_qty", "open_discrepancies", "receipts_today", "matched_receipts", "total_receipts", "as_of", "hidden_by_count"),
  releasePage: pageOf(release),
  receipt,
  receiptPage: pageOf(receipt),
  discrepancy,
  discrepancyPage: pageOf(discrepancy),
  stockPage: pageOf(stockRow),
  ledgerPage: pageOf(entry),
  count,
  countPage: pageOf(count),
  countGoodsPage: pageOf(countGoods),
  posting: (v: unknown): v is { transaction_id: string; entries: FgLedgerEntry[] } =>
    shape<{ transaction_id: string; entries: FgLedgerEntry[] }>("transaction_id", "entries")(v) && Array.isArray(v.entries),
};

// ------------------------------------------------------------------------------------------- requests
export function get9<T>(path: string, guard: (v: unknown) => v is T, query?: Query, signal?: AbortSignal): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { query, signal });
}
export function send9<T>(method: Exclude<Method, "GET">, path: string, guard: (v: unknown) => v is T, body: unknown, key: string, ifMatch?: number): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { method, body, idempotencyKey: key, ifMatch });
}

/** One write as the user means it. `ifMatch` is not part of what the server compares for a repeated key. */
export interface Write9 {
  method: Exclude<Method, "GET">;
  path: string;
  body: unknown;
}
export const fingerprint = (w: Write9): string => JSON.stringify([w.method, w.path, w.body]);

/** A live shipment whose sales document was stopped or cancelled after the match: it must not look ready. */
export function documentStopped(s: Shipment): boolean {
  return s.state !== "CANCELLED" && s.lines.some((l) => l.document_state === "CONFLICT" || l.document_state === "CANCELLED");
}

/** The entry was refused and the first document with this number is stopped now (DEC-148). */
export function isDocumentConflict(e: unknown): boolean {
  return e instanceof ApiError && e.fieldErrors.some((f) => f.code === "ERP_DOCUMENT_CONFLICT");
}

/**
 * True when the outcome of the attempt is unknown, so the retry must carry the SAME Idempotency-Key: no answer (network),
 * a server fault, an answer that breaks the contract, or "the first request is still running". Every other refusal, a 412
 * included, is the stored answer of its key for 24 hours (INTEGRATION_NOTES §18.3, §19): the next attempt needs a new key.
 */
export function outcomeUnknown(e: unknown): boolean {
  if (!(e instanceof ApiError)) return true;
  if (e.kind !== "problem") return true;
  return (e.status !== null && e.status >= 500) || e.code === "IDEMPOTENCY_IN_PROGRESS";
}

export const K9 = {
  all: ["p9"] as const,
  shipments: ["p9", "shipments"] as const,
  commitments: ["p9", "commitments"] as const,
  documents: ["p9", "documents"] as const,
  locations: ["p9", "locations"] as const,
  returns: ["p9", "returns"] as const,
  closeout: ["p9", "closeout"] as const,
  store: ["p9", "store"] as const,
};

/** dispatch/commands.py ACTION. No migration seeds them yet: in the product nobody holds one, so everybody sees the
 * no-access state. Cosmetic here: the server checks every call. */
export const PERM9 = {
  shipmentRead: "dispatch.shipment.read",
  shipmentPlan: "dispatch.shipment.plan",
  matchDocument: "dispatch.shipment.match_document",
  documentEnter: "dispatch.document.enter",
  pick: "dispatch.shipment.pick",
  dispatch: "dispatch.shipment.dispatch",
  confirm: "dispatch.delivery.confirm",
  correct: "dispatch.delivery.correct",
  reconcile: "dispatch.shipment.reconcile",
  returnAuthorize: "dispatch.return.authorize",
  returnReceive: "dispatch.return.receive",
  stockRead: "fg.stock.read",
  locationManage: "fg.location.manage",
  receiptPost: "fg.receipt.post",
  receiptMatch: "fg.receipt.match_document",
  receiptReturn: "fg.receipt.return",
  discrepancyResolve: "fg.discrepancy.resolve",
  stockMove: "fg.stock.move",
  issueBlocked: "fg.stock.issue_blocked",
  countManage: "fg.count.manage",
  countApprove: "fg.count.approve",
  /** For the proof of a delivery (PHASE_01). */
  fileRead: "platform.document.read",
} as const;

/** Pieces of a departed line that nobody has answered for yet. */
export const onTheWay = (l: ShipmentLine): number => l.qty - l.received_qty - l.refused_qty - l.lost_qty;
/** The states of a shipment before its departure. */
export const isPlan = (s: Shipment): boolean => s.state === "DRAFT" || s.state === "DOCUMENT_MATCHED" || s.state === "PICKED";
export const hasLeft = (s: Shipment): boolean => !isPlan(s) && s.state !== "CANCELLED";
