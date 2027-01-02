"""Synthetic PHASE_07 builders (07.2). Every value here is SYNTHETIC: no real station, reason, device, route,
quantity or number.

* :func:`migration` finds a PHASE_07 migration by the part of its name after the number. The numbers are
  temporary; nothing else in tests and tools writes them down.
* :func:`ensure_phase07_catalogue` puts the rights of matrix v7.0 back after a transactional flush.
* The builders write rows directly; the services of 07.3 part B own use cases, permissions, audit and outbox.
"""

from __future__ import annotations

import pkgutil
import secrets
import uuid
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from importlib import import_module
from typing import Any

from django.db import connection
from django.db.models.functions import Now

from platform_core import migrations as migrations_package
from platform_core.engineering.models import TechnicalPackage
from platform_core.engineering.opc_models import OpcOperation
from platform_core.identity.models import Permission, Role, RolePermission, User
from platform_core.product_identity.models import Serial
from platform_core.production.models import (
    BatchOperation,
    BatchRouteEdge,
    ProductionPosting,
    ProductionReasonCode,
    WorkBatch,
    WorkOrder,
    WorkOrderSeparatePair,
)
from platform_core.production.route import Route, RouteFacts, check_release
from platform_core.resources.models import LineInstance

from . import phase04_factories as f4
from . import phase06_factories as f6
from .phase01_factories import SYN, user

T0 = datetime(2026, 1, 5, 8, 0, tzinfo=UTC)  # synthetic clock, never a factory date
APP = "platform_core"
BEFORE = "0064_dec011_style_time_groups"  # the migration PHASE_07 builds on


def _n() -> str:
    return secrets.token_hex(4)


def migration_name(stem: str) -> str:
    """``phase07_schema`` -> its file name, whatever number it has now."""
    (name,) = (m.name for m in pkgutil.iter_modules(migrations_package.__path__) if m.name[5:] == stem)
    return name


def migration(stem: str) -> Any:
    return import_module(f"platform_core.migrations.{migration_name(stem)}")


def ensure_phase07_catalogue() -> None:
    """Call after ``ensure_phase06_catalogue`` (roles go from their earlier version to 7.0)."""
    v70 = migration("phase07_matrix_v70")
    if Permission.objects.filter(action__in=list(v70.PERMISSIONS)).exists():
        return
    for action, (desc, mfa, ba, sod) in v70.PERMISSIONS.items():
        Permission.objects.create(
            action=action,
            module=action.split(".")[0],
            description_fa=desc,
            sensitivity=v70.SENSITIVITY.get(action, ""),
            mfa_step_up=mfa,
            business_approval=ba,
            maker_checker=sod,
            matrix_version=v70.MATRIX_VERSION,
            decision_id=v70.DECISION,
        )
    for code, name in v70.ROLES.items():
        new = Role.objects.create(
            code=code,
            name_fa=name,
            kind="TECHNICAL",
            status="DRAFT",
            decision_id=v70.DISPLAY_DECISION,
            provenance=v70.SEED,
        )
        for action in (a for a, codes in v70.GRANTS.items() if code in codes):
            RolePermission.objects.create(role=new, permission_id=action, grant_mode=v70.SCOPE)
        Role.objects.filter(pk=new.pk).update(status="ACTIVE", matrix_version=v70.MATRIX_VERSION)
    if not ProductionReasonCode.objects.exclude(decision_id="").exists():  # the six of 0702
        with connection.cursor() as cur:
            migration("phase07_rollback_guard").seed_reasons(cur)
    roles = {r.code: r for r in Role.objects.filter(code__in=list(v70.PREVIOUS_VERSIONS))}
    if len(roles) != len(v70.PREVIOUS_VERSIONS):
        return
    with connection.cursor() as cur:  # test DB owner: the same bypass as the migration
        for table, trigger in (
            ("platform_role_permission", "trg_role_permission_guard"),
            ("platform_role", "trg_role_kind_guard"),
        ):
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
            cur.execute(f"ALTER TABLE {table} DISABLE TRIGGER {trigger}")
            try:
                if table == "platform_role":
                    Role.objects.filter(code__in=list(roles)).update(matrix_version=v70.MATRIX_VERSION)
                else:
                    for action, codes in v70.GRANTS.items():
                        for code in (c for c in codes if c in roles):
                            RolePermission.objects.create(
                                role=roles[code],
                                permission_id=action,
                                grant_mode=v70.grant_mode(action, code),
                            )
                cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
            finally:
                cur.execute(f"ALTER TABLE {table} ENABLE TRIGGER {trigger}")


# ---------------------------------------------------------------------------------------------- order
def draft_order(quantity: int = 10, **over: Any) -> tuple[WorkOrder, TechnicalPackage, Serial]:
    ser, pkg = f6.serial_with_package()
    data: dict[str, Any] = {
        "order_no": f"SYN-WO-{_n()}",
        "serial": ser,
        "quantity": quantity,
        "uom_id": "PIECE",
        "created_by": user(),
    }
    data.update(over)
    return WorkOrder.objects.create(**data), pkg, ser


def release(
    order: WorkOrder,
    pkg: TechnicalPackage,
    by: User | None = None,
    pairs: Iterable[tuple[OpcOperation, OpcOperation]] = (),
) -> WorkOrder:
    """``pairs``: operations of which the releasing person says that they never share a physical piece."""
    by = by or user()
    for pair in pairs:
        first, second = sorted(pair, key=lambda op: op.pk)
        WorkOrderSeparatePair.objects.create(
            work_order=order, first_operation=first, second_operation=second, confirmed_by=by
        )
    WorkOrder.objects.filter(pk=order.pk).update(
        status="RELEASED",
        technical_package=pkg,
        bom_revision_id=pkg.released_bom_revision_id,
        opc_revision_id=pkg.released_opc_revision_id,
        released_by=by,
        released_at=Now(),
    )
    order.refresh_from_db()
    return order


def opc_of(pkg: TechnicalPackage, facts: RouteFacts) -> dict[Any, OpcOperation]:
    """The operations of the engine's route as an OPC (engine id -> row)."""
    rev = pkg.released_opc_revision
    assert rev is not None
    ops = {
        o.id: f4.operation(
            rev, str(i), o.kind, quality_gate=o.gate, optional=o.optional, alternative_group=o.group
        )
        for i, o in enumerate(facts.ops)
    }
    for p, s in facts.deps:
        f4.edge(ops[p], ops[s])
    return ops


def released_order(facts: RouteFacts, quantity: int = 10) -> tuple[WorkOrder, dict[Any, OpcOperation]]:
    order, pkg, _ = draft_order(quantity)
    ops = opc_of(pkg, facts)
    pairs = check_release(facts, uom="PIECE").pairs
    return release(order, pkg, pairs=[(ops[a], ops[b]) for a, b in pairs]), ops


def posting(order: WorkOrder, by: User | None = None, **over: Any) -> ProductionPosting:
    data: dict[str, Any] = {
        "work_order": order,
        "posting_key": f"syn-{uuid.uuid4()}",
        "command": "syntheticCommand",
        "content_hash": f4.sha(_n()),
        "recorded_by": by or user(),
    }
    data.update(over)
    return ProductionPosting.objects.create(**data)


def reason(kind: str = "SCRAP", status: str = "ACTIVE", **over: Any) -> ProductionReasonCode:
    """A synthetic reason; the factory has none of its own yet (DEC-119)."""
    data: dict[str, Any] = {
        "kind": kind,
        "code": f"SYN-{_n().upper()}",
        "title_fa": f"علت ساختگی {SYN}",
        "outside_operator_control": False,
        "needs_machine": False,
        "proposed_by": user(),
    }
    data.update(over)
    row = ProductionReasonCode.objects.create(**data)
    for state in {"PROPOSED": [], "ACTIVE": ["ACTIVE"], "RETIRED": ["ACTIVE", "RETIRED"]}[status]:
        change: dict[str, Any] = {"status": state}
        if state == "ACTIVE":
            change |= {"approved_by": user(), "approved_at": Now()}
        ProductionReasonCode.objects.filter(pk=row.pk).update(**change)
    row.refresh_from_db()
    return row


# ---------------------------------------------------------------------------------------------- batches
def write_route(
    batch: WorkBatch, route: Route, ops: Mapping[Any, OpcOperation], line: LineInstance | None = None
) -> dict[Any, BatchOperation]:
    """The rows of the engine's route in ``batch``, new or changed, then frozen. ``ops``: engine id -> OPC
    row, for a returned-goods batch only the gate is written. ``line``: where new operations are done."""
    WorkBatch.objects.filter(pk=batch.pk, route_frozen=True).update(route_frozen=False)
    old = {o.opc_operation_id: o for o in BatchOperation.objects.filter(work_batch=batch)}
    wanted = [o for o in ops if o in route.m or batch.batch_kind == "STANDARD"]
    listed = [*route.order, *(o for o in wanted if o not in route.m)]
    rows: dict[Any, BatchOperation] = {}
    for i, o in enumerate(listed):
        opc = ops[o]
        row = old.get(opc.pk)
        if row is None:
            row = BatchOperation.objects.create(
                work_batch=batch,
                opc_operation=opc,
                route_position=1000 + i,
                uom_id="PIECE",
                units_per_output=1 if o not in route.m else route.m[o],
                is_counted=opc.op_kind != "SETUP",
                is_quality_gate=opc.quality_gate,
                is_final_gate=o == route.final,
                line=line,
            )
        rows[o] = row
    edges: dict[tuple[Any, Any], tuple[Any, int | None]] = {}
    for p in route.order:
        for s in route.succ[p]:
            edges[(p, s)] = (None, None)
    for section in route.sections:
        for i in range(len(section.branches)):
            for e in section.edges(i):
                edges[e] = (section.fork, i)
    by_row = {r.pk: o for o, r in rows.items()}
    for edge_row in BatchRouteEdge.objects.filter(work_batch=batch):
        key = (by_row[edge_row.predecessor_id], by_row[edge_row.successor_id])
        fork, branch = edges.get(key, (None, None))
        fork_id = None if fork is None else rows[fork].pk
        if key in edges and (edge_row.section_fork_id, edge_row.section_branch) == (fork_id, branch):
            del edges[key]
        else:
            edge_row.delete()
    # positions are unique: two passes
    for shift in (2000, 0):
        for i, o in enumerate(listed):
            row = rows[o]
            place = route.place.get(o)
            values: dict[str, Any] = {"route_position": shift + i}
            if shift == 0:
                skipped = o not in route.m and row.is_counted
                state = "SKIPPED" if skipped else ("OPEN" if row.state == "SKIPPED" else row.state)
                values |= {
                    "units_per_output": route.m.get(o, 1),
                    "section_fork": None if place is None else rows[place[0].fork],
                    "section_branch": None if place is None else place[1],
                    "state": state,
                }
            BatchOperation.objects.filter(pk=row.pk).update(**values)
    for (p, s), (fork, branch) in edges.items():
        BatchRouteEdge.objects.create(
            work_batch=batch,
            predecessor=rows[p],
            successor=rows[s],
            section_fork=None if fork is None else rows[fork],
            section_branch=branch,
        )
    WorkBatch.objects.filter(pk=batch.pk).update(route_frozen=True)
    batch.refresh_from_db()
    for row in rows.values():
        row.refresh_from_db()
    return rows


def batch(
    order: WorkOrder,
    planned: int,
    route: Route,
    ops: Mapping[Any, OpcOperation],
    line: LineInstance | None = None,
    **over: Any,
) -> tuple[WorkBatch, dict[Any, BatchOperation]]:
    data: dict[str, Any] = {
        "batch_no": f"SYN-WB-{_n()}",
        "batch_kind": "STANDARD",
        "work_order": order,
        "serial_id": order.serial_id,
        "opc_revision_id": order.opc_revision_id,
        "planned_qty": planned,
    }
    data.update(over)
    row = WorkBatch.objects.create(**data)
    return row, write_route(row, route, ops, line)


def returned_goods(
    source: WorkBatch,
    source_id: uuid.UUID,
    *,
    returned_qty: int,
    qty: int,
    receipt_id: uuid.UUID | None = None,
) -> WorkBatch:
    """The batch row alone, before its route, link and entries. ``receipt_id``: of a reversed receipt."""
    assert source.opc_revision_id is not None
    return WorkBatch.objects.create(
        batch_no=f"SYN-RG-{_n()}",
        batch_kind="RETURNED_GOODS",
        work_order_id=source.work_order_id,
        serial_id=source.serial_id,
        opc_revision_id=source.opc_revision_id,
        planned_qty=qty,
        source_kind="RECEIPT_REVERSED" if receipt_id else "CUSTOMER_RETURN",
        source_receipt_id=receipt_id,
        source_id=source_id,
        source_work_batch=source,
        returned_qty=returned_qty,
        opening_key=f"syn-{uuid.uuid4()}",
    )
