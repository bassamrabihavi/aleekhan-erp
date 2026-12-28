// PHASE_07 / 07.5 E2E of page 28: the supervisor starts and resumes work for other people (packet part 4, question 7,
// provisional), against the real stack. Synthetic data only.
import { expect, test, type Page } from "@playwright/test";

import { expectNoAxeViolations } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { go7, python7, seedPhase07, shots7, writes, type Seed7, type Who7 } from "./phase07-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);

const URL28 = "/production/supervisor";
let seed: Seed7;
const s: Partial<Record<Who7, Session>> = {};
async function who(k: Who7, browser: Parameters<typeof login>[0]): Promise<Page> {
  s[k] ??= await login(browser, seed.people[k]);
  return s[k].page;
}
const saved = (p: Page, text: string) => expect(p.getByTestId("saved")).toContainText(text);

/** What happens at another place of the hall; the doubles for Quality and Warehouse as in phase07-seed.ts. */
const floor = (code: string) => python7(`
from datetime import timedelta
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.engine_fixtures import caller
from platform_core.engine.context import db_now
from platform_core.identity.models import User
from platform_core.planning.calendar_windows import local_day
from platform_core.production import floor, ports
from platform_core.production.models import ActivityParticipant, ProductionActivity
from platform_core.production.start import Hold
from platform_core.resources.models import LineInstance
from platform_core.workforce.models import ShiftAssignment, WorkforceMember
def who(pk): return caller(User.objects.get(pk=pk))
op, sup, op2 = (who(x) for x in ("${seed.people.op.user_id}", "${seed.people.sup.user_id}", "${seed.people.op2.user_id}"))
class Goods:
    def quality_hold_state(self, caller, **of): return Hold.CLEAR
    def material_accepted(self, work_batch_id): return True
    def lots(self, work_batch_id): return []
    def open_returns(self, work_order_id): return False
def act(pk): return ProductionActivity.objects.get(pk=pk)
def pause(by, pk): floor.pause_activity(by, pk, reason_code_id="${seed.w7.reasons.pause}", expected_version=act(pk).row_version)
def resume(by, pk): floor.resume_activity(by, pk, expected_version=act(pk).row_version)
def newest(user): return ActivityParticipant.objects.filter(member__user_id=user.user_id).order_by("-from_at").first().activity_id
g = Goods()
with ports.connected(ports.Ports(quality=g, material=g)):
${code.split("\n").map((l) => `    ${l}`).join("\n")}
`);

/** The first step: the batch and the work with this title. */
async function choose(p: Page, title: string, batch = seed.w7.batch_id): Promise<void> {
  await p.getByTestId("start-for-open").click();
  await p.getByTestId("start-for-batch").selectOption(batch);
  await p.getByTestId("start-for-work").locator("label", { hasText: title }).first().click();
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("start-for-person").first()).toBeVisible();
}
const person = (p: Page, name: string) => p.getByTestId("start-for-people").locator("label", { hasText: name });

test.beforeAll(() => { seed = seedPhase07(Date.now().toString(36).slice(-5)); });
test.afterAll(async () => { for (const x of Object.values(s)) await x.ctx.close(); });

test("work that cannot start says why; ready work starts for one person, two taps are one request", async ({ browser }) => {
  const p = await who("sup", browser);
  await go7(p, URL28, "people-table");
  const w = writes(p);
  await p.getByTestId("start-for-open").click();
  await p.getByTestId("start-for-batch").selectOption(seed.w7.blocked_batch_id);
  await expect(p.getByTestId("start-for-work")).toContainText("قابل شروع نیست");
  await expect(p.getByTestId("start-for-work-option").first()).toBeDisabled();
  await expect(p.getByTestId("step-go")).toBeDisabled();
  await p.getByTestId("start-for-batch").selectOption(seed.w7.batch_id);
  await expect(p.getByTestId("start-for-work")).toContainText("برش ساختگی");
  await expectNoAxeViolations(p);
  await shots7(p, "28-start-for-work");
  await p.keyboard.press("Escape");

  await choose(p, "برش ساختگی");
  await expect(p.getByTestId("start-for-person")).toHaveCount(3);
  await expect(person(p, "اپراتور ساختگی یک")).toContainText("همین کار را اکنون در دست دارد");
  await expect(p.getByTestId("step-go")).toBeDisabled(); // nobody is chosen
  await person(p, "اپراتور ساختگی سه").click();
  await expect(person(p, "اپراتور ساختگی سه")).toContainText("مهارت تأییدشده و معتبری برای او ثبت نشده است");
  await expectNoAxeViolations(p);
  await shots7(p, "28-start-for-people");
  expect(await p.getByTestId("start-for-dialog").locator("button:not(.btn--link), select, input:not([type=checkbox])").evaluateAll((all) => all.filter((e) => e.getBoundingClientRect().height < 44).map((e) => e.outerHTML.slice(0, 80)))).toEqual([]);
  await p.getByTestId("step-go").dblclick();
  await saved(p, "برش ساختگی برای اپراتور ساختگی سه شروع شد");
  expect(w).toHaveLength(1);
  await expect(p.getByTestId("person-row").filter({ hasText: "اپراتور ساختگی سه" })).toContainText("در حال انجام");
});

test("more people than the operation allows are refused; with two of them the answer is lost and the retry has the same key", async ({ browser }) => {
  const p = await who("sup", browser);
  await go7(p, URL28, "people-table");
  const w = writes(p);
  await choose(p, "دوخت ساختگی");
  for (const n of ["یک", "دو", "سه"]) await person(p, `اپراتور ساختگی ${n}`).click();
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("action-error")).toContainText("تعداد نفرات از حد این عملیات بیشتر است");
  await person(p, "اپراتور ساختگی یک").click();
  await expect(p.getByTestId("step-go")).toHaveText("شروع برای ۲ نفر");
  let cut = true;
  await p.route("**/activities", async (route) => {
    if (!cut || route.request().method() !== "POST") return route.continue();
    cut = false;
    await route.fetch();
    return route.abort("connectionreset");
  });
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("not-saved")).toContainText("ذخیره نشد");
  await p.getByTestId("retry-same").click();
  await saved(p, "دوخت ساختگی برای");
  await p.unroute("**/activities");
  expect(w).toHaveLength(3);
  expect(w[2]?.key).toBe(w[1]?.key);
  expect(python7(`
from platform_core.production.models import ActivityParticipant, ProductionActivity
print("N:" + str(ProductionActivity.objects.filter(batch_operation__work_batch_id="${seed.w7.batch_id}", batch_operation__opc_operation__seq_label="20").count()))
`, "N:")).toBe("1");
});

test("paused work goes on; when a colleague was faster the page shows it first", async ({ browser }) => {
  const p = await who("sup", browser);
  floor(`pause(op, "${seed.w7.running_activity_id}")`);
  await go7(p, URL28, "people-table");
  const w = writes(p);
  await p.getByTestId("start-for-open").click();
  await p.getByTestId("resume-for-open").click();
  await expect(p.getByTestId("resume-for-work")).toContainText("اپراتور ساختگی یک");
  await expect(p.getByTestId("resume-for-work")).toContainText("برش ساختگی");
  await p.getByTestId("resume-for-work-option").first().check();
  await expectNoAxeViolations(p);
  await shots7(p, "28-resume-for");
  floor(`resume(op, "${seed.w7.running_activity_id}")\npause(op, "${seed.w7.running_activity_id}")`);
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("changed")).toContainText("این داده در این فاصله عوض شده است");
  await p.getByTestId("look").click();
  await expect.poll(() => p.evaluate(() => document.activeElement?.closest('[role="dialog"]')?.getAttribute("data-testid"))).toBe("resume-for-dialog");
  await p.getByTestId("step-go").click();
  await saved(p, "کار برای اپراتور ساختگی یک ادامه یافت");
  expect(w).toHaveLength(2);
});

test("a helper of another line: not in the list until he is assigned; his supervisor here starts and resumes for him", async ({ browser }) => {
  const p = await who("sup", browser);
  await go7(p, URL28, "people-table");
  await choose(p, "برش ساختگی");
  await expect(person(p, "اپراتور ساختگی خط دو")).toHaveCount(0);
  await expect(p.getByTestId("start-for-limits")).toContainText("تخصیص او با مدیر تولید یا مدیر برنامه‌ریزی است");
  await p.keyboard.press("Escape");
  floor(`ShiftAssignment.objects.create(member=WorkforceMember.objects.get(user_id=op2.user_id), line=LineInstance.objects.get(pk="${seed.w7.line_id}"), calendar=f5.calendar(), valid_from=local_day(db_now()), valid_to=local_day(db_now()) + timedelta(days=1))`);
  await go7(p, URL28, "people-table");
  await choose(p, "برش ساختگی");
  await person(p, "اپراتور ساختگی خط دو").click();
  await p.getByTestId("step-go").click();
  await saved(p, "اپراتور ساختگی خط دو شروع شد");
  // the assignment ends; his work is paused and he may not go on by himself
  floor(`ShiftAssignment.objects.filter(member__user_id=op2.user_id).update(status="ENDED")
pause(op2, newest(op2))`);
  const o = await who("op2", browser);
  await go7(o, "/production/terminal", "terminal-page");
  await o.getByTestId("do-start").click(); // the button is for the ready work of his own line
  await expect(o.getByTestId("resume-why")).toContainText("با سرپرست همان خط است");
  await expect(o.getByTestId("step-go")).toBeDisabled();
  await o.keyboard.press("Escape");
  await expect(o.getByTestId("alerts")).toContainText("با سرپرست همان خط است");
  await go7(p, URL28, "people-table");
  await p.getByTestId("start-for-open").click();
  await p.getByTestId("resume-for-open").click();
  await p.getByTestId("resume-for-work").locator("label", { hasText: "اپراتور ساختگی خط دو" }).click();
  await p.getByTestId("step-go").click();
  await saved(p, "کار برای اپراتور ساختگی خط دو ادامه یافت");
  await go7(o, "/production/terminal", "terminal-page");
  await expect(o.getByTestId("do-output")).toBeEnabled();
});

test("the supervisor of another line has only his own line; the production manager reads why he does not start work", async ({ browser }) => {
  const p = await who("sup2", browser);
  await go7(p, URL28, "supervisor-page");
  await p.getByTestId("start-for-open").click();
  await expect(p.getByTestId("start-for-batch").locator("option")).toHaveCount(1);
  await expect(p.getByTestId("start-for-batch")).toHaveValue(seed.w7.other_batch_id);
  await p.keyboard.press("Escape");
  const m = await who("pm", browser);
  await go7(m, URL28, "supervisor-page");
  await expect(m.getByTestId("start-for-open")).toBeDisabled();
  await expect(m.getByTestId("tools-why")).toContainText("این کار برای نقش شما نیست");
});
