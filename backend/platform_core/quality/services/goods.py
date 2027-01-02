"""What the commands on inspected goods share: the figures that the guard migration 0805 keeps as SQL
functions (one formula, read after the locks), who worked on an inspection, and the check of a released
quantity.

No command here and nothing public for other modules."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from django.db import connection
from django.db.models import Exists, F, Max, OuterRef, Sum

from platform_core.documents.models import DocumentRevision
from platform_core.engine.context import db_now
from platform_core.production.models import QcSubmission, WorkBatch

from .. import inputs
from ..commands import Command, db_guard
from ..common import DefectSeverity
from ..models import (
    NcrState,
    QualityDefect,
    QualityDeviationPermit,
    QualityGrade,
    QualityNcr,
    QualitySpecGradeCriterion,
)
from ..product_models import (
    QualityDeviationPermitUse,
    QualityDisposition,
    QualityDispositionReversal,
    QualityInspection,
    QualityInspectionDefect,
    QualityProductEvidence,
    QualityReleaseRecord,
)
from ..pure import (
    GoodsFacts,
    GradeFacts,
    PermitFacts,
    release_refusal,
)
from ..refusals import R8, refuse

EVIDENCE: Final = "evidence_document_revision_ids"
MAX_LINES: Final = 50  # contract maxItems of a decision


def sql(query: str, *values: Any) -> tuple[Any, ...]:
    """One row of a function of 0805."""
    with connection.cursor() as cur:
        cur.execute(query, values)
        row = cur.fetchone()
    return tuple(row) if row is not None else ()


# ------------------------------------------------------------------------------------------- figures
def open_quantity(qc_submission_id: uuid.UUID) -> tuple[int, int]:
    """(undecided, held) pieces of a submission after every decision that stands."""
    undecided, held = sql("SELECT undecided, held FROM public.phase08_open_quantity(%s)", qc_submission_id)
    return int(undecided), int(held)


def in_store(release_record_id: uuid.UUID) -> int:
    """At most this many pieces of the record lie in the good stock, as far as Quality can see: received and
    not blocked, returned or shipped under a permit. Other shipments are known to PHASE_09 only."""
    row = sql(
        "SELECT public.phase08_returnable(%s, 'GRADE_ERROR', NULL, statement_timestamp())", release_record_id
    )
    return int(row[0] or 0)


def net_received(release_record_id: uuid.UUID) -> int:
    return int(sql("SELECT public.phase08_net_received(%s)", release_record_id)[0])


def wrong_grade_open(release_record_id: uuid.UUID) -> bool:
    """Goods of the record are back for QC because of a wrong grade: from the notice until the decision."""
    return bool(sql("SELECT public.phase08_wrong_grade_open(%s)", release_record_id)[0])


def in_use(r: QualityReleaseRecord) -> bool:
    """P08-INV-23: goods are received under the record, a return holds it, or a decision that went on with the
    goods names it. INTERIM: goods that came back from a customer are in the store already."""
    held, named = sql("SELECT public.phase08_return_holds(%s), public.phase08_record_named(%s)", r.pk, r.pk)
    return bool(held or named or r.disposition_id is None or net_received(r.pk))


@dataclass(frozen=True)
class Required:
    text: str | None
    order_version: int
    grade: QualityGrade | None

    @property
    def mapping(self) -> str:
        if self.text is None:
            return "NO_REQUIREMENT"
        return "NOT_MAPPED" if self.grade is None else "EXACT_CODE"


def required_grade(serial_id: uuid.UUID) -> Required | None:
    """What the order asks for now, exactly as written (P08-INV-01). ``None``: the serial has no order
    line."""
    row = sql("SELECT grade_text, order_version, grade_id FROM public.phase08_required_grade(%s)", serial_id)
    if not row or row[1] is None:
        return None
    grade = QualityGrade.objects.filter(pk=row[2]).first() if row[2] else None
    return Required(row[0], int(row[1]), grade)


def grade_facts(g: QualityGrade | None) -> GradeFacts | None:
    return None if g is None else GradeFacts(g.pk, g.applies_to, g.status, g.rank)


# ------------------------------------------------------------------------------------------- persons
def outsider(c: Command, inspection_id: uuid.UUID) -> None:
    """P08-INV-11, DEC-143: nobody decides on an inspection he worked on."""
    if sql("SELECT public.phase08_worked_on_inspection(%s, %s)", inspection_id, c.by)[0]:
        refuse(R8.APPROVER_IS_MAKER, detail="who inspected the goods does not decide on them")


# ------------------------------------------------------------------------------------------- defects
def live_criticals() -> Any:
    """Critical findings that no later row of their inspection replaced."""
    replaced = QualityInspectionDefect.objects.filter(supersedes_id=OuterRef("pk"))
    return QualityInspectionDefect.objects.filter(severity=DefectSeverity.CRITICAL).filter(~Exists(replaced))


def critical_found(inspection_id: uuid.UUID) -> bool:
    return bool(live_criticals().filter(inspection_id=inspection_id).exists())


def _criticals() -> Any:
    """Critical findings, also one that its inspector replaced: only a decision confirms the replacement."""
    return QualityInspectionDefect.objects.filter(severity=DefectSeverity.CRITICAL)


def critical_ever(inspection_id: uuid.UUID) -> bool:
    return bool(_criticals().filter(inspection_id=inspection_id).exists())


def _with_criticals(**of: Any) -> Any:
    rows = QualityInspection.objects.filter(Exists(_criticals().filter(inspection_id=OuterRef("pk"))), **of)
    return rows.exclude(status="CANCELLED")


def critical_batch(work_batch_id: uuid.UUID) -> bool:
    """DEC-149 (APPROVED, option a): an inspection of the batch found a critical defect and no decision ended
    the hold. What an inspector does alone never ends it (REV-1330): not a further inspection, not its
    submission, not the replacement of the entry."""
    return any(_still_critical(i) for i in _with_criticals(qc_submission__work_batch_id=work_batch_id))


def _still_critical(found: QualityInspection) -> bool:
    """Ended by decisions that stand: no piece of the submission is open any more; or the inspection itself is
    decided after its wrong entry was replaced; or a later inspection without a critical finding is decided
    and no piece is held. A reversal puts pieces back that no later inspection covered, so only an inspection
    that was submitted after the last one counts (REV-1340). Held pieces are not told apart, so every held
    piece of the submission counts."""
    undecided, held = open_quantity(submission_id := found.qc_submission_id)  # type: ignore[arg-type]
    if not undecided + held:
        return False
    back = QualityDispositionReversal.objects.filter(disposition__qc_submission_id=submission_id)
    stands = QualityDisposition.objects.filter(inspection_id=OuterRef("pk")).exclude(
        pk__in=back.values("disposition_id")
    )
    clean = QualityInspection.objects.filter(
        Exists(stands), qc_submission_id=submission_id, status="DECIDED"
    ).exclude(Exists(live_criticals().filter(inspection_id=OuterRef("pk"))))
    if clean.filter(pk=found.pk).exists():
        return False
    later = clean.filter(created_at__gt=found.created_at)
    last = back.aggregate(at=Max("reversed_at"))["at"]
    if last is not None:
        later = later.filter(submitted_at__gt=last)
    return bool(held) or not later.exists()


def pieces_came_back(c: Command, qc_submission_id: uuid.UUID) -> None:
    """A reversal changes what an open inspection of the same submission was seen with, so its version rises
    and a decision on the old one is refused (REV-1340). The person of the last edit stays: who takes a
    decision back has not worked on this inspection."""
    of = QualityInspection.objects.filter(qc_submission_id=qc_submission_id)
    for i in c.lock_all(
        QualityInspection, of.filter(status__in=("DRAFT", "SUBMITTED")).values_list("pk", flat=True)
    ).values():
        QualityInspection.objects.filter(pk=i.pk).update(updated_by=F("updated_by"))


def decided_by_another(c: Command, i: QualityInspection) -> None:
    """P08-INV-11 for the inspection, and for every inspection of the same pieces that found a critical
    defect: who found it does not end its hold by deciding on somebody else's inspection (REV-1330), nor by
    taking such a decision back (REV-1343)."""
    outsider(c, i.pk)
    if i.qc_submission_id is not None:
        for other in _with_criticals(qc_submission_id=i.qc_submission_id):
            outsider(c, other.pk)


def of_record(c: Command, r: QualityReleaseRecord) -> None:
    """Who decides on released pieces neither inspected them nor handed them in to Quality (REV-1337, the rule
    that Production keeps for the first decision)."""
    outsider(c, r.inspection_id)
    submitted = QcSubmission.objects.filter(pk=r.qc_submission_id, transaction__recorded_by_id=c.by)
    if submitted.exists():
        refuse(R8.APPROVER_IS_MAKER, detail="who submitted the pieces does not decide on them")


def case_of(ncr_id: Any, field: str, serial_id: uuid.UUID) -> uuid.UUID | None:
    """The case that a decision or a hold names: open, and not of another serial (REV-1336)."""
    pk = inputs.optional_ident(ncr_id, field)
    if pk is not None:
        case = inputs.exists(QualityNcr, pk)
        if case.state == NcrState.CLOSED or case.serial_id not in (None, serial_id):
            refuse(R8.SUBJECT_REFERENCE_MISMATCH, field=field, detail="closed, or of another serial")
    return pk


def case_opened(ncr_id: uuid.UUID | None, field: str, **subject: uuid.UUID) -> None:
    """DEC-153 (employer card 2026-12-24 11:33 UTC, option (a)): after a critical defect no
    decision on the goods is recorded until a case (NCR) is opened, and the decision names it. The case is of
    this serial or this lot; it need not be closed. 0805 and 0807 say the same."""
    of = QualityNcr.objects.filter(**subject).exclude(state=NcrState.CLOSED)
    if ncr_id is None or not of.filter(pk=ncr_id).exists():
        refuse(R8.NCR_REQUIRED, field=field, detail="a critical defect: name an open case of these goods")


def critical_code(d: QualityDefect | None) -> bool:
    return d is not None and d.severity == DefectSeverity.CRITICAL


def critical_seen(i: QualityInspection) -> bool:
    """In this inspection or another one of the same submitted pieces. An entry that its inspector replaced
    counts too (INTERIM), or he alone could spare the goods the case."""
    return bool(sql("SELECT public.phase08_critical_seen(%s)", i.pk)[0])


def product_defect(value: Any, field: str) -> QualityDefect:
    d = inputs.exists(QualityDefect, inputs.ident(value, field))
    if d.status != "APPROVED":
        refuse(R8.DEFECT_CODE_NOT_APPROVED, field=field)
    if d.applies_to not in ("PRODUCT", "BOTH"):
        refuse(R8.SUBJECT_REFERENCE_MISMATCH, field=field, detail="a defect of materials")
    return d


# ------------------------------------------------------------------------------------------- files
def add_evidence(c: Command, files: Iterable[DocumentRevision], **owner: Any) -> None:
    for f in files:
        with db_guard(field=EVIDENCE):
            QualityProductEvidence.objects.create(document_revision=f, added_by_id=c.by, **owner)


def owned(model: str, pk: uuid.UUID) -> inputs.Owner:
    return (f"quality_{model}", pk)


# ------------------------------------------------------------------------------------------- release
@dataclass(frozen=True)
class Good:
    """Pieces to release with one grade; ``at`` is the field prefix of a refusal."""

    grade: QualityGrade
    quantity: int
    permit_id: uuid.UUID | None
    at: str


def grade_of(value: Any, field: str) -> QualityGrade:
    return inputs.exists(QualityGrade, inputs.ident(value, field))


def graded_by_standard(insp: QualityInspection, goods: Sequence[Good]) -> None:
    """DEC-019 Q3: a grade is given only by a criterion of the pinned standard of the customer. No
    fallback."""
    if not goods:
        return
    if insp.spec_revision_id is None:
        refuse(R8.NO_APPROVED_SPEC, field=f"{goods[0].at}.grade_id", detail="inspected without a standard")
    named = set(
        QualitySpecGradeCriterion.objects.filter(spec_revision_id=insp.spec_revision_id).values_list(
            "grade_id", flat=True
        )
    )
    for g in goods:
        if g.grade.pk not in named:
            refuse(
                R8.NO_APPROVED_SPEC, field=f"{g.at}.grade_id", detail="the standard does not name the grade"
            )


def permit_releases(permit_id: uuid.UUID) -> list[tuple[int, str, int]]:
    """(quantity, state, given back) of every release record that names the permit."""
    back: dict[uuid.UUID, int] = defaultdict(int)
    uses = QualityDeviationPermitUse.objects.filter(permit_id=permit_id, entry_kind="GIVE_BACK")
    for row in uses.values("release_record_id").annotate(n=Sum("quantity")):
        back[row["release_record_id"]] = int(row["n"])
    rows = QualityReleaseRecord.objects.filter(deviation_permit_id=permit_id)
    return [(q, state, back[pk]) for pk, q, state in rows.values_list("pk", "quantity", "state")]


def permit_facts(p: QualityDeviationPermit) -> PermitFacts:
    return PermitFacts(
        p.kind,
        p.state,
        p.serial_id,
        str(p.unit_id),
        p.required_grade_id,
        p.accepted_grade_id,
        p.spec_revision_id,
        p.technical_package_id,
        p.valid_from,
        p.valid_to,
    )


def package_of(work_batch_id: uuid.UUID) -> uuid.UUID | None:
    return WorkBatch.objects.values_list("work_order__technical_package_id", flat=True).get(pk=work_batch_id)


def releasable(
    c: Command,
    insp: QualityInspection,
    goods: Sequence[tuple[Good, uuid.UUID]],
) -> None:
    """DEC-019 Q1, Q3, Q6: every part (with its work batch) may be released now. Locks the named permits,
    which is the last lock of a command; the quantities of several parts on one permit add up."""
    if not goods:
        return
    graded_by_standard(insp, [g for g, _b in goods])
    required = required_grade(insp.serial_id)
    want = grade_facts(required.grade if required else None)
    named = {g.permit_id for g, _b in goods if g.permit_id is not None}
    permits: Mapping[uuid.UUID, QualityDeviationPermit] = c.lock_all(QualityDeviationPermit, named)
    now = db_now()
    taken: dict[uuid.UUID, int] = defaultdict(int)
    for g, batch in goods:
        permit = permits[g.permit_id] if g.permit_id is not None else None
        facts = GoodsFacts(
            insp.serial_id,
            unit_of(batch),
            want.id if want else None,
            g.grade.pk,
            insp.spec_revision_id,
            package_of(batch),
        )
        already = permit_releases(permit.pk) if permit else []
        if permit and taken[permit.pk]:
            already.append((taken[permit.pk], "ACTIVE", 0))
        reason = release_refusal(
            want,
            facts,
            grade_facts(g.grade),
            g.quantity,
            now,
            permit=permit_facts(permit) if permit else None,
            permitted=permit.quantity if permit else 0,
            releases=already,
        )
        if reason is not None:
            field = (
                "grade_id"
                if permit is None and reason != R8.DEVIATION_PERMIT_NOT_NAMED
                else "deviation_permit_id"
            )
            refuse(reason, field=f"{g.at}.{field}")
        if permit is not None:
            assert want is not None and want.rank is not None and g.grade.rank is not None
            if g.grade.rank <= want.rank:
                refuse(
                    R8.DEVIATION_DOES_NOT_MATCH,
                    field=f"{g.at}.deviation_permit_id",
                    detail="the same or a higher grade names no permit (DEC-019 Q1)",
                )
            taken[permit.pk] += g.quantity


def unit_of(work_batch_id: uuid.UUID) -> str:
    return str(WorkBatch.objects.values_list("work_order__uom_id", flat=True).get(pk=work_batch_id))


def submission_of(value: Any) -> QcSubmission:
    return inputs.exists(QcSubmission, inputs.ident(value, "qc_submission_id"))


def release_event(c: Command, r: QualityReleaseRecord, verb: str, event: str, reason: str = "") -> None:
    c.record(
        r,
        "quality.release_record",
        verb,
        event,
        payload={"id": str(r.pk), "serial_id": str(r.serial_id), "state": r.state},
        reason=reason,
    )
