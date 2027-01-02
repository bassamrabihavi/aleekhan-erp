"""One labelled PHASE_06 row set (06.7): used by the backup / restore drill (``ops/backup/drill_seed.py``),
the rollback rehearsal (scenarios K / L) and the least-privilege role check (``ops/db/roles_check.sh``, run as
the app role). SYNTHETIC only («محیط آزمایشی — داده ساختگی», ``SYN`` codes, year 2030): no location, lot,
quantity, unit label, header title, store code or snapshot figure here is a factory value (DEC-015 / 016 /
017 / 095..106; DEC-028 / DEC-046). It does not import the test package (REV-0275).

:func:`seed_phase06` with ``v60_roles=True`` (the engine path, matrix v6.0 holders):

* materials: an APPLIED synthetic Rahkaran item list import of three items (the PHASE_04 engine path, so the
  PHASE_04 provenance invariant holds);
* Rahkaran stock import (06.3 / 06.6 engine): an import profile and a mapping revision proposed by a data
  integration officer and approved by a warehouse manager (maker != checker), then a synthetic stock workbook
  (a price column mapped IGNORED_SENSITIVE: never stored) imported through
  ``import_stock_workbook_with_retry`` -> a VALIDATED batch, raw cells, staging rows and a STAGED snapshot
  (accounting stays DEC-016), one conflict item for the item code that is not in the master;
* warehouse (06.3 engine): a location tree WAREHOUSE > ZONE > RACK > two BINs created through the engine;
  two RELEASED lots received by the synthetic builder (the receipt operation is gated by DEC-017 - the
  ledger rows are written directly, the 0052 triggers still post the balances), a move between the bins
  (engine), a QA hold applied by a QA inspector (engine), a blind CYCLE count started, recorded and submitted
  by a warehouse officer and approved by a warehouse manager (DEC-102 (a): the variance becomes one
  COUNT_ADJUSTMENT entry);
* integration (06.6, ``signals=True``): the outbox is drained (every upstream event of the subscribed types
  becomes a PROCESSED warehouse input signal) and one synthetic ``material.item.status_changed`` event of an
  imported item (its actual status) is consumed (freshness only).

``v60_roles=False`` (rollback rehearsal scenario L): nobody is given a role of matrix v6.0 and no engine use
case runs - the location tree and one received lot with a move are written by the synthetic builders only,
so the 0054 reverse is allowed; ``signals=False`` leaves the 0058 tables empty (the outbox is not drained).

Returns counts only (no id, no label, no code).
"""

from __future__ import annotations

import datetime as dt
import io
import tempfile
import uuid
from pathlib import Path
from typing import Any

SYN = "(محیط آزمایشی — داده ساختگی)"
SHEET = "SyntheticStock"
UNIT_LABEL = "واحد آزمایشی"
HEADERS = (
    ("کد کالا ساختگی", "item_code"),
    ("نام کالا ساختگی", "item_name"),
    ("واحد ساختگی", "uom_label"),
    ("انبار ساختگی", "store_code"),
    ("اول دوره ساختگی", "opening_qty"),
    ("وارده ساختگی", "inbound_qty"),
    ("صادره ساختگی", "outbound_qty"),
    ("مانده ساختگی", "closing_qty"),
    ("قیمت واحد ساختگی", "IGNORED_SENSITIVE"),  # never stored, never staged
)


def stock_workbook(rows: list[list[Any]]) -> bytes:
    """Row 1 a title, row 2 the synthetic headers, rows 3.. ``rows`` (openpyxl, no macro, no formula)."""
    import openpyxl

    book = openpyxl.Workbook()
    ws = book.active
    assert ws is not None
    ws.title = SHEET
    ws.cell(row=1, column=1, value=f"گزارش موجودی {SYN}")
    for c, (h, _t) in enumerate(HEADERS, start=1):
        ws.cell(row=2, column=c, value=h)
    for r, row in enumerate(rows, start=3):
        for c, v in enumerate(row, start=1):
            ws.cell(row=r, column=c, value=v)
    buf = io.BytesIO()
    book.save(buf)
    return buf.getvalue()


def _items(tag: str) -> list[Any]:
    from platform_core.devtools.phase04_engine import import_items
    from platform_core.material.models import MaterialItem

    before = set(MaterialItem.objects.values_list("pk", flat=True))
    with tempfile.TemporaryDirectory() as tmp:  # outside the repository; deleted at once
        import_items(Path(tmp), label=tag.lower())
    return list(MaterialItem.objects.exclude(pk__in=before).order_by("code"))


def _location_tree(caller: Any, tag: str) -> tuple[Any, Any]:
    from platform_core.warehouse import postings as post

    def make(kind: str, parent: Any, n: str) -> Any:
        return post.create_location(
            caller,
            code=f"SYN-{tag}-{kind[:2]}{n}",
            name_fa=f"مکان {SYN}",
            kind=kind,
            parent_id=parent.pk if parent is not None else None,
        )

    wh = make("WAREHOUSE", None, "1")
    zone = make("ZONE", wh, "1")
    rack = make("RACK", zone, "1")
    return make("BIN", rack, "1"), make("BIN", rack, "2")


def _builder_tree(tag: str) -> tuple[Any, Any]:
    from platform_core.devtools import phase06_factories as f6

    wh = f6.location("WAREHOUSE", code=f"SYN-{tag}-WA1")
    zone = f6.location("ZONE", wh, code=f"SYN-{tag}-ZO1")
    rack = f6.location("RACK", zone, code=f"SYN-{tag}-RA1")
    return f6.location("BIN", rack, code=f"SYN-{tag}-BI1"), f6.location("BIN", rack, code=f"SYN-{tag}-BI2")


def _import_stock(dio: Any, whm: Any, items: list[Any], tag: str) -> None:
    from platform_core.integration import phase06_import as imp

    unit = items[0].base_uom_id
    prof = imp.create_import_profile(
        dio.caller,
        code=f"syn_stock_{tag.lower()}",
        name_fa=f"پروفایل {SYN}",
        target="RAHKARAN_STOCK_SNAPSHOT",
    )
    rev = imp.propose_profile_revision(
        dio.caller,
        prof.pk,
        sheet_name=SHEET,
        header_row=2,
        header_mappings=[{"source_header": h, "target_field": t} for h, t in HEADERS],
        unit_declarations=[{"source_label": UNIT_LABEL, "uom": unit}],
        change_reason=f"نگاشت {SYN}",
    )
    imp.decide_profile_revision(whm.caller, rev.pk, approve=True, expected_version=rev.row_version)
    content = stock_workbook(
        [
            [items[0].code, f"نام {SYN}", UNIT_LABEL, "SYN-ST", 5, 3, 2, 6, 1234],
            [f"SYN-{tag}-NOT-IN-MASTER", f"نام {SYN}", UNIT_LABEL, "SYN-ST", 1, 0, 0, 1, 7],
        ]
    )
    run = imp.import_stock_workbook_with_retry(
        dio.caller,
        prof.pk,
        content=content,
        original_name=f"syn-{tag.lower()}.xlsx",
        source_as_of=dt.datetime(2030, 1, 5, 6, 0, tzinfo=dt.UTC),
    )
    assert run.result.created, "the synthetic stock workbook must be a new batch"


def _emit_material_status(item: Any) -> None:
    from platform_core.engine.context import Actor, RequestContext
    from platform_core.engine.uow import unit_of_work

    with unit_of_work(RequestContext(Actor.system())) as uow:
        uow.audit(
            action="material.item.status_changed.synthetic",
            resource_type="material.item",
            resource_id=str(item.pk),
        )
        uow.emit(
            event_type="material.item.status_changed",
            aggregate_type="material.item",
            aggregate_id=str(item.pk),
            aggregate_version=1,
            payload={"id": str(item.pk), "status": item.status},
        )


def seed_phase06(*, label: str = "drill", v60_roles: bool = True, signals: bool = True) -> dict[str, int]:
    """The labelled PHASE_06 row set (module docstring). Returns counts only."""
    from platform_core.devtools import phase05_factories as f5
    from platform_core.devtools import phase06_factories as f6
    from platform_core.devtools.phase01_factories import user
    from platform_core.devtools.phase02_engine import holder
    from platform_core.integration import dispatcher
    from platform_core.warehouse import holds
    from platform_core.warehouse import postings as post
    from platform_core.warehouse.integration_models import WarehouseInputSignal
    from platform_core.warehouse.models import CycleCount, MaterialLot, StockLedgerEntry

    f5.ensure_phase05_catalogue()
    f6.ensure_phase06_catalogue()
    tag = ("".join(ch for ch in label.upper() if ch.isalnum())[:6] or "SYN") + uuid.uuid4().hex[:3].upper()
    if not v60_roles:
        by = user()
        b1, b2 = _builder_tree(tag)
        mat, _unit = f6.material()
        lt, _where, _entry = f6.received_lot("10", b1, by=by, material=mat)
        f6.move(lt, b1, b2, "4", by)
        return _counts(signals=False)
    who, whm, qa, dio = (
        holder("warehouse_officer"),
        holder("warehouse_manager"),
        holder("qa_inspector"),
        holder("data_integration_officer"),
    )
    items = _items(tag)
    assert len(items) >= 2, "the synthetic item import must create materials"
    _import_stock(dio, whm, items, tag)
    b1, b2 = _location_tree(who.caller, tag)
    lots = []
    for item in items[:2]:
        lt, _where, _entry = f6.received_lot("10", b1, by=who.user, material=item)
        lots.append(lt)
    post.move_stock(
        who.caller,
        lot_id=lots[0].pk,
        qty_="4",
        uom=lots[0].uom_id,
        from_location_id=b1.pk,
        to_location_id=b2.pk,
        reason=f"جابه‌جایی {SYN}",
        idempotency_key=uuid.uuid4(),
    )
    holds.apply_quality_hold(qa.caller, lot_id=lots[1].pk, reason=f"نگهداشت {SYN}")
    count = post.start_count(
        who.caller, kind="CYCLE", scope_location_id=b2.pk, blind=True, note=f"شمارش {SYN}"
    )
    post.record_count_line(
        who.caller, count.pk, material_id=lots[0].material_id, location_id=b2.pk, counted_qty="3",
        uom=lots[0].uom_id, lot_id=lots[0].pk,
    )  # fmt: skip
    count = CycleCount.objects.get(pk=count.pk)
    count = post.submit_count(who.caller, count.pk, expected_version=count.row_version)
    post.approve_count(whm.caller, count.pk, expected_version=count.row_version, note=f"تأیید {SYN}")
    if signals:
        dispatcher.drain()  # the upstream events of the world (PHASE_02 / 04 / 05) become input signals
        _emit_material_status(items[0])
        dispatcher.drain()
        assert WarehouseInputSignal.objects.exists()
    assert MaterialLot.objects.filter(pk__in=[x.pk for x in lots]).count() == 2
    assert StockLedgerEntry.objects.filter(kind="COUNT_ADJUSTMENT_OUT").exists()
    return _counts(signals=signals)


def _counts(*, signals: bool) -> dict[str, int]:
    from platform_core.warehouse.integration_models import WarehouseInputSignal
    from platform_core.warehouse.models import MaterialLot, StockLedgerEntry, WarehouseLocation

    return {
        "locations": WarehouseLocation.objects.count(),
        "lots": MaterialLot.objects.count(),
        "ledger_entries": StockLedgerEntry.objects.count(),
        "signals": WarehouseInputSignal.objects.count() if signals else 0,
    }
