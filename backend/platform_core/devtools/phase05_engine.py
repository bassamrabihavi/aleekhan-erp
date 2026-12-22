"""One labelled PHASE_05 row set written THROUGH THE ENGINE (05.7): used by the backup / restore drill
(``ops/backup/drill_seed.py``), the rollback rehearsal (scenarios I / J) and the least-privilege role check
(``ops/db/roles_check.sh``, run as the app role). SYNTHETIC only («محیط آزمایشی — داده ساختگی», ``SYN``
codes, year 2030): no line, calendar, shift time, person, skill, machine, duration, program or forecast here
is a factory value (DEC-013 / DEC-034 / DEC-086 / DEC-087 (a), DEC-012 (b)). It does not import the test
package (same rule as the PHASE_02..04 drill seeds, REV-0275).

:func:`seed_phase05` writes:

* demand: a synthetic order of two lines (due 2030-03-06) created, validated, confirmed and released to
  planning through the PHASE_02 engine (rows of ``planning_demand_v``);
* engineering: an APPROVED package (synthetic pattern DXF + die), an APPROVED BOM, an APPROVED OPC of two
  operations (10 manual, skill K; 20 machine, skill K + machine class MC, after 10) with PUBLISHED synthetic
  standards written row by row by three distinct people (the DEC-011 method sheet is not signed: the engine
  path to a published standard stays closed - same ORM path as the 05.3 world), the package released;
* resources: one line with an APPROVED calendar (08:00-12:00 local every day from 2030-03-01, maker !=
  approver), one roster entry with an ACTIVE shift assignment and an APPROVED TRAINED skill, one machine;
* planning (05.3 engine use cases): a MONTH program with a DRAFT version and a forecast line; a
  COMMIT_CANDIDATE scenario solved by the worker entry (``runs.execute_run``: CP-SAT outside any transaction),
  approved by another person with the technical-default warning acknowledged and applied -> the COMMITTED
  schedule version (TENTATIVE commitments only, DEC-085 (a)); a planned absence and a planned service
  downtime (2030-03-20 / -25, outside the solved horizon);
* integration (05.6, ``signals=True``): the outbox is drained (the upstream events of the world become
  PROCESSED planning input signals) and one synthetic ``commercial.order.changed`` event after the commit
  raises an OPEN ``ORDER_CHANGED`` repair need per committed serial.

``v50_roles=False``: nobody is given a role created by matrix v5.0 (``planning_manager``,
``maintenance_officer``, ``line_supervisor``); the run is approved by ``owner_admin`` (OA column of matrix
v5.0) so the 0049 reverse is allowed (rollback rehearsal scenario J). ``signals=False`` leaves the 0050
tables empty (the outbox is not drained by this seed).

Returns counts only (no id, no label, no code).
"""

from __future__ import annotations

import datetime as dt
import tempfile
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

from django.db.models.functions import Now

SYN = "(محیط آزمایشی — داده ساختگی)"
TEHRAN = dt.timezone(dt.timedelta(hours=3, minutes=30))  # Asia/Tehran has no DST since 2022
H0 = dt.datetime(2030, 3, 4, 0, 0, tzinfo=TEHRAN)  # synthetic Monday, local midnight
CAL_FROM = dt.date(2030, 3, 1)
SHIFT = (dt.time(8, 0), dt.time(12, 0))  # synthetic 240-minute day, never a factory shift


def _fresh(model: Any, obj: Any) -> Any:
    return model.objects.get(pk=obj.pk)


def _released_demand(co: Any, plo: Any, n: int) -> tuple[Any, Any, list[Any]]:
    from platform_core.commercial import orders
    from platform_core.commercial.models import CustomerOrderLine
    from platform_core.devtools.phase02_engine import chain
    from platform_core.product_identity.master import create_customer

    s, r = chain()
    o = orders.create_order(
        co.caller,
        # through the engine: the CU- number is drawn from platform_number_counter (PHASE_02 drill invariant)
        customer_id=create_customer(co.caller, display_name_fa=f"مشتری ساختگی برنامه‌ریزی {SYN}").pk,
        order_type="series_production",
        order_date=dt.date(2030, 1, 10),
        customer_representative_name=f"نماینده {SYN}",
    )
    for _ in range(n):
        o.refresh_from_db()
        orders.add_line(
            co.caller,
            o.pk,
            expected_version=o.row_version,
            style_id=s.pk,
            quantity=10,
            requested_due_date=dt.date(2030, 3, 6),
        )
    o.refresh_from_db()
    o = orders.validate_order(co.caller, o.pk, expected_version=o.row_version)
    o = orders.confirm_order(plo.caller, o.pk, expected_version=o.row_version)
    o = orders.release_order(plo.caller, o.pk, expected_version=o.row_version)
    lines = list(CustomerOrderLine.objects.filter(order=o, status="CONFIRMED").order_by("line_no"))
    return s, r, lines


def _approved_package(engo: Any, enga2: Any, sr: Any) -> Any:
    from platform_core.devtools import phase03_factories as f3
    from platform_core.engineering import packages
    from platform_core.engineering.models import DxfArtifact, TechnicalPackage

    art = f3.dxf_artifact(engo.user, purpose="PATTERN", style_revision=sr)
    DxfArtifact.objects.filter(pk=art.pk).update(
        status="CURRENT_APPROVED", approved_by=enga2.user, approved_at=Now()
    )
    _d, drev = f3.approved_die(engo.user, enga2.user)
    pkg = packages.create_package(engo.caller, style_revision_id=sr.pk)
    for kind, ref in (("PATTERN_DXF", art.pk), ("DIE_REVISION", drev.pk)):
        pkg = _fresh(TechnicalPackage, pkg)
        packages.add_package_item(
            engo.caller, pkg.pk, item_kind=kind, ref_id=ref, expected_version=pkg.row_version
        )
    pkg = packages.submit_package(
        engo.caller, pkg.pk, expected_version=_fresh(TechnicalPackage, pkg).row_version
    )
    return packages.decide_package(enga2.caller, pkg.pk, approve=True, expected_version=pkg.row_version)


def _approved_bom(engo: Any, enga: Any, sr: Any) -> Any:
    from platform_core.devtools.phase04_engine import import_items
    from platform_core.engineering import bom
    from platform_core.engineering.bom_models import BomNode, BomRevision
    from platform_core.material.models import MaterialItem

    # The material comes through an APPLIED synthetic Rahkaran item list import (as in PHASE_04's seed), so
    # every rahkaran_item row keeps its import provenance and the PHASE_04 drill invariant stays true.
    label = f"p05{uuid.uuid4().hex[:6]}"
    with tempfile.TemporaryDirectory(prefix="aleekhan-p05-") as tmp:
        import_items(Path(tmp), label=label)
    m = MaterialItem.objects.get(code=f"SYN-{label.upper()}-1")
    r = bom.create_bom_revision(engo.caller, style_revision_id=sr.pk)
    root_id = BomNode.objects.get(bom_revision=r, parent_node__isnull=True).pk
    part = bom.add_node(
        engo.caller,
        r.pk,
        expected_version=_fresh(BomRevision, r).row_version,
        parent_node_id=root_id,
        node_kind="PART",
        name_fa=f"قطعه {SYN}",
        qty_per_parent="2",
        qty_uom=m.base_uom_id,
        cut_qty_per_unit=2,
    )
    bom.add_line(
        engo.caller,
        r.pk,
        expected_version=_fresh(BomRevision, r).row_version,
        node_id=part.pk,
        role_code="EXTRA_LEATHER",
        material_code=m.code,
        material_text=m.canonical_name_fa,
        net_qty="0.5",
        qty_uom=m.base_uom_id,
        waste_source="LINE",
        waste_rate="0.1",
        waste_reason=f"مقدار مهندس {SYN}",
    )
    r = bom.submit_bom_revision(engo.caller, r.pk, expected_version=_fresh(BomRevision, r).row_version)
    return bom.decide_bom_revision(enga.caller, r.pk, approve=True, expected_version=r.row_version)


def _time_policy(maker: Any, approver: Any) -> Any:
    from platform_core.devtools import phase04_factories as f4
    from platform_core.engineering.time_models import TimePolicy

    existing = TimePolicy.objects.filter(status="APPROVED").order_by("-revision_no").first()
    if existing is not None:
        return existing
    n = (TimePolicy.objects.order_by("-revision_no").values_list("revision_no", flat=True).first() or 0) + 1
    extra = {} if n == 1 else {"change_reason": f"سیاست زمان {SYN}"}
    pol = TimePolicy.objects.create(
        revision_no=n,
        created_by=maker,
        decision_id="DEC-011",
        centre_method="MEDIAN",
        rating_method="UNRATED",
        allowance_basis="PCT_OF_BASIC",
        **extra,
    )
    return f4.decide(TimePolicy, pol, maker, approver)


def _published(
    op: Any, sr: Any, person_min: str, machine_min: str | None, trio: tuple[Any, ...], pol: Any
) -> Any:
    from platform_core.devtools import phase04_factories as f4
    from platform_core.devtools import phase05_factories as f5
    from platform_core.engineering.time_models import TimeStandard, TimeStudy

    maker, approver, publisher = trio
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
        std_person_min_per_unit=Decimal(person_min),
        std_machine_min_per_unit=Decimal(machine_min) if machine_min else None,
        created_by=maker,
    )
    TimeStandard.objects.filter(pk=std.pk).update(
        status="UNDER_REVIEW", submitted_by=maker, submitted_at=Now()
    )
    TimeStandard.objects.filter(pk=std.pk).update(
        status="APPROVED", decided_by=approver, decided_at=Now(), policy_revision=pol
    )
    TimeStandard.objects.filter(pk=std.pk).update(
        status="PUBLISHED", published_by=publisher, published_at=Now(), effective_from_utc=Now()
    )
    return _fresh(TimeStandard, std)


def _engineering(p: dict[str, Any], sr: Any, skill: Any, mclass: Any) -> None:
    from platform_core.engineering import opc, release
    from platform_core.engineering.models import TechnicalPackage
    from platform_core.engineering.opc_models import OpcRevision

    engo, enga, enga2 = p["engo"], p["enga"], p["enga2"]
    pkg = _approved_package(engo, enga2, sr)
    _approved_bom(engo, enga, sr)
    r = opc.create_opc_revision(engo.caller, style_revision_id=sr.pk)
    ops = {}
    for seq, kind, classes in (("10", "MANUAL", (skill,)), ("20", "MACHINE", (skill, mclass))):
        ops[seq] = opc.add_operation(
            engo.caller,
            r.pk,
            expected_version=_fresh(OpcRevision, r).row_version,
            seq_label=seq,
            title_fa=f"عملیات {seq} {SYN}",
            op_kind=kind,
            min_persons=1,
            max_persons=1,
        )
        for cls in classes:
            opc.add_resource_requirement(
                engo.caller,
                r.pk,
                expected_version=_fresh(OpcRevision, r).row_version,
                operation_id=ops[seq].pk,
                resource_class_id=cls.pk,
                quantity=1,
            )
    opc.add_dependency(
        engo.caller,
        r.pk,
        predecessor_id=ops["10"].pk,
        successor_id=ops["20"].pk,
        expected_version=_fresh(OpcRevision, r).row_version,
    )
    r = opc.submit_opc_revision(engo.caller, r.pk, expected_version=_fresh(OpcRevision, r).row_version)
    opc.decide_opc_revision(enga.caller, r.pk, approve=True, expected_version=r.row_version)
    pol = _time_policy(engo.user, enga2.user)
    trio = (engo.user, enga.user, p["pm"].user)
    _published(ops["10"], sr, "6", None, trio, pol)
    _published(ops["20"], sr, "6", "3", trio, pol)
    release.release_technical_package(
        enga.caller, pkg.pk, expected_version=_fresh(TechnicalPackage, pkg).row_version
    )


def _resources(p: dict[str, Any], style: Any, skill: Any, mclass: Any) -> tuple[Any, Any, Any]:
    from platform_core.devtools import phase04_factories as f4
    from platform_core.devtools import phase05_factories as f5
    from platform_core.resources.models import CalendarRevision, CalendarWeekDay, LineProductType
    from platform_core.workforce.models import ShiftAssignment, SkillValidity

    maker, approver = p["pm"].user, p["pm2"].user
    cal = f5.calendar()
    rev = f5.calendar_revision(cal, maker, valid_from=CAL_FROM)
    s = f5.shift(rev, "S1", *SHIFT)
    for d in range(1, 8):
        CalendarWeekDay.objects.create(calendar_revision=rev, iso_weekday=d, shift=s)
    f4.decide(CalendarRevision, rev, maker, approver)
    line = f5.line(calendar=cal)
    LineProductType.objects.create(
        line=line, product_class_id=style.product.product_type_id, created_by=maker
    )
    member = f5.member(home_line=line)
    ShiftAssignment.objects.create(
        member=member, line=line, calendar=cal, valid_from=CAL_FROM, created_by=maker
    )
    v = SkillValidity.objects.create(
        member=member, resource_class=skill, skill_status="TRAINED", valid_from=CAL_FROM, proposed_by=maker
    )
    SkillValidity.objects.filter(pk=v.pk).update(status="APPROVED", decided_by=approver, decided_at=Now())
    machine = f5.machine(maker, resource_class=mclass, home_line=line)
    return line, member, machine


def _emit_order_changed(order_id: uuid.UUID) -> None:
    from platform_core.engine.context import Actor, RequestContext
    from platform_core.engine.uow import unit_of_work

    with unit_of_work(RequestContext(Actor.system())) as uow:
        uow.audit(
            action="commercial.order.changed.synthetic",
            resource_type="commercial.customer_order",
            resource_id=str(order_id),
        )
        uow.emit(
            event_type="commercial.order.changed",
            aggregate_type="commercial.customer_order",
            aggregate_id=str(order_id),
            aggregate_version=2,
            payload={
                "id": str(order_id),
                "status": "RELEASED_TO_PLAN",
                "version": 2,
                "change_request_id": str(uuid.uuid4()),
                "kind": "DUE_DATE",
            },
        )


def seed_phase05(*, label: str = "drill", v50_roles: bool = True, signals: bool = True) -> dict[str, int]:
    """The labelled PHASE_05 row set (module docstring). Returns counts only."""
    from platform_core.devtools import phase05_factories as f5
    from platform_core.devtools.phase02_engine import holder
    from platform_core.integration import dispatcher
    from platform_core.maintenance import register as mreg
    from platform_core.planning import apply as apply_mod
    from platform_core.planning import programs, runs, scenarios
    from platform_core.planning.integration_models import PlanningInputSignal, PlanningRepairNeed
    from platform_core.planning.models import ScheduleVersion
    from platform_core.workforce import roster

    f5.ensure_phase05_catalogue()
    p = {
        "engo": holder("engineering_officer"),
        "enga": holder("engineering_approver"),
        "enga2": holder("engineering_approver"),
        "co": holder("commercial_officer"),
        "plo": holder("planning_officer"),
        "po": holder("planning_officer"),
        "pm": holder("production_manager"),
        "pm2": holder("production_manager"),
        "approver": holder("planning_manager") if v50_roles else holder("owner_admin"),
    }
    skill = f5.resource_class("SKILL")
    mclass = f5.resource_class("MACHINE_CLASS")
    style, sr, lines = _released_demand(p["co"], p["plo"], 2)
    _engineering(p, sr, skill, mclass)
    _line, member, machine = _resources(p, style, skill, mclass)
    po, pm = p["po"].caller, p["pm"].caller
    tag = "".join(ch for ch in label.upper() if ch.isalnum())[:8] or "SYN"
    prog = programs.create_program(
        po,
        kind="MONTH",
        code=f"PG-2030-{uuid.uuid4().int % 10000}",
        title_fa=f"برنامه ماه {tag} {SYN}",
        period_start=dt.date(2030, 3, 1),
        period_end=dt.date(2030, 3, 31),
    )
    pv = programs.create_program_version(po, prog.pk, change_reason=f"نسخه {SYN}")
    programs.add_forecast_line(
        po,
        pv.pk,
        expected_version=pv.row_version,
        product_id=style.product_id,
        quantity="40",
        period_start=dt.date(2030, 3, 1),
        period_end=dt.date(2030, 3, 31),
        note=f"پیش‌بینی {SYN}",
    )
    if signals:
        dispatcher.drain()  # the world's own upstream events are consumed before the commit
    sc = scenarios.create_scenario(
        po,
        code=f"SYN-{tag}-{uuid.uuid4().hex[:4].upper()}",
        title_fa=f"نامزد تعهد {SYN}",
        kind="COMMIT_CANDIDATE",
        horizon_from=H0,
        horizon_to=H0 + dt.timedelta(days=3),
    )
    sc = scenarios.set_scenario_scope(
        po, sc.pk, expected_version=sc.row_version, order_line_ids=[ln.pk for ln in lines]
    )
    r, _ = runs.start_scenario_run(po, sc.pk, idempotency_key=uuid.uuid4())
    r = runs.execute_run(r.pk)
    assert r.state == "SUCCEEDED", (r.state, r.error_code)
    r = runs.decide_scenario_run(
        p["approver"].caller, r.pk, approve=True, expected_version=r.row_version, acknowledge_warnings=True
    )
    apply_mod.apply_scenario_run(po, r.pk, expected_version=r.row_version)
    roster.record_absence(
        pm,
        member.pk,
        start_at=dt.datetime(2030, 3, 20, 8, 0, tzinfo=TEHRAN),
        end_at=dt.datetime(2030, 3, 20, 12, 0, tzinfo=TEHRAN),
        kind="PLANNED_LEAVE",
    )
    mreg.record_downtime(
        pm,
        machine_id=machine.pk,
        kind="PLANNED_SERVICE",
        reason_text=f"سرویس دوره‌ای {SYN}",
        start_at=dt.datetime(2030, 3, 25, 8, 0, tzinfo=TEHRAN),
        estimated_recovery_at=dt.datetime(2030, 3, 25, 10, 0, tzinfo=TEHRAN),
    )
    if signals:
        dispatcher.drain()
        _emit_order_changed(lines[0].order_id)
        dispatcher.drain()
    return {
        "schedule_versions": ScheduleVersion.objects.count(),
        "signals": PlanningInputSignal.objects.count(),
        "repair_needs": PlanningRepairNeed.objects.count(),
    }
