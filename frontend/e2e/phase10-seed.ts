// Synthetic PHASE_10 world for the 10.5 E2E suite and the DEC-061 fidelity run (Python run through `manage.py shell
// -c`; it needs nothing of the earlier worlds). Every value is SYNTHETIC «محیط آزمایشی — داده ساختگی»: the rates,
// prices, minutes, quantities, the margin and above all the PAY VALUES are invented markers, of nobody.
//   * a BOM and OPC with published synthetic time standards, decided prices and rates (tests/phase10_world.py);
//   * estimates calculated by the 10.3 engine at 100 / 250 / 500 / 1000 / 2000 pieces, one of them reviewed;
//   * people of the workforce with a skill assessment (two on an approved skill, one on a proposed one, whose group no name list tells), a certificate that is valid, one that has expired, a training,
//     a pay record and pay change requests (one at the performance stage, one at the HR stage, one of the record);
//   * 10.5b, not in the fidelity run: skill groups with a calendar for the whole current Jalali year, assignments and
//     pay, for labour rate runs:
//     three people; the same three and a fourth (hidden by comparison); two people (small); nobody; a calendar that
//     starts in the middle of the year; somebody whose approved pay change is due and not applied yet;
//   * estimates at five quantities with a hidden rate;
//   * an overhead rate per labour minute from yesterday on;
//   * five estimates of yesterday on a basis of their own, whose material price a test (or the fidelity seed) replaces from today.
//
// The estimates are calculated with the SHIPPED cost policy (10.3c): no policy is changed, in the seed or on the server.

export interface World10 {
  style_revision_id: string;
  bom_revision_id: string;
  opc_revision_id: string;
  bom_no: string;
  material_id: string;
  uom: string;
  machine_class_id: string;
  customer_id: string;
  /** Reviewed, COMPLETE, 500 pieces. */
  estimate_id: string;
  estimate_no: string;
  member_id: string;
  member_label: string;
  bare_member_id: string;
  skill_validity_id: string;
  /** The invented marker values of pay, as digits: they may appear only in the logged views. */
  pay_marker: string;
  pay_request_marker: string;
  /** The invented pay values behind the labour rate runs: they may appear nowhere at all. */
  run_pay_markers: string[];
  groups: { visible: string; comparison: string; small: string; empty: string; gap: string; pending: string };
  /** First day of the current Jalali year (ISO): the first day without a calendar of `groups.gap`. */
  year_start: string;
  /** COMPLETE, with the hidden labour rate of a group of one. */
  hidden_estimate_id: string;
  overhead_card_id: string;
  /** COMPLETE estimates of yesterday (300 pieces, reviewed; 600 pieces, not reviewed) on a basis of their own; its material
   *  price is still the one in force. */
  aged: { material_id: string; uom: string; reviewed_id: string; calculated_id: string };
  /** e2e only: an approved change whose start date is today and that the job has not applied yet; an estimate on an estimated time standard. */
  due_request_no: string;
  estimated_time_id: string;
  /** An estimate whose labour time is the estimated one of another style of an approved group. */
  group_time_id: string;
  /** e2e only: a basis without an estimate; the test calculates on it and then replaces its BOM (REV-1371). */
  swap: { style_revision_id: string; bom_revision_id: string; bom_no: string; opc_no: string };
  performance_request_id: string;
  performance_request_no: string;
  /** The labels of the people whom these two requests are about. */
  performance_person: string;
  hr_stage_person: string;
  hr_stage_request_id: string;
  hr_stage_request_no: string;
}

export const PAY_MARKER = "918273645";
export const PAY_REQUEST_MARKER = "927364518";
export const RUN_PAY_MARKERS = ["913572468", "924681357", "935791246", "946813579", "957924681", "968135792", "979246813"];

/** Python that builds the world (it defines `world10`); `SYN` is defined here. */
export function world10Py(): string {
  return `
import datetime as _dt10
from decimal import Decimal as _D10
from platform_core.costing import estimates as _est10
from platform_core.devtools import phase02_factories as _f2, phase05_factories as _f5, phase10_factories as f10
from platform_core.devtools.engine_fixtures import caller as _caller10, give_role as _role10, person as _person10
from platform_core.hr.models import Certificate as _Cert10, TrainingRecord as _Train10
from platform_core.tests import phase10_world as _w10, test_phase10_labour as _tl10
from platform_core.hr.labour import period_days as _pd10
from platform_core.hr.policy import PayPeriod as _PP10
from platform_core.costing.p10common import today as _today10
SYN = "(محیط آزمایشی — داده ساختگی)"
_t = _today10()
_cost10, _fin10, _maker10 = _person10(), _person10(), _person10()
_role10(_cost10, "cost_officer")
_role10(_fin10, "finance_manager")
wd = _w10.world(price_amount="28000", labour_amount="40000", machine_amount="60000", members=3)
_ovh = f10.rate_card("OVERHEAD", overhead_driver="LABOUR_MINUTE", name_fa=f"سربار ساختگی {SYN}")
_by = _person10()
f10.decide(f10.rate(_ovh, start=_t - _dt10.timedelta(days=1), amount="1000", by=_by, created_by=_by))
_wh = _w10.world(price_amount="28000", labour_amount="40000", machine_amount="60000", members=1)
_hids = {}
for _q in ("100", "250", "1000", "2000", "500"):  # before the main ones, so that those stay the newest in the list
    _hids[_q] = _est10.create_estimate(_caller10(_cost10), style_revision_id=str(_wh.bom.style_revision_id), bom_revision_id=str(_wh.bom.pk), opc_revision_id=str(_wh.opc.pk), quantity=_q, as_of=_t.isoformat())
_hid = _hids["500"]
_wr = _w10.world(price_amount="28000", labour_amount="40000", machine_amount="60000", members=3)
_aged = [_est10.create_estimate(_caller10(_cost10), style_revision_id=str(_wr.bom.style_revision_id), bom_revision_id=str(_wr.bom.pk), opc_revision_id=str(_wr.opc.pk), quantity=_q, as_of=(_t - _dt10.timedelta(days=1)).isoformat()) for _q in ("300", "600", "900", "1200", "2400")]
assert all(_e.completeness == "COMPLETE" for _e in _aged)
_made = {}
for _q in ("100", "250", "500", "1000", "2000"):
    _made[_q] = _est10.create_estimate(_caller10(_cost10), style_revision_id=str(wd.bom.style_revision_id), bom_revision_id=str(wd.bom.pk), opc_revision_id=str(wd.opc.pk), quantity=_q, as_of=_t.isoformat())
_main = _made["500"]
assert _main.completeness == "COMPLETE", "the synthetic estimate must be complete"
from django.db.models.functions import Now as _Now10
from platform_core.costing.models import Estimate as _E10
_E10.objects.filter(pk__in=[_main.pk, _aged[0].pk]).update(status="REVIEWED", reviewed_by=_fin10, reviewed_at=_Now10(), review_note="بازبینی ساختگی")
_main.refresh_from_db()
_cust = _f2.customer()
_mem = _f5.member()
_bare = _f5.member()
_ass = []
for _i, _lv in enumerate((4, 3, 2)):
    _a = f10.assessment(level=_lv, review_due=_t + _dt10.timedelta(days=60 + _i), **({"skill_validity": _tl10.skilled(_f5.member(), _f5.resource_class("SKILL"))} if _i < 2 else {}))
    _ass.append(f10.decide(_a) if _i < 2 else _a)
_m0 = _ass[0].skill_validity.member
_cls = _ass[0].skill_validity.resource_class
_Cert10.objects.create(member=_m0, resource_class=_cls, title=f"گواهی ساختگی معتبر {SYN}", issued_on=_dt10.date(2020, 1, 1), valid_until=_t + _dt10.timedelta(days=200))
_Cert10.objects.create(member=_m0, resource_class=_cls, title=f"گواهی ساختگی گذشته {SYN}", issued_on=_dt10.date(2020, 1, 1), valid_until=_dt10.date(2021, 1, 1))
_Train10.objects.create(member=_m0, title=f"آموزش ساختگی {SYN}", started_on=_t, result="IN_PROGRESS")
def _approve(_r):
    f10.submit_pay(_r)
    for _s in ("PERFORMANCE_REVIEW", "HR_REVIEW", "MANAGEMENT_APPROVAL"):
        f10.pay_decision(_r, _s)
    _r.refresh_from_db()
    return _r
_paid = _approve(f10.pay_request(_m0, value="${PAY_MARKER}", request_no="SYN-PR-R" + f10._n()))
f10.pay_record(_paid)
_stage = f10.pay_request(_f5.member(), start=_dt10.date(2099, 1, 1), value="${PAY_REQUEST_MARKER}", request_no="SYN-PR-H" + f10._n(), requested_by=_maker10, created_by=_maker10)  # an unknown writer is refused as a maker
f10.submit_pay(_stage)
f10.pay_decision(_stage, "PERFORMANCE_REVIEW")
_perf = f10.pay_request(_f5.member(), start=_dt10.date(2099, 1, 1), value="${PAY_REQUEST_MARKER}", request_no="SYN-PR-P" + f10._n(), requested_by=_maker10, created_by=_maker10)
f10.submit_pay(_perf)
world10 = {
    "style_revision_id": str(wd.bom.style_revision_id), "bom_revision_id": str(wd.bom.pk), "opc_revision_id": str(wd.opc.pk), "bom_no": wd.bom.bom_no,
    "material_id": str(wd.line.material_id), "uom": str(wd.line.qty_uom_id), "machine_class_id": str(_f5.resource_class("MACHINE_CLASS").pk),
    "customer_id": str(_cust.pk), "estimate_id": str(_main.pk), "estimate_no": _main.estimate_no,
    "member_id": str(_m0.pk), "member_label": _m0.display_label, "bare_member_id": str(_bare.pk), "skill_validity_id": str(_ass[0].skill_validity_id),
    "aged": {"material_id": str(_wr.line.material_id), "uom": str(_wr.line.qty_uom_id), "reviewed_id": str(_aged[0].pk), "calculated_id": str(_aged[1].pk)},
    "pay_marker": "${PAY_MARKER}", "pay_request_marker": "${PAY_REQUEST_MARKER}",
    "overhead_card_id": str(_ovh.pk), "hidden_estimate_id": str(_hid.pk),
    "performance_request_id": str(_perf.pk), "performance_request_no": _perf.request_no,
    "performance_person": _perf.member.display_label, "hr_stage_person": _stage.member.display_label,
    "hr_stage_request_id": str(_stage.pk), "hr_stage_request_no": _stage.request_no,
}
`;
}

/** Python: the approved BOM revision of a style revision is replaced by an equal one with the next number (the same parts and
 * materials), or with `renew=False` only ended. Phase 04 does the same when a new revision is approved. */
export const REPLACE_BOM10 = `
def replace_bom10(style_revision_id, renew=True):
    from platform_core.devtools import phase04_factories as f4
    from platform_core.devtools.phase01_factories import user
    from platform_core.engineering.bom_models import BomLine, BomRevision
    old = BomRevision.objects.get(style_revision_id=style_revision_id, status="APPROVED")
    BomRevision.objects.filter(pk=old.pk).update(status="SUPERSEDED")
    if not renew:
        return {"id": "", "bom_no": ""}
    by = user()
    new = f4.bom_revision(old.style_revision, by, revision_no=old.revision_no + 1, change_reason="synthetic", parent_revision=old)
    (ln,) = BomLine.objects.filter(bom_revision=old)
    part = f4.node(f4.root(new), ln.qty_uom, qty="2")
    f4.line(part, material=ln.material, qty_uom=ln.qty_uom, net_qty=ln.net_qty, resolution="RESOLVED", waste_rate=ln.waste_rate, waste_source="LINE", waste_reason="synthetic")
    f4.decide(BomRevision, new, by, user())
    return {"id": str(new.pk), "bom_no": new.bom_no}
`;

/** Python after `world10Py`, for the e2e run only: the skill groups for labour rate runs (they add to `world10`). Each
 *  person gets a production line, so in the fidelity run they would lengthen the line list of page 03. */
export const LABOUR_GROUPS10 = `
gaps10 = {}
_days = _pd10(_PP10.JALALI_YEAR, _t)
_pays = ${JSON.stringify(RUN_PAY_MARKERS)}
_cal = _tl10.calendar()
_g1, _mm = _tl10.group(*_pays[:3], cal=_cal)
_g2 = _f5.resource_class("SKILL")
for _m in _mm:
    _tl10.skilled(_m, _g2)
_tl10.person(_g2, _cal, _pays[3])
_g3, _ = _tl10.group(*_pays[4:6], cal=_cal)
_g4 = _f5.resource_class("SKILL")
_g5, _ = _tl10.group(_pays[6], cal=_tl10.calendar(valid_from=_days[0] + _dt10.timedelta(days=40)))
_g6, _mp = _tl10.group(_pays[6], cal=_cal)
_due = f10.approved_pay_request(_mp[0], start=_t, value=_pays[5])  # due today, no pay record yet
_swap = _w10.world(price_amount="28000", labour_amount="40000", machine_amount="60000", members=3)
_we = _w10.world(price_amount="28000", labour_amount="40000", machine_amount="60000", members=3, labour_minutes={"basis": "ESTIMATE"})
_et = _est10.create_estimate(_caller10(_cost10), style_revision_id=str(_we.bom.style_revision_id), bom_revision_id=str(_we.bom.pk), opc_revision_id=str(_we.opc.pk), quantity="500", as_of=(_t - _dt10.timedelta(days=1)).isoformat())  # of yesterday: the others stay the newest
assert _et.estimated_time is True and _et.completeness == "COMPLETE"
_shape = _w10.Shape.new()
_source = _w10.world(shape=_shape, price_amount="28000", labour_amount="40000", machine_amount="60000", members=3, labour_minutes={"basis": "ESTIMATE"})
_target = _w10.world(shape=_shape, price_amount="28000", labour_amount="40000", machine_amount="60000", members=3, own_time=False)
_w10.time_group(_source, _target)
_gt = _est10.create_estimate(_caller10(_cost10), style_revision_id=str(_target.bom.style_revision_id), bom_revision_id=str(_target.bom.pk), opc_revision_id=str(_target.opc.pk), quantity="500", as_of=(_t - _dt10.timedelta(days=1)).isoformat())
assert _gt.estimated_time is True and _gt.completeness == "COMPLETE"
world10.update({
    "due_request_no": _due.request_no, "estimated_time_id": str(_et.pk), "group_time_id": str(_gt.pk),
    "swap": {"style_revision_id": str(_swap.bom.style_revision_id), "bom_revision_id": str(_swap.bom.pk), "bom_no": _swap.bom.bom_no, "opc_no": _swap.opc.opc_no},
    "run_pay_markers": _pays, "groups": {"visible": str(_g1.pk), "comparison": str(_g2.pk), "small": str(_g3.pk), "empty": str(_g4.pk), "gap": str(_g5.pk), "pending": str(_g6.pk)},
    "year_start": _days[0].isoformat(),
})
`;

/** Python after world10Py(), for the fidelity run only: more bases with a rate or price that is not valid yet, one estimate
 * each, calculated by the engine with the shipped policy. Rates and prices are immutable, so the seed moves their
 * first day with the triggers off (tests/phase10_world.unguarded). */
export const GAP_WORLDS10 = `${REPLACE_BOM10}
from django.db import transaction as _tx10
def _gap10(*names, overhead=True, **more):
    w = _w10.world(price_amount="28000", labour_amount="40000", machine_amount="60000", members=3, **more)
    with _tx10.atomic(), _w10.unguarded():
        for n in names:
            row = getattr(w, n)
            type(row).objects.filter(pk=row.pk).update(effective_from=_dt10.date(2099, 1, 1), effective_to=None)
    e = _est10.create_estimate(_caller10(_cost10), style_revision_id=str(w.bom.style_revision_id), bom_revision_id=str(w.bom.pk), opc_revision_id=str(w.opc.pk), quantity="500", as_of=(_t - _dt10.timedelta(days=0 if overhead else 2)).isoformat())  # the overhead rate starts yesterday
    assert e.completeness == "INCOMPLETE"
    return str(e.pk)
from platform_core.tests.test_phase10_outdated import replace_rate as _replace10
with _tx10.atomic():
    for _which, _amount in (("price", "29000"), ("machine", "61000")):  # from today; the estimates of yesterday become outdated
        _replace10(_wr, _which, _amount)
_wn = _w10.world(price_amount="28000", labour_amount="40000", machine_amount="60000", members=3)
_replaced = [_est10.create_estimate(_caller10(_cost10), style_revision_id=str(_wn.bom.style_revision_id), bom_revision_id=str(_wn.bom.pk), opc_revision_id=str(_wn.opc.pk), quantity=_q, as_of=_t.isoformat()) for _q in ("250", "500", "1000", "2000")]
assert all(_e.completeness == "COMPLETE" for _e in _replaced)
with _tx10.atomic():
    replace_bom10(_wn.bom.style_revision_id)
_we = _w10.world(price_amount="28000", labour_amount="40000", machine_amount="60000", members=3, labour_minutes={"basis": "ESTIMATE"})
_estimated = [_est10.create_estimate(_caller10(_cost10), style_revision_id=str(_we.bom.style_revision_id), bom_revision_id=str(_we.bom.pk), opc_revision_id=str(_we.opc.pk), quantity=_q, as_of=(_t - _dt10.timedelta(days=1)).isoformat()) for _q in ("250", "500", "1000", "2000")]
assert all(_e.completeness == "COMPLETE" and _e.estimated_time is True for _e in _estimated)
from platform_core.hr.models import PayChangeCancellation as _Cancel10
_stop = f10.approved_pay_request(_f5.member(), start=_dt10.date(2099, 1, 1), value="${PAY_REQUEST_MARKER}")
_Cancel10.objects.create(request=_stop, reason="دلیل ساختگی", requested_by=_maker10, created_by=_maker10)
gaps10 = {"estimated": str(_estimated[1].pk), "replaced": str(_replaced[1].pk), "labour": _gap10("labour"), "overhead": _gap10(overhead=False), "inputs": _gap10("labour", "machine", "price", overhead=False), "waiting": _gap10(wait={"std_person_min_per_unit": _D10("1")})}
`;

/** Python after the people: a request about the production manager and one about the owner, each at the stage of that person. */
export const OWN_REQUEST10 = `
from platform_core.identity.models import User as _U10
own10 = {}
for _k, _done in (("pm", ()), ("owner", ("PERFORMANCE_REVIEW", "HR_REVIEW"))):
    _own = f10.pay_request(_f5.member(user=_U10.objects.get(pk=people[_k]["user_id"])), start=_dt10.date(2099, 1, 1), value="${PAY_REQUEST_MARKER}", request_no="SYN-PR-O" + f10._n(), requested_by=_maker10, created_by=_maker10)
    f10.submit_pay(_own)
    for _s in _done:
        f10.pay_decision(_own, _s)
    own10[_k] = {"id": str(_own.pk), "no": _own.request_no, "name": _own.member.display_label}
`;

/** Python: an enrolled synthetic person with the roles; the result is `{username, secret, user_id}`. */
export const PERSON10 = (password: string) => `
import base64 as _b10, time as _time10
from urllib.parse import parse_qs as _pq10, urlparse as _up10
from platform_core.identity import mfa as _mfa10, totp as _totp10
def person10(username, label, roles):
    u = _person10(username=username, display_name=f"{label} ساختگی {SYN}", password="${password}")
    for r in roles:
        _role10(u, r)
    c = _caller10(u)
    start = _mfa10.start_enrolment(c)
    b32 = _pq10(_up10(start.provisioning_uri).query)["secret"][0]
    secret = _b10.b32decode(b32 + "=" * (-len(b32) % 8))
    for attempt in range(3):
        try:
            _mfa10.confirm_enrolment(c, _totp10.totp(secret, _time10.time() - 30))
            break
        except Exception:
            if attempt == 2:
                raise
            _time10.sleep(1)
    return {"username": u.username, "secret": b32, "user_id": str(u.pk)}
`;
