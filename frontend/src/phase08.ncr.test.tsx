// PHASE_08 / 08.5d: page 50 on the real API of cases, actions and permits. Rendered through <App /> with a stubbed fetch that
// checks what the page sends; every value is SYNTHETIC (SYN-…).
import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { PERM8, type CapaAction, type Ncr } from "./api/phase08";
import { App } from "./App";
import { mayPlan, nextStep } from "./lib/caseFlow";
import { permitState } from "./lib/labels08qa";
import { caseHref, placeOf, readCaseRoute, readPlace } from "./lib/qaLinks";
import { dayEnd, dayOf, dayStart } from "./lib/tehranDay";
import { createQueryClient } from "./queryClient";

const RID = "11111111-2222-4333-8444-555555555555";
const ME = "aaaaaaaa-0000-4000-8000-000000000001";
const OTHER = "aaaaaaaa-0000-4000-8000-000000000002";
const NOW = new Date().toISOString();
const LATER = new Date(Date.now() + 86_400_000 * 9).toISOString();
const id = (n: number) => `f5000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const [NCR, ACT, SER, LOT, GA1, GA, SPEC, PERMIT, FILE, DEF, HOLD, INS, SUB] = Array.from({ length: 13 }, (_, n) => id(n + 1)) as [string, string, string, string, string, string, string, string, string, string, string, string, string];

interface Call { method: string; path: string; body: Record<string, unknown> | null; headers: Record<string, string> }
type Handler = () => Response;
function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": status >= 400 ? "application/problem+json" : "application/json", "X-Request-ID": RID } });
}
const page = (items: unknown[]) => () => json({ items, page: { page_size: 50, next_cursor: null } });
const refuse = (status: number, code: string, field: string) => () => json({ type: "about:blank", title: "x", status, code: "VALIDATION_FAILED", message_fa: "درخواست پذیرفته نشد", request_id: RID, errors: [{ field, code, message: "x" }] }, status);
const broken = () => json({ type: "about:blank", title: "x", status: 500, code: "INTERNAL", message_fa: "خطا", request_id: RID }, 500);

const ncr: Ncr = {
  ncr_id: NCR, ncr_no: "SYN-NCR-1", state: "OPEN", subject_kind: "SERIAL", material_lot_id: null, serial_id: SER, required_grade_text: "A+", severity: "CRITICAL", defect_ids: [DEF], title_fa: "عنوان ساختگی",
  description_fa: "شرح ساختگی", affected_quantity_text: null, affected_uom: null, containment_note: null, contained_by: null, contained_at: null, root_cause_fa: null, investigated_by: null, investigated_at: null, action_plan_approved_by: null, action_plan_approved_at: null, verification: null, closure: null,
  created_by: OTHER, created_at: NOW, row_version: 4,
};
const act: CapaAction = {
  capa_action_id: ACT, ncr_id: NCR, action_no: 1, kind: "CORRECTIVE", state: "APPROVED", description_fa: "اقدام ساختگی", owner_user_id: OTHER, due_at: null, completed_by: null, completed_at: null, effectiveness_checks: [],
  supersedes_action_id: null, superseded_by_action_id: null, cancel_reason: null, created_by: OTHER, created_at: NOW, row_version: 6,
};
const permit: Record<string, unknown> & { customer_consent_document_revision_id: string | null } = {
  deviation_permit_id: PERMIT, permit_no: "SYN-DP-1", kind: "GRADE_DIFFERENCE", state: "SUBMITTED", serial_id: SER, spec_revision_id: SPEC, required_grade_id: GA1, accepted_grade_id: GA, quantity: 10, reserved_quantity: 4,
  remaining_quantity: 6, dispatched_quantity: 1, unit: "PIECE", valid_from: NOW, valid_to: LATER, justification_fa: "دلیل ساختگی", customer_consent_document_revision_id: FILE, approvals: [] as unknown[],
  missing_capacities: ["COMMERCIAL", "QA"], created_by: OTHER, created_at: NOW, row_version: 3,
};
const file = { document_revision_id: FILE, title_fa: "مدرک ساختگی", original_name: "syn.pdf", size_bytes: 9, uploaded_at: NOW, attached: false, scan_status: "CLEAN" };
const grade = (pk: string, code: string, rank: number) => ({ grade_id: pk, code, name_fa: code, applies_to: "PRODUCT", rank, status: "APPROVED" });
const sub = { qc_submission_id: SUB, work_batch_id: id(90), batch_no: null, serial_id: SER, serial_number: null, is_final_gate: true, submission_no: 1, origin: "FIRST", submitted_quantity: { quantity: 10, unit: "PIECE" }, released_quantity: 0, rework_quantity: 0, scrap_quantity: 0, held_quantity: 0, undecided_quantity: 10, submitted_at: NOW };

const READ = [PERM8.inspectionRead, PERM8.ncrRead, PERM8.deviationRead, PERM8.defectRead, PERM8.specRead, PERM8.gradeRead, PERM8.releaseRead];
const INSPECTOR = [...READ, PERM8.ncrCreate, PERM8.ncrManage, PERM8.capaManage, PERM8.capaComplete, PERM8.deviationRequest, PERM8.evidenceUpload, PERM8.inspectionRecord];
const MANAGER = [...READ, PERM8.ncrApprove, PERM8.ncrVerify, PERM8.ncrClose, PERM8.capaCheck, PERM8.deviationApprove, PERM8.deviationRevoke, PERM8.evidenceUpload];
const COMMERCIAL = [PERM8.deviationRead, PERM8.deviationApprove, PERM8.gradeRead];

function start(actions: string[], extra: Record<string, Handler> = {}, hash = "#/qa/nonconformity", role = "syn_role"): Call[] {
  const routes: Record<string, Handler> = {
    "GET /version": () => json({ api_version: "v1", contract_version: "0.22.0-draft", build_commit: "abcdef1234567", environment: "dev" }),
    "GET /auth/session": () => json({ session_handle: "s1", state: "ACTIVE", user_id: ME, created_at: NOW, last_seen_at: NOW, expires_at: NOW, mfa_verified_at: NOW, network_zone: "INTERNAL" }),
    "GET /me": () => json({ user: { user_id: ME, username: "syn.user", display_name: "کاربر ساختگی", status: "ACTIVE", account_kind: "PERSON", network_policy: "ANY_WITH_MFA_OUTSIDE", mfa_enrolled: true, created_at: NOW, created_by: null, row_version: 1 }, roles: [], positions: [] }),
    "GET /me/permissions": () => json({ user_id: ME, computed_at: NOW, grants: actions.map((a) => ({ action: a, scope: { kind: "GLOBAL" }, via_role: role })) }),
    "GET /quality/grades": page([grade(GA1, "A+", 1), grade(GA, "A", 2)]),
    "GET /quality/defects": page([{ defect_id: DEF, code: "SYN", name_fa: "عیب ساختگی", applies_to: "PRODUCT", severity: "CRITICAL", status: "APPROVED" }]),
    "GET /quality/release-status": () => json({ serial_id: SER, required_grade: { required_grade_text: "A+", grade_id: GA1, mapping: "EXACT_CODE" } }),
    "GET /quality/specs": page([{ spec_id: id(50), code: "SYN", title_fa: "استاندارد ساختگی", subject: "PRODUCT", material_id: null, customer_id: id(51), product_class_id: null, approved_revision_id: SPEC }]),
    [`GET /quality/spec-revisions/${SPEC}`]: () => json({ spec_revision_id: SPEC, spec_id: id(50), revision_no: 2, status: "APPROVED", characteristics: [], grade_criteria: [] }),
    "GET /quality/qc-submissions": page([sub]),
    [`GET /quality/ncrs/${NCR}/files`]: page([file]),
    [`GET /quality/deviation-permits/${PERMIT}/files`]: page([file]),
    ...extra,
  };
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const path = (url.split("?")[0] ?? url).replace("/api/v1", "");
    const method = init?.method ?? "GET";
    calls.push({ method, path, body: typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : null, headers: Object.fromEntries(new Headers(init?.headers).entries()) });
    const r = routes[`${method} ${path}`]?.() ?? (method === "GET" ? page([])() : null);
    return r ? Promise.resolve(r) : Promise.reject(new TypeError(`unrouted ${method} ${path}`));
  }));
  window.location.hash = hash;
  render(<QueryClientProvider client={createQueryClient()}><App /></QueryClientProvider>);
  return calls;
}
const writes = (calls: Call[]) => calls.filter((c) => c.method !== "GET");
const oneCase = (n: Partial<Ncr>, actions: CapaAction[] = []): Record<string, Handler> => ({
  "GET /quality/ncrs": page([{ ...ncr, ...n }]), [`GET /quality/ncrs/${NCR}`]: () => json({ ...ncr, ...n }), "GET /quality/capa-actions": page(actions),
});
const onePermit = (p: Record<string, unknown> = {}): Record<string, Handler> => ({ "GET /quality/deviation-permits": page([{ ...permit, ...p }]), [`GET /quality/deviation-permits/${PERMIT}`]: () => json({ ...permit, ...p }) });
type User = ReturnType<typeof userEvent.setup>;
async function openCase(user: User): Promise<HTMLElement> {
  await user.click(await screen.findByTestId("ncr-open"));
  const d = await screen.findByTestId("ncr-dialog");
  await within(d).findByTestId("case-next");
  return d;
}
async function openPermit(user: User): Promise<HTMLElement> {
  await user.click(await screen.findByTestId("permit-open"));
  const d = await screen.findByTestId("permit-dialog");
  await within(d).findByTestId("permit-facts");
  return d;
}

afterEach(() => {
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("page 50: who does the next step", () => {
  const all = () => true;
  const only = (...p: string[]) => (x: string) => p.includes(x);
  it.each<[string, Partial<Ncr>, Partial<CapaAction>[], number, string | null]>([
    ["open", { state: "OPEN" }, [], 1, "contain"],
    ["contained", { state: "CONTAINED" }, [], 2, "investigate"],
    ["analysed, no action", { state: "INVESTIGATED" }, [], 3, "plan"],
    ["analysed, only a preventive action", { state: "INVESTIGATED" }, [{ state: "PLANNED", kind: "PREVENTIVE" }], 3, "plan"],
    ["analysed, planned", { state: "INVESTIGATED" }, [{ state: "PLANNED" }], 3, "approve"],
    ["action runs", { state: "ACTION_APPROVED" }, [{ state: "APPROVED" }], 4, "complete"],
    ["action done", { state: "ACTION_APPROVED" }, [{ state: "DONE" }], 5, "check"],
    ["action failed", { state: "ACTION_APPROVED" }, [{ state: "NOT_EFFECTIVE" }], 3, "plan"],
    ["failed and answered", { state: "ACTION_APPROVED" }, [{ state: "NOT_EFFECTIVE", superseded_by_action_id: id(70) }, { state: "EFFECTIVE" }], 5, "verify"],
    ["verified", { state: "VERIFIED" }, [{ state: "EFFECTIVE" }], 6, "close"],
    ["closed", { state: "CLOSED" }, [{ state: "EFFECTIVE" }], 7, null],
  ])("%s", (_name, n, actions, at, work) => {
    const next = nextStep({ ...ncr, ...n }, actions.map((a) => ({ ...act, ...a })), "nobody", all);
    expect([next.at, next.work]).toEqual([at, work]);
  });

  it("nobody decides on his own work, and a missing right names who has it", () => {
    const done = { ...act, state: "DONE" as const };
    const running = { ...ncr, state: "ACTION_APPROVED" as const };
    expect(nextStep(running, [{ ...done, owner_user_id: ME }], ME, all).why).toContain("مدیر کیفیت دیگری");
    expect(nextStep(running, [{ ...done, completed_by: ME }], ME, all).why).toContain("مدیر کیفیت دیگری");
    expect(nextStep({ ...ncr, state: "VERIFIED", created_by: ME }, [], ME, all).why).toContain("مدیر کیفیت دیگری");
    expect(nextStep({ ...ncr, state: "INVESTIGATED" }, [{ ...act, state: "PLANNED", created_by: ME }], ME, all).why).toContain("مدیر کیفیت دیگری");
    expect(nextStep({ ...running, contained_by: ME }, [done], ME, all).why).toContain("مدیر کیفیت دیگری");
    expect(nextStep({ ...ncr, state: "VERIFIED", investigated_by: ME }, [], ME, all).why).toContain("مدیر کیفیت دیگری");
    // approving the plan asks for somebody else than the author only, as on the server
    expect(nextStep({ ...ncr, state: "INVESTIGATED", contained_by: ME }, [{ ...act, state: "PLANNED" }], ME, all).why).toBeNull();
    expect(nextStep(running, [done], ME, all).why).toBeNull();
    expect(nextStep(ncr, [], ME, only(PERM8.ncrVerify)).why).toBe("این قدم با بازرس کیفیت است.");
    expect(nextStep(running, [act], ME, all).why).toBe("این قدم با مسئول همان اقدام است.");
  });

  it("an action is planned after the analysis, and again only where one failed or was cancelled", () => {
    expect(mayPlan({ ...ncr, state: "INVESTIGATED" }, [])).toBe(true);
    expect(mayPlan({ ...ncr, state: "ACTION_APPROVED" }, [act])).toBe(false);
    expect(mayPlan({ ...ncr, state: "ACTION_APPROVED" }, [{ ...act, state: "CANCELLED" }])).toBe(true);
    expect(mayPlan({ ...ncr, state: "CLOSED" }, [{ ...act, state: "CANCELLED" }])).toBe(false);
  });
});

describe("links, days and states", () => {
  it("leads from a waiting decision to the case and back, and to no other address", () => {
    const from = `${placeOf("products/sub", SUB)}/${INS}`;
    expect(readCaseRoute(caseHref(NCR, from).slice(1))).toEqual({ ncr: NCR, permit: null, back: from });
    expect(readPlace(from)).toEqual({ kind: "products/sub", id: SUB, inspection: INS });
    expect(readCaseRoute(`/qa/nonconformity/${NCR}/from/security/users`).back).toBeNull();
    expect(readCaseRoute(`/qa/nonconformity/${NCR}/from//evil.example`).back).toBeNull();
    expect(readCaseRoute("/qa/nonconformity")).toEqual({ ncr: null, permit: null, back: null });
  });
  it("a day is the day in Tehran", () => {
    expect(dayStart("2030-01-10")).toBe("2030-01-09T20:30:00Z");
    expect(dayEnd("2030-01-10")).toBe("2030-01-10T20:29:59Z");
    expect(dayOf("2030-01-09T20:30:00Z")).toBe("2030-01-10");
    expect(dayOf(null)).toBeNull();
  });
  it("an approved permit counts only inside its time", () => {
    const t = Date.parse("2030-01-10T00:00:00Z");
    const p = { state: "APPROVED", valid_from: "2030-01-01T00:00:00Z", valid_to: "2030-02-01T00:00:00Z" };
    expect(permitState(p, t).label).toBe("معتبر");
    expect(permitState({ ...p, valid_to: "2030-01-09T00:00:00Z" }, t).label).toBe("مدت تمام شد");
    expect(permitState({ ...p, valid_from: "2030-01-11T00:00:00Z" }, t).label).toContain("هنوز شروع نشده");
    expect(permitState({ ...p, state: "REVOKED" }, t).label).toBe("لغو شد");
  });
});

describe("page 50: what it says", () => {
  it("counts open matters only and names goods, defect and who is next", async () => {
    start(MANAGER, { "GET /quality/ncrs": page([ncr, { ...ncr, ncr_id: id(60), ncr_no: "SYN-NCR-2", state: "CLOSED" }]), "GET /quality/capa-actions": page([{ ...act, state: "DONE" }]), ...onePermit({ state: "APPROVED", missing_capacities: [] }) });
    const row = await screen.findByTestId("ncr-row");
    expect(row).toHaveTextContent(SER.slice(0, 8));
    await waitFor(() => { expect(row).toHaveTextContent("عیب ساختگی"); });
    expect(row).toHaveTextContent("A+");
    expect(within(row).getByTestId("ncr-next")).toHaveTextContent("در انتظار بازرس کیفیت");
    for (const [k, v] of [["kpi-ncr-open", "۱"], ["kpi-ncr-critical", "۱"], ["kpi-capa-check", "۱"], ["kpi-permits", "۱"]] as const) await waitFor(() => { expect(within(screen.getByTestId(k)).getByText(v)).toBeInTheDocument(); });
    await userEvent.setup().click(screen.getByRole("button", { name: "همه" }));
    expect(await screen.findAllByTestId("ncr-row")).toHaveLength(2);
    expect(screen.getByTestId("permit-row")).toHaveTextContent("۶ عدد");
  });

  it("what failed or is not allowed is «—», never zero", async () => {
    start(COMMERCIAL, { "GET /quality/deviation-permits": broken });
    expect(await screen.findByTestId("cases-denied")).toBeInTheDocument();
    await waitFor(() => { expect(screen.getByTestId("kpi-permits")).toHaveTextContent("—"); });
    expect(screen.getByTestId("kpi-ncr-open")).toHaveTextContent("—");
  });

  it("empty lists are said in words; without any right nothing is read", async () => {
    start(READ);
    expect(await screen.findByText("پرونده بازی وجود ندارد.")).toBeInTheDocument();
    expect(await screen.findByText("هنوز درخواستی ثبت نشده است.")).toBeInTheDocument();
  });
  it("no right: no list is asked for", async () => {
    const calls = start(["platform.document.read"]);
    expect(await screen.findByTestId("page-nonconformity")).toBeInTheDocument();
    expect(calls.filter((c) => c.path.startsWith("/quality/"))).toEqual([]);
  });

  it.each([["inspector", INSPECTOR], ["manager", MANAGER], ["commercial", COMMERCIAL], ["reader", READ]])("shows no decision number, permission or machine word (%s)", async (_who, actions) => {
    start(actions, { ...oneCase({ state: "ACTION_APPROVED" }, [act]), ...onePermit() });
    const user = userEvent.setup();
    const clean = () => {
      const seen = [document.body.textContent, ...[...document.querySelectorAll("[title],[aria-label],[placeholder]")].flatMap((e) => ["title", "aria-label", "placeholder"].map((a) => e.getAttribute(a) ?? ""))].join("\n");
      expect(seen).not.toMatch(/(DEC|REV)-?\d+/);
      expect(seen).not.toMatch(/[a-z_]+\.[a-z_]+\.[a-z_]+/);
      expect(seen).not.toMatch(/\b[A-Z]{3,}_[A-Z_]+\b/);
      expect(seen).not.toMatch(/\b(PIECE|CRITICAL|GRADE|SERIAL|CORRECTIVE|APPROVED|QA_|COMMERCIAL)\b/);
    };
    const settled = () => waitFor(() => { expect(document.querySelector(".state--loading")).toBeNull(); });
    await screen.findByTestId("permit-row");
    await settled();
    clean();
    if (actions.includes(PERM8.ncrRead)) { await openCase(user); await settled(); clean(); await user.keyboard("{Escape}"); }
    await openPermit(user);
    await settled();
    clean();
    await user.keyboard("{Escape}");
    await user.click(screen.getByTestId("page-help"));
    clean();
  });
});

describe("page 50: numbers of serials (DEC-189)", () => {
  it("names the serial in the list, a permit, the case and both choices, from the hand-over alone", async () => {
    const calls = start(INSPECTOR, { "GET /quality/qc-submissions": page([{ ...sub, batch_no: "SYN-WB-7", serial_number: "90007" }]), "GET /quality/ncrs": page([ncr]), [`GET /quality/ncrs/${NCR}`]: () => json(ncr), ...onePermit({ state: "APPROVED" }) });
    const user = userEvent.setup();
    const row = await screen.findByTestId("ncr-row");
    await waitFor(() => { expect(row).toHaveTextContent("90007"); });
    await waitFor(() => { expect(screen.getByTestId("page-nonconformity").textContent).not.toContain(SER.slice(0, 8)); });
    await within(screen.getByTestId("request-serial")).findByRole("option", { name: "90007" });
    await user.click(screen.getByTestId("permit-open"));
    await waitFor(() => { expect(screen.getByTestId("permit-dialog")).toHaveTextContent("90007"); });
    await user.keyboard("{Escape}");
    await user.click(screen.getByTestId("ncr-new"));
    await within(await screen.findByTestId("case-dialog")).findByRole("option", { name: "سریال 90007" });
    expect(calls.filter((c) => /^\/(production|identity|commercial)\//.test(c.path))).toEqual([]);
  });
});

describe("page 50: a case", () => {
  it("is opened for a picked serial with its defect, and is shown afterwards", async () => {
    const calls = start(INSPECTOR, { "POST /quality/ncrs": () => json(ncr, 201), [`GET /quality/ncrs/${NCR}`]: () => json(ncr) });
    const user = userEvent.setup();
    await user.click(await screen.findByTestId("ncr-new"));
    const d = await screen.findByTestId("case-dialog");
    await within(d).findByRole("option", { name: `سریال ${SER.slice(0, 8)}` });
    await user.selectOptions(within(d).getByTestId("case-goods"), SER);
    await user.selectOptions(within(d).getByTestId("case-severity"), "CRITICAL");
    await user.click(await within(d).findByTestId("case-defect"));
    await user.type(within(d).getByTestId("case-title"), "عنوان");
    await user.type(within(d).getByTestId("case-text"), "شرح کافی");
    await user.type(within(d).getByTestId("case-amount"), "۳");
    await user.click(within(d).getByTestId("case-submit"));
    expect(await screen.findByTestId("ncr-dialog")).toBeInTheDocument();
    expect(writes(calls)[0]?.body).toEqual({ subject_kind: "SERIAL", serial_id: SER, severity: "CRITICAL", title_fa: "عنوان", description_fa: "شرح کافی", affected_quantity_text: "3", affected_uom: "PIECE", defect_ids: [DEF] });
  });

  it("is contained with the active hold of its lot", async () => {
    const calls = start([...INSPECTOR, "qa.material_hold.read"], {
      ...oneCase({ subject_kind: "MATERIAL_LOT", serial_id: null, material_lot_id: LOT }), [`POST /quality/ncrs/${NCR}/contain`]: () => json({ ...ncr, state: "CONTAINED" }),
      "GET /qa/material-holds": page([{ quality_hold_id: HOLD, material_lot_id: LOT, kind: "QC", status: "ACTIVE", reason: "SYN", applied_by: OTHER, applied_at: NOW, released_by: null, released_at: null, release_note: null, row_version: 1 }]),
    });
    const user = userEvent.setup();
    await user.click(within(await openCase(user)).getByTestId("case-do"));
    const d = await screen.findByTestId("step-dialog");
    await user.type(within(d).getByTestId("step-text"), "جدا شد");
    expect(within(d).getByTestId("step-submit")).toBeDisabled(); // a hold or a reason, exactly one
    await user.selectOptions(await within(d).findByTestId("contain-hold"), HOLD);
    expect(within(d).queryByTestId("contain-reason")).toBeNull();
    await user.click(within(d).getByTestId("step-submit"));
    await waitFor(() => { expect(writes(calls)[0]?.body).toEqual({ containment_note: "جدا شد", quality_hold_id: HOLD }); });
    expect(writes(calls)[0]?.headers["if-match"]).toBe('"4"');
  });

  it("the inspector plans an action that he owns himself; nobody else can be named", async () => {
    const calls = start(INSPECTOR, { ...oneCase({ state: "ACTION_APPROVED" }, [{ ...act, state: "NOT_EFFECTIVE" }]), [`POST /quality/ncrs/${NCR}/capa-actions`]: () => json({ ...act, action_no: 2 }, 201) });
    const user = userEvent.setup();
    await user.click(within(await openCase(user)).getByTestId("case-do"));
    const d = await screen.findByTestId("step-dialog");
    expect(within(d).getByTestId("action-owner")).toHaveTextContent("مسئول اقدام: شما");
    await user.type(within(d).getByTestId("action-text"), "اقدام دوم");
    await user.click(within(d).getByTestId("step-submit"));
    await waitFor(() => { expect(writes(calls)[0]?.body).toEqual({ kind: "CORRECTIVE", description_fa: "اقدام دوم", due_at: null, owner_user_id: ME, supersedes_action_id: ACT }); });
  });

  it("the effect is checked with a result and a file; who did the action gets no button but the reason", async () => {
    const calls = start(MANAGER, { ...oneCase({ state: "ACTION_APPROVED" }, [{ ...act, state: "DONE", completed_by: OTHER }]), [`POST /quality/capa-actions/${ACT}/effectiveness-checks`]: refuse(403, "VERIFIER_WORKED_ON_CASE", "capa_action_id") });
    const user = userEvent.setup();
    await user.click(await within(await openCase(user)).findByTestId("action-check"));
    const d = await screen.findByTestId("step-dialog");
    await user.type(within(d).getByTestId("step-text"), "دیده شد");
    await user.click(await within(d).findByTestId("evidence-file"));
    expect(within(d).getByTestId("step-submit")).toBeDisabled();
    await user.click(within(d).getByTestId("check-EFFECTIVE"));
    await user.click(within(d).getByTestId("step-submit"));
    await waitFor(() => { expect(writes(calls)[0]?.body).toEqual({ result: "EFFECTIVE", note: "دیده شد", evidence_document_revision_ids: [FILE] }); });
    expect(writes(calls)[0]?.headers["if-match"]).toBe('"6"');
    expect(await within(d).findByTestId("action-error")).toHaveTextContent("کسی که روی این پرونده کار کرده است نمی‌تواند آن را تأیید کند.");
  });
  it("his own action: the reason instead of the button", async () => {
    start(MANAGER, oneCase({ state: "ACTION_APPROVED" }, [{ ...act, state: "DONE", owner_user_id: ME }]));
    const d = await openCase(userEvent.setup());
    expect(within(d).getByTestId("case-why")).toHaveTextContent("مدیر کیفیت دیگری");
    expect(within(d).queryByTestId("action-check")).toBeNull();
  });

  it("is closed only with a file and after the verification was read", async () => {
    const calls = start(MANAGER, { ...oneCase({ state: "VERIFIED" }, [{ ...act, state: "EFFECTIVE" }]), [`POST /quality/ncrs/${NCR}/close`]: refuse(409, "NCR_HOLD_STILL_ACTIVE", "state") });
    const user = userEvent.setup();
    await user.click(within(await openCase(user)).getByTestId("case-do"));
    const d = await screen.findByTestId("step-dialog");
    await user.type(within(d).getByTestId("step-text"), "تمام");
    await user.click(await within(d).findByTestId("evidence-file"));
    expect(within(d).getByTestId("step-submit")).toBeDisabled();
    await user.click(within(d).getByTestId("close-acknowledged"));
    await user.click(within(d).getByTestId("step-submit"));
    await waitFor(() => { expect(writes(calls)[0]?.body).toEqual({ note: "تمام", evidence_document_revision_ids: [FILE], verification_acknowledged: true }); });
    expect(await within(d).findByTestId("action-error")).toHaveTextContent("توقف کیفی مربوط به این پرونده هنوز فعال است.");
  });

  it("says who contained and who analysed, and warns that person before his step comes", async () => {
    start(MANAGER, oneCase({ state: "ACTION_APPROVED", containment_note: "جدا شد", contained_by: ME, contained_at: NOW, root_cause_fa: "علت ساختگی", investigated_by: OTHER, investigated_at: NOW }, [act]));
    const d = await openCase(userEvent.setup());
    expect(within(d).getByTestId("ncr-facts")).toHaveTextContent(/جدا شد · شما/);
    expect(within(d).getByTestId("ncr-facts")).toHaveTextContent(/علت ساختگی · همکار دیگر/);
    expect(within(d).getByTestId("case-own")).toHaveTextContent("مدیر کیفیت دیگری"); // the action still runs
  });

  it("says it once when the step has come", async () => {
    start(MANAGER, oneCase({ state: "VERIFIED", contained_by: ME, contained_at: NOW, containment_note: "جدا شد" }, [{ ...act, state: "EFFECTIVE" }]));
    const d = await openCase(userEvent.setup());
    expect(within(d).getByTestId("case-why")).toHaveTextContent("مدیر کیفیت دیگری");
    expect(within(d).queryByTestId("case-own")).toBeNull();
  });

  it("what was not read is said at every picker (REV-1411)", async () => {
    start(INSPECTOR, { "GET /quality/qc-submissions": broken, "GET /quality/capa-actions": broken });
    const user = userEvent.setup();
    await waitFor(() => { expect(screen.getByTestId("case-flow")).toHaveTextContent("تعداد پرونده در هر مرحله دریافت نشد"); });
    expect(screen.getByTestId("permit-panel")).toHaveTextContent("سریال‌های تحویل‌شده دریافت نشد");
    expect(screen.getByTestId("request-serial")).toHaveTextContent("سریال‌ها دریافت نشد");
    await user.click(screen.getByTestId("ncr-new"));
    const d = await screen.findByTestId("case-dialog");
    expect(within(d).getByTestId("not-read")).toHaveTextContent("سریال‌های تحویل‌شده دریافت نشد");
    expect(d).not.toHaveTextContent("لات یا سریالی برای نقش شما دیده نمی‌شود");
  });

  it("actions that cannot be read: no next step is claimed", async () => {
    start(MANAGER, { ...oneCase({}), "GET /quality/capa-actions": broken });
    await userEvent.setup().click(await screen.findByTestId("ncr-open"));
    const d = await screen.findByTestId("ncr-dialog");
    expect(await within(d).findByText("اقدام‌های پرونده دریافت نشد؛ قدم بعدی معلوم نیست.")).toBeInTheDocument();
    expect(within(d).queryByTestId("case-next")).toBeNull();
  });

  it("opened from a waiting decision it leads back to it", async () => {
    const from = `${placeOf("products/sub", SUB)}/${INS}`;
    start(MANAGER, oneCase({}), caseHref(NCR, from));
    expect(await screen.findByTestId("case-back-link")).toHaveAttribute("href", `#${from}`);
  });
});

describe("page 50: permits", () => {
  it("only the decided kind can be asked for; the body has the grades, the standard and whole days of Tehran", async () => {
    const calls = start(INSPECTOR, { "POST /quality/deviation-permits": () => json({ ...permit, state: "DRAFT", customer_consent_document_revision_id: null }, 201), ...onePermit({ state: "DRAFT" }) });
    const user = userEvent.setup();
    const kinds = within(await screen.findByTestId("request-kind")).getAllByRole("option");
    expect(kinds.filter((o) => !(o as HTMLOptionElement).disabled).map((o) => o.textContent)).toEqual(["ارسال گرید پایین‌تر از سفارش"]);
    await within(screen.getByTestId("request-serial")).findByRole("option", { name: SER.slice(0, 8) });
    await user.selectOptions(screen.getByTestId("request-serial"), SER);
    await user.type(screen.getByTestId("request-quantity"), "۱۰");
    await user.click(screen.getByTestId("request-open"));
    const d = await screen.findByTestId("permit-form");
    await waitFor(() => { expect(within(within(d).getByTestId("permit-grade")).getAllByRole("option").map((o) => o.textContent)).toEqual(["انتخاب کنید", "A"]); });
    await user.selectOptions(within(d).getByTestId("permit-grade"), GA);
    await user.selectOptions(within(d).getByTestId("permit-standard"), SPEC);
    await user.clear(within(d).getByTestId("permit-from"));
    await user.type(within(d).getByTestId("permit-from"), "1408/10/20");
    await user.type(within(d).getByTestId("permit-to"), "1408/10/19");
    await user.type(within(d).getByTestId("permit-why"), "دلیل ساختگی");
    expect(within(d).getByTestId("permit-save")).toBeDisabled(); // ends before it begins
    await user.clear(within(d).getByTestId("permit-to"));
    await user.type(within(d).getByTestId("permit-to"), "1408/10/20");
    await user.click(within(d).getByTestId("permit-save"));
    await waitFor(() => { expect(writes(calls)).toHaveLength(1); });
    expect(writes(calls)[0]?.body).toEqual({ kind: "GRADE_DIFFERENCE", serial_id: SER, quantity: 10, required_grade_id: GA1, accepted_grade_id: GA, spec_revision_id: SPEC, valid_from: "2030-01-08T20:30:00Z", valid_to: "2030-01-09T20:29:59Z", justification_fa: "دلیل ساختگی" });
    expect(await screen.findByTestId("permit-dialog")).toBeInTheDocument();
  });

  it("is sent only with the consent of the customer, which is a file of the request", async () => {
    const calls = start(INSPECTOR, { ...onePermit({ state: "DRAFT", customer_consent_document_revision_id: null }), [`PATCH /quality/deviation-permits/${PERMIT}`]: () => json({ ...permit, state: "DRAFT" }) });
    const user = userEvent.setup();
    const d = await openPermit(user);
    await user.type(within(d).getByTestId("permit-send-note"), "یادداشت");
    expect(within(d).getByTestId("permit-submit")).toBeDisabled();
    await user.click(await within(d).findByTestId("permit-consent-set"));
    await waitFor(() => { expect(writes(calls)[0]?.body).toEqual({ customer_consent_document_revision_id: FILE }); });
    expect(writes(calls)[0]?.headers["if-match"]).toBe('"3"');
  });

  it.each([["quality_manager", "QA", "مدیر کیفیت"], ["commercial_manager", "COMMERCIAL", "مدیر بازرگانی"]])("%s approves in his own capacity", async (role, capacity, name) => {
    const calls = start(role === "quality_manager" ? MANAGER : COMMERCIAL, { ...onePermit(), [`POST /quality/deviation-permits/${PERMIT}/approve`]: () => json(permit) }, "#/qa/nonconformity", role);
    const user = userEvent.setup();
    const d = await openPermit(user);
    expect(within(d).getByText(`تأیید به عنوان ${name}`)).toBeInTheDocument();
    await user.type(within(d).getByTestId("permit-note"), "دیده شد");
    await user.click(within(d).getByTestId("permit-approve-submit"));
    await waitFor(() => { expect(writes(calls)[0]?.body).toEqual({ capacity, note: "دیده شد" }); });
  });

  it.each<[string, Record<string, unknown>, string]>([
    ["who asked", { created_by: ME }, "درخواست خودش را"],
    ["who approved already", { approvals: [{ capacity: "QA", approved_by: ME, approved_at: NOW, note: null }], missing_capacities: ["COMMERCIAL"] }, "تأیید دوم با فرد دیگری است"],
    ["a permit whose time is over", { valid_to: NOW }, "مدت این مجوز تمام شده است"],
  ])("%s does not approve, and reads why", async (_n, p, why) => {
    start(MANAGER, onePermit(p), "#/qa/nonconformity", "quality_manager");
    const d = await openPermit(userEvent.setup());
    expect(within(d).getByTestId("permit-waits")).toHaveTextContent(why);
    expect(within(d).queryByTestId("permit-approve-submit")).toBeNull();
  });

  it("without the consent it can only be rejected", async () => {
    start(MANAGER, onePermit({ customer_consent_document_revision_id: null }), "#/qa/nonconformity", "quality_manager");
    const user = userEvent.setup();
    const d = await openPermit(user);
    await user.type(within(d).getByTestId("permit-note"), "یادداشت");
    expect(within(d).getByTestId("permit-approve-submit")).toBeDisabled();
    expect(within(d).getByTestId("permit-reject")).toBeEnabled();
  });

  it("is revoked with a reason; used and remaining pieces are shown", async () => {
    const calls = start(MANAGER, { ...onePermit({ state: "APPROVED", missing_capacities: [] }), [`POST /quality/deviation-permits/${PERMIT}/revoke`]: () => json({ ...permit, state: "REVOKED" }) }, "#/qa/nonconformity", "quality_manager");
    const user = userEvent.setup();
    const d = await openPermit(user);
    expect(within(d).getByTestId("permit-facts")).toHaveTextContent("استفاده‌شده در ترخیص۴ عدد");
    expect(within(d).getByTestId("permit-facts")).toHaveTextContent("مانده۶ عدد");
    await user.click(within(d).getByTestId("permit-revoke"));
    await user.type(await screen.findByTestId("reason-input"), "دلیل ساختگی");
    await user.click(screen.getByTestId("reason-submit"));
    await waitFor(() => { expect(writes(calls)[0]?.body).toEqual({ reason: "دلیل ساختگی" }); });
  });
});
