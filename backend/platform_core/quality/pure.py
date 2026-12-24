"""Pure rules of the PHASE_08 engine (08.3, independent part): no database, no clock, no permission.

* Grade comparison (DEC-019 Q1, DECIDED, products only): the same grade or a higher one passes, a lower one
  needs a deviation permit. Unknown, unapproved, unranked, a material grade or no required grade = refuse.
  A rank is approved data and never derived from a name.
* Deviation permit: the match rule (discovery 4.2a) and what is left of a permit (4.2b, the only formula).
* Lot eligibility for PHASE_06: :func:`eligible`. Not wired; the default is the exact text of DEC-096.
* NCR / CAPA guards (P08-INV-26, N8-6 decided), shared by the engine and the property tests.

A function answers with a refusal reason or ``None`` (= allowed), so the caller decides what to raise.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Final, Protocol

from platform_core.engine.errors import EngineContractError

from .refusals import R8

# DEC-019 Q2, DECIDED by the employer (2026-12-22 17:30 UTC): the product grades, 1 = highest
DECIDED_PRODUCT_GRADES: Final[Mapping[str, int]] = MappingProxyType({"A+": 1, "A": 2, "B": 3, "C": 4})


# ------------------------------------------------------------------------------------------- grades
@dataclass(frozen=True)
class GradeFacts:
    id: Hashable
    applies_to: str
    status: str
    rank: int | None


class GradeAnswer(StrEnum):
    ALLOWED = "ALLOWED"  # same or higher
    PERMIT_NEEDED = "PERMIT_NEEDED"  # lower
    REFUSED = "REFUSED"  # cannot be compared


@dataclass(frozen=True)
class GradeComparison:
    answer: GradeAnswer
    reason: R8 | None = None


def _grade_refusal(grade: GradeFacts) -> R8 | None:
    if grade.applies_to != "PRODUCT" or grade.status != "APPROVED":
        return R8.QUALITY_GRADE_NOT_ELIGIBLE
    if grade.rank is None:
        return R8.GRADE_NOT_RANKED
    return None


def compare_grades(required: GradeFacts | None, actual: GradeFacts | None) -> GradeComparison:
    """DEC-019 Q1. ``required`` None = the order has no grade or its text is no approved code (Q4, open)."""
    if required is None:
        return GradeComparison(GradeAnswer.REFUSED, R8.REQUIRED_GRADE_NOT_MAPPED)
    if actual is None:
        return GradeComparison(GradeAnswer.REFUSED, R8.QUALITY_GRADE_NOT_ELIGIBLE)
    for grade in (required, actual):
        reason = _grade_refusal(grade)
        if reason is not None:
            return GradeComparison(GradeAnswer.REFUSED, reason)
    assert required.rank is not None and actual.rank is not None  # _grade_refusal
    if actual.rank <= required.rank:
        return GradeComparison(GradeAnswer.ALLOWED)
    return GradeComparison(GradeAnswer.PERMIT_NEEDED)


# ------------------------------------------------------------------------------------------- permit
@dataclass(frozen=True)
class PermitFacts:
    kind: str
    state: str
    serial_id: Hashable
    unit: str
    required_grade_id: Hashable | None
    accepted_grade_id: Hashable | None
    spec_revision_id: Hashable | None
    technical_package_id: Hashable | None
    valid_from: dt.datetime
    valid_to: dt.datetime


@dataclass(frozen=True)
class GoodsFacts:
    """The goods to release, pick or dispatch. ``None`` = the fact is not known: refuse."""

    serial_id: Hashable | None
    unit: str | None
    required_grade_id: Hashable | None
    actual_grade_id: Hashable | None
    spec_revision_id: Hashable | None  # the revision pinned by the inspection
    technical_package_id: Hashable | None  # the package of the serial


def permit_refusal(permit: PermitFacts, goods: GoodsFacts, now: dt.datetime) -> R8 | None:
    """The one match rule (4.2a, P08-INV-12), the same at release, pick and dispatch. It covers exactly the
    accepted grade, never the grades between (DEC-019 Q6). The quantity is a separate question."""
    if permit.state != "APPROVED" or not permit.valid_from <= now < permit.valid_to:
        return R8.DEVIATION_NOT_VALID
    if permit.kind != "GRADE_DIFFERENCE":
        return R8.DEVIATION_DOES_NOT_MATCH
    for named, fact in (
        (permit.serial_id, goods.serial_id),
        (permit.unit, goods.unit),
        (permit.required_grade_id, goods.required_grade_id),
        (permit.accepted_grade_id, goods.actual_grade_id),
    ):
        if named is None or fact is None or named != fact:
            return R8.DEVIATION_DOES_NOT_MATCH
    if permit.spec_revision_id is None and permit.technical_package_id is None:
        return R8.DEVIATION_DOES_NOT_MATCH
    for named, fact in (
        (permit.spec_revision_id, goods.spec_revision_id),
        (permit.technical_package_id, goods.technical_package_id),
    ):
        if named is not None and named != fact:
            return R8.DEVIATION_DOES_NOT_MATCH
    return None


def remaining_quantity(permitted: int, releases: Iterable[tuple[int, str, int]]) -> int:
    """What is left of a permit = permitted - (quantity - given back) of the release records that name it and
    are not WITHDRAWN (``releases`` = (quantity, state, given back)). Dispatch and a customer return change
    nothing; only our decision on a wrong entry gives pieces back. 0 = used up, no stored state (REV-1208,
    REV-1209)."""
    rows = list(releases)
    if permitted <= 0 or any(q <= 0 or not 0 <= back <= q for q, _state, back in rows):
        raise EngineContractError("permit and release quantities are positive integers")
    left = permitted - sum(q - back for q, state, back in rows if state != "WITHDRAWN")
    if left < 0:  # a broken invariant (P08-INV-20) must surface, never be shown as 0
        raise EngineContractError("the releases of a permit exceed its quantity")
    return left


def release_refusal(
    required: GradeFacts | None,
    goods: GoodsFacts,
    actual: GradeFacts | None,
    quantity: int,
    now: dt.datetime,
    *,
    permit: PermitFacts | None = None,
    permitted: int = 0,
    releases: Iterable[tuple[int, str, int]] = (),
) -> R8 | None:
    """May ``quantity`` of these goods be released (QC-01)? The user names the permit himself."""
    if (required.id if required else None) != goods.required_grade_id or (
        actual.id if actual else None
    ) != goods.actual_grade_id:
        raise EngineContractError("the compared grades are not the grades of the goods")
    comparison = compare_grades(required, actual)
    if comparison.answer != GradeAnswer.PERMIT_NEEDED:
        return comparison.reason
    if permit is None:
        return R8.DEVIATION_PERMIT_NOT_NAMED
    reason = permit_refusal(permit, goods, now)
    if reason is not None:
        return reason
    if quantity <= 0 or quantity > remaining_quantity(permitted, releases):
        return R8.DEVIATION_QUANTITY_EXCEEDED
    return None


def critical_refusal(critical_found: bool, outcomes: Iterable[str]) -> R8 | None:
    """PROVISIONAL (DEC-149, default of DEC-068; not an employer answer): a critical defect always holds the
    work. No piece is released on an inspection that found one; the pieces are held, reworked or scrapped, and
    held ones are inspected again. Whether a case (NCR) is compulsory as well is not applied."""
    return R8.CRITICAL_DEFECT_HOLDS_WORK if critical_found and "RELEASED" in set(outcomes) else None


# ------------------------------------------------------------------------------------------- lots (PHASE_06)
def least_inspected(submitted: int, sample_size: int | None) -> int:
    """How many of ``submitted`` pieces an inspection covers at least (N8-3, employer card 2026-12-23): all of
    them without an approved sampling table (``sample_size`` None), otherwise the number of that table."""
    return submitted if sample_size is None else min(sample_size, submitted)


class LotRefusal(StrEnum):
    """Same values as the reasons of PHASE_06 (``warehouse/refusals.py``), so ``R6(refusal)`` works."""

    LOT_MATERIAL_MISMATCH = "LOT_MATERIAL_MISMATCH"
    LOT_IN_QUARANTINE = "LOT_IN_QUARANTINE"
    LOT_ON_QUALITY_HOLD = "LOT_ON_QUALITY_HOLD"
    LOT_REJECTED = "LOT_REJECTED"
    LOT_EXPIRED = "LOT_EXPIRED"
    LOT_OWNER_INELIGIBLE = "LOT_OWNER_INELIGIBLE"
    LOT_GRADE_INELIGIBLE = "LOT_GRADE_INELIGIBLE"


class LotFacts(Protocol):
    """Structural: ``warehouse.pure.LotFacts`` fits."""

    @property
    def material_id(self) -> Hashable: ...
    @property
    def quality_status(self) -> str: ...
    @property
    def grade_text(self) -> str | None: ...
    @property
    def expiry_date(self) -> dt.date | None: ...
    @property
    def owner_kind(self) -> str: ...
    @property
    def owner_customer_id(self) -> Hashable | None: ...
    @property
    def lot_kind(self) -> str: ...


@dataclass(frozen=True)
class LineRequirement:
    material_id: Hashable
    required_grade_text: str | None
    customer_id: Hashable | None
    on_date: dt.date  # the day of use, for the expiry


GradeRule = Callable[[str, str], bool]  # (required text, lot text) -> the lot may serve the line


def exact_grade(required: str, lot: str) -> bool:
    """DEC-096 (a): the same text. Material has no order, so no grade is higher than another."""
    return required == lot


_LOT_STATUS: Final = {
    "QUARANTINE": LotRefusal.LOT_IN_QUARANTINE,
    "ON_HOLD": LotRefusal.LOT_ON_QUALITY_HOLD,
    "REJECTED": LotRefusal.LOT_REJECTED,
}


def eligible(
    lot: LotFacts, line: LineRequirement, *, grade_rule: GradeRule = exact_grade
) -> LotRefusal | None:
    """Why ``lot`` may not serve ``line``, ``None`` if it may. Offered to PHASE_06, which wires it behind its
    DEC-096 gate; today it answers exactly as ``warehouse.pure.lot_refusal`` (tested). A lot without a grade
    never serves a line with one, whatever ``grade_rule`` says."""
    if lot.material_id != line.material_id:
        return LotRefusal.LOT_MATERIAL_MISMATCH
    if lot.quality_status != "RELEASED":
        return _LOT_STATUS.get(lot.quality_status, LotRefusal.LOT_ON_QUALITY_HOLD)
    if lot.expiry_date is not None and lot.expiry_date < line.on_date:
        return LotRefusal.LOT_EXPIRED
    if lot.owner_kind == "CUSTOMER_SUPPLIED" and lot.owner_customer_id != line.customer_id:
        return LotRefusal.LOT_OWNER_INELIGIBLE
    want, have = (line.required_grade_text or "").strip(), (lot.grade_text or "").strip()
    if want and (lot.lot_kind == "UNLOTTED" or not have or not grade_rule(want, have)):
        return LotRefusal.LOT_GRADE_INELIGIBLE
    return None


# ------------------------------------------------------------------------------------------- NCR / CAPA
@dataclass(frozen=True)
class ActionFacts:
    id: Any
    state: str
    supersedes: Any | None = None
    was_approved: bool = False
    kind: str = "CORRECTIVE"


def _live_answers(actions: Sequence[ActionFacts]) -> dict[Any, ActionFacts]:
    return {a.supersedes: a for a in actions if a.supersedes is not None and a.state != "CANCELLED"}


def may_answer(actions: Sequence[ActionFacts], failed_id: Any) -> R8 | None:
    """A new action may answer ``failed_id``: NOT_EFFECTIVE, of this case, without a live answer."""
    target = next((a for a in actions if a.id == failed_id), None)
    if target is None or target.state != "NOT_EFFECTIVE":
        return R8.STATE_NOT_ALLOWED
    return R8.CAPA_ALREADY_ANSWERED if failed_id in _live_answers(actions) else None


def may_reopen_plan(actions: Sequence[ActionFacts]) -> bool:
    """ACTION_APPROVED -> INVESTIGATED: an action failed unanswered, or was cancelled after approval."""
    answered = _live_answers(actions)
    return any(
        (a.state == "NOT_EFFECTIVE" and a.id not in answered) or (a.state == "CANCELLED" and a.was_approved)
        for a in actions
    )


def has_live_corrective(actions: Sequence[ActionFacts]) -> bool:
    """A plan is approved only with a corrective action that can still work (N8-6). Otherwise the case could
    get stuck: it could not be verified, and nothing would allow a new plan."""
    return any(a.kind == "CORRECTIVE" and a.state not in ("CANCELLED", "NOT_EFFECTIVE") for a in actions)


def verify_refusal(actions: Sequence[ActionFacts]) -> R8 | None:
    """P08-INV-26: every action is EFFECTIVE, CANCELLED or answered (directly or through a chain) by an
    EFFECTIVE one, and at least one **corrective** action is EFFECTIVE (N8-6, employer card 2026-12-23); a
    preventive one alone does not close a case."""
    if not any(a.state != "CANCELLED" for a in actions):
        return R8.CAPA_ACTION_MISSING
    answers, unfinished = _live_answers(actions), False
    for a in actions:
        last = a
        while last.state == "NOT_EFFECTIVE":
            if last.id not in answers:
                return R8.CAPA_ACTION_NOT_ANSWERED  # named first, whatever the order of the rows
            last = answers[last.id]
        unfinished = unfinished or last.state not in ("EFFECTIVE", "CANCELLED")
    if unfinished:
        return R8.CAPA_NOT_EFFECTIVE
    if not any(a.state == "EFFECTIVE" and a.kind == "CORRECTIVE" for a in actions):
        return R8.CAPA_ACTION_MISSING
    return None
