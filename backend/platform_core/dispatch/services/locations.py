"""Finished-goods locations. Code and kind never change; a retired location does not come back."""

from __future__ import annotations

import uuid
from typing import Any

from platform_core.authz.policy import Caller

from .. import inputs
from ..commands import LOCATION, Command, Outcome, run
from ..models import FgLocation, FgLocationKind, FgLocationStatus
from ..refusals import R9, refuse
from ..stock_models import FgStockBalance


def trace(loc: FgLocation) -> dict[str, Any]:
    return {"code": loc.code, "name_fa": loc.name_fa}


def create_location(
    caller: Caller,
    *,
    code: str,
    name_fa: str,
    kind: str,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        given = inputs.text(code, field="code", max_len=32).upper()  # as in PHASE_06
        loc = cmd.create(
            FgLocation,
            code=inputs.text(given, field="code", max_len=32),  # capital letters can be longer (REV-0951)
            name_fa=inputs.text(name_fa, field="name_fa", max_len=100),
            kind=inputs.choice(kind, FgLocationKind.values, field="kind"),
        )
        cmd.record(loc, "create", "created", new=trace(loc))
        return Outcome.of(loc)

    return run("createFgLocation", arguments, work)


def update_location(
    caller: Caller,
    location_id: Any,
    *,
    name_fa: str | None = None,
    status: str | None = None,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Rename or retire; an argument left out stays as it is. A location that holds goods is not retired."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        loc = cmd.versioned(FgLocation, location_id, expected_version, field="location_id")
        before, old = loc.status, trace(loc)
        if name_fa is None and status is None:
            refuse(R9.REQUIRED, field="name_fa")
        if before != FgLocationStatus.ACTIVE:
            refuse(R9.STATE_NOT_ALLOWED, field="status", detail="a retired location does not change")
        values = {}
        if name_fa is not None:
            values["name_fa"] = inputs.text(name_fa, field="name_fa", max_len=100)
        retire = status is not None and (
            inputs.choice(status, FgLocationStatus.values, field="status") == FgLocationStatus.RETIRED
        )
        if retire and FgStockBalance.objects.filter(location=loc, on_hand_qty__gt=0).exists():
            refuse(R9.LOCATION_NOT_EMPTY, field="status", detail="the location still holds goods")
        if retire:
            cmd.step(LOCATION, loc, FgLocationStatus.RETIRED, **values)
            cmd.record(loc, "retire", "retired", before=before, old=old, new=trace(loc))
        else:
            cmd.update(loc, **values)
            cmd.record(loc, "update", "updated", before=before, old=old, new=trace(loc))
        return Outcome.of(loc)

    return run("updateFgLocation", arguments, work)
