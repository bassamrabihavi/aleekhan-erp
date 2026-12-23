// PHASE_09 / 09.5 part A: page 27 and its client. fetch is stubbed at the HTTP boundary with answers of the shape of
// docs/api/planned/phase-09.yaml; the real flow runs in e2e/phase09.spec.ts. Every value is SYNTHETIC.
import { QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "./App";
import { ApiError } from "./api/client";
import { g9, outcomeUnknown, PERM9, type FgLocation, type OpenCommitment, type SalesDocument, type Shipment } from "./api/phase09";
import { wholeNumber } from "./lib/labels09";
import { createQueryClient } from "./queryClient";

const RID = "11111111-2222-4333-8444-555555555555";
const ME = "aaaaaaaa-0000-4000-8000-000000000001";
const OTHER = "aaaaaaaa-0000-4000-8000-000000000002";
const NOW = new Date().toISOString();
const uid = (prefix: string, i: number) => `${prefix}000000-0000-4000-8000-${String(i).padStart(12, "0")}`;
const CUST = uid("c1", 1);
const LINE_NA = ["actual_grades", "picks", "received_qty", "refused_qty", "lost_qty"];
const COMMIT_NA = ["in_transit_qty", "delivered_qty", "net_shipped_qty", "outstanding_qty", "dispatchable_qty"];
const CHECKS = ["QC_RELEASE", "GRADE", "STOCK", "LOCATION", "NET_SHIPPED", "RAHKARAN_RECEIPT"];

const ship = (i: number, more: Partial<Shipment> = {}): Shipment => ({
  shipment_id: uid("51", i), shipment_no: `SH-1300-${String(i).padStart(4, "0")}`, customer_id: CUST, state: "DRAFT", planned_date: null, row_version: 1,
  lines: [{ shipment_line_id: uid("52", i), line_no: 1, serial_id: uid("5e", 1), serial_number: "900001", order_line_id: uid("01", 1), document_line_id: null, document_state: null, qty: 3, not_available: LINE_NA }],
  ...more,
});
const doc = (i: number, more: Partial<SalesDocument> = {}): SalesDocument => ({
  sales_document_id: uid("d0", i), source: "MANUAL", fiscal_year: "1300", document_no: `SYN-${String(i)}`, document_no_raw: `SYN-${String(i)}`, similar_document_ids: [], customer_id: CUST, state: "ENTERED",
  lines: [{ document_line_id: uid("d1", i), line_no: 1, serial_id: uid("5e", 1), qty: 10, drawn_qty: 0 }], entered_by: OTHER, matched_by: null, row_version: 1, ...more,
});
const commit = (i: number, more: Partial<OpenCommitment> = {}): OpenCommitment => ({
  serial_id: uid("5e", i), serial_number: String(900000 + i), order_id: uid("00", i), order_line_id: uid("01", i), customer_id: CUST, required_grade: null, requested_due_date: null, ordered_qty: 10, planned_qty: 0, not_available: COMMIT_NA, ...more,
});
const place = (i: number, more: Partial<FgLocation> = {}): FgLocation => ({ location_id: uid("10", i), code: `SYN-FG-${String(i)}`, name_fa: `محل ${String(i)}`, kind: "STORAGE", status: "ACTIVE", row_version: 1, ...more });

interface Call { method: string; path: string; query: URLSearchParams; key: string | null; ifMatch: string | null; body: unknown }
type Handler = (c: Call) => Response;
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", "X-Request-ID": RID } });
const refusal = (status: number, code: string, reason?: string, field = "lines") =>
  new Response(JSON.stringify({ type: "about:blank", title: "x", status, code, message_fa: "درخواست رد شد.", request_id: RID, errors: reason ? [{ field, code: reason }] : [] }), { status, headers: { "Content-Type": "application/problem+json", "X-Request-ID": RID } });
const page = (items: unknown[], next: string | null = null) => json({ items, page: { page_size: 20, next_cursor: next } });
const eligibility = (s: Shipment, findings: { shipment_line_id: string; reason: string }[] = []) => json({ shipment_id: s.shipment_id, eligible: false, checked_at: NOW, findings, warnings: [], not_checked: CHECKS });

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
  it("refuses an answer that leaves out what is unknown without naming it", () => {
    expect(g9.shipment(ship(1))).toBe(true);
    expect(g9.shipment({ ...ship(1), lines: [{ ...ship(1).lines[0], not_available: undefined }] })).toBe(false);
    expect(g9.eligibility({ shipment_id: uid("51", 1), eligible: true, checked_at: NOW, findings: [], warnings: [] })).toBe(false);
  });
  it("whole numbers with any digits; never rounded, never 0", () => {
    expect(["3", "۳", "٣", " ۱۰ ", "1000000"].map(wholeNumber)).toEqual([3, 3, 3, 10, 1_000_000]);
    expect(["", "0", "2.5", "۲٫۵", "-1", "1e3", "1000001", "x"].map(wholeNumber)).toEqual(Array<null>(8).fill(null));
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
  it("KPIs and part B are «در دست ساخت» without a number; nothing says that a shipment is eligible", async () => {
    const s = { now: ship(1) };
    serve(ALL, one(s));
    open();
    const kpis = await screen.findAllByTestId("kpi-later");
    expect(kpis).toHaveLength(4);
    for (const k of kpis) { expect(k).toHaveTextContent("در دست ساخت"); expect(k.textContent).not.toMatch(/[0-9۰-۹]/); }
    expect(await screen.findByTestId("alert-not-eligible")).toHaveTextContent("۶ شرط هنوز بررسی نمی‌شود");
    const pre = screen.getByTestId("precheck");
    expect(pre).toHaveTextContent("مانده سریالهنوز در دسترس نیست");
    expect(pre).toHaveTextContent("گرید قابل تحویلبررسی نمی‌شود");
    const steps = within(screen.getByTestId("flow")).getAllByRole("listitem").map((x) => x.dataset.step);
    expect(steps).toEqual(["done", "later", "now", "later", "later", "later"]);
    expect(document.body).not.toHaveTextContent(/صدور فاکتور|افزودن نمونه/);
    await userEvent.click(screen.getByTestId("shipment-open"));
    const d = await screen.findByTestId("shipment-dialog");
    expect(await within(d).findByTestId("lines-not-available")).toHaveTextContent("گرید واقعی، برداشت از انبار، تحویل‌شده به مشتری، پذیرفته‌نشده، گم‌شده");
    expect(within(d).getByTestId("not-checked").children).toHaveLength(6);
    expect(within(d).getByTestId("findings-none")).toHaveTextContent("به معنی «قابل ارسال» نیست");
    for (const later of ["برداشت", "ثبت خروج", "تحویل مشتری", "برگشت", "بستن سریال"]) expect(within(d).getByRole("button", { name: later })).toBeDisabled();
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
    expect(within(panel).getByRole("option", { name: /ارسال شد \(در دست ساخت\)/ })).toBeDisabled();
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
    expect(await within(d).findByTestId("commitments-not-available")).toHaveTextContent("مانده سریال، قابل ارسال");
    expect(within(d).getAllByTestId("commitment")).toHaveLength(3);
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
    expect(within(flow).getAllByRole("listitem").map((x) => x.dataset.step)).toEqual(["done", "later", "stopped", "later", "later", "later"]);
    expect(flow).not.toHaveTextContent("تطبیق شد");
    expect(screen.getByTestId("precheck")).toHaveTextContent("حواله رسمیحواله متوقف است");
    const alerts = await screen.findAllByTestId("alert-finding");
    expect(alerts.map((a) => a.dataset.code)).toEqual(["SALES_DOCUMENT_NOT_VALID", "SERIAL_NOT_SHIPPABLE"]);
    expect(screen.getByTestId("alerts-more")).toHaveTextContent("۱ مورد دیگر");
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
    expect(screen.getByTestId("locations-denied")).toBeInTheDocument();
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
    open();
    const p = await screen.findByTestId("locations-panel");
    expect(await within(p).findAllByTestId("location-rename")).toHaveLength(1);
    await userEvent.click(within(p).getByTestId("location-new"));
    const d = await screen.findByTestId("location-dialog");
    await userEvent.type(within(d).getByTestId("location-code"), "SYN-FG-1");
    await userEvent.type(within(d).getByTestId("location-name"), "محل ساختگی");
    await userEvent.click(within(d).getByTestId("location-submit"));
    expect(await within(d).findByTestId("action-error")).toHaveTextContent("این کد قبلاً ثبت شده است");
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
