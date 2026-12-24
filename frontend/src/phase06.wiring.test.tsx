// PHASE_06 / 06.8 UI wiring: the actions the employer's decisions opened (DEC-015 (a), DEC-016 (c), DEC-097 (a);
// matrix v6.1) are real calls for the roles that hold the permission, and disabled with the reason for every other
// role; what stays closed still names its decision. Pages rendered through <App /> with a stubbed fetch; every value
// is SYNTHETIC (SYN-…).
import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { App } from "./App";
import { createQueryClient } from "./queryClient";

const RID = "11111111-2222-4333-8444-555555555555";
const ME = "aaaaaaaa-0000-4000-8000-000000000001";
const NOW = new Date().toISOString();
const MAT = "c6000000-0000-4000-8000-000000000001";
const LOC = "c7000000-0000-4000-8000-000000000001";
const WH = "c7000000-0000-4000-8000-000000000002";
const LOT = "e1000000-0000-4000-8000-000000000001";
const SEP = "e5000000-0000-4000-8000-000000000001";
const SER = "e4000000-0000-4000-8000-000000000001";
const LINE = "e6000000-0000-4000-8000-000000000001";
const RES = "e7000000-0000-4000-8000-000000000001";

interface Call { method: string; path: string; params: URLSearchParams; body: unknown; headers: Record<string, string> }
type Handler = (params: URLSearchParams, path: string) => Response | null;

function json(body: unknown, status = 200, etag?: number): Response {
  const h: Record<string, string> = { "Content-Type": status >= 400 ? "application/problem+json" : "application/json", "X-Request-ID": RID };
  if (etag !== undefined) h.ETag = `"${String(etag)}"`;
  return new Response(JSON.stringify(body), { status, headers: h });
}
const BANNER = { snapshot_id: null, as_of: null, freshness: "UNKNOWN", threshold_hours: null, threshold_basis: "UNKNOWN", threshold_configured: false, flags: [], blocked_by_decisions: [] };
const page = (items: unknown[]) => () => json({ items, page: { page_size: 50, next_cursor: null }, banner: BANNER });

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
      const headers = Object.fromEntries(new Headers(init?.headers).entries());
      calls.push({ method, path, params, body: typeof init?.body === "string" ? JSON.parse(init.body) : null, headers });
      const r = routes[`${method} ${path}`]?.(params, path) ?? (method === "GET" ? page([])() : null);
      if (!r) return Promise.reject(new TypeError(`unrouted ${method} ${path}`));
      return Promise.resolve(r);
    }),
  );
  return calls;
}

function signedIn(actions: string[], extra: Record<string, Handler>): Record<string, Handler> {
  return {
    "GET /version": () => json({ api_version: "v1", contract_version: "0.19.0-draft", build_commit: "abcdef1234567", environment: "dev" }),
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

const lot = {
  material_lot_id: LOT, material_id: MAT, lot_no: "SYN-LOT-001", lot_kind: "LOT", parent_lot_id: null, uom: "M2", quality_status: "RELEASED",
  grade_text: null, expiry_date: null, owner_kind: "COMPANY", owner_customer_id: null, nominal_qty: null, usable_qty: null, on_hand_qty: "4", reserved_qty: "0",
  available_qty: "4", balances: [{ location_id: LOC, on_hand_qty: "4", reserved_qty: "0" }], receipt_id: null, physical_tag: null, row_version: 1,
};
const locations = [
  { warehouse_location_id: LOC, code: "SYN-BIN", name_fa: "قفسه ساختگی", kind: "BIN", parent_id: WH, is_quarantine_area: false, status: "ACTIVE", row_version: 1 },
  { warehouse_location_id: WH, code: "SYN-WH", name_fa: "انبار ساختگی", kind: "WAREHOUSE", parent_id: null, is_quarantine_area: false, status: "ACTIVE", row_version: 1 },
];
const line = { separation_line_id: LINE, material_id: MAT, material_role: "MAIN_LEATHER", required_qty: "2", uom: "M2", bom_qty: "2", bom_uom: "M2", conversion_check: "OK", reserved_qty: "2", issued_qty: "0", shortage_qty: "0", state: "RESERVED", gap_case_id: null, reservation_ids: [RES] };
const separation = (lines: unknown[]) => ({ separation_id: SEP, separation_no: "SYN-SEP-001", serial_id: SER, technical_package_id: SEP, bom_revision_id: SEP, required_grade_text: null, status: "OPEN", lines, requested_by: ME, row_version: 3 });
const reservation = { reservation_id: RES, separation_id: SEP, separation_line_id: LINE, serial_id: SER, material_id: MAT, material_lot_id: LOT, location_id: LOC, qty: "2", issued_qty: "0", uom: "M2", state: "RESERVED", suspended: false, row_version: 1 };
const posting = { transaction_id: RID, entry_count: 1, lot_count: 1, entries: [], lots: [] };

describe("06.8 page 49: return and opening balance follow matrix v6.1", () => {
  it("a warehouse role with warehouse.issue.post posts a real return (Idempotency-Key, no WITHHELD text)", async () => {
    const calls = stub(signedIn(["warehouse.stock.read", "warehouse.issue.post", "warehouse.reservation.read"], {
      "GET /warehouse/lots": page([lot]),
      "GET /warehouse/locations": page(locations),
      "GET /warehouse/separations": page([separation([line])]),
      "POST /warehouse/returns": () => json(posting, 201),
    }));
    const user = userEvent.setup();
    renderAt("#/warehouse/stock");
    await user.click(await screen.findByTestId("return-new"));
    expect(screen.queryByText(/WITHHELD/)).toBeNull();
    expect(screen.queryByTestId("opening-new")).toBeNull();
    const d = screen.getByTestId("return-dialog");
    expect(within(d).queryByTestId("return-gate-note")).toBeNull();
    await within(d).findByRole("option", { name: "SYN-LOT-001" });
    await user.selectOptions(within(d).getByTestId("return-lot"), LOT);
    await within(d).findByRole("option", { name: /SYN-SEP-001/ });
    await user.selectOptions(within(d).getByTestId("return-serial"), SER);
    await user.selectOptions(within(d).getByTestId("return-to"), LOC);
    await user.type(within(d).getByTestId("return-qty"), "1.5");
    await user.type(within(d).getByTestId("return-reason"), "برگشت ساختگی");
    await user.click(within(d).getByTestId("return-submit"));
    await waitFor(() => { expect(screen.queryByTestId("return-dialog")).toBeNull(); });
    const post = calls.find((c) => c.method === "POST" && c.path === "/warehouse/returns");
    expect(post?.body).toEqual({ material_lot_id: LOT, serial_id: SER, qty: "1.5", uom: "M2", to_location_id: LOC, as_remnant: false, remnant_usable_qty: null, reason: "برگشت ساختگی" });
    expect(post?.headers["idempotency-key"]).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("a role without warehouse.issue.post sees the return disabled with the role reason; no opening action", async () => {
    stub(signedIn(["warehouse.stock.read"], { "GET /warehouse/lots": page([lot]) }));
    renderAt("#/warehouse/stock");
    const b = await screen.findByTestId("return-disabled");
    expect(b).toBeDisabled();
    expect(b).toHaveAttribute("title", expect.stringContaining("warehouse.issue.post") as string);
    expect(b.getAttribute("title")).not.toMatch(/WITHHELD|DEC-015/);
    expect(screen.queryByTestId("return-new")).toBeNull();
    expect(screen.queryByTestId("opening-new")).toBeNull();
  });

  it("warehouse.opening.post: the unlotted opening from the ACCOUNTED snapshot at a warehouse-level location", async () => {
    const snap = { source_snapshot_id: SEP, import_batch_id: SEP, source_code: "rahkaran_excel", file_sha256: "0".repeat(64), as_of: NOW, status: "ACCOUNTED", freshness: "FRESH", flags: [], line_count: 1, unmatched_line_count: 0, balance_mismatch_count: 0, control_totals: [], accounted_by: null, accounted_at: NOW, superseded_by_id: null, row_version: 1 };
    const calls = stub(signedIn(["warehouse.stock.read", "warehouse.opening.post", "warehouse.snapshot.read"], {
      "GET /warehouse/lots": page([lot]),
      "GET /warehouse/locations": page(locations),
      "GET /warehouse/source-snapshots": page([snap]),
      "POST /warehouse/opening-balances": () => json(posting, 201),
    }));
    const user = userEvent.setup();
    renderAt("#/warehouse/stock");
    await user.click(await screen.findByTestId("opening-new"));
    const d = screen.getByTestId("opening-dialog");
    expect(within(d).queryByTestId("opening-gate-note")).toBeNull();
    expect(within(d).getByTestId("opening-count")).toHaveTextContent("شمارش افتتاحیه تأییدشده‌ای نیست");
    await user.selectOptions(within(d).getByTestId("opening-method"), "SNAPSHOT_UNLOTTED");
    await waitFor(() => { expect(within(d).getByTestId("opening-snapshot").querySelectorAll("option")).toHaveLength(2); });
    await user.selectOptions(within(d).getByTestId("opening-snapshot"), SEP);
    // only the WAREHOUSE-level location is offered (no bin)
    expect(within(within(d).getByTestId("opening-location")).queryByRole("option", { name: "SYN-BIN" })).toBeNull();
    await user.selectOptions(within(d).getByTestId("opening-location"), WH);
    await user.type(within(d).getByTestId("opening-reason"), "افتتاحیه ساختگی");
    await user.click(within(d).getByTestId("opening-submit"));
    await waitFor(() => { expect(screen.queryByTestId("opening-dialog")).toBeNull(); });
    expect(calls.find((c) => c.method === "POST" && c.path === "/warehouse/opening-balances")?.body).toEqual({ method: "SNAPSHOT_UNLOTTED", source_snapshot_id: SEP, location_id: WH, reason: "افتتاحیه ساختگی" });
  });
});

describe("06.8 page 18: the issue is a real call against active reservations; reserving stays closed", () => {
  const base = (sep: unknown, res: unknown[]) => ({
    "GET /warehouse/separations": page([sep]),
    [`GET /warehouse/separations/${SEP}`]: () => json(sep, 200, 3),
    "GET /warehouse/reservations": page(res),
    [`GET /warehouse/lots/${LOT}`]: () => json(lot),
  });

  it("issue.post holder with an active reservation: posts items with If-Match", async () => {
    const calls = stub(signedIn(["warehouse.reservation.read", "warehouse.issue.post", "warehouse.reservation.confirm"], {
      ...base(separation([line]), [reservation]),
      [`POST /warehouse/separations/${SEP}/issue`]: () => json(separation([{ ...line, issued_qty: "1", state: "PARTIALLY_ISSUED" }]), 200, 4),
    }));
    const user = userEvent.setup();
    renderAt(`#/warehouse/separations/${SEP}`);
    // the reserve gate still names the open decisions, not the approved DEC-097
    const note = await screen.findByTestId("sep-gate-note");
    expect(note).toHaveTextContent("DEC-017");
    expect(note).toHaveTextContent("DEC-096");
    expect(note).not.toHaveTextContent("DEC-097");
    await user.click(await screen.findByTestId("sep-issue"));
    const d = screen.getByTestId("sep-issue-dialog");
    await user.type(within(d).getByTestId("sep-issue-qty"), "1");
    await user.click(within(d).getByTestId("sep-issue-submit"));
    await waitFor(() => { expect(screen.queryByTestId("sep-issue-dialog")).toBeNull(); });
    const post = calls.find((c) => c.method === "POST" && c.path === `/warehouse/separations/${SEP}/issue`);
    expect(post?.body).toEqual({ items: [{ reservation_id: RES, qty: "1" }], note: "" });
    expect(post?.headers["if-match"]).toBe('"3"');
  });

  it("issue.post holder without a reservation: disabled, naming the decisions that keep reserving closed", async () => {
    stub(signedIn(["warehouse.reservation.read", "warehouse.issue.post"], base(separation([{ ...line, reserved_qty: "0", shortage_qty: "2", state: "SHORTAGE", reservation_ids: [] }]), [])));
    renderAt(`#/warehouse/separations/${SEP}`);
    const b = await screen.findByTestId("sep-issue-disabled");
    await waitFor(() => { expect(b).toHaveAttribute("title", expect.stringContaining("DEC-017") as string); });
    expect(b.getAttribute("title")).toContain("DEC-096");
    expect(b.getAttribute("title")).not.toMatch(/WITHHELD/);
  });

  it("a role without warehouse.issue.post: disabled with the role reason", async () => {
    stub(signedIn(["warehouse.reservation.read"], base(separation([line]), [reservation])));
    renderAt(`#/warehouse/separations/${SEP}`);
    const b = await screen.findByTestId("sep-issue-disabled");
    expect(b).toHaveAttribute("title", expect.stringContaining("warehouse.issue.post") as string);
    expect(screen.queryByTestId("sep-issue")).toBeNull();
  });
});

describe("REV-1323 page 24: ending a hold in the lot dialog", () => {
  const hold = { quality_hold_id: "e8000000-0000-4000-8000-000000000001", material_lot_id: LOT, kind: "QUALITY_HOLD", status: "ACTIVE", reason: "SYN", applied_by: ME, applied_at: NOW, released_by: null, released_at: null, release_note: null, row_version: 1 };
  async function lotDialog(extra: string[]) {
    const calls = stub(signedIn(["qa.material_hold.read", "warehouse.stock.read", ...extra], {
      "GET /warehouse/lots": page([{ ...lot, quality_status: "ON_HOLD" }]),
      "GET /qa/material-holds": page([hold]),
    }));
    const user = userEvent.setup();
    renderAt("#/qa/materials");
    const table = await screen.findByTestId("qa-table");
    await user.click(await within(table).findByTestId("qa-open"));
    const dialog = await screen.findByTestId("qa-lot-dialog");
    await within(dialog).findByTestId("qa-lot-holds");
    return { calls, user, dialog };
  }

  it("the quality manager sees both ends disabled because the page has no action yet, not because of a missing right", async () => {
    const { calls, user, dialog } = await lotDialog(["qa.material_hold.release"]);
    for (const id of ["qa-release-withheld", "qa-reject-withheld"]) {
      const end = within(dialog).getByTestId(id);
      expect(end).toBeDisabled();
      expect(end).toHaveAccessibleDescription("آزادسازی و رد لات در این صفحه هنوز ساخته نشده است.");
      await user.click(end);
    }
    expect(calls.filter((c) => c.method !== "GET")).toEqual([]);
  });

  it("another role sees the same buttons disabled with the reason of the missing right", async () => {
    const { dialog } = await lotDialog([]);
    for (const id of ["qa-release-withheld", "qa-reject-withheld"]) {
      const end = within(dialog).getByTestId(id);
      expect(end).toBeDisabled();
      expect(end).toHaveAccessibleDescription("مجوز qa.material_hold.release به نقش شما داده نشده است.");
    }
  });
});
