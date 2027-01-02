"""Questions of a person to the assistant (PHASE_11 / 11.3, D15, D17a). Every record belongs to its user: for
anybody else it does not exist (404).

``ask`` never sends anything. It filters the text, stores what was typed and exactly what would leave, and
waits. **Every** question is sent only after its user has seen that text and confirmed it (``confirm``);
``ai/runner.py`` sends it. A question the filter refuses is
stored as REFUSED with its reason. Off, stopped, quota and ceiling are errors: nothing is stored then.
"""

from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta
from typing import Any, Final

from django.db import models
from django.db.models.functions import Now

from platform_core.authz.policy import Caller, RecordScope, can, request_cache
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import unit_of_work
from platform_core.rules import gates
from platform_core.rules.p11common import authorize, check_version, clean, db_guard, lock, record11
from platform_core.rules.refusals import R11, refuse

from . import budget, gateway, placeholders, text_keys, texts, tools
from .models import (
    AiConversation,
    AiRequest,
    AiRequestState,
    AiSourceReference,
    AiToolCall,
    ConversationStatus,
    ToolOutcome,
)
from .outbound import canonical, load_names, screen_note, screen_question
from .policy import LIMITS, POLICY_VERSION, USE
from .runner import STORE_UNUSABLE, dump_lookup, load_answer, load_lookup, record_request

CONVERSATION: Final = "platform.ai_conversation"
AUDIT_READ: Final = "ai.audit.read"
DELETED_TITLE: Final = "متن حذف شده است"
S = AiRequestState
OPEN_STATES: Final = (S.QUEUED, S.RUNNING)


# ------------------------------------------------------------------------------------------ conversations
def create_conversation(caller: Caller, *, title: str, request_id: uuid.UUID | None = None) -> AiConversation:
    authorize(caller, USE)
    gates.require_operation("createAiConversation")
    text = screen_note(
        clean(title, field="title", max_len=200),
        sees_customers=placeholders.sees_customers(caller),
        names=load_names(),
        known_names={},
    )
    if not text:
        refuse(R11.INVALID, field="title", detail="no contact, payroll, price or password data in a title")
    pk = uuid.uuid4()
    key_ref, blob = texts.seal(text[:200], pk, "title")
    with unit_of_work(caller.context(request_id)) as uow:
        texts.hold(key_ref)
        c = AiConversation.objects.create(
            id=pk, owner_id=caller.user_id, title_ciphertext=blob, key_ref=key_ref
        )
        c.refresh_from_db()
        record11(uow, CONVERSATION, "create", "created", c, {"id": str(c.pk), "status": c.status})
    return c


def _own_conversation(caller: Caller, conversation_id: uuid.UUID) -> AiConversation:
    c = AiConversation.objects.filter(pk=conversation_id, owner_id=caller.user_id).first()
    if c is None:
        raise NotFound()
    return c


def _own_request(caller: Caller, request_id: uuid.UUID) -> AiRequest:
    r = AiRequest.objects.filter(pk=request_id, conversation__owner_id=caller.user_id).first()
    if r is None:
        raise NotFound()
    return r


def conversation_rows(caller: Caller) -> models.QuerySet[AiConversation]:
    """Own conversations, newest first; the view pages through it."""
    authorize(caller, USE)
    return AiConversation.objects.filter(owner_id=caller.user_id).order_by("-created_at", "id")


def conversations(caller: Caller, *, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
    rows = conversation_rows(caller)
    return [conversation_view(c) for c in rows[offset : offset + min(limit, 100)]]


def conversation(caller: Caller, conversation_id: uuid.UUID) -> dict[str, Any]:
    authorize(caller, USE)
    return conversation_view(_own_conversation(caller, conversation_id))


def conversation_view(c: AiConversation) -> dict[str, Any]:
    return {
        "conversation_id": str(c.pk),
        "title": texts.shown(c.title_ciphertext, c.pk, "title", c.key_ref, deleted=DELETED_TITLE),
        "status": c.status,
        "created_at": c.created_at,
        "row_version": c.row_version,
    }


def archive(
    caller: Caller,
    conversation_id: uuid.UUID,
    *,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> AiConversation:
    authorize(caller, USE)
    _own_conversation(caller, conversation_id)
    with unit_of_work(caller.context(request_id)) as uow:
        c = lock(AiConversation, conversation_id)
        check_version(c, expected_version)
        if c.status != ConversationStatus.ACTIVE:
            refuse(R11.STATE_NOT_ALLOWED, field="status", detail="already archived")
        AiConversation.objects.filter(pk=c.pk).update(status=ConversationStatus.ARCHIVED)
        c.refresh_from_db()
        record11(uow, CONVERSATION, "archive", "archived", c, {"id": str(c.pk), "status": c.status})
    return c


# ---------------------------------------------------------------------------------------------- questions
def ask(
    caller: Caller, conversation_id: uuid.UUID, *, question: str, request_id: uuid.UUID | None = None
) -> AiRequest:
    authorize(caller, USE)
    gates.require_operation("askAiQuestion")
    c = _own_conversation(caller, conversation_id)
    if c.status != ConversationStatus.ACTIVE:
        refuse(R11.STATE_NOT_ALLOWED, field="status", detail="the conversation is archived")
    _check_text(question)
    gateway.require_on()
    budget.require_room()
    screened = screen_question(
        question,
        sees_customers=placeholders.sees_customers(caller),
        resolve=tools.resolver(caller),
        names=load_names(),
    )
    too_long = max(len(screened.question or ""), len(screened.outbound or "")) > LIMITS.max_question_chars
    if too_long:
        refuse(R11.INVALID, field="question", detail="the filtered question is too long")
    pk = uuid.uuid4()
    values: dict[str, Any] = {}
    key_ref = ""
    for column, text in (
        ("question", screened.question),
        ("outbound_question", screened.outbound),
        ("references", dump_lookup(screened) if screened.question else None),
    ):
        if text is not None:
            key_ref, values[f"{column}_ciphertext"] = texts.seal(text, pk, column, key_ref)
    if screened.refusal is not None:
        values |= {"state": S.REFUSED, "refusal_reason": screened.refusal, "finished_at": db_now()}
    else:
        values["state"] = S.NEEDS_CONFIRMATION
    with unit_of_work(caller.context(request_id)) as uow:  # its chain lock makes the count exact
        _quota(caller)
        texts.hold(key_ref)
        with db_guard():
            r = AiRequest.objects.create(
                id=pk, conversation=c, key_ref=key_ref, policy_version=POLICY_VERSION, **values
            )
        if screened.placeholders:
            placeholders.store(r.pk, screened.placeholders)
        r.refresh_from_db()
        record_request(
            uow,
            r,
            "ask",
            "asked",
            before=None,
            references=[f"{x.kind}:{x.outcome}" for x in screened.references],
            placeholder_count=len(screened.placeholders),
            flag_count=len(screened.flags),
        )
    return r


def _check_text(question: object) -> None:
    """Length first, then one pass over the characters; no pattern sees a text that is too long."""
    if not isinstance(question, str) or not question.strip():
        refuse(R11.REQUIRED, field="question")
    if len(question) > LIMITS.max_question_chars:
        refuse(R11.INVALID, field="question", detail=f"at most {LIMITS.max_question_chars} characters")
    if any("\ud800" <= c <= "\udfff" for c in question):
        refuse(R11.INVALID, field="question", detail="the text holds broken characters")
    text = canonical(question)
    if not any(c.isalnum() for c in text):  # invisible characters or signs only
        refuse(R11.REQUIRED, field="question", detail="no readable text")
    if len(text) > LIMITS.max_question_chars:  # one sign can stand for a whole phrase
        refuse(R11.INVALID, field="question", detail=f"at most {LIMITS.max_question_chars} characters")


def used(caller: Caller) -> tuple[int, int]:
    """(questions of this person in the last hour, refused ones included; those that wait or run now)."""
    mine = AiRequest.objects.filter(conversation__owner_id=caller.user_id)
    recent = mine.filter(created_at__gt=db_now() - timedelta(hours=1)).count()
    return recent, mine.filter(state__in=OPEN_STATES).count()


def _quota(caller: Caller) -> None:
    recent, waiting = used(caller)
    if recent >= LIMITS.questions_per_hour or waiting >= LIMITS.open_questions:
        refuse(R11.AI_QUOTA_EXCEEDED, detail="too many questions; wait for the open ones")


def confirm(
    caller: Caller, ai_request_id: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> AiRequest:
    """The person has seen the text that leaves. Nothing in it can be changed any more."""
    authorize(caller, USE)
    gates.require_operation("confirmAiQuestion")
    _own_request(caller, ai_request_id)
    gateway.require_on()
    budget.require_room()
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(AiRequest, ai_request_id)
        check_version(r, expected_version)
        if r.state != S.NEEDS_CONFIRMATION:
            refuse(R11.STATE_NOT_ALLOWED, field="state", detail=f"not possible in {r.state}")
        if used(caller)[1] >= LIMITS.open_questions:
            refuse(R11.AI_QUOTA_EXCEEDED, detail="wait for the open questions")
        texts.hold(r.key_ref)  # a text nobody can read is not sent
        with db_guard():
            AiRequest.objects.filter(pk=r.pk).update(state=S.QUEUED, confirmed_at=Now())
        r.refresh_from_db()
        record_request(uow, r, "confirm", "confirmed", before=S.NEEDS_CONFIRMATION)
    return r


def cancel(
    caller: Caller, ai_request_id: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> AiRequest:
    """Possible at any time before the end. A running call may still cost money; its answer is thrown away."""
    authorize(caller, USE)
    _own_request(caller, ai_request_id)
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(AiRequest, ai_request_id)
        check_version(r, expected_version)
        if r.state not in (S.NEEDS_CONFIRMATION, *OPEN_STATES):
            refuse(R11.STATE_NOT_ALLOWED, field="state", detail=f"not possible in {r.state}")
        before = r.state
        AiRequest.objects.filter(pk=r.pk).update(state=S.CANCELLED, finished_at=Now())
        r.refresh_from_db()
        record_request(uow, r, "cancel", "cancelled", before=before)
    return r


# -------------------------------------------------------------------------------------------------- views
def request_rows(caller: Caller, conversation_id: uuid.UUID) -> models.QuerySet[AiRequest]:
    """The questions of an own conversation, oldest first; the view pages through it."""
    authorize(caller, USE)
    c = _own_conversation(caller, conversation_id)
    return AiRequest.objects.filter(conversation=c).order_by("created_at", "id")


def requests(
    caller: Caller, conversation_id: uuid.UUID, *, limit: int = 100, offset: int = 0
) -> list[dict[str, Any]]:
    rows = request_rows(caller, conversation_id)
    return request_views(caller, rows[offset : offset + min(limit, 100)])


def request(caller: Caller, ai_request_id: uuid.UUID) -> dict[str, Any]:
    authorize(caller, USE)
    return request_view(caller, _own_request(caller, ai_request_id))


def request_views(caller: Caller, rows: Iterable[AiRequest]) -> list[dict[str, Any]]:
    """The questions of one page: sources, names and the rights of the reader are each read once."""
    rows = list(rows)
    found: dict[uuid.UUID, list[AiSourceReference]] = {r.pk: [] for r in rows}
    sources = AiSourceReference.objects.filter(request__in=list(found)).select_related("tool_call")
    for s in sources.order_by("request_id", "source_no"):
        found[s.request_id].append(s)
    names = placeholders.Names(found)
    with request_cache():
        return [_request_view(caller, r, found[r.pk], names) for r in rows]


def request_view(caller: Caller, r: AiRequest) -> dict[str, Any]:
    return request_views(caller, [r])[0]


def _request_view(
    caller: Caller, r: AiRequest, sources: list[AiSourceReference], names: placeholders.Names
) -> dict[str, Any]:
    """A question whose texts do not open any more (key destroyed, older backup) is shown like a deleted one.
    Its sources are hidden too: the rights they need were sealed with the answer."""
    closed, error_code = False, r.error_code
    try:
        question = texts.reveal(r.question_ciphertext, r.pk, "question", r.key_ref)
        sent = texts.reveal(r.outbound_question_ciphertext, r.pk, "outbound_question", r.key_ref)
        references, flags = load_lookup(r)
        answer, rights = load_answer(r)
    except texts.DOES_NOT_OPEN as exc:
        texts.note_closed(exc)
        question, sent, references, flags, answer, rights, closed = None, None, [], [], None, [], True
        if r.state == AiRequestState.QUEUED and isinstance(exc, text_keys.KeyDamaged):
            error_code = STORE_UNUSABLE  # why it waits; not stored, and gone when the file is back (REV-1245)
    withheld = not all(can(caller, right, RecordScope()) for right in rights)
    return {
        "request_id": str(r.pk),
        "conversation_id": str(r.conversation_id),
        "question": placeholders.restore(question, r.pk, caller, names),
        "outbound_question": sent,
        "references": [{"kind": x.kind, "typed": x.typed, "outcome": x.outcome} for x in references],
        "flagged_items": [{"kind": f.kind, "text": f.text} for f in flags],
        "state": r.state,
        # the answer and its sources need the rights of the data they were made of, at every display
        "answer_text": None if withheld else placeholders.restore(answer, r.pk, caller, names),
        "answer_withheld": withheld,
        "sources": [
            {
                "source_no": s.source_no,
                "tool_key": s.tool_call.tool_key,
                "entity_type": s.entity_type,
                "entity_id": str(s.entity_id),
                "revision": s.revision,
                "as_of": s.as_of,
                "stale": s.stale,
            }
            for s in sources
            if not withheld and not closed
        ],
        "refusal_reason": r.refusal_reason,
        "created_at": r.created_at,
        "finished_at": r.finished_at,
        "error_code": error_code,
        "row_version": r.row_version,
    }


def trace(caller: Caller, ai_request_id: uuid.UUID) -> dict[str, Any]:
    """Names of tools, permissions and fields, and counts. No value that was sent."""
    authorize(caller, USE)
    r = _own_request(caller, ai_request_id)
    return {
        "request_id": str(r.pk),
        "provider_key": r.provider_key,
        "model_ref": r.model_ref,
        "policy_version": r.policy_version,
        "refusal_reason": r.refusal_reason,
        "tool_calls": [
            {
                "call_no": t.call_no,
                "tool_key": t.tool_key,
                "outcome": t.outcome,
                "permission_checked": t.permission_checked,
                "record_count": t.record_count,
                "fields_sent": list(t.fields_sent),
                "pseudonym_count": t.pseudonym_count,
                "fields_withheld": t.fields_withheld,
                "started_at": t.started_at,
                "duration_ms": t.duration_ms,
            }
            for t in AiToolCall.objects.filter(request=r).order_by("call_no")
        ],
    }


def audit_query(
    caller: Caller, *, from_time: datetime | None = None, to_time: datetime | None = None
) -> models.QuerySet[AiRequest]:
    """The questions of all users, newest first, without their encrypted texts; the view pages through it."""
    authorize(caller, AUDIT_READ)
    rows = AiRequest.objects.select_related("conversation").order_by("-created_at", "id")
    if from_time is not None:
        rows = rows.filter(created_at__gte=from_time)
    if to_time is not None:
        rows = rows.filter(created_at__lt=to_time)
    return rows.only("id", "state", "refusal_reason", "created_at", "conversation__owner_id")


def audit_rows(caller: Caller, *, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
    return audit_views(list(audit_query(caller)[offset : offset + min(limit, 100)]))


def audit_views(rows: Sequence[AiRequest]) -> list[dict[str, Any]]:
    """Metadata only. An auditor sees no text (DEC-137)."""
    calls = AiToolCall.objects.filter(request__in=rows).values_list("request_id", "outcome")
    total = Counter(pk for pk, _outcome in calls)
    denied = Counter(pk for pk, outcome in calls if outcome == ToolOutcome.DENIED)
    return [
        {
            "request_id": str(r.pk),
            "user_id": str(r.conversation.owner_id),
            "state": r.state,
            "refusal_reason": r.refusal_reason,
            "tool_call_count": total[r.pk],
            "denied_call_count": denied[r.pk],
            "created_at": r.created_at,
        }
        for r in rows
    ]
