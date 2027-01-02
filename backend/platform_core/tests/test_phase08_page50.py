"""08.5g: what the independent review of page 50 asked for (REV-1420, REV-1421, REV-1424).
Every value is SYNTHETIC."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from typing import Any

import pytest
from django.db import connection, transaction
from django.db.models.functions import Now

from platform_core.commercial.models import CustomerOrderLine
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase06_factories as f6
from platform_core.devtools import phase08_factories as f8
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.engine.context import db_now
from platform_core.identity.models import User
from platform_core.quality.models import QualityCapaAction, QualityDeviationPermit, QualityNcr
from platform_core.quality.refusals import R8
from platform_core.quality.services import capa, ncr, permits, reads

from .phase08_world import NOTE, World, catalogue, refused, world
from .test_api_phase08_flows import CONFLICT, PERMIT, Api, Q, _permit_data, note
from .test_phase08_engine_services import _permit, _standard_of, files

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
CASES, PERMITS = f"{Q}/ncrs", f"{Q}/deviation-permits"
CHANGED, CONSENT = R8.DEVIATION_ORDER_GRADE_CHANGED, R8.DEVIATION_CONSENT_OF_OTHER_CUSTOMER


@pytest.fixture
def w() -> World:
    catalogue()
    return world()


def _order_asks(serial: Any, text: str | None) -> None:
    """The order asks for another grade now (Commercial has no such step yet, so the row is written)."""
    with connection.cursor() as cur:
        cur.execute("SET session_replication_role = replica")
        cur.execute(
            "UPDATE commercial_customer_order SET required_quality_requirement = %s WHERE id = %s",
            [text, CustomerOrderLine.objects.get(serial=serial).order_id],
        )
        cur.execute("SET session_replication_role = origin")


def _pages(api: Api, path: str, **params: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    cursor: dict[str, Any] = {}
    while True:
        got = api.get(path, **params, **cursor)
        out += got["items"]
        if got["page"]["next_cursor"] is None:
            return out
        cursor = {"cursor": got["page"]["next_cursor"]}


def _planned(case: QualityNcr, act: QualityCapaAction, by: User | None = None) -> QualityCapaAction:
    with transaction.atomic():
        f8.approve_plan(case, by)
    act.refresh_from_db()
    return act


# ------------------------------------------------------------------------------------------- REV-1420
def test_rev1420_the_oldest_of_51_cases_and_permits_is_reached(w: World) -> None:
    """51 open cases; one waiting permit that is older than 50 rejected ones: on a later page of the whole
    list, found by the number, and the permit alone among what waits."""
    a, g, serial = Api(w.a), f8.product_grades(), f8.a_serial("A")
    case, permit = f8.ncr(serial), f8.permit(g["A"], g["B"], serial=serial)
    for _ in range(50):
        f8.ncr(serial)
        ended = f8.submit(
            f8.permit(g["A"], g["B"], serial=serial, spec_revision=permit.spec_revision, created_by=w.m.user)
        )
        f8.step(ended, w.a.user, "REJECTED", rejected_by=w.a.user, rejected_at=Now(), reject_reason=NOTE)
    for path, key, old, no, waiting in (
        (CASES, "ncr_id", case, case.ncr_no, 51),
        (PERMITS, PERMIT, permit, permit.permit_no, 1),
    ):
        assert str(old.pk) not in [x[key] for x in a.get(path, page_size=50)["items"]]
        assert [x[key] for x in _pages(a, path, page_size=50)][-1] == str(old.pk)
        waits = [x[key] for x in _pages(a, path, open_only="true", page_size=20)]
        assert waits[-1] == str(old.pk) and len(waits) == waiting
        assert [x[key] for x in a.get(path, q=no)["items"]] == [str(old.pk)]
        assert a.get(path, q="SYN-NOT-THERE")["items"] == []
        assert len(_pages(a, path, open_only="false", page_size=20)) == 51


def test_rev1420_a_closed_case_waits_for_nobody(w: World) -> None:
    a, serial = Api(w.a), f8.a_serial()
    case, other = f8.investigated(serial=serial), f8.ncr(serial)
    act = f8.complete(_planned(case, f8.action(case)))
    with transaction.atomic():
        f8.check(act)
    case.refresh_from_db()
    with transaction.atomic():
        f8.close(f8.verify(case))
    assert [x["ncr_id"] for x in a.get(CASES, open_only="true")["items"]] == [str(other.pk)]
    assert a.get(CASES, open_only="true", state="CLOSED")["items"] == []
    assert [x["ncr_id"] for x in a.get(CASES, state="CLOSED")["items"]] == [str(case.pk)]


def test_rev1420_open_only_keeps_what_waits_for_somebody(w: World) -> None:
    a, g, serial = Api(w.a), f8.product_grades(), f8.a_serial("A")
    draft = f8.permit(g["A"], g["B"], serial=serial)
    sent = f8.submit(f8.permit(g["A"], g["B"], serial=serial))
    done = f8.approve_permit(f8.submit(f8.permit(g["A"], g["B"], serial=serial)))
    found = {x[PERMIT] for x in a.get(PERMITS, open_only="true")["items"]}
    assert found == {str(draft.pk), str(sent.pk)}
    assert a.get(PERMITS, open_only="true", state="APPROVED")["items"] == []
    assert [x[PERMIT] for x in a.get(PERMITS, state="APPROVED")["items"]] == [str(done.pk)]
    for path in (CASES, PERMITS):
        for name, value in (("open_only", "yes"), ("q", "x" * 101)):
            assert a.get(path, want=400, **{name: value})["errors"][0]["field"] == name


def test_rev1420_a_search_tells_nobody_which_goods_a_case_is_about(
    w: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A number of a serial or a lot finds the case only for who may see that number."""
    serial, lot = f8.a_serial(), f6.lot(f6.material()[0], w.m.user)
    of_serial, of_lot = f8.ncr(serial), f8.ncr(subject_kind="MATERIAL_LOT", material_lot=lot)
    permit = f8.permit(serial=serial)
    manager, product = holder("quality_manager"), holder("qc_inspector")

    def found(who: Who, path: str, q: str) -> list[str]:
        return [x["ncr_id" if path == CASES else PERMIT] for x in Api(who).get(path, q=q)["items"]]

    for who in (manager, product):
        assert found(who, CASES, serial.serial_number) == [str(of_serial.pk)]
        assert found(who, PERMITS, serial.serial_number) == [str(permit.pk)]
    assert found(manager, CASES, lot.lot_no) == [str(of_lot.pk)]
    assert found(product, CASES, lot.lot_no) == []  # he does not read the stock
    monkeypatch.setattr(reads, "NUMBER_RIGHTS", ())  # no role of the product reads cases without one of them
    assert found(product, CASES, serial.serial_number) == found(product, PERMITS, serial.serial_number) == []
    assert found(product, CASES, of_serial.ncr_no) == [str(of_serial.pk)]


# ------------------------------------------------------------------------------------------- REV-1421
def test_rev1421_the_order_grade_is_compared_when_a_permit_is_sent_and_at_each_approval(w: World) -> None:
    """DEC-019 Q1: the permit is for goods lower than what the order asks for now."""
    m, a, com = Api(w.m), Api(w.a), Api(w.com)
    g, one = f8.product_grades(), f"{PERMITS}/{{{PERMIT}}}"
    qa, commercial = {"capacity": "QA", **note}, {"capacity": "COMMERCIAL", **note}
    no = (*CONFLICT, CHANGED.value)
    p = m.do(PERMITS, _permit_data(w, g))
    serial = QualityDeviationPermit.objects.get(pk=p[PERMIT]).serial
    _order_asks(serial, "B")
    m.no(f"{one}/submit", note, no, p[PERMIT], p["row_version"])
    for unknown in (None, "SYN-?"):
        _order_asks(serial, unknown)
        m.no(f"{one}/submit", note, (*CONFLICT, "REQUIRED_GRADE_NOT_MAPPED"), p[PERMIT], p["row_version"])
    _order_asks(serial, "A")
    p = m.do(f"{one}/submit", note, p[PERMIT], p["row_version"])
    _order_asks(serial, "A+")
    a.no(f"{one}/approve", qa, no, p[PERMIT], p["row_version"])
    _order_asks(serial, "A")
    p = a.do(f"{one}/approve", qa, p[PERMIT], p["row_version"])
    _order_asks(serial, "B")
    com.no(f"{one}/approve", commercial, no, p[PERMIT], p["row_version"])
    assert com.do(f"{one}/reject", {"reason": NOTE}, p[PERMIT], p["row_version"])["state"] == "REJECTED"


def test_rev1421_a_draft_takes_over_the_new_grade_of_the_order(w: World) -> None:
    g = f8.product_grades()
    p = _permit(w, g)
    _order_asks(p.serial, "B")
    w.do(
        permits.update_permit,
        w.m,
        p,
        changes={"required_grade_id": g["B"].pk, "accepted_grade_id": g["C"].pk},
    )
    assert w.do(permits.submit_permit, w.m, p, note=NOTE).state == "SUBMITTED"


def test_rev1421_a_consent_belongs_to_the_customer_of_the_permit(w: World) -> None:
    """DEC-019 Q6: the written consent is that of the customer of these goods."""
    g, file = f8.product_grades(), files(w.m)[0]
    lines, _style = f5.confirmed_lines(2, required_quality_requirement="A")
    stranger = f8.a_serial("A")
    standard = {s.customer_id: _standard_of(s.customer, g["A"]).pk for s in (lines[0].serial, stranger)}

    def make(serial: Any, consent: str | None) -> QualityDeviationPermit:
        return _permit(
            w,
            g,
            serial=serial,
            spec_revision_id=standard[serial.customer_id],
            customer_consent_document_revision_id=consent,
        )

    first = make(lines[0].serial, file)
    make(lines[1].serial, file)  # the same customer: one letter for two serials
    refused(lambda: make(stranger, file), CONSENT, at="customer_consent_document_revision_id")
    draft = make(stranger, None)
    change = {"customer_consent_document_revision_id": file}
    refused(lambda: w.call(permits.update_permit, w.m, draft, changes=change), CONSENT)
    # the same content in another document
    revision = first.customer_consent_document_revision
    assert revision is not None
    copy = f8.clean_file(w.m.user)
    with connection.cursor() as cur:
        cur.execute("SET session_replication_role = replica")
        cur.execute(
            "UPDATE platform_document_revision SET sha256 = %s WHERE id = %s", [revision.sha256, copy.pk]
        )
        cur.execute("SET session_replication_role = origin")
    change = {"customer_consent_document_revision_id": str(copy.pk)}
    refused(lambda: w.call(permits.update_permit, w.m, draft, changes=change), CONSENT)


def test_rev1421_a_consent_of_another_customer_is_also_refused_when_sent_and_approved(w: World) -> None:
    """Rows that were written before this rule, or by two people at the same moment."""
    g, consent = f8.product_grades(), f8.clean_file(w.m.user)
    window = {"valid_from": db_now() - dt.timedelta(days=1), "valid_to": db_now() + dt.timedelta(days=1)}
    made = [
        f8.permit(
            g["A"],
            g["B"],
            serial=s,
            spec_revision=_standard_of(s.customer, g["A"]),
            customer_consent_document_revision=consent,
            created_by=w.m.user,
            **window,
        )
        for s in (f8.a_serial("A"), f8.a_serial("A"))
    ]
    one, other = made
    refused(lambda: w.call(permits.submit_permit, w.m, one, note=NOTE), CONSENT)
    f8.submit(one, w.m.user)
    refused(lambda: w.call(permits.approve_permit, w.a, one, capacity="QA", note=NOTE), CONSENT)
    f8.submit(other, w.m.user)
    w.do(permits.reject_permit, w.a, other, reason=NOTE)  # the file was attached there by mistake
    one.refresh_from_db()
    assert w.do(permits.approve_permit, w.a, one, capacity="QA", note=NOTE).state == "SUBMITTED"


# ------------------------------------------------------------------------------------------- REV-1424
def test_rev1424_who_only_planned_an_action_checks_its_effect_and_who_did_it_does_not(w: World) -> None:
    """DEC-147 asks only that the quality manager did not carry the action out."""

    def done(owner: Who, doer: Who) -> QualityCapaAction:
        case = f8.investigated()
        act = f8.action(case, owner=owner.user, by=w.a.user)
        return f8.complete(_planned(case, act, w.a2.user), doer.user)

    def check(who: Who, act: QualityCapaAction) -> Callable[[], Any]:
        ids = files(who)
        return lambda: w.call(
            capa.check_effectiveness,
            who,
            act,
            result="EFFECTIVE",
            note=NOTE,
            evidence_document_revision_ids=ids,
        )

    act = done(w.op, w.op)
    refused(check(w.op, act), code="ACCESS_DENIED")
    check(w.a, act)()  # planned it for a colleague
    case = act.ncr
    case.refresh_from_db()
    w.call(ncr.verify_ncr, w.a, case, note=NOTE, evidence_document_revision_ids=files(w.a))
    for mine in (done(w.a, w.op), done(w.op, w.a)):
        refused(check(w.a, mine), R8.VERIFIER_IS_ACTION_OWNER)
