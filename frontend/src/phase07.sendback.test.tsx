// Page 28: a wrong count between two lines goes back, is counted again and received anew (packet part 4, question 9,
// provisional). The rest of the page is in phase07.test.tsx. Every value is SYNTHETIC (SYN-…).
import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { App } from "./App";
import { forgetIntents } from "./lib/useIntent";
import { createQueryClient } from "./queryClient";

const id = (n: number) => `a7000000-0000-7000-8000-${String(n).padStart(12, "0")}`;
const [ME, LINE, OTHER, BATCH, T] = [id(1), id(2), id(3), id(4), id(5)] as const;
const NOW = new Date().toISOString();
interface Call { method: string; path: string; params: URLSearchParams; body: unknown; headers: Record<string, string> }
type Handler = (c: Call) => Response;
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": status >= 400 ? "application/problem+json" : "application/json", "X-Request-ID": id(99) } });
const page = (items: unknown[]) => json({ items, page: { page_size: 100, next_cursor: null }, as_of: NOW });
const ACTIONS = ["production.batch.read", "production.shift.read", "production.shift.manage", "production.performance.read", "production.ledger.read", "production.ledger.reverse", "production.transfer.propose", "production.transfer.receive"];

const transfer = (over: object = {}) => ({
  batch_transfer_id: T, work_batch_id: BATCH, batch_no: "SYN-1", serial_number: "63001", from_line_id: OTHER, from_line_title_fa: "خط ساختگی دو", to_line_id: LINE, to_line_title_fa: "خط ساختگی یک",
  proposed_qty: 5, received_qty: 5, status: "ACCEPTED", proposed_by: id(30), proposed_at: NOW, received_by: ME, received_at: NOW, sent_back_qty: null, sent_back_by: null, sent_back_at: null, send_back_reason: null,
  recount_of: null, recounted_by_transfer_id: null, corrected_by: "LINE", row_version: 4, ...over,
});
type Row = ReturnType<typeof transfer>;

function show(rows: () => Row[], routes: Record<string, Handler> = {}): Call[] {
  const calls: Call[] = [];
  const base: Record<string, Handler> = {
    "GET /version": () => json({ api_version: "v1", contract_version: "0.19.0-draft", build_commit: "abcdef1234567", environment: "dev" }),
    "GET /auth/session": () => json({ session_handle: "s1", state: "ACTIVE", user_id: ME, created_at: NOW, last_seen_at: NOW, expires_at: NOW, mfa_verified_at: NOW, network_zone: "INTERNAL" }),
    "GET /me": () => json({ user: { user_id: ME, username: "syn.sup", display_name: "سرپرست ساختگی", status: "ACTIVE", account_kind: "PERSON", network_policy: "ANY_WITH_MFA_OUTSIDE", mfa_enrolled: true, created_at: NOW, created_by: null, row_version: 1 }, roles: [], positions: [] }),
    "GET /me/permissions": () => json({ user_id: ME, computed_at: NOW, grants: ACTIONS.map((a) => ({ action: a, scope: { kind: "GLOBAL" }, via_role: "line_supervisor" })) }),
    "GET /production/line-board": () => json({ items: [{ line_id: LINE, line_code: "SYN-L", line_title_fa: "خط ساختگی یک", shift_instance_id: null, work_batch_id: null, batch_no: null, serial_number: null, batch_operation_id: null, opc_operation_id: null, operation_title_fa: null, wip_ready_qty: 0, out_qty: 0, earned_standard_person_min: null, standard_state: "NO_STANDARD", open_downtime_count: 0 }], as_of: NOW, truncated: false }),
    "GET /production/batch-transfers": (c) => page(rows().filter((t) => t.status === c.params.get("status"))),
    ...routes,
  };
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const [raw = "", query = ""] = url.split("?");
    const c: Call = { method: init?.method ?? "GET", path: raw.replace("/api/v1", ""), params: new URLSearchParams(query), body: typeof init?.body === "string" ? JSON.parse(init.body) : null, headers: Object.fromEntries(new Headers(init?.headers).entries()) };
    calls.push(c);
    const h = base[`${c.method} ${c.path}`];
    if (h) return Promise.resolve(h(c));
    return c.method === "GET" ? Promise.resolve(page([])) : Promise.reject(new TypeError(`unrouted ${c.method} ${c.path}`));
  }));
  window.location.hash = "#/production/supervisor";
  render(<QueryClientProvider client={createQueryClient()}><App /></QueryClientProvider>);
  return calls;
}
const posts = (calls: Call[]) => calls.filter((c) => c.method === "POST");
beforeEach(() => { document.cookie = "csrftoken=syn-csrf-token; path=/"; });
afterEach(() => { vi.unstubAllGlobals(); forgetIntents(); });

async function openList() {
  const user = userEvent.setup();
  await waitFor(() => { expect(screen.getByTestId("fix-open")).toBeEnabled(); });
  await user.click(screen.getByTestId("fix-open"));
  await user.click(await screen.findByTestId("sendback-open"));
  return user;
}

describe("page 28, a wrong count between two lines", () => {
  it("is sent back with a written reason and its version; the page says how much really went back", async () => {
    let row = transfer();
    const calls = show(() => [row], { [`POST /production/batch-transfers/${T}/send-back`]: () => { row = transfer({ status: "SENT_BACK", sent_back_qty: 3, send_back_reason: "دلیل ساختگی", corrected_by: null, row_version: 5 }); return json(row); } });
    const user = await openList();
    await user.click(screen.getByTestId("sendback-option"));
    expect(screen.getByTestId("step-go")).toBeDisabled(); // a reason is needed
    await user.type(screen.getByTestId("reason-input"), "دلیل ساختگی");
    await user.dblClick(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("۳ دست از ۵ دست برگشت");
    expect(posts(calls)).toHaveLength(1);
    expect(posts(calls)[0]?.body).toEqual({ reason: "دلیل ساختگی" });
    expect(posts(calls)[0]?.headers["if-match"]).toContain("4");
  });

  it("cannot be chosen by the person who handed over, nor after the turn of the line", async () => {
    show(() => [transfer({ proposed_by: ME }), transfer({ batch_transfer_id: id(6), corrected_by: "PRODUCTION_MANAGER" })]);
    await openList();
    for (const o of screen.getAllByTestId("sendback-option")) expect(o).toBeDisabled();
    expect(screen.getAllByTestId("sendback-who").map((x) => x.textContent)).toEqual(["تحویل‌دهنده خود شما هستید؛ کس دیگری برمی‌گرداند.", "برگرداندن: فقط مدیر تولید"]);
  });

  it("a refusal says that everything was used", async () => {
    show(() => [transfer()], { [`POST /production/batch-transfers/${T}/send-back`]: () => json({ type: "about:blank", title: "x", status: 409, code: "STATE_TRANSITION_NOT_ALLOWED", message_fa: "خطای ساختگی", request_id: id(99), errors: [{ field: "", code: "TRANSFER_UNITS_USED", message_fa: "" }] }, 409) });
    const user = await openList();
    await user.click(screen.getByTestId("sendback-option"));
    await user.type(screen.getByTestId("reason-input"), "دلیل ساختگی");
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByText(/همه این تعداد را مصرف کرده است/)).toBeInTheDocument();
  });

  it("the sender sees the reason and the first figures, and hands the new count over", async () => {
    let row = transfer({ from_line_id: LINE, from_line_title_fa: "خط ساختگی یک", to_line_id: OTHER, to_line_title_fa: "خط ساختگی دو", status: "SENT_BACK", sent_back_qty: 3, send_back_reason: "دلیل ساختگی", corrected_by: null });
    const calls = show(() => [row], { [`POST /production/batches/${BATCH}/transfers`]: () => { const n = transfer({ batch_transfer_id: id(7), status: "PROPOSED", recount_of: T, received_qty: null }); row = { ...row, recounted_by_transfer_id: id(7) as never }; return json(n, 201); } });
    const user = userEvent.setup();
    await waitFor(() => { expect(screen.getByTestId("alerts")).toHaveTextContent("دلیل: دلیل ساختگی"); });
    await user.click(screen.getByTestId("transfer-recount-open"));
    expect(screen.getByTestId("count-first")).toHaveTextContent("۵ دست تحویل، ۵ دست پذیرفته");
    expect(screen.getByTestId("count-back")).toHaveTextContent("۳ دست");
    await user.type(screen.getByTestId("count-qty"), "۰");
    expect(screen.getByTestId("step-go")).toBeDisabled();
    await user.clear(screen.getByTestId("count-qty"));
    await user.type(screen.getByTestId("count-qty"), "۲");
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("شمارش تازه تحویل داده شد");
    expect(posts(calls)[0]?.body).toEqual({ to_line_id: OTHER, qty: 2 });
    await waitFor(() => { expect(screen.queryByTestId("transfer-recount-open")).toBeNull(); });
  });

  it("of two counts that came back between the same lines only the first is counted again (REV-1225)", async () => {
    const back = { from_line_id: LINE, from_line_title_fa: "خط ساختگی یک", to_line_id: OTHER, to_line_title_fa: "خط ساختگی دو", status: "SENT_BACK", sent_back_qty: 3, corrected_by: null };
    show(() => [
      transfer({ ...back, batch_transfer_id: id(8), sent_back_at: "2026-12-24T09:00:00Z", send_back_reason: "دلیل دوم" }),
      transfer({ ...back, sent_back_at: "2026-12-24T08:00:00Z", send_back_reason: "دلیل اول" }),
    ]);
    expect(await screen.findAllByTestId("transfer-recount-open")).toHaveLength(1);
    expect(screen.getAllByTestId("transfer-recount-later")).toHaveLength(1);
    await userEvent.setup().click(screen.getByTestId("transfer-recount-open"));
    expect(screen.getByTestId("count-dialog")).toHaveTextContent("دلیل اول");
  });

  it("the batch number stays as printed and apart from the Persian text around it (REV-1222)", async () => {
    show(() => [transfer({ batch_no: "WB-1405-CD53F950D6" })]);
    await openList();
    const no = screen.getByTestId("batch-no");
    expect(no).toHaveTextContent(/^WB-1405-CD53F950D6$/);
    expect(no).toHaveAttribute("dir", "ltr");
    expect(screen.getByTestId("sendback-option")).toHaveAccessibleName(/\u2066WB-1405-CD53F950D6\u2069/);
  });

  it("the receiver counts anew; another number is a dispute and says so before it is sent", async () => {
    const calls = show(() => [transfer({ status: "PROPOSED", received_qty: null, received_at: null, corrected_by: null, recount_of: id(8), proposed_qty: 2 })], { [`POST /production/batch-transfers/${T}/receive`]: () => json(transfer({ status: "DISPUTED", received_qty: 1, corrected_by: null })) });
    const user = userEvent.setup();
    await user.click(await screen.findByTestId("transfer-receive-open"));
    await user.type(screen.getByTestId("count-qty"), "۲");
    expect(screen.getByTestId("step-go")).toHaveTextContent("پذیرش تحویل");
    await user.clear(screen.getByTestId("count-qty"));
    await user.type(screen.getByTestId("count-qty"), "۱");
    expect(screen.getByTestId("step-go")).toHaveTextContent("ثبت اختلاف شمارش");
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("چیزی تحویل گرفته نشد");
    expect(posts(calls)[0]?.body).toEqual({ received_qty: 1 });
  });
});
