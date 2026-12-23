// Synthetic PHASE_10 world for the 10.5 E2E suite and the DEC-061 fidelity run (Python run through `manage.py shell
// -c`; it needs nothing of the earlier worlds). Every value is SYNTHETIC «محیط آزمایشی — داده ساختگی»: the rates,
// prices, minutes, quantities, the margin and above all the PAY VALUES are invented markers, of nobody.
//   * a BOM and OPC with published synthetic time standards, decided prices and rates (tests/phase10_world.py);
//   * estimates calculated by the 10.3 engine at 100 / 250 / 500 / 1000 / 2000 pieces, one of them reviewed;
//   * people of the workforce with a skill assessment, a certificate that is valid, one that has expired, a training,
//     a pay record and three pay change requests (a draft, one at the HR stage, one of the record).
//
// TEST-ONLY (seed process only, never the server): a COMPLETE estimate needs the cost policy that is still open
// (DEC-021 follow-ups), so the seed sets `costing.policy.CURRENT` in ITS OWN Python process while it calculates and
// restores it right after. The running server keeps the open policy: every estimate made through the UI is INCOMPLETE
// (the suite asserts it).

export interface World10 {
  style_revision_id: string;
  bom_revision_id: string;
  opc_revision_id: string;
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
  hr_stage_request_id: string;
  hr_stage_request_no: string;
}

export const PAY_MARKER = "918273645";
export const PAY_REQUEST_MARKER = "927364518";

/** Python that builds the world (it defines `world10`); `SYN` is defined here. */
export function world10Py(): string {
  return `
import datetime as _dt10
from decimal import Decimal as _D10
from platform_core.costing import estimates as _est10, policy as _pol10
from platform_core.devtools import phase02_factories as _f2, phase05_factories as _f5, phase10_factories as f10
from platform_core.devtools.engine_fixtures import caller as _caller10, give_role as _role10, person as _person10
from platform_core.hr.models import Certificate as _Cert10, TrainingRecord as _Train10
from platform_core.tests import phase10_world as _w10
from platform_core.costing.p10common import today as _today10
SYN = "(محیط آزمایشی — داده ساختگی)"
_t = _today10()
_cost10, _fin10, _maker10 = _person10(), _person10(), _person10()
_role10(_cost10, "cost_officer")
_role10(_fin10, "finance_manager")
wd = _w10.world(price_amount="28000", labour_amount="40000", machine_amount="60000", members=3)
_old = _pol10.CURRENT
_pol10.CURRENT = _w10.POLICY  # TEST-ONLY, this process only (see the header)
try:
    _made = {}
    for _q in ("100", "250", "500", "1000", "2000"):
        _made[_q] = _est10.create_estimate(_caller10(_cost10), style_revision_id=str(wd.bom.style_revision_id), bom_revision_id=str(wd.bom.pk), opc_revision_id=str(wd.opc.pk), quantity=_q, as_of=_t.isoformat())
finally:
    _pol10.CURRENT = _old
_main = _made["500"]
assert _main.completeness == "COMPLETE", "the synthetic estimate must be complete"
from django.db.models.functions import Now as _Now10
from platform_core.costing.models import Estimate as _E10
_E10.objects.filter(pk=_main.pk).update(status="REVIEWED", reviewed_by=_fin10, reviewed_at=_Now10(), review_note="بازبینی ساختگی")
_main.refresh_from_db()
_cust = _f2.customer()
_mem = _f5.member()
_bare = _f5.member()
_ass = []
for _i, _lv in enumerate((4, 3, 2)):
    _a = f10.assessment(level=_lv, review_due=_t + _dt10.timedelta(days=60 + _i), **({} if _i else {}))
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
world10 = {
    "style_revision_id": str(wd.bom.style_revision_id), "bom_revision_id": str(wd.bom.pk), "opc_revision_id": str(wd.opc.pk),
    "material_id": str(wd.line.material_id), "uom": str(wd.line.qty_uom_id), "machine_class_id": str(_f5.resource_class("MACHINE_CLASS").pk),
    "customer_id": str(_cust.pk), "estimate_id": str(_main.pk), "estimate_no": _main.estimate_no,
    "member_id": str(_m0.pk), "member_label": _m0.display_label, "bare_member_id": str(_bare.pk), "skill_validity_id": str(_ass[0].skill_validity_id),
    "pay_marker": "${PAY_MARKER}", "pay_request_marker": "${PAY_REQUEST_MARKER}",
    "hr_stage_request_id": str(_stage.pk), "hr_stage_request_no": _stage.request_no,
}
`;
}

/** Python after world10Py(), for the fidelity run only: two more bases whose rate or price is not valid yet, one estimate
 * each, calculated by the engine with the SHIPPED open policy. Rates and prices are immutable, so the seed moves their
 * first day with the triggers off (tests/phase10_world.unguarded). */
export const GAP_WORLDS10 = `
from django.db import transaction as _tx10
def _gap10(*names):
    w = _w10.world(price_amount="28000", labour_amount="40000", machine_amount="60000", members=3)
    with _tx10.atomic(), _w10.unguarded():
        for n in names:
            row = getattr(w, n)
            type(row).objects.filter(pk=row.pk).update(effective_from=_dt10.date(2099, 1, 1), effective_to=None)
    e = _est10.create_estimate(_caller10(_cost10), style_revision_id=str(w.bom.style_revision_id), bom_revision_id=str(w.bom.pk), opc_revision_id=str(w.opc.pk), quantity="500", as_of=_t.isoformat())
    assert e.completeness == "INCOMPLETE"
    return str(e.pk)
gaps10 = {"labour": _gap10("labour"), "inputs": _gap10("labour", "machine", "price")}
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
