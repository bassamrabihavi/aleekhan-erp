"""07.2 part B: two sessions on the same delivery (separate connections, committed rows). The second starts
while the first is still open and is proven to wait, or it is proven to do nothing twice."""

from __future__ import annotations

from dataclasses import replace
from functools import partial
from typing import Any

import pytest
from django.db import transaction

from platform_core.devtools import phase07_factories as f7
from platform_core.engine.context import Actor, RequestContext
from platform_core.production import material_counts, materials, orders, ports
from platform_core.production import models as m
from platform_core.production.refusals import R7

from .phase06_world import catalogue
from .phase07_floor import Doubles, key
from .phase07_material import WHY, MaterialPlant, real_material
from .test_phase07_service_races import in_tx, race, refused

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def plant(audit_cleanup: None) -> Any:
    catalogue()
    f7.ensure_phase07_catalogue()
    with ports.connected(real_material(Doubles())):
        p = MaterialPlant("2")
        p.running(6)
        p.stock(0)
        p.separate()
        p.measure(0)
        yield p


@pytest.fixture
def counted(plant: MaterialPlant) -> Any:
    r = plant.issue(0, "12")
    plant.accept(r, "12")
    return plant, r


def test_a_delivery_is_counted_once(plant: MaterialPlant) -> None:
    r = plant.issue(0, "12")
    act = partial(
        materials.accept_issued_material,
        plant.sup,
        r.pk,
        work_batch_ids=[plant.batch().pk],
        expected_version=r.row_version,
    )
    result = race(partial(act, accepted_qty="12"), partial(act, accepted_qty="11"))
    assert type(result).__name__ == "VersionConflict", result
    r.refresh_from_db()
    assert (r.state, r.accepted_qty) == ("ACCEPTED", 12)
    assert m.MaterialReceiptBatch.objects.count() == 1


def test_the_last_quantity_is_used_once(counted: Any) -> None:
    p, r = counted
    refused(race(partial(p.use, r, "7"), partial(p.use, r, "5.5")), R7.CONSUMPTION_EXCEEDS_ACCEPTED)
    assert p.left(r) == 5 and m.MaterialConsumption.objects.count() == 1


def test_use_and_return_do_not_take_the_same_quantity(counted: Any) -> None:
    p, r = counted
    refused(race(partial(p.ask_back, r, "7"), partial(p.use, r, "5.5")), R7.CONSUMPTION_EXCEEDS_ACCEPTED)
    assert p.left(r) == 5 and not m.MaterialConsumption.objects.exists()


def test_the_same_key_at_the_same_time_is_one_entry(counted: Any) -> None:
    p, r = counted
    again = partial(p.use, r, "2", idempotency_key=key())
    result = race(again, again)
    assert isinstance(result, m.MaterialConsumption), result
    assert m.MaterialConsumption.objects.count() == 1 and p.left(r) == 10


def test_an_entry_is_taken_back_once(counted: Any) -> None:
    p, r = counted
    c = in_tx(partial(p.use, r, "2"))

    def undo() -> Any:
        return materials.reverse_material_consumption(p.pm, c.pk, reason=WHY, idempotency_key=key())

    refused(race(undo, undo), R7.ALREADY_REVERSED)
    assert m.MaterialConsumption.objects.count() == 2 and p.left(r) == 12


def test_the_event_of_an_issue_makes_one_delivery(plant: MaterialPlant) -> None:
    """Two dispatchers with the same event: the second waits and finds the delivery."""
    e = plant.issue(0, "12", deliver=False)
    handle = partial(materials.issued, RequestContext(Actor.system()), e.transaction_id)
    result = race(handle, handle)
    assert result == [], result
    assert m.ProductionMaterialReceipt.objects.filter(stock_ledger_entry=e).count() == 1


def test_a_return_posts_the_request_or_it_is_cancelled(counted: Any) -> None:
    p, r = counted
    q = in_tx(partial(p.ask_back, r, "3"))
    e = in_tx(partial(p.give_back, "3", deliver=False))
    cancel = partial(
        materials.cancel_material_return, p.sup, q.pk, reason=WHY, expected_version=q.row_version
    )
    result = race(cancel, partial(materials.returned, RequestContext(Actor.system()), e.transaction_id))
    assert result == [], result
    q.refresh_from_db()
    assert q.status == "CANCELLED" and p.left(r) == 9  # the entry of the warehouse counts all the same


def correction(p: MaterialPlant, r: Any, qty: str) -> Any:
    r.refresh_from_db()
    return partial(
        material_counts.correct_material_count,
        p.pm,
        r.pk,
        accepted_qty=qty,
        reason=WHY,
        expected_version=r.row_version,
    )


def test_a_count_is_corrected_once_from_one_version(counted: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    p, r = counted
    monkeypatch.setattr(materials, "RULES", replace(materials.RULES, wrong_count_corrected=True))
    result = race(correction(p, r, "10"), correction(p, r, "11"))
    assert type(result).__name__ == "VersionConflict", result
    r.refresh_from_db()
    assert r.accepted_qty == 10 and m.MaterialCountCorrection.objects.count() == 1


def test_a_lower_count_and_a_use_do_not_take_the_same_quantity(
    counted: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    p, r = counted
    monkeypatch.setattr(materials, "RULES", replace(materials.RULES, wrong_count_corrected=True))
    refused(race(correction(p, r, "5"), partial(p.use, r, "6")), R7.CONSUMPTION_EXCEEDS_ACCEPTED)
    refused(race(partial(p.use, r, "4"), correction(p, r, "3")), R7.CONSUMPTION_EXCEEDS_ACCEPTED)
    assert p.left(r) == 1


def test_an_order_does_not_close_beside_a_return_request(counted: Any) -> None:
    """The closing waits for the request and then sees it (or an earlier reason why it stays open)."""
    p, r = counted
    p.order.refresh_from_db()

    def close() -> Any:
        return orders.close_work_order(p.pm, p.order.pk, reason=WHY, expected_version=p.order.row_version)

    refused(race(partial(p.ask_back, r, "1"), close), R7.STATE_NOT_ALLOWED, R7.WORK_ORDER_NOT_SETTLED)
    with transaction.atomic():
        assert m.MaterialReturnRequest.objects.get().status == "OPEN"
