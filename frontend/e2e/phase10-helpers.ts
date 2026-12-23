// Helpers of the PHASE_10 E2E suite (10.5): console seed of the throw-away E2E database (phase10-seed.ts: synthetic
// world, TEST-ONLY policy in the seed process), one synthetic person per matrix v10.0 role used, and screenshots.
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, type Page } from "@playwright/test";

import { SCREENSHOT_DIR, VIEWPORTS } from "./env";
import { SYN_PW_P2, type Person } from "./phase02-helpers";
import { GAP_WORLDS10, PERSON10, world10Py, type World10 } from "./phase10-seed";

export const ROLES10 = {
  cost: "cost_officer",
  fin: "finance_manager",
  com: "commercial_officer",
  cm: "commercial_manager",
  sup: "supply_officer",
  supm: "supply_manager",
  hr: "hr_officer",
  hrm: "hr_manager",
  owner: "owner_admin",
  it: "it_ops",
  viewer: "management_viewer",
} as const;
export type Who10 = keyof typeof ROLES10;

export interface Seed10 {
  people: Record<Who10, Person>;
  w: World10;
}

const backendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../backend");

function seedWith(people: Record<string, { username: string; label: string; roles: readonly string[] }>, more = "gaps10 = {}"): string {
  const python = process.env.E2E_PYTHON;
  if (!python) throw new Error("E2E_PYTHON not set (run through scripts/e2e.sh)");
  const code = `
import json
${world10Py()}
${more}
${PERSON10(SYN_PW_P2)}
people = {k: person10(p["username"], p["label"], p["roles"]) for k, p in json.loads(${JSON.stringify(JSON.stringify(people))}).items()}
print("P10SEED:" + json.dumps({"people": people, "w": world10, "gaps": gaps10}))
`;
  const r = spawnSync(python, ["manage.py", "shell", "-c", code], { cwd: backendDir, encoding: "utf8", env: process.env });
  if (r.status !== 0) throw new Error(`P10SEED failed (exit ${String(r.status)}): ${r.stderr.slice(-1800)}`);
  const line = r.stdout.split(/\r?\n/).find((l) => l.startsWith("P10SEED:"));
  if (!line) throw new Error("P10SEED printed no result");
  return line.slice("P10SEED:".length);
}

export function seedPhase10(run: string): Seed10 {
  const people = Object.fromEntries(Object.entries(ROLES10).map(([k, role]) => [k, { username: `syn.e2e10.${k}.${run}`, label: k, roles: [role] }]));
  return JSON.parse(seedWith(people)) as Seed10;
}

/** The fidelity run: the same world and ONE viewer who can open pages 34 / 35 / 37 / 38. It is a separate person, so
 * that the menu and the permissions of the earlier pages' viewer stay as they were measured before. */
export interface SeedFidelity10 {
  people: { viewer: Person };
  w: World10;
  /** Estimates of two more bases: no labour rate; no labour rate, machine rate and material price. */
  gaps: { labour: string; inputs: string };
}
export function seedFidelity10(run: string): SeedFidelity10 {
  const viewer = { username: `syn.fid.p10.${run}`, label: "بیننده", roles: ["cost_officer", "commercial_manager", "hr_officer", "management_viewer"] };
  return JSON.parse(seedWith({ viewer }, GAP_WORLDS10)) as SeedFidelity10;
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
