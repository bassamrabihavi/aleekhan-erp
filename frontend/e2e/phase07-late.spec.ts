// PHASE_07 / 07.5 E2E, rework 2, on the real stack: a write that reaches the server after it was dropped books nothing
// (REV-1071), and the own change on a slow network is a success, not «changed meanwhile» (REV-1072). Simulated: the
// late delivery (the browser keeps the request back; it is sent afterwards with the same key and body) and the slow lists.
import { expect, test, type Page, type Request } from "@playwright/test";

import { SCREENSHOT_DIR } from "./env";
import { login, type Session } from "./phase02-helpers";
import { go7, seedPhase07, writes, type Seed7, type Who7 } from "./phase07-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(120_000);

const URL23 = "/production/terminal";
const URL28 = "/production/supervisor";
const SLOW_MS = 6_000;
let seed: Seed7;
const s: Partial<Record<Who7, Session>> = {};
async function who(k: Who7, browser: Parameters<typeof login>[0]): Promise<Page> {
  s[k] ??= await login(browser, seed.people[k]);
  return s[k].page;
}
async function one(p: Page): Promise<void> {
  await p.getByTestId("do-output").click();
  await p.getByTestId("pieces").fill("1");
  await p.getByTestId("step-go").click();
}
/** The kept request, delivered now by the same signed-in browser. */
const deliver = (p: Page, r: Request) =>
  p.evaluate(async ([url, headers, body]) => {
    const a = await fetch(url, { method: "POST", headers, body });
    return [a.status, ((await a.json()) as { errors?: { code: string }[] }).errors?.[0]?.code ?? ""];
  }, [r.url(), Object.fromEntries(Object.entries(r.headers()).filter(([k]) => /^(content-type|accept|x-csrftoken|idempotency-key|if-match)$/.test(k))), r.postData()] as const);

/** [simulated] Every list that `path` matches takes 6 s from now on. */
const slowLists = (p: Page, path: RegExp) =>
  p.route(path, async (route) => {
    if (route.request().method() === "GET") await new Promise((r) => { setTimeout(r, SLOW_MS); });
    await route.continue().catch(() => undefined);
  });
/** Collects every appearance of «changed meanwhile» or «no longer there», however short. */
async function watchAlarms(p: Page): Promise<() => Promise<string[]>> {
  await p.evaluate(() => {
    const seen: string[] = [];
    (window as unknown as { alarms: string[] }).alarms = seen;
    new MutationObserver(() => { for (const x of document.querySelectorAll("[data-testid=changed],[data-testid=gone-dialog]")) seen.push(x.textContent); }).observe(document.body, { childList: true, subtree: true, characterData: true });
  });
  return () => p.evaluate(() => (window as unknown as { alarms: string[] }).alarms);
}

test.beforeAll(() => { seed = seedPhase07(Date.now().toString(36).slice(-5)); });
test.afterAll(async () => { for (const x of Object.values(s)) await x.ctx.close(); });

test("the request arrives after «رها کردن»: refused, and only the new entry counts", async ({ browser }) => {
  const p = await who("op", browser);
  await go7(p, URL23, "recent-table");
  const rows = await p.getByTestId("recent-row").count();
  const kept: Request[] = [];
  await p.route("**/outputs", async (route) => { kept.push(route.request()); await route.abort("connectionreset"); }, { times: 1 });
  const w = writes(p);
  await one(p);
  await expect(p.getByTestId("not-saved")).toContainText("نتیجه معلوم نیست");
  await p.getByTestId("abandon").click();
  await expect(p.getByTestId("dropped")).toContainText("ثبت نشده است");
  await one(p);
  await expect(p.getByTestId("saved")).toContainText("شماره رسید");
  await expect(p.getByTestId("recent-row")).toHaveCount(rows + 1);
  await expect(p.getByTestId("do-output")).toBeFocused(); // keyboard: back to the button of the action
  const late = kept[0];
  if (!late) throw new Error("no request was kept");
  expect(await deliver(p, late)).toEqual([409, "COMMAND_CANCELLED"]);
  expect(await deliver(p, late)).toEqual([409, "COMMAND_CANCELLED"]);
  await p.reload();
  await expect(p.getByTestId("recent-row")).toHaveCount(rows + 1);
  expect(new Set(w.map((x) => x.key)).size).toBe(2);
});

test("dropped, but the lists did not come: «ارسال دوباره» of the dropped entry says that nothing was saved", async ({ browser }) => {
  const p = await who("op", browser);
  const rows = await p.getByTestId("recent-row").count();
  await p.route("**/outputs", (route) => route.abort("connectionreset"), { times: 1 });
  await one(p);
  await expect(p.getByTestId("not-saved")).toBeVisible();
  await p.route("**/terminal/my-work", (route) => route.abort("connectionreset"));
  await p.getByTestId("abandon").click();
  await expect(p.getByTestId("stuck")).toBeVisible();
  await p.unroute("**/terminal/my-work");
  await p.getByTestId("retry-same").click();
  await expect(p.getByTestId("output-dialog")).toContainText("رها شده بود و چیزی از آن ثبت نشد");
  await p.getByRole("button", { name: "بستن", exact: true }).click();
  await expect(p.getByTestId("recent-row")).toHaveCount(rows);
});

test("a pause and a correction with slow lists: «saved» at once, no alarm", async ({ browser }) => {
  const p = await who("op", browser);
  const alarms = await watchAlarms(p);
  await slowLists(p, /\/terminal\/my-work/);
  await p.getByTestId("do-pause").click();
  await p.getByTestId("reason-choice-option").first().check();
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("saved")).toContainText("توقف ثبت شد", { timeout: 3_000 });
  await expect(p.getByTestId("pause-dialog")).toHaveCount(0);
  await expect(p.getByTestId("recent-fix").first()).toBeDisabled(); // nothing new before the lists are fresh
  await expect(p.getByTestId("terminal-page")).toContainText("ثبت شد؛ فهرست‌ها تازه می‌شود");
  await p.screenshot({ path: `${SCREENSHOT_DIR}/phase07-23-saved-lists-slow.png` });
  await expect(p.getByTestId("recent-fix").first()).toBeEnabled({ timeout: 15_000 });
  await p.getByTestId("recent-fix").first().click();
  await p.getByTestId("reason-input").fill("دلیل ساختگی آزمون");
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("saved")).toContainText("برگشت خورد", { timeout: 3_000 });
  await expect(p.getByTestId("terminal-page")).not.toContainText("فهرست‌ها تازه می‌شود", { timeout: 15_000 });
  expect(await alarms()).toEqual([]);
  await p.unrouteAll({ behavior: "ignoreErrors" });
});

test("a handover with a slow list of shifts: «saved» at once, no alarm", async ({ browser }) => {
  const p = await who("sup", browser);
  await go7(p, URL28, "people-table");
  const alarms = await watchAlarms(p);
  // one list is slow, the others show the own change first
  await slowLists(p, /\/production\/line-board/);
  await p.getByTestId("handover-open").click();
  await p.getByTestId("handover-note").fill("یادداشت ساختگی آزمون");
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("saved")).toContainText("شیفت تحویل داده شد", { timeout: 3_000 });
  await expect(p.getByTestId("supervisor-page")).toContainText("ثبت شد؛ فهرست‌ها تازه می‌شود");
  await expect(p.getByTestId("supervisor-page")).not.toContainText("فهرست‌ها تازه می‌شود", { timeout: 15_000 });
  await expect(p.getByTestId("oversight")).toContainText("منتظر تأیید تحویل");
  expect(await alarms()).toEqual([]);
  await p.unrouteAll({ behavior: "ignoreErrors" });
});
