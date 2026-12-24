"""PHASE_08 / slice 1 (WORK-AHEAD): the findings REV-1340 to REV-1345 of the second engine review. REV-1341 is
in ``test_phase08_product_engine_returns`` and the races, REV-1345 also in the conservation run. Synthetic."""

from __future__ import annotations

from typing import Any

import pytest

from platform_core.production.start import Hold
from platform_core.quality import product_models as q
from platform_core.quality.refusals import R8
from platform_core.quality.services import dispositions, goods, inspections, product_reads

from .phase08_product_world import Plant
from .phase08_world import NOTE, World, refused, world
from .test_phase08_product_engine_review import dirty, find, state, submit
from .test_phase08_schema import _catalogue as _catalogue  # pytest fixture (autouse)

pytestmark = pytest.mark.django_db
REST = ("RELEASED", "UNDECIDED", 4, "A+")


@pytest.fixture
def w() -> World:
    return world()


@pytest.fixture
def plant(w: World) -> Plant:
    return Plant(w)


# ============================================================================ REV-1340 the hold comes back
@pytest.mark.parametrize("kind", ["SCRAP", "REWORK"])
def test_rev1340_the_hold_comes_back_with_the_bad_piece(w: World, plant: Plant, kind: str) -> None:
    sub, i = dirty(plant)
    bad = plant.decide(i, (kind, "UNDECIDED", 1, None))
    plant.decide(plant.inspect(sub), REST)
    assert state(plant) == Hold.CLEAR
    plant.reverse(bad, by=w.a2)
    assert goods.open_quantity(sub.pk) == (1, 0) and state(plant) == Hold.ON_HOLD
    again = plant.inspect(sub)
    assert state(plant) == Hold.ON_HOLD  # an inspection alone ends nothing
    plant.decide(again, ("SCRAP", "UNDECIDED", 1, None))
    assert state(plant) == Hold.CLEAR


@pytest.mark.parametrize("submitted", [False, True])
def test_rev1340_an_open_inspection_does_not_cover_what_came_back(
    w: World, plant: Plant, submitted: bool
) -> None:
    """The version that was seen before the reversal is stale. A decision on what an inspection covered before
    it ends no hold; the pieces that came back need an inspection of their own."""
    sub, i = dirty(plant)
    bad = plant.decide(i, ("SCRAP", "UNDECIDED", 1, None))
    other = plant.inspect(sub) if submitted else plant.start(sub)
    seen, editors = other.row_version, other.content_editors
    plant.reverse(bad, by=w.a2)
    other.refresh_from_db()
    assert other.row_version > seen
    assert other.content_editors == editors  # who takes a decision back did not inspect: he may still decide
    if not submitted:
        plant.answer(other)
        submit(w, other, 5)
        plant.decide(other, ("RELEASED", "UNDECIDED", 4, "A+"), by=w.a2)
        assert state(plant) == Hold.CLEAR  # submitted after the reversal, so it covered all five
        return
    refused(
        lambda: w.call(
            dispositions.decide, w.a, other, lines=plant.lines(REST), note=NOTE, expected_version=seen
        ),
        code="VERSION_CONFLICT",
    )
    plant.decide(other, REST)
    assert goods.open_quantity(sub.pk) == (1, 0) and state(plant) == Hold.ON_HOLD
    plant.decide(plant.inspect(sub), ("SCRAP", "UNDECIDED", 1, None))
    assert state(plant) == Hold.CLEAR


# ============================================================================ REV-1343 the finder
def test_rev1343_who_found_the_defect_takes_back_no_decision_on_these_pieces(w: World, plant: Plant) -> None:
    sub, i = dirty(plant)
    plant.decide(i, ("SCRAP", "UNDECIDED", 1, None))
    plant.decide(plant.inspect(sub, by=w.a2), ("RELEASED", "UNDECIDED", 1, "A+"))
    held = plant.decide(plant.inspect(sub, by=w.a2), ("HOLD", "UNDECIDED", 3, None))
    assert state(plant) == Hold.ON_HOLD
    refused(lambda: plant.reverse(held, by=w.m), R8.APPROVER_IS_MAKER)
    assert goods.open_quantity(sub.pk) == (0, 3)
    plant.reverse(held)
    assert goods.open_quantity(sub.pk) == (3, 0) and state(plant) == Hold.ON_HOLD


# ============================================================================ REV-1344 the decision page
def test_rev1344_the_decider_sees_a_critical_entry_that_was_replaced(w: World, plant: Plant) -> None:
    i = plant.start(plant.g.submission(3))
    plant.answer(i)
    wrong = find(w, i)
    assert product_reads.replaced_criticals(w.a.caller, i.pk) == []
    find(w, i, "MINOR", supersedes_inspection_defect_id=wrong)
    minor = find(w, i, "MINOR")
    find(w, i, "MAJOR", supersedes_inspection_defect_id=minor)
    submit(w, i, 3)
    assert [str(pk) for pk in product_reads.replaced_criticals(w.a.caller, i.pk)] == [wrong]
    rows: dict[str, Any] = {str(r.pk): r for r in product_reads.defects_found(w.a.caller, i.pk)}
    assert len(rows) == 4 and rows[wrong].severity == "CRITICAL"


# ============================================================================ REV-1345 the order in time
def test_rev1345_an_earlier_clean_decision_ends_no_later_critical_hold(w: World, plant: Plant) -> None:
    sub = plant.g.submission(5)
    plant.decide(plant.inspect(sub), ("RELEASED", "UNDECIDED", 1, "A+"))
    assert state(plant) == Hold.CLEAR
    i = plant.start(sub)
    plant.answer(i)
    find(w, i)
    assert state(plant) == Hold.ON_HOLD
    submit(w, i, 4)
    plant.open_case()
    plant.decide(i, ("SCRAP", "UNDECIDED", 1, None))
    assert goods.open_quantity(sub.pk) == (3, 0) and state(plant) == Hold.ON_HOLD
    plant.decide(plant.inspect(sub), ("RELEASED", "UNDECIDED", 3, "A+"))
    assert state(plant) == Hold.CLEAR
    assert q.QualityInspection.objects.filter(qc_submission=sub, status="DECIDED").count() == 3
    assert inspections.open_pieces(i) == 0
