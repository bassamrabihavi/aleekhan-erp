// PHASE_07 / 07.4 E2E of page 28: a stop of an earlier day that nobody recorded (packet part 4, question 10, provisional),
// against the real stack: the production manager records it, it is marked, and nothing lies over it. Synthetic data only.
import { expect, test, type Page } from "@playwright/test";

import { todayTehranIso, isoToJalaliInput } from "../src/lib/jalali";
import { expectNoAxeViolations } from "./phase01-helpers";
import { login, type Session } from "./phase02-helpers";
import { go7, seedPhase07, shots7, writes, type Seed7, type Who7 } from "./phase07-helpers";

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
