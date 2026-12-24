// PHASE_07 / 07.5 E2E of page 22 (production lines) against the real stack (see phase07-terminal.spec.ts). The page reads
// only: moving a resource is a scenario of PHASE_05, so there is no write, no double tap and no key to test here.
import { expect, test, type Page } from "@playwright/test";

import { expectNoAxeViolations } from "./phase01-helpers";
import { toFaDigits } from "../src/lib/format";
import { login, type Session } from "./phase02-helpers";
import { go7, seedPhase07, shots7, status, writes, type Seed7, type Who7 } from "./phase07-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);

const URL22 = "/production/lines";
let seed: Seed7;
const s: Partial<Record<Who7, Session>> = {};
async function who(k: Who7, browser: Parameters<typeof login>[0]): Promise<Page> {
  s[k] ??= await login(browser, seed.people[k]);
  return s[k].page;
}

test.beforeAll(() => { seed = seedPhase07(Date.now().toString(36).slice(-5)); });
test.afterAll(async () => { for (const x of Object.values(s)) await x.ctx.close(); });

test("the production manager sees every line, the running work first, and no SWU figure", async ({ browser }) => {
  const p = await who("pm", browser);
  const w = writes(p);
  await go7(p, URL22, "lines-table");
  const rows = p.getByTestId("line-row");
  // other spec files leave their own lines in the same database: this run's are found by the serial
  const mine = rows.filter({ hasText: toFaDigits(seed.w7.serial) });
  await expect(mine.first()).toContainText("خط ساختگی یک");
  await expect(mine.first()).toContainText("در حال انجام"); // running work stands before what only waits
  await expect(mine.first()).toContainText("۲ نفر");
  await expect(p.getByTestId("lines-table")).toContainText("خط ساختگی دو");
  await expect(p.getByTestId("kpi-lines").locator("strong")).toHaveText(/^[۰-۹]+$/);
  for (const t of ["kpi-output", "kpi-achieved", "fact-load"]) await expect(p.getByTestId(t)).toContainText("تعیین نشده");
  await expect(p.getByTestId("alerts")).toContainText("شیفت امروز باز نشده است");
  await expect(p.getByTestId("move-open")).toBeDisabled(); // proposes no scenario; the reason is in the title
  await expect(p.getByTestId("move-open")).toHaveAttribute("title", /برنامه‌ریزی/);
  await p.getByTestId("table-search").fill("دو");
  for (const r of await rows.all()) await expect(r).toContainText("دو");
  await p.getByTestId("table-search").fill("");
  await expectNoAxeViolations(p);
  await shots7(p, "22-lines");
  expect(w).toHaveLength(0);
});

test("a supervisor sees his own line only, and opens the scenarios by keyboard", async ({ browser }) => {
  const p = await who("sup2", browser);
  await go7(p, URL22, "lines-table");
  await expect(p.getByTestId("lines-table")).toContainText("خط ساختگی دو");
  await expect(p.getByTestId("lines-table")).not.toContainText("خط ساختگی یک");
  await expect(p.getByTestId("kpi-lines")).toContainText("از ۱ خط");
  await p.getByTestId("move-open").focus();
  await p.keyboard.press("Enter");
  await expect(p).toHaveURL(/#\/planning\/scenarios/);
});

test("management: the lines without stations, stops and names of people", async ({ browser }) => {
  const p = await who("viewer", browser);
  await go7(p, URL22, "lines-table");
  await expect(p.getByTestId("line-row").first()).toBeVisible();
  await expect(p.getByTestId("kpi-stopped")).toContainText("برای نقش شما نیست");
  await expect(p.getByTestId("lines-page")).not.toContainText("اپراتور ساختگی");
  expect(await status(p, "/production/downtimes")).toBe(403);
});

test("an operator does not get the page, neither in the menu nor from the server", async ({ browser }) => {
  const p = await who("op", browser);
  await p.goto(`/#${URL22}`);
  await p.reload();
  await expect(p.getByTestId("lines-page")).toContainText("دسترسی");
  await expect(p.getByTestId("lines-table")).toHaveCount(0);
  await expect(p.locator('nav a[href="#/production/lines"]')).toHaveCount(0);
  expect(await status(p, "/production/line-board")).toBe(403);
});

test("no network: old data is marked; [simulated failure] error and retry", async ({ browser }) => {
  const p = await who("pm", browser);
  await go7(p, URL22, "lines-table");
  await s.pm?.ctx.setOffline(true);
  await expect(p.getByTestId("offline-strip")).toBeVisible();
  await expect(p.getByTestId("data-time")).toHaveAttribute("data-stale", "yes");
  await expect(p.getByTestId("lines-table")).toBeVisible();
  await s.pm?.ctx.setOffline(false);
  await expect(p.getByTestId("offline-strip")).toHaveCount(0);
  await p.route("**/production/line-board**", (route) => route.fulfill({ status: 503, json: { code: "UNAVAILABLE", message: "simulated" } }));
  await p.reload();
  await expect(p.getByTestId("state-error").first()).toBeVisible({ timeout: 20_000 });
  await p.unroute("**/production/line-board**");
});
