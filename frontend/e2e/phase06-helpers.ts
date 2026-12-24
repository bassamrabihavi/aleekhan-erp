// Helpers of the PHASE_06 E2E suite (06.5): a console seed of the throw-away E2E database and the screenshot helper.
// Everything is SYNTHETIC «محیط آزمایشی — داده ساختگی»:
//   * the warehouse world (separation of a released serial, SYN lots incl. a quarantined and a held one, two GAPs, an
//     open cycle count, an approved import profile, a synthetic workbook import, an ACCOUNTED snapshot and an open
//     reconciliation) comes from phase06-seed.ts on top of the PHASE_05 world (phase05-seed.ts, no committed schedule);
//     06.8: the seed runs on the reviewed registry as it is (DEC-015 (a) / DEC-016 (c) APPROVED), no gate is opened by
//     the seed; stageSnapshot6 adds a STAGED export for the UI accounting step;
//   * the people who use the UI are separate synthetic people syn.e2e6.* (one per matrix v6.1 role used here and a
//     second warehouse manager for the four-eyes steps), enrolled in TOTP like PHASE_05 (confirm retried once when a
//     30-second step boundary is crossed, 7a6348b).
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, type Page } from "@playwright/test";

import { SCREENSHOT_DIR, VIEWPORTS } from "./env";
import { SYN_PW_P2, type Person } from "./phase02-helpers";
import { worldPy } from "./phase05-seed";
import { world6Py, type World6 } from "./phase06-seed";

export const ROLES6 = {
  who: "warehouse_officer",
  whm: "warehouse_manager",
  whm2: "warehouse_manager",
  qa: "qa_inspector",
  qm: "quality_manager",
  dio: "data_integration_officer",
  po: "planning_officer",
  viewer: "management_viewer",
} as const;
export type Who6 = keyof typeof ROLES6;

export interface Seed6 {
  people: Record<Who6, Person>;
  run: string;
  w6: World6;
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
${worldPy(run, { commit: false, programNo })}
${world6Py(run)}
RUN = "${run}"
ROLES = ${JSON.stringify(ROLES6)}
people = {}
for key, role in ROLES.items():
    u = person(username=f"syn.e2e6.{key}.{RUN}", display_name=f"{key} ساختگی {SYN}", password="${SYN_PW_P2}")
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
print("P6SEED:" + json.dumps({"people": people, "run": RUN, "w6": world6}))
`;

/** Seeds the synthetic PHASE_06 world and people (stdout: synthetic values only). */
export function seedPhase06(run: string): Seed6 {
  const programNo = String(1 + (Date.now() % 9000));
  return JSON.parse(py(SEED(run, programNo), "P6SEED")) as Seed6;
}

/** A second synthetic Rahkaran-like export of the seeded material, imported by a data integration officer through the
 * engine and left STAGED (newer as_of than the ACCOUNTED one), so the E2E suite can account it through the UI
 * (DEC-016 (c): a warehouse manager who is not the uploader, MFA). Returns its snapshot id (synthetic values only). */
export function stageSnapshot6(run: string, w6: World6): string {
  const code = `
import datetime as _dt, json
from django.utils import timezone as _tz
from platform_core.devtools.phase02_engine import holder
from platform_core.integration import phase06_import as imp6
from platform_core.material.models import MaterialItem
from platform_core.tests import phase06_world as w6
dio = holder("data_integration_officer")
mat = MaterialItem.objects.get(pk="${w6.material_id}")
rows = [[mat.code, "نام ساختگی یک", w6.UNIT_LABEL, "SYN-ST", 10, 9, 3, ("=", 16), 1234]]
as_of = _tz.now().replace(microsecond=0) - _dt.timedelta(minutes=30)
res = imp6.import_stock_workbook(dio.caller, "${w6.profile_id}", content=w6.synthetic_stock_workbook(rows), original_name="syn-stock-2-${run}.xlsx", source_as_of=as_of)
print("P6STAGE:" + json.dumps({"snapshot_id": str(res.snapshot_id)}))
`;
  return (JSON.parse(py(code, "P6STAGE")) as { snapshot_id: string }).snapshot_id;
}

/** Full-page screenshots at 1440/1180/768/390 (phase06-<name>-<size>.png) with the no-page-overflow check. */
export async function shots6(page: Page, name: string, ready: () => Promise<void>): Promise<void> {
  for (const vp of VIEWPORTS) {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await ready();
    await expect(page.locator(".state--loading")).toHaveCount(0);
    await page.evaluate(() => document.fonts.ready);
    // the page never scrolls sideways: wide tables scroll inside their own container
    const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth);
    // the message names the outermost elements that stick out (left edge < 0 in RTL), to fix them
    const wide = scrollWidth <= vp.width ? "" : await page.evaluate(() =>
      [...document.querySelectorAll("body *")].filter((e) => { const out = (x: Element) => { const r = x.getBoundingClientRect(); return r.width > 0 && (r.left < -1 || r.right > document.documentElement.clientWidth + 1); }; return out(e) && !(e.parentElement && out(e.parentElement)) && getComputedStyle(e.parentElement ?? e).overflowX === "visible"; }).slice(0, 5).map((e) => `${e.tagName.toLowerCase()}.${(typeof e.className === "string" ? e.className : "").split(" ").join(".")}[${e.getAttribute("data-testid") ?? ""}]`).join(", "));
    expect(scrollWidth, `phase06-${name}: page wider than ${String(vp.width)} px (${wide})`).toBeLessThanOrEqual(vp.width);
    await page.evaluate(() => { window.scrollTo(0, 0); });
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, `phase06-${name}-${vp.name}.png`), fullPage: true });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
}
