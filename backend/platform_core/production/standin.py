"""The supervisor of a shift is absent, and the handover of the shift before waits for him (DEC-161 (a),
APPROVED 2026-12-30, switched in ``policy.APPROVED``).

The production manager names another supervisor of that line, with a written reason; the new one accepts or
disputes like any other (:func:`~.shifts.decide_handover`). The manager never decides himself and names no
production manager, and who handed over never takes over. The one who was replaced loses what belongs to the
supervisor of this shift: deciding the waiting handover and withdrawing the shift. What anybody recorded stays
his: the person who opened the shift, presence, targets, entries and figures do not change.

A handover may wait longer than the shift itself, so a closed shift can get another supervisor as well.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz import policy as authz
from platform_core.authz.policy import Caller, RecordScope
from platform_core.engine.errors import AccessDenied
from platform_core.identity.models import AssignmentStatus, RoleAssignment, User
from platform_core.workforce.namesakes import name_mark, plain

from .models import ShiftHandover, ShiftInstance
from .p7common import (
    authorize,
    changing,
    check_version,
    grants_on,
    line_scope,
    policy_in_force,
    reason7,
    record7,
    uuid7,
)
from .refusals import R7, SUPERVISOR, refuse
from .shifts import MANAGE, find_shift, next_shift

_LINE: Final = "line_supervisor"
_MANAGER: Final = "production_manager"


def _roles_on(user_id: uuid.UUID, scope: RecordScope) -> set[str]:
    """The roles by which this person manages the shifts of the line now; none for a disabled account."""
    grants = authz.effective_grants(user_id, MANAGE)
    facts = authz._facts(user_id, grants)
    return {g.role_code for g in grants if authz.grant_allows(g, scope, facts)}


def _manager_only(caller: Caller, shift: ShiftInstance) -> None:
    scope = line_scope(shift.line_id)
    authorize(caller, MANAGE, scope)
    if _MANAGER not in {g.role_code for g in grants_on(caller, MANAGE, scope)}:
        raise AccessDenied("only the production manager names another supervisor of a shift")


def waiting(shift: ShiftInstance) -> list[ShiftHandover]:
    """The handovers that wait for the supervisor of ``shift``, oldest first."""
    rows = ShiftHandover.objects.select_related("shift_instance").filter(
        status="SUBMITTED",
        shift_instance__line_id=shift.line_id,
        shift_instance__business_date__lt=shift.business_date,
    )
    return [h for h in rows.order_by("submitted_at", "pk") if _receives(shift, h)]


def _receives(shift: ShiftInstance, handover: ShiftHandover) -> bool:
    following = next_shift(handover.shift_instance)
    return following is not None and following.pk == shift.pk


def _fit(shift: ShiftInstance, user_id: uuid.UUID, caller: Caller, givers: Iterable[uuid.UUID]) -> R7 | None:
    """Why this person cannot take over; ``None``: he can."""
    roles = _roles_on(user_id, line_scope(shift.line_id))
    if user_id == caller.user_id or _MANAGER in roles:
        return R7.SUPERVISOR_IS_MANAGER
    if _LINE not in roles:
        return R7.SUPERVISOR_NOT_OF_LINE
    return R7.SUPERVISOR_HANDED_OVER if user_id in set(givers) else None


@dataclass(frozen=True)
class Candidate:
    user_id: uuid.UUID
    display_name: str
    name_mark: str | None  # the username, only when another active user has the same name


@dataclass(frozen=True)
class SupervisorChoice:
    shift: ShiftInstance
    supervisor: User
    handovers: list[ShiftHandover]
    candidates: list[Candidate]


def supervisor_choice(caller: Caller, shift_instance_id: Any) -> SupervisorChoice:
    """What the production manager needs before he decides: which handovers wait, and who may take over.
    Nobody is offered while none waits."""
    shift = find_shift(caller, MANAGE, shift_instance_id)
    _manager_only(caller, shift)
    policy_in_force().require(SUPERVISOR)
    open_ones = waiting(shift)
    people: list[Candidate] = []
    if open_ones:
        named = RoleAssignment.objects.filter(role__code=_LINE, status=AssignmentStatus.ACTIVE)
        rows = User.objects.filter(pk__in=named.values("user_id")).exclude(pk=shift.supervisor_id)
        givers = {h.given_by_id for h in open_ones}
        rows = rows.annotate(label=plain("display_name")).annotate(mark=name_mark("label", ""))
        named_ = rows.order_by("display_name", "pk").values_list("pk", "display_name", "mark")
        people = [Candidate(*u) for u in named_ if _fit(shift, u[0], caller, givers) is None]
    return SupervisorChoice(shift, User.objects.get(pk=shift.supervisor_id), open_ones, people)


def replace_supervisor(
    caller: Caller,
    shift_instance_id: Any,
    *,
    supervisor_user_id: Any,
    reason: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> ShiftInstance:
    """Another supervisor for this shift, as long as a handover waits for the present one. Every write holds
    the lock of the audit chain, so it never crosses a decision on the handover: whoever comes second finds
    no handover waiting, or is not the supervisor any more."""
    shift = find_shift(caller, MANAGE, shift_instance_id)

    def may() -> None:
        _manager_only(caller, shift)
        policy_in_force().require(SUPERVISOR)

    may()
    new, why = uuid7(supervisor_user_id, field="supervisor_user_id"), reason7(reason)
    with changing(caller, None, may, request_id) as uow:
        shift.refresh_from_db()
        check_version(shift, expected_version)
        open_ones = waiting(shift)
        if not open_ones:
            refuse(R7.NO_HANDOVER_WAITS, detail="no handover waits for the supervisor of this shift")
        if new == shift.supervisor_id:
            refuse(R7.INVALID, field="supervisor_user_id", detail="he is its supervisor already")
        unfit = _fit(shift, new, caller, (h.given_by_id for h in open_ones))
        if unfit is not None:
            refuse(unfit, field="supervisor_user_id")
        old = shift.supervisor_id
        ShiftInstance.objects.filter(pk=shift.pk).update(
            supervisor_id=new,
            replaced_supervisor_id=old,
            supervisor_replaced_by_id=caller.user_id,
            supervisor_replaced_at=Now(),
            supervisor_replace_reason=why,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        shift.refresh_from_db()
        record7(
            uow,
            "production.shift",
            "replace_supervisor",
            "supervisor_replaced",
            shift,
            {"shift_instance_id": shift.pk, "line_id": shift.line_id},
            before={"supervisor_id": str(old)},
            after={"supervisor_id": str(new), "waiting_handover_ids": [str(h.pk) for h in open_ones]},
            reason=why,
        )
    return shift
