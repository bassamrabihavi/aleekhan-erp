"""Rahkaran dated stock snapshot (PHASE_06 / 06.3; WH-01, DEC-015 / DEC-016, Gate (b)).

* ``create_snapshot_from_batch``: one snapshot per VALIDATED batch (DB UNIQUE, WH-01: the same file twice is
  the same snapshot). One line per staging row without a row error: item code as TEXT, matched against the
  material master in the ``rahkaran_item`` namespace (never creates a material, C-209: no match =
  UNMATCHED, a DISPUTED material = DISPUTED), the declared unit, the four figures as signed evidence and
  the balance check. Control totals per source unit label (never summed across units).
* ``account_snapshot`` (``warehouse.snapshot.account``; **gated by DEC-016**, 409 RULE_NOT_APPROVED until
  the employer approves snapshot validity): another person than the uploader (DB CHECK), dated
  (``SNAPSHOT_AS_OF_MISSING``), batch without row errors, consistent control totals, not older than the
  current ACCOUNTED snapshot of the source (06.3 R1, REV-0634, DEC-016 (c) as written in the DEC-094 packet:
  a second export with the **same** ``as_of`` is accepted and **flagged** ``SAME_AS_OF`` - audit ``after`` and
  :func:`snapshot_flags` - never refused; DB rule 0055); the previous current one becomes SUPERSEDED first.
  Accounting never writes the ledger (DEC-015 (a), behind its gate: the Rahkaran official dated total and the
  system ledger stay separate; differences go to reconciliation only).
* ``snapshot_status``: the stale banner (WH-01). The allowed age is the parameter
  ``warehouse.snapshot.max_age_hours`` once the employer gives the number (DEC-016, basis ``PARAMETER``);
  until then the **labelled technical default** of the source applies (06.3 R1, REV-0634): DEC-016 (c) in
  ``control/decisions/DEC-094_PHASE06_PACKET.md`` ("until you give it, the technical default of 24 hours stays
  labelled as such") and the seeded ``rahkaran_excel.staleness_threshold`` = 24 h with ``threshold_basis =
  TECHNICAL_DEFAULT`` (migration 0006). The banner always returns the basis and ``blocked_by_decisions``.
  No accounted snapshot (or no ``as_of``) -> ``UNKNOWN``.
* ``stock_availability`` (``warehouse.stock.read``; gated by DEC-015): on hand / reserved / free per lot
  and location from the ledger balances, beside the snapshot banner.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Mapping
from decimal import Decimal
from typing import Any, Final

from django.db.models import F
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import EngineContractError, NotFound
from platform_core.engine.uow import unit_of_work
from platform_core.integration.models import (
    BatchStatus,
    ImportBatch,
    IntegrationSource,
    RowStatus,
    StagingRow,
)
from platform_core.material.models import RAHKARAN_ITEM_NAMESPACE, MaterialItem, MaterialStatus, MaterialUom
from platform_core.params.values import effective_hours

from . import gates
from .machines import SNAPSHOT
from .models import (
    LotBalance,
    SnapshotLineMatch,
    SourceSnapshot,
    SourceSnapshotLine,
    SourceSnapshotStatus,
)
from .pure import (
    SnapshotFreshness,
    SnapshotRow,
    balance_check,
    control_totals,
    freshness,
    signed,
    text6,
    totals_consistent,
)
from .refusals import R6, refuse
from .w6common import authorize, check_version, db_guard, edge6, lock, reason6, record6, uuid6

ACCOUNT: Final = "warehouse.snapshot.account"
READ: Final = "warehouse.snapshot.read"
STOCK_READ: Final = "warehouse.stock.read"
UPLOAD: Final = "integration.import.upload"
RES: Final = "warehouse.source_snapshot"
MAX_AGE_PARAM: Final = "warehouse.snapshot.max_age_hours"
SAME_AS_OF: Final = "SAME_AS_OF"  # DEC-016 (c): two exports with the same date are flagged
THRESHOLD_PARAMETER: Final = "PARAMETER"


def _payload(s: SourceSnapshot) -> dict[str, Any]:
    return {
        "id": str(s.pk),
        "import_batch_id": str(s.import_batch_id),
        "status": s.status,
        "line_count": s.line_count,
    }


def _cell(payload: Mapping[str, Any], field: str) -> tuple[Any, str | None]:
    c = payload.get(field)
    if not isinstance(c, Mapping):
        return None, None
    return c.get("v"), c.get("ref")


def _q(payload: Mapping[str, Any], field: str) -> Decimal | None:
    v, _ = _cell(payload, field)
    return signed(v) if v is not None else None


def create_snapshot_from_batch(
    caller: Caller, batch_id: Any, *, request_id: uuid.UUID | None = None
) -> SourceSnapshot:
    authorize(caller, UPLOAD)
    bid = uuid6(batch_id, field="batch_id")
    with unit_of_work(caller.context(request_id)) as uow:
        b = ImportBatch.objects.select_for_update().select_related("source").filter(pk=bid).first()
        if b is None:
            raise NotFound()
        existing = SourceSnapshot.objects.filter(import_batch=b).first()
        if existing is not None:  # WH-01
            return existing
        if b.status != BatchStatus.VALIDATED:
            refuse(R6.BATCH_NOT_VALIDATED, field="batch_id")
        rows = list(
            StagingRow.objects.filter(batch=b)
            .exclude(validation_status=RowStatus.ERROR)
            .order_by("sheet_name", "row_number", "id")
        )
        codes = {str(_cell(r.payload, "item_code")[0]).strip() for r in rows}
        mats = {
            m.code: m
            for m in MaterialItem.objects.filter(code_namespace=RAHKARAN_ITEM_NAMESPACE, code__in=codes)
        }
        uoms = {
            u.code: u for u in MaterialUom.objects.filter(code__in={r.payload.get("uom_code") for r in rows})
        }
        with db_guard(field="batch_id"):
            s = SourceSnapshot.objects.create(
                import_batch=b,
                source=b.source,
                as_of=b.source_as_of,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        lines: list[SourceSnapshotLine] = []
        evid: list[SnapshotRow] = []
        for r in rows:
            p = r.payload
            code_v, code_ref = _cell(p, "item_code")
            code = str(code_v).strip()
            label_v, _ = _cell(p, "uom_label")
            label = str(label_v).strip() if label_v is not None else ""
            store_v, _ = _cell(p, "store_code")
            m = mats.get(code)
            figs = [_q(p, f) for f in ("opening_qty", "inbound_qty", "outbound_qty", "closing_qty")]
            if m is None:
                match = SnapshotLineMatch.UNMATCHED
            elif m.status == MaterialStatus.DISPUTED:
                match = SnapshotLineMatch.DISPUTED
            else:
                match = SnapshotLineMatch.MATCHED
            u = uoms.get(p.get("uom_code"))
            lines.append(
                SourceSnapshotLine(
                    snapshot=s,
                    staging_row=r,
                    source_cell_ref=code_ref or f"row {r.row_number}",
                    material=m,
                    item_code_text=code[:64],
                    uom_label=label[:64],
                    uom=u,
                    store_code_text=(str(store_v).strip()[:64] if store_v is not None else ""),
                    opening_qty=figs[0],
                    inbound_qty=figs[1],
                    outbound_qty=figs[2],
                    closing_qty=figs[3],
                    balance_check=balance_check(*figs),
                    match_status=match,
                )
            )
            evid.append(SnapshotRow(label, u.code if u else None, *figs))
        with db_guard(field="batch_id"):
            SourceSnapshotLine.objects.bulk_create(lines, batch_size=1000)
        SourceSnapshot.objects.filter(pk=s.pk).update(
            line_count=len(lines),
            unmatched_line_count=sum(ln.match_status == SnapshotLineMatch.UNMATCHED for ln in lines),
            balance_mismatch_count=sum(ln.balance_check == "MISMATCH" for ln in lines),
            control_totals=control_totals(evid),
            updated_at=Now(),
        )
        s.refresh_from_db()
        record6(uow, resource=RES, verb="stage", event="staged", obj=s, payload=_payload(s))
    return s


def account_snapshot(
    caller: Caller, snapshot_id: Any, *, expected_version: int, request_id: uuid.UUID | None = None
) -> SourceSnapshot:
    authorize(caller, ACCOUNT)
    gates.require_operation("accountSourceSnapshot")
    with unit_of_work(caller.context(request_id)) as uow:
        s = lock(SourceSnapshot, uuid6(snapshot_id, field="snapshot_id"))
        check_version(s, expected_version)
        edge6(SNAPSHOT, s.status, SourceSnapshotStatus.ACCOUNTED)
        b = ImportBatch.objects.get(pk=s.import_batch_id)
        if b.actor_id == caller.user_id:
            refuse(R6.APPROVER_IS_MAKER, field="snapshot", detail="the uploader never accounts the snapshot")
        if b.status != BatchStatus.VALIDATED or b.error_row_count:
            refuse(R6.BATCH_NOT_VALIDATED, field="batch", detail="a batch with row errors is never accounted")
        if s.as_of is None:
            refuse(R6.SNAPSHOT_AS_OF_MISSING, field="as_of")
        if not totals_consistent(s.control_totals):
            refuse(R6.SNAPSHOT_CONTROL_TOTALS_FAILED, field="control_totals")
        current = (
            SourceSnapshot.objects.select_for_update()
            .filter(source_id=s.source_id, status=SourceSnapshotStatus.ACCOUNTED)
            .first()
        )
        earlier = SourceSnapshot.objects.filter(
            source_id=s.source_id,
            status__in=[SourceSnapshotStatus.ACCOUNTED, SourceSnapshotStatus.SUPERSEDED],
        ).exclude(pk=s.pk)
        if earlier.filter(as_of__gt=s.as_of).exists():  # = 0055 ck_warehouse_source_snapshot_not_older
            refuse(R6.SNAPSHOT_OLDER_THAN_CURRENT, field="as_of")
        flags = [SAME_AS_OF] if earlier.filter(as_of=s.as_of).exists() else []  # DEC-016 (c): flagged
        if current is not None:
            edge6(SNAPSHOT, current.status, SourceSnapshotStatus.SUPERSEDED)
            with db_guard(field="snapshot"):
                SourceSnapshot.objects.filter(pk=current.pk).update(
                    status=SourceSnapshotStatus.SUPERSEDED,
                    superseded_by=s,
                    updated_by_id=caller.user_id,
                    updated_at=Now(),
                )
            current.refresh_from_db()
            record6(
                uow,
                resource=RES,
                verb="supersede",
                event="superseded",
                obj=current,
                payload=_payload(current),
            )
        with db_guard(field="snapshot"):
            SourceSnapshot.objects.filter(pk=s.pk).update(
                status=SourceSnapshotStatus.ACCOUNTED,
                accounted_by_id=caller.user_id,
                accounted_at=Now(),
                updated_by_id=caller.user_id,
                updated_at=Now(),
            )
        s.refresh_from_db()
        record6(
            uow,
            resource=RES,
            verb="account",
            event="accounted",
            obj=s,
            payload=_payload(s),
            after={"status": s.status, "flags": flags},
        )
    return s


def snapshot_flags(s: SourceSnapshot) -> list[str]:
    """DEC-016 (c): ``SAME_AS_OF`` when another (not rejected) export of the source carries the same
    ``as_of`` - shown to the warehouse manager who accepts the export; never a refusal."""
    if s.as_of is None:
        return []
    same = (
        SourceSnapshot.objects.filter(source_id=s.source_id, as_of=s.as_of)
        .exclude(pk=s.pk)
        .exclude(status=SourceSnapshotStatus.REJECTED)
    )
    return [SAME_AS_OF] if same.exists() else []


def reject_snapshot(
    caller: Caller,
    snapshot_id: Any,
    *,
    expected_version: int,
    reason: Any,
    request_id: uuid.UUID | None = None,
) -> SourceSnapshot:
    authorize(caller, ACCOUNT)
    why = reason6(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        s = lock(SourceSnapshot, uuid6(snapshot_id, field="snapshot_id"))
        check_version(s, expected_version)
        edge6(SNAPSHOT, s.status, SourceSnapshotStatus.REJECTED)
        SourceSnapshot.objects.filter(pk=s.pk).update(
            status=SourceSnapshotStatus.REJECTED,
            reject_reason=why,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        s.refresh_from_db()
        record6(uow, resource=RES, verb="reject", event="rejected", obj=s, payload=_payload(s), reason=why)
    return s


def max_age() -> dt.timedelta | None:
    """The employer's allowed snapshot age (DEC-016) or None while the parameter is not configured."""
    try:
        return effective_hours(MAX_AGE_PARAM)
    except (EngineContractError, ValueError):
        return None


def threshold_of(source_code: str) -> tuple[dt.timedelta | None, str]:
    """(allowed age, basis): the employer's parameter (``PARAMETER``) or, until DEC-016 gives the number, the
    source's seeded threshold with its own label (``TECHNICAL_DEFAULT``, migration 0006 = 24 h for
    ``rahkaran_excel``; DEC-016 (c) of the DEC-094 packet). ``UNKNOWN`` only if the source does not exist."""
    configured = max_age()
    if configured is not None:
        return configured, THRESHOLD_PARAMETER
    src = IntegrationSource.objects.filter(code=source_code).first()
    if src is None:
        return None, "UNKNOWN"
    return src.staleness_threshold, str(src.threshold_basis)


def _banner(source_code: str) -> dict[str, Any]:
    current = SourceSnapshot.objects.filter(
        source__code=source_code, status=SourceSnapshotStatus.ACCOUNTED
    ).first()
    threshold, basis = threshold_of(source_code)
    as_of = current.as_of if current is not None else None
    fresh = freshness(as_of, threshold, db_now()) if current is not None else SnapshotFreshness.UNKNOWN
    configured = basis == THRESHOLD_PARAMETER
    return {
        "snapshot_id": str(current.pk) if current is not None else None,
        "as_of": as_of.isoformat() if as_of is not None else None,
        "freshness": str(fresh),
        "threshold_hours": text6(Decimal(threshold.total_seconds()) / 3600) if threshold else None,
        "threshold_basis": basis,
        "threshold_configured": configured,
        "flags": snapshot_flags(current) if current is not None else [],
        "blocked_by_decisions": [] if configured else ["DEC-016"],
    }


def snapshot_status(caller: Caller, *, source_code: str = "rahkaran_excel") -> dict[str, Any]:
    """The stale banner (WH-01): the current ACCOUNTED snapshot (or none), its as_of, its freshness
    (FRESH / STALE; UNKNOWN when nothing is accounted) against the allowed age and its basis (PARAMETER or
    the labelled TECHNICAL_DEFAULT while DEC-016 is open), and its flags (SAME_AS_OF)."""
    authorize(caller, READ)
    return _banner(source_code)


def stock_availability(caller: Caller, material_id: Any) -> dict[str, Any]:
    authorize(caller, STOCK_READ)
    gates.require_operation("getWarehouseAvailability")
    mid = uuid6(material_id, field="material_id")
    if not MaterialItem.objects.filter(pk=mid).exists():
        raise NotFound()
    rows = (
        LotBalance.objects.filter(lot__material_id=mid)
        .exclude(on_hand_qty=0, reserved_qty=0)
        .annotate(free=F("on_hand_qty") - F("reserved_qty"))
        .select_related("lot", "lot__uom", "location")
        .order_by("lot__lot_no", "location__code")
    )
    balances = [
        {
            "lot_id": str(r.lot_id),
            "location_id": str(r.location_id),
            "quality_status": r.lot.quality_status,
            "on_hand_qty": text6(r.on_hand_qty),
            "reserved_qty": text6(r.reserved_qty),
            "free_qty": text6(r.free) if r.lot.quality_status == "RELEASED" else text6(Decimal(0)),
            "uom": r.lot.uom.code,
        }
        for r in rows
    ]
    return {"material_id": str(mid), "balances": balances, "snapshot": _banner("rahkaran_excel")}
