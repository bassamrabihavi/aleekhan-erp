// PHASE_07 / 07.5 E2E of page 28 (line supervisor and shift handover) against the real stack (see phase07-terminal.spec.ts).
//   presence (double tap), the handover of the day before (DEC-118), a line stop (DEC-119), a correction (DEC-117), the target,
//   the handover of today with a lost answer, refusals, another line, the read of the management (DEC-120 (c)), missing
//   permission, keyboard, axe, simulated states, screenshots.
import { expect, test, type Page } from "@playwright/test";

import { expectNoAxeViolations } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { go7, python7, seedPhase07, shots7, status, writes, type Seed7, type Who7 } from "./phase07-helpers";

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

test.beforeAll(() => { seed = seedPhase07(Date.now().toString(36).slice(-5)); });
test.afterAll(async () => { for (const x of Object.values(s)) await x.ctx.close(); });

test("the supervisor sees his shift, both targets, the people by name, and no SWU figure", async ({ browser }) => {
  const p = await who("sup", browser);
  await go7(p, URL28, "people-table");
  await expect(p.getByTestId("person-row")).toHaveCount(3);
  await expect(p.getByTestId("kpi-present")).toContainText("حضور هنوز ثبت نشده");
  for (const t of ["kpi-output", "kpi-achieved"]) await expect(p.getByTestId(t)).toContainText("تعیین نشده");
  await expect(p.getByTestId("target-first")).toContainText("۹۶۰");
  await expect(p.getByTestId("target-revised")).toContainText("۹۰۰");
  await expect(p.getByTestId("line-pick")).toHaveCount(0); // one line, nothing to pick
  await expect(p.getByTestId("target-open")).toHaveCount(0); // the target is the production manager's
  await expect(p.getByRole("button", { name: /Excel|خروجی فایل|دانلود/ })).toHaveCount(0);
  await p.getByTestId("person-open").first().click();
  await expect(p.getByTestId("person-dialog")).toContainText("با هم مقایسه نمی‌شوند");
  await p.keyboard.press("Escape");
  await expectNoAxeViolations(p);
  await shots7(p, "28-supervisor");
});

test("presence: yes or no without a reason; two taps are one record", async ({ browser }) => {
  const p = await who("sup", browser);
  const w = writes(p);
  await p.getByTestId("presence-open").click();
  const rows = p.getByTestId("presence-row");
  await expect(rows).toHaveCount(3);
  await rows.nth(0).getByLabel("حاضر").check();
  await rows.nth(1).getByLabel("حاضر").check();
  await rows.nth(2).getByLabel("غایب").check();
  await shots7(p, "28-presence");
  await p.getByTestId("step-go").dblclick();
  await saved(p, "حضور ثبت شد");
  await expect(p.getByTestId("kpi-present")).toContainText("از ۳ نفر خط");
  await expect(p.getByTestId("kpi-present").locator("strong")).toHaveText("۲");
  expect(w).toHaveLength(1);
});

test("the shift of the working day before is received: a differing count cannot be accepted, the same person is marked", async ({ browser }) => {
  const p = await who("sup", browser);
  await p.getByTestId("receive-open").click();
  await expect(p.getByTestId("same-person")).toBeVisible();
  await expect(p.getByTestId("receive-dispute")).toBeDisabled();
  const count = p.getByTestId("receive-count").first();
  await count.fill("999");
  await expect(p.getByTestId("receive-accept")).toBeDisabled();
  await expect(p.getByTestId("receive-dispute")).toBeEnabled();
  await count.fill("");
  await shots7(p, "28-receive");
  await p.getByTestId("receive-accept").click();
  await saved(p, "تحویل شیفت پذیرفته شد");
  await expect(p.getByTestId("receive-open")).toHaveCount(0);
  await expect(p.getByTestId("alerts")).toContainText("یک نفر بودند");
});

test("a line stop with an approved reason, and its end", async ({ browser }) => {
  const p = await who("sup", browser);
  const w = writes(p);
  await p.getByTestId("stop-open").click();
  await p.getByTestId("reason-choice-option").first().check();
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("stop-ago")).toHaveValue("۰");
  await p.getByTestId("step-go").dblclick();
  await saved(p, "توقف خط از ساعت");
  expect(w).toHaveLength(1);
  await p.getByTestId("stops-open").click();
  await p.getByTestId("stop-end").click();
  await p.getByTestId("step-go").click();
  await saved(p, "پایان توقف ساعت");
  await expect(p.getByTestId("stops-open")).toHaveCount(0);
});

test("the supervisor reverses a wrong entry of an operator while the shift is open", async ({ browser }) => {
  const p = await who("sup", browser);
  await p.getByTestId("fix-open").click();
  await expect(p.getByTestId("fix-option").first()).toBeVisible();
  const before = await p.getByTestId("fix-option").count();
  await p.getByTestId("fix-option").first().check();
  await expect(p.getByTestId("step-go")).toBeDisabled(); // a reason is needed
  await p.getByTestId("fix-reason").fill("دلیل ساختگی آزمون");
  await p.getByTestId("step-go").click();
  await saved(p, "برگشت خورد");
  await p.getByTestId("fix-open").click();
  await expect(p.getByTestId("fix-option")).toHaveCount(before - 1);
  await p.keyboard.press("Escape");
});

test("the production manager revises the target; the first one stays", async ({ browser }) => {
  const p = await who("pm", browser);
  await go7(p, URL28, "people-table");
  await p.getByTestId("line-pick").selectOption(seed.w7.line_id);
  await p.getByTestId("target-open").click();
  await p.getByTestId("target-minutes").fill("۸۴۰٫۵");
  await p.getByTestId("target-reason").fill("دلیل ساختگی آزمون");
  await p.getByTestId("step-go").click();
  await saved(p, "هدف ثبت شد");
  await expect(p.getByTestId("target-first")).toContainText("۹۶۰");
  await expect(p.getByTestId("target-revised")).toContainText("۸۴۰٫۵");
});

test("today's handover: the answer is lost, the retry has the same key; after it the supervisor's window is closed", async ({ browser }) => {
  const p = await who("sup", browser);
  await go7(p, URL28, "people-table"); // the target changed the version of the shift
  const w = writes(p);
  let cut = true;
  await p.route("**/handover", async (route) => {
    if (!cut || route.request().method() !== "POST") return route.continue();
    cut = false;
    await route.fetch();
    return route.abort("connectionreset");
  });
  await p.getByTestId("handover-open").focus();
  await p.keyboard.press("Enter");
  await expect(p.getByTestId("handover-running")).toContainText("کار");
  await p.getByTestId("handover-note").fill("یادداشت ساختگی آزمون");
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("not-saved")).toContainText("ذخیره نشد");
  await p.getByTestId("retry-same").click();
  await saved(p, "شیفت تحویل داده شد");
  expect(w).toHaveLength(2);
  expect(w[1]?.key).toBe(w[0]?.key);
  await expect(p.getByTestId("oversight")).toContainText("منتظر تأیید تحویل");
  await expect(p.getByTestId("handover-open")).toBeDisabled();
  await p.unroute("**/handover");
  // DEC-117 (a): from here on the production manager corrects; the page says so at every entry
  await p.getByTestId("fix-open").click();
  await expect(p.getByTestId("fix-who").first()).toHaveText("اصلاح: فقط مدیر تولید");
  await expect(p.getByTestId("fix-option").first()).toBeDisabled();
  await expect(p.getByTestId("not-saved")).toHaveCount(0);
  await p.keyboard.press("Escape");
});

test("another line: its supervisor sees his line only, opens today's shift from the calendar and takes a mistake back", async ({ browser }) => {
  const p = await who("sup2", browser);
  await go7(p, URL28, "people-table");
  await expect(p.getByTestId("fact-line")).toContainText("خط ساختگی دو");
  await expect(p.getByTestId("handover-open")).toBeDisabled();
  await p.getByTestId("shift-open").click();
  await expect(p.getByTestId("shift-plan")).toContainText("سرپرست این شیفت شما می‌شوید");
  await p.getByTestId("step-go").click();
  await saved(p, "شیفت امروز باز شد");
  await p.getByTestId("withdraw-open").click();
  await p.getByTestId("withdraw-dialog").getByRole("textbox").fill("دلیل ساختگی آزمون");
  await p.getByRole("button", { name: "برگرداندن شیفت" }).click();
  await saved(p, "شیفت برگردانده شد");
  await expect(p.getByTestId("shift-open")).toBeVisible();
  for (const path of [`/production/shifts/${seed.w7.shift_id}`, `/production/shifts/${seed.w7.shift_id}/presence`, `/production/shift-handovers/${seed.w7.handover_id}`]) expect(await status(p, path)).toBe(404);
});

test("management reads the figures and changes nothing; an operator does not get the page", async ({ browser }) => {
  const v = await who("viewer", browser);
  await go7(v, URL28, "people-table");
  await v.getByTestId("line-pick").selectOption(seed.w7.line_id);
  await expect(v.getByTestId("person-open").first()).toBeVisible();
  for (const t of ["handover-open", "presence-open", "stop-open", "fix-open"]) await expect(v.getByTestId(t)).toBeDisabled();
  expect(await status(v, `/production/shifts/${seed.w7.shift_id}/presence`)).toBe(403);
  const o = await who("op", browser);
  await o.goto(`/#${URL28}`);
  await o.reload();
  await expect(o.getByTestId("supervisor-page")).toContainText("دسترسی");
  await expect(o.getByTestId("people-table")).toHaveCount(0);
  expect(await status(o, `/production/shifts/${seed.w7.shift_id}`)).toBe(403);
});

test("nobody handed yesterday over: the page says who corrects its entries, and the late handover still goes through", async ({ browser }) => {
  const p = await who("sup2", browser);
  await go7(p, URL28, "supervisor-page");
  const day = await p.evaluate(async (l) => (await (await fetch(`/api/v1/production/shift-plan?line_id=${l}`)).json()) as { business_date: string; shifts: { shift_id: string }[] }, seed.w7.other_line_id);
  // opened by the real service and moved back a day (this throw-away database only)
  python7(`
import datetime as dt
from platform_core.devtools.engine_fixtures import caller
from platform_core.identity.models import User
from platform_core.production import shifts
from platform_core.tests.phase07_floor import days_ago
days_ago(shifts.open_shift(caller(User.objects.get(pk="${seed.people.sup2.user_id}")), line_id="${seed.w7.other_line_id}", business_date=dt.date.fromisoformat("${day.business_date}"), shift_id="${day.shifts[0]?.shift_id ?? ""}"))
`);
  await go7(p, URL28, "supervisor-page");
  await expect(p.getByTestId("alerts")).toContainText("ثبت‌های آن روز را فقط مدیر تولید اصلاح می‌کند");
  await p.getByTestId("handover-open").click();
  await expect(p.getByTestId("handover-dialog")).toContainText("هنوز می‌شود آن را تحویل داد");
  await shots7(p, "28-late-handover");
  await p.getByTestId("step-go").click();
  await saved(p, "شیفت تحویل داده شد");
  await expect(p.getByTestId("alerts")).not.toContainText("هنوز تحویل داده نشده");
});

test("no network and [simulated failure] error state", async ({ browser }) => {
  const p = await who("sup", browser);
  await s.sup?.ctx.setOffline(true);
  await expect(p.getByTestId("offline-strip")).toBeVisible();
  for (const t of ["presence-open", "stop-open", "fix-open"]) await expect(p.getByTestId(t)).toBeDisabled();
  await expect(p.getByTestId("data-time")).toHaveAttribute("data-stale", "yes");
  await s.sup?.ctx.setOffline(false);
  await expect(p.getByTestId("offline-strip")).toHaveCount(0);
  await p.route("**/production/line-board**", (route) => route.fulfill({ status: 503, json: { code: "UNAVAILABLE", message: "simulated" } }));
  await p.reload();
  await expect(p.getByTestId("state-error").first()).toBeVisible({ timeout: 20_000 });
  await p.unroute("**/production/line-board**");
});
