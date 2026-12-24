"""FastTrack requests (PHASE_05 / 05.3; PLAN-04; STATE_TRANSITIONS 8.8; DEC-014 (a) APPROVED
2026-12-24; its FastTrack limit and freeze period are still OPEN, so approval stays closed).

* ``request``: a serial of a firm order line in the planning demand (``planning_demand_v``), with a reason;
  one open (REQUESTED / APPROVED) request per serial (``FASTTRACK_ALREADY_OPEN``; DB unique too).
* An open request prioritises its serial **only in WHAT_IF runs** (snapshot: ``FASTTRACK_SIMULATED``); a
  committable run ignores it and says so (``FASTTRACK_RULE_NOT_APPROVED`` warning).
* ``record impact``: the requester links a SUCCEEDED WHAT_IF run in which the serial was fast-tracked; the
  donor impact (which current commitments slip by how many days) is read from that run
  (:func:`fasttrack_impact`).
* ``decide``: **approval is refused** with ``RULE_NOT_APPROVED`` (DEC-014): the cap, ageing and freeze
  values of FastTrack are not approved, so an approved FastTrack would change committed dates on an unknown
  rule. Rejection by someone other than the requester (reason) and withdrawal by the requester are allowed.
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db import connection
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.uow import unit_of_work

from .apply import run_commitment_impact
from .machines import FASTTRACK
from .models import (
    FASTTRACK_OPEN,
    FastTrackRequest,
    FastTrackStatus,
    RunState,
    ScenarioKind,
    ScenarioRun,
)
from .p5common import authorize, check_version, edge5, lock, not_same, reason5, record5
from .refusals import R5, refuse

REQUEST: Final = "planning.fasttrack.request"
APPROVE: Final = "planning.fasttrack.approve"
READ: Final = "planning.scenario.read"
FT_RES: Final = "planning.fasttrack_request"
_WHAT_IF: Final = (ScenarioKind.WHAT_IF, ScenarioKind.WHAT_IF_UNVERIFIED)


def _payload(f: FastTrackRequest) -> dict[str, Any]:
    return {"id": str(f.pk), "serial_id": str(f.serial_id), "status": f.status}


def _order_line_of(serial_id: uuid.UUID) -> uuid.UUID | None:
    with connection.cursor() as cur:
        cur.execute(
            "SELECT order_line_id FROM public.planning_demand_v WHERE serial_id = %s LIMIT 1", [serial_id]
        )
        row = cur.fetchone()
    return row[0] if row else None


def request_fasttrack(
    caller: Caller, serial_id: uuid.UUID, *, reason: str, request_id: uuid.UUID | None = None
) -> FastTrackRequest:
    authorize(caller, REQUEST)
    why = reason5(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        order_line_id = _order_line_of(serial_id)
        if order_line_id is None:
            refuse(R5.FASTTRACK_SERIAL_NOT_IN_DEMAND, field="serial_id")
        if FastTrackRequest.objects.filter(serial_id=serial_id, status__in=FASTTRACK_OPEN).exists():
            refuse(R5.FASTTRACK_ALREADY_OPEN, field="serial_id")
        f = FastTrackRequest.objects.create(
            serial_id=serial_id,
            order_line_id=order_line_id,
            reason=why,
            requested_by_id=caller.user_id,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        f.refresh_from_db()
        record5(
            uow, resource=FT_RES, verb="request", event="requested", obj=f, payload=_payload(f), reason=why
        )
    return f


def record_fasttrack_impact(
    caller: Caller,
    request_id_: uuid.UUID,
    *,
    run_id: uuid.UUID,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> FastTrackRequest:
    """Links the donor-impact run: a SUCCEEDED WHAT_IF run in which this serial was fast-tracked."""
    authorize(caller, REQUEST)
    with unit_of_work(caller.context(request_id)) as uow:
        f = lock(FastTrackRequest, request_id_)
        check_version(f, expected_version)
        if f.status != FastTrackStatus.REQUESTED:
            refuse(R5.STATE_NOT_ALLOWED, field="status")
        r = ScenarioRun.objects.select_related("scenario").filter(pk=run_id).first()
        serials = {s["serial_id"]: s for s in (r.input_snapshot or {}).get("serials", [])} if r else {}
        ok = (
            r is not None
            and r.state == RunState.SUCCEEDED
            and r.scenario.kind in _WHAT_IF
            and r.solver_status in ("OPTIMAL", "FEASIBLE")
            and bool(serials.get(str(f.serial_id), {}).get("fast_track"))
        )
        if not ok:
            refuse(
                R5.FASTTRACK_IMPACT_RUN_INVALID,
                field="run_id",
                detail="a SUCCEEDED WHAT_IF run with a plan in which this serial was fast-tracked",
            )
        FastTrackRequest.objects.filter(pk=f.pk).update(
            donor_impact_run_id=run_id, updated_by_id=caller.user_id, updated_at=Now()
        )
        f.refresh_from_db()
        record5(
            uow, resource=FT_RES, verb="record_impact", event="impact_recorded", obj=f, payload=_payload(f)
        )
    return f


def fasttrack_impact(caller: Caller, request_id_: uuid.UUID) -> dict[str, Any]:
    """Read: the donor impact of the linked run (current commitments and their slip in days)."""
    authorize(caller, READ)
    f = FastTrackRequest.objects.filter(pk=request_id_).first()
    if f is None:
        from platform_core.engine.errors import NotFound

        raise NotFound()
    if f.donor_impact_run_id is None:
        return {"request_id": str(f.pk), "run_id": None, "commitments": []}
    r = ScenarioRun.objects.get(pk=f.donor_impact_run_id)
    rows = run_commitment_impact(r)
    return {
        "request_id": str(f.pk),
        "run_id": str(r.pk),
        "commitments": rows,
        "slipping": sum(1 for x in rows if (x["slip_days"] or 0) > 0 or x["unscheduled"]),
    }


def withdraw_fasttrack(
    caller: Caller,
    request_id_: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> FastTrackRequest:
    authorize(caller, REQUEST)
    why = reason5(reason, max_len=1000)
    with unit_of_work(caller.context(request_id)) as uow:
        f = lock(FastTrackRequest, request_id_)
        check_version(f, expected_version)
        if f.requested_by_id != caller.user_id:
            refuse(R5.STATE_NOT_ALLOWED, field="requested_by", detail="only the requester withdraws")
        edge5(FASTTRACK, f.status, FastTrackStatus.WITHDRAWN)
        FastTrackRequest.objects.filter(pk=f.pk).update(
            status=FastTrackStatus.WITHDRAWN,
            decision_reason=why,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        f.refresh_from_db()
        record5(
            uow, resource=FT_RES, verb="withdraw", event="withdrawn", obj=f, payload=_payload(f), reason=why
        )
    return f


def decide_fasttrack(
    caller: Caller,
    request_id_: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> FastTrackRequest:
    authorize(caller, APPROVE)
    if approve:
        # DEC-014 (a): no approved cap / ageing / freeze values -> never approved (no write, no event)
        refuse(R5.FASTTRACK_RULE_NOT_APPROVED, field="approve")
    why = reason5(reason, max_len=1000)
    with unit_of_work(caller.context(request_id)) as uow:
        f = lock(FastTrackRequest, request_id_)
        check_version(f, expected_version)
        not_same(caller, f.requested_by_id, R5.DECIDER_IS_PROPOSER, field="request")
        edge5(FASTTRACK, f.status, FastTrackStatus.REJECTED)
        FastTrackRequest.objects.filter(pk=f.pk).update(
            status=FastTrackStatus.REJECTED,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            decision_reason=why,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        f.refresh_from_db()
        record5(uow, resource=FT_RES, verb="reject", event="rejected", obj=f, payload=_payload(f), reason=why)
    return f
