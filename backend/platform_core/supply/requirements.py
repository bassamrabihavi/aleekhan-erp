"""Net material requirement run (PHASE_06 / 06.3; PLAN-01; DEC-106 (a) formula, PROVISIONAL).

Blocked: ``startRequirementRun`` is gated by DEC-015 (free stock definition), DEC-017 (unit conversion) and
DEC-106 (the formula itself and which demand counts) - 409 RULE_NOT_APPROVED until all three are approved
in the reviewed rule registry (``engine/rules.py``). DEC-106 decides WHAT is netted, not only how, so the
run stays closed.

The pure calculation is ``warehouse.pure.net_requirement`` (``net = max(0, gross - eligible free - open
supply)``; the consumed forecast is shown, never added twice). The service stores one immutable run with
the instants of its inputs and one row per (material, unit, grade). The assembly of the inputs from the
order book / forecast / ledger / supply orders is the API step's (06.4) job and is NOT in 06.3: the engine
takes the assembled ``NetInput`` rows.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from typing import Any, Final

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.uow import unit_of_work
from platform_core.material.models import MaterialUom
from platform_core.warehouse import gates
from platform_core.warehouse.pure import NetInput, net_requirement
from platform_core.warehouse.refusals import R6, refuse
from platform_core.warehouse.w6common import authorize, record6

from .material_models import RequirementCoverage, RequirementRow, RequirementRun

RUN: Final = "supply.requirement.run"
RES: Final = "supply.requirement_run"
RULE_VERSION: Final = "DEC-106(a)-provisional-v1"


def start_requirement_run(
    caller: Caller,
    *,
    rows: Sequence[NetInput],
    demand_as_of: dt.datetime,
    request_id: uuid.UUID | None = None,
) -> RequirementRun:
    authorize(caller, RUN)
    gates.require_operation("startRequirementRun")
    if demand_as_of.tzinfo is None:
        refuse(R6.INVALID, field="demand_as_of")
    computed = net_requirement(rows)
    codes = {str(r["uom"]) for r in computed}
    known = set(MaterialUom.objects.filter(code__in=codes).values_list("code", flat=True))
    if codes - known:
        refuse(R6.UOM_CONVERSION_MISSING, field="rows")
    with unit_of_work(caller.context(request_id)) as uow:
        run = RequirementRun.objects.create(
            computed_by_id=caller.user_id,
            demand_as_of=demand_as_of,
            stock_as_of=db_now(),
            rule_version=RULE_VERSION,
        )
        RequirementRow.objects.bulk_create(
            [
                RequirementRow(
                    run=run,
                    material_id=r["material_id"],
                    uom_id=str(r["uom"]),
                    required_grade_text=r["required_grade_text"],
                    gross_qty=r["gross_qty"],
                    forecast_consumed_qty=r["forecast_consumed_qty"],
                    eligible_stock_qty=r["eligible_stock_qty"],
                    reserved_qty=r["reserved_qty"],
                    open_supply_qty=r["open_supply_qty"],
                    net_qty=r["net_qty"],
                    coverage=RequirementCoverage.COMPLETE,
                )
                for r in computed
            ]
        )
        run.refresh_from_db()
        payload: dict[str, Any] = {"id": str(run.pk), "row_count": len(computed)}
        record6(uow, resource=RES, verb="compute", event="computed", obj=_Versioned(run), payload=payload)
    return run


class _Versioned:
    """RequirementRun is immutable (no row_version column): audited as version 1."""

    def __init__(self, run: RequirementRun) -> None:
        self.pk = run.pk
        self.row_version = 1
