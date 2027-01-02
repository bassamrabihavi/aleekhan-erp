"""PHASE_08 / 08.4f (WORK-AHEAD): two requests of PHASE_09 (its notes, section 36). Quality asks the store
before it decides on blocked goods and before it ends such a decision, and a hold stays while goods are
back for a wrong grade. ``Store`` of the product world answers here; the real store is asked in
``test_phase09_store_port.py``. Synthetic data."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pytest
from django.db import transaction

import platform_core.quality
from platform_core.quality import ports
from platform_core.quality import product_models as q
from platform_core.quality.refusals import R8
from platform_core.quality.services import blocked, goods, holds, returns

from .phase08_product_world import Plant, receive, with_store
from .phase08_world import NOTE, World, refused, world
from .test_phase08_product_engine_returns import decide, part, shipped
from .test_phase08_schema import _catalogue as _catalogue  # pytest fixture (autouse)

pytestmark = pytest.mark.django_db


@pytest.fixture
def w() -> World:
    return world()


@pytest.fixture
def plant(w: World) -> Plant:
    return Plant(w)


def cut(w: World, h: q.QualityProductHold, n: int) -> Any:
    h.refresh_from_db()
    return w.call(blocked.decide_blocked, w.a, product_hold_id=h.pk, kind="REWORK", quantity=n, reason=NOTE)


def lift(w: World, h: q.QualityProductHold) -> Any:
    h.refresh_from_db()
    return w.call(holds.release_hold, w.a2, h, note=NOTE)


# ------------------------------------------------------------------------------------------- blocked goods
def test_a_decision_covers_what_the_store_has_unpicked(w: World, plant: Plant) -> None:
    with with_store() as store:
        h = plant.hold(shipped(plant, 6))
        store.free = 2  # four of them left without a permit, or are picked: only the store knows
        refused(lambda: cut(w, h, 3), R8.BLOCKED_GOODS_QUANTITY_EXCEEDED, at="quantity")
        store.free = 0
        refused(lambda: cut(w, h, 1), R8.BLOCKED_GOODS_QUANTITY_EXCEEDED, at="quantity")
        store.free = 99  # never more than Quality counts itself
        refused(lambda: cut(w, h, 7), R8.BLOCKED_GOODS_QUANTITY_EXCEEDED, at="quantity")
        store.free = 2
        cut(w, h, 2)
    assert q.QualityBlockedGoodsDisposition.objects.get().quantity == 2


def test_without_the_store_a_decision_stands_on_our_own_count(w: World, plant: Plant) -> None:
    with with_store():
        h = plant.hold(shipped(plant, 6))
        with ports.connected(None):
            refused(lambda: cut(w, h, 7), R8.BLOCKED_GOODS_QUANTITY_EXCEEDED, at="quantity")
            cut(w, h, 6)


def test_the_rest_of_a_decision_ends_only_when_the_pieces_are_gone(w: World, plant: Plant) -> None:
    at = "blocked_goods_disposition_id"
    with with_store() as store:
        h = plant.hold(shipped(plant, 6))
        b = q.QualityBlockedGoodsDisposition.objects.get(pk=cut(w, h, 4).id)
        store.gone = False
        refused(lambda: w.call(blocked.end_blocked, w.a, b, reason=NOTE), R8.APPROVER_IS_MAKER)
        refused(
            lambda: w.call(blocked.end_blocked, w.a2, b, reason=NOTE), R8.BLOCKED_GOODS_STILL_IN_STORE, at=at
        )
        with ports.connected(None):
            refused(
                lambda: w.call(blocked.end_blocked, w.a2, b, reason=NOTE),
                R8.UPSTREAM_PHASE_NOT_AVAILABLE,
                at=at,
            )
        b.refresh_from_db()
        assert (b.state, b.ended_by_id) == ("OPEN", None)
        refused(lambda: lift(w, h), R8.BLOCKED_GOODS_STILL_OPEN)
        store.gone = True
        assert w.call(blocked.end_blocked, w.a2, b, reason=NOTE).state == "ENDED"


def test_quality_never_imports_the_store() -> None:
    sources = Path(platform_core.quality.__file__).parent.rglob("*.py")
    assert not [p.name for p in sources if "platform_core.dispatch" in p.read_text(encoding="utf-8")]


# ------------------------------------------------------------------------------------------- a wrong grade
@pytest.fixture(params=["engine", "database"])
def _guard(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """The second run switches the check of the service off: 0805 refuses the same with the same reason."""
    if request.param == "database":
        monkeypatch.setattr(goods, "wrong_grade_open", lambda _pk: False)


@pytest.mark.usefixtures("_guard")
def test_a_hold_stays_until_the_wrong_grade_is_decided(w: World, plant: Plant) -> None:
    with with_store():
        rec = shipped(plant, 6)
        h = plant.hold(rec)
        back = plant.came_back([rec], 6, "GRADE_ERROR")  # counted and inspected
        refused(lambda: lift(w, h), R8.GRADED_RETURN_STILL_OPEN)
        h.refresh_from_db()
        assert h.status == "ACTIVE"
        decide(plant, back, part(plant, "RELEASED", 6, rec))
        lift(w, h)
    rec.refresh_from_db()
    assert rec.state == "ACTIVE"


@pytest.mark.usefixtures("_guard")
def test_a_hold_stays_between_the_notice_and_the_count(w: World, plant: Plant) -> None:
    """The gap that PHASE_09 found: the goods have left the store and nobody has counted them yet."""
    with with_store():
        rec, back = shipped(plant, 6), uuid.uuid4()
        h = plant.hold(rec)
        with transaction.atomic():
            returns.announce(w.o.caller, return_id=back, release_record_ids=[rec.pk], received_quantity=6)
        refused(lambda: lift(w, h), R8.GRADED_RETURN_STILL_OPEN)
        with transaction.atomic():
            returns.counted_zero(w.o.caller, return_id=back)  # nothing was there
        lift(w, h)


@pytest.mark.parametrize("origin", ["REFUSED", "RECEIPT_ENTRY_ERROR"])
def test_another_return_does_not_keep_the_hold(w: World, plant: Plant, origin: str) -> None:
    with with_store():
        rec = plant.released(6)
        assert rec.disposition is not None
        plant.g.tell(rec.disposition)
        receipt = receive(rec, 6)
        h = plant.hold(rec)
        plant.came_back([rec], 6, origin, receipt=receipt if origin == "RECEIPT_ENTRY_ERROR" else None)
        lift(w, h)


def test_a_receipt_that_goes_back_is_no_wrong_grade_before_its_count(w: World, plant: Plant) -> None:
    with with_store():
        rec = plant.released(6)
        assert rec.disposition is not None
        plant.g.tell(rec.disposition)
        receipt = receive(rec, 6)
        h = plant.hold(rec)
        with transaction.atomic():
            returns.announce(w.o.caller, return_id=uuid.uuid4(), release_record_ids=[rec.pk],
                             received_quantity=6, receipt_id=receipt)  # fmt: skip
        lift(w, h)
