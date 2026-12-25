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
const row = (over: object = {}) => ({ production_downtime_id: STOP, line_id: LINE, station_id: null, activity_id: null, reason_code_id: REASON, machine_downtime_id: null, started_at: `${DAY}T05:00:00Z`, ended_at: `${DAY}T05:20:00Z`, status: "RESOLVED", recorded_by: ME, recorded_at: NOW, recorded_late: true, late_reason: "دلیل ساختگی", row_version: 2, ...over });

function show(role: string, stops: () => object[] = () => []): { method: string; path: string; body: unknown }[] {
  const calls: { method: string; path: string; body: unknown }[] = [];
  const routes: Record<string, () => Response> = {
    "GET /version": () => json({ api_version: "v1", contract_version: "0.19.0-draft", build_commit: "abcdef1234567", environment: "dev" }),
    "GET /auth/session": () => json({ session_handle: "s1", state: "ACTIVE", user_id: ME, created_at: NOW, last_seen_at: NOW, expires_at: NOW, mfa_verified_at: NOW, network_zone: "INTERNAL" }),
    "GET /me": () => json({ user: { user_id: ME, username: "syn.pm", display_name: "کاربر ساختگی", status: "ACTIVE", account_kind: "PERSON", network_policy: "ANY_WITH_MFA_OUTSIDE", mfa_enrolled: true, created_at: NOW, created_by: null, row_version: 1 }, roles: [], positions: [] }),
    "GET /me/permissions": () => json({ user_id: ME, computed_at: NOW, grants: ACTIONS.map((a) => ({ action: a, scope: { kind: "GLOBAL" }, via_role: role })) }),
    "GET /production/line-board": () => json({ items: [{ line_id: LINE, line_code: "SYN-L", line_title_fa: "خط ساختگی یک", shift_instance_id: null, work_batch_id: null, batch_no: null, serial_number: null, batch_operation_id: null, opc_operation_id: null, operation_title_fa: null, wip_ready_qty: 0, out_qty: 0, earned_standard_person_min: null, standard_state: "NO_STANDARD", open_downtime_count: 0 }], as_of: NOW, truncated: false }),
    "GET /production/reason-codes": () => page([{ reason_code_id: REASON, kind: "LINE_STOP", code: "SYN", title_fa: "علت ساختگی", outside_operator_control: true, needs_machine: false, status: "ACTIVE", row_version: 1 }]),
    "GET /production/downtimes": () => page(stops()),
    "POST /production/downtimes": () => json(row(), 201),
  };
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const c = { method: init?.method ?? "GET", path: (url.split("?")[0] ?? "").replace("/api/v1", ""), body: typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : null };
    calls.push(c);
    return Promise.resolve(routes[`${c.method} ${c.path}`]?.() ?? page([]));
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

it("a stop of an earlier day: times of the factory, over midnight, still running", () => {
  expect(lateSpan("2026-12-20", "23:50", "00:10")).toEqual({ started_at: "2026-12-20T20:20:00.000Z", ended_at: "2026-12-20T20:40:00.000Z", nextDay: true });
  expect(lateSpan("2026-12-20", "08:00", null)).toEqual({ started_at: "2026-12-20T04:30:00.000Z", nextDay: false });
  for (const bad of [[null, "08:00", "09:00"], ["2026-12-20", "8:00", "09:00"], ["2026-12-20", "08:00", "24:00"], ["2026-12-20", "08:00", "08:00"], ["2026-12-20", "08:00", ""]] as [string | null, string, string][]) expect(lateSpan(...bad)).toBeNull();
});
