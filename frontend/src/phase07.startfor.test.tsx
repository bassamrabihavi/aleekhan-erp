// Page 28: the supervisor starts and resumes work for other people (DEC-160). The rest of the
// page is in phase07.test.tsx. Every value is SYNTHETIC (SYN-…).
import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { App } from "./App";
import { forgetIntents } from "./lib/useIntent";
import { createQueryClient } from "./queryClient";

const id = (n: number) => `a7000000-0000-7000-8000-${String(n).padStart(12, "0")}`;
const [ME, LINE, OTHER, BATCH, CUT, SEW, GATE, REWORK, ACT, ANNA, BEH, ACT2] = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12].map(id) as [string, string, string, string, string, string, string, string, string, string, string, string];
const NOW = new Date().toISOString();
interface Call { method: string; path: string; params: URLSearchParams; body: unknown; headers: Record<string, string> }
type Handler = (c: Call) => Response | Promise<Response>;
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": status >= 400 ? "application/problem+json" : "application/json", "X-Request-ID": id(99) } });
const page = (items: unknown[]) => json({ items, page: { page_size: 100, next_cursor: null }, as_of: NOW });
const refusal = (status: number, code: string, field = "", reason?: string) => json({ type: "about:blank", title: code, status, code, message_fa: "خطای ساختگی", request_id: id(99), errors: reason ? [{ field, code: reason, message_fa: "" }] : [] }, status);
const ACTIONS = ["production.batch.read", "production.shift.read", "production.shift.manage", "production.performance.read", "production.activity.read", "production.activity.record", "production.rework.read", "production.station.read", "resource.workforce.read", "maintenance.machine.read"];

const row = (line: string, title: string, over: object = {}) => ({ line_id: line, line_code: "SYN-L", line_title_fa: title, shift_instance_id: null, work_batch_id: null, batch_no: null, serial_number: null, batch_operation_id: null, opc_operation_id: null, operation_title_fa: null, wip_ready_qty: 0, out_qty: 0, earned_standard_person_min: null, standard_state: "NOT_DECIDED", open_downtime_count: 0, ...over });
const op = (pk: string, title: string, over: object = {}) => ({ batch_operation_id: pk, opc_operation_id: id(50), seq_label: "10", title_fa: title, line_id: LINE, state: "OPEN", quality_gate: false, wip_ready_qty: 3, out_qty: 0, start_blockers: [] as string[], row_version: 1, ...over });
const activity = (over: object = {}) => ({ activity_id: ACT, batch_operation_id: CUT, pass_kind: "FIRST", rework_order_id: null, state: "RUNNING", participants: [{ member_id: BEH, from_at: NOW, to_at: null }], station_id: null, machine_id: null, started_at: NOW, closed_at: null, overlap_flag: false, warnings: [], row_version: 2, ...over });
const batch = { work_batch_id: BATCH, batch_no: "WB-1405-CD53", serial_number: "63001", status: "WORK_IN_PROGRESS" };
const member = (pk: string, name: string, line: string | null) => ({ member_id: pk, display_label: name, user_id: null, home_line_id: line, crew_code: null, status: "ACTIVE", row_version: 1 });

/** The answer of getStartNeeds; `able`: who has the skill. */
const needs = (c: Call, over: object = {}, able: readonly string[] = [ANNA, BEH]) => ({ batch_operation_id: CUT, max_persons: 2, machine_classes: [], skill_needed: false, people: (c.params.get("member_ids") ?? "").split(",").filter(Boolean).map((m) => ({ member_id: m, skill_approved: !("skill_needed" in over) || able.includes(m) })), ...over });
const NEEDS = `GET /production/batch-operations/${CUT}/start-needs`;

function show(routes: Record<string, Handler> = {}, actions = ACTIONS): Call[] {
  const calls: Call[] = [];
  const base: Record<string, Handler> = {
    "GET /version": () => json({ api_version: "v1", contract_version: "0.19.0-draft", build_commit: "abcdef1234567", environment: "dev" }),
    "GET /auth/session": () => json({ session_handle: "s1", state: "ACTIVE", user_id: ME, created_at: NOW, last_seen_at: NOW, expires_at: NOW, mfa_verified_at: NOW, network_zone: "INTERNAL" }),
    "GET /me": () => json({ user: { user_id: ME, username: "syn.sup", display_name: "سرپرست ساختگی", status: "ACTIVE", account_kind: "PERSON", network_policy: "ANY_WITH_MFA_OUTSIDE", mfa_enrolled: true, created_at: NOW, created_by: null, row_version: 1 }, roles: [], positions: [] }),
    "GET /me/permissions": () => json({ user_id: ME, computed_at: NOW, grants: actions.map((a) => ({ action: a, scope: { kind: "GLOBAL" }, via_role: "line_supervisor" })) }),
    "GET /production/line-board": () => json({ items: [row(LINE, "خط ساختگی یک", { work_batch_id: BATCH, batch_operation_id: CUT, operation_title_fa: "برش ساختگی" }), row(OTHER, "خط ساختگی دو")], as_of: NOW, truncated: false }),
    "GET /production/batches": () => page([batch]),
    [`GET /production/batches/${BATCH}`]: () => json(batch),
    [`GET /production/batches/${BATCH}/operations`]: () => json({ items: [op(CUT, "برش ساختگی"), op(SEW, "دوخت ساختگی", { start_blockers: ["TOOL_NOT_READY"] }), op(GATE, "کنترل ساختگی", { quality_gate: true }), op(id(20), "بسته‌بندی ساختگی", { wip_ready_qty: 0, start_blockers: ["OUTPUT_EXCEEDS_INPUT"] }), op(id(21), "کار خط دیگر", { line_id: OTHER })] }),
    "GET /production/rework-orders": () => page([{ rework_order_id: REWORK, work_batch_id: BATCH, batch_operation_id: CUT, origin: "STATION", qty: 3, returned_qty: 1, scrapped_qty: 0, work_operation_ids: [], state: "IN_PROGRESS", row_version: 1 }]),
    "GET /production/activities": (c) => page(c.params.get("state") === "RUNNING" ? [activity()] : []),
    "GET /resources/workforce": () => page([member(ANNA, "الف ساختگی", LINE), member(BEH, "ب ساختگی", OTHER), member(id(13), "ج ساختگی", null)]),
    [`GET /resources/workforce/${BEH}/skills`]: () => page([{ skill_validity_id: id(60), skill_status: "TRAINED", valid_from: "2020-01-01", valid_to: null, status: "APPROVED" }]),
    [`GET /production/batch-operations/${CUT}/start-needs`]: (c) => json(needs(c)),
    [`GET /production/lines/${LINE}/helpers`]: () => json({ items: [], truncated: false }),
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

async function openStart() {
  const user = userEvent.setup();
  await waitFor(() => { expect(screen.getByTestId("start-for-open")).toBeEnabled(); });
  await user.click(screen.getByTestId("start-for-open"));
  await screen.findByTestId("start-for-work");
  return user;
}
async function choosePeople(work: number, ...people: number[]) {
  const user = await openStart();
  await user.click(screen.getAllByTestId("start-for-work-option")[work] as HTMLElement);
  await user.click(screen.getByTestId("step-go"));
  await waitFor(() => { expect(screen.getAllByTestId("start-for-person")).toHaveLength(3); });
  for (const n of people) await user.click(screen.getAllByTestId("start-for-person")[n] as HTMLElement);
  return user;
}
const START = `POST /production/batch-operations/${CUT}/activities`;

describe("page 28, work for other people", () => {
  it("shows the ready work of this line only, and why some of it cannot start", async () => {
    show();
    await openStart();
    const list = screen.getByTestId("start-for-work");
    expect(within(list).getAllByRole("radio")).toHaveLength(3);
    expect(list).toHaveTextContent("برش ساختگی۳ عدد آماده");
    expect(list).toHaveTextContent("دوخت ساختگیقابل شروع نیست: ابزار این عملیات آماده نیست.");
    expect(list).toHaveTextContent("دوباره‌کاری برش ساختگی۲ عدد باز");
    expect(screen.getAllByTestId("start-for-work-option")[1]).toBeDisabled();
    for (const x of ["کنترل ساختگی", "بسته‌بندی ساختگی", "کار خط دیگر"]) expect(list).not.toHaveTextContent(x);
  });

  it("says of a person what this role may read before the button is pressed", async () => {
    show({ [NEEDS]: (c) => json(needs(c, { skill_needed: true }, [BEH])) });
    await choosePeople(0, 0, 1);
    await waitFor(() => { expect(screen.getAllByTestId("start-for-note")[1]).toHaveTextContent("مهارت لازم این کار را دارد"); });
    const [a, b, c] = screen.getAllByTestId("start-for-note").map((x) => x.textContent);
    expect(a).toBe("مهارت لازم این کار را ندارد.");
    expect(b).toBe("از خط ساختگی دو. همین کار را اکنون در دست دارد. مهارت لازم این کار را دارد.");
    expect(c).toBe("خطی برای او ثبت نشده است؛ خودش کاری را شروع نمی‌کند."); // nobody asked about him
    expect(screen.getByTestId("start-for-refused")).toHaveTextContent("الف ساختگی مهارت لازم این کار را ندارد؛ نفر دیگری انتخاب کنید.");
    expect(screen.getByTestId("step-go")).toBeDisabled();
  });

  it("says how many people the work takes, and lets the button go again", async () => {
    show({ [NEEDS]: (c) => json(needs(c, { max_persons: 1 })) });
    const user = await choosePeople(0, 0, 1);
    expect(await screen.findByTestId("start-for-needs")).toHaveTextContent("حداکثر ۱ نفر");
    expect(await screen.findByTestId("start-for-refused")).toHaveTextContent("این کار حداکثر ۱ نفر می‌گیرد");
    expect(screen.getByTestId("step-go")).toBeDisabled();
    await user.click(screen.getAllByTestId("start-for-person")[1] as HTMLElement);
    await waitFor(() => { expect(screen.getByTestId("step-go")).toBeEnabled(); });
  });

  it("asks for a machine of the right kind and offers only those", async () => {
    const machine = (n: number, kind: number, title: string) => ({ machine_id: id(n), code: "SYN", title_fa: title, resource_class_id: id(kind), home_line_id: LINE, shared: false, slots_approved: 1, slots_proposed: null, status: "IN_SERVICE", row_version: 1 });
    const calls = show({
      [NEEDS]: (c) => json(needs(c, { machine_classes: [{ resource_class_id: id(80), label_fa: "چرخ ساختگی" }] })),
      "GET /maintenance/machines": () => page([machine(70, 80, "چرخ ۱"), machine(71, 81, "پرس ۱")]),
      [START]: () => json(activity(), 201),
    });
    const user = await choosePeople(0, 0);
    expect(await screen.findByTestId("start-for-refused")).toHaveTextContent("این کار ماشین می‌خواهد (چرخ ساختگی)");
    expect(within(screen.getByTestId("start-for-machine")).getAllByRole("option").map((o) => o.textContent)).toEqual(["انتخاب کنید", "چرخ ۱"]);
    await user.selectOptions(screen.getByTestId("start-for-machine"), id(70));
    await user.click(screen.getByTestId("step-go"));
    await screen.findByTestId("saved");
    expect(posts(calls)[0]?.body).toEqual({ member_ids: [ANNA], machine_id: id(70) });
  });

  it("finds a helper of another line by name; he stays chosen when the search changes", async () => {
    const far = { member_id: id(14), display_label: "کریم دور", home_line_id: id(40), home_line_title_fa: "خط ساختگی نه", busy: true };
    const calls = show({ [`GET /production/lines/${LINE}/helpers`]: (c) => json({ items: (c.params.get("q") ?? "").startsWith("كر") ? [far] : [], truncated: true }), [START]: () => json(activity(), 201) });
    const user = await choosePeople(0);
    await user.type(screen.getByTestId("start-for-name"), "ك");
    expect(calls.some((c) => c.path.endsWith("/helpers"))).toBe(false); // two letters at least
    await user.type(screen.getByTestId("start-for-name"), "ر");
    await waitFor(() => { expect(screen.getByTestId("start-for-people")).toHaveTextContent("کریم دور"); });
    expect(screen.getByTestId("start-for-note")).toHaveTextContent("از خط ساختگی نه. اکنون مشغول کار دیگری است");
    expect(screen.getByTestId("start-for-found")).toHaveTextContent("نام را کامل‌تر بنویسید");
    await user.click(screen.getByTestId("start-for-person"));
    await user.clear(screen.getByTestId("start-for-name"));
    await waitFor(() => { expect(screen.getAllByTestId("start-for-person")).toHaveLength(4); });
    expect(screen.getAllByTestId("start-for-person").filter((x) => (x as HTMLInputElement).checked)).toHaveLength(1);
    await waitFor(() => { expect(screen.getByTestId("step-go")).toBeEnabled(); });
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("برای کریم دور شروع شد");
    expect(posts(calls)[0]?.body).toEqual({ member_ids: [id(14)] });
  });

  it("who is taken out again stays in the list and keeps the focus until the search changes (REV-1963)", async () => {
    const far = { member_id: id(14), display_label: "کریم دور", home_line_id: id(40), home_line_title_fa: "خط ساختگی نه", busy: false };
    show({ [`GET /production/lines/${LINE}/helpers`]: (c) => json({ items: c.params.get("q") === "کریم" ? [far] : [], truncated: false }) });
    const user = await choosePeople(0);
    const box = (name: string) => within(screen.getByText(name).closest("label") as HTMLElement).getByTestId<HTMLInputElement>("start-for-person");
    await user.type(screen.getByTestId("start-for-name"), "کریم");
    await user.click(await screen.findByText("کریم دور"));
    await user.clear(screen.getByTestId("start-for-name"));
    await user.type(screen.getByTestId("start-for-name"), "الف");
    await waitFor(() => { expect(screen.getAllByTestId("start-for-person")).toHaveLength(2); });
    box("کریم دور").focus();
    await user.keyboard(" ");
    expect(box("کریم دور")).not.toBeChecked();
    expect(box("کریم دور")).toHaveFocus();
    await user.keyboard(" "); // and he can be chosen again from there
    expect(box("کریم دور")).toBeChecked();
    await user.keyboard(" ");
    await user.type(screen.getByTestId("start-for-name"), " س");
    await waitFor(() => { expect(screen.queryByText("کریم دور")).toBeNull(); });
    expect(screen.getByTestId("start-for-name")).toHaveFocus();
  });

  it("two people with one name are told apart by the mark of the server, in the list, the refusal and the message (REV-1964)", async () => {
    const twin = (n: number, mark: string | null) => ({ member_id: id(n), display_label: "علی رضایی", home_line_id: id(40), home_line_title_fa: "خط ساختگی نه", busy: false, name_mark: mark });
    const other = { ...twin(16, null), display_label: "علی یکتا" };
    const calls = show({ [`GET /production/lines/${LINE}/helpers`]: () => json({ items: [twin(14, "a.rezaei"), twin(15, "ali.rezaei2"), other], truncated: false }), [START]: () => json(activity(), 201) });
    const user = await choosePeople(0);
    await user.type(screen.getByTestId("start-for-name"), "علی");
    await waitFor(() => { expect(screen.getAllByTestId("name-mark").map((x) => x.textContent)).toEqual(["a.rezaei", "ali.rezaei2"]); });
    expect(screen.getByText("علی یکتا")).toBeInTheDocument();
    await user.click(screen.getByText("ali.rezaei2"));
    await waitFor(() => { expect(screen.getByTestId("step-go")).toBeEnabled(); });
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent(/علی رضایی \(.ali\.rezaei2.\) شروع شد/);
    expect(posts(calls)[0]?.body).toEqual({ member_ids: [id(15)] });
  });

  it("two people of the own line with one name carry the mark too, before a start and before a resume (REV-1964)", async () => {
    const twins = [{ ...member(ANNA, "علی رضایی", LINE), name_mark: "a.rezaei" }, { ...member(BEH, "علی رضایی", LINE), name_mark: "ali.rezaei2" }, { ...member(id(13), "ج ساختگی", LINE), name_mark: null }];
    const calls = show({
      "GET /resources/workforce": () => page(twins),
      "GET /production/activities": (c) => page(c.params.get("state") === "PAUSED" ? [activity({ activity_id: ACT2, state: "PAUSED" })] : []),
      [START]: () => json(activity(), 201),
    });
    const user = await openStart();
    await user.click(screen.getByTestId("resume-for-open"));
    expect(await screen.findByTestId("resume-for-work")).toHaveTextContent(/علی رضایی \(.ali\.rezaei2.\)/);
    await user.keyboard("{Escape}");
    await user.click(screen.getByTestId("start-for-open"));
    await user.click((await screen.findAllByTestId("start-for-work-option"))[0] as HTMLElement);
    await user.click(screen.getByTestId("step-go"));
    await waitFor(() => { expect(screen.getAllByTestId("name-mark").map((x) => x.textContent)).toEqual(["a.rezaei", "ali.rezaei2"]); });
    await user.click(screen.getByText("ali.rezaei2"));
    await waitFor(() => { expect(screen.getByTestId("step-go")).toBeEnabled(); });
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent(/علی رضایی \(.ali\.rezaei2.\) شروع شد/);
    expect(posts(calls)[0]?.body).toEqual({ member_ids: [BEH] });
  });

  it("waiting time takes nobody and starts without people", async () => {
    const calls = show({ [NEEDS]: (c) => json(needs(c, { max_persons: 0 })), [START]: () => json(activity({ participants: [] }), 201) });
    const user = await choosePeople(0);
    await waitFor(() => { expect(screen.getByTestId("step-go")).toBeEnabled(); });
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("برش ساختگی شروع شد.");
    expect(posts(calls)[0]?.body).toEqual({ member_ids: [] });
  });

  it("starts for several people: a double click is one request with their names in the message", async () => {
    const calls = show({ [START]: () => json(activity({ overlap_flag: true }), 201) });
    const user = await choosePeople(0, 0, 1);
    expect(screen.getByTestId("step-go")).toHaveTextContent("شروع برای ۲ نفر");
    await waitFor(() => { expect(screen.getByTestId("step-go")).toBeEnabled(); });
    await user.dblClick(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("برش ساختگی برای الف ساختگی، ب ساختگی شروع شد. یکی از نفرات هم‌زمان کار باز دیگری هم دارد");
    expect(posts(calls)).toHaveLength(1);
    expect(posts(calls)[0]?.body).toEqual({ member_ids: [ANNA, BEH] });
  });

  it("rework goes to its own address; a lost answer is sent again with the same key and people", async () => {
    let n = 0;
    const calls = show({ [`POST /production/rework-orders/${REWORK}/activities`]: () => { n += 1; return n === 1 ? Promise.reject(new TypeError("Failed to fetch")) : json(activity({ pass_kind: "REWORK" }), 201); } });
    const user = await choosePeople(2, 0);
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("not-saved")).toHaveTextContent("ذخیره نشد");
    expect(screen.queryByTestId("start-for-person")).toBeNull();
    await user.click(screen.getByTestId("retry-same"));
    await screen.findByTestId("saved");
    const [x, y] = posts(calls);
    expect(x?.headers["idempotency-key"]).toBeTruthy();
    expect(y?.headers["idempotency-key"]).toBe(x?.headers["idempotency-key"]);
    expect(y?.body).toEqual(x?.body);
  });

  it("without the conditions the button works, and a refusal of the server says what to do", async () => {
    let n = 0;
    show({ [NEEDS]: () => refusal(500, "INTERNAL"), [START]: () => { n += 1; return n === 1 ? refusal(409, "CONFLICT", "", "SKILL_NOT_APPROVED") : refusal(400, "VALIDATION_FAILED", "machine_id", "REQUIRED"); } });
    const user = await choosePeople(0, 0);
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByText("مهارت لازم این عملیات برای همه این نفرات ثبت و تأیید نشده است.")).toBeInTheDocument();
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByText("این عملیات ماشین لازم دارد؛ ماشین را انتخاب کنید.")).toBeInTheDocument();
    expect(screen.getByTestId("start-for-dialog")).not.toHaveTextContent("machine_id");
  });

  it("without the right to record the button is off and says why", async () => {
    show({}, ACTIONS.filter((a) => a !== "production.activity.record"));
    expect(await screen.findByTestId("start-for-open")).toBeDisabled();
    expect(screen.getByTestId("tools-why")).toHaveTextContent("این کار برای نقش شما نیست.");
  });

  const pausedWork = (over: object = {}) => activity({ activity_id: ACT2, state: "PAUSED", participants: [{ member_id: BEH, from_at: NOW, to_at: NOW }], row_version: 5, ...over });
  async function openResume() {
    const user = await openStart();
    await user.click(await screen.findByTestId("resume-for-open"));
    await waitFor(() => { expect(screen.getByTestId("resume-for-work")).toHaveTextContent("برش ساختگی"); });
    return user;
  }

  it("resumes the paused work of a helper with its version; a colleague was faster: look first, the focus stays in the dialog", async () => {
    let version = 5;
    const calls = show({
      "GET /production/activities": (c) => page(c.params.get("state") === "PAUSED" ? [pausedWork({ row_version: version })] : []),
      [`POST /production/activities/${ACT2}/resume`]: (c) => { if (c.headers["if-match"]?.includes("5")) { version = 7; return refusal(412, "VERSION_CONFLICT"); } return json(activity({ activity_id: ACT2, row_version: 8 })); },
    });
    const user = await openResume();
    expect(screen.getByTestId("resume-for-work")).toHaveTextContent("ب ساختگی");
    expect(screen.getByTestId("batch-no")).toHaveTextContent(/^WB-1405-CD53$/);
    await user.click(screen.getByTestId("resume-for-work-option"));
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("changed")).toHaveTextContent("ثبت نشد");
    await waitFor(() => { expect(screen.getByTestId("look")).toBeEnabled(); });
    await user.click(screen.getByTestId("look"));
    expect(screen.getByTestId("resume-for-dialog")).toContainElement(document.activeElement as HTMLElement); // REV-1224
    await user.click(screen.getByTestId("step-go"));
    expect(await screen.findByTestId("saved")).toHaveTextContent("کار برای ب ساختگی ادامه یافت");
    expect(posts(calls).map((c) => c.headers["if-match"])).toEqual(['"5"', '"7"']);
  });

  it("paused rework of a finished operation is found through its order; what stops it is said", async () => {
    show({
      "GET /production/activities": (c) => page(c.params.get("state") === "PAUSED" ? [pausedWork({ batch_operation_id: SEW, pass_kind: "REWORK", rework_order_id: REWORK })] : []),
      [`GET /production/rework-orders/${REWORK}`]: () => json({ rework_order_id: REWORK, work_batch_id: BATCH, batch_operation_id: SEW, qty: 3, returned_qty: 1, scrapped_qty: 0, state: "IN_PROGRESS" }),
    });
    const user = await openStart();
    await user.click(await screen.findByTestId("resume-for-open"));
    await waitFor(() => { expect(screen.getByTestId("resume-for-work")).toHaveTextContent("دوباره‌کاری دوخت ساختگی"); });
    expect(screen.getByTestId("resume-for-work")).toHaveTextContent("قابل ادامه نیست: ابزار این عملیات آماده نیست.");
    expect(screen.getByTestId("resume-for-work-option")).toBeDisabled();
  });
});
