"""F-3 (DEC-119): the five reasons of a pause (employer, 2027-01-02), the six of a line stop (2026-12-24) and
which of those six are outside the control of the operator (DEC-165, employer 2026-12-30 13:48:34 UTC: all
except a quality problem)."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import transaction

from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.phase01_factories import user
from platform_core.engine.context import db_now
from platform_core.maintenance.models import Downtime
from platform_core.production import downtimes, floor, lists
from platform_core.production import models as m
from platform_core.production.refusals import R7

from .phase07_floor import Doubles, as_owner, doubles, refuses
from .phase07_plant import Plant
from .test_phase07_floor_services import CHAIN, begin, open_shift
from .test_phase07_orders import WHY
from .test_phase07_people import MINUTE, earlier, of, stop

__all__ = ["doubles"]
pytestmark = pytest.mark.django_db
SIX = {  # the words of the employer
    "خرابی دستگاه",
    "نرسیدن مواد",
    "قطع برق",
    "نبود نیرو",
    "مشکل کیفیت",
    "تعویض قالب یا مدل",
}

PAUSES = {"نرسیدن کار از مرحله قبل", "نبود مواد", "خرابی دستگاه", "کار دیگر", "کار شخصی"}
QUALITY = "مشکل کیفیت"


@pytest.fixture
def plant(doubles: Doubles) -> Plant:
    f7.ensure_phase07_catalogue()
    return Plant(CHAIN).running(6)


def decided(title: str, kind: str = "LINE_STOP") -> m.ProductionReasonCode:
    return m.ProductionReasonCode.objects.get(title_fa=title, decision_id="DEC-119", kind=kind)


def test_exactly_the_six_and_only_quality_is_the_operators_own() -> None:
    f7.ensure_phase07_catalogue()
    rows = list(m.ProductionReasonCode.objects.exclude(kind="PAUSE"))
    assert {r.title_fa for r in rows} == SIX and len(rows) == 6
    for r in rows:
        assert (r.kind, r.status, r.decision_id) == ("LINE_STOP", "ACTIVE", "DEC-119")
        assert r.outside_operator_control is (r.title_fa != QUALITY)
        assert (r.proposed_by_id, r.approved_by_id) == (None, None)  # a decision, not a person of the system
        assert r.approved_at is not None and r.approved_at.isoformat() == "2026-12-24T08:26:36+00:00"
    assert {r.title_fa for r in rows if r.needs_machine} == {"خرابی دستگاه"}  # P07-INV-12


def test_exactly_the_five_of_a_pause_and_their_open_question() -> None:
    f7.ensure_phase07_catalogue()
    rows = list(m.ProductionReasonCode.objects.filter(kind="PAUSE"))
    assert {r.title_fa for r in rows} == PAUSES and len(rows) == 5
    for r in rows:
        assert (r.status, r.decision_id, r.needs_machine) == ("ACTIVE", "DEC-119", False)
        assert r.outside_operator_control is None  # whether a pause counts for the person was not asked
        assert (r.proposed_by_id, r.approved_by_id) == (None, None)
        assert r.approved_at is not None and r.approved_at.isoformat() == "2027-01-02T07:19:37+00:00"


def test_an_operator_pauses_with_each_of_the_five(plant: Plant) -> None:
    """His time stands still; the pause appears in no figure of his."""
    a, s = begin(plant), open_shift(plant)
    earlier(a, 50, 10)
    (before,) = of(plant.sup, s)
    for title in sorted(PAUSES):
        why = decided(title, "PAUSE")
        a = floor.pause_activity(plant.operator, a.pk, reason_code_id=why.pk, expected_version=a.row_version)
        a.refresh_from_db()
        assert (a.state, a.pause_reason_code_id) == ("PAUSED", why.pk)
        a = floor.resume_activity(plant.operator, a.pk, expected_version=a.row_version)
        a.refresh_from_db()
    (r,) = of(plant.sup, s)
    assert not any((before.excluded_min, before.undecided_min, r.excluded_min, r.undecided_min))
    with refuses(R7.REASON_CODE_NOT_ACTIVE):  # the list of the line stops is another one
        floor.pause_activity(
            plant.operator, a.pk, reason_code_id=decided("قطع برق").pk, expected_version=a.row_version
        )


def test_nobody_enters_a_decision_or_leaves_the_question_open_in_the_application() -> None:
    f7.ensure_phase07_catalogue()
    given: dict[str, Any] = {
        "kind": "LINE_STOP",
        "code": "SYN_X",
        "title_fa": "ساختگی",
        "needs_machine": False,
    }
    someone = user()
    for rule, over in (
        ("ck_production_reason_code_source", {"proposed_by": someone, "outside_operator_control": None}),
        ("ck_production_reason_code_source", {"decision_id": "DEC-119", "status": "PROPOSED"}),
        ("ck_production_reason_code", {"decision_id": "DEC-119", "status": "ACTIVE"}),
        (
            "ck_production_reason_code_source",
            {"decision_id": "DEC-119", "proposed_by": someone, "outside_operator_control": True},
        ),
    ):
        with pytest.raises(Exception, match=rule), transaction.atomic():
            m.ProductionReasonCode.objects.create(**given, **over)
    with pytest.raises(Exception, match="production_reason_code"), transaction.atomic():
        m.ProductionReasonCode.objects.filter(title_fa="قطع برق").update(outside_operator_control=False)


def test_a_stop_takes_one_and_it_can_be_retired(plant: Plant) -> None:
    power = decided("قطع برق")
    given: dict[str, Any] = {"line_id": plant.line.pk, "reason_code_id": power.pk}
    d = downtimes.start_downtime(plant.sup, **given)
    assert d.reason_code_id == power.pk
    with refuses(R7.MACHINE_DOWNTIME_REQUIRED):  # a machine that stands has its record in Maintenance
        downtimes.start_downtime(plant.sup, **{**given, "reason_code_id": decided("خرابی دستگاه").pk})
    gone = lists.retire_reason_code(plant.pm, power.pk, reason=WHY, expected_version=power.row_version)
    assert (gone.status, gone.decision_id) == ("RETIRED", "DEC-119")
    d.refresh_from_db()
    assert d.reason_code_id == power.pk and d.status == "OPEN"
    downtimes.cancel_downtime(plant.sup, d.pk, reason=WHY, expected_version=d.row_version)
    with refuses(R7.REASON_CODE_NOT_ACTIVE):
        downtimes.start_downtime(plant.sup, **given)


@pytest.mark.parametrize("title", sorted(SIX))
def test_only_the_minutes_of_a_quality_stop_stay_with_the_person(plant: Plant, title: str) -> None:
    a, s, why = begin(plant), open_shift(plant), decided(title)
    earlier(a, 50, 10)
    over: dict[str, Any] = {}
    if why.needs_machine:  # its minutes are those of the machine he works on
        machine = f5.machine(user(), home_line=plant.line)
        now = db_now()
        with as_owner():
            m.ProductionActivity.objects.filter(pk=a.pk).update(machine=machine)
            over["machine_downtime"] = Downtime.objects.create(
                machine=machine,
                kind="BREAKDOWN",
                reason_text=WHY,
                start_at=now - 40 * MINUTE,
                actual_recovery_at=now - 30 * MINUTE,
                status="RELEASED",
                released_by=user(),
                recorded_by=user(),
            )
    d = stop(plant, 40, 30, **over)
    with as_owner():
        m.ProductionDowntime.objects.filter(pk=d.pk).update(reason_code=why)
    (r,) = of(plant.sup, s)
    figures = [round(x, 1) for x in (r.worked_min, r.excluded_min, r.undecided_min)]
    assert figures == [40, 0 if title == QUALITY else 10, 0]


def test_minutes_with_an_open_question_are_named_apart(plant: Plant) -> None:
    """Neither taken off his work nor held against him: whoever reads the row sees that they are open. None of
    the six is open now; a decision that leaves the question out still can be."""
    with as_owner():
        unsaid = m.ProductionReasonCode.objects.create(
            kind="LINE_STOP",
            code="SYN_UNSAID",
            title_fa="ساختگی",
            needs_machine=False,
            status="ACTIVE",
            decision_id="DEC-119",
            approved_at=db_now(),
        )
    a, s = begin(plant), open_shift(plant)
    earlier(a, 50, 10)

    def open_question(begin_: int, end: int) -> None:
        d = stop(plant, begin_, end)
        with as_owner():
            m.ProductionDowntime.objects.filter(pk=d.pk).update(reason_code=unsaid)

    open_question(40, 30)
    (r,) = of(plant.sup, s)
    assert [round(x, 1) for x in (r.worked_min, r.excluded_min, r.undecided_min)] == [40, 0, 10]
    stop(plant, 35, 25)  # outside his control, and half of it at the same time
    stop(plant, 24, 20, outside=False)
    (r,) = of(plant.sup, s)
    assert [round(x, 1) for x in (r.excluded_min, r.undecided_min)] == [10, 5]
