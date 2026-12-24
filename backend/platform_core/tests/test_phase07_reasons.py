"""F-3 (DEC-119, employer 2026-12-24): the six reasons of a line stop, and the question they leave open."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import transaction

from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.phase01_factories import user
from platform_core.production import downtimes, lists
from platform_core.production import models as m
from platform_core.production.refusals import R7

from .phase07_floor import Doubles, as_owner, doubles, refuses
from .phase07_plant import Plant
from .test_phase07_floor_services import CHAIN, begin, open_shift
from .test_phase07_orders import WHY
from .test_phase07_people import earlier, of, stop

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


@pytest.fixture
def plant(doubles: Doubles) -> Plant:
    f7.ensure_phase07_catalogue()
    return Plant(CHAIN).running(6)


def decided(title: str) -> m.ProductionReasonCode:
    return m.ProductionReasonCode.objects.get(title_fa=title, decision_id="DEC-119")


def test_exactly_the_six_and_what_was_not_said_is_open() -> None:
    f7.ensure_phase07_catalogue()
    rows = list(m.ProductionReasonCode.objects.all())
    assert {r.title_fa for r in rows} == SIX and len(rows) == 6
    for r in rows:
        assert (r.kind, r.status, r.decision_id) == ("LINE_STOP", "ACTIVE", "DEC-119")
        assert r.outside_operator_control is None  # nobody said it
        assert (r.proposed_by_id, r.approved_by_id) == (None, None)  # a decision, not a person of the system
        assert r.approved_at is not None and r.approved_at.isoformat() == "2026-12-24T08:26:36+00:00"
    assert {r.title_fa for r in rows if r.needs_machine} == {"خرابی دستگاه"}  # P07-INV-12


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
        m.ProductionReasonCode.objects.filter(title_fa="قطع برق").update(outside_operator_control=True)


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


def test_minutes_with_an_open_question_are_named_apart(plant: Plant) -> None:
    """Neither taken off his work nor held against him: whoever reads the row sees that they are open."""
    a, s = begin(plant), open_shift(plant)
    earlier(a, 50, 10)

    def open_question(begin_: int, end: int) -> None:
        d = stop(plant, begin_, end)
        with as_owner():
            m.ProductionDowntime.objects.filter(pk=d.pk).update(reason_code=decided("نبود نیرو"))

    open_question(40, 30)
    (r,) = of(plant.sup, s)
    assert [round(x, 1) for x in (r.worked_min, r.excluded_min, r.undecided_min)] == [40, 0, 10]
    stop(plant, 35, 25)  # outside his control, and half of it at the same time
    stop(plant, 24, 20, outside=False)
    (r,) = of(plant.sup, s)
    assert [round(x, 1) for x in (r.excluded_min, r.undecided_min)] == [10, 5]
