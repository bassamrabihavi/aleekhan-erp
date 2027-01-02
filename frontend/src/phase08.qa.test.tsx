// PHASE_08 / 08.5: page 24 on the real API of the inspection of a material lot. Rendered through <App /> with a stubbed fetch
// that checks what the page sends; every value is SYNTHETIC (SYN-…).
import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { PERM4 } from "./api/phase04";
import { PERM6 } from "./api/phase06";
import { App } from "./App";
import { createQueryClient } from "./queryClient";

const RID = "11111111-2222-4333-8444-555555555555";
const ME = "aaaaaaaa-0000-4000-8000-000000000001";
const NOW = new Date().toISOString();
const id = (n: number) => `e8000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const [LOT, MAT, INS, SPEC, HOLD, MINOR, WORST, FOUND, NCR, FILE] = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(id) as [string, string, string, string, string, string, string, string, string, string];

interface Call { method: string; path: string; body: Record<string, unknown> | null; headers: Record<string, string>; query: string }
type Handler = () => Response;

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": status >= 400 ? "application/problem+json" : "application/json", "X-Request-ID": RID } });
}
const page = (items: unknown[]) => () => json({ items, page: { page_size: 50, next_cursor: null } });
const refusal = (status: number, code: string, reason: string, field: string) => () =>
  json({ type: "about:blank", title: "x", status, code, message_fa: "درخواست رد شد.", request_id: RID, errors: [{ field, code: reason, message: "x" }] }, status);

const lot = {
  material_lot_id: LOT, material_id: MAT, lot_no: "SYN-LOT-1", lot_kind: "LOT", parent_lot_id: null, uom: "SYN_FT2", quality_status: "QUARANTINE", grade_text: null, expiry_date: null,
  owner_kind: "FACTORY", owner_customer_id: null, nominal_qty: null, usable_qty: null, on_hand_qty: "10", reserved_qty: "0", available_qty: "10", balances: [], receipt_id: null, physical_tag: null, without_standard: false as boolean | null, row_version: 1,
};
const hold = { quality_hold_id: HOLD, material_lot_id: LOT, kind: "INCOMING_QUARANTINE", status: "ACTIVE", reason: "SYN", applied_by: ME, applied_at: NOW, released_by: null, released_at: null, release_note: null, row_version: 3 };
const inspection = {
  inspection_id: INS, inspection_no: "SYN-QM-1", kind: "INCOMING", status: "DRAFT", material_lot_id: LOT, qc_submission_id: null, return_reinspection_id: null, serial_id: null, spec_revision_id: SPEC,
  inspected_quantity_text: null, lot_quantity_text: null, uom: "SYN_FT2", written_result: null, without_standard_reason: null, lot_without_standard: false, covered_hold_ids: null, ncr_id: null,
  decision_note: null, cancel_reason: null, evidence_document_revision_ids: [], inspected_by: null, submitted_at: null, decided_at: null, incoming_disposition: null, quality_hold_id: null, note: null,
  replaced_critical_defect_ids: [] as string[], created_by: ME, created_at: NOW, row_version: 5,
};
const submitted = { ...inspection, status: "SUBMITTED", inspected_quantity_text: "2", lot_quantity_text: "10", covered_hold_ids: [HOLD], note: "SYN", submitted_at: NOW };
const revision = {
  spec_revision_id: SPEC, spec_id: id(20), revision_no: 2, status: "APPROVED", characteristics: [
    { characteristic_no: 1, name_fa: "ضخامت ساختگی", method_fa: null, kind: "MEASURED", target: "1.2", lower: "1.0", upper: "1.4", uom: "mm", instrument_required: false },
    { characteristic_no: 2, name_fa: "ظاهر ساختگی", method_fa: null, kind: "VISUAL", target: null, lower: null, upper: null, uom: null, instrument_required: false },
  ],
};
const code = (pk: string, name: string, severity: string, over = {}) => ({ defect_id: pk, code: name, name_fa: name, description_fa: null, applies_to: "MATERIAL", severity, status: "APPROVED", row_version: 1, ...over });
const codes = [code(MINOR, "لکه ساختگی", "MINOR"), code(WORST, "پارگی ساختگی", "CRITICAL"), code(id(30), "عیب محصول", "MINOR", { applies_to: "PRODUCT" }), code(id(31), "عیب تأییدنشده", "MINOR", { status: "PROPOSED" })];
const found = { inspection_defect_id: FOUND, inspection_id: INS, defect_id: WORST, severity: "CRITICAL", quantity: null, quantity_text: "1", note: null, evidence_document_revision_ids: [], supersedes_inspection_defect_id: null, recorded_by: ME, recorded_at: NOW };
const ncr = { ncr_id: NCR, ncr_no: "SYN-NCR-1", state: "OPEN", subject_kind: "MATERIAL_LOT", material_lot_id: LOT, severity: "CRITICAL", title_fa: "پرونده ساختگی", defect_ids: [], created_at: NOW, row_version: 1 };

const READ = ["qa.material_hold.read", "warehouse.stock.read", "quality.inspection.read", "quality.spec.read", "quality.defect.read", "quality.ncr.read"];
const INSPECTOR = [...READ, "quality.inspection.record", "quality.ncr.create", "qa.material_hold.apply"];
const MANAGER = [...READ, "quality.incoming_inspection.decide", "qa.material_hold.release"];

function start(actions: string[], extra: Record<string, Handler>, hash = "#/qa/materials"): Call[] {
  const routes: Record<string, Handler> = {
    "GET /version": () => json({ api_version: "v1", contract_version: "0.22.0-draft", build_commit: "abcdef1234567", environment: "dev" }),
    "GET /auth/session": () => json({ session_handle: "s1", state: "ACTIVE", user_id: ME, created_at: NOW, last_seen_at: NOW, expires_at: NOW, mfa_verified_at: NOW, network_zone: "INTERNAL" }),
    "GET /me": () => json({ user: { user_id: ME, username: "syn.user", display_name: "کاربر ساختگی", status: "ACTIVE", account_kind: "PERSON", network_policy: "ANY_WITH_MFA_OUTSIDE", mfa_enrolled: true, created_at: NOW, created_by: null, row_version: 1 }, roles: [], positions: [] }),
    "GET /me/permissions": () => json({ user_id: ME, computed_at: NOW, grants: actions.map((a) => ({ action: a, scope: { kind: "GLOBAL" }, via_role: "syn_role" })) }),
    "GET /warehouse/lots": page([lot]),
    "GET /qa/material-holds": page([hold]),
    [`GET /quality/spec-revisions/${SPEC}`]: () => json(revision),
    "GET /quality/defects": page(codes),
    ...extra,
  };
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const [raw = url, query = ""] = url.split("?");
    const path = raw.replace("/api/v1", "");
    const method = init?.method ?? "GET";
    calls.push({ method, path, query, body: typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : null, headers: Object.fromEntries(new Headers(init?.headers).entries()) });
    const r = routes[`${method} ${path}`]?.() ?? (method === "GET" ? page([])() : null);
    return r ? Promise.resolve(r) : Promise.reject(new TypeError(`unrouted ${method} ${path}`));
  }));
  window.location.hash = hash;
  render(<QueryClientProvider client={createQueryClient()}><App /></QueryClientProvider>);
  return calls;
}
const withInspection = (i: typeof inspection | typeof submitted): Record<string, Handler> => ({
  "GET /quality/inspections": page([i]),
  [`GET /quality/inspections/${INS}`]: () => json(i),
});
const posts = (calls: Call[]) => calls.filter((c) => c.method === "POST");

async function openLot(user: ReturnType<typeof userEvent.setup>): Promise<HTMLElement> {
  await user.click(await within(await screen.findByTestId("qa-table")).findByTestId("qa-open"));
  return screen.findByTestId("qa-lot-dialog");
}
async function openInspection(user: ReturnType<typeof userEvent.setup>): Promise<HTMLElement> {
  await user.click(await within(await openLot(user)).findByTestId("inspection-open"));
  const d = await screen.findByTestId("inspection-dialog");
  await within(d).findByTestId("inspection-summary");
  return d;
}

afterEach(() => {
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("page 24: the lots and their inspections", () => {
  it("shows the newest inspection of the lot, the mark «بدون استاندارد» and no sample number", async () => {
    start(READ, {
      "GET /warehouse/lots": page([{ ...lot, quality_status: "RELEASED", without_standard: true }]),
      "GET /quality/inspections": page([
        { ...submitted, status: "DECIDED", incoming_disposition: "RELEASE", decided_at: NOW, spec_revision_id: null, lot_without_standard: true, written_result: "SYN", without_standard_reason: "SYN" },
        { ...submitted, inspection_id: id(40), inspection_no: "SYN-QM-0", status: "DECIDED", incoming_disposition: "REJECT_LOT", created_at: "2026-01-01T00:00:00Z" },
      ]),
      "GET /quality/specs": page([{ spec_id: id(20), code: "SYN", title_fa: "SYN", subject: "MATERIAL", material_id: MAT, approved_revision_id: SPEC }, { spec_id: id(21), code: "SYN2", title_fa: "SYN", subject: "MATERIAL", material_id: id(22), approved_revision_id: null }]),
    });
    const row = await screen.findByTestId("qa-row");
    await waitFor(() => { expect(row).toHaveTextContent("آزادسازی"); });
    expect(within(row).getByTestId("qa-without-standard")).toHaveTextContent("بدون استاندارد");
    expect(row).toHaveTextContent("۲ SYN_FT2");
    await waitFor(() => { expect(screen.getByTestId("kpi-qa-standard")).toHaveTextContent("۱"); });
  });

  it("who may not read inspections sees the mark of the lot too, in the table and in the dialog (REV-1402)", async () => {
    start(["qa.material_hold.read", "warehouse.stock.read"], { "GET /warehouse/lots": page([{ ...lot, quality_status: "RELEASED", without_standard: true }]), "GET /qa/material-holds": page([]) });
    expect(await screen.findByTestId("qa-without-standard")).toHaveTextContent("بدون استاندارد");
    const d = await openLot(userEvent.setup());
    expect(within(d).getByTestId("qa-lot-without-standard")).toBeInTheDocument();
  });

  it("says that the mark is unknown when the server cannot tell", async () => {
    start(READ, { "GET /warehouse/lots": page([{ ...lot, without_standard: null }]) });
    expect(await screen.findByTestId("qa-row")).toHaveTextContent("نشان استاندارد نامعلوم است");
  });

  it("counts only open matters and names the lot of each hold (REV-1403)", async () => {
    start(READ, { ...withInspection(submitted) });
    await waitFor(() => { expect(screen.getByTestId("qa-alerts-count")).toHaveTextContent("۲ مورد قابل پیگیری"); });
    await waitFor(() => { expect(screen.getByTestId("qa-alert")).toHaveTextContent("لات SYN-LOT-1"); });
    expect(screen.getByTestId("tasks")).toHaveTextContent("لات SYN-LOT-1 · قرنطینه ورودی · فعال");
  });

  it("nothing open is zero; a part that cannot be read makes no number (REV-1403)", async () => {
    start(READ, { "GET /qa/material-holds": page([]) });
    await waitFor(() => { expect(screen.getByTestId("qa-alerts-count")).toHaveTextContent("۰ مورد قابل پیگیری"); });
  });

  it("a reader without the inspections is told that they are missing in the list (REV-1403)", async () => {
    start(["qa.material_hold.read", "warehouse.stock.read"], {});
    await waitFor(() => { expect(screen.getByTestId("qa-alerts-count")).toHaveTextContent("— مورد قابل پیگیری"); });
    expect(screen.getByTestId("qa-alerts-partial")).toBeInTheDocument();
  });

  it("empty lists and a failed read are said, never a zero that was not counted", async () => {
    start(READ, {
      "GET /warehouse/lots": page([]),
      "GET /qa/material-holds": page([]),
      "GET /quality/inspections": () => json({ type: "about:blank", title: "x", status: 500, code: "INTERNAL", message_fa: "خطا", request_id: RID }, 500),
      "GET /quality/specs": () => json({ type: "about:blank", title: "x", status: 500, code: "INTERNAL", message_fa: "خطا", request_id: RID }, 500),
    });
    expect(await screen.findByText("لاتی با این وضعیت ثبت نشده است.")).toBeInTheDocument();
    // the inspections were not read: nobody can say that nothing happened (REV-1411)
    await waitFor(() => { expect(screen.getByTestId("events-partial")).toBeInTheDocument(); });
    expect(screen.queryByText("رویداد کیفی ثبت نشده است.")).toBeNull();
    await waitFor(() => { expect(screen.getByTestId("kpi-qa-standard")).toHaveTextContent("—"); });
    expect(screen.getByTestId("qa-flow")).toHaveTextContent("— بازرسی باز");
  });

  it("a role without quality.inspection.record starts nothing and reads why", async () => {
    start(MANAGER, {});
    expect(await screen.findByTestId("qa-inspect-disabled")).toBeDisabled();
    expect(screen.getByTestId("qa-sample-disabled")).toBeDisabled();
    const d = await openLot(userEvent.setup());
    await within(d).findByTestId("qa-lot-inspections-empty");
    expect(within(d).queryByTestId("inspection-start")).toBeNull();
    expect(within(d).queryByTestId("case-new")).toBeNull();
  });
});

describe("page 24: the inspector", () => {
  it("chooses the lot from the header button and starts its inspection", async () => {
    const calls = start(INSPECTOR, { "POST /quality/incoming-inspections": () => json(inspection, 201), [`GET /quality/inspections/${INS}`]: () => json(inspection) });
    const user = userEvent.setup();
    await user.click(await screen.findByTestId("qa-inspect"));
    await user.click((await screen.findAllByTestId("qa-pick"))[0] as HTMLElement);
    await user.click(await screen.findByTestId("inspection-start"));
    expect(await screen.findByTestId("inspection-dialog")).toBeInTheDocument();
    const [sent] = posts(calls);
    expect(sent?.path).toBe("/quality/incoming-inspections");
    expect(sent?.body).toEqual({ material_lot_id: LOT });
    expect(sent?.headers["idempotency-key"]).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("a lot without an active hold is not inspected: the reason is written", async () => {
    start(INSPECTOR, { "GET /qa/material-holds": page([]) });
    const d = await openLot(userEvent.setup());
    expect(await within(d).findByTestId("inspection-start-disabled")).toHaveAccessibleDescription(/اول توقف کیفی/);
  });

  it("records a value in the unit of the standard with Latin digits, and a correction names the value it replaces", async () => {
    const m = { measurement_id: id(60), inspection_id: INS, characteristic_no: 1, sample_no: 1, value: "9", visual_result: null, uom: "mm", instrument_id: null, instrument_calibration: "NOT_REQUIRED", judgement: "OUTSIDE", supersedes_measurement_id: null, recorded_by: ME, recorded_at: NOW };
    const calls = start(INSPECTOR, {
      ...withInspection(inspection),
      [`GET /quality/inspections/${INS}/measurements`]: page([m]),
      [`POST /quality/inspections/${INS}/measurements`]: () => json({ ...m, measurement_id: id(61), value: "1.2" }, 201),
    });
    const user = userEvent.setup();
    const d = await openInspection(user);
    const row = await within(d).findByTestId("measurement-row");
    expect(row).toHaveTextContent("خارج از حد");
    expect(within(d).getByTestId("measurements-missing")).toHaveTextContent("ظاهر ساختگی");
    await user.click(within(row).getByTestId("measurement-fix"));
    await user.type(within(d).getByTestId("measurement-value"), "۱٫۲");
    await user.click(within(d).getByTestId("measurement-submit"));
    await waitFor(() => { expect(posts(calls)).toHaveLength(1); });
    expect(posts(calls)[0]?.body).toEqual({ characteristic_no: 1, sample_no: 1, value: "1.2", uom: "mm", supersedes_measurement_id: id(60) });
  });

  it("offers approved defect codes of materials only and warns before a critical one", async () => {
    const calls = start(INSPECTOR, { ...withInspection(inspection), [`POST /quality/inspections/${INS}/defects`]: () => json(found, 201) });
    const user = userEvent.setup();
    const d = await openInspection(user);
    const pick = await within(d).findByTestId("defect-code");
    expect(within(pick).getAllByRole("option").map((o) => o.textContent)).toEqual(["انتخاب کنید", "لکه ساختگی · جزئی", "پارگی ساختگی · بحرانی"]);
    await user.selectOptions(pick, WORST);
    expect(within(d).getByTestId("defect-critical")).toBeInTheDocument();
    await user.type(within(d).getByTestId("defect-quantity"), "1");
    await user.click(within(d).getByTestId("defect-submit"));
    await waitFor(() => { expect(posts(calls)).toHaveLength(1); });
    expect(posts(calls)[0]?.body).toEqual({ defect_id: WORST, quantity_text: "1", note: null });
  });

  it("brings a file himself; until the scan is over it is neither opened nor attached (DEC-169)", async () => {
    const mine = { document_revision_id: FILE, document_id: id(11), title_fa: "مدرک بازرسی مواد", original_name: "syn.png", size_bytes: 1, sha256: "0", uploaded_at: NOW, attached: false, scan_status: "QUARANTINED" };
    const list: unknown[] = [];
    const calls = start([...INSPECTOR, "quality.evidence.upload"], {
      ...withInspection(inspection), [`GET /quality/inspections/${INS}/files`]: () => page(list)(),
      [`POST /quality/inspections/${INS}/files`]: () => { list.push(mine); return json(mine, 202); },
    });
    const user = userEvent.setup();
    const d = await openInspection(user);
    expect(await within(d).findByTestId("evidence-upload-submit")).toBeDisabled();
    // the words of the chooser are ours (REV-1415), and the input keeps its name for a screen reader
    expect(within(d).getByTestId("evidence-upload-name")).toHaveTextContent("فایلی انتخاب نشده است");
    expect(within(d).getByLabelText(/انتخاب فایل/)).toBe(within(d).getByTestId("evidence-upload-file"));
    await user.upload(within(d).getByTestId("evidence-upload-file"), new File(["SYN"], "syn.png", { type: "image/png" }));
    expect(within(d).getByTestId("evidence-upload-name")).toHaveTextContent("syn.png");
    await user.click(within(d).getByTestId("evidence-upload-submit"));
    expect(await within(d).findByTestId("file-scan")).toHaveTextContent("قرنطینه");
    expect(within(d).getByTestId("scan-again")).toBeInTheDocument();
    for (const t of ["file-download", "file-attach"]) expect(within(d).queryByTestId(t)).toBeNull();
    expect(posts(calls)).toHaveLength(1);
    expect(posts(calls)[0]?.headers["idempotency-key"]).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("reads in Persian that the record is not his, and gets no upload after he has sent it", async () => {
    start([...INSPECTOR, "quality.evidence.upload"], { ...withInspection(inspection), [`POST /quality/inspections/${INS}/files`]: refusal(403, "ACCESS_DENIED", "RECORD_NOT_YOURS", "file") });
    const user = userEvent.setup();
    const d = await openInspection(user);
    await user.upload(await within(d).findByTestId("evidence-upload-file"), new File(["SYN"], "syn.png", { type: "image/png" }));
    await user.click(within(d).getByTestId("evidence-upload-submit"));
    expect(within(await within(d).findByTestId("action-error")).getByRole("listitem")).toHaveTextContent(/روی آن کار می‌کنید/);
  });

  it("attaches a file that document control registered for this inspection", async () => {
    const file = { document_revision_id: FILE, document_id: id(11), title_fa: "عکس ساختگی", original_name: "syn.pdf", size_bytes: 1, sha256: "0", uploaded_at: NOW, attached: false, scan_status: "CLEAN" };
    const calls = start(INSPECTOR, { ...withInspection(inspection), [`GET /quality/inspections/${INS}/files`]: page([file]), [`POST /quality/inspections/${INS}/attach-evidence`]: () => json(inspection) });
    const user = userEvent.setup();
    const d = await openInspection(user);
    expect(await within(d).findByTestId("file-download")).toHaveAttribute("href", `/api/v1/quality/inspections/${INS}/files/${FILE}/content`);
    await user.click(within(d).getByTestId("file-attach"));
    await waitFor(() => { expect(posts(calls)).toHaveLength(1); });
    expect(posts(calls)[0]?.body).toEqual({ evidence_document_revision_ids: [FILE] });
    expect(posts(calls)[0]?.headers["if-match"]).toBe('"5"');
  });

  it.each([[SPEC, false], [null, true]])("submits; the written result only without a standard (standard %s)", async (spec, bare) => {
    const calls = start(INSPECTOR, { ...withInspection({ ...inspection, spec_revision_id: spec as string }), [`POST /quality/inspections/${INS}/submit`]: () => json(submitted) });
    const user = userEvent.setup();
    const d = await openInspection(user);
    expect(within(d).queryByTestId("no-standard") !== null).toBe(bare);
    expect(within(d).queryByTestId("measurement-form") === null || !bare).toBe(true);
    await user.type(within(d).getByTestId("submission-quantity"), "2.5");
    await user.type(within(d).getByTestId("submission-note"), "یادداشت");
    if (bare) {
      expect(within(d).getByTestId("submission-submit")).toBeDisabled();
      await user.type(within(d).getByTestId("submission-result"), "سالم");
    }
    await user.click(within(d).getByTestId("submission-submit"));
    await waitFor(() => { expect(posts(calls)).toHaveLength(1); });
    expect(posts(calls)[0]?.body).toEqual({ inspected_quantity_text: "2.5", note: "یادداشت", ...(bare ? { written_result: "سالم" } : {}) });
  });

  it("opens a case (NCR) of the lot", async () => {
    const calls = start(INSPECTOR, { "POST /quality/ncrs": () => json(ncr, 201) });
    const user = userEvent.setup();
    const d = await openLot(user);
    await user.click(await within(d).findByTestId("case-new"));
    const c = await screen.findByTestId("case-dialog");
    await user.selectOptions(within(c).getByTestId("case-severity"), "CRITICAL");
    await user.type(within(c).getByTestId("case-title"), "پارگی");
    await user.type(within(c).getByTestId("case-text"), "شرح ساختگی");
    await user.click(within(c).getByTestId("case-submit"));
    await waitFor(() => { expect(screen.queryByTestId("case-dialog")).toBeNull(); });
    expect(posts(calls)[0]?.body).toEqual({ subject_kind: "MATERIAL_LOT", material_lot_id: LOT, severity: "CRITICAL", title_fa: "پارگی", description_fa: "شرح ساختگی" });
  });

  it("never sees the decision", async () => {
    start([...INSPECTOR, "quality.evidence.upload"], withInspection(submitted));
    const d = await openInspection(userEvent.setup());
    expect(within(d).getByTestId("inspection-waits")).toBeInTheDocument();
    for (const t of ["decision", "submission-form", "measurement-form", "defect-form", "evidence-upload"]) expect(within(d).queryByTestId(t)).toBeNull();
  });
});

describe("page 24: from a critical defect to its case and back (08.5d)", () => {
  const worst = { [`GET /quality/inspections/${INS}/defects`]: page([found]) };
  const HERE = `/qa/materials/lot/${LOT}/${INS}`;

  it("the inspector opens the case from the inspection: severity and defect are already filled in", async () => {
    const user = userEvent.setup();
    const calls = start(INSPECTOR, { ...withInspection(inspection), ...worst, "POST /quality/ncrs": () => json({ ...ncr, serial_id: null, required_grade_text: null }, 201) });
    const d = await openInspection(user);
    expect(await within(d).findByTestId("critical-case")).toHaveTextContent("بدون پرونده عدم انطباقِ باز هیچ تصمیمی ثبت نمی‌شود");
    await user.click(within(d).getByTestId("critical-case-new"));
    const c = await screen.findByTestId("case-dialog");
    expect(within(c).getByTestId("case-severity")).toHaveValue("CRITICAL");
    await user.type(within(c).getByTestId("case-title"), "پارگی");
    await user.type(within(c).getByTestId("case-text"), "شرح ساختگی");
    await user.click(within(c).getByTestId("case-submit"));
    await waitFor(() => { expect(posts(calls)).toHaveLength(1); });
    expect(posts(calls)[0]?.body).toMatchObject({ material_lot_id: LOT, severity: "CRITICAL", defect_ids: [WORST] });
  });

  it("who may not open a case reads who does; an open case is linked with the way back", async () => {
    const user = userEvent.setup();
    start(MANAGER, { ...withInspection(submitted), ...worst });
    const d = await openInspection(user);
    expect(await within(d).findByTestId("critical-case")).toHaveTextContent("بازرس کیفیت پرونده را باز می‌کند");
    expect(within(d).queryByTestId("critical-case-new")).toBeNull();
  });

  it("the address of a waiting decision opens the lot and its inspection", async () => {
    start(MANAGER, { ...withInspection(submitted), ...worst, "GET /quality/ncrs": page([{ ...ncr, serial_id: null, required_grade_text: null }]) }, `#${HERE}`);
    const d = await screen.findByTestId("inspection-dialog");
    expect(await within(d).findByTestId("critical-case-link")).toHaveAttribute("href", `#/qa/nonconformity/${NCR}/from${HERE}`);
  });
});

describe("page 24: the quality manager", () => {
  const DECIDE = `POST /quality/inspections/${INS}/decide-incoming`;

  it("decides the release with the version of the hold; the reason only without a standard", async () => {
    const calls = start(MANAGER, { ...withInspection({ ...submitted, spec_revision_id: null as unknown as string }), [DECIDE]: () => json(submitted) });
    const user = userEvent.setup();
    const d = await openInspection(user);
    expect(within(d).queryByTestId("decision-without")).toBeNull();
    await user.click(within(d).getByTestId("decision-RELEASE"));
    await user.type(within(d).getByTestId("decision-note"), "یادداشت");
    expect(within(d).getByTestId("decision-submit")).toBeDisabled();
    await user.type(within(d).getByTestId("decision-without"), "دلیل ساختگی");
    await user.click(within(d).getByTestId("decision-submit"));
    await waitFor(() => { expect(posts(calls)).toHaveLength(1); });
    expect(posts(calls)[0]?.body).toEqual({ disposition: "RELEASE", quality_hold_id: HOLD, quality_hold_row_version: 3, note: "یادداشت", without_standard_reason: "دلیل ساختگی" });
    expect(posts(calls)[0]?.headers["if-match"]).toBe('"5"');
  });

  it("after a critical defect the case is compulsory and the replaced entry is shown", async () => {
    const calls = start(MANAGER, {
      ...withInspection({ ...submitted, replaced_critical_defect_ids: [FOUND] }),
      [`GET /quality/inspections/${INS}/defects`]: page([found, { ...found, inspection_defect_id: id(70), defect_id: MINOR, severity: "MINOR", supersedes_inspection_defect_id: FOUND }]),
      "GET /quality/ncrs": page([ncr, { ...ncr, ncr_id: id(71), ncr_no: "SYN-NCR-OLD", state: "CLOSED" }]),
      [DECIDE]: () => json(submitted),
    });
    const user = userEvent.setup();
    const d = await openInspection(user);
    await waitFor(() => { expect(within(d).getByTestId("replaced-critical")).toHaveTextContent("پارگی ساختگی"); });
    await user.click(within(d).getByTestId("decision-REJECT_LOT"));
    await user.type(within(d).getByTestId("decision-note"), "یادداشت");
    expect(within(d).getByTestId("decision-submit")).toBeDisabled();
    const pick = within(d).getByTestId("decision-case");
    expect(within(pick).getAllByRole("option")).toHaveLength(2); // the closed case is not offered
    await user.selectOptions(pick, NCR);
    await user.click(within(d).getByTestId("decision-submit"));
    await waitFor(() => { expect(posts(calls)).toHaveLength(1); });
    expect(posts(calls)[0]?.body).toMatchObject({ disposition: "REJECT_LOT", ncr_id: NCR });
  });

  const held = (over: object) => ({ ...submitted, ...over });
  const EARLIER = id(80);
  it.each([["KEEP_ON_HOLD", true], ["RELEASE", false]])("a critical defect of an earlier inspection counts until the lot was released (%s, REV-1404)", async (end, needed) => {
    start(MANAGER, {
      "GET /quality/inspections": page([held({}), held({ inspection_id: EARLIER, inspection_no: "SYN-QM-0", status: "DECIDED", incoming_disposition: end, created_at: "2026-01-01T00:00:00Z" })]),
      [`GET /quality/inspections/${INS}`]: () => json(submitted),
      [`GET /quality/inspections/${EARLIER}/defects`]: page([{ ...found, inspection_id: EARLIER }]),
    });
    const user = userEvent.setup();
    await user.click(await within(await openLot(user)).findByText("بررسی و تصمیم"));
    const d = await screen.findByTestId("inspection-dialog");
    await user.click(await within(d).findByTestId("decision-REJECT_LOT"));
    await user.type(within(d).getByTestId("decision-note"), "یادداشت");
    if (needed) {
      expect(await within(d).findByTestId("decision-case")).toBeInTheDocument();
      expect(d).toHaveTextContent("هنوز پرونده بازی برای این لات نیست");
      expect(within(d).getByTestId("decision-submit")).toBeDisabled();
    } else {
      await waitFor(() => { expect(within(d).getByTestId("decision-submit")).toBeEnabled(); });
      expect(within(d).queryByTestId("decision-case")).toBeNull();
    }
  });

  it.each([
    ["qa-reject", "NCR_REQUIRED", "رد لات ثبت نشد.", /پرونده عدم انطباق باز ندارد/],
    ["qa-release", "INSPECTION_MISSING", "لات آزاد نشد.", /هنوز بازرسی نشده/],
    ["qa-release", "PARENT_STOPPED_LATER", "لات آزاد نشد.", /لات اصلی/],
  ])("the hold page says the real cause of a refusal (%s %s, REV-1401)", async (button, cause, first, why) => {
    start(MANAGER, {
      [`POST /qa/material-holds/${HOLD}/release`]: () => json({ type: "about:blank", title: "x", status: 409, code: "STATE_TRANSITION_NOT_ALLOWED", message_fa: "درخواست رد شد.", request_id: RID, errors: [{ field: "hold", code: "LOT_INSPECTION_REQUIRED", message: "x" }, { field: "hold", code: cause, message: "x" }] }, 409),
    });
    const user = userEvent.setup();
    await user.click(await within(await openLot(user)).findByTestId(button));
    const d = await screen.findByTestId("qa-end-dialog");
    await user.type(within(d).getByTestId("reason-input"), "دلیل ساختگی");
    await user.click(within(d).getByTestId("reason-submit"));
    const lines = within(await within(d).findByTestId("action-error")).getAllByRole("listitem");
    expect(lines.map((x) => x.textContent)).toEqual([first, expect.stringMatching(why)]);
    for (const x of lines) expect(x.textContent).not.toMatch(/[A-Za-z]/);
  });

  it.each([
    [409, "STATE_TRANSITION_NOT_ALLOWED", "INSPECTION_OUTDATED", "disposition"],
    [403, "ACCESS_DENIED", "APPROVER_IS_MAKER", "inspection_id"],
    [409, "STATE_TRANSITION_NOT_ALLOWED", "NCR_REQUIRED", "ncr_id"],
    [409, "STATE_TRANSITION_NOT_ALLOWED", "MEASUREMENT_OUTSIDE_LIMITS", "disposition"],
  ])("a refusal is read in Persian (%i %s %s)", async (status, top, reason, field) => {
    start(MANAGER, { ...withInspection(submitted), [DECIDE]: refusal(status, top, reason, field) });
    const user = userEvent.setup();
    const d = await openInspection(user);
    await user.click(within(d).getByTestId("decision-RELEASE"));
    await user.type(within(d).getByTestId("decision-note"), "یادداشت");
    await user.click(within(d).getByTestId("decision-submit"));
    const said = await within(d).findByTestId("action-error");
    const line = within(said).getByRole("listitem");
    expect(line.textContent).toMatch(/[آ-ی]/);
    expect(line.textContent).not.toMatch(/[A-Za-z]/);
  });

  it("while an inspection is open the hold itself is not ended", async () => {
    start(MANAGER, withInspection(submitted));
    const d = await openLot(userEvent.setup());
    expect(await within(d).findByTestId("qa-release-waits")).toBeDisabled();
    expect(within(d).getByTestId("qa-reject-waits")).toBeDisabled();
    expect(within(d).queryByTestId("qa-release")).toBeNull();
  });
});

describe("page 24: no decision number, no permission name and no machine word for anybody (REV-1400)", () => {
  const WAREHOUSE = ["qa.material_hold.read", "warehouse.stock.read", "warehouse.snapshot.read"];
  const banner = { snapshot_id: null, as_of: NOW, freshness: "STALE", threshold_hours: null, threshold_basis: "TECHNICAL_DEFAULT", threshold_configured: false, flags: ["SAME_AS_OF"], blocked_by_decisions: ["DEC-016"] };
  const clean = () => {
    const seen = [document.body.textContent, ...[...document.querySelectorAll("[title],[aria-label],[aria-description],[placeholder]")].flatMap((e) => ["title", "aria-label", "aria-description", "placeholder"].map((a) => e.getAttribute(a) ?? ""))].join("\n");
    expect(seen).not.toMatch(/(DEC|REV)-?\d+/);
    expect(seen).not.toMatch(/[a-z_]+\.[a-z_]+\.[a-z_]+/);
    expect(seen).not.toMatch(/\b[A-Z]{3,}_[A-Z_]+\b(?<!SYN_FT2)/);
  };
  it.each([["inspector", INSPECTOR], ["manager", MANAGER], ["warehouse", WAREHOUSE], ["holds only", ["qa.material_hold.read"]], ["nothing", []]])("%s", async (_who, actions) => {
    start(actions, { ...withInspection(submitted), "GET /warehouse/source-snapshots": () => json({ items: [], page: { page_size: 20, next_cursor: null }, banner }) });
    const user = userEvent.setup();
    await screen.findByTestId("qa-page");
    await waitFor(() => { expect(document.querySelector(".state--loading")).toBeNull(); });
    clean();
    for (const help of screen.queryAllByTestId("page-help")) {
      await user.click(help);
      expect(await screen.findByTestId("page-help-dialog")).toBeInTheDocument();
      clean();
      await user.keyboard("{Escape}");
    }
    if (!actions.includes("warehouse.stock.read")) return;
    const d = await openLot(user);
    await waitFor(() => { expect(document.querySelector(".state--loading")).toBeNull(); });
    clean();
    const open = within(d).queryByTestId("inspection-open");
    if (open) { await user.click(open); await within(await screen.findByTestId("inspection-dialog")).findByTestId("inspection-summary"); clean(); }
  });
});

describe("page 24: what was not read never looks like «nothing there» (REV-1411)", () => {
  const broken = () => json({ type: "about:blank", title: "x", status: 500, code: "INTERNAL", message_fa: "خطا", request_id: RID }, 500);

  it("holds: no «none», no start and no decision on an unknown hold", async () => {
    start([...INSPECTOR, ...MANAGER], { ...withInspection(submitted), "GET /qa/material-holds": broken });
    const user = userEvent.setup();
    const d = await openLot(user);
    await waitFor(() => { expect(within(d).getByTestId("not-read")).toHaveTextContent("توقف‌های این لات دریافت نشد"); });
    expect(within(d).queryByTestId("qa-lot-holds-empty")).toBeNull();
    await user.click(await within(d).findByTestId("inspection-open"));
    const i = await screen.findByTestId("inspection-dialog");
    expect(await within(i).findByTestId("decision-form")).toHaveTextContent("توقف‌های این لات دریافت نشده است");
    expect(within(i).getByTestId("decision-submit")).toBeDisabled();
  });

  it("holds: a lot that may be inspected says that they are unknown", async () => {
    start(INSPECTOR, { "GET /qa/material-holds": broken });
    expect(await within(await openLot(userEvent.setup())).findByTestId("inspection-start-unknown")).toBeDisabled();
  });

  it("inspections: the hold is not ended, and no draft is not «no open inspection»", async () => {
    start([...INSPECTOR, ...MANAGER], { "GET /quality/inspections": broken });
    const user = userEvent.setup();
    const d = await openLot(user);
    expect(await within(d).findByTestId("qa-release-unknown")).toBeDisabled();
    expect(within(d).queryByTestId("qa-lot-inspections-empty")).toBeNull();
    await user.keyboard("{Escape}");
    await user.click(screen.getByTestId("qa-sample"));
    const pick = await screen.findByTestId("qa-pick-dialog");
    expect(await within(pick).findByTestId("not-read")).toHaveTextContent("بازرسی‌های باز دریافت نشد");
    expect(within(pick).queryByTestId("qa-pick-empty")).toBeNull();
  });

  it("a lot from an address that is not there says so", async () => {
    start(READ, { [`GET /warehouse/lots/${id(99)}`]: () => json({ type: "about:blank", title: "x", status: 404, code: "NOT_FOUND", message_fa: "یافت نشد", request_id: RID }, 404) }, `#/qa/materials/lot/${id(99)}`);
    expect(await screen.findByTestId("qa-lot-missing")).toBeInTheDocument();
  });
});

describe("page 24: names and freshness for the quality roles", () => {
  const banner = { snapshot_id: id(70), as_of: NOW, freshness: "FRESH", threshold_hours: "24", threshold_basis: "OWNER_APPROVED", threshold_configured: true, flags: [], blocked_by_decisions: [] };
  const item = { material_id: MAT, code: "SYN-M-1", canonical_name_fa: "ماده ساختگی", base_uom: "SYN_FT2", status: "ACTIVE", row_version: 1 };

  it("shows code and name of the material, and how old the official stock is, without the right on the stock files", async () => {
    const calls = start([...READ, PERM4.materialRead], { "GET /materials/items": page([item]), "GET /warehouse/availability": () => json({ material_id: MAT, balances: [], snapshot: banner }) });
    await waitFor(() => { expect(screen.getByTestId("qa-row")).toHaveTextContent("ماده ساختگی"); });
    expect(screen.getByTestId("qa-row")).toHaveTextContent("SYN-M-1");
    const note = await screen.findByTestId("snapshot-banner");
    expect(note).toHaveAttribute("data-freshness", "FRESH");
    expect(note).toHaveTextContent("آخرین موجودی دریافتی از راهکاران");
    expect(calls.filter((c) => c.path === "/warehouse/source-snapshots")).toEqual([]);
    expect(calls.find((c) => c.path === "/warehouse/availability")?.query).toContain(MAT);
  });

  it("speaks Persian: no «Hold», «Traceability», «Snapshot» or «Lot»", async () => {
    start([...INSPECTOR, PERM6.snapshotRead], { "GET /warehouse/lots": page([{ ...lot, quality_status: "ON_HOLD" }]), "GET /warehouse/source-snapshots": () => json({ items: [], page: { page_size: 20, next_cursor: null }, banner }) });
    await openLot(userEvent.setup());
    await waitFor(() => { expect(screen.getByTestId("snapshot-banner")).toHaveAttribute("data-freshness", "FRESH"); });
    expect(`${screen.getByTestId("qa-page").textContent} ${screen.getByTestId("qa-lot-dialog").textContent}`).not.toMatch(/Hold|Traceability|Snapshot|\bLot\b/);
  });
});
