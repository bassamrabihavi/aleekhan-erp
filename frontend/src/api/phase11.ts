// PHASE_11 operations (docs/api/planned/phase-11.yaml 0.7.0-unmerged; preparatory, not part of openapi-draft.yaml) used
// by the UI of step 11.5 part A: rules (page 47) and subsystems / queues / dead letters / retry (page 36). Types mirror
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
  approved_by: string | null;
  published_by: string | null;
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

const rule = shape<Rule>("rule_id", "rule_key", "group", "label_fa", "origin", "current_revision_id", "in_review_count", "row_version");
const revision = shape<RuleRevision>("revision_id", "rule_id", "revision_no", "scope", "inputs", "expression", "status", "golden_passed", "created_by", "row_version");
const subsystem = shape<SubsystemHealth>("subsystem_key", "name_fa", "state", "checked_at", "reason_codes");
const queue = shape<QueueState>("queue_key", "name_fa", "waiting", "verdict", "reason_codes", "as_of");
const list = <T extends object>(item: (v: unknown) => v is T) => (v: unknown): v is { items: T[] } =>
  typeof v === "object" && v !== null && Array.isArray((v as { items?: unknown }).items) && (v as { items: unknown[] }).items.every(item);
const subsystemList = (v: unknown): v is SubsystemHealthList => list(subsystem)(v) && "checked_at" in v;

export const g11 = {
  rule,
  rulePage: pageOf(rule),
  revision,
  revisionPage: pageOf(revision),
  casePage: pageOf(shape<GoldenCaseResult>("case_no", "inputs", "expected", "source_ref", "passed")),
  diff: shape<RevisionDiff>("revision_id", "changes"),
  simulation: shape<RuleSimulation>("simulation_id", "revision_id", "state", "impacts", "row_version"),
  subsystems: subsystemList,
  samplePage: pageOf(shape<HealthSample>("sample_id", "subsystem_key", "state", "sampled_at")),
  queues: list(queue),
  deadLetterPage: pageOf(shape<DeadLetter>("event_id", "event_type", "attempts", "held_behind", "row_version")),
  deadLetter: shape<DeadLetter>("event_id", "row_version"),
  job: opsGuards.job,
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
};

/** Permission keys. The platform.rule.* and dead-letter / retry keys are PROPOSED (DEC-134 is open): today nobody holds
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
};
