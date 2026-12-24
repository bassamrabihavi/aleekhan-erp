"""Non-conformity cases (6.6) on a material lot or a serial. Batch and QC submission follow with PHASE_07.

N8-6 (employer card, 2026-12-23): a case closes only after at least one corrective action was done and the
quality manager, who did not carry out an action of the case, verified the effect with evidence. If he did,
nobody else is named yet: refused. No waiting period before the check is decided, so none is enforced.
CLOSED is final: a recurrence is a new case. QC-03: a case is closed only from VERIFIED, with a file as
evidence. The history of a case is written by the database.

Lock order: the case first, then its actions (the 08.2 triggers share-lock the case from an action)."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.commercial.models import CustomerOrderLine
from platform_core.documents.models import DocumentRevision
from platform_core.product_identity.models import Serial
from platform_core.warehouse.models import MaterialLot, QualityHold

from .. import inputs, machines
from ..commands import Command, Outcome, db_guard, run
from ..common import DefectSeverity
from ..models import (
    DefectScope,
    EvidenceStage,
    NcrSubjectKind,
    QualityCapaAction,
    QualityDefect,
    QualityNcr,
    QualityNcrDefect,
    QualityNcrEvidence,
)
from ..pure import ActionFacts, has_live_corrective, verify_refusal
from ..refusals import R8, refuse

RES: Final = "quality.ncr"
ACTION: Final = "quality.capa_action"
_LATER_SUBJECTS: Final = ("WORK_BATCH", "QC_SUBMISSION")  # contract values that need PHASE_07
MAX_DEFECTS: Final = 20


def record_case(
    c: Command, case: QualityNcr, verb: str, event: str, reason: str = "", **after: Any
) -> Outcome:
    payload = {"id": str(case.pk), "state": case.state}
    c.record(case, RES, verb, event, payload=payload, reason=reason, after=after or None)
    return Outcome.of(case)


def seen_anew(c: Command, case: QualityNcr) -> None:
    """The version of the locked case follows its actions and the reports linked to it: who approves the plan,
    verifies or closes has seen all of them, or gets 412 (REV-1331). Not while the case is OPEN, where every
    write makes its person an editor of the case; nothing is approved or verified from there."""
    if case.state != "OPEN":
        c.update(case)


def record_action(
    c: Command, a: QualityCapaAction, verb: str, event: str, reason: str = "", **after: Any
) -> None:
    payload = {"id": str(a.pk), "ncr_id": str(a.ncr_id), "state": a.state}
    c.record(a, ACTION, verb, event, payload=payload, reason=reason, after=after or None)


def action_facts(actions: Sequence[QualityCapaAction]) -> list[ActionFacts]:
    return [ActionFacts(a.pk, a.state, a.supersedes_id, a.approved_at is not None, a.kind) for a in actions]


def locked_actions(case: QualityNcr) -> list[QualityCapaAction]:
    """Every action of a locked case, in a fixed order."""
    return list(QualityCapaAction.objects.select_for_update().filter(ncr=case).order_by("pk"))


def add_evidence(
    c: Command, case: QualityNcr, stage: str, files: Sequence[DocumentRevision], **reference: Any
) -> None:
    with db_guard(field="evidence_document_revision_ids"):
        for f in files:
            QualityNcrEvidence.objects.create(
                ncr=case, stage=stage, document_revision=f, added_by_id=c.by, **reference
            )


def _owner_of(ncr_id: Any) -> inputs.Owner:
    return inputs.CASE, inputs.ident(ncr_id, "ncr_id")


def refuse_who_worked(
    c: Command, case: QualityNcr, actions: Sequence[QualityCapaAction], *, field: str
) -> None:
    """Who checks an effect, verifies or closes did not open, edit, contain or analyse the case and did not
    own or do an action of it, whatever roles he holds (DEC-143, DEC-147, REV-1281). Approving
    the plan, the check and the verification do not count as work on the case: these are the decisions of the
    quality manager. The database refuses the same."""
    if any(c.by in (a.owner_id, a.completed_by_id) for a in actions):
        refuse(
            R8.VERIFIER_IS_ACTION_OWNER,
            field=field,
            detail="who carried out an action does not check, verify or close; no substitute is named",
        )
    if c.by in (*case.content_editors, case.created_by_id, case.contained_by_id, case.investigated_by_id):
        refuse(
            R8.VERIFIER_WORKED_ON_CASE,
            field=field,
            detail="who opened, edited, contained or analysed the case does not check, verify or close it",
        )


def _quantity(value: Any, uom: Any) -> dict[str, Any]:
    quantity = inputs.decimal(value, "affected_quantity")
    unit = inputs.optional_text(uom, "affected_uom", 16)
    if quantity is not None and quantity < 0:
        refuse(R8.INVALID, field="affected_quantity")
    if (quantity is None) != (unit is None):
        refuse(R8.REQUIRED, field="affected_uom", detail="a quantity and its unit are given together")
    return {"affected_quantity": quantity, "affected_uom": unit}


def _defects(value: Any, subject_kind: str) -> list[QualityDefect]:
    if not isinstance(value, Sequence) or isinstance(value, str) or len(value) > MAX_DEFECTS:
        refuse(R8.INVALID, field="defect_ids")
    ids = {inputs.ident(v, "defect_ids") for v in value}
    found = [inputs.exists(QualityDefect, pk) for pk in sorted(ids)]
    if any(d.status != "APPROVED" for d in found):
        refuse(R8.DEFECT_CODE_NOT_APPROVED, field="defect_ids")
    scope = DefectScope.MATERIAL if subject_kind == NcrSubjectKind.MATERIAL_LOT else DefectScope.PRODUCT
    if any(d.applies_to not in (scope, DefectScope.BOTH) for d in found):
        refuse(R8.SUBJECT_REFERENCE_MISMATCH, field="defect_ids", detail="a code for the other subject")
    return found


def _set_defects(c: Command, case: QualityNcr, defects: Sequence[QualityDefect]) -> None:
    with db_guard(field="defect_ids"):
        current = set(QualityNcrDefect.objects.filter(ncr=case).values_list("defect_id", flat=True))
        wanted = {d.pk for d in defects}
        QualityNcrDefect.objects.filter(ncr=case, defect_id__in=current - wanted).delete()
        for d in defects:
            if d.pk not in current:
                QualityNcrDefect.objects.create(ncr=case, defect=d, created_by_id=c.by)


_TEXTS: Final[Mapping[str, Callable[[Any], Any]]] = {
    "severity": lambda v: inputs.choice(v, "severity", DefectSeverity.values),
    "title_fa": lambda v: inputs.text(v, "title_fa", 200, low=3),
    "description_fa": lambda v: inputs.text(v, "description_fa", 2000, low=3),
}


def create_ncr(
    caller: Caller,
    *,
    subject_kind: Any,
    severity: Any,
    title_fa: Any,
    description_fa: Any,
    material_lot_id: Any = None,
    serial_id: Any = None,
    defect_ids: Any = (),
    affected_quantity: Any = None,
    affected_uom: Any = None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        if subject_kind in _LATER_SUBJECTS:
            refuse(R8.UPSTREAM_PHASE_NOT_AVAILABLE, field="subject_kind", detail="waits for PHASE_07")
        kind = inputs.choice(subject_kind, "subject_kind", NcrSubjectKind.values)
        lot = inputs.optional_ident(material_lot_id, "material_lot_id")
        serial = inputs.optional_ident(serial_id, "serial_id")
        if (lot is not None, serial is not None) != (
            kind == NcrSubjectKind.MATERIAL_LOT,
            kind == NcrSubjectKind.SERIAL,
        ):
            refuse(R8.SUBJECT_REFERENCE_MISMATCH, field="subject_kind", detail="exactly the named subject")
        required = None
        if lot is not None:
            inputs.exists(MaterialLot, lot)
        if serial is not None:
            inputs.exists(Serial, serial)
            line = CustomerOrderLine.objects.select_related("order").filter(serial_id=serial).first()
            required = (line.order.required_quality_requirement or "").strip() if line else None
        values = {k: check(arguments[k]) for k, check in _TEXTS.items()}
        defects = _defects(defect_ids, kind)
        case = c.create(
            QualityNcr,
            ncr_no=inputs.document_number("NCR"),
            subject_kind=kind,
            material_lot_id=lot,
            serial_id=serial,
            required_grade_text=required or None,  # copy of the order text (P08-INV-01: never written back)
            **values,
            **_quantity(affected_quantity, affected_uom),
        )
        _set_defects(c, case, defects)
        return record_case(c, case, "create", "opened")

    return run("createNcr", arguments, work)


def update_ncr(
    caller: Caller,
    ncr_id: Any,
    *,
    changes: Mapping[str, Any],
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Only while OPEN; the subject never changes. ``defect_ids`` replaces the whole set."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        amounts = ("affected_quantity", "affected_uom")
        new = inputs.changes(changes, (*_TEXTS, *amounts, "defect_ids"))
        case = c.versioned(QualityNcr, inputs.ident(ncr_id, "ncr_id"), expected_version)
        if case.state != "OPEN":
            refuse(R8.STATE_NOT_ALLOWED, field="state", detail="the case is edited only while it is OPEN")
        values = {k: _TEXTS[k](v) for k, v in new.items() if k in _TEXTS}
        if any(k in new for k in amounts):
            values |= _quantity(*(new.get(k, getattr(case, k)) for k in amounts))
        c.update(case, **values)
        if "defect_ids" in new:  # after the update: the editor is known before a row is removed
            _set_defects(c, case, _defects(new["defect_ids"], case.subject_kind))
        return record_case(c, case, "update", "changed", changed=sorted(new))

    return run("updateNcr", arguments, work)


def contain_ncr(
    caller: Caller,
    ncr_id: Any,
    *,
    containment_note: Any,
    quality_hold_id: Any = None,
    no_hold_reason: Any = None,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Names an ACTIVE hold of the same lot, or says why none is needed. The hold itself is applied with the
    PHASE_06 service (P08-INV-03). DEC-149 holds the work without a case; a compulsory case for a critical
    defect is not enforced."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.text(containment_note, "containment_note", 1000, low=3)
        hold = inputs.optional_ident(quality_hold_id, "quality_hold_id")
        why = inputs.optional_text(no_hold_reason, "no_hold_reason", 500, low=3)
        if (hold is None) == (why is None):
            refuse(
                R8.NCR_CONTAINMENT_MISSING, field="quality_hold_id", detail="a hold or a reason, exactly one"
            )
        case = c.versioned(QualityNcr, inputs.ident(ncr_id, "ncr_id"), expected_version)
        if hold is not None:
            inputs.exists(QualityHold, hold)
            if case.subject_kind != NcrSubjectKind.MATERIAL_LOT:
                refuse(R8.SUBJECT_REFERENCE_MISMATCH, field="quality_hold_id", detail="only a lot has a hold")
        c.step(
            machines.NCR,
            case,
            "CONTAINED",
            containment_note=memo,
            quality_hold_id=hold,
            no_hold_reason=why,
            contained_by_id=c.by,
            contained_at=Now(),
        )
        return record_case(c, case, "contain", "contained")

    return run("containNcr", arguments, work)


def investigate_ncr(
    caller: Caller,
    ncr_id: Any,
    *,
    root_cause_fa: Any,
    evidence_document_revision_ids: Any = (),
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        cause = inputs.text(root_cause_fa, "root_cause_fa", 2000, low=3)
        files = inputs.files_of(
            caller, evidence_document_revision_ids, required=False, owner=_owner_of(ncr_id)
        )
        case = c.versioned(QualityNcr, inputs.ident(ncr_id, "ncr_id"), expected_version)
        if case.state != "CONTAINED":  # the way back from ACTION_APPROVED is a new action, not this command
            refuse(R8.STATE_NOT_ALLOWED, field="state", detail="a contained case is analysed")
        c.step(
            machines.NCR,
            case,
            "INVESTIGATED",
            root_cause_fa=cause,
            investigated_by_id=c.by,
            investigated_at=Now(),
        )
        add_evidence(c, case, EvidenceStage.INVESTIGATION, files)
        return record_case(c, case, "investigate", "investigated")

    return run("investigateNcr", arguments, work)


def approve_action_plan(
    caller: Caller,
    ncr_id: Any,
    *,
    note: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Approves every PLANNED action together with the case."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.note(note)
        case = c.versioned(QualityNcr, inputs.ident(ncr_id, "ncr_id"), expected_version)
        actions = locked_actions(case)
        planned = [a for a in actions if a.state == "PLANNED"]
        c.not_author(case, field="ncr_id")
        for a in planned:
            c.not_author(a, a.owner_id, field="ncr_id")
        if machines.NCR.can(case.state, "ACTION_APPROVED") and not (
            planned and has_live_corrective(action_facts(actions))
        ):
            refuse(R8.CAPA_ACTION_MISSING, field="ncr_id", detail="the plan needs a corrective action (N8-6)")
        c.step(
            machines.NCR,
            case,
            "ACTION_APPROVED",
            action_plan_approved_by_id=c.by,
            action_plan_approved_at=Now(),
        )
        for a in planned:
            c.step(machines.CAPA, a, "APPROVED", approved_by_id=c.by, approved_at=Now())
            record_action(c, a, "approve", "approved")
        return record_case(c, case, "approve_action", "action_approved", memo)

    return run("approveNcrAction", arguments, work)


def verify_ncr(
    caller: Caller,
    ncr_id: Any,
    *,
    note: Any,
    evidence_document_revision_ids: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """By the quality manager, who did not work on the case (:func:`refuse_who_worked`)."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.note(note, 1000)
        files = inputs.files_of(
            caller, evidence_document_revision_ids, required=True, owner=_owner_of(ncr_id)
        )
        case = c.versioned(QualityNcr, inputs.ident(ncr_id, "ncr_id"), expected_version)
        actions = locked_actions(case)
        refuse_who_worked(c, case, actions, field="ncr_id")
        if case.state != "ACTION_APPROVED":
            refuse(R8.STATE_NOT_ALLOWED, field="state", detail="a case with an approved plan is verified")
        open_point = verify_refusal(action_facts(actions))
        if open_point is not None:
            refuse(open_point, field="ncr_id", detail="needs a corrective action that worked (N8-6)")
        add_evidence(c, case, EvidenceStage.VERIFICATION, files)
        c.step(machines.NCR, case, "VERIFIED", verified_by_id=c.by, verified_at=Now(), verification_note=memo)
        return record_case(c, case, "verify", "verified")

    return run("verifyNcr", arguments, work)


def close_ncr(
    caller: Caller,
    ncr_id: Any,
    *,
    note: Any,
    evidence_document_revision_ids: Any,
    verification_acknowledged: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Only a VERIFIED case, with evidence, without an active hold, by somebody who did not work on it."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.note(note, 1000)
        if verification_acknowledged is not True:
            refuse(R8.REQUIRED, field="verification_acknowledged")
        files = inputs.files_of(
            caller, evidence_document_revision_ids, required=True, owner=_owner_of(ncr_id)
        )
        case = c.versioned(QualityNcr, inputs.ident(ncr_id, "ncr_id"), expected_version)
        refuse_who_worked(c, case, locked_actions(case), field="ncr_id")
        if case.state == "CLOSED":
            refuse(R8.STATE_NOT_ALLOWED, field="state", detail="the case is already closed")
        if case.state != "VERIFIED":
            refuse(R8.NCR_NOT_VERIFIED, field="state", detail="no closure without verification")
        add_evidence(c, case, EvidenceStage.CLOSURE, files)
        c.step(machines.NCR, case, "CLOSED", closed_by_id=c.by, closed_at=Now(), closure_note=memo)
        return record_case(c, case, "close", "closed")

    return run("closeNcr", arguments, work)
