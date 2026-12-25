// PHASE_04 / 04.5 E2E against the real stack (scripts/e2e.sh: Django runserver + throw-away PostgreSQL DB + Vite
// proxy). No API mocking. Serial: synthetic people (one per matrix v4.0 role, two engineering approvers) and the
// synthetic material master / release inputs are seeded on the console (phase04-helpers.ts), then the flows run
// through the UI with distinct people:
//   BOM-01 / BOM-02 (page 15): new BOM for a style, part node, lines per role with their own unit / quantity / waste,
//          an unresolved line blocks (server validation), aggregate for N units, submit (maker) -> approve (another
//          approver, MFA), copy revision -> comparison, DEC-077 reconciliation as a comparator, DEC-031 closed actions
//   OPC-01 (page 16): operations, finish-to-start dependencies, a cycle REFUSED and shown, parallel levels, a resource,
//          «استاندارد منتشرشده ندارد», approve by another approver (MFA), template approval closed (DEC-010)
//   TIME-01 / TIME-02 (time study): plan from an OPC operation, start, observation with four separate durations,
//          correction, anomaly + exclusion decided by another person, evaluation (DEC-011 signed sheet: sampling
//          verdict «نمونه کافی نیست», basic time = median), close, standard draft as an estimate «تخمین» (seated)
//   release (page 17, DEC-075) by an approver who is not the maker; pinned BOM / OPC; production sheet preview and
//          issue by Planning (pages 5 / 6), «no PDF» stated
//   materials: alias proposed by the engineer, approved by another person (MFA); match suggestions only
//   denied roles, keyboard, axe, screenshots at 1440/1180/768/390.
import { expect, test, type Page } from "@playwright/test";

import { answerStepUp, expectNoAxeViolations, SYN_LABEL } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { addContractRefAfterIssue, seedPhase04, shots4, type Seed4, type Who4 } from "./phase04-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(300_000);

const RUN = Date.now().toString(36).slice(-5);
let seed: Seed4;
const s: Partial<Record<Who4, Session>> = {};
let bomUrl = "";
let opcUrl = "";
let studyUrl = "";

async function who(k: Who4, browser: Parameters<typeof login>[0]): Promise<Session> {
  const x = s[k] ?? (await login(browser, seed.people[k]));
  s[k] = x;
  return x;
}

async function go(page: Page, hash: string, testId: string): Promise<void> {
  await page.goto(`/#${hash}`);
  await page.reload();
  await expect(page.getByTestId(testId)).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".state--loading")).toHaveCount(0, { timeout: 30_000 });
}

const hashOf = (url: string) => `/${url.split("#/")[1] ?? ""}`;

/** A datetime-local value `minutesAgo` minutes before now, in the browser's zone (Asia/Tehran context), to the
 * minute. REV-0809: with seconds, a value at :00 was normalised by Chromium to `HH:mm` and `fill` failed with
 * "Malformed value" (~1/60); `YYYY-MM-DDTHH:mm` is the canonical form at every time. */
function localAgo(minutesAgo: number, now = Date.now()): string {
  const d = new Date(now - minutesAgo * 60_000 + 3.5 * 3_600_000); // Asia/Tehran = UTC+03:30 (no DST)
  return d.toISOString().slice(0, 16);
}

async function pickStyle(dlg: ReturnType<Page["getByTestId"]>): Promise<void> {
  await dlg.getByTestId("style-product").selectOption(seed.product_id);
  await expect(dlg.getByTestId("style-revision").locator(`option[value="${seed.style_revision_id}"]`)).toHaveCount(1);
  await dlg.getByTestId("style-revision").selectOption(seed.style_revision_id);
}

test.beforeAll(() => {
  seed = seedPhase04(RUN);
});

test.afterAll(async () => {
  for (const x of Object.values(s)) await x.ctx.close();
});

test("BOM-01 / BOM-02 (page 15): unbounded lines per role, own unit and waste, validation, aggregate, SoD approval, copy and compare", async ({ browser }) => {
  const eng = await who("eng", browser);
  const p = eng.page;
  await go(p, "/engineering/bom", "bom-page");
  await expect(p.getByTestId("env-banner")).toContainText(SYN_LABEL);
  await p.getByTestId("bom-new").click();
  const nd = p.getByTestId("bom-new-dialog");
  await pickStyle(nd);
  await nd.getByTestId("bom-new-reason").fill(`BOM ساختگی ${RUN} (${SYN_LABEL})`);
  await nd.getByTestId("bom-new-submit").click();
  await expect(nd).toBeHidden();
  await expect(p).toHaveURL(/#\/engineering\/bom\/[0-9a-f-]{36}$/);
  bomUrl = hashOf(p.url());
  await expect(p.getByTestId("bom-status")).toContainText("پیش‌نویس");
  await expect(p.getByTestId("bom-node")).toHaveCount(1); // the PRODUCT root

  // a PART node: quantity per parent with its unit, two cut pieces
  await p.getByTestId("bom-add-node").click();
  const node = p.getByTestId("bom-node-dialog");
  await node.getByTestId("node-name").fill(`بدنه ساختگی ${RUN}`);
  await node.getByTestId("node-qty").fill("1");
  await node.getByTestId("node-uom").selectOption(seed.uom_area);
  await node.getByTestId("node-cut").fill("2");
  await node.getByTestId("node-submit").click();
  await expect(node).toBeHidden();
  await expect(p.getByTestId("bom-node")).toHaveCount(2);

  // line 1: a master material, its own unit, quantity and a LINE waste value with its reason
  await p.getByTestId("bom-add-line").click();
  let ld = p.getByTestId("bom-line-dialog");
  await ld.getByTestId("line-role").selectOption("EXTRA_LEATHER");
  await ld.getByTestId("line-material").selectOption(seed.material_a);
  // the raw text agrees with the chosen code (its canonical name); a different name is a server CONFLICT
  await ld.getByTestId("line-raw").fill(seed.material_a_name);
  await ld.getByTestId("line-qty").fill("0.45");
  await ld.getByTestId("line-uom").selectOption(seed.uom_area);
  await ld.getByTestId("line-waste-source").selectOption("LINE");
  await ld.getByTestId("line-waste-rate").fill("0.08");
  await ld.getByTestId("line-waste-reason").fill(`مقدار ساختگی مهندس (${SYN_LABEL})`);
  await ld.getByTestId("line-submit").click();
  await expect(ld).toBeHidden();

  // line 2 of the same role: raw text only, quantity unknown -> «نامشخص», and the server blocks approval
  await p.getByTestId("bom-add-line").click();
  ld = p.getByTestId("bom-line-dialog");
  await ld.getByTestId("line-role").selectOption("EXTRA_LEATHER");
  await ld.getByTestId("line-raw").fill(`خرجکار نامعلوم ${RUN}`);
  await ld.getByTestId("line-waste-source").selectOption("UNKNOWN");
  await ld.getByTestId("line-submit").click();
  await expect(ld).toBeHidden();
  const rows = p.getByTestId("bom-line-row");
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0).getByTestId("bom-line-code")).toHaveText(seed.material_a_code);
  await expect(rows.nth(1).getByTestId("bom-line-qty")).toHaveText("نامشخص");
  await expect(p.getByTestId("bom-problems")).toContainText("شناخته نشده");
  await expect(p.getByTestId("kpi-bom-blocking").locator(".p3kpi__value")).not.toHaveText(/^[۰…—]$/);
  await expectNoAxeViolations(p);
  await shots4(p, "page15-bom-draft", async () => {
    await expect(p.getByTestId("bom-line-row").first()).toBeVisible();
  });

  // remove the unknown line -> the validation is clean
  await rows.nth(1).getByTestId("bom-line-remove").click();
  await expect(p.getByTestId("bom-line-row")).toHaveCount(1);
  await expect(p.getByTestId("bom-problems-empty")).toBeVisible();

  // BOM-02: aggregate for 10 units (multiplied along the path, counted once)
  await p.getByTestId("agg-qty").fill("10");
  await p.getByTestId("agg-run").click();
  await expect(p.getByTestId("agg-table")).toContainText(seed.material_a_code);
  // DEC-077: the reconciliation is a comparator, not a release rule; DEC-031: import apply / waste-rule approve closed
  await expect(p.getByTestId("bom-reconciliation")).toContainText("جزو قواعد آزادسازی نیست");
  await expect(p.getByTestId("bom-import-apply")).toBeDisabled();
  await expect(p.getByTestId("waste-rule-approve-reason")).toContainText("DEC-031");

  await p.getByTestId("bom-submit").click();
  await expect(p.getByTestId("bom-status")).toContainText("ارسال برای تأیید");
  await expect(p.getByTestId("bom-approve")).toHaveCount(0); // the officer never approves

  const a = await who("enga", browser);
  await go(a.page, bomUrl, "bom-page");
  await a.page.getByTestId("bom-approve").click();
  await answerStepUp(a.page, a.totp, 2500);
  await expect(a.page.getByTestId("bom-status")).toContainText("تأییدشده");

  // copy revision -> a new DRAFT; the comparison with its source shows no difference
  await go(p, bomUrl, "bom-page");
  await p.getByTestId("bom-copy").click();
  const cd = p.getByTestId("bom-new-dialog");
  await cd.getByTestId("bom-new-reason").fill(`نسخه دوم ساختگی (${SYN_LABEL})`);
  await cd.getByTestId("bom-new-submit").click();
  await expect(cd).toBeHidden();
  await expect(p).not.toHaveURL(new RegExp(`${bomUrl}$`));
  await expect(p.getByTestId("bom-status")).toContainText("پیش‌نویس");
  await expect(p.getByTestId("bom-compare")).toContainText("دو نسخه تفاوتی ندارند.");
  await shots4(p, "page15-bom-copy-compare", async () => {
    await expect(p.getByTestId("bom-compare")).toBeVisible();
  });
});

test("OPC-01 (page 16): dependencies, a cycle refused and shown, parallel levels, resources, approval by another person", async ({ browser }) => {
  const eng = await who("eng", browser);
  const p = eng.page;
  await go(p, "/engineering/opc", "opc-page");
  await p.getByTestId("opc-new").click();
  const nd = p.getByTestId("opc-new-dialog");
  await pickStyle(nd);
  await nd.getByTestId("opc-new-reason").fill(`OPC ساختگی ${RUN} (${SYN_LABEL})`);
  await nd.getByTestId("opc-new-submit").click();
  await expect(nd).toBeHidden();
  await expect(p).toHaveURL(/#\/engineering\/opc\/[0-9a-f-]{36}$/);
  opcUrl = hashOf(p.url());

  for (const [seq, title, kind] of [["10", "برش ساختگی", "MANUAL"], ["20", "دوخت ساختگی", "MANUAL"], ["30", "خشک‌شدن چسب ساختگی", "WAIT"]] as const) {
    await p.getByTestId("opc-add-op").click();
    const od = p.getByTestId("opc-op-dialog");
    await od.getByTestId("op-seq").fill(seq);
    await od.getByTestId("op-kind").selectOption(kind);
    await od.getByTestId("op-title").fill(`${title} ${RUN}`);
    await od.getByTestId("op-submit").click();
    await expect(od).toBeHidden();
  }
  const rows = p.getByTestId("opc-op-row");
  await expect(rows).toHaveCount(3);
  const row = (seq: string) => rows.filter({ has: p.locator("td:first-child > bdi", { hasText: new RegExp(`^${seq}$`) }) });

  // 20 <- 10 and 30 <- 10: 20 and 30 run in parallel
  for (const succ of ["20", "30"]) {
    await row(succ).getByTestId("opc-op-dep").click();
    const dd = p.getByTestId("opc-dep-dialog");
    await dd.getByTestId("dep-pred").selectOption({ label: `10 · برش ساختگی ${RUN}` });
    await dd.getByTestId("dep-submit").click();
    await expect(dd).toBeHidden();
  }
  await expect(p.getByTestId("opc-level")).toHaveCount(2);
  await expect(p.getByTestId("opc-level").nth(1)).toContainText("20");
  await expect(p.getByTestId("opc-level").nth(1)).toContainText("30");

  // OPC-01: 10 <- 20 would close a cycle: the server refuses, the dialog says why, nothing is stored
  await row("10").getByTestId("opc-op-dep").click();
  const cyc = p.getByTestId("opc-dep-dialog");
  await cyc.getByTestId("dep-pred").selectOption({ label: `20 · دوخت ساختگی ${RUN}` });
  await cyc.getByTestId("dep-submit").click();
  await expect(cyc.getByTestId("action-error")).toContainText("حلقه");
  await p.keyboard.press("Escape");
  await expect(cyc).toBeHidden();
  await expect(p.getByTestId("opc-level")).toHaveCount(2);

  // several resources: a new synthetic skill class on 20
  await row("20").getByTestId("opc-op-res").click();
  const rd = p.getByTestId("opc-res-dialog");
  await rd.getByTestId("res-new-code").fill(`SYN_SEW_${RUN.toUpperCase()}`);
  await rd.getByTestId("res-new-label").fill(`دوخت ساختگی (${SYN_LABEL})`);
  await rd.getByTestId("res-new-submit").click();
  await expect(rd.getByTestId("res-class")).not.toHaveValue("");
  await rd.getByTestId("res-submit").click();
  await expect(rd).toBeHidden();
  await expect(row("20")).toContainText("دوخت ساختگی");
  // TIME-01: no published standard -> honest text, never a number
  await expect(rows.first().getByTestId("opc-op-std")).toHaveText("استاندارد منتشرشده ندارد");
  await expect(p.getByTestId("template-approve")).toBeDisabled();
  await expect(p.getByTestId("template-approve-reason")).toContainText("DEC-010");
  await expectNoAxeViolations(p);
  await shots4(p, "page16-opc-draft", async () => {
    await expect(p.getByTestId("opc-graph")).toBeVisible();
  });

  await p.getByTestId("opc-submit").click();
  await expect(p.getByTestId("opc-status")).toContainText("ارسال برای تأیید");
  const a = await who("enga", browser);
  await go(a.page, opcUrl, "opc-page");
  await a.page.getByTestId("opc-approve").click();
  await a.page.getByTestId("opc-approve-submit").click();
  await answerStepUp(a.page, a.totp, 2500);
  await expect(a.page.getByTestId("opc-status")).toContainText("تأییدشده");
});

test("TIME-01 / TIME-02: study with four separate durations, correction, anomaly and exclusion by another person; DEC-011 sampling verdict and an estimate «تخمین»", async ({ browser }) => {
  const eng = await who("eng", browser);
  const p = eng.page;
  await go(p, opcUrl, "opc-page");
  await p.getByTestId("opc-op-row").first().getByTestId("opc-op-study").click();
  const pd = p.getByTestId("ts-plan-dialog");
  await expect(pd).toBeVisible();
  await expect(pd.getByTestId("ts-operation")).not.toHaveValue("");
  await pd.getByTestId("ts-purpose").fill(`مطالعه ساختگی ${RUN} (${SYN_LABEL})`);
  await pd.getByTestId("ts-plan-submit").click();
  await expect(pd).toBeHidden();
  await expect(p).toHaveURL(/#\/engineering\/time-studies\/[0-9a-f-]{36}$/);
  studyUrl = hashOf(p.url());
  await expect(p.getByTestId("ts-dec011")).toContainText("برگه روش زمان‌سنجی امضا شده است");
  await p.getByTestId("ts-start").click();
  await expect(p.getByTestId("ts-status")).toContainText("در حال ثبت مشاهده");

  for (const [ago, person, wait] of [[60, "118", "30"], [50, "121", "28"]] as const) {
    await p.getByTestId("ts-record").click();
    const od = p.getByTestId("ts-obs-dialog");
    await od.getByTestId("obs-start").fill(localAgo(ago));
    // a 5-minute interval: each duration (person 118 / 121 s, wait 30 / 28 s) fits inside the elapsed time
    await od.getByTestId("obs-end").fill(localAgo(ago - 5));
    await od.getByTestId("obs-person").fill(person);
    await od.getByTestId("obs-wait").fill(wait);
    await od.getByTestId("obs-qin").fill("1");
    await od.getByTestId("obs-qgood").fill("1");
    await od.getByTestId("obs-submit").click();
    await expect(od).toBeHidden();
  }
  const obs = p.getByTestId("ts-obs-row");
  await expect(obs).toHaveCount(2);
  // TIME-02: person, machine, wait and setup are separate cells; nothing is summed
  await expect(obs.filter({ hasText: "118" }).getByTestId("ts-obs-wait")).toHaveText("30");

  // a correction is a new row with a reason; the raw value stays
  await obs.filter({ hasText: "118" }).getByTestId("ts-obs-correct").click();
  const cd = p.getByTestId("ts-correct-dialog");
  await cd.getByTestId("corr-wait").fill("25");
  await cd.getByTestId("corr-reason").fill(`ثبت دوباره کرنومتر (${SYN_LABEL})`);
  await cd.getByTestId("corr-submit").click();
  await expect(cd).toBeHidden();
  await expect(obs.filter({ hasText: "118" }).getByTestId("ts-obs-corrected")).toBeVisible();

  // anomaly + exclusion request on the second observation; another person decides
  await obs.filter({ hasText: "121" }).getByTestId("ts-obs-flag").click();
  const ad = p.getByTestId("ts-anomaly-dialog");
  await ad.getByTestId("anomaly-reason").fill(`قطعی برق ساختگی (${SYN_LABEL})`);
  await ad.getByTestId("anomaly-submit").click();
  await expect(ad).toBeHidden();
  await expect(obs.filter({ hasText: "121" }).getByTestId("ts-obs-exclusion")).toContainText("درخواست حذف");
  await expect(obs.filter({ hasText: "121" }).getByTestId("ts-obs-exclude")).toHaveCount(0); // the observer never decides

  const a = await who("enga", browser);
  await go(a.page, studyUrl, "time-page");
  await a.page.getByTestId("ts-obs-row").filter({ hasText: "121" }).getByTestId("ts-obs-exclude").click();
  const xd = a.page.getByTestId("ts-decide-dialog");
  await xd.getByTestId("reason-input").fill(`ناهنجاری تأیید شد (${SYN_LABEL})`);
  await xd.getByTestId("reason-submit").click();
  await expect(xd).toBeHidden();
  await expect(a.page.getByTestId("ts-obs-row").filter({ hasText: "121" }).getByTestId("ts-obs-exclusion")).toContainText("حذف از تحلیل (تأییدشده)");

  await go(p, studyUrl, "time-page");
  await expect(p.getByTestId("ts-eval-counts")).toContainText("حذف‌شده ۱");
  await expect(p.getByTestId("ts-candidate")).toContainText("زمان پایه (میانه، بدون فرجه)");
  // DEC-011 item 1: one valid measurement without an operator number - the rule is not met
  await expect(p.getByTestId("ts-sampling")).toContainText("نمونه کافی نیست");
  await p.getByTestId("ts-close").click();
  await expect(p.getByTestId("ts-status")).toContainText("بسته‌شده");
  await p.getByTestId("ts-std-draft").click();
  const sd = p.getByTestId("ts-std-dialog");
  await sd.getByTestId("std-method").fill("SYN_METHOD");
  await sd.getByTestId("std-allowance").selectOption("SEATED");
  await sd.getByTestId("std-basis").selectOption("ESTIMATE"); // the sample misses the rule: only an estimate
  await sd.getByTestId("std-reason").fill(`پیش‌نویس ساختگی (${SYN_LABEL})`);
  await sd.getByTestId("std-submit").click();
  await expect(sd).toBeHidden();
  await expect(p.getByTestId("ts-std-row")).toHaveCount(1);
  await expect(p.getByTestId("ts-std-basis").first()).toContainText("تخمین");
  await expect(p.getByTestId("ts-std-estimate").first()).toContainText("هرگز تعهد تحویل قطعی نمی‌سازد");
  // the engineer neither approves (head of engineering) nor publishes (planning, matrix v6.3)
  await expect(p.getByTestId("ts-std-approve")).toHaveCount(0);
  await expect(p.getByTestId("ts-std-publish")).toHaveCount(0);
  await expect(p.getByTestId("ts-resolution")).toContainText("استاندارد منتشرشده ندارد");
  await expectNoAxeViolations(p);
  await shots4(p, "page16-time-study", async () => {
    await expect(p.getByTestId("ts-evaluation")).toBeVisible();
  });
});

test("release (page 17, DEC-075) by an approver who is not the maker; production sheet preview and issue by Planning (pages 5 / 6)", async ({ browser }) => {
  // the package maker (engineering officer) cannot release
  const e = (await who("eng", browser)).page;
  await go(e, `/engineering/packages/${seed.release_package_id}`, "package-page");
  await expect(e.getByTestId("pkg-release")).toBeDisabled();

  const a = await who("enga", browser);
  const p = a.page;
  await go(p, `/engineering/packages/${seed.release_package_id}`, "package-page");
  await expect(p.getByTestId("pkg-bom-row")).toContainText("تأییدشده (هنگام آزادسازی ثابت می‌شود)");
  await expect(p.getByTestId("pkg-opc-row")).toContainText("تأییدشده (هنگام آزادسازی ثابت می‌شود)");
  await p.getByTestId("pkg-release").click();
  await answerStepUp(p, a.totp, 2500);
  await expect(p.getByTestId("pkg-status")).toContainText("آزادشده");
  await expect(p.getByTestId("pkg-bom-row")).toContainText("ثابت‌شده در آزادسازی");
  await expect(p.getByTestId("pkg-pinned-bom").first()).toBeVisible();
  await expectNoAxeViolations(p);
  await shots4(p, "page17-package-released", async () => {
    await expect(p.getByTestId("pkg-manifest")).toBeVisible();
  });

  const po = await who("po", browser);
  const q = po.page;
  await go(q, "/engineering/production-sheets", "sheet-page");
  await expect(q.getByTestId("sheet-print")).toBeDisabled();
  await expect(q.getByTestId("sheet-no-pdf")).toContainText("PDF");
  const search = q.getByTestId("sheet-serial-q");
  if (await search.count()) await search.fill(seed.release_serial_number);
  await expect(q.getByTestId("sheet-serial").locator(`option[value="${seed.release_serial_id}"]`)).toHaveCount(1, { timeout: 15_000 });
  await q.getByTestId("sheet-serial").selectOption(seed.release_serial_id);
  await q.getByTestId("sheet-form-code").fill("PRD-SYN-E2E");
  await q.getByTestId("sheet-preview").click();
  await expect(q.getByTestId("sheet-issuable")).toContainText("قابل صدور");
  await q.getByTestId("sheet-issue-btn").click();
  await expect(q).toHaveURL(/#\/engineering\/production-sheets\/[0-9a-f-]{36}$/);
  await expect(q.getByTestId("sheet-status")).toContainText("صادرشده");
  await expect(q.getByTestId("sheet-verified")).toContainText("معتبر");
  await expect(q.getByTestId("sheet-mat-row")).toHaveCount(1);
  // REV-0805: the issued sheet is a snapshot. A live change after issue (a new contract-number reference of the order)
  // shows only in the «مقدار فعلی» group, never under «از تصویر سریال»; the head's brand / order date come from the
  // snapshot's order version and the representative is marked as current data
  const contractNo = addContractRefAfterIssue(seed.release_serial_id, RUN);
  await q.reload();
  await expect(q.getByTestId("sheet-order-live")).toContainText(contractNo, { timeout: 15_000 });
  await expect(q.getByTestId("sheet-order-snapshot")).not.toContainText(contractNo);
  await expect(q.getByTestId("sheet-order-snapshot")).not.toContainText("شماره قرارداد");
  await expect(q.getByTestId("sheet-order-live-head")).toContainText("خارج از تصویر سریال و هش");
  await expect(q.getByTestId("sheet-order-live").getByTestId("sheet-live")).toHaveCount(4);
  // REV-0812: the cut quantity has no source yet (PHASE_05): «نامشخص» without the «(فعلی)» marker
  await expect(q.getByTestId("sheet-cut-qty")).toContainText("نامشخص");
  // REV-0813: the brand name is marked current exactly when a name is shown (the version image holds the ID only)
  const brandCell = q.getByTestId("sheet-head-brand");
  await expect(brandCell).not.toContainText("…");
  await expect(brandCell.getByTestId("sheet-live")).toHaveCount((await brandCell.innerText()).includes("ثبت نشده") ? 0 : 1);
  await expect(q.getByTestId("sheet-order-snapshot-head")).toContainText("از تصویر سریال");
  await expect(q.getByTestId("sheet-head-order-date")).toContainText(/۱۴۰۸|1408/); // ORDER_DATE of the synthetic order version
  await expect(q.getByTestId("sheet-head-order-date").getByTestId("sheet-live")).toHaveCount(0);
  const rep = q.getByTestId("sheet-head-rep");
  await expect(rep.getByTestId("sheet-live")).toContainText("فعلی");
  await expect(rep.getByTestId("sheet-live")).toHaveAttribute("title", /مقدار فعلی/);
  await expect(rep).toContainText(/نماینده ساختگی|پنهان/); // the live name (or the server mask for viewers)
  await expect(q.getByTestId("sheet-head-source")).toContainText("تاریخ و شناسه برند از نسخه");
  await expect(q.getByTestId("sheet-verified")).toContainText("معتبر");
  await expectNoAxeViolations(q);
  // REV-0807: on a phone every sheet value is readable in full: it fits, or it has its full text as title and a
  // «نمایش کامل» button that opens it in place (the opened value is not clipped)
  // (after the axe check: the viewport switch must not overlap it)
  await q.setViewportSize({ width: 390, height: 844 });
  await expect(rep).toBeVisible();
  const valueStates = () =>
    q.locator(".p4val").evaluateAll((els) =>
      els.map((e) => ({ text: e.textContent, cut: e.scrollWidth > e.clientWidth + 1, title: !!e.getAttribute("title"), more: !!e.parentElement?.querySelector('[data-testid="sheet-val-more"]') })),
    );
  await expect.poll(async () => (await valueStates()).filter((v) => v.cut && (!v.title || !v.more))).toEqual([]);
  const more = q.getByTestId("sheet-val-more");
  expect(await more.count()).toBeGreaterThan(0);
  const opened = more.first();
  await opened.click();
  await expect(opened).toHaveAttribute("aria-expanded", "true");
  const openVal = q.locator(".p4val--open").first();
  await expect(openVal).toBeVisible();
  expect(await openVal.evaluate((e) => e.scrollWidth <= e.clientWidth + 1 && getComputedStyle(e).whiteSpace !== "nowrap")).toBe(true);
  await opened.click();
  await expect(opened).toHaveAttribute("aria-expanded", "false");
  await q.setViewportSize({ width: 1440, height: 900 });
  await shots4(q, "page05-prd-form", async () => {
    await expect(q.getByTestId("sheet-materials")).toBeVisible();
  });
  await q.getByTestId("tab-cut").click();
  await expect(q.getByTestId("sheet-cut-row")).toHaveCount(1);
  await shots4(q, "page06-listgh", async () => {
    await expect(q.getByTestId("sheet-cut")).toBeVisible();
  });
});

test("materials: alias proposed by the engineer and approved by another person (MFA); match is a suggestion only", async ({ browser }) => {
  const eng = await who("eng", browser);
  const p = eng.page;
  await go(p, "/engineering/materials", "materials-page");
  await p.getByTestId("mat-search").fill(`SYN-A-${RUN.toUpperCase()}`);
  await expect(p.getByTestId("mat-row")).toHaveCount(1);
  const alias = `astar-e syn ${RUN}`;
  await p.getByTestId("alias-new").click();
  const dd = p.getByTestId("alias-dialog");
  await dd.getByTestId("alias-text").fill(alias);
  await dd.getByTestId("alias-material").selectOption(seed.material_b);
  await dd.getByTestId("alias-reason").fill(`فینگلیش رایج انبار (${SYN_LABEL})`);
  await dd.getByTestId("alias-submit").click();
  await expect(dd).toBeHidden();
  await expect(p.getByTestId("alias-row").filter({ hasText: alias })).toHaveCount(1);
  await expect(p.getByTestId("alias-row").filter({ hasText: alias }).getByTestId("alias-approve")).toHaveCount(0);
  await expectNoAxeViolations(p);
  await shots4(p, "materials-aliases", async () => {
    await expect(p.getByTestId("alias-panel")).toBeVisible();
  });

  const a = await who("enga", browser);
  await go(a.page, "/engineering/materials", "materials-page");
  await a.page.getByTestId("alias-row").filter({ hasText: alias }).getByTestId("alias-approve").click();
  await answerStepUp(a.page, a.totp, 2500);
  await expect(a.page.getByTestId("alias-row").filter({ hasText: alias })).toHaveCount(0); // left the PROPOSED filter
  await a.page.getByTestId("match-text").fill(alias);
  await a.page.getByTestId("match-run").click();
  await expect(a.page.getByTestId("match-rows")).toContainText(seed.material_b_name.slice(0, 10));
});

test("denied roles: viewer reads without actions, employee is forbidden, the server refuses both", async ({ browser }) => {
  const v = await who("viewer", browser);
  const p = v.page;
  await go(p, bomUrl, "bom-page");
  await expect(p.getByTestId("bom-add-line")).toBeDisabled();
  await expect(p.getByTestId("bom-submit")).toHaveCount(0);
  await expect(p.getByTestId("bom-new")).toHaveCount(0);
  await go(p, opcUrl, "opc-page");
  await expect(p.getByTestId("opc-add-op")).toBeDisabled();
  await expect(p.getByTestId("opc-approve")).toHaveCount(0);
  await go(p, "/engineering/production-sheets", "sheet-page");
  await expect(p.getByTestId("sheet-issue-btn")).toBeDisabled();
  await shots4(p, "page15-bom-viewer", async () => {
    await go(p, bomUrl, "bom-page");
  });
  // DEC-152 UAT: the write carries the session's CSRF token, so the 403 is the permission check (ACCESS_DENIED for
  // the missing engineering.bom.manage), never a CSRF refusal
  const csrf = (await p.context().cookies()).find((c) => c.name === "csrftoken")?.value;
  expect(csrf, "the signed-in viewer has a CSRF cookie").toBeTruthy();
  const write = await p.request.post("/api/v1/engineering/boms", {
    data: { style_revision_id: seed.style_revision_id, origin: "MANUAL" },
    headers: { "Idempotency-Key": crypto.randomUUID(), "X-CSRFToken": csrf ?? "" },
  });
  expect(write.status()).toBe(403);
  expect(((await write.json()) as { code?: string }).code).toBe("ACCESS_DENIED");

  const e = await who("emp", browser);
  const q = e.page;
  await expect(q.getByTestId("main-nav")).not.toContainText("ساختار مواد");
  for (const [hash, id] of [["/engineering/bom", "bom-page"], ["/engineering/opc", "opc-page"], ["/engineering/time-studies", "time-page"], ["/engineering/production-sheets", "sheet-page"]] as const) {
    await go(q, hash, id);
    await expect(q.getByTestId("state-forbidden").first()).toBeVisible();
  }
  await shots4(q, "forbidden-employee-bom", async () => {
    await go(q, "/engineering/bom", "bom-page");
    await expect(q.getByTestId("state-forbidden").first()).toBeVisible();
  });
  const res = await q.request.get("/api/v1/engineering/boms");
  expect(res.status()).toBe(403);
});

test("keyboard: BOM tree nodes, scrollable table and dialog (Escape) without the mouse", async ({ browser }) => {
  const p = (await who("eng", browser)).page;
  await go(p, bomUrl, "bom-page");
  // the tree nodes are buttons: focus one, toggle the filter with Enter
  const part = p.getByTestId("bom-node").nth(1);
  await part.focus();
  await p.keyboard.press("Enter");
  await expect(part).toHaveAttribute("aria-pressed", "true");
  await expect(p.getByTestId("bom-all-nodes")).toBeVisible();
  await p.keyboard.press("Space");
  await expect(part).toHaveAttribute("aria-pressed", "false");
  // Tab reaches the scrollable table region
  let reached = false;
  for (let i = 0; i < 25 && !reached; i++) {
    await p.keyboard.press("Tab");
    reached = await p.evaluate(() => document.activeElement?.classList.contains("p3tablewrap") ?? false);
  }
  expect(reached).toBe(true);
  // a dialog opens with Enter and closes with Escape
  await p.getByTestId("bom-new").focus();
  await p.keyboard.press("Enter");
  await expect(p.getByTestId("bom-new-dialog")).toBeVisible();
  await p.keyboard.press("Escape");
  await expect(p.getByTestId("bom-new-dialog")).toBeHidden();
});
