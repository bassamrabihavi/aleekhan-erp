// PHASE_07 operations (docs/api/planned/phase-07.yaml, work ahead; served since 07.4) used by the UI of step 07.5:
// the operator terminal (page 23), the supervisor and the shift handover (page 28), the production lines (page 22) and the
// hall board (page 48), repair orders and measuring instruments (page 51). Types mirror backend platform_core/api/phase07/serializers.py; the guards check the required
// keys of every body. Pieces are integers; minutes are decimal TEXT. No answer carries an SWU figure:
// `standard_state` is NOT_DECIDED and the earned minutes are null (DEC-113), so the pages show «تعیین نشده».
import { apiRequest, type ApiResponse, type Query } from "./http";
import { pageOf, shape, type Page } from "./phase01";

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);
const list = <T>(v: unknown, item: (x: unknown) => x is T): v is T[] => Array.isArray(v) && v.every(item);

// ------------------------------------------------------------------------------------------- terminal (23)
export interface WorkItem {
  batch_operation_id: string;
  batch_no: string;
  serial_number: string;
  operation_title_fa: string;
  line_id: string | null;
  done_qty: number;
  remaining_qty: number;
  running_activity_id: string | null;
  start_blockers: string[];
}
export interface TerminalEntry {
  entry_id: string;
  batch_operation_id: string;
  /** If-Match of the correction (reverseProductionEntry). */
  batch_operation_row_version: number;
  serial_number: string;
  operation_title_fa: string;
  kind: "OUTPUT" | "SCRAP" | "REWORK_OPEN";
  qty: number;
  occurred_at: string;
  reversed: boolean;
}
/** Whose turn a correction is now (DEC-117 (a); employer 2026-12-24): the line, or only the production manager. */
export type CorrectedBy = "LINE" | "PRODUCTION_MANAGER";
export type ShiftStatus = "OPEN" | "HANDOVER_PENDING" | "CLOSED" | "WITHDRAWN";
export interface TerminalShift {
  shift_instance_id: string;
  business_date: string;
  planned_start_at: string;
  planned_end_at: string;
  status: ShiftStatus;
  corrected_by: CorrectedBy;
  /** From this moment on corrected_by is PRODUCTION_MANAGER also when nobody handed the shift over. */
  line_corrects_until: string;
}
export interface TerminalWork {
  items: WorkItem[];
  line: { line_id: string; code: string; title_fa: string } | null;
  shift: TerminalShift | null;
  recent_entries: TerminalEntry[];
  recent_truncated: boolean;
  server_time: string;
  offline_capture_allowed: boolean;
  truncated: boolean;
}

// ------------------------------------------------------------------------------------------- activities
export interface Activity {
  activity_id: string;
  batch_operation_id: string;
  pass_kind: "FIRST" | "REWORK";
  rework_order_id: string | null;
  state: "RUNNING" | "PAUSED" | "CLOSED";
  participants: { member_id: string; from_at: string; to_at: string | null }[];
  station_id: string | null;
  machine_id: string | null;
  started_at: string;
  closed_at: string | null;
  overlap_flag: boolean;
  warnings: string[];
  row_version: number;
}
export interface LedgerEntry {
  entry_id: string;
  transaction_id: string;
  work_batch_id: string;
  batch_operation_id: string;
  kind: string;
  qty: number;
  reverses_entry_id: string | null;
  occurred_at: string;
  recorded_by: string | null;
  corrected_by: CorrectedBy;
}
export interface PostingResult {
  transaction_id: string;
  entries: LedgerEntry[];
  batch_operation: { batch_operation_id: string; row_version: number };
}
export interface BatchOperation {
  batch_operation_id: string;
  opc_operation_id: string;
  seq_label: string;
  title_fa: string;
  line_id: string | null;
  state: string;
  quality_gate: boolean;
  wip_ready_qty: number;
  out_qty: number;
  /** What would refuse a start now; skill, machine and people are checked by the start itself. */
  start_blockers: string[];
  row_version: number;
}
/** Units that go through an operation once more (listReworkOrders). */
export interface ReworkOrder {
  rework_order_id: string;
  work_batch_id: string;
  batch_operation_id: string;
  qty: number;
  returned_qty: number;
  scrapped_qty: number;
  state: "OPEN" | "IN_PROGRESS" | "DONE" | "CANCELLED";
}

/** Who of another line can help (findLineHelpers): what is needed to choose him, nothing else. */
export interface LineHelper {
  member_id: string;
  display_label: string;
  home_line_id: string | null;
  home_line_title_fa: string | null;
  busy: boolean;
  /** The username, only when another active user has the same name (REV-1964); a server without the field sends nothing. */
  name_mark?: string | null;
}
export interface LineHelpers {
  items: LineHelper[];
  truncated: boolean;
}
/** What the start of one operation will check of people and machine (getStartNeeds). `skill_approved` is only yes or no. */
export interface StartNeeds {
  batch_operation_id: string;
  max_persons: number;
  machine_classes: { resource_class_id: string; label_fa: string }[];
  skill_needed: boolean;
  people: { member_id: string; skill_approved: boolean }[];
}

/** A batch as the search for a correction needs it (listWorkBatches). */
export interface WorkBatch {
  work_batch_id: string;
  batch_no: string;
  serial_number: string;
  status: string;
}
export type TransferStatus = "PROPOSED" | "ACCEPTED" | "DISPUTED" | "WITHDRAWN" | "SENT_BACK";
/** Complete sets handed over between two lines. `proposed_qty` and `received_qty` stay the first figures, also after the
 * count was sent back; `sent_back_qty` of them do not count any more. */
export interface BatchTransfer {
  batch_transfer_id: string;
  work_batch_id: string;
  batch_no: string;
  serial_number: string;
  from_line_id: string;
  from_line_title_fa: string;
  to_line_id: string;
  to_line_title_fa: string;
  proposed_qty: number;
  received_qty: number | null;
  status: TransferStatus;
  proposed_by: string;
  proposed_at: string;
  received_at: string | null;
  sent_back_qty: number | null;
  sent_back_at: string | null;
  send_back_reason: string | null;
  recount_of: string | null;
  /** Its new count, once the sender has counted again. */
  recounted_by_transfer_id: string | null;
  /** Who may send the count back now; null unless ACCEPTED. */
  corrected_by: CorrectedBy | null;
  row_version: number;
}
/** What became of an own write whose answer was lost (closeCommand): NOT_RECORDED is final, its key is closed. */
export interface CommandOutcome {
  state: "RECORDED" | "NOT_RECORDED" | "IN_PROGRESS";
  as_of: string;
}

// ------------------------------------------------------------------------------------------- shifts (28)
export interface ShiftTarget {
  revision_no: number;
  target_person_min: string;
  source: "PLAN" | "ADJUSTED";
  reason: string;
  created_by: string | null;
  created_at: string;
}
export interface ShiftInstance {
  shift_instance_id: string;
  line_id: string;
  business_date: string;
  shift_id: string;
  planned_start_at: string;
  planned_end_at: string;
  status: ShiftStatus;
  supervisor_user_id: string;
  targets: ShiftTarget[];
  handover_id: string | null;
  /** While HANDOVER_PENDING: who alone decides it (DEC-118 (a)); null until the next day is opened. */
  receiver_user_id: string | null;
  /** The shift of receiver_user_id; the way to replace him when he is absent. */
  receiver_shift_instance_id: string | null;
  corrected_by: CorrectedBy;
  line_corrects_until: string;
  row_version: number;
}
export interface NamedUser {
  user_id: string;
  display_name: string;
}
/** getShiftSupervisorChoice, for the production manager alone: which handovers wait for the supervisor of this shift, and
 * who may take over from him. Nobody is offered while none waits. */
export interface SupervisorChoice {
  shift_instance_id: string;
  supervisor: NamedUser;
  replaced_at: string | null;
  waiting_handovers: { handover_id: string; shift_instance_id: string; business_date: string; given_by: string; submitted_at: string }[];
  /** `name_mark` as in LineHelper. */
  candidates: (NamedUser & { name_mark?: string | null })[];
  row_version: number;
}
/** getShiftPlan: the shifts the approved calendar has for the line today (one, on a working day). */
export interface ShiftPlan {
  line_id: string;
  business_date: string;
  calendar_approved: boolean;
  shifts: { shift_id: string; title_fa: string; planned_start_at: string; planned_end_at: string; shift_instance_id: string | null }[];
}
export interface PresenceBoard {
  shift_instance_id: string;
  /** name_mark: as in LineHelper */
  people: { member_id: string; display_label: string; present: boolean | null; name_mark?: string | null }[];
  recorded_at: string | null;
  row_version: number;
}
export interface PresenceResult {
  shift_instance_id: string;
  entries: { member_id: string; present: boolean }[];
  row_version: number;
}
export interface PerformanceRow {
  member_id: string;
  display_label: string;
  opc_operation_id: string;
  operation_title_fa: string;
  good_qty: number;
  scrap_qty: number;
  rework_qty: number;
  group_work: boolean;
  worked_person_min: string;
  rework_person_min: string;
  excluded_stop_min: string;
  earned_standard_person_min: string | null;
  standard_state: string;
}
export interface Performance {
  shift_instance_id: string;
  rows: PerformanceRow[];
  as_of: string;
  truncated: boolean;
}
export interface HandoverLine {
  batch_operation_id: string;
  batch_no: string;
  serial_number: string;
  operation_title_fa: string;
  ready_qty: number;
  rework_open_qty: number;
  qc_undecided_qty: number;
  counted_qty: number | null;
}
export interface Handover {
  handover_id: string;
  shift_instance_id: string;
  status: "SUBMITTED" | "ACCEPTED" | "DISPUTED";
  wip_lines: HandoverLine[];
  open_downtime_ids: string[];
  open_activity_ids: string[];
  open_offline_conflict_count: number;
  note: string;
  given_by: string;
  received_by: string | null;
  same_person: boolean;
  submitted_at: string;
  decided_at: string | null;
  row_version: number;
}

// ------------------------------------------------------------------------------------------- stops, lists
export type ReasonKind = "LINE_STOP" | "PAUSE" | "SCRAP" | "REWORK" | "MATERIAL_WASTE";
export interface ReasonCode {
  reason_code_id: string;
  kind: ReasonKind;
  code: string;
  title_fa: string;
  outside_operator_control: boolean | null; // null: the factory has not decided it yet
  needs_machine: boolean;
  status: "PROPOSED" | "ACTIVE" | "RETIRED";
  row_version: number;
}
export interface Station {
  station_id: string;
  line_id: string;
  code: string;
  title_fa: string;
  status: "ACTIVE" | "INACTIVE";
  row_version: number;
}
export interface ProductionStop {
  production_downtime_id: string;
  line_id: string;
  station_id: string | null;
  activity_id: string | null;
  reason_code_id: string;
  machine_downtime_id: string | null;
  started_at: string;
  ended_at: string | null;
  status: "OPEN" | "RESOLVED" | "CANCELLED" | "VOIDED";
  recorded_at: string;
  /** recorded by the production manager after its day had ended (packet part 4, question 10) */
  recorded_late: boolean;
  late_reason: string | null;
  /** a finished late stop that was entered wrongly; its first entry stays (DEC-164) */
  voided_by: NamedUser | null;
  voided_at: string | null;
  void_reason: string | null;
  /** false: the minutes of this late stop count for nobody any more, because it no longer matches the stop of its machine
   * (REV-2103); a server without the field sends nothing. */
  counts_for_people?: boolean;
  row_version: number;
}

// ------------------------------------------------------------------------------------------- boards (22, 48)
export interface LineRow {
  line_id: string;
  line_code: string;
  line_title_fa: string;
  shift_instance_id: string | null;
  work_batch_id: string | null;
  batch_no: string | null;
  serial_number: string | null;
  batch_operation_id: string | null;
  opc_operation_id: string | null;
  operation_title_fa: string | null;
  wip_ready_qty: number;
  out_qty: number;
  earned_standard_person_min: string | null;
  standard_state: string;
  open_downtime_count: number;
}
export interface LineBoard {
  items: LineRow[];
  as_of: string;
  truncated: boolean;
}
export type HallState = "RUNNING" | "STOPPED" | "NO_SHIFT";
export interface HallLine {
  line_code: string;
  line_title_fa: string;
  state: HallState;
  achievement_percent: null;
  achievement_state: string;
  alert_codes: string[];
}
export interface HallBoard {
  business_date: string;
  shift_title_fa: string | null;
  shift_start_at: string | null;
  shift_end_at: string | null;
  lines: HallLine[];
  as_of: string;
  truncated: boolean;
}

// ------------------------------------------------------------------------------------------- maintenance (51)
export type OrderKind = "REPAIR" | "PLANNED_SERVICE";
export type OrderStatus = "OPEN" | "DONE" | "CANCELLED";
export interface SparePartNeed {
  spare_part_need_id: string;
  material_id: string | null;
  description: string;
  qty: string;
  uom: string;
  /** Always null today: the server has no command that sets it. */
  supply_reference: string | null;
}
export interface MaintenanceOrder {
  maintenance_order_id: string;
  order_no: string;
  machine_id: string;
  kind: OrderKind;
  machine_downtime_id: string | null;
  due_on: string | null;
  description: string;
  status: OrderStatus;
  spare_parts: SparePartNeed[];
  opened_by: string;
  opened_at: string;
  closed_at: string | null;
  /** Only DONE. */
  result_note: string | null;
  /** Only CANCELLED. */
  cancellation_reason: string | null;
  row_version: number;
}
export type CalibrationState = "VALID" | "EXPIRED" | "FAILED" | "NEVER_CALIBRATED";
/** Only ATTACHED is a certificate; the other three keep «بدون گواهی» (employer, 2026-12-24). */
export type CertificateState = "NONE" | "CHECKING" | "REJECTED" | "ATTACHED";
export interface MeasuringInstrument {
  instrument_id: string;
  instrument_no: string;
  title_fa: string;
  calibration_valid_until: string | null;
  calibration_state: CalibrationState;
  /** Of the latest calibration; null when there is none. */
  certificate_state: CertificateState | null;
  status: "ACTIVE" | "RETIRED";
  row_version: number;
}
export interface CalibrationRecord {
  calibration_record_id: string;
  instrument_id: string;
  calibrated_on: string;
  valid_until: string | null;
  certificate_document_revision_id: string | null;
  certificate_state: CertificateState;
  result: "PASS" | "FAIL";
  recorded_by: string;
}
export interface MaintenanceUnit {
  code: string;
  label_fa: string;
}

// ------------------------------------------------------------------------------------------- guards
const work = shape<WorkItem>("batch_operation_id", "batch_no", "serial_number", "operation_title_fa", "done_qty", "remaining_qty", "running_activity_id", "start_blockers");
const own = shape<TerminalEntry>("entry_id", "batch_operation_row_version", "kind", "qty", "occurred_at", "reversed");
const activity = shape<Activity>("activity_id", "batch_operation_id", "state", "participants", "station_id", "row_version");
const entry = shape<LedgerEntry>("entry_id", "batch_operation_id", "kind", "qty", "reverses_entry_id", "occurred_at", "corrected_by");
const batchOp = shape<BatchOperation>("batch_operation_id", "title_fa", "seq_label", "row_version");
const rework = shape<ReworkOrder>("rework_order_id", "work_batch_id", "batch_operation_id", "qty", "returned_qty", "scrapped_qty", "state");
const shift = shape<ShiftInstance>("shift_instance_id", "line_id", "business_date", "status", "targets", "handover_id", "receiver_user_id", "receiver_shift_instance_id", "corrected_by", "line_corrects_until", "row_version");
const helper = shape<LineHelper>("member_id", "display_label", "home_line_id", "home_line_title_fa", "busy");
const needClass = shape<StartNeeds["machine_classes"][number]>("resource_class_id", "label_fa");
const needPerson = shape<StartNeeds["people"][number]>("member_id", "skill_approved");
const named = shape<NamedUser>("user_id", "display_name");
const waits = shape<SupervisorChoice["waiting_handovers"][number]>("handover_id", "business_date", "submitted_at");
const batch = shape<WorkBatch>("work_batch_id", "batch_no", "serial_number", "status");
const transfer = shape<BatchTransfer>("batch_transfer_id", "work_batch_id", "batch_no", "serial_number", "from_line_id", "from_line_title_fa", "to_line_id", "to_line_title_fa", "proposed_qty", "received_qty", "status", "proposed_by", "sent_back_qty", "send_back_reason", "recounted_by_transfer_id", "corrected_by", "row_version");
const reason = shape<ReasonCode>("reason_code_id", "kind", "title_fa", "outside_operator_control", "needs_machine", "status");
const station = shape<Station>("station_id", "line_id", "title_fa", "status");
const stop = shape<ProductionStop>("production_downtime_id", "line_id", "reason_code_id", "started_at", "status", "row_version");
const perf = shape<PerformanceRow>("member_id", "display_label", "operation_title_fa", "good_qty", "worked_person_min", "standard_state");
const lineRow = shape<LineRow>("line_id", "line_title_fa", "shift_instance_id", "batch_operation_id", "operation_title_fa", "wip_ready_qty", "out_qty", "standard_state", "open_downtime_count");
const hallLine = shape<HallLine>("line_code", "line_title_fa", "state", "achievement_percent", "achievement_state", "alert_codes");
const handover = shape<Handover>("handover_id", "shift_instance_id", "status", "wip_lines", "open_downtime_ids", "open_activity_ids", "same_person", "row_version");

const need = shape<SparePartNeed>("spare_part_need_id", "description", "qty", "uom", "supply_reference");
const orderRow = shape<MaintenanceOrder>("maintenance_order_id", "order_no", "machine_id", "kind", "machine_downtime_id", "due_on", "description", "status", "spare_parts", "opened_by", "opened_at", "closed_at", "result_note", "cancellation_reason", "row_version");
const repair = (v: unknown): v is MaintenanceOrder => orderRow(v) && list(v.spare_parts, need);
const instrument = shape<MeasuringInstrument>("instrument_id", "instrument_no", "title_fa", "calibration_valid_until", "calibration_state", "certificate_state", "status", "row_version");
const calibration = shape<CalibrationRecord>("calibration_record_id", "instrument_id", "calibrated_on", "valid_until", "certificate_document_revision_id", "certificate_state", "result", "recorded_by");
const unit = shape<MaintenanceUnit>("code", "label_fa");
/** A list that says when the server read it. */
export interface DatedPage<T> extends Page<T> {
  as_of: string;
}
const datedPageOf = <T>(item: (x: unknown) => x is T) => {
  const plain = pageOf(item);
  return (v: unknown): v is DatedPage<T> => plain(v) && typeof (v as { as_of?: unknown }).as_of === "string";
};

export const g7 = {
  terminal: (v: unknown): v is TerminalWork => isObj(v) && list(v.items, work) && list(v.recent_entries, own) && "line" in v && "shift" in v && typeof v.server_time === "string" && v.offline_capture_allowed === false,
  activity,
  activityPage: pageOf(activity),
  posting: (v: unknown): v is PostingResult => isObj(v) && typeof v.transaction_id === "string" && list(v.entries, entry) && isObj(v.batch_operation),
  entryPage: pageOf(entry),
  /** every operation of the batch at once: this read has no pages */
  batchOps: (v: unknown): v is { items: BatchOperation[] } => isObj(v) && list(v.items, batchOp),
  batch,
  batchPage: pageOf(batch),
  rework,
  reworkPage: pageOf(rework),
  transfer,
  transferPage: pageOf(transfer),
  helpers: (v: unknown): v is LineHelpers => isObj(v) && list(v.items, helper) && typeof v.truncated === "boolean",
  startNeeds: (v: unknown): v is StartNeeds => isObj(v) && typeof v.max_persons === "number" && typeof v.skill_needed === "boolean" && list(v.machine_classes, needClass) && list(v.people, needPerson),
  supervisorChoice: (v: unknown): v is SupervisorChoice => isObj(v) && named(v.supervisor) && list(v.waiting_handovers, waits) && list(v.candidates, named) && typeof v.row_version === "number",
  outcome: (v: unknown): v is CommandOutcome => isObj(v) && ["RECORDED", "NOT_RECORDED", "IN_PROGRESS"].includes(String(v.state)),
  shift,
  shiftPage: pageOf(shift),
  shiftPlan: (v: unknown): v is ShiftPlan => isObj(v) && Array.isArray(v.shifts) && typeof v.calendar_approved === "boolean",
  presence: (v: unknown): v is PresenceBoard => isObj(v) && Array.isArray(v.people) && typeof v.row_version === "number",
  presenceResult: (v: unknown): v is PresenceResult => isObj(v) && Array.isArray(v.entries) && typeof v.row_version === "number",
  performance: (v: unknown): v is Performance => isObj(v) && list(v.rows, perf) && typeof v.as_of === "string",
  handover,
  reasonPage: pageOf(reason),
  stationPage: pageOf(station),
  stop,
  stopPage: pageOf(stop),
  lineBoard: (v: unknown): v is LineBoard => isObj(v) && list(v.items, lineRow) && typeof v.as_of === "string",
  hallBoard: (v: unknown): v is HallBoard => isObj(v) && list(v.lines, hallLine) && typeof v.as_of === "string" && typeof v.business_date === "string" && "shift_end_at" in v,
  repair,
  repairPage: datedPageOf(repair),
  instrument,
  instrumentPage: datedPageOf(instrument),
  calibration,
  calibrationPage: datedPageOf(calibration),
  units: (v: unknown): v is { items: MaintenanceUnit[] } => isObj(v) && list(v.items, unit),
};

// ------------------------------------------------------------------------------------------- requests
/** The hall network can hang without an error: after this time a request counts as unanswered (REV-1055). */
export const ANSWER_MS = 15_000;
/** A file of up to 25 MB over the hall network needs longer. */
export const UPLOAD_MS = 180_000;

export function get7<T>(path: string, guard: (v: unknown) => v is T, query?: Query, signal?: AbortSignal): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { query, signal, timeoutMs: ANSWER_MS });
}
/** POST mutation: Idempotency-Key always; If-Match when a row version is given. A FormData body goes out as a file upload. */
export function send7<T>(path: string, guard: (v: unknown) => v is T, body: unknown, key: string, ifMatch?: number | null): Promise<ApiResponse<T>> {
  const upload = body instanceof FormData;
  return apiRequest(path, guard, { method: "POST", ...(upload ? { form: body } : { body }), idempotencyKey: key, ifMatch, timeoutMs: upload ? UPLOAD_MS : ANSWER_MS });
}

/** Query keys of the PHASE_07 pages (all under "p7": one invalidation refreshes them together). */
export const K7 = {
  all: ["p7"] as const,
  terminal: ["p7", "terminal"] as const,
  shift: ["p7", "shift"] as const,
  stops: ["p7", "stops"] as const,
  lines: ["p7", "lines"] as const,
  hall: ["p7", "hall"] as const,
  ref: ["p7", "ref"] as const,
  maint: ["p7", "maint"] as const,
};

/** Matrix v7.0 actions (DEC-112 (a) APPROVED, migration 0703). Cosmetic in the UI: the server re-checks every call. */
export const PERM7 = {
  activityRead: "production.activity.read",
  activityRecord: "production.activity.record",
  ledgerRead: "production.ledger.read",
  ledgerReverse: "production.ledger.reverse",
  batchRead: "production.batch.read",
  reworkRead: "production.rework.read",
  transferPropose: "production.transfer.propose",
  transferReceive: "production.transfer.receive",
  shiftRead: "production.shift.read",
  shiftManage: "production.shift.manage",
  targetManage: "production.shift_target.manage",
  performanceRead: "production.performance.read",
  downtimeRead: "production.downtime.read",
  downtimeRecord: "production.downtime.record",
  reasonRead: "production.reason_code.read",
  stationRead: "production.station.read",
  boardRead: "production.public_board.read",
  repairRead: "maintenance.order.read",
  repairManage: "maintenance.order.manage",
  instrumentRead: "maintenance.instrument.read",
  instrumentManage: "maintenance.instrument.manage",
} as const;
