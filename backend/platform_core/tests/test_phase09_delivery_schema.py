"""PHASE_09 / 09.2 part B2 (WORK-AHEAD): pick, departure, delivery proof, results, returns and closeout at DB
level. The goods come from real PHASE_07 / 08 rows (``Goods``), everything is synthetic.

Acceptance touched (docs/discovery/PHASE_09_DISCOVERY.md): FG-01 (3 of 10, then 7 of 10), INV-09-04 to -14,
DEC-020, DEC-125, DEC-129. Every guard has a refusing and an accepting case. What only a real COMMIT or a
second connection can show is in ``test_phase09_delivery_races``."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from importlib import import_module
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from django.apps import apps
from django.db import IntegrityError, connection, transaction
from django.db.models.functions import Now

from platform_core.commercial.models import CustomerOrder, CustomerOrderLine
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase08_factories as f8
from platform_core.devtools import phase08_product_factories as p
from platform_core.devtools import phase09_factories as f
from platform_core.devtools.engine_fixtures import ensure_catalogue, ensure_upload_types
from platform_core.devtools.phase01_factories import user
from platform_core.dispatch.delivery_models import (
    CloseoutAction,
    CloseoutCause,
    DispatchDeliveryProof,
    DispatchPick,
    DispatchReturn,
    DispatchReturnDisposition,
    DispatchReturnOrigin,
    DispatchReturnOutcome,
    DispatchReturnState,
    DispatchSerialCloseout,
)
from platform_core.dispatch.models import DispatchShipment, DispatchShipmentLine, FgLocation
from platform_core.dispatch.rules import CORRECTION_EDGES, SHIPMENT_MACHINE
from platform_core.dispatch.stock_models import (
    FgReceipt,
    FgReceiptDiscrepancy,
    FgStockBalance,
    FgStockLedgerEntry,
)
from platform_core.identity.models import User
from platform_core.product_identity.models import Serial
from platform_core.quality.models import QualityDeviationPermit
from platform_core.quality.product_models import (
    QualityReleaseRecord,
    QualityReturnNotice,
    QualityReturnReinspection,
)
from platform_core.tests import openapi_contract as oc
from platform_core.tests import phase09_names as names

pytestmark = pytest.mark.django_db
GUARDS = import_module(f"platform_core.migrations.{names.DELIVERY_GUARDS}")
SEED = import_module(f"platform_core.migrations.{names.DELIVERY_ROLLBACK_GUARD}")
TABLES = list(names.DELIVERY_TABLES)


@pytest.fixture(autouse=True)
def _catalogue() -> None:
    ensure_catalogue()
    f2.ensure_phase02_catalogue()
    ensure_upload_types()


class World:
    """10 ordered, 10 released and received into one place, one document of 10."""

    def __init__(self, required: str = "A+", grade: str = "A+", *, permit: bool = False) -> None:
        self.g = p.Goods(required)
        dp = self.g.permit(grade, 10) if permit else None
        self.rec, self.loc = f.in_store(self.g, self.g.released(10, grade, dp))
        self.line, self.serial = self.g.line, self.g.serial
        self.dl = f.document_for(self.line, 10)

    def matched(self, qty: int = 4) -> DispatchShipment:
        return f.matched_shipment(self.line, qty, self.dl)

    def picked(self, qty: int = 4) -> DispatchShipment:
        return f.pick_all(self.matched(qty), self.rec, self.loc)

    def shipped(self, qty: int = 4) -> DispatchShipment:
        return f.depart(self.picked(qty))

    def more(self, qty: int) -> tuple[QualityReleaseRecord, FgLocation]:
        return f.in_store(self.g, self.g.released(qty))


@pytest.fixture
def w() -> World:
    return World()


@contextmanager
def refused(rule: str) -> Iterator[None]:
    """The work is refused naming ``rule``, at the latest by the rules that wait for the commit."""
    with pytest.raises(IntegrityError) as exc, transaction.atomic():
        yield
        p.settle()
    assert rule in str(exc.value), str(exc.value)


@contextmanager
def undone() -> Iterator[None]:
    """The work is accepted, also at its commit, and then forgotten."""
    with transaction.atomic():
        yield
        p.settle()
        transaction.set_rollback(True)


def _rows(sql: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return list(cur.fetchall())


def _raw(sql: str, *params: Any) -> None:
    with connection.cursor() as cur:
        cur.execute(sql, list(params))


def _set(obj: Any, by: User | None = None, **cols: Any) -> None:
    type(obj).objects.filter(pk=obj.pk).update(updated_by=by or obj.created_by, **cols)


def _triggers_off(table: str) -> None:
    """TEST-ONLY: a fact that the owner of the table would refuse, or the CHECK behind a trigger. Always
    inside ``refused`` or ``undone``."""
    p.settle()
    _raw(f"ALTER TABLE public.{table} DISABLE TRIGGER USER")


def _line(sh: DispatchShipment) -> DispatchShipmentLine:
    return f.sh_lines(sh)[0]


def _fresh(obj: Any) -> Any:
    obj.refresh_from_db()
    return obj


def _balance(rec: QualityReleaseRecord, loc: FgLocation) -> tuple[int, int]:
    b = FgStockBalance.objects.get(qc_release=rec, location=loc)
    return b.on_hand_qty, b.picked_qty


def _facts(w: World) -> tuple[int, int, int]:
    """in transit, delivered, open returns"""
    x = f.facts(w.serial)
    return x["in_transit"], x["delivered"], x["open_returns"]


def _history(w: World) -> list[tuple[int, str, str]]:
    rows = DispatchSerialCloseout.objects.filter(serial=w.serial).order_by("seq")
    return [(x.seq, x.action, x.cause) for x in rows]


# ======================================================================================== structure
def test_tables_models_and_rollback_guard_agree() -> None:
    module = "platform_core.dispatch.delivery_models"
    models = {m._meta.db_table for m in apps.get_models() if m.__module__ == module}
    assert models == set(TABLES) == set(SEED.DATA_TABLES) and len(TABLES) == 5
    for t in TABLES:
        assert _rows(f"SELECT count(*) FROM public.{t}") == [(0,)], t  # noqa: S608 - fixed table names


def test_names_follow_the_convention_and_every_fk_is_indexed() -> None:
    prefix = {"c": "ck_", "f": "fk_", "u": "uq_", "t": "trg_"}
    cons = _rows(
        "SELECT c.conname, t.relname, c.contype FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE t.relname = ANY(%s) AND c.contype <> 'p'",
        [TABLES],
    )
    assert not [(t, n) for n, t, k in cons if not str(n).startswith(prefix[str(k)])]
    idx = _rows("SELECT indexname FROM pg_indexes WHERE tablename = ANY(%s)", [TABLES])
    declared = {
        c.name
        for m in apps.get_models()
        if m._meta.db_table in TABLES
        for c in [*m._meta.constraints, *m._meta.indexes]
    }
    assert declared <= {r[0] for r in cons} | {r[0] for r in idx}
    fk = (
        "FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE c.contype = 'f' AND t.relname = ANY(%s)"
    )
    no_index = (
        "NOT EXISTS (SELECT 1 FROM pg_index i WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1])"
    )
    assert not _rows(f"SELECT t.relname, c.conname {fk} AND {no_index}", [TABLES])
    assert _rows(f"SELECT DISTINCT c.confdeltype {fk}", [TABLES]) == [("a",)]


def test_the_values_are_those_of_the_contract() -> None:
    schemas = oc.phase09_fragment()["components"]["schemas"]
    assert DispatchReturnState.values == schemas["ReturnState"]["enum"]
    assert DispatchReturnOrigin.values == schemas["DispatchReturn"]["properties"]["origin"]["enum"]
    assert DispatchReturnDisposition.values == schemas["ReturnOutcome"]["properties"]["disposition"]["enum"]
    history = schemas["SerialCloseout"]["properties"]["history"]["items"]["properties"]
    assert CloseoutAction.values == history["action"]["enum"]
    assert set(CloseoutCause.values) == set(history["cause"]["enum"])


def test_the_whole_path_once() -> None:
    """FG-01: 3 of 10 leave the order open, 7 more close it, a return opens it again."""
    assert f.seed_fg_delivery() == {
        "open_after_three": 7,
        "closeouts": ["CLOSE", "REOPEN", "CLOSE"],
        "ordered": 10,
        "in_transit": 3,
        "delivered": 7,
        "open_returns": 0,
        "ever_shipped": True,
    }


# ======================================================================================== generic guards
def test_rows_are_never_deleted_and_history_never_changes(w: World) -> None:
    sh = w.shipped(10)
    back = f.deliver(sh, received=9, refused=1)
    assert back is not None
    f.count_back(back, 1)
    f.reinspect(w.g, back, [("RELEASED", 1, w.rec, "A+")])
    f.close_return(w.g, back)
    rows: dict[str, Any] = {
        "dispatch_pick": DispatchPick.objects.get(),
        "dispatch_delivery_proof": DispatchDeliveryProof.objects.get(),
        "dispatch_return": back,
        "dispatch_return_outcome": DispatchReturnOutcome.objects.get(),
        "dispatch_serial_closeout": DispatchSerialCloseout.objects.filter(serial=w.serial)[0],
    }
    assert set(rows) == set(TABLES)
    for table, row in rows.items():
        with refused("append-only"):
            _raw(f"DELETE FROM public.{table} WHERE id = %s", row.pk)  # noqa: S608 - fixed table names
    for table in GUARDS.APPEND_ONLY:
        with refused("append-only"):
            _raw(f"UPDATE public.{table} SET recorded_at = now()")  # noqa: S608 - fixed table names


def test_every_change_names_a_person_and_identities_never_change(w: World) -> None:
    sh = w.shipped()
    f.proof(sh)
    f.authorize("DISPATCH_ENTRY_ERROR", _line(sh), 1)
    assert set(GUARDS.IMMUTABLE) == set(GUARDS.NO_DELETE)
    for table in GUARDS.NO_DELETE:
        with refused(f"ck_{table}_actor_named"):
            _raw(f"UPDATE public.{table} SET updated_by_id = NULL")  # noqa: S608 - fixed table names
        for column in GUARDS.IMMUTABLE[table]:
            kind = _rows(
                "SELECT data_type FROM information_schema.columns WHERE table_name = %s AND column_name = %s",
                [table, column],
            )[0][0]
            new = {
                "uuid": "gen_random_uuid()",
                "integer": f"{column} + 1",
                "character varying": "'SYN*X'",
                "date": f"{column} - 1",
                "timestamp with time zone": "now() - interval '1 day'",
            }[kind]
            with refused("immutable_column"):
                _raw(f"UPDATE public.{table} SET {column} = {new}, updated_by_id = created_by_id")  # noqa: S608
    for table in GUARDS.WIDER:  # the return of a balance and of a discrepancy
        if _rows(f"SELECT 1 FROM public.{table}"):  # noqa: S608 - fixed table names
            with refused("immutable_column"):
                change = "SET return_id = gen_random_uuid(), updated_by_id = created_by_id"
                _raw(f"UPDATE public.{table} {change}")


# ======================================================================================== pick
def test_a_pick_reserves_the_goods_until_the_shipment_goes_back(w: World) -> None:
    sh = w.picked(4)
    assert _balance(w.rec, w.loc) == (10, 4)
    with refused("ck_fg_stock_balance_picked_within_on_hand"):  # goods that wait do not move away
        f.move(w.rec, 7, w.loc, f.location())
    f.move(w.rec, 6, w.loc, f.location())
    f.reopen(sh)
    assert _balance(w.rec, w.loc) == (4, 0) and not f.living_picks(sh)
    f.match(sh, [w.dl])
    f.pick_all(sh, w.rec, w.loc)  # the same place again
    assert _balance(w.rec, w.loc) == (4, 4)
    f.cancel(sh)
    assert _balance(w.rec, w.loc) == (4, 0)
    assert DispatchPick.objects.filter(shipment_line__shipment=sh).count() == 2


def test_a_pick_row(w: World) -> None:
    draft = f.shipment_for(w.line, 1)
    with refused("ck_dispatch_pick_matched_only"):
        f.pick_row(_line(draft), w.rec, w.loc, 1)
    sh = w.matched(4)
    sl = _line(sh)
    with refused("ck_dispatch_pick_with_picked"):  # never without the step
        f.pick_row(sl, w.rec, w.loc, 4)
    for over, rule in (
        ({"freed_at": Now()}, "ck_dispatch_pick_matched_only"),
        ({"qty": 0}, "ck_dispatch_pick_qty_pos"),
        ({"created_by": None}, "ck_dispatch_pick_creator_named"),
    ):
        data = {"shipment_line": sl, "qc_release": w.rec, "location": w.loc, "qty": 4, "created_by": user()}
        with refused(rule):
            DispatchPick.objects.create(**{**data, **over})
    with refused("ck_dispatch_pick_in_stock"):
        f.pick_row(sl, w.rec, f.location(), 4)
    with refused("uq_dispatch_pick_place"):
        f.pick(sh, [(sl, w.rec, w.loc, 2), (sl, w.rec, w.loc, 2)])
    f.pick_all(sh, w.rec, w.loc)
    (row,) = f.living_picks(sh)
    with refused("ck_dispatch_pick_freed_by_shipment"):
        _set(row, freed_at=Now())
    with refused("ck_dispatch_pick_matched_only"):  # nothing is added later
        f.pick_row(sl, w.rec, w.loc, 1)
    f.reopen(sh)
    for value in (None, Now()):
        with refused("ck_dispatch_pick_freed_by_shipment"):  # and never taken back
            _set(row, freed_at=value)


def test_the_picks_of_a_line_are_its_quantity(w: World) -> None:
    sh = w.matched(4)
    sl, other = _line(sh), f.location()
    f.move(w.rec, 1, w.loc, other)
    with refused("ck_dispatch_shipment_pick_whole"):
        f.pick(sh, [])
    for qty in (3, 5):
        with refused("ck_dispatch_shipment_pick_whole"):
            f.pick(sh, [(sl, w.rec, w.loc, qty)])
    f.pick(sh, [(sl, w.rec, w.loc, 3), (sl, w.rec, other, 1)])
    f.depart(sh)
    assert (_balance(w.rec, w.loc), _balance(w.rec, other)) == ((6, 0), (0, 0))


def test_a_pick_never_takes_more_than_is_free(w: World) -> None:
    w.picked(6)
    second = f.matched_shipment(w.line, 4, w.dl)
    other = f.location()
    f.move(w.rec, 1, w.loc, other)  # 9 here, 6 of them wait
    with refused("ck_fg_stock_balance_picked_within_on_hand"):
        f.pick_all(second, w.rec, w.loc)
    f.move(w.rec, 1, other, w.loc)
    f.pick_all(second, w.rec, w.loc)
    assert _balance(w.rec, w.loc) == (10, 10)


# ======================================================================== the facts, at pick and at departure
def _order(w: World, **cols: Any) -> None:
    _triggers_off("commercial_customer_order")
    CustomerOrder.objects.filter(pk=w.line.order_id).update(**cols)


def _order_line(w: World, **cols: Any) -> None:
    _triggers_off("commercial_customer_order_line")
    CustomerOrderLine.objects.filter(pk=w.line.pk).update(**cols)


def _document(w: World, **cols: Any) -> None:
    _triggers_off("dispatch_sales_document")
    type(w.dl.sales_document).objects.filter(pk=w.dl.sales_document_id).update(**cols)


def _document_line(w: World, **cols: Any) -> None:
    _triggers_off("dispatch_sales_document_line")
    type(w.dl).objects.filter(pk=w.dl.pk).update(**cols)


def _place(w: World, **cols: Any) -> None:
    _triggers_off("fg_location")
    FgLocation.objects.filter(pk=w.loc.pk).update(**cols)


def _serial_back(w: World) -> None:
    _triggers_off("identity_serial")
    Serial.objects.filter(pk=w.serial.pk).update(status="ALLOCATED")


HOLD = {"status": "ON_HOLD", "status_before_hold": "RELEASED_TO_PLAN", "hold_reason": "syn"}
# how a fact is lost -> the rule at the pick, and the one at the departure when it is another
LOST_FACTS: dict[str, tuple[Any, ...]] = {
    "order held": (lambda w: _order(w, **HOLD), "ck_dispatch_shipment_order_released"),
    "order not released": (
        lambda w: _order(w, status="CONFIRMED", released_by=None, released_at=None),
        "ck_dispatch_shipment_order_released",
    ),
    "order line cancelled": (
        lambda w: _order_line(w, status="CANCELLED", cancel_reason="syn"),
        "ck_dispatch_shipment_line_order_line_live",
    ),
    "serial": (_serial_back, "ck_dispatch_shipment_serial_shippable"),
    "document conflict": (
        lambda w: f.step(w.dl.sales_document, user(), "CONFLICT"),
        "ck_dispatch_shipment_document_usable",
    ),
    "document of another customer": (
        lambda w: _document(w, customer=f.order_lines()[0].order.customer),
        "ck_dispatch_shipment_document_fits",
    ),
    "document of another serial": (
        lambda w: _document_line(w, serial=f.order_lines()[0].serial),
        "ck_dispatch_shipment_document_fits",
    ),
    "document too small": (
        lambda w: _document_line(w, qty=3, drawn_qty=3),
        "ck_dispatch_shipment_document_quantity",
    ),
    "less ordered": (
        lambda w: _order_line(w, quantity=3),
        "ck_dispatch_shipment_line_within_order",
        "ck_dispatch_shipment_line_within_outstanding",
    ),
    "place retired": (lambda w: _place(w, status="RETIRED"), "ck_dispatch_pick_location"),
    "place is a quarantine": (lambda w: _place(w, kind="QUARANTINE"), "ck_dispatch_pick_location"),
    "release held": (lambda w: p.hold(w.rec), "ck_dispatch_pick_release_active"),
    "higher grade required": (
        lambda w: _order(w, required_quality_requirement="A+"),
        "ck_dispatch_pick_grade",
    ),
    "no known grade required": (
        lambda w: _order(w, required_quality_requirement=None),
        "ck_dispatch_pick_grade",
    ),
}


@pytest.mark.parametrize("name", LOST_FACTS)
def test_a_fact_that_is_gone_stops_the_pick_and_the_departure(name: str) -> None:
    """INV-09-04, -05, -06: everything is judged twice, under lock."""
    lose, at_pick, *other = LOST_FACTS[name]
    (at_departure,) = other or [at_pick]
    w = World("A", "A")
    sh = w.matched(4)
    with refused(at_pick):
        lose(w)
        f.pick_all(sh, w.rec, w.loc)
    f.pick_all(sh, w.rec, w.loc)
    with refused(at_departure):
        lose(w)
        f.depart(sh)
    f.depart(sh)
    assert _balance(w.rec, w.loc) == (6, 0) and _facts(w) == (4, 0, 0)


def test_the_same_or_a_higher_grade_leaves() -> None:
    better = World("A", "A+")
    assert better.shipped(4).state == "DISPATCHED"


def test_goods_come_from_an_active_storage_and_from_their_own_serial(w: World) -> None:
    quarantine = f.location(kind="QUARANTINE")
    f.move(w.rec, 4, w.loc, quarantine)
    sh = w.matched(4)
    with refused("ck_dispatch_pick_location"):
        f.pick_all(sh, w.rec, quarantine)
    other = p.Goods(grades=w.g.grades)
    foreign, place = f.in_store(other, other.released(4))
    with refused("ck_dispatch_pick_serial"):
        f.pick_all(sh, foreign, place)
    f.pick_all(sh, w.rec, w.loc)


def test_goods_that_qc_sent_away_are_not_picked(w: World) -> None:
    """INV-09-12: they wait in the store for their issue."""
    sh = w.matched(9)
    h = p.hold(w.rec)
    b = p.blocked(h, 2)
    p.issue(b, 2)  # QC's side is done, so it lets the hold go; the store has not posted them out
    p.lift(h)
    with refused("ck_dispatch_pick_not_blocked"):
        f.pick_all(sh, w.rec, w.loc)
    f.reopen(sh)
    f.cancel(sh)
    eight = w.matched(8)
    with undone():
        f.pick_all(eight, w.rec, w.loc)
    f.issue_blocked(b, w.loc, 2)
    f.pick_all(eight, w.rec, w.loc)
    assert _balance(w.rec, w.loc) == (8, 8)


def test_goods_whose_receipt_production_took_back_alone_do_not_leave(w: World) -> None:
    """REV-0975: the two books disagree, so nothing of the release goes until they are reconciled."""
    sh = w.picked(4)
    f.unreceived_alone(w.g, FgReceipt.objects.get(qc_release=w.rec).pk)
    with refused("ck_dispatch_pick_receipt_stands"):
        f.depart(sh)
    f.reopen(sh)
    f.match(sh, [w.dl])
    with refused("ck_dispatch_pick_receipt_stands"):
        f.pick_all(sh, w.rec, w.loc)


def test_a_second_booking_that_production_took_back_alone_does_not_leave(w: World) -> None:
    """REV-0977: the good part of a returned receipt stands in Production under the id of its outcome."""
    back = f.send_receipt_back(w.g, FgReceipt.objects.get(qc_release=w.rec))
    f.count_back(back, 10)
    f.reinspect(w.g, back, [("RELEASED", 10, w.rec, "A+")])
    (again,) = f.close_return(w.g, back, w.loc)
    assert again.new_qc_release is not None
    with undone():  # while the second booking stands, its goods go; the first one, sent back, stops nothing
        f.depart(f.pick_all(w.matched(4), again.new_qc_release, w.loc))
    sh = f.pick_all(w.matched(4), again.new_qc_release, w.loc)
    f.unreceived_alone(w.g, again.pk)
    with refused("ck_dispatch_pick_receipt_stands"):
        f.depart(sh)
    f.reopen(sh)
    f.match(sh, [w.dl])
    with refused("ck_dispatch_pick_receipt_stands"):
        f.pick_all(sh, again.new_qc_release, w.loc)


# ======================================================================================== departure
def test_a_departure_is_whole_and_recorded_by_who_takes_the_step(w: World) -> None:
    sh, by = w.picked(4), user()
    (row,) = f.living_picks(sh)
    with refused("ck_dispatch_shipment_departure_facts"):
        f.step(sh, by, "DISPATCHED", dispatched_by=user(), dispatched_at=Now())
    now, matched = datetime.now(ZoneInfo("UTC")), _fresh(sh).document_matched_at
    for wrong_time in (
        now + timedelta(minutes=5),
        matched - timedelta(microseconds=1),
        datetime(2001, 1, 1, tzinfo=UTC),
    ):
        with refused("ck_dispatch_shipment_departure_time"):
            f.step(sh, by, "DISPATCHED", dispatched_by=by, dispatched_at=wrong_time)
    with refused("ck_fg_stock_ledger_dispatch_fits"):  # not before the step
        f.dispatch_entry(row, by)

    def leave() -> None:
        f.step(sh, by, "DISPATCHED", dispatched_by=by, dispatched_at=Now())

    with refused("ck_dispatch_shipment_posted"):
        leave()
    other = f.location()
    wrong: list[dict[str, Any]] = [
        {"qty": 3},
        {"from_location": other},
        {"recorded_by": user()},
        {"shipment_line": _line(f.shipment_for(w.line, 1))},
        {"pick_id": uuid.uuid4()},
    ]
    for over in wrong:
        with refused("ck_fg_stock_ledger_dispatch_fits"):
            leave()
            given = {"from_location": row.location, "shipment_line": row.shipment_line, "qty": 4}
            given |= {"recorded_by": by} | ({} if "pick_id" in over else {"pick": row}) | over
            f.entry("DISPATCH", w.rec, given.pop("qty"), **given)
    f.depart(sh, by)
    with refused("uq_fg_stock_ledger_pick_once"):  # INV-09-06: once
        f.dispatch_entry(row, by)


def _matched_earlier(sh: DispatchShipment, at: datetime) -> None:
    """TEST-ONLY: a match of an earlier day."""
    _triggers_off("dispatch_shipment")
    _set(sh, document_matched_at=at)
    p.settle()
    _raw("ALTER TABLE public.dispatch_shipment ENABLE TRIGGER USER")


def test_a_departure_entered_late_keeps_its_real_time_and_says_why(w: World) -> None:
    """REV-0979: left at 23:50, entered after midnight."""
    sh, by, now = w.picked(4), user(), datetime.now(ZoneInfo("Asia/Tehran"))
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    left = midnight - timedelta(minutes=10)

    def leave(at: Any, **over: Any) -> None:
        f.step(sh, by, "DISPATCHED", dispatched_by=by, dispatched_at=at, **over)
        for row in f.living_picks(sh):
            f.dispatch_entry(row, by)
        f.follow_status(w.serial, by)

    for reason in (f.REASON, None):  # yesterday, but before the match
        with refused("ck_dispatch_shipment_departure_time"):
            leave(left, late_entry_reason=reason)
    _matched_earlier(sh, left - timedelta(1))
    with refused("ck_dispatch_shipment_late_entry_reasoned"):
        leave(left)
    with refused("ck_dispatch_shipment_late_entry_reasoned"):  # the last moment of yesterday
        leave(midnight - timedelta(microseconds=1))
    for text in ("", "xx", " spaced "):
        with refused("ck_dispatch_shipment_late_entry_reason"):
            leave(left, late_entry_reason=text)
    with refused("ck_dispatch_shipment_departure_time"):  # a reason opens neither the future
        leave(now + timedelta(minutes=5), late_entry_reason=f.REASON)
    with refused("ck_dispatch_shipment_departure_time"):  # nor the time before the match
        leave(left - timedelta(1, seconds=1), late_entry_reason=f.REASON)
    with refused("ck_dispatch_shipment_"):  # written with the departure only
        _set(sh, late_entry_reason=f.REASON)
    with refused("ck_dispatch_shipment_"):
        f.step(sh, by, "DRAFT", reopen_reason=f.REASON, late_entry_reason=f.REASON)
    with undone():  # the first moment of today is not late
        leave(max(midnight, left))
    with undone():  # a reason on the same day does no harm
        leave(Now(), late_entry_reason=f.REASON)
    leave(left, late_entry_reason=f.REASON)
    p.settle()
    sh = _fresh(sh)
    entered = FgStockLedgerEntry.objects.get(kind="DISPATCH", shipment_line__shipment=sh)
    assert sh.dispatched_at == left and sh.dispatched_by == by == entered.recorded_by
    assert entered.recorded_at >= midnight  # when it was entered stays visible
    for change in ({"late_entry_reason": None}, {"dispatched_at": Now()}):
        with refused("ck_dispatch_shipment_step_columns"):
            _set(sh, **change)


def test_goods_that_left_never_come_back_by_a_state(w: World) -> None:
    sh = w.shipped(4)
    for state in ("DRAFT", "CANCELLED", "PICKED", "DOCUMENT_MATCHED"):
        with refused("ck_dispatch_shipment_"):
            f.step(sh, user(), state)
    (row,) = f.living_picks(sh)
    with refused("ck_dispatch_pick_freed_by_shipment"):
        _set(row, freed_at=Now())
    with refused("ck_dispatch_pick_matched_only"):
        f.pick_row(row.shipment_line, w.rec, w.loc, 1)


def test_the_permit_is_booked_with_the_departure() -> None:
    """INV-09-11, also when the order does not need the permit any more."""
    w = World("A+", "A", permit=True)
    sh, by = w.picked(4), user()
    (row,) = f.living_picks(sh)

    def leave(*uses: int, **over: Any) -> None:
        f.step(sh, by, "DISPATCHED", dispatched_by=by, dispatched_at=Now())
        f.dispatch_entry(row, by)
        for qty in uses:
            p.permit_entry(w.rec, qty, **{"shipment_line_id": row.shipment_line_id, **over})

    rule = "ck_dispatch_shipment_permit_booked"
    with refused(rule):
        leave()
    with refused(rule):
        leave(3)
    with refused(rule):  # of another line
        leave(4, shipment_line_id=uuid.uuid4())
    with refused(rule):
        _order(w, required_quality_requirement="A")
        leave()
    with refused("ck_dispatch_pick_grade"):  # the permit has ended
        _triggers_off("quality_deviation_permit")
        past = datetime.now(ZoneInfo("UTC")) - timedelta(hours=1)
        QualityDeviationPermit.objects.filter(serial=w.serial).update(valid_to=past)
        f.depart(sh, by)
    f.depart(sh, by)


# ======================================================================================== results and proof
def _result(sh: DispatchShipment, by: User | None = None, **cols: Any) -> None:
    _set(_line(sh), by or user(), **cols)


def test_results_only_grow_and_nothing_else_changes(w: World) -> None:
    sh = w.shipped(4)
    f.deliver(sh, received=2)
    for change in ({"qty": 5}, {"line_no": 2}, {"document_line": None}):
        with refused("ck_dispatch_shipment_line_only_results"):
            _result(sh, **change)
    with refused("ck_dispatch_shipment_line_results_grow"):
        _result(sh, received_qty=1)
    with refused("ck_dispatch_shipment_line_results_within_qty"):
        _result(sh, received_qty=5)
    f.deliver(sh, received=2)
    assert _fresh(sh).state == "CUSTOMER_RECEIVED" and _facts(w) == (0, 4, 0)
    with refused("ck_dispatch_shipment_line_"):  # nothing is still on the way
        _result(sh, lost_qty=1)


def _numbers(sh: DispatchShipment) -> tuple[str, int, int, int]:
    sl = _line(sh)
    return _fresh(sh).state, sl.received_qty, sl.refused_qty, sl.lost_qty


def test_the_edges_of_a_correction_are_those_of_the_rules() -> None:
    mine = {tuple(e.split(">")) for e in GUARDS.CORRECTION_EDGES}
    assert mine == {(str(a), str(b)) for a, b in CORRECTION_EDGES}
    assert not any(SHIPMENT_MACHINE.can(a, b) for a, b in CORRECTION_EDGES)


def test_a_corrected_result_supersedes_the_proof_and_keeps_the_old_numbers(w: World) -> None:
    """N9-14. The states, the closeout and the drawn quantity stay exact at every step."""
    sh, by = w.shipped(10), user()
    line = str(_line(sh).pk)
    f.deliver(sh, received=10)
    assert _numbers(sh) == ("CUSTOMER_RECEIVED", 10, 0, 0)
    f.correct(sh, received=7, by=by)  # three pieces are on the way again
    assert _numbers(sh) == ("DISPATCHED", 7, 0, 0) and _facts(w) == (3, 7, 0)
    f.correct(sh, received=7, lost=3)
    assert _numbers(sh) == ("RETURN_PENDING", 7, 0, 3)
    f.correct(sh, received=9)
    assert _numbers(sh) == ("DISPATCHED", 9, 0, 0)
    refusal = f.correct(sh, received=7, refused=3)
    assert _numbers(sh) == ("RETURN_PENDING", 7, 3, 0) and refusal is not None
    f.correct(sh, received=8, refused=2)
    assert _fresh(refusal).state == "CANCELLED"
    f.correct(sh, received=10)
    assert _numbers(sh) == ("CUSTOMER_RECEIVED", 10, 0, 0)
    assert [x[1:] for x in _history(w)] == [
        ("CLOSE", "DISPATCHED"),
        ("REOPEN", "GOODS_LOST"),
        ("CLOSE", "RESULT_CORRECTED"),
        ("REOPEN", "GOODS_REFUSED"),
        ("CLOSE", "RESULT_CORRECTED"),
    ]
    assert _fresh(w.dl).drawn_qty == 10  # no correction gives the document anything back
    proofs = list(DispatchDeliveryProof.objects.filter(shipment=sh).order_by("created_at"))
    old = [tuple((x.results_when_superseded or [{}])[0].values()) for x in proofs[:-1]]
    keys = {"shipment_line_id", "received_qty", "refused_qty", "lost_qty"}
    assert all(set((x.results_when_superseded or [{}])[0]) == keys for x in proofs[:-1])
    told = [(10, 0, 0), (7, 0, 0), (7, 0, 3), (9, 0, 0), (7, 3, 0), (8, 2, 0)]
    assert [set(map(str, x)) for x in old] == [{line, *map(str, t)} for t in told]
    assert proofs[-1].results_when_superseded is None and proofs[0].correction_reason is None
    assert proofs[1].created_by == by and proofs[1].correction_reason == f.REASON
    f.reconcile(sh)
    with refused("ck_dispatch_delivery_proof_after_departure"):  # reconciled is final
        f.correct(sh, received=9)


def test_a_result_falls_only_with_the_proof_that_corrects_it(w: World) -> None:
    sh, by = w.shipped(4), user()
    with refused("ck_dispatch_delivery_proof_corrects"):  # nothing to correct yet
        f.proof(sh, by, correction_reason=f.REASON)
    f.deliver(sh, received=3)
    rule = "ck_dispatch_shipment_line_results_grow"
    with refused(rule):
        f.proof(sh, by)  # a new proof without a reason corrects nothing
        _result(sh, by, received_qty=1)
    with refused(rule):  # somebody else's correction
        f.proof(sh, by, correction_reason=f.REASON)
        _result(sh, user(), received_qty=1)
    for reason in ("", "xx"):
        with refused("ck_dispatch_delivery_proof_correction_reason"):
            f.proof(sh, by, correction_reason=reason)
    with refused("ck_dispatch_delivery_proof_results_by_database"):
        f.proof(sh, by, results_when_superseded=[])
    f.correct(sh, received=2, by=by)
    one = DispatchDeliveryProof.objects.get(shipment=sh, superseded_at=None)
    with refused("immutable"):
        _set(one, correction_reason=None)
    with refused("immutable"):
        _set(one, created_at=Now())
    _set(one, results_when_superseded=[1])
    assert _fresh(one).results_when_superseded is None  # nobody writes it by hand
    f.deliver(sh, received=2)
    done = DispatchDeliveryProof.objects.get(pk=one.pk).results_when_superseded
    assert done is not None and done[0]["received_qty"] == 2
    _set(one, results_when_superseded=None)
    assert _fresh(one).results_when_superseded == done
    assert _numbers(sh)[0] == "CUSTOMER_RECEIVED"
    with refused("ck_dispatch_shipment_line_"):  # accepted by the customer, no correction
        _result(sh, by, received_qty=1)


def _older_proof(sh: DispatchShipment) -> None:
    """TEST-ONLY: as if this transaction had begun after the valid proof (a test is one transaction)."""
    _triggers_off("dispatch_delivery_proof")
    one = DispatchDeliveryProof.objects.get(shipment=sh, superseded_at=None)
    _set(one, created_at=datetime.now(UTC) - timedelta(hours=1))
    p.settle()
    _raw("ALTER TABLE public.dispatch_delivery_proof ENABLE TRIGGER USER")


def test_the_proof_of_an_earlier_transaction_corrects_nothing(w: World) -> None:
    """The time of a proof is written by the database, so a later one cannot be claimed."""
    sh, by = w.shipped(4), user()
    f.deliver(sh, received=3)
    f.correct(sh, received=2, by=by)
    _older_proof(sh)
    with refused("ck_dispatch_shipment_line_results_grow"):
        _result(sh, by, received_qty=1)
    future = datetime.now(UTC) + timedelta(hours=1)
    claimed = f.proof(sh, by, created_at=future)
    assert _fresh(claimed).created_at < future


def test_a_correction_never_falls_below_what_a_return_uses(w: World) -> None:
    sh = w.shipped(8)
    refusal = f.deliver(sh, received=4, refused=1)
    assert refusal is not None
    wrong = f.authorize("DISPATCH_ENTRY_ERROR", _line(sh), 1)
    f.count_back(wrong, 1)
    back = f.authorize("AFTER_ACCEPTANCE", _line(sh), 2)
    rule = "ck_dispatch_shipment_line_used_by_return"
    with refused(rule):  # authorised, not counted yet
        f.correct(sh, received=1, refused=1)
    f.count_back(back, 1)
    with refused(rule):  # one was counted
        f.correct(sh, received=0, refused=1)
    drawn = _fresh(w.dl).drawn_qty
    f.correct(sh, received=1, refused=1)
    f.correct(sh, received=1)  # the refusal is taken back, the counted wrong departure stays in refused_qty
    assert _numbers(sh) == ("RETURN_PENDING", 1, 1, 0) and _fresh(w.dl).drawn_qty == drawn == 7
    by = user()
    with refused(rule):
        f.proof(sh, by, correction_reason=f.REASON)
        _result(sh, by, refused_qty=0)
    f.correct(sh, received=1, refused=2)
    open_refusal = DispatchReturn.objects.get(origin="REFUSED", state="AUTHORIZED")
    f.count_back(open_refusal, 1)
    with refused(rule):  # counted goods are here, whatever the customer says
        f.correct(sh, received=1)


def test_refused_goods_are_cancelled_only_by_a_correction(w: World) -> None:
    sh = w.shipped(4)
    refusal = f.deliver(sh, refused=2)
    assert refusal is not None
    with refused("ck_dispatch_return_refusal_corrected"):
        f.cancel_return(refusal)
    by = user()
    with refused("ck_dispatch_return_refusal_corrected"):  # a proof that corrects nothing
        f.proof(sh, by)
        f.cancel_return(refusal, by)
    with refused("ck_dispatch_shipment_line_refused_returned"):  # the line follows its returns
        f.proof(sh, by, correction_reason=f.REASON)
        f.cancel_return(refusal, by)


def test_the_state_follows_a_correction(w: World) -> None:
    sh, by = w.shipped(4), user()
    f.deliver(sh, received=2, lost=2)

    def corrected(**cols: int) -> None:
        f.proof(sh, by, correction_reason=f.REASON)
        _result(sh, by, **cols)

    with refused("ck_dispatch_shipment_state_follows"):  # nothing is lost any more
        corrected(lost_qty=0)
    for state in ("DISPATCHED", "CUSTOMER_RECEIVED"):
        with refused("ck_dispatch_shipment_back_by_correction"):
            f.step(sh, by, state)
    with refused("ck_dispatch_shipment_all_received"):
        corrected(lost_qty=0)
        f.step(sh, by, "CUSTOMER_RECEIVED")
    with refused("ck_dispatch_shipment_state_follows"):  # one is still lost
        corrected(lost_qty=1)
        f.step(sh, by, "DISPATCHED")
    for over in ({"dispatched_at": Now()}, {"dispatched_by": user()}, {"late_entry_reason": f.REASON}):
        with refused("ck_dispatch_shipment_departure_kept"):
            corrected(lost_qty=0)
            f.step(sh, by, "DISPATCHED", **over)
    f.correct(sh, received=4)
    with refused("ck_dispatch_shipment_state_follows"):  # not everything is accepted any more
        corrected(received_qty=3)
    _older_proof(sh)
    r = f.authorize("AFTER_ACCEPTANCE", _line(sh), 1)
    f.cancel_return(r)  # a cancelled return leaves the state, as before
    assert _numbers(sh) == ("RETURN_PENDING", 4, 0, 0)


def test_a_correction_does_not_ship_twice_what_was_replaced(w: World) -> None:
    """INV-09-05: the lost pieces were owed again and their replacement is planned."""
    sh = w.shipped(10)
    f.deliver(sh, received=8, lost=2)
    plan = f.shipment_for(w.line, 2)
    with refused("ck_dispatch_shipment_line_replaced"):
        f.correct(sh, received=9, lost=1)
    f.correct(sh, received=7, lost=3)  # still less has arrived: nothing is in the way
    f.cancel(plan)
    f.correct(sh, received=10)
    assert _facts(w) == (0, 10, 0)


def test_a_corrected_closing_names_its_cause(w: World) -> None:
    sh, by = w.shipped(10), user()
    f.deliver(sh, received=8, lost=2, by=by)

    def corrected(who: User, cause: str) -> None:
        f.proof(sh, by, correction_reason=f.REASON)
        _result(sh, by, lost_qty=0)
        f.step(sh, by, "DISPATCHED")
        f.closeout(w.serial, "CLOSE", cause, who)
        f.follow_status(w.serial, by)

    left_by = _fresh(sh).dispatched_by
    for who, cause in ((user(), "RESULT_CORRECTED"), (by, "DISPATCHED"), (left_by, "DISPATCHED")):
        with refused("ck_dispatch_serial_closeout_caused"):
            corrected(who, cause)
    with undone():
        corrected(by, "RESULT_CORRECTED")
    with refused("ck_dispatch_serial_closeout_caused"):  # who sent the goods corrects: still no departure
        f.proof(sh, left_by, correction_reason=f.REASON)
        _result(sh, left_by, lost_qty=0)
        f.step(sh, left_by, "DISPATCHED")
        f.closeout(w.serial, "CLOSE", "DISPATCHED", left_by)


def test_the_state_follows_the_results(w: World) -> None:
    sh, by = w.shipped(4), user()
    f.proof(sh)
    with refused("ck_dispatch_shipment_state_follows"):
        _result(sh, received_qty=4)
    with refused("ck_dispatch_shipment_state_follows"):
        _result(sh, lost_qty=1)
    with refused("ck_dispatch_shipment_all_received"):
        f.step(sh, by, "CUSTOMER_RECEIVED")
    with refused("ck_dispatch_shipment_return_exists"):
        f.step(sh, by, "RETURN_PENDING")
    with refused("ck_dispatch_shipment_line_refused_returned"):  # refused pieces have a return
        _result(sh, refused_qty=1)
    f.deliver(sh, received=3)
    f.deliver(sh, lost=1)
    assert _fresh(sh).state == "RETURN_PENDING" and _facts(w) == (0, 3, 0)
    f.reconcile(sh)


def test_a_shipment_is_reconciled_when_every_piece_is_accounted_for(w: World) -> None:
    sh = w.shipped(4)
    back = f.deliver(sh, received=2, refused=1)
    assert back is not None
    with refused("ck_dispatch_shipment_accounted"):
        f.reconcile(sh)
    f.deliver(sh, received=1)
    with refused("ck_dispatch_shipment_no_open_return"):
        f.reconcile(sh)
    f.count_back(back, 0)
    f.reconcile(sh)
    with refused("terminal_immutable"):
        _set(sh, planned_date=None)
    full = w.shipped(2)
    f.deliver(full, received=2)
    f.reconcile(full)


def test_what_the_customer_said_has_a_proof(w: World) -> None:
    sh, by = w.shipped(4), user()
    with refused("ck_dispatch_shipment_proof"):
        _result(sh, received_qty=1)
    with refused("ck_dispatch_shipment_proof"):
        _result(sh, lost_qty=1)
        f.step(sh, by, "RETURN_PENDING")
    with refused("ck_dispatch_shipment_proof"):
        _result(sh, refused_qty=1)
        f.goods_return("REFUSED", 1, by, shipment_line=_line(sh))
        f.step(sh, by, "RETURN_PENDING")
    f.deliver(sh, received=1)
    one = DispatchDeliveryProof.objects.get(shipment=sh)
    with refused("ck_dispatch_shipment_proof"):  # taken away without a new one
        _set(one, superseded_at=Now())
    f.proof(sh)
    with refused("ck_dispatch_delivery_proof_superseded_once"):
        _set(one, superseded_at=None)


def test_a_proof_row(w: World) -> None:
    by = user()
    today = datetime.now(ZoneInfo("Asia/Tehran")).date()
    with refused("ck_dispatch_delivery_proof_after_departure"):
        f.proof(w.picked(1), received_on=today)
    sh = w.shipped(3)
    with refused("ck_dispatch_delivery_proof_after_departure"):  # a new one is valid
        f.proof(sh, superseded_at=Now())
    for day in (today - timedelta(1), today + timedelta(1)):
        with refused("ck_dispatch_delivery_proof_day"):
            f.proof(sh, received_on=day)
    for rev in (f8.clean_file(by, clean=False, sensitivity="S2"), f8.clean_file(by, sensitivity="S1")):
        with refused("ck_dispatch_delivery_proof_file"):
            f.proof(sh, document_revision=rev)
    for name in ("SYN", "", " S*"):
        with refused("ck_dispatch_delivery_proof_receiver_masked"):
            f.proof(sh, receiver_name_masked=name)
    with refused("ck_dispatch_delivery_proof_creator_named"):
        DispatchDeliveryProof.objects.create(shipment=sh, received_on=today)
    f.proof(sh, document_revision=f8.clean_file(by, sensitivity="S2"), receiver_name_masked="S*")
    with refused("uq_dispatch_delivery_proof_valid"):
        DispatchDeliveryProof.objects.create(shipment=sh, received_on=today, created_by=by)
    f.deliver(sh, received=3)
    f.reconcile(sh)
    with refused("ck_dispatch_delivery_proof_after_departure"):
        f.proof(sh)


# ======================================================================================== returns: the row
def test_a_return_row(w: World) -> None:
    sh, by = w.shipped(4), user()
    f.deliver(sh, received=4)
    sl = _line(sh)
    receipt = FgReceipt.objects.get(qc_release=w.rec)
    rows: tuple[tuple[dict[str, Any], str], ...] = (
        ({"receipt": receipt}, "ck_dispatch_return_origin_reference"),
        ({"qty": 0}, "ck_dispatch_return_qty_pos"),
        ({"reason": "x"}, "ck_dispatch_return_reason"),
        ({"return_no": " S"}, "ck_dispatch_return_no"),
        ({"created_by": user()}, "ck_dispatch_return_authorized_by_creator"),
        ({"state": "CLOSED"}, "ck_dispatch_return_lifecycle"),
        ({"cancel_reason": f.REASON}, "ck_dispatch_return_cancelled"),
        ({"counted_qty": 1}, "ck_dispatch_return_counted"),
    )
    for over, rule in rows:
        with refused(rule):
            f.goods_return(
                over.pop("origin", "AFTER_ACCEPTANCE"), over.pop("qty", 1), by, shipment_line=sl, **over
            )
    with refused("ck_dispatch_return_origin"):
        _triggers_off("dispatch_return")
        f.goods_return("GIFT", 1, by, shipment_line=sl)
    r = f.authorize("AFTER_ACCEPTANCE", sl, 2)
    with refused("uq_dispatch_return_no"):
        f.goods_return("AFTER_ACCEPTANCE", 1, by, shipment_line=sl, return_no=r.return_no)
    with refused("ck_dispatch_return_step_columns"):
        _set(r, counted_qty=1, received_by=by, received_at=Now())
    with refused("ck_dispatch_return_counter_is_actor"):
        f.step(r, by, "RECEIVED_IN_QUARANTINE", counted_qty=1, received_by=user(), received_at=Now())
    for qty in (3, -1):
        with refused("ck_dispatch_return_counted_within_qty"):
            f.step(r, by, "RECEIVED_IN_QUARANTINE", counted_qty=qty, received_by=by, received_at=Now())
    with refused("ck_dispatch_return_lifecycle"):
        f.step(r, by, "REINSPECTED")


def test_goods_come_back_only_from_a_line_that_has_left(w: World) -> None:
    by = user()
    rule = "ck_dispatch_return_of_departed_line"
    for sh in (f.shipment_for(w.line, 1), w.picked(1)):
        with refused(rule):
            f.goods_return("DISPATCH_ENTRY_ERROR", 1, by, shipment_line=_line(sh))
    left = w.shipped(2)
    with refused(rule):
        stranger = f.order_lines()[0].serial
        f.goods_return("DISPATCH_ENTRY_ERROR", 1, by, shipment_line=_line(left), serial=stranger)
    f.authorize("DISPATCH_ENTRY_ERROR", _line(left), 1)


def test_the_limit_of_every_origin(w: World) -> None:
    rule = "ck_dispatch_return_within_line"
    sh, by = w.shipped(6), user()
    sl = _line(sh)
    with refused(rule):
        f.authorize("AFTER_ACCEPTANCE", sl, 1)  # nothing accepted yet
    with refused(rule):
        f.goods_return("REFUSED", 1, by, shipment_line=sl)  # nothing refused
    f.deliver(sh, received=2, refused=1)
    with refused(rule):  # the refused piece has its return
        f.goods_return("REFUSED", 1, by, shipment_line=sl)
    with refused(rule):  # 3 are still on the way
        f.authorize("DISPATCH_ENTRY_ERROR", sl, 4)
    wrong = f.authorize("DISPATCH_ENTRY_ERROR", sl, 3)
    with refused(rule):
        f.authorize("DISPATCH_ENTRY_ERROR", sl, 1)
    with refused("ck_dispatch_shipment_line_waits_for_count"):
        f.deliver(sh, received=1)
    f.count_back(wrong, 1)
    assert (_fresh(_line(sh)).refused_qty, _facts(w)) == (2, (2, 2, 2))
    with refused(rule):  # what was counted is no refusal of the customer
        f.goods_return("REFUSED", 1, by, shipment_line=sl)
    f.authorize("DISPATCH_ENTRY_ERROR", sl, 2)
    one = f.authorize("AFTER_ACCEPTANCE", sl, 1)
    with refused(rule):
        f.authorize("AFTER_ACCEPTANCE", sl, 2)
    f.cancel_return(one)  # it never came, so it can be asked for again
    two = f.authorize("AFTER_ACCEPTANCE", sl, 2)
    f.count_back(two, 1)  # the customer kept the other one
    f.authorize("AFTER_ACCEPTANCE", sl, 1)
    with refused(rule):
        f.authorize("AFTER_ACCEPTANCE", sl, 1)


def test_only_a_return_after_acceptance_is_cancelled(w: World) -> None:
    sh = w.shipped(4)
    f.deliver(sh, received=2)
    wrong = f.authorize("DISPATCH_ENTRY_ERROR", _line(sh), 1)
    with refused("ck_dispatch_return_cancel_origin"):
        f.cancel_return(wrong)
    r = f.authorize("AFTER_ACCEPTANCE", _line(sh), 1)
    for reason in (None, "x"):
        with refused("ck_dispatch_return_cancel"):
            f.step(r, user(), "CANCELLED", cancel_reason=reason)
    f.cancel_return(r)
    with refused("terminal_immutable"):
        _set(r, state="AUTHORIZED")


# ======================================================================================== returns: the count
def test_a_count_is_whole(w: World) -> None:
    """Into quarantine and to QC, in one transaction (INV-09-10)."""
    sh, by = w.shipped(4), user()
    r = f.authorize("DISPATCH_ENTRY_ERROR", _line(sh), 3)
    place = f.location(kind="QUARANTINE")

    def step() -> None:
        f.step(r, by, "RECEIVED_IN_QUARANTINE", counted_qty=2, received_by=by, received_at=Now())

    def goods(qty: int = 2, **over: Any) -> None:
        given = {"serial": r.serial, "to_location": place, "goods_return": r, "recorded_by": by, **over}
        f.entry("RETURN_IN", None, qty, **given)

    def ask(qty: int = 2, records: list[Any] | None = None, **over: Any) -> None:
        n = f.noticed(r, records or [w.rec], by, received_quantity=2)
        f.requested(r, n, qty, by, **over)

    with refused("ck_fg_stock_ledger_return_in_fits"):  # not counted yet
        goods()
    for wrong in ({"qty": 1}, {"to_location": f.location()}, {"recorded_by": user()}):
        with refused("ck_fg_stock_ledger_return_in_fits"):
            step()
            goods(**wrong)
    with refused("ck_fg_stock_ledger_return_serial"):
        step()
        goods(serial=f.order_lines()[0].serial)
    with refused("ck_dispatch_return_in_quarantine"):
        step()
        ask()
    with refused("ck_dispatch_return_requested"):
        step()
        goods()
    for over in ({"qty": 1}, {"shipment_line_id": uuid.uuid4()}):
        with refused("ck_dispatch_return_requested"):
            step()
            goods()
            ask(**over)
    unsent, _place = w.more(1)
    with refused("ck_dispatch_return_requested"):  # a release that no piece of the line left with
        step()
        goods()
        ask(records=[w.rec, unsent])
    with refused("ck_dispatch_return_reinspected"):  # QC decides on what came back
        f.count_back(r, 2, place)
        f.step(r, user(), "CLOSED")
    f.count_back(r, 2, place)
    b = FgStockBalance.objects.get(goods_return=r)
    assert (b.qc_release_id, b.on_hand_qty, b.picked_qty, b.location_id) == (None, 2, 0, place.pk)
    with refused("ck_fg_stock_ledger_within_return"):
        goods(recorded_by=_fresh(r).received_by)
    with refused("uq_fg_stock_ledger_return_in_once"):
        _triggers_off("fg_stock_ledger")
        goods(recorded_by=_fresh(r).received_by)


def test_a_wrong_departure_gives_the_document_back(w: World) -> None:
    """DISCOVERY 6.3: only by what was counted; a real return needs a further document."""
    sh = w.shipped(10)
    assert (f.drawn(w.dl), _history(w)) == (10, [(1, "CLOSE", "DISPATCHED")])
    r = f.authorize("DISPATCH_ENTRY_ERROR", _line(sh), 5)
    assert f.drawn(w.dl) == 10
    f.count_back(r, 3)
    assert (f.drawn(w.dl), _fresh(_line(sh)).refused_qty, _facts(w)) == (7, 3, (7, 0, 1))
    f.deliver(sh, received=5, refused=2)
    assert f.drawn(w.dl) == 7
    f.matched_shipment(w.line, 3, w.dl)
    with refused("ck_dispatch_shipment_document_quantity"):
        f.match(f.shipment_for(w.line, 1), [w.dl])


def test_a_count_of_nothing_closes_the_return(w: World) -> None:
    sh = w.shipped(10)
    r = f.authorize("DISPATCH_ENTRY_ERROR", _line(sh), 2)
    assert _history(w)[-1] == (2, "REOPEN", "RETURN_OPENED")
    by = user()
    with refused("ck_dispatch_return_nothing_found"):
        f.step(r, by, "RECEIVED_IN_QUARANTINE", counted_qty=0, received_by=by, received_at=Now())
    f.count_back(r, 0)
    assert (r.state, _facts(w), _history(w)[-1]) == ("CLOSED", (10, 0, 0), (3, "CLOSE", "RETURN_CLOSED"))
    assert _fresh(sh).state == "RETURN_PENDING"
    f.deliver(sh, received=10)  # the pieces were with the customer
    f.reconcile(sh)


# ======================================================================================== returns: the close
def _counted(w: World, qty: int = 3) -> DispatchReturn:
    r = f.authorize("DISPATCH_ENTRY_ERROR", _line(w.shipped(4)), qty)
    return f.count_back(r, qty)


def _wait_for_qc(w: World, r: DispatchReturn) -> None:
    with refused("ck_dispatch_return_decided"):
        f.step(r, user(), "REINSPECTED")


def test_the_store_posts_what_qc_decided(w: World) -> None:
    """DEC-125, INV-09-10: part by part, Production first."""
    r, by = _counted(w), user()
    _wait_for_qc(w, r)
    with refused("ck_dispatch_return_outcome_reinspected"):
        f.outcome(r, "SCRAP", 3, by)
    f.reinspect(w.g, r, [("RELEASED", 2, w.rec, "A+"), ("SCRAP", 1, w.rec, None)])
    new = QualityReleaseRecord.objects.get(customer_return_id=r.pk)
    loc = f.location()
    good = {"new_qc_release": new, "to_location": loc}

    def close(released: int = 2, scrap: int = 1, booked: int = 1, who: User | None = None) -> list[Any]:
        if booked:
            f.to_production(w.g, r, "SCRAP", booked)
        out = [f.outcome(r, "RELEASED", released, who or by, **good)] if released else []
        out += [f.outcome(r, "SCRAP", scrap, who or by)] if scrap else []
        f.step(r, by, "CLOSED")
        return out

    lots: list[dict[str, Any]] = [
        {"released": 1},
        {"released": 0},
        {"released": 1, "scrap": 2},
        {"scrap": 0, "booked": 0},
    ]
    for parts in lots:
        with refused("ck_dispatch_return_as_decided"):
            close(**parts)
    with refused("ck_dispatch_return_booked_in_production"):
        close(booked=0)
    with refused("ck_dispatch_return_closer_is_actor"):
        close(who=user())
    with refused("ck_dispatch_return_outcome_posted"):
        close()
    with refused("ck_dispatch_return_outcome_posted"):  # an outcome alone
        f.outcome(r, "SCRAP", 1, by)
    with refused("ck_dispatch_return_outcome_qty_pos"):
        f.outcome(r, "SCRAP", 0, by)
    for kind, given in (("SCRAP", good), ("RELEASED", {}), ("RELEASED", {"new_qc_release": new})):
        with refused("ck_dispatch_return_outcome_released"):
            f.outcome(r, kind, 1, by, **given)
    with refused("ck_dispatch_return_outcome_disposition"):
        f.outcome(r, "GIFT", 1, by)
    wrong: list[dict[str, Any]] = [
        {"qty": 1},
        {"recorded_by": user()},
        {"to_location": f.location()},
        {"kind": "RETURN_REWORK", "to_location": None},
    ]
    for over in wrong:
        with refused("ck_fg_stock_ledger_outcome_fits"):
            f.outcome_entry(close()[0], **over)
    with refused("ck_fg_stock_ledger_outcome_fits"):  # not before the close
        f.outcome_entry(f.outcome(r, "RELEASED", 2, by, **good))
    f.close_return(w.g, r, loc, by)
    assert f.on_hand(new, loc) == 2
    assert FgStockBalance.objects.get(goods_return=r).on_hand_qty == 0
    again = DispatchReturnOutcome.objects.get(disposition="SCRAP")
    with refused("ck_fg_stock_ledger_within_return"):
        f.outcome_entry(again)
    with refused("uq_fg_stock_ledger_outcome_once"):
        _triggers_off("fg_stock_ledger")
        f.outcome_entry(again)
    with refused("terminal_immutable"):
        _set(r, state="REINSPECTED")


def test_released_goods_go_back_under_the_release_that_names_the_return(w: World) -> None:
    r, by = _counted(w), user()
    f.reinspect(w.g, r, [("RELEASED", 3, w.rec, "A+")])
    new = QualityReleaseRecord.objects.get(customer_return_id=r.pk)

    def close(release: QualityReleaseRecord, loc: FgLocation) -> None:
        o = f.outcome(r, "RELEASED", 3, by, new_qc_release=release, to_location=loc)
        f.step(r, by, "CLOSED")
        f.outcome_entry(o)

    with refused("ck_fg_stock_ledger_released_again"):
        close(w.rec, w.loc)
    with refused("ck_fg_stock_ledger_released_again"):
        p.hold(new)
        close(new, w.loc)
    with refused("ck_fg_stock_ledger_released_location"):
        close(new, f.location(kind="QUARANTINE"))
    quarantine = FgStockBalance.objects.get(goods_return=r).location
    close(new, w.loc)
    assert _rows("SELECT public.phase09_entered(%s)", [new.pk]) == [(3,)]
    with refused("ck_fg_stock_ledger_surplus_restores"):
        f.approve_count(f.counted(w.loc, new, 4))
    f.move(new, 2, w.loc, quarantine)  # now as goods of the release, beside the empty balance of the return
    assert (f.on_hand(new, w.loc), f.on_hand(new, quarantine)) == (1, 2)


def test_goods_of_a_return_are_outside_counts_and_moves(w: World) -> None:
    r = _counted(w)
    place = FgStockBalance.objects.get(goods_return=r).location
    with refused("ck_fg_stock_balance_on_hand_nonneg"):
        f.move(w.rec, 1, place, f.location())
    with refused("ck_fg_location_empty_to_retire"):
        f.step(place, user(), "RETIRED")
    for sql in (
        "qc_release_id = NULL, return_id = NULL",
        "qc_release_id = gen_random_uuid()",
        "picked_qty = 1",
    ):
        with refused("ck_fg_stock_balance_release_or_return"):
            _triggers_off("fg_stock_balance")
            _raw(f"UPDATE public.fg_stock_balance SET {sql} WHERE return_id IS NOT NULL")  # noqa: S608
    with refused("ck_fg_stock_balance_ledger_only"):
        _raw("UPDATE public.fg_stock_balance SET on_hand_qty = 1, updated_by_id = created_by_id")


def test_goods_left_with_another_release_than_they_come_back_under(w: World) -> None:
    """A line of two releases: QC gets both, the parts name the release that a piece left with."""
    more, place = w.more(2)
    sh = f.matched_shipment(w.line, 4, w.dl)
    f.depart(f.pick(sh, [(_line(sh), w.rec, w.loc, 2), (_line(sh), more, place, 2)]))
    r = f.count_back(f.authorize("DISPATCH_ENTRY_ERROR", _line(sh), 3), 3)
    f.reinspect(w.g, r, [("RELEASED", 2, w.rec, "A+"), ("RELEASED", 1, more, "A+")])
    assert [o.qty for o in f.close_return(w.g, r, w.loc)] == [2, 1]


def test_no_more_comes_back_under_a_release_than_left_under_it(w: World) -> None:
    """REV-0973: 3 left under one release and 1 under another."""
    more, place = w.more(2)
    sh = f.matched_shipment(w.line, 4, w.dl)
    f.depart(f.pick(sh, [(_line(sh), w.rec, w.loc, 3), (_line(sh), more, place, 1)]))
    first = f.count_back(f.authorize("DISPATCH_ENTRY_ERROR", _line(sh), 2), 2)
    rule = "ck_dispatch_return_within_release"
    with refused(rule):
        f.reinspect(w.g, first, [("RELEASED", 2, more, "A+")])
    f.reinspect(w.g, first, [("RELEASED", 1, w.rec, "A+"), ("SCRAP", 1, more, None)])
    second = f.count_back(f.authorize("DISPATCH_ENTRY_ERROR", _line(sh), 2), 2)
    with refused(rule):  # the only piece of the second release is back already
        f.reinspect(w.g, second, [("RELEASED", 1, w.rec, "A+"), ("RELEASED", 1, more, "A+")])
    f.close_return(w.g, first)
    with refused(rule):  # also after that return is closed
        f.reinspect(w.g, second, [("RELEASED", 1, w.rec, "A+"), ("RELEASED", 1, more, "A+")])
    f.reinspect(w.g, second, [("RELEASED", 2, w.rec, "A+")])


# ======================================================================================== wrong receipt
def test_a_wrong_receipt_comes_back_whole(w: World) -> None:
    second, other = w.more(5)
    receipt = FgReceipt.objects.get(qc_release=second)
    by = user()

    def back(**over: Any) -> DispatchReturn:
        given = {"receipt": receipt, "by": by, "qty": 5, **over}
        return f.goods_return("RECEIPT_ENTRY_ERROR", given.pop("qty"), given.pop("by"), **given)

    with refused("ck_dispatch_return_reversed_in_production"):
        back()
    f.unreceived_alone(w.g, receipt.pk)
    with refused("ck_dispatch_return_whole_receipt"):
        back(qty=4)
    with refused("ck_dispatch_return_by_other"):
        back(by=receipt.counted_by)
    with refused("ck_dispatch_return_serial"):
        back(serial=f.order_lines()[0].serial)
    with refused("ck_dispatch_return_taken_out"):
        back()

    def out(r: DispatchReturn, qty: int = 5, **over: Any) -> None:
        given = {"from_location": other, "goods_return": r, "receipt": receipt, "reason": f.REASON}
        f.entry("RECEIPT_RETURN", over.pop("rec", second), qty, **{**given, "recorded_by": by, **over})

    with refused("ck_dispatch_return_taken_out"):
        out(back(), 4)
    for wrong in ({"receipt": None}, {"recorded_by": user()}, {"rec": w.rec, "from_location": w.loc}):
        with refused("ck_fg_stock_ledger_sent_back_fits"):
            out(back(), **wrong)
    with refused("ck_dispatch_return_noticed"):
        out(back())
    notices: list[dict[str, Any]] = [
        {"received_quantity": 4},
        {"receipt_id": uuid.uuid4()},
        {"records": [w.rec]},
    ]
    for over in notices:
        with refused("ck_dispatch_return_noticed"):
            r = back()
            out(r)
            f.noticed(r, over.pop("records", [second]), by, **over)
    r = back()
    out(r)
    f.noticed(r, [second], by)
    p.settle()
    with refused("uq_dispatch_return_receipt_once"):
        _triggers_off("dispatch_return")
        back()
    with refused("ck_dispatch_return_counted_by_other"):
        f.count_back(r, 5, by=by)
    f.count_back(r, 5)
    f.reinspect(w.g, r, [("RELEASED", 3, second, "A+"), ("SCRAP", 2, second, None)])
    with refused("ck_fg_stock_ledger_booked_again"):  # Production takes the good part in again
        f.to_production(w.g, r, "SCRAP", 2)
        new = QualityReleaseRecord.objects.get(customer_return_id=r.pk)
        good = f.outcome(r, "RELEASED", 3, by, new_qc_release=new, to_location=other)
        f.outcome(r, "SCRAP", 2, by)
        f.step(r, by, "CLOSED")
        f.outcome_entry(good)
    f.close_return(w.g, r, other)
    assert not _history(w)  # nothing was shipped


def test_a_receipt_comes_back_only_while_its_goods_are_here(w: World) -> None:
    receipt = FgReceipt.objects.get(qc_release=w.rec)
    sh = w.picked(4)
    with refused("ck_dispatch_return_goods_in_stock"):
        f.send_receipt_back(w.g, receipt)
    f.reopen(sh)
    with undone():
        f.send_receipt_back(w.g, receipt)
    f.match(sh, [w.dl])
    f.depart(f.pick_all(sh, w.rec, w.loc))
    with refused("ck_dispatch_return_goods_in_stock"):
        f.send_receipt_back(w.g, receipt)


def test_the_only_receipt_stays_while_goods_of_the_release_are_out() -> None:
    """PHASE_08 would see nothing received and could withdraw the release."""
    w = World()
    rec = w.g.released(10)
    first = f.receive(w.g, rec, 6, location=w.loc)
    last = f.receive(w.g, rec, 4, location=w.loc)
    with undone():
        f.send_receipt_back(w.g, first)
        f.send_receipt_back(w.g, last)
    f.shipped(w.g, rec, w.loc, 4, w.dl)
    f.send_receipt_back(w.g, last)
    more = FgReceipt.objects.filter(qc_release=rec).exclude(pk=last.pk).get()
    assert more.pk == first.pk
    with refused("ck_dispatch_return_goods_in_stock"):
        f.send_receipt_back(w.g, first)


def test_found_goods_are_received_before_they_are_shipped_or_sent_back(w: World) -> None:
    """REV-0971: 6 of 10 received, 10 found. Whatever leaves the stock, QC and Production know it."""
    rec = w.g.released(10)
    f.receive(w.g, rec, 6, location=w.loc)
    c = f.counted(w.loc, rec, 10)
    with refused("ck_fg_stock_ledger_surplus_restores"):
        f.approve_count(c)
    f.decide_count(c, "REJECTED")
    f.receive(w.g, rec, 4, location=w.loc)
    with undone():  # shipped, accepted and all sent back
        sh = f.shipped(w.g, rec, w.loc, 10, w.dl)
        f.deliver(sh, received=10)
        f.count_back(f.authorize("AFTER_ACCEPTANCE", _line(sh), 10), 10)
    p.hold(rec)
    r = f.count_back(f.send_grade_back(rec), 10)
    assert r.counted_qty == 10


def test_goods_in_a_counted_return_keep_their_receipt(w: World) -> None:
    rec = w.g.released(10)
    f.receive(w.g, rec, 6, location=w.loc)
    four = f.receive(w.g, rec, 4, location=w.loc)
    sh = f.shipped(w.g, rec, w.loc, 3, w.dl)
    r = f.count_back(f.authorize("DISPATCH_ENTRY_ERROR", _line(sh), 1), 1)
    with refused("ck_dispatch_return_goods_waiting"):
        f.send_receipt_back(w.g, four)
    f.reinspect(w.g, r, [("RELEASED", 1, rec, "A+")])
    with refused("ck_dispatch_return_goods_waiting"):
        f.send_receipt_back(w.g, four)
    f.close_return(w.g, r)
    f.send_receipt_back(w.g, four)


def test_a_receipt_that_goes_back_closes_its_discrepancy(w: World) -> None:
    """DISCOVERY 7.4, REV9-38."""
    rec = w.g.released(10)
    r = f.receive(w.g, rec, 6, location=w.loc, final_count=True)
    d = FgReceiptDiscrepancy.objects.get(qc_release=rec)
    by = user()
    with refused("ck_dispatch_return_closes_discrepancy"):
        f.unreceived(w.g, r.pk)
        back = f.goods_return("RECEIPT_ENTRY_ERROR", 6, by, receipt=r)
        f.out_of_store(back, rec, by)
        f.noticed(back, [rec], by)
    with refused("ck_fg_receipt_discrepancy_returned"):
        f.resolve(d, resolution="RECEIPT_RETURNED")
    f.send_receipt_back(w.g, r)
    assert _fresh(d).resolution == "RECEIPT_RETURNED"
    entered = "SELECT public.phase09_entered(%s)"
    assert _rows(entered, [rec.pk]) == [(6,)]  # not counted yet
    f.count_back(DispatchReturn.objects.get(receipt=r), 4)
    assert _rows(entered, [rec.pk]) == [(4,)]  # the two were never there


def test_nothing_found_of_a_receipt_ends_its_notice(w: World) -> None:
    rec = w.g.released(5)
    r = f.send_receipt_back(w.g, f.receive(w.g, rec, 5, location=w.loc))
    by = user()
    with refused("ck_dispatch_return_nothing_found"):  # PHASE_08 would keep the release blocked for ever
        f.step(r, by, "RECEIVED_IN_QUARANTINE", counted_qty=0, received_by=by, received_at=Now())
        f.step(r, by, "CLOSED")
    f.count_back(r, 0)
    assert QualityReturnNotice.objects.get(return_id=r.pk).end_kind == "COUNT_ZERO"
    f.receive(w.g, rec, 5, location=w.loc)  # nothing ever was there, so all of it can still come


# ======================================================================================== wrong grade
def test_a_wrong_grade_takes_all_goods_of_the_held_release(w: World) -> None:
    """INV-09-14."""
    w.shipped(3)
    counter = FgReceipt.objects.get(qc_release=w.rec).counted_by
    with refused("ck_dispatch_return_release_held"):
        f.send_grade_back(w.rec)
    waiting = w.picked(2)
    h = p.hold(w.rec)
    with refused("ck_dispatch_return_whole_stock"):
        f.send_grade_back(w.rec)
    f.reopen(waiting)
    with refused("ck_dispatch_return_whole_stock"):
        f.goods_return("GRADE_ERROR", 6, user(), graded_release=w.rec)
    with refused("ck_dispatch_return_whole_stock"):  # QC sent one of them to scrap already
        p.blocked(h, 1)
        f.send_grade_back(w.rec)
    with refused("ck_dispatch_return_by_other"):
        f.send_grade_back(w.rec, counter)
    r = f.send_grade_back(w.rec)
    assert (r.qty, r.origin, f.on_hand(w.rec, w.loc), _facts(w)) == (7, "GRADE_ERROR", 0, (3, 0, 0))
    f.count_back(r, 7)
    assert not FgReceiptDiscrepancy.objects.exists()


def test_a_shortfall_of_a_wrong_grade_opens_a_discrepancy(w: World) -> None:
    p.hold(w.rec)
    r, by = f.send_grade_back(w.rec), user()

    def counted(**short: Any) -> None:
        f.step(r, by, "RECEIVED_IN_QUARANTINE", counted_qty=8, received_by=by, received_at=Now())
        place = f.location(kind="QUARANTINE")
        f.entry("RETURN_IN", None, 8, serial=r.serial, to_location=place, goods_return=r, recorded_by=by)
        f.requested(r, QualityReturnNotice.objects.get(return_id=r.pk), 8, by)
        if short:
            f.discrepancy(w.rec, by, goods_return=r, **{"released_qty": 10, "counted_qty": 8, **short})

    with refused("ck_dispatch_return_shortfall_open"):
        counted()
    for wrong in ({"released_qty": 9}, {"counted_qty": 7}, {"counted_by": user(), "created_by": None}):
        with refused("ck_fg_receipt_discrepancy_of_return"):
            counted(**wrong)
    counted(counted_qty=8)
    d = FgReceiptDiscrepancy.objects.get(goods_return=r)
    # neither fact is about this count, also when it would be true of the receipts
    for resolution, rule in (("GOODS_FOUND", "goods_found"), ("RECEIPT_RETURNED", "returned")):
        with refused(f"ck_fg_receipt_discrepancy_{rule}"):
            f.resolve(d, resolution=resolution)
    f.resolve(d)


def test_a_short_receipt_and_a_short_wrong_grade_stand_side_by_side(w: World) -> None:
    """REV-0976: received 6 of 10 as final, held, sent back, 5 found."""
    rec = w.g.released(10)
    f.receive(w.g, rec, 6, location=w.loc, final_count=True)
    of_receipt = FgReceiptDiscrepancy.objects.get(qc_release=rec)
    h = p.hold(rec)
    r = f.count_back(f.send_grade_back(rec), 5)
    assert FgReceiptDiscrepancy.objects.filter(qc_release=rec, state="OPEN").count() == 2
    of_grade = FgReceiptDiscrepancy.objects.get(goods_return=r)
    with refused("uq_fg_receipt_discrepancy_return"):
        f.discrepancy(rec, r.received_by, goods_return=r, released_qty=6, counted_qty=5)
    f.resolve(of_receipt)
    p.lift(h)
    with refused("ck_fg_receipt_shortfall_open"):  # the other one does not cover a new short receipt
        x = f.receipt_row(rec, f.book_production(w.g, rec, 1), 1, final_count=True)
        f.receipt_entry(x)
    f.resolve(of_grade)


def test_the_goods_of_a_wrong_grade_come_back_under_the_right_one() -> None:
    w = World("A", "A+")
    p.hold(w.rec)
    r = f.count_back(f.send_grade_back(w.rec), 10)
    f.reinspect(w.g, r, [("RELEASED", 8, w.rec, "A"), ("REWORK", 2, w.rec, None)])
    good, _again = f.close_return(w.g, r)
    assert good.new_qc_release is not None and good.new_qc_release.grade.code == "A"
    assert good.to_location is not None
    f.shipped(w.g, good.new_qc_release, good.to_location, 8, w.dl)
    assert _facts(w) == (8, 0, 0)


# ======================================================================================== blocked goods
def test_blocked_goods_leave_only_on_the_decision_of_qc(w: World) -> None:
    """INV-09-12."""
    h = p.hold(w.rec)
    b = p.blocked(h, 3, "REWORK")
    second, place = w.more(2)
    with refused("ck_fg_stock_ledger_issue_fits"):
        f.issue_blocked(b, w.loc, 1, kind="ISSUE_SCRAP")
    with refused("ck_fg_stock_ledger_issue_fits"):
        f.entry("ISSUE_REWORK", second, 1, from_location=place, blocked_disposition=b)
    with refused("ck_fg_stock_ledger_issue_fits"):
        f.issue_blocked(b, w.loc, 1, blocked_disposition=None)
    with refused("ck_fg_stock_ledger_issue_quantity"):
        f.issue_blocked(b, w.loc, 4)
    f.issue_blocked(b, w.loc, 2)
    with refused("ck_fg_stock_ledger_issue_quantity"):
        f.issue_blocked(b, w.loc, 2)
    f.issue_blocked(b, w.loc, 1)
    assert f.on_hand(w.rec, w.loc) == 7


def test_the_ended_rest_of_a_blocked_decision_is_free_again(w: World) -> None:
    """REV-1341 of PHASE_08: only what was posted out counts from then on."""
    h = p.hold(w.rec)
    b = p.blocked(h, 6, "SCRAP")
    f.issue_blocked(b, w.loc, 2)
    p.issue(b, 2)
    assert _rows("SELECT public.phase09_free_stock(%s)", [w.rec.pk]) == [(4,)]
    _set(b, state="ENDED", ended_by=user(), ended_at=Now(), end_reason=f.REASON)
    with refused("ck_fg_stock_ledger_issue_open"):
        f.issue_blocked(b, w.loc, 1)
    p.lift(h)
    assert _rows("SELECT public.phase09_free_stock(%s)", [w.rec.pk]) == [(8,)]
    f.depart(f.pick_all(w.matched(8), w.rec, w.loc))


# ======================================================================================== closeout
def test_the_closeout_repeats_the_facts(w: World) -> None:
    """INV-09-07: nobody closes by hand, and nobody forgets it."""
    rule = "ck_dispatch_serial_closeout"
    by = user()
    with refused(f"{rule}_true"):
        f.closeout(w.serial, "CLOSE", "DISPATCHED", by)  # nothing left yet
    sh = w.picked(10)
    (row,) = f.living_picks(sh)

    def leave() -> None:
        f.step(sh, by, "DISPATCHED", dispatched_by=by, dispatched_at=Now())
        f.dispatch_entry(row, by)

    with refused(f"{rule}_follows"):
        leave()
    with refused(f"{rule}_order"):
        leave()
        f.closeout(w.serial, "REOPEN", "GOODS_LOST", by)
    for seq in (0, 2):
        with refused(f"{rule}_order"):
            leave()
            f.closeout(w.serial, "CLOSE", "DISPATCHED", by, seq=seq)
    for col in ("ordered_qty", "in_transit_qty", "delivered_qty", "open_returns"):
        with refused(f"{rule}_facts"):
            leave()
            f.closeout(w.serial, "CLOSE", "DISPATCHED", by, **{col: 9})
    for action, cause in (("CLOSE", "GOODS_LOST"), ("REOPEN", "DISPATCHED"), ("CLOSE", "WISH")):
        with refused(f"{rule}_cause"):
            _triggers_off("dispatch_serial_closeout")
            f.closeout(w.serial, action, cause, by)
    for cause, who in (("RETURN_CANCELLED", by), ("RETURN_CLOSED", by), ("DISPATCHED", user())):
        with refused(f"{rule}_caused"):
            leave()
            f.closeout(w.serial, "CLOSE", cause, who)
    f.depart(sh, by)
    with refused(f"{rule}_order"):  # never twice
        f.closeout(w.serial, "CLOSE", "RETURN_CLOSED", by)
    with refused(f"{rule}_true"):
        f.closeout(w.serial, "REOPEN", "RETURN_OPENED", by)
    with refused(f"{rule}_follows"):  # a loss without the re-opening
        f.proof(sh)
        _result(sh, lost_qty=1)
        f.step(sh, by, "RETURN_PENDING")
    f.deliver(sh, received=9, lost=1)
    assert _history(w) == [(1, "CLOSE", "DISPATCHED"), (2, "REOPEN", "GOODS_LOST")]


def test_a_reopening_names_its_cause_and_person(w: World) -> None:
    rule = "ck_dispatch_serial_closeout_caused"
    sh, by = w.shipped(10), user()
    sl = _line(sh)

    def reopened(cause: str, who: User) -> None:
        f.closeout(w.serial, "REOPEN", cause, who)
        f.follow_status(w.serial, by)

    def opened() -> None:
        f.goods_return("DISPATCH_ENTRY_ERROR", 1, by, shipment_line=sl)
        f.step(sh, by, "RETURN_PENDING")

    for cause, who in (("GOODS_REFUSED", by), ("GOODS_LOST", by), ("RETURN_OPENED", user())):
        with refused(rule):
            opened()
            reopened(cause, who)

    def answered(**result: int) -> None:
        f.proof(sh, by)
        _result(sh, by, **result)
        if "refused_qty" in result:
            f.goods_return("REFUSED", 1, by, shipment_line=sl)
        f.step(sh, by, "RETURN_PENDING")

    for cause, who in (("RETURN_OPENED", by), ("GOODS_REFUSED", by), ("GOODS_LOST", user())):
        with refused(rule):
            answered(lost_qty=1)
            reopened(cause, who)
    for cause, who in (("RETURN_OPENED", by), ("GOODS_LOST", by), ("GOODS_REFUSED", user())):
        with refused(rule):
            answered(refused_qty=1)
            reopened(cause, who)
    with undone():  # a changed order quantity is not ours to prove
        opened()
        reopened("ORDER_QTY_CHANGED", user())
    with undone():
        answered(lost_qty=1)
        reopened("GOODS_LOST", by)
    with undone():
        answered(refused_qty=1)
        reopened("GOODS_REFUSED", by)
    f.authorize("DISPATCH_ENTRY_ERROR", sl, 1)


def test_a_cancelled_return_closes_the_serial_again(w: World) -> None:
    sh = w.shipped(10)
    f.deliver(sh, received=10)
    r = f.authorize("AFTER_ACCEPTANCE", _line(sh), 2)
    with refused("ck_dispatch_serial_closeout_follows"):
        f.step(r, user(), "CANCELLED", cancel_reason=f.REASON)
    f.cancel_return(r)
    assert [x[1:] for x in _history(w)] == [
        ("CLOSE", "DISPATCHED"),
        ("REOPEN", "RETURN_OPENED"),
        ("CLOSE", "RETURN_CANCELLED"),
    ]


def test_returned_goods_are_owed_again(w: World) -> None:
    """DISCOVERY 6.2: refused, lost and returned pieces can be planned a second time, nothing else."""
    sh = w.shipped(10)
    extra = f.document_for(w.line, 10)
    with refused("ck_dispatch_shipment_line_within_order"):
        f.shipment_for(w.line, 1)
    f.deliver(sh, received=8, lost=1, refused=1)
    r = f.authorize("AFTER_ACCEPTANCE", _line(sh), 2)
    with refused("ck_dispatch_shipment_line_within_order"):
        f.shipment_for(w.line, 3)  # the two are not counted yet
    f.count_back(r, 2)
    with refused("ck_dispatch_shipment_document_quantity"):  # its first document is used up for good
        f.matched_shipment(w.line, 1, w.dl)
    f.matched_shipment(w.line, 4, extra)
    with refused("ck_dispatch_shipment_line_within_order"):
        f.shipment_for(w.line, 1)
    assert QualityReturnReinspection.objects.filter(return_id=r.pk).count() == 1
    assert FgStockLedgerEntry.objects.filter(goods_return=r).count() == 1
