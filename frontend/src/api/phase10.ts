// PHASE_10 operations (docs/api/phase10-planned.yaml, step 10.4) used by the UI of step 10.5: rate cards, material
// prices, estimates and quotes (page 34), the metric dictionary, stored metric values and their lineage (page 35),
// skills, certificates, training, pay change requests and the two logged reads of pay (page 38). Page 37 has no
// operation: `/hr/performance-summary` is not routed before PHASE_07.
// Money and quantities are decimal TEXT end to end (never a JSON number). A figure the reader may not see is ABSENT
// from the answer (the key is missing), an unknown one is null: the pages show two different texts, never 0.
import { apiRequest, type ApiResponse, type Query } from "./http";
import { pageOf, shape, type Page } from "./phase01";

export type { Page };

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);

// ------------------------------------------------------------------------------------------------ costing (34)
export type RateKind = "LABOUR" | "MACHINE" | "OVERHEAD";
export interface RateCard {
  id: string;
  row_version: number;
  code: string;
  name_fa: string;
  kind: RateKind;
  resource_class_id: string | null;
  rate_unit: "PER_PERSON_MINUTE" | "PER_MACHINE_MINUTE" | "PER_OVERHEAD_DRIVER_UNIT";
  overhead_driver: string | null;
}
export type PeriodStatus = "PROPOSED" | "APPROVED" | "REJECTED" | "SUPERSEDED";
export interface RateRevision {
  id: string;
  row_version: number;
  card_id: string;
  revision_no: number;
  /** Absent when `hidden_reason` is set and the reader may not read pay, and in the answer of every write. */
  amount_rial?: string;
  effective_from: string;
  effective_to: string | null;
  status: PeriodStatus;
  reason: string;
  proposed_by: string;
  decided_by: string | null;
  decided_at: string | null;
  labour_rate_run_id: string | null;
  small_group: boolean;
  /** Why the amount of a labour rate is hidden (P10-D8); null = it is not. Never who or how much. */
  hidden_reason: HiddenReason | null;
}
export type HiddenReason = "SMALL_GROUP" | "COMPARISON";
/** A labour rate run as Finance may know it: no amount, no number of members, no minutes. */
export interface LabourRunItem {
  id: string;
  resource_class_id: string;
  as_of: string;
  hidden: boolean;
  hidden_reason: HiddenReason | null;
}
/** The answer to HR after a run: no amount and no member. */
export interface LabourRunSummary {
  id: string;
  resource_class_id: string;
  as_of: string;
  member_count: number;
  small_group: boolean;
  hidden_reason: HiddenReason | null;
  rule_version: string;
}
export type PriceBasis = "LAST_PURCHASE" | "SUPPLIER_QUOTATION" | "AGREED_STANDARD";
export interface MaterialPrice {
  id: string;
  row_version: number;
  material_id: string;
  uom_id: string;
  basis: PriceBasis;
  amount_rial: string;
  effective_from: string;
  effective_to: string | null;
  valid_until: string | null;
  supplier_id: string | null;
  status: PeriodStatus;
  reason: string;
  proposed_by: string;
  decided_by: string | null;
  decided_at: string | null;
}
export const COMPONENTS = ["MATERIAL", "LABOUR", "MACHINE", "SETUP_LABOUR", "SETUP_MACHINE", "TOOLING", "PACKAGING", "FIXED_ORDER", "OVERHEAD", "WAITING"] as const;
export type CostComponent = (typeof COMPONENTS)[number];
export interface EstimateLine {
  component: CostComponent;
  source_kind: string;
  source_id: string | null;
  source_revision_no: number | null;
  opc_operation_id: string | null;
  input_qty: string | null;
  input_unit: string;
  price_revision_id: string | null;
  rate_revision_id: string | null;
  /** For the whole quantity, not per unit; null = could not be calculated (see `problem`). */
  amount_rial: string | null;
  problem: string | null;
  /** true = rests on an estimated, not measured, time standard; null = calculated before this was recorded (DEC-011, item 7). */
  estimated_time?: boolean | null;
  /** The approved style time group whose other style gives the time; null = the time of the style itself, or no time (DEC-011, item 6). */
  style_time_group_id?: string | null;
}
export interface Estimate {
  id: string;
  row_version: number;
  estimate_no: string;
  style_revision_id: string;
  bom_revision_id: string;
  opc_revision_id: string;
  quantity: string;
  as_of: string;
  status: "DRAFT" | "CALCULATED" | "REVIEWED" | "SUPERSEDED";
  completeness: "COMPLETE" | "INCOMPLETE";
  input_hash: string | null;
  rule_version: string | null;
  problem_count: number;
  /** true = rests on an estimated, not measured, time standard; null = calculated before this was recorded (DEC-011, item 7). */
  estimated_time?: boolean | null;
  /** Components that the overhead rate pays for: no line and no amount. Empty for an estimate of an older rule. */
  in_overhead_rate: CostComponent[];
  total_amount_rial?: string | null;
  unit_cost_rial?: string | null;
  lines?: EstimateLine[];
  /** Only in the answer for ONE estimate: what has changed since it was calculated (P10-D13). Empty = up to date. */
  outdated_kinds?: string[];
  /** Only in lists: true = outdated for certain; false proves nothing, only the answer for one estimate decides. */
  known_outdated?: boolean;
  /** Both in reads only, and only for a holder of costing.margin.read. Who reviews it, without a reason (P10-D16) … */
  review_by?: "FINANCE" | "OWNER";
  /** … and whether the caller could review it now: role, not the maker, calculated, complete, up to date. */
  may_review?: boolean;
  /** Only in the answer for ONE estimate, and only for a holder of costing.estimate.manage (P10-D15). */
  basis?: BasisNames;
}
/** Names and numbers of a style, BOM and OPC revision; nothing of their contents. */
export interface BasisNames {
  product_type_name_fa: string;
  category_name_fa: string;
  product_no: string;
  product_name_fa: string;
  style_no: string;
  style_name_fa: string;
  style_revision_no: number;
  bom_no: string;
  bom_revision_no: number;
  opc_no: string;
  opc_revision_no: number;
}
/** `id` = the style revision. */
export interface EstimateBasis {
  id: string;
  bom_revision_id: string;
  opc_revision_id: string;
  names: BasisNames;
}
export type QuoteStatus = "DRAFT" | "REVIEWED" | "ISSUED" | "EXPIRED" | "REVISED" | "WITHDRAWN";
export interface QuoteRevision {
  id: string;
  row_version: number;
  quote_id: string;
  revision_no: number;
  estimate_id: string;
  /** That of the estimate. */
  estimated_time?: boolean | null;
  unit_price_rial: string;
  valid_until: string | null;
  status: QuoteStatus;
  created_by: string;
  issued_by: string | null;
  issued_at: string | null;
  margin_amount_rial?: string | null;
  margin_basis?: string;
}
export interface Quote {
  id: string;
  row_version: number;
  quote_no: string;
  customer_id: string;
  revisions: QuoteRevision[];
}

// ------------------------------------------------------------------------------------------------ HR (38)
/** P10-D14: names only. `skills` are the approved ones of now or later. */
export interface HrMember {
  id: string;
  member_name: string;
  active: boolean;
  skills: { skill_validity_id: string; resource_class_id: string }[];
}
/** `id` is the resource_class_id elsewhere. */
export interface SkillGroup {
  id: string;
  code: string;
  name_fa: string;
  active: boolean;
}
export interface SkillAssessment {
  id: string;
  row_version: number;
  member_id: string;
  skill_validity_id: string;
  level: number;
  assessed_on: string;
  review_due: string | null;
  status: PeriodStatus;
  proposed_by: string;
  decided_by: string | null;
  decided_at: string | null;
  schedulable: boolean;
}
export interface Certificate {
  id: string;
  row_version: number;
  member_id: string;
  resource_class_id: string;
  title: string;
  issued_on: string;
  valid_until: string | null;
  document_id: string | null;
  status: "VALID" | "EXPIRED" | "REVOKED";
}
export interface TrainingRecord {
  id: string;
  row_version: number;
  member_id: string;
  title: string;
  started_on: string;
  ended_on: string | null;
  result: "IN_PROGRESS" | "PASSED" | "NOT_PASSED";
  document_id: string | null;
}
export type PayStage = "DRAFT" | "PERFORMANCE_REVIEW" | "HR_REVIEW" | "MANAGEMENT_APPROVAL" | "APPROVED" | "EFFECTIVE" | "REJECTED" | "WITHDRAWN" | "CANCELLED";
/** Who can decide now, the request or its open cancellation (P10-D18, P10-D11); null = nothing to decide. */
export type WaitingFor = "STAGE_HOLDER" | "DEPUTY" | "STAGE_HOLDER_MISSING" | "DEPUTY_MISSING";
/** P10-D11. LAPSED = nobody decided before the change took effect. The reason and the note are pay texts: only in the logged view. */
export interface PayCancellation {
  status: "REQUESTED" | "APPROVED" | "REJECTED" | "LAPSED";
  reason: string;
  requested_by: string;
  requested_at: string;
  decided_by: string | null;
  decided_at: string | null;
  note: string;
}
/** The answer of every write: no value, no reason and no name (it is stored for repeated requests). */
export interface PayRequestSummary {
  id: string;
  row_version: number;
  request_no: string;
  member_id: string;
  stage: PayStage;
  effective_from: string;
}
/** The list row. `member_name` is in the contract; a row without it must not break the list, because the page then says
 * that nobody may decide without a name. */
export interface PayRequestItem extends PayRequestSummary {
  member_name?: string;
  waiting_for?: WaitingFor | null;
  /** A cancellation waits for its decision and the start date has not come. */
  cancellation_open?: boolean;
}
/** Pay data: only ever held in the state of the pay box (lib/payReveal.ts), never in the query cache. */
export interface PayRequestDetail extends PayRequestItem {
  proposed_salary_value: string;
  reason: string;
  requested_by: string;
  decisions: { stage: PayStage; decision: "APPROVE" | "REJECT"; decided_by: string; decided_at: string; note: string }[];
  cancellations?: PayCancellation[];
  access_log_id: string;
}
export interface MemberPay {
  member_id: string;
  records: { id: string; member_id: string; salary_value: string; effective_from: string; effective_to: string | null; source_request_id: string }[];
  access_log_id: string;
}

// ------------------------------------------------------------------------------------------------ metrics (35)
export type MetricState = "OK" | "STALE" | "UNAVAILABLE" | "NOT_APPROVED";
export interface MetricRevision {
  id: string;
  row_version: number;
  metric_code: string;
  name_fa: string;
  revision_no: number;
  formula_key: string;
  formula_text: string;
  unit: string;
  required_sources: string[];
  allowed_dimensions: string[];
  owner_unit: string;
  status: "PROPOSED" | "APPROVED" | "REJECTED" | "PUBLISHED" | "RETIRED";
  proposed_by: string;
  decided_by: string | null;
  decided_at: string | null;
}
export interface MetricValue {
  computed_at: string;
  snapshot_id: string;
  metric_code: string;
  revision_no: number;
  period_from: string;
  period_to: string;
  state: MetricState;
  coverage_known: number;
  coverage_total: number;
  source_watermarks: { source: string; as_of: string | null; stale: boolean }[];
  input_hash: string;
  points: { dimension_values: string[]; value: string | null }[];
}
export interface MetricLineage {
  snapshot_id: string;
  rows: { source_type: string; source_id: string; contribution: string }[];
  hidden_row_count: number;
  page: { page_size: number; next_cursor: string | null };
}

const rateCard = shape<RateCard>("id", "row_version", "code", "name_fa", "kind", "rate_unit");
const rateRevision = shape<RateRevision>("id", "row_version", "card_id", "revision_no", "effective_from", "status", "small_group", "hidden_reason");
const labourRunItem = shape<LabourRunItem>("id", "resource_class_id", "as_of", "hidden", "hidden_reason");
const materialPrice = shape<MaterialPrice>("id", "row_version", "material_id", "uom_id", "basis", "amount_rial", "status");
const estimate = shape<Estimate>("id", "row_version", "estimate_no", "style_revision_id", "bom_revision_id", "opc_revision_id", "quantity", "as_of", "status", "completeness", "problem_count", "in_overhead_rate");
const basisNames = shape<BasisNames>("product_type_name_fa", "category_name_fa", "product_no", "product_name_fa", "style_no", "style_name_fa", "style_revision_no", "bom_no", "bom_revision_no", "opc_no", "opc_revision_no");
const estimateBasis = (v: unknown): v is EstimateBasis => shape<EstimateBasis>("id", "bom_revision_id", "opc_revision_id", "names")(v) && basisNames(v.names);
const quoteRevision = shape<QuoteRevision>("id", "row_version", "quote_id", "revision_no", "estimate_id", "unit_price_rial", "status");
const quote = (v: unknown): v is Quote => shape<Quote>("id", "row_version", "quote_no", "customer_id", "revisions")(v) && Array.isArray(v.revisions) && v.revisions.every(quoteRevision);
const hrMember = (v: unknown): v is HrMember => shape<HrMember>("id", "member_name", "active", "skills")(v) && Array.isArray(v.skills) && v.skills.every((s: unknown) => isObj(s) && typeof s.skill_validity_id === "string" && typeof s.resource_class_id === "string");
const skillGroup = shape<SkillGroup>("id", "code", "name_fa", "active");
const assessment = shape<SkillAssessment>("id", "row_version", "member_id", "skill_validity_id", "level", "status", "schedulable");
const certificate = shape<Certificate>("id", "row_version", "member_id", "resource_class_id", "title", "status");
const training = shape<TrainingRecord>("id", "row_version", "member_id", "title", "started_on", "result");
const payItem = shape<PayRequestItem>("id", "row_version", "request_no", "member_id", "stage", "effective_from");
const paySummary = shape<PayRequestSummary>("id", "row_version", "request_no", "member_id", "stage", "effective_from");
const metric = shape<MetricRevision>("id", "row_version", "metric_code", "name_fa", "revision_no", "status", "allowed_dimensions", "required_sources");
const metricValue = shape<MetricValue>("snapshot_id", "metric_code", "state", "coverage_known", "coverage_total", "computed_at", "points", "source_watermarks");

export const g10 = {
  rateCard,
  rateCardPage: pageOf(rateCard),
  rateRevision,
  rateRevisionPage: pageOf(rateRevision),
  labourRunPage: pageOf(labourRunItem),
  labourRun: shape<LabourRunSummary>("id", "resource_class_id", "as_of", "member_count", "small_group", "hidden_reason"),
  materialPrice,
  materialPricePage: pageOf(materialPrice),
  estimate,
  estimatePage: pageOf(estimate),
  estimateBasisPage: pageOf(estimateBasis),
  quote,
  quotePage: pageOf(quote),
  quoteRevision,
  hrMemberPage: pageOf(hrMember),
  skillGroupPage: pageOf(skillGroup),
  assessment,
  assessmentPage: pageOf(assessment),
  certificate,
  certificatePage: pageOf(certificate),
  training,
  trainingPage: pageOf(training),
  paySummary,
  payPage: pageOf(payItem),
  payDetail: (v: unknown): v is PayRequestDetail => paySummary(v) && typeof (v as unknown as Obj).proposed_salary_value === "string" && Array.isArray((v as unknown as Obj).decisions),
  memberPay: (v: unknown): v is MemberPay => isObj(v) && typeof v.member_id === "string" && Array.isArray(v.records) && v.records.every((r) => isObj(r) && typeof r.salary_value === "string"),
  metric,
  metricPage: pageOf(metric),
  metricValues: (v: unknown): v is { items: MetricValue[] } => isObj(v) && Array.isArray(v.items) && v.items.every(metricValue),
  lineage: (v: unknown): v is MetricLineage => isObj(v) && Array.isArray(v.rows) && typeof v.hidden_row_count === "number" && isObj(v.page),
};

export function get10<T>(path: string, guard: (v: unknown) => v is T, query?: Query, signal?: AbortSignal): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { query, signal });
}
/** POST mutation: Idempotency-Key always; If-Match when a row version is given. */
export function send10<T>(path: string, guard: (v: unknown) => v is T, body: unknown, key: string, ifMatch?: number | null): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { method: "POST", body, idempotencyKey: key, ifMatch });
}
/** A POST that only reads (metric query, the two pay views): no Idempotency-Key, every call is its own read. */
export function read10<T>(path: string, guard: (v: unknown) => v is T, body: unknown, signal?: AbortSignal): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { method: "POST", body, signal });
}

/** Query keys (all under "p10"). There is deliberately NO key for pay: a pay value never enters the query cache. */
export const K10 = {
  all: ["p10"] as const,
  rates: ["p10", "rates"] as const,
  prices: ["p10", "prices"] as const,
  estimates: ["p10", "estimates"] as const,
  quotes: ["p10", "quotes"] as const,
  metrics: ["p10", "metrics"] as const,
  hr: ["p10", "hr"] as const,
  ref: ["p10", "ref"] as const,
};

/** Matrix v10.1 actions (migrations 1004, 1005). Cosmetic in the UI: the server re-checks every call. */
export const PERM10 = {
  rateRead: "costing.rate.read",
  ratePropose: "costing.rate.propose",
  rateApprove: "costing.rate.approve",
  priceRead: "costing.material_price.read",
  pricePropose: "costing.material_price.propose",
  priceApprove: "costing.material_price.approve",
  estimateRead: "costing.estimate.read",
  estimateManage: "costing.estimate.manage",
  estimateReview: "costing.estimate.review",
  breakdownRead: "costing.breakdown.read",
  marginRead: "costing.margin.read",
  quoteRead: "costing.quote.read",
  quoteManage: "costing.quote.manage",
  quoteIssue: "costing.quote.issue",
  skillRead: "hr.skill.read",
  skillManage: "hr.skill.manage",
  skillApprove: "hr.skill.approve",
  labourRun: "hr.labour_rate.run",
  payRead: "hr.payroll.read",
  payRequestRead: "hr.payroll_request.read",
  payRequestCreate: "hr.payroll_request.create",
  payRequestDecide: "hr.payroll_request.decide",
  payHrDecide: "hr.payroll_hr.decide",
  payPerformanceDecide: "hr.payroll_performance.decide",
  payManagementDecide: "hr.payroll_management.decide",
  /** P10-D18, P10-D20: the stage of that name, only for a request about somebody who holds it. */
  payPerformanceDeputise: "hr.payroll_performance.deputise",
  payHrDeputise: "hr.payroll_hr.deputise",
  payManagementDeputise: "hr.payroll_management.deputise",
  performanceRead: "hr.performance.read",
  metricRead: "analytics.metric.read",
} as const;
