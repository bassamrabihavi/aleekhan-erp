"""PHASE_09 / 09.2 part A (WORK-AHEAD) schema contract: names, CHECK / UNIQUE / FK / trigger guards and
the empty seed. Synthetic data only (``phase09_factories``).

Acceptance touched at DB level (docs/discovery/PHASE_09_DISCOVERY.md): FG-01 (one document of 10 for shipments
of 3 and 7), FG-02 (a document is stored once and is evidence only), INV-09-05 as far as shipment plans go,
INV-09-06. The stock tables of part B1 are in ``test_phase09_stock_schema``, picks, departures and returns
(part B2) in ``test_phase09_delivery_schema``; here only that no later state is reached without them."""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from importlib import import_module
from typing import Any

import pytest
from django.apps import apps
from django.db import IntegrityError, connection, transaction
from django.db.models import F, ProtectedError
from django.db.models.functions import Now

from platform_core.commercial.models import CustomerOrder, CustomerOrderLine
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase09_factories as f
from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.devtools.phase01_factories import user
from platform_core.dispatch.models import (
    DispatchSalesDocument,
    DispatchSalesDocumentLine,
    DispatchShipment,
    DispatchShipmentLine,
    FgLocation,
    SalesDocumentState,
)
from platform_core.dispatch.rules import SHIPMENT_MACHINE, DocumentKey, ShipmentState
from platform_core.identity.models import Permission
from platform_core.tests import phase09_names as names

pytestmark = pytest.mark.django_db
GUARDS = import_module(f"platform_core.migrations.{names.GUARDS}")
SEED = import_module(f"platform_core.migrations.{names.ROLLBACK_GUARD}")
TABLES = list(names.CORE_TABLES)
# what a shipment without goods misses first on the way to a later state
LATER = {
    "PICKED": "ck_dispatch_shipment_order_released",
    "DISPATCHED": "ck_dispatch_shipment_order_released",
    "CUSTOMER_RECEIVED": "ck_dispatch_shipment_all_received",
    "RETURN_PENDING": "ck_dispatch_shipment_return_exists",
    "RECONCILED": "ck_dispatch_shipment_accounted",
}


@pytest.fixture(autouse=True)
def _catalogue() -> None:
    ensure_catalogue()
    f2.ensure_phase02_catalogue()


@contextmanager
def refused(rule: str) -> Iterator[None]:
    """The statement is refused naming ``rule`` (CHECK / trigger / UNIQUE; deferred rules at the end)."""
    with pytest.raises(IntegrityError) as exc, transaction.atomic():
        yield
        _commit_checks()
    assert rule in str(exc.value), str(exc.value)


def _commit_checks() -> None:
    """Run the deferred link rule now, as a COMMIT would."""
    with connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS public.trg_dispatch_shipment_line_link IMMEDIATE")
        cur.execute("SET CONSTRAINTS public.trg_dispatch_shipment_line_link DEFERRED")


def _rows(sql: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return list(cur.fetchall())


def _set(obj: Any, **cols: Any) -> None:
    """An edit by the author unless ``updated_by`` says otherwise."""
    cols.setdefault("updated_by", obj.created_by)
    type(obj).objects.filter(pk=obj.pk).update(**cols)


def _triggers_off(table: str, trigger: str = "USER") -> None:
    """TEST-ONLY: show the CHECK behind a trigger. Always inside ``refused`` or a rolled back savepoint."""
    with connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")  # no pending event may be left for the ALTER
        cur.execute("SET CONSTRAINTS ALL DEFERRED")
        cur.execute(f"ALTER TABLE public.{table} DISABLE TRIGGER {trigger}")


def _new_order_version(ln: CustomerOrderLine, **cols: Any) -> None:
    """What an applied PHASE_02 change does to the line (the caller rolls back: no version row)."""
    CustomerOrder.objects.filter(pk=ln.order_id).update(current_version=F("current_version") + 1)
    version = CustomerOrder.objects.get(pk=ln.order_id).current_version
    CustomerOrderLine.objects.filter(pk=ln.pk).update(order_version=version, **cols)


def _state(sh: DispatchShipment) -> str:
    return DispatchShipment.objects.get(pk=sh.pk).state


# ======================================================================================== structure
def test_tables_models_and_rollback_guard_agree() -> None:
    models = {m._meta.db_table for m in apps.get_models() if m.__module__ == "platform_core.dispatch.models"}
    tables = {
        r[0]
        for r in _rows(
            "SELECT tablename FROM pg_tables WHERE tablename LIKE 'dispatch\\_%%' OR tablename LIKE 'fg\\_%%'"
        )
    }
    # no pick, proof, return or closeout table exists yet
    assert models == set(TABLES) == set(SEED.DATA_TABLES) and tables == set(names.TABLES)
    assert len(TABLES) == 5


def test_names_follow_the_convention_and_no_name_was_truncated() -> None:
    prefix = {"c": "ck_", "f": "fk_", "u": "uq_", "t": "trg_"}
    cons = _rows(
        "SELECT c.conname, t.relname, c.contype FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE t.relname = ANY(%s)",
        [TABLES],
    )
    bad = [
        (t, n)
        for n, t, k in cons
        if not (str(n).endswith("_pkey") if k == "p" else str(n).startswith(prefix.get(str(k), "?")))
    ]
    idx = _rows(
        "SELECT ic.relname, t.relname FROM pg_index i JOIN pg_class ic ON ic.oid = i.indexrelid "
        "JOIN pg_class t ON t.oid = i.indrelid WHERE t.relname = ANY(%s) "
        "AND NOT EXISTS (SELECT 1 FROM pg_constraint c WHERE c.conindid = i.indexrelid)",
        [TABLES],
    )
    bad += [(t, n) for n, t in idx if not str(n).startswith(("ix_", "uq_"))]
    trg = _rows(
        "SELECT g.tgname, c.relname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
        "WHERE NOT g.tgisinternal AND c.relname = ANY(%s)",
        [TABLES],
    )
    bad += [(t, n) for n, t in trg if not str(n).startswith("trg_")]
    assert bad == []
    live = {r[0] for r in cons} | {r[0] for r in idx}
    declared = {
        c.name
        for m in apps.get_models()
        if m._meta.db_table in TABLES
        for c in [*m._meta.constraints, *m._meta.indexes]
    }
    assert declared - live == set()
    funcs = _rows("SELECT proname, proconfig, prosecdef FROM pg_proc WHERE proname LIKE 'phase09%%'")
    assert len(funcs) == 53 and all(r[1] == ["search_path=pg_catalog, pg_temp"] for r in funcs)
    assert not [r for r in funcs if r[2]]  # no SECURITY DEFINER


def test_every_fk_is_indexed_and_protect_quantities_are_integers_and_stamps_are_utc() -> None:
    fk = (
        "FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE c.contype = 'f' AND t.relname = ANY(%s)"
    )
    no_index = (
        "NOT EXISTS (SELECT 1 FROM pg_index i WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1])"
    )
    assert not _rows(f"SELECT t.relname, c.conname {fk} AND {no_index}", [TABLES])
    assert _rows(f"SELECT DISTINCT c.confdeltype {fk}", [TABLES]) == [("a",)]
    cols = _rows(
        "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = ANY(%s)", [TABLES]
    )
    assert {t for c, t in cols if "qty" in c} == {"integer"}
    assert {t for c, t in cols if c.endswith("_at")} == {"timestamp with time zone"}
    assert {t for c, t in cols if c in ("code", "document_no", "document_no_raw", "fiscal_year")} == {
        "character varying"
    }
    # INV-09-09: no price, address, telephone or receiver name
    private = re.compile(
        r"(^|_)(cost|price|tax|amount|bank|phone|mobile|email|address|contact|receiver)(_|$)"
    )
    assert not [c for c, _t in cols if private.search(c)]


def test_nothing_is_seeded_and_no_dispatch_permission_exists() -> None:
    for t in TABLES:
        assert _rows(f"SELECT count(*) FROM public.{t}") == [(0,)], t  # noqa: S608 - fixed table names
    for prefix in ("fg.", "dispatch."):
        assert not Permission.objects.filter(action__startswith=prefix).exists()


def test_every_row_and_every_change_name_a_person() -> None:
    """REV-0946."""
    (ln,) = f.order_lines()
    dl, sh = f.document_for(ln), f.shipment_for(ln)
    with refused("ck_fg_location_creator_named"):
        f.location(created_by=None)
    with refused("ck_dispatch_shipment_creator_named"):
        f.shipment(ln.order.customer, created_by=None)
    with refused("ck_dispatch_shipment_line_creator_named"):
        f.shipment_line(sh, ln, no=2, created_by=None)
    for row in (f.location(), dl.sales_document, dl, sh, f.sh_lines(sh)[0]):
        with refused(f"ck_{row._meta.db_table}_actor_named"):
            type(row).objects.filter(pk=row.pk).update(updated_by=None)


def test_no_hard_delete_and_row_version_moves() -> None:
    (ln,) = f.order_lines()
    dl, sh = f.document_for(ln), f.shipment_for(ln)
    for row in (f.location(), dl.sales_document, dl, sh):
        table = row._meta.db_table
        with refused("append-only"), connection.cursor() as cur:
            cur.execute(f"DELETE FROM public.{table} WHERE id = %s", [row.pk])  # noqa: S608 - fixed table names

    edits: list[tuple[Any, dict[str, Any]]] = [
        (f.location(), {"name_fa": "نام ساختگی دیگر"}),
        (dl.sales_document, {"document_no_raw": "syn-x"}),
        (dl, {"qty": 9}),
        (sh, {"planned_date": date(2030, 1, 2)}),
        (f.sh_lines(sh)[0], {"qty": 2}),
    ]
    assert {type(o)._meta.db_table for o, _c in edits} == set(TABLES)
    for obj, change in edits:
        _set(obj, **change)
        obj.refresh_from_db()
        assert obj.row_version == 2


@pytest.mark.parametrize("table", ["fg_location", "dispatch_sales_document", "dispatch_shipment"])
def test_identity_columns_never_change(table: str) -> None:
    (ln,) = f.order_lines()
    other = user()
    rows: dict[str, tuple[Any, dict[str, Any]]] = {
        "fg_location": (f.location(), {"code": "SYN-2", "kind": "QUARANTINE", "created_by": other}),
        "dispatch_sales_document": (
            f.document(ln.order.customer),
            {"source": "RAHKARAN_IMPORT", "entered_by": other, "created_by": other},
        ),
        "dispatch_shipment": (
            f.shipment(ln.order.customer),
            {"shipment_no": "SYN-2", "customer": f2.customer(), "created_by": other},
        ),
    }
    row, changes = rows[table]
    for col, value in changes.items():
        with refused("immutable_column"):
            _set(row, **{col: value, "updated_by": row.created_by})


def test_a_line_never_moves_to_another_document_or_shipment() -> None:
    (ln,) = f.order_lines()
    dl, sh = f.document_for(ln), f.shipment_for(ln)
    with refused("immutable_column"):
        _set(dl, sales_document=f.document(ln.order.customer, by=dl.created_by))
    with refused("immutable_column"):
        _set(f.sh_lines(sh)[0], shipment=f.shipment(ln.order.customer))


# ======================================================================================== locations
def test_location_rules() -> None:
    loc = f.location(code="SYN-A")
    with refused("uq_fg_location_code"):
        f.location(code="SYN-A")
    for bad, rule in (
        ({"code": " SYN"}, "ck_fg_location_code"),
        ({"code": ""}, "ck_fg_location_code"),
        ({"name_fa": ""}, "ck_fg_location_name"),
        ({"kind": "TRANSIT"}, "ck_fg_location_kind"),
        ({"status": "RETIRED"}, "ck_fg_location_lifecycle"),
    ):
        with refused(rule):
            f.location(**bad)
    with refused("ck_fg_location_status"):
        _triggers_off("fg_location")
        _set(loc, status="LOST")
    f.step(loc, user(), "RETIRED")
    with refused("terminal_immutable"):
        f.step(loc, user(), "ACTIVE")


# ======================================================================================== documents
def test_document_key_is_unique_and_stored_normalised() -> None:
    doc = f.document(document_no="AB-0012", document_no_raw="ab - ۰۰۱۲")
    with refused("uq_dispatch_sales_document_key"):  # FG-02: the same number is one record
        f.document(document_no="AB-0012", document_no_raw="AB-0012")
    f.document(document_no="AB-0012", fiscal_year="1301")  # the year is part of the key
    f.step(doc, user(), "CANCELLED", cancel_reason="syn wrong")  # a cancelled document frees its number
    doc = f.document(document_no="AB-0012", document_no_raw="AB-0012")
    with refused("uq_dispatch_sales_document_key"):
        f.document(document_no="AB-0012", document_no_raw="AB-0012")
    f.document(document_no="AB-12")  # leading zeros are reported, not guessed
    assert doc.state == "ENTERED"
    for raw in (
        "ab 12",
        "۱۲",
        "١٢",
        "a\u200cb",
        "12\u00a0",
        "x\u202b1",
        "\u064a1",
        "\u06491",
        "\u06431",
        "1\u20031",
        "1\u30001",
        "1\u001f2",
    ):
        with refused("ck_dispatch_sales_document_no_normalised"):
            f.document(document_no=raw, document_no_raw="syn")
        f.document(document_no=DocumentKey.of("1300", f"{raw}/{f._n()}").document_no, document_no_raw="syn")
    for bad, rule in (
        ({"document_no": ""}, "ck_dispatch_sales_document_no_normalised"),
        ({"document_no_raw": " x"}, "ck_dispatch_sales_document_no_raw"),
        ({"fiscal_year": "۱۳۰۰"}, "ck_dispatch_sales_document_year"),
        ({"fiscal_year": "130"}, "ck_dispatch_sales_document_year"),
        ({"source": "EMAIL"}, "ck_dispatch_sales_document_source"),
        ({"created_by": user()}, "ck_dispatch_sales_document_entered_by_creator"),
        ({"created_by": None}, "ck_dispatch_sales_document_entered_by_creator"),
    ):
        with refused(rule):
            f.document(**bad)


def test_document_states_are_those_of_the_contract_and_follow_the_edges() -> None:
    assert SalesDocumentState.values == ["ENTERED", "MATCHED", "CONFLICT", "CANCELLED"]
    by = user()
    for start in ("MATCHED", "CONFLICT", "CANCELLED"):
        with refused("ck_dispatch_sales_document_lifecycle"):
            f.document(state=start)
    doc = f.document()
    with refused("ck_dispatch_sales_document_matched_by_shipment"):  # nobody sets MATCHED by hand
        f.step(doc, by, "MATCHED", matched_by=by, matched_at=Now())
    with refused("ck_dispatch_sales_document_step_columns"):
        _set(doc, matched_by=by, matched_at=Now())
    with refused("ck_dispatch_sales_document_cancelled"):
        f.step(doc, by, "CANCELLED")
    with refused("ck_dispatch_sales_document_cancel_reason"):
        f.step(doc, by, "CANCELLED", cancel_reason="x")
    with refused("ck_dispatch_sales_document_actor_named"):
        f.step(doc, None, "CANCELLED", cancel_reason=f.REASON)
    f.step(doc, by, "CONFLICT")
    with refused("ck_dispatch_sales_document_lifecycle"):  # how a conflict is resolved is not decided
        f.step(doc, by, "ENTERED")
    f.cancel(doc)
    for change in ({"state": "ENTERED"}, {"cancel_reason": "دلیل دیگر"}):
        with refused("terminal_immutable"):
            _set(doc, **change)


def test_document_line_rules() -> None:
    ln, other = f.order_lines(2)
    doc = f.document(ln.order.customer)
    dl = f.document_line(doc, ln)
    f.document_line(doc, ln, no=2)  # the same serial twice is two lines
    for over, rule in (
        ({"no": 1}, "uq_dispatch_sales_document_line_no"),
        ({"no": 0}, "ck_dispatch_sales_document_line_no_pos"),
        ({"no": 3, "qty": 0}, "ck_dispatch_sales_document_line_qty_pos"),
        ({"no": 3, "drawn_qty": 1}, "ck_dispatch_sales_document_line_drawn_exact"),
        ({"no": 3, "created_by": user()}, "ck_dispatch_sales_document_line_author_only"),
        ({"no": 3, "created_by": None}, "ck_dispatch_sales_document_line_author_only"),
    ):
        with refused(rule):
            f.document_line(doc, other, **over)
    (stranger,) = f.order_lines()
    with refused("ck_dispatch_sales_document_line_customer"):
        f.document_line(doc, stranger, no=3)
    with refused("ck_dispatch_sales_document_line_customer"):
        _set(dl, serial_id=stranger.serial_id)
    with refused("ck_dispatch_sales_document_line_customer"):
        _set(doc, customer=stranger.order.customer)
    for value in (1, -1):
        with refused("ck_dispatch_sales_document_line_drawn_exact"):
            _set(dl, drawn_qty=value)


def test_only_the_author_corrects_an_entered_document() -> None:
    (ln,) = f.order_lines()
    dl = f.document_for(ln)
    doc = dl.sales_document
    other = user()
    with refused("ck_dispatch_sales_document_author_only"):
        _set(doc, document_no="SYN-9", updated_by=other)
    with refused("ck_dispatch_sales_document_line_author_only"):
        _set(dl, qty=3, updated_by=other)
    _set(doc, document_no="SYN-9")
    _set(dl, qty=3)
    # REV-0941: a DELETE names nobody, so a second person could remove a line and then match the rest
    with refused("append-only"):
        DispatchSalesDocumentLine.objects.filter(pk=dl.pk).delete()


# ======================================================================================== shipments
def test_shipment_edges_are_exactly_the_state_machine() -> None:
    edges = GUARDS.LIFECYCLES[("dispatch_shipment", "state")]
    machine = {f"{a}>{b}" for a, targets in SHIPMENT_MACHINE.transitions.items() for b in targets}
    assert set(edges) == {">DRAFT", *machine}
    dead_ends = {s for s in ShipmentState if not SHIPMENT_MACHINE.transitions.get(s)}
    assert set(GUARDS.TERMINAL["dispatch_shipment"][1:]) == dead_ends


def test_every_state_after_the_match_is_tested() -> None:
    assert set(LATER) == set(ShipmentState) - {"DRAFT", "DOCUMENT_MATCHED", "CANCELLED"}


@pytest.mark.parametrize("target", LATER)
def test_no_later_state_without_goods(target: str) -> None:
    """Fails closed from every state before the pick, also as a first state, whatever the columns say."""
    rule = LATER[target]
    (ln,) = f.order_lines()
    by = user()
    cols: dict[str, Any] = {"dispatched_by": by, "dispatched_at": Now()} if target != "PICKED" else {}
    with refused("ck_dispatch_shipment_lifecycle"):
        f.shipment(ln.order.customer, state=target, **cols)
    sh = f.shipment_for(ln)
    with refused(rule):
        f.step(sh, by, target, **cols)
    f.match(sh, [f.document_for(ln)])
    with refused(rule):
        f.step(sh, by, target, **cols)
    f.cancel(sh)
    with refused(rule):
        f.step(sh, by, target, **cols)


def test_shipment_columns_fit_the_state() -> None:
    (ln,) = f.order_lines()
    cust, by = ln.order.customer, user()
    stamp = {"document_matched_by": by, "document_matched_at": Now()}
    for over, rule in (
        ({"shipment_no": " x"}, "ck_dispatch_shipment_no"),
        ({"shipment_no": ""}, "ck_dispatch_shipment_no"),
        ({"state": "DOCUMENT_MATCHED", **stamp}, "ck_dispatch_shipment_lifecycle"),
        ({"state": "CANCELLED", "cancel_reason": f.REASON}, "ck_dispatch_shipment_lifecycle"),
        (stamp, "ck_dispatch_shipment_document_matched"),
        ({"dispatched_by": by, "dispatched_at": Now()}, "ck_dispatch_shipment_dispatched"),
        ({"cancel_reason": f.REASON}, "ck_dispatch_shipment_cancelled"),
        ({"reopen_reason": "x"}, "ck_dispatch_shipment_reopen_reason"),
    ):
        with refused(rule):
            f.shipment(cust, **over)
    sh = f.shipment(cust, shipment_no="SYN-1")
    with refused("uq_dispatch_shipment_no"):
        f.shipment(cust, shipment_no="SYN-1")
    for change in (stamp, {"dispatched_by": by}, {"cancel_reason": f.REASON}, {"reopen_reason": f.REASON}):
        with refused("ck_dispatch_shipment_step_columns"):
            _set(sh, **change)
    with refused("ck_dispatch_shipment_document_matched"):  # a match has its time
        f.match(f.shipment_for(ln), [f.document_for(ln)], document_matched_at=None)
    with refused("ck_dispatch_shipment_cancelled"):
        f.step(sh, by, "CANCELLED")
    with refused("ck_dispatch_shipment_actor_named"):
        f.step(sh, None, "CANCELLED", cancel_reason=f.REASON)
    with refused("ck_dispatch_shipment_frozen"):  # no edit together with a step
        f.step(sh, by, "CANCELLED", cancel_reason=f.REASON, planned_date=date(2030, 1, 1))
    f.cancel(sh)
    for last in ({"state": "DRAFT", "reopen_reason": f.REASON}, {"planned_date": date(2030, 1, 1)}):
        with refused("terminal_immutable"):
            _set(sh, **last)


def test_shipment_line_rules() -> None:
    ln, other = f.order_lines(2)
    sh = f.shipment(ln.order.customer)
    sl = f.shipment_line(sh, ln, 4)
    f.shipment_line(sh, ln, 5, no=2)  # the same serial twice is allowed and summed
    for over, rule in (
        ({"no": 1}, "uq_dispatch_shipment_line_no"),
        ({"no": 0}, "ck_dispatch_shipment_line_no_pos"),
        ({"no": 3, "qty": 0}, "ck_dispatch_shipment_line_qty_pos"),
        ({"no": 3, "received_qty": 1}, "ck_dispatch_shipment_line_results_after_departure"),
        ({"no": 3, "serial_id": ln.serial_id}, "ck_dispatch_shipment_line_serial_of_order_line"),
    ):
        with refused(rule):
            f.shipment_line(sh, other, **over)
    for col in ("received_qty", "refused_qty", "lost_qty"):
        with refused("ck_dispatch_shipment_line_results_after_departure"):
            _set(sl, **{col: 1})
    (stranger,) = f.order_lines()
    with refused("ck_dispatch_shipment_line_customer"):
        f.shipment_line(sh, stranger, no=3)
    with refused("ck_dispatch_shipment_line_serial_of_order_line"):
        _set(sl, order_line=other)
    # the customer rule alone: the shipment is of another customer than both
    draft_order, (open_line,), _creator = f2.validated_order(1)
    with refused("ck_dispatch_shipment_line_serial_of_order_line"):  # no serial yet, nothing to ship
        f.shipment_line(f.shipment(draft_order.customer), open_line, serial_id=ln.serial_id)
    DispatchShipmentLine.objects.filter(pk=sl.pk).delete()  # a DRAFT line can go
    assert len(f.sh_lines(sh)) == 1


def test_result_quantities_never_exceed_the_line() -> None:
    """The CHECKs behind part B, shown without the part A stop."""
    (ln,) = f.order_lines()
    sl = f.sh_lines(f.shipment_for(ln, 5))[0]
    off = ("dispatch_shipment_line", "trg_dispatch_shipment_line_g_guard")
    for results, rule in (
        ((3, 2, 1), "ck_dispatch_shipment_line_results_within_qty"),
        ((6, 0, 0), "ck_dispatch_shipment_line_results_within_qty"),
        ((6, -1, 0), "ck_dispatch_shipment_line_results_nonneg"),
        ((6, 0, -1), "ck_dispatch_shipment_line_results_nonneg"),
        ((-1, 0, 0), "ck_dispatch_shipment_line_results_nonneg"),
    ):
        with refused(rule):
            _triggers_off(*off)
            _set(sl, **dict(zip(("received_qty", "refused_qty", "lost_qty"), results, strict=True)))
    with transaction.atomic():
        _triggers_off(*off)
        _set(sl, received_qty=3, refused_qty=1, lost_qty=1)
        transaction.set_rollback(True)


def test_live_lines_of_a_serial_stay_within_the_ordered_quantity() -> None:
    (ln,) = f.order_lines()
    assert ln.quantity == 10
    seven, sh = f.shipment_for(ln, 7), f.shipment(ln.order.customer)
    within = "ck_dispatch_shipment_line_within_order"
    with refused(within):  # drafts of other shipments count
        f.shipment_line(sh, ln, 4)
    sl = f.shipment_line(sh, ln, 3)
    with refused(within):
        _set(sl, qty=4)
    _set(sl, qty=2)
    _set(sl, qty=3)
    with refused(within):  # one statement, two rows: the second sees the first
        DispatchShipmentLine.objects.filter(pk=sl.pk).delete()
        DispatchShipmentLine.objects.bulk_create(
            DispatchShipmentLine(
                shipment=sh, line_no=n, serial=ln.serial, order_line=ln, qty=2, created_by=sh.created_by
            )
            for n in (5, 6)
        )
    f.cancel(seven)  # a cancelled shipment plans nothing
    _set(sl, qty=10)
    assert f.sh_lines(sh)[0].qty == 10


def test_a_cancelled_or_reduced_order_line_is_not_shipped() -> None:
    ln, other = f.order_lines(2)
    sh = f.shipment_for(ln, 6)
    dl = f.document_for(ln)
    with transaction.atomic():
        _new_order_version(ln, quantity=5)
        with refused("ck_dispatch_shipment_line_within_order"):  # checked again at the match
            f.match(sh, [dl])
        _set(f.sh_lines(sh)[0], qty=5)
        _new_order_version(ln, status="CANCELLED", cancel_reason="syn")
        with refused("ck_dispatch_shipment_line_order_line_live"):
            f.match(sh, [dl])
        with refused("ck_dispatch_shipment_line_order_line_live"):
            f.shipment_line(sh, ln, 1, no=2)
        f.shipment_line(sh, other, 1, no=2)
        transaction.set_rollback(True)


# ======================================================================================== match
def test_fg01_one_document_of_ten_for_shipments_of_three_and_seven() -> None:
    (ln,) = f.order_lines()
    dl = f.document_for(ln, 10)
    three, seven, by, second = f.shipment_for(ln, 3), f.shipment_for(ln, 7), user(), user()
    f.match(three, [dl], by)
    doc = DispatchSalesDocument.objects.get(pk=dl.sales_document_id)
    assert (f.drawn(dl), doc.state, doc.matched_by_id) == (3, "MATCHED", by.pk)
    assert (three.document_matched_by_id, three.document_matched_at) == (by.pk, doc.matched_at)
    f.match(seven, [dl], second)
    doc.refresh_from_db()
    assert (f.drawn(dl), doc.matched_by_id, seven.document_matched_by_id) == (10, by.pk, second.pk)
    f.reopen(three)
    assert f.drawn(dl) == 7
    assert (three.document_matched_by_id, three.document_matched_at) == (None, None)
    assert [sl.document_line_id for sl in f.sh_lines(three)] == [None]
    f.match(three, [dl])
    assert (f.drawn(dl), three.reopen_reason) == (10, None)
    f.cancel(three)
    f.cancel(seven)
    assert f.drawn(dl) == 0
    assert [sl.document_line_id for sl in f.sh_lines(seven)] == [dl.pk]  # kept as history, draws nothing
    doc.refresh_from_db()
    assert doc.state == "MATCHED"  # the content stays frozen for good


def test_a_match_needs_lines_and_a_document_line_for_each() -> None:
    a, b = f.order_lines(2)
    with refused("ck_dispatch_shipment_has_lines"):
        f.match(f.shipment(a.order.customer), [])
    sh = f.shipment_for(a)
    f.shipment_line(sh, b, no=2)
    dl = f.document_for(a)
    with refused("ck_dispatch_shipment_every_line_documented"):
        f.match(sh, [dl, None])
    with refused("ck_dispatch_shipment_document_fits"):  # the serial of the other line
        f.match(sh, [dl, dl])
    assert (_state(sh), f.drawn(dl)) == ("DRAFT", 0)
    f.match(sh, [dl, f.document_line(dl.sales_document, b, no=2)])


def test_a_document_of_another_customer_does_not_fit() -> None:
    """The customer rule on its own: rows that the line rules would already refuse are built without them."""
    (ln,), (stranger,) = f.order_lines(), f.order_lines()
    dl = f.document_for(stranger)
    with refused("ck_dispatch_shipment_document_fits"):
        _triggers_off("dispatch_sales_document_line")
        _set(dl, serial_id=ln.serial_id)
        f.match(f.shipment_for(ln), [dl])


def test_who_entered_the_document_never_matches_it() -> None:
    (ln,) = f.order_lines()
    author, by = user(), user()
    dl = f.document_for(ln, by=author)
    first, second = f.shipment_for(ln, 1), f.shipment_for(ln, 1)
    with refused("ck_dispatch_shipment_matched_by_other"):
        f.match(first, [dl], author)
    with refused("ck_dispatch_shipment_matcher_is_actor"):  # no other name for the same step
        f.match(first, [dl], author, document_matched_by=by)
    f.match(first, [dl], by)
    with refused("ck_dispatch_shipment_matched_by_other"):  # also when somebody else matched it before
        f.match(second, [dl], author)
    with refused("ck_dispatch_sales_document_matched_by_other"):  # the CHECK on the document itself
        _triggers_off("dispatch_sales_document")
        _set(dl.sales_document, matched_by=author)


def test_lines_never_draw_more_than_the_document_has() -> None:
    ln, other = f.order_lines(2)
    dl = f.document_for(ln, 5)
    three, sh = f.shipment_for(ln, 3), f.shipment_for(ln, 1)
    f.match(three, [dl])
    f.shipment_line(sh, ln, 2, no=2)
    too_much = "ck_dispatch_shipment_document_quantity"
    with refused(too_much):  # 1 + 2 of one shipment are judged together against the 2 left
        f.match(sh, [dl, dl])
    f.match(sh, [dl, f.document_for(ln, 2)])
    assert f.drawn(dl) == 4
    a, b = f.shipment_for(other, 3), f.shipment_for(other, 3)
    shared = f.document_for(other, 5)
    with refused(too_much), transaction.atomic():  # two shipments in one statement
        by = user()
        for sh2 in (a, b):
            DispatchShipmentLine.objects.filter(shipment=sh2).update(document_line=shared, updated_by=by)
        DispatchShipment.objects.filter(pk__in=[a.pk, b.pk]).update(
            state="DOCUMENT_MATCHED", updated_by=by, document_matched_by=by, document_matched_at=Now()
        )
    with refused("ck_dispatch_sales_document_line_drawn_within_qty"):  # the CHECK behind it
        _triggers_off("dispatch_sales_document_line")
        _set(shared, drawn_qty=6)


def test_an_unusable_document_is_not_matched() -> None:
    (ln,) = f.order_lines()
    for end in ("CONFLICT", "CANCELLED"):
        dl = f.document_for(ln)
        cols = {"cancel_reason": f.REASON} if end == "CANCELLED" else {}
        f.step(dl.sales_document, user(), end, **cols)
        with refused("ck_dispatch_shipment_document_usable"):
            f.match(f.shipment_for(ln), [dl])
    dl = f.document_for(ln)  # a conflict found after the first match stops the next one
    first, second = f.shipment_for(ln), f.shipment_for(ln)
    f.match(first, [dl])
    dl.sales_document.refresh_from_db()
    f.step(dl.sales_document, user(), "CONFLICT")
    with refused("ck_dispatch_shipment_document_usable"):
        f.match(second, [dl])
    f.reopen(first)
    assert f.drawn(dl) == 0


def test_document_is_not_cancelled_while_a_live_shipment_uses_it() -> None:
    (ln,) = f.order_lines()
    dl = f.document_for(ln)
    doc = dl.sales_document
    one, two = f.shipment_for(ln), f.shipment_for(ln)
    f.match(one, [dl])
    f.match(two, [dl])
    f.reopen(one)
    doc.refresh_from_db()
    with refused("ck_dispatch_sales_document_in_use"):
        f.cancel(doc)
    f.step(doc, user(), "CONFLICT")
    with refused("ck_dispatch_sales_document_in_use"):
        f.cancel(doc)
    f.cancel(two)
    f.cancel(doc)
    assert doc.state == "CANCELLED"


def test_a_matched_document_and_a_matched_shipment_are_frozen() -> None:
    (ln,) = f.order_lines()
    dl, sh = f.document_for(ln, 5), f.shipment_for(ln, 3)
    doc, sl = dl.sales_document, f.sh_lines(sh)[0]
    f.match(sh, [dl])
    for change in ({"document_no": "SYN-9"}, {"fiscal_year": "1301"}, {"document_no_raw": "y"}):
        with refused("ck_dispatch_sales_document_frozen"):
            _set(doc, **change)
    with refused("ck_dispatch_sales_document_step_columns"):
        _set(doc, matched_by=user())
    for edit in ({"qty": 6}, {"line_no": 2}):
        with refused("ck_dispatch_sales_document_line_frozen"):
            _set(dl, **edit)
    with refused("ck_dispatch_sales_document_line_frozen"):
        f.document_line(doc, ln, no=2)
    with pytest.raises(ProtectedError):  # the ORM sees the reference first
        DispatchSalesDocumentLine.objects.filter(pk=dl.pk).delete()
    for value in (0, 2, 4):
        with refused("ck_dispatch_sales_document_line_drawn_exact"):
            _set(dl, drawn_qty=value)

    with refused("ck_dispatch_shipment_frozen"):
        _set(sh, planned_date=date(2030, 1, 1))
    with refused("ck_dispatch_shipment_step_columns"):
        _set(sh, document_matched_by=user())
    for line_edit in ({"qty": 1}, {"document_line": None}, {"line_no": 4}, {"received_qty": 1}):
        with refused("ck_dispatch_shipment_line_draft_only"):
            _set(sl, **line_edit)
    with refused("ck_dispatch_shipment_line_draft_only"):
        f.shipment_line(sh, ln, 1, no=2)
    with refused("ck_dispatch_shipment_line_draft_only"):
        DispatchShipmentLine.objects.filter(pk=sl.pk).delete()
    f.reopen(sh)  # the document stays frozen, the shipment is open again
    with refused("ck_dispatch_sales_document_line_frozen"):
        _set(dl, qty=6)
    _set(sh, planned_date=date(2030, 1, 1))
    DispatchShipmentLine.objects.filter(pk=sl.pk).delete()


def test_the_way_back_needs_a_fresh_reason() -> None:
    (ln,) = f.order_lines()
    dl, sh = f.document_for(ln), f.shipment_for(ln)
    for _ in range(2):  # the reason of the first time does not serve the second
        f.match(sh, [dl])
        with refused("ck_dispatch_shipment_reopen_needs_reason"):
            f.step(sh, user(), "DRAFT")
        with refused("ck_dispatch_shipment_reopen_reason"):
            f.step(sh, user(), "DRAFT", reopen_reason="  ")
        f.reopen(sh)
    f.cancel(sh)
    assert sh.reopen_reason == f.REASON


def test_a_draft_names_no_document_line_at_commit() -> None:
    (ln,) = f.order_lines()
    dl, sh = f.document_for(ln), f.shipment_for(ln)
    rule = "ck_dispatch_shipment_line_document_only_matched"
    with refused(rule):
        _set(f.sh_lines(sh)[0], document_line=dl)
    with refused(rule):
        f.shipment_line(sh, ln, 1, no=2, document_line=dl)
    with refused(rule):  # nor does a shipment that was cancelled before any match
        _set(f.sh_lines(sh)[0], document_line=dl)
        f.cancel(sh)
    f.match(sh, [dl])
    f.cancel(sh)
    _commit_checks()


def test_the_whole_path_once() -> None:
    assert f.seed_dispatch_core() == {
        "drawn_after_match": 10,
        "drawn_after_reopen": 7,
        "drawn_after_cancel": 0,
    }
    assert FgLocation.objects.count() == 1
    assert isinstance(DispatchShipment.objects.values_list("pk", flat=True)[0], uuid.UUID)
