// PHASE_11 operations (docs/api/planned/phase-11.yaml 0.19.0-unmerged; preparatory, not part of openapi-draft.yaml) used
// by the UI of step 11.5: rules (47), subsystems / queues / dead letters / retry (36), fields and layouts (42), assistant (45). Types mirror
// the contract schemas; guards check the required keys of every body. Figures of a rule are TEXT, never JSON numbers.
import { apiRequest, type ApiResponse, type Query } from "./http";
import { opsGuards, pageOf, shape, type Page } from "./phase01";

export type { Page };

// ------------------------------------------------------------------------------------------------ rules (47)
export type RuleGroup = "PLANNING" | "QUALITY" | "SUPPLY" | "WAREHOUSE" | "PRODUCTION" | "CODING" | "COSTING" | "PLATFORM";
export type RevisionStatus = "DRAFT" | "IN_REVIEW" | "APPROVED" | "PUBLISHED" | "SUPERSEDED" | "REJECTED";
export type ValueType = "DECIMAL" | "INTEGER" | "BOOLEAN" | "TEXT" | "ENUM" | "DATE";
export type ScopeLevel = "FACTORY" | "UNIT" | "LINE" | "PRODUCT" | "STYLE";

export interface Rule {
  rule_id: string;
  rule_key: string;
  group: RuleGroup;
  label_fa: string;
  owner_module: string;
  decision_id: string | null;
  /** MODULE = read-only view of a rule that is kept and approved in its own module. */
  origin: "REGISTRY" | "MODULE";
  owner_reference: string | null;
  current_revision_id: string | null;
  in_review_count: number | null;
  row_version: number;
}
export interface RuleScope {
  level: ScopeLevel;
  entity_id: string | null;
}
export interface RuleInput {
  key: string;
  value_type: ValueType;
  uom: string | null;
}
export interface Expression {
  op: string;
  literal?: string | null;
  variable?: string | null;
  uom?: string | null;
  args?: Expression[];
}
export interface RuleContent {
  scope: RuleScope;
  inputs: RuleInput[];
  expression: Expression;
  result_type: ValueType;
  result_uom: string | null;
  effective_from: string;
}
export interface RuleRevision extends RuleContent {
  revision_id: string;
  rule_id: string;
  revision_no: number;
  status: RevisionStatus;
  restored_from_revision_id: string | null;
  golden_case_count: number;
  golden_passed: boolean;
  created_by: string;
  /** Only for a reader who may see the users (platform.identity.user.read); otherwise absent. */
  created_by_name?: string | null;
  /** Everybody who wrote on it; an author does not decide (DEC-111). */
  author_ids: string[];
  approved_by: string | null;
  approved_by_name?: string | null;
  published_by: string | null;
  published_by_name?: string | null;
  published_at: string | null;
  reason: string;
  row_version: number;
}
export interface GoldenCase {
  case_no: number;
  inputs: Record<string, string>;
  expected: string;
  source_ref: string;
}
export interface GoldenCaseResult extends GoldenCase {
  passed: boolean;
}
export interface RevisionDiff {
  base_revision_id: string | null;
  revision_id: string;
  changes: { path: string; before: string | null; after: string | null }[];
}
export interface SimulationImpact {
  domain: string;
  availability: "COMPUTED" | "NOT_AVAILABLE" | "DENIED";
  unavailable_reason: string | null;
  affected_count: number | null;
  as_of: string | null;
}
export interface RuleSimulation {
  simulation_id: string;
  revision_id: string;
  state: "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED";
  requested_at: string;
  golden_passed: boolean | null;
  impacts: SimulationImpact[];
  error_code: string | null;
  row_version: number;
}

// --------------------------------------------------------------------------------------------- operations (36)
export type SubsystemState = "UP" | "DEGRADED" | "DOWN" | "UNKNOWN";
export interface SubsystemHealth {
  subsystem_key: string;
  name_fa: string;
  state: SubsystemState;
  checked_at: string;
  reason_codes: string[];
  last_success_at: string | null;
}
export interface SubsystemHealthList {
  items: SubsystemHealth[];
  checked_at: string;
}
export interface HealthSample {
  sample_id: string;
  subsystem_key: string;
  state: SubsystemState;
  reason_codes: string[];
  sampled_at: string;
}
export interface QueueState {
  queue_key: string;
  name_fa: string;
  waiting: number;
  running: number;
  failed: number;
  dead_letter: number;
  oldest_waiting_age_seconds: number | null;
  verdict: "OK" | "WARN" | "CRITICAL";
  reason_codes: string[];
  as_of: string;
}
export interface DeadLetter {
  event_id: string;
  event_type: string;
  aggregate_type: string;
  occurred_at: string;
  attempts: number;
  held_behind: number;
  row_version: number;
}

// ------------------------------------------------------------------------------------ fields and layouts (42)
export type FieldType = "STRING" | "INTEGER" | "DECIMAL" | "BOOLEAN" | "DATE" | "ENUM" | "REFERENCE";
export type FieldAccess = "HIDDEN" | "READ_ONLY" | "EDITABLE";
export interface DynamicField {
  field_key: string;
  entity_scope: string;
  label_fa: string;
  datatype: FieldType;
  help_fa?: string | null;
  /** PHASE_01 made drafts only; the list shows the real state since 11.3. */
  status: "DRAFT" | "PUBLISHED" | "RETIRED";
  security_class: "S0" | "S1" | "S2" | "S3";
  row_version: number;
}
export interface FieldOptions {
  field_key: string;
  datatype: FieldType;
  status: DynamicField["status"];
  allowed_values: string[] | null;
  reference_scope: string | null;
  author_ids: string[];
  row_version: number;
}
/** A request to retire a field and its decision by a second person (DEC-135, APPROVED). */
export interface FieldRetirement {
  retirement_id: string;
  field_key: string;
  status: "PENDING" | "APPROVED" | "REJECTED" | "WITHDRAWN";
  reason: string;
  requested_by: string;
  /** Only for a reader who may see the users (platform.identity.user.read); otherwise absent. */
  requested_by_name?: string | null;
  requested_at: string;
  decided_by: string | null;
  decided_by_name?: string | null;
  decided_at: string | null;
  decision_reason: string | null;
  /** Who may not approve or reject it: the person who asked and every author of the field. */
  barred_ids: string[];
  row_version: number;
}
export interface FormLayout {
  layout_id: string;
  entity_scope: string;
  label_fa: string;
  published_revision_id: string | null;
  row_version: number;
}
/** A field a layout may name: one of the module, or a published dynamic one. */
export interface FieldChoice {
  field_key: string;
  source: "MODULE" | "DYNAMIC";
  label_fa: string;
  datatype: FieldType;
  allowed_values: string[] | null;
  reference_scope: string | null;
  editable: boolean;
  mandatory: boolean;
}
export interface LayoutField {
  field_key: string;
  zone_key: string;
  display_order: number;
  required: boolean;
  required_if: Expression | null;
  access: FieldAccess;
}
export interface LayoutRevision {
  revision_id: string;
  layout_id: string;
  revision_no: number;
  fields: LayoutField[];
  effective_from: string;
  status: RevisionStatus;
  restored_from_revision_id: string | null;
  created_by: string;
  /** Only for a reader who may see the users (platform.identity.user.read); otherwise absent. */
  created_by_name?: string | null;
  author_ids: string[];
  approved_by: string | null;
  approved_by_name?: string | null;
  published_by: string | null;
  published_by_name?: string | null;
  reason: string;
  row_version: number;
}
export interface LayoutProblem {
  field_key: string | null;
  code: string;
}
/** A field as the server lets this person see it, with what a page needs to draw it. */
export interface LayoutPreviewField extends LayoutField {
  label_fa: string;
  datatype: string;
  allowed_values: string[] | null;
  reference_scope: string | null;
  /** Closed list with its labels; null: no closed list, or one the module reads from its own records. */
  options: { value: string; label_fa: string }[] | null;
  required_now: boolean;
}
export interface LayoutPreview {
  revision_id: string;
  fields: LayoutPreviewField[];
  problems: LayoutProblem[];
}

// --------------------------------------------------------------------------------------------- assistant (45)
export type GatewayState = "OFF" | "ON" | "SUSPENDED";
export type StoppedBy = "PERSON" | "COST_REPORT" | null;
export interface AiTool {
  tool_key: string;
  label_fa: string;
  effect: string;
  available: boolean;
  unavailable_reason: string | null;
}
export interface MyAiTools {
  state: GatewayState;
  stopped_by: StoppedBy;
  blockers: string[];
  items: AiTool[];
}
/** The limits the program enforces for this person; no provider, price or amount. */
export interface MyAiLimits {
  state: GatewayState;
  stopped_by: StoppedBy;
  blockers: string[];
  questions_per_hour: { max: number; used: number };
  open_questions: { max: number; used: number };
  sends: { max: number; per_seconds: number };
  max_question_chars: number;
  max_answer_chars: number;
  max_note_chars: number;
  max_rows_per_read: number;
  max_steps: number;
  question_timeout_seconds: number;
  queue_timeout_seconds: number;
  text_retention_days: number;
  /** null: the caller has no right to see it. */
  budget_state: string | null;
}
export interface AiConversation {
  conversation_id: string;
  title: string;
  status: "ACTIVE" | "ARCHIVED";
  created_at: string;
  row_version: number;
}
export type AiRequestState = "NEEDS_CONFIRMATION" | "QUEUED" | "RUNNING" | "ANSWERED" | "REFUSED" | "FAILED" | "CANCELLED";
export interface AiSource {
  source_no: number;
  tool_key: string;
  entity_type: string;
  entity_id: string;
  revision: string | null;
  as_of: string;
  stale: boolean;
}
export interface AiRequest {
  request_id: string;
  conversation_id: string;
  question: string | null;
  outbound_question: string | null;
  references: { kind: string; typed: string; outcome: string }[];
  flagged_items: { kind: string; text: string }[];
  state: AiRequestState;
  answer_text: string | null;
  answer_withheld: boolean;
  sources: AiSource[];
  refusal_reason: string | null;
  created_at: string;
  finished_at: string | null;
  error_code: string | null;
  row_version: number;
}
export interface AiTrace {
  request_id: string;
  provider_key: string | null;
  model_ref: string | null;
  policy_version: string;
  refusal_reason: string | null;
  tool_calls: { call_no: number; tool_key: string; outcome: string; permission_checked: string; record_count: number; fields_sent: string[]; pseudonym_count: number; fields_withheld: number; started_at: string; duration_ms: number }[];
}
/** A note of the user. `executable` is always false: nothing runs it. */
export interface AiNote {
  proposal_id: string;
  request_id: string;
  text: string;
  target_page: number | null;
  /** Made by the server at display, only for a page of its closed list that the reader may open (DEC-138). */
  target_link: { page: number; label_fa: string; path: string } | null;
  status: "OPEN" | "DISMISSED";
  executable: boolean;
  created_at: string;
  row_version: number;
}
export interface AiGateway {
  state: GatewayState;
  provider_kind: "NONE" | "LOCAL" | "EXTERNAL";
  provider_key: string | null;
  provider_health: SubsystemState;
  blockers: string[];
  budget_state: "NOT_SET" | "WITHIN" | "REACHED";
  stopped_by: StoppedBy;
  text_retention_days: number | null;
  row_version: number;
}
/** Amounts are text; the currency is the one the owner entered. */
export interface AiBudget {
  period: "DAY" | "MONTH" | null;
  month_calendar: "JALALI" | "GREGORIAN" | null;
  ceiling_amount: string | null;
  currency: string | null;
  input_price: string | null;
  output_price: string | null;
  tariff_unit_tokens: number | null;
  spent_amount: string | null;
  reserved_amount: string | null;
  state: "NOT_SET" | "WITHIN" | "REACHED";
  set_at: string | null;
  row_version: number;
}
export interface AiUsageRow {
  day: string;
  provider_key: string;
  request_count: number;
  refused_count: number;
  failed_count: number;
  input_tokens: number;
  output_tokens: number;
  unreported_count: number;
  excess_count: number;
  spent_amount: string;
  currency: string;
}
export interface AiToolPermission {
  tool_permission_id: string;
  tool_key: string;
  role_code: string;
  max_security_class: "S0" | "S1" | "S2";
  status: "PROPOSED" | "ACTIVE" | "REJECTED" | "REVOKED";
  proposed_by: string;
  decided_by: string | null;
  reason: string;
  row_version: number;
}
export interface AiAuditRow {
  request_id: string;
  user_id: string;
  state: AiRequestState;
  refusal_reason: string | null;
  tool_call_count: number;
  denied_call_count: number;
  created_at: string;
}

const rule = shape<Rule>("rule_id", "rule_key", "group", "label_fa", "origin", "current_revision_id", "in_review_count", "row_version");
const revision = shape<RuleRevision>("revision_id", "rule_id", "revision_no", "scope", "inputs", "expression", "status", "golden_passed", "created_by", "author_ids", "row_version");
const subsystem = shape<SubsystemHealth>("subsystem_key", "name_fa", "state", "checked_at", "reason_codes");
const queue = shape<QueueState>("queue_key", "name_fa", "waiting", "verdict", "reason_codes", "as_of");
const list = <T extends object>(item: (v: unknown) => v is T) => (v: unknown): v is { items: T[] } =>
  typeof v === "object" && v !== null && Array.isArray((v as { items?: unknown }).items) && (v as { items: unknown[] }).items.every(item);
const subsystemList = (v: unknown): v is SubsystemHealthList => list(subsystem)(v) && "checked_at" in v;

const field = shape<DynamicField>("field_key", "entity_scope", "label_fa", "datatype", "status", "security_class", "row_version");
const retirement = shape<FieldRetirement>("retirement_id", "field_key", "status", "requested_by", "barred_ids", "row_version");
const layout = shape<FormLayout>("layout_id", "entity_scope", "label_fa", "published_revision_id", "row_version");
const layoutRevision = shape<LayoutRevision>("revision_id", "layout_id", "revision_no", "fields", "effective_from", "status", "author_ids", "row_version");
const previewField = shape<LayoutPreviewField>("field_key", "zone_key", "access", "label_fa", "datatype", "options", "required_now");
const preview = (v: unknown): v is LayoutPreview => shape<LayoutPreview>("revision_id", "fields", "problems")(v) && Array.isArray(v.fields) && v.fields.every(previewField);
const conversation = shape<AiConversation>("conversation_id", "title", "status", "created_at", "row_version");
const question = shape<AiRequest>("request_id", "conversation_id", "state", "outbound_question", "references", "flagged_items", "answer_withheld", "sources", "row_version");
const note = shape<AiNote>("proposal_id", "request_id", "text", "status", "row_version");
const toolPermission = shape<AiToolPermission>("tool_permission_id", "tool_key", "role_code", "status", "proposed_by", "row_version");
const tool = shape<AiTool>("tool_key", "label_fa", "available", "unavailable_reason");
const myTools = (v: unknown): v is MyAiTools => list(tool)(v) && "state" in v && "blockers" in v;

const simulation = shape<RuleSimulation>("simulation_id", "revision_id", "state", "requested_at", "impacts", "row_version");

export const g11 = {
  rule,
  rulePage: pageOf(rule),
  revision,
  revisionPage: pageOf(revision),
  casePage: pageOf(shape<GoldenCaseResult>("case_no", "inputs", "expected", "source_ref", "passed")),
  diff: shape<RevisionDiff>("revision_id", "changes"),
  simulation,
  simulationPage: pageOf(simulation),
  subsystems: subsystemList,
  samplePage: pageOf(shape<HealthSample>("sample_id", "subsystem_key", "state", "sampled_at")),
  queues: list(queue),
  deadLetterPage: pageOf(shape<DeadLetter>("event_id", "event_type", "attempts", "held_behind", "row_version")),
  deadLetter: shape<DeadLetter>("event_id", "row_version"),
  job: opsGuards.job,
  field,
  fieldPage: pageOf(field),
  fieldOptions: shape<FieldOptions>("field_key", "datatype", "status", "author_ids", "row_version"),
  retirement,
  retirementPage: pageOf(retirement),
  layout,
  layoutPage: pageOf(layout),
  choicePage: pageOf(shape<FieldChoice>("field_key", "source", "label_fa", "datatype", "editable", "mandatory")),
  layoutRevision,
  layoutRevisionPage: pageOf(layoutRevision),
  preview,
  myTools,
  myLimits: shape<MyAiLimits>("state", "blockers", "questions_per_hour", "open_questions", "sends", "text_retention_days", "budget_state"),
  tools: list(tool),
  conversationPage: pageOf(conversation),
  conversationRef: shape<{ conversation_id: string; status: string; row_version: number }>("conversation_id", "status", "row_version"),
  question,
  questionPage: pageOf(question),
  questionRef: shape<{ request_id: string; state: AiRequestState; row_version: number }>("request_id", "state", "row_version"),
  trace: shape<AiTrace>("request_id", "policy_version", "tool_calls"),
  notePage: pageOf(note),
  noteRef: shape<{ proposal_id: string; status: string; row_version: number }>("proposal_id", "status", "row_version"),
  gateway: shape<AiGateway>("state", "blockers", "budget_state", "stopped_by", "row_version"),
  budget: shape<AiBudget>("state", "row_version"),
  usagePage: pageOf(shape<AiUsageRow>("day", "request_count", "refused_count", "failed_count", "spent_amount", "currency")),
  toolPermission,
  toolPermissionPage: pageOf(toolPermission),
  aiAuditPage: pageOf(shape<AiAuditRow>("request_id", "user_id", "state", "created_at")),
};

export function get11<T>(path: string, guard: (v: unknown) => v is T, query?: Query, signal?: AbortSignal): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { query, signal });
}
/** Mutation: Idempotency-Key always; If-Match when a row version is given. */
export function send11<T>(path: string, guard: (v: unknown) => v is T, body: unknown, key: string, ifMatch?: number | null, method: "POST" | "PATCH" = "POST"): Promise<ApiResponse<T>> {
  return apiRequest(path, guard, { method, body, idempotencyKey: key, ifMatch });
}

/** Query keys of the PHASE_11 pages. The page-36 reads share the prefix "ops" with the PHASE_01 part of the page. */
export const K11 = {
  rules: ["p11", "rules"] as const,
  ops: ["ops", "p11"] as const,
  config: ["p11", "config"] as const,
  ai: ["p11", "ai"] as const,
};

/** Permission keys. The platform.rule.*, layout, field.publish, ai.* and dead-letter / retry keys are PROPOSED (DEC-134 is open): today nobody holds
 * them. Cosmetic in the UI: the server checks every call again. */
export const PERM11 = {
  ruleRead: "platform.rule.read",
  ruleDraft: "platform.rule.draft",
  ruleApprove: "platform.rule.approve",
  rulePublish: "platform.rule.publish",
  ruleSimulate: "platform.rule.simulate",
  healthRead: "platform.ops.health.read",
  jobRead: "platform.ops.job.read",
  jobCancel: "platform.ops.job.cancel",
  jobRetry: "platform.ops.job.retry",
  deadRead: "platform.ops.dead_letter.read",
  deadReplay: "platform.ops.dead_letter.replay",
  deadDiscard: "platform.ops.dead_letter.discard",
  integrityRead: "platform.audit.integrity.read",
  parameterRead: "platform.config.parameter.read",
  fieldRead: "platform.config.field.read",
  fieldDefine: "platform.config.field.define",
  fieldPublish: "platform.config.field.publish",
  layoutRead: "platform.config.layout.read",
  layoutDraft: "platform.config.layout.draft",
  layoutApprove: "platform.config.layout.approve",
  layoutPublish: "platform.config.layout.publish",
  aiUse: "ai.assistant.use",
  aiNote: "ai.proposal.create",
  aiGateway: "ai.gateway.read",
  aiEnable: "ai.gateway.enable",
  aiDisable: "ai.gateway.disable",
  aiToolRead: "ai.tool_policy.read",
  aiToolPropose: "ai.tool_policy.propose",
  aiToolApprove: "ai.tool_policy.approve",
  aiToolRevoke: "ai.tool_policy.revoke",
  aiUsage: "ai.usage.read",
  aiBudget: "ai.budget.set",
  aiAudit: "ai.audit.read",
};
/** Any of these opens page 45 with live data. */
export const AI_ANY = [PERM11.aiUse, PERM11.aiNote, PERM11.aiGateway, PERM11.aiToolRead, PERM11.aiUsage, PERM11.aiAudit];
/** The assistant is switched on and off, and a tool taken away, by the owner alone (the permission is not enough). */
export const OWNER_ROLE = "owner_admin";
