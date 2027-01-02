"""PHASE_09 / 09.7e (work-ahead): Quality asks the real store. ``dispatch.quality_port`` answers the two
questions of ``quality.ports``; every step here goes through the commands of both phases, without a double.
SYNTHETIC values only."""

from __future__ import annotations

from typing import Any

import pytest

from platform_core.api.phase08.serializers import permits
from platform_core.devtools.phase02_engine import Who
from platform_core.dispatch.delivery_models import DispatchReturn
from platform_core.dispatch.models import FgLocation
from platform_core.dispatch.quality_port import StoreOfQuality
from platform_core.dispatch.services import returns, shipments, stock
from platform_core.production.models import WorkBatch
from platform_core.quality import ports
from platform_core.quality import product_models as q
from platform_core.quality.models import QualityDeviationPermit
from platform_core.quality.refusals import R8
from platform_core.quality.services import blocked, goods, holds

from .phase08_world import refused
from .phase09_delivery_world import Depot, depot
from .phase09_world import NOTE

pytestmark = pytest.mark.django_db


@pytest.fixture
def w() -> Depot:
    return depot()


def hold(w: Depot, rec: Any = None) -> q.QualityProductHold:
    out = w.quality.call(holds.apply_hold, w.quality.a, release_record_id=(rec or w.rec).pk, reason=NOTE)
    return q.QualityProductHold.objects.get(pk=out.id)


def decide(w: Depot, h: q.QualityProductHold, n: int, kind: str = "REWORK") -> Any:
    out = w.quality.call(
        blocked.decide_blocked,
        w.quality.a,
        product_hold_id=h.pk,
        kind=kind,
        quantity=n,
        reason=NOTE,
        scrap_confirmed=kind == "SCRAP",
    )
    return q.QualityBlockedGoodsDisposition.objects.get(pk=out.id)


def end(w: Depot, b: Any, who: Who | None = None) -> Any:
    out = w.quality.call(blocked.end_blocked, who or w.quality.a2, b, reason=NOTE)
    b.refresh_from_db()
    return out


def lift(w: Depot, h: q.QualityProductHold, who: Who | None = None) -> Any:
    h.refresh_from_db()
    return w.quality.call(holds.release_hold, who or w.quality.o, h, note=NOTE)


def issue(w: Depot, b: Any, n: int, loc: FgLocation | None = None) -> None:
    given = {"qc_disposition_id": b.pk, "location_id": (loc or w.a).pk, "qty": n}
    w.call(stock.issue_blocked_stock, w.wo, **given)
    b.refresh_from_db()


def too_many(w: Depot, h: q.QualityProductHold, n: int) -> None:
    refused(lambda: decide(w, h, n), R8.BLOCKED_GOODS_QUANTITY_EXCEEDED, at="quantity")


def still_here(w: Depot, b: Any) -> None:
    at = "blocked_goods_disposition_id"
    refused(lambda: end(w, b), R8.BLOCKED_GOODS_STILL_IN_STORE, at=at)
    b.refresh_from_db()
    assert b.state == "OPEN"


def test_the_store_is_connected_at_start_up() -> None:
    """``PlatformCoreConfig.ready``; nothing in this file connects it."""
    assert isinstance(ports._store, StoreOfQuality)


# ======================================================================================== the decision
def test_a_decision_leaves_picked_goods_out(w: Depot) -> None:
    sh = w.pick(w.plan(4))
    h = hold(w)
    too_many(w, h, 7)
    b = decide(w, h, 6)
    too_many(w, h, 1)
    w.call(shipments.cancel_shipment, w.wo, sh, reason=NOTE)  # the four are free again
    too_many(w, h, 5)
    decide(w, h, 4, "SCRAP")
    issue(w, b, 6)
    assert (b.state, w.on_hand(w.a)) == ("ISSUED", 4)


def test_a_decision_leaves_departed_goods_out(w: Depot) -> None:
    """They left without a permit: only the store knows, Quality alone counts ten."""
    w.gone(7)
    h = hold(w)
    too_many(w, h, 4)
    assert (goods.in_store(w.rec.pk), ports.free_in_store(w.rec.pk)) == (10, 3)
    decide(w, h, 3)


def test_a_decision_covers_goods_in_every_place(w: Depot) -> None:
    w.move(3, w.a, w.b)
    w.move(2, w.a, w.q)
    h = hold(w)
    too_many(w, h, 11)
    b = decide(w, h, 10)
    for n, loc in ((5, w.a), (3, w.b), (2, w.q)):
        assert b.state == "OPEN"
        issue(w, b, n, loc)
    assert b.state == "ISSUED"
    assert lift(w, h)


# ======================================================================================== its end
def test_a_decision_ends_only_after_the_last_piece_left(w: Depot) -> None:
    """Two of six are posted out, the other four are not found by the count."""
    w.gone(4)
    h = hold(w)
    b = decide(w, h, 6)
    still_here(w, b)
    issue(w, b, 2)
    w.correct_stock(1)
    still_here(w, b)  # one piece is enough
    w.correct_stock(0)
    end(w, b)
    assert (b.state, b.issued_quantity) == ("ENDED", 2)
    made = WorkBatch.objects.get(source_id=b.pk)
    assert made.source_kind == "STORE_BLOCKED"  # Production got the posted pieces, not the ended ones
    lift(w, h)


def test_picked_goods_keep_a_decision_open(w: Depot) -> None:
    sh = w.pick(w.plan(3))
    h = hold(w)
    b = decide(w, h, 7)
    w.correct_stock(3)  # the seven are missing, the picked three are there
    still_here(w, b)
    w.call(shipments.cancel_shipment, w.wo, sh, reason=NOTE)
    still_here(w, b)
    issue(w, b, 3)  # pieces cannot be told apart
    end(w, b)
    assert (b.state, b.issued_quantity) == ("ENDED", 3)


def test_goods_in_another_place_keep_a_decision_open(w: Depot) -> None:
    w.move(1, w.a, w.q)
    h = hold(w)
    b = decide(w, h, 10)
    w.correct_stock(0)
    still_here(w, b)
    issue(w, b, 1, w.q)
    end(w, b)
    assert b.state == "ENDED"


# ======================================================================================== a wrong grade
def test_a_hold_stays_from_the_way_back_to_the_decision(w: Depot) -> None:
    """An open notice without a receipt is always a wrong grade (agreed with PHASE_08)."""
    h = hold(w)
    w.call(returns.return_wrongly_graded_stock, w.wm, qc_release_id=w.rec.pk, reason=NOTE)
    refused(lambda: lift(w, h), R8.GRADED_RETURN_STILL_OPEN, at="product_hold_id")
    r = w.count_in(DispatchReturn.objects.get(), 10)
    refused(lambda: lift(w, h), R8.GRADED_RETURN_STILL_OPEN, at="product_hold_id")
    w.judged(r, ("RELEASED", 10, w.rec))
    lift(w, h)
    w.rec.refresh_from_db()
    assert w.rec.state == "ACTIVE"


def test_a_return_of_the_customer_does_not_keep_the_hold(w: Depot) -> None:
    """Its notice is never seen without its inspection, so it is no wrong grade."""
    sh = w.gone(4)
    w.deliver(sh, 4)
    r = w.back(sh, 2)
    h = hold(w)
    w.count_in(r, 2)
    lift(w, h)


# ======================================================================================== the permit
def test_a_permit_shows_what_has_left(w: Depot) -> None:
    rec = w.goods.released(5, "A", w.goods.permit("A", 5))
    assert rec.deviation_permit_id is not None
    permit_id = rec.deviation_permit_id
    w.goods.tell(rec.disposition)
    w.receive(5, rec=rec, loc=w.b)

    def left() -> int:
        (row,) = permits([QualityDeviationPermit.objects.get(pk=permit_id)])
        return int(str(row["dispatched_quantity"]))

    sh = w.pick(w.plan(4), (rec, w.b, 4))
    assert left() == 0
    w.depart(sh)
    assert left() == 4
    r = w.count_in(w.back(sh, 1, "DISPATCH_ENTRY_ERROR"), 1)
    w.judged(r, ("RELEASED", 1, rec))
    w.close(r)
    assert left() == 3
