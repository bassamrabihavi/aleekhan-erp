// PHASE_07 / 07.5 E2E of page 28: the supervisor starts and resumes work for other people (DEC-160), against the real stack. Synthetic data only.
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
const saved = (p: Page, text: string | RegExp) => expect(p.getByTestId("saved")).toContainText(text);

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
/** The specs of one run seed the same names again, so the server may give a username beside them (REV-1964). */
const MARK = "( \\(\\S+\\))?";
const person = (p: Page, name: string) => p.getByTestId("start-for-people").locator("label", { hasText: name });

/** A label of his own: other specs of the run seed an «اپراتور ساختگی خط دو» too, and the search finds people of every line. */
let far = "";
test.beforeAll(() => {
  seed = seedPhase07(Date.now().toString(36).slice(-5));
  far = `همکار ساختگی ${seed.run}`;
  floor(`WorkforceMember.objects.filter(user_id=op2.user_id).update(display_label="${far}")`);
});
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
  await expect(p.getByTestId("start-for-needs")).toContainText("حداکثر ۲ نفر");
  await expect(p.getByTestId("start-for-needs")).toContainText("مهارت خاصی لازم نیست");
  await expect(p.getByTestId("step-go")).toBeEnabled(); // the server was asked about him
  await expectNoAxeViolations(p);
  await shots7(p, "28-start-for-people");
  expect(await p.getByTestId("start-for-dialog").locator("button, select, input:not([type=checkbox])").evaluateAll((all) => all.filter((e) => e.getBoundingClientRect().height < 44).map((e) => e.outerHTML.slice(0, 80)))).toEqual([]);
  await p.getByTestId("step-go").dblclick();
  await saved(p, new RegExp(`برش ساختگی برای اپراتور ساختگی سه${MARK} شروع شد`));
  expect(w).toHaveLength(1);
  await expect(p.getByTestId("person-row").filter({ hasText: "اپراتور ساختگی سه" })).toContainText("در حال انجام");
});

test("more people than the operation allows: said before, nothing is sent; with two of them the answer is lost and the retry has the same key", async ({ browser }) => {
  const p = await who("sup", browser);
  await go7(p, URL28, "people-table");
  const w = writes(p);
  await choose(p, "دوخت ساختگی");
  for (const n of ["یک", "دو", "سه"]) await person(p, `اپراتور ساختگی ${n}`).click();
  await expect(p.getByTestId("start-for-refused")).toContainText("این کار حداکثر ۲ نفر می‌گیرد");
  await expect(p.getByTestId("step-go")).toBeDisabled();
  await shots7(p, "28-start-for-too-many");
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
  expect(w).toHaveLength(2);
  expect(w[1]?.key).toBe(w[0]?.key);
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
  await saved(p, new RegExp(`کار برای اپراتور ساختگی یک${MARK} ادامه یافت`));
  expect(w).toHaveLength(2);
});

test("a helper of another line is found by name, without an assignment; his supervisor here starts and resumes for him", async ({ browser }) => {
  const p = await who("sup", browser);
  await go7(p, URL28, "people-table");
  await choose(p, "برش ساختگی");
  await expect(person(p, far)).toHaveCount(0); // nobody of another line is listed before a search
  await p.getByTestId("start-for-name").fill(far.slice(0, -1));
  await expect(person(p, far)).toContainText("از خط ساختگی دو");
  await expect(person(p, far)).not.toContainText("مشغول");
  await person(p, far).click();
  await p.getByTestId("start-for-name").fill("");
  await expect(person(p, far).getByTestId("start-for-person")).toBeChecked();
  await expectNoAxeViolations(p);
  await shots7(p, "28-start-for-helper");
  await p.getByTestId("step-go").click();
  await saved(p, `${far} شروع شد`);
  await choose(p, "برش ساختگی");
  await p.getByTestId("start-for-name").fill(far);
  await expect(person(p, far)).toContainText("همین کار را اکنون در دست دارد");
  await p.keyboard.press("Escape");
  // his work is paused and he may not go on by himself
  floor(`pause(op2, newest(op2))`);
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
  await p.getByTestId("resume-for-work").locator("label", { hasText: far }).click();
  await p.getByTestId("step-go").click();
  await saved(p, `کار برای ${far} ادامه یافت`);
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

test("two people of the own line with one name: the username tells them apart, and the chosen one is the one who starts (REV-1964)", async ({ browser }) => {
  const p = await who("sup", browser);
  const same = `نفر ساختگی هم‌نام ${seed.run}`;
  const alone = `نفر ساختگی تنها ${seed.run}`;
  // everybody of the line has an account; two of them get one name, the third one of his own
  const names = JSON.parse(python7(`
import json
from platform_core.workforce.models import WorkforceMember
pair = list(WorkforceMember.objects.filter(home_line_id="${seed.w7.line_id}", display_label__in=["اپراتور ساختگی دو", "اپراتور ساختگی سه"]).select_related("user").order_by("user__username"))
WorkforceMember.objects.filter(pk__in=[x.pk for x in pair]).update(display_label="${same}")
WorkforceMember.objects.filter(home_line_id="${seed.w7.line_id}", display_label="اپراتور ساختگی یک").update(display_label="${alone}")
print("N:" + json.dumps([[str(x.pk), x.user.username] for x in pair]))
`, "N:")) as [string, string][];
  expect(names).toHaveLength(2);
  const [one, two] = names as [[string, string], [string, string]];
  await go7(p, URL28, "people-table");
  const inTable = p.getByTestId("person-row").filter({ hasText: same });
  for (const [, login] of names) await expect(inTable.filter({ hasText: login }).first()).toBeVisible();
  await expect(p.getByTestId("person-row").filter({ hasText: alone })).toHaveCount(1);
  await expect(p.getByTestId("person-row").filter({ hasText: alone }).getByTestId("name-mark")).toHaveCount(0);
  await shots7(p, "28-one-name-list");
  const w = writes(p);
  await choose(p, "برش ساختگی");
  await expect(person(p, same)).toHaveCount(2);
  await expect(person(p, one[1])).toHaveCount(1);
  await person(p, two[1]).click();
  await expect(person(p, two[1]).getByTestId("start-for-person")).toBeChecked();
  await expect(person(p, one[1]).getByTestId("start-for-person")).not.toBeChecked();
  await expect(p.getByTestId("step-go")).toBeEnabled();
  await expectNoAxeViolations(p);
  await shots7(p, "28-one-name-start");
  await p.getByTestId("step-go").click();
  await saved(p, two[1]);
  expect(w).toHaveLength(1);
  expect(python7(`
from platform_core.production.models import ActivityParticipant
print("N:" + str(ActivityParticipant.objects.order_by("-from_at").first().member_id))
`, "N:")).toBe(two[0]);
  // the next test knows them by their old names
  python7(`
from platform_core.workforce.models import WorkforceMember
for pk, label in (("${one[0]}", "اپراتور ساختگی دو"), ("${two[0]}", "اپراتور ساختگی سه")): WorkforceMember.objects.filter(pk=pk).update(display_label=label)
`);
});

// A released operation list is locked, so the two requirements are written past the lock; the rows are what a release
// with them would hold, in this throw-away database only.
test("the skill and the machine the work asks for are said before; no request goes out until both fit", async ({ browser }) => {
  const p = await who("sup", browser);
  floor(`from django.db import connection
from platform_core.devtools.phase01_factories import user
from platform_core.engineering.opc_models import OpcResourceRequirement
from platform_core.production.models import BatchOperation
from platform_core.workforce.models import SkillValidity
from django.db.models.functions import Now
skill, kind = f5.resource_class("SKILL"), f5.resource_class("MACHINE_CLASS", label_fa="چرخ ساختگی")
cut = BatchOperation.objects.get(work_batch_id="${seed.w7.second_batch_id}", opc_operation__seq_label="10").opc_operation
maker = User.objects.get(pk=sup.user_id)
with connection.cursor() as c:
    c.execute("SET session_replication_role = replica")
    for x in (skill, kind): OpcResourceRequirement.objects.create(opc_revision_id=cut.opc_revision_id, operation=cut, resource_class=x, created_by=maker)
    c.execute("SET session_replication_role = origin")
line = LineInstance.objects.get(pk="${seed.w7.line_id}")
f5.machine(maker, title_fa="چرخ ساختگی یک", home_line=line, resource_class=kind)
f5.machine(maker, title_fa="پرس ساختگی", home_line=line)
row = SkillValidity.objects.create(member=WorkforceMember.objects.get(user_id=op2.user_id), resource_class=skill, skill_status="TRAINED", proposed_by=maker, valid_from=local_day(db_now()))
SkillValidity.objects.filter(pk=row.pk).update(status="APPROVED", decided_by=user(), decided_at=Now())`);
  await go7(p, URL28, "people-table");
  const w = writes(p);
  await choose(p, "برش ساختگی", seed.w7.second_batch_id);
  await expect(p.getByTestId("start-for-needs")).toContainText("هر نفر باید مهارت تأییدشده این کار را داشته باشد");
  await person(p, "اپراتور ساختگی سه").click();
  await expect(person(p, "اپراتور ساختگی سه")).toContainText("مهارت لازم این کار را ندارد");
  await expect(p.getByTestId("start-for-refused")).toContainText("این کار ماشین می‌خواهد (چرخ ساختگی)");
  await expect(p.getByTestId("start-for-machine").locator("option")).toHaveText(["انتخاب کنید", /چرخ ساختگی یک/]);
  await p.getByTestId("start-for-machine").selectOption({ index: 1 });
  await expect(p.getByTestId("step-go")).toBeDisabled(); // the skill is missing still
  await expectNoAxeViolations(p);
  await shots7(p, "28-start-for-refused");
  await person(p, "اپراتور ساختگی سه").click();
  await p.getByTestId("start-for-name").fill(far);
  await person(p, far).click();
  await expect(person(p, far)).toContainText("مهارت لازم این کار را دارد");
  await expect(p.getByTestId("start-for-refused")).toHaveCount(0);
  expect(w).toHaveLength(0);
  await p.getByTestId("step-go").click();
  await saved(p, `${far} شروع شد`);
  expect(w).toHaveLength(1);
});
