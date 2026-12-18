// DEC-061 fidelity rework, review R1 (REV-0805..0808, REV-0810): unit tests of the behaviour added by the rework.
// fetch is stubbed at the HTTP boundary only; every value is SYNTHETIC («ساختگی», SYN-…). Covered:
//  - REV-0805: the issued production sheet reads brand / order date from the order AT the snapshot's order version and
//    marks live values «مقدار فعلی», outside the «از تصویر سریال» group;
//  - REV-0808 and the sheet context states: no permission, not recorded, not found, error - never an endless «…»;
//  - REV-0806: the near-duplicate warning of the panel-head reserve stays after the refetch;
//  - page 16: the serial filter (permission gate + style-revision filter) and the time-status column.
import { QueryClientProvider, type QueryClient } from "@tanstack/react-query";
import { render, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { vi } from "vitest";

import type { Die } from "./api/phase03";
import { App } from "./App";
import { AuthCtx, type AuthState } from "./auth/context";
import { HeadReserve } from "./pages/DiesPage";
import { LOADING, NO_ACCESS, NOT_FOUND, NOT_RECEIVED, NOT_RECORDED, useSheetContext } from "./pages/sheetContext";
import { createQueryClient } from "./queryClient";

const RID = "11111111-2222-4333-8444-555555555555";
const ME = "aaaaaaaa-0000-4000-8000-000000000001";
const NOW = "2026-12-17T08:00:00Z";
const SHEET = "f8000000-0000-4000-8000-000000000001";
const SERIAL = "f1000000-0000-4000-8000-000000000001";
const ORDER = "f2000000-0000-4000-8000-000000000001";
const LINE = "f3000000-0000-4000-8000-000000000001";
const CUSTOMER = "f4000000-0000-4000-8000-000000000001";
const BRAND_V = "f5000000-0000-4000-8000-000000000001";
const BRAND_NOW = "f5000000-0000-4000-8000-000000000002";
const STYLE = "f6000000-0000-4000-8000-000000000001";
const PRODUCT = "f7000000-0000-4000-8000-000000000001";
const TYPE = "f9000000-0000-4000-8000-000000000001";
const CAT = "f9000000-0000-4000-8000-000000000002";
const STYLE_REV = "b1000000-0000-4000-8000-000000000001";
const STYLE_REV2 = "b1000000-0000-4000-8000-000000000002";
const OPC = "d1000000-0000-4000-8000-000000000001";
const DIE = "e9000000-0000-4000-8000-000000000001";

type Handler = (params: URLSearchParams, path: string, body: unknown) => Response | null;
interface Call {
  method: string;
  path: string;
  params: URLSearchParams;
}

function json(body: unknown, status = 200, etag?: number): Response {
  const h: Record<string, string> = { "Content-Type": "application/json", "X-Request-ID": RID };
  if (etag !== undefined) h.ETag = `"${String(etag)}"`;
  return new Response(JSON.stringify(body), { status, headers: h });
}
function problem(status: number, code: string): Response {
  return new Response(JSON.stringify({ type: "about:blank", title: code, status, code, message_fa: "درخواست پذیرفته نشد.", request_id: RID }), {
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
      const params = new URLSearchParams(query);
      calls.push({ method, path, params });
      const r = routes[`${method} ${path}`]?.(params, path, body) ?? null;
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

/** A provider with a fixed permission set (component / hook tests without the App shell). */
function authWrapper(actions: string[]) {
  const perms = new Set(actions);
  const auth: AuthState = {
    status: "ready",
    me: null,
    permissions: perms,
    notice: null,
    bootError: null,
    can: (a) => perms.has(a),
    canAny: (as) => as.some((a) => perms.has(a)),
    rolesFor: () => new Set(),
    refresh: () => Promise.resolve(),
    logout: () => Promise.resolve(),
    requireStepUp: () => Promise.resolve(),
  };
  const qc = createQueryClient();
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>
      <AuthCtx.Provider value={auth}>{children}</AuthCtx.Provider>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  document.cookie = "csrftoken=syn-csrf-token; path=/";
});
afterEach(() => {
  vi.unstubAllGlobals();
});

// ------------------------------------------------------------------------------------------ synthetic rows
const header = {
  order_id: ORDER, order_no: "SO-SYN-0001", order_version: 2, line_id: LINE, line_no: 1, product_code: "70010001000001", quantity: 10, uom: "PIECE", requested_due_date: "2030-02-01",
  serial_id: SERIAL, serial_number: "SYN-SERIAL-0001", serial_snapshot_version: 3, form_code: "PRD-SYN", technical_package_id: "f7100000-0000-4000-8000-000000000001", package_no: "TP-SYN-0001",
  bom_revision_id: "c1000000-0000-4000-8000-000000000001", bom_no: "BOM-SYN-0001", bom_revision_no: 1, opc_revision_id: OPC, opc_no: "OPC-SYN-0001", opc_revision_no: 1,
};
const sheet = {
  production_sheet_id: SHEET, sheet_no: "PS-SYN-0001", serial_id: SERIAL, sheet_revision: 1, technical_package_id: header.technical_package_id, bom_revision_id: header.bom_revision_id, opc_revision_id: OPC, form_code: "PRD-SYN",
  header, material_rows: [], cut_rows: [], aggregate: null, content_sha256: "a".repeat(64), content_verified: true, pdf_document_revision_id: null, status: "ISSUED", issued_by: ME, issued_at: NOW, superseded_at: null, row_version: 1,
};
const serial = { serial_id: SERIAL, serial_number: "SYN-SERIAL-0001", serial_namespace: "serial", order_id: ORDER, order_line_id: LINE, line_no: 1, customer_id: CUSTOMER, style_id: STYLE, style_revision_id: STYLE_REV, product_code: null, status: "ALLOCATED", current_snapshot_version: 3, allocated_at: NOW, row_version: 1 };
// the order AT version 2 (append-only image): brand V, order date 2030-01-10, a representative was recorded
const version2 = { order_id: ORDER, version: 2, reason: "CONFIRM", change_request_id: null, created_at: NOW, created_by: null, image: { order_no: "SO-SYN-0001", customer_id: CUSTOMER, brand_id: BRAND_V, order_date: "2030-01-10", has_customer_representative: true, lines: [] } };
// the LIVE order after a later change: another brand, another date, another representative
const liveOrder = {
  order_id: ORDER, order_no: "SO-SYN-0001", customer_id: CUSTOMER, brand_id: BRAND_NOW, external_po_number: null, order_type: "series_production", program_ref: null, order_date: "2020-03-01", requested_due_date: null,
  required_quality_requirement: null, customer_representative_name: "نماینده جدید ساختگی", status: "CONFIRMED", status_before_hold: null, hold_reason: null, cancel_reason: null, current_version: 3, lines: [], row_version: 9, created_at: NOW, updated_at: NOW,
};
const brands = [
  { brand_id: BRAND_V, customer_id: CUSTOMER, brand_name_fa: "برند نسخه ساختگی", status: "ACTIVE", row_version: 1 },
  { brand_id: BRAND_NOW, customer_id: CUSTOMER, brand_name_fa: "برند جدید ساختگی", status: "ACTIVE", row_version: 1 },
];
const style = { style_id: STYLE, product_id: PRODUCT, category_id: CAT, style_no: "0001", name_fa: "استایل ساختگی", status: "ACTIVE", row_version: 1 };
const product = { product_id: PRODUCT, product_class_id: TYPE, product_no: "7001", name_fa: "کیف ساختگی", status: "ACTIVE", row_version: 1 };
const classes = [
  { product_class_id: TYPE, parent_class_id: null, level_key: "product_type", label_fa: "نوع ساختگی", segment_value: "7", uom: "PIECE", product_no_scheme: null, status: "ACTIVE", row_version: 1 },
  { product_class_id: CAT, parent_class_id: TYPE, level_key: "category", label_fa: "دسته ساختگی", segment_value: "07", uom: null, product_no_scheme: null, status: "ACTIVE", row_version: 1 },
];
const contract = { external_ref_id: "fa000000-0000-4000-8000-000000000001", target_type: "customer_order", target_id: ORDER, system: "RAHKARAN", namespace: "contract_no", value: "SYN-C-77", valid_from: NOW, valid_to: null, row_version: 1 };

function contextRoutes(over: Record<string, Handler> = {}): Record<string, Handler> {
  return {
    [`GET /identity/serials/${SERIAL}`]: () => json(serial),
    [`GET /commercial/customer-orders/${ORDER}/versions/2`]: () => json(version2),
    [`GET /commercial/customer-orders/${ORDER}`]: () => json(liveOrder),
    [`GET /identity/customers/${CUSTOMER}/brands`]: () => page(brands),
    [`GET /identity/styles/${STYLE}`]: () => json(style),
    [`GET /identity/products/${PRODUCT}`]: () => json(product),
    "GET /identity/product-classes": () => page(classes),
    "GET /identity/external-refs": (q) => page(q.get("target_type") === "customer_order" ? [contract] : []),
    ...over,
  };
}
const ALL_READ = ["commercial.order.read", "identity.customer.read", "identity.product.read", "identity.external_ref.read", "identity.serial.read"];

// ------------------------------------------------------------------------------------------ REV-0805 (page)
describe("issued production sheet: versioned order facts, live values marked (REV-0805)", () => {
  it("brand and order date come from the snapshot's order version; live values carry «مقدار فعلی» outside the snapshot group", async () => {
    const calls = stub(signedIn(["engineering.production_sheet.read", ...ALL_READ], {
      "GET /engineering/production-sheets": () => page([sheet]),
      [`GET /engineering/production-sheets/${SHEET}`]: () => json(sheet),
      "GET /engineering/material-roles": () => json({ items: [] }),
      ...contextRoutes(),
    }));
    renderAt(`#/engineering/production-sheets/${SHEET}`);
    const brand = await screen.findByTestId("sheet-head-brand");
    await waitFor(() => { expect(brand).toHaveTextContent("برند نسخه ساختگی"); });
    expect(brand).not.toHaveTextContent("برند جدید ساختگی");
    // REV-0813: the version image holds the brand ID only; the name shown is its CURRENT name, marked «(فعلی)»
    await waitFor(() => { expect(within(brand).getByTestId("sheet-live")).toHaveTextContent("فعلی"); });
    expect(within(screen.getByTestId("sheet-head-order-date")).queryByTestId("sheet-live")).not.toBeInTheDocument();
    const date = screen.getByTestId("sheet-head-order-date");
    expect(date).toHaveTextContent("۱۴۰۸"); // 2030-01-10 of version 2, not the live 2020-03-01 (۱۳۹۸)
    expect(date).not.toHaveTextContent("۱۳۹۸");
    // the representative is not in the version image (DEC-058): the live name, marked as current data
    const rep = screen.getByTestId("sheet-head-rep");
    await waitFor(() => { expect(rep).toHaveTextContent("نماینده جدید ساختگی"); });
    expect(within(rep).getByTestId("sheet-live")).toHaveTextContent("فعلی");
    expect(within(rep).getByTestId("sheet-live")).toHaveAttribute("title", "مقدار فعلی: داده جاری، خارج از تصویر سریال و هش محتوا");
    expect(within(screen.getByTestId("sheet-head-project")).getByTestId("sheet-live")).toBeInTheDocument();
    await waitFor(() => { expect(screen.getByTestId("sheet-head-type")).toHaveTextContent("نوع ساختگی"); });
    expect(within(screen.getByTestId("sheet-head-type")).getByTestId("sheet-live")).toBeInTheDocument();
    expect(screen.getByTestId("sheet-head-source")).toHaveTextContent("تاریخ و شناسه برند از نسخه ۲ سفارش");
    // order card: «از تصویر سریال» covers the snapshot group only; live values are a separate, labelled group
    const snap = screen.getByTestId("sheet-order-snapshot");
    expect(snap).toHaveTextContent("SO-SYN-0001");
    expect(snap).not.toHaveTextContent("شماره قرارداد");
    expect(snap).not.toHaveTextContent("نام محصول");
    expect(screen.getByTestId("sheet-order-snapshot-head")).toHaveTextContent("از تصویر سریال");
    expect(screen.getByTestId("sheet-order-live-head")).toHaveTextContent("مقدار فعلی");
    expect(screen.getByTestId("sheet-order-live-head")).toHaveTextContent("خارج از تصویر سریال و هش");
    expect(screen.getByTestId("sheet-order-live-head")).toHaveAttribute("title", "داده جاری، خارج از تصویر سریال و هش محتوا");
    const live = screen.getByTestId("sheet-order-live");
    expect(within(live).getAllByTestId("sheet-live")).toHaveLength(4); // every current value carries the marker
    // REV-0812: the cut quantity has no source yet (PHASE_05): an honest placeholder WITHOUT the «(فعلی)» marker
    const cutQty = screen.getByTestId("sheet-cut-qty");
    expect(cutQty).toHaveTextContent("نامشخص");
    expect(cutQty.closest(".p4field")?.querySelector('[data-testid="sheet-live"]')).toBeNull();
    await waitFor(() => { expect(live).toHaveTextContent("SYN-C-77"); });
    await waitFor(() => { expect(live).toHaveTextContent("کیف ساختگی"); });
    expect(live).toHaveTextContent("دسته ساختگی");
    expect(screen.getByTestId("sheet-verified")).toHaveTextContent("هش محتوا معتبر است");
    // the versioned read, never the live brand of the order
    expect(calls.some((c) => c.path === `/commercial/customer-orders/${ORDER}/versions/2`)).toBe(true);
  });
});

describe("sheet values that do not fit (REV-0807)", () => {
  it("a cut value has its full text as title and a «نمایش کامل» button that opens and closes it", async () => {
    // jsdom has no layout: every sheet value reports a content wider than its box
    vi.spyOn(HTMLElement.prototype, "scrollWidth", "get").mockImplementation(function (this: HTMLElement) { return this.classList.contains("p4val") ? 400 : 0; });
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockImplementation(function (this: HTMLElement) { return this.classList.contains("p4val") ? 100 : 0; });
    stub(signedIn(["engineering.production_sheet.read", ...ALL_READ], {
      "GET /engineering/production-sheets": () => page([sheet]),
      [`GET /engineering/production-sheets/${SHEET}`]: () => json(sheet),
      "GET /engineering/material-roles": () => json({ items: [] }),
      ...contextRoutes(),
    }));
    renderAt(`#/engineering/production-sheets/${SHEET}`);
    const rep = await screen.findByTestId("sheet-head-rep");
    await waitFor(() => { expect(rep).toHaveTextContent("نماینده جدید ساختگی"); });
    const more = await within(rep).findByTestId("sheet-val-more");
    expect(more).toHaveAttribute("aria-expanded", "false");
    expect(more).toHaveAccessibleName("نمایش کامل «نماینده مشتری»");
    const val = rep.querySelector(".p4val");
    await waitFor(() => { expect(val?.getAttribute("title")).toContain("نماینده جدید ساختگی"); });
    const user = userEvent.setup();
    await user.click(more);
    expect(more).toHaveAttribute("aria-expanded", "true");
    expect(val).toHaveClass("p4val--open");
    await user.click(more);
    expect(more).toHaveAttribute("aria-expanded", "false");
    expect(val).not.toHaveClass("p4val--open");
    // the order-card fields have the same button
    expect(within(screen.getByTestId("sheet-order-live")).getAllByTestId("sheet-val-more").length).toBe(5);
  });

  it("REV-0811: one ResizeObserver and one MutationObserver per value, created once, not on every render", async () => {
    let created = 0;
    let disconnected = 0;
    class FakeRO {
      constructor() { created += 1; }
      observe() { /* jsdom has no layout */ }
      unobserve() { /* noop */ }
      disconnect() { disconnected += 1; }
    }
    vi.stubGlobal("ResizeObserver", FakeRO);
    const moCtor = vi.spyOn(globalThis, "MutationObserver");
    vi.spyOn(HTMLElement.prototype, "scrollWidth", "get").mockImplementation(function (this: HTMLElement) { return this.classList.contains("p4val") ? 400 : 0; });
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockImplementation(function (this: HTMLElement) { return this.classList.contains("p4val") ? 100 : 0; });
    stub(signedIn(["engineering.production_sheet.read", ...ALL_READ], {
      "GET /engineering/production-sheets": () => page([sheet]),
      [`GET /engineering/production-sheets/${SHEET}`]: () => json(sheet),
      "GET /engineering/material-roles": () => json({ items: [] }),
      ...contextRoutes(),
    }));
    renderAt(`#/engineering/production-sheets/${SHEET}`);
    const rep = await screen.findByTestId("sheet-head-rep");
    // the context values arrive after the first render: the content observer re-measures them (title = full text)
    await waitFor(() => { expect(rep).toHaveTextContent("نماینده جدید ساختگی"); });
    await waitFor(() => { expect(rep.querySelector(".p4val")?.getAttribute("title")).toContain("نماینده جدید ساختگی"); });
    await waitFor(() => { expect(within(screen.getByTestId("sheet-order-live")).getByText("کیف ساختگی")).toBeInTheDocument(); });
    const values = document.querySelectorAll(".p4val").length;
    expect(values).toBeGreaterThan(0);
    // StrictMode may mount effects twice; never more than that, however many renders the loading values caused
    expect(created - disconnected).toBe(values);
    const before = created;
    const moBefore = moCtor.mock.calls.length;
    const user = userEvent.setup();
    const more = within(rep).getByTestId("sheet-val-more");
    await user.click(more); // re-renders the value (open)
    await user.click(more); // and again (closed: re-measured, still cut)
    expect(more).toHaveAttribute("aria-expanded", "false");
    expect(rep.querySelector(".p4val")).toHaveClass("p4val--cut");
    expect(created).toBe(before);
    expect(moCtor.mock.calls.length).toBe(moBefore);
  });
});

// ------------------------------------------------------------------------------------------ sheet context states
function ctxOf(actions: string[], over: Record<string, Handler> = {}, orderVersion: number | null = 2) {
  stub(contextRoutes(over));
  return renderHook(() => useSheetContext(SERIAL, ORDER, LINE, orderVersion), { wrapper: authWrapper(actions) });
}
/** Text of a context value (rendered statically: no React tree inside the waitFor callbacks). */
const text = (n: ReactNode) => renderToStaticMarkup(<>{n}</>).replace(/<[^>]*>/g, "");

describe("sheet context states (REV-0805 / REV-0808)", () => {
  it("all permissions: versioned brand / date, live product, type, category and references", async () => {
    const { result } = ctxOf(ALL_READ);
    await waitFor(() => { expect(text(result.current.productName)).toBe("کیف ساختگی"); });
    await waitFor(() => { expect(text(result.current.brand)).toBe("برند نسخه ساختگی"); });
    expect(text(result.current.orderDate)).toContain("۱۴۰۸");
    expect(text(result.current.productType)).toBe("نوع ساختگی");
    expect(text(result.current.category)).toBe("دسته ساختگی");
    await waitFor(() => { expect(text(result.current.contractNo)).toBe("SYN-C-77"); });
    expect(text(result.current.customerStyleCode)).toBe(NOT_RECORDED);
    expect(result.current.orderVersion).toBe(2);
    // REV-0813: a resolved brand name is the brand's CURRENT name (the version image holds its ID only)
    expect(result.current.brandNameLive).toBe(true);
  });

  it("REV-0808: product read without serial read shows «بدون مجوز», never an endless «…»", async () => {
    const { result } = ctxOf(["identity.product.read", "commercial.order.read", "identity.external_ref.read"]);
    await waitFor(() => { expect(text(result.current.orderDate)).toContain("۱۴۰۸"); });
    expect(result.current.productName).toBe(NO_ACCESS);
    expect(result.current.productType).toBe(NO_ACCESS);
    expect(result.current.category).toBe(NO_ACCESS);
    // the style / product targets are unreachable: an absent reference is not claimed «ثبت نشده»
    await waitFor(() => { expect(result.current.customerStyleCode).toBe(NO_ACCESS); });
    expect(text(result.current.contractNo)).toBe("SYN-C-77");
    expect(result.current.brand).toBe(NO_ACCESS); // no identity.customer.read
    expect(result.current.brandNameLive).toBe(false); // a placeholder is not current data
  });

  it("no order read: versioned facts and the representative are «بدون مجوز»", () => {
    const { result } = ctxOf(["identity.product.read", "identity.serial.read"]);
    expect(result.current.brand).toBe(NO_ACCESS);
    expect(result.current.orderDate).toBe(NO_ACCESS);
    expect(result.current.representative).toBe(NO_ACCESS);
    expect(result.current.rahkaranProject).toBe(NO_ACCESS);
  });

  it("a missing order version is «یافت نشد», a failed read «دریافت نشد»", async () => {
    const missing = ctxOf(ALL_READ, { [`GET /commercial/customer-orders/${ORDER}/versions/2`]: () => problem(404, "NOT_FOUND") });
    await waitFor(() => { expect(missing.result.current.brand).toBe(NOT_FOUND); });
    expect(missing.result.current.brandNameLive).toBe(false);
    expect(missing.result.current.orderDate).toBe(NOT_FOUND);
    missing.unmount();
    vi.unstubAllGlobals();
    const failed = ctxOf(ALL_READ, {
      [`GET /commercial/customer-orders/${ORDER}/versions/2`]: () => problem(500, "INTERNAL"),
      [`GET /identity/serials/${SERIAL}`]: () => problem(500, "INTERNAL"),
    });
    await waitFor(() => { expect(failed.result.current.orderDate).toBe(NOT_RECEIVED); });
    await waitFor(() => { expect(failed.result.current.productName).toBe(NOT_RECEIVED); });
    expect(failed.result.current.category).toBe(NOT_RECEIVED);
  });

  it("not recorded: no order version, no representative in the version, a product without a class", async () => {
    const none = ctxOf(ALL_READ, {}, null);
    expect(none.result.current.brand).toBe(NOT_RECORDED);
    expect(none.result.current.orderDate).toBe(NOT_RECORDED);
    none.unmount();
    vi.unstubAllGlobals();
    const noRep = ctxOf(ALL_READ, {
      [`GET /commercial/customer-orders/${ORDER}/versions/2`]: () => json({ ...version2, image: { ...version2.image, brand_id: null, has_customer_representative: false } }),
      [`GET /identity/products/${PRODUCT}`]: () => json({ ...product, product_class_id: null }),
    });
    await waitFor(() => { expect(noRep.result.current.representative).toBe(NOT_RECORDED); });
    expect(noRep.result.current.brand).toBe(NOT_RECORDED);
    expect(noRep.result.current.brandNameLive).toBe(false);
    await waitFor(() => { expect(text(noRep.result.current.productName)).toBe("کیف ساختگی"); });
    expect(noRep.result.current.productType).toBe(NOT_RECORDED);
    expect(noRep.result.current.productType).not.toBe(LOADING);
  });
});

// ------------------------------------------------------------------------------------------ REV-0806
const die = (codeStatus: string): Die => ({
  die_id: DIE, die_name: "تیغه ساختگی", material: "LEATHER", product_id: null, product_no: null, product_ref_raw: "", description_fa: "", description_original: "", status: "ACTIVE", current_revision_id: null,
  code_namespace: "die_code", die_code: codeStatus === "NONE" ? null : "10000000000001", die_code_id: null, code_status: codeStatus, physical_summary: null, created_at: NOW, row_version: 1,
});

describe("panel-head die code reserve (REV-0806)", () => {
  it("the near-duplicate warning stays visible after the refetched die has a code", async () => {
    const calls = stub({
      [`POST /engineering/dies/${DIE}/die-codes`]: () =>
        json({
          die_code: { die_code_id: "ea000000-0000-4000-8000-000000000001", code: "10000000000001", code_namespace: "die_code", die_id: DIE, product_id: null, material: "LEATHER", status: "RESERVED", legacy_exception: false, issued_by: ME, issued_at: NOW, confirmed_by: null, confirmed_at: null, cancel_reason: null, reissue_of: null, reissue_reason: null, row_version: 1 },
          warnings: [{ code: "NEAR_DUPLICATE_NAME", message_fa: "نام تیغه با تیغه دیگری تقریباً یکی است.", die_code_ids: [], codes: ["10000000000002"] }],
        }, 201),
    });
    const wrapper = authWrapper(["engineering.die_code.issue"]);
    const { rerender } = render(<HeadReserve die={die("NONE")} rule />, { wrapper });
    await userEvent.setup().click(screen.getByTestId("die-reserve-head"));
    expect(await screen.findByTestId("near-duplicate")).toHaveTextContent("10000000000002");
    expect(calls.find((c) => c.method === "POST")?.path).toBe(`/engineering/dies/${DIE}/die-codes`);
    // the list refetch: the selected die now has a reserved code, the action is disabled with its reason
    rerender(<HeadReserve die={die("RESERVED")} rule />);
    expect(screen.getByTestId("die-reserve-head")).toBeDisabled();
    expect(screen.getByTestId("near-duplicate")).toHaveTextContent("تقریباً یکی است");
    // another die selected: the hint belongs to the die it was issued for
    rerender(<HeadReserve die={{ ...die("RESERVED"), die_id: "e9000000-0000-4000-8000-000000000002" }} rule />);
    expect(screen.queryByTestId("near-duplicate")).not.toBeInTheDocument();
  });

  it("disabled reasons: no die selected, no approver role, inactive code rule", () => {
    const { rerender } = render(<HeadReserve die={null} rule />, { wrapper: authWrapper(["engineering.die_code.issue"]) });
    expect(screen.getByTestId("die-reserve-head")).toBeDisabled();
    expect(screen.getByTestId("die-reserve-head")).toHaveAttribute("title", "تیغه‌ای انتخاب نشده است.");
    rerender(<HeadReserve die={die("NONE")} rule={false} />);
    expect(screen.getByTestId("die-reserve-head")).toHaveAttribute("title", "قاعده کد تیغه هنوز فعال نیست (DEC-008).");
  });

  it("without engineering.die_code.issue the head action is disabled with the role reason", () => {
    render(<HeadReserve die={die("NONE")} rule />, { wrapper: authWrapper([]) });
    expect(screen.getByTestId("die-reserve-head")).toBeDisabled();
    expect(screen.getByTestId("die-reserve-head")).toHaveAttribute("title", "رزرو کد تیغه فقط با نقش engineering_approver است.");
  });
});

// ------------------------------------------------------------------------------------------ page 16
const rev = { revision_no: 1, parent_revision_id: null, change_reason: "", submitted_at: null, decided_by: null, decided_at: null, created_at: NOW, row_version: 4 };
const opcRev = { ...rev, opc_revision_id: OPC, opc_no: "OPC-SYN-0001", style_revision_id: STYLE_REV, output_uom: "PIECE", copied_from_opc_revision_id: null, operation_count: 2, shoe_route_confirmed: null, status: "APPROVED", created_by: ME };
const published = { person_min_per_unit: "2.5", machine_min_per_unit: null, setup_person_min_per_batch: null, setup_machine_min_per_batch: null, wait_calendar_min: null };
const op = (i: number, standard: unknown) => ({
  opc_operation_id: `d2000000-0000-4000-8000-00000000000${String(i)}`, opc_revision_id: OPC, seq_label: String(i * 10), operation_template_id: null, template_revision_no: null, title_fa: `عملیات ساختگی ${String(i)}`, op_kind: "MANUAL",
  output_uom: "PIECE", optional: false, alternative_group: null, min_persons: 1, max_persons: 1, bom_node_id: null, quality_gate: false, predecessor_ids: [], standard, row_version: 1, dependencies: [], resource_requirements: [],
});
function opcRoutes(): Record<string, Handler> {
  return {
    "GET /engineering/opc": () => page([opcRev]),
    [`GET /engineering/opc/${OPC}`]: () => json(opcRev, 200, 4),
    [`GET /engineering/opc/${OPC}/operations`]: () => json({ items: [op(1, "NO_APPROVED_STANDARD"), op(2, published)] }),
    [`POST /engineering/opc/${OPC}/validate`]: () => json({ opc_revision_id: OPC, acyclic: true, cycle_operation_ids: [], ready: true, problems: [], parallel_levels: [] }),
    "GET /engineering/resource-classes": () => page([]),
    "GET /identity/serials": () => page([{ ...serial, serial_number: "SYN-SERIAL-0002", style_revision_id: STYLE_REV2, product_code: "70010001000002" }]),
  };
}

describe("page 16: serial filter and time-status column", () => {
  it("the time-status column shows the state of each operation's published standard", async () => {
    stub(signedIn(["engineering.opc.read"], opcRoutes()));
    renderAt("#/engineering/opc");
    const rows = await screen.findAllByTestId("opc-op-row");
    expect(within(rows[0] as HTMLElement).getByTestId("opc-op-state")).toHaveTextContent("بدون استاندارد منتشرشده");
    expect(within(rows[1] as HTMLElement).getByTestId("opc-op-state")).toHaveTextContent("استاندارد منتشرشده");
    expect(within(rows[1] as HTMLElement).getByTestId("opc-op-state")).not.toHaveTextContent("بدون");
  });

  it("without identity.serial.read the serial filter is not offered", async () => {
    stub(signedIn(["engineering.opc.read"], opcRoutes()));
    renderAt("#/engineering/opc");
    await screen.findAllByTestId("opc-op-row");
    expect(screen.queryByTestId("opc-serial")).not.toBeInTheDocument();
  });

  it("a chosen serial filters the OPC list by its style revision", async () => {
    const calls = stub(signedIn(["engineering.opc.read", "identity.serial.read"], opcRoutes()));
    renderAt("#/engineering/opc");
    const select = await screen.findByTestId("opc-serial");
    await waitFor(() => { expect(within(select).getByRole("option", { name: /SYN-SERIAL-0002/ })).toBeInTheDocument(); });
    await userEvent.setup().selectOptions(select, SERIAL);
    await waitFor(() => {
      expect(calls.some((c) => c.path === "/engineering/opc" && c.params.get("style_revision_id") === STYLE_REV2)).toBe(true);
    });
  });
});
