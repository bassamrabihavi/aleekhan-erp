// PHASE_10 / 10.5 E2E against the real stack (scripts/e2e.sh: Django runserver + throw-away PostgreSQL + Vite proxy).
// Serial; one synthetic person per matrix v10.1 role (phase10-helpers.ts), a synthetic world (phase10-seed.ts).
//   PRICE-01 (page 34): an estimate made through the UI is COMPLETE with approved inputs («در نرخ سربار», set-up once
//          per order); with a missing overhead rate every reason is named
//          in Persian, no total, no zero; the comparison shows only calculated quantities; a finished estimate is not
//          reviewable while incomplete
//   PRICE-03 (REV-1371, P10-D15): the cost officer picks a basis by name, calculates, its BOM is replaced, he calculates again
//          on the present basis without an id; the old one is marked in the lists; a style without an approved basis
//   RATE-01: a machine rate proposed by the cost officer, approved by the finance manager (MFA)
//   RATE-02: HR runs, cost proposes from the run, finance approves; a hidden rate shows its general reason and no amount;
//          refusals of a run with the first day and the members; overhead per labour minute; an estimate with a hidden rate
//   MAT-01: a material price proposed by supply, approved by the supply manager who has no material list (403 texts)
//   QUOTE-01: draft -> review and issue by ANOTHER person (MFA) -> read-only -> withdrawn; no margin for the officer
//   QUOTE-02 (P10-D13): a replaced price makes an estimate outdated: warning, no review, refused at issue; a fresh one works
//   REVIEW-01 (P10-D16): Finance is not offered an estimate that the owner reviews; the owner alone on page 34, amounts
//          only after a fresh MFA, then the review
//   SKILL-01 (page 38): the level scale is refused 409 (P10-D6); certificate; training started and completed
//   PAY-01: a value needs a purpose and a fresh MFA, one logged view, and leaves on hide, route change, page hidden,
//          time and logout; it is never in storage, cookies, URL, title, console or another response
//   PAY-02: a pay change request: draft, list on demand without a value, submit; production manager, HR manager, owner
//          decide one stage each; 404 after somebody else decided; OWN_RECORD
//   PAY-04 (P10-D18): a deputy with that role alone sees and decides the one request about the production manager; who it waits for
//   PAY-05 (P10-D11): HR asks to cancel an approved change, the owner refuses, then approves (MFA); about the owner his deputy;
//          too late and already waiting; reason and note only in the logged view
//   TIME-01 (DEC-011): an estimate on an estimated time standard says so, and the offer on it too; nothing is blocked
//   PAY-03: Finance and the administrator never see pay: UI, every network answer, direct API calls (403)
//   REP-01 (page 35): honest empty state; [simulated] OK / STALE / lineage on a rewritten answer (no metric can exist)
//   PERF-01 (page 37): «PHASE_07», no figure, no request to a performance source
//   CUR-01 (P10-D2): toman for reading only, one choice; entry and an issued offer in rial
//   ERR-01 [simulated]: 409 / 412 / 422 / 429 texts, the key kept over a retry, double click makes one request
//   denied roles, menu, keyboard, axe, screenshots at 1440 / 1180 / 768 / 390.
import { expect, test, type Locator, type Page, type Request, type Response } from "@playwright/test";

import { answerStepUp, expectNoAxeViolations, SYN_LABEL } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { ageMfa10, replaceBom10, seedPhase10, setActive10, shots10, type Seed10, type Who10 } from "./phase10-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(300_000);

const RUN = Date.now().toString(36).slice(-5);
let seed: Seed10;
const s: Partial<Record<Who10, Session>> = {};
/** Every /api answer and console line of every session: scanned for the invented pay markers. */
const seen: { who: Who10; url: string; method: string; body: string }[] = [];
const consoleLines: string[] = [];
const reading: Promise<void>[] = [];
/** Answers whose text could not be read (a page that moved on): they must not hide a leak of a role without pay. */
const unread = new Map<string, Who10>();
let nth = 0;
/** Calls of a page that have not ended yet: one that gets its answer just before a reload would stay unread. */
const inFlight = new WeakMap<Page, Set<Request>>();

async function who(k: Who10, browser: Parameters<typeof login>[0]): Promise<Session> {
  const have = s[k];
  if (have) return have;
  const x = await login(browser, seed.people[k]);
  const open = new Set<Request>();
  inFlight.set(x.page, open);
  x.page.on("request", (r) => { if (r.url().includes("/api/")) open.add(r); });
  for (const end of ["requestfinished", "requestfailed"] as const) x.page.on(end as "requestfinished", (r) => { open.delete(r); });
  x.page.on("response", (r: Response) => {
    if (!r.url().includes("/api/")) return;
    const id = `${String(++nth)} ${r.url()}`;
    unread.set(id, k);
    reading.push(r.text().then((body) => { unread.delete(id); seen.push({ who: k, url: r.url(), method: r.request().method(), body }); }).catch(() => undefined));
  });
  x.page.on("console", (m) => { consoleLines.push(m.text()); });
  s[k] = x;
  return x;
}

let loads = 0;
async function go(page: Page, hash: string, testId: string): Promise<void> {
  // One full load, and only after the answers so far are read: a reload in the middle of an answer leaves it unread, and
  // PAY-03 wants to have seen every one. That includes the answers to calls that are still under way here.
  for (let i = 0; i < 60 && (inFlight.get(page)?.size ?? 0) > 0; i++) await page.waitForTimeout(50);
  await Promise.race([Promise.all(reading), new Promise((ok) => setTimeout(ok, 3000))]);
  await page.goto(`/?load=${String(++loads)}#${hash}`); // another query is a full load; another hash alone is not
  await expect(page.getByTestId(testId).first()).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".state--loading")).toHaveCount(0, { timeout: 30_000 });
}

/** A Jalali date (Latin digits, yyyy/mm/dd) `days` from today, as a user types it. */
function jalali(days: number): string {
  const p = new Intl.DateTimeFormat("en-u-ca-persian-nu-latn", { timeZone: "Asia/Tehran", year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date(Date.now() + days * 86_400_000));
  const of = (t: string) => p.find((x) => x.type === t)?.value ?? "";
  return `${of("year")}/${of("month")}/${of("day")}`;
}

const grouped = (digits: string): string => digits.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
/** A figure can be written in several ways: Latin, Persian, with separators. */
function forms(digits: string): string[] {
  const g = grouped(digits);
  const fa = (x: string) => x.replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹".charAt(Number(d))).replace(/,/g, "٬");
  return [digits, g, fa(digits), fa(g)];
}
const markers = (): string[] => [...forms(seed.w.pay_marker), ...forms(seed.w.pay_request_marker), ...seed.w.run_pay_markers.flatMap(forms)];
const holds = (text: string): boolean => markers().some((m) => text.includes(m));

/** Everything a browser could keep or show, except the answer of the view itself. */
async function whereItCouldStay(page: Page): Promise<string> {
  return page.evaluate(async () => {
    const dbs = await indexedDB.databases();
    const c = await caches.keys();
    return JSON.stringify([document.documentElement.outerHTML, document.title, location.href, Object.entries(localStorage), Object.entries(sessionStorage), document.cookie, history.state, dbs, c]);
  });
}

test.beforeAll(() => {
  seed = seedPhase10(RUN);
});

test.afterAll(async () => {
  for (const x of Object.values(s)) await x.ctx.close();
});

test("PRICE-01 (page 34): an estimate made in the UI is COMPLETE with approved inputs; with a missing rate it says why in Persian, without a zero or a total", async ({ browser }) => {
  const { page: p } = await who("cost", browser);
  await go(p, `/pricing/estimates/${seed.w.estimate_id}`, "page-pricing");
  await expect(p.getByTestId("env-banner")).toContainText(SYN_LABEL);
  await expect(p.getByTestId("estimate-completeness")).toContainText("کامل");
  await expect(p.getByTestId("estimate-status")).toContainText("بازبینی");
  // only the five calculated quantities, each with its own figure
  await expect(p.getByTestId("curve-bar")).toHaveCount(5);
  await expect(p.getByTestId("curve-chart")).toContainText("۵۰۰ عدد");
  await expect(p.getByTestId("curve-chart")).not.toContainText("۷۵۰");
  await shots10(p, "pricing-complete", async () => { await expect(p.getByTestId("breakdown-table")).toBeVisible(); });

  // made by the running server: the same basis at another quantity is complete, set-up once per order
  await p.getByTestId("calc-quantity").fill("0");
  await expect(p.getByTestId("calc-submit")).toBeDisabled();
  await p.getByTestId("calc-quantity").fill("۷۵۰");
  const made = p.waitForResponse((r) => r.url().endsWith("/costing/estimates") && r.request().method() === "POST");
  await p.getByTestId("calc-submit").dblclick();
  const answer = await made;
  expect(answer.status()).toBe(201);
  await expect(p.getByTestId("kpi-quantity")).toContainText("۷۵۰");
  await expect(p.getByTestId("estimate-completeness")).toContainText("کامل");
  await expect(p.getByTestId("why-incomplete")).toHaveCount(0);
  await expect(p.getByTestId("kpi-total")).toContainText(/[۰-۹]+ ریال/);
  await expect(p.getByTestId("in-overhead")).toHaveCount(4);
  await expect(p.getByTestId("component-SETUP_MACHINE")).toContainText(/ریال.*یک بار در سفارش/);
  await expect(p.getByTestId("breakdown-table")).not.toContainText(/(^|\s)۰ ریال|قاعده/);
  await expect(p.getByTestId("curve-bar")).toHaveCount(6);
  await expect(p.getByTestId("curve-bar").filter({ hasText: "۷۵۰ عدد" })).toHaveAttribute("data-known", "true");
  // the double click made one estimate
  await expect(p.getByTestId("estimate-row").filter({ has: p.getByRole("cell", { name: "۷۵۰", exact: true }) })).toHaveCount(1);
  const complete = p.url().split("#")[1] ?? "";

  // two days before there was no approved overhead rate: the same basis is incomplete
  await p.getByTestId("calc-quantity").fill("1250");
  await p.getByTestId("calc-asof").fill(jalali(-2));
  await p.getByTestId("calc-submit").click();
  await expect(p.getByTestId("why-incomplete")).toBeVisible();
  await expect(p.getByTestId("estimate-completeness")).toContainText("ناقص");
  await expect(p.getByTestId("kpi-total")).toContainText("ناقص");
  await expect(p.getByTestId("kpi-unit")).toContainText("ناقص");
  await expect(p.getByTestId("missing-input").first()).toBeVisible();
  // the reasons are closed until asked for, and open and close with the keyboard alone (REV-1221)
  const reasons = p.getByTestId("why-incomplete").locator("li");
  await expect(reasons.first()).toBeHidden();
  await p.getByTestId("why-summary").focus();
  await p.keyboard.press("Enter");
  await expect(reasons.first()).toBeVisible();
  await expect(reasons.first()).toContainText(/نرخ ثبت نشده.*سربار/);
  await expect(p.getByTestId("breakdown-table")).not.toContainText(/(^|\s)۰ ریال/);
  await expect(p.getByTestId("why-incomplete")).not.toContainText(/[A-Z]{4,}_[A-Z]/); // no raw server code
  await expect(p.getByTestId("curve-bar")).toHaveCount(7);
  await expect(p.getByTestId("curve-bar").filter({ hasText: "۱٬۲۵۰ عدد: ناقص" })).toHaveAttribute("data-known", "false");
  await expectNoAxeViolations(p);
  await shots10(p, "pricing-incomplete-reasons", async () => { await expect(reasons.first()).toBeVisible(); });
  await p.getByTestId("why-summary").focus();
  await p.keyboard.press("Space");
  await expect(reasons.first()).toBeHidden();
  await shots10(p, "pricing-incomplete", async () => { await expect(p.getByTestId("why-incomplete")).toBeVisible(); });

  // another basis: by name; the lists of BOM and OPC stay closed to this role and are not asked for
  await p.getByTestId("calc-basis").selectOption("other");
  await expect(p.getByTestId("basis-use")).toBeDisabled();
  await p.getByTestId("basis-q").fill(seed.w.bom_no);
  await expect(p.getByTestId("basis-row")).toHaveCount(1);
  await p.getByTestId("basis-row").getByRole("radio").check();
  await p.getByTestId("basis-use").click();
  await expect(p.getByTestId("basis-dialog")).toBeHidden();

  // finance sees the incomplete estimate but cannot review it
  const fin = await who("fin", browser);
  await go(fin.page, p.url().split("#")[1] ?? "", "page-pricing");
  await expect(fin.page.getByTestId("why-incomplete")).toBeVisible();
  await expect(fin.page.getByTestId("estimate-review-disabled")).toBeVisible();
  await expect(fin.page.getByTestId("estimate-review")).toHaveCount(0);
  await go(fin.page, complete, "page-pricing"); // the complete one can be reviewed
  await expect(fin.page.getByTestId("estimate-review")).toBeVisible();
});

test("PRICE-02: finance reviews a complete synthetic estimate (four eyes)", async ({ browser }) => {
  const { page: p, totp } = await who("fin", browser);
  await go(p, "/pricing", "page-pricing");
  // one that Finance reviews: another estimate of this quantity is the owner's (P10-D16), a third is outdated
  const mine = await p.evaluate(async () => {
    const all = (await (await fetch("/api/v1/costing/estimates?page_size=100")).json()) as { items: { id: string; quantity: string; review_by: string; status: string; known_outdated?: boolean }[] };
    return all.items.find((e) => Number(e.quantity) === 2000 && e.review_by === "FINANCE" && e.status === "CALCULATED" && !e.known_outdated)?.id;
  });
  await go(p, `/pricing/estimates/${mine ?? "none"}`, "page-pricing");
  await expect(p.getByTestId("kpi-quantity")).toContainText("۲٬۰۰۰");
  await expect(p.getByTestId("review-by")).toContainText("با مدیر مالی است");
  await p.getByTestId("estimate-review").click();
  await p.getByTestId("estimate-review-dialog-text").fill(`بازبینی ساختگی ${RUN}`);
  await p.getByTestId("estimate-review-dialog-submit").click();
  await answerStepUp(p, totp, 2000);
  await expect(p.getByTestId("estimate-review-dialog")).toBeHidden();
  await expect(p.getByTestId("estimate-status")).toContainText("بازبینی");
});

test("PRICE-03 (REV-1371): a basis picked by name; its BOM is replaced; calculated again on the present one without an id", async ({ browser }) => {
  const { swap } = seed.w;
  const p = (await who("cost", browser)).page;
  const asked: string[] = [];
  const sent: { style_revision_id: string; bom_revision_id: string }[] = [];
  p.on("request", (r) => {
    if (r.url().includes("/api/v1/engineering/")) asked.push(r.url());
    if (r.method() === "POST" && r.url().endsWith("/costing/estimates")) sent.push(JSON.parse(r.postData() ?? "{}") as (typeof sent)[number]);
  });
  await go(p, "/pricing", "page-pricing");
  await p.getByTestId("calc-basis").selectOption("other");
  await expect(p.getByTestId("basis-row").first()).toBeVisible();
  await p.getByTestId("basis-q").fill("نام ناموجود ساختگی");
  await expect(p.getByTestId("basis-status")).toHaveText("موردی پیدا نشد.");
  await p.getByTestId("basis-q").fill(swap.bom_no);
  const row = p.getByTestId("basis-row");
  await expect(row).toHaveCount(1);
  await expect(row).toContainText(swap.opc_no);
  // several words, each in another name or number, and Persian digits (10.3g)
  await p.getByTestId("basis-q").fill(`${swap.opc_no} نوع ${swap.bom_no.replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹".charAt(Number(d)))}`);
  await p.keyboard.press("Enter"); // searches and does not use a row (REV-1416)
  await expect(p.getByTestId("basis-status")).toHaveText("۱ مورد");
  await expect(row).toContainText(swap.bom_no);
  await expect(row).toContainText("استایل ساختگی");
  await row.getByRole("radio").focus();
  await p.keyboard.press("Space");
  await expect(p.getByTestId("basis-use")).toBeEnabled();
  await expectNoAxeViolations(p);
  await shots10(p, "basis-picker", async () => { await expect(row).toBeVisible(); });
  await p.getByTestId("basis-use").click();
  await expect(p.getByTestId("basis-dialog")).toBeHidden();
  await p.getByTestId("calc-quantity").fill("37");
  await p.getByTestId("calc-submit").click();
  await expect(p).toHaveURL(/\/pricing\/estimates\//); // /pricing alone shows the newest one
  await expect(p.getByTestId("kpi-quantity")).toContainText("۳۷");
  await expect(p.getByTestId("estimate-completeness")).toContainText("کامل");
  await expect(p.getByTestId("calc-basis").locator("option:checked")).toContainText(swap.bom_no);
  await expect(p.getByTestId("outdated")).toHaveCount(0);
  await expect(p.getByTestId("estimate-old")).toHaveCount(0);
  const oldAt = p.url().split("#")[1] ?? "";
  const oldId = oldAt.split("/").pop() ?? "";
  const oldNo = /ES-[A-Z0-9-]+/.exec((await p.getByTestId("estimate-row").first().textContent()) ?? "")?.[0] ?? "";
  expect(oldNo).not.toBe("");

  // engineering replaces the BOM
  const next = replaceBom10(swap.style_revision_id);
  await go(p, oldAt, "page-pricing");
  await expect(p.getByTestId("outdated-kinds")).toHaveText("نسخه BOM");
  await expect(p.getByTestId("present-basis")).toContainText(next.bom_no);
  await expect(p.getByTestId("present-basis")).toContainText("نسخه ۲");
  await expect(p.getByTestId("calc-submit")).toHaveText("محاسبه دوباره با مبنای جاری");
  await expectNoAxeViolations(p);
  await shots10(p, "pricing-basis-replaced", async () => { await expect(p.getByTestId("present-basis")).toBeVisible(); });
  // REV-1418: on a phone the mark and the unit cost are in the visible part of the list, without scrolling sideways
  await p.setViewportSize({ width: 390, height: 844 });
  await p.getByTestId("versions-old-note").scrollIntoViewIfNeeded();
  await expect.poll(() => p.getByTestId("estimate-row").first().evaluate((row) => {
    const el = row.querySelector('[data-testid="estimate-old"]');
    const cost = row.children[2]?.firstElementChild;
    const wrap = row.closest(".p3tablewrap");
    if (!el || !cost || !wrap) return "missing";
    const w = wrap.getBoundingClientRect();
    const out = [el, cost].map((x) => x.getBoundingClientRect()).filter((m) => m.width === 0 || m.left < w.left || m.right > w.right || m.top < w.top || m.bottom > w.bottom);
    return out.length === 0 ? "in sight" : JSON.stringify([w, ...out]);
  })).toBe("in sight");
  await p.setViewportSize({ width: 1440, height: 900 });
  await p.getByTestId("calc-submit").dblclick();
  await expect(p).not.toHaveURL(new RegExp(oldId));
  await expect(p.getByTestId("kpi-quantity")).toContainText("۳۷");
  await expect(p.getByTestId("estimate-completeness")).toContainText("کامل");
  await expect(p.getByTestId("outdated")).toHaveCount(0);
  await expect(p.getByTestId("calc-basis").locator("option:checked")).toContainText(next.bom_no);
  expect(sent.map((b) => [b.style_revision_id, b.bom_revision_id])).toEqual([[swap.style_revision_id, swap.bom_revision_id], [swap.style_revision_id, next.id]]);
  expect(asked).toEqual([]);
  const freshAt = p.url().split("#")[1] ?? "";

  // the lists know the old one for certain, without opening it; nothing at the others
  await expect(p.getByTestId("estimate-old")).toHaveCount(1);
  await expect(p.getByTestId("estimate-row").filter({ hasText: oldNo }).getByTestId("estimate-old")).toBeVisible();
  const com = (await who("com", browser)).page;
  await go(com, freshAt, "page-pricing");
  // without costing.margin.read nobody is told who reviews: neither line nor button, and no wrong advice (REV-1512)
  await expect(com.getByTestId("estimate-status")).toContainText("محاسبه‌شده");
  for (const absent of ["review-by", "estimate-review", "estimate-review-disabled", "amounts-show"]) await expect(com.getByTestId(absent), absent).toHaveCount(0);
  await com.getByTestId("quote-new").click();
  const option = (id: string) => com.getByTestId("offer-estimate").locator(`option[value="${id}"]`);
  await expect(option(oldId)).toContainText("(قدیمی)");
  await expect(option(freshAt.split("/").pop() ?? "")).not.toContainText("قدیمی");
  await com.keyboard.press("Escape");
  await expect(com.getByTestId("basis-names")).toHaveCount(0); // the names are for the cost officer only

  // the BOM ends and there is no other: the page says so and offers nothing to calculate on
  replaceBom10(swap.style_revision_id, false);
  await go(p, oldAt, "page-pricing");
  await expect(p.getByTestId("calc-why")).toContainText("این استایل اکنون مبنای تأییدشده‌ای ندارد");
  await expect(p.getByTestId("calc-submit")).toBeDisabled();
  await expectNoAxeViolations(p);
  await shots10(p, "pricing-no-basis", async () => { await expect(p.getByTestId("calc-why")).toBeVisible(); });
});

test("RATE-01: a machine rate proposed by the cost officer and approved by finance with MFA", async ({ browser }) => {
  const cost = await who("cost", browser);
  await go(cost.page, "/pricing/rates", "page-rates");
  await cost.page.getByTestId("rate-card").filter({ hasText: "ماشین" }).first().getByRole("link").first().click();
  await cost.page.getByTestId("rate-propose").click();
  await cost.page.getByTestId("rate-amount").fill("61000");
  await cost.page.getByTestId("rate-from").fill(jalali(30));
  await cost.page.getByTestId("rate-reason").fill(`نرخ ساختگی ${RUN}`);
  await cost.page.getByTestId("rate-submit").click();
  await expect(cost.page.getByTestId("rate-dialog")).toBeHidden();
  const mine = cost.page.getByTestId("rate-row").filter({ hasText: RUN });
  await expect(mine).toContainText("۶۱٬۰۰۰ ریال");
  await expect(mine.getByTestId("rate-decide")).toHaveCount(0);
  const cardHash = cost.page.url().split("#")[1] ?? "";
  await expectNoAxeViolations(cost.page);
  await shots10(cost.page, "rates", async () => { await expect(cost.page.getByTestId("rate-table")).toBeVisible(); });

  const fin = await who("fin", browser);
  await go(fin.page, cardHash, "page-rates");
  await fin.page.getByTestId("rate-row").filter({ hasText: RUN }).getByTestId("rate-decide").click();
  await fin.page.getByTestId("decision-note").fill(`تأیید ساختگی ${RUN}`);
  await fin.page.getByTestId("decision-submit").click();
  await answerStepUp(fin.page, fin.totp);
  await expect(fin.page.getByTestId("decision-dialog")).toBeHidden();
  await expect(fin.page.getByTestId("rate-row").filter({ hasText: RUN }).getByTestId("rate-status")).toContainText("تأیید");
});

test("RATE-02: HR runs, cost proposes from the run, finance approves; hidden rates, refusals, overhead", async ({ browser }) => {
  const g = seed.w.groups;
  const { page: h, totp } = await who("hr", browser);
  await go(h, "/hr/skills", "page-hr-skills");
  await expect(h.getByTestId("run-calendar")).toContainText("همه روزهای همان سال شمسی");
  await expect(h.getByTestId("run-class").locator(`option[value="${g.visible}"]`)).toContainText("کلاس ساختگی"); // P10-D14: chosen by name
  const run = async (cls: string): Promise<void> => {
    await h.getByTestId("run-class").selectOption(cls);
    await h.getByTestId("run-submit").click();
    await answerStepUp(h, totp, 2500);
    await expect(h.getByTestId("run-done").or(h.getByTestId("run-refused"))).toBeVisible();
  };
  await run(g.empty);
  await expect(h.getByTestId("run-refused")).toHaveAttribute("data-reason", "LABOUR_GROUP_EMPTY");
  await run(g.gap);
  await expect(h.getByTestId("run-refused")).toHaveAttribute("data-reason", "LABOUR_CALENDAR_NOT_APPROVED");
  await expect(h.getByTestId("run-first-day")).toContainText("۱ فروردین");
  await expect(h.getByTestId("run-members").locator("li")).toHaveCount(1); // HR may read pay: the server names them
  await expectNoAxeViolations(h);
  await shots10(h, "labour-run-refused", async () => { await expect(h.getByTestId("run-refused")).toBeVisible(); });
  await run(g.pending); // an approved pay change of today is not applied yet: the text says neither pay nor change
  await expect(h.getByTestId("run-refused")).toHaveAttribute("data-reason", "LABOUR_DATA_PENDING");
  await expect(h.getByTestId("run-refused")).toContainText("هنوز کامل پردازش نشده است");
  await expect(h.getByTestId("run-refused")).not.toContainText(/حقوق|حدس/);
  await shots10(h, "labour-run-pending", async () => { await expect(h.getByTestId("run-refused")).toBeVisible(); });
  await run(g.visible);
  await expect(h.getByTestId("run-hidden")).toContainText("دیدنی است");
  await run(g.comparison);
  await expect(h.getByTestId("run-hidden")).toContainText("مقایسه");
  await run(g.small);
  await expect(h.getByTestId("run-hidden")).toContainText("کم‌نفر");
  await shots10(h, "labour-run-done", async () => { await expect(h.getByTestId("run-done")).toBeVisible(); });

  const { page: c } = await who("cost", browser);
  const { page: f, totp: ftotp } = await who("fin", browser);
  let n = 0;
  for (const [cls, why] of [[g.visible, null], [g.comparison, "مقایسه"], [g.small, "کم‌نفر"]] as const) {
    n += 1;
    await go(c, "/pricing/rates", "page-rates");
    await c.getByTestId("card-new").click();
    await c.getByTestId("card-kind").selectOption("LABOUR");
    await c.getByTestId("card-code").fill(`LAB-${RUN.toUpperCase()}-${String(n)}`);
    await c.getByTestId("card-name").fill(`دستمزد ساختگی ${RUN} ${String(n)}`);
    await c.getByTestId("card-class").selectOption(cls); // P10-D14
    if (n === 1) {
      await expectNoAxeViolations(c);
      await shots10(c, "rate-card-group", async () => { await expect(c.getByTestId("card-class")).toBeVisible(); });
    }
    await c.getByTestId("card-submit").click();
    await expect(c.getByTestId("card-dialog")).toBeHidden();
    await expect(c.getByTestId("rate-how")).toContainText("وارد نمی‌شود");
    await c.getByTestId("rate-propose").click();
    await expect(c.getByTestId("rate-amount")).toHaveCount(0);
    await c.getByTestId("rate-run").selectOption({ index: 1 });
    if (why) await expect(c.getByTestId("rate-computed")).toContainText("بدون دیدن مبلغ");
    if (why === "مقایسه") {
      await expectNoAxeViolations(c);
      await shots10(c, "rate-propose-hidden", async () => { await expect(c.getByTestId("rate-computed")).toBeVisible(); });
    }
    await c.getByTestId("rate-reason").fill(`پیشنهاد ساختگی ${RUN}`);
    await c.getByTestId("rate-submit").click();
    await expect(c.getByTestId("rate-dialog")).toBeHidden();
    await expect(c.getByTestId("rate-row")).toHaveCount(1);

    await go(f, c.url().split("#")[1] ?? "", "page-rates");
    const row = f.getByTestId("rate-row");
    await row.getByTestId("rate-decide").click();
    await expect(f.getByTestId("decide-computed")).toContainText("کسی آن را وارد نکرده است");
    if (why) await expect(f.getByTestId("decide-computed")).toContainText("بدون دیدن مبلغ");
    await f.getByTestId("decision-note").fill(`تأیید ساختگی ${RUN}`);
    await f.getByTestId("decision-submit").click();
    await answerStepUp(f, ftotp, 2500);
    await expect(f.getByTestId("decision-dialog")).toBeHidden();
    await expect(row.getByTestId("rate-status")).toContainText("تأیید");
    if (why) {
      await expect(row.getByTestId("rate-hidden")).toContainText(why);
      await expect(row).not.toContainText(/ریال/);
      await expectNoAxeViolations(f);
      await shots10(f, n === 2 ? "rate-hidden-comparison" : "rate-hidden-small", async () => { await expect(row).toBeVisible(); });
    } else await expect(row).toContainText(/[۰-۹]+ ریال/);
  }
  // what Finance got from the server: the reason, no amount, no number of members, no minutes
  await Promise.race([Promise.all(reading), new Promise((ok) => setTimeout(ok, 3000))]);
  const finance = seen.filter((x) => (x.who === "fin" || x.who === "cost") && /\/(revisions|labour-rate-runs)\b/.test(x.url)).map((x) => x.body);
  expect(finance.some((b) => b.includes('"COMPARISON"'))).toBe(true);
  expect(finance.join("")).not.toMatch(/member_count|total_minutes/);
  for (const b of finance.filter((x) => x.includes('"items"'))) for (const it of (JSON.parse(b) as { items: Record<string, unknown>[] }).items) if (it.hidden_reason) expect(it).not.toHaveProperty("amount_rial");

  // the overhead: fixed driver, one card, a normal amount
  await go(c, "/pricing/rates", "page-rates");
  await c.getByTestId("card-new").click();
  await c.getByTestId("card-kind").selectOption("OVERHEAD");
  await expect(c.getByTestId("card-driver")).toContainText("دقیقه کار");
  await c.getByTestId("card-code").fill(`OVH-${RUN.toUpperCase()}`);
  await c.getByTestId("card-name").fill(`سربار ساختگی ${RUN}`);
  await c.getByTestId("card-submit").click();
  await expect(c.getByTestId("card-dialog").getByTestId("action-error")).toContainText("کارت نرخ وجود دارد"); // one overhead card
  await c.keyboard.press("Escape");
  await go(c, `/pricing/rates/${seed.w.overhead_card_id}`, "page-rates");
  await c.getByTestId("rate-propose").click();
  await expect(c.getByTestId("overhead-notice")).toContainText("هزینه ثابت سفارش"); // REV-1302
  await c.getByTestId("rate-amount").fill("1100");
  await c.getByTestId("rate-from").fill(jalali(20));
  await c.getByTestId("rate-reason").fill(`سربار ساختگی ${RUN}`);
  await c.getByTestId("rate-submit").click();
  await expect(c.getByTestId("rate-row").filter({ hasText: RUN })).toContainText("۱٬۱۰۰ ریال");
  await go(f, `/pricing/rates/${seed.w.overhead_card_id}`, "page-rates");
  await f.getByTestId("rate-row").filter({ hasText: RUN }).getByTestId("rate-decide").click();
  await expect(f.getByTestId("decision-dialog").getByTestId("overhead-notice")).toContainText("راه‌اندازی");
  await expectNoAxeViolations(f);
  await shots10(f, "rate-overhead-approve", async () => { await expect(f.getByTestId("overhead-notice")).toBeVisible(); });
  await f.getByTestId("decision-note").fill(`تأیید ساختگی ${RUN}`);
  await f.getByTestId("decision-submit").click();
  await answerStepUp(f, ftotp, 2500);
  await expect(f.getByTestId("decision-dialog")).toBeHidden();

  // the estimate: the overhead has its amount; two days earlier there was no overhead rate
  await go(c, `/pricing/estimates/${seed.w.estimate_id}`, "page-pricing");
  await expect(c.getByTestId("component-OVERHEAD")).toContainText(/[۰-۹]+ ریال/);
  await c.getByTestId("calc-quantity").fill("250");
  await c.getByTestId("calc-asof").fill(jalali(-2));
  await c.getByTestId("calc-submit").click();
  await expect(c.getByTestId("component-OVERHEAD")).toContainText("نرخ سربار ثبت نشده");
  await c.getByTestId("why-summary").click();
  await expect(c.getByTestId("why-RATE_MISSING")).toContainText("سربار");
  await shots10(c, "pricing-overhead-missing", async () => { await expect(c.getByTestId("why-RATE_MISSING")).toBeVisible(); });
  // an estimate with a hidden labour rate: no amount at all for Finance, no reason, and the owner reviews it (P10-D16)
  await go(f, `/pricing/estimates/${seed.w.hidden_estimate_id}`, "page-pricing");
  await expect(f.getByTestId("breakdown-restricted")).toContainText("مبلغ‌های این برآورد برای نقش شما پنهان‌اند");
  await expect(f.getByTestId("kpi-total")).toContainText("دسترسی محدود");
  await expect(f.getByTestId("kpi-total")).toContainText("در این برآورد پنهان است");
  await expect(f.getByTestId("breakdown-table")).not.toContainText(/[۰-۹]+ ریال/);
  await shots10(f, "pricing-hidden-rate", async () => { await expect(f.getByTestId("breakdown-restricted")).toBeVisible(); });
  await expect(f.getByTestId("review-by")).toContainText("با مالک است");
  await expect(f.getByTestId("estimate-review")).toHaveCount(0);
  await expect(f.getByTestId("estimate-review-disabled")).toHaveAttribute("title", "بازبینی این برآورد با مالک است.");
  await expect(f.getByTestId("page-pricing")).not.toContainText(/دستمزد پنهان|محرمانگی|حقوق/);
  await expectNoAxeViolations(f);
  expect(await postReview(f, seed.w.hidden_estimate_id)).toEqual({ status: 403, codes: ["ESTIMATE_REVIEW_BY_OWNER"] }); // past the page
});

/** The review sent without the page: what the server says to this session. */
async function postReview(page: Page, estimateId: string): Promise<{ status: number; codes: string[] }> {
  return page.evaluate(async (id) => {
    const at = `/api/v1/costing/estimates/${id}`;
    const read = await fetch(at);
    await read.text(); // read to the end: PAY-03 checks every answer
    const etag = read.headers.get("ETag") ?? "";
    const csrf = document.cookie.split("; ").find((c) => c.toLowerCase().includes("csrf"))?.split("=")[1] ?? "";
    const r = await fetch(`${at}/review`, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": csrf, "If-Match": etag, "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ note: "synthetic check" }) });
    const body = (await r.json()) as { errors?: { code: string }[] };
    return { status: r.status, codes: (body.errors ?? []).map((x) => x.code) };
  }, estimateId);
}

test("MAT-01: a material price proposed by supply; the supply manager approves it without the material list (MFA)", async ({ browser }) => {
  const sup = await who("sup", browser);
  await go(sup.page, "/pricing/material-prices", "page-prices");
  await sup.page.getByTestId("price-new").click();
  await sup.page.getByTestId("price-material").locator("option").nth(1).waitFor({ state: "attached" }).catch(() => undefined);
  await sup.page.getByTestId("price-material").selectOption(seed.w.material_id);
  await sup.page.getByTestId("price-uom").selectOption(seed.w.uom);
  await sup.page.getByTestId("price-amount").fill("29500");
  await sup.page.getByTestId("price-from").fill(jalali(20));
  await sup.page.getByTestId("price-reason").fill(`قیمت ساختگی ${RUN}`);
  await sup.page.getByTestId("price-submit").click();
  await expect(sup.page.getByTestId("price-dialog")).toBeHidden();
  await expect(sup.page.getByTestId("price-row").filter({ hasText: RUN })).toContainText("۲۹٬۵۰۰ ریال");
  await expectNoAxeViolations(sup.page);
  await shots10(sup.page, "material-prices", async () => { await expect(sup.page.getByTestId("price-table")).toBeVisible(); });

  const supm = await who("supm", browser);
  await go(supm.page, "/pricing", "page-prices"); // the first page of the group this role may read
  const row = supm.page.getByTestId("price-row").filter({ hasText: RUN });
  await expect(row).toContainText(seed.w.material_id.slice(0, 8));
  await row.getByTestId("price-decide").click();
  await supm.page.getByTestId("decision-note").fill(`تأیید ساختگی ${RUN}`);
  await supm.page.getByTestId("decision-submit").click();
  await answerStepUp(supm.page, supm.totp);
  await expect(supm.page.getByTestId("decision-dialog")).toBeHidden();
  await expect(row.getByTestId("price-status")).toContainText("تأیید");
});

test("QUOTE-01: draft by the officer, reviewed and issued by the manager (MFA), read-only, withdrawn", async ({ browser }) => {
  const com = await who("com", browser);
  await go(com.page, "/pricing", "page-pricing");
  await com.page.getByTestId("quote-new").click();
  await com.page.getByTestId("quote-customer").selectOption(seed.w.customer_id);
  await com.page.getByTestId("offer-estimate").selectOption(seed.w.estimate_id);
  await com.page.getByTestId("offer-price").fill("210000");
  await com.page.getByTestId("offer-margin-basis").fill(`مبنای ساختگی ${RUN}`);
  await com.page.getByTestId("quote-create").click();
  await expect(com.page.getByTestId("quote-dialog")).toBeVisible();
  await expect(com.page.getByTestId("quote-status")).toContainText("پیش‌نویس");
  await expect(com.page.getByTestId("quote-margin")).toHaveText("دسترسی محدود"); // no costing.margin.read
  await expect(com.page.getByTestId("quote-review")).toHaveCount(0); // four eyes
  const title = (await com.page.getByTestId("quote-dialog").getByRole("heading").first().textContent()) ?? "";
  const quoteNo = /QT-[A-Z0-9-]+/.exec(title)?.[0] ?? title.replace("پیشنهاد قیمت ", "").trim();
  await com.page.keyboard.press("Escape");

  const cm = await who("cm", browser);
  await go(cm.page, "/pricing", "page-pricing");
  await cm.page.getByTestId("quote-row").filter({ hasText: quoteNo }).getByTestId("quote-open").click();
  await expect(cm.page.getByTestId("quote-margin")).toContainText("ریال");
  await cm.page.getByTestId("quote-review").click();
  await cm.page.getByTestId("quote-action-text").fill(`بازبینی ساختگی ${RUN}`);
  await cm.page.getByTestId("quote-action-submit").click();
  await expect(cm.page.getByTestId("quote-status")).toContainText("بازبینی");
  await cm.page.getByTestId("quote-issue").click();
  await cm.page.getByTestId("issue-valid-until").fill(jalali(40));
  await cm.page.getByTestId("quote-action-text").fill(`صدور ساختگی ${RUN}`);
  await cm.page.getByTestId("quote-action-submit").click();
  await answerStepUp(cm.page, cm.totp);
  await expect(cm.page.getByTestId("quote-status")).toContainText("صادر");
  await expect(cm.page.getByTestId("quote-readonly")).toContainText("ویرایش نمی‌شود");
  await expect(cm.page.getByTestId("quote-revision").locator("input, textarea")).toHaveCount(0);
  await expectNoAxeViolations(cm.page);
  await shots10(cm.page, "quote-issued", async () => { await expect(cm.page.getByTestId("quote-readonly")).toBeVisible(); });
  await cm.page.getByTestId("quote-withdraw").click();
  await cm.page.getByTestId("quote-action-text").fill(`پس‌گرفتن ساختگی ${RUN}`);
  await cm.page.getByTestId("quote-action-submit").click();
  await answerStepUp(cm.page, cm.totp, 1500);
  await expect(cm.page.getByTestId("quote-status")).toContainText("پس‌گرفته");
});

test("CUR-01 (P10-D2): one choice shows toman on page 34 and the rates, only for reading; entry and an issued offer stay in rial", async ({ browser }) => {
  const { page: c } = await who("cost", browser);
  const sent: string[] = [];
  c.on("request", (r) => { sent.push(`${r.method()} ${r.url()} ${r.postData() ?? ""}`); });
  await go(c, `/pricing/estimates/${seed.w.estimate_id}`, "page-pricing");
  const digits = async (): Promise<string> => (/[۰-۹٬٫]+(?= (ریال|تومان))/.exec((await c.getByTestId("kpi-total").textContent()) ?? "")?.[0] ?? "").replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d))).replace(/٬/g, "").replace("٫", ".");
  await expect(c.getByTestId("kpi-total")).toContainText(/[۰-۹]+ ریال/);
  const inRial = await digits();
  await c.getByTestId("calc-currency").selectOption("IRT");
  await expect(c.getByTestId("kpi-total")).toContainText(/[۰-۹]+ تومان/);
  expect(Number(await digits()) * 10).toBeCloseTo(Number(inRial), 3); // the exact text is a unit test
  for (const t of ["kpi-unit", "breakdown-table", "versions-table"]) await expect(c.getByTestId(t)).toContainText("تومان");
  await expect(c.getByTestId("breakdown-table")).not.toContainText("ریال");
  await expectNoAxeViolations(c);
  await shots10(c, "pricing-toman", async () => { await expect(c.getByTestId("kpi-total")).toContainText("تومان"); });
  await go(c, "/pricing/rates", "page-rates"); // go() reloads: the choice is remembered
  await expect(c.getByTestId("rates-currency")).toHaveValue("IRT");
  await expect(c.getByTestId("rate-card").first()).toContainText("تومان /");
  await go(c, `/pricing/rates/${seed.w.overhead_card_id}`, "page-rates");
  await expect(c.getByTestId("rate-row").first()).toContainText(/[۰-۹]+ تومان/);
  await c.getByTestId("rate-propose").click();
  await c.getByTestId("rate-amount").fill("61005");
  await expect(c.getByTestId("rate-dialog")).toContainText("۶۱٬۰۰۵ ریال (۶٬۱۰۰٫۵ تومان)");
  await expectNoAxeViolations(c);
  await shots10(c, "rate-entry-toman", async () => { await expect(c.getByTestId("rate-amount")).toHaveValue("61005"); });
  await c.keyboard.press("Escape");
  await c.getByTestId("rates-currency").selectOption("IRR");
  await expect(c.getByTestId("rate-row").first()).toContainText(/[۰-۹]+ ریال/);
  expect(sent.filter((x) => /IRT|toman|تومان/i.test(x))).toEqual([]);

  const { page: m } = await who("cm", browser); // QUOTE-01 left an offer that was issued and withdrawn
  await go(m, "/pricing", "page-pricing");
  await m.getByTestId("calc-currency").selectOption("IRT");
  const row = m.getByTestId("quote-row").filter({ hasText: "پس‌گرفته" }).first();
  await expect(row).toContainText("قیمت: ۲۱۰٬۰۰۰ ریال");
  await expect(row).not.toContainText("تومان");
  await row.getByTestId("quote-open").click();
  await expect(m.getByTestId("quote-price").first()).toHaveText("۲۱۰٬۰۰۰ ریال");
  await expect(m.getByTestId("quote-readonly").first()).toContainText("همیشه به ریال");
  await m.keyboard.press("Escape");
  await m.getByTestId("calc-currency").selectOption("IRR");
  // REV-1372: he sees totals; for an estimate with a hidden labour rate no reason is given to him
  await go(m, `/pricing/estimates/${seed.w.estimate_id}`, "page-pricing");
  await expect(m.getByTestId("kpi-total")).toContainText(/[۰-۹]+ ریال/);
  await go(m, `/pricing/estimates/${seed.w.hidden_estimate_id}`, "page-pricing");
  await expect(m.getByTestId("kpi-total")).toContainText("در این برآورد نشان داده نمی‌شود");
  await expect(m.getByTestId("page-pricing")).not.toContainText(/دستمزد پنهان|محرمانگی|حقوق/);
  await expectNoAxeViolations(m);
  await shots10(m, "pricing-hidden-commercial-manager", async () => { await expect(m.getByTestId("kpi-total")).toContainText("نشان داده نمی‌شود"); });
});

test("REVIEW-01 (P10-D16): the owner alone on page 34: amounts only after a fresh MFA, then the review; the estimates of Finance stay with Finance", async ({ browser }) => {
  const { page: o, totp } = await who("owner", browser);
  const refused: string[] = [];
  const costing: string[] = [];
  o.on("response", (r) => {
    if (!r.url().includes("/api/v1/costing/")) return;
    costing.push(r.url());
    if (r.status() >= 400) refused.push(`${String(r.status())} ${r.url()}`);
  });
  ageMfa10(seed.people.owner.username);
  await go(o, "/", "page-home");
  await o.locator('nav a[href="#/pricing"]').first().click();
  await expect(o.getByTestId("page-pricing")).toBeVisible();
  await go(o, `/pricing/estimates/${seed.w.hidden_estimate_id}`, "page-pricing");
  // locked: who reviews, no amount, no review, no part of another role, no error
  await expect(o.getByTestId("review-by")).toContainText("با مالک است");
  await expect(o.getByTestId("amounts-show")).toBeVisible();
  await expect(o.getByTestId("kpi-total")).toContainText("دسترسی محدود");
  await expect(o.getByTestId("breakdown-table")).not.toContainText(/[۰-۹]+ ریال/);
  for (const absent of ["estimate-review", "estimate-review-disabled", "quote-new", "quote-new-disabled", "versions-filter", "quote-row"]) await expect(o.getByTestId(absent), absent).toHaveCount(0);
  await expect(o.locator('main a[href="#/pricing/rates"], main a[href="#/pricing/material-prices"]')).toHaveCount(0);
  await expect(o.locator("main").getByRole("alert")).toHaveCount(0);
  await expect(o.getByTestId("page-pricing")).not.toContainText(/دستمزد پنهان|محرمانگی|حقوق/);
  await expectNoAxeViolations(o);
  await shots10(o, "pricing-owner-locked", async () => { await expect(o.getByTestId("amounts-show")).toBeVisible(); });
  // an estimate of Finance is not his to review
  await go(o, `/pricing/estimates/${seed.w.aged.calculated_id}`, "page-pricing");
  await expect(o.getByTestId("review-by")).toContainText("با مدیر مالی است");
  await expect(o.getByTestId("estimate-review")).toHaveCount(0);
  expect(refused).toEqual([]);
  expect(costing.length).toBeGreaterThan(0);
  expect(costing.filter((u) => /quotes|rate-cards|material-prices|labour-rate/.test(u))).toEqual([]);
  expect(await postReview(o, seed.w.aged.calculated_id)).toEqual({ status: 403, codes: ["ESTIMATE_REVIEW_BY_FINANCE"] });
  // a fresh MFA shows the amounts; from here on no picture is taken
  await go(o, `/pricing/estimates/${seed.w.hidden_estimate_id}`, "page-pricing");
  await o.getByTestId("amounts-show").click();
  expect(await answerStepUp(o, totp)).toBe(true);
  await expect(o.getByTestId("kpi-total")).toContainText(/[۰-۹]+ ریال/);
  await expect(o.getByTestId("breakdown-table")).toContainText(/[۰-۹]+ ریال/);
  // a hidden tab takes them away; asked for again without a new code (REV-1499)
  await o.evaluate(() => {
    for (const v of ["hidden", "visible"]) {
      Object.defineProperty(document, "visibilityState", { configurable: true, value: v });
      document.dispatchEvent(new Event("visibilitychange"));
    }
  });
  await expect(o.getByTestId("kpi-total")).toContainText("دسترسی محدود");
  await expect(o.getByTestId("estimate-review")).toHaveCount(0);
  await o.getByTestId("amounts-show").click();
  await expect(o.getByTestId("kpi-total")).toContainText(/[۰-۹]+ ریال/);
  await expect(o.getByTestId("step-up-dialog")).toHaveCount(0);
  await o.getByTestId("estimate-review").click();
  await expect(o.getByTestId("review-total")).toContainText(/[۰-۹]+ ریال/);
  await expectNoAxeViolations(o);
  await o.getByTestId("estimate-review-dialog-text").fill(`بازبینی ساختگی ${RUN}`);
  // the server wants a fresh MFA for the review itself: 401, the code, the same request with the same key (10.3k)
  const keys: string[] = [];
  o.on("request", (r) => { if (r.url().endsWith("/review")) keys.push(r.headers()["idempotency-key"] ?? ""); });
  ageMfa10(seed.people.owner.username);
  await o.getByTestId("estimate-review-dialog-submit").click();
  expect(await answerStepUp(o, totp)).toBe(true);
  await expect(o.getByTestId("estimate-review-dialog")).toBeHidden();
  await expect(o.getByTestId("estimate-status")).toContainText("بازبینی‌شده");
  await expect(o.getByTestId("review-by")).toHaveCount(0);
  expect(keys).toHaveLength(2);
  expect(keys[0]).not.toBe("");
  expect(keys[1]).toBe(keys[0]);
  await go(o, "/", "page-home");
});

test("QUOTE-02 (P10-D13): a replaced price makes an estimate outdated; the offer is refused at issue and works on a fresh estimate", async ({ browser }) => {
  const { aged } = seed.w;
  const at = `/pricing/estimates/${aged.reviewed_id}`;
  const cost = (await who("cost", browser)).page;
  await go(cost, at, "page-pricing");
  await expect(cost.getByTestId("estimate-status")).toContainText("بازبینی");
  await expect(cost.getByTestId("outdated")).toHaveCount(0); // the same price is still in force

  // an offer on it, drafted and reviewed
  const com = (await who("com", browser)).page;
  await go(com, "/pricing", "page-pricing");
  await com.getByTestId("quote-new").click();
  await com.getByTestId("quote-customer").selectOption(seed.w.customer_id);
  await com.getByTestId("offer-estimate").selectOption(aged.reviewed_id);
  await com.getByTestId("offer-price").fill("220000");
  await com.getByTestId("offer-margin-basis").fill(`مبنای ساختگی ${RUN}`);
  await expect(com.getByTestId("offer-outdated")).toHaveCount(0);
  await com.getByTestId("quote-create").click();
  await expect(com.getByTestId("quote-status")).toContainText("پیش‌نویس");
  const quoteNo = /QT-[A-Z0-9-]+/.exec((await com.getByTestId("quote-dialog").getByRole("heading").first().textContent()) ?? "")?.[0] ?? "";
  expect(quoteNo).not.toBe("");
  const cm = await who("cm", browser);
  const m = cm.page;
  await go(m, "/pricing", "page-pricing");
  await m.getByTestId("quote-row").filter({ hasText: quoteNo }).getByTestId("quote-open").click();
  await m.getByTestId("quote-review").click();
  await expect(m.getByTestId("offer-outdated")).toHaveCount(0);
  await m.getByTestId("quote-action-text").fill(`بازبینی ساختگی ${RUN}`);
  await m.getByTestId("quote-action-submit").click();
  await expect(m.getByTestId("quote-status")).toContainText("بازبینی");
  await m.getByTestId("quote-issue").click(); // the form is open before the price changes: no warning in it
  await m.getByTestId("issue-valid-until").fill(jalali(40));
  await m.getByTestId("quote-action-text").fill(`صدور ساختگی ${RUN}`);
  await expect(m.getByTestId("offer-outdated")).toHaveCount(0);

  // supply replaces the price from today
  const sup = (await who("sup", browser)).page;
  await go(sup, "/pricing/material-prices", "page-prices");
  await sup.getByTestId("price-new").click();
  await sup.getByTestId("price-material").selectOption(aged.material_id);
  await sup.getByTestId("price-uom").selectOption(aged.uom);
  await sup.getByTestId("price-basis").selectOption("AGREED_STANDARD");
  await sup.getByTestId("price-amount").fill("30500");
  await sup.getByTestId("price-from").fill(jalali(0));
  await sup.getByTestId("price-reason").fill(`جایگزین ساختگی ${RUN}`);
  await sup.getByTestId("price-submit").click();
  await expect(sup.getByTestId("price-dialog")).toBeHidden();
  const supm = await who("supm", browser);
  await go(supm.page, "/pricing/material-prices", "page-prices");
  const row = supm.page.getByTestId("price-row").filter({ hasText: `جایگزین ساختگی ${RUN}` });
  await row.getByTestId("price-decide").click();
  await supm.page.getByTestId("decision-note").fill(`تأیید ساختگی ${RUN}`);
  await supm.page.getByTestId("decision-submit").click();
  await answerStepUp(supm.page, supm.totp, 2500);
  await expect(supm.page.getByTestId("decision-dialog")).toBeHidden();

  // refused at issue, with what has changed; the form now warns as well
  await m.getByTestId("quote-action-submit").click();
  await answerStepUp(m, cm.totp, 2500);
  const refusal = m.getByTestId("quote-issue-form").getByTestId("action-error");
  await expect(refusal).toContainText("قیمت مواد: پس از محاسبه برآورد عوض شده");
  await expect(refusal).not.toContainText(/نرخ|outdated:|ESTIMATE_OUTDATED/);
  await expect(m.getByTestId("action-next")).toContainText("برآورد تازه‌ای محاسبه و بازبینی شود");
  await expect(m.getByTestId("offer-outdated")).toContainText("قیمت مواد");
  await expectNoAxeViolations(m);
  await shots10(m, "quote-outdated-refused", async () => { await expect(refusal).toBeVisible(); });
  await m.keyboard.press("Escape");

  // a new draft on it is warned about before it is sent
  await go(com, "/pricing", "page-pricing");
  await com.getByTestId("quote-new").click();
  await com.getByTestId("offer-estimate").selectOption(aged.calculated_id);
  await expect(com.getByTestId("offer-outdated")).toContainText("قیمت مواد");
  await com.keyboard.press("Escape");

  // Finance cannot review the other estimate of that basis and reads why
  const fin = await who("fin", browser);
  await go(fin.page, `/pricing/estimates/${aged.calculated_id}`, "page-pricing");
  await expect(fin.page.getByTestId("outdated-kinds")).toHaveText("قیمت مواد");
  await expect(fin.page.getByTestId("calc-why")).toContainText("کارشناس بهای تمام‌شده");
  await expect(fin.page.getByTestId("calc-submit")).toBeDisabled();
  await expect(fin.page.getByTestId("estimate-review-disabled")).toBeDisabled();
  await expect(fin.page.getByTestId("estimate-review-disabled")).toHaveAttribute("title", /قدیمی/);
  await shots10(fin.page, "pricing-outdated-finance", async () => { await expect(fin.page.getByTestId("outdated")).toBeVisible(); });

  // the cost officer calculates again: same basis and quantity, one request for a double click
  await go(cost, at, "page-pricing");
  await expect(cost.getByTestId("outdated-kinds")).toHaveText("قیمت مواد");
  await expect(cost.getByTestId("kpi-prices")).toContainText("قدیمی");
  await expectNoAxeViolations(cost);
  await shots10(cost, "pricing-outdated", async () => { await expect(cost.getByTestId("outdated")).toBeVisible(); });
  const sent: string[] = [];
  cost.on("request", (r) => { if (r.method() === "POST" && r.url().endsWith("/costing/estimates")) sent.push(r.postData() ?? ""); });
  await expect(cost.getByTestId("calc-submit")).toHaveText("محاسبه دوباره با همین مبنا و تعداد");
  await cost.getByTestId("calc-submit").dblclick();
  await expect(cost).not.toHaveURL(new RegExp(aged.reviewed_id));
  await expect(cost.getByTestId("estimate-status")).toContainText("محاسبه‌شده");
  await expect(cost.getByTestId("kpi-quantity")).toContainText("۳۰۰");
  await expect(cost.getByTestId("estimate-completeness")).toContainText("کامل");
  await expect(cost.getByTestId("outdated")).toHaveCount(0);
  expect(sent).toHaveLength(1);
  const freshAt = cost.url().split("#")[1] ?? "";
  const fresh = freshAt.split("/").pop() ?? "";

  // reviewed by Finance, a new revision of the offer on it, reviewed and issued
  await go(fin.page, freshAt, "page-pricing");
  await fin.page.getByTestId("estimate-review").click();
  await fin.page.getByTestId("estimate-review-dialog-text").fill(`بازبینی ساختگی ${RUN}`);
  await fin.page.getByTestId("estimate-review-dialog-submit").click();
  await answerStepUp(fin.page, fin.totp, 2500);
  await expect(fin.page.getByTestId("estimate-status")).toContainText("بازبینی");
  await go(com, "/pricing", "page-pricing");
  await com.getByTestId("quote-row").filter({ hasText: quoteNo }).getByTestId("quote-open").first().click();
  await com.getByTestId("quote-revise").click();
  await expect(com.getByTestId("offer-outdated")).toContainText("قیمت مواد"); // the estimate of the last revision
  await com.getByTestId("offer-estimate").selectOption(fresh);
  await expect(com.getByTestId("offer-outdated")).toHaveCount(0);
  await com.getByTestId("offer-price").fill("225000");
  await com.getByTestId("offer-margin-basis").fill(`مبنای تازه ساختگی ${RUN}`);
  await com.getByTestId("quote-revise-submit").click();
  await expect(com.getByTestId("quote-revision")).toHaveCount(2);
  await go(m, "/pricing", "page-pricing");
  await m.getByTestId("quote-row").filter({ hasText: quoteNo }).getByTestId("quote-open").first().click();
  const newest = m.getByTestId("quote-revision").first();
  await newest.getByTestId("quote-review").click();
  await m.getByTestId("quote-action-text").fill(`بازبینی ساختگی ${RUN}`);
  await m.getByTestId("quote-action-submit").click();
  await newest.getByTestId("quote-issue").click();
  await expect(m.getByTestId("offer-outdated")).toHaveCount(0);
  await m.getByTestId("issue-valid-until").fill(jalali(40));
  await m.getByTestId("quote-action-text").fill(`صدور ساختگی ${RUN}`);
  await m.getByTestId("quote-action-submit").click();
  await answerStepUp(m, cm.totp, 2500);
  await expect(newest.getByTestId("quote-status")).toContainText("صادر");

  // 10.3r: on the same figures the valid offer is renewed once; the next longer validity is refused with the way out
  const prolong = async (day: number): Promise<void> => {
    await go(com, "/pricing", "page-pricing");
    await com.getByTestId("quote-row").filter({ hasText: quoteNo }).getByTestId("quote-open").first().click();
    await com.getByTestId("quote-revise").click();
    await com.getByTestId("offer-estimate").selectOption(fresh);
    await com.getByTestId("offer-price").fill("225000");
    await com.getByTestId("offer-margin-basis").fill(`تمدید ساختگی ${RUN}`);
    await com.getByTestId("offer-valid-until").fill(jalali(day));
    await com.getByTestId("quote-revise-submit").click();
  };
  await prolong(50);
  await expect(com.getByTestId("quote-revision")).toHaveCount(3);
  await go(m, "/pricing", "page-pricing");
  await m.getByTestId("quote-row").filter({ hasText: quoteNo }).getByTestId("quote-open").first().click();
  await newest.getByTestId("quote-review").click();
  await m.getByTestId("quote-action-text").fill(`بازبینی ساختگی ${RUN}`);
  await m.getByTestId("quote-action-submit").click();
  await newest.getByTestId("quote-issue").click();
  await m.getByTestId("quote-action-text").fill(`صدور ساختگی ${RUN}`);
  await m.getByTestId("quote-action-submit").click();
  await answerStepUp(m, cm.totp, 2500);
  await expect(newest.getByTestId("quote-status")).toContainText("صادر");
  await prolong(60);
  await expect(com.getByTestId("action-error")).toContainText("بدون برآورد تازه فقط یک بار");
  await expect(com.getByTestId("action-next")).toContainText("برآورد تازه‌ای محاسبه و بازبینی شود");
  await expectNoAxeViolations(com);
  await shots10(com, "quote-renewal-used", async () => { await expect(com.getByTestId("action-next")).toBeVisible(); });
});

test("TIME-02 (DEC-011, item 6): the line with the time of a style group says so beside «زمان تخمینی», also on a phone", async ({ browser }) => {
  const { page: p } = await who("cost", browser);
  await go(p, `/pricing/estimates/${seed.w.group_time_id}`, "page-pricing");
  const lines = p.getByTestId("line-details");
  await lines.locator("summary").click();
  const row = lines.locator("tbody tr").filter({ has: p.getByTestId("group-time-chip") });
  await expect(row).toHaveCount(1);
  await expect(row.getByTestId("group-time-chip")).toContainText("زمان استاندارد گروه");
  await expect(row.getByTestId("time-chip")).toContainText("زمان تخمینی");
  await expect(lines.getByTestId("group-time-why")).toBeVisible();
  await expectNoAxeViolations(p);
  await shots10(p, "pricing-group-time", async () => { await row.getByTestId("group-time-chip").scrollIntoViewIfNeeded(); await expect(row.getByTestId("group-time-chip")).toBeInViewport({ ratio: 1 }); });
});

test("SKILL-01 (page 38): the level scale is refused with its decision; certificate and training", async ({ browser }) => {
  const { page: p } = await who("hr", browser);
  await go(p, "/hr/skills", "page-hr-skills");
  // P10-D14: names instead of ids, from the reads of this role
  await expect(p.getByTestId("members-closed")).toHaveCount(0);
  await expect(p.getByTestId("kpi-active")).not.toContainText("—");
  await expect(p.getByTestId("skill-row").filter({ hasText: seed.w.member_label })).toContainText("کلاس ساختگی");
  await expect(p.getByTestId("cert-row").first()).toContainText(seed.w.member_label);
  await p.getByTestId("skill-new").click();
  await expect(p.getByTestId("skill-gate")).toContainText("P10-D6");
  await p.getByTestId("skill-known").selectOption(seed.w.skill_validity_id);
  await expect(p.getByTestId("skill-id")).toHaveValue(seed.w.skill_validity_id);
  await p.getByTestId("skill-level").selectOption("3");
  await p.getByTestId("skill-submit").click();
  await expect(p.getByTestId("skill-dialog").getByTestId("rule-blocked")).toBeVisible();
  await p.keyboard.press("Escape");

  await p.getByTestId("member-select").selectOption(seed.w.member_id);
  await p.getByTestId("cert-new").click();
  await expect(p.getByTestId("cert-member")).toHaveValue(seed.w.member_id);
  await expect(p.getByTestId("cert-class").locator("option", { hasText: "کلاس ساختگی" }).first()).toBeAttached();
  await expectNoAxeViolations(p);
  await shots10(p, "cert-names", async () => { await expect(p.getByTestId("cert-class")).toBeVisible(); });
  await p.getByTestId("cert-class-swap").click(); // the names of machine groups are not open to this role
  await expect(p.getByTestId("cert-class-fallback")).toContainText("engineering.opc.read");
  await p.getByTestId("cert-class-id").fill(seed.w.machine_class_id);
  await p.getByTestId("cert-title").fill(`گواهی آزمایشی ${RUN}`);
  await p.getByTestId("cert-on").fill(jalali(-10));
  await p.getByTestId("cert-until").fill(jalali(100));
  await p.getByTestId("cert-submit").click();
  await expect(p.getByTestId("cert-dialog")).toBeHidden();
  await expect(p.getByTestId("cert-row").filter({ hasText: RUN }).getByTestId("cert-status")).toContainText("معتبر");
  await expect(p.getByTestId("cert-row").filter({ hasText: "گذشته" }).getByTestId("cert-status")).toContainText("منقضی");

  await p.getByTestId("training-new").click();
  await p.getByTestId("training-title").fill(`آموزش آزمایشی ${RUN}`);
  await p.getByTestId("training-submit").click();
  await expect(p.getByTestId("training-dialog")).toBeHidden();
  const row = p.getByTestId("training-row").filter({ hasText: RUN });
  await row.getByTestId("training-complete").click();
  await p.getByTestId("training-result-select").selectOption("PASSED");
  await p.getByTestId("training-complete-submit").click();
  await expect(row.getByTestId("training-result")).toContainText("گذرانده");
  await expectNoAxeViolations(p);
  await shots10(p, "hr-skills", async () => { await expect(p.getByTestId("skills-table")).toBeVisible(); });
});

test("PAY-01: one logged view with purpose and fresh MFA; the value leaves on hide, route change, hidden page, time and logout", async ({ browser }) => {
  const { page: p, totp } = await who("hr", browser);
  const views: string[] = [];
  p.on("request", (r) => { if (r.url().includes("/pay/view")) views.push(r.url()); });
  await go(p, "/hr/skills", "page-hr-skills");
  await p.getByTestId("member-select").selectOption(seed.w.member_id);
  expect(views).toEqual([]); // choosing a person asks for nothing
  const value = p.getByTestId("pay-value").first();
  const view = async (): Promise<void> => {
    if (await p.getByTestId("pay-open").isVisible()) await p.getByTestId("pay-open").click();
    await p.getByTestId("pay-purpose").fill(`هدف ساختگی ${RUN}`);
    await p.getByTestId("pay-show").click();
    await answerStepUp(p, totp, 2500);
    await expect(value).toBeVisible();
  };
  await p.getByTestId("pay-open").click();
  await expect(p.getByTestId("pay-ask")).toContainText("ثبت می‌شود");
  await expect(p.getByTestId("pay-show")).toBeDisabled(); // no purpose, no view
  await expectNoAxeViolations(p);

  await view();
  expect(views).toHaveLength(1);
  await expect(value).toContainText("۹۱۸٬۲۷۳٬۶۴۵");
  await expect(value).toContainText("ریال");
  // no screenshot is taken while a pay value is on the screen, even an invented one
  const kept = await p.evaluate(() => JSON.stringify([document.title, location.href, Object.entries(localStorage), Object.entries(sessionStorage), document.cookie, history.state]));
  expect(holds(kept)).toBe(false);
  await p.getByTestId("pay-hide").click();
  await expect(p.getByTestId("pay-hidden")).toBeVisible();
  expect(holds(await whereItCouldStay(p))).toBe(false);

  await view();
  await p.evaluate(() => { location.hash = "#/hr/performance"; });
  await expect(p.getByTestId("page-performance")).toBeVisible();
  expect(holds(await whereItCouldStay(p))).toBe(false);
  await p.goBack();
  await expect(p.getByTestId("page-hr-skills")).toBeVisible();
  await expect(value).toHaveCount(0);
  expect(holds(await whereItCouldStay(p))).toBe(false);

  await p.getByTestId("member-select").selectOption(seed.w.member_id);
  await view();
  await p.evaluate(() => { // the page is hidden (another tab, a locked screen)
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "hidden" });
    document.dispatchEvent(new Event("visibilitychange"));
    Reflect.deleteProperty(document, "visibilityState");
  });
  await expect(value).toHaveCount(0);
  await expect(p.getByTestId("pay-hidden")).toContainText("ترک یا قفل");

  // another window in front: masked, and back again without a second logged view
  await view();
  const before = views.length;
  await p.evaluate(() => { window.dispatchEvent(new Event("blur")); });
  await expect(value).toHaveCount(0);
  expect(holds(await whereItCouldStay(p))).toBe(false);
  await p.evaluate(() => { window.dispatchEvent(new Event("focus")); });
  await expect(value).toBeVisible();
  expect(views).toHaveLength(before);
  await expect(value).toHaveCount(0, { timeout: 40_000 }); // by itself, after the short time
  await expect(p.getByTestId("pay-hidden")).toContainText("ثانیه");

  // a person without a pay record: a clear text, not a zero
  await p.getByTestId("member-select").selectOption("typed");
  await p.getByTestId("member-id").fill(seed.w.bare_member_id);
  if (await p.getByTestId("pay-open").isVisible()) await p.getByTestId("pay-open").click();
  await p.getByTestId("pay-purpose").fill(`هدف ساختگی ${RUN}`);
  await p.getByTestId("pay-show").click();
  await answerStepUp(p, totp, 2500);
  await expect(p.getByTestId("pay-values")).toContainText("ثبت نشده است");
  await p.getByTestId("pay-hide").click();

  await p.getByTestId("member-select").selectOption(seed.w.member_id);
  await view();
  await p.locator('[aria-controls="user-menu"]').click();
  await p.getByTestId("logout").click();
  await expect(p.getByTestId("page-hr-skills")).toHaveCount(0);
  expect(holds(await whereItCouldStay(p))).toBe(false);
  await p.goBack().catch(() => null);
  expect(holds(await whereItCouldStay(p))).toBe(false);
  await s.hr?.ctx.close();
  delete s.hr;
});

/** The row is in view and names its person in whole words: the name column is not squeezed at a small width. */
async function readableRow(row: Locator): Promise<void> {
  await row.evaluate((e) => { e.scrollIntoView({ block: "nearest" }); });
  await expect(row).toBeVisible();
  const size = await row.getByTestId("pay-person").evaluate((e) => ({ w: e.getBoundingClientRect().width, row: e.closest("tr")?.getBoundingClientRect().height ?? 999 }));
  expect(size.w).toBeGreaterThanOrEqual(100);
  expect(size.row).toBeLessThanOrEqual(130);
}
/** The frame of the page moves for a moment after a change of width (shell.css); measured is only what no longer does (REV-1581). */
async function standsStill(row: Locator): Promise<void> {
  const places = () => row.evaluate((e) => JSON.stringify([e, ...e.querySelectorAll("button, [data-testid=pay-person]")].map((x) => { const r = x.getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; })));
  let [last, same] = ["", 0];
  await expect.poll(async () => { const now = await places(); same = now === last ? same + 1 : 0; last = now; return same; }, { intervals: [100] }).toBeGreaterThanOrEqual(3);
}
/** REV-1269: on a phone one whole request and its buttons are in the panel without scrolling it sideways. */
async function wholeRowAt390(page: Page, row: Locator): Promise<void> {
  const before = page.viewportSize();
  await page.setViewportSize({ width: 390, height: 844 });
  await row.evaluate((e) => { e.scrollIntoView({ block: "nearest", inline: "nearest" }); });
  await standsStill(row);
  const seenPart = await row.evaluate((e) => {
    const wrap = e.closest(".p3tablewrap");
    if (!wrap) return null;
    wrap.scrollLeft = 0;
    const w = wrap.getBoundingClientRect();
    const head = wrap.querySelector("thead")?.getBoundingClientRect().height ?? 0;
    const inside = [...e.querySelectorAll("button")].every((b) => { const r = b.getBoundingClientRect(); return r.left >= w.left - 1 && r.right <= w.right + 1; });
    // px of the name under the fixed column
    const covered = (e.querySelector(".cell-actions")?.getBoundingClientRect().right ?? 9999) - (e.querySelector("[data-testid=pay-person]")?.getBoundingClientRect().left ?? 0);
    return { room: wrap.clientHeight - head, row: e.getBoundingClientRect().height, inside, covered };
  });
  expect(seenPart?.inside).toBe(true);
  expect(seenPart?.covered).toBeLessThanOrEqual(1);
  expect(seenPart?.row ?? 999).toBeLessThanOrEqual(seenPart?.room ?? 0);
  if (before) await page.setViewportSize(before);
}

/** REV-1580: what hangs is said in the part of the row that a phone shows without scrolling sideways. */
async function markInSightAt390(page: Page, row: Locator, text: RegExp): Promise<void> {
  const before = page.viewportSize();
  await page.setViewportSize({ width: 390, height: 844 });
  const mark = row.getByTestId("pay-phone-mark");
  await expect(mark).toHaveText(text);
  await mark.scrollIntoViewIfNeeded();
  await standsStill(row);
  await expect(mark).toBeInViewport({ ratio: 1 });
  const covered = await mark.evaluate((e) => (e.closest("tr")?.querySelector(".cell-actions")?.getBoundingClientRect().right ?? 9999) - e.getBoundingClientRect().left);
  expect(covered).toBeLessThanOrEqual(1);
  if (before) await page.setViewportSize(before);
}

test("PAY-02: a pay change request without a value in any list; production manager, HR manager and owner decide one stage each", async ({ browser }) => {
  const { page: p, totp } = await who("hr", browser);
  await go(p, "/hr/skills", "page-hr-skills");
  await expect(p.getByTestId("pay-requests-idle")).toBeVisible(); // nothing is loaded by itself
  await p.getByTestId("pay-new").click();
  await p.getByTestId("pay-new-member").selectOption(seed.w.member_id);
  await expect(p.getByTestId("pay-new-dialog")).toContainText("هزینه کامل کارفرما برای یک سال کامل شمسی (ریال)");
  await p.getByTestId("pay-new-value").fill(seed.w.pay_request_marker);
  await p.getByTestId("pay-new-from").fill(jalali(60));
  await p.getByTestId("pay-new-reason").fill(`علت ساختگی ${RUN}`);
  await expectNoAxeViolations(p);
  await p.getByTestId("pay-new-submit").click();
  await answerStepUp(p, totp, 2500);
  await expect(p.getByTestId("pay-new-dialog")).toBeHidden();
  await answerStepUp(p, totp, 2500);
  const draft = p.locator('[data-testid="pay-request-row"][data-stage="DRAFT"]').first();
  await expect(draft).toBeVisible();
  expect(holds(await whereItCouldStay(p))).toBe(false);
  await shots10(p, "pay-requests", async () => { await expect(draft).toBeVisible(); });
  const no = ((await draft.locator("td").first().textContent()) ?? "").trim();
  expect(no).not.toBe("");
  await draft.getByTestId("pay-request-submit").click();
  await p.getByTestId("pay-move-submit").click();
  await answerStepUp(p, totp, 1500);
  await expect(p.getByTestId("pay-move-dialog")).toBeHidden();
  await expect(p.locator('[data-testid="pay-request-row"][data-stage="PERFORMANCE_REVIEW"]').filter({ hasText: no })).toBeVisible();

  // stage 1: two people with the role; both have the list open, the first one decides
  const list = async (k: Who10): Promise<Session> => {
    const x = await who(k, browser);
    await go(x.page, "/hr/skills", "page-hr-skills");
    await x.page.getByTestId("pay-list-load").click();
    await answerStepUp(x.page, x.totp, 2500);
    await expect(x.page.getByTestId("pay-request-row").first()).toBeVisible();
    return x;
  };
  const rowOf = (x: Session, number: string) => x.page.getByTestId("pay-request-row").filter({ hasText: number });
  const view = async (x: Session, number: string): Promise<void> => {
    await rowOf(x, number).getByTestId("pay-request-view").click();
    await expect(x.page.getByTestId("pay-request-dialog").getByTestId("pay-person")).toContainText(seed.w.member_label);
    await x.page.getByTestId("pay-request-purpose").fill(`هدف ساختگی ${RUN}`);
    await x.page.getByTestId("pay-request-show").click();
    await answerStepUp(x.page, x.totp, 2500);
  };
  // whom it is about stands in the row and in the dialog: nobody decides on an id alone (REV-1261, REV-1262)
  const decide = async (x: Session, number: string, person: string): Promise<void> => {
    await expect(rowOf(x, number)).toContainText(person);
    await rowOf(x, number).getByTestId("pay-request-decide").click();
    await expect(x.page.getByTestId("decide-person")).toContainText(person);
    await expect(x.page.getByTestId("decide-no-name")).toHaveCount(0);
    await x.page.getByTestId("decision-note").fill(`تأیید ساختگی ${RUN}`);
    await x.page.getByTestId("decision-submit").click();
    await answerStepUp(x.page, x.totp, 2500);
  };
  const pm = await list("pm");
  const pm2 = await list("pm2");
  await expect(pm.page.locator('nav a[href="#/hr/skills"]').first()).toBeAttached();
  await expect(pm.page.getByTestId("pay-restricted")).toHaveText("دسترسی محدود");
  await expect(pm.page.getByTestId("skills-restricted")).toBeVisible();
  await expect(pm.page.getByTestId("labour-run")).toHaveCount(0);
  for (const stage of await pm.page.getByTestId("pay-request-row").evaluateAll((all) => all.map((x) => x.getAttribute("data-stage")))) expect(stage).toBe("PERFORMANCE_REVIEW");
  await expect(rowOf(pm, seed.w.hr_stage_request_no)).toHaveCount(0);
  await expectNoAxeViolations(pm.page);
  await wholeRowAt390(pm.page, rowOf(pm, no));
  await shots10(pm.page, "pay-production-manager", () => readableRow(rowOf(pm, no)));
  // one about himself does not exist for him; another holder of the role sees it (REV-1243)
  await expect(rowOf(pm, seed.own.pm.no)).toHaveCount(0);
  await expect(rowOf(pm2, seed.own.pm.no)).toBeVisible();
  await view(pm, no);
  await expect(pm.page.getByTestId("pay-request-value")).toBeVisible();
  await pm.page.keyboard.press("Escape");
  expect(holds(await whereItCouldStay(pm.page))).toBe(false);
  // P10-D12: the person has left: approving is refused with a plain text; after his return the same form works (a new key)
  setActive10(seed.w.member_id, false);
  await list("pm");
  await rowOf(pm, no).getByTestId("pay-request-decide").click();
  await expect(pm.page.getByTestId("decide-inactive")).toContainText("رد درخواست ممکن است");
  await pm.page.getByTestId("decision-note").fill(`تأیید ساختگی ${RUN}`);
  await pm.page.getByTestId("decision-submit").click();
  await answerStepUp(pm.page, pm.totp, 2500);
  await expect(pm.page.getByTestId("action-error")).toContainText("دیگر فعال نیست");
  await expect(pm.page.getByTestId("action-next")).toContainText("رد درخواست");
  await expectNoAxeViolations(pm.page);
  await shots10(pm.page, "pay-inactive-refused", async () => { await expect(pm.page.getByTestId("action-next")).toBeVisible(); });
  setActive10(seed.w.member_id, true);
  await pm.page.getByTestId("decision-submit").click();
  await expect(pm.page.getByTestId("pay-decision-dialog")).toBeHidden();
  await expect(rowOf(pm, no)).toHaveCount(0); // not his stage any more
  await decide(pm2, no, seed.w.member_label); // his list is older than the decision
  await expect(pm2.page.getByTestId("pay-decision-dialog").getByTestId("action-next")).toContainText("دیگر در مرحله شما نیست");
  await pm2.page.keyboard.press("Escape");
  await expect(rowOf(pm2, no)).toHaveCount(0); // the list was read again
  const codes = await pm.page.evaluate(async ({ member, requests }) => {
    const csrf = document.cookie.split("; ").find((c) => c.toLowerCase().includes("csrf"))?.split("=")[1] ?? "";
    const call = async (path: string) => {
      const r = await fetch(`/api/v1${path}`, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": csrf }, body: JSON.stringify({ purpose: "synthetic check" }) });
      await r.text();
      return r.status;
    };
    const all = [await call(`/hr/members/${member}/pay/view`)];
    for (const r of requests) all.push(await call(`/hr/pay-change-requests/${r}/view`));
    return all;
  }, { member: seed.w.member_id, requests: [seed.w.hr_stage_request_id, seed.own.pm.id] });
  expect(codes).toEqual([403, 404, 404]); // no pay record of anybody, no request of another stage or about himself

  // stage 2
  const hrm = await who("hrm", browser);
  await go(hrm.page, "/hr/skills", "page-hr-skills");
  await hrm.page.getByTestId("pay-list-load").click();
  await answerStepUp(hrm.page, hrm.totp);
  const row = hrm.page.getByTestId("pay-request-row").filter({ hasText: seed.w.hr_stage_request_no });
  await expect(row).toContainText(seed.w.hr_stage_person); // the HR manager may not read the workforce list
  await row.getByTestId("pay-request-view").click();
  await expect(hrm.page.getByTestId("pay-request-dialog").getByTestId("pay-person")).toContainText(seed.w.hr_stage_person);
  await hrm.page.getByTestId("pay-request-purpose").fill(`هدف ساختگی ${RUN}`);
  await hrm.page.getByTestId("pay-request-show").click();
  await answerStepUp(hrm.page, hrm.totp, 2500);
  await expect(hrm.page.getByTestId("pay-request-value")).toContainText("۹۲۷٬۳۶۴٬۵۱۸");
  await hrm.page.keyboard.press("Escape");
  expect(holds(await whereItCouldStay(hrm.page))).toBe(false);
  await wholeRowAt390(hrm.page, row);
  await row.getByTestId("pay-request-decide").click();
  await expect(hrm.page.getByTestId("decide-person")).toContainText(seed.w.hr_stage_person);
  for (const width of [1440, 1180, 768, 390]) { // REV-1268: the name starts on the line of its label
    await hrm.page.setViewportSize({ width, height: 900 });
    const gap = await hrm.page.getByTestId("decide-person").evaluate((e) => (e.querySelector("[data-testid=pay-person]")?.getClientRects()[0]?.top ?? 999) - e.getBoundingClientRect().top);
    expect(gap).toBeLessThan(12);
  }
  await expectNoAxeViolations(hrm.page);
  await shots10(hrm.page, "pay-decide-person", async () => { await expect(hrm.page.getByTestId("decide-person")).toBeVisible(); });
  await hrm.page.getByTestId("decision-note").fill(`تأیید ساختگی ${RUN}`);
  await hrm.page.getByTestId("decision-submit").click();
  await answerStepUp(hrm.page, hrm.totp, 2500);
  await expect(hrm.page.getByTestId("pay-decision-dialog")).toBeHidden();
  await expect(row).toHaveAttribute("data-stage", "MANAGEMENT_APPROVAL");
  await expect(row.getByTestId("pay-request-decide")).toHaveCount(0); // the last stage is the owner's
  await decide(hrm, no, seed.w.member_label);
  await expect(hrm.page.getByTestId("pay-decision-dialog")).toBeHidden();
  await expect(rowOf(hrm, no)).toHaveAttribute("data-stage", "MANAGEMENT_APPROVAL");

  // stage 3
  const owner = await list("owner");
  await expect(rowOf(owner, seed.w.performance_request_no).getByTestId("pay-request-decide")).toHaveCount(0); // sees it, does not decide it
  // the owner may read all pay, so he sees the one about himself, but he does not decide it
  await decide(owner, seed.own.owner.no, seed.own.owner.name);
  await expect(owner.page.getByTestId("pay-decision-dialog").getByTestId("action-next")).toContainText("درباره خود شماست");
  await shots10(owner.page, "pay-own-request", async () => { await expect(owner.page.getByTestId("action-next")).toBeVisible(); });
  await owner.page.keyboard.press("Escape");
  await expect(rowOf(owner, seed.own.owner.no)).toHaveAttribute("data-stage", "MANAGEMENT_APPROVAL");
  await decide(owner, no, seed.w.member_label);
  await expect(owner.page.getByTestId("pay-decision-dialog")).toBeHidden();
  await expect(rowOf(owner, no)).toHaveAttribute("data-stage", "APPROVED");
  await expectNoAxeViolations(owner.page);
  await wholeRowAt390(owner.page, rowOf(owner, no));
  await shots10(owner.page, "pay-owner", () => readableRow(rowOf(owner, no)));
});

/** Who may see a pay value somewhere. */
const PAY_ROLES: readonly string[] = ["hr", "hrm", "pm", "pm2", "owner", "dep", "depo"];
/** Page 38 with the request list read. */
async function payList(k: Who10, browser: Parameters<typeof login>[0]): Promise<Session> {
  const x = await who(k, browser);
  await go(x.page, "/hr/skills", "page-hr-skills");
  await x.page.getByTestId("pay-list-load").click();
  await answerStepUp(x.page, x.totp, 2500);
  await expect(x.page.getByTestId("pay-list-load")).toHaveText("به‌روزرسانی فهرست");
  return x;
}
const payRow = (x: Session, no: string): Locator => x.page.getByTestId("pay-request-row").filter({ hasText: no });
async function payView(x: Session, no: string): Promise<void> {
  await payRow(x, no).getByTestId("pay-request-view").click();
  await x.page.getByTestId("pay-request-purpose").fill(`هدف ساختگی ${RUN}`);
  await x.page.getByTestId("pay-request-show").click();
  await answerStepUp(x.page, x.totp, 2500);
  await expect(x.page.getByTestId("pay-request-value")).toBeVisible();
}
async function payDecide(x: Session, no: string, note: string, button = "pay-request-decide", choice = "decision-approve"): Promise<void> {
  await payRow(x, no).getByTestId(button).click();
  await x.page.getByTestId(choice).check();
  await x.page.getByTestId("decision-note").fill(note);
  await x.page.getByTestId("decision-submit").click();
  await answerStepUp(x.page, x.totp, 2500);
}

test("PAY-04 (P10-D18): a deputy with that role alone finds the one request about the production manager and decides it", async ({ browser }) => {
  const hr = await payList("hr", browser);
  await expect(payRow(hr, seed.own.pm.no).getByTestId("pay-waiting")).toHaveText("درباره خود مدیر تولید است؛ منتظر جانشین او");
  await expect(payRow(hr, seed.w.performance_request_no).getByTestId("pay-waiting")).toHaveText("منتظر مدیر تولید");
  const d = await payList("dep", browser);
  await expect(d.page.locator('nav a[href="#/hr/skills"]').first()).toBeAttached();
  await expect(d.page.getByTestId("pay-restricted")).toHaveText("دسترسی محدود");
  await expect(d.page.getByTestId("pay-request-row")).toHaveCount(1);
  await expect(payRow(d, seed.own.pm.no)).toContainText(seed.own.pm.name);
  await expect(d.page.getByTestId("pay-approvers")).toContainText("به‌عنوان جانشین");
  await expectNoAxeViolations(d.page);
  await wholeRowAt390(d.page, payRow(d, seed.own.pm.no));
  await shots10(d.page, "pay-deputy", () => readableRow(payRow(d, seed.own.pm.no)));
  ageMfa10(seed.people.dep.username); // view and decision ask for the code again
  await payView(d, seed.own.pm.no);
  await d.page.keyboard.press("Escape");
  expect(holds(await whereItCouldStay(d.page))).toBe(false);
  await payRow(d, seed.own.pm.no).getByTestId("pay-request-decide").click();
  await expect(d.page.getByTestId("decide-deputy")).toContainText("جانشین او");
  await expectNoAxeViolations(d.page);
  await shots10(d.page, "pay-deputy-decide", async () => { await expect(d.page.getByTestId("decide-deputy")).toBeVisible(); });
  await d.page.keyboard.press("Escape");
  await payDecide(d, seed.own.pm.no, `تأیید جانشین ساختگی ${RUN}`);
  await expect(d.page.getByTestId("pay-decision-dialog")).toBeHidden();
  await expect(d.page.getByTestId("pay-request-row")).toHaveCount(0);
  await d.page.goto("/#/work"); // his menu has no other page of HR or pricing
  await expect(d.page.locator('nav a[href^="#/pricing"], nav a[href="#/hr/performance"]')).toHaveCount(0);
  // the deputy of the owner: the stage of the owner, about the owner
  const o = await payList("depo", browser);
  await payDecide(o, seed.own.owner.no, `تأیید جانشین ساختگی ${RUN}`);
  await expect(o.page.getByTestId("pay-decision-dialog")).toBeHidden();
  await expect(o.page.getByTestId("pay-request-row")).toHaveCount(0);
});

test("PAY-05 (P10-D11): an approved change is cancelled with a reason and the owner's approval; refused, too late, already waiting", async ({ browser }) => {
  const reason = `دلیل لغو ساختگی ${RUN}`;
  const note = `یادداشت لغو ساختگی ${RUN}`;
  const hr = await payList("hr", browser);
  const approved = hr.page.locator('[data-testid="pay-request-row"][data-stage="APPROVED"]').filter({ hasText: seed.w.member_label }).first();
  const no = ((await approved.locator("td").first().textContent()) ?? "").trim();
  expect(no).not.toBe("");
  const ask = async (number: string): Promise<void> => {
    await payRow(hr, number).getByTestId("pay-request-cancel").click();
    await hr.page.getByTestId("pay-cancel-reason").fill(reason);
    await hr.page.getByTestId("pay-cancel-submit").click();
    await answerStepUp(hr.page, hr.totp, 2500);
  };
  await payRow(hr, no).getByTestId("pay-request-cancel").click();
  await expect(hr.page.getByTestId("cancel-still-starts")).toContainText("تغییر را متوقف نمی‌کند");
  await expectNoAxeViolations(hr.page);
  await shots10(hr.page, "pay-cancel-ask", async () => { await expect(hr.page.getByTestId("cancel-still-starts")).toBeVisible(); });
  await hr.page.keyboard.press("Escape");
  await ask(no);
  await expect(hr.page.getByTestId("pay-cancel-dialog")).toBeHidden();
  await expect(payRow(hr, no).getByTestId("pay-cancel-open")).toContainText("بدون تأیید، از");
  await expect(payRow(hr, no)).toHaveAttribute("data-stage", "APPROVED");
  await expect(payRow(hr, no).getByTestId("pay-waiting")).toHaveText("منتظر مالک");
  await expect(payRow(hr, no).getByTestId("pay-request-cancel")).toHaveCount(0);
  await expectNoAxeViolations(hr.page);
  await expect(payRow(hr, no).getByTestId("pay-phone-mark")).toBeHidden(); // the columns say it at this width
  await wholeRowAt390(hr.page, payRow(hr, no));
  await markInSightAt390(hr.page, payRow(hr, no), /لغو منتظر تصمیم؛ اجرا از/);
  await shots10(hr.page, "pay-cancel-open", () => readableRow(payRow(hr, no)));

  // the owner reads the reason in the logged view and refuses; it can be asked again
  const owner = await payList("owner", browser);
  await payView(owner, no);
  await expect(owner.page.getByTestId("pay-cancellations")).toContainText(reason);
  await owner.page.keyboard.press("Escape");
  expect(await whereItCouldStay(owner.page)).not.toContain(reason);
  ageMfa10(seed.people.owner.username);
  await payDecide(owner, no, note, "pay-cancel-decide", "decision-reject");
  await expect(owner.page.getByTestId("pay-cancel-decision")).toBeHidden();
  await expect(payRow(owner, no)).toHaveAttribute("data-stage", "APPROVED");
  await expect(payRow(owner, no).getByTestId("pay-cancel-open")).toHaveCount(0);
  await payList("hr", browser);
  await ask(no);
  await expect(payRow(hr, no).getByTestId("pay-cancel-open")).toBeVisible();

  // [simulated list, real refusals]: the browser is told that nothing waits, and that the start date is still to come
  const LIST = /\/api\/v1\/hr\/pay-change-requests\?/;
  await hr.page.route(LIST, async (r) => {
    const a = await r.fetch();
    const body = (await a.json()) as { items: Record<string, unknown>[] };
    await r.fulfill({ response: a, json: { ...body, items: body.items.map((x) => (x.request_no === no ? { ...x, cancellation_open: false, waiting_for: null } : x.request_no === seed.w.due_request_no ? { ...x, effective_from: "2099-01-01" } : x)) } });
  });
  await expect(payRow(hr, seed.w.due_request_no).getByTestId("pay-request-cancel")).toHaveCount(0); // it starts today
  await payList("hr", browser);
  await ask(no);
  await expect(hr.page.getByTestId("action-next")).toContainText("درباره همان درخواست لغو");
  await hr.page.keyboard.press("Escape");
  await ask(seed.w.due_request_no);
  await expect(hr.page.getByTestId("action-next")).toContainText("روز پیش از تاریخ شروع");
  await expectNoAxeViolations(hr.page);
  await shots10(hr.page, "pay-cancel-too-late", async () => { await expect(hr.page.getByTestId("action-next")).toBeVisible(); });
  await hr.page.unroute(LIST);

  await payList("owner", browser);
  await payRow(owner, no).getByTestId("pay-cancel-decide").click();
  for (const c of ["decision-approve", "decision-reject"]) await expect(owner.page.getByTestId(c)).not.toBeChecked(); // REV-1576
  await expect(owner.page.getByTestId("decision-submit")).toBeDisabled();
  await expectNoAxeViolations(owner.page);
  await shots10(owner.page, "pay-cancel-decide", async () => { await expect(owner.page.getByTestId("cancel-still-starts")).toBeVisible(); });
  await owner.page.keyboard.press("Escape");
  await payDecide(owner, no, note, "pay-cancel-decide");
  await expect(payRow(owner, no)).toHaveAttribute("data-stage", "CANCELLED");
  await expect(payRow(owner, no).getByRole("button")).toHaveCount(1); // only the view

  // about the owner himself: his deputy
  await payList("hr", browser);
  await ask(seed.own.owner.no);
  await expect(payRow(hr, seed.own.owner.no).getByTestId("pay-waiting")).toHaveText("درباره خود مالک است؛ منتظر جانشین او");
  const o = await payList("depo", browser);
  await payDecide(o, seed.own.owner.no, note, "pay-cancel-decide");
  await expect(o.page.getByTestId("pay-request-row")).toHaveCount(0);
  await payList("hr", browser);
  await expect(payRow(hr, seed.own.owner.no)).toHaveAttribute("data-stage", "CANCELLED");
  await payView(hr, no);
  await expect(hr.page.locator('[data-testid="pay-cancellations"] > li')).toHaveCount(2);
  await expect(hr.page.getByTestId("pay-cancellations")).toContainText(note);
  await hr.page.keyboard.press("Escape");
  await Promise.race([Promise.all(reading), new Promise((ok) => setTimeout(ok, 3000))]);
  const told = seen.filter((x) => x.body.includes(reason) || x.body.includes(note));
  expect(told.length).toBeGreaterThan(0);
  expect(told.filter((x) => !x.url.endsWith("/view")).map((x) => `${x.method} ${x.url}`)).toEqual([]);
});

test("TIME-01 (DEC-011, item 7): an estimated time standard is said at the estimate, in the lists and on the offer; nothing is blocked", async ({ browser }) => {
  const { page: p } = await who("cost", browser);
  await go(p, `/pricing/estimates/${seed.w.estimated_time_id}`, "page-pricing");
  const badge = p.getByTestId("estimate-chips").getByTestId("estimated-time");
  await expect(badge).toContainText("زمان تخمینی");
  await expect(badge.locator("p")).toBeHidden();
  await badge.locator("summary").focus();
  await p.keyboard.press("Enter");
  await expect(badge.locator("p")).toContainText("بسته نمی‌شود");
  await expect(p.getByTestId("estimate-completeness")).toContainText("کامل");
  await expect(p.getByTestId("calc-submit")).toBeEnabled();
  await expect(p.getByTestId("estimate-row").filter({ hasText: "زمان تخمینی" })).toHaveCount(1); // the opened one; the others in sight are measured
  await expectNoAxeViolations(p);
  await shots10(p, "pricing-estimated-time", async () => { await expect(badge.locator("p")).toBeVisible(); });
  const { page: c } = await who("com", browser);
  await go(c, "/pricing", "page-pricing");
  await c.getByTestId("quote-new").click();
  await c.getByTestId("offer-estimate").selectOption(seed.w.estimated_time_id);
  await expect(c.getByTestId("quote-new-dialog").getByTestId("estimated-time")).toContainText("زمان تخمینی");
  await shots10(c, "quote-estimated-time", async () => { await expect(c.getByTestId("quote-new-dialog")).toBeVisible(); });
  await c.keyboard.press("Escape");
});

test("PAY-03: Finance and the administrator never see pay (UI, every answer, direct API calls)", async ({ browser }) => {
  for (const k of ["fin", "cost", "it"] as const) {
    const { page: p } = await who(k, browser);
    await go(p, "/hr/skills", "page-hr-skills");
    await expect(p.getByTestId("page-hr-skills-denied")).toBeVisible();
    await expect(p.locator("main")).not.toContainText(/حقوق فعلی|بسیار محرمانه/);
    await expect(p.locator('nav a[href="#/hr/skills"]')).toHaveCount(0);
    if (k === "it") {
      await go(p, "/pricing", "page-pricing");
      await expect(p.getByTestId("page-pricing-denied")).toBeVisible();
    } else {
      for (const [h, t] of [["/pricing", "page-pricing"], ["/pricing/rates", "page-rates"], ["/pricing/material-prices", "page-prices"]] as const) await go(p, h, t);
    }
    // the server refuses as well, whatever the page does
    const codes = await p.evaluate(async ({ member, request }) => {
      const csrf = document.cookie.split("; ").find((c) => c.toLowerCase().includes("csrf"))?.split("=")[1] ?? "";
      const call = async (path: string, method: string, body?: unknown) => {
        const r = await fetch(`/api/v1${path}`, { method, headers: { "Content-Type": "application/json", "X-CSRFToken": csrf }, ...(body ? { body: JSON.stringify(body) } : {}) });
        await r.text(); // read to the end, so that the scan below has it
        return r.status;
      };
      return [await call(`/hr/members/${member}/pay/view`, "POST", { purpose: "synthetic check" }), await call("/hr/pay-change-requests", "GET"), await call(`/hr/pay-change-requests/${request}/view`, "POST", { purpose: "synthetic check" })];
    }, { member: seed.w.member_id, request: seed.w.hr_stage_request_id });
    expect(codes, `${k}: pay endpoints`).toEqual([403, 403, 403]);
  }
  // a role with skills would see only «دسترسی محدود» in the box; the pay permission removed from the real answer of /me/permissions
  const { page: h } = await who("hr", browser);
  await h.route("**/api/v1/me/permissions", async (route) => {
    const r = await route.fetch();
    await route.fulfill({ response: r, body: (await r.text()).replace(/"hr\.payroll/g, '"hr.no_payroll') });
  });
  await go(h, "/hr/skills", "page-hr-skills");
  await expect(h.getByTestId("pay-restricted")).toHaveText("دسترسی محدود");
  await expect(h.getByTestId("pay-open")).toHaveCount(0);
  await expect(h.getByTestId("pay-requests-restricted")).toHaveText("دسترسی محدود");
  await shots10(h, "pay-restricted", async () => { await expect(h.getByTestId("pay-restricted")).toBeVisible(); });
  await h.unroute("**/api/v1/me/permissions");

  await Promise.race([Promise.all(reading), new Promise((ok) => setTimeout(ok, 5000))]); // a closed page never answers
  expect([...unread].filter(([, k]) => !PAY_ROLES.includes(k)).map(([u]) => u).filter((u) => /\/(hr|costing)\//.test(u)), "unread answers").toEqual([]);
  const leaks = seen.filter((x) => holds(x.body));
  expect(leaks.filter((x) => !PAY_ROLES.includes(x.who)).map((x) => `${x.who} ${x.url}`)).toEqual([]);
  // even for HR a value comes only in the logged views, never in a list or another answer
  expect(leaks.filter((x) => !/\/(pay\/view|view)$/.test(x.url)).map((x) => `${x.method} ${x.url}`)).toEqual([]);
  expect(leaks.length).toBeGreaterThan(0); // the scan does see the marker
  const behind = seed.w.run_pay_markers.flatMap(forms);
  expect(seen.filter((x) => behind.some((m) => x.body.includes(m))).map((x) => `${x.who} ${x.url}`), "the pay behind a run is in no answer").toEqual([]);
  expect(seen.filter((x) => holds(x.url))).toEqual([]);
  expect(consoleLines.filter(holds)).toEqual([]);
});

test("REP-01 (page 35): honest empty state; cards without a source; axe; screenshots", async ({ browser }) => {
  const { page: p } = await who("viewer", browser);
  await go(p, "/reports/management", "page-report");
  await expect(p.getByTestId("kpi-sales")).toContainText("UNAVAILABLE");
  for (const k of ["kpi-serials", "kpi-output", "kpi-commitments", "kpi-sales"]) await expect(p.getByTestId(k)).not.toContainText(/[0-9۰-۹]/);
  await expect(p.getByTestId("trend-empty")).toContainText("هنوز شاخصی منتشر نشده است");
  await expect(p.getByTestId("metric-dictionary")).toContainText("P10-D7");
  await p.getByRole("button", { name: "هفتگی" }).click();
  await expect(p.getByRole("button", { name: "هفتگی" })).toHaveAttribute("aria-pressed", "true");
  await expectNoAxeViolations(p);
  await shots10(p, "management-report", async () => { await expect(p.getByTestId("metric-dictionary")).toBeVisible(); });
});

test("[simulated] REP-02 (page 35): OK, STALE, UNAVAILABLE and the lineage of a value (no metric can be defined yet)", async ({ browser }) => {
  const { page: p } = await who("viewer", browser);
  const metric = { id: "00000000-0000-4000-8000-000000000001", metric_id: "00000000-0000-4000-8000-000000000002", metric_code: "syn_metric", revision_no: 1, name_fa: "شاخص ساختگی", formula_key: "syn", formula_text: "فرمول ساختگی", unit: "عدد", required_sources: ["syn_source"], allowed_dimensions: [], owner_unit: "واحد ساختگی", status: "PUBLISHED", row_version: 1, proposed_by: seed.people.viewer.user_id, decided_by: null, decided_at: null, published_at: null };
  const value = (state: string, n: number, v: string | null) => ({ snapshot_id: `00000000-0000-4000-8000-00000000001${String(n)}`, metric_code: "syn_metric", metric_revision_no: 1, state, period_from: "2026-01-01", period_to: "2026-01-01", computed_at: "2026-01-02T08:00:00Z", coverage_known: 8, coverage_total: 10, source_watermarks: [{ source: "syn_source", as_of: "2026-01-02T07:00:00Z", stale: state === "STALE" }], points: [{ dimension_values: [], value: v }], lineage_count: 2 });
  await p.route("**/api/v1/analytics/metrics?**", (r) => r.fulfill({ json: { items: [metric], page: { next_cursor: null, page_size: 100 } } }));
  await p.route("**/api/v1/analytics/query", (r) => r.fulfill({ json: { items: [value("OK", 1, "42"), value("STALE", 2, "40"), value("UNAVAILABLE", 3, null)] } }));
  await p.route("**/api/v1/analytics/snapshots/*/lineage?**", (r) => r.fulfill({ json: { snapshot_id: value("OK", 1, "42").snapshot_id, rows: [{ source_type: "syn_source", source_id: "00000000-0000-4000-8000-0000000000aa", contribution: "42" }], hidden_row_count: 1, page: { next_cursor: null, page_size: 50 } } }));
  await go(p, "/reports/management", "page-report");
  const values = p.getByTestId("metric-value");
  await expect(values).toHaveCount(3);
  await expect(values.nth(0)).toContainText("۴۲");
  await expect(values.nth(0)).toContainText("پوشش: ۸ از ۱۰");
  await expect(values.nth(0)).toContainText("syn_source");
  await expect(values.nth(0)).toContainText("محاسبه:");
  await expect(values.nth(1)).toContainText("هنگام محاسبه کهنه بوده است"); // REV-1227
  await expect(values.nth(2)).toContainText("بدون مقدار");
  await values.nth(0).getByTestId("metric-lineage").click();
  await expect(p.getByTestId("lineage-row")).toHaveCount(1);
  await expect(p.getByTestId("lineage-hidden")).toContainText("۱ رکورد");
  await expectNoAxeViolations(p);
  await p.keyboard.press("Escape");
  await p.unrouteAll();
});

test("PERF-01 (page 37): the data comes with PHASE_07; no figure and no request for one", async ({ browser }) => {
  const { page: p } = await who("hr", browser);
  const asked: string[] = [];
  const note = (r: { url: () => string }): void => { if (/\/api\/v1\/(hr|analytics)\//.test(r.url())) asked.push(r.url()); };
  await p.goto("/#/");
  await p.reload();
  await expect(p.getByTestId("page-home")).toBeVisible();
  p.on("request", note);
  await p.goto("/#/hr/performance");
  await expect(p.getByTestId("page-performance")).toBeVisible();
  await expect(p.getByTestId("later-note").first()).toContainText("PHASE_07");
  await p.waitForLoadState("networkidle");
  p.off("request", note);
  expect(asked).toEqual([]);
  const text = await p.locator('[data-fid="kpis"], [data-testid="performance-table"] tbody, .p10donut, .p10rails').allInnerTexts();
  expect(text.join(" ").replace(/PHASE_07|فاز ۷/g, "")).not.toMatch(/[0-9۰-۹]/);
  await expectNoAxeViolations(p);
  await shots10(p, "performance", async () => { await expect(p.getByTestId("performance-table")).toBeVisible(); });
});

test("[simulated] ERR-01: 409 / 412 / 422 / 429 with a next step, the key kept over a retry, one request for a double click", async ({ browser }) => {
  const { page: p } = await who("cost", browser);
  // a named one: /pricing alone opens the first of the latest day, whose numbers are random, and that can be one without a basis of today
  await go(p, `/pricing/estimates/${seed.w.estimated_time_id}`, "page-pricing");
  const keys: string[] = [];
  const answers: { status: number; code: string }[] = [
    { status: 429, code: "RATE_LIMITED" },
    { status: 503, code: "UNAVAILABLE" },
    { status: 422, code: "VALIDATION_FAILED" },
    { status: 409, code: "CONFLICT" },
    { status: 412, code: "VERSION_CONFLICT" },
  ];
  await p.route("**/api/v1/costing/estimates", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    keys.push(route.request().headers()["idempotency-key"] ?? "");
    const a = answers[keys.length - 1];
    if (!a) return route.fallback();
    await new Promise((ok) => setTimeout(ok, 250));
    return route.fulfill({ status: a.status, contentType: "application/problem+json", json: { code: a.code, title: "simulated", status: a.status, detail: "simulated", message: "simulated", request_id: "sim" } });
  });
  await p.getByTestId("calc-quantity").fill("333");
  const hints = new Set<string>();
  for (let i = 0; i < answers.length; i++) {
    await p.getByTestId("calc-submit").dblclick();
    await expect.poll(() => keys.length).toBe(i + 1);
    await expect(p.getByTestId("calc-submit")).toBeEnabled();
    const next = p.getByTestId("calculator").getByTestId("action-next").or(p.getByTestId("calculator").getByTestId("version-conflict"));
    await expect(next.first()).toBeVisible();
    hints.add((await p.getByTestId("calculator").locator(".p10error").innerText()).trim());
  }
  expect(keys).toHaveLength(answers.length); // a double click never made a second request
  expect(hints.size).toBe(answers.length);
  expect(keys[1]).toBe(keys[0]); // 429: outcome unknown, the same request
  expect(keys[2]).toBe(keys[1]); // 503: the same
  expect(keys[3]).not.toBe(keys[2]); // 422 is a definite answer
  await p.unrouteAll();
});

test("[simulated] INBOX-01 (REV-1530): pay decisions in the decision inbox lead to page 38; no name, no amount", async ({ browser }) => {
  const { page: p } = await who("dep", browser);
  const item = (kind: string, n: number) => ({ kind, entity_type: "pay_change_request", entity_id: `00000000-0000-4000-8000-00000000000${String(n)}`, number: `PR-1405-SYN${String(n)}`, revision_no: null, requested_by: null, requested_by_name: null, requested_at: "2027-01-02T08:00:00Z", row_version: 1 });
  await p.route("**/api/v1/me/decision-inbox", (r) => r.fulfill({ json: { as_of: "2027-01-02T08:00:00Z", truncated: false, items: [item("PAY_CHANGE_DECIDE", 1), item("PAY_CANCELLATION_DECIDE", 2), { ...item("LATER_KIND", 3), entity_type: "later" }] } }));
  await go(p, "/work", "page-work");
  const card = p.getByTestId("decision-PAY_CANCELLATION_DECIDE");
  await expect(card).toContainText("تصمیم درباره لغو تغییر حقوق تأییدشده");
  await expect(p.getByTestId("decisions-list")).not.toContainText(/درخواست‌کننده|ریال|LATER/);
  await expectNoAxeViolations(p);
  await shots10(p, "inbox-pay", async () => { await expect(card).toBeVisible(); });
  await card.getByTestId("decision-open").click();
  await expect(p.getByTestId("page-hr-skills")).toBeVisible();
  await expect(p.getByTestId("pay-requests-idle")).toBeVisible(); // the list is asked for there, with the code
  await p.unrouteAll();
});

test("[simulated failure] loading, error, stale and refused states; pick list 403", async ({ browser }) => {
  const { page: p } = await who("cost", browser);
  await p.route("**/api/v1/costing/estimates?**", async (r) => { await new Promise((ok) => setTimeout(ok, 1500)); await r.fallback(); });
  await p.goto("/#/pricing");
  await p.reload();
  await expect(p.locator(".state--loading").first()).toBeVisible({ timeout: 15_000 });
  await p.unrouteAll();
  await p.route("**/api/v1/costing/estimates?**", (r) => r.fulfill({ status: 503, contentType: "application/problem+json", json: { code: "UNAVAILABLE", title: "simulated", status: 503 } }));
  await p.reload();
  await expect(p.getByTestId("state-error").first()).toBeVisible({ timeout: 30_000 });
  await p.unrouteAll();
  // a list the session believed to be open answers 403: text with the permission and the typed id
  const { page: c } = await who("com", browser);
  await c.route("**/api/v1/identity/customers**", (r) => r.fulfill({ status: 403, contentType: "application/problem+json", json: { code: "PERMISSION_DENIED", title: "simulated", status: 403 } }));
  await go(c, "/pricing", "page-pricing");
  await c.getByTestId("quote-new").click();
  await expect(c.getByTestId("quote-customer-fallback")).toContainText("identity.customer.read", { timeout: 15_000 });
  await expect(c.getByTestId("quote-customer-id")).toBeVisible();
  await c.keyboard.press("Escape");
  await c.unrouteAll();
});

test("roles: the menu and the pages follow the permissions; the direct address is refused", async ({ browser }) => {
  const { page: v } = await who("viewer", browser);
  for (const [h, t] of [["/pricing", "page-pricing"], ["/pricing/rates", "page-rates"], ["/hr/skills", "page-hr-skills"], ["/hr/performance", "page-performance"]] as const) {
    await go(v, h, t);
    await expect(v.getByTestId(`${t}-denied`)).toBeVisible();
  }
  await expect(v.locator('nav a[href^="#/pricing"], nav a[href^="#/hr"]')).toHaveCount(0);
  await expect(v.locator('nav a[href="#/reports/management"]').first()).toBeAttached();
  const { page: sup } = await who("sup", browser);
  await go(sup, "/reports/management", "page-report");
  await expect(sup.getByTestId("page-report-denied")).toBeVisible();
  const { page: com } = await who("com", browser);
  await go(com, "/pricing", "page-pricing");
  await expect(com.getByTestId("kpi-total")).toContainText("دسترسی محدود"); // no costing.breakdown.read
  await expect(com.getByTestId("breakdown-restricted")).toBeVisible();
  await expect(com.getByTestId("breakdown-table")).not.toContainText(/[۰-۹]+ ریال/);
  await shots10(com, "pricing-commercial", async () => { await expect(com.getByTestId("breakdown-restricted")).toBeVisible(); });
});

test("keyboard: tabs, dialog with focus inside, Escape gives the focus back", async ({ browser }) => {
  const { page: p } = await who("com", browser);
  await go(p, "/pricing", "page-pricing");
  const open = p.getByTestId("quote-new");
  await open.focus();
  await p.keyboard.press("Enter");
  const dialog = p.getByTestId("quote-new-dialog");
  await expect(dialog).toBeVisible();
  for (let i = 0; i < 14; i++) {
    await p.keyboard.press("Tab");
    expect(await dialog.evaluate((d) => d.contains(document.activeElement) || document.activeElement === document.body)).toBe(true);
  }
  await expectNoAxeViolations(p);
  await p.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(open).toBeFocused();
  const { page: c } = await who("cost", browser);
  await go(c, "/pricing", "page-pricing");
  await c.getByTestId("p10-tabs").getByRole("link", { name: "نرخ‌ها" }).focus();
  await c.keyboard.press("Enter");
  await expect(c.getByTestId("page-rates")).toBeVisible();
});
