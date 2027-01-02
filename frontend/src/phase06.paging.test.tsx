// REV-0651 / REV-0652 / REV-0653 regression (06.5 rework R1): PHASE_06 tables, pickers and KPIs never stop at the
// first page. fetch is stubbed at the HTTP boundary only (MOCK_UI_BINDING §2 rule 1): a small fake server pages the
// synthetic rows by `cursor` / `page_size` and filters by the query parameters, like the real API
// (docs/api/openapi-draft.yaml 0.17.0-draft). Every value is SYNTHETIC (SYN-…); nothing comes from factory sources.
import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { vi } from "vitest";

import { App } from "./App";
import type { SeparationLine } from "./api/phase06";
import { AuthCtx, type AuthState } from "./auth/context";
import { MaterialPicker } from "./pages/SeparationPage";
import { createQueryClient } from "./queryClient";

const RID = "11111111-2222-4333-8444-555555555555";
const ME = "aaaaaaaa-0000-4000-8000-000000000001";
const NOW = new Date().toISOString();
const OLD = new Date(Date.now() - 3 * 86_400_000).toISOString();
const MAT = "c6000000-0000-4000-8000-000000000001";
const LOC = "c7000000-0000-4000-8000-000000000001";

const uid = (prefix: string, i: number) => `${prefix}000000-0000-4000-8000-${String(i).padStart(12, "0")}`;
const pad = (i: number) => String(i).padStart(3, "0");
const fa = (n: number) => String(n).replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)] ?? d);

interface Call { method: string; path: string; params: URLSearchParams }
type Handler = (params: URLSearchParams, path: string) => Response | null;

function json(body: unknown, status = 200, etag?: number): Response {
  const h: Record<string, string> = { "Content-Type": "application/json", "X-Request-ID": RID };
  if (etag !== undefined) h.ETag = `"${String(etag)}"`;
  return new Response(JSON.stringify(body), { status, headers: h });
}
const BANNER = { snapshot_id: null, as_of: null, freshness: "UNKNOWN", threshold_hours: null, threshold_basis: "UNKNOWN", threshold_configured: false, flags: [], blocked_by_decisions: [] };

/** The fake list endpoint: filters (`keep`), then `cursor` (opaque offset) and `page_size`. */
function paged<T>(rows: T[], keep: (r: T, p: URLSearchParams) => boolean = () => true): Handler {
  return (p) => {
    const size = Number(p.get("page_size") ?? "25");
    const from = p.get("cursor") ? Number(atob(p.get("cursor") ?? "")) : 0;
    const hits = rows.filter((r) => keep(r, p));
    const next = from + size < hits.length ? btoa(String(from + size)) : null;
    return json({ items: hits.slice(from, from + size), page: { page_size: size, next_cursor: next }, banner: BANNER });
  };
}
const by = (field: string, param: string) => (r: object, p: URLSearchParams) => { const want = p.get(param); return !want || (r as Record<string, unknown>)[field] === want; };

/** Routes: exact `METHOD /path` or a pattern; any other GET is an EMPTY page (lists this test does not exercise). */
function stub(routes: Record<string, Handler>, patterns: [RegExp, Handler][] = []): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const [rawPath, query = ""] = url.split("?");
      const path = (rawPath ?? url).replace("/api/v1", "");
      const method = init?.method ?? "GET";
      const params = new URLSearchParams(query);
      calls.push({ method, path, params });
      const key = `${method} ${path}`;
      const r = routes[key]?.(params, path) ?? patterns.find(([re]) => re.test(key))?.[1](params, path) ?? (method === "GET" ? paged([])(params, path) : null);
      if (!r) return Promise.reject(new TypeError(`unrouted ${key}`));
      return Promise.resolve(r);
    }),
  );
  return calls;
}

function signedIn(actions: string[], extra: Record<string, Handler>): Record<string, Handler> {
  return {
    "GET /version": () => json({ api_version: "v1", contract_version: "0.17.0-draft", build_commit: "abcdef1234567", environment: "dev" }),
    "GET /auth/session": () =>
      json({ session_handle: "s1", state: "ACTIVE", user_id: ME, created_at: NOW, last_seen_at: NOW, expires_at: NOW, mfa_verified_at: NOW, network_zone: "INTERNAL" }),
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

function renderAt(hash: string) {
  window.location.hash = hash;
  return render(
    <QueryClientProvider client={createQueryClient()}>
      <App />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  document.cookie = "csrftoken=syn-csrf-token; path=/";
});
afterEach(() => {
  vi.unstubAllGlobals();
});

// ------------------------------------------------------------------------------------------ synthetic rows
function lot(i: number, status: string) {
  return {
    material_lot_id: uid("e1", i), material_id: MAT, lot_no: `SYN-LOT-${pad(i)}`, lot_kind: "LOT", parent_lot_id: null, uom: "M2", quality_status: status,
    grade_text: null, expiry_date: null, owner_kind: "COMPANY", owner_customer_id: null, nominal_qty: null, usable_qty: null, on_hand_qty: "1", reserved_qty: "0",
    available_qty: null, balances: [{ location_id: LOC, qty: "1" }], receipt_id: null, physical_tag: null, row_version: 1,
  };
}
function hold(i: number, status: string, releasedAt: string | null) {
  return {
    quality_hold_id: uid("e2", i), material_lot_id: uid("e1", i), kind: "QUALITY_HOLD", status, reason: "SYN", applied_by: ME, applied_at: OLD,
    released_by: releasedAt ? ME : null, released_at: releasedAt, release_note: null, row_version: 1,
  };
}
function gap(i: number) {
  return {
    gap_case_id: uid("e3", i), gap_no: `SYN-GAP-${pad(i)}`, serial_id: uid("e4", 1), material_id: MAT, separation_line_id: null, qty_original: "2", qty_open: "2", uom: "M2",
    state: "OPEN", latest_eta: null, eta_revision_count: i % 2 === 0 ? 2 : 1, eta_history: [], receipt_allocations: [], supply_order_ids: [], raised_by: ME,
    closed_by: null, closed_at: null, close_reason: null, row_version: 1,
  };
}

// ------------------------------------------------------------------------------------------ tests
describe("REV-0651: PHASE_06 KPIs, tables and pickers read past the first page", () => {
  it("page 24 QA: KPIs count every page of lots and holds; the lot table pages to the last lot", async () => {
    const lots = [...Array.from({ length: 130 }, (_, i) => lot(i + 1, "QUARANTINE")), ...Array.from({ length: 5 }, (_, i) => lot(131 + i, "RELEASED"))];
    // 150 holds over two option pages (100 each): 70 active (10 of them on page 2), 20 released today (all on page 2)
    const holds = [
      ...Array.from({ length: 60 }, (_, i) => hold(i + 1, "ACTIVE", null)),
      ...Array.from({ length: 50 }, (_, i) => hold(61 + i, "RELEASED", OLD)),
      ...Array.from({ length: 10 }, (_, i) => hold(111 + i, "ACTIVE", null)),
      ...Array.from({ length: 20 }, (_, i) => hold(121 + i, "RELEASED", NOW)),
      ...Array.from({ length: 10 }, (_, i) => hold(141 + i, "LOT_REJECTED", OLD)),
    ];
    const calls = stub(signedIn(["qa.material_hold.read", "warehouse.stock.read"], {
      "GET /warehouse/lots": paged(lots, by("quality_status", "quality_status")),
      "GET /qa/material-holds": paged(holds, by("status", "status")),
    }));
    const user = userEvent.setup();
    renderAt("#/qa/materials");
    await waitFor(() => { expect(screen.getByTestId("kpi-qa-waiting")).toHaveTextContent(fa(130)); });
    await waitFor(() => { expect(screen.getByTestId("kpi-qa-holds")).toHaveTextContent(fa(70)); });
    // REV-0653: the label says what is counted
    expect(screen.getByTestId("kpi-qa-holds")).toHaveTextContent("Hold فعال");
    expect(screen.getByTestId("kpi-qa-released")).toHaveTextContent(fa(20));
    expect(screen.getByTestId("kpi-qa-released")).toHaveTextContent("از ۰۰:۰۰ امروز (تهران)");
    expect(calls.filter((c) => c.path === "/qa/material-holds").map((c) => c.params.get("cursor"))).toEqual(expect.arrayContaining([null, btoa("100")]));

    const table = await screen.findByTestId("qa-table");
    await within(table).findByText("SYN-LOT-001");
    expect(within(table).queryByText("SYN-LOT-051")).toBeNull();
    const panel = screen.getByTestId("qa-table-panel");
    for (const first of ["SYN-LOT-051", "SYN-LOT-101"]) {
      await user.click(within(panel).getByTestId("pager-next"));
      await within(panel).findByText(first);
    }
    expect(within(panel).getByText("SYN-LOT-135")).toBeInTheDocument();
    expect(within(panel).getByTestId("pager-next")).toBeDisabled();
  });

  it("page 24 QA: a failed whole-list read shows «—», never a first-page figure", async () => {
    stub(signedIn(["qa.material_hold.read", "warehouse.stock.read"], {
      "GET /warehouse/lots": paged([lot(1, "QUARANTINE")], by("quality_status", "quality_status")),
      "GET /qa/material-holds": () => json({ type: "about:blank", title: "x", status: 500, code: "INTERNAL", message_fa: "خطا", request_id: RID }, 500),
    }));
    renderAt("#/qa/materials");
    await waitFor(() => { expect(screen.getByTestId("kpi-qa-holds")).toHaveTextContent("—"); });
    expect(screen.getByTestId("kpi-qa-released")).toHaveTextContent("—");
    await waitFor(() => { expect(screen.getByTestId("kpi-qa-waiting")).toHaveTextContent(fa(1)); });
  });

  it("page 19 GAP: the list pages to the last GAP; the KPIs count all 70", async () => {
    const gaps = Array.from({ length: 70 }, (_, i) => gap(i + 1));
    stub(
      signedIn(["warehouse.gap.read"], { "GET /warehouse/gaps": paged(gaps, by("state", "state")) }),
      [[/^GET \/warehouse\/gaps\/[0-9a-f-]{36}$/, (_p, path) => json(gaps.find((g) => path.endsWith(g.gap_case_id)) ?? gaps[0], 200, 1)]],
    );
    const user = userEvent.setup();
    renderAt("#/warehouse/gaps");
    const table = await screen.findByTestId("gap-table");
    await within(table).findByText("SYN-GAP-001");
    expect(within(table).getAllByTestId("gap-row")).toHaveLength(50);
    await waitFor(() => { expect(screen.getByTestId("kpi-gap-open")).toHaveTextContent(fa(70)); });
    expect(screen.getByTestId("kpi-gap-eta")).toHaveTextContent(fa(35));
    await user.click(screen.getByTestId("pager-next"));
    await within(await screen.findByTestId("gap-table")).findByText("SYN-GAP-070");
    expect(within(screen.getByTestId("gap-table")).getAllByTestId("gap-row")).toHaveLength(20);
    expect(screen.getByTestId("pager-next")).toBeDisabled();
    expect(screen.getByTestId("p6-pager")).toHaveTextContent("صفحه ۲");
  });

  it("page 49 count: the Lot picker of a count line lists lots from every page", async () => {
    const lots = Array.from({ length: 130 }, (_, i) => lot(i + 1, "RELEASED"));
    const count = { cycle_count_id: uid("e5", 1), count_no: "SYN-CC-001", kind: "CYCLE", status: "OPEN", blind: false, scope_location_id: null, scope_material_ids: [], lines: [], created_by: ME, approved_by: null, approved_at: null, row_version: 1 };
    stub(
      signedIn(["warehouse.stock.read", "warehouse.count.manage"], {
        "GET /warehouse/lots": paged(lots, by("quality_status", "quality_status")),
        "GET /warehouse/cycle-counts": paged([count]),
        [`GET /warehouse/cycle-counts/${count.cycle_count_id}`]: () => json(count, 200, 1),
      }),
    );
    const user = userEvent.setup();
    renderAt("#/warehouse/stock");
    await user.click(await screen.findByTestId("count-open"));
    const dialog = await screen.findByTestId("count-dialog");
    const picker = await within(dialog).findByTestId("count-lot");
    await waitFor(() => { expect(within(picker).getAllByRole("option")).toHaveLength(131); }); // «— انتخاب —» + 130
    expect(within(picker).getByText("SYN-LOT-130")).toBeInTheDocument();
  });
});

describe("REV-0652: the separation panel names and switches the BOM line it shows", () => {
  const line = (i: number, role: string, material: string): SeparationLine => ({
    separation_line_id: uid("e6", i), material_id: material, material_role: role, required_qty: "1", uom: "M2", bom_qty: "1", bom_uom: "M2", conversion_check: "OK",
    reserved_qty: "0", issued_qty: "0", shortage_qty: "0", state: "OPEN", gap_case_id: null, reservation_ids: [],
  });
  const auth = { can: () => false } as unknown as AuthState;
  function Harness({ lines }: { lines: SeparationLine[] }) {
    const [v, setV] = useState<string | null>(null);
    const cur = lines.find((l) => l.separation_line_id === v) ?? lines[0] ?? null;
    return (
      <>
        <MaterialPicker lines={lines} value={cur?.separation_line_id ?? null} onChange={setV} />
        <output data-testid="shown">{cur?.material_id}</output>
      </>
    );
  }
  const wrap = (lines: SeparationLine[]) =>
    render(
      <QueryClientProvider client={createQueryClient()}>
        <AuthCtx.Provider value={auth}><Harness lines={lines} /></AuthCtx.Provider>
      </QueryClientProvider>,
    );

  it("several lines: a select names each line's role; choosing one changes the shown material", async () => {
    stub({});
    const a = line(1, "MAIN_LEATHER", uid("e7", 1));
    const b = line(2, "LINING", uid("e7", 2));
    const user = userEvent.setup();
    wrap([a, b]);
    const sel = screen.getByTestId("sep-material-select");
    expect(within(sel).getAllByRole("option")).toHaveLength(2);
    expect(screen.getByTestId("shown")).toHaveTextContent(a.material_id);
    await user.selectOptions(sel, b.separation_line_id);
    expect(screen.getByTestId("shown")).toHaveTextContent(b.material_id);
    expect(sel).toHaveValue(b.separation_line_id);
  });

  it("one line: the panel names it (no select)", () => {
    stub({});
    wrap([line(1, "MAIN_LEATHER", uid("e7", 1))]);
    expect(screen.getByTestId("sep-material")).toHaveTextContent("ماده منتخب");
    expect(screen.queryByTestId("sep-material-select")).toBeNull();
  });
});

describe("REV-0655: page 49 «Hold» and «نزدیک انقضا» are answered by the server for the whole list", () => {
  // the fake server answers `held`, `has_expiry` and `sort` like listMaterialLots (contract 0.18.0-draft)
  const withExpiry = (i: number, status: string, expiry: string | null) => ({ ...lot(i, status), expiry_date: expiry });
  const rows = [
    ...Array.from({ length: 55 }, (_, i) => withExpiry(i + 1, "RELEASED", null)),
    withExpiry(56, "QUARANTINE", null),
    withExpiry(57, "ON_HOLD", "2031-02-01"),
    withExpiry(58, "RELEASED", "2030-12-01"),
  ];
  const server: Handler = (p, path) => {
    const held = p.get("held");
    let hits = rows.filter((r) => (held === "true" ? r.quality_status === "ON_HOLD" || r.quality_status === "QUARANTINE" : true));
    if (p.get("has_expiry") === "true") hits = hits.filter((r) => r.expiry_date !== null);
    if (p.get("quality_status")) hits = hits.filter((r) => r.quality_status === p.get("quality_status"));
    if (p.get("sort") === "expiry") hits = [...hits].sort((a, c) => (a.expiry_date ?? "9999").localeCompare(c.expiry_date ?? "9999"));
    return paged(hits)(p, path);
  };

  it("«Hold» asks held=true (ON_HOLD and QUARANTINE) and shows the held lots that sit past the first 50 rows", async () => {
    const calls = stub(signedIn(["warehouse.stock.read"], { "GET /warehouse/lots": server }));
    const user = userEvent.setup();
    renderAt("#/warehouse/stock");
    await within(await screen.findByTestId("stock-table")).findByText("SYN-LOT-001");
    await user.click(within(screen.getByTestId("stock-filter")).getByRole("button", { name: "Hold" }));
    const table = await screen.findByTestId("stock-table");
    await within(table).findByText("SYN-LOT-056");
    expect(within(table).getByText("SYN-LOT-057")).toBeInTheDocument();
    expect(within(table).getAllByTestId("lot-row")).toHaveLength(2);
    const last = calls.filter((c) => c.path === "/warehouse/lots" && c.params.get("held") === "true");
    expect(last.length).toBeGreaterThan(0);
    expect(last.every((c) => c.params.get("quality_status") === null)).toBe(true);
  });

  it("«نزدیک انقضا» asks has_expiry=true&sort=expiry and keeps the server's order", async () => {
    const calls = stub(signedIn(["warehouse.stock.read"], { "GET /warehouse/lots": server }));
    const user = userEvent.setup();
    renderAt("#/warehouse/stock");
    await within(await screen.findByTestId("stock-table")).findByText("SYN-LOT-001");
    await user.click(within(screen.getByTestId("stock-filter")).getByRole("button", { name: "نزدیک انقضا" }));
    const table = await screen.findByTestId("stock-table");
    await within(table).findByText("SYN-LOT-058");
    const shown = within(table).getAllByTestId("lot-row").map((r) => within(r).getByTestId("lot-open").textContent);
    expect(shown).toHaveLength(2);
    expect(shown[0]).toContain("SYN-LOT-058"); // 2030-12-01 before 2031-02-01
    expect(shown[1]).toContain("SYN-LOT-057");
    expect(calls.some((c) => c.path === "/warehouse/lots" && c.params.get("sort") === "expiry" && c.params.get("has_expiry") === "true")).toBe(true);
  });
});
