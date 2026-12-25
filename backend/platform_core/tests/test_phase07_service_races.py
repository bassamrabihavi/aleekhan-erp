"""07.3 part B: two sessions in the services that other phases call (separate connections, committed rows).

The second session starts while the first is still open, and is proven to wait before the first commits."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from functools import partial
from typing import Any

import pytest
from django.db import transaction

from platform_core.engine.errors import AleekhanError
from platform_core.production import interfaces as api
from platform_core.production import models as m
from platform_core.production import ports, reads
from platform_core.production.refusals import R7, reason_of

from .phase06_world import catalogue
from .phase07_floor import Doubles, key, refuses
from .test_phase05_db_races import _second_session_waits_for_first
from .test_phase07_interfaces import Case, lines, released


@pytest.fixture
def case(audit_cleanup: None) -> Any:
    from platform_core.devtools import phase07_factories as f7

    catalogue()
    f7.ensure_phase07_catalogue()
    doubles = Doubles()
    with ports.connected(doubles.ports):
        yield Case(doubles)


pytestmark = pytest.mark.django_db(transaction=True)
uid = uuid.uuid4


def race(first: Callable[[], Any], second: Callable[[], Any]) -> Any:
    """What the second session gets; the first is still open when it starts."""

    def whole() -> Any:
        with transaction.atomic():
            return second()

    return _second_session_waits_for_first(whole, first)


def refused(result: Any, *reasons: R7) -> None:
    assert isinstance(result, AleekhanError), result
    assert reason_of(result) in [str(r) for r in reasons]


def in_tx(act: Callable[[], Any]) -> Any:
    with transaction.atomic():
        return act()


def test_the_last_undecided_unit_is_decided_once(case: Case) -> None:
    result = race(lambda: case.decide(released(4)), partial(case.decide, lines(("SCRAP", "UNDECIDED", 1))))
    refused(result, R7.DISPOSITION_EXCEEDS_UNDECIDED)


def test_the_same_disposition_twice_at_the_same_time_is_one(case: Case) -> None:
    d = uid()
    again = partial(case.decide, released(4), disposition_id=d)
    result = race(again, again)
    assert isinstance(result, api.DispositionResult), result
    assert m.QcDispositionEntry.objects.count() == 1


def test_the_same_receipt_twice_at_the_same_time_is_one(case: Case) -> None:
    rel, r = in_tx(lambda: case.release(2)), uid()
    result = race(*[partial(case.receive, rel, 2, receipt_id=r)] * 2)
    assert isinstance(result, api.ReceiptResult), result
    assert m.FgReceiptMirror.objects.count() == 1


def test_the_last_released_unit_is_received_once(case: Case) -> None:
    rel = in_tx(lambda: case.release(2))
    refused(race(*[partial(case.receive, rel, 2)] * 2), R7.RECEIPT_EXCEEDS_RELEASED)
    assert reads.receivable_quantity(case.wh, case.batch.pk) == 0


def test_a_receipt_and_the_reversal_of_its_disposition_do_not_pass_each_other(case: Case) -> None:
    rel = in_tx(lambda: case.release(2, pack=False))
    in_tx(lambda: case.f.make("pack", qty=2))
    d = case.doubles.releases[rel].disposition_id
    refused(race(partial(case.receive, rel, 1), partial(case.undo, d)), R7.DISPOSITION_GOODS_RECEIVED)


def test_a_receipt_waits_for_the_reversal_of_its_disposition(case: Case) -> None:
    rel = in_tx(lambda: case.release(2, pack=False))
    d = case.doubles.releases[rel].disposition_id
    refused(race(partial(case.undo, d), partial(case.receive, rel, 1)), R7.QC_RELEASE_UNKNOWN)


def test_goods_are_not_sent_back_and_unreceived_at_once(case: Case) -> None:
    rel = in_tx(lambda: case.release(2))
    r = in_tx(lambda: case.receive(rel, 2)).receipt_id
    back = partial(case.back, "STORE_BLOCKED", "REWORK", 1, 1)
    refused(race(back, partial(case.unreceive, r)), R7.RECEIPT_GOODS_SENT_BACK)


def test_one_decision_is_used_up_once_across_sessions(case: Case) -> None:
    """A decision of Quality names one batch, so two orders never share it; that the database would hold also
    for two orders is in ``test_phase07_db_races``."""
    other = in_tx(lambda: Case(case.doubles))
    for c in (case, other):
        in_tx(partial(c.receive, in_tx(partial(c.release, 2)), 2))
    source = uid()
    call = partial(case.back, "STORE_BLOCKED", "REWORK", 2, 2, source_id=source)
    refused(race(call, partial(call, idempotency_key=key())), R7.RETURN_EXCEEDS_RETURNED_QTY)
    with refuses(R7.DISPOSITION_CONTENT_DIFFERS):
        in_tx(partial(other.back, "STORE_BLOCKED", "REWORK", 2, 2, source_id=source))


def test_the_same_opening_key_opens_one_batch(case: Case) -> None:
    rel = in_tx(lambda: case.release(2))
    in_tx(lambda: case.receive(rel, 2))
    call = partial(case.back, "STORE_BLOCKED", "REWORK", 2, 1, source_id=uid(), idempotency_key=key())
    result = race(call, call)
    assert isinstance(result, api.ReturnedGoodsResult), result
    assert m.WorkBatch.objects.filter(batch_kind="RETURNED_GOODS").count() == 1
