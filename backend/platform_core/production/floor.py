"""Work at the stations: start, pause, resume, close, good units, scrap, rework, handing to Quality and
taking a wrong entry back (07.3 part B, discovery 7.3.2, 7.4 and 8.1).

* An operator works for himself (grant ``own``) and on his own line (``ownline``); starting for other people,
  or with a mate, is a right of the supervisor of the line. Afterwards everybody who takes part may pause,
  close and count.
* A start and every resume read all facts again (``facts``); the engine decides (``start.start_check``).
* Counting needs work that is not closed. It is allowed while the order or the batch is on hold: pieces that
  exist are facts. A caller who counts and closes counts first.
* Reversal follows DEC-117 (a): own entry or line while the shift is OPEN and its day has not ended, then the
  production manager.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Collection, Sequence
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller, RecordScope
from platform_core.engine.context import db_now
from platform_core.engine.errors import FieldError, NotFound
from platform_core.engine.uow import UnitOfWork
from platform_core.engineering.opc_models import OpcOperation
from platform_core.maintenance.models import Machine
from platform_core.product_identity.serials import mark_in_production
from platform_core.workforce.models import MemberStatus, WorkforceMember

from .batches import batch_event, find_operation
from .facts import read_start_facts
from .handed import keeps_handed, within_handed
from .interfaces import reversed_event, rework_opened
from .models import (
    ActivityParticipant,
    BatchOperation,
    Bundle,
    ProductionActivity,
    ProductionPosting,
    ProductionStation,
    QcSubmission,
    QuantityLedgerEntry,
    ReworkOperation,
    ReworkOrder,
)
from .ownline import own_line
from .p7common import (
    active_reason,
    authorize,
    changing,
    check_version,
    edge7,
    has_action,
    ids,
    line_scope,
    once,
    policy_in_force,
    reason7,
    record7,
    text7,
    units_of,
    uuid7,
    uuids7,
)
from .refusals import R7, refuse
from .shiftread import own_turn, shift_of, turn_of
from .start import StartCheck, start_check
from .store import Info, Store
from .transfers import not_on_hold

RECORD: Final = "production.activity.record"
SUBMIT: Final = "production.qc.submit"
REWORK: Final = "production.rework.manage"
REVERSE: Final = "production.ledger.reverse"
_ACT: Final = "production_activity"
_RES: Final = "production.activity"


# ------------------------------------------------------------------------------------------- people and scope
def active_people(wanted: Collection[uuid.UUID]) -> list[WorkforceMember]:
    rows = list(WorkforceMember.objects.filter(pk__in=wanted).order_by("pk"))
    if len(rows) < len(wanted) or any(p.status != MemberStatus.ACTIVE for p in rows):
        refuse(R7.INVALID, field="member_ids", detail="no such active person")
    return rows


def most_people(op: BatchOperation, rework: ReworkOrder | None) -> int:
    """How many people may work on the operation together; rework always takes at least one."""
    most: int = OpcOperation.objects.values_list("max_persons", flat=True).get(pk=op.opc_operation_id)
    return most if rework is None else max(most, 1)


def _members(caller: Caller, member_ids: Any, most: int) -> list[WorkforceMember]:
    """The people named, or the caller himself. An operation without people (waiting time) has none."""
    wanted = uuids7(member_ids, field="member_ids", required=False)
    if not wanted and most == 0:
        return []
    if not wanted:
        rows = list(WorkforceMember.objects.filter(user_id=caller.user_id))
        if not rows:
            refuse(R7.REQUIRED, field="member_ids", detail="the caller is not in the list of people")
        rows = active_people([p.pk for p in rows])
    else:
        rows = active_people(wanted)
    if len(rows) > most:
        refuse(R7.TOO_MANY_PERSONS, field="member_ids", detail="more people than the operation allows")
    return rows


def _start_scope(
    caller: Caller, line_id: uuid.UUID | None, members: Sequence[WorkforceMember]
) -> RecordScope:
    own = len(members) == 1 and members[0].user_id == caller.user_id
    return line_scope(line_id, [caller.user_id] if own else [])


def _activity_scope(activity: ProductionActivity) -> RecordScope:
    people = ActivityParticipant.objects.filter(activity=activity, member__user__isnull=False)
    users = people.values_list("member__user_id", flat=True).distinct()
    return line_scope(activity.batch_operation.line_id, [u for u in users if u is not None])


def find_activity(caller: Caller, activity_id: Any) -> ProductionActivity:
    has_action(caller, RECORD)
    rows = ProductionActivity.objects.select_related("batch_operation__work_batch")
    row = rows.filter(pk=uuid7(activity_id, field="activity_id")).first()
    if row is None:
        raise NotFound()
    authorize(caller, RECORD, _activity_scope(row))
    return row


def _again(caller: Caller, activity: ProductionActivity) -> None:
    """The scope once more, behind the locks: the line may have changed."""
    find_activity(caller, activity.pk)


# ------------------------------------------------------------------------------------------- start
def _refuse_blockers(check: StartCheck) -> None:
    if not check.allowed:
        first, *more = check.blockers
        refuse(first, detail="the work cannot start", extra=tuple(FieldError("", r.value) for r in more))


def _station(station_id: Any, line_id: uuid.UUID) -> ProductionStation | None:
    if station_id is None:
        return None
    row = ProductionStation.objects.filter(pk=uuid7(station_id, field="station_id")).first()
    if row is None or row.status != "ACTIVE":
        refuse(R7.INVALID, field="station_id", detail="no such active station")
    if row.line_id != line_id:
        refuse(R7.STATION_ON_OTHER_LINE, field="station_id")
    return row


def _find_machine(machine_id: Any) -> Machine | None:
    if machine_id is None:
        return None
    row = Machine.objects.filter(pk=uuid7(machine_id, field="machine_id")).first()
    if row is None:
        refuse(R7.INVALID, field="machine_id", detail="no such machine")
    return row


def _open_time(
    activity: ProductionActivity, members: Collection[uuid.UUID], at: dt.datetime, by: uuid.UUID
) -> None:
    for p in members:
        ActivityParticipant.objects.create(activity=activity, member_id=p, from_at=at, created_by_id=by)


def _busy(members: Collection[uuid.UUID]) -> bool:
    """Somebody works at two things at once: allowed, but marked."""
    return ActivityParticipant.objects.filter(member_id__in=members, to_at__isnull=True).exists()


def _event(
    uow: UnitOfWork, a: ProductionActivity, verb: str, event: str, before: str = "", **after: Any
) -> None:
    a.refresh_from_db()
    record7(
        uow,
        _RES,
        verb,
        event,
        a,
        {"activity_id": a.pk, "batch_operation_id": a.batch_operation_id},
        before={"state": before} if before else None,
        after={"state": a.state, **after},
    )


def _start(
    caller: Caller,
    op: BatchOperation,
    *,
    command: str,
    rework: ReworkOrder | None,
    member_ids: Any,
    station_id: Any,
    machine_id: Any,
    idempotency_key: str,
    request_id: uuid.UUID | None,
) -> ProductionActivity:
    # somebody who could not start it for anyone learns nothing about it (the exact scope follows)
    authorize(caller, RECORD, line_scope(op.line_id, [caller.user_id]))
    most = most_people(op, rework)
    members = _members(caller, member_ids, most)
    people = [p.pk for p in members]
    machine = _find_machine(machine_id)

    def may() -> None:
        line = BatchOperation.objects.values_list("line_id", flat=True).get(pk=op.pk)
        authorize(caller, RECORD, _start_scope(caller, line, members))

    def act(uow: UnitOfWork, posting: ProductionPosting) -> ProductionActivity:
        s = Store(op.work_batch.work_order_id)
        i, o = s.place(op.pk)
        s.book._live(i, closed_ok=True)
        row, batch = s.rows[i][o], s.batches[i]
        if row.state == "SKIPPED" or batch.status == "CANCELLED":
            refuse(R7.STATE_NOT_ALLOWED, field="batch_operation_id", detail="this work is not done")
        if row.line_id is None:
            refuse(R7.OPERATION_HAS_NO_LINE, field="batch_operation_id")
        own_line(caller, row.line_id, field="batch_operation_id")
        station = _station(station_id, row.line_id)
        number = None
        if rework is not None:
            number = s.number(s.reworks, rework.pk, field="rework_order_id")
            s.book.start_rework(number)
        facts = read_start_facts(caller, s, row, members=people, machine=machine, rework=number)
        check = start_check(facts, policy_in_force())
        _refuse_blockers(check)
        first = not ProductionActivity.objects.filter(batch_operation__work_batch=batch).exists()
        at = db_now()
        activity = ProductionActivity.objects.create(
            pk=posting.pk,
            batch_operation=row,
            pass_kind="FIRST" if rework is None else "REWORK",
            rework_order=rework,
            station=station,
            machine=machine,
            started_at=at,
            overlap_flag=_busy(people),
            warnings=[str(w) for w in check.warnings],
            created_by_id=caller.user_id,
        )
        _open_time(activity, people, at, caller.user_id)
        s.save_states()
        if first:
            batch_event(uow, batch, "start", "started")
            mark_in_production(uow, batch.serial_id)
        _event(uow, activity, "start", "started", warnings=activity.warnings)
        return activity

    return once(
        caller,
        command=command,
        order_id=op.work_batch.work_order_id,
        key=idempotency_key,
        content={
            "batch_operation_id": str(op.pk),
            "rework_order_id": None if rework is None else str(rework.pk),
            "members": sorted(ids(people)),
            "station_id": None if station_id is None else str(station_id),
            "machine_id": None if machine is None else str(machine.pk),
        },
        may=may,
        act=act,
        again=lambda posting: ProductionActivity.objects.get(pk=posting.pk),
        request_id=request_id,
    )


def start_operation(
    caller: Caller,
    batch_operation_id: Any,
    *,
    idempotency_key: str,
    member_ids: Any = (),
    station_id: Any = None,
    machine_id: Any = None,
    request_id: uuid.UUID | None = None,
) -> ProductionActivity:
    """Work on an operation begins. Nobody overrides a blocker; warnings stay with the work."""
    has_action(caller, RECORD)
    pk = uuid7(batch_operation_id, field="batch_operation_id")
    op = BatchOperation.objects.select_related("work_batch").filter(pk=pk).first()
    if op is None:
        raise NotFound()
    return _start(
        caller,
        op,
        command="startOperation",
        rework=None,
        member_ids=member_ids,
        station_id=station_id,
        machine_id=machine_id,
        idempotency_key=idempotency_key,
        request_id=request_id,
    )


def _find_rework(caller: Caller, action: str, rework_order_id: Any) -> ReworkOrder:
    has_action(caller, action)
    rows = ReworkOrder.objects.select_related("batch_operation__work_batch")
    row = rows.filter(pk=uuid7(rework_order_id, field="rework_order_id")).first()
    if row is None:
        raise NotFound()
    return row


def start_rework_activity(
    caller: Caller,
    rework_order_id: Any,
    *,
    idempotency_key: str,
    member_ids: Any = (),
    station_id: Any = None,
    machine_id: Any = None,
    request_id: uuid.UUID | None = None,
) -> ProductionActivity:
    """Work on units that were sent to rework. Its time is shown apart and earns nothing (DEC-113 (a))."""
    rework = _find_rework(caller, RECORD, rework_order_id)
    return _start(
        caller,
        rework.batch_operation,
        command="startReworkActivity",
        rework=rework,
        member_ids=member_ids,
        station_id=station_id,
        machine_id=machine_id,
        idempotency_key=idempotency_key,
        request_id=request_id,
    )


# --------------------------------------------------------------------------------- pause, resume, close
def _end_time(activity: ProductionActivity, at: dt.datetime, by: uuid.UUID) -> None:
    ActivityParticipant.objects.filter(activity=activity, to_at__isnull=True).update(
        to_at=at, updated_by_id=by, updated_at=Now()
    )


def _set(activity: ProductionActivity, by: uuid.UUID, **values: Any) -> None:
    ProductionActivity.objects.filter(pk=activity.pk).update(**values, updated_by_id=by, updated_at=Now())


def pause_activity(
    caller: Caller,
    activity_id: Any,
    *,
    reason_code_id: Any,
    expected_version: int,
    note: Any = "",
    request_id: uuid.UUID | None = None,
) -> ProductionActivity:
    a = find_activity(caller, activity_id)
    text = text7(note, field="note")
    order_id = a.batch_operation.work_batch.work_order_id
    with changing(caller, order_id, lambda: _again(caller, a), request_id) as uow:
        a.refresh_from_db()
        check_version(a, expected_version)
        edge7(_ACT, a.state, "PAUSED", field="state")
        reason = active_reason(reason_code_id, "PAUSE")
        _end_time(a, db_now(), caller.user_id)
        _set(a, caller.user_id, state="PAUSED", pause_reason_code=reason, pause_note=text)
        _event(uow, a, "pause", "paused", "RUNNING", reason_code_id=str(reason.pk))
    return a


def resume_activity(
    caller: Caller, activity_id: Any, *, expected_version: int, request_id: uuid.UUID | None = None
) -> ProductionActivity:
    """The same people go on at the same station; everything that stops a start stops this too, also the rule
    of the own line. Somebody who left: the work is closed and started again (REV-1008)."""
    a = find_activity(caller, activity_id)
    order_id = a.batch_operation.work_batch.work_order_id
    with changing(caller, order_id, lambda: _again(caller, a), request_id) as uow:
        a.refresh_from_db()
        check_version(a, expected_version)
        if a.state != "PAUSED":
            refuse(R7.STATE_NOT_ALLOWED, field="state", detail="the work is not paused")
        s = Store(order_id)
        i, o = s.place(a.batch_operation_id)
        s.book._live(i, closed_ok=True)
        people = set(ActivityParticipant.objects.filter(activity=a).values_list("member_id", flat=True))
        number = None
        if a.rework_order_id is not None:
            number = s.number(s.reworks, a.rework_order_id, field="activity_id")
        row = s.rows[i][o]
        if row.line_id is None:
            refuse(R7.OPERATION_HAS_NO_LINE, field="activity_id")
        own_line(caller, row.line_id, field="activity_id")
        _station(a.station_id, row.line_id)
        active_people(people)
        facts = read_start_facts(caller, s, row, members=people, machine=a.machine, rework=number)
        check = start_check(facts, policy_in_force())
        _refuse_blockers(check)
        busy = _busy(people)
        warned = list(dict.fromkeys([*a.warnings, *(str(w) for w in check.warnings)]))
        _set(a, caller.user_id, state="RUNNING", overlap_flag=a.overlap_flag or busy, warnings=warned)
        _open_time(a, people, db_now(), caller.user_id)
        _event(uow, a, "resume", "resumed", "PAUSED")
    return a


def close_activity(
    caller: Caller, activity_id: Any, *, expected_version: int, request_id: uuid.UUID | None = None
) -> ProductionActivity:
    """The end of the work. What was made is counted before."""
    a = find_activity(caller, activity_id)
    order_id = a.batch_operation.work_batch.work_order_id
    with changing(caller, order_id, lambda: _again(caller, a), request_id) as uow:
        a.refresh_from_db()
        check_version(a, expected_version)
        edge7(_ACT, a.state, "CLOSED", field="state")
        before, at = a.state, db_now()
        _end_time(a, at, caller.user_id)
        _set(a, caller.user_id, state="CLOSED", closed_at=at)
        _event(uow, a, "close", "closed", before)
    return a


# ------------------------------------------------------------------------------------------- counting
def _open(a: ProductionActivity) -> None:
    """Counting needs open first-pass work; the result of rework goes to its rework order."""
    a.refresh_from_db()
    if a.state == "CLOSED":
        refuse(R7.STATE_NOT_ALLOWED, field="activity_id", detail="the work is closed; start it again")
    if a.rework_order_id is not None:
        refuse(R7.STATE_NOT_ALLOWED, field="activity_id", detail="rework ends with completeReworkOrder")


def _outside(line_id: uuid.UUID | None) -> bool:
    return shift_of(line_id, db_now()) is None


def _entry(posting: ProductionPosting) -> QuantityLedgerEntry:
    return QuantityLedgerEntry.objects.get(transaction=posting)


def _passed(s: Store, i: int, passed: Sequence[uuid.UUID] | None) -> list[uuid.UUID] | None:
    if passed is None:
        return None
    places = [s.place(p) for p in passed]
    if any(b != i for b, _ in places):
        refuse(R7.INVALID, field="passed_operation_ids", detail="not an operation of this batch")
    return [o for _, o in places]


def record_output(
    caller: Caller,
    activity_id: Any,
    *,
    good_qty: Any,
    idempotency_key: str,
    bundle_id: Any = None,
    request_id: uuid.UUID | None = None,
) -> QuantityLedgerEntry:
    """Good units of the operation."""
    a = find_activity(caller, activity_id)
    batch = a.batch_operation.work_batch
    bundle = None if bundle_id is None else uuid7(bundle_id, field="bundle_id")

    def act(uow: UnitOfWork, posting: ProductionPosting) -> QuantityLedgerEntry:
        _open(a)
        if bundle and not Bundle.objects.filter(pk=bundle, work_batch=batch, status="ACTIVE").exists():
            refuse(R7.INVALID, field="bundle_id", detail="no such bundle of this batch")
        s = Store(batch.work_order_id)
        i, o = s.place(a.batch_operation_id)
        s.book.output(i, o, good_qty, key=posting.posting_key)
        within_handed(s, i, s.rows[i][o])
        out = _outside(s.rows[i][o].line_id)
        s.save(posting, Info(activity=a, bundle_id=bundle, outside_shift=out))
        record7(
            uow,
            "production.operation",
            "record_output",
            "output_recorded",
            s.rows[i][o],
            {
                "transaction_id": posting.pk,
                "batch_operation_id": a.batch_operation_id,
                "work_batch_id": batch.pk,
            },
            after={"qty": good_qty, "activity_id": str(a.pk)},
        )
        return _entry(posting)

    return once(
        caller,
        command="recordOperationOutput",
        order_id=batch.work_order_id,
        key=idempotency_key,
        content={"activity_id": str(a.pk), "qty": good_qty, "bundle_id": bundle and str(bundle)},
        may=lambda: _again(caller, a),
        act=act,
        again=_entry,
        request_id=request_id,
    )


def _scrapped(
    uow: UnitOfWork, posting: ProductionPosting, op_id: uuid.UUID, reason_id: uuid.UUID, qty: int
) -> None:
    record7(
        uow,
        "production.scrap",
        "record",
        "recorded",
        posting,
        {"transaction_id": posting.pk, "batch_operation_id": op_id, "reason_code_id": reason_id},
        after={"qty": qty},
    )


def record_scrap(
    caller: Caller,
    activity_id: Any,
    *,
    qty: Any,
    reason_code_id: Any,
    idempotency_key: str,
    defect_code: Any = None,
    passed_operation_ids: Any = None,
    note: Any = "",
    from_good: bool = False,
    request_id: uuid.UUID | None = None,
) -> QuantityLedgerEntry:
    """Spoiled units; nothing is made again without an approval (DEC-115 (a)). ``passed_operation_ids``: what
    a unit of a parallel section had passed on the other branches. ``from_good``: counted as good before."""
    a = find_activity(caller, activity_id)
    batch = a.batch_operation.work_batch
    passed = (
        None
        if passed_operation_ids is None
        else uuids7(passed_operation_ids, field="passed_operation_ids", required=False)
    )
    defect, text = text7(defect_code, field="defect_code", max_len=40) or None, text7(note, field="note")
    if not isinstance(from_good, bool):
        refuse(R7.INVALID, field="from_good")

    def act(uow: UnitOfWork, posting: ProductionPosting) -> QuantityLedgerEntry:
        _open(a)
        reason = active_reason(reason_code_id, "SCRAP")
        s = Store(batch.work_order_id)
        i, o = s.place(a.batch_operation_id)
        stood = _passed(s, i, passed)
        with keeps_handed(s, i, o):
            s.book.scrap(i, o, qty, key=posting.posting_key, from_good=from_good, passed=stood)
        within_handed(s, i, s.rows[i][o])
        out = _outside(s.rows[i][o].line_id)
        s.save(
            posting,
            Info(activity=a, reason_code_id=reason.pk, defect_code=defect, note=text, outside_shift=out),
        )
        _scrapped(uow, posting, a.batch_operation_id, reason.pk, qty)
        return _entry(posting)

    return once(
        caller,
        command="recordScrap",
        order_id=batch.work_order_id,
        key=idempotency_key,
        content={
            "activity_id": str(a.pk),
            "qty": qty,
            "reason_code_id": str(reason_code_id),
            "defect_code": defect,
            "passed": None if passed is None else sorted(ids(passed)),
            "note": text,
            "from_good": from_good,
        },
        may=lambda: _again(caller, a),
        act=act,
        again=_entry,
        request_id=request_id,
    )


# ------------------------------------------------------------------------------------------- rework
def send_to_rework(
    caller: Caller,
    activity_id: Any,
    *,
    qty: Any,
    reason_code_id: Any,
    idempotency_key: str,
    defect_code: Any = None,
    request_id: uuid.UUID | None = None,
) -> ReworkOrder:
    """Units found faulty at the station before they counted as good."""
    a = find_activity(caller, activity_id)
    batch, defect = a.batch_operation.work_batch, text7(defect_code, field="defect_code", max_len=40) or None

    def result(posting: ProductionPosting) -> ReworkOrder:
        found: ReworkOrder | None = _entry(posting).rework_order
        assert found is not None
        return found

    def act(uow: UnitOfWork, posting: ProductionPosting) -> ReworkOrder:
        _open(a)
        reason = active_reason(reason_code_id, "REWORK")
        s = Store(batch.work_order_id)
        i, o = s.place(a.batch_operation_id)
        s.book.station_rework(i, o, qty, key=posting.posting_key)
        within_handed(s, i, s.rows[i][o])
        out = _outside(s.rows[i][o].line_id)
        s.save(posting, Info(activity=a, reason_code_id=reason.pk, defect_code=defect, outside_shift=out))
        rework = ReworkOrder.objects.get(pk=s.reworks[-1])
        rework_opened(uow, rework)
        return rework

    return once(
        caller,
        command="sendToStationRework",
        order_id=batch.work_order_id,
        key=idempotency_key,
        content={
            "activity_id": str(a.pk),
            "qty": qty,
            "reason_code_id": str(reason_code_id),
            "defect_code": defect,
        },
        may=lambda: _again(caller, a),
        act=act,
        again=result,
        request_id=request_id,
    )


def _rework_scope(rework: ReworkOrder) -> RecordScope:
    line = BatchOperation.objects.values_list("line_id", flat=True).get(pk=rework.batch_operation_id)
    return line_scope(line)


def _rework_event(uow: UnitOfWork, rework: ReworkOrder, verb: str, event: str, **kw: Any) -> None:
    payload = {"rework_order_id": rework.pk, "qc_submission_id": rework.qc_submission_id}
    record7(uow, "production.rework", verb, event, rework, payload, **kw)


def plan_rework(
    caller: Caller,
    rework_order_id: Any,
    *,
    work_operation_ids: Any,
    expected_version: int,
    note: Any = "",
    request_id: uuid.UUID | None = None,
) -> ReworkOrder:
    """Which operations of the OPC are repeated; the list is replaced, until work on the rework begins."""
    rework = _find_rework(caller, REWORK, rework_order_id)
    authorize(caller, REWORK, _rework_scope(rework))
    wanted, text = uuids7(work_operation_ids, field="work_operation_ids"), text7(note, field="note")
    order_id = rework.batch_operation.work_batch.work_order_id
    with changing(
        caller, order_id, lambda: authorize(caller, REWORK, _rework_scope(rework)), request_id
    ) as uow:
        rework.refresh_from_db()
        check_version(rework, expected_version)
        s = Store(order_id)
        s.book._live(s.place(rework.batch_operation_id)[0])
        if set(wanted) - {o.id for o in s.facts.ops}:
            refuse(R7.INVALID, field="work_operation_ids", detail="not an operation of the pinned OPC")
        if rework.state != "OPEN":
            refuse(R7.STATE_NOT_ALLOWED, field="state", detail="the rework was started or ended")
        ReworkOperation.objects.filter(rework_order=rework).delete()
        for o in wanted:
            ReworkOperation.objects.create(rework_order=rework, opc_operation_id=o)
        ReworkOrder.objects.filter(pk=rework.pk).update(updated_by_id=caller.user_id, updated_at=Now())
        rework.refresh_from_db()
        _rework_event(uow, rework, "plan", "planned", after={"work_operation_ids": ids(wanted)}, reason=text)
    return rework


def _submitted(uow: UnitOfWork, sub: QcSubmission) -> None:
    record7(
        uow,
        "production.qc_submission",
        "submit",
        "submitted",
        sub,
        {"qc_submission_id": sub.pk, "work_batch_id": sub.work_batch_id, "submission_no": sub.submission_no},
        after={"qty": sub.submitted_qty, "origin": sub.origin},
    )


def complete_rework(
    caller: Caller,
    rework_order_id: Any,
    *,
    returned_qty: Any,
    scrapped_qty: Any,
    expected_version: int,
    idempotency_key: str,
    passed_operation_ids: Any = None,
    reason_code_id: Any = None,
    request_id: uuid.UUID | None = None,
) -> ReworkOrder:
    """Units come back from rework, or are scrapped. At a gate they go to Quality again by themselves."""
    rework = _find_rework(caller, REWORK, rework_order_id)
    order_id = rework.batch_operation.work_batch.work_order_id
    passed = (
        None
        if passed_operation_ids is None
        else uuids7(passed_operation_ids, field="passed_operation_ids", required=False)
    )

    def act(uow: UnitOfWork, posting: ProductionPosting) -> ReworkOrder:
        rework.refresh_from_db()
        check_version(rework, expected_version)
        s = Store(order_id)
        i, o = s.place(rework.batch_operation_id)
        number = s.number(s.reworks, rework.pk, field="rework_order_id")
        with keeps_handed(s, i, o):
            new = s.book.complete_rework(
                number,
                returned=returned_qty,
                scrapped=scrapped_qty,
                key=posting.posting_key,
                passed=_passed(s, i, passed),
            )
        reason = None if not scrapped_qty else active_reason(reason_code_id, "SCRAP")
        out = _outside(s.rows[i][o].line_id)
        s.save(posting, Info(reason_code_id=None if reason is None else reason.pk, outside_shift=out))
        rework.refresh_from_db()
        figures = {"returned_qty": returned_qty, "scrapped_qty": scrapped_qty, "state": rework.state}
        _rework_event(uow, rework, "complete", "completed", after=figures)
        if reason is not None:
            _scrapped(uow, posting, rework.batch_operation_id, reason.pk, scrapped_qty)
        if new is not None:
            _submitted(uow, QcSubmission.objects.get(pk=s.submissions[new]))
        return rework

    return once(
        caller,
        command="completeReworkOrder",
        order_id=order_id,
        key=idempotency_key,
        content={
            "rework_order_id": str(rework.pk),
            "returned_qty": returned_qty,
            "scrapped_qty": scrapped_qty,
            "passed": None if passed is None else sorted(ids(passed)),
            "reason_code_id": None if reason_code_id is None else str(reason_code_id),
        },
        may=lambda: authorize(caller, REWORK, _rework_scope(rework)),
        act=act,
        again=lambda posting: ReworkOrder.objects.get(pk=rework.pk),
        request_id=request_id,
    )


# ------------------------------------------------------------------------------------------- to Quality
def submit_to_quality(
    caller: Caller,
    batch_operation_id: Any,
    *,
    submitted_qty: Any,
    idempotency_key: str,
    request_id: uuid.UUID | None = None,
) -> QcSubmission:
    """The first submission of units at a quality gate."""
    op = find_operation(caller, SUBMIT, batch_operation_id)
    batch = op.work_batch

    def act(uow: UnitOfWork, posting: ProductionPosting) -> QcSubmission:
        s = Store(batch.work_order_id)
        i, o = s.place(op.pk)
        sub = s.book.submit(i, o, submitted_qty, key=posting.posting_key)
        within_handed(s, i, s.rows[i][o])
        if s.rows[i][o].line_id is None:
            refuse(R7.OPERATION_HAS_NO_LINE, field="batch_operation_id")
        not_on_hold(caller, batch.pk)
        s.save(posting, Info(outside_shift=_outside(s.rows[i][o].line_id)))
        new = QcSubmission.objects.get(pk=s.submissions[sub])
        _submitted(uow, new)
        return new

    def may() -> None:
        find_operation(caller, SUBMIT, op.pk)

    return once(
        caller,
        command="submitToQuality",
        order_id=batch.work_order_id,
        key=idempotency_key,
        content={"batch_operation_id": str(op.pk), "qty": submitted_qty},
        may=may,
        act=act,
        again=lambda posting: QcSubmission.objects.get(transaction=posting),
        request_id=request_id,
    )


# ------------------------------------------------------------------------------------------- reversal
def _reversal_right(caller: Caller, entry: QuantityLedgerEntry) -> None:
    """DEC-117 (a), the strict reading of discovery 7.3.2: whose turn it is depends on the shift the work was
    done in. No opened shift counts as closed; a shift that waits for its handover too, and one that nobody
    handed over by the end of its day (``policy.line_corrects_until``). Judged by the clock of the database
    behind the locks, so an entry sent before midnight and booked after it is refused."""
    line = entry.batch_operation.line_id
    scope = RecordScope(units=units_of([line]), owners=frozenset({entry.recorded_by_id}))
    authorize(caller, REVERSE, scope)
    own_turn(caller, REVERSE, scope, turn_of(shift_of(line, entry.occurred_at), db_now()))


def reverse_entry(
    caller: Caller,
    entry_id: Any,
    *,
    reason: Any,
    expected_version: int,
    idempotency_key: str,
    request_id: uuid.UUID | None = None,
) -> QuantityLedgerEntry:
    """A wrong entry is mirrored, never changed. ``expected_version``: of the batch operation."""
    has_action(caller, REVERSE)
    rows = QuantityLedgerEntry.objects.select_related("batch_operation", "work_batch")
    entry = rows.filter(pk=uuid7(entry_id, field="entry_id")).first()
    if entry is None:
        raise NotFound()
    order_id = entry.work_batch.work_order_id
    scope = RecordScope(
        units=units_of([entry.batch_operation.line_id]), owners=frozenset({entry.recorded_by_id})
    )
    authorize(caller, REVERSE, scope)
    why = reason7(reason)

    def act(uow: UnitOfWork, posting: ProductionPosting) -> QuantityLedgerEntry:
        op = BatchOperation.objects.get(pk=entry.batch_operation_id)
        entry.batch_operation = op
        _reversal_right(caller, entry)
        check_version(op, expected_version)
        s = Store(order_id)
        i, o = s.place(op.pk)
        with keeps_handed(s, i, o):
            s.book.reverse_entry(s.entries.index(entry.pk), key=posting.posting_key)
        s.save(posting, Info(note=why, outside_shift=_outside(op.line_id)))
        reversed_event(uow, posting, entry.transaction_id, entry.work_batch_id, why)
        return _entry(posting)

    return once(
        caller,
        command="reverseProductionEntry",
        order_id=order_id,
        key=idempotency_key,
        content={"entry_id": str(entry.pk), "reason": why},
        may=lambda: authorize(caller, REVERSE, scope),
        act=act,
        again=_entry,
        request_id=request_id,
    )
