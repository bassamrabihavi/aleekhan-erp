"""Suggestions of the assistant kept as a note (PHASE_11 / 11.3, D17; N11-7 = DEC-138 (a), APPROVED; AI-02).

A note is a text and, if wanted, the number of a page of the closed list ``ai/pages.py``, where the person
does it by hand with his own rights. There is no command, no task, no target record, no value for a form and
no function that executes, approves or converts it. The link is made at display and only for a page the reader
may open."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from typing import Any, Final

from django.db import models

from platform_core.authz.policy import Caller, request_cache
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import unit_of_work
from platform_core.rules import gates
from platform_core.rules.p11common import authorize, check_version, clean, db_guard, lock, reason_of, record11
from platform_core.rules.refusals import R11, refuse

from . import pages, placeholders, texts
from .models import AiActionProposal, AiRequest, AiRequestState, AiSourceReference, ProposalStatus
from .outbound import load_names, screen_note
from .runner import load_lookup

CREATE: Final = "ai.proposal.create"
RESOURCE: Final = "platform.ai_action_proposal"
DELETED_TEXT: Final = "متن حذف شده است"


def create(
    caller: Caller,
    ai_request_id: uuid.UUID,
    *,
    text: str,
    target_page: int | None = None,
    request_id: uuid.UUID | None = None,
) -> AiActionProposal:
    authorize(caller, CREATE)
    gates.require_operation("createAiActionProposal")
    note = clean(text, field="text", max_len=4000)
    if target_page is not None and (type(target_page) is not int or not pages.may_open(caller, target_page)):
        refuse(R11.INVALID, field="target_page", detail="a page of the list that you may open")
    stored = screen_note(
        note,
        sees_customers=placeholders.sees_customers(caller),
        names=load_names(),
        known_names=placeholders.of_request(ai_request_id),
        system_ids=_record_ids(caller, ai_request_id),
    )
    if not stored:
        refuse(R11.INVALID, field="text", detail="no contact, payroll, price or password data in a note")
    pk = uuid.uuid4()
    key_ref, blob = texts.seal(stored, pk, "text")
    with unit_of_work(caller.context(request_id)) as uow:
        r = AiRequest.objects.filter(pk=ai_request_id, conversation__owner_id=caller.user_id).first()
        if r is None:
            raise NotFound()
        if r.state != AiRequestState.ANSWERED or r.text_deleted_at is not None:
            refuse(R11.STATE_NOT_ALLOWED, field="state", detail="only for an answered question")
        texts.hold(key_ref)
        with db_guard():
            p = AiActionProposal.objects.create(
                id=pk, request=r, text_ciphertext=blob, key_ref=key_ref, target_page=target_page
            )
        p.refresh_from_db()
        record11(uow, RESOURCE, "create", "created", p, {"id": str(p.pk), "status": p.status})
    return p


def _record_ids(caller: Caller, ai_request_id: uuid.UUID) -> set[uuid.UUID]:
    """Records of the person's own question: a note may copy their ids from the question or the answer."""
    r = AiRequest.objects.filter(pk=ai_request_id, conversation__owner_id=caller.user_id).first()
    if r is None or r.text_deleted_at is not None:
        return set()
    typed = {ref.record_id for ref in load_lookup(r)[0] if ref.record_id is not None}
    return typed | set(AiSourceReference.objects.filter(request=r).values_list("entity_id", flat=True))


def my_rows(caller: Caller) -> models.QuerySet[AiActionProposal]:
    """Own notes, newest first; the view pages through it."""
    authorize(caller, CREATE)
    rows = AiActionProposal.objects.filter(request__conversation__owner_id=caller.user_id)
    return rows.order_by("-created_at", "id")


def list_mine(caller: Caller, *, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
    return views(caller, my_rows(caller)[offset : offset + min(limit, 100)])


def views(caller: Caller, rows: Iterable[AiActionProposal]) -> list[dict[str, Any]]:
    """The notes of one page: names and the rights to the linked pages are read once."""
    rows = list(rows)
    names = placeholders.Names({p.request_id for p in rows})
    with request_cache():
        linked = {p.target_page for p in rows if p.target_page is not None}
        openable = {n for n in linked if pages.may_open(caller, n)}
        return [_view(caller, p, names, openable) for p in rows]


def view(caller: Caller, p: AiActionProposal) -> dict[str, Any]:
    return views(caller, [p])[0]


def _view(
    caller: Caller, p: AiActionProposal, names: placeholders.Names, openable: set[int]
) -> dict[str, Any]:
    text = texts.shown(p.text_ciphertext, p.pk, "text", p.key_ref, deleted=DELETED_TEXT)
    return {
        "proposal_id": str(p.pk),
        "request_id": str(p.request_id),
        "text": placeholders.restore(text, p.request_id, caller, names),
        "target_page": p.target_page,
        "target_link": None
        if p.target_page is None
        else pages.link(p.target_page, openable=p.target_page in openable),
        "status": p.status,
        "executable": False,
        "created_at": p.created_at,
        "row_version": p.row_version,
    }


def dismiss(
    caller: Caller,
    proposal_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> AiActionProposal:
    authorize(caller, CREATE)
    why = reason_of(reason)
    if not AiActionProposal.objects.filter(
        pk=proposal_id, request__conversation__owner_id=caller.user_id
    ).exists():
        raise NotFound()
    with unit_of_work(caller.context(request_id)) as uow:
        p = lock(AiActionProposal, proposal_id)
        check_version(p, expected_version)
        if p.status != ProposalStatus.OPEN:
            refuse(R11.STATE_NOT_ALLOWED, field="status", detail="already dismissed")
        AiActionProposal.objects.filter(pk=p.pk).update(status=ProposalStatus.DISMISSED)
        p.refresh_from_db()
        record11(uow, RESOURCE, "dismiss", "dismissed", p, {"id": str(p.pk), "status": p.status}, reason=why)
    return p
