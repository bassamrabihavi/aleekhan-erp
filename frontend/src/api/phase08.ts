// PHASE_08 operations (docs/api/planned/phase-08.yaml, work ahead; served since 08.4) used by page 24 (step 08.5): the
// inspection of a material lot with its measurements, defects and files, the decision of the quality manager, the material
// standards and the compulsory case (NCR). Types mirror backend platform_core/api/phase08/{product_serializers,serializers}.py;
// the guards check the required keys of every body. Quantities and measured values are decimal TEXT, never a JSON number.
import { apiRequest, type ApiResponse, type Query } from "./http";
import { pageOf, shape, type Page } from "./phase01";

export type InspectionStatus = "DRAFT" | "SUBMITTED" | "DECIDED" | "CANCELLED";
export type LotDisposition = "RELEASE" | "REJECT_LOT" | "KEEP_ON_HOLD";
export type Severity = "CRITICAL" | "MAJOR" | "MINOR";

/** An inspection of a material lot (kind INCOMING); the fields of products are left out. */
export interface LotInspection {
  inspection_id: string;
  inspection_no: string;
  kind: string;
  status: InspectionStatus;
  material_lot_id: string | null;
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
  /** false: registered for this record by document control, not yet attached by the inspector. */
  attached: boolean;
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
  approved_revision_id: string | null;
}
export interface SpecRevision {
  spec_revision_id: string;
  spec_id: string;
  revision_no: number;
  status: string;
  characteristics: Characteristic[];
}
export interface EffectiveSpec {
  spec_revision: SpecRevision | null;
  reason: "RESOLVED" | "NO_APPROVED_SPEC" | "AMBIGUOUS";
}
export interface Ncr {
  ncr_id: string;
  ncr_no: string;
  state: string;
  material_lot_id: string | null;
  severity: Severity;
  title_fa: string;
  created_at: string;
}

// ------------------------------------------------------------------------------------------- guards
type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);
const inspectionKeys = shape<LotInspection>("inspection_id", "inspection_no", "kind", "status", "material_lot_id", "spec_revision_id", "row_version");
const inspection = (v: unknown): v is LotInspection => inspectionKeys(v) && Array.isArray(v.replaced_critical_defect_ids);
const measurement = shape<Measurement>("measurement_id", "characteristic_no", "sample_no", "judgement");
const defect = shape<FoundDefect>("inspection_defect_id", "defect_id", "severity");
const revisionKeys = shape<SpecRevision>("spec_revision_id", "spec_id", "revision_no", "status");
const revision = (v: unknown): v is SpecRevision => revisionKeys(v) && Array.isArray(v.characteristics);
const ncr = shape<Ncr>("ncr_id", "ncr_no", "state", "severity", "title_fa");

export const g8 = {
  inspection,
  inspectionPage: pageOf(inspection),
  measurement,
  measurementPage: pageOf(measurement),
  defect,
  defectPage: pageOf(defect),
  filePage: pageOf(shape<RecordFile>("document_revision_id", "title_fa", "original_name", "attached")),
  codePage: pageOf(shape<DefectCode>("defect_id", "code", "name_fa", "applies_to", "severity", "status")),
  specPage: pageOf(shape<QualitySpec>("spec_id", "code", "subject", "approved_revision_id")),
  revision,
  effective: (v: unknown): v is EffectiveSpec => isObj(v) && typeof v.reason === "string" && (v.spec_revision === null || revision(v.spec_revision)),
  ncr,
  ncrPage: pageOf(ncr),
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

/** Query keys of the PHASE_08 pages (all under "p8": one invalidation refreshes them together). */
export const K8 = {
  all: ["p8"] as const,
  inspections: ["p8", "inspections"] as const,
  ncrs: ["p8", "ncrs"] as const,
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
} as const;
