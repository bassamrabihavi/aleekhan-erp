"""``/planning/input-freshness`` and ``/planning/repair-needs`` (PHASE_05 / 05.6 Integration, contract
0.15.0-draft).

* ``getPlanningInputFreshness`` - freshness of the inputs of the COMMITTED schedule (and, with
  ``scenario_run_id``, of one run's snapshot): signals of the planning input consumer since the commit / the
  snapshot, open repair needs, upstream events not delivered yet and inputs lost to a dead letter. Read model,
  ``Cache-Control: no-store`` (it changes with every delivered event; no ETag). A run is shown only to a
  holder of ``planning.scenario.read`` (404 otherwise, like ``getScenarioRun``).
* ``listRepairNeeds`` / ``getRepairNeed`` - the repair-need queue (compensation of the consumer: an upstream
  change hit the committed version; the schedule is never repaired automatically).
* ``resolveRepairNeed`` - a planner (``planning.scenario.manage``, like ``startScheduleRepair``) closes an
  OPEN need as RESOLVED or DISMISSED with a mandatory note (If-Match + Idempotency-Key). The committed
  schedule is not touched by this call.
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz import policy as P
from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.planning import integration as integ
from platform_core.planning.integration_models import PlanningRepairNeed, RepairNeedStatus, RepairReason
from platform_core.planning.models import ScenarioRun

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
from ..phase02.common import GLOBAL, object_or_404, scoped
from ..phase03.common import paginate_batch, stored, write
from .common import Phase05View

SCHEDULE_READ: Final = "planning.schedule.read"
SC_READ: Final = "planning.scenario.read"
SC_MANAGE: Final = integ.SC_MANAGE


def repair_need(n: PlanningRepairNeed) -> dict[str, Any]:
    sig = n.signal
    return {
        "repair_need_id": str(n.pk),
        "schedule_version_id": str(n.schedule_version_id),
        "serial_id": str(n.serial_id) if n.serial_id else None,
        "reason": n.reason,
        "status": n.status,
        "resolution": n.resolution,
        "resolution_note": n.resolution_note or None,
        "signal": {
            "signal_id": str(sig.pk),
            "kind": sig.kind,
            "event_type": sig.event_type,
            "delivery": sig.delivery,
            "occurred_at": utc_req(sig.occurred_at),
            "received_at": utc_req(sig.received_at),
        },
        "carried_from_id": str(n.carried_from_id) if n.carried_from_id else None,
        "resolved_by": str(n.resolved_by_id) if n.resolved_by_id else None,
        "resolved_at": utc(n.resolved_at),
        "created_at": utc_req(n.created_at),
        "row_version": n.row_version,
    }


def _repair_rows(items: Any) -> list[dict[str, Any]]:
    return [repair_need(n) for n in items]


def freshness_body(body: dict[str, Any]) -> dict[str, Any]:
    out = dict(body)
    out["checked_at"] = utc_req(body["checked_at"])
    if body["schedule"] is not None:
        out["schedule"] = {**body["schedule"], "committed_at": utc_req(body["schedule"]["committed_at"])}
    d = body["delivery"]
    out["delivery"] = {
        **d,
        "oldest_undelivered_at": utc(d["oldest_undelivered_at"]),
        "last_signal_at": utc(d["last_signal_at"]),
    }
    if body["run"] is not None:
        out["run"] = {**body["run"], "snapshot_at": utc_req(body["run"]["snapshot_at"])}
    return out


class InputFreshnessView(Phase05View):
    required_action = SCHEDULE_READ

    def get(self, request: Request) -> Response:
        caller = self.in_scope()
        run_id = query_uuid(request, "scenario_run_id")
        run = None
        if run_id is not None:
            P.require_record(caller, SC_READ, GLOBAL)  # 403 without scenario.read, 404 outside its scope
            run = ScenarioRun.objects.filter(pk=run_id).first()
            if run is None:
                raise NotFound()
        return Response(freshness_body(integ.input_freshness(run=run)), headers=NO_STORE)


class RepairNeedsView(Phase05View):
    required_action = SCHEDULE_READ

    def get(self, request: Request) -> Response:
        qs = scoped(self, PlanningRepairNeed.objects.select_related("signal"))
        status = query_choice(request, "status", RepairNeedStatus.values)
        if status:
            qs = qs.filter(status=status)
        reason = query_choice(request, "reason", RepairReason.values)
        if reason:
            qs = qs.filter(reason=reason)
        version_id = query_uuid(request, "schedule_version_id")
        if version_id is not None:
            qs = qs.filter(schedule_version_id=version_id)
        serial_id = query_uuid(request, "serial_id")
        if serial_id is not None:
            qs = qs.filter(serial_id=serial_id)
        return paginate_batch(request, self, qs, _repair_rows, ordering=("-created_at", "id"))


class RepairNeedView(Phase05View):
    required_action = SCHEDULE_READ

    def get(self, request: Request, repair_need_id: uuid.UUID) -> Response:
        n = object_or_404(self, PlanningRepairNeed.objects.select_related("signal"), repair_need_id)
        return etag_response(repair_need(n), n.row_version)


class ResolveRepairNeedView(Phase05View):
    required_action = SC_MANAGE

    def post(self, request: Request, repair_need_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "RepairNeedResolveRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            n = integ.resolve_repair_need(
                caller,
                repair_need_id,
                expected_version=expected,
                outcome=data["outcome"],
                note=data["note"],
                request_id=rid,
            )
            n = PlanningRepairNeed.objects.select_related("signal").get(pk=n.pk)
            return stored(200, repair_need(n), n.row_version)

        return write(self, run)
