"""Synthetic PHASE_10 costing world for the 10.3 engine tests (not a test module). Every value is SYNTHETIC
(«محیط آزمایشی — داده ساختگی»): rates, prices, minutes, quantities and margins are invented test inputs.

* :func:`holder` - TEST-ONLY: P10-D1 is open, so no migration seeds a PHASE_10 permission. The permissions of
  the planned contract and one role per set of them are written to the throw-away test database.
* :data:`POLICY` - TEST-ONLY: a policy that closes the open DEC-021 follow-ups, so that an estimate can be
  COMPLETE and the review and issue paths run. The shipped policy leaves every one open.
* :func:`world` - an approved BOM and OPC with published time standards, and decided prices and rates.
"""

from __future__ import annotations

import datetime as dt
import secrets
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import Any

import pytest
from django.conf import settings
from django.db import connection
from django.db.models.functions import Now

from platform_core.analytics import policy as metric_policy
from platform_core.costing import policy
from platform_core.costing.models import (
    MaterialPriceRevision,
    RateRevision,
)
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.devtools.phase01_factories import SYN, user
from platform_core.devtools.phase02_engine import Who
from platform_core.engineering.bom_models import BomLine, BomRevision
from platform_core.engineering.opc_models import OpcResourceRequirement, OpcRevision
from platform_core.engineering.time_models import TimePolicy, TimeStandard, TimeStudy
from platform_core.identity.models import Permission, Role, RolePermission
from platform_core.material.models import MaterialUom
from platform_core.tests.conftest import assert_throwaway_test_db
from platform_core.tests.test_phase04_schema import _policy, _standard

D = Decimal
D0 = f.D0
AS_OF = dt.date(2020, 2, 1)
FAR = dt.date(2099, 1, 1)
START_UTC = dt.datetime(2019, 12, 1, tzinfo=dt.UTC)

# x-permission -> fresh MFA, as in docs/api/phase10-planned.yaml (compared by the service tests)
PERMISSIONS = {
    "costing.rate.read": False,
    "costing.rate.propose": False,
    "costing.rate.approve": True,
    "costing.material_price.read": False,
    "costing.material_price.propose": False,
    "costing.material_price.approve": True,
    "costing.estimate.read": False,
    "costing.estimate.manage": False,
    "costing.estimate.review": False,
    "costing.breakdown.read": False,
    "costing.margin.read": False,
    "costing.quote.read": False,
    "costing.quote.manage": False,
    "costing.quote.issue": True,
    "hr.labour_rate.run": True,
    "hr.payroll.read": True,
    "hr.skill.read": False,
    "hr.skill.manage": False,
    "hr.skill.approve": True,
    "hr.payroll_request.read": True,
    "hr.payroll_request.create": False,
    "hr.payroll_request.decide": True,
    # one per stage, not in the contract yet (hr/pay.STAGE_PERMISSION)
    "hr.payroll_performance.decide": True,
    "hr.payroll_hr.decide": True,
    "hr.payroll_management.decide": True,
    "analytics.metric.read": False,
    "analytics.metric.manage": False,
    "analytics.metric.approve": True,
    # an existing permission of another module, for the lineage tests
    "commercial.order.read": False,
}
COSTING = tuple(p for p in PERMISSIONS if p.startswith("costing."))
PAYROLL = "hr.payroll.read"
BLIND = tuple(p for p in COSTING if p not in ("costing.breakdown.read", "costing.margin.read"))

POLICY = policy.CostPolicy(
    charges=MappingProxyType(dict.fromkeys(policy.OpenComponent, policy.Charge.NOT_CHARGED)),
    setup_batches=D(1),
)


def close_policy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(policy, "CURRENT", POLICY)


def approve_metric_names(monkeypatch: pytest.MonkeyPatch) -> None:
    """TEST-ONLY: names on the two lists of the metrics policy, which are empty while P10-D5 / D7 are open."""
    monkeypatch.setattr(
        metric_policy, "SOURCES", frozenset({"engineering_resource_class", "workforce_member"})
    )
    monkeypatch.setattr(metric_policy, "DIMENSIONS", frozenset({"line", "shift"}))


def holder(*permissions: str, mfa: bool = True) -> Who:
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    code = f"syn_p10_{secrets.token_hex(4)}"
    role = Role.objects.create(code=code, name_fa=SYN, kind="BUSINESS", status="DRAFT")
    for action in permissions:
        Permission.objects.get_or_create(
            action=action,
            defaults={
                "module": action.split(".")[0],
                "description_fa": SYN,
                "mfa_step_up": PERMISSIONS[action],
                "business_approval": False,
                "maker_checker": False,
                "matrix_version": "99.0",
                "decision_id": "DEC-021",
            },
        )
        RolePermission.objects.create(role=role, permission_id=action, grant_mode="SCOPE")
    Role.objects.filter(pk=role.pk).update(status="ACTIVE", matrix_version="99.0")
    who = person()
    give_role(who, code)
    return Who(who, caller(who, mfa=mfa))


@dataclass(frozen=True)
class World:
    bom: BomRevision
    opc: OpcRevision
    line: BomLine
    price: MaterialPriceRevision
    labour: RateRevision | None
    machine: RateRevision

    @property
    def body(self) -> dict[str, Any]:
        return {
            "style_revision_id": str(self.bom.style_revision_id),
            "bom_revision_id": str(self.bom.pk),
            "opc_revision_id": str(self.opc.pk),
            "quantity": "3",
            "as_of": AS_OF.isoformat(),
        }


def time_policy() -> TimePolicy:
    found = TimePolicy.objects.filter(status="APPROVED").first()
    if found is not None:
        return found
    maker = user()
    row = _policy(
        maker,
        decision_id="DEC-011",
        centre_method="MEDIAN",
        rating_method="UNRATED",
        allowance_basis="PCT_OF_BASIC",
    )
    approved: TimePolicy = f4.decide(TimePolicy, row, maker, user())
    return approved


def _publish(op: Any, maker: Any, approver: Any, values: dict[str, Any]) -> None:
    st = f4.study(op, maker)
    TimeStudy.objects.filter(pk=st.pk).update(status="COLLECTING")
    TimeStudy.objects.filter(pk=st.pk).update(status="CLOSED", closed_at=Now())
    st.refresh_from_db()
    std = _standard(op, st, maker, **values)
    one = TimeStandard.objects.filter(pk=std.pk)
    one.update(status="UNDER_REVIEW", submitted_by=maker, submitted_at=Now())
    one.update(status="APPROVED", decided_by=approver, decided_at=Now(), policy_revision=time_policy())
    one.update(status="PUBLISHED", published_by=user(), published_at=Now(), effective_from_utc=START_UTC)


def piece() -> MaterialUom:
    """The order unit PIECE as a material unit: the output unit of a time standard is one of these."""
    found = MaterialUom.objects.filter(pk="PIECE").first()
    return found or f4.uom("COUNT", code="PIECE")


@contextmanager
def unguarded() -> Iterator[Any]:
    """TEST-ONLY: a cursor with the triggers off, to let time pass or to make a row of before a rule."""
    with connection.cursor() as cur:
        cur.execute("SET LOCAL session_replication_role = replica")
        yield cur
        cur.execute("SET LOCAL session_replication_role = origin")


def world(
    *,
    labour: bool = True,
    members: int = 1,
    labour_amount: str = "10",
    machine_amount: str = "20",
    price_amount: str = "7",
    output_unit: str | None = "PIECE",
    labour_minutes: Mapping[str, Any] = MappingProxyType({}),
    wait: Mapping[str, Any] | None = None,
) -> World:
    """For 3 products, with :data:`POLICY`:

    material 2 parts x 1.5 x (1 + 0.1) x 3 = 9.9 at 7 = 69.3; labour 1.25 min x 3 at 10 = 37.5; machine
    0.5 min x 3 at 20 = 30; machine set-up 4 min x 1 batch at 20 = 80. Total 216.8, per product 72.2667;
    without the labour operation 179.3 and 59.7667. ``members`` = size of the group behind the labour rate;
    ``labour_minutes`` = other values of the standard of the labour operation; ``wait`` = the values of the
    standard of an added WAIT operation.
    """
    piece()
    maker, approver = user(), user()
    style_rev = f2.styled()[4]
    bom, opc = f4.bom_revision(style_rev, maker), f4.opc_revision(style_rev, maker)
    unit = f4.uom("AREA")
    part = f4.node(f4.root(bom), unit, qty="2")
    ln = f4.line(
        part, material=f4.material(unit), qty_uom=unit, net_qty=D("1.5"), resolution="RESOLVED",
        waste_rate=D("0.1"), waste_source="LINE", waste_reason="synthetic",
    )  # fmt: skip
    f4.decide(BomRevision, bom, maker, approver)

    def need(op: Any, kind: str) -> Any:
        cls = f5.resource_class(kind)
        OpcResourceRequirement.objects.create(opc_revision=opc, operation=op, resource_class=cls)
        return cls

    todo: list[tuple[Any, dict[str, Any]]] = []
    skill = None
    if labour:
        op = f4.operation(opc, "10")
        skill = need(op, "SKILL")
        zero = {"setup_person_min_per_batch": D(0), "setup_machine_min_per_batch": D(0)}
        todo.append(
            (op, {"std_person_min_per_unit": D("1.25"), "wait_calendar_min": D(0), **zero, **labour_minutes})
        )
    if wait is not None:
        todo.append((f4.operation(opc, "15", "WAIT"), {"std_person_min_per_unit": D(0), **wait}))
    op = f4.operation(opc, "20", "MACHINE", min_persons=0, max_persons=0)
    tool = need(op, "MACHINE_CLASS")
    times = {
        "std_person_min_per_unit": D(0),
        "std_machine_min_per_unit": D("0.5"),
        "setup_person_min_per_batch": D(0),
        "setup_machine_min_per_batch": D(4),
        "wait_calendar_min": D(0),
    }
    todo.append((op, times))
    f4.decide(OpcRevision, opc, maker, approver)
    for op, values in todo:
        _publish(op, maker, approver, {"output_uom_id": output_unit, **values})

    def decided(kind: str, cls: Any, amount: str) -> RateRevision:
        by = user()
        card = f.rate_card(kind, resource_class=cls)
        more: dict[str, Any] = {}
        if kind == "LABOUR":
            records = [f.pay_record(f.approved_pay_request()) for _ in range(members)]
            more["labour_rate_run"] = f.labour_run(cls, records)
        row: RateRevision = f.decide(f.rate(card, amount=amount, by=by, created_by=by, **more))
        return row

    by = user()
    return World(
        bom,
        opc,
        ln,
        f.decide(f.price(ln, amount=price_amount, proposed_by=by, created_by=by)),
        decided("LABOUR", skill, labour_amount) if skill else None,
        decided("MACHINE", tool, machine_amount),
    )
