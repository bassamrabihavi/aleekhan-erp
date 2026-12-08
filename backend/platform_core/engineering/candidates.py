"""Die candidate review and legacy tracker reconciliation (PHASE_03 / 03.3; ENG-02, DEC-007 C, DIE-04..06,
STATE_TRANSITIONS 6.2).

Candidate::

    triage    EXTRACTED|NEEDS_INFO -> REJECTED | NEEDS_INFO (reason) | TRIAGED
              engineering.die_candidate.review;
              MATCH_EXISTING links an existing usable die; PROPOSE_NEW creates a DRAFT die (also needs
              engineering.die.manage). Never a code: a code is issued only by engineering.die_code.issue
              (ENG-02).
    register  TRIAGED -> LINKED_TO_TRACKER   the die is in the system register (DEC-007 C: the system is the
              register; the Excel tracker is evidence). Later states mirror the die (``mirror``).

Tracker link (``engineering_die_tracker_link``)::

    suggest   -> SUGGESTED    engineering.die_tracker.manage (manual basis or the deterministic suggestions of
                              ``tracker_rules.suggest_links``)
    confirm   SUGGESTED -> CONFIRMED   one CONFIRMED link per tracker row (DB unique)
    reject    SUGGESTED -> REJECTED    reason
    revoke    CONFIRMED -> REVOKED     reason
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.dbrules import db_rules
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import NothingToDo, UnitOfWork, unit_of_work, unit_of_work_or_nothing

from . import machines, tracker_rules
from .common import authorize, check_version, edge, lock, optional_text, reason_text, record, uuid_of
from .dxf_parse import normalise_name
from .models import (
    CandidateStatus,
    Die,
    DieCandidate,
    DieCode,
    DieRevision,
    DieStatus,
    DieTrackerEntry,
    DieTrackerLink,
    DxfArtifact,
    TrackerLinkBasis,
    TrackerLinkStatus,
    TriageDecision,
)
from .refusals import Reason, refuse
from .tools import new_die

REVIEW: Final = "engineering.die_candidate.review"
DIE_MANAGE: Final = "engineering.die.manage"
TRACKER: Final = "engineering.die_tracker.manage"
CAND: Final = "engineering.die_candidate"
LINK: Final = "engineering.die_tracker_link"
_TRIAGE_TARGET: Final = {
    TriageDecision.REJECT: CandidateStatus.REJECTED,
    TriageDecision.NEEDS_INFO: CandidateStatus.NEEDS_INFO,
    TriageDecision.MATCH_EXISTING: CandidateStatus.TRIAGED,
    TriageDecision.PROPOSE_NEW: CandidateStatus.TRIAGED,
}


def _cand_write(uow: UnitOfWork, verb: str, c: DieCandidate, before: str, **kw: Any) -> None:
    record(
        uow,
        action=f"{CAND}.{verb}",
        resource_type=CAND,
        obj=c,
        event=f"{CAND}.status_changed",
        payload={
            "id": str(c.pk),
            "status": c.status,
            "die_id": str(c.linked_die_id) if c.linked_die_id else None,
        },
        before={"status": before},
        after={"status": c.status, "triage_decision": c.triage_decision},
        **kw,
    )


def triage_candidate(
    caller: Caller,
    candidate_id: uuid.UUID,
    *,
    decision: str,
    expected_version: int,
    die_id: uuid.UUID | None = None,
    new_die: dict[str, Any] | None = None,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> DieCandidate:
    authorize(caller, REVIEW)
    if decision not in TriageDecision.values:
        refuse(Reason.INVALID, field="decision")
    target = _TRIAGE_TARGET[TriageDecision(decision)]
    text = (
        reason_text(reason)
        if decision in (TriageDecision.REJECT, TriageDecision.NEEDS_INFO)
        else optional_text(reason, max_len=1000, field="reason")
    )
    if decision == TriageDecision.MATCH_EXISTING and die_id is None:
        refuse(Reason.REQUIRED, field="die_id")
    if decision == TriageDecision.PROPOSE_NEW:
        authorize(caller, DIE_MANAGE)
        if not isinstance(new_die, dict):
            refuse(Reason.REQUIRED, field="new_die")
    with unit_of_work(caller.context(request_id)) as uow:
        c = lock(DieCandidate, candidate_id)
        check_version(c, expected_version)
        before = c.status
        edge(machines.CANDIDATE, c.status, target)
        linked: uuid.UUID | None = None
        if decision == TriageDecision.MATCH_EXISTING:
            d = Die.objects.filter(pk=uuid_of(die_id, field="die_id")).first()
            if d is None:
                raise NotFound()
            if d.status in (DieStatus.RETIRED, DieStatus.DISPUTED):
                refuse(Reason.DIE_NOT_USABLE, field="die_id")
            linked = d.pk
        elif decision == TriageDecision.PROPOSE_NEW:
            assert new_die is not None
            name = new_die.get("die_name") or c.candidate_name_normalized
            d = new_die_from(uow, caller, name=name, data=new_die)
            linked = d.pk
        with db_rules():
            DieCandidate.objects.filter(pk=c.pk).update(
                status=target,
                triage_decision=decision,
                linked_die_id=linked,
                reviewed_by_id=caller.user_id,
                reviewed_at=Now(),
                review_reason=text,
                updated_by_id=caller.user_id,
            )
        c.refresh_from_db()
        _cand_write(uow, "triage", c, before, reason=text)
    return c


def new_die_from(uow: UnitOfWork, caller: Caller, *, name: str, data: dict[str, Any]) -> Die:
    product = data.get("product_id")
    return new_die(
        uow,
        caller,
        die_name=name,
        material=str(data.get("material") or ""),
        product_id=uuid.UUID(str(product)) if product else None,
        desc=str(data.get("description_fa") or ""),
    )


def register_candidate(
    caller: Caller,
    candidate_id: uuid.UUID,
    *,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> DieCandidate:
    """TRIAGED -> LINKED_TO_TRACKER: the linked die is in the system register (DEC-007 C)."""
    authorize(caller, REVIEW)
    with unit_of_work(caller.context(request_id)) as uow:
        c = lock(DieCandidate, candidate_id)
        check_version(c, expected_version)
        edge(machines.CANDIDATE, c.status, CandidateStatus.LINKED_TO_TRACKER)
        if c.linked_die_id is None:
            refuse(Reason.DIE_NOT_LINKED, field="candidate_id")
        DieCandidate.objects.filter(pk=c.pk).update(
            status=CandidateStatus.LINKED_TO_TRACKER, updated_by_id=caller.user_id
        )
        c.refresh_from_db()
        _cand_write(uow, "register", c, CandidateStatus.TRIAGED)
    return c


# ------------------------------------------------------------------------------------------- tracker links
def _link_write(uow: UnitOfWork, verb: str, event: str, link: DieTrackerLink, **kw: Any) -> None:
    record(
        uow,
        action=f"{LINK}.{verb}",
        resource_type=LINK,
        obj=link,
        event=f"{LINK}.{event}",
        payload={
            "id": str(link.pk),
            "tracker_entry_id": str(link.tracker_entry_id),
            "die_id": str(link.die_id),
            "status": link.status,
        },
        after={"status": link.status, "basis": link.basis},
        **kw,
    )


def suggest_tracker_link(
    caller: Caller,
    entry_id: uuid.UUID,
    *,
    die_id: uuid.UUID,
    basis: str = TrackerLinkBasis.MANUAL,
    request_id: uuid.UUID | None = None,
) -> DieTrackerLink:
    authorize(caller, TRACKER)
    if basis not in TrackerLinkBasis.values:
        refuse(Reason.INVALID, field="basis")
    with unit_of_work(caller.context(request_id)) as uow:
        entry = lock(DieTrackerEntry, entry_id)
        d = Die.objects.filter(pk=die_id).first()
        if d is None:
            raise NotFound()
        if DieTrackerLink.objects.filter(
            tracker_entry=entry, die=d, status__in=[TrackerLinkStatus.SUGGESTED, TrackerLinkStatus.CONFIRMED]
        ).exists():
            refuse(Reason.LINK_EXISTS, field="die_id")
        with db_rules():
            link = DieTrackerLink.objects.create(
                tracker_entry=entry,
                die=d,
                basis=basis,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        link.refresh_from_db()
        _link_write(uow, "suggest", "suggested", link)
    return link


def suggest_tracker_links(
    caller: Caller, entry_id: uuid.UUID, *, request_id: uuid.UUID | None = None
) -> list[DieTrackerLink]:
    """Store the deterministic suggestions of one tracker row (``tracker_rules.suggest_links``)."""
    authorize(caller, TRACKER)
    out: list[DieTrackerLink] = []
    with unit_of_work_or_nothing(caller.context(request_id)) as uow:
        entry = lock(DieTrackerEntry, entry_id)
        facts = []
        for d in Die.objects.exclude(status=DieStatus.RETIRED).select_related("product").order_by("id"):
            code = (
                DieCode.objects.filter(die=d).order_by("-created_at").values_list("code", flat=True).first()
            )
            names = set(
                DxfArtifact.objects.filter(
                    pk__in=DieRevision.objects.filter(die=d, dxf_artifact__isnull=False).values(
                        "dxf_artifact_id"
                    )
                ).values_list("original_name", flat=True)
            )
            facts.append(
                tracker_rules.DieFacts(
                    die_id=str(d.pk),
                    code=code,
                    name_key=normalise_name(d.die_name),
                    product_no=d.product.product_no if d.product_id else None,
                    file_names=frozenset(normalise_name(n) for n in names),
                )
            )
        suggestions = tracker_rules.suggest_links(
            tracker_rules.EntryFacts(
                entry.die_code, entry.die_name_raw, entry.product_ref_raw, entry.file_name_raw
            ),
            facts,
        )
        live = set(
            DieTrackerLink.objects.filter(
                tracker_entry=entry, status__in=[TrackerLinkStatus.SUGGESTED, TrackerLinkStatus.CONFIRMED]
            ).values_list("die_id", flat=True)
        )
        for s in suggestions:
            if uuid.UUID(s.die_id) in live:
                continue
            link = DieTrackerLink.objects.create(
                tracker_entry=entry,
                die_id=uuid.UUID(s.die_id),
                basis=s.basis,
                suggested_by_system=True,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
            link.refresh_from_db()
            _link_write(uow, "suggest", "suggested", link, scope={"by_system": True})
            out.append(link)
        if not out:
            raise NothingToDo()
    return out


def decide_tracker_link(
    caller: Caller,
    link_id: uuid.UUID,
    *,
    to: str,
    expected_version: int,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> DieTrackerLink:
    """CONFIRMED / REJECTED (reason) / REVOKED (reason)."""
    authorize(caller, TRACKER)
    if to not in (TrackerLinkStatus.CONFIRMED, TrackerLinkStatus.REJECTED, TrackerLinkStatus.REVOKED):
        refuse(Reason.INVALID, field="status")
    text = (
        reason_text(reason)
        if to != TrackerLinkStatus.CONFIRMED
        else optional_text(reason, max_len=1000, field="reason")
    )
    verb = {"CONFIRMED": "confirm", "REJECTED": "reject", "REVOKED": "revoke"}[to]
    with unit_of_work(caller.context(request_id)) as uow:
        link = lock(DieTrackerLink, link_id)
        check_version(link, expected_version)
        before = link.status
        edge(machines.TRACKER_LINK, link.status, to)
        if (
            to == TrackerLinkStatus.CONFIRMED
            and DieTrackerLink.objects.filter(
                tracker_entry_id=link.tracker_entry_id, status=TrackerLinkStatus.CONFIRMED
            ).exists()
        ):
            refuse(Reason.TRACKER_ENTRY_ALREADY_LINKED, field="link_id")
        extra: dict[str, Any] = {}
        if before == TrackerLinkStatus.SUGGESTED:
            extra = {"decided_by_id": caller.user_id, "decided_at": Now()}
        with db_rules():
            DieTrackerLink.objects.filter(pk=link.pk).update(
                status=to, reason=text, updated_by_id=caller.user_id, **extra
            )
        link.refresh_from_db()
        _link_write(uow, verb, to.lower(), link, before={"status": before}, reason=text)
    return link
