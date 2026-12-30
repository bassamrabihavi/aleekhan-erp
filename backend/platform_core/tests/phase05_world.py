"""Synthetic PHASE_05 planning world for the 05.3 engine tests (not a test module). Every value is SYNTHETIC
(«محیط آزمایشی — داده ساختگی»): the order, style, OPC, durations, shift times, people, skills and machines
are invented test inputs, never a factory value (DEC-013 / DEC-034 / DEC-086 / DEC-087 (a), DEC-012 (b)).

* demand: an order built through the PHASE_02 engine (create -> lines with a due date -> validate -> confirm
  -> RELEASED_TO_PLAN) - the rows of ``planning_demand_v``;
* engineering: package / BOM through the PHASE_04 engine (test helpers of 04.3), an OPC with the requested
  operations, resource requirements and finish-start edges, approved and released (pins); PUBLISHED time
  standards are written row by row with three distinct people (same ORM path as the 04.2 schema tests; the
  engine path under the signed DEC-011 sheet is tested in ``test_phase04_dec011``); ``OpSpec.basis``
  ESTIMATE writes a published estimate «تخمین» (DEC-011 item 7);
* resources: lines (product type link, APPROVED calendar 08:00-12:00 local every day from 2030-03-01),
  members with ACTIVE shift assignments and APPROVED TRAINED skills, machines homed on a line.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db.models.functions import Now

from platform_core.commercial import orders
from platform_core.commercial.models import CustomerOrderLine
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.phase02_engine import Who, chain, holder
from platform_core.engineering import opc, release
from platform_core.engineering.bom_models import BomNode
from platform_core.engineering.models import TechnicalPackage
from platform_core.engineering.opc_models import OpcOperation, OpcRevision, ResourceClass
from platform_core.engineering.time_models import TimePolicy, TimeStandard, TimeStudy
from platform_core.identity.models import User
from platform_core.maintenance.models import Machine
from platform_core.product_identity.models import Serial
from platform_core.resources.models import (
    CalendarRevision,
    CalendarWeekDay,
    LineInstance,
    LineProductType,
    ResourceCalendar,
)
from platform_core.workforce.models import ShiftAssignment, SkillValidity, WorkforceMember

from .test_phase04_engine_services import (
    _approve_opc,
    _approved_bom,
    _approved_package,
    _fresh,
)

TEHRAN = dt.timezone(dt.timedelta(hours=3, minutes=30))  # Asia/Tehran has no DST since 2022
DAY0 = dt.date(2030, 3, 4)  # synthetic Monday
H0 = dt.datetime(2030, 3, 4, 0, 0, tzinfo=TEHRAN)  # horizon start = local midnight
CAL_FROM = dt.date(2030, 3, 1)
SHIFT = (dt.time(8, 0), dt.time(12, 0))  # synthetic 240-minute day


def people() -> dict[str, Who]:
    return {
        "engo": holder("engineering_officer"),
        "enga": holder("engineering_approver"),
        "enga2": holder("engineering_approver"),
        "co": holder("commercial_officer"),
        "plo": holder("planning_officer"),
        "po": holder("planning_officer"),
        "po2": holder("planning_officer"),
        "plm": holder("planning_manager"),
        "plm2": holder("planning_manager"),
        "pm": holder("production_manager"),
        "pm2": holder("production_manager"),
        "cm": holder("commercial_manager"),
        "owner": holder("owner_admin"),
        "viewer": holder("management_viewer"),
    }


@dataclass
class OpSpec:
    seq: str
    kind: str = "MANUAL"
    skills: tuple[str, ...] = ()  # names of skill classes of the world
    free: int = 0  # persons without a skill requirement
    machines: tuple[str, ...] = ()  # names of machine classes of the world
    person_min: str | None = "6"  # per unit (10 units per line -> 60 minutes)
    machine_min: str | None = None
    wait_min: str | None = None
    after: tuple[str, ...] = ()  # predecessor seq labels
    publish: bool = True
    basis: str = "MEASURED"  # DEC-011 item 7: "ESTIMATE" = a published «تخمین» (never FIRM)
    template: Any = None  # DEC-011 item 6: the operation template (its code = the stable operation key)
    on_part: bool = False  # DEC-011 item 6: the operation works on the world's PART node (part shape)


@dataclass
class World:
    p: dict[str, Who]
    style: Any
    style_rev: Any
    order_lines: list[CustomerOrderLine]
    serials: list[Serial]
    package: TechnicalPackage
    opc_revision: OpcRevision
    ops: dict[str, OpcOperation]
    standards: dict[str, TimeStandard]
    classes: dict[str, ResourceClass] = field(default_factory=dict)
    lines: dict[str, LineInstance] = field(default_factory=dict)
    calendars: dict[str, ResourceCalendar] = field(default_factory=dict)
    cal_revs: dict[str, CalendarRevision] = field(default_factory=dict)
    members: dict[str, WorkforceMember] = field(default_factory=dict)
    machines: dict[str, Machine] = field(default_factory=dict)

    @property
    def order_line_ids(self) -> list[uuid.UUID]:
        return [ln.pk for ln in self.order_lines]


# --------------------------------------------------------------------------------------------- demand
def released_demand(
    p: dict[str, Who], *, n: int = 2, due: dt.date | None = dt.date(2030, 3, 6)
) -> tuple[Any, Any, list[CustomerOrderLine]]:
    co, plo = p["co"], p["plo"]
    s, r = chain()
    o = orders.create_order(
        co.caller,
        customer_id=f2.customer().pk,
        order_type="series_production",
        order_date=dt.date(2030, 1, 10),
        customer_representative_name=f"نماینده ساختگی {f5.SYN}",
    )
    for _ in range(n):
        o.refresh_from_db()
        orders.add_line(
            co.caller,
            o.pk,
            expected_version=o.row_version,
            style_id=s.pk,
            quantity=10,
            requested_due_date=due,
        )
    o.refresh_from_db()
    o = orders.validate_order(co.caller, o.pk, expected_version=o.row_version)
    o = orders.confirm_order(plo.caller, o.pk, expected_version=o.row_version)
    o = orders.release_order(plo.caller, o.pk, expected_version=o.row_version)
    lines = list(CustomerOrderLine.objects.filter(order=o, status="CONFIRMED").order_by("line_no"))
    return s, r, lines


# --------------------------------------------------------------------------------------------- engineering
def _published(
    op: OpcOperation, sr: Any, spec: OpSpec, people_: tuple[User, User, User], policy: Any
) -> TimeStandard:
    maker, approver, publisher = people_
    st = f4.study(op, maker)
    TimeStudy.objects.filter(pk=st.pk).update(status="COLLECTING")
    TimeStudy.objects.filter(pk=st.pk).update(status="CLOSED", closed_at=Now())
    std = TimeStandard.objects.create(
        standard_no=f"STD-SYN-{uuid.uuid4().hex[:8]}",
        revision_no=1,
        style_revision_id=sr.pk,
        opc_operation=op,
        method_key="SYN_METHOD",
        resource_config_hash=f5.sha("synthetic config"),
        study=st,
        std_person_min_per_unit=Decimal(spec.person_min) if spec.person_min else None,
        std_machine_min_per_unit=Decimal(spec.machine_min) if spec.machine_min else None,
        wait_calendar_min=Decimal(spec.wait_min) if spec.wait_min else None,
        basis=spec.basis,
        created_by=maker,
    )
    TimeStandard.objects.filter(pk=std.pk).update(
        status="UNDER_REVIEW", submitted_by=maker, submitted_at=Now()
    )
    TimeStandard.objects.filter(pk=std.pk).update(
        status="APPROVED", decided_by=approver, decided_at=Now(), policy_revision=policy
    )
    TimeStandard.objects.filter(pk=std.pk).update(
        status="PUBLISHED", published_by=publisher, published_at=Now(), effective_from_utc=Now()
    )
    std.refresh_from_db()
    return std


def engineering(
    p: dict[str, Who],
    sr: Any,
    specs: list[OpSpec],
    classes: dict[str, ResourceClass],
    *,
    pattern: Any = None,
) -> tuple[TechnicalPackage, OpcRevision, dict[str, OpcOperation], dict[str, TimeStandard]]:
    engo = p["engo"]
    pkg = _approved_package(p, sr)
    b = _approved_bom(p, sr, **({"pattern_dxf_artifact_id": pattern.pk} if pattern is not None else {}))
    part = BomNode.objects.filter(bom_revision=b, node_kind="PART").order_by("id").first()
    r = opc.create_opc_revision(engo.caller, style_revision_id=sr.pk)
    ops: dict[str, OpcOperation] = {}
    for spec in specs:
        r = _fresh(OpcRevision, r)
        persons = len(spec.skills) + spec.free if spec.kind != "WAIT" else 0
        ops[spec.seq] = opc.add_operation(
            engo.caller,
            r.pk,
            expected_version=r.row_version,
            seq_label=spec.seq,
            title_fa=f"عملیات ساختگی {spec.seq} {f5.SYN}",
            op_kind=spec.kind,
            min_persons=persons,
            max_persons=persons,
            template_id=spec.template.pk if spec.template is not None else None,
            bom_node_id=part.pk if spec.on_part and part is not None else None,
        )
        reqs: dict[str, int] = {}
        for name in (*spec.skills, *spec.machines):
            reqs[name] = reqs.get(name, 0) + 1
        for name, q in reqs.items():
            r = _fresh(OpcRevision, r)
            opc.add_resource_requirement(
                engo.caller,
                r.pk,
                expected_version=r.row_version,
                operation_id=ops[spec.seq].pk,
                resource_class_id=classes[name].pk,
                quantity=q,
            )
    for spec in specs:
        for pred in spec.after:
            r = _fresh(OpcRevision, r)
            opc.add_dependency(
                engo.caller,
                r.pk,
                predecessor_id=ops[pred].pk,
                successor_id=ops[spec.seq].pk,
                expected_version=r.row_version,
            )
    r = _approve_opc(p, r)
    policy = approved_policy(engo.user, p["enga2"].user)
    trio = (engo.user, p["enga"].user, p["pm"].user)
    standards = {s.seq: _published(ops[s.seq], sr, s, trio, policy) for s in specs if s.publish}
    pkg = release.release_technical_package(
        p["enga"].caller, pkg.pk, expected_version=_fresh(TechnicalPackage, pkg).row_version
    )
    return pkg, r, ops, standards


def approved_policy(maker: User, approver: User) -> TimePolicy:
    """The APPROVED synthetic time policy (DEC-011 method sheet) the world's standards cite.

    05.6 (REV-0554): safe in a shared database too (the E2E / fidelity seed runs after the PHASE_04 specs): an
    APPROVED policy that already exists is re-used (one APPROVED revision per policy code); otherwise the next
    revision is created (revision > 1 carries its change reason) and approved by a second person."""
    from platform_core.devtools import phase04_factories as f4

    existing = TimePolicy.objects.filter(status="APPROVED").order_by("-revision_no").first()
    if existing is not None:
        return existing
    n = (TimePolicy.objects.order_by("-revision_no").values_list("revision_no", flat=True).first() or 0) + 1
    extra = {} if n == 1 else {"change_reason": "سیاست زمان ساختگی (محیط آزمایشی — داده ساختگی)"}
    pol = TimePolicy.objects.create(
        revision_no=n,
        created_by=maker,
        decision_id="DEC-011",
        centre_method="MEDIAN",
        rating_method="UNRATED",
        allowance_basis="PCT_OF_BASIC",
        **extra,
    )
    out: TimePolicy = f4.decide(TimePolicy, pol, maker, approver)
    return out


# --------------------------------------------------------------------------------------------- resources
def approved_calendar(
    maker: User, approver: User, *, start: dt.time = SHIFT[0], end: dt.time = SHIFT[1]
) -> tuple[ResourceCalendar, CalendarRevision]:
    cal = f5.calendar()
    rev = f5.calendar_revision(cal, maker, valid_from=CAL_FROM)
    s = f5.shift(rev, "S1", start, end)
    for d in range(1, 8):
        CalendarWeekDay.objects.create(calendar_revision=rev, iso_weekday=d, shift=s)
    rev = f4.decide(CalendarRevision, rev, maker, approver)
    return cal, rev


def add_line(w: World, name: str, *, calendar: bool = True) -> LineInstance:
    maker, approver = w.p["pm"].user, w.p["pm2"].user
    cal = None
    if calendar:
        cal, rev = approved_calendar(maker, approver)
        w.calendars[name], w.cal_revs[name] = cal, rev
    ln = f5.line(calendar=cal)
    LineProductType.objects.create(
        line=ln, product_class_id=w.style.product.product_type_id, created_by=maker
    )
    w.lines[name] = ln
    return ln


def add_member(
    w: World, name: str, line: str, *, skills: tuple[str, ...] = (), calendar: str | None = None
) -> WorkforceMember:
    m = f5.member(home_line=w.lines[line])
    ShiftAssignment.objects.create(
        member=m,
        line=w.lines[line],
        calendar=w.calendars[calendar or line],
        valid_from=CAL_FROM,
        created_by=w.p["pm"].user,
    )
    for sk in skills:
        v = SkillValidity.objects.create(
            member=m,
            resource_class=w.classes[sk],
            skill_status="TRAINED",
            valid_from=CAL_FROM,
            proposed_by=w.p["pm"].user,
        )
        SkillValidity.objects.filter(pk=v.pk).update(
            status="APPROVED", decided_by=w.p["pm2"].user, decided_at=Now()
        )
    w.members[name] = m
    return m


def add_machine(w: World, name: str, line: str, cls: str, **over: Any) -> Machine:
    m = f5.machine(w.p["pm"].user, resource_class=w.classes[cls], home_line=w.lines[line], **over)
    w.machines[name] = m
    return m


def world(
    p: dict[str, Who],
    specs: list[OpSpec],
    *,
    n: int = 2,
    due: dt.date | None = dt.date(2030, 3, 6),
    skills: tuple[str, ...] = ("K",),
    machine_classes: tuple[str, ...] = (),
    tool_classes: tuple[str, ...] = (),
    pattern: Any = None,
) -> World:
    f5.ensure_phase05_catalogue()
    classes = {k: f5.resource_class("SKILL") for k in skills}
    classes.update({k: f5.resource_class("MACHINE_CLASS") for k in machine_classes})
    classes.update({k: f5.resource_class("TOOL_KIND") for k in tool_classes})
    s, sr, lines = released_demand(p, n=n, due=due)
    pkg, r, ops, stds = engineering(p, sr, specs, classes, pattern=pattern)
    serials = [Serial.objects.get(pk=ln.serial_id or uuid.uuid4()) for ln in lines]
    return World(p, s, sr, lines, serials, pkg, r, ops, stds, classes=classes)
