// PHASE_07 / 07.5 UI tests: one key per intended action, numbers as typed, and the states
// of the pages, rendered through <App /> with a stubbed fetch. The flows on the real stack are in e2e/phase07.spec.ts.
// Every value is SYNTHETIC (SYN-…).
import { QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { App } from "./App";
import { todayTehranIso } from "./lib/jalali";
import { minutesFa, minutesInput, pieces, reason7, stopMinutes } from "./lib/labels07";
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
const page = (items: unknown[]) => json({ items, page: { page_size: 100, next_cursor: null } });

function stub(actions: string[], routes: Record<string, Handler>): Call[] {
  const calls: Call[] = [];
  const base: Record<string, Handler> = {
    "GET /version": () => json({ api_version: "v1", contract_version: "0.19.0-draft", build_commit: "abcdef1234567", environment: "dev" }),
    "GET /auth/session": () => json({ session_handle: "s1", state: "ACTIVE", user_id: ME, created_at: NOW, last_seen_at: NOW, expires_at: NOW, mfa_verified_at: NOW, network_zone: "INTERNAL" }),
    "GET /me": () => json({ user: { user_id: ME, username: "syn.op", display_name: "اپراتور ساختگی", status: "ACTIVE", account_kind: "PERSON", network_policy: "ANY_WITH_MFA_OUTSIDE", mfa_enrolled: true, created_at: NOW, created_by: null, row_version: 1 }, roles: [], positions: [] }),
    "GET /me/permissions": () => json({ user_id: ME, computed_at: NOW, grants: actions.map((a) => ({ action: a, scope: { kind: "GLOBAL" }, via_role: "syn_role" })) }),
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
afterEach(() => { vi.unstubAllGlobals(); });

const OPERATOR = ["production.activity.read", "production.activity.record", "production.ledger.reverse", "production.performance.read", "production.reason_code.read", "production.station.read"];
const item = (over: object = {}) => ({ batch_operation_id: OP, batch_no: "SYN-1", serial_number: "63001", operation_title_fa: "برش ساختگی", line_id: LINE, done_qty: 3, remaining_qty: 2, running_activity_id: ACT, start_blockers: [], ...over });
const entry = { entry_id: ENTRY, batch_operation_id: OP, batch_operation_row_version: 4, serial_number: "63001", operation_title_fa: "برش ساختگی", kind: "OUTPUT", qty: 2, occurred_at: NOW, reversed: false };
const work = (over: object = {}) => ({
  items: [item(), item({ batch_operation_id: OP2, running_activity_id: null, start_blockers: ["MATERIAL_NOT_ACCEPTED"] })],
  line: { line_id: LINE, code: "SYN-L", title_fa: "خط ساختگی" },
  shift: { shift_instance_id: SHIFT, business_date: "2026-12-23", planned_start_at: NOW, planned_end_at: NOW, status: "OPEN" },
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
const posts = (calls: Call[]) => calls.filter((c) => c.method === "POST");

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
    renderAt("#/production/terminal");
    await waitFor(() => { expect(screen.getByTestId("do-output")).toBeEnabled(); });
    await user.click(screen.getByTestId("do-output"));
    await user.type(screen.getByTestId("pieces"), "1");
    await user.click(screen.getByTestId("step-go"));
    await screen.findByTestId("not-saved");
    await user.keyboard("{Escape}");
    expect(screen.queryByTestId("output-dialog")).toBeNull();
    expect(screen.getByTestId("not-saved")).toBeInTheDocument();
    expect(screen.getByTestId("do-output")).toBeDisabled();
    await user.click(screen.getByTestId("abandon"));
    expect(screen.queryByTestId("not-saved")).toBeNull();
    expect(screen.getByTestId("do-output")).toBeEnabled();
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

  it("the own entry is reversed with its reason and version while the shift is open, not after it", async () => {
    const calls = stub(OPERATOR, terminal({ [`POST /production/ledger-entries/${ENTRY}/reverse`]: () => json(posting, 201) }));
    const user = userEvent.setup();
    const { unmount } = renderAt("#/production/terminal");
    await user.click(await screen.findByTestId("recent-fix"));
    const dialog = screen.getByTestId("reverse-dialog");
    await user.type(within(dialog).getByRole("textbox"), "اشتباه ساختگی");
    await user.click(within(dialog).getByRole("button", { name: "برگرداندن این ثبت" }));
    await waitFor(() => { expect(posts(calls)).toHaveLength(1); });
    expect(posts(calls)[0]?.headers["if-match"]).toBe('"4"');
    expect(posts(calls)[0]?.body).toEqual({ reason: "اشتباه ساختگی" });
    unmount();
    stub(OPERATOR, terminal({}, { shift: { ...work().shift, status: "CLOSED" } }));
    renderAt("#/production/terminal");
    await screen.findByTestId("recent-row");
    expect(screen.queryByTestId("recent-fix")).toBeNull();
    expect(screen.getByTestId("alerts")).toHaveTextContent("دیگر با شما نیست");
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
const shiftOf = (over: object = {}) => ({ shift_instance_id: SHIFT, line_id: LINE, business_date: TODAY, shift_id: id(15), planned_start_at: new Date(Date.now() - 3_600_000).toISOString(), planned_end_at: new Date(Date.now() + 3_600_000).toISOString(), status: "OPEN", supervisor_user_id: ME, targets: [], handover_id: null, row_version: 7, ...over });
const perfRow = (n: 0 | 1, over: object = {}) => ({ member_id: M[n], display_label: `نفر ساختگی ${n === 0 ? "الف" : "ب"}`, opc_operation_id: id(14), operation_title_fa: "برش ساختگی", good_qty: n === 0 ? 1 : 9, scrap_qty: 0, rework_qty: 0, group_work: false, worked_person_min: "12.5", rework_person_min: "0", excluded_stop_min: "0", earned_standard_person_min: null, standard_state: "NO_STANDARD", ...over });
const handover = (over: object = {}) => ({ handover_id: HANDOVER, shift_instance_id: PREV, status: "SUBMITTED", wip_lines: [{ batch_operation_id: OP, batch_no: "SYN-1", serial_number: "63001", operation_title_fa: "برش ساختگی", ready_qty: 4, rework_open_qty: 0, qc_undecided_qty: 0, counted_qty: null }], open_downtime_ids: [], open_activity_ids: [], open_offline_conflict_count: 0, note: "", given_by: id(30), received_by: null, same_person: false, submitted_at: NOW, decided_at: null, row_version: 3, ...over });
const supervisor = (over: Record<string, Handler> = {}): Record<string, Handler> => ({
  "GET /production/line-board": () => json({ items: [lineRow()], as_of: new Date().toISOString(), truncated: false }),
  "GET /production/shifts": () => page([shiftOf(), shiftOf({ shift_instance_id: PREV, business_date: ago(1), status: "HANDOVER_PENDING", handover_id: HANDOVER, supervisor_user_id: id(30) })]),
  [`GET /production/shifts/${SHIFT}/presence`]: () => json({ shift_instance_id: SHIFT, people: [{ member_id: M[0], display_label: "نفر ساختگی الف", present: null }, { member_id: M[1], display_label: "نفر ساختگی ب", present: null }], recorded_at: null, row_version: 7 }),
  [`GET /production/shifts/${SHIFT}/operator-performance`]: () => json({ shift_instance_id: SHIFT, rows: [perfRow(1), perfRow(0)], as_of: new Date().toISOString(), truncated: false }),
  [`GET /production/shift-handovers/${HANDOVER}`]: () => json(handover()),
  ...over,
});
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
    expect(screen.queryByTestId("same-person")).toBeNull();
    expect(screen.getByTestId("receive-accept")).toBeEnabled();
    expect(screen.getByTestId("receive-dispute")).toBeDisabled();
    await user.type(screen.getByTestId("receive-count"), "4");
    expect(screen.getByTestId("receive-accept")).toBeEnabled();
    await user.clear(screen.getByTestId("receive-count"));
    await user.type(screen.getByTestId("receive-count"), "۳");
    expect(screen.getByTestId("receive-accept")).toBeDisabled();
    await user.click(screen.getByTestId("receive-dispute"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("مغایرت");
    expect(posts(calls)[0]?.body).toEqual({ counts: [{ batch_operation_id: OP, counted_qty: 3 }], note: "" });
  });

  it("who is not the supervisor of today's shift is not asked to receive", async () => {
    stub(SUPERVISOR, supervisor({ "GET /production/shifts": () => page([shiftOf({ supervisor_user_id: id(31) }), shiftOf({ shift_instance_id: PREV, business_date: ago(1), status: "HANDOVER_PENDING", handover_id: HANDOVER })]) }));
    renderAt(PAGE28);
    await screen.findByTestId("people-table");
    await waitFor(() => { expect(screen.getByTestId("alerts")).toHaveTextContent("تأیید"); });
    expect(screen.queryByTestId("receive-open")).toBeNull();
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
const LINE2 = id(40);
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
const hall = (lineList: object[], over: Record<string, Handler> = {}): Record<string, Handler> => ({
  "GET /production/public-board": () => json({ business_date: TODAY, shift_title_fa: "شیفت ساختگی", lines: lineList, as_of: new Date().toISOString(), truncated: false }),
  "GET /production/shifts": () => page([shiftOf()]),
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
    stub(BOARD, hall([hallLine(1, { state: "STOPPED", alert_codes: ["STOP_OPEN", "MACHINE_DOWN"] }), ...[2, 3, 4, 5].map((n) => hallLine(n))]));
    const user = userEvent.setup();
    renderAt(HALL);
    expect(await screen.findAllByTestId("hall-line")).toHaveLength(4);
    expect(screen.getByTestId("hall-alert")).toHaveTextContent("خط ساختگی 1توقف باز، خرابی ماشین");
    expect(screen.getByTestId("hall-page")).not.toHaveTextContent("٪");
    await waitFor(() => { expect(screen.getByTestId("kpi-left")).toHaveTextContent(/۰۰:۵۹|۰۱:۰۰/); });
    await user.click(within(screen.getByTestId("hall-pages")).getByRole("button", { name: "خط ۵" }));
    expect(screen.getAllByTestId("hall-line")).toHaveLength(1);
  });

  it("shifts that end at different times have no common end; the wall is not told one", async () => {
    stub(BOARD, hall([hallLine(1)], { "GET /production/shifts": () => page([shiftOf(), shiftOf({ shift_instance_id: PREV, planned_end_at: new Date(Date.now() + 7_200_000).toISOString() })]) }));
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
