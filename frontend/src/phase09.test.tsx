// PHASE_09 / 09.5: pages 26 and 27 and their client. fetch is stubbed at the HTTP boundary with answers of the shape of
// docs/api/planned/phase-09.yaml; the real flow runs in e2e/phase09.spec.ts. Every value is SYNTHETIC.
import { QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "./App";
import { ApiError } from "./api/client";
import { g9, outcomeUnknown, PERM9, type DispatchReturn, type FgCount, type FgLocation, type FgReceipt, type FgStockRow, type OpenCommitment, type SalesDocument, type Shipment } from "./api/phase09";
import { conditionState, wholeNumber } from "./lib/labels09";
import { clockTime } from "./lib/p9pickers";
import { createQueryClient } from "./queryClient";

const RID = "11111111-2222-4333-8444-555555555555";
const ME = "aaaaaaaa-0000-4000-8000-000000000001";
const OTHER = "aaaaaaaa-0000-4000-8000-000000000002";
const NOW = new Date().toISOString();
const uid = (prefix: string, i: number) => `${prefix}000000-0000-4000-8000-${String(i).padStart(12, "0")}`;
const CUST = uid("c1", 1);
const ship = (i: number, more: Partial<Shipment> = {}): Shipment => ({
  shipment_id: uid("51", i), shipment_no: `SH-1300-${String(i).padStart(4, "0")}`, customer_id: CUST, state: "DRAFT", planned_date: null, dispatched_at: null, dispatched_by: null, late_entry_reason: null, delivery: null, row_version: 1,
  lines: [{ shipment_line_id: uid("52", i), line_no: 1, serial_id: uid("5e", 1), serial_number: "900001", order_line_id: uid("01", 1), document_line_id: null, document_state: null, qty: 3, actual_grades: [], received_qty: 0, refused_qty: 0, lost_qty: 0, picks: [] }],
  ...more,
});
const doc = (i: number, more: Partial<SalesDocument> = {}): SalesDocument => ({
  sales_document_id: uid("d0", i), source: "MANUAL", fiscal_year: "1300", document_no: `SYN-${String(i)}`, document_no_raw: `SYN-${String(i)}`, similar_document_ids: [], customer_id: CUST, state: "ENTERED",
  lines: [{ document_line_id: uid("d1", i), line_no: 1, serial_id: uid("5e", 1), qty: 10, drawn_qty: 0 }], entered_by: OTHER, matched_by: null, row_version: 1, ...more,
});
const commit = (i: number, more: Partial<OpenCommitment> = {}): OpenCommitment => ({
  serial_id: uid("5e", i), serial_number: String(900000 + i), order_id: uid("00", i), order_line_id: uid("01", i), customer_id: CUST, required_grade: null, requested_due_date: null, ordered_qty: 10, planned_qty: 0, quantities: { ordered_qty: 10, in_transit_qty: 0, delivered_qty: 0, net_shipped_qty: 0, outstanding_qty: 10 }, dispatchable_qty: 4, hidden_by_count: null, ...more,
});
const place = (i: number, more: Partial<FgLocation> = {}): FgLocation => ({ location_id: uid("10", i), code: `SYN-FG-${String(i)}`, name_fa: `محل ${String(i)}`, kind: "STORAGE", status: "ACTIVE", row_version: 1, ...more });

interface Call { method: string; path: string; query: URLSearchParams; key: string | null; ifMatch: string | null; body: unknown }
type Handler = (c: Call) => Response;
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", "X-Request-ID": RID } });
const refusal = (status: number, code: string, reason?: string, field = "lines") =>
  new Response(JSON.stringify({ type: "about:blank", title: "x", status, code, message_fa: "درخواست رد شد.", request_id: RID, errors: reason ? [{ field, code: reason }] : [] }), { status, headers: { "Content-Type": "application/problem+json", "X-Request-ID": RID } });
const page = (items: unknown[], next: string | null = null) => json({ items, page: { page_size: 20, next_cursor: next } });
const eligibility = (s: Shipment, findings: { shipment_line_id: string; reason: string }[] = [], more: object = {}) => json({ shipment_id: s.shipment_id, eligible: findings.length === 0, checked_at: NOW, findings, warnings: [], not_checked: [], ...more });

/** Routes by `METHOD /path`; a list that a test does not name is empty. A handler that throws is a lost connection. */
function serve(actions: string[], routes: Record<string, Handler>): Call[] {
  const calls: Call[] = [];
  const base: Record<string, Handler> = {
    "GET /version": () => json({ api_version: "v1", contract_version: "0.17.0-draft", build_commit: "abcdef1234567", environment: "dev" }),
    "GET /auth/session": () => json({ session_handle: "s1", state: "ACTIVE", user_id: ME, created_at: NOW, last_seen_at: NOW, expires_at: NOW, mfa_verified_at: NOW, network_zone: "INTERNAL" }),
    "GET /me": () => json({ user: { user_id: ME, username: "syn.user", display_name: "کاربر ساختگی", status: "ACTIVE", account_kind: "PERSON", network_policy: "ANY_WITH_MFA_OUTSIDE", mfa_enrolled: true, created_at: NOW, created_by: null, row_version: 1 }, roles: [], positions: [] }),
    "GET /me/permissions": () => json({ user_id: ME, computed_at: NOW, grants: actions.map((a) => ({ action: a, scope: { kind: "GLOBAL" }, via_role: "syn_role" })) }),
  };
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const [raw = "", query = ""] = url.split("?");
    const h = new Headers(init?.headers);
    const c: Call = { method: init?.method ?? "GET", path: raw.replace("/api/v1", ""), query: new URLSearchParams(query), key: h.get("Idempotency-Key"), ifMatch: h.get("If-Match"), body: typeof init?.body === "string" ? JSON.parse(init.body) as unknown : null };
    calls.push(c);
    const handler = routes[`${c.method} ${c.path}`] ?? base[`${c.method} ${c.path}`] ?? (c.method === "GET" ? () => page([]) : undefined);
    if (!handler) return Promise.reject(new TypeError(`unrouted ${c.method} ${c.path}`));
    try { return Promise.resolve(handler(c)); } catch (e) { return Promise.reject(e instanceof Error ? e : new Error(String(e))); }
  }));
  return calls;
}
function open(hash = "#/dispatch/shipments") {
  window.location.hash = hash;
  return render(<QueryClientProvider client={createQueryClient()}><App /></QueryClientProvider>);
}
const writes = (calls: Call[]) => calls.filter((c) => c.method !== "GET");
const lost = (): never => { throw new TypeError("connection lost"); };
const ALL = Object.values(PERM9);

/** The shipment list, one record and its eligibility, all from one mutable record. */
function one(s: { now: Shipment }, more: Record<string, Handler> = {}): Record<string, Handler> {
  const base = `/dispatch/shipments/${s.now.shipment_id}`;
  return { "GET /dispatch/shipments": () => page([s.now]), [`GET ${base}`]: () => json(s.now), [`GET ${base}/eligibility`]: () => eligibility(s.now), ...more };
}

beforeEach(() => { window.location.hash = ""; });

describe("client", () => {
  it("only a lost answer, a server fault or a running first request keeps the key", () => {
    const e = (status: number | null, code: string | null, kind: "problem" | "network" | "contract" = "problem") => outcomeUnknown(new ApiError({ kind, status, code }));
    expect([e(null, null, "network"), e(502, null, "network"), e(200, null, "contract"), e(500, "INTERNAL_ERROR"), e(409, "IDEMPOTENCY_IN_PROGRESS")]).toEqual([true, true, true, true, true]);
    expect([e(412, "VERSION_CONFLICT"), e(409, "STATE_TRANSITION_NOT_ALLOWED"), e(400, "VALIDATION_FAILED"), e(403, "ACCESS_DENIED"), e(422, "IDEMPOTENCY_KEY_REUSED")]).toEqual([false, false, false, false, false]);
  });
  it("refuses an answer that leaves out a quantity or what nobody checked", () => {
    expect(g9.shipment(ship(1))).toBe(true);
    expect(g9.shipment(JSON.parse(JSON.stringify({ ...ship(1), lines: [{ ...ship(1).lines[0], received_qty: undefined }] })))).toBe(false);
    expect(g9.eligibility({ shipment_id: uid("51", 1), eligible: true, checked_at: NOW, findings: [], warnings: [] })).toBe(false);
  });
  it("refuses a record of the store that does not name its serial", () => {
    const lines = [{ line_id: uid("cc", 1), serial_id: uid("5e", 1), serial_number: "900001", qc_release_id: uid("4e", 1), location_id: uid("10", 1), counted_qty: 4, expected_qty: null, hidden_by_count: null }];
    expect([g9.goodsReturn(back()), g9.count(count({ lines })), g9.countGoodsPage({ items: [goods()], page: { page_size: 20, next_cursor: null } })]).toEqual([true, true, true]);
    const without = (x: object) => JSON.parse(JSON.stringify({ ...x, serial_number: undefined })) as unknown;
    expect([g9.goodsReturn(without(back())), g9.count(count({ lines: lines.map(without) as never }))]).toEqual([false, false]);
  });
  it("whole numbers with any digits; never rounded, never 0", () => {
    expect(["3", "۳", "٣", " ۱۰ ", "1000000"].map((x) => wholeNumber(x))).toEqual([3, 3, 3, 10, 1_000_000]);
    expect(["", "0", "2.5", "۲٫۵", "-1", "1e3", "1000001", "x"].map((x) => wholeNumber(x))).toEqual(Array<null>(8).fill(null));
    expect([wholeNumber("0", 0), wholeNumber("", 0)]).toEqual([0, null]); // an empty field is not a zero
  });
  it("a clock time with any digits, or nothing", () => {
    expect(["14:30", "۹:۰۵", "24:00", "7", "12:60"].map(clockTime)).toEqual(["14:30", "09:05", null, null, null]);
  });
  it("a condition is right only when it was checked and there are goods to judge", () => {
    const e = (reasons: string[], not_checked: string[] = [], warnings: string[] = []) => ({ shipment_id: "x", eligible: false, checked_at: NOW, not_checked, findings: reasons.map((reason) => ({ shipment_line_id: "l", reason })), warnings: warnings.map((warning) => ({ shipment_line_id: "l", warning })) });
    expect(["STOCK", "GRADE", "NET_SHIPPED"].map((c) => conditionState(e(["STOCK_NOT_AVAILABLE"]), c))).toEqual(["broken", "unknown", "ok"]);
    expect([conditionState(e([], ["GRADE"]), "GRADE"), conditionState(e(["STATE_NOT_ALLOWED"]), "STOCK"), conditionState(e([], [], ["RAHKARAN_RECEIPT_MISSING"]), "RAHKARAN_RECEIPT")]).toEqual(["unknown", "unknown", "warning"]);
  });
});

describe("access and truth", () => {
  it("without the permission: the no-access state, no call to dispatch and no menu entry", async () => {
    const calls = serve([], {});
    open();
    expect(await screen.findByTestId("state-forbidden")).toBeInTheDocument();
    expect(calls.filter((c) => /dispatch|\/fg\//.test(c.path))).toEqual([]);
    expect(screen.queryByTestId("nav-dispatch-shipments")).toBeNull();
  });
  it("a 403 of the server shows the no-access state too", async () => {
    serve(ALL, { "GET /dispatch/shipments": () => refusal(403, "ACCESS_DENIED") });
    open();
    expect(await within(await screen.findByTestId("shipments-panel")).findByTestId("state-forbidden")).toBeInTheDocument();
  });
  it("a summary that did not arrive is «—» and never 0; unknown conditions are not ticked", async () => {
    const s = { now: ship(1) };
    let fail = true;
    serve(ALL, one(s, {
      "GET /dispatch/summary": () => (fail ? refusal(500, "INTERNAL_ERROR") : json({ open_shipments: 1, complete_shipments: 0, partial_shipments: 2, quality_blocked_shipments: 0, as_of: NOW })),
      [`GET /dispatch/shipments/${s.now.shipment_id}/eligibility`]: () => eligibility(s.now, [{ shipment_line_id: uid("52", 1), reason: "ERP_DOCUMENT_REQUIRED" }, { shipment_line_id: uid("52", 1), reason: "STOCK_NOT_AVAILABLE" }]),
    }));
    const { unmount } = open();
    await waitFor(() => { expect(screen.getByTestId("kpi-open_shipments")).toHaveTextContent("—"); });
    for (const k of ["open", "complete", "partial", "quality_blocked"]) expect(screen.getByTestId(`kpi-${k}_shipments`).textContent).not.toMatch(/[0-9۰-۹]/);
    expect(await screen.findByTestId("alert-verdict")).toHaveTextContent("هنوز قابل ارسال نیست");
    const states = within(screen.getByTestId("precheck-conditions")).getAllByRole("listitem").map((x) => x.dataset.state);
    expect(states).toEqual(["unknown", "unknown", "broken", "unknown", "ok", "unknown"]);
    expect(screen.getByTestId("precheck-outstanding")).toHaveTextContent("نامعلوم");
    expect(within(screen.getByTestId("flow")).getAllByRole("listitem").map((x) => x.dataset.step)).toEqual(["done", "stopped", "now", "idle", "idle", "idle"]);
    expect(document.body).not.toHaveTextContent(/صدور فاکتور|افزودن نمونه|در دست ساخت:/);
    unmount();
    fail = false;
    open();
    await waitFor(() => { expect(screen.getByTestId("kpi-partial_shipments")).toHaveTextContent("۲"); });
    expect(screen.getByTestId("kpi-complete_shipments")).toHaveTextContent("۰"); // this zero came from the server
  });
  it("findings are named per serial, in Persian", async () => {
    const s = { now: ship(1) };
    serve(ALL, one(s, { [`GET /dispatch/shipments/${s.now.shipment_id}/eligibility`]: () => eligibility(s.now, [{ shipment_line_id: uid("52", 1), reason: "ORDER_ON_HOLD" }]) }));
    open(`#/dispatch/shipments/${s.now.shipment_id}`);
    const f = await screen.findByTestId("findings");
    expect(f).toHaveTextContent("سریال 900001: سفارش متوقف است یا هنوز آزاد نشده است.");
  });
});

describe("list", () => {
  it("empty, error with retry, filters on the server and cursor paging", async () => {
    let fail = true;
    const many = Array.from({ length: 23 }, (_, i) => ship(i + 1));
    const calls = serve(ALL, { "GET /dispatch/shipments": (c) => (fail ? refusal(500, "INTERNAL_ERROR") : c.query.get("state") === "CANCELLED" ? page([]) : c.query.get("cursor") ? page(many.slice(20)) : page(many.slice(0, 20), "next")) });
    open();
    const panel = await screen.findByTestId("shipments-panel");
    expect(await within(panel).findByTestId("state-error")).toHaveTextContent("ارسال‌ها دریافت نشد");
    fail = false;
    await userEvent.click(within(panel).getByRole("button", { name: "تلاش مجدد" }));
    await waitFor(() => { expect(within(panel).getAllByTestId("shipment-row")).toHaveLength(20); });
    await userEvent.click(within(panel).getByTestId("pager-next"));
    await waitFor(() => { expect(within(panel).getAllByTestId("shipment-row")).toHaveLength(3); });
    await userEvent.type(within(panel).getByTestId("table-search"), "۰۰۲۲");
    expect(within(panel).getAllByTestId("shipment-row")).toHaveLength(1);
    await userEvent.selectOptions(within(panel).getByTestId("state-filter"), "CANCELLED");
    expect(await within(panel).findByTestId("state-empty")).toHaveTextContent("ارسالی با این فیلتر نیست");
    const last = calls.filter((c) => c.path === "/dispatch/shipments").at(-1);
    expect([last?.query.get("state"), last?.query.get("cursor")]).toEqual(["CANCELLED", null]);
  });
  it("a refresh that fails keeps the list and marks it as old", async () => {
    let fail = false;
    const s = { now: ship(1) };
    serve(ALL, one(s, { "GET /dispatch/shipments": () => (fail ? lost() : page([s.now])) }));
    open();
    await screen.findByTestId("shipment-row");
    fail = true;
    act(() => { window.dispatchEvent(new Event("visibilitychange")); });
    expect(await within(screen.getByTestId("shipments-panel")).findByTestId("state-stale")).toBeInTheDocument();
    expect(screen.getByTestId("shipment-row")).toBeInTheDocument();
  });
});

describe("plan", () => {
  it("creates from the open commitments of one customer; a lost answer is repeated with the same key, a refusal is not", async () => {
    let turn = 0;
    const calls = serve(ALL, {
      "GET /dispatch/commitments": (c) => page(c.query.get("customer_id") ? [commit(1), commit(2)] : [commit(1), commit(2), commit(3, { customer_id: uid("c1", 2) })]),
      "POST /dispatch/shipments": () => { turn += 1; return turn === 1 ? lost() : turn === 2 ? refusal(409, "STATE_TRANSITION_NOT_ALLOWED", "SHIP_EXCEEDS_ORDER") : json(ship(1), 201); },
      [`GET /dispatch/shipments/${uid("51", 1)}`]: () => json(ship(1)),
      [`GET /dispatch/shipments/${uid("51", 1)}/eligibility`]: () => eligibility(ship(1)),
    });
    open();
    await userEvent.click(await screen.findByTestId("plan-new"));
    const d = await screen.findByTestId("plan-dialog");
    expect(await within(d).findAllByTestId("commitment")).toHaveLength(3);
    expect(within(d).getAllByTestId("commitment")[0]).toHaveTextContent("۱۰۰۱۰۴"); // ordered, planned, owed, in the store
    expect(within(d).getByTestId("plan-submit")).toBeDisabled();
    await userEvent.click(within(d).getByRole("button", { name: "افزودن: سریال 900001" }));
    await waitFor(() => { expect(within(d).getAllByTestId("commitment")).toHaveLength(2); }); // only this customer
    await userEvent.type(within(d).getByTestId("line-qty"), "۳");
    await userEvent.type(within(d).getByTestId("plan-date"), "1405/13/01");
    await userEvent.click(within(d).getByTestId("plan-submit"));
    expect(writes(calls)).toHaveLength(0); // an impossible date is not silently dropped
    await userEvent.clear(within(d).getByTestId("plan-date"));
    await userEvent.type(within(d).getByTestId("plan-date"), "1405/10/10");
    await userEvent.click(within(d).getByTestId("plan-submit"));
    expect(await within(d).findByTestId("action-error")).toHaveTextContent("ارتباط با سرور برقرار نشد");
    await userEvent.click(within(d).getByTestId("plan-submit"));
    await waitFor(() => { expect(within(d).getByTestId("action-error")).toHaveTextContent("از مقدار سفارش بیشتر می‌شود"); });
    await userEvent.click(within(d).getByTestId("plan-submit"));
    expect(await screen.findByTestId("shipment-dialog")).toBeInTheDocument();
    const [a, b, c] = writes(calls);
    expect(a?.body).toEqual({ customer_id: CUST, planned_date: "2026-12-31", lines: [{ serial_id: uid("5e", 1), qty: 3 }] });
    expect(a?.key).toMatch(/^[0-9a-f-]{36}$/);
    expect(b?.key).toBe(a?.key);
    expect(c?.key).not.toBe(a?.key);
  });
  it("closing the dialog after a lost answer does not forget the key; other content gets its own", async () => {
    const calls = serve(ALL, { "GET /dispatch/commitments": () => page([commit(1)]), "POST /dispatch/shipments": lost });
    open();
    for (const qty of ["3", "3", "4"]) {
      await userEvent.click(await screen.findByTestId("plan-new"));
      const d = await screen.findByTestId("plan-dialog");
      await userEvent.click(await within(d).findByTestId("commitment-add"));
      await userEvent.type(within(d).getByTestId("line-qty"), qty);
      await userEvent.click(within(d).getByTestId("plan-submit"));
      await within(d).findByTestId("action-error");
      await userEvent.keyboard("{Escape}");
    }
    const keys = writes(calls).map((c) => c.key);
    expect(keys[1]).toBe(keys[0]);
    expect(keys[2]).not.toBe(keys[0]);
  });
  it("a changed DRAFT is not overwritten: 412, reload, new content in the form, new key and version", async () => {
    const s = { now: ship(1) };
    const calls = serve(ALL, one(s, {
      "GET /dispatch/commitments": () => page([commit(1)]),
      [`PATCH /dispatch/shipments/${s.now.shipment_id}`]: (c) => (c.ifMatch === `"${String(s.now.row_version)}"` ? json(s.now) : refusal(412, "VERSION_CONFLICT")),
    }));
    open(`#/dispatch/shipments/${s.now.shipment_id}`);
    await userEvent.click(await screen.findByTestId("shipment-edit"));
    const d = await screen.findByTestId("edit-dialog");
    expect(within(d).getByTestId("edit-submit")).toBeDisabled(); // nothing changed yet
    await userEvent.clear(within(d).getByTestId("line-qty"));
    await userEvent.type(within(d).getByTestId("line-qty"), "5");
    s.now = { ...s.now, row_version: 2, lines: s.now.lines.map((l) => ({ ...l, qty: 7 })) }; // somebody else
    await userEvent.click(within(d).getByTestId("edit-submit"));
    await userEvent.click(await within(d).findByTestId("version-conflict-reload"));
    await userEvent.click(await within(d).findByTestId("edit-reload"));
    expect(within(d).getByTestId("line-qty")).toHaveValue("7");
    await userEvent.clear(within(d).getByTestId("line-qty"));
    await userEvent.type(within(d).getByTestId("line-qty"), "5");
    await userEvent.click(within(d).getByTestId("edit-submit"));
    await waitFor(() => { expect(screen.queryByTestId("edit-dialog")).toBeNull(); });
    const [a, b] = writes(calls);
    expect([a?.ifMatch, b?.ifMatch]).toEqual(['"1"', '"2"']);
    expect(b?.body).toEqual({ lines: [{ serial_id: uid("5e", 1), qty: 5 }] });
    expect(b?.key).not.toBe(a?.key);
  });
});

describe("sales issue and match", () => {
  it("a matched shipment whose document was stopped is not green anywhere, and no finding is dropped in silence", async () => {
    const s = { now: ship(1, { state: "DOCUMENT_MATCHED" }) };
    s.now.lines = s.now.lines.map((l) => ({ ...l, document_line_id: uid("d1", 1), document_state: "CONFLICT" }));
    const reasons = ["SERIAL_NOT_SHIPPABLE", "ORDER_ON_HOLD", "SALES_DOCUMENT_NOT_VALID"];
    serve(ALL, one(s, { [`GET /dispatch/shipments/${s.now.shipment_id}/eligibility`]: () => eligibility(s.now, reasons.map((reason) => ({ shipment_line_id: uid("52", 1), reason }))) }));
    open();
    const row = await screen.findByTestId("shipment-row");
    expect(row).toHaveTextContent("متوقف");
    expect(row).not.toHaveTextContent("تطبیق شد");
    const flow = screen.getByTestId("flow");
    await waitFor(() => { expect(within(flow).getAllByRole("listitem").map((x) => x.dataset.step)).toEqual(["done", "now", "stopped", "now", "idle", "idle"]); });
    expect(flow).not.toHaveTextContent("تطبیق شد");
    expect(screen.getByTestId("precheck")).toHaveTextContent("حواله رسمیحواله متوقف است");
    const alerts = await screen.findAllByTestId("alert-finding");
    expect(alerts.map((a) => a.dataset.code)).toEqual(["SALES_DOCUMENT_NOT_VALID"]);
    expect(screen.getByTestId("alert-verdict")).toHaveTextContent("هنوز قابل ارسال نیست؛ ۳ مورد در «بررسی کامل».");
    await userEvent.click(screen.getByTestId("shipment-open"));
    expect(await screen.findByTestId("shipment-state")).toHaveTextContent("حواله متوقف است");
    expect(screen.getByTestId("shipment-stopped")).toHaveTextContent("به پیش‌نویس برگردانید");
  });
  it("the stored answer of an earlier attempt is not shown as a new entry; the next one gets a new key", async () => {
    let turn = 0;
    const calls = serve(ALL, {
      "GET /dispatch/commitments": () => page([commit(1)]),
      "POST /dispatch/sales-documents": () => {
        turn += 1;
        if (turn === 1) return lost();
        const r = json(doc(1), 201);
        if (turn === 2) r.headers.set("Idempotent-Replayed", "true");
        return r;
      },
    });
    open();
    for (const text of [null, "چیز تازه‌ای ثبت نشد", "حواله ثبت شد"]) {
      await userEvent.click(await screen.findByTestId("document-new"));
      const d = await screen.findByTestId("document-dialog");
      await userEvent.type(within(d).getByTestId("document-year"), "1300");
      await userEvent.type(within(d).getByTestId("document-no"), "SYN-1");
      await userEvent.click(await within(d).findByTestId("commitment-add"));
      await userEvent.type(within(d).getByTestId("line-no"), "1");
      await userEvent.type(within(d).getByTestId("line-qty"), "10");
      await userEvent.click(within(d).getByTestId("document-submit"));
      if (text === null) {
        await within(d).findByTestId("action-error");
        await userEvent.keyboard("{Escape}");
        continue;
      }
      expect(await screen.findByTestId("document-result")).toHaveTextContent(text);
      expect(screen.queryAllByTestId("replayed")).toHaveLength(turn === 2 ? 1 : 0);
      await userEvent.click(screen.getByTestId("document-close"));
    }
    const keys = writes(calls).map((c) => c.key);
    expect(keys[1]).toBe(keys[0]);
    expect(keys[2]).not.toBe(keys[0]);
  });
  it("shows the warnings of the answer with the similar documents, and an identical repeat as «nothing was added»", async () => {
    let known = false;
    serve(ALL, {
      "GET /dispatch/commitments": () => page([commit(1)]),
      [`GET /dispatch/sales-documents/${uid("d0", 9)}`]: () => json(doc(9, { document_no: "SYN-09", state: "CANCELLED" })),
      "POST /dispatch/sales-documents": () => json(doc(1, { similar_document_ids: [uid("d0", 9)], warnings: ["NUMBER_OF_CANCELLED_DOCUMENT", "SIMILAR_NUMBER"] }), known ? 200 : 201),
    });
    open();
    for (const text of ["حواله ثبت شد", "چیزی اضافه نشد"]) {
      await userEvent.click(await screen.findByTestId("document-new"));
      const d = await screen.findByTestId("document-dialog");
      await userEvent.type(within(d).getByTestId("document-year"), "۱۳۰۰");
      await userEvent.type(within(d).getByTestId("document-no"), "SYN-1");
      await userEvent.click(await within(d).findByTestId("commitment-add"));
      await userEvent.type(within(d).getByTestId("line-qty"), "10");
      expect(within(d).getByTestId("line-no")).toHaveValue(""); // copied from the paper, never suggested
      expect(within(d).getByTestId("document-submit")).toBeDisabled();
      await userEvent.type(within(d).getByTestId("line-no"), "۱");
      await userEvent.click(within(d).getByTestId("document-submit"));
      expect(await screen.findByTestId("document-result")).toHaveTextContent(text);
      const w = screen.getByTestId("document-warnings");
      expect(w).toHaveTextContent("شماره‌ای بسیار شبیه");
      expect(w).toHaveTextContent("قبلاً لغو شده است");
      await waitFor(() => { expect(w).toHaveTextContent("1300/SYN-09"); });
      await userEvent.click(screen.getByTestId("document-close"));
      known = true;
    }
  });
  it("other content under a known number: the refusal says that the first is stopped, and the list is read again", async () => {
    let turn = 0;
    const calls = serve(ALL, {
      "GET /dispatch/commitments": () => page([commit(1)]),
      "POST /dispatch/sales-documents": () => { turn += 1; return turn === 1 ? refusal(409, "STATE_TRANSITION_NOT_ALLOWED", "ERP_DOCUMENT_CONFLICT", "document_no") : json(doc(1, { state: "CONFLICT", warnings: [] })); },
    });
    open();
    await userEvent.click(await screen.findByTestId("document-new"));
    const d = await screen.findByTestId("document-dialog");
    await userEvent.type(within(d).getByTestId("document-year"), "1300");
    await userEvent.type(within(d).getByTestId("document-no"), "SYN-1");
    await userEvent.click(await within(d).findByTestId("commitment-add"));
    await userEvent.type(within(d).getByTestId("line-no"), "1");
    await userEvent.type(within(d).getByTestId("line-qty"), "9");
    const reads = () => calls.filter((c) => c.method === "GET" && c.path.startsWith("/dispatch/sales-documents")).length;
    const before = reads();
    await userEvent.click(within(d).getByTestId("document-submit"));
    expect(await within(d).findByTestId("action-error")).toHaveTextContent("حواله اول هم تا رفع اختلاف متوقف است");
    expect(within(d).getByTestId("action-error")).toHaveTextContent(/^این شماره حواله قبلاً با محتوای دیگری ثبت شده است/);
    await waitFor(() => { expect(reads()).toBeGreaterThan(before); });
    await userEvent.click(within(d).getByTestId("document-submit"));
    expect(await screen.findByTestId("document-stopped")).toHaveTextContent("متوقف");
  });
  it("the author is told before the click that he cannot match, and the refusal of the server is shown", async () => {
    const s = { now: ship(1) };
    const base = `/dispatch/shipments/${s.now.shipment_id}`;
    const calls = serve(ALL, one(s, {
      "GET /dispatch/sales-documents": (c) => page(c.query.get("serial_id") ? [doc(1, { entered_by: ME }), doc(2), doc(3, { state: "CANCELLED" }), doc(4, { customer_id: uid("c1", 2) })] : []),
      [`POST ${base}/match-document`]: (c) => {
        if (JSON.stringify(c.body).includes(uid("d1", 1))) return refusal(403, "SELF_APPROVAL_FORBIDDEN", "APPROVER_IS_MAKER");
        s.now = { ...s.now, state: "DOCUMENT_MATCHED", row_version: 2 };
        return json(s.now);
      },
    }));
    open(`#/dispatch/shipments/${s.now.shipment_id}`);
    await userEvent.click(await screen.findByTestId("shipment-match"));
    const d = await screen.findByTestId("match-dialog");
    const select = await within(d).findByTestId("match-line");
    expect(within(select).getAllByRole("option")).toHaveLength(3); // the cancelled one and that of another customer are left out
    expect(within(d).queryByTestId("match-own")).toBeNull();
    await userEvent.selectOptions(select, uid("d1", 1));
    expect(within(d).getByTestId("match-own")).toHaveTextContent("همکار دیگری");
    await userEvent.click(within(d).getByTestId("match-submit"));
    expect(await within(d).findByTestId("action-error")).toHaveTextContent("شما این حواله را ثبت کرده‌اید");
    await userEvent.selectOptions(select, uid("d1", 2));
    await userEvent.click(within(d).getByTestId("match-submit"));
    await waitFor(() => { expect(screen.queryByTestId("match-dialog")).toBeNull(); });
    expect(screen.getByTestId("shipment-state")).toHaveTextContent("حواله تطبیق شد");
    expect(writes(calls)[1]?.body).toEqual({ lines: [{ shipment_line_id: uid("52", 1), document_line_id: uid("d1", 2) }] });
  });
  it("back to draft and cancel need a reason; a 412 is answered with a reload and a new key", async () => {
    const s = { now: ship(1, { state: "DOCUMENT_MATCHED", row_version: 4 }) };
    const base = `/dispatch/shipments/${s.now.shipment_id}`;
    const calls = serve(ALL, one(s, { [`POST ${base}/cancel`]: (c) => { if (c.ifMatch !== `"${String(s.now.row_version)}"`) return refusal(412, "VERSION_CONFLICT"); s.now = { ...s.now, state: "CANCELLED", row_version: 6 }; return json(s.now); } }));
    open(`#${base}`);
    await userEvent.click(await screen.findByTestId("shipment-cancel"));
    const d = await screen.findByTestId("cancel-dialog");
    expect(within(d).getByTestId("reason-submit")).toBeDisabled();
    await userEvent.type(within(d).getByTestId("reason-input"), "دلیل ساختگی");
    s.now = { ...s.now, row_version: 5 };
    await userEvent.click(within(d).getByTestId("reason-submit"));
    await userEvent.click(await within(d).findByTestId("version-conflict-reload"));
    await waitFor(() => { expect(calls.filter((c) => c.path === base).length).toBeGreaterThan(1); });
    await userEvent.click(within(d).getByTestId("reason-submit"));
    await waitFor(() => { expect(screen.getByTestId("shipment-state")).toHaveTextContent("لغو شد"); });
    const [a, b] = writes(calls);
    expect([a?.ifMatch, b?.ifMatch]).toEqual(['"4"', '"5"']);
    expect(b?.key).not.toBe(a?.key);
    expect(screen.queryByTestId("shipment-reopen")).toBeNull();
  });
  it("reading alone: every action is visible, disabled and explained", async () => {
    const s = { now: ship(1) };
    serve([PERM9.shipmentRead], one(s));
    open(`#/dispatch/shipments/${s.now.shipment_id}`);
    for (const id of ["match", "document", "edit", "cancel"]) expect(await screen.findByTestId(`shipment-${id}-denied`)).toBeDisabled();
    expect(screen.getByTestId("plan-new-denied")).toHaveAttribute("title", expect.stringContaining("مجوز") as string);
  });
});

describe("locations", () => {
  it("creates, renames and retires; a retired one offers nothing", async () => {
    let list = [place(1), place(2, { status: "RETIRED", kind: "QUARANTINE" })];
    const calls = serve(ALL, {
      "GET /fg/locations": () => page(list),
      "POST /fg/locations": () => refusal(400, "VALIDATION_FAILED", "CODE_ALREADY_EXISTS", "code"),
      [`PATCH /fg/locations/${uid("10", 1)}`]: (c) => { list = [place(1, { ...(c.body as Partial<FgLocation>), row_version: 2 }), ...list.slice(1)]; return json(list[0]); },
    });
    open("#/fg/store");
    await userEvent.click(await screen.findByTestId("tab-locations"));
    const p = screen.getByTestId("store-panel");
    expect(await within(p).findAllByTestId("location-rename")).toHaveLength(1);
    await userEvent.click(within(p).getByTestId("location-new"));
    const d = await screen.findByTestId("location-dialog");
    await userEvent.type(within(d).getByTestId("location-code"), "SYN-FG-1");
    await userEvent.type(within(d).getByTestId("location-name"), "محل ساختگی");
    await userEvent.click(within(d).getByTestId("location-submit"));
    expect(await within(d).findByTestId("action-error")).toHaveTextContent("قبلاً ثبت شده است");
    await userEvent.keyboard("{Escape}");
    await userEvent.click(within(p).getByTestId("location-rename"));
    await userEvent.clear(screen.getByTestId("location-name"));
    await userEvent.type(screen.getByTestId("location-name"), "نام تازه");
    await userEvent.click(screen.getByTestId("location-submit"));
    await waitFor(() => { expect(p).toHaveTextContent("نام تازه"); });
    await userEvent.click(within(p).getByTestId("location-retire"));
    await userEvent.click(await screen.findByTestId("retire-submit"));
    await waitFor(() => { expect(within(p).queryByTestId("location-rename")).toBeNull(); });
    expect(writes(calls).map((c) => c.body)).toEqual([{ code: "SYN-FG-1", name_fa: "محل ساختگی", kind: "STORAGE" }, { name_fa: "نام تازه" }, { status: "RETIRED" }]);
  });
});

// ------------------------------------------------------------------------------------------- part B
const row = (more: Partial<FgStockRow> = {}): FgStockRow => ({ serial_id: uid("5e", 1), serial_number: "900001", qc_release_id: uid("4e", 1), return_id: null, actual_grade: "A", location_id: uid("10", 1), on_hand_qty: 10, picked_qty: 0, dispatchable_qty: 2, blocked_reasons: [], hidden_by_count: null, ...more });
const receipt = (i: number, more: Partial<FgReceipt> = {}): FgReceipt => ({ receipt_id: uid("7e", i), receipt_no: `FG-1300-${String(i)}`, qc_release_id: uid("4e", 1), batch_id: uid("ba", 1), serial_id: uid("5e", 1), serial_number: "900001", actual_grade: "A", released_qty: 10, counted_qty: 10, location_id: uid("10", 1), erp_document_ref: null, state: "RECEIVED", counted_by: OTHER, counted_at: NOW, erp_matched_by: null, row_version: 1, hidden_by_count: null, ...more });
const back = (more: Partial<DispatchReturn> = {}): DispatchReturn => ({ return_id: uid("9e", 1), return_no: "RT-1300-1", shipment_line_id: uid("52", 1), receipt_id: null, graded_release_id: null, serial_id: uid("5e", 1), serial_number: "900001", origin: "REFUSED", qty: 3, counted_qty: null, reason: "REFUSED_BY_CUSTOMER", state: "AUTHORIZED", authorized_by: ME, received_by: null, decided_parts: [], outcomes: [], row_version: 1, hidden_by_count: null, ...more });
const count = (more: Partial<FgCount> = {}): FgCount => ({ count_id: uid("c0", 1), count_no: "FC-1300-1", state: "OPEN", location_id: uid("10", 1), lines: [], uncounted_release_ids: null, started_by: OTHER, counted_by: [OTHER], decided_by: null, cancelled_by: null, cancelled_at: null, cancel_reason: null, row_version: 1, ...more });
const PLACES = { "GET /fg/locations": () => page([place(1), place(2), place(3, { kind: "QUARANTINE" }), place(4, { status: "RETIRED" })]) };
const goods = (i = 1) => ({ serial_id: uid("5e", i), serial_number: String(900000 + i), qc_release_id: uid("4e", i), actual_grade: "A" });
/** The goods that a counter found. */
async function pickGoods(d: HTMLElement, i = 1) {
  const select = await within(d).findByTestId("count-goods");
  const value = `${goods(i).serial_id} ${goods(i).qc_release_id}`;
  await waitFor(() => { expect([...select.querySelectorAll("option")].map((o) => o.value)).toContain(value); });
  await userEvent.selectOptions(select, value);
}
const summary26 = (more: object = {}) => json({ receivable_qty: 0, dispatchable_qty: 8, open_discrepancies: 0, receipts_today: 1, matched_receipts: 1, total_receipts: 1, as_of: NOW, hidden_by_count: null, ...more });
const refresh = () => { act(() => { window.dispatchEvent(new Event("visibilitychange")); }); };
const type = async (el: HTMLElement, text: string) => { await userEvent.clear(el); await userEvent.type(el, text); };

describe("pick and departure", () => {
  it("proposes free goods, sends a pick only when each line is exactly covered, and says why the server refused", async () => {
    const s = { now: ship(1, { state: "DOCUMENT_MATCHED" }) };
    const base = `/dispatch/shipments/${s.now.shipment_id}`;
    let turn = 0;
    const calls = serve(ALL, one(s, {
      ...PLACES,
      "GET /fg/stock": () => page([row(), row({ location_id: uid("10", 2), dispatchable_qty: 9 }), row({ qc_release_id: null, return_id: uid("9e", 1), actual_grade: null, dispatchable_qty: 0 })]),
      [`POST ${base}/pick`]: () => { turn += 1; if (turn === 1) return refusal(409, "STATE_TRANSITION_NOT_ALLOWED", "STOCK_NOT_AVAILABLE"); s.now = { ...s.now, state: "PICKED", row_version: 2 }; return json(s.now); },
    }));
    open(`#${base}`);
    await userEvent.click(await screen.findByTestId("shipment-pick"));
    const d = await screen.findByTestId("pick-dialog");
    const [a, b] = await within(d).findAllByTestId("pick-qty");
    expect([a, b].map((x) => (x as HTMLInputElement).value)).toEqual(["2", "1"]);
    expect(within(d).getAllByTestId("pick-place")).toHaveLength(2); // returned goods cannot be picked
    await type(b as HTMLElement, "2");
    expect(within(d).getByTestId("pick-submit")).toBeDisabled();
    expect(within(d).getByTestId("pick-total")).toHaveTextContent("۴ از ۳");
    await type(b as HTMLElement, "۱");
    await userEvent.click(within(d).getByTestId("pick-submit"));
    expect(await within(d).findByTestId("action-error")).toHaveTextContent("کالای آزاد در انبار نیست");
    await userEvent.click(within(d).getByTestId("pick-submit"));
    await waitFor(() => { expect(screen.queryByTestId("pick-dialog")).toBeNull(); });
    const [x, y] = writes(calls);
    expect(x?.body).toEqual({ lines: [{ shipment_line_id: uid("52", 1), picks: [{ qc_release_id: uid("4e", 1), location_id: uid("10", 1), qty: 2 }, { qc_release_id: uid("4e", 1), location_id: uid("10", 2), qty: 1 }] }] });
    expect(y?.key).not.toBe(x?.key);
    expect(await screen.findByTestId("shipment-depart")).toBeEnabled();
  });
  it("«now» is the time of the server and stays the same after a lost answer; another day needs a reason", async () => {
    const s = { now: ship(1, { state: "PICKED" }) };
    const base = `/dispatch/shipments/${s.now.shipment_id}`;
    const server = "2026-06-01T08:00:00Z"; // the clock of this PC is wrong
    let turn = 0;
    const calls = serve(ALL, one(s, {
      [`GET ${base}/eligibility`]: () => eligibility(s.now, [], { checked_at: server }),
      [`POST ${base}/dispatch`]: () => {
        turn += 1;
        if (turn === 1) return lost();
        if (turn === 2) return refusal(400, "VALIDATION_FAILED", "OUT_OF_RANGE", "left_at");
        s.now = { ...s.now, state: "DISPATCHED", dispatched_at: server, row_version: 2 };
        return json({ ...s.now, warnings: ["RAHKARAN_RECEIPT_MISSING"] });
      },
    }));
    open(`#${base}`);
    await screen.findByTestId("eligibility");
    await userEvent.click(screen.getByTestId("shipment-depart"));
    const d = await screen.findByTestId("depart-dialog");
    await userEvent.click(within(d).getByTestId("depart-submit"));
    await within(d).findByTestId("action-error");
    await userEvent.click(within(d).getByTestId("depart-submit"));
    await waitFor(() => { expect(within(d).getByTestId("action-error")).toHaveTextContent("بیرون از بازه"); });
    await userEvent.click(within(d).getByTestId("depart-other"));
    await userEvent.type(within(d).getByTestId("depart-date"), "1405/03/10");
    await userEvent.type(within(d).getByTestId("depart-time"), "۲۳:۱۵");
    expect(within(d).getByTestId("depart-submit")).toBeDisabled(); // yesterday, without a reason
    await userEvent.type(within(d).getByTestId("depart-late"), "شبکه قطع بود");
    await userEvent.click(within(d).getByTestId("depart-submit"));
    expect(await screen.findByTestId("departure-warning")).toHaveTextContent("شماره رسید راهکاران");
    const [a, b, c] = writes(calls);
    expect((a?.body as { left_at: string }).left_at).toMatch(/^2026-06-01T08:00:/);
    expect(b).toMatchObject({ body: a?.body, key: a?.key });
    expect(c?.key).not.toBe(a?.key);
    expect(c?.body).toEqual({ left_at: "2026-05-31T19:45:00Z", late_entry_reason: "شبکه قطع بود" });
  });
});

describe("delivery and returns", () => {
  const gone = (more: Partial<Shipment> = {}, line: Partial<Shipment["lines"][number]> = {}) => {
    const x = ship(1, { state: "DISPATCHED", dispatched_at: "2026-06-01T08:00:00Z", row_version: 5, ...more });
    return { ...x, lines: x.lines.map((l) => ({ ...l, qty: 7, actual_grades: ["A"], ...line })) };
  };
  it("a second result sends the totals so far; less than before is stopped here; a 412 loads the new totals", async () => {
    const s = { now: gone({ delivery: { received_on: "2026-06-02", document_revision_id: null, receiver_name_masked: "س*** ا***", corrected: false } }, { received_qty: 4 }) };
    const base = `/dispatch/shipments/${s.now.shipment_id}`;
    const calls = serve(ALL, one(s, {
      [`POST ${base}/confirm-customer-receipt`]: (c) => { if (c.ifMatch !== `"${String(s.now.row_version)}"`) return refusal(412, "VERSION_CONFLICT"); s.now = { ...gone({ state: "RETURN_PENDING", row_version: 7 }, { received_qty: 5, refused_qty: 2 }) }; return json(s.now); },
      "GET /dispatch/returns": () => page([back({ qty: 2 })]),
    }));
    open(`#${base}`);
    expect(await screen.findByTestId("shipment-receiver")).toHaveTextContent("س*** ا***");
    await userEvent.click(screen.getByTestId("shipment-receipt"));
    const d = await screen.findByTestId("receipt-dialog");
    expect(within(d).getByTestId("receipt-received")).toHaveValue("4");
    expect(within(d).getByTestId("receipt-left")).toHaveTextContent("هنوز در راه: ۳");
    await type(within(d).getByTestId("receipt-date"), "1405/03/13");
    expect(within(d).getByTestId("receipt-submit")).toBeDisabled(); // nothing new
    await type(within(d).getByTestId("receipt-received"), "1");
    expect(within(d).getByTestId("receipt-lower")).toBeInTheDocument();
    await type(within(d).getByTestId("receipt-received"), "5");
    await type(within(d).getByTestId("receipt-refused"), "3");
    expect(within(d).getByTestId("receipt-left")).toHaveTextContent("۱ عدد بیشتر");
    await type(within(d).getByTestId("receipt-refused"), "2");
    s.now = { ...s.now, row_version: 6 };
    await userEvent.click(within(d).getByTestId("receipt-submit"));
    await userEvent.click(await within(d).findByTestId("version-conflict-reload"));
    await userEvent.click(await within(d).findByTestId("receipt-reload"));
    await type(within(d).getByTestId("receipt-received"), "5");
    await type(within(d).getByTestId("receipt-refused"), "2");
    await userEvent.click(within(d).getByTestId("receipt-submit"));
    await waitFor(() => { expect(screen.queryByTestId("receipt-dialog")).toBeNull(); });
    const [a, b] = writes(calls);
    expect([a?.ifMatch, b?.ifMatch]).toEqual(['"5"', '"6"']);
    expect(b?.key).not.toBe(a?.key);
    expect(b?.body).toEqual({ received_on: "2026-06-03", lines: [{ shipment_line_id: uid("52", 1), received_qty: 5, refused_qty: 2, lost_qty: 0 }] });
    expect(await within(await screen.findByTestId("shipment-returns")).findByTestId("return-row")).toHaveTextContent("در انتظار شمارش");
  });
  it("a correction may lower the totals, needs a reason, and names its refusal", async () => {
    const s = { now: gone({ state: "CUSTOMER_RECEIVED", delivery: { received_on: "2026-06-02", document_revision_id: null, receiver_name_masked: null, corrected: false } }, { received_qty: 7 }) };
    const base = `/dispatch/shipments/${s.now.shipment_id}`;
    const calls = serve(ALL, one(s, { [`POST ${base}/correct-customer-receipt`]: () => refusal(409, "STATE_TRANSITION_NOT_ALLOWED", "RETURN_EXCEEDS_DELIVERED") }));
    open(`#${base}`);
    await userEvent.click(await screen.findByTestId("shipment-correct"));
    const d = await screen.findByTestId("receipt-dialog");
    await type(within(d).getByTestId("receipt-received"), "6");
    expect(within(d).getByTestId("receipt-submit")).toBeDisabled();
    await userEvent.type(within(d).getByTestId("receipt-reason"), "یکی کم بود");
    await userEvent.click(within(d).getByTestId("receipt-submit"));
    expect(await within(d).findByTestId("action-error")).toHaveTextContent("از آنچه می‌تواند برگردد بیشتر است");
    expect(writes(calls)[0]?.body).toMatchObject({ reason: "یکی کم بود", received_on: "2026-06-02", lines: [{ received_qty: 6 }] });
  });
  it("a return is counted into quarantine, waits for QC, and closes with exactly the decided parts", async () => {
    const r = { now: back() };
    const base = `/dispatch/returns/${r.now.return_id}`;
    const calls = serve(ALL, {
      ...PLACES,
      "GET /dispatch/returns": () => page([r.now]),
      [`GET ${base}`]: () => json(r.now),
      [`POST ${base}/receive`]: () => { r.now = back({ state: "RECEIVED_IN_QUARANTINE", counted_qty: 3, row_version: 2 }); return json(r.now); },
      [`POST ${base}/close`]: () => { r.now = { ...r.now, state: "CLOSED", row_version: 3, decided_parts: [], outcomes: [{ disposition: "SCRAP", qty: 1, new_qc_release_id: null, to_location_id: null }] }; return json(r.now); },
    });
    open();
    await userEvent.click(await screen.findByTestId("return-open"));
    const d = await screen.findByTestId("return-dialog");
    await waitFor(() => { expect(within(within(d).getByTestId("receive-place")).getAllByRole("option")).toHaveLength(2); }); // only the active quarantine
    await userEvent.selectOptions(within(d).getByTestId("receive-place"), uid("10", 3));
    await type(within(d).getByTestId("receive-qty"), "۳");
    await userEvent.click(within(d).getByTestId("receive-submit"));
    expect(await within(d).findByTestId("return-waits-qc")).toBeInTheDocument();
    expect(within(d).queryByTestId("return-close")).toBeNull();
    r.now = { ...r.now, decided_parts: [{ disposition: "RELEASED", qty: 2, new_qc_release_id: uid("4e", 7) }, { disposition: "SCRAP", qty: 1, new_qc_release_id: null }] };
    act(() => { window.dispatchEvent(new Event("visibilitychange")); });
    expect(await within(d).findAllByTestId("close-part")).toHaveLength(2);
    expect(within(d).getByTestId("return-state")).toHaveTextContent("QC تصمیم گرفت");
    await userEvent.click(within(d).getByTestId("close-split"));
    const [q1, q2] = within(d).getAllByTestId("close-qty");
    const [p1, p2] = within(d).getAllByTestId("close-place");
    await userEvent.selectOptions(p1 as HTMLElement, uid("10", 1));
    await userEvent.selectOptions(p2 as HTMLElement, uid("10", 2));
    await type(q2 as HTMLElement, "1");
    expect(within(d).getByTestId("close-submit")).toBeDisabled(); // 2 + 1 is not what QC decided
    await type(q1 as HTMLElement, "1");
    await userEvent.click(within(d).getByTestId("close-submit"));
    expect(await within(d).findByTestId("return-outcomes")).toHaveTextContent("ضایعات: ۱");
    const part = { disposition: "RELEASED", qty: 1, new_qc_release_id: uid("4e", 7) };
    expect(writes(calls).map((c) => c.body)).toEqual([{ counted_qty: 3, location_id: uid("10", 3) }, { outcomes: [{ ...part, to_location_id: uid("10", 1) }, { ...part, to_location_id: uid("10", 2) }, { disposition: "SCRAP", qty: 1, new_qc_release_id: null, to_location_id: null }] }]);
  });
  it("the history of a serial: why it closed and opened, and no manual command", async () => {
    serve(ALL, {
      "GET /dispatch/commitments": () => page([commit(1)]),
      [`GET /dispatch/serials/${uid("5e", 1)}/closeout`]: () => json({ serial_id: uid("5e", 1), serial_number: "900001", serial_status: "PARTIALLY_DELIVERED", quantities: { ordered_qty: 10, in_transit_qty: 0, delivered_qty: 9, net_shipped_qty: 9, outstanding_qty: 1 }, open_returns: 1, open_discrepancies: 0, history: [{ seq: 1, action: "CLOSE", cause: "DISPATCHED", net_shipped_qty: 10, triggered_by: ME, recorded_at: NOW }, { seq: 2, action: "REOPEN", cause: "GOODS_REFUSED", net_shipped_qty: 9, triggered_by: ME, recorded_at: NOW }] }),
    });
    open();
    await userEvent.click(await screen.findByTestId("commitment-history"));
    const d = await screen.findByTestId("closeout-dialog");
    expect(await within(d).findByTestId("closeout-state")).toHaveTextContent("باز است");
    expect(within(d).getByTestId("closeout-outstanding")).toHaveTextContent("۱");
    expect(within(d).getByTestId("closeout-history")).toHaveTextContent("مشتری بخشی را نپذیرفت");
    expect(within(d).queryByText("PARTIALLY_DELIVERED")).toBeNull();
  });
});

describe("page 26, the store", () => {
  const release = { qc_release_id: uid("4e", 1), batch_id: uid("ba", 1), serial_id: uid("5e", 1), serial_number: "900001", actual_grade: "A", released_qty: 10, received_qty: 0, receivable_qty: 10, release_state: "ACTIVE", hidden_by_count: null };
  it("without fg.stock.read: no access, no call and no menu entry", async () => {
    const calls = serve([PERM9.shipmentRead], {});
    open("#/fg/store");
    expect(await screen.findByTestId("state-forbidden")).toBeInTheDocument();
    expect(calls.filter((c) => c.path.startsWith("/fg/"))).toEqual([]);
    expect(screen.queryByTestId("nav-fg-store")).toBeNull();
  });
  it("figures that did not arrive are «—», the ring has no share without receipts, and missing alerts are said", async () => {
    let answer: Handler = () => refusal(500, "INTERNAL_ERROR");
    serve(ALL, { "GET /fg/summary": (c) => answer(c) });
    const { unmount } = open("#/fg/store");
    await waitFor(() => { expect(screen.getByTestId("kpi-receivable_qty")).toHaveTextContent("—"); });
    expect(screen.getByTestId("ring")).toHaveAccessibleName("درصد تطبیق معلوم نیست");
    expect(screen.getByTestId("alerts-failed")).toHaveTextContent("به معنی نبود مشکل نگیرید");
    expect(screen.queryByTestId("alerts-none")).toBeNull();
    unmount();
    answer = () => json({ receivable_qty: 0, dispatchable_qty: 8, open_discrepancies: 0, receipts_today: 1, matched_receipts: 2, total_receipts: 3, as_of: NOW, hidden_by_count: null });
    open("#/fg/store");
    await waitFor(() => { expect(screen.getByTestId("ring")).toHaveTextContent("۶۶٪"); });
    expect(screen.getByTestId("alert-unmatched")).toHaveTextContent("۱ رسید");
    expect(document.body).not.toHaveTextContent("افزودن نمونه");
  });
  it("a receipt: held goods cannot be chosen, a short final count is announced, more than released is refused", async () => {
    let turn = 0;
    const calls = serve(ALL, {
      ...PLACES,
      "GET /fg/receivable-releases": () => page([release, { ...release, qc_release_id: uid("4e", 2), release_state: "ON_HOLD", receivable_qty: 0 }]),
      "POST /fg/receipts": () => { turn += 1; return turn === 1 ? refusal(409, "STATE_TRANSITION_NOT_ALLOWED", "RECEIPT_EXCEEDS_RELEASE") : json(receipt(1), 201); },
    });
    open("#/fg/store");
    await userEvent.click(await screen.findByTestId("receive-new"));
    const d = await screen.findByTestId("receive-dialog");
    const select = await within(d).findByTestId("receive-release");
    expect(within(select).getByRole("option", { name: /توقف کیفی/ })).toBeDisabled();
    await userEvent.selectOptions(select, uid("4e", 1));
    expect(within(d).getByTestId("receive-qty")).toHaveValue(""); // counted by the person, never suggested
    expect(within(within(d).getByTestId("receive-place")).getAllByRole("option")).toHaveLength(3); // two active storages
    await userEvent.selectOptions(within(d).getByTestId("receive-place"), uid("10", 1));
    await type(within(d).getByTestId("receive-qty"), "11");
    expect(within(d).getByTestId("receive-over")).toBeInTheDocument();
    await userEvent.click(within(d).getByTestId("receive-submit"));
    expect(await within(d).findByTestId("action-error")).toHaveTextContent("از آنچه QC آزاد کرده");
    await type(within(d).getByTestId("receive-qty"), "9");
    await userEvent.click(within(d).getByTestId("receive-final"));
    expect(within(d).getByTestId("receive-short")).toHaveTextContent("یک مغایرت باز می‌شود");
    await userEvent.click(within(d).getByTestId("receive-submit"));
    await waitFor(() => { expect(screen.queryByTestId("receive-dialog")).toBeNull(); });
    const [a, b] = writes(calls);
    expect(b?.body).toEqual({ qc_release_id: uid("4e", 1), counted_qty: 9, location_id: uid("10", 1), final_count: true });
    expect(b?.key).not.toBe(a?.key);
  });
  it("Rahkaran number and send back use the version of the receipt", async () => {
    const r = { now: receipt(1) };
    const base = `/fg/receipts/${r.now.receipt_id}`;
    const calls = serve(ALL, {
      ...PLACES,
      "GET /fg/receipts": () => page([r.now]),
      [`GET ${base}`]: () => json(r.now),
      [`POST ${base}/match-document`]: () => { r.now = receipt(1, { state: "ERP_MATCHED", erp_document_ref: "SYN-R1", row_version: 2 }); return json(r.now); },
      [`POST ${base}/return`]: () => { r.now = { ...r.now, state: "RETURNED", row_version: 3 }; return json(back({ origin: "RECEIPT_ENTRY_ERROR", receipt_id: r.now.receipt_id, shipment_line_id: null })); },
    });
    open("#/fg/store");
    await userEvent.click(await screen.findByTestId("receipt-open"));
    const d = await screen.findByTestId("receipt-detail");
    await userEvent.type(await within(d).findByTestId("receipt-ref-input"), "SYN-R1");
    await userEvent.click(within(d).getByTestId("receipt-match"));
    await waitFor(() => { expect(within(d).getByTestId("receipt-ref")).toHaveTextContent("SYN-R1"); });
    await userEvent.click(within(d).getByTestId("receipt-back"));
    const why = await screen.findByTestId("receipt-back-dialog");
    await userEvent.type(within(why).getByTestId("reason-input"), "بچ اشتباه بود");
    await userEvent.click(within(why).getByTestId("reason-submit"));
    expect(await screen.findByTestId("receipt-returned")).toHaveTextContent("RT-1300-1");
    expect(writes(calls).map((c) => c.ifMatch)).toEqual(['"1"', '"2"']);
  });
  it("a blind count shows no book quantity while it is open, and says so to a counter afterwards", async () => {
    const line = { line_id: uid("cc", 1), serial_id: uid("5e", 1), serial_number: "900001", qc_release_id: uid("4e", 1), location_id: uid("10", 1), counted_qty: 4, expected_qty: null as number | null, hidden_by_count: null };
    const c = { now: count() };
    const base = `/fg/counts/${c.now.count_id}`;
    const calls = serve(ALL, {
      ...PLACES,
      "GET /fg/stock": () => page([row({ on_hand_qty: 5 })]),
      "GET /fg/counts": () => page([c.now]),
      [`GET ${base}/goods`]: () => page([goods()]),
      [`GET ${base}`]: () => json(c.now),
      [`POST ${base}/lines`]: () => { c.now = count({ lines: [line], row_version: 2 }); return json(c.now); },
      [`POST ${base}/submit`]: () => { c.now = count({ state: "SUBMITTED", lines: [line], uncounted_release_ids: [uid("4e", 5)], row_version: 3 }); return json(c.now); },
      [`POST ${base}/approve`]: () => refusal(403, "SELF_APPROVAL_FORBIDDEN", "APPROVER_IS_MAKER"),
    });
    open("#/fg/store");
    await userEvent.click(await screen.findByTestId("tab-counts"));
    await userEvent.click(await screen.findByTestId("count-open"));
    const d = await screen.findByTestId("count-dialog");
    await pickGoods(d);
    expect(within(d).getByTestId("count-goods").textContent).not.toMatch(/5|10|۵|۱۰/); // the choice of goods must not tell a quantity
    await type(within(d).getByTestId("count-qty"), "۴");
    await userEvent.click(within(d).getByTestId("count-add"));
    expect(await within(d).findByTestId("count-line")).toHaveTextContent("۴");
    expect(within(d).queryByTestId("count-expected")).toBeNull();
    await userEvent.click(within(d).getByTestId("count-submit"));
    expect(await within(d).findByTestId("count-expected")).toHaveTextContent("به شمارنده نشان داده نمی‌شود");
    expect(within(d).getByTestId("count-diff")).toHaveTextContent("—");
    expect(within(d).getByTestId("count-uncounted")).toHaveTextContent("شمرده نشده‌اند");
    await userEvent.click(within(d).getByTestId("count-approve"));
    expect(await within(d).findByTestId("action-error")).toHaveTextContent("شما در این شمارش شرکت داشته‌اید");
    c.now = { ...c.now, lines: [{ ...line, expected_qty: 5 }] };
    act(() => { window.dispatchEvent(new Event("visibilitychange")); });
    await waitFor(() => { expect(within(d).getByTestId("count-diff")).toHaveTextContent("۱ کسری"); });
    expect(within(d).getByTestId("count-approve")).toBeDisabled(); // a difference needs a reason
    expect(writes(calls)[0]?.body).toEqual({ serial_id: uid("5e", 1), qc_release_id: uid("4e", 1), counted_qty: 4 });
  });
  it("09.7d: only who started a count cancels it, only before the first line and with a reason; it stays readable", async () => {
    const line = { line_id: uid("cc", 1), serial_id: uid("5e", 1), serial_number: "900001", qc_release_id: uid("4e", 1), location_id: uid("10", 1), counted_qty: 4, expected_qty: null, hidden_by_count: null };
    const c = { now: count({ counted_by: [] }) };
    const base = `/fg/counts/${c.now.count_id}`;
    let turn = 0;
    const calls = serve(ALL, {
      ...PLACES,
      "GET /fg/counts": (x) => page(x.query.get("state") === null || x.query.get("state") === c.now.state ? [c.now] : []),
      [`GET ${base}`]: () => json(c.now),
      [`GET ${base}/goods`]: () => page([goods()]),
      [`POST ${base}/cancel`]: () => {
        turn += 1;
        if (turn === 1) return refusal(409, "STATE_TRANSITION_NOT_ALLOWED", "STATE_NOT_ALLOWED", "count_id");
        c.now = count({ state: "CANCELLED", started_by: ME, counted_by: [], cancelled_by: ME, cancelled_at: NOW, cancel_reason: "محل اشتباه بود", row_version: 2 });
        return json(c.now);
      },
    });
    open("#/fg/store");
    await userEvent.click(await screen.findByTestId("tab-counts"));
    await userEvent.click(await screen.findByTestId("count-open"));
    const d = await screen.findByTestId("count-dialog");
    await within(d).findByTestId("count-empty");
    expect(within(d).queryByTestId("count-cancel")).toBeNull(); // somebody else started it
    c.now = count({ started_by: ME, lines: [line] });
    refresh();
    await within(d).findByTestId("count-line");
    expect(within(d).queryByTestId("count-cancel")).toBeNull(); // it has a line
    c.now = count({ started_by: ME, counted_by: [] });
    refresh();
    await userEvent.click(await within(d).findByTestId("count-cancel"));
    expect(within(d).getByTestId("count-cancel-submit")).toBeDisabled();
    await type(within(d).getByTestId("count-cancel-reason"), "محل اشتباه بود");
    await userEvent.click(within(d).getByTestId("count-cancel-submit"));
    await within(d).findByTestId("action-error"); // what he wrote is kept
    await userEvent.click(within(d).getByTestId("count-cancel-submit"));
    expect(await within(d).findByTestId("count-cancelled")).toHaveTextContent("محل اشتباه بود");
    expect(within(d).getByTestId("count-state")).toHaveTextContent("لغو شد");
    for (const id of ["count-cancel", "count-submit", "count-waits", "count-decide", "count-empty"]) expect(within(d).queryByTestId(id)).toBeNull();
    expect(writes(calls).map((x) => [x.path, x.body, x.ifMatch])).toEqual([1, 2].map(() => [`${base}/cancel`, { reason: "محل اشتباه بود" }, '"1"']));
    await userEvent.click(within(d).getByTestId("count-close"));
    expect(screen.getByTestId("count-row")).toHaveTextContent("لغو شد");
    expect(screen.queryByTestId("alert-count")).toBeNull(); // nobody has to decide it
  });
  it("09.7b page 26: while he counts the place its quantities are «پنهان», with the reason, and never 0 or an empty cell", async () => {
    const of = { hidden_by_count: "FC-1300-7" };
    const none = { on_hand_qty: null, picked_qty: null, dispatchable_qty: null, ...of };
    const text = "در حال شمارش؛ موجودی تا پایان شمارش پنهان است";
    const calls = serve(ALL, {
      ...PLACES,
      "GET /fg/summary": () => summary26({ receivable_qty: null, dispatchable_qty: null, ...of }),
      "GET /fg/receipts": () => page([receipt(1, { released_qty: null, counted_qty: null, ...of })]),
      "GET /fg/stock": () => page([row(none), row({ location_id: uid("10", 2), dispatchable_qty: null, ...of }), row({ qc_release_id: uid("4e", 9) })]),
      "GET /fg/receivable-releases": () => page([{ qc_release_id: uid("4e", 1), batch_id: uid("ba", 1), serial_id: uid("5e", 1), serial_number: "900001", actual_grade: "A", released_qty: null, received_qty: null, receivable_qty: null, release_state: "ACTIVE", ...of }]),
      "GET /fg/discrepancies": () => page([{ discrepancy_id: uid("dc", 1), qc_release_id: uid("4e", 1), serial_id: uid("5e", 1), serial_number: "900001", released_qty: null, counted_qty: null, state: "OPEN", resolution: null, reason: null, resolved_by: null, row_version: 1, ...of }]),
      "POST /fg/stock-moves": () => json({ transaction_id: uid("77", 1), entries: [] }, 201),
      "POST /fg/receipts": () => json(receipt(2, { counted_qty: null, released_qty: null, ...of }), 201),
    });
    open("#/fg/store");
    for (const k of ["receivable_qty", "dispatchable_qty"]) await waitFor(() => { expect(screen.getByTestId(`kpi-${k}`)).toHaveTextContent("پنهان"); });
    await waitFor(() => { expect(screen.getByTestId("flow")).toHaveTextContent("پنهان (در حال شمارش)"); });
    expect(await screen.findByTestId("alert-discrepancy")).toHaveTextContent("اختلاف بین QC و انبار");
    const receipts = screen.getByTestId("receipts-panel");
    expect(within(receipts).getByTestId("hidden-by-count")).toHaveTextContent(text);
    const [here, far, other] = await screen.findAllByTestId("stock-row");
    if (!here || !far || !other) throw new Error("three rows");
    expect(within(here).getAllByTestId("qty-hidden")).toHaveLength(3);
    expect(within(far).getAllByTestId("qty-hidden")).toHaveLength(1);
    expect(within(other).queryByTestId("qty-hidden")).toBeNull();
    for (const note of screen.getAllByTestId("hidden-by-count")) expect(note).toHaveTextContent("FC-1300-7");
    // he can still move, without the limit
    await userEvent.click(within(here).getByTestId("stock-move"));
    const m = await screen.findByTestId("move-dialog");
    expect(m).toHaveTextContent(text);
    await type(within(m).getByTestId("move-qty"), "2");
    await userEvent.selectOptions(within(m).getByTestId("move-to"), uid("10", 2));
    await userEvent.type(within(m).getByTestId("move-reason"), "SYN جابه‌جایی");
    await userEvent.click(within(m).getByTestId("move-submit"));
    await waitFor(() => { expect(screen.queryByTestId("move-dialog")).toBeNull(); });
    // and receive
    await userEvent.click(screen.getByTestId("tab-receivable"));
    await userEvent.click(await screen.findByTestId("receivable-receive"));
    const r = await screen.findByTestId("receive-dialog");
    await waitFor(() => { expect(r).toHaveTextContent(text); });
    await type(within(r).getByTestId("receive-qty"), "3");
    expect(within(r).queryByTestId("receive-short-hidden")).toBeNull();
    await userEvent.click(within(r).getByTestId("receive-final"));
    expect(within(r).getByTestId("receive-short-hidden")).toHaveTextContent("یک مغایرت باز می‌شود"); // REV-1963
    expect(within(r).getByTestId("receive-short-hidden").textContent).not.toMatch(/[\d۰-۹]/);
    await userEvent.click(within(r).getByTestId("receive-final"));
    expect(within(r).queryByTestId("receive-short")).toBeNull();
    expect(within(r).queryByTestId("receive-over")).toBeNull();
    await userEvent.selectOptions(within(r).getByTestId("receive-place"), uid("10", 1));
    await userEvent.click(within(r).getByTestId("receive-submit"));
    await waitFor(() => { expect(screen.queryByTestId("receive-dialog")).toBeNull(); });
    await userEvent.click(screen.getByTestId("tab-discrepancies"));
    expect(within(await screen.findByTestId("discrepancy-row")).getAllByTestId("qty-hidden")).toHaveLength(3);
    expect(writes(calls).map((c) => (c.body as { qty?: number; counted_qty?: number }).qty ?? (c.body as { counted_qty: number }).counted_qty)).toEqual([2, 3]);
  });
  it("09.7b page 27: a pick without the free quantity is typed by hand; a closed return whose good part lies there is «پنهان»", async () => {
    const of = { hidden_by_count: "FC-1300-7" };
    const s = ship(1, { state: "DOCUMENT_MATCHED" });
    const r = back({ state: "CLOSED", qty: null, counted_qty: null, outcomes: [{ disposition: "RELEASED", qty: null, new_qc_release_id: uid("4e", 7), to_location_id: uid("10", 1) }], ...of });
    const calls = serve(ALL, {
      ...PLACES,
      "GET /dispatch/shipments": () => page([s]),
      [`GET /dispatch/shipments/${s.shipment_id}`]: () => json(s),
      [`POST /dispatch/shipments/${s.shipment_id}/pick`]: () => json({ ...s, state: "PICKED", row_version: 2 }),
      "GET /dispatch/commitments": () => page([commit(1, { dispatchable_qty: null, ...of })]),
      "GET /dispatch/returns": () => page([r]),
      [`GET /dispatch/returns/${r.return_id}`]: () => json(r),
      "GET /fg/stock": () => page([row({ on_hand_qty: null, picked_qty: null, dispatchable_qty: null, ...of })]),
    });
    open("#/dispatch/shipments");
    expect(within(await screen.findByTestId("open-commitment")).getByTestId("qty-hidden")).toHaveTextContent("پنهان");
    const line = await screen.findByTestId("return-row");
    expect(within(line).getAllByTestId("qty-hidden")).toHaveLength(2);
    await userEvent.click(within(line).getByTestId("return-open"));
    const d = await screen.findByTestId("return-dialog");
    expect(within(await within(d).findByTestId("return-outcomes")).getByTestId("qty-hidden")).toBeInTheDocument();
    expect(within(d).getByTestId("hidden-by-count")).toHaveTextContent("FC-1300-7");
    await userEvent.click(within(d).getByTestId("return-dialog-close"));
    await userEvent.click((await screen.findAllByTestId("shipment-open"))[0] as HTMLElement);
    await userEvent.click(await screen.findByTestId("shipment-pick"));
    const p = await screen.findByTestId("pick-dialog");
    expect(await within(p).findByTestId("hidden-by-count")).toHaveTextContent("در حال شمارش؛ موجودی تا پایان شمارش پنهان است");
    expect(within(p).getByTestId("pick-qty")).toHaveValue("");
    await type(within(p).getByTestId("pick-qty"), "3");
    await userEvent.click(within(p).getByTestId("pick-submit"));
    await waitFor(() => { expect(writes(calls)).toHaveLength(1); });
    expect(writes(calls)[0]?.body).toMatchObject({ lines: [{ picks: [{ qty: 3 }] }] });
  });
  it("reading alone: no write is offered", async () => {
    serve([PERM9.stockRead], { "GET /fg/stock": () => page([row({ blocked_reasons: ["QC_HOLD_ACTIVE"] })]) });
    open("#/fg/store");
    expect(await screen.findByTestId("receive-new-denied")).toBeDisabled();
    expect(await screen.findByTestId("stock-row")).toHaveTextContent("کالا در توقف کیفی است");
    for (const id of ["stock-move", "stock-grade", "issue-open"]) expect(screen.queryByTestId(id)).toBeNull();
  });
});

describe("after the review of 09.5 part B", () => {
  const PH = "/dispatch/shipments";
  const gone = (more: Partial<Shipment> = {}, line: Partial<Shipment["lines"][number]> = {}) => {
    const x = ship(1, { state: "DISPATCHED", dispatched_at: "2026-06-01T08:00:00Z", row_version: 5, ...more });
    return { ...x, lines: x.lines.map((l) => ({ ...l, qty: 7, actual_grades: ["A"], ...line })) };
  };
  it("REV-1921 page 26: a figure whose re-read failed is «—» in the cards, the ring and the flow", async () => {
    let fail = false;
    serve(ALL, {
      "GET /fg/summary": () => (fail ? refusal(500, "INTERNAL_ERROR") : summary26()),
      "GET /fg/receipts": () => (fail ? lost() : page([receipt(1)])),
      "GET /fg/stock": () => (fail ? lost() : page([row()])),
      "POST /fg/locations": () => { fail = true; return json(place(9), 201); },
    });
    open("#/fg/store");
    await waitFor(() => { expect(screen.getByTestId("kpi-dispatchable_qty")).toHaveTextContent("۸"); });
    await waitFor(() => { expect(screen.getByTestId("flow")).toHaveTextContent("موجود است"); });
    expect(screen.getByTestId("ring")).toHaveTextContent("۱۰۰٪");
    expect(screen.queryByTestId("state-stale")).toBeNull();
    await userEvent.click(screen.getByTestId("tab-locations"));
    await userEvent.click(await screen.findByTestId("location-new"));
    await userEvent.type(await screen.findByTestId("location-code"), "SYN-FG-9");
    await userEvent.type(screen.getByTestId("location-name"), "محل ساختگی");
    await userEvent.click(screen.getByTestId("location-submit"));
    await waitFor(() => { expect(screen.getByTestId("kpi-dispatchable_qty")).toHaveTextContent("—"); });
    expect(screen.getByTestId("kpi-dispatchable_qty")).not.toHaveTextContent("۸");
    expect(screen.getByTestId("ring")).toHaveTextContent("—");
    await waitFor(() => { expect(screen.getByTestId("flow")).toHaveTextContent("نامعلوم"); });
    expect(within(screen.getByTestId("flow")).getByTestId("state-stale")).toBeInTheDocument(); // the receipt itself is old too
  });
  it("REV-1921 page 27: the same for the cards, the flow, the check before the departure and the open work", async () => {
    let fail = false;
    const s = { now: ship(1, { state: "DOCUMENT_MATCHED" }) };
    const or = (h: Handler): Handler => (c) => (fail ? lost() : h(c));
    serve(ALL, one(s, {
      "GET /dispatch/summary": or(() => json({ open_shipments: 4, complete_shipments: 0, partial_shipments: 2, quality_blocked_shipments: 0, as_of: NOW })),
      "GET /dispatch/shipments": or(() => page([s.now])),
      [`GET ${PH}/${s.now.shipment_id}/eligibility`]: or(() => eligibility(s.now)),
      [`GET /dispatch/serials/${uid("5e", 1)}/closeout`]: or(() => json({ serial_id: uid("5e", 1), serial_number: "900001", serial_status: "X", quantities: commit(1).quantities, open_returns: 0, open_discrepancies: 0, history: [] })),
    }));
    open();
    await waitFor(() => { expect(screen.getByTestId("kpi-open_shipments")).toHaveTextContent("۴"); });
    await waitFor(() => { expect(screen.getByTestId("precheck-outstanding")).toHaveTextContent("۱۰"); });
    await waitFor(() => { expect(screen.getByTestId("flow")).toHaveTextContent("موجود است"); });
    fail = true;
    refresh();
    await waitFor(() => { expect(screen.getByTestId("kpi-open_shipments")).toHaveTextContent("—"); });
    await waitFor(() => { expect(screen.getByTestId("precheck-outstanding")).toHaveTextContent("نامعلوم"); });
    expect(within(screen.getByTestId("precheck-conditions")).getAllByRole("listitem").every((x) => x.dataset.state === "unknown")).toBe(true);
    expect(screen.getByTestId("flow")).not.toHaveTextContent("موجود است");
    for (const id of ["flow", "precheck", "tasks"]) expect(within(screen.getByTestId(id)).getByTestId("state-stale")).toBeInTheDocument();
  });
  it("REV-1921: figures that nobody has read again for a long time are marked, not hidden", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      serve(ALL, { "GET /fg/summary": () => summary26() });
      open("#/fg/store");
      await waitFor(() => { expect(screen.getByTestId("kpi-dispatchable_qty")).toHaveTextContent("۸"); });
      expect(within(screen.getByTestId("matching")).queryByTestId("state-stale")).toBeNull();
      act(() => { vi.advanceTimersByTime(130_000); });
      expect(within(screen.getByTestId("matching")).getByTestId("state-stale")).toHaveTextContent("به‌روزرسانی انجام نشده");
      expect(screen.getByTestId("kpi-dispatchable_qty")).toHaveTextContent("۸");
    } finally { vi.useRealTimers(); }
  });
  it("REV-1922: a waiting count behind ten newer ones is found; a cut answer never says «no alert»", async () => {
    let ignored = false; // a server that does not know the filter
    const newer = Array.from({ length: 10 }, (_, i) => count({ count_id: uid("c0", i + 1), state: "APPROVED" }));
    const calls = serve(ALL, { "GET /fg/summary": () => summary26(), "GET /fg/counts": (c) => (!ignored && c.query.get("state") === "SUBMITTED" ? page([count({ count_id: uid("c0", 11), state: "SUBMITTED" })]) : page(newer, "next")) });
    const { unmount } = open("#/fg/store");
    expect(await screen.findByTestId("alert-count")).toHaveTextContent("۱ شمارش در انتظار تأیید است.");
    expect(screen.queryByTestId("alerts-none")).toBeNull();
    expect(calls.filter((c) => c.path === "/fg/counts").map((c) => c.query.get("state"))).toEqual(["SUBMITTED"]);
    unmount();
    ignored = true;
    open("#/fg/store");
    expect(await screen.findByTestId("alerts-cut")).toHaveTextContent("فقط ۱۰ شمارش تازه‌تر");
    expect(screen.queryByTestId("alerts-none")).toBeNull();
  });
  it("REV-1926: with three open alerts the third is named too", async () => {
    serve(ALL, {
      "GET /fg/summary": () => summary26({ open_discrepancies: 1, matched_receipts: 2, total_receipts: 5 }),
      "GET /fg/discrepancies": () => page([{ discrepancy_id: uid("dc", 1), qc_release_id: uid("4e", 1), serial_id: uid("5e", 1), serial_number: "900001", released_qty: 10, counted_qty: 9, state: "OPEN", resolution: null, reason: null, resolved_by: null, row_version: 1, hidden_by_count: null }]),
      "GET /fg/counts": () => page([count({ state: "SUBMITTED" })]),
    });
    open("#/fg/store");
    await waitFor(() => { expect(screen.getByTestId("alert-unmatched")).toHaveTextContent("و ۱ مورد دیگر: ۳ رسید هنوز شماره راهکاران ندارد."); });
    expect(screen.getByTestId("alert-discrepancy")).toBeInTheDocument();
    expect(screen.getByTestId("alert-count")).toBeInTheDocument();
  });
  it.each([["receipt", "confirm"], ["correct", "correct"]])("REV-1923: the %s form says that the recorded name and proof do not stay by themselves", async (button, verb) => {
    const s = { now: gone({ delivery: { received_on: "2026-06-02", document_revision_id: uid("f1", 1), receiver_name_masked: "گ*** س***", corrected: false } }, { received_qty: 4 }) };
    const base = `${PH}/${s.now.shipment_id}`;
    const calls = serve(ALL.filter((p) => p !== PERM9.fileRead), one(s, { [`POST ${base}/${verb}-customer-receipt`]: () => json(s.now) }));
    open(`#${base}`);
    await userEvent.click(await screen.findByTestId(`shipment-${button}`));
    const d = await screen.findByTestId("receipt-dialog");
    expect(within(d).getByTestId("receipt-name-lost")).toHaveTextContent("گ*** س***");
    expect(within(d).getByTestId("receipt-name-lost")).toHaveTextContent("بدون نام گیرنده ثبت می‌شود");
    expect(within(d).getByTestId("receipt-proof-lost")).toBeInTheDocument(); // without the right to read documents it starts unticked
    await userEvent.click(within(d).getByTestId("receipt-keep-proof"));
    expect(within(d).queryByTestId("receipt-proof-lost")).toBeNull();
    await userEvent.type(within(d).getByTestId("receipt-name"), "گیرنده ساختگی");
    expect(within(d).queryByTestId("receipt-name-lost")).toBeNull();
    await type(within(d).getByTestId("receipt-received"), "5");
    await type(within(d).getByTestId("receipt-date"), "1405/03/13");
    if (button === "correct") await userEvent.type(within(d).getByTestId("receipt-reason"), "دلیل ساختگی");
    await userEvent.click(within(d).getByTestId("receipt-submit"));
    await waitFor(() => { expect(writes(calls)).toHaveLength(1); });
    expect(writes(calls)[0]?.body).toMatchObject({ receiver_name: "گیرنده ساختگی", proof_document_revision_id: uid("f1", 1) });
  });
  it("REV-1924: while a count is open nothing with a quantity of the books is read; goods that are not listed are found by their number", async () => {
    const c = { now: count() };
    const base = `/fg/counts/${c.now.count_id}`;
    const calls = serve([...ALL, "identity.serial.read"], {
      ...PLACES,
      "GET /fg/stock": () => page([row({ on_hand_qty: 5 })]),
      "GET /fg/counts": () => page([c.now]),
      "GET /fg/receipts": () => page([receipt(1)]),
      [`GET ${base}`]: () => json(c.now),
      [`GET ${base}/goods`]: (x) => page(x.query.get("serial_number") === "900002" ? [goods(2)] : x.query.get("serial_number") === null ? [goods()] : []),
      [`POST ${base}/lines`]: () => { c.now = { ...c.now, row_version: c.now.row_version + 1 }; return json(c.now); },
    });
    open("#/fg/store");
    await userEvent.click(await screen.findByTestId("tab-counts"));
    const opener = await screen.findByTestId("count-open");
    await screen.findByTestId("receipts");
    const before = calls.length;
    await userEvent.click(opener);
    const d = await screen.findByTestId("count-dialog");
    await pickGoods(d);
    expect(within(d).getByTestId("count-goods").querySelectorAll("option")).toHaveLength(2);
    await type(within(d).getByTestId("count-qty"), "4");
    await userEvent.click(within(d).getByTestId("count-add"));
    await waitFor(() => { expect(within(d).getByTestId("count-qty")).toHaveValue(""); });
    await userEvent.click(within(d).getByText("کالای پیداشده در فهرست نیست؟"));
    await userEvent.type(within(d).getByTestId("count-number"), "۹۰۰۰۰۲");
    await userEvent.click(within(d).getByTestId("count-find"));
    await pickGoods(d, 2);
    await type(within(d).getByTestId("count-qty"), "1");
    await userEvent.click(within(d).getByTestId("count-add"));
    await pickGoods(d); // and back to the goods of the place
    refresh();
    await waitFor(() => { expect(calls.slice(before).filter((x) => x.path === base).length).toBeGreaterThan(1); });
    expect(writes(calls).map((x) => x.body)).toEqual([{ serial_id: uid("5e", 1), qc_release_id: uid("4e", 1), counted_qty: 4 }, { serial_id: uid("5e", 2), qc_release_id: uid("4e", 2), counted_qty: 1 }]);
    const read = calls.slice(before).map((x) => x.path);
    for (const p of ["/fg/stock", "/fg/receipts", "/fg/ledger-entries", "/fg/discrepancies", "/fg/summary"]) expect(read).not.toContain(p);
    await userEvent.click(within(d).getByTestId("count-close"));
    await waitFor(() => { expect(calls.slice(before).map((x) => x.path)).toContain("/fg/stock"); }); // the page reads again
    expect(calls.slice(before).map((x) => x.path)).toContain("/fg/receipts");
  });
  it("REV-1925: 5 (answer lost), 6, 5 again: the third is a new request; the note of a repeat stands in the dialog", async () => {
    const c = { now: count() };
    const base = `/fg/counts/${c.now.count_id}`;
    const stored = new Map<string, FgCount>();
    let lose = 1;
    const calls = serve(ALL, {
      ...PLACES,
      "GET /fg/counts": () => page([c.now]),
      [`GET ${base}/goods`]: () => page([goods()]),
      [`GET ${base}`]: () => json(c.now),
      [`POST ${base}/lines`]: (x) => {
        const old = stored.get(x.key ?? "");
        const n = (x.body as { counted_qty: number }).counted_qty;
        if (!old) {
          c.now = count({ row_version: c.now.row_version + 1, lines: [{ line_id: uid("cc", 1), serial_id: uid("5e", 1), serial_number: "900001", qc_release_id: uid("4e", 1), location_id: uid("10", 1), counted_qty: n, expected_qty: null, hidden_by_count: null }] });
          stored.set(x.key ?? "", c.now);
        }
        if (lose > 0) { lose -= 1; return lost(); }
        const r = json(old ?? c.now);
        if (old) r.headers.set("Idempotent-Replayed", "true");
        return r;
      },
    });
    open("#/fg/store");
    await userEvent.click(await screen.findByTestId("tab-counts"));
    await userEvent.click(await screen.findByTestId("count-open"));
    const d = await screen.findByTestId("count-dialog");
    const enter = async (n: string) => {
      if ((await within(d).findByTestId<HTMLSelectElement>("count-goods")).value === "") await pickGoods(d);
      await type(within(d).getByTestId("count-qty"), n);
      await userEvent.click(within(d).getByTestId("count-add"));
    };
    await enter("5");
    await within(d).findByTestId("action-error");
    await enter("6");
    await waitFor(() => { expect(within(d).getByTestId("count-line")).toHaveTextContent("۶"); });
    await waitFor(() => { expect(within(d).getByTestId("count-qty")).toHaveValue(""); });
    await enter("5");
    await waitFor(() => { expect(within(d).getByTestId("count-line")).toHaveTextContent("۵"); });
    expect(new Set(writes(calls).map((x) => x.key)).size).toBe(3);
    expect(within(d).queryByTestId("replayed")).toBeNull();
    // the unanswered request itself, sent again: same key, and the note is inside the dialog
    await waitFor(() => { expect(within(d).getByTestId("count-qty")).toHaveValue(""); });
    lose = 1;
    await enter("7");
    await within(d).findByTestId("action-error");
    await userEvent.click(within(d).getByTestId("count-add"));
    expect(await within(d).findByTestId("replayed")).toHaveTextContent("چیز تازه‌ای ثبت نشد");
    expect(writes(calls).at(-1)?.key).toBe(writes(calls).at(-2)?.key);
  });
  it("REV-1927: without the time of the server there is no «now»; the clock of the PC is not used", async () => {
    let fail = true;
    const s = { now: ship(1, { state: "PICKED" }) };
    const base = `${PH}/${s.now.shipment_id}`;
    const calls = serve(ALL, one(s, {
      [`GET ${base}/eligibility`]: () => (fail ? refusal(500, "INTERNAL_ERROR") : eligibility(s.now, [], { checked_at: "2026-06-01T08:00:00Z" })),
      [`POST ${base}/dispatch`]: () => json({ ...s.now, state: "DISPATCHED", dispatched_at: "2026-06-01T08:00:00Z", row_version: 2 }),
    }));
    open(`#${base}`);
    await userEvent.click(await screen.findByTestId("shipment-depart"));
    const d = await screen.findByTestId("depart-dialog");
    await waitFor(() => { expect(within(d).getByTestId("depart-clock")).toHaveTextContent("زمان سرور دریافت نشد"); });
    expect(within(d).getByTestId("depart-now")).toBeDisabled();
    expect(within(d).getByTestId("depart-submit")).toBeDisabled();
    await userEvent.click(within(d).getByTestId("depart-other"));
    await userEvent.type(within(d).getByTestId("depart-date"), "1405/03/11");
    await userEvent.type(within(d).getByTestId("depart-time"), "11:00");
    expect(within(d).getByTestId("depart-late")).toHaveValue(""); // offered; the server knows whether it is needed
    expect(within(d).getByTestId("depart-submit")).toBeEnabled();
    fail = false;
    await userEvent.click(within(d).getByTestId("depart-clock-retry"));
    await waitFor(() => { expect(within(d).queryByTestId("depart-clock")).toBeNull(); });
    await userEvent.click(within(d).getByTestId("depart-now"));
    await userEvent.click(within(d).getByTestId("depart-submit"));
    await waitFor(() => { expect(writes(calls)).toHaveLength(1); });
    expect((writes(calls)[0]?.body as { left_at: string }).left_at).toMatch(/^2026-06-01T08:00:/);
  });
  it("REV-1928: pieces of a departure recorded by mistake are not called refused, and the customer has not answered", async () => {
    const s = { now: gone({ state: "RETURN_PENDING" }, { qty: 2, refused_qty: 2 }) };
    const base = `${PH}/${s.now.shipment_id}`;
    serve(ALL, one(s, { "GET /dispatch/returns": () => page([back({ origin: "DISPATCH_ENTRY_ERROR", state: "CLOSED", qty: 2, counted_qty: 2 }), back({ return_id: uid("9e", 2), origin: "DISPATCH_ENTRY_ERROR", state: "CANCELLED", qty: 1, counted_qty: 1 })]) }));
    open(`#${base}`);
    await waitFor(() => { expect(screen.getByTestId("line-refused")).toHaveTextContent("۲ (۲ خروج اشتباه)"); });
    const last = within(screen.getByTestId("flow")).getAllByRole("listitem").at(-1);
    expect(last?.dataset.step).toBe("idle");
    expect(last).toHaveTextContent("پاسخی ثبت نشده");
    await userEvent.click(screen.getByTestId("shipment-receipt"));
    expect(await screen.findByTestId("receipt-wrong")).toHaveTextContent("۲ عدد خروج اشتباه است و مشتری آن را رد نکرده است");
  });
  it("REV-1931: the table of a phone says that it scrolls and opens completely", async () => {
    serve(ALL, { "GET /fg/receipts": () => page([receipt(1), receipt(2)]) });
    open("#/fg/store");
    const b = await screen.findByTestId("phone-rows");
    expect(b).toHaveTextContent("جدول پیمایش دارد؛ نمایش کامل");
    await userEvent.click(b);
    expect(b).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByTestId("receipts-panel")).toHaveClass("p9table--all");
  });
});
