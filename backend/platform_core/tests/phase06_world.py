"""Synthetic PHASE_06 world for the 06.3 engine tests (not a test module). Every value is SYNTHETIC
(«محیط آزمایشی — داده ساختگی»): locations, lots, quantities, units, grades, item / store codes, header
titles and snapshot figures are invented test inputs, never a factory value (every PHASE_06 P0 decision
APPROVED - DEC-015 / 016 / 017 / 095 / 096 / 097 / 098 / 101 / 106; DEC-099 .. 105 not yet asked; DEC-028 /
DEC-046).

* :func:`catalogue` - the PHASE_01..06 catalogue after a transactional flush.
* :func:`grant_withheld` - TEST-ONLY: the five matrix v6.0 permissions that 0054 grants to NOBODY are granted
  to their section-14 roles on the throw-away test database (06.8: matrix v6.1 / 0060 already grants
  ``warehouse.issue.post`` and ``warehouse.opening.post``, v6.2 / 0061 ``warehouse.receipt.post``; the two
  still withheld - QA release, requirement run - are added here), so the engine path behind the *rule* gate
  can be exercised. The real grant is a later matrix version.
* :func:`open_rules` - TEST-ONLY: the reviewed rule registry (``engine/rules.APPROVED_RULE_DECISIONS``) with
  the given decisions, monkeypatched for one test (06.8 final wiring: the production registry opens every
  PHASE_06 P0 decision).
* :func:`synthetic_stock_workbook` - a hand-made SYNTHETIC Rahkaran-like stock export (openpyxl), with a
  formula column whose cached values are written into the sheet XML (as Excel would after a recalculation)
  and a price column that the import profile maps IGNORED_SENSITIVE.
"""

from __future__ import annotations

import datetime as dt
import io
import re
import uuid
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from importlib import import_module
from types import MappingProxyType
from typing import Any

import pytest
from django.conf import settings
from django.db import connection, transaction

from platform_core.commercial import orders
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase03_factories as f3
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase06_factories as f6
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools import phase08_factories as f8
from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.devtools.phase01_factories import SYN, user
from platform_core.devtools.phase02_engine import Who, chain, holder
from platform_core.engine import rules
from platform_core.engineering.models import TechnicalPackage
from platform_core.identity.models import Role, RolePermission
from platform_core.material.models import MaterialItem, MaterialUom
from platform_core.product_identity.models import Serial
from platform_core.warehouse.models import WarehouseLocation

from .phase08_names import V80

T0 = f6.T0


def catalogue() -> None:
    ensure_catalogue()
    f2.ensure_phase02_catalogue()
    f3.ensure_phase03_catalogue()
    f4.ensure_phase04_catalogue()
    f5.ensure_phase05_catalogue()
    f6.ensure_phase06_catalogue()
    f7.ensure_phase07_catalogue()
    f8.ensure_phase08_catalogue()


def grant_withheld() -> None:
    """TEST-ONLY (module docstring)."""
    from platform_core.tests.conftest import assert_throwaway_test_db

    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    v60 = import_module("platform_core.migrations.0054_dec094_matrix_v60")
    quality = {a for _role, a in V80.EXTRA_GRANTS}  # matrix 8.0 decided who gets these
    cells = {a: v60.MATRIX[a] for a in v60.WITHHELD if a not in quality}
    todo = [
        (role, action)
        for action, codes in cells.items()
        for role in Role.objects.filter(code__in=codes)
        if not RolePermission.objects.filter(role=role, permission_id=action).exists()
    ]
    if not todo:
        return
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
        try:
            for role, action in todo:
                RolePermission.objects.create(role=role, permission_id=action, grant_mode="SCOPE")
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            cur.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
            # back to the default: every deferrable constraint of the schema is INITIALLY DEFERRED (no
            # deferrable-initially-immediate one exists), so e.g. the serial counter guard fires at commit
            cur.execute("SET CONSTRAINTS ALL DEFERRED")


def open_rules(monkeypatch: pytest.MonkeyPatch, *decisions: str) -> None:
    monkeypatch.setattr(
        rules, "APPROVED_RULE_DECISIONS", MappingProxyType({d: "06.3 test (synthetic)" for d in decisions})
    )


ALL_GATES = (
    "DEC-015",
    "DEC-016",
    "DEC-017",
    "DEC-095",
    "DEC-096",
    "DEC-097",
    "DEC-098",
    "DEC-101",
    "DEC-106",
)


@dataclass(frozen=True)
class People:
    who: Who  # warehouse officer
    who2: Who
    whm: Who  # warehouse manager
    whm2: Who
    qa: Who  # inspects and applies holds
    qm: Who  # quality manager: releases holds and sets the lot grade (matrix 8.0, DEC-143)
    both: Who  # one person with both roles: still never decides on his own hold
    dio: Who  # data integration officer
    dio2: Who
    supo: Who  # supply officer
    po: Who


def people() -> People:
    return People(
        who=holder("warehouse_officer"),
        who2=holder("warehouse_officer"),
        whm=holder("warehouse_manager"),
        whm2=holder("warehouse_manager"),
        qa=holder("qa_inspector"),
        qm=holder("quality_manager"),
        both=holder("qa_inspector", "quality_manager"),
        dio=holder("data_integration_officer"),
        dio2=holder("data_integration_officer"),
        supo=holder("supply_officer"),
        po=holder("planning_officer"),
    )


def holder_whm() -> Who:
    return holder("warehouse_manager")


def bin_() -> WarehouseLocation:
    return f6.bin_location()


def stock_material(**over: Any) -> tuple[MaterialItem, MaterialUom]:
    unit = f4.uom("AREA")
    return f4.material(unit, **over), unit


# ------------------------------------------------------------------------------------------- demand
def released_demand(po: Who, materials: Sequence[tuple[MaterialItem, str]], quantity: int = 2) -> Serial:
    """A serial of a RELEASED_TO_PLAN order line (``planning_demand_v``) whose style revision has a RELEASED
    synthetic package; its BOM has one PART node with one RESOLVED line per (material, net qty) with a
    zero waste (LINE source). Returns the serial; the order quantity is ``quantity``."""
    s, _r = chain()
    co = holder("commercial_officer")
    o = orders.create_order(
        co.caller,
        customer_id=f2.customer().pk,
        order_type="series_production",
        order_date=dt.date(2030, 1, 10),
        customer_representative_name=f"نماینده ساختگی {SYN}",
    )
    o.refresh_from_db()
    orders.add_line(
        co.caller,
        o.pk,
        expected_version=o.row_version,
        style_id=s.pk,
        quantity=quantity,
        requested_due_date=dt.date(2030, 6, 1),
    )
    o.refresh_from_db()
    o = orders.validate_order(co.caller, o.pk, expected_version=o.row_version)
    o = orders.confirm_order(po.caller, o.pk, expected_version=o.row_version)
    o = orders.release_order(po.caller, o.pk, expected_version=o.row_version)
    from platform_core.commercial.models import CustomerOrderLine

    ln = CustomerOrderLine.objects.get(order=o, status="CONFIRMED")
    assert ln.serial_id is not None
    ser = Serial.objects.get(pk=ln.serial_id)
    pkg = f6.released_package(ser.style_revision, user(), user())
    rev_id = pkg.released_bom_revision_id
    from platform_core.engineering.bom_models import BomRevision

    assert rev_id is not None
    rev = BomRevision.objects.get(pk=rev_id)
    root = f4.root(rev)
    count_unit = f4.uom("COUNT")
    for i, (mat, net) in enumerate(materials, start=1):
        part = f4.node(root, count_unit, qty="1")
        f4.line(
            part,
            "EXTRA_LEATHER",
            i,
            material=mat,
            material_code_snapshot=mat.code,
            resolution="RESOLVED",
            net_qty=Decimal(net),
            qty_uom_id=mat.base_uom_id,
            waste_source="LINE",
            waste_rate=Decimal(0),
            waste_reason=f"مقدار ساختگی {SYN}",
        )
    assert TechnicalPackage.objects.get(pk=pkg.pk).status == "RELEASED"
    return ser


# ------------------------------------------------------------------------------------------- workbook
HEADERS = (
    "کد کالا ساختگی",
    "نام کالا ساختگی",
    "واحد ساختگی",
    "انبار ساختگی",
    "اول دوره ساختگی",
    "وارده ساختگی",
    "صادره ساختگی",
    "مانده ساختگی",
    "قیمت واحد ساختگی",  # never stored, never staged (IGNORED_SENSITIVE)
)
TARGETS = (
    "item_code",
    "item_name",
    "uom_label",
    "store_code",
    "opening_qty",
    "inbound_qty",
    "outbound_qty",
    "closing_qty",
    "IGNORED_SENSITIVE",
)
SHEET = "SyntheticStock"
UNIT_LABEL = "واحد آزمایشی"


def mapping() -> list[dict[str, str]]:
    return [{"source_header": h, "target_field": t} for h, t in zip(HEADERS, TARGETS, strict=True)]


def synthetic_stock_workbook(rows: Sequence[Sequence[Any]], *, headers: Sequence[str] = HEADERS) -> bytes:
    """Row 1: a title; row 2: the headers; rows 3..: ``rows``. A closing value given as ``("=", cached)``
    becomes the formula ``=E{r}+F{r}-G{r}`` with ``cached`` as its cached value."""
    import openpyxl

    book = openpyxl.Workbook()
    ws = book.active
    assert ws is not None
    ws.title = SHEET
    ws.cell(row=1, column=1, value=f"گزارش موجودی {SYN}")
    for c, h in enumerate(headers, start=1):
        ws.cell(row=2, column=c, value=h)
    cached: dict[str, str] = {}
    for r, row in enumerate(rows, start=3):
        for c, v in enumerate(row, start=1):
            if isinstance(v, tuple) and v[0] == "=":
                ref = f"H{r}"
                ws.cell(row=r, column=c, value=f"=E{r}+F{r}-G{r}")
                cached[ref] = str(v[1])
            elif v is not None:
                ws.cell(row=r, column=c, value=v)
    buf = io.BytesIO()
    book.save(buf)
    return _with_cached(buf.getvalue(), cached)


def _with_cached(content: bytes, cached: Mapping[str, str]) -> bytes:
    src = zipfile.ZipFile(io.BytesIO(content))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                text = data.decode("utf-8")
                for ref, value in cached.items():
                    text, n = re.subn(
                        rf'(<c r="{ref}"[^>]*>)(<f>[^<]*</f>)<v ?/>', rf"\g<1>\g<2><v>{value}</v>", text
                    )
                    assert n == 1, ref
                data = text.encode("utf-8")
            dst.writestr(item, data)
    return out.getvalue()


def key() -> uuid.UUID:
    return uuid.uuid4()


# ------------------------------------------------------------------------------------------- DEC-095 (c)
@dataclass(frozen=True)
class SnapLine:
    """One SYNTHETIC snapshot line: ``material`` None = UNMATCHED; ``closing`` None = INCOMPLETE."""

    material: MaterialItem | None
    closing: str | None
    opening: str = "0"
    inbound: str = "0"
    outbound: str = "0"
    uom: str | None = None  # default: the material's base unit
    match: str | None = None  # default: MATCHED / UNMATCHED by material


def accounted_snapshot(
    lines: Sequence[SnapLine], *, uploader: Who, accountant: Who, account: bool = True
) -> Any:
    """A SYNTHETIC Rahkaran snapshot of a VALIDATED batch uploaded by ``uploader`` with ``lines``, then
    ACCOUNTED by ``accountant`` (the DEC-016 accounting itself is exercised elsewhere; here only its result
    is needed for the DEC-095 (c) opening). Returns the snapshot."""
    import hashlib

    from django.db.models.functions import Now

    from platform_core.integration.models import StagingRow
    from platform_core.warehouse.models import SourceSnapshot, SourceSnapshotLine

    batch, row0 = f6.rahkaran_batch(uploader.user, status="VALIDATED")
    snap = f6.snapshot(batch, line_count=len(lines))
    for i, ln in enumerate(lines, start=2):
        row = (
            row0
            if i == 2
            else StagingRow.objects.create(
                batch=batch,
                sheet_name="SyntheticSheet",
                row_number=i,
                payload={"synthetic": True, "n": i},
                payload_sha256=hashlib.sha256(f"synthetic-{i}".encode()).hexdigest(),
            )
        )
        o, inn, out = Decimal(ln.opening), Decimal(ln.inbound), Decimal(ln.outbound)
        c = Decimal(ln.closing) if ln.closing is not None else None
        check = "INCOMPLETE" if c is None else ("OK" if c == o + inn - out else "MISMATCH")
        unit = ln.uom if ln.uom is not None else (ln.material.base_uom_id if ln.material else None)
        SourceSnapshotLine.objects.create(
            snapshot=snap,
            staging_row=row,
            source_cell_ref=f"H{i}",
            material=ln.material,
            item_code_text=ln.material.code if ln.material else f"SYN-UNKNOWN-{i}",
            uom_label=UNIT_LABEL,
            uom_id=unit,
            store_code_text="SYN-ST",
            opening_qty=o,
            inbound_qty=inn,
            outbound_qty=out,
            closing_qty=c,
            balance_check=check,
            match_status=ln.match or ("MATCHED" if ln.material else "UNMATCHED"),
        )
    if account:
        SourceSnapshot.objects.filter(pk=snap.pk).update(
            status="ACCOUNTED", accounted_by_id=accountant.user.pk, accounted_at=Now()
        )
    snap.refresh_from_db()
    return snap


def warehouse_root() -> WarehouseLocation:
    return f6.location("WAREHOUSE")
