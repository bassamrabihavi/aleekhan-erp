"""Synthetic PHASE_05 builders (05.2). Every value here is SYNTHETIC and labelled «محیط آزمایشی — داده
ساختگی»:
no real line, calendar, shift time, break, holiday, crew, headcount, person, skill, machine, slot count,
downtime,
program, forecast or SWU value (DEC-013 / DEC-034 / DEC-086 / DEC-087 (a), DEC-012 (b); DEC-028 / DEC-046).
Synthetic
codes start with ``SYN`` so they read as test data at a glance; synthetic clock times are arbitrary test
inputs, never
a factory shift.

* :func:`ensure_phase05_catalogue` re-creates the 0048 job type and the 0049 matrix v5.0 rows after a
  transactional
  flush, with the same frozen values.
* The builders write rows directly (the 05.3 engine owns the use cases, audit and outbox).
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from importlib import import_module
from typing import Any

from django.db.models.functions import Now

from platform_core.commercial.models import CustomerOrderLine
from platform_core.engineering.opc_models import OpcOperation, ResourceClass
from platform_core.identity.models import Permission, User
from platform_core.maintenance.models import Machine
from platform_core.planning.models import (
    CapacityScenario,
    ForecastLine,
    PlanningProgram,
    ProgramVersion,
    ScenarioRun,
    ScheduleVersion,
)
from platform_core.resources.models import (
    CalendarRevision,
    CalendarShift,
    CalendarWeekDay,
    LineInstance,
    ResourceCalendar,
)
from platform_core.workforce.models import WorkforceMember

from . import phase02_factories as f2
from . import phase04_factories as f4
from .phase01_factories import SYN, user

__all__ = ["SYN"]

T0 = datetime(2030, 3, 1, 6, 0, tzinfo=UTC)  # synthetic instant (year 2030: never a real plan)


def _n() -> str:
    return secrets.token_hex(4)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def at(hours: float) -> datetime:
    return T0 + timedelta(hours=hours)


# ----------------------------------------------------------------------------------------- catalogue
def ensure_phase05_catalogue() -> None:
    """After a transactional flush: the 0048 solver job type and the 0049 matrix v5.0 (DEC-084 (a) APPROVED),
    same
    frozen values. The 0047 guard functions are DDL (not flushed)."""
    from platform_core.jobs.models import JobDefinition

    from .phase03_factories import _ensure_matrix_v30

    v50 = import_module("platform_core.migrations.0049_dec084_matrix_v50")
    if not Permission.objects.filter(action__in=list(v50.PERMISSIONS)).exists():
        _ensure_matrix_v30(v50)  # generic: permissions, new roles, grants, re-used roles -> 5.0
    m48 = import_module("platform_core.migrations.0048_phase05_seed_catalogue")
    JobDefinition.objects.get_or_create(
        job_type=m48.JOB_TYPE,
        defaults={
            "name_fa": m48.JOB_NAME_FA,
            "cancellable": True,
            "protected": False,
            "decision_id": m48.JOB_DECISION,
        },
    )


# ----------------------------------------------------------------------------------------- resources
def resource_class(kind: str = "SKILL", **over: Any) -> ResourceClass:
    data: dict[str, Any] = {"kind": kind, "code": f"SYN_{_n().upper()}", "label_fa": f"کلاس ساختگی {SYN}"}
    data.update(over)
    return ResourceClass.objects.create(**data)


def calendar(**over: Any) -> ResourceCalendar:
    data: dict[str, Any] = {
        "code": f"SYN-CAL-{_n().upper()}",
        "title_fa": f"تقویم ساختگی {SYN}",
        "scope_kind": "LINE",
    }
    data.update(over)
    return ResourceCalendar.objects.create(**data)


def line(**over: Any) -> LineInstance:
    data: dict[str, Any] = {"code": f"SYN-L-{_n().upper()}", "title_fa": f"خط ساختگی {SYN}"}
    data.update(over)
    return LineInstance.objects.create(**data)


def calendar_revision(cal: ResourceCalendar, maker: User, **over: Any) -> CalendarRevision:
    data: dict[str, Any] = {
        "calendar": cal,
        "revision_no": 1,
        "valid_from": date(2030, 1, 1),
        "created_by": maker,
    }
    data.update(over)
    return CalendarRevision.objects.create(**data)


def shift(
    rev: CalendarRevision, code: str = "S1", start: time = time(1, 0), end: time = time(2, 0), **over: Any
) -> CalendarShift:
    data: dict[str, Any] = {
        "calendar_revision": rev,
        "shift_code": code,
        "title_fa": f"شیفت ساختگی {SYN}",
        "start_local": start,
        "end_local": end,
        "crosses_midnight": end <= start,
    }
    data.update(over)
    return CalendarShift.objects.create(**data)


def approved_calendar_revision(maker: User, approver: User, **over: Any) -> CalendarRevision:
    """A synthetic calendar revision with one shift on ISO weekday 1, DRAFT -> SUBMITTED -> APPROVED."""
    rev = calendar_revision(calendar(), maker, **over)
    s = shift(rev)
    CalendarWeekDay.objects.create(calendar_revision=rev, iso_weekday=1, shift=s)
    return f4.decide(CalendarRevision, rev, maker, approver)  # type: ignore[no-any-return]


def member(**over: Any) -> WorkforceMember:
    data: dict[str, Any] = {"display_label": f"نفر ساختگی {_n()} {SYN}"}
    data.update(over)
    return WorkforceMember.objects.create(**data)


def machine(maker: User, **over: Any) -> Machine:
    data: dict[str, Any] = {
        "code": f"SYN-M-{_n().upper()}",
        "title_fa": f"ماشین ساختگی {SYN}",
        "resource_class": over.pop("resource_class", None) or resource_class("MACHINE_CLASS"),
        "created_by": maker,
    }
    data.update(over)
    return Machine.objects.create(**data)


# ----------------------------------------------------------------------------------------- planning
def program(maker: User, **over: Any) -> PlanningProgram:
    data: dict[str, Any] = {
        "kind": "SEASON",
        "code": f"PG-1300-{secrets.randbelow(9999) + 1}",
        "title_fa": f"برنامه ساختگی {SYN}",
        "period_start": date(2030, 1, 1),
        "period_end": date(2030, 6, 30),
        "created_by": maker,
    }
    data.update(over)
    return PlanningProgram.objects.create(**data)


def program_version(prog: PlanningProgram, maker: User, **over: Any) -> ProgramVersion:
    data: dict[str, Any] = {"program": prog, "version_no": 1, "created_by": maker}
    data.update(over)
    return ProgramVersion.objects.create(**data)


def decide_version(
    v: ProgramVersion, maker: User, approver: User, status: str = "APPROVED"
) -> ProgramVersion:
    return f4.decide(ProgramVersion, v, maker, approver, status)  # type: ignore[no-any-return]


def forecast_line(v: ProgramVersion, product: Any, qty: str = "100", **over: Any) -> ForecastLine:
    data: dict[str, Any] = {
        "program_version": v,
        "product": product,
        "quantity": Decimal(qty),
        "uom_id": product.product_type.uom_id,
        "period_start": date(2030, 2, 1),
        "period_end": date(2030, 2, 28),
    }
    data.update(over)
    return ForecastLine.objects.create(**data)


def confirmed_lines(n: int = 1, **order_over: Any) -> tuple[list[CustomerOrderLine], Any]:
    """``n`` CONFIRMED synthetic order lines with serials (PHASE_02 confirm harness); returns (lines,
    style)."""
    o, _lines, _creator = f2.validated_order(n, **order_over)
    f2.confirm_order(o.pk, user())
    fresh = list(CustomerOrderLine.objects.select_related("style__product__product_type").filter(order=o))
    return sorted(fresh, key=lambda ln: ln.line_no), fresh[0].style


def scenario(creator: User, kind: str = "WHAT_IF", **over: Any) -> CapacityScenario:
    data: dict[str, Any] = {
        "code": f"SYN-SC-{_n().upper()}",
        "title_fa": f"سناریوی ساختگی {SYN}",
        "kind": kind,
        "horizon_from": at(0),
        "horizon_to": at(24 * 14),
        "created_by": creator,
    }
    data.update(over)
    return CapacityScenario.objects.create(**data)


def run(sc: CapacityScenario, creator: User, **over: Any) -> ScenarioRun:
    data: dict[str, Any] = {
        "scenario": sc,
        "scenario_kind": sc.kind,
        "idempotency_key": uuid.uuid4(),
        "time_limit_seconds": 30,  # TECHNICAL DEFAULT of the synthetic test, not a business number
        "input_hash": sha(_n()),
        "input_snapshot": {"synthetic": True},
        "rule_set_version": "syn-technical-default",
        "rule_set_status": "TECHNICAL_DEFAULT",
        "created_by": creator,
    }
    data.update(over)
    return ScenarioRun.objects.create(**data)


def start(r: ScenarioRun) -> ScenarioRun:
    ScenarioRun.objects.filter(pk=r.pk).update(state="RUNNING", started_at=Now())
    r.refresh_from_db()
    return r


def finish(
    r: ScenarioRun, solver_status: str = "OPTIMAL", stop_reason: str = "COMPLETED", **over: Any
) -> ScenarioRun:
    if r.state == "QUEUED":
        start(r)
    data: dict[str, Any] = {
        "state": "SUCCEEDED",
        "solver_status": solver_status,
        "stop_reason": stop_reason,
        "finished_at": Now(),
    }
    data.update(over)
    ScenarioRun.objects.filter(pk=r.pk).update(**data)
    r.refresh_from_db()
    return r


def approve_run(r: ScenarioRun, approver: User) -> ScenarioRun:
    ScenarioRun.objects.filter(pk=r.pk).update(
        approval_status="APPROVED", decided_by=approver, decided_at=Now()
    )
    r.refresh_from_db()
    return r


def approved_committable_run(
    creator: User,
    approver: User,
    cal_rev: CalendarRevision,
    *,
    eligible: bool = False,
    kind: str = "COMMIT_CANDIDATE",
) -> ScenarioRun:
    sc = scenario(creator, kind)
    extra: dict[str, Any] = {"calendar_revision_ids": [str(cal_rev.pk)]}
    if eligible:
        extra.update(rule_set_status="APPROVED", rule_set_version="syn-approved-rule-set")
    r = run(sc, creator, **extra)
    r = finish(r, firm_commit_eligible=eligible)
    return approve_run(r, approver)


def schedule_version(
    r: ScenarioRun, committer: User, version_no: int | None = None, **over: Any
) -> ScheduleVersion:
    data: dict[str, Any] = {
        "version_no": version_no or (ScheduleVersion.objects.count() + 1),
        "source_run": r,
        "solver_status": r.solver_status,
        "relative_gap": r.relative_gap,
        "horizon_from": r.scenario.horizon_from,
        "horizon_to": r.scenario.horizon_to,
        "input_hash": r.input_hash,
        "approved_by_id": r.decided_by_id,
        "committed_by": committer,
    }
    data.update(over)
    return ScheduleVersion.objects.create(**data)


def opc_operation(style_rev: Any, maker: User) -> OpcOperation:
    rev = f4.opc_revision(style_rev, maker)
    return f4.operation(rev, "10")
