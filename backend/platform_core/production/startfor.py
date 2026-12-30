"""What the supervisor of a line reads before he starts work for other people (DEC-160 (a), APPROVED
2026-12-30): who can help, and what the start of one operation will check. Read only.

Both need the right of the start itself, ``production.activity.record``, for the **line** (:func:`line_scope`
without an owner), so an operator, who holds it for his own work only, reads neither.

* :func:`helpers`: people whose home line is another one, or who have none. Those of the own line are in the
  list of people he may read already. Only by a part of the name, so nobody lists the whole factory, and only
  what is needed to choose: name, id, home line, at work now or not, and the username of who shares his name
  with another active user (``workforce.namesakes``). Neither where nor on what.
* :func:`start_needs`: of a person only yes or no. Which skill is missing, since when or why (no record,
  expired, revoked, learner) is not said, and neither is the name of the skill the operation asks for.

The start checks everything again; nothing here allows or refuses one.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Final

from django.db.models import Exists, OuterRef

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engineering.opc_models import ResourceClass, ResourceKind
from platform_core.resources.models import LineInstance
from platform_core.workforce.models import MemberStatus, WorkforceMember
from platform_core.workforce.namesakes import FROM, TO, name_mark, plain

from .facts import required_classes, skilled
from .floor import RECORD, active_people, most_people
from .models import ActivityParticipant, BatchOperation, ReworkOrder
from .p7common import authorize, line_scope, uuid7, uuids7
from .refusals import R7, refuse

MOST: Final = 20  # rows of one answer, and people of one question (contract)
SHORTEST: Final = 2
_OPEN: Final = ("OPEN", "IN_PROGRESS")


@dataclass(frozen=True)
class Helper:
    member_id: uuid.UUID
    display_label: str
    home_line_id: uuid.UUID | None
    home_line_title_fa: str | None
    busy: bool
    name_mark: str | None  # the username, only when another active user has the same name


def helpers(caller: Caller, line_id: Any, q: Any) -> tuple[list[Helper], bool]:
    """Active people of other lines whose name holds ``q``, by name; and whether there are more."""
    line = uuid7(line_id, field="line_id")
    authorize(caller, RECORD, line_scope(line))
    if not LineInstance.objects.filter(pk=line).exists():
        raise NotFound()
    part = q.strip() if isinstance(q, str) else ""
    if not SHORTEST <= len(part) <= 64 or "\x00" in part:  # PostgreSQL has no NUL in a text (REV-1942)
        refuse(R7.INVALID, field="q", detail=f"a part of the name, {SHORTEST} to 64 characters")
    at_work = ActivityParticipant.objects.filter(member=OuterRef("pk"), to_at__isnull=True)
    rows = (
        WorkforceMember.objects.filter(status=MemberStatus.ACTIVE)
        .exclude(home_line_id=line)
        .annotate(label=plain("display_label"), busy=Exists(at_work))
        .annotate(mark=name_mark("label", "user"))
        .filter(label__contains=part.translate(str.maketrans(FROM, TO)).lower())
        .order_by("display_label", "pk")
        .values_list("pk", "display_label", "home_line_id", "home_line__title_fa", "busy", "mark")
    )
    found = [Helper(*r) for r in rows[: MOST + 1]]
    return found[:MOST], len(found) > MOST


@dataclass(frozen=True)
class StartNeeds:
    batch_operation_id: uuid.UUID
    max_persons: int
    machine_classes: Sequence[ResourceClass]
    skill_needed: bool
    people: Sequence[tuple[uuid.UUID, bool]]  # has every skill the operation asks for


def start_needs(
    caller: Caller, batch_operation_id: Any, *, member_ids: Any = (), rework_order_id: Any = None
) -> StartNeeds:
    """For work that can still begin; ``rework_order_id``: for its rework, which begins also when the
    operation itself is done."""
    pk = uuid7(batch_operation_id, field="batch_operation_id")
    op = BatchOperation.objects.select_related("work_batch").filter(pk=pk).first()
    if op is None:
        raise NotFound()
    authorize(caller, RECORD, line_scope(op.line_id))
    rework = None
    if rework_order_id is not None:
        wanted = uuid7(rework_order_id, field="rework_order_id")
        rework = ReworkOrder.objects.filter(pk=wanted, batch_operation=op).first()
        if rework is None:
            refuse(R7.INVALID, field="rework_order_id", detail="no such rework of this operation")
    if op.work_batch.status in ("CANCELLED", "MERGED") or (rework or op).state not in _OPEN:
        refuse(R7.STATE_NOT_ALLOWED, field="batch_operation_id", detail="this work does not begin any more")
    members = uuids7(member_ids, field="member_ids", required=False)
    if len(members) > MOST:
        refuse(R7.INVALID, field="member_ids", detail=f"at most {MOST} people")
    active_people(members)
    skills = required_classes(op.opc_operation_id, ResourceKind.SKILL)
    machines = required_classes(op.opc_operation_id, ResourceKind.MACHINE_CLASS)
    able = skilled(members, skills)
    return StartNeeds(
        batch_operation_id=op.pk,
        max_persons=most_people(op, rework),
        machine_classes=list(ResourceClass.objects.filter(pk__in=machines).order_by("code", "pk")),
        skill_needed=bool(skills),
        people=[(p, p in able) for p in members],
    )
