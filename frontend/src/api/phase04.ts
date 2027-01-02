// PHASE_04 operations (docs/api/openapi-draft.yaml 0.12.0-draft, step 04.4) used by the UI of step 04.5: material
// master / aliases / unit conversions, BOM revisions (page 15), OPC revisions (page 16), time studies and standards
// (the time-study sub-view of page 16), production sheets (pages 5 PRD.Form and 6 listGH). Types mirror the
// response schemas (backend platform_core/api/phase04/serializers.py); guards check the required keys of every
// body. Quantities, rates and seconds are decimal TEXT end to end (never a JSON number, never re-rounded); an
// unknown value is null and shown «نامشخص», never 0. A time value comes only from a PUBLISHED standard; otherwise
// the server answers the marker NO_APPROVED_STANDARD (TIME-01). DEC-011 (method sheet signed 2026-12-24): the
// evaluation candidate is the basic time (median), with the sampling verdict (3 measurements, 3 operators); the
// RULE_NOT_APPROVED marker stays handled for a registry without DEC-011.
import { apiRequest, type ApiResponse, type Query } from "./http";
import { pageOf, shape, type Page } from "./phase01";

export type { Page };

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);

export interface RuleNotApproved {
  status: "RULE_NOT_APPROVED";
  decision_id: string;
}
export const NO_APPROVED_STANDARD = "NO_APPROVED_STANDARD";

interface Revision4 {
  revision_no: number;
  parent_revision_id: string | null;
  status: string;
  change_reason: string;
  submitted_at: string | null;
  decided_by: string | null;
  decided_at: string | null;
  created_at: string;
  created_by: string | null;
  row_version: number;
}

// ----------------------------------------------------------------------------------------- materials
export interface MaterialItem {
  material_id: string;
  code: string;
  code_namespace: string;
  canonical_name_fa: string;
  base_uom: string;
  material_kind: string;
  status: string;
  provenance: string;
  as_of: string | null;
  row_version: number;
}
export interface MaterialUom {
  code: string;
  label_fa: string;
  unit_group: string;
  status: string;
}
export interface MaterialAlias {
  material_alias_id: string;
  alias_text_raw: string;
  alias_folded: string;
  material_id: string;
  status: string;
  proposed_by: string | null;
  decided_by: string | null;
  decided_at: string | null;
  reason: string;
  row_version: number;
}
export interface UomConversion {
  uom_conversion_id: string;
  from_uom: string;
  to_uom: string;
  factor: string | null;
  material_id: string | null;
  status: string;
  basis_note: string;
  proposed_by: string | null;
  decided_by: string | null;
  decided_at: string | null;
  row_version: number;
}
export interface MatchResult {
  text: string;
  folded: string;
  suggestions: { material_id: string; code: string; canonical_name_fa: string; basis: string; score: string }[];
}
export interface MaterialRole {
  code: string;
  label_fa: string;
  display_prefix_fa: string;
  sort_order: number;
  status: string;
  row_version: number;
}
export interface BomAttribute {
  bom_attribute_id: string;
  kind: string;
  label_fa: string;
  legacy_texts: string[];
  status: string;
  row_version: number;
}

// ----------------------------------------------------------------------------------------------- BOM
export interface BomRevision extends Revision4 {
  bom_revision_id: string;
  bom_no: string;
  style_revision_id: string;
  output_uom: string;
  origin: string;
  copied_from_bom_revision_id: string | null;
  bom_import_id: string | null;
  note: string;
  line_count: number;
  unresolved_line_count: number;
}
export interface BomNode {
  bom_node_id: string;
  bom_revision_id: string;
  parent_node_id: string | null;
  node_kind: string;
  name_fa: string;
  qty_per_parent: string | null;
  qty_uom: string | null;
  sort_order: number;
  pattern_dxf_artifact_id: string | null;
  die_revision_id: string | null;
  skiving_plan_id: string | null;
  cut_qty_per_unit: number | null;
  mirror: string;
  crop_direction: string;
  print_type_id: string | null;
  cut_mix_label: string;
  row_version: number;
}
export interface BomLine {
  bom_line_id: string;
  bom_revision_id: string;
  node_id: string;
  role_code: string;
  display_order: number;
  display_label_fa: string;
  material_id: string | null;
  material_text_raw: string;
  material_code_snapshot: string | null;
  colour_id: string | null;
  finish_id: string | null;
  print_type_id: string | null;
  net_qty: string | null;
  qty_uom: string | null;
  waste_rate: string | null;
  waste_source: string;
  waste_rule_revision_id: string | null;
  waste_reason: string;
  usage_location: string;
  required_grade_text: string;
  alternative_set_label: string;
  resolution: string;
  origin: string;
  row_version: number;
}
export interface CheckProblem {
  code: string;
  severity: string;
  ref_kind: string | null;
  ref_id: string | null;
  message_fa: string;
}
export interface BomValidation {
  bom_revision_id: string;
  ready: boolean;
  problems: CheckProblem[];
}
export interface BomAggregate {
  bom_revision_id: string;
  quantity: string;
  output_uom: string;
  computed_at: string;
  rows: {
    material_id: string | null;
    material_code: string | null;
    material_text_raw: string;
    colour_id: string | null;
    finish_id: string | null;
    qty_uom: string;
    net_total: string;
    gross_total: string | null;
    line_count: number;
    complete: boolean;
  }[];
}
export interface BomComparison {
  bom_revision_id: string;
  other_bom_revision_id: string;
  changes: { change: string; ref_kind: string; key: string; fields: string[] }[];
}
export interface BomDxfReconciliation {
  bom_revision_id: string;
  pattern_dxf_artifact_ids: string[];
  extraction_run_id: string | null;
  part_count: number;
  piece_count: number | null;
  parts_without_pattern: number;
  cut_parts_without_approved_die: number;
  verdict: string;
  discrepancies: { code: string; ref: string; label: string; detail: string }[];
  decision_id: string;
  part_of_release: boolean;
}
export interface WasteRule extends Revision4 {
  waste_rule_id: string;
  scope_kind: string;
  scope_ref: string;
  waste_rate: string | null;
  basis: string;
  reason: string;
}

// ----------------------------------------------------------------------------------------------- OPC
export interface ResourceClass {
  resource_class_id: string;
  kind: string;
  code: string;
  label_fa: string;
  status: string;
  row_version: number;
}
export interface OperationTemplate extends Revision4 {
  operation_template_id: string;
  family: string;
  operation_code: string;
  title_fa: string;
  route_stage: string;
  output_uom: string;
  op_kind: string;
  optional: boolean;
  provenance: string;
  legacy_aliases: string[];
}
export interface OpcRevision extends Revision4 {
  opc_revision_id: string;
  opc_no: string;
  style_revision_id: string;
  output_uom: string;
  copied_from_opc_revision_id: string | null;
  operation_count: number;
  shoe_route_confirmed: boolean | null;
}
/** Five separate durations (TIME-02): never summed into one figure. Decimal text minutes or null. */
export interface DurationSet {
  person_min_per_unit: string | null;
  machine_min_per_unit: string | null;
  setup_person_min_per_batch: string | null;
  setup_machine_min_per_batch: string | null;
  wait_calendar_min: string | null;
}
export interface OpcDependency {
  opc_dependency_id: string;
  opc_revision_id: string;
  predecessor_id: string;
  successor_id: string;
  kind: string;
  row_version: number;
}
export interface OpcResourceRequirement {
  resource_requirement_id: string;
  opc_operation_id: string;
  resource_class_id: string;
  quantity: number;
  concurrent: boolean;
  die_revision_id: string | null;
  jig_revision_id: string | null;
  cliche_revision_id: string | null;
  row_version: number;
}
export interface OpcOperation {
  opc_operation_id: string;
  opc_revision_id: string;
  seq_label: string;
  operation_template_id: string | null;
  template_revision_no: number | null;
  title_fa: string;
  op_kind: string;
  output_uom: string;
  optional: boolean;
  alternative_group: string | null;
  min_persons: number;
  max_persons: number;
  bom_node_id: string | null;
  quality_gate: boolean;
  predecessor_ids: string[];
  standard: DurationSet | typeof NO_APPROVED_STANDARD;
  row_version: number;
  dependencies: OpcDependency[];
  resource_requirements: OpcResourceRequirement[];
}
export interface OpcValidation {
  opc_revision_id: string;
  acyclic: boolean;
  cycle_operation_ids: string[];
  ready: boolean;
  problems: CheckProblem[];
  parallel_levels: string[][];
}

// ---------------------------------------------------------------------------------------------- time
export interface TimeStudy {
  time_study_id: string;
  study_no: string;
  opc_operation_id: string;
  opc_revision_id: string;
  style_revision_id: string;
  purpose: string;
  observation_type: string;
  method_text: string;
  output_uom: string;
  resource_config: { persons?: number; machine_class_id?: string | null; tool_refs?: string[] };
  planned_sample_note: string;
  observer_ids: string[];
  owner_id: string;
  status: string;
  observation_count: number;
  created_at: string;
  row_version: number;
}
export interface TimeObservation {
  time_observation_id: string;
  time_study_id: string;
  observation_kind: string;
  reason_code: string | null;
  start_utc: string;
  end_utc: string;
  quantity_input: string | null;
  quantity_good: string | null;
  quantity_scrap: string | null;
  elapsed_seconds: string | null;
  person_active_seconds: string[];
  skill_status: string;
  machine_busy_seconds: string | null;
  waiting_seconds: string | null;
  setup_seconds: string | null;
  batch_ref: string | null;
  batch_size: string | null;
  machine_ref: string | null;
  condition_note: string;
  source_hash: string | null;
  operator_count: number;
  /** DEC-011 item 1: the operator's number inside this study (1..99) - a label, never an identity (DEC-080). */
  operator_no: number | null;
  anomaly_flag: boolean;
  anomaly_reason: string;
  exclusion: string;
  observer_id: string;
  recorded_at: string;
  corrected: boolean;
  row_version: number;
}
export interface TimeObservationCorrection {
  correction_id: string;
  time_observation_id: string;
  sequence_no: number;
  corrected: Record<string, unknown>;
  reason: string;
  actor: string;
  at: string;
}
export interface TimeStatistic {
  count: number;
  median: string | null;
  min: string | null;
  max: string | null;
  range: string | null;
}
export interface TimeEvaluation {
  time_study_id: string;
  status: string;
  observation_count: number;
  valid_count: number;
  excluded_count: number;
  sample_set_sha256: string;
  statistics: Record<keyof DurationSet, TimeStatistic>;
  candidate: DurationSet | RuleNotApproved;
  /** DEC-011 item 1 (signed sheet): >= 3 included measurements from >= 3 different operators per duration. */
  distinct_operators: number;
  sampling_rule_met: boolean;
  sampling_shortfall: { duration: keyof DurationSet; measurements: number; operators: number }[];
}
export type StandardBasis = "MEASURED" | "ESTIMATE";
export interface TimeStandard {
  time_standard_id: string;
  standard_no: string;
  style_revision_id: string;
  opc_operation_id: string;
  method_key: string;
  resource_config_hash: string;
  output_uom: string;
  durations: DurationSet;
  policy_revision_id: string | null;
  time_study_id: string;
  sample_count: number;
  sample_set_hash: string;
  status: string;
  revalidation_required: boolean;
  revalidation_reason: string;
  /** DEC-011 item 8: MACHINE_OR_TOOL | METHOD | PERSON_COUNT | PART_SHAPE (null = not flagged). */
  revalidation_cause: string | null;
  /** DEC-011 item 7: an ESTIMATE «تخمین» is never a delivery commitment. */
  basis: StandardBasis;
  /** DEC-011 item 4: SEATED | STANDING | HEAVY_OR_HOT and its fraction (copied from the approved policy). */
  allowance_class: string | null;
  allowance_fraction: string | null;
  submitted_at: string | null;
  decided_by: string | null;
  decided_at: string | null;
  published_by: string | null;
  published_at: string | null;
  effective_from_utc: string | null;
  created_at: string;
  created_by: string | null;
  row_version: number;
}
export interface TimePolicy extends Revision4 {
  time_policy_id: string;
  decision_id: string;
  sampling_rule: Record<string, unknown>;
  centre_method: string | null;
  rating_method: string;
  allowance_basis: string | null;
  allowance_rows: { condition: string; fraction: string }[];
  impact_rules: Record<string, unknown>;
}

/** DEC-011 item 6 (matrix v6.4, migration 0064): a style time group revision - engineering makes it, the head of
 * engineering approves it; inside an APPROVED group a published standard of one style is reused for the same
 * operation code of another when no re-study cause differs. */
export interface StyleTimeGroupMember {
  style_id: string;
  style_no: string;
  name_fa: string;
}
export interface StyleTimeGroup extends Revision4 {
  style_time_group_id: string;
  group_code: string;
  name_fa: string;
  members: StyleTimeGroupMember[];
  decision_reason: string;
  submitted_by: string | null;
}
export interface StyleOption {
  style_id: string;
  style_no: string;
  name_fa: string;
  product_name_fa: string;
}
/** The resolution's ``reuse`` block: the value is the published standard of another style of an APPROVED group. */
export interface TimeReuse {
  style_time_group_id: string;
  group_code: string;
  source_style_revision_id: string;
  source_opc_operation_id: string;
}
export interface TimeResolution {
  result: string;
  time_standard_id: string | null;
  basis?: string | null;
  reuse?: TimeReuse | null;
}
/** UI label of a reused standard (DEC-011 item 6). */
export const GROUP_STANDARD_LABEL = "زمان استاندارد گروه";

/** The DEC-011 method sheet signed by Engineering and Production (1405/10/03) as the body of a time policy - the
 * values of the signed sheet (backend engineering/time_method.py ``sheet_policy_fields``); the server refuses any
 * other policy (TIME_METHOD_NOT_APPROVED) and a rating factor (RATING_NOT_ALLOWED). */
export const DEC011_SHEET = {
  decision_id: "DEC-011",
  sampling_rule: { min_valid_measurements: 3, min_distinct_operators: 3 },
  centre_method: "MEDIAN",
  rating_method: "UNRATED",
  allowance_basis: "PCT_OF_BASIC",
  allowance_rows: [
    { condition: "SEATED", fraction: "0.05" },
    { condition: "STANDING", fraction: "0.07" },
    { condition: "HEAVY_OR_HOT", fraction: "0.07" },
  ],
  impact_rules: { restudy_on: ["MACHINE_OR_TOOL", "METHOD", "PERSON_COUNT", "PART_SHAPE"], no_restudy_on: ["MATERIAL"] },
} as const;

// ----------------------------------------------------------------------------------- production sheet
export interface SheetHeader {
  order_id: string | null;
  order_no: string | null;
  order_version: number | null;
  line_id: string | null;
  line_no: number | null;
  product_code: string | null;
  quantity: number | null;
  uom: string | null;
  requested_due_date: string | null;
  serial_id: string;
  serial_number: string;
  serial_snapshot_version: number;
  form_code: string;
  technical_package_id: string;
  package_no: string;
  bom_revision_id: string;
  bom_no: string;
  bom_revision_no: number;
  opc_revision_id: string;
  opc_no: string;
  opc_revision_no: number;
}
export interface SheetMaterialRow {
  line_id: string;
  node_id: string;
  node_name: string;
  label: string;
  role: string;
  material_id: string | null;
  material_code: string | null;
  material_name: string;
  colour_id: string | null;
  finish_id: string | null;
  print_type_id: string | null;
  net_qty: string | null;
  qty_uom: string | null;
  waste_rate: string | null;
  waste_source: string;
  usage_location: string;
}
export interface SheetCutRow {
  node_id: string;
  name: string;
  qty_per_parent: string | null;
  pattern_dxf_artifact_id: string | null;
  die_revision_id: string | null;
  skiving_plan_id: string | null;
  print_type_id: string | null;
  cut_qty_per_unit: number | null;
  mirror: string;
  crop_direction: string;
  cut_mix_label: string;
}
export interface SheetAggregate {
  quantity: string;
  rows: { material_id: string | null; colour_id: string | null; finish_id: string | null; unit: string | null; net_total: string; gross_total: string | null; line_count: number }[];
}
export interface SheetPreview {
  serial_id: string;
  issuable: boolean;
  header: SheetHeader | null;
  material_rows: SheetMaterialRow[];
  cut_rows: SheetCutRow[];
  aggregate: SheetAggregate | null;
  content_sha256: string | null;
  warnings: CheckProblem[];
}
export interface ProductionSheet {
  production_sheet_id: string;
  sheet_no: string;
  serial_id: string;
  sheet_revision: number;
  technical_package_id: string;
  bom_revision_id: string;
  opc_revision_id: string;
  form_code: string;
  header: SheetHeader;
  material_rows: SheetMaterialRow[];
  cut_rows: SheetCutRow[];
  aggregate: SheetAggregate | null;
  content_sha256: string;
  content_verified: boolean;
  pdf_document_revision_id: string | null;
  status: string;
  issued_by: string;
  issued_at: string;
  superseded_at: string | null;
  row_version: number;
}

// ---------------------------------------------------------------------------------------- guards
const listOf =
  <T>(item: (v: unknown) => v is T) =>
  (v: unknown): v is { items: T[] } =>
    isObj(v) && Array.isArray(v.items) && v.items.every(item);
const problems = (v: unknown): boolean => Array.isArray(v) && v.every(shape<CheckProblem>("code", "severity", "message_fa"));

const material = shape<MaterialItem>("material_id", "code", "canonical_name_fa", "base_uom", "status", "row_version");
const uom = shape<MaterialUom>("code", "label_fa", "unit_group", "status");
const alias = shape<MaterialAlias>("material_alias_id", "alias_text_raw", "material_id", "status", "row_version");
const conversion = shape<UomConversion>("uom_conversion_id", "from_uom", "to_uom", "factor", "status", "row_version");
const role = shape<MaterialRole>("code", "label_fa", "status", "row_version");
const attribute = shape<BomAttribute>("bom_attribute_id", "kind", "label_fa", "status", "row_version");
const bomRev = shape<BomRevision>("bom_revision_id", "bom_no", "style_revision_id", "status", "revision_no", "line_count", "unresolved_line_count", "row_version");
const node = shape<BomNode>("bom_node_id", "bom_revision_id", "parent_node_id", "node_kind", "name_fa", "row_version");
const line = shape<BomLine>("bom_line_id", "node_id", "role_code", "display_order", "display_label_fa", "net_qty", "waste_source", "resolution", "row_version");
const wasteRule = shape<WasteRule>("waste_rule_id", "scope_kind", "status", "row_version");
const resource = shape<ResourceClass>("resource_class_id", "kind", "code", "label_fa", "status", "row_version");
const template = shape<OperationTemplate>("operation_template_id", "family", "operation_code", "title_fa", "status", "row_version");
const opcRev = shape<OpcRevision>("opc_revision_id", "opc_no", "style_revision_id", "status", "revision_no", "operation_count", "row_version");
const durationSet = shape<DurationSet>("person_min_per_unit", "machine_min_per_unit", "setup_person_min_per_batch", "setup_machine_min_per_batch", "wait_calendar_min");
const operationShape = shape<OpcOperation>("opc_operation_id", "opc_revision_id", "seq_label", "title_fa", "op_kind", "predecessor_ids", "standard", "dependencies", "resource_requirements", "row_version");
const operation = (v: unknown): v is OpcOperation => operationShape(v) && (v.standard === NO_APPROVED_STANDARD || durationSet(v.standard));
const study = shape<TimeStudy>("time_study_id", "study_no", "opc_operation_id", "status", "observation_count", "observer_ids", "row_version");
const observation = shape<TimeObservation>("time_observation_id", "time_study_id", "start_utc", "end_utc", "person_active_seconds", "exclusion", "anomaly_flag", "row_version");
const standard = shape<TimeStandard>("time_standard_id", "standard_no", "status", "durations", "row_version");
const policy = shape<TimePolicy>("time_policy_id", "status", "row_version");
const groupShape = shape<StyleTimeGroup>("style_time_group_id", "group_code", "name_fa", "members", "status", "row_version");
const group = (v: unknown): v is StyleTimeGroup => groupShape(v) && Array.isArray(v.members);
const styleOption = shape<StyleOption>("style_id", "style_no", "name_fa");
const resolution = (v: unknown): v is TimeResolution => isObj(v) && typeof v.result === "string" && (v.reuse === undefined || v.reuse === null || isObj(v.reuse));
const sheet = shape<ProductionSheet>("production_sheet_id", "sheet_no", "serial_id", "header", "material_rows", "cut_rows", "status", "content_sha256", "row_version");

export const g4 = {
  material,
  materialPage: pageOf(material),
  uomList: listOf(uom),
  alias,
  aliasPage: pageOf(alias),
  conversion,
  conversionPage: pageOf(conversion),
  match: (v: unknown): v is MatchResult => isObj(v) && Array.isArray(v.suggestions),
  roleList: listOf(role),
  attributePage: pageOf(attribute),
  bomRev,
  bomRevPage: pageOf(bomRev),
  nodeList: listOf(node),
  node,
  lineList: listOf(line),
  line,
  bomValidation: (v: unknown): v is BomValidation => isObj(v) && typeof v.ready === "boolean" && problems(v.problems),
  aggregate: (v: unknown): v is BomAggregate => isObj(v) && typeof v.quantity === "string" && Array.isArray(v.rows),
  comparison: (v: unknown): v is BomComparison => isObj(v) && Array.isArray(v.changes),
  reconciliation: (v: unknown): v is BomDxfReconciliation => isObj(v) && typeof v.verdict === "string" && Array.isArray(v.discrepancies) && v.part_of_release === false,
  wasteRulePage: pageOf(wasteRule),
  resourcePage: pageOf(resource),
  templatePage: pageOf(template),
  opcRev,
  opcRevPage: pageOf(opcRev),
  operationList: listOf(operation),
  operation,
  dependency: shape<OpcDependency>("opc_dependency_id", "predecessor_id", "successor_id", "row_version"),
  requirement: shape<OpcResourceRequirement>("resource_requirement_id", "opc_operation_id", "resource_class_id", "quantity", "row_version"),
  opcValidation: (v: unknown): v is OpcValidation => isObj(v) && typeof v.acyclic === "boolean" && Array.isArray(v.parallel_levels) && Array.isArray(v.cycle_operation_ids) && problems(v.problems),
  study,
  studyPage: pageOf(study),
  observation,
  observationPage: pageOf(observation),
  correction: shape<TimeObservationCorrection>("correction_id", "time_observation_id", "sequence_no", "reason"),
  evaluation: (v: unknown): v is TimeEvaluation => isObj(v) && isObj(v.statistics) && isObj(v.candidate) && typeof v.valid_count === "number" && typeof v.sampling_rule_met === "boolean" && Array.isArray(v.sampling_shortfall),
  standard,
  standardPage: pageOf(standard),
  policy,
  policyPage: pageOf(policy),
  group,
  groupPage: pageOf(group),
  styleOptionPage: pageOf(styleOption),
  resolution,
  sheet,
  sheetPage: pageOf(sheet),
  preview: (v: unknown): v is SheetPreview => isObj(v) && typeof v.issuable === "boolean" && Array.isArray(v.material_rows) && Array.isArray(v.cut_rows) && problems(v.warnings),
};

export function isRuleNotApproved(v: unknown): v is RuleNotApproved {
  return isObj(v) && v.status === "RULE_NOT_APPROVED" && typeof v.decision_id === "string";
}

// -------------------------------------------------------------------------------------- requests
export function get4<T>(path: string, guard: (v: unknown) => v is T, query?: Query, signal?: AbortSignal): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { query, signal });
}
/** POST mutation: Idempotency-Key always; If-Match when a row version is given. */
export function send4<T>(path: string, guard: (v: unknown) => v is T, body: unknown, key: string, ifMatch?: number | null): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { method: "POST", body, idempotencyKey: key, ifMatch });
}
/** PATCH mutation (If-Match of the owning revision for BOM / OPC children). */
export function patch4<T>(path: string, guard: (v: unknown) => v is T, body: unknown, key: string, ifMatch: number): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { method: "PATCH", body, idempotencyKey: key, ifMatch });
}
/** Side-effect free POST (validate / evaluate / preview / match): no Idempotency-Key, no If-Match. */
export function read4<T>(path: string, guard: (v: unknown) => v is T, body: unknown = {}): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { method: "POST", body });
}

/** Query keys of the PHASE_04 pages (all under "p4": one invalidation refreshes them together). */
export const K4 = {
  all: ["p4"] as const,
  materials: ["p4", "materials"] as const,
  bom: ["p4", "bom"] as const,
  opc: ["p4", "opc"] as const,
  time: ["p4", "time"] as const,
  sheets: ["p4", "sheets"] as const,
  reference: ["p4", "reference"] as const,
};

/** Matrix v4.0 actions (DEC-074 (a), migration 0042; v6.3, migration 0062: the publication is planning's,
 * DEC-011 item 5; v6.4, migration 0064: style time groups, DEC-011 item 6). Cosmetic in the UI: the server
 * re-checks every call. */
export const PERM4 = {
  materialRead: "material.master.read",
  aliasPropose: "material.alias.propose",
  aliasApprove: "material.alias.approve",
  conversionPropose: "material.uom_conversion.propose",
  conversionApprove: "material.uom_conversion.approve",
  bomRead: "engineering.bom.read",
  bomManage: "engineering.bom.manage",
  bomReference: "engineering.bom_reference.manage",
  bomApprove: "engineering.bom.approve",
  opcRead: "engineering.opc.read",
  opcManage: "engineering.opc.manage",
  opcReference: "engineering.opc_reference.manage",
  opcApprove: "engineering.opc.approve",
  studyRead: "engineering.time_study.read",
  studyManage: "engineering.time_study.manage",
  observationRecord: "engineering.time_observation.record",
  observationReview: "engineering.time_observation.review",
  standardRead: "engineering.time_standard.read",
  standardManage: "engineering.time_standard.manage",
  standardApprove: "engineering.time_standard.approve",
  standardPublish: "engineering.time_standard.publish",
  policyManage: "engineering.time_policy.manage",
  policyApprove: "engineering.time_policy.approve",
  groupRead: "engineering.style_time_group.read",
  groupManage: "engineering.style_time_group.manage",
  groupApprove: "engineering.style_time_group.approve",
  sheetRead: "engineering.production_sheet.read",
  sheetIssue: "engineering.production_sheet.issue",
} as const;

/** Operations the approved decisions keep CLOSED (the server answers 409 RULE_NOT_APPROVED). The UI shows the
 * button disabled with this reason - never a fake success. DEC-011 (signed sheet 2026-12-24) opened the standard
 * approval / publication and the time-policy approval. */
export const CLOSED = {
  templateApprove: { decision: "DEC-010", reason: "تأیید الگوی عمومی عملیات بسته است؛ هر OPC جداگانه تأیید می‌شود" },
  wasteRuleApprove: { decision: "DEC-031", reason: "کتابخانه قاعده پرت هنوز تصویب نشده؛ پرت هر ردیف با BOM تأیید می‌شود" },
  bomImportApply: { decision: "DEC-031", reason: "نگاشت ستون‌های فایل‌های قدیمی BOM تصویب نشده" },
} as const;
