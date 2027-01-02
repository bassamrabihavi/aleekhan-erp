// PHASE_08 / 08.5: page 25 on the real API of the product inspection. Rendered through <App /> with a stubbed fetch that checks
// what the page sends; every value is SYNTHETIC (SYN-…).
import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { App } from "./App";
import { splitLines, splitSum, type SplitRules } from "./lib/qcSplit";
import { placeOf } from "./lib/qaLinks";
import { createQueryClient } from "./queryClient";

const RID = "11111111-2222-4333-8444-555555555555";
const ME = "aaaaaaaa-0000-4000-8000-000000000001";
const OTHER = "aaaaaaaa-0000-4000-8000-000000000002";
const NOW = new Date().toISOString();
const id = (n: number) => `f8000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const [SUB, BATCH, SER, INS, SPEC, GA1, GA, GB, NCR, PERMIT, REC, HOLD, BACK, WORST] = Array.from({ length: 14 }, (_, n) => id(n + 1)) as [string, string, string, string, string, string, string, string, string, string, string, string, string, string];

interface Call { method: string; path: string; body: Record<string, unknown> | null; headers: Record<string, string> }
type Handler = () => Response;
function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": status >= 400 ? "application/problem+json" : "application/json", "X-Request-ID": RID } });
}
const page = (items: unknown[]) => () => json({ items, page: { page_size: 50, next_cursor: null } });
const broken = () => json({ type: "about:blank", title: "x", status: 500, code: "INTERNAL", message_fa: "خطا", request_id: RID }, 500);

const needs = { required_grade_text: "A+", grade_id: GA1, mapping: "EXACT_CODE" };
const sub = {
  qc_submission_id: SUB, work_batch_id: BATCH, batch_no: null, serial_id: SER, serial_number: null, is_final_gate: true, submission_no: 1, origin: "FIRST", submitted_quantity: { quantity: 10, unit: "PIECE" },
  released_quantity: 0, rework_quantity: 0, scrap_quantity: 0, held_quantity: 0, undecided_quantity: 10, submitted_at: NOW,
};
const grade = (pk: string, code: string, rank: number) => ({ grade_id: pk, code, name_fa: code, applies_to: "PRODUCT", rank, status: "APPROVED" });
const inspection = {
  inspection_id: INS, inspection_no: "SYN-QI-1", kind: "PRODUCT", status: "SUBMITTED", material_lot_id: null, qc_submission_id: SUB, return_reinspection_id: null, serial_id: SER, spec_revision_id: SPEC,
  inspected_quantity: 10, required_grade: needs, inspected_quantity_text: null, lot_quantity_text: null, uom: null, written_result: null, without_standard_reason: null, lot_without_standard: null, covered_hold_ids: null,
  ncr_id: null, decision_note: null, cancel_reason: null, evidence_document_revision_ids: [], inspected_by: OTHER, submitted_at: NOW, decided_at: null, incoming_disposition: null, quality_hold_id: null,
  note: null, replaced_critical_defect_ids: [], created_by: OTHER, created_at: NOW, row_version: 7,
};
const revision = {
  spec_revision_id: SPEC, spec_id: id(20), revision_no: 1, status: "APPROVED", characteristics: [],
  grade_criteria: [GA1, GA, GB].map((g) => ({ grade_id: g, characteristic_no: null, criterion_fa: "معیار ساختگی" })),
};
const record = { release_record_id: REC, state: "ACTIVE", origin: "QC_DISPOSITION", work_batch_id: BATCH, serial_id: SER, inspection_id: INS, grade_id: GA, deviation_permit_id: PERMIT, quantity: 4, unit: "PIECE", released_at: NOW, withdrawal_reason: null, row_version: 3 };
const permit = { deviation_permit_id: PERMIT, permit_no: "SYN-DP-1", kind: "GRADE_DIFFERENCE", state: "APPROVED", serial_id: SER, accepted_grade_id: GA, quantity: 10, remaining_quantity: 10, unit: "PIECE", valid_from: NOW, valid_to: NOW, approvals: [], missing_capacities: [], row_version: 1 };
const critical = { inspection_defect_id: id(40), inspection_id: INS, defect_id: WORST, severity: "CRITICAL", quantity: 1, quantity_text: null, note: null, evidence_document_revision_ids: [], supersedes_inspection_defect_id: null, recorded_at: NOW };
const ncr = { ncr_id: NCR, ncr_no: "SYN-NCR-1", state: "OPEN", subject_kind: "SERIAL", material_lot_id: null, severity: "CRITICAL", title_fa: "پرونده ساختگی", defect_ids: [], created_at: NOW, row_version: 1 };
const back = {
  return_reinspection_id: BACK, state: "IN_INSPECTION", serial_id: SER, original_release_record_ids: [REC], counted_quantity: { quantity: 2, unit: "PIECE" }, origin: "REFUSED", reason: "SYN", received_at: NOW,
  inspection_id: INS, disposition: null, row_version: 9,
};

const READ = ["inspection.read", "spec.read", "defect.read", "ncr.read", "grade.read", "deviation.read", "release_status.read", "product_hold.read"].map((x) => `quality.${x}`);
const INSPECTOR = [...READ, "quality.inspection.record", "quality.actual_grade.propose", "quality.ncr.create", "quality.product_hold.apply"];
const MANAGER = [...READ, ...["qc_disposition.decide", "qc_disposition.reverse", "product_hold.apply", "product_hold.release", "release_record.withdraw", "release_record.correct"].map((x) => `quality.${x}`), "production.batch.read"];

function start(actions: string[], extra: Record<string, Handler> = {}, hash = "#/qa/products"): Call[] {
  const routes: Record<string, Handler> = {
    "GET /version": () => json({ api_version: "v1", contract_version: "0.22.0-draft", build_commit: "abcdef1234567", environment: "dev" }),
    "GET /auth/session": () => json({ session_handle: "s1", state: "ACTIVE", user_id: ME, created_at: NOW, last_seen_at: NOW, expires_at: NOW, mfa_verified_at: NOW, network_zone: "INTERNAL" }),
    "GET /me": () => json({ user: { user_id: ME, username: "syn.user", display_name: "کاربر ساختگی", status: "ACTIVE", account_kind: "PERSON", network_policy: "ANY_WITH_MFA_OUTSIDE", mfa_enrolled: true, created_at: NOW, created_by: null, row_version: 1 }, roles: [], positions: [] }),
    "GET /me/permissions": () => json({ user_id: ME, computed_at: NOW, grants: actions.map((a) => ({ action: a, scope: { kind: "GLOBAL" }, via_role: "syn_role" })) }),
    "GET /quality/qc-submissions": page([sub]),
    "GET /quality/grades": page([grade(GB, "B", 3), grade(GA1, "A+", 1), grade(GA, "A", 2)]),
    "GET /quality/release-status": () => json({ serial_id: SER, required_grade: needs }),
    [`GET /quality/spec-revisions/${SPEC}`]: () => json(revision),
    [`GET /quality/inspections/${INS}`]: () => json(inspection),
    [`GET /quality/inspections/${INS}/actual-grades`]: () => json({ inspection_id: INS, open_quantity: { quantity: 10, unit: "PIECE" }, lines: [], ungraded_quantity: 10, row_version: 7 }),
    [`GET /production/batches/${BATCH}`]: broken,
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
const posts = (calls: Call[]) => calls.filter((c) => c.method === "POST");
const waitsForDecision = { "GET /quality/inspections": page([inspection]) };
type User = ReturnType<typeof userEvent.setup>;
async function openGoods(user: User): Promise<HTMLElement> {
  await user.click(await within(await screen.findByTestId("qc-table")).findByTestId("qc-open"));
  return screen.findByTestId("submission-dialog");
}
async function openInspection(user: User): Promise<HTMLElement> {
  await user.click(await within(await openGoods(user)).findByTestId("inspection-open"));
  const d = await screen.findByTestId("inspection-dialog");
  await within(d).findByTestId("decision-form");
  return d;
}
const qtyOf = async (d: HTMLElement, name: string, box = "split") => within(await within(d).findByTestId(box)).findByRole("textbox", { name });

afterEach(() => {
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("page 25: what the page says", () => {
  it("shows the required grade, counts the released pieces per grade and marks a grade below the order", async () => {
    start(READ, { "GET /quality/inspections": page([{ ...inspection, status: "DECIDED", decided_at: NOW }]), "GET /quality/release-records": page([record]), "GET /quality/qc-submissions": page([{ ...sub, undecided_quantity: 6, released_quantity: 4 }]) });
    const row = await screen.findByTestId("qc-row");
    await waitFor(() => { expect(within(row).getAllByRole("cell").map((c) => c.textContent)).toEqual(expect.arrayContaining(["A+", "۴از ۱۰", "۰", "۴"])); });
    await waitFor(() => { expect(screen.getByTestId("kpi-qc-lower")).toHaveTextContent("۴"); });
    expect(screen.getByTestId("qc-alert-lower")).toHaveTextContent("پایین‌تر از سفارش");
    expect(within(await screen.findByTestId("release-row")).getByTestId("grade-lower")).toBeInTheDocument();
    // where the server gives no number the short id stands, never an invented one
    expect(row).toHaveTextContent(SER.slice(0, 8));
  });

  it("shows the product inspector the numbers of batch and serial from the hand-over, in every place, and asks nobody else for them (DEC-189)", async () => {
    const calls = start(INSPECTOR, { "GET /quality/release-records": page([{ ...record, state: "ON_HOLD" }]), "GET /quality/return-reinspections": page([back]), "GET /quality/qc-submissions": page([{ ...sub, batch_no: "SYN-WB-7", serial_number: "90007" }]) });
    const user = userEvent.setup();
    const row = await screen.findByTestId("qc-row");
    expect(row).toHaveTextContent("SYN-WB-7 · ۱");
    expect(row).toHaveTextContent("90007");
    await waitFor(() => { expect(screen.getByTestId("release-row")).toHaveTextContent("90007"); });
    await waitFor(() => { expect(screen.getByTestId("qc-page").textContent).not.toContain(SER.slice(0, 8)); });
    expect(await openGoods(user)).toHaveTextContent("سریال 90007");
    expect(calls.filter((c) => /^\/(production|identity|commercial)\//.test(c.path))).toEqual([]);
  });

  it("keeps the numbers of releases for who may read batches when the list of hand-overs fails", async () => {
    start(MANAGER, { "GET /quality/qc-submissions": broken, "GET /quality/release-records": page([record]), [`GET /production/batches/${BATCH}`]: () => json({ work_batch_id: BATCH, batch_no: "SYN-WB-7", serial_id: SER, serial_number: "90007", status: "RELEASED", row_version: 1 }) });
    await waitFor(() => { expect(screen.getByTestId("release-row")).toHaveTextContent("90007"); });
  });

  it("a read that failed or is not allowed is «—», never a zero", async () => {
    start(READ.filter((x) => x !== "quality.release_status.read"), { "GET /quality/inspections": broken });
    await screen.findByTestId("qc-row");
    expect(screen.getByTestId("kpi-qc-lower")).toHaveTextContent("—");
    expect(screen.getByTestId("kpi-qc-best")).toHaveTextContent("—");
    await waitFor(() => { expect(screen.getByTestId("qc-flow")).toHaveTextContent("— در حال بازرسی"); });
    expect(screen.getByTestId("qc-releases")).toHaveTextContent("نقش شما اجازه دیدن ترخیص‌ها را ندارد.");
  });

  it("the count is no number while a part of it cannot be read", async () => {
    start(READ.filter((x) => x !== "quality.release_status.read"), waitsForDecision);
    await screen.findByTestId("qc-alert-waiting");
    expect(screen.getByTestId("qc-alerts-count")).toHaveTextContent("— مورد قابل پیگیری");
    expect(screen.getByTestId("qc-alerts-partial")).toBeInTheDocument();
  });

  it.each([["inspector", INSPECTOR], ["manager", MANAGER], ["reader", READ], ["nothing", []]])("shows no decision number, permission or machine word (%s)", async (_who, actions) => {
    start(actions, { ...waitsForDecision, "GET /quality/release-records": page([record]) });
    const user = userEvent.setup();
    const clean = () => {
      const seen = [document.body.textContent, ...[...document.querySelectorAll("[title],[aria-label],[placeholder]")].flatMap((e) => ["title", "aria-label", "placeholder"].map((a) => e.getAttribute(a) ?? ""))].join("\n");
      expect(seen).not.toMatch(/(DEC|REV)-?\d+/);
      expect(seen).not.toMatch(/[a-z_]+\.[a-z_]+\.[a-z_]+/);
      expect(seen).not.toMatch(/\b[A-Z]{3,}_[A-Z_]+\b/);
    };
    await screen.findByTestId("qc-page");
    await waitFor(() => { expect(document.querySelector(".state--loading")).toBeNull(); });
    clean();
    for (const help of screen.queryAllByTestId("page-help")) { await user.click(help); await screen.findByTestId("page-help-dialog"); clean(); await user.keyboard("{Escape}"); }
    if (actions.length === 0) return;
    await user.click(await within(await openGoods(user)).findByTestId("inspection-open"));
    await within(await screen.findByTestId("inspection-dialog")).findByTestId("inspection-summary");
    await waitFor(() => { expect(document.querySelector(".state--loading")).toBeNull(); });
    clean();
  });

  it("empty lists are said in words; without the right to read inspections nothing is read", async () => {
    start(READ, { "GET /quality/qc-submissions": page([]), "GET /quality/grades": page([]) });
    expect(await screen.findByText("تحویلی منتظر کنترل کیفیت نیست.")).toBeInTheDocument();
    expect(await screen.findByTestId("qc-grades-empty")).toBeInTheDocument();
    expect(await screen.findByText("هنوز کالایی ترخیص نشده است.")).toBeInTheDocument();
    expect(await screen.findByText("کالای برگشتی برای بازرسی نیست.")).toBeInTheDocument();
  });

  it("no right to read inspections: no list is asked for", async () => {
    const calls = start(["platform.document.read"]);
    expect(await screen.findByTestId("qc-page")).toBeInTheDocument();
    expect(calls.filter((c) => c.path.startsWith("/quality/"))).toEqual([]);
  });
});

describe("page 25: the inspector", () => {
  it("names the approved standard himself; without one the body says null", async () => {
    const calls = start(INSPECTOR, {
      "GET /quality/specs": page([
        { spec_id: id(20), code: "SYN", title_fa: "استاندارد ساختگی", subject: "PRODUCT", material_id: null, customer_id: id(50), product_class_id: null, approved_revision_id: SPEC },
        { spec_id: id(21), code: "SYN2", title_fa: "تأییدنشده", subject: "PRODUCT", material_id: null, customer_id: id(51), product_class_id: null, approved_revision_id: null },
      ]),
      "POST /quality/product-inspections": () => json({ ...inspection, status: "DRAFT" }, 201),
    });
    const user = userEvent.setup();
    const d = await openGoods(user);
    const pick = await within(d).findByTestId("start-standard");
    await waitFor(() => { expect(within(pick).getAllByRole("option").map((o) => o.textContent)).toEqual(["بدون استاندارد", "استاندارد ساختگی · SYN"]); });
    await user.selectOptions(pick, SPEC);
    await user.click(within(d).getByTestId("inspection-start"));
    await waitFor(() => { expect(posts(calls)).toHaveLength(1); });
    expect(posts(calls)[0]?.body).toEqual({ qc_submission_id: SUB, spec_revision_id: SPEC });
    expect(posts(calls)[0]?.headers["idempotency-key"]).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("proposes grades of the standard with counted pieces and the version of the inspection; he decides nothing", async () => {
    const draft = { ...inspection, status: "DRAFT" };
    const calls = start(INSPECTOR, {
      "GET /quality/inspections": page([draft]), [`GET /quality/inspections/${INS}`]: () => json(draft),
      [`POST /quality/inspections/${INS}/propose-grades`]: () => json({ inspection_id: INS, open_quantity: { quantity: 10, unit: "PIECE" }, lines: [], ungraded_quantity: 0, row_version: 8 }),
    });
    const user = userEvent.setup();
    await user.click(await within(await openGoods(user)).findByTestId("inspection-open"));
    const fields = await screen.findAllByTestId("proposal-qty");
    expect(fields.map((f) => f.dataset.grade)).toEqual(["A+", "A", "B"]);
    await user.type(fields[0] as HTMLElement, "۶");
    await user.type(fields[1] as HTMLElement, "1.5");
    expect(screen.getByTestId("proposal-submit")).toBeDisabled(); // pieces are whole
    await user.clear(fields[1] as HTMLElement);
    await user.click(screen.getByTestId("proposal-submit"));
    await waitFor(() => { expect(posts(calls)).toHaveLength(1); });
    expect(posts(calls)[0]?.body).toEqual({ lines: [{ grade_id: GA1, quantity: 6 }] });
    expect(posts(calls)[0]?.headers["if-match"]).toContain("7");
    expect(screen.queryByTestId("decision")).toBeNull();
  });
});

describe("page 25: the decision of the quality manager", () => {
  it("splits the undecided and the held pieces; a lower grade goes only with its permit", async () => {
    const calls = start(MANAGER, { ...waitsForDecision, "GET /quality/qc-submissions": page([{ ...sub, undecided_quantity: 8, held_quantity: 2 }]), "GET /quality/deviation-permits": page([permit]), [`POST /quality/inspections/${INS}/decide-disposition`]: broken });
    const user = userEvent.setup();
    const d = await openInspection(user);
    await user.type(await qtyOf(d, "سالم، گرید A+"), "3");
    await user.type(await qtyOf(d, "سالم، گرید A"), "2");
    await user.type(await qtyOf(d, "نگه‌داری"), "1");
    await user.type(await qtyOf(d, "ضایعات", "split-held"), "1");
    // what is held already is not held again
    expect(within(within(d).getByTestId("split-held")).queryByRole("textbox", { name: "نگه‌داری" })).toBeNull();
    await user.type(within(d).getByTestId("decision-note"), "SYN");
    expect(within(d).getByTestId("decision-submit")).toBeDisabled();
    await user.selectOptions(await within(d).findByTestId("split-permit"), PERMIT);
    expect(within(d).getByTestId("decision-sum")).toHaveTextContent("۲ عدد بی‌تکلیف و ۱ عدد نگه‌داشته");
    await user.click(within(d).getByTestId("decision-submit"));
    await waitFor(() => { expect(posts(calls)).toHaveLength(1); });
    expect(posts(calls)[0]?.body).toEqual({
      note: "SYN",
      lines: expect.arrayContaining([
        { kind: "RELEASED", source: "UNDECIDED", quantity: 3, grade_id: GA1 },
        { kind: "RELEASED", source: "UNDECIDED", quantity: 2, grade_id: GA, deviation_permit_id: PERMIT },
        { kind: "HOLD", source: "UNDECIDED", quantity: 1 },
        { kind: "SCRAP", source: "HELD", quantity: 1 },
      ]) as unknown,
    });
    expect(posts(calls)[0]?.headers["if-match"]).toContain("7");
  });

  it("after a critical defect nothing is released and every line names the case", async () => {
    const calls = start(MANAGER, { ...waitsForDecision, [`GET /quality/inspections/${INS}/defects`]: page([critical]), "GET /quality/ncrs": page([ncr, { ...ncr, ncr_id: id(60), state: "CLOSED" }]), [`POST /quality/inspections/${INS}/decide-disposition`]: broken });
    const user = userEvent.setup();
    const d = await openInspection(user);
    expect(await within(d).findByTestId("split-no-good")).toHaveTextContent("عیب بحرانی");
    expect(within(d).queryByRole("textbox", { name: /سالم/ })).toBeNull();
    await user.type(await qtyOf(d, "بازکاری"), "4");
    await user.type(await qtyOf(d, "ضایعات"), "6");
    await user.type(within(d).getByTestId("decision-note"), "SYN");
    expect(within(d).getByTestId("decision-submit")).toBeDisabled();
    const cases = within(d).getByTestId("decision-case");
    expect(within(cases).getAllByRole("option")).toHaveLength(2); // the closed one is not offered
    await user.selectOptions(cases, NCR);
    await user.click(within(d).getByTestId("decision-submit"));
    await waitFor(() => { expect(posts(calls)).toHaveLength(1); });
    expect((posts(calls)[0]?.body as { lines: { ncr_id: string }[] }).lines.map((l) => l.ncr_id)).toEqual([NCR, NCR]);
  });

  it("a critical defect of an earlier inspection of the same submission asks for the case too (as REV-1404)", async () => {
    const earlier = { ...inspection, inspection_id: id(90), status: "DECIDED", decided_at: NOW, created_at: "2026-01-01T00:00:00Z" };
    start(MANAGER, { "GET /quality/inspections": page([inspection, earlier]), [`GET /quality/inspections/${id(90)}/defects`]: page([critical]) });
    const user = userEvent.setup();
    await user.click((await within(await openGoods(user)).findAllByTestId("inspection-open"))[0] as HTMLElement); // the newest
    const d = await screen.findByTestId("inspection-dialog");
    expect(await within(d).findByTestId("decision-case")).toBeInTheDocument();
    expect(d).toHaveTextContent("هنوز پرونده بازی برای این کالا نیست");
    expect(within(d).queryByTestId("split-no-good")).toBeNull(); // this inspection itself found nothing
  });

  it("more pieces than there are cannot be sent", async () => {
    start(MANAGER, waitsForDecision);
    const user = userEvent.setup();
    const d = await openInspection(user);
    await user.type(await qtyOf(d, "سالم، گرید A+"), "11");
    await user.type(within(d).getByTestId("decision-note"), "SYN");
    expect(within(d).getByTestId("decision-sum")).toHaveTextContent("جمع از تعداد موجود بیشتر است.");
    expect(within(d).getByTestId("decision-submit")).toBeDisabled();
  });

  it("returned goods: every counted piece gets an answer; both versions go along", async () => {
    const calls = start(MANAGER, {
      "GET /quality/return-reinspections": page([back]), [`GET /quality/inspections/${INS}`]: () => json({ ...inspection, kind: "RETURN", qc_submission_id: null, return_reinspection_id: BACK, inspected_quantity: 2 }),
      [`POST /quality/inspections/${INS}/decide-return`]: broken,
    });
    const user = userEvent.setup();
    await user.click(await screen.findByTestId("return-open"));
    await user.click(await screen.findByTestId("return-inspection"));
    const d = await screen.findByTestId("inspection-dialog");
    await within(d).findByTestId("decision-form");
    await user.type(await qtyOf(d, "سالم، گرید A+"), "1");
    await user.type(within(d).getByTestId("decision-note"), "SYN");
    expect(within(d).getByTestId("decision-submit")).toBeDisabled();
    await user.type(await qtyOf(d, "ضایعات"), "1");
    await user.click(within(d).getByTestId("decision-scrap"));
    await user.click(within(d).getByTestId("decision-submit"));
    await waitFor(() => { expect(posts(calls)).toHaveLength(1); });
    expect(posts(calls)[0]?.headers["if-match"]).toContain("9");
    expect(posts(calls)[0]?.body).toEqual({
      inspection_row_version: 7, note: "SYN",
      parts: [{ outcome: "RELEASED", original_release_record_id: REC, quantity: 1, grade_id: GA1 }, { outcome: "SCRAP", original_release_record_id: REC, quantity: 1, scrap_confirmed: true }],
    });
  });
});

describe("page 25: releases and holds", () => {
  const held = (by: string) => ({
    "GET /quality/release-records": page([{ ...record, state: "ON_HOLD" }]),
    "GET /quality/product-holds": page([{ product_hold_id: HOLD, release_record_id: REC, status: "ACTIVE", ncr_id: null, reason: "SYN", applied_by: by, applied_at: NOW, released_at: null, release_note: null, row_version: 4 }]),
    [`POST /quality/product-holds/${HOLD}/release`]: broken,
  });
  it("who applied a hold does not lift it", async () => {
    start(MANAGER, held(ME));
    await userEvent.setup().click(await screen.findByTestId("release-open"));
    expect(await screen.findByTestId("release-lift-mine")).toBeDisabled();
    expect(screen.queryByTestId("release-lift")).toBeNull();
  });
  it("another manager lifts it with a note and the version of the hold", async () => {
    const calls = start(MANAGER, held(OTHER));
    const user = userEvent.setup();
    await user.click(await screen.findByTestId("release-open"));
    await user.click(await screen.findByTestId("release-lift"));
    await user.type(screen.getByTestId("why"), "SYN");
    await user.click(screen.getByTestId("product-lift-dialog-submit"));
    await waitFor(() => { expect(posts(calls)).toHaveLength(1); });
    expect(posts(calls)[0]?.body).toEqual({ note: "SYN", evidence_document_revision_ids: [] });
    expect(posts(calls)[0]?.headers["if-match"]).toContain("4");
  });
  it("a grade is not corrected without a file, and no higher grade is offered", async () => {
    start(MANAGER, { "GET /quality/release-records": page([record]) });
    const user = userEvent.setup();
    await user.click(await screen.findByTestId("release-open"));
    await user.click(await screen.findByTestId("release-correct"));
    const d = await screen.findByTestId("correct-dialog");
    await waitFor(() => { expect(within(d).getAllByTestId("correct-qty").map((x) => x.dataset.part)).toEqual([GA, GB]); });
    expect(within(d).getByTestId("correct-dialog-submit")).toBeDisabled();
    expect(await within(d).findByText("فایلی برای این سند ثبت نشده است.")).toBeInTheDocument();
  });
});

describe("the split of a quantity", () => {
  const rules: SplitRules = { grades: [{ grade_id: GA1, code: "A+" }, { grade_id: GA, code: "A" }], noGood: null, hold: true, isLower: (g) => g === GA, permits: [], defects: [] };
  const part = (qty: string, over = {}) => ({ qty, permit: "", defect: "", ...over });
  it("takes Persian digits, leaves out empty rows and refuses what is no count", () => {
    expect(splitLines({ [GA1]: part("۳"), SCRAP: part(" ") }, rules)).toEqual([{ kind: "RELEASED", quantity: 3, grade_id: GA1, label: "گرید A+" }]);
    for (const bad of ["0", "-1", "1.5", "x"]) expect(splitLines({ [GA1]: part(bad) }, rules), bad).toBeNull();
    expect(splitSum({ [GA1]: part("۳"), SCRAP: part("2"), HOLD: part("x") })).toBe(5);
  });
  it("no good row while something stands against a release, no lower grade without a permit", () => {
    expect(splitLines({ [GA1]: part("1") }, { ...rules, noGood: "SYN" })).toBeNull();
    expect(splitLines({ [GA]: part("1") }, rules)).toBeNull();
    expect(splitLines({ [GA]: part("1", { permit: PERMIT }) }, rules)).toHaveLength(1);
  });
});

describe("page 25: what was not read never looks like «nothing there» (REV-1411)", () => {
  it("row, cycle, data check and dialog say that the inspections are unknown, and no inspection is started", async () => {
    start(INSPECTOR, { "GET /quality/inspections": broken });
    const user = userEvent.setup();
    const row = await screen.findByTestId("qc-row");
    await waitFor(() => { expect(within(row).getByTestId("qc-row-state")).toHaveTextContent("نامعلوم"); });
    expect(row).not.toHaveTextContent("در انتظار بازرسی");
    expect(screen.getByTestId("qc-flow")).toHaveTextContent("— تحویل تازه");
    expect(screen.getByTestId("events-partial")).toBeInTheDocument();
    await user.click(screen.getByTestId("qc-check"));
    expect(screen.getByTestId("qc-check-new")).toHaveTextContent("—");
    await user.keyboard("{Escape}");
    const d = await openGoods(user);
    expect(await within(d).findByTestId("not-read")).toHaveTextContent("بازرسی‌های این تحویل دریافت نشد");
    expect(within(d).queryByTestId("submission-no-inspection")).toBeNull();
    expect(within(d).queryByTestId("start-form")).toBeNull();
  });

  it("a list past the cap of the page is refused and said, not cut", async () => {
    let n = 0;
    start(INSPECTOR, { "GET /quality/inspections": () => json({ items: [{ ...inspection, qc_submission_id: id(77), inspection_id: id(1000 + n) }], page: { page_size: 100, next_cursor: `c${String((n += 1))}` } }) });
    const d = await openGoods(userEvent.setup());
    await waitFor(() => { expect(within(d).getByTestId("not-read")).toHaveTextContent("از حد این صفحه بیشتر است"); }, { timeout: 4000 });
    expect(within(d).queryByTestId("start-form")).toBeNull();
    expect(screen.getByTestId("qc-row-state")).toHaveTextContent("نامعلوم");
  });

  it("read and empty is said as before, with the start form", async () => {
    start(INSPECTOR);
    const d = await openGoods(userEvent.setup());
    expect(await within(d).findByTestId("submission-no-inspection")).toBeInTheDocument();
    expect(within(d).getByTestId("start-form")).toBeInTheDocument();
  });

  it("an address whose record is not there opens a dialog that says so", async () => {
    start(READ, {}, `#${placeOf("products/sub", id(99))}`);
    expect(await screen.findByTestId("qc-missing-dialog")).toHaveTextContent("پیدا نشد");
  });
});

describe("page 25: the decision compares with the order of now (REV-1414)", () => {
  const ordered = (grade_id: string, text: string) => ({ "GET /quality/release-status": () => json({ serial_id: SER, required_grade: { required_grade_text: text, grade_id, mapping: "EXACT_CODE" } }) });

  it("asks for the permit when the order was raised after the inspection began", async () => {
    const wasLower = { ...inspection, required_grade: { required_grade_text: "A", grade_id: GA, mapping: "EXACT_CODE" } };
    start(MANAGER, { ...ordered(GA1, "A+"), "GET /quality/inspections": page([wasLower]), [`GET /quality/inspections/${INS}`]: () => json(wasLower), "GET /quality/deviation-permits": page([permit]) });
    const user = userEvent.setup();
    const d = await openInspection(user);
    await user.type(await qtyOf(d, "سالم، گرید A"), "2");
    expect(await within(d).findByTestId("split-permit")).toBeInTheDocument();
    expect(within(d).getByTestId("decision-grade-changed")).toHaveTextContent("A+");
  });

  it("asks for none when the order was lowered", async () => {
    start(MANAGER, { ...ordered(GA, "A"), ...waitsForDecision });
    const user = userEvent.setup();
    const d = await openInspection(user);
    await within(d).findByTestId("decision-grade-changed");
    await user.type(await qtyOf(d, "سالم، گرید A"), "2");
    expect(within(d).queryByTestId("split-permit")).toBeNull();
  });

  it("says that the defects of an earlier inspection were not read, and takes no decision", async () => {
    const earlier = { ...inspection, inspection_id: id(90), status: "DECIDED", decided_at: NOW, created_at: "2026-01-01T00:00:00Z" };
    start(MANAGER, { "GET /quality/inspections": page([inspection, earlier]), [`GET /quality/inspections/${id(90)}/defects`]: broken });
    const user = userEvent.setup();
    await user.click((await within(await openGoods(user)).findAllByTestId("inspection-open"))[0] as HTMLElement);
    const d = await screen.findByTestId("inspection-dialog");
    expect(await within(d).findByTestId("decision-unread")).toHaveTextContent("تصمیم ثبت نمی‌شود");
    await user.type(await qtyOf(d, "سالم، گرید A+"), "3");
    await user.type(within(d).getByTestId("decision-note"), "SYN");
    expect(within(d).getByTestId("decision-submit")).toBeDisabled();
  });

  it("permits and cases that were not read are not «there is none»", async () => {
    start(MANAGER, { ...waitsForDecision, "GET /quality/deviation-permits": broken, "GET /quality/ncrs": broken, [`GET /quality/inspections/${INS}/defects`]: page([]) });
    const user = userEvent.setup();
    const d = await openInspection(user);
    await user.type(await qtyOf(d, "سالم، گرید A"), "2");
    await waitFor(() => { expect(within(d).getByTestId("split-permit")).toHaveTextContent("مجوزها دریافت نشد"); });
    expect(within(d).getAllByTestId("not-read").map((x) => x.textContent).join()).toContain("پرونده‌های عدم انطباق دریافت نشد");
  });
});
