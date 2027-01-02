"""Work orders: create, release, hold, resume, close (07.3 part B, discovery sections 8 and 9).

One live order per serial. The quantity and the unit are those of the confirmed order line in the planning
demand; nobody types them. The release pins the RELEASED package with its BOM and OPC, and carries the
separate pieces the releasing person confirms. The route is checked **before** any lock is taken: the pinned
revisions are approved and never change, and the check can be slow for a large route. Behind the lock only
the package is compared again.

Cancelling waits for DEC-123.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import connection
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import UnitOfWork
from platform_core.engineering.models import TechnicalPackage
from platform_core.planning.models import OperationInstance
from platform_core.product_identity.models import Serial

from . import ports, status
from .models import ProductionActivity, WorkOrder, WorkOrderSeparatePair
from .p7common import (
    authorize,
    changing,
    check_version,
    doc_number,
    edge7,
    live_serial,
    lock,
    order_scope,
    reason7,
    record7,
    text7,
    undecided,
    uuid7,
)
from .refusals import R7, refuse
from .route import RefusedChoice, ReleaseCheck, Warning7, check_release, check_release_confirmed
from .store import Store, read_route_facts

READ = "production.order.read"
MANAGE = "production.order.manage"
RELEASE = "production.order.release"
CANCEL = "production.order.cancel"
_TABLE = "production_work_order"
_RES = "production.work_order"


@dataclass(frozen=True)
class RouteCheck:
    """What the releasing person sees and confirms (``getWorkOrderRouteCheck``)."""

    work_order_id: uuid.UUID
    technical_package_id: uuid.UUID
    pairs: tuple[tuple[uuid.UUID, uuid.UUID], ...]
    warnings: tuple[tuple[Warning7, tuple[Any, ...]], ...]
    refused_choices: tuple[RefusedChoice, ...]
    all_choices_tried: bool


def _find(work_order_id: Any) -> WorkOrder:
    row = WorkOrder.objects.filter(pk=uuid7(work_order_id, field="work_order_id")).first()
    if row is None:
        raise NotFound()
    return row


def _event(uow: UnitOfWork, order: WorkOrder, verb: str, event: str, before: str = "", **kw: Any) -> None:
    order.refresh_from_db()
    record7(
        uow,
        _RES,
        verb,
        event,
        order,
        {"work_order_id": order.pk, "serial_id": order.serial_id},
        before={"status": before} if before else None,
        after={"status": order.status},
        **kw,
    )


# ------------------------------------------------------------------------------------------- create
def _demand(serial_id: uuid.UUID) -> tuple[int, str]:
    with connection.cursor() as cur:
        cur.execute(
            "SELECT quantity, uom_code FROM public.planning_demand_v WHERE serial_id = %s LIMIT 1",
            [serial_id],
        )
        row = cur.fetchone()
    if row is None:
        refuse(R7.SERIAL_NOT_RELEASED, field="serial_id", detail="no released order line has this serial")
    quantity = Decimal(row[0])
    if quantity != quantity.to_integral_value() or quantity < 1:
        refuse(R7.QUANTITY_NOT_INTEGER, field="serial_id", detail="the order line has no whole quantity")
    return int(quantity), str(row[1])


def create_work_order(
    caller: Caller, *, serial_id: Any, note: Any = "", request_id: uuid.UUID | None = None
) -> WorkOrder:
    """A DRAFT order. The serial is the key: a second live order is refused (``WORK_ORDER_EXISTS``)."""
    authorize(caller, MANAGE)
    pk, text = uuid7(serial_id, field="serial_id"), text7(note, field="note")
    with changing(caller, None, lambda: authorize(caller, MANAGE), request_id) as uow:
        serial = lock(Serial, pk)
        if WorkOrder.objects.filter(serial=serial).exclude(status__in=["CLOSED", "CANCELLED"]).exists():
            refuse(R7.WORK_ORDER_EXISTS, field="serial_id")
        quantity, uom = _demand(serial.pk)
        order = WorkOrder.objects.create(
            order_no=doc_number("WO"),
            serial=serial,
            quantity=quantity,
            uom_id=uom,
            note=text,
            created_by_id=caller.user_id,
        )
        _event(uow, order, "create", "created")
    return order


# ------------------------------------------------------------------------------------------- release
def _package(order: WorkOrder) -> TechnicalPackage:
    row = TechnicalPackage.objects.filter(
        style_revision_id=order.serial.style_revision_id,
        status="RELEASED",
        released_bom_revision__isnull=False,
        released_opc_revision__isnull=False,
    ).first()
    if row is None:
        refuse(R7.PACKAGE_NOT_RELEASED, field="serial_id", detail="no released technical package")
    return row


def _facts(package: TechnicalPackage) -> Any:
    assert package.released_opc_revision_id is not None and package.released_bom_revision_id is not None
    return read_route_facts(package.released_opc_revision_id, package.released_bom_revision_id)


def route_check(caller: Caller, work_order_id: Any) -> RouteCheck:
    """The check of the release without releasing: which pairs a person confirms, and the warnings."""
    order = _find(work_order_id)
    authorize(caller, READ, order_scope(order.pk))
    package = _package(order)
    found: ReleaseCheck = check_release(_facts(package), uom=order.uom_id)
    return RouteCheck(
        order.pk,
        package.pk,
        found.pairs,  # type: ignore[arg-type]  # the ids of the services are UUIDs
        found.warnings,
        found.refused_choices,
        found.all_choices_tried,
    )


def _pairs(values: Any) -> list[tuple[uuid.UUID, uuid.UUID]]:
    if isinstance(values, (str, bytes, Mapping)) or not isinstance(values, Iterable):
        refuse(R7.INVALID, field="confirmed_separate_pairs")
    names = ("first_operation_id", "second_operation_id")
    out = []
    for i, v in enumerate(values):
        at = f"confirmed_separate_pairs[{i}]"
        if not isinstance(v, Mapping) or set(v) != set(names):
            refuse(R7.INVALID, field=at)
        out.append(
            (uuid7(v[names[0]], field=f"{at}.{names[0]}"), uuid7(v[names[1]], field=f"{at}.{names[1]}"))
        )
    return out


def _plan_of(serial_id: uuid.UUID) -> uuid.UUID | None:
    """The COMMITTED schedule, if it plans this serial. None is allowed: it warns at the start (DEC-116)."""
    rows = OperationInstance.objects.filter(serial_id=serial_id, schedule_version__status="COMMITTED")
    return rows.values_list("schedule_version_id", flat=True).first()


def release_work_order(
    caller: Caller,
    work_order_id: Any,
    *,
    expected_version: int,
    confirmed_separate_pairs: Any,
    request_id: uuid.UUID | None = None,
) -> WorkOrder:
    authorize(caller, RELEASE)
    order = _find(work_order_id)
    pairs = _pairs(confirmed_separate_pairs)
    check_version(order, expected_version)
    edge7(_TABLE, order.status, "RELEASED")
    package = _package(order)
    found = check_release_confirmed(_facts(package), uom=order.uom_id, confirmed_pairs=pairs)
    with changing(caller, order.pk, lambda: authorize(caller, RELEASE), request_id) as uow:
        order = WorkOrder.objects.get(pk=order.pk)
        check_version(order, expected_version)
        edge7(_TABLE, order.status, "RELEASED")
        live_serial(order.serial_id)
        now = _package(order)
        pinned = ("pk", "released_bom_revision_id", "released_opc_revision_id")
        if any(getattr(now, f) != getattr(package, f) for f in pinned):
            refuse(R7.PACKAGE_NOT_RELEASED, detail="another package was released meanwhile; check it again")
        for first, second in found.pairs:
            WorkOrderSeparatePair.objects.create(
                work_order=order,
                first_operation_id=first,  # type: ignore[misc]
                second_operation_id=second,
                confirmed_by_id=caller.user_id,
            )
        WorkOrder.objects.filter(pk=order.pk).update(
            status="RELEASED",
            technical_package=package,
            bom_revision_id=package.released_bom_revision_id,
            opc_revision_id=package.released_opc_revision_id,
            schedule_version_id=_plan_of(order.serial_id),
            released_by_id=caller.user_id,
            released_at=Now(),
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        _event(uow, order, "release", "released", "DRAFT")
    return order


# ---------------------------------------------------------------------------------- hold, resume, close
def _change(order: WorkOrder, caller: Caller, **values: Any) -> None:
    WorkOrder.objects.filter(pk=order.pk).update(**values, updated_by_id=caller.user_id, updated_at=Now())


def hold_work_order(
    caller: Caller,
    work_order_id: Any,
    *,
    expected_version: int,
    reason: Any,
    request_id: uuid.UUID | None = None,
) -> WorkOrder:
    """No new start and no resuming; running work may be finished and counted."""
    authorize(caller, MANAGE)
    order, why = _find(work_order_id), reason7(reason)
    with changing(caller, order.pk, lambda: authorize(caller, MANAGE), request_id) as uow:
        order.refresh_from_db()
        check_version(order, expected_version)
        edge7(_TABLE, order.status, "ON_HOLD")
        before = order.status
        _change(order, caller, status="ON_HOLD", hold_reason=why)
        _event(uow, order, "hold", "held", before, reason=why)
    return order


def resume_work_order(
    caller: Caller,
    work_order_id: Any,
    *,
    expected_version: int,
    reason: Any,
    request_id: uuid.UUID | None = None,
) -> WorkOrder:
    """The state after a hold follows from the quantities, COMPLETED included."""
    authorize(caller, MANAGE)
    order, why = _find(work_order_id), reason7(reason)
    with changing(caller, order.pk, lambda: authorize(caller, MANAGE), request_id) as uow:
        order.refresh_from_db()
        check_version(order, expected_version)
        if order.status != "ON_HOLD":
            refuse(R7.STATE_NOT_ALLOWED, field="status", detail="the work order is not on hold")
        new = status.order_state(Store(order.pk).book, status.OrderState.RELEASED)
        edge7(_TABLE, order.status, str(new))
        _change(order, caller, status=str(new))
        _event(uow, order, "resume", "resumed", "ON_HOLD", reason=why)
    return order


def close_work_order(
    caller: Caller,
    work_order_id: Any,
    *,
    expected_version: int,
    reason: Any = "",
    request_id: uuid.UUID | None = None,
) -> WorkOrder:
    """COMPLETED and settled only. A short quantity is accepted with a reason. No return of material is open
    and no delivery waits to be counted; while that cannot be read the order is not settled. Work that runs
    or is paused is closed first (REV-1009); returned goods live on their own, also after the closing."""
    authorize(caller, MANAGE)
    order, why = _find(work_order_id), text7(reason, field="reason")
    with changing(caller, order.pk, lambda: authorize(caller, MANAGE), request_id) as uow:
        order.refresh_from_db()
        check_version(order, expected_version)
        edge7(_TABLE, order.status, "CLOSED")
        work = ProductionActivity.objects.filter(batch_operation__work_batch__work_order=order)
        if (
            work.exclude(state="CLOSED")
            .exclude(batch_operation__work_batch__batch_kind="RETURNED_GOODS")
            .exists()
        ):
            refuse(R7.BATCH_HAS_OPEN_WORK, detail="work on the order is still running or paused")
        returns = ports.open_returns(order.pk)
        if returns is None:
            refuse(R7.WORK_ORDER_NOT_SETTLED, detail="material returns of the order cannot be read")
        if returns:
            refuse(R7.WORK_ORDER_NOT_SETTLED, detail="a return of material to the warehouse is still open")
        if ports.uncounted_delivery(order.pk):
            refuse(R7.WORK_ORDER_NOT_SETTLED, detail="a delivery of material was not counted yet")
        book = Store(order.pk).book
        status.close_order(
            book, status.OrderState(order.status), open_material_returns=returns, short_reason=why
        )
        _change(
            order, caller, status="CLOSED", closed_by_id=caller.user_id, closed_at=Now(), close_reason=why
        )
        _event(uow, order, "close", "closed", "COMPLETED", reason=why)
    return order


def cancel_work_order(caller: Caller, work_order_id: Any, **_: Any) -> WorkOrder:
    authorize(caller, CANCEL)
    undecided("DEC-123")
    raise AssertionError("unreachable")
