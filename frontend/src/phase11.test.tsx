// PHASE_11 / 11.5: pages 47 (rules) and 36 (system health). fetch is stubbed at the HTTP boundary only; every
// value is SYNTHETIC (invented rules, numbers and the invented decision DEC-999).
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { AI_ERROR, HEALTH_REASON } from "./lib/labels11";
import { rowsInView } from "./lib/rowsInView";
import { emptyLiteral, expressionText, isComplete, withOp } from "./lib/ruleExpression";
import { LATER, ME, NOW, ok, open, OTHER, page, prob, stub, threePages, type Route } from "./test/phase11Stub";

const RULE = "b1000000-0000-4000-8000-000000000001";
const MODULE = "b1000000-0000-4000-8000-000000000002";
const REV = "c1000000-0000-4000-8000-000000000001";
const OLD = "c1000000-0000-4000-8000-000000000002";

const rule = (over: Record<string, unknown> = {}) => ({ rule_id: RULE, rule_key: "syn_rule_one", group: "PLANNING", label_fa: "قاعده ساختگی یک", owner_module: "platform", decision_id: "DEC-999", origin: "REGISTRY", owner_reference: null, current_revision_id: null, in_review_count: 0, row_version: 4, ...over });
const moduleRule = rule({ rule_id: MODULE, rule_key: "syn_module_rule", label_fa: "قاعده ماژول ساختگی", owner_module: "planning", origin: "MODULE", decision_id: null, in_review_count: null });
const revision = (over: Record<string, unknown> = {}) => ({
  revision_id: REV, rule_id: RULE, revision_no: 2, status: "DRAFT", scope: { level: "FACTORY", entity_id: null }, inputs: [{ key: "syn_input", value_type: "DECIMAL", uom: null }],
  expression: { op: "ADD", args: [{ op: "VARIABLE", variable: "syn_input" }, { op: "LITERAL", literal: "1" }] }, result_type: "DECIMAL", result_uom: null, effective_from: LATER, reason: "دلیل ساختگی",
  created_by: OTHER, author_ids: [OTHER], approved_by: null, published_by: null, restored_from_revision_id: null, golden_case_count: 2, golden_passed: false, row_version: 7, ...over,
});
const CASES = [
  { case_no: 1, inputs: { syn_input: "1" }, expected: "2", source_ref: "نمونه ساختگی", passed: true },
  { case_no: 2, inputs: { syn_input: "1" }, expected: "5", source_ref: "نمونه ساختگی", passed: false },
];
function dossier(rev: Record<string, unknown>, more: Record<string, Route> = {}, theRule = rule()): Record<string, Route> {
  const id = String(rev.revision_id);
  return {
    "GET /admin/rules": () => page([theRule, moduleRule]),
    [`GET /admin/rules/${RULE}/revisions`]: () => page([rev]),
    [`GET /admin/rules/${RULE}/revisions/${id}/golden-cases`]: () => page(CASES),
    [`GET /admin/rules/${RULE}/revisions/${id}/diff`]: () => ok({ revision_id: id, base_revision_id: null, changes: [] }),
    [`GET /admin/rules/${RULE}/revisions/${id}/simulations`]: () => page([]),
    ...more,
  };
}
const RULE_ALL = ["platform.rule.read", "platform.rule.draft", "platform.rule.approve", "platform.rule.publish", "platform.rule.simulate"];

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn(); // jsdom has no layout
  document.cookie = "csrftoken=syn-csrf-token; path=/";
});

describe("page 47: rules and master data", () => {
  it("lists registry and module rules; a family without a rule is empty and shows no sample value", async () => {
    stub(RULE_ALL, dossier(revision({ status: "PUBLISHED", revision_no: 3 }), {}, rule({ current_revision_id: REV })));
    open("#/rules");
    const rows = await screen.findAllByTestId("rule-row");
    expect(rows).toHaveLength(2);
    await waitFor(() => { expect(rows[0]).toHaveTextContent("syn_input + 1"); });
    expect(rows[0]).toHaveTextContent("نسخه ۳");
    expect(rows[1]).toHaveTextContent("در ماژول برنامه‌ریزی");
    await userEvent.click(within(screen.getByTestId("rule-groups")).getByText("کیفیت"));
    expect(screen.getByTestId("rules-table")).toHaveTextContent("در این خانواده هنوز قاعده تصویب‌شده‌ای ثبت نشده است.");
    expect(screen.queryAllByTestId("rule-row")).toHaveLength(0);
  });

  it("a rule of another module is read-only: owner, no revision action, no revision request", async () => {
    const calls = stub(RULE_ALL, dossier(revision()));
    open(`#/rules/${MODULE}`);
    expect(await screen.findByTestId("module-rule")).toHaveTextContent("DEC-133");
    expect(screen.queryByTestId("revision-new")).not.toBeInTheDocument();
    expect(calls.some((c) => c.path.includes(`${MODULE}/revisions`))).toBe(false);
  });

  it("golden cases are read back with the result of each; a failed one is shown as failed", async () => {
    stub(RULE_ALL, dossier(revision()));
    open(`#/rules/${RULE}`);
    expect(await screen.findByTestId("case-1")).toHaveTextContent("درست");
    expect(screen.getByTestId("case-2")).toHaveTextContent("نادرست");
    expect(screen.getByTestId("case-2")).toHaveTextContent("syn_input = 1");
  });

  it("the author cannot approve his own revision; a second person sends reason, If-Match and a key", async () => {
    stub(RULE_ALL, dossier(revision({ status: "IN_REVIEW", created_by: ME, author_ids: [ME] })));
    const mine = open(`#/rules/${RULE}`);
    expect(await screen.findByTestId("revision-approve-disabled")).toBeDisabled();
    expect(screen.getByTestId("author-note")).toHaveTextContent("DEC-111");
    mine.unmount();
    const path = `/admin/rules/${RULE}/revisions/${REV}/approve`;
    const calls = stub(RULE_ALL, dossier(revision({ status: "IN_REVIEW" }), { [`POST ${path}`]: () => ok(revision({ status: "APPROVED" })) }));
    open(`#/rules/${RULE}`);
    await userEvent.click(await screen.findByTestId("revision-approve"));
    await userEvent.type(screen.getByTestId("reason-input"), "بررسی ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    await waitFor(() => { expect(calls.find((c) => c.path === path)).toBeDefined(); });
    const sent = calls.find((c) => c.path === path);
    expect(sent?.body).toEqual({ reason: "بررسی ساختگی" });
    expect(sent?.headers.get("If-Match")).toBe('"7"');
    expect(sent?.headers.get("Idempotency-Key")).toBeTruthy();
  });

  it("people of a version: the name with the short id where the server gives it, else the short id only, «شما» for the reader", async () => {
    const people = { status: "PUBLISHED", created_by: OTHER, approved_by: ME, published_by: OTHER };
    stub(RULE_ALL, dossier(revision(people)));
    const plain = open(`#/rules/${RULE}`);
    const short = (await screen.findByTestId("revision-people")).textContent;
    expect(short).toContain(" / شما / ");
    expect(screen.queryByTestId("requester-name")).not.toBeInTheDocument();
    plain.unmount();
    stub(RULE_ALL, dossier(revision({ ...people, created_by_name: "نویسنده ساختگی", approved_by_name: "خواننده ساختگی", published_by_name: "ناشر ساختگی" })));
    open(`#/rules/${RULE}`);
    const [author, reader, publisher] = (await screen.findByTestId("revision-people")).textContent.split(" / ");
    const [id] = short.split(" / ");
    expect([author, reader, publisher]).toEqual([`نویسنده ساختگی ${id ?? ""}`, "شما", `ناشر ساختگی ${id ?? ""}`]);
    expect(id?.length).toBeGreaterThan(3);
  });

  it("somebody who only edited the revision of another person is an author too (REV-1173)", async () => {
    stub(RULE_ALL, dossier(revision({ status: "IN_REVIEW", created_by: OTHER, author_ids: [OTHER, ME] })));
    open(`#/rules/${RULE}`);
    expect(await screen.findByTestId("revision-approve-disabled")).toBeDisabled();
    expect(screen.getByTestId("author-note")).toHaveTextContent("نفر دوم");
  });

  it("publication of a rule whose decision is not approved: waiting for the employer, not an error", async () => {
    const path = `/admin/rules/${RULE}/revisions/${REV}/publish`;
    const refusal = () => prob("RULE_NOT_APPROVED", 409, "DEC-999", "RULE_DECISION_NOT_APPROVED");
    stub(RULE_ALL, dossier(revision({ status: "APPROVED" }), { [`POST ${path}`]: refusal }));
    open(`#/rules/${RULE}`);
    await userEvent.click(await screen.findByTestId("revision-publish"));
    await userEvent.type(screen.getByTestId("reason-input"), "انتشار ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    const note = await screen.findByTestId("rule-blocked");
    expect(note).toHaveTextContent("منتظر تصمیم کارفرما");
    expect(note).toHaveTextContent("DEC-999");
    expect(note).toHaveAttribute("role", "status");
  });

  it("putting a version back asks for a second person (DEC-135)", async () => {
    const one = `/admin/rules/${RULE}/rollback`;
    const calls = stub(RULE_ALL, dossier(revision({ revision_id: OLD, status: "SUPERSEDED" }), { [`POST ${one}`]: () => ok(revision({ status: "IN_REVIEW", restored_from_revision_id: OLD }), 201) }));
    open(`#/rules/${RULE}`);
    const note = await screen.findByTestId("rollback-note");
    expect(note).toHaveTextContent("(DEC-135)");
    expect(note).not.toHaveTextContent("موقت");
    await userEvent.click(screen.getByTestId("revision-rollback"));
    expect(screen.getByTestId("decide-dialog")).toHaveTextContent("نفر دوم آن را تأیید و منتشر می‌کند");
    await userEvent.type(screen.getByTestId("reason-input"), "بازگشت ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    await waitFor(() => { expect(screen.queryByTestId("decide-dialog")).not.toBeInTheDocument(); });
    expect(calls.find((c) => c.path === one)?.body).toEqual({ target_revision_id: OLD, reason: "بازگشت ساختگی" });
  });

  it("who put a version back does not decide on it, the owner included", async () => {
    for (const status of ["IN_REVIEW", "APPROVED"] as const) {
      stub(RULE_ALL, dossier(revision({ status, author_ids: [ME], restored_from_revision_id: OLD })), "owner_admin");
      const page = open(`#/rules/${RULE}`);
      expect(await screen.findByTestId("author-note")).toHaveTextContent("مالک هم استثنا نیست");
      for (const b of status === "IN_REVIEW" ? ["revision-approve", "revision-reject"] : ["revision-publish"]) {
        expect(screen.getByTestId(`${b}-disabled`)).toHaveAttribute("title", expect.stringContaining("DEC-135"));
      }
      page.unmount();
    }
  });

  it("a new DRAFT is sent as structured content with text figures; it cannot be sent before it is complete", async () => {
    const base = `/admin/rules/${RULE}/revisions`;
    const calls = stub(RULE_ALL, dossier(revision(), { [`POST ${base}`]: () => ok(revision({ revision_no: 3 }), 201) }));
    open(`#/rules/${RULE}`);
    await userEvent.click(await screen.findByTestId("revision-new"));
    await userEvent.click(screen.getByTestId("input-add"));
    await userEvent.type(screen.getByTestId("input-key-0"), "syn_input");
    await userEvent.selectOptions(screen.getByTestId("expr-op-0"), "MULTIPLY");
    await userEvent.type(screen.getByTestId("expr-literal-0.0"), "2.5");
    await userEvent.selectOptions(screen.getByTestId("expr-op-0.1"), "VARIABLE");
    expect(screen.getByTestId("revision-submit")).toBeDisabled();
    await userEvent.selectOptions(screen.getByTestId("expr-variable-0.1"), "syn_input");
    expect(screen.getByTestId("expression-text")).toHaveTextContent("2.5 × syn_input");
    await userEvent.type(screen.getByTestId("rule-reason"), "پیش‌نویس ساختگی");
    expect(screen.getByTestId("revision-submit")).toBeDisabled(); // no effective date yet
    const date = screen.getByTestId("revision-date");
    await userEvent.type(date, "1410/01/01");
    await userEvent.tab();
    await userEvent.click(screen.getByTestId("revision-submit"));
    await waitFor(() => { expect(calls.some((c) => c.method === "POST" && c.path === base)).toBe(true); });
    expect(calls.find((c) => c.method === "POST" && c.path === base)?.body).toEqual({
      scope: { level: "FACTORY", entity_id: null },
      inputs: [{ key: "syn_input", value_type: "DECIMAL", uom: null }],
      expression: { op: "MULTIPLY", args: [{ op: "LITERAL", literal: "2.5" }, { op: "VARIABLE", variable: "syn_input" }] },
      result_type: "DECIMAL",
      result_uom: null,
      reason: "پیش‌نویس ساختگی",
      effective_from: "2031-03-20T20:30:00Z",
    });
  });

  it("the comparison shows a start time in the Jalali calendar of Tehran, everything else as it is", async () => {
    const id = REV;
    const changes = [{ path: "effective_from", before: null, after: LATER }, { path: "result_uom", before: "m2", after: LATER }];
    stub(RULE_ALL, dossier(revision(), { [`GET /admin/rules/${RULE}/revisions/${id}/diff`]: () => ok({ revision_id: id, base_revision_id: OLD, changes }) }));
    open(`#/rules/${RULE}`);
    const [date, other] = await waitFor(() => {
      const rows = screen.getByTestId("revision-diff").querySelectorAll("tbody tr");
      expect(rows).toHaveLength(2);
      return [...rows];
    });
    expect(date).toHaveTextContent("۱۳ دی ۱۴۰۸ ساعت ۰۰:۰۰"); // 2030-01-01T20:30Z is midnight in Tehran
    expect(date).not.toHaveTextContent("2030-01-01");
    expect(date).toHaveTextContent("—");
    expect(other).toHaveTextContent(LATER); // text of another field that looks like a time
  });

  it("says the order of the scopes, without calling it temporary, where a scope is chosen or read (DEC-144)", async () => {
    const SIM = "c2000000-0000-4000-8000-000000000002";
    const impacts = [{ domain: "ORDERS", availability: "COMPUTED", unavailable_reason: null, affected_count: 2 }];
    const sim = { simulation_id: SIM, revision_id: REV, state: "SUCCEEDED", requested_at: LATER, golden_passed: true, impacts, error_code: null, row_version: 3 };
    stub(RULE_ALL, dossier(revision(), { [`GET /admin/rules/${RULE}/revisions/${REV}/simulations`]: () => page([sim]), [`GET /admin/rule-simulations/${SIM}`]: () => ok(sim) }));
    open(`#/rules/${RULE}`);
    const told = await screen.findByTestId("scope-order-note");
    await userEvent.click(screen.getByTestId("revision-edit"));
    for (const note of [told, screen.getByTestId("scope-order-hint")]) {
      expect(note).toHaveTextContent("استایل، محصول، خط، واحد، کارخانه");
      expect(note).not.toHaveTextContent("موقت"); // approved on 2026-12-27
      expect(note).toHaveTextContent("DEC-144");
    }
    expect(screen.getByTestId("scope-order-list")).toHaveTextContent("تقدم: استایل، محصول، خط، واحد، کارخانه");
    expect(screen.getByTestId("scope-order-list")).toHaveAttribute("title", told.textContent);
    const counted = await screen.findByTestId("simulation-scope");
    for (const part of ["نتیجه امروز", "از بین می‌رود", "تازه نتیجه می‌گیرد", "خط و واحد", "هنوز شروع نشده‌اند"]) expect(counted).toHaveTextContent(part);
  });

  it("the newest simulation is read back after a reload; an unread list is not «never simulated»", async () => {
    const SIM = "c2000000-0000-4000-8000-000000000001";
    const sim = { simulation_id: SIM, revision_id: REV, state: "SUCCEEDED", requested_at: LATER, golden_passed: true, impacts: [], error_code: null, row_version: 3 };
    const list = `GET /admin/rules/${RULE}/revisions/${REV}/simulations`;
    const calls = stub(RULE_ALL, dossier(revision(), { [list]: () => page([sim]), [`GET /admin/rule-simulations/${SIM}`]: () => ok(sim) }));
    const one = open(`#/rules/${RULE}`);
    expect(await screen.findByTestId("simulation-state")).toHaveTextContent("محاسبه شد");
    expect(screen.getByTestId("simulation-time")).toHaveTextContent("۱۳ دی ۱۴۰۸ ساعت ۰۰:۰۰");
    expect(calls.some((c) => c.method === "POST")).toBe(false);
    one.unmount();
    stub(RULE_ALL, dossier(revision(), { [list]: () => prob("PERMISSION_DENIED", 403) }));
    const two = open(`#/rules/${RULE}`);
    expect(await screen.findByTestId("simulation-unread")).toHaveTextContent("خوانده نشد");
    two.unmount();
    const none = stub(RULE_ALL.filter((x) => x !== "platform.rule.simulate"), dossier(revision()));
    open(`#/rules/${RULE}`);
    await screen.findByTestId("case-1");
    expect(none.some((c) => c.path.endsWith("/simulations"))).toBe(false);
    expect(screen.queryByTestId("simulation-unread")).not.toBeInTheDocument();
  });

  it("the second person rejects a rule with a reason; the author cannot", async () => {
    const path = `/admin/rules/${RULE}/revisions/${REV}/reject`;
    const calls = stub(RULE_ALL, dossier(revision({ status: "IN_REVIEW" }), { [`POST ${path}`]: () => ok(revision({ status: "REJECTED" })) }));
    const one = open(`#/rules/${RULE}`);
    await userEvent.click(await screen.findByTestId("revision-reject"));
    expect(screen.getByTestId("decide-dialog")).toHaveTextContent("نویسنده نسخه تازه می‌سازد");
    await userEvent.type(screen.getByTestId("reason-input"), "رد ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    await waitFor(() => { expect(screen.queryByTestId("decide-dialog")).not.toBeInTheDocument(); });
    const sent = calls.find((c) => c.path === path);
    expect(sent?.body).toEqual({ reason: "رد ساختگی" });
    expect(sent?.headers.get("If-Match")).toBe('"7"');
    one.unmount();
    stub(RULE_ALL, dossier(revision({ status: "IN_REVIEW", author_ids: [ME] })));
    open(`#/rules/${RULE}`);
    expect(await screen.findByTestId("revision-reject-disabled")).toBeDisabled();
  });

  it.each([
    ["UNIT", "scope-entity", "واحد ساختگی"],
    ["LINE", "scope-entity", "خط ساختگی"],
    ["PRODUCT", "scope-product", "محصول ساختگی"],
    ["STYLE", "scope-style", "استایل ساختگی"],
  ])("a rule for one %s names it; without the choice nothing is sent", async (level, field, name) => {
    const ID = "c3000000-0000-4000-8000-000000000001";
    const PRODUCT = "c3000000-0000-4000-8000-000000000002";
    const one = { row_version: 1, status: "ACTIVE" };
    const path = `/admin/rules/${RULE}/revisions/${REV}`;
    const calls = stub([...RULE_ALL, "platform.org.read", "resource.line.read", "identity.product.read"], dossier(revision(), {
      [`PATCH ${path}`]: () => ok(revision({ row_version: 8 })),
      "GET /org/units": () => page([{ ...one, unit_id: ID, code: "syn", name_fa: "واحد ساختگی", unit_type: "DEPARTMENT" }]),
      "GET /resources/lines": () => page([{ ...one, line_id: ID, code: "syn", title_fa: "خط ساختگی" }]),
      "GET /identity/products": () => page([{ ...one, product_id: level === "STYLE" ? PRODUCT : ID, product_class_id: ID, product_no: "001", name_fa: "محصول ساختگی" }]),
      [`GET /identity/products/${PRODUCT}/styles`]: () => page([{ ...one, style_id: ID, product_id: PRODUCT, category_id: ID, style_no: "01", name_fa: "استایل ساختگی" }]),
    }));
    open(`#/rules/${RULE}`);
    await userEvent.click(await screen.findByTestId("revision-edit"));
    await userEvent.type(screen.getByTestId("rule-reason"), "دامنه ساختگی");
    expect(screen.getByTestId("revision-submit")).toBeEnabled();
    await userEvent.selectOptions(screen.getByTestId("scope-level"), level);
    expect(screen.getByTestId("revision-submit")).toBeDisabled();
    if (level === "STYLE") {
      expect(screen.getByTestId("scope-style")).toBeDisabled(); // the product comes first
      await screen.findByRole("option", { name: "محصول ساختگی" });
      await userEvent.selectOptions(screen.getByTestId("scope-style-product"), PRODUCT);
    }
    await screen.findByRole("option", { name });
    await userEvent.selectOptions(screen.getByTestId(field), ID);
    await userEvent.click(screen.getByTestId("revision-submit"));
    await waitFor(() => { expect(calls.some((c) => c.method === "PATCH")).toBe(true); });
    expect(calls.find((c) => c.method === "PATCH")?.body).toMatchObject({ scope: { level, entity_id: ID } });
  });

  it("without the permission the page says so and asks nothing; read-only people see disabled actions", async () => {
    const calls = stub(["platform.document.read"], {});
    const denied = open("#/rules");
    expect(await screen.findByTestId("page-rules")).toHaveTextContent("DEC-134");
    expect(calls.some((c) => c.path.startsWith("/admin/rules"))).toBe(false);
    denied.unmount();
    stub(["platform.rule.read"], dossier(revision()));
    open("#/rules");
    expect(await screen.findByTestId("rule-new-disabled")).toBeDisabled();
  });

  it("a failed list is an error state, not an empty list", async () => {
    stub(["platform.rule.read"], { "GET /admin/rules": () => prob("INTERNAL_ERROR", 500) });
    open("#/rules");
    expect(await screen.findByTestId("state-error", {}, { timeout: 8000 })).toHaveTextContent("فهرست قوانین دریافت نشد");
    expect(screen.getByTestId("kpi-published")).toHaveTextContent("—");
  }, 15_000);
});

describe("page 47: older versions", () => {
  it("reads them after a click only, keeps the ones read, repeats a failed page and lets one be picked", async () => {
    const no = (n: number) => `c1000000-0000-4000-8000-00000000001${String(n)}`;
    const revs = [3, 2, 1].map((n) => revision({ revision_id: no(n), revision_no: n, status: n === 3 ? "PUBLISHED" : "SUPERSEDED" }));
    const base = `/admin/rules/${RULE}/revisions`;
    const extra = Object.fromEntries(revs.flatMap((r) => Object.entries(dossier(r)).filter(([k]) => k.includes(`${base}/`))));
    let down = false;
    const calls = stub(RULE_ALL, { ...dossier(revs[0] ?? {}), ...extra, [`GET ${base}`]: threePages(revs, () => down) });
    open(`#/rules/${RULE}`);
    expect(await screen.findByTestId("older-rows")).toHaveTextContent("فقط ۱ نسخه تازه‌تر");
    const reads = () => calls.filter((c) => c.path === base).length;
    const before = reads();
    down = true;
    await userEvent.click(screen.getByTestId("older-load"));
    await waitFor(() => { expect(screen.getByTestId("older-rows")).toHaveTextContent("دریافت نشد"); }, { timeout: 15_000 });
    expect(screen.getByTestId("revision-3")).toBeInTheDocument();
    down = false;
    const failed = reads();
    expect(failed).toBeGreaterThan(before);
    await userEvent.click(screen.getByTestId("older-load"));
    expect(await screen.findByTestId("revision-2")).toBeInTheDocument();
    expect(screen.getByTestId("older-rows")).toHaveTextContent("فقط ۲ نسخه تازه‌تر");
    await userEvent.click(screen.getByTestId("older-load"));
    const last = await screen.findByTestId("revision-1");
    expect(screen.queryByTestId("older-rows")).not.toBeInTheDocument();
    expect(within(screen.getByTestId("revisions-table")).getAllByRole("row")).toHaveLength(4);
    await userEvent.click(within(last).getByRole("button"));
    expect(last).toHaveAttribute("aria-selected", "true");
    expect(reads()).toBe(failed + 2);
  }, 30_000);
});

describe("page 36: health and jobs (11.5)", () => {
  it("«حفاظت‌شده» says when it is cut, and «بیشتر» asks for the largest page once", async () => {
    const sizes: (string | null)[] = [];
    stub(OPS, world({
      "GET /admin/job-definitions": () => page([{ job_type: "syn_job", name_fa: "پردازش ساختگی", cancellable: false, protected: true }]),
      "GET /admin/jobs": (q) => {
        if (!q.get("job_type")) return page([]);
        const size = q.get("page_size");
        sizes.push(size);
        const items = [{ job_id: JOB, job_type: "syn_job", state: "RUNNING", queued_at: NOW, started_at: NOW, finished_at: null, progress: null, error_code: null, row_version: 3 }];
        return ok({ items, page: { page_size: Number(size), next_cursor: "more" } });
      },
    }));
    open("#/ops");
    await userEvent.click(within(await screen.findByTestId("job-filter")).getByText("حفاظت‌شده"));
    expect(await screen.findByTestId("protected-cut")).toHaveTextContent("از هر نوع فقط ۲۵");
    await userEvent.click(screen.getByTestId("protected-more"));
    await waitFor(() => { expect(screen.getByTestId("protected-cut")).toHaveTextContent("از هر نوع فقط ۱۰۰"); });
    expect(screen.queryByTestId("protected-more")).not.toBeInTheDocument();
    expect(new Set(sizes)).toEqual(new Set(["25", "100"]));
  });

  it("has Persian words for the two reasons of the assistant's keys (11.7)", () => {
    for (const label of [HEALTH_REASON.AI_KEYS_OVERDUE, HEALTH_REASON.AI_KEY_STORE_UNUSABLE, AI_ERROR.AI_TEXT_KEY_MISSING, AI_ERROR.AI_KEY_STORE_UNUSABLE]) {
      expect(label).toMatch(/کلید/);
      expect(label).not.toMatch(/[A-Za-z_]/);
    }
  });

  const JOB = "d1000000-0000-4000-8000-000000000001";
  const EVENT = "e1000000-0000-4000-8000-000000000001";
  const OPS = ["platform.ops.health.read", "platform.ops.job.read", "platform.ops.job.cancel", "platform.ops.job.retry", "platform.ops.dead_letter.read", "platform.ops.dead_letter.replay", "platform.ops.dead_letter.discard"];
  const waiting = () => prob("RULE_NOT_APPROVED", 409, "DEC-139");
  const world = (more: Record<string, Route> = {}): Record<string, Route> => ({
    "GET /admin/health": () => ok({ checked_at: NOW, components: [{ name: "database", status: "up" }], outbox: { pending: 2, failed: 1, dead_letter: 1, oldest_pending_at: NOW }, jobs: { running: 1, queued: 0, failed_24h: 1, housekeeping_alerts: 2, housekeeping: [{ job_type: "syn_job", last_state: "FAILED", last_succeeded_at: null, last_failed_at: NOW, last_error_code: "SYN_FAILED", max_age_seconds: 93600, overdue: true, failing: true }] }, security: { failed_logins_24h: 4, locked_users: 0 } }),
    "GET /admin/health/subsystems": () => ok({ items: [
      { subsystem_key: "database", name_fa: "پایگاه داده", state: "UP", reason_codes: [], last_success_at: null, checked_at: NOW },
      { subsystem_key: "outbox", name_fa: "ارسال رویدادها", state: "DEGRADED", reason_codes: ["DEAD_LETTER_PRESENT"], last_success_at: null, checked_at: NOW },
      { subsystem_key: "ai_gateway", name_fa: "دستیار هوشمند", state: "UNKNOWN", reason_codes: ["AI_GATEWAY_OFF"], last_success_at: null, checked_at: NOW },
    ], checked_at: NOW }),
    "GET /admin/health/history": () => page([]),
    "GET /admin/queues": () => ok({ items: [{ queue_key: "event_outbox", name_fa: "صف رویدادها", waiting: 2, running: 0, failed: 1, dead_letter: 1, oldest_waiting_age_seconds: 125, verdict: "CRITICAL", reason_codes: ["DEAD_LETTER_PRESENT"], as_of: NOW }] }),
    "GET /admin/job-definitions": () => page([{ job_type: "syn_job", name_fa: "پردازش ساختگی", cancellable: true, protected: false }]),
    "GET /admin/jobs": () => page([{ job_id: JOB, job_type: "syn_job", state: "FAILED", queued_at: NOW, started_at: NOW, finished_at: NOW, progress: null, error_code: "SYN_FAILED", row_version: 3 }]),
    "GET /admin/dead-letters": () => page([{ event_id: EVENT, event_type: "platform.synthetic.created", aggregate_type: "platform.synthetic", aggregate_id: "syn-1", occurred_at: NOW, attempts: 3, last_error_class: "SYN", held_behind: 0, delivery_status: "DEAD_LETTER", row_version: 5 }]),
    ...more,
  });

  it("states are words from the server: no percentage; unknown stays unknown", async () => {
    stub(OPS, world());
    open("#/ops");
    expect(await screen.findByTestId("part-database")).toHaveTextContent("سالم");
    expect(screen.getByTestId("part-outbox")).toHaveTextContent("رویداد شکست‌خورده نهایی دارد");
    expect(screen.getByTestId("part-ai_gateway")).toHaveTextContent("نامعلوم");
    expect(screen.getByTestId("kpi-health")).toHaveTextContent("۱ از ۳");
    expect(screen.getByTestId("subsystems-panel").textContent).not.toMatch(/[%٪]/);
    expect(await screen.findByTestId("queue-event_outbox")).toHaveTextContent("۲ دقیقه");
    expect(screen.getByTestId("history-note")).toHaveTextContent("DEC-142");
    expect(await screen.findAllByTestId("event-row")).toHaveLength(2); // the failed run and the failed logins
  });

  it("the self-test tells a full, a partial and a failed measurement apart (REV-1171)", async () => {
    const down = new Set<string>();
    const routes = Object.fromEntries(Object.entries(world()).map(([k, r]) => [k, (q: URLSearchParams) => (down.has(k) || down.has("all") ? prob("UNAVAILABLE", 503) : r(q))]));
    stub(OPS, routes);
    open("#/ops");
    await screen.findByTestId("part-database");
    const test = async (text: string) => {
      await userEvent.click(await screen.findByTestId("self-test"));
      await waitFor(() => { expect(screen.getByTestId("self-test-status")).toHaveTextContent(text); }, { timeout: 15_000 });
    };
    await test("دوباره خوانده شد");
    down.add("GET /admin/queues");
    await test("اندازه‌گیری کامل نشد: ۱ از");
    expect(screen.queryByTestId("kpis-stale")).not.toBeInTheDocument();
    down.add("all");
    await test("اندازه‌گیری انجام نشد");
    expect(screen.getByTestId("kpis-stale")).toBeInTheDocument(); // the old figures stay and are marked
  }, 60_000);

  it("parts that need attention come first (REV-1172)", async () => {
    stub(OPS, world());
    open("#/ops");
    await screen.findByTestId("part-database");
    const order = [...screen.getByTestId("subsystems-panel").querySelectorAll("li[data-testid^=part-]")].map((x) => x.getAttribute("data-testid"));
    expect(order).toEqual(["part-outbox", "part-ai_gateway", "part-database"]);
  });

  it("force stop cannot be used on any run and says why (DEC-024)", async () => {
    stub(OPS, world());
    open("#/ops");
    const force = await screen.findByTestId("job-force-disabled");
    expect(force).toBeDisabled();
    expect(force).toHaveAttribute("title", expect.stringContaining("پایان امن"));
    const note = screen.getByTestId("force-note");
    for (const part of ["DEC-024", "نزدیک‌ترین نقطه امن", "شاید کمی طول بکشد"]) expect(note).toHaveTextContent(part);
    expect(screen.getByTestId("page-ops")).not.toHaveTextContent(/منتظر تصمیم کارفرما[^.]*DEC-024/); // decided, not waiting
  });

  it("says who repeats and who discards (DEC-139), without calling it temporary; if the server closes it again, that it waits", async () => {
    const calls = stub(OPS, world({ [`POST /admin/jobs/${JOB}/retry`]: waiting, [`POST /admin/dead-letters/${EVENT}/discard`]: waiting }));
    open("#/ops");
    const note = await screen.findByTestId("dead-note");
    for (const part of ["DEC-139", "مالک و IT", "فقط با مالک"]) expect(note).toHaveTextContent(part);
    expect(note).not.toHaveTextContent("موقت");
    await userEvent.click(await screen.findByTestId("job-retry"));
    expect(screen.getByTestId("job-retry-dialog")).toHaveTextContent("فقط مالک یا IT تکرار می‌کند (DEC-139)");
    expect(screen.getByTestId("job-retry-dialog")).not.toHaveTextContent("موقت");
    await userEvent.type(screen.getByTestId("reason-input"), "تکرار ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    expect(await screen.findByTestId("rule-blocked")).toHaveTextContent("DEC-139");
    await userEvent.keyboard("{Escape}");
    await userEvent.click(await screen.findByTestId("dead-discard"));
    await userEvent.type(screen.getByTestId("reason-input"), "کنار گذاشتن ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    expect(await screen.findByTestId("rule-blocked")).toHaveTextContent("این خطا نیست");
    expect(calls.find((c) => c.path.endsWith("/discard"))?.headers.get("If-Match")).toBe('"5"');
  });

  it("a repeated run is asked for once, with reason, version and key, and a second repeat says why not", async () => {
    let done = false;
    const run = { job_id: "d1000000-0000-4000-8000-000000000002", job_type: "syn_job", state: "QUEUED", queued_at: NOW, started_at: null, finished_at: null, progress: null, error_code: null, row_version: 1 };
    const refusal = () => prob("STATE_TRANSITION_NOT_ALLOWED", 409, undefined, "JOB_NOT_RETRYABLE");
    const calls = stub(OPS, world({ [`POST /admin/jobs/${JOB}/retry`]: () => { if (done) return refusal(); done = true; return ok(run); } }));
    open("#/ops");
    const ask = async () => {
      await userEvent.click(await screen.findByTestId("job-retry"));
      await userEvent.type(screen.getByTestId("reason-input"), "تکرار ساختگی");
      await userEvent.dblClick(screen.getByTestId("reason-submit"));
    };
    await ask();
    await waitFor(() => { expect(screen.queryByTestId("job-retry-dialog")).not.toBeInTheDocument(); });
    const sent = calls.filter((c) => c.path.endsWith("/retry"));
    expect(sent).toHaveLength(1);
    expect(sent[0]?.body).toEqual({ reason: "تکرار ساختگی" });
    expect(sent[0]?.headers.get("If-Match")).toBe('"3"');
    expect(sent[0]?.headers.get("Idempotency-Key")).toBeTruthy();
    await ask();
    expect(await screen.findByTestId("action-error")).toHaveTextContent("قبلاً تکرار شده است");
  });

  it("an event is set aside with a reason and is gone from the list", async () => {
    let gone = false;
    const calls = stub(OPS, world({
      [`POST /admin/dead-letters/${EVENT}/discard`]: () => { gone = true; return ok({ event_id: EVENT, event_type: "platform.synthetic.created", aggregate_type: "platform.synthetic", aggregate_id: "syn-1", occurred_at: NOW, attempts: 3, last_error_class: "SYN", held_behind: 0, delivery_status: "DISCARDED", row_version: 6 }); },
      "GET /admin/dead-letters": (q) => (gone ? page([]) : world()["GET /admin/dead-letters"]?.(q) ?? page([])),
    }));
    open("#/ops");
    await userEvent.click(await screen.findByTestId("dead-discard"));
    expect(screen.getByTestId("dead-letter-dialog")).toHaveTextContent("هرگز تحویل نمی‌شود");
    await userEvent.type(screen.getByTestId("reason-input"), "کنار گذاشتن ساختگی");
    await userEvent.click(screen.getByTestId("reason-submit"));
    await waitFor(() => { expect(screen.queryAllByTestId("dead-letter-row")).toHaveLength(0); });
    expect(calls.find((c) => c.path.endsWith("/discard"))?.body).toEqual({ reason: "کنار گذاشتن ساختگی" });
  });

  it("a part of the events that could not be read is announced; the list is never called complete", async () => {
    stub(OPS, world({ "GET /admin/health/history": () => prob("PERMISSION_DENIED", 403) }));
    open("#/ops");
    expect(await screen.findByTestId("events-partial")).toHaveTextContent("کامل نیست");
  });

  it("the viewing managers see the summary of today and no list of jobs, no button of a job (card 2027-01-02)", async () => {
    const calls = stub(["platform.ops.health.read"], world());
    open("#/ops");
    expect(await screen.findByTestId("part-database")).toHaveTextContent("سالم");
    expect(screen.getByTestId("kpi-health")).toHaveTextContent("۱ از ۳");
    for (const id of ["self-test", "self-test-disabled", "jobs-table", "job-retry", "job-retry-disabled", "job-cancel", "job-cancel-disabled", "dead-letter-row", "queue-event_outbox", "hk-syn_job"]) expect(screen.queryByTestId(id)).not.toBeInTheDocument();
    // REV-1294: of the housekeeping jobs only the number of alerts, even if a server sent the lines
    const block = screen.getByTestId("housekeeping-health");
    expect(within(block).getByTestId("housekeeping-alerts")).toHaveTextContent("۲ مورد نیازمند بررسی");
    expect(block).not.toHaveTextContent(/ساعت گذشته|syn_job|SYN_FAILED/);
    expect(within(block).queryByRole("list")).not.toBeInTheDocument();
    // REV-1296: for them it is decided, so nothing waits
    expect(screen.getByTestId("dead-forbidden")).toHaveTextContent(/^شما به این فهرست دسترسی ندارید\.$/);
    expect(calls.filter((c) => /jobs|job-definitions|queues|dead-letters/.test(c.path) || c.method !== "GET")).toEqual([]);
  });

  it("the summary of a server that sends no lines: the number of alerts; who reads jobs sees the lines (REV-1294)", async () => {
    const health = { checked_at: NOW, components: [], outbox: { pending: 0, failed: 0, dead_letter: 0, oldest_pending_at: null }, jobs: { running: 0, queued: 0, failed_24h: 0, housekeeping_alerts: 0 } };
    stub(["platform.ops.health.read"], world({ "GET /admin/health": () => ok(health) }));
    const view = open("#/ops");
    expect(await screen.findByTestId("housekeeping-alerts")).toHaveTextContent("همه به‌موقع");
    view.unmount();
    stub(OPS, world());
    open("#/ops");
    expect(await screen.findByTestId("hk-syn_job")).toHaveTextContent("ناموفق");
    expect(screen.getByTestId("housekeeping-health")).toHaveTextContent("۲۶ ساعت");
  });

  it("without the dead-letter permission: the reason and no request", async () => {
    const calls = stub(["platform.ops.health.read", "platform.ops.job.read"], world());
    open("#/ops");
    expect(await screen.findByTestId("dead-forbidden")).toHaveTextContent("DEC-134");
    expect(await screen.findByTestId("job-retry-disabled")).toBeDisabled();
    expect(calls.some((c) => c.path === "/admin/dead-letters")).toBe(false);
  });
});

describe("rows of a list with a height limit (REV-1172)", () => {
  const box = (heights: { client: number; scroll: number }, rows: number) => {
    const el = document.createElement("div");
    el.innerHTML = "<li></li>".repeat(rows);
    Object.defineProperty(el, "clientHeight", { value: heights.client });
    Object.defineProperty(el, "scrollHeight", { value: heights.scroll });
    const at = (top: number, bottom: number) => () => ({ top, bottom }) as DOMRect;
    el.getBoundingClientRect = at(0, heights.client);
    [...el.children].forEach((c, i) => { c.getBoundingClientRect = at(i * 40, i * 40 + 40); });
    return el;
  };
  it("counts only the rows that are fully in view, and says nothing when all are", () => {
    expect(rowsInView(box({ client: 100, scroll: 200 }, 5))).toEqual({ seen: 2, all: 5 });
    expect(rowsInView(box({ client: 200, scroll: 200 }, 5))).toBeNull();
  });
});

describe("rule formula helpers", () => {
  it("changing the operator keeps the arguments that still fit and fills the missing ones", () => {
    const sum = withOp({ op: "VARIABLE", variable: "a" }, "ADD");
    expect(sum).toEqual({ op: "ADD", args: [{ op: "VARIABLE", variable: "a" }, emptyLiteral()] });
    expect(withOp(sum, "NOT")).toEqual({ op: "NOT", args: [{ op: "VARIABLE", variable: "a" }] });
    expect(withOp(sum, "UNKNOWN")).toBe(sum);
  });
  it("readable text and completeness", () => {
    const e = { op: "IF", args: [{ op: "GT", args: [{ op: "VARIABLE", variable: "a" }, { op: "LITERAL", literal: "1", uom: "PIECE" }] }, { op: "LITERAL", literal: "x" }, { op: "VARIABLE", variable: "b" }] };
    expect(expressionText(e)).toBe("IF((a > 1 PIECE), x, b)");
    expect(isComplete(e, ["a"])).toBe(false);
    expect(isComplete(e, ["a", "b"])).toBe(true);
  });
});
