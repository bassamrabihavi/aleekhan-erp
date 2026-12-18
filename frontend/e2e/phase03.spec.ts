// PHASE_03 / 03.5 E2E against the real stack (scripts/e2e.sh: Django runserver + throw-away PostgreSQL DB + Vite
// proxy). No API mocking. Serial: synthetic people (one per DEC-062 role, two engineering approvers) are seeded on
// the console (phase03-helpers.ts), then the acceptance flows run through the UI with distinct people:
//   ENG-01 DXF register (officer) -> approve current (approver) -> new scan -> [queued run executed on the console,
//          worker = 03.6] -> candidates listed
//   ENG-02 candidate triage (propose new die) -> register in the die bank -> die record
//   ENG-03 die code reserve (approver 1) -> near-duplicate warning -> confirm (approver 2, never the issuer)
//          -> cancel with reason -> re-issue (same 14 digits, new row) -> confirm
//   ENG-04 cliche conflict visible (conflict centre, blocked record) and blocking (server refuses the code)
//   ENG-05 die revision -> fabrication request: need, approval, supply acceptance, fabrication, ready, toolroom
//          receipt (+ move), fit confirmation (six stages)
//   denied roles (viewer read-only, employee forbidden, officer cannot reserve / release), keyboard, screenshots of
//   pages 7-14 and 17 at 1440/1180/768/390.
import { expect, test, type Page } from "@playwright/test";

import { answerStepUp, expectNoAxeViolations, SYN_LABEL } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { drainOutbox, runQueuedExtraction, seedPhase03, shots3, type Seed3, type Who3 } from "./phase03-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(300_000);

const RUN = Date.now().toString(36).slice(-5);
const CODE14 = /^[0-9]{14}$/;
let seed: Seed3;
const s: Partial<Record<Who3, Session>> = {};
let artifactId = "";
let newDieId = "";
let fabUrl = "";

async function who(k: Who3, browser: Parameters<typeof login>[0]): Promise<Session> {
  const x = s[k] ?? (await login(browser, seed.people[k]));
  s[k] = x;
  return x;
}

async function go(page: Page, hash: string, testId: string): Promise<void> {
  // a full load: another person changed the record meanwhile (no stale cache from an earlier visit)
  await page.goto(`/#${hash}`);
  await page.reload();
  await expect(page.getByTestId(testId)).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".state--loading")).toHaveCount(0, { timeout: 30_000 });
}

/** The die row of one die (by its record link; the near-duplicate names differ only by a space). */
const dieRow = (page: Page, dieId: string) => page.locator(`tr[data-testid="die-row"]:has(a[href$="/engineering/dies/${dieId}"])`);

test.beforeAll(() => {
  seed = seedPhase03(RUN);
});

test.afterAll(async () => {
  for (const x of Object.values(s)) await x.ctx.close();
});

test("ENG-01: DXF registered by engineering, approved by the engineering approver, scanned and extracted", async ({ browser }) => {
  const eng = await who("eng", browser);
  const p = eng.page;
  await go(p, "/engineering/dxf", "dxf-extract");
  await expect(p.getByTestId("env-banner")).toContainText(SYN_LABEL);
  await p.getByTestId("dxf-register").click();
  const dlg = p.getByTestId("dxf-register-dialog");
  await expect(dlg).toBeVisible();
  await dlg.getByTestId("dxf-doc").selectOption(seed.document_id);
  await dlg.getByTestId("dxf-doc-rev").selectOption(seed.document_revision_id);
  await dlg.getByTestId("dxf-purpose").selectOption("DIE");
  await dlg.getByTestId("style-product").selectOption(seed.product_id);
  await dlg.getByTestId("style-revision").selectOption(seed.style_revision_id);
  await dlg.getByTestId("dxf-register-submit").click();
  await expect(dlg).toBeHidden();
  await expect(p).toHaveURL(/#\/engineering\/dxf\/[0-9a-f-]{36}$/);
  artifactId = p.url().split("/").pop() ?? "";
  await expect(p.getByTestId("dxf-status")).toContainText("ثبت‌شده (تأییدنشده)");
  await expect(p.getByTestId("dxf-approve")).toHaveCount(0); // the officer registers, never approves

  const enga = await who("enga", browser);
  const a = enga.page;
  await go(a, `/engineering/dxf/${artifactId}`, "dxf-extract");
  await a.getByTestId("dxf-approve").click();
  await answerStepUp(a, enga.totp, 2500);
  await expect(a.getByTestId("dxf-status")).toContainText("نسخه جاری تأییدشده");

  await go(p, `/engineering/dxf/${artifactId}`, "dxf-extract");
  await expect(p.getByTestId("dxf-status")).toContainText("نسخه جاری تأییدشده");
  await p.getByTestId("dxf-scan").click();
  await expect(p.getByTestId("run-state")).toContainText("در صف اجرا");
  expect(runQueuedExtraction(artifactId)).toBeGreaterThanOrEqual(1);
  await go(p, `/engineering/dxf/${artifactId}`, "dxf-extract");
  await expect(p.getByTestId("run-state")).toContainText("موفق");
  await expect(p.getByTestId("cand-row")).toHaveCount(3);
  await expect(p.getByTestId("dxf-preview-svg")).toBeVisible();
  await expectNoAxeViolations(p);
  await shots3(p, "page07-dxf", async () => {
    await expect(p.getByTestId("cand-row").first()).toBeVisible();
  });
});

test("ENG-02: a candidate is triaged as a new die and registered in the die bank", async ({ browser }) => {
  const p = (await who("eng", browser)).page;
  await go(p, `/engineering/dxf/${artifactId}`, "dxf-extract");
  const row = p.getByTestId("cand-row").first();
  await row.getByTestId("cand-triage").click();
  const dlg = p.getByTestId("triage-dialog");
  await expect(dlg).toBeVisible();
  await expect(dlg.getByTestId("triage-PROPOSE_NEW")).toBeChecked();
  await dlg.getByTestId("triage-name").fill(`تیغه جدید ${RUN} (${SYN_LABEL})`);
  await dlg.getByTestId("triage-material").selectOption("WOOD");
  await dlg.getByTestId("triage-submit").click();
  await expect(dlg).toBeHidden();
  await row.getByTestId("cand-register").click();
  const link = row.getByTestId("cand-die-link");
  await expect(link).toBeVisible();
  await link.click();
  await expect(p.getByTestId("die-detail")).toBeVisible();
  await expect(p.getByTestId("die-detail")).toContainText(`تیغه جدید ${RUN}`);
  newDieId = p.url().split("/").pop() ?? "";
  expect(newDieId).toMatch(/^[0-9a-f-]{36}$/);
});

test("ENG-03: die code reserved by one approver, near-duplicate warning, confirmed by a second, cancel and re-issue", async ({ browser }) => {
  // the officer sees the action but cannot reserve (DEC-062: engineering_approver only)
  const e = (await who("eng", browser)).page;
  await go(e, "/engineering/dies", "die-registry");
  await e.getByTestId("die-search").fill(`دسته ${RUN}`);
  await e.getByTestId("die-search").press("Enter");
  await expect(dieRow(e, seed.die_a)).toBeVisible();
  await expect(dieRow(e, seed.die_a).getByTestId("die-reserve")).toBeDisabled();

  const a1 = await who("enga", browser);
  const p = a1.page;
  await go(p, "/engineering/dies", "die-registry");
  await p.getByTestId("die-search").fill(`دسته ${RUN}`);
  await p.getByTestId("die-search").press("Enter");
  const rowA = dieRow(p, seed.die_a);
  const rowB = dieRow(p, seed.die_b);
  await rowA.getByTestId("die-reserve").click();
  await answerStepUp(p, a1.totp, 2500);
  await expect(rowA).toContainText("رزرو (منتظر تأیید نفر دوم)");
  await expect(rowA.getByTestId("near-duplicate")).toHaveCount(0);
  await rowA.getByTestId("die-pick").click();
  const codeRowA = p.getByTestId("selected-die").getByTestId("die-code-row").first();
  await expect(codeRowA.getByTestId("die-code-status")).toContainText("رزرو");
  const codeA = ((await codeRowA.locator(".code14").first().textContent()) ?? "").replace(/\s/g, "");
  expect(codeA).toMatch(CODE14);
  await expect(p.getByTestId("die-code-own")).toBeVisible(); // the issuer never confirms
  await expect(p.getByTestId("die-code-confirm")).toHaveCount(0);

  // REV-0339: the name that differs only by a doubled space gets its own number and a non-blocking warning
  await rowB.getByTestId("die-reserve").click();
  await answerStepUp(p, a1.totp, 2500);
  const warn = rowB.getByTestId("near-duplicate");
  await expect(warn).toBeVisible();
  await expect(warn).toContainText(codeA);
  await shots3(p, "page08-dies-near-duplicate", async () => {
    await expect(warn).toBeVisible();
  });

  // the second approver confirms A (Rahkaran item checked by a person)
  const a2 = await who("enga2", browser);
  const q = a2.page;
  await go(q, "/engineering/dies", "die-registry");
  await q.getByTestId("die-search").fill(`دسته ${RUN}`);
  await q.getByTestId("die-search").press("Enter");
  await dieRow(q, seed.die_a).getByTestId("die-pick").click();
  const sel = q.getByTestId("selected-die");
  await sel.getByTestId("die-code-confirm").click();
  await answerStepUp(q, a2.totp, 2500);
  await expect(sel.getByTestId("die-code-status").first()).toContainText("تأییدشده");

  // B: cancelled with a reason, then re-issued with the same 14 digits (new RESERVED row) and confirmed by approver 2
  await go(p, `/engineering/dies/${seed.die_b}`, "die-detail");
  const box = p.getByTestId("die-codes");
  const codeB = ((await box.getByTestId("die-code-row").first().locator(".code14").first().textContent()) ?? "").replace(/\s/g, "");
  expect(codeB).toMatch(CODE14);
  expect(codeB).not.toBe(codeA);
  await box.getByTestId("die-code-cancel").click();
  const cancel = p.getByTestId("die-code-cancel-dialog");
  await cancel.getByRole("textbox").fill(`نام تکراری با فاصله اضافه (${SYN_LABEL})`);
  await cancel.getByRole("button", { name: "لغو کد" }).click();
  await answerStepUp(p, a1.totp, 2500);
  await expect(cancel).toBeHidden();
  await expect(box.getByTestId("die-code-status").first()).toContainText("لغوشده");
  await box.getByTestId("die-code-reissue").click();
  const re = p.getByTestId("die-code-reissue-dialog");
  await re.getByRole("textbox").fill(`نام بررسی شد؛ تیغه جداگانه است (${SYN_LABEL})`);
  await re.getByRole("button", { name: "صدور دوباره" }).click();
  await answerStepUp(p, a1.totp, 2500);
  await expect(re).toBeHidden();
  await expect(box.getByTestId("die-code-row")).toHaveCount(2);
  const live = box.getByTestId("die-code-row").first();
  await expect(live).toContainText("صدور دوباره");
  await expect(live.getByTestId("die-code-status")).toContainText("رزرو");
  expect(((await live.locator(".code14").first().textContent()) ?? "").replace(/\s/g, "")).toBe(codeB);
  await go(q, `/engineering/dies/${seed.die_b}`, "die-detail");
  await q.getByTestId("die-codes").getByTestId("die-code-confirm").click();
  await answerStepUp(q, a2.totp, 2500);
  await expect(q.getByTestId("die-codes").getByTestId("die-code-status").first()).toContainText("تأییدشده");
  await expectNoAxeViolations(q);
  await shots3(q, "page09-die-record", async () => {
    await expect(q.getByTestId("die-codes")).toBeVisible();
  });
});

test("ENG-04: a cliche code conflict is visible (centre, record) and blocking (UI disabled, server refuses)", async ({ browser }) => {
  const p = (await who("eng", browser)).page;
  await go(p, "/engineering/cliches", "cliche-registry");
  const centre = p.getByTestId("conflict-centre");
  await expect(centre.getByTestId("conflict-item").filter({ hasText: seed.disputed_code })).toBeVisible();
  await expect(p.getByTestId("kpi-conflicts").locator(".p3kpi__value")).not.toHaveText(/^[۰…—]$/);
  await shots3(p, "page11-cliches", async () => {
    await expect(p.getByTestId("conflict-centre")).toBeVisible();
  });
  // a new cliche with the disputed code: the server refuses (CLICHE_CODE_CONFLICT), the dialog shows why
  await p.getByTestId("cliche-new").click();
  const dlg = p.getByTestId("cliche-new-dialog");
  await dlg.getByTestId("cn-code").fill(seed.disputed_code);
  await dlg.getByTestId("cn-brand").fill(`برند ساختگی (${SYN_LABEL})`);
  await dlg.getByTestId("cn-submit").click();
  await expect(dlg.getByTestId("action-error")).toBeVisible();
  await expect(dlg).toBeVisible();
  await dlg.getByRole("button", { name: "انصراف" }).click();

  await go(p, `/engineering/cliches/${seed.disputed_cliche_id}`, "cliche-detail");
  await expect(p.getByTestId("cliche-blocked")).toBeVisible();
  await expect(p.getByTestId("cliche-fabricate")).toBeDisabled();
  await expect(p.getByTestId("cliche-new-revision")).toBeDisabled();

  await go(p, `/engineering/cliches/${seed.cliche_id}`, "cliche-detail");
  await expect(p.getByTestId("cliche-code")).toHaveText(`SYG${RUN.toUpperCase()}`);
  await expectNoAxeViolations(p);
  await shots3(p, "page12-cliche-record", async () => {
    await expect(p.getByTestId("cliche-specs")).toBeVisible();
  });
});

test("ENG-05: die revision -> fabrication request through six stages, toolroom receipt and move, fit confirmed", async ({ browser }) => {
  const eng = await who("eng", browser);
  const p = eng.page;
  await go(p, `/engineering/dies/${newDieId}`, "die-detail");
  await expect(p.getByTestId("die-fabricate")).toBeDisabled(); // no approved revision yet
  await p.getByTestId("die-new-revision").click();
  const rd = p.getByTestId("die-revision-dialog");
  await rd.getByTestId("rev-artifact").selectOption(artifactId);
  await rd.getByTestId("rev-length").fill("120.5");
  await rd.getByTestId("rev-width").fill("45");
  await rd.getByTestId("rev-submit").click();
  await expect(rd).toBeHidden();
  await p.getByTestId("die-revision-submit").click();
  await expect(p.getByTestId("die-revision-status").first()).toContainText("ارسال");

  const a = await who("enga", browser);
  await go(a.page, `/engineering/dies/${newDieId}`, "die-detail");
  await a.page.getByTestId("die-revision-approve").click();
  await answerStepUp(a.page, a.totp, 2500);
  await expect(a.page.getByTestId("die-revision-status").first()).toContainText("تأیید");

  // stage 1: the engineering need (officer)
  await go(p, `/engineering/dies/${newDieId}`, "die-detail");
  await p.getByTestId("die-fabricate").click();
  const fd = p.getByTestId("fab-new-dialog");
  await fd.getByTestId("fab-qty").fill("2");
  await fd.getByTestId("fab-new-submit").click();
  await expect(p).toHaveURL(/#\/supply\/fabrication\/[0-9a-f-]{36}$/);
  fabUrl = p.url();
  const fabPath = `/${fabUrl.split("#/")[1] ?? ""}`;
  await expect(p.getByTestId("fab-own")).toBeVisible();
  await expect(p.getByTestId("fab-approve")).toHaveCount(0);

  // stage 2: approval by the engineering approver (never the requester)
  await go(a.page, fabPath, "fabrication-page");
  await a.page.getByTestId("fab-approve").click();
  await answerStepUp(a.page, a.totp, 2500);
  await expect(a.page.getByTestId("fab-detail-status")).not.toContainText("پیش‌نویس");

  // stages 3-4: supply accepts, starts fabrication, announces ready
  const sp = await who("supo", browser);
  const u = sp.page;
  await go(u, fabPath, "fabrication-page");
  await u.getByTestId("fab-accept").click();
  await u.getByTestId("fab-accept-dialog").getByTestId("fab-supplier").fill(`سازنده ساختگی (${SYN_LABEL})`);
  await u.getByTestId("fab-accept-submit").click();
  await expect(u.getByTestId("fab-start")).toBeVisible();
  await u.getByTestId("fab-start").click();
  await expect(u.getByTestId("fab-ready")).toBeVisible();
  await u.getByTestId("fab-ready").click();
  await expect(u.getByTestId("fab-ready")).toHaveCount(0);
  await expect(u.getByTestId("fab-receive")).toHaveCount(0); // supply never posts a receipt

  // stage 5: the toolroom keeper receives the copies, then moves one
  const tk = await who("trk", browser);
  const k = tk.page;
  await go(k, fabPath, "fabrication-page");
  await k.getByTestId("fab-receive").click();
  const rc = k.getByTestId("fab-receive-dialog");
  await rc.getByTestId("rcv-qty").fill("2");
  await rc.getByTestId("rcv-location").selectOption(seed.location_a);
  await rc.getByTestId("rcv-submit").click();
  await answerStepUp(k, tk.totp, 2500);
  await expect(rc).toBeHidden();
  await expect(k.getByTestId("instance-row")).toHaveCount(2);
  const first = k.getByTestId("instance-row").first();
  await first.getByTestId("instance-move").click();
  const mv = k.getByTestId("move-dialog");
  await mv.getByTestId("move-location").selectOption(seed.location_b);
  await mv.getByTestId("move-submit").click();
  await answerStepUp(k, tk.totp, 2500);
  await expect(mv).toBeHidden();
  await expect(k.getByTestId("instance-row").filter({ hasText: `SYN-B-${RUN.toUpperCase()}` })).toHaveCount(1);
  const instanceId = ((await first.getByTestId("instance-id").textContent()) ?? "").trim();
  expect(instanceId).toMatch(/^[0-9a-f-]{36}$/);
  expect(drainOutbox()).toBe(0); // 03.6: the projection consumer applies the receipt / move, no dead letter

  // stage 6: engineering confirms the fit of the received copy (the keeper reads out the copy id: 03.5 gap)
  await go(p, fabPath, "fabrication-page");
  await p.getByTestId("fab-fit").click();
  const fit = p.getByTestId("fab-fit-dialog");
  await fit.getByTestId("fit-instance").fill(instanceId);
  await fit.getByTestId("fit-submit").click();
  await answerStepUp(p, eng.totp, 2500);
  await expect(fit).toBeHidden();
  await expect(p.getByTestId("fab-fit")).toHaveCount(0);
  await expect(p.getByTestId("fab-detail-status")).toContainText("آماده مصرف");
  await expect(p.getByTestId("fab-steprail").locator('[aria-current="step"]')).toHaveCount(0); // all six stages done
  await expectNoAxeViolations(k);
  await shots3(k, "page10-fabrication", async () => {
    await expect(k.getByTestId("fab-detail-body")).toBeVisible();
  });
});

test("pages 13, 14, 17: jigs, skiving plan, technical package (DEC-075 release rule set; BOM / OPC rows read from PHASE_04)", async ({ browser }) => {
  const p = (await who("eng", browser)).page;
  await go(p, "/engineering/jigs", "jig-page");
  await expect(p.getByTestId("jig-row").filter({ hasText: RUN })).toHaveCount(1);
  await shots3(p, "page13-jigs", async () => {
    await expect(p.getByTestId("jig-table")).toBeVisible();
  });
  await go(p, `/engineering/skiving/${seed.skiving_plan_id}`, "skiving-page");
  await expect(p.getByTestId("skiving-strip")).toBeVisible();
  await shots3(p, "page14-skiving", async () => {
    await expect(p.getByTestId("skiving-table")).toBeVisible();
  });
  await go(p, `/engineering/packages/${seed.technical_package_id}`, "package-page");
  await expect(p.getByTestId("pkg-release")).toBeDisabled(); // a DRAFT package is never released
  // 04.5: BOM / OPC rows are real PHASE_04 reads (no approved revision for this synthetic style yet), never «در دست ساخت»
  await expect(p.getByTestId("pkg-bom-row")).toContainText("BOM تأییدشده برای این استایل نیست");
  await expect(p.getByTestId("pkg-opc-row")).toContainText("OPC تأییدشده برای این استایل نیست");
  await expectNoAxeViolations(p);
  await shots3(p, "page17-package", async () => {
    await expect(p.getByTestId("pkg-manifest")).toBeVisible();
  });
  // the approver cannot release a DRAFT package either (DEC-075: only an APPROVED package; the reason is shown)
  const a = (await who("enga", browser)).page;
  await go(a, `/engineering/packages/${seed.technical_package_id}`, "package-page");
  await expect(a.getByTestId("pkg-release")).toBeDisabled();
});

test("denied roles: viewer reads without actions, employee is forbidden, the server refuses both", async ({ browser }) => {
  const v = await who("viewer", browser);
  const p = v.page;
  await go(p, "/engineering/dies", "die-registry");
  await expect(p.getByTestId("die-row").first()).toBeVisible();
  await expect(p.getByTestId("die-reserve").first()).toBeDisabled();
  await go(p, `/engineering/cliches/${seed.disputed_cliche_id}`, "cliche-detail");
  await expect(p.getByTestId("cliche-new-revision")).toBeDisabled();
  await expect(p.getByTestId("conflict-resolve")).toHaveCount(0);
  await go(p, "/engineering/dxf", "state-forbidden"); // page 7: no dxf read right for the viewer (DEC-062) -> refused
  await expect(p.getByTestId("dxf-register")).toHaveCount(0);
  await shots3(p, "page08-dies-viewer", async () => {
    await go(p, "/engineering/dies", "die-registry");
  });
  const write = await p.request.post(`/api/v1/engineering/dies/${seed.die_a}/die-codes`, { data: {}, headers: { "Idempotency-Key": crypto.randomUUID() } });
  expect([401, 403]).toContain(write.status());

  const e = await who("emp", browser);
  const q = e.page;
  await expect(q.getByTestId("main-nav")).not.toContainText("بانک تیغه‌ها");
  for (const [hash, id] of [["/engineering/dies", "die-registry"], ["/engineering/cliches", "cliche-registry"], ["/supply/fabrication", "fabrication-page"]] as const) {
    await go(q, hash, id);
    await expect(q.getByTestId("state-forbidden").first()).toBeVisible();
  }
  await shots3(q, "forbidden-employee-dies", async () => {
    await go(q, "/engineering/dies", "die-registry");
    await expect(q.getByTestId("state-forbidden").first()).toBeVisible();
  });
  const res = await q.request.get("/api/v1/engineering/dies");
  expect(res.status()).toBe(403);
});

test("keyboard: search, scrollable table, record link and dialog (Escape) without the mouse", async ({ browser }) => {
  const p = (await who("enga", browser)).page;
  await go(p, "/engineering/similar", "die-registry");
  // /engineering/similar focuses the search field
  await expect(p.getByTestId("die-search")).toBeFocused();
  await p.keyboard.type(`دسته ${RUN}`);
  await p.keyboard.press("Enter");
  await expect(dieRow(p, seed.die_a)).toBeVisible();
  // Tab reaches the scrollable table region of the list
  let reached = false;
  for (let i = 0; i < 12 && !reached; i++) {
    await p.keyboard.press("Tab");
    reached = await p.evaluate(() => document.activeElement?.classList.contains("p3tablewrap") ?? false);
  }
  expect(reached).toBe(true);
  // the record link opens with Enter
  await dieRow(p, seed.die_a).getByTestId("die-open").focus();
  await p.keyboard.press("Enter");
  await expect(p.getByTestId("die-detail")).toBeVisible();
  // a dialog opens with Enter / Space and closes with Escape
  await p.getByTestId("die-new-revision").focus();
  await p.keyboard.press("Enter");
  await expect(p.getByTestId("die-revision-dialog")).toBeVisible();
  await p.keyboard.press("Escape");
  await expect(p.getByTestId("die-revision-dialog")).toBeHidden();
});
