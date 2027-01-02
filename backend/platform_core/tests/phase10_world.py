"""Synthetic PHASE_10 costing world for the 10.3 engine tests (not a test module). Every value is SYNTHETIC
(«محیط آزمایشی — داده ساختگی»): rates, prices, minutes, quantities and margins are invented test inputs.

* :func:`holder` - TEST-ONLY: a person with exactly the given permissions of the seeded catalogue, through a
  synthetic role of its own. Who gets what from the real roles is tested in ``test_phase10_matrix``.
* :data:`POLICY` - TEST-ONLY: the shipped policy without an overhead line, so that a test needs no overhead
  rate. ``with_overhead(POLICY)`` is the shipped policy.
* :func:`world` - an approved BOM and OPC with published time standards, and decided prices and rates.
"""

from __future__ import annotations

import datetime as dt
import secrets
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from importlib import import_module
from types import MappingProxyType
from typing import Any

import pytest
from django.conf import settings
from django.db import connection
from django.db.models.functions import Now

from platform_core.analytics import policy as metric_policy
from platform_core.costing import policy
from platform_core.costing.access import restricted_runs
from platform_core.costing.models import (
    Estimate,
    MaterialPriceRevision,
    RateRevision,
)
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase03_factories as f3
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.engine_fixtures import caller, ensure_catalogue, give_role, person
from platform_core.devtools.phase01_factories import SYN, org_unit, user
from platform_core.devtools.phase02_engine import Who
from platform_core.devtools.phase02_engine import holder as role_holder
from platform_core.engineering import time_groups
from platform_core.engineering.bom_models import BomLine, BomRevision
from platform_core.engineering.opc_models import OpcResourceRequirement, OpcRevision, OperationTemplate
from platform_core.engineering.time_models import StyleTimeGroup, TimePolicy, TimeStandard, TimeStudy
from platform_core.hr import pay
from platform_core.identity.models import Permission, Role, RoleAssignment, RolePermission
from platform_core.material.models import MaterialUom
from platform_core.tests.conftest import assert_throwaway_test_db
from platform_core.tests.test_phase04_schema import _policy, _standard

D = Decimal
D0 = f.D0
AS_OF = dt.date(2020, 2, 1)
FAR = dt.date(2099, 1, 1)
START_UTC = dt.datetime(2019, 12, 1, tzinfo=dt.UTC)

# permission -> fresh MFA: the matrix of migration 1004 (test_phase10_matrix compares it with the contract)
MATRIX = import_module("platform_core.migrations.1004_phase10_matrix_v100")
PERMISSIONS: dict[str, bool] = {
    **{action: flags[1] for action, flags in MATRIX.PERMISSIONS.items()},
    **{
        a: v[1]
        for name in ("1010_phase10_pay_deputies", "1013_phase10_hr_deputy")
        for a, v in import_module(f"platform_core.migrations.{name}").PERMISSIONS.items()
    },
    "commercial.order.read": False,  # of another module, for the lineage tests
}
COSTING = tuple(p for p in PERMISSIONS if p.startswith("costing."))
PAYROLL = "hr.payroll.read"
BLIND = tuple(p for p in COSTING if p not in ("costing.breakdown.read", "costing.margin.read"))

POLICY = policy.CostPolicy(
    charges=MappingProxyType(dict.fromkeys(policy.OpenComponent, policy.Charge.IN_OVERHEAD_RATE)),
    setup_batches=D(1),
)


def with_overhead(base: policy.CostPolicy) -> policy.CostPolicy:
    """TEST-ONLY: ``base`` with the shipped rule for overhead."""
    charge = policy.CURRENT.charges[policy.OpenComponent.OVERHEAD]
    charges = {**base.charges, policy.OpenComponent.OVERHEAD: charge}
    return policy.CostPolicy(charges=MappingProxyType(charges), setup_batches=base.setup_batches)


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
    if not Permission.objects.filter(action=PAYROLL).exists():  # flushed by an earlier test
        ensure_catalogue()
    code = f"syn_p10_{secrets.token_hex(4)}"
    role = Role.objects.create(code=code, name_fa=SYN, kind="BUSINESS", status="DRAFT")
    if any(a.startswith("hr.payroll_") and a.endswith(".decide") for a in permissions if a != pay.DECIDE):
        permissions = tuple(a for a in permissions if not a.endswith(".deputise"))  # nobody is both (1015)
    for action in permissions:
        RolePermission.objects.create(role=role, permission_id=action, grant_mode="SCOPE")
    Role.objects.filter(pk=role.pk).update(status="ACTIVE", matrix_version="99.0")
    who = person()
    give_role(who, code)
    return Who(who, caller(who, mfa=mfa))


def reviewer(est: Estimate, finance: Who) -> Who:
    """Who may review ``est`` (P10-D16): ``finance``, or an owner when Finance does not see its amounts.
    The rule itself is tested in ``test_phase10_estimate_reviewer``."""
    return role_holder("owner_admin") if est.pk in restricted_runs([est.pk]) else finance


def narrow(who: Who, *, to_unit: bool = True) -> None:
    """TEST-ONLY: the roles of ``who`` end, and with ``to_unit`` hold again for one organisation unit only."""
    held = list(RoleAssignment.objects.filter(user=who.user, status="ACTIVE").select_related("role"))
    RoleAssignment.objects.filter(pk__in=[a.pk for a in held]).update(
        status="REVOKED", revoked_at=Now(), revoked_by=user(), revoke_reason="synthetic revoke"
    )
    for a in held if to_unit else ():
        give_role(who.user, a.role.code, scope_kind="ORG_UNIT", scope_unit=org_unit())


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


@dataclass(frozen=True)
class Shape:
    """What two styles must share before a time of one may stand in for the other (DEC-011, item 6)."""

    template: Any
    pattern: Any
    skill: Any

    @classmethod
    def new(cls) -> Shape:
        by = user()
        template = OperationTemplate.objects.create(
            revision_no=1, operation_code=f"SYN-{secrets.randbelow(900) + 100}", family="BAG",
            title_fa="synthetic", op_kind="MANUAL", provenance_tag="PROPOSED", created_by=by,
        )  # fmt: skip
        return cls(template, f3.dxf_artifact(by), f5.resource_class("SKILL"))


def time_group(*worlds: World, code: str = "SYN-GROUP", why: str = "") -> StyleTimeGroup:
    """An approved group of their styles; the same code again = a new revision that replaces the other."""
    maker, head = role_holder("engineering_officer"), role_holder("engineering_approver")
    g = time_groups.create_group(
        maker.caller, group_code=code, name_fa="synthetic", change_reason=why,
        style_ids=[w.bom.style_revision.style_id for w in worlds],
    )  # fmt: skip
    g = time_groups.submit_group(maker.caller, g.pk, expected_version=g.row_version)
    return time_groups.decide_group(head.caller, g.pk, approve=True, expected_version=g.row_version)


def world(
    *,
    shape: Shape | None = None,
    own_time: bool = True,
    labour_ops: Sequence[str] = ("10",),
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
    standard of an added WAIT operation. ``shape`` = template, part and skill of the labour operations;
    ``own_time=False`` = no standard is published for them.
    """
    piece()
    maker, approver = user(), user()
    style_rev = f2.styled()[4]
    bom, opc = f4.bom_revision(style_rev, maker), f4.opc_revision(style_rev, maker)
    unit = f4.uom("AREA")
    part = f4.node(f4.root(bom), unit, qty="2", **({"pattern_dxf_artifact": shape.pattern} if shape else {}))
    ln = f4.line(
        part, material=f4.material(unit), qty_uom=unit, net_qty=D("1.5"), resolution="RESOLVED",
        waste_rate=D("0.1"), waste_source="LINE", waste_reason="synthetic",
    )  # fmt: skip
    f4.decide(BomRevision, bom, maker, approver)

    def need(op: Any, kind: str, cls: Any = None) -> Any:
        cls = cls or f5.resource_class(kind)
        OpcResourceRequirement.objects.create(opc_revision=opc, operation=op, resource_class=cls)
        return cls

    todo: list[tuple[Any, dict[str, Any]]] = []
    skill = None
    for seq in labour_ops if labour else ():
        op = f4.operation(opc, seq, **({"template": shape.template, "bom_node": part} if shape else {}))
        skill = need(op, "SKILL", shape.skill if shape else skill)
        if not own_time:
            continue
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
        known = RateRevision.objects.filter(card__resource_class=cls, status="APPROVED").first()
        if known is not None:  # of another world with the same skill
            return known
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
