// PHASE_07 / 07.4 E2E of page 28: a count two lines confirmed and that was wrong (packet part 4, question 9, provisional),
// against the real stack: received, partly used, sent back, counted again, received anew. Synthetic data only.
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

/** Python: people and places of the seed, and the doubles for Quality and Warehouse (as in phase07-seed.ts). */
const floor = (code: string) => python7(`
import uuid
from platform_core.devtools.engine_fixtures import caller
from platform_core.identity.models import User
from platform_core.production import batches, floor, ports, transfers
from platform_core.production.models import BatchOperation, WorkBatch
from platform_core.production.start import Hold
def who(pk): return caller(User.objects.get(pk=pk))
op, sup, op2, pm = (who(x) for x in ("${seed.people.op.user_id}", "${seed.people.sup.user_id}", "${seed.people.op2.user_id}", "${seed.people.pm.user_id}"))
def key(): return f"syn-{uuid.uuid4()}"
b = WorkBatch.objects.get(pk="${seed.w7.second_batch_id}")
rows = {o.opc_operation.seq_label: o.pk for o in BatchOperation.objects.filter(work_batch=b).select_related("opc_operation")}
class Goods:
    def quality_hold_state(self, caller, **of): return Hold.CLEAR
    def material_accepted(self, work_batch_id): return True
    def lots(self, work_batch_id): return []
    def open_returns(self, work_order_id): return False
g = Goods()
with ports.connected(ports.Ports(quality=g, material=g)):
${code.split("\n").map((l) => `    ${l}`).join("\n")}
`);

test.beforeAll(() => {
  seed = seedPhase07(Date.now().toString(36).slice(-5));
  floor(`batches.assign_batch_line(pm, b.pk, line_id="${seed.w7.other_line_id}", batch_operation_ids=[rows["20"], rows["30"], rows["40"]], expected_version=b.row_version, reason="دلیل ساختگی آزمون")
a = floor.start_operation(op, rows["10"], idempotency_key=key())
floor.record_output(op, a.pk, good_qty=2, idempotency_key=key())
transfers.propose_transfer(sup, b.pk, to_line_id="${seed.w7.other_line_id}", qty=2, idempotency_key=key())`);
});
test.afterAll(async () => { for (const x of Object.values(s)) await x.ctx.close(); });

test("the receiving line counts what the other line handed over", async ({ browser }) => {
  const p = await who("sup2", browser);
  await go7(p, URL28, "supervisor-page");
  await p.getByTestId("shift-open").click();
  await p.getByTestId("step-go").click();
  await saved(p, "شیفت امروز باز شد");
  await expect(p.getByTestId("alerts")).toContainText("۲ دست کامل تحویل داده است");
  await p.getByTestId("transfer-receive-open").click();
  await p.getByTestId("count-qty").fill("۲");
  await p.getByTestId("step-go").click();
  await saved(p, "۲ دست تحویل گرفته شد");
  await expect(p.getByTestId("transfer-receive-open")).toHaveCount(0);
});

test("one is used; the wrong count goes back with a reason: two taps are one request, only the unused one returns", async ({ browser }) => {
  floor(`a = floor.start_operation(op2, rows["20"], idempotency_key=key())
floor.record_output(op2, a.pk, good_qty=1, idempotency_key=key())`);
  const p = await who("sup2", browser);
  await go7(p, URL28, "supervisor-page");
  const w = writes(p);
  await p.getByTestId("fix-open").click();
  await p.getByTestId("sendback-open").click();
  await p.getByTestId("sendback-option").first().check();
  await expect(p.getByTestId("step-go")).toBeDisabled();
  await p.getByTestId("reason-input").fill("دلیل ساختگی آزمون");
  await expectNoAxeViolations(p);
  await shots7(p, "28-send-back");
  await p.getByTestId("step-go").dblclick();
  await saved(p, "۱ دست از ۲ دست برگشت");
  expect(w).toHaveLength(1);
});

test("the sender reads why, counts again and hands over; the receiver counts anew", async ({ browser }) => {
  const p = await who("sup", browser);
  await go7(p, URL28, "supervisor-page");
  await expect(p.getByTestId("alerts")).toContainText("دلیل ساختگی آزمون");
  await p.getByTestId("transfer-recount-open").click();
  await expect(p.getByTestId("count-first")).toContainText("۲ دست پذیرفته");
  await expect(p.getByTestId("count-back")).toContainText("۱ دست");
  await p.getByTestId("count-qty").fill("۲"); // one of the two was used and stays counted
  await p.getByTestId("step-go").click();
  await expect(p.getByTestId("count-dialog")).toContainText("از تعداد دست کامل بیشتر است");
  await p.getByTestId("count-qty").fill("۱");
  await expectNoAxeViolations(p);
  await shots7(p, "28-recount");
  await p.getByTestId("step-go").click();
  await saved(p, "شمارش تازه تحویل داده شد");
  await expect(p.getByTestId("transfer-recount-open")).toHaveCount(0);

  const r = await who("sup2", browser);
  await go7(r, URL28, "supervisor-page");
  await expect(r.getByTestId("alerts")).toContainText("پس از شمارش دوباره");
  await r.getByTestId("transfer-receive-open").click();
  await r.getByTestId("count-qty").fill("۱");
  await r.getByTestId("step-go").click();
  await saved(r, "۱ دست تحویل گرفته شد");
});
