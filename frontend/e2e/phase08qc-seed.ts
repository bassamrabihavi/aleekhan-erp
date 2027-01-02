// Synthetic products for page 25 (08.5; Python run through `manage.py shell -c`). Every value is SYNTHETIC «محیط آزمایشی —
// داده ساختگی»: customers, standards, what a grade means, quantities and defect codes are invented. Each case is an order of its
// own, so the tests do not touch each other's goods. Order, package, BOM, OPC and batch go through their real services (as in
// phase07-seed.ts); the quality rows are written by the builders of the 08.3 tests (devtools/phase08_product_factories.py)
// and judged by the triggers; the people of the page act through the UI.
import { SYN_PW_P2, type Person } from "./phase02-helpers";
import { ENROL, python7 } from "./phase07-helpers";

export interface Piece8 {
  serial_id: string;
  serial_no: string;
  spec: string;
}
export interface WorldQc {
  /** 10 pieces, nobody inspected them; the order asks for grade A. */
  waiting: Piece8;
  /** Inspected, waits for the decision; the order asks for A+; a permit for grade A is approved. */
  lower: Piece8;
  /** Inspected, with a critical defect and no case. */
  critical: Piece8;
  /** Released in grade A+, not in the store. */
  released: Piece8;
  /** Came back from the customer: 2 pieces counted. */
  returned: Piece8;
  /** An inspection that was started and not submitted. */
  draft: Piece8;
  minor_defect_id: string;
}

export const ROLES_QC = { ins: "qc_inspector", qm: "quality_manager", qm2: "quality_manager", viewer: "management_viewer" } as const;
export type WhoQc = keyof typeof ROLES_QC;
export interface SeedQc {
  people: Record<WhoQc, Person>;
  wq: WorldQc;
}

export function seedQc(run: string): SeedQc {
  return JSON.parse(python7(`
import base64, json, time
from urllib.parse import parse_qs, urlparse
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.identity import mfa, totp
${worldQcPy()}
who = {k: person(username=f"syn.e2e25.{k}.${run}", display_name=f"{k} ساختگی {SYNQ}", password="${SYN_PW_P2}") for k in ${JSON.stringify(Object.keys(ROLES_QC))}}
for k, role in ${JSON.stringify(ROLES_QC)}.items():
    give_role(who[k], role)
${ENROL}
print("QCSEED:" + json.dumps({"people": people, "wq": worldqc}))
`, "QCSEED:")) as SeedQc;
}

/** Python that defines `worldqc`. */
export function worldQcPy(): string {
  return `
from platform_core.devtools import phase05_factories as _f5q, phase08_factories as f8q, phase08_product_factories as pfq
from platform_core.devtools import phase07_factories as f7q
from platform_core.quality.models import QualityGrade as _Gq
import datetime as _dq, uuid as _uq
from platform_core.commercial import orders as _oq
from platform_core.commercial.models import CustomerOrderLine as _Lq
from platform_core.devtools import phase02_factories as _f2q
from platform_core.devtools.phase06_factories import ensure_phase06_catalogue as _e6q
from platform_core.engineering import opc as _opcq, release as _relq
from platform_core.engineering.bom_models import BomNode as _Bq
from platform_core.engineering.models import TechnicalPackage as _Pq
from platform_core.engineering.opc_models import OpcRevision as _Rq
from platform_core.production import batches as _baq, orders as _orq, store as _stq
from platform_core.tests import phase05_world as _wq
from platform_core.tests.test_phase04_engine_services import _approve_opc, _approved_bom, _approved_package
_e6q()
f7q.ensure_phase07_catalogue()
f8q.ensure_phase08_catalogue()
lineq = _f5q.line(title_fa="خط ساختگی محصول")
SYNQ = "(محیط آزمایشی — داده ساختگی)"
gradesq = {g.code: g for g in _Gq.objects.filter(applies_to="PRODUCT", status="APPROVED")} or f8q.product_grades()
minorq = f8q.defect(name_fa="خط ساختگی", severity="MINOR", applies_to="PRODUCT")
worstq = f8q.defect(name_fa="شکستگی ساختگی", severity="CRITICAL", applies_to="PRODUCT")
# one product with its released package: cut -> final gate -> pack
pq = _wq.people()
styleq, revq = _wq.chain()
pkgq = _approved_package(pq, revq)
bomq = _approved_bom(pq, revq)
_root = _Bq.objects.get(bom_revision=bomq, parent_node__isnull=True).pk
_eng = pq["engo"].caller
_opc = _opcq.create_opc_revision(_eng, style_revision_id=revq.pk)
def _vq(): return _Rq.objects.get(pk=_opc.pk).row_version
opsq = {}
for _n, (_name, _title, _kind) in enumerate((("cut", "برش ساختگی", "MANUAL"), ("gate", "کنترل نهایی ساختگی", "QC"), ("pack", "بسته‌بندی ساختگی", "MANUAL")), start=1):
    opsq[_name] = _opcq.add_operation(_eng, _opc.pk, expected_version=_vq(), seq_label=str(_n * 10), title_fa=_title, op_kind=_kind, min_persons=1, max_persons=2, bom_node_id=_root, quality_gate=_kind == "QC")
for _x, _y in (("cut", "gate"), ("gate", "pack")):
    _opcq.add_dependency(_eng, _opc.pk, predecessor_id=opsq[_x].pk, successor_id=opsq[_y].pk, expected_version=_vq())
_approve_opc(pq, _Rq.objects.get(pk=_opc.pk))
_relq.release_technical_package(pq["enga"].caller, pkgq.pk, expected_version=_Pq.objects.get(pk=pkgq.pk).row_version)
class Gq(pfq.Goods):
    """10 pieces of an order that asks for a grade. The standard of this customer: one measured and one visual
    characteristic, and what each grade means."""
    def __init__(self, required):
        self.grades = gradesq
        co, plo, pm = (pq[k].caller for k in ("co", "plo", "pm"))
        o = _oq.create_order(co, customer_id=_f2q.customer().pk, order_type="series_production", order_date=_dq.date(2030, 1, 10), customer_representative_name=f"نماینده ساختگی {SYNQ}", required_quality_requirement=required)
        _oq.add_line(co, o.pk, expected_version=o.row_version, style_id=styleq.pk, quantity=10, requested_due_date=_dq.date(2030, 3, 6))
        for step, by in ((_oq.validate_order, co), (_oq.confirm_order, plo), (_oq.release_order, plo)):
            o.refresh_from_db()
            step(by, o.pk, expected_version=o.row_version)
        self.line = _Lq.objects.select_related("order", "serial").get(order=o)
        self.serial = self.line.serial
        self.spec = self._standard(None, False)
        self.ops = opsq
        self.package = _Pq.objects.get(pk=pkgq.pk)
        self.facts = _stq.read_route_facts(self.package.released_opc_revision_id, self.package.released_bom_revision_id)
        w = _orq.create_work_order(pm, serial_id=self.serial.pk)
        pairs = [{"first_operation_id": x, "second_operation_id": y} for x, y in _orq.route_check(pm, w.pk).pairs]
        self.order = _orq.release_work_order(pm, w.pk, expected_version=w.row_version, confirmed_separate_pairs=pairs)
        self.batch = _baq.create_batch(pm, self.order.pk, planned_qty=10, line_id=lineq.pk, idempotency_key=f"syn-{_uq.uuid4()}")
        self.packed = set()
    def _standard(self, sample, silent_class):
        rev = f8q.spec_revision(f8q.spec(customer=self.serial.customer, title_fa=f"استاندارد مشتری ساختگی {SYNQ}"))
        self.width = f8q.characteristic(rev, 1, name_fa="پهنای ساختگی", kind="MEASURED", lower="1.5", target="2.0", upper="2.5", uom="mm")
        self.look = f8q.characteristic(rev, 2, name_fa="ظاهر ساختگی")
        for n, g in enumerate(self.grades.values()):
            f8q.criterion(rev, g, n + 1)
        return f8q.approve_revision(f8q.submit(rev))
def factsq(g):
    return {"serial_id": str(g.serial.pk), "serial_no": g.serial.serial_number, "spec": str(g.spec.pk)}
waitq, lowq, critq, relq, retq, draftq = (Gq(x) for x in ("A", "A+", "A+", "A+", "A+", "B"))
waitq.submission(10)
lowq.permit("A", 10)
_i = lowq.inspection(lowq.submission(10))
pfq.grade_result(_i, gradesq["A+"], 6, _i.created_by)
pfq.grade_result(_i, gradesq["A"], 4, _i.created_by)
pfq.submit_inspection(_i, 10)
_i = critq.inspection(critq.submission(10))
pfq.found_defect(_i, defect=worstq)
pfq.submit_inspection(_i, 10)
relq.released(10)
_r = retq.released(10)
retq.receive(_r, 3)
pfq.request(pfq.notice([_r], 3), 2, "REFUSED")
draftq.inspection(draftq.submission(10))
worldqc = {"waiting": factsq(waitq), "lower": factsq(lowq), "critical": factsq(critq), "released": factsq(relq), "returned": factsq(retq), "draft": factsq(draftq), "minor_defect_id": str(minorq.pk)}
`;
}
