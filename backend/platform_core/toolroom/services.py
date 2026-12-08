"""Minimal toolroom (PHASE_03 / 03.3; DEC-064, ENG-05, SUP-03..05, DIE-05, STATE_TRANSITIONS 6.9).

Every physical fact is recorded by the toolroom keeper only (``toolroom.*``, toolroom_keeper):

* :func:`record_receipt` - stage 5 of a fabrication request: ``received_quantity`` copies (the first
  ``quarantined_quantity`` of them QUARANTINED) at an ACTIVE place; one copy + one RECEIVE movement (seq 1)
  each;
  the request counts and state follow (PARTIALLY_RECEIVED / RECEIVED). The request row is locked first: two
  parallel receipts never exceed the requested quantity (engine check + DB guard, REV-0323). Idempotent on
  ``idempotency_key``.
* :func:`move_instance` - MOVE (place), ISSUE (to a serial), RETURN (from the line): a new movement with
  ``seq = last + 1`` under the copy row lock (contiguous, DB guard).
* :func:`inspect_instance` - the only way to change the condition (and the only way out of MISSING /
  QUARANTINED): an inspection row + an INSPECTION movement.

Engineering reads the per-tool projection (``engineering_tool_location_projection``), refreshed here in the
same
transaction (:func:`refresh_tool_projection`); the outbox consumer that rebuilds it is wired in 03.6.
"""

from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import Sequence
from typing import Any, Final

from django.db.models import Max, Sum
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.dbrules import db_rules
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import NothingToDo, UnitOfWork, unit_of_work_or_nothing
from platform_core.engineering import machines
from platform_core.engineering.common import (
    authorize,
    edge,
    lock,
    optional_text,
    reason_text,
    record,
    uuid_of,
)
from platform_core.engineering.models import (
    FabricationStatus,
    ToolFabricationRequest,
    ToolLocationProjection,
)
from platform_core.engineering.refusals import Reason, refuse
from platform_core.product_identity.models import Serial

from .models import (
    LocationStatus,
    MovementKind,
    ToolCondition,
    ToolInspection,
    ToolInstance,
    ToolMovement,
    ToolReceipt,
    ToolroomLocation,
)

RECEIPT: Final = "toolroom.receipt.post"
MOVE: Final = "toolroom.instance.move"
INSPECT: Final = "toolroom.instance.inspect"
RECEIVABLE: Final = (
    FabricationStatus.IN_FABRICATION,
    FabricationStatus.READY_ANNOUNCED,
    FabricationStatus.PARTIALLY_RECEIVED,
)
_TOOL_FIELDS: Final = ("tool_kind", "tool_id", "die_id", "cliche_id", "jig_id", "skiving_plan_id")
_INSPECTION_RESULTS: Final = (
    ToolCondition.AVAILABLE,
    ToolCondition.UNDER_REPAIR,
    ToolCondition.SCRAPPED,
    ToolCondition.MISSING,
)


def _active_location(location_id: Any, *, field: str = "location_id") -> ToolroomLocation:
    loc = ToolroomLocation.objects.filter(pk=uuid_of(location_id, field=field)).first()
    if loc is None:
        raise NotFound()
    if loc.status != LocationStatus.ACTIVE:
        refuse(Reason.LOCATION_INACTIVE, field=field)
    return loc


def _count(value: Any, *, field: str, minimum: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        refuse(Reason.QUANTITY_NOT_POSITIVE if minimum > 0 else Reason.INVALID, field=field)
    return value


def refresh_tool_projection(tool_kind: str, tool_id: uuid.UUID) -> ToolLocationProjection:
    """Recompute the per-tool copy counts / places from the copies (read model; no audit of its own)."""
    rows = list(
        ToolInstance.objects.filter(tool_kind=tool_kind, tool_id=tool_id).values("condition", "location_id")
    )
    by = Counter(r["condition"] for r in rows)
    places = Counter(str(r["location_id"]) for r in rows if r["location_id"] is not None)
    codes = dict(ToolroomLocation.objects.filter(pk__in=list(places)).values_list("pk", "code"))
    locations = [
        {"location_id": loc, "code": codes.get(uuid.UUID(loc), ""), "copies": n}
        for loc, n in sorted(places.items())
    ]
    counts = {
        "copies_total": len(rows),
        "copies_available": by[ToolCondition.AVAILABLE],
        "copies_quarantined": by[ToolCondition.QUARANTINED],
        "copies_issued": by[ToolCondition.ISSUED],
        "copies_under_repair": by[ToolCondition.UNDER_REPAIR],
        "copies_missing": by[ToolCondition.MISSING],
        "copies_scrapped": by[ToolCondition.SCRAPPED],
        "locations": locations,
        "as_of": db_now(),
    }
    proj, created = ToolLocationProjection.objects.select_for_update().get_or_create(
        tool_kind=tool_kind, tool_id=tool_id, defaults=counts
    )
    if not created:
        ToolLocationProjection.objects.filter(pk=proj.pk).update(updated_at=Now(), **counts)
        proj.refresh_from_db()
    return proj


# ------------------------------------------------------------------------------------------------ receipt
def record_receipt(
    caller: Caller,
    fabrication_request_id: uuid.UUID,
    *,
    received_quantity: int,
    location_id: uuid.UUID,
    idempotency_key: uuid.UUID,
    quarantined_quantity: int = 0,
    physical_tags: Sequence[str] | None = None,
    note: str = "",
    request_id: uuid.UUID | None = None,
) -> tuple[ToolReceipt, bool]:
    """Returns ``(receipt, replayed)``."""
    authorize(caller, RECEIPT)
    key = uuid_of(idempotency_key, field="idempotency_key")
    received = _count(received_quantity, field="received_quantity", minimum=1)
    quarantined = _count(quarantined_quantity, field="quarantined_quantity", minimum=0)
    if quarantined > received:
        refuse(Reason.QUARANTINED_EXCEEDS_RECEIVED, field="quarantined_quantity")
    tags: list[str | None] = [None] * received
    if physical_tags is not None:
        if len(physical_tags) != received:
            refuse(Reason.PHYSICAL_TAGS_MISMATCH, field="physical_tags")
        clean = [optional_text(t, max_len=64, field="physical_tags") or None for t in physical_tags]
        given = [t for t in clean if t]
        if len(set(given)) != len(given):
            refuse(Reason.DUPLICATE_ITEM, field="physical_tags")
        tags = list(clean)
    text = optional_text(note, max_len=2000, field="note")

    def same(r: ToolReceipt) -> bool:
        return bool(
            r.fabrication_request_id == fabrication_request_id
            and r.received_quantity == received
            and r.quarantined_quantity == quarantined
        )

    existing = ToolReceipt.objects.filter(idempotency_key=key).first()
    if existing is not None:
        if not same(existing):
            refuse(Reason.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
        return existing, True
    loc = _active_location(location_id)
    out: list[tuple[ToolReceipt, bool]] = []
    with unit_of_work_or_nothing(caller.context(request_id)) as uow:
        req = lock(ToolFabricationRequest, fabrication_request_id)
        again = ToolReceipt.objects.filter(idempotency_key=key).first()
        if again is not None:
            if not same(again):
                refuse(Reason.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
            out.append((again, True))
            raise NothingToDo()
        if req.status not in RECEIVABLE:
            refuse(
                Reason.STATE_NOT_ALLOWED,
                field="fabrication_request_id",
                detail=f"nothing to receive ({req.status})",
            )
        already = (
            ToolReceipt.objects.filter(fabrication_request=req).aggregate(n=Sum("received_quantity"))["n"]
            or 0
        )
        if already + received > req.quantity:
            refuse(
                Reason.RECEIPT_EXCEEDS_REQUEST,
                field="received_quantity",
                detail=f"{already} of {req.quantity} already received",
            )
        tool = {f: getattr(req, f) for f in _TOOL_FIELDS}
        with db_rules():
            receipt = ToolReceipt.objects.create(
                fabrication_request=req,
                received_quantity=received,
                quarantined_quantity=quarantined,
                location=loc,
                note=text,
                idempotency_key=key,
                received_by_id=caller.user_id,
                **tool,
            )
            for i in range(received):
                condition = ToolCondition.QUARANTINED if i < quarantined else ToolCondition.AVAILABLE
                inst = ToolInstance.objects.create(
                    receipt=receipt,
                    received_condition=condition,
                    condition=condition,
                    location=loc,
                    physical_tag=tags[i],
                    created_by_id=caller.user_id,
                    updated_by_id=caller.user_id,
                    **tool,
                )
                mv = ToolMovement.objects.create(
                    instance=inst,
                    seq=1,
                    movement_kind=MovementKind.RECEIVE,
                    to_condition=condition,
                    to_location=loc,
                    idempotency_key=uuid.uuid5(key, f"receive:{i}"),
                    recorded_by_id=caller.user_id,
                )
                ToolInstance.objects.filter(pk=inst.pk).update(last_movement=mv)
        total = already + received
        target = FabricationStatus.RECEIVED if total == req.quantity else FabricationStatus.PARTIALLY_RECEIVED
        before = req.status
        if target != req.status:
            edge(machines.FABRICATION, req.status, target)
        with db_rules():
            ToolFabricationRequest.objects.filter(pk=req.pk).update(
                status=target,
                received_quantity=req.received_quantity + received - quarantined,
                quarantined_quantity=req.quarantined_quantity + quarantined,
                updated_by_id=caller.user_id,
            )
        req.refresh_from_db()
        record(
            uow,
            action="toolroom.receipt.post",
            resource_type="toolroom.receipt",
            obj=receipt,
            event="toolroom.receipt.posted",
            payload={
                "id": str(receipt.pk),
                "fabrication_request_id": str(req.pk),
                "tool_kind": receipt.tool_kind,
                "tool_id": str(receipt.tool_id),
                "received_quantity": received,
                "quarantined_quantity": quarantined,
            },
            after={"received_quantity": received, "quarantined_quantity": quarantined},
            scope={"location_code": loc.code},
        )
        record(
            uow,
            action="toolroom.receipt.request_progress",
            resource_type="engineering.tool_fabrication",
            obj=req,
            event="engineering.tool_fabrication.received",
            payload={
                "id": str(req.pk),
                "request_no": req.request_no,
                "tool_kind": req.tool_kind,
                "tool_id": str(req.tool_id),
                "status": req.status,
            },
            before={"status": before},
            after={
                "status": req.status,
                "received_quantity": req.received_quantity,
                "quarantined_quantity": req.quarantined_quantity,
            },
        )
        refresh_tool_projection(req.tool_kind, req.tool_id)
        out.append((receipt, False))
    return out[0]


# ---------------------------------------------------------------------------------------------- movements
def _movement_replay(key: uuid.UUID, instance_id: uuid.UUID, kind: str) -> ToolMovement | None:
    m = ToolMovement.objects.filter(idempotency_key=key).first()
    if m is not None and (m.instance_id != instance_id or m.movement_kind != kind):
        refuse(Reason.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
    return m


def _apply(
    uow: UnitOfWork,
    caller: Caller,
    inst: ToolInstance,
    *,
    kind: str,
    to_condition: str,
    to_location: ToolroomLocation | None,
    key: uuid.UUID,
    reason: str = "",
    serial: Serial | None = None,
    inspection: ToolInspection | None = None,
) -> ToolMovement:
    if to_condition != inst.condition:
        edge(machines.INSTANCE, inst.condition, to_condition, field="condition")
    last = ToolMovement.objects.filter(instance=inst).aggregate(m=Max("seq"))["m"] or 0
    before = {"condition": inst.condition, "location_id": str(inst.location_id) if inst.location_id else None}
    with db_rules():
        mv = ToolMovement.objects.create(
            instance=inst,
            seq=last + 1,
            movement_kind=kind,
            from_condition=inst.condition,
            to_condition=to_condition,
            from_location_id=inst.location_id,
            to_location=to_location,
            serial=serial,
            inspection=inspection,
            reason=reason,
            idempotency_key=key,
            recorded_by_id=caller.user_id,
        )
        ToolInstance.objects.filter(pk=inst.pk).update(
            condition=to_condition,
            location=to_location,
            issued_to_serial=serial if to_condition == ToolCondition.ISSUED else None,
            last_movement=mv,
            updated_by_id=caller.user_id,
        )
    inst.refresh_from_db()
    record(
        uow,
        action=f"toolroom.instance.{kind.lower()}",
        resource_type="toolroom.instance",
        obj=inst,
        event="toolroom.instance.moved",
        payload={
            "id": str(inst.pk),
            "tool_kind": inst.tool_kind,
            "tool_id": str(inst.tool_id),
            "movement_kind": kind,
            "seq": mv.seq,
            "condition": inst.condition,
        },
        before=before,
        after={
            "condition": inst.condition,
            "location_id": str(inst.location_id) if inst.location_id else None,
        },
        reason=reason,
    )
    refresh_tool_projection(inst.tool_kind, inst.tool_id)
    return mv


def move_instance(
    caller: Caller,
    instance_id: uuid.UUID,
    *,
    movement_kind: str,
    idempotency_key: uuid.UUID,
    to_location_id: uuid.UUID | None = None,
    serial_id: uuid.UUID | None = None,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> tuple[ToolMovement, bool]:
    """MOVE / ISSUE / RETURN by the toolroom keeper. Returns ``(movement, replayed)``."""
    authorize(caller, MOVE)
    key = uuid_of(idempotency_key, field="idempotency_key")
    if movement_kind not in (MovementKind.MOVE, MovementKind.ISSUE, MovementKind.RETURN):
        refuse(Reason.MOVEMENT_KIND_INVALID, field="movement_kind")
    text = optional_text(reason, max_len=1000, field="reason")
    replay = _movement_replay(key, instance_id, movement_kind)
    if replay is not None:
        return replay, True
    loc = None
    serial = None
    if movement_kind == MovementKind.ISSUE:
        if to_location_id is not None:
            refuse(Reason.LOCATION_NOT_ALLOWED, field="to_location_id")
        if serial_id is None:
            refuse(Reason.SERIAL_REQUIRED, field="serial_id")
        serial = Serial.objects.filter(pk=serial_id).first()
        if serial is None:
            raise NotFound()
    else:
        if to_location_id is None:
            refuse(Reason.LOCATION_REQUIRED, field="to_location_id")
        loc = _active_location(to_location_id, field="to_location_id")
    out: list[tuple[ToolMovement, bool]] = []
    with unit_of_work_or_nothing(caller.context(request_id)) as uow:
        inst = lock(ToolInstance, instance_id)
        again = _movement_replay(key, instance_id, movement_kind)
        if again is not None:
            out.append((again, True))
            raise NothingToDo()
        if movement_kind == MovementKind.MOVE:
            if inst.condition not in (
                ToolCondition.AVAILABLE,
                ToolCondition.QUARANTINED,
                ToolCondition.UNDER_REPAIR,
            ):
                refuse(
                    Reason.STATE_NOT_ALLOWED, field="condition", detail="only a copy in the toolroom is moved"
                )
            if loc is not None and loc.pk == inst.location_id:
                refuse(Reason.INVALID, field="to_location_id", detail="the copy is already there")
            to_condition = inst.condition
        elif movement_kind == MovementKind.ISSUE:
            to_condition = ToolCondition.ISSUED
        else:
            if inst.condition != ToolCondition.ISSUED:
                refuse(Reason.STATE_NOT_ALLOWED, field="condition", detail="only an issued copy is returned")
            to_condition = ToolCondition.AVAILABLE
        mv = _apply(
            uow,
            caller,
            inst,
            kind=movement_kind,
            to_condition=to_condition,
            to_location=loc,
            key=key,
            reason=text,
            serial=serial,
        )
        out.append((mv, False))
    return out[0]


def inspect_instance(
    caller: Caller,
    instance_id: uuid.UUID,
    *,
    result_condition: str,
    reason: str,
    idempotency_key: uuid.UUID,
    location_id: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> tuple[ToolInspection, bool]:
    """A physical inspection: the only way to change the condition (DEC-064, DIE-05). Returns
    ``(inspection, replayed)``."""
    authorize(caller, INSPECT)
    key = uuid_of(idempotency_key, field="idempotency_key")
    if result_condition not in _INSPECTION_RESULTS:
        refuse(Reason.CONDITION_INVALID, field="result_condition")
    text = reason_text(reason)
    needs_place = result_condition in (ToolCondition.AVAILABLE, ToolCondition.UNDER_REPAIR)
    loc = None
    if needs_place:
        if location_id is None:
            refuse(Reason.LOCATION_REQUIRED, field="location_id")
        loc = _active_location(location_id)
    elif location_id is not None:
        refuse(Reason.LOCATION_NOT_ALLOWED, field="location_id")

    def replay() -> ToolInspection | None:
        i = ToolInspection.objects.filter(idempotency_key=key).first()
        if i is not None and (i.instance_id != instance_id or i.result_condition != result_condition):
            refuse(Reason.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
        return i

    first = replay()
    if first is not None:
        return first, True
    out: list[tuple[ToolInspection, bool]] = []
    with unit_of_work_or_nothing(caller.context(request_id)) as uow:
        inst = lock(ToolInstance, instance_id)
        again = replay()
        if again is not None:
            out.append((again, True))
            raise NothingToDo()
        if result_condition != inst.condition and not machines.INSTANCE.can(inst.condition, result_condition):
            refuse(Reason.STATE_NOT_ALLOWED, field="result_condition")
        with db_rules():
            isp = ToolInspection.objects.create(
                instance=inst,
                result_condition=result_condition,
                location=loc,
                reason=text,
                idempotency_key=key,
                inspected_by_id=caller.user_id,
            )
        _apply(
            uow,
            caller,
            inst,
            kind=MovementKind.INSPECTION,
            to_condition=result_condition,
            to_location=loc,
            key=uuid.uuid5(key, "inspection"),
            reason=text,
            inspection=isp,
        )
        out.append((isp, False))
    return out[0]
