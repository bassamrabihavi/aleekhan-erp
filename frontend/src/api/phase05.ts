// PHASE_05 operations (docs/api/openapi-draft.yaml 0.15.0-draft, steps 05.4 / 05.6) used by the UI of step 05.5: planning
// programs / forecast / aggregate demand (page 30), committed schedule, commitments, FastTrack (page 31), capacity
// scenarios, transfers, runs, impact (page 32), machines / downtimes / machine calendar (page 51), calendars and
// their revisions (resource calendar editor, §10.7) and the control tower (page 3). Types mirror the response
// schemas (backend platform_core/api/phase05/serializers.py); guards check the required keys of every body.
// Quantities and minutes are decimal TEXT end to end (never a JSON number); an unknown value is null and is shown
// as an honest state («نامشخص»), never 0. Person-minutes and machine-minutes are separate figures, never summed.
// No SWU figure exists (DEC-012 open).
import { apiRequest, type ApiResponse, type Query } from "./http";
import { pageOf, shape, type Page } from "./phase01";

export type { Page };

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);

export interface CheckProblem5 {
  code: string;
  severity: "BLOCKING" | "WARNING";
  ref_kind: string | null;
  ref_id: string | null;
  message_fa: string;
}

// ----------------------------------------------------------------------------------------- programs (30)
export type ProgramKind = "SEASON" | "MONTH" | "WEEK" | "CAMPAIGN";
export interface PlanningProgram {
  program_id: string;
  kind: ProgramKind;
  code: string;
  title_fa: string;
  parent_program_id: string | null;
  period_start: string;
  period_end: string;
  current_version_id: string | null;
  row_version: number;
  created_at: string;
}
export interface ProgramVersion {
  program_version_id: string;
  program_id: string;
  version_no: number;
  status: "DRAFT" | "SUBMITTED" | "APPROVED" | "REJECTED" | "SUPERSEDED" | "CLOSED";
  based_on_version_id: string | null;
  change_reason: string | null;
  forecast_line_count: number;
  submitted_by: string | null;
  decided_by: string | null;
  decided_at: string | null;
  decision_reason: string | null;
  row_version: number;
  created_at: string;
}
export interface ForecastLine {
  forecast_line_id: string;
  program_version_id: string;
  customer_id: string | null;
  product_id: string;
  style_id: string | null;
  quantity: string;
  uom_code: string;
  period_start: string;
  period_end: string;
  note: string | null;
  row_version: number;
}
export interface AggregateDemandRow {
  forecast_line_id: string;
  period_start: string;
  period_end: string;
  product_id: string;
  style_id: string | null;
  customer_id: string | null;
  uom_code: string;
  forecast_qty: string;
  firm_qty: string;
  forecast_consumed_qty: string;
  forecast_remaining_qty: string;
  total_demand_qty: string;
  firm_order_count: number;
  consumption_pending: boolean;
  /** 05.6 (REV-0539): ledger quantity whose order no longer matches; excluded from the remaining forecast. */
  forecast_consumed_stale_qty: string;
  consumption_stale: boolean;
}
export interface AggregateDemand {
  program_version_id: string;
  as_of: string;
  consumption_rule_version: string | null;
  rows: AggregateDemandRow[];
  problems: CheckProblem5[];
}
export interface ConsumptionPreview {
  program_version_id: string;
  rule_version: string | null;
  preview_hash: string;
  consumptions: { forecast_line_id: string; order_line_id: string; consumed_qty: string }[];
  unmatched_order_line_ids: string[];
  problems: CheckProblem5[];
}

export interface Demand {
  order_line_id: string;
  order_id: string;
  serial_id: string | null;
  product_id: string;
  style_revision_id: string | null;
  quantity: string;
  uom_code: string;
  requested_due_date: string | null;
  order_status: string;
  technical_package_status: string;
  opc_revision_id: string | null;
  current_commitment_id: string | null;
  fast_track: boolean;
  committable: boolean;
}

// ----------------------------------------------------------------------------------------- resources
export interface LineInstance {
  line_id: string;
  code: string;
  title_fa: string;
  product_type_ids: string[];
  calendar_id: string | null;
  org_unit_id: string | null;
  status: "ACTIVE" | "INACTIVE";
  row_version: number;
}
export interface ResourceCalendar {
  calendar_id: string;
  code: string;
  title_fa: string;
  scope_kind: string;
  approved_revision_id: string | null;
  row_version: number;
}
export interface ShiftDef {
  shift_code: string;
  title_fa: string;
  start_local: string;
  end_local: string;
  crosses_midnight: boolean;
  breaks: { start_local: string; end_local: string; counts_as_work: boolean }[];
}
export interface CalendarRevision {
  calendar_revision_id: string;
  calendar_id: string;
  revision_no: number;
  status: "DRAFT" | "SUBMITTED" | "APPROVED" | "REJECTED" | "SUPERSEDED";
  time_zone: string;
  valid_from: string;
  valid_to: string | null;
  change_reason: string | null;
  shifts: ShiftDef[];
  week_pattern: { iso_weekday: number; shift_codes: string[] }[];
  rotation: unknown;
  exceptions: { date: string; kind: string; shift_codes: string[]; note: string }[];
  submitted_by: string | null;
  decided_by: string | null;
  decided_at: string | null;
  row_version: number;
}
export interface WorkingWindows {
  calendar_revision_id: string;
  from: string;
  to: string;
  crew_code: string | null;
  windows: { start_at: string; end_at: string; shift_code: string; crew_code: string | null }[];
  short_days: string[];
  working_minutes: string;
}
export interface WorkforceMember {
  member_id: string;
  display_label: string;
  user_id: string | null;
  home_line_id: string | null;
  crew_code: string | null;
  status: string;
  row_version: number;
  /** Only in the list: the username, when another active user has the same name (REV-1964). */
  name_mark?: string | null;
}

/** A skill of a person for one class of work (listMemberSkills). */
export interface MemberSkill {
  skill_validity_id: string;
  skill_status: "TRAINED" | "LEARNER";
  valid_from: string;
  /** the first day it does not hold any more */
  valid_to: string | null;
  status: string;
}

// ----------------------------------------------------------------------------------------- maintenance (51)
export interface Machine {
  machine_id: string;
  code: string;
  title_fa: string;
  resource_class_id: string;
  home_line_id: string | null;
  shared: boolean;
  slots_approved: number | null;
  slots_proposed: number | null;
  status: "IN_SERVICE" | "DOWN" | "RETIRED";
  row_version: number;
}
export type DowntimeKind = "PLANNED_SERVICE" | "BREAKDOWN" | "CLEANING" | "RESERVED";
export interface Downtime {
  downtime_id: string;
  machine_id: string;
  kind: DowntimeKind;
  reason_text: string;
  reported_at: string;
  start_at: string;
  estimated_recovery_at: string | null;
  actual_recovery_at: string | null;
  status: "OPEN" | "RELEASED" | "CANCELLED";
  recorded_by: string;
  row_version: number;
}
export interface MachineCalendar {
  machine_id: string;
  from: string;
  to: string;
  slots: number | null;
  available_windows: { start_at: string; end_at: string }[];
  downtime_ids: string[];
  status: "OK" | "NO_APPROVED_CALENDAR";
}
export interface CapacityDay {
  date: string;
  minutes: string | null;
}
export interface AvailableCapacity {
  first_day: string;
  last_day: string;
  basis: string;
  lines: { line_id: string; calendar_id: string | null; calendar_revision_ids: string[]; days: CapacityDay[] }[];
  persons: { member_id: string; line_id: string | null; days: CapacityDay[] }[];
  machines: { machine_id: string; line_id: string | null; slots: number; slots_approved: boolean; days: CapacityDay[] }[];
  problems: CheckProblem5[];
}

// ----------------------------------------------------------------------------------------- scenarios (32)
export type ScenarioKind = "WHAT_IF" | "WHAT_IF_UNVERIFIED" | "COMMIT_CANDIDATE" | "REPAIR";
export interface CapacityScenario {
  scenario_id: string;
  code: string;
  title_fa: string;
  kind: ScenarioKind;
  status: "DRAFT" | "ARCHIVED";
  horizon_from: string;
  horizon_to: string;
  demand_scope: { program_version_id: string | null; order_line_ids: string[] };
  base_schedule_version_id: string | null;
  repair_trigger_kind: string | null;
  latest_run_id: string | null;
  created_by: string;
  row_version: number;
}
export interface TransferEffect {
  line_id: string | null;
  capacity_person_min_delta: string | null;
  capacity_machine_slot_min_delta: string | null;
  planned_person_min: string | null;
  planned_serials: number | null;
  late_serials: number | null;
  unscheduled_serials: number | null;
}
export interface ResourceTransfer {
  transfer_id: string;
  scenario_id: string;
  from_line_id: string;
  to_line_id: string;
  member_ids: string[];
  machine_ids: string[];
  start_at: string;
  end_at: string;
  status: string;
  donor_effect: TransferEffect | null;
  receiver_effect: TransferEffect | null;
  net_effect: TransferEffect | null;
  computed_by_run_id: string | null;
  proposed_by: string;
  decided_by: string | null;
  decided_at: string | null;
  row_version: number;
}
export type RunState = "QUEUED" | "RUNNING" | "CANCEL_REQUESTED" | "CANCELLED" | "SUCCEEDED" | "FAILED";
export interface ScenarioRun {
  run_id: string;
  scenario_id: string;
  scenario_kind: ScenarioKind;
  state: RunState;
  solver_status: string | null;
  stop_reason: string | null;
  objective_value: string | null;
  best_bound: string | null;
  relative_gap: string | null;
  time_limit_seconds: number;
  input_hash: string;
  rule_set_version: string;
  rule_set_status: "APPROVED" | "TECHNICAL_DEFAULT";
  calendar_revision_ids: string[];
  job_id: string;
  approval_status: "NONE" | "APPROVED" | "REJECTED";
  applied_schedule_version_id: string | null;
  firm_commit_eligible: boolean;
  firm_commit_blockers: CheckProblem5[];
  error_code: string | null;
  queued_at: string;
  started_at: string | null;
  finished_at: string | null;
  row_version: number;
}
export interface ResourceAllocation {
  allocation_id: string;
  run_id: string;
  serial_id: string;
  order_line_id: string;
  opc_operation_id: string;
  seq_label: string;
  resource_kind: "PERSON" | "MACHINE" | "TOOL" | "RACK";
  resource_id: string;
  slot_no: number;
  line_id: string | null;
  start_at: string;
  end_at: string;
  person_min: string | null;
  machine_min: string | null;
  time_source: "PUBLISHED_STANDARD" | "PLANNING_ESTIMATE";
  fast_track: boolean;
}
export interface ConstraintViolation {
  violation_id: string;
  run_id: string;
  code: string;
  severity: "HARD" | "SOFT" | "WARNING";
  ref_kind: string | null;
  ref_id: string | null;
  message_fa: string;
  owner_module: string | null;
}
export interface Bottleneck {
  resource_kind: string;
  resource_id: string;
  load_minutes: string | null;
  available_minutes: string | null;
}
export interface CommitmentDelta {
  serial_id: string;
  current_commitment_id: string | null;
  current_date: string | null;
  scenario_date: string | null;
  delta_days: number | null;
}
export interface RunImpact {
  run_id: string;
  base_schedule_version_id: string | null;
  commitments: CommitmentDelta[];
  lines: TransferEffect[];
  bottlenecks: Bottleneck[];
  input_age_seconds: number;
}

// ----------------------------------------------------------------------------------------- schedule (31 / 3)
export interface ScheduleVersion {
  schedule_version_id: string;
  version_no: number;
  status: "COMMITTED" | "SUPERSEDED";
  source_run_id: string;
  solver_status: string;
  relative_gap: string | null;
  horizon_from: string;
  horizon_to: string;
  input_hash: string;
  unverified_constraints: string[];
  approved_by: string;
  committed_by: string;
  committed_at: string;
  row_version: number;
}
export interface OperationRow {
  operation_instance_id: string;
  schedule_version_id: string;
  serial_id: string;
  order_line_id: string;
  opc_operation_id: string;
  seq_label: string;
  title_fa: string;
  line_id: string | null;
  resource_ids: string[];
  start_at: string;
  end_at: string;
  priority_mode: string;
  frozen: boolean;
  blocked_reason_codes: string[];
}
export interface Commitment {
  commitment_id: string;
  serial_id: string;
  order_line_id: string;
  version_no: number;
  committed_date: string;
  requested_due_date: string | null;
  firmness: "FIRM" | "TENTATIVE";
  schedule_version_id: string;
  status: "ON_TRACK" | "AT_RISK" | "LATE" | "SUPERSEDED";
  unverified_constraints: string[];
  created_at: string;
}
export interface FastTrack {
  fasttrack_request_id: string;
  serial_id: string;
  order_line_id: string;
  reason: string;
  valid_until: string | null;
  status: "REQUESTED" | "APPROVED" | "REJECTED" | "WITHDRAWN" | "EXPIRED";
  donor_impact_run_id: string | null;
  requested_by: string;
  decided_by: string | null;
  decided_at: string | null;
  row_version: number;
}
export interface LineLoad {
  line_id: string;
  demand_person_min: string | null;
  available_person_min: string | null;
  demand_machine_min: string | null;
  available_machine_min: string | null;
}
export interface ControlTower {
  as_of: string;
  schedule_version_id: string | null;
  active_serial_count: number;
  commitment_counts: { on_track: number; at_risk: number; late: number; tentative: number };
  line_load: LineLoad[];
  bottlenecks: Bottleneck[];
  decisions_pending: { kind: string; ref_id: string; since: string }[];
  unavailable: { section: string; phase: string; decision_id: string | null }[];
}

// ---------------------------------------------------------------------------------------- guards
const problems = (v: unknown): boolean => Array.isArray(v) && v.every(shape<CheckProblem5>("code", "severity", "message_fa"));
const program = shape<PlanningProgram>("program_id", "kind", "code", "title_fa", "period_start", "period_end", "row_version");
const version = shape<ProgramVersion>("program_version_id", "program_id", "version_no", "status", "forecast_line_count", "row_version");
const forecast = shape<ForecastLine>("forecast_line_id", "program_version_id", "product_id", "quantity", "uom_code", "period_start", "period_end", "row_version");
const line = shape<LineInstance>("line_id", "code", "title_fa", "status", "row_version");
const calendar = shape<ResourceCalendar>("calendar_id", "code", "title_fa", "approved_revision_id", "row_version");
const calRev = shape<CalendarRevision>("calendar_revision_id", "calendar_id", "revision_no", "status", "valid_from", "shifts", "week_pattern", "row_version");
const member = shape<WorkforceMember>("member_id", "display_label", "home_line_id", "status", "row_version");
const machine = shape<Machine>("machine_id", "code", "title_fa", "status", "slots_approved", "row_version");
const downtime = shape<Downtime>("downtime_id", "machine_id", "kind", "status", "start_at", "row_version");
const scenario = shape<CapacityScenario>("scenario_id", "code", "title_fa", "kind", "status", "horizon_from", "horizon_to", "demand_scope", "row_version");
const transfer = shape<ResourceTransfer>("transfer_id", "scenario_id", "from_line_id", "to_line_id", "member_ids", "machine_ids", "status", "row_version");
const run = (v: unknown): v is ScenarioRun => shape<ScenarioRun>("run_id", "scenario_id", "scenario_kind", "state", "solver_status", "rule_set_status", "firm_commit_eligible", "approval_status", "row_version")(v) && problems(v.firm_commit_blockers);
const allocation = shape<ResourceAllocation>("allocation_id", "serial_id", "seq_label", "resource_kind", "resource_id", "start_at", "end_at", "person_min", "machine_min");
const violation = shape<ConstraintViolation>("violation_id", "code", "severity", "message_fa");
const schedule = shape<ScheduleVersion>("schedule_version_id", "version_no", "status", "horizon_from", "horizon_to", "unverified_constraints", "row_version");
const opRow = shape<OperationRow>("operation_instance_id", "serial_id", "seq_label", "title_fa", "line_id", "start_at", "end_at", "frozen", "blocked_reason_codes");
const commitment = shape<Commitment>("commitment_id", "serial_id", "committed_date", "firmness", "status", "unverified_constraints");
const fasttrack = shape<FastTrack>("fasttrack_request_id", "serial_id", "reason", "status", "row_version");

export const g5 = {
  program,
  programPage: pageOf(program),
  version,
  versionPage: pageOf(version),
  forecast,
  forecastPage: pageOf(forecast),
  demand: (v: unknown): v is AggregateDemand => isObj(v) && Array.isArray(v.rows) && problems(v.problems),
  preview: (v: unknown): v is ConsumptionPreview => isObj(v) && typeof v.preview_hash === "string" && Array.isArray(v.consumptions) && problems(v.problems),
  consumed: (v: unknown): v is Obj => isObj(v),
  demandPage: pageOf(shape<Demand>("order_line_id", "serial_id", "quantity", "uom_code", "committable")),
  line,
  linePage: pageOf(line),
  calendar,
  calendarPage: pageOf(calendar),
  calRev,
  calRevPage: pageOf(calRev),
  windows: (v: unknown): v is WorkingWindows => isObj(v) && Array.isArray(v.windows) && Array.isArray(v.short_days) && typeof v.working_minutes === "string",
  memberPage: pageOf(member),
  skillPage: pageOf(shape<MemberSkill>("skill_validity_id", "skill_status", "valid_from", "valid_to", "status")),
  machine,
  machinePage: pageOf(machine),
  downtime,
  downtimePage: pageOf(downtime),
  machineCalendar: (v: unknown): v is MachineCalendar => isObj(v) && typeof v.status === "string" && Array.isArray(v.available_windows),
  capacity: (v: unknown): v is AvailableCapacity => isObj(v) && Array.isArray(v.lines) && Array.isArray(v.machines) && problems(v.problems),
  scenario,
  scenarioPage: pageOf(scenario),
  transfer,
  transferPage: pageOf(transfer),
  run,
  runPage: pageOf(run),
  allocationPage: pageOf(allocation),
  violationPage: pageOf(violation),
  impact: (v: unknown): v is RunImpact => isObj(v) && Array.isArray(v.commitments) && Array.isArray(v.bottlenecks) && typeof v.input_age_seconds === "number",
  schedule,
  schedulePage: pageOf(schedule),
  opPage: pageOf(opRow),
  commitmentPage: pageOf(commitment),
  fasttrack,
  fasttrackPage: pageOf(fasttrack),
  tower: (v: unknown): v is ControlTower => isObj(v) && typeof v.active_serial_count === "number" && isObj(v.commitment_counts) && Array.isArray(v.line_load) && Array.isArray(v.decisions_pending),
};

// -------------------------------------------------------------------------------------- requests
export function get5<T>(path: string, guard: (v: unknown) => v is T, query?: Query, signal?: AbortSignal): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { query, signal });
}
/** POST mutation: Idempotency-Key always; If-Match when a row version is given. */
export function send5<T>(path: string, guard: (v: unknown) => v is T, body: unknown, key: string, ifMatch?: number | null): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { method: "POST", body, idempotencyKey: key, ifMatch });
}
export function patch5<T>(path: string, guard: (v: unknown) => v is T, body: unknown, key: string, ifMatch: number): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { method: "PATCH", body, idempotencyKey: key, ifMatch });
}
/** Side-effect free POST (forecast consumption preview): no Idempotency-Key, no If-Match. */
export function read5<T>(path: string, guard: (v: unknown) => v is T, body: unknown = {}): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { method: "POST", body });
}

/** Query keys of the PHASE_05 pages (all under "p5": one invalidation refreshes them together). */
export const K5 = {
  all: ["p5"] as const,
  programs: ["p5", "programs"] as const,
  schedule: ["p5", "schedule"] as const,
  scenarios: ["p5", "scenarios"] as const,
  machines: ["p5", "machines"] as const,
  calendars: ["p5", "calendars"] as const,
  resources: ["p5", "resources"] as const,
  tower: ["p5", "tower"] as const,
};

/** Matrix v5.0 actions (DEC-084 (a) APPROVED, migration 0049). Cosmetic in the UI: the server re-checks every call. */
export const PERM5 = {
  programRead: "planning.program.read",
  programManage: "planning.program.manage",
  programApprove: "planning.program.approve",
  demandRead: "planning.demand.read",
  capacityRead: "planning.capacity.read",
  scenarioRead: "planning.scenario.read",
  scenarioManage: "planning.scenario.manage",
  scenarioApprove: "planning.scenario.approve",
  scheduleRead: "planning.schedule.read",
  scheduleApply: "planning.schedule.apply",
  transferApprove: "planning.transfer.approve",
  estimateApprove: "planning.estimate.approve",
  fasttrackRequest: "planning.fasttrack.request",
  fasttrackApprove: "planning.fasttrack.approve",
  lineRead: "resource.line.read",
  calendarRead: "resource.calendar.read",
  calendarManage: "resource.calendar.manage",
  calendarApprove: "resource.calendar.approve",
  workforceRead: "resource.workforce.read",
  machineRead: "maintenance.machine.read",
  machineManage: "maintenance.machine.manage",
  downtimeRecord: "maintenance.downtime.record",
  downtimeRelease: "maintenance.downtime.release",
} as const;

/** Operations a decision keeps CLOSED: the UI shows the control disabled with this reason, never a fake success. */
export const CLOSED5 = {
  fasttrackApprove: { decision: "DEC-014", reason: "DEC-014 تأیید شده است، اما سقف مسیر سریع، کهنگی و دوره فریز هنوز تعیین نشده است؛ تا تعیین آن‌ها تأیید درخواست بسته است و مسیر سریع فقط در سناریوی مقایسه (WHAT_IF) سنجیده می‌شود." },
  materialRequirements: { decision: "DEC-015", reason: "نیاز مواد تجمیعی برنامه (getProgramMaterialRequirements) هنوز قاعده مصوب ندارد و در API پیاده نشده است (PHASE_06، DEC-015)." },
  layoutEdit: { decision: "C-33", reason: "ویرایش چیدمان صفحه در فاز ۱۱ ساخته می‌شود." },
} as const;
