"""Labour rate runs (DEC-021 (c), P10-D8, P10-D9, INV-10-16): which rows a run reads, its refusals, whether
the rate is hidden, and the amount for the proposal in ``costing.rates``.

* **Members** = everybody with an approved skill of the class on ``as_of``, learners too, whose roster entry
  is active now. A skill that has ended since then still counts for its days; a revoked one does not.
* **Minutes** = per member, the whole pay period (the Jalali year of ``as_of``) in the calendar and crew he is
  assigned to on ``as_of``. So a person who joined, left or changed crew during the year has the minutes of a
  full year, like his pay (our own choice). Nothing is guessed: no single assignment on ``as_of``, a day of
  the year without an APPROVED calendar (the first is named) and a short day without hours refuse the run. A
  replaced calendar revision counts for no day, also not for the days that only it covered: a revision that
  starts in the middle of a year must be followed by one that covers the year.
* **A pay change that is due but not applied yet** refuses the run: its rate would rest on the old pay for
  good (REV-1282). The job of ``pay.pay_sweep`` applies it within minutes.
* **Refusals name members** (``errors[].field`` = ``member:<id>``) only to a caller who may read pay.
* **Hidden or not** is decided once, here, in the transaction of the run. The audit chain lock serialises
  every run, so two runs at the same time see each other. The answer is stored in ``reveals_pay`` and never
  changes. Every stored run that is not hidden counts as visible, also when no rate was proposed from it.
* No pay value leaves this module: a run stores none, and :func:`amount` gives the rate to ``propose_rate``.
  Reading pay here shows it to nobody, so it writes no ``hr_pay_access_log`` row; the inputs of the run name
  the records.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from collections.abc import Iterable
from decimal import Decimal
from typing import Any, Final

from django.db.models import Q
from django.views.decorators.debug import sensitive_variables

from platform_core.authz.policy import Caller, can, require_step_up
from platform_core.costing import policy as cost_policy
from platform_core.costing.p10common import authorize, day, one, today, write
from platform_core.costing.pure import MAX_AMOUNT
from platform_core.costing.read import Slice, _page
from platform_core.costing.refusals import R10
from platform_core.costing.refusals import refuse as refuse10
from platform_core.engine.errors import (
    AccessDenied,
    EngineContractError,
    FieldError,
    MfaRequired,
    ValidationFailed,
)
from platform_core.engine.uow import unit_of_work
from platform_core.engineering.opc_models import ResourceClass, ResourceKind
from platform_core.planning.capacity import load_calendars, revision_on
from platform_core.product_identity.usecase import GLOBAL_RECORD
from platform_core.workforce.models import MemberStatus, ShiftAssignment, SkillStatus, SkillValidity

from . import disclosure, policy, vault, views
from .labour import MemberInput, RunResult, attendance_minutes, calculate, period_days
from .models import LabourRateRun, LabourRateRunInput, PayRecord
from .pay import due_before_run
from .refusals import H10

RUN: Final = "hr.labour_rate.run"
LIST: Final = "costing.rate.read"
PAYROLL: Final = "hr.payroll.read"
RESOURCE: Final = "hr.labour_rate_run"
_MAX_NAMED: Final = 100  # Problem.errors
_DETAIL: Final = {
    # what is pending is said nowhere in the answer: not everybody who may start a run may know about pay
    H10.LABOUR_DATA_PENDING: "the data of this group for this day are not processed yet; try again later",
    H10.LABOUR_PAY_MISSING: "a member of the group has no pay record in force on this day",
    H10.LABOUR_ASSIGNMENT_MISSING: "a member does not have exactly one shift assignment on this day",
    H10.LABOUR_CALENDAR_NOT_APPROVED: "the whole Jalali year needs an approved calendar; first day without",
    H10.LABOUR_SHORT_DAY: "the working calendar has a short day without hours in this Jalali year; first one",
    H10.LABOUR_NO_MINUTES: "a member has no attendance minutes in this Jalali year",
}


def _refuse(caller: Caller, reason: H10, members: Iterable[uuid.UUID], first: dt.date | None = None) -> None:
    """Does nothing without members. ``first`` = the first day of the calendar with the problem; everybody who
    may start a run is told it, because it is no pay data."""
    ids = sorted(set(members))
    if not ids:
        return
    errors = [FieldError("as_of", reason.value)]
    try:
        named = can(caller, PAYROLL, GLOBAL_RECORD)
        require_step_up(caller, PAYROLL)
    except (AccessDenied, MfaRequired):
        named = False
    if named:
        errors = [FieldError(f"member:{pk}", reason.value) for pk in ids[:_MAX_NAMED]]
    detail = _DETAIL[reason] + (f": {first.isoformat()}" if first else "")
    raise ValidationFailed(detail, errors=errors)


def _group(resource_class_id: uuid.UUID, on: dt.date) -> list[uuid.UUID]:
    rows = SkillValidity.objects.filter(
        Q(valid_to__isnull=True) | Q(valid_to__gt=on),
        resource_class_id=resource_class_id,
        status__in=(SkillStatus.APPROVED, SkillStatus.EXPIRED),
        valid_from__lte=on,
        member__status=MemberStatus.ACTIVE,
    )
    return sorted(set(rows.values_list("member_id", flat=True)))


def _minutes(caller: Caller, members: list[uuid.UUID], on: dt.date) -> dict[uuid.UUID, Decimal]:
    held: dict[uuid.UUID, list[ShiftAssignment]] = defaultdict(list)
    for a in ShiftAssignment.objects.filter(
        Q(valid_to__isnull=True) | Q(valid_to__gt=on), member_id__in=members, valid_from__lte=on
    ):
        held[a.member_id].append(a)
    _refuse(caller, H10.LABOUR_ASSIGNMENT_MISSING, [m for m in members if len(held[m]) != 1])

    days = period_days(policy.PAY_PERIOD, on)
    groups: dict[tuple[uuid.UUID, str | None], list[uuid.UUID]] = defaultdict(list)
    for m in members:
        groups[held[m][0].calendar_id, held[m][0].crew_code].append(m)
    calendars = load_calendars({c for c, _crew in groups}, days[0], days[-1], approved_only=True)
    total: dict[uuid.UUID, Decimal] = {}
    bad: dict[H10, dict[uuid.UUID, dt.date]] = defaultdict(dict)  # member -> first such day
    for (calendar_id, crew), people in groups.items():
        worked = 0
        for d in days:
            rev = revision_on(calendars.get(str(calendar_id), []), d)
            got = None if rev is None else attendance_minutes(rev, d, crew)
            if got is None:
                reason = H10.LABOUR_CALENDAR_NOT_APPROVED if rev is None else H10.LABOUR_SHORT_DAY
                for m in people:
                    bad[reason].setdefault(m, d)
            else:
                worked += got
        total.update(dict.fromkeys(people, Decimal(worked)))
    for reason in (H10.LABOUR_CALENDAR_NOT_APPROVED, H10.LABOUR_SHORT_DAY):
        _refuse(caller, reason, bad[reason], min(bad[reason].values(), default=None))
    _refuse(caller, H10.LABOUR_NO_MINUTES, [m for m, n in total.items() if n == 0])
    return total


@sensitive_variables()
def _inputs(records: Iterable[tuple[PayRecord, Decimal]]) -> list[MemberInput]:
    return [
        MemberInput(
            r.member_id,
            r.pk,
            minutes,
            vault.unseal(
                r.salary_value_encrypted, key_ref=r.salary_value_key_ref, request_id=r.source_request_id
            ),
        )
        for r, minutes in records
    ]


@sensitive_variables()
def _reveals(new: list[MemberInput]) -> bool:
    """Would the rate of this group, together with the visible ones, give somebody's pay away? The pay behind
    the visible rates is decrypted here, each record once, and kept in local variables only."""
    below = cost_policy.SMALL_GROUP_BELOW
    if below is None:
        return True
    rows = list(
        LabourRateRunInput.objects.filter(
            run__reveals_pay=False, run__small_group=False, run__member_count__gte=max(below, 2)
        )
        .order_by("run__pay_as_of", "run__created_at", "run_id")
        .values_list("run_id", "member_id", "pay_record_id")
    )
    paid = {m.pay_record_id: float(m.salary_value) for m in new}
    older = {record for _run, _member, record in rows} - set(paid)
    for r in PayRecord.objects.filter(pk__in=older):
        value = vault.unseal(
            r.salary_value_encrypted, key_ref=r.salary_value_key_ref, request_id=r.source_request_id
        )
        paid[r.pk] = float(value)
    visible: dict[uuid.UUID, dict[uuid.UUID, float]] = defaultdict(dict)
    for run_id, member_id, record in rows:
        visible[run_id][member_id] = paid[record]
    return disclosure.reveals(
        list(visible.values()), {m.member_id: paid[m.pay_record_id] for m in new}, below=below
    )


def create_labour_rate_run(
    caller: Caller, *, resource_class_id: Any, as_of: Any, request_id: uuid.UUID | None = None
) -> LabourRateRun:
    """The rate itself is not in the answer; it appears when somebody proposes a rate from the run."""
    authorize(caller, RUN)
    on = day(as_of, field="as_of")
    if not dt.date(1900, 1, 1) <= on <= today():
        refuse10(R10.INVALID, field="as_of", detail="a day up to today: a run uses real pay")
    with unit_of_work(caller.context(request_id)) as uow:
        cls = one(ResourceClass.objects.all(), resource_class_id, field="resource_class_id")
        if cls.kind != ResourceKind.SKILL:
            refuse10(R10.RATE_CLASS_MISMATCH, field="resource_class_id")
        members = _group(cls.pk, on)
        if not members:
            raise ValidationFailed(
                "nobody has this skill on this day",
                errors=[FieldError("resource_class_id", H10.LABOUR_GROUP_EMPTY.value)],
            )
        _refuse(caller, H10.LABOUR_DATA_PENDING, due_before_run(members, on))
        records = {
            r.member_id: r
            for r in PayRecord.objects.filter(member_id__in=members, effective_from__lte=on).order_by(
                "effective_from"
            )
        }  # the newest one wins
        _refuse(caller, H10.LABOUR_PAY_MISSING, set(members) - set(records))
        minutes = _minutes(caller, members, on)
        result, reveals = _calculate([(records[m], minutes[m]) for m in members], cls.pk, on)
        small = cost_policy.pay_restricted(result.member_count, flagged_small=False)
        run = LabourRateRun.objects.create(
            resource_class=cls,
            pay_as_of=on,
            member_count=result.member_count,
            total_minutes=result.total_minutes,
            rule_version=policy.LABOUR_RULE_VERSION,
            input_hash=result.input_hash,
            small_group=small,
            reveals_pay=reveals,
            created_by_id=caller.user_id,
        )
        LabourRateRunInput.objects.bulk_create(
            LabourRateRunInput(run=run, seq=n, member_id=m, pay_record=records[m], minutes=minutes[m])
            for n, m in enumerate(members, 1)
        )
        # without the outcome and the member count: neither audit readers nor consumers need them
        write(uow, RESOURCE, "create", "created", run, resource_class_id=cls.pk)
    return run


@sensitive_variables()
def _calculate(
    records: list[tuple[PayRecord, Decimal]], class_id: uuid.UUID, on: dt.date
) -> tuple[RunResult, bool]:
    """With the answer whether the rate gives pay away. The pay itself stays in this function."""
    rows = _inputs(records)
    result = calculate(
        rows, resource_class_id=class_id, pay_as_of=on, rule_version=policy.LABOUR_RULE_VERSION
    )
    if result.amount_rial > MAX_AMOUNT:  # told to HR here, so no later refusal depends on the amount
        refuse10(R10.INVALID, field="as_of", detail="the rate is above the technical limit")
    small = cost_policy.pay_restricted(result.member_count, flagged_small=False)
    return result, small or _reveals(rows)


@sensitive_variables()
def amount(run: LabourRateRun) -> Decimal:
    """The rate of a stored run, computed again from the records it names (INV-10-16)."""
    rows = LabourRateRunInput.objects.filter(run=run).select_related("pay_record")
    result = calculate(
        _inputs((i.pay_record, i.minutes) for i in rows),
        resource_class_id=run.resource_class_id,
        pay_as_of=run.pay_as_of,
        rule_version=run.rule_version,
    )
    if result.input_hash != run.input_hash or result.amount_rial > MAX_AMOUNT:
        raise EngineContractError("the inputs of a labour rate run do not give its hash")
    return result.amount_rial


def list_labour_rate_runs(
    caller: Caller,
    *,
    resource_class_id: uuid.UUID | None = None,
    after: uuid.UUID | None = None,
    limit: int = 50,
) -> Slice[dict[str, Any]]:
    """For the person who proposes a rate: no member count, no minutes, no amount."""
    authorize(caller, LIST)
    qs = LabourRateRun.objects.all()
    if resource_class_id is not None:
        qs = qs.filter(resource_class_id=resource_class_id)
    return _page(qs, after, limit).map(views.labour_rate_run_item)
