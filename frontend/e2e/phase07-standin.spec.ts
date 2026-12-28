// PHASE_07 / 07.4 E2E of page 28: the supervisor who has to check a handover is absent; the production manager names
// another one (packet part 4, question 6, provisional), against the real stack. Synthetic data only.
import { expect, test, type Page } from "@playwright/test";

import { expectNoAxeViolations } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { go7, python7, seedPhase07, shots7, writes, type Seed7, type Who7 } from "./phase07-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(240_000);

const URL28 = "/production/supervisor";
let seed: Seed7;
let mates: Record<"m3" | "m4", string>;
const s: Partial<Record<Who7, Session>> = {};
async function open(k: Who7, browser: Parameters<typeof login>[0]): Promise<Page> {
  s[k] ??= await login(browser, seed.people[k]);
  const p = s[k].page;
  await go7(p, URL28, "supervisor-page");
  const pick = p.getByTestId("line-pick");
  if (await pick.count()) await pick.selectOption({ value: seed.w7.line_id });
  await expect(p.locator(".state--loading")).toHaveCount(0);
  return p;
}
const candidate = (p: Page, name: string) => p.getByTestId("standin-candidate").locator("label", { hasText: name });
async function choose(p: Page, name: string): Promise<void> {
  await p.getByTestId("standin-open").click();
  await candidate(p, name).click();
  await p.getByTestId("reason-input").fill("دلیل ساختگی آزمون");
}
const present = () => python7(`
from platform_core.production.models import ShiftInstance
print("S:" + str(ShiftInstance.objects.get(pk="${seed.w7.shift_id}").supervisor_id))
`, "S:");

test.beforeAll(() => {
  seed = seedPhase07(Date.now().toString(36).slice(-5));
  // three further supervisors of the first line; one of them is the supervisor of the second line, who signs in below
  mates = JSON.parse(python7(`
import json
from platform_core.devtools.engine_fixtures import give_role, person
from platform_core.identity.models import User
from platform_core.resources.models import LineInstance
unit = LineInstance.objects.get(pk="${seed.w7.line_id}").org_unit
m3, m4 = (person(display_name=f"سرپرست ساختگی {n} (محیط آزمایشی — داده ساختگی)") for n in ("سوم", "چهارم"))
for u in (User.objects.get(pk="${seed.people.sup2.user_id}"), m3, m4):
    give_role(u, "line_supervisor", scope_kind="ORG_UNIT", scope_unit=unit)
print("M:" + json.dumps({"m3": str(m3.pk), "m4": str(m4.pk)}))
`, "M:")) as typeof mates;
});
test.afterAll(async () => { for (const x of Object.values(s)) await x.ctx.close(); });

test("the supervisor himself is not offered it", async ({ browser }) => {
  const p = await open("sup", browser);
  await expect(p.getByTestId("receive-open")).toBeVisible();
  await expect(p.getByTestId("standin-open")).toHaveCount(0);
});

test("the production manager sees what waits and what changes; two taps are one request", async ({ browser }) => {
  const p = await open("pm", browser);
  const w = writes(p);
  await expect(p.getByTestId("standin-open")).toHaveCount(1);
  await p.getByTestId("standin-open").focus();
  await p.keyboard.press("Enter");
  await expect(p.getByTestId("standin-present")).toContainText("سرپرست ساختگی خط یک");
  await expect(p.getByTestId("standin-waiting").locator("li")).toHaveCount(1);
  await expect(p.getByTestId("standin-waiting")).toContainText("منتظر از");
  await expect(p.getByTestId("standin-candidate-option")).toHaveCount(3); // neither himself nor the one who handed over
  await expect(p.getByTestId("standin-effect")).toContainText("دیگر این تحویل را تأیید نمی‌کند");
  await expect(p.getByTestId("step-go")).toBeDisabled();
  await candidate(p, "سرپرست ساختگی سوم").click();
  await p.getByTestId("reason-input").fill("دلیل ساختگی آزمون");
  await expectNoAxeViolations(p);
  await shots7(p, "28-standin");
  expect(await p.getByTestId("standin-dialog").locator("button:not(.btn--link), textarea, label.p7choices__item").evaluateAll((all) => all.filter((e) => e.getBoundingClientRect().height < 44).map((e) => e.outerHTML.slice(0, 80)))).toEqual([]);
  await p.getByTestId("step-go").dblclick();
  await expect(p.getByTestId("saved")).toContainText(/سرپرست ساختگی سوم .*به‌جای سرپرست ساختگی خط یک/);
  expect(w).toHaveLength(1);
  expect(present()).toBe(mates.m3);
});

test("the answer is lost: the retry has the same key and names him once", async ({ browser }) => {
  const p = await open("pm", browser);
  const w = writes(p);
  await choose(p, "سرپرست ساختگی چهارم");
  let cut = true;
  await p.route("**/supervisor", async (route) => {
    if (!cut || route.request().method() !== "POST") return route.continue();
    cut = false;
    await route.fetch();
    return route.abort("connectionreset");
  });
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("not-saved")).toContainText("ذخیره نشد");
  await p.getByTestId("retry-same").click();
  await expect(p.getByTestId("saved")).toContainText(/سرپرست ساختگی چهارم .*به‌جای/);
  await p.unroute("**/supervisor");
  expect(w).toHaveLength(2);
  expect(w[1]?.key).toBe(w[0]?.key);
  expect(present()).toBe(mates.m4);
  expect(python7(`
from platform_core.models import AuditEvent
print("N:" + str(AuditEvent.objects.filter(resource_id="${seed.w7.shift_id}", action__contains="replace_supervisor").count()))
`, "N:")).toBe("2");
});

test("a colleague was faster: the page shows the new supervisor first", async ({ browser }) => {
  const p = await open("pm", browser);
  const w = writes(p);
  await choose(p, "سرپرست ساختگی خط دو");
  python7(`
from platform_core.devtools.engine_fixtures import caller
from platform_core.identity.models import User
from platform_core.production import standin
from platform_core.production.models import ShiftInstance
x = ShiftInstance.objects.get(pk="${seed.w7.shift_id}")
standin.replace_supervisor(caller(User.objects.get(pk="${seed.people.pm.user_id}")), x.pk, supervisor_user_id="${mates.m3}", reason="دلیل ساختگی آزمون", expected_version=x.row_version)
`);
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("changed")).toContainText("سرپرست ساختگی سوم");
  expect(present()).toBe(mates.m3);
  await p.getByTestId("look").click();
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("saved")).toContainText(/سرپرست ساختگی خط دو .*به‌جای سرپرست ساختگی سوم/);
  expect(w).toHaveLength(2);
});

test("the new supervisor finds the handover on his page and accepts it; the old one does not any more", async ({ browser }) => {
  const old = await open("sup", browser);
  await expect(old.getByTestId("receive-open")).toHaveCount(0);
  const p = await open("sup2", browser);
  await p.getByTestId("receive-open").click();
  await p.getByTestId("receive-accept").click();
  await expect(p.getByTestId("saved")).toContainText("تحویل شیفت پذیرفته شد");
  const m = await open("pm", browser);
  await expect(m.getByTestId("standin-open")).toHaveCount(0);
});
