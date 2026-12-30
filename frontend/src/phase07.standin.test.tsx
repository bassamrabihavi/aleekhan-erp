// Page 28: the production manager names another supervisor for a waiting handover (DEC-161).
// Every value is SYNTHETIC.
import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { App } from "./App";
import { todayTehranIso } from "./lib/jalali";
import { forgetIntents } from "./lib/useIntent";
import { createQueryClient } from "./queryClient";

const id = (n: number) => `a7000000-0000-7000-8000-${String(n).padStart(12, "0")}`;
const [ME, LINE, TODAY_SHIFT, AWAY, MATE, H1, H2] = [1, 2, 3, 4, 5, 6, 7].map(id) as [string, string, string, string, string, string, string];
const NOW = new Date().toISOString();
const day = (ago: number) => todayTehranIso(new Date(Date.now() - ago * 86_400_000));
interface Call { method: string; path: string; params: URLSearchParams; body: unknown; headers: Record<string, string> }
type Handler = (c: Call) => Response | Promise<Response>;
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": status >= 400 ? "application/problem+json" : "application/json", "X-Request-ID": id(99) } });
const page = (items: unknown[]) => json({ items, page: { page_size: 100, next_cursor: null }, as_of: NOW });
const refusal = (status: number, code: string, reason?: string) => json({ type: "about:blank", title: code, status, code, message_fa: "خطای ساختگی", request_id: id(99), errors: reason ? [{ field: "supervisor_user_id", code: reason, message_fa: "" }] : [] }, status);
const shift = (over: object = {}) => ({ shift_instance_id: TODAY_SHIFT, line_id: LINE, business_date: day(0), shift_id: id(15), planned_start_at: NOW, planned_end_at: NOW, status: "OPEN", supervisor_user_id: AWAY, targets: [], handover_id: null, receiver_user_id: null, receiver_shift_instance_id: null, corrected_by: "LINE", line_corrects_until: NOW, row_version: 4, ...over });
const waiting = (n: number, ago: number) => shift({ shift_instance_id: id(n), business_date: day(ago), status: "HANDOVER_PENDING", handover_id: id(n + 10), receiver_user_id: AWAY, receiver_shift_instance_id: TODAY_SHIFT });
const choice = (over: object = {}) => ({ shift_instance_id: TODAY_SHIFT, supervisor: { user_id: AWAY, display_name: "سرپرست غایب" }, replaced_user_id: null, replaced_by: null, replaced_at: null, replace_reason: null, waiting_handovers: [{ handover_id: H1, shift_instance_id: id(20), business_date: day(2), given_by: id(30), submitted_at: NOW }, { handover_id: H2, shift_instance_id: id(21), business_date: day(1), given_by: id(30), submitted_at: NOW }], candidates: [{ user_id: MATE, display_name: "سرپرست دوم" }], row_version: 4, ...over });
const PATH = `/production/shifts/${TODAY_SHIFT}/supervisor`;

function show(role: string, routes: Record<string, Handler> = {}): Call[] {
  const calls: Call[] = [];
  const base: Record<string, Handler> = {
    "GET /version": () => json({ api_version: "v1", contract_version: "0.19.0-draft", build_commit: "abcdef1234567", environment: "dev" }),
    "GET /auth/session": () => json({ session_handle: "s1", state: "ACTIVE", user_id: ME, created_at: NOW, last_seen_at: NOW, expires_at: NOW, mfa_verified_at: NOW, network_zone: "INTERNAL" }),
    "GET /me": () => json({ user: { user_id: ME, username: "syn.pm", display_name: "کاربر ساختگی", status: "ACTIVE", account_kind: "PERSON", network_policy: "ANY_WITH_MFA_OUTSIDE", mfa_enrolled: true, created_at: NOW, created_by: null, row_version: 1 }, roles: [], positions: [] }),
    "GET /me/permissions": () => json({ user_id: ME, computed_at: NOW, grants: ["production.batch.read", "production.shift.read", "production.shift.manage"].map((a) => ({ action: a, scope: { kind: "GLOBAL" }, via_role: role })) }),
    "GET /production/line-board": () => json({ items: [{ line_id: LINE, line_code: "SYN-L", line_title_fa: "خط ساختگی یک", shift_instance_id: TODAY_SHIFT, work_batch_id: null, batch_no: null, serial_number: null, batch_operation_id: null, opc_operation_id: null, operation_title_fa: null, wip_ready_qty: 0, out_qty: 0, earned_standard_person_min: null, standard_state: "NOT_DECIDED", open_downtime_count: 0 }], as_of: NOW, truncated: false }),
    "GET /production/shifts": (c) => page([shift(), waiting(21, 1), waiting(20, 2)].filter((x) => !c.params.get("status") || x.status === c.params.get("status"))),
    [`GET ${PATH}`]: () => json(choice()),
    [`POST ${PATH}`]: () => json(shift({ supervisor_user_id: MATE, row_version: 5 })),
    ...routes,
  };
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const [raw = "", query = ""] = url.split("?");
    const c: Call = { method: init?.method ?? "GET", path: raw.replace("/api/v1", ""), params: new URLSearchParams(query), body: typeof init?.body === "string" ? JSON.parse(init.body) : null, headers: Object.fromEntries(new Headers(init?.headers).entries()) };
    calls.push(c);
    return Promise.resolve(base[`${c.method} ${c.path}`]?.(c) ?? page([]));
  }));
  window.location.hash = "#/production/supervisor";
  render(<QueryClientProvider client={createQueryClient()}><App /></QueryClientProvider>);
  return calls;
}
const posts = (calls: Call[]) => calls.filter((c) => c.method === "POST");
beforeEach(() => { document.cookie = "csrftoken=syn-csrf-token; path=/"; });
afterEach(() => { vi.unstubAllGlobals(); forgetIntents(); });

async function open() {
  const user = userEvent.setup();
  await user.click(await screen.findByTestId("standin-open"));
  await screen.findByTestId("standin-candidate-option");
  return user;
}

describe("page 28, an absent supervisor", () => {
  it("is offered once for all waiting days, says what changes, and sends one request with the version and the reason", async () => {
    const calls = show("production_manager");
    const user = await open(); // one button, although two days wait
    expect(screen.getByTestId("standin-waiting").querySelectorAll("li")).toHaveLength(2);
    expect(screen.getByTestId("standin-waiting")).toHaveTextContent("منتظر از");
    expect(screen.getByTestId("standin-present")).toHaveTextContent("سرپرست غایب");
    expect(screen.getByTestId("standin-effect")).toHaveTextContent("دیگر این تحویل را تأیید نمی‌کند");
    await user.click(screen.getByTestId("standin-candidate-option"));
    expect(screen.getByTestId("step-go")).toBeDisabled(); // a reason is needed
    await user.type(screen.getByTestId("reason-input"), "دلیل ساختگی");
    await user.dblClick(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("سرپرست دوم به‌جای سرپرست غایب تحویل را بررسی می‌کند");
    expect(posts(calls)).toHaveLength(1);
    expect(posts(calls)[0]?.body).toEqual({ supervisor_user_id: MATE, reason: "دلیل ساختگی" });
    expect(posts(calls)[0]?.headers["if-match"]).toBe('"4"');
  });

  it("a lost answer goes out again with the same key", async () => {
    let n = 0;
    const calls = show("production_manager", { [`POST ${PATH}`]: () => { n += 1; return n === 1 ? Promise.reject(new TypeError("Failed to fetch")) : json(shift({ supervisor_user_id: MATE })); } });
    const user = await open();
    await user.click(screen.getByTestId("standin-candidate-option"));
    await user.type(screen.getByTestId("reason-input"), "دلیل ساختگی");
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("not-saved")).toHaveTextContent("ذخیره نشد");
    await user.click(screen.getByTestId("retry-same"));
    await screen.findByTestId("saved");
    const [x, y] = posts(calls);
    expect(y?.headers["idempotency-key"]).toBe(x?.headers["idempotency-key"]);
    expect(y?.body).toEqual(x?.body);
  });

  it("somebody was faster: the new state is shown first, then it goes with the new version", async () => {
    let version = 4;
    const calls = show("production_manager", {
      [`GET ${PATH}`]: () => json(choice({ row_version: version })),
      [`POST ${PATH}`]: (c) => { if (c.headers["if-match"]?.includes("4")) { version = 9; return refusal(412, "VERSION_CONFLICT"); } return json(shift({ supervisor_user_id: MATE, row_version: 10 })); },
    });
    const user = await open();
    await user.click(screen.getByTestId("standin-candidate-option"));
    await user.type(screen.getByTestId("reason-input"), "دلیل ساختگی");
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("changed")).toHaveTextContent("ثبت نشد");
    await waitFor(() => { expect(screen.getByTestId("look")).toBeEnabled(); });
    await user.click(screen.getByTestId("look"));
    await user.click(screen.getByTestId("step-go"));
    await screen.findByTestId("saved");
    expect(posts(calls).map((c) => c.headers["if-match"])).toEqual(['"4"', '"9"']);
  });

  it("the handover was decided meanwhile: nothing is asked any more", async () => {
    let over = false;
    show("production_manager", {
      [`GET ${PATH}`]: () => json(over ? choice({ waiting_handovers: [], candidates: [] }) : choice()),
      [`POST ${PATH}`]: () => { over = true; return refusal(409, "STATE_TRANSITION_NOT_ALLOWED", "NO_HANDOVER_WAITS"); },
    });
    const user = await open();
    await user.click(screen.getByTestId("standin-candidate-option"));
    await user.type(screen.getByTestId("reason-input"), "دلیل ساختگی");
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("gone-dialog")).toHaveTextContent("جایگزین لازم نیست");
  });

  it("two candidates with one name are told apart by the mark of the server (REV-1964)", async () => {
    const twin = (n: number, mark: string | null, name = "سرپرست دوم") => ({ user_id: id(n), display_name: name, name_mark: mark });
    const calls = show("production_manager", { [`GET ${PATH}`]: () => json(choice({ candidates: [twin(5, "syn.second"), twin(8, "syn.second2"), twin(9, null, "سرپرست سوم")] })) });
    const user = userEvent.setup();
    await user.click(await screen.findByTestId("standin-open"));
    await waitFor(() => { expect(screen.getAllByTestId("standin-candidate-option")).toHaveLength(3); });
    expect(screen.getAllByTestId("name-mark").map((x) => x.textContent)).toEqual(["syn.second", "syn.second2"]);
    await user.click(screen.getByText("syn.second2"));
    await user.type(screen.getByTestId("reason-input"), "دلیل ساختگی");
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent(/سرپرست دوم \(.syn\.second2.\) به‌جای سرپرست غایب/);
    expect(posts(calls)[0]?.body).toEqual({ supervisor_user_id: id(8), reason: "دلیل ساختگی" });
  });

  it("without another supervisor the page says what is missing", async () => {
    show("production_manager", { [`GET ${PATH}`]: () => json(choice({ candidates: [] })) });
    await userEvent.setup().click(await screen.findByTestId("standin-open"));
    expect(await screen.findByTestId("standin-candidate-empty")).toHaveTextContent("نقش سرپرست این خط");
    expect(screen.getByTestId("step-go")).toBeDisabled();
  });

  it("a supervisor is not offered it, and the names are not asked for", async () => {
    const calls = show("line_supervisor");
    expect((await screen.findAllByText(/با سرپرست روز کاری بعد آن است/)).length).toBeGreaterThan(0);
    expect(screen.queryByTestId("standin-open")).toBeNull();
    expect(calls.some((c) => c.path === PATH)).toBe(false);
  });
});
