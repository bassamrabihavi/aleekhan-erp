"""Defect master (6.2) and defect reports from the shop floor.

The list and the meaning of the severity classes come from the factory; no code is shipped. DEC-149
(APPROVED, option a, employer 2026-12-24 08:23 UTC): the quality manager approves each code with one
severity. A report is raw information: it changes no quantity and is no QC result. Its batch reference
follows with PHASE_07."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller, RecordScope
from platform_core.product_identity.models import Serial

from .. import inputs, machines
from ..commands import Command, Outcome, db_guard, run
from ..common import DefectSeverity
from ..models import (
    DefectReportStatus,
    DefectScope,
    NcrState,
    QualityDefect,
    QualityDefectReport,
    QualityDefectReportEvidence,
    QualityNcr,
)
from ..refusals import R8, refuse
from .ncr import seen_anew

RES: Final = "quality.defect"
REPORT: Final = "quality.defect_report"


# ------------------------------------------------------------------------------------------- master
def _record(c: Command, d: QualityDefect, verb: str, event: str, reason: str = "", **after: Any) -> Outcome:
    payload = {"id": str(d.pk), "status": d.status}
    c.record(d, RES, verb, event, payload=payload, reason=reason, after=after or None)
    return Outcome.of(d)


_DEFECT_FIELDS: Final[Mapping[str, Callable[[Any], Any]]] = {
    "name_fa": lambda v: inputs.text(v, "name_fa", 200),
    "description_fa": lambda v: inputs.optional_text(v, "description_fa", 1000),
    "applies_to": lambda v: inputs.choice(v, "applies_to", DefectScope.values),
    "severity": lambda v: inputs.choice(v, "severity", DefectSeverity.values),
}


def propose_defect(
    caller: Caller,
    *,
    code: Any,
    name_fa: Any,
    applies_to: Any,
    severity: Any,
    description_fa: Any = None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        values = {k: check(arguments[k]) for k, check in _DEFECT_FIELDS.items()}
        return _record(
            c, c.create(QualityDefect, code=inputs.text(code, "code", 32), **values), "create", "proposed"
        )

    return run("proposeDefectCode", arguments, work)


def update_defect(
    caller: Caller,
    defect_id: Any,
    *,
    changes: Mapping[str, Any],
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Only while PROPOSED; the code itself does not change."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        new = inputs.changes(changes, _DEFECT_FIELDS)
        d = c.versioned(QualityDefect, inputs.ident(defect_id, "defect_id"), expected_version)
        if d.status != "PROPOSED":
            refuse(R8.STATE_NOT_ALLOWED, field="status", detail="an approved defect code does not change")
        c.update(d, **{k: _DEFECT_FIELDS[k](v) for k, v in new.items()})
        return _record(c, d, "update", "changed", changed=sorted(new))

    return run("updateDefectCode", arguments, work)


def approve_defect(
    caller: Caller,
    defect_id: Any,
    *,
    note: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """By a second person. N8-2 = DEC-149."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.note(note)
        d = c.versioned(QualityDefect, inputs.ident(defect_id, "defect_id"), expected_version)
        c.not_author(d, field="defect_id")
        c.step(machines.DEFECT, d, "APPROVED", approved_by_id=c.by, approved_at=Now())
        return _record(c, d, "approve", "approved", memo)

    return run("approveDefectCode", arguments, work)


def retire_defect(
    caller: Caller,
    defect_id: Any,
    *,
    reason: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        why = inputs.reason(reason)
        d = c.versioned(QualityDefect, inputs.ident(defect_id, "defect_id"), expected_version)
        c.not_author(d, field="defect_id")
        c.step(machines.DEFECT, d, "RETIRED")
        return _record(c, d, "retire", "retired", why)

    return run("retireDefectCode", arguments, work)


# ------------------------------------------------------------------------------------------- reports
def _record_report(c: Command, r: QualityDefectReport, verb: str, event: str) -> Outcome:
    payload = {"id": str(r.pk), "status": r.status, "ncr_id": str(r.ncr_id) if r.ncr_id else None}
    c.record(r, REPORT, verb, event, payload=payload)
    return Outcome.of(r)


def create_defect_report(
    caller: Caller,
    *,
    description_fa: Any,
    serial_id: Any = None,
    evidence_document_revision_ids: Any = (),
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        serial = inputs.optional_ident(serial_id, "serial_id")
        if serial is not None:
            inputs.exists(Serial, serial)
        files = inputs.files_of(caller, evidence_document_revision_ids, required=False)
        r = c.create(
            QualityDefectReport,
            description_fa=inputs.text(description_fa, "description_fa", 1000, low=3),
            serial_id=serial,
        )
        with db_guard(field="evidence_document_revision_ids"):
            for f in files:
                QualityDefectReportEvidence.objects.create(
                    defect_report=r, document_revision=f, added_by_id=c.by
                )
        return _record_report(c, r, "create", "created")

    # the reporter owns his report, so a role with the grant mode OWN may write it
    own = RecordScope(owners=frozenset({caller.user_id}))
    return run("createDefectReport", arguments, work, record_scope=lambda: own)


def triage_defect_report(
    caller: Caller,
    defect_report_id: Any,
    *,
    outcome: Any,
    note: Any,
    ncr_id: Any = None,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Link the report to a case that is still open work, or dismiss it with a note. Once only."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        link = inputs.choice(outcome, "outcome", ("LINK_TO_NCR", "DISMISS")) == "LINK_TO_NCR"
        memo = inputs.note(note)
        if link != (ncr_id is not None):
            refuse(R8.REQUIRED if link else R8.INVALID, field="ncr_id")
        case = c.lock(QualityNcr, inputs.ident(ncr_id, "ncr_id")) if link else None  # case before report
        r = c.versioned(
            QualityDefectReport, inputs.ident(defect_report_id, "defect_report_id"), expected_version
        )
        if case is not None:
            if case.state == NcrState.CLOSED:
                refuse(R8.STATE_NOT_ALLOWED, field="ncr_id", detail="a recurrence needs a new case")
            if r.serial_id and case.serial_id and r.serial_id != case.serial_id:
                refuse(
                    R8.SUBJECT_REFERENCE_MISMATCH, field="ncr_id", detail="the case is about another serial"
                )
        target = DefectReportStatus.LINKED_TO_NCR if link else DefectReportStatus.DISMISSED
        c.step(
            machines.DEFECT_REPORT,
            r,
            target,
            ncr=case,
            triage_note=memo,
            triaged_by_id=c.by,
            triaged_at=Now(),
        )
        if case is not None:
            seen_anew(c, case)
        return _record_report(c, r, "triage", "linked" if link else "dismissed")

    return run("triageDefectReport", arguments, work)
