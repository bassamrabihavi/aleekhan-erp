// PHASE_06 / 06.5 E2E against the real stack (scripts/e2e.sh: Django runserver + throw-away PostgreSQL DB + Vite
// proxy). Serial: a synthetic warehouse world and synthetic people (one per matrix v6.0 role used, a second warehouse
// manager) are seeded on the console (phase06-helpers.ts), then the pages are used through the UI by distinct people:
//   STOCK-01 (page 49): stock from the API, the FRESH snapshot banner (WH-01, its basis and flags visible), a lot's
//          availability; a cycle count created / counted / submitted by one warehouse manager, approved by ANOTHER
//          (four-eyes, MFA), the counter cannot approve; the withheld return action is disabled with its reason
//   SEP-01 (page 18): separation lines; «رزرو منتخب» is a real call refused 409 RULE_NOT_APPROVED with the decision id
//   GAP-01 (page 19): GAP list / detail; closing is refused 409 RULE_NOT_APPROVED (DEC-098) with the decision id
//   REQ-01 (page 20): no requirement run can exist (supply.requirement.run WITHHELD): honest empty table, PLANNED list,
//          the run / PR actions disabled with their reasons
//   QA-01 (page 24): a quality hold applied by the QA inspector; release / reject WITHHELD (disabled with reason); the
//          lot grade is refused 409 (DEC-096) after the MFA step-up
//   IMP-01 (page 43): a mapping revision proposed by the data integration officer, approved by the warehouse manager
//          (role separation, MFA); raw cells refused 409 (DEC-101); the ERP write-back / validate stay PLANNED
//   REC-01 (page 44): findings decided by the data integration officer, signed off by a warehouse manager who is not the
//          creator (MFA); a new reconciliation is refused 409 (DEC-016)
//   [simulated] banner states STALE / UNKNOWN / SAME_AS_OF / TECHNICAL_DEFAULT on the real response (route rewrite),
//   [simulated failure] loading and error states; keyboard; denied roles; axe; screenshots at 1440/1180/768/390.
import { expect, test, type Page } from "@playwright/test";

import { answerStepUp, expectNoAxeViolations, SYN_LABEL } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { seedPhase06, shots6, type Seed6, type Who6 } from "./phase06-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(300_000);

const RUN = Date.now().toString(36).slice(-5);
let seed: Seed6;
const s: Partial<Record<Who6, Session>> = {};

async function who(k: Who6, browser: Parameters<typeof login>[0]): Promise<Session> {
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

/** A 409 RULE_NOT_APPROVED shown inline, naming the decision and its Persian topic. */
async function expectRuleBlocked(scope: Page | ReturnType<Page["getByTestId"]>, decision: RegExp): Promise<void> {
  const box = scope.getByTestId("rule-blocked").first();
  await expect(box).toBeVisible({ timeout: 15_000 });
  await expect(box).toContainText(decision);
  await expect(box).toContainText("تصویب نشده");
}

test.beforeAll(() => {
  seed = seedPhase06(RUN);
});

test.afterAll(async () => {
  for (const x of Object.values(s)) await x.ctx.close();
});

test("STOCK-01 (page 49): stock, FRESH banner, cycle count counted by one manager and approved by another (MFA)", async ({ browser }) => {
  const whm = await who("whm", browser);
  const p = whm.page;
  await go(p, "/warehouse/stock", "page-stock");
  await expect(p.getByTestId("env-banner")).toContainText(SYN_LABEL);
  await expect(p.getByTestId("lot-row").first()).toBeVisible();
  const banner = p.getByTestId("snapshot-banner").first();
  await expect(banner).toHaveAttribute("data-freshness", "FRESH");
  await expect(banner.getByTestId("snapshot-basis")).toBeVisible();
  // no price / tax anywhere on the warehouse pages
  await expect(p.locator("main")).not.toContainText(/قیمت|ریال|مالیات/);
  // a lot's availability (quarantine / hold never counted as free)
  await p.getByTestId("lot-row").filter({ hasText: seed.w6.held_lot_no }).getByTestId("lot-open").click();
  await expect(p.getByTestId("lot-dialog")).toBeVisible();
  await expect(p.getByTestId("lot-availability")).toBeVisible();
  await p.keyboard.press("Escape");
  await expect(p.getByTestId("lot-dialog")).toBeHidden();

  // the manager opens a cycle count, counts a line and submits it
  const before = await p.getByTestId("count-row").count();
  await p.getByTestId("count-new").click();
  const nd = p.getByTestId("count-new-dialog");
  await nd.getByTestId("count-kind").selectOption("CYCLE");
  await nd.getByTestId("count-create").click();
  await expect(nd).toBeHidden({ timeout: 15_000 });
  await expect(p.getByTestId("count-row")).toHaveCount(before + 1, { timeout: 15_000 });
  const cd = p.getByTestId("count-dialog");
  if (!(await cd.isVisible())) await p.getByTestId("count-row").first().getByTestId("count-open").click();
  await expect(cd).toBeVisible();
  const lotSel = cd.getByTestId("count-lot");
  await expect(lotSel.locator("option", { hasText: seed.w6.lot_nos[0] ?? "" })).toHaveCount(1, { timeout: 15_000 });
  await lotSel.selectOption({ label: seed.w6.lot_nos[0] ?? "" });
  const locSel = cd.getByTestId("count-line-location");
  if ((await locSel.inputValue()) === "") await locSel.selectOption({ index: 1 });
  await cd.getByTestId("count-qty").fill("12");
  await cd.getByTestId("count-line-add").click();
  await expect(cd.getByTestId("count-line")).toHaveCount(1, { timeout: 15_000 });
  await cd.getByTestId("count-submit").click();
  await expect(cd.getByTestId("count-status")).toContainText(/ارسال|انتظار/, { timeout: 15_000 });
  // four-eyes: the counter cannot approve, with the reason
  const self = cd.getByTestId("count-approve-disabled");
  await expect(self).toBeDisabled();
  await expect(self).toHaveAttribute("title", /نفر دوم/);
  await expectNoAxeViolations(p);
  await p.keyboard.press("Escape");

  // the second warehouse manager approves (MFA step-up)
  const whm2 = await who("whm2", browser);
  await go(whm2.page, "/warehouse/stock", "counts-table");
  await whm2.page.getByTestId("count-row").first().getByTestId("count-open").click();
  const cd2 = whm2.page.getByTestId("count-dialog");
  await cd2.getByTestId("count-approve").click();
  await answerStepUp(whm2.page, whm2.totp, 4000);
  await expect(cd2.getByTestId("count-status")).toContainText("تأیید", { timeout: 15_000 });
  await whm2.page.keyboard.press("Escape");
  await shots6(whm2.page, "stock", async () => {
    await expect(whm2.page.getByTestId("stock-table")).toBeVisible();
  });
});

test("SEP-01 (page 18): separation lines; reserve refused 409 RULE_NOT_APPROVED with the decision id", async ({ browser }) => {
  const x = await who("who", browser);
  const p = x.page;
  await go(p, `/warehouse/separations/${seed.w6.separation_id}`, "separation-page");
  await expect(p.getByTestId("sep-no").first()).toContainText(seed.w6.separation_no);
  await expect(p.getByTestId("sep-row").first()).toBeVisible();
  await expect(p.getByTestId("sep-gate-note")).toContainText("DEC-017");
  await expect(p.getByTestId("sep-issue-withheld")).toBeDisabled();
  await expect(p.getByTestId("sep-issue-withheld")).toHaveAttribute("title", /WITHHELD/);
  await p.getByTestId("sep-reserve").click();
  await expectRuleBlocked(p, /DEC-0(17|97|96)/);
  await expectNoAxeViolations(p);
  await shots6(p, "separation", async () => {
    await expect(p.getByTestId("sep-table")).toBeVisible();
  });
});

test("GAP-01 (page 19): GAP detail; closing refused 409 RULE_NOT_APPROVED (DEC-098)", async ({ browser }) => {
  const p = (await who("who", browser)).page;
  const gapId = seed.w6.gap_ids[0] ?? "";
  await go(p, `/warehouse/gaps/${gapId}`, "gap-page");
  await expect(p.getByTestId("gap-row").first()).toBeVisible();
  await expect(p.getByTestId("gap-gate-note")).toContainText("DEC-098");
  await p.getByTestId("gap-close").click();
  const d = p.getByTestId("gap-close-dialog");
  await d.getByTestId("reason-input").fill(`بستن ساختگی ${RUN} (${SYN_LABEL})`);
  await d.getByTestId("reason-submit").click();
  await expectRuleBlocked(d, /DEC-098/);
  await p.keyboard.press("Escape");
  await expectNoAxeViolations(p);
  await shots6(p, "gap", async () => {
    await expect(p.getByTestId("gap-table")).toBeVisible();
  });
});

test("REQ-01 (page 20): no run can exist (WITHHELD): honest empty table, PLANNED list, disabled actions", async ({ browser }) => {
  const p = (await who("po", browser)).page;
  await go(p, "/supply/requirements", "requirements-page");
  await expect(p.getByTestId("req-empty")).toBeVisible();
  await expect(p.getByTestId("req-list-planned")).toContainText("هنوز در دسترس نیست");
  await expect(p.getByTestId("req-gate-note")).toContainText("DEC-017");
  for (const id of ["req-run-disabled", "req-pr-disabled"]) await expect(p.getByTestId(id)).toBeDisabled();
  await expect(p.getByTestId("req-run-disabled")).toHaveAttribute("title", /.+/);
  // an unknown run id: the honest not-found / error state, never sample data
  await p.getByTestId("req-run-id").fill("00000000-0000-4000-8000-000000000000");
  await p.getByTestId("req-run-open").click();
  await expect(p.getByTestId("state-error").or(p.getByTestId("state-empty")).first()).toBeVisible({ timeout: 15_000 });
  await expect(p.getByTestId("req-row")).toHaveCount(0);
  await expectNoAxeViolations(p);
  await go(p, "/supply/requirements", "requirements-page");
  await shots6(p, "requirements", async () => {
    await expect(p.getByTestId("req-table")).toBeVisible();
  });
});

test("QA-01 (page 24): hold applied by QA; release / reject WITHHELD; grade by the quality manager refused 409 (DEC-096) after MFA", async ({ browser }) => {
  const qa = await who("qa", browser);
  const p = qa.page;
  await go(p, "/qa/materials", "qa-page");
  await expect(p.getByTestId("qa-row").first()).toBeVisible();
  await expect(p.getByTestId("qa-alert-decision")).toContainText("DEC-015");
  const holdsBefore = await p.getByTestId("qa-alert").count();
  await p.getByTestId("qa-row").filter({ hasText: seed.w6.quarantine_lot_no }).getByTestId("qa-open").click();
  const d = p.getByTestId("qa-lot-dialog");
  await expect(d).toBeVisible();
  await d.getByTestId("qa-hold").click();
  const hd = p.getByTestId("qa-hold-dialog");
  await hd.getByTestId("reason-input").fill(`توقف کیفی ساختگی ${RUN} (${SYN_LABEL})`);
  await hd.getByTestId("reason-submit").click();
  await expect(hd).toBeHidden({ timeout: 15_000 });
  await expect(d.getByTestId("qa-lot-holds")).toContainText(`توقف کیفی ساختگی ${RUN}`);
  for (const id of ["qa-release-withheld", "qa-reject-withheld"]) {
    await expect(d.getByTestId(id)).toBeDisabled();
    await expect(d.getByTestId(id)).toHaveAttribute("title", /WITHHELD/);
  }
  // matrix 8.0 (DEC-143): the inspector no longer sets the lot grade, the quality manager does
  await expect(d.getByTestId("qa-grade-disabled")).toBeDisabled();
  const qm = await who("qm", browser);
  await go(qm.page, "/qa/materials", "qa-page");
  await qm.page.getByTestId("qa-row").filter({ hasText: seed.w6.quarantine_lot_no }).getByTestId("qa-open").click();
  const g = qm.page.getByTestId("qa-lot-dialog");
  await g.getByTestId("qa-grade").fill("A");
  await g.getByTestId("qa-grade-submit").click();
  await answerStepUp(qm.page, qm.totp, 4000);
  await expectRuleBlocked(g, /DEC-096/);
  await p.keyboard.press("Escape");
  await expect(p.getByTestId("qa-alert")).toHaveCount(holdsBefore + 1, { timeout: 15_000 });
  await expectNoAxeViolations(p);
  await shots6(p, "qa-materials", async () => {
    await expect(p.getByTestId("qa-table")).toBeVisible();
  });
});

test("IMP-01 (page 43): mapping revision proposed by data integration, approved by the warehouse manager (MFA); raw cells 409", async ({ browser }) => {
  const dio = await who("dio", browser);
  const p = dio.page;
  await go(p, "/integration/imports", "page-imports");
  await expect(p.getByTestId("batch-row").first()).toBeVisible();
  await expect(p.getByTestId("mapping-table")).toBeVisible();
  // the proposer may not approve (role separation): disabled with the reason
  await p.getByTestId("revision-new").click();
  const rd = p.getByTestId("revision-dialog");
  await rd.getByTestId("revision-reason").fill(`نگاشت ساختگی ${RUN}`);
  await rd.getByTestId("revision-submit").click();
  await expect(rd).toBeHidden({ timeout: 15_000 });
  await expect(p.getByTestId("revision-approve-disabled")).toBeDisabled();
  // raw cells: a real call refused 409 (DEC-101)
  await p.getByTestId("batch-row").first().getByTestId("batch-open").click();
  await expect(p.getByTestId("batch-detail")).toBeVisible();
  await expect(p.getByTestId("batch-validate-planned")).toBeDisabled();
  await expect(p.getByTestId("batch-validate-planned")).toHaveAttribute("title", /ساخته نشده/);
  await p.getByTestId("raw-cells").click();
  const raw = p.getByTestId("raw-cells-state");
  await expect(raw.getByTestId("raw-gate-note")).toContainText("DEC-101");
  await expect(raw.getByTestId("state-error")).toContainText(/DEC-101|تصویب/, { timeout: 15_000 });
  await expectNoAxeViolations(p);

  const whm = await who("whm", browser);
  await go(whm.page, "/integration/imports", "mapping-table");
  await whm.page.getByTestId("revision-approve").click();
  await answerStepUp(whm.page, whm.totp, 4000);
  await expect(whm.page.getByTestId("revision-approve")).toHaveCount(0, { timeout: 15_000 });
  await expect(whm.page.getByTestId("action-error")).toHaveCount(0);
  await shots6(whm.page, "imports", async () => {
    await expect(whm.page.getByTestId("import-wizard")).toBeVisible();
  });
});

test("REC-01 (page 44): findings decided, sign-off by a manager who is not the creator (MFA); new reconciliation 409 (DEC-016)", async ({ browser }) => {
  const dio = await who("dio", browser);
  const p = dio.page;
  await go(p, "/integration/reconciliation", "page-recon");
  await expect(p.getByTestId("finding-row").first()).toBeVisible();
  await expect(p.getByTestId("erp-adjust-planned")).toBeDisabled();
  await expect(p.getByTestId("erp-adjust-planned")).toHaveAttribute("title", /ساخته نشده|هنوز/);
  await expect(p.getByTestId("recon-signoff-disabled")).toBeDisabled();
  for (let i = 0; i < 20 && (await p.getByTestId("decide-first").count()) > 0; i++) {
    await p.getByTestId("decide-first").click();
    const d = p.getByTestId("decide-dialog");
    await d.getByTestId("decide-note").fill(`تصمیم ساختگی ${RUN} (${SYN_LABEL})`);
    await d.getByTestId("decide-submit").click();
    await expect(d).toBeHidden({ timeout: 15_000 });
  }
  await expect(p.getByTestId("decide-first-disabled")).toBeVisible({ timeout: 15_000 });
  // opening a new reconciliation is gated by DEC-016
  await p.getByTestId("recon-new").click();
  const nd = p.getByTestId("recon-new-dialog");
  await expect(nd.getByTestId("recon-gate-note")).toContainText("DEC-016");
  const snap = nd.getByTestId("recon-snapshot");
  if ((await snap.inputValue()) === "") await snap.selectOption({ index: 1 });
  await nd.getByTestId("recon-create").click();
  await expectRuleBlocked(nd, /DEC-016/);
  await p.keyboard.press("Escape");
  await expectNoAxeViolations(p);

  const whm = await who("whm", browser);
  await go(whm.page, "/integration/reconciliation", "control-panel");
  await whm.page.getByTestId("recon-signoff").click();
  await answerStepUp(whm.page, whm.totp, 4000);
  await expect(whm.page.getByTestId("kpi-signoff")).not.toContainText("امضا نشده", { timeout: 15_000 });
  await shots6(whm.page, "reconciliation", async () => {
    await expect(whm.page.getByTestId("findings-table")).toBeVisible();
  });
});

test("[simulated] WH-01 banner: STALE / UNKNOWN with TECHNICAL_DEFAULT and SAME_AS_OF shown visibly (real response rewritten)", async ({ browser }) => {
  const p = (await who("whm", browser)).page;
  for (const [freshness, flags] of [["STALE", ["SAME_AS_OF"]], ["UNKNOWN", []]] as const) {
    await p.route("**/api/v1/warehouse/source-snapshots?**", async (route) => {
      const res = await route.fetch();
      const body = (await res.json()) as { banner: Record<string, unknown> };
      body.banner = { ...body.banner, freshness, threshold_basis: "TECHNICAL_DEFAULT", flags };
      await route.fulfill({ response: res, json: body });
    });
    await go(p, "/warehouse/stock", "page-stock");
    const b = p.getByTestId("snapshot-banner").first();
    await expect(b).toHaveAttribute("data-freshness", freshness);
    await expect(b.getByTestId("snapshot-freshness")).toBeVisible();
    await expect(b.getByTestId("snapshot-basis")).toContainText("TECHNICAL_DEFAULT");
    if (flags.length > 0) await expect(b.getByTestId("snapshot-flag-same_as_of")).toBeVisible();
    else await expect(b.getByTestId("snapshot-flag-same_as_of")).toHaveCount(0);
    await p.unroute("**/api/v1/warehouse/source-snapshots?**");
  }
});

test("[simulated failure] loading and error states (stock list delayed, then failing)", async ({ browser }) => {
  const p = (await who("who", browser)).page;
  let release: () => void = () => undefined;
  const gate = new Promise<void>((r) => { release = r; });
  await p.route("**/api/v1/warehouse/lots?**", async (route) => {
    await gate;
    await route.continue();
  });
  await p.goto("/#/warehouse/stock");
  await p.reload();
  await expect(p.getByTestId("state-loading").first()).toBeVisible({ timeout: 15_000 });
  release();
  await expect(p.getByTestId("lot-row").first()).toBeVisible({ timeout: 15_000 });
  await p.unroute("**/api/v1/warehouse/lots?**");
  await p.route("**/api/v1/warehouse/lots?**", (route) => route.fulfill({ status: 503, json: { code: "UNAVAILABLE", message: "simulated" } }));
  await p.goto("/#/warehouse/stock");
  await p.reload();
  await expect(p.getByTestId("state-error").first()).toBeVisible({ timeout: 20_000 });
  await expect(p.getByTestId("lot-row")).toHaveCount(0);
  await p.unroute("**/api/v1/warehouse/lots?**");
});

test("keyboard: the page tabs and a dialog work with the keyboard only (Tab / Enter / Escape)", async ({ browser }) => {
  const p = (await who("who", browser)).page;
  await go(p, "/warehouse/stock", "page-stock");
  const tab = p.getByTestId("p6-tabs").locator("a", { hasText: "جداسازی" }).first();
  await tab.focus();
  await p.keyboard.press("Enter");
  await expect(p).toHaveURL(/#\/warehouse\/separations/);
  await go(p, "/warehouse/stock", "page-stock");
  const open = p.getByTestId("lot-row").first().getByTestId("lot-open");
  await open.focus();
  await p.keyboard.press("Enter");
  await expect(p.getByTestId("lot-dialog")).toBeVisible();
  await p.keyboard.press("Tab");
  const inDialog = await p.evaluate(() => !!document.activeElement?.closest("[data-testid=lot-dialog]"));
  expect(inDialog).toBe(true);
  await p.keyboard.press("Escape");
  await expect(p.getByTestId("lot-dialog")).toBeHidden();
});

test("denied roles: the viewer sees read-only pages, disabled actions and the honest forbidden state", async ({ browser }) => {
  const v = (await who("viewer", browser)).page;
  await go(v, "/warehouse/stock", "page-stock");
  await expect(v.getByTestId("count-new-disabled")).toBeDisabled();
  await expect(v.getByTestId("count-new")).toHaveCount(0);
  await go(v, `/warehouse/separations/${seed.w6.separation_id}`, "separation-page");
  await expect(v.getByTestId("sep-reserve-disabled")).toBeDisabled();
  await expect(v.getByTestId("sep-reserve")).toHaveCount(0);
  await go(v, `/warehouse/gaps/${seed.w6.gap_ids[0] ?? ""}`, "gap-page");
  await expect(v.getByTestId("gap-close")).toHaveCount(0);
  await go(v, "/qa/materials", "qa-page");
  await v.getByTestId("qa-row").first().getByTestId("qa-open").click();
  await expect(v.getByTestId("qa-hold-disabled")).toBeDisabled();
  await v.keyboard.press("Escape");
  await go(v, "/integration/reconciliation", "page-recon");
  await expect(v.getByTestId("decide-first-disabled")).toBeDisabled();
  await expect(v.getByTestId("recon-new")).toHaveCount(0);
  // integration.import.read is not granted to the management viewer
  await go(v, "/integration/imports", "imports-denied");
  await expectNoAxeViolations(v);
});
