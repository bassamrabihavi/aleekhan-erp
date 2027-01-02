// PHASE_11 / 11.5: pages 42 (parameters and form layouts) and 45 (assistant). fetch is stubbed at the HTTP boundary only;
// every value is SYNTHETIC; the "answers" below are invented texts of the stub, no provider exists.
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import type { FieldChoice, LayoutField, LayoutPreviewField } from "./api/phase11";
import { added, inZone, moved, replaced, startingFields, without } from "./lib/layoutDraft";
import { LATER, ME, NOW, ok, open, OTHER, page, prob, stub, threePages, type Route } from "./test/phase11Stub";

const LAY = "f1000000-0000-4000-8000-000000000001";
const LREV = "f2000000-0000-4000-8000-000000000001";
const TALK = "a1000000-0000-4000-8000-000000000001";
const ASKED = "a2000000-0000-4000-8000-000000000001";
const entry = (field_key: string, display_order: number, over: Partial<LayoutField> = {}): LayoutField => ({ field_key, zone_key: "order_spec", display_order, required: false, required_if: null, access: "EDITABLE", ...over });
const choice = (field_key: string, label_fa: string, over: Partial<FieldChoice> = {}): FieldChoice => ({ field_key, source: "MODULE", label_fa, datatype: "STRING", allowed_values: null, reference_scope: null, editable: true, mandatory: false, ...over });
/** As the preview of the server describes a field. */
const drawn = (e: LayoutField, label_fa: string, over: Partial<LayoutPreviewField> = {}): LayoutPreviewField => ({ ...e, label_fa, datatype: "STRING", allowed_values: null, reference_scope: null, options: null, required_now: e.required, ...over });

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn(); // jsdom has no layout
  document.cookie = "csrftoken=syn-csrf-token; path=/";
});

describe("edits of a layout draft", () => {
  const all = [entry("a", 1), entry("b", 2), entry("c", 1, { zone_key: "more_info" })];
  const keys = (f: LayoutField[], zone = "order_spec") => inZone(f, zone).map((x) => `${x.field_key}${String(x.display_order)}`);
  it("moves inside one zone and stops at its edges", () => {
    expect(keys(moved(all, "b", -1))).toEqual(["b1", "a2"]);
    expect(keys(moved(all, "a", -1))).toEqual(["a1", "b2"]);
    expect(keys(moved(all, "c", 1), "more_info")).toEqual(["c1"]);
  });
  it("another zone: to its end, both zones numbered again; removal closes the gap", () => {
    const next = replaced(all, { ...entry("a", 1), zone_key: "more_info" });
    expect(keys(next)).toEqual(["b1"]);
    expect(keys(next, "more_info")).toEqual(["c1", "a2"]);
    expect(keys(without(all, "a"))).toEqual(["b1"]);
  });
  it("a new field takes the limits of its module; the first draft has the module fields only", () => {
    const ro = choice("d", "د", { editable: false });
    expect(added(all, ro, "order_spec").at(-1)).toMatchObject({ field_key: "d", display_order: 3, access: "READ_ONLY", required: false });
    const start = startingFields([choice("a", "الف", { mandatory: true }), choice("x", "پویا", { source: "DYNAMIC" })], "order_spec");
    expect(start).toEqual([entry("a", 1, { required: true })]);
  });
});

const CONFIG = ["platform.config.parameter.read", "platform.config.field.read", "platform.config.field.define", "platform.config.field.publish", "platform.config.layout.read", "platform.config.layout.draft", "platform.config.layout.approve", "platform.config.layout.publish"];
const layoutRev = (over: Record<string, unknown> = {}) => ({ revision_id: LREV, layout_id: LAY, revision_no: 1, fields: [entry("syn_one", 1), entry("syn_two", 2, { required: true })], effective_from: LATER, status: "DRAFT", restored_from_revision_id: null, created_by: OTHER, author_ids: [OTHER], approved_by: null, published_by: null, reason: "دلیل ساختگی", row_version: 7, ...over });
const FIELD = { field_key: "syn_one", entity_scope: "order", label_fa: "فیلد ساختگی یک", datatype: "ENUM", security_class: "S1", help_fa: null, status: "DRAFT", row_version: 3 };
function config(rev: Record<string, unknown>, more: Record<string, Route> = {}): Record<string, Route> {
  const base = `/admin/form-layouts/${LAY}`;
  return {
    "GET /admin/parameters": () => page([]),
    "GET /admin/dynamic-fields": () => page([FIELD]),
    "GET /admin/dynamic-fields/syn_one/options": () => ok({ field_key: "syn_one", datatype: "ENUM", allowed_values: ["الف", "ب"], reference_scope: null, status: "DRAFT", author_ids: [ME], row_version: 3 }),
    "GET /admin/form-layouts": () => page([{ layout_id: LAY, entity_scope: "order", label_fa: "فرم ساختگی", published_revision_id: null, row_version: 2 }]),
    [`GET ${base}/revisions`]: () => page([rev]),
    [`GET ${base}/fields`]: () => page([choice("syn_one", "فیلد ساختگی یک", { source: "DYNAMIC" }), choice("syn_two", "فیلد ساختگی دو")]),
    [`GET ${base}/revisions/${LREV}/diff`]: () => ok({ revision_id: LREV, base_revision_id: null, changes: [] }),
    [`POST ${base}/revisions/${LREV}/preview`]: () => ok({ revision_id: LREV, fields: (rev.fields as LayoutField[]).map((f) => drawn(f, `برچسب ${f.field_key}`)), problems: [] }),
    ...more,
  };
}

describe("page 42: form layouts and fields", () => {
  it("a moved field is saved as a whole list with If-Match; nothing is sent before", async () => {
    const path = `/admin/form-layouts/${LAY}/revisions/${LREV}`;
    const calls = stub(CONFIG, config(layoutRev(), { [`PATCH ${path}`]: () => ok(layoutRev({ row_version: 8 })) }));
    open("#/parameters");
    await userEvent.click(await screen.findByTestId("field-down-syn_one"));
    expect(screen.getByTestId("move-status")).toHaveTextContent("در جای ۲");
    expect(screen.getByTestId("layout-submit-disabled")).toHaveAttribute("title", expect.stringContaining("نخست ذخیره کنید"));
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);
    await userEvent.click(screen.getByTestId("layout-save"));
    await userEvent.type(screen.getByTestId("rule-reason"), "ترتیب ساختگی");
    await userEvent.click(screen.getByTestId("layout-save-submit"));
    await waitFor(() => { expect(calls.find((c) => c.method === "PATCH")).toBeDefined(); });
    const sent = calls.find((c) => c.method === "PATCH");
    expect(sent?.body).toEqual({ reason: "ترتیب ساختگی", fields: [entry("syn_one", 2), entry("syn_two", 1, { required: true })] });
    expect(sent?.headers.get("If-Match")).toBe('"7"');
    expect(sent?.headers.get("Idempotency-Key")).toBeTruthy();
  });

  it("whoever wrote on the revision neither approves nor publishes it, the owner included (DEC-136)", async () => {
    stub(CONFIG, config(layoutRev({ status: "IN_REVIEW", author_ids: [OTHER, ME] })), "owner_admin");
    const one = open("#/parameters");
    expect(await screen.findByTestId("layout-approve-disabled")).toBeDisabled();
    expect(screen.getByTestId("layout-author-note")).toHaveTextContent("DEC-136");
    one.unmount();
    stub(CONFIG, config(layoutRev({ status: "APPROVED", author_ids: [ME] })), "owner_admin");
    const two = open("#/parameters");
    expect(await screen.findByTestId("layout-publish-disabled")).toBeDisabled();
    two.unmount();
    stub(CONFIG, config(layoutRev({ status: "APPROVED" })));
    open("#/parameters");
    expect(await screen.findByTestId("layout-publish")).toBeEnabled();
    expect(screen.getByTestId("layout-rollback-disabled")).toHaveAttribute("title", expect.stringContaining("نسخه منتشرشده پیشین"));
  });

  it("says on the page and in the publish dialogs that no form uses a layout yet (REV-1181)", async () => {
    const told = "هنوز هیچ فرمی از این چیدمان‌ها و فیلدها استفاده نمی‌کند";
    stub(CONFIG, config(layoutRev({ status: "APPROVED" }), {
      "GET /admin/dynamic-fields/syn_one/options": () => ok({ field_key: "syn_one", datatype: "ENUM", allowed_values: ["الف"], reference_scope: null, status: "DRAFT", author_ids: [OTHER], row_version: 3 }),
    }));
    open("#/parameters");
    expect(await screen.findByTestId("page-parameters")).toHaveTextContent(told);
    await userEvent.click(await screen.findByTestId("layout-publish"));
    expect(screen.getByTestId("layout-decide-dialog")).toHaveTextContent(told);
    await userEvent.keyboard("{Escape}");
    await userEvent.click(screen.getByTestId("field-open-syn_one"));
    await waitFor(() => { expect(screen.getByTestId("field-publish")).toBeEnabled(); });
    await userEvent.click(screen.getByTestId("field-publish"));
    expect(screen.getByTestId("field-move-dialog")).toHaveTextContent(told);
    expect(document.body).not.toHaveTextContent(/نشان داده می‌شود\. رکوردهای پیشین|در سرور اعمال می‌شود|از فرم‌ها برداشته/);
  });

  it("the author of a field sees why he cannot publish it", async () => {
    stub(CONFIG, config(layoutRev()));
    open("#/parameters");
    await userEvent.click(await screen.findByTestId("field-open-syn_one"));
    expect(await screen.findByTestId("field-author-note")).toHaveTextContent("نفر دوم");
    expect(screen.getByTestId("field-publish-disabled")).toBeDisabled();
  });

  const ASKED = { retirement_id: "00000000-0000-4000-8000-0000000000e1", field_key: "syn_one", status: "PENDING", reason: "دیگر لازم نیست", requested_by: OTHER, requested_at: "2026-01-01T08:00:00Z", decided_by: null, decided_at: null, decision_reason: null, barred_ids: [OTHER], row_version: 1 };
  const published = (retirements: unknown[], more: Record<string, () => Response> = {}, rev = layoutRev()) =>
    config(rev, { "GET /admin/dynamic-fields": () => page([{ ...FIELD, status: "PUBLISHED" }]), "GET /admin/dynamic-fields/syn_one/retirements": () => page(retirements), ...more });

  it("reads older layouts after a click and lets one be picked", async () => {
    const no = (n: number) => `f2000000-0000-4000-8000-00000000001${String(n)}`;
    const revs = [3, 2, 1].map((n) => layoutRev({ revision_id: no(n), revision_no: n, status: n === 3 ? "PUBLISHED" : "SUPERSEDED" }));
    const base = `/admin/form-layouts/${LAY}/revisions`;
    const diffs = Object.fromEntries(revs.map((r) => [`GET ${base}/${r.revision_id}/diff`, () => ok({ revision_id: r.revision_id, base_revision_id: null, changes: [] })]));
    stub(CONFIG, config(layoutRev(), { ...diffs, [`GET ${base}`]: threePages(revs) }));
    open("#/parameters");
    await userEvent.click(await screen.findByTestId("older-load"));
    await userEvent.click(within(await screen.findByTestId("layout-revision-2")).getByRole("button"));
    expect(screen.getByTestId("layout-status").parentElement).toHaveTextContent("نسخه ۲");
    await userEvent.click(screen.getByTestId("older-load"));
    expect(await screen.findByTestId("layout-revision-1")).toBeInTheDocument();
    expect(screen.queryByTestId("older-rows")).not.toBeInTheDocument();
  });

  it("going back to a layout asks for a second person (DEC-135)", async () => {
    const path = `/admin/form-layouts/${LAY}/rollback`;
    const calls = stub(CONFIG, config(layoutRev({ status: "SUPERSEDED" }), { [`POST ${path}`]: () => ok(layoutRev({ status: "IN_REVIEW", restored_from_revision_id: LREV }), 201) }));
    const one = open("#/parameters");
    const note = await screen.findByTestId("layout-rollback-note");
    expect(note).toHaveTextContent("(DEC-135)");
    expect(note).not.toHaveTextContent("موقت");
    await userEvent.click(screen.getByTestId("layout-rollback"));
    expect(screen.getByTestId("layout-decide-dialog")).toHaveTextContent("تا آن زمان چیدمان جاری می‌ماند");
    await userEvent.type(screen.getByTestId("reason-input"), "دلیل ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    await waitFor(() => { expect(screen.queryByTestId("layout-decide-dialog")).not.toBeInTheDocument(); });
    expect(calls.find((c) => c.path === path)?.body).toEqual({ target_revision_id: LREV, reason: "دلیل ساختگی" });
    one.unmount();
    stub(CONFIG, config(layoutRev({ status: "IN_REVIEW", author_ids: [ME], restored_from_revision_id: LREV })), "owner_admin");
    open("#/parameters");
    expect(await screen.findByTestId("layout-approve-disabled")).toHaveAttribute("title", expect.stringContaining("DEC-135"));
    expect(screen.getByTestId("layout-reject-disabled")).toBeDisabled();
  });

  it("a field is retired by a request and a second person; the asker takes it back only", async () => {
    const top = "/admin/dynamic-fields/syn_one";
    const rows: unknown[] = [];
    const mine = { ...ASKED, requested_by: ME, barred_ids: [ME, OTHER] };
    const calls = stub(CONFIG, published(rows, {
      [`POST ${top}/retire`]: () => { rows.unshift(mine); return ok(mine, 201); },
      [`POST ${top}/retirements/${ASKED.retirement_id}/withdraw`]: () => { rows[0] = { ...mine, status: "WITHDRAWN", decided_by: ME }; return ok(rows[0]); },
    }), "owner_admin");
    open("#/parameters");
    await userEvent.click(await screen.findByTestId("field-open-syn_one"));
    const note = await screen.findByTestId("field-retire-note");
    expect(note).toHaveTextContent("(DEC-135)");
    expect(note).not.toHaveTextContent("موقت");
    await userEvent.click(await screen.findByTestId("field-retire"));
    await userEvent.type(screen.getByTestId("reason-input"), "دلیل ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    expect(await screen.findByTestId("retirement-status")).toHaveTextContent("منتظر نفر دوم");
    expect(screen.getByTestId("field-status")).toHaveTextContent("منتشرشده"); // still in use
    expect(screen.getByTestId("retirement-approve-disabled")).toHaveAttribute("title", expect.stringContaining("مالک هم استثنا نیست"));
    expect(screen.getByTestId("retirement-reject-disabled")).toBeDisabled();
    expect(screen.getByTestId("field-retire-disabled")).toHaveAttribute("title", expect.stringContaining("منتظر تصمیم"));
    await userEvent.click(screen.getByTestId("retirement-withdraw"));
    await userEvent.type(screen.getByTestId("reason-input"), "دلیل ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    await waitFor(() => { expect(screen.getByTestId("retirement-status")).toHaveTextContent("پس‌گرفته‌شده"); });
    expect(screen.getByTestId("field-retire")).toBeEnabled();
    expect(calls.find((c) => c.path.endsWith("/withdraw"))?.headers.get("If-Match")).toContain("1");
  });

  it("people of a layout and of a retirement: the name only where the server gives it", async () => {
    const people = { status: "PUBLISHED", approved_by: OTHER, published_by: OTHER };
    stub(CONFIG, published([ASKED], {}, layoutRev(people)));
    const plain = open("#/parameters");
    const short = (await screen.findByTestId("layout-people")).textContent;
    await userEvent.click(await screen.findByTestId("field-open-syn_one"));
    await screen.findByTestId("retirement-people");
    expect(screen.queryByTestId("requester-name")).not.toBeInTheDocument();
    plain.unmount();
    const names = { created_by_name: "نویسنده ساختگی", approved_by_name: "تأییدکننده ساختگی", published_by_name: "ناشر ساختگی" };
    stub(CONFIG, published([{ ...ASKED, requested_by_name: "درخواست‌دهنده ساختگی" }], {}, layoutRev({ ...people, ...names })));
    open("#/parameters");
    const id = short.split(" / ")[0] ?? "";
    expect(await screen.findByTestId("layout-people")).toHaveTextContent(Object.values(names).map((n) => `${n} ${id}`).join(" / "));
    await userEvent.click(await screen.findByTestId("field-open-syn_one"));
    expect(await screen.findByTestId("retirement-people")).toHaveTextContent(`درخواست‌دهنده ساختگی ${id}`);
  });

  it("the second person approves the retirement of a field", async () => {
    const path = `/admin/dynamic-fields/syn_one/retirements/${ASKED.retirement_id}/approve`;
    const calls = stub(CONFIG, published([ASKED], { [`POST ${path}`]: () => ok({ ...ASKED, status: "APPROVED", decided_by: ME }) }));
    open("#/parameters");
    await userEvent.click(await screen.findByTestId("field-open-syn_one"));
    expect(await screen.findByTestId("retirement-withdraw-disabled")).toHaveAttribute("title", expect.stringContaining("فقط درخواست‌دهنده"));
    await userEvent.click(screen.getByTestId("retirement-approve"));
    expect(screen.getByTestId("field-move-dialog")).toHaveTextContent("برگشت ندارد");
    await userEvent.type(screen.getByTestId("reason-input"), "دلیل ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    await waitFor(() => { expect(calls.some((c) => c.path === path)).toBe(true); });
  });

  it("a retirement refused by the condition of another field says so and names the place (REV-1201)", async () => {
    const path = `/admin/dynamic-fields/syn_one/retirements/${ASKED.retirement_id}/approve`;
    const place = "customer.revisions.3.syn_two.required_if";
    stub(CONFIG, published([ASKED], { [`POST ${path}`]: () => new Response(JSON.stringify({ type: "about:blank", title: "x", status: 409, code: "STATE_TRANSITION_NOT_ALLOWED", message_fa: "پیام ساختگی", request_id: "r", errors: [{ field: place, code: "FIELD_CONDITION_IN_USE" }] }), { status: 409, headers: { "Content-Type": "application/problem+json" } }) }));
    open("#/parameters");
    await userEvent.click(await screen.findByTestId("field-open-syn_one"));
    await userEvent.click(await screen.findByTestId("retirement-approve"));
    await userEvent.type(screen.getByTestId("reason-input"), "دلیل ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    expect(await screen.findByText(place)).toBeInTheDocument();
    expect(screen.getByTestId("field-move-dialog")).toHaveTextContent("شرط یک فیلد دیگر در چیدمان جاری یا آینده این فیلد را می‌خواند");
  });

  it("a request list that failed is not shown as one still on its way (REV-1203)", async () => {
    const top = "/admin/dynamic-fields/syn_one";
    const failed = () => prob("ACCESS_DENIED", 403);
    stub(CONFIG, published([], { [`GET ${top}/retirements`]: failed }));
    open("#/parameters");
    await userEvent.click(await screen.findByTestId("field-open-syn_one"));
    await waitFor(() => { expect(screen.getByTestId("field-retire-disabled")).toHaveAttribute("title", expect.stringContaining("دریافت نشد؛ دوباره تلاش کنید")); });
    expect(screen.getByTestId("field-dialog")).not.toHaveTextContent("هنوز دریافت نشده");
  });

  it("the same for the authors of a draft field", async () => {
    stub(CONFIG, config(layoutRev(), { "GET /admin/dynamic-fields/syn_one/options": () => prob("ACCESS_DENIED", 403), "GET /admin/dynamic-fields": () => page([{ ...FIELD, status: "DRAFT" }]) }));
    open("#/parameters");
    await userEvent.click(await screen.findByTestId("field-open-syn_one"));
    await waitFor(() => { expect(screen.getByTestId("field-publish-disabled")).toHaveAttribute("title", expect.stringContaining("نویسندگان فیلد دریافت نشد؛ دوباره تلاش کنید")); });
  });

  it("problems of the server are named; trial values go to the preview only when asked", async () => {
    const path = `/admin/form-layouts/${LAY}/revisions/${LREV}/preview`;
    const calls = stub(CONFIG, config(layoutRev(), { [`POST ${path}`]: () => ok({ revision_id: LREV, fields: [drawn(entry("syn_one", 1), "فیلد ساختگی یک")], problems: [{ field_key: "syn_two", code: "FIELD_NOT_EDITABLE" }] }) }));
    open("#/parameters");
    expect(await screen.findByTestId("layout-problems")).toHaveTextContent("فیلد ساختگی دو");
    await userEvent.type(screen.getByTestId("trial-syn_one"), "آزمایشی");
    expect(calls.filter((c) => c.path === path)).toHaveLength(1);
    await userEvent.click(screen.getByTestId("preview-run"));
    await waitFor(() => { expect(calls.filter((c) => c.path === path).at(-1)?.body).toEqual({ values: [{ field_key: "syn_one", value: "آزمایشی" }] }); });
  });

  it("the comparison of layouts shows its start time in the Jalali calendar of Tehran", async () => {
    const path = `/admin/form-layouts/${LAY}/revisions/${LREV}/diff`;
    stub(CONFIG, config(layoutRev(), { [`GET ${path}`]: () => ok({ revision_id: LREV, base_revision_id: LAY, changes: [{ path: "effective_from", before: null, after: LATER }] }) }));
    open("#/parameters");
    expect(await screen.findByText(/۱۳ دی ۱۴۰۸ ساعت ۰۰:۰۰/, { selector: "td bdi" })).toHaveAttribute("dir", "rtl");
  });

  it("the second person rejects a layout with a reason", async () => {
    const path = `/admin/form-layouts/${LAY}/revisions/${LREV}/reject`;
    const calls = stub(CONFIG, config(layoutRev({ status: "IN_REVIEW" }), { [`POST ${path}`]: () => ok(layoutRev({ status: "REJECTED" })) }));
    open("#/parameters");
    await userEvent.click(await screen.findByTestId("layout-reject"));
    await userEvent.type(screen.getByTestId("reason-input"), "رد ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    await waitFor(() => { expect(screen.queryByTestId("layout-decide-dialog")).not.toBeInTheDocument(); });
    const sent = calls.find((c) => c.path === path);
    expect(sent?.body).toEqual({ reason: "رد ساختگی" });
    expect(sent?.headers.get("If-Match")).toBe('"7"');
  });

  it("a REFERENCE field names the form its records come from", async () => {
    const top = "/admin/dynamic-fields/syn_one";
    const options = (scope: string | null) => ok({ field_key: "syn_one", datatype: "REFERENCE", allowed_values: null, reference_scope: scope, status: "DRAFT", author_ids: [OTHER], row_version: 3 });
    const calls = stub(CONFIG, config(layoutRev(), {
      "GET /admin/dynamic-fields": () => page([{ ...FIELD, datatype: "REFERENCE" }]),
      [`GET ${top}/options`]: () => options(null),
      [`PATCH ${top}/options`]: () => options("product"),
    }));
    open("#/parameters");
    await userEvent.click(await screen.findByTestId("field-open-syn_one"));
    await userEvent.selectOptions(await screen.findByTestId("draft-reference"), "product");
    expect(screen.queryByTestId("draft-options")).not.toBeInTheDocument();
    await userEvent.type(screen.getByTestId("rule-reason"), "ارجاع ساختگی");
    await userEvent.click(screen.getByTestId("draft-options-save"));
    await waitFor(() => { expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ reference_scope: "product", reason: "ارجاع ساختگی" }); });
  });

  it("a field that is mandatory on a condition: complete before it is taken over, saved as an expression", async () => {
    const path = `/admin/form-layouts/${LAY}/revisions/${LREV}`;
    const calls = stub(CONFIG, config(layoutRev(), { [`PATCH ${path}`]: () => ok(layoutRev({ row_version: 8 })) }));
    open("#/parameters");
    await userEvent.click(await screen.findByTestId("field-settings-syn_one"));
    await userEvent.selectOptions(screen.getByTestId("settings-need"), "if");
    expect(screen.getByTestId("settings-submit")).toBeDisabled();
    await userEvent.selectOptions(screen.getByTestId("expr-variable-0.0"), "syn_two");
    await userEvent.type(screen.getByTestId("expr-literal-0.1"), "ویژه");
    await userEvent.click(screen.getByTestId("settings-submit"));
    expect(screen.getByTestId("layout-field-syn_one")).toHaveTextContent("اجباری به شرط");
    await userEvent.click(screen.getByTestId("layout-save"));
    await userEvent.type(screen.getByTestId("rule-reason"), "شرط ساختگی");
    await userEvent.click(screen.getByTestId("layout-save-submit"));
    await waitFor(() => { expect(calls.some((c) => c.method === "PATCH")).toBe(true); });
    const required_if = { op: "EQ", args: [{ op: "VARIABLE", variable: "syn_two" }, { op: "LITERAL", literal: "ویژه" }] };
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ reason: "شرط ساختگی", fields: [entry("syn_one", 1, { required_if }), entry("syn_two", 2, { required: true })] });
  });

  it("a condition that is met marks the field in the preview", async () => {
    stub(CONFIG, config(layoutRev(), {
      [`POST /admin/form-layouts/${LAY}/revisions/${LREV}/preview`]: () => ok({ revision_id: LREV, fields: [drawn(entry("syn_one", 1), "فیلد ساختگی یک", { required_now: true }), drawn(entry("syn_two", 2), "فیلد ساختگی دو")], problems: [] }),
    }));
    open("#/parameters");
    expect(await screen.findByLabelText("فیلد ساختگی یک *")).toBeInTheDocument();
    expect(screen.getByLabelText("فیلد ساختگی دو")).toBeInTheDocument();
  });

  it("the preview draws a field from its own answer: label, type and the labels of a closed list", async () => {
    const status = [{ value: "DRAFT", label_fa: "پیش‌نویس" }, { value: "CONFIRMED", label_fa: "تأییدشده" }];
    const path = `/admin/form-layouts/${LAY}/revisions/${LREV}/preview`;
    const calls = stub(CONFIG, config(layoutRev(), {
      [`GET /admin/form-layouts/${LAY}/fields`]: () => page([]), // the other list knows none of them
      [`POST ${path}`]: () => ok({ revision_id: LREV, problems: [], fields: [
        drawn(entry("status", 1), "وضعیت ساختگی", { options: status }),
        drawn(entry("syn_ro", 2, { access: "READ_ONLY" }), "وضعیت بسته", { options: status }),
        drawn(entry("syn_yes", 3), "بله یا خیر ساختگی", { datatype: "BOOLEAN" }),
        drawn(entry("syn_text", 4), "متن ساختگی"),
      ] }),
    }));
    open("#/parameters");
    const box = await screen.findByLabelText("وضعیت ساختگی");
    expect(within(box).getAllByRole("option").map((o) => o.textContent)).toEqual(["انتخاب کنید…", "پیش‌نویس", "تأییدشده"]);
    expect(screen.getByLabelText("وضعیت بسته")).toBeDisabled();
    expect(within(screen.getByLabelText("بله یا خیر ساختگی")).getAllByRole("option")).toHaveLength(3);
    expect(screen.getByLabelText("متن ساختگی").tagName).toBe("INPUT");
    await userEvent.selectOptions(box, "تأییدشده");
    await userEvent.click(screen.getByTestId("preview-run"));
    await waitFor(() => { expect(calls.filter((c) => c.path === path).at(-1)?.body).toEqual({ values: [{ field_key: "status", value: "CONFIRMED" }] }); });
  });

  it("without the layout permission: the reason, no request, and the parameter list still works", async () => {
    const calls = stub(["platform.config.parameter.read"], { "GET /admin/parameters": () => page([]) });
    open("#/parameters");
    expect(await screen.findByTestId("layout-forbidden")).toHaveTextContent("DEC-134");
    expect(screen.getByTestId("field-new-disabled")).toBeDisabled();
    expect(await screen.findByText("پارامتری تعریف نشده است.")).toBeInTheDocument();
    expect(calls.some((c) => /form-layouts|dynamic-fields/.test(c.path))).toBe(false);
  });
});

const ASK = ["ai.assistant.use", "ai.proposal.create"];
const ADMIN = ["ai.gateway.read", "ai.gateway.enable", "ai.gateway.disable", "ai.tool_policy.read", "ai.tool_policy.revoke", "ai.usage.read", "ai.budget.set"];
const question = (over: Record<string, unknown> = {}) => ({ request_id: ASKED, conversation_id: TALK, question: "پرسش ساختگی", outbound_question: "پرسش ساختگی درباره CUSTOMER_1", references: [], flagged_items: [], state: "NEEDS_CONFIRMATION", answer_text: null, answer_withheld: false, sources: [], refusal_reason: null, created_at: NOW, finished_at: null, error_code: null, row_version: 4, ...over });
const LIMITS = { questions_per_hour: { max: 31, used: 7 }, open_questions: { max: 4, used: 2 }, sends: { max: 11, per_seconds: 60 }, max_question_chars: 4001, max_answer_chars: 20001, max_note_chars: 4002, max_rows_per_read: 51, max_steps: 8, question_timeout_seconds: 181, queue_timeout_seconds: 960, text_retention_days: 45, budget_state: null };
function assistant(state: string, rows: unknown[] = [], more: Record<string, Route> = {}): Record<string, Route> {
  const stopped_by = state === "SUSPENDED" ? "COST_REPORT" : null;
  const blockers = state === "OFF" ? ["DEC-140"] : [];
  return {
    "GET /ai/tools": () => ok({ state, stopped_by, blockers, items: [{ tool_key: "order_lookup", label_fa: "مشاهده سفارش", effect: "READ", available: true, unavailable_reason: null }] }),
    "GET /ai/limits": () => ok({ ...LIMITS, state, stopped_by, blockers }),
    "GET /ai/conversations": () => page([{ conversation_id: TALK, title: "گفتگوی ساختگی", status: "ACTIVE", created_at: NOW, row_version: 1 }]),
    [`GET /ai/conversations/${TALK}/requests`]: () => page(rows),
    [`GET /ai/requests/${ASKED}/trace`]: () => ok({ request_id: ASKED, provider_key: "syn_provider", model_ref: "syn", policy_version: "syn-1", refusal_reason: null, tool_calls: [{ call_no: 1, tool_key: "order_lookup", outcome: "RETURNED", permission_checked: "commercial.order.read", record_count: 1, fields_sent: ["order_no"], pseudonym_count: 1, fields_withheld: 2, started_at: NOW, duration_ms: 5 }] }),
    "GET /ai/action-proposals": () => page([]),
    "GET /admin/ai/gateway": () => ok({ state, provider_kind: "NONE", provider_key: null, provider_health: "UNKNOWN", blockers, budget_state: "NOT_SET", stopped_by, text_retention_days: null, row_version: 5 }),
    "GET /admin/ai/budget": () => ok({ period: null, month_calendar: null, ceiling_amount: null, currency: null, input_price: null, output_price: null, tariff_unit_tokens: null, spent_amount: null, reserved_amount: null, state: "NOT_SET", set_at: null, row_version: 0 }),
    "GET /admin/ai/usage": () => page([]),
    "GET /admin/ai/tools": () => ok({ items: [] }),
    "GET /admin/ai/tool-permissions": () => page([{ tool_permission_id: LREV, tool_key: "order_lookup", role_code: "syn_role", max_security_class: "S1", status: "ACTIVE", proposed_by: OTHER, decided_by: ME, reason: "ساختگی", row_version: 2 }]),
    ...more,
  };
}

describe("page 45: assistant", () => {
  it("OFF: says it waits for DEC-140, offers no question and shows no sample", async () => {
    const calls = stub(ASK, assistant("OFF"));
    open("#/assistant");
    const st = await screen.findByTestId("assistant-state");
    await waitFor(() => { expect(screen.getByTestId("assistant-state")).toHaveTextContent("خاموش است"); });
    expect(screen.getByTestId("assistant-state")).toHaveTextContent("DEC-140");
    expect(st).toBeDefined();
    expect(screen.queryByTestId("ai-question")).not.toBeInTheDocument();
    expect(screen.getByTestId("ask-disabled")).toBeDisabled();
    expect(screen.queryByTestId("question")).not.toBeInTheDocument();
    expect(screen.getByTestId("no-sources")).toHaveTextContent("پاسخی نیست که ردیابی شود");
    expect(screen.getByTestId("data-policy")).toHaveTextContent("هرگز، حتی اگر در پرسش نوشته شود");
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });

  it("the limits are those of the server, with what the person used; OFF is said, and cost is not shown to him", async () => {
    stub(ASK, assistant("OFF"));
    open("#/assistant");
    expect(await screen.findByTestId("limits-state")).toHaveTextContent("دستیار خاموش است و پرسشی نمی‌پذیرد");
    const row = (k: string) => screen.getByTestId(`limit-${k}`);
    for (const [k, max, more] of [["hour", "۳۱ پرسش", "۶۰ دقیقه گذشته: ۷"], ["open", "۴ پرسش", "شما: ۲"], ["sends", "۱۱ بار در ۱ دقیقه", ""], ["question", "۴۰۰۱", ""], ["answer", "۲۰۰۰۱", ""], ["note", "۴۰۰۲", ""], ["rows", "۵۱", "هر فهرست جدا"], ["steps", "۸ گام", ""], ["run", "۱۸۱ ثانیه", ""], ["queue", "۱۶ دقیقه", ""], ["retention", "۴۵ روز", ""]] as const) {
      expect(row(k)).toHaveTextContent(max);
      if (more) expect(row(k)).toHaveTextContent(more);
    }
    expect(screen.getByTestId("limits-budget")).toHaveTextContent("وضعیت آن با مجوزهای شما نشان داده نمی‌شود");
    expect(screen.getByTestId("limits-budget")).not.toHaveTextContent(/تعیین نشده|زیر سقف|پر شده/);
  });

  it("limits: ON and stopped are told apart, the ceiling only as the server gives it, no note limit without the right", async () => {
    for (const [state, text] of [["ON", "اکنون اجرا می‌شود"], ["SUSPENDED", "متوقف شده است"]] as const) {
      stub(["ai.assistant.use"], assistant(state, [], { "GET /ai/limits": () => ok({ ...LIMITS, state, stopped_by: null, blockers: [], budget_state: "REACHED" }) }));
      const one = open("#/assistant");
      expect(await screen.findByTestId("limits-state")).toHaveTextContent(text);
      expect(screen.getByTestId("limits-budget")).toHaveTextContent("سقف پر شده");
      expect(screen.queryByTestId("limit-note")).not.toBeInTheDocument();
      one.unmount();
    }
  });

  it("without a permission of the assistant the state is unknown to him, on or off: no claim and no request (REV-1183)", async () => {
    for (const state of ["ON", "OFF"]) {
      const calls = stub([], assistant(state));
      const one = open("#/assistant");
      expect(await screen.findByTestId("assistant-state")).toHaveTextContent("وضعیت دستیار برای شما دیده نمی‌شود");
      expect(screen.getByTestId("kpi-gateway")).toHaveTextContent("مجوز دیدن ندارید");
      expect(screen.queryByTestId("limits-panel")).not.toBeInTheDocument();
      expect(screen.getByTestId("page-assistant")).not.toHaveTextContent(/دستیار (هوشمند )?خاموش است|DEC-140/);
      expect(screen.getByTestId("ask-disabled")).toBeDisabled();
      expect(calls.some((c) => c.path.includes("/ai/"))).toBe(false);
      one.unmount();
    }
  });

  it("OFF without an open decision does not name DEC-140 as the reason", async () => {
    stub(ASK, assistant("OFF", [], { "GET /ai/tools": () => ok({ state: "OFF", stopped_by: null, blockers: [], items: [] }) }));
    open("#/assistant");
    await waitFor(() => { expect(screen.getByTestId("assistant-state")).toHaveTextContent("فقط مالک آن را روشن می‌کند"); });
    expect(screen.getByTestId("page-assistant")).not.toHaveTextContent("DEC-140");
  });

  it("a state that could not be read stays unknown and blocks the question", async () => {
    stub(ASK, assistant("ON", [], { "GET /ai/tools": () => prob("INTERNAL_ERROR", 500) }));
    open("#/assistant");
    await waitFor(() => { expect(screen.getByTestId("assistant-state")).toHaveTextContent("وضعیت دستیار دریافت نشد"); }, { timeout: 10_000 });
    expect(screen.getByTestId("ask-disabled")).toBeDisabled();
  }, 15_000);

  it("ON: a new conversation has a title without the question; the exact outbound text is confirmed with If-Match", async () => {
    let rows: unknown[] = [];
    const calls = stub(ASK, {
      ...assistant("ON"),
      [`GET /ai/conversations/${TALK}/requests`]: () => page(rows),
      "POST /ai/conversations": () => ok({ conversation_id: TALK, status: "ACTIVE", row_version: 1 }, 201),
      [`POST /ai/conversations/${TALK}/requests`]: () => { rows = [question({ flagged_items: [{ kind: "WORD", text: "آلفا" }] })]; return ok({ request_id: ASKED, state: "NEEDS_CONFIRMATION", row_version: 4 }, 201); },
      [`POST /ai/requests/${ASKED}/confirm-send`]: () => { rows = [question({ state: "QUEUED", row_version: 5 })]; return ok({ request_id: ASKED, state: "QUEUED", row_version: 5 }); },
    });
    open("#/assistant");
    fireEvent.change(await screen.findByTestId("ai-question"), { target: { value: "پرسش ساختگی" } });
    await userEvent.click(screen.getByTestId("ask"));
    expect(await screen.findByTestId("outbound-text")).toHaveTextContent("CUSTOMER_1");
    expect(screen.getByTestId("flagged")).toHaveTextContent("آلفا");
    const title = calls.find((c) => c.method === "POST" && c.path === "/ai/conversations")?.body as { title: string };
    expect(title.title).toMatch(/^پرسش روز \d{4}\/\d\d\/\d\d ساعت \d\d:\d\d$/);
    expect(calls.some((c) => c.path.endsWith("/confirm-send"))).toBe(false); // never by itself
    await userEvent.click(screen.getByTestId("question-confirm"));
    await waitFor(() => { expect(calls.find((c) => c.path.endsWith("/confirm-send"))?.headers.get("If-Match")).toBe('"4"'); });
    expect(await screen.findByTestId("question-state")).toBeInTheDocument();
  });

  it("a waiting question tells why it waits; one without a reason does not (REV-1245)", async () => {
    let code: string | null = "AI_KEY_STORE_UNUSABLE";
    const list: Record<string, Route> = { [`GET /ai/conversations/${TALK}/requests`]: () => page([question({ state: "QUEUED", question: null, outbound_question: null, error_code: code })]) };
    stub(ASK, assistant("ON", [], list));
    const first = open(`#/assistant/${TALK}`);
    expect(await screen.findByTestId("question-waits")).toHaveTextContent("فایل کلید متن آن خراب است");
    expect(screen.getByTestId("question-text")).toHaveTextContent("کلید آن باز نمی‌شود");
    first.unmount();
    code = null;
    open(`#/assistant/${TALK}`);
    await screen.findByTestId("question-text");
    expect(screen.queryByTestId("question-waits")).not.toBeInTheDocument();
  });

  it("an answer comes with its sources and trace; a withheld one shows neither text nor source", async () => {
    const source = { source_no: 1, tool_key: "order_lookup", entity_type: "commercial.order", entity_id: LAY, revision: "3", as_of: NOW, stale: true };
    stub(ASK, assistant("ON", [question({ state: "ANSWERED", answer_text: "پاسخ ساختگی [1]", sources: [source] })]));
    const one = open(`#/assistant/${TALK}`);
    expect(await screen.findByTestId("answer-text")).toHaveTextContent("پاسخ ساختگی");
    expect(screen.getByTestId("source-row")).toHaveTextContent("نیازمند تازه‌سازی");
    expect(await screen.findByTestId("trace-calls")).toHaveTextContent("۱ نام با نشانه جایگزین شد");
    expect(screen.getByTestId("kpi-sourced")).toHaveTextContent("۱ از ۱");
    one.unmount();
    stub(ASK, assistant("ON", [question({ state: "ANSWERED", answer_withheld: true })]));
    open(`#/assistant/${TALK}`);
    expect(await screen.findByTestId("answer")).toHaveTextContent("مجوز دیدن داده این پاسخ را دیگر ندارید");
    expect(screen.queryByTestId("answer-text")).not.toBeInTheDocument();
  });

  it("a note is a text with a page chosen from the pages he may open; nothing waits for DEC-138 any more", async () => {
    const path = `/ai/requests/${ASKED}/action-proposals`;
    const calls = stub([...ASK, "commercial.order.read"], assistant("ON", [question({ state: "ANSWERED", answer_text: "پاسخ ساختگی" })], { [`POST ${path}`]: () => ok({ proposal_id: LREV, status: "OPEN", row_version: 1 }, 201) }));
    open(`#/assistant/${TALK}`);
    await userEvent.click(await screen.findByTestId("note-new"));
    const dialog = screen.getByTestId("note-dialog");
    expect(dialog).not.toHaveTextContent("منتظر تصمیم");
    expect(dialog).not.toHaveTextContent(/نامشخص|جایگزین/); // the filter of the questions is not for a note
    expect(dialog).toHaveTextContent("همان‌طور که می‌نویسید نگه داشته می‌شود و از شرکت بیرون نمی‌رود");
    const pages = within(dialog).getByTestId("note-page");
    expect(within(pages).getAllByRole("option").map((o) => o.getAttribute("value"))).toEqual(["", "29"]);
    await userEvent.type(within(dialog).getByTestId("note-text"), "یادداشت{enter}خط دوم");
    await userEvent.selectOptions(pages, "29");
    await userEvent.click(within(dialog).getByTestId("note-submit"));
    await waitFor(() => { expect(calls.find((c) => c.path === path)?.body).toEqual({ text: "یادداشت\nخط دوم", target_page: 29 }); });
    await waitFor(() => { expect(screen.queryByTestId("note-dialog")).not.toBeInTheDocument(); });
  });

  it("the link of a note goes to our own page; no link without the right, and never the address of an answer", async () => {
    const note = (over: Record<string, unknown>) => ({ proposal_id: LREV, request_id: ASKED, text: "یادداشت https://example.org/x", target_page: 29, target_link: { page: 29, label_fa: "ثبت سفارش و کدگذاری", path: "/orders" }, status: "OPEN", executable: false, created_at: NOW, row_version: 1, ...over });
    const rows = [note({}), note({ proposal_id: LAY, target_page: 46, target_link: null }), note({ proposal_id: ASKED, target_page: 29, target_link: { page: 29, label_fa: "x", path: "//example.org" } }), note({ proposal_id: TALK, target_page: null, target_link: null })];
    stub(ASK, assistant("ON", [], { "GET /ai/action-proposals": () => page(rows) }));
    open("#/assistant");
    const panel = await screen.findByTestId("notes-panel");
    const links = await within(panel).findAllByRole("link");
    expect(links.map((l) => l.getAttribute("href"))).toEqual(["#/orders", "#/orders"]);
    expect(within(panel).getByTestId("note-no-link")).toHaveTextContent("صفحه ۴۶ برای شما باز نیست");
    expect(within(panel).getAllByTestId("note")).toHaveLength(4);
  });

  it("a daily ceiling carries no calendar of months", async () => {
    const calls = stub(ADMIN, assistant("OFF", [], { "PATCH /admin/ai/budget": () => ok({ period: "DAY", month_calendar: null, ceiling_amount: "5", currency: "XTS", input_price: "1", output_price: "2", tariff_unit_tokens: 1000, spent_amount: "0", reserved_amount: "0", state: "OK", set_at: NOW, row_version: 1 }) }), "owner_admin");
    open("#/assistant");
    await userEvent.click(await screen.findByTestId("budget-edit"));
    expect(screen.getByLabelText("تقویم ماه")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("دوره"), "DAY");
    expect(screen.queryByLabelText("تقویم ماه")).not.toBeInTheDocument();
    for (const [k, v] of [["ceiling", "5"], ["currency", "XTS"], ["input", "1"], ["output", "2"], ["unit", "1000"]] as const) await userEvent.type(screen.getByTestId(`budget-${k}`), v);
    await userEvent.type(screen.getByTestId("rule-reason"), "سقف ساختگی");
    await userEvent.click(screen.getByTestId("budget-submit"));
    await waitFor(() => { expect(calls.find((c) => c.method === "PATCH")?.body).toMatchObject({ period: "DAY", month_calendar: null, ceiling_amount: "5" }); });
  });

  it("the owner rejects a proposed tool; who proposed it cannot", async () => {
    const row = (proposed_by: string) => ({ tool_permission_id: LREV, tool_key: "order_lookup", role_code: "syn_role", max_security_class: "S1", status: "PROPOSED", proposed_by, decided_by: null, reason: "ساختگی", row_version: 2 });
    const path = `/admin/ai/tool-permissions/${LREV}/reject`;
    const rights = [...ADMIN, "ai.tool_policy.approve"];
    const calls = stub(rights, assistant("OFF", [], { "GET /admin/ai/tool-permissions": () => page([row(OTHER)]), [`POST ${path}`]: () => ok({ ...row(OTHER), status: "REJECTED", decided_by: ME }) }), "owner_admin");
    const one = open("#/assistant");
    await userEvent.click(await screen.findByTestId("tool-reject"));
    await userEvent.type(screen.getByTestId("reason-input"), "رد ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    await waitFor(() => { expect(calls.find((c) => c.path === path)?.body).toEqual({ reason: "رد ساختگی" }); });
    one.unmount();
    stub(rights, assistant("OFF", [], { "GET /admin/ai/tool-permissions": () => page([row(ME)]) }), "owner_admin");
    open("#/assistant");
    expect(await screen.findByTestId("tool-reject-disabled")).toBeDisabled();
  });

  it("cost stop: the reason for everybody; only the owner can start again or take a tool away", async () => {
    stub([...ASK, ...ADMIN], assistant("SUSPENDED"), "it_ops");
    const it = open("#/assistant");
    await waitFor(() => { expect(screen.getByTestId("assistant-state")).toHaveTextContent("سامانه خودش آن را متوقف کرد"); });
    expect(await screen.findByTestId("stop-reason")).toHaveTextContent("توقف خودکار");
    for (const id of ["gateway-enable-disabled", "gateway-disable-disabled", "budget-edit-disabled", "tool-revoke-disabled"]) expect(await screen.findByTestId(id)).toHaveAttribute("title", expect.stringContaining("فقط مالک"));
    it.unmount();
    stub(ADMIN, assistant("SUSPENDED"), "owner_admin");
    open("#/assistant");
    expect(await screen.findByTestId("gateway-enable")).toBeEnabled();
    expect(await screen.findByTestId("tool-revoke")).toBeEnabled();
    await userEvent.click(await screen.findByTestId("budget-edit"));
    for (const id of ["budget-ceiling", "budget-currency", "budget-input", "budget-output", "budget-unit"]) expect(screen.getByTestId(id)).toHaveValue(""); // nothing suggested
  });
});
