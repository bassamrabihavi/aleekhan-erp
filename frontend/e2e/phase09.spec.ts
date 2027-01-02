// E2E PHASE_09 / 09.5: pages 26 «انبار محصول نهایی» and 27 «ارسال، حواله و تحویل مشتری» against the REAL backend + PostgreSQL.
// SYNTHETIC only. npm run e2e with E2E_DB=test_... E2E_SPECS=phase09.spec.ts E2E_SCREENSHOT_DIR=.../step-5b/screenshots
// The permissions are the TEST-ONLY seed of phase09-seed.ts; the first test runs BEFORE it, as the product is today.
//   Plans and documents: 3 and 7 of 10 with one sales issue by two people; more than the order refused; own document refused;
//   the same number with other content refused; identical repeat; back to draft; cancel; 412 with two sessions; a lost answer;
//   locations.
//   The Gate story on one serial of 10: receipt, 3 of 10 leave, a lost answer of the second departure, 7 of 10, the customer
//   refuses 2, count into quarantine, QC releases 1 and scraps 1 (QC is played by the seed), close, reconcile, correction,
//   history. A short final count with its discrepancy, move, blind count, send back.
//   [simulated failure] loading / error / offline; keyboard; axe; screenshots at 1440 / 1180 / 768 / 390.
import { expect, test, type Locator, type Page, type Response } from "@playwright/test";

import { answerStepUp, expectNoAxeViolations, SYN_LABEL } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { decideReturn9, seedPermissions9, seedPhase09, shots9, type Seed9, type Who9 } from "./phase09-helpers";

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
/** Answers the second factor when the server asks for it. */
async function stepUp(k: Who9): Promise<void> {
  const x = s[k];
  if (x) await answerStepUp(x.page, x.totp, 2500);
}
async function go(page: Page, hash = "/dispatch/shipments"): Promise<void> {
  await page.goto(`/#${hash}`);
  await page.reload();
  await expect(page.getByTestId("dispatch-page")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".state--loading")).toHaveCount(0, { timeout: 30_000 });
}
async function store(page: Page, tab = "stock"): Promise<void> {
  await page.goto("/#/fg/store");
  await page.reload();
  await expect(page.getByTestId("fg-page")).toBeVisible({ timeout: 30_000 });
  await page.getByTestId(`tab-${tab}`).click();
  await expect(page.locator(".state--loading")).toHaveCount(0, { timeout: 30_000 });
}
const A = `SYN-A-${RUN}-`.padEnd(32, "W"); // the longest code: every dialog and table that names it has to hold it (REV-1929)
const B = `SYN-B-${RUN}`;
const Q = `SYN-Q-${RUN}`;
/** Chooses the first enabled option whose text has `text`; waits for the list. */
async function choose(select: Locator, text: string): Promise<void> {
  const option = select.locator("option:not([disabled])").filter({ hasText: text }).first();
  await expect(option).toBeAttached();
  await select.selectOption(await option.getAttribute("value"));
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
  await p.goto("/#/fg/store");
  await expect(p.getByTestId("fg-page").getByTestId("state-forbidden")).toBeVisible();
  await expect(p.getByTestId("receipts-panel")).toHaveCount(0);
  await shots9(p, "store-no-access", async () => { await expect(p.getByTestId("state-forbidden")).toBeVisible(); });
  seedPermissions9();
});

test("empty lists; a person without a dispatch role still has no access", async ({ browser }) => {
  const p = await who("co", browser);
  await go(p);
  await expect(p.getByTestId("env-banner")).toContainText(SYN_LABEL);
  await expect(p.getByTestId("shipments-panel").getByTestId("state-empty")).toBeVisible();
  for (const k of ["open", "complete", "partial", "quality_blocked"]) await expect(p.getByTestId(`kpi-${k}_shipments`)).toContainText("۰"); // counted by the server
  await expect(p.locator("main")).not.toContainText(/صدور فاکتور|افزودن نمونه/);
  await shots9(p, "empty", async () => { await expect(p.getByTestId("shipments-panel").getByTestId("state-empty")).toBeVisible(); });
  const n = await who("nobody", browser);
  await n.goto("/#/dispatch/shipments");
  await expect(n.getByTestId("state-forbidden")).toBeVisible();
  await store(p);
  await expect(p.getByTestId("receipts-panel").getByTestId("state-empty")).toBeVisible();
  await expect(p.getByTestId("ring")).toContainText("—"); // no receipts: no share
  await shots9(p, "store-empty", async () => { await expect(p.getByTestId("receipts-panel").getByTestId("state-empty")).toBeVisible(); });
  await go(p);
});

test("plan 3 of 10 with the keyboard; 8 more is refused and corrected to 7 with a new key", async ({ browser }) => {
  const [serial = ""] = seed.serials;
  const co = await who("co", browser);
  await co.getByTestId("plan-new").focus();
  await co.keyboard.press("Enter");
  const d = co.getByTestId("plan-dialog");
  await expect(d.getByTestId("commitment").first()).toBeVisible();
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
  await expect(wo.getByTestId("conditions").locator('[data-code="STOCK"]')).toHaveAttribute("data-state", "broken");
  await expect(wo.getByTestId("conditions").locator('[data-code="GRADE"]')).toHaveAttribute("data-state", "unknown"); // no goods to judge
  await expect(wo.getByTestId("eligibility-verdict")).toContainText("هنوز قابل ارسال نیست");
  await expectNoAxeViolations(wo);
  await shots9(wo, "shipment-matched", async () => { await expect(wo.getByTestId("conditions")).toBeVisible(); }, true);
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
  await store(wm, "locations");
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
  await expect(d.getByTestId("action-error")).toContainText("قبلاً ثبت شده است");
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
  for (const [c, name, kind] of [[A, "محل الف (ساختگی)", "STORAGE"], [B, "محل ب (ساختگی)", "STORAGE"], [Q, "قرنطینه (ساختگی)", "QUARANTINE"]] as const) {
    await wm.getByTestId("location-new").click();
    await d.getByTestId("location-code").fill(c);
    await d.getByTestId("location-kind").selectOption(kind);
    await d.getByTestId("location-name").fill(name);
    await d.getByTestId("location-submit").click();
    await expect(d).toBeHidden();
  }
  const co = await who("co", browser);
  await store(co, "locations");
  await expect(co.getByTestId("location-new-denied")).toBeDisabled();
  await expect(co.getByTestId("location-row").filter({ hasText: code })).toBeVisible();
});

test("[simulated failure] loading, error with retry, old data after a failed refresh, offline", async ({ browser }) => {
  const co = await who("co", browser);
  await go(co);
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

// ------------------------------------------------------------------------------------------- the Gate story
let three = ""; // shipment of 3 of the story
let seven = ""; // shipment of 7
let refusal = ""; // the return that the system opened
const STORY = `8${DOC.slice(1)}`;
/** The dialog of one shipment, opened from the list. */
async function openShipment(page: Page, no: string): Promise<Locator> {
  await row(page, no).getByTestId("shipment-open").click();
  const d = page.getByTestId("shipment-dialog");
  await expect(d.getByTestId("shipment-state")).toBeVisible();
  return d;
}

test("store: more than QC released is refused; 10 pieces are received and the Rahkaran number follows", async ({ browser }) => {
  const wo = await who("wo", browser);
  await store(wo, "receivable");
  await expect(wo.getByTestId("kpi-receivable_qty")).toContainText("۱۸");
  await wo.getByTestId("receivable-row").filter({ hasText: seed.story }).getByTestId("receivable-receive").click();
  const d = wo.getByTestId("receive-dialog");
  await choose(d.getByTestId("receive-place"), A);
  await d.getByTestId("receive-qty").fill("11");
  await d.getByTestId("receive-submit").click();
  await expect(d.getByTestId("action-error")).toContainText("از آنچه QC آزاد کرده");
  await expectNoAxeViolations(wo);
  await shots9(wo, "store-receive-refused", async () => { await d.getByTestId("action-error").scrollIntoViewIfNeeded(); }, true);
  await d.getByTestId("receive-qty").fill("10");
  await d.getByTestId("receive-submit").click();
  await expect(d).toBeHidden();
  const mine = wo.getByTestId("receipt-row").filter({ hasText: seed.story });
  await expect(mine).toContainText("در انتظار");
  await expect(wo.getByTestId("kpi-dispatchable_qty")).toContainText("۱۰");
  await expect(wo.getByTestId("ring")).toContainText("۰٪");
  await mine.getByTestId("receipt-open").click();
  const r = wo.getByTestId("receipt-detail");
  await r.getByTestId("receipt-ref-input").fill(`SYN-R-${RUN}`);
  await expectNoAxeViolations(wo);
  await shots9(wo, "store-receipt", async () => { await expect(r.getByTestId("receipt-match")).toBeEnabled(); }, true);
  await r.getByTestId("receipt-match").click();
  await expect(r.getByTestId("receipt-state")).toContainText("تطبیق شد");
  await expect(r.getByTestId("receipt-back-denied")).toBeDisabled();
  await wo.keyboard.press("Escape");
  await expect(wo.getByTestId("ring")).toContainText("۱۰۰٪");
});

test("3 of 10: plan, document, match, pick from the store, departure now", async ({ browser }) => {
  const co = await who("co", browser);
  await go(co);
  three = await plan(co, seed.story, "3");
  seven = await plan(co, seed.story, "7");
  const d = await fillDocument(co, STORY, seed.story, "10");
  await d.getByTestId("document-submit").click();
  await co.getByTestId("document-close").click();
  const wo = await who("wo", browser);
  await go(wo);
  await (await match(wo, three, STORY)).getByTestId("match-submit").click();
  const s1 = wo.getByTestId("shipment-dialog");
  await expect(s1.getByTestId("eligibility-verdict")).toContainText("قابل ارسال");
  await expect(s1.getByTestId("conditions").locator('li:not([data-state="ok"])')).toHaveCount(0);
  await s1.getByTestId("shipment-pick").click();
  const p = wo.getByTestId("pick-dialog");
  await expect(p.getByTestId("pick-qty")).toHaveValue("3");
  await p.getByTestId("pick-qty").fill("2");
  await expect(p.getByTestId("pick-submit")).toBeDisabled(); // a line is picked completely or not at all
  await p.getByTestId("pick-qty").fill("3");
  await expectNoAxeViolations(wo);
  await shots9(wo, "pick-dialog", async () => { await expect(p.getByTestId("pick-submit")).toBeEnabled(); }, true);
  await p.getByTestId("pick-submit").press("Enter");
  await expect(p).toBeHidden();
  expect(await s1.evaluate((x) => x.contains(document.activeElement))).toBe(true); // the button that opened the pick is gone (REV-1932)
  await expect(s1.getByTestId("shipment-state")).toContainText("برداشت شد");
  await expect(s1.getByTestId("line-picks")).toContainText(A);
  await s1.getByTestId("shipment-depart").click();
  const e = wo.getByTestId("depart-dialog");
  await expectNoAxeViolations(wo);
  await shots9(wo, "depart-dialog", async () => { await expect(e.getByTestId("depart-submit")).toBeEnabled(); }, true);
  await e.getByTestId("depart-submit").click();
  await expect(s1.getByTestId("shipment-state")).toContainText("ارسال شد");
  await expect(s1.getByTestId("departure-warning")).toHaveCount(0); // the Rahkaran number is known
  await wo.getByTestId("shipment-close").click();
  await store(wo);
  await expect(wo.getByTestId("stock-row").filter({ hasText: seed.story })).toContainText("۷");
});

test("7 of 10: another day needs a reason; [simulated failure] the lost answer of the departure is repeated with the same key", async ({ browser }) => {
  const wo = await who("wo", browser);
  await go(wo);
  await (await match(wo, seven, STORY)).getByTestId("match-submit").click();
  const d = wo.getByTestId("shipment-dialog");
  await d.getByTestId("shipment-pick").click();
  await expect(wo.getByTestId("pick-qty")).toHaveValue("7");
  await wo.getByTestId("pick-submit").click();
  await expect(d.getByTestId("shipment-state")).toContainText("برداشت شد");
  await d.getByTestId("shipment-depart").click();
  const e = wo.getByTestId("depart-dialog");
  const seen = watch(wo);
  await e.getByTestId("depart-other").check();
  await e.getByTestId("depart-date").fill("1404/01/01"); // long before the document was matched
  await e.getByTestId("depart-time").fill("۱۰:۳۰");
  await expect(e.getByTestId("depart-submit")).toBeDisabled();
  await e.getByTestId("depart-late").fill("آزمون زمان اشتباه (ساختگی)");
  await shots9(wo, "depart-late", async () => { await expect(e.getByTestId("depart-submit")).toBeEnabled(); }, true);
  await e.getByTestId("depart-submit").click();
  await expect(e.getByTestId("action-error")).toBeVisible();
  await e.getByTestId("depart-now").check();
  let lose = true;
  await wo.route("**/dispatch/shipments/*/dispatch", async (route) => {
    if (!lose) return route.continue();
    lose = false;
    expect((await route.fetch()).status()).toBe(200); // the goods have left in the books
    return route.abort("connectionreset");
  });
  await e.getByTestId("depart-submit").click();
  await expect.poll(() => seen.length).toBe(2);
  await expect(e.getByTestId("depart-submit")).toBeEnabled();
  await e.getByTestId("depart-submit").click();
  await expect(d.getByTestId("replayed")).toBeVisible();
  await expect(d.getByTestId("shipment-state")).toContainText("ارسال شد");
  await wo.unroute("**/dispatch/shipments/*/dispatch");
  await expect.poll(() => seen.map((x) => x.status)).toEqual([400, null, 200]);
  expect(seen[1]?.key).toBe(seen[2]?.key);
  expect(seen[0]?.key).not.toBe(seen[1]?.key);
  // 10 of 10 have left once: the serial is closed and the store is empty
  await d.getByTestId("line-history").click();
  const h = wo.getByTestId("closeout-dialog");
  await expect(h.getByTestId("closeout-state")).toContainText("بسته است");
  await expect(h.getByTestId("closeout-outstanding")).toHaveText("۰");
  await expectNoAxeViolations(wo);
  await shots9(wo, "closeout", async () => { await expect(h.getByTestId("closeout-history")).toBeVisible(); }, true);
  await h.getByTestId("closeout-close").click();
  await wo.getByTestId("shipment-close").click();
  await store(wo);
  await expect(wo.getByTestId("stock-row").filter({ hasText: seed.story })).toHaveCount(0);
});

test("the customer takes 4, later one more and refuses 2: totals so far, and the return opens by itself", async ({ browser }) => {
  const co = await who("co", browser);
  await go(co);
  let d = await openShipment(co, three);
  await d.getByTestId("shipment-receipt").click();
  const r = co.getByTestId("receipt-dialog");
  const today = await co.evaluate(() => new Intl.DateTimeFormat("en-u-ca-persian-nu-latn", { timeZone: "Asia/Tehran", year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date()).filter((x) => ["year", "month", "day"].includes(x.type)).reduce<Record<string, string>>((a, x) => ({ ...a, [x.type]: x.value }), {}));
  const day = `${today.year ?? ""}/${today.month ?? ""}/${today.day ?? ""}`;
  await r.getByTestId("receipt-all").click();
  await r.getByTestId("receipt-date").fill(day);
  await r.getByTestId("receipt-submit").click();
  await expect(d.getByTestId("shipment-state")).toContainText("تحویل مشتری");
  await co.getByTestId("shipment-close").click();

  d = await openShipment(co, seven);
  await d.getByTestId("shipment-receipt").click();
  await r.getByTestId("receipt-received").fill("4");
  await expect(r.getByTestId("receipt-left")).toContainText("هنوز در راه: ۳");
  await r.getByTestId("receipt-date").fill(day);
  await r.getByTestId("receipt-name").fill("گیرنده ساختگی");
  await expectNoAxeViolations(co);
  await shots9(co, "receipt-dialog", async () => { await expect(r.getByTestId("receipt-submit")).toBeEnabled(); }, true);
  await r.getByTestId("receipt-submit").click();
  await expect(r).toBeHidden();
  await expect(d.getByTestId("shipment-receiver")).toContainText("*");
  await expect(d.getByTestId("shipment-receiver")).not.toContainText("گیرنده ساختگی");
  await d.getByTestId("shipment-receipt").click();
  await expect(r.getByTestId("receipt-received")).toHaveValue("4"); // what is recorded, not an empty form
  await r.getByTestId("receipt-received").fill("3");
  await expect(r.getByTestId("receipt-lower")).toBeVisible();
  await expect(r.getByTestId("receipt-name-lost")).toContainText("*"); // the recorded name does not stay by itself (REV-1923)
  await r.getByTestId("receipt-received").fill("5");
  await r.getByTestId("receipt-refused").fill("2");
  await shots9(co, "receipt-second", async () => { await expect(r.getByTestId("receipt-name-lost")).toBeVisible(); }, true);
  await r.getByTestId("receipt-date").fill(day);
  await r.getByTestId("receipt-submit").click();
  await expect(d.getByTestId("shipment-state")).toContainText("برگشت باز");
  const back = d.getByTestId("return-row");
  await expect(back).toContainText("پذیرفته نشد");
  refusal = (await back.getByTestId("return-open").innerText()).trim();
  await expectNoAxeViolations(co);
  await shots9(co, "return-pending", async () => { await expect(back).toBeVisible(); }, true);
  await d.getByTestId("shipment-close").click();
  await expect(co.getByTestId("alert-return")).toBeVisible();
});

test("the refused goods: counted into quarantine, not reconciled before the close, closed with what QC decided", async ({ browser }) => {
  const wo = await who("wo", browser);
  await go(wo);
  const open = wo.getByTestId("returns-panel").getByTestId("return-row").filter({ hasText: refusal });
  await open.getByTestId("return-open").click();
  const d = wo.getByTestId("return-dialog");
  await expect(d.getByTestId("receive-place").locator("option")).toHaveCount(2); // only quarantine
  await choose(d.getByTestId("receive-place"), Q);
  await d.getByTestId("receive-qty").fill("2");
  await expectNoAxeViolations(wo);
  await shots9(wo, "return-receive", async () => { await expect(d.getByTestId("receive-submit")).toBeEnabled(); }, true);
  await d.getByTestId("receive-submit").click();
  await expect(d.getByTestId("return-waits-qc")).toBeVisible();
  await wo.keyboard.press("Escape");

  const wm = await who("wm", browser);
  await go(wm);
  const x = await openShipment(wm, seven);
  await x.getByTestId("shipment-reconcile").click();
  await wm.getByTestId("reconcile-submit").click();
  await stepUp("wm");
  await expect(wm.getByTestId("reconcile-dialog").getByTestId("action-error")).toContainText("برگشت باز دارد");
  await shots9(wm, "reconcile-refused", async () => { await expect(wm.getByTestId("reconcile-dialog").getByTestId("action-error")).toBeVisible(); }, true);
  await wm.keyboard.press("Escape");

  decideReturn9(refusal, 1, 1);
  await go(wo);
  await expect(open).toContainText("QC تصمیم گرفت");
  await open.getByTestId("return-open").click();
  await expect(d.getByTestId("close-part")).toHaveCount(2);
  await expect(d.getByTestId("close-submit")).toBeDisabled(); // the good piece needs a storage
  await choose(d.getByTestId("close-place"), A);
  await expectNoAxeViolations(wo);
  await shots9(wo, "return-close", async () => { await expect(d.getByTestId("close-submit")).toBeEnabled(); }, true);
  await d.getByTestId("close-submit").click();
  await expect(d.getByTestId("return-state")).toContainText("بسته شد");
  await expect(d.getByTestId("return-outcomes")).toContainText("ضایعات: ۱");
  await wo.keyboard.press("Escape");
  await store(wo);
  await expect(wo.getByTestId("stock-row").filter({ hasText: seed.story })).toContainText(A);
});

test("a correction needs a reason and MFA; goods sent back after acceptance; reconcile; the serial is open again", async ({ browser }) => {
  const wm = await who("wm", browser);
  await go(wm);
  let d = await openShipment(wm, three);
  await d.getByTestId("shipment-correct").click();
  const r = wm.getByTestId("receipt-dialog");
  await r.getByTestId("receipt-received").fill("2");
  await r.getByTestId("receipt-lost").fill("1");
  await expect(r.getByTestId("receipt-submit")).toBeDisabled();
  await r.getByTestId("receipt-reason").fill("یک عدد در راه گم شد (ساختگی)");
  await shots9(wm, "receipt-correct", async () => { await expect(r.getByTestId("receipt-submit")).toBeEnabled(); }, true);
  await r.getByTestId("receipt-submit").click();
  await stepUp("wm");
  await expect(r).toBeHidden();
  await expect(d.getByTestId("line-lost")).toHaveText("۱");
  await expect(d.getByTestId("shipment-delivery")).toContainText("اصلاح‌شده");
  await wm.getByTestId("shipment-close").click();

  const co = await who("co", browser);
  await go(co);
  d = await openShipment(co, three);
  await d.getByTestId("shipment-return").click();
  const q = co.getByTestId("return-request-dialog");
  await q.getByTestId("return-origin").selectOption("AFTER_ACCEPTANCE");
  await q.getByTestId("return-qty").fill("3");
  await q.getByTestId("return-reason").fill("نقص بعد از تحویل (ساختگی)");
  await q.getByTestId("return-submit").click();
  await expect(q.getByTestId("action-error")).toContainText("از آنچه می‌تواند برگردد بیشتر است");
  await expectNoAxeViolations(co);
  await shots9(co, "return-request-refused", async () => { await q.getByTestId("action-error").scrollIntoViewIfNeeded(); }, true);
  await q.getByTestId("return-qty").fill("1");
  await q.getByTestId("return-submit").click();
  await expect(d.getByTestId("return-row")).toContainText("پس از تحویل");
  await d.getByTestId("return-open").click();
  await co.getByTestId("return-cancel").click();
  const c = co.getByTestId("return-cancel-dialog");
  await c.getByTestId("reason-input").fill("مشتری نگه داشت (ساختگی)");
  await c.getByTestId("reason-submit").click();
  await expect(co.getByTestId("return-state")).toContainText("لغو شد");

  await go(wm);
  for (const no of [three, seven]) {
    d = await openShipment(wm, no);
    await d.getByTestId("shipment-reconcile").click();
    await wm.getByTestId("reconcile-submit").click();
    await stepUp("wm");
    await expect(d.getByTestId("shipment-state")).toContainText("تسویه شد");
    await expect(d.getByTestId("shipment-correct")).toHaveCount(0);
    if (no === three) await wm.getByTestId("shipment-close").click();
  }
  await d.getByTestId("line-history").click();
  const h = wm.getByTestId("closeout-dialog");
  await expect(h.getByTestId("closeout-state")).toContainText("باز است");
  await expect(h.getByTestId("closeout-outstanding")).toHaveText("۳"); // 2 refused and 1 lost of 10
  await h.getByTestId("closeout-close").click();
  await wm.getByTestId("shipment-close").click();
  await expect(wm.getByTestId("open-commitment").filter({ hasText: seed.story })).toContainText("۷");
  await expectNoAxeViolations(wm);
  await shots9(wm, "after-story", async () => { await expect(wm.getByTestId("commitments-panel")).toBeVisible(); });
});

test("09.6: the order shows that a part has left, and its quantity cannot go below that", async ({ browser }) => {
  const co = await who("co", browser);
  await co.goto("/#/orders");
  await co.reload();
  await co.getByTestId("order-status-filter").selectOption("PARTIAL_FULFILLED");
  await expect(co.getByTestId("order-open")).toHaveCount(1); // only the order of the story has goods outside
  await shots9(co, "orders-partly-delivered", async () => { await expect(co.getByTestId("orders-table")).toContainText("تحویل بخشی"); });
  await co.getByTestId("order-open").click();
  await expect(co.getByTestId("order-status")).toContainText("تحویل بخشی");
  await expect(co.locator("main")).toContainText(seed.story);
  await expect(co.getByTestId("line-shipped")).toContainText("۷ ارسال‌شده · ۳ مانده");
  await shots9(co, "order-partly-delivered", async () => { await expect(co.getByTestId("order-request-change")).toBeVisible(); });
  await co.getByTestId("order-request-change").click();
  await co.getByTestId("change-kind").selectOption("QTY_CHANGE");
  await choose(co.getByTestId("change-line"), seed.story);
  await expect(co.getByTestId("change-new")).toContainText("کمترین تعداد مجاز ۷ است");
  await co.getByTestId("change-qty").fill("6"); // 7 of 10 have left and stayed away
  await co.getByTestId("change-reason").fill("کمتر از ارسال‌شده (ساختگی)");
  await co.getByTestId("change-submit").click();
  await expect(co.getByTestId("action-error")).toContainText("از آنچه از کارخانه خارج شده کمتر است");
  await expectNoAxeViolations(co);
  await shots9(co, "change-below-shipped", async () => { await co.getByTestId("action-error").scrollIntoViewIfNeeded(); });
});

test("a short final count opens a discrepancy; the manager closes it; a move between two places", async ({ browser }) => {
  const wo = await who("wo", browser);
  await store(wo);
  await wo.getByTestId("receive-new").click();
  const d = wo.getByTestId("receive-dialog");
  await choose(d.getByTestId("receive-release"), seed.short);
  await choose(d.getByTestId("receive-place"), A);
  await d.getByTestId("receive-qty").fill("7");
  await d.getByTestId("receive-final").check();
  await expect(d.getByTestId("receive-short")).toContainText("یک مغایرت باز می‌شود");
  await d.getByTestId("receive-submit").click();
  await expect(d).toBeHidden();
  await expect(wo.getByTestId("alert-discrepancy")).toContainText("۱ عدد اختلاف");
  await expect(wo.getByTestId("kpi-open_discrepancies")).toContainText("۱");
  await expectNoAxeViolations(wo);
  await shots9(wo, "store", async () => { await expect(wo.getByTestId("alert-discrepancy")).toBeVisible(); });

  const stock = wo.getByTestId("stock-row").filter({ hasText: seed.short });
  await stock.getByTestId("stock-move").click();
  const m = wo.getByTestId("move-dialog");
  await m.getByTestId("move-qty").fill("2");
  await choose(m.getByTestId("move-to"), B);
  await m.getByTestId("move-reason").fill("جای بیشتر (ساختگی)");
  await shots9(wo, "store-move", async () => { await expect(m.getByTestId("move-submit")).toBeEnabled(); }, true);
  await m.getByTestId("move-submit").click();
  await expect(m).toBeHidden();
  await expect(stock).toHaveCount(2);

  const wm = await who("wm", browser);
  await store(wm, "discrepancies");
  await wm.getByTestId("discrepancy-row").filter({ hasText: seed.short }).getByTestId("discrepancy-resolve").click();
  const r = wm.getByTestId("resolve-dialog");
  await r.getByTestId("resolve-how").selectOption("CONFIRMED_MISSING");
  await r.getByTestId("resolve-reason").fill("یک عدد کم است (ساختگی)");
  await expectNoAxeViolations(wm);
  await shots9(wm, "store-resolve", async () => { await expect(r.getByTestId("resolve-submit")).toBeEnabled(); }, true);
  await r.getByTestId("resolve-submit").click();
  await stepUp("wm");
  await expect(r).toBeHidden();
  await expect(wm.getByTestId("discrepancy-row").filter({ hasText: seed.short })).toContainText("کمبود تأیید شد");
});

test("blind count: no book quantity for the counters, not even after the submit; another person approves the difference", async ({ browser }) => {
  const wo = await who("wo", browser);
  await store(wo, "counts");
  const told: string[] = []; // REV-1924: what the browser of the counter is told while he counts
  await wo.getByTestId("count-new").click();
  const listen = (r: Response) => { if (r.url().includes("/api/v1/") && r.request().method() === "GET") void r.text().then((t) => told.push(`${r.url()} ${t}`)).catch(() => undefined); };
  wo.on("response", listen);
  await choose(wo.getByTestId("count-place"), B);
  await wo.getByTestId("count-start").click();
  const d = wo.getByTestId("count-dialog");
  await expect(d.getByTestId("count-empty")).toBeVisible();
  await expect(d.getByTestId("count-submit")).toBeDisabled();
  await choose(d.getByTestId("count-goods"), seed.short);
  await d.getByTestId("count-qty").fill("1");
  await d.getByTestId("count-add").click();
  await expect(d.getByTestId("count-line")).toHaveCount(1);
  await expect(d.getByTestId("count-expected")).toHaveCount(0);
  expect(told.some((t) => /\/fg\/counts\/[^/]+\/goods/.test(t))).toBe(true);
  expect(told.filter((t) => /\/fg\/(stock|receipts|ledger-entries|summary)|on_hand_qty/.test(t))).toEqual([]);
  wo.off("response", listen);
  await expectNoAxeViolations(wo);
  await shots9(wo, "count-blind", async () => { await expect(d.getByTestId("count-line")).toBeVisible(); }, true);
  await d.getByTestId("count-submit").click();
  await expect(d.getByTestId("count-expected")).toContainText("به شمارنده نشان داده نمی‌شود");
  await expect(d.getByTestId("count-waits")).toBeVisible();
  await shots9(wo, "count-submitted-counter", async () => { await expect(d.getByTestId("count-expected")).toBeVisible(); }, true);
  const wm = await who("wm", browser);
  await store(wm, "counts");
  await expect(wm.getByTestId("alert-count")).toContainText("۱ شمارش");
  await wm.getByTestId("count-open").first().click();
  const m = wm.getByTestId("count-dialog");
  await expect(m.getByTestId("count-expected")).toHaveText("۲");
  await expect(m.getByTestId("count-diff")).toContainText("۱ کسری");
  await expect(m.getByTestId("count-approve")).toBeDisabled();
  await m.getByTestId("count-reason").fill("یک عدد نبود (ساختگی)");
  await expectNoAxeViolations(wm);
  await shots9(wm, "count-decide", async () => { await expect(m.getByTestId("count-approve")).toBeEnabled(); }, true);
  await m.getByTestId("count-approve").click();
  await stepUp("wm");
  await expect(m.getByTestId("count-state")).toContainText("تأیید شد");
  await wm.keyboard.press("Escape");
  await wm.getByTestId("tab-ledger").click();
  await expect(wm.getByTestId("ledger-row").first()).toContainText("کسری در شمارش");
  await shots9(wm, "store-ledger", async () => { await expect(wm.getByTestId("ledger-row").first()).toBeVisible(); });
});

test("09.7b: who opened a count reads «پنهان» on both pages until the submit; somebody else reads the numbers", async ({ browser }) => {
  const HIDDEN = "در حال شمارش؛ موجودی تا پایان شمارش پنهان است";
  const wo = await who("wo", browser);
  await store(wo, "counts");
  await wo.getByTestId("count-new").click();
  await choose(wo.getByTestId("count-place"), A); // here lie goods of the short release
  await wo.getByTestId("count-start").click();
  const d = wo.getByTestId("count-dialog");
  await expect(d.getByTestId("count-empty")).toBeVisible();
  const no = /FC-\S+/.exec(await d.getByRole("heading").first().innerText())?.[0] ?? "";
  expect(no).not.toBe("");
  // page 26
  await store(wo);
  const mine = wo.getByTestId("stock-row").filter({ hasText: seed.short }).filter({ hasText: A });
  await expect(mine.getByTestId("qty-hidden")).toHaveCount(3);
  const note = wo.getByTestId("store-panel").getByTestId("hidden-by-count");
  await expect(note).toContainText(HIDDEN);
  await expect(note).toContainText(no);
  for (const k of ["receivable_qty", "dispatchable_qty"]) await expect(wo.getByTestId(`kpi-${k}`)).toContainText("پنهان");
  await expect(wo.getByTestId("receipts-panel").getByTestId("hidden-by-count")).toContainText(HIDDEN);
  await expectNoAxeViolations(wo);
  await shots9(wo, "store-hidden", async () => { await expect(mine.getByTestId("qty-hidden").first()).toBeVisible(); });
  await mine.getByTestId("stock-move").click();
  const m = wo.getByTestId("move-dialog");
  await expect(m.getByTestId("hidden-by-count")).toContainText(HIDDEN);
  await expectNoAxeViolations(wo);
  await shots9(wo, "store-move-hidden", async () => { await expect(m.getByTestId("hidden-by-count")).toBeVisible(); }, true);
  await wo.keyboard.press("Escape");
  // page 27
  await go(wo);
  const owed = wo.getByTestId("open-commitment").filter({ hasText: seed.short });
  await expect(owed.getByTestId("qty-hidden")).toHaveCount(1);
  await expect(wo.getByTestId("commitments-panel").getByTestId("hidden-by-count")).toContainText(HIDDEN);
  await expectNoAxeViolations(wo);
  await shots9(wo, "dispatch-hidden", async () => { await expect(owed.getByTestId("qty-hidden")).toBeVisible(); });
  // somebody who has no hand in the count
  const wm = await who("wm", browser);
  await store(wm);
  await expect(wm.getByTestId("stock-row").filter({ hasText: seed.short }).first()).toBeVisible();
  await expect(wm.getByTestId("qty-hidden")).toHaveCount(0);
  // after the submit the counter reads them again
  await store(wo, "counts");
  await wo.getByTestId("count-row").filter({ hasText: no }).getByTestId("count-open").click();
  await choose(d.getByTestId("count-goods"), seed.short);
  await d.getByTestId("count-qty").fill("5");
  await d.getByTestId("count-add").click();
  await expect(d.getByTestId("count-line")).toHaveCount(1);
  await d.getByTestId("count-submit").click();
  await expect(d.getByTestId("count-waits")).toBeVisible();
  await store(wo);
  await expect(mine).toBeVisible();
  await expect(wo.getByTestId("qty-hidden")).toHaveCount(0);
  // 09.7d: a count that was started by mistake is cancelled by its starter, and the numbers are back at once
  await store(wo, "counts");
  await wo.getByTestId("count-new").click();
  await choose(wo.getByTestId("count-place"), A);
  await wo.getByTestId("count-start").click();
  await expect(d.getByTestId("count-empty")).toBeVisible();
  const wrong = /FC-\S+/.exec(await d.getByRole("heading").first().innerText())?.[0] ?? "";
  expect(wrong).not.toBe("");
  await store(wm, "counts");
  await wm.getByTestId("count-row").filter({ hasText: wrong }).getByTestId("count-open").click();
  await expect(wm.getByTestId("count-dialog").getByTestId("count-empty")).toBeVisible();
  await expect(wm.getByTestId("count-cancel")).toHaveCount(0); // not his count
  await d.getByTestId("count-cancel").click();
  await expect(d.getByTestId("count-cancel-submit")).toBeDisabled();
  await d.getByTestId("count-cancel-reason").fill("محل اشتباه انتخاب شد (ساختگی)");
  await expectNoAxeViolations(wo);
  await shots9(wo, "count-cancel", async () => { await expect(d.getByTestId("count-cancel-submit")).toBeEnabled(); }, true);
  await d.getByTestId("count-cancel-submit").click();
  await expect(d.getByTestId("count-state")).toContainText("لغو شد");
  await expect(d.getByTestId("count-cancelled")).toContainText("محل اشتباه انتخاب شد");
  await expectNoAxeViolations(wo);
  await shots9(wo, "count-cancelled", async () => { await expect(d.getByTestId("count-cancelled")).toBeVisible(); }, true);
  await store(wo);
  await expect(mine).toBeVisible();
  await expect(wo.getByTestId("qty-hidden")).toHaveCount(0);
});

test("a plan for more than the store can give says so", async ({ browser }) => {
  const co = await who("co", browser);
  await go(co);
  const no = await plan(co, seed.short, "9");
  const d = await openShipment(co, no);
  await expect(d.getByTestId("findings")).toContainText("کالای آزاد در انبار نیست");
  await expect(d.getByTestId("conditions").locator('[data-code="STOCK"]')).toHaveAttribute("data-state", "broken");
  await co.getByTestId("shipment-close").click();
  await expect(co.getByTestId("precheck-conditions").locator('[data-code="STOCK"]')).toHaveAttribute("data-state", "broken");
});

test("[simulated failure] store: figures that did not arrive are «—», offline is said", async ({ browser }) => {
  const wo = await who("wo", browser);
  await wo.route("**/api/v1/fg/summary", (route) => route.fulfill({ status: 503, contentType: "application/problem+json", body: JSON.stringify({ type: "about:blank", title: "simulated", status: 503, code: "SERVICE_UNAVAILABLE", message_fa: "سرویس در دسترس نیست (شبیه‌سازی).", request_id: "11111111-2222-4333-8444-555555555555", errors: [] }) }));
  await wo.goto("/#/fg/store");
  await wo.reload();
  await expect(wo.getByTestId("alerts-failed")).toBeVisible({ timeout: 30_000 });
  await expect(wo.getByTestId("kpi-receivable_qty")).toContainText("—");
  await expect(wo.getByTestId("ring")).toContainText("—");
  await shots9(wo, "store-error", async () => { await expect(wo.getByTestId("alerts-failed")).toBeVisible(); });
  await wo.unroute("**/api/v1/fg/summary");
  await wo.context().setOffline(true);
  await expect(wo.getByTestId("offline-banner")).toBeVisible();
  await shots9(wo, "store-offline", async () => { await expect(wo.getByTestId("offline-banner")).toBeVisible(); });
  await wo.context().setOffline(false);
});
