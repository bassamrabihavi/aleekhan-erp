"""PHASE_08 / 08.3d (WORK-AHEAD): a critical defect makes a case (NCR) compulsory (DEC-153, employer card
2026-12-24 11:33 UTC, option (a)). Until one is opened, no decision on the goods is recorded, and
the decision names it. Synthetic data."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from functools import partial
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from platform_core.devtools import phase08_factories as f8
from platform_core.devtools import phase08_lot_factories as lf
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import holder
from platform_core.production import ports
from platform_core.quality import product_models as q
from platform_core.quality.lot_models import QualityLotDefect, QualityLotInspection
from platform_core.quality.refusals import R8
from platform_core.quality.services import blocked, dispositions, goods, lots
from platform_core.warehouse import holds as wh
from platform_core.warehouse.refusals import R6

from .phase08_product_world import Plant, with_store
from .phase08_world import NOTE, World, refused, world
from .test_phase08_lot_inspection import LotAndHold, inspect, measure, refused6, release, start, status
from .test_phase08_lot_inspection import decide as decide_lot
from .test_phase08_lot_inspection import submit as submit_lot
from .test_phase08_product_engine_returns import decide as decide_return
from .test_phase08_product_engine_returns import part, shipped
from .test_phase08_product_engine_review import find, open_return, submit
from .test_phase08_schema import _catalogue as _catalogue  # pytest fixture (autouse)

pytestmark = pytest.mark.django_db

REST = ("RELEASED", "UNDECIDED", 4, "A+")


@pytest.fixture
def w() -> World:
    return world()


@pytest.fixture
def plant(w: World) -> Plant:
    return Plant(w)


@pytest.fixture
def lot() -> LotAndHold:
    return lf.quarantined()


def found(plant: Plant, qty: int = 5) -> tuple[Any, q.QualityInspection]:
    """A submitted inspection with a critical defect; nobody opened a case yet."""
    sub = plant.g.submission(qty)
    i = plant.start(sub)
    plant.answer(i)
    find(plant.w, i)
    submit(plant.w, i, qty)
    return sub, i


def no(rule: str, fn: Callable[[], Any]) -> None:
    with pytest.raises(IntegrityError, match=rule), transaction.atomic():
        fn()


# ============================================================================ product inspections
@pytest.mark.parametrize("kind", ["HOLD", "REWORK", "SCRAP"])
def test_no_line_without_an_open_case_of_the_serial(w: World, plant: Plant, kind: str) -> None:
    sub, i = found(plant)
    line = (kind, "UNDECIDED", 1, None)
    act = partial(plant.decide, i, line)
    refused(act, R8.NCR_REQUIRED, at="lines[0].ncr_id")
    plant.case = lf.case(lf.quarantined()[0]).pk  # a case of a lot covers no pieces
    refused(act, R8.NCR_REQUIRED, at="lines[0].ncr_id")
    plant.case = f8.ncr().pk
    refused(act, R8.SUBJECT_REFERENCE_MISMATCH, at="lines[0].ncr_id")
    plant.open_case()
    act()
    assert goods.open_quantity(sub.pk) == ((4, 1) if kind == "HOLD" else (4, 0))


def test_every_line_names_the_case(w: World, plant: Plant) -> None:
    _sub, i = found(plant)
    case = plant.open_case()
    lines = plant.lines(("HOLD", "UNDECIDED", 4, None), ("SCRAP", "UNDECIDED", 1, None))
    del lines[1]["ncr_id"]
    refused(lambda: w.call(dispositions.decide, w.a, i, lines=lines, note=NOTE), R8.NCR_REQUIRED,
            at="lines[1].ncr_id")  # fmt: skip
    lines[1]["ncr_id"] = str(case)
    w.call(dispositions.decide, w.a, i, lines=lines, note=NOTE)
    assert set(q.QualityDispositionLine.objects.values_list("ncr_id", flat=True)) == {case}


def test_opened_is_enough_and_the_case_may_be_further_on(w: World, plant: Plant) -> None:
    _sub, i = found(plant)
    case = f8.contain(f8.ncr(plant.g.serial))
    assert case.state == "CONTAINED"
    plant.case = case.pk
    plant.decide(i, ("SCRAP", "UNDECIDED", 1, None))


def test_a_later_inspection_of_the_same_pieces_names_the_case_too(w: World, plant: Plant) -> None:
    sub, i = found(plant)
    plant.open_case()
    plant.decide(i, ("SCRAP", "UNDECIDED", 1, None))
    clean = plant.inspect(sub)
    case, plant.case = plant.case, None
    refused(lambda: plant.decide(clean, REST), R8.NCR_REQUIRED, at="lines[0].ncr_id")
    plant.case = case
    plant.decide(clean, REST)
    plant.case = None  # other pieces have nothing to do with it
    plant.decide(plant.inspect(plant.g.submission(2)), ("RELEASED", "UNDECIDED", 2, "A+"))


def test_a_replaced_entry_needs_a_case_as_well(w: World, plant: Plant) -> None:
    """INTERIM: who found the defect cannot spare the goods the case by replacing his entry."""
    i = plant.start(plant.g.submission(4))
    plant.answer(i)
    find(w, i, "MINOR", supersedes_inspection_defect_id=find(w, i))
    submit(w, i, 4)
    refused(lambda: plant.decide(i, REST), R8.NCR_REQUIRED, at="lines[0].ncr_id")
    plant.open_case()
    plant.decide(i, REST)


def test_a_critical_code_that_only_the_line_names(w: World, plant: Plant) -> None:
    i = plant.inspect(plant.g.submission(3))
    row = {"kind": "SCRAP", "source": "UNDECIDED", "quantity": 1}
    act = partial(w.call, dispositions.decide, w.a, i, note=NOTE)
    bad = f8.defect(severity="CRITICAL").pk
    refused(partial(act, lines=[row | {"defect_id": bad}]), R8.NCR_REQUIRED, at="lines[0].ncr_id")
    act(lines=[row | {"defect_id": f8.defect(severity="MAJOR").pk}])  # not critical: no case


def test_a_decision_is_taken_back_without_naming_the_case_again(w: World, plant: Plant) -> None:
    sub, i = found(plant)
    plant.open_case()
    plant.reverse(plant.decide(i, ("SCRAP", "UNDECIDED", 1, None)), by=w.a2)
    assert goods.open_quantity(sub.pk) == (5, 0)


def test_the_refusal_says_nothing_about_the_goods_and_leaves_nothing(w: World, plant: Plant) -> None:
    _sub, i = found(plant)
    out = refused(lambda: plant.decide(i, ("SCRAP", "UNDECIDED", 1, None)), R8.NCR_REQUIRED)
    assert not q.QualityDisposition.objects.exists()
    assert str(plant.g.serial.pk) not in str(out)


# ============================================================================ returns and blocked goods
def test_a_return_with_a_critical_defect(w: World, plant: Plant) -> None:
    with with_store() as store:
        rec = shipped(plant)
        back = open_return(w, plant, rec)
        i = q.QualityInspection.objects.get(return_reinspection=back)
        plant.answer(i)
        find(w, i)
        submit(w, i, 2)
        store.returns[back.return_id] = ports.CustomerReturn(back.return_id, plant.g.serial.pk, 2)
        act = partial(decide_return, plant, back, part(plant, "REWORK", 2, rec))
        refused(act, R8.NCR_REQUIRED, at="ncr_id")
        plant.case = f8.ncr().pk
        refused(act, R8.SUBJECT_REFERENCE_MISMATCH, at="ncr_id")
        case = plant.open_case()
        act()
        assert q.QualityReturnDisposition.objects.get().ncr_id == case


def test_a_part_of_a_return_with_a_critical_code(w: World, plant: Plant) -> None:
    with with_store() as store:
        rec = shipped(plant)
        back = plant.came_back([rec], 2, port=store)
        row = part(plant, "REWORK", 2, rec) | {"defect_id": f8.defect(severity="CRITICAL").pk}
        refused(lambda: decide_return(plant, back, row), R8.NCR_REQUIRED, at="ncr_id")
        plant.open_case()
        decide_return(plant, back, row)


def test_blocked_goods_with_a_critical_code(w: World, plant: Plant) -> None:
    with with_store():
        h = plant.hold(shipped(plant))
        act = partial(w.call, blocked.decide_blocked, w.a, product_hold_id=h.pk, kind="REWORK", quantity=1,
                      reason=NOTE, defect_id=f8.defect(severity="CRITICAL").pk)  # fmt: skip
        refused(act, R8.NCR_REQUIRED, at="ncr_id")
        refused(partial(act, ncr_id=f8.ncr().pk), R8.SUBJECT_REFERENCE_MISMATCH, at="ncr_id")
        case = plant.open_case()
        act(ncr_id=case)
        assert q.QualityBlockedGoodsDisposition.objects.get().ncr_id == case


# ============================================================================ material lots
def bad_lot(w: World, lot: LotAndHold) -> QualityLotInspection:
    i = start(w, lot[0])
    measure(w, i)
    w.call(lots.record_lot_defect, w.m, i, defect_id=f8.defect(severity="CRITICAL").pk, quantity="1")
    return submit_lot(w, i)


@pytest.mark.parametrize("what", ["KEEP_ON_HOLD", "REJECT_LOT"])
def test_a_lot_is_not_decided_without_a_case(w: World, lot: LotAndHold, what: str) -> None:
    lt, h = lot
    i = bad_lot(w, lot)
    refused(lambda: decide_lot(w, i, h, what), R8.NCR_REQUIRED, at="ncr_id")
    for other in (f8.ncr(), lf.case(lf.quarantined()[0])):
        named = partial(decide_lot, w, i, h, what, ncr_id=other.pk)
        refused(named, R8.SUBJECT_REFERENCE_MISMATCH, at="ncr_id")
    case = lf.case(lt)
    refused(lambda: decide_lot(w, i, h, what), R8.NCR_REQUIRED, at="ncr_id")  # it exists, but nobody named it
    decide_lot(w, i, h, what, ncr_id=case.pk)
    assert i.ncr_id == case.pk and status(lt) == ("REJECTED" if what == "REJECT_LOT" else "QUARANTINE")


def test_a_case_may_be_named_without_a_critical_defect(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    i, case = inspect(w, lt), lf.case(lt)
    decide_lot(w, i, h, ncr_id=case.pk)
    assert i.ncr_id == case.pk and status(lt) == "RELEASED"


def test_the_hold_page_takes_the_only_open_case(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    i = bad_lot(w, lot)
    refused6(lambda: release(w.a, h, "REJECT_LOT"), R6.LOT_INSPECTION_REQUIRED, "NCR_REQUIRED")
    case = lf.case(lt)
    lf.case(lt)
    refused6(lambda: release(w.a, h, "REJECT_LOT"), R6.LOT_INSPECTION_REQUIRED, "NCR_NOT_NAMED")
    decide_lot(w, i, h, "KEEP_ON_HOLD", ncr_id=case.pk)
    release(w.a, h, "REJECT_LOT")  # decided before, with a case
    assert status(lt) == "REJECTED"


def test_the_hold_page_records_the_case(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    i, case = bad_lot(w, lot), lf.case(lt)
    release(w.a, h, "REJECT_LOT")
    i.refresh_from_db()
    assert (i.status, i.disposition, i.ncr_id, status(lt)) == ("DECIDED", "REJECT_LOT", case.pk, "REJECTED")


def test_the_hold_page_releases_a_replaced_entry_only_with_a_case(w: World, lot: LotAndHold) -> None:
    lt, h = lot
    i = start(w, lt)
    measure(w, i)
    wrong = w.call(lots.record_lot_defect, w.m, i, defect_id=f8.defect(severity="CRITICAL").pk, quantity="1")
    w.call(lots.record_lot_defect, w.m, i, defect_id=f8.defect().pk, quantity="1",
           supersedes_lot_defect_id=wrong.related["lot_defect_id"])  # fmt: skip
    submit_lot(w, i)
    refused6(lambda: release(w.a, h), R6.LOT_INSPECTION_REQUIRED, "NCR_REQUIRED")
    case = lf.case(lt)
    release(w.a, h)
    i.refresh_from_db()
    assert (i.disposition, i.ncr_id, status(lt)) == ("RELEASE", case.pk, "RELEASED")
    # the finding is answered: a later hold for another reason needs no case
    again = wh.apply_quality_hold(holder("qa_inspector").caller, lot_id=lt.pk, reason=NOTE)
    clean = inspect(w, lt, w.o)
    decide_lot(w, clean, again)
    assert clean.ncr_id is None and status(lt) == "RELEASED"


# ============================================================================ database only
def test_direct_writes_of_a_lot_need_the_case(lot: LotAndHold) -> None:
    lt, h = lot
    i = lf.draft(lt)
    bad = f8.defect(severity="CRITICAL")
    QualityLotDefect.objects.create(
        inspection=i, defect=bad, severity="CRITICAL", quantity=1, recorded_by=i.created_by
    )
    lf.measure(i)
    lf.submit(i)
    by, rule = user(), "ck_quality_lot_inspection_case"
    no("ck_warehouse_quality_hold_case", lambda: lf.lift(h, by, "LOT_REJECTED"))
    no(rule, lambda: lf.decide(i, h, by, "KEEP_ON_HOLD"))
    no(rule, lambda: lf.decide(i, h, by, "KEEP_ON_HOLD", ncr=f8.ncr()))
    of = QualityLotInspection.objects.filter(pk=i.pk)
    case = lf.case(lt)
    no("quality_lot_inspection", lambda: of.update(ncr=case, updated_by=by))  # only the decision writes it
    lf.decide(i, h, by, "KEEP_ON_HOLD", ncr=case)
    no("terminal|DECIDED", lambda: of.update(ncr=None, updated_by=by))
    lf.lift(h, by, "LOT_REJECTED")


def test_direct_writes_of_products_need_the_case(
    w: World, plant: Plant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The engine's own check is off: the triggers of 0805 give the same reason."""
    monkeypatch.setattr(goods, "case_opened", lambda *a, **k: None)
    _sub, i = found(plant)
    act = partial(plant.decide, i, ("SCRAP", "UNDECIDED", 1, None))
    refused(act, R8.NCR_REQUIRED)
    plant.case = lf.case(lf.quarantined()[0]).pk
    refused(act, R8.NCR_REQUIRED)
    plant.open_case()
    act()
    plant.case = None
    bad = f8.defect(severity="CRITICAL").pk
    other = plant.inspect(plant.g.submission(2))
    row = {"kind": "SCRAP", "source": "UNDECIDED", "quantity": 1, "defect_id": bad}
    refused(lambda: w.call(dispositions.decide, w.a, other, lines=[row], note=NOTE), R8.NCR_REQUIRED)
    with with_store() as store:
        rec = shipped(plant, 6)
        back = plant.came_back([rec], 1, port=store)
        by_code = part(plant, "REWORK", 1, rec) | {"defect_id": bad}
        refused(lambda: decide_return(plant, back, by_code), R8.NCR_REQUIRED)
        dirty_back = open_return(w, plant, rec)
        found_in = q.QualityInspection.objects.get(return_reinspection=dirty_back)
        plant.answer(found_in)
        find(w, found_in)
        submit(w, found_in, 2)
        refused(lambda: decide_return(plant, dirty_back, part(plant, "REWORK", 2, rec)), R8.NCR_REQUIRED)
        h = plant.hold(rec)
        refused(lambda: w.call(blocked.decide_blocked, w.a, product_hold_id=h.pk, kind="REWORK", quantity=1,
                               reason=NOTE, defect_id=bad), R8.NCR_REQUIRED)  # fmt: skip


def test_a_closed_case_covers_nothing(w: World, plant: Plant, lot: LotAndHold) -> None:
    """The database function that every guard asks, and the service."""

    def covers(case: Any, serial: Any = None, of_lot: Any = None) -> bool:
        return bool(goods.sql("SELECT public.phase08_case_covers(%s, %s, %s)", case, serial, of_lot)[0])

    mine, other = f8.ncr(plant.g.serial), lf.case(lot[0])
    assert covers(mine.pk, plant.g.serial.pk) and covers(other.pk, None, lot[0].pk)
    assert not covers(mine.pk, uuid.uuid4()) and not covers(None, plant.g.serial.pk)
    assert not covers(other.pk, plant.g.serial.pk)
    f8.investigate(f8.contain(mine))
    act = f8.action(mine)
    f8.approve_plan(mine)
    act.refresh_from_db()
    f8.check(f8.complete(act))
    f8.close(f8.verify(mine))
    assert not covers(mine.pk, plant.g.serial.pk)
    refused(lambda: goods.case_opened(mine.pk, "ncr_id", serial_id=plant.g.serial.pk), R8.NCR_REQUIRED)
    _sub, i = found(plant)
    plant.case = mine.pk
    refused(lambda: plant.decide(i, ("SCRAP", "UNDECIDED", 1, None)), R8.SUBJECT_REFERENCE_MISMATCH,
            at="lines[0].ncr_id")  # fmt: skip
