"""PHASE_09 / 09.2 part B1 (WORK-AHEAD): receipt, discrepancy, stock ledger, balance and count of finished
goods at DB level. The goods come from real PHASE_07 / 08 rows (``Goods``), everything is synthetic.

Acceptance touched (docs/discovery/PHASE_09_DISCOVERY.md): QA 26 (a release and a count are two facts, every
receipt is in the ledger), INV-09-01, -02, -03, -13, DEC-126, DEC-131. Every guard has a refusing and an
accepting case. What only a real COMMIT or a second connection can show is in ``test_phase09_stock_races``."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from importlib import import_module
from typing import Any

import pytest
from django.apps import apps
from django.db import IntegrityError, connection, transaction
from django.db.models.functions import Now

from platform_core.commercial.models import CustomerOrderLine
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase08_product_factories as p
from platform_core.devtools import phase09_factories as f
from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.devtools.phase01_factories import user
from platform_core.dispatch.models import FgLocation
from platform_core.dispatch.stock_models import (
    NEEDS_REASON,
    OPTIONAL,
    SHAPES,
    DiscrepancyResolution,
    DiscrepancyState,
    FgCount,
    FgCountLine,
    FgCountState,
    FgLedgerKind,
    FgReceipt,
    FgReceiptDiscrepancy,
    FgStockBalance,
    FgStockLedgerEntry,
)
from platform_core.engine.errors import AleekhanError
from platform_core.production.models import FgReceiptMirror
from platform_core.production.refusals import reason_of
from platform_core.quality.product_models import QualityReleaseRecord
from platform_core.quality.services.releases import release_facts
from platform_core.tests import openapi_contract as oc
from platform_core.tests import phase09_names as names

pytestmark = pytest.mark.django_db
GUARDS = import_module(f"platform_core.migrations.{names.STOCK_GUARDS}")
SEED = import_module(f"platform_core.migrations.{names.STOCK_ROLLBACK_GUARD}")
TABLES = list(names.STOCK_TABLES)


@pytest.fixture(autouse=True)
def _catalogue() -> None:
    ensure_catalogue()
    f2.ensure_phase02_catalogue()


@pytest.fixture
def goods() -> p.Goods:
    return p.Goods()


@pytest.fixture
def rec(goods: p.Goods) -> QualityReleaseRecord:
    """10 released pieces, nothing received."""
    return _released(goods, 10)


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


def _set(obj: Any, by: Any = None, **cols: Any) -> None:
    type(obj).objects.filter(pk=obj.pk).update(updated_by=by or obj.created_by, **cols)


def _triggers_off(table: str) -> None:
    """TEST-ONLY: show the CHECK behind a trigger. Always inside ``refused`` or ``undone``."""
    p.settle()
    _raw(f"ALTER TABLE public.{table} DISABLE TRIGGER USER")


def _released(goods: p.Goods, qty: int) -> QualityReleaseRecord:
    """Released and packed: Production could book any receipt of it."""
    rec = goods.released(qty)
    assert rec.disposition is not None
    goods.tell(rec.disposition)
    return rec


def _ghost(rec: QualityReleaseRecord) -> QualityReleaseRecord:
    """A release that is not in the database."""
    return QualityReleaseRecord(pk=uuid.uuid4(), serial=rec.serial, work_batch=rec.work_batch)


def _entered(rec: QualityReleaseRecord) -> int:
    return int(_rows("SELECT public.phase09_entered(%s)", [rec.pk])[0][0])


def _receivable(rec: QualityReleaseRecord) -> int:
    facts = release_facts(rec.pk)
    assert facts is not None
    return facts.receivable_quantity


# ======================================================================================== structure
def test_tables_models_and_rollback_guard_agree() -> None:
    module = "platform_core.dispatch.stock_models"
    models = {m._meta.db_table for m in apps.get_models() if m.__module__ == module}
    assert models == set(TABLES) == set(SEED.DATA_TABLES) and len(TABLES) == 6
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
    types = _rows(
        "SELECT DISTINCT data_type FROM information_schema.columns "
        "WHERE table_name = ANY(%s) AND column_name LIKE '%%qty'",
        [TABLES],
    )
    assert types == [("integer",)]


def test_the_values_are_those_of_the_contract() -> None:
    schemas = oc.phase09_fragment()["components"]["schemas"]
    assert set(FgLedgerKind.values) == set(schemas["FgLedgerKind"]["enum"]) == {str(k) for k in SHAPES}
    assert FgCountState.values == schemas["FgCountState"]["enum"]
    found = schemas["FgDiscrepancy"]["properties"]
    assert DiscrepancyState.values == found["state"]["enum"]
    assert [*DiscrepancyResolution.values, None] == found["resolution"]["enum"]
    given_by_a_person = schemas["DiscrepancyResolution"]["enum"]
    assert set(DiscrepancyResolution.values) - set(given_by_a_person) == {"RECEIPT_RETURNED"}


def test_the_whole_path_once() -> None:
    assert f.seed_fg_stock() == {"missed": 6, "a": 9, "b": 0}
    kinds = FgStockLedgerEntry.objects.order_by("recorded_at").values_list("kind", flat=True)
    assert sorted(kinds) == ["COUNT_IN", "COUNT_OUT", "MOVE", "MOVE", "RECEIPT", "RECEIPT"]


# ======================================================================================== generic guards
def _one_of_each(goods: p.Goods, rec: QualityReleaseRecord) -> dict[str, Any]:
    r = f.receive(goods, rec, 6, final_count=True)
    c = f.count(r.location)
    return {
        "fg_receipt": r,
        "fg_receipt_discrepancy": FgReceiptDiscrepancy.objects.get(qc_release=rec),
        "fg_count": c,
        "fg_count_line": f.count_line(c, rec, 6),
        "fg_stock_balance": FgStockBalance.objects.get(qc_release=rec),
        "fg_stock_ledger": FgStockLedgerEntry.objects.get(receipt=r),
    }


def test_nothing_is_deleted_and_the_ledger_never_changes(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    rows = _one_of_each(goods, rec)
    assert set(rows) == set(TABLES)
    for table, row in rows.items():
        with refused("append-only"):
            _raw(f"DELETE FROM public.{table} WHERE id = %s", row.pk)  # noqa: S608 - fixed table names
    for col, value in (("qty", 7), ("reason", "syn"), ("recorded_by_id", user().pk), ("kind", "MOVE")):
        with refused("append-only"):
            _raw(f"UPDATE public.fg_stock_ledger SET {col} = %s", value)  # noqa: S608 - fixed names


def test_every_change_names_a_person_and_identities_never_change(
    goods: p.Goods, rec: QualityReleaseRecord
) -> None:
    rows = _one_of_each(goods, rec)
    assert set(GUARDS.IMMUTABLE) == set(GUARDS.NO_DELETE)
    for table in GUARDS.NO_DELETE:
        with refused(f"ck_{table}_actor_named"):
            type(rows[table]).objects.filter(pk=rows[table].pk).update(updated_by=None)
        for column in GUARDS.IMMUTABLE[table]:
            kind = _rows(
                "SELECT data_type FROM information_schema.columns WHERE table_name = %s AND column_name = %s",
                [table, column],
            )[0][0]
            new = {
                "uuid": "gen_random_uuid()",
                "integer": f"{column} + 1",
                "boolean": f"NOT {column}",
                "character varying": "'SYN-X'",
                "timestamp with time zone": "now() - interval '1 day'",
            }[kind]
            with refused("immutable_column"):
                _raw(f"UPDATE public.{table} SET {column} = {new}, updated_by_id = created_by_id")  # noqa: S608


def test_rows_name_their_creator_and_their_texts_are_whole(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    loc = f.location()
    for by in (None, user()):
        with refused("ck_fg_receipt_counted_by_creator"):
            f.receipt_row(rec, f.book_production(goods, rec, 1), 1, created_by=by)
        with refused("ck_fg_count_line_counted_by_creator"):
            f.count_line(f.count(loc), rec, 1, created_by=by)
    with refused("ck_fg_count_creator_named"):
        f.count(loc, created_by=None)
    for text in ("", " SYN"):
        with refused("ck_fg_receipt_no"):
            f.receipt_row(rec, f.book_production(goods, rec, 1), 1, receipt_no=text)
        with refused("ck_fg_count_no"):
            f.count(loc, count_no=text)
    c = f.count(loc, count_no="SYN-C")
    with refused("uq_fg_count_no"):
        f.count(loc, count_no="SYN-C")
    with refused("ck_fg_count_blind"):
        f.count(loc, blind=False)
    f.count_line(c, rec, 0)
    with refused("uq_fg_count_line_release"):
        f.count_line(c, rec, 1)
    with refused("ck_fg_count_line_counted_qty_nonneg"):
        f.count_line(f.count(loc), rec, -1)
    f.receive(goods, rec, 1, receipt_no="SYN-R")
    with refused("uq_fg_receipt_no"):
        f.receive(goods, rec, 1, receipt_no="SYN-R")


# ======================================================================================== receipt
def test_a_receipt_is_in_production_in_the_ledger_and_in_the_balance(
    goods: p.Goods, rec: QualityReleaseRecord
) -> None:
    loc = f.location()
    r = f.receive(goods, rec, 6, location=loc)
    entry = FgStockLedgerEntry.objects.get(receipt=r)
    assert (entry.kind, entry.qty, entry.to_location_id) == ("RECEIPT", 6, loc.pk)
    b = FgStockBalance.objects.get(qc_release=rec)
    assert (b.serial_id, b.location_id, b.on_hand_qty, b.picked_qty) == (rec.serial_id, loc.pk, 6, 0)
    assert (b.created_by_id, b.updated_by_id) == (r.counted_by_id, r.counted_by_id)
    assert FgReceiptMirror.objects.get(receipt_id=r.pk).qty == 6
    assert (_entered(rec), _receivable(rec)) == (6, 4)
    f.receive(goods, rec, 4, location=loc)  # the rest later, the last piece fits
    b.refresh_from_db()
    assert (b.on_hand_qty, b.row_version, _entered(rec), _receivable(rec)) == (10, 2, 10, 0)


def _receipt_refused(rule: str, goods: p.Goods, rec: QualityReleaseRecord, qty: int = 1, **over: Any) -> None:
    """Production accepts its side; ours refuses the row itself, before any ledger entry."""
    with refused(rule):
        f.receipt_row(rec, f.book_production(goods, rec, qty), qty, **over)


def test_goods_are_received_only_under_an_active_release(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    h = p.hold(rec)
    _receipt_refused("ck_fg_receipt_release_active", goods, rec)
    p.lift(h)
    with undone():
        f.receive(goods, rec, 10)
    p.withdraw(rec)
    _receipt_refused("ck_fg_receipt_release_active", goods, rec)
    with refused("ck_fg_receipt_release_active"):  # no such release
        f.receipt_row(_ghost(rec), uuid.uuid4(), 1)


def test_goods_of_a_return_are_never_received(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    """INV-09-10. After a wrong receipt PHASE_08 keeps the original decision on the new release, so Production
    would accept it."""
    rid = goods.receive(rec, 6)
    n = p.notice([rec], 6, receipt_id=rid)
    f.unreceived_alone(goods, rid)
    insp = goods.inspected(p.request(n, 6, "RECEIPT_ENTRY_ERROR"), 6)
    d = goods.decide_return(insp, [("RELEASED", 6, rec, "A+", None)])
    new = QualityReleaseRecord.objects.get(return_part__return_disposition=d)
    assert new.disposition_id == rec.disposition_id and _receivable(new) == 6
    _receipt_refused("ck_fg_receipt_not_from_return", goods, new)
    f.receive(goods, rec, 4)  # what never was received stays receivable under the old release


def test_a_receipt_repeats_serial_batch_and_unit(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    other = p.Goods(grades=goods.grades)
    _receipt_refused("ck_fg_receipt_of_release", goods, rec, serial=other.serial)
    _receipt_refused("ck_fg_receipt_of_release", goods, rec, work_batch=other.batch)
    with refused("ck_fg_receipt_unit"):
        _triggers_off("commercial_customer_order_line")  # PHASE_02 would not allow the other unit
        unit = {"PIECE": "PAIR", "PAIR": "PIECE"}[rec.unit_id]
        CustomerOrderLine.objects.filter(serial=rec.serial).update(uom=unit)
        f.receipt_row(rec, f.book_production(goods, rec, 1), 1)


def test_a_receipt_goes_into_an_active_storage_location(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    retired = f.step(f.location(), user(), "RETIRED")
    for loc in (retired, f.location(kind="QUARANTINE")):
        _receipt_refused("ck_fg_receipt_location", goods, rec, location=loc)


def test_production_books_the_same_receipt_first(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    """INV-09-13. That its row belongs to this very transaction: ``test_phase09_stock_races``."""
    other = _released(goods, 5)
    rule = "ck_fg_receipt_booked_in_production"
    with refused(rule):
        f.receipt_row(rec, uuid.uuid4(), 5)
    with refused(rule):  # another quantity
        f.receipt_row(rec, f.book_production(goods, rec, 4), 5)
    with refused(rule):  # another release of the same batch
        f.receipt_row(rec, f.book_production(goods, other, 5), 5)
    # two releases of one decision differ only in their own id
    insp = goods.inspected(goods.submission(5), 5)
    d = goods.decide(insp, [("RELEASED", "UNDECIDED", n, "A+", None) for n in (3, 2)])
    goods.tell(d)
    one, two = QualityReleaseRecord.objects.filter(disposition=d).order_by("quantity")
    with refused(rule):
        f.receipt_row(one, f.book_production(goods, two, 2), 2)
    with undone():
        f.receive(goods, one, 2)
    with refused(rule):  # taken back already
        rid = f.book_production(goods, rec, 5)
        f.unreceived_alone(goods, rid)
        f.receipt_row(rec, rid, 5)
    with refused("ck_fg_receipt_stands_in_production"):  # taken back before the commit
        r = f.receipt_row(rec, f.book_production(goods, rec, 5), 5)
        f.receipt_entry(r)
        f.unreceived(goods, r.pk)
    f.receive(goods, rec, 5)


def test_a_receipt_and_its_ledger_entry_belong_together(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    with refused("ck_fg_receipt_in_ledger"):
        f.receipt_row(rec, f.book_production(goods, rec, 5), 5)
    rule = "ck_fg_stock_ledger_receipt_fits"
    with refused(rule):  # INV-09-03: no stock without a receipt
        f.entry("RECEIPT", rec, 5, to_location=f.location())
    r = f.receive(goods, rec, 5)
    with refused(rule):  # a receipt that does not exist
        f.entry("RECEIPT", rec, 5, to_location=r.location, receipt_id=uuid.uuid4())
    with refused("uq_fg_stock_ledger_receipt_once"):  # INV-09-01: no double count
        f.receipt_entry(r)
    other = _released(goods, 5)
    wrong: list[dict[str, Any]] = [
        {"qty": 4},
        {"to_location": f.location()},
        {"recorded_by": user()},
        {"qc_release": other},
    ]
    for over in wrong:
        with refused(rule):
            r = f.receipt_row(rec, f.book_production(goods, rec, 5), 5)
            given = {"to_location": r.location, "receipt": r, "recorded_by": r.counted_by, "qty": 5, **over}
            f.entry("RECEIPT", given.pop("qc_release", rec), given.pop("qty"), **given)


def _plain(goods: p.Goods) -> tuple[QualityReleaseRecord, int]:
    return _released(goods, 10), 10


def _part_received(goods: p.Goods) -> tuple[QualityReleaseRecord, int]:
    rec = _released(goods, 10)
    f.receive(goods, rec, 6)
    return rec, 4


def _blocked_and_issued(goods: p.Goods) -> tuple[QualityReleaseRecord, int]:
    rec = _released(goods, 10)
    f.receive(goods, rec, 8)  # only received goods can be blocked
    h = p.hold(rec)
    p.issue(p.blocked(h, 8), 8)
    p.lift(h)
    rec.refresh_from_db()
    return rec, 2


def _part_closed(goods: p.Goods) -> tuple[QualityReleaseRecord, int]:
    rec = _released(goods, 10)
    f.receive(goods, rec, 6)
    h = p.hold(rec)
    p.evidence(release_record=rec)
    p.close_for_receipt(rec, 3)
    p.replacement(rec, goods.grades["A+"], 3)
    p.lift(h)
    rec.refresh_from_db()
    return rec, 1


def _wrong_receipt_noticed(goods: p.Goods) -> tuple[QualityReleaseRecord, int]:
    rec = _released(goods, 10)
    rid = goods.receive(rec, 6)
    p.notice([rec], 6, receipt_id=rid)
    f.unreceived_alone(goods, rid)
    return rec, 4


@pytest.mark.parametrize(
    "scene", [_plain, _part_received, _blocked_and_issued, _part_closed, _wrong_receipt_noticed]
)
def test_a_receipt_stays_within_what_phase08_reports_receivable(
    goods: p.Goods, scene: Callable[[p.Goods], tuple[QualityReleaseRecord, int]]
) -> None:
    """INV-09-02. The guard repeats the rule of ``phase08_receivable`` after Production's row; this pins that
    both give the same number. Where Production alone sees the limit it refuses first."""
    rec, left = scene(goods)
    assert _receivable(rec) == left
    if scene in (_plain, _part_received, _blocked_and_issued):
        with pytest.raises(AleekhanError) as exc, transaction.atomic():
            f.receive(goods, rec, left + 1)
        assert reason_of(exc.value) == "RECEIPT_EXCEEDS_RELEASED"
    else:
        _receipt_refused("ck_fg_receipt_within_receivable", goods, rec, left + 1)
    f.receive(goods, rec, left)


def test_our_own_sum_limits_receipts_too(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    """The second limit behind that of PHASE_08. No statement reaches it, so the stock is raised by hand."""
    r = f.receive(goods, rec, 7)
    entry = FgStockLedgerEntry.objects.get(receipt=r)
    with refused("ck_fg_receipt_within_release"):
        booked = f.book_production(goods, rec, 2)
        _triggers_off("fg_stock_ledger")
        given = {"to_location": r.location, "count_line_id": uuid.uuid4(), "reason": f.REASON}
        f.entry("COUNT_IN", rec, 2, recorded_by=entry.recorded_by, **given)
        f.receipt_row(rec, booked, 2)
    f.receive(goods, rec, 3)


def test_the_rahkaran_number_is_recorded_once_and_blocks_nothing(
    goods: p.Goods, rec: QualityReleaseRecord
) -> None:
    by = user()
    with refused("ck_fg_receipt_erp_later"):
        f.receipt_row(
            rec,
            f.book_production(goods, rec, 5),
            5,
            erp_document_ref="SYN-1",
            erp_matched_by=by,
            erp_matched_at=Now(),
        )
    r = f.receive(goods, rec, 5)
    whole: dict[str, Any] = {"erp_document_ref": "SYN-1", "erp_matched_by": by, "erp_matched_at": Now()}
    for missing in whole:
        with refused("ck_fg_receipt_erp"):
            _set(r, by, **{k: v for k, v in whole.items() if k != missing})
    with refused("ck_fg_receipt_erp_by_actor"):
        _set(r, user(), **whole)
    with refused("ck_fg_receipt_erp_document_ref"):
        _set(r, by, **{**whole, "erp_document_ref": " SYN"})
    _set(r, by, **whole)
    for change in ({"erp_document_ref": "SYN-2"}, dict.fromkeys(whole)):
        with refused("ck_fg_receipt_erp_once"):
            _set(r, by, **change)
    with refused("ck_fg_receipt_erp_whole"):
        _triggers_off("fg_receipt")
        _set(r, by, erp_matched_at=None)
    with refused("ck_fg_receipt_counted_qty_pos"):
        _triggers_off("fg_receipt")
        f.receipt_row(rec, uuid.uuid4(), 0)


# ======================================================================================== discrepancy
def test_a_short_final_count_opens_a_discrepancy(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    """DEC-126 (a)."""
    f.receive(goods, rec, 2)  # more is coming: nothing to open
    assert not FgReceiptDiscrepancy.objects.exists()
    with refused("ck_fg_receipt_shortfall_open"):
        r = f.receipt_row(rec, f.book_production(goods, rec, 5), 5, final_count=True)
        f.receipt_entry(r)
    r = f.receive(goods, rec, 5, final_count=True)
    d = FgReceiptDiscrepancy.objects.get(qc_release=rec)
    assert (d.released_qty, d.counted_qty, d.counted_by_id, d.state) == (10, 7, r.counted_by_id, "OPEN")
    f.receive(goods, rec, 1, final_count=True)  # still short, the open one covers it
    with refused("uq_fg_receipt_discrepancy_one_open"):
        f.discrepancy(rec, r.counted_by)
    f.resolve(d)
    with refused("ck_fg_receipt_shortfall_open"):  # a closed one does not cover the next shortfall
        r = f.receipt_row(rec, f.book_production(goods, rec, 1), 1, final_count=True)
        f.receipt_entry(r)
    f.receive(goods, rec, 2, final_count=True)  # everything is there
    assert FgReceiptDiscrepancy.objects.count() == 1


def test_a_discrepancy_states_the_facts(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    r = f.receive(goods, rec, 4)
    with refused("ck_fg_receipt_discrepancy_of_receipt"):  # not a final count
        f.discrepancy(rec, r.counted_by)
    with refused("ck_fg_receipt_discrepancy_of_receipt"):  # nobody counted
        f.discrepancy(_released(goods, 5), user())
    f.receive(goods, rec, 2, final_count=True)
    f.resolve(FgReceiptDiscrepancy.objects.get(qc_release=rec))
    by = FgReceipt.objects.get(final_count=True).counted_by
    with refused("ck_fg_receipt_discrepancy_of_receipt"):  # somebody else
        f.discrepancy(rec, user())
    for wrong in ({"released_qty": 11}, {"counted_qty": 5}):
        with refused("ck_fg_receipt_discrepancy_facts"):
            f.discrepancy(rec, by, **wrong)
    with undone():
        f.discrepancy(rec, by)
    with refused("ck_fg_receipt_discrepancy_counted_by_creator"):
        f.discrepancy(rec, by, created_by=user())
    with refused("ck_fg_receipt_discrepancy_lifecycle"):
        f.discrepancy(rec, by, state="RESOLVED")
    f.receive(goods, rec, 4)  # the missing pieces came
    with refused("ck_fg_receipt_discrepancy_needed"):
        f.discrepancy(rec, by)
    with refused("ck_fg_receipt_discrepancy_fewer_counted"):
        _triggers_off("fg_receipt_discrepancy")
        f.discrepancy(rec, by, counted_qty=10)


def test_a_discrepancy_is_resolved_once_by_somebody_who_did_not_count(
    goods: p.Goods, rec: QualityReleaseRecord
) -> None:
    early = f.receive(goods, rec, 2)
    r = f.receive(goods, rec, 5, final_count=True)
    d, by = FgReceiptDiscrepancy.objects.get(qc_release=rec), user()
    with refused("ck_fg_receipt_discrepancy_resolver_not_counter"):
        f.resolve(d, early.counted_by)
    with refused("ck_fg_receipt_discrepancy_resolved_by_other"):
        _triggers_off("fg_receipt_discrepancy")
        f.resolve(d, r.counted_by)
    with refused("ck_fg_receipt_discrepancy_resolver_is_actor"):
        f.resolve(d, by, resolved_by=user())
    with refused("ck_fg_receipt_discrepancy_returned"):  # the receipt stands
        f.resolve(d, by, resolution="RECEIPT_RETURNED")
    with refused("ck_fg_receipt_discrepancy_goods_found"):  # nothing came since it was opened
        f.resolve(d, by, resolution="GOODS_FOUND")
    with undone():
        f.receive(goods, rec, 1)
        f.resolve(d, by, resolution="GOODS_FOUND")
    with refused("ck_fg_receipt_discrepancy_resolution"):
        f.resolve(d, by, resolution="FORGOTTEN")
    for col in ("resolution", "reason", "resolved_at"):
        with refused("ck_fg_receipt_discrepancy_resolved"):
            f.resolve(d, by, **{col: None})
    with refused("ck_fg_receipt_discrepancy_reason"):
        f.resolve(d, by, reason="xx")
    with refused("ck_fg_receipt_discrepancy_step_columns"):
        _set(d, by, reason=f.REASON)
    for resolution in set(DiscrepancyResolution.values) - {"RECEIPT_RETURNED", "GOODS_FOUND"}:
        with undone():
            f.resolve(d, by, resolution=resolution)
    with refused("ck_fg_receipt_discrepancy_state"):
        _triggers_off("fg_receipt_discrepancy")
        _set(d, by, state="LOST")
    f.resolve(d, by)
    with refused("terminal_immutable"):
        _set(d, by, reason="another reason")


# ======================================================================================== ledger and balance
def test_goods_never_leave_without_their_reason_to_leave(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    """An entry of the delivery side names a pick, a decision of QC or a return."""
    r = f.receive(goods, rec, 6)
    rules = {
        "DISPATCH": "ck_fg_stock_ledger_dispatch_fits",
        "ISSUE_REWORK": "ck_fg_stock_ledger_issue_fits",
        "ISSUE_SCRAP": "ck_fg_stock_ledger_issue_fits",
    }
    for kind in {*FgLedgerKind.values, "UNKNOWN"} - {"RECEIPT", "MOVE", "COUNT_IN", "COUNT_OUT"}:
        with refused(rules.get(kind, "ck_fg_stock_ledger_kind")):
            f.entry(kind, rec, 1, from_location=r.location, reason=f.REASON)


def test_the_shape_of_every_kind() -> None:
    """The CHECK behind the guards."""
    columns = {c for given in SHAPES.values() for c in given}
    assert len(columns) == 10
    who = user().pk

    def insert(kind: str, given: set[str], reason: str | None = "syn reason") -> None:
        _triggers_off("fg_stock_ledger")
        ids = {f"{c}_id": uuid.uuid4() for c in given}  # the FKs wait for the commit, which never comes
        FgStockLedgerEntry.objects.create(
            transaction_id=who, kind=kind, qty=1, serial_id=who, recorded_by_id=who, reason=reason, **ids
        )

    for kind, given in SHAPES.items():
        with transaction.atomic():
            insert(kind, set(given))
            transaction.set_rollback(True)
        for col in OPTIONAL.get(kind, ()):
            with transaction.atomic():
                insert(kind, {*given, col})
                transaction.set_rollback(True)
        for col in columns - set(OPTIONAL.get(kind, ())):
            with pytest.raises(IntegrityError, match="ck_fg_stock_ledger_kind_shape"), transaction.atomic():
                insert(kind, set(given) ^ {col})
        for reason in ("xx", None):
            if reason or kind in NEEDS_REASON:
                with pytest.raises(IntegrityError, match="ck_fg_stock_ledger_reason"), transaction.atomic():
                    insert(kind, set(given), reason)
            else:
                with transaction.atomic():
                    insert(kind, set(given), reason)
                    transaction.set_rollback(True)
    with pytest.raises(IntegrityError, match="ck_fg_stock_ledger_kind"), transaction.atomic():
        insert("UNKNOWN", {"qc_release"})


def test_a_move_keeps_the_sum(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    a, b = f.location(), f.location()
    f.receive(goods, rec, 6, location=a)
    f.move(rec, 4, a, b)
    assert (f.on_hand(rec, a), f.on_hand(rec, b), _entered(rec)) == (2, 4, 6)
    with refused("ck_fg_stock_balance_on_hand_nonneg"):  # no negative stock
        f.move(rec, 3, a, b)
    with refused("ck_fg_stock_balance_on_hand_nonneg"):  # nothing was ever there
        f.move(rec, 1, f.location(), b)
    with refused("ck_fg_stock_ledger_two_locations"):
        f.move(rec, 1, a, a)
    with refused("ck_fg_stock_ledger_qty_pos"):
        f.move(rec, 0, a, b)
    with refused("ck_fg_stock_ledger_qty_pos"):
        f.move(rec, -1, a, b)
    with refused("ck_fg_stock_ledger_serial"):
        f.move(rec, 1, a, b, serial=p.Goods(grades=goods.grades).serial)
    with refused("ck_fg_stock_ledger_release_in_force"):  # a release that does not exist
        f.move(_ghost(rec), 1, a, b)
    with refused("ck_fg_stock_ledger_release_in_force"):  # none at all
        f.entry("MOVE", None, 1, serial=rec.serial, from_location=a, to_location=b, reason=f.REASON)
    f.move(rec, 2, a, b)
    f.step(a, user(), "RETIRED")
    with refused("ck_fg_stock_ledger_to_location_active"):
        f.move(rec, 1, b, a)


def test_goods_leave_quarantine_only_while_their_release_is_active(
    goods: p.Goods, rec: QualityReleaseRecord
) -> None:
    a, b, q = f.location(), f.location(), f.location(kind="QUARANTINE")
    f.receive(goods, rec, 6, location=a)
    h = p.hold(rec)
    f.move(rec, 5, a, q)  # held goods go into quarantine
    f.move(rec, 1, a, b)  # and stay movable in the storage
    with refused("ck_fg_stock_ledger_quarantine_kept"):
        f.move(rec, 5, q, a)
    p.lift(h)
    f.move(rec, 5, q, a)
    assert f.on_hand(rec, a) == 5


def test_nobody_writes_a_balance_directly(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    f.receive(goods, rec, 6)
    b = FgStockBalance.objects.get(qc_release=rec)
    for change in ({"on_hand_qty": 7}, {"on_hand_qty": 6}, {"picked_qty": 0}):
        with refused("ck_fg_stock_balance_ledger_only"):
            _set(b, **change)
    with refused("ck_fg_stock_balance_ledger_only"):
        FgStockBalance.objects.create(
            serial=rec.serial, qc_release=rec, location=f.location(), on_hand_qty=0, created_by=user()
        )
    with refused("ck_fg_stock_balance_pick_exact"):
        _set(b, picked_qty=1)
    # another trigger that writes balances is still bound to the sum
    _raw(
        "CREATE TEMP TABLE syn_poke (qty int);"
        "CREATE FUNCTION pg_temp.syn_poke() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN "
        "UPDATE public.fg_stock_balance SET on_hand_qty = NEW.qty, updated_by_id = created_by_id; "
        "RETURN NEW; END $$;"
        "CREATE TRIGGER syn_poke BEFORE INSERT ON syn_poke FOR EACH ROW EXECUTE FUNCTION pg_temp.syn_poke()"
    )
    with refused("ck_fg_stock_balance_exact"):
        _raw("INSERT INTO syn_poke VALUES (5)")
    _raw("INSERT INTO syn_poke VALUES (6)")
    for sql, rule in (
        ("on_hand_qty = -1", "ck_fg_stock_balance_on_hand_nonneg"),
        ("picked_qty = 7", "ck_fg_stock_balance_picked_within_on_hand"),
        ("picked_qty = -1", "ck_fg_stock_balance_picked_within_on_hand"),
    ):
        with refused(rule):
            _triggers_off("fg_stock_balance")
            _raw(f"UPDATE public.fg_stock_balance SET {sql}")  # noqa: S608 - fixed text


def test_a_location_with_goods_is_not_retired(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    a, b = f.location(), f.location()
    f.receive(goods, rec, 3, location=a)
    with refused("ck_fg_location_empty_to_retire"):
        f.step(a, user(), "RETIRED")
    _set(a, name_fa="نام ساختگی دیگر")
    f.move(rec, 3, a, b)
    f.step(a, user(), "RETIRED")  # its balance row is 0
    assert FgLocation.objects.get(pk=a.pk).status == "RETIRED"


# ======================================================================================== counts
def test_a_count_is_blind_until_the_submit(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    loc, by = f.location(), user()
    f.receive(goods, rec, 6, location=loc)
    c = f.count(loc)
    with refused("ck_fg_count_has_lines"):
        f.submit_count(c)
    ln = f.count_line(c, rec, 5, by=by)
    assert (ln.expected_qty, ln.variance_qty) == (None, None)
    rule = "ck_fg_count_line_expected_by_submit"
    with refused(rule):
        f.count_line(f.count(loc), rec, 5, expected_qty=6, variance_qty=-1)
    with refused(rule):
        _set(ln, expected_qty=6, variance_qty=-1)
    with refused("ck_fg_count_line_counter_only"):  # so every counter stays visible to the approval
        _set(ln, user(), counted_qty=6)
    _set(ln, counted_qty=4, counted_at=Now())
    with refused("ck_fg_count_line_serial"):
        f.count_line(f.count(loc), rec, 5, serial=p.Goods(grades=goods.grades).serial)
    f.submit_count(c)
    ln.refresh_from_db()
    assert (ln.counted_qty, ln.expected_qty, ln.variance_qty) == (4, 6, -2)
    with refused("ck_fg_count_line_open_only"):
        _set(ln, counted_qty=6)
    with refused("ck_fg_count_line_open_only"):
        f.count_line(c, _released(goods, 5), 1)
    for sql in ("variance_qty = 0", "expected_qty = NULL", "expected_qty = -1, variance_qty = 5"):
        with refused("ck_fg_count_line_variance"):
            _triggers_off("fg_count_line")
            _raw(f"UPDATE public.fg_count_line SET {sql}")  # noqa: S608 - fixed text
    retired = f.step(f.location(), user(), "RETIRED")
    with refused("ck_fg_count_location"):
        f.count(retired)


def test_steps_of_a_count(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    loc, by = f.location(), user()
    for start in ("SUBMITTED", "APPROVED", "REJECTED", "CANCELLED"):
        with refused("ck_fg_count_lifecycle"):
            f.count(loc, state=start)
    c = f.count(loc)
    f.count_line(c, rec, 0)
    with refused("ck_fg_count_lifecycle"):
        f.decide_count(c, "APPROVED")
    with refused("ck_fg_count_step_columns"):
        _set(c, submitted_by=by, submitted_at=Now())
    with refused("ck_fg_count_step_by_actor"):
        f.step(c, by, "SUBMITTED", submitted_by=user(), submitted_at=Now())
    with refused("ck_fg_count_submitted"):
        f.step(c, by, "SUBMITTED", submitted_by=by)
    f.submit_count(c)
    with refused("ck_fg_count_state"):
        _triggers_off("fg_count")
        _set(c, by, state="LOST")
    with refused("ck_fg_count_step_columns"):
        _set(c, decision_reason=f.REASON)
    with refused("ck_fg_count_step_by_actor"):
        f.decide_count(c, "REJECTED", by, decided_by=user())
    with refused("ck_fg_count_decided"):
        f.decide_count(c, "REJECTED", decided_at=None)
    for reason in (None, "xx"):
        with refused("ck_fg_count_decision_reason"):
            f.decide_count(c, "REJECTED", decision_reason=reason)
    with undone():
        f.decide_count(c, "REJECTED")
    f.decide_count(c, decision_reason=None)  # no difference, no reason needed
    with refused("terminal_immutable"):
        _set(c, by, decision_reason=f.REASON)


def test_a_count_without_lines_is_cancelled_by_its_starter_only(
    goods: p.Goods, rec: QualityReleaseRecord
) -> None:
    """0911 (F-2): who, when and why are written by the step and never change."""
    c, other = f.count(f.location()), user()
    starter = c.created_by
    with refused("ck_fg_count_cancelled_by_starter"):
        f.cancel_count(c, other)
    with refused("ck_fg_count_step_by_actor"):  # not in the name of the starter
        f.cancel_count(c, other, cancelled_by=starter)
    for missing in ("cancelled_at", "cancel_reason"):
        with refused("ck_fg_count_cancelled"):
            f.cancel_count(c, **{missing: None})
    for reason in ("", "xx", " ساختگی"):
        with refused("ck_fg_count_cancel_reason"):
            f.cancel_count(c, cancel_reason=reason)
    for column, value in (("cancel_reason", f.REASON), ("cancelled_at", Now()), ("cancelled_by", starter)):
        with refused("ck_fg_count_step_columns"):
            _set(c, starter, **{column: value})
    with refused("ck_fg_count_submitted"):
        _triggers_off("fg_count")
        f.cancel_count(c, submitted_by=starter, submitted_at=Now())
    with undone():
        f.count_line(c, rec, 0)
        with refused("ck_fg_count_cancel_without_lines"):
            f.cancel_count(c)
        f.submit_count(c)
        with refused("ck_fg_count_lifecycle"):
            f.cancel_count(c)
    f.cancel_count(c)
    assert (c.state, c.cancelled_by_id, c.cancel_reason) == ("CANCELLED", starter.pk, f.REASON)
    with refused("terminal_immutable"):
        _set(c, starter, cancel_reason="متن دیگر ساختگی")
    with refused("terminal_immutable"):
        _set(c, starter, state="OPEN")
    with refused("ck_fg_count_line_open_only"):
        f.count_line(c, rec, 1)
    assert not FgStockLedgerEntry.objects.exists()
    f.count(c.location)  # the place is free


@pytest.mark.parametrize("state", ["APPROVED", "REJECTED"])
def test_nobody_decides_his_own_count(goods: p.Goods, rec: QualityReleaseRecord, state: str) -> None:
    """DEC-131 (a): approved by another person than who started, counted or submitted it."""
    loc = f.location()
    c = f.count(loc)
    lines = [f.count_line(c, x, 0) for x in (rec, _released(goods, 5))]
    submitter = user()
    f.submit_count(c, submitter)
    for ln in lines:
        with refused("ck_fg_count_decided_by_outsider"):
            f.decide_count(c, state, ln.counted_by)
    for maker in (c.created_by, submitter):
        with refused("ck_fg_count_decided_by_other"):
            f.decide_count(c, state, maker)
    f.decide_count(c, state)


def test_an_approved_count_posts_exactly_its_differences(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    loc, other = f.location(), _released(goods, 5)
    f.receive(goods, rec, 6, location=loc)
    f.receive(goods, other, 5, location=loc)
    c = f.count(loc)
    short, same = f.count_line(c, rec, 4), f.count_line(c, other, 5)
    f.submit_count(c)
    short.refresh_from_db()
    with refused("ck_fg_stock_ledger_count_fits"):  # not approved
        f.difference(short, recorded_by=user())
    with refused("ck_fg_count_posted"):
        f.decide_count(c)
    with refused("ck_fg_count_difference_needs_reason"):
        f.decide_count(c, decision_reason=None)
    wrong: list[dict[str, Any]] = [
        {"qty": 1},
        {"recorded_by": user()},
        {"from_location": f.location()},
        {"kind": "COUNT_IN", "from_location": None, "to_location": loc},
        {"qc_release": other},
        {"count_line": same, "qty": 1},
    ]
    for over in wrong:
        with refused("ck_fg_stock_ledger_count_fits"):
            f.decide_count(c)
            f.difference(FgCountLine.objects.select_related("count").get(pk=short.pk), **over)
    f.approve_count(c)
    assert (f.on_hand(rec, loc), f.on_hand(other, loc), _entered(rec)) == (4, 5, 4)
    entry = FgStockLedgerEntry.objects.get(count_line=short)
    assert (entry.kind, entry.qty, entry.reason) == ("COUNT_OUT", 2, f.REASON)
    with refused("uq_fg_stock_ledger_count_once"):
        f.difference(FgCountLine.objects.get(pk=short.pk))


def test_a_rejected_count_posts_nothing(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    r = f.receive(goods, rec, 6)
    c = f.decide_count(f.counted(r.location, rec, 4), "REJECTED")
    with refused("ck_fg_stock_ledger_count_fits"):
        f.difference(FgCountLine.objects.get(count=c))
    assert f.on_hand(rec, r.location) == 6


def test_a_count_is_not_approved_when_the_stock_changed(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    r = f.receive(goods, rec, 6)
    first, second = f.counted(r.location, rec, 5), f.counted(r.location, rec, 5)
    f.approve_count(first)
    with refused("ck_fg_count_stale"):  # the same missing piece would be taken off twice
        f.approve_count(second)
    f.decide_count(second, "REJECTED")
    assert f.on_hand(rec, r.location) == 5


def test_a_surplus_only_restores_what_counts_took_out(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    """REV-0971: Production and PHASE_08 do not see a count, so pieces beyond the receipts are received."""
    loc, rule = f.location(), "ck_fg_stock_ledger_surplus_restores"
    with refused(rule):  # nothing received yet
        f.approve_count(f.counted(loc, rec, 1))
    f.receive(goods, rec, 8, location=loc)
    c = f.counted(loc, rec, 10)
    with refused(rule):  # within the release, but nobody received the two
        f.approve_count(c)
    f.decide_count(c, "REJECTED")
    f.receive(goods, rec, 2, location=loc)
    f.approve_count(f.counted(loc, rec, 10))
    assert (_entered(rec), _receivable(rec), f.on_hand(rec, loc)) == (10, 0, 10)
    f.approve_count(f.counted(loc, rec, 7))
    other = f.location()
    f.approve_count(f.counted(other, rec, 2))  # two of the three lie elsewhere
    with refused(rule):
        f.approve_count(f.counted(other, rec, 4))
    f.approve_count(f.counted(other, rec, 3))
    with refused(rule):
        f.approve_count(f.counted(loc, rec, 8))
    assert (_entered(rec), f.on_hand(rec, loc), f.on_hand(rec, other)) == (10, 7, 3)


def test_a_surplus_of_one_release_does_not_use_the_shortage_of_another(
    goods: p.Goods, rec: QualityReleaseRecord
) -> None:
    other, loc = _released(goods, 5), f.location()
    f.receive(goods, rec, 6, location=loc)
    f.receive(goods, other, 3, location=loc)
    f.approve_count(f.counted(loc, rec, 5))
    with refused("ck_fg_stock_ledger_surplus_restores"):
        f.approve_count(f.counted(loc, other, 4))
    f.approve_count(f.counted(loc, rec, 6))


def test_the_ledger_never_takes_in_more_than_qc_released(goods: p.Goods, rec: QualityReleaseRecord) -> None:
    """The last limit, behind the guards of every kind: with those switched off it still holds."""
    r = f.receive(goods, rec, 10)
    with refused("ck_fg_stock_ledger_within_release"):
        p.settle()
        for name in ("a_closed", "g_guard"):
            _raw(f"ALTER TABLE public.fg_stock_ledger DISABLE TRIGGER trg_fg_stock_ledger_{name}")
        given = {"to_location": r.location, "count_line_id": uuid.uuid4(), "reason": f.REASON}
        f.entry("COUNT_IN", rec, 1, recorded_by=r.counted_by, **given)


def test_held_goods_are_counted_withdrawn_ones_are_not_posted(
    goods: p.Goods, rec: QualityReleaseRecord
) -> None:
    r = f.receive(goods, rec, 6)
    p.hold(rec)
    f.approve_count(f.counted(r.location, rec, 5))
    assert f.on_hand(rec, r.location) == 5
    gone = _released(goods, 5)
    c = f.counted(r.location, gone, 2)
    p.withdraw(gone)
    with refused("ck_fg_stock_ledger_release_in_force"):
        f.approve_count(c)
    assert FgCount.objects.get(pk=c.pk).state == "SUBMITTED"
