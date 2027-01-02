// DEC-061 fidelity harness (PHASE_02 / 02.8 rework, REV-0295 measurement only; PHASE_03 / 03.5 pages 7-14, 17): scores
// how closely each built page matches its design-catalogue mockup at 1440/1180/768/390. Runs only with E2E_FIDELITY=1 (tag
// @fidelity; `npm run fidelity`, README.md) against the real seeded stack, like the phase02 suite. Synthetic data
// only («محیط آزمایشی — داده ساختگی»); no API mocking; mockups are opened read-only from handoff/.
//
//   FIDELITY_EXTRACT=1  re-extract specs/page-XX.json of the HTML mockups (otherwise the stored specs are used and
//                       their mockup sha256 must still match). FIDELITY_EXTRACT_PAGES=07,08 limits it to those pages
//                       (the frozen PHASE_02 specs are not rewritten by a PHASE_03 extraction).
//   FIDELITY_ENFORCE=1  fail unless every page reaches THRESHOLD at every width (the restyle gate).
//   FIDELITY_PAGES=07,13 score only those pages (a development aid; the gate run scores every page).
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

import { expect, test, type Browser, type Page } from "@playwright/test";

import { CATALOG, DATA_ROW_KINDS, HAND_FRAMES, HAND_PAGES, HEIGHTS, MOCKUPS, OUT_DIR, REPO, SHEET_FRAMES, SHOT_WIDTHS, SPEC_DIR, STRUCTURE, THRESHOLD, WIDTHS, type MockupDef, type Width } from "./config";
import { asBuiltPage, grayCrops, measure, type CropReq, type PageMeasure, type Probe } from "./measure";
import { pageResult, renderMarkdown, scoreWidth, type PageResult, type PageSpec, type SpecRegion, type WidthResult } from "./score";
import { capturePlan, clampToView, gridFor, structureSimilarity, type CapturePlan } from "./structure";
import { login, SYN_PW_P2, type Person, type Session } from "../phase02-helpers";
import { answerStepUp } from "../phase01-helpers";
import { worldPy, type World5 } from "../phase05-seed";
import { world6Py, type World6 } from "../phase06-seed";
import { ageMfa10, seedFidelity10, type SeedFidelity10 } from "../phase10-helpers";

test.describe.configure({ mode: "serial" });
test.setTimeout(2_700_000); // 10.5: 34 pages x 4 widths (30 pages took ~20 min); a run-time limit, not a scoring parameter
/** 10.5: these pages are opened by their own synthetic viewer (seedFidelity10), the earlier pages by the viewer of SEED. */
const P10_PAGES = ["34", "35", "37", "38"];

const RUN = Date.now().toString(36).slice(-5);
const specPath = (page: string) => path.join(SPEC_DIR, `page-${page}.json`);
const sha256 = (file: string) => createHash("sha256").update(fs.readFileSync(path.join(REPO, file))).digest("hex");

// ------------------------------------------------------------------------------------------------ seed
const SEED = `
import base64, json, time, uuid
from urllib.parse import parse_qs, urlparse
from platform_core.identity import mfa, totp
from platform_core.devtools import phase02_factories as f
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.commercial import changes
from platform_core.commercial.models import CustomerOrder, CustomerOrderLine

SYN = "(محیط آزمایشی — داده ساختگی)"
u = person(username="syn.fid.viewer.${RUN}", display_name=f"بیننده ساختگی {SYN}", password="${SYN_PW_P2}")
for role in ("commercial_officer", "product_data_steward", "planning_officer"):
    give_role(u, role)
c = caller(u)
start = mfa.start_enrolment(c)
b32 = parse_qs(urlparse(start.provisioning_uri).query)["secret"][0]
secret = base64.b32decode(b32 + "=" * (-len(b32) % 8))
mfa.confirm_enrolment(c, totp.totp(secret, time.time() - 30))
t = f.product_type(f.free_type_segment(), label_fa=f"کیف {SYN}", uom_id="PIECE")
cat = f.category(t, "07", label_fa=f"دسته اداری {SYN}")
prod = f.product(t, "9001", name_fa=f"کیف اداری ساختگی {SYN}")
sty = f.style(prod, cat, "0001", name_fa=f"استایل ساختگی {SYN}")
rev = f.style_revision(sty)
cust = f.customer()
o = f.order(cust, u)
f.line(o, sty, rev)
CustomerOrder.objects.filter(pk=o.pk).update(status="VALIDATED")
confirmer = person(username="syn.fid.po.${RUN}")
give_role(confirmer, "planning_officer")
f.confirm_order(o.pk, confirmer)
o.refresh_from_db()
changes.create_change_request(c, o.pk, kind="HOLD", items=[], reason=f"توقف ساختگی {SYN}", expected_version=o.row_version, submit=True)
# REV-0295: a realistic volume for page 4 - the style has several synthetic orders / serials (the catalogue
# sample shows seven); every one is synthetic and created through the same confirm harness
for _ in range(6):
    oi = f.order(f.customer(), u)
    f.line(oi, sty, rev)
    CustomerOrder.objects.filter(pk=oi.pk).update(status="VALIDATED")
    f.confirm_order(oi.pk, confirmer)
serial_id = CustomerOrderLine.objects.get(order=o).serial_id
# ---- PHASE_03 (03.5): pages 7-14, 17. Synthetic only: a generated DXF (ezdxf), SYN codes, synthetic people.
import hashlib, io as _io
from decimal import Decimal
from django.db.models.functions import Now
from ezdxf.filemanagement import new as new_dxf
from platform_core.devtools import phase03_factories as f3
from platform_core.devtools.engine_fixtures import caller as ecaller
from platform_core.devtools.phase01_factories import document, revision, stored_object
from platform_core.documents import storage
from platform_core.documents.models import DocumentRevision
from platform_core.engine.context import Actor, RequestContext
from platform_core.engineering import cliches, dxf, fabrication, packages, tools
from platform_core.engineering.models import Cliche, Die, DieRevision, JigRevision, Jig, DieCandidate
for role in ("engineering_officer", "supply_officer"):
    give_role(u, role)
eng = person(username="syn.fid.eng.${RUN}")
give_role(eng, "engineering_officer")
enga = person(username="syn.fid.enga.${RUN}")
give_role(enga, "engineering_approver")
supo = person(username="syn.fid.supo.${RUN}")
give_role(supo, "supply_officer")
ce, ca, cs = ecaller(eng), ecaller(enga), ecaller(supo)
doc = new_dxf("R2013")
doc.header["$INSUNITS"] = 5
msp = doc.modelspace()
for g in range(3):
    x = g * 80.0
    msp.add_lwpolyline([(x, 0), (x + 60, 0), (x + 60, 25 + 5 * g), (x, 25 + 5 * g)], close=True, dxfattribs={"color": 1})
    msp.add_text(f"تیغه ساختگی {g}", dxfattribs={"height": 2}).set_placement((x + 5, 5))
buf = _io.StringIO()
doc.write(buf)
data = buf.getvalue().encode("utf-8")
skey = storage.new_storage_key()
obj = stored_object(sha256=hashlib.sha256(data).hexdigest(), size=len(data), storage_key=skey, key_ref=storage.write(skey, data))
drv = revision(document(eng), eng, obj=obj, upload_type_id="dxf", original_name="syn_fid_V1_01.01.01.dxf")
DocumentRevision.objects.filter(pk=drv.pk).update(scan_status="CLEAN", scanned_at=Now(), scanner_version="syn")
art, _ = dxf.register_dxf_artifact(ce, document_revision_id=drv.pk, purpose="DIE")
run, _ = dxf.start_extraction(ce, art.pk)
dxf.execute_extraction(RequestContext(Actor.system()), run.pk)
# page 8 / 9: dies (one approved with its revision), page 10: a fabrication request at stage 3
dies = [f3.die(eng, die_name=f"تیغه ساختگی {i} {SYN}", product=prod, material=("WOOD", "METAL")[i % 2]) for i in range(3)]
d9 = f3.die(eng, die_name=f"تیغه پرونده ساختگی {SYN}", product=prod)
drev = f3.approve_revision(DieRevision, f3.die_revision(d9, eng, f3.dxf_artifact(eng, purpose="DIE"), length_mm=Decimal("120.5"), width_mm=Decimal("45")), eng, enga)
Die.objects.filter(pk=d9.pk).update(current_revision=drev, status="ACTIVE")
fr, _ = fabrication.create_fabrication_request(ce, tool_kind="die", revision_id=drev.pk, need_type="NEW", quantity=2, idempotency_key=uuid.uuid4(), similar_check_note=f"مشابه ندارد {SYN}")
fr = fabrication.approve_fabrication_request(ca, fr.pk, expected_version=fr.row_version)
fr = fabrication.accept_fabrication_request(cs, fr.pk, expected_version=fr.row_version, supplier_ref=f"تأمین‌کننده ساختگی {SYN}")
# page 11 / 12: cliches (one disputed code pair with an OPEN conflict) + one cliche with a revision
CLICHE_N = 70
cl = [None] * CLICHE_N
for i in range(CLICHE_N):
    cl[i] = f3.cliche(eng, cliche_code=f"SYF{i:03d}", brand_label=f"برند ساختگی {i % 5} {SYN}", abbreviation=f"SY{i % 5}", model_label=str(i % 9 + 1), size_label=str(i % 4 + 1), length_mm=Decimal(20 + i % 30), width_mm=Decimal(10 + i % 7))
c12 = cl[0]
f3.cliche_revision(c12, eng, length_mm=Decimal("21"), width_mm=Decimal("5.3"))
for ln in ("10", "12"):
    batch, srow = f.staging("cliche")
    Cliche.objects.create(import_batch=batch, staging_row=srow, cliche_code="SYFDUP", brand_label=f"برند ساختگی {SYN}", length_mm=Decimal(ln) * 10, width_mm=Decimal("50"), source_dim_unit="CM", source_length=Decimal(ln), source_width=Decimal("5"), status="IMPORTED_UNVERIFIED", provenance_kind="IMP", created_by=eng)
cliches.raise_cliche_conflict(ce, "SYFDUP")
# page 13: jigs (one approved), page 14: a skiving plan with three regions, page 17: a technical package
jigs = [tools.create_jig(ce, style_revision_id=rev.pk, jig_type="syn_jig", name_fa=f"مقر ساختگی {i} {SYN}") for i in range(3)]
jr = f3.approve_revision(JigRevision, f3.jig_revision(jigs[0], eng, dxf_artifact=f3.dxf_artifact(eng, purpose="JIG"), pattern_dxf_artifact=f3.dxf_artifact(eng, purpose="PATTERN")), eng, enga)
Jig.objects.filter(pk=jigs[0].pk).update(current_revision=jr, status="ACTIVE")
plan = tools.create_skiving_plan(ce, style_revision_id=rev.pk, piece_label=f"قطعه ساختگی {SYN}", material_ref="چرم ساختگی")
regions = [{"region_label": f"ناحیه {k}", "edge_ref": f"لبه {k}", "skiving_kind": "ساده", "target_f_label": f"F{k + 6}", "width_mm": str(6 + 2 * k)} for k in range(3)]
tools.create_revision("skiving", ce, plan.pk, change_reason="نسخه ساختگی", content={"regions": regions})
pkg = packages.create_package(ce, style_revision_id=rev.pk)
# ---- PHASE_04 (04.8): pages 5 / 6 (an issued production sheet), 15 (an APPROVED BOM tree with ten lines of five roles) and
# 16 (an APPROVED OPC of six operations with dependencies; times stay «استاندارد منتشرشده ندارد": no study is
# invented). Synthetic only: SYN-* material codes (never a Rahkaran code), synthetic people, a fresh confirmed order
# serial whose style revision gets its own released technical package (maker eng != approver enga).
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools.phase02_engine import confirmed_order, holder as h2
from platform_core.engineering import bom, opc, production_sheets, release
from platform_core.engineering.bom_models import BomNode, BomRevision
from platform_core.engineering.models import DxfArtifact, TechnicalPackage
from platform_core.engineering.opc_models import OpcRevision
from platform_core.material.models import MaterialItem
from platform_core.product_identity.models import Serial
from django.db.models.functions import Now as Now4
f4.ensure_phase04_catalogue()
po4 = person(username="syn.fid.po4.${RUN}")
give_role(po4, "planning_officer")
o4 = confirmed_order(h2("commercial_officer"), h2("planning_officer"))
serial4 = Serial.objects.filter(customer_id=o4.customer_id).order_by("serial_value").first()
sr4 = serial4.style_revision
area = f4.uom("AREA", code="SYN_FT2_${RUN.toUpperCase()}", label_fa=f"فوت مربع ساختگی {SYN}")
cnt = f4.uom("COUNT", code="SYN_PC_${RUN.toUpperCase()}", label_fa=f"عدد ساختگی {SYN}")
mats = {k: f4.material(u4, code=f"SYN-{k}-${RUN.toUpperCase()}", canonical_name_fa=f"{n} ساختگی {SYN}") for k, n, u4 in (("ML", "چرم اصلی", area), ("EX", "خرجکار", area), ("LN", "آستر", area), ("BK", "لایی", area), ("HW", "سرزیپ", cnt))}
MaterialItem.objects.filter(pk__in=[m.pk for m in mats.values()]).update(status="ACTIVE")
for m in mats.values(): m.refresh_from_db()
art4 = f3.dxf_artifact(eng, purpose="PATTERN", style_revision=sr4)
DxfArtifact.objects.filter(pk=art4.pk).update(status="CURRENT_APPROVED", approved_by=enga, approved_at=Now4())
_d4, drev4 = f3.approved_die(eng, enga)
pkg4 = packages.create_package(ce, style_revision_id=sr4.pk)
for kind, ref in (("PATTERN_DXF", art4.pk), ("DIE_REVISION", drev4.pk)):
    pkg4 = TechnicalPackage.objects.get(pk=pkg4.pk)
    packages.add_package_item(ce, pkg4.pk, item_kind=kind, ref_id=ref, expected_version=pkg4.row_version)
pkg4 = packages.submit_package(ce, pkg4.pk, expected_version=TechnicalPackage.objects.get(pk=pkg4.pk).row_version)
pkg4 = packages.decide_package(ca, pkg4.pk, approve=True, expected_version=pkg4.row_version)
b4 = bom.create_bom_revision(ce, style_revision_id=sr4.pk)
root4 = BomNode.objects.get(bom_revision=b4, parent_node__isnull=True).pk
def bv(): return BomRevision.objects.get(pk=b4.pk).row_version
asm_body = bom.add_node(ce, b4.pk, expected_version=bv(), parent_node_id=root4, node_kind="ASSEMBLY", name_fa=f"مجموعه بدنه {SYN}", qty_per_parent="1", qty_uom=cnt.code)
asm_strap = bom.add_node(ce, b4.pk, expected_version=bv(), parent_node_id=root4, node_kind="ASSEMBLY", name_fa=f"مجموعه بند {SYN}", qty_per_parent="1", qty_uom=cnt.code)
p_body = bom.add_node(ce, b4.pk, expected_version=bv(), parent_node_id=asm_body.pk, node_kind="PART", name_fa=f"بدنه {SYN}", qty_per_parent="1", qty_uom=cnt.code, cut_qty_per_unit=2, die_revision_id=drev4.pk, pattern_dxf_artifact_id=art4.pk)
p_pocket = bom.add_node(ce, b4.pk, expected_version=bv(), parent_node_id=asm_body.pk, node_kind="PART", name_fa=f"جیب {SYN}", qty_per_parent="1", qty_uom=cnt.code, cut_qty_per_unit=1)
p_strap = bom.add_node(ce, b4.pk, expected_version=bv(), parent_node_id=asm_strap.pk, node_kind="PART", name_fa=f"بند {SYN}", qty_per_parent="1", qty_uom=cnt.code, cut_qty_per_unit=2)
# the mockup's material table holds 1 main leather + 5 extra leathers + 2 linings (its «بدون محدودیت تعداد» demo);
# the synthetic BOM has the same row mix plus a backing and a hardware row (synthetic quantities, labelled SYN)
LINES4 = [(p_body, "MAIN_LEATHER", "ML", "4.2", area, "0.12")]
LINES4 += [(n4, "EXTRA_LEATHER", "EX", q4, area, "0.08") for n4, q4 in ((p_pocket, "0.6"), (p_body, "0.5"), (p_strap, "0.4"), (p_pocket, "0.3"), (p_body, "0.2"))]
LINES4 += [(p_body, "LINING", "LN", "0.3", area, "0.05"), (p_pocket, "LINING", "LN", "0.2", area, "0.05")]
LINES4 += [(p_pocket, "BACKING", "BK", "0.4", area, "0.03"), (p_strap, "HARDWARE", "HW", "2", cnt, "0")]
for node, role, key, qty, unit, rate in LINES4:
    bom.add_line(ce, b4.pk, expected_version=bv(), node_id=node.pk, role_code=role, material_code=mats[key].code, material_text=mats[key].canonical_name_fa, net_qty=qty, qty_uom=unit.code, waste_source="LINE", waste_rate=rate, waste_reason=f"مقدار ساختگی مهندس {SYN}")
bom.submit_bom_revision(ce, b4.pk, expected_version=bv())
bom.decide_bom_revision(ca, b4.pk, approve=True, expected_version=bv())
o4r = opc.create_opc_revision(ce, style_revision_id=sr4.pk)
def ov(): return OpcRevision.objects.get(pk=o4r.pk).row_version
ops4 = {}
for seq, title, kind in (("10", "لمینت", "MANUAL"), ("20", "داغی", "MANUAL"), ("30", "رنگ", "MANUAL"), ("40", "خشک‌شدن", "WAIT"), ("50", "قطعه‌سازی", "MANUAL"), ("60", "کلاف", "MANUAL")):
    ops4[seq] = opc.add_operation(ce, o4r.pk, expected_version=ov(), seq_label=seq, title_fa=f"{title} ساختگی", op_kind=kind, max_persons=0 if kind == "WAIT" else 1)
for a4, b4s in (("10", "20"), ("10", "30"), ("30", "40"), ("20", "50"), ("40", "50"), ("50", "60")):
    opc.add_dependency(ce, o4r.pk, predecessor_id=ops4[a4].pk, successor_id=ops4[b4s].pk, expected_version=ov())
opc.submit_opc_revision(ce, o4r.pk, expected_version=ov())
opc.decide_opc_revision(ca, o4r.pk, approve=True, expected_version=ov())
release.release_technical_package(ca, pkg4.pk, expected_version=TechnicalPackage.objects.get(pk=pkg4.pk).row_version)
sheet4, _ = production_sheets.issue_production_sheet(ecaller(po4), serial4.pk, form_code="PRD-SYN-FID")
# ---- PHASE_05 (05.5): pages 3 / 30 / 31 / 32 / 51 - the synthetic planning world of e2e/phase05-seed.ts with a committed
# schedule (TENTATIVE commitments), a DRAFT program version, a solved WHAT_IF transfer scenario and machine downtimes.
${worldPy(RUN, { commit: true, programNo: "7" })}
# ---- PHASE_06 (06.5): pages 18 / 19 / 20 / 24 / 43 / 44 / 49 - the synthetic warehouse world of e2e/phase06-seed.ts
# (a separation of the first serial, lots / hold / GAPs / count, an import profile and a synthetic workbook import;
# the snapshot accounting and reconciliation run on the reviewed registry: DEC-015 (a) / DEC-016 (c) APPROVED, 06.8).
${world6Py(RUN)}
print("FIDSEED:" + json.dumps({"p5": world5, "p6": world6, "person": {"username": u.username, "secret": b32, "user_id": str(u.pk)},
      "product_id": str(prod.pk), "style_id": str(sty.pk), "serial_id": str(serial_id), "order_id": str(o.pk),
      "dxf_artifact_id": str(art.pk), "die_id": str(d9.pk), "fabrication_request_id": str(fr.pk),
      "cliche_id": str(c12.pk), "skiving_plan_id": str(plan.pk), "technical_package_id": str(pkg.pk),
      "bom_revision_id": str(b4.pk), "opc_revision_id": str(o4r.pk), "production_sheet_id": str(sheet4.pk)}))
`;

interface FidSeed {
  person: Person;
  p5: World5;
  p6: World6;
  product_id: string;
  style_id: string;
  serial_id: string;
  order_id: string;
  dxf_artifact_id: string;
  die_id: string;
  fabrication_request_id: string;
  cliche_id: string;
  skiving_plan_id: string;
  technical_package_id: string;
  bom_revision_id: string;
  opc_revision_id: string;
  production_sheet_id: string;
}

function seed(): FidSeed {
  const python = process.env.E2E_PYTHON;
  if (!python) throw new Error("E2E_PYTHON not set (run through scripts/e2e.sh / npm run fidelity)");
  const r = spawnSync(python, ["manage.py", "shell", "-c", SEED], { cwd: path.join(REPO, "backend"), encoding: "utf8", env: process.env });
  if (r.status !== 0) throw new Error(`fidelity seed failed (exit ${String(r.status)}): ${r.stderr.slice(-800)}`);
  const line = r.stdout.split(/\r?\n/).find((l) => l.startsWith("FIDSEED:"));
  if (!line) throw new Error("fidelity seed printed no result");
  return JSON.parse(line.slice("FIDSEED:".length)) as FidSeed;
}

// ------------------------------------------------------------------------------------------- mockups
function mockupProbes(def: MockupDef): Probe[] {
  return def.regions.map((r) => ({ id: r.id, kind: r.kind, frame: r.frame, selector: r.selector, ...(r.children ? { children: r.children } : {}), ...(r.items ? { items: r.items } : {}) }));
}

function mockupUrl(def: MockupDef): string {
  return pathToFileURL(path.join(REPO, def.html)).href + (def.query ?? "");
}

async function openMockup(browser: Browser, def: MockupDef, w: Width, height: number = HEIGHTS[w]): Promise<Page> {
  const page = await browser.newPage({ viewport: { width: w, height }, locale: "fa-IR" });
  await page.goto(mockupUrl(def));
  if (def.mockup_click) await page.click(def.mockup_click); // page 6: the listGH view of 05_06_prd_listgh
  await page.waitForTimeout(400); // the catalogue renders with JS and short CSS transitions
  if (def.mockup_click) {
    // its switchTab scrolls smoothly to the top: let that finish, then pin the origin
    await page.waitForTimeout(600);
    await page.evaluate(() => { window.scrollTo({ top: 0, left: 0, behavior: "instant" }); });
    await page.waitForFunction(() => window.scrollY === 0);
  }
  return page;
}

async function extract(browser: Browser, def: MockupDef): Promise<PageSpec> {
  const regions: SpecRegion[] = def.regions.map((r) => ({
    id: r.id,
    label_fa: r.label_fa,
    kind: r.kind,
    frame: r.frame,
    ...(r.later_phase ? { later_phase: r.later_phase } : {}),
    children: [],
    widths: {},
  }));
  const widths: PageSpec["widths"] = {};
  for (const w of WIDTHS) {
    const page = await openMockup(browser, def, w);
    const m = await measure(page, mockupProbes(def), def.content_selector, ".btn.primary", false);
    await page.close();
    widths[`${w}`] = { content_pad_px: m.content_pad_px };
    for (const [i, r] of def.regions.entries()) {
      const got = m.regions[r.id];
      const spec = regions[i];
      if (!spec) continue;
      if (w === 1440) spec.children = [...(got?.children ?? []), ...(r.extra_children ?? [])];
      spec.widths[`${w}`] =
        got?.visible && got.box
          ? {
              box: round(got.box),
              ...(r.items ? { items: got.items } : {}),
              radius: got.radius,
              border: got.border,
              shadow: got.shadow,
              heading_px: got.heading_px,
              ...(got.form ? { form: { features: Object.fromEntries(Object.entries(got.form).filter(([k]) => !(r.form_skip ?? []).includes(k))), ...(r.data_rows || DATA_ROW_KINDS.includes(r.kind) ? { data_rows: true } : {}) } } : {}),
            }
          : null;
    }
  }
  return {
    schema: 1,
    page: def.page,
    title_fa: def.title_fa,
    route: def.route,
    ready_testid: def.ready_testid,
    ...(def.after_load ? { after_load: def.after_load } : {}),
    authored: "extracted",
    source_note: `Extracted by fidelity.spec.ts (FIDELITY_EXTRACT=1) from ${def.html}${def.query ?? ""} rendered at ${WIDTHS.join("/")} (Playwright, channel ${process.env.E2E_BROWSER_CHANNEL ?? "chromium"}). Region selectors: config.ts.`,
    mockup: { html: def.html, ...(def.query ? { query: def.query } : {}), files: def.files.map((f) => ({ path: f, sha256: sha256(f) })) },
    excluded: def.excluded,
    widths,
    regions,
  };
}

function round(b: { x: number; y: number; w: number; h: number }) {
  const r = (x: number) => Math.round(x * 10000) / 10000;
  return { x: r(b.x), y: r(b.y), w: r(b.w), h: r(b.h) };
}

function readSpec(page: string): PageSpec {
  return JSON.parse(fs.readFileSync(specPath(page), "utf8")) as PageSpec;
}

// --------------------------------------------------------------------------------------------- built
/** REV-0481: the built page must be scored in its real brand font. With a symlinked node_modules outside the Vite
 * root, Vite refuses the Vazirmatn file (403, outside the serving allow list) and the page silently falls back to
 * a system font, which changed the 768 scores of pages 05/06 by about 9-12 points. Fail instead of scoring that. */
async function expectBrandFont(page: Page): Promise<void> {
  await expect
    .poll(
      () => page.evaluate(() => Array.from(document.fonts).filter((f) => f.family.replace(/["']/g, "") === "Vazirmatn").map((f) => f.status).join(",")),
      { message: "Vazirmatn font not loaded (node_modules outside the Vite root? see e2e/fidelity/README.md)", timeout: 10_000 },
    )
    .toMatch(/^loaded(,loaded)*$/);
}

/** REV-0481: wait until the layout is settled (the content box and page height are equal in two samples 100 ms apart). */
async function waitLayoutStable(page: Page): Promise<void> {
  let last = "";
  for (let i = 0; i < 30; i++) {
    const now = await page.evaluate(() => {
      const r = document.querySelector("main#main")?.getBoundingClientRect();
      return JSON.stringify([r?.x, r?.y, r?.width, r?.height, document.documentElement.scrollHeight, document.documentElement.scrollWidth]);
    });
    if (now === last) return;
    last = now;
    await page.waitForTimeout(100);
  }
  throw new Error("layout did not settle within 3 s");
}

async function loadOnce(s: Session, spec: PageSpec, route: string): Promise<boolean> {
  await s.page.goto("/#/"); // leave the page first: a same-hash goto keeps the old view state (open tab)
  await expect(s.page.getByTestId("page-home")).toBeVisible();
  await s.page.goto(`/#${route}`);
  if (spec.after_load === "open-order-tab") {
    await expect(s.page.getByTestId("serial-summary")).toBeVisible();
    await s.page.getByRole("tab", { name: "سفارش" }).click();
  }
  if (spec.after_load === "open-cut-tab") {
    await expect(s.page.getByTestId("sheet-materials")).toBeVisible();
    await s.page.getByRole("tab", { name: "لیست قطعات برش (listGH)" }).click();
  }
  await expect(s.page.getByTestId(spec.ready_testid)).toBeVisible();
  await s.page.evaluate(() => document.fonts.ready);
  await expectBrandFont(s.page);
  await s.page.waitForLoadState("networkidle");
  await expect(s.page.locator(".state--loading")).toHaveCount(0); // every DataView has its data
  // a transient dev-server refusal (Vite proxy ECONNREFUSED under load) shows an error / stale state: never score it
  return (await s.page.locator('[data-testid="state-error"], [data-testid="state-stale"]').count()) === 0;
}

async function openBuilt(s: Session, spec: PageSpec, route: string, w: Width): Promise<void> {
  await s.page.setViewportSize({ width: w, height: HEIGHTS[w] });
  let clean = false;
  for (let attempt = 1; attempt <= 3 && !clean; attempt++) {
    clean = await loadOnce(s, spec, route);
    if (!clean) await s.page.reload();
  }
  expect(clean, `page ${spec.page} at ${w}: an error / stale state stayed after 3 loads`).toBe(true);
  await s.page.evaluate(() => { window.scrollTo(0, 0); });
  await waitLayoutStable(s.page);
}

function builtProbes(spec: PageSpec): Probe[] {
  return spec.regions.map((r) => ({ id: r.id, kind: r.kind, frame: r.frame, selector: `[data-fid="${r.id}"]` }));
}

async function sideBySide(browser: Browser, left: Buffer, right: Buffer, w: Width, file: string): Promise<void> {
  const scale = w >= 1000 ? 0.5 : 1;
  const colW = Math.round(w * scale);
  const page = await browser.newPage({ viewport: { width: colW * 2 + 48, height: 600 } });
  const img = (b: Buffer) => `data:image/png;base64,${b.toString("base64")}`;
  await page.setContent(`<!doctype html><html dir="ltr"><body style="margin:0;background:#ddd;font:14px sans-serif">
    <div style="display:flex;gap:16px;padding:8px;align-items:flex-start">
    <figure style="margin:0;width:${colW}px"><figcaption>mockup (handoff design catalogue)</figcaption><img style="width:${colW}px" src="${img(left)}"></figure>
    <figure style="margin:0;width:${colW}px"><figcaption>built (E2E seed, synthetic data)</figcaption><img style="width:${colW}px" src="${img(right)}"></figure>
    </div></body></html>`);
  await page.evaluate(async () => {
    await Promise.all(Array.from(document.images).map((i) => (i.complete ? Promise.resolve() : new Promise((ok) => { i.onload = ok; }))));
  });
  await page.screenshot({ path: file, fullPage: true, type: "jpeg", quality: 70 });
  await page.close();
}

async function mockupShot(browser: Browser, spec: PageSpec, w: Width): Promise<Buffer> {
  const def = MOCKUPS.find((m) => m.page === spec.page);
  if (def) {
    const page = await openMockup(browser, def, w);
    const b = await page.screenshot({ fullPage: true });
    await page.close();
    return b;
  }
  // PHASE_03 hand pages: the contact sheet (one desktop render per page)
  const sheet = SHEET_FRAMES[spec.page];
  if (sheet) return fs.readFileSync(path.join(REPO, sheet.file));
  // hand pages: the concept PNG for that width class (README.md)
  const png = spec.mockup.files.find((f) => (w >= 1000 ? f.path.includes("مدیریت") : f.path.includes("کنترل")));
  if (!png) throw new Error(`no concept PNG for page ${spec.page}`);
  return fs.readFileSync(path.join(REPO, png.path));
}

// ------------------------------------------------------------------------------------------ structure
type Crops = Record<string, { w: number; h: number; px: number[] }>;

/** Render the page at its full content height (same width), measure the region rectangles and screenshot it. The
 * rectangles come back in screenshot px; `view` is the visible viewport in screenshot px (README "Structure"). */
async function tallShot(page: Page, w: Width, probes: Probe[], content: string, primary: string, built: boolean): Promise<{ png: Buffer; m: PageMeasure; view: CapturePlan["view"] }> {
  const full = await page.evaluate(() => Math.max(document.documentElement.scrollHeight, document.body.scrollHeight));
  const height = Math.min(STRUCTURE.maxShotH, Math.max(HEIGHTS[w], full));
  await page.setViewportSize({ width: w, height });
  await page.waitForTimeout(400);
  // README "Structure" (RTL crop fix): measure at the start scroll position (where the spec boxes were extracted and
  // the page is scored); an overflowing page is captured over its whole scroll width and the rectangles translated
  // by the RTL scroll origin. The same rule for the mockup and the built page, every page and width.
  await page.evaluate(() => { window.scrollTo(0, 0); });
  const m = await measure(page, probes, content, primary, built);
  const doc = await page.evaluate(() => ({ dir: getComputedStyle(document.documentElement).direction, sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, sx: window.scrollX }));
  const plan = capturePlan(doc.dir, doc.sw, doc.cw, doc.sx, w);
  for (const reg of Object.values(m.regions)) if (reg?.px) reg.px = { ...reg.px, x: reg.px.x + plan.dx };
  // audit trail in run.log: which captures used the full-width path (only overflowing pages)
  if (plan.fullWidth) console.log(`fidelity capture: full width ${doc.sw} (viewport ${w}, ${doc.dir}, dx ${plan.dx}) ${built ? "built" : "mockup"} ${page.url().replace(/^.*\/(handoff|#)/, "$1")}`);
  const png = plan.fullWidth ? await page.screenshot({ fullPage: true, clip: { x: 0, y: 0, width: doc.sw, height } }) : await page.screenshot({ fullPage: false });
  await page.setViewportSize({ width: w, height: HEIGHTS[w] });
  await page.waitForTimeout(200);
  return { png, m, view: plan.view };
}

/** The mockup's region crops at one width (HTML mockup: rendered; hand pages: the concept PNG) and their grids. */
async function mockupCrops(browser: Browser, helper: Page, spec: PageSpec, w: Width): Promise<{ crops: Crops; grids: Record<string, CropReq["grid"]> }> {
  const key = `${w}` as const;
  const reqs: CropReq[] = [];
  let png: Buffer;
  const def = MOCKUPS.find((m) => m.page === spec.page);
  if (def) {
    const page = await openMockup(browser, def, w);
    const shot = await tallShot(page, w, mockupProbes(def), def.content_selector, ".btn.primary", false);
    await page.close();
    png = shot.png;
    for (const r of spec.regions) {
      const px = shot.m.regions[r.id]?.px;
      // a mockup element wider than the screen (page 08 tables at 768 / 390): crop its intersection with the
      // visible viewport, like the clamped spec box (README "PHASE_03 pages"); a no-op for every region inside it
      const rect = px ? clampToView(px, shot.view) : null;
      if (r.widths[key] && rect) reqs.push({ id: r.id, rect, grid: gridFor(rect) });
    }
  } else if (SHEET_FRAMES[spec.page]) {
    // PHASE_03 hand pages (README.md "PHASE_03 hand pages"): the region's 1440 box mapped into the contact sheet, at
    // every width (the sheet holds one desktop render; there is no tablet / phone picture)
    const sheet = SHEET_FRAMES[spec.page];
    if (!sheet) throw new Error(`no sheet frame for page ${spec.page}`);
    png = fs.readFileSync(path.join(REPO, sheet.file));
    for (const r of spec.regions) {
      const at = r.widths["1440"];
      if (!at || !r.widths[key]) continue;
      const rect =
        r.frame === "content"
          ? { x: sheet.content.x + at.box.x * sheet.content.w, y: sheet.content.y + at.box.y * sheet.content.w, w: at.box.w * sheet.content.w, h: at.box.h * sheet.content.w }
          : { x: sheet.origin.x + at.box.x * sheet.page_w, y: sheet.origin.y + at.box.y * sheet.page_w, w: at.box.w * sheet.page_w, h: at.box.h * sheet.page_w };
      reqs.push({ id: r.id, rect, grid: gridFor(rect) });
    }
  } else {
    // hand pages (README.md "Structure"): spec boxes mapped into the concept PNG of the width class
    const frame = w >= 1000 ? HAND_FRAMES.desktop : HAND_FRAMES.mobile;
    png = fs.readFileSync(path.join(REPO, CATALOG, "01_02_concepts", frame.file));
    for (const r of spec.regions) {
      const at = r.widths[key];
      if (!at) continue;
      let rect: CropReq["rect"] | null = null;
      if (r.frame === "content") rect = { x: frame.content.x + at.box.x * frame.content.w, y: frame.content.y + at.box.y * frame.content.w, w: at.box.w * frame.content.w, h: at.box.h * frame.content.w };
      else if (frame.page_w !== null && w >= 1000) rect = { x: at.box.x * frame.page_w, y: at.box.y * frame.page_w, w: at.box.w * frame.page_w, h: at.box.h * frame.page_w };
      if (rect) reqs.push({ id: r.id, rect, grid: gridFor(rect) });
    }
  }
  const crops = await grayCrops(helper, png, reqs, STRUCTURE.oversample);
  return { crops, grids: Object.fromEntries(reqs.map((q) => [q.id, q.grid])) };
}

/** Structure SSIM per region at one width (null = no mockup image for that region). The page stays at HEIGHTS[w]. */
async function structureOf(browser: Browser, helper: Page, s: Session, spec: PageSpec, w: Width): Promise<Record<string, number | null>> {
  const mk = await mockupCrops(browser, helper, spec, w);
  const shot = await tallShot(s.page, w, builtProbes(spec), "main#main", ".btn--primary", true);
  const reqs: CropReq[] = [];
  for (const [id, grid] of Object.entries(mk.grids)) {
    const rect = shot.m.regions[id]?.px;
    if (rect) reqs.push({ id, rect, grid });
  }
  const bc = await grayCrops(helper, shot.png, reqs, STRUCTURE.oversample);
  const out: Record<string, number | null> = {};
  for (const r of spec.regions) {
    if (!r.widths[`${w}`]) continue;
    const m = mk.crops[r.id];
    const b = bc[r.id];
    out[r.id] = !m ? null : b ? Math.round(structureSimilarity(m, b) * 10000) / 10000 : 0;
  }
  return out;
}

// ---------------------------------------------------------------------------------------------- page 34 states
// The employer's rule is one threshold for every measured cell, so page 34 is scored in each state that changes its
// content (REV-1221), always, not behind a switch. The mockup and its spec are the same for all of them.
/** `noShot`: a state with amounts that only the owner may see is measured, but no picture of it is kept (P10-D16). */
interface Variant { noShot?: boolean; id: string; title: string; route: string; reasons: number | null; session?: Session; ready?: () => Promise<unknown>; before?: () => Promise<unknown>; after?: () => Promise<unknown> }
const P34_VARIANTS = 20;
const P38_VARIANTS = 8;
/** Every problem code of the contract with a component that can carry it. */
const ALL_REASONS: readonly (readonly [string, string])[] = [
  ["MATERIAL", "MATERIAL_PRICE_MISSING"], ["MATERIAL", "MATERIAL_PRICE_EXPIRED"], ["MATERIAL", "UOM_CONVERSION_MISSING"], ["MATERIAL", "BOM_INCOMPLETE"],
  ["LABOUR", "RATE_MISSING"], ["MACHINE", "TIME_STANDARD_MISSING"], ["OVERHEAD", "COMPONENT_POLICY_MISSING"],
];

/** What rule p10-standard-cost-3 left open. */
const OLD_RULE: typeof ALL_REASONS = (["SETUP_MACHINE", "TOOLING", "PACKAGING", "FIXED_ORDER", "WAITING"] as const).map((c) => [c, "COMPONENT_POLICY_MISSING"] as const);

async function p34Variants(viewer: Session, fin: Session, com: Session, owner: Session, sd: SeedFidelity10): Promise<Variant[]> {
  const page = viewer.page;
  const at = (id: string): string => `/pricing/estimates/${id}`;
  // a new estimate of the running server, made through the UI: complete, not reviewed yet
  await page.goto(`/#${at(sd.w.estimate_id)}`);
  await page.getByTestId("calc-quantity").fill("750");
  await page.getByTestId("calc-submit").click();
  await expect(page.getByTestId("kpi-quantity")).toContainText("۷۵۰");
  await expect(page.getByTestId("estimate-completeness")).toContainText("کامل");
  const fresh = new URL(page.url()).hash.slice(1);
  // [simulated]: the server's answer for the complete estimate, rewritten to carry exactly these gaps
  const url = `**/api/v1/costing/estimates/${sd.w.estimate_id}`;
  const rewritten = (id: string, title: string, gaps: readonly (readonly [string, string])[], more: Record<string, unknown> = {}): Variant => ({
    id, title, route: at(sd.w.estimate_id), reasons: new Set(gaps.map(([, p]) => p)).size,
    before: () => page.route(url, async (r) => {
      const answer = await r.fetch({ maxRetries: 3 });
      const e = (await answer.json()) as { lines: Record<string, unknown>[] };
      const hit = new Set(gaps.map(([c]) => c));
      const lines = [...e.lines.filter((l) => !hit.has(String(l.component))), ...gaps.map(([component, problem]) => ({ ...e.lines[0], component, problem, amount_rial: null, price_revision_id: null, rate_revision_id: null }))];
      await r.fulfill({ response: answer, json: { ...e, lines, completeness: "INCOMPLETE", status: "CALCULATED", problem_count: gaps.length, total_amount_rial: null, unit_cost_rial: null, ...more } });
    }),
    after: () => page.unroute(url),
  });
  const BASES = /\/api\/v1\/costing\/estimate-bases\?/;
  const LISTS = /\/api\/v1\/costing\/(estimates|quotes)\?/;
  const all: Variant[] = [
    { id: "34", title: "COMPLETE, reviewed", route: at(sd.w.estimate_id), reasons: null, ready: () => expect(page.getByTestId("in-overhead")).toHaveCount(4) },
    { id: "34-new", title: "COMPLETE, made through the UI, not reviewed", route: fresh, reasons: null, ready: () => expect(page.getByTestId("estimate-completeness")).toContainText("کامل") },
    {
      id: "34-toman", title: "the estimate of 34, amounts shown in toman", route: at(sd.w.estimate_id), reasons: null,
      ready: async () => { await page.getByTestId("calc-currency").selectOption("IRT"); await expect(page.getByTestId("kpi-total")).toContainText("تومان"); },
      after: async () => { await page.getByTestId("calc-currency").selectOption("IRR"); },
    },
    { id: "34-labour", title: "INCOMPLETE: no labour rate", route: at(sd.gaps.labour), reasons: 1 },
    { id: "34-overhead", title: "INCOMPLETE: no overhead rate", route: at(sd.gaps.overhead), reasons: 1 },
    { id: "34-inputs", title: "INCOMPLETE: no labour, machine and overhead rate, no material price", route: at(sd.gaps.inputs), reasons: 2 },
    { id: "34-waiting", title: "INCOMPLETE: work minutes on a waiting operation, no rule", route: at(sd.gaps.waiting), reasons: 1 },
    { id: "34-hidden", title: "finance manager, hidden labour rate: no amount", route: at(sd.w.hidden_estimate_id), reasons: null, session: fin, ready: () => expect(fin.page.getByTestId("breakdown-restricted")).toContainText("پنهان") },
    {
      id: "34-owner", title: "owner, his estimate to review, amounts not shown yet", route: at(sd.w.hidden_estimate_id), reasons: null, session: owner,
      before: () => { ageMfa10(sd.people.owner.username); return Promise.resolve(); }, ready: () => expect(owner.page.getByTestId("amounts-show")).toBeVisible(),
    },
    // before the fresh MFA of the next state: afterwards the list holds amounts of estimates that only the owner may see
    { id: "34-owner-finance", title: "owner, an estimate that Finance reviews", route: at(sd.w.aged.calculated_id), reasons: null, session: owner, ready: () => expect(owner.page.getByTestId("review-by")).toContainText("مدیر مالی") },
    {
      id: "34-owner-open", noShot: true, title: "owner, the same estimate after a fresh MFA", route: at(sd.w.hidden_estimate_id), reasons: null, session: owner,
      ready: async () => {
        await expect(owner.page.getByTestId("amounts-show").or(owner.page.getByTestId("estimate-review"))).toBeVisible();
        if (await owner.page.getByTestId("amounts-show").isVisible()) { await owner.page.getByTestId("amounts-show").click(); await answerStepUp(owner.page, owner.totp, 2000); }
        await expect(owner.page.getByTestId("estimate-review")).toBeVisible();
      },
    },
    { id: "34-commercial", title: "commercial officer, no breakdown", route: at(sd.w.estimate_id), reasons: null, session: com, ready: () => expect(com.page.getByTestId("breakdown-restricted")).toContainText("ریز بها برای نقش شما") },
    { id: "34-outdated", title: "outdated: a price and a rate were replaced", route: at(sd.w.aged.reviewed_id), reasons: null, ready: () => expect(page.getByTestId("calc-submit")).toHaveText("محاسبه دوباره با همین مبنا و تعداد") },
    { id: "34-outdated-fin", title: "finance manager, outdated, review closed", route: at(sd.w.aged.calculated_id), reasons: null, session: fin, ready: () => expect(fin.page.getByTestId("outdated-kinds")).toHaveText("نرخ، قیمت مواد") },
    { id: "34-replaced", title: "outdated: a newer BOM revision, calculate on the present basis", route: at(sd.gaps.replaced), reasons: null, ready: () => expect(page.getByTestId("present-basis")).toContainText("نسخه ۲") },
    { id: "34-estimated", title: "COMPLETE, an estimated time standard", route: at(sd.gaps.estimated), reasons: null, ready: () => expect(page.getByTestId("estimate-chips").getByTestId("estimated-time")).toContainText("زمان تخمینی") },
    {
      id: "34-nobasis", title: "[simulated] outdated, the style has no approved basis now", route: at(sd.gaps.replaced), reasons: null,
      before: () => page.route(BASES, (r) => r.fulfill({ json: { items: [], page: { page_size: 1, next_cursor: null } } })),
      after: () => page.unroute(BASES),
      ready: () => expect(page.getByTestId("calc-why")).toContainText("مبنای تأییدشده‌ای ندارد"),
    },
    {
      id: "34-empty", title: "[simulated] no estimate and no quote yet", route: "/pricing", reasons: null,
      before: () => page.route(LISTS, (r) => r.fulfill({ json: { items: [], page: { page_size: 100, next_cursor: null } } })),
      after: () => page.unroute(LISTS),
      ready: () => expect(page.getByTestId("breakdown-table")).toContainText("هنوز برآوردی ثبت نشده است"),
    },
    rewritten("34-all", "[simulated] INCOMPLETE: every reason of the contract", ALL_REASONS),
    rewritten("34-old", "[simulated] an estimate of the older rule: these costs have no rule", OLD_RULE, { rule_version: "p10-standard-cost-3", in_overhead_rate: [], outdated_kinds: ["CALCULATION_RULE"] }),
  ];
  expect(all).toHaveLength(P34_VARIANTS);
  return all;
}

// ---------------------------------------------------------------------------------------------- page 38 states (10.5b)
const PERMISSIONS = "**/api/v1/me/permissions";
/** [simulated]: the caller's permissions without some of them. */
async function withoutPermissions(page: Page, drop: (action: string) => boolean): Promise<void> {
  await page.route(PERMISSIONS, async (r) => {
    const answer = await r.fetch({ maxRetries: 3 });
    await r.fulfill({ response: answer, body: (await answer.text()).replace(/"((?:hr|costing)\.[a-z_.]+)"/g, (all, p: string) => (drop(p) ? `"closed.${p}"` : all)) });
  });
  await page.reload(); // the permissions are read once per page load
}
async function allPermissions(page: Page): Promise<void> {
  await page.unroute(PERMISSIONS);
  await page.reload();
}

/** Page 38 per role, before and after the request list is asked for. No state shows a pay value. */
function p38Variants(viewer: Session, pm: Session, hrm: Session, owner: Session, dep: Session): Variant[] {
  const base = { route: "/hr/skills", reasons: null };
  const load = (s: Session) => async (): Promise<void> => {
    await s.page.getByTestId("pay-list-load").click();
    await answerStepUp(s.page, s.totp, 2000);
    await expect(s.page.getByTestId("pay-request-row").first()).toBeVisible();
    await expect(s.page.getByTestId("pay-value")).toHaveCount(0);
    await expect(s.page.getByTestId("pay-no-name")).toHaveCount(0); // every row names its person
  };
  const closed = (s: Session) => () => expect(s.page.getByTestId("skills-restricted")).toBeVisible();
  return [
    { ...base, id: "38", title: "HR officer, list not asked for", ready: () => expect(viewer.page.getByTestId("labour-run")).toBeVisible() },
    { ...base, id: "38-list", title: "HR officer, list of requests", ready: load(viewer) },
    { ...base, id: "38-pm", title: "production manager, list not asked for", session: pm, ready: closed(pm) },
    { ...base, id: "38-pm-list", title: "production manager, requests at his stage", session: pm, ready: load(pm) },
    { ...base, id: "38-hrm-list", title: "HR manager, list of requests", session: hrm, ready: load(hrm) },
    { ...base, id: "38-owner-list", title: "owner, list of requests", session: owner, ready: load(owner) },
    { ...base, id: "38-deputy-list", title: "deputy of the production manager, the request about him", session: dep, ready: load(dep) },
    { ...base, id: "38-run", title: "[simulated] only hr.labour_rate.run", before: () => withoutPermissions(viewer.page, (p) => p.startsWith("hr.") && p !== "hr.labour_rate.run"), after: () => allPermissions(viewer.page), ready: closed(viewer) },
  ];
}

// ---------------------------------------------------------------------------------------------- tests
test("@fidelity mockup specs: extracted (FIDELITY_EXTRACT=1) or verified against the mockup sha256", async ({ browser }) => {
  fs.mkdirSync(SPEC_DIR, { recursive: true });
  if (process.env.FIDELITY_EXTRACT === "1") {
    const only = (process.env.FIDELITY_EXTRACT_PAGES ?? "").split(",").filter(Boolean);
    for (const def of MOCKUPS.filter((m) => only.length === 0 || only.includes(m.page))) {
      const spec = await extract(browser, def);
      fs.writeFileSync(specPath(def.page), JSON.stringify(spec, null, 2) + "\n", "utf8");
    }
  }
  for (const page of [...MOCKUPS.map((m) => m.page), ...HAND_PAGES.map((h) => h.page)]) {
    expect(fs.existsSync(specPath(page)), `spec of page ${page} (run with FIDELITY_EXTRACT=1)`).toBe(true);
    const spec = readSpec(page);
    for (const f of spec.mockup.files) expect(sha256(f.path), `${f.path} changed since the spec was made: re-extract / re-author`).toBe(f.sha256);
    expect(spec.regions.length).toBeGreaterThan(3);
  }
});

test("@fidelity built pages: score per page per width, baseline + side-by-side screenshots", async ({ browser }) => {
  const only = (process.env.FIDELITY_PAGES ?? "").split(",").filter(Boolean);
  const sd = seed();
  const main = await login(browser, sd.person);
  const seed10 = only.length === 0 || only.some((p) => P10_PAGES.includes(p)) ? seedFidelity10(RUN) : null;
  const p10 = seed10 ? await login(browser, seed10.people.viewer) : null;
  // REV-0481: score the settled layout. The shell animates its content padding (230 ms) when the width class changes
  // (setViewportSize 768 -> 390); a measurement taken inside that transition gave run-to-run score differences.
  // prefers-reduced-motion is the app's own switch that sets every transition duration to 0 (tokens.css).
  for (const x of [main, p10]) await x?.page.emulateMedia({ reducedMotion: "reduce" });
  const p34on = !!seed10 && (only.length === 0 || only.includes("34"));
  const fin = p34on ? await login(browser, seed10.people.fin) : null;
  const com = p34on ? await login(browser, seed10.people.com) : null;
  const p38on = !!seed10 && (only.length === 0 || only.includes("38"));
  const pm = p38on ? await login(browser, seed10.people.pm) : null;
  const owner = p38on || p34on ? await login(browser, seed10.people.owner) : null;
  const hrm = p38on ? await login(browser, seed10.people.hrm) : null;
  const dep = p38on ? await login(browser, seed10.people.dep) : null;
  for (const x of [pm, owner, hrm, fin, com, dep]) await x?.page.emulateMedia({ reducedMotion: "reduce" });
  const p34 = p10 && fin && com && owner && seed10 ? await p34Variants(p10, fin, com, owner, seed10) : [];
  const p38 = p10 && pm && owner && hrm && dep ? p38Variants(p10, pm, hrm, owner, dep) : [];
  const vars: Record<string, string> = {
    product_id: sd.product_id,
    style_id: sd.style_id,
    serial_id: sd.serial_id,
    order_id: sd.order_id,
    dxf_artifact_id: sd.dxf_artifact_id,
    die_id: sd.die_id,
    fabrication_request_id: sd.fabrication_request_id,
    cliche_id: sd.cliche_id,
    skiving_plan_id: sd.skiving_plan_id,
    technical_package_id: sd.technical_package_id,
    bom_revision_id: sd.bom_revision_id,
    opc_revision_id: sd.opc_revision_id,
    production_sheet_id: sd.production_sheet_id,
    program_id: sd.p5.program_id,
    scenario_id: sd.p5.what_if_scenario_id,
    separation_id: sd.p6.separation_id,
    gap_case_id: sd.p6.gap_ids[1] ?? "",
  };
  const shots = path.join(OUT_DIR, "shots");
  fs.mkdirSync(shots, { recursive: true });
  const results: PageResult[] = [];
  const helper = await browser.newPage();
  await helper.setContent("<!doctype html><html><body></body></html>");
  const pages = ["01", "02", "04", "29", "33", "07", "08", "09", "10", "11", "12", "13", "14", "17", "05", "06", "15", "16", "03", "30", "31", "32", "51", "49", "18", "19", "20", "24", "43", "44", ...P10_PAGES].filter((p) => only.length === 0 || only.includes(p));
  for (const page of pages) {
    const spec = readSpec(page);
    const opener = P10_PAGES.includes(page) && p10 ? p10 : main;
    const route = spec.route.replace(/\{(\w+)\}/g, (_m, k: string) => vars[k] ?? `{${k}}`);
    const states: Variant[] = page === "34" ? p34 : page === "38" ? p38 : [{ id: page, title: spec.title_fa, route, reasons: null }];
    for (const v of states) {
      const s = v.session ?? opener;
      await v.before?.();
      const per: WidthResult[] = [];
      for (const w of WIDTHS) {
        await openBuilt(s, spec, v.route, w);
        await v.ready?.();
        await s.page.evaluate(() => { window.scrollTo(0, 0); }); // a click further down scrolled the page (sticky top bar)
        await waitLayoutStable(s.page);
        if (v.reasons !== null) await expect(s.page.getByTestId("why-incomplete").locator("li")).toHaveCount(v.reasons); // the state that the name promises
        const m = await measure(s.page, builtProbes(spec), "main#main", ".btn--primary", true);
        const structure = await structureOf(browser, helper, s, spec, w);
        await s.page.evaluate(() => { window.scrollTo(0, 0); });
        per.push(scoreWidth(spec, w, asBuiltPage(m, w, structure)));
        if (SHOT_WIDTHS.includes(w) && !v.noShot) {
          const built = await s.page.screenshot({ fullPage: true });
          await sideBySide(browser, await mockupShot(browser, spec, w), built, w, path.join(shots, `page-${v.id}-${w}.jpg`));
        }
      }
      results.push({ ...pageResult(spec, per), page: v.id, title_fa: v.title });
      await v.after?.();
    }
  }
  await helper.close();
  for (const x of [main, p10, pm, owner, hrm, fin, com, dep]) await x?.ctx.close();
  const commit = process.env.ALEEKHAN_BUILD_COMMIT ?? "unknown";
  // REV-0481: record whether the measured tree is the commit (reports/ excluded: the run writes there) and the runtime
  const st = spawnSync("git", ["status", "--porcelain", "--untracked-files=no", "--", ".", ":(exclude)reports"], { cwd: REPO, encoding: "utf8" });
  const dirty = st.status === 0 ? st.stdout.split(/\r?\n/).filter(Boolean).map((l) => l.slice(3)) : ["(git status failed)"];
  const tree = dirty.length === 0 ? "clean" : `modified (${dirty.join(", ")})`;
  const env = `node ${process.version}, browser ${browser.version()}, reduced motion, Vazirmatn loaded`;
  const meta = { commit: commit.slice(0, 12), date: new Date().toISOString().slice(0, 10), channel: process.env.E2E_BROWSER_CHANNEL ?? "chromium", tree, env };
  fs.writeFileSync(
    path.join(OUT_DIR, "baseline.json"),
    JSON.stringify({ schema: 1, threshold: THRESHOLD, ...meta, results }, null, 2) + "\n",
    "utf8",
  );
  fs.writeFileSync(path.join(OUT_DIR, "BASELINE.md"), renderMarkdown(results, meta), "utf8");
  for (const r of results) expect(r.widths).toHaveLength(WIDTHS.length);
  if (only.length === 0) expect(results).toHaveLength(pages.length + P34_VARIANTS - 1 + P38_VARIANTS - 1); // the gate run scores every page and every state of 34 and 38
  if (only.length === 0) expect(pages).toHaveLength(34);
  if (process.env.FIDELITY_ENFORCE === "1") for (const r of results) expect(r.min, `page ${r.page}`).toBeGreaterThanOrEqual(THRESHOLD);
});
