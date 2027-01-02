"""Runs the queued questions (PHASE_11 / 11.3, D15, D17). Called by ``manage.py run_ai_requests``.

One question::

    QUEUED -> RUNNING   one transaction: gateway on, right still there, the most it can cost reserved
    loop                send -> the model asks for a tool or answers; every tool is decided and recorded here
    RUNNING -> end      one transaction: answer with sources, refusal or failure, and the cost

* **No transaction is open while the provider works.** Before every call, before an answer is read and before
  it is stored it is checked again that the gateway is on, the question was not cancelled, and the person
  still has the right to use the assistant and to read everything the tools returned.
* **Only a confirmed question is sent**: the person has seen its exact text.
* **A cost report above the reservation** cannot be true. The reservation is booked, the rest is not, and the
  gateway stops until the owner has looked at it.
* **The model decides nothing.** An unknown, not approved or not permitted tool ends the question: REFUSED
  ``TOOL_DENIED``, recorded. A wrong argument or a slow tool is answered with an error word.
* **Only this question is sent**: its filtered text and its own tool results; no title, no earlier question.
* **Nothing is sent twice.** A failure, a timeout or a dead runner ends the question for good (P11-INV-19).
  A runner that is slow but alive is not dead (``ops/liveness``).
"""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Final

from django.db.models import QuerySet
from django.db.models.functions import Now

from platform_core.authz.policy import Caller, RecordScope, can
from platform_core.engine.context import Actor, RequestContext, db_now
from platform_core.engine.errors import AleekhanError
from platform_core.engine.uow import NothingToDo, UnitOfWork, unit_of_work_or_nothing
from platform_core.models import AuditOutcome
from platform_core.ops import liveness
from platform_core.rules.p11common import db_guard, lock
from platform_core.rules.refusals import R11, reasons_of

from . import budget, gateway, placeholders, text_keys, texts, tools
from .models import (
    AiBudget,
    AiGateway,
    AiRefusalReason,
    AiRequest,
    AiRequestState,
    AiSourceReference,
    AiToolCall,
    ToolOutcome,
)
from .outbound import (
    BREAK,
    PLACEHOLDER_RE,
    VALUE_TOKEN,
    Flag,
    NameBook,
    Reference,
    Screened,
    answer_problem,
    canonical,
    has_confidential_topic,
    load_names,
    mentions_name,
    replace_system_ids,
)
from .policy import INSTRUCTIONS, LIMITS, TOOLS, USE
from .provider import (
    Exchange,
    FinalAnswer,
    OutboundMessage,
    Provider,
    ProviderError,
    ProviderTimeout,
    ToolOffer,
    ToolRequest,
    Usage,
)

logger = logging.getLogger(__name__)
RESOURCE: Final = "platform.ai_request"
COST_ABOVE_BOUND: Final = budget.COST_ABOVE_BOUND
KEY_MISSING: Final = "AI_TEXT_KEY_MISSING"
STORE_UNUSABLE: Final = "AI_KEY_STORE_UNUSABLE"
QUEUE_TIMEOUT: Final = "QUEUE_TIMEOUT"
Q_ = AiRequestState
Reason = AiRefusalReason
_TOOL_NAME = re.compile(r"[a-z][a-z0-9_]{0,40}")


class _End(Exception):
    """The question ends here: refused with a reason, or failed with a code."""

    def __init__(self, *, refusal: Reason | None = None, error_code: str | None = None) -> None:
        super().__init__(str(refusal or error_code))
        self.refusal = refusal
        self.error_code = error_code


class _Gone(Exception):
    """Somebody else closed the question (cancelled, or swept): only its cost is still booked."""


@dataclass
class _Run:
    request: AiRequest
    caller: Caller
    provider: Provider
    tariff: AiBudget
    names: NameBook
    question: str
    known: tools.KnownRecords
    issuer: placeholders.Issuer
    deadline: float
    cost: budget.Cost = field(default_factory=budget.Cost)
    exchanges: list[Exchange] = field(default_factory=list)
    calls: list[AiToolCall] = field(default_factory=list)
    unknown_tools: list[str] = field(default_factory=list)
    sources: dict[int, tuple[AiToolCall, tools.Source]] = field(default_factory=dict)
    values: list[str] = field(default_factory=list)
    provider_calls: int = 0
    rights: set[str] = field(default_factory=set)  # permissions of all results used so far
    tools_used: set[str] = field(default_factory=set)


# --------------------------------------------------------------------------------------------------- pass
def run_queued(*, on_step: Callable[[], None] = lambda: None) -> dict[str, int]:
    """One pass: close what is dead or waited too long, then run up to a batch of questions, oldest first."""
    swept, stuck = sweep_rows()
    stats = {"swept": swept, "picked": 0, "answered": 0, "refused": 0, "failed": stuck}
    waiting = AiRequest.objects.filter(state=Q_.QUEUED, confirmed_at__isnull=False)
    ids = waiting.order_by("created_at", "id").values_list("pk", flat=True)
    for pk in list(ids[: LIMITS.batch]):
        on_step()
        try:
            done = run_question(pk, on_step=on_step)
        except Exception:  # it could not even start; the next one still runs. Type and frames only
            logger.warning("assistant question not run", exc_info=True, extra={"ai_request_id": str(pk)})
            stats["failed"] += 1
            continue
        if done is None:
            continue
        stats["picked"] += 1
        key = {Q_.ANSWERED: "answered", Q_.REFUSED: "refused", Q_.FAILED: "failed"}.get(Q_(done.state))
        if key is not None:
            stats[key] += 1
    return stats


def run_question(request_id: uuid.UUID, *, on_step: Callable[[], None] = lambda: None) -> AiRequest | None:
    """``None`` when another runner has it or it was cancelled."""
    with liveness.owning(liveness.AI_REQUEST, request_id) as mine:
        return _run_owned(request_id, on_step) if mine else None


def _run_owned(request_id: uuid.UUID, on_step: Callable[[], None]) -> AiRequest | None:
    def step() -> None:
        on_step()
        liveness.keep(liveness.AI_REQUEST, request_id)  # again, if the session was lost (REV-1193)

    run = _start(request_id)
    if run is None:
        return AiRequest.objects.filter(pk=request_id, state__in=(Q_.REFUSED, Q_.FAILED)).first()
    try:
        answer, cited = _converse(run, step)
        _finish(run, answer=answer, cited=cited)
    except _Gone:
        _settle_late(run)
    except _End as end:
        _finish(run, refusal=end.refusal, error_code=end.error_code)
    except Exception:  # type and frames only; no question, answer or provider text is logged
        logger.warning("assistant question failed", exc_info=True, extra={"ai_request_id": str(request_id)})
        _finish(run, error_code="INTERNAL_ERROR")
    return AiRequest.objects.get(pk=request_id)


# -------------------------------------------------------------------------------------------------- start
def _start(request_id: uuid.UUID) -> _Run | None:
    owner = AiRequest.objects.filter(pk=request_id).values_list("conversation__owner_id", flat=True).first()
    if owner is None:
        return None
    caller = Caller(user_id=owner)
    ctx = caller.context()
    mine = False
    try:
        with unit_of_work_or_nothing(ctx) as uow:
            r = lock(AiRequest, request_id)
            if r.state != Q_.QUEUED or r.confirmed_at is None:
                raise NothingToDo()
            if db_now() - r.confirmed_at > LIMITS.queue_timeout:  # REV-1290: others of this pass ran first
                raise _End(error_code=QUEUE_TIMEOUT)
            provider = gateway.active_provider()
            if provider is None:
                raise _End(refusal=Reason.PROVIDER_DISABLED)
            if not can(caller, USE, RecordScope()):
                raise _End(refusal=Reason.TOOL_DENIED)
            try:  # before anything is reserved; a store that cannot be used leaves the question waiting
                question = (
                    texts.reveal(r.outbound_question_ciphertext, r.pk, "outbound_question", r.key_ref) or ""
                )
                known = tools.KnownRecords.of(load_lookup(r)[0])
            except text_keys.KeyMissing:
                raise _End(error_code=KEY_MISSING) from None
            try:
                usage, amount, tariff = budget.reserve(provider.key)
            except AleekhanError as exc:
                reasons = reasons_of(exc)
                if R11.AI_BUDGET_REACHED in reasons or R11.AI_BUDGET_NOT_SET in reasons:
                    raise _End(refusal=Reason.BUDGET_REACHED) from None
                raise _End(refusal=Reason.PROVIDER_DISABLED) from None
            with db_guard():
                AiRequest.objects.filter(pk=r.pk).update(
                    state=Q_.RUNNING,
                    started_at=Now(),
                    provider_key=provider.key,
                    model_ref=provider.model_ref,
                    usage=usage,
                    reserved_amount=amount,
                )
            r.refresh_from_db()
            record_request(uow, r, "start", "started", before=Q_.QUEUED)
            mine = True
    except _End as end:
        _close(ctx, request_id, (Q_.QUEUED,), refusal=end.refusal, error_code=end.error_code)
        return None
    if not mine:  # cancelled, or taken by another runner
        return None
    return _Run(
        request=r,
        caller=caller,
        provider=provider,
        tariff=tariff,
        names=load_names(),
        question=question,
        known=known,
        issuer=placeholders.Issuer(placeholders.of_request(r.pk)),
        deadline=time.monotonic() + LIMITS.question_timeout_s,
    )


def load_lookup(r: AiRequest) -> tuple[list[Reference], list[Flag]]:
    """The codes of the question, and what its user was asked to look at."""
    raw = json.loads(texts.reveal(r.references_ciphertext, r.pk, "references", r.key_ref) or "{}")
    return (
        [Reference(k, typed, uuid.UUID(pk) if pk else None) for k, typed, pk in raw.get("codes", [])],
        [Flag(kind, text) for kind, text in raw.get("flags", [])],
    )


def dump_lookup(screened: Screened) -> str:
    codes = [[r.kind, r.typed, str(r.record_id) if r.record_id else None] for r in screened.references]
    flags = [[f.kind, f.text] for f in screened.flags]
    return json.dumps({"codes": codes, "flags": flags}, ensure_ascii=False)


def load_answer(r: AiRequest) -> tuple[str | None, list[str]]:
    """The answer and the permissions of the data it was made of. They are sealed together."""
    raw = texts.reveal(r.answer_ciphertext, r.pk, "answer", r.key_ref)
    if raw is None:
        return None, []
    stored = json.loads(raw)
    return stored["text"], stored["rights"]


# --------------------------------------------------------------------------------------------- conversation
def _converse(run: _Run, on_step: Callable[[], None]) -> tuple[str, list[int]]:
    if _forbidden_question(run):  # a customer added since the question was typed is found here
        raise _End(refusal=Reason.OUTPUT_BLOCKED)
    run.values.extend(v.rstrip(".:/+-") for v in VALUE_TOKEN.findall(run.question))
    offers = tuple(ToolOffer(t.key, t.description, dict(t.arguments)) for t in tools.usable(run.caller))
    for _ in range(LIMITS.max_provider_calls):
        on_step()
        _still_allowed(run)
        content = _send(run, offers)
        _still_allowed(run)
        if isinstance(content, FinalAnswer):
            return _checked_answer(run, content)
        _use_tool(run, content)
    raise _End(error_code="TOO_MANY_STEPS")


def _forbidden_question(run: _Run) -> bool:
    """The text is judged once more, without what the system put in it: placeholders and ids of codes."""
    text = PLACEHOLDER_RE.sub(" ; ", run.question)
    if has_confidential_topic(replace_system_ids(text, _system_ids(run), BREAK)):
        return True
    return mentions_name(text, run.names)


def _system_ids(run: _Run) -> frozenset[uuid.UUID]:
    """Records that the codes of the question or the tools of this question named."""
    return frozenset(run.known.ids.values()) | {s.entity_id for _call, s in run.sources.values()}


def _still_allowed(run: _Run) -> None:
    if AiRequest.objects.filter(pk=run.request.pk).values_list("state", flat=True).get() != Q_.RUNNING:
        raise _Gone
    provider = gateway.active_provider()
    if provider is None or provider.key != run.provider.key:
        raise _End(refusal=Reason.PROVIDER_DISABLED)
    if not _rights_left(run):
        raise _End(refusal=Reason.TOOL_DENIED)


def _rights_left(run: _Run) -> bool:
    """Everything that was read for this question may still be read by this person, through these tools."""
    return all(can(run.caller, right, RecordScope()) for right in (USE, *sorted(run.rights))) and all(
        tools.closed_for(run.caller, TOOLS[key]) is None for key in run.tools_used
    )


def _send(run: _Run, offers: tuple[ToolOffer, ...]) -> ToolRequest | FinalAnswer:
    message = OutboundMessage(
        INSTRUCTIONS, run.question, offers, tuple(run.exchanges), LIMITS.max_output_tokens
    )
    size = len(message.serialised().encode())
    if size > LIMITS.max_message_bytes:
        raise _End(error_code="MESSAGE_TOO_LARGE")
    left = run.deadline - time.monotonic()
    if left <= 0:
        raise _End(error_code=ProviderTimeout.code)
    limit = min(left, LIMITS.provider_timeout_s)
    most = budget.upper_bound_of_call(run.tariff, size)
    began = time.monotonic()
    run.provider_calls += 1
    try:
        reply = run.provider.complete(message, timeout_s=limit)
    except ProviderError as exc:
        if exc.sent:
            run.cost += most
        raise _End(error_code=exc.code) from None
    except Exception:
        run.cost += most
        raise
    bound = run.request.reserved_amount or budget.Cost().amount
    if _impossible(reply.usage):  # its figures are not booked, the reservation is
        run.cost += budget.Cost(bound, unreported=1)
        gateway.suspend_for_cost(run.request.pk, reported=None, bound=bound)
        raise _End(error_code=COST_ABOVE_BOUND)
    run.cost += _cost(run.tariff, reply.usage, most)
    if run.cost.amount > bound:
        gateway.suspend_for_cost(run.request.pk, reported=run.cost.amount, bound=bound)
        raise _End(error_code=COST_ABOVE_BOUND)
    if time.monotonic() - began > limit:
        raise _End(error_code=ProviderTimeout.code)
    if not isinstance(reply.content, ToolRequest | FinalAnswer):
        raise _End(error_code=ProviderError.code)
    return reply.content


def _impossible(usage: Usage | None) -> bool:
    """A number of tokens that no answer can have: negative, or beyond every message."""
    if usage is None:
        return False
    counts: tuple[Any, ...] = (usage.input_tokens, usage.output_tokens)
    return any(isinstance(n, int | float) and not 0 <= n < 10**12 for n in counts)


def _cost(tariff: AiBudget, usage: Usage | None, most: budget.Cost) -> budget.Cost:
    """A report that is missing or no count is charged at the upper bound."""
    if usage is None:
        return most
    counts = (usage.input_tokens, usage.output_tokens)
    if any(type(n) is not int for n in counts):
        return most
    return budget.Cost(budget.price_of(tariff, *counts), *counts)


def _use_tool(run: _Run, wanted: ToolRequest) -> None:
    tool = TOOLS.get(wanted.tool_key) if isinstance(wanted.tool_key, str) else None
    if tool is None or tool.permission is None:
        named = isinstance(wanted.tool_key, str) and _TOOL_NAME.fullmatch(wanted.tool_key)
        run.unknown_tools.append(wanted.tool_key if named else "UNREADABLE")
        raise _End(refusal=Reason.TOOL_DENIED)
    arguments = wanted.arguments if isinstance(wanted.arguments, dict) else {"": None}
    result = tools.call_tool(
        run.caller,
        tool,
        arguments,
        known=run.known,
        names=run.names,
        pseudonym=run.issuer,
        first_source_no=len(run.sources) + 1,
    )
    call = _record_call(run, tool.key, result)
    if result.outcome == ToolOutcome.DENIED:
        raise _End(refusal=Reason.TOOL_DENIED)
    for source in result.sources:
        run.sources[len(run.sources) + 1] = (call, source)
    run.values.extend(result.values)
    if result.outcome == ToolOutcome.RETURNED:
        run.rights.update(result.rights)
        run.tools_used.add(tool.key)
    body = {"data": result.data} if result.outcome == ToolOutcome.RETURNED else {"error": result.outcome}
    sent_back = {k: v for k, v in arguments.items() if isinstance(v, str) and k in tool.arguments}
    if result.outcome == ToolOutcome.INVALID_ARGUMENTS:
        sent_back = {}
    run.exchanges.append(Exchange(tool.key, sent_back, json.dumps(body, ensure_ascii=False)))


def _record_call(run: _Run, key: str, result: tools.ToolResult) -> AiToolCall:
    """Trace row and new placeholders are stored before their content is sent."""
    with unit_of_work_or_nothing(run.caller.context(), require_event=False) as uow:
        if lock(AiRequest, run.request.pk).state != Q_.RUNNING:
            raise _Gone
        placeholders.store(run.request.pk, run.issuer.take_new())
        call = AiToolCall.objects.create(
            request=run.request,
            call_no=len(run.calls) + 1,
            tool_key=key,
            outcome=result.outcome,
            permission_checked=result.permission,
            record_count=result.record_count,
            fields_sent=result.fields_sent,
            pseudonym_count=result.pseudonym_count,
            fields_withheld=result.fields_withheld,
            started_at=result.started_at,
            duration_ms=result.duration_ms,
        )
        uow.audit(
            action="platform.ai_request.tool_call",
            resource_type=RESOURCE,
            resource_id=str(run.request.pk),
            outcome=AuditOutcome.DENIED if result.outcome == ToolOutcome.DENIED else AuditOutcome.SUCCESS,
            after={
                "tool_key": key,
                "outcome": str(result.outcome),
                "permission": result.permission,
                "record_count": result.record_count,
            },
        )
    run.calls.append(call)
    return call


def _checked_answer(run: _Run, answer: FinalAnswer) -> tuple[str, list[int]]:
    if not isinstance(answer.text, str) or not answer.text.strip():
        raise _End(error_code=ProviderError.code)
    text = "\n".join(canonical(line) for line in answer.text.splitlines()).strip()
    if (
        not text
        or len(text) > LIMITS.max_answer_chars
        or answer_problem(text, run.values, run.names, sources=len(run.sources), system_ids=_system_ids(run))
    ):
        raise _End(refusal=Reason.OUTPUT_BLOCKED)
    cited = list(dict.fromkeys(answer.sources))[:50] if isinstance(answer.sources, tuple | list) else []
    if not cited or any(type(n) is not int or n not in run.sources for n in cited):
        raise _End(refusal=Reason.NO_SOURCE)
    return text, sorted(cited)


# ---------------------------------------------------------------------------------------------------- end
def _finish(
    run: _Run,
    *,
    answer: str | None = None,
    cited: list[int] | None = None,
    refusal: Reason | None = None,
    error_code: str | None = None,
) -> None:
    """State, answer, sources and cost in one transaction."""
    with unit_of_work_or_nothing(run.caller.context()) as uow:
        g = lock(AiGateway, 1) if answer is not None else None
        r = lock(AiRequest, run.request.pk)
        if r.state != Q_.RUNNING:
            _book_late(uow, r, run.cost)
            return
        if g is not None and (g.state != "ON" or gateway.active_provider() is None):
            answer, refusal = None, Reason.PROVIDER_DISABLED  # stopped while the answer was on its way
        elif answer is not None and not _rights_left(run):
            answer, refusal = None, Reason.TOOL_DENIED
        blob = b""
        if answer is not None:
            stored = json.dumps({"text": answer, "rights": sorted(run.rights)}, ensure_ascii=False)
            try:
                _ref, blob = texts.seal(stored, r.pk, "answer", r.key_ref)
            except text_keys.KeyMissing:  # never under another key, never readable
                answer, error_code = None, KEY_MISSING
            except text_keys.KeyStoreUnusable:
                answer, error_code = None, STORE_UNUSABLE
        values: dict[str, Any] = {"state": Q_.FAILED, "error_code": error_code}
        if answer is not None:
            for no in cited or []:
                call, s = run.sources[no]
                AiSourceReference.objects.create(
                    request=r,
                    source_no=no,
                    tool_call=call,
                    entity_type=s.entity_type,
                    entity_id=s.entity_id,
                    revision=s.revision,
                    as_of=s.as_of,
                    stale=s.stale,
                )
            values = {"state": Q_.ANSWERED, "answer_ciphertext": blob}
        elif refusal is not None:
            values = {"state": Q_.REFUSED, "refusal_reason": refusal}
        with db_guard():
            AiRequest.objects.filter(pk=r.pk).update(finished_at=Now(), **values)
        r.refresh_from_db()
        budget.settle(r, run.cost)
        record_request(
            uow,
            r,
            "finish",
            "finished",
            before=Q_.RUNNING,
            tool_calls=[f"{c.tool_key}:{c.outcome}" for c in run.calls],
            unknown_tools=run.unknown_tools,
            provider_calls=run.provider_calls,
            source_count=len(cited or []) if answer is not None else 0,
        )


def _settle_late(run: _Run) -> None:
    with unit_of_work_or_nothing(run.caller.context()) as uow:
        _book_late(uow, lock(AiRequest, run.request.pk), run.cost)


def _book_late(uow: UnitOfWork, r: AiRequest, cost: budget.Cost) -> None:
    """The cost of a question that ended while its runner was still working. Booked once."""
    if r.charged_amount is not None:
        raise NothingToDo()
    budget.settle(r, cost)
    r.refresh_from_db()
    record_request(uow, r, "settle", "settled", before=r.state)


def _close(
    ctx: RequestContext,
    request_id: uuid.UUID,
    states: tuple[str, ...],
    *,
    refusal: Reason | None = None,
    error_code: str | None = None,
) -> bool:
    """End a question that no runner holds. A started one costs its upper bound."""
    with unit_of_work_or_nothing(ctx) as uow:
        r = lock(AiRequest, request_id)
        if r.state not in states:
            raise NothingToDo()
        before = r.state
        state = Q_.REFUSED if refusal is not None else Q_.FAILED
        AiRequest.objects.filter(pk=r.pk).update(
            state=state, refusal_reason=refusal, error_code=error_code, finished_at=Now()
        )
        r.refresh_from_db()
        budget.settle(r, budget.Cost(r.reserved_amount or budget.Cost().amount, unreported=1))
        record_request(uow, r, "finish", "finished", before=before)
        return True
    return False


def record_request(
    uow: UnitOfWork, r: AiRequest, verb: str, past: str, *, before: str | None, **more: Any
) -> None:
    """One audit row and one event. Ids, states, reasons and counts; never a text."""
    denied = r.state == Q_.REFUSED
    uow.audit(
        action=f"{RESOURCE}.{verb}",
        resource_type=RESOURCE,
        resource_id=str(r.pk),
        resource_version=r.row_version,
        outcome=AuditOutcome.DENIED if denied else AuditOutcome.SUCCESS,
        before=None if before is None else {"state": str(before)},
        after={
            "state": r.state,
            "refusal_reason": r.refusal_reason,
            "error_code": r.error_code,
            "policy_version": r.policy_version,
            **more,
        },
    )
    uow.emit(
        event_type=f"{RESOURCE}.{past}",
        aggregate_type=RESOURCE,
        aggregate_id=str(r.pk),
        aggregate_version=r.row_version,
        payload={
            "id": str(r.pk),
            "conversation_id": str(r.conversation_id),
            "state": r.state,
            "refusal_reason": r.refusal_reason,
        },
    )


# -------------------------------------------------------------------------------------------------- sweep
def sweep(*, lease: timedelta = LIMITS.lease, queue_timeout: timedelta = LIMITS.queue_timeout) -> int:
    return sweep_rows(lease=lease, queue_timeout=queue_timeout)[0]


def sweep_rows(
    *, lease: timedelta = LIMITS.lease, queue_timeout: timedelta = LIMITS.queue_timeout
) -> tuple[int, int]:
    """Close questions whose runner died or that waited too long, and book the cost a dead runner left
    open: ``(done, failed)``. A runner that is alive ends and books its question itself, however long it
    takes. A question that cannot be closed does not stop the others (REV-1192)."""
    ctx = RequestContext(Actor.system())
    now: datetime = db_now()

    def book(pk: uuid.UUID) -> int:
        with unit_of_work_or_nothing(ctx) as uow:
            r = lock(AiRequest, pk)
            _book_late(uow, r, budget.Cost(r.reserved_amount or budget.Cost().amount, unreported=1))
            return 1
        return 0

    def end(state: AiRequestState, code: str) -> Callable[[uuid.UUID], int]:
        return lambda pk: int(_close(ctx, pk, (state,), error_code=code))

    dead = _dead(AiRequest.objects.filter(state=Q_.RUNNING, started_at__lt=now - lease))
    first = liveness.each(liveness.AI_REQUEST, dead, end(Q_.RUNNING, "RUN_STALE"))
    waiting = AiRequest.objects.filter(state=Q_.QUEUED, confirmed_at__lt=now - queue_timeout)
    late = list(waiting.values_list("pk", flat=True))
    second = liveness.each(liveness.AI_REQUEST, late, end(Q_.QUEUED, QUEUE_TIMEOUT))
    left = AiRequest.objects.filter(
        usage__isnull=False, charged_amount__isnull=True, finished_at__lt=now - lease
    )
    third = liveness.each(liveness.AI_REQUEST, _dead(left), book)
    return first[0] + second[0] + third[0], first[1] + second[1] + third[1]


def _dead(rows: QuerySet[AiRequest]) -> list[uuid.UUID]:
    ids = list(rows.values_list("pk", flat=True))
    alive = liveness.owned(liveness.AI_REQUEST, ids)
    return [pk for pk in ids if pk not in alive]
