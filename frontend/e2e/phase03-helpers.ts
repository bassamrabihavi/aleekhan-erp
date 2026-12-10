// Helpers of the PHASE_03 E2E suite (03.5): a console seed of the throw-away E2E database and screenshot helpers.
// Everything here is SYNTHETIC and labelled «محیط آزمایشی — داده ساختگی»: a free product type segment, a generated
// DXF drawing (ezdxf, three closed polylines), SYN die / cliche codes, synthetic people syn.e2e3.*. The seed stands
// in for the server-side steps that have no UI in PHASE_03:
//   * the DEC-008 die-code rule revision is created, golden-replayed and activated through the ENGINE by two
//     engineering approvers (03.6 owns the server-side golden reader; no HTTP path exists for it, REV-0334);
//   * the uploaded DXF is a CLEAN document revision (the documents page upload + ClamAV is PHASE_01 scope);
//   * the queued extraction run is executed on the console (`run_queued_extraction`): the queue worker is wired
//     in 03.6, the page states so honestly;
//   * the imported cliche rows of one disputed code (the Excel import is 03.6) and a toolroom location.
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, type Page } from "@playwright/test";

import { SCREENSHOT_DIR, VIEWPORTS } from "./env";
import { SYN_PW_P2, type Person } from "./phase02-helpers";

export const ROLES3 = {
  eng: "engineering_officer",
  enga: "engineering_approver",
  enga2: "engineering_approver",
  supo: "supply_officer",
  trk: "toolroom_keeper",
  viewer: "management_viewer",
  emp: "employee",
} as const;
export type Who3 = keyof typeof ROLES3;

export interface Seed3 {
  people: Record<Who3, Person>;
  run: string;
  document_id: string;
  style_revision_id: string;
  product_id: string;
  document_revision_id: string;
  die_a: string;
  die_b: string;
  die_a_name: string;
  die_b_name: string;
  disputed_code: string;
  disputed_cliche_id: string;
  cliche_id: string;
  location_a: string;
  location_b: string;
  skiving_plan_id: string;
  technical_package_id: string;
}

const backendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../backend");

function py(code: string, tag: string): string {
  const python = process.env.E2E_PYTHON;
  if (!python) throw new Error("E2E_PYTHON not set (run through scripts/e2e.sh)");
  const r = spawnSync(python, ["manage.py", "shell", "-c", code], { cwd: backendDir, encoding: "utf8", env: process.env });
  if (r.status !== 0) throw new Error(`${tag} failed (exit ${String(r.status)}): ${r.stderr.slice(-1200)}`);
  const line = r.stdout.split(/\r?\n/).find((l) => l.startsWith(`${tag}:`));
  if (!line) throw new Error(`${tag} printed no result`);
  return line.slice(tag.length + 1);
}

const SEED = (run: string, productNo: string) => `
import base64, hashlib, io as _io, json, time, uuid
from decimal import Decimal
from urllib.parse import parse_qs, urlparse
from django.db.models.functions import Now
from ezdxf.filemanagement import new as new_dxf
from platform_core.identity import mfa, totp
from platform_core.devtools import phase02_factories as f
from platform_core.devtools import phase03_factories as f3
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.devtools.phase01_factories import document, revision, stored_object
from platform_core.documents import storage
from platform_core.documents.models import DocumentRevision
from platform_core.engineering import cliches, die_codes, diecode, packages, tools
from platform_core.engineering.models import Cliche

SYN = "(محیط آزمایشی — داده ساختگی)"
RUN = "${run}"
ROLES = ${JSON.stringify(ROLES3)}
people, users = {}, {}
for key, role in ROLES.items():
    u = person(username=f"syn.e2e3.{key}.{RUN}", display_name=f"{key} ساختگی {SYN}", password="${SYN_PW_P2}")
    give_role(u, role)
    if key == "eng":
        # DEC-062 (matrix v3.0) gives engineering_officer neither platform.document.read nor identity.product.read:
        # the register dialog lists the documents and styles the person can read, so the synthetic engineer also
        # holds the read-only "employee" (S1 documents) and "management_viewer" (styles) roles (reported gap)
        give_role(u, "employee")
        give_role(u, "management_viewer")
    c = caller(u)
    start = mfa.start_enrolment(c)
    b32 = parse_qs(urlparse(start.provisioning_uri).query)["secret"][0]
    secret = base64.b32decode(b32 + "=" * (-len(b32) % 8))
    mfa.confirm_enrolment(c, totp.totp(secret, time.time() - 30))
    people[key] = {"username": u.username, "secret": b32, "user_id": str(u.pk)}
    users[key] = u
eng, enga, enga2 = (caller(users[k]) for k in ("eng", "enga", "enga2"))

# catalogue: one synthetic product type / product / style revision (Planning import = PHASE_02 server side)
t = f.product_type(f.free_type_segment(), label_fa=f"کیف {SYN}", uom_id="PIECE")
cat = f.category(t, "07", label_fa=f"دسته اداری {SYN}")
prod = f.product(t, "${productNo}", name_fa=f"کیف اداری ساختگی {RUN} {SYN}")
sty = f.style(prod, cat, "0001", name_fa=f"استایل ساختگی {RUN} {SYN}")
srev = f.style_revision(sty)

# DEC-008 die-code rule: created + golden replay by one engineering approver, activated by a second (engine)
rule = die_codes.create_rule_revision(enga, prefix_segment=f3.SYN_PREFIX, seq_scope="PRODUCT", type_segments={t.pk: "07"}, source_workbook_sha256=f3.SHA)
rows = [diecode.TrackerRow(f3.SYN_PREFIX, "07", "0001", "WOOD", "a", f"{f3.SYN_PREFIX}0700010101", True)]
rule, _res = die_codes.record_golden_run(enga, rule.pk, rows=rows, expected_version=rule.row_version)
die_codes.activate_rule_revision(enga2, rule.pk, expected_version=rule.row_version)

# a CLEAN synthetic DXF document revision (three closed polylines on one layer); the UI registers it (ENG-01)
doc = new_dxf("R2013")
doc.header["$INSUNITS"] = 4
msp = doc.modelspace()
for g in range(3):
    x = g * 80.0
    msp.add_lwpolyline([(x, 0), (x + 60, 0), (x + 60, 25 + 5 * g), (x, 25 + 5 * g)], close=True, dxfattribs={"color": 1})
    msp.add_text(f"تیغه ساختگی {RUN} {g}", dxfattribs={"height": 2}).set_placement((x + 5, 5))
buf = _io.StringIO()
doc.write(buf)
data = buf.getvalue().encode("utf-8")
skey = storage.new_storage_key()
obj = stored_object(sha256=hashlib.sha256(data).hexdigest(), size=len(data), storage_key=skey, key_ref=storage.write(skey, data))
ddoc = document(users["eng"], title_fa=f"نقشه DXF ساختگی {RUN} {SYN}")
drv = revision(ddoc, users["eng"], obj=obj, upload_type_id="dxf", original_name=f"syn_e2e_{RUN}_V1.dxf")
DocumentRevision.objects.filter(pk=drv.pk).update(scan_status="CLEAN", scanned_at=Now(), scanner_version="syn")

# ENG-03: two dies of the same product whose names differ only by a doubled space (REV-0339 near duplicate)
da = f3.die(users["eng"], die_name=f"تیغه دسته {RUN}", product=prod)
db = f3.die(users["eng"], die_name=f"تیغه  دسته {RUN}", product=prod)

# ENG-04: one cliche code that came twice from the source with different sizes -> an OPEN conflict
dup = f"SYE{RUN.upper()}"
for ln in ("10", "12"):
    batch, srow = f.staging("cliche")
    Cliche.objects.create(import_batch=batch, staging_row=srow, cliche_code=dup, brand_label=f"برند ساختگی {SYN}", length_mm=Decimal(ln) * 10, width_mm=Decimal("50"), source_dim_unit="CM", source_length=Decimal(ln), source_width=Decimal("5"), status="IMPORTED_UNVERIFIED", provenance_kind="IMP", created_by=users["eng"])
cliches.raise_cliche_conflict(eng, dup)
disputed = Cliche.objects.filter(cliche_code=dup).order_by("created_at").first()
c12 = f3.cliche(users["eng"], cliche_code=f"SYG{RUN.upper()}", brand_label=f"برند ساختگی {SYN}", length_mm=Decimal("21"), width_mm=Decimal("5.3"))
f3.cliche_revision(c12, users["eng"], length_mm=Decimal("21"), width_mm=Decimal("5.3"))

# ENG-05: two toolroom places (receipt, then a move)
la = f3.location(code=f"SYN-A-{RUN.upper()}", name_fa=f"قفسه الف {SYN}")
lb = f3.location(code=f"SYN-B-{RUN.upper()}", name_fa=f"قفسه ب {SYN}")

# pages 13 / 14 / 17: one jig, one skiving plan with three regions, one technical package
tools.create_jig(eng, style_revision_id=srev.pk, jig_type="syn_jig", name_fa=f"مقر ساختگی {RUN} {SYN}")
plan = tools.create_skiving_plan(eng, style_revision_id=srev.pk, piece_label=f"قطعه ساختگی {SYN}", material_ref="چرم ساختگی")
regions = [{"region_label": f"ناحیه {k}", "edge_ref": f"لبه {k}", "skiving_kind": "ساده", "target_f_label": f"F{k + 6}", "width_mm": str(6 + 2 * k)} for k in range(3)]
tools.create_revision("skiving", eng, plan.pk, change_reason="نسخه ساختگی", content={"regions": regions})
pkg = packages.create_package(eng, style_revision_id=srev.pk)
print("P3SEED:" + json.dumps({"people": people, "run": RUN, "document_id": str(ddoc.pk), "style_revision_id": str(srev.pk), "product_id": str(prod.pk), "document_revision_id": str(drv.pk),
      "die_a": str(da.pk), "die_b": str(db.pk), "die_a_name": da.die_name, "die_b_name": db.die_name,
      "disputed_code": dup, "disputed_cliche_id": str(disputed.pk), "cliche_id": str(c12.pk),
      "location_a": str(la.pk), "location_b": str(lb.pk), "skiving_plan_id": str(plan.pk), "technical_package_id": str(pkg.pk)}))
`;

/** Seeds the synthetic PHASE_03 people / catalogue / die-code rule / DXF (stdout carries only synthetic values). */
export function seedPhase03(run: string): Seed3 {
  const productNo = `8${String(Date.now() % 1000).padStart(3, "0")}`;
  return JSON.parse(py(SEED(run, productNo), "P3SEED")) as Seed3;
}

/** The extraction queue worker is wired in 03.6: execute the QUEUED runs of one DXF artifact on the console. */
export function runQueuedExtraction(artifactId: string): number {
  const code = `
from platform_core.engine.context import Actor, RequestContext
from platform_core.engineering import dxf
from platform_core.engineering.models import DxfExtractionRun
n = 0
for run in DxfExtractionRun.objects.filter(dxf_artifact_id="${artifactId}", state="QUEUED"):
    dxf.execute_extraction(RequestContext(Actor.system()), run.pk)
    n += 1
print("P3RUN:" + str(n))
`;
  return Number(py(code, "P3RUN"));
}

/** Full-page screenshots at 1440/1180/768/390 (phase03-<name>-<size>.png), then back to 1440. */
export async function shots3(page: Page, name: string, ready: () => Promise<void>): Promise<void> {
  for (const vp of VIEWPORTS) {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await ready();
    await expect(page.locator(".state--loading")).toHaveCount(0);
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, `phase03-${name}-${vp.name}.png`), fullPage: true });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
}
