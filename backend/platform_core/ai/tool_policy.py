"""Which role may use which tool of the assistant (PHASE_11 / 11.3, D17; P11-INV-05, -06).

A tool permission only narrows: the person still needs the own permission of the source record. It is proposed
by one person and approved by another, starts empty, and a revocation counts from the next tool call. Payroll
and personal data (S3) cannot be granted, and the four tools of N11-10 cannot even be proposed."""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db import models
from django.db.models.functions import Now

from platform_core.authz.policy import Caller, require_step_up
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import unit_of_work
from platform_core.identity.models import Role
from platform_core.rules import gates
from platform_core.rules.p11common import authorize, check_version, db_guard, lock, reason_of, record11
from platform_core.rules.refusals import R11, refuse

from . import tools
from .models import AiToolPermission, ToolPermissionStatus
from .owner_only import require_owner
from .policy import NOT_APPROVED, TOOLS, USE, Tool, withheld_reason

READ: Final = "ai.tool_policy.read"
PROPOSE: Final = "ai.tool_policy.propose"
APPROVE: Final = "ai.tool_policy.approve"
REVOKE: Final = "ai.tool_policy.revoke"
RESOURCE: Final = "platform.ai_tool_permission"
T = ToolPermissionStatus


def _tool_view(tool: Tool, reason: str | None) -> dict[str, Any]:
    return {
        "tool_key": tool.key,
        "label_fa": tool.label_fa,
        "effect": "READ",
        "available": reason is None,
        "unavailable_reason": reason,
    }


def my_tools(caller: Caller) -> list[dict[str, Any]]:
    authorize(caller, USE)
    closed = tools.closed_for_all(caller)
    return [_tool_view(t, closed[t.key]) for t in TOOLS.values()]


def catalogue(caller: Caller) -> list[dict[str, Any]]:
    authorize(caller, READ)
    return [_tool_view(t, withheld_reason(t.key)) for t in TOOLS.values()]


def permission_rows(caller: Caller) -> models.QuerySet[AiToolPermission]:
    """Newest first; the view pages through it."""
    authorize(caller, READ)
    return AiToolPermission.objects.select_related("role").order_by("-proposed_at", "id")


def permissions(caller: Caller, *, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
    rows = permission_rows(caller)
    return [view(p) for p in rows[offset : offset + min(limit, 100)]]


def permission(caller: Caller, permission_id: uuid.UUID) -> dict[str, Any]:
    authorize(caller, READ)
    p = AiToolPermission.objects.select_related("role").filter(pk=permission_id).first()
    if p is None:
        raise NotFound()
    return view(p)


def view(p: AiToolPermission) -> dict[str, Any]:
    return {
        "tool_permission_id": str(p.pk),
        "tool_key": p.tool_key,
        "role_code": p.role.code,
        "max_security_class": p.max_security_class,
        "status": p.status,
        "proposed_by": str(p.proposed_by_id),
        "decided_by": str(p.decided_by_id) if p.decided_by_id else None,
        "reason": p.reason,
        "row_version": p.row_version,
    }


def propose(
    caller: Caller,
    *,
    tool_key: str,
    role_code: str,
    max_security_class: str,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> AiToolPermission:
    authorize(caller, PROPOSE)
    if tool_key not in TOOLS:
        refuse(R11.INVALID, field="tool_key")
    if tool_key in NOT_APPROVED:
        refuse(
            R11.AI_DATA_NOT_APPROVED,
            field="tool_key",
            detail="this data was not approved",
            decision_id=gates.decision_of("N11-10") or "",
        )
    if max_security_class not in ("S0", "S1", "S2"):
        refuse(R11.INVALID, field="max_security_class", detail="S0, S1 or S2")
    role = Role.objects.filter(code=role_code).first() if isinstance(role_code, str) else None
    if role is None:
        refuse(R11.INVALID, field="role_code")
    why = reason_of(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        if AiToolPermission.objects.filter(tool_key=tool_key, role=role, status=T.ACTIVE).exists():
            refuse(R11.ALREADY_EXISTS, field="tool_key", detail="this role has the tool")
        with db_guard():
            p = AiToolPermission.objects.create(
                tool_key=tool_key,
                role=role,
                max_security_class=max_security_class,
                reason=why,
                proposed_by_id=caller.user_id,
            )
        p.refresh_from_db()
        _record(uow, p, "propose", "proposed", why)
    return p


def approve(
    caller: Caller,
    permission_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> AiToolPermission:
    authorize(caller, APPROVE)
    gates.require_operation("approveAiToolPermission")
    return _move(caller, permission_id, expected_version, reason, request_id, T.PROPOSED, T.ACTIVE)


def reject(
    caller: Caller,
    permission_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> AiToolPermission:
    authorize(caller, APPROVE)
    return _move(caller, permission_id, expected_version, reason, request_id, T.PROPOSED, T.REJECTED)


def require_revoker(caller: Caller, permission_id: uuid.UUID, *, request_id: uuid.UUID | None = None) -> None:
    """The permission **and** the owner; a refusal is audited like the one of the switch."""
    p = AiToolPermission.objects.filter(pk=permission_id).first()
    require_owner(
        caller,
        REVOKE,
        audited_as=f"{RESOURCE}.revoke",
        resource_type=RESOURCE,
        resource_id=str(permission_id),
        state=p.status if p else None,
        version=p.row_version if p else None,
        request_id=request_id,
    )


def revoke(
    caller: Caller,
    permission_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> AiToolPermission:
    """No gate and nobody else needed: it only takes access away. The owner alone (employer, 2026-12-23):
    revoking every tool would have the effect of stopping the assistant."""
    require_revoker(caller, permission_id, request_id=request_id)
    require_step_up(caller, REVOKE)
    return _move(caller, permission_id, expected_version, reason, request_id, T.ACTIVE, T.REVOKED)


_WORDS: Final = {
    T.ACTIVE: ("approve", "approved"),
    T.REJECTED: ("reject", "rejected"),
    T.REVOKED: ("revoke", "revoked"),
}


def _move(
    caller: Caller,
    permission_id: uuid.UUID,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None,
    before: ToolPermissionStatus,
    after: ToolPermissionStatus,
) -> AiToolPermission:
    why = reason_of(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        p = lock(AiToolPermission, permission_id)
        check_version(p, expected_version)
        if p.status != before:
            refuse(R11.STATE_NOT_ALLOWED, field="status", detail=f"not possible in {p.status}")
        values: dict[str, Any] = {"status": after}
        if after == T.REVOKED:
            values |= {"revoked_by": caller.user_id, "revoked_at": Now()}
        else:
            if p.proposed_by_id == caller.user_id:
                refuse(R11.APPROVER_IS_AUTHOR, detail="another person decides")
            values |= {"decided_by": caller.user_id, "decided_at": Now()}
        with db_guard():
            AiToolPermission.objects.filter(pk=p.pk).update(**values)
        p.refresh_from_db()
        verb, past = _WORDS[after]
        _record(uow, p, verb, past, why, before=str(before))
    return p


def _record(uow: Any, p: AiToolPermission, verb: str, past: str, why: str, before: str | None = None) -> None:
    payload = {"id": str(p.pk), "tool_key": p.tool_key, "role_code": p.role.code, "status": p.status}
    record11(
        uow,
        RESOURCE,
        verb,
        past,
        p,
        payload,
        before={"status": before} if before else None,
        after={**payload, "max_security_class": p.max_security_class},
        reason=why,
    )
