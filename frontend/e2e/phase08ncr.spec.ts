// PHASE_08 / 08.5d E2E, page 50 on the real stack (Django, PostgreSQL, Vite), SYNTHETIC data of phase08ncr-seed.ts only:
//   NC-01 a case goes through all its steps: the inspector writes, one manager approves, another person checks, verifies, closes
//   NC-02 who carried out an action gets the reason instead of the button (DEC-147)
//   NC-03 a permit: request, consent of the customer as a file, both approvals (two people), revoking (DEC-019 Q6)
//   NC-04 a critical defect on page 25 leads to the case and back to the waiting decision
//   NC-05 what the commercial manager and a role without quality rights see
import path from "node:path";

import { expect, test, type Locator, type Page } from "@playwright/test";

import { SCREENSHOT_DIR, VIEWPORTS } from "./env";
import { answerStepUp, expectNoAxeViolations } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { bringFile } from "./phase08-seed";
import { seed50, type Seed50, type Who50 } from "./phase08ncr-seed";

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);
test.use({ actionTimeout: 15_000 });

const RUN = Date.now().toString(36).slice(-5);
let seed: Seed50;
const s: Partial<Record<Who50, Session>> = {};

test.beforeAll(() => { seed = seed50(RUN); });
test.afterAll(async () => {
  for (const x of Object.values(s)) await x.ctx.close();
});

async function page50(k: Who50, browser: Parameters<typeof login>[0], all = false): Promise<Page> {
  s[k] ??= await login(browser, seed.people[k]);
  const p = s[k].page;
  await p.goto("/#/qa/nonconformity");
  await p.reload();
  await expect(p.getByTestId("page-nonconformity")).toBeVisible({ timeout: 30_000 });
  await expect(p.locator(".state--loading")).toHaveCount(0, { timeout: 30_000 });
  if (all) await p.getByTestId("ncr-filter").getByRole("button", { name: /همه/ }).click();
  return p;
}
async function openCase(p: Page, no: string): Promise<Locator> {
  await p.getByTestId("ncr-row").filter({ hasText: no }).getByTestId("ncr-open").click();
  const d = p.getByTestId("ncr-dialog");
  await expect(d.getByTestId("case-next")).toBeVisible();
  await expect(d.locator(".state--loading")).toHaveCount(0);
  return d;
}
/** Writes the text, brings and ticks a file when the step asks for one, sends and answers the second factor. */
async function work(p: Page, k: Who50, file?: string, before?: (w: Locator) => Promise<void>): Promise<void> {
  const w = p.getByTestId("step-dialog");
  await w.getByTestId("step-text").fill("متن ساختگی این قدم");
  if (file) await w.getByTestId("evidence").locator("label").filter({ hasText: file }).getByRole("checkbox").check();
  await before?.(w);
  await w.getByTestId("step-submit").click();
  await answerStepUp(p, (s[k] as Session).totp, 2500);
  await expect(w).toHaveCount(0);
}
async function shots(p: Page, name: string): Promise<void> {
  for (const vp of VIEWPORTS) {
    await p.setViewportSize({ width: vp.width, height: vp.height });
    await expect(p.locator(".state--loading")).toHaveCount(0);
    await p.evaluate(() => document.fonts.ready);
    await p.waitForTimeout(400); // the side menu slides when the width changes
    expect(await p.evaluate(() => document.documentElement.scrollWidth), `${name} at ${String(vp.width)}`).toBeLessThanOrEqual(vp.width);
    await p.evaluate(() => { window.scrollTo(0, 0); });
    await p.screenshot({ path: path.join(SCREENSHOT_DIR, `phase08-${name}-${vp.name}.png`), fullPage: true });
  }
  await p.setViewportSize({ width: 1440, height: 900 });
  await p.waitForTimeout(400);
}

test("NC-01: a case from its opening to its closing, by the people who may do each step", async ({ browser }) => {
  const ins = await page50("ins", browser);
  await shots(ins, "nonconformity");
  await expectNoAxeViolations(ins);
  await ins.getByTestId("ncr-new").click();
  const c = ins.getByTestId("case-dialog");
  await expect(c.getByTestId("case-goods")).toContainText(`سریال ${seed.wq.waiting.serial_no}`); // the number, not the short id (DEC-189)
  await c.getByTestId("case-goods").selectOption(seed.wq.waiting.serial_id);
  await c.getByTestId("case-severity").selectOption("MAJOR");
  await c.getByTestId("case-title").fill("لبه ناهموار ساختگی");
  await c.getByTestId("case-text").fill("شرح ساختگی پرونده تازه");
  await c.getByTestId("case-submit").click();
  const d = ins.getByTestId("ncr-dialog");
  await expect(d).toContainText("لبه ناهموار ساختگی");
  const no = ((await d.getByRole("heading").first().textContent()) ?? "").replace("پرونده", "").trim();

  await d.getByTestId("case-do").click();
  await ins.getByTestId("contain-reason").fill("کالا جدا نگه داشته شد");
  await work(ins, "ins");
  await expect(d.getByTestId("ncr-state")).toHaveText("مهارشده");
  await d.getByTestId("case-do").click();
  await work(ins, "ins");
  await d.getByTestId("case-do").click();
  const a = ins.getByTestId("step-dialog");
  await expect(a.getByTestId("action-owner")).toContainText("مسئول اقدام: شما");
  await a.getByTestId("action-text").fill("تنظیم ساختگی دستگاه");
  await a.getByTestId("step-submit").click();
  await expect(a).toHaveCount(0);
  await expect(d.getByTestId("action-row")).toHaveCount(1);
  await expect(d.getByTestId("case-why")).toContainText("مدیر کیفیت");
  await shots(ins, "ncr-case");
  await expectNoAxeViolations(ins);

  const qm = await page50("qm", browser);
  const m = await openCase(qm, no);
  await m.getByTestId("case-do").click();
  await work(qm, "qm");

  await ins.reload();
  const i = await openCase(ins, no);
  await bringFile(i, "syn-done.png");
  await i.getByTestId("action-complete").click();
  await work(ins, "ins", "syn-done.png");
  await expect(i.getByTestId("action-row")).toContainText("اثر بررسی نشده");

  const q2 = await page50("qm2", browser);
  const v = await openCase(q2, no);
  await bringFile(v, "syn-check.png");
  await v.getByTestId("action-check").click();
  await work(q2, "qm2", "syn-check.png", async (w) => { await w.getByTestId("check-EFFECTIVE").check(); });
  await v.getByTestId("case-do").click();
  await work(q2, "qm2", "syn-check.png");
  await v.getByTestId("case-do").click();
  const w = q2.getByTestId("step-dialog");
  await w.getByTestId("step-text").fill("یادداشت ساختگی");
  await expect(w.getByTestId("step-submit")).toBeDisabled();
  await work(q2, "qm2", "syn-check.png", async (x) => { await x.getByTestId("close-acknowledged").check(); });
  await expect(v.getByTestId("ncr-state")).toHaveText("بسته");
  await expect(v.getByTestId("evidence-upload")).toHaveCount(0);
});

test("NC-02: who carried out the action does not judge it; another manager does", async ({ browser }) => {
  const qm = await page50("qm", browser);
  const d = await openCase(qm, seed.w50.own_no);
  await expect(d.getByTestId("case-why")).toBeVisible();
  await expect(d.getByTestId("action-check")).toHaveCount(0);
  await expect(d.getByTestId("case-do")).toHaveCount(0);
  const q2 = await page50("qm2", browser);
  await expect((await openCase(q2, seed.w50.own_no)).getByTestId("action-check")).toBeVisible();
  const all = await page50("qm2", browser, true);
  const closed = await openCase(all, seed.w50.closed_no);
  await expect(closed.getByTestId("ncr-state")).toHaveText("بسته");
  await expect(closed.getByTestId("case-do")).toHaveCount(0);
});

test("NC-03: a permit with the consent of the customer, two approvals and the revoking", async ({ browser }) => {
  const ins = await page50("ins", browser);
  await expect(ins.getByTestId("request-serial")).toContainText(seed.wq.waiting.serial_no);
  await ins.getByTestId("request-serial").selectOption(seed.wq.waiting.serial_id);
  await ins.getByTestId("request-quantity").fill("۲");
  await ins.getByTestId("request-open").click();
  const f = ins.getByTestId("permit-form");
  await expect(f.getByTestId("permit-required")).not.toHaveText("");
  await f.getByTestId("permit-grade").selectOption({ index: 1 });
  await f.getByTestId("permit-standard").selectOption(seed.wq.waiting.spec);
  await f.getByTestId("permit-to").fill("1420/01/15");
  await f.getByTestId("permit-why").fill("دلیل ساختگی درخواست");
  await expect(f.getByTestId("permit-save")).toBeEnabled();
  await shots(ins, "permit-request");
  await f.getByTestId("permit-save").click();
  await answerStepUp(ins, (s.ins as Session).totp, 2500);
  const d = ins.getByTestId("permit-dialog");
  await expect(d.getByTestId("permit-state")).toBeVisible();
  const no = ((await d.getByRole("heading").first().textContent()) ?? "").replace("مجوز انحراف", "").trim();
  await d.getByTestId("permit-send-note").fill("یادداشت ساختگی");
  await expect(d.getByTestId("permit-submit")).toBeDisabled();
  await bringFile(d, "syn-consent.png");
  await d.getByTestId("permit-consent-set").click();
  await expect(d.getByTestId("permit-consent-state")).toContainText("ثبت شده است");
  await d.getByTestId("permit-submit").click();
  await expect(d.getByTestId("permit-missing")).toHaveCount(2);
  await expect(d.getByTestId("evidence-upload")).toHaveCount(0);

  for (const k of ["qm", "cm"] as const) {
    const p = await page50(k, browser);
    await p.getByTestId("permit-row").filter({ hasText: no }).getByTestId("permit-open").click();
    const e = p.getByTestId("permit-dialog");
    await e.getByTestId("permit-note").fill("تأیید ساختگی");
    await e.getByTestId("permit-approve-submit").click();
    await answerStepUp(p, (s[k] as Session).totp, 4000);
    await expect(e.getByTestId("permit-missing")).toHaveCount(k === "qm" ? 1 : 0);
  }
  const cm = (s.cm as Session).page;
  await expect(cm.getByTestId("permit-facts")).toContainText("۲ عدد");
  await shots(cm, "permit");
  await expectNoAxeViolations(cm);

  const qm = await page50("qm", browser);
  await qm.getByTestId("permit-filter").getByRole("button", { name: /همه/ }).click(); // approved: waits for nobody
  await qm.getByTestId("permit-row").filter({ hasText: no }).getByTestId("permit-open").click();
  const r = qm.getByTestId("permit-dialog");
  await r.getByTestId("permit-revoke").click();
  const reason = qm.getByRole("dialog", { name: "لغو مجوز" });
  await reason.getByRole("textbox").fill("دلیل ساختگی لغو");
  await reason.getByRole("button", { name: "لغو مجوز" }).click();
  await answerStepUp(qm, (s.qm as Session).totp, 4000);
  await expect(r.getByTestId("permit-state")).toHaveText("لغو شد");
  await expect(r.getByTestId("permit-revoke")).toHaveCount(0);
});

test("NC-04: from a critical defect on page 25 to the case and back to the decision", async ({ browser }) => {
  const ins = await page50("ins", browser);
  await ins.goto("/#/qa/products");
  await ins.getByTestId("qc-row").filter({ hasText: seed.wq.critical.serial_no }).getByTestId("qc-open").click();
  await ins.getByTestId("submission-dialog").getByTestId("inspection-open").first().click();
  const i = ins.getByTestId("inspection-dialog");
  await i.getByTestId("critical-case-new").click();
  const c = ins.getByTestId("case-dialog");
  await expect(c.getByTestId("case-severity")).toHaveValue("CRITICAL");
  await c.getByTestId("case-title").fill("شکستگی ساختگی");
  await c.getByTestId("case-text").fill("شرح ساختگی پرونده");
  await c.getByTestId("case-submit").click();
  await i.getByTestId("critical-case-link").click();
  const d = ins.getByTestId("ncr-dialog");
  await expect(d).toContainText("شکستگی ساختگی");
  await d.getByTestId("case-back-link").click();
  await expect(ins.getByTestId("inspection-dialog").getByTestId("critical-case-link")).toBeVisible();
});

test("NC-05: the commercial manager sees permits only; the keyboard; a role without quality rights sees nothing", async ({ browser }) => {
  const cm = await page50("cm", browser);
  await expect(cm.getByTestId("cases-denied")).toBeVisible();
  await expect(cm.getByTestId("permits-list")).toBeVisible();
  await expect(cm.getByTestId("ncr-new-disabled")).toBeDisabled();
  await expect(cm.getByTestId("request-disabled")).toBeDisabled();
  await expectNoAxeViolations(cm);

  const ins = await page50("ins", browser);
  await ins.getByTestId("ncr-open").first().focus();
  await ins.keyboard.press("Enter");
  await expect(ins.getByTestId("ncr-dialog")).toBeVisible();
  await ins.keyboard.press("Escape");
  await expect(ins.getByTestId("ncr-dialog")).toHaveCount(0);

  const v = await page50("viewer", browser);
  await expect(v.getByTestId("ncr-table")).toHaveCount(0);
  await expect(v.getByTestId("permits-list")).toHaveCount(0);
});
