"""07.2 part B: deliveries of the warehouse on the floor, the count, real use and waste, returns (DEC-122)."""

from __future__ import annotations

import random
import uuid
from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest
from django.db import DatabaseError, transaction

from platform_core.devtools.engine_fixtures import with_role
from platform_core.engine.errors import AccessDenied, NotFound, VersionConflict
from platform_core.integration import dispatcher
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.production import batches, interfaces, materials, orders, p7common, policy, ports
from platform_core.production import floor as work
from platform_core.production import models as m
from platform_core.production.refusals import R7
from platform_core.warehouse import postings
from platform_core.warehouse.models import LotBalance, StockLedgerEntry
from platform_core.workflow.models import WorkTask

from .phase07_floor import Doubles, as_owner, days_ago, doubles, key, refuses, settle, supervisor
from .phase07_material import (
    WHY,
    MaterialPlant,
    deliver_events,
    floor,
    more_batches,
    real_material,
    sql,
    waste_reason,
)
from .test_phase07_floor_services import begin, count, hand_in, open_shift
from .test_phase07_walk import dispose

__all__ = ["doubles", "floor"]
pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def ready(floor: MaterialPlant) -> Any:
    """Both items issued in full and counted right."""
    a, b = floor.issue(0, "12"), floor.issue(1, "3")
    floor.accept(a, "12")
    floor.accept(b, "3")
    return floor, a, b


def nothing_written(act: Callable[[], Any]) -> None:
    def rows() -> Any:
        return AuditEvent.objects.count(), OutboxEvent.objects.count(), m.MaterialConsumption.objects.count()

    before = rows()
    act()
    assert rows() == before


# ------------------------------------------------------------------------------------- from the warehouse
def test_one_issue_is_one_delivery_without_a_stock_effect(floor: MaterialPlant) -> None:
    lot = floor.lots[0]
    entry = floor.issue(0, "5", deliver=False)
    assert not m.ProductionMaterialReceipt.objects.exists()
    stock = list(LotBalance.objects.filter(lot=lot).values_list("on_hand_qty", "reserved_qty"))
    entries = StockLedgerEntry.objects.count()
    deliver_events()
    (r,) = m.ProductionMaterialReceipt.objects.all()
    assert (r.stock_ledger_entry_id, r.serial_id, r.state) == (entry.pk, floor.serial.pk, "PENDING")
    assert r.accepted_qty is r.accepted_by_id is r.created_by_id is None
    # the same event again, and the handler by itself, change nothing
    OutboxEvent.objects.filter(event_type="warehouse.stock_transaction.issued").update(
        delivery_status="PENDING"
    )
    deliver_events()
    from platform_core.engine.context import Actor, RequestContext

    assert materials.issued(RequestContext(Actor.system()), entry.transaction_id) == []
    floor.accept(r, "5")
    floor.use(r, "3")
    assert m.ProductionMaterialReceipt.objects.count() == 1
    assert StockLedgerEntry.objects.count() == entries
    assert list(LotBalance.objects.filter(lot=lot).values_list("on_hand_qty", "reserved_qty")) == stock
    assert OutboxEvent.objects.filter(event_type="production.material.issued").count() == 1


def test_only_an_issue_of_this_serial_becomes_a_delivery(floor: MaterialPlant) -> None:
    entry = floor.issue(0, "5", deliver=False)
    receipt = StockLedgerEntry.objects.filter(kind="RECEIPT").first()
    assert receipt is not None
    other = MaterialPlant("1")
    for e, serial in ((receipt, floor.serial), (entry, other.serial)):
        with pytest.raises(DatabaseError, match="ck_production_material_receipt_issue"), transaction.atomic():
            m.ProductionMaterialReceipt.objects.create(stock_ledger_entry=e, serial=serial)
    m.ProductionMaterialReceipt.objects.create(stock_ledger_entry=entry, serial=floor.serial)
    with pytest.raises(DatabaseError, match="uq_production_material_receipt_issue"), transaction.atomic():
        m.ProductionMaterialReceipt.objects.create(stock_ledger_entry=entry, serial=floor.serial)


# --------------------------------------------------------------------------------------------- the count
def test_the_supervisor_counts_once_and_the_difference_is_a_task(floor: MaterialPlant) -> None:
    r = floor.issue(0, "12")
    for wrong in ("-1", "1.2345678", "", None, 5, 1.5, "1e3"):
        with refuses(R7.INVALID, field="accepted_qty"):
            floor.accept(r, wrong)  # type: ignore[arg-type]
    with refuses(R7.INVALID, field="difference_note"):
        floor.accept(r, "12", difference_note=WHY)
    with refuses(R7.REQUIRED, field="work_batch_ids"):
        floor.accept(r, "12", work_batch_ids=[])
    with refuses(R7.INVALID, field="work_batch_ids"):
        floor.accept(r, "12", work_batch_ids=[floor.batch().pk, uuid.uuid4()])
    with pytest.raises(VersionConflict):
        floor.accept(r, "12", expected_version=99)
    done = floor.accept(r, "10.5", difference_note=WHY)
    assert (done.state, done.accepted_qty, done.accepted_by_id) == ("DISPUTED", D("10.5"), floor.sup.user_id)
    assert floor.left(r) == D("10.5")  # only the smaller of the two
    (task,) = WorkTask.objects.filter(related_id=str(r.pk))
    assert (task.assignee_user_id, task.status, task.created_by_id) == (floor.who.user.pk, "ASSIGNED", None)
    assert "10.5" not in task.subject and "12" not in task.subject
    for again in ("10.5", "12"):
        with refuses(R7.ISSUE_ALREADY_ACCEPTED):
            floor.accept(r, again)
    # more than was issued is disputed as well, and does not make more material
    b = floor.issue(1, "3")
    assert floor.accept(b, "4").state == "DISPUTED" and floor.left(b) == 3


def test_who_counts(floor: MaterialPlant) -> None:
    r = floor.issue(0, "12")
    far = supervisor(MaterialPlant("1").line)
    with pytest.raises(NotFound):
        floor.accept(r, "12", caller=far)
    for who in (floor.operator, floor.pm, floor.who.caller):
        with pytest.raises(AccessDenied):
            floor.accept(r, "12", caller=who)
    # whoever issued it never counts it, also in the database
    with as_owner():
        StockLedgerEntry.objects.filter(pk=r.stock_ledger_entry_id).update(recorded_by_id=floor.sup.user_id)
    with refuses(R7.RECEIVER_IS_SENDER):
        floor.accept(r, "12")
    with pytest.raises(DatabaseError, match="RECEIVER_IS_SENDER"), transaction.atomic():
        m.ProductionMaterialReceipt.objects.filter(pk=r.pk).update(
            state="ACCEPTED", accepted_qty=12, accepted_by=floor.sup.user_id, accepted_at="2030-01-01T00:00Z"
        )


def test_a_count_never_changes_in_the_database(ready: Any) -> None:
    floor, a, _ = ready
    rows = m.ProductionMaterialReceipt.objects.filter(pk=a.pk)
    for change in (
        {"accepted_qty": D(11)},
        {"state": "DISPUTED"},
        {"state": "PENDING", "accepted_qty": None, "accepted_by": None, "accepted_at": None},
        {"serial_id": MaterialPlant("1").serial.pk},
    ):
        with pytest.raises(DatabaseError), transaction.atomic():
            rows.update(**change)
    with pytest.raises(DatabaseError), transaction.atomic():
        rows.delete()
    for table in ("production_material_consumption", "production_material_receipt_batch"):
        if table.endswith("consumption"):
            floor.use(a, "1")
        for act in (f"UPDATE {table} SET id = id", f"DELETE FROM {table}"):  # noqa: S608
            with pytest.raises(DatabaseError), transaction.atomic():
                sql(act)


def test_a_state_says_what_was_counted_and_names_a_batch(floor: MaterialPlant) -> None:
    r = floor.issue(0, "12")
    rows = m.ProductionMaterialReceipt.objects.filter(pk=r.pk)
    counted = {"accepted_by": floor.sup.user_id, "accepted_at": "2030-01-01T00:00Z"}
    for state, n in (("ACCEPTED", 11), ("DISPUTED", 12)):
        with pytest.raises(DatabaseError, match="_difference"), transaction.atomic():
            rows.update(state=state, accepted_qty=n, **counted)
    with pytest.raises(DatabaseError, match="_named"), transaction.atomic():
        rows.update(state="ACCEPTED", accepted_qty=12, **counted)
        settle()
    with pytest.raises(DatabaseError, match="MATERIAL_NOT_ACCEPTED"), transaction.atomic():
        m.MaterialReceiptBatch.objects.create(
            material_receipt=r, work_batch=floor.batch(), added_by_id=floor.sup.user_id
        )


# ------------------------------------------------------------------------------------ start and closing
def test_work_starts_when_the_whole_material_was_counted(floor: MaterialPlant) -> None:
    a = floor.issue(0, "12")
    with refuses(R7.MATERIAL_NOT_ACCEPTED):
        begin(floor)
    floor.accept(a, "12")
    assert floor.batch().status == "PLANNED"
    with refuses(R7.MATERIAL_NOT_ACCEPTED):  # the other item is missing
        begin(floor)
    b = floor.issue(1, "3", deliver=False)  # issued, and its event has not arrived
    with refuses(R7.MATERIAL_NOT_ACCEPTED):
        begin(floor)
    deliver_events()
    r = m.ProductionMaterialReceipt.objects.get(stock_ledger_entry=b)
    floor.accept(r, "3")
    assert floor.batch().status == "MATERIAL_READY"
    assert begin(floor).state == "RUNNING"


def test_a_short_count_stops_the_start_and_each_rule_can_be_switched(
    floor: MaterialPlant, monkeypatch: pytest.MonkeyPatch
) -> None:
    a = floor.issue(0, "12")
    floor.accept(a, "11")
    b = floor.issue(1, "3")
    floor.accept(b, "3")
    port = materials.OwnMaterial()
    assert port.material_accepted(floor.batch().pk) is False
    monkeypatch.setattr(materials, "RULES", replace(materials.RULES, whole_order_before_start=False))
    assert port.material_accepted(floor.batch().pk) is True
    late = more_batches  # a batch nobody named has no material, whatever the switch
    with refuses(R7.BATCH_QTY_EXCEEDS_ORDER):
        late(floor, 1)


def test_an_uncounted_delivery_stops_start_and_closing(
    floor: MaterialPlant, monkeypatch: pytest.MonkeyPatch
) -> None:
    a, b = floor.issue(0, "12"), floor.issue(1, "2")
    floor.accept(a, "12")
    floor.accept(b, "2")
    floor.issue(1, "1")
    port = materials.OwnMaterial()
    assert materials.uncounted(floor.serial.pk) and port.uncounted(floor.order.pk)
    soft = replace(
        materials.RULES,
        uncounted_stops_start=False,
        uncounted_stops_closing=False,
        whole_order_before_start=False,
    )
    monkeypatch.setattr(materials, "RULES", soft)
    assert port.material_accepted(floor.batch().pk) is True and not port.uncounted(floor.order.pk)
    monkeypatch.undo()
    assert port.material_accepted(floor.batch().pk) is False


def test_a_delivery_that_went_back_whole_needs_no_count(floor: MaterialPlant) -> None:
    floor.issue(0, "4")
    assert materials.uncounted(floor.serial.pk)
    floor.give_back("3")
    assert materials.uncounted(floor.serial.pk)
    floor.give_back("1")
    assert not materials.uncounted(floor.serial.pk)


def test_a_batch_made_later_is_named_with_the_same_count(doubles: Doubles) -> None:
    with ports.connected(real_material(doubles)):
        p = MaterialPlant("2")
        p.running(4)
        p.stock(0)
        p.separate()
        p.measure(0)
        r = p.issue(0, "12")
        p.accept(r, "12")
        second = more_batches(p, 2)
        port = materials.OwnMaterial()
        assert port.material_accepted(p.batch(0).pk) is True
        assert port.material_accepted(second.pk) is False and second.status == "PLANNED"
        with refuses(R7.INVALID, field="batch_operation_id"):
            p.use(r, "1", op=p.op("cut", second))
        with refuses(R7.ISSUE_ALREADY_ACCEPTED):
            p.accept(r, "11", second)
        version = m.ProductionMaterialReceipt.objects.get(pk=r.pk).row_version
        done = p.accept(r, "12", second)
        assert done.row_version == version + 1 and done.accepted_qty == 12
        second.refresh_from_db()
        assert second.status == "MATERIAL_READY" and p.use(r, "1", op=p.op("cut", second)).qty == 1
        # a part of a named batch needs no line of its own
        batches.split_batch(
            p.sup,
            p.batch(0).pk,
            expected_version=p.batch(0).row_version,
            qty=1,
            completed_operation_ids=[],
            reason=WHY,
            idempotency_key=key(),
        )
        part = m.WorkBatch.objects.get(source_work_batch__isnull=True, planned_qty=1)
        assert port.material_accepted(part.pk) is True and p.use(r, "1", op=p.op("cut", part)).qty == 1


# --------------------------------------------------------------------------------------- use and waste
def test_real_use_only_for_the_named_items_and_waste_with_a_reason(ready: Any) -> None:
    floor, a, b = ready
    with refuses(R7.MATERIAL_NOT_MEASURED):
        floor.use(b, "1")
    with refuses(R7.INVALID, field="reason_code_id"):
        floor.use(a, "1", reason_code_id=uuid.uuid4())
    for given in (None, uuid.uuid4()):  # the factory has named none: said so, and nothing is seeded
        with refuses(R7.REASON_CODE_NOT_ACTIVE, field="reason_code_id"):
            floor.use(a, "1", "WASTE", reason_code_id=given)
    assert not m.ProductionReasonCode.objects.filter(kind="MATERIAL_WASTE").exists()
    why = waste_reason()
    with refuses(R7.REQUIRED, field="reason_code_id"):
        floor.use(a, "1", "WASTE")
    with refuses(R7.REASON_CODE_NOT_ACTIVE):
        floor.use(a, "1", "WASTE", reason_code_id=floor.reasons["SCRAP"].pk)
    k = key()
    c = floor.use(a, "0.25", "WASTE", reason_code_id=why.pk, idempotency_key=k)
    nothing_written(lambda: floor.use(a, "0.250", "WASTE", reason_code_id=why.pk, idempotency_key=k))
    with refuses(R7.IDEMPOTENCY_PAYLOAD_MISMATCH):
        floor.use(a, "0.26", "WASTE", reason_code_id=why.pk, idempotency_key=k)
    assert (c.kind, c.qty, c.reason_code_id) == ("WASTE", D("0.25"), why.pk)
    for zero in ("0", "-1", "0.0000001"):
        with refuses(R7.INVALID, field="qty"):
            floor.use(a, zero)
    with refuses(R7.CONSUMPTION_EXCEEDS_ACCEPTED):
        floor.use(a, "11.750001")
    floor.use(a, "11.75")
    assert floor.left(a) == 0


def test_the_database_says_the_same_about_use(ready: Any) -> None:
    """Every refusal again under the services, with a posting of its own."""
    from platform_core.devtools import phase07_factories as f7

    floor, a, b = ready
    scrap = floor.reasons["SCRAP"].pk

    def row(**over: Any) -> None:
        with transaction.atomic():
            given = {
                "material_receipt": a,
                "batch_operation": floor.op("cut"),
                "kind": "USED",
                "qty": D(1),
                "recorded_by_id": floor.sup.user_id,
                "transaction": f7.posting(floor.order),
            }
            m.MaterialConsumption.objects.create(**{**given, **over})

    for match, over in (
        ("MATERIAL_NOT_MEASURED", {"material_receipt": b}),
        ("CONSUMPTION_EXCEEDS_ACCEPTED", {"qty": D("12.000001")}),
        ("REASON_CODE_NOT_ACTIVE", {"kind": "WASTE", "reason_code_id": scrap}),
        ("_waste", {"reason_code_id": scrap}),
        ("_qty_pos", {"qty": D(0)}),
        ("ck_production_posting_same_order", {"transaction": f7.posting(f7.released_order(floor.facts)[0])}),
    ):
        with pytest.raises(DatabaseError, match=match):
            row(**over)
    row()
    (first,) = m.MaterialConsumption.objects.all()
    with pytest.raises(DatabaseError, match="_mirror"):
        row(reverses=first, reason=WHY, qty=D(2))
    row(reverses=first, reason=WHY)
    with pytest.raises(DatabaseError, match="reverses_once"):
        row(reverses=first, reason=WHY)


def test_a_wrong_entry_is_taken_back_once_by_whose_turn_it_is(ready: Any) -> None:
    floor, a, _ = ready
    shift = open_shift(floor)
    c = floor.use(a, "5")

    def undo(caller: Any, of: Any = c, **over: Any) -> Any:
        given = {"reason": WHY, "idempotency_key": key()}
        return materials.reverse_material_consumption(caller, of.pk, **{**given, **over})

    with pytest.raises(NotFound):
        undo(floor.operator)
    with refuses(R7.REVERSAL_WINDOW_CLOSED):  # the turn is that of the line
        undo(floor.pm)
    with refuses(R7.REQUIRED, field="reason"):
        undo(floor.sup, reason="")
    k = key()
    mirror = undo(floor.sup, idempotency_key=k)
    assert undo(floor.sup, idempotency_key=k).pk == mirror.pk
    assert (mirror.reverses_id, mirror.qty, floor.left(a)) == (c.pk, 5, 12)
    with refuses(R7.ALREADY_REVERSED):
        undo(floor.sup)
    with refuses(R7.ENTRY_NOT_REVERSIBLE):
        undo(floor.sup, mirror)
    late = floor.use(a, "2")
    days_ago(shift)
    with refuses(R7.REVERSAL_WINDOW_CLOSED):  # no opened shift holds it now
        undo(floor.sup, late)
    assert undo(floor.pm, late).reverses_id == late.pk


# ------------------------------------------------------------------------------------------- returns
def test_the_warehouse_alone_posts_the_return_that_was_asked_for(ready: Any) -> None:
    floor, a, _ = ready
    floor.use(a, "7")
    with refuses(R7.CONSUMPTION_EXCEEDS_ACCEPTED):
        floor.ask_back(a, "5.5")
    k = key()
    q = floor.ask_back(a, "3", idempotency_key=k)
    assert floor.ask_back(a, "3", idempotency_key=k).pk == q.pk
    assert (q.status, floor.left(a)) == ("OPEN", 2)
    with refuses(R7.CONSUMPTION_EXCEEDS_ACCEPTED):  # asked back is not free
        floor.use(a, "2.5")
    for changes in ({"status": "POSTED"}, {"status": "POSTED", "posted_entry_id": a.stock_ledger_entry_id}):
        with pytest.raises(DatabaseError), transaction.atomic():
            m.MaterialReturnRequest.objects.filter(pk=q.pk).update(**changes)
    floor.give_back("2.5")  # the warehouse counted another quantity: that is not this request
    q.refresh_from_db()
    assert q.status == "OPEN" and floor.left(a) == D("-0.5")  # both stand, so nothing more is free
    with refuses(R7.CONSUMPTION_EXCEEDS_ACCEPTED):
        floor.use(a, "0.000001")
    materials.cancel_material_return(floor.sup, q.pk, reason=WHY, expected_version=q.row_version)
    assert floor.left(a) == D("2.5")
    q = floor.ask_back(a, "2", as_remnant=True)
    floor.give_back("2")  # not as a remnant
    q.refresh_from_db()
    assert q.status == "OPEN"
    with refuses(R7.STATE_NOT_ALLOWED):
        materials.cancel_material_return(
            floor.sup,
            materials.cancel_material_return(floor.sup, q.pk, reason=WHY, expected_version=q.row_version).pk,
            reason=WHY,
            expected_version=q.row_version + 1,
        )
    assert floor.left(a) == D("0.5")
    q = floor.ask_back(a, "0.5", as_remnant=True)
    entry = floor.give_back("0.5", remnant=True)
    q.refresh_from_db()
    assert (q.status, q.posted_entry_id, floor.left(a)) == ("POSTED", entry.pk, 0)
    with refuses(R7.STATE_NOT_ALLOWED):
        materials.cancel_material_return(floor.sup, q.pk, reason=WHY, expected_version=q.row_version)
    # the warehouse takes its entry back: the material is on the floor again
    postings.reverse_entry(floor.who.caller, entry.pk, reason=WHY)
    assert floor.left(a) == D("0.5")


def test_one_return_answers_one_request_the_oldest_first(ready: Any) -> None:
    floor, a, _ = ready
    one, two = floor.ask_back(a, "3"), floor.ask_back(a, "3")
    floor.give_back("3")
    dispatcher.drain()
    for q in (one, two):
        q.refresh_from_db()
    assert (one.status, two.status, floor.left(a)) == ("POSTED", "OPEN", 6)
    with pytest.raises(DatabaseError, match="request_entry"), transaction.atomic():
        m.MaterialReturnRequest.objects.filter(pk=two.pk).update(
            status="POSTED", posted_entry_id=one.posted_entry_id
        )


def test_what_is_refused_before_the_count_and_after_the_closing(floor: MaterialPlant) -> None:
    r = floor.issue(0, "12")
    early: list[Callable[[], Any]] = [lambda: floor.use(r, "1"), lambda: floor.ask_back(r, "1")]
    for act in early:
        with refuses(R7.MATERIAL_NOT_ACCEPTED):
            act()
    floor.accept(r, "12")
    c = floor.use(r, "1")
    q = floor.ask_back(r, "1")
    with as_owner():
        m.WorkOrder.objects.filter(pk=floor.order.pk).update(
            status="CLOSED", closed_by=floor.pm.user_id, closed_at="2030-01-01T00:00Z"
        )
    for act in (
        lambda: floor.use(r, "1"),
        lambda: floor.ask_back(r, "1"),
        lambda: floor.accept(r, "12"),
        lambda: materials.reverse_material_consumption(floor.sup, c.pk, reason=WHY, idempotency_key=key()),
    ):
        with refuses(R7.WORK_ORDER_CLOSED):
            act()
    assert (
        materials.cancel_material_return(floor.sup, q.pk, reason=WHY, expected_version=1).status
        == "CANCELLED"
    )


def test_who_uses_and_who_asks_back(ready: Any) -> None:
    floor, a, _ = ready
    far = supervisor(MaterialPlant("1").line)
    for act in (floor.use, floor.ask_back):
        with pytest.raises(NotFound):
            act(a, "1", caller=far)
        for who in (floor.operator, floor.pm, floor.who.caller):
            with pytest.raises(AccessDenied):
                act(a, "1", caller=who)
    q = floor.ask_back(a, "1")
    with pytest.raises(NotFound):
        materials.cancel_material_return(far, q.pk, reason=WHY, expected_version=1)
    with refuses(R7.INVALID, field="batch_operation_id"):  # an operation of another order
        floor.use(a, "1", batch_operation_id=MaterialPlant("1").running(1).op("cut").pk)


def test_an_order_closes_only_without_open_return_and_uncounted_delivery(
    doubles: Doubles, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The whole way: material in, work, Quality, store; then the two things that keep the order open."""
    qa, keeper = with_role("qa_inspector")[1], with_role("warehouse_officer")[1]
    with ports.connected(real_material(doubles)):
        p = MaterialPlant("2")
        p.running(6)
        p.stock(0, "50")
        p.separate()
        r = p.issue(0, "11.5")
        p.accept(r, "11.5")
        monkeypatch.setattr(materials, "RULES", replace(materials.RULES, whole_order_before_start=False))
        for name in ("cut", "gate", "pack"):
            if name == "gate":
                sub, decision = hand_in(p, 6), uuid.uuid4()
                dispose(qa, sub.pk, decision, ("RELEASED", "UNDECIDED", 6))
                continue
            a = begin(p, name)
            count(p, a, 6)
            a.refresh_from_db()
            work.close_activity(p.operator, a.pk, expected_version=a.row_version)
        rel = ports.QcRelease(uuid.uuid4(), decision, sub.pk, p.batch().pk)
        doubles.releases[rel.qc_release_id] = rel
        with transaction.atomic():
            interfaces.apply_fg_receipt(
                keeper,
                receipt_id=uuid.uuid4(),
                work_batch_id=p.batch().pk,
                qc_submission_id=sub.pk,
                qc_release_id=rel.qc_release_id,
                qty=6,
                idempotency_key=key(),
            )
        assert p.fresh().status == "COMPLETED"

        def close() -> m.WorkOrder:
            return orders.close_work_order(p.pm, p.order.pk, expected_version=p.fresh().row_version)

        q = p.ask_back(r, "1")
        with refuses(R7.WORK_ORDER_NOT_SETTLED):
            close()
        by = {"closed_by": p.pm.user_id, "closed_at": "2030-01-01T00:00Z"}
        with pytest.raises(DatabaseError, match="a return of material"), transaction.atomic():
            m.WorkOrder.objects.filter(pk=p.order.pk).update(status="CLOSED", **by)
            settle()
        p.give_back("1")  # the warehouse posts it
        q.refresh_from_db()
        assert q.status == "POSTED"
        late = p.issue(0, "0.5")
        with refuses(R7.WORK_ORDER_NOT_SETTLED):
            close()
        p.accept(late, "0.5")
        assert close().status == "CLOSED"


# ------------------------------------------------------------------------------- measured and calculated
def test_every_item_says_whether_its_use_is_measured_or_calculated(ready: Any) -> None:
    floor, a, _ = ready
    rows, entries = materials.batch_use(floor.batch())
    seen = {r.material.pk: r for r in rows}
    real, calc = seen[floor.items[0].pk], seen[floor.items[1].pk]
    assert (real.basis, real.material_group, real.calculated_qty) == ("MEASURED", "LEATHER", D(12))
    assert (real.used_qty, real.waste_qty) == (D(0), D(0)) and entries == []
    assert (calc.basis, calc.material_group, calc.calculated_qty) == ("CALCULATED", None, D(3))
    assert calc.used_qty is calc.waste_qty is None  # a calculated figure never looks like a measured one
    why = waste_reason()
    c = floor.use(a, "4")
    floor.use(a, "0.5", "WASTE", reason_code_id=why.pk)
    materials.reverse_material_consumption(floor.pm, c.pk, reason=WHY, idempotency_key=key())
    floor.use(a, "3")
    rows, entries = materials.batch_use(floor.batch())
    real = {r.material.pk: r for r in rows}[floor.items[0].pk]
    assert (real.used_qty, real.waste_qty, real.calculated_qty) == (D(3), D("0.5"), D(12))
    assert {e.pk for e in entries if e.taken_back} == {c.pk} and len(entries) == 3  # type: ignore[attr-defined]


def test_nobody_names_the_measured_items_until_it_is_decided_who(
    floor: MaterialPlant, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = floor.items[1].pk

    def name(caller: Any, **over: Any) -> Any:
        given = {"material_id": item, "material_group": "LINING", "reason": WHY}
        return materials.name_measured_material(caller, **{**given, **over})

    for who in (floor.sup, floor.operator, floor.who.caller):
        with pytest.raises(AccessDenied):
            name(who)
    with refuses(R7.MATERIAL_RULE_NOT_APPROVED):
        name(floor.pm)
    monkeypatch.setattr(materials, "RULES", replace(materials.RULES, manager_names_measured=True))
    for wrong in ({"material_group": "HARDWARE"}, {"material_id": uuid.uuid4()}):
        with refuses(R7.INVALID):
            name(floor.pm, **wrong)
    row = name(floor.pm)
    with refuses(R7.STATE_NOT_ALLOWED):
        name(floor.pm)
    assert materials.measured([item]) == {item: "LINING"}
    materials.retire_measured_material(floor.pm, row.pk, reason=WHY, expected_version=row.row_version)
    assert materials.measured([item]) == {}
    with pytest.raises(DatabaseError), transaction.atomic():
        m.MeasuredMaterial.objects.filter(pk=row.pk).update(status="ACTIVE")


def test_no_item_is_measured_and_no_waste_reason_exists_after_a_migration() -> None:
    assert not m.MeasuredMaterial.objects.exists()
    assert not m.ProductionReasonCode.objects.filter(kind="MATERIAL_WASTE").exists()


def test_one_line_of_the_policy_switches_it_off(
    floor: MaterialPlant, monkeypatch: pytest.MonkeyPatch
) -> None:
    r = floor.issue(0, "12")
    less = {k: v for k, v in policy.IN_FORCE.options.items() if k != "DEC-122"}
    monkeypatch.setattr(p7common, "IN_FORCE", policy.Policy(less))
    with refuses(R7.MATERIAL_RULE_NOT_APPROVED):
        floor.accept(r, "12")


# ------------------------------------------------------------------------------------------- the balance
@pytest.mark.parametrize("seed", range(6))
def test_nothing_is_counted_twice_per_batch_and_item(doubles: Doubles, seed: int) -> None:
    """Random issues, counts, use, waste, corrections, requests and returns of two items over two batches,
    against a model of plain sums: what is free, per delivery and per batch and item, and the stock of the
    warehouse."""
    rnd = random.Random(seed)  # noqa: S311
    with ports.connected(real_material(doubles)):
        p = MaterialPlant("4", "4", quantity=5)
        p.running(3, 2)
        for i in (0, 1):
            p.stock(i)
        p.separate()
        p.measure(0, 1)
        why = waste_reason()
        issued: dict[int, Decimal] = defaultdict(Decimal)
        back: dict[int, Decimal] = defaultdict(Decimal)
        item_of: dict[Any, int] = {}
        usable: dict[Any, Decimal] = {}
        out: dict[Any, Decimal] = defaultdict(Decimal)  # used, wasted, asked or gone back, per delivery
        used: dict[tuple[int, int, str], Decimal] = defaultdict(Decimal)
        live: list[tuple[Any, Any, int, str, Decimal]] = []
        asked: list[tuple[Any, Any, Decimal]] = []
        loose: dict[int, Decimal] = defaultdict(Decimal)  # taken back by the warehouse without a request
        rows: dict[Any, Any] = {}

        def free(r: Any) -> Decimal:
            i = item_of[r]
            pool = sum((usable[x] - out[x] for x in usable if item_of[x] == i), D(0)) - loose[i]
            return min(usable[r] - out[r], pool)

        for _ in range(45):
            what = rnd.choice("issue use use waste undo ask cancel post loose".split())
            n = D(rnd.randint(1, 5)) / 2
            if what == "issue":
                i = rnd.randint(0, 1)
                if issued[i] + n > 20:
                    continue
                r = p.issue(i, str(n))
                issued[i] += n
                counted = max(n + D(rnd.choice([0, 0, -1, 1])) / 2, D(0))
                p.accept(r, str(counted), p.batch(0), p.batch(1))
                rows[r.pk], item_of[r.pk], usable[r.pk] = r, i, min(n, counted)
            elif what in ("use", "waste", "ask") and rows:
                r = rnd.choice(list(rows))
                may = n <= free(r)
                b, kind = rnd.randint(0, 1), "WASTE" if what == "waste" else "USED"
                try:
                    if what == "ask":
                        asked.append((p.ask_back(rows[r], str(n)), r, n))
                    else:
                        reason = why.pk if what == "waste" else None
                        c = p.use(rows[r], str(n), kind, p.op("cut", b), reason_code_id=reason)
                        used[b, item_of[r], kind] += n
                        live.append((c, r, b, kind, n))
                    done = True
                except Exception as exc:
                    assert "left of this delivery" in str(exc), exc
                    done = False
                assert done == may, (what, n, free(r))
                out[r] += n if done else 0
            elif what == "undo" and live:
                c, r, b, kind, n = live.pop(rnd.randrange(len(live)))
                materials.reverse_material_consumption(p.pm, c.pk, reason=WHY, idempotency_key=key())
                out[r] -= n
                used[b, item_of[r], kind] -= n
            elif what == "cancel" and asked:
                q, r, n = asked.pop(rnd.randrange(len(asked)))
                materials.cancel_material_return(p.sup, q.pk, reason=WHY, expected_version=q.row_version)
                out[r] -= n
            elif what in ("post", "loose"):
                i = rnd.randint(0, 1)
                mine = [x for x in asked if item_of[x[1]] == i]
                n = mine[0][2] if what == "post" and mine else D("0.3")
                if back[i] + n > issued[i]:
                    continue
                p.give_back(str(n), i)
                back[i] += n
                hit = next((x for x in mine if x[2] == n), None)
                if hit is None:
                    loose[i] += n
                else:
                    asked.remove(hit)
                    hit[0].refresh_from_db()
                    assert hit[0].status == "POSTED"
            assert materials.left(rows) == {r: free(r) for r in rows}
        assert len(rows) > 2
        for b in (0, 1):
            seen = {x.material.pk: x for x in materials.batch_use(p.batch(b))[0]}
            for i, item in enumerate(p.items):
                x = seen[item.pk]
                assert (x.used_qty, x.waste_qty) == (used[b, i, "USED"], used[b, i, "WASTE"])
        for i in (0, 1):  # the warehouse knows only its own entries
            stock = sum(LotBalance.objects.filter(lot=p.lots[i]).values_list("on_hand_qty", flat=True))
            assert stock == 100 - issued[i] + back[i]
