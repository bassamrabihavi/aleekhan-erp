// PHASE_11 / 11.5 part A: pages 47 (rules) and 36 (system health). fetch is stubbed at the HTTP boundary only; every
// value is SYNTHETIC (invented rules, numbers and the invented decision DEC-999).
import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { App } from "./App";
import { emptyLiteral, expressionText, isComplete, withOp } from "./lib/ruleExpression";
import { createQueryClient } from "./queryClient";

const RID = "11111111-2222-4333-8444-555555555555";
const ME = "aaaaaaaa-0000-4000-8000-000000000001";
const OTHER = "aaaaaaaa-0000-4000-8000-000000000002";
const RULE = "b1000000-0000-4000-8000-000000000001";
const MODULE = "b1000000-0000-4000-8000-000000000002";
const REV = "c1000000-0000-4000-8000-000000000001";
const OLD = "c1000000-0000-4000-8000-000000000002";
const NOW = "2026-11-06T08:00:00Z";
const LATER = "2030-01-01T20:30:00Z";

interface Call { method: string; path: string; headers: Headers; body: unknown }
type Route = () => Response;

function ok(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", "X-Request-ID": RID } });
}
function prob(code: string, status: number, decision_id?: string, reason?: string): Response {
  const errors = reason ? [{ field: "", code: reason, message_fa: "پیام ساختگی" }] : undefined;
  return new Response(JSON.stringify({ type: "about:blank", title: code, status, code, message_fa: `پیام ساختگی ${code}`, request_id: RID, ...(decision_id ? { decision_id } : {}), ...(errors ? { errors } : {}) }), {
    status,
    headers: { "Content-Type": "application/problem+json", "X-Request-ID": RID },
  });
}
const page = (items: unknown[]) => ok({ items, page: { page_size: 100, next_cursor: null } });

function stub(actions: string[], routes: Record<string, Route>): Call[] {
  const calls: Call[] = [];
  const all: Record<string, Route> = {
    "GET /version": () => ok({ api_version: "v1", contract_version: "0.0.0-draft", build_commit: "abcdef1234567", environment: "dev" }),
    "GET /auth/session": () => ok({ session_handle: RID, state: "ACTIVE", user_id: ME, created_at: NOW, last_seen_at: NOW, expires_at: LATER, mfa_verified_at: NOW, network_zone: "INTERNAL", is_current: true }),
    "GET /me": () => ok({ user: { user_id: ME, username: "syn.me", display_name: "کاربر ساختگی", status: "ACTIVE", account_kind: "PERSON", network_policy: "ANY_WITH_MFA_OUTSIDE", mfa_enrolled: true, mfa_required: true, created_at: NOW, created_by: null, row_version: 1 }, roles: [], positions: [] }),
    "GET /me/permissions": () => ok({ user_id: ME, computed_at: NOW, grants: actions.map((action) => ({ action, scope: { kind: "GLOBAL" }, via_role: "syn_role" })) }),
    ...routes,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const path = (url.split("?")[0] ?? url).replace("/api/v1", "");
      const method = init?.method ?? "GET";
      calls.push({ method, path, headers: new Headers(init?.headers), body: typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : undefined });
      const r = all[`${method} ${path}`];
      return r ? Promise.resolve(r()) : Promise.reject(new TypeError(`unrouted ${method} ${path}`));
    }),
  );
  return calls;
}

function open(hash: string) {
  window.location.hash = hash;
  return render(<QueryClientProvider client={createQueryClient()}><App /></QueryClientProvider>);
}

const rule = (over: Record<string, unknown> = {}) => ({ rule_id: RULE, rule_key: "syn_rule_one", group: "PLANNING", label_fa: "قاعده ساختگی یک", owner_module: "platform", decision_id: "DEC-999", origin: "REGISTRY", owner_reference: null, current_revision_id: null, in_review_count: 0, row_version: 4, ...over });
const moduleRule = rule({ rule_id: MODULE, rule_key: "syn_module_rule", label_fa: "قاعده ماژول ساختگی", owner_module: "planning", origin: "MODULE", decision_id: null, in_review_count: null });
const revision = (over: Record<string, unknown> = {}) => ({
  revision_id: REV, rule_id: RULE, revision_no: 2, status: "DRAFT", scope: { level: "FACTORY", entity_id: null }, inputs: [{ key: "syn_input", value_type: "DECIMAL", uom: null }],
  expression: { op: "ADD", args: [{ op: "VARIABLE", variable: "syn_input" }, { op: "LITERAL", literal: "1" }] }, result_type: "DECIMAL", result_uom: null, effective_from: LATER, reason: "دلیل ساختگی",
  created_by: OTHER, approved_by: null, published_by: null, restored_from_revision_id: null, golden_case_count: 2, golden_passed: false, row_version: 7, ...over,
});
const CASES = [
  { case_no: 1, inputs: { syn_input: "1" }, expected: "2", source_ref: "نمونه ساختگی", passed: true },
  { case_no: 2, inputs: { syn_input: "1" }, expected: "5", source_ref: "نمونه ساختگی", passed: false },
];
function dossier(rev: Record<string, unknown>, more: Record<string, Route> = {}, theRule = rule()): Record<string, Route> {
  const id = String(rev.revision_id);
  return {
    "GET /admin/rules": () => page([theRule, moduleRule]),
    [`GET /admin/rules/${RULE}/revisions`]: () => page([rev]),
    [`GET /admin/rules/${RULE}/revisions/${id}/golden-cases`]: () => page(CASES),
    [`GET /admin/rules/${RULE}/revisions/${id}/diff`]: () => ok({ revision_id: id, base_revision_id: null, changes: [] }),
    ...more,
  };
}
const RULE_ALL = ["platform.rule.read", "platform.rule.draft", "platform.rule.approve", "platform.rule.publish", "platform.rule.simulate"];

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn(); // jsdom has no layout
  document.cookie = "csrftoken=syn-csrf-token; path=/";
});

describe("page 47: rules and master data", () => {
  it("lists registry and module rules; a family without a rule is empty and shows no sample value", async () => {
    stub(RULE_ALL, dossier(revision({ status: "PUBLISHED", revision_no: 3 }), {}, rule({ current_revision_id: REV })));
    open("#/rules");
    const rows = await screen.findAllByTestId("rule-row");
    expect(rows).toHaveLength(2);
    await waitFor(() => { expect(rows[0]).toHaveTextContent("syn_input + 1"); });
    expect(rows[0]).toHaveTextContent("نسخه ۳");
    expect(rows[1]).toHaveTextContent("در ماژول برنامه‌ریزی");
    await userEvent.click(within(screen.getByTestId("rule-groups")).getByText("کیفیت"));
    expect(screen.getByTestId("rules-table")).toHaveTextContent("در این خانواده هنوز قاعده تصویب‌شده‌ای ثبت نشده است.");
    expect(screen.queryAllByTestId("rule-row")).toHaveLength(0);
  });

  it("a rule of another module is read-only: owner, no revision action, no revision request", async () => {
    const calls = stub(RULE_ALL, dossier(revision()));
    open(`#/rules/${MODULE}`);
    expect(await screen.findByTestId("module-rule")).toHaveTextContent("DEC-133");
    expect(screen.queryByTestId("revision-new")).not.toBeInTheDocument();
    expect(calls.some((c) => c.path.includes(`${MODULE}/revisions`))).toBe(false);
  });

  it("golden cases are read back with the result of each; a failed one is shown as failed", async () => {
    stub(RULE_ALL, dossier(revision()));
    open(`#/rules/${RULE}`);
    expect(await screen.findByTestId("case-1")).toHaveTextContent("درست");
    expect(screen.getByTestId("case-2")).toHaveTextContent("نادرست");
    expect(screen.getByTestId("case-2")).toHaveTextContent("syn_input = 1");
  });

  it("the author cannot approve his own revision; a second person sends reason, If-Match and a key", async () => {
    stub(RULE_ALL, dossier(revision({ status: "IN_REVIEW", created_by: ME })));
    const mine = open(`#/rules/${RULE}`);
    expect(await screen.findByTestId("revision-approve-disabled")).toBeDisabled();
    expect(screen.getByTestId("author-note")).toHaveTextContent("DEC-111");
    mine.unmount();
    const path = `/admin/rules/${RULE}/revisions/${REV}/approve`;
    const calls = stub(RULE_ALL, dossier(revision({ status: "IN_REVIEW" }), { [`POST ${path}`]: () => ok(revision({ status: "APPROVED" })) }));
    open(`#/rules/${RULE}`);
    await userEvent.click(await screen.findByTestId("revision-approve"));
    await userEvent.type(screen.getByTestId("reason-input"), "بررسی ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    await waitFor(() => { expect(calls.find((c) => c.path === path)).toBeDefined(); });
    const sent = calls.find((c) => c.path === path);
    expect(sent?.body).toEqual({ reason: "بررسی ساختگی" });
    expect(sent?.headers.get("If-Match")).toBe('"7"');
    expect(sent?.headers.get("Idempotency-Key")).toBeTruthy();
  });

  it("publication of a rule whose decision is not approved: waiting for the employer, not an error", async () => {
    const path = `/admin/rules/${RULE}/revisions/${REV}/publish`;
    const refusal = () => prob("RULE_NOT_APPROVED", 409, "DEC-999", "RULE_DECISION_NOT_APPROVED");
    stub(RULE_ALL, dossier(revision({ status: "APPROVED" }), { [`POST ${path}`]: refusal }));
    open(`#/rules/${RULE}`);
    await userEvent.click(await screen.findByTestId("revision-publish"));
    await userEvent.type(screen.getByTestId("reason-input"), "انتشار ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    const note = await screen.findByTestId("rule-blocked");
    expect(note).toHaveTextContent("منتظر تصمیم کارفرما");
    expect(note).toHaveTextContent("DEC-999");
    expect(note).toHaveAttribute("role", "status");
  });

  it("rollback stays visible with its open decision DEC-135", async () => {
    stub(RULE_ALL, dossier(revision({ revision_id: OLD, status: "SUPERSEDED" }), { [`POST /admin/rules/${RULE}/rollback`]: () => prob("RULE_NOT_APPROVED", 409, "DEC-135") }));
    open(`#/rules/${RULE}`);
    expect(await screen.findByTestId("rollback-note")).toHaveTextContent("DEC-135");
    expect(screen.getByTestId("revision-rollback")).toBeEnabled();
  });

  it("a new DRAFT is sent as structured content with text figures; it cannot be sent before it is complete", async () => {
    const base = `/admin/rules/${RULE}/revisions`;
    const calls = stub(RULE_ALL, dossier(revision(), { [`POST ${base}`]: () => ok(revision({ revision_no: 3 }), 201) }));
    open(`#/rules/${RULE}`);
    await userEvent.click(await screen.findByTestId("revision-new"));
    await userEvent.click(screen.getByTestId("input-add"));
    await userEvent.type(screen.getByTestId("input-key-0"), "syn_input");
    await userEvent.selectOptions(screen.getByTestId("expr-op-0"), "MULTIPLY");
    await userEvent.type(screen.getByTestId("expr-literal-0.0"), "2.5");
    await userEvent.selectOptions(screen.getByTestId("expr-op-0.1"), "VARIABLE");
    expect(screen.getByTestId("revision-submit")).toBeDisabled();
    await userEvent.selectOptions(screen.getByTestId("expr-variable-0.1"), "syn_input");
    expect(screen.getByTestId("expression-text")).toHaveTextContent("2.5 × syn_input");
    await userEvent.type(screen.getByTestId("rule-reason"), "پیش‌نویس ساختگی");
    expect(screen.getByTestId("revision-submit")).toBeDisabled(); // no effective date yet
    const date = screen.getByTestId("revision-date");
    await userEvent.type(date, "1410/01/01");
    await userEvent.tab();
    await userEvent.click(screen.getByTestId("revision-submit"));
    await waitFor(() => { expect(calls.some((c) => c.method === "POST" && c.path === base)).toBe(true); });
    expect(calls.find((c) => c.method === "POST" && c.path === base)?.body).toEqual({
      scope: { level: "FACTORY", entity_id: null },
      inputs: [{ key: "syn_input", value_type: "DECIMAL", uom: null }],
      expression: { op: "MULTIPLY", args: [{ op: "LITERAL", literal: "2.5" }, { op: "VARIABLE", variable: "syn_input" }] },
      result_type: "DECIMAL",
      result_uom: null,
      reason: "پیش‌نویس ساختگی",
      effective_from: "2031-03-20T20:30:00Z",
    });
  });

  it("without the permission the page says so and asks nothing; read-only people see disabled actions", async () => {
    const calls = stub(["platform.document.read"], {});
    const denied = open("#/rules");
    expect(await screen.findByTestId("page-rules")).toHaveTextContent("DEC-134");
    expect(calls.some((c) => c.path.startsWith("/admin/rules"))).toBe(false);
    denied.unmount();
    stub(["platform.rule.read"], dossier(revision()));
    open("#/rules");
    expect(await screen.findByTestId("rule-new-disabled")).toBeDisabled();
  });

  it("a failed list is an error state, not an empty list", async () => {
    stub(["platform.rule.read"], { "GET /admin/rules": () => prob("INTERNAL_ERROR", 500) });
    open("#/rules");
    expect(await screen.findByTestId("state-error", {}, { timeout: 8000 })).toHaveTextContent("فهرست قوانین دریافت نشد");
    expect(screen.getByTestId("kpi-published")).toHaveTextContent("—");
  }, 15_000);
});

describe("page 36: health and jobs (11.5)", () => {
  const JOB = "d1000000-0000-4000-8000-000000000001";
  const EVENT = "e1000000-0000-4000-8000-000000000001";
  const OPS = ["platform.ops.health.read", "platform.ops.job.read", "platform.ops.job.cancel", "platform.ops.job.retry", "platform.ops.dead_letter.read", "platform.ops.dead_letter.replay", "platform.ops.dead_letter.discard"];
  const waiting = () => prob("RULE_NOT_APPROVED", 409, "DEC-139");
  const world = (more: Record<string, Route> = {}): Record<string, Route> => ({
    "GET /admin/health": () => ok({ checked_at: NOW, components: [{ name: "database", status: "up" }], outbox: { pending: 2, failed: 1, dead_letter: 1, oldest_pending_at: NOW }, jobs: { running: 1, queued: 0, failed_24h: 1 }, security: { failed_logins_24h: 4, locked_users: 0 } }),
    "GET /admin/health/subsystems": () => ok({ items: [
      { subsystem_key: "database", name_fa: "پایگاه داده", state: "UP", reason_codes: [], last_success_at: null, checked_at: NOW },
      { subsystem_key: "outbox", name_fa: "ارسال رویدادها", state: "DEGRADED", reason_codes: ["DEAD_LETTER_PRESENT"], last_success_at: null, checked_at: NOW },
      { subsystem_key: "ai_gateway", name_fa: "دستیار هوشمند", state: "UNKNOWN", reason_codes: ["AI_GATEWAY_OFF"], last_success_at: null, checked_at: NOW },
    ], checked_at: NOW }),
    "GET /admin/health/history": () => page([]),
    "GET /admin/queues": () => ok({ items: [{ queue_key: "event_outbox", name_fa: "صف رویدادها", waiting: 2, running: 0, failed: 1, dead_letter: 1, oldest_waiting_age_seconds: 125, verdict: "CRITICAL", reason_codes: ["DEAD_LETTER_PRESENT"], as_of: NOW }] }),
    "GET /admin/job-definitions": () => page([{ job_type: "syn_job", name_fa: "پردازش ساختگی", cancellable: true, protected: false }]),
    "GET /admin/jobs": () => page([{ job_id: JOB, job_type: "syn_job", state: "FAILED", queued_at: NOW, started_at: NOW, finished_at: NOW, progress: null, error_code: "SYN_FAILED", row_version: 3 }]),
    "GET /admin/dead-letters": () => page([{ event_id: EVENT, event_type: "platform.synthetic.created", aggregate_type: "platform.synthetic", aggregate_id: "syn-1", occurred_at: NOW, attempts: 3, last_error_class: "SYN", held_behind: 0, delivery_status: "DEAD_LETTER", row_version: 5 }]),
    ...more,
  });

  it("states are words from the server: no percentage; unknown stays unknown", async () => {
    stub(OPS, world());
    open("#/ops");
    expect(await screen.findByTestId("part-database")).toHaveTextContent("سالم");
    expect(screen.getByTestId("part-outbox")).toHaveTextContent("رویداد شکست‌خورده نهایی دارد");
    expect(screen.getByTestId("part-ai_gateway")).toHaveTextContent("نامعلوم");
    expect(screen.getByTestId("kpi-health")).toHaveTextContent("۱ از ۳");
    expect(screen.getByTestId("subsystems-panel").textContent).not.toMatch(/[%٪]/);
    expect(await screen.findByTestId("queue-event_outbox")).toHaveTextContent("۲ دقیقه");
    expect(screen.getByTestId("history-note")).toHaveTextContent("DEC-142");
    expect(await screen.findAllByTestId("event-row")).toHaveLength(2); // the failed run and the failed logins
  });

  it("force stop cannot be used on any run and says why (DEC-024)", async () => {
    stub(OPS, world());
    open("#/ops");
    const force = await screen.findByTestId("job-force-disabled");
    expect(force).toBeDisabled();
    expect(screen.getByTestId("force-note")).toHaveTextContent("DEC-024");
  });

  it("retry and both dead-letter actions answer that the employer's decision DEC-139 is awaited", async () => {
    const calls = stub(OPS, world({ [`POST /admin/jobs/${JOB}/retry`]: waiting, [`POST /admin/dead-letters/${EVENT}/discard`]: waiting }));
    open("#/ops");
    await userEvent.click(await screen.findByTestId("job-retry"));
    await userEvent.type(screen.getByTestId("reason-input"), "تکرار ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    expect(await screen.findByTestId("rule-blocked")).toHaveTextContent("DEC-139");
    await userEvent.keyboard("{Escape}");
    await userEvent.click(await screen.findByTestId("dead-discard"));
    await userEvent.type(screen.getByTestId("reason-input"), "کنار گذاشتن ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    expect(await screen.findByTestId("rule-blocked")).toHaveTextContent("این خطا نیست");
    expect(calls.find((c) => c.path.endsWith("/discard"))?.headers.get("If-Match")).toBe('"5"');
  });

  it("a part of the events that could not be read is announced; the list is never called complete", async () => {
    stub(OPS, world({ "GET /admin/health/history": () => prob("PERMISSION_DENIED", 403) }));
    open("#/ops");
    expect(await screen.findByTestId("events-partial")).toHaveTextContent("کامل نیست");
  });

  it("without the dead-letter permission: the reason and no request", async () => {
    const calls = stub(["platform.ops.health.read", "platform.ops.job.read"], world());
    open("#/ops");
    expect(await screen.findByTestId("dead-forbidden")).toHaveTextContent("DEC-134");
    expect(await screen.findByTestId("job-retry-disabled")).toBeDisabled();
    expect(calls.some((c) => c.path === "/admin/dead-letters")).toBe(false);
  });
});

describe("rule formula helpers", () => {
  it("changing the operator keeps the arguments that still fit and fills the missing ones", () => {
    const sum = withOp({ op: "VARIABLE", variable: "a" }, "ADD");
    expect(sum).toEqual({ op: "ADD", args: [{ op: "VARIABLE", variable: "a" }, emptyLiteral()] });
    expect(withOp(sum, "NOT")).toEqual({ op: "NOT", args: [{ op: "VARIABLE", variable: "a" }] });
    expect(withOp(sum, "UNKNOWN")).toBe(sum);
  });
  it("readable text and completeness", () => {
    const e = { op: "IF", args: [{ op: "GT", args: [{ op: "VARIABLE", variable: "a" }, { op: "LITERAL", literal: "1", uom: "PIECE" }] }, { op: "LITERAL", literal: "x" }, { op: "VARIABLE", variable: "b" }] };
    expect(expressionText(e)).toBe("IF((a > 1 PIECE), x, b)");
    expect(isComplete(e, ["a"])).toBe(false);
    expect(isComplete(e, ["a", "b"])).toBe(true);
  });
});
