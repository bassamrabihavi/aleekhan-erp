"""Rahkaran stock export import (PHASE_06 / 06.3; page 43; WH-01 / WH-05, Gate (a) and (e); read-only toward
Rahkaran, ADR-001). Integration module: writes only ``integration_*`` / ``platform_import_*`` rows; the
warehouse snapshot is built by ``warehouse/snapshots.py`` from the VALIDATED batch.

* Import profiles (DEC-100 (a) PROVISIONAL): the header mapping is factory data kept **in the database**
  (never in the repository): ``create_import_profile`` / ``propose_profile_revision`` by the data-integration
  officer, ``decide_profile_revision`` by another person (``APPROVER_IS_MAKER``; MFA + BA). One APPROVED
  revision per profile; approving a newer one retires the previous one. A header whose text hits the
  sensitive deny-list (price / value / tax / salary / password words, R-104) must be mapped
  ``IGNORED_SENSITIVE`` (``MAPPING_INVALID``).
* ``import_stock_workbook`` (``integration.import.upload``): only against the profile's APPROVED revision
  (``PROFILE_NOT_APPROVED``). The workbook is read as data only (``keep_vba=False``, no links, formulas never
  evaluated - the formula text and the cached value are read side by side). Every header of the header row
  must be mapped (``HEADER_NOT_MAPPED``, the real headers are never guessed). In one transaction:
  receive (one batch per file hash: the same file twice is the SAME batch and the SAME snapshot, WH-01) ->
  raw cells of the sheet (``integration_source_cell``: raw value, type, **formula text**, cached value,
  normalised value, transform version; WH-05 / DEC-101 (a)) - the cells of ``IGNORED_SENSITIVE`` columns are
  **never stored**, nor staged (DEC-103 (a)) -> staging rows (mapped fields only, each with its cell ref) ->
  validation (row codes) -> the warehouse snapshot (STAGED; accounting is DEC-016).
* Nothing is written to Rahkaran; the source stays READ_ONLY (DB CHECK).
* 06.6 (integration): :func:`import_stock_workbook_with_retry` runs the import with retries + exponential
  backoff (``engine.outbox.backoff_delay``, :data:`imports.APPLY_RETRY_POLICY` TECHNICAL DEFAULT) on transient
  database failures (serialization failure, deadlock, lock not available); every attempt is a fresh
  transaction / savepoint (a failed attempt left nothing behind). 06.7 REV-0662: inside an outer transaction
  a serialization failure (40001) is not retried - the outer snapshot cannot change, so a savepoint retry
  would only add delay; only the outermost transaction owner can retry it. When it gives up, the failure
  (``platform.integration.import_failed``: file hash, attempt count and error code only; audit FAILED) is
  recorded by its own unit of work - surfaced by the warehouse freshness read model (``IMPORT_FAILED``) - and
  a transient cause answers 503 ``DEPENDENCY_UNAVAILABLE`` (retry later with the same Idempotency-Key).
  06.7 REV-0661: called outside any transaction (operator / job) the record is committed at once; called
  inside an outer transaction (the HTTP idempotency transaction) it would be rolled back with the 503, so it
  travels on the exception (:class:`PendingImportFailure`) and the outermost caller records it after the
  rollback (:func:`import_failure_survives`, used by ``createImportBatch``). A refusal (profile, header,
  sheet, workbook) is an answer, never retried. The snapshot lines that need a human (UNMATCHED item code,
  DISPUTED material, MISMATCH of the opening / in / out / closing figures; C-209) are raised into the PHASE_00
  conflict queue of the source in the import transaction - one item per (kind, snapshot), cell references
  only, never a quantity or a code - so the queue shows them; resolving an item never writes business data.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import logging
import time
import uuid
import zipfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Final

from django.db import transaction
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.context import RequestContext
from platform_core.engine.errors import AleekhanError, DependencyUnavailable, NotFound
from platform_core.engine.outbox import backoff_delay
from platform_core.engine.redaction import is_sensitive_key, normalize_key
from platform_core.engine.uow import NothingToDo, unit_of_work, unit_of_work_or_nothing
from platform_core.material.models import MaterialUom
from platform_core.models import AuditOutcome
from platform_core.warehouse import gates
from platform_core.warehouse.machines import PROFILE, PROFILE_REVISION
from platform_core.warehouse.pure import signed
from platform_core.warehouse.pure import text6 as dtext
from platform_core.warehouse.refusals import R6, refuse
from platform_core.warehouse.w6common import (
    authorize,
    check_version,
    edge6,
    lock,
    not_same,
    reason6,
    record6,
    text6,
    uuid6,
)

from . import conflicts as cf
from . import imports as im
from .models import BatchStatus, ImportBatch, IntegrationSource
from .phase06_models import (
    CellType,
    ImportProfile,
    ImportProfileRevision,
    ImportProfileStatus,
    ImportTarget,
    ProfileRevisionStatus,
    SourceCell,
)

PROFILE_MANAGE: Final = "integration.import_profile.manage"
PROFILE_APPROVE: Final = "integration.import_profile.approve"
UPLOAD: Final = "integration.import.upload"
RAW_READ: Final = "integration.raw_cell.read"
RAW_CELLS_MAX_LIMIT: Final = 100
PRF_RES: Final = "integration.import_profile"
REV_RES: Final = "integration.import_profile_revision"
BATCH_RES: Final = "platform.import_batch"
RAHKARAN_SOURCE: Final = "rahkaran_excel"
TRANSFORM_VERSION: Final = "phase06-rahkaran-stock-v1"
TARGET_FIELDS: Final = (
    "item_code",
    "item_name",
    "uom_label",
    "store_code",
    "opening_qty",
    "inbound_qty",
    "outbound_qty",
    "closing_qty",
    "document_no",
    "document_date",
    "IGNORED",
    "IGNORED_SENSITIVE",
)
REQUIRED_STOCK_FIELDS: Final = ("item_code", "uom_label", "closing_qty")
QTY_FIELDS: Final = ("opening_qty", "inbound_qty", "outbound_qty", "closing_qty")
_IGNORED: Final = ("IGNORED", "IGNORED_SENSITIVE")
ZIP_MAGIC: Final = b"PK"
_log = logging.getLogger(__name__)


# ------------------------------------------------------------------------------------------- profiles
def _profile_payload(p: ImportProfile) -> dict[str, Any]:
    return {"id": str(p.pk), "target": p.target, "status": p.status}


def _rev_payload(r: ImportProfileRevision) -> dict[str, Any]:
    return {
        "id": str(r.pk),
        "profile_id": str(r.profile_id),
        "revision_no": r.revision_no,
        "status": r.status,
    }


def create_import_profile(
    caller: Caller, *, code: Any, name_fa: Any, target: Any, request_id: uuid.UUID | None = None
) -> ImportProfile:
    authorize(caller, PROFILE_MANAGE)
    code_ = text6(code, field="code", max_len=64, required=True)
    name = text6(name_fa, field="name_fa", max_len=200, required=True)
    if target != ImportTarget.RAHKARAN_STOCK_SNAPSHOT:
        refuse(R6.INVALID, field="target", detail="06.3 builds the Rahkaran stock snapshot profile only")
    with unit_of_work(caller.context(request_id)) as uow:
        if ImportProfile.objects.filter(code=code_).exists():
            refuse(R6.INVALID, field="code", detail="the profile code is already used")
        src = IntegrationSource.objects.get(code=RAHKARAN_SOURCE)
        from platform_core.warehouse.w6common import db_guard

        with db_guard(field="code"):
            p = ImportProfile.objects.create(
                code=code_,
                name_fa=name,
                source=src,
                target=target,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        p.refresh_from_db()
        record6(uow, resource=PRF_RES, verb="create", event="created", obj=p, payload=_profile_payload(p))
    return p


def check_mapping(
    header_mappings: Sequence[Mapping[str, Any]], unit_declarations: Sequence[Mapping[str, Any]]
) -> None:
    """Pure check of a profile revision's mapping (MAPPING_INVALID)."""
    if not header_mappings or len(header_mappings) > 100:
        refuse(R6.MAPPING_INVALID, field="header_mappings")
    seen_headers: set[str] = set()
    seen_targets: set[str] = set()
    for i, m in enumerate(header_mappings):
        h, t = m.get("source_header"), m.get("target_field")
        if not isinstance(h, str) or not h.strip() or len(h) > 200 or t not in TARGET_FIELDS:
            refuse(R6.MAPPING_INVALID, field=f"header_mappings[{i}]")
        key = normalize_key(h)
        if key in seen_headers:
            refuse(R6.MAPPING_INVALID, field=f"header_mappings[{i}]", detail="a header is mapped once")
        seen_headers.add(key)
        if is_sensitive_key(h) and t != "IGNORED_SENSITIVE":
            refuse(
                R6.MAPPING_INVALID,
                field=f"header_mappings[{i}]",
                detail="a sensitive column is IGNORED_SENSITIVE",
            )
        if t not in _IGNORED:
            if t in seen_targets:
                refuse(
                    R6.MAPPING_INVALID, field=f"header_mappings[{i}]", detail="a target field is mapped once"
                )
            seen_targets.add(str(t))
    missing = [f for f in REQUIRED_STOCK_FIELDS if f not in seen_targets]
    if missing:
        refuse(
            R6.MAPPING_INVALID,
            field="header_mappings",
            detail="item_code, uom_label and closing_qty are mapped",
        )
    labels: set[str] = set()
    for i, u in enumerate(unit_declarations):
        lab, code = u.get("source_label"), u.get("uom")
        if not isinstance(lab, str) or not lab.strip() or len(lab) > 64 or not isinstance(code, str):
            refuse(R6.MAPPING_INVALID, field=f"unit_declarations[{i}]")
        if lab.strip() in labels:
            refuse(
                R6.MAPPING_INVALID, field=f"unit_declarations[{i}]", detail="a unit label is declared once"
            )
        labels.add(lab.strip())


def propose_profile_revision(
    caller: Caller,
    profile_id: Any,
    *,
    sheet_name: Any,
    header_row: Any,
    header_mappings: Sequence[Mapping[str, Any]],
    unit_declarations: Sequence[Mapping[str, Any]],
    change_reason: Any,
    request_id: uuid.UUID | None = None,
) -> ImportProfileRevision:
    authorize(caller, PROFILE_MANAGE)
    sheet = text6(sheet_name, field="sheet_name", max_len=100, required=True)
    if not isinstance(header_row, int) or isinstance(header_row, bool) or not 1 <= header_row <= 1000:
        refuse(R6.INVALID, field="header_row")
    why = reason6(change_reason, field="change_reason")
    check_mapping(header_mappings, unit_declarations)
    codes = {str(u["uom"]) for u in unit_declarations}
    if codes - set(MaterialUom.objects.filter(code__in=codes).values_list("code", flat=True)):
        refuse(
            R6.MAPPING_INVALID, field="unit_declarations", detail="a declared unit is not in the unit list"
        )
    with unit_of_work(caller.context(request_id)) as uow:
        p = lock(ImportProfile, uuid6(profile_id, field="profile_id"))
        if p.status == ImportProfileStatus.RETIRED:
            refuse(R6.STATE_NOT_ALLOWED, field="status")
        if ImportProfileRevision.objects.filter(profile=p, status=ProfileRevisionStatus.PROPOSED).exists():
            refuse(R6.STATE_NOT_ALLOWED, field="profile_id", detail="one PROPOSED revision at a time")
        n = (
            ImportProfileRevision.objects.filter(profile=p)
            .order_by("-revision_no")
            .values_list("revision_no", flat=True)
            .first()
            or 0
        ) + 1
        r = ImportProfileRevision.objects.create(
            profile=p,
            revision_no=n,
            sheet_name=sheet,
            header_row=header_row,
            header_mappings=[
                {"source_header": m["source_header"], "target_field": m["target_field"]}
                for m in header_mappings
            ],
            unit_declarations=[
                {"source_label": u["source_label"].strip(), "uom": u["uom"]} for u in unit_declarations
            ],
            change_reason=why,
            proposed_by_id=caller.user_id,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        r.refresh_from_db()
        record6(
            uow,
            resource=REV_RES,
            verb="propose",
            event="proposed",
            obj=r,
            payload=_rev_payload(r),
            reason=why,
        )
    return r


def decide_profile_revision(
    caller: Caller,
    revision_id: Any,
    *,
    approve: bool,
    expected_version: int,
    reason: Any = "",
    request_id: uuid.UUID | None = None,
) -> ImportProfileRevision:
    authorize(caller, PROFILE_APPROVE)
    why = text6(reason, field="reason", max_len=500, required=not approve, min_len=3 if not approve else 0)
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(ImportProfileRevision, uuid6(revision_id, field="revision_id"))
        check_version(r, expected_version)
        not_same(caller, r.proposed_by_id, R6.APPROVER_IS_MAKER, field="revision")
        dst = ProfileRevisionStatus.APPROVED if approve else ProfileRevisionStatus.REJECTED
        edge6(PROFILE_REVISION, r.status, dst)
        p = lock(ImportProfile, r.profile_id)
        if approve:
            for old in ImportProfileRevision.objects.select_for_update().filter(
                profile=p, status=ProfileRevisionStatus.APPROVED
            ):
                ImportProfileRevision.objects.filter(pk=old.pk).update(
                    status=ProfileRevisionStatus.RETIRED, updated_by_id=caller.user_id, updated_at=Now()
                )
                old.refresh_from_db()
                record6(
                    uow, resource=REV_RES, verb="retire", event="retired", obj=old, payload=_rev_payload(old)
                )
        ImportProfileRevision.objects.filter(pk=r.pk).update(
            status=dst,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            decision_reason=why,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        r.refresh_from_db()
        record6(
            uow,
            resource=REV_RES,
            verb="approve" if approve else "reject",
            event="approved" if approve else "rejected",
            obj=r,
            payload=_rev_payload(r),
            reason=why,
        )
        if approve:
            if p.status == ImportProfileStatus.DRAFT:
                edge6(PROFILE, p.status, ImportProfileStatus.ACTIVE)
            ImportProfile.objects.filter(pk=p.pk).update(
                status=ImportProfileStatus.ACTIVE,
                current_revision=r,
                updated_by_id=caller.user_id,
                updated_at=Now(),
            )
            p.refresh_from_db()
            record6(
                uow, resource=PRF_RES, verb="activate", event="activated", obj=p, payload=_profile_payload(p)
            )
    return r


# ------------------------------------------------------------------------------------------- workbook
@dataclass(frozen=True)
class CellIn:
    row: int
    col: int
    ref: str
    cell_type: str
    raw_value: str | None
    formula_text: str | None
    cached_value: str | None

    @property
    def shown(self) -> str | None:
        """What the cell shows: the cached value of a formula, else the raw value."""
        return self.cached_value if self.cell_type == CellType.FORMULA else self.raw_value


def _text_of(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, float):
        return repr(v)
    if isinstance(v, (dt.datetime, dt.date, dt.time)):
        return v.isoformat()
    return str(v)


def _kind_of(v: Any, data_type: str | None) -> str:
    if data_type == "e":
        return CellType.ERROR
    if isinstance(v, bool):
        return CellType.BOOLEAN
    if isinstance(v, (int, float, Decimal)):
        return CellType.NUMBER
    if isinstance(v, (dt.datetime, dt.date, dt.time)):
        return CellType.DATE
    return CellType.STRING


def read_sheet(content: bytes, sheet_name: str) -> list[CellIn]:
    """Every non-empty cell of ``sheet_name``: the raw value / formula text (``data_only=False``) beside the
    cached value (``data_only=True``). Formulas are never evaluated; macros are never loaded."""
    import openpyxl
    from openpyxl.utils import get_column_letter

    if content[:2] != ZIP_MAGIC:
        refuse(R6.WORKBOOK_UNREADABLE, field="file")
    try:
        raw_wb = openpyxl.load_workbook(
            io.BytesIO(content), read_only=True, keep_vba=False, data_only=False, keep_links=False
        )
        val_wb = openpyxl.load_workbook(
            io.BytesIO(content), read_only=True, keep_vba=False, data_only=True, keep_links=False
        )
    except (zipfile.BadZipFile, KeyError, ValueError, OSError):
        refuse(R6.WORKBOOK_UNREADABLE, field="file")
    try:
        if sheet_name not in raw_wb.sheetnames:
            refuse(R6.SHEET_NOT_FOUND, field="sheet_name")
        cached: dict[tuple[int, int], Any] = {}
        for row in val_wb[sheet_name].iter_rows():
            for c in row:
                if getattr(c, "value", None) is not None:
                    cached[(c.row, c.column)] = c.value
        out: list[CellIn] = []
        for row in raw_wb[sheet_name].iter_rows():
            for c in row:
                v = getattr(c, "value", None)
                if v is None or v == "":
                    continue
                ref = f"{get_column_letter(c.column)}{c.row}"
                dtype = getattr(c, "data_type", None)
                if dtype == "f" or (isinstance(v, str) and v.startswith("=")):
                    out.append(
                        CellIn(
                            c.row,
                            c.column,
                            ref,
                            CellType.FORMULA,
                            None,
                            str(v),
                            _text_of(cached.get((c.row, c.column))),
                        )
                    )
                else:
                    out.append(CellIn(c.row, c.column, ref, _kind_of(v, dtype), _text_of(v), None, None))
        return out
    finally:
        raw_wb.close()
        val_wb.close()


@dataclass(frozen=True)
class Layout:
    columns: dict[int, str]  # column -> target field (IGNORED_SENSITIVE / IGNORED included)
    header_row: int


def layout_of(cells: Sequence[CellIn], revision: ImportProfileRevision) -> Layout:
    """Every non-empty header cell must be mapped (HEADER_NOT_MAPPED, never guessed); required fields too."""
    mapping = {normalize_key(m["source_header"]): m["target_field"] for m in revision.header_mappings}
    cols: dict[int, str] = {}
    for c in cells:
        if c.row != revision.header_row:
            continue
        head = c.shown or ""
        target = mapping.get(normalize_key(head))
        if target is None:
            refuse(
                R6.HEADER_NOT_MAPPED,
                field=f"header:{c.ref}",
                detail="a header of the file is not in the profile",
            )
        cols[c.col] = target
    found = set(cols.values())
    if any(f not in found for f in REQUIRED_STOCK_FIELDS):
        refuse(
            R6.HEADER_NOT_MAPPED,
            field="header_row",
            detail="item code, unit and closing quantity columns are required",
        )
    return Layout(cols, revision.header_row)


def staged_rows(cells: Sequence[CellIn], layout: Layout, units: Mapping[str, str]) -> list[im.StagingInput]:
    """One staging row per data row with at least one mapped value: ``{field: {"v": text, "ref": cell}}`` +
    ``uom_code`` (the declared unit of the row's label, or null). Ignored / sensitive columns never staged."""
    rows: dict[int, dict[str, Any]] = {}
    for c in cells:
        if c.row <= layout.header_row:
            continue
        target = layout.columns.get(c.col)
        if target is None or target in _IGNORED:
            continue
        rows.setdefault(c.row, {})[target] = {"v": c.shown, "ref": c.ref, "t": c.cell_type}
    out: list[im.StagingInput] = []
    for n in sorted(rows):
        payload = rows[n]
        label = (payload.get("uom_label") or {}).get("v")
        payload["uom_code"] = units.get(label.strip()) if isinstance(label, str) else None
        out.append(im.StagingInput(row_number=n, payload=payload, sheet_name=""))
    return out


def row_validator(payload: Mapping[str, Any]) -> list[str]:
    codes: list[str] = []
    item = payload.get("item_code") or {}
    if not item.get("v") or not str(item.get("v")).strip():
        codes.append("ITEM_CODE_MISSING")
    elif item.get("t") == CellType.NUMBER:
        codes.append("ITEM_CODE_NUMERIC")  # leading zeros may be lost; a code is never a number (C-127)
    if payload.get("uom_code") is None:
        codes.append("UOM_LABEL_UNDECLARED")
    for f in QTY_FIELDS:
        cell = payload.get(f)
        if cell is not None and cell.get("v") is not None and signed(cell.get("v")) is None:
            codes.append("QUANTITY_NOT_NUMBER")
            break
    return codes


@dataclass(frozen=True)
class ImportResult:
    batch: ImportBatch
    created: bool
    snapshot_id: uuid.UUID | None


def import_stock_workbook(
    caller: Caller,
    profile_id: Any,
    *,
    content: bytes,
    original_name: str,
    source_as_of: dt.datetime | None,
    request_id: uuid.UUID | None = None,
) -> ImportResult:
    from platform_core.warehouse.models import SourceSnapshot
    from platform_core.warehouse.snapshots import create_snapshot_from_batch

    authorize(caller, UPLOAD)
    if source_as_of is not None and (
        not isinstance(source_as_of, dt.datetime) or source_as_of.tzinfo is None
    ):
        refuse(R6.INVALID, field="source_as_of", detail="an instant with a time zone is required")
    p = ImportProfile.objects.filter(pk=uuid6(profile_id, field="profile_id")).first()
    if p is None:
        raise NotFound()
    rev = (
        None
        if p.current_revision_id is None
        else ImportProfileRevision.objects.filter(
            pk=p.current_revision_id, status=ProfileRevisionStatus.APPROVED
        ).first()
        if p.status == ImportProfileStatus.ACTIVE
        else None
    )
    if rev is None or p.target != ImportTarget.RAHKARAN_STOCK_SNAPSHOT:
        refuse(R6.PROFILE_NOT_APPROVED, field="profile_id")
    cells = read_sheet(content, rev.sheet_name)
    layout = layout_of(cells, rev)
    units = {u["source_label"]: u["uom"] for u in rev.unit_declarations}
    stage = staged_rows(cells, layout, units)
    if not stage:
        refuse(R6.REQUIRED, field="file", detail="the sheet has no data row")
    keep = [c for c in cells if layout.columns.get(c.col) != "IGNORED_SENSITIVE"]
    normalized = {c.ref: c for c in cells if c.row > layout.header_row}
    ctx = caller.context(request_id)
    with transaction.atomic():
        rec = im.receive_file(
            ctx,
            source_code=RAHKARAN_SOURCE,
            content=content,
            original_name=original_name,
            source_as_of=source_as_of,
        )
        batch = rec.batch
        if not rec.created:  # WH-01: the same file is the same batch and the same snapshot
            snap = SourceSnapshot.objects.filter(import_batch=batch).values_list("id", flat=True).first()
            return ImportResult(batch, False, snap)
        with unit_of_work(ctx) as uow:
            SourceCell.objects.bulk_create(
                [
                    SourceCell(
                        batch=batch,
                        sheet_name=rev.sheet_name,
                        cell_ref=c.ref,
                        cell_type=c.cell_type,
                        raw_value=c.raw_value,
                        formula_text=c.formula_text,
                        cached_value=c.cached_value,
                        normalized_value=_normalized(normalized.get(c.ref), layout),
                        transform_rule_version=TRANSFORM_VERSION,
                    )
                    for c in keep
                ],
                batch_size=1000,
            )
            uow.audit(
                action=f"{BATCH_RES}.store_cells",
                resource_type=BATCH_RES,
                resource_id=str(batch.pk),
                resource_version=batch.row_version,
                after={
                    "cell_count": len(keep),
                    "formula_count": sum(c.cell_type == CellType.FORMULA for c in keep),
                },
            )
            uow.emit(
                event_type="platform.integration.source_cells_stored",
                aggregate_type=BATCH_RES,
                aggregate_id=str(batch.pk),
                aggregate_version=batch.row_version,
                payload={
                    "batch_id": str(batch.pk),
                    "cell_count": len(keep),
                    "formula_count": sum(c.cell_type == CellType.FORMULA for c in keep),
                },
            )
        batch = im.stage_rows(
            ctx, batch.pk, [im.StagingInput(s.row_number, s.payload, rev.sheet_name) for s in stage]
        )
        batch = im.validate_batch(ctx, batch.pk, validators=(row_validator,))
        snap_obj = create_snapshot_from_batch(caller, batch.pk, request_id=request_id)
        raise_snapshot_conflicts(ctx, snap_obj.pk)
    return ImportResult(batch, True, snap_obj.pk)


# ------------------------------------------------------------------------------------------- 06.6 integration
# conflict kind per snapshot-line state that needs a human (C-209 / C-211); cell references only
CONFLICT_KINDS: Final = {
    "UNMATCHED": "rahkaran_line_unmatched",
    "DISPUTED": "rahkaran_line_disputed",
    "MISMATCH": "rahkaran_balance_mismatch",
}
CONFLICT_REFS_MAX: Final = 50


def raise_snapshot_conflicts(ctx: RequestContext, snapshot_id: uuid.UUID) -> list[cf.RaiseResult]:
    """One OPEN conflict item per (kind, snapshot) of the Rahkaran source for the lines that need a human:
    UNMATCHED item code (no material is created, C-209), DISPUTED material, MISMATCH of the figures. Details:
    the snapshot / batch ids, the line count and at most 50 cell references - never a code, a quantity or a
    name. Idempotent (the queue's partial UNIQUE while OPEN)."""
    from django.db.models import Q

    from platform_core.warehouse.models import SourceSnapshot, SourceSnapshotLine

    snap = SourceSnapshot.objects.filter(pk=snapshot_id).first()
    if snap is None:
        return []
    lines = SourceSnapshotLine.objects.filter(snapshot=snap)
    out: list[cf.RaiseResult] = []
    for state, kind in CONFLICT_KINDS.items():
        q = Q(balance_check=state) if state == "MISMATCH" else Q(match_status=state)
        refs = list(lines.filter(q).order_by("id").values_list("source_cell_ref", flat=True))
        if not refs:
            continue
        out.append(
            cf.raise_conflict(
                ctx,
                source_code=RAHKARAN_SOURCE,
                kind=kind,
                key=f"snapshot:{snap.pk}",
                batch_id=snap.import_batch_id,
                details={
                    "snapshot_id": str(snap.pk),
                    "line_count": len(refs),
                    "cell_refs": refs[:CONFLICT_REFS_MAX],
                },
            )
        )
    return out


@dataclass(frozen=True)
class ImportRun:
    result: ImportResult
    attempts: int


def import_stock_workbook_with_retry(
    caller: Caller,
    profile_id: Any,
    *,
    content: bytes,
    original_name: str,
    source_as_of: dt.datetime | None,
    request_id: uuid.UUID | None = None,
    policy: im.ApplyRetryPolicy = im.APPLY_RETRY_POLICY,
    sleep: Callable[[float], None] = time.sleep,
) -> ImportRun:
    """:func:`import_stock_workbook` with retries + exponential backoff on transient database failures (see
    the module docstring). Every attempt is its own transaction, or a savepoint inside an outer transaction.

    Give-up record (REV-0661): outside any transaction it is committed here, by its own unit of work. Inside
    an outer transaction it cannot be written here (it would be rolled back with the error), so the raised
    exception carries a :class:`PendingImportFailure` and the owner of the outermost transaction records it
    after the rollback (:func:`import_failure_survives`). REV-0662: inside an outer transaction a
    serialization failure (SQLSTATE 40001) is not retried (the outer snapshot cannot change)."""
    if policy.max_attempts < 1:
        raise ValueError("max_attempts must be >= 1")
    sha = hashlib.sha256(content).hexdigest()
    nested = in_outer_transaction()
    attempt = 0
    while True:
        attempt += 1
        try:
            with transaction.atomic():
                result = import_stock_workbook(
                    caller,
                    profile_id,
                    content=content,
                    original_name=original_name,
                    source_as_of=source_as_of,
                    request_id=request_id,
                )
            return ImportRun(result, attempt)
        except AleekhanError:
            raise  # a refusal / validation answer: never retried, never a failure record
        except Exception as exc:
            transient = im.is_transient(exc)
            retryable = transient and not (nested and im.sqlstate_of(exc) in NOT_RETRIED_WHEN_NESTED)
            if retryable and attempt < policy.max_attempts:
                delay = backoff_delay(
                    attempt,
                    base=policy.base,
                    factor=policy.factor,
                    cap=policy.cap,
                    jitter_permille=policy.jitter_permille,
                    jitter_key=sha,
                )
                sleep(delay.total_seconds())
                continue
            pending = PendingImportFailure(caller.context(request_id), sha, attempt, im.failure_code(exc))
            if not nested:
                pending.record()
            if transient:
                gave_up = DependencyUnavailable(
                    "the import did not get through after its retries; try again later"
                )
                if nested:
                    setattr(
                        gave_up, PENDING_ATTR, pending
                    )  # the outermost caller records it after its rollback
                raise gave_up from exc
            if nested:
                setattr(exc, PENDING_ATTR, pending)
            raise


# SQLSTATEs never retried inside an outer transaction (REV-0662): a serialization failure belongs to the
# outer snapshot; a deadlock (40P01) / lock timeout (55P03) victim savepoint may still succeed on a retry.
NOT_RETRIED_WHEN_NESTED: Final = frozenset({"40001"})
PENDING_ATTR: Final = "aleekhan_pending_import_failure"


def in_outer_transaction(using: str = "default") -> bool:
    """True inside an atomic block that is not a test case wrapper (Django's ``_from_testcase`` marks the
    atomics of ``TestCase``; the same rule Django uses for ``durable=True``)."""
    conn = transaction.get_connection(using)
    return (
        any(not getattr(a, "_from_testcase", False) for a in conn.atomic_blocks)
        if conn.in_atomic_block
        else False
    )


@dataclass(frozen=True)
class PendingImportFailure:
    """The give-up record of an import attempt series, not yet written (REV-0661)."""

    ctx: RequestContext
    sha256: str
    attempts: int
    error_code: str

    def record(self) -> None:
        record_import_failure(self.ctx, sha256=self.sha256, attempts=self.attempts, code=self.error_code)


def pending_import_failure(exc: BaseException) -> PendingImportFailure | None:
    pending = getattr(exc, PENDING_ATTR, None)
    return pending if isinstance(pending, PendingImportFailure) else None


@contextmanager
def import_failure_survives() -> Iterator[None]:
    """Wrap the OUTERMOST transaction of a caller of :func:`import_stock_workbook_with_retry` (the HTTP
    write): when it fails with a pending give-up record, the record is written after the rollback by its own
    unit of work, so exactly one committed FAILED audit + ``platform.integration.import_failed`` event
    survives the error response (REV-0661). The original exception always propagates."""
    try:
        yield
    except BaseException as exc:
        pending = pending_import_failure(exc)
        if pending is not None and not in_outer_transaction():
            delattr(exc, PENDING_ATTR)  # recorded once, even if an outer wrapper sees it again
            try:
                pending.record()
            except Exception as rec_exc:  # never mask the original error; the log carries codes only
                _log.error(
                    "import failure record not written (error_code=%s, record_error=%s)",
                    pending.error_code,
                    im.failure_code(rec_exc),
                )
        raise


def record_import_failure(
    ctx: RequestContext,
    *,
    sha256: str,
    attempts: int,
    exc: BaseException | None = None,
    code: str | None = None,
) -> None:
    """Audit (FAILED) + ``platform.integration.import_failed`` in ONE unit of work of its own (commits when
    called outside a transaction): hash, attempts and a value-free code only."""
    code = code if code is not None else im.failure_code(exc) if exc is not None else "IMPORT_FAILED"
    with unit_of_work_or_nothing(ctx) as uow:
        src = IntegrationSource.objects.filter(code=RAHKARAN_SOURCE).first()
        if src is None:
            raise NothingToDo()
        uow.audit(
            action="platform.integration.import.failed",
            resource_type="platform.integration_source",
            resource_id=str(src.pk),
            outcome=AuditOutcome.FAILED,
            after={"attempts": attempts, "error_code": code, "sha256": sha256},
            scope={"source_code": src.code},
        )
        uow.emit(
            event_type="platform.integration.import_failed",
            aggregate_type="platform.integration_source",
            aggregate_id=str(src.pk),
            aggregate_version=1,
            payload={"source_code": src.code, "sha256": sha256, "attempts": attempts, "error_code": code},
        )


def _normalized(c: CellIn | None, layout: Layout) -> str | None:
    """The value the transform reads (quantities as canonical decimal text); raw_value is never changed."""
    if c is None:
        return None
    target = layout.columns.get(c.col)
    if target is None or target in _IGNORED:
        return None
    if target in QTY_FIELDS:
        return dtext(signed(c.shown)) if signed(c.shown) is not None else None
    return c.shown.strip() if isinstance(c.shown, str) else c.shown


def raw_cells(caller: Caller, batch_id: Any, *, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
    """DEC-101 (N6-8) recommended option (a), behind its closed gate (not yet asked): raw cells incl.
    formula text only with ``integration.raw_cell.read``. ``offset`` >= 0 and 1 <= ``limit`` <= 100
    (400 VALIDATION_FAILED otherwise, REV-0635)."""
    authorize(caller, RAW_READ)
    gates.require_operation("listRawCells")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        refuse(R6.INVALID, field="offset", detail="offset is a non-negative integer")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= RAW_CELLS_MAX_LIMIT:
        refuse(R6.INVALID, field="limit", detail="limit is an integer between 1 and 100")
    b = ImportBatch.objects.filter(pk=uuid6(batch_id, field="batch_id")).first()
    if b is None:
        raise NotFound()
    qs = SourceCell.objects.filter(batch=b).order_by("sheet_name", "id")[offset : offset + limit]
    return [
        {
            "sheet_name": c.sheet_name,
            "cell_ref": c.cell_ref,
            "cell_type": c.cell_type,
            "raw_value": c.raw_value,
            "formula_text": c.formula_text,
            "cached_value": c.cached_value,
            "normalized_value": c.normalized_value,
            "transform_rule_version": c.transform_rule_version,
            "error_code": c.error_code,
        }
        for c in qs
    ]


def reject_import_batch(
    caller: Caller, batch_id: Any, *, reason: Any, request_id: uuid.UUID | None = None
) -> ImportBatch:
    authorize(caller, UPLOAD)
    why = reason6(reason)
    b = ImportBatch.objects.filter(pk=uuid6(batch_id, field="batch_id")).first()
    if b is None:
        raise NotFound()
    if b.status not in (BatchStatus.RECEIVED, BatchStatus.STAGED, BatchStatus.VALIDATED):
        refuse(R6.STATE_NOT_ALLOWED, field="status")
    return im.reject_batch(caller.context(request_id), b.pk, reason=why)
