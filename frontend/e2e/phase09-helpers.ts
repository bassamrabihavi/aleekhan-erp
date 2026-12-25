// Helpers of the E2E suite of pages 26 and 27 (09.5): people with TOTP, open commitments and released goods built by the synthetic PHASE_09
// builders, and the screenshot helper. SYNTHETIC only; the permissions come from phase09-seed.ts (TEST-ONLY).
import path from "node:path";

import { expect, type Page } from "@playwright/test";

import { SCREENSHOT_DIR, VIEWPORTS } from "./env";
import { SYN_PW_P2, type Person } from "./phase02-helpers";
import { decideReturn9, seedGoods9, seedPermissions9, shell9 } from "./phase09-seed";

export const ROLES9 = {
  co: ["commercial_officer"],
  wo: ["warehouse_officer"],
  wo2: ["warehouse_officer"],
  wm: ["warehouse_manager"],
  both: ["commercial_officer", "warehouse_officer"],
  nobody: ["employee"],
} as const;
export type Who9 = keyof typeof ROLES9;

export interface Seed9 {
  people: Record<Who9, Person>;
  /** Serial numbers of CONFIRMED order lines of 10 pieces; the first two belong to one customer. */
  serials: string[];
  year: string;
  /** Serials in production, 10 ordered: QC released 10 pieces of the first and 8 of the second. */
  story: string;
  short: string;
}

export function seedPhase09(run: string): Seed9 {
  const out = shell9(`
import base64, json, time
from urllib.parse import parse_qs, urlparse
from platform_core.identity import mfa, totp
from platform_core.devtools import phase09_factories as f9
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.devtools.phase01_factories import SYN
people = {}
for key, roles in ${JSON.stringify(ROLES9)}.items():
    u = person(username=f"syn.e2e9.{key}.${run}", display_name=f"{key} ساختگی {SYN}", password="${SYN_PW_P2}")
    for role in roles:
        give_role(u, role)
    c = caller(u)
    b32 = parse_qs(urlparse(mfa.start_enrolment(c).provisioning_uri).query)["secret"][0]
    secret = base64.b32decode(b32 + "=" * (-len(b32) % 8))
    for attempt in range(3):  # a step boundary between computing and checking is refused once
        try:
            mfa.confirm_enrolment(c, totp.totp(secret, time.time() - 30))
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(1)
    people[key] = {"username": u.username, "secret": b32, "user_id": str(u.pk)}
lines = f9.order_lines(2) + [f9.order_lines()[0] for _ in range(3)]
print("P9SEED:" + json.dumps({"people": people, "serials": [ln.serial.serial_number for ln in lines], "year": f9.YEAR}))
`, "P9SEED") as Omit<Seed9, "story" | "short">;
  const [story = "", short = ""] = seedGoods9([10, 8]);
  return { ...out, story, short };
}
export { decideReturn9, seedPermissions9 };

/** The shell moves its content for a moment when the width class changes: wait until two samples 100 ms apart are equal and
 * nothing is moving, as the fidelity run does (REV-1930). */
async function settled(page: Page): Promise<void> {
  let last = "";
  for (let i = 0; i < 50; i++) {
    const now = await page.evaluate(() => {
      const boxes = ["main#main", ".page", '[role="dialog"]'].map((x) => { const r = document.querySelector(x)?.getBoundingClientRect(); return [r?.x, r?.y, r?.width, r?.height]; });
      const moving = document.getAnimations().filter((a) => a.playState === "running" && Number.isFinite(a.effect?.getComputedTiming().endTime)).length;
      return JSON.stringify([boxes, moving, document.documentElement.scrollHeight, document.documentElement.scrollWidth]);
    });
    if (now === last && (JSON.parse(now) as unknown[])[1] === 0) return;
    last = now;
    await page.waitForTimeout(100);
  }
  throw new Error("layout did not settle within 5 s");
}

/** Screenshots at 1440 / 1180 / 768 / 390 (phase09-<name>-<size>.png); no page may be wider than the screen. An open dialog is
 * a fixed layer, so it is taken as the visible screen; a page is taken in full. */
export async function shots9(page: Page, name: string, ready: () => Promise<void>, dialog = false): Promise<void> {
  for (const vp of VIEWPORTS) {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await ready();
    await expect(page.locator(".state--loading")).toHaveCount(0);
    await page.evaluate(() => document.fonts.ready);
    await settled(page);
    const wide = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(wide, `phase09-${name}: page wider than ${String(vp.width)} px`).toBeLessThanOrEqual(vp.width);
    if (dialog) {
      const over = await page.evaluate(() => [...document.querySelectorAll('[role="dialog"]')].map((d) => d.scrollWidth - d.clientWidth));
      expect(Math.max(...over), `phase09-${name}: dialog overflows at ${String(vp.width)} px`).toBeLessThanOrEqual(0);
    }
    await page.evaluate(() => { window.scrollTo(0, 0); });
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, `phase09-${name}-${vp.name}.png`), fullPage: !dialog });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
}
