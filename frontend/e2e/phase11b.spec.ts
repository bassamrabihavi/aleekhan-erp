// PHASE_11 / 11.5 part B E2E against the real stack: page 42 (form layouts and fields) and page 45 (assistant). People,
// layout and order come from phase11-helpers.ts (synthetic; the proposed permissions of DEC-134 exist only there).
//   LAYOUT-01 (page 42): a field is defined, gets its options and is published by a second person; a layout is drafted,
//          reordered by keyboard, previewed, submitted, approved and published by the second person (never by its author,
//          DEC-136); rollback and retirement by a request and a second person (DEC-135)
//   AI-01 (page 45): as delivered the assistant is OFF, waits for DEC-140 and shows no sample conversation; IT and the owner
//   AI-02 (page 45): ON with the scripted provider of a second TEST server: exact outbound text, confirmation, answer with
//          sources, note, cost stop; only the owner switches; IT with the permission cannot
import type { ChildProcess } from "node:child_process";

import { expect, test, type Page } from "@playwright/test";

import { answerStepUp, expectNoAxeViolations } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { startFakeAssistant, sendToFakeAssistant } from "./phase11-assistant";
import { expectNames, seedPhase11, shots11, type Seed11, type Who11 } from "./phase11-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(300_000);
test.use({ actionTimeout: 15_000 });

const RUN = Date.now().toString(36).slice(-5);
let seed: Seed11;
let fake: ChildProcess | undefined;
const s: Partial<Record<Who11, Session>> = {};

async function who(k: Who11, browser: Parameters<typeof login>[0]): Promise<Session> {
  const x = s[k] ?? (await login(browser, seed.people[k]));
  s[k] = x;
  return x;
}

async function go(page: Page, hash: string, testId: string): Promise<void> {
  await page.goto(`/#${hash}`);
  await page.reload();
  await expect(page.getByTestId(testId).first()).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".state--loading")).toHaveCount(0, { timeout: 30_000 });
}

/** The reason dialog of the open action, with MFA. */
async function reason(x: Session, text: string): Promise<void> {
  await x.page.getByTestId("reason-input").fill(text);
  await x.page.getByTestId("reason-submit").click();
  await answerStepUp(x.page, x.totp);
}

async function openForm(p: Page, scope: string): Promise<void> {
  await go(p, "/parameters", "layout-designer");
  await p.getByTestId("layout-scope").selectOption(scope);
  await expect(p.locator(".state--loading")).toHaveCount(0);
}

test.beforeAll(() => { seed = seedPhase11(RUN); });
test.afterAll(async () => {
  fake?.kill();
  for (const x of Object.values(s)) await x.ctx.close();
});

const FIELD = `syn_shelf_${RUN}`;
const REFERENCE = `syn_reference_${RUN}`;

test("LAYOUT-01 (page 42): field and layout by one person, published by another; author blocked; going back and retiring need a second person", async ({ browser }) => {
  const designer = await who("designer", browser);
  const approver = await who("approver", browser);
  const p = designer.page;
  const c = approver.page;

  // a new field: DRAFT, options, and no publication by its author
  await go(p, "/parameters", "layout-designer");
  await p.getByTestId("field-new").click();
  await p.getByTestId("field-label").fill("قفسه نمونه (ساختگی)");
  await p.getByTestId("field-key").fill(FIELD);
  await p.getByTestId("field-form").selectOption("customer");
  await p.getByTestId("field-type").selectOption("ENUM");
  await p.getByTestId("define-field-submit").click();
  await answerStepUp(p, designer.totp);
  await p.getByTestId(`field-open-${FIELD}`).click();
  await p.getByTestId("draft-options").fill("گزینه یک\nگزینه دو");
  await p.getByTestId("rule-reason").fill("آزمون ساختگی");
  await p.getByTestId("draft-options-save").click();
  await expect(p.getByTestId("field-author-note")).toContainText("DEC-136");
  await expect(p.getByTestId("field-publish-disabled")).toBeDisabled();
  await p.keyboard.press("Escape");

  await go(c, "/parameters", "layout-designer");
  await c.getByTestId(`field-open-${FIELD}`).click();
  await expect(c.getByTestId("field-dialog")).toContainText("گزینه یک");
  await c.getByTestId("field-publish").click();
  await reason(approver, "بررسی ساختگی");
  await expect(c.getByTestId("fields-table").locator("tr", { hasText: FIELD })).toContainText("منتشرشده", { timeout: 15_000 });

  // the first layout of the customer form
  await openForm(p, "customer");
  await expect(p.getByTestId("layout-none")).toBeVisible();
  await p.getByTestId("layout-create").click();
  await reason(designer, "آزمون ساختگی");
  for (const round of [1, 2]) {
    await p.getByTestId("layout-draft-new").click();
    await p.getByTestId("layout-date").fill("1420/01/01");
    await p.getByTestId("rule-reason").fill(`پیش‌نویس ${String(round)} ساختگی`);
    await p.getByTestId("layout-draft-submit").click();
    await expect(p.getByTestId("layout-draft-dialog")).toBeHidden({ timeout: 15_000 });
    await expect(p.getByTestId("layout-status")).toContainText("پیش‌نویس");
    if (round === 1) {
      await p.getByTestId("layout-add-field").click();
      await p.getByTestId("layout-add-key").selectOption(FIELD);
      await p.getByTestId("layout-add-submit").click();
    }
    // keyboard: the moved field keeps the focus
    const up = p.getByTestId(round === 1 ? `field-up-${FIELD}` : "field-up-legal_name_fa");
    await up.focus();
    await p.keyboard.press("Enter");
    await expect(up).toBeFocused();
    await expect(p.getByTestId("move-status")).toContainText("قرار گرفت");
    await expect(p.getByTestId("layout-submit-disabled")).toBeDisabled(); // not saved yet
    if (round === 1) await shots11(p, "page42-unsaved", async () => { await expect(p.getByTestId("layout-unsaved")).toBeVisible(); });
    await p.getByTestId("layout-save").click();
    await p.getByTestId("rule-reason").fill("ترتیب ساختگی");
    await p.getByTestId("layout-save-submit").click();
    await expect(p.getByTestId("layout-unsaved")).toBeHidden({ timeout: 15_000 });
    await expect(p.getByTestId(`trial-${FIELD}`)).toBeVisible();
    await p.getByTestId("layout-submit").click();
    await expect(p.getByTestId("layout-status")).toContainText("منتظر تأیید", { timeout: 15_000 });
    // the author decides nothing (DEC-136)
    await expect(p.getByTestId("layout-author-note")).toContainText("مالک هم استثنا نیست");
    await expect(p.getByTestId("layout-approve-disabled")).toBeDisabled();

    await openForm(c, "customer");
    await c.getByTestId("layout-approve").click();
    await reason(approver, "بررسی ساختگی");
    await expect(c.getByTestId("layout-detail-status")).toContainText("منتظر انتشار", { timeout: 15_000 });
    if (round === 1) await shots11(c, "page42-approved", async () => { await expect(c.getByTestId("layout-detail")).toBeVisible(); });
    await expect(c.getByTestId("page-parameters").getByText("هنوز هیچ فرمی از این چیدمان‌ها").first()).toBeVisible();
    await c.getByTestId("layout-publish").click();
    await expect(c.getByTestId("layout-decide-dialog")).toContainText("هنوز هیچ فرمی"); // REV-1181
    if (round === 1) await shots11(c, "page42-publish-dialog", async () => { await expect(c.getByTestId("layout-decide-dialog")).toBeVisible(); });
    await reason(approver, "انتشار ساختگی");
    await expect(c.getByTestId("layout-detail-status")).toContainText("منتشرشده", { timeout: 15_000 });
    await openForm(p, "customer");
  }
  // going back and retiring need two people (DEC-135, APPROVED): the approver asks, a third person decides
  const second = await who("second", browser);
  const d = second.page;
  await openForm(c, "customer");
  await c.getByTestId("layout-revision-1").getByRole("button").click();
  await expect(c.getByTestId("layout-rollback-note")).toContainText("DEC-135");
  await c.getByTestId("layout-rollback").click();
  await reason(approver, "بازگشت ساختگی");
  await expect(c.getByTestId("layout-revision-3")).toContainText("منتظر تأیید", { timeout: 15_000 });
  await expect(c.getByTestId("layout-revision-2")).toContainText("منتشرشده"); // stays in force
  await c.getByTestId("layout-revision-3").getByRole("button").click();
  await expect(c.getByTestId("layout-author-note")).toContainText("DEC-135");
  await expect(c.getByTestId("layout-approve-disabled")).toBeDisabled();
  await expectNoAxeViolations(c);
  await shots11(c, "page42-rollback-second-person", async () => { await expect(c.getByTestId("layout-author-note")).toBeVisible(); });
  await openForm(d, "customer");
  await d.getByTestId("layout-revision-3").getByRole("button").click();
  await d.getByTestId("layout-reject").click();
  await reason(second, "رد ساختگی");
  await expect(d.getByTestId("layout-detail-status")).toContainText("ردشده", { timeout: 15_000 });
  await expect(d.getByTestId("layout-revision-2")).toContainText("منتشرشده");

  // a field no layout in use demands: revision 2 has it as optional
  await c.getByTestId(`field-open-${FIELD}`).click();
  await c.getByTestId("field-retire").click();
  await reason(approver, "بازنشستگی ساختگی");
  await expect(c.getByTestId("retirement-status")).toContainText("منتظر نفر دوم", { timeout: 15_000 });
  await expect(c.getByTestId("field-status")).toContainText("منتشرشده");
  await expect(c.getByTestId("retirement-approve-disabled")).toBeDisabled();
  await expect(c.getByTestId("retirement-withdraw")).toBeEnabled();
  await expectNoAxeViolations(c);
  await shots11(c, "page42-retirement-second-person", async () => { await expect(c.getByTestId("field-retirement")).toBeVisible(); });
  await d.getByTestId(`field-open-${FIELD}`).click();
  await d.getByTestId("retirement-approve").click();
  await reason(second, "تأیید ساختگی");
  await expect(d.getByTestId("field-status")).toContainText("بازنشسته", { timeout: 15_000 });
  await expect(d.getByTestId("retirement-status")).toContainText("تأییدشده");

  // names of the people only for a reader who may see the users
  const [sees, blind] = [(await who("names", browser)).page, (await who("nameless", browser)).page];
  await expectNames({ sees, blind }, "layout-people", ["designer ساختگی", "approver ساختگی", "approver ساختگی"], /\/admin\/form-layouts\/[^/]+\/revisions/, async (x) => {
    await openForm(x, "customer");
    await x.getByTestId("layout-revision-2").getByRole("button").click();
    await expect(x.getByTestId("layout-detail-status")).toContainText("منتشرشده");
  });
  await shots11(sees, "page42-names", async () => { await expect(sees.getByTestId("layout-people")).toContainText("designer ساختگی"); });
  await expectNoAxeViolations(sees);
});

test("page 42: a wrong draft is not sent; states; the reader changes nothing; axe and screenshots", async ({ browser }) => {
  const designer = await who("designer", browser);
  const p = designer.page;
  await openForm(p, "order");
  await expect(p.getByTestId("layout-fields").locator("li")).toHaveCount(3);
  await expectNoAxeViolations(p);
  await shots11(p, "page42-designer", async () => { await expect(p.getByTestId("layout-fields")).toBeVisible(); });
  // a mandatory field of the module cannot be taken out here
  await p.getByTestId("layout-zone").selectOption("more_info");
  await p.getByTestId("field-settings-order_date").click();
  await expectNoAxeViolations(p);
  await expect(p.getByTestId("settings-remove")).toBeDisabled();
  await p.keyboard.press("Escape");
  // mandatory on a condition: the server decides it with the trial values
  const [first = "", other = ""] = seed.layout.fields;
  await p.getByTestId("layout-zone").selectOption("order_spec");
  await p.getByTestId(`field-settings-${first}`).click();
  await p.getByTestId("settings-need").selectOption("if");
  await p.getByTestId("expr-variable-0.0").selectOption(other);
  await p.getByTestId("expr-literal-0.1").fill("گزینه دو");
  await expectNoAxeViolations(p);
  await p.getByTestId("settings-submit").click();
  await expect(p.getByTestId(`layout-field-${first}`)).toContainText("اجباری به شرط");
  await p.getByTestId("layout-save").click();
  await p.getByTestId("rule-reason").fill("شرط ساختگی");
  await p.getByTestId("layout-save-submit").click();
  await expect(p.getByTestId("layout-unsaved")).toBeHidden({ timeout: 15_000 });
  const label = p.getByTestId("preview-form").locator("label", { hasText: "کالکشن نمونه" });
  for (const [value, needed] of [["گزینه دو", true], ["گزینه یک", false]] as const) {
    await p.getByTestId(`trial-${other}`).selectOption(value);
    await p.getByTestId("preview-run").click();
    if (needed) await expect(label).toContainText("*", { timeout: 15_000 });
    else await expect(label).not.toContainText("*", { timeout: 15_000 });
  }
  // a DRAFT that lacks one: the preview names it and the server refuses the submission
  await openForm(p, "style");
  await expect(p.getByTestId("layout-problems")).toContainText("دسته", { timeout: 15_000 });
  // a status of the module is a list with the words of its pages
  await p.getByTestId("layout-zone").selectOption("product_spec");
  await expect(p.getByTestId("preview-form").getByLabel("وضعیت").locator("option")).toHaveText([/./, "پیش‌نویس", "فعال", "بازنشسته"]);
  await p.getByTestId("layout-submit").click();
  await expect(p.getByTestId("layout-preview").getByTestId("action-error")).toBeVisible({ timeout: 15_000 });
  await expect(p.getByTestId("layout-status")).toContainText("پیش‌نویس");

  // a field that points to records of another form
  await p.getByTestId("field-new").click();
  await p.getByTestId("field-label").fill("ارجاع نمونه (ساختگی)");
  await p.getByTestId("field-key").fill(REFERENCE);
  await p.getByTestId("field-type").selectOption("REFERENCE");
  await p.getByTestId("define-field-submit").click();
  await answerStepUp(p, designer.totp);
  await p.getByTestId(`field-open-${REFERENCE}`).click();
  await p.getByTestId("draft-reference").selectOption("product");
  await p.getByTestId("rule-reason").fill("ارجاع ساختگی");
  await p.getByTestId("draft-options-save").click();
  await expect(p.getByTestId("rule-reason")).toHaveValue("", { timeout: 15_000 }); // the form of the saved version
  await p.keyboard.press("Escape");
  const c = (await who("approver", browser)).page;
  await go(c, "/parameters", "layout-designer");
  await c.getByTestId(`field-open-${REFERENCE}`).click();
  await expect(c.getByTestId("draft-reference")).toHaveValue("product");
  await expect(c.getByTestId("field-publish")).toBeEnabled();
  await c.keyboard.press("Escape");

  // the parameters on a tablet: cards, and no column squeezed to a few letters
  await p.setViewportSize({ width: 768, height: 1024 });
  const cells = await p.getByTestId("parameters-table").locator("tbody td").evaluateAll((all) => all.filter((x) => x.textContent).map((x) => x.getBoundingClientRect().width));
  expect(cells.length).toBeGreaterThan(0);
  expect(Math.min(...cells)).toBeGreaterThan(120);
  await p.setViewportSize({ width: 1440, height: 900 });

  const down = { status: 503, json: { code: "UNAVAILABLE", message: "simulated" } };
  await p.route("**/api/v1/admin/form-layouts?**", (route) => route.fulfill(down)); // [simulated failure]
  await p.reload();
  await expect(p.getByTestId("layout-designer").getByTestId("state-error")).toBeVisible({ timeout: 20_000 });
  await shots11(p, "page42-error", async () => { await expect(p.getByTestId("layout-designer").getByTestId("state-error")).toBeVisible(); });
  await p.unroute("**/api/v1/admin/form-layouts?**");

  const d = (await who("denied", browser)).page;
  const asked: string[] = [];
  d.on("request", (r) => { if (/form-layouts|dynamic-fields|\/ai\//.test(r.url())) asked.push(r.url()); });
  await go(d, "/parameters", "page-parameters");
  await go(d, "/assistant", "assistant-state");
  await expect(d.getByTestId("assistant-state")).toContainText("برای شما دیده نمی‌شود");
  await expect(d.getByTestId("ask-disabled")).toBeDisabled();
  expect(asked).toHaveLength(0);
  await expect.poll(() => d.evaluate(async () => (await fetch("/api/v1/admin/form-layouts")).status)).toBe(403);
});

test("AI-01 (page 45): as delivered OFF, waiting for DEC-140, no sample conversation; owner and IT", async ({ browser }) => {
  const p = (await who("asker", browser)).page;
  await go(p, "/assistant", "assistant-state");
  await expect(p.getByTestId("assistant-state")).toContainText("خاموش است");
  await expect(p.getByTestId("assistant-state")).toContainText("منتظر تصمیم کارفرما");
  await expect(p.getByTestId("assistant-state")).toContainText("DEC-140");
  await expect(p.getByTestId("ask-disabled")).toBeDisabled();
  await expect(p.getByTestId("ai-question")).toHaveCount(0);
  await expect(p.getByTestId("question")).toHaveCount(0);
  await expect(p.getByTestId("answer")).toHaveCount(0);
  await expect(p.getByTestId("source-row")).toHaveCount(0);
  await expect(p.getByTestId("page-assistant")).not.toContainText(/۲۴۵۱|۹۴٪/); // the samples of the mockup
  await expect(p.getByTestId("data-policy")).toContainText("۹۰ روز");
  // the limits of the server, OFF said plainly, and nothing about the ceiling for a plain user
  await expect(p.getByTestId("limits-state")).toContainText("دستیار خاموش است");
  await expect(p.getByTestId("limit-hour")).toContainText("۳۰ پرسش");
  await expect(p.getByTestId("limit-hour")).toContainText("گذشته: ۰");
  await expect(p.getByTestId("limit-retention")).toContainText("۹۰ روز");
  await expect(p.getByTestId("limits-budget")).toContainText("با مجوزهای شما نشان داده نمی‌شود");
  await expectNoAxeViolations(p);
  await shots11(p, "page45-off", async () => { await expect(p.getByTestId("assistant-state")).toBeVisible(); });

  const owner = await who("owner", browser);
  const o = owner.page;
  await go(o, "/assistant", "gateway-panel");
  await expect(o.getByTestId("gateway-blocker").first()).toContainText("DEC-140");
  await o.getByTestId("gateway-enable").click();
  await o.getByTestId("enable-provider").fill("syn_provider");
  await o.getByTestId("rule-reason").fill("آزمون ساختگی");
  await o.getByTestId("enable-submit").click();
  await answerStepUp(o, owner.totp);
  await expect(o.getByTestId("enable-dialog").getByTestId("rule-blocked")).toContainText("DEC-140", { timeout: 15_000 });
  await expect(o.getByTestId("enable-dialog").getByTestId("action-error")).toHaveCount(0);
  await o.keyboard.press("Escape");
  await expect(o.getByTestId("gateway-state")).toContainText("خاموش");
  await expectNoAxeViolations(o);
  await shots11(o, "page45-owner-off", async () => { await expect(o.getByTestId("gateway-panel")).toBeVisible(); });

  const it = (await who("it", browser)).page; // holds the permission, not the role of the owner
  await go(it, "/assistant", "gateway-panel");
  for (const id of ["gateway-enable-disabled", "gateway-disable-disabled", "budget-edit-disabled"]) {
    await expect(it.getByTestId(id)).toBeDisabled();
    await expect(it.getByTestId(id)).toHaveAttribute("title", /فقط مالک/);
  }
});

test("AI-02 (page 45) [test server, scripted provider]: ask, confirm, sources, note, tool taken away, cost stop", async ({ browser }) => {
  const [owner, it, asker] = [await who("owner", browser), await who("it", browser), await who("asker", browser)];
  fake = await startFakeAssistant();
  for (const x of [owner, it, asker]) await sendToFakeAssistant(x.ctx);
  const o = owner.page;
  const p = asker.page;
  await go(o, "/assistant", "gateway-panel");
  // the ceiling: nothing is filled in for the owner
  await o.getByTestId("budget-edit").click();
  await expect(o.getByTestId("budget-ceiling")).toHaveValue("");
  for (const [k, v] of [["ceiling", "100000"], ["currency", "XTS"], ["input", "1"], ["output", "2"], ["unit", "1000"]] as const) await o.getByTestId(`budget-${k}`).fill(v);
  await o.getByTestId("rule-reason").fill("آزمون ساختگی");
  await o.getByTestId("budget-submit").click();
  await answerStepUp(o, owner.totp);
  await expect(o.getByTestId("budget-dialog")).toBeHidden({ timeout: 15_000 });
  // the owner changes it to a daily ceiling, which has no calendar of months
  await o.getByTestId("budget-edit").click();
  await o.getByLabel("دوره", { exact: true }).selectOption("DAY");
  await expect(o.getByLabel("تقویم ماه")).toHaveCount(0);
  await o.getByTestId("rule-reason").fill("سقف روزانه ساختگی");
  await o.getByTestId("budget-submit").click();
  await answerStepUp(o, owner.totp);
  await expect(o.getByTestId("budget-dialog")).toBeHidden({ timeout: 15_000 });
  await expect(o.getByTestId("cost-panel")).toContainText("در هر روز");
  // one tool for the invented role: proposed by IT, decided by the owner; a rejected one can be proposed again
  const propose = async (): Promise<void> => {
    await go(it.page, "/assistant", "tool-panel");
    await it.page.getByTestId("tool-propose").click();
    await it.page.getByTestId("propose-tool").selectOption("order_lookup");
    const role = it.page.getByTestId("propose-role");
    await expect(async () => { // a text field becomes a list as soon as the roles are read
      if ((await role.evaluate((e) => e.tagName)) === "SELECT") await role.selectOption(seed.asker_role, { timeout: 2_000 });
      else await role.fill(seed.asker_role, { timeout: 2_000 });
      await expect(role).toHaveValue(seed.asker_role, { timeout: 1_000 });
    }).toPass({ timeout: 20_000 });
    await it.page.getByTestId("rule-reason").fill("آزمون ساختگی");
    await it.page.getByTestId("propose-submit").click();
    await answerStepUp(it.page, it.totp);
    await expect(it.page.getByTestId("tool-approve-disabled")).toBeDisabled({ timeout: 15_000 });
    await go(o, "/assistant", "tool-right");
  };
  await propose();
  await o.getByTestId("tool-reject").click();
  await reason(owner, "رد ساختگی");
  await expect(o.getByTestId("tool-approve")).toHaveCount(0, { timeout: 15_000 });
  await expect(o.getByTestId("tool-right").first()).toContainText("رد");
  await propose();
  await o.getByTestId("tool-approve").click();
  await reason(owner, "تأیید ساختگی");
  await expect(o.getByTestId("tool-revoke")).toBeVisible({ timeout: 15_000 });
  await o.getByTestId("gateway-enable").click();
  await o.getByTestId("enable-provider").fill("syn_provider");
  await o.getByTestId("rule-reason").fill("آزمون ساختگی");
  await o.getByTestId("enable-submit").click();
  await answerStepUp(o, owner.totp);
  await expect(o.getByTestId("gateway-state")).toContainText("روشن", { timeout: 15_000 });
  await go(it.page, "/assistant", "gateway-panel");
  await expect(it.page.getByTestId("gateway-disable-disabled")).toBeDisabled();
  await expect(it.page.getByTestId("tool-revoke-disabled")).toBeDisabled();
  // a person without a permission of the assistant, while it is ON: nothing false, no request (REV-1183)
  const denied = await who("denied", browser);
  await sendToFakeAssistant(denied.ctx);
  const asked: string[] = [];
  denied.page.on("request", (r) => { if (r.url().includes("/ai/")) asked.push(r.url()); });
  await go(denied.page, "/assistant", "assistant-state");
  await expect(denied.page.getByTestId("assistant-state")).toContainText("برای شما دیده نمی‌شود");
  await expect(denied.page.getByTestId("page-assistant")).not.toContainText(/خاموش است|DEC-140/);
  expect(asked).toHaveLength(0);
  await shots11(denied.page, "page45-no-permission-on", async () => { await expect(denied.page.getByTestId("assistant-state")).toBeVisible(); });

  // a question: nothing leaves before the person has seen and confirmed the exact text
  await go(p, "/assistant", "ai-question");
  const ask = async (text: string, n: number): Promise<void> => {
    await p.getByTestId("ai-question").fill(text);
    await p.getByTestId("ask").click();
    await expect(p.getByTestId("question")).toHaveCount(n, { timeout: 20_000 });
  };
  await ask(`وضعیت سفارش ${seed.order_no} برای آلفا چیست؟`, 1);
  const first = p.getByTestId("question").first();
  await expect(first.getByTestId("outbound-text")).toContainText(seed.order_no);
  await expect(first.getByTestId("outbound-text")).not.toContainText("آلفا"); // an unknown word may be a name: replaced
  await expect(first.getByTestId("replaced-note")).toBeVisible();
  await expect(p.getByTestId("conversation").locator("option:checked")).not.toContainText("نامشخص");
  await expect(first.getByTestId("question-state")).toContainText("تأیید");
  await expectNoAxeViolations(p);
  await shots11(p, "page45-confirm", async () => { await expect(p.getByTestId("confirm-box")).toBeVisible(); });
  await first.getByTestId("question-confirm").click();
  await expect(first.getByTestId("answer-text")).toContainText("پاسخ ساختگی", { timeout: 40_000 });
  await expect(p.getByTestId("source-row")).toHaveCount(1);
  await expect(p.getByTestId("trace-calls")).toContainText("۱ فراخوانی");
  await expect(p.getByTestId("kpi-sourced")).toContainText("۱ از ۱");
  await first.getByTestId("note-new").click();
  await expect(p.getByTestId("note-page").locator('option[value="46"]')).toHaveCount(0); // only pages he may open
  await p.getByTestId("note-text").fill("یادداشت ساختگی برای آلفا\nخط دوم");
  await p.getByTestId("note-page").selectOption("29");
  await p.getByTestId("note-submit").click();
  await expect(p.getByTestId("note")).toHaveCount(1, { timeout: 15_000 });
  await expect(p.getByTestId("note").locator("p").first()).toHaveText("یادداشت ساختگی برای آلفا\nخط دوم", { useInnerText: true }); // as written
  await expect(p.getByTestId("note-link")).toHaveAttribute("href", "#/orders"); // DEC-138: a link, nothing is executed
  await expectNoAxeViolations(p);
  await shots11(p, "page45-answer", async () => { await expect(p.getByTestId("answer")).toBeVisible(); });
  const talk = new URL(p.url()).hash;
  await p.getByTestId("note-link").click();
  await expect(p).toHaveURL(/#\/orders$/);
  await go(p, talk.slice(1), "note-link");

  await ask("کدام تعهدها دیر است؟", 2);
  await p.getByTestId("question").nth(1).getByTestId("question-cancel").click();
  await expect(p.getByTestId("question").nth(1).getByTestId("question-state")).toContainText("لغو", { timeout: 15_000 });

  // an impossible cost report: the assistant stops itself; the reason is shown and only the owner may start it again
  await ask(`خلاصه وضعیت سفارش ${seed.order_no}`, 3);
  await p.getByTestId("question").nth(2).getByTestId("question-confirm").click();
  await expect(p.getByTestId("question").nth(2).getByTestId("question-state")).toContainText("ناموفق", { timeout: 40_000 });
  await go(p, new URL(p.url()).hash.slice(1), "assistant-state");
  await expect(p.getByTestId("assistant-state")).toContainText("سامانه خودش آن را متوقف کرد");
  await expect(p.getByTestId("assistant-state")).toContainText("فقط مالک");
  await expect(p.getByTestId("ask-disabled")).toBeDisabled();
  await expect(p.getByTestId("limits-state")).toContainText("متوقف شده است");
  await expect(p.getByTestId("limit-hour")).toContainText("گذشته: ۳"); // the cancelled and the failed one count too
  await expect(p.getByTestId("limit-open")).toContainText("شما: ۰");
  await expect(p.getByTestId("answer-text").first()).toContainText("پاسخ ساختگی"); // his earlier texts stay readable
  await shots11(p, "page45-cost-stop", async () => { await expect(p.getByTestId("assistant-state")).toBeVisible(); });
  await go(it.page, "/assistant", "stop-reason");
  await expect(it.page.getByTestId("stop-reason")).toContainText("توقف خودکار");
  await expect(it.page.getByTestId("gateway-enable-disabled")).toBeDisabled();
  await go(o, "/assistant", "stop-reason");
  await expect(o.getByTestId("gateway-enable")).toBeEnabled();
  await o.getByTestId("tool-revoke").click();
  await reason(owner, "قطع ساختگی");
  await expect(o.getByTestId("tool-revoke")).toHaveCount(0, { timeout: 15_000 });
  await o.getByTestId("audit-load").click();
  await answerStepUp(o, owner.totp);
  await expect(o.getByTestId("audit-table")).toBeVisible({ timeout: 15_000 });
  await expect(o.getByTestId("audit-panel")).not.toContainText(seed.order_no); // no text of a question
  await shots11(o, "page45-owner-stopped", async () => { await expect(o.getByTestId("stop-reason")).toBeVisible(); });
});
