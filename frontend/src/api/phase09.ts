// PHASE_09 operations, part A (docs/api/planned/phase-09.yaml, paths with x-aleekhan-status: routed; step 09.4) used by
// page 27 (09.5 part A): shipment plans up to "document matched", open commitments, Rahkaran sales issues (حواله) and the
// finished-goods locations. Nothing here moves stock; there is no price, tax or invoice field.
// What part A cannot answer is not in a body: the API names it in `not_available` / `not_checked`. The types keep it that
// way (the part B values are absent, never optional numbers), so a page cannot show a 0 in their place.
import { ApiError } from "./client";
import { apiRequest, type ApiResponse, type Method, type Query } from "./http";
import { pageOf, shape } from "./phase01";

export const SHIPMENT_STATES = ["DRAFT", "DOCUMENT_MATCHED", "PICKED", "DISPATCHED", "CUSTOMER_RECEIVED", "RETURN_PENDING", "RECONCILED", "CANCELLED"] as const;
export type ShipmentState = (typeof SHIPMENT_STATES)[number];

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
  /** Contract fields that the server cannot answer. Absent when all of them are in the answer. */
  not_available?: string[];
}
export interface Shipment {
  shipment_id: string;
  shipment_no: string;
  customer_id: string;
  state: ShipmentState;
  planned_date: string | null;
  lines: ShipmentLine[];
  row_version: number;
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
  not_available?: string[];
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

// ------------------------------------------------------------------------------------------- guards
const texts = (v: unknown): v is string[] => Array.isArray(v) && v.every((x) => typeof x === "string");
/** What is unknown is named; an answer that names nothing has to carry the value. */
const known = (v: object, field: string): boolean => ("not_available" in v ? texts(v.not_available) : field in v);
const shipmentLine = (v: unknown): v is ShipmentLine =>
  shape<ShipmentLine>("shipment_line_id", "line_no", "serial_id", "serial_number", "document_line_id", "document_state", "qty")(v) && known(v, "picks");
const shipment = (v: unknown): v is Shipment =>
  shape<Shipment>("shipment_id", "shipment_no", "customer_id", "state", "planned_date", "lines", "row_version")(v) && Array.isArray(v.lines) && v.lines.every(shipmentLine);
const commitment = (v: unknown): v is OpenCommitment =>
  shape<OpenCommitment>("serial_id", "serial_number", "customer_id", "ordered_qty", "planned_qty")(v) && known(v, "quantities");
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
    shape<Eligibility>("shipment_id", "eligible", "checked_at", "findings", "warnings", "not_checked")(v) && texts(v.not_checked) && Array.isArray(v.findings),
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
};

/** dispatch/commands.py PERMISSION. No migration seeds them yet: in the product nobody holds one, so everybody sees the
 * no-access state. Cosmetic here: the server checks every call. */
export const PERM9 = {
  shipmentRead: "dispatch.shipment.read",
  shipmentPlan: "dispatch.shipment.plan",
  matchDocument: "dispatch.shipment.match_document",
  documentEnter: "dispatch.document.enter",
  stockRead: "fg.stock.read",
  locationManage: "fg.location.manage",
} as const;
