// PHASE_07 / 07.5 UI tests: one key per intended action, numbers as typed, and the states
// of the pages, rendered through <App /> with a stubbed fetch. The flows on the real stack are in e2e/phase07.spec.ts.
// Every value is SYNTHETIC (SYN-…).
import { QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { App } from "./App";
import { ApiError } from "./api/client";
import { apiRequest } from "./api/http";
import type { Downtime } from "./api/phase05";
import type { MaintenanceOrder } from "./api/phase07";
import { todayTehranIso } from "./lib/jalali";
import { minutesFa, minutesInput, nextServiceOf, pieces, quantityFa, quantityInput, reason7, servicesAhead, stopMinutes } from "./lib/labels07";
import { finalAnswer, forgetIntents } from "./lib/useIntent";
import { createQueryClient } from "./queryClient";

const id = (n: number) => `a7000000-0000-7000-8000-${String(n).padStart(12, "0")}`;
const ME = id(1);
const NOW = new Date().toISOString();
const LINE = id(2);
const OP = id(3);
const ACT = id(4);
const SHIFT = id(5);
const ENTRY = id(6);
const OP2 = id(7);
const REASON = id(8);

interface Call { method: string; path: string; params: URLSearchParams; body: unknown; headers: Record<string, string> }
type Handler = (c: Call) => Response | Promise<Response>;

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": status >= 400 ? "application/problem+json" : "application/json", "X-Request-ID": id(99) } });
}
const problem = (status: number, code: string, reason?: string) => json({ type: "about:blank", title: code, status, code, message_fa: "خطای ساختگی", request_id: id(99), errors: reason ? [{ field: "", code: reason, message_fa: "" }] : [] }, status);
const page = (items: unknown[], as_of = new Date().toISOString()) => json({ items, page: { page_size: 100, next_cursor: null }, as_of });

function stub(actions: string[], routes: Record<string, Handler>, viaRole = "syn_role"): Call[] {
  const calls: Call[] = [];
  const base: Record<string, Handler> = {
    "GET /version": () => json({ api_version: "v1", contract_version: "0.19.0-draft", build_commit: "abcdef1234567", environment: "dev" }),
    "GET /auth/session": () => json({ session_handle: "s1", state: "ACTIVE", user_id: ME, created_at: NOW, last_seen_at: NOW, expires_at: NOW, mfa_verified_at: NOW, network_zone: "INTERNAL" }),
    "GET /me": () => json({ user: { user_id: ME, username: "syn.op", display_name: "اپراتور ساختگی", status: "ACTIVE", account_kind: "PERSON", network_policy: "ANY_WITH_MFA_OUTSIDE", mfa_enrolled: true, created_at: NOW, created_by: null, row_version: 1 }, roles: [], positions: [] }),
    "GET /me/permissions": () => json({ user_id: ME, computed_at: NOW, grants: actions.map((a) => ({ action: a, scope: { kind: "GLOBAL" }, via_role: viaRole })) }),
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
  return calls;
}
function renderAt(hash: string) {
  window.location.hash = hash;
  return render(<QueryClientProvider client={createQueryClient()}><App /></QueryClientProvider>);
}
beforeEach(() => { document.cookie = "csrftoken=syn-csrf-token; path=/"; });
afterEach(() => { vi.unstubAllGlobals(); forgetIntents(); });

const OPERATOR = ["production.activity.read", "production.activity.record", "production.ledger.reverse", "production.performance.read", "production.reason_code.read", "production.station.read"];
const item = (over: object = {}) => ({ batch_operation_id: OP, batch_no: "SYN-1", serial_number: "63001", operation_title_fa: "برش ساختگی", line_id: LINE, done_qty: 3, remaining_qty: 2, running_activity_id: ACT, start_blockers: [], ...over });
const entry = { entry_id: ENTRY, batch_operation_id: OP, batch_operation_row_version: 4, serial_number: "63001", operation_title_fa: "برش ساختگی", kind: "OUTPUT", qty: 2, occurred_at: NOW, reversed: false };
const work = (over: object = {}) => ({
  items: [item(), item({ batch_operation_id: OP2, running_activity_id: null, start_blockers: ["MATERIAL_NOT_ACCEPTED"] })],
  line: { line_id: LINE, code: "SYN-L", title_fa: "خط ساختگی" },
  shift: { shift_instance_id: SHIFT, business_date: "2026-12-23", planned_start_at: NOW, planned_end_at: NOW, status: "OPEN", corrected_by: "LINE", line_corrects_until: NOW },
  recent_entries: [entry], recent_truncated: false, server_time: NOW, offline_capture_allowed: false, truncated: false, ...over,
});
const activity = (state = "RUNNING") => ({ activity_id: ACT, batch_operation_id: OP, pass_kind: "FIRST", rework_order_id: null, state, participants: [], station_id: null, machine_id: null, started_at: NOW, closed_at: null, overlap_flag: false, warnings: [], row_version: 2 });
const posting = { transaction_id: "abcdef12-0000-7000-8000-000000000000", entries: [], batch_operation: { batch_operation_id: OP, row_version: 5 } };
const terminal = (over: Record<string, Handler> = {}, w: object = {}, state = "RUNNING"): Record<string, Handler> => ({
  "GET /production/terminal/my-work": () => json(work(w)),
  "GET /production/activities": (c) => page(c.params.get("state") === state ? [activity(state)] : []),
  "GET /production/reason-codes": () => page([{ reason_code_id: REASON, kind: "SCRAP", code: "SYN", title_fa: "علت ساختگی", outside_operator_control: false, needs_machine: false, status: "ACTIVE", row_version: 1 }]),
  ...over,
});
const OUT = `POST /production/activities/${ACT}/outputs`;
const posts = (calls: Call[]) => calls.filter((c) => c.method === "POST" && c.path !== "/production/command-outcome");
/** A handler that answers at once until `hold()`; from then on only after `release()` (a slow list, REV-1072). */
const slow = (h: Handler) => {
  let gate: Promise<void> | null = null;
  let open: () => void = () => undefined;
  return {
    handler: (async (c: Call) => { await (gate ?? undefined); return h(c); }) as Handler,
    hold: () => { gate = new Promise((r) => { open = r; }); },
    release: () => { gate = null; open(); },
  };
};
const noAlarm = () => { for (const t of ["changed", "gone-dialog"]) expect(screen.queryByTestId(t)).toBeNull(); };

describe("numbers and texts", () => {
  it("pieces: Persian, Arabic and Latin digits; everything else is refused, nothing is rounded", () => {
    expect(["۱۲", "١٢", " 12 "].map((x) => pieces(x))).toEqual([12, 12, 12]);
    expect(["", "0", "-1", "1.5", "۱٫۵", "1e3", "abc", "1000001", "123456789"].map((x) => pieces(x))).toEqual(Array(9).fill(null));
    expect(pieces("۰", 0)).toBe(0);
  });
  it("minutes stay decimal text", () => {
    expect(minutesInput("۴۵۰٫۵")).toBe("450.5");
    expect(minutesInput("x")).toBeNull();
    expect(minutesFa("12.3400")).toBe("۱۲٫۳");
    expect(minutesFa(null)).toBe("—");
  });
  it("stop minutes: overlapping stops count once, only from the start of the shift, an open stop until now", () => {
    const t = (hhmm: string) => `2026-12-23T${hhmm}:00Z`;
    expect(stopMinutes([{ started_at: t("05:00"), ended_at: t("06:10") }, { started_at: t("06:05"), ended_at: t("06:20") }, { started_at: t("07:50"), ended_at: null }], t("06:00"), t("08:00"))).toBe(30);
    expect(stopMinutes([], t("06:00"), t("08:00"))).toBe(0);
  });
});

describe("page 23, operator terminal", () => {
  it("without the permission nothing is asked from the server", async () => {
    const calls = stub([], terminal());
    renderAt("#/production/terminal");
    expect(await screen.findByTestId("terminal-page")).toHaveTextContent("دسترسی");
    expect(calls.some((c) => c.path.startsWith("/production"))).toBe(false);
  });

  it("shows the own work, the time of the data, and no SWU figure", async () => {
    stub(OPERATOR, terminal());
    renderAt("#/production/terminal");
    await waitFor(() => { expect(screen.getByTestId("tile-done")).toHaveTextContent("۳"); });
    expect(screen.getByTestId("kpi-target")).toHaveTextContent("تعیین نشده");
    expect(screen.getByTestId("data-time")).toHaveAttribute("data-stale", "no");
    expect(within(screen.getByTestId("recent-table")).getAllByRole("columnheader").map((x) => x.textContent)).toEqual(["زمان", "سریال", "عملیات", "خروجی سالم", "ضایعات", "توقف (دقیقه)", "وضعیت"]);
  });

  it("two taps are one request with one key; Persian digits arrive as a number", async () => {
    let answer: (r: Response) => void = () => undefined;
    const calls = stub(OPERATOR, terminal({ [OUT]: () => new Promise<Response>((r) => { answer = r; }) }));
    const user = userEvent.setup();
    renderAt("#/production/terminal");
    await waitFor(() => { expect(screen.getByTestId("do-output")).toBeEnabled(); });
    await user.click(screen.getByTestId("do-output"));
    await user.type(screen.getByTestId("pieces"), "۲");
    const go = screen.getByTestId("step-go");
    act(() => { go.click(); go.click(); });
    await waitFor(() => { expect(posts(calls)).toHaveLength(1); });
    expect(posts(calls)[0]?.body).toEqual({ good_qty: 2 });
    answer(json(posting, 201));
    expect(await screen.findByTestId("saved")).toHaveTextContent("ABCDEF12");
    await waitFor(() => { expect(screen.getByTestId("do-output")).toHaveFocus(); }); // back to where the person was
    expect(screen.queryByTestId("output-dialog")).toBeNull();
    expect(posts(calls)).toHaveLength(1);
  });

  it("no answer: «ذخیره نشد», the retry sends the same key and body; the next action gets a new key", async () => {
    let n = 0;
    const calls = stub(OPERATOR, terminal({ [OUT]: () => { n += 1; return n === 1 ? Promise.reject(new TypeError("Failed to fetch")) : json(posting, 201); } }));
    const user = userEvent.setup();
    renderAt("#/production/terminal");
    await waitFor(() => { expect(screen.getByTestId("do-output")).toBeEnabled(); });
    const send = async (q: string) => { await user.click(screen.getByTestId("do-output")); await user.type(screen.getByTestId("pieces"), q); await user.click(screen.getByTestId("step-go")); };
    await send("1");
    expect(await screen.findByTestId("not-saved")).toHaveTextContent("ذخیره نشد");
    expect(screen.queryByTestId("saved")).toBeNull();
    expect(screen.queryByTestId("pieces")).toBeNull(); // the number cannot be typed a second time
    await user.click(screen.getByTestId("retry-same"));
    await screen.findByTestId("saved");
    await waitFor(() => { expect(screen.getByTestId("do-output")).toBeEnabled(); });
    await send("2");
    await waitFor(() => { expect(posts(calls)).toHaveLength(3); });
    const [a, b, c] = posts(calls).map((x) => x.headers["idempotency-key"]);
    expect(a).toBeTruthy();
    expect(b).toBe(a);
    expect(c).not.toBe(a);
    expect(posts(calls)[1]?.body).toEqual({ good_qty: 1 });
  });

  it("a dialog closed without an answer leaves «ذخیره نشد» on the page until it is retried or dropped", async () => {
    stub(OPERATOR, terminal({ [OUT]: () => Promise.reject(new TypeError("Failed to fetch")) }));
    const user = userEvent.setup();
    const { unmount } = renderAt("#/production/terminal");
    await waitFor(() => { expect(screen.getByTestId("do-output")).toBeEnabled(); });
    await user.click(screen.getByTestId("do-output"));
    await user.type(screen.getByTestId("pieces"), "1");
    await user.click(screen.getByTestId("step-go"));
    await screen.findByTestId("not-saved");
    await user.keyboard("{Escape}");
    expect(screen.queryByTestId("output-dialog")).toBeNull();
    expect(screen.getByTestId("not-saved")).toBeInTheDocument();
    expect(screen.getByTestId("do-output")).toBeDisabled();
    // the server cannot be asked: nothing new can be recorded, not even after signing in again (another mount)
    await user.click(screen.getByTestId("abandon"));
    expect(await screen.findByTestId("stuck")).toHaveTextContent("ثبت تازه ممکن نیست");
    expect(screen.getByTestId("do-output")).toBeDisabled();
    unmount();
    renderAt("#/production/terminal");
    expect(await screen.findByTestId("not-saved")).toHaveTextContent("۱ عدد خروجی سالم");
    expect(await screen.findByTestId("do-output")).toBeDisabled();
  });

  const lose = async (outcome: Handler, over: Record<string, Handler> = {}) => {
    const calls = stub(OPERATOR, terminal({ [OUT]: () => Promise.reject(new TypeError("Failed to fetch")), "POST /production/command-outcome": outcome, ...over }));
    const user = userEvent.setup();
    renderAt("#/production/terminal");
    await waitFor(() => { expect(screen.getByTestId("do-output")).toBeEnabled(); });
    await user.click(screen.getByTestId("do-output"));
    await user.type(screen.getByTestId("pieces"), "1");
    await user.click(screen.getByTestId("step-go"));
    await screen.findByTestId("not-saved");
    return { calls, user };
  };

  it("«رها کردن» asks the server about the key, reads the lists again and says what was recorded", async () => {
    let reads = 0;
    const { calls, user } = await lose(() => json({ state: "RECORDED", as_of: NOW }), { "GET /production/terminal/my-work": () => { reads += 1; return json(work(reads === 1 ? {} : { items: [item({ done_qty: 4, remaining_qty: 1 })] })); } });
    await user.click(screen.getByTestId("abandon"));
    expect(await screen.findByTestId("dropped")).toHaveTextContent("ثبت شده بود؛ دوباره ثبت نکنید");
    expect(screen.getByTestId("tile-done")).toHaveTextContent("۴"); // already there when recording opens again
    expect(screen.queryByTestId("output-dialog")).toBeNull();
    expect(screen.getByTestId("do-output")).toBeEnabled();
    expect(calls.find((c) => c.path === "/production/command-outcome")?.headers["idempotency-key"]).toBe(posts(calls)[0]?.headers["idempotency-key"]);
  });

  it("«رها کردن» waits while the server still works on it, and while a list cannot be read", async () => {
    let state = "IN_PROGRESS";
    let broken = false;
    const { user } = await lose(() => json({ state, as_of: NOW }), { "GET /production/terminal/my-work": () => (broken ? problem(503, "UNAVAILABLE") : json(work())) });
    await user.click(screen.getByTestId("abandon"));
    expect(await screen.findByTestId("stuck")).toHaveTextContent("هنوز روی همین ثبت کار می‌کند");
    state = "NOT_RECORDED";
    broken = true;
    await user.click(screen.getByTestId("abandon"));
    await waitFor(() => { expect(screen.getByTestId("stuck")).toHaveTextContent("جواب نمی‌دهد"); }, { timeout: 8000 });
    expect(screen.getByTestId("do-output")).toBeDisabled();
    broken = false;
    await user.click(screen.getByTestId("abandon"));
    expect(await screen.findByTestId("dropped", {}, { timeout: 8000 })).toHaveTextContent("ثبت نشده است");
  }, 25_000);

  it("429, 401 and a CSRF refusal on the retry are not the last word: the key stays until one is", async () => {
    const answers = [() => problem(429, "RATE_LIMITED"), () => problem(401, "AUTHENTICATION_REQUIRED"), () => problem(403, "CSRF_FAILED"), () => json(posting, 201)];
    let n = -1;
    const { calls, user } = await lose(() => json({ state: "RECORDED", as_of: NOW }), { [OUT]: () => { n += 1; return n === 0 ? Promise.reject(new TypeError("Failed to fetch")) : (answers[n - 1] ?? answers[0])?.() ?? problem(500, "X"); } });
    for (let i = 2; i <= 5; i += 1) {
      const again = await screen.findByTestId("retry-same");
      await waitFor(() => { expect(again).toBeEnabled(); });
      expect(screen.getByTestId("do-output")).toBeDisabled();
      await user.click(screen.getByTestId("retry-same"));
      await waitFor(() => { expect(posts(calls)).toHaveLength(i); });
    }
    expect(await screen.findByTestId("saved")).toBeInTheDocument();
    expect(new Set(posts(calls).map((c) => c.headers["idempotency-key"])).size).toBe(1);
  });

  it("a pause and a reversal are «saved» right after the answer; the slow lists raise no «changed meanwhile»", async () => {
    let paused = false;
    let reversed = false;
    const lists = slow(() => json(work({ recent_entries: [{ ...entry, batch_operation_row_version: reversed ? 9 : 4, reversed }] })));
    const reasons = page([{ reason_code_id: REASON, kind: "PAUSE", code: "SYN", title_fa: "علت ساختگی", outside_operator_control: false, needs_machine: false, status: "ACTIVE", row_version: 1 }]);
    stub(OPERATOR, terminal({
      "GET /production/reason-codes": () => reasons.clone(),
      "GET /production/terminal/my-work": lists.handler,
      "GET /production/activities": (c) => page(c.params.get("state") === (paused ? "PAUSED" : "RUNNING") ? [{ ...activity(paused ? "PAUSED" : "RUNNING"), row_version: paused ? 3 : 2 }] : []),
      [`POST /production/activities/${ACT}/pause`]: () => { paused = true; lists.hold(); return json({ ...activity("PAUSED"), row_version: 3 }); },
      [`POST /production/ledger-entries/${ENTRY}/reverse`]: () => { reversed = true; lists.hold(); return json(posting, 201); },
    }));
    const user = userEvent.setup();
    renderAt("#/production/terminal");
    await waitFor(() => { expect(screen.getByTestId("do-pause")).toBeEnabled(); });
    await user.click(screen.getByTestId("do-pause"));
    await user.click(await screen.findByTestId("reason-choice-option"));
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("توقف ثبت شد");
    noAlarm();
    expect(screen.queryByTestId("pause-dialog")).toBeNull();
    expect(screen.getByTestId("recent-fix")).toBeDisabled(); // the lists are not fresh yet
    expect(screen.getByTestId("terminal-page")).toHaveTextContent("ثبت شد؛ فهرست‌ها تازه می‌شود");
    lists.release();
    await waitFor(() => { expect(screen.getByTestId("recent-fix")).toBeEnabled(); });
    await user.click(screen.getByTestId("recent-fix"));
    await user.type(screen.getByTestId("reason-input"), "دلیل ساختگی");
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("برگشت خورد");
    noAlarm();
    lists.release();
    await waitFor(() => { expect(screen.getByTestId("do-output")).toBeInTheDocument(); });
    noAlarm();
  });

  it("the own change that a refresh shows before the answer is not «somebody else»", async () => {
    let reversed = false;
    let answer: (r: Response) => void = () => undefined;
    stub(OPERATOR, terminal({
      "GET /production/terminal/my-work": () => json(work({ recent_entries: [{ ...entry, batch_operation_row_version: reversed ? 9 : 4, reversed }] })),
      [`POST /production/ledger-entries/${ENTRY}/reverse`]: () => { reversed = true; return new Promise<Response>((r) => { answer = r; }); },
    }));
    const user = userEvent.setup();
    renderAt("#/production/terminal");
    await waitFor(() => { expect(screen.getByTestId("recent-fix")).toBeEnabled(); });
    await user.click(screen.getByTestId("recent-fix"));
    await user.type(screen.getByTestId("reason-input"), "دلیل ساختگی");
    await user.click(screen.getByTestId("step-go"));
    await user.click(screen.getByTestId("refresh"));
    expect(await screen.findByTestId("gone-dialog")).toHaveTextContent("در حال ارسال");
    expect(screen.getByTestId("gone-dialog")).not.toHaveTextContent("دوباره برگردانده نمی‌شود");
    answer(json(posting, 201));
    expect(await screen.findByTestId("saved")).toHaveTextContent("برگشت خورد");
    expect(screen.queryByTestId("gone-dialog")).toBeNull();
  });

  it("which answer is final", () => {
    const e = (status: number, code: string) => new ApiError({ kind: "problem", status, code });
    const lost = new ApiError({ kind: "network", status: null });
    for (const x of [lost, new TypeError("x"), e(500, "INTERNAL"), e(429, "RATE_LIMITED"), e(401, "AUTHENTICATION_REQUIRED"), e(403, "PASSWORD_CHANGE_REQUIRED"), e(409, "IDEMPOTENCY_IN_PROGRESS")]) expect([finalAnswer(x, false), finalAnswer(x, true)]).toEqual([false, false]);
    for (const x of [e(403, "ACCESS_DENIED"), e(401, "MFA_REQUIRED"), e(422, "IDEMPOTENCY_KEY_REUSED")]) expect([finalAnswer(x, false), finalAnswer(x, true)]).toEqual([true, false]);
    for (const x of [e(409, "CONFLICT"), e(412, "VERSION_CONFLICT"), e(400, "VALIDATION_FAILED"), e(404, "NOT_FOUND")]) expect([finalAnswer(x, false), finalAnswer(x, true)]).toEqual([true, true]);
  });

  it("a request that is never answered ends after its time limit", async () => {
    vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(() => undefined)));
    await expect(apiRequest("/x", (v): v is unknown => v !== null, { timeoutMs: 20 })).rejects.toMatchObject({ kind: "network", code: "TIMEOUT" });
  });

  it("a colleague recorded meanwhile: 412, the figures before and now, and only a new «yes» sends the new version", async () => {
    let version = 4;
    const calls = stub(OPERATOR, terminal({
      "GET /production/terminal/my-work": () => json(work({ items: [item(version === 4 ? {} : { done_qty: 5, remaining_qty: 0 })], recent_entries: [{ ...entry, batch_operation_row_version: version }] })),
      [`POST /production/ledger-entries/${ENTRY}/reverse`]: (c) => { version = 9; return c.headers["if-match"] === '"9"' ? json(posting, 201) : problem(412, "VERSION_CONFLICT"); },
    }));
    const user = userEvent.setup();
    renderAt("#/production/terminal");
    await waitFor(() => { expect(screen.getByTestId("recent-fix")).toBeEnabled(); });
    await user.click(screen.getByTestId("recent-fix"));
    await user.type(screen.getByTestId("reason-input"), "اشتباه ساختگی");
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("changed")).toHaveTextContent("سالم این عملیات: قبلاً ۳، حالا ۵");
    expect(screen.queryByTestId("step-go")).toBeNull();
    await user.click(screen.getByTestId("look"));
    expect(screen.getByTestId("reason-input")).toHaveValue("اشتباه ساختگی");
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("برگشت خورد");
    expect(posts(calls).map((c) => c.headers["if-match"])).toEqual(['"4"', '"9"']);
  });

  it("the reason of a button that is off is written on the page, not only in a tooltip", async () => {
    stub(OPERATOR, terminal({}, { items: [item({ running_activity_id: null })] }, "NONE"));
    renderAt("#/production/terminal");
    expect(await screen.findByText("اول کاری را شروع کنید.", { selector: "[data-testid=pad-why]" })).toBeVisible();
  });

  it("a refusal is said in Persian, is not «ذخیره نشد», and ends the intent", async () => {
    const calls = stub(OPERATOR, terminal({ [OUT]: () => problem(409, "STATE_CONFLICT", "OUTPUT_EXCEEDS_INPUT") }));
    const user = userEvent.setup();
    renderAt("#/production/terminal");
    await waitFor(() => { expect(screen.getByTestId("do-output")).toBeEnabled(); });
    await user.click(screen.getByTestId("do-output"));
    await user.type(screen.getByTestId("pieces"), "9");
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByText(new RegExp("از مرحله قبل رسیده"))).toBeInTheDocument();
    expect(screen.queryByTestId("not-saved")).toBeNull();
    await user.click(screen.getByTestId("step-go"));
    await waitFor(() => { expect(posts(calls)).toHaveLength(2); });
    expect(posts(calls)[0]?.headers["idempotency-key"]).not.toBe(posts(calls)[1]?.headers["idempotency-key"]);
  });

  it("offline: said at once, every action is off", async () => {
    stub(OPERATOR, terminal());
    renderAt("#/production/terminal");
    await waitFor(() => { expect(screen.getByTestId("do-output")).toBeEnabled(); });
    vi.spyOn(window.navigator, "onLine", "get").mockReturnValue(false);
    act(() => { window.dispatchEvent(new Event("offline")); });
    expect(await screen.findByTestId("offline-strip")).toHaveTextContent("ارتباط قطع است");
    for (const t of ["do-start", "do-output", "do-pause", "do-scrap", "do-close", "recent-fix"]) expect(screen.getByTestId(t)).toBeDisabled();
    expect(screen.getByTestId("data-time")).toHaveAttribute("data-stale", "yes");
  });

  it("two open works: the other one is chosen among the facts, and the panel follows (REV-2121)", async () => {
    stub(OPERATOR, terminal({}, { items: [item(), item({ batch_operation_id: OP2, serial_number: "63002", done_qty: 7, running_activity_id: id(61) })] }));
    const user = userEvent.setup();
    renderAt("#/production/terminal");
    const pick = within(await screen.findByTestId("work-facts")).getByLabelText("کارهای باز من");
    expect(within(pick).getAllByRole("option")).toHaveLength(2);
    await user.selectOptions(pick, OP2);
    expect(screen.getByTestId("tile-done")).toHaveTextContent("۷");
  });

  it("the note of a cut list stands outside the part that scrolls (REV-2127)", async () => {
    stub(OPERATOR, terminal({}, { recent_truncated: true }));
    renderAt("#/production/terminal");
    const note = await screen.findByTestId("recent-cut");
    expect(note).toHaveTextContent("فقط ۱۰۰ ثبت آخر");
    expect(note.closest(".p7scroll")).toBeNull();
  });

  it("work that cannot start is listed with its reason and cannot be chosen", async () => {
    stub(OPERATOR, terminal({}, { items: [item({ running_activity_id: null, start_blockers: ["MATERIAL_NOT_ACCEPTED"] })] }, "NONE"));
    const user = userEvent.setup();
    renderAt("#/production/terminal");
    await waitFor(() => { expect(screen.getByTestId("do-start")).toBeEnabled(); });
    await user.click(screen.getByTestId("do-start"));
    expect(screen.getByTestId("work-choice-option")).toBeDisabled();
    expect(screen.getByTestId("work-choice")).toHaveTextContent(reason7("MATERIAL_NOT_ACCEPTED"));
    expect(screen.getByTestId("step-go")).toBeDisabled();
  });

  it("help on another line: a paused work is not resumed here, and the page says who does; the own line still starts", async () => {
    const away = item({ start_blockers: ["LINE_NOT_OWN"] });
    const free = item({ batch_operation_id: OP2, running_activity_id: null });
    const user = userEvent.setup();
    stub(OPERATOR, terminal({}, { items: [away] }, "PAUSED"));
    const { unmount } = renderAt("#/production/terminal");
    await waitFor(() => { expect(screen.getByTestId("pad-why")).toHaveTextContent(reason7("LINE_NOT_OWN")); });
    expect(screen.getByTestId("do-start")).toBeDisabled();
    expect(screen.getByTestId("alerts")).toHaveTextContent(reason7("LINE_NOT_OWN"));
    expect(screen.getByTestId("do-close")).toBeEnabled(); // it is ended by whoever works on it
    unmount();
    stub(OPERATOR, terminal({}, { items: [away, free] }, "PAUSED"));
    renderAt("#/production/terminal");
    await waitFor(() => { expect(screen.getByTestId("do-start")).toBeEnabled(); });
    await user.click(screen.getByTestId("do-start"));
    expect(screen.getByTestId("resume-why")).toHaveTextContent(reason7("LINE_NOT_OWN"));
    expect(screen.getByTestId("step-go")).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "کار دیگری را شروع می‌کنم" }));
    expect(screen.getByTestId("work-choice-option")).toBeEnabled();
  });

  it("a running work on another line is counted and paused as always", async () => {
    stub(OPERATOR, terminal({}, { items: [item({ start_blockers: ["LINE_NOT_OWN"] })] }));
    renderAt("#/production/terminal");
    await waitFor(() => { expect(screen.getByTestId("do-output")).toBeEnabled(); });
    for (const t of ["do-pause", "do-scrap", "do-close"]) expect(screen.getByTestId(t)).toBeEnabled();
  });

  it("no line recorded: starting is off and says so", async () => {
    stub(OPERATOR, terminal({}, { items: [], line: null, shift: null, recent_entries: [] }, "NONE"));
    renderAt("#/production/terminal");
    await waitFor(() => { expect(screen.getByTestId("pad-why")).toHaveTextContent(reason7("PERSON_HAS_NO_LINE")); });
    expect(screen.getByTestId("do-start")).toBeDisabled();
  });

  it("the day is over and nobody handed the shift over: the page says that only the production manager corrects", async () => {
    stub(OPERATOR, terminal({}, { shift: { ...work().shift, corrected_by: "PRODUCTION_MANAGER" } }));
    renderAt("#/production/terminal");
    expect(await screen.findByText("روز این شیفت تمام شده و شیفت تحویل داده نشده است؛ اصلاح ثبت‌ها فقط با مدیر تولید است.")).toBeInTheDocument();
    expect(screen.queryByTestId("recent-fix")).toBeNull();
  });

  it("the own entry is reversed with its reason and version while the shift is open, not after it", async () => {
    const calls = stub(OPERATOR, terminal({ [`POST /production/ledger-entries/${ENTRY}/reverse`]: () => json(posting, 201) }));
    const user = userEvent.setup();
    const { unmount } = renderAt("#/production/terminal");
    await waitFor(() => { expect(screen.getByTestId("recent-fix")).toBeEnabled(); });
    await user.click(screen.getByTestId("recent-fix"));
    const dialog = screen.getByTestId("reverse-dialog");
    await user.type(within(dialog).getByRole("textbox"), "اشتباه ساختگی");
    await user.click(within(dialog).getByRole("button", { name: "برگرداندن این ثبت" }));
    await waitFor(() => { expect(posts(calls)).toHaveLength(1); });
    expect(posts(calls)[0]?.headers["if-match"]).toBe('"4"');
    expect(posts(calls)[0]?.body).toEqual({ reason: "اشتباه ساختگی" });
    unmount();
    stub(OPERATOR, terminal({}, { shift: { ...work().shift, status: "CLOSED", corrected_by: "PRODUCTION_MANAGER" } }));
    renderAt("#/production/terminal");
    await screen.findByTestId("recent-row");
    expect(screen.queryByTestId("recent-fix")).toBeNull();
    expect(screen.getByTestId("alerts")).toHaveTextContent("بسته؛ اصلاح ثبت‌ها فقط با مدیر تولید است");
  });

  it("no reasons approved yet: scrap cannot be recorded and the page says why", async () => {
    stub(OPERATOR, terminal({ "GET /production/reason-codes": () => page([]) }));
    const user = userEvent.setup();
    renderAt("#/production/terminal");
    await waitFor(() => { expect(screen.getByTestId("do-scrap")).toBeEnabled(); });
    await user.click(screen.getByTestId("do-scrap"));
    await user.type(await screen.findByTestId("pieces"), "1");
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("reason-choice-empty")).toBeInTheDocument();
    expect(screen.getByTestId("step-go")).toBeDisabled();
  });

  it("empty: nobody assigned to a line, no work, no shift", async () => {
    stub(OPERATOR, terminal({}, { items: [], line: null, shift: null, recent_entries: [] }, "NONE"));
    renderAt("#/production/terminal");
    expect(await screen.findByTestId("recent-empty")).toHaveTextContent("شیفت بازی");
    expect(screen.getByTestId("alerts")).toHaveTextContent("هیچ خطی وصل نیست");
    expect(screen.getByTestId("do-start")).toBeDisabled();
  });
});

// ------------------------------------------------------------------------------------------- page 28
const SUPERVISOR = ["production.batch.read", "production.shift.read", "production.shift.manage", "production.performance.read", "production.downtime.read", "production.downtime.record", "production.ledger.read", "production.ledger.reverse", "production.activity.read", "production.reason_code.read", "production.station.read"];
const VIEWER = ["production.batch.read", "production.performance.read"];
const TODAY = todayTehranIso(new Date());
const ago = (days: number) => todayTehranIso(new Date(Date.now() - days * 86_400_000));
const PREV = id(11);
const HANDOVER = id(12);
const M = [id(21), id(22)] as const;
const lineRow = (over: object = {}) => ({ line_id: LINE, line_code: "SYN-L", line_title_fa: "خط ساختگی", shift_instance_id: SHIFT, work_batch_id: id(13), batch_no: "SYN-1", serial_number: "63001", batch_operation_id: OP, opc_operation_id: id(14), operation_title_fa: "برش ساختگی", wip_ready_qty: 4, out_qty: 3, earned_standard_person_min: null, standard_state: "NO_STANDARD", open_downtime_count: 0, ...over });
const shiftOf = (over: object = {}) => ({ shift_instance_id: SHIFT, line_id: LINE, business_date: TODAY, shift_id: id(15), planned_start_at: new Date(Date.now() - 3_600_000).toISOString(), planned_end_at: new Date(Date.now() + 3_600_000).toISOString(), status: "OPEN", supervisor_user_id: ME, targets: [], handover_id: null, receiver_user_id: null, receiver_shift_instance_id: null, corrected_by: "LINE", line_corrects_until: new Date(Date.now() + 3_600_000).toISOString(), row_version: 7, ...over });
const perfRow = (n: 0 | 1, over: object = {}) => ({ member_id: M[n], display_label: `نفر ساختگی ${n === 0 ? "الف" : "ب"}`, opc_operation_id: id(14), operation_title_fa: "برش ساختگی", good_qty: n === 0 ? 1 : 9, scrap_qty: 0, rework_qty: 0, group_work: false, worked_person_min: "12.5", rework_person_min: "0", excluded_stop_min: "0", earned_standard_person_min: null, standard_state: "NO_STANDARD", ...over });
const handover = (over: object = {}) => ({ handover_id: HANDOVER, shift_instance_id: PREV, status: "SUBMITTED", wip_lines: [{ batch_operation_id: OP, batch_no: "SYN-1", serial_number: "63001", operation_title_fa: "برش ساختگی", ready_qty: 4, rework_open_qty: 0, qc_undecided_qty: 0, counted_qty: null }], open_downtime_ids: [], open_activity_ids: [], open_offline_conflict_count: 0, note: "", given_by: id(30), received_by: null, same_person: false, submitted_at: NOW, decided_at: null, row_version: 3, ...over });
const waitingDay = (over: object = {}) => shiftOf({ shift_instance_id: PREV, business_date: ago(1), status: "HANDOVER_PENDING", handover_id: HANDOVER, supervisor_user_id: id(30), receiver_user_id: ME, ...over });
const shiftList = (all: ReturnType<typeof shiftOf>[]): Handler => (c) => page(all.filter((x) => !c.params.get("status") || x.status === c.params.get("status")));
const supervisor = (over: Record<string, Handler> = {}): Record<string, Handler> => ({
  "GET /production/line-board": () => json({ items: [lineRow()], as_of: new Date().toISOString(), truncated: false }),
  "GET /production/shifts": shiftList([shiftOf(), waitingDay()]),
  [`GET /production/shifts/${SHIFT}/presence`]: () => json({ shift_instance_id: SHIFT, people: [{ member_id: M[0], display_label: "نفر ساختگی الف", present: null }, { member_id: M[1], display_label: "نفر ساختگی ب", present: null }], recorded_at: null, row_version: 7 }),
  [`GET /production/shifts/${SHIFT}/operator-performance`]: () => json({ shift_instance_id: SHIFT, rows: [perfRow(1), perfRow(0)], as_of: new Date().toISOString(), truncated: false }),
  [`GET /production/shift-handovers/${HANDOVER}`]: () => json(handover()),
  ...over,
});
const LINE2 = id(40);
const PAGE28 = "#/production/supervisor";

describe("page 28, line supervisor", () => {
  it("without the permission nothing is asked from the server", async () => {
    const calls = stub(["production.batch.read"], supervisor());
    renderAt(PAGE28);
    expect(await screen.findByTestId("supervisor-page")).toHaveTextContent("دسترسی");
    expect(calls.some((c) => c.path.startsWith("/production"))).toBe(false);
  });

  it("people are in the order of their names, not of a figure; no sorting, no export, no percent", async () => {
    stub(SUPERVISOR, supervisor());
    renderAt(PAGE28);
    const rows = await screen.findAllByTestId("person-row");
    expect(rows.map((r) => within(r).getByTestId("person-open").textContent.includes("الف"))).toEqual([true, false]);
    const table = screen.getByTestId("people-table");
    expect(table.querySelectorAll("th button, [aria-sort]")).toHaveLength(0);
    for (const t of ["kpi-output", "kpi-achieved"]) expect(screen.getByTestId(t)).toHaveTextContent("تعیین نشده");
    expect(screen.queryByRole("button", { name: /خروجی فایل|Excel|دانلود/ })).toBeNull();
  });

  it("two people of one name are told apart in the people list, their figures and the presence (REV-1964)", async () => {
    const twin = (n: number, mark: string | null) => ({ member_id: M[n], display_label: "علی رضایی", present: null, name_mark: mark });
    stub(SUPERVISOR, supervisor({
      [`GET /production/shifts/${SHIFT}/presence`]: () => json({ shift_instance_id: SHIFT, people: [twin(0, "a.rezaei"), twin(1, "ali.rezaei2")], recorded_at: null, row_version: 7 }),
      [`GET /production/shifts/${SHIFT}/operator-performance`]: () => json({ shift_instance_id: SHIFT, rows: [perfRow(0, { display_label: "علی رضایی" })], as_of: NOW, truncated: false }),
    }));
    const user = userEvent.setup();
    renderAt(PAGE28);
    await waitFor(() => { expect(screen.getAllByTestId("name-mark").map((x) => x.textContent).sort()).toEqual(["a.rezaei", "ali.rezaei2"]); });
    await user.click(screen.getByTestId("person-open")); // the one with figures
    expect(screen.getByTestId("person-dialog")).toHaveTextContent(/علی رضایی \(.a\.rezaei.\)/);
    await user.keyboard("{Escape}");
    await user.click(screen.getByTestId("presence-open"));
    expect(screen.getByRole("radiogroup", { name: /ali\.rezaei2/ })).toBeInTheDocument();
  });

  it("presence: only what was marked is sent, with the version of the shift", async () => {
    const calls = stub(SUPERVISOR, supervisor({ [`POST /production/shifts/${SHIFT}/presence`]: () => json({ shift_instance_id: SHIFT, entries: [{ member_id: M[1], present: false }], row_version: 8 }) }));
    const user = userEvent.setup();
    renderAt(PAGE28);
    await waitFor(() => { expect(screen.getByTestId("presence-open")).toBeEnabled(); });
    await user.click(screen.getByTestId("presence-open"));
    expect(screen.getByTestId("step-go")).toBeDisabled();
    await user.click(within(screen.getAllByTestId("presence-row")[1] as HTMLElement).getByLabelText("غایب"));
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("حضور ثبت شد");
    expect(posts(calls)).toHaveLength(1);
    expect(posts(calls)[0]?.body).toEqual({ entries: [{ member_id: M[1], present: false }] });
    expect(posts(calls)[0]?.headers["if-match"]).toContain("7");
  });

  it("handover of the day before: a differing count can only be disputed, and says so to the server", async () => {
    const calls = stub(SUPERVISOR, supervisor({ [`POST /production/shift-handovers/${HANDOVER}/dispute`]: () => json(handover({ status: "DISPUTED" })) }));
    const user = userEvent.setup();
    renderAt(PAGE28);
    await user.click(await screen.findByTestId("receive-open"));
    expect(await screen.findByTestId("receive-accept")).toBeEnabled();
    expect(screen.queryByTestId("same-person")).toBeNull();
    expect(screen.getByTestId("receive-dispute")).toBeDisabled();
    await user.type(await screen.findByTestId("receive-count"), "4");
    expect(screen.getByTestId("receive-accept")).toBeEnabled();
    await user.clear(screen.getByTestId("receive-count"));
    await user.type(screen.getByTestId("receive-count"), "۳");
    expect(screen.getByTestId("receive-accept")).toBeDisabled();
    await user.click(screen.getByTestId("receive-dispute"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("مغایرت");
    expect(posts(calls)[0]?.body).toEqual({ counts: [{ batch_operation_id: OP, counted_qty: 3 }], note: "" });
  });

  it("the own handover is «saved» right after the answer, while the list of shifts is slow (REV-1072)", async () => {
    let given = false;
    const now = slow((c) => shiftList([shiftOf(given ? { status: "HANDOVER_PENDING", row_version: 8, handover_id: HANDOVER } : {})])(c));
    const calls = stub(SUPERVISOR, supervisor({
      "GET /production/shifts": now.handler,
      [`GET /production/shift-handovers/${HANDOVER}`]: () => json(handover({ shift_instance_id: SHIFT })),
      [`POST /production/shifts/${SHIFT}/handover`]: () => { given = true; now.hold(); return json(handover({ shift_instance_id: SHIFT }), 201); },
    }));
    const user = userEvent.setup();
    renderAt("#/production/supervisor");
    await waitFor(() => { expect(screen.getByTestId("handover-open")).toBeEnabled(); });
    await user.click(screen.getByTestId("handover-open"));
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("شیفت تحویل داده شد");
    noAlarm();
    expect(screen.getByTestId("handover-open")).toBeDisabled();
    now.release();
    await waitFor(() => { expect(screen.getByTestId("supervisor-page")).not.toHaveTextContent("فهرست‌ها تازه می‌شود"); });
    noAlarm();
    expect(posts(calls)).toHaveLength(1);
  });

  it("four waiting days and an open stop: the stop is the first alert (REV-2122)", async () => {
    const days = [1, 2, 3, 4].map((n) => waitingDay({ shift_instance_id: id(70 + n), business_date: ago(n), handover_id: id(80 + n) }));
    stub(SUPERVISOR, supervisor({
      "GET /production/shifts": shiftList([shiftOf(), ...days]),
      "GET /production/downtimes": () => page([{ production_downtime_id: id(60), line_id: LINE, station_id: null, activity_id: null, reason_code_id: REASON, machine_downtime_id: null, started_at: NOW, ended_at: null, status: "OPEN", row_version: 1 }]),
    }));
    renderAt(PAGE28);
    await waitFor(() => { expect(screen.getAllByTestId("alert").filter((a) => a.textContent.includes("منتظر تأیید"))).toHaveLength(4); });
    await waitFor(() => { expect(screen.getAllByTestId("alert")[0]).toHaveTextContent("توقف باز"); });
  });

  it("the note of a cut list of people stands outside the part that scrolls (REV-2127)", async () => {
    stub(SUPERVISOR, supervisor({ [`GET /production/shifts/${SHIFT}/operator-performance`]: () => json({ shift_instance_id: SHIFT, rows: [perfRow(0)], as_of: NOW, truncated: true }) }));
    renderAt(PAGE28);
    const note = await screen.findByTestId("people-cut");
    expect(note).toHaveTextContent("همه ردیف‌ها نشان داده نشده‌اند");
    expect(note.closest(".p7scroll")).toBeNull();
  });

  it("who is not the supervisor of today's shift is not asked to receive", async () => {
    stub(SUPERVISOR, supervisor({ "GET /production/shifts": shiftList([shiftOf({ supervisor_user_id: id(31) }), waitingDay({ receiver_user_id: id(31) })]) }));
    renderAt(PAGE28);
    await screen.findByTestId("people-table");
    await waitFor(() => { expect(screen.getByTestId("alerts")).toHaveTextContent("تأیید"); });
    expect(screen.queryByTestId("receive-open")).toBeNull();
  });

  it("every waiting day is listed, the oldest first, and offered to its receiver only", async () => {
    const old = id(50), h2 = id(51);
    stub(SUPERVISOR, supervisor({
      "GET /production/shifts": shiftList([shiftOf({ supervisor_user_id: id(31) }), waitingDay({ receiver_user_id: id(31) }), waitingDay({ shift_instance_id: old, business_date: ago(2), handover_id: h2 })]),
      [`GET /production/shift-handovers/${h2}`]: () => json(handover({ handover_id: h2, note: "یادداشت روز قدیمی" })),
    }));
    const user = userEvent.setup();
    renderAt(PAGE28);
    await screen.findByTestId("receive-open");
    const days = screen.getAllByTestId("alert").filter((a) => a.textContent.includes("منتظر تأیید"));
    expect(days).toHaveLength(2);
    expect(days[0]).toHaveTextContent("با شماست");
    expect(days[1]).toHaveTextContent("با سرپرست روز کاری بعد");
    await user.click(screen.getByTestId("receive-open"));
    expect(await screen.findByText("یادداشت روز قدیمی")).toBeInTheDocument();
  });

  it("a stop that begins or ends now carries no time of the device; an earlier one is counted from the server's clock", async () => {
    const stopId = id(60);
    const server = Date.now() - 3_600_000; // the device is an hour fast
    const stopRow = (over: object = {}) => ({ production_downtime_id: stopId, line_id: LINE, station_id: null, activity_id: null, reason_code_id: REASON, machine_downtime_id: null, started_at: new Date(server).toISOString(), ended_at: null, status: "OPEN", row_version: 1, ...over });
    let open: object[] = [];
    const calls = stub(SUPERVISOR, supervisor({
      "GET /production/line-board": () => json({ items: [lineRow()], as_of: new Date(server).toISOString(), truncated: false }),
      "GET /production/reason-codes": () => page([{ reason_code_id: REASON, kind: "LINE_STOP", code: "SYN", title_fa: "علت ساختگی", outside_operator_control: true, needs_machine: false, status: "ACTIVE", row_version: 1 }]),
      "GET /production/downtimes": () => page(open),
      "POST /production/downtimes": () => { open = [stopRow()]; return json(stopRow(), 201); },
      [`POST /production/downtimes/${stopId}/resolve`]: () => { open = []; return json(stopRow({ status: "RESOLVED", ended_at: NOW })); },
    }));
    const user = userEvent.setup();
    renderAt(PAGE28);
    const start = async (minutes: string | null) => {
      await waitFor(() => { expect(screen.getByTestId("stop-open")).toBeEnabled(); });
      await user.click(screen.getByTestId("stop-open"));
      await user.click(await screen.findByTestId("reason-choice-option"));
      await user.click(screen.getByTestId("step-go"));
      if (minutes) { await user.clear(screen.getByTestId("stop-ago")); await user.type(screen.getByTestId("stop-ago"), minutes); }
      await user.click(screen.getByTestId("step-go"));
      expect(await screen.findByTestId("saved")).toHaveTextContent("توقف خط از ساعت");
    };
    await start(null);
    expect(posts(calls)[0]?.body).not.toHaveProperty("started_at");
    await user.click(await screen.findByTestId("stops-open"));
    await user.click(screen.getByTestId("stop-end"));
    await user.click(screen.getByTestId("step-go"));
    await waitFor(() => { expect(posts(calls)).toHaveLength(2); });
    expect(posts(calls)[1]?.body).toEqual({});
    await start("۱۰");
    const sent = Date.parse((posts(calls)[2]?.body as { started_at: string }).started_at);
    expect(Math.abs(sent - (server - 600_000))).toBeLessThan(60_000);
  });

  it("a stop whose reason is not decided yet is counted neither way, and that is said", async () => {
    const at = (min: number) => new Date(Date.now() - min * 60_000).toISOString();
    stub(SUPERVISOR, supervisor({
      "GET /production/shifts": shiftList([shiftOf({ planned_start_at: at(60) })]),
      "GET /production/reason-codes": () => page([{ reason_code_id: REASON, kind: "LINE_STOP", code: "SYN", title_fa: "علت ساختگی", outside_operator_control: null, needs_machine: false, status: "ACTIVE", row_version: 1 }]),
      "GET /production/downtimes": () => page([{ production_downtime_id: id(61), line_id: LINE, station_id: null, activity_id: null, reason_code_id: REASON, machine_downtime_id: null, started_at: at(30), ended_at: at(20), status: "RESOLVED", row_version: 2 }]),
    }));
    renderAt(PAGE28);
    await waitFor(() => { expect(screen.getByTestId("kpi-stopped")).toHaveTextContent("۱۰ دقیقه دیگر هنوز تعیین نشده"); });
  });

  it("a finished batch is found by its serial and corrected after the shift is closed (production manager)", async () => {
    const done = id(70);
    const calls = stub(SUPERVISOR, supervisor({
      "GET /production/shifts": shiftList([shiftOf({ status: "CLOSED" })]),
      "GET /production/line-board": () => json({ items: [lineRow({ work_batch_id: null, batch_operation_id: null, serial_number: null, batch_no: null, operation_title_fa: null, out_qty: 0 })], as_of: new Date().toISOString(), truncated: false }),
      "GET /production/batches": (c) => page(c.params.get("serial_number") === "777" ? [{ work_batch_id: done, batch_no: "SYN-9", serial_number: "63777", status: "PACKED" }] : []),
      [`GET /production/batches/${done}/ledger-entries`]: () => page([{ entry_id: ENTRY, batch_operation_id: OP, kind: "OUTPUT", qty: 2, reverses_entry_id: null, occurred_at: NOW, corrected_by: "PRODUCTION_MANAGER" }]),
      [`GET /production/batches/${done}/operations`]: () => json({ items: [{ batch_operation_id: OP, title_fa: "بسته‌بندی ساختگی", seq_label: "4", out_qty: 2, row_version: 5 }] }),
      [`POST /production/ledger-entries/${ENTRY}/reverse`]: () => json(posting, 201),
    }), "production_manager");
    const user = userEvent.setup();
    renderAt(PAGE28);
    await waitFor(() => { expect(screen.getByTestId("fix-open")).toBeEnabled(); });
    await user.click(screen.getByTestId("fix-open"));
    await user.type(await screen.findByTestId("fix-serial"), "۷۷۷");
    await user.click(await screen.findByTestId("fix-option"));
    await user.type(screen.getByTestId("fix-reason"), "شمارش آخر اشتباه");
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("برگشت خورد");
    expect(posts(calls)[0]?.headers["if-match"]).toBe('"5"');
  });

  it.each([
    ["line_supervisor", [true, false]],
    ["production_manager", [false, true]],
  ])("each entry says whose turn its correction is; %s cannot choose the other's", async (role, off) => {
    stub(SUPERVISOR, supervisor({
      "GET /production/batches": () => page([{ work_batch_id: id(70), batch_no: "SYN-9", serial_number: "63777", status: "IN_PROGRESS" }]),
      [`GET /production/batches/${id(70)}/ledger-entries`]: () => page([
        { entry_id: id(71), batch_operation_id: OP, kind: "OUTPUT", qty: 2, reverses_entry_id: null, occurred_at: "2026-12-22T08:00:00Z", corrected_by: "PRODUCTION_MANAGER" },
        { entry_id: id(72), batch_operation_id: OP, kind: "OUTPUT", qty: 3, reverses_entry_id: null, occurred_at: "2026-12-21T08:00:00Z", corrected_by: "LINE" },
      ]),
      [`GET /production/batches/${id(70)}/operations`]: () => json({ items: [{ batch_operation_id: OP, title_fa: "ساختگی", seq_label: "4", out_qty: 5, row_version: 5 }] }),
    }), role);
    const user = userEvent.setup();
    renderAt(PAGE28);
    await waitFor(() => { expect(screen.getByTestId("fix-open")).toBeEnabled(); });
    await user.click(screen.getByTestId("fix-open"));
    const options = await screen.findAllByTestId("fix-option");
    expect(options.map((o) => (o as HTMLInputElement).disabled)).toEqual(off);
    expect(screen.getAllByTestId("fix-who").map((x) => x.textContent)).toEqual(["اصلاح: فقط مدیر تولید", "اصلاح: اپراتور یا سرپرست خط"]);
  });

  it("a day nobody handed over: it can still be handed over, its entries are the production manager's", async () => {
    const calls = stub(SUPERVISOR, supervisor({
      "GET /production/shifts": shiftList([waitingDay({ status: "OPEN", handover_id: null, receiver_user_id: null, supervisor_user_id: ME, corrected_by: "PRODUCTION_MANAGER" })]),
      [`POST /production/shifts/${PREV}/handover`]: () => json(handover(), 201),
    }));
    const user = userEvent.setup();
    renderAt(PAGE28);
    expect(await screen.findByText(/هنوز تحویل داده نشده است؛ اول آن را تحویل دهید\. ثبت‌های آن روز را فقط مدیر تولید اصلاح می‌کند/)).toBeInTheDocument();
    await waitFor(() => { expect(screen.getByTestId("handover-open")).toBeEnabled(); });
    await user.click(screen.getByTestId("handover-open"));
    expect(screen.getByTestId("handover-dialog")).toHaveTextContent("ثبت‌های این شیفت را فقط مدیر تولید اصلاح می‌کند");
    await user.click(screen.getByTestId("step-go"));
    await screen.findByTestId("saved");
    expect(posts(calls)).toHaveLength(1);
  });

  it("the page opens on a line whose shift runs, and stays on it; rework time stands apart", async () => {
    stub(SUPERVISOR, supervisor({
      "GET /production/line-board": () => json({ items: [lineRow({ line_id: LINE2, line_title_fa: "خط بی‌شیفت", shift_instance_id: null }), lineRow()], as_of: new Date().toISOString(), truncated: false }),
      [`GET /production/shifts/${SHIFT}/operator-performance`]: () => json({ shift_instance_id: SHIFT, rows: [perfRow(0, { rework_person_min: "4" })], as_of: NOW, truncated: false }),
    }));
    const user = userEvent.setup();
    renderAt(PAGE28);
    expect(await screen.findByTestId("line-pick")).toHaveDisplayValue("خط ساختگی");
    await user.click(await screen.findByTestId("person-open"));
    expect(screen.getByTestId("person-rework")).toHaveTextContent("۴");
  });

  it("a refusal shows its reason in Persian and is not «ذخیره نشد»", async () => {
    stub(SUPERVISOR, supervisor({ [`POST /production/shifts/${SHIFT}/handover`]: () => problem(409, "CONFLICT", "STATE_NOT_ALLOWED") }));
    const user = userEvent.setup();
    renderAt(PAGE28);
    await waitFor(() => { expect(screen.getByTestId("handover-open")).toBeEnabled(); });
    await user.click(screen.getByTestId("handover-open"));
    await user.click(screen.getByTestId("step-go"));
    expect(await within(screen.getByTestId("handover-dialog")).findByRole("alert")).toHaveTextContent("در وضعیت کنونی این اقدام مجاز نیست");
    expect(screen.queryByTestId("not-saved")).toBeNull();
  });

  it("management: figures through the line board; shift, presence and stops are not asked, nothing can be recorded", async () => {
    const calls = stub(VIEWER, supervisor());
    renderAt(PAGE28);
    expect(await screen.findAllByTestId("person-row")).toHaveLength(2);
    expect(document.querySelector('nav a[href="#/production/supervisor"]')).not.toBeNull(); // REV-1061
    for (const t of ["handover-open", "presence-open", "stop-open", "fix-open"]) expect(screen.getByTestId(t)).toBeDisabled();
    expect(calls.filter((c) => c.path.startsWith("/production")).map((c) => c.path).filter((x) => !/line-board|operator-performance/.test(x))).toEqual([]);
  });

  it("error and empty: the board cannot be read; no line and no shift", async () => {
    stub(SUPERVISOR, supervisor({ "GET /production/line-board": () => problem(500, "INTERNAL") }));
    const { unmount } = renderAt(PAGE28);
    expect((await screen.findAllByTestId("state-error", {}, { timeout: 8000 })).length).toBeGreaterThan(0);
    unmount();
    stub(SUPERVISOR, supervisor({ "GET /production/line-board": () => json({ items: [], as_of: new Date().toISOString(), truncated: false }) }));
    renderAt(PAGE28);
    await waitFor(() => { expect(screen.getByTestId("fact-line")).toHaveTextContent("خطی برای شما ثبت نشده"); });
    expect(screen.getByTestId("people-empty")).toBeInTheDocument();
  }, 15_000);
});

// ------------------------------------------------------------------------------------------- page 22
const MANAGER = ["production.batch.read", "production.activity.read", "production.station.read", "production.downtime.read", "production.reason_code.read", "maintenance.machine.read", "planning.capacity.read", "planning.scenario.manage"];
const STATION = id(41);
const MACHINE = id(42);
const PAGE22 = "#/production/lines";
const lines = (over: Record<string, Handler> = {}): Record<string, Handler> => ({
  "GET /production/line-board": () => json({ items: [lineRow({ line_id: LINE2, line_title_fa: "خط ساختگی دو", shift_instance_id: null, work_batch_id: null, batch_no: null, serial_number: null, batch_operation_id: null, opc_operation_id: null, operation_title_fa: null, wip_ready_qty: 0, out_qty: 0 }), lineRow({ line_title_fa: "خط ساختگی یک" })], as_of: new Date().toISOString(), truncated: false }),
  "GET /production/activities": (c) => page(c.params.get("state") === "RUNNING" ? [{ ...activity(), participants: [{ member_id: M[0], from_at: NOW, to_at: null }, { member_id: M[1], from_at: NOW, to_at: NOW }], station_id: STATION, machine_id: MACHINE }] : []),
  "GET /production/stations": () => page([{ station_id: STATION, line_id: LINE, code: "S1", title_fa: "ایستگاه ساختگی", status: "ACTIVE", row_version: 1 }, { station_id: id(43), line_id: LINE, code: "S2", title_fa: "ایستگاه ساختگی ۲", status: "ACTIVE", row_version: 1 }]),
  "GET /production/downtimes": () => page([{ production_downtime_id: id(44), line_id: LINE2, station_id: null, activity_id: null, reason_code_id: REASON, machine_downtime_id: null, started_at: NOW, ended_at: null, status: "OPEN", row_version: 1 }]),
  "GET /maintenance/machines": () => page([{ machine_id: MACHINE, code: "SYN-M", title_fa: "ماشین ساختگی", resource_class_id: id(45), home_line_id: LINE, shared: true, slots_approved: 1, slots_proposed: null, status: "IN_SERVICE", row_version: 1 }]),
  "GET /planning/capacity/available": () => json({ first_day: TODAY, last_day: TODAY, basis: "APPROVED", lines: [], persons: [{ member_id: M[0], line_id: LINE, days: [{ date: TODAY, minutes: "450" }] }, { member_id: M[1], line_id: LINE, days: [{ date: TODAY, minutes: null }] }], machines: [], problems: [] }),
  ...over,
});
const bar = (name: string) => screen.getByRole("progressbar", { name });

describe("page 22, production lines", () => {
  it("without the permission nothing is asked from the server", async () => {
    const calls = stub(["production.activity.read"], lines());
    renderAt(PAGE22);
    expect(await screen.findByTestId("lines-page")).toHaveTextContent("دسترسی");
    expect(calls.some((c) => c.path.startsWith("/production"))).toBe(false);
  });

  it("states come from what is recorded: a stopped line first, only present people count, no invented percent", async () => {
    stub(MANAGER, lines());
    renderAt(PAGE22);
    await waitFor(() => { expect(bar("خط ساختگی یک")).toHaveAttribute("aria-valuenow", "50"); });
    const rows = screen.getAllByTestId("line-row");
    expect(rows[0]).toHaveTextContent("خط ساختگی دو");
    expect(rows[0]).toHaveTextContent("خط متوقف");
    expect(rows[1]).toHaveTextContent("۱ نفر / ماشین ساختگی");
    expect(rows[1]).toHaveTextContent("در حال انجام");
    expect(bar("خط ساختگی دو")).not.toHaveAttribute("aria-valuenow"); // a line without stations has no figure
    for (const t of ["kpi-output", "kpi-achieved", "fact-load"]) expect(screen.getByTestId(t)).toHaveTextContent("تعیین نشده");
    expect(screen.getByTestId("kpi-stopped")).toHaveTextContent("و ۱ توقف کل خط");
    expect(screen.getByTestId("move-open")).toHaveAttribute("href", "#/planning/scenarios");
  });

  it("more lines than bars: the panel says how many are left out, the table has every one", async () => {
    const many = [1, 2, 3, 4, 5].map((n) => lineRow({ line_id: id(400 + n), line_title_fa: `خط ساختگی ${String(n)}`, batch_operation_id: id(500 + n) }));
    stub(MANAGER, lines({ "GET /production/line-board": () => json({ items: many, as_of: NOW, truncated: false }) }));
    renderAt(PAGE22);
    expect(await screen.findAllByTestId("line-row")).toHaveLength(5);
    expect(screen.getByTestId("resources-sub")).toHaveTextContent("۳ خط از ۵ خط، بقیه در جدول");
  });

  it("every open stop and every machine that is down is an alert of its own, none is left out (REV-1961)", async () => {
    const stop = (n: number) => ({ production_downtime_id: id(440 + n), line_id: LINE2, station_id: null, activity_id: null, reason_code_id: REASON, machine_downtime_id: null, started_at: NOW, ended_at: null, status: "OPEN", row_version: 1 });
    const machine = (n: number) => ({ machine_id: id(420 + n), code: "SYN-M", title_fa: `ماشین خراب ${String(n)}`, resource_class_id: id(45), home_line_id: LINE, shared: false, slots_approved: 1, slots_proposed: null, status: "DOWN", row_version: 1 });
    stub(MANAGER, lines({ "GET /production/downtimes": () => page([1, 2, 3, 4, 5].map(stop)), "GET /maintenance/machines": () => page([1, 2, 3].map(machine)) }));
    renderAt(PAGE22);
    await waitFor(() => { expect(screen.getAllByTestId("alert")).toHaveLength(9); }); // and the line without a shift
    expect(screen.getByTestId("alerts-count")).toHaveTextContent("۹ مورد");
    expect(screen.getByTestId("alerts")).toHaveTextContent("ماشین خراب 3 متوقف است");
    expect(screen.getByTestId("fact-down")).toHaveTextContent("۳ ماشین؛ نام‌ها در هشدارها"); // the names would push the panel out of its room
  });

  it("a day without an approved calendar is said, not counted as zero", async () => {
    stub(MANAGER, lines());
    renderAt(PAGE22);
    await waitFor(() => { expect(screen.getByTestId("fact-capacity")).toHaveTextContent("بدون تقویم تأییدشده"); });
  });

  it("who may read the board only: the rest is «—» and is not asked", async () => {
    const calls = stub(["production.batch.read"], lines());
    renderAt(PAGE22);
    expect(await screen.findAllByTestId("line-row")).toHaveLength(2);
    expect(bar("ماشین آماده")).not.toHaveAttribute("aria-valuenow");
    expect(screen.getByTestId("move-open")).toBeDisabled();
    expect(calls.filter((c) => /^.(production|maintenance|planning)/.test(c.path)).every((c) => c.path === "/production/line-board")).toBe(true);
  });

  it("empty and error", async () => {
    stub(MANAGER, lines({ "GET /production/line-board": () => json({ items: [], as_of: NOW, truncated: false }) }));
    const { unmount } = renderAt(PAGE22);
    expect(await screen.findByTestId("lines-empty")).toHaveTextContent("حوزه شما");
    unmount();
    stub(MANAGER, lines({ "GET /production/line-board": () => problem(500, "INTERNAL") }));
    renderAt(PAGE22);
    expect((await screen.findAllByTestId("state-error", {}, { timeout: 8000 })).length).toBeGreaterThan(0);
  }, 15_000);
});

// ------------------------------------------------------------------------------------------- page 48
const HALL = "#/production/hall-board";
const hallLine = (n: number, over: object = {}) => ({ line_code: `SYN-${String(n)}`, line_title_fa: `خط ساختگی ${String(n)}`, state: "RUNNING", achievement_percent: null, achievement_state: "NOT_DECIDED", alert_codes: [], ...over });
const hall = (lineList: object[], over: Record<string, Handler> = {}, end: string | null = new Date(Date.now() + 3_600_000).toISOString()): Record<string, Handler> => ({
  "GET /production/public-board": () => json({ business_date: TODAY, shift_title_fa: "شیفت ساختگی", shift_start_at: NOW, shift_end_at: end, lines: lineList, as_of: new Date().toISOString(), truncated: false }),
  ...over,
});
const BOARD = ["production.public_board.read", "production.shift.read"];

describe("page 48, hall board", () => {
  it("without the permission nothing is asked from the server", async () => {
    const calls = stub(["production.batch.read"], hall([]));
    renderAt(HALL);
    expect(await screen.findByTestId("state-forbidden")).toBeInTheDocument();
    expect(calls.some((c) => c.path.startsWith("/production"))).toBe(false);
  });

  it("four lines a page, no percent, the alert in words, what is left of the shift by the clock of the server", async () => {
    const calls = stub(BOARD, hall([hallLine(1, { state: "STOPPED", alert_codes: ["STOP_OPEN", "MACHINE_DOWN"] }), ...[2, 3, 4, 5].map((n) => hallLine(n))]));
    const user = userEvent.setup();
    renderAt(HALL);
    expect(await screen.findAllByTestId("hall-line")).toHaveLength(4);
    expect(screen.getByTestId("hall-alert")).toHaveTextContent("خط ساختگی 1توقف باز، خرابی ماشین");
    expect(screen.getByTestId("hall-page")).not.toHaveTextContent("٪");
    await waitFor(() => { expect(screen.getByTestId("kpi-left")).toHaveTextContent(/۰۰:۵۹|۰۱:۰۰/); });
    await user.click(within(screen.getByTestId("hall-pages")).getByRole("button", { name: "خط ۵" }));
    expect(screen.getAllByTestId("hall-line")).toHaveLength(1);
    expect(calls.filter((c) => c.path.startsWith("/production")).every((c) => c.path === "/production/public-board")).toBe(true); // REV-1064
  });

  it("the account of the hall screen opens on its board, wherever it starts, and asks for nothing else", async () => {
    const calls = stub(["production.public_board.read"], hall([hallLine(1)], {
      "GET /me": () => json({ user: { user_id: ME, username: "syn.hall", display_name: "نمایشگر ساختگی", status: "ACTIVE", account_kind: "DISPLAY", network_policy: "INTERNAL_ONLY", mfa_enrolled: false, created_at: NOW, created_by: null, row_version: 1 }, roles: [], positions: [] }),
    }));
    const { unmount } = renderAt("#/");
    expect(await screen.findByTestId("hall-line")).toBeInTheDocument();
    const asked = new Set(calls.map((c) => `${c.method} ${c.path}`));
    expect([...asked].filter((x) => !["GET /version", "GET /auth/session", "GET /me", "GET /me/permissions", "GET /production/public-board"].includes(x))).toEqual([]);
    // no entry of the menu and no link leads to another page (REV-1164)
    const links = () => [...document.querySelectorAll('a[href^="#/"]')].map((a) => a.getAttribute("href"));
    expect(links()).toEqual([HALL]);
    await userEvent.setup().click(screen.getByTestId("user-menu"));
    expect(screen.getByTestId("logout")).toBeInTheDocument();
    expect(links()).toEqual([HALL]);
    expect(screen.queryByTestId("global-search")).toBeNull();
    unmount();
    renderAt("#/status");
    expect(await screen.findByTestId("hall-line")).toBeInTheDocument();
    expect(document.title).toContain("تابلوی زنده سالن");
    await waitFor(() => { expect(window.location.hash).toBe(HALL); });
  });

  /** The browser as it is: the queries that match. */
  const browserIs = (...on: string[]) => { vi.stubGlobal("matchMedia", (q: string) => ({ matches: on.includes(q), media: q, addEventListener: () => undefined, removeEventListener: () => undefined })); };
  const FULL = "(display-mode: fullscreen)";
  const ROOM = "(min-width: 1000px) and (min-height: 500px)";
  const WALL_ROOM = "(min-width: 1280px) and (min-height: 560px), (min-width: 1080px) and (min-height: 1400px)";
  const wall = () => document.documentElement.classList.contains("p7wall");
  const DISPLAY = { "GET /me": () => json({ user: { user_id: ME, username: "syn.hall", display_name: "نمایشگر ساختگی", status: "ACTIVE", account_kind: "DISPLAY", network_policy: "INTERNAL_ONLY", mfa_enrolled: false, created_at: NOW, created_by: null, row_version: 1 }, roles: [], positions: [] }) };

  it("the wall layout: with F11 or a kiosk browser, always for the hall account, never in an ordinary window (REV-1221)", async () => {
    const lines = Array.from({ length: 9 }, (_, i) => hallLine(i + 1, { alert_codes: ["STOP_OPEN"] }));
    const at = async (over: Record<string, Handler>, ...on: string[]) => {
      browserIs(...on);
      stub(BOARD, hall(lines, over));
      const { unmount } = renderAt(HALL);
      await screen.findByTestId("hall-grid");
      const out = [wall(), screen.queryByTestId("full-screen") !== null, screen.queryByTestId("wall-logout") !== null, screen.getAllByTestId("hall-alert").length];
      unmount();
      expect(wall()).toBe(false); // the other pages have their menu
      return out;
    };
    expect(await at({}, ROOM, WALL_ROOM)).toEqual([false, true, false, 9]);
    expect(await at({}, ROOM, WALL_ROOM, FULL)).toEqual([true, false, false, 3]);
    expect(await at({}, FULL)).toEqual([false, false, false, 9]); // a phone
    expect(await at(DISPLAY, ROOM, WALL_ROOM)).toEqual([true, true, true, 3]);
    expect(await at(DISPLAY, ROOM)).toEqual([false, true, false, 9]); // a tablet
  });

  it("a stop and a broken machine come before a batch on quality hold, otherwise the order of the board (REV-2122)", async () => {
    stub(BOARD, hall([hallLine(1, { alert_codes: ["BATCH_ON_QUALITY_HOLD"] }), hallLine(2, { alert_codes: ["MACHINE_DOWN"] }), hallLine(3, { alert_codes: ["BATCH_ON_QUALITY_HOLD"] }), hallLine(4, { state: "STOPPED", alert_codes: ["STOP_OPEN"] })]));
    renderAt(HALL);
    expect((await screen.findAllByTestId("hall-alert")).map((x) => x.querySelector("strong")?.textContent)).toEqual([2, 4, 1, 3].map((n) => `خط ساختگی ${String(n)}`));
  });

  it("many lines are turned one page at a time; all alerts are in the list, their number in the head", async () => {
    const lines = Array.from({ length: 17 }, (_, i) => hallLine(i + 1, { alert_codes: i < 8 ? ["STOP_OPEN"] : [] }));
    stub(BOARD, hall(lines));
    const user = userEvent.setup();
    renderAt(HALL);
    expect(await screen.findByTestId("hall-range")).toHaveTextContent("۱ تا ۴ از ۱۷");
    expect(screen.getAllByTestId("hall-alert")).toHaveLength(8);
    expect(screen.getByTestId("hall-alerts-count")).toHaveTextContent("۸ خط");
    await user.click(screen.getByTestId("hall-prev"));
    expect(screen.getByTestId("hall-range")).toHaveTextContent("۱۷ از ۱۷");
    expect(screen.getAllByTestId("hall-line")).toHaveLength(1);
    await user.click(screen.getByTestId("hall-next"));
    expect(screen.getByTestId("hall-range")).toHaveTextContent("۱ تا ۴ از ۱۷");
  });

  it("shifts that end at different times have no common end; the wall is not told one", async () => {
    stub(BOARD, hall([hallLine(1)], {}, null));
    renderAt(HALL);
    await waitFor(() => { expect(screen.getByTestId("kpi-left")).toHaveTextContent("پایان مشترک ندارد"); });
  });

  it("full screen refused by the browser is said", async () => {
    stub(BOARD, hall([hallLine(1)]));
    const user = userEvent.setup();
    renderAt(HALL);
    await screen.findByTestId("hall-grid");
    const ask = vi.fn(() => Promise.reject(new TypeError("denied")));
    HTMLElement.prototype.requestFullscreen = ask;
    await user.click(screen.getByTestId("full-screen"));
    expect(await screen.findByTestId("full-refused")).toHaveTextContent("F11");
    expect(ask).toHaveBeenCalledOnce();
  });

  it("no line in the scope, and an error", async () => {
    stub(BOARD, hall([]));
    const { unmount } = renderAt(HALL);
    await waitFor(() => { expect(screen.getByTestId("hall-wall")).toHaveTextContent("خط فعالی در حوزه شما"); });
    unmount();
    stub(BOARD, hall([], { "GET /production/public-board": () => problem(500, "INTERNAL") }));
    renderAt(HALL);
    expect((await screen.findAllByTestId("state-error", {}, { timeout: 8000 })).length).toBeGreaterThan(0);
  }, 15_000);
});

// ------------------------------------------------------------------------------------------- page 51
const PAGE51 = "#/maintenance/machines";
const OFFICER51 = ["maintenance.machine.read", "maintenance.downtime.record", "maintenance.downtime.release", "maintenance.order.read", "maintenance.order.manage", "maintenance.instrument.read", "maintenance.instrument.manage"];
const JOB = id(61);
const TOOL = id(62);
const day = (n: number) => new Date(Date.parse(TODAY) + n * 86_400_000).toISOString().slice(0, 10);
const job = (over: Partial<MaintenanceOrder> = {}): MaintenanceOrder => ({ maintenance_order_id: JOB, order_no: "MO-SYN-1", machine_id: MACHINE, kind: "REPAIR", machine_downtime_id: null, due_on: null, description: "تعمیر ساختگی", status: "OPEN", spare_parts: [], opened_by: ME, opened_at: NOW, closed_at: null, result_note: null, cancellation_reason: null, row_version: 1, ...over });
const down51 = (over: Partial<Downtime> = {}): Downtime => ({ downtime_id: id(63), machine_id: MACHINE, kind: "PLANNED_SERVICE", reason_text: "ساختگی", reported_at: NOW, start_at: new Date(Date.now() + 2 * 86_400_000).toISOString(), estimated_recovery_at: null, actual_recovery_at: null, status: "OPEN", recorded_by: ME, row_version: 1, ...over });
const gauge = (over: object = {}) => ({ instrument_id: TOOL, instrument_no: "SYN-K1", title_fa: "کولیس ساختگی", calibration_valid_until: day(30), calibration_state: "VALID", certificate_state: "ATTACHED", status: "ACTIVE", row_version: 1, ...over });
const record = (over: object = {}) => ({ calibration_record_id: id(64), instrument_id: TOOL, calibrated_on: day(-10), valid_until: day(30), certificate_document_revision_id: null, certificate_state: "NONE", result: "PASS", recorded_by: ME, ...over });
const maint = (over: Record<string, Handler> = {}): Record<string, Handler> => ({
  "GET /maintenance/machines": () => page([{ machine_id: MACHINE, code: "SYN-M", title_fa: "ماشین ساختگی", resource_class_id: id(45), home_line_id: null, shared: true, slots_approved: 1, slots_proposed: null, status: "IN_SERVICE", row_version: 1 }]),
  "GET /maintenance/orders": (c) => page(c.params.get("status") === "OPEN" ? [job()] : []),
  "GET /maintenance/instruments": () => page([gauge()]),
  "GET /maintenance/units": () => json({ items: [{ code: "SYN_M", label_fa: "متر ساختگی" }] }),
  [`GET /maintenance/instruments/${TOOL}/calibrations`]: () => page([record()]),
  ...over,
});

describe("page 51, maintenance", () => {
  it("planned service: orders by their day and stops count once; a day that is over is late, a missing one is said", () => {
    const now = Date.now();
    const s = down51();
    const linked = job({ kind: "PLANNED_SERVICE", due_on: day(2), machine_downtime_id: s.downtime_id });
    expect(servicesAhead([linked], [s], TODAY, now)).toEqual({ soon: 1, late: 0, undated: 0 });
    expect(servicesAhead([job({ kind: "PLANNED_SERVICE", due_on: day(-1) }), job({ kind: "PLANNED_SERVICE" }), job({ due_on: day(1) }), job({ kind: "PLANNED_SERVICE", due_on: day(8) })], [s], TODAY, now)).toEqual({ soon: 1, late: 1, undated: 1 });
    expect(nextServiceOf(MACHINE, [linked], [], TODAY, now)).toEqual({ day: day(2), late: false });
    expect(nextServiceOf(MACHINE, [job({ kind: "PLANNED_SERVICE", due_on: day(9) })], [s], TODAY, now)).toEqual({ at: s.start_at });
    expect(nextServiceOf(MACHINE, [job({ kind: "PLANNED_SERVICE" })], [], TODAY, now)).toBe("UNDATED");
    expect(nextServiceOf(MACHINE, [job()], [], TODAY, now)).toBeNull();
  });
  it("quantities stay decimal text; nothing is rounded", () => {
    expect(["۲٫۵", "2.5", "۰", "0.000000", "1.1234567", "-1", "1e3", ""].map(quantityInput)).toEqual(["2.5", "2.5", null, null, null, null, null, null]);
    expect(["2.500000", "10.000000", "100"].map(quantityFa)).toEqual(["۲٫۵", "۱۰", "۱۰۰"]);
  });

  it("an order goes out once with explicit nulls for what is not known", async () => {
    const calls = stub(OFFICER51, maint({ "POST /maintenance/orders": () => json(job({ order_no: "MO-SYN-2" }), 201) }));
    const user = userEvent.setup();
    renderAt(PAGE51);
    await waitFor(() => { expect(screen.getByTestId("order-new")).toBeEnabled(); });
    await screen.findByTestId("machines-table");
    await user.click(screen.getByTestId("order-new"));
    await user.type(screen.getByTestId("order-text"), " تسمه پاره است ");
    const go = screen.getByTestId("step-go");
    act(() => { go.click(); go.click(); });
    expect(await screen.findByTestId("saved")).toHaveTextContent("دستور MO-SYN-2 باز شد");
    expect(posts(calls)).toHaveLength(1);
    expect(posts(calls)[0]?.body).toEqual({ machine_id: MACHINE, kind: "REPAIR", machine_downtime_id: null, due_on: null, description: "تسمه پاره است" });
    await waitFor(() => { expect(screen.getByTestId("order-new")).toHaveFocus(); });
  });

  it.each([
    ["none defined", () => json({ items: [] }), "هیچ واحدی در سامانه تعریف نشده"],
    ["not received", () => problem(403, "ACCESS_DENIED"), "از سرور نرسید"],
  ])("no unit (%s): the form says why and sends nothing", async (_, units, text) => {
    const calls = stub(OFFICER51, maint({ "GET /maintenance/units": units }));
    const user = userEvent.setup();
    renderAt(PAGE51);
    await user.click(await screen.findByTestId("order-open"));
    await user.click(screen.getByTestId("order-part-new"));
    expect(await screen.findByTestId("units-why")).toHaveTextContent(text);
    expect(screen.getByTestId("step-go")).toBeDisabled();
    expect(posts(calls)).toEqual([]);
  });

  it("a part need goes out as decimal text; the officer needs the units only, never the material master", async () => {
    const calls = stub(OFFICER51, maint({ [`POST /maintenance/orders/${JOB}/spare-part-needs`]: () => json(job({ row_version: 2 }), 201) }));
    const user = userEvent.setup();
    renderAt(PAGE51);
    await user.click(await screen.findByTestId("order-open"));
    await user.click(screen.getByTestId("order-part-new"));
    await user.type(screen.getByTestId("part-text"), "تسمه");
    await user.type(screen.getByTestId("part-qty"), "۲٫۵");
    await waitFor(() => { expect(within(screen.getByTestId("part-unit")).getAllByRole("option")).toHaveLength(2); });
    await user.selectOptions(screen.getByTestId("part-unit"), "SYN_M");
    expect(screen.queryByTestId("part-material")).toBeNull();
    await user.click(screen.getByTestId("step-go"));
    await screen.findByTestId("saved");
    expect(posts(calls)[0]?.body).toEqual({ material_id: null, description: "تسمه", qty: "2.5", uom: "SYN_M" });
    expect(calls.some((c) => c.path.startsWith("/materials"))).toBe(false);
  });

  it("an ended order says when it was opened, what was done or why it was cancelled", async () => {
    stub(OFFICER51, maint({ "GET /maintenance/orders": (c) => page(c.params.get("status") === "OPEN" ? [] : c.params.get("status") === "DONE" ? [job({ status: "DONE", closed_at: NOW, opened_at: "2026-12-01T08:00:00Z", result_note: "تسمه عوض شد" })] : [job({ order_no: "MO-SYN-9", status: "CANCELLED", closed_at: NOW, cancellation_reason: "تکراری بود" })]) }));
    const user = userEvent.setup();
    renderAt(PAGE51);
    await user.selectOptions(await screen.findByTestId("orders-status"), "DONE");
    await user.click(await screen.findByTestId("order-open"));
    expect(screen.getByTestId("order-opened")).toHaveTextContent("۱۰ آذر ۱۴۰۵");
    expect(screen.getByTestId("order-result")).toHaveTextContent("تسمه عوض شد");
    await user.keyboard("{Escape}");
    await user.selectOptions(screen.getByTestId("orders-status"), "CANCELLED");
    await user.click(await screen.findByText("MO-SYN-9"));
    expect(screen.getByTestId("order-result")).toHaveTextContent("تکراری بود");
  });

  it("«late» and «days left» follow the clock of the server, not that of the device", async () => {
    const server = new Date(Date.now() + 5 * 86_400_000).toISOString(); // the device runs five days behind
    stub(OFFICER51, maint({ "GET /maintenance/orders": (c) => page(c.params.get("status") === "OPEN" ? [job({ due_on: day(3) })] : [], server), "GET /maintenance/instruments": () => page([gauge({ calibration_valid_until: day(7) })], server) }));
    renderAt(PAGE51);
    expect(await screen.findByTestId("order-row")).toHaveTextContent("گذشته");
    expect(await screen.findByTestId("instrument-row")).toHaveTextContent("۲ روز مانده");
  });

  it("412: what changed is shown, and the second try carries the new version", async () => {
    let version = 1;
    const calls = stub(OFFICER51, maint({
      "GET /maintenance/orders": () => page([job({ row_version: version, spare_parts: version === 1 ? [] : [{ spare_part_need_id: id(65), material_id: null, description: "فیلتر ساختگی", qty: "1.000000", uom: "SYN", supply_reference: null }] })]),
      [`POST /maintenance/orders/${JOB}/complete`]: () => { if (version === 1) { version = 2; return problem(412, "VERSION_CONFLICT"); } return json(job({ status: "DONE", closed_at: NOW, row_version: 3 })); },
    }));
    const user = userEvent.setup();
    renderAt(PAGE51);
    await user.click(await screen.findByTestId("order-open"));
    await user.click(screen.getByTestId("order-done"));
    await user.type(screen.getByTestId("done-note"), "انجام شد");
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("changed")).toHaveTextContent("قطعه تازه: فیلتر ساختگی");
    await user.click(screen.getByTestId("look"));
    await user.click(screen.getByTestId("step-go"));
    await screen.findByTestId("saved");
    expect(posts(calls).map((c) => c.headers["if-match"])).toEqual(['"1"', '"2"']);
    expect(posts(calls)[1]?.body).toEqual({ result_note: "انجام شد" }); // no typed time: the clock of the server
  });

  it("the question about a lost write is refused: said as such, the entry stays open and can be sent again", async () => {
    let n = 0;
    const calls = stub(OFFICER51, maint({ "POST /maintenance/orders": () => { n += 1; return n === 1 ? Promise.reject(new TypeError("Failed to fetch")) : json(job({ order_no: "MO-SYN-3" }), 201); }, "POST /production/command-outcome": () => problem(403, "ACCESS_DENIED") }));
    const user = userEvent.setup();
    renderAt(PAGE51);
    await screen.findByTestId("machines-table");
    await user.click(screen.getByTestId("order-new"));
    await user.type(screen.getByTestId("order-text"), "ساختگی");
    await user.click(screen.getByTestId("step-go"));
    await user.click(await screen.findByTestId("abandon"));
    expect(await screen.findByTestId("stuck")).toHaveTextContent("نقش شما اجازه ندارد");
    await user.click(screen.getByTestId("retry-same"));
    await screen.findByTestId("saved");
    expect(new Set(posts(calls).map((c) => c.headers["idempotency-key"])).size).toBe(1);
  });

  it("the officer drops a lost write: the server says what it holds", async () => {
    stub(OFFICER51, maint({ "POST /maintenance/orders": () => Promise.reject(new TypeError("Failed to fetch")), "POST /production/command-outcome": () => json({ state: "RECORDED", as_of: NOW }) }));
    const user = userEvent.setup();
    renderAt(PAGE51);
    await screen.findByTestId("machines-table");
    await user.click(screen.getByTestId("order-new"));
    await user.type(screen.getByTestId("order-text"), "ساختگی");
    await user.click(screen.getByTestId("step-go"));
    await user.click(await screen.findByTestId("abandon"));
    expect(await screen.findByTestId("dropped")).toHaveTextContent("در سرور ثبت شده بود");
  });

  it("«بدون گواهی» comes with the instrument: counted, filtered, without a call per row; a file under check does not end it", async () => {
    const calls = stub(OFFICER51, maint({
      "GET /maintenance/instruments": () => page([
        gauge(), gauge({ instrument_id: id(66), instrument_no: "SYN-K2", certificate_state: "NONE" }), gauge({ instrument_id: id(68), instrument_no: "SYN-K4", certificate_state: "CHECKING" }),
        gauge({ instrument_id: id(67), instrument_no: "SYN-K3", calibration_state: "NEVER_CALIBRATED", calibration_valid_until: null, certificate_state: null }),
        gauge({ instrument_id: id(69), instrument_no: "SYN-K5", status: "RETIRED", certificate_state: "NONE" }),
      ]),
    }));
    const user = userEvent.setup();
    renderAt(PAGE51);
    const rowOf = async (no: string) => (await screen.findAllByTestId("instrument-row")).find((r) => r.textContent.includes(no)) as HTMLElement;
    expect(screen.queryByTestId("certificate-checking")).toBeNull();
    expect(await rowOf("SYN-K2")).toHaveTextContent("بدون گواهی");
    expect(screen.getAllByTestId("instrument-row")[0]).toHaveTextContent("SYN-K3"); // what must not be used stands first
    expect(await rowOf("SYN-K4")).toHaveTextContent("بدون گواهیفایل در حال بررسی است");
    for (const no of ["SYN-K1", "SYN-K3"]) expect(await rowOf(no)).not.toHaveTextContent("بدون گواهی");
    expect(screen.getByTestId("no-certificate-count")).toHaveTextContent("۲ ابزار فعال");
    await user.selectOptions(screen.getByTestId("instruments-state"), "NO_CERTIFICATE");
    expect(screen.getAllByTestId("instrument-row")).toHaveLength(2);
    expect(calls.some((c) => c.path.endsWith("/calibrations"))).toBe(false);
  });

  it("the certificate is the next step after the calibration, also after «ارسال دوباره»; the file goes out once and is under check", async () => {
    let n = 0;
    let state = "NONE";
    const calls = stub(OFFICER51, maint({
      [`POST /maintenance/instruments/${TOOL}/calibrations`]: () => { n += 1; return n === 1 ? Promise.reject(new TypeError("Failed to fetch")) : json(record(), 201); },
      [`POST /maintenance/instruments/${TOOL}/calibrations/${id(64)}/certificates`]: () => { state = "CHECKING"; return json(record({ certificate_state: state }), 202); },
      "GET /maintenance/instruments": () => page([gauge({ certificate_state: state })]),
    }));
    const user = userEvent.setup();
    renderAt(PAGE51);
    await user.click(await screen.findByTestId("instrument-calibrate"));
    await user.type(screen.getByTestId("calibration-day"), "۱۴۰۵/۰۱/۱۵");
    await user.click(screen.getAllByTestId("calibration-result-option")[1] as HTMLElement);
    await user.click(screen.getByTestId("step-go"));
    await user.click(await screen.findByTestId("retry-same"));
    const dialog = await screen.findByTestId("certificate-dialog");
    expect(dialog).toHaveTextContent("کالیبراسیون ثبت شد");
    expect(screen.getByTestId("step-go")).toBeDisabled();
    await user.upload(screen.getByTestId("certificate-file"), new File(["%PDF-1.4 synthetic"], "syn.pdf", { type: "application/pdf" }));
    await waitFor(() => { expect(screen.getByTestId("step-go")).toBeEnabled(); });
    act(() => { screen.getByTestId("step-go").click(); screen.getByTestId("step-go").click(); });
    expect(await screen.findByTestId("saved")).toHaveTextContent("فایل در حال بررسی است");
    const sent = posts(calls).filter((c) => c.path.endsWith("/certificates"));
    expect(sent).toHaveLength(1);
    expect(sent[0]?.headers["content-type"]).toBeUndefined(); // the browser writes the boundary
    expect(sent[0]?.headers["idempotency-key"]).not.toBe(posts(calls)[0]?.headers["idempotency-key"]);
    expect(await screen.findByTestId("certificate-checking")).toBeInTheDocument();
    expect(screen.getByTestId("no-certificate")).toBeInTheDocument();
  });

  const failToday = async (user: ReturnType<typeof userEvent.setup>) => {
    await waitFor(() => { expect(screen.getByTestId("instrument-calibrate")).toBeEnabled(); });
    await user.click(screen.getByTestId("instrument-calibrate"));
    await user.type(screen.getByTestId("calibration-day"), "۱۴۰۵/۰۱/۱۵");
    await user.click(screen.getAllByTestId("calibration-result-option")[1] as HTMLElement);
    await user.click(screen.getByTestId("step-go"));
  };
  it("while the lists are read again the certificate dialog says so, sends nothing and can be closed (REV-1166)", async () => {
    const list = slow(() => page([gauge({ certificate_state: "NONE" })]));
    stub(OFFICER51, maint({ "GET /maintenance/instruments": list.handler, [`POST /maintenance/instruments/${TOOL}/calibrations`]: () => { list.hold(); return json(record(), 201); } }));
    const user = userEvent.setup();
    renderAt(PAGE51);
    await screen.findByTestId("instrument-row");
    await failToday(user);
    const dialog = await screen.findByTestId("certificate-dialog");
    expect(dialog).not.toHaveTextContent("در حال ارسال");
    expect(screen.getByTestId("step-go")).toHaveTextContent("فهرست‌ها تازه می‌شود");
    expect(screen.getByTestId("step-go")).toBeDisabled();
    await user.click(within(dialog).getByRole("button", { name: "بستن" }));
    expect(screen.queryByTestId("certificate-dialog")).toBeNull();
    list.release();
    await waitFor(() => { expect(screen.getByTestId("instrument-calibrate")).toBeEnabled(); });
  });
  it.each([
    ["back on the page", PAGE51, "certificate-dialog"],
    ["on another page", "#/production/supervisor", null],
  ])("answer lost, page left, «ارسال دوباره» %s: the certificate is offered there or said where (REV-1167)", async (_, where, dialog) => {
    let n = 0;
    const calls = stub([...OFFICER51, "production.shift.read"], maint({ [`POST /maintenance/instruments/${TOOL}/calibrations`]: () => { n += 1; return n === 1 ? Promise.reject(new TypeError("Failed to fetch")) : json(record(), 201); } }));
    const user = userEvent.setup();
    renderAt(PAGE51);
    await screen.findByTestId("instrument-row");
    await failToday(user);
    await screen.findByTestId("not-saved");
    act(() => { window.location.hash = "#/me/sessions"; });
    await waitFor(() => { expect(screen.queryByTestId("page-machines")).toBeNull(); });
    act(() => { window.location.hash = where; });
    await user.click(await screen.findByTestId("retry-same"));
    const said = await screen.findByTestId("saved");
    if (dialog) expect(await screen.findByTestId(dialog)).toHaveTextContent("SYN-K1");
    else expect(said).toHaveTextContent("گواهی را از «سابقه» ابزار SYN-K1 در صفحه نگهداری اضافه کنید");
    expect(new Set(posts(calls).map((c) => c.headers["idempotency-key"])).size).toBe(1);
  });

  it("a machine does not come back in the future, by the clock of the server (REV-1165)", async () => {
    const server = Date.now() + 2 * 86_400_000; // the device runs two days behind
    const local = (ms: number) => new Date(ms + 3.5 * 3_600_000).toISOString().slice(0, 16); // Tehran
    const calls = stub(OFFICER51, maint({
      "GET /maintenance/orders": () => page([], new Date(server).toISOString()),
      "GET /maintenance/instruments": () => page([gauge()], new Date(server).toISOString()),
      "GET /maintenance/downtimes": () => page([down51({ kind: "BREAKDOWN", start_at: new Date(server - 86_400_000).toISOString() })]),
      [`POST /maintenance/downtimes/${id(63)}/release`]: () => json(down51({ status: "RELEASED", row_version: 2 })),
    }));
    const user = userEvent.setup();
    renderAt(PAGE51);
    await user.click(await screen.findByTestId("downtime-release"));
    const at = (ms: number) => { fireEvent.change(screen.getByTestId("release-at"), { target: { value: local(ms) } }); };
    at(server + 120_000);
    expect(screen.getByTestId("release-future")).toHaveTextContent("هنوز نرسیده است");
    expect(screen.getByTestId("release-submit")).toBeDisabled();
    at(server - 60_000);
    expect(screen.queryByTestId("release-future")).toBeNull();
    await user.click(screen.getByTestId("release-submit"));
    await screen.findByTestId("saved");
    expect(posts(calls)).toHaveLength(1);
  });

  it("the history offers the upload where a certificate is missing or was refused, and to the officer only", async () => {
    const all = () => page([record({ calibration_record_id: id(81), certificate_state: "REJECTED" }), record({ calibration_record_id: id(82), certificate_state: "CHECKING" }), record({ calibration_record_id: id(83), certificate_state: "ATTACHED", certificate_document_revision_id: id(84) }), record({ calibration_record_id: id(85) })]);
    const routes = maint({ [`GET /maintenance/instruments/${TOOL}/calibrations`]: all });
    stub(OFFICER51, routes);
    const user = userEvent.setup();
    const { unmount } = renderAt(PAGE51);
    await user.click(await screen.findByTestId("instrument-history"));
    const rows = await screen.findAllByTestId("calibration-row");
    expect(rows.map((r) => within(r).queryByTestId("certificate-open") !== null)).toEqual([true, false, false, true]);
    expect(rows.map((r) => within(r).queryByTestId("no-certificate") !== null)).toEqual([true, true, false, true]);
    expect(rows[0]).toHaveTextContent("فایل در بررسی رد شد");
    await user.click(within(rows[3] as HTMLElement).getByTestId("certificate-open"));
    expect(screen.getByTestId("certificate-dialog")).not.toHaveTextContent("کالیبراسیون ثبت شد");
    unmount();
    stub(["maintenance.instrument.read"], routes);
    renderAt(PAGE51);
    await user.click(await screen.findByTestId("instrument-history"));
    expect(await screen.findAllByTestId("calibration-row")).toHaveLength(4);
    expect(screen.queryByTestId("certificate-open")).toBeNull();
  });

  it("a failed calibration has no validity; a passed one needs its end", async () => {
    const calls = stub(OFFICER51, maint({ [`POST /maintenance/instruments/${TOOL}/calibrations`]: () => json(record({ result: "FAIL", valid_until: null }), 201) }));
    const user = userEvent.setup();
    renderAt(PAGE51);
    await user.click(await screen.findByTestId("instrument-calibrate"));
    await user.type(screen.getByTestId("calibration-day"), "۱۴۰۵/۰۱/۱۵");
    const [pass, fail] = screen.getAllByTestId("calibration-result-option");
    await user.click(pass as HTMLElement);
    expect(screen.getByTestId("step-go")).toBeDisabled();
    await user.type(screen.getByTestId("calibration-until"), "۱۴۰۵/۰۱/۱۰");
    expect(screen.getByTestId("calibration-dialog")).toHaveTextContent("پیش از روز کالیبراسیون");
    await user.click(fail as HTMLElement);
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("بدون گواهی");
    expect(posts(calls)[0]?.body).toEqual({ calibrated_on: "2026-04-04", valid_until: null, certificate_document_revision_id: null, result: "FAIL" });
  });

  it("Quality reads the instruments only: nothing else is asked, nothing can be recorded", async () => {
    const calls = stub(["maintenance.instrument.read"], maint());
    renderAt(PAGE51);
    await screen.findByTestId("instrument-row");
    expect(screen.getByTestId("instrument-new")).toBeDisabled();
    expect(screen.getByTestId("instruments-why")).toHaveTextContent("با مسئول نگهداری است");
    expect(screen.queryByTestId("instrument-calibrate")).toBeNull();
    expect(screen.queryByTestId("orders-panel")).toBeNull();
    expect(screen.getByTestId("kpi-active")).toHaveTextContent("—");
    expect(calls.filter((c) => c.path.startsWith("/maintenance")).every((c) => c.path.startsWith("/maintenance/instruments"))).toBe(true);
    expect(document.querySelector('a[href="#/maintenance/machines"]')).not.toBeNull();
  });

  it("a list that did not come is not an empty one", async () => {
    stub(OFFICER51, maint({ "GET /maintenance/orders": () => problem(500, "INTERNAL"), "GET /maintenance/instruments": () => problem(500, "INTERNAL") }));
    renderAt(PAGE51);
    expect(await screen.findByTestId("attention-failed", {}, { timeout: 8000 })).toHaveTextContent("از سرور نرسید");
    expect(screen.getByTestId("attention-table")).not.toHaveTextContent("نیست");
    expect(screen.getByTestId("kpi-calibration")).toHaveTextContent("—");
    expect(screen.getByTestId("parts-count")).toHaveTextContent("—");
  }, 15_000);
});
