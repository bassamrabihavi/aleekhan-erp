// PHASE_08 / 08.5 E2E, page 25 on the real stack (Django, PostgreSQL, Vite), SYNTHETIC data of phase08qc-seed.ts only:
//   QC-01 the inspector starts with the standard of the customer, records, proposes grades and submits; he decides nothing;
//         the quality manager splits the counted pieces into good, rework, held and scrap (MFA)
//   QC-02 a grade below the order is marked and needs the approved permit
//   QC-03 a critical defect: nothing is released, the case is compulsory; the inspector opens it
//   QC-04 a release is put on hold and lifted by another manager, then withdrawn; a decision is reversed only with a file
//   QC-05 returned goods are inspected and decided; rework and scrap of a return that the store does not know are refused
//   QC-06 tools of the page, keyboard, a role that reads nothing here
import path from "node:path";

import { expect, test, type Locator, type Page } from "@playwright/test";

import { SCREENSHOT_DIR, VIEWPORTS } from "./env";
import { answerStepUp, expectNoAxeViolations } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { bringFile } from "./phase08-seed";
import { seedQc, type Piece8, type SeedQc, type WhoQc, type WorldQc } from "./phase08qc-seed";

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);
test.use({ actionTimeout: 15_000 });

const RUN = Date.now().toString(36).slice(-5);
let seed: SeedQc;
let wq: WorldQc;
const s: Partial<Record<WhoQc, Session>> = {};

test.beforeAll(() => {
  seed = seedQc(RUN);
  wq = seed.wq;
});
test.afterAll(async () => {
  for (const x of Object.values(s)) await x.ctx.close();
});

async function qcPage(k: WhoQc, browser: Parameters<typeof login>[0], all = false): Promise<Page> {
  s[k] ??= await login(browser, seed.people[k]);
  const p = s[k].page;
  await p.goto("/#/qa/products");
  await p.reload();
  await expect(p.getByTestId("qc-row").first()).toBeVisible({ timeout: 30_000 });
  if (all) await p.getByTestId("status-filter").selectOption("all");
  await expect(p.locator(".state--loading")).toHaveCount(0, { timeout: 30_000 });
  return p;
}
/** The inspector may not read batches: he sees the short id of a serial instead of its number. */
const nameOf = (k: WhoQc, x: Piece8): string => (k === "ins" ? x.serial_id.slice(0, 8) : x.serial_no);
const row = (p: Page, k: WhoQc, x: Piece8): Locator => p.getByTestId("qc-row").filter({ hasText: nameOf(k, x) });
async function openGoods(p: Page, k: WhoQc, x: Piece8): Promise<Locator> {
  await row(p, k, x).getByTestId("qc-open").click();
  const d = p.getByTestId("submission-dialog");
  await expect(d.getByTestId("submission-facts")).toBeVisible();
  await expect(d.locator(".state--loading")).toHaveCount(0);
  return d;
}
async function openInspection(p: Page, from: Locator): Promise<Locator> {
  await from.getByTestId("inspection-open").first().click();
  return ready(p);
}
async function ready(p: Page): Promise<Locator> {
  const i = p.getByTestId("inspection-dialog");
  await expect(i.getByTestId("inspection-summary")).toBeVisible();
  await expect(i.locator(".state--loading")).toHaveCount(0);
  return i;
}
async function measure(i: Locator): Promise<void> {
  await i.getByTestId("measurement-characteristic").selectOption({ label: "پهنای ساختگی" });
  await i.getByTestId("measurement-value").fill("۲");
  await i.getByTestId("measurement-submit").click();
  await expect(i.getByTestId("measurement-row")).toHaveCount(1);
  await i.getByTestId("measurement-characteristic").selectOption({ label: "ظاهر ساختگی" });
  await i.getByTestId("measurement-value").selectOption("CONFORMING");
  await i.getByTestId("measurement-submit").click();
  await expect(i.getByTestId("measurement-row")).toHaveCount(2);
}
async function submit(i: Locator, n: string): Promise<void> {
  await i.getByTestId("submission-quantity").fill(n);
  await i.getByTestId("submission-note").fill("یادداشت ساختگی بازرس");
  await i.getByTestId("submission-submit").click();
  await expect(i.getByTestId("inspection-waits")).toBeVisible();
}
const part = (i: Locator, label: string): Locator => i.getByTestId("split").getByRole("textbox", { name: label, exact: true });
async function decide(p: Page, i: Locator, who: WhoQc = "qm"): Promise<void> {
  await i.getByTestId("decision-note").fill("یادداشت ساختگی تصمیم");
  await i.getByTestId("decision-submit").click();
  await answerStepUp(p, (s[who] as Session).totp, 4000);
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

test("QC-01: inspection with the customer's standard, proposal, submission and the split of the manager (MFA)", async ({ browser }) => {
  const ins = await qcPage("ins", browser);
  await shots(ins, "products");
  await expectNoAxeViolations(ins);
  const d = await openGoods(ins, "ins", wq.waiting);
  await expect(d.getByTestId("submission-no-inspection")).toBeVisible();
  await d.getByTestId("start-standard").selectOption(wq.waiting.spec);
  await d.getByTestId("inspection-start").click();
  const i = await ready(ins);
  await measure(i);
  await i.getByTestId("defect-code").selectOption(wq.minor_defect_id);
  await i.getByTestId("defect-quantity").fill("1");
  await i.getByTestId("defect-submit").click();
  await expect(i.getByTestId("defect-row")).toHaveCount(1);
  await i.locator('[data-testid="proposal-qty"][data-grade="A+"]').fill("۶");
  await i.locator('[data-testid="proposal-qty"][data-grade="B"]').fill("1");
  await i.getByTestId("proposal-submit").click();
  await expect(i.getByTestId("proposal-row")).toHaveCount(2);
  await expect(i.getByTestId("grade-lower")).toHaveCount(1); // the order asks for A
  await shots(ins, "product-inspection");
  await expectNoAxeViolations(ins);
  await submit(i, "10");
  await expect(i.getByTestId("decision")).toHaveCount(0);

  const qm = await qcPage("qm", browser);
  const m = await openGoods(qm, "qm", wq.waiting);
  const e = await openInspection(qm, m);
  await part(e, "سالم، گرید A+").fill("6");
  await part(e, "بازکاری").fill("2");
  await part(e, "نگه‌داری").fill("1");
  await part(e, "ضایعات").fill("۲");
  await expect(e.getByTestId("decision-sum")).toContainText("بیشتر");
  await expect(e.getByTestId("decision-submit")).toBeDisabled();
  await part(e, "ضایعات").fill("۱");
  await shots(qm, "product-decision");
  await expectNoAxeViolations(qm);
  await decide(qm, e);
  await expect(e.getByTestId("decision-line")).toHaveCount(4);
  await qm.keyboard.press("Escape");
  await expect(m.getByTestId("submission-facts")).toContainText("۶ عدد");
  await qm.keyboard.press("Escape");
  await expect(row(qm, "qm", wq.waiting).getByTestId("qc-row-state")).toHaveText("نگه‌داشته");
});

test("QC-02: a grade below the order is marked and needs the approved permit", async ({ browser }) => {
  const qm = await qcPage("qm", browser);
  const i = await openInspection(qm, await openGoods(qm, "qm", wq.lower));
  await expect(i.getByTestId("inspection-summary")).toContainText("A+");
  await i.getByTestId("decision-take-proposal").click();
  await expect(part(i, "سالم، گرید A")).toHaveValue("4");
  await expect(i.getByTestId("split-lower").first()).toBeVisible();
  await i.getByTestId("decision-note").fill("یادداشت ساختگی");
  await expect(i.getByTestId("decision-submit")).toBeDisabled();
  await i.getByTestId("split-permit").selectOption({ index: 1 });
  await shots(qm, "product-lower-grade");
  await decide(qm, i);
  await expect(i.getByTestId("decision-line")).toHaveCount(2);
  await expect(i.getByTestId("decision-made").getByTestId("grade-lower")).toHaveCount(1);
  await qm.keyboard.press("Escape");
  await qm.keyboard.press("Escape");
  await expect(qm.getByTestId("qc-alert-lower")).toHaveCount(1);
  await expect(qm.getByTestId("kpi-qc-lower")).toContainText("۴");
});

test("QC-03: after a critical defect nothing is released and the case is compulsory", async ({ browser }) => {
  const qm = await qcPage("qm", browser);
  const i = await openInspection(qm, await openGoods(qm, "qm", wq.critical));
  await expect(i.getByTestId("split-no-good")).toBeVisible();
  await expect(i.getByTestId("split").getByRole("textbox", { name: /سالم/ })).toHaveCount(0);
  await part(i, "ضایعات").fill("10");
  await i.getByTestId("decision-note").fill("یادداشت ساختگی");
  await expect(i.getByTestId("decision-submit")).toBeDisabled();
  await expect(i).toContainText("هنوز پرونده بازی برای این کالا نیست");

  const ins = await qcPage("ins", browser);
  const d = await openGoods(ins, "ins", wq.critical);
  await d.getByTestId("case-new").click();
  const c = ins.getByTestId("case-dialog");
  await c.getByTestId("case-severity").selectOption("CRITICAL");
  await c.getByTestId("case-title").fill("شکستگی ساختگی");
  await c.getByTestId("case-text").fill("شرح ساختگی پرونده");
  await c.getByTestId("case-submit").click();
  await expect(d.getByTestId("case-row")).toContainText("شکستگی ساختگی");

  const m = await qcPage("qm", browser);
  const e = await openInspection(m, await openGoods(m, "qm", wq.critical));
  await part(e, "ضایعات").fill("10");
  await e.getByTestId("decision-case").selectOption({ index: 1 });
  await decide(m, e);
  await expect(e.getByTestId("decision-line")).toHaveCount(1);
});

test("QC-04: hold, lift by another person, withdrawal, and a reversal that asks for a file", async ({ browser }) => {
  const qm = await qcPage("qm", browser, true);
  const d = await openGoods(qm, "qm", wq.released);
  await d.getByTestId("submission-release").click();
  const r = qm.getByTestId("release-dialog");
  await r.getByTestId("release-hold").click();
  const h = qm.getByTestId("product-hold-dialog");
  await h.getByTestId("why").fill("دلیل ساختگی توقف");
  await h.getByTestId("product-hold-dialog-submit").click();
  await answerStepUp(qm, (s.qm as Session).totp, 4000);
  await expect(r.getByTestId("release-state")).toHaveText("متوقف");
  await expect(r.getByTestId("release-lift-mine")).toBeDisabled();
  await shots(qm, "product-release");
  await expectNoAxeViolations(qm);

  const q2 = await qcPage("qm2", browser, true);
  await expect(q2.getByTestId("qc-alert-hold")).toHaveCount(1);
  await q2.getByTestId("qc-alert-hold").getByRole("button").click();
  const r2 = q2.getByTestId("release-dialog");
  await r2.getByTestId("release-lift").click();
  const l = q2.getByTestId("product-lift-dialog");
  await l.getByTestId("why").fill("یادداشت ساختگی");
  await l.getByTestId("product-lift-dialog-submit").click();
  await answerStepUp(q2, (s.qm2 as Session).totp, 4000);
  await expect(r2.getByTestId("release-state")).toHaveText("ترخیص‌شده");
  await q2.keyboard.press("Escape");

  // a release that was not received yet is withdrawn with a reason; the goods have no decision again
  const low = await openGoods(q2, "qm2", wq.lower);
  await low.getByTestId("submission-release").first().click();
  await r2.getByTestId("release-withdraw").click();
  const w = q2.getByTestId("withdraw-dialog");
  await w.getByRole("textbox").fill("دلیل ساختگی پس‌گرفتن");
  await w.locator('button[type="submit"]').click();
  await answerStepUp(q2, (s.qm2 as Session).totp, 4000);
  await expect(r2.getByTestId("release-state")).toHaveText("پس‌گرفته‌شده");
  await q2.keyboard.press("Escape");
  await q2.keyboard.press("Escape");

  // a decision goes back only with a file, which the manager brings himself (DEC-169)
  const inspection = await openInspection(q2, await openGoods(q2, "qm2", wq.released));
  await inspection.getByTestId("decision-reverse").click();
  const back = q2.getByTestId("reverse-dialog");
  await back.getByTestId("reverse-reason").fill("دلیل ساختگی برگشت");
  await expect(back.getByTestId("reverse-submit")).toBeDisabled();
  await expect(back).toContainText("فایلی برای این سند ثبت نشده است");
  await bringFile(back, "syn-reversal.png");
  await back.getByTestId("evidence-file").check();
  await back.getByTestId("reverse-submit").click();
  await answerStepUp(q2, (s.qm2 as Session).totp, 4000);
  await expect(inspection.getByTestId("decision-reversed")).toBeVisible();
});

test("QC-05: returned goods are inspected and decided", async ({ browser }) => {
  const ins = await qcPage("ins", browser);
  await ins.getByTestId("return-open").first().click();
  const d = ins.getByTestId("return-dialog");
  await d.getByTestId("start-standard").selectOption(wq.returned.spec);
  await d.getByTestId("inspection-start").click();
  const i = await ready(ins);
  await measure(i);
  await submit(i, "2");

  const qm = await qcPage("qm", browser);
  await qm.getByTestId("return-open").first().click();
  await qm.getByTestId("return-dialog").getByTestId("return-inspection").click();
  const e = await ready(qm);
  await part(e, "سالم، گرید A+").fill("1");
  await e.getByTestId("decision-note").fill("یادداشت ساختگی");
  await expect(e.getByTestId("decision-submit")).toBeDisabled(); // every counted piece gets an answer
  await part(e, "ضایعات").fill("1");
  await e.getByTestId("decision-scrap").check();
  await shots(qm, "product-return");
  await decide(qm, e);
  // rework and scrap of returned goods go through the store of finished goods (PHASE_09). The return of this seed exists in
  // Quality only, the store does not know it: the server refuses. Goods that are good again are released
  await expect(e.getByTestId("action-error")).toContainText("نامعتبر است");
  await part(e, "ضایعات").fill("");
  await part(e, "سالم، گرید A+").fill("2");
  await decide(qm, e);
  await expect(e.getByTestId("decision-made")).toBeVisible();
});

test("QC-06: the tools of the page, the keyboard and a role without quality rights", async ({ browser }) => {
  const ins = await qcPage("ins", browser);
  await ins.getByTestId("qc-sample").focus();
  await ins.keyboard.press("Enter");
  await expect(ins.getByTestId("qc-pick-row").first()).toBeVisible();
  const open = await ins.getByTestId("qc-pick-row").count(); // one of this file, one more when phase08ncr.spec.ts ran before it
  await ins.keyboard.press("Escape");
  await ins.getByTestId("qc-check").click();
  await expect(ins.getByTestId("qc-check-drafts")).toHaveText(open.toLocaleString("fa-IR"));
  await expectNoAxeViolations(ins);
  await ins.keyboard.press("Escape");
  await ins.getByTestId("qc-history").click();
  await expect(ins.getByTestId("qc-history-dialog").locator("time").first()).toBeVisible();
  await ins.keyboard.press("Escape");
  const qm = await qcPage("qm", browser);
  await expect(qm.getByTestId("qc-inspect-disabled")).toBeDisabled();
  await expect(qm.getByTestId("qc-sample-disabled")).toBeDisabled();

  s.viewer = await login(browser, seed.people.viewer);
  await s.viewer.page.goto("/#/qa/products");
  await expect(s.viewer.page.getByTestId("qc-page")).toBeVisible();
  await expect(s.viewer.page.getByTestId("qc-table")).toHaveCount(0);
});
