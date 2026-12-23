"""Grade codes (6.2). The product grades A+ > A > B > C are decided (DEC-019 Q2); they are still typed in and
approved by a second person. Any other product code or order needs a new decision of the employer. The list
of material grades is open: a code can be proposed, its approval is closed."""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db.models import Q
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now

from .. import gates, inputs, machines
from ..commands import Command, Outcome, run
from ..common import SubjectKind
from ..models import QualityGrade, QualitySpecGradeCriterion
from ..pure import DECIDED_PRODUCT_GRADES
from ..refusals import R8, refuse

RES: Final = "quality.grade"


def _record(c: Command, g: QualityGrade, verb: str, event: str, reason: str = "") -> Outcome:
    c.record(g, RES, verb, event, payload={"id": str(g.pk), "status": g.status}, reason=reason)
    return Outcome.of(g)


def _check_decided(code: str, rank: int | None) -> None:
    if DECIDED_PRODUCT_GRADES.get(code) != rank or rank is None:
        refuse(
            R8.PRODUCT_GRADE_NOT_DECIDED,
            field="code",
            detail="only the four decided product grades with their decided rank exist",
        )


def propose_grade(
    caller: Caller,
    *,
    code: Any,
    name_fa: Any,
    applies_to: Any,
    rank: Any = None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        subject = inputs.choice(applies_to, "applies_to", SubjectKind.values)
        text = inputs.text(code, "code", 16)
        place = inputs.optional_integer(rank, "rank")
        if subject == SubjectKind.PRODUCT:
            _check_decided(text, place)
        elif place is not None:
            refuse(
                R8.MATERIAL_GRADE_HAS_NO_RANK, field="rank", detail="material grades have no order (DEC-096)"
            )
        g = c.create(
            QualityGrade,
            code=text,
            name_fa=inputs.text(name_fa, "name_fa", 100),
            applies_to=subject,
            rank=place,
        )
        return _record(c, g, "create", "proposed")

    return run("proposeQualityGrade", arguments, work)


def approve_grade(
    caller: Caller,
    grade_id: Any,
    *,
    note: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.note(note)
        g = c.versioned(QualityGrade, inputs.ident(grade_id, "grade_id"), expected_version)
        if g.applies_to == SubjectKind.MATERIAL:
            gates.require_condition(c.operation, "material_grade", field="grade_id")
        else:
            _check_decided(g.code, g.rank)
        c.not_author(g, field="grade_id")
        c.step(machines.GRADE, g, "APPROVED", approved_by_id=c.by, approved_at=Now())
        return _record(c, g, "approve", "approved", memo)

    return run("approveQualityGrade", arguments, work)


def retire_grade(
    caller: Caller,
    grade_id: Any,
    *,
    reason: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Final: a retired code cannot be entered again (UNIQUE), and every comparison with it refuses. So the
    four decided product grades are never retired without a new decision of the employer, and no grade while
    an approved standard uses it (REV-1241; the database refuses both too)."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        why = inputs.reason(reason)
        g = c.versioned(QualityGrade, inputs.ident(grade_id, "grade_id"), expected_version)
        c.not_author(g, field="grade_id")
        if g.applies_to == SubjectKind.PRODUCT and g.code in DECIDED_PRODUCT_GRADES:
            refuse(R8.GRADE_IS_DECIDED, field="grade_id", detail="a decided grade needs a new decision")
        used = QualitySpecGradeCriterion.objects.filter(
            Q(spec_revision__effective_to__isnull=True) | Q(spec_revision__effective_to__gt=db_now()),
            grade=g,
            spec_revision__status="APPROVED",
        )
        if used.exists():
            refuse(R8.GRADE_IN_USE, field="grade_id", detail="an approved standard uses this grade")
        c.step(machines.GRADE, g, "RETIRED")
        return _record(c, g, "retire", "retired", why)

    return run("retireQualityGrade", arguments, work)
