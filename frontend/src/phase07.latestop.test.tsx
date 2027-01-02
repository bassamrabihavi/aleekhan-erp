// Page 28: a stop of an earlier day that nobody recorded (packet part 4, question 10, provisional). Every value is SYNTHETIC.
import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { App } from "./App";
import { isoToJalaliInput, todayTehranIso } from "./lib/jalali";
import { lateSpan } from "./lib/labels07";
import { forgetIntents } from "./lib/useIntent";
import { createQueryClient } from "./queryClient";

const id = (n: number) => `a7000000-0000-7000-8000-${String(n).padStart(12, "0")}`;
const [ME, LINE, REASON, STOP] = [id(1), id(2), id(3), id(4)] as const;
const NOW = new Date().toISOString();
const DAY = todayTehranIso(new Date(Date.now() - 2 * 86_400_000));
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", "X-Request-ID": id(99) } });
const page = (items: unknown[]) => json({ items, page: { page_size: 100, next_cursor: null }, as_of: NOW });
const ACTIONS = ["production.batch.read", "production.shift.read", "production.downtime.read", "production.downtime.record", "production.reason_code.read"];
const row = (over: object = {}) => ({ production_downtime_id: STOP, line_id: LINE, station_id: null, activity_id: null, reason_code_id: REASON, machine_downtime_id: null, started_at: `${DAY}T05:00:00Z`, ended_at: `${DAY}T05:20:00Z`, status: "RESOLVED", recorded_by: ME, recorded_at: NOW, recorded_late: true, late_reason: "دلیل ساختگی", voided_by: null, voided_at: null, void_reason: null, row_version: 2, ...over });

function show(role: string, stops: () => object[] = () => [], answer: () => Response = () => json(row(), 201), more: Record<string, () => Response> = {}): { method: string; path: string; body: unknown; key: string | undefined; version: string | undefined }[] {
  const calls: { method: string; path: string; body: unknown; key: string | undefined; version: string | undefined }[] = [];
  const routes: Record<string, () => Response> = {
    "GET /version": () => json({ api_version: "v1", contract_version: "0.19.0-draft", build_commit: "abcdef1234567", environment: "dev" }),
    "GET /auth/session": () => json({ session_handle: "s1", state: "ACTIVE", user_id: ME, created_at: NOW, last_seen_at: NOW, expires_at: NOW, mfa_verified_at: NOW, network_zone: "INTERNAL" }),
    "GET /me": () => json({ user: { user_id: ME, username: "syn.pm", display_name: "کاربر ساختگی", status: "ACTIVE", account_kind: "PERSON", network_policy: "ANY_WITH_MFA_OUTSIDE", mfa_enrolled: true, created_at: NOW, created_by: null, row_version: 1 }, roles: [], positions: [] }),
    "GET /me/permissions": () => json({ user_id: ME, computed_at: NOW, grants: ACTIONS.map((a) => ({ action: a, scope: { kind: "GLOBAL" }, via_role: role })) }),
    "GET /production/line-board": () => json({ items: [{ line_id: LINE, line_code: "SYN-L", line_title_fa: "خط ساختگی یک", shift_instance_id: null, work_batch_id: null, batch_no: null, serial_number: null, batch_operation_id: null, opc_operation_id: null, operation_title_fa: null, wip_ready_qty: 0, out_qty: 0, earned_standard_person_min: null, standard_state: "NO_STANDARD", open_downtime_count: 0 }], as_of: NOW, truncated: false }),
    "GET /production/reason-codes": () => page([{ reason_code_id: REASON, kind: "LINE_STOP", code: "SYN", title_fa: "علت ساختگی", outside_operator_control: true, needs_machine: false, status: "ACTIVE", row_version: 1 }]),
    "GET /production/downtimes": () => page(stops()),
    "POST /production/downtimes": answer,
    ...more,
  };
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const c = { method: init?.method ?? "GET", path: (url.split("?")[0] ?? "").replace("/api/v1", ""), body: typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : null, key: new Headers(init?.headers).get("idempotency-key") ?? undefined, version: new Headers(init?.headers).get("if-match") ?? undefined };
    calls.push(c);
    return Promise.resolve().then(() => routes[`${c.method} ${c.path}`]?.() ?? page([]));
  }));
  window.location.hash = "#/production/supervisor";
  render(<QueryClientProvider client={createQueryClient()}><App /></QueryClientProvider>);
  return calls;
}
beforeEach(() => { document.cookie = "csrftoken=syn-csrf-token; path=/"; });
afterEach(() => { vi.unstubAllGlobals(); forgetIntents(); });

async function openStop() {
  const user = userEvent.setup();
  await waitFor(() => { expect(screen.getByTestId("stop-open")).toBeEnabled(); });
  await user.click(screen.getByTestId("stop-open"));
  await screen.findByTestId("reason-choice-option");
  return user;
}

describe("page 28, a stop of an earlier day", () => {
  it("is recorded by the production manager with its day, its times and a reason", async () => {
    const calls = show("production_manager", () => [row({ production_downtime_id: id(9) })]);
    const user = await openStop();
    await user.click(screen.getByTestId("late-open"));
    expect(await screen.findByTestId("late-list")).toHaveTextContent("دلیل ساختگی");
    await user.click(await screen.findByTestId("reason-choice-option"));
    await user.click(screen.getByTestId("step-go"));
    await user.type(screen.getByTestId("late-day"), isoToJalaliInput(todayTehranIso()));
    await user.type(screen.getByTestId("late-start"), "۰۸:۳۰");
    await user.type(screen.getByTestId("late-end"), "۰۸:۵۰");
    await user.type(screen.getByTestId("reason-input"), "دلیل ساختگی");
    expect(screen.getByTestId("step-go")).toBeDisabled(); // today is no earlier day
    await user.clear(screen.getByTestId("late-day"));
    await user.type(screen.getByTestId("late-day"), isoToJalaliInput(DAY));
    await user.dblClick(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("دیرهنگام");
    const posts = calls.filter((c) => c.method === "POST");
    expect(posts).toHaveLength(1);
    expect(posts[0]?.body).toEqual({ line_id: LINE, station_id: null, activity_id: null, reason_code_id: REASON, machine_downtime_id: null, started_at: `${DAY}T05:00:00.000Z`, ended_at: `${DAY}T05:20:00.000Z`, late_reason: "دلیل ساختگی" });
  });

  it("offers only machine stops of that time, and drops a chosen one when the time moves away (REV-1217)", async () => {
    const down = (n: number, from: string, to: string | null, status = "RELEASED") => ({ downtime_id: id(n), machine_id: id(20), kind: "BREAKDOWN", reason_text: "ساختگی", reported_at: NOW, start_at: `${DAY}T${from}:00Z`, estimated_recovery_at: null, actual_recovery_at: to && `${DAY}T${to}:00Z`, status, recorded_by: ME, row_version: 1 });
    const machine = (n: number, line: string) => ({ machine_id: id(n), code: "SYN", title_fa: `ماشین ${String(n)}`, resource_class_id: id(50), home_line_id: line, shared: false, slots_approved: 1, slots_proposed: null, status: "IN_SERVICE", row_version: 1 });
    // 08:30 to 08:50 in the factory = 05:00 to 05:20 UTC
    const stops = [down(31, "04:00", "05:01"), down(32, "05:19", null, "OPEN"), down(33, "04:00", "05:00"), down(34, "05:20", "06:00"), down(35, "05:05", "05:10", "CANCELLED")];
    const calls = show("production_manager", undefined, undefined, {
      "GET /me/permissions": () => json({ user_id: ME, computed_at: NOW, grants: [...ACTIONS, "maintenance.machine.read"].map((a) => ({ action: a, scope: { kind: "GLOBAL" }, via_role: "production_manager" })) }),
      "GET /production/reason-codes": () => page([{ reason_code_id: REASON, kind: "LINE_STOP", code: "SYN", title_fa: "خرابی ساختگی", outside_operator_control: true, needs_machine: true, status: "ACTIVE", row_version: 1 }]),
      "GET /maintenance/machines": () => page([machine(20, LINE), machine(21, id(9))]),
      "GET /maintenance/downtimes": () => page(stops),
    });
    const user = await openStop();
    await user.click(screen.getByTestId("late-open"));
    await user.click(await screen.findByTestId("reason-choice-option"));
    await user.click(screen.getByTestId("step-go"));
    expect(screen.getByTestId("late-machine-later")).toHaveTextContent("اول روز و ساعت");
    await user.type(screen.getByTestId("late-day"), isoToJalaliInput(DAY));
    await user.type(screen.getByTestId("late-start"), "8:30");
    await user.type(screen.getByTestId("late-end"), "8:50");
    await user.type(screen.getByTestId("reason-input"), "دلیل ساختگی");
    const offered = () => [...screen.getByTestId<HTMLSelectElement>("machine-stop").options].map((o) => o.value);
    await screen.findByTestId("machine-stop");
    expect(offered()).toEqual(["", id(31), id(32)]);
    await user.selectOptions(screen.getByTestId("machine-stop"), id(31));
    expect(screen.getByTestId("step-go")).toBeEnabled();
    await user.clear(screen.getByTestId("late-start"));
    await user.type(screen.getByTestId("late-start"), "8:40"); // the first machine ran again by then
    expect(offered()).toEqual(["", id(32)]);
    expect(screen.getByTestId("step-go")).toBeDisabled();
    await user.selectOptions(screen.getByTestId("machine-stop"), id(32));
    await user.click(screen.getByTestId("step-go"));
    await screen.findByTestId("saved");
    expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({ machine_downtime_id: id(32) });
  });

  it("says so when no machine of the line stood then", async () => {
    show("production_manager", undefined, undefined, {
      "GET /me/permissions": () => json({ user_id: ME, computed_at: NOW, grants: [...ACTIONS, "maintenance.machine.read"].map((a) => ({ action: a, scope: { kind: "GLOBAL" }, via_role: "production_manager" })) }),
      "GET /production/reason-codes": () => page([{ reason_code_id: REASON, kind: "LINE_STOP", code: "SYN", title_fa: "خرابی ساختگی", outside_operator_control: true, needs_machine: true, status: "ACTIVE", row_version: 1 }]),
    });
    const user = await openStop();
    await user.click(screen.getByTestId("late-open"));
    await user.click(await screen.findByTestId("reason-choice-option"));
    await user.click(screen.getByTestId("step-go"));
    await user.type(screen.getByTestId("late-day"), isoToJalaliInput(DAY));
    await user.type(screen.getByTestId("late-start"), "8:30");
    await user.click(screen.getByTestId("late-runs"));
    expect(await screen.findByTestId("machine-none")).toHaveTextContent("در این زمان توقفی برای ماشین‌های این خط");
  });

  it("is not offered to the supervisor of the line", async () => {
    show("line_supervisor");
    await openStop();
    expect(screen.queryByTestId("late-open")).toBeNull();
  });

  it("is marked among the open stops", async () => {
    show("line_supervisor", () => [row({ status: "OPEN", ended_at: null })]);
    const user = userEvent.setup();
    await user.click(await screen.findByTestId("stops-open"));
    expect(screen.getByTestId("open-stop")).toHaveTextContent("ثبت دیرهنگام");
  });
});

describe("page 28, refusals of a stop say what to do (REV-1223)", () => {
  const refusal = (field: string, code: string, extra: object = {}) => new Response(JSON.stringify({ type: "about:blank", title: "x", status: 409, code: "VALIDATION_FAILED", message_fa: "خطای ساختگی", request_id: id(99), errors: [{ field, code, message_fa: "" }], ...extra }), { status: 409, headers: { "Content-Type": "application/problem+json", "X-Request-ID": id(99) } });

  it("a stop of today that began on an ended day; one before the last shift; one the supervisor may not record", async () => {
    const answers = [refusal("late_reason", "REQUIRED"), refusal("started_at", "INVALID"), refusal("", "REVERSAL_WINDOW_CLOSED")];
    show("production_manager", undefined, () => answers.shift() ?? json(row(), 201));
    const user = await openStop();
    await user.click(await screen.findByTestId("reason-choice-option"));
    await user.click(screen.getByTestId("step-go"));
    for (const text of [/با «توقف روزهای قبل که ثبت نشده است» ثبت کنید/, /پیش از آخرین شیفت این خط/, /فقط مدیر تولید ثبت می‌کند/]) {
      await user.click(screen.getByTestId("step-go"));
      expect(await screen.findByText(text)).toBeInTheDocument();
      expect(screen.getByTestId("stop-dialog")).not.toHaveTextContent(/started_at|late_reason/);
      await waitFor(() => { expect(screen.getByTestId("step-go")).toBeEnabled(); });
    }
  });

  it("the late stop: a wrong hour is explained while typing, «9:00» is one; the refusals and the rule that is off", async () => {
    const answers = [refusal("ended_at", "INVALID"), refusal("started_at", "INVALID"), refusal("late_reason", "LATE_STOP_RULE_NOT_APPROVED", { code: "RULE_NOT_APPROVED", decision_id: "DEC-159" })];
    show("production_manager", undefined, () => answers.shift() ?? json(row(), 201));
    const user = await openStop();
    await user.click(screen.getByTestId("late-open"));
    await user.click(await screen.findByTestId("reason-choice-option"));
    await user.click(screen.getByTestId("step-go"));
    await user.type(screen.getByTestId("late-day"), isoToJalaliInput(DAY));
    await user.type(screen.getByTestId("late-start"), "9.00");
    expect(screen.getByTestId("late-bad-time")).toHaveTextContent("مثل ۸:۳۰");
    await user.clear(screen.getByTestId("late-start"));
    await user.type(screen.getByTestId("late-start"), "9:00");
    expect(screen.queryByTestId("late-bad-time")).toBeNull();
    await user.type(screen.getByTestId("late-end"), "9:20");
    await user.type(screen.getByTestId("reason-input"), "دلیل ساختگی");
    for (const text of [/پایان این توقف هنوز نرسیده است/, /پیش از اولین شیفت ثبت‌شده این خط/, /ثبت دیرهنگام توقف خط تصویب نشده/]) {
      await user.click(screen.getByTestId("step-go"));
      expect(await screen.findByText(text)).toBeInTheDocument();
      expect(screen.getByTestId("late-dialog")).not.toHaveTextContent(/started_at|ended_at/);
      await waitFor(() => { expect(screen.getByTestId("step-go")).toBeEnabled(); });
    }
    expect(screen.getByTestId("rule-blocked-topic")).toHaveTextContent("ثبت دیرهنگام توقف");
  });
});

describe("page 28, a late stop that was entered wrongly", () => {
  const VOID = `POST /production/downtimes/${STOP}/void`;
  const gone = () => row({ status: "VOIDED", voided_by: { user_id: ME, display_name: "مدیر ساختگی" }, voided_at: NOW, void_reason: "ساعت اشتباه", row_version: 3 });
  async function openEntries() {
    const user = await openStop();
    await user.click(screen.getByTestId("late-entries-open"));
    await screen.findAllByTestId("late-entry");
    return user;
  }
  async function openVoid() {
    const user = await openEntries();
    await user.click(screen.getByTestId("late-void"));
    await user.type(await screen.findByTestId("reason-input"), "ساعت اشتباه");
    return user;
  }

  it("says beside a late stop that it gives no minutes once it no longer matches the machine stop (REV-2103)", async () => {
    show("production_manager", () => [row({ counts_for_people: false }), row({ production_downtime_id: id(9), counts_for_people: true }), row({ production_downtime_id: id(10) }), row({ production_downtime_id: id(11), status: "VOIDED", voided_by: { user_id: ME, display_name: "مدیر ساختگی" }, voided_at: NOW, void_reason: "ساعت اشتباه", counts_for_people: false })]);
    await openEntries();
    const said = screen.getAllByTestId("late-entry").map((x) => x.textContent.includes("دقیقه‌ای حساب نمی‌شود؛ چون این توقف دیگر با توقف ماشین یکی نیست"));
    expect(said).toEqual([true, false, false, false]); // without the field nothing is said; a voided one says already that it is out
  });

  it("says the same in the two other lists with late stops: before a new late entry, and among the open stops", async () => {
    show("production_manager", () => [row({ status: "OPEN", ended_at: null, counts_for_people: false })]);
    const user = userEvent.setup();
    await user.click(await screen.findByTestId("stops-open"));
    expect(screen.getByTestId("open-stop")).toHaveTextContent("دقیقه‌ای حساب نمی‌شود");
    await user.keyboard("{Escape}");
    await openStop();
    await user.click(screen.getByTestId("late-open"));
    expect(await screen.findByTestId("late-list")).toHaveTextContent("دقیقه‌ای حساب نمی‌شود");
  });

  it("is voided once with its version and a reason, and stays in the list with who, when and why", async () => {
    let now = row();
    const calls = show("production_manager", () => [now, row({ production_downtime_id: id(9), status: "OPEN", ended_at: null })], undefined, { [VOID]: () => { now = gone(); return json(now); } });
    let user = await openEntries();
    expect(screen.getAllByTestId("late-void")).toHaveLength(1); // one that still runs is cancelled elsewhere
    await user.click(screen.getByTestId("late-void"));
    expect(await screen.findByTestId("void-effect")).toHaveTextContent("از رقم‌های آن روز کنار می‌رود و برگردانده نمی‌شود");
    expect(screen.getByTestId("step-go")).toBeDisabled();
    await user.type(screen.getByTestId("reason-input"), "ساعت اشتباه");
    await user.dblClick(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("باطل شد و با دلیل آن در سابقه می‌ماند");
    const posts = calls.filter((c) => c.method === "POST");
    expect(posts).toHaveLength(1);
    expect(posts[0]).toMatchObject({ body: { reason: "ساعت اشتباه" }, version: '"2"' });
    user = await openEntries();
    expect(await screen.findByTestId("late-void-note")).toHaveTextContent(/باطل شده؛ مدیر ساختگی در .*دلیل: ساعت اشتباه/);
    expect(screen.getAllByTestId("late-entry")[0]).toHaveTextContent("دلیل ثبت: دلیل ساختگی");
    expect(screen.queryByTestId("late-void")).toBeNull();
  });

  it("a lost answer goes out again with the same key", async () => {
    let n = 0;
    const calls = show("production_manager", () => [row()], undefined, { [VOID]: () => { n += 1; if (n === 1) throw new TypeError("Failed to fetch"); return json(gone()); } });
    const user = await openVoid();
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("not-saved")).toHaveTextContent("ذخیره نشد");
    await user.click(screen.getByTestId("retry-same"));
    await screen.findByTestId("saved");
    const [a, b] = calls.filter((c) => c.path.endsWith("/void"));
    expect(b?.key).toBe(a?.key);
  });

  it("a colleague voided it meanwhile: nothing is asked any more", async () => {
    let now = row();
    show("production_manager", () => [now], undefined, { [VOID]: () => { now = gone(); return new Response(JSON.stringify({ type: "about:blank", title: "x", status: 412, code: "VERSION_CONFLICT", message_fa: "خطای ساختگی", request_id: id(99), errors: [] }), { status: 412, headers: { "Content-Type": "application/problem+json", "X-Request-ID": id(99) } }); } });
    const user = await openVoid();
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("gone-dialog")).toHaveTextContent("قبلاً باطل شده است");
  });

  it("the supervisor of the line reads the entries and cannot void one", async () => {
    show("line_supervisor", () => [row(), gone()]);
    await openEntries();
    expect(screen.getByTestId("late-void-note")).toHaveTextContent("مدیر ساختگی");
    expect(screen.queryByTestId("late-void")).toBeNull();
  });
});

it("a stop of an earlier day: times of the factory, over midnight, still running", () => {
  expect(lateSpan("2026-12-20", "23:50", "00:10")).toEqual({ started_at: "2026-12-20T20:20:00.000Z", ended_at: "2026-12-20T20:40:00.000Z", nextDay: true });
  expect(lateSpan("2026-12-20", "08:00", null)).toEqual({ started_at: "2026-12-20T04:30:00.000Z", nextDay: false });
  expect(lateSpan("2026-12-20", "۸:۰۰", "9:05")).toEqual({ started_at: "2026-12-20T04:30:00.000Z", ended_at: "2026-12-20T05:35:00.000Z", nextDay: false }); // REV-1223
  for (const bad of [[null, "08:00", "09:00"], ["2026-12-20", "8.00", "09:00"], ["2026-12-20", "08:00", "24:00"], ["2026-12-20", "08:00", "08:00"], ["2026-12-20", "08:00", ""]] as [string | null, string, string][]) expect(lateSpan(...bad)).toBeNull();
});
