"""07.3 part B: work at the stations through the services (synthetic data, test doubles for the other
phases)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from functools import partial
from typing import Any

import pytest
from django.db import connection, transaction
from django.db.models.functions import Now

from platform_core.devtools import phase03_factories as f3
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.engine_fixtures import with_role
from platform_core.devtools.phase01_factories import user
from platform_core.engine.context import db_now
from platform_core.engine.errors import AccessDenied, AleekhanError, NotFound, VersionConflict
from platform_core.engineering.models import TechnicalPackage
from platform_core.engineering.opc_models import OpcResourceRequirement
from platform_core.maintenance.models import Downtime
from platform_core.planning.calendar_windows import local_day
from platform_core.production import batches, floor, interfaces, orders, ports
from platform_core.production import models as m
from platform_core.production.refusals import R7
from platform_core.production.route import OpFacts, RouteFacts
from platform_core.production.start import Hold
from platform_core.resources.models import CalendarShift
from platform_core.workforce.models import SkillValidity

from .phase07_floor import Doubles, doubles, key, new_line, refuses, supervisor
from .phase07_plant import Plant
from .test_phase07_guards import LINE, ROOT
from .test_phase07_orders import WHY, logged, rows, sent, uid

__all__ = ["doubles"]
pytestmark = pytest.mark.django_db

CHAIN = RouteFacts(
    (
        OpFacts("cut", node="root"),
        OpFacts("gate", "QC", node="root", gate=True),
        OpFacts("pack", node="root"),
    ),
    (("cut", "gate"), ("gate", "pack")),
    (ROOT,),
)


@pytest.fixture
def plant(doubles: Doubles) -> Plant:
    return Plant(CHAIN).running(6)


def begin(p: Plant, name: str = "cut", **over: Any) -> m.ProductionActivity:
    given: dict[str, Any] = {"idempotency_key": key()}
    caller = over.pop("caller", p.operator)
    return floor.start_operation(caller, p.op(name, over.pop("batch", 0)).pk, **{**given, **over})


def count(p: Plant, a: Any, n: Any, **over: Any) -> m.QuantityLedgerEntry:
    given: dict[str, Any] = {"good_qty": n, "idempotency_key": key()}
    return floor.record_output(over.pop("caller", p.operator), a.pk, **{**given, **over})


def spoil(p: Plant, a: Any, n: Any, **over: Any) -> m.QuantityLedgerEntry:
    given = {"qty": n, "reason_code_id": p.reasons["SCRAP"].pk, "idempotency_key": key()}
    return floor.record_scrap(over.pop("caller", p.operator), a.pk, **{**given, **over})


def fix(p: Plant, a: Any, n: Any, **over: Any) -> m.ReworkOrder:
    given = {"qty": n, "reason_code_id": p.reasons["REWORK"].pk, "idempotency_key": key()}
    return floor.send_to_rework(over.pop("caller", p.operator), a.pk, **{**given, **over})


def finish(p: Plant, w: Any, back: Any, lost: Any = 0, **over: Any) -> m.ReworkOrder:
    w.refresh_from_db()
    given: dict[str, Any] = {
        "returned_qty": back,
        "scrapped_qty": lost,
        "reason_code_id": p.reasons["SCRAP"].pk if lost else None,
        "expected_version": w.row_version,
        "idempotency_key": key(),
    }
    return floor.complete_rework(over.pop("caller", p.sup), w.pk, **{**given, **over})


def hand_in(p: Plant, n: Any, **over: Any) -> m.QcSubmission:
    given: dict[str, Any] = {"submitted_qty": n, "idempotency_key": key()}
    gate = p.op(over.pop("gate", "gate"))
    return floor.submit_to_quality(over.pop("caller", p.sup), gate.pk, **{**given, **over})


def undo(p: Plant, e: Any, **over: Any) -> m.QuantityLedgerEntry:
    e.batch_operation.refresh_from_db()
    given: dict[str, Any] = {
        "reason": WHY,
        "expected_version": e.batch_operation.row_version,
        "idempotency_key": key(),
    }
    return floor.reverse_entry(over.pop("caller", p.operator), e.pk, **{**given, **over})


def open_shift(p: Plant, line: Any = None) -> m.ShiftInstance:
    """A shift that holds this moment, written directly (its services: test_phase07_shifts)."""
    rev = f5.approved_calendar_revision(user(), user())
    now = db_now()
    return m.ShiftInstance.objects.create(
        line=line or p.line,
        business_date=local_day(now),
        calendar_revision=rev,
        shift=CalendarShift.objects.get(calendar_revision=rev),
        planned_start_at=now - timedelta(hours=1),
        planned_end_at=now + timedelta(hours=1),
        supervisor_id=p.sup.user_id,
    )


# ------------------------------------------------------------------------------------------- start
def test_an_operator_starts_his_own_work(plant: Plant) -> None:
    k = key()
    a = begin(plant, idempotency_key=k)
    assert (a.state, a.pass_kind, a.warnings, a.overlap_flag) == (
        "RUNNING",
        "FIRST",
        ["PLAN_NOT_COMMITTED"],
        False,
    )
    (person,) = m.ActivityParticipant.objects.filter(activity=a)
    assert person.member_id == plant.member.pk and person.to_at is None
    assert plant.op("cut").state == "IN_PROGRESS"
    assert sent("production.activity.started", activity_id=a.pk) == 1
    assert sent("production.batch.started", work_batch_id=plant.batch().pk) == 1
    before = rows()
    assert begin(plant, idempotency_key=k).pk == a.pk
    with refuses(R7.IDEMPOTENCY_PAYLOAD_MISMATCH):
        begin(plant, idempotency_key=k, station_id=uid())
    assert rows() == before
    second = begin(plant)  # two things at once is allowed and marked
    assert second.overlap_flag and sent("production.batch.started") == 1


def test_who_may_start(plant: Plant) -> None:
    mate_caller, mate = plant.person(plant.line)
    with refuses(R7.TOO_MANY_PERSONS):
        begin(plant, caller=plant.sup, member_ids=[plant.member.pk, mate.pk])
    with pytest.raises(NotFound):  # an operator works for himself
        begin(plant, member_ids=[mate.pk])
    with pytest.raises(NotFound):
        begin(plant, caller=supervisor(new_line()), member_ids=[mate.pk])
    with pytest.raises(AccessDenied):
        begin(plant, caller=plant.pm, member_ids=[mate.pk])
    with pytest.raises(NotFound):
        floor.start_operation(plant.operator, uid(), idempotency_key=key())
    with refuses(R7.REQUIRED):  # the supervisor is not in the list of people
        begin(plant, caller=plant.sup)
    with refuses(R7.INVALID):
        begin(plant, member_ids=[uid()])
    a = begin(plant, caller=plant.sup, member_ids=[mate.pk])
    floor.close_activity(mate_caller, a.pk, expected_version=a.row_version)


def test_an_operation_needs_its_line_and_the_station_too(plant: Plant) -> None:
    elsewhere = new_line()
    far = m.ProductionStation.objects.create(line=elsewhere, code="SYN-1", title_fa="ایستگاه ساختگی")
    near = m.ProductionStation.objects.create(line=plant.line, code="SYN-1", title_fa="ایستگاه ساختگی")
    with refuses(R7.STATION_ON_OTHER_LINE):
        begin(plant, station_id=far.pk)
    with refuses(R7.INVALID):
        begin(plant, station_id=uid())
    assert begin(plant, station_id=near.pk).station_id == near.pk
    pack = plant.op("pack")
    m.BatchOperation.objects.filter(pk=pack.pk).update(line=None)
    with refuses(R7.OPERATION_HAS_NO_LINE):
        begin(plant, "pack")


def _hold_order(p: Plant, d: Doubles) -> None:
    orders.hold_work_order(p.pm, p.order.pk, expected_version=p.fresh().row_version, reason=WHY)


def _package(p: Plant, d: Doubles) -> None:
    TechnicalPackage.objects.filter(pk=p.package.pk).update(status="SUPERSEDED")


def _need(p: Plant, kind: str, **over: Any) -> Any:
    cls = f5.resource_class(kind)
    with connection.cursor() as cur:  # the pinned OPC is frozen: only the test database's owner may do this
        cur.execute("SET LOCAL session_replication_role = replica")
        OpcResourceRequirement.objects.create(
            opc_revision_id=p.ops["cut"].opc_revision_id, operation=p.ops["cut"], resource_class=cls, **over
        )
        cur.execute("SET LOCAL session_replication_role = origin")
    return cls


def _doubled(**values: Any) -> Callable[[Plant, Doubles], None]:
    def change(_: Plant, d: Doubles) -> None:
        for name, value in values.items():
            setattr(d, name, value)

    return change


BLOCKERS: list[tuple[R7, Callable[[Plant, Doubles], Any]]] = [
    (R7.WORK_ORDER_ON_HOLD, _hold_order),
    (R7.PACKAGE_NOT_RELEASED, _package),
    (R7.TOOL_NOT_READY, lambda p, d: _need(p, "TOOL_KIND")),
    (R7.BATCH_ON_QUALITY_HOLD, _doubled(hold=Hold.ON_HOLD)),
    (R7.QUALITY_HOLD_UNKNOWN, _doubled(hold=Hold.UNKNOWN)),
    (R7.MATERIAL_NOT_ACCEPTED, _doubled(material=False)),
    (R7.MATERIAL_NOT_ACCEPTED, _doubled(material=None)),
    (R7.SKILL_NOT_APPROVED, lambda p, d: _need(p, "SKILL")),
]


@pytest.mark.parametrize(
    ("reason", "change"), BLOCKERS, ids=[f"{i}-{r}" for i, (r, _) in enumerate(BLOCKERS)]
)
def test_what_stops_a_start_stops_a_resume(
    plant: Plant, doubles: Doubles, reason: R7, change: Callable[[Plant, Doubles], Any]
) -> None:
    a = pause(plant, begin(plant))
    change(plant, doubles)
    before = rows()
    with refuses(reason):
        begin(plant)
    with refuses(reason):
        floor.resume_activity(plant.operator, a.pk, expected_version=a.row_version)
    assert rows() == before


def test_nothing_connected_means_no_start() -> None:
    p = Plant(CHAIN).running(6)
    with ports.connected(ports.Ports()):  # Quality is connected at start-up (PHASE_08)
        with pytest.raises(AleekhanError) as exc:
            begin(p)
        assert ports.batch_hold(p.sup, p.batch().pk) == Hold.UNKNOWN
    codes = {e.code for e in exc.value.errors}
    assert codes == {str(R7.QUALITY_HOLD_UNKNOWN), str(R7.MATERIAL_NOT_ACCEPTED)}


def test_an_operation_waits_for_the_one_before(plant: Plant) -> None:
    with refuses(R7.OUTPUT_EXCEEDS_INPUT):
        begin(plant, "pack")


def test_the_skill_of_every_person_counts(plant: Plant) -> None:
    cls = _need(plant, "SKILL")
    other = _need(plant, "SKILL")
    today = db_now().date()

    def skill(state: str, level: str = "TRAINED", of: Any = cls, **over: Any) -> SkillValidity:
        row = SkillValidity.objects.create(
            member=plant.member,
            resource_class=of,
            skill_status=level,
            proposed_by=user(),
            **{"valid_from": today, **over},
        )
        if state != "PROPOSED":
            SkillValidity.objects.filter(pk=row.pk).update(
                status="APPROVED", decided_by=user(), decided_at=Now()
            )
        if state == "REVOKED":
            SkillValidity.objects.filter(pk=row.pk).update(
                status="REVOKED", revoked_by=user(), revoked_at=Now()
            )
        return row

    skill("APPROVED", of=other)
    skill("PROPOSED")
    with refuses(R7.SKILL_NOT_APPROVED):
        begin(plant)
    SkillValidity.objects.filter(resource_class=cls, status="PROPOSED").update(
        status="REJECTED", decided_by=user(), decided_at=Now(), decision_reason="synthetic"
    )
    skill("APPROVED", valid_from=today - timedelta(days=30), valid_to=today)  # the end does not count
    with refuses(R7.SKILL_NOT_VALID):
        begin(plant)
    skill("REVOKED")
    with refuses(R7.SKILL_NOT_VALID):
        begin(plant)
    learner = skill("APPROVED", "LEARNER")
    with refuses(R7.SKILL_NOT_VALID):
        begin(plant)
    SkillValidity.objects.filter(pk=learner.pk).update(status="REVOKED", revoked_by=user(), revoked_at=Now())
    skill("APPROVED")
    assert begin(plant).state == "RUNNING"


def test_the_machine_of_the_operation(plant: Plant) -> None:
    cls = _need(plant, "MACHINE_CLASS")
    good, other = f5.machine(user(), resource_class=cls), f5.machine(user())
    with refuses(R7.REQUIRED):
        begin(plant)
    for wrong in (other.pk, uid()):
        with refuses(R7.INVALID):
            begin(plant, machine_id=wrong)
    a = begin(plant, machine_id=good.pk)
    Downtime.objects.create(
        machine=good, kind=Downtime._meta.get_field("kind").choices[0][0], reason_text="synthetic",  # type: ignore[index]
        start_at=db_now(), recorded_by=user(),
    )  # fmt: skip
    with refuses(R7.MACHINE_DOWN):
        begin(plant, machine_id=good.pk)
    assert a.machine_id == good.pk


def test_a_die_must_be_there(plant: Plant) -> None:
    _, rev = f3.approved_die(user(), user())
    _need(plant, "TOOL_KIND", die_revision=rev)
    with refuses(R7.TOOL_NOT_READY):
        begin(plant)


# --------------------------------------------------------------------------------- pause, resume, close
def pause(p: Plant, a: Any, **over: Any) -> m.ProductionActivity:
    given = {"reason_code_id": p.reasons["PAUSE"].pk, "expected_version": a.row_version}
    return floor.pause_activity(over.pop("caller", p.operator), a.pk, **{**given, **over})


def test_pause_resume_close(plant: Plant) -> None:
    a = begin(plant)
    with refuses(R7.REASON_CODE_NOT_ACTIVE):
        pause(plant, a, reason_code_id=f7.reason("PAUSE", "PROPOSED").pk)
    with refuses(R7.REASON_CODE_NOT_ACTIVE):
        pause(plant, a, reason_code_id=plant.reasons["SCRAP"].pk)
    with pytest.raises(NotFound):
        pause(plant, a, caller=plant.person(plant.line)[0])
    stopped = pause(plant, a, note="synthetic")
    assert (stopped.state, stopped.pause_note) == ("PAUSED", "synthetic")
    assert not m.ActivityParticipant.objects.filter(activity=a, to_at__isnull=True).exists()
    with pytest.raises(VersionConflict):
        pause(plant, a)
    with refuses(R7.STATE_NOT_ALLOWED):
        pause(plant, stopped)
    on = floor.resume_activity(plant.operator, a.pk, expected_version=stopped.row_version)
    assert on.state == "RUNNING" and m.ActivityParticipant.objects.filter(activity=a).count() == 2
    with refuses(R7.STATE_NOT_ALLOWED):
        floor.resume_activity(plant.operator, a.pk, expected_version=on.row_version)
    done = floor.close_activity(plant.sup, a.pk, expected_version=on.row_version)
    assert done.state == "CLOSED" and done.closed_at is not None
    with refuses(R7.STATE_NOT_ALLOWED):
        floor.close_activity(plant.sup, a.pk, expected_version=done.row_version)
    with refuses(R7.STATE_NOT_ALLOWED):
        count(plant, a, 1)
    for verb in ("started", "paused", "resumed", "closed"):
        assert sent(f"production.activity.{verb}", activity_id=a.pk) == 1


def test_a_resume_reads_the_people_and_the_station_again(plant: Plant) -> None:
    """REV-1008."""
    st = m.ProductionStation.objects.create(line=plant.line, code="SYN-1", title_fa="ایستگاه ساختگی")
    a = pause(plant, begin(plant, station_id=st.pk))
    before = rows()

    def go_on() -> Any:
        return floor.resume_activity(plant.sup, a.pk, expected_version=a.row_version)

    changes: list[tuple[Any, dict[str, Any], dict[str, Any]]] = [
        (plant.member, {"status": "INACTIVE"}, {"status": "ACTIVE"}),
        (st, {"status": "INACTIVE"}, {"status": "ACTIVE"}),
    ]
    for row, wrong, right in changes:
        type(row).objects.filter(pk=row.pk).update(**wrong)
        with refuses(R7.INVALID):
            go_on()
        with refuses(R7.INVALID):
            begin(plant, station_id=st.pk)
        type(row).objects.filter(pk=row.pk).update(**right)
    assert rows() == before
    assert go_on().state == "RUNNING"


def test_a_hold_of_a_lot_stops_the_hand_over_to_quality(plant: Plant, doubles: Doubles) -> None:
    """REV-1004: the lot counts as the batch does; a hold of the order alone does not stop it."""
    count(plant, begin(plant), 2)
    lot = uid()
    for hold, reason in ((Hold.ON_HOLD, R7.LOT_ON_QUALITY_HOLD), (Hold.UNKNOWN, R7.QUALITY_HOLD_UNKNOWN)):
        doubles.lot_holds = {uid(): Hold.CLEAR, lot: hold}
        with refuses(reason):
            hand_in(plant, 1)
        with refuses(reason):
            begin(plant)
    doubles.lot_holds = {lot: Hold.CLEAR}
    _hold_order(plant, doubles)
    assert hand_in(plant, 1).submitted_qty == 1


def test_running_work_keeps_the_line_and_the_batch_together(plant: Plant) -> None:
    a, batch = begin(plant), plant.batch()
    other = new_line()
    assign = partial(
        batches.assign_batch_line, plant.pm, line_id=other.pk, batch_operation_ids=plant.op_ids(["cut"])
    )
    with refuses(R7.BATCH_HAS_OPEN_WORK):
        assign(batch.pk, expected_version=batch.row_version)
    count(plant, a, 2)
    a.refresh_from_db()
    floor.close_activity(plant.operator, a.pk, expected_version=a.row_version)
    with refuses(R7.PARALLEL_LINE_NEEDS_SPLIT_APPROVAL):  # REV-0992
        assign(batch.pk, expected_version=plant.batch().row_version)


def test_open_work_stops_a_merge(plant: Plant) -> None:
    p = Plant(CHAIN).running(3, 3)
    begin(p, batch=1)
    with refuses(R7.MERGE_BATCH_NOT_FREE):
        batches.merge_batches(
            p.sup,
            p.batch(0).pk,
            other_batch_ids=[p.batch(1).pk],
            reason=WHY,
            expected_version=p.batch(0).row_version,
            idempotency_key=key(),
        )


# ------------------------------------------------------------------------------------------- counting
def test_good_units(plant: Plant) -> None:
    a, k = begin(plant), key()
    e = count(plant, a, 4, idempotency_key=k)
    assert (e.kind, e.qty, e.activity_id, e.recorded_by_id) == ("OUTPUT", 4, a.pk, plant.operator.user_id)
    assert e.outside_shift  # no shift was opened
    assert plant.fresh().status == "IN_PROGRESS"
    assert sent("production.operation.output_recorded", transaction_id=e.transaction_id) == 1
    before = rows()
    assert count(plant, a, 4, idempotency_key=k).pk == e.pk
    with refuses(R7.IDEMPOTENCY_PAYLOAD_MISMATCH):
        count(plant, a, 1, idempotency_key=k)
    with refuses(R7.OUTPUT_EXCEEDS_INPUT):
        count(plant, a, 3)
    with refuses(R7.QUANTITY_NOT_INTEGER):
        count(plant, a, 1.0)
    with refuses(R7.INVALID):
        count(plant, a, 1, bundle_id=uid())
    with pytest.raises(NotFound):
        count(plant, a, 1, caller=supervisor(new_line()))
    with pytest.raises(AccessDenied):
        count(plant, a, 1, caller=plant.pm)
    assert rows() == before
    open_shift(plant)
    assert not count(plant, a, 1).outside_shift


def test_pieces_are_counted_during_a_hold(plant: Plant, doubles: Doubles) -> None:
    a = begin(plant)
    _hold_order(plant, doubles)
    doubles.hold = Hold.ON_HOLD
    count(plant, a, 2)
    a.refresh_from_db()
    floor.close_activity(plant.operator, a.pk, expected_version=a.row_version)
    with refuses(R7.BATCH_ON_QUALITY_HOLD):
        hand_in(plant, 2)
    doubles.hold = Hold.UNKNOWN
    with refuses(R7.QUALITY_HOLD_UNKNOWN):
        hand_in(plant, 2)
    assert plant.fresh().status == "ON_HOLD"


def test_scrap(plant: Plant) -> None:
    a, k = begin(plant), key()
    e = spoil(plant, a, 1, idempotency_key=k, defect_code="SYN", note="synthetic")
    assert (e.kind, e.to_bucket, e.defect_code, e.note) == ("SCRAP", "SCRAP", "SYN", "synthetic")
    assert sent("production.scrap.recorded", reason_code_id=plant.reasons["SCRAP"].pk) == 1
    assert spoil(plant, a, 1, idempotency_key=k, defect_code="SYN", note="synthetic").pk == e.pk
    with refuses(R7.REASON_CODE_NOT_ACTIVE):
        spoil(plant, a, 1, reason_code_id=plant.reasons["REWORK"].pk)
    with refuses(R7.REASON_CODE_NOT_ACTIVE):
        spoil(plant, a, 1, reason_code_id=uid())
    with refuses(R7.IDEMPOTENCY_PAYLOAD_MISMATCH):
        spoil(plant, a, 2, idempotency_key=k)
    count(plant, a, 5)
    with refuses(R7.OUTPUT_EXCEEDS_INPUT):
        spoil(plant, a, 1)
    assert spoil(plant, a, 1, from_good=True).from_bucket == "GOOD"
    assert plant.book.batches[0].attainable == 4


def test_scrap_on_a_parallel_branch_says_where_the_unit_stood(doubles: Doubles) -> None:
    p = Plant(LINE).running(6)
    for name in ("cut", "paint"):
        count(p, begin(p, name), 2)
    a = begin(p, "stamp")
    with refuses(R7.UNIT_POSITION_UNCLEAR):
        spoil(p, a, 1, passed_operation_ids=p.op_ids(["cut"]))
    spoil(p, a, 1, passed_operation_ids=p.op_ids(["paint"]))
    assert p.book.batches[0].attainable == 5
    with refuses(R7.INVALID):
        spoil(p, a, 1, passed_operation_ids=[uid()])


# ------------------------------------------------------------------------------------------- rework
def test_rework_at_the_station(plant: Plant) -> None:
    a, k = begin(plant), key()
    w = fix(plant, a, 3, idempotency_key=k)
    assert (w.origin, w.qty, w.state) == ("STATION", 3, "OPEN")
    assert fix(plant, a, 3, idempotency_key=k).pk == w.pk
    assert sent("production.rework.opened", rework_order_id=w.pk) == 1
    plan = partial(floor.plan_rework, plant.sup, w.pk)
    with refuses(R7.INVALID):
        plan(work_operation_ids=[uid()], expected_version=w.row_version)
    planned = plan(work_operation_ids=[plant.ops["cut"].pk], expected_version=w.row_version, note="synthetic")
    assert planned.row_version > w.row_version and sent("production.rework.planned") == 1
    with pytest.raises(VersionConflict):
        plan(work_operation_ids=[plant.ops["cut"].pk], expected_version=w.row_version)
    with pytest.raises(AccessDenied):
        finish(plant, w, 1, caller=plant.operator)

    r = floor.start_rework_activity(plant.operator, w.pk, idempotency_key=key())
    w.refresh_from_db()
    assert (r.pass_kind, r.rework_order_id, w.state) == ("REWORK", w.pk, "IN_PROGRESS")
    with refuses(R7.STATE_NOT_ALLOWED):
        plan(work_operation_ids=[plant.ops["cut"].pk], expected_version=w.row_version)
    with refuses(R7.STATE_NOT_ALLOWED):
        count(plant, r, 1)
    with refuses(R7.REWORK_EXCEEDS_OPEN):
        finish(plant, w, 4)
    with refuses(R7.REASON_CODE_NOT_ACTIVE):
        finish(plant, w, 0, 1, reason_code_id=plant.reasons["REWORK"].pk)
    with refuses(R7.REQUIRED):
        finish(plant, w, 0, 1, reason_code_id=None)
    k, version = key(), w.row_version
    finish(plant, w, 2, idempotency_key=k)
    assert finish(plant, w, 2, idempotency_key=k, expected_version=version).returned_qty == 2
    assert finish(plant, w, 0, 1).state == "DONE"
    with refuses(R7.STATE_NOT_ALLOWED):
        floor.start_rework_activity(plant.operator, w.pk, idempotency_key=key())
    assert plant.book.creditable_first_pass(plant.ops["cut"].pk) == 0  # rework earns nothing


def test_units_back_from_rework_at_a_gate_go_to_quality(plant: Plant) -> None:
    count(plant, begin(plant), 3)
    k = key()
    sub = hand_in(plant, 3, idempotency_key=k)
    assert (sub.submission_no, sub.submitted_qty, sub.origin) == (1, 3, "FIRST")
    assert hand_in(plant, 3, idempotency_key=k).pk == sub.pk
    with refuses(R7.SUBMISSION_EXCEEDS_READY):
        hand_in(plant, 1)
    with refuses(R7.INVALID):
        hand_in(plant, 1, gate="cut")
    with pytest.raises(AccessDenied):
        hand_in(plant, 1, caller=plant.operator)
    with transaction.atomic():
        interfaces.apply_quality_disposition(
            with_role("qa_inspector")[1],
            qc_submission_id=sub.pk,
            disposition_id=uid(),
            lines=[{"outcome": "REWORK", "source": "UNDECIDED", "qty": 3}],
            idempotency_key=key(),
        )
    w = m.ReworkOrder.objects.get(origin="QUALITY")
    finish(plant, w, 3)
    new = m.QcSubmission.objects.get(submission_no=2)
    assert (new.origin, new.submitted_qty, new.parent_submission_id) == ("REWORK", 3, sub.pk)
    assert sent("production.qc_submission.submitted", qc_submission_id=new.pk) == 1
    assert sent("production.rework.completed", rework_order_id=w.pk, qc_submission_id=sub.pk) == 1


# ------------------------------------------------------------------------------------------- reversal
def test_while_the_shift_is_open_the_operator_corrects_his_own_entry(plant: Plant) -> None:
    open_shift(plant)
    a = begin(plant)
    e, k = count(plant, a, 2), key()
    with refuses(R7.REQUIRED):
        undo(plant, e, reason="")
    other = plant.person(plant.line)[0]
    with pytest.raises(NotFound):
        undo(plant, e, caller=other)
    with pytest.raises(NotFound):
        undo(plant, e, caller=supervisor(new_line()))
    with pytest.raises(VersionConflict):
        undo(plant, e, expected_version=1)
    with refuses(R7.REVERSAL_WINDOW_CLOSED):  # not yet his turn
        undo(plant, e, caller=plant.pm)
    back = undo(plant, e, idempotency_key=k)
    assert (back.kind, back.reverses_entry_id, back.qty, back.note) == ("REVERSAL", e.pk, 2, WHY)
    assert undo(plant, e, idempotency_key=k).pk == back.pk
    assert sent("production.quantity_ledger.reversed", reversed_transaction_id=e.transaction_id) == 1
    assert logged("production.quantity_ledger.reverse") == 1
    with refuses(R7.ALREADY_REVERSED):
        undo(plant, e)
    with refuses(R7.ENTRY_NOT_REVERSIBLE):
        undo(plant, back)
    assert plant.book.batches[0].intake(plant.ops["cut"].pk) == 0
    undo(plant, count(plant, a, 1), caller=plant.sup)


def test_nobody_reverses_what_the_next_operation_used(plant: Plant) -> None:
    open_shift(plant)
    e = count(plant, begin(plant), 2)
    hand_in(plant, 2)
    for caller in (plant.operator, plant.sup):
        with refuses(R7.REVERSAL_BREAKS_NEXT_OPERATION):
            undo(plant, e, caller=caller)
    gate = m.QuantityLedgerEntry.objects.get(kind="QC_SUBMIT")
    with refuses(R7.QUALITY_ENTRY_NOT_REVERSIBLE):
        undo(plant, gate, caller=plant.sup)


def test_without_an_open_shift_only_the_production_manager_corrects(plant: Plant) -> None:
    e = count(plant, begin(plant), 2)
    for caller in (plant.operator, plant.sup):
        with refuses(R7.REVERSAL_WINDOW_CLOSED):
            undo(plant, e, caller=caller)
    open_shift(plant, new_line())  # of another line
    with refuses(R7.REVERSAL_WINDOW_CLOSED):
        undo(plant, e)
    undo(plant, e, caller=plant.pm)
