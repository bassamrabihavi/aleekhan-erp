// PHASE_06 / 06.8 UI wiring: the actions the employer's decisions opened (DEC-015 (a), DEC-016 (c), DEC-097 (a);
// matrix v6.1; final wiring: DEC-096 (a), DEC-098 (a), DEC-017 (b), DEC-101 (a), DEC-106 (a); matrix v6.2) are real
// calls for the roles that hold the permission, and disabled with the reason for every other role. Pages rendered through <App /> with a stubbed fetch; every value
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
    "GET /version": () => json({ api_version: "v1", contract_version: "0.22.0-draft", build_commit: "abcdef1234567", environment: "dev" }),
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

describe("06.8 page 18: the issue is a real call against active reservations; reserving is a real call", () => {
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
    // 06.8 final wiring: reserving is open (DEC-017 (b), DEC-096 (a), DEC-097 (a) APPROVED) - no gate note
    await user.click(await screen.findByTestId("sep-issue"));
    expect(screen.queryByTestId("sep-gate-note")).toBeNull();
    const d = screen.getByTestId("sep-issue-dialog");
    await user.type(within(d).getByTestId("sep-issue-qty"), "1");
    await user.click(within(d).getByTestId("sep-issue-submit"));
    await waitFor(() => { expect(screen.queryByTestId("sep-issue-dialog")).toBeNull(); });
    const post = calls.find((c) => c.method === "POST" && c.path === `/warehouse/separations/${SEP}/issue`);
    expect(post?.body).toEqual({ items: [{ reservation_id: RES, qty: "1" }], note: "" });
    expect(post?.headers["if-match"]).toBe('"3"');
  });

  it("issue.post holder without a reservation: disabled, pointing to the (open) reserve action", async () => {
    stub(signedIn(["warehouse.reservation.read", "warehouse.issue.post"], base(separation([{ ...line, reserved_qty: "0", shortage_qty: "2", state: "SHORTAGE", reservation_ids: [] }]), [])));
    renderAt(`#/warehouse/separations/${SEP}`);
    const b = await screen.findByTestId("sep-issue-disabled");
    await waitFor(() => { expect(b).toHaveAttribute("title", expect.stringContaining("رزرو منتخب") as string); });
    expect(b.getAttribute("title")).not.toMatch(/WITHHELD|DEC-0/);
  });

  it("reservation.confirm holder: «رزرو منتخب» posts the short lines with If-Match (no RULE_NOT_APPROVED note)", async () => {
    const short = { ...line, reserved_qty: "0", shortage_qty: "2", state: "SHORTAGE", reservation_ids: [] };
    const calls = stub(signedIn(["warehouse.reservation.read", "warehouse.reservation.confirm"], {
      ...base(separation([short]), []),
      [`POST /warehouse/separations/${SEP}/reserve`]: () => json(separation([line]), 200, 4),
    }));
    const user = userEvent.setup();
    renderAt(`#/warehouse/separations/${SEP}`);
    const btn = await screen.findByTestId("sep-reserve");
    await waitFor(() => { expect(btn).toBeEnabled(); });
    await user.click(btn);
    await waitFor(() => { expect(calls.some((c) => c.method === "POST" && c.path === `/warehouse/separations/${SEP}/reserve`)).toBe(true); });
    const post = calls.find((c) => c.method === "POST" && c.path === `/warehouse/separations/${SEP}/reserve`);
    expect(post?.body).toEqual({ separation_line_ids: [LINE], note: "" });
    expect(post?.headers["if-match"]).toBe('"3"');
    expect(post?.headers["idempotency-key"]).toMatch(/^[0-9a-f-]{36}$/);
    expect(screen.queryByTestId("sep-gate-note")).toBeNull();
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
      [`POST /qa/material-holds/${hold.quality_hold_id}/release`]: () => json({ ...hold, status: "LOT_REJECTED", row_version: 2 }, 200, 2),
    }));
    const user = userEvent.setup();
    renderAt("#/qa/materials");
    const table = await screen.findByTestId("qa-table");
    await user.click(await within(table).findByTestId("qa-open"));
    const dialog = await screen.findByTestId("qa-lot-dialog");
    await within(dialog).findByTestId("qa-lot-holds");
    return { calls, user, dialog };
  }

  it("the quality manager ends the hold with a note, If-Match and an Idempotency-Key (built in 08.5)", async () => {
    const { calls, user, dialog } = await lotDialog(["qa.material_hold.release"]);
    await user.click(within(dialog).getByTestId("qa-reject"));
    const ask = await screen.findByTestId("qa-end-dialog");
    await user.type(within(ask).getByTestId("reason-input"), "دلیل ساختگی");
    await user.click(within(ask).getByTestId("reason-submit"));
    await waitFor(() => { expect(calls.filter((c) => c.method !== "GET")).toHaveLength(1); });
    const sent = calls.find((c) => c.method === "POST");
    expect(sent?.path).toBe(`/qa/material-holds/${hold.quality_hold_id}/release`);
    expect(sent?.body).toEqual({ disposition: "REJECT_LOT", note: "دلیل ساختگی" });
    expect(sent?.headers["if-match"]).toBe('"1"');
    expect(sent?.headers["idempotency-key"]).toMatch(/^[0-9a-f-]{36}$/);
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

// ------------------------------------------------------------------------------------- 06.8 final wiring
const material = { material_id: MAT, code: "SYN-MAT-1", code_namespace: "SYN", canonical_name_fa: "چرم ساختگی", base_uom: "M2", material_kind: "LEATHER", status: "ACTIVE", provenance: "SYN", as_of: null, row_version: 1 };
const GAP = "e8000000-0000-4000-8000-000000000001";
const gapCase = (qtyOpen: string) => ({
  gap_case_id: GAP, gap_no: "SYN-GAP-001", serial_id: SER, material_id: MAT, separation_line_id: LINE, qty_original: "3", qty_open: qtyOpen, uom: "M2", state: "OPEN",
  latest_eta: null, eta_revision_count: 0, eta_history: [], receipt_allocations: [], supply_order_ids: [], raised_by: ME, closed_by: null, closed_at: null, close_reason: null, row_version: 2,
});

describe("06.8 final wiring page 49: the physical receipt follows matrix v6.2 (DEC-017 (b))", () => {
  it("warehouse.receipt.post holder: one line in the stock unit, Idempotency-Key, no gate note", async () => {
    const calls = stub(signedIn(["warehouse.stock.read", "warehouse.receipt.post", "material.master.read"], {
      "GET /warehouse/lots": page([lot]),
      "GET /warehouse/locations": page(locations),
      "GET /materials/items": page([material]),
      "POST /warehouse/receipts": () => json({ receipt_id: RID, receipt_no: "SYN-RC-1", supply_order_id: null, external_ref: null, received_at: NOW, posted_by: ME, lots: [lot], gap_allocations: [] }, 201),
    }));
    const user = userEvent.setup();
    renderAt("#/warehouse/stock");
    await user.click(await screen.findByTestId("receipt-new"));
    const d = screen.getByTestId("receipt-dialog");
    expect(within(d).queryByTestId("receipt-gate-note")).toBeNull();
    await within(d).findByRole("option", { name: "SYN-MAT-1 · چرم ساختگی" });
    await user.selectOptions(within(d).getByTestId("receipt-material"), MAT);
    await user.type(within(d).getByTestId("receipt-lot-no"), "SYN-L-9");
    await user.selectOptions(within(d).getByTestId("receipt-kind"), "ROLL");
    await user.type(within(d).getByTestId("receipt-qty"), "12.5");
    await user.selectOptions(within(d).getByTestId("receipt-to"), LOC);
    await user.click(within(d).getByTestId("receipt-submit"));
    await waitFor(() => { expect(screen.queryByTestId("receipt-dialog")).toBeNull(); });
    const post = calls.find((c) => c.method === "POST" && c.path === "/warehouse/receipts");
    const body = post?.body as { received_at: string; external_ref: string | null; lines: unknown[] };
    expect(body.external_ref).toBeNull();
    expect(Number.isNaN(Date.parse(body.received_at))).toBe(false);
    expect(body.lines).toEqual([{ material_id: MAT, lot_no: "SYN-L-9", lot_kind: "ROLL", qty: "12.5", uom: "M2", to_location_id: LOC, owner_kind: "COMPANY" }]);
    expect(post?.headers["idempotency-key"]).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("a warehouse role without the material master: the materials of the existing lots are offered with their unit", async () => {
    stub(signedIn(["warehouse.stock.read", "warehouse.receipt.post"], { "GET /warehouse/lots": page([lot]), "GET /warehouse/locations": page(locations) }));
    const user = userEvent.setup();
    renderAt("#/warehouse/stock");
    await user.click(await screen.findByTestId("receipt-new"));
    const d = screen.getByTestId("receipt-dialog");
    await within(d).findByRole("option", { name: `ماده ${MAT.slice(0, 8)}` });
    await user.selectOptions(within(d).getByTestId("receipt-material"), MAT);
    expect(within(d).getByTestId("receipt-uom")).toHaveAttribute("placeholder", "M2");
  });

  it("a role without warehouse.receipt.post: disabled with the role reason, never WITHHELD", async () => {
    stub(signedIn(["warehouse.stock.read"], { "GET /warehouse/lots": page([lot]) }));
    renderAt("#/warehouse/stock");
    const b = await screen.findByTestId("receipt-disabled");
    expect(b).toBeDisabled();
    expect(b).toHaveAttribute("title", expect.stringContaining("warehouse.receipt.post") as string);
    expect(b.getAttribute("title")).not.toMatch(/WITHHELD|DEC-017/);
    expect(screen.queryByTestId("receipt-new")).toBeNull();
  });
});

const REC = "e9000000-0000-4000-8000-000000000001";
const ENT = "e9000000-0000-4000-8000-0000000000e1";
const ENT2 = "e9000000-0000-4000-8000-0000000000e2";
const candidate = (entry: string, rest: string, refusal: string | null = null) => ({
  receipt_id: REC, receipt_no: `SYN-RC-${entry.slice(-2)}`, receipt_entry_id: entry, material_lot_id: LOT, lot_no: `SYN-LOT-${entry.slice(-2)}`, received_at: NOW,
  qty_received: "5", qty_allocated: "0", qty_unallocated: rest, uom: "M2", refusal,
});

describe("06.8 page 19: GAP allocation and cancel follow DEC-098 (a)", () => {
  it("the manager: «تخصیص رسید» (warehouse.receipt.post) and «لغو» with a reason and If-Match; no manual «بستن»", async () => {
    const calls = stub(signedIn(["warehouse.gap.read", "warehouse.gap.close", "warehouse.gap.cancel", "warehouse.receipt.post"], {
      "GET /warehouse/gaps": page([gapCase("3")]),
      [`GET /warehouse/gaps/${GAP}`]: () => json(gapCase("3"), 200, 2),
      [`POST /warehouse/gaps/${GAP}/cancel`]: () => json({ ...gapCase("3"), state: "CANCELLED", row_version: 3 }, 200, 3),
    }));
    const user = userEvent.setup();
    renderAt(`#/warehouse/gaps/${GAP}`);
    expect(await screen.findByTestId("gap-allocate")).toBeEnabled();
    expect(screen.queryByTestId("gap-close")).toBeNull();
    expect(screen.queryByTestId("gap-close-disabled")).toBeNull();
    expect(screen.queryByTestId("gap-gate-note")).toBeNull();
    await user.click(screen.getByTestId("gap-cancel"));
    const d = await screen.findByTestId("gap-cancel-dialog");
    await user.type(within(d).getByRole("textbox"), "لغو ساختگی");
    await user.click(within(d).getByRole("button", { name: "لغو" }));
    await waitFor(() => { expect(calls.some((c) => c.method === "POST" && c.path === `/warehouse/gaps/${GAP}/cancel`)).toBe(true); });
    const post = calls.find((c) => c.method === "POST" && c.path === `/warehouse/gaps/${GAP}/cancel`);
    expect(post?.body).toEqual({ reason: "لغو ساختگی" });
    expect(post?.headers["if-match"]).toBe('"2"');
  });

  it("matrix v6.2: the officer allocates but sees no «لغو»", async () => {
    stub(signedIn(["warehouse.gap.read", "warehouse.gap.close", "warehouse.receipt.post"], {
      "GET /warehouse/gaps": page([gapCase("3")]),
      [`GET /warehouse/gaps/${GAP}`]: () => json(gapCase("3"), 200, 2),
    }));
    renderAt(`#/warehouse/gaps/${GAP}`);
    expect(await screen.findByTestId("gap-allocate")).toBeEnabled();
    expect(screen.queryByTestId("gap-cancel")).toBeNull();
  });

  it("without warehouse.receipt.post there is no «تخصیص رسید»; warehouse.gap.cancel alone shows «لغو»", async () => {
    stub(signedIn(["warehouse.gap.read", "warehouse.gap.close", "warehouse.gap.cancel"], {
      "GET /warehouse/gaps": page([gapCase("3")]),
      [`GET /warehouse/gaps/${GAP}`]: () => json(gapCase("3"), 200, 2),
    }));
    renderAt(`#/warehouse/gaps/${GAP}`);
    expect(await screen.findByTestId("gap-cancel")).toBeEnabled();
    expect(screen.queryByTestId("gap-allocate")).toBeNull();
    expect(screen.queryByTestId("gap-close")).toBeNull();
  });

  it("the dialog lists the receipts with a rest; a refused one cannot be picked; the full allocation closes the GAP", async () => {
    const calls = stub(signedIn(["warehouse.gap.read", "warehouse.receipt.post"], {
      "GET /warehouse/gaps": page([gapCase("3")]),
      [`GET /warehouse/gaps/${GAP}`]: () => json(gapCase("3"), 200, 2),
      [`GET /warehouse/gaps/${GAP}/receipt-candidates`]: () => json({ items: [candidate(ENT, "5"), candidate(ENT2, "2", "LOT_GRADE_INELIGIBLE")] }),
      [`POST /warehouse/gaps/${GAP}/allocate-receipt`]: () =>
        json({ ...gapCase("0"), state: "CLOSED", closed_by: ME, closed_at: NOW, close_reason: "بسته شد با رسید انبار SYN-RC-e1", receipt_allocations: [{ gap_case_id: GAP, receipt_id: REC, qty: "3" }], row_version: 4 }, 200, 4),
    }));
    const user = userEvent.setup();
    renderAt(`#/warehouse/gaps/${GAP}`);
    await user.click(await screen.findByTestId("gap-allocate"));
    const d = await screen.findByTestId("gap-allocate-dialog");
    const rows = await within(d).findAllByTestId("gap-allocate-row");
    expect(rows).toHaveLength(2);
    const picks = within(d).getAllByTestId("gap-allocate-pick");
    expect(picks[1]).toBeDisabled();
    expect(within(d).getByTestId("gap-allocate-refusal")).toHaveTextContent("گرید");
    expect(within(d).getByTestId("gap-allocate-submit")).toBeDisabled();
    await user.click(picks[0] as HTMLElement);
    // pre-filled with min(GAP open 3, receipt rest 5); more than that is refused in the form
    const q = within(d).getByTestId("gap-allocate-qty");
    expect(q).toHaveValue("3");
    await user.clear(q);
    await user.type(q, "4");
    expect(within(d).getByTestId("gap-allocate-submit")).toBeDisabled();
    await user.clear(q);
    await user.type(q, "3");
    await user.click(within(d).getByTestId("gap-allocate-submit"));
    await waitFor(() => { expect(screen.queryByTestId("gap-allocate-dialog")).toBeNull(); });
    const post = calls.find((c) => c.method === "POST" && c.path === `/warehouse/gaps/${GAP}/allocate-receipt`);
    expect(post?.body).toEqual({ receipt_entry_id: ENT, qty: "3", uom: "M2" });
    expect(post?.headers["if-match"]).toBe('"2"');
    expect(post?.headers["idempotency-key"]).toMatch(/^[0-9a-f-]{36}$/);
    const result = await screen.findByTestId("gap-alloc-result");
    expect(result).toHaveTextContent("باز ← بسته");
    expect(result).toHaveTextContent("خودکار بسته شد");
  });

  it("a partial allocation keeps the GAP open and says so", async () => {
    stub(signedIn(["warehouse.gap.read", "warehouse.receipt.post"], {
      "GET /warehouse/gaps": page([gapCase("3")]),
      [`GET /warehouse/gaps/${GAP}`]: () => json(gapCase("3"), 200, 2),
      [`GET /warehouse/gaps/${GAP}/receipt-candidates`]: () => json({ items: [candidate(ENT, "1")] }),
      [`POST /warehouse/gaps/${GAP}/allocate-receipt`]: () => json({ ...gapCase("2"), receipt_allocations: [{ gap_case_id: GAP, receipt_id: REC, qty: "1" }], row_version: 3 }, 200, 3),
    }));
    const user = userEvent.setup();
    renderAt(`#/warehouse/gaps/${GAP}`);
    await user.click(await screen.findByTestId("gap-allocate"));
    const d = await screen.findByTestId("gap-allocate-dialog");
    await user.click(await within(d).findByTestId("gap-allocate-pick"));
    expect(within(d).getByTestId("gap-allocate-qty")).toHaveValue("1");
    await user.click(within(d).getByTestId("gap-allocate-submit"));
    const result = await screen.findByTestId("gap-alloc-result");
    expect(result).toHaveTextContent("باز ← باز");
    expect(result).not.toHaveTextContent("خودکار بسته شد");
  });

  it("no receipt with a rest: the honest empty state, nothing to submit", async () => {
    stub(signedIn(["warehouse.gap.read", "warehouse.receipt.post"], {
      "GET /warehouse/gaps": page([gapCase("3")]),
      [`GET /warehouse/gaps/${GAP}`]: () => json(gapCase("3"), 200, 2),
      [`GET /warehouse/gaps/${GAP}/receipt-candidates`]: () => json({ items: [] }),
    }));
    const user = userEvent.setup();
    renderAt(`#/warehouse/gaps/${GAP}`);
    await user.click(await screen.findByTestId("gap-allocate"));
    const d = await screen.findByTestId("gap-allocate-dialog");
    expect(await within(d).findByText("رسید ثبت‌شده‌ای با مقدار تخصیص‌نیافته برای این ماده نیست.")).toBeInTheDocument();
    expect(within(d).getByTestId("gap-allocate-submit")).toBeDisabled();
  });
});

describe("06.8 final wiring page 24: the lot grade is a real call (DEC-096 (a))", () => {
  it("qa.material_grade.set holder: posts the grade text with If-Match; no gate note", async () => {
    const calls = stub(signedIn(["qa.material_hold.read", "warehouse.stock.read", "qa.material_grade.set"], {
      "GET /warehouse/lots": page([lot]),
      [`POST /qa/material-lots/${LOT}/grade`]: () => json({ ...lot, grade_text: "SYN-A", row_version: 2 }, 200, 2),
    }));
    const user = userEvent.setup();
    renderAt("#/qa/materials");
    await user.click((await screen.findAllByTestId("qa-open"))[0] as HTMLElement);
    const d = await screen.findByTestId("qa-lot-dialog");
    expect(within(d).queryByTestId("qa-grade-gate")).toBeNull();
    await user.type(within(d).getByTestId("qa-grade"), "SYN-A");
    await user.click(within(d).getByTestId("qa-grade-submit"));
    await waitFor(() => { expect(calls.some((c) => c.method === "POST" && c.path === `/qa/material-lots/${LOT}/grade`)).toBe(true); });
    const post = calls.find((c) => c.method === "POST" && c.path === `/qa/material-lots/${LOT}/grade`);
    expect(post?.body).toEqual({ grade_text: "SYN-A", note: "" });
    expect(post?.headers["if-match"]).toBe('"1"');
  });
});

describe("06.8 final wiring page 43: raw cells with formula text (DEC-101 (a))", () => {
  it("integration.raw_cell.read holder sees the cells, the formula text as stored and no gate note", async () => {
    const BID = "e9000000-0000-4000-8000-000000000001";
    const batch = { import_batch_id: BID, source_code: "rahkaran_excel", source_snapshot_id: null, file_sha256: "0".repeat(64), byte_size: 10, original_name: "syn.xlsx", status: "VALIDATED", source_as_of: NOW, received_at: NOW, row_count: 1, error_row_count: 0, finding_count: 0, control_totals: [], row_version: 1 };
    const calls = stub(signedIn(["integration.import.read", "integration.raw_cell.read"], {
      "GET /integration/import-batches": page([batch]),
      [`GET /integration/import-batches/${BID}`]: () => json(batch, 200, 1),
      [`GET /integration/import-batches/${BID}/findings`]: () => json({ items: [] }),
      [`GET /integration/import-batches/${BID}/raw-cells`]: () => json({ items: [{ sheet_name: "SYN", cell_ref: "H3", cell_type: "FORMULA", raw_value: null, formula_text: "=E3+F3-G3", cached_value: "7" }], offset: 0, limit: 20, next_offset: null }),
    }));
    const user = userEvent.setup();
    renderAt(`#/integration/imports/${BID}`);
    await user.click(await screen.findByTestId("raw-cells"));
    const t = await screen.findByTestId("raw-cells-table");
    expect(t).toHaveTextContent("=E3+F3-G3");
    expect(t).toHaveTextContent("H3");
    expect(screen.queryByTestId("raw-gate-note")).toBeNull();
    expect(calls.find((c) => c.path === `/integration/import-batches/${BID}/raw-cells`)?.params.get("offset")).toBe("0");
  });
});
