// PHASE_07 / 07.5 E2E of page 48 (hall board) against the real stack (see phase07-terminal.spec.ts). The board only reads:
// no write, so no double tap here. What the wall may show is DEC-121 (a), PROVISIONAL.
import { expect, test, type Page } from "@playwright/test";

import { SCREENSHOT_DIR } from "./env";
import { expectNoAxeViolations } from "./phase01-helpers";
import { login, SYN_PW_P2, type Session } from "./phase02-helpers";
import { go7, python7, seedPhase07, shots7, status, writes, type Seed7, type Who7 } from "./phase07-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);

const URL48 = "/production/hall-board";
let seed: Seed7;
const s: Partial<Record<Who7, Session>> = {};
async function who(k: Who7, browser: Parameters<typeof login>[0]): Promise<Page> {
  s[k] ??= await login(browser, seed.people[k]);
  return s[k].page;
}

const fa = (n: number) => String(n).replace(/[0-9]/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)] ?? d);
const NAME = " دوخت سفارشی مجلسی زنانه با پرداخت دستی";
/** The real answer with `n` lines of its own; `alarms`: so many of them have every alert. */
async function boardOf(p: Page, n: number, alarms: number, name = NAME): Promise<void> {
  await p.unrouteAll({ behavior: "ignoreErrors" });
  await p.route("**/production/public-board", async (route) => {
    const r = await route.fetch();
    const lines = Array.from({ length: n }, (_, i) => ({ line_code: `SYN-W${String(i + 1)}`, line_title_fa: `خط ساختگی ${fa(i + 1)}${name}`, state: i < alarms ? "STOPPED" : "RUNNING", achievement_percent: null, achievement_state: "NOT_DECIDED", alert_codes: i < alarms ? ["STOP_OPEN", "MACHINE_DOWN", "BATCH_ON_QUALITY_HOLD"] : [] }));
    await route.fulfill({ response: r, json: { ...((await r.json()) as object), lines } });
  });
}
/** Everything of the wall that lies below or beside the screen, or outside its card. */
const lost = (p: Page): Promise<string[]> => p.evaluate(() => {
  const root = document.fullscreenElement ?? document.querySelector("html.p7wall .p7hall--full");
  if (!root) return ["no wall layout"];
  const out: string[] = root.scrollHeight > root.clientHeight ? ["scrolls"] : [];
  const inside = (e: Element, box: { top: number; bottom: number; left: number; right: number }) => {
    const r = e.getBoundingClientRect();
    return r.width === 0 || (r.top >= box.top - 1 && r.bottom <= box.bottom + 1 && r.left >= box.left - 1 && r.right <= box.right + 1);
  };
  const say = (e: Element) => `${e.tagName}.${e.getAttribute("class") ?? ""}`;
  if (document.documentElement.scrollHeight > innerHeight) out.push("page scrolls");
  for (const e of root.querySelectorAll("*")) if (!inside(e, { top: 0, left: 0, bottom: innerHeight, right: innerWidth })) out.push(say(e));
  for (const c of root.querySelectorAll('[data-testid="hall-line"]')) for (const e of c.querySelectorAll("*")) if (!inside(e, c.getBoundingClientRect())) out.push(`card ${say(e)}`);
  return out;
});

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
    const page = Math.floor(at / 4);
    if (states.length > 12) { while (!(await p.getByTestId("hall-range").innerText()).startsWith(fa(page * 4 + 1) + (page * 4 + 1 === states.length ? " از" : " تا"))) await p.getByTestId("hall-next").click(); }
    else if (states.length > 4) await p.getByTestId("hall-pages").getByRole("button").nth(page).click();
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

test("[simulated lines] a wall of three sizes: everything fits, all lines and all alerts come by themselves", async ({ browser }) => {
  const p = await who("pm", browser);
  await boardOf(p, 14, 7);
  try {
    for (const [width, height] of [[1920, 1080], [1366, 768], [3840, 2160]] as const) {
      await p.setViewportSize({ width, height });
      await go7(p, URL48, "hall-grid");
      await p.getByTestId("full-screen").click();
      await expect(p.getByTestId("hall-alert")).toHaveCount(3);
      expect(await lost(p), `${String(width)} x ${String(height)}`).toEqual([]);
      await p.screenshot({ path: `${SCREENSHOT_DIR}/phase07-48-wall-${String(width)}x${String(height)}.png` });
      if (width === 1920) {
        const lines = new Set<string>();
        const alerts = new Set<string>();
        await expect.poll(async () => {
          for (const x of await p.getByTestId("hall-line").locator("h3").allInnerTexts()) lines.add(x);
          for (const x of await p.getByTestId("hall-alert").locator("strong").allInnerTexts()) alerts.add(x);
          return [lines.size, alerts.size, (await lost(p)).length];
        }, { timeout: 75_000, intervals: [2_000] }).toEqual([14, 7, 0]);
        // no network: the board marks itself old and still fits
        await s.pm?.ctx.setOffline(true);
        await expect(p.getByTestId("offline-strip")).toBeVisible();
        expect(await lost(p)).toEqual([]);
        await s.pm?.ctx.setOffline(false);
        await expect(p.getByTestId("offline-strip")).toHaveCount(0);
      }
      await p.getByTestId("full-screen").click();
      await expect(p.getByTestId("full-screen")).toHaveText("نمایش تمام‌صفحه آزمایشی");
    }
  } finally {
    await p.setViewportSize({ width: 1440, height: 900 });
    await p.unrouteAll({ behavior: "ignoreErrors" });
  }
});

test("[simulated full screen of the browser] F11 and kiosk: the wall layout without the button, also at small resolutions; an ordinary window keeps the ordinary page", async ({ browser }) => {
  const p = await who("pm", browser);
  await boardOf(p, 14, 7);
  await go7(p, URL48, "hall-grid");
  await expect(p.locator(".p7hall--full")).toHaveCount(0);
  await expect(p.getByTestId("main-nav")).toBeVisible();
  // headless has no F11: the browser says «full screen» to the page as it does there
  await p.addInitScript(() => {
    const real = window.matchMedia.bind(window);
    window.matchMedia = (q: string) => (q === "(display-mode: fullscreen)" ? ({ matches: sessionStorage.getItem("syn-f11") === "1", media: q, addEventListener: () => undefined, removeEventListener: () => undefined } as unknown as MediaQueryList) : real(q));
  });
  await p.evaluate(() => { sessionStorage.setItem("syn-f11", "1"); });
  try {
    for (const [width, height] of [[1920, 1080], [1366, 768], [3840, 2160], [1024, 768], [1000, 560]] as const) {
      await p.setViewportSize({ width, height });
      await go7(p, URL48, "hall-grid");
      await expect(p.getByTestId("hall-alert")).toHaveCount(3);
      await expect(p.getByTestId("main-nav")).toBeHidden();
      expect(await lost(p), `${String(width)} x ${String(height)}`).toEqual([]);
    }
    await p.setViewportSize({ width: 390, height: 844 }); // a phone keeps the page that can be scrolled
    await go7(p, URL48, "hall-grid");
    await expect(p.getByTestId("hall-alert")).toHaveCount(7);
  } finally {
    await p.evaluate(() => { sessionStorage.removeItem("syn-f11"); });
    await p.setViewportSize({ width: 1440, height: 900 });
    await p.unrouteAll({ behavior: "ignoreErrors" });
    await go7(p, URL48, "hall-grid");
    await expect(p.locator(".p7hall--full")).toHaveCount(0);
  }
});

test("[simulated lines] long names, more lines and many alerts do not push the panels down; page buttons stay in one row", async ({ browser }) => {
  const p = await who("pm", browser);
  const at = async () => p.evaluate(async () => { await document.fonts.ready; await Promise.all(document.getAnimations().map((x) => x.finished.catch(() => undefined))); return ["hall-wall", "hall-alerts", "hall-public-data"].map((x) => Math.round((document.querySelector(`[data-testid="${x}"]`)?.getBoundingClientRect().top ?? 0) + scrollY)); });
  for (const [width, height] of [[1440, 900], [1180, 820], [768, 1024], [390, 844]] as const) {
    await p.setViewportSize({ width, height });
    await boardOf(p, 2, 0, "");
    await go7(p, URL48, "hall-grid");
    const before = await at();
    for (const [n, alarms, name] of [[2, 0, NAME], [12, 0, ""], [12, 12, NAME], [30, 12, NAME]] as const) {
      await boardOf(p, n, alarms, name);
      await go7(p, URL48, "hall-grid");
      const now = await at();
      now.forEach((y, i) => { expect(Math.abs(y - (before[i] ?? 0)), `${String(width)}: ${String(n)} lines, ${String(alarms)} alerts`).toBeLessThanOrEqual(3); });
      expect(await p.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      // state and figure beside or below each other, never over each other (REV-1225); a real percent is wider than the dash
      expect(await p.getByTestId("hall-line").evaluateAll((cards) => cards.filter((c) => {
        const big = c.querySelector(".p7hall__big");
        const chip = c.querySelector(".chip");
        if (!big || !chip) return true;
        const was = big.textContent;
        const text = chip.lastChild?.textContent ?? "";
        if (chip.lastChild) chip.lastChild.textContent = "شیفت باز نشده";
        big.textContent = "۱۰۰٪";
        const of = document.createRange();
        of.selectNodeContents(big);
        const [a, b] = [of.getBoundingClientRect(), chip.getBoundingClientRect()];
        // the ink of the figure, not the box of its font, which is much higher
        const mark = big.appendChild(document.createElement("span"));
        mark.style.cssText = "display:inline-block;width:0;height:0";
        const base = mark.getBoundingClientRect().bottom;
        const pen = document.createElement("canvas").getContext("2d");
        if (!pen) return true;
        const st = getComputedStyle(big);
        pen.font = `${st.fontWeight} ${st.fontSize} ${st.fontFamily}`;
        const ink = pen.measureText("۱۰۰٪");
        big.textContent = was;
        if (chip.lastChild) chip.lastChild.textContent = text;
        return a.left < b.right && b.left < a.right && base - ink.actualBoundingBoxAscent < b.bottom && b.top < base + ink.actualBoundingBoxDescent;
      }).length), `${String(width)}: ${String(n)} lines`).toBe(0);
      if (width === 390 && n === 12 && alarms === 12) await p.screenshot({ path: `${SCREENSHOT_DIR}/phase07-48-long-names-390.png`, fullPage: true });
      const bar = await p.locator(".p7hall__bar").evaluate((b) => [b.scrollWidth - b.clientWidth, ...[...b.querySelectorAll("button")].map((x) => x.getBoundingClientRect().top - (b.querySelector("button")?.getBoundingClientRect().top ?? 0))]);
      expect(bar.every((x) => x <= 0), String(bar)).toBe(true);
      // names whole, 44 px to press
      expect(await p.getByTestId("hall-line").locator("h3").evaluateAll((e) => e.every((x) => x.scrollWidth <= x.clientWidth && getComputedStyle(x).textOverflow === "clip"))).toBe(true);
      expect(await p.getByTestId("hall-pages").or(p.getByTestId("hall-grid")).first().evaluate((g) => {
        const out: string[] = [];
        for (const b of g.querySelectorAll("button")) {
          b.scrollIntoView({ block: "center" });
          const r = b.getBoundingClientRect();
          for (const dy of [-21, 21]) if (document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2 + dy) !== b) out.push(`${b.textContent} ${String(dy)}`);
          if (r.width < 44) out.push(`${b.textContent} ${String(r.width)}`);
        }
        return out;
      })).toEqual([]);
    }
  }
  // the alerts that do not fit are reached by keyboard
  const list = p.getByTestId("hall-alerts-list");
  await list.focus();
  await p.keyboard.press("End");
  await expect.poll(() => list.evaluate((e) => e.scrollTop)).toBeGreaterThan(0);
  await expectNoAxeViolations(p);
  await p.setViewportSize({ width: 1440, height: 900 });
  await p.unrouteAll({ behavior: "ignoreErrors" });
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

test("the account of the hall screen: first sign-in, only its board, and out as soon as the owner disables it", async ({ browser }) => {
  // the owner makes the account and gives it its one role, through the real services
  const name = `syn.e2e7.hall.${seed.run}`;
  const as_owner = `
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.identity import roles, users
from platform_core.identity.models import User
name, why = "${name}", "دلیل ساختگی آزمون"
`;
  python7(`${as_owner}
owner = person(username="syn.e2e7.owner.${seed.run}", display_name="مالک ساختگی (محیط آزمایشی — داده ساختگی)")
give_role(owner, "owner_admin")
o = caller(owner)
u = users.create_user(o, username=name, display_name="نمایشگر ساختگی سالن (محیط آزمایشی — داده ساختگی)", account_kind="DISPLAY", initial_password="${SYN_PW_P2}", reason=why)
roles.grant_role(o, user_id=u.pk, role_code="hall_display", scope_kind="GLOBAL", reason=why)
`);
  const ctx = await browser.newContext({ locale: "fa-IR", timezoneId: "Asia/Tehran", viewport: { width: 1440, height: 900 } });
  try {
    const p = await ctx.newPage();
    const asked = new Set<string>();
    p.on("request", (r) => { const u = new URL(r.url()); if (u.pathname.startsWith("/api/v1/")) asked.add(u.pathname.replace("/api/v1", "")); });
    await p.goto("/#/");
    await p.getByTestId("login-username").fill(name);
    await p.getByTestId("login-password").fill(SYN_PW_P2);
    await p.getByTestId("login-submit").click();
    // the first password is for once
    const fresh = `${SYN_PW_P2}-Hall`;
    await p.getByTestId("pw-current").fill(SYN_PW_P2);
    await p.getByTestId("pw-new").fill(fresh);
    await p.getByTestId("pw-repeat").fill(fresh);
    await p.getByTestId("pw-submit").click();
    const board = p.getByTestId("hall-grid");
    await expect(board.or(p.getByTestId("login-username"))).toBeVisible();
    if (!(await board.isVisible())) {
      await p.getByTestId("login-username").fill(name);
      await p.getByTestId("login-password").fill(fresh);
      await p.getByTestId("login-submit").click();
    }
    await expect(board).toBeVisible({ timeout: 30_000 });
    // no person on the wall and none in the answer
    const text = await p.locator("body").innerText();
    const body = await p.evaluate(async () => (await fetch("/api/v1/production/public-board")).text());
    for (const secret of ["اپراتور ساختگی", "سرپرست ساختگی", "مدیر تولید ساختگی", seed.w7.serial, "WB-"]) {
      expect(text).not.toContain(secret);
      expect(body).not.toContain(secret);
    }
    // no other page: every address shows the board, and nothing else was asked for
    for (const hash of ["/", "/production/supervisor", "/production/terminal", "/maintenance/machines", "/org", "/me/sessions"]) {
      await go7(p, hash, "hall-grid");
      await expect(p.locator("main .page")).toHaveCount(1);
      await expect(p.locator("main .page")).toHaveAttribute("data-testid", "hall-page");
    }
    // without the button: the wall layout, all lines and alerts by themselves, nothing cut (REV-1221)
    await expect(p.getByTestId("main-nav")).toBeHidden();
    await boardOf(p, 14, 7);
    for (const [width, height] of [[1920, 1080], [1366, 768], [3840, 2160], [1366, 650], [1080, 1920]] as const) {
      await p.setViewportSize({ width, height });
      await go7(p, URL48, "hall-grid");
      await expect(p.getByTestId("hall-alert")).toHaveCount(3);
      expect(await lost(p), `${String(width)} x ${String(height)}`).toEqual([]);
      await p.screenshot({ path: `${SCREENSHOT_DIR}/phase07-48-display-wall-${String(width)}x${String(height)}.png` });
      if (height === 768) {
        const lines = new Set<string>();
        await expect.poll(async () => {
          for (const x of await p.getByTestId("hall-line").locator("h3").allInnerTexts()) lines.add(x);
          return lines.size;
        }, { timeout: 75_000, intervals: [2_000] }).toBe(14);
      }
    }
    // a tablet and a phone: the ordinary page, readable, with all alerts; its lines turn too
    for (const [width, height] of [[1180, 820], [1024, 768], [768, 1024], [390, 844]] as const) {
      await p.setViewportSize({ width, height });
      await go7(p, URL48, "hall-grid");
      await expect(p.getByTestId("hall-alert")).toHaveCount(7);
      expect(await p.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      expect(await p.getByTestId("hall-page").evaluate((e) => Math.min(...[...e.querySelectorAll("*")].filter((x) => x.childNodes.length > 0 && [...x.childNodes].some((c) => c.nodeType === 3 && c.textContent?.trim()) && x.getBoundingClientRect().width > 0).map((x) => Number.parseFloat(getComputedStyle(x).fontSize))))).toBeGreaterThanOrEqual(11);
    }
    const first = await p.getByTestId("hall-line").locator("h3").first().innerText();
    await expect(p.getByTestId("hall-line").locator("h3").first()).not.toHaveText(first, { timeout: 20_000 });
    await p.unrouteAll({ behavior: "ignoreErrors" });
    await p.setViewportSize({ width: 1440, height: 900 });
    await go7(p, URL48, "hall-grid");
    await expectNoAxeViolations(p);
    expect([...asked].filter((x) => !["/version", "/auth/login", "/auth/password/change", "/auth/session", "/me", "/me/permissions", "/production/public-board"].includes(x))).toEqual([]);
    // the technical status page too. It is public and may show for a moment, until the page knows who is signed in; its
    // probes hold nothing of the production
    await go7(p, "/status", "hall-grid");
    await expect(p.locator("main .page")).toHaveCount(1);
    await expect(p.getByTestId("hall-page")).toBeVisible();
    expect(new URL(p.url()).hash).toBe(`#${URL48}`); // so that the end of the session leads to the sign-in
    // and nothing on the screen leads to another page
    expect(await p.locator('a[href^="#/"]').evaluateAll((a) => a.map((x) => x.getAttribute("href")))).toEqual([`#${URL48}`]);
    await p.setViewportSize({ width: 390, height: 844 });
    await expect(p.locator(".bottomnav")).toHaveCount(0);
    await p.setViewportSize({ width: 1440, height: 900 });
    for (const x of ["/production/line-board", "/production/activities", "/maintenance/machines", "/admin/users", "/materials/items", "/documents", "/me/decision-inbox"]) expect(await status(p, x), x).toBe(403);
    await shots7(p, "48-hall-display");

    python7(`${as_owner}
o = caller(User.objects.get(username="syn.e2e7.owner.${seed.run}"))
users.disable_user(o, User.objects.get(username=name).pk, reason=why)
`);
    expect(await status(p, "/production/public-board")).toBe(401);
    // nobody touches the screen: its own next question ends it
    await expect(p.getByTestId("login-username")).toBeVisible({ timeout: 45_000 });
    await expect(board).toHaveCount(0);
    await p.getByTestId("login-username").fill(name);
    await p.getByTestId("login-password").fill(fresh);
    await p.getByTestId("login-submit").click();
    await expect(p.getByRole("alert").first()).toBeVisible();
    await expect(board).toHaveCount(0);
    // enabled again: the first thing after the sign-in is the wall, without a touch
    python7(`${as_owner}
o = caller(User.objects.get(username="syn.e2e7.owner.${seed.run}"))
users.enable_user(o, User.objects.get(username=name).pk, reason=why)
`);
    await p.getByTestId("login-username").fill(name);
    await p.getByTestId("login-password").fill(fresh);
    await p.getByTestId("login-submit").click();
    await expect(p.locator("html.p7wall .p7hall--full")).toBeVisible();
    // and it can be left without the menu
    await p.getByTestId("wall-logout").click();
    await expect(p.getByTestId("login-username")).toBeVisible();
  } finally {
    await ctx.close();
  }
});
