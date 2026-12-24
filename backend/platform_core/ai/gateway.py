"""The switch of the assistant (PHASE_11 / 11.3, D15; P11-INV-08). Installed OFF.

* Turning on needs every condition: the decisions N11-9 and N11-6, a provider of the reviewed list, a
  retention period, a cost ceiling and the text key of this month. Address and secret are server
  configuration and never pass here.
* **Only the owner** turns it on and off (employer, 2026-12-23 08:14 UTC): the permission alone is not enough,
  and IT cannot stop it. A refused attempt is audited (:func:`require_switch`).
* The system itself stops it when a provider reports more than a question can cost (``suspend_for_cost``;
  employer, 10:41 UTC: this stays, the owner is told, and only the owner turns it on again). Nothing sends
  the owner a message yet: the stop is an audit row, the event ``platform.ai_gateway.suspended`` and a state
  on the status and health pages.
* The stop needs the owner and a reason: no gate, no MFA, no version. Waiting questions are refused at once, a
  running one before its next call; an answer that arrives later is thrown away.
"""

from __future__ import annotations

import re
import uuid
from decimal import Decimal
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import (
    Caller,
    require_step_up,
)
from platform_core.engine.context import Actor, RequestContext, db_now
from platform_core.engine.uow import NothingToDo, unit_of_work, unit_of_work_or_nothing
from platform_core.ops.models import SubsystemState
from platform_core.rules import gates
from platform_core.rules.p11common import authorize, check_version, clean, db_guard, lock, reason_of, record11
from platform_core.rules.refusals import R11, refuse

from . import budget, policy, text_keys
from .models import AiGateway, AiRequest, AiRequestState, GatewayState
from .owner_only import require_owner
from .provider import Provider, resolve

READ: Final = "ai.gateway.read"
ENABLE: Final = "ai.gateway.enable"
DISABLE: Final = "ai.gateway.disable"
RESOURCE: Final = "platform.ai_gateway"
_AUDITED_AS: Final = {ENABLE: f"{RESOURCE}.enable", DISABLE: f"{RESOURCE}.disable"}
_NUMBERED = re.compile(r"DEC-[0-9]{3}|N11-[0-9]+")


def active_provider() -> Provider | None:
    """The provider that may be called now, or ``None``. Asked again before every call."""
    g = AiGateway.objects.get()
    if g.state != GatewayState.ON or gates.closed("askAiQuestion"):
        return None
    if g.text_retention_days != policy.RETENTION_DAYS:  # turned on with a period that is not approved now
        return None
    return resolve(g.provider_key)


def require_on() -> None:
    if AiGateway.objects.get().state == GatewayState.SUSPENDED:
        refuse(R11.AI_GATEWAY_SUSPENDED, detail="the assistant is stopped")
    if active_provider() is None:
        refuse(R11.AI_GATEWAY_OFF, detail="the assistant is not turned on")


def status(caller: Caller) -> dict[str, Any]:
    authorize(caller, READ)
    return _view(AiGateway.objects.get())


def _view(g: AiGateway) -> dict[str, Any]:
    closed = [*gates.closed("enableAiGateway"), *gates.closed("approveAiToolPermission")]
    refs = [gates.decision_of(ref) or ref for ref in closed]
    return {
        "state": g.state,
        "provider_kind": g.provider_kind,
        "provider_key": g.provider_key,
        "provider_health": str(SubsystemState.UNKNOWN),  # nothing measures it; a test call would cost money
        "blockers": [r for r in dict.fromkeys(refs) if _NUMBERED.fullmatch(r)],
        "budget_state": budget.state(),
        "stopped_by": stopped_by(g),
        "text_retention_days": g.text_retention_days,
        "row_version": g.row_version,
    }


def user_status() -> dict[str, Any]:
    """What every user of the assistant is told: on or off, and why. No provider, budget or person."""
    seen = _view(AiGateway.objects.get())
    return {k: seen[k] for k in ("state", "stopped_by", "blockers")}


def stopped_by(g: AiGateway) -> str | None:
    if g.state != GatewayState.SUSPENDED:
        return None
    return "PERSON" if g.suspended_by_id is not None else "COST_REPORT"


def require_switch(caller: Caller, action: str, *, request_id: uuid.UUID | None = None) -> None:
    """The permission (``ENABLE`` or ``DISABLE``) **and** the owner; a refusal is audited (``owner_only``)."""
    g = AiGateway.objects.get()
    require_owner(
        caller,
        action,
        audited_as=_AUDITED_AS[action],
        resource_type=RESOURCE,
        resource_id=str(g.pk),
        state=g.state,
        version=g.row_version,
        request_id=request_id,
    )


def enable(
    caller: Caller,
    *,
    provider_key: str,
    retention_days: int,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    require_switch(caller, ENABLE, request_id=request_id)
    require_step_up(caller, ENABLE)
    gates.require_operation("enableAiGateway")
    why = reason_of(reason)
    key = clean(provider_key, field="provider_key", max_len=64)
    provider = resolve(key)
    if provider is None:
        refuse(R11.AI_PROVIDER_UNKNOWN, field="provider_key", detail="not in the reviewed list of providers")
    if type(retention_days) is not int or retention_days != policy.RETENTION_DAYS:
        refuse(R11.INVALID, field="text_retention_days", detail=f"{policy.RETENTION_DAYS} days are approved")
    if budget.newest() is None:
        refuse(R11.AI_BUDGET_NOT_SET, detail="the owner sets the cost ceiling first")
    text_keys.current()  # no key, no texts: the store is tried, not only looked at
    with unit_of_work(caller.context(request_id)) as uow:
        g = lock(AiGateway, 1)
        check_version(g, expected_version)
        if g.state == GatewayState.ON:
            refuse(R11.STATE_NOT_ALLOWED, field="state", detail="already on")
        before = g.state
        with db_guard():
            AiGateway.objects.filter(pk=1).update(
                state=GatewayState.ON,
                provider_kind=provider.kind,
                provider_key=provider.key,
                provider_decision_id=gates.decision_of("N11-9"),
                retention_decision_id=gates.decision_of("N11-6"),
                text_retention_days=retention_days,
                enabled_by=caller.user_id,
                enabled_at=Now(),
            )
        g.refresh_from_db()
        _record(uow, g, "enable", "enabled", before, why)
    return _view(g)


def disable(caller: Caller, *, reason: str, request_id: uuid.UUID | None = None) -> dict[str, Any]:
    """Always possible for the owner. Stopping a gateway that is not on changes nothing and is no error; the
    attempt is audited, without an event."""
    require_switch(caller, DISABLE, request_id=request_id)  # no MFA here: a stop only takes access away
    why = reason_of(reason)
    with unit_of_work(caller.context(request_id), require_event=False) as uow:
        g = lock(AiGateway, 1)
        if g.state == GatewayState.ON:
            _suspend(uow, g, caller.user_id, why)
        else:
            uow.audit(
                action="platform.ai_gateway.disable",
                resource_type=RESOURCE,
                resource_id=str(g.pk),
                resource_version=g.row_version,
                after={"state": g.state, "changed": False},
                reason=why,
            )
    return _view(AiGateway.objects.get())


def suspend_for_cost(ai_request_id: uuid.UUID, *, reported: Decimal | None, bound: Decimal) -> None:
    """The system stops the gateway: a provider reported more than a question can cost. The owner looks at it
    and turns it on again. The row has no person, because nobody asked for this stop."""
    with unit_of_work_or_nothing(RequestContext(Actor.system())) as uow:
        g = lock(AiGateway, 1)
        if g.state != GatewayState.ON:
            raise NothingToDo()
        _suspend(
            uow,
            g,
            None,
            "cost report above the reservation",
            ai_request_id=str(ai_request_id),
            reported="IMPOSSIBLE" if reported is None else format(reported, "f"),
            reserved_bound=format(bound, "f"),
        )


def _suspend(uow: Any, g: AiGateway, by: uuid.UUID | None, why: str, **more: Any) -> None:
    AiGateway.objects.filter(pk=1).update(state=GatewayState.SUSPENDED, suspended_by=by, suspended_at=Now())
    stopped = _refuse_waiting(uow)
    g.refresh_from_db()
    _record(uow, g, "disable", "suspended", GatewayState.ON, why, refused_questions=stopped, **more)


def _refuse_waiting(uow: Any) -> int:
    """Every waiting question ends with its own audit row and event (11.6)."""
    from .runner import record_request  # the runner uses this module

    waiting = list(AiRequest.objects.select_for_update().filter(state=AiRequestState.QUEUED).order_by("id"))
    for r in waiting:
        AiRequest.objects.filter(pk=r.pk).update(
            state=AiRequestState.REFUSED, refusal_reason="PROVIDER_DISABLED", finished_at=db_now()
        )
        r.refresh_from_db()
        record_request(uow, r, "finish", "finished", before=AiRequestState.QUEUED)
    return len(waiting)


def _record(uow: Any, g: AiGateway, verb: str, past: str, before: str, why: str, **more: Any) -> None:
    record11(
        uow,
        RESOURCE,
        verb,
        past,
        g,
        {"state": g.state},
        before={"state": str(before)},
        after={"state": g.state, "provider_key": g.provider_key, **more},
        reason=why,
    )
