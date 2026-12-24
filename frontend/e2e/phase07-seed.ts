// Synthetic PHASE_07 shop floor for the 07.5 E2E suite and the DEC-061 fidelity run (Python run through `manage.py shell
// -c`). Every value is SYNTHETIC «محیط آزمایشی — داده ساختگی»: an order released through the 07.3 services, two batches on
// a synthetic line, whole-day synthetic calendar, synthetic people and reasons (the factory's list of reasons is empty,
// DEC-119), a shift of the day before that waits for its handover, and today's open shift. Order, package, BOM and OPC go
// through their real services. One thing no service can do: a shift is opened on its own day only, so the shift "of
// yesterday" is opened today and moved back a day by the test helper `days_ago` (this throw-away database only).
//
// Work can only start when Quality and Warehouse answer (PHASE_06 integration / PHASE_08); nothing of them is connected
// in the application. The seed answers for them inside its own process while it starts the work in progress; the server
// of the E2E suite runs with e2e/phase07_server.py, which answers for the batches written to E2E_P07_PORTS_FILE only.
// Every other batch meets the refusal the real server gives today.

export interface World7 {
  line_id: string;
  line_title: string;
  other_line_id: string;
  serial: string;
  batch_id: string;
  second_batch_id: string;
  blocked_batch_id: string;
  other_batch_id: string;
  running_activity_id: string;
  shift_id: string;
  yesterday_shift_id: string;
  handover_id: string;
  reasons: Record<"pause" | "scrap" | "stop", string>;
}

/** Python that defines `world7`. `op` / `sup`: names of Python variables with the user who works / supervises (they get
 * the role on the line of this world); `extra`: further operators of the line. */
export function world7Py(run: string, opts: { op: string; sup: string; otherOp?: string; otherSup?: string }): string {
  const R = run.toUpperCase();
  return `
import uuid as _u7
from datetime import time as _t7
from platform_core.devtools import phase05_factories as f57, phase07_factories as f7
from platform_core.devtools.engine_fixtures import caller as c7, give_role as gr7, person as pe7
from platform_core.devtools.phase01_factories import org_unit as ou7
from platform_core.devtools.phase06_factories import ensure_phase06_catalogue as e67
from platform_core.engineering import opc as opc7, release as rel7
from platform_core.engineering.bom_models import BomNode as Bn7
from platform_core.engineering.models import TechnicalPackage as Pk7
from platform_core.engineering.opc_models import OpcRevision as Or7
from platform_core.product_identity.models import Serial as Se7
from platform_core.production import batches as ba7, orders as or7
from platform_core.production.models import BatchOperation as Bo7
from platform_core.production import downtimes as dt7, floor as fl7, ports as po7, shifts as sh7
from platform_core.production.models import ProductionStation as St7
from platform_core.planning.calendar_windows import local_day as day7
from platform_core.engine.context import db_now as now7
from platform_core.production.start import Hold as Hold7
from platform_core.tests.phase07_calendar import daily_calendar as cal7, give_calendar as give7
from platform_core.tests.phase07_floor import days_ago as ago7
from platform_core.tests import phase05_world as w57
from platform_core.tests.test_phase04_engine_services import _approve_opc as ao7, _approved_bom as ab7, _approved_package as ap7

SYN7 = "(محیط آزمایشی — داده ساختگی)"
e67(); f7.ensure_phase07_catalogue()

class Goods7:
    """Answers for Quality and Warehouse while the seed runs (nothing of it exists in the application)."""
    def quality_hold_state(self, caller, **of): return Hold7.CLEAR
    def material_accepted(self, work_batch_id): return True
    def lots(self, work_batch_id): return []
    def open_returns(self, work_order_id): return False

def k7(): return f"syn-{_u7.uuid4()}"
def line7(n):
    ln = f57.line(org_unit=ou7(unit_type_id="LINE"), code=f"SYN-L{n}-${R}", title_fa=f"خط ساختگی {("یک", "دو")[n - 1]}")
    s = cal7(_t7(0, 0), _t7(23, 59)); give7(ln, s)
    for i in (1, 2):
        St7.objects.create(line=ln, code=f"SYN-ST{n}{i}", title_fa=f"ایستگاه ساختگی {("الف", "ب")[i - 1]}")
    return ln, s

ln7, cs7 = line7(1)
ot7, os7 = line7(2)
reasons7 = {
    "pause": f7.reason("PAUSE", title_fa=f"علت ساختگی توقف کار {SYN7}"),
    "scrap": f7.reason("SCRAP", title_fa=f"علت ساختگی ضایعات {SYN7}"),
    "stop": f7.reason("LINE_STOP", title_fa=f"علت ساختگی توقف خط {SYN7}", outside_operator_control=True),
}
gr7(${opts.op}, "operator_terminal", scope_kind="ORG_UNIT", scope_unit=ln7.org_unit)
gr7(${opts.sup}, "line_supervisor", scope_kind="ORG_UNIT", scope_unit=ln7.org_unit)
f57.member(user=${opts.op}, home_line=ln7, display_label="اپراتور ساختگی یک")
${opts.otherOp ? `gr7(${opts.otherOp}, "operator_terminal", scope_kind="ORG_UNIT", scope_unit=ot7.org_unit)
f57.member(user=${opts.otherOp}, home_line=ot7, display_label="اپراتور ساختگی خط دو")` : ""}
${opts.otherSup ? `gr7(${opts.otherSup}, "line_supervisor", scope_kind="ORG_UNIT", scope_unit=ot7.org_unit)` : ""}
op7, su7 = c7(${opts.op}), c7(${opts.sup})

# order, package, BOM and OPC go through their real services: cut -> sew -> final gate -> pack
p7 = w57.people()
_, sr7, ol7 = w57.released_demand(p7, n=2)
pk7 = ap7(p7, sr7)
ab7(p7, sr7)
root7 = Bn7.objects.get(bom_revision__style_revision=sr7, parent_node__isnull=True).pk
eo7 = p7["engo"].caller
rv7 = opc7.create_opc_revision(eo7, style_revision_id=sr7.pk)
def v7(): return Or7.objects.get(pk=rv7.pk).row_version
ops7 = {}
for i, (name, title, kind) in enumerate((("cut", "برش ساختگی", "MANUAL"), ("sew", "دوخت ساختگی", "MANUAL"), ("gate", "کنترل نهایی ساختگی", "QC"), ("pack", "بسته‌بندی ساختگی", "MANUAL")), start=1):
    ops7[name] = opc7.add_operation(eo7, rv7.pk, expected_version=v7(), seq_label=str(i * 10), title_fa=title, op_kind=kind, min_persons=1, max_persons=2, bom_node_id=root7, quality_gate=kind == "QC")
for x, y in (("cut", "sew"), ("sew", "gate"), ("gate", "pack")):
    opc7.add_dependency(eo7, rv7.pk, predecessor_id=ops7[x].pk, successor_id=ops7[y].pk, expected_version=v7())
ao7(p7, Or7.objects.get(pk=rv7.pk))
rel7.release_technical_package(p7["enga"].caller, pk7.pk, expected_version=Pk7.objects.get(pk=pk7.pk).row_version)
pm7 = p7["pm"].caller

def order7(order_line, line, *sizes):
    serial = Se7.objects.get(pk=order_line.serial_id)
    o = or7.create_work_order(pm7, serial_id=serial.pk)
    pairs = [{"first_operation_id": x, "second_operation_id": y} for x, y in or7.route_check(pm7, o.pk).pairs]
    o = or7.release_work_order(pm7, o.pk, expected_version=o.row_version, confirmed_separate_pairs=pairs)
    return serial, [ba7.create_batch(pm7, o.pk, planned_qty=n, line_id=line.pk, idempotency_key=k7()) for n in sizes]
def bo7(batch, name): return Bo7.objects.get(work_batch=batch, opc_operation=ops7[name]).pk

serial7, (b17, b27, hold7) = order7(ol7[0], ln7, 7, 2, 1)
_, (other7,) = order7(ol7[1], ot7, 10)

def mate7(label):
    who = pe7()
    gr7(who, "operator_terminal", scope_kind="ORG_UNIT", scope_unit=ln7.org_unit)
    f57.member(user=who, home_line=ln7, display_label=label)
    return c7(who)
mates7 = [mate7(f"اپراتور ساختگی {n}") for n in ("دو", "سه")]

# the working day before; it is handed over below, once there is work on the floor, and not yet received
ys7 = ago7(sh7.open_shift(su7, line_id=ln7.pk, business_date=day7(now7()), shift_id=cs7.pk))
td7 = sh7.open_shift(su7, line_id=ln7.pk, business_date=day7(now7()), shift_id=cs7.pk)

g7 = Goods7()
with po7.connected(po7.Ports(quality=g7, material=g7)):
    a7 = fl7.start_operation(op7, bo7(b17, "cut"), idempotency_key=k7(), station_id=St7.objects.get(line=ln7, code="SYN-ST11").pk)
    m7 = fl7.start_operation(mates7[0], bo7(b17, "cut"), idempotency_key=k7(), station_id=St7.objects.get(line=ln7, code="SYN-ST12").pk)
    for n in (1, 1):
        fl7.record_output(op7, a7.pk, good_qty=n, idempotency_key=k7())
    fl7.record_scrap(op7, a7.pk, qty=1, reason_code_id=reasons7["scrap"].pk, idempotency_key=k7())
    fl7.record_output(mates7[0], m7.pk, good_qty=1, idempotency_key=k7())
ho7 = sh7.submit_handover(su7, ys7.pk, expected_version=ys7.row_version, note=f"یادداشت ساختگی تحویل {SYN7}")
from datetime import timedelta as _td7
from decimal import Decimal as _D7
for v, why in ((_D7("960"), f"هدف ساختگی {SYN7}"), (_D7("900"), f"اصلاح ساختگی هدف {SYN7}")):
    sh7.revise_shift_target(pm7, td7.pk, target_person_min=v, reason=why)
start7 = max(now7() - _td7(minutes=20), td7.planned_start_at)
stop7 = dt7.start_downtime(su7, line_id=ln7.pk, reason_code_id=reasons7["stop"].pk, started_at=start7)
dt7.resolve_downtime(su7, stop7.pk, ended_at=start7 + (now7() - start7) / 2, expected_version=stop7.row_version)
world7 = {"line_id": str(ln7.pk), "line_title": ln7.title_fa, "other_line_id": str(ot7.pk), "serial": str(serial7.serial_value),
    "batch_id": str(b17.pk), "second_batch_id": str(b27.pk), "blocked_batch_id": str(hold7.pk), "other_batch_id": str(other7.pk),
    "running_activity_id": str(a7.pk), "shift_id": str(td7.pk), "yesterday_shift_id": str(ys7.pk), "handover_id": str(ho7.pk),
    "reasons": {k: str(v.pk) for k, v in reasons7.items()}}
`;
}
