// Synthetic data of page 51 (07.5) for its E2E suite and the DEC-061 fidelity run: repair orders with a part need, and
// instruments in every state, recorded through the real services by the maintenance officer. Every value is SYNTHETIC
// «محیط آزمایشی — داده ساختگی». An order cannot be opened for a day that is over, so an order that is late is one whose day
// is moved back in this throw-away database only.

/** Python: `mnt` is the variable with the user who holds maintenance_officer; `machines` a Python list of machines (at least
 * two). Defines `maint51`. `more`: that many further orders and instruments. `long`: long names. */
export function maint51Py(run: string, opts: { mnt: string; machines: string; more?: number; long?: boolean }): string {
  return `
import datetime as _d51, uuid as _u51
from platform_core.devtools import phase04_factories as f4_51
from platform_core.devtools.engine_fixtures import caller as c51
from platform_core.engine.context import db_now as now51
from platform_core.maintenance.models import Downtime as Dt51
from platform_core.planning.calendar_windows import local_day as day51
from platform_core.production import maintenance as mt51
from platform_core.production.models import MaintenanceOrder as Mo51
S51 = "(محیط آزمایشی — داده ساختگی)"
L51 = " با شرح بلند برای آزمون نمایش نام‌های طولانی در جدول و پنجره" if ${opts.long ? "True" : "False"} else ""
o51, t51 = c51(${opts.mnt}), day51(now51())
D51 = _d51.timedelta(days=1)
def k51(): return str(_u51.uuid4())
unit51 = f4_51.uom(code="SYN_M51_${run.toUpperCase()}", label_fa="عدد ساختگی")
m51 = list(${opts.machines})
def order51(m, kind, text, due=None, **more):
    return mt51.open_maintenance_order(o51, machine_id=m.pk, kind=kind, description=f"{text}{L51} {S51}", due_on=due, idempotency_key=k51(), **more)
stop51 = Dt51.objects.filter(machine=m51[0], status="OPEN").first()
a51 = order51(m51[0], "REPAIR", "تعویض تسمه ساختگی", machine_downtime_id=stop51.pk if stop51 else None)
mt51.add_spare_part_need(o51, a51.pk, description=f"تسمه ساختگی{L51}", qty="2.5", uom=unit51.pk, idempotency_key=k51())
b51 = order51(m51[1], "PLANNED_SERVICE", "روغن‌کاری ساختگی", due=t51 + 5 * D51)
def tool51(no, title, *cal):
    i = mt51.register_measuring_instrument(o51, instrument_no=f"SYN-{no}-${run.toUpperCase()}", title_fa=f"{title} ساختگی{L51}", idempotency_key=k51())
    for ago, until, result in cal:
        mt51.record_calibration(o51, i.pk, calibrated_on=t51 - ago * D51, valid_until=None if until is None else t51 + until * D51, result=result, idempotency_key=k51())
    return i
i51 = [tool51("K17", "کولیس", (400, -35, "PASS")), tool51("G02", "ضخامت‌سنج", (30, 335, "PASS")), tool51("T05", "ترازو", (10, None, "FAIL")), tool51("R01", "خط‌کش فولادی")]
for n in range(${String(opts.more ?? 0)}):
    order51(m51[n % len(m51)], "REPAIR" if n % 2 else "PLANNED_SERVICE", f"کار ساختگی افزوده {n + 1}", due=t51 + n * D51)
    tool51(f"X{n + 1:02d}", f"ابزار افزوده {n + 1}", (20, 100 + n, "PASS") if n % 2 else (500, -1 - n, "PASS"))
maint51 = {"unit": unit51.pk, "repair": {"id": str(a51.pk), "no": a51.order_no}, "service": {"id": str(b51.pk), "no": b51.order_no},
    "instruments": {k: {"id": str(i.pk), "no": i.instrument_no} for k, i in zip(("expired", "valid", "failed", "never"), i51)}}
`;
}

export interface Maint51 {
  unit: string;
  repair: { id: string; no: string };
  service: { id: string; no: string };
  instruments: Record<"expired" | "valid" | "failed" | "never", { id: string; no: string }>;
}
