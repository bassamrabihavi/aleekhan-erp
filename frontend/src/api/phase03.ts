// PHASE_03 operations (docs/api/openapi-draft.yaml 0.10.0-draft, API_RUNTIME §17) used by the UI of step 03.5:
// DXF extraction and die candidates (page 7), die registry and die codes (8, 9), tool fabrication / toolroom (10),
// cliches (11, 12), jigs (13), skiving (14) and technical packages (17). Types mirror the response schemas
// (backend platform_core/api/phase03/serializers.py); guards check the required keys of every body. Die codes are
// 14-character strings end to end; millimetre values are decimal TEXT (never a JSON number); a figure that a later
// phase or an open decision owns is an explicit marker (`unavailable`, `at_risk`), never a zero.
import { apiRequest, type ApiResponse, type Query } from "./http";
import { pageOf, shape, type Page } from "./phase01";

export type { Page };

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);

export interface Unavailable {
  section: string;
  phase: string;
}
/** An open decision marker (DEC-067: the at-risk rule of a fabrication request is not decided). */
export interface NotDecided {
  status: "RULE_NOT_APPROVED";
  decision_id: string;
}
export interface PhysicalSummary {
  copies_total: number;
  copies_available: number;
  copies_quarantined: number;
  copies_issued: number;
  copies_under_repair: number;
  copies_missing: number;
  copies_scrapped: number;
  locations: { location_id: string; code: string; copies: number }[];
  as_of: string;
}
export interface Provenance {
  source_system?: string;
  source_ref?: string | null;
  import_batch_id?: string | null;
  [k: string]: unknown;
}
interface RevisionBase {
  revision_no: number;
  parent_revision_id: string | null;
  change_reason: string | null;
  status: string;
  submitted_by: string | null;
  submitted_at: string | null;
  decided_by: string | null;
  decided_at: string | null;
  decision_reason: string | null;
  created_by: string | null;
  created_at: string;
  row_version: number;
}

// --------------------------------------------------------------------------------------------- DXF
export interface DxfArtifact {
  dxf_artifact_id: string;
  document_revision_id: string;
  sha256: string;
  original_name: string;
  aliases: string[];
  purpose: string;
  style_revision_id: string | null;
  filename_version_hint: string | null;
  dxf_version: string | null;
  insunits_code: number | null;
  source_unit: string;
  status: string;
  approved_by: string | null;
  approved_at: string | null;
  rejected_reason: string | null;
  registered_by: string | null;
  registered_at: string;
  row_version: number;
}
export interface ExtractionRun {
  extraction_run_id: string;
  dxf_artifact_id: string;
  source_sha256: string;
  rule_version: string;
  parser_version: string;
  state: string;
  entity_count: number | null;
  candidate_count: number | null;
  warnings: { code: string; count: number }[];
  coverage_note: string | null;
  error_code: string | null;
  /** DEC-073 (a) PROVISIONAL: attempt 1..3; the FAILED run this attempt re-queues (null for attempt 1). */
  attempt_no?: number;
  retry_of_id?: string | null;
  requested_at: string;
  started_at: string | null;
  finished_at: string | null;
  row_version: number;
}
export interface DieCandidate {
  die_candidate_id: string;
  extraction_run_id: string;
  dxf_artifact_id: string;
  group_index: number;
  source_entity_handles: string[];
  source_aci_color: number | null;
  source_layer: string;
  geometry_types: string[];
  member_count: number;
  bounding_box: { min_x: string | null; min_y: string | null; max_x: string | null; max_y: string | null; unit: string };
  extracted_text_raw: string[];
  candidate_name_normalized: string;
  warnings: string[];
  status: string;
  triage_decision: string | null;
  linked_die_id: string | null;
  linked_die_code: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  review_reason: string | null;
  row_version: number;
}
export interface SimilarDies {
  die_candidate_id: string;
  basis: string;
  items: { die_id: string; die_name: string; status: string; material: string; product_id: string | null; die_code: string | null }[];
  truncated: boolean;
}
export interface DxfCounts {
  artifacts: { total: number; by_status: Record<string, number> };
  runs: { total: number; by_state: Record<string, number> };
  candidates: { total: number; by_status: Record<string, number> };
  die_codes_reserved: { available: boolean; count: number | null; decision_id: string | null };
  as_of: string;
}

// -------------------------------------------------------------------------------------------- dies
export interface Die {
  die_id: string;
  die_name: string;
  material: string;
  product_id: string | null;
  product_no: string | null;
  product_ref_raw: string;
  description_fa: string;
  description_original: string;
  status: string;
  current_revision_id: string | null;
  code_namespace: "die_code";
  die_code: string | null;
  die_code_id: string | null;
  code_status: string;
  physical_summary: PhysicalSummary | null;
  created_at: string;
  row_version: number;
  unavailable?: Unavailable[];
}
export interface DieRevision extends RevisionBase {
  die_revision_id: string;
  die_id: string;
  dxf_artifact_id: string | null;
  geometry_fingerprint: string | null;
  length_mm: string | null;
  width_mm: string | null;
  tolerance_mm: string | null;
}
export interface DieCompatibility {
  die_compatibility_id: string;
  die_id: string;
  product_id: string;
  style_id: string | null;
  style_revision_id: string | null;
  status: string;
  reason: string | null;
  decided_by: string | null;
  decided_at: string | null;
  created_at: string;
  row_version: number;
}
export interface DieCode {
  die_code_id: string;
  code: string;
  code_namespace: "die_code";
  die_id: string | null;
  product_id: string | null;
  material: string;
  status: string;
  legacy_exception: boolean;
  issued_by: string | null;
  issued_at: string | null;
  confirmed_by: string | null;
  confirmed_at: string | null;
  cancel_reason: string | null;
  reissue_of: string | null;
  reissue_reason: string | null;
  row_version: number;
}
export interface DieCodeWarning {
  code: string;
  message_fa: string;
  die_code_ids: string[];
  codes: string[];
}
export interface DieCodeIssue {
  die_code: DieCode;
  warnings: DieCodeWarning[];
}
/** 03.6: when a read-only legacy workbook import was applied (server console import). */
export interface LegacyImportStamp {
  batch_id: string;
  applied_at: string | null;
  source_as_of: string | null;
}
export interface DieCounts {
  dies: { total: number; by_status: Record<string, number> };
  with_live_code: number;
  without_code: number;
  tracker: { entries: number; with_both_descriptions: number; descriptions_differ: number; last_import?: LegacyImportStamp | null };
  physical: { dies_with_copies: number; as_of: string | null };
  die_code_rule: { active: boolean; decision_id: string };
  as_of: string;
}
export interface DieCodeRule {
  die_code_rule_id: string;
  revision_no: number;
  status: string;
  decision_id: string | null;
  golden_total: number | null;
  golden_matched: number | null;
  activated_at: string | null;
  row_version: number;
}

// ----------------------------------------------------------------------------------------- cliches
export interface Cliche {
  cliche_id: string;
  cliche_code: string;
  brand_id: string | null;
  brand_label: string;
  abbreviation: string;
  model_label: string;
  size_label: string;
  source_row_count: number | null;
  length_mm: string | null;
  width_mm: string | null;
  source_dim_unit: string;
  source_length: string | null;
  source_width: string | null;
  status: string;
  current_revision_id: string | null;
  open_conflict_id: string | null;
  physical_summary: PhysicalSummary | null;
  provenance: Provenance;
  created_at: string;
  row_version: number;
  unavailable?: Unavailable[];
}
export interface ClicheRevision extends RevisionBase {
  cliche_revision_id: string;
  cliche_id: string;
  artwork_document_revision_id: string | null;
  placement_dxf_artifact_id: string | null;
  placement_note: string | null;
  print_colour_ref: string | null;
  length_mm: string | null;
  width_mm: string | null;
  customer_approval: string;
  last_artwork_decision: { decision: string; decided_by: string; decided_at: string; evidence_document_revision_id: string | null } | null;
}
export interface ClicheConflict {
  cliche_conflict_id: string;
  cliche_code: string;
  kind: string;
  differences: string[];
  status: string;
  raised_by_system: boolean;
  resolution: string | null;
  resolution_note: string | null;
  variants: { cliche_id: string; cliche_code: string; status: string; brand_label: string; length_mm: string | null; width_mm: string | null; size_label: string }[];
  created_at: string;
  row_version: number;
}
export interface ClicheCounts {
  cliches: { total: number; by_status: Record<string, number> };
  duplicate_codes: number;
  open_conflicts: number;
  without_physical_count: number;
  last_import?: LegacyImportStamp | null;
  as_of: string;
}

// ------------------------------------------------------------------------------------ jig, skiving
export interface Jig {
  jig_id: string;
  jig_type: string;
  name_fa: string;
  style_revision_id: string;
  current_revision_id: string | null;
  status: string;
  review_reason: string | null;
  physical_summary: PhysicalSummary | null;
  created_at: string;
  row_version: number;
}
export interface JigRevision extends RevisionBase {
  jig_revision_id: string;
  jig_id: string;
  dxf_artifact_id: string | null;
  pattern_dxf_artifact_id: string | null;
}
export interface JigCounts {
  jigs: { total: number; by_status: Record<string, number>; by_type: Record<string, number> };
  ready_for_line: number;
  awaiting_approval: number;
  as_of: string;
}
export interface SkivingPlan {
  skiving_plan_id: string;
  style_revision_id: string;
  piece_label: string;
  material_ref: string;
  current_revision_id: string | null;
  current_region_count: number | null;
  status: string;
  review_reason: string | null;
  created_at: string;
  row_version: number;
}
export interface SkivingRegion {
  seq: number;
  region_label: string;
  edge_ref: string;
  skiving_kind: string;
  target_f_label: string | null;
  target_thickness_mm: string | null;
  width_mm: string | null;
  machine_ref: string;
  direction: string;
  reason: string | null;
}
export interface SkivingRevision extends RevisionBase {
  skiving_revision_id: string;
  skiving_plan_id: string;
  dxf_artifact_id: string | null;
  regions: SkivingRegion[];
}

// -------------------------------------------------------------------------------------- packages
export interface ReleaseLock {
  locked: boolean;
  reason: string;
  decision_id: string;
  message_fa: string;
}
export interface PackageItem {
  package_item_id: string;
  item_kind: string;
  ref_id: string | null;
  availability: string;
}
export interface TechnicalPackage {
  technical_package_id: string;
  package_no: string;
  style_revision_id: string;
  revision_no: number;
  parent_package_id: string | null;
  status: string;
  items: PackageItem[];
  submitted_at: string | null;
  decided_by: string | null;
  decided_at: string | null;
  decision_reason: string | null;
  released_by: string | null;
  released_at: string | null;
  /** REV-0431: the BOM / OPC revision the release pinned (null before the release; optional = additive). */
  released_bom_revision_id?: string | null;
  released_opc_revision_id?: string | null;
  release_lock: ReleaseLock;
  created_by: string | null;
  created_at: string;
  row_version: number;
}
export interface PackageCheck {
  technical_package_id: string;
  ready: boolean;
  problems: { code: string; item_kind: string | null; ref_id: string | null }[];
}

// ----------------------------------------------------------------------------------- fabrication
export interface FabricationSummary {
  fabrication_request_id: string;
  request_no: string;
  tool_kind: string;
  tool_id: string;
  revision_id: string | null;
  need_type: string;
  quantity: number;
  needed_by: string | null;
  status: string;
  stage: number | null;
  supplier_ref: string | null;
  received_quantity: number;
  quarantined_quantity: number;
  requested_by: string | null;
  requested_at: string;
  approved_by: string | null;
  approved_at: string | null;
  accepted_by: string | null;
  accepted_at: string | null;
  at_risk: NotDecided;
  row_version: number;
}
export interface Fabrication extends FabricationSummary {
  similar_check_note: string | null;
  cancel_reason: string | null;
  follow_ups: { kind: string; note: string | null; recorded_by: string; recorded_at: string }[];
  promises: { seq: number; promised_date: string; supplier_ref: string | null; note: string | null; recorded_by: string; recorded_at: string }[];
  receipts: { tool_receipt_id: string; received_quantity: number; quarantined_quantity: number; location_id: string; received_by: string; received_at: string }[];
  unavailable: Unavailable[];
}
export interface FabricationCounts {
  by_status: Record<string, number>;
  awaiting_review: number;
  in_fabrication: number;
  awaiting_receipt: number;
  at_risk: NotDecided;
  as_of: string;
}
export interface ToolroomLocation {
  location_id: string;
  code: string;
  name_fa: string;
  status: string;
}
export interface ToolInstance {
  tool_instance_id: string;
  tool_kind: string;
  tool_id: string;
  receipt_id: string;
  fabrication_request_id: string | null;
  physical_tag: string;
  received_condition: string;
  condition: string;
  location_id: string | null;
  location_code: string | null;
  issued_to_serial_id: string | null;
  fit_confirmed: boolean;
  created_at: string;
  row_version: number;
}
export interface ToolReceipt {
  tool_receipt_id: string;
  received_quantity: number;
  quarantined_quantity: number;
  location_id: string;
  fabrication_request_id: string | null;
  tool_kind: string;
  tool_id: string;
  tool_instance_ids: string[];
}

// ---------------------------------------------------------------------------------------- guards
/** A die code is exactly 14 digits as text (leading zeros kept), never a number. */
export const DIE_CODE14 = /^[0-9]{14}$/;
const code14OrNull = (v: unknown): boolean => v === null || v === undefined || (typeof v === "string" && DIE_CODE14.test(v));

const artifact = shape<DxfArtifact>("dxf_artifact_id", "original_name", "purpose", "status", "row_version");
const run = shape<ExtractionRun>("extraction_run_id", "dxf_artifact_id", "state", "warnings", "row_version");
const candidate = shape<DieCandidate>("die_candidate_id", "extraction_run_id", "group_index", "status", "bounding_box", "row_version");
const dieShape = shape<Die>("die_id", "die_name", "material", "status", "code_status", "row_version");
const die = (v: unknown): v is Die => dieShape(v) && code14OrNull(v.die_code);
const dieRevision = shape<DieRevision>("die_revision_id", "die_id", "revision_no", "status", "row_version");
const compat = shape<DieCompatibility>("die_compatibility_id", "die_id", "product_id", "status", "row_version");
const codeShape = shape<DieCode>("die_code_id", "code", "status", "row_version");
const dieCode = (v: unknown): v is DieCode => codeShape(v) && code14OrNull(v.code);
const cliche = shape<Cliche>("cliche_id", "cliche_code", "brand_label", "status", "row_version");
const clicheRevision = shape<ClicheRevision>("cliche_revision_id", "cliche_id", "revision_no", "status", "customer_approval", "row_version");
const conflict = shape<ClicheConflict>("cliche_conflict_id", "cliche_code", "status", "variants", "row_version");
const jig = shape<Jig>("jig_id", "name_fa", "jig_type", "status", "row_version");
const jigRevision = shape<JigRevision>("jig_revision_id", "jig_id", "revision_no", "status", "row_version");
const plan = shape<SkivingPlan>("skiving_plan_id", "piece_label", "status", "row_version");
const skivingRevision = shape<SkivingRevision>("skiving_revision_id", "skiving_plan_id", "revision_no", "status", "regions", "row_version");
const pkg = shape<TechnicalPackage>("technical_package_id", "package_no", "status", "items", "release_lock", "row_version");
const fabSummary = shape<FabricationSummary>("fabrication_request_id", "request_no", "tool_kind", "status", "stage", "at_risk", "row_version");
const fab = (v: unknown): v is Fabrication => fabSummary(v) && isObj(v) && Array.isArray(v.follow_ups) && Array.isArray(v.promises) && Array.isArray(v.receipts);
const location = shape<ToolroomLocation>("location_id", "code", "name_fa", "status");
const instance = shape<ToolInstance>("tool_instance_id", "tool_kind", "tool_id", "condition", "row_version");

export const g3 = {
  artifact,
  artifactPage: pageOf(artifact),
  run,
  runPage: pageOf(run),
  candidate,
  candidatePage: pageOf(candidate),
  similar: (v: unknown): v is SimilarDies => isObj(v) && Array.isArray(v.items) && typeof v.truncated === "boolean",
  dxfCounts: shape<DxfCounts>("artifacts", "runs", "candidates", "die_codes_reserved", "as_of"),
  die,
  diePage: pageOf(die),
  dieRevision,
  dieRevisionPage: pageOf(dieRevision),
  compat,
  compatPage: pageOf(compat),
  dieCode,
  dieCodePage: pageOf(dieCode),
  dieCodeIssue: (v: unknown): v is DieCodeIssue => isObj(v) && dieCode(v.die_code) && Array.isArray(v.warnings),
  dieCounts: shape<DieCounts>("dies", "with_live_code", "without_code", "tracker", "physical", "die_code_rule", "as_of"),
  rulePage: pageOf(shape<DieCodeRule>("die_code_rule_id", "revision_no", "status")),
  cliche,
  clichePage: pageOf(cliche),
  clicheRevision,
  clicheRevisionPage: pageOf(clicheRevision),
  conflict,
  conflictPage: pageOf(conflict),
  clicheCounts: shape<ClicheCounts>("cliches", "duplicate_codes", "open_conflicts", "without_physical_count", "as_of"),
  jig,
  jigPage: pageOf(jig),
  jigRevision,
  jigRevisionPage: pageOf(jigRevision),
  jigCounts: shape<JigCounts>("jigs", "ready_for_line", "awaiting_approval", "as_of"),
  plan,
  planPage: pageOf(plan),
  skivingRevision,
  skivingRevisionPage: pageOf(skivingRevision),
  pkg,
  pkgPage: pageOf(pkg),
  pkgCheck: shape<PackageCheck>("technical_package_id", "ready", "problems"),
  fabSummary,
  fabPage: pageOf(fabSummary),
  fab,
  fabCounts: shape<FabricationCounts>("by_status", "awaiting_review", "in_fabrication", "awaiting_receipt", "at_risk", "as_of"),
  locationPage: pageOf(location),
  instance,
  instancePage: pageOf(instance),
  receipt: shape<ToolReceipt>("tool_receipt_id", "received_quantity", "tool_instance_ids"),
  any: (v: unknown): v is Obj => isObj(v),
};

// -------------------------------------------------------------------------------------- requests
export function get3<T>(path: string, guard: (v: unknown) => v is T, query?: Query, signal?: AbortSignal): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { query, signal });
}
/** Mutation: Idempotency-Key always; If-Match when a row version is given. */
export function send3<T>(path: string, guard: (v: unknown) => v is T, body: unknown, key: string, ifMatch?: number | null): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { method: "POST", body, idempotencyKey: key, ifMatch });
}

/** Query keys of the PHASE_03 pages (all under "p3": one invalidation refreshes them together). */
export const K3 = {
  all: ["p3"] as const,
  dxf: ["p3", "dxf"] as const,
  dies: ["p3", "dies"] as const,
  codes: ["p3", "codes"] as const,
  cliches: ["p3", "cliches"] as const,
  jigs: ["p3", "jigs"] as const,
  skiving: ["p3", "skiving"] as const,
  packages: ["p3", "packages"] as const,
  fab: ["p3", "fab"] as const,
  toolroom: ["p3", "toolroom"] as const,
};

export const PERM3 = {
  dxfRead: "engineering.dxf.read",
  dxfImport: "engineering.dxf.import",
  dxfApprove: "engineering.dxf.approve",
  candRead: "engineering.die_candidate.read",
  candReview: "engineering.die_candidate.review",
  dieRead: "engineering.die.read",
  dieManage: "engineering.die.manage",
  dieApprove: "engineering.die.approve",
  codeIssue: "engineering.die_code.issue",
  clicheRead: "engineering.cliche.read",
  clicheManage: "engineering.cliche.manage",
  clicheApprove: "engineering.cliche.approve",
  artwork: "commercial.cliche_artwork.approve",
  jigRead: "engineering.jig.read",
  jigManage: "engineering.jig.manage",
  jigApprove: "engineering.jig.approve",
  skivingRead: "engineering.skiving.read",
  skivingManage: "engineering.skiving.manage",
  skivingApprove: "engineering.skiving.approve",
  packageRead: "engineering.package.read",
  packageManage: "engineering.package.manage",
  packageApprove: "engineering.package.approve",
  packageRelease: "engineering.package.release",
  fabRequest: "engineering.tool_fabrication.request",
  fabApprove: "engineering.tool_fabrication.approve",
  fit: "engineering.tool.confirm_fit",
  locationRead: "engineering.tool_location.read",
  supplyRead: "supply.tool_fabrication.read",
  supplyManage: "supply.tool_fabrication.manage",
  instanceRead: "toolroom.instance.read",
  receiptPost: "toolroom.receipt.post",
  instanceMove: "toolroom.instance.move",
} as const;
