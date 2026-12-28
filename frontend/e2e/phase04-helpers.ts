// Helpers of the PHASE_04 E2E suite (04.5): a console seed of the throw-away E2E database and the screenshot helper.
// Everything here is SYNTHETIC and labelled «محیط آزمایشی — داده ساختگی»: synthetic people syn.e2e4.*, unit codes
// SYN_*, material codes SYN-* (never a Rahkaran code), a synthetic product / style revision. The seed stands in for
// the server-side steps that have no UI in PHASE_04:
//   * the material master and its units are a Rahkaran import (04.6 integration) -> written with the 04.2 builders;
//   * the release scenario (pages 17 / 5 / 6) needs an APPROVED technical package with an approved pattern DXF and die
//     revision (PHASE_03) plus an APPROVED BOM and OPC of the serial's style revision -> built through the 04.3 engine
//     use cases by two different engineering people (maker != checker), exactly as the API flow test does
//     (backend/platform_core/tests/test_api_phase04_flows.py::_released_inputs); the RELEASE itself and the sheet
//     ISSUE are done in the UI.
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, type Page } from "@playwright/test";

import { SCREENSHOT_DIR, VIEWPORTS } from "./env";
import { SYN_PW_P2, type Person } from "./phase02-helpers";

export const ROLES4 = {
  eng: "engineering_officer",
  enga: "engineering_approver",
  enga2: "engineering_approver",
  tso: "time_study_observer",
  pm: "production_manager",
  plm: "planning_manager", // REV-1112: the publisher of a time standard (matrix v6.3, DEC-011 item 5)
  po: "planning_officer",
  viewer: "management_viewer",
  emp: "employee",
} as const;
export type Who4 = keyof typeof ROLES4;

export interface Seed4 {
  people: Record<Who4, Person>;
  run: string;
  product_id: string;
  style_revision_id: string;
  uom_area: string;
  material_a: string;
  material_a_code: string;
  material_a_name: string;
  material_b: string;
  material_b_name: string;
  release_package_id: string;
  release_serial_id: string;
  release_serial_number: string;
}

const backendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../backend");

/** Runs a Django console snippet against the throw-away E2E DB; returns the value printed after `<tag>:`. */
export function py(code: string, tag: string): string {
  const python = process.env.E2E_PYTHON;
  if (!python) throw new Error("E2E_PYTHON not set (run through scripts/e2e.sh)");
  const r = spawnSync(python, ["manage.py", "shell", "-c", code], { cwd: backendDir, encoding: "utf8", env: process.env });
  if (r.status !== 0) throw new Error(`${tag} failed (exit ${String(r.status)}): ${r.stderr.slice(-1200)}`);
  const line = r.stdout.split(/\r?\n/).find((l) => l.startsWith(`${tag}:`));
  if (!line) throw new Error(`${tag} printed no result`);
  return line.slice(tag.length + 1);
}

const SEED = (run: string, productNo: string) => `
import base64, json, time
from urllib.parse import parse_qs, urlparse
from django.db.models.functions import Now
from platform_core.identity import mfa, totp
from platform_core.devtools import phase02_factories as f
from platform_core.devtools import phase03_factories as f3
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.devtools.phase02_engine import confirmed_order, holder
from platform_core.engineering import bom, opc, packages
from platform_core.engineering.bom_models import BomNode, BomRevision
from platform_core.engineering.models import DxfArtifact, TechnicalPackage
from platform_core.material.models import MaterialItem
from platform_core.engineering.opc_models import OpcRevision
from platform_core.product_identity.models import Serial

SYN = "(محیط آزمایشی — داده ساختگی)"
RUN = "${run}"
ROLES = ${JSON.stringify(ROLES4)}
people, users = {}, {}
for key, role in ROLES.items():
    u = person(username=f"syn.e2e4.{key}.{RUN}", display_name=f"{key} ساختگی {SYN}", password="${SYN_PW_P2}")
    give_role(u, role)  # matrix v4.0 roles only (DEC-074 (a), migration 0042)
    c = caller(u)
    start = mfa.start_enrolment(c)
    b32 = parse_qs(urlparse(start.provisioning_uri).query)["secret"][0]
    secret = base64.b32decode(b32 + "=" * (-len(b32) % 8))
    # previous time step (the current one stays free for the UI login: replay guard). A step boundary crossed
    # between computing and checking the code is refused once -> recompute and retry (same as phase05-helpers)
    for attempt in range(3):
        try:
            mfa.confirm_enrolment(c, totp.totp(secret, time.time() - 30))
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(1)
    people[key] = {"username": u.username, "secret": b32, "user_id": str(u.pk)}
    users[key] = u
eng, enga2 = caller(users["eng"]), caller(users["enga2"])

# style revision for the BOM / OPC / time-study flows built in the UI
t = f.product_type(f.free_type_segment(), label_fa=f"کیف {RUN} {SYN}", uom_id="PIECE")
cat = f.category(t, "07", label_fa=f"دسته اداری {SYN}")
prod = f.product(t, "${productNo}", name_fa=f"کیف اداری ساختگی {RUN} {SYN}")
sty = f.style(prod, cat, "0001", name_fa=f"استایل ساختگی {RUN} {SYN}")
srev = f.style_revision(sty)

# material master (Rahkaran import = 04.6): synthetic units and items only
area = f4.uom("AREA", code=f"SYN_FT2_{RUN.upper()}", label_fa=f"فوت مربع ساختگی {SYN}")
ma = f4.material(area, code=f"SYN-A-{RUN.upper()}", canonical_name_fa=f"چرم ساختگی الف {RUN} {SYN}")
mb = f4.material(area, code=f"SYN-B-{RUN.upper()}", canonical_name_fa=f"آستر ساختگی ب {RUN} {SYN}")
MaterialItem.objects.filter(pk__in=[ma.pk, mb.pk]).update(status="ACTIVE")  # imports start unverified (DB guard)
ma.refresh_from_db(); mb.refresh_from_db()

# release scenario: a confirmed order serial; APPROVED package (maker eng, approver enga2), APPROVED BOM and OPC
order = confirmed_order(holder("commercial_officer"), holder("planning_officer"))
serial = Serial.objects.filter(customer_id=order.customer_id).order_by("serial_value").first()
sr = serial.style_revision
art = f3.dxf_artifact(users["eng"], purpose="PATTERN", style_revision=sr)
DxfArtifact.objects.filter(pk=art.pk).update(status="CURRENT_APPROVED", approved_by=users["enga2"], approved_at=Now())
_d, drev = f3.approved_die(users["eng"], users["enga2"])
pkg = packages.create_package(eng, style_revision_id=sr.pk)
for kind, ref in (("PATTERN_DXF", art.pk), ("DIE_REVISION", drev.pk)):
    pkg = TechnicalPackage.objects.get(pk=pkg.pk)
    packages.add_package_item(eng, pkg.pk, item_kind=kind, ref_id=ref, expected_version=pkg.row_version)
pkg = packages.submit_package(eng, pkg.pk, expected_version=TechnicalPackage.objects.get(pk=pkg.pk).row_version)
pkg = packages.decide_package(enga2, pkg.pk, approve=True, expected_version=pkg.row_version)
b = bom.create_bom_revision(eng, style_revision_id=sr.pk)
root = BomNode.objects.get(bom_revision=b, parent_node__isnull=True).pk
b = BomRevision.objects.get(pk=b.pk)
part = bom.add_node(eng, b.pk, expected_version=b.row_version, parent_node_id=root, node_kind="PART", name_fa=f"بدنه ساختگی {SYN}", qty_per_parent="1", qty_uom=area.code, cut_qty_per_unit=2)
b = BomRevision.objects.get(pk=b.pk)
bom.add_line(eng, b.pk, expected_version=b.row_version, node_id=part.pk, role_code="EXTRA_LEATHER", material_code=ma.code, material_text=ma.canonical_name_fa, net_qty="0.5", qty_uom=area.code, waste_source="LINE", waste_rate="0.1", waste_reason="مقدار ساختگی مهندس")
b = BomRevision.objects.get(pk=b.pk)
b = bom.submit_bom_revision(eng, b.pk, expected_version=b.row_version)
bom.decide_bom_revision(enga2, b.pk, approve=True, expected_version=b.row_version)
o = opc.create_opc_revision(eng, style_revision_id=sr.pk)
opc.add_operation(eng, o.pk, expected_version=o.row_version, seq_label="10", title_fa=f"برش ساختگی {SYN}", op_kind="MANUAL", max_persons=1)
o = opc.submit_opc_revision(eng, o.pk, expected_version=OpcRevision.objects.get(pk=o.pk).row_version)
opc.decide_opc_revision(enga2, o.pk, approve=True, expected_version=o.row_version)

print("P4SEED:" + json.dumps({"people": people, "run": RUN, "product_id": str(prod.pk), "style_revision_id": str(srev.pk), "uom_area": area.code,
      "material_a": str(ma.pk), "material_a_code": ma.code, "material_a_name": ma.canonical_name_fa, "material_b": str(mb.pk), "material_b_name": mb.canonical_name_fa,
      "release_package_id": str(pkg.pk), "release_serial_id": str(serial.pk), "release_serial_number": serial.serial_number}))
`;

/** Seeds the synthetic PHASE_04 people / catalogue / material master / release inputs (stdout: synthetic values only). */
export function seedPhase04(run: string): Seed4 {
  const productNo = `7${String(Date.now() % 1000).padStart(3, "0")}`;
  return JSON.parse(py(SEED(run, productNo), "P4SEED")) as Seed4;
}

/** REV-0805: a LIVE change after the sheet was issued. The order header (brand, date, representative) is frozen
 * once confirmed (DB guard ck_commercial_order_frozen, DEC-059), so the change is a new external reference
 * (contract number) recorded on the order through the PHASE_02 engine by a commercial officer. Returns its value. */
export function addContractRefAfterIssue(serialId: string, run: string): string {
  return JSON.parse(
    py(
      `
import json
from platform_core.commercial.models import CustomerOrderLine
from platform_core.devtools.phase02_engine import holder
from platform_core.product_identity.external import create_external_ref
ln = CustomerOrderLine.objects.get(serial_id="${serialId}")
value = "SYN-CN-${run.toUpperCase()}"
create_external_ref(holder("commercial_officer").caller, target_type="customer_order", target_id=ln.order_id, system="RAHKARAN", namespace="contract_no", value=value, reason="مرجع ساختگی پس از صدور برگه (محیط آزمایشی — داده ساختگی)")
print("P4CHANGE:" + json.dumps(value))
`,
      "P4CHANGE",
    ),
  ) as string;
}

/** Full-page screenshots at 1440/1180/768/390 (phase04-<name>-<size>.png), then back to 1440. */
export async function shots4(page: Page, name: string, ready: () => Promise<void>): Promise<void> {
  for (const vp of VIEWPORTS) {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await ready();
    await expect(page.locator(".state--loading")).toHaveCount(0);
    await page.evaluate(() => document.fonts.ready);
    // no horizontal page overflow at any width (wide tables / tab strips scroll inside their own region)
    const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(scrollWidth, `phase04-${name}: page wider than ${String(vp.width)} px`).toBeLessThanOrEqual(vp.width);
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, `phase04-${name}-${vp.name}.png`), fullPage: true });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
}
