"""Time studies and raw observations (PHASE_04 / 04.3; TIME-02, TC01-TC07, INV-04-10, INV-04-11;
STATE_TRANSITIONS 7.5; time_capacity_v1 02 "پروتکل جمع‌آوری").

Decisions applied (APPROVED by the employer 2026-12-17):
* DEC-011 (a) + the signed method sheet (2026-12-24): studies and observations are recorded and evaluated
  (count, median, min, max, range per duration, and the sampling rule of item 1: at least 3 included
  measurements from 3 different operators); nothing here approves a time (``time_standards``).
* DEC-080 (b): an observation stores **no operator identity** - only ``operator_count`` and the per-person
  active seconds as an unnamed list. The service has no parameter for a person; a resource configuration with
  an identity key is refused (``OBSERVATION_IDENTITY_FORBIDDEN``). The observer is the platform user who
  records.

Rules:
* A study measures one operation of a DRAFT / APPROVED OPC revision (DB trigger); STUDY_PLANNED -> COLLECTING
  -> CLOSED | CANCELLED (reason). ``engineering.time_study.manage`` plans and moves it; the owner is its
  maker.
* ``engineering.time_observation.record`` records while COLLECTING, only the owner or a listed observer
  (``OBSERVER_NOT_OF_STUDY``, object scope). TC02 step 4: end after start, elapsed computed by the engine
  (never trusted from the client), every person / machine / wait / setup second within the elapsed time, input
  >= good + scrap; a WAIT has no person seconds. Idempotent on the observation's key (same key + same values
  -> the same row; another payload -> ``IDEMPOTENCY_PAYLOAD_MISMATCH``).
* Raw rows are append-only: a correction is a new numbered row with a reason and the full corrected values;
  the newest correction is the effective value (INV-04-11). Corrections only while COLLECTING.
* Exclusion (TC04): the observer (or owner) flags an anomaly and requests exclusion; a reviewer
  (``engineering.time_observation.review``) decides - not the observer (``DECIDER_IS_OBSERVER``), not the
  requester (``DECIDER_IS_PROPOSER``). An excluded observation stays stored with reason and decider.
  Requests and decisions only while the study is COLLECTING: after CLOSED the included sample set is frozen
  (``STUDY_CLOSED``, REV-0422; conservative default, STATE_TRANSITIONS 7.5 note), after CANCELLED
  ``STUDY_NOT_COLLECTING``. An anomaly flag without an exclusion request stays possible (it changes no
  sample). The decision's audit row carries the study's current ``sample_set_sha256``; a standard stores the
  hash it was drafted from and its approval is refused when the live hash differs (``time_standards``).
* TIME-02: person, machine, setup (per batch) and wait (calendar) durations stay separate fields everywhere;
  no function returns their sum.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any, Final

from django.db.models import Max
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import UnitOfWork, unit_of_work
from platform_core.material.models import MaterialUom

from .common import authorize, check_version, lock, via_role
from .opc_models import OpcOperation, OpcRevision
from .phase04_common import decimal_text, edge4, next_number4, not_same, reason4, record4, sha256_of, text
from .phase04_machines import EXCLUSION, STUDY
from .phase04_refusals import R4, refuse
from .time_method import sampling_shortfall
from .time_models import (
    Exclusion,
    ObservationKind,
    ObservationType,
    SkillStatus,
    StudyStatus,
    TimeObservation,
    TimeObservationCorrection,
    TimeStudy,
)

READ: Final = "engineering.time_study.read"
MANAGE: Final = "engineering.time_study.manage"
RECORD: Final = "engineering.time_observation.record"
REVIEW: Final = "engineering.time_observation.review"
STUDY_RES: Final = "engineering.time_study"
OBS_RES: Final = "engineering.time_observation"
REASON_KINDS: Final = (ObservationKind.REWORK, ObservationKind.SCRAP, ObservationKind.DOWNTIME)
UNIT_KINDS: Final = (
    ObservationKind.REPETITIVE_UNIT,
    ObservationKind.MANUAL,
    ObservationKind.MACHINE_ACTIVE,
    ObservationKind.BATCH,
)
CORRECTABLE: Final = (
    "start_utc",
    "end_utc",
    "quantity_input",
    "quantity_good",
    "quantity_scrap",
    "person_active_seconds",
    "machine_busy_seconds",
    "waiting_seconds",
    "setup_seconds",
    "batch_size",
)
DURATIONS: Final = (
    "person_min_per_unit",
    "machine_min_per_unit",
    "setup_person_min_per_batch",
    "setup_machine_min_per_batch",
    "wait_calendar_min",
)
# DEC-080: keys that would carry a person's identity are refused in free configuration objects
_IDENTITY_KEYS: Final = (
    "operator",
    "person_id",
    "user",
    "employee",
    "worker",
    "name",
    "national",
    "personnel",
)
_SEC: Final = Decimal("0.001")
_MIN: Final = Decimal("0.0001")
SIXTY: Final = Decimal(60)


# ------------------------------------------------------------------------------------------- validation
def _no_identity(config: Mapping[str, Any], *, field: str) -> None:
    for key, value in config.items():
        k = str(key).casefold()
        if any(tag in k for tag in _IDENTITY_KEYS):
            refuse(
                R4.OBSERVATION_IDENTITY_FORBIDDEN,
                field=f"{field}.{key}",
                detail="no operator identity (DEC-080)",
            )
        if isinstance(value, Mapping):
            _no_identity(value, field=f"{field}.{key}")


def _when(value: Any, *, field: str) -> dt.datetime:
    if isinstance(value, str):
        try:
            value = dt.datetime.fromisoformat(value)
        except ValueError:
            refuse(R4.INVALID, field=field)
    if not isinstance(value, dt.datetime) or value.tzinfo is None:
        refuse(R4.INVALID, field=field, detail="an aware UTC timestamp")
    return value.astimezone(dt.UTC)


def _seconds(value: Any, *, field: str) -> Decimal | None:
    return decimal_text(value, field=field, scale=3, max_value=Decimal("999999999"))


@dataclass(frozen=True)
class ObservationValues:
    """Validated, normalised values of one observation (raw or corrected)."""

    kind: str
    start_utc: dt.datetime
    end_utc: dt.datetime
    elapsed_seconds: Decimal
    quantity_input: Decimal | None
    quantity_good: Decimal | None
    quantity_scrap: Decimal | None
    person_active_seconds: tuple[Decimal, ...]
    machine_busy_seconds: Decimal | None
    waiting_seconds: Decimal | None
    setup_seconds: Decimal | None
    batch_size: Decimal | None

    def correctable(self) -> dict[str, Any]:
        """JSON form of the correctable fields (decimals as text, times ISO UTC)."""

        def t(d: Decimal | None) -> str | None:
            return None if d is None else str(d)

        return {
            "start_utc": self.start_utc.isoformat(),
            "end_utc": self.end_utc.isoformat(),
            "quantity_input": t(self.quantity_input),
            "quantity_good": t(self.quantity_good),
            "quantity_scrap": t(self.quantity_scrap),
            "person_active_seconds": [str(s) for s in self.person_active_seconds],
            "machine_busy_seconds": t(self.machine_busy_seconds),
            "waiting_seconds": t(self.waiting_seconds),
            "setup_seconds": t(self.setup_seconds),
            "batch_size": t(self.batch_size),
        }


def validate_observation(kind: str, values: Mapping[str, Any]) -> ObservationValues:
    """TC02 step 4 (pure). ``values`` uses the correctable field names."""
    if kind not in ObservationKind.values:
        refuse(R4.INVALID, field="observation_kind")
    start = _when(values.get("start_utc"), field="start_utc")
    end = _when(values.get("end_utc"), field="end_utc")
    if end <= start:
        refuse(R4.OBSERVATION_INVALID_INTERVAL, field="end_utc", detail="the end is after the start")
    elapsed = Decimal(str((end - start).total_seconds())).quantize(_SEC)
    persons_in = values.get("person_active_seconds") or []
    if not isinstance(persons_in, (list, tuple)) or len(persons_in) > 99:
        refuse(R4.INVALID, field="person_active_seconds")
    persons = tuple(_seconds(p, field="person_active_seconds") or Decimal(0) for p in persons_in)
    if kind == ObservationKind.WAIT and persons:
        refuse(R4.WAIT_HAS_PERSONS, field="person_active_seconds", detail="a wait has no person seconds")
    machine = _seconds(values.get("machine_busy_seconds"), field="machine_busy_seconds")
    waiting = _seconds(values.get("waiting_seconds"), field="waiting_seconds")
    setup = _seconds(values.get("setup_seconds"), field="setup_seconds")
    for name, v in (
        ("machine_busy_seconds", machine),
        ("waiting_seconds", waiting),
        ("setup_seconds", setup),
    ):
        if v is not None and v > elapsed:
            refuse(R4.OBSERVATION_INVALID_INTERVAL, field=name, detail="longer than the elapsed time")
    if any(p > elapsed for p in persons):
        refuse(
            R4.OBSERVATION_INVALID_INTERVAL,
            field="person_active_seconds",
            detail="longer than the elapsed time",
        )
    q_in = decimal_text(values.get("quantity_input"), field="quantity_input")
    q_good = decimal_text(values.get("quantity_good"), field="quantity_good")
    q_scrap = decimal_text(values.get("quantity_scrap"), field="quantity_scrap")
    if q_in is not None and (q_good or 0) + (q_scrap or 0) > q_in:
        refuse(R4.OBSERVATION_QUANTITY_INCONSISTENT, field="quantity_input", detail="input >= good + scrap")
    batch = decimal_text(values.get("batch_size"), field="batch_size", positive=True)
    return ObservationValues(
        kind, start, end, elapsed, q_in, q_good, q_scrap, persons, machine, waiting, setup, batch
    )


def _row_values(o: TimeObservation) -> dict[str, Any]:
    return {
        "start_utc": o.start_utc,
        "end_utc": o.end_utc,
        "quantity_input": o.quantity_input,
        "quantity_good": o.quantity_good,
        "quantity_scrap": o.quantity_scrap,
        "person_active_seconds": [Decimal(str(p)) for p in o.person_active_seconds],
        "machine_busy_seconds": o.machine_busy_seconds,
        "waiting_seconds": o.waiting_seconds,
        "setup_seconds": o.setup_seconds,
        "batch_size": o.batch_size,
    }


def effective_values(o: TimeObservation) -> ObservationValues:
    """The newest correction's values, else the raw row's (INV-04-11: the raw row is never changed)."""
    last = TimeObservationCorrection.objects.filter(observation=o).order_by("-sequence_no").first()
    return validate_observation(o.observation_kind, last.corrected_payload if last else _row_values(o))


# ------------------------------------------------------------------------------------------- durations
def _min(seconds: Decimal) -> Decimal:
    return seconds / SIXTY


def observation_durations(v: ObservationValues) -> dict[str, Decimal | None]:
    """The five separate durations one observation contributes (minutes; ``None`` = not measured here). Person
    seconds of several persons add up to person-seconds (TC03); the five kinds never add up."""
    out: dict[str, Decimal | None] = dict.fromkeys(DURATIONS)
    person = sum(v.person_active_seconds, Decimal(0))
    if v.kind in UNIT_KINDS and v.quantity_good:
        out["person_min_per_unit"] = _min(person) / v.quantity_good
        if v.machine_busy_seconds is not None:
            out["machine_min_per_unit"] = _min(v.machine_busy_seconds) / v.quantity_good
    elif v.kind == ObservationKind.SETUP:
        out["setup_person_min_per_batch"] = _min(person)
        if v.machine_busy_seconds is not None:
            out["setup_machine_min_per_batch"] = _min(v.machine_busy_seconds)
    elif v.kind == ObservationKind.WAIT:
        out["wait_calendar_min"] = _min(
            v.waiting_seconds if v.waiting_seconds is not None else v.elapsed_seconds
        )
    return out


def median(values: list[Decimal]) -> Decimal:
    s = sorted(values)
    n = len(s)
    mid = n // 2
    return s[mid] if n % 2 else (s[mid - 1] + s[mid]) / 2


def statistics(samples: Iterable[Mapping[str, Decimal | None]]) -> dict[str, dict[str, Any]]:
    """Per duration: count, median, min, max, range (text, 4 decimals). No "sufficient sample" verdict: the
    sampling rule is DEC-011 (C-117)."""
    rows = list(samples)
    out: dict[str, dict[str, Any]] = {}
    for d in DURATIONS:
        vals = [r[d] for r in rows if r.get(d) is not None]
        clean = [v for v in vals if v is not None]
        if not clean:
            out[d] = {"count": 0, "median": None, "min": None, "max": None, "range": None}
            continue
        out[d] = {
            "count": len(clean),
            "median": _q(median(clean)),
            "min": _q(min(clean)),
            "max": _q(max(clean)),
            "range": _q(max(clean) - min(clean)),
        }
    return out


def _q(x: Decimal) -> str:
    return str(x.quantize(_MIN, rounding=ROUND_HALF_EVEN))


def included_observations(study: TimeStudy) -> list[TimeObservation]:
    """Observations that count: not excluded (APPROVED exclusion) and not a reason-coded event."""
    return list(
        TimeObservation.objects.filter(time_study=study)
        .exclude(exclusion=Exclusion.APPROVED)
        .exclude(observation_kind__in=REASON_KINDS)
        .order_by("start_utc", "id")
    )


def study_sample(study: TimeStudy) -> tuple[list[dict[str, Decimal | None]], list[TimeObservation]]:
    obs = included_observations(study)
    return [observation_durations(effective_values(o)) for o in obs], obs


# ------------------------------------------------------------------------------------------- study
def _study_write(uow: UnitOfWork, verb: str, event: str, s: TimeStudy, **kw: Any) -> None:
    record4(
        uow,
        resource=STUDY_RES,
        verb=verb,
        event=event,
        obj=s,
        payload={"id": str(s.pk), "study_no": s.study_no, "status": s.status},
        after={"status": s.status},
        **kw,
    )


def create_study(
    caller: Caller,
    *,
    opc_operation_id: uuid.UUID,
    purpose: str,
    observation_type: str,
    observer_ids: Iterable[uuid.UUID] = (),
    method_text: str = "",
    output_uom: str | None = None,
    resource_config: Mapping[str, Any] | None = None,
    planned_sample_note: str = "",
    request_id: uuid.UUID | None = None,
) -> TimeStudy:
    authorize(caller, MANAGE)
    why = text(purpose, field="purpose", max_len=2000, required=True, min_len=3)
    if observation_type not in ObservationType.values:
        refuse(R4.INVALID, field="observation_type")
    config = dict(resource_config or {})
    _no_identity(config, field="resource_config")
    if output_uom and not MaterialUom.objects.filter(code=output_uom).exists():
        refuse(R4.INVALID, field="output_uom")
    observers = sorted({str(uuid.UUID(str(u))) for u in observer_ids})
    op = OpcOperation.objects.filter(pk=opc_operation_id).first()
    if op is None:
        raise NotFound()
    rev = OpcRevision.objects.get(pk=op.opc_revision_id)
    if rev.status not in ("DRAFT", "APPROVED"):
        refuse(
            R4.STATE_NOT_ALLOWED, field="opc_operation_id", detail="a study measures a DRAFT / APPROVED route"
        )
    with unit_of_work(caller.context(request_id)) as uow:
        s = TimeStudy.objects.create(
            study_no=next_number4("time_study"),
            opc_operation=op,
            opc_revision=rev,
            style_revision_id=rev.style_revision_id,
            purpose=why,
            observation_type=observation_type,
            method_text=text(method_text, field="method_text", max_len=2000),
            output_uom_id=output_uom or None,
            resource_config=config,
            planned_sample_note=text(planned_sample_note, field="planned_sample_note", max_len=2000),
            owner_id=caller.user_id,
            observer_ids=observers,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        s.refresh_from_db()
        _study_write(uow, "create", "created", s, scope={"observers": len(observers)})
    return s


def _move_study(
    caller: Caller,
    study_id: uuid.UUID,
    target: str,
    *,
    verb: str,
    event: str,
    expected_version: int,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> TimeStudy:
    decision = authorize(caller, MANAGE)
    note = reason4(reason) if target == StudyStatus.CANCELLED else ""
    with unit_of_work(caller.context(request_id)) as uow:
        s = lock(TimeStudy, study_id)
        check_version(s, expected_version)
        before = s.status
        edge4(STUDY, before, target)
        values: dict[str, Any] = {"status": target, "updated_by_id": caller.user_id}
        if target == StudyStatus.CLOSED:
            values["closed_at"] = Now()
        if target == StudyStatus.CANCELLED:
            values["cancel_reason"] = note
        TimeStudy.objects.filter(pk=s.pk).update(**values)
        s.refresh_from_db()
        _study_write(uow, verb, event, s, before={"status": before}, reason=note, scope=via_role(decision))
    return s


def start_study(caller: Caller, study_id: uuid.UUID, *, expected_version: int, **kw: Any) -> TimeStudy:
    return _move_study(
        caller,
        study_id,
        StudyStatus.COLLECTING,
        verb="start",
        event="started",
        expected_version=expected_version,
        **kw,
    )


def close_study(caller: Caller, study_id: uuid.UUID, *, expected_version: int, **kw: Any) -> TimeStudy:
    return _move_study(
        caller,
        study_id,
        StudyStatus.CLOSED,
        verb="close",
        event="closed",
        expected_version=expected_version,
        **kw,
    )


def cancel_study(
    caller: Caller, study_id: uuid.UUID, *, expected_version: int, reason: str, **kw: Any
) -> TimeStudy:
    return _move_study(
        caller,
        study_id,
        StudyStatus.CANCELLED,
        verb="cancel",
        event="cancelled",
        expected_version=expected_version,
        reason=reason,
        **kw,
    )


# ------------------------------------------------------------------------------------------- observations
def _exclusion_allowed(s: TimeStudy) -> None:
    """REV-0422: the included sample set changes only while the study collects."""
    if s.status == StudyStatus.CLOSED:
        refuse(R4.STUDY_CLOSED, field="exclusion", detail="the study is closed; its sample set is frozen")
    if s.status != StudyStatus.COLLECTING:
        refuse(R4.STUDY_NOT_COLLECTING, field="exclusion")


def _study_of(observation_id: uuid.UUID) -> uuid.UUID:
    study_id = (
        TimeObservation.objects.filter(pk=observation_id).values_list("time_study_id", flat=True).first()
    )
    if study_id is None:
        raise NotFound()
    return study_id


def _observer_scope(caller: Caller, s: TimeStudy) -> None:
    if caller.user_id != s.owner_id and str(caller.user_id) not in (s.observer_ids or []):
        refuse(
            R4.OBSERVER_NOT_OF_STUDY, field="time_study", detail="only the owner or a listed observer records"
        )


def _obs_write(uow: UnitOfWork, verb: str, event: str, o: TimeObservation, **kw: Any) -> None:
    record4(
        uow,
        resource=OBS_RES,
        verb=verb,
        event=event,
        obj=o,
        payload={
            "id": str(o.pk),
            "time_study_id": str(o.time_study_id),
            "kind": o.observation_kind,
            "exclusion": o.exclusion,
        },
        **kw,
    )


def record_observation(
    caller: Caller,
    study_id: uuid.UUID,
    *,
    idempotency_key: uuid.UUID,
    observation_kind: str,
    start_utc: Any,
    end_utc: Any,
    reason_code: str = "",
    quantity_input: Any = None,
    quantity_good: Any = None,
    quantity_scrap: Any = None,
    person_active_seconds: Iterable[Any] = (),
    machine_busy_seconds: Any = None,
    waiting_seconds: Any = None,
    setup_seconds: Any = None,
    batch_ref: str = "",
    batch_size: Any = None,
    machine_ref: str = "",
    condition_note: str = "",
    skill_status: str = SkillStatus.UNKNOWN,
    source_hash: str = "",
    operator_no: int | None = None,
    request_id: uuid.UUID | None = None,
) -> tuple[TimeObservation, bool]:
    """Append one raw observation. Returns ``(row, created)``; the same key with the same values returns the
    stored row unchanged (``created`` False). ``operator_no`` (DEC-011 item 1) is the operator's number
    inside this study - a label to count distinct operators, never a person's identity (DEC-080)."""
    authorize(caller, RECORD)
    key = uuid.UUID(str(idempotency_key))
    v = validate_observation(
        observation_kind,
        {
            "start_utc": start_utc,
            "end_utc": end_utc,
            "quantity_input": quantity_input,
            "quantity_good": quantity_good,
            "quantity_scrap": quantity_scrap,
            "person_active_seconds": list(person_active_seconds),
            "machine_busy_seconds": machine_busy_seconds,
            "waiting_seconds": waiting_seconds,
            "setup_seconds": setup_seconds,
            "batch_size": batch_size,
        },
    )
    code = text(reason_code, field="reason_code", max_len=32)
    if observation_kind in REASON_KINDS and not code:
        refuse(R4.REQUIRED, field="reason_code")
    if skill_status not in SkillStatus.values:
        refuse(R4.INVALID, field="skill_status")
    if operator_no is not None and (
        isinstance(operator_no, bool) or not isinstance(operator_no, int) or not 1 <= operator_no <= 99
    ):
        refuse(R4.INVALID, field="operator_no", detail="the operator's number in this study, 1..99")
    other = {
        "operator_no": operator_no,
        "reason_code": code,
        "batch_ref": text(batch_ref, field="batch_ref", max_len=64),
        "machine_ref": text(machine_ref, field="machine_ref", max_len=64),
        "condition_note": text(condition_note, field="condition_note", max_len=2000),
        "skill_status": skill_status,
        "source_hash": text(source_hash, field="source_hash", max_len=64),
    }
    s = TimeStudy.objects.filter(pk=study_id).first()
    if s is None:
        raise NotFound()
    _observer_scope(caller, s)
    existing = TimeObservation.objects.filter(time_study=s, idempotency_key=key).first()
    if existing is not None:
        return _replayed(existing, observation_kind, v, other, caller), False
    with unit_of_work(caller.context(request_id)) as uow:
        s = lock(TimeStudy, study_id)
        if s.status != StudyStatus.COLLECTING:
            refuse(R4.STUDY_NOT_COLLECTING, field="time_study")
        again = TimeObservation.objects.filter(time_study=s, idempotency_key=key).first()
        if again is not None:  # pragma: no cover - a concurrent replay committed between the two reads
            return _replayed(again, observation_kind, v, other, caller), False
        o = TimeObservation.objects.create(
            time_study=s,
            observation_kind=observation_kind,
            start_utc=v.start_utc,
            end_utc=v.end_utc,
            elapsed_seconds=v.elapsed_seconds,
            quantity_input=v.quantity_input,
            quantity_good=v.quantity_good,
            quantity_scrap=v.quantity_scrap,
            person_active_seconds=[float(p) for p in v.person_active_seconds],
            operator_count=len(v.person_active_seconds),
            machine_busy_seconds=v.machine_busy_seconds,
            waiting_seconds=v.waiting_seconds,
            setup_seconds=v.setup_seconds,
            batch_size=v.batch_size,
            observer_id=caller.user_id,
            idempotency_key=key,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
            **other,
        )
        o.refresh_from_db()
        _obs_write(uow, "record", "recorded", o, scope={"operator_count": o.operator_count})
    return o, True


def _replayed(
    o: TimeObservation, kind: str, v: ObservationValues, other: Mapping[str, Any], caller: Caller
) -> TimeObservation:
    same = (
        o.observation_kind == kind
        and o.observer_id == caller.user_id
        and validate_observation(kind, _row_values(o)) == v
        and all(getattr(o, k) == val for k, val in other.items())
    )
    if not same:
        refuse(R4.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
    return o


def correct_observation(
    caller: Caller,
    observation_id: uuid.UUID,
    *,
    idempotency_key: uuid.UUID,
    corrected: Mapping[str, Any],
    reason: str,
    request_id: uuid.UUID | None = None,
) -> tuple[TimeObservationCorrection, bool]:
    """A new numbered correction with the full corrected values (the raw row never changes, INV-04-11)."""
    authorize(caller, RECORD)
    key = uuid.UUID(str(idempotency_key))
    note = reason4(reason)
    unknown = set(corrected) - set(CORRECTABLE)
    if unknown:
        refuse(
            R4.OBSERVATION_IMMUTABLE, field=sorted(unknown)[0], detail="only measured values are corrected"
        )
    o = TimeObservation.objects.filter(pk=observation_id).select_related("time_study").first()
    if o is None:
        raise NotFound()
    _observer_scope(caller, o.time_study)
    base = effective_values(o).correctable()
    merged = {**base, **dict(corrected)}
    v = validate_observation(o.observation_kind, merged)
    payload = v.correctable()
    existing = TimeObservationCorrection.objects.filter(observation=o, idempotency_key=key).first()
    if existing is not None:
        if existing.corrected_payload != payload or existing.reason != note:
            refuse(R4.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
        return existing, False
    with unit_of_work(caller.context(request_id)) as uow:
        s = lock(TimeStudy, o.time_study_id)
        if s.status != StudyStatus.COLLECTING:
            refuse(R4.STUDY_NOT_COLLECTING, field="time_study")
        o = lock(TimeObservation, observation_id)
        last = (
            TimeObservationCorrection.objects.filter(observation=o).aggregate(m=Max("sequence_no"))["m"] or 0
        )
        c = TimeObservationCorrection.objects.create(
            observation=o,
            sequence_no=last + 1,
            corrected_payload=payload,
            reason=note,
            idempotency_key=key,
            created_by_id=caller.user_id,
        )
        record4(
            uow,
            resource=OBS_RES,
            verb="correct",
            event="corrected",
            obj=o,
            payload={"id": str(o.pk), "time_study_id": str(o.time_study_id), "sequence_no": c.sequence_no},
            reason=note,
            scope={"correction_id": str(c.pk), "fields": sorted(corrected)},
        )
    return c, True


def flag_anomaly(
    caller: Caller,
    observation_id: uuid.UUID,
    *,
    reason: str,
    expected_version: int,
    request_exclusion: bool = False,
    request_id: uuid.UUID | None = None,
) -> TimeObservation:
    """Flag (never cleared) and optionally request the exclusion from analysis (TC04)."""
    authorize(caller, RECORD)
    note = reason4(reason)
    study_id = _study_of(observation_id)
    with unit_of_work(caller.context(request_id)) as uow:
        s = lock(TimeStudy, study_id)  # lock order: study, then observation (as corrections)
        o = lock(TimeObservation, observation_id)
        check_version(o, expected_version)
        _observer_scope(caller, s)
        values: dict[str, Any] = {"updated_by_id": caller.user_id}
        if not o.anomaly_flag:
            values.update(anomaly_flag=True, anomaly_reason=note)
        if request_exclusion:
            _exclusion_allowed(s)
            edge4(EXCLUSION, o.exclusion, Exclusion.REQUESTED, field="exclusion")
            values.update(
                exclusion=Exclusion.REQUESTED,
                exclusion_requested_by_id=caller.user_id,
                exclusion_requested_at=Now(),
            )
        if len(values) == 1:
            refuse(R4.STATE_NOT_ALLOWED, field="anomaly_flag", detail="already flagged")
        TimeObservation.objects.filter(pk=o.pk).update(**values)
        o.refresh_from_db()
        _obs_write(
            uow,
            "flag",
            "exclusion_requested" if request_exclusion else "anomaly_flagged",
            o,
            reason=note,
            after={"anomaly_flag": True, "exclusion": o.exclusion},
        )
    return o


def decide_exclusion(
    caller: Caller,
    observation_id: uuid.UUID,
    *,
    approve: bool,
    reason: str,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> TimeObservation:
    decision = authorize(caller, REVIEW)
    note = reason4(reason)
    target = Exclusion.APPROVED if approve else Exclusion.REJECTED
    study_id = _study_of(observation_id)
    with unit_of_work(caller.context(request_id)) as uow:
        s = lock(TimeStudy, study_id)
        o = lock(TimeObservation, observation_id)
        check_version(o, expected_version)
        _exclusion_allowed(s)
        not_same(caller, o.observer_id, R4.DECIDER_IS_OBSERVER, field="observation")
        not_same(caller, o.exclusion_requested_by_id, R4.DECIDER_IS_PROPOSER, field="observation")
        edge4(EXCLUSION, o.exclusion, target, field="exclusion")
        TimeObservation.objects.filter(pk=o.pk).update(
            exclusion=target,
            exclusion_decided_by_id=caller.user_id,
            exclusion_decided_at=Now(),
            exclusion_reason=note,
            updated_by_id=caller.user_id,
        )
        o.refresh_from_db()
        _obs_write(
            uow,
            "decide_exclusion",
            "exclusion_decided",
            o,
            reason=note,
            before={"exclusion": Exclusion.REQUESTED},
            after={"exclusion": o.exclusion, "sample_set_sha256": sample_hash(included_observations(s))},
            scope=via_role(decision),
        )
    return o


def evaluate_study(caller: Caller, study_id: uuid.UUID) -> dict[str, Any]:
    """Side-effect free evaluation: per duration count / median / min / max / range of the included
    observations (effective values), how many were excluded, the distinct operator numbers and the DEC-011
    item 1 verdict (``sampling_rule_met``; per duration the shortfall). No standard."""
    authorize(caller, READ)
    s = TimeStudy.objects.filter(pk=study_id).first()
    if s is None:
        raise NotFound()
    samples, obs = study_sample(s)
    total = TimeObservation.objects.filter(time_study=s).count()
    excluded = TimeObservation.objects.filter(time_study=s, exclusion=Exclusion.APPROVED).count()
    short = sampling_shortfall(samples, [o.operator_no for o in obs])
    return {
        "distinct_operators": len({o.operator_no for o in obs if o.operator_no is not None}),
        "sampling_shortfall": short,
        "sampling_rule_met": bool(obs) and not short,
        "study_id": str(s.pk),
        "status": s.status,
        "observations": total,
        "included": len(obs),
        "excluded": excluded,
        "sample_set_sha256": sample_hash(obs),
        "statistics": statistics(samples),
    }


def sample_hash(obs: Iterable[TimeObservation]) -> str:
    return sha256_of([{"id": str(o.pk), "values": effective_values(o).correctable()} for o in obs])
