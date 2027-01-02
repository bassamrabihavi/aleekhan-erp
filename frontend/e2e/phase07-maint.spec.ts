// PHASE_07 / 07.5 E2E, page 51 on the real stack: repair orders, part needs, instruments and calibrations, who may write and
// who only reads, and what happens when an answer is lost. Simulated and marked so: a dropped answer, slow lists, no network.
// What a colleague does meanwhile runs through the real services (python7).
import { expect, test, type Page } from "@playwright/test";

import { expectNoAxeViolations, SCAN_WITH_TEST_DOUBLE } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { atRest, go7, python7, seedMaint51, shots7, status, type Seed51, type Who51 } from "./phase07-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(120_000);

const URL51 = "/maintenance/machines";
let seed: Seed51;
const s: Partial<Record<Who51, Session>> = {};
async function who(k: Who51, browser: Parameters<typeof login>[0]): Promise<Page> {
  s[k] ??= await login(browser, seed.people[k]);
  return s[k].page;
}
/** A Jalali day `days` from today, as a person types it. */
const jalali = (days: number): string =>
  new Intl.DateTimeFormat("fa-IR-u-ca-persian-nu-arabext", { timeZone: "Asia/Tehran", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(Date.now() + days * 86_400_000));
const order = (p: Page, no: string) => p.getByTestId("orders-panel").getByTestId("order-row").filter({ hasText: no });
const tool = (p: Page, no: string) => p.getByTestId("instrument-row").filter({ hasText: no });
const openOrder = async (p: Page, no: string) => { await order(p, no).getByTestId("order-open").click(); await expect(p.getByTestId("order-dialog")).toBeVisible(); };
const figure = async (p: Page, id: string): Promise<number> => Number((await p.getByTestId(id).locator("strong").innerText()).replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d))));
async function newOrder(p: Page, text: string): Promise<void> {
  await p.getByTestId("order-new").click();
  const d = p.getByTestId("order-new-dialog");
  await d.getByTestId("order-machine").selectOption(seed.m51.machines[1]?.id ?? "");
  await d.getByTestId("order-text").fill(text);
  await d.getByTestId("step-go").click();
}
/** Every write of the page, with its key; the question about a key is not one. */
function writes51(p: Page): { url: string; key: string }[] {
  const out: { url: string; key: string }[] = [];
  p.on("request", (r) => { if (r.method() === "POST" && r.url().includes("/maintenance/")) out.push({ url: new URL(r.url()).pathname, key: r.headers()["idempotency-key"] ?? "" }); });
  return out;
}

test.beforeAll(() => { seed = seedMaint51(Date.now().toString(36).slice(-5)); });
test.afterAll(async () => { for (const x of Object.values(s)) await x.ctx.close(); });

test("the officer opens an order with a planned day, and it ends with a result; the machine stays as it is", async ({ browser }) => {
  const p = await who("mnt", browser);
  await go7(p, URL51, "orders-table");
  const services = await figure(p, "kpi-services"); // other specs may have left stops of their own
  expect(services).toBeGreaterThanOrEqual(1);
  expect(await figure(p, "kpi-calibration")).toBe(1);
  await expect(p.getByTestId("kpi-calibration")).toContainText("۱ مردود · ۱ کالیبره نشده");
  await p.getByTestId("order-new").click();
  const d = p.getByTestId("order-new-dialog");
  const machine = seed.m51.machines[0];
  await d.getByTestId("order-machine").selectOption(machine?.id ?? "");
  await d.getByTestId("order-kind-option").nth(1).check();
  await d.getByTestId("order-text").fill("سرویس ساختگی با روز برنامه");
  await d.getByTestId("order-due").fill(jalali(-1));
  await expect(d).toContainText("روز برنامه گذشته است");
  await expect(d.getByTestId("step-go")).toBeDisabled();
  await d.getByTestId("order-due").fill(jalali(3));
  await d.getByTestId("order-stop").selectOption({ index: 1 });
  await d.getByTestId("step-go").click();
  const said = await p.getByTestId("saved").innerText();
  const no = /MO\S+/.exec(said)?.[0] ?? "";
  expect(no).not.toBe("");
  await expect.poll(() => figure(p, "kpi-services")).toBe(services + 1);
  await expect(p.getByTestId("order-new")).toBeFocused();
  await openOrder(p, no);
  await expect(p.getByTestId("order-dialog")).toContainText("خرابی از");
  await p.getByTestId("order-done").click();
  await expect(p.getByTestId("done-machine")).toContainText("توقف باز دارد");
  await p.getByTestId("done-note").fill("نتیجه ساختگی");
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("saved")).toContainText("پایان یافت");
  await expect(order(p, no)).toHaveCount(0);
  await expect(p.getByTestId("downtime-row").filter({ hasText: machine?.code })).toHaveCount(1); // not released by it
  await p.getByTestId("orders-status").selectOption("DONE");
  await openOrder(p, no);
  await expect(p.getByTestId("order-result")).toHaveText("نتیجه ساختگی");
  await expect(p.getByTestId("order-opened")).toContainText("ساعت");
  await expect(p.getByTestId("order-done")).toHaveCount(0);
  await p.keyboard.press("Escape");
});

test("a part need in its unit: the officer gets the units and nothing else of the material master", async ({ browser }) => {
  const p = await who("mnt", browser);
  await go7(p, URL51, "orders-table");
  await openOrder(p, seed.m51.repair.no);
  await expect(p.getByTestId("order-part")).toContainText("۲٫۵");
  await expect(p.getByTestId("order-part")).toContainText("مرجع تأمین: ندارد");
  await p.getByTestId("order-part-new").click();
  await expect(p.getByTestId("part-material")).toHaveCount(0);
  await p.getByTestId("part-text").fill("سوزن ساختگی");
  await p.getByTestId("part-qty").fill("0");
  await expect(p.getByTestId("part-dialog")).toContainText("عدد بزرگ‌تر از صفر");
  await p.getByTestId("part-qty").fill("۱٫۲۵");
  await p.getByTestId("part-unit").selectOption(seed.m51.unit);
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("saved")).toContainText("ثبت شد");
  await expect(order(p, seed.m51.repair.no)).toContainText("۲ قلم");
  for (const x of ["/materials/uoms", "/materials/items"]) expect(await status(p, x)).toBe(403);
});

test("answer lost: the same key again, one order; after «رها کردن» a late request books nothing", async ({ browser }) => {
  const p = await who("mnt", browser);
  await go7(p, URL51, "orders-table");
  const w = writes51(p);
  const text = `پاسخ گم‌شده ساختگی ${seed.run}`;
  await p.route("**/maintenance/orders", async (r) => { await r.fetch(); await r.abort("connectionreset"); }, { times: 1 });
  await newOrder(p, text);
  await expect(p.getByTestId("not-saved")).toContainText("نتیجه معلوم نیست");
  await p.keyboard.press("Escape");
  await expect(p.getByTestId("order-new")).toBeDisabled();
  await expect(p.getByTestId("instrument-new")).toBeDisabled();
  await expect(p.getByTestId("orders-why")).toContainText("هنوز تأیید نشده");
  await p.getByTestId("retry-same").click();
  await expect(p.getByTestId("saved")).toContainText("باز شد");
  await expect(p.getByTestId("order-row").filter({ hasText: text })).toHaveCount(1);
  expect(w).toHaveLength(2);
  expect(new Set(w.map((x) => x.key)).size).toBe(1);

  const q = await who("both", browser);
  await go7(q, URL51, "orders-table");
  const dropped = `رهاشده ساختگی ${seed.run}`;
  let late: { url: string; headers: Record<string, string>; body: string | null } | null = null;
  await q.route("**/maintenance/orders", async (r) => { late = { url: r.request().url(), headers: r.request().headers(), body: r.request().postData() }; await r.abort("connectionreset"); }, { times: 1 });
  await newOrder(q, dropped);
  await q.getByTestId("abandon").click();
  await expect(q.getByTestId("dropped")).toContainText("ثبت نشده است");
  const got = await q.evaluate(async (x) => {
    if (!x) return [0, ""];
    const keep = Object.fromEntries(Object.entries(x.headers).filter(([k]) => /^(content-type|accept|x-csrftoken|idempotency-key)$/.test(k)));
    const a = await fetch(x.url, { method: "POST", headers: keep, body: x.body });
    return [a.status, ((await a.json()) as { errors?: { code: string }[] }).errors?.[0]?.code ?? ""];
  }, late as { url: string; headers: Record<string, string>; body: string | null } | null);
  expect(got).toEqual([409, "COMMAND_CANCELLED"]);
  await go7(q, URL51, "orders-table");
  await expect(q.getByTestId("order-row").filter({ hasText: dropped })).toHaveCount(0);
});

test("«رها کردن» by the officer: the server says what it holds, whether the write arrived or not", async ({ browser }) => {
  const p = await who("mnt", browser);
  await go7(p, URL51, "orders-table");
  await p.route("**/maintenance/orders", (r) => r.abort("connectionreset"), { times: 1 });
  const never = `نرسیده ساختگی ${seed.run}`;
  await newOrder(p, never);
  await p.getByTestId("abandon").click();
  await expect(p.getByTestId("dropped")).toContainText("ثبت نشده است");
  await expect(p.getByTestId("order-row").filter({ hasText: never })).toHaveCount(0);

  await p.route("**/maintenance/orders", async (r) => { await r.fetch(); await r.abort("connectionreset"); }, { times: 1 });
  const arrived = `رسیده ساختگی ${seed.run}`;
  await newOrder(p, arrived);
  await p.getByTestId("abandon").click();
  await expect(p.getByTestId("dropped")).toContainText("در سرور ثبت شده بود");
  await expect(p.getByTestId("order-row").filter({ hasText: arrived })).toHaveCount(1);
  // closing own keys opens no production data
  for (const x of ["/production/activities", "/production/batches"]) expect(await status(p, x)).toBe(403);
});

test("a colleague adds a part meanwhile: the cancellation shows it and asks again", async ({ browser }) => {
  const p = await who("mnt", browser);
  await go7(p, URL51, "orders-table");
  await openOrder(p, seed.m51.service.no);
  await p.getByTestId("order-cancel").click();
  await p.getByTestId("reason-input").fill("دلیل ساختگی لغو");
  python7(`
import uuid
from platform_core.devtools.engine_fixtures import caller
from platform_core.identity.models import User
from platform_core.production import maintenance as mt
mt.add_spare_part_need(caller(User.objects.get(pk="${seed.people.both.user_id}")), "${seed.m51.service.id}", description="فیلتر ساختگی", qty="1", uom="${seed.m51.unit}", idempotency_key=str(uuid.uuid4()))
`);
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("changed")).toContainText("فیلتر ساختگی");
  await expect(order(p, seed.m51.service.no)).toHaveCount(1);
  await p.getByTestId("look").click();
  await expect(p.getByTestId("reason-input")).toHaveValue("دلیل ساختگی لغو");
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("saved")).toContainText("لغو شد");
  await expect(order(p, seed.m51.service.no)).toHaveCount(0);
  await p.getByTestId("orders-status").selectOption("CANCELLED");
  await openOrder(p, seed.m51.service.no);
  await expect(p.getByTestId("order-result")).toHaveText("دلیل ساختگی لغو");
  await p.keyboard.press("Escape");
});

test("instruments: a number once, a calibration without a certificate carries «بدون گواهی», the history keeps all", async ({ browser }) => {
  const p = await who("mnt", browser);
  await go7(p, URL51, "instruments-table");
  const no = `SYN-N1-${seed.run.toUpperCase()}`;
  const add = async (n: string) => { await p.getByTestId("instrument-new").click(); await p.getByTestId("instrument-no").fill(n); await p.getByTestId("instrument-title").fill("گیج ساختگی"); await p.getByTestId("step-go").click(); };
  await add(seed.m51.instruments.valid.no);
  await expect(p.getByTestId("action-error")).toContainText("شماره ابزار: این کد قبلاً استفاده شده است");
  await p.keyboard.press("Escape");
  await add(no);
  await expect(p.getByTestId("saved")).toContainText("ثبت شد");
  await expect(tool(p, no)).toContainText("کالیبره نشده");
  await expect(tool(p, no).getByTestId("no-certificate")).toHaveCount(0);

  await tool(p, no).getByTestId("instrument-calibrate").click();
  const d = p.getByTestId("calibration-dialog");
  await expect(d).toContainText("بدون گواهی");
  await d.getByTestId("calibration-day").fill(jalali(1));
  await expect(d).toContainText("هنوز نرسیده است");
  await d.getByTestId("calibration-day").fill(jalali(0));
  await d.getByTestId("calibration-result-option").first().check();
  await expect(d.getByTestId("step-go")).toBeDisabled();
  await d.getByTestId("calibration-until").fill(jalali(200));
  await d.getByTestId("step-go").click();
  await expect(p.getByTestId("saved")).toContainText("بدون گواهی");
  await expect(p.getByTestId("certificate-dialog")).toContainText("کالیبراسیون ثبت شد");
  await p.keyboard.press("Escape");
  await expect(tool(p, no)).toContainText("معتبر");
  await expect(tool(p, no)).toContainText("۲۰۰ روز مانده");
  await expect(tool(p, no).getByTestId("no-certificate")).toBeVisible();

  // a failure on the same day wins: the instrument is out until it passes on a later day
  await tool(p, no).getByTestId("instrument-calibrate").click();
  await d.getByTestId("calibration-day").fill(jalali(0));
  await d.getByTestId("calibration-result-option").nth(1).check();
  await expect(d.getByTestId("calibration-until")).toHaveCount(0);
  await d.getByTestId("step-go").click();
  await expect(p.getByTestId("certificate-dialog")).toBeVisible();
  await p.keyboard.press("Escape");
  await expect(tool(p, no)).toContainText("مردود");
  await tool(p, no).getByTestId("instrument-history").click();
  await expect(p.getByTestId("calibration-row")).toHaveCount(2);
  await expect(p.getByTestId("history-dialog").getByTestId("no-certificate")).toHaveCount(2);
  await p.keyboard.press("Escape");
});

/** In two parts, so that no virus scanner stops at this file. */
const MARK = ["EI", "CAR"].join("");
/** The virus scan of the test double (no ClamAV in this run); it refuses the EICAR text. */
const scan = () => { python7(SCAN_WITH_TEST_DOUBLE); };
const pdf = (text: string) => ({ name: "syn-certificate.pdf", mimeType: "application/pdf", buffer: Buffer.from(`%PDF-1.4\n% ${text}\n%%EOF\n`) });

test("the certificate: with the calibration and for an earlier one; the warning ends only after the virus scan", async ({ browser }) => {
  const p = await who("mnt", browser);
  await go7(p, URL51, "instruments-table");
  const none = await p.getByTestId("no-certificate-count").innerText();
  // right after a new calibration
  const one = tool(p, seed.m51.instruments.never.no);
  await one.getByTestId("instrument-calibrate").click();
  await p.getByTestId("calibration-day").fill(jalali(0));
  await p.getByTestId("calibration-result-option").first().check();
  await p.getByTestId("calibration-until").fill(jalali(100));
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("certificate-dialog")).toContainText("کالیبراسیون ثبت شد");
  await expect(p.getByTestId("step-go")).toBeDisabled();
  await p.getByTestId("certificate-file").setInputFiles(pdf(`synthetic new ${seed.run}`));
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("saved")).toContainText("فایل در حال بررسی است");
  await expect(one.getByTestId("no-certificate")).toBeVisible();
  await expect(one.getByTestId("certificate-checking")).toBeVisible();
  // for a calibration recorded earlier: a refused file, then a good one
  const two = tool(p, seed.m51.instruments.valid.no);
  const bring = async (text: string) => {
    await two.getByTestId("instrument-history").click();
    await p.getByTestId("certificate-open").click();
    await p.getByTestId("certificate-file").setInputFiles(pdf(text));
    await p.getByTestId("step-go").click();
    await expect(p.getByTestId("saved")).toContainText("فایل در حال بررسی است");
    await expect(two.getByTestId("certificate-checking")).toBeVisible();
  };
  await bring(`X5O!P%@AP[4\\PZX54(P^)7CC)7}$${MARK}-STANDARD-ANTIVIRUS-TEST-FILE!$H+H* ${seed.run}`);
  scan();
  await go7(p, URL51, "instruments-table");
  await expect(one.getByTestId("no-certificate")).toHaveCount(0);
  await expect(two.getByTestId("no-certificate")).toBeVisible();
  await expect(two.getByTestId("certificate-rejected")).toBeVisible();
  await bring(`synthetic later ${seed.run}`);
  scan();
  await go7(p, URL51, "instruments-table");
  await expect(two.getByTestId("no-certificate")).toHaveCount(0);
  await two.getByTestId("instrument-history").click();
  await expect(p.getByTestId("certificate-attached")).toBeVisible();
  await expect(p.getByTestId("certificate-open")).toHaveCount(0); // an accepted one is not replaced
  await p.keyboard.press("Escape");
  expect(await p.getByTestId("no-certificate-count").innerText()).not.toBe(none);
  expect(await status(p, "/documents")).toBe(403); // the right to bring a file opens no document
});

test("a certificate that exists is shown as such, without the warning", async ({ browser }) => {
  python7(`
import uuid
from platform_core.devtools.engine_fixtures import caller
from platform_core.engine.context import db_now
from platform_core.identity.models import User
from platform_core.planning.calendar_windows import local_day
from platform_core.production import maintenance as mt
import datetime as dt
u = User.objects.get(pk="${seed.people.mnt.user_id}")
t = local_day(db_now())
c = mt.record_calibration(caller(u), "${seed.m51.instruments.expired.id}", calibrated_on=t, valid_until=t + dt.timedelta(days=90), result="PASS", idempotency_key=str(uuid.uuid4()))
# the command takes no document (REV-1184): the certificate comes through the upload, then the scan
mt.attach_certificate(caller(u), c.instrument_id, c.pk, filename="syn-certificate.pdf", data=b"%PDF-1.4\\n% synthetic ready ${seed.run}\\n%%EOF\\n", idempotency_key=str(uuid.uuid4()))
`);
  scan();
  const p = await who("mnt", browser);
  await go7(p, URL51, "instruments-table");
  const row = tool(p, seed.m51.instruments.expired.no);
  await expect(row).toContainText("معتبر");
  await expect(row.getByTestId("no-certificate")).toHaveCount(0);
  await row.getByTestId("instrument-history").click();
  await expect(p.getByTestId("calibration-row").first()).toContainText("ثبت شده");
  await expect(p.getByTestId("calibration-row").nth(1)).toContainText("بدون گواهی");
  await p.keyboard.press("Escape");
});

test("[simulated: slow lists] «ثبت شد» comes at once; nothing new until the lists are fresh, and no false alarm", async ({ browser }) => {
  const p = await who("mnt", browser);
  await go7(p, URL51, "orders-table");
  await openOrder(p, seed.m51.repair.no);
  await p.getByTestId("order-done").click();
  await p.getByTestId("done-note").fill("نتیجه ساختگی");
  await p.evaluate(() => {
    const seen: string[] = [];
    (window as unknown as { alarms: string[] }).alarms = seen;
    new MutationObserver(() => { for (const x of document.querySelectorAll("[data-testid=changed],[data-testid=gone-dialog]")) seen.push(x.textContent); }).observe(document.body, { childList: true, subtree: true });
  });
  await p.route(/maintenance\/orders\?/, async (r) => { await new Promise((ok) => { setTimeout(ok, 5_000); }); await r.continue().catch(() => undefined); });
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("saved")).toBeVisible({ timeout: 3_000 });
  await expect(p.getByTestId("done-dialog")).toHaveCount(0);
  await expect(p.getByTestId("order-new")).toBeDisabled();
  await expect(p.getByTestId("orders-why")).toContainText("فهرست‌ها تازه می‌شود");
  await expect(p.getByTestId("order-new")).toBeEnabled({ timeout: 15_000 });
  expect(await p.evaluate(() => (window as unknown as { alarms: string[] }).alarms)).toEqual([]);
  await p.unroute(/maintenance\/orders\?/);
});

test("[simulated: slow lists, lost answer] the certificate step: nothing is «being sent», it can be closed, and it comes back with the page", async ({ browser }) => {
  const p = await who("mnt", browser);
  await go7(p, URL51, "instruments-table");
  const row = tool(p, seed.m51.instruments.expired.no);
  const record = async () => {
    await row.getByTestId("instrument-calibrate").click();
    await p.getByTestId("calibration-day").fill(jalali(0));
    await p.getByTestId("calibration-result-option").nth(1).check();
    await p.getByTestId("step-go").click();
  };
  await p.route(/maintenance\/instruments\?/, async (r) => { await new Promise((ok) => { setTimeout(ok, 5_000); }); await r.continue().catch(() => undefined); });
  await record();
  const d = p.getByTestId("certificate-dialog");
  await expect(d.getByTestId("step-go")).toHaveText("فهرست‌ها تازه می‌شود…", { timeout: 3_000 });
  await d.getByRole("button", { name: "بستن" }).click();
  await expect(d).toHaveCount(0);
  await p.unroute(/maintenance\/instruments\?/);
  await expect(row.getByTestId("instrument-calibrate")).toBeEnabled({ timeout: 15_000 });

  const w = writes51(p);
  await p.route("**/calibrations", async (r) => { await r.fetch(); await r.abort("connectionreset"); }, { times: 1 });
  await record();
  await expect(p.getByTestId("not-saved")).toContainText("نتیجه معلوم نیست");
  await p.evaluate(() => { window.location.hash = "#/me/sessions"; });
  await expect(p.getByTestId("page-machines")).toHaveCount(0);
  await p.evaluate((u) => { window.location.hash = `#${u}`; }, URL51);
  await p.getByTestId("retry-same").click();
  await expect(d).toContainText(seed.m51.instruments.expired.no);
  expect(new Set(w.map((x) => x.key)).size).toBe(1);
  await p.keyboard.press("Escape");
});

test("a machine stop is not released in the future", async ({ browser }) => {
  const p = await who("mnt", browser);
  await go7(p, URL51, "downtime-table");
  const local = (ms: number) => new Date(ms + 3.5 * 3_600_000).toISOString().slice(0, 16);
  await p.getByTestId("downtime-row").filter({ hasText: seed.m51.machines[0]?.code }).getByTestId("downtime-release").click();
  await p.getByTestId("release-at").fill(local(Date.now() + 86_400_000));
  await expect(p.getByTestId("release-future")).toBeVisible();
  await expect(p.getByTestId("release-submit")).toBeDisabled();
  await p.getByTestId("release-at").fill(local(Date.now()));
  await expect(p.getByTestId("release-future")).toHaveCount(0);
  await expect(p.getByTestId("release-submit")).toBeEnabled();
  await p.keyboard.press("Escape"); // later tests need the stop
});

test("without the network nothing can be recorded, and the page says so", async ({ browser }) => {
  const p = await who("mnt", browser);
  await go7(p, URL51, "orders-table");
  await s.mnt?.ctx.setOffline(true);
  await expect(p.getByTestId("offline-strip")).toBeVisible();
  for (const t of ["order-new", "instrument-new", "downtime-new-disabled"]) await expect(p.getByTestId(t)).toBeDisabled();
  await expect(p.getByTestId("instruments-why")).toContainText("ارتباط قطع است");
  await s.mnt?.ctx.setOffline(false);
  await expect(p.getByTestId("order-new")).toBeEnabled();
});

test("who only reads: Quality sees instruments and no orders, the supervisor the orders of his line, management the machines", async ({ browser }) => {
  const q = await who("qa", browser);
  await go7(q, URL51, "instruments-table");
  await expect(q.locator('a[href="#/maintenance/machines"]').first()).toBeAttached(); // the menu has the page
  await expect(q.getByTestId("instrument-new")).toBeDisabled();
  await expect(q.getByTestId("instruments-why")).toContainText("با مسئول نگهداری است");
  await expect(q.getByTestId("instrument-calibrate")).toHaveCount(0);
  await expect(q.getByTestId("orders-panel")).toHaveCount(0);
  await tool(q, seed.m51.instruments.valid.no).getByTestId("instrument-history").click();
  await expect(q.getByTestId("calibration-row")).toHaveCount(1);
  await q.keyboard.press("Escape");
  expect(await status(q, "/maintenance/orders")).toBe(403);
  await expectNoAxeViolations(q);

  // one open order on each line: the supervisor of the first line may see one of them
  python7(`
import uuid
from platform_core.devtools.engine_fixtures import caller
from platform_core.identity.models import User
from platform_core.production import maintenance as mt
for m in (${JSON.stringify(seed.m51.machines.slice(0, 2).map((x) => x.id))}):
    mt.open_maintenance_order(caller(User.objects.get(pk="${seed.people.mnt.user_id}")), machine_id=m, kind="REPAIR", description="ساختگی برای دو خط", idempotency_key=str(uuid.uuid4()))
`);
  const u = await who("sup", browser);
  await go7(u, URL51, "orders-table");
  await expect(u.getByTestId("instruments-panel")).toHaveCount(0);
  await expect(u.getByTestId("orders-new")).toBeDisabled();
  const other = seed.m51.machines[1]?.code ?? "";
  await expect(u.getByTestId("machines-table")).not.toContainText(other);
  await expect(u.getByTestId("orders-table")).toContainText(seed.m51.machines[0]?.code ?? "?");
  await expect(u.getByTestId("orders-table")).not.toContainText(other);
  expect(await status(u, `/maintenance/orders/${seed.m51.service.id}`)).toBe(404);

  const v = await who("viewer", browser);
  await go7(v, URL51, "machines-table");
  await expect(v.getByTestId("attention-table")).toContainText("برای نقش شما باز نیست");
  await expect(v.getByTestId("kpi-calibration")).toContainText("—");
});

test("long names stay whole, targets are 44 px, keyboard, and the pictures at four widths", async ({ browser }) => {
  const long = "ابزار ساختگی با نام بسیار بلند برای آزمون شکستن خط و دیده شدن همه حرف‌ها تا آخر";
  python7(`
import uuid
from platform_core.devtools.engine_fixtures import caller
from platform_core.identity.models import User
from platform_core.production import maintenance as mt
c = caller(User.objects.get(pk="${seed.people.mnt.user_id}"))
mt.register_measuring_instrument(c, instrument_no="SYN-LONG-${seed.run}", title_fa="${long}", idempotency_key=str(uuid.uuid4()))
mt.open_maintenance_order(c, machine_id="${seed.m51.machines[2]?.id ?? ""}", kind="REPAIR", description="${long}", idempotency_key=str(uuid.uuid4()))
`);
  const p = await who("mnt", browser);
  await go7(p, URL51, "instruments-table");
  await shots7(p, "maintenance");
  await p.setViewportSize({ width: 390, height: 844 });
  await atRest(p); // the shell slides to its new width; a button under way lies under the head of its table (REV-2126)
  const cell = tool(p, "SYN-LONG").locator("td.p51long");
  await expect(cell).toHaveText(long);
  expect(await cell.evaluate((e) => e.scrollWidth <= e.clientWidth && getComputedStyle(e).textOverflow !== "ellipsis")).toBe(true);
  // every control of the page itself: 44 px are really hit, from the upper to the lower edge
  const small = await p.evaluate(() => {
    const out: string[] = [];
    for (const b of document.querySelectorAll<HTMLElement>('[data-testid="page-machines"] button, [data-testid="page-machines"] select, [data-testid="page-machines"] input')) {
      if (b.matches(":disabled")) continue;
      b.scrollIntoView({ block: "center", inline: "center" });
      const r = b.getBoundingClientRect();
      const x = r.left + r.width / 2;
      const y = r.top + r.height / 2;
      const miss: string[] = [];
      const hit = (dy: number) => { const e = document.elementFromPoint(x, y + dy); if (e === null || !(b.contains(e) || e === b)) miss.push(`${String(dy)}:${e?.className ?? "-"}`); };
      hit(-21);
      hit(21);
      if (r.width < 44 || miss.length > 0) out.push(`${b.dataset.testid ?? b.textContent}: ${String(Math.round(r.width))}x${String(Math.round(r.height))} ${miss.join()}`);
    }
    return out;
  });
  expect(small).toEqual([]);
  await p.setViewportSize({ width: 1440, height: 900 });
  await p.getByTestId("order-new").focus();
  await p.keyboard.press("Enter");
  await expect(p.getByTestId("order-machine")).toBeFocused();
  await shots7(p, "maintenance-order");
  await p.keyboard.press("Escape");
  await expect(p.getByTestId("order-new")).toBeFocused();
  await tool(p, "SYN-LONG").getByTestId("instrument-calibrate").click();
  await shots7(p, "maintenance-calibration");
  await expectNoAxeViolations(p);
  await p.keyboard.press("Escape");
  await tool(p, seed.m51.instruments.failed.no).getByTestId("instrument-history").click();
  await p.getByTestId("certificate-open").click();
  await expectNoAxeViolations(p); // before the pictures: the menu slides when the width changes
  await shots7(p, "maintenance-certificate");
  await p.keyboard.press("Escape");
  await expectNoAxeViolations(p);
  // no decision number and no machine word on the page
  const words = await p.getByTestId("page-machines").innerText();
  expect(words).not.toMatch(/DEC-|PHASE|Maintenance|NEVER|EXPIRED|undefined|null/);
});
