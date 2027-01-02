// PHASE_06 / 06.5 E2E against the real stack (scripts/e2e.sh: Django runserver + throw-away PostgreSQL DB + Vite
// proxy). Serial: a synthetic warehouse world and synthetic people (one per matrix v6.1 role used, a second warehouse
// manager) are seeded on the console (phase06-helpers.ts), then the pages are used through the UI by distinct people.
// 06.8 UI wiring: DEC-015 (a), DEC-016 (c), DEC-097 (a) and (final wiring) DEC-017 (b), DEC-096 (a), DEC-098 (a),
// DEC-101 (a), DEC-106 (a) are APPROVED; matrix v6.1 grants warehouse.issue.post (warehouse officer / manager) and
// warehouse.opening.post (owner / manager), matrix v6.2 grants warehouse.receipt.post (warehouse officer / manager).
// Every action they opened is exercised as a REAL backend call (a success where the seed allows it, otherwise the
// server's business refusal, never a 409 RULE_NOT_APPROVED); no rule gate of an implemented operation stays closed.
//   STOCK-01 (page 49): stock from the API, the FRESH snapshot banner (WH-01, its basis and flags visible), a lot's
//          availability; a material receipt posted by the manager (a new quarantined lot); a cycle count created / counted / submitted by one warehouse manager, approved by ANOTHER
//          (four-eyes, MFA; DEC-015 count adjustment open), the counter cannot approve; a return from production posted
//          by the manager (open; refused RETURN_EXCEEDS_ISSUE: nothing was issued to the serial yet);
//          the unlotted opening balance posted by the second manager after the MFA step-up (open; the server's
//          business refusal: the only matched material already holds stock)
//   SEP-01 (page 18): separation lines; the issue is disabled with its reason before any reservation; «رزرو منتخب» is a
//          real call (200; exact grade match only, DEC-096 (a)); when stock was reserved the issue opens and posts
//   GAP-01 (page 19): GAP detail; DEC-098 (a) (06.8 GAP allocation): the officer allocates the receipt the manager
//          posted in STOCK-01 to the referred GAP («تخصیص رسید», a real call) and the GAP closes automatically at
//          qty_open = 0 (no manual «بستن» any more); the other GAP is cancelled by the manager with a reason
//   REQ-01 (page 20): no requirement run can exist (supply.requirement.run WITHHELD): honest empty table, PLANNED list,
//          the run / PR actions disabled with their reasons
//   QA-01 (page 24): a quality hold applied by the QA inspector; release / reject stay WITHHELD in matrix v6.2 (DEC-143:
//          the PHASE_08 quality manager decides; disabled with reason); the lot grade is set (a real call) after MFA
//   IMP-01 (page 43): a mapping revision proposed by the data integration officer, approved by the warehouse manager
//          (role separation, MFA); raw cells listed (DEC-101 (a), formula text shown, never run); the ERP write-back /
//          validate stay PLANNED
//   REC-01 (page 44): findings decided by the data integration officer, signed off by a warehouse manager who is not the
//          creator (MFA); a new reconciliation is created (DEC-015 / DEC-016 APPROVED) and opens with its findings
//   SNAP-01 (page 43): a STAGED Rahkaran export accounted by a warehouse manager who is not its uploader (DEC-016 (c),
//          MFA): it becomes the current snapshot
//   [simulated] banner states STALE / UNKNOWN / SAME_AS_OF / TECHNICAL_DEFAULT on the real response (route rewrite),
//   [simulated failure] loading and error states; keyboard; denied roles; axe; screenshots at 1440/1180/768/390.
import { expect, test, type Page } from "@playwright/test";

import { answerStepUp, expectNoAxeViolations, SYN_LABEL } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { seedPhase06, shots6, stageSnapshot6, type Seed6, type Who6 } from "./phase06-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(300_000);

const RUN = Date.now().toString(36).slice(-5);
let seed: Seed6;
let stagedSnapshot = "";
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

test.beforeAll(() => {
  seed = seedPhase06(RUN);
  stagedSnapshot = stageSnapshot6(RUN, seed.w6);
});

/** An open action answered by the server's business refusal (never 409 RULE_NOT_APPROVED): the gate is open. */
async function expectBusinessRefusal(scope: ReturnType<Page["getByTestId"]>, code: RegExp): Promise<void> {
  const box = scope.getByTestId("action-error").first();
  await expect(box).toBeVisible({ timeout: 15_000 });
  await expect(box).toContainText(code);
  await expect(scope.getByTestId("rule-blocked")).toHaveCount(0);
}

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

  // 06.8 final wiring: the manager posts a material receipt (warehouse.receipt.post, matrix v6.2; no rule gate): the
  // warehouse roles do not read the material master, so the dialog offers the materials of the existing lots
  await expect(p.getByTestId("receipt-disabled")).toHaveCount(0);
  await p.getByTestId("receipt-new").click();
  const rcd = p.getByTestId("receipt-dialog");
  await expect(rcd.getByTestId("receipt-gate-note")).toHaveCount(0);
  await expect(rcd.getByTestId("receipt-material").locator(`option[value="${seed.w6.material_id}"]`)).toHaveCount(1, { timeout: 15_000 });
  await rcd.getByTestId("receipt-material").selectOption(seed.w6.material_id);
  await rcd.getByTestId("receipt-lot-no").fill(`SYN-RCV-${RUN.toUpperCase()}`);
  await rcd.getByTestId("receipt-qty").fill("2");
  await rcd.getByTestId("receipt-to").selectOption(seed.w6.bin_id);
  await rcd.getByTestId("receipt-ref").fill(`SYN-REF-${RUN}`);
  await rcd.getByTestId("receipt-submit").click();
  await expect(rcd).toBeHidden({ timeout: 15_000 });
  await expect(p.getByTestId("rule-blocked")).toHaveCount(0);
  await expect(p.getByTestId("lot-row").filter({ hasText: `SYN-RCV-${RUN.toUpperCase()}` })).toHaveCount(1, { timeout: 15_000 });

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

  // 06.8: the return from production is open for the manager (warehouse.issue.post, matrix v6.1): a real call that the
  // server refuses on the business rule (nothing was issued to the serial yet: SEP-01 runs after this test)
  await expect(p.getByTestId("return-disabled")).toHaveCount(0);
  await p.getByTestId("return-new").click();
  const rd = p.getByTestId("return-dialog");
  await expect(rd.getByTestId("return-gate-note")).toHaveCount(0);
  await expect(rd.getByTestId("return-lot").locator("option", { hasText: seed.w6.lot_nos[0] ?? "" })).toHaveCount(1, { timeout: 15_000 });
  await rd.getByTestId("return-lot").selectOption({ label: seed.w6.lot_nos[0] ?? "" });
  await expect(rd.getByTestId("return-serial").locator(`option[value="${seed.w6.serial_id}"]`)).toHaveCount(1, { timeout: 15_000 });
  await rd.getByTestId("return-serial").selectOption(seed.w6.serial_id);
  await rd.getByTestId("return-to").selectOption(seed.w6.bin_id);
  await rd.getByTestId("return-qty").fill("1");
  await rd.getByTestId("return-reason").fill(`بازگشت ساختگی ${RUN} (${SYN_LABEL})`);
  await rd.getByTestId("return-submit").click();
  await expectBusinessRefusal(rd, /RETURN_EXCEEDS_ISSUE|برگشت از حواله سریال بیشتر است/);
  await expectNoAxeViolations(p);
  await p.keyboard.press("Escape");

  // 06.8: the opening balance is open for the second manager (warehouse.opening.post, MFA; DEC-095 (c)): the unlotted
  // opening from the ACCOUNTED snapshot (accounted by the seed's manager, not by this person) - a real call after the
  // step-up, refused on the business rule (the snapshot's only matched material already holds stock)
  await go(whm2.page, "/warehouse/stock", "counts-panel");
  await whm2.page.getByTestId("opening-new").click();
  const od = whm2.page.getByTestId("opening-dialog");
  await expect(od.getByTestId("opening-gate-note")).toHaveCount(0);
  await od.getByTestId("opening-method").selectOption("SNAPSHOT_UNLOTTED");
  await expect(od.getByTestId("opening-snapshot").locator(`option[value="${seed.w6.snapshot_id}"]`)).toHaveCount(1, { timeout: 15_000 });
  await od.getByTestId("opening-snapshot").selectOption(seed.w6.snapshot_id);
  await expect(od.getByTestId("opening-location").locator("option")).not.toHaveCount(1, { timeout: 15_000 });
  await od.getByTestId("opening-location").selectOption({ index: 1 });
  await od.getByTestId("opening-reason").fill(`افتتاحیه ساختگی ${RUN} (${SYN_LABEL})`);
  await od.getByTestId("opening-submit").click();
  await answerStepUp(whm2.page, whm2.totp, 4000);
  await expectBusinessRefusal(od, /COUNT_EMPTY|STATE_TRANSITION_NOT_ALLOWED|OPENING_BALANCE_EXISTS/);
  await whm2.page.keyboard.press("Escape");
  await shots6(whm2.page, "stock", async () => {
    await expect(whm2.page.getByTestId("stock-table")).toBeVisible();
  });
});

test("SEP-01 (page 18): separation lines; reserve is a real call (DEC-017 (b) / DEC-096 (a) APPROVED); issue after it", async ({ browser }) => {
  const x = await who("who", browser);
  const p = x.page;
  await go(p, `/warehouse/separations/${seed.w6.separation_id}`, "separation-page");
  await expect(p.getByTestId("sep-no").first()).toContainText(seed.w6.separation_no);
  await expect(p.getByTestId("sep-row").first()).toBeVisible();
  await expect(p.getByTestId("sep-gate-note")).toHaveCount(0);
  // the officer holds warehouse.issue.post (v6.1); with no active reservation the issue says why (not WITHHELD)
  const issue = p.getByTestId("sep-issue-disabled");
  await expect(issue).toBeDisabled();
  await expect(issue).toHaveAttribute("title", /رزرو فعالی برای حواله نیست/);
  await expect(issue).not.toHaveAttribute("title", /WITHHELD/);
  const reserved = p.waitForResponse((r) => r.request().method() === "POST" && /\/separations\/[0-9a-f-]+\/reserve$/.test(new URL(r.url()).pathname));
  await p.getByTestId("sep-reserve").click();
  expect((await reserved).status()).toBe(200);
  await expect(p.getByTestId("rule-blocked")).toHaveCount(0);
  await expect(p.getByTestId("action-error")).toHaveCount(0);
  // exact match only: when an eligible lot was reserved the issue opens and posts one unit
  await expect(p.getByTestId("sep-issue").or(p.getByTestId("sep-issue-disabled"))).toBeVisible({ timeout: 15_000 });
  if ((await p.getByTestId("sep-issue").count()) > 0) {
    await p.getByTestId("sep-issue").click();
    const d = p.getByTestId("sep-issue-dialog");
    await d.getByTestId("sep-issue-qty").first().fill("1");
    await d.getByTestId("sep-issue-submit").click();
    await expect(d).toBeHidden({ timeout: 15_000 });
    await expect(p.getByTestId("rule-blocked")).toHaveCount(0);
  }
  await expectNoAxeViolations(p);
  await shots6(p, "separation", async () => {
    await expect(p.getByTestId("sep-table")).toBeVisible();
  });
});

test("GAP-01 (page 19): receipt -> «تخصیص رسید» -> the GAP closes automatically (DEC-098 (a)); only the manager cancels, with a reason", async ({ browser }) => {
  const gapId = seed.w6.gap_ids[0] ?? "";
  const referred = seed.w6.gap_ids[1] ?? "";
  // the officer (warehouse.receipt.post) allocates; no cancel (matrix v6.2: warehouse.gap.cancel = manager) and no manual close
  const o = (await who("who", browser)).page;
  await go(o, `/warehouse/gaps/${referred}`, "gap-page");
  await expect(o.getByTestId("gap-row").first()).toBeVisible();
  await expect(o.getByTestId("gap-cancel")).toHaveCount(0);
  await expect(o.getByTestId("gap-close")).toHaveCount(0);
  await expect(o.getByTestId("gap-close-disabled")).toHaveCount(0);
  await o.getByTestId("gap-allocate").click();
  const ad = o.getByTestId("gap-allocate-dialog");
  // the receipt the manager posted in STOCK-01 (2 units of the seeded material) covers the referred GAP (2 open)
  const row = ad.getByTestId("gap-allocate-row").filter({ hasText: `SYN-RCV-${RUN.toUpperCase()}` });
  await expect(row).toHaveCount(1, { timeout: 15_000 });
  await row.getByTestId("gap-allocate-pick").check();
  await expect(ad.getByTestId("gap-allocate-qty")).toHaveValue("2");
  const allocated = o.waitForResponse((r) => r.request().method() === "POST" && /\/gaps\/[0-9a-f-]+\/allocate-receipt$/.test(new URL(r.url()).pathname));
  await ad.getByTestId("gap-allocate-submit").click();
  const res = await allocated;
  expect(res.status()).toBe(200);
  expect(((await res.json()) as { state: string; qty_open: string }).state).toBe("CLOSED");
  await expect(ad).toBeHidden({ timeout: 15_000 });
  await expect(o.getByTestId("gap-alloc-result")).toContainText("بسته");
  await expect(o.getByTestId("gap-alloc-result")).toContainText("خودکار بسته شد");
  await expect(o.getByTestId("gap-allocate")).toHaveCount(0, { timeout: 15_000 }); // a closed GAP offers no action
  await expect(o.getByTestId("rule-blocked")).toHaveCount(0);
  const p = (await who("whm", browser)).page;
  await go(p, `/warehouse/gaps/${gapId}`, "gap-page");
  await expect(p.getByTestId("gap-row").first()).toBeVisible();
  await expect(p.getByTestId("gap-gate-note")).toHaveCount(0);
  await expect(p.getByTestId("gap-close-disabled")).toHaveCount(0);
  await expect(p.getByTestId("gap-allocate")).toBeEnabled();
  await p.getByTestId("gap-cancel").click();
  const d = p.getByTestId("gap-cancel-dialog");
  await d.getByTestId("reason-input").fill(`لغو ساختگی ${RUN} (${SYN_LABEL})`);
  await d.getByTestId("reason-submit").click();
  await expect(d).toBeHidden({ timeout: 15_000 });
  await expect(p.getByTestId("rule-blocked")).toHaveCount(0);
  await expect(p.getByTestId("gap-cancel")).toHaveCount(0, { timeout: 15_000 });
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
  await expect(p.getByTestId("req-gate-note")).toHaveCount(0);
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

test("QA-01 (page 24): hold applied by QA; the inspector neither releases nor rejects (DEC-143); grade set by the quality manager after MFA (DEC-096 (a))", async ({ browser }) => {
  const qa = await who("qa", browser);
  const p = qa.page;
  await go(p, "/qa/materials", "qa-page");
  await expect(p.getByTestId("qa-row").first()).toBeVisible();
  await expect(p.getByTestId("qa-alert-decision")).toContainText("DEC-143");
  await expect(p.getByTestId("qa-alert-decision")).not.toContainText("DEC-015");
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
    await expect(d.getByTestId(id)).toHaveAttribute("title", /qa\.material_hold\.release به نقش شما داده نشده/);
  }
  // matrix 8.0 (DEC-143): the inspector no longer sets the lot grade, the quality manager does
  await expect(d.getByTestId("qa-grade-disabled")).toBeDisabled();
  const qm = await who("qm", browser);
  await go(qm.page, "/qa/materials", "qa-page");
  await qm.page.getByTestId("qa-row").filter({ hasText: seed.w6.quarantine_lot_no }).getByTestId("qa-open").click();
  const g = qm.page.getByTestId("qa-lot-dialog");
  await expect(g.getByTestId("qa-grade-gate")).toHaveCount(0);
  await g.getByTestId("qa-grade").fill(`SYN-A-${RUN}`);
  const graded = qm.page.waitForResponse((r) => r.request().method() === "POST" && /\/qa\/material-lots\/[0-9a-f-]+\/grade$/.test(new URL(r.url()).pathname) && r.status() !== 401 && r.status() !== 403, { timeout: 60_000 });
  await g.getByTestId("qa-grade-submit").click();
  await answerStepUp(qm.page, qm.totp, 4000);
  expect((await graded).status()).toBe(200);
  await expect(g.getByTestId("action-error")).toHaveCount(0, { timeout: 15_000 });
  await expect(g.getByTestId("rule-blocked")).toHaveCount(0);
  // another person set the grade: the open page of the inspector shows it after a reload, not by itself
  await go(p, "/qa/materials", "qa-page");
  await expect(p.getByTestId("qa-row").filter({ hasText: seed.w6.quarantine_lot_no })).toContainText(`SYN-A-${RUN}`, { timeout: 15_000 });
  await expect(p.getByTestId("qa-alert")).toHaveCount(holdsBefore + 1, { timeout: 15_000 });
  await expectNoAxeViolations(p);
  await shots6(p, "qa-materials", async () => {
    await expect(p.getByTestId("qa-table")).toBeVisible();
  });
});

test("IMP-01 (page 43): mapping revision proposed by data integration, approved by the warehouse manager (MFA); raw cells listed (DEC-101 (a))", async ({ browser }) => {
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
  // raw cells: a real call (DEC-101 (a)): every cell kept, formula text shown to the data integration officer
  await p.getByTestId("batch-row").first().getByTestId("batch-open").click();
  await expect(p.getByTestId("batch-detail")).toBeVisible();
  await expect(p.getByTestId("batch-validate-planned")).toBeDisabled();
  await expect(p.getByTestId("batch-validate-planned")).toHaveAttribute("title", /ساخته نشده/);
  await p.getByTestId("raw-cells").click();
  const raw = p.getByTestId("raw-cells-state");
  await expect(raw.getByTestId("raw-gate-note")).toHaveCount(0);
  await expect(raw.getByTestId("raw-cells-table")).toBeVisible({ timeout: 15_000 });
  await expect(raw.getByTestId("raw-cell-row").first()).toBeVisible();
  await expect(raw.getByTestId("state-error")).toHaveCount(0);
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

test("REC-01 (page 44): findings decided, sign-off by a manager who is not the creator (MFA); a new reconciliation is created", async ({ browser }) => {
  const dio = await who("dio", browser);
  const p = dio.page;
  await go(p, `/integration/reconciliation/${seed.w6.reconciliation_id}`, "page-recon");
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
  // 06.8: opening a new reconciliation is open (DEC-015 (a) / DEC-016 (c) APPROVED): a real call that succeeds on the
  // current ACCOUNTED snapshot and navigates to the new reconciliation with its own findings
  await p.getByTestId("recon-new").click();
  const nd = p.getByTestId("recon-new-dialog");
  await expect(nd.getByTestId("recon-gate-note")).toHaveCount(0);
  const snap = nd.getByTestId("recon-snapshot");
  await expect(snap.locator(`option[value="${seed.w6.snapshot_id}"]`)).toHaveCount(1, { timeout: 15_000 });
  await snap.selectOption(seed.w6.snapshot_id);
  await nd.getByTestId("recon-create").click();
  await expect(nd).toBeHidden({ timeout: 15_000 });
  await expect(p).not.toHaveURL(new RegExp(seed.w6.reconciliation_id));
  await expect(p).toHaveURL(/#\/integration\/reconciliation\/[0-9a-f-]{36}/);
  await expect(p.getByTestId("recon-status")).toContainText("باز", { timeout: 15_000 });
  await expect(p.getByTestId("finding-row").first()).toBeVisible({ timeout: 15_000 });
  await expect(p.getByTestId("rule-blocked")).toHaveCount(0);
  await expectNoAxeViolations(p);

  const whm = await who("whm", browser);
  await go(whm.page, `/integration/reconciliation/${seed.w6.reconciliation_id}`, "control-panel");
  await whm.page.getByTestId("recon-signoff").click();
  await answerStepUp(whm.page, whm.totp, 4000);
  await expect(whm.page.getByTestId("kpi-signoff")).not.toContainText("امضا نشده", { timeout: 15_000 });
  await shots6(whm.page, "reconciliation", async () => {
    await expect(whm.page.getByTestId("findings-table")).toBeVisible();
  });
});

test("SNAP-01 (page 43): a STAGED Rahkaran export accounted by a manager who is not its uploader (DEC-016 (c), MFA)", async ({ browser }) => {
  const whm = await who("whm", browser);
  const p = whm.page;
  await go(p, "/integration/imports", "snapshots-panel");
  await expect(p.getByTestId("snapshot-gate-note")).toHaveCount(0);
  const rows = p.getByTestId("snapshot-row");
  await expect(rows.first()).toBeVisible({ timeout: 15_000 });
  const staged = rows.filter({ has: p.getByTestId("snapshot-account") });
  await expect(staged).toHaveCount(1, { timeout: 15_000 });
  await staged.getByTestId("snapshot-account").click();
  await answerStepUp(p, whm.totp, 4000);
  await expect(p.getByTestId("snapshot-account")).toHaveCount(0, { timeout: 15_000 });
  await expect(p.getByTestId("snapshots-panel").getByTestId("action-error")).toHaveCount(0);
  await expect(p.getByTestId("rule-blocked")).toHaveCount(0);
  // the accounted export is now the current snapshot: one ACCOUNTED row, the earlier one superseded
  await expect(rows.filter({ hasText: "ثبت‌شده (جاری)" })).toHaveCount(1);
  await expect(rows.filter({ hasText: "جایگزین‌شده" }).first()).toBeVisible();
  expect(stagedSnapshot).toMatch(/^[0-9a-f-]{36}$/);
  await expect(p.getByTestId("snapshot-banner").first()).toHaveAttribute("data-freshness", "FRESH");
  await expectNoAxeViolations(p);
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
  await expect(v.getByTestId("return-disabled")).toBeDisabled();
  await expect(v.getByTestId("return-new")).toHaveCount(0);
  await expect(v.getByTestId("opening-new")).toHaveCount(0);
  await expect(v.getByTestId("receipt-disabled")).toBeDisabled();
  await expect(v.getByTestId("receipt-disabled")).toHaveAttribute("title", /warehouse\.receipt\.post/);
  await expect(v.getByTestId("receipt-new")).toHaveCount(0);
  await go(v, `/warehouse/separations/${seed.w6.separation_id}`, "separation-page");
  await expect(v.getByTestId("sep-reserve-disabled")).toBeDisabled();
  await expect(v.getByTestId("sep-reserve")).toHaveCount(0);
  await expect(v.getByTestId("sep-issue-disabled")).toHaveAttribute("title", /warehouse\.issue\.post/);
  await expect(v.getByTestId("sep-issue")).toHaveCount(0);
  await go(v, `/warehouse/gaps/${seed.w6.gap_ids[0] ?? ""}`, "gap-page");
  await expect(v.getByTestId("gap-close")).toHaveCount(0);
  await expect(v.getByTestId("gap-allocate")).toHaveCount(0);
  await expect(v.getByTestId("gap-cancel")).toHaveCount(0);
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
