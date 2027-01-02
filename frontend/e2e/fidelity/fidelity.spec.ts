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

import { endMessage, failReads, FAILS, isPage7, MESSAGES, showMessage, type Fail, type Message } from "./messages";
import { CATALOG, DATA_ROW_KINDS, HAND_FRAMES, HAND_PAGES, HEIGHTS, MOCKUPS, OUT_DIR, REPO, SHEET_FRAMES, SHOT_WIDTHS, SPEC_DIR, STRUCTURE, THRESHOLD, WIDTHS, type MockupDef, type Width } from "./config";
import { asBuiltPage, grayCrops, measure, type CropReq, type PageMeasure, type Probe } from "./measure";
import { pageResult, renderMarkdown, scoreWidth, type PageResult, type PageSpec, type SpecRegion, type WidthResult } from "./score";
import { capturePlan, clampToView, gridFor, structureSimilarity, type CapturePlan } from "./structure";
import { login, SYN_PW_P2, type Person, type Session } from "../phase02-helpers";
import { worldPy, type World5 } from "../phase05-seed";
import { world6Py, type World6 } from "../phase06-seed";
import { maint51Py } from "../phase07-maint-seed";
import { world7Py } from "../phase07-seed";

test.describe.configure({ mode: "serial" });
test.setTimeout(1_800_000); // 06.5: 34 pages x 4 widths take ~20 min (23 pages fitted 15 min); a run-time limit, not a scoring parameter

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

/** PHASE_07 (07.5): the synthetic shop floor of e2e/phase07-seed.ts for pages 22 / 23 / 28 / 48. The viewer works on its
 * line, supervises it and is production manager. It is seeded right before the first of these pages: its lines, orders
 * and people would otherwise appear on the earlier pages (planning, QA), which are measured with their own data. */
const MORE_LINES = Number(process.env.FIDELITY_MORE_LINES ?? "0");
const moreLines = (n: number): string => `
from datetime import time
from platform_core.devtools import phase05_factories as f5
from platform_core.tests.phase07_calendar import daily_calendar, give_calendar
for i in range(${String(n)}):
    ln = f5.line(title_fa=f"خط ساختگی افزوده {i + 1}")
    give_calendar(ln, daily_calendar(time(0, 0), time(23, 59)))
`;
/** The same aid for long names (REV-1074): every line gets one of 35 to 60 characters. */
const LONG_NAMES = `
from platform_core.resources.models import LineInstance
for i, ln in enumerate(LineInstance.objects.order_by("title_fa")):
    more = " دوخت سفارشی مجلسی" + (" زنانه با پرداخت دستی" if i % 2 else "")
    LineInstance.objects.filter(pk=ln.pk).update(title_fa=f"{ln.title_fa}{more}")
`;
/** More data on the shop floor itself (REV-1961). The two aids above act before page 3, so the line, the people and the
 * stations of pages 22 / 23 / 28 / 48, which are seeded later, never got it. These act right after that floor is seeded, and
 * the same way before page 51, which has its own data. Data only: nothing here touches scoring. All off in the gate run. */
const count = (name: string): number => {
  const n = Number(process.env[name] ?? "0");
  if (!Number.isInteger(n) || n < 0 || n > 60) throw new Error(`${name} must be a whole number from 0 to 60`);
  return n;
};
function oneOf(name: string, known: readonly string[]): string {
  const v = process.env[name] ?? "";
  if (v !== "" && !known.includes(v)) throw new Error(`${name} must be one of ${known.join(", ")}`);
  return v;
}
const FLOOR = {
  longNames: process.env.FIDELITY_FLOOR_LONG_NAMES === "1",
  people: count("FIDELITY_FLOOR_MORE_PEOPLE"),
  entries: count("FIDELITY_FLOOR_MORE_ENTRIES"),
  openStop: process.env.FIDELITY_FLOOR_OPEN_STOP === "1",
  lines: count("FIDELITY_FLOOR_MORE_LINES"),
  // states of the floor and not only more of it (REV-2121)
  noWork: process.env.FIDELITY_FLOOR_NO_WORK === "1",
  noShift: process.env.FIDELITY_FLOOR_NO_SHIFT === "1",
  twoWorks: oneOf("FIDELITY_FLOOR_TWO_WORKS", ["running", "paused"]),
  machinesDown: count("FIDELITY_FLOOR_MACHINES_DOWN"),
  handovers: count("FIDELITY_FLOOR_HANDOVERS"),
  longest: process.env.FIDELITY_FLOOR_LONGEST === "1",
};
/** What the person sees on the page itself (messages.ts, REV-2161, REV-2162): a message, or reads that failed. */
const SHOWN = { message: oneOf("FIDELITY_MESSAGE", MESSAGES) as Message | "", fail: oneOf("FIDELITY_FAIL", FAILS) as Fail | "" };
if (FLOOR.twoWorks && (FLOOR.noWork || FLOOR.noShift)) throw new Error("FIDELITY_FLOOR_TWO_WORKS contradicts _NO_WORK and _NO_SHIFT");
/** Python that changes the seeded floor and prints what is there afterwards, so that a switch without effect is seen. Entries
 * beyond the pieces that are left are recorded and taken back; both kinds of line stand in the lists. */
const moreFloor = (username: string): string => `
import uuid
from datetime import timedelta
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.engine_fixtures import caller
from platform_core.engine.context import db_now
from platform_core.identity.models import User
from django.db.models import F
from platform_core.engineering.opc_models import OpcOperation
from platform_core.maintenance.models import Machine
from platform_core.planning.calendar_windows import local_day
from platform_core.production import downtimes, floor, ports, shifts
from platform_core.production.models import ActivityParticipant, BatchOperation, ProductionActivity, ProductionDowntime, ProductionReasonCode, ProductionStation, QuantityLedgerEntry, ShiftInstance
from platform_core.production.start import Hold
from platform_core.resources.models import LineInstance
from platform_core.tests.phase07_floor import as_owner, days_ago
from platform_core.workforce.models import WorkforceMember
u = User.objects.get(username="${username}")
me = caller(u)
line = LineInstance.objects.get(code="SYN-L1-${RUN.toUpperCase()}")
def key(): return f"syn-{uuid.uuid4()}"
act = ActivityParticipant.objects.get(member__user=u, to_at=None, activity__state="RUNNING").activity
def out(): return floor.record_output(me, act.pk, good_qty=1, idempotency_key=key())
def version(): return BatchOperation.objects.get(pk=act.batch_operation_id).row_version
n, keep = ${String(FLOOR.entries)}, min(${String(FLOOR.entries)}, 3)
for i in range((n - keep) // 2):
    floor.reverse_entry(me, out().pk, reason="برگشت ساختگی", expected_version=version(), idempotency_key=key())
for i in range(keep): out()
for i in range(${String(FLOOR.people)}):
    f5.member(home_line=line, display_label=f"نفر ساختگی افزوده {i + 1}")
if ${FLOOR.openStop ? "True" : "False"}:
    stop = ProductionReasonCode.objects.filter(kind="LINE_STOP", status="ACTIVE").order_by("title_fa").first()
    downtimes.start_downtime(me, line_id=line.pk, reason_code_id=stop.pk, started_at=db_now() - timedelta(minutes=1))
if ${FLOOR.twoWorks ? "True" : "False"}:
    # Quality and Warehouse answer inside this process only, as in the seed of the floor
    class Goods:
        def quality_hold_state(self, caller, **of): return Hold.CLEAR
        def material_accepted(self, work_batch_id): return True
        def lots(self, work_batch_id): return []
        def open_returns(self, work_order_id): return False
    second = BatchOperation.objects.exclude(pk=act.batch_operation_id).filter(line=line, opc_operation=act.batch_operation.opc_operation, work_batch__planned_qty=2).get()
    with ports.connected(ports.Ports(quality=Goods(), material=Goods())):
        floor.start_operation(me, second.pk, idempotency_key=key(), station_id=ProductionStation.objects.filter(line=line).order_by("code").last().pk)
    if "${FLOOR.twoWorks}" == "paused":
        act.refresh_from_db()
        floor.pause_activity(me, act.pk, reason_code_id=ProductionReasonCode.objects.filter(kind="PAUSE", status="ACTIVE").first().pk, expected_version=act.row_version)
if ${FLOOR.noWork || FLOOR.noShift ? "True" : "False"}:
    for a in ProductionActivity.objects.filter(state__in=("RUNNING", "PAUSED")):
        floor.close_activity(caller(ActivityParticipant.objects.filter(activity=a).first().member.user), a.pk, expected_version=a.row_version)
for i in range(${String(FLOOR.handovers)}):
    now_open = ShiftInstance.objects.get(line=line, business_date=local_day(db_now()))
    with as_owner(): ShiftInstance.objects.filter(pk=now_open.pk).update(business_date=F("business_date") + timedelta(days=30))
    s = days_ago(shifts.open_shift(me, line_id=line.pk, business_date=local_day(db_now()), shift_id=now_open.shift_id), i + 2)
    with as_owner(): ShiftInstance.objects.filter(pk=now_open.pk).update(business_date=F("business_date") - timedelta(days=30))
    shifts.submit_handover(me, s.pk, expected_version=s.row_version)
if ${FLOOR.noShift ? "True" : "False"}:
    # a shift with work can not be withdrawn: today's is moved back behind the others, where it waits to be handed over
    days_ago(ShiftInstance.objects.get(line=line, business_date=local_day(db_now())), ${String(FLOOR.handovers + 2)})
for i in range(${String(FLOOR.machinesDown)}):
    machine = f5.machine(u, title_fa=f"ماشین ساختگی دوخت سنگین دو سوزن خط یک با نام بلند شماره {i + 1}", home_line=line)
    Machine.objects.filter(pk=machine.pk).update(status="DOWN")
${FLOOR.lines > 0 ? moreLines(FLOOR.lines) : ""}
if ${FLOOR.longNames ? "True" : "False"}:
    for ln in LineInstance.objects.all():
        LineInstance.objects.filter(pk=ln.pk).update(title_fa=f"{ln.title_fa} دوخت سفارشی مجلسی زنانه با پرداخت دستی")
    for m in WorkforceMember.objects.filter(home_line=line):
        WorkforceMember.objects.filter(pk=m.pk).update(display_label=f"{m.display_label} سیدمحمدرضا حسینی طباطبایی یزدی‌نژاد")
    for st in ProductionStation.objects.filter(line__code__endswith="-${RUN.toUpperCase()}"):
        ProductionStation.objects.filter(pk=st.pk).update(title_fa=f"{st.title_fa} دوخت و پرداخت نهایی دسته و بند")
if ${FLOOR.longest ? "True" : "False"}:
    # the longest texts the system takes: 200 characters, 64 for a person (operations and reasons are locked once approved)
    def full(x, n=200): return (x + " دوخت سفارشی مجلسی زنانه با پرداخت دستی" * 8)[:n].strip()
    with as_owner():
        for model, n in ((LineInstance, 200), (ProductionStation, 200), (Machine, 200), (OpcOperation, 200), (ProductionReasonCode, 200)):
            for x in model.objects.all(): model.objects.filter(pk=x.pk).update(title_fa=full(x.title_fa, n))
        for m in WorkforceMember.objects.all(): WorkforceMember.objects.filter(pk=m.pk).update(display_label=full(m.display_label, 64))
        User.objects.filter(pk=u.pk).update(display_name=full(u.display_name))
print("FLOOR: people", WorkforceMember.objects.filter(home_line=line).count(), "| entries of the line", QuantityLedgerEntry.objects.filter(batch_operation__line=line).count(),
      "| open work", *(f"{x}={ProductionActivity.objects.filter(state=x, batch_operation__line=line).count()}" for x in ("RUNNING", "PAUSED")),
      "| shift today", ShiftInstance.objects.filter(line=line, business_date=local_day(db_now())).count(), "| days waiting", ShiftInstance.objects.filter(line=line, status="HANDOVER_PENDING").count(),
      "| machines down", Machine.objects.filter(status="DOWN").count(), "| longest machine", max(len(x.title_fa) for x in Machine.objects.all()),
      "| open stops", ProductionDowntime.objects.filter(line=line, status="OPEN").count(), "| lines", LineInstance.objects.count(),
      "| longest names", max(len(x.title_fa) for x in LineInstance.objects.all()), max(len(m.display_label) for m in WorkforceMember.objects.filter(home_line=line)))
`;
const LONG51 = process.env.FIDELITY_LONG_NAMES === "1" || FLOOR.longNames;
const MORE51 = Math.max(MORE_LINES, FLOOR.entries);
/** Page 51 (07.5): orders and instruments of the maintenance officer, seeded right before the page like the shop floor below.
 * The aids above count here too: more machines, orders and instruments, long names, and one more machine that is down. */
const seed51 = (username: string): string => `
from platform_core.identity.models import User as _U51
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.engine_fixtures import give_role
from platform_core.maintenance.models import Downtime, Machine
u = _U51.objects.get(username="${username}")
give_role(u, "maintenance_officer")
if ${LONG51 ? "True" : "False"}:
    Machine.objects.update(title_fa="ماشین ساختگی دوخت سنگین دو سوزن با نام بلند برای آزمون نمایش (داده ساختگی)")
for i in range(${String(MORE51)}):
    f5.machine(u, title_fa=f"ماشین ساختگی افزوده {i + 1}")
if ${FLOOR.openStop ? "True" : "False"}:
    import datetime as _dt
    from platform_core.devtools.engine_fixtures import caller as _c
    from platform_core.maintenance import register as _reg
    from platform_core.engine.context import db_now as _now
    _reg.record_downtime(_c(u), machine_id=f5.machine(u, title_fa="ماشین ساختگی خراب").pk, kind="BREAKDOWN", reason_text="خرابی ساختگی", start_at=_now() - _dt.timedelta(minutes=30))
broken = Machine.objects.filter(pk__in=Downtime.objects.filter(kind="BREAKDOWN", status="OPEN").values("machine"))
rest = Machine.objects.exclude(pk__in=broken.values("pk")).order_by("code")
${maint51Py(RUN, { mnt: "u", machines: "[*broken, *rest]", more: MORE51, long: LONG51 })}
`;
const PAGES7 = ["22", "23", "28", "48"];
const seed7 = (username: string): string => `
from platform_core.identity.models import User as _U7
from platform_core.devtools.engine_fixtures import give_role
u = _U7.objects.get(username="${username}")
${world7Py(RUN, { op: "u", sup: "u" })}
give_role(u, "production_manager")
`;

function runPython(code: string): string {
  const python = process.env.E2E_PYTHON;
  if (!python) throw new Error("E2E_PYTHON not set (run through scripts/e2e.sh / npm run fidelity)");
  const r = spawnSync(python, ["manage.py", "shell", "-c", code], { cwd: path.join(REPO, "backend"), encoding: "utf8", env: process.env });
  if (r.status !== 0) throw new Error(`fidelity seed failed (exit ${String(r.status)}): ${r.stderr.slice(-800)}`);
  return r.stdout;
}

function seed(): FidSeed {
  const line = runPython(SEED).split(/\r?\n/).find((l) => l.startsWith("FIDSEED:"));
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
  const errors = await s.page.locator('[data-testid="state-error"], [data-testid="state-stale"]').count();
  return SHOWN.fail && isPage7(spec.page) ? errors > 0 : errors === 0; // with FIDELITY_FAIL the error is what is measured
}

async function openBuilt(s: Session, spec: PageSpec, route: string, w: Width): Promise<void> {
  await s.page.setViewportSize({ width: w, height: HEIGHTS[w] });
  if (SHOWN.message || SHOWN.fail) await endMessage(s.page);
  if (SHOWN.fail) await failReads(s.page, spec.page, SHOWN.fail);
  let clean = false;
  for (let attempt = 1; attempt <= 3 && !clean; attempt++) {
    clean = await loadOnce(s, spec, route);
    if (!clean) await s.page.reload();
  }
  expect(clean, `page ${spec.page} at ${w}: an error / stale state stayed after 3 loads`).toBe(true);
  if (SHOWN.message) await showMessage(s.page, spec.page, SHOWN.message);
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
  const sd = seed();
  const s = await login(browser, sd.person);
  // REV-0481: score the settled layout. The shell animates its content padding (230 ms) when the width class changes
  // (setViewportSize 768 -> 390); a measurement taken inside that transition gave run-to-run score differences.
  // prefers-reduced-motion is the app's own switch that sets every transition duration to 0 (tokens.css).
  await s.page.emulateMedia({ reducedMotion: "reduce" });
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
  const only = (process.env.FIDELITY_PAGES ?? "").split(",").filter(Boolean);
  const pages = ["01", "02", "04", "29", "33", "07", "08", "09", "10", "11", "12", "13", "14", "17", "05", "06", "15", "16", "03", "30", "31", "32", "51", "49", "18", "19", "20", "24", "43", "44", "22", "23", "28", "48"].filter((p) => only.length === 0 || only.includes(p));
  let floor = false;
  for (const page of pages) {
    // REV-1058: does page 3 hold with a factory of more lines? Off in the gate run: its data stays as it is.
    if (page === "03" && MORE_LINES > 0) runPython(moreLines(MORE_LINES));
    if (page === "03" && process.env.FIDELITY_LONG_NAMES === "1") runPython(LONG_NAMES);
    if (page === "51") {
      runPython(seed51(sd.person.username));
      await s.page.reload(); // the viewer is maintenance officer now
    }
    if (!floor && PAGES7.includes(page)) {
      runPython(seed7(sd.person.username));
      if (Object.values(FLOOR).some(Boolean)) console.log(runPython(moreFloor(sd.person.username)).trim());
      floor = true;
      await s.page.reload(); // the viewer has new roles
    }
    const spec = readSpec(page);
    const route = spec.route.replace(/\{(\w+)\}/g, (_m, k: string) => vars[k] ?? `{${k}}`);
    const per: WidthResult[] = [];
    for (const w of WIDTHS) {
      await openBuilt(s, spec, route, w);
      const m = await measure(s.page, builtProbes(spec), "main#main", ".btn--primary", true);
      const structure = await structureOf(browser, helper, s, spec, w);
      await s.page.evaluate(() => { window.scrollTo(0, 0); });
      per.push(scoreWidth(spec, w, asBuiltPage(m, w, structure)));
      if (SHOT_WIDTHS.includes(w)) {
        const built = await s.page.screenshot({ fullPage: true });
        await sideBySide(browser, await mockupShot(browser, spec, w), built, w, path.join(shots, `page-${page}-${w}.jpg`));
      }
    }
    results.push(pageResult(spec, per));
  }
  await helper.close();
  await s.ctx.close();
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
  if (only.length === 0) expect(results).toHaveLength(34); // the gate run scores every page
  if (process.env.FIDELITY_ENFORCE === "1") for (const r of results) expect(r.min, `page ${r.page}`).toBeGreaterThanOrEqual(THRESHOLD);
});
