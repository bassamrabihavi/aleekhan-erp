// PHASE_07 / 07.5 E2E of rework 5: a full hall. More people, more entries, an open stop and several alerts leave the panels of
// pages 22, 23 and 28 where they are; everything is reached by keyboard and nothing is hidden without a sign (REV-1961).
// 44 px for the text buttons (REV-1962), the focus after a helper is taken out (REV-1963). Real stack, synthetic data only.
import { expect, test, type Locator, type Page } from "@playwright/test";

import { VIEWPORTS } from "./env";
import { expectNoAxeViolations } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { go7, python7, seedPhase07, shots7, type Seed7, type Who7 } from "./phase07-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);

const PAGES = { sup: "/production/supervisor", op: "/production/terminal", pm: "/production/lines" } as const;
let seed: Seed7;
let far = "";
const s: Partial<Record<Who7, Session>> = {};
async function who(k: Who7, browser: Parameters<typeof login>[0]): Promise<Page> {
  s[k] ??= await login(browser, seed.people[k]);
  return s[k].page;
}
/** Top and height of every panel but the alerts of one column, which have no picture and close the page. */
const places = (p: Page) => p.evaluate(() => Object.fromEntries([...document.querySelectorAll<HTMLElement>(".p7t__grid [data-fid]")].filter((e) => e.dataset.fid !== "alerts" || innerWidth > 1100).map((e) => { const r = e.getBoundingClientRect(); return [e.dataset.fid ?? "", [Math.round(r.top + scrollY), Math.round(r.height)]]; })));
const before: Record<string, Awaited<ReturnType<typeof places>>> = {};
async function atEveryWidth(p: Page, then: (w: number) => Promise<void>): Promise<void> {
  for (const vp of VIEWPORTS) {
    await p.setViewportSize({ width: vp.width, height: vp.height });
    await p.waitForTimeout(500); // the side menu slides
    await then(vp.width);
  }
  await p.setViewportSize({ width: 1440, height: 900 });
  await p.waitForTimeout(400);
}
const small = (d: Locator, what: string) => d.locator(what).evaluateAll((all) => all.filter((e) => { const r = e.getBoundingClientRect(); return r.height > 0 && (r.height < 44 || r.width < 44); }).map((e) => `${e.textContent.slice(0, 40)} ${String(e.getBoundingClientRect().height)}`));

test.beforeAll(() => {
  seed = seedPhase07(Date.now().toString(36).slice(-5));
  far = `همکار ساختگی ${seed.run}`;
  python7(`
from platform_core.workforce.models import WorkforceMember
WorkforceMember.objects.filter(user_id="${seed.people.op2.user_id}").update(display_label="${far}")`);
});
test.afterAll(async () => { for (const x of Object.values(s)) await x.ctx.close(); });

test("the usual hall: where the panels are", async ({ browser }) => {
  for (const k of ["sup", "op", "pm"] as const) {
    const p = await who(k, browser);
    await go7(p, PAGES[k], "main-table");
    await atEveryWidth(p, async (w) => { before[`${k}${String(w)}`] = await places(p); });
  }
});

test("fifteen more people, ten more entries, an open stop: the panels stay, and each list says what is out of view", async ({ browser }) => {
  python7(`
import uuid
from datetime import timedelta
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.engine_fixtures import caller
from platform_core.engine.context import db_now
from platform_core.identity.models import User
from platform_core.production import downtimes, floor
from platform_core.production.models import BatchOperation, ProductionActivity
from platform_core.resources.models import LineInstance
line = LineInstance.objects.get(pk="${seed.w7.line_id}")
op, sup = (caller(User.objects.get(pk=x)) for x in ("${seed.people.op.user_id}", "${seed.people.sup.user_id}"))
for i in range(15): f5.member(home_line=line, display_label=f"نفر ساختگی افزوده {i + 1}")
act = ProductionActivity.objects.get(pk="${seed.w7.running_activity_id}")
def key(): return f"syn-{uuid.uuid4()}"
for i in range(5):
    e = floor.record_output(op, act.pk, good_qty=1, idempotency_key=key())
    floor.reverse_entry(op, e.pk, reason="برگشت ساختگی", expected_version=BatchOperation.objects.get(pk=act.batch_operation_id).row_version, idempotency_key=key())
downtimes.start_downtime(sup, line_id=line.pk, reason_code_id="${seed.w7.reasons.stop}", started_at=db_now() - timedelta(minutes=1))
`);
  for (const k of ["sup", "op", "pm"] as const) {
    const p = await who(k, browser);
    await go7(p, PAGES[k], "main-table");
    await atEveryWidth(p, async (w) => {
      const now = await places(p);
      for (const [name, [top = 0, height = 0]] of Object.entries(before[`${k}${String(w)}`] ?? {})) {
        expect(Math.abs((now[name]?.[0] ?? 0) - top), `${k} ${String(w)} ${name} top`).toBeLessThanOrEqual(4);
        expect(Math.abs((now[name]?.[1] ?? 0) - height), `${k} ${String(w)} ${name} height`).toBeLessThanOrEqual(4);
      }
      // no list is cut without its line
      expect(await p.locator(".p7scroll").evaluateAll((all) => all.filter((b) => b.scrollHeight > b.clientHeight + 1 && !b.nextElementSibling?.matches(".p7scroll__more")).map((b) => b.getAttribute("aria-label")))).toEqual([]);
    });
    await expectNoAxeViolations(p);
  }
  await shots7(await who("sup", browser), "28-full");
});

test("by keyboard: the table to its last row, the alerts to the last one; the line follows", async ({ browser }) => {
  const p = await who("sup", browser);
  await go7(p, PAGES.sup, "people-table");
  await p.setViewportSize({ width: 1180, height: 820 });
  const table = p.getByTestId("main-table");
  await expect(table.getByTestId("scroll-more")).toContainText("ردیف پایین‌تر");
  await table.getByTestId("scroll-box").focus();
  await p.keyboard.press("End");
  await expect(table.getByTestId("scroll-more")).not.toContainText("پایین‌تر");
  await expect(table.getByTestId("scroll-more")).toContainText("بالاتر");
  await expect(p.getByTestId("person-row").last()).toBeInViewport({ ratio: 0.9 });
  await expect(table.locator("thead th").first()).toBeInViewport(); // the names of the columns stay
  const alerts = p.getByTestId("alerts");
  await expect(alerts.getByTestId("alert")).toHaveCount(2);
  await expect(alerts.getByTestId("scroll-more")).toContainText("هشدار پایین‌تر");
  await alerts.getByTestId("scroll-box").focus();
  await p.keyboard.press("End");
  await expect(alerts.getByTestId("scroll-more")).not.toContainText("پایین‌تر");
  await expect(p.getByTestId("stops-open")).toBeInViewport({ ratio: 0.9 });
  // and with Tab alone the button of the alert comes into view
  await alerts.getByTestId("scroll-box").evaluate((e) => { e.scrollTop = 0; });
  await p.getByTestId("receive-open").focus();
  await p.keyboard.press("Tab");
  await expect(p.getByTestId("stops-open")).toBeFocused();
  await expect(p.getByTestId("stops-open")).toBeInViewport({ ratio: 0.9 });
  await p.setViewportSize({ width: 1440, height: 900 });
});

test("44 px for every button of the dialogs and of the alerts, also the text buttons", async ({ browser }) => {
  const p = await who("sup", browser);
  await go7(p, PAGES.sup, "people-table");
  for (const width of [1440, 390]) {
    await p.setViewportSize({ width, height: 844 });
    await p.waitForTimeout(500);
    expect(await small(p.getByTestId("alerts"), "button")).toEqual([]);
    await p.getByTestId("stop-open").click();
    await expect(p.getByTestId("late-entries-open")).toBeVisible();
    expect(await small(p.getByTestId("stop-dialog"), "button")).toEqual([]);
    await p.keyboard.press("Escape");
    await p.getByTestId("fix-open").click();
    await expect(p.getByRole("dialog")).toBeVisible();
    expect(await small(p.getByRole("dialog"), "button")).toEqual([]);
    await p.keyboard.press("Escape");
  }
  const m = await who("pm", browser);
  await go7(m, PAGES.sup, "supervisor-page");
  const pick = m.getByTestId("line-pick");
  if (await pick.count()) await pick.selectOption({ value: seed.w7.line_id });
  await expect(m.getByTestId("standin-open")).toBeVisible();
  for (const width of [1440, 1180, 768, 390]) {
    await m.setViewportSize({ width, height: 844 });
    await m.waitForTimeout(500);
    expect(await small(m.getByTestId("alerts"), "button")).toEqual([]);
  }
  await m.getByTestId("stop-open").click();
  await expect(m.getByTestId("late-open")).toBeVisible();
  expect(await small(m.getByTestId("stop-dialog"), "button")).toEqual([]);
});

test("a helper of another line is taken out by keyboard: the focus stays with him, in the dialog", async ({ browser }) => {
  const p = await who("sup", browser);
  await p.setViewportSize({ width: 1440, height: 900 });
  await go7(p, PAGES.sup, "people-table");
  await p.getByTestId("start-for-open").click();
  await p.getByTestId("start-for-batch").selectOption(seed.w7.batch_id);
  await p.getByTestId("start-for-work").locator("label", { hasText: "برش ساختگی" }).first().click();
  await p.getByTestId("step-go").click();
  const row = p.getByTestId("start-for-people").locator("label", { hasText: far });
  await p.getByTestId("start-for-name").fill(far);
  await row.click();
  await p.getByTestId("start-for-name").fill("اپراتور");
  await expect(row.getByTestId("start-for-person")).toBeChecked();
  await row.getByTestId("start-for-person").focus();
  await p.keyboard.press("Space");
  await expect(row.getByTestId("start-for-person")).not.toBeChecked();
  await expect(row.getByTestId("start-for-person")).toBeFocused();
  await p.keyboard.press("Tab");
  expect(await p.evaluate(() => document.activeElement?.closest('[role="dialog"]')?.getAttribute("data-testid"))).toBe("start-for-dialog");
  await p.getByTestId("start-for-name").fill("اپراتور ساختگی");
  await expect(row).toHaveCount(0);
});
