// PHASE_05 / 05.5 E2E against the real stack (scripts/e2e.sh: Django runserver + throw-away PostgreSQL DB + Vite
// proxy). No API mocking. Serial: a synthetic planning world and synthetic people (one per matrix v5.0 role used, a
// second planning manager, a line supervisor scoped to line 1) are seeded on the console (phase05-helpers.ts), then
// the flows run through the UI with distinct people:
//   PLAN-01 (page 30): program structure from the API, a forecast line added by the planner, version submitted ->
//          approved by the planning manager (another person, MFA); consumption preview; a new program + first version
//   SCEN-01 (page 32): the WHAT_IF scenario is labelled «تعهد نمی‌سازد», its approve / apply are disabled with reasons
//   SOLVE-01 (pages 32 -> 31): a COMMIT_CANDIDATE scenario built in the UI, solver run queued in the UI and executed by
//          the worker (`manage.py run_capacity_solves`), result approved by a planning manager who is not the creator
//          (each warning acknowledged, MFA), applied by the planner (MFA) -> committed schedule on page 31 (Gantt,
//          keyboard), commitments TENTATIVE only; the WHAT_IF run shown next to it in its own zone
//   CAL-01 (calendar editor): new revision copied from the approved one, an exception, saved, submitted by the
//          planning manager, approved by the production manager (MFA); the submitter cannot approve
//   MNT-01 (page 51): a breakdown recorded by maintenance, released by production; the line supervisor sees only the
//          machines of its own line; capacity effect stated
//   FT-01 (page 31): a FastTrack request by the commercial manager; approval visibly CLOSED (DEC-014) for the manager
//   page 3 control tower, denied roles, axe, screenshots at 1440/1180/768/390.
import { expect, test, type Page } from "@playwright/test";

import { answerStepUp, expectNoAxeViolations, SYN_LABEL } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { runSolverWorker, seedPhase05, shots5, tehranLocal, type Seed5, type Who5 } from "./phase05-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(300_000);

const RUN = Date.now().toString(36).slice(-5);
const R = RUN.toUpperCase();
let seed: Seed5;
const s: Partial<Record<Who5, Session>> = {};
let commitScenarioUrl = "";

async function who(k: Who5, browser: Parameters<typeof login>[0]): Promise<Session> {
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
  seed = seedPhase05(RUN);
});

test.afterAll(async () => {
  for (const x of Object.values(s)) await x.ctx.close();
});

test("PLAN-01 (page 30): program structure from the API, consumption preview, version submit -> approve by another person (MFA)", async ({ browser }) => {
  const po = await who("po", browser);
  const p = po.page;
  await go(p, `/planning/programs/${seed.world.program_id}`, "program-structure");
  await expect(p.getByTestId("env-banner")).toContainText(SYN_LABEL);
  await expect(p.getByTestId("kpi-program")).toContainText("PG-2030-");
  await expect(p.getByTestId("version-chip")).toContainText("پیش‌نویس");
  await expect(p.getByTestId("demand-row")).toHaveCount(2);
  await expect(p.getByTestId("bom-closed")).toContainText("DEC-015");
  // consumption needs an APPROVED version: stated, no button yet
  await expect(p.getByTestId("consume-wait")).toBeVisible();
  await p.getByTestId("version-submit").click();
  await expect(p.getByTestId("version-status")).toContainText("ارسال برای تأیید");
  // the planner cannot approve (role), with the reason shown
  const self = p.getByTestId("version-approve");
  await expect(self).toBeDisabled();
  await expect(self).toHaveAttribute("title", /مدیر برنامه‌ریزی/);
  await expectNoAxeViolations(p);

  const plm = await who("plm", browser);
  await go(plm.page, `/planning/programs/${seed.world.program_id}`, "version-panel");
  await plm.page.getByTestId("version-approve").click();
  await answerStepUp(plm.page, plm.totp, 4000);
  await expect(plm.page.getByTestId("version-status")).toContainText("تأییدشده", { timeout: 15_000 });
  // the planner previews the consumption (side-effect free) and applies it with the preview hash
  await go(p, `/planning/programs/${seed.world.program_id}`, "double-count");
  await p.getByTestId("consume-preview").click();
  await expect(p.getByTestId("consume-preview-result")).toContainText("پیش‌نمایش");
  const apply = p.getByTestId("consume-apply");
  if (await apply.isEnabled()) {
    await apply.click();
    await expect(p.getByTestId("consume-preview-result")).toHaveCount(0, { timeout: 15_000 });
  }
  await shots5(plm.page, "programs", async () => {
    await expect(plm.page.getByTestId("program-structure")).toBeVisible();
  });
});

test("PLAN-01b (page 30): a new program, its first version and a forecast line in the UI", async ({ browser }) => {
  const p = (await who("po", browser)).page;
  await go(p, `/planning/programs/${seed.world.program_id}`, "program-structure");
  await p.getByTestId("program-new").click();
  const d = p.getByTestId("program-dialog");
  await d.getByTestId("pg-kind").selectOption("WEEK");
  const code = `PG-1409-${String(1 + (Date.now() % 9000))}`;
  await d.getByTestId("pg-code").fill(code);
  await d.getByTestId("pg-title").fill(`هفته ساختگی ${RUN} (${SYN_LABEL})`);
  await d.getByTestId("pg-start").fill("1409/01/11");
  await d.getByTestId("pg-end").fill("1409/01/17");
  await d.getByTestId("pg-submit").click();
  await expect(d).toBeHidden();
  await expect(p).toHaveURL(/#\/planning\/programs\/[0-9a-f-]{36}$/);
  await expect(p.getByTestId("kpi-program")).toContainText(code);
  await p.getByTestId("version-new").click();
  const v = p.getByTestId("version-dialog");
  await v.getByTestId("version-submit-new").click();
  await expect(v).toBeHidden();
  await expect(p.getByTestId("version-status")).toContainText("پیش‌نویس");
  // empty version: submit needs at least one forecast line
  await expect(p.getByTestId("version-submit")).toBeDisabled();
  // a forecast line for the whole week (product of the synthetic world; dates default to the program period)
  await p.getByTestId("forecast-add").click();
  const fd = p.getByTestId("forecast-dialog");
  if ((await fd.getByTestId("fl-product-q").count()) > 0) await fd.getByTestId("fl-product-q").fill(seed.product_name);
  await expect(fd.getByTestId("fl-product").locator(`option[value="${seed.world.product_id}"]`)).toHaveCount(1, { timeout: 15_000 });
  await fd.getByTestId("fl-product").selectOption(seed.world.product_id);
  await fd.getByTestId("fl-qty").fill("12");
  await fd.getByTestId("fl-submit").click();
  await expect(fd).toBeHidden();
  await expect(p.getByTestId("forecast-row")).toHaveCount(1);
  await expect(p.getByTestId("version-submit")).toBeEnabled();
  await p.getByTestId("version-submit").click();
  await expect(p.getByTestId("version-status")).toContainText("ارسال برای تأیید");
});

test("SCEN-01 (page 32): the WHAT_IF scenario is labelled and can never be approved or applied", async ({ browser }) => {
  // the planning manager holds approve + apply: the WHAT_IF kind alone keeps both closed
  const p = (await who("plm", browser)).page;
  await go(p, `/planning/scenarios/${seed.world.what_if_scenario_id}`, "scenario-transfer");
  await expect(p.getByTestId("whatif-banner").first()).toContainText("تعهد نمی‌سازد");
  await expect(p.getByTestId("scenario-kind").first()).toContainText("WHAT_IF");
  await expect(p.getByTestId("transfer-row")).toHaveCount(1);
  await expect(p.getByTestId("run-status")).toBeVisible();
  for (const id of ["run-approve", "run-apply"]) {
    const b = p.getByTestId(id);
    await expect(b).toBeDisabled();
    await expect(b).toHaveAttribute("title", /WHAT_IF/);
  }
  // minutes only, never SWU; an unknown value is stated, never a number
  await expect(p.getByTestId("net-effect")).not.toContainText("SWU");
  await expectNoAxeViolations(p);
  await shots5(p, "scenario-whatif", async () => {
    await expect(p.getByTestId("scenario-transfer")).toBeVisible();
  });
});

test("SOLVE-01 (pages 32 -> 31): COMMIT_CANDIDATE built, solved by the worker, approved by another manager, applied", async ({ browser }) => {
  const po = await who("po", browser);
  const p = po.page;
  // before: the current committed version (in a fresh database none: the honest empty state)
  await go(p, "/planning/schedule", "schedule-gantt");
  const committedBefore = (await p.getByTestId("committed-version").count()) > 0 ? await p.getByTestId("committed-version").textContent() : null;
  if (committedBefore === null) await expect(p.getByTestId("schedule-gantt")).toContainText("برنامه متعهدی");

  await go(p, "/planning/scenarios", "page-scenarios");
  await p.getByTestId("scenario-new").click();
  const d = p.getByTestId("scenario-dialog");
  await d.getByTestId("sc-code").fill(`SYN-CC-${R}`);
  await d.getByTestId("sc-title").fill(`نامزد تعهد ساختگی ${RUN} (${SYN_LABEL})`);
  await d.getByTestId("sc-kind").selectOption("COMMIT_CANDIDATE");
  await d.getByTestId("sc-from").fill("2030-03-04T00:00");
  await d.getByTestId("sc-to").fill("2030-03-07T00:00");
  for (const ol of seed.world.order_lines) {
    await d.locator("label.check", { hasText: ol.slice(0, 8) }).getByTestId("sc-demand").check();
  }
  await d.getByTestId("sc-submit").click();
  await expect(d).toBeHidden();
  await expect(p).toHaveURL(/#\/planning\/scenarios\/[0-9a-f-]{36}$/);
  commitScenarioUrl = `/${p.url().split("#/")[1] ?? ""}`;
  await expect(p.getByTestId("commit-banner")).toContainText("نامزد تعهد");
  await p.getByTestId("run-start").click();
  await expect(p.getByTestId("run-status")).toContainText("در صف", { timeout: 15_000 });
  // the worker pass (05.4 entry point; Celery not wired yet)
  const counts = runSolverWorker();
  expect(counts.failed ?? 0).toBe(0);
  await go(p, commitScenarioUrl, "run-panel");
  await expect(p.getByTestId("solver-status")).toContainText(/بهینه|قابل‌اجرا/);
  // the creator cannot approve its own run
  await expect(p.getByTestId("run-approve")).toBeDisabled();
  await expect(p.getByTestId("run-apply")).toBeDisabled();

  const plm = await who("plm", browser);
  await go(plm.page, commitScenarioUrl, "run-panel");
  await expect(plm.page.getByTestId("violations-table")).toBeVisible(); // the technical-default warning at least
  const ack = plm.page.getByTestId("ack-warnings");
  if (await ack.isVisible()) {
    await expect(plm.page.getByTestId("run-approve")).toBeDisabled(); // each warning first
    for (const box of await ack.locator("input[type=checkbox]").all()) await box.check();
  }
  await plm.page.getByTestId("run-approve").click();
  await answerStepUp(plm.page, plm.totp, 4000);
  await expect(plm.page.getByTestId("run-approval")).toContainText("تأییدشده", { timeout: 15_000 });

  await go(p, commitScenarioUrl, "run-panel");
  await p.getByTestId("run-apply").click();
  await answerStepUp(p, po.totp, 4000);
  await expect(p).toHaveURL(/#\/planning\/schedule$/, { timeout: 20_000 });
  await expect(p.getByTestId("committed-version")).toBeVisible({ timeout: 20_000 });
  if (committedBefore !== null) await expect(p.getByTestId("committed-version")).not.toHaveText(committedBefore);
  // commitments are TENTATIVE only (firm rules not approved: DEC-085 (a))
  await expect(p.getByTestId("commitment-row").first()).toBeVisible();
  await expect(p.getByTestId("firmness-tentative").first()).toBeVisible();
  await expect(p.getByTestId("firmness-firm")).toHaveCount(0);
  // keyboard on the Gantt: focus a bar, Enter selects it -> its detail
  const bar = p.getByTestId("gantt-committed").locator("[role=button], button").first();
  await bar.focus();
  await p.keyboard.press("Enter");
  await expect(p.getByTestId("op-detail")).toBeVisible();
  // the WHAT_IF run next to it, in its own labelled zone
  const runOpt = p.getByTestId("gantt-run").locator("option", { hasText: `SYN-WHATIF-` });
  const runValue = await runOpt.first().getAttribute("value");
  if (runValue) {
    await p.getByTestId("gantt-run").selectOption(runValue);
    await expect(p.getByTestId("whatif-zone")).toContainText("جدا از برنامه متعهد");
  }
  await expectNoAxeViolations(p);
  await shots5(p, "schedule", async () => {
    await expect(p.getByTestId("schedule-gantt")).toBeVisible();
  });
  // 390: the Gantt scrolls inside its own container, the page never does (shots5 asserts the page width)
});

test("TOWER (page 3): control tower from the API, committed schedule and honest later parts", async ({ browser }) => {
  const p = (await who("po", browser)).page;
  await go(p, "/planning", "tower-page");
  await expect(p.getByTestId("tower-kpis")).toBeVisible();
  await expect(p.getByTestId("later-kpi").first()).toContainText("در دست ساخت");
  await expect(p.getByTestId("tower-commitments")).toBeVisible();
  await expectNoAxeViolations(p);
  await shots5(p, "tower", async () => {
    await expect(p.getByTestId("tower-page")).toBeVisible();
  });
});

test("TOWER, more lines [simulated answer]: on a phone the names are whole and the button fits a finger (REV-1074)", async ({ browser }) => {
  const p = (await who("plm", browser)).page;
  const title = (n: number) => `خط ساختگی دوخت کفش سفارشی مجلسی شماره ${String(n)}`;
  await p.setViewportSize({ width: 390, height: 844 });
  await p.route("**/planning/control-tower", async (route) => {
    const r = await route.fetch();
    const body = (await r.json()) as { line_load: { line_id: string }[] };
    const first = body.line_load[0];
    const load = [1, 2, 3, 4, 5, 6].map((n) => ({ ...first, line_id: `00000000-0000-7000-8000-00000000000${String(n)}` }));
    await route.fulfill({ response: r, json: { ...body, line_load: load } });
  });
  await p.route("**/resources/lines**", async (route) => {
    const r = await route.fetch();
    const body = (await r.json()) as { items: object[] };
    await route.fulfill({ response: r, json: { ...body, items: [1, 2, 3, 4, 5, 6].map((n) => ({ ...body.items[0], line_id: `00000000-0000-7000-8000-00000000000${String(n)}`, title_fa: title(n) })) } });
  });
  await go(p, "/planning", "tower-page");
  const names = p.getByTestId("line-load-row").locator("strong");
  await expect(names).toHaveText([1, 2, 3, 4].map(title));
  for (const x of await names.all()) expect(await x.evaluate((e) => [e.scrollWidth > e.clientWidth, e.scrollHeight > e.clientHeight + 1])).toEqual([false, false]);
  const more = p.getByTestId("line-load-more");
  const box = await more.boundingBox();
  expect(Math.min(box?.width ?? 0, box?.height ?? 0)).toBeGreaterThanOrEqual(44);
  // the whole height answers, not only the text in the middle
  await more.click({ position: { x: 22, y: 2 } });
  await expect(names).toHaveCount(6);
  await more.click({ position: { x: 22, y: 42 } });
  await expect(names).toHaveCount(4);
  await p.getByTestId("line-load").screenshot({ path: `${process.env.E2E_SCREENSHOT_DIR ?? "test-results"}/phase07-03-long-names-390.png` });
  expect(await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
  await p.unrouteAll({ behavior: "ignoreErrors" });
  await p.setViewportSize({ width: 1440, height: 900 });
});

test("FT-01 (page 31): FastTrack requested by the commercial manager; approval CLOSED (DEC-014)", async ({ browser }) => {
  const cm = await who("cm", browser);
  await go(cm.page, "/planning/schedule", "fasttrack-panel");
  const before = await cm.page.getByTestId("ft-row").count();
  await cm.page.getByTestId("ft-new").click();
  const d = cm.page.getByTestId("ft-dialog");
  const serial = d.getByTestId("ft-serial");
  await expect(serial.locator(`option[value="${seed.world.serials[1] ?? ""}"]`)).toHaveCount(1, { timeout: 15_000 });
  await serial.selectOption(seed.world.serials[1] ?? "");
  await d.getByTestId("ft-reason").fill(`مسیر سریع ساختگی ${RUN} (${SYN_LABEL})`);
  await d.getByTestId("ft-submit").click();
  await expect(d).toBeHidden();
  await expect(cm.page.getByTestId("ft-row")).toHaveCount(before + 1);

  const plm = await who("plm", browser);
  await go(plm.page, "/planning/schedule", "fasttrack-panel");
  await expect(plm.page.getByTestId("ft-closed")).toContainText("DEC-014");
  const approve = plm.page.getByTestId("ft-approve").first();
  await expect(approve).toBeDisabled();
  await expect(approve).toHaveAttribute("title", /DEC-014/);
});

test("CAL-01 (calendar editor): new revision, exception, submit by the planning manager, approve by production (MFA)", async ({ browser }) => {
  const plm = await who("plm", browser);
  const p = plm.page;
  await go(p, `/resources/calendars/${seed.world.calendar_id}`, "revision-table");
  const n0 = await p.getByTestId("revision-row").count();
  await p.getByTestId("revision-new").click();
  const d = p.getByTestId("revision-dialog");
  await expect(d.getByTestId("rev-copy")).toBeChecked();
  await d.getByTestId("newrev-from").fill("1410/01/01");
  await d.getByTestId("newrev-reason").fill(`نسخه ساختگی ${RUN} (${SYN_LABEL})`);
  await d.getByTestId("newrev-submit").click();
  await expect(d).toBeHidden();
  await expect(p.getByTestId("revision-row")).toHaveCount(n0 + 1);
  await expect(p.getByTestId("revision-status")).toContainText("پیش‌نویس");
  await expect(p.getByTestId("shift-row").first()).toBeVisible(); // copied shifts
  await p.getByTestId("exc-date").fill("1410/01/02");
  await p.getByTestId("exc-note").fill(`تعطیل ساختگی ${RUN}`);
  await p.getByTestId("exc-add").click();
  await expect(p.getByTestId("exception-list")).toContainText(`تعطیل ساختگی ${RUN}`);
  await p.getByTestId("rev-save").click();
  await expect(p.getByTestId("rev-save")).toBeDisabled({ timeout: 15_000 });
  await p.getByTestId("rev-submit").click();
  await expect(p.getByTestId("revision-status")).toContainText("ارسال برای تأیید", { timeout: 15_000 });
  await expect(p.getByTestId("rev-approve-disabled")).toHaveAttribute("title", /تفکیک وظایف|نقش/);
  await expectNoAxeViolations(p);

  const pm = await who("pm", browser);
  await go(pm.page, `/resources/calendars/${seed.world.calendar_id}`, "revision-table");
  await pm.page.getByTestId("revision-row").locator("button", { hasText: `نسخه ${(n0 + 1).toLocaleString("fa-IR")}` }).click();
  await pm.page.getByTestId("rev-approve").click();
  await answerStepUp(pm.page, pm.totp, 4000);
  await expect(pm.page.getByTestId("revision-status")).toContainText("تأییدشده", { timeout: 15_000 });
  await shots5(pm.page, "calendar", async () => {
    await expect(pm.page.getByTestId("revision-editor")).toBeVisible();
  });
});

test("MNT-01 (page 51): breakdown recorded by maintenance, released by production; line supervisor scope", async ({ browser }) => {
  const mnt = await who("mnt", browser);
  const p = mnt.page;
  const m1 = seed.world.machine_codes.M1 ?? "";
  await go(p, "/maintenance/machines", "machines-table");
  await expect(p.getByTestId("kpi-breakdowns")).toBeVisible();
  const before = await p.getByTestId("downtime-row").count();
  await p.getByTestId("downtime-new").click();
  const d = p.getByTestId("downtime-dialog");
  await d.getByTestId("dt-machine").selectOption(seed.world.machines.M1 ?? "");
  await d.getByTestId("dt-kind").selectOption("BREAKDOWN");
  await d.getByTestId("dt-reason").fill(`خرابی ساختگی ${RUN} (${SYN_LABEL})`);
  const now = Date.now();
  await d.getByTestId("dt-start").fill(tehranLocal(now - 30 * 60_000));
  await d.getByTestId("dt-est").fill(tehranLocal(now + 3 * 3_600_000));
  await d.getByTestId("dt-submit").click();
  await expect(d).toBeHidden();
  await expect(p.getByTestId("downtime-row")).toHaveCount(before + 1);
  const row = p.getByTestId("machine-row").filter({ hasText: m1 });
  await expect(row.getByTestId("machine-effect")).toContainText("توقف عملیات");
  // maintenance and production may release (matrix v5.0); here production releases it
  await expect(p.getByTestId("downtime-row").filter({ hasText: m1 }).getByTestId("downtime-release")).toBeVisible();
  await expectNoAxeViolations(p);

  const pm = await who("pm", browser);
  await go(pm.page, "/maintenance/machines", "downtime-table");
  await pm.page.getByTestId("downtime-row").filter({ hasText: m1 }).getByTestId("downtime-release").click();
  const rd = pm.page.getByTestId("downtime-release-dialog");
  await rd.getByTestId("release-at").fill(tehranLocal(Date.now()));
  await rd.getByTestId("release-submit").click();
  await expect(rd).toBeHidden();
  await expect(pm.page.getByTestId("downtime-row").filter({ hasText: m1 })).toHaveCount(0);
  await shots5(pm.page, "machines", async () => {
    await expect(pm.page.getByTestId("machines-table")).toBeVisible();
  });

  // the line supervisor of line 1 sees only line-1 machines and may record a downtime there
  const lsup = await who("lsup", browser);
  await go(lsup.page, "/maintenance/machines", "machines-table");
  await expect(lsup.page.getByTestId("machine-row")).toHaveCount(1);
  await expect(lsup.page.getByTestId("machine-row")).toContainText(m1);
  await expect(lsup.page.getByTestId("downtime-new")).toBeEnabled();
});

test("denied roles: viewer and line supervisor see disabled actions or the honest forbidden state", async ({ browser }) => {
  const viewer = await who("viewer", browser);
  const v = viewer.page;
  await go(v, `/planning/programs/${seed.world.program_id}`, "program-structure");
  await expect(v.getByTestId("version-new")).toBeDisabled();
  await expect(v.getByTestId("program-new")).toHaveCount(0);
  await go(v, "/maintenance/machines", "machines-table");
  await expect(v.getByTestId("downtime-new-disabled")).toBeDisabled();
  await expect(v.getByTestId("downtime-release")).toHaveCount(0);
  await expect(v.getByTestId("downtime-cancel")).toHaveCount(0);
  await go(v, "/planning/schedule", "schedule-gantt");
  await expect(v.getByTestId("repair-open")).toBeDisabled();
  await expect(v.getByTestId("ft-new")).toHaveCount(0);
  // REV-0538 (05.7): the viewer holds capacity read but not roster read - no per-person capacity, stated honestly
  await go(v, `/planning/scenarios/${seed.world.what_if_scenario_id}`, "scenario-transfer");
  await expect(v.getByTestId("kpi-persons")).toContainText("نیاز به مجوز مشاهدهٔ نفرات");
  await expect(v.getByTestId("kpi-persons")).toContainText("—");

  const cm = await who("cm", browser);
  await go(cm.page, "/planning/scenarios", "state-forbidden");
  const lsup = await who("lsup", browser);
  await go(lsup.page, "/planning/programs", "state-forbidden");
  await expectNoAxeViolations(lsup.page);
});
