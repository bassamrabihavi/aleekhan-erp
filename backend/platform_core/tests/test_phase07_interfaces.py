"""07.3 part B: what Production offers to PHASE_08 / PHASE_09 / PHASE_11 (synthetic data, test doubles for the
other phases)."""

from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from typing import Any

import pytest
from django.db import transaction

from platform_core.authz.policy import Caller
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.engine_fixtures import caller as as_caller
from platform_core.devtools.engine_fixtures import give_role, with_role
from platform_core.engine.errors import AccessDenied, AleekhanError, EngineContractError, NotFound
from platform_core.identity.models import User
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.production import interfaces as api
from platform_core.production import models as m
from platform_core.production import ports, reads
from platform_core.production.book import Line, Outcome, Source, SourceKind
from platform_core.production.refusals import R7, reason_of

from .phase07_floor import Doubles, Floor, doubles, figures, key, new_line, refuses, settle, supervisor
from .phase07_reversal import taken_back
from .phase07_world import rng
from .test_phase07_guards import LINE

__all__ = ["doubles"]  # a fixture

pytestmark = pytest.mark.django_db

STEPS = ("cut", "paint", "stamp", "close", "polish")
uid = uuid.uuid4


def qa() -> Caller:
    return with_role("qa_inspector")[1]


def store_keeper() -> Caller:
    return with_role("warehouse_officer")[1]


def lines(*parts: tuple[str, str, int]) -> list[dict[str, Any]]:
    return [{"outcome": o, "source": s, "qty": n, "defect_code": None} for o, s, n in parts]


def released(n: int) -> list[dict[str, Any]]:
    return lines(("RELEASED", "UNDECIDED", n))


class Case:
    """An order of 6 with ``made`` units submitted at the final gate."""

    def __init__(self, doubles: Doubles, made: int = 4, quantity: int = 6) -> None:
        self.f = Floor(LINE, quantity, quantity)
        self.f.make(*STEPS, qty=made)
        self.sub = self.f.submit(qty=made)
        self.qa, self.wh, self.doubles = qa(), store_keeper(), doubles

    @property
    def batch(self) -> m.WorkBatch:
        return self.f.batch()

    def decide(self, parts: list[dict[str, Any]], **over: Any) -> api.DispositionResult:
        given: dict[str, Any] = {
            "qc_submission_id": self.sub.pk,
            "disposition_id": uid(),
            "lines": parts,
            "idempotency_key": key(),
        }
        return api.apply_quality_disposition(over.pop("caller", self.qa), **{**given, **over})

    def undo(self, disposition_id: uuid.UUID, **over: Any) -> api.DispositionReversalResult:
        given: dict[str, Any] = {
            "disposition_id": disposition_id,
            "reversal_id": uid(),
            "reason": "synthetic",
            "idempotency_key": key(),
        }
        return api.reverse_quality_disposition(over.pop("caller", self.qa), **{**given, **over})

    def release(self, n: int, *, pack: bool = True) -> uuid.UUID:
        """Decided, packed, and the release record of Quality exists; returns its id."""
        d = self.decide(released(n))
        rel = ports.QcRelease(uid(), d.disposition_id, self.sub.pk, d.work_batch_id)
        self.doubles.releases[rel.qc_release_id] = rel
        if pack:
            self.f.make("pack", qty=n)
        return rel.qc_release_id

    def receive(self, release: uuid.UUID, n: Any, **over: Any) -> api.ReceiptResult:
        given: dict[str, Any] = {
            "receipt_id": uid(),
            "work_batch_id": self.batch.pk,
            "qc_submission_id": self.sub.pk,
            "qc_release_id": release,
            "qty": n,
            "idempotency_key": key(),
        }
        return api.apply_fg_receipt(over.pop("caller", self.wh), **{**given, **over})

    def unreceive(self, receipt: uuid.UUID, **over: Any) -> api.ReceiptResult:
        given: dict[str, Any] = {
            "receipt_id": receipt,
            "reversal_id": uid(),
            "reason": "synthetic",
            "idempotency_key": key(),
        }
        caller = over.pop("caller", self.wh)
        return taken_back(lambda: api.reverse_fg_receipt(caller, **{**given, **over}), receipt)

    def back(self, kind: str, outcome: str, total: Any, n: Any, **over: Any) -> api.ReturnedGoodsResult:
        given: dict[str, Any] = {
            "source_kind": kind,
            "source_id": uid(),
            "serial_id": self.f.order.serial_id,
            "source_work_batch_id": self.batch.pk,
            "outcome": outcome,
            "returned_qty": total,
            "qty": n,
            "idempotency_key": key(),
        }
        who = over.pop("caller", self.qa if kind == "CUSTOMER_RETURN" else self.wh)
        given |= over
        if kind != "CUSTOMER_RETURN" and given["source_id"] not in self.doubles.goods_decisions:
            self.quality_decided(given["source_id"], (outcome, total))
        return api.open_returned_goods_rework(who, **given)

    def quality_decided(self, source: uuid.UUID, *parts: tuple[str, int], **over: Any) -> uuid.UUID:
        """The record of Quality on goods of this batch; ``source`` is its id."""
        mine = {
            "disposition_id": source,
            "decided_by": self.qa.user_id,
            "serial_id": self.f.order.serial_id,
            "source_work_batch_id": self.batch.pk,
            "in_force": True,
        }
        known = self.doubles.goods_decisions.get(source, ())
        rows = tuple(ports.GoodsDecision(**{**mine, "outcome": o, "qty": n, **over}) for o, n in parts)
        self.doubles.goods_decisions[source] = known + rows
        return source


@pytest.fixture
def case(doubles: Doubles) -> Case:
    return Case(doubles)


def counts() -> tuple[int, int, int, int]:
    return (
        m.ProductionPosting.objects.count(),
        m.QuantityLedgerEntry.objects.count(),
        AuditEvent.objects.count(),
        OutboxEvent.objects.count(),
    )


def events(event_type: str) -> list[dict[str, Any]]:
    return [dict(e.payload) for e in OutboxEvent.objects.filter(event_type=event_type).order_by("pk")]


# ------------------------------------------------------------------------------------------- quality
def test_a_disposition_moves_the_units_and_tells_it(case: Case) -> None:
    out = case.decide(
        lines(
            ("RELEASED", "UNDECIDED", 1),
            ("REWORK", "UNDECIDED", 1),
            ("SCRAP", "UNDECIDED", 1),
            ("HOLD", "UNDECIDED", 1),
        )
    )
    stock = case.f.stock()
    assert [stock[("gate", b)] for b in ("QC_RELEASED", "REWORK", "SCRAP", "QC_HELD")] == [1, 1, 1, 1]
    assert case.batch.status == "HOLD" and len(out.rework_order_ids) == 1  # the most restrictive state
    assert events("production.qc_submission.disposed") == [
        {
            "qc_submission_id": str(case.sub.pk),
            "work_batch_id": str(case.batch.pk),
            "disposition_id": str(out.disposition_id),
            "transaction_id": str(out.transaction_id),
        }
    ]
    assert events("production.rework.opened") == [
        {"rework_order_id": str(out.rework_order_ids[0]), "qc_submission_id": str(case.sub.pk)}
    ]
    assert AuditEvent.objects.filter(action="production.qc_submission.dispose").count() == 1


def test_a_disposition_is_idempotent_for_ever_on_its_id(case: Case) -> None:
    d = uid()
    first = case.decide(released(2), disposition_id=d, idempotency_key="k1")
    before = counts()
    assert case.decide(released(2), disposition_id=d, idempotency_key="k1") == first
    assert case.decide(released(2), disposition_id=d, idempotency_key="another key") == first
    assert case.decide(released(2), disposition_id=d, idempotency_key=key(), caller=qa()) == first
    with refuses(R7.DISPOSITION_CONTENT_DIFFERS):
        case.decide(released(1), disposition_id=d, idempotency_key="k1")
    with refuses(R7.IDEMPOTENCY_PAYLOAD_MISMATCH):
        case.decide(released(2), idempotency_key="k1")
    assert counts() == before


def test_the_right_of_the_deciding_phase_is_needed_too(case: Case) -> None:
    """REV-1005: who only sees the batch decides, receives and reverses nothing."""
    rel = case.release(2)
    got = case.receive(rel, 1)
    d = case.doubles.releases[rel].disposition_id
    calls: list[tuple[Callable[[Caller], Any], Caller]] = [
        (lambda c: case.decide(released(1), caller=c), case.qa),
        (lambda c: case.undo(d, caller=c), case.qa),
        (lambda c: case.back("STORE_BLOCKED", "REWORK", 1, 1, caller=c), case.wh),
        (lambda c: case.back("CUSTOMER_RETURN", "REWORK", 1, 1, caller=c), case.qa),
        (lambda c: case.receive(rel, 1, caller=c), case.wh),
        (lambda c: case.unreceive(got.receipt_id, caller=c), case.wh),
    ]
    readers = [with_role(r)[1] for r in ("management_viewer", "planning_officer", "production_manager")]
    readers += [supervisor(case.f.line), case.qa, case.wh]
    before = counts()
    for call, holder in calls:
        for reader in readers:
            if reader is not holder:
                with pytest.raises(AccessDenied):
                    call(reader)
    with ports.connected(ports.Ports()):  # nothing names the right: nothing is written
        for call, holder in calls:
            with refuses(R7.INTERFACE_NOT_CONNECTED):
                call(holder)
    assert counts() == before


def test_nobody_decides_the_units_he_submitted(case: Case) -> None:
    """REV-1005."""
    rel = case.release(2)
    case.receive(rel, 2)
    d = case.decide(lines(("HOLD", "UNDECIDED", 1))).disposition_id
    maker = case.sub.transaction.recorded_by
    User.objects.filter(pk=maker.pk).update(status="ACTIVE")
    give_role(maker, "qa_inspector")
    me = as_caller(maker)
    returned = uid()
    case.doubles.returns[returned] = ports.CustomerReturn(returned, case.f.order.serial_id, 1)
    before = counts()
    for call in (
        lambda: case.decide(released(1), caller=me),
        lambda: case.undo(d, caller=me),
        lambda: case.back("CUSTOMER_RETURN", "REWORK", 1, 1, caller=me, source_id=returned),
    ):
        with refuses(R7.DECIDER_IS_SUBMITTER):
            call()
    assert counts() == before


def test_goods_handed_over_ask_who_decided_not_who_carries_them(case: Case) -> None:
    """The person who submitted the units may carry them; his own decision on them is refused."""
    case.receive(case.release(3), 3)
    maker = case.sub.transaction.recorded_by
    User.objects.filter(pk=maker.pk).update(status="ACTIVE")
    give_role(maker, "warehouse_officer")
    me = as_caller(maker)
    own = case.quality_decided(uid(), ("REWORK", 1), decided_by=maker.pk)
    before = counts()
    for who in (me, case.wh):
        with refuses(R7.DECIDER_IS_SUBMITTER):
            case.back("STORE_BLOCKED", "REWORK", 1, 1, source_id=own, caller=who)
    with pytest.raises(AccessDenied):  # the right to decide is not the right to hand over
        case.back("STORE_BLOCKED", "REWORK", 1, 1, caller=case.qa)
    assert counts() == before
    out = case.back("STORE_BLOCKED", "REWORK", 1, 1, caller=me)
    told = AuditEvent.objects.get(action="production.returned_goods.open", resource_id=str(out.work_batch_id))
    assert told.after is not None
    assert told.after["decided_by"] == str(case.qa.user_id)
    assert told.after["handed_over_by"] == str(maker.pk) == str(told.actor_id)
    assert not {"decided_by", "handed_over_by"} & set(events("production.returned_goods.opened")[-1])


def test_the_call_says_what_quality_decided(case: Case) -> None:
    case.receive(case.release(4), 4)
    source = case.quality_decided(uid(), ("REWORK", 2), ("SCRAP", 1), ("RELEASED", 1))
    before = counts()
    call = partial(case.back, "STORE_BLOCKED", source_id=source)
    with refuses(R7.INVALID):  # an id Quality does not know
        case.doubles.goods_decisions[other := uid()] = ()
        case.back("STORE_BLOCKED", "REWORK", 1, 1, source_id=other)
    with refuses(R7.RETURN_EXCEEDS_RETURNED_QTY):  # the whole decision is 4
        call("REWORK", 2, 1)
    with refuses(R7.RETURN_EXCEEDS_RETURNED_QTY):  # 2 of them to rework
        call("REWORK", 4, 3)
    for differs in ({"serial_id": uid()}, {"source_work_batch_id": uid()}, {"outcome": "SCRAP"}):
        given = {"source_id": case.quality_decided(uid(), ("REWORK", 1), **differs)}
        with refuses(R7.DISPOSITION_CONTENT_DIFFERS):
            case.back("STORE_BLOCKED", "REWORK", 1, 1, **given)
    with refuses(R7.INVALID):  # a released piece goes back to the store, nothing opens for it
        call("RELEASED", 4, 1)
    twice = case.quality_decided(uid(), ("REWORK", 1), ("REWORK", 1))  # one row per outcome and batch
    with refuses(R7.DISPOSITION_CONTENT_DIFFERS):
        case.back("STORE_BLOCKED", "REWORK", 2, 1, source_id=twice)
    gone = case.quality_decided(uid(), ("REWORK", 1), in_force=False)
    with refuses(R7.DISPOSITION_REVERSED):
        case.back("STORE_BLOCKED", "REWORK", 1, 1, source_id=gone)
    assert counts() == before
    call("REWORK", 4, 1)  # in parts
    with refuses(R7.RETURN_EXCEEDS_RETURNED_QTY):
        call("REWORK", 4, 2)
    call("REWORK", 4, 1)
    call("SCRAP", 4, 1, scrap_confirmed=True)
    for outcome in ("REWORK", "SCRAP"):
        with refuses(R7.RETURN_EXCEEDS_RETURNED_QTY):
            call(outcome, 4, 1, scrap_confirmed=True)


def test_goods_that_leave_the_store_in_parts_are_opened_as_far_as_they_are_posted_out(case: Case) -> None:
    case.receive(case.release(4), 4)
    source = case.quality_decided(uid(), ("REWORK", 3), posted=0)
    call = partial(case.back, "STORE_BLOCKED", "REWORK", source_id=source)

    def posted(n: int) -> None:
        row = case.doubles.goods_decisions[source][0]
        case.doubles.goods_decisions[source] = (replace(row, posted=n),)

    with refuses(R7.RETURN_EXCEEDS_RETURNED_QTY):  # decided, still in the store
        call(3, 1)
    posted(2)
    call(3, 2)
    with refuses(R7.RETURN_EXCEEDS_RETURNED_QTY):
        call(3, 1)
    posted(4)  # never beyond the decision
    with refuses(R7.RETURN_EXCEEDS_RETURNED_QTY):
        call(3, 2)
    call(3, 1)


def test_no_right_to_hand_over_named_means_nobody_may(case: Case) -> None:
    case.receive(case.release(1), 1)
    case.doubles.rights = replace(case.doubles.rights, hand_over="")
    for who in (case.wh, case.qa):
        with pytest.raises(AccessDenied):
            case.back("STORE_BLOCKED", "REWORK", 1, 1, caller=who)


def test_a_disposition_id_of_another_order_is_refused(case: Case, doubles: Doubles) -> None:
    d = case.decide(released(1)).disposition_id
    other = Case(doubles, 2)
    with refuses(R7.DISPOSITION_CONTENT_DIFFERS):
        other.decide(released(1), disposition_id=d)


@pytest.mark.parametrize(
    ("parts", "reason"),
    [
        (released(5), R7.DISPOSITION_EXCEEDS_UNDECIDED),
        (lines(("RELEASED", "HELD", 1)), R7.DISPOSITION_EXCEEDS_UNDECIDED),
        (lines(("HOLD", "HELD", 1)), R7.INVALID),
        (lines(("LATER", "UNDECIDED", 1)), R7.INVALID),
        (lines(("RELEASED", "SOMEWHERE", 1)), R7.INVALID),
        ([{**released(1)[0], "grade": "A"}], R7.INVALID),
        ([], R7.REQUIRED),
        (released(0), R7.QUANTITY_NOT_INTEGER),
        (lines(("RELEASED", "UNDECIDED", "2")), R7.QUANTITY_NOT_INTEGER),  # type: ignore[arg-type]
    ],
)
def test_what_a_disposition_refuses(case: Case, parts: Any, reason: R7) -> None:
    before = counts()
    with refuses(reason):
        case.decide(parts)
    assert counts() == before


def test_a_disposition_goes_back_whole_and_once(case: Case) -> None:
    d = case.decide(lines(("RELEASED", "UNDECIDED", 2), ("REWORK", "UNDECIDED", 2)))
    r = uid()
    out = case.undo(d.disposition_id, reversal_id=r, idempotency_key="k")
    assert case.f.stock()[("gate", "QC_UNDECIDED")] == 4
    assert m.ReworkOrder.objects.get().state == "CANCELLED"
    assert events("production.quantity_ledger.reversed") == [
        {
            "transaction_id": str(out.transaction_id),
            "reversed_transaction_id": str(d.transaction_id),
            "work_batch_id": str(case.batch.pk),
        }
    ]
    before = counts()
    assert case.undo(d.disposition_id, reversal_id=r, idempotency_key="k") == out
    assert case.undo(d.disposition_id, reversal_id=r) == out
    with refuses(R7.DISPOSITION_CONTENT_DIFFERS):
        case.undo(d.disposition_id, reversal_id=r, reason="something else")
    with refuses(R7.DISPOSITION_REVERSED):
        case.undo(d.disposition_id)
    with refuses(R7.DISPOSITION_REVERSED):  # the old decision does not come back
        case.decide(
            lines(("RELEASED", "UNDECIDED", 2), ("REWORK", "UNDECIDED", 2)), disposition_id=d.disposition_id
        )
    with refuses(R7.REQUIRED):
        case.undo(d.disposition_id, reason=" ")
    assert counts() == before


def test_a_disposition_whose_goods_were_received_stays(case: Case) -> None:
    rel = case.release(2)
    case.receive(rel, 1)
    with refuses(R7.DISPOSITION_GOODS_RECEIVED):
        case.undo(case.doubles.releases[rel].disposition_id)


# ------------------------------------------------------------------------------------------- receipts
def test_a_receipt_is_booked_once(case: Case) -> None:
    rel, r = case.release(3), uid()
    out = case.receive(rel, 2, receipt_id=r, idempotency_key="k")
    assert out.disposition_id == case.doubles.releases[rel].disposition_id
    assert api_receivable(case) == 1
    before = counts()
    assert case.receive(rel, 2, receipt_id=r, idempotency_key="k") == out
    assert case.receive(rel, 2, receipt_id=r) == out
    with ports.connected(ports.Ports(finished_goods=case.doubles)):  # a repetition needs nothing from Quality
        assert case.receive(rel, 2, receipt_id=r) == out
    for release, n, over in ((rel, 1, {}), (uid(), 2, {}), (rel, 2, {"qc_submission_id": uid()})):
        with refuses(R7.RECEIPT_CONTENT_DIFFERS):
            case.receive(release, n, receipt_id=r, **over)
    with refuses(R7.IDEMPOTENCY_PAYLOAD_MISMATCH):
        case.receive(rel, 1, idempotency_key="k")
    assert counts() == before
    assert events("production.fg_receipt.booked") == [
        {"receipt_id": str(r), "work_batch_id": str(case.batch.pk), "transaction_id": str(out.transaction_id)}
    ]


def api_receivable(case: Case) -> int:
    return reads.receivable_quantity(case.wh, case.batch.pk)


def test_what_a_receipt_refuses(case: Case, doubles: Doubles) -> None:
    rel = case.release(2, pack=False)
    with refuses(R7.RECEIPT_EXCEEDS_FINISHED):
        case.receive(rel, 1)
    case.f.make("pack", qty=2)
    before = counts()
    with refuses(R7.RECEIPT_EXCEEDS_RELEASED):
        case.receive(rel, 3)
    with refuses(R7.QUANTITY_NOT_INTEGER):
        case.receive(rel, 1.0)
    with refuses(R7.QC_RELEASE_UNKNOWN):
        case.receive(uid(), 1)
    known = doubles.releases[rel]
    for wrong in (
        ports.QcRelease(rel, known.disposition_id, uid(), known.work_batch_id),
        ports.QcRelease(rel, known.disposition_id, known.qc_submission_id, uid()),
        ports.QcRelease(rel, uid(), known.qc_submission_id, known.work_batch_id),
    ):
        doubles.releases[rel] = wrong
        with refuses(R7.QC_RELEASE_UNKNOWN):
            case.receive(rel, 1)
    with ports.connected(ports.Ports()), refuses(R7.INTERFACE_NOT_CONNECTED):
        case.receive(rel, 1)
    assert counts() == before


def test_a_receipt_goes_back_and_its_id_is_used_up(case: Case) -> None:
    rel = case.release(2)
    first = case.receive(rel, 2)
    y = uid()
    out = case.unreceive(first.receipt_id, reversal_id=y, idempotency_key="k")
    assert api_receivable(case) == 2 and out.transaction_id != first.transaction_id
    before = counts()
    assert case.unreceive(first.receipt_id, reversal_id=y, idempotency_key="k") == out
    assert case.unreceive(first.receipt_id, reversal_id=y) == out
    with refuses(R7.RECEIPT_CONTENT_DIFFERS):
        case.unreceive(first.receipt_id, reversal_id=y, reason="something else")
    with refuses(R7.RECEIPT_REVERSED):
        case.unreceive(first.receipt_id)
    with refuses(R7.RECEIPT_REVERSED):
        case.receive(rel, 2, receipt_id=first.receipt_id)
    assert counts() == before
    assert len(events("production.fg_receipt.reversed")) == 1


# ------------------------------------------------------------------------------------------- returned goods
def test_goods_blocked_in_the_store_get_a_batch_of_their_own(case: Case) -> None:
    case.receive(case.release(3), 3)
    source = uid()
    out = case.back("STORE_BLOCKED", "REWORK", 2, 1, source_id=source, idempotency_key="k")
    new = m.WorkBatch.objects.get(pk=out.work_batch_id)
    assert (new.batch_kind, new.status, new.planned_qty, new.opening_key) == (
        "RETURNED_GOODS",
        "REWORK",
        1,
        "k",
    )
    assert events("production.returned_goods.opened") == [
        {
            "work_batch_id": str(new.pk),
            "source_work_batch_id": str(case.batch.pk),
            "source_kind": "STORE_BLOCKED",
            "source_id": str(source),
            "rework_order_id": str(out.rework_order_id),
        }
    ]
    before = counts()
    assert case.back("STORE_BLOCKED", "REWORK", 2, 1, source_id=source, idempotency_key="k") == out
    with refuses(R7.IDEMPOTENCY_PAYLOAD_MISMATCH):
        case.back("STORE_BLOCKED", "REWORK", 2, 2, source_id=source, idempotency_key="k")
    with refuses(R7.RETURN_EXCEEDS_RETURNED_QTY):  # the first call fixed 2
        case.back("STORE_BLOCKED", "REWORK", 3, 1, source_id=source)
    with refuses(R7.RETURN_EXCEEDS_RETURNED_QTY):
        case.back("STORE_BLOCKED", "REWORK", 2, 2, source_id=source)
    with refuses(R7.INVALID):
        case.back("STORE_BLOCKED", "REWORK", 2, 1, serial_id=uid())
    with refuses(R7.INVALID):
        case.back("ORDER", "REWORK", 2, 1, caller=case.qa)
    with refuses(R7.INVALID):
        case.back("STORE_BLOCKED", "RELEASED", 2, 1)
    assert counts() == before


@pytest.mark.parametrize("first", ["STORE_BLOCKED", "RECEIPT_REVERSED"])
def test_one_decision_has_one_limit_whatever_the_goods_are_called(case: Case, first: str) -> None:
    """REV-1215: blocked in the store and a reversed receipt, handed over under the same decision."""
    release = case.release(4)
    case.receive(release, 2)
    wrong = uid()
    case.receive(release, 2, receipt_id=wrong)
    case.unreceive(wrong)
    source = case.quality_decided(uid(), ("REWORK", 2))
    extra = {"STORE_BLOCKED": {}, "RECEIPT_REVERSED": {"source_receipt_id": wrong}}
    second = next(k for k in extra if k != first)
    case.back(first, "REWORK", 2, 1, source_id=source, **extra[first])
    before = counts()
    with refuses(R7.RETURN_EXCEEDS_RETURNED_QTY):
        case.back(second, "REWORK", 2, 2, source_id=source, **extra[second])
    assert counts() == before
    case.back(second, "REWORK", 2, 1, source_id=source, **extra[second])  # both kinds, two in all
    for kind in extra:
        with refuses(R7.RETURN_EXCEEDS_RETURNED_QTY):
            case.back(kind, "REWORK", 2, 1, source_id=source, **extra[kind])


def test_scrap_of_returned_goods_needs_a_confirmation(case: Case) -> None:
    case.receive(case.release(2), 2)
    for flag in ({}, {"scrap_confirmed": False}, {"scrap_confirmed": "yes"}):
        with refuses(R7.SCRAP_NOT_CONFIRMED):
            case.back("STORE_BLOCKED", "SCRAP", 1, 1, **flag)
    out = case.back("STORE_BLOCKED", "SCRAP", 1, 1, scrap_confirmed=True)
    assert out.rework_order_id is None
    assert m.WorkBatch.objects.get(pk=out.work_batch_id).status == "SCRAPPED"


def test_one_source_id_over_two_orders_has_one_limit(case: Case, doubles: Doubles) -> None:
    other = Case(doubles)
    for c in (case, other):
        c.receive(c.release(3), 3)
    source = case.quality_decided(uid(), ("REWORK", 2))
    other.quality_decided(source, ("REWORK", 1))
    case.back("STORE_BLOCKED", "REWORK", 3, 2, source_id=source)
    with refuses(R7.RETURN_EXCEEDS_RETURNED_QTY):
        other.back("STORE_BLOCKED", "REWORK", 3, 2, source_id=source)
    with refuses(R7.RETURN_EXCEEDS_RETURNED_QTY):
        other.back("STORE_BLOCKED", "REWORK", 4, 1, source_id=source)
    other.back("STORE_BLOCKED", "REWORK", 3, 1, source_id=source)


def test_a_customer_return_is_read_from_finished_goods(case: Case, doubles: Doubles) -> None:
    case.receive(case.release(2), 2)
    source = uid()
    with refuses(R7.INVALID):  # not known there
        case.back("CUSTOMER_RETURN", "REWORK", 1, 1, source_id=source)
    doubles.returns[source] = ports.CustomerReturn(source, case.f.order.serial_id, 2)
    with refuses(R7.RETURN_EXCEEDS_RETURNED_QTY):
        case.back("CUSTOMER_RETURN", "REWORK", 1, 1, source_id=source)
    with ports.connected(ports.Ports()), refuses(R7.INTERFACE_NOT_CONNECTED):
        case.back("CUSTOMER_RETURN", "REWORK", 2, 1, source_id=source)
    assert case.back("CUSTOMER_RETURN", "REWORK", 2, 1, source_id=source).rework_order_id


def test_a_wrong_receipt_is_settled_and_the_rest_received_again(case: Case) -> None:
    """The example of discovery section 15, smaller."""
    rel = case.release(4)
    wrong = case.receive(rel, 4)
    with refuses(R7.STATE_NOT_ALLOWED):  # still in force
        case.back("RECEIPT_REVERSED", "REWORK", 4, 1, source_receipt_id=wrong.receipt_id)
    case.unreceive(wrong.receipt_id)
    with refuses(R7.REQUIRED):
        case.back("RECEIPT_REVERSED", "REWORK", 4, 1)
    case.back("RECEIPT_REVERSED", "REWORK", 4, 1, source_receipt_id=wrong.receipt_id)
    assert api_receivable(case) == 3
    case.receive(rel, 3)
    with refuses(R7.GOODS_ALREADY_RECEIVED):
        case.back("RECEIPT_REVERSED", "REWORK", 4, 1, source_receipt_id=wrong.receipt_id)
    with refuses(R7.RECEIPT_EXCEEDS_RELEASED):
        case.receive(rel, 1)


# ------------------------------------------------------------------------------------------- access
def writes(case: Case, caller: Caller) -> list[Callable[[], Any]]:
    rel = case.release(1)
    d, r = case.doubles.releases[rel].disposition_id, case.receive(rel, 1).receipt_id
    return [
        lambda: case.decide(released(1), caller=caller),
        lambda: case.undo(d, caller=caller),
        lambda: case.receive(rel, 1, caller=caller),
        lambda: case.unreceive(r, caller=caller),
        lambda: case.back("STORE_BLOCKED", "REWORK", 1, 1, caller=caller),
        lambda: reads.batch_status(caller, case.batch.pk),
        lambda: reads.receivable_quantity(caller, case.batch.pk),
    ]


def test_who_may_not_see_the_batch_gets_nothing(case: Case) -> None:
    before = None
    for call in writes(case, with_role("operator_terminal")[1]):
        before = before or counts()
        with pytest.raises(AccessDenied):
            call()
    assert counts() == before


def test_the_batch_of_another_line_does_not_exist(case: Case) -> None:
    scope: dict[str, Any] = {"scope_kind": "ORG_UNIT", "scope_unit": new_line().org_unit}
    who, other = with_role("qa_inspector", **scope)  # every right, but for another line only
    give_role(who, "warehouse_officer", **scope)
    calls = writes(case, other)
    before = counts()
    for call in calls:
        with pytest.raises(NotFound):
            call()
    assert counts() == before
    assert reads.batch_status(supervisor(case.f.line), case.batch.pk).status == "WORK_IN_PROGRESS"


def test_unknown_records_look_like_hidden_ones(case: Case) -> None:
    for call in (
        lambda: case.decide(released(1), qc_submission_id=uid()),
        lambda: case.undo(uid()),
        lambda: case.receive(uid(), 1, work_batch_id=uid()),
        lambda: case.unreceive(uid()),
        lambda: case.back("STORE_BLOCKED", "REWORK", 1, 1, source_work_batch_id=uid()),
        lambda: reads.batch_status(case.qa, uid()),
    ):
        with pytest.raises(NotFound):
            call()


@pytest.mark.django_db(transaction=True)
def test_outside_a_transaction_the_call_is_a_defect(audit_cleanup: None) -> None:
    from platform_core.devtools.engine_fixtures import ensure_catalogue

    ensure_catalogue()
    caller = qa()
    calls: list[tuple[Any, tuple[str, ...]]] = [
        (api.apply_quality_disposition, ("qc_submission_id", "disposition_id", "lines", "idempotency_key")),
        (api.reverse_quality_disposition, ("disposition_id", "reversal_id", "reason", "idempotency_key")),
        (api.reverse_fg_receipt, ("receipt_id", "reversal_id", "reason", "idempotency_key")),
    ]
    for call, named in calls:
        with pytest.raises(EngineContractError):
            call(caller, **dict.fromkeys(named))


def test_a_failure_of_the_caller_takes_the_booking_along(case: Case) -> None:
    rel = case.release(1)
    before = counts()
    with pytest.raises(RuntimeError), transaction.atomic():
        case.receive(rel, 1)
        raise RuntimeError("PHASE_09 failed")
    assert counts() == before and api_receivable(case) == 1


# ------------------------------------------------------------------------------------------- reads
def test_the_reads_give_the_figures_of_the_engine(case: Case) -> None:
    case.decide(lines(("RELEASED", "UNDECIDED", 1), ("HOLD", "UNDECIDED", 1), ("REWORK", "UNDECIDED", 1)))
    case.f.do(lambda b: b.station_rework(0, case.f.ops["cut"].pk, 1, key=key()), reason="REWORK")
    case.f.make("cut")
    book, b = case.f.book, case.f.book.batches[0]
    got = reads.batch_status(case.qa, case.batch.pk)
    assert (got.attainable_qty, got.finished_qty, got.receivable_qty) == (
        b.attainable,
        b.finished,
        book.receivable(0),
    )
    rows = {case.f.names[r.opc_operation_id]: r for r in reads.open_wip(case.qa)}
    for name, op in case.f.ops.items():
        if name == "setup":
            assert name not in rows
            continue
        o = op.pk
        wanted = (
            b.input_limit(o) - b.intake(o),
            *(b.stock[(o, x)] for x in ("REWORK", "QC_UNDECIDED", "QC_HELD")),
        )
        r = rows.get(name)
        mine = (0,) * 4 if r is None else (r.ready_qty, r.rework_open_qty, r.qc_undecided_qty, r.qc_held_qty)
        assert mine == wanted, name


def test_open_wip_shows_the_own_line_only(case: Case, doubles: Doubles) -> None:
    other = Case(doubles, 2)
    mine = supervisor(case.f.line)
    assert {r.work_batch_id for r in reads.open_wip(case.qa)} == {case.batch.pk, other.batch.pk}
    assert {r.work_batch_id for r in reads.open_wip(mine)} == {case.batch.pk}
    assert reads.open_wip(mine, line_id=case.f.line.pk) == reads.open_wip(mine)
    assert reads.open_wip(mine, serial_id=other.f.order.serial_id) == []
    assert reads.open_wip(case.qa, station_id=uid()) == []
    with pytest.raises(NotFound):
        reads.open_wip(mine, line_id=other.f.line.pk)
    with pytest.raises(AccessDenied):
        reads.open_wip(with_role("operator_terminal")[1])


def test_open_downtimes_have_no_personal_field(case: Case) -> None:
    stop, other = (
        m.ProductionDowntime.objects.create(
            line=ln, reason_code=f7.reason("LINE_STOP"), started_at=f7.T0, recorded_by_id=case.qa.user_id
        )
        for ln in (case.f.line, new_line())
    )
    pm = with_role("production_manager")[1]
    assert {r.production_downtime_id for r in reads.open_downtimes(pm)} == {stop.pk, other.pk}
    (row,) = reads.open_downtimes(supervisor(case.f.line))
    assert row.production_downtime_id == stop.pk
    assert set(vars(row)) == {
        "production_downtime_id",
        "line_id",
        "station_id",
        "reason_code_id",
        "machine_downtime_id",
        "started_at",
    }
    with pytest.raises(NotFound):
        reads.open_downtimes(supervisor(case.f.line), line_id=other.line_id)
    with pytest.raises(AccessDenied):
        reads.open_downtimes(case.qa)


# ------------------------------------------------------------------------------------------- engine
def answer(call: Callable[[], Any]) -> str:
    try:
        with transaction.atomic():
            call()
    except AleekhanError as exc:
        return reason_of(exc)
    return "done"


@pytest.mark.parametrize("seed", range(6))
def test_the_services_answer_as_the_engine_does(seed: int, doubles: Doubles) -> None:
    """The same random calls to the services and to an engine of its own: the same answers and figures."""
    r = rng(40_000 + seed)
    c = Case(doubles, 5, 6)
    book, pack = c.f.book, c.f.ops["pack"].pk
    decisions: list[uuid.UUID] = []
    releases: dict[uuid.UUID, uuid.UUID] = {}
    receipts: list[uuid.UUID] = []
    seen: Counter[str] = Counter()
    actions = ["decide", "decide", "undo", "pack", "receive", "receive", "unreceive", "back", "settle"]
    for _ in range(60):
        what, n, new = r.choice(actions), r.randint(1, 3), uid()
        needs = {"undo": decisions, "receive": releases, "unreceive": receipts, "back": receipts}
        if not needs.get("back" if what == "settle" else what, [1]):
            continue
        service: Callable[[], Any]
        engine: Callable[[], Any]
        if what == "decide":
            d = r.choice(decisions) if decisions and r.random() < 0.3 else new
            part = (r.choice(list(Outcome)), r.choice([Source.UNDECIDED] * 3 + [Source.HELD]), n)
            service = partial(c.decide, lines((str(part[0]), str(part[1]), n)), disposition_id=d)
            engine = partial(book.apply_disposition, 0, d, [Line(*part)])
        elif what == "undo":
            d = r.choice(decisions)
            service = partial(c.undo, d, reversal_id=new)
            engine = partial(book.reverse_disposition, d, new, "synthetic")
        elif what == "pack":
            service = partial(c.f.make, "pack", qty=n)
            engine = partial(book.output, 0, pack, n, key=key())
        elif what == "receive":
            rel = r.choice(list(releases))
            x = r.choice(receipts) if receipts and r.random() < 0.2 else new
            service = partial(c.receive, rel, n, receipt_id=x)
            engine = partial(book.receive, x, 0, 0, releases[rel], rel, n)
        elif what == "unreceive":
            x = r.choice(receipts)
            service = partial(c.unreceive, x, reversal_id=new)
            engine = partial(book.reverse_receipt, x, new, "synthetic")
        else:
            old = r.choice(receipts) if what == "settle" else None
            kind = SourceKind.STORE_BLOCKED if old is None else SourceKind.RECEIPT_REVERSED
            out = r.choice([Outcome.REWORK, Outcome.SCRAP])
            service = partial(
                c.back, str(kind), str(out), n, n, source_id=new, source_receipt_id=old, scrap_confirmed=True
            )
            engine = partial(
                book.open_returned_goods,
                *(kind, new, 0, out),
                returned_qty=n,
                qty=n,
                key=key(),
                source_receipt=old,
            )
        got, wanted = answer(service), answer(engine)
        assert got == wanted, what
        seen[what if got == "done" else got] += 1
        if got == "done" and what == "decide" and d not in decisions:
            decisions.append(d)
            if part[0] == Outcome.RELEASED:
                releases[new] = d
                doubles.releases[new] = ports.QcRelease(new, d, c.sub.pk, c.batch.pk)
        if got == "done" and what == "receive" and x not in receipts:
            receipts.append(x)
        assert figures(c.f.book) == figures(book), what
    settle()
    assert seen["decide"] and len(seen) > 4, seen
