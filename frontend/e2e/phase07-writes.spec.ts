// PHASE_07 / 07.5 E2E, rework 1: what happens when the answer to a write is missing, late or refused in between, on the
// real stack (REV-1051 to REV-1056, REV-1059). Two kinds of steps are simulated and marked so: the browser drops an answer
// the server has given, and a 429. What a colleague does meanwhile runs through the real services (python7).
import { expect, test, type Page } from "@playwright/test";

import { SCREENSHOT_DIR } from "./env";
import { expectNoAxeViolations } from "./phase01-helpers";
import { login, SYN_PW_P2, type Session } from "./phase02-helpers";
import { go7, python7, seedPhase07, shots7, writes, type Seed7, type Who7 } from "./phase07-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(120_000);

const URL23 = "/production/terminal";
const URL28 = "/production/supervisor";
let seed: Seed7;
const s: Partial<Record<Who7, Session>> = {};
async function who(k: Who7, browser: Parameters<typeof login>[0]): Promise<Page> {
  s[k] ??= await login(browser, seed.people[k]);
  return s[k].page;
}
const fa = (n: number) => String(n).replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)] ?? d);
const done = (p: Page, n: number) => expect(p.getByTestId("tile-done")).toHaveText(fa(n));
const OFF = ["do-start", "do-output", "do-pause", "do-scrap", "do-close"];
async function one(p: Page): Promise<void> {
  await p.getByTestId("do-output").click();
  await p.getByTestId("pieces").fill("1");
  await p.getByTestId("step-go").click();
}
/** [simulated] The server books the next output; its answer does not arrive (`hang`: nothing arrives at all). */
async function loseAnswer(p: Page, hang = false): Promise<void> {
  await p.route("**/outputs", async (route) => {
    await route.fetch();
    if (!hang) await route.abort("connectionreset");
  }, { times: 1 });
}
const COMMON = `
import uuid, json
from django.db import transaction
from platform_core.devtools.engine_fixtures import caller as c, with_role
from platform_core.identity.models import User
from platform_core.production import batches as ba, floor as fl, interfaces as api, models as m, ports as po, shifts as sh
from platform_core.production.start import Hold
from platform_core.workforce.models import WorkforceMember
def k(): return f"syn-{uuid.uuid4()}"
def of(pk): return c(User.objects.get(pk=pk))
class Goods:
    # the rights of PHASE_08 are not in the catalogue yet: the stand-in names one that the inspector holds
    rights = po.QualityRights("production.qc.read", "production.qc.read")
    def quality_hold_state(self, caller, **of): return Hold.CLEAR
    def material_accepted(self, work_batch_id): return True
    def lots(self, work_batch_id): return []
    def open_returns(self, work_order_id): return False
`;

test.beforeAll(() => { seed = seedPhase07(Date.now().toString(36).slice(-5)); });
test.afterAll(async () => { for (const x of Object.values(s)) await x.ctx.close(); });

test("booked, answer lost, «رها کردن»: locked until the server has told what it has; then the entry stands in the list", async ({ browser }) => {
  const p = await who("op", browser);
  await go7(p, URL23, "recent-table");
  await done(p, 3);
  const before = Number(await p.getByTestId("tile-done").innerText().then((t) => t.replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d)))));
  const rows = await p.getByTestId("recent-row").count();
  const w = writes(p);
  await loseAnswer(p);
  await one(p);
  await expect(p.getByTestId("not-saved")).toContainText("نتیجه معلوم نیست");
  await p.route("**/command-outcome**", (route) => route.abort("connectionreset"));
  await p.getByTestId("abandon").click();
  await expect(p.getByTestId("stuck")).toContainText("ثبت تازه ممکن نیست");
  await p.keyboard.press("Escape"); // the dialog closes, the lock stays
  for (const t of OFF) await expect(p.getByTestId(t)).toBeDisabled();
  await p.goto("/#/production/lines"); // also after another page
  await p.goto(`/#${URL23}`);
  await expect(p.getByTestId("not-saved")).toContainText("۱ عدد خروجی سالم");
  await expect(p.getByTestId("do-output")).toBeDisabled();
  await p.screenshot({ path: `${SCREENSHOT_DIR}/phase07-23-abandon-locked.png` });
  await p.unroute("**/command-outcome**");
  await p.getByTestId("abandon").click();
  await expect(p.getByTestId("dropped")).toContainText("ثبت شده بود؛ دوباره ثبت نکنید");
  await expect(p.getByTestId("recent-row")).toHaveCount(rows + 1);
  await done(p, before + 1);
  await expect(p.getByTestId("do-output")).toBeEnabled();
  expect(w).toHaveLength(1);
});

test("answer lost, then 429 [simulated], then a session that really ended: the same key until the end, counted once", async ({ browser }) => {
  const p = await who("op", browser);
  const before = await p.getByTestId("recent-row").count();
  const w = writes(p);
  await loseAnswer(p);
  await one(p);
  await expect(p.getByTestId("not-saved")).toBeVisible();
  await p.route("**/outputs", (route) => route.fulfill({ status: 429, contentType: "application/problem+json", json: { type: "about:blank", title: "Rate limited", status: 429, code: "RATE_LIMITED", message_fa: "ساختگی", request_id: "00000000-0000-0000-0000-000000000000" } }), { times: 1 });
  await p.getByTestId("retry-same").click();
  await expect.poll(() => w.length).toBe(2);
  await expect(p.getByTestId("not-saved")).toContainText("نتیجه معلوم نیست");
  await s.op?.ctx.clearCookies();
  await p.getByTestId("retry-same").click();
  await expect(p.getByTestId("login-username")).toBeVisible();
  await p.getByTestId("login-username").fill(seed.people.op.username);
  await p.getByTestId("login-password").fill(SYN_PW_P2);
  await p.getByTestId("login-submit").click();
  await expect(p.getByTestId("mfa-code").or(p.getByTestId("not-saved"))).toBeVisible();
  if (await p.getByTestId("mfa-code").isVisible()) {
    await p.getByTestId("mfa-code").fill((await s.op?.totp.next()) ?? "");
    await p.getByTestId("mfa-submit").click();
  }
  await expect(p.getByTestId("not-saved")).toContainText("۱ عدد خروجی سالم");
  await expect(p.getByTestId("do-output")).toBeDisabled();
  await p.getByTestId("retry-same").click();
  await expect(p.getByTestId("saved")).toContainText("شماره رسید");
  await expect(p.getByTestId("recent-row")).toHaveCount(before + 1);
  expect(w.length).toBeGreaterThanOrEqual(4);
  expect(new Set(w.map((x) => x.key)).size).toBe(1);
});

test("nothing ever comes back [simulated hang]: after the time limit the result is unknown and the same entry can be sent again", async ({ browser }) => {
  const p = await who("op", browser);
  const before = await p.getByTestId("recent-row").count();
  const w = writes(p);
  await loseAnswer(p, true);
  await one(p);
  await expect(p.getByTestId("step-go")).toContainText("در حال ارسال");
  await expect(p.getByTestId("not-saved")).toContainText("نتیجه معلوم نیست", { timeout: 20_000 });
  await expect(p.getByRole("button", { name: "بستن", exact: true })).toBeEnabled();
  await p.getByTestId("retry-same").click();
  await expect(p.getByTestId("saved")).toBeVisible();
  await expect(p.getByTestId("recent-row")).toHaveCount(before + 1);
  expect(new Set(w.map((x) => x.key)).size).toBe(1);
  await p.unrouteAll({ behavior: "ignoreErrors" });
});

test("a colleague changes the operation while a correction is open: the figures before and now are shown and confirmed again", async ({ browser }) => {
  const p = await who("op", browser);
  await done(p, 6);
  const w = writes(p);
  await p.locator("[data-testid=recent-row]", { hasText: "ثبت شده" }).filter({ hasNotText: "ضایعات" }).last().getByTestId("recent-fix").click();
  await p.getByTestId("reason-input").fill("دلیل ساختگی آزمون");
  python7(`${COMMON}
a = m.ProductionActivity.objects.get(pk="${seed.w7.running_activity_id}")
other = m.ProductionActivity.objects.filter(batch_operation_id=a.batch_operation_id, state="RUNNING").exclude(pk=a.pk).get()
mate = m.ActivityParticipant.objects.select_related("member").get(activity=other).member
who = of(mate.user_id)
e = m.QuantityLedgerEntry.objects.filter(recorded_by_id=mate.user_id, kind="OUTPUT", batch_operation_id=a.batch_operation_id).get()
v = m.BatchOperation.objects.get(pk=a.batch_operation_id).row_version
fl.reverse_entry(who, e.pk, reason="دلیل ساختگی همکار", expected_version=v, idempotency_key=k())  # complete before, open again now
`);
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("changed")).toContainText("ثبت نشد");
  await expect(p.getByTestId("changed")).toContainText("سالم این عملیات: قبلاً ۶، حالا ۵");
  await expect(p.getByTestId("step-go")).toHaveCount(0);
  await p.screenshot({ path: `${SCREENSHOT_DIR}/phase07-23-changed.png` });
  await expectNoAxeViolations(p);
  await p.getByTestId("look").click();
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("saved")).toContainText("برگشت خورد");
  await done(p, 4);
  expect(w).toHaveLength(2);
  expect(w[0]?.key).not.toBe(w[1]?.key); // the 412 was a final answer
});

for (const [name, minutes] of [["fast", 10], ["slow", -10]] as const) {
  test(`a stop begins and ends by the clock of the server on a device that is ten minutes ${name}`, async ({ browser }) => {
    const x = await login(browser, seed.people.sup);
    await x.ctx.addInitScript((shift) => {
      const Real = Date;
      const now = () => Real.now() + shift;
      window.Date = new Proxy(Real, { construct: (T, a: unknown[]) => (a.length === 0 ? new T(now()) : new T(...(a as []))), get: (T, k) => (k === "now" ? now : (Reflect.get(T, k) as unknown)) });
    }, minutes * 60_000);
    const p = x.page;
    await go7(p, URL28, "people-table");
    expect(Math.abs((await p.evaluate(() => Date.now())) - Date.now() - minutes * 60_000)).toBeLessThan(30_000);
    type Stop = { started_at: string; ended_at: string | null };
    const answer = () => p.waitForResponse((r) => r.request().method() === "POST" && r.url().includes("/production/downtimes"));
    for (const [typed, back] of [["۰", 0], ["۲", 120_000]] as const) {
      await p.getByTestId("stop-open").click();
      await p.getByTestId("reason-choice-option").first().check();
      await p.getByTestId("step-go").click();
      await p.getByTestId("stop-ago").fill(typed);
      const [began] = await Promise.all([answer(), p.getByTestId("step-go").click()]);
      expect(began.status()).toBe(201);
      expect(Math.abs(Date.parse(((await began.json()) as Stop).started_at) - (Date.now() - back))).toBeLessThan(20_000);
      await expect(p.getByTestId("saved")).toContainText("توقف خط از ساعت");
      await p.getByTestId("stops-open").click();
      await p.getByTestId("stop-end").click();
      const [ended] = await Promise.all([answer(), p.getByTestId("step-go").click()]);
      expect(ended.status()).toBe(200);
      expect(Math.abs(Date.parse(((await ended.json()) as Stop).ended_at ?? "") - Date.now())).toBeLessThan(20_000);
      await expect(p.getByTestId("saved")).toContainText("پایان توقف ساعت");
    }
    await x.ctx.close();
    delete s.sup;
  });
}

test("two days wait: both are listed, the oldest first; the same supervisor receives both", async ({ browser }) => {
  python7(`${COMMON}
from platform_core.planning.calendar_windows import local_day
from platform_core.engine.context import db_now
from platform_core.tests.phase07_floor import days_ago
sup = of("${seed.people.sup.user_id}")
old, now = m.ShiftInstance.objects.get(pk="${seed.w7.yesterday_shift_id}"), m.ShiftInstance.objects.get(pk="${seed.w7.shift_id}")
days_ago(old, 1)
sh.submit_handover(sup, now.pk, expected_version=now.row_version, note="یادداشت ساختگی روز دوم")
days_ago(m.ShiftInstance.objects.get(pk=now.pk), 1)
sh.open_shift(sup, line_id=now.line_id, business_date=local_day(db_now()), shift_id=now.shift_id)
`);
  const p = await who("sup", browser);
  await go7(p, URL28, "people-table");
  await expect(p.getByTestId("receive-open")).toHaveCount(2);
  await shots7(p, "28-two-waiting");
  await p.getByTestId("receive-open").first().click();
  await expect(p.getByTestId("receive-dialog")).toContainText("یادداشت ساختگی تحویل");
  await p.getByTestId("receive-accept").click();
  await expect(p.getByTestId("receive-open")).toHaveCount(1); // the other day still waits and is still seen
  await p.getByTestId("receive-open").click();
  await expect(p.getByTestId("receive-dialog")).toContainText("یادداشت ساختگی روز دوم");
  await p.getByTestId("receive-accept").click();
  await expect(p.getByTestId("receive-open")).toHaveCount(0);
});

test("two days wait for different supervisors: each is offered his own day only", async ({ browser }) => {
  python7(`${COMMON}
from platform_core.planning.calendar_windows import local_day
from platform_core.engine.context import db_now
from platform_core.tests.phase07_floor import days_ago
sup, pm = of("${seed.people.sup2.user_id}"), of("${seed.people.pm.user_id}")
line = "${seed.w7.other_line_id}"
from platform_core.production.shifts import planned_shifts
from platform_core.resources.models import LineInstance
day = local_day(db_now())
cal = planned_shifts(LineInstance.objects.get(pk=line), day)[0].shift_id
for who, ago in ((sup, 2), (pm, 1)):
    x = sh.open_shift(who, line_id=line, business_date=day, shift_id=cal)
    x.refresh_from_db()
    sh.submit_handover(who, x.pk, expected_version=x.row_version, note=f"یادداشت ساختگی {ago}")
    days_ago(m.ShiftInstance.objects.get(pk=x.pk), ago)
sh.open_shift(sup, line_id=line, business_date=day, shift_id=cal)
`);
  const a = await who("sup2", browser);
  await go7(a, URL28, "people-table");
  await expect(a.getByTestId("alert").filter({ hasText: "منتظر تأیید" })).toHaveCount(2);
  await expect(a.getByTestId("receive-open")).toHaveCount(1);
  await a.getByTestId("receive-open").click();
  await expect(a.getByTestId("receive-dialog")).toContainText("یادداشت ساختگی 1");
  await a.keyboard.press("Escape");
  const b = await who("pm", browser);
  await go7(b, URL28, "people-table");
  await b.getByTestId("line-pick").selectOption(seed.w7.other_line_id);
  await expect(b.getByTestId("receive-open")).toHaveCount(1);
  await b.getByTestId("receive-open").click();
  await expect(b.getByTestId("receive-dialog")).toContainText("یادداشت ساختگی 2");
  await b.getByTestId("receive-accept").click();
  await expect(b.getByTestId("saved")).toContainText("پذیرفته شد");
  await a.getByTestId("refresh").click();
  await expect(a.getByTestId("receive-open")).toHaveCount(1);
});

test("a finished batch is found by its serial and corrected by the production manager after the shift was handed over", async ({ browser }) => {
  const batch = python7(`${COMMON}
goods = Goods()
op = of("${seed.people.op.user_id}")
b = m.WorkBatch.objects.get(pk="${seed.w7.blocked_batch_id}")
at = {o.opc_operation.seq_label: o.pk for o in m.BatchOperation.objects.select_related("opc_operation").filter(work_batch=b)}
with po.connected(po.Ports(quality=goods, material=goods)):
    def make(seq):
        a = fl.start_operation(op, at[seq], idempotency_key=k())
        fl.record_output(op, a.pk, good_qty=1, idempotency_key=k())
        a.refresh_from_db()
        fl.close_activity(op, a.pk, expected_version=a.row_version)
    make("10"); make("20")
    sub = fl.submit_to_quality(of("${seed.people.sup.user_id}"), at["30"], submitted_qty=1, idempotency_key=k())
    with transaction.atomic():
        api.apply_quality_disposition(of("${seed.people.qa.user_id}"), qc_submission_id=sub.pk, disposition_id=uuid.uuid4(), idempotency_key=k(), lines=[{"outcome": "RELEASED", "source": "UNDECIDED", "qty": 1, "defect_code": None}])
    make("40")
s = m.ShiftInstance.objects.filter(line_id="${seed.w7.line_id}", status="OPEN").get()
sh.submit_handover(of("${seed.people.sup.user_id}"), s.pk, expected_version=s.row_version, note="")
print("BATCH:" + str(b.pk))
`, "BATCH:");
  const p = await who("pm", browser);
  await go7(p, URL28, "people-table");
  await p.getByTestId("line-pick").selectOption(seed.w7.line_id);
  const board = await p.evaluate(async () => (await fetch("/api/v1/production/line-board")).text());
  expect(board).not.toContain(batch); // no line has work of it: it was out of reach before
  await p.getByTestId("fix-open").click();
  await p.getByTestId("fix-serial").fill(fa(Number(seed.w7.serial)));
  await p.getByTestId("fix-batch").selectOption(batch);
  await expect(p.getByTestId("fix-list")).toContainText("بسته‌بندی ساختگی");
  await p.getByTestId("fix-option").first().check();
  await p.getByTestId("fix-reason").fill("شمارش آخر اشتباه بود (ساختگی)");
  await shots7(p, "28-fix-finished");
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("saved")).toContainText("برگشت خورد");
  await p.getByTestId("fix-open").click();
  await p.getByTestId("fix-batch").selectOption(batch);
  await expect(p.getByTestId("fix-list")).not.toContainText("بسته‌بندی ساختگی");
  // the supervisor's turn is over (DEC-117 (a)): the server refuses and says whose it is
  const q = await who("sup", browser);
  await go7(q, URL28, "people-table");
  await q.getByTestId("fix-open").click();
  await q.getByTestId("fix-option").first().check();
  await q.getByTestId("fix-reason").fill("دلیل ساختگی آزمون");
  await q.getByTestId("step-go").click();
  await expect(q.getByTestId("fix-dialog").getByRole("alert")).toContainText("اصلاح");
});

test("[simulated long texts] long names and titles wrap and hide nothing (28 and 48)", async ({ browser }) => {
  const long = "عنوان ساختگی بسیار بلند برای آزمون شکستن خط در جدول و کارت‌های سالن تولید بدون بریدن هیچ بخشی";
  const p = await who("pm", browser);
  await p.route("**/operator-performance", async (route) => {
    const r = await route.fetch();
    const body = (await r.json()) as { rows: { display_label: string; operation_title_fa: string }[] };
    for (const x of body.rows) { x.display_label = long; x.operation_title_fa = long; }
    await route.fulfill({ response: r, json: body });
  });
  await go7(p, URL28, "people-table");
  await p.getByTestId("line-pick").selectOption(seed.w7.line_id);
  await expect(p.getByTestId("person-row").filter({ hasText: long }).first()).toBeVisible();
  const over = await p.getByTestId("people-table").evaluate((t) => t.scrollWidth - (t.parentElement?.clientWidth ?? 0));
  expect(over).toBeLessThanOrEqual(0); // every column is in view
  await p.route("**/production/public-board", async (route) => {
    const r = await route.fetch();
    await route.fulfill({ response: r, json: { ...((await r.json()) as object), shift_title_fa: long } });
  });
  await go7(p, "/production/hall-board", "hall-grid");
  for (const vp of [1440, 390]) {
    await p.setViewportSize({ width: vp, height: 900 });
    const box = p.getByTestId("kpi-shift").locator(".p7hall__shift");
    await expect(box).toHaveText(long);
    expect(await box.evaluate((e) => [e.scrollWidth - e.clientWidth, getComputedStyle(e).textOverflow])).toEqual([0, "clip"]);
  }
  await p.unrouteAll({ behavior: "ignoreErrors" });
});
