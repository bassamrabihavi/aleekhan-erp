"""PHASE_09 / 09.7e (work-ahead): a decision of Quality on blocked goods against the commands of the store, on
two real connections. The second command is proven to WAIT for the first and is then judged by the committed
result. Every race runs with the audit chain lock (``chain``) and with the row locks alone (``rows``).
SYNTHETIC values only."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from platform_core.dispatch.commands import Outcome
from platform_core.dispatch.refusals import R9
from platform_core.dispatch.services import counts, shipments
from platform_core.engine import uow
from platform_core.engine.errors import AleekhanError
from platform_core.quality import product_models as q
from platform_core.quality.refusals import R8
from platform_core.quality.services import blocked

from .phase09_delivery_world import Depot, depot
from .phase09_world import NOTE, codes
from .test_phase05_db_races import _second_session_waits_for_first
from .test_phase06_db_races import phase06_race as phase06_race  # pytest fixture
from .test_phase09_store_port import decide, end, hold, issue

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase06_race")]


@pytest.fixture(params=["chain", "rows"])
def w(request: pytest.FixtureRequest, phase06_race: None, monkeypatch: pytest.MonkeyPatch) -> Depot:
    out = depot()
    if request.param == "rows":  # the lock is still taken when an audit row is written, after the row locks
        monkeypatch.setattr(uow, "acquire_chain_lock", lambda _using: None)
    return out


def _race(w: Depot, first: Callable[[], Any], second: Callable[[], Any]) -> Any:
    result = _second_session_waits_for_first(second, first)
    w.balances_are_exact()
    return result


def _is(result: Any, *expected: R8 | R9 | str) -> None:
    assert isinstance(result, AleekhanError), result
    assert codes(result) == [str(r) for r in expected] or str(result.code) in expected, result


def _decided() -> list[int]:
    return list(q.QualityBlockedGoodsDisposition.objects.values_list("quantity", flat=True))


def _end_as_seen(w: Depot, b: Any, seen: dict[str, int]) -> Any:
    return w.quality.call(blocked.end_blocked, w.quality.a2, b, reason=NOTE, **seen)


def test_a_pick_that_was_first_is_left_out_of_the_decision(w: Depot) -> None:
    """A decision needs a hold and a hold stops a pick, so the two meet at the hold: it waits for the pick,
    and the decision after it knows the picked pieces."""
    sh = w.plan(4)
    h = _race(w, lambda: w.pick(sh), lambda: hold(w))
    assert isinstance(h, q.QualityProductHold), h
    with pytest.raises(AleekhanError) as exc:
        decide(w, h, 7)
    _is(exc.value, R8.BLOCKED_GOODS_QUANTITY_EXCEEDED)
    decide(w, h, 6)


def test_a_pick_that_waits_for_the_decision_is_refused(w: Depot) -> None:
    sh, h = w.plan(4), hold(w)
    _is(_race(w, lambda: decide(w, h, 10), lambda: w.pick(sh)), R9.QC_HOLD_ACTIVE)
    assert _decided() == [10]


def test_a_departure_that_waits_for_the_decision_is_refused(w: Depot) -> None:
    sh = w.pick(w.plan(4))
    h = hold(w)
    _is(_race(w, lambda: decide(w, h, 6), lambda: w.depart(sh)), R9.QC_HOLD_ACTIVE)
    assert w.on_hand(w.a) == 10


def test_the_decision_sees_the_pick_that_was_just_given_back(w: Depot) -> None:
    sh = w.pick(w.plan(4))
    h = hold(w)
    cancel = lambda: w.call(shipments.cancel_shipment, w.wo, sh, reason=NOTE)  # noqa: E731
    result = _race(w, cancel, lambda: decide(w, h, 10))
    assert not isinstance(result, BaseException), result
    assert _decided() == [10]


def test_the_decision_sees_the_count_that_was_just_posted(w: Depot) -> None:
    h, c = hold(w), w.counted(4)
    approve = lambda: w.call(counts.approve_count, w.wm, c, reason=NOTE)  # noqa: E731
    _is(_race(w, approve, lambda: decide(w, h, 5)), R8.BLOCKED_GOODS_QUANTITY_EXCEEDED)
    assert _decided() == []


def test_a_count_and_a_move_wait_for_the_decision_without_a_deadlock(w: Depot) -> None:
    h = hold(w)
    result = _race(w, lambda: decide(w, h, 4), lambda: w.move(3, w.a, w.b))
    assert isinstance(result, Outcome), result
    c = w.counted(1)
    result = _race(w, lambda: decide(w, h, 6), lambda: w.call(counts.approve_count, w.wm, c, reason=NOTE))
    assert isinstance(result, Outcome), result
    assert (w.on_hand(w.a), w.on_hand(w.b)) == (1, 3)


def test_the_end_sees_the_last_piece_that_just_left(w: Depot) -> None:
    b = decide(w, hold(w), 10)
    c = w.counted(0)
    approve = lambda: w.call(counts.approve_count, w.wm, c, reason=NOTE)  # noqa: E731
    result = _race(w, approve, lambda: end(w, b))
    assert not isinstance(result, BaseException), result
    b.refresh_from_db()
    assert (b.state, b.issued_quantity) == ("ENDED", 0)


def test_the_last_issue_and_the_end_do_not_both_win(w: Depot) -> None:
    b = decide(w, hold(w), 10)
    mine = q.QualityBlockedGoodsDisposition.objects.get(pk=b.pk)
    seen = {"expected_version": mine.row_version}
    _is(
        _race(w, lambda: issue(w, b, 10), lambda: _end_as_seen(w, mine, seen)),
        "VERSION_CONFLICT",
    )
    b.refresh_from_db()
    assert (b.state, b.issued_quantity, w.on_hand(w.a)) == ("ISSUED", 10, 0)
