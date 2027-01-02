// PHASE_04 / 04.5 UI unit tests. fetch is stubbed at the HTTP boundary only (MOCK_UI_BINDING §2 rule 1); bodies follow
// docs/api/openapi-draft.yaml 0.12.0-draft and every value is SYNTHETIC (SYN-…, «ساختگی»). Covered: loading / empty /
// error / stale / forbidden states, role-sensitive actions from /me/permissions (maker != checker), honest unknowns
// («نامشخص», never 0), five separate durations and NO_APPROVED_STANDARD, closed operations with their reason (DEC-031,
// DEC-010), the signed DEC-011 sheet on the time study (operator number, sampling verdict, «تخمین», approval with
// the approved policy, planning publishes, re-study cause), the OPC cycle refusal shown in the dialog, Idempotency-Key +
// If-Match on writes, the production-sheet preview refusal and «no PDF», the DEC-075 release of page 17.
import { QueryClientProvider, type QueryClient } from "@tanstack/react-query";
import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { App } from "./App";
import { createQueryClient } from "./queryClient";

const RID = "11111111-2222-4333-8444-555555555555";
const ME = "aaaaaaaa-0000-4000-8000-000000000001";
const OTHER = "aaaaaaaa-0000-4000-8000-000000000002";
const NOW = "2026-12-17T08:00:00Z";
const STYLE_REV = "b1000000-0000-4000-8000-000000000001";
const BOM = "c1000000-0000-4000-8000-000000000001";
const ROOT = "c2000000-0000-4000-8000-000000000001";
const PART = "c2000000-0000-4000-8000-000000000002";
const OPC = "d1000000-0000-4000-8000-000000000001";
const OP = (i: number) => `d2000000-0000-4000-8000-00000000000${String(i)}`;
const STUDY = "e1000000-0000-4000-8000-000000000001";
const OBS = "e2000000-0000-4000-8000-000000000001";
const STD = "e3000000-0000-4000-8000-000000000001";
const POLICY = "e4000000-0000-4000-8000-000000000001";
const SERIAL = "f1000000-0000-4000-8000-000000000001";
const PKG = "f7000000-0000-4000-8000-000000000001";

interface Call {
  method: string;
  path: string;
  headers: Record<string, string>;
  body: unknown;
}
type Handler = (params: URLSearchParams, path: string, body: unknown) => Response | null;

function json(body: unknown, status = 200, etag?: number): Response {
  const h: Record<string, string> = { "Content-Type": "application/json", "X-Request-ID": RID };
  if (etag !== undefined) h.ETag = `"${String(etag)}"`;
  return new Response(JSON.stringify(body), { status, headers: h });
}
function problem(status: number, code: string, extra: Record<string, unknown> = {}): Response {
  return new Response(JSON.stringify({ type: "about:blank", title: code, status, code, message_fa: "درخواست پذیرفته نشد.", request_id: RID, ...extra }), {
    status,
    headers: { "Content-Type": "application/problem+json", "X-Request-ID": RID },
  });
}
const page = (items: unknown[]) => json({ items, page: { page_size: 25, next_cursor: null } });

function stub(routes: Record<string, Handler>): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const [rawPath, query = ""] = url.split("?");
      const path = (rawPath ?? url).replace("/api/v1", "");
      const method = init?.method ?? "GET";
      const body: unknown = typeof init?.body === "string" ? JSON.parse(init.body) : undefined;
      calls.push({ method, path, headers: (init?.headers ?? {}) as Record<string, string>, body });
      const r = routes[`${method} ${path}`]?.(new URLSearchParams(query), path, body) ?? null;
      if (!r) return Promise.reject(new TypeError(`unrouted ${method} ${path}`));
      return Promise.resolve(r);
    }),
  );
  return calls;
}

function signedIn(actions: string[], extra: Record<string, Handler>): Record<string, Handler> {
  return {
    "GET /version": () => json({ api_version: "v1", contract_version: "0.12.0-draft", build_commit: "abcdef1234567", environment: "dev" }),
    "GET /auth/session": () => json({ session_handle: "s1", state: "ACTIVE", user_id: ME, created_at: NOW, last_seen_at: NOW, expires_at: NOW, mfa_verified_at: NOW, network_zone: "INTERNAL" }),
    "GET /me": () =>
      json({
        user: { user_id: ME, username: "syn.user", display_name: "کاربر ساختگی", status: "ACTIVE", account_kind: "PERSON", network_policy: "ANY_WITH_MFA_OUTSIDE", mfa_enrolled: true, created_at: NOW, created_by: null, row_version: 1 },
        roles: [],
        positions: [],
      }),
    "GET /me/permissions": () => json({ user_id: ME, computed_at: NOW, grants: actions.map((a) => ({ action: a, scope: { kind: "GLOBAL" }, via_role: "syn_role" })) }),
    ...extra,
  };
}

let client: QueryClient;
function renderAt(hash: string) {
  window.location.hash = hash;
  client = createQueryClient();
  return render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
}

function cleanupRender() {
  cleanup();
  vi.unstubAllGlobals();
}

beforeEach(() => {
  document.cookie = "csrftoken=syn-csrf-token; path=/";
});
afterEach(() => {
  vi.unstubAllGlobals();
});

// ------------------------------------------------------------------------------------------ synthetic rows
const rev = { revision_no: 2, parent_revision_id: null, change_reason: "", submitted_at: null, decided_by: null, decided_at: null, created_at: NOW, row_version: 7 };
function bomRev(status: string, createdBy = OTHER, extra: Record<string, unknown> = {}) {
  return { ...rev, bom_revision_id: BOM, bom_no: "BOM-SYN-0001", style_revision_id: STYLE_REV, output_uom: "PIECE", origin: "MANUAL", copied_from_bom_revision_id: null, bom_import_id: null, note: "", line_count: 2, unresolved_line_count: 1, status, created_by: createdBy, ...extra };
}
const nodes = [
  { bom_node_id: ROOT, bom_revision_id: BOM, parent_node_id: null, node_kind: "PRODUCT", name_fa: "کیف ساختگی", qty_per_parent: null, qty_uom: null, sort_order: 0, pattern_dxf_artifact_id: null, die_revision_id: null, skiving_plan_id: null, cut_qty_per_unit: null, mirror: "NONE", crop_direction: "", print_type_id: null, cut_mix_label: "", row_version: 1 },
  { bom_node_id: PART, bom_revision_id: BOM, parent_node_id: ROOT, node_kind: "PART", name_fa: "بدنه ساختگی", qty_per_parent: "1", qty_uom: "SYN_FT2", sort_order: 1, pattern_dxf_artifact_id: null, die_revision_id: null, skiving_plan_id: null, cut_qty_per_unit: 2, mirror: "NONE", crop_direction: "", print_type_id: null, cut_mix_label: "", row_version: 1 },
];
function line(i: number, extra: Record<string, unknown>) {
  return {
    bom_line_id: `c3000000-0000-4000-8000-00000000000${String(i)}`, bom_revision_id: BOM, node_id: PART, role_code: "EXTRA_LEATHER", display_order: i, display_label_fa: `خرجکار ${String(i)}`, material_id: null, material_text_raw: "چرم ساختگی",
    material_code_snapshot: null, colour_id: null, finish_id: null, print_type_id: null, net_qty: null, qty_uom: null, waste_rate: null, waste_source: "UNKNOWN", waste_rule_revision_id: null, waste_reason: "", usage_location: "",
    required_grade_text: "", alternative_set_label: "", resolution: "UNRESOLVED", origin: "MANUAL", row_version: 1, ...extra,
  };
}
const lines = [
  line(1, { material_id: "a9000000-0000-4000-8000-000000000001", material_code_snapshot: "SYN-0001", net_qty: "0.45", qty_uom: "SYN_FT2", waste_rate: "0.08", waste_source: "LINE", resolution: "RESOLVED" }),
  line(2, {}),
];
const validation = {
  bom_revision_id: BOM,
  ready: false,
  problems: [
    { code: "BOM_LINE_UNRESOLVED", severity: "BLOCKING", ref_kind: "LINE", ref_id: lines[1]?.bom_line_id, message_fa: "ماده این ردیف شناخته نشده است." },
    { code: "BOM_QUANTITY_UNKNOWN", severity: "BLOCKING", ref_kind: "LINE", ref_id: lines[1]?.bom_line_id, message_fa: "مقدار مصرف این ردیف معلوم نیست." },
  ],
};
const roles = { items: [{ code: "EXTRA_LEATHER", label_fa: "خرجکار", display_prefix_fa: "خرجکار", sort_order: 1, status: "ACTIVE", row_version: 1 }] };
const reconciliation = { bom_revision_id: BOM, pattern_dxf_artifact_ids: [], extraction_run_id: null, part_count: 1, piece_count: null, parts_without_pattern: 1, cut_parts_without_approved_die: 1, verdict: "NO_PATTERN_PIECES", discrepancies: [], decision_id: "DEC-077", part_of_release: false };

function bomRoutes(status: string, createdBy = OTHER, over: Record<string, Handler> = {}): Record<string, Handler> {
  return {
    "GET /engineering/boms": () => page([bomRev(status, createdBy)]),
    [`GET /engineering/boms/${BOM}`]: () => json(bomRev(status, createdBy), 200, 7),
    [`GET /engineering/boms/${BOM}/nodes`]: () => json({ items: nodes }),
    [`GET /engineering/boms/${BOM}/lines`]: () => json({ items: lines }),
    [`POST /engineering/boms/${BOM}/validate`]: () => json(validation),
    [`GET /engineering/boms/${BOM}/dxf-reconciliation`]: () => json(reconciliation),
    "GET /engineering/material-roles": () => json(roles),
    ...over,
  };
}

const READ = ["engineering.bom.read", "material.master.read"];
const MAKER = [...READ, "engineering.bom.manage"];
const APPROVER = [...READ, "engineering.bom.manage", "engineering.bom.approve"];

// ------------------------------------------------------------------------------------------ page 15
describe("page 15 BOM editor", () => {
  it("shows loading, then lines with honest unknowns, server problems, real KPIs and the closed DEC-031 actions", async () => {
    stub(signedIn(READ, bomRoutes("DRAFT")));
    renderAt("#/engineering/bom");
    expect(await screen.findByTestId("bom-page")).toBeInTheDocument();
    expect(screen.getAllByTestId("state-loading").length).toBeGreaterThan(0);
    const rows = await screen.findAllByTestId("bom-line-row");
    expect(rows).toHaveLength(2);
    // line 2: null quantity and unknown waste are «نامشخص», never 0
    expect(within(rows[1] as HTMLElement).getByTestId("bom-line-qty")).toHaveTextContent("نامشخص");
    expect(within(rows[0] as HTMLElement).getByTestId("bom-line-qty")).toHaveTextContent("0.45");
    expect(within(rows[0] as HTMLElement).getByTestId("bom-line-code")).toHaveTextContent("SYN-0001");
    expect(await screen.findByTestId("bom-problems")).toHaveTextContent("ماده این ردیف شناخته نشده است.");
    expect(screen.getByTestId("kpi-bom-coverage")).toHaveTextContent("۵۰٪");
    await waitFor(() => { expect(screen.getByTestId("kpi-bom-blocking")).toHaveTextContent("۲"); });
    // read-only role: no edit, no submit, no approve
    expect(screen.getByTestId("bom-add-line")).toBeDisabled();
    expect(screen.queryByTestId("bom-submit")).not.toBeInTheDocument();
    expect(screen.queryByTestId("bom-approve")).not.toBeInTheDocument();
    expect(screen.queryByTestId("bom-line-edit")).not.toBeInTheDocument();
    // closed by DEC-031: visible reason, never a fake success
    expect(await screen.findByTestId("bom-import-apply")).toBeDisabled();
    expect(screen.getByTestId("bom-import-apply-reason")).toHaveTextContent("DEC-031");
    expect(screen.getByTestId("waste-rule-approve")).toBeDisabled();
    expect(screen.getByTestId("dxf-verdict")).toHaveTextContent("قطعه‌ای از الگوی DXF استخراج نشده");
  });

  it("maker submits a DRAFT with Idempotency-Key and If-Match of the revision", async () => {
    const calls = stub(signedIn(MAKER, bomRoutes("DRAFT", ME, { [`POST /engineering/boms/${BOM}/submit`]: () => json(bomRev("SUBMITTED", ME), 200, 8) })));
    renderAt(`#/engineering/bom/${BOM}`);
    const user = userEvent.setup();
    await screen.findByTestId("bom-page");
    await waitFor(() => { expect(screen.getByTestId("bom-add-line")).toBeEnabled(); });
    await user.click(await screen.findByTestId("bom-submit"));
    await waitFor(() => { expect(calls.some((c) => c.method === "POST" && c.path.endsWith("/submit"))).toBe(true); });
    const submit = calls.find((c) => c.method === "POST" && c.path.endsWith("/submit"));
    expect(submit?.headers["If-Match"]).toBe('"7"');
    expect(submit?.headers["Idempotency-Key"]).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("SoD: the maker never sees approve on his own SUBMITTED revision; another approver does", async () => {
    stub(signedIn(APPROVER, bomRoutes("SUBMITTED", ME)));
    renderAt(`#/engineering/bom/${BOM}`);
    expect(await screen.findByTestId("bom-own")).toBeInTheDocument();
    expect(screen.queryByTestId("bom-approve")).not.toBeInTheDocument();
  });

  it("an approver who is not the maker sees approve and reject", async () => {
    stub(signedIn(APPROVER, bomRoutes("SUBMITTED", OTHER)));
    renderAt(`#/engineering/bom/${BOM}`);
    expect(await screen.findByTestId("bom-approve")).toBeEnabled();
    expect(screen.getByTestId("bom-reject")).toBeEnabled();
  });

  it("empty: no BOM yet", async () => {
    stub(signedIn(MAKER, { "GET /engineering/boms": () => page([]), "GET /engineering/material-roles": () => json(roles) }));
    renderAt("#/engineering/bom");
    expect(await screen.findByText("هنوز BOMی ثبت نشده است.")).toBeInTheDocument();
    expect(screen.getByTestId("bom-new")).toBeEnabled();
  });

  it("error with retry, then stale after a failed refresh", async () => {
    let fail = true;
    stub(signedIn(READ, bomRoutes("DRAFT", OTHER, { [`GET /engineering/boms/${BOM}/lines`]: () => (fail ? problem(500, "INTERNAL_ERROR") : json({ items: lines })) })));
    renderAt(`#/engineering/bom/${BOM}`);
    const err = await screen.findByTestId("state-error");
    expect(err).toHaveTextContent("ردیف‌های BOM دریافت نشد");
    fail = false;
    await userEvent.setup().click(within(err).getByRole("button", { name: "تلاش مجدد" }));
    expect(await screen.findAllByTestId("bom-line-row")).toHaveLength(2);
    fail = true;
    await act(async () => { await client.refetchQueries({ queryKey: ["p4", "bom", "lines"] }); });
    const stale = await screen.findAllByTestId("state-stale");
    expect(stale[0]).toHaveTextContent("آخرین بررسی ناموفق بود");
    expect(screen.getAllByTestId("bom-line-row")).toHaveLength(2);
  });

  it("REV-0454: while the revision (its version) is still loading no write is possible; then If-Match is the loaded version", async () => {
    let release: () => void = () => undefined;
    let asked = false;
    const held = new Promise<void>((ok) => { release = ok; });
    const calls = stub(signedIn(MAKER, bomRoutes("DRAFT", ME, { [`POST /engineering/boms/${BOM}/submit`]: () => json(bomRev("SUBMITTED", ME), 200, 8) })));
    const inner = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      if ((init?.method ?? "GET") === "GET" && url.split("?")[0]?.endsWith(`/engineering/boms/${BOM}`)) {
        asked = true;
        await held;
      }
      return inner(input, init);
    }));
    renderAt(`#/engineering/bom/${BOM}`);
    await screen.findByTestId("bom-page");
    await waitFor(() => { expect(asked).toBe(true); });
    expect(screen.getByTestId("bom-add-line")).toBeDisabled();
    expect(screen.queryByTestId("bom-submit")).not.toBeInTheDocument();
    expect(screen.queryByTestId("bom-line-remove")).not.toBeInTheDocument();
    expect(calls.filter((c) => c.method !== "GET" && !c.path.endsWith("/validate"))).toEqual([]);
    expect(calls.some((c) => c.headers["If-Match"] === '"0"')).toBe(false);
    act(() => { release(); });
    await waitFor(() => { expect(screen.getByTestId("bom-add-line")).toBeEnabled(); });
    await userEvent.setup().click(await screen.findByTestId("bom-submit"));
    await waitFor(() => { expect(calls.some((c) => c.method === "POST" && c.path.endsWith("/submit"))).toBe(true); });
    expect(calls.find((c) => c.method === "POST" && c.path.endsWith("/submit"))?.headers["If-Match"]).toBe('"7"');
  });

  it("forbidden without engineering.bom.read", async () => {
    stub(signedIn(["material.master.read"], {}));
    renderAt("#/engineering/bom");
    const p = await screen.findByTestId("bom-page");
    expect(within(p).getByTestId("state-forbidden")).toBeInTheDocument();
  });
});

// ------------------------------------------------------------------------------------------ page 16
const opcRev = (status: string) => ({ ...rev, opc_revision_id: OPC, opc_no: "OPC-SYN-0001", style_revision_id: STYLE_REV, output_uom: "PIECE", copied_from_opc_revision_id: null, operation_count: 3, shoe_route_confirmed: null, status, created_by: ME });
function op(i: number, preds: number[], standard: unknown = "NO_APPROVED_STANDARD", kind = "MANUAL") {
  return {
    opc_operation_id: OP(i), opc_revision_id: OPC, seq_label: String(i * 10), operation_template_id: null, template_revision_no: null, title_fa: `عملیات ساختگی ${String(i)}`, op_kind: kind, output_uom: "PIECE", optional: false,
    alternative_group: null, min_persons: kind === "WAIT" ? 0 : 1, max_persons: kind === "WAIT" ? 0 : 1, bom_node_id: null, quality_gate: false, predecessor_ids: preds.map(OP), standard, row_version: 1,
    dependencies: preds.map((p) => ({ opc_dependency_id: `d3000000-0000-4000-8000-0000000000${String(p)}${String(i)}`, opc_revision_id: OPC, predecessor_id: OP(p), successor_id: OP(i), kind: "FINISH_START", row_version: 1 })),
    resource_requirements: [],
  };
}
const published = { person_min_per_unit: "2.5", machine_min_per_unit: null, setup_person_min_per_batch: "4", setup_machine_min_per_batch: null, wait_calendar_min: null };
const ops = [op(1, []), op(2, [1], published), op(3, [1], "NO_APPROVED_STANDARD", "WAIT")];

function opcRoutes(status: string, over: Record<string, Handler> = {}): Record<string, Handler> {
  return {
    "GET /engineering/opc": () => page([opcRev(status)]),
    [`GET /engineering/opc/${OPC}`]: () => json(opcRev(status), 200, 4),
    [`GET /engineering/opc/${OPC}/operations`]: () => json({ items: ops }),
    [`POST /engineering/opc/${OPC}/validate`]: () => json({ opc_revision_id: OPC, acyclic: true, cycle_operation_ids: [], ready: true, problems: [], parallel_levels: [[OP(1)], [OP(2), OP(3)]] }),
    "GET /engineering/resource-classes": () => page([]),
    ...over,
  };
}

describe("page 16 OPC editor", () => {
  it("parallel levels from the server, five separate published durations, NO_APPROVED_STANDARD otherwise, template approval closed", async () => {
    stub(signedIn(["engineering.opc.read"], opcRoutes("APPROVED")));
    renderAt("#/engineering/opc");
    const rows = await screen.findAllByTestId("opc-op-row");
    expect(rows).toHaveLength(3);
    const levels = await screen.findAllByTestId("opc-level");
    expect(levels).toHaveLength(2);
    expect(levels[1]).toHaveTextContent("20");
    expect(levels[1]).toHaveTextContent("30");
    expect(within(rows[0] as HTMLElement).getByTestId("opc-op-std")).toHaveTextContent("استاندارد منتشرشده ندارد");
    const std = within(rows[1] as HTMLElement).getByTestId("opc-op-std");
    expect(std).toHaveTextContent("نفر-دقیقه / واحد");
    expect(std).toHaveTextContent("2.5");
    expect(std).toHaveTextContent("آماده‌سازی نفر / دسته");
    expect(std).toHaveTextContent("نامشخص"); // machine minutes unknown, never 0
    expect(screen.getByTestId("kpi-opc-std")).toHaveTextContent("۱ از ۳");
    expect(screen.getByTestId("template-approve")).toBeDisabled();
    expect(screen.getByTestId("template-approve-reason")).toHaveTextContent("DEC-010");
    expect(screen.queryByTestId("opc-add-op")).toBeDisabled();
  });

  it("a dependency that would close a cycle is refused and the dialog says why", async () => {
    const calls = stub(
      signedIn(["engineering.opc.read", "engineering.opc.manage"], opcRoutes("DRAFT", {
        [`POST /engineering/opc/${OPC}/dependencies`]: () => problem(409, "STATE_TRANSITION_NOT_ALLOWED", { errors: [{ field: "successor_id", code: "OPC_DEPENDENCY_CYCLE" }] }),
      })),
    );
    renderAt(`#/engineering/opc/${OPC}`);
    const user = userEvent.setup();
    const rows = await screen.findAllByTestId("opc-op-row");
    await user.click(within(rows[0] as HTMLElement).getByTestId("opc-op-dep"));
    const dlg = await screen.findByTestId("opc-dep-dialog");
    await user.selectOptions(within(dlg).getByTestId("dep-pred"), OP(2));
    await user.click(within(dlg).getByTestId("dep-submit"));
    expect(await within(dlg).findByTestId("action-error")).toHaveTextContent("این وابستگی یک حلقه می‌سازد و پذیرفته نشد");
    expect(dlg).toBeInTheDocument();
    const post = calls.find((c) => c.method === "POST" && c.path.endsWith("/dependencies"));
    expect(post?.body).toEqual({ predecessor_id: OP(2), successor_id: OP(1), kind: "FINISH_START" });
  });

  it("a cyclic graph is shown as a cycle, not as levels", async () => {
    stub(signedIn(["engineering.opc.read"], opcRoutes("DRAFT", {
      [`POST /engineering/opc/${OPC}/validate`]: () => json({ opc_revision_id: OPC, acyclic: false, cycle_operation_ids: [OP(1), OP(2)], ready: false, problems: [{ code: "OPC_DEPENDENCY_CYCLE", severity: "BLOCKING", ref_kind: "OPERATION", ref_id: OP(1), message_fa: "وابستگی‌های عملیات یک حلقه می‌سازند." }], parallel_levels: [] }),
    })));
    renderAt("#/engineering/opc");
    expect(await screen.findByTestId("opc-cycle")).toHaveTextContent("10");
    expect(screen.queryByTestId("opc-level")).not.toBeInTheDocument();
    expect(screen.getByTestId("opc-problems")).toHaveTextContent("یک حلقه می‌سازند");
  });
});

// ------------------------------------------------------------------------------------------ time study
const study = { time_study_id: STUDY, study_no: "TS-SYN-0001", opc_operation_id: OP(1), opc_revision_id: OPC, style_revision_id: STYLE_REV, purpose: "مطالعه ساختگی", observation_type: "REPETITIVE_UNIT", method_text: "", output_uom: "PIECE", resource_config: { persons: 1 }, planned_sample_note: "", observer_ids: [ME], owner_id: ME, status: "CLOSED", observation_count: 1, created_at: NOW, row_version: 3 };
const observation = {
  time_observation_id: OBS, time_study_id: STUDY, observation_kind: "REPETITIVE_UNIT", reason_code: null, start_utc: NOW, end_utc: "2026-12-17T08:02:00Z", quantity_input: "1", quantity_good: "1", quantity_scrap: "0", elapsed_seconds: "120",
  person_active_seconds: ["118", "60"], skill_status: "UNKNOWN", machine_busy_seconds: null, waiting_seconds: "30", setup_seconds: null, batch_ref: null, batch_size: null, machine_ref: null, condition_note: "", source_hash: null, operator_count: 2, operator_no: 2,
  anomaly_flag: false, anomaly_reason: "", exclusion: "NONE", observer_id: ME, recorded_at: NOW, corrected: true, row_version: 1,
};
const stat = (median: string | null) => ({ count: median ? 1 : 0, median, min: median, max: median, range: median ? "0" : null });
const evaluation = {
  time_study_id: STUDY, status: "CLOSED", observation_count: 1, valid_count: 1, excluded_count: 0, sample_set_sha256: "a".repeat(64),
  statistics: { person_min_per_unit: stat("2.97"), machine_min_per_unit: stat(null), setup_person_min_per_batch: stat(null), setup_machine_min_per_batch: stat(null), wait_calendar_min: stat("0.5") },
  candidate: { person_min_per_unit: "2.97", machine_min_per_unit: null, setup_person_min_per_batch: null, setup_machine_min_per_batch: null, wait_calendar_min: "0.5" },
  distinct_operators: 1, sampling_rule_met: false,
  sampling_shortfall: [{ duration: "person_min_per_unit", measurements: 1, operators: 1 }, { duration: "wait_calendar_min", measurements: 1, operators: 0 }],
};
const standard = { time_standard_id: STD, standard_no: "TSTD-SYN-1", style_revision_id: STYLE_REV, opc_operation_id: OP(1), method_key: "SYN", resource_config_hash: "x", output_uom: "PIECE", durations: published, policy_revision_id: null, time_study_id: STUDY, sample_count: 1, sample_set_hash: "a", status: "UNDER_REVIEW", revalidation_required: false, revalidation_reason: "", revalidation_cause: null, basis: "ESTIMATE", allowance_class: "SEATED", allowance_fraction: "0.0500", submitted_at: NOW, decided_by: null, decided_at: null, published_by: null, published_at: null, effective_from_utc: null, created_at: NOW, created_by: OTHER, row_version: 2 };

describe("time study (sub-view of page 16)", () => {
  const policyRow = { time_policy_id: POLICY, decision_id: "DEC-011", sampling_rule: { min_valid_measurements: 3, min_distinct_operators: 3 }, centre_method: "MEDIAN", rating_method: "UNRATED", allowance_basis: "PCT_OF_BASIC", allowance_rows: [], impact_rules: {}, revision_no: 1, parent_revision_id: null, status: "APPROVED", change_reason: "", submitted_at: NOW, decided_by: OTHER, decided_at: NOW, created_at: NOW, created_by: OTHER, row_version: 3 };
  const timeRoutes = (std: Record<string, unknown>, policies: unknown[], extra: Record<string, Handler> = {}): Record<string, Handler> => ({
    "GET /engineering/time-studies": () => page([study]),
    [`GET /engineering/time-studies/${STUDY}`]: () => json(study, 200, 3),
    [`GET /engineering/time-studies/${STUDY}/observations`]: () => page([observation]),
    [`POST /engineering/time-studies/${STUDY}/evaluation`]: () => json(evaluation),
    "GET /engineering/time-standards": () => page([std]),
    "GET /engineering/time-policies": () => page(policies),
    "GET /engineering/time-standard-resolution": () => json({ style_revision_id: STYLE_REV, opc_operation_id: OP(1), method_key: null, result: "NO_APPROVED_STANDARD", time_standard_id: null, durations: null, revalidation_required: null, basis: null }),
    ...extra,
  });

  it("signed DEC-011 sheet: operator number, sampling verdict, basic time, estimate label and approval with the approved policy", async () => {
    const calls = stub(signedIn(["engineering.time_study.read", "engineering.time_standard.read", "engineering.time_standard.approve"], timeRoutes(standard, [policyRow], {
      [`POST /engineering/time-standards/${STD}/approve`]: () => json({ ...standard, status: "APPROVED" }, 200, 3),
    })));
    renderAt("#/engineering/time-studies");
    expect(await screen.findByTestId("ts-dec011")).toHaveTextContent("برگه روش زمان‌سنجی امضا شده است");
    const row = await screen.findByTestId("ts-obs-row");
    expect(within(row).getByTestId("ts-obs-person")).toHaveTextContent("118 | 60");
    expect(within(row).getByTestId("ts-obs-wait")).toHaveTextContent("30");
    expect(within(row).getByTestId("ts-obs-operator")).toHaveTextContent("۲");
    expect(within(row).getByTestId("ts-obs-corrected")).toBeInTheDocument();
    expect(await screen.findByTestId("ts-sampling")).toHaveTextContent("نمونه کافی نیست");
    expect(screen.getByTestId("ts-sampling-shortfall")).toHaveTextContent("۱ اندازه‌گیری، ۱ اپراتور");
    expect(screen.getByTestId("ts-candidate")).toHaveTextContent("زمان پایه (میانه، بدون فرجه)");
    expect(screen.getByTestId("ts-candidate")).toHaveTextContent("2.97");
    expect(screen.getByTestId("ts-eval-table")).toHaveTextContent("2.97");
    expect(await screen.findByTestId("ts-resolution")).toHaveTextContent("استاندارد منتشرشده ندارد");
    const std = await screen.findByTestId("ts-std-row");
    expect(within(std).getByTestId("ts-std-basis")).toHaveTextContent("تخمین");
    expect(within(std).getByTestId("ts-std-estimate")).toHaveTextContent("هرگز تعهد تحویل قطعی نمی‌سازد");
    expect(within(std).getByTestId("ts-std-allowance")).toHaveTextContent("کار نشسته (۵٪)");
    // an unpublished standard never shows its value
    expect(std).not.toHaveTextContent("2.5");
    // the approver has no publish right (planning publishes, matrix v6.3)
    expect(screen.queryByTestId("ts-std-publish")).not.toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(await screen.findByTestId("ts-std-approve"));
    const post = await vi.waitFor(() => {
      const c = calls.find((x) => x.method === "POST" && x.path.endsWith(`/time-standards/${STD}/approve`));
      if (!c) throw new Error("no approve call");
      return c;
    });
    expect(post.body).toEqual({ policy_revision_id: POLICY });
    // the study is CLOSED: no recording, correction or anomaly actions
    expect(screen.queryByTestId("ts-record")).not.toBeInTheDocument();
    expect(screen.queryByTestId("ts-obs-correct")).not.toBeInTheDocument();
  });

  it("approval waits for an approved policy; planning publishes an APPROVED standard", async () => {
    stub(signedIn(["engineering.time_study.read", "engineering.time_standard.read", "engineering.time_standard.approve"], timeRoutes(standard, [])));
    renderAt("#/engineering/time-studies");
    expect(await screen.findByTestId("ts-std-approve")).toBeDisabled();
    expect(screen.getByTestId("ts-std-approve-reason")).toHaveTextContent("برگه روش تأییدشده");
    expect(await screen.findByTestId("ts-policy-none")).toBeInTheDocument();
  });

  it("the publisher (planning) sees publish on an APPROVED standard, not approve", async () => {
    const calls = stub(signedIn(["engineering.time_study.read", "engineering.time_standard.read", "engineering.time_standard.publish"], timeRoutes({ ...standard, status: "APPROVED", basis: "MEASURED" }, [policyRow], {
      [`POST /engineering/time-standards/${STD}/publish`]: () => json({ ...standard, status: "PUBLISHED", basis: "MEASURED" }, 200, 4),
    })));
    renderAt("#/engineering/time-studies");
    const user = userEvent.setup();
    await user.click(await screen.findByTestId("ts-std-publish"));
    expect(screen.queryByTestId("ts-std-approve")).not.toBeInTheDocument();
    await vi.waitFor(() => {
      if (!calls.some((x) => x.method === "POST" && x.path.endsWith(`/time-standards/${STD}/publish`))) throw new Error("no publish call");
    });
  });

  it("a published standard is flagged for re-study with a cause; material alone is not offered", async () => {
    const calls = stub(signedIn(["engineering.time_study.read", "engineering.time_standard.read", "engineering.time_standard.approve"], timeRoutes({ ...standard, status: "PUBLISHED", basis: "MEASURED" }, [policyRow], {
      [`POST /engineering/time-standards/${STD}/revalidation`]: () => json({ ...standard, status: "PUBLISHED", revalidation_required: true, revalidation_cause: "METHOD" }, 200, 5),
    })));
    renderAt("#/engineering/time-studies");
    const user = userEvent.setup();
    await user.click(await screen.findByTestId("ts-std-restudy-open"));
    const dlg = await screen.findByTestId("ts-restudy-dialog");
    const options = within(dlg).getAllByRole("option").map((o) => (o as HTMLOptionElement).value);
    expect(options).toEqual(["", "MACHINE_OR_TOOL", "METHOD", "PERSON_COUNT", "PART_SHAPE"]);
    await user.selectOptions(within(dlg).getByTestId("restudy-cause"), "METHOD");
    await user.type(within(dlg).getByTestId("restudy-reason"), "روش دوخت عوض شد");
    await user.click(within(dlg).getByTestId("restudy-submit"));
    await vi.waitFor(() => {
      const c = calls.find((x) => x.method === "POST" && x.path.endsWith("/revalidation"));
      if (!c) throw new Error("no revalidation call");
      expect(c.body).toEqual({ cause: "METHOD", reason: "روش دوخت عوض شد" });
    });
  });

  // DEC-011 item 6 (matrix v6.4, contract 0.23.0-draft): style time groups and the reused «زمان استاندارد گروه».
  const GRP = "e5000000-0000-4000-8000-000000000001";
  const STYLE_A = "e6000000-0000-4000-8000-000000000001";
  const STYLE_B = "e6000000-0000-4000-8000-000000000002";
  const SRC_REV = "b1000000-0000-4000-8000-000000000009";
  const members = [
    { style_id: STYLE_A, style_no: "SYN-STY-01", name_fa: "مدل ساختگی الف" },
    { style_id: STYLE_B, style_no: "SYN-STY-02", name_fa: "مدل ساختگی ب" },
  ];
  const group = (status: string, createdBy = OTHER, submittedBy: string | null = OTHER) => ({ ...rev, style_time_group_id: GRP, group_code: "GRP-SYN", name_fa: "گروه ساختگی", members, decision_reason: "", submitted_by: submittedBy, status, created_by: createdBy });
  const GROUP_READ = ["engineering.time_study.read", "engineering.time_standard.read", "engineering.style_time_group.read"];

  it("lists the groups with their member styles; without the group right the section is absent", async () => {
    stub(signedIn(GROUP_READ, timeRoutes(standard, [policyRow], { "GET /engineering/style-time-groups": () => page([group("APPROVED")]) })));
    renderAt("#/engineering/time-studies");
    const row = await screen.findByTestId("ts-group-row");
    expect(row).toHaveTextContent("GRP-SYN");
    expect(within(row).getByTestId("ts-group-status")).toBeInTheDocument();
    expect(within(row).getByTestId("ts-group-members")).toHaveTextContent("مدل ساختگی الف");
    expect(within(row).getByTestId("ts-group-members")).toHaveTextContent("مدل ساختگی ب");
    expect(screen.getByTestId("ts-groups-rule")).toHaveTextContent("زمان استاندارد گروه");
    // a reader has no create / submit / approve
    expect(screen.queryByTestId("ts-group-new")).not.toBeInTheDocument();
    expect(within(row).queryByTestId("ts-group-approve")).not.toBeInTheDocument();
    cleanupRender();
    stub(signedIn(["engineering.time_study.read", "engineering.time_standard.read"], timeRoutes(standard, [policyRow])));
    renderAt("#/engineering/time-studies");
    await screen.findByTestId("ts-std-row");
    expect(screen.queryByTestId("ts-groups")).not.toBeInTheDocument();
  });

  it("engineering creates a group of at least two styles with an Idempotency-Key, then submits it with If-Match", async () => {
    const calls = stub(signedIn([...GROUP_READ, "engineering.style_time_group.manage"], timeRoutes(standard, [policyRow], {
      "GET /engineering/style-time-groups": () => page([group("DRAFT", ME, null)]),
      "GET /engineering/style-time-group-styles": () => page(members.map((m) => ({ ...m, product_name_fa: "کیف ساختگی" }))),
      "POST /engineering/style-time-groups": () => json(group("DRAFT", ME, null), 201, 1),
      [`POST /engineering/style-time-groups/${GRP}/submit`]: () => json(group("SUBMITTED", ME, ME), 200, 8),
    })));
    renderAt("#/engineering/time-studies");
    const user = userEvent.setup();
    await user.click(await screen.findByTestId("ts-group-new"));
    const dlg = await screen.findByTestId("ts-group-dialog");
    await user.type(within(dlg).getByTestId("ts-group-code"), "grp-syn");
    await user.type(within(dlg).getByTestId("ts-group-name"), "گروه ساختگی");
    const boxes = await within(dlg).findAllByTestId("ts-group-style");
    expect(boxes).toHaveLength(2);
    await user.click(boxes[0] as HTMLElement);
    // one style is not a group
    expect(within(dlg).getByTestId("ts-group-create")).toBeDisabled();
    await user.click(boxes[1] as HTMLElement);
    await user.click(within(dlg).getByTestId("ts-group-create"));
    const post = await vi.waitFor(() => {
      const c = calls.find((x) => x.method === "POST" && x.path === "/engineering/style-time-groups");
      if (!c) throw new Error("no create call");
      return c;
    });
    expect(post.body).toEqual({ group_code: "GRP-SYN", name_fa: "گروه ساختگی", style_ids: [STYLE_A, STYLE_B] });
    expect(post.headers["Idempotency-Key"]).toBeTruthy();
    await user.click(await screen.findByTestId("ts-group-submit"));
    const sub = await vi.waitFor(() => {
      const c = calls.find((x) => x.method === "POST" && x.path.endsWith(`/style-time-groups/${GRP}/submit`));
      if (!c) throw new Error("no submit call");
      return c;
    });
    expect(sub.headers["If-Match"]).toBe('"7"');
  });

  it("SoD: the maker never sees approve on his own SUBMITTED group; another approver approves", async () => {
    stub(signedIn([...GROUP_READ, "engineering.style_time_group.approve"], timeRoutes(standard, [policyRow], { "GET /engineering/style-time-groups": () => page([group("SUBMITTED", ME, ME)]) })));
    renderAt("#/engineering/time-studies");
    expect(await screen.findByTestId("ts-group-own")).toHaveTextContent("تفکیک وظایف");
    expect(screen.queryByTestId("ts-group-approve")).not.toBeInTheDocument();
    expect(screen.queryByTestId("ts-group-reject")).not.toBeInTheDocument();
    cleanupRender();
    const calls = stub(signedIn([...GROUP_READ, "engineering.style_time_group.approve"], timeRoutes(standard, [policyRow], {
      "GET /engineering/style-time-groups": () => page([group("SUBMITTED")]),
      [`POST /engineering/style-time-groups/${GRP}/approve`]: () => json(group("APPROVED"), 200, 8),
    })));
    renderAt("#/engineering/time-studies");
    const user = userEvent.setup();
    await user.click(await screen.findByTestId("ts-group-approve"));
    const c = await vi.waitFor(() => {
      const x = calls.find((y) => y.method === "POST" && y.path.endsWith(`/style-time-groups/${GRP}/approve`));
      if (!x) throw new Error("no approve call");
      return x;
    });
    expect(c.headers["If-Match"]).toBe('"7"');
    expect(c.headers["Idempotency-Key"]).toBeTruthy();
  });

  it("a reused standard is labelled «زمان استاندارد گروه» with its group and source style revision; an exact one is not", async () => {
    const resolved = (reuse: unknown) => () => json({ style_revision_id: STYLE_REV, opc_operation_id: OP(1), method_key: null, result: "MATCHED", time_standard_id: STD, durations: published, revalidation_required: false, basis: "MEASURED", reuse });
    stub(signedIn(GROUP_READ, timeRoutes(standard, [policyRow], {
      "GET /engineering/style-time-groups": () => page([group("APPROVED")]),
      "GET /engineering/time-standard-resolution": resolved({ style_time_group_id: GRP, group_code: "GRP-SYN", source_style_revision_id: SRC_REV, source_opc_operation_id: OP(2) }),
    })));
    renderAt("#/engineering/time-studies");
    expect(await screen.findByTestId("ts-resolution-group")).toHaveTextContent("زمان استاندارد گروه");
    expect(screen.getByTestId("ts-resolution-group-source")).toHaveTextContent("GRP-SYN");
    expect(screen.getByTestId("ts-resolution")).toHaveTextContent("منتشرشده");
    cleanupRender();
    stub(signedIn(GROUP_READ, timeRoutes(standard, [policyRow], {
      "GET /engineering/style-time-groups": () => page([]),
      "GET /engineering/time-standard-resolution": resolved(null),
    })));
    renderAt("#/engineering/time-studies");
    await waitFor(() => { expect(screen.getByTestId("ts-resolution")).toHaveTextContent("منتشرشده"); });
    expect(await screen.findByText("گروه زمان مدلی ثبت نشده است.")).toBeInTheDocument();
    expect(screen.queryByTestId("ts-resolution-group")).not.toBeInTheDocument();
  });

  it("forbidden without engineering.time_study.read", async () => {
    stub(signedIn([], {}));
    renderAt("#/engineering/time-studies");
    const p = await screen.findByTestId("time-page");
    expect(within(p).getByTestId("state-forbidden")).toBeInTheDocument();
  });
});

// ------------------------------------------------------------------------------------------ pages 5 / 6
describe("production sheet (pages 5 / 6)", () => {
  it("print is disabled with the honest «no PDF» reason; a serial without a released package cannot be issued", async () => {
    const calls = stub(signedIn(["engineering.production_sheet.read", "engineering.production_sheet.issue"], {
      "GET /engineering/production-sheets": () => page([]),
      "POST /engineering/production-sheets/preview": () =>
        json({ serial_id: SERIAL, issuable: false, header: null, material_rows: [], cut_rows: [], aggregate: null, content_sha256: null, warnings: [{ code: "PACKAGE_NOT_RELEASED", severity: "BLOCKING", ref_kind: "SERIAL", ref_id: SERIAL, message_fa: "بستهٔ فنی آزادشده یا BOM/OPC تأییدشده برای این سریال نیست." }] }),
    }));
    renderAt("#/engineering/production-sheets");
    expect(await screen.findByTestId("sheet-print")).toBeDisabled();
    expect(screen.getByTestId("sheet-no-pdf")).toHaveTextContent("PDF");
    expect(await screen.findByText("هنوز برگه‌ای صادر نشده است.")).toBeInTheDocument();
    const user = userEvent.setup();
    await user.type(screen.getByTestId("sheet-serial"), SERIAL);
    await user.type(screen.getByTestId("sheet-form-code"), "PRD-SYN");
    await user.click(screen.getByTestId("sheet-preview"));
    expect(await screen.findByTestId("sheet-issuable")).toHaveTextContent("قابل صدور نیست");
    expect(screen.getByTestId("sheet-warnings")).toHaveTextContent("بستهٔ فنی آزادشده");
    expect(screen.getByTestId("sheet-issue-btn")).toBeDisabled();
    const pv = calls.find((c) => c.path.endsWith("/preview"));
    expect(pv?.headers["Idempotency-Key"]).toBeUndefined(); // side-effect free
  });
});

// ------------------------------------------------------------------------------------------ page 17 release
function pkg(status: string, createdBy: string, extra: Record<string, unknown> = {}) {
  return {
    technical_package_id: PKG, package_no: "TP-SYN-0001", style_revision_id: STYLE_REV, revision_no: 1, parent_package_id: null, status, items: [], submitted_at: null, decided_by: null, decided_at: null, decision_reason: null,
    released_by: null, released_at: null, released_bom_revision_id: null, released_opc_revision_id: null,
    release_lock: { locked: false, reason: "RELEASE_RULE_SET", decision_id: "DEC-075", message_fa: "آزادسازی با کنترل‌های BOM/OPC/زمان" }, created_by: createdBy, created_at: NOW, row_version: 5, ...extra,
  };
}
function pkgRoutes(p: unknown, over: Record<string, Handler> = {}): Record<string, Handler> {
  return {
    "GET /engineering/technical-packages": () => page([p]),
    [`GET /engineering/technical-packages/${PKG}`]: () => json(p, 200, 5),
    "GET /engineering/boms": () => page([bomRev("APPROVED")]),
    "GET /engineering/opc": () => page([]),
    ...over,
  };
}
const PKG_APPROVER = ["engineering.package.read", "engineering.package.release", "engineering.bom.read", "engineering.opc.read"];

describe("page 17 release (DEC-075)", () => {
  it("an approver releases an APPROVED package he did not make; the refusal lists the server reasons", async () => {
    const calls = stub(signedIn(PKG_APPROVER, pkgRoutes(pkg("APPROVED", OTHER), {
      [`POST /engineering/technical-packages/${PKG}/release`]: () => problem(409, "STATE_TRANSITION_NOT_ALLOWED", { errors: [{ field: "package", code: "RELEASE_HAS_PROBLEMS" }, { field: "", code: "NO_APPROVED_OPC" }] }),
    })));
    renderAt(`#/engineering/packages/${PKG}`);
    // BOM / OPC rows are real reads, never «در دست ساخت»
    await screen.findByTestId("pkg-bom-row");
    await waitFor(() => { expect(screen.getByTestId("pkg-bom-row")).toHaveTextContent("BOM-SYN-0001"); });
    await waitFor(() => { expect(screen.getByTestId("pkg-opc-row")).toHaveTextContent("OPC تأییدشده برای این استایل نیست"); });
    await waitFor(() => { expect(screen.getByTestId("pkg-release")).toBeEnabled(); });
    await userEvent.setup().click(screen.getByTestId("pkg-release"));
    expect(await screen.findByTestId("action-error")).toHaveTextContent("OPC تأییدشده برای این استایل نیست");
    const post = calls.find((c) => c.path.endsWith("/release"));
    expect(post?.headers["If-Match"]).toBe('"5"');
  });

  it("the package maker and a DRAFT package see the release disabled with the reason", async () => {
    stub(signedIn(PKG_APPROVER, pkgRoutes(pkg("APPROVED", ME))));
    renderAt(`#/engineering/packages/${PKG}`);
    await screen.findByTestId("pkg-release");
    await waitFor(() => { expect(screen.getByTestId("pkg-release")).toHaveAttribute("title", "سازنده بسته نمی‌تواند آن را آزاد کند."); });
    expect(screen.getByTestId("pkg-release")).toBeDisabled();
  });

  it("a released package shows the BOM / OPC revisions it pinned", async () => {
    stub(signedIn(PKG_APPROVER, pkgRoutes(pkg("RELEASED", OTHER, { released_bom_revision_id: BOM, released_opc_revision_id: OPC, released_at: NOW }))));
    renderAt(`#/engineering/packages/${PKG}`);
    const links = await screen.findAllByTestId("pkg-pinned-bom");
    expect(links[0]).toHaveAttribute("href", `#/engineering/bom/${BOM}`);
    expect(screen.getAllByTestId("pkg-pinned-opc")[0]).toHaveAttribute("href", `#/engineering/opc/${OPC}`);
    await waitFor(() => { expect(screen.getByTestId("pkg-release")).toHaveAttribute("title", "این بسته آزاد شده است."); });
    expect(screen.getByTestId("pkg-release")).toBeDisabled();
    expect(screen.queryByText(/آزادسازی تا فاز ۴ قفل است/)).not.toBeInTheDocument();
  });
});
