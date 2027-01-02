// REV-1112 (PHASE_04 / DEC-011): the signed time-study method sheet end to end against the real stack
// (scripts/e2e.sh: Django runserver + throw-away PostgreSQL DB + Vite proxy). No API mocking. Synthetic people and
// catalogue come from the PHASE_04 console seed (phase04-helpers.ts); the approved OPC route the study measures is
// built on the console through the 04.3 engine (maker != approver), as the seed does for the release scenario.
// Everything else runs in the UI with distinct people:
//   policy: the signed sheet registered + submitted by the engineer, approved by the head of engineering (MFA)
//   study A: 3 measurements from only 2 operators -> a MEASURED draft is REFUSED with its Persian reason
//   study B: 3 measurements from 3 operators -> verdict met, MEASURED draft with an allowance class (standing 7%)
//   approve by engineering_approver (MFA); production_manager sees no publish and the server refuses him;
//   publish by planning_manager (MFA); re-study flagged with a cause; material is not offered (and refused by the API)
//   screenshots 1440/1180/768/390 of each page state, no horizontal overflow at any width (shots4).
import { expect, test, type Page } from "@playwright/test";

import { answerStepUp, expectNoAxeViolations, SYN_LABEL } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { py, seedPhase04, shots4, type Seed4, type Who4 } from "./phase04-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(420_000);

const RUN = Date.now().toString(36).slice(-5);
let seed: Seed4;
let opcRevisionId = "";
const s: Partial<Record<Who4, Session>> = {};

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

/** datetime-local value `minutesAgo` minutes before now in Asia/Tehran (UTC+03:30, no DST), to the minute. */
function localAgo(minutesAgo: number, now = Date.now()): string {
  return new Date(now - minutesAgo * 60_000 + 3.5 * 3_600_000).toISOString().slice(0, 16);
}

/** An APPROVED OPC revision (one MANUAL operation, one person) for the seeded style revision: maker eng, approver
 * enga2 (04.3 engine use cases; the OPC UI itself is covered by phase04.spec.ts OPC-01). Prints only ids. */
function approvedOpc(): string {
  return JSON.parse(
    py(
      `
import json
from platform_core.devtools.engine_fixtures import caller
from platform_core.engineering import opc
from platform_core.engineering.opc_models import OpcRevision
from platform_core.identity.models import User
eng = caller(User.objects.get(pk="${seed.people.eng.user_id}"))
enga2 = caller(User.objects.get(pk="${seed.people.enga2.user_id}"))
o = opc.create_opc_revision(eng, style_revision_id="${seed.style_revision_id}")
opc.add_operation(eng, o.pk, expected_version=o.row_version, seq_label="10", title_fa="دوخت ساختگی ${RUN} (محیط آزمایشی — داده ساختگی)", op_kind="MANUAL", max_persons=1)
o = opc.submit_opc_revision(eng, o.pk, expected_version=OpcRevision.objects.get(pk=o.pk).row_version)
o = opc.decide_opc_revision(enga2, o.pk, approve=True, expected_version=o.row_version)
print("P4OPC:" + json.dumps(str(o.pk)))
`,
      "P4OPC",
    ),
  ) as string;
}

/** Plans a study from the OPC operation, starts it and records one observation per [minutesAgo, operator_no, person s]. */
async function studyWith(p: Page, purpose: string, rows: readonly (readonly [number, string, string])[]): Promise<string> {
  await go(p, `/engineering/opc/${opcRevisionId}`, "opc-page");
  await p.getByTestId("opc-op-row").first().getByTestId("opc-op-study").click();
  const pd = p.getByTestId("ts-plan-dialog");
  await expect(pd.getByTestId("ts-operation")).not.toHaveValue("");
  await pd.getByTestId("ts-purpose").fill(`${purpose} ${RUN} (${SYN_LABEL})`);
  await pd.getByTestId("ts-plan-submit").click();
  await expect(pd).toBeHidden();
  await expect(p).toHaveURL(/#\/engineering\/time-studies\/[0-9a-f-]{36}$/);
  const url = hashOf(p.url());
  await p.getByTestId("ts-start").click();
  await expect(p.getByTestId("ts-status")).toContainText("در حال ثبت مشاهده");
  for (const [ago, operator, person] of rows) {
    await p.getByTestId("ts-record").click();
    const od = p.getByTestId("ts-obs-dialog");
    await od.getByTestId("obs-start").fill(localAgo(ago));
    await od.getByTestId("obs-end").fill(localAgo(ago - 5));
    await od.getByTestId("obs-person").fill(person);
    await od.getByTestId("obs-qin").fill("1");
    await od.getByTestId("obs-qgood").fill("1");
    await od.getByTestId("obs-operator").fill(operator);
    await od.getByTestId("obs-submit").click();
    await expect(od).toBeHidden();
  }
  await expect(p.getByTestId("ts-obs-row")).toHaveCount(rows.length);
  return url;
}

async function draftStandard(p: Page, allowance: string, basis: "MEASURED" | "ESTIMATE"): Promise<ReturnType<Page["getByTestId"]>> {
  await p.getByTestId("ts-std-draft").click();
  const sd = p.getByTestId("ts-std-dialog");
  await sd.getByTestId("std-method").fill("SYN_METHOD");
  await sd.getByTestId("std-allowance").selectOption(allowance);
  await sd.getByTestId("std-basis").selectOption(basis);
  await sd.getByTestId("std-reason").fill(`پیش‌نویس ساختگی ${RUN} (${SYN_LABEL})`);
  await sd.getByTestId("std-submit").click();
  return sd;
}

/** The standard of this run's operation as the API returns it (id + row version for the direct server checks). */
async function standardRow(p: Page): Promise<{ time_standard_id: string; row_version: number; status: string; revalidation_required: boolean }> {
  const r = await p.request.get(`/api/v1/engineering/time-standards?style_revision_id=${seed.style_revision_id}&page_size=100`);
  expect(r.status()).toBe(200);
  const items = ((await r.json()) as { items: { time_standard_id: string; row_version: number; status: string; revalidation_required: boolean }[] }).items;
  expect(items).toHaveLength(1);
  const [only] = items;
  if (!only) throw new Error("no time standard for this run");
  return only;
}

async function csrfOf(p: Page): Promise<string> {
  const csrf = (await p.context().cookies()).find((c) => c.name === "csrftoken")?.value;
  expect(csrf, "signed-in session has a CSRF cookie").toBeTruthy();
  return csrf ?? "";
}

test.beforeAll(() => {
  seed = seedPhase04(RUN);
  opcRevisionId = approvedOpc();
});

test.afterAll(async () => {
  for (const x of Object.values(s)) await x.ctx.close();
});

test("DEC-011: signed policy, 3-operator sample, allowance, approve (engineering), publish (planning, not production), re-study cause", async ({ browser }) => {
  const eng = await who("eng", browser);
  const p = eng.page;

  // ---- study A: 3 valid measurements but only 2 operators (DEC-011 item 1 not met)
  const studyA = await studyWith(p, "مطالعه ساختگی دو اپراتور", [[150, "1", "118"], [140, "1", "121"], [130, "2", "119"]]);
  await expect(p.getByTestId("ts-sampling")).toContainText("نمونه کافی نیست");
  await expect(p.getByTestId("ts-sampling-shortfall")).toBeVisible();

  // ---- the signed method sheet: registered + submitted by the engineer (policy box on the study page)
  await expect(p.getByTestId("ts-policy-none")).toBeVisible();
  await p.getByTestId("ts-policy-reason").fill(`ثبت برگه امضاشده DEC-011 (${SYN_LABEL})`);
  await p.getByTestId("ts-policy-create").click();
  await expect(p.getByTestId("ts-policy-open-status")).toContainText("پیش‌نویس");
  await expect(p.getByTestId("ts-policy-approve")).toHaveCount(0); // the maker never approves
  await p.getByTestId("ts-policy-submit").click();
  await expect(p.getByTestId("ts-policy-open-status")).toContainText("ارسال برای تأیید");
  await expect(p.getByTestId("ts-policy-approve")).toHaveCount(0);
  await shots4(p, "dec011-policy-submitted", async () => {
    await expect(p.getByTestId("ts-policy-open-status")).toBeVisible();
  });

  // approved by the head of engineering (another person, MFA)
  const a = await who("enga", browser);
  await go(a.page, studyA, "time-page");
  await a.page.getByTestId("ts-policy-approve").click();
  await answerStepUp(a.page, a.totp, 5000);
  await expect(a.page.getByTestId("ts-policy-status")).toContainText("تأییدشده");
  await expect(a.page.getByTestId("ts-policy")).toContainText("DEC-011");
  await expect(a.page.getByTestId("ts-policy-none")).toHaveCount(0);

  // ---- study A closed: a MEASURED draft is refused with the Persian reason, nothing is stored
  await go(p, studyA, "time-page");
  await p.getByTestId("ts-close").click();
  await expect(p.getByTestId("ts-status")).toContainText("بسته‌شده");
  const refused = await draftStandard(p, "SEATED", "MEASURED");
  await expect(refused.getByTestId("action-error")).toContainText("حداقل ۳ اندازه‌گیری معتبر از ۳ اپراتور مختلف لازم است");
  await expect(refused.getByTestId("action-error-code")).toHaveText("STATE_TRANSITION_NOT_ALLOWED"); // reason SAMPLE_RULE_NOT_MET
  await shots4(p, "dec011-draft-refused-2-operators", async () => {
    await expect(refused.getByTestId("action-error")).toBeVisible();
  });
  await p.keyboard.press("Escape");
  await expect(refused).toBeHidden();
  await expect(p.getByTestId("ts-std-row")).toHaveCount(0);

  // ---- study B: 3 measurements from 3 different operators -> the rule is met
  const studyB = await studyWith(p, "مطالعه ساختگی سه اپراتور", [[120, "1", "118"], [110, "2", "121"], [100, "3", "119"]]);
  await expect(p.getByTestId("ts-sampling")).not.toContainText("نمونه کافی نیست");
  await expect(p.getByTestId("ts-candidate")).toContainText("زمان پایه (میانه، بدون فرجه)");
  await shots4(p, "dec011-study-3-operators", async () => {
    await expect(p.getByTestId("ts-evaluation")).toBeVisible();
  });
  await p.getByTestId("ts-close").click();
  await expect(p.getByTestId("ts-status")).toContainText("بسته‌شده");
  const sd = await draftStandard(p, "STANDING", "MEASURED");
  await expect(sd).toBeHidden();
  const row = p.getByTestId("ts-std-row");
  await expect(row).toHaveCount(1);
  await expect(row.getByTestId("ts-std-status")).toContainText("پیش‌نویس");
  await expect(row.getByTestId("ts-std-basis")).not.toContainText("تخمین");
  await expect(row.getByTestId("ts-std-allowance")).toContainText("کار ایستاده");
  await expect(row.getByTestId("ts-std-allowance")).toContainText("۷٪");
  await row.getByTestId("ts-std-submit").click();
  await expect(row.getByTestId("ts-std-status")).toContainText("در بررسی");
  await expect(row.getByTestId("ts-std-approve")).toHaveCount(0);
  await expect(row.getByTestId("ts-std-publish")).toHaveCount(0);

  // ---- approve: engineering_approver (MFA)
  await go(a.page, studyB, "time-page");
  const arow = a.page.getByTestId("ts-std-row");
  await expect(arow.getByTestId("ts-std-approve")).toBeEnabled();
  await arow.getByTestId("ts-std-approve").click();
  await answerStepUp(a.page, a.totp, 5000);
  await expect(arow.getByTestId("ts-std-status")).toContainText("تأییدشده (منتشرنشده)");
  await expect(arow.getByTestId("ts-std-publish")).toHaveCount(0); // the approver does not publish
  await shots4(a.page, "dec011-standard-approved", async () => {
    await expect(a.page.getByTestId("ts-std-row")).toBeVisible();
  });

  // ---- production_manager: no publish action, and the server refuses the publication (matrix v6.3)
  const pm = await who("pm", browser);
  await go(pm.page, studyB, "time-page");
  await expect(pm.page.getByTestId("ts-std-row").getByTestId("ts-std-status")).toContainText("تأییدشده (منتشرنشده)");
  await expect(pm.page.getByTestId("ts-std-publish")).toHaveCount(0);
  const before = await standardRow(pm.page);
  const denied = await pm.page.request.post(`/api/v1/engineering/time-standards/${before.time_standard_id}/publish`, {
    data: {},
    headers: { "Idempotency-Key": crypto.randomUUID(), "X-CSRFToken": await csrfOf(pm.page), "If-Match": `"${String(before.row_version)}"` },
  });
  expect(denied.status()).toBe(403);
  expect(((await denied.json()) as { code?: string }).code).toBe("ACCESS_DENIED");
  expect((await standardRow(pm.page)).status).toBe("APPROVED");

  // ---- publish: planning_manager (MFA)
  const plm = await who("plm", browser);
  await go(plm.page, studyB, "time-page");
  const prow = plm.page.getByTestId("ts-std-row");
  await prow.getByTestId("ts-std-publish").click();
  await answerStepUp(plm.page, plm.totp, 5000);
  await expect(prow.getByTestId("ts-std-status")).toContainText("منتشرشده");
  await expect(plm.page.getByTestId("ts-resolution")).toContainText("منتشرشده");
  await expect(plm.page.getByTestId("ts-resolution")).not.toContainText("استاندارد منتشرشده ندارد");
  await expect(prow.getByTestId("ts-std-restudy-open")).toHaveCount(0); // planning does not flag re-studies
  await expectNoAxeViolations(plm.page);
  await shots4(plm.page, "dec011-standard-published", async () => {
    await expect(plm.page.getByTestId("ts-std-row")).toBeVisible();
  });

  // ---- re-study: the head of engineering flags it with a cause; material is not a cause
  await go(a.page, studyB, "time-page");
  await arow.getByTestId("ts-std-restudy-open").click();
  const rd = a.page.getByTestId("ts-restudy-dialog");
  const cause = rd.getByTestId("restudy-cause");
  const values = await cause.locator("option").evaluateAll((os) => os.map((o) => (o as HTMLOptionElement).value));
  expect(values).toEqual(["", "MACHINE_OR_TOOL", "METHOD", "PERSON_COUNT", "PART_SHAPE"]);
  expect(values).not.toContain("MATERIAL");
  await expect(cause).not.toContainText("مواد");
  await expect(rd.getByTestId("restudy-submit")).toBeDisabled(); // no cause chosen yet
  await cause.selectOption("METHOD");
  await rd.getByTestId("restudy-reason").fill(`روش دوخت عوض شد (${SYN_LABEL})`);
  await shots4(a.page, "dec011-restudy-dialog", async () => {
    await expect(rd).toBeVisible();
  });
  await rd.getByTestId("restudy-submit").click();
  await answerStepUp(a.page, a.totp, 5000);
  await expect(rd).toBeHidden();
  await expect(arow.getByTestId("ts-std-restudy")).toContainText("نیاز به مطالعه دوباره");
  await expect(arow.getByTestId("ts-std-restudy")).toContainText("تغییر روش کار");
  await expect(arow.getByTestId("ts-std-restudy-open")).toHaveCount(0);
  await shots4(a.page, "dec011-restudy-flagged", async () => {
    await expect(a.page.getByTestId("ts-std-restudy")).toBeVisible();
  });

  // the server refuses MATERIAL as a cause too (DEC-011 item 8), whatever the UI offers
  const flagged = await standardRow(a.page);
  expect(flagged.revalidation_required).toBe(true);
  const material = await a.page.request.post(`/api/v1/engineering/time-standards/${flagged.time_standard_id}/revalidation`, {
    data: { cause: "MATERIAL", reason: `فقط جنس چرم عوض شد (${SYN_LABEL})` },
    headers: { "Idempotency-Key": crypto.randomUUID(), "X-CSRFToken": await csrfOf(a.page), "If-Match": `"${String(flagged.row_version)}"` },
  });
  expect(material.status()).toBe(400);
  const body = (await material.json()) as { code?: string; errors?: { field: string; code: string }[] };
  expect(body.code).toBe("VALIDATION_FAILED");
  expect(body.errors).toContainEqual(expect.objectContaining({ field: "cause", code: "MATERIAL_CHANGE_NEEDS_NO_RESTUDY" }));
});

// DEC-011 item 6 (matrix v6.4, 0064): a style time group made by the engineer from the seeded styles (each has an
// OPC revision), submitted, invisible to the maker as an approval, approved by the head of engineering (MFA); the
// planning manager only reads it. The reuse itself (same operation code, no re-study cause) is proven by the API
// flow test (test_phase04_style_time_groups.py) and its label by the Vitest case; this run stays on the UI rights.
test("DEC-011 item 6: style time group made by engineering, approved by the head of engineering (MFA), read by planning", async ({ browser }) => {
  const eng = await who("eng", browser);
  const p = eng.page;
  await go(p, "/engineering/time-studies", "time-page");
  await expect(p.getByTestId("ts-groups-rule")).toContainText("زمان استاندارد گروه");
  await p.getByTestId("ts-group-new").click();
  const dlg = p.getByTestId("ts-group-dialog");
  await dlg.getByTestId("ts-group-code").fill(`grp-${RUN}`);
  await dlg.getByTestId("ts-group-name").fill(`گروه ساختگی ${RUN} (${SYN_LABEL})`);
  const boxes = dlg.getByTestId("ts-group-style");
  await expect(boxes.nth(1)).toBeVisible({ timeout: 30_000 });
  await boxes.nth(0).check();
  await expect(dlg.getByTestId("ts-group-create")).toBeDisabled(); // one style is not a group
  await boxes.nth(1).check();
  await shots4(p, "dec011-group-dialog", async () => {
    await expect(dlg).toBeVisible();
  });
  await dlg.getByTestId("ts-group-create").click();
  await expect(dlg).toBeHidden();
  const row = p.getByTestId("ts-group-row").filter({ hasText: `GRP-${RUN.toUpperCase()}` });
  await expect(row.getByTestId("ts-group-status")).toContainText("پیش‌نویس");
  await row.getByTestId("ts-group-submit").click();
  await expect(row.getByTestId("ts-group-status")).toContainText("ارسال برای تأیید");
  await expect(row.getByTestId("ts-group-approve")).toHaveCount(0); // the engineer has no approval right

  const a = await who("enga", browser);
  await go(a.page, "/engineering/time-studies", "time-page");
  const arow = a.page.getByTestId("ts-group-row").filter({ hasText: `GRP-${RUN.toUpperCase()}` });
  await arow.getByTestId("ts-group-approve").click();
  await answerStepUp(a.page, a.totp, 5000);
  await expect(arow.getByTestId("ts-group-status")).toContainText("تأییدشده");
  await expectNoAxeViolations(a.page);
  await shots4(a.page, "dec011-group-approved", async () => {
    await expect(arow).toBeVisible();
  });

  const plm = await who("plm", browser);
  await go(plm.page, "/engineering/time-studies", "time-page");
  const prow = plm.page.getByTestId("ts-group-row").filter({ hasText: `GRP-${RUN.toUpperCase()}` });
  await expect(prow.getByTestId("ts-group-status")).toContainText("تأییدشده");
  await expect(plm.page.getByTestId("ts-group-new")).toHaveCount(0);
});
