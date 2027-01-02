// Helpers of the PHASE_10 E2E suite (10.5): console seed of the throw-away E2E database (phase10-seed.ts: synthetic
// world), one synthetic person per matrix v10.1 role used, and screenshots.
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, type Page } from "@playwright/test";

import { SCREENSHOT_DIR, VIEWPORTS } from "./env";
import { SYN_PW_P2, type Person } from "./phase02-helpers";
import { GAP_WORLDS10, LABOUR_GROUPS10, OWN_REQUEST10, PERSON10, REPLACE_BOM10, world10Py, type World10 } from "./phase10-seed";

export const ROLES10 = {
  cost: "cost_officer",
  fin: "finance_manager",
  com: "commercial_officer",
  cm: "commercial_manager",
  sup: "supply_officer",
  supm: "supply_manager",
  hr: "hr_officer",
  hrm: "hr_manager",
  pm: "production_manager",
  pm2: "production_manager",
  owner: "owner_admin",
  dep: "pay_deputy_production",
  depo: "pay_deputy_owner",
  it: "it_ops",
  viewer: "management_viewer",
} as const;
export type Who10 = keyof typeof ROLES10;

export interface Seed10 {
  people: Record<Who10, Person>;
  w: World10;
  /** The requests about the production manager `pm` and about the `owner` themselves. */
  own: Record<"pm" | "owner", { id: string; no: string; name: string }>;
}

const backendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../backend");

/** Runs `code` in the console of the throw-away database; the result is what it prints after `P10SEED:`. */
function consoleRun(code: string): string {
  const python = process.env.E2E_PYTHON;
  if (!python) throw new Error("E2E_PYTHON not set (run through scripts/e2e.sh)");
  const r = spawnSync(python, ["manage.py", "shell", "-c", code], { cwd: backendDir, encoding: "utf8", env: process.env });
  if (r.status !== 0) throw new Error(`P10SEED failed (exit ${String(r.status)}): ${r.stderr.slice(-1800)}`);
  const line = r.stdout.split(/\r?\n/).find((l) => l.startsWith("P10SEED:"));
  if (!line) throw new Error("P10SEED printed no result");
  return line.slice("P10SEED:".length);
}

/** Engineering approves a newer BOM revision of this style revision (`renew`), or its BOM ends without another one. */
export function replaceBom10(styleRevisionId: string, renew = true): { id: string; bom_no: string } {
  return JSON.parse(consoleRun(`
import json
from django.db import transaction
${REPLACE_BOM10}
with transaction.atomic():
    done = replace_bom10(${JSON.stringify(styleRevisionId)}, ${renew ? "True" : "False"})
print("P10SEED:" + json.dumps(done))
`)) as { id: string; bom_no: string };
}

/** The last MFA of this person's sessions becomes twenty minutes old (the window of a fresh one is fifteen). */
export function ageMfa10(username: string): void {
  consoleRun(`
import datetime
from platform_core.identity.models import Session
n = 0
for s in Session.objects.filter(user__username=${JSON.stringify(username)}, mfa_verified_at__isnull=False):
    n += Session.objects.filter(pk=s.pk).update(mfa_verified_at=s.mfa_verified_at - datetime.timedelta(minutes=20))
assert n > 0
print("P10SEED:ok")
`);
}

/** The person leaves (or comes back) in the workforce list. */
export function setActive10(memberId: string, active: boolean): void {
  consoleRun(`
from platform_core.workforce.models import WorkforceMember
assert WorkforceMember.objects.filter(pk=${JSON.stringify(memberId)}).update(status="${active ? "ACTIVE" : "INACTIVE"}") == 1
print("P10SEED:ok")
`);
}

function seedWith(people: Record<string, { username: string; label: string; roles: readonly string[] }>, more: string): string {
  return consoleRun(`
import json
${world10Py()}
${more}
${PERSON10(SYN_PW_P2)}
people = {k: person10(p["username"], p["label"], p["roles"]) for k, p in json.loads(${JSON.stringify(JSON.stringify(people))}).items()}
${OWN_REQUEST10}
print("P10SEED:" + json.dumps({"people": people, "w": world10, "gaps": gaps10, "own": own10}))
`);
}

export function seedPhase10(run: string): Seed10 {
  const people = Object.fromEntries(Object.entries(ROLES10).map(([k, role]) => [k, { username: `syn.e2e10.${k}.${run}`, label: k, roles: [role] }]));
  return JSON.parse(seedWith(people, LABOUR_GROUPS10)) as Seed10;
}

/** The fidelity run: the same world and ONE viewer who can open pages 34 / 35 / 37 / 38. It is a separate person, so
 * that the menu and the permissions of the earlier pages' viewer stay as they were measured before. */
export interface SeedFidelity10 {
  people: Record<"viewer" | "pm" | "owner" | "hrm" | "fin" | "com" | "dep", Person>;
  w: Omit<World10, "groups" | "run_pay_markers" | "year_start" | "swap" | "due_request_no" | "estimated_time_id" | "group_time_id">;
  /** Estimates of more bases: no labour rate; no overhead rate; no labour, machine and overhead rate and material price;
   * work minutes on a waiting operation (no rule for it); a replaced BOM; an estimated time standard. */
  gaps: { labour: string; overhead: string; inputs: string; waiting: string; replaced: string; estimated: string };
}
export function seedFidelity10(run: string): SeedFidelity10 {
  const viewer = { username: `syn.fid.p10.${run}`, label: "بیننده", roles: ["cost_officer", "commercial_manager", "hr_officer", "management_viewer"] };
  const pm = { username: `syn.fid.pm.${run}`, label: "مدیر تولید", roles: ["production_manager"] };
  const owner = { username: `syn.fid.owner.${run}`, label: "مالک", roles: ["owner_admin"] };
  const hrm = { username: `syn.fid.hrm.${run}`, label: "مدیر منابع انسانی", roles: ["hr_manager"] };
  const fin = { username: `syn.fid.fin.${run}`, label: "مدیر مالی", roles: ["finance_manager"] };
  const com = { username: `syn.fid.com.${run}`, label: "کارشناس بازرگانی", roles: ["commercial_officer"] };
  const dep = { username: `syn.fid.dep.${run}`, label: "جانشین مدیر تولید", roles: ["pay_deputy_production"] };
  return JSON.parse(seedWith({ viewer, pm, owner, hrm, fin, com, dep }, GAP_WORLDS10)) as SeedFidelity10;
}

/** Full-page screenshots at 1440/1180/768/390 (phase10-<name>-<size>.png); the page never scrolls sideways. */
export async function shots10(page: Page, name: string, ready: () => Promise<void>): Promise<void> {
  // the shell animates its content padding when the width class changes: no picture inside that transition
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const vp of VIEWPORTS) {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await ready();
    await expect(page.locator(".state--loading")).toHaveCount(0);
    await page.evaluate(() => document.fonts.ready);
    const sw = await page.evaluate(() => document.documentElement.scrollWidth);
    const wide = sw <= vp.width ? "" : await page.evaluate(() =>
      [...document.querySelectorAll("body *")].filter((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.left < -1; }).slice(0, 6).map((e) => `${e.tagName.toLowerCase()}.${typeof e.className === "string" ? e.className : ""}`).join(", "));
    expect(sw, `phase10-${name}: page wider than ${String(vp.width)} px (${wide})`).toBeLessThanOrEqual(vp.width);
    await page.evaluate(() => { window.scrollTo(0, 0); });
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, `phase10-${name}-${vp.name}.png`), fullPage: true });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.emulateMedia({ reducedMotion: null });
}
