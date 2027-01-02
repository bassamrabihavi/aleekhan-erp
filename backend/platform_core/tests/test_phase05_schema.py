"""PHASE_05 / 05.2 schema contract: tables, names, CHECK / UNIQUE / FK / EXCLUDE / trigger guards, the
non-sensitive seed (0048) and the matrix v5.0 seed (0049, DEC-084 = N5-1 (a) APPROVED). Synthetic data only
(``phase05_factories``): no real line, calendar, shift time, holiday, crew, headcount, person, skill, machine,
downtime, program, forecast or SWU value.

Acceptance touched at DB level (docs/discovery/DATA_TABLE.md PHASE_05 section 6): Gate (a) zero person /
machine
overlap (EXCLUDE per run and per schedule version, INV-05-05), Gate (b) WHAT_IF separate from commit
(INV-05-02/03),
Gate (c) transfer effects from a finished run (INV-05-09), Gate (d) solver honesty / cancel keeps no plan
(INV-05-06),
Gate (e) no firm commitment from unapproved data (INV-05-07, DEC-085), PLAN-01 forecast consumption
(INV-05-01),
INV-05-04, -10, -11 (schema side), -13, -14, -16, -20. The 05.3 engine adds use cases, audit and outbox on
top.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, time
from decimal import Decimal
from importlib import import_module
from typing import Any

import pytest
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.models.functions import Now

from platform_core.commercial.models import CustomerOrder
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.phase01_factories import user
from platform_core.identity.models import Permission, Role, RoleAssignment, RolePermission, User
from platform_core.jobs.models import JobDefinition
from platform_core.maintenance.models import Downtime, Machine
from platform_core.planning.common import UNVERIFIED_CONSTRAINTS
from platform_core.planning.models import (
    CapacityScenario,
    Commitment,
    CommittedAllocation,
    FastTrackRequest,
    ForecastConsumption,
    ForecastLine,
    OperationInstance,
    PlanningEstimate,
    ProgramVersion,
    ResourceAllocation,
    ResourceTransfer,
    ScenarioRun,
    ScheduleVersion,
)
from platform_core.resources.models import (
    CalendarBreak,
    CalendarRevision,
    CalendarRotationDay,
    CalendarShift,
)
from platform_core.workforce.models import PlannedAbsence, ShiftAssignment, SkillValidity

from . import openapi_contract as oc

pytestmark = pytest.mark.django_db
GUARDS = import_module("platform_core.migrations.0047_phase05_db_guards")
SEED = import_module("platform_core.migrations.0048_phase05_seed_catalogue")
V50 = import_module("platform_core.migrations.0049_dec084_matrix_v50")
INTEG05 = import_module("platform_core.migrations.0050_phase05_integration")
PHASE05_TABLES = list(GUARDS.PHASE05_TABLES)
ALL05 = PHASE05_TABLES + list(INTEG05.TABLES)  # 05.6 adds the planning input staging + repair-need queue


def _sid(ln: Any) -> uuid.UUID:
    """The serial of a CONFIRMED synthetic order line (always assigned by the confirm harness)."""
    assert ln.serial_id is not None
    return uuid.UUID(str(ln.serial_id))


@contextmanager
def refused(rule: str) -> Iterator[None]:
    """The statement (or the deferred check at the end of the block) is refused naming ``rule``."""
    with pytest.raises(IntegrityError) as exc, transaction.atomic():
        yield
        with connection.cursor() as cur:
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert rule in str(exc.value), str(exc.value)


def _rows(sql: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return list(cur.fetchall())


def _people(n: int = 3) -> list[User]:
    return [user() for _ in range(n)]


# ======================================================================================== structure
def test_phase05_tables_exist_with_owning_module_prefix() -> None:
    tables = {r[0] for r in _rows("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}
    assert set(PHASE05_TABLES) <= tables
    assert all(t.startswith(("planning_", "resource_", "workforce_", "maintenance_")) for t in PHASE05_TABLES)
    assert len(PHASE05_TABLES) == len(set(PHASE05_TABLES)) == 33
    assert set(SEED.DATA_TABLES) == set(PHASE05_TABLES)  # the 0048 rollback refusal checks every table


def test_phase05_constraint_index_and_trigger_names_follow_convention() -> None:
    prefix = {"c": "ck_", "f": "fk_", "u": "uq_", "x": "ex_", "t": "trg_"}
    bad = [
        (t, n)
        for n, t, k in _rows(
            "SELECT c.conname, t.relname, c.contype FROM pg_constraint c "
            "JOIN pg_class t ON t.oid = c.conrelid WHERE t.relname = ANY(%s)",
            [ALL05],
        )
        if not (str(n).endswith("_pkey") if k == "p" else str(n).startswith(prefix.get(str(k), "?")))
    ]
    bad += [
        (t, n)
        for n, t in _rows(
            "SELECT ic.relname, t.relname FROM pg_index i JOIN pg_class ic ON ic.oid = i.indexrelid "
            "JOIN pg_class t ON t.oid = i.indrelid WHERE t.relname = ANY(%s) "
            "AND NOT EXISTS (SELECT 1 FROM pg_constraint c WHERE c.conindid = i.indexrelid)",
            [ALL05],
        )
        if not str(n).startswith(("ix_", "uq_"))
    ]
    bad += [
        (t, n)
        for n, t in _rows(
            "SELECT g.tgname, c.relname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
            "WHERE NOT g.tgisinternal AND c.relname = ANY(%s)",
            [ALL05],
        )
        if not str(n).startswith("trg_")
    ]
    assert bad == []


def test_phase05_every_fk_is_indexed_minutes_numeric_and_stamps_utc() -> None:
    unindexed = _rows(
        "SELECT t.relname, c.conname FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE c.contype = 'f' AND t.relname = ANY(%s) AND NOT EXISTS ("
        "  SELECT 1 FROM pg_index i WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1])",
        [ALL05],
    )
    assert unindexed == []
    fks = _rows(
        "SELECT t.relname, c.conname, c.confdeltype FROM pg_constraint c "
        "JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE c.contype = 'f' AND t.relname = ANY(%s)",
        [ALL05],
    )
    assert fks and {r[2] for r in fks} == {"a"}  # NO ACTION at DB level (Django PROTECT): never a cascade
    types = _rows(
        "SELECT table_name, column_name, data_type, numeric_precision, numeric_scale "
        "FROM information_schema.columns WHERE table_name = ANY(%s) AND column_name ~ '(_min$|_min_per_)'",
        [ALL05],
    )
    assert types and {(r[2], r[3], r[4]) for r in types} == {("numeric", 14, 4)}
    qty = _rows(
        "SELECT DISTINCT data_type, numeric_precision, numeric_scale FROM information_schema.columns "
        "WHERE table_name = ANY(%s) AND column_name IN ('quantity', 'consumed_qty')",
        [ALL05],
    )
    assert qty == [("numeric", 18, 6)]
    stamps = _rows(
        "SELECT DISTINCT data_type FROM information_schema.columns WHERE table_name = ANY(%s) "
        "AND (column_name LIKE '%%\\_at' OR column_name IN ('horizon_from', 'horizon_to'))",
        [ALL05],
    )
    assert stamps == [("timestamp with time zone",)]
    codes = _rows(
        "SELECT DISTINCT data_type FROM information_schema.columns WHERE table_name = ANY(%s) "
        "AND column_name IN ('code', 'shift_code', 'crew_code', 'uom_code')",
        [ALL05],
    )
    assert codes == [("character varying",)]  # codes are text, never numbers


def test_inv_05_14_no_swu_cost_price_salary_or_hr_column() -> None:
    cols = _rows(
        "SELECT table_name, column_name FROM information_schema.columns WHERE table_name = ANY(%s)",
        [ALL05],
    )
    money = [
        c
        for c in cols
        if re.search(r"(^|_)(cost|price|salary|wage|rial|toman|amount|tariff|swu)(_|$)", str(c[1]))
    ]
    assert money == []
    hr = [
        c
        for c in cols
        if c[0].startswith("workforce_")
        and re.search(
            r"(phone|mobile|email|address|national|birth|contract|performance|rating|gender)", str(c[1])
        )
    ]
    assert hr == []
    # S3 minimisation: a planned absence stores kind and interval only - no reason / note text
    absence = {c[1] for c in cols if c[0] == "workforce_planned_absence"}
    assert not {"reason", "note", "reason_text", "comment"} & absence
    member = {c[1] for c in cols if c[0] == "workforce_member"}
    assert member == {
        "id", "display_label", "user_id", "home_line_id", "crew_code", "status",
        "created_at", "updated_at", "created_by_id", "updated_by_id", "row_version",
    }  # fmt: skip


def test_exclusion_constraints_use_half_open_ranges() -> None:
    rows = dict(
        _rows(
            "SELECT c.conname, pg_get_constraintdef(c.oid) FROM pg_constraint c "
            "JOIN pg_class t ON t.oid = c.conrelid WHERE c.contype = 'x' AND t.relname = ANY(%s)",
            [ALL05],
        )
    )
    assert set(rows) == {n for n, _t, _b in GUARDS.EXCLUSIONS}
    for name, definition in rows.items():
        assert "'[)'" in definition and "gist" in definition, name
    assert _rows("SELECT 1 FROM pg_extension WHERE extname = 'btree_gist'")


def test_every_history_table_refuses_delete_and_ledgers_are_append_only() -> None:
    trig = {
        (str(c), str(n))
        for n, c in _rows(
            "SELECT g.tgname, c.relname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
            "WHERE NOT g.tgisinternal AND c.relname = ANY(%s)",
            [ALL05],
        )
    }
    for t in GUARDS.NO_DELETE:
        assert (t, f"trg_{t}_no_delete") in trig, t
    for t in GUARDS.APPEND_ONLY:
        assert (t, f"trg_{t}_append_only") in trig, t
    for t in GUARDS.TOUCH + GUARDS.BUMP:
        assert (t, f"trg_{t}_touch") in trig, t


def test_0050_integration_tables_are_append_only_or_lifecycle_guarded() -> None:
    trig = {
        str(n)
        for (n,) in _rows(
            "SELECT g.tgname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
            "WHERE NOT g.tgisinternal AND c.relname = ANY(%s)",
            [list(INTEG05.TABLES)],
        )
    }
    assert trig == {
        "trg_planning_input_signal_append_only",
        "trg_planning_repair_need_touch",
        "trg_planning_repair_need_no_delete",
        "trg_planning_repair_need_a_terminal",
        "trg_planning_repair_need_b_immutable",
        "trg_planning_repair_need_c_lifecycle",
    }
    for table in INTEG05.TABLES:
        assert _rows(f"SELECT count(*) FROM {table}") == [(0,)], table  # noqa: S608 - fixed table names


def test_seed_is_the_solver_job_type_only_and_no_factory_number() -> None:
    job = JobDefinition.objects.get(job_type=SEED.JOB_TYPE)
    assert (job.cancellable, job.protected, job.decision_id) == (True, False, "DEC-088")
    # nothing else is seeded: every PHASE_05 table starts empty (no line, calendar, shift, roster, machine,
    # ...)
    for table in PHASE05_TABLES:
        assert _rows(f"SELECT count(*) FROM {table}") == [(0,)], table  # noqa: S608 - fixed table names


# ======================================================================================== matrix v5.0
def _planned_phase05_permissions() -> dict[str, bool]:
    tags = {"planning-program", "planning-capacity", "planning-schedule", "resources", "maintenance"}
    out: dict[str, bool] = {}
    for _p, _m, op in oc.operations():
        if set(op["tags"]) & tags:
            out[op["x-aleekhan-permission"]] = bool(op.get("x-aleekhan-mfa-step-up", False))
    return out


def test_matrix_v50_permissions_equal_the_planned_operations_with_the_same_mfa_flag() -> None:
    seeded = {
        p.action: (p.mfa_step_up, p.business_approval, p.maker_checker)
        for p in Permission.objects.filter(decision_id="DEC-084")
    }
    planned = _planned_phase05_permissions()
    assert set(seeded) == set(planned) == set(V50.PERMISSIONS)
    assert {a: v[0] for a, v in seeded.items()} == planned
    assert {p.matrix_version for p in Permission.objects.filter(decision_id="DEC-084")} == {"5.0"}
    # BA + SoD exactly on the eight approvals; apply is MFA only (the approval happened on the run)
    ba = {a for a, v in seeded.items() if v[1]}
    assert ba == {a for a in seeded if a.endswith(".approve")}
    assert all(v[1] == v[2] for v in seeded.values())
    assert seeded["planning.schedule.apply"] == (True, False, False)


def test_matrix_v50_grants_are_the_section_13_cells_and_no_user_is_assigned() -> None:
    grants: dict[str, set[str]] = {}
    for action, code in RolePermission.objects.filter(permission__decision_id="DEC-084").values_list(
        "permission_id", "role__code"
    ):
        grants.setdefault(action, set()).add(code)
    assert grants == {a: set(codes) for a, codes in V50.GRANTS.items()}
    new = {r.code: r for r in Role.objects.filter(code__in=list(V50.ROLES))}
    # 0062 (matrix v6.3, DEC-011 item 5: planning publishes) moved planning_manager on to 6.3, 07.2 (DEC-112
    # (a) APPROVED, matrix v7.0) the three PHASE_05 roles to 7.0
    v63 = import_module("platform_core.migrations.0062_dec011_matrix_v63")
    # and 0064 (matrix v6.4, DEC-011 item 6: style time groups) planning_manager on to 6.4 in between
    v64 = import_module("platform_core.migrations.0064_dec011_style_time_groups")
    v70 = f7.migration("phase07_matrix_v70")
    assert {c: (r.kind, r.status, r.matrix_version, r.decision_id) for c, r in new.items()} == {
        c: ("BUSINESS", "ACTIVE", "7.0", "DEC-084") for c in V50.ROLES
    }
    assert {c: v70.PREVIOUS_VERSIONS[c] for c in V50.ROLES} == {
        c: "6.4" if c in v64.ROLES else "6.3" if c in v63.ROLES else "5.0" for c in V50.ROLES
    }
    assert not RoleAssignment.objects.filter(role__code__in=list(V50.ROLES)).exists()  # DEC-003
    versions = dict(
        Role.objects.filter(code__in=list(V50.PREVIOUS_VERSIONS)).values_list("code", "matrix_version")
    )
    # 0054 (DEC-094 = N6-1 (a) APPROVED) moved every PHASE_05 re-used role on to 6.0, 0060 (DEC-015 (a)
    # APPROVED, matrix v6.1) the owner on to 6.1
    v60 = import_module("platform_core.migrations.0054_dec094_matrix_v60")
    v61 = import_module("platform_core.migrations.0060_dec015_matrix_v61")
    v62 = import_module("platform_core.migrations.0061_dec017_matrix_v62")  # warehouse roles only: 6.2
    later = dict.fromkeys(v60.PREVIOUS_VERSIONS, "6.0") | dict.fromkeys(v61.ROLES, "6.1")
    later |= dict.fromkeys(v62.ROLES, "6.2") | dict.fromkeys(v63.ROLES, "6.3")
    later |= dict.fromkeys(v64.ROLES, "6.4")
    # what v7.0 (07.2) moves on, it takes from exactly there
    assert {c: v for c, v in v70.PREVIOUS_VERSIONS.items() if c in V50.PREVIOUS_VERSIONS} == {
        c: later.get(c, "5.0") for c in V50.PREVIOUS_VERSIONS if c in v70.PREVIOUS_VERSIONS
    }
    later |= dict.fromkeys(v70.PREVIOUS_VERSIONS, "7.0")
    assert versions == {c: later.get(c, "5.0") for c in V50.PREVIOUS_VERSIONS}
    # nobody else holds a PHASE_05 permission (employee, it_ops, security_auditor, other business roles)
    holders = set().union(*grants.values())
    assert holders == set(V50.ROLES) | set(V50.PREVIOUS_VERSIONS)
    # the owner neither applies schedules, approves estimates nor reads planned absences (section 13)
    owner = {a for a, codes in grants.items() if "owner_admin" in codes}
    assert not {"planning.schedule.apply", "planning.estimate.approve", "resource.absence.read"} & owner


def test_owner_business_approvals_are_exactly_the_policy_list() -> None:
    from platform_core.authz import policy as P

    ba_technical = set(
        RolePermission.objects.filter(role__kind="TECHNICAL", permission__business_approval=True).values_list(
            "role__code", "permission_id"
        )
    )
    assert ba_technical == {("owner_admin", a) for a in P.OWNER_BA_ACTIONS}
    phase05 = {a for a in P.OWNER_BA_ACTIONS if a.startswith(("planning.", "resource.", "maintenance."))}
    assert phase05 == {
        a for a, codes in V50.GRANTS.items() if "owner_admin" in codes and V50.PERMISSIONS[a][2]
    }
    assert len(phase05) == 7
    # the DB guard refuses any other TECHNICAL role holding a PHASE_05 approval
    tech = Role.objects.create(code="syn_tech_role5", name_fa=f"نقش فنی ساختگی {f.SYN}", kind="TECHNICAL")
    with refused("ck_role_technical_no_business_approval"):
        RolePermission.objects.create(
            role=tech, permission_id="planning.scenario.approve", grant_mode="SCOPE"
        )


# ======================================================================================== programs, forecast
def test_program_child_lies_inside_its_parent_and_code_is_text() -> None:
    (maker,) = _people(1)
    parent = f.program(maker)
    f.program(
        maker,
        kind="MONTH",
        parent_program=parent,
        period_start=date(2030, 2, 1),
        period_end=date(2030, 2, 28),
    )
    with refused("ck_planning_program_inside_parent"):
        f.program(
            maker,
            kind="MONTH",
            parent_program=parent,
            period_start=date(2030, 6, 1),
            period_end=date(2030, 7, 31),
        )
    with refused("ck_planning_program_code"):
        f.program(maker, code="1300-1")
    with refused("ck_planning_program_period"):
        f.program(maker, period_start=date(2030, 2, 1), period_end=date(2030, 1, 1))


def test_program_version_maker_checker_one_approved_and_frozen_after_draft() -> None:
    maker, approver, other = _people(3)
    prog = f.program(maker)
    v1 = f.program_version(prog, maker)
    with refused("ck_planning_program_version_decided_by_other"):
        f.decide_version(v1, maker, maker)
    v1 = f.decide_version(v1, maker, approver)
    v2 = f.program_version(prog, maker, version_no=2, based_on_version=v1, change_reason="synthetic change")
    ProgramVersion.objects.filter(pk=v2.pk).update(status="SUBMITTED", submitted_by=maker, submitted_at=Now())
    with refused("uq_planning_program_version_one_approved"):
        ProgramVersion.objects.filter(pk=v2.pk).update(status="APPROVED", decided_by=other, decided_at=Now())
    with refused("ck_planning_program_version_frozen"):
        ProgramVersion.objects.filter(pk=v1.pk).update(change_reason="edited after approval")
    with refused("ck_planning_program_version_lifecycle"):
        ProgramVersion.objects.filter(pk=v1.pk).update(status="DRAFT")
    other_prog = f.program(maker)
    with refused("ck_planning_program_version_base_same_program"):
        f.program_version(other_prog, maker, based_on_version=v1)


def test_forecast_line_period_unit_style_and_draft_only() -> None:
    maker, approver = _people(2)
    _t, _c, prod, sty, _r = f2.styled()
    _t2, _c2, _p2, foreign_style, _r2 = f2.styled()
    v = f.program_version(f.program(maker), maker)
    fl = f.forecast_line(v, prod, style=sty)
    with refused("ck_planning_forecast_line_inside_program"):
        f.forecast_line(v, prod, period_start=date(2030, 6, 1), period_end=date(2030, 7, 31))
    with refused("ck_planning_forecast_line_uom"):
        f.forecast_line(v, prod, uom_id="PAIR")  # DEC-058: a PIECE product is never forecast in pairs
    with refused("ck_planning_forecast_line_style_of_product"):
        f.forecast_line(v, prod, style=foreign_style)
    with refused("ck_planning_forecast_line_quantity_pos"):
        f.forecast_line(v, prod, qty="0")
    f.decide_version(v, maker, approver)
    with refused("ck_planning_forecast_line_draft_only"):
        ForecastLine.objects.filter(pk=fl.pk).update(quantity=Decimal(5))


def test_plan01_consumption_once_per_line_never_beyond_forecast_and_append_only() -> None:
    """INV-05-01 / QA 30 shape: a forecast of 15 consumed by orders of 10 + 10 -> the second is refused at DB
    level
    (the engine consumes min(order, remaining) - here the DB refuses any overrun)."""
    maker, approver = _people(2)
    lines, sty = f.confirmed_lines(3)
    prod = sty.product
    v = f.program_version(f.program(maker), maker)
    fl = f.forecast_line(v, prod, qty="15")

    def consume(ln: Any, qty: str, **over: Any) -> ForecastConsumption:
        data: dict[str, Any] = {
            "program_version": v,
            "forecast_line": fl,
            "order_line": ln,
            "serial_id": ln.serial_id,
            "consumed_qty": Decimal(qty),
            "uom_id": ln.uom_id,
            "rule_version": "syn-rule-1",
            "preview_hash": f.sha("preview"),
            "created_by": maker,
        }
        data.update(over)
        return ForecastConsumption.objects.create(**data)

    with refused("ck_planning_forecast_consumption_version_approved"):
        consume(lines[0], "10")
    f.decide_version(v, maker, approver)
    c1 = consume(lines[0], "10")
    with refused("uq_planning_forecast_consumption_once"):
        consume(lines[0], "1")
    with refused("ck_planning_forecast_consumption_within_forecast"):
        consume(lines[1], "10")
    consume(lines[1], "5")  # exactly the remainder
    with refused("ck_planning_forecast_consumption_same_unit"):
        consume(lines[2], "1", uom_id="PAIR")
    with refused("append-only"):
        ForecastConsumption.objects.filter(pk=c1.pk).update(consumed_qty=Decimal(1))
    with refused("append-only"):
        ForecastConsumption.objects.filter(pk=c1.pk).delete()


def test_consumption_matches_product_and_named_customer() -> None:
    maker, approver = _people(2)
    lines, sty = f.confirmed_lines(1)
    _t, _c, other_prod, _s, _r = f2.styled()
    v = f.program_version(f.program(maker), maker)
    fl_other = f.forecast_line(v, other_prod)
    fl_cust = f.forecast_line(v, sty.product, customer=f2.customer())
    f.decide_version(v, maker, approver)
    for fl in (fl_other, fl_cust):
        with refused("ck_planning_forecast_consumption_match"):
            ForecastConsumption.objects.create(
                program_version=v, forecast_line=fl, order_line=lines[0], consumed_qty=Decimal(1),
                uom_id=lines[0].uom_id, rule_version="syn-rule-1", preview_hash=f.sha("p"), created_by=maker,
            )  # fmt: skip


# ======================================================================================== calendars
def test_calendar_revision_maker_checker_content_and_one_approved_per_date() -> None:
    maker, approver = _people(2)
    cal = f.calendar()
    rev = f.calendar_revision(cal, maker)
    with refused("ck_resource_calendar_revision_has_content"):
        CalendarRevision.objects.filter(pk=rev.pk).update(
            status="SUBMITTED", submitted_by=maker, submitted_at=Now()
        )
    s = f.shift(rev)
    from platform_core.resources.models import CalendarWeekDay

    CalendarWeekDay.objects.create(calendar_revision=rev, iso_weekday=1, shift=s)
    with refused("ck_resource_calendar_revision_decided_by_other"):
        f4.decide(CalendarRevision, rev, maker, maker)
    rev = f4.decide(CalendarRevision, rev, maker, approver)
    # content frozen after DRAFT
    with refused("ck_resource_calendar_shift_draft_only"):
        CalendarShift.objects.filter(pk=s.pk).update(title_fa="ویرایش ساختگی")
    with refused("ck_resource_calendar_revision_frozen"):
        CalendarRevision.objects.filter(pk=rev.pk).update(valid_from=date(2030, 1, 2))
    # a second revision overlapping the first cannot be APPROVED as well
    rev2 = f.calendar_revision(
        cal, maker, revision_no=2, change_reason="synthetic change", valid_from=date(2030, 3, 1)
    )
    CalendarWeekDay.objects.create(calendar_revision=rev2, iso_weekday=2, shift=f.shift(rev2))
    with refused("ex_resource_calendar_revision_approved"):
        f4.decide(CalendarRevision, rev2, maker, approver)
    with refused("ck_resource_calendar_revision_time_zone"):
        f.calendar_revision(f.calendar(), maker, time_zone="UTC")


def test_shift_and_break_windows_including_midnight() -> None:
    (maker,) = _people(1)
    rev = f.calendar_revision(f.calendar(), maker)
    with refused("ck_resource_calendar_shift_window"):
        f.shift(rev, "BAD", time(3, 0), time(2, 0), crosses_midnight=False)
    night = f.shift(rev, "N", time(22, 0), time(2, 0))
    assert night.crosses_midnight
    CalendarBreak.objects.create(
        calendar_revision=rev, shift=night, start_local=time(23, 30), end_local=time(0, 15)
    )
    with refused("ck_resource_calendar_break_inside_shift"):
        CalendarBreak.objects.create(
            calendar_revision=rev, shift=night, start_local=time(1, 30), end_local=time(2, 30)
        )
    day = f.shift(rev, "D", time(1, 0), time(2, 0))
    with refused("ck_resource_calendar_break_inside_shift"):
        CalendarBreak.objects.create(
            calendar_revision=rev, shift=day, start_local=time(0, 30), end_local=time(1, 15)
        )
    other_rev = f.calendar_revision(f.calendar(), maker)
    with refused("ck_resource_calendar_break_shift_same_revision"):
        CalendarBreak.objects.create(
            calendar_revision=other_rev, shift=day, start_local=time(1, 10), end_local=time(1, 20)
        )


def test_rotation_days_lie_inside_the_cycle() -> None:
    (maker,) = _people(1)
    rev = f.calendar_revision(f.calendar(), maker, rotation_cycle_days=2)
    s = f.shift(rev)
    CalendarRotationDay.objects.create(calendar_revision=rev, crew_code="A", cycle_day=1, shift=s)
    CalendarRotationDay.objects.create(calendar_revision=rev, crew_code="A", cycle_day=2, shift=None)  # off
    with refused("ck_resource_calendar_rotation_day_in_cycle"):
        CalendarRotationDay.objects.create(calendar_revision=rev, crew_code="A", cycle_day=3, shift=s)
    with refused("ck_resource_calendar_rotation_day_in_cycle"):
        CalendarRevision.objects.filter(pk=rev.pk).update(rotation_cycle_days=1)


# ======================================================================================== roster (DEC-086)
def test_skill_validity_class_kind_maker_checker_and_no_overlap() -> None:
    proposer, approver = _people(2)
    m = f.member()
    skill = f.resource_class("SKILL")
    with refused("ck_workforce_skill_validity_class_kind"):
        SkillValidity.objects.create(
            member=m, resource_class=f.resource_class("MACHINE_CLASS"), skill_status="TRAINED",
            valid_from=date(2030, 1, 1), proposed_by=proposer,
        )  # fmt: skip
    sv = SkillValidity.objects.create(
        member=m,
        resource_class=skill,
        skill_status="TRAINED",
        valid_from=date(2030, 1, 1),
        proposed_by=proposer,
    )
    with refused("ck_workforce_skill_validity_decided_by_other"):
        SkillValidity.objects.filter(pk=sv.pk).update(
            status="APPROVED", decided_by=proposer, decided_at=Now()
        )
    SkillValidity.objects.filter(pk=sv.pk).update(status="APPROVED", decided_by=approver, decided_at=Now())
    sv2 = SkillValidity.objects.create(
        member=m,
        resource_class=skill,
        skill_status="LEARNER",
        valid_from=date(2030, 6, 1),
        proposed_by=proposer,
    )
    with refused("ex_workforce_skill_validity_approved"):
        SkillValidity.objects.filter(pk=sv2.pk).update(
            status="APPROVED", decided_by=approver, decided_at=Now()
        )
    with refused("ck_workforce_skill_validity_frozen"):
        SkillValidity.objects.filter(pk=sv.pk).update(valid_to=date(2030, 2, 1))


def test_absences_and_shift_assignments_never_overlap_for_one_member() -> None:
    m = f.member()
    PlannedAbsence.objects.create(member=m, start_at=f.at(0), end_at=f.at(8), kind="TRAINING")
    PlannedAbsence.objects.create(member=m, start_at=f.at(8), end_at=f.at(16), kind="OTHER")  # [) adjacent
    with refused("ex_workforce_planned_absence_recorded"):
        PlannedAbsence.objects.create(member=m, start_at=f.at(4), end_at=f.at(5), kind="PLANNED_LEAVE")
    cal, ln1, ln2 = f.calendar(), f.line(), f.line()
    a = ShiftAssignment.objects.create(member=m, line=ln1, calendar=cal, valid_from=date(2030, 1, 1))
    with refused("ex_workforce_shift_assignment_active"):
        ShiftAssignment.objects.create(member=m, line=ln2, calendar=cal, valid_from=date(2030, 3, 1))
    ShiftAssignment.objects.filter(pk=a.pk).update(status="ENDED", valid_to=date(2030, 3, 1))
    ShiftAssignment.objects.create(member=m, line=ln2, calendar=cal, valid_from=date(2030, 3, 1))


# ======================================================================================== machines (DEC-087)
def test_machine_class_kind_slots_maker_checker_and_downtime_intervals() -> None:
    maint, pm = _people(2)
    with refused("ck_maintenance_machine_class_kind"):
        f.machine(maint, resource_class=f.resource_class("SKILL"))
    m = f.machine(maint)
    Machine.objects.filter(pk=m.pk).update(slots_proposed=2, slots_proposed_by=maint)
    with refused("ck_maintenance_machine_slots_approved_by_other"):
        Machine.objects.filter(pk=m.pk).update(
            slots_approved=2, slots_approved_by=maint, slots_approved_at=Now()
        )
    Machine.objects.filter(pk=m.pk).update(slots_approved=2, slots_approved_by=pm, slots_approved_at=Now())
    with refused("ck_maintenance_downtime_estimate_after_start"):
        Downtime.objects.create(
            machine=m, kind="BREAKDOWN", reason_text="خرابی ساختگی", start_at=f.at(2),
            estimated_recovery_at=f.at(1), recorded_by=maint,
        )  # fmt: skip
    d = Downtime.objects.create(
        machine=m, kind="BREAKDOWN", reason_text="خرابی ساختگی", start_at=f.at(2), recorded_by=maint
    )
    with refused("ck_maintenance_downtime_released_pair"):
        Downtime.objects.filter(pk=d.pk).update(status="RELEASED")
    Downtime.objects.filter(pk=d.pk).update(status="RELEASED", actual_recovery_at=f.at(3), released_by=maint)
    with refused("terminal_immutable"):
        Downtime.objects.filter(pk=d.pk).update(reason_text="ویرایش ساختگی")


# ======================================================================================== scenarios, runs
def test_scenario_kind_is_immutable_and_repair_needs_the_committed_base() -> None:
    (creator,) = _people(1)
    sc = f.scenario(creator)
    with refused("immutable_column"):
        CapacityScenario.objects.filter(pk=sc.pk).update(kind="COMMIT_CANDIDATE")
    with refused("ck_planning_capacity_scenario_repair"):
        f.scenario(creator, "REPAIR")
    with refused("ck_planning_capacity_scenario_interval"):
        f.scenario(creator, horizon_from=f.at(5), horizon_to=f.at(5))


def test_estimates_exist_only_in_what_if_unverified_scenarios() -> None:
    creator, maker = _people(2)
    _t, _c, _p, _s, sr = f2.styled()
    op = f.opc_operation(sr, maker)

    def est(sc: CapacityScenario) -> PlanningEstimate:
        return PlanningEstimate.objects.create(
            scenario=sc, opc_operation=op, style_revision=sr, person_min_per_unit=Decimal("1.5"),
            confidence="LOW", basis_text="برآورد ساختگی", proposed_by=creator,
        )  # fmt: skip

    est(f.scenario(creator, "WHAT_IF_UNVERIFIED"))
    for kind in ("WHAT_IF", "COMMIT_CANDIDATE"):
        with refused("ck_planning_estimate_unverified_scenario"):
            est(f.scenario(creator, kind))


def test_inv_05_16_one_active_run_per_scenario_and_kind_copied() -> None:
    (creator,) = _people(1)
    sc = f.scenario(creator)
    r1 = f.run(sc, creator)
    with refused("uq_planning_scenario_run_one_active"):
        f.run(sc, creator)
    with refused("ck_planning_scenario_run_kind_copied"):
        f.run(f.scenario(creator), creator, scenario_kind="COMMIT_CANDIDATE")
    f.finish(r1)
    f.run(sc, creator)  # a finished run frees the scenario
    with refused("ck_planning_capacity_scenario_archive_idle"):
        CapacityScenario.objects.filter(pk=sc.pk).update(status="ARCHIVED")
    with refused("immutable_column"):
        ScenarioRun.objects.filter(pk=r1.pk).update(input_hash=f.sha("other"))


def test_tc14_solver_honesty_time_limit_never_optimal_and_gap_stored() -> None:
    (creator,) = _people(1)
    r = f.start(f.run(f.scenario(creator), creator))
    with refused("ck_planning_scenario_run_optimal_completed"):
        f.finish(r, "OPTIMAL", "TIME_LIMIT")
    with refused("ck_planning_scenario_run_time_limit_gap"):
        f.finish(r, "FEASIBLE", "TIME_LIMIT")
    with refused("ck_planning_scenario_run_succeeded_result"):
        ScenarioRun.objects.filter(pk=r.pk).update(state="SUCCEEDED")
    r = f.finish(r, "FEASIBLE", "TIME_LIMIT", relative_gap=Decimal("0.05"))
    with refused("ck_planning_scenario_run_frozen"):
        ScenarioRun.objects.filter(pk=r.pk).update(relative_gap=Decimal(0))


def test_gate_d_cancelled_or_failed_run_keeps_no_allocation() -> None:
    creator = user()
    m = f.member()
    lines, _sty = f.confirmed_lines(1)
    ln = lines[0]
    op = f.opc_operation(ln.style_revision, creator)
    r = f.start(f.run(f.scenario(creator), creator))
    a = ResourceAllocation.objects.create(
        run=r, order_line=ln, serial_id=_sid(ln), opc_operation=op, resource_kind="PERSON",
        resource_id=m.pk, start_at=f.at(0), end_at=f.at(1), time_source="PUBLISHED_STANDARD",
    )  # fmt: skip
    ScenarioRun.objects.filter(pk=r.pk).update(
        state="CANCEL_REQUESTED", cancel_requested_at=Now(), cancel_reason="لغو ساختگی"
    )
    with refused("ck_planning_scenario_run_no_partial_plan"):
        ScenarioRun.objects.filter(pk=r.pk).update(
            state="CANCELLED", stop_reason="CANCELLED", finished_at=Now()
        )
    with refused("append-only"):
        ResourceAllocation.objects.filter(pk=a.pk).update(slot_no=1)
    ResourceAllocation.objects.filter(pk=a.pk).delete()  # the partial plan is discarded first
    ScenarioRun.objects.filter(pk=r.pk).update(state="CANCELLED", stop_reason="CANCELLED", finished_at=Now())
    with refused("ck_planning_resource_allocation_running"):
        ResourceAllocation.objects.create(
            run=r, order_line=ln, serial_id=_sid(ln), opc_operation=op, resource_kind="PERSON",
            resource_id=m.pk, start_at=f.at(0), end_at=f.at(1), time_source="PUBLISHED_STANDARD",
        )  # fmt: skip


def _approve_slots(mach: Machine, slots: int, proposer: User) -> None:
    """A second person approves ``slots`` parallel slots proposed by ``proposer`` (C-179, approver !=
    proposer)."""
    Machine.objects.filter(pk=mach.pk).update(
        slots_proposed=slots, slots_proposed_by=proposer, slots_approved=slots, slots_approved_by=user(),
        slots_approved_at=Now(),
    )  # fmt: skip


def test_gate_a_no_resource_slot_overlap_within_a_run_and_estimates_only_unverified() -> None:
    creator = user()
    m = f.member()
    mach = f.machine(creator)
    lines, _sty = f.confirmed_lines(1)
    ln = lines[0]
    op = f.opc_operation(ln.style_revision, creator)

    def alloc(
        r: ScenarioRun, kind: str, rid: uuid.UUID, start: float, end: float, **over: Any
    ) -> ResourceAllocation:
        data: dict[str, Any] = {
            "run": r, "order_line": ln, "serial_id": ln.serial_id, "opc_operation": op, "resource_kind": kind,
            "resource_id": rid, "start_at": f.at(start), "end_at": f.at(end),
            "time_source": "PUBLISHED_STANDARD",
        }  # fmt: skip
        data.update(over)
        return ResourceAllocation.objects.create(**data)

    r = f.start(f.run(f.scenario(creator), creator))
    alloc(r, "PERSON", m.pk, 0, 2)
    alloc(r, "PERSON", m.pk, 2, 3)  # [) adjacent intervals do not overlap
    with refused("ex_planning_resource_allocation_overlap"):
        alloc(r, "PERSON", m.pk, 1, 4)
    alloc(r, "MACHINE", mach.pk, 0, 2, slot_no=1)
    # C-179 / REV-0521: no approved slots = capacity 1, slot 2 is refused
    with refused("ck_planning_resource_allocation_machine_slot_approved"):
        alloc(r, "MACHINE", mach.pk, 0, 2, slot_no=2)
    _approve_slots(mach, 2, creator)
    alloc(r, "MACHINE", mach.pk, 0, 2, slot_no=2)  # another approved parallel slot
    with refused("ex_planning_resource_allocation_overlap"):
        alloc(r, "MACHINE", mach.pk, 1, 2, slot_no=2)
    with refused("ck_planning_resource_allocation_machine_slot_approved"):
        alloc(r, "MACHINE", mach.pk, 3, 4, slot_no=3)
    with refused("ck_planning_resource_allocation_slot_machine_only"):
        alloc(r, "PERSON", m.pk, 5, 6, slot_no=2)
    for kind in ("TOOL", "RACK"):  # a tool copy / rack place is one unit (INV-05-05)
        with refused("ck_planning_resource_allocation_slot_machine_only"):
            alloc(r, kind, uuid.uuid4(), 5, 6, slot_no=2)
    with refused("ck_planning_resource_allocation_resource_exists"):
        alloc(r, "PERSON", uuid.uuid4(), 5, 6)
    # another run may use the same person at the same time (runs are alternatives)
    r2 = f.start(f.run(f.scenario(creator), creator))
    alloc(r2, "PERSON", m.pk, 0, 2)
    with refused("ck_planning_resource_allocation_estimate_unverified"):
        alloc(r2, "PERSON", m.pk, 5, 6, time_source="PLANNING_ESTIMATE")
    r3 = f.start(f.run(f.scenario(creator, "WHAT_IF_UNVERIFIED"), creator))
    alloc(r3, "PERSON", m.pk, 5, 6, time_source="PLANNING_ESTIMATE")


def test_run_approval_is_never_by_the_scenario_creator_and_what_if_is_never_applied() -> None:
    creator, approver = _people(2)
    r = f.finish(f.run(f.scenario(creator), creator))
    with refused("ck_planning_scenario_run_decided_by_other"):
        f.approve_run(r, creator)
    r = f.approve_run(r, approver)
    with refused("ck_planning_scenario_run_firm_eligible"):
        f.finish(
            f.run(f.scenario(creator, "COMMIT_CANDIDATE"), creator), firm_commit_eligible=True
        )  # TECHNICAL_DEFAULT
    unknown = f.finish(f.run(f.scenario(creator), creator), "UNKNOWN", "TIME_LIMIT")
    with refused("ck_planning_scenario_run_approved_result"):
        f.approve_run(unknown, approver)


# ======================================================================================== schedule (DEC-085)
def test_gate_b_schedule_version_only_from_an_approved_committable_run_with_approved_calendars() -> None:
    creator, approver, committer = _people(3)
    cal_ok = f.approved_calendar_revision(creator, approver)
    # WHAT_IF output never becomes a schedule (INV-05-03)
    what_if = f.approve_run(
        f.finish(f.run(f.scenario(creator), creator, calendar_revision_ids=[str(cal_ok.pk)])), approver
    )
    with refused("ck_planning_schedule_version_committable_run"):
        f.schedule_version(what_if, committer)
    # not approved
    cand = f.finish(
        f.run(f.scenario(creator, "COMMIT_CANDIDATE"), creator, calendar_revision_ids=[str(cal_ok.pk)])
    )
    with refused("ck_planning_schedule_version_from_approved_run"):
        f.schedule_version(cand, committer, approved_by_id=approver.pk)
    # DEC-013: a draft calendar revision blocks the apply
    draft_cal = f.calendar_revision(f.calendar(), creator)
    cand2 = f.approve_run(
        f.finish(
            f.run(f.scenario(creator, "COMMIT_CANDIDATE"), creator, calendar_revision_ids=[str(draft_cal.pk)])
        ),
        approver,
    )
    with refused("ck_planning_schedule_version_calendars_approved"):
        f.schedule_version(cand2, committer)
    # the copied hash / status must be the run's
    ok = f.approved_committable_run(creator, approver, cal_ok)
    with refused("ck_planning_schedule_version_from_approved_run"):
        f.schedule_version(ok, committer, input_hash=f.sha("tampered"))
    v1 = f.schedule_version(ok, committer)
    ScenarioRun.objects.filter(pk=ok.pk).update(applied_schedule_version=v1)
    # a run applies only the version made from it (trigger, fires first); the CHECK
    # ck_planning_scenario_run_applied_committable (WHAT_IF never applied) stays as a second line of defence
    with refused("ck_planning_scenario_run_applied_own_version"):
        ScenarioRun.objects.filter(pk=what_if.pk).update(applied_schedule_version=v1)
    assert _rows(
        "SELECT 1 FROM pg_constraint WHERE conname = 'ck_planning_scenario_run_applied_committable'", []
    ) == [(1,)]
    # INV-05-04: one COMMITTED version; the previous is superseded (sealed) first
    ok2 = f.approved_committable_run(creator, approver, cal_ok)
    with refused("uq_planning_schedule_version_one_committed"):
        f.schedule_version(ok2, committer)
    with refused("ck_planning_schedule_version_superseded"):
        ScheduleVersion.objects.filter(pk=v1.pk).update(status="SUPERSEDED", superseded_at=Now())
    ScheduleVersion.objects.filter(pk=v1.pk).update(sealed=True)
    ScheduleVersion.objects.filter(pk=v1.pk).update(status="SUPERSEDED", superseded_at=Now())
    f.schedule_version(ok2, committer)
    with refused("terminal_immutable"):
        ScheduleVersion.objects.filter(pk=v1.pk).update(status="COMMITTED", superseded_at=None)


def _committed_setup() -> dict[str, Any]:
    creator, approver, committer = _people(3)
    cal = f.approved_calendar_revision(creator, approver)
    lines, _sty = f.confirmed_lines(2)
    op = f.opc_operation(lines[0].style_revision, creator)
    return {
        "creator": creator,
        "approver": approver,
        "committer": committer,
        "cal": cal,
        "lines": lines,
        "op": op,
    }


def _instance(v: ScheduleVersion, ln: Any, op: Any, **over: Any) -> OperationInstance:
    data: dict[str, Any] = {
        "schedule_version": v, "order_line": ln, "serial_id": ln.serial_id, "opc_operation": op,
        "quantity": Decimal(ln.quantity), "uom_id": ln.uom_id, "start_at": f.at(0), "end_at": f.at(2),
    }  # fmt: skip
    data.update(over)
    return OperationInstance.objects.create(**data)


def test_gate_a_committed_version_has_no_overlap_and_rows_only_while_unsealed() -> None:
    s = _committed_setup()
    v = f.schedule_version(f.approved_committable_run(s["creator"], s["approver"], s["cal"]), s["committer"])
    m, mach = f.member(), f.machine(s["creator"])
    i1 = _instance(v, s["lines"][0], s["op"])
    i2 = _instance(v, s["lines"][1], s["op"])

    def ca(
        inst: OperationInstance, kind: str, rid: uuid.UUID, start: float, end: float, slot_no: int = 1
    ) -> CommittedAllocation:
        return CommittedAllocation.objects.create(
            schedule_version=v, operation_instance=inst, resource_kind=kind, resource_id=rid,
            start_at=f.at(start), end_at=f.at(end), slot_no=slot_no,
        )  # fmt: skip

    ca(i1, "PERSON", m.pk, 0, 2)
    ca(i1, "MACHINE", mach.pk, 0, 2)
    with refused("ex_planning_committed_allocation_overlap"):
        ca(i2, "PERSON", m.pk, 1, 3)  # PLAN-02: one person, two serials, same time
    with refused("ex_planning_committed_allocation_overlap"):
        ca(i2, "MACHINE", mach.pk, 1, 3)
    ca(i2, "PERSON", m.pk, 2, 3)
    # C-179 / REV-0521: slot 2 only after a second person approved 2 slots; never slot 3
    with refused("ck_planning_committed_allocation_machine_slot_approved"):
        ca(i2, "MACHINE", mach.pk, 1, 3, slot_no=2)
    with refused("ck_maintenance_machine_slots_approved_by_other"):
        Machine.objects.filter(pk=mach.pk).update(
            slots_proposed=2, slots_proposed_by=s["creator"], slots_approved=2,
            slots_approved_by=s["creator"], slots_approved_at=Now(),
        )  # fmt: skip
    _approve_slots(mach, 2, s["creator"])
    ca(i2, "MACHINE", mach.pk, 1, 3, slot_no=2)
    with refused("ex_planning_committed_allocation_overlap"):
        ca(i1, "MACHINE", mach.pk, 2, 4, slot_no=2)
    with refused("ck_planning_committed_allocation_machine_slot_approved"):
        ca(i2, "MACHINE", mach.pk, 4, 5, slot_no=3)
    with refused("ck_planning_committed_allocation_slot_machine_only"):
        ca(i2, "TOOL", uuid.uuid4(), 4, 5, slot_no=2)
    # the approved slots never drop below a slot the committed schedule uses in the future
    with refused("ck_maintenance_machine_slots_cover_schedule"):
        Machine.objects.filter(pk=mach.pk).update(slots_approved=1)
    with refused("ck_maintenance_machine_slots_cover_schedule"):
        Machine.objects.filter(pk=mach.pk).update(
            slots_proposed=None, slots_proposed_by=None, slots_approved=None, slots_approved_by=None,
            slots_approved_at=None,
        )  # fmt: skip
    # MACHINE_IN_COMMITTED_SCHEDULE: a machine used in the future by the COMMITTED version is not retired
    with refused("ck_maintenance_machine_retire_unused"):
        Machine.objects.filter(pk=mach.pk).update(status="RETIRED")
    with refused("append-only"):
        OperationInstance.objects.filter(pk=i1.pk).update(frozen=True)
    ScheduleVersion.objects.filter(pk=v.pk).update(sealed=True)
    with refused("ck_planning_operation_instance_unsealed_version"):
        _instance(v, s["lines"][0], f4.operation(s["op"].opc_revision, "20"))
    with refused("ck_planning_committed_allocation_unsealed_version"):
        ca(i2, "PERSON", m.pk, 5, 6)


def test_gate_e_firm_commitment_needs_eligible_run_published_standards_and_released_package() -> None:
    s = _committed_setup()
    ln = s["lines"][0]

    def commit(v: ScheduleVersion, firmness: str, **over: Any) -> Commitment:
        data: dict[str, Any] = {
            "serial_id": ln.serial_id, "order_line": ln, "version_no": 1, "committed_date": date(2030, 3, 20),
            "requested_due_date": ln.requested_due_date, "firmness": firmness, "schedule_version": v,
            "unverified_constraints": ["MATERIAL", "QUALITY_HOLD", "WIP_PROGRESS"],
            "created_by": s["committer"],
        }  # fmt: skip
        data.update(over)
        return Commitment.objects.create(**data)

    # a run under the TECHNICAL_DEFAULT rule set is never eligible -> TENTATIVE only
    v = f.schedule_version(f.approved_committable_run(s["creator"], s["approver"], s["cal"]), s["committer"])
    _instance(v, ln, s["op"])
    with refused("ck_planning_commitment_firm_rule"):
        commit(v, "FIRM")
    with refused("ck_planning_commitment_unverified_listed"):
        commit(v, "TENTATIVE", unverified_constraints=["MATERIAL"])  # INV-05-20
    with refused("ck_planning_commitment_unverified_known"):
        commit(v, "TENTATIVE", unverified_constraints=[*UNVERIFIED_CONSTRAINTS, "SWU"])
    c = commit(v, "TENTATIVE")
    with refused("uq_planning_commitment_one_current"):
        commit(v, "TENTATIVE", version_no=2)
    with refused("ck_planning_commitment_frozen"):
        Commitment.objects.filter(pk=c.pk).update(committed_date=date(2030, 3, 21))
    Commitment.objects.filter(pk=c.pk).update(status="AT_RISK")
    # an eligible run (approved rule set) still needs a PUBLISHED standard and a RELEASED package
    ScheduleVersion.objects.filter(pk=v.pk).update(sealed=True)
    ScheduleVersion.objects.filter(pk=v.pk).update(status="SUPERSEDED", superseded_at=Now())
    Commitment.objects.filter(pk=c.pk).update(status="SUPERSEDED")
    v2 = f.schedule_version(
        f.approved_committable_run(s["creator"], s["approver"], s["cal"], eligible=True), s["committer"]
    )
    _instance(v2, ln, s["op"])  # no standard: the operation is not timed by a PUBLISHED standard
    with refused("ck_planning_commitment_firm_rule"):
        commit(v2, "FIRM", version_no=2)
    commit(v2, "TENTATIVE", version_no=2)
    with refused("ck_planning_commitment_unsealed_version"):
        commit(v, "TENTATIVE", version_no=3)


# ======================================================================================== transfers,
# FastTrack
def test_gate_c_transfer_approval_needs_effects_of_a_succeeded_run_of_its_scenario() -> None:
    proposer, approver = _people(2)
    sc, other = f.scenario(proposer), f.scenario(proposer)
    ln1, ln2 = f.line(), f.line()
    with refused("ck_planning_resource_transfer_lines"):
        ResourceTransfer.objects.create(
            scenario=sc, from_line=ln1, to_line=ln1, start_at=f.at(0), end_at=f.at(8), reason="انتقال ساختگی",
            proposed_by=proposer,
        )  # fmt: skip
    t = ResourceTransfer.objects.create(
        scenario=sc, from_line=ln1, to_line=ln2, start_at=f.at(0), end_at=f.at(8), reason="انتقال ساختگی",
        proposed_by=proposer,
    )  # fmt: skip
    from platform_core.planning.models import ResourceTransferMember

    ResourceTransferMember.objects.create(transfer=t, member=f.member())
    with refused("ck_planning_resource_transfer_effects"):
        ResourceTransfer.objects.filter(pk=t.pk).update(
            status="APPROVED", decided_by=approver, decided_at=Now()
        )
    effects = {"line_id": str(ln1.pk), "person_min_delta": "-1"}
    foreign = f.finish(f.run(other, proposer))
    with refused("ck_planning_resource_transfer_run_of_scenario"):
        ResourceTransfer.objects.filter(pk=t.pk).update(computed_by_run=foreign)
    own = f.finish(f.run(sc, proposer))
    ResourceTransfer.objects.filter(pk=t.pk).update(
        computed_by_run=own, donor_effect=effects, receiver_effect=effects, net_effect=effects
    )
    with refused("ck_planning_resource_transfer_decided_by_other"):
        ResourceTransfer.objects.filter(pk=t.pk).update(
            status="APPROVED", decided_by=proposer, decided_at=Now()
        )
    ResourceTransfer.objects.filter(pk=t.pk).update(status="APPROVED", decided_by=approver, decided_at=Now())
    with refused("ck_planning_resource_transfer_member_open_only"):
        ResourceTransferMember.objects.create(transfer=t, member=f.member())


def test_plan04_fasttrack_one_open_request_impact_run_and_maker_checker() -> None:
    requester, approver = _people(2)
    lines, _sty = f.confirmed_lines(2)
    ln = lines[0]
    fr = FastTrackRequest.objects.create(
        serial_id=_sid(ln), order_line=ln, reason="فوریت ساختگی", requested_by=requester
    )
    with refused("uq_planning_fasttrack_request_open"):
        FastTrackRequest.objects.create(
            serial_id=_sid(ln), order_line=ln, reason="فوریت ساختگی", requested_by=requester
        )
    with refused("ck_planning_fasttrack_request_order_line"):
        FastTrackRequest.objects.create(
            serial_id=_sid(lines[1]), order_line=ln, reason="فوریت ساختگی", requested_by=requester
        )
    with refused("ck_planning_fasttrack_request_impact_run"):
        FastTrackRequest.objects.filter(pk=fr.pk).update(
            status="APPROVED", decided_by=approver, decided_at=Now()
        )
    queued = f.run(f.scenario(requester), requester)
    with refused("ck_planning_fasttrack_request_impact_finished"):
        FastTrackRequest.objects.filter(pk=fr.pk).update(
            status="APPROVED", decided_by=approver, decided_at=Now(), donor_impact_run=queued
        )
    done = f.finish(f.run(f.scenario(requester), requester))
    with refused("ck_planning_fasttrack_request_decided_by_other"):
        FastTrackRequest.objects.filter(pk=fr.pk).update(
            status="APPROVED", decided_by=requester, decided_at=Now(), donor_impact_run=done
        )
    FastTrackRequest.objects.filter(pk=fr.pk).update(
        status="APPROVED", decided_by=approver, decided_at=Now(), donor_impact_run=done
    )


# ======================================================================================== demand read model
def test_demand_view_lists_confirmed_lines_of_released_orders_only() -> None:
    lines, _sty = f.confirmed_lines(1)
    ln = lines[0]
    sql = (
        "SELECT order_line_id, technical_package_status, fast_track FROM planning_demand_v "
        "WHERE order_line_id = %s"
    )
    assert _rows(sql, [ln.pk]) == []  # CONFIRMED order, not yet released to planning
    CustomerOrder.objects.filter(pk=ln.order_id).update(
        status="RELEASED_TO_PLAN", released_by=user(), released_at=Now()
    )
    assert _rows(sql, [ln.pk]) == [(ln.pk, "NOT_RELEASED", False)]
    with pytest.raises(DatabaseError, match="cannot delete from view"), transaction.atomic():
        with connection.cursor() as cur:  # a read model over several tables: not updatable
            cur.execute("DELETE FROM planning_demand_v")


def test_absence_kind_only_and_interval_half_open() -> None:
    m = f.member()
    with refused("ck_workforce_planned_absence_interval"):
        PlannedAbsence.objects.create(member=m, start_at=f.at(1), end_at=f.at(1), kind="OTHER")
    a = PlannedAbsence.objects.create(member=m, start_at=f.at(1), end_at=f.at(2), kind="OTHER")
    PlannedAbsence.objects.filter(pk=a.pk).update(status="CANCELLED")
    PlannedAbsence.objects.create(
        member=m, start_at=f.at(1), end_at=f.at(2), kind="OTHER"
    )  # cancelled frees it
    with refused("terminal_immutable"):
        PlannedAbsence.objects.filter(pk=a.pk).update(kind="TRAINING")
    with refused("immutable_column"):
        PlannedAbsence.objects.filter(member=m, status="RECORDED").update(start_at=f.at(0))
