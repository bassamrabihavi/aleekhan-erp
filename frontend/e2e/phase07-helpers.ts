// Helpers of the PHASE_07 E2E suite (07.5): the synthetic shop floor of phase07-seed.ts with synthetic people syn.e2e7.*
// (an operator and a supervisor per line, the production manager, a management viewer, a quality inspector), enrolled in
// TOTP like PHASE_06, and the screenshots. scripts/e2e.sh sets E2E_P07_PORTS_FILE (e2e/phase07_server.py): the seed lists
// there the batches for which the test double of Quality and Warehouse answers.
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, type Page } from "@playwright/test";

import { SCREENSHOT_DIR, VIEWPORTS } from "./env";
import { SYN_PW_P2, type Person } from "./phase02-helpers";
import { world7Py, type World7 } from "./phase07-seed";

export const WHO7 = ["op", "sup", "op2", "sup2", "pm", "viewer", "qa"] as const;
export type Who7 = (typeof WHO7)[number];
export interface Seed7 {
  /** part of the codes of this run's lines */
  run: string;
  people: Record<Who7, Person>;
  w7: World7;
}

const backendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../backend");

const SEED = (run: string) => `
import base64, json, time
from urllib.parse import parse_qs, urlparse
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.identity import mfa, totp
f5.ensure_phase05_catalogue()
SYN = "(محیط آزمایشی — داده ساختگی)"
who = {k: person(username=f"syn.e2e7.{k}.${run}", display_name=f"{n} {SYN}", password="${SYN_PW_P2}") for k, n in (("op", "اپراتور ساختگی یک"), ("sup", "سرپرست ساختگی خط یک"), ("op2", "اپراتور ساختگی خط دو"), ("sup2", "سرپرست ساختگی خط دو"), ("pm", "مدیر تولید ساختگی"), ("viewer", "بیننده مدیریت ساختگی"), ("qa", "بازرس کیفیت ساختگی"))}
for k, role in (("pm", "production_manager"), ("viewer", "management_viewer"), ("qa", "qa_inspector")):
    give_role(who[k], role)
u_op, u_sup, u_op2, u_sup2 = (who[k] for k in ("op", "sup", "op2", "sup2"))
${world7Py(run, { op: "u_op", sup: "u_sup", otherOp: "u_op2", otherSup: "u_sup2" })}
people = {}
for k, u in who.items():
    c = caller(u)
    b32 = parse_qs(urlparse(mfa.start_enrolment(c).provisioning_uri).query)["secret"][0]
    secret = base64.b32decode(b32 + "=" * (-len(b32) % 8))
    for attempt in range(3):  # a step boundary between computing and checking the code is refused once
        try:
            mfa.confirm_enrolment(c, totp.totp(secret, time.time() - 30))
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(1)
    people[k] = {"username": u.username, "secret": b32, "user_id": str(u.pk)}
print("P7SEED:" + json.dumps({"people": people, "w7": world7}))
`;

/** Python in the running system's database: what happens at another place of the hall. Returns the text after `mark`. */
export function python7(code: string, mark?: string): string {
  const python = process.env.E2E_PYTHON;
  if (!python) throw new Error("run through scripts/e2e.sh");
  const r = spawnSync(python, ["manage.py", "shell", "-c", code], { cwd: backendDir, encoding: "utf8", env: process.env });
  if (r.status !== 0) throw new Error(`python7 failed (exit ${String(r.status)}): ${r.stderr.slice(-1500)}`);
  if (!mark) return "";
  const line = r.stdout.split(/\r?\n/).find((l) => l.startsWith(mark));
  if (!line) throw new Error(`python7 printed no ${mark}`);
  return line.slice(mark.length);
}

export function seedPhase07(run: string): Seed7 {
  const ports = process.env.E2E_P07_PORTS_FILE;
  if (!ports) throw new Error("E2E_P07_PORTS_FILE is not set: run through scripts/e2e.sh");
  const seed = { ...(JSON.parse(python7(SEED(run), "P7SEED:")) as Omit<Seed7, "run">), run };
  fs.writeFileSync(ports, JSON.stringify([seed.w7.batch_id, seed.w7.second_batch_id, seed.w7.other_batch_id]));
  return seed;
}

/** Opens a page of the shell and waits until it has its data. */
export async function go7(page: Page, hash: string, testId: string): Promise<void> {
  await page.goto(`/#${hash}`);
  await page.reload();
  await expect(page.getByTestId(testId).first()).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".state--loading")).toHaveCount(0, { timeout: 30_000 });
}

/** Full-page screenshots at the four widths (phase07-<name>-<size>.png); the page never scrolls sideways. */
export async function shots7(page: Page, name: string): Promise<void> {
  for (const vp of VIEWPORTS) {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await expect(page.locator(".state--loading")).toHaveCount(0);
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(400); // the side menu slides when the width changes
    expect(await page.evaluate(() => document.documentElement.scrollWidth), `phase07-${name} at ${String(vp.width)}`).toBeLessThanOrEqual(vp.width);
    await page.evaluate(() => { window.scrollTo(0, 0); });
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, `phase07-${name}-${vp.name}.png`), fullPage: true });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
}

/** Every POST of the page, with its key. */
export function writes(page: Page): { url: string; key: string }[] {
  const out: { url: string; key: string }[] = [];
  page.on("request", (r) => { if (r.method() !== "GET" && r.url().includes("/production/") && !r.url().endsWith("/command-outcome")) out.push({ url: new URL(r.url()).pathname, key: r.headers()["idempotency-key"] ?? "" }); });
  return out;
}

/** A GET of the signed-in person outside the page's own code (is another line's record really closed to him?). */
export async function status(page: Page, apiPath: string): Promise<number> {
  return page.evaluate(async (u) => (await fetch(`/api/v1${u}`)).status, apiPath);
}
