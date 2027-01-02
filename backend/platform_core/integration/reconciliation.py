"""Reconciliation of the accounted Rahkaran snapshot against the system ledger (PHASE_06 / 06.3; DEC-102 (a)
PROVISIONAL, C-218; gated by DEC-015 + DEC-016: 409 RULE_NOT_APPROVED until both are approved).

* ``create_reconciliation`` (``integration.reconciliation.manage``): on an ACCOUNTED snapshot (DB guard),
  per (material, unit): the Rahkaran closing figure (sum over stores of the MATCHED / DISPUTED lines; null
  when a line lacks it) against the ledger's on hand (all lots, all locations, the lot unit). **Differences
  only** become findings; an UNMATCHED export line becomes a finding without material. Nothing is ever
  adjusted - neither the ledger nor Rahkaran (read-only).
  Figures are compared in the unit they carry; no conversion is made (DEC-017 open): a line in another
  unit than the material's base unit is a separate finding.
* ``decide_finding``: resolution + note (never adjusts); ``ERP_ADJUSTMENT_REQUESTED`` needs a work task
  (DB CHECK) - creating that task is not part of 06.3, so it is refused (``INVALID``).
* ``sign_off`` (``integration.reconciliation.signoff``): another person than the creator
  (``SIGNER_IS_CREATOR``), no OPEN finding (``FINDINGS_STILL_OPEN``). ``cancel_reconciliation`` with reason.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from decimal import Decimal
from typing import Any, Final

from django.db.models import Sum
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.uow import unit_of_work
from platform_core.warehouse import gates
from platform_core.warehouse.machines import FINDING, RECONCILIATION
from platform_core.warehouse.models import (
    LotBalance,
    SnapshotLineMatch,
    SourceSnapshot,
    SourceSnapshotLine,
    SourceSnapshotStatus,
)
from platform_core.warehouse.pure import ZERO, reconcile
from platform_core.warehouse.refusals import R6, refuse
from platform_core.warehouse.w6common import (
    authorize,
    check_version,
    db_guard,
    edge6,
    lock,
    not_same,
    reason6,
    record6,
    text6,
    uuid6,
)

from .phase06_models import (
    ErpReconciliation,
    FindingResolutionType,
    FindingStatus,
    ReconciliationFinding,
    ReconciliationStatus,
)

MANAGE: Final = "integration.reconciliation.manage"
SIGNOFF: Final = "integration.reconciliation.signoff"
RES: Final = "integration.reconciliation"
FRES: Final = "integration.reconciliation_finding"


def _payload(r: ErpReconciliation, finding_count: int | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": str(r.pk),
        "source_snapshot_id": str(r.source_snapshot_id),
        "status": r.status,
    }
    if finding_count is not None:
        out["finding_count"] = finding_count
    return out


def _fpayload(f: ReconciliationFinding) -> dict[str, Any]:
    return {"id": str(f.pk), "reconciliation_id": str(f.reconciliation_id), "status": f.status}


def create_reconciliation(
    caller: Caller, snapshot_id: Any, *, request_id: uuid.UUID | None = None
) -> ErpReconciliation:
    authorize(caller, MANAGE)
    gates.require_operation("createReconciliation")
    with unit_of_work(caller.context(request_id)) as uow:
        s = lock(SourceSnapshot, uuid6(snapshot_id, field="snapshot_id"))
        if s.status != SourceSnapshotStatus.ACCOUNTED:
            refuse(
                R6.STATE_NOT_ALLOWED,
                field="snapshot_id",
                detail="a reconciliation starts on the ACCOUNTED snapshot",
            )
        lines = list(
            SourceSnapshotLine.objects.filter(snapshot=s).select_related("material", "uom").order_by("id")
        )
        erp: dict[tuple[Any, str], Decimal | None] = {}
        codes: dict[Any, str] = {}
        unmatched: list[SourceSnapshotLine] = []
        for ln in lines:
            if ln.match_status == SnapshotLineMatch.UNMATCHED or ln.uom is None:
                unmatched.append(ln)
                continue
            key = (ln.material_id, ln.uom.code)
            codes[ln.material_id] = ln.material.code
            prev = erp.get(key, ZERO)
            erp[key] = None if prev is None or ln.closing_qty is None else prev + ln.closing_qty
        op: dict[tuple[Any, str], Decimal] = defaultdict(lambda: ZERO)
        for row in (
            LotBalance.objects.values("lot__material_id", "lot__material__code", "lot__uom__code")
            .annotate(total=Sum("on_hand_qty"))
            .order_by()
        ):
            if row["total"]:
                op[(row["lot__material_id"], row["lot__uom__code"])] += row["total"]
                codes[row["lot__material_id"]] = row["lot__material__code"]
        diffs = reconcile(erp, dict(op))
        with db_guard(field="snapshot_id"):
            r = ErpReconciliation.objects.create(
                source_snapshot=s,
                operational_as_of=db_now(),
                control_totals=s.control_totals,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )

        findings = [
            ReconciliationFinding(
                reconciliation=r,
                material_id=uuid.UUID(str(d.material_id)),
                entity_reference=f"{codes.get(d.material_id, d.material_id)} / {d.uom}"[:200],
                erp_value=d.erp_value,
                operational_value=d.operational_value,
                uom_id=d.uom,
                difference=d.difference,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
            for d in diffs
        ] + [
            ReconciliationFinding(
                reconciliation=r,
                material=None,
                entity_reference=f"{ln.item_code_text} / {ln.uom_label} ({ln.source_cell_ref})"[:200],
                erp_value=ln.closing_qty,
                operational_value=None,
                uom=ln.uom,
                difference=None,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
            for ln in unmatched
        ]
        ReconciliationFinding.objects.bulk_create(findings)
        r.refresh_from_db()
        record6(uow, resource=RES, verb="create", event="created", obj=r, payload=_payload(r, len(findings)))
    return r


def decide_finding(
    caller: Caller,
    finding_id: Any,
    *,
    resolution_type: Any,
    note: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> ReconciliationFinding:
    authorize(caller, MANAGE)
    if resolution_type not in FindingResolutionType.values:
        refuse(R6.INVALID, field="resolution_type")
    if resolution_type == FindingResolutionType.ERP_ADJUSTMENT_REQUESTED:
        refuse(
            R6.INVALID,
            field="resolution_type",
            detail="an ERP adjustment request needs a work task (not in 06.3)",
        )
    why = text6(note, field="note", max_len=1000, required=True, min_len=3)
    with unit_of_work(caller.context(request_id)) as uow:
        f = lock(ReconciliationFinding, uuid6(finding_id, field="finding_id"))
        check_version(f, expected_version)
        r = lock(ErpReconciliation, f.reconciliation_id)
        if r.status != ReconciliationStatus.OPEN:
            refuse(R6.STATE_NOT_ALLOWED, field="reconciliation")
        edge6(FINDING, f.status, FindingStatus.DECIDED)
        ReconciliationFinding.objects.filter(pk=f.pk).update(
            status=FindingStatus.DECIDED,
            resolution_type=resolution_type,
            note=why,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        f.refresh_from_db()
        record6(uow, resource=FRES, verb="decide", event="decided", obj=f, payload=_fpayload(f), reason=why)
    return f


def sign_off(
    caller: Caller, reconciliation_id: Any, *, expected_version: int, request_id: uuid.UUID | None = None
) -> ErpReconciliation:
    authorize(caller, SIGNOFF)
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(ErpReconciliation, uuid6(reconciliation_id, field="reconciliation_id"))
        check_version(r, expected_version)
        edge6(RECONCILIATION, r.status, ReconciliationStatus.SIGNED_OFF)
        not_same(caller, r.created_by_id, R6.SIGNER_IS_CREATOR, field="reconciliation")
        if ReconciliationFinding.objects.filter(reconciliation=r, status=FindingStatus.OPEN).exists():
            refuse(R6.FINDINGS_STILL_OPEN, field="findings")
        ErpReconciliation.objects.filter(pk=r.pk).update(
            status=ReconciliationStatus.SIGNED_OFF,
            signed_off_by_id=caller.user_id,
            signed_off_at=Now(),
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        r.refresh_from_db()
        record6(uow, resource=RES, verb="sign_off", event="signed_off", obj=r, payload=_payload(r))
    return r


def cancel_reconciliation(
    caller: Caller,
    reconciliation_id: Any,
    *,
    expected_version: int,
    reason: Any,
    request_id: uuid.UUID | None = None,
) -> ErpReconciliation:
    authorize(caller, MANAGE)
    why = reason6(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(ErpReconciliation, uuid6(reconciliation_id, field="reconciliation_id"))
        check_version(r, expected_version)
        edge6(RECONCILIATION, r.status, ReconciliationStatus.CANCELLED)
        ErpReconciliation.objects.filter(pk=r.pk).update(
            status=ReconciliationStatus.CANCELLED,
            cancel_reason=why,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        r.refresh_from_db()
        record6(uow, resource=RES, verb="cancel", event="cancelled", obj=r, payload=_payload(r), reason=why)
    return r
