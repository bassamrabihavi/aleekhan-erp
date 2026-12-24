// PHASE_07 / 07.5 E2E of page 48 (hall board) against the real stack (see phase07-terminal.spec.ts). The board only reads:
// no write, so no double tap here. What the wall may show is DEC-121 (a), PROVISIONAL.
import { expect, test, type Page } from "@playwright/test";

import { SCREENSHOT_DIR } from "./env";
import { expectNoAxeViolations } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { go7, seedPhase07, shots7, status, writes, type Seed7, type Who7 } from "./phase07-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);

const URL48 = "/production/hall-board";
let seed: Seed7;
const s: Partial<Record<Who7, Session>> = {};
async function who(k: Who7, browser: Parameters<typeof login>[0]): Promise<Page> {
  s[k] ??= await login(browser, seed.people[k]);
  return s[k].page;
}

test.beforeAll(() => { seed = seedPhase07(Date.now().toString(36).slice(-5)); });
test.afterAll(async () => { for (const x of Object.values(s)) await x.ctx.close(); });

test("the board shows lines and states only: no person, serial, batch or percent, neither in the page nor in the answer", async ({ browser }) => {
  const p = await who("pm", browser);
  const w = writes(p);
  await go7(p, URL48, "hall-grid");
  // the two lines of this run, on whichever page of the board they stand: other specs leave lines behind (REV-1057)
  const states = await p.evaluate(async () => ((await (await fetch("/api/v1/production/public-board")).json()) as { lines: { line_code: string; line_title_fa: string; state: string }[] }).lines);
  const mine = (n: number) => states.findIndex((l) => l.line_code === `SYN-L${String(n)}-${seed.run.toUpperCase()}`);
  for (const [n, state] of [[1, "RUNNING"], [2, "NO_SHIFT"]] as const) {
    const at = mine(n);
    expect(at).toBeGreaterThanOrEqual(0);
    if (states.length > 4) await p.getByTestId("hall-pages").getByRole("button").nth(Math.floor(at / 4)).click();
    const card = p.getByTestId("hall-line").nth(at % 4);
    await expect(card).toContainText(n === 1 ? "خط ساختگی یک" : "خط ساختگی دو");
    await expect(card).toHaveAttribute("data-state", state);
  }
  await expect(p.getByTestId("kpi-achieved")).toContainText("تعیین نشده");
  await expect(p.getByTestId("kpi-risk")).toContainText("تعیین نشده");
  await expect(p.getByTestId("kpi-left").locator("strong")).toHaveText(/^[۰-۹]{2}:[۰-۹]{2}$/);
  const text = await p.getByTestId("hall-page").innerText();
  const body = await p.evaluate(async () => (await fetch("/api/v1/production/public-board")).text());
  for (const secret of ["اپراتور ساختگی", seed.w7.serial, seed.w7.batch_id, "WB-"]) {
    expect(text).not.toContain(secret);
    expect(body).not.toContain(secret);
  }
  expect(text).not.toContain("٪");
  await expect(p.getByText("شیفت ۲")).toHaveCount(0);
  await expectNoAxeViolations(p);
  await shots7(p, "48-hall");
  expect(w).toHaveLength(0);
});

test("full screen is the browser's: by keyboard in, the menu is gone, and out", async ({ browser }) => {
  const p = await who("pm", browser);
  await p.getByTestId("full-screen").focus();
  await p.keyboard.press("Enter");
  await expect(p.getByTestId("full-screen")).toHaveText("خروج از تمام‌صفحه");
  expect(await p.evaluate(() => (document.fullscreenElement as HTMLElement | null)?.dataset.testid)).toBe("hall-page");
  await expect(p.getByTestId("data-time")).toBeVisible();
  await p.screenshot({ path: `${SCREENSHOT_DIR}/phase07-48-full-screen.png` });
  await p.getByTestId("full-screen").click();
  await expect(p.getByTestId("full-screen")).toHaveText("نمایش تمام‌صفحه آزمایشی");
});

test("a stop of the whole line reaches the board, for the supervisor of that line only his line", async ({ browser }) => {
  const p = await who("sup", browser);
  await go7(p, "/production/supervisor", "people-table");
  await p.getByTestId("stop-open").click();
  await p.getByTestId("reason-choice-option").first().check();
  await p.getByTestId("step-go").click();
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("saved")).toContainText("توقف خط از ساعت");
  await go7(p, URL48, "hall-grid");
  await expect(p.getByTestId("hall-line")).toHaveCount(1);
  await expect(p.getByTestId("hall-line")).toHaveAttribute("data-state", "STOPPED");
  await expect(p.getByTestId("hall-alert")).toContainText("توقف باز");
  await expect(p.getByTestId("hall-page")).not.toContainText("علت ساختگی"); // the reason is not for the wall
});

test("without the permission: management and operators do not get the board", async ({ browser }) => {
  for (const k of ["viewer", "op"] as const) {
    const p = await who(k, browser);
    await p.goto(`/#${URL48}`);
    await p.reload();
    await expect(p.getByTestId("state-forbidden")).toBeVisible();
    await expect(p.getByTestId("hall-grid")).toHaveCount(0);
    expect(await status(p, "/production/public-board")).toBe(403);
  }
});

test("no network: the board stays, marked old; [simulated failure] error", async ({ browser }) => {
  const p = await who("pm", browser);
  await go7(p, URL48, "hall-grid");
  await s.pm?.ctx.setOffline(true);
  await expect(p.getByTestId("offline-strip")).toBeVisible();
  await expect(p.getByTestId("data-time")).toHaveAttribute("data-stale", "yes");
  await expect(p.getByTestId("hall-grid")).toBeVisible();
  await s.pm?.ctx.setOffline(false);
  await expect(p.getByTestId("offline-strip")).toHaveCount(0);
  await p.route("**/production/public-board", (route) => route.fulfill({ status: 503, json: { code: "UNAVAILABLE", message: "simulated" } }));
  await p.reload();
  await expect(p.getByTestId("state-error").first()).toBeVisible({ timeout: 20_000 });
  await p.unroute("**/production/public-board");
});
