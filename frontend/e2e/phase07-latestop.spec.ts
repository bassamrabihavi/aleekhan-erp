// PHASE_07 / 07.4 E2E of page 28: a stop of an earlier day that nobody recorded (packet part 4, question 10, provisional),
// against the real stack: the production manager records it, it is marked, and nothing lies over it. Synthetic data only.
import { expect, test, type Page } from "@playwright/test";

import { todayTehranIso, isoToJalaliInput } from "../src/lib/jalali";
import { expectNoAxeViolations } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { go7, python7, seedPhase07, shots7, writes, type Seed7, type Who7 } from "./phase07-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);

const URL28 = "/production/supervisor";
const YESTERDAY = isoToJalaliInput(todayTehranIso(new Date(Date.now() - 86_400_000)));
let seed: Seed7;
const s: Partial<Record<Who7, Session>> = {};
async function open(k: Who7, browser: Parameters<typeof login>[0]): Promise<Page> {
  s[k] ??= await login(browser, seed.people[k]);
  const p = s[k].page;
  await go7(p, URL28, "supervisor-page");
  // the production manager sees every line; the shift of yesterday is on the first one of this seed
  const pick = p.getByTestId("line-pick");
  if (await pick.count()) await pick.selectOption({ value: seed.w7.line_id });
  await p.getByTestId("stop-open").click();
  await p.getByTestId("reason-choice-option").first().waitFor();
  return p;
}
async function fill(p: Page, start: string, end: string): Promise<void> {
  await p.getByTestId("late-open").click();
  await p.getByTestId("late-dialog").getByText("علت ساختگی توقف خط").first().click();
  await p.getByTestId("step-go").click();
  await p.getByTestId("late-day").fill(YESTERDAY);
  await p.getByTestId("late-start").fill(start);
  await p.getByTestId("late-end").fill(end);
  await p.getByTestId("reason-input").fill("دلیل ساختگی آزمون");
}

test.beforeAll(() => { seed = seedPhase07(Date.now().toString(36).slice(-5)); });
test.afterAll(async () => { for (const x of Object.values(s)) await x.ctx.close(); });

test("the supervisor of the line is not offered an earlier day", async ({ browser }) => {
  const p = await open("sup", browser);
  await expect(p.getByTestId("late-open")).toHaveCount(0);
});

test("the production manager records it once, and it is marked", async ({ browser }) => {
  const p = await open("pm", browser);
  const w = writes(p);
  await fill(p, "10:00", "10:20");
  await expectNoAxeViolations(p);
  await shots7(p, "28-late-stop");
  await p.getByTestId("step-go").dblclick();
  await expect(p.getByTestId("saved")).toContainText("دیرهنگام");
  expect(w).toHaveLength(1);
  await expect(p.getByText(/دیرهنگام ثبت شد: .*دلیل ساختگی آزمون/)).toBeVisible();
});

test("another one over it is refused and says why", async ({ browser }) => {
  const p = await open("pm", browser);
  await fill(p, "10:10", "10:30");
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("late-dialog")).toContainText("توقف دیگری روی همین خط ثبت شده است");
});

test("a reason with a machine: only stops of that time are offered, and one with an end before it is not", async ({ browser }) => {
  // two stops of machines of this line yesterday: 11:00 to 11:30 and 12:00 to 12:30 of the factory
  python7(`
import datetime as dt
from zoneinfo import ZoneInfo
from platform_core.devtools import phase05_factories as f5, phase07_factories as f7
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.maintenance import register
from platform_core.resources.models import LineInstance
line = LineInstance.objects.get(pk="${seed.w7.line_id}")
who = person()
give_role(who, "maintenance_officer")
f7.reason("LINE_STOP", title_fa="علت ساختگی خرابی ماشین", needs_machine=True, outside_operator_control=True)
day = dt.datetime.fromisoformat("${todayTehranIso(new Date(Date.now() - 86_400_000))}").replace(tzinfo=ZoneInfo("Asia/Tehran"))
for name, h in (("ماشین ساختگی یازده", 11), ("ماشین ساختگی دوازده", 12)):
    m = f5.machine(who, title_fa=name, home_line=line)
    d = register.record_downtime(caller(who), machine_id=m.pk, kind="BREAKDOWN", reason_text="خرابی ساختگی آزمون", start_at=day.replace(hour=h))
    register.release_downtime(caller(who), d.pk, expected_version=d.row_version, actual_recovery_at=day.replace(hour=h, minute=30))
`);
  const p = await open("pm", browser);
  const w = writes(p);
  await p.getByTestId("late-open").click();
  await p.getByTestId("late-dialog").getByText("علت ساختگی خرابی ماشین").first().click();
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("late-machine-later")).toBeVisible();
  await p.getByTestId("late-day").fill(YESTERDAY);
  await p.getByTestId("late-start").fill("13:00");
  await p.getByTestId("late-end").fill("13:20");
  await p.getByTestId("reason-input").fill("دلیل ساختگی آزمون");
  await expect(p.getByTestId("machine-none")).toBeVisible();
  await expect(p.getByTestId("step-go")).toBeDisabled();
  await p.getByTestId("late-start").fill("11:10");
  await p.getByTestId("late-end").fill("11:40");
  await expect(p.getByTestId("machine-stop").locator("option")).toHaveCount(2);
  await expect(p.getByTestId("machine-stop")).toContainText("ماشین ساختگی یازده");
  await expect(p.getByTestId("machine-stop")).not.toContainText("ماشین ساختگی دوازده");
  await p.getByTestId("machine-stop").selectOption({ index: 1 });
  await expectNoAxeViolations(p);
  await shots7(p, "28-late-stop-machine");
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("saved")).toContainText("دیرهنگام");
  expect(w).toHaveLength(1); // the server took the machine stop
});

test("a late stop entered wrongly is voided by the production manager, once; its time is free again and everything stays readable", async ({ browser }) => {
  const p = await open("pm", browser);
  await p.getByTestId("late-entries-open").click();
  const first = p.getByTestId("late-entry").filter({ hasText: "علت ساختگی توقف خط" });
  await expect(first).toHaveCount(1); // 10:00 to 10:20
  const w = writes(p);
  await first.getByTestId("late-void").click();
  await expect(p.getByTestId("void-effect")).toContainText("برگردانده نمی‌شود");
  await expect(p.getByTestId("step-go")).toBeDisabled();
  await p.getByTestId("reason-input").fill("ساعت ساختگی اشتباه");
  await expectNoAxeViolations(p);
  await shots7(p, "28-void-late-stop");
  expect(await p.getByTestId("void-dialog").locator("button, textarea").evaluateAll((all) => all.filter((e) => e.getBoundingClientRect().height < 44).map((e) => e.outerHTML.slice(0, 80)))).toEqual([]);
  // the answer of the first try is lost
  let cut = true;
  await p.route("**/void", async (route) => {
    if (!cut) return route.continue();
    cut = false;
    await route.fetch();
    return route.abort("connectionreset");
  });
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("not-saved")).toContainText("ذخیره نشد");
  await p.getByTestId("retry-same").click();
  await expect(p.getByTestId("saved")).toContainText("باطل شد");
  expect(w).toHaveLength(2);
  expect(w[1]?.key).toBe(w[0]?.key);
  await p.unroute("**/void");
  await expect(p.getByText(/توقف دیرهنگام .* باطل شد: .*دلیل: ساعت ساختگی اشتباه/)).toBeVisible();
  // the same time again, which was refused above
  await go7(p, URL28, "supervisor-page");
  const q = await open("pm", browser);
  await fill(q, "10:10", "10:30");
  await q.getByTestId("step-go").click();
  await expect(q.getByTestId("saved")).toContainText("دیرهنگام");
  // the supervisor of the line reads both entries and cannot void
  const sup = await open("sup", browser);
  await sup.getByTestId("late-entries-open").click();
  await expect(sup.getByTestId("late-void-note")).toContainText("مدیر تولید ساختگی");
  await expect(sup.getByTestId("late-void-note")).toContainText("ساعت ساختگی اشتباه");
  await expect(sup.getByTestId("late-void")).toHaveCount(0);
  await expectNoAxeViolations(sup);
  await shots7(sup, "28-late-entries");
});
