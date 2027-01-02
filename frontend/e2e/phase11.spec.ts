// PHASE_11 / 11.5 part A E2E against the real stack (scripts/e2e.sh: Django + throw-away PostgreSQL + Vite). Serial: the
// synthetic people, rules and job runs come from phase11-helpers.ts; no migration grants the proposed permissions
// (DEC-134), the seed does so in the throw-away database only.
//   RULE-01 (page 47): the author defines a rule, writes a DRAFT, adds a golden case and sends it; he cannot approve it
//          (DEC-111); a second person approves with MFA; publication waits for the invented decision DEC-999
//   RULE-02 (page 47): a module rule is read-only (DEC-133); a version put back is decided by a second person (DEC-135); a failed golden case is shown and
//          stops the submission; the simulation is queued and shows no invented figure
//   OPS-01 (page 36): measured parts, queues, events; no force stop (DEC-024); IT repeats a job and an event,
//          only the owner discards an event (DEC-139 (a))
//   [simulated failure] loading, error and stale states; keyboard; denied roles; axe; screenshots 1440/1180/768/390.
import { expect, test, type Page } from "@playwright/test";

import { answerStepUp, expectNoAxeViolations, SYN_LABEL } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { expectNames, seedPhase11, shots11, type Seed11, type Who11 } from "./phase11-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);
test.use({ actionTimeout: 15_000 });

const RUN = Date.now().toString(36).slice(-5);
let seed: Seed11;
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

/** The refusal of an action whose decision is open: a waiting state with the decision number, not an error. */
async function expectWaiting(scope: Page | ReturnType<Page["getByTestId"]>, decision: string): Promise<void> {
  const box = scope.getByTestId("rule-blocked").first();
  await expect(box).toBeVisible({ timeout: 15_000 });
  await expect(box).toContainText("منتظر تصمیم کارفرما");
  await expect(box).toContainText(decision);
  await expect(scope.getByTestId("action-error")).toHaveCount(0);
}

async function decide(x: Session, button: string, reason: string): Promise<void> {
  await x.page.getByTestId(button).first().click();
  await x.page.getByTestId("reason-input").fill(reason);
  await x.page.getByTestId("reason-submit").click();
  await answerStepUp(x.page, x.totp);
}

test.beforeAll(() => {
  seed = seedPhase11(RUN);
});

test.afterAll(async () => {
  for (const x of Object.values(s)) await x.ctx.close();
});

const NEW_RULE = `قاعده آزمون دونفره ${RUN} (ساختگی)`;
let ruleHash = "";

test("RULE-01 (page 47): draft, golden case and submission by the author; approval by a second person with MFA; publication waits", async ({ browser }) => {
  const author = await who("author", browser);
  const p = author.page;
  await go(p, "/rules", "rules-table");
  await expect(p.getByTestId("env-banner")).toContainText(SYN_LABEL);
  await p.getByTestId("rule-new").click();
  await p.getByTestId("open-new-rule").click();
  await p.getByTestId("rule-label").fill(NEW_RULE);
  await p.getByTestId("rule-decision").fill("DEC-999");
  await p.getByTestId("rule-key").fill(`syn_two_person_${RUN}`);
  await p.getByTestId("rule-module").fill("platform");
  await p.getByTestId("rule-reason").fill("آزمون ساختگی");
  await p.getByTestId("new-rule-submit").click();
  // straight on to the first DRAFT of the new rule
  await expect(p.getByTestId("revision-dialog")).toBeVisible({ timeout: 15_000 });
  await p.getByTestId("input-add").click();
  await p.getByTestId("input-key-0").fill("syn_input");
  await p.getByTestId("expr-op-0").selectOption("ADD");
  await p.getByTestId("expr-op-0.0").selectOption("VARIABLE");
  await p.getByTestId("expr-variable-0.0").selectOption("syn_input");
  await p.getByTestId("expr-literal-0.1").fill("1");
  await expect(p.getByTestId("expression-text")).toHaveText("syn_input + 1");
  await p.getByTestId("revision-date").fill("1420/01/01");
  await p.getByTestId("rule-reason").fill("پیش‌نویس ساختگی");
  await p.getByTestId("revision-submit").click();
  await expect(p.getByTestId("rule-dossier")).toBeVisible({ timeout: 15_000 });
  await expect(p.getByTestId("revision-status")).toContainText("پیش‌نویس");
  ruleHash = new URL(p.url()).hash.slice(1);

  // without a golden case the server refuses the submission
  await p.getByTestId("revision-submit-review").click();
  await expect(p.getByTestId("action-error").first()).toContainText("نمونه آزمون", { timeout: 15_000 });
  await p.getByTestId("case-add").click();
  await p.getByTestId("case-input-syn_input").fill("2");
  await p.getByTestId("case-expected").fill("3");
  await p.getByTestId("case-source").fill("نمونه ساختگی");
  await p.getByTestId("case-submit").click();
  await expect(p.getByTestId("case-dialog")).toBeHidden({ timeout: 15_000 });
  await expect(p.getByTestId("case-1")).toContainText("syn_input = 2"); // read back from the server
  await expect(p.getByTestId("case-1")).toContainText("درست");
  await p.getByTestId("revision-submit-review").click();
  await expect(p.getByTestId("revision-status")).toContainText("منتظر تأیید", { timeout: 15_000 });
  await expect(p.getByTestId("author-note")).toContainText("DEC-111");
  await expect(p.getByTestId("revision-approve-disabled")).toBeDisabled();

  const checker = await who("checker", browser);
  const c = checker.page;
  await go(c, ruleHash, "revision-detail");
  await decide(checker, "revision-approve", "بررسی ساختگی");
  await expect(c.getByTestId("revision-status")).toContainText("منتظر انتشار", { timeout: 15_000 });
  await decide(checker, "revision-publish", "انتشار ساختگی");
  await expectWaiting(c.getByTestId("decide-dialog"), "DEC-999");
  await shots11(c, "page47-publish-waiting", async () => { await expect(c.getByTestId("rule-blocked")).toBeVisible(); });
  await c.keyboard.press("Escape");
  await expect(c.getByTestId("revision-status")).toContainText("منتظر انتشار"); // nothing changed

  // names of the people only for a reader who may see the users
  const [sees, blind] = [(await who("names", browser)).page, (await who("nameless", browser)).page];
  await expectNames({ sees, blind }, "revision-people", ["author ساختگی", "checker ساختگی"], /\/admin\/rules\/[^/]+\/revisions/, (x) => go(x, ruleHash, "revision-detail"));
  await shots11(sees, "page47-names", async () => { await expect(sees.getByTestId("revision-people")).toContainText("author ساختگی"); });
  await expectNoAxeViolations(sees);
});

test("RULE-02 (page 47): module rules read-only, a version put back needs a second person, failed case, simulation without figures", async ({ browser }) => {
  const checker = await who("checker", browser);
  const p = checker.page;
  await go(p, "/rules", "rules-table");
  await p.getByTestId("rule-open-capacity_solver_rule_set").click();
  await expect(p.getByTestId("module-rule")).toContainText("DEC-133");
  await expect(p.getByTestId("revision-new")).toHaveCount(0);

  await go(p, `/rules/${seed.w11.rule_ids.live ?? ""}`, "revision-detail");
  await p.getByTestId("revision-1").getByRole("button").click();
  await expect(p.getByTestId("rollback-note")).toContainText("DEC-135");
  await decide(checker, "revision-rollback", "بازگشت ساختگی");
  await expect(p.getByTestId("revision-3")).toContainText("منتظر تأیید", { timeout: 15_000 });
  await expect(p.getByTestId("revision-2")).toContainText("جاری"); // stays in force
  await expect(p.getByTestId("revision-diff")).toContainText("فرمول");
  await expect(p.getByTestId("revision-diff")).toContainText(/[۰-۹]{4} ساعت [۰-۹]{2}:/); // the start in the calendar of Tehran
  await expect(p.getByTestId("revision-diff")).not.toContainText(/\d{4}-\d{2}-\d{2}T/);
  await p.getByTestId("simulate-revision").click();
  await expect(p.getByTestId("simulation-state")).toContainText("در صف", { timeout: 15_000 });
  await go(p, `/rules/${seed.w11.rule_ids.live ?? ""}`, "revision-detail"); // a reload does not lose it
  await p.getByTestId("revision-1").getByRole("button").click();
  await expect(p.getByTestId("simulation-state")).toContainText("در صف", { timeout: 15_000 });
  await expect(p.getByTestId("simulation-time")).toContainText(/[۰-۹]{4} ساعت [۰-۹]{2}:/);
  await p.getByTestId("revision-3").getByRole("button").click();
  await expect(p.getByTestId("author-note")).toContainText("DEC-135");
  await expect(p.getByTestId("revision-approve-disabled")).toBeDisabled();
  await expectNoAxeViolations(p);
  await shots11(p, "page47-rollback-second-person", async () => { await expect(p.getByTestId("author-note")).toBeVisible(); });

  const second = await who("second", browser);
  const c2 = second.page;
  await go(c2, `/rules/${seed.w11.rule_ids.live ?? ""}`, "revision-detail");
  await c2.getByTestId("revision-3").getByRole("button").click();
  await decide(second, "revision-approve", "بررسی ساختگی");
  await expect(c2.getByTestId("revision-status")).toContainText("منتظر انتشار", { timeout: 15_000 });
  await decide(second, "revision-publish", "انتشار ساختگی");
  await expect(c2.getByTestId("revision-status")).toContainText("منتشرشده", { timeout: 15_000 });
  await expect(c2.getByTestId("revision-2")).toContainText("جایگزین‌شده");

  const author = await who("author", browser);
  const a = author.page;
  await go(a, `/rules/${seed.w11.rule_ids.draft ?? ""}`, "revision-detail");
  await expect(a.getByTestId("case-1")).toContainText("نادرست");
  await a.getByTestId("revision-submit-review").click();
  await expect(a.getByTestId("action-error").first()).toContainText("نتیجه مورد انتظار", { timeout: 15_000 });
});

test("RULE-03 (page 47): a rule for one unit, line, product or style", async ({ browser }) => {
  const p = (await who("author", browser)).page;
  const rule = `/rules/${seed.w11.rule_ids.empty ?? ""}`;
  for (const [no, level] of (["UNIT", "LINE", "PRODUCT", "STYLE"] as const).entries()) {
    const id = seed.scopes[level];
    await go(p, rule, "rule-dossier");
    await p.getByTestId("revision-new").click();
    await p.getByTestId("scope-level").selectOption(level);
    if (level === "STYLE") await p.getByTestId("scope-style-product").selectOption(seed.scopes.PRODUCT);
    await p.getByTestId(level === "UNIT" || level === "LINE" ? "scope-entity" : `scope-${level.toLowerCase()}`).selectOption(id);
    if (level === "STYLE") await expectNoAxeViolations(p);
    await p.getByTestId("expr-literal-0").fill(String(no + 1));
    await p.getByTestId("revision-date").fill("1420/01/01");
    await p.getByTestId("rule-reason").fill("دامنه ساختگی");
    await p.getByTestId("revision-submit").click();
    await expect(p.getByTestId("revision-dialog")).toBeHidden({ timeout: 15_000 });
    // read back from the server
    const saved = await p.evaluate(async (r) => ((await (await fetch(`/api/v1/admin${r}/revisions`)).json()) as { items: { revision_no: number; scope: unknown }[] }).items, rule);
    expect(saved.find((x) => x.revision_no === no + 1)?.scope).toEqual({ level, entity_id: id });
  }
});

test("page 47: screenshots and axe (list, dossier, editor)", async ({ browser }) => {
  const p = (await who("author", browser)).page;
  await go(p, "/rules", "rules-table");
  await expectNoAxeViolations(p);
  await shots11(p, "page47-rules", async () => { await expect(p.getByTestId("rule-row").first()).toBeVisible(); });
  await go(p, `/rules/${seed.w11.rule_ids.draft ?? ""}`, "case-1");
  await expectNoAxeViolations(p);
  await shots11(p, "page47-dossier", async () => { await expect(p.getByTestId("case-1")).toBeVisible(); });
  await p.getByTestId("revision-edit").click();
  await expect(p.getByTestId("revision-dialog")).toBeVisible();
  await expectNoAxeViolations(p);
  await shots11(p, "page47-editor", async () => { await expect(p.getByTestId("revision-dialog")).toBeVisible(); });
  await p.keyboard.press("Escape");
});

test("OPS-01 (page 36): parts, queues and events; no force stop; IT repeats, only the owner discards (DEC-139)", async ({ browser }) => {
  const ops = await who("ops", browser);
  const p = ops.page;
  await go(p, "/ops", "jobs-table");
  await expect(p.getByTestId("part-database")).toContainText("سالم");
  await expect(p.getByTestId("subsystems-panel")).not.toContainText(/[%٪]/);
  await expect(p.getByTestId("queue-event_outbox")).toBeVisible();
  await expect(p.getByTestId("events-table")).toContainText("SYN_FAILED");
  const failed = p.getByTestId("job-approval_expiry_sweep").first();
  await expect(failed).toContainText("ناموفق");
  for (const b of await p.getByTestId("job-force-disabled").all()) await expect(b).toBeDisabled();
  await expect(p.getByTestId("force-note")).toContainText("وجود ندارد (DEC-024)");
  // DEC-139 (a): IT repeats a failed job once ...
  await p.getByTestId("job-retry").first().click();
  await expect(p.getByTestId("job-retry-dialog")).toContainText("فقط مالک یا IT");
  await shots11(p, "page36-retry", async () => { await expect(p.getByTestId("job-retry-dialog")).toBeVisible(); });
  await p.keyboard.press("Escape");
  await decide(ops, "job-retry", "تکرار ساختگی");
  await expect(p.getByTestId("job-retry-dialog")).toHaveCount(0, { timeout: 15_000 });
  await expect(p.getByTestId("job-approval_expiry_sweep")).toHaveCount(2);
  await expect(p.getByTestId("job-approval_expiry_sweep").filter({ hasText: "در صف" })).toHaveCount(1);
  await decide(ops, "job-retry", "تکرار دوم ساختگی");
  await expect(p.getByTestId("job-retry-dialog").getByTestId("action-error")).toContainText("قبلاً تکرار شده است", { timeout: 15_000 });
  await p.keyboard.press("Escape");
  // ... and sends an event again; discarding it for good belongs to the owner alone
  await expect(p.getByTestId("dead-note")).toContainText("فقط با مالک");
  await expect(p.getByTestId("dead-letter-row")).toHaveCount(3);
  await decide(ops, "dead-discard", "کنار گذاشتن ساختگی");
  await expect(p.getByTestId("dead-letter-dialog").getByTestId("action-error")).toBeVisible({ timeout: 15_000 });
  await p.keyboard.press("Escape");
  await expect(p.getByTestId("dead-letter-row")).toHaveCount(3); // nothing changed
  await decide(ops, "dead-replay", "ارسال دوباره ساختگی");
  await expect(p.getByTestId("dead-letter-row")).toHaveCount(2, { timeout: 15_000 });
  const boss = await who("owner", browser);
  await go(boss.page, "/ops", "dead-letters-table");
  await decide(boss, "dead-discard", "کنار گذاشتن ساختگی");
  await expect(boss.page.getByTestId("dead-letter-row")).toHaveCount(1, { timeout: 15_000 });
  await p.getByTestId("job-filter").getByText("حفاظت‌شده").click();
  await expect(p.getByTestId("job-db_backup").first()).toBeVisible();
  await expect(p.getByTestId("job-cancel")).toHaveCount(0);
  await go(p, "/ops", "jobs-table");
  await expectNoAxeViolations(p);
  await shots11(p, "page36-ops", async () => { await expect(p.getByTestId("jobs-table")).toBeVisible(); });
});

test("OPS-02 (page 36): the viewing managers get the summary only: no job, no button (card 2027-01-02, REV-1294)", async ({ browser }) => {
  const p = (await who("manager", browser)).page;
  const answer = p.waitForResponse((r) => r.url().endsWith("/api/v1/admin/health"));
  await go(p, "/ops", "housekeeping-alerts");
  const jobs = ((await (await answer).json()) as { jobs: Record<string, unknown> }).jobs;
  expect(Object.keys(jobs).sort()).toEqual(["failed_24h", "housekeeping_alerts", "queued", "running"]);
  await expect(p.getByTestId("part-database")).toContainText("سالم");
  for (const id of ["jobs-table", "queues-table", "dead-letters-table", "self-test", "self-test-disabled"]) await expect(p.getByTestId(id)).toHaveCount(0);
  await expect(p.locator("[data-testid^='hk-']")).toHaveCount(0);
  await expect(p.getByTestId("dead-forbidden")).toHaveText("شما به این فهرست دسترسی ندارید.");
  await expectNoAxeViolations(p);
  await shots11(p, "page36-manager", async () => { await expect(p.getByTestId("housekeeping-alerts")).toBeVisible(); });
});

test("[simulated failure] loading, error and stale states of both pages", async ({ browser }) => {
  const p = (await who("viewer", browser)).page;
  let release: () => void = () => undefined;
  const gate = new Promise<void>((r) => { release = r; });
  await p.route("**/api/v1/admin/rules?**", async (route) => { await gate; await route.continue(); });
  await p.goto("/#/rules");
  await p.reload();
  await expect(p.getByTestId("state-loading").first()).toBeVisible({ timeout: 15_000 });
  release();
  await expect(p.getByTestId("rule-row").first()).toBeVisible({ timeout: 15_000 });
  await p.unroute("**/api/v1/admin/rules?**");
  const down = { status: 503, json: { code: "UNAVAILABLE", message: "simulated" } };
  await p.route("**/api/v1/admin/rules?**", (route) => route.fulfill(down));
  await p.reload();
  await expect(p.getByTestId("state-error").first()).toBeVisible({ timeout: 20_000 });
  await expect(p.getByTestId("rule-row")).toHaveCount(0);
  await shots11(p, "page47-error", async () => { await expect(p.getByTestId("state-error").first()).toBeVisible(); });
  await p.unroute("**/api/v1/admin/rules?**");

  // page 36 reads the queues every 30 s: the data already shown is kept and marked as old when a later read fails
  await go(p, "/ops", "queues-table");
  await p.route("**/api/v1/admin/queues", (route) => route.fulfill(down));
  await expect(p.getByTestId("queues-panel").getByTestId("state-stale")).toBeVisible({ timeout: 60_000 });
  await expect(p.getByTestId("queue-event_outbox")).toBeVisible();
  await p.unroute("**/api/v1/admin/queues");
});

test("keyboard: tabs, a rule and its dialog with the keyboard only (Enter / Tab / Escape)", async ({ browser }) => {
  const p = (await who("author", browser)).page;
  await go(p, "/rules", "rules-table");
  await p.getByTestId(`rule-open-${seed.w11.rule_keys.draft ?? ""}`).focus();
  await p.keyboard.press("Enter");
  await expect(p.getByTestId("rule-dossier")).toBeFocused();
  await p.getByTestId("revision-new").focus();
  await p.keyboard.press("Enter");
  await expect(p.getByTestId("revision-dialog")).toBeVisible();
  await p.keyboard.press("Tab");
  expect(await p.evaluate(() => !!document.activeElement?.closest("[data-testid=revision-dialog]"))).toBe(true);
  await p.keyboard.press("Escape");
  await expect(p.getByTestId("revision-dialog")).toBeHidden();
  const v = (await who("viewer", browser)).page;
  await go(v, "/rules", "rules-table");
  await v.getByTestId("p11-tabs").locator("a").first().focus();
  await v.keyboard.press("Enter");
  await expect(v).toHaveURL(/#\/ops/);
});

test("denied roles: a reader has disabled actions with the reason; without the permission nothing is read", async ({ browser }) => {
  const v = (await who("viewer", browser)).page;
  await go(v, `/rules/${seed.w11.rule_ids.review ?? ""}`, "revision-detail");
  await expect(v.getByTestId("rule-new-disabled")).toBeDisabled();
  await expect(v.getByTestId("revision-approve-disabled")).toBeDisabled();
  await go(v, "/ops", "jobs-table");
  await expect(v.getByTestId("job-retry-disabled").first()).toBeDisabled();
  await expect(v.getByTestId("dead-replay-disabled").first()).toBeDisabled();
  await expect(v.getByTestId("job-cancel")).toHaveCount(0);
  const d = (await who("denied", browser)).page;
  const asked: string[] = [];
  d.on("request", (r) => { if (r.url().includes("/api/v1/admin/rules")) asked.push(r.url()); });
  await go(d, "/rules", "page-rules");
  await expect(d.getByTestId("page-rules")).toContainText("DEC-134");
  expect(asked).toHaveLength(0);
  await expectNoAxeViolations(d);
  await shots11(d, "page47-denied", async () => { await expect(d.getByTestId("page-rules")).toBeVisible(); });
  // the server refuses too
  const status = await d.evaluate(async () => (await fetch("/api/v1/admin/rules")).status);
  expect(status).toBe(403);
});

// last, because the test above needs this revision while it waits
test("RULE-04 (page 47): the second person rejects a rule", async ({ browser }) => {
  const checker = await who("checker", browser);
  const c = checker.page;
  await go(c, `/rules/${seed.w11.rule_ids.review ?? ""}`, "revision-detail");
  await decide(checker, "revision-reject", "رد ساختگی");
  await expect(c.getByTestId("revision-status")).toContainText("ردشده", { timeout: 15_000 });
  await expect(c.getByTestId("revision-publish")).toHaveCount(0);
});
