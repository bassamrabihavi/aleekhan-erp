// PHASE_06 operations (docs/api/openapi-draft.yaml 0.20.0-draft; built in step 06.4) used by the UI of step 06.5: Rahkaran
// import profiles / batches / staging rows / findings / raw cells (page 43), source snapshots and the stale banner
// (WH-01, every page that shows official stock), reconciliation (page 44), locations / lots / ledger / availability /
// cycle counts (page 49), QA holds and lot grade (page 24, PHASE_06 part), separation / reservation / issue (page 18),
// GAP cases (page 19) and one requirement run (page 20). Types mirror the response schemas (backend
// platform_core/api/phase06/serializers.py); guards check the required keys of every body.
// Quantities are decimal TEXT end to end (never a JSON number); an unknown value is null and is shown as an honest
// state, never 0. No price, cost, tax or value field exists in any PHASE_06 schema (Gate; DEC-103 (a)).
import { apiRequest, type ApiResponse, type Query } from "./http";
import { pageOf, shape, type Page } from "./phase01";

export type { Page };

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);

// ------------------------------------------------------------------------------------------- snapshots
export type Freshness = "FRESH" | "STALE" | "UNKNOWN";
export interface SnapshotBanner {
  snapshot_id: string | null;
  as_of: string | null;
  freshness: Freshness;
  threshold_hours: string | null;
  threshold_basis: "PARAMETER" | "TECHNICAL_DEFAULT" | "OWNER_APPROVED" | "UNKNOWN";
  threshold_configured: boolean;
  flags: string[];
  blocked_by_decisions: string[];
}
export interface SourceSnapshot {
  source_snapshot_id: string;
  import_batch_id: string;
  source_code: string;
  file_sha256: string;
  as_of: string | null;
  status: "STAGED" | "ACCOUNTED" | "SUPERSEDED" | "REJECTED";
  freshness: Freshness;
  flags: string[];
  line_count: number;
  unmatched_line_count: number;
  balance_mismatch_count: number;
  control_totals: ControlTotal[];
  accounted_by: string | null;
  accounted_at: string | null;
  superseded_by_id: string | null;
  row_version: number;
}
export interface SnapshotPage extends Page<SourceSnapshot> {
  banner: SnapshotBanner;
}
export interface SnapshotLine {
  line_id: string;
  source_cell_ref: string;
  material_id: string | null;
  item_code_text: string;
  uom_label: string;
  uom: string | null;
  store_code_text: string | null;
  opening_qty: string | null;
  inbound_qty: string | null;
  outbound_qty: string | null;
  closing_qty: string | null;
  balance_check: string;
  match_status: string;
}
/** A control total of a batch / snapshot / reconciliation (per unit; never a money value). */
export type ControlTotal = Record<string, unknown>;

// ------------------------------------------------------------------------------------------- imports (43)
export interface HeaderMapping {
  source_header: string;
  target_field: string;
}
export interface UnitDeclaration {
  source_label: string;
  uom: string;
}
export interface ImportProfileRevision {
  import_profile_revision_id: string;
  import_profile_id: string;
  revision_no: number;
  sheet_name: string;
  header_row: number;
  header_mappings: HeaderMapping[];
  unit_declarations: UnitDeclaration[];
  status: "PROPOSED" | "APPROVED" | "REJECTED" | "RETIRED";
  change_reason: string | null;
  proposed_by: string | null;
  decided_by: string | null;
  decided_at: string | null;
  row_version: number;
}
export interface ImportProfile {
  import_profile_id: string;
  code: string;
  name_fa: string;
  source_code: string;
  target: string;
  status: "DRAFT" | "ACTIVE" | "RETIRED";
  current_revision_id: string | null;
  revisions?: ImportProfileRevision[];
  row_version: number;
}
export interface ImportBatch {
  import_batch_id: string;
  source_code: string;
  source_snapshot_id: string | null;
  file_sha256: string;
  byte_size: number;
  original_name: string;
  status: string;
  source_as_of: string | null;
  received_at: string;
  row_count: number;
  error_row_count: number;
  finding_count: number;
  control_totals: ControlTotal[];
  row_version: number;
}
export interface ImportFinding {
  kind: string;
  severity: "ERROR" | "WARNING" | "INFO";
  row_count: number;
  cell_refs: string[];
  cell_refs_truncated: boolean;
}
export interface StagingRow {
  row_no: number;
  source_cell_ref: string;
  status: string;
  error_codes: string[];
  mapped: Record<string, string | null>;
  uom: string | null;
}
/** One imported cell as stored (DEC-101 (a) APPROVED): raw value, type, formula text and cached value unchanged;
 * a formula is never evaluated. Only integration.raw_cell.read holders (data-integration officer, warehouse manager,
 * owner) receive it. */
export interface RawCell {
  sheet_name?: string;
  cell_ref?: string;
  cell_type?: string;
  raw_value?: string | null;
  formula_text?: string | null;
  cached_value?: string | null;
  [k: string]: unknown;
}
export interface RawCellPage {
  items: RawCell[];
  offset: number;
  limit: number;
  next_offset: number | null;
}

// ------------------------------------------------------------------------------------------- reconciliation (44)
export interface Reconciliation {
  reconciliation_id: string;
  source_snapshot_id: string;
  snapshot_as_of: string | null;
  operational_as_of: string;
  status: "OPEN" | "SIGNED_OFF" | "CANCELLED";
  open_finding_count: number;
  finding_count: number;
  control_totals: ControlTotal[];
  created_by: string | null;
  signed_off_by: string | null;
  signed_off_at: string | null;
  row_version: number;
}
export interface Finding {
  reconciliation_finding_id: string;
  reconciliation_id: string;
  material_id: string | null;
  entity_reference: string;
  erp_value: string | null;
  operational_value: string | null;
  uom: string | null;
  difference: string | null;
  status: "OPEN" | "DECIDED";
  resolution_type: string | null;
  evidence_document_id: string | null;
  task_id: string | null;
  decided_by: string | null;
  decided_at: string | null;
  note: string | null;
  row_version: number;
}

// ------------------------------------------------------------------------------------------- stock (49)
export interface WarehouseLocation {
  warehouse_location_id: string;
  code: string;
  name_fa: string;
  kind: "WAREHOUSE" | "ZONE" | "RACK" | "BIN";
  parent_id: string | null;
  is_quarantine_area: boolean;
  status: "ACTIVE" | "RETIRED";
  row_version: number;
}
export interface LotBalance {
  location_id: string;
  on_hand_qty: string;
  reserved_qty: string;
}
export interface MaterialLot {
  material_lot_id: string;
  material_id: string;
  lot_no: string;
  lot_kind: "LOT" | "ROLL" | "REMNANT" | "UNLOTTED";
  parent_lot_id: string | null;
  uom: string;
  quality_status: "QUARANTINE" | "RELEASED" | "ON_HOLD" | "REJECTED";
  grade_text: string | null;
  expiry_date: string | null;
  owner_kind: string;
  owner_customer_id: string | null;
  nominal_qty: string | null;
  usable_qty: string | null;
  on_hand_qty: string;
  reserved_qty: string;
  available_qty: string | null;
  balances: LotBalance[];
  receipt_id: string | null;
  physical_tag: string | null;
  /** The mark «بدون استاندارد» (DEC-156); null: Quality is not connected, nobody can tell. */
  without_standard: boolean | null;
  row_version: number;
}
export interface LedgerEntry {
  entry_id: string;
  transaction_id: string;
  kind: string;
  material_id: string;
  material_lot_id: string;
  qty: string;
  uom: string;
  from_location_id: string | null;
  to_location_id: string | null;
  serial_id: string | null;
  cycle_count_id: string | null;
  source_snapshot_id: string | null;
  reason: string | null;
  occurred_at: string;
  recorded_by: string | null;
}
export interface Availability {
  material_id: string;
  balances: { lot_id: string; location_id: string; quality_status: string; on_hand_qty: string; reserved_qty: string; free_qty: string; uom: string }[];
  snapshot: SnapshotBanner;
}
export interface CountLine {
  count_line_id: string;
  material_id: string;
  material_lot_id: string | null;
  location_id: string;
  counted_qty: string;
  uom: string;
  expected_qty: string | null;
  variance_qty: string | null;
  counted_by: string | null;
  counted_at: string;
}
export interface CycleCount {
  cycle_count_id: string;
  count_no: string;
  kind: "OPENING" | "CYCLE" | "AD_HOC";
  status: "OPEN" | "SUBMITTED" | "APPROVED" | "REJECTED" | "CANCELLED";
  blind: boolean;
  scope_location_id: string | null;
  scope_material_ids: string[];
  lines: CountLine[];
  created_by: string | null;
  approved_by: string | null;
  approved_at: string | null;
  row_version: number;
}

// ------------------------------------------------------------------------------------------- QA (24)
export interface QualityHold {
  quality_hold_id: string;
  material_lot_id: string;
  kind: "INCOMING_QUARANTINE" | "QUALITY_HOLD";
  status: "ACTIVE" | "RELEASED" | "LOT_REJECTED";
  reason: string;
  applied_by: string | null;
  applied_at: string;
  released_by: string | null;
  released_at: string | null;
  release_note: string | null;
  row_version: number;
}

// ------------------------------------------------------------------------------------------- separation (18)
export interface SeparationLine {
  separation_line_id: string;
  material_id: string;
  material_role: string;
  required_qty: string;
  uom: string;
  bom_qty: string;
  bom_uom: string;
  conversion_check: string;
  reserved_qty: string;
  issued_qty: string;
  shortage_qty: string;
  state: string;
  gap_case_id: string | null;
  reservation_ids: string[];
}
export interface Separation {
  separation_id: string;
  separation_no: string;
  serial_id: string;
  technical_package_id: string;
  bom_revision_id: string;
  required_grade_text: string | null;
  status: "OPEN" | "CLOSED" | "CANCELLED";
  lines: SeparationLine[];
  requested_by: string | null;
  row_version: number;
}
export interface Reservation {
  reservation_id: string;
  separation_id: string;
  separation_line_id: string;
  serial_id: string;
  material_id: string;
  material_lot_id: string;
  location_id: string;
  qty: string;
  issued_qty: string;
  uom: string;
  state: string;
  suspended: boolean;
  row_version: number;
}

// ------------------------------------------------------------------------------------------- GAP (19)
export interface EtaRevision {
  eta_revision_id: string;
  supply_order_id: string;
  eta: string;
  basis: string;
  reason: string;
  recorded_at: string;
}
export interface GapCase {
  gap_case_id: string;
  gap_no: string;
  serial_id: string;
  material_id: string;
  separation_line_id: string | null;
  qty_original: string;
  qty_open: string;
  uom: string;
  state: "OPEN" | "REFERRED_TO_SUPPLY" | "SUPPLY_ANNOUNCED" | "CLOSED" | "CANCELLED";
  latest_eta: string | null;
  eta_revision_count: number;
  eta_history: EtaRevision[];
  receipt_allocations: { gap_case_id: string; receipt_id: string; qty: string }[];
  supply_order_ids: string[];
  raised_by: string | null;
  closed_by: string | null;
  closed_at: string | null;
  close_reason: string | null;
  row_version: number;
}

/** 06.8 GAP allocation (DEC-098 (a)): a posted receipt entry that may still lower a GAP (listGapReceiptCandidates). */
export interface GapReceiptCandidate {
  receipt_id: string;
  receipt_no: string;
  receipt_entry_id: string;
  material_lot_id: string;
  lot_no: string;
  received_at: string;
  qty_received: string;
  qty_allocated: string;
  qty_unallocated: string;
  uom: string;
  /** DEC-096 (a) exact match: why the allocation would be refused (grade / owner), null when it may be allocated. */
  refusal: "LOT_MATERIAL_MISMATCH" | "LOT_GRADE_INELIGIBLE" | "LOT_OWNER_INELIGIBLE" | null;
}

// ------------------------------------------------------------------------------------------- requirement run (20)
export interface RequirementRow {
  material_id: string;
  uom: string;
  required_grade_text: string | null;
  gross_qty: string;
  forecast_consumed_qty: string;
  eligible_stock_qty: string;
  reserved_qty: string;
  open_supply_qty: string;
  net_qty: string;
  coverage: string;
  problems: string[];
}
export interface RequirementRun {
  requirement_run_id: string;
  program_version_id: string | null;
  source_snapshot_id: string | null;
  computed_at: string;
  demand_as_of: string;
  stock_as_of: string;
  snapshot_as_of: string | null;
  rule_version: string;
  rows: RequirementRow[];
  uncovered: { forecast_line_id: string | null; serial_id: string | null; reason: string }[];
}

// ------------------------------------------------------------------------------------------- guards
const banner = (v: unknown): v is SnapshotBanner => shape<SnapshotBanner>("freshness", "threshold_basis", "flags", "blocked_by_decisions")(v) && Array.isArray(v.flags);
const snapshot = shape<SourceSnapshot>("source_snapshot_id", "status", "freshness", "line_count", "row_version");
const profile = shape<ImportProfile>("import_profile_id", "code", "name_fa", "status", "current_revision_id", "row_version");
const revision = shape<ImportProfileRevision>("import_profile_revision_id", "revision_no", "header_mappings", "status", "row_version");
const batch = shape<ImportBatch>("import_batch_id", "status", "received_at", "row_count", "error_row_count", "row_version");
const recon = shape<Reconciliation>("reconciliation_id", "source_snapshot_id", "status", "open_finding_count", "control_totals", "row_version");
const finding = shape<Finding>("reconciliation_finding_id", "entity_reference", "status", "row_version");
const location = shape<WarehouseLocation>("warehouse_location_id", "code", "kind", "status");
const lot = shape<MaterialLot>("material_lot_id", "material_id", "lot_no", "quality_status", "on_hand_qty", "reserved_qty", "balances", "row_version");
const entry = shape<LedgerEntry>("entry_id", "kind", "material_lot_id", "qty", "occurred_at");
const count = shape<CycleCount>("cycle_count_id", "count_no", "kind", "status", "lines", "row_version");
const hold = shape<QualityHold>("quality_hold_id", "material_lot_id", "kind", "status", "row_version");
const separation = (v: unknown): v is Separation => shape<Separation>("separation_id", "separation_no", "serial_id", "status", "lines", "row_version")(v) && Array.isArray(v.lines);
const reservation = shape<Reservation>("reservation_id", "separation_id", "material_lot_id", "qty", "state", "row_version");
const gap = shape<GapCase>("gap_case_id", "gap_no", "material_id", "qty_open", "state", "eta_history", "row_version");

export const g6 = {
  banner,
  snapshot,
  snapshotPage: (v: unknown): v is SnapshotPage => pageOf(snapshot)(v) && isObj(v) && banner(v.banner),
  snapshotLinePage: pageOf(shape<SnapshotLine>("line_id", "item_code_text", "match_status")),
  profile,
  profilePage: pageOf(profile),
  revision,
  batch,
  batchPage: pageOf(batch),
  findings: (v: unknown): v is { items: ImportFinding[] } => isObj(v) && Array.isArray(v.items),
  stagingPage: pageOf(shape<StagingRow>("row_no", "status", "mapped")),
  rawCells: (v: unknown): v is RawCellPage => isObj(v) && Array.isArray(v.items) && typeof v.offset === "number",
  recon,
  reconPage: pageOf(recon),
  finding,
  findingPage: pageOf(finding),
  location,
  locationPage: pageOf(location),
  lot,
  lotPage: pageOf(lot),
  entryPage: pageOf(entry),
  availability: (v: unknown): v is Availability => isObj(v) && Array.isArray(v.balances) && banner(v.snapshot),
  count,
  countPage: pageOf(count),
  hold,
  holdPage: pageOf(hold),
  separation,
  separationPage: pageOf(separation),
  reservation,
  reservationPage: pageOf(reservation),
  gap,
  gapPage: pageOf(gap),
  gapCandidates: (v: unknown): v is { items: GapReceiptCandidate[] } =>
    isObj(v) && Array.isArray(v.items) && v.items.every(shape<GapReceiptCandidate>("receipt_entry_id", "receipt_no", "qty_unallocated", "uom")),
  run: (v: unknown): v is RequirementRun => shape<RequirementRun>("requirement_run_id", "rows", "computed_at")(v) && Array.isArray(v.rows),
  posting: (v: unknown): v is Obj => isObj(v) && typeof v.transaction_id === "string",
  receipt: (v: unknown): v is Obj => isObj(v) && typeof v.receipt_id === "string" && Array.isArray(v.lots),
  any: (v: unknown): v is Obj => isObj(v),
};

// ------------------------------------------------------------------------------------------- requests
export function get6<T>(path: string, guard: (v: unknown) => v is T, query?: Query, signal?: AbortSignal): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { query, signal });
}
/** POST mutation: Idempotency-Key always; If-Match when a row version is given. */
export function send6<T>(path: string, guard: (v: unknown) => v is T, body: unknown, key: string, ifMatch?: number | null): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { method: "POST", body, idempotencyKey: key, ifMatch });
}

/** Query keys of the PHASE_06 pages (all under "p6": one invalidation refreshes them together). */
export const K6 = {
  all: ["p6"] as const,
  snapshots: ["p6", "snapshots"] as const,
  imports: ["p6", "imports"] as const,
  recon: ["p6", "recon"] as const,
  stock: ["p6", "stock"] as const,
  qa: ["p6", "qa"] as const,
  separations: ["p6", "separations"] as const,
  gaps: ["p6", "gaps"] as const,
  requirements: ["p6", "requirements"] as const,
  ref: ["p6", "ref"] as const,
};

/** Matrix v6.0 actions (DEC-094 APPROVED, migration 0054; v6.1 grants, migration 0060). Cosmetic in the UI: the
 * server re-checks every call. */
export const PERM6 = {
  snapshotRead: "warehouse.snapshot.read",
  snapshotAccount: "warehouse.snapshot.account",
  importRead: "integration.import.read",
  importUpload: "integration.import.upload",
  profileManage: "integration.import_profile.manage",
  profileApprove: "integration.import_profile.approve",
  rawCellRead: "integration.raw_cell.read",
  reconRead: "integration.reconciliation.read",
  reconManage: "integration.reconciliation.manage",
  reconSignoff: "integration.reconciliation.signoff",
  stockRead: "warehouse.stock.read",
  locationManage: "warehouse.location.manage",
  receiptPost: "warehouse.receipt.post",
  stockMove: "warehouse.stock.move",
  issuePost: "warehouse.issue.post",
  openingPost: "warehouse.opening.post",
  countManage: "warehouse.count.manage",
  countApprove: "warehouse.count.approve",
  holdRead: "qa.material_hold.read",
  holdApply: "qa.material_hold.apply",
  holdRelease: "qa.material_hold.release",
  gradeSet: "qa.material_grade.set",
  reservationRead: "warehouse.reservation.read",
  reservationRequest: "warehouse.reservation.request",
  reservationConfirm: "warehouse.reservation.confirm",
  gapRead: "warehouse.gap.read",
  gapManage: "warehouse.gap.manage",
  gapClose: "warehouse.gap.close",
  /** matrix v6.2 (0061, DEC-098 (a)): the warehouse manager only. */
  gapCancel: "warehouse.gap.cancel",
  requirementRead: "supply.requirement.read",
  requirementRun: "supply.requirement.run",
} as const;

// ------------------------------------------------------------------------------------------- gating (one source)
// THE single source of the PHASE_06 gating in the UI (06.8 UI wiring): every closed / open state, note and reason of
// the pages is derived from the three tables below, so a page can never disagree with another or drift from the
// backend. They mirror the backend exactly and are pinned against the contract markers by src/phase06.gating.test.ts:
//   DECISIONS6   = warehouse/gates.py DECISION_STATE + engine/rules.py _APPROVED_RULE_DECISIONS (reviewed registry);
//   OPERATION_GATES6 = warehouse/gates.py OPERATION_GATES (every decision an operation's rule gate needs);
//   WITHHELD6    = migration 0061 STILL_WITHHELD (matrix v6.2 permissions granted to nobody) without
//                  qa.material_hold.release, which matrix v8.0 grants to the quality manager (DEC-143).
// The server stays the authority: an open action is a real call, a closed one still answers 409 RULE_NOT_APPROVED.

/** State of each decision named by a PHASE_06 rule gate. APPROVED opens its gate line; OPEN keeps it closed. */
export const DECISIONS6: Readonly<Record<string, { state: "APPROVED" | "OPEN"; option?: string; decided?: string }>> = {
  "DEC-015": { state: "APPROVED", option: "a", decided: "2026-12-23" },
  "DEC-016": { state: "APPROVED", option: "c", decided: "2026-12-23" },
  "DEC-017": { state: "APPROVED", option: "b", decided: "2026-12-24" },
  "DEC-095": { state: "APPROVED", option: "c", decided: "2026-12-22" },
  "DEC-096": { state: "APPROVED", option: "a", decided: "2026-12-24" },
  "DEC-097": { state: "APPROVED", option: "a", decided: "2026-12-23" },
  "DEC-098": { state: "APPROVED", option: "a", decided: "2026-12-24" },
  "DEC-101": { state: "APPROVED", option: "a", decided: "2026-12-24" },
  "DEC-106": { state: "APPROVED", option: "a", decided: "2026-12-24" },
};

/** warehouse/gates.py OPERATION_GATES: the decisions every engine operation's rule gate requires (order kept). */
export const OPERATION_GATES6: Readonly<Record<string, readonly string[]>> = {
  postMaterialReceipt: ["DEC-015", "DEC-017"],
  postMaterialReturn: ["DEC-015"],
  postOpeningBalance: ["DEC-015", "DEC-095"],
  reverseEntry: ["DEC-015"],
  approveCountAdjustment: ["DEC-015"],
  releaseQualityHold: ["DEC-015"],
  reserveSeparation: ["DEC-015", "DEC-017", "DEC-097", "DEC-096"],
  issueSeparation: ["DEC-015"],
  getWarehouseAvailability: ["DEC-015"],
  accountSourceSnapshot: ["DEC-016"],
  createReconciliation: ["DEC-015", "DEC-016"],
  startRequirementRun: ["DEC-015", "DEC-017", "DEC-106"],
  setLotGrade: ["DEC-096"],
  closeGapCase: ["DEC-098"],
  cancelGapCase: ["DEC-098"],
  allocateGapReceipt: ["DEC-098", "DEC-096"],
  listRawCells: ["DEC-101"],
};

const gatesWhere = (want: "APPROVED" | "OPEN"): Readonly<Record<string, readonly string[]>> =>
  Object.fromEntries(
    Object.entries(OPERATION_GATES6)
      .map(([op, ds]) => [op, ds.filter((d) => (DECISIONS6[d]?.state ?? "OPEN") === want)] as const)
      .filter(([, ds]) => ds.length > 0),
  );

/** The rule gates still CLOSED (derived): operation -> its decisions that are not approved. An operation that is
 * not listed has an open gate (contract 0.20.0-draft `x-aleekhan-blocked-by`; 06.8 final wiring: none left). */
export const GATED6: Readonly<Record<string, readonly string[]>> = gatesWhere("OPEN");

/** The approved decisions each operation implements (derived; contract `x-aleekhan-decided-by` minus DEC-094). */
export const DECIDED6: Readonly<Record<string, readonly string[]>> = gatesWhere("APPROVED");

/** True when an operation's rule gate is open (every decision it needs is approved). */
export function gateOpen(operation: string): boolean {
  return (GATED6[operation] ?? []).length === 0;
}

/** Matrix v6.2 permissions granted to NOBODY (migration 0061 STILL_WITHHELD, less the hold release: matrix v8.0
 * grants it to the quality manager, DEC-143): what holds each one and the Persian
 * reason shown on its disabled action. warehouse.issue.post and warehouse.opening.post were granted by v6.1 (0060),
 * warehouse.receipt.post by v6.2 (0061, DEC-017 (b) APPROVED: warehouse officer / manager). The requirement run stays
 * withheld because its only operation is PLANNED (not routed). */
export const WITHHELD6: Readonly<Record<string, { decisions: readonly string[]; reason: string }>> = {
  [PERM6.requirementRun]: { decisions: [], reason: "تا ساخت اجرای نیاز؛ سرهم‌کردن ورودی از پایگاه داده هنوز ساخته نشده است" },
};

/** The reason of an action behind a WITHHELD permission of matrix v6.2, or null when the permission is not withheld. */
export function withheldReason(perm: string): string | null {
  const w = WITHHELD6[perm];
  return w ? "این کار هنوز به هیچ نقشی واگذار نشده است." : null;
}

/** Operations of 0.20.0-draft that stay PLANNED (not routed; x-aleekhan-planned-reason): the UI never offers them as
 * working and never shows sample data in their place. */
export const PLANNED6: Readonly<Record<string, string>> = {
  listRequirementRuns: "فهرست اجراهای نیاز هنوز ساخته نشده است: سرهم‌کردن ورودی (تقاضا، BOM و موجودی) از پایگاه داده آماده نیست.",
  startRequirementRun: "شروع اجرای نیاز هنوز ساخته نشده است: سرهم‌کردن ورودی از پایگاه داده آماده نیست (قاعده نیاز خالص DEC-106 مصوب است).",
  createPurchaseRequisition: "درخواست خرید به موتور تأمین DEC-104 نیاز دارد که هنوز ساخته نشده است.",
  listSupplyOrders: "سفارش تأمین، وعده (ETA) و اعلام تحویل به موتور تأمین DEC-104 نیاز دارد که هنوز ساخته نشده است.",
  validateImportBatch: "اعتبارسنجی دوباره دسته جدا ساخته نشده است؛ ورود فایل در یک گام اعتبارسنجی می‌شود.",
  requestErpAdjustment: "درخواست اصلاح در راهکاران مسیر کار (task engine) ندارد و هنوز ساخته نشده است.",
  updateWarehouseLocation: "تغییر نام یا جابه‌جایی مکان قاعده ندارد و هنوز ساخته نشده است.",
  compareSuppliers: "مقایسه تأمین‌کنندگان به قیمت نیاز دارد و در فاز ۶ رد شده است (N6-10)؛ فاز ۱۰ با دسترسی فیلدی.",
};
