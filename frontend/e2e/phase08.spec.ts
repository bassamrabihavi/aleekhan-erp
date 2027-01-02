// PHASE_08 / 08.5 E2E, page 24 on the real stack (Django, PostgreSQL, Vite), SYNTHETIC data of phase08-seed.ts only:
//   QM-01 release with a standard: start, value, correction, visual result, minor defect, file, submission; the inspector
//         decides nothing; the quality manager reads a refusal in Persian, then releases with MFA; the lot is free
//   QM-02 critical defect: no decision without a case; the inspector opens it; the lot is rejected with that case
//   QM-03 a material without a standard: written result, reason, the mark «بدون استاندارد» on the page
//   QM-04 the lot dialog waits while an inspection is open; the viewer starts nothing; keyboard; axe; screenshots
import path from "node:path";

import { expect, test, type Locator, type Page } from "@playwright/test";

import { SCREENSHOT_DIR, VIEWPORTS } from "./env";
import { answerStepUp, expectNoAxeViolations } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { python7 } from "./phase07-helpers";
import { seedPhase08, type Seed8, type Who8, type World8 } from "./phase08-seed";

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);
test.use({ actionTimeout: 15_000 });

const RUN = Date.now().toString(36).slice(-5);
let seed: Seed8;
let w8: World8;
const s: Partial<Record<Who8, Session>> = {};

test.beforeAll(() => {
  seed = seedPhase08(RUN);
  w8 = seed.w8;
});
test.afterAll(async () => {
  for (const x of Object.values(s)) await x.ctx.close();
});

async function qaPage(k: Who8, browser: Parameters<typeof login>[0]): Promise<Page> {
  s[k] ??= await login(browser, seed.people[k]);
  const p = s[k].page;
  await p.goto("/#/qa/materials");
  await p.reload();
  await expect(p.getByTestId("qa-row").first()).toBeVisible({ timeout: 30_000 });
  await expect(p.locator(".state--loading")).toHaveCount(0, { timeout: 30_000 });
  return p;
}
const row = (p: Page, lotNo: string): Locator => p.getByTestId("qa-row").filter({ hasText: lotNo });
async function openLot(p: Page, lotNo: string): Promise<Locator> {
  await row(p, lotNo).getByTestId("qa-open").click();
  const d = p.getByTestId("qa-lot-dialog");
  await expect(d.getByTestId("qa-lot-inspections")).toBeVisible();
  await expect(d.locator(".state--loading")).toHaveCount(0);
  return d;
}
/** The dialog of the inspection of a lot; `start`: a new one. */
async function inspection(p: Page, lotNo: string, start = false): Promise<Locator> {
  const d = await openLot(p, lotNo);
  await d.getByTestId(start ? "inspection-start" : "inspection-open").first().click();
  const i = p.getByTestId("inspection-dialog");
  await expect(i.getByTestId("inspection-summary")).toBeVisible();
  return i;
}
async function measure(i: Locator, characteristic: string, value: string): Promise<void> {
  const before = await i.getByTestId("measurement-row").count();
  await i.getByTestId("measurement-characteristic").selectOption({ label: characteristic });
  const v = i.getByTestId("measurement-value");
  if (characteristic.startsWith("ظاهر")) await v.selectOption(value);
  else await v.fill(value);
  await i.getByTestId("measurement-submit").click();
  await expect(i.getByTestId("measurement-row")).toHaveCount(before + 1);
}
async function defect(i: Locator, defectId: string): Promise<void> {
  await i.getByTestId("defect-code").selectOption(defectId);
  await i.getByTestId("defect-quantity").fill("1");
  await i.getByTestId("defect-submit").click();
  await expect(i.getByTestId("defect-row").first()).toBeVisible();
}
async function submit(i: Locator, result?: string): Promise<void> {
  await i.getByTestId("submission-quantity").fill("2");
  if (result) await i.getByTestId("submission-result").fill(result);
  await i.getByTestId("submission-note").fill("یادداشت ساختگی بازرس");
  await i.getByTestId("submission-submit").click();
  await expect(i.getByTestId("inspection-waits")).toBeVisible();
}
async function decide(p: Page, i: Locator, what: string): Promise<void> {
  await i.getByTestId(`decision-${what}`).check();
  await i.getByTestId("decision-note").fill("یادداشت ساختگی تصمیم");
  await i.getByTestId("decision-submit").click();
  await answerStepUp(p, (s.qm as Session).totp, 4000);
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

test("QM-01: a lot with a standard is inspected, sent and released by the quality manager (MFA)", async ({ browser }) => {
  const qa = await qaPage("qa", browser);
  await shots(qa, "materials");
  await expectNoAxeViolations(qa);
  const created = qa.waitForResponse((r) => r.request().method() === "POST" && r.url().endsWith("/quality/incoming-inspections"));
  const i = await inspection(qa, w8.waiting_lot_no, true);
  const id = ((await (await created).json()) as { inspection_id: string }).inspection_id;
  await measure(i, "ضخامت ساختگی", "۹");
  await expect(i.getByTestId("measurement-row").first()).toContainText("خارج از حد");
  await i.getByTestId("measurement-fix").first().click();
  await i.getByTestId("measurement-value").fill("1.2");
  await i.getByTestId("measurement-submit").click();
  await expect(i.getByTestId("measurement-row")).toHaveCount(2);
  await expect(i.getByTestId("measurements")).toContainText("جایگزین شد");
  await expect(i.getByTestId("measurements-missing")).toContainText("ظاهر ساختگی");
  await measure(i, "ظاهر ساختگی", "CONFORMING");
  await expect(i.getByTestId("measurements-missing")).toHaveCount(0);
  await defect(i, w8.minor_defect_id);
  // the file of the inspection is registered by document control, then attached here
  python7(`
from platform_core.devtools import phase08_factories as f8
from platform_core.devtools.phase02_engine import holder
f8.clean_file(holder("document_controller").user, owner_entity_type="quality_lot_inspection", sensitivity="S2", owner_entity_id="${id}")
`);
  await qa.reload();
  await expect(qa.getByTestId("qa-row").first()).toBeVisible();
  const again = await inspection(qa, w8.waiting_lot_no);
  await again.getByTestId("file-attach").click();
  await expect(again.getByTestId("file-attach")).toHaveCount(0);
  await shots(qa, "inspection");
  await expectNoAxeViolations(qa);
  await submit(again);
  await expect(again.getByTestId("decision")).toHaveCount(0);

  const qm = await qaPage("qm", browser);
  await expect(qm.getByTestId("qa-alert-waiting").first()).toBeVisible();
  const d = await inspection(qm, w8.waiting_lot_no);
  await shots(qm, "decision");
  await expectNoAxeViolations(qm);
  await decide(qm, d, "RELEASE");
  await expect(d.getByTestId("inspection-decision")).toHaveText(/آزادسازی/);
  await qm.keyboard.press("Escape");
  await qm.keyboard.press("Escape");
  await expect(row(qm, w8.waiting_lot_no)).toContainText("مجاز");
  await expect(row(qm, w8.waiting_lot_no).getByTestId("qa-without-standard")).toHaveCount(0);
});

test("QM-02: after a critical defect every decision needs a case (NCR)", async ({ browser }) => {
  const qa = await qaPage("qa", browser);
  const i = await inspection(qa, w8.reject_lot_no, true);
  await measure(i, "ضخامت ساختگی", "1.2");
  await measure(i, "ظاهر ساختگی", "NON_CONFORMING");
  await defect(i, w8.critical_defect_id);
  await submit(i);
  const qm = await qaPage("qm", browser);
  const d = await inspection(qm, w8.reject_lot_no);
  await d.getByTestId("decision-REJECT_LOT").check();
  await d.getByTestId("decision-note").fill("یادداشت ساختگی");
  await expect(d.getByTestId("decision-submit")).toBeDisabled();
  await expect(d).toContainText("هنوز پرونده بازی برای این لات نیست");

  await qa.keyboard.press("Escape");
  const lot = qa.getByTestId("qa-lot-dialog");
  await lot.getByTestId("case-new").click();
  const c = qa.getByTestId("case-dialog");
  await c.getByTestId("case-severity").selectOption("CRITICAL");
  await c.getByTestId("case-title").fill("پارگی ساختگی");
  await c.getByTestId("case-text").fill("شرح ساختگی پرونده");
  await c.getByTestId("case-submit").click();
  await expect(lot.getByTestId("case-row")).toContainText("پارگی ساختگی");

  const m = await qaPage("qm", browser);
  const e = await inspection(m, w8.reject_lot_no);
  await e.getByTestId("decision-case").selectOption({ index: 1 });
  // a release is refused by the server: a critical defect never leaves as good. The refusal is read in Persian
  await decide(m, e, "RELEASE");
  const refused = e.getByTestId("action-error");
  await expect(refused.getByRole("listitem")).toHaveText("تصمیم: عیب بحرانی ثبت شده است؛ این مورد آزاد نمی‌شود.");
  await decide(m, e, "REJECT_LOT");
  await expect(e.getByTestId("inspection-decision")).toHaveText(/رد/);
  await m.keyboard.press("Escape");
  await m.keyboard.press("Escape");
  await expect(row(m, w8.reject_lot_no)).toContainText("ردشده");
});

test("QM-03: a material without a standard is released with a written result, a reason and the mark", async ({ browser }) => {
  const qa = await qaPage("qa", browser);
  const i = await inspection(qa, w8.bare_lot_no, true);
  await expect(i.getByTestId("no-standard")).toBeVisible();
  await expect(i.getByTestId("measurement-form")).toHaveCount(0);
  await submit(i, "نتیجه چشمی ساختگی");
  const qm = await qaPage("qm", browser);
  const d = await inspection(qm, w8.bare_lot_no);
  await d.getByTestId("decision-RELEASE").check();
  await d.getByTestId("decision-note").fill("یادداشت ساختگی");
  await expect(d.getByTestId("decision-submit")).toBeDisabled();
  await d.getByTestId("decision-without").fill("دلیل ساختگی");
  await decide(qm, d, "RELEASE");
  await expect(d.getByTestId("inspection-without-standard")).toBeVisible();
  await qm.keyboard.press("Escape");
  await qm.keyboard.press("Escape");
  await expect(row(qm, w8.bare_lot_no).getByTestId("qa-without-standard")).toBeVisible();
});

test("QM-04: open inspections, the tools of the page, the keyboard and a role that only reads", async ({ browser }) => {
  const qm = await qaPage("qm", browser);
  await expect(qm.getByTestId("qa-inspect-disabled")).toBeDisabled();
  const d = await openLot(qm, w8.submitted_lot_no);
  await expect(d.getByTestId("qa-release-waits")).toBeDisabled();
  await expect(d.getByTestId("qa-reject-waits")).toBeDisabled();
  await qm.keyboard.press("Escape");

  const qa = await qaPage("qa", browser);
  await qa.getByTestId("qa-sample").focus();
  await qa.keyboard.press("Enter");
  await expect(qa.getByTestId("qa-pick-row")).toHaveCount(1);
  await expect(qa.getByTestId("qa-pick-row")).toContainText(w8.draft_lot_no);
  await qa.keyboard.press("Escape");
  await qa.getByTestId("qa-check").click();
  await expect(qa.getByTestId("qa-check-drafts")).toHaveText("۱");
  await expectNoAxeViolations(qa);
  await qa.keyboard.press("Escape");
  await qa.getByTestId("qa-history").click();
  await expect(qa.getByTestId("qa-history-dialog").locator("time").first()).toBeVisible();
  await qa.keyboard.press("Escape");

  const v = await qaPage("viewer", browser);
  await expect(v.getByTestId("qa-inspect-disabled")).toBeDisabled();
  await expect(v.getByTestId("qa-sample-disabled")).toBeDisabled();
  // he may not read inspections: the page shows no section and no count instead of a zero
  await row(v, w8.waiting_lot_no).getByTestId("qa-open").click();
  await expect(v.getByTestId("qa-lot-dialog")).toBeVisible();
  await expect(v.getByTestId("qa-lot-inspections")).toHaveCount(0);
  await expect(v.getByTestId("qa-flow")).toContainText("— بازرسی باز");
  await expect(v.getByTestId("case-new")).toHaveCount(0);
});
