"""``/warehouse/input-freshness`` and ``/warehouse/input-needs`` (PHASE_06 / 06.6 Integration, contract
0.18.0-draft).

* ``getWarehouseInputFreshness`` (``warehouse.stock.read``) - delivery of the events the warehouse consumer
  ``warehouse.material_inputs`` subscribes to (undelivered, dead letters, inputs lost), the open input needs,
  the newest requirement run against the demand signals received after it, and the Rahkaran queue (stale
  banner of the ACCOUNTED snapshot with its basis, last successful import, STAGED snapshots not accounted,
  import failures since the last success, open conflict items of the source, open reconciliation findings).
  Read model, ``Cache-Control: no-store`` (no ETag).
* ``listWarehouseInputNeeds`` / ``getWarehouseInputNeed`` (``warehouse.stock.read``) - the conflict queue of
  the consumer (an upstream change hit an OPEN separation / a not-closed GAP case; nothing is changed
  automatically).
* ``resolveWarehouseInputNeed`` (``warehouse.reservation.confirm``, the permission of ``cancelSeparation``) -
  a warehouse user closes an OPEN need as RESOLVED or DISMISSED with a mandatory note (If-Match +
  Idempotency-Key). No separation, reservation, GAP case or stock row is touched by this call.
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.warehouse import integration as integ
from platform_core.warehouse.integration_models import (
    InputNeedReason,
    InputNeedStatus,
    InputNeedTarget,
    WarehouseInputNeed,
)

from ..phase01.common import (
    NO_STORE,
    body_of,
    etag_response,
    if_match,
    query_choice,
    query_uuid,
    utc,
    utc_req,
)
from ..phase02.common import object_or_404, scoped
from ..phase03.common import paginate_batch, stored, write
from . import serializers as S
from .common import Phase06View

STOCK_READ: Final = integ.READ
RESOLVE: Final = integ.RESOLVE


def input_need(n: WarehouseInputNeed) -> dict[str, Any]:
    sig = n.signal
    return {
        "input_need_id": str(n.pk),
        "reason": n.reason,
        "target_type": n.target_type,
        "separation_id": str(n.separation_id) if n.separation_id else None,
        "gap_case_id": str(n.gap_case_id) if n.gap_case_id else None,
        "serial_id": str(n.serial_id) if n.serial_id else None,
        "status": n.status,
        "resolution_note": n.resolution_note or None,
        "signal": {
            "signal_id": str(sig.pk),
            "kind": sig.kind,
            "event_type": sig.event_type,
            "delivery": sig.delivery,
            "occurred_at": utc_req(sig.occurred_at),
            "received_at": utc_req(sig.received_at),
        },
        "resolved_by": str(n.resolved_by_id) if n.resolved_by_id else None,
        "resolved_at": utc(n.resolved_at),
        "created_at": utc_req(n.created_at),
        "row_version": n.row_version,
    }


def _need_rows(items: Any) -> list[dict[str, Any]]:
    return [input_need(n) for n in items]


def freshness_body(body: dict[str, Any]) -> dict[str, Any]:
    out = dict(body)
    out["checked_at"] = utc_req(body["checked_at"])
    d = body["delivery"]
    out["delivery"] = {
        **d,
        "oldest_undelivered_at": utc(d["oldest_undelivered_at"]),
        "last_signal_at": utc(d["last_signal_at"]),
    }
    if body["requirement_run"] is not None:
        rr = body["requirement_run"]
        out["requirement_run"] = {**rr, "computed_at": utc_req(rr["computed_at"])}
    r = body["rahkaran"]
    imp = r["import"]
    out["rahkaran"] = {
        **r,
        "snapshot": S.banner(r["snapshot"]),
        "import": {
            **imp,
            "last_success_at": utc(imp["last_success_at"]),
            "last_as_of": utc(imp["last_as_of"]),
        },
        "newest_staged_as_of": utc(r["newest_staged_as_of"]),
    }
    return out


class WarehouseInputFreshnessView(Phase06View):
    required_action = STOCK_READ

    def get(self, request: Request) -> Response:
        caller = self.in_scope()
        return Response(freshness_body(integ.freshness_for(caller)), headers=NO_STORE)


class WarehouseInputNeedsView(Phase06View):
    required_action = STOCK_READ

    def get(self, request: Request) -> Response:
        qs = scoped(self, WarehouseInputNeed.objects.select_related("signal"))
        status = query_choice(request, "status", InputNeedStatus.values)
        if status:
            qs = qs.filter(status=status)
        reason = query_choice(request, "reason", InputNeedReason.values)
        if reason:
            qs = qs.filter(reason=reason)
        target = query_choice(request, "target_type", InputNeedTarget.values)
        if target:
            qs = qs.filter(target_type=target)
        serial_id = query_uuid(request, "serial_id")
        if serial_id is not None:
            qs = qs.filter(serial_id=serial_id)
        return paginate_batch(request, self, qs, _need_rows, ordering=("-created_at", "id"))


class WarehouseInputNeedView(Phase06View):
    required_action = STOCK_READ

    def get(self, request: Request, input_need_id: uuid.UUID) -> Response:
        n = object_or_404(self, WarehouseInputNeed.objects.select_related("signal"), input_need_id)
        return etag_response(input_need(n), n.row_version)


class ResolveWarehouseInputNeedView(Phase06View):
    required_action = RESOLVE

    def post(self, request: Request, input_need_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "WarehouseInputNeedResolveRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            n = integ.resolve_input_need(
                caller,
                input_need_id,
                expected_version=expected,
                outcome=data["outcome"],
                note=data["note"],
                request_id=rid,
            )
            n = WarehouseInputNeed.objects.select_related("signal").get(pk=n.pk)
            return stored(200, input_need(n), n.row_version)

        return write(self, run)
