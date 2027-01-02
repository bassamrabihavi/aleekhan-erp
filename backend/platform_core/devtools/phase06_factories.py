"""Synthetic PHASE_06 builders (06.2). Every value here is SYNTHETIC and labelled «محیط آزمایشی — داده
ساختگی»: no real location, lot, roll, quantity, unit, conversion factor, grade, supplier, Rahkaran item /
store code, header title or snapshot figure (DEC-015 / 016 / 017 / 094..106 are OPEN; DEC-028 / DEC-046).
Synthetic codes start with ``SYN`` so they read as test data at a glance; quantities are arbitrary small
test numbers.

* :func:`ensure_phase06_catalogue`: 0053 seeds nothing; after a transactional flush the 0006 Rahkaran stock
  source (``rahkaran_excel``, READ_ONLY) and the 0054 matrix v6.0 (DEC-094 APPROVED; no user assigned) are
  re-created with their frozen values.
* The builders write rows directly (the 06.3 engine owns use cases, permissions, audit and outbox).
* :func:`released_package` is TEST-ONLY: it marks a synthetic package RELEASED with the package guard triggers
  skipped for one statement on the throw-away test database (the real release path is the PHASE_04 engine).
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from importlib import import_module
from typing import Any

from django.conf import settings
from django.db import connection
from django.db.models.functions import Now

from platform_core.engineering.models import TechnicalPackage
from platform_core.identity.models import Permission, Role, RolePermission, User
from platform_core.integration.models import ImportBatch, IntegrationSource, StagingRow
from platform_core.material.models import MaterialItem, MaterialUom
from platform_core.product_identity.models import Serial
from platform_core.warehouse.models import (
    GapCase,
    GapReceiptAllocation,
    MaterialLot,
    MaterialReceipt,
    MaterialReservation,
    Separation,
    SeparationLine,
    SourceSnapshot,
    StockLedgerEntry,
    WarehouseLocation,
)

from . import phase04_factories as f4
from . import phase05_factories as f5
from .phase01_factories import SYN, user

__all__ = ["SYN"]

T0 = datetime(2030, 4, 1, 8, 0, tzinfo=UTC)  # synthetic clock, never a factory date


def _n() -> str:
    return secrets.token_hex(4)


def ensure_phase06_catalogue() -> None:
    """0053 seeds nothing; the PHASE_06 snapshot source is the 0006 ``rahkaran_excel`` row and the matrix
    is v6.0 of 0054 + v6.1 of 0060 + v6.2 of 0061 + v6.3 of 0062 + v6.4 of 0064 (frozen values). Call after
    ``ensure_phase05_catalogue`` (re-used roles 5.0 -> 6.0 -> 6.1 -> 6.2; production / planning manager ->
    6.3 -> 6.4; engineering officer / approver -> 6.4)."""
    from .phase03_factories import _ensure_matrix_v30

    v60 = import_module("platform_core.migrations.0054_dec094_matrix_v60")
    if not Permission.objects.filter(action__in=list(v60.PERMISSIONS)).exists():
        _ensure_matrix_v30(v60)  # generic: permissions, new roles, grants (WITHHELD stays ungranted), -> 6.0
    _ensure_matrix_v61()
    _ensure_matrix_v62()
    _ensure_matrix_v63()
    _ensure_matrix_v64()
    seed = import_module("platform_core.migrations.0006_seed_integration_sources")
    row = next(r for r in seed.SEEDED if r["code"] == "rahkaran_excel")
    IntegrationSource.objects.get_or_create(
        code=row["code"],
        defaults={
            **{k: v for k, v in row.items() if k != "code"},
            "direction": "READ_ONLY",
            "threshold_basis": "TECHNICAL_DEFAULT",
        },
    )


def _ensure_matrix_v61() -> None:
    """06.8: matrix v6.1 of 0060 (DEC-015 (a) APPROVED) on top of v6.0 - the two grants and the three roles on
    6.1, same frozen values, same owner-only bypass as the migration (test DB owner). Idempotent."""
    _ensure_matrix_step(import_module("platform_core.migrations.0060_dec015_matrix_v61"))


def _ensure_matrix_v62() -> None:
    """06.8 final wiring: matrix v6.2 of 0061 (DEC-017 (b) APPROVED) on top of v6.1 - the receipt grant, the
    DEC-098 (a) row ``warehouse.gap.cancel`` (+ its manager grant, the close relabelled) and the two warehouse
    roles on 6.2. Idempotent."""
    v62 = import_module("platform_core.migrations.0061_dec017_matrix_v62")
    if not Permission.objects.filter(action__in=list(v62.GRANTS)).exists():
        return  # v6.0 not seeded (keeps the helper total, like _ensure_matrix_step)
    for action, (desc, mfa, ba, sod) in v62.NEW_PERMISSIONS.items():
        Permission.objects.get_or_create(
            action=action,
            defaults={
                "module": action.split(".")[0],
                "description_fa": desc,
                "sensitivity": "",
                "mfa_step_up": mfa,
                "business_approval": ba,
                "maker_checker": sod,
                "matrix_version": v62.MATRIX_VERSION,
                "decision_id": v62.NEW_PERMISSION_DECISION,
            },
        )
    for action, (_old, new) in v62.RELABEL.items():
        # read first: the app role may not write platform_permission (roles_check); an UPDATE needs the grant
        # even when it matches no row, so issue it only on a real change
        if Permission.objects.filter(action=action).exclude(description_fa=new).exists():
            Permission.objects.filter(action=action).update(description_fa=new)
    _ensure_matrix_step(v62, extra=v62.NEW_GRANTS)


def _ensure_matrix_v63() -> None:
    """DEC-011 signed sheet item 5: matrix v6.3 of 0062 on top of v6.2 - ``engineering.time_standard.publish``
    moves from production_manager to planning_manager (+ the two reads of the publisher), both roles on 6.3.
    Same frozen values and owner-only bypass as the migration (test DB owner). Read first: idempotent, and
    nothing is written when the catalogue is already v6.3 (the app role may not write the guarded tables,
    roles_check)."""
    v63 = import_module("platform_core.migrations.0062_dec011_matrix_v63")
    roles = {r.code: r for r in Role.objects.filter(code__in=list(v63.ROLES))}
    if len(roles) != len(v63.ROLES) or Permission.objects.filter(action__in=list(v63.GRANTS)).count() != len(
        v63.GRANTS
    ):
        return  # v4.0 / v5.0 not seeded (keeps the helper total, like _ensure_matrix_step)
    revoke = [
        (roles[code], action)
        for action, codes in v63.REVOKES.items()
        for code in codes
        if RolePermission.objects.filter(role=roles[code], permission_id=action).exists()
    ]
    todo = [
        (roles[code], action)
        for action, codes in v63.GRANTS.items()
        for code in codes
        if not RolePermission.objects.filter(role=roles[code], permission_id=action).exists()
    ]
    stale = [c for c, r in roles.items() if r.matrix_version == v63.PREVIOUS_VERSIONS[c]]
    if not revoke and not todo and not stale:
        return
    with connection.cursor() as cur:
        cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
        try:
            for role, action in revoke:
                cur.execute(
                    "DELETE FROM platform_role_permission WHERE role_id = %s AND permission_action = %s",
                    [role.pk, action],
                )
            for role, action in todo:
                RolePermission.objects.create(role=role, permission_id=action, grant_mode="SCOPE")
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            cur.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
        cur.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
        try:
            Role.objects.filter(code__in=stale).update(matrix_version=v63.MATRIX_VERSION)
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            cur.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")
            cur.execute("SET CONSTRAINTS ALL DEFERRED")


def _ensure_matrix_v64() -> None:
    """DEC-011 signed sheet item 6: matrix v6.4 of 0064 on top of v6.3 - the three style time group
    permissions (read / manage / approve) and their grants, the four roles on 6.4. Same frozen values and
    owner-only bypass as the migration (test DB owner). Read first: idempotent, nothing is written when the
    catalogue is already v6.4 (the app role may not write the guarded tables, roles_check)."""
    v64 = import_module("platform_core.migrations.0064_dec011_style_time_groups")
    roles = {r.code: r for r in Role.objects.filter(code__in=list(v64.ROLES))}
    if len(roles) != len(v64.ROLES):
        return  # v4.0 / v5.0 not seeded (keeps the helper total, like _ensure_matrix_step)
    for action, (desc, mfa, ba, sod) in v64.NEW_PERMISSIONS.items():
        if not Permission.objects.filter(action=action).exists():
            Permission.objects.create(
                action=action,
                module=action.split(".")[0],
                description_fa=desc,
                sensitivity="",
                mfa_step_up=mfa,
                business_approval=ba,
                maker_checker=sod,
                matrix_version=v64.MATRIX_VERSION,
                decision_id=v64.DECISION,
            )
    todo = [
        (roles[code], action)
        for action, codes in v64.GRANTS.items()
        for code in codes
        if not RolePermission.objects.filter(role=roles[code], permission_id=action).exists()
    ]
    stale = [c for c, r in roles.items() if r.matrix_version == v64.PREVIOUS_VERSIONS[c]]
    if not todo and not stale:
        return
    with connection.cursor() as cur:
        cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
        try:
            for role, action in todo:
                RolePermission.objects.create(role=role, permission_id=action, grant_mode="SCOPE")
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            cur.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
        cur.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
        try:
            Role.objects.filter(code__in=stale).update(matrix_version=v64.MATRIX_VERSION)
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            cur.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")
            cur.execute("SET CONSTRAINTS ALL DEFERRED")


def _ensure_matrix_step(v61: Any, *, extra: dict[str, tuple[str, ...]] | None = None) -> None:
    """One additive matrix step (``GRANTS`` / ``ROLES`` / ``PREVIOUS_VERSION`` / ``MATRIX_VERSION`` of the
    migration module ``v61``, plus ``extra`` grants of rows the step itself adds) after a transactional
    flush."""
    roles = {r.code: r for r in Role.objects.filter(code__in=list(v61.ROLES))}
    if len(roles) != len(v61.ROLES) or not Permission.objects.filter(action__in=list(v61.GRANTS)).exists():
        return
    todo = [
        (roles[code], action)
        for action, codes in {**v61.GRANTS, **(extra or {})}.items()
        for code in codes
        if not RolePermission.objects.filter(role=roles[code], permission_id=action).exists()
    ]
    stale = [c for c, r in roles.items() if r.matrix_version == v61.PREVIOUS_VERSION]
    if not todo and not stale:
        return
    with connection.cursor() as cur:
        cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
        try:
            for role, action in todo:
                RolePermission.objects.create(role=role, permission_id=action, grant_mode="SCOPE")
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            cur.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
        cur.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
        try:
            Role.objects.filter(code__in=stale).update(matrix_version=v61.MATRIX_VERSION)
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            cur.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")
            cur.execute("SET CONSTRAINTS ALL DEFERRED")


# ------------------------------------------------------------------------------------------- locations
def location(
    kind: str = "WAREHOUSE", parent: WarehouseLocation | None = None, **over: Any
) -> WarehouseLocation:
    data: dict[str, Any] = {
        "code": f"SYN-{kind[:2]}-{_n().upper()}",
        "name_fa": f"مکان ساختگی {SYN}",
        "kind": kind,
        "parent": parent,
    }
    data.update(over)
    return WarehouseLocation.objects.create(**data)


def bin_location(**over: Any) -> WarehouseLocation:
    """WAREHOUSE > ZONE > RACK > BIN; returns the BIN."""
    wh = location("WAREHOUSE")
    zone = location("ZONE", wh)
    rack = location("RACK", zone)
    return location("BIN", rack, **over)


# ------------------------------------------------------------------------------------------- material / lots
def material(group: str = "AREA") -> tuple[MaterialItem, MaterialUom]:
    unit = f4.uom(group)
    return f4.material(unit), unit


def receipt(by: User, **over: Any) -> MaterialReceipt:
    data: dict[str, Any] = {"receipt_no": f"SYN-RC-{_n()}", "received_at": T0, "posted_by": by}
    data.update(over)
    return MaterialReceipt.objects.create(**data)


def lot(mat: MaterialItem, by: User, quality: str = "RELEASED", **over: Any) -> MaterialLot:
    data: dict[str, Any] = {
        "material": mat,
        "lot_no": f"SYN-LOT-{_n()}",
        "lot_kind": "LOT",
        "uom_id": mat.base_uom_id,
        "quality_status": quality,
        "created_by": by,
    }
    data.update(over)
    return MaterialLot.objects.create(**data)


def post(kind: str, lt: MaterialLot, qty: str, by: User, **over: Any) -> StockLedgerEntry:
    data: dict[str, Any] = {
        "transaction_id": uuid.uuid4(),
        "kind": kind,
        "material_id": lt.material_id,
        "lot": lt,
        "qty": Decimal(qty),
        "uom_id": lt.uom_id,
        "occurred_at": T0,
        "recorded_by": by,
    }
    data.update(over)
    return StockLedgerEntry.objects.create(**data)


def received_lot(
    qty: str = "10", at: WarehouseLocation | None = None, *, by: User | None = None, **lot_over: Any
) -> tuple[MaterialLot, WarehouseLocation, StockLedgerEntry]:
    """A RELEASED synthetic lot with ``qty`` received into ``at`` (a new BIN by default)."""
    by = by or user()
    where = at or bin_location()
    mat = lot_over.pop("material", None) or material()[0]
    rc = receipt(by)
    lt = lot(mat, by, receipt=rc, **lot_over)
    entry = post("RECEIPT", lt, qty, by, to_location=where, receipt=rc)
    return lt, where, entry


def move(
    lt: MaterialLot, frm: WarehouseLocation, to: WarehouseLocation, qty: str, by: User
) -> StockLedgerEntry:
    return post("MOVE", lt, qty, by, from_location=frm, to_location=to, reason="synthetic move")


# ------------------------------------------------------------------------------------------- separation
def released_package(style_revision: Any, maker: User, approver: User) -> TechnicalPackage:
    """TEST-ONLY (throw-away test database): a synthetic RELEASED package pinning a synthetic BOM / OPC
    revision."""
    from platform_core.tests.conftest import assert_throwaway_test_db

    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    bom = f4.bom_revision(style_revision, maker)
    opc = f4.opc_revision(style_revision, maker)
    pkg = TechnicalPackage.objects.create(
        package_no=f"SYN-PK-{_n()}", style_revision=style_revision, revision_no=1, created_by=maker
    )
    # replica role for this one UPDATE: the package guard triggers are skipped (no DDL, so it also works with
    # deferred FK events pending in the test transaction); always reset
    with connection.cursor() as cur:
        cur.execute("SET session_replication_role = replica")
        try:
            TechnicalPackage.objects.filter(pk=pkg.pk).update(
                status="RELEASED",
                submitted_at=Now(),
                decided_by=approver,
                decided_at=Now(),
                released_by=approver,
                released_at=Now(),
                released_bom_revision=bom,
                released_opc_revision=opc,
            )
        finally:
            cur.execute("SET session_replication_role = DEFAULT")
    pkg.refresh_from_db()
    return pkg


def serial_with_package() -> tuple[Serial, TechnicalPackage]:
    """A CONFIRMED synthetic order line's serial and a RELEASED synthetic package of its style revision."""
    lines, _sty = f5.confirmed_lines(1)
    assert lines[0].serial_id is not None
    ser = Serial.objects.get(pk=lines[0].serial_id)
    return ser, released_package(ser.style_revision, user(), user())


def separation(ser: Serial, pkg: TechnicalPackage, by: User, **over: Any) -> Separation:
    data: dict[str, Any] = {
        "separation_no": f"SYN-SP-{_n()}",
        "serial": ser,
        "technical_package": pkg,
        "bom_revision_id": pkg.released_bom_revision_id,
        "requested_by": by,
        "created_by": by,
    }
    data.update(over)
    return Separation.objects.create(**data)


def separation_line(sep: Separation, mat: MaterialItem, qty: str = "10", **over: Any) -> SeparationLine:
    f4.ensure_phase04_catalogue()  # the 0041 material roles
    data: dict[str, Any] = {
        "separation": sep,
        "material": mat,
        "material_role_id": "EXTRA_LEATHER",
        "required_qty": Decimal(qty),
        "uom_id": mat.base_uom_id,
        "bom_qty": Decimal(qty),
        "bom_uom_id": mat.base_uom_id,
        "conversion_check": "NOT_NEEDED",
    }
    data.update(over)
    return SeparationLine.objects.create(**data)


def demand(mat: MaterialItem, qty: str = "10") -> tuple[Separation, SeparationLine]:
    """An OPEN separation of a fresh synthetic serial with one line of ``qty`` of ``mat``."""
    ser, pkg = serial_with_package()
    sep = separation(ser, pkg, user())
    return sep, separation_line(sep, mat, qty)


def reserve(
    ln: SeparationLine, lt: MaterialLot, where: WarehouseLocation, qty: str, by: User | None = None
) -> MaterialReservation:
    sep = Separation.objects.get(pk=ln.separation_id)
    return MaterialReservation.objects.create(
        separation_id=ln.separation_id, separation_line=ln, serial_id=sep.serial_id,
        material_id=lt.material_id, lot=lt, location=where, qty=Decimal(qty), uom_id=lt.uom_id,
        reserved_by=by or user(),
    )  # fmt: skip


def issue(res: MaterialReservation, qty: str, by: User) -> StockLedgerEntry:
    lt = MaterialLot.objects.get(pk=res.lot_id)
    return post(
        "ISSUE", lt, qty, by, from_location_id=res.location_id, reservation=res, serial_id=res.serial_id,
        separation_id=res.separation_id,
    )  # fmt: skip


def allocate(gap: GapCase, entry: StockLedgerEntry, qty: str, by: User) -> GapReceiptAllocation:
    """Allocate part of a RECEIPT ledger entry to a GAP (WH-04)."""
    assert entry.receipt_id is not None
    return GapReceiptAllocation.objects.create(
        gap_case=gap, receipt_id=entry.receipt_id, receipt_entry=entry, qty=Decimal(qty), allocated_by=by
    )


# ------------------------------------------------------------------------------------------- snapshot
def rahkaran_batch(actor: User | None = None, status: str = "RECEIVED") -> tuple[ImportBatch, StagingRow]:
    ensure_phase06_catalogue()
    src = IntegrationSource.objects.get(code="rahkaran_excel")
    batch = ImportBatch.objects.create(
        source=src, file_sha256=hashlib.sha256(_n().encode()).hexdigest(), byte_size=1,
        original_name="synthetic.xlsx", actor_type="USER" if actor else "SYSTEM",
        actor_id=actor.pk if actor else None,
    )  # fmt: skip
    row = StagingRow.objects.create(
        batch=batch, sheet_name="SyntheticSheet", row_number=1, payload={"synthetic": True},
        payload_sha256=hashlib.sha256(b"synthetic").hexdigest(),
    )  # fmt: skip
    if status != "RECEIVED":
        ImportBatch.objects.filter(pk=batch.pk).update(status="STAGED", staged_at=Now())
        if status == "VALIDATED":
            ImportBatch.objects.filter(pk=batch.pk).update(status="VALIDATED", validated_at=Now())
        batch.refresh_from_db()
    return batch, row


def snapshot(batch: ImportBatch, as_of: datetime | None = T0, **over: Any) -> SourceSnapshot:
    data: dict[str, Any] = {"import_batch": batch, "source_id": batch.source_id, "as_of": as_of}
    data.update(over)
    return SourceSnapshot.objects.create(**data)
