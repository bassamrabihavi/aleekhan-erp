// Helpers of the PHASE_11 E2E suite (11.5): a console seed of the throw-away E2E database and the screenshot helper.
// Everything is SYNTHETIC «محیط آزمایشی — داده ساختگی»; the rules, jobs and invented roles come from phase11-seed.ts
// (TEST-ONLY header there). The people use the UI under their own TOTP, like PHASE_06.
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, type Page, type Response } from "@playwright/test";

import { SCREENSHOT_DIR, VIEWPORTS } from "./env";
import { SYN_PW_P2, type Person } from "./phase02-helpers";
import { AI_ADMIN11, APPROVER11, ASK11, AUTHOR11, CHECKER11, CONFIG11, DESIGNER11, layout11Py, OPS11, READ11, roles11Py, USERS11, world11Py, type World11 } from "./phase11-seed";

/** person -> [permissions of an invented role, existing role] */
const PEOPLE = {
  author: [AUTHOR11, ""],
  // the second person also holds the author's right, so only DEC-111 separates the two
  checker: [[...new Set([...CHECKER11, ...AUTHOR11])], ""],
  ops: [OPS11, "it_ops"],
  viewer: [READ11, ""],
  // the readers of the names: rules and layouts, with and without the right to see users
  names: [[...READ11, ...CONFIG11, ...USERS11], ""],
  nameless: [[...READ11, ...CONFIG11], ""],
  denied: [[], "commercial_officer"],
  manager: [[], "management_viewer"],
  // page 42: the author of a layout and a second person who also holds the author's rights (only DEC-136 separates them)
  designer: [DESIGNER11, ""],
  approver: [APPROVER11, ""],
  // DEC-135: who decides on what checker or approver put back or asked for
  second: [[...new Set([...CHECKER11, ...APPROVER11])], ""],
  // page 45: one who asks, the owner (the seed adds the keys to owner_admin) and IT holding the switch keys without that role
  asker: [ASK11, ""],
  owner: [[], "owner_admin"],
  it: [AI_ADMIN11, "it_ops"],
} as const;
/** What the owner would get besides his present rights (DEC-134 is open: no migration grants it). */
const OWNER_OPS11 = OPS11.filter((a) => a.includes("dead_letter") || a.endsWith("job.retry"));
export type Who11 = keyof typeof PEOPLE;

export interface Seed11 {
  people: Record<Who11, Person>;
  run: string;
  w11: World11;
  layout: { layout_id: string; fields: string[] };
  order_no: string;
  asker_role: string;
  scopes: Record<"UNIT" | "LINE" | "PRODUCT" | "STYLE", string>;
}

const backendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../backend");

const SEED = (run: string) => `
import base64, json, time
from urllib.parse import parse_qs, urlparse
from platform_core.identity import mfa, totp
from platform_core.identity.models import Role
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools.engine_fixtures import caller, give_role, person
SYN = "(محیط آزمایشی — داده ساختگی)"
f2.ensure_phase02_catalogue()
${roles11Py}
from django.db import connection, transaction
from platform_core.identity.models import RolePermission
# TEST-ONLY: the owner's keys of pages 36 and 45 on the existing owner role (its guard trigger protects the approved matrix)
with transaction.atomic(), connection.cursor() as cur:
    cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    for a in json.loads('${JSON.stringify([...AI_ADMIN11, ...OWNER_OPS11])}'):
        RolePermission.objects.get_or_create(role=Role.objects.get(code="owner_admin"), permission_id=a, defaults={"grant_mode": "SCOPE", "max_sensitivity": ""})
    cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
    cur.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
people, users, invented = {}, {}, {}
for key, (actions, role) in json.loads('${JSON.stringify(PEOPLE)}').items():
    u = person(username=f"syn.e2e11.{key}.${run}", display_name=f"{key} ساختگی {SYN}", password="${SYN_PW_P2}")
    if actions:
        invented[key] = role11(actions)
    for r in ([invented[key]] if actions else []) + ([role] if role else []):
        give_role(u, r)
    c = caller(u)
    b32 = parse_qs(urlparse(mfa.start_enrolment(c).provisioning_uri).query)["secret"][0]
    secret = base64.b32decode(b32 + "=" * (-len(b32) % 8))
    # a 30-second step boundary crossed between computing and checking the code is refused once: recompute
    for attempt in range(3):
        try:
            mfa.confirm_enrolment(c, totp.totp(secret, time.time() - 30))
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(1)
    users[key] = u
    people[key] = {"username": u.username, "secret": b32, "user_id": str(u.pk)}
author11, checker11 = users["author"], users["checker"]
${world11Py(run)}
# page 36: two more dead letters: one for the owner to discard, one that stays for the reader without rights
for _n in ("2", "3"):
    _oe11(delivery_status="DEAD_LETTER", attempts=3, last_error="SYN_ERROR", aggregate_id=f"syn-${run}-{_n}")
author11, checker11 = users["designer"], users["approver"]
${layout11Py(run)}
# page 45: one confirmed order to ask about
cust = f2.customer(display_name_fa=f"مشتری ساختگی {SYN}")
_t, _c, _p, sty, rev = f2.styled()
o = f2.order(cust, users["designer"], requested_due_date=_dt11.date(2030, 3, 1))
f2.line(o, sty, rev, requested_due_date=_dt11.date(2030, 3, 1))
type(o).objects.filter(pk=o.pk).update(status="VALIDATED")
f2.confirm_order(o.pk, users["approver"])
o.refresh_from_db()
# page 47: one place of each kind that a rule can be for
from platform_core.devtools.phase01_factories import org_unit
from platform_core.devtools.phase05_factories import line as line5
scopes = {"UNIT": str(org_unit().pk), "LINE": str(line5().pk), "PRODUCT": str(_p.pk), "STYLE": str(sty.pk)}
print("P11SEED:" + json.dumps({"people": people, "run": "${run}", "w11": world11, "layout": layout11, "order_no": o.order_no, "asker_role": invented["asker"], "scopes": scopes}))
`;

/** Seeds the synthetic PHASE_11 people, rules, job runs and dead letter (stdout: synthetic values only). */
export function seedPhase11(run: string): Seed11 {
  const python = process.env.E2E_PYTHON;
  if (!python) throw new Error("E2E_PYTHON not set (run through scripts/e2e.sh)");
  const r = spawnSync(python, ["manage.py", "shell", "-c", SEED(run)], { cwd: backendDir, encoding: "utf8", env: process.env });
  if (r.status !== 0) throw new Error(`phase11 seed failed (exit ${String(r.status)}): ${r.stderr.slice(-1500)}`);
  const line = r.stdout.split(/\r?\n/).find((l) => l.startsWith("P11SEED:"));
  if (!line) throw new Error("phase11 seed printed no result");
  return JSON.parse(line.slice("P11SEED:".length)) as Seed11;
}

/** Full-page screenshots at 1440/1180/768/390 (phase11-<name>-<size>.png); the page itself never scrolls sideways. */
export async function shots11(page: Page, name: string, ready: () => Promise<void>): Promise<void> {
  // the shell animates its padding when the width class changes; the app's own switch for that keeps the shot settled
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const vp of VIEWPORTS) {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await ready();
    await expect(page.locator(".state--loading")).toHaveCount(0);
    await page.evaluate(() => document.fonts.ready);
    const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(scrollWidth, `phase11-${name}: page wider than ${String(vp.width)} px`).toBeLessThanOrEqual(vp.width);
    await page.evaluate(() => { window.scrollTo(0, 0); });
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, `phase11-${name}-${vp.name}.png`), fullPage: true });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.emulateMedia({ reducedMotion: null });
}

/** Two readers of the same page: the one who may see users reads the names, the other one the short ids; what the
 * server sent the second one holds neither a name nor a key for it. */
export async function expectNames(readers: { sees: Page; blind: Page }, testId: string, names: string[], api: RegExp, show: (p: Page) => Promise<void>): Promise<void> {
  for (const p of [readers.sees, readers.blind]) {
    const bodies: Promise<string>[] = [];
    const keep = (r: Response): void => { if (api.test(r.url()) && r.ok()) bodies.push(r.text()); };
    p.on("response", keep);
    await show(p);
    await expect(p.getByTestId(testId)).toBeVisible({ timeout: 15_000 });
    p.off("response", keep);
    const sent = (await Promise.all(bodies)).join("\n");
    expect(sent).toContain('"created_by"');
    const shown = await p.getByTestId(testId).innerText();
    for (const n of names) expect(shown.includes(n) && sent.includes(n), n).toBe(p === readers.sees);
    expect(/"[a-z]+_by_name"/.test(sent)).toBe(p === readers.sees);
    await expect(p.getByTestId(testId).getByTestId("requester-name")).toHaveCount(p === readers.sees ? names.length : 0);
  }
}
