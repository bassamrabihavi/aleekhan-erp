"""07.2: the guards under the services, tried with direct writes (synthetic data)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import timedelta
from decimal import Decimal
from itertools import count
from typing import Any

import pytest
from django.db import DatabaseError, connection, transaction
from django.db.models import F
from django.db.models.functions import Now

from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.phase01_factories import user
from platform_core.engine.context import db_now
from platform_core.engine.errors import AleekhanError
from platform_core.maintenance.models import Downtime
from platform_core.planning.calendar_windows import local_day
from platform_core.production import models as m
from platform_core.production.book import Line, OrderBook, Outcome, Source, SourceKind
from platform_core.production.policy import RECOMMENDED
from platform_core.production.route import (
    Decision,
    NodeFacts,
    OpFacts,
    RouteFacts,
    build_route,
    check_release,
)

from .phase07_floor import as_owner, days_ago
from .phase07_mirror import Mirror, check_now
from .phase07_reversal import taken_back

pytestmark = pytest.mark.django_db

ROOT = NodeFacts("root", None, Decimal(1))
# cut > (paint | stamp) > close > gate > pack, all on the whole product; polish may be left out
LINE = RouteFacts(
    (
        OpFacts("setup", "SETUP"),
        OpFacts("cut", node="root"),
        OpFacts("paint", node="root"),
        OpFacts("stamp", node="root"),
        OpFacts("close", node="root"),
        OpFacts("polish", node="root", optional=True),
        OpFacts("gate", "QC", node="root", gate=True),
        OpFacts("pack", node="root"),
    ),
    (
        ("setup", "cut"),
        ("cut", "paint"),
        ("cut", "stamp"),
        ("paint", "close"),
        ("stamp", "close"),
        ("close", "polish"),
        ("polish", "gate"),
        ("gate", "pack"),
    ),
    (ROOT,),
)


SHOPS = count(1)


class Shop:
    """An engine book and its rows, side by side."""

    def __init__(self, quantity: int = 6, *batches: int) -> None:
        self.book = OrderBook(quantity, RECOMMENDED, check_release(LINE, uom="PIECE").pairs)
        for n in batches or (quantity,):
            self.book.create_batch(n, LINE)
        self.m = Mirror(self.book, LINE)
        self.n = 1000 * next(SHOPS)  # names and therefore ids differ between two shops
        self.save()

    def save(self) -> None:
        self.m.attempt(self.book)
        self.m.compare(self.book)

    def key(self) -> int:
        self.n += 1
        return self.n

    def make(self, *ops: str, qty: int = 1, batch: int = 0) -> None:
        for o in ops:
            self.book.output(batch, o, qty, key=self.key())
            self.save()

    def release(self, qty: int = 1, batch: int = 0) -> Any:
        """Through every operation and the gate; returns the disposition."""
        self.make("cut", "paint", "stamp", "close", "polish", qty=qty, batch=batch)
        sub = self.book.submit(batch, "gate", qty, key=self.key())
        self.save()
        d = self.book.apply_disposition(
            sub, f"d{self.key()}", [Line(Outcome.RELEASED, Source.UNDECIDED, qty)]
        )
        self.save()
        return d

    def receive(self, qty: int = 1, batch: int = 0) -> str:
        d = self.release(qty, batch)
        self.make("pack", qty=qty, batch=batch)
        name = f"r{self.key()}"
        self.book.receive(name, batch, d.submission, d.id, "syn-release", qty)
        self.save()
        return name

    @property
    def order(self) -> m.WorkOrder:
        return self.m.order

    def row(self, op: str, batch: int = 0) -> m.BatchOperation:
        return self.m.rows[batch][op]

    def entry(self, kind: str, op: str, qty: int, frm: str | None, to: str | None, **over: Any) -> Any:
        batch = over.pop("batch", 0)
        data: dict[str, Any] = {
            "transaction": over.pop("transaction", None) or f7.posting(self.order),
            "work_batch": self.m.batches[batch],
            "batch_operation": self.row(op, batch),
            "kind": kind,
            "pass_kind": "FIRST",
            "qty": qty,
            "uom_id": "PIECE",
            "from_bucket": frm,
            "to_bucket": to,
            "occurred_at": f7.T0,
            "recorded_by": user(),
            "reason_code": self.m.reasons.get(kind),
        }
        data.update(over)
        return m.QuantityLedgerEntry.objects.create(**data)


def refused(match: str, act: Callable[[], Any]) -> None:
    """The write, or the end of its transaction, is refused with this rule or reason."""
    with pytest.raises(DatabaseError, match=match), transaction.atomic():
        act()
        check_now()


def change(row: Any, **values: Any) -> Callable[[], Any]:
    return lambda: type(row).objects.filter(pk=row.pk).update(**values)


def erase(row: Any) -> Callable[[], Any]:
    def act() -> None:  # not the ORM, which would stop at the protected foreign keys
        with connection.cursor() as cur:
            cur.execute(f"DELETE FROM {type(row)._meta.db_table} WHERE id = %s", [row.pk])  # noqa: S608

    return act


# ---------------------------------------------------------------------------------------------- order
def test_a_released_order_keeps_its_pins_and_needs_the_released_package() -> None:
    order, pkg, ser = f7.draft_order()
    refused("PACKAGE_NOT_RELEASED|released_pins", change(order, status="RELEASED"))
    other = f7.draft_order()[1]
    by = {"released_by": user(), "released_at": Now(), "status": "RELEASED"}
    pins = {"bom_revision": other.released_bom_revision, "opc_revision": other.released_opc_revision}
    refused("PACKAGE_NOT_RELEASED", change(order, technical_package=other, **pins, **by))
    refused("PACKAGE_NOT_RELEASED", change(order, technical_package=pkg, **pins, **by))
    refused("order_released", lambda: f7.posting(order))
    change(order, quantity=4)()  # a draft may change
    f7.release(order, pkg)
    for values in (
        {"quantity": 5},
        {"opc_revision": other.released_opc_revision},
        {"bom_revision": other.released_bom_revision},
        {"technical_package": other},
        {"serial": f7.draft_order()[2]},
        {"order_no": "SYN-other"},
    ):
        refused("frozen", change(order, **values))
    refused("lifecycle", change(order, status="CLOSED", closed_by=user(), closed_at=Now()))
    late = {"cancelled_by": user(), "cancelled_at": Now(), "cancel_reason": "synthetic"}
    refused("lifecycle", change(order, status="CANCELLED", **late))  # DEC-123 is open
    refused("mutation|append|delete", erase(order))
    refused("one_live", lambda: f7.draft_order(serial=ser))


def test_a_closed_order_takes_no_quantity_until_a_receipt_is_reversed() -> None:
    s = Shop(2)
    receipt = s.receive(2)
    s.save()
    from platform_core.production import status

    status.close_order(s.book, status.OrderState.COMPLETED, open_material_returns=False)
    s.save()
    refused("WORK_ORDER_CLOSED", lambda: s.entry("OUTPUT", "cut", 1, None, "GOOD"))
    refused("WORK_ORDER_CLOSED", lambda: f7.batch(s.order, 1, s.book.batches[0].route, s.m.ops))
    refused("WORK_ORDER_CLOSED", change(s.m.batches[0], route_frozen=False))
    refused("WORK_ORDER_CLOSED", change(s.order, status="COMPLETED"))
    # returned goods are no quantity of the order
    s.book.open_returned_goods(
        SourceKind.CUSTOMER_RETURN, "x", 0, Outcome.REWORK, returned_qty=1, qty=1, key="r"
    )
    s.save()
    with pytest.raises(AleekhanError):
        s.book.reverse_receipt(receipt, "rev", "synthetic")
    row = m.FgReceiptMirror.objects.get()
    undo = {
        "reversal_id": uuid.uuid4(),
        "reversal_reason": "synthetic",
        "reversal_transaction": f7.posting(s.order),
        "reversed_at": Now(),
    }
    refused("SENT_BACK|SETTLED", lambda: taken_back(change(row, **undo)))


def test_an_order_closes_only_when_settled() -> None:
    s = Shop(2)
    s.receive(1)
    s.book.scrap(0, "cut", 1, key="s", passed=[])
    s.save()  # one received, one scrapped: complete and short
    end = {"status": "CLOSED", "closed_by": user(), "closed_at": Now()}
    refused("short_reason", change(s.order, **end))
    q = s.book.request_replacement([s.book.entries[-1].id], 1, requested_by="syn-a", key="q")
    s.save()
    change(s.order, status="COMPLETED")()  # a service that forgot the open request
    refused("SETTLED", change(s.order, close_reason="synthetic", **end))
    s.book.decide_replacement(q, False, decided_by="syn-b")
    s.m.state = type(s.m.state)("COMPLETED")
    s.save()
    with transaction.atomic():
        change(s.order, close_reason="synthetic", **end)()
        check_now()


# --------------------------------------------------------------------------------------- posting, ledger
def test_history_is_append_only() -> None:
    s = Shop(4)
    s.receive(1)
    s.make("cut")
    s.book.scrap(0, "paint", 1, key="x", passed=[])
    s.save()
    rows = [
        m.ProductionPosting.objects.first(),
        m.QuantityLedgerEntry.objects.first(),
        m.LedgerWithdrawal.objects.first(),
        m.QcSubmission.objects.first(),
        m.QcDispositionEntry.objects.first(),
    ]
    for row in rows:
        assert row is not None
        refused("append|mutation|immutable|not allowed", change(row, id=uuid.uuid4()))
        refused("append|mutation|immutable|not allowed", erase(row))
    receipt = m.FgReceiptMirror.objects.get()
    refused("append_only", change(receipt, qty=2))
    refused("append_only", erase(receipt))


def test_a_posting_key_counts_once_and_only_in_its_transaction() -> None:
    s = Shop()
    p = f7.posting(s.order, posting_key="same")
    refused("uq_production_posting_key", lambda: f7.posting(s.order, posting_key="same"))
    with connection.cursor() as cur:  # as if it had been written by an earlier transaction
        cur.execute("SET session_replication_role = replica")
        m.ProductionPosting.objects.filter(pk=p.pk).update(xact_id=1)
        cur.execute("SET session_replication_role = DEFAULT")
    refused("same_transaction", lambda: s.entry("OUTPUT", "cut", 1, None, "GOOD", transaction=p))
    other = Shop()
    refused(
        "same_order", lambda: s.entry("OUTPUT", "cut", 1, None, "GOOD", transaction=f7.posting(other.order))
    )


def test_quantity_rules_hold_for_direct_writes() -> None:
    s = Shop(2)
    s.make("cut", qty=2)
    s.save()
    refused("ceiling", lambda: s.entry("OUTPUT", "cut", 1, None, "GOOD"))
    refused("ledger_edge", lambda: s.entry("OUTPUT", "close", 1, None, "GOOD"))
    refused("nonneg", lambda: s.entry("SCRAP", "paint", 1, "GOOD", "SCRAP"))
    refused("qty_pos", lambda: s.entry("OUTPUT", "paint", 0, None, "GOOD"))
    refused("ledger_move", lambda: s.entry("OUTPUT", "paint", 1, None, None))
    refused("ledger_gate", lambda: s.entry("OUTPUT", "gate", 1, None, "GOOD"))
    refused("ledger_counted", lambda: s.entry("OUTPUT", "setup", 1, None, "GOOD"))
    refused("UNIT_POSITION_UNCLEAR", lambda: s.entry("SCRAP", "paint", 1, None, "SCRAP"))
    refused("ledger_reason", lambda: s.entry("SCRAP", "close", 1, None, "SCRAP", reason_code=None))
    wrong = f7.reason("PAUSE")
    refused("reason_kind", lambda: s.entry("SCRAP", "cut", 1, "GOOD", "SCRAP", reason_code=wrong))
    new = f7.reason("SCRAP", "PROPOSED")
    refused("reason_kind", lambda: s.entry("SCRAP", "cut", 1, "GOOD", "SCRAP", reason_code=new))
    refused("batch_kind", lambda: s.entry("RETURN_IN", "gate", 1, None, "SCRAP"))
    refused("ledger_link", lambda: s.entry("SPLIT_OUT", "cut", 1, "GOOD", None))
    alien = Shop()
    refused(
        "fk_production_quantity_ledger",
        lambda: s.entry("OUTPUT", "paint", 1, None, "GOOD", batch_operation=alien.row("paint")),
    )


def test_scrap_on_a_branch_withdraws_the_unit_on_the_other() -> None:
    s = Shop(3)
    s.make("cut", qty=3)
    s.save()
    edges = {
        (e.predecessor_id, e.successor_id): e
        for e in m.BatchRouteEdge.objects.filter(work_batch=s.m.batches[0])
    }
    other = edges[(s.row("cut").pk, s.row("stamp").pk)]
    own = edges[(s.row("cut").pk, s.row("paint").pk)]

    def scrap(*where: m.BatchRouteEdge) -> Callable[[], Any]:
        def act() -> None:
            e = s.entry("SCRAP", "paint", 1, None, "SCRAP")
            for w in where:
                assert w.section_branch is not None
                m.LedgerWithdrawal.objects.create(
                    ledger_entry=e, route_edge=w, section_branch=w.section_branch
                )

        return act

    refused("UNIT_POSITION_UNCLEAR", scrap(own))
    refused("UNIT_POSITION_UNCLEAR", scrap())
    refused("uq_production_quantity_ledger_withdrawal", scrap(other, other))
    with transaction.atomic():
        scrap(other)()
        check_now()
    other.refresh_from_db()
    assert other.withdrawn_qty == 1


def test_derived_figures_cannot_be_written() -> None:
    s = Shop()
    s.make("cut")
    s.book.station_rework(0, "cut", 1, key="w")
    s.save()
    balance = m.WipBalance.objects.first()
    assert balance is not None
    refused("derived", change(balance, qty=9))
    refused(
        "derived",
        lambda: m.WipBalance.objects.create(batch_operation=s.row("pack"), bucket="GOOD", qty=1),
    )
    edge = m.BatchRouteEdge.objects.filter(section_fork__isnull=False).first()
    refused("derived", change(edge, withdrawn_qty=1))
    refused("derived", change(s.row("cut"), replaced_qty=1))
    refused("derived", change(s.m.reworks[0], returned_qty=1, state="DONE"))
    refused("derived", change(s.m.reworks[0], state="CANCELLED"))


def test_an_entry_is_reversed_once_and_only_as_its_mirror() -> None:
    s = Shop()
    s.make("cut", qty=2)
    s.save()
    e = s.m.entries[-1]
    refused("mirror", lambda: s.entry("REVERSAL", "cut", 1, "GOOD", None, reverses_entry=e))
    refused("mirror", lambda: s.entry("REVERSAL", "cut", 2, "GOOD", None))
    s.book.reverse_entry(s.book.entries[-1].id, key="u")
    s.save()
    s.make("cut", qty=2)
    s.save()
    refused("reverses_once", lambda: s.entry("REVERSAL", "cut", 2, "GOOD", None, reverses_entry=e))
    back = s.m.entries[1]
    refused(
        "ledger_move|NOT_REVERSIBLE",
        lambda: s.entry("REVERSAL", "cut", 2, None, "GOOD", reverses_entry=back),
    )


# ------------------------------------------------------------------------------------- quality and rework
def test_decisions_stay_whole_and_are_taken_back_once() -> None:
    s = Shop()
    s.make("cut", "paint", "stamp", "close", "polish", qty=4)
    sub = s.book.submit(0, "gate", 4, key="s")
    d = s.book.apply_disposition(
        sub, "d", [Line(Outcome.HOLD, Source.UNDECIDED, 2), Line(Outcome.REWORK, Source.UNDECIDED, 1)]
    )
    s.save()
    row = s.m.submissions[0]

    def decide(outcome: str, kind: str, source: str, to: str, n: int, **line: Any) -> Callable[[], Any]:
        def act() -> None:
            e = s.entry(kind, "gate", n, f"QC_{source}", to, qc_submission=row)
            data = {"disposition_id": uuid.uuid4(), "line_no": 1, "outcome": outcome, "source": source}
            m.QcDispositionEntry.objects.create(
                **{**data, "qty": n, "qc_submission": row, "ledger_entry": e, **line}
            )

        return act

    refused("nonneg|entry_left", decide("RELEASED", "QC_RELEASE", "UNDECIDED", "QC_RELEASED", 2))
    refused("entry_ledger", decide("SCRAP", "QC_RELEASE", "UNDECIDED", "QC_RELEASED", 1))
    refused("entry_ledger", decide("RELEASED", "QC_RELEASE", "UNDECIDED", "QC_RELEASED", 1, qty=2))
    refused(
        "ledger_disposition",
        lambda: s.entry("QC_RELEASE", "gate", 1, "QC_UNDECIDED", "QC_RELEASED", qc_submission=row),
    )
    first = m.QcDispositionEntry.objects.get(line_no=1)
    refused(
        "NOT_REVERSIBLE",
        lambda: s.entry(
            "REVERSAL",
            "gate",
            2,
            "QC_HELD",
            "QC_UNDECIDED",
            qc_submission=row,
            reverses_entry_id=first.ledger_entry_id,
        ),
    )

    def take_back(**over: Any) -> Callable[[], Any]:
        data = {"reversal_id": uuid.uuid4(), "disposition_id": first.disposition_id, "qc_submission": row}
        return lambda: m.QcDispositionReversal.objects.create(
            **{**data, "reason": "synthetic", "transaction": f7.posting(s.order), **over}
        )

    refused("reversal_whole", take_back())
    refused("reversal_reason", take_back(reason=" "))
    refused("reversal_known", take_back(disposition_id=uuid.uuid4()))
    s.book.reverse_disposition(d.id, "back", "synthetic")
    s.save()
    refused("reversed_once|units", take_back())
    s.m.reworks[0].refresh_from_db()
    assert s.m.reworks[0].state == "CANCELLED"


def test_submissions_and_rework_orders_need_their_entry() -> None:
    s = Shop()
    s.make("cut", "paint", "stamp", "close", "polish", qty=2)
    s.book.submit(0, "gate", 1, key="s")
    s.save()
    base = {
        "work_batch": s.m.batches[0],
        "batch_operation": s.row("gate"),
        "is_final_gate": True,
        "submission_no": 2,
        "submitted_qty": 1,
        "uom_id": "PIECE",
        "origin": "FIRST",
    }

    def submit(**over: Any) -> Callable[[], Any]:
        return lambda: m.QcSubmission.objects.create(**{**base, "transaction": f7.posting(s.order), **over})

    refused("submission_opened", submit())
    refused("next_no", submit(submission_no=3))
    refused("submission_parent", submit(origin="REWORK"))
    refused("operation_gate_same", submit(is_final_gate=False))
    refused("submission_gate", submit(batch_operation=s.row("cut"), is_final_gate=False))
    came_back = {"source_kind": "CUSTOMER_RETURN", "source_id": uuid.uuid4()}
    refused("submission_parent", submit(**came_back))
    refused("batch_source", submit(origin="REWORK", **came_back))
    refused(
        "rework_order_opened",
        lambda: m.ReworkOrder.objects.create(batch_operation=s.row("cut"), origin="STATION", qty=1),
    )


# ----------------------------------------------------------------------------------------- replacement
def test_replacement_is_decided_by_another_person_for_free_scrap() -> None:
    s = Shop()
    s.make("cut", qty=3)
    s.book.scrap(0, "cut", 2, key="x", from_good=True)
    s.save()
    scrap = s.m.entries[-1]
    asker = user()

    def ask(qty: int, named: int, entry: Any = scrap, op: str = "cut") -> Callable[[], Any]:
        def act() -> m.ReplacementRequest:
            q = m.ReplacementRequest.objects.create(
                batch_operation=s.row(op), qty=qty, needs_material=False, requested_by=asker
            )
            m.ReplacementScrap.objects.create(replacement_request=q, ledger_entry=entry, qty=named)
            return q

        return act

    refused("scrap_left", ask(3, 3))
    refused("scrap_sum", ask(2, 1))
    refused("scrap_left", ask(1, 1, s.m.entries[-2]))
    refused("scrap_place", ask(1, 1, op="paint"))
    q = ask(1, 1)()
    yes = {"status": "APPROVED", "decided_at": Now()}
    refused("decided_by_other", change(q, decided_by=asker, **yes))
    refused("request_decided", change(q, **yes))
    change(q, decided_by=user(), **yes)()
    check_now()
    s.row("cut").refresh_from_db()
    assert (s.row("cut").replaced_qty, s.row("cut").replacement_qty) == (1, 1)
    refused(
        "SCRAP_USED_BY_REPLACEMENT",
        lambda: s.entry("REVERSAL", "cut", 2, "SCRAP", "GOOD", reverses_entry=scrap),
    )
    refused("frozen", change(q, qty=2))
    refused("open_only", ask_more(q, scrap))


def ask_more(q: Any, entry: Any) -> Callable[[], Any]:
    return lambda: m.ReplacementScrap.objects.create(replacement_request=q, ledger_entry=entry, qty=1)


# ------------------------------------------------------------------------------------ batches and route
def test_batches_stay_within_the_order_and_change_only_by_links() -> None:
    s = Shop(6, 3, 2)
    route = s.book.batches[0].route
    refused("P07-INV-04", lambda: f7.batch(s.order, 2, route, s.m.ops))
    refused("P07-INV-06", change(s.m.batches[0], planned_qty=2))
    refused("P07-INV-06", change(s.m.batches[0], planned_qty=4))
    refused("frozen", change(s.m.batches[0], initial_qty=2))
    refused("merged_into|merged_empty", change(s.m.batches[0], status="MERGED"))
    refused(
        "merge_link|P07-INV-06",
        change(s.m.batches[0], status="MERGED", planned_qty=0, merged_into=s.m.batches[1]),
    )
    other = Shop()
    refused("pins_same", lambda: f7.batch(s.order, 1, route, s.m.ops, serial_id=other.order.serial_id))

    def split(qty: int, **over: Any) -> Callable[[], Any]:
        def act() -> None:
            p = f7.posting(s.order)
            new, _ = f7.batch(s.order, over.get("initial", qty), route, s.m.ops)
            m.BatchLink.objects.create(
                kind="SPLIT",
                work_order=s.order,
                source_batch=s.m.batches[0],
                target_batch=new,
                qty=qty,
                transaction=p,
            )
            change(s.m.batches[0], planned_qty=F("planned_qty") - qty)()

        return act

    refused("link_split", split(1, initial=2))
    refused("not_empty", split(3))  # the whole batch
    s.make("cut", qty=3)
    s.save()
    refused("ceiling", split(1))  # its units went further: they would have to move too
    s.book.split(0, 1, {"cut"}, key="ok")
    s.save()
    s.book.merge(1, [2], key="m")
    s.save()
    refused("batch_live|terminal", change(s.m.batches[2], status="PLANNED"))
    refused(
        "batch_live",
        lambda: s.entry("OUTPUT", "cut", 1, None, "GOOD", batch=2, batch_operation=s.row("cut", 2)),
    )


def test_the_route_is_that_of_the_opc_and_frozen() -> None:
    s = Shop(4)
    batch = s.m.batches[0]
    cut, paint = s.row("cut"), s.row("paint")
    edge = m.BatchRouteEdge.objects.get(predecessor=cut, successor=paint)
    refused("frozen", change(cut, units_per_output=2))
    refused("frozen", change(cut, is_final_gate=True))
    refused("frozen", erase(edge))
    refused(
        "frozen", lambda: m.BatchRouteEdge.objects.create(work_batch=batch, predecessor=cut, successor=paint)
    )

    def rewrite(*acts: Callable[[], Any], freeze: bool = True) -> Callable[[], Any]:
        def act() -> None:
            change(batch, route_frozen=False)()
            for a in acts:
                a()
            if freeze:
                change(batch, route_frozen=True)()

        return act

    refused("route_frozen", rewrite(freeze=False))
    with transaction.atomic():
        rewrite()()
        check_now()
    pack, gate = s.row("pack"), s.row("gate")
    last = m.BatchRouteEdge.objects.get(successor=pack)
    refused("operation_route", rewrite(erase(edge)))
    refused("LAST_OPERATION", rewrite(erase(last)))
    extra = {"work_batch": batch, "predecessor": cut, "successor": gate}
    refused("only the direct ones", rewrite(lambda: m.BatchRouteEdge.objects.create(**extra)))
    refused("NOT_OPTIONAL", rewrite(change(s.row("close"), state="SKIPPED")))
    refused("SHARED_UNIT", rewrite(change(paint, section_branch=1), change(s.row("stamp"), section_branch=1)))
    refused("SHARED_UNIT", rewrite(change(paint, units_per_output=2)))
    more = [change(s.row(o), units_per_output=2) for o in ("cut", "stamp")]
    refused("SHARED_UNIT", rewrite(*more))
    s.make("cut")
    s.save()
    refused("unused", rewrite(change(cut, units_per_output=2)))


def test_separate_pieces_are_confirmed_with_the_release_by_who_releases() -> None:
    order, pkg, _ = f7.draft_order(4)
    ops = f7.opc_of(pkg, LINE)
    other = f4.operation(f7.draft_order(4)[1].released_opc_revision, "syn-other")
    boss, clerk = user(), user()
    first, second = sorted((ops["paint"], ops["stamp"]), key=lambda o: o.pk)

    def confirm(a: Any = first, b: Any = second, by: Any = boss) -> m.WorkOrderSeparatePair:
        return m.WorkOrderSeparatePair.objects.create(
            work_order=order, first_operation=a, second_operation=b, confirmed_by=by
        )

    def released(*pair: Any, by: Any = boss) -> Callable[[], Any]:
        def act() -> None:
            a, b = sorted(pair or (first, second), key=lambda o: o.pk)
            confirm(a, b, by)
            f7.release(order, pkg, boss)

        return act

    refused("pair_content", confirm)  # a confirmation without a release
    refused("pair_content", released(by=clerk))  # another person than the releasing one
    refused("pair_content", released(first, other))
    refused("pair_ordered", lambda: confirm(second, first))
    refused("pair_ordered", lambda: confirm(first, first))
    refused("uq_production_work_order_separate_pair", lambda: (confirm(), confirm()))
    with transaction.atomic():
        released()()
        check_now()
    row = m.WorkOrderSeparatePair.objects.get(work_order=order)
    assert (row.first_operation_id, row.second_operation_id) == (first.pk, second.pk)
    late = sorted((ops["cut"], ops["gate"]), key=lambda o: o.pk)
    refused("open_only", lambda: confirm(*late))  # pinned: nothing is added later
    refused("append", change(row, confirmed_by=clerk))
    refused("append", erase(row))


def test_pieces_may_come_together_at_a_gate() -> None:
    order, pkg, _ = f7.draft_order(4)
    ops = f7.opc_of(pkg, LINE)
    with transaction.atomic():
        f7.release(order, pkg, pairs=[(ops["gate"], ops["cut"])])
        check_now()


def test_a_route_decision_before_the_first_unit() -> None:
    s = Shop(4)
    for choice in (Decision.SKIP, Decision.EXECUTE, Decision.SKIP):
        s.book.decide_route(0, "polish", choice)
        s.m.rows[0] = f7.write_route(s.m.batches[0], s.book.batches[0].route, s.m.ops)
        check_now()
        s.row("polish").refresh_from_db()
        assert (s.row("polish").state == "SKIPPED") == (choice == Decision.SKIP)
        s.m.compare(s.book)
    s.book.decide_route(0, "polish", Decision.EXECUTE)
    s.m.rows[0] = f7.write_route(s.m.batches[0], s.book.batches[0].route, s.m.ops)
    s.make("cut", "paint", "stamp", "close", "polish")
    s.save()
    with pytest.raises(AleekhanError):
        s.book.decide_route(0, "polish", Decision.SKIP)
    skipped = build_route(LINE, {"polish": Decision.SKIP})
    refused("unused", lambda: f7.write_route(s.m.batches[0], skipped, s.m.ops))


def split_request(
    s: Shop, shares: dict[Any, int], ops: tuple[str, ...] = ("cut",), *, approve: bool = True
) -> m.LineSplitRequest:
    q = m.LineSplitRequest.objects.create(work_order=s.order, reason="synthetic", requested_by=user())
    for ln, qty in shares.items():
        m.LineSplitShare.objects.create(line_split_request=q, line=ln, qty=qty)
    for o in ops:
        m.LineSplitOperation.objects.create(line_split_request=q, opc_operation=s.m.ops[o])
    if approve:
        change(q, status="APPROVED", decided_by=user(), decided_at=Now())()
        check_now()
    return q


def move(s: Shop, batch: int, line: Any, op: str = "cut") -> Callable[[], Any]:
    return change(s.row(op, batch), line=line)


def test_a_second_line_needs_an_approved_split() -> None:
    s = Shop(4, 2, 2)
    one, two = s.m.line, f5.line()  # both batches stand on ``one``
    refused("P07-INV-07", move(s, 1, two))
    move(s, 1, None)()
    move(s, 1, one)()
    refused("request_content", lambda: split_request(s, {one: 2}, approve=False))
    q = split_request(s, {one: 2, two: 2}, approve=False)
    refused("P07-INV-07", move(s, 1, two))
    refused("decided_by_other", change(q, status="APPROVED", decided_by=q.requested_by, decided_at=Now()))
    change(q, status="APPROVED", decided_by=user(), decided_at=Now())()
    move(s, 1, two)()
    check_now()
    refused("P07-INV-07", move(s, 1, two, "close"))  # not named in the request
    refused("open_only", lambda: m.LineSplitShare.objects.create(line_split_request=q, line=f5.line(), qty=1))
    refused("terminal|not allowed", change(q, status="WITHDRAWN"))


def test_a_split_for_two_lines_lets_no_third_line_run() -> None:
    """REV-0961: the approval must hold every line that works, not only the new one."""
    s = Shop(6, 2, 2, 2)
    a, b, c = s.m.line, f5.line(), f5.line()
    split_request(s, {b: 2, c: 2})
    refused("P07-INV-07", move(s, 1, b))  # A is running and is not in the split
    refused("P07-INV-07", lambda: (move(s, 1, b)(), move(s, 2, c)()))
    with transaction.atomic():  # A leaves the operation: the approved pair works
        move(s, 0, None)()
        move(s, 1, b)()
        move(s, 2, c)()
        check_now()
    refused("P07-INV-07", move(s, 0, a))


def test_two_approvals_do_not_add_up_to_three_lines() -> None:
    s = Shop(6, 2, 2, 2)
    a, b, c = s.m.line, f5.line(), f5.line()
    split_request(s, {a: 4, b: 2})
    split_request(s, {b: 2, c: 2})
    move(s, 1, b)()
    check_now()
    refused("P07-INV-07", move(s, 2, c))


def test_a_line_takes_no_more_than_its_share() -> None:
    """REV-0962: shares within the order, batches within the share of their line."""
    s = Shop(6, 2, 2, 2)
    a, b = s.m.line, f5.line()
    refused("request_quantity", lambda: split_request(s, {a: 999, b: 999}))
    refused("request_quantity", lambda: split_request(s, {a: 4, b: 3}))
    split_request(s, {a: 4, b: 2})
    move(s, 1, b)()
    check_now()
    refused("P07-INV-07", move(s, 2, b))  # 4 planned, 2 approved
    # the quantity on the line also grows by a merge
    s = Shop(6, 2, 2, 2)
    a, b = s.m.line, f5.line()
    split_request(s, {a: 3, b: 2})
    refused("P07-INV-07", move(s, 1, b))
    split_request(s, {a: 4, b: 2})
    move(s, 1, b)()
    check_now()
    s.book.merge(1, [0], key="m")
    refused("P07-INV-07", lambda: s.m.sync(s.book))


def test_an_operation_with_units_keeps_its_line() -> None:
    """REV-0992: clearing it would let the next batch take another line without approval."""
    s = Shop(4, 2, 2)
    a, b, c = s.m.line, f5.line(), f5.line()
    s.make("cut")
    refused("used_line", move(s, 0, None))
    refused("used_line", move(s, 0, b))
    refused("used_line", lambda: (move(s, 0, None)(), move(s, 1, b)()))
    move(s, 0, b, "close")()  # nothing was made there yet; batch 1 leaves it as well
    move(s, 1, None, "close")()
    check_now()
    split_request(s, {a: 2, b: 2})
    refused("used_line", move(s, 0, None))
    refused("used_line", move(s, 0, c))  # not a line of the approved split
    move(s, 0, b)()
    check_now()
    s.book.reverse_entry(0, key="undo")
    s.save()
    move(s, 0, None)()  # the only unit was taken back


def test_replaced_scrap_is_not_counted_against_the_share() -> None:
    s = Shop(4, 2, 2)
    b = f5.line()
    split_request(s, {s.m.line: 2, b: 2})
    move(s, 1, b)()
    s.make("cut", batch=1)
    s.book.scrap(1, "cut", 1, key="x", passed=[])
    s.save()
    q = s.book.request_replacement([s.book.entries[-1].id], 1, requested_by="syn-a", key="q")
    s.save()
    s.book.decide_replacement(q, True, decided_by="syn-b")
    s.save()
    s.make("cut", batch=1)  # the third unit taken in there, two are planned


# ---------------------------------------------------------------------------------- receipts, sent back
def test_receipts_follow_the_release_and_are_reversed_once() -> None:
    s = Shop()
    d = s.release(2)
    s.make("pack")
    s.save()
    disposition = m.QcDispositionEntry.objects.get().disposition_id

    def receive(**over: Any) -> Callable[[], Any]:
        data = {
            "receipt_id": uuid.uuid4(),
            "work_batch": s.m.batches[0],
            "qc_submission": s.m.submissions[d.submission],
            "qc_release_id": uuid.uuid4(),
            "disposition_id": disposition,
            "qty": 1,
        }
        return lambda: m.FgReceiptMirror.objects.create(
            **{**data, "transaction": f7.posting(s.order), **over}
        )

    refused("RECEIPT_EXCEEDS_RELEASED", receive(qty=3))
    refused("P07-INV-16", receive(qty=2))  # released, but only one is packed
    refused("QC_RELEASE_UNKNOWN", receive(disposition_id=uuid.uuid4()))
    row = receive()()
    check_now()
    refused("uq_production_fg_receipt_receipt", receive(receipt_id=row.receipt_id))
    refused("same_transaction", change(row, reversal_id=uuid.uuid4()))
    undo = {"reversal_reason": "synthetic", "reversed_at": Now()}
    taken_back(change(row, reversal_id=uuid.uuid4(), reversal_transaction=f7.posting(s.order), **undo))
    check_now()
    refused(
        "already set", change(row, reversal_id=uuid.uuid4(), reversal_transaction=f7.posting(s.order), **undo)
    )


def test_returned_goods_never_exceed_what_came_back() -> None:
    s = Shop()
    s.receive(3)
    s.book.open_returned_goods(
        SourceKind.CUSTOMER_RETURN, "x", 0, Outcome.REWORK, returned_qty=2, qty=1, key="a"
    )
    s.save()
    known = s.m.batches[1]
    route = s.book.batches[1].route

    def back(qty: int, returned: int, source: Any = None) -> Callable[[], Any]:
        return lambda: f7.batch(
            s.order,
            qty,
            route,
            s.m.ops,
            batch_kind="RETURNED_GOODS",
            source_kind=known.source_kind,
            source_id=source or known.source_id,
            returned_qty=returned,
            source_work_batch=s.m.batches[0],
            opening_key=str(uuid.uuid4()),
            status="REWORK",
        )

    refused("P07-INV-17", back(2, 2))
    refused("P07-INV-17", back(1, 3))
    refused("return_opened", back(1, 2))
    refused(
        "ck_production_work_batch_source",
        lambda: f7.batch(s.order, 1, route, s.m.ops, source_kind="STORE_BLOCKED"),
    )
    refused("RETURN_BATCH_NOT_ALLOWED", change(known, planned_qty=2))


# --------------------------------------------------------------------------------------------- shop floor
def start(s: Shop, op: str = "cut", **over: Any) -> m.ProductionActivity:
    return m.ProductionActivity.objects.create(
        **{"batch_operation": s.row(op), "pass_kind": "FIRST", "started_at": f7.T0, **over}
    )


def test_work_starts_only_on_a_running_order() -> None:
    s = Shop()
    a = start(s)
    who = f5.member()
    stretch = m.ActivityParticipant.objects.create(activity=a, member=who, from_at=f7.T0)
    refused(
        "participant_open",
        lambda: m.ActivityParticipant.objects.create(activity=a, member=who, from_at=f7.T0),
    )
    refused("time_ended", change(a, state="PAUSED"))
    change(stretch, to_at=Now())()
    refused("participant", change(stretch, to_at=None))
    change(a, state="PAUSED", pause_reason_code=f7.reason("PAUSE"))()
    refused("pause_reason", change(a, pause_reason_code=f7.reason("SCRAP")))
    refused(
        "participant_running",
        lambda: m.ActivityParticipant.objects.create(activity=a, member=who, from_at=f7.T0),
    )
    change(s.order, status="ON_HOLD", hold_reason="synthetic")()
    refused("WORK_ORDER_ON_HOLD", lambda: start(s))
    refused("WORK_ORDER_ON_HOLD", change(a, state="RUNNING"))
    change(a, state="CLOSED", closed_at=Now())()  # running work may end during a hold
    refused("terminal|not allowed", change(a, state="RUNNING"))
    change(s.order, status="RELEASED")()
    change(s.order, status="COMPLETED")()  # a surplus part may still need rework
    start(s)
    refused("activity_rework", lambda: start(s, pass_kind="REWORK"))


def station(line: Any) -> m.ProductionStation:
    return m.ProductionStation.objects.create(line=line, code="SYN-1", title_fa="syn")


def test_work_stands_on_the_line_of_its_operation() -> None:
    """REV-0963: the station does not lead round the rule of one line."""
    s = Shop(4, 2, 2)
    a, b = s.m.line, f5.line()
    here, there = station(a), station(b)
    refused("activity_line", lambda: start(s, station=there))
    move(s, 1, None)()
    second = s.row("cut", 1)
    refused("activity_line", lambda: start(s, batch_operation=second))
    refused("activity_line", lambda: start(s, batch_operation=second, station=there))
    move(s, 1, a)()
    work = start(s, batch_operation=second, station=here)
    for state in ("RUNNING", "PAUSED"):
        change(work, state=state)()
        refused("operation_open_work", move(s, 1, b))
        refused("operation_open_work", move(s, 1, None))
    change(work, state="CLOSED", closed_at=Now())()
    move(s, 1, None)()
    check_now()


def test_an_operation_with_running_work_is_not_left_out() -> None:
    s = Shop()
    start(s, "polish")
    batch = s.m.batches[0]
    refused(
        "operation_open_work",
        lambda: (change(batch, route_frozen=False)(), change(s.row("polish"), state="SKIPPED")()),
    )


def test_person_time_is_counted_once() -> None:
    """REV-0965."""
    s = Shop()
    a, other = start(s), start(s, "paint")
    who, hour = f5.member(), timedelta(hours=1)

    def stretch(frm: int, to: int | None, activity: Any = a, member: Any = who) -> Callable[[], Any]:
        end = None if to is None else f7.T0 + to * hour
        return lambda: m.ActivityParticipant.objects.create(
            activity=activity, member=member, from_at=f7.T0 + frm * hour, to_at=end
        )

    stretch(0, 2)()
    refused("participant_time", stretch(1, 3))
    refused("participant_time", stretch(1, None))
    stretch(2, 3)()  # goes on at once
    stretch(1, 3, member=f5.member())()
    stretch(1, 3, other)()  # in two activities: a flag for the supervisor, no refusal
    refused("time_inside", change(a, state="CLOSED", closed_at=f7.T0 + 2 * hour))
    refused("time_inside", lambda: (stretch(3, 9)(), change(a, state="CLOSED", closed_at=f7.T0 + 4 * hour)()))
    change(a, state="CLOSED", closed_at=f7.T0 + 3 * hour)()
    check_now()


def test_a_batch_with_open_work_is_not_cancelled() -> None:
    """REV-0966."""
    s = Shop()
    batch, a = s.m.batches[0], start(s)
    refused("cancelled_idle", change(batch, status="CANCELLED"))
    change(a, state="PAUSED")()
    refused("cancelled_idle", change(batch, status="CANCELLED"))
    change(a, state="CLOSED", closed_at=Now())()
    change(batch, status="CANCELLED")()
    check_now()


def test_closed_work_takes_no_output() -> None:
    """REV-0966: only what was captured offline before the end, and corrections."""
    s = Shop()
    a = start(s)
    made = s.entry("OUTPUT", "cut", 1, None, "GOOD", activity=a)
    change(a, state="CLOSED", closed_at=Now())()
    refused("activity_open", lambda: s.entry("OUTPUT", "cut", 1, None, "GOOD", activity=a))
    late = f7.posting(s.order, captured_offline=True)
    s.entry("OUTPUT", "cut", 1, None, "GOOD", activity=a, transaction=late)
    s.entry("REVERSAL", "cut", 1, "GOOD", None, activity=a, reverses_entry=made)
    check_now()


def test_a_batch_with_running_work_is_not_merged() -> None:
    s = Shop(4, 2, 2)
    start(s)
    s.book.merge(1, [0], key="m")
    refused("MERGE_BATCH_NOT_FREE", lambda: s.m.sync(s.book))


def test_rework_started_by_an_activity_is_not_taken_back() -> None:
    s = Shop()
    s.make("cut")
    s.book.station_rework(0, "paint", 1, key="w")
    s.save()
    opening, rw = s.m.entries[-1], s.m.reworks[0]
    m.ReworkOperation.objects.create(rework_order=rw, opc_operation=s.m.ops["paint"])
    start(s, "paint", pass_kind="REWORK", rework_order=rw)
    rw.refresh_from_db()
    assert (rw.state, rw.work_started) == ("IN_PROGRESS", True)
    refused(
        "BATCH_HAS_OPEN_WORK",
        lambda: s.entry("REVERSAL", "paint", 1, "REWORK", None, reverses_entry=opening, rework_order=rw),
    )
    refused(
        "operation_open",
        lambda: m.ReworkOperation.objects.create(rework_order=rw, opc_operation=s.m.ops["cut"]),
    )


def test_a_handover_between_lines_is_counted_by_the_receiver() -> None:
    s = Shop()
    one, two, giver = f5.line(), f5.line(), user()
    base = {"work_batch": s.m.batches[0], "proposed_qty": 3, "proposed_by": giver}
    refused("two_lines", lambda: m.BatchTransfer.objects.create(from_line=one, to_line=one, **base))
    t = m.BatchTransfer.objects.create(from_line=one, to_line=two, **base)
    refused("transfer_open", lambda: m.BatchTransfer.objects.create(from_line=one, to_line=two, **base))
    end = {"decided_at": Now(), "received_qty": 3}
    refused("received_by_other", change(t, status="ACCEPTED", received_by=giver, **end))
    refused(
        "accepted_whole", change(t, status="ACCEPTED", received_by=user(), decided_at=Now(), received_qty=2)
    )
    refused("transfer_received", change(t, status="DISPUTED", received_by=user(), decided_at=Now()))
    change(t, status="DISPUTED", received_by=user(), decided_at=Now(), received_qty=2)()
    refused("terminal|not allowed", change(t, status="ACCEPTED"))


class Rollback(Exception):
    """Accepted by the database, then taken back by the test."""


def test_a_shift_closes_with_the_decision_on_its_handover() -> None:
    s = Shop()
    rev = f5.approved_calendar_revision(user(), user())
    from platform_core.resources.models import CalendarShift

    data: dict[str, Any] = {
        "line": f5.line(),
        "business_date": local_day(db_now()),
        "calendar_revision": rev,
        "shift": CalendarShift.objects.get(calendar_revision=rev),
        "planned_start_at": f7.T0,
        "planned_end_at": f5.at(400000),
        "supervisor": user(),
    }
    other = f5.approved_calendar_revision(user(), user())
    refused(
        "shift_instance_calendar",
        lambda: m.ShiftInstance.objects.create(**{**data, "calendar_revision": other}),
    )
    refused(
        "instance_today", lambda: m.ShiftInstance.objects.create(**{**data, "business_date": f7.T0.date()})
    )
    shift = m.ShiftInstance.objects.create(**data)
    refused("uq_production_shift_instance", lambda: m.ShiftInstance.objects.create(**data))
    target = m.ShiftTargetRevision.objects.create(
        shift_instance=shift, revision_no=1, target_person_min=Decimal("10"), source="PLAN"
    )
    refused("append|mutation|not allowed", change(target, target_person_min=1))
    refused(
        "adjusted",
        lambda: m.ShiftTargetRevision.objects.create(
            shift_instance=shift, revision_no=2, target_person_min=1, source="ADJUSTED"
        ),
    )
    present = m.ShiftPresence.objects.create(shift_instance=shift, member=f5.member(), present=True)
    refused("shift_state", change(shift, status="HANDOVER_PENDING"))
    giver = user()

    def hand_over(count: int) -> m.ShiftHandover:
        h = m.ShiftHandover.objects.create(shift_instance=shift, given_by=giver, line_count=count)
        m.ShiftHandoverLine.objects.create(
            handover=h, batch_operation=s.row("cut"), ready_qty=1, rework_open_qty=0, qc_undecided_qty=0
        )
        change(shift, status="HANDOVER_PENDING")()
        return h

    refused("line_count", lambda: hand_over(2))
    h = hand_over(1)
    check_now()
    line = m.ShiftHandoverLine.objects.get()
    refused("append_only", change(line, ready_qty=2))
    refused("frozen", change(h, note="synthetic"))
    refused(
        "line_count",
        lambda: m.ShiftHandoverLine.objects.create(
            handover=h, batch_operation=s.row("paint"), ready_qty=1, rework_open_qty=0, qc_undecided_qty=0
        ),
    )
    change(line, counted_qty=2)()
    refused("already set", change(line, counted_qty=1))
    end = {"status": "DISPUTED", "decided_at": Now()}
    receiver = user()
    refused("handover_receiver", change(h, received_by=receiver, **end))  # no next shift yet
    days_ago(shift, 5)
    data["business_date"] -= timedelta(days=5)

    def later(days: int, supervisor: Any, **over: Any) -> m.ShiftInstance:
        move = timedelta(days=days)
        with as_owner():  # each was opened on its own day
            return m.ShiftInstance.objects.create(
                **{
                    **data,
                    "business_date": data["business_date"] + move,
                    "planned_start_at": data["planned_start_at"] + move,
                    "planned_end_at": data["planned_end_at"] + move,
                    "supervisor": supervisor,
                    **over,
                }
            )

    later(1, user(), line=f5.line())  # another line does not count
    after_next = later(4, user())
    following = later(3, receiver)  # over the weekend; a handover that waits does not stop it
    check_now()
    for wrong in (user(), shift.supervisor, after_next.supervisor):
        refused("handover_receiver", change(h, received_by=wrong, **end))
    refused("shift_state", change(h, received_by=receiver, **end))
    refused("same_person", change(h, received_by=receiver, same_person=True, **end))
    # one person on both sides: allowed, and only with the marker
    refused("instance_supervisor", change(following, supervisor=giver))  # never without who, when and why
    with as_owner():  # as if the giver had opened the next shift
        change(following, supervisor=giver)()
    refused("same_person", change(h, received_by=giver, **end))
    with pytest.raises(Rollback), transaction.atomic():
        change(h, received_by=giver, same_person=True, **{**end, "status": "ACCEPTED"})()
        change(shift, status="CLOSED")()
        check_now()
        raise Rollback
    with as_owner():
        change(following, supervisor=receiver)()
    change(h, received_by=receiver, **end)()
    change(shift, status="CLOSED")()
    check_now()
    refused("open_only", change(present, present=False))


def test_reasons_are_approved_by_another_person_and_stops_use_them() -> None:
    maker = user()
    new = f7.reason("LINE_STOP", "PROPOSED", proposed_by=maker, needs_machine=True)
    ok = {"status": "ACTIVE", "approved_at": Now()}
    refused("approved_by_other", change(new, approved_by=maker, **ok))
    line = f5.line()
    stop = {"line": line, "reason_code": new, "started_at": f7.T0, "recorded_by": maker}
    refused("downtime_reason", lambda: m.ProductionDowntime.objects.create(**stop))
    change(new, approved_by=user(), **ok)()
    refused("frozen", change(new, needs_machine=False))
    refused("P07-INV-12", lambda: m.ProductionDowntime.objects.create(**stop))
    machine = f5.machine(user())
    down = Downtime.objects.create(
        machine=machine, kind="BREAKDOWN", reason_text="synthetic", start_at=f7.T0, recorded_by=maker
    )
    row = m.ProductionDowntime.objects.create(machine_downtime=down, **stop)
    refused("interval", change(row, status="RESOLVED", ended_at=f7.T0))
    refused("ended", change(row, status="RESOLVED"))
    refused("ended", change(row, status="CANCELLED", ended_at=Now()))
    elsewhere = m.ProductionStation.objects.create(line=f5.line(), code="SYN-1", title_fa="syn")
    refused(
        "station_line_same",
        lambda: m.ProductionDowntime.objects.create(machine_downtime=down, station=elsewhere, **stop),
    )
    refused("machine_stop", lambda: f7.reason("SCRAP", needs_machine=True))
    refused("reason_code_code", lambda: f7.reason("SCRAP", code="lower"))
    order = {"machine": f5.machine(user()), "kind": "REPAIR", "description": "synthetic", "opened_by": maker}
    refused(
        "downtime_machine",
        lambda: m.MaintenanceOrder.objects.create(order_no="SYN-1", machine_downtime=down, **order),
    )


def test_maintenance_orders_and_their_keys() -> None:
    """07.4, DEC-124: what the service refuses, the database refuses too."""
    by, machine = user(), f5.machine(user())

    def order(no: str, **over: Any) -> m.MaintenanceOrder:
        given = {"machine": machine, "kind": "REPAIR", "description": "synthetic", "opened_by": by, **over}
        return m.MaintenanceOrder.objects.create(order_no=no, **given)

    old = f5.machine(user())
    change(old, status="RETIRED")()
    refused("machine_in_use", lambda: order("SYN-1", machine=old))
    down = Downtime.objects.create(
        machine=machine, kind="BREAKDOWN", reason_text="synthetic", start_at=f7.T0, recorded_by=by
    )
    change(down, status="CANCELLED", cancel_reason="synthetic")()
    refused("downtime_machine", lambda: order("SYN-1", machine_downtime=down))
    o = order("SYN-1")
    o.refresh_from_db()
    end = {"status": "DONE", "closed_by": by, "result_note": "synthetic"}
    early = o.created_at - timedelta(seconds=1)
    refused("closed_after_opened", change(o, closed_at=early, **end))

    def need() -> m.SparePartNeed:
        return m.SparePartNeed.objects.create(
            maintenance_order=o, description="synthetic", qty=1, uom=f4.uom()
        )

    def posting(command: str, record: Any, no: str) -> Callable[[], m.MaintenancePosting]:
        return lambda: m.MaintenancePosting.objects.create(
            posting_key=no, command=command, content_hash=f4.sha("syn"), record_id=record, recorded_by=by
        )

    part = need()
    refused("posting_row", posting("OPEN_ORDER", uuid.uuid4(), "syn-1"))
    refused("posting_row", posting("RECORD_CALIBRATION", o.pk, "syn-1"))
    refused("posting_command", posting("SOMETHING", o.pk, "syn-1"))
    kept = posting("OPEN_ORDER", o.pk, "syn-1")()
    refused("uq_maintenance_posting_key", posting("ADD_SPARE_PART_NEED", part.pk, "syn-1"))
    refused("uq_maintenance_posting_record", posting("OPEN_ORDER", o.pk, "syn-2"))
    refused("append|mutation|not allowed", change(kept, posting_key="syn-3"))
    refused("append|mutation|not allowed", erase(kept))
    change(o, closed_at=Now(), **end)()
    refused("open_only", need)
    refused("lifecycle|terminal|not allowed", change(o, status="OPEN", closed_at=None, closed_by=None))


def test_offline_events_count_once_and_wait_in_order() -> None:
    s = Shop()
    a = start(s)
    device = m.TerminalDevice.objects.create(device_no="SYN-D1", title_fa="syn")

    def event(seq: int, result: str = "APPLIED", **over: Any) -> m.OfflineEvent:
        e = m.OfflineEvent.objects.create(
            **{
                "device_event_id": uuid.uuid4(),
                "device": device,
                "device_seq": seq,
                "captured_by": user(),
                "kind": "PAUSE",
                "activity": a,
                "payload": {},
                "payload_hash": f4.sha("syn"),
                "device_time": f7.T0,
                "clock_offset_seconds": 0,
                "corrected_time": f7.T0,
                "result": result,
                "reason": None if result == "APPLIED" else "OFFLINE_OUT_OF_ORDER",
                **over,
            }
        )
        return e

    first = event(5)
    refused("uq_production_offline_event_id", lambda: event(6, device_event_id=first.device_event_id))
    refused("OUT_OF_ORDER", lambda: event(4))
    refused("event_queued", lambda: event(5, "CONFLICT"))
    refused("event_conflict", lambda: event(7, reason="SYN_REASON"))
    refused("conflict_event", lambda: m.OfflineConflict.objects.create(offline_event=first))
    refused("append|mutation|not allowed", change(first, payload={"x": 1}))
    c = m.OfflineConflict.objects.create(offline_event=event(5, "CONFLICT"))  # the number came twice
    check_now()
    refused("EARLIER_CONFLICT", lambda: event(9))
    end = {"resolved_by": user(), "resolved_at": Now()}
    refused("conflict_resolved", change(c, status="DISCARDED", **end))
    change(c, status="DISCARDED", resolution_reason="synthetic", **end)()
    event(9)
    change(device, status="REVOKED")()
    refused("DEVICE_REVOKED", lambda: event(10))


def test_stations_labels_and_instruments() -> None:
    s = Shop()
    line = f5.line()
    station = m.ProductionStation.objects.create(line=line, code="SYN-1", title_fa="syn")
    refused("frozen", change(station, code="SYN-2"))
    refused(
        "uq_production_station_code",
        lambda: m.ProductionStation.objects.create(line=line, code="SYN-1", title_fa="x"),
    )
    refused("station_line_same", change(s.row("cut"), line=f5.line(), station=station))
    change(s.row("cut"), line=line, station=station)()
    check_now()
    bundle = m.Bundle.objects.create(bundle_no="SYN-B", work_batch=s.m.batches[0], qty=2)

    def label(rev: int) -> m.BundleLabel:
        return m.BundleLabel.objects.create(
            bundle=bundle,
            revision=rev,
            label_no=f"SYN{rev}",
            label_code_hash=f4.sha(str(rev)),
            issued_by=user(),
        )

    one = label(1)
    refused("label_valid", lambda: label(2))
    refused("append_only", change(one, label_no="X"))
    change(one, voided_at=Now())()
    label(2)
    refused("void_reason", change(bundle, status="VOID"))
    change(bundle, status="VOID", void_reason="synthetic")()
    refused("open_only", lambda: label(3))
    tool = m.MeasuringInstrument.objects.create(instrument_no="SYN-I", title_fa="syn")
    day = f7.T0.date()

    def calibrate(result: str, until: Any) -> Callable[[], Any]:
        return lambda: m.CalibrationRecord.objects.create(
            instrument=tool, calibrated_on=day, valid_until=until, result=result, recorded_by=user()
        )

    refused("validity", calibrate("PASS", None))
    refused("validity", calibrate("FAIL", day))
    refused("validity", calibrate("PASS", day.replace(year=2025)))
    record = calibrate("PASS", day)()
    calibrate("FAIL", None)()
    refused("append|mutation|not allowed", erase(record))
    ahead = Now() + timedelta(days=2)
    refused(
        "not_ahead",
        lambda: m.CalibrationRecord.objects.create(
            instrument=tool, calibrated_on=ahead, result="FAIL", recorded_by=user()
        ),
    )
    change(tool, status="RETIRED")()
    refused("open_only", calibrate("FAIL", None))


def test_an_applied_quantity_has_its_own_posting() -> None:
    """REV-0964, P07-INV-14: no quantity is reported as saved without a posting, none is counted twice."""
    s = Shop()
    a = start(s)
    device = m.TerminalDevice.objects.create(device_no="SYN-D1", title_fa="syn")
    numbers = count(1)
    author = user()

    def event(kind: str = "OUTPUT", post: Any = None, result: str = "APPLIED") -> m.OfflineEvent:
        return m.OfflineEvent.objects.create(
            device_event_id=uuid.uuid4(),
            device=device,
            device_seq=next(numbers),
            captured_by=author,
            kind=kind,
            activity=a,
            payload={},
            payload_hash=f4.sha("syn"),
            device_time=f7.T0,
            clock_offset_seconds=0,
            corrected_time=f7.T0,
            result=result,
            reason=None if result == "APPLIED" else "OFFLINE_OUT_OF_ORDER",
            transaction=post,
        )

    def posted(qty: int = 1, *, offline: bool = True, activity: Any = a) -> m.ProductionPosting:
        p = f7.posting(s.order, captured_offline=offline)
        s.entry("OUTPUT", "cut", qty, None, "GOOD", activity=activity, transaction=p)
        return p

    refused("event_posted", event)
    refused("event_posted", lambda: event("PAUSE", posted()))
    refused("event_posted|event_conflict", lambda: event(post=posted(), result="CONFLICT"))
    refused("posting_content", lambda: event(post=f7.posting(s.order, captured_offline=True)))
    refused("posting_content", lambda: event(post=posted(offline=False)))
    refused("posting_content", lambda: event(post=posted(activity=None)))
    refused("posting_content", lambda: event("SCRAP", posted()))
    refused("same_order", lambda: event(post=f7.posting(Shop().order, captured_offline=True)))
    used = posted()
    event(post=used)
    check_now()
    refused("uq_production_offline_event_posting", lambda: event(post=used))

    c = m.OfflineConflict.objects.create(offline_event=event(result="CONFLICT"))
    check_now()

    def decide(by: Any = None, status: str = "APPLIED", post: Any = None, qty: int | None = None) -> Any:
        return change(
            c,
            status=status,
            resolved_by=by or user(),
            resolved_at=Now(),
            resolution_reason="synthetic",
            transaction=post,
            applied_qty=qty,
        )()

    refused("conflict_quantity", decide)
    refused("conflict_posted", lambda: decide(post=posted()))
    refused("RESOLVER_IS_AUTHOR", lambda: decide(author, post=posted(), qty=1))
    refused("RESOLVER_IS_AUTHOR", lambda: decide(author, "DISCARDED"))
    refused("posting_content", lambda: decide(post=posted(2), qty=1))
    refused("posting_once", lambda: decide(post=used, qty=1))
    decide(post=posted(2), qty=2)
    check_now()

    pause = m.OfflineConflict.objects.create(offline_event=event("PAUSE", result="CONFLICT"))
    end = {"status": "APPLIED", "resolved_by": user(), "resolved_at": Now(), "resolution_reason": "synthetic"}
    refused("conflict_quantity", lambda: change(pause, transaction=posted(), applied_qty=1, **end)())
    change(pause, **end)()
    check_now()
