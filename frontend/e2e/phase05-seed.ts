// Synthetic PHASE_05 planning world for the 05.5 E2E suite and the DEC-061 fidelity run (Python run through
// `manage.py shell -c`). Every value is SYNTHETIC «محیط آزمایشی — داده ساختگی»: it is built with the same world
// builder as the 05.3 / 05.4 tests (backend/platform_core/tests/phase05_world.py: a released order of three serials,
// an approved / released OPC of two operations with PUBLISHED synthetic standards, lines with an APPROVED 08:00-12:00
// calendar from 2030-03-01, members with approved skills, machines). Nothing is a factory value.
//
// With `commit`, the committed schedule is produced through the 05.3 engine use cases exactly as the flow tests do
// (test_phase05_engine_services.py::_approved_commit_run): COMMIT_CANDIDATE scenario by a planning officer, solver run
// (execute_run = the run_capacity_solves worker), approval by a planning manager who is not the creator with the
// technical-default warning acknowledged, apply by the planning officer -> TENTATIVE commitments only (DEC-085 (a)).
// Without it the E2E suite does those steps in the UI.

export interface World5 {
  lines: Record<"L1" | "L2" | "L3" | "L4", string>;
  line_titles: Record<"L1" | "L2" | "L3" | "L4", string>;
  l1_unit: string;
  members: Record<string, string>;
  machines: Record<string, string>;
  machine_codes: Record<string, string>;
  order_lines: string[];
  serials: string[];
  product_id: string;
  style_id: string;
  program_id: string;
  program_version_id: string;
  calendar_id: string;
  what_if_scenario_id: string;
  schedule_version_id: string | null;
}

/** Python that builds the world (variables `w`, `p`, `world5` dict). `run` makes codes unique per run. */
export function worldPy(run: string, opts: { commit: boolean; programNo: string }): string {
  const R = run.toUpperCase();
  return `
import datetime as dt, uuid
from django.utils import timezone
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.phase01_factories import org_unit
from platform_core.tests import phase05_world as w5
from platform_core.tests.phase05_world import H0, OpSpec
from platform_core.planning import apply as apply_mod, fasttrack, programs, runs, scenarios
from platform_core.maintenance import register as mreg
from platform_core.maintenance.models import Machine
from platform_core.resources.models import LineInstance

SYN = "(محیط آزمایشی — داده ساختگی)"
# the world builder's time policy helper assumes an empty table (revision 1); in a shared E2E database (earlier
# PHASE_04 specs) reuse an APPROVED synthetic policy or add the next revision with its change reason
from platform_core.devtools import phase04_factories as f4
from platform_core.engineering.time_models import TimePolicy
def _policy(maker, approver):
    ex = TimePolicy.objects.filter(status="APPROVED").order_by("-revision_no").first()
    if ex is not None:
        return ex
    n = TimePolicy.objects.count() + 1
    extra = {} if n == 1 else {"change_reason": f"سیاست ساختگی {SYN}"}
    pol = TimePolicy.objects.create(revision_no=n, created_by=maker, decision_id="DEC-011", centre_method="MEDIAN", rating_method="UNRATED", allowance_basis="PCT_OF_BASIC", **extra)
    return f4.decide(TimePolicy, pol, maker, approver)
w5._approved_policy = _policy
p = w5.people()
specs = [OpSpec("10", skills=("K",)), OpSpec("20", kind="MACHINE", skills=("K",), machines=("MC",), machine_min="3", after=("10",))]
w = w5.world(p, specs, machine_classes=("MC",), n=3)
unit = org_unit()
names = {"L1": "خط کیف ۱", "L2": "خط کیف ۲", "L3": "خط جیبی", "L4": "خط کفش"}
for key in ("L1", "L2", "L3", "L4"):
    w5.add_line(w, key)
    LineInstance.objects.filter(pk=w.lines[key].pk).update(title_fa=f"{names[key]} ساختگی ${R}", org_unit=unit if key == "L1" else None)
for key, line in (("A", "L1"), ("B", "L1"), ("C", "L2"), ("D", "L3"), ("E", "L4")):
    w5.add_member(w, key, line, skills=("K",))
for key, line in (("M1", "L1"), ("M2", "L2"), ("M3", "L3"), ("M4", "L4")):
    w5.add_machine(w, key, line, "MC")
po, plm = p["po"].caller, p["plm"].caller
H1 = H0 + dt.timedelta(days=3)

# page 30: a month program with a DRAFT version of two forecast lines (synthetic quantities)
prog = programs.create_program(po, kind="MONTH", code="PG-2030-${opts.programNo}", title_fa=f"برنامه ماه ساختگی ${R} {SYN}", period_start=dt.date(2030, 3, 1), period_end=dt.date(2030, 3, 31))
pv = programs.create_program_version(po, prog.pk, change_reason=f"نسخه ساختگی {SYN}")
programs.add_forecast_line(po, pv.pk, expected_version=pv.row_version, product_id=w.style.product_id, style_id=w.style.pk, quantity="40", period_start=dt.date(2030, 3, 1), period_end=dt.date(2030, 3, 15), note=f"پیش‌بینی ساختگی {SYN}")
pv.refresh_from_db()
programs.add_forecast_line(po, pv.pk, expected_version=pv.row_version, product_id=w.style.product_id, quantity="25", period_start=dt.date(2030, 3, 16), period_end=dt.date(2030, 3, 31), note=f"پیش‌بینی ساختگی {SYN}")

schedule_version_id = None
if ${opts.commit ? "True" : "False"}:
    sc = scenarios.create_scenario(po, code="SYN-COMMIT-${R}", title_fa=f"نامزد تعهد ساختگی {SYN}", kind="COMMIT_CANDIDATE", horizon_from=H0, horizon_to=H1)
    sc = scenarios.set_scenario_scope(po, sc.pk, expected_version=sc.row_version, order_line_ids=w.order_line_ids)
    r, _ = runs.start_scenario_run(po, sc.pk, idempotency_key=uuid.uuid4())
    r = runs.execute_run(r.pk)
    assert r.state == "SUCCEEDED", (r.state, r.error_code)
    r = runs.decide_scenario_run(plm, r.pk, approve=True, expected_version=r.row_version, acknowledge_warnings=True)
    v = apply_mod.apply_scenario_run(po, r.pk, expected_version=r.row_version)
    schedule_version_id = str(v.pk)
    # an open FastTrack request (approval CLOSED: DEC-014) and a second, not yet approved COMMIT_CANDIDATE run
    fasttrack.request_fasttrack(po, w.serials[0].pk, reason=f"درخواست مسیر سریع ساختگی {SYN}")
    sc3 = scenarios.create_scenario(po, code="SYN-NEXT-${R}", title_fa=f"نامزد بعدی ساختگی {SYN}", kind="COMMIT_CANDIDATE", horizon_from=H0, horizon_to=H1)
    sc3 = scenarios.set_scenario_scope(po, sc3.pk, expected_version=sc3.row_version, order_line_ids=w.order_line_ids)
    r3, _ = runs.start_scenario_run(po, sc3.pk, idempotency_key=uuid.uuid4())
    runs.execute_run(r3.pk)

# page 32: a WHAT_IF scenario that moves member C and machine M2 from line 2 to line 1 for one day, solved
sc2 = scenarios.create_scenario(po, code="SYN-WHATIF-${R}", title_fa=f"انتقال ساختگی خط ۲ به ۱ {SYN}", kind="WHAT_IF", horizon_from=H0, horizon_to=H1)
sc2 = scenarios.set_scenario_scope(po, sc2.pk, expected_version=sc2.row_version, order_line_ids=w.order_line_ids)
scenarios.propose_resource_transfer(po, sc2.pk, from_line_id=w.lines["L2"].pk, to_line_id=w.lines["L1"].pk, start_at=H0, end_at=H0 + dt.timedelta(days=1), reason=f"انتقال ساختگی {SYN}", member_ids=[w.members["C"].pk], machine_ids=[w.machines["M2"].pk])
r2, _ = runs.start_scenario_run(po, sc2.pk, idempotency_key=uuid.uuid4())
runs.execute_run(r2.pk)

# page 51: an open breakdown (now) on M2 and a planned service in two days on M3, recorded by production
pm = p["pm"].caller
now = timezone.now().replace(microsecond=0)
mreg.record_downtime(pm, machine_id=w.machines["M2"].pk, kind="BREAKDOWN", reason_text=f"خرابی ساختگی {SYN}", start_at=now - dt.timedelta(hours=1), estimated_recovery_at=now + dt.timedelta(hours=5))
mreg.record_downtime(pm, machine_id=w.machines["M3"].pk, kind="PLANNED_SERVICE", reason_text=f"سرویس دوره‌ای ساختگی {SYN}", start_at=now + dt.timedelta(days=2), estimated_recovery_at=now + dt.timedelta(days=2, hours=2))

world5 = {
    "lines": {k: str(v.pk) for k, v in w.lines.items()},
    "line_titles": {k: LineInstance.objects.get(pk=v.pk).title_fa for k, v in w.lines.items()},
    "l1_unit": str(unit.pk),
    "members": {k: str(v.pk) for k, v in w.members.items()},
    "machines": {k: str(v.pk) for k, v in w.machines.items()},
    "machine_codes": {k: Machine.objects.get(pk=v.pk).code for k, v in w.machines.items()},
    "order_lines": [str(x) for x in w.order_line_ids],
    "serials": [str(s.pk) for s in w.serials],
    "product_id": str(w.style.product_id),
    "style_id": str(w.style.pk),
    "program_id": str(prog.pk),
    "program_version_id": str(pv.pk),
    "calendar_id": str(w.calendars["L1"].pk),
    "what_if_scenario_id": str(sc2.pk),
    "schedule_version_id": schedule_version_id,
}
`;
}
