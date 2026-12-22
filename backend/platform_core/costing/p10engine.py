"""What the HR and metrics engines share on top of ``p10common`` (PHASE_10 / 10.3 part 2): refusals with a
reason of their own and the idempotent form of their writes."""

from __future__ import annotations

import inspect
import uuid
from collections.abc import Callable, Mapping
from typing import Any, Final, NoReturn

from platform_core.authz.policy import Caller
from platform_core.engine.errors import (
    AleekhanError,
    ErrorCode,
    FieldError,
    RuleNotApproved,
    SelfApprovalForbidden,
    StateTransitionNotAllowed,
    ValidationFailed,
)
from platform_core.engine.idempotency import IdempotentResult, StoredResponse, run_idempotent
from platform_core.engine.uow import UnitOfWork

# P10-D* have no DEC number yet, but the error contract demands one: a placeholder that is no decision. The
# ``detail`` names the open question. Replace it when the numbers are assigned.
UNNUMBERED: Final = "DEC-000"

type Command = tuple[Callable[..., Any], Callable[[Any], dict[str, Any]]]


def refuse_as(code: ErrorCode, reason: str, *, field: str = "", detail: str = "") -> NoReturn:
    """``detail`` never holds a value, a name or a person."""
    errors = (FieldError(field, reason),)
    exc: AleekhanError
    if code == ErrorCode.RULE_NOT_APPROVED:
        exc = RuleNotApproved(UNNUMBERED, detail)
        exc.errors = errors
    elif code == ErrorCode.VALIDATION_FAILED:
        exc = ValidationFailed(detail, errors=errors)
    elif code == ErrorCode.STATE_TRANSITION_NOT_ALLOWED:
        exc = StateTransitionNotAllowed(detail, errors=errors)
    else:
        exc = SelfApprovalForbidden(detail, errors=errors)
    raise exc


def run_command(
    commands: Mapping[str, Command],
    prefix: str,
    caller: Caller,
    *,
    key: uuid.UUID | None,
    operation: str,
    body: Mapping[str, Any],
    target: uuid.UUID | None,
    expected_version: int | None,
    request_id: uuid.UUID | None,
    require_event: bool = True,
    seal: Callable[[Mapping[str, Any]], Any] = dict,
) -> IdempotentResult:
    """As ``costing.commands.run``, with two differences: the result keeps the HTTP status, because a replayed
    refusal comes back as a stored problem and not as an exception; ``seal`` turns the body into what may be
    hashed into the idempotency record."""
    service, view = commands[operation]
    versioned = "expected_version" in inspect.signature(service).parameters
    extra: dict[str, Any] = {"expected_version": expected_version} if versioned else {}
    path = () if target is None else (target,)

    def handler(_uow: UnitOfWork) -> StoredResponse:
        return StoredResponse(200, view(service(caller, *path, request_id=request_id, **extra, **body)))

    return run_idempotent(
        caller.context(request_id),
        key=key,
        method="POST",
        endpoint=f"command:{prefix}.{operation}",
        body={"target": str(target) if target else None, "version": expected_version, "body": seal(body)},
        handler=handler,
        require_event=require_event,
    )
