"""Cliche code conflicts and the Commercial artwork decision (PHASE_03 / 03.3; ENG-04, DEC-009 A, C-87, C-88).

Conflict (``engineering_cliche_conflict``; STATE_TRANSITIONS 6.4)::

    raise     -> OPEN        engineering.cliche.manage: two or more live cliches with the same code
    (case-insensitive)
                             and different data (dimensions / labels): every imported variant becomes
                             DISPUTED, one
                             conflict item lists them; a DISPUTED cliche is refused in packages and
                             fabrication
                             requests (engine + DB guard). Identical rows are not a conflict.
    resolve   OPEN -> RESOLVED   engineering.cliche.approve (fresh MFA, BA), resolver != raiser:
                             KEEP_AS_SEPARATE (DEC-009 A): the second (and further) physical cliche gets a
                             NEW distinct
                             code; every variant goes back to IMPORTED_UNVERIFIED (verification is a later
                             revision).
                             ONE_IS_CORRECT / DATA_ERROR / dismiss are not decided -> RULE_NOT_APPROVED
                             (DEC-009).

Artwork decision (``commercial_cliche_artwork_approval``, C-88)::

    decide    commercial.cliche_artwork.approve (commercial_manager only; the owner does not hold it, DEC-062
              amendment): only for an engineering-APPROVED revision with customer approval PENDING; the
              decider is
              not the engineering approver of the revision; APPROVED / REJECTED (reason) is copied to the
              revision.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.commercial.models import ArtworkDecision, ClicheArtworkApproval
from platform_core.documents.models import DocumentRevision
from platform_core.engine.dbrules import db_rules
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import NothingToDo, UnitOfWork, unit_of_work, unit_of_work_or_nothing

from . import machines
from .common import (
    authorize,
    check_version,
    edge,
    lock,
    not_maker,
    optional_text,
    reason_text,
    record,
    via_role,
)
from .models import (
    Cliche,
    ClicheConflict,
    ClicheConflictStatus,
    ClicheConflictVariant,
    ClicheResolution,
    ClicheRevision,
    ClicheStatus,
    CustomerApproval,
    RevisionStatus,
)
from .refusals import Reason, refuse
from .tools import CLICHE_CODE_RE, cliche_code_taken

MANAGE: Final = "engineering.cliche.manage"
APPROVE: Final = "engineering.cliche.approve"
ARTWORK: Final = "commercial.cliche_artwork.approve"
CONFLICT: Final = "engineering.cliche_conflict"
COMPARED: Final = ("length_mm", "width_mm", "brand_label", "model_label", "size_label", "abbreviation")


def _norm(value: Any) -> Any:
    if isinstance(value, Decimal):
        return value.normalize()
    if isinstance(value, str):
        return " ".join(value.split()).casefold()
    return value


def cliche_differences(variants: Iterable[Mapping[str, Any]]) -> list[str]:
    """Field names (of :data:`COMPARED`) whose values differ between the variants; ``[]`` = identical rows."""
    rows = list(variants)
    out = []
    for f in COMPARED:
        if len({_norm(r.get(f)) for r in rows}) > 1:
            out.append(f.removesuffix("_mm"))
    return out


def _conflict_write(uow: UnitOfWork, verb: str, event: str, c: ClicheConflict, **kw: Any) -> None:
    record(
        uow,
        action=f"{CONFLICT}.{verb}",
        resource_type=CONFLICT,
        obj=c,
        event=f"{CONFLICT}.{event}",
        payload={"id": str(c.pk), "cliche_code": c.cliche_code, "status": c.status},
        after={"status": c.status, "differences": list(c.differences)},
        **kw,
    )


def _cliche_status(uow: UnitOfWork, caller: Caller, cl: Cliche, to: str, **update: Any) -> None:
    before = cl.status
    edge(machines.CLICHE, cl.status, to)
    with db_rules():
        Cliche.objects.filter(pk=cl.pk).update(status=to, updated_by_id=caller.user_id, **update)
    cl.refresh_from_db()
    record(
        uow,
        action="engineering.cliche.status",
        resource_type="engineering.cliche",
        obj=cl,
        event="engineering.cliche.status_changed",
        payload={"id": str(cl.pk), "status": cl.status},
        before={"status": before},
        after={"status": cl.status, "cliche_code": cl.cliche_code},
    )


def raise_cliche_conflict(
    caller: Caller, cliche_code: str, *, request_id: uuid.UUID | None = None
) -> ClicheConflict | None:
    """Check one code: ``None`` when it is not in conflict; otherwise the OPEN conflict (existing or new)."""
    authorize(caller, MANAGE)
    code = cliche_code.strip() if isinstance(cliche_code, str) else ""
    if not CLICHE_CODE_RE.fullmatch(code):
        refuse(Reason.CLICHE_CODE_FORMAT, field="cliche_code")
    out: list[ClicheConflict] = []
    with unit_of_work_or_nothing(caller.context(request_id)) as uow:
        live = list(
            Cliche.objects.select_for_update()
            .filter(cliche_code=code)
            .exclude(status=ClicheStatus.RETIRED)
            .order_by("created_at", "id")
        )
        open_ = ClicheConflict.objects.filter(cliche_code=code, status=ClicheConflictStatus.OPEN).first()
        if open_ is not None:
            out.append(open_)
            raise NothingToDo()
        if len(live) < 2:
            raise NothingToDo()
        diff = cliche_differences([{f: getattr(v, f) for f in COMPARED} for v in live])
        if not diff:
            raise NothingToDo()
        variants = [v for v in live if v.status in (ClicheStatus.IMPORTED_UNVERIFIED, ClicheStatus.DISPUTED)]
        if not variants:
            refuse(
                Reason.STATE_NOT_ALLOWED, field="cliche_code", detail="only imported cliches become DISPUTED"
            )
        for v in variants:  # a variant is DISPUTED before it is attached (DB guard)
            if v.status != ClicheStatus.DISPUTED:
                _cliche_status(uow, caller, v, ClicheStatus.DISPUTED)
        with db_rules():
            conflict = ClicheConflict.objects.create(
                cliche_code=code,
                differences=diff,
                raised_by_system=False,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
            for v in variants:
                ClicheConflictVariant.objects.create(conflict=conflict, cliche=v)
        conflict.refresh_from_db()
        _conflict_write(
            uow, "raise", "raised", conflict, scope={"variants": len(variants), "live": len(live)}
        )
        out.append(conflict)
    return out[0] if out else None


def resolve_cliche_conflict(
    caller: Caller,
    conflict_id: uuid.UUID,
    *,
    resolution: str,
    expected_version: int,
    new_codes: Mapping[Any, str] | None = None,
    note: str = "",
    request_id: uuid.UUID | None = None,
) -> ClicheConflict:
    """DEC-009 A: KEEP_AS_SEPARATE with a new distinct code for every variant but the one that keeps the
    code."""
    decision = authorize(caller, APPROVE)
    if resolution not in ClicheResolution.values:
        refuse(Reason.INVALID, field="resolution")
    if resolution != ClicheResolution.KEEP_AS_SEPARATE:
        refuse(
            Reason.CLICHE_RESOLUTION_NOT_DECIDED,
            field="resolution",
            detail="only KEEP_AS_SEPARATE is decided (DEC-009 A)",
        )
    text = optional_text(note, max_len=1000, field="note")
    with unit_of_work(caller.context(request_id)) as uow:
        c = lock(ClicheConflict, conflict_id)
        check_version(c, expected_version)
        not_maker(caller, c.created_by_id, Reason.RESOLVER_IS_RAISER, field="conflict")
        edge(machines.CLICHE_CONFLICT, c.status, ClicheConflictStatus.RESOLVED)
        variant_ids = list(
            ClicheConflictVariant.objects.filter(conflict=c)
            .order_by("created_at", "id")
            .values_list("cliche_id", flat=True)
        )
        variants = {v.pk: v for v in Cliche.objects.select_for_update().filter(pk__in=variant_ids)}
        renames: dict[uuid.UUID, str] = {}
        for raw, value in (new_codes or {}).items():
            try:
                vid = uuid.UUID(str(raw))
            except ValueError:
                refuse(Reason.INVALID, field="new_codes")
            if vid not in variants:
                refuse(
                    Reason.INVALID, field="new_codes", detail="a new code names a cliche outside the conflict"
                )
            code = value.strip() if isinstance(value, str) else ""
            if not CLICHE_CODE_RE.fullmatch(code) or code.casefold() == c.cliche_code.casefold():
                refuse(Reason.CLICHE_CODE_FORMAT, field="new_codes")
            renames[vid] = code
        holder = (
            Cliche.objects.filter(cliche_code=c.cliche_code)
            .exclude(pk__in=list(variants))
            .exclude(status=ClicheStatus.RETIRED)
            .exists()
        )
        if len(renames) != len(variants) - (0 if holder else 1):
            refuse(
                Reason.CLICHE_CONFLICT_CODES_REQUIRED,
                field="new_codes",
                detail="every variant but one (all if a live cliche keeps the code) needs a new code",
            )
        if len({v.casefold() for v in renames.values()}) != len(renames):
            refuse(Reason.CLICHE_CODE_CONFLICT, field="new_codes")
        for code in renames.values():
            if cliche_code_taken(code, exclude=list(variants)):
                refuse(Reason.CLICHE_CODE_CONFLICT, field="new_codes", detail="a new code is already used")
        for vid in variant_ids:
            v = variants[vid]
            update: dict[str, Any] = {}
            if vid in renames:
                update["cliche_code"] = renames[vid]
            if v.status == ClicheStatus.DISPUTED:
                _cliche_status(uow, caller, v, ClicheStatus.IMPORTED_UNVERIFIED, **update)
            elif update:
                refuse(
                    Reason.STATE_NOT_ALLOWED, field="new_codes", detail="only a DISPUTED cliche is renamed"
                )
        ClicheConflict.objects.filter(pk=c.pk).update(
            status=ClicheConflictStatus.RESOLVED,
            resolution=resolution,
            resolution_note=text,
            resolved_by_id=caller.user_id,
            resolved_at=Now(),
            updated_by_id=caller.user_id,
        )
        c.refresh_from_db()
        _conflict_write(
            uow,
            "resolve",
            "resolved",
            c,
            before={"status": "OPEN"},
            scope={**via_role(decision), "resolution": resolution, "renamed": len(renames)},
        )
    return c


def dismiss_cliche_conflict(caller: Caller, conflict_id: uuid.UUID, **_kw: Any) -> ClicheConflict:
    """Dismissing a conflict leaves the codes unusable or hides a real difference: not decided (DEC-009)."""
    authorize(caller, APPROVE)
    refuse(
        Reason.CLICHE_RESOLUTION_NOT_DECIDED, field="conflict_id", detail="dismissal is not decided (DEC-009)"
    )


# --------------------------------------------------------------------------------- Commercial artwork (C-88)
def decide_cliche_artwork(
    caller: Caller,
    revision_id: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    note: str = "",
    evidence_document_revision_id: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> ClicheArtworkApproval:
    decision = authorize(caller, ARTWORK)
    text = reason_text(note, field="note") if not approve else optional_text(note, max_len=1000, field="note")
    if (
        evidence_document_revision_id is not None
        and not DocumentRevision.objects.filter(pk=evidence_document_revision_id).exists()
    ):
        raise NotFound()
    target = CustomerApproval.APPROVED if approve else CustomerApproval.REJECTED
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(ClicheRevision, revision_id)
        check_version(r, expected_version)
        if r.decided_by_id == caller.user_id:
            refuse(Reason.ARTWORK_DECIDER_IS_ENGINEERING_APPROVER, field="revision")
        if r.status != RevisionStatus.APPROVED:
            refuse(
                Reason.STATE_NOT_ALLOWED,
                field="revision",
                detail="the revision is engineering-APPROVED first",
            )
        edge(machines.CUSTOMER_APPROVAL, r.customer_approval, target, field="customer_approval")
        with db_rules():
            a = ClicheArtworkApproval.objects.create(
                cliche_revision=r,
                decision=ArtworkDecision.APPROVED if approve else ArtworkDecision.REJECTED,
                note=text,
                customer_evidence_document_revision_id=evidence_document_revision_id,
                decided_by_id=caller.user_id,
            )
            ClicheRevision.objects.filter(pk=r.pk).update(
                customer_approval=target, updated_by_id=caller.user_id
            )
        r.refresh_from_db()
        record(
            uow,
            action=ARTWORK if approve else "commercial.cliche_artwork.reject",
            resource_type="commercial.cliche_artwork",
            obj=r,
            event=f"commercial.cliche_artwork.{'approved' if approve else 'rejected'}",
            payload={"id": str(a.pk), "cliche_revision_id": str(r.pk), "decision": a.decision},
            before={"customer_approval": CustomerApproval.PENDING},
            after={"customer_approval": r.customer_approval},
            reason=text if not approve else "",
            scope=via_role(decision),
        )
    return a


def usable_cliche_revisions(ids: Sequence[uuid.UUID]) -> set[uuid.UUID]:
    from .tools import usable_cliche_revision_q

    return set(
        ClicheRevision.objects.filter(usable_cliche_revision_q(), pk__in=list(ids)).values_list(
            "pk", flat=True
        )
    )
