// REV-0344 regression (03.5 rework R1): PHASE_03 lists and pickers never cap silently at one page.
// fetch is stubbed at the HTTP boundary only (MOCK_UI_BINDING §2 rule 1): a small fake server pages the synthetic
// rows by `cursor` / `page_size` and filters by `q`, like the real API (docs/api/openapi-draft.yaml). The suite seeds
// MORE rows than one page and proves the LAST row is reachable in the die bank (page 8), the cliche bank (page 11),
// the product picker and the package-item picker (page 17). All values are synthetic (SYN-…, product 9xxx).
import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { App } from "./App";
import { createQueryClient } from "./queryClient";

const RID = "11111111-2222-4333-8444-555555555555";
const ME = "aaaaaaaa-0000-4000-8000-000000000001";
const NOW = "2026-12-15T08:00:00Z";
const PKG = "f7000000-0000-4000-8000-000000000001";
const STYLE_REV = "b1000000-0000-4000-8000-000000000001";

const uid = (prefix: string, i: number) => `${prefix}000000-0000-4000-8000-${String(i).padStart(12, "0")}`;
const pad = (i: number) => String(i).padStart(3, "0");

interface Call {
  method: string;
  path: string;
  params: URLSearchParams;
}
type Handler = (params: URLSearchParams, path: string) => Response | null;

function json(body: unknown, status = 200, etag?: number): Response {
  const h: Record<string, string> = { "Content-Type": "application/json", "X-Request-ID": RID };
  if (etag !== undefined) h.ETag = `"${String(etag)}"`;
  return new Response(JSON.stringify(body), { status, headers: h });
}

/** The fake server's list endpoint: `q` (substring over `text`), then `cursor` (opaque offset) and `page_size`. */
function paged<T>(rows: T[], text: (r: T) => string, keep: (r: T, p: URLSearchParams) => boolean = () => true): Handler {
  return (p) => {
    const q = p.get("q") ?? "";
    const size = Number(p.get("page_size") ?? "25");
    const from = p.get("cursor") ? Number(atob(p.get("cursor") ?? "")) : 0;
    const hits = rows.filter((r) => keep(r, p) && (q === "" || text(r).includes(q)));
    const items = hits.slice(from, from + size);
    const next = from + size < hits.length ? btoa(String(from + size)) : null;
    return json({ items, page: { page_size: size, next_cursor: next } });
  };
}

function stub(routes: Record<string, Handler>): Call[] {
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
      const r = routes[`${method} ${path}`]?.(params, path) ?? null;
      if (!r) return Promise.reject(new TypeError(`unrouted ${method} ${path}`));
      return Promise.resolve(r);
    }),
  );
  return calls;
}

function signedIn(actions: string[], extra: Record<string, Handler>): Record<string, Handler> {
  return {
    "GET /version": () => json({ api_version: "v1", contract_version: "0.10.0-draft", build_commit: "abcdef1234567", environment: "dev" }),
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
function die(i: number) {
  return {
    die_id: uid("d1", i), die_name: `SYN-DIE-${pad(i)}`, material: "STEEL", product_id: null, product_no: null, product_ref_raw: "", description_fa: "",
    description_original: "", status: "ACTIVE", current_revision_id: uid("d2", i), code_namespace: "die_code", die_code: null, die_code_id: null,
    code_status: "NONE", physical_summary: null, created_at: NOW, row_version: 1,
  };
}
function cliche(i: number) {
  return {
    cliche_id: uid("c1", i), cliche_code: `SYN-CL-${pad(i)}`, brand_id: null, brand_label: "برند ساختگی", abbreviation: "", model_label: "", size_label: "",
    source_row_count: null, length_mm: null, width_mm: null, source_dim_unit: "mm", source_length: null, source_width: null, status: "ACTIVE",
    current_revision_id: uid("c2", i), open_conflict_id: null, physical_summary: null, provenance: {}, created_at: NOW, row_version: 1,
  };
}
function product(i: number) {
  return { product_id: uid("a1", i), product_class_id: uid("a2", 1), product_no: String(9000 + i), name_fa: `کالای ساختگی ${pad(i)}`, uom: "PIECE", buckle_type_code: null, belt_width_code: null, status: "ACTIVE", row_version: 1, created_at: NOW };
}
const draftPackage = {
  technical_package_id: PKG, package_no: "TP-SYN-0001", style_revision_id: STYLE_REV, revision_no: 1, parent_package_id: null, status: "DRAFT", items: [],
  submitted_at: null, decided_by: null, decided_at: null, decision_reason: null, released_by: null, released_at: null,
  release_lock: { locked: true, reason: "PACKAGE_RELEASE_BLOCKED", decision_id: "DEC-063", message_fa: "در دست ساخت — فاز ۴" }, created_by: ME, created_at: NOW, row_version: 1,
};

/** Clicks «صفحه بعد» of one list until `last` is in its table (each turn waits for the new page: `shown(turn)` is
 * the first row of that page); returns the number of page turns. */
async function pageUntil(user: ReturnType<typeof userEvent.setup>, scope: HTMLElement, last: string, shown: (turn: number) => string, rowsTestId: string): Promise<number> {
  let turns = 0;
  const table = () => within(within(scope).getByTestId(rowsTestId));
  while (!table().queryByText(last)) {
    if (turns >= 10) throw new Error("last row never reached");
    const next = within(scope).getByTestId("pager-next");
    expect(next).toBeEnabled();
    await user.click(next);
    turns += 1;
    await waitFor(() => { expect(table().getByText(shown(turns))).toBeInTheDocument(); });
  }
  return turns;
}

// ------------------------------------------------------------------------------------------ tests
describe("REV-0344: lists and pickers reach the last row (more rows than one page)", () => {
  it("page 8 die bank: 120 dies at 50 per page -> the pager reaches SYN-DIE-120; the export reads every page", async () => {
    const dies = Array.from({ length: 120 }, (_, i) => die(i + 1));
    const calls = stub(
      signedIn(["engineering.die.read"], {
        "GET /engineering/dies": paged(dies, (d) => d.die_name),
      }),
    );
    const created: Blob[] = [];
    vi.stubGlobal("URL", Object.assign(Object.create(URL) as typeof URL, URL, { createObjectURL: (b: Blob) => { created.push(b); return "blob:syn"; }, revokeObjectURL: () => undefined }));
    const user = userEvent.setup();
    renderAt("#/engineering/dies");
    const list = await screen.findByTestId("die-list");
    await within(list).findByText("SYN-DIE-001");
    expect(within(list).getAllByTestId("die-row")).toHaveLength(50);
    expect(within(list).queryByText("SYN-DIE-120")).toBeNull();

    const turns = await pageUntil(user, list, "SYN-DIE-120", (t) => `SYN-DIE-${pad(t * 50 + 1)}`, "die-table");
    expect(turns).toBe(2);
    expect(within(list).getAllByTestId("die-row")).toHaveLength(20);
    expect(within(list).getByTestId("pager-next")).toBeDisabled(); // the last page: no further cursor
    const listCalls = calls.filter((c) => c.path === "/engineering/dies" && c.params.get("page_size") === "50");
    expect(listCalls.map((c) => c.params.get("cursor"))).toEqual(expect.arrayContaining([null, btoa("50"), btoa("100")]));

    // «خروجی فهرست» follows next_cursor over all 120 rows (100 per page), not only the 20 on screen
    await user.click(screen.getByTestId("dies-export"));
    await waitFor(() => { expect(created).toHaveLength(1); });
    const csv = await (created[0] as Blob).text();
    expect(csv).toContain("SYN-DIE-001");
    expect(csv).toContain("SYN-DIE-120");
    expect(csv.trim().split(/\r?\n/)).toHaveLength(121); // header + 120 rows
  });

  it("page 11 cliche bank: 150 cliches at 100 per page -> the pager reaches SYN-CL-150", async () => {
    const cliches = Array.from({ length: 150 }, (_, i) => cliche(i + 1));
    stub(
      signedIn(["engineering.cliche.read"], {
        "GET /engineering/cliches": paged(cliches, (c) => `${c.cliche_code} ${c.brand_label}`),
        "GET /engineering/cliche-conflicts": paged([], () => ""),
      }),
    );
    const user = userEvent.setup();
    renderAt("#/engineering/cliches");
    const list = await screen.findByTestId("cliche-list");
    const table = await within(list).findByTestId("cliche-table");
    await within(table).findByText("SYN-CL-001");
    expect(within(table).getAllByTestId("cliche-row")).toHaveLength(100);
    expect(within(list).queryByText("SYN-CL-150")).toBeNull();

    expect(await pageUntil(user, list, "SYN-CL-150", (t) => `SYN-CL-${pad(t * 100 + 1)}`, "cliche-table")).toBe(1);
    expect(within(within(list).getByTestId("cliche-table")).getAllByTestId("cliche-row")).toHaveLength(50);
    expect(within(list).getByTestId("pager-next")).toBeDisabled();
  });

  it("product picker (new package dialog): 130 products -> «موارد بیشتر» reaches product 9130; `q` searches on the server", async () => {
    const products = Array.from({ length: 130 }, (_, i) => product(i + 1));
    const calls = stub(
      signedIn(["engineering.package.read", "engineering.package.manage", "identity.product.read"], {
        "GET /engineering/technical-packages": paged([], () => ""),
        "GET /identity/products": paged(products, (p) => `${p.product_no} ${p.name_fa}`),
      }),
    );
    const user = userEvent.setup();
    renderAt("#/engineering/packages");
    await user.click(await screen.findByTestId("pkg-new"));
    const dialog = await screen.findByTestId("pkg-new-dialog");
    const select = within(dialog).getByTestId("style-product");
    await within(select).findByRole("option", { name: "9001 · کالای ساختگی 001" });
    expect(within(select).getAllByRole("option")).toHaveLength(101); // empty option + the first 100
    expect(within(select).queryByRole("option", { name: "9130 · کالای ساختگی 130" })).toBeNull();
    expect(within(dialog).getByText(/فقط بخشی از فهرست بارگذاری شده است/)).toBeInTheDocument(); // honest partial hint

    await user.click(within(dialog).getByTestId("style-product-more"));
    const last = await within(select).findByRole("option", { name: "9130 · کالای ساختگی 130" });
    expect(within(select).getAllByRole("option")).toHaveLength(131);
    expect(within(dialog).queryByTestId("style-product-more")).toBeNull(); // no next_cursor left
    await user.selectOptions(select, last);
    expect(select).toHaveValue(uid("a1", 130));

    // server search: the term goes to the API as `q` (never a client filter over a loaded page)
    await user.type(within(dialog).getByTestId("style-product-q"), "9127");
    await waitFor(() => { expect(calls.some((c) => c.path === "/identity/products" && c.params.get("q") === "9127")).toBe(true); });
    await within(select).findByRole("option", { name: "9127 · کالای ساختگی 127" });
    await waitFor(() => { expect(within(select).queryByRole("option", { name: "9001 · کالای ساختگی 001" })).toBeNull(); });
  });

  it("package-item picker (افزودن نسخه): 130 ACTIVE dies -> «موارد بیشتر» reaches SYN-DIE-130 and it can be chosen", async () => {
    const dies = Array.from({ length: 130 }, (_, i) => die(i + 1));
    const calls = stub(
      signedIn(["engineering.package.read", "engineering.package.manage", "engineering.die.read"], {
        "GET /engineering/technical-packages": paged([draftPackage], (p) => p.package_no),
        [`GET /engineering/technical-packages/${PKG}`]: () => json(draftPackage, 200, 1),
        "GET /engineering/dxf-artifacts": paged([], () => ""),
        "GET /engineering/dies": paged(dies, (d) => d.die_name, (d, p) => !p.get("status") || p.get("status") === d.status),
      }),
    );
    const user = userEvent.setup();
    renderAt(`#/engineering/packages/${PKG}`);
    await user.click(await screen.findByTestId("pkg-add-item"));
    const dialog = await screen.findByTestId("pkg-item-dialog");
    await user.selectOptions(within(dialog).getByTestId("pkg-item-kind"), "DIE_REVISION");
    const select = within(dialog).getByTestId("pkg-item-ref");
    await within(select).findByRole("option", { name: "SYN-DIE-001" });
    expect(within(select).getAllByRole("option")).toHaveLength(101);
    expect(within(select).queryByRole("option", { name: "SYN-DIE-130" })).toBeNull();

    await user.click(within(dialog).getByTestId("pkg-item-ref-more"));
    const last = await within(select).findByRole("option", { name: "SYN-DIE-130" });
    expect(within(select).getAllByRole("option")).toHaveLength(131);
    await user.selectOptions(select, last);
    expect(select).toHaveValue(uid("d2", 130)); // the approved revision id of die 130
    expect(within(dialog).getByTestId("pkg-item-submit")).toBeEnabled();
    // the picker asked the server for ACTIVE dies with the cursor of page 1 (no client cut at 100)
    const dieCalls = calls.filter((c) => c.path === "/engineering/dies");
    expect(dieCalls.every((c) => c.params.get("status") === "ACTIVE")).toBe(true);
    expect(dieCalls.map((c) => c.params.get("cursor"))).toEqual(expect.arrayContaining([null, btoa("100")]));
  });
});
