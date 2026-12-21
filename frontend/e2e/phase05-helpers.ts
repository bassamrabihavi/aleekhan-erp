// Helpers of the PHASE_05 E2E suite (05.5): a console seed of the throw-away E2E database, the solver worker pass
// and the screenshot helper. Everything is SYNTHETIC «محیط آزمایشی — داده ساختگی»:
//   * the planning world (released order of three serials, published synthetic standards, four lines with an
//     APPROVED synthetic calendar, members, machines, a month program with a DRAFT version of two forecast lines, a
//     solved WHAT_IF scenario, an open breakdown and a planned service) comes from phase05-seed.ts (the 05.3 / 05.4
//     world builder); WITHOUT a committed schedule: the suite builds that in the UI;
//   * the people who use the UI are separate synthetic people syn.e2e5.* (one per matrix v5.0 role used here, a
//     second planning manager, a line supervisor scoped to the org unit of line 1), enrolled in TOTP like PHASE_04.
// The solver itself is the 05.4 worker entry point `manage.py run_capacity_solves` (no Celery yet, 05.4 REPORT §7).
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, type Page } from "@playwright/test";

import { SCREENSHOT_DIR, VIEWPORTS } from "./env";
import { SYN_PW_P2, type Person } from "./phase02-helpers";
import { worldPy, type World5 } from "./phase05-seed";

export const ROLES5 = {
  po: "planning_officer",
  plm: "planning_manager",
  plm2: "planning_manager",
  pm: "production_manager",
  mnt: "maintenance_officer",
  lsup: "line_supervisor",
  cm: "commercial_manager",
  viewer: "management_viewer",
} as const;
export type Who5 = keyof typeof ROLES5;

export interface Seed5 {
  people: Record<Who5, Person>;
  run: string;
  world: World5;
  product_no: string;
  product_name: string;
}

const backendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../backend");

function python(): string {
  const p = process.env.E2E_PYTHON;
  if (!p) throw new Error("E2E_PYTHON not set (run through scripts/e2e.sh)");
  return p;
}

function py(code: string, tag: string): string {
  const r = spawnSync(python(), ["manage.py", "shell", "-c", code], { cwd: backendDir, encoding: "utf8", env: process.env });
  if (r.status !== 0) throw new Error(`${tag} failed (exit ${String(r.status)}): ${r.stderr.slice(-1500)}`);
  const line = r.stdout.split(/\r?\n/).find((l) => l.startsWith(`${tag}:`));
  if (!line) throw new Error(`${tag} printed no result`);
  return line.slice(tag.length + 1);
}

const SEED = (run: string, programNo: string) => `
import base64, json, time
from urllib.parse import parse_qs, urlparse
from platform_core.identity import mfa, totp
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.product_identity.models import Product
${worldPy(run, { commit: false, programNo })}
RUN = "${run}"
ROLES = ${JSON.stringify(ROLES5)}
people = {}
for key, role in ROLES.items():
    u = person(username=f"syn.e2e5.{key}.{RUN}", display_name=f"{key} ساختگی {SYN}", password="${SYN_PW_P2}")
    if role == "line_supervisor":
        give_role(u, role, scope_kind="ORG_UNIT", scope_unit=unit)  # line 1 only (DEC-084 line scope)
    else:
        give_role(u, role)
    c = caller(u)
    start = mfa.start_enrolment(c)
    b32 = parse_qs(urlparse(start.provisioning_uri).query)["secret"][0]
    secret = base64.b32decode(b32 + "=" * (-len(b32) % 8))
    # the previous time step (the current one stays free for the UI login: replay guard); a step boundary crossed
    # between computing and checking the code is refused once -> recompute and retry
    for attempt in range(3):
        try:
            mfa.confirm_enrolment(c, totp.totp(secret, time.time() - 30))
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(1)
    people[key] = {"username": u.username, "secret": b32, "user_id": str(u.pk)}
prod = Product.objects.get(pk=w.style.product_id)
print("P5SEED:" + json.dumps({"people": people, "run": RUN, "world": world5, "product_no": prod.product_no, "product_name": prod.name_fa}))
`;

/** Seeds the synthetic PHASE_05 world and people (stdout: synthetic values only). */
export function seedPhase05(run: string): Seed5 {
  const programNo = String(1 + (Date.now() % 9000));
  return JSON.parse(py(SEED(run, programNo), "P5SEED")) as Seed5;
}

/** One pass of the solver worker (`manage.py run_capacity_solves`): executes the QUEUED runs. Returns its counts. */
export function runSolverWorker(): Record<string, number> {
  const r = spawnSync(python(), ["manage.py", "run_capacity_solves"], { cwd: backendDir, encoding: "utf8", env: process.env });
  if (r.status !== 0) throw new Error(`run_capacity_solves failed (exit ${String(r.status)}): ${r.stdout.slice(-400)} ${r.stderr.slice(-800)}`);
  const last = r.stdout.trim().split(/\r?\n/).pop() ?? "{}";
  return JSON.parse(last) as Record<string, number>;
}

/** A Tehran wall-clock `YYYY-MM-DDTHH:mm` value for a datetime-local input (Asia/Tehran = UTC+03:30, no DST). */
export function tehranLocal(utcMs: number): string {
  return new Date(utcMs + 3.5 * 3_600_000).toISOString().slice(0, 16);
}

/** Full-page screenshots at 1440/1180/768/390 (phase05-<name>-<size>.png) with the no-page-overflow check. */
export async function shots5(page: Page, name: string, ready: () => Promise<void>): Promise<void> {
  for (const vp of VIEWPORTS) {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await ready();
    await expect(page.locator(".state--loading")).toHaveCount(0);
    await page.evaluate(() => document.fonts.ready);
    // the page never scrolls sideways: the Gantt and wide tables scroll inside their own container
    const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(scrollWidth, `phase05-${name}: page wider than ${String(vp.width)} px`).toBeLessThanOrEqual(vp.width);
    // REV-0551 (05.6): a full-page shot after a scroll paints the fixed top bar / bottom nav mid-page
    await page.evaluate(() => { window.scrollTo(0, 0); });
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, `phase05-${name}-${vp.name}.png`), fullPage: true });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
}
