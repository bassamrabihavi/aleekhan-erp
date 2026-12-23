// E2E PHASE_09 / 09.5 part A: page 27 «ارسال، حواله و تحویل مشتری» against the REAL backend + PostgreSQL. SYNTHETIC only.
//   npm run e2e with E2E_DB=test_... E2E_STEP=phase-09/step-5 E2E_SPECS=e2e/phase09.spec.ts
// The permissions are the TEST-ONLY seed of phase09-seed.ts; the first test runs BEFORE it, as the product is today.
//   3 and 7 of 10 with one sales issue by two people; more than the order refused; own document refused; the same number with
//   other content refused; identical repeat; back to draft; cancel; 412 with two sessions; a lost answer; locations;
//   [simulated failure] loading / error / offline; keyboard; axe; screenshots at 1440 / 1180 / 768 / 390.
import { expect, test, type Locator, type Page } from "@playwright/test";

import { expectNoAxeViolations, SYN_LABEL } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { seedPermissions9, seedPhase09, shots9, type Seed9, type Who9 } from "./phase09-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);
test.use({ trace: "off" });

const RUN = Date.now().toString(36).slice(-5).toUpperCase();
const DOC = `7${String(Date.now()).slice(-6)}`; // digits: a look-alike differs only in leading zeros
let seed: Seed9;
let first = ""; // shipment of 3
let second = ""; // shipment of 7
const s: Partial<Record<Who9, Session>> = {};

async function who(k: Who9, browser: Parameters<typeof login>[0]): Promise<Page> {
  const x = s[k] ?? (await login(browser, seed.people[k]));
  s[k] = x;
  return x.page;
}
async function go(page: Page, hash = "/dispatch/shipments"): Promise<void> {
  await page.goto(`/#${hash}`);
  await page.reload();
  await expect(page.getByTestId("dispatch-page")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".state--loading")).toHaveCount(0, { timeout: 30_000 });
}
const row = (page: Page, no: string): Locator => page.getByTestId("shipment-row").filter({ hasText: no });
const docRow = (page: Page, no: string): Locator => page.getByTestId("document-row").filter({ has: page.getByText(`${seed.year}/${no}`, { exact: true }) });
async function titleNo(page: Page): Promise<string> {
  const h = page.getByTestId("shipment-dialog").getByRole("heading").first();
  await expect(h).toContainText(/SH-\S+/); // the title has no number while the record loads
  return /SH-\S+/.exec(await h.innerText())?.[0] ?? "";
}
async function addLine(d: Locator, serial: string, qty: string): Promise<void> {
  await d.getByRole("button", { name: `افزودن: سریال ${serial}` }).click();
  await d.getByLabel(`مقدار سریال ${serial}`).fill(qty);
}
async function plan(page: Page, serial: string, qty: string): Promise<string> {
  await page.getByTestId("plan-new").click();
  const d = page.getByTestId("plan-dialog");
  await addLine(d, serial, qty);
  await d.getByTestId("plan-submit").click();
  await expect(d).toBeHidden();
  await expect(page.getByTestId("shipment-dialog").getByTestId("shipment-state")).toHaveText(/پیش‌نویس/);
  const no = await titleNo(page);
  await page.getByTestId("shipment-close").click();
  return no;
}
async function fillDocument(page: Page, no: string, serial: string, qty: string): Promise<Locator> {
  await page.getByTestId("document-new").click();
  const d = page.getByTestId("document-dialog");
  await d.getByTestId("document-year").fill(seed.year);
  await d.getByTestId("document-no").fill(no);
  await addLine(d, serial, qty);
  await d.getByTestId("line-no").fill("1");
  return d;
}
async function match(page: Page, no: string, document: string): Promise<Locator> {
  await row(page, no).getByTestId("shipment-open").click();
  await page.getByTestId("shipment-match").click();
  const d = page.getByTestId("match-dialog");
  const select = d.getByTestId("match-line");
  const label = await select.locator("option").filter({ hasText: `${seed.year}/${document} ` }).first().innerText();
  await select.selectOption({ label });
  return d;
}
/** Idempotency-Key and status of every write that the page sends from now on. */
function watch(page: Page): { key: string | undefined; status: number | null }[] {
  const seen: { key: string | undefined; status: number | null }[] = [];
  page.on("requestfinished", (r) => { if (r.method() !== "GET") void r.response().then((x) => { seen.push({ key: r.headers()["idempotency-key"], status: x?.status() ?? null }); }); });
  page.on("requestfailed", (r) => { if (r.method() !== "GET") seen.push({ key: r.headers()["idempotency-key"], status: null }); });
  return seen;
}

test.beforeAll(() => { seed = seedPhase09(RUN.toLowerCase()); });
test.afterAll(async () => { for (const x of Object.values(s)) await x.ctx.close(); });

test("as the product is today: no PHASE_09 permission exists, so everybody sees the no-access state", async ({ browser }) => {
  const p = await who("co", browser);
  await p.goto("/#/dispatch/shipments");
  await expect(p.getByTestId("state-forbidden")).toBeVisible();
  await expect(p.getByTestId("shipments-panel")).toHaveCount(0);
  await expectNoAxeViolations(p);
  await shots9(p, "no-access", async () => { await expect(p.getByTestId("state-forbidden")).toBeVisible(); });
  seedPermissions9();
});

test("empty lists; a person without a dispatch role still has no access", async ({ browser }) => {
  const p = await who("co", browser);
  await go(p);
  await expect(p.getByTestId("env-banner")).toContainText(SYN_LABEL);
  await expect(p.getByTestId("shipments-panel").getByTestId("state-empty")).toBeVisible();
  await expect(p.getByTestId("kpi-later")).toHaveCount(4);
  for (const k of await p.getByTestId("kpi-later").all()) await expect(k).toContainText("در دست ساخت");
  await expect(p.locator("main")).not.toContainText(/صدور فاکتور|افزودن نمونه/);
  await shots9(p, "empty", async () => { await expect(p.getByTestId("shipments-panel").getByTestId("state-empty")).toBeVisible(); });
  const n = await who("nobody", browser);
  await n.goto("/#/dispatch/shipments");
  await expect(n.getByTestId("state-forbidden")).toBeVisible();
});

test("plan 3 of 10 with the keyboard; 8 more is refused and corrected to 7 with a new key", async ({ browser }) => {
  const [serial = ""] = seed.serials;
  const co = await who("co", browser);
  await co.getByTestId("plan-new").focus();
  await co.keyboard.press("Enter");
  const d = co.getByTestId("plan-dialog");
  await expect(d.getByTestId("commitment").first()).toBeVisible();
  await expect(d.getByTestId("commitments-not-available")).toContainText("مانده سریال");
  await d.getByRole("button", { name: `افزودن: سریال ${serial}` }).focus();
  await co.keyboard.press("Enter");
  await d.getByLabel(`مقدار سریال ${serial}`).focus();
  await co.keyboard.type("3");
  await expectNoAxeViolations(co);
  await shots9(co, "plan-dialog", async () => { await expect(d.getByTestId("line-qty")).toHaveValue("3"); }, true);
  await d.getByLabel(`مقدار سریال ${serial}`).press("Enter");
  await expect(co.getByTestId("shipment-dialog")).toBeVisible();
  first = await titleNo(co);
  await co.keyboard.press("Escape");
  await expect(co.getByTestId("shipment-dialog")).toBeHidden();
  await expect(row(co, first)).toContainText("۳");

  const wo = await who("wo", browser);
  await go(wo);
  const seen = watch(wo);
  await wo.getByTestId("plan-new").click();
  const e = wo.getByTestId("plan-dialog");
  await addLine(e, serial, "8");
  await e.getByTestId("plan-submit").click();
  await expect(e.getByTestId("action-error")).toContainText("از مقدار سفارش بیشتر می‌شود");
  await e.getByLabel(`مقدار سریال ${serial}`).fill("7");
  await e.getByTestId("plan-submit").click();
  await expect(wo.getByTestId("shipment-dialog")).toBeVisible();
  second = await titleNo(wo);
  await wo.getByTestId("shipment-close").click();
  await expect.poll(() => seen.map((x) => x.status)).toEqual([409, 201]);
  expect(seen[0]?.key).not.toBe(seen[1]?.key);
});

test("one sales issue of 10 by one person, matched to both shipments by another", async ({ browser }) => {
  const [serial = ""] = seed.serials;
  const co = await who("co", browser);
  await go(co);
  const d = await fillDocument(co, DOC, serial, "10");
  await expectNoAxeViolations(co);
  await shots9(co, "document-dialog", async () => { await expect(d.getByTestId("document-no")).toHaveValue(DOC); }, true);
  await d.getByTestId("document-submit").click();
  await expect(co.getByTestId("document-result")).toContainText("حواله ثبت شد");
  await expect(co.getByTestId("document-warnings")).toHaveCount(0);
  await co.getByTestId("document-close").click();
  // the commercial officer has no permission to match
  await row(co, first).getByTestId("shipment-open").click();
  await expect(co.getByTestId("shipment-match-denied")).toBeDisabled();

  const wo = await who("wo", browser);
  await go(wo);
  const m = await match(wo, first, DOC);
  await expect(m.getByTestId("match-own")).toHaveCount(0);
  await expectNoAxeViolations(wo);
  await shots9(wo, "match-dialog", async () => { await expect(m.getByTestId("match-line")).toBeVisible(); }, true);
  await m.getByTestId("match-submit").click();
  await expect(wo.getByTestId("shipment-state")).toContainText("حواله تطبیق شد");
  await wo.getByTestId("shipment-close").click();
  const n = await match(wo, second, DOC);
  await expect(n.getByTestId("match-line").locator("option:checked")).toContainText("باقی‌مانده ۷ از ۱۰");
  await n.getByTestId("match-submit").click();
  await expect(wo.getByTestId("shipment-state")).toContainText("حواله تطبیق شد");
  // eligibility: the document is no finding any more; the serial of the seed is not in production yet, and that is said
  await expect(wo.getByTestId("findings")).toContainText("در وضعیتی نیست که ارسال شود");
  await expect(wo.getByTestId("findings")).not.toContainText("حواله");
  await expect(wo.getByTestId("not-checked").locator("li")).toHaveCount(6);
  await expect(wo.getByTestId("eligibility")).not.toContainText(/^قابل ارسال$/);
  await expectNoAxeViolations(wo);
  await shots9(wo, "shipment-matched", async () => { await expect(wo.getByTestId("not-checked")).toBeVisible(); }, true);
  await wo.getByTestId("shipment-close").click();
  await expect(docRow(wo, DOC)).toContainText("۱۰ از ۱۰");
  await expectNoAxeViolations(wo);
  await shots9(wo, "list", async () => { await expect(row(wo, first)).toBeVisible(); });
});

test("who entered a document cannot match it: told before, refused by the server, done by somebody else", async ({ browser }) => {
  const serial = seed.serials[2] ?? "";
  const no = `SYN-${RUN}-OWN`;
  const both = await who("both", browser);
  await go(both);
  const mine = await plan(both, serial, "10");
  const d = await fillDocument(both, no, serial, "10");
  await d.getByTestId("document-submit").click();
  await both.getByTestId("document-close").click();
  const m = await match(both, mine, no);
  await expect(m.getByTestId("match-own")).toContainText("همکار دیگری");
  await m.getByTestId("match-submit").click();
  await expect(m.getByTestId("action-error")).toContainText("شما این حواله را ثبت کرده‌اید");
  await expectNoAxeViolations(both);
  await shots9(both, "match-own-refused", async () => { await expect(m.getByTestId("action-error")).toBeVisible(); }, true);
  const wo = await who("wo", browser);
  await go(wo);
  await (await match(wo, mine, no)).getByTestId("match-submit").click();
  await expect(wo.getByTestId("shipment-state")).toContainText("حواله تطبیق شد");
});

test("the same number: other content is refused, the identical one adds nothing, a look-alike is warned about", async ({ browser }) => {
  const [serial = "", other = ""] = seed.serials;
  const co = await who("co", browser);
  await go(co);
  const count = await co.getByTestId("document-row").count();
  let d = await fillDocument(co, DOC, serial, "5");
  await d.getByTestId("document-submit").click();
  await expect(d.getByTestId("action-error")).toContainText("با محتوای دیگری ثبت شده است");
  await shots9(co, "document-conflict", async () => { await d.getByTestId("action-error").scrollIntoViewIfNeeded(); }, true);
  await d.getByLabel(`مقدار سریال ${serial}`).fill("10");
  await d.getByTestId("document-submit").click();
  await expect(co.getByTestId("document-result")).toContainText("چیزی اضافه نشد");
  await expect(co.getByTestId("document-stopped")).toBeVisible();
  await co.getByTestId("document-close").click();
  await expect(docRow(co, DOC)).toContainText("متعارض");
  // both matched shipments of this document stop looking ready (REV-0961)
  for (const no of [first, second]) {
    await expect(row(co, no)).toContainText("حواله متوقف است");
    await expect(row(co, no)).not.toContainText("تطبیق شد");
  }
  // the way out, «لغو», is in sight without scrolling sideways (REV-0965)
  const hidden = await co.getByTestId("documents").evaluate((t) => { const box = t.parentElement; return box ? box.scrollWidth - box.clientWidth : -1; });
  expect(hidden).toBe(0);
  await shots9(co, "document-stopped-list", async () => { await expect(row(co, first)).toBeVisible(); });
  await expect(co.getByTestId("document-row")).toHaveCount(count);
  await expect(docRow(co, DOC)).toContainText("۱۰ از ۱۰");
  d = await fillDocument(co, `00${DOC}`, other, "4");
  await d.getByTestId("document-submit").click();
  await expect(co.getByTestId("document-warnings")).toContainText(DOC);
  await expectNoAxeViolations(co);
  await shots9(co, "document-warnings", async () => { await expect(co.getByTestId("document-warnings")).toBeVisible(); }, true);
  await co.getByTestId("document-close").click();
});

test("back to draft and cancel with a reason; a document in use cannot be cancelled", async ({ browser }) => {
  const co = await who("co", browser);
  await go(co);
  await docRow(co, DOC).getByTestId("document-cancel").click();
  let r = co.getByTestId("document-cancel-dialog");
  await expect(r.getByTestId("reason-submit")).toBeDisabled();
  await r.getByTestId("reason-input").fill("دلیل ساختگی");
  await r.getByTestId("reason-submit").click();
  await expect(r.getByTestId("action-error")).toContainText("در یک ارسال تطبیق‌شده استفاده شده است");
  await co.keyboard.press("Escape");

  await row(co, first).getByTestId("shipment-open").click();
  await co.getByTestId("shipment-reopen").click();
  r = co.getByTestId("reopen-dialog");
  await r.getByTestId("reason-input").fill("مقدار حواله اشتباه بود (ساختگی)");
  await r.getByTestId("reason-submit").click();
  await expect(co.getByTestId("shipment-state")).toContainText("پیش‌نویس");
  await expect(co.getByTestId("findings")).toContainText("باید به یک ردیف حواله وصل باشند");
  await co.getByTestId("shipment-cancel").click();
  r = co.getByTestId("cancel-dialog");
  await r.getByTestId("reason-input").fill("سفارش عوض شد (ساختگی)");
  await shots9(co, "cancel-dialog", async () => { await expect(r.getByTestId("reason-submit")).toBeEnabled(); }, true);
  await r.getByTestId("reason-submit").click();
  await expect(co.getByTestId("shipment-state")).toContainText("لغو شد");
  await expect(co.getByTestId("shipment-edit")).toHaveCount(0);
  await co.getByTestId("shipment-close").click();
  await expect(docRow(co, DOC)).toContainText("۷ از ۱۰");
  await co.getByTestId("state-filter").selectOption("CANCELLED");
  await expect(co.getByTestId("shipment-row")).toHaveCount(1);
  await expect(row(co, first)).toBeVisible();
  await co.getByTestId("state-filter").selectOption("");
});

test("two people change one draft: the second gets the conflict, loads the new content and saves with a new key", async ({ browser }) => {
  const [serial = ""] = seed.serials;
  const co = await who("co", browser);
  const no = await plan(co, serial, "1");
  const wo = await who("wo", browser);
  await go(wo);
  await row(wo, no).getByTestId("shipment-open").click();
  await wo.getByTestId("shipment-edit").click();
  const d = wo.getByTestId("edit-dialog");
  await d.getByTestId("line-qty").fill("3");
  await row(co, no).getByTestId("shipment-open").click();
  await co.getByTestId("shipment-edit").click();
  await co.getByTestId("edit-dialog").getByTestId("line-qty").fill("2");
  await co.getByTestId("edit-submit").click();
  await expect(co.getByTestId("edit-dialog")).toBeHidden();
  await co.getByTestId("shipment-close").click();
  const seen = watch(wo);
  await d.getByTestId("edit-submit").click();
  await expect(d.getByTestId("version-conflict")).toBeVisible();
  await expectNoAxeViolations(wo);
  await shots9(wo, "version-conflict", async () => { await d.getByTestId("version-conflict").scrollIntoViewIfNeeded(); }, true);
  await d.getByTestId("version-conflict-reload").click();
  await d.getByTestId("edit-reload").click();
  await expect(d.getByTestId("line-qty")).toHaveValue("2");
  await d.getByTestId("line-qty").fill("3");
  await d.getByTestId("edit-submit").click();
  await expect(d).toBeHidden();
  await expect(wo.getByTestId("shipment-line")).toContainText("۳");
  await expect.poll(() => seen.map((x) => x.status)).toEqual([412, 200]);
  expect(seen[0]?.key).not.toBe(seen[1]?.key);
});

test("[simulated failure] the answer is lost after the server has written: the repeat has the same key and adds nothing", async ({ browser }) => {
  const other = seed.serials[3] ?? "";
  const co = await who("co", browser);
  await go(co);
  const before = await co.getByTestId("shipment-row").count();
  const seen = watch(co);
  let lose = true;
  await co.route("**/api/v1/dispatch/shipments", async (route) => {
    if (route.request().method() !== "POST" || !lose) return route.continue();
    lose = false;
    const real = await route.fetch(); // the server has planned it
    expect(real.status()).toBe(201);
    return route.abort("connectionreset");
  });
  await co.getByTestId("plan-new").click();
  const d = co.getByTestId("plan-dialog");
  await addLine(d, other, "6");
  await d.getByTestId("plan-submit").click();
  await expect(d.getByTestId("action-error")).toBeVisible();
  await d.getByTestId("plan-submit").click();
  await expect(co.getByTestId("shipment-dialog").getByTestId("replayed")).toContainText("چیز تازه‌ای ثبت نشد");
  await co.unroute("**/api/v1/dispatch/shipments");
  await co.getByTestId("shipment-close").click();
  await expect(co.getByTestId("shipment-row")).toHaveCount(before + 1);
  await expect.poll(() => seen.map((x) => x.status)).toEqual([null, 201]);
  expect(seen[0]?.key).toBe(seen[1]?.key);
});

test("locations: the warehouse manager creates, renames and retires; the others only read", async ({ browser }) => {
  const wm = await who("wm", browser);
  await go(wm);
  const code = `SYN-FG-${RUN}`;
  await wm.getByTestId("location-new").click();
  const d = wm.getByTestId("location-dialog");
  await d.getByTestId("location-code").fill(code);
  await d.getByTestId("location-name").fill("محل ساختگی");
  await expectNoAxeViolations(wm);
  await shots9(wm, "location-dialog", async () => { await expect(d.getByTestId("location-code")).toHaveValue(code); }, true);
  await d.getByTestId("location-submit").click();
  const mine = wm.getByTestId("location-row").filter({ hasText: code });
  await expect(mine).toContainText("فعال");
  await wm.getByTestId("location-new").click();
  await d.getByTestId("location-code").fill(code);
  await d.getByTestId("location-name").fill("تکراری");
  await d.getByTestId("location-submit").click();
  await expect(d.getByTestId("action-error")).toContainText("این کد قبلاً ثبت شده است");
  await wm.keyboard.press("Escape");
  await mine.getByTestId("location-rename").click();
  await d.getByTestId("location-name").fill("نام تازه (ساختگی)");
  await d.getByTestId("location-submit").click();
  await expect(mine).toContainText("نام تازه");
  await shots9(wm, "locations", async () => { await expect(mine).toBeVisible(); });
  await mine.getByTestId("location-retire").click();
  await wm.getByTestId("retire-submit").click();
  await expect(mine).toContainText("بازنشسته");
  await expect(mine.getByTestId("location-rename")).toHaveCount(0);
  const co = await who("co", browser);
  await go(co);
  await expect(co.getByTestId("location-new-denied")).toBeDisabled();
  await expect(co.getByTestId("location-row").filter({ hasText: code })).toBeVisible();
});

test("[simulated failure] loading, error with retry, old data after a failed refresh, offline", async ({ browser }) => {
  const co = await who("co", browser);
  const url = "**/api/v1/dispatch/shipments?**";
  const panel = co.getByTestId("shipments-panel");
  let release: () => void = () => undefined;
  const gate = new Promise<void>((r) => { release = r; });
  await co.route(url, async (route) => { await gate; await route.fulfill({ status: 503, contentType: "application/problem+json", body: JSON.stringify({ type: "about:blank", title: "simulated", status: 503, code: "SERVICE_UNAVAILABLE", message_fa: "سرویس در دسترس نیست (شبیه‌سازی).", request_id: "11111111-2222-4333-8444-555555555555", errors: [] }) }); });
  await co.reload();
  await expect(panel.getByTestId("state-loading")).toBeVisible();
  await co.screenshot({ path: test.info().outputPath("loading.png") });
  release();
  await expect(panel.getByTestId("state-error")).toBeVisible({ timeout: 30_000 });
  await shots9(co, "error", async () => { await expect(panel.getByTestId("state-error")).toBeVisible(); });
  await co.unroute(url);
  await panel.getByRole("button", { name: "تلاش مجدد" }).click();
  await expect(panel.getByTestId("shipment-row").first()).toBeVisible();
  await co.context().setOffline(true);
  await expect(co.getByTestId("offline-banner")).toBeVisible();
  await expect(panel.getByTestId("shipment-row").first()).toBeVisible();
  await shots9(co, "offline", async () => { await expect(co.getByTestId("offline-banner")).toBeVisible(); });
  await co.context().setOffline(false);
  await expect(co.getByTestId("offline-banner")).toBeHidden();
});
