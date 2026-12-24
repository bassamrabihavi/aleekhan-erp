"""PHASE_08 / 08.3c (WORK-AHEAD): the inspection of a lot against the services of the warehouse on PostgreSQL.
The second session is proven to WAIT for the first and decides on the committed result. SYNTHETIC values."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import transaction

from platform_core.devtools import phase08_factories as f8
from platform_core.devtools import phase08_lot_factories as lf
from platform_core.devtools.phase02_engine import holder
from platform_core.quality.lot_models import QualityLotInspection
from platform_core.quality.refusals import R8
from platform_core.quality.services import lots
from platform_core.warehouse import holds as wh
from platform_core.warehouse.models import QualityHold
from platform_core.warehouse.refusals import R6

from .phase08_world import NOTE, World, world
from .test_phase06_db_races import phase06_race as phase06_race  # pytest fixture
from .test_phase08_db_races import phase08_race as phase08_race  # pytest fixture
from .test_phase08_product_engine_races import race
from .threads import run_concurrently

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase08_race")]


@pytest.fixture
def w() -> World:
    return world()


def waiting(w: World) -> tuple[Any, QualityHold, Any]:
    """A lot in quarantine and its submitted inspection by ``w.m``."""
    with transaction.atomic():
        lt, h = lf.quarantined()
        return lt, h, lf.inspected(lt, w.m.user)


def decide(w: World, i: Any, h: QualityHold, what: str, by: Any = None) -> Any:
    return w.call(
        lots.decide_incoming_inspection,
        by or w.a,
        i,
        disposition=what,
        quality_hold_id=h.pk,
        quality_hold_version=h.row_version,
        note=NOTE,
    )


def release(w: World, h: QualityHold, what: str = "RELEASE", by: Any = None) -> Any:
    return wh.release_quality_hold(
        (by or w.a2).caller, h.pk, disposition=what, note=NOTE, expected_version=h.row_version
    )


def test_two_decisions_and_a_release_on_the_hold_page(w: World) -> None:
    lt, h, i = waiting(w)
    assert race(lambda: decide(w, i, h, "RELEASE"), lambda: decide(w, i, h, "REJECT_LOT", w.a2)) != ""
    lt.refresh_from_db()
    assert lt.quality_status == "RELEASED"
    lt, h, i = waiting(w)
    # kept first: the hold itself did not change, but its inspection now says no
    assert race(lambda: decide(w, i, h, "KEEP_ON_HOLD"), lambda: release(w, h)) == R6.LOT_INSPECTION_REQUIRED
    lt.refresh_from_db()
    assert lt.quality_status == "QUARANTINE"


def test_a_rejection_on_the_hold_page_and_a_new_inspection(w: World) -> None:
    """REV-1350: whoever comes second sees what the first one did."""

    def held() -> tuple[Any, QualityHold]:
        with transaction.atomic():
            lt, h = lf.quarantined()
            lf.material_standard(lt.material)
        return lt, h

    lt, h = held()
    begin = lambda: w.call(lots.start_incoming_inspection, w.m, material_lot_id=lt.pk)  # noqa: E731
    assert race(begin, lambda: release(w, h, "REJECT_LOT")) == R6.LOT_INSPECTION_REQUIRED
    lt, h = held()
    assert race(lambda: release(w, h, "REJECT_LOT"), begin) == R8.LOT_HOLD_NOT_ACTIVE


def test_a_new_hold_and_the_decision(w: World) -> None:
    lt, h, i = waiting(w)
    stop = holder("qa_inspector")

    def hold(lot: Any) -> Any:
        return wh.apply_quality_hold(stop.caller, lot_id=lot.pk, reason=NOTE)

    assert race(lambda: hold(lt), lambda: decide(w, i, h, "RELEASE")) == ""
    lt.refresh_from_db()
    assert lt.quality_status == "QUARANTINE"  # the new hold still stops it, and the inspection is older
    new = QualityHold.objects.get(lot=lt, status="ACTIVE")
    with pytest.raises(Exception, match="INSPECTION_OUTDATED"):
        release(w, new)
    lt, h, i = waiting(w)
    assert race(lambda: decide(w, i, h, "RELEASE"), lambda: hold(lt)) == ""
    lt.refresh_from_db()
    assert lt.quality_status == "ON_HOLD"


def test_an_entry_and_the_submission(w: World) -> None:
    with transaction.atomic():
        lt, _h = lf.quarantined()
        i = lf.draft(lt, w.m.user)
        lf.measure(i)
        critical = f8.defect(severity="CRITICAL")
    entry = lambda: w.call(lots.record_lot_defect, w.o, i, defect_id=critical.pk, quantity="1")  # noqa: E731
    i.refresh_from_db()
    seen = i.row_version
    submit = lambda: w.call(  # noqa: E731
        lots.submit_lot_inspection, w.m, i, inspected_quantity="1", note=NOTE, expected_version=seen
    )
    assert race(entry, submit) == "VERSION_CONFLICT"
    i.refresh_from_db()
    seen = i.row_version
    assert race(submit, entry) == R8.INSPECTION_NOT_DRAFT


def test_one_open_inspection_per_lot(w: World) -> None:
    with transaction.atomic():
        lt, _h = lf.quarantined()
        lf.material_standard(lt.material)
    people = (w.m, w.o)
    results = run_concurrently(
        lambda n: w.call(lots.start_incoming_inspection, people[n], material_lot_id=lt.pk), 2
    )
    assert sum(not isinstance(r, BaseException) for r in results) == 1, results
    assert QualityLotInspection.objects.filter(material_lot=lt).count() == 1
