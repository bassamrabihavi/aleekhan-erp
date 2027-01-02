// PHASE_08 operations (docs/api/planned/phase-08.yaml, work ahead; served since 08.4) used by pages 24, 25 and 50 (step 08.5):
// inspections with their measurements, defects and files, the decisions of the quality manager, standards, grades, releases
// with their holds, returned goods and the compulsory case (NCR). Types mirror backend platform_core/api/phase08/{product_serializers,serializers}.py;
// the guards check the required keys of every body. Quantities and measured values are decimal TEXT, never a JSON number.
import { apiRequest, type ApiResponse, type Query } from "./http";
import { pageOf, shape, type Page } from "./phase01";
import { UPLOAD_MS } from "./phase07";

export type InspectionStatus = "DRAFT" | "SUBMITTED" | "DECIDED" | "CANCELLED";
export type LotDisposition = "RELEASE" | "REJECT_LOT" | "KEEP_ON_HOLD";
export type Severity = "CRITICAL" | "MAJOR" | "MINOR";

/** An inspection of a material lot (kind INCOMING) or of counted pieces (PRODUCT, RETURN). */
export interface Inspection {
  inspection_id: string;
  inspection_no: string;
  kind: string;
  status: InspectionStatus;
  material_lot_id: string | null;
  qc_submission_id: string | null;
  return_reinspection_id: string | null;
  serial_id: string | null;
  inspected_quantity: number | null;
  /** What the order asked for when the inspection of a product started. */
  required_grade: RequiredGrade | null;
  /** The one approved standard of the material when the inspection started; null = none (DEC-156). */
  spec_revision_id: string | null;
  inspected_quantity_text: string | null;
  lot_quantity_text: string | null;
  uom: string | null;
  written_result: string | null;
  without_standard_reason: string | null;
  /** The lot carries the mark «بدون استاندارد» now. */
  lot_without_standard: boolean | null;
  covered_hold_ids: string[] | null;
  ncr_id: string | null;
  decision_note: string | null;
  cancel_reason: string | null;
  evidence_document_revision_ids: string[];
  inspected_by: string | null;
  submitted_at: string | null;
  decided_at: string | null;
  incoming_disposition: LotDisposition | null;
  quality_hold_id: string | null;
  note: string | null;
  replaced_critical_defect_ids: string[];
  created_by: string | null;
  created_at: string;
  row_version: number;
}
export interface Measurement {
  measurement_id: string;
  characteristic_no: number;
  sample_no: number;
  value: string | null;
  visual_result: "CONFORMING" | "NON_CONFORMING" | null;
  uom: string | null;
  instrument_id: string | null;
  instrument_calibration: string;
  judgement: "WITHIN" | "OUTSIDE" | "NOT_JUDGED";
  supersedes_measurement_id: string | null;
  recorded_at: string;
}
export interface FoundDefect {
  inspection_defect_id: string;
  defect_id: string;
  severity: Severity;
  quantity_text: string | null;
  quantity: number | null;
  note: string | null;
  evidence_document_revision_ids: string[];
  supersedes_inspection_defect_id: string | null;
  recorded_at: string;
}
export interface RecordFile {
  document_revision_id: string;
  title_fa: string;
  original_name: string;
  size_bytes: number;
  uploaded_at: string;
  /** false: brought for this record, not yet attached by the inspector. */
  attached: boolean;
  /** Only a CLEAN file can be opened or used; the others are shown to who uploaded them (DEC-169). */
  scan_status: "QUARANTINED" | "SCANNING" | "CLEAN" | "REJECTED";
}
export interface DefectCode {
  defect_id: string;
  code: string;
  name_fa: string;
  applies_to: "MATERIAL" | "PRODUCT" | "BOTH";
  severity: Severity;
  status: string;
}
export interface Characteristic {
  characteristic_no: number;
  name_fa: string;
  method_fa: string | null;
  kind: "MEASURED" | "VISUAL";
  target: string | null;
  lower: string | null;
  upper: string | null;
  uom: string | null;
  instrument_required: boolean;
}
export interface QualitySpec {
  spec_id: string;
  code: string;
  title_fa: string;
  subject: "MATERIAL" | "PRODUCT";
  material_id: string | null;
  customer_id: string | null;
  product_class_id: string | null;
  approved_revision_id: string | null;
}
export interface SpecRevision {
  spec_revision_id: string;
  spec_id: string;
  revision_no: number;
  status: string;
  characteristics: Characteristic[];
  /** What each grade means for this customer. */
  grade_criteria: { grade_id: string; characteristic_no: number | null; criterion_fa: string }[];
}
export interface EffectiveSpec {
  spec_revision: SpecRevision | null;
  reason: "RESOLVED" | "NO_APPROVED_SPEC" | "AMBIGUOUS";
}
/** A case of nonconformity. Who contained or analysed it is not in the read; the server knows it and refuses him later. */
export interface Ncr {
  ncr_id: string;
  ncr_no: string;
  state: NcrState;
  subject_kind: "MATERIAL_LOT" | "SERIAL";
  material_lot_id: string | null;
  serial_id: string | null;
  /** The grade the order asked for when the case was opened. */
  required_grade_text: string | null;
  severity: Severity;
  defect_ids: string[];
  title_fa: string;
  description_fa: string;
  affected_quantity_text: string | null;
  affected_uom: string | null;
  containment_note: string | null;
  contained_by: string | null;
  contained_at: string | null;
  root_cause_fa: string | null;
  investigated_by: string | null;
  investigated_at: string | null;
  action_plan_approved_by: string | null;
  action_plan_approved_at: string | null;
  verification: { verified_by: string; verified_at: string; note: string } | null;
  closure: { closed_by: string; closed_at: string; note: string } | null;
  created_by: string | null;
  created_at: string;
  row_version: number;
}
export type NcrState = "OPEN" | "CONTAINED" | "INVESTIGATED" | "ACTION_APPROVED" | "VERIFIED" | "CLOSED";
export type CapaState = "PLANNED" | "APPROVED" | "DONE" | "EFFECTIVE" | "NOT_EFFECTIVE" | "CANCELLED";
export interface CapaAction {
  capa_action_id: string;
  ncr_id: string;
  action_no: number;
  kind: "CORRECTIVE" | "PREVENTIVE";
  state: CapaState;
  description_fa: string;
  owner_user_id: string;
  due_at: string | null;
  completed_by: string | null;
  completed_at: string | null;
  effectiveness_checks: { check_id: string; result: "EFFECTIVE" | "NOT_EFFECTIVE"; checked_by: string; checked_at: string; note: string }[];
  supersedes_action_id: string | null;
  superseded_by_action_id: string | null;
  cancel_reason: string | null;
  created_by: string | null;
  created_at: string;
  row_version: number;
}

// ------------------------------------------------------------------------------------------- products (page 25)
/** What the order asks for, as it stood when the inspection started; `grade_id` is null while the text is no approved grade. */
export interface RequiredGrade {
  required_grade_text: string | null;
  grade_id: string | null;
  mapping: "EXACT_CODE" | "NOT_MAPPED" | "NO_REQUIREMENT";
}
export interface Pieces {
  quantity: number;
  unit: string;
}
/** Counted pieces that Production handed over (DEC-150). undecided + released + rework + scrap + held = submitted. */
export interface QcSubmission {
  qc_submission_id: string;
  work_batch_id: string;
  /** null: this person may not see the two numbers. */
  batch_no: string | null;
  serial_id: string;
  serial_number: string | null;
  is_final_gate: boolean;
  submission_no: number;
  origin: "FIRST" | "REWORK";
  submitted_quantity: Pieces;
  released_quantity: number;
  rework_quantity: number;
  scrap_quantity: number;
  held_quantity: number;
  undecided_quantity: number;
  submitted_at: string;
}
export interface Grade {
  grade_id: string;
  code: string;
  name_fa: string;
  applies_to: string;
  /** 1 is the highest grade. */
  rank: number | null;
  status: string;
}
export interface GradeSheet {
  inspection_id: string;
  open_quantity: Pieces;
  lines: { grade_result_id: string; grade_id: string; quantity: number; state: "PROPOSED" | "FINAL" }[];
  ungraded_quantity: number;
  row_version: number;
}
export type DispositionKind = "RELEASED" | "REWORK" | "HOLD" | "SCRAP";
export interface QcDisposition {
  disposition_id: string;
  inspection_id: string;
  decided_quantity: Pieces;
  lines: { line_no: number; kind: DispositionKind; source: "UNDECIDED" | "HELD"; quantity: number; grade_id: string | null; defect_id: string | null; ncr_id: string | null; release_record_id: string | null; note: string | null }[];
  decided_at: string;
  reversal: { reason: string; reversed_at: string } | null;
}
export interface ReleaseRecord {
  release_record_id: string;
  state: "ACTIVE" | "ON_HOLD" | "WITHDRAWN";
  origin: string;
  work_batch_id: string;
  serial_id: string;
  inspection_id: string;
  grade_id: string;
  deviation_permit_id: string | null;
  quantity: number;
  unit: string;
  released_at: string;
  withdrawal_reason: string | null;
  row_version: number;
}
export interface ProductHold {
  product_hold_id: string;
  release_record_id: string;
  status: "ACTIVE" | "RELEASED" | "RECORD_WITHDRAWN";
  ncr_id: string | null;
  reason: string;
  applied_by: string;
  applied_at: string;
  released_at: string | null;
  release_note: string | null;
  row_version: number;
}
export interface BlockedGoods {
  blocked_goods_disposition_id: string;
  release_record_id: string;
  product_hold_id: string;
  kind: "REWORK" | "SCRAP";
  quantity: number;
  issued_quantity: number;
  state: "OPEN" | "ISSUED" | "ENDED";
  reason: string;
  decided_by: string;
  decided_at: string;
  end_reason: string | null;
  row_version: number;
}
export interface ReleaseStatus {
  serial_id: string;
  required_grade: RequiredGrade;
}
export interface ReturnReinspection {
  return_reinspection_id: string;
  state: "REQUESTED" | "IN_INSPECTION" | "DECIDED";
  serial_id: string;
  original_release_record_ids: string[];
  counted_quantity: Pieces;
  origin: string;
  reason: string;
  received_at: string;
  inspection_id: string | null;
  disposition: { parts: { part_no: number; outcome: "RELEASED" | "REWORK" | "SCRAP"; quantity: number; grade_id: string | null; note: string | null }[]; decided_at: string } | null;
  row_version: number;
}
export type PermitCapacity = "QA" | "COMMERCIAL";
/** quantity = reserved by releases + remaining; dispatched = what left with it. */
export interface DeviationPermit {
  deviation_permit_id: string;
  permit_no: string;
  kind: string;
  state: "DRAFT" | "SUBMITTED" | "APPROVED" | "REJECTED" | "EXPIRED" | "REVOKED";
  serial_id: string;
  spec_revision_id: string | null;
  required_grade_id: string | null;
  accepted_grade_id: string | null;
  quantity: number;
  reserved_quantity: number;
  remaining_quantity: number;
  dispatched_quantity: number;
  unit: string;
  valid_from: string;
  valid_to: string;
  justification_fa: string;
  customer_consent_document_revision_id: string | null;
  approvals: { capacity: string; approved_by: string; approved_at: string; note: string | null }[];
  missing_capacities: string[];
  created_by: string | null;
  created_at: string;
  row_version: number;
}
export interface PermitUse {
  use_id: string;
  kind: "USE" | "GIVE_BACK";
  quantity: number;
  used_at: string;
}

// ------------------------------------------------------------------------------------------- guards
type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);
const inspectionKeys = shape<Inspection>("inspection_id", "inspection_no", "kind", "status", "material_lot_id", "spec_revision_id", "row_version");
const inspection = (v: unknown): v is Inspection => inspectionKeys(v) && Array.isArray(v.replaced_critical_defect_ids);
const measurement = shape<Measurement>("measurement_id", "characteristic_no", "sample_no", "judgement");
const defect = shape<FoundDefect>("inspection_defect_id", "defect_id", "severity");
const revisionKeys = shape<SpecRevision>("spec_revision_id", "spec_id", "revision_no", "status");
const revision = (v: unknown): v is SpecRevision => revisionKeys(v) && Array.isArray(v.characteristics);
const file = shape<RecordFile>("document_revision_id", "title_fa", "original_name", "attached", "scan_status");
const ncrKeys = shape<Ncr>("ncr_id", "ncr_no", "state", "subject_kind", "severity", "title_fa", "row_version");
const ncr = (v: unknown): v is Ncr => ncrKeys(v) && Array.isArray(v.defect_ids);
const capaKeys = shape<CapaAction>("capa_action_id", "ncr_id", "action_no", "kind", "state", "owner_user_id", "row_version");
const capa = (v: unknown): v is CapaAction => capaKeys(v) && Array.isArray(v.effectiveness_checks);
const permitKeys = shape<DeviationPermit>("deviation_permit_id", "permit_no", "kind", "state", "serial_id", "quantity", "remaining_quantity", "valid_from", "valid_to", "row_version");
const permit = (v: unknown): v is DeviationPermit => permitKeys(v) && Array.isArray(v.approvals) && Array.isArray(v.missing_capacities);

const sheetKeys = shape<GradeSheet>("inspection_id", "open_quantity", "lines", "row_version");
const dispositionKeys = shape<QcDisposition>("disposition_id", "inspection_id", "decided_quantity", "lines", "reversal");
const record = shape<ReleaseRecord>("release_record_id", "state", "work_batch_id", "serial_id", "inspection_id", "grade_id", "quantity", "unit", "row_version");
const productHold = shape<ProductHold>("product_hold_id", "release_record_id", "status", "reason", "applied_by", "row_version");
const blocked = shape<BlockedGoods>("blocked_goods_disposition_id", "product_hold_id", "kind", "quantity", "issued_quantity", "state", "row_version");
const returnKeys = shape<ReturnReinspection>("return_reinspection_id", "state", "serial_id", "counted_quantity", "origin", "inspection_id", "row_version");
const returnedGoods = (v: unknown): v is ReturnReinspection => returnKeys(v) && Array.isArray(v.original_release_record_ids);

export const g8 = {
  inspection,
  inspectionPage: pageOf(inspection),
  measurement,
  measurementPage: pageOf(measurement),
  defect,
  defectPage: pageOf(defect),
  file,
  filePage: pageOf(file),
  codePage: pageOf(shape<DefectCode>("defect_id", "code", "name_fa", "applies_to", "severity", "status")),
  specPage: pageOf(shape<QualitySpec>("spec_id", "code", "subject", "approved_revision_id")),
  revision,
  effective: (v: unknown): v is EffectiveSpec => isObj(v) && typeof v.reason === "string" && (v.spec_revision === null || revision(v.spec_revision)),
  ncr,
  ncrPage: pageOf(ncr),
  submissionPage: pageOf(shape<QcSubmission>("qc_submission_id", "work_batch_id", "serial_id", "is_final_gate", "submission_no", "submitted_quantity", "released_quantity", "rework_quantity", "scrap_quantity", "held_quantity", "undecided_quantity", "submitted_at")),
  gradePage: pageOf(shape<Grade>("grade_id", "code", "name_fa", "applies_to", "rank", "status")),
  sheet: (v: unknown): v is GradeSheet => sheetKeys(v) && Array.isArray(v.lines),
  disposition: (v: unknown): v is QcDisposition => dispositionKeys(v) && Array.isArray(v.lines),
  record,
  recordPage: pageOf(record),
  correction: (v: unknown): v is { withdrawn: ReleaseRecord; replacements: ReleaseRecord[] } => isObj(v) && record(v.withdrawn) && Array.isArray(v.replacements),
  productHold,
  productHoldPage: pageOf(productHold),
  blocked,
  blockedPage: pageOf(blocked),
  releaseStatus: shape<ReleaseStatus>("serial_id", "required_grade"),
  returned: returnedGoods,
  returnPage: pageOf(returnedGoods),
  returnDecision: shape<{ return_disposition_id: string; parts: unknown[] }>("return_disposition_id", "parts"),
  capa,
  capaPage: pageOf(capa),
  permit,
  permitPage: pageOf(permit),
  usePage: pageOf(shape<PermitUse>("use_id", "kind", "quantity", "used_at")),
};
export type { Page };

// ------------------------------------------------------------------------------------------- requests
export function get8<T>(path: string, guard: (v: unknown) => v is T, query?: Query, signal?: AbortSignal): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { query, signal });
}
/** POST mutation: Idempotency-Key always; If-Match when a row version is given. */
export function send8<T>(path: string, guard: (v: unknown) => v is T, body: unknown, key: string, ifMatch?: number | null): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { method: "POST", body, idempotencyKey: key, ifMatch });
}

/** A change of a record that is still open: the row version is always named. */
export function patch8<T>(path: string, guard: (v: unknown) => v is T, body: unknown, key: string, ifMatch: number): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { method: "PATCH", body, idempotencyKey: key, ifMatch });
}

/** One file for a quality record the caller works on or decides on (DEC-169): `path` is the record. */
export function uploadFile(path: string, chosen: File, key: string): Promise<ApiResponse<RecordFile>> {
  const form = new FormData();
  form.set("file", chosen, chosen.name);
  return apiRequest(`${path}/files`, file, { method: "POST", form, idempotencyKey: key, timeoutMs: UPLOAD_MS });
}

/** Query keys of the PHASE_08 pages (all under "p8": one invalidation refreshes them together). */
export const K8 = {
  all: ["p8"] as const,
  inspections: ["p8", "inspections"] as const,
  ncrs: ["p8", "ncrs"] as const,
  capa: ["p8", "capa"] as const,
  permits: ["p8", "permits"] as const,
  submissions: ["p8", "submissions"] as const,
  releases: ["p8", "releases"] as const,
  returns: ["p8", "returns"] as const,
  ref: ["p8", "ref"] as const,
};

/** Matrix v8.0 / v8.1 actions (migrations 0803, 0808). Cosmetic in the UI: the server re-checks every call. */
export const PERM8 = {
  inspectionRead: "quality.inspection.read",
  inspectionRecord: "quality.inspection.record",
  incomingDecide: "quality.incoming_inspection.decide",
  specRead: "quality.spec.read",
  defectRead: "quality.defect.read",
  ncrRead: "quality.ncr.read",
  ncrCreate: "quality.ncr.create",
  ncrManage: "quality.ncr.manage",
  ncrApprove: "quality.ncr.approve_action",
  ncrVerify: "quality.ncr.verify",
  ncrClose: "quality.ncr.close",
  capaManage: "quality.capa.manage",
  capaComplete: "quality.capa.complete",
  capaCheck: "quality.capa.verify_effectiveness",
  gradeRead: "quality.grade.read",
  gradePropose: "quality.actual_grade.propose",
  releaseRead: "quality.release_status.read",
  deviationRead: "quality.deviation.read",
  deviationRequest: "quality.deviation.request",
  deviationApprove: "quality.deviation.approve",
  deviationRevoke: "quality.deviation.revoke",
  dispositionDecide: "quality.qc_disposition.decide",
  dispositionReverse: "quality.qc_disposition.reverse",
  productHoldRead: "quality.product_hold.read",
  productHoldApply: "quality.product_hold.apply",
  productHoldRelease: "quality.product_hold.release",
  recordWithdraw: "quality.release_record.withdraw",
  recordCorrect: "quality.release_record.correct",
  evidenceUpload: "quality.evidence.upload",
} as const;
