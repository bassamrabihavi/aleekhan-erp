"""The factory's own lists: reasons and stations (07.3 part B). Both start empty; nothing is proposed here.

A supervisor proposes a reason, the production manager approves it - another person (DEC-119 (a))."""

from __future__ import annotations

import re
import uuid
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import NothingToDo, UnitOfWork
from platform_core.engineering.opc_models import OperationTemplate

from .batches import active_line
from .models import ProductionReasonCode, ProductionStation, ReasonKind, StationOperation
from .p7common import (
    authorize,
    changing,
    check_version,
    edge7,
    has_action,
    ids,
    line_scope,
    not_same,
    policy_in_force,
    reason7,
    record7,
    text7,
    uuid7,
    uuids7,
)
from .refusals import R7, refuse

REASONS: Final = "production.reason_code.manage"
APPROVE: Final = "production.reason_code.approve"
STATIONS: Final = "production.station.manage"
_CODE: Final = re.compile(r"[A-Z][A-Z0-9_-]{1,39}")


def _code(value: Any) -> str:
    if not isinstance(value, str) or not _CODE.fullmatch(value):
        refuse(R7.INVALID, field="code")
    return value


def _title(value: Any) -> str:
    return text7(value, field="title_fa", max_len=200, required=True)


# ------------------------------------------------------------------------------------------- reasons
def _reason_event(
    uow: UnitOfWork, r: ProductionReasonCode, verb: str, event: str, before: str = "", reason: str = ""
) -> None:
    r.refresh_from_db()
    record7(
        uow,
        "production.reason_code",
        verb,
        event,
        r,
        {"reason_code_id": r.pk, "kind": r.kind},
        before={"status": before} if before else None,
        after={"status": r.status, "code": r.code},
        reason=reason,
    )


def propose_reason_code(
    caller: Caller,
    *,
    kind: Any,
    code: Any,
    title_fa: Any,
    outside_operator_control: Any,
    needs_machine: Any,
    request_id: uuid.UUID | None = None,
) -> ProductionReasonCode:
    """One list for the whole factory, so any supervisor proposes (no line to check)."""
    has_action(caller, REASONS)
    if kind not in {str(k) for k in ReasonKind}:
        refuse(R7.INVALID, field="kind")
    for name, value in (
        ("outside_operator_control", outside_operator_control),
        ("needs_machine", needs_machine),
    ):
        if not isinstance(value, bool):
            refuse(R7.INVALID, field=name)
    if needs_machine and kind != "LINE_STOP":
        refuse(R7.INVALID, field="needs_machine", detail="only the stop of a line names a machine")
    wanted, title = _code(code), _title(title_fa)
    with changing(caller, None, lambda: has_action(caller, REASONS), request_id) as uow:
        if ProductionReasonCode.objects.filter(kind=kind, code=wanted).exists():
            refuse(R7.CODE_ALREADY_USED, field="code")
        row = ProductionReasonCode.objects.create(
            kind=kind,
            code=wanted,
            title_fa=title,
            outside_operator_control=outside_operator_control,
            needs_machine=needs_machine,
            proposed_by_id=caller.user_id,
            created_by_id=caller.user_id,
        )
        _reason_event(uow, row, "propose", "proposed")
    return row


def approve_reason_code(
    caller: Caller, reason_code_id: Any, *, expected_version: int, request_id: uuid.UUID | None = None
) -> ProductionReasonCode:
    authorize(caller, APPROVE)  # factory-wide, with fresh MFA
    row = ProductionReasonCode.objects.filter(pk=uuid7(reason_code_id, field="reason_code_id")).first()
    if row is None:
        raise NotFound()
    with changing(caller, None, lambda: authorize(caller, APPROVE), request_id) as uow:
        policy_in_force().require("DEC-119")
        row.refresh_from_db()
        check_version(row, expected_version)
        edge7("production_reason_code", row.status, "ACTIVE")
        not_same(caller, row.proposed_by_id, R7.APPROVER_IS_REQUESTER)
        ProductionReasonCode.objects.filter(pk=row.pk).update(
            status="ACTIVE",
            approved_by_id=caller.user_id,
            approved_at=Now(),
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        _reason_event(uow, row, "approve", "approved", "PROPOSED")
    return row


def retire_reason_code(
    caller: Caller,
    reason_code_id: Any,
    *,
    reason: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> ProductionReasonCode:
    """No new record uses it; the old ones keep it."""
    has_action(caller, REASONS)
    why = reason7(reason)
    row = ProductionReasonCode.objects.filter(pk=uuid7(reason_code_id, field="reason_code_id")).first()
    if row is None:
        raise NotFound()
    with changing(caller, None, lambda: has_action(caller, REASONS), request_id) as uow:
        row.refresh_from_db()
        check_version(row, expected_version)
        before = row.status
        edge7("production_reason_code", before, "RETIRED")
        ProductionReasonCode.objects.filter(pk=row.pk).update(
            status="RETIRED", updated_by_id=caller.user_id, updated_at=Now()
        )
        _reason_event(uow, row, "retire", "retired", before, why)
    return row


# ------------------------------------------------------------------------------------------- stations
def _templates(values: Any) -> set[uuid.UUID]:
    wanted = set(uuids7(values, field="operation_template_ids", required=False))
    if OperationTemplate.objects.filter(pk__in=wanted).count() != len(wanted):
        refuse(R7.INVALID, field="operation_template_ids", detail="no such operation template")
    return wanted


def _facts(s: ProductionStation) -> dict[str, Any]:
    kinds = StationOperation.objects.filter(station=s).values_list("operation_template_id", flat=True)
    return {"title_fa": s.title_fa, "status": s.status, "operation_template_ids": sorted(ids(list(kinds)))}


def _station_event(uow: UnitOfWork, s: ProductionStation, verb: str, event: str, before: Any = None) -> None:
    s.refresh_from_db()
    payload = {"station_id": s.pk, "line_id": s.line_id}
    record7(uow, "production.station", verb, event, s, payload, before=before, after=_facts(s))


def create_station(
    caller: Caller,
    *,
    line_id: Any,
    code: Any,
    title_fa: Any,
    operation_template_ids: Any = (),
    request_id: uuid.UUID | None = None,
) -> ProductionStation:
    has_action(caller, STATIONS)
    wanted = uuid7(line_id, field="line_id")

    def may() -> None:
        authorize(caller, STATIONS, line_scope(wanted))

    may()
    line, name, title = active_line(wanted), _code(code), _title(title_fa)
    kinds = _templates(operation_template_ids)
    with changing(caller, None, may, request_id) as uow:
        if ProductionStation.objects.filter(line=line, code=name).exists():
            refuse(R7.CODE_ALREADY_USED, field="code")
        row = ProductionStation.objects.create(
            line=line, code=name, title_fa=title, created_by_id=caller.user_id
        )
        StationOperation.objects.bulk_create(
            StationOperation(station=row, operation_template_id=k) for k in kinds
        )
        _station_event(uow, row, "create", "created")
    return row


def update_station(
    caller: Caller,
    station_id: Any,
    *,
    expected_version: int,
    title_fa: Any = None,
    status: Any = None,
    operation_template_ids: Any = None,
    request_id: uuid.UUID | None = None,
) -> ProductionStation:
    """What is None stays. Line and code never change: records name the station."""
    has_action(caller, STATIONS)
    row = ProductionStation.objects.filter(pk=uuid7(station_id, field="station_id")).first()
    if row is None:
        raise NotFound()

    def may() -> None:
        authorize(caller, STATIONS, line_scope(row.line_id))

    may()
    title = None if title_fa is None else _title(title_fa)
    if status is not None and status not in ("ACTIVE", "INACTIVE"):
        refuse(R7.INVALID, field="status")
    kinds = None if operation_template_ids is None else _templates(operation_template_ids)
    with changing(caller, None, may, request_id) as uow:
        row.refresh_from_db()
        check_version(row, expected_version)
        before = _facts(row)
        new = {"title_fa": title or row.title_fa, "status": status or row.status}
        same = kinds is None or sorted(ids(list(kinds))) == before["operation_template_ids"]
        if same and all(before[k] == v for k, v in new.items()):
            raise NothingToDo
        if kinds is not None and not same:
            mine = StationOperation.objects.filter(station=row)
            have = set(mine.values_list("operation_template_id", flat=True))
            mine.filter(operation_template_id__in=have - kinds).delete()
            StationOperation.objects.bulk_create(
                StationOperation(station=row, operation_template_id=k) for k in kinds - have
            )
        ProductionStation.objects.filter(pk=row.pk).update(
            **new, updated_by_id=caller.user_id, updated_at=Now()
        )
        _station_event(uow, row, "update", "updated", before)
    return row
