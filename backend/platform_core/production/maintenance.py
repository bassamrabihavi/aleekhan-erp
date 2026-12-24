"""Repair and service orders, spare part needs, measuring instruments and their calibration (page 51; 07.4,
DEC-124 (a) APPROVED 2026-12-24): the maintenance officer writes, Quality only reads the instruments.

* An order is work on one machine. It neither stops nor releases the machine: that stays with
  ``maintenance_downtime`` (PHASE_05, ``releaseMachineToProduction``).
* A spare part need is a need only: nothing is reserved, bought or taken from stock.
* The state of an instrument is computed from its records (:mod:`.calibration`). The end of the validity is
  typed from the certificate; the system knows no interval and proposes none.
* A calibration is recorded without its certificate, which is shown as missing; the officer brings the file
  later (:func:`attach_certificate`, N7-13b, employer 2026-12-24 11:33:38 UTC). It goes through the document
  pipeline as a new document of that calibration. The officer needs and gets no right on documents: he
  reads, lists, downloads and changes none, not even this one.
* The commands that add a record carry a permanent key (:class:`~.models.MaintenancePosting`, P07-INV-05);
  those that end an order take its version.

ASSUMPTIONS of ours, the stricter reading, listed for the employer in the report of 07.4: no order for a
retired machine, no planned day in the past, an order ends neither before it was opened nor ahead of time, a
calibration is recorded on its day or later, a given certificate is a document that passed the virus scan. An
attached certificate is a document of class S2 and is not replaced; only after a rejected scan comes another.
"""

from __future__ import annotations

import datetime as dt
import re
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Any, Final

from django.db import models
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.documents import service as documents
from platform_core.documents.models import DocumentRevision, ScanStatus
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import NothingToDo, UnitOfWork, unit_of_work_or_nothing
from platform_core.maintenance.models import Downtime, Machine
from platform_core.material.models import MaterialItem, MaterialUom
from platform_core.planning.calendar_windows import local_day

from .calibration import Calibration
from .models import (
    CalibrationCertificate,
    CalibrationRecord,
    MaintenanceCommand,
    MaintenanceOrder,
    MaintenanceOrderKind,
    MaintenancePosting,
    MeasuringInstrument,
    SparePartNeed,
)
from .p7common import (
    authorize,
    aware7,
    changing,
    check_version,
    db_guard,
    digest,
    doc_number,
    edge7,
    has_action,
    key7,
    line_scope,
    lock,
    policy_in_force,
    reason7,
    record7,
    text7,
    uuid7,
)
from .refusals import R7, refuse

ORDERS: Final = "maintenance.order.manage"
INSTRUMENTS: Final = "maintenance.instrument.manage"
MAX_NEEDS: Final = 100  # as many as the answer of the order shows; technical, not a rule of the factory
_QTY: Final = re.compile(r"[0-9]{1,18}(\.[0-9]{1,6})?")


# ------------------------------------------------------------------------------------------- helpers
def _once[M: models.Model](
    caller: Caller,
    *,
    command: MaintenanceCommand,
    model: type[M],
    key: Any,
    content: Mapping[str, Any],
    may: Callable[[], None],
    act: Callable[[UnitOfWork], M],
    request_id: uuid.UUID | None,
) -> M:
    """One record per permanent key, as ``p7common.once`` for the commands of a work order. What depends on
    the time of the call is judged inside ``act``, so a repetition on a later day still finds its record."""
    may()
    posting_key, wanted = key7(key), digest(caller, command, content)
    result: list[M] = []
    with unit_of_work_or_nothing(caller.context(request_id)) as uow, db_guard():
        may()
        policy_in_force().require("DEC-124")
        first = MaintenancePosting.objects.filter(posting_key=posting_key).first()
        if first is not None:
            if first.content_hash != wanted:
                refuse(R7.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
            result.append(model._default_manager.get(pk=first.record_id))
            raise NothingToDo
        row = act(uow)
        MaintenancePosting.objects.create(
            posting_key=posting_key,
            command=command,
            content_hash=wanted,
            record_id=row.pk,
            recorded_by_id=caller.user_id,
        )
        result.append(row)
    return result[0]


def _on_machine(caller: Caller, machine_id: uuid.UUID) -> None:
    """The machine belongs to its home line; one without a line is seen factory-wide only. An unknown machine
    answers like one of another line: 404."""
    has_action(caller, ORDERS)
    machine = Machine.objects.filter(pk=machine_id).only("home_line_id").first()
    if machine is None:
        raise NotFound()
    authorize(caller, ORDERS, line_scope(machine.home_line_id))


def _order(caller: Caller, maintenance_order_id: Any) -> MaintenanceOrder:
    has_action(caller, ORDERS)
    pk = uuid7(maintenance_order_id, field="maintenance_order_id")
    row = MaintenanceOrder.objects.filter(pk=pk).first()
    if row is None:
        raise NotFound()
    _on_machine(caller, row.machine_id)
    return row


def _day(value: Any, *, field: str) -> dt.date:
    if value is None:
        refuse(R7.REQUIRED, field=field)
    if not isinstance(value, dt.date) or isinstance(value, dt.datetime):
        refuse(R7.INVALID, field=field, detail="a day without a time")
    return value


def _order_event(
    uow: UnitOfWork, o: MaintenanceOrder, verb: str, event: str, before: str = "", reason: str = ""
) -> None:
    o.refresh_from_db()
    record7(
        uow,
        "maintenance.order",
        verb,
        event,
        o,
        {"maintenance_order_id": o.pk, "machine_id": o.machine_id, "kind": o.kind},
        before={"status": before} if before else None,
        after={"status": o.status},
        reason=reason,
    )


# ------------------------------------------------------------------------------------------- orders
def open_maintenance_order(
    caller: Caller,
    *,
    machine_id: Any,
    kind: Any,
    description: Any,
    idempotency_key: Any,
    machine_downtime_id: Any = None,
    due_on: Any = None,
    request_id: uuid.UUID | None = None,
) -> MaintenanceOrder:
    """``due_on``: the planned day, or none; a missing one is shown as missing."""
    has_action(caller, ORDERS)
    wanted = uuid7(machine_id, field="machine_id")
    if kind not in set(MaintenanceOrderKind):
        refuse(R7.INVALID, field="kind")
    text = reason7(description, field="description", max_len=1000)
    stop = None if machine_downtime_id is None else uuid7(machine_downtime_id, field="machine_downtime_id")
    due = None if due_on is None else _day(due_on, field="due_on")

    def act(uow: UnitOfWork) -> MaintenanceOrder:
        machine = lock(Machine, wanted)
        if machine.status == "RETIRED":
            refuse(R7.STATE_NOT_ALLOWED, field="machine_id", detail="the machine is retired")
        stops = Downtime.objects.filter(machine=machine).exclude(status="CANCELLED")
        if stop is not None and not stops.filter(pk=stop).exists():
            refuse(R7.INVALID, field="machine_downtime_id", detail="no such stop of this machine")
        if due is not None and due < local_day(db_now()):
            refuse(R7.INVALID, field="due_on", detail="the planned day is over")
        row = MaintenanceOrder.objects.create(
            order_no=doc_number("MO"),
            machine=machine,
            kind=kind,
            machine_downtime_id=stop,
            due_on=due,
            description=text,
            opened_by_id=caller.user_id,
            created_by_id=caller.user_id,
        )
        _order_event(uow, row, "open", "opened")
        return row

    return _once(
        caller,
        command=MaintenanceCommand.OPEN_ORDER,
        model=MaintenanceOrder,
        key=idempotency_key,
        content={
            "machine_id": str(wanted),
            "kind": str(kind),
            "description": text,
            "machine_downtime_id": str(stop),
            "due_on": str(due),
        },
        may=lambda: _on_machine(caller, wanted),
        act=act,
        request_id=request_id,
    )


def _quantity(value: Any) -> Decimal:
    if not isinstance(value, str) or not _QTY.fullmatch(value) or Decimal(value) == 0:
        refuse(R7.INVALID, field="qty", detail="decimal text above zero, at most 18 + 6 digits")
    return Decimal(value)


def _unit(code: str, material_id: uuid.UUID | None) -> None:
    """A unit in use; for a listed material its own stock unit, nothing is converted."""
    if not MaterialUom.objects.filter(pk=code, status="ACTIVE").exists():
        refuse(R7.INVALID, field="uom", detail="no such unit in use")
    if material_id is None:
        return
    material = MaterialItem.objects.filter(
        pk=material_id, status__in=("ACTIVE", "IMPORTED_UNVERIFIED")
    ).first()
    if material is None:
        refuse(R7.INVALID, field="material_id", detail="no such material in use")
    if material.base_uom_id != code:
        refuse(R7.UOM_MISMATCH, field="uom", detail="the need counts in the stock unit of the material")


def add_spare_part_need(
    caller: Caller,
    maintenance_order_id: Any,
    *,
    description: Any,
    qty: Any,
    uom: Any,
    idempotency_key: Any,
    material_id: Any = None,
    request_id: uuid.UUID | None = None,
) -> MaintenanceOrder:
    """Returns the order. Its version rises, so nobody ends an order without having seen this need."""
    order = _order(caller, maintenance_order_id)
    text = text7(description, field="description", max_len=300, required=True)
    amount, unit = _quantity(qty), text7(uom, field="uom", max_len=16, required=True)
    material = None if material_id is None else uuid7(material_id, field="material_id")

    def act(uow: UnitOfWork) -> SparePartNeed:
        o = lock(MaintenanceOrder, order.pk)
        if o.status != "OPEN":
            refuse(R7.STATE_NOT_ALLOWED, field="status", detail="the maintenance order has ended")
        if SparePartNeed.objects.filter(maintenance_order=o).count() >= MAX_NEEDS:
            refuse(R7.STATE_NOT_ALLOWED, field="spare_parts", detail=f"at most {MAX_NEEDS} needs")
        _unit(unit, material)
        need = SparePartNeed.objects.create(
            maintenance_order=o,
            material_id=material,
            description=text,
            qty=amount,
            uom_id=unit,
            created_by_id=caller.user_id,
        )
        MaintenanceOrder.objects.filter(pk=o.pk).update(updated_by_id=caller.user_id, updated_at=Now())
        need.refresh_from_db()
        record7(
            uow,
            "maintenance.spare_part_need",
            "add",
            "added",
            need,
            {"spare_part_need_id": need.pk, "maintenance_order_id": o.pk},
            after={"material_id": str(material) if material else None},
        )
        return need

    _once(
        caller,
        command=MaintenanceCommand.ADD_SPARE_PART_NEED,
        model=SparePartNeed,
        key=idempotency_key,
        content={
            "maintenance_order_id": str(order.pk),
            "description": text,
            "qty": f"{amount:.6f}",
            "uom": unit,
            "material_id": str(material),
        },
        may=lambda: _on_machine(caller, order.machine_id),
        act=act,
        request_id=request_id,
    )
    return MaintenanceOrder.objects.get(pk=order.pk)


def _end(
    caller: Caller,
    maintenance_order_id: Any,
    state: str,
    *,
    at: Callable[[MaintenanceOrder], dt.datetime],
    note: str,
    expected_version: int,
    verb: str,
    event: str,
    reason: str = "",
    request_id: uuid.UUID | None,
) -> MaintenanceOrder:
    row = _order(caller, maintenance_order_id)
    with changing(caller, None, lambda: _on_machine(caller, row.machine_id), request_id) as uow:
        policy_in_force().require("DEC-124")
        row = lock(MaintenanceOrder, row.pk)
        check_version(row, expected_version)
        edge7("maintenance_order", row.status, state)
        MaintenanceOrder.objects.filter(pk=row.pk).update(
            status=state,
            closed_by_id=caller.user_id,
            closed_at=at(row),
            result_note=note,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        _order_event(uow, row, verb, event, "OPEN", reason)
    return row


def complete_maintenance_order(
    caller: Caller,
    maintenance_order_id: Any,
    *,
    result_note: Any,
    expected_version: int,
    completed_at: Any = None,
    request_id: uuid.UUID | None = None,
) -> MaintenanceOrder:
    """``completed_at`` ``None``: now, by the clock of the server. The machine is not released by this."""
    has_action(caller, ORDERS)
    note = reason7(result_note, field="result_note", max_len=1000)
    given = None if completed_at is None else aware7(completed_at, field="completed_at")

    def at(order: MaintenanceOrder) -> dt.datetime:
        now = db_now()
        if given is not None and not order.created_at <= given <= now:
            refuse(
                R7.INVALID, field="completed_at", detail="not before the order was opened, not ahead of time"
            )
        return given or now

    return _end(
        caller,
        maintenance_order_id,
        "DONE",
        at=at,
        note=note,
        expected_version=expected_version,
        verb="complete",
        event="completed",
        request_id=request_id,
    )


def cancel_maintenance_order(
    caller: Caller,
    maintenance_order_id: Any,
    *,
    reason: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> MaintenanceOrder:
    """Its needs stay readable with it; a need of an ended order is wanted no longer."""
    has_action(caller, ORDERS)
    why = reason7(reason)
    return _end(
        caller,
        maintenance_order_id,
        "CANCELLED",
        at=lambda _order: db_now(),
        note=why,
        expected_version=expected_version,
        verb="cancel",
        event="cancelled",
        reason=why,
        request_id=request_id,
    )


# ------------------------------------------------------------------------------------------- instruments
def register_measuring_instrument(
    caller: Caller,
    *,
    instrument_no: Any,
    title_fa: Any,
    idempotency_key: Any,
    request_id: uuid.UUID | None = None,
) -> MeasuringInstrument:
    """An instrument belongs to no line. Without a calibration it is NEVER_CALIBRATED: not to be used."""
    has_action(caller, INSTRUMENTS)
    number = text7(instrument_no, field="instrument_no", max_len=32, required=True)
    title = text7(title_fa, field="title_fa", max_len=200, required=True)

    def act(uow: UnitOfWork) -> MeasuringInstrument:
        if MeasuringInstrument.objects.filter(instrument_no=number).exists():
            refuse(R7.CODE_ALREADY_USED, field="instrument_no")
        row = MeasuringInstrument.objects.create(
            instrument_no=number, title_fa=title, created_by_id=caller.user_id
        )
        row.refresh_from_db()
        record7(
            uow,
            "maintenance.instrument",
            "register",
            "registered",
            row,
            {"instrument_id": row.pk},
            after={"status": row.status},
        )
        return row

    return _once(
        caller,
        command=MaintenanceCommand.REGISTER_INSTRUMENT,
        model=MeasuringInstrument,
        key=idempotency_key,
        content={"instrument_no": number, "title_fa": title},
        may=lambda: authorize(caller, INSTRUMENTS),
        act=act,
        request_id=request_id,
    )


def _certificate(value: Any) -> uuid.UUID | None:
    """No certificate is shown as missing; a given one is a document revision that passed the virus scan."""
    if value is None:
        return None
    pk = uuid7(value, field="certificate_document_revision_id")
    if not DocumentRevision.objects.filter(pk=pk, scan_status=ScanStatus.CLEAN).exists():
        refuse(R7.INVALID, field="certificate_document_revision_id", detail="no such clean document revision")
    return pk


def record_calibration(
    caller: Caller,
    instrument_id: Any,
    *,
    calibrated_on: Any,
    result: Any,
    idempotency_key: Any,
    valid_until: Any = None,
    certificate_document_revision_id: Any = None,
    request_id: uuid.UUID | None = None,
) -> CalibrationRecord:
    """Append-only. A FAIL ends only with a PASS of a later day (:mod:`.calibration`)."""
    has_action(caller, INSTRUMENTS)
    tool = uuid7(instrument_id, field="instrument_id")
    if not MeasuringInstrument.objects.filter(pk=tool).exists():
        authorize(caller, INSTRUMENTS)
        raise NotFound()
    day = _day(calibrated_on, field="calibrated_on")
    until = None if valid_until is None else _day(valid_until, field="valid_until")
    if result not in ("PASS", "FAIL"):
        refuse(R7.INVALID, field="result")
    Calibration(day, result == "PASS", until)  # refuses a PASS without its end, a FAIL with one

    def act(uow: UnitOfWork) -> CalibrationRecord:
        if lock(MeasuringInstrument, tool).status != "ACTIVE":
            refuse(R7.STATE_NOT_ALLOWED, field="instrument_id", detail="the instrument is retired")
        if day > local_day(db_now()):
            refuse(R7.INVALID, field="calibrated_on", detail="the day is still to come")
        row = CalibrationRecord.objects.create(
            instrument_id=tool,
            calibrated_on=day,
            valid_until=until,
            certificate_document_revision_id=_certificate(certificate_document_revision_id),
            result=result,
            recorded_by_id=caller.user_id,
        )
        record7(
            uow,
            "maintenance.calibration",
            "record",
            "recorded",
            row,
            {"calibration_record_id": row.pk, "instrument_id": tool, "result": result},
            after={
                "calibrated_on": day.isoformat(),
                "valid_until": until.isoformat() if until else None,
                "has_certificate": row.certificate_document_revision_id is not None,
            },
        )
        return row

    return _once(
        caller,
        command=MaintenanceCommand.RECORD_CALIBRATION,
        model=CalibrationRecord,
        key=idempotency_key,
        content={
            "instrument_id": str(tool),
            "calibrated_on": day.isoformat(),
            "valid_until": str(until),
            "certificate": str(certificate_document_revision_id),
            "result": result,
        },
        may=lambda: authorize(caller, INSTRUMENTS),
        act=act,
        request_id=request_id,
    )


def attach_certificate(
    caller: Caller,
    instrument_id: Any,
    calibration_record_id: Any,
    *,
    filename: str,
    data: bytes,
    idempotency_key: Any,
    request_id: uuid.UUID | None = None,
) -> CalibrationRecord:
    """The certificate of a calibration that has none. The record stays as written; the warning ends when the
    virus scan has passed. Also for a retired instrument: the paper belongs to the past calibration."""
    authorize(caller, INSTRUMENTS)  # before a byte is looked at
    tool = uuid7(instrument_id, field="instrument_id")
    pk = uuid7(calibration_record_id, field="calibration_record_id")
    record = CalibrationRecord.objects.select_related("instrument").filter(pk=pk, instrument_id=tool).first()
    if record is None:
        raise NotFound()

    with documents.received_file(filename, data) as file:

        def act(uow: UnitOfWork) -> CalibrationCertificate:
            lock(MeasuringInstrument, tool)
            if certificates([record])[pk].state not in (CertificateState.NONE, CertificateState.REJECTED):
                refuse(
                    R7.STATE_NOT_ALLOWED,
                    field="calibration_record_id",
                    detail="the calibration has its certificate",
                )
            revision = documents.add_owned_document(
                uow,
                caller,
                file,
                document_type="calibration_certificate",
                title_fa=f"گواهی کالیبراسیون {record.instrument.instrument_no}",
                sensitivity="S2",
                owner_entity_type="maintenance_calibration",
                owner_entity_id=str(pk),
            )
            row = CalibrationCertificate.objects.create(
                calibration_record_id=pk, document_revision=revision, attached_by_id=caller.user_id
            )
            record7(
                uow,
                "maintenance.calibration_certificate",
                "attach",
                "attached",
                row,
                {"calibration_certificate_id": row.pk, "calibration_record_id": pk, "instrument_id": tool},
                after={"document_revision_id": str(revision.pk), "sha256": file.sha256},
            )
            return row

        _once(
            caller,
            command=MaintenanceCommand.ATTACH_CERTIFICATE,
            model=CalibrationCertificate,
            key=idempotency_key,
            content={
                "calibration_record_id": str(pk),
                "filename": file.name,
                "sha256": file.sha256,
                "size": file.size_bytes,
            },
            may=lambda: authorize(caller, INSTRUMENTS),
            act=act,
            request_id=request_id,
        )
    return record


# ------------------------------------------------------------------------------------------- reads
class CertificateState(StrEnum):
    NONE = "NONE"  # «بدون گواهی»
    CHECKING = "CHECKING"  # uploaded, the virus scan has not passed yet: still without
    REJECTED = "REJECTED"  # the scan refused the file: still without, another file may come
    ATTACHED = "ATTACHED"


@dataclass(frozen=True)
class Certificate:
    state: CertificateState
    document_revision_id: uuid.UUID | None  # only when ATTACHED


def certificates(records: Iterable[CalibrationRecord]) -> dict[uuid.UUID, Certificate]:
    """Of each record: the certificate it was written with, or the one that came later."""
    rows = list(records)
    out = {
        r.pk: Certificate(CertificateState.NONE, None)
        if r.certificate_document_revision_id is None
        else Certificate(CertificateState.ATTACHED, r.certificate_document_revision_id)
        for r in rows
    }
    later = CalibrationCertificate.objects.filter(calibration_record_id__in=[r.pk for r in rows])
    # a rejected file never hides the one that came after it
    for record, revision, scan in later.values_list(
        "calibration_record_id", "document_revision_id", "document_revision__scan_status"
    ):
        if scan == ScanStatus.CLEAN:
            out[record] = Certificate(CertificateState.ATTACHED, revision)
        elif scan != ScanStatus.REJECTED:
            out[record] = Certificate(CertificateState.CHECKING, None)
        elif out[record].state == CertificateState.NONE:
            out[record] = Certificate(CertificateState.REJECTED, None)
    return out


def units_in_use(caller: Caller) -> list[tuple[str, str]]:
    """Code and name of the units a spare part need can be counted in; the rest of the material master (class,
    decimals, conversions, materials) stays closed to the officer."""
    has_action(caller, ORDERS)
    return list(MaterialUom.objects.filter(status="ACTIVE").order_by("pk").values_list("pk", "label_fa"))
