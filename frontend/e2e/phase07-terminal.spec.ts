// PHASE_07 / 07.5 E2E of page 23 (operator terminal) against the real stack: Django with a throw-away PostgreSQL database and
// Vite. Synthetic people and work (phase07-seed.ts). Quality and Warehouse are a test double for the seeded batches only
// (e2e/phase07_server.py); for the other batch the server refuses as it does today.
//   success (output, scrap, pause / resume, start, close, correction), refusal, double tap, an answer that is lost after the
//   server has booked it, no network, another line, missing permission, keyboard, axe, simulated states, screenshots.
import { expect, test, type Page } from "@playwright/test";

import { expectNoAxeViolations, SYN_LABEL } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { go7, seedPhase07, shots7, status, writes, type Seed7, type Who7 } from "./phase07-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);

const URL23 = "/production/terminal";
let seed: Seed7;
const s: Partial<Record<Who7, Session>> = {};
async function who(k: Who7, browser: Parameters<typeof login>[0]): Promise<Page> {
  s[k] ??= await login(browser, seed.people[k]);
  return s[k].page;
}
const fa = (n: number) => String(n).replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)] ?? d);
const done = (p: Page, n: number) => expect(p.getByTestId("tile-done")).toHaveText(fa(n));
async function output(p: Page, typed: string): Promise<void> {
  await p.getByTestId("do-output").click();
  await p.getByTestId("pieces").fill(typed);
}

test.beforeAll(() => { seed = seedPhase07(Date.now().toString(36).slice(-5)); });
test.afterAll(async () => { for (const x of Object.values(s)) await x.ctx.close(); });

test("the page shows the own work, the open shift and the time of the data; no SWU figure", async ({ browser }) => {
  const p = await who("op", browser);
  await go7(p, URL23, "recent-table");
  await expect(p.getByText(SYN_LABEL).first()).toBeVisible();
  await done(p, 3);
  await expect(p.getByTestId("tile-left")).toHaveText("۳");
  await expect(p.getByTestId("kpi-serial")).toContainText(fa(Number(seed.w7.serial)));
  await expect(p.getByTestId("kpi-target")).toContainText("تعیین نشده");
  await expect(p.getByTestId("recent-row")).toHaveCount(3); // the entries of the colleague are not listed
  await expect(p.getByTestId("data-time")).toHaveAttribute("data-stale", "no");
  await expectNoAxeViolations(p);
  await shots7(p, "23-terminal");
});

test("output: Persian digits; two taps count once", async ({ browser }) => {
  const p = await who("op", browser);
  const w = writes(p);
  await output(p, "۱");
  await expect(p.getByTestId("step-go")).toContainText("ثبت ۱ عدد سالم");
  await p.getByTestId("step-go").dblclick();
  await expect(p.getByTestId("saved")).toContainText("۱ عدد سالم ثبت شد");
  await done(p, 4);
  await expect(p.getByTestId("recent-row")).toHaveCount(4);
  expect(w).toHaveLength(1);
});

test("more than what is there is refused in Persian and nothing is booked", async ({ browser }) => {
  const p = await who("op", browser);
  await output(p, "999");
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("output-dialog")).toContainText("بیشتر از تعدادی است که از مرحله قبل رسیده است");
  await expect(p.getByTestId("not-saved")).toHaveCount(0);
  await p.keyboard.press("Escape");
  await done(p, 4);
});

test("the answer is lost after the server booked it: «ذخیره نشد», the retry has the same key and counts once", async ({ browser }) => {
  const p = await who("op", browser);
  const w = writes(p);
  let cut = true;
  await p.route("**/outputs", async (route) => {
    if (!cut) return route.continue();
    cut = false;
    await route.fetch(); // the server has it
    return route.abort("connectionreset"); // the person does not know
  });
  await output(p, "1");
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("not-saved")).toContainText("ذخیره نشد");
  await expect(p.getByTestId("saved")).toHaveCount(0);
  await p.screenshot({ path: `${process.env.E2E_SCREENSHOT_DIR ?? "test-results"}/phase07-23-not-saved.png` });
  await p.getByTestId("retry-same").click();
  await expect(p.getByTestId("saved")).toBeVisible();
  await done(p, 5);
  expect(w).toHaveLength(2);
  expect(w[0]?.key).toBeTruthy();
  expect(w[1]?.key).toBe(w[0]?.key);
  await p.unroute("**/outputs");
});

test("without a network nothing can be recorded; after it nothing was sent late", async ({ browser }) => {
  const p = await who("op", browser);
  const w = writes(p);
  await s.op?.ctx.setOffline(true);
  await expect(p.getByTestId("offline-strip")).toContainText("ارتباط قطع است");
  for (const t of ["do-start", "do-output", "do-pause", "do-scrap", "do-close"]) await expect(p.getByTestId(t)).toBeDisabled();
  await expect(p.getByTestId("data-time")).toHaveAttribute("data-stale", "yes");
  await p.screenshot({ path: `${process.env.E2E_SCREENSHOT_DIR ?? "test-results"}/phase07-23-offline.png`, fullPage: true });
  await s.op?.ctx.setOffline(false);
  await expect(p.getByTestId("offline-strip")).toHaveCount(0);
  await expect(p.getByTestId("do-output")).toBeEnabled();
  await done(p, 5);
  expect(w).toHaveLength(0);
});

test("scrap with its reason; the own wrong entry is reversed and stays in the list", async ({ browser }) => {
  const p = await who("op", browser);
  await p.getByTestId("do-scrap").click();
  await p.getByTestId("pieces-plus").click();
  await p.getByTestId("step-go").click();
  await p.getByTestId("reason-choice-option").first().check();
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("saved")).toContainText("ضایعات ثبت شد");
  await expect(p.getByTestId("tile-left")).toHaveText("۰");
  const first = p.getByTestId("recent-row").first();
  await expect(first).toContainText("ثبت شده");
  await first.getByTestId("recent-fix").click();
  await p.getByTestId("reverse-dialog").getByRole("textbox").fill("دلیل ساختگی آزمون");
  await p.getByRole("button", { name: "برگرداندن این ثبت" }).click();
  await expect(p.getByTestId("saved")).toContainText("برگشت خورد");
  await expect(p.getByTestId("tile-left")).toHaveText("۱");
  await expect(p.getByTestId("recent-row").first().getByTestId("recent-fix")).toHaveCount(0);
});

test("pause with a reason, then resume, with the keyboard only", async ({ browser }) => {
  const p = await who("op", browser);
  await p.getByTestId("do-pause").focus();
  await p.keyboard.press("Enter");
  await expect(p.getByTestId("pause-dialog")).toBeVisible();
  await p.getByTestId("reason-choice-option").first().focus();
  await p.keyboard.press("Space");
  await p.getByTestId("step-go").focus();
  await p.keyboard.press("Enter");
  await expect(p.getByTestId("saved")).toContainText("توقف ثبت شد");
  await expect(p.getByTestId("do-output")).toBeDisabled();
  await expect(p.getByTestId("do-start")).toBeEnabled(); // «saved» is said before the lists are fresh
  await p.getByTestId("do-start").focus();
  await p.keyboard.press("Enter");
  await p.getByTestId("step-go").focus();
  await p.keyboard.press("Enter");
  await expect(p.getByTestId("saved")).toContainText("ادامه یافت");
  await expect(p.getByTestId("do-output")).toBeEnabled();
});

test("start: work the server cannot clear is shown with its reason; the ready work starts, and is closed", async ({ browser }) => {
  const p = await who("op", browser);
  await p.getByTestId("do-close").click();
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("saved")).toContainText("کار بسته شد");
  await p.getByTestId("do-start").click();
  const options = p.getByTestId("work-choice").locator("label");
  await expect(options.filter({ hasText: "قابل شروع نیست" }).first()).toBeVisible(); // the batch nobody answers for
  await shots7(p, "23-start-choice");
  const free = p.locator("[data-testid=work-choice-option]:not(:disabled)").first();
  await free.check();
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("start-what")).toBeVisible();
  await p.getByTestId("start-station").selectOption({ index: 1 });
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("saved")).toContainText("شروع شد");
  await expect(p.getByTestId("do-output")).toBeEnabled();
  await p.getByTestId("my-figures").click();
  await expect(p.getByTestId("mine-table")).toContainText("تعیین نشده");
  await p.keyboard.press("Escape");
});

test("the operator of another line sees his own line only", async ({ browser }) => {
  const p = await who("op2", browser);
  await go7(p, URL23, "recent-table");
  await expect(p.getByTestId("fact-line")).toContainText("خط ساختگی دو");
  await expect(p.getByTestId("recent-row")).toHaveCount(0);
  await expect(p.getByTestId("alerts")).toContainText("شیفت امروز این خط هنوز باز نشده است");
  expect(await status(p, `/production/activities/${seed.w7.running_activity_id}`)).toBe(404);
  expect(await status(p, `/production/shifts/${seed.w7.shift_id}/operator-performance`)).toBe(404);
});

test("roles without the shop floor: an honest page without data", async ({ browser }) => {
  const p = await who("viewer", browser);
  await p.goto(`/#${URL23}`);
  await p.reload();
  await expect(p.getByTestId("terminal-page")).toContainText("دسترسی");
  await expect(p.getByTestId("work-panel")).toHaveCount(0);
  expect(await status(p, "/production/terminal/my-work")).toBe(403);
});

test("[simulated failure] loading, error and stale states", async ({ browser }) => {
  const p = await who("op", browser);
  let release: () => void = () => undefined;
  const gate = new Promise<void>((r) => { release = r; });
  await p.route("**/terminal/my-work", async (route) => { await gate; await route.continue(); });
  await p.goto(`/#${URL23}`);
  await p.reload();
  await expect(p.getByTestId("state-loading").first()).toBeVisible();
  release();
  await expect(p.getByTestId("recent-row").first()).toBeVisible();
  await p.unroute("**/terminal/my-work");
  await p.route("**/terminal/my-work", (route) => route.fulfill({ status: 503, json: { code: "UNAVAILABLE", message: "simulated" } }));
  await p.getByTestId("refresh").click();
  await expect(p.getByTestId("data-time")).toHaveAttribute("data-stale", "yes", { timeout: 20_000 }); // old data stays, marked
  await p.reload();
  await expect(p.getByTestId("state-error").first()).toBeVisible({ timeout: 20_000 });
  await p.unroute("**/terminal/my-work");
});
