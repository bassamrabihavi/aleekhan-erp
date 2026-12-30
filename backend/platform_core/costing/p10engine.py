"""What the costing, HR and metrics engines share on top of ``p10common`` (PHASE_10 / 10.3): refusals with a
reason of their own and the idempotent form of their writes."""

from __future__ import annotations

import inspect
import re
import uuid
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import Any, Final, NoReturn

from platform_core.authz.policy import Caller
from platform_core.engine.errors import (
    AleekhanError,
    ClientError,
    ErrorCode,
    FieldError,
    RuleNotApproved,
    SelfApprovalForbidden,
    StateTransitionNotAllowed,
    ValidationFailed,
)
from platform_core.engine.idempotency import (
    IdempotentResult,
    StoredResponse,
    canonical_request,
    request_hash,
    run_idempotent,
)
from platform_core.engine.uow import UnitOfWork, unit_of_work
from platform_core.engineering.common import authorize
from platform_core.models import IdempotencyRecord

# P10-D* have no DEC number yet, but the error contract demands one: a placeholder that is no decision. The
# ``detail`` names the open question. Replace it when the numbers are assigned.
UNNUMBERED: Final = "DEC-000"

# the use case, the view of its result and the permission of the operation
type Command = tuple[Callable[..., Any], Callable[[Any], dict[str, Any]], str]


def refuse_as(
    code: ErrorCode, reason: str, *, field: str = "", detail: str = "", transient: bool = False
) -> NoReturn:
    """``detail`` never holds a value, a name or a person. ``transient`` = the same request may succeed a
    moment later, so its idempotency record does not keep the refusal."""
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
    exc.transient = transient
    raise exc


type Record = Callable[[UnitOfWork], object]
type Refused = Callable[[ClientError], Record | None]


@contextmanager
def refusals_recorded(
    caller: Caller, request_id: uuid.UUID | None, row_of: Callable[[AleekhanError], Record | None]
) -> Iterator[Refused]:
    """One audit row per refusal for which ``row_of`` gives one. A refusal that is stored for its idempotency
    key takes the row along in the same transaction: pass the yielded function on as ``refused`` (REV-1462).
    Every other one gets a transaction of its own here."""
    written: list[BaseException] = []

    def with_the_answer(exc: ClientError) -> Record | None:
        record = row_of(exc)
        if record is not None:
            written.append(exc)
        return record

    try:
        yield with_the_answer
    except AleekhanError as exc:
        record = None if any(exc is done for done in written) else row_of(exc)
        if record is not None:
            with unit_of_work(caller.context(request_id), require_event=False) as uow:
                record(uow)
        raise


_RESERVED: Final = frozenset({"request_id", "expected_version"})  # of the request, never of its body


def _check_keys(service: Callable[..., Any], body: Mapping[str, Any]) -> None:
    """The body holds the keyword arguments of the service and nothing else. A name is repeated in the refusal
    only when it looks like a field: an unknown key is typed text and could hold a value."""
    fields = {
        name: p.default is p.empty
        for name, p in inspect.signature(service).parameters.items()
        if p.kind is p.KEYWORD_ONLY and name not in _RESERVED
    }
    for name in body:
        if name not in fields:
            field = name if isinstance(name, str) and re.fullmatch(r"[a-z][a-z_]{0,63}", name) else "body"
            refuse_as(
                ErrorCode.VALIDATION_FAILED, "INVALID", field=field, detail="not a field of this request"
            )
    for name, required in fields.items():
        if required and name not in body:
            refuse_as(ErrorCode.VALIDATION_FAILED, "INVALID", field=name, detail="the field is missing")


def _plain(body: Mapping[str, Any]) -> Sequence[Any]:
    return (dict(body),)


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
    seal: Callable[[Mapping[str, Any]], Sequence[Any]] = _plain,
    guard: Callable[[], None] | None = None,
    prepare: Callable[..., Callable[[uuid.UUID | None], Any]] | None = None,
    refused: Refused | None = None,
) -> IdempotentResult:
    """The result keeps the HTTP status, because a replayed refusal comes back as a stored problem and not as
    an exception; ``seal`` turns the body into what may be hashed into the idempotency record, first the form
    for a new record, then other forms an existing record of this key may have. A body without a canonical
    form (a lone surrogate, an integer of thousands of digits) is INVALID, and so is an unknown, missing
    or reserved field.

    The permission is checked before the idempotency record is looked at: a replay gives the stored answer
    only to somebody who may still do the operation (REV-1122). ``guard`` = a further check of the caller and
    the target, also before the record. ``prepare`` = the service in two parts: called with the body before
    the write lock, it returns the part that writes, which gets the request id (``hr.labour_runs``).
    ``refused`` = from :func:`refusals_recorded`."""
    service, view, permission = commands[operation]
    authorize(caller, permission)
    _check_keys(service, body)
    if guard is not None:
        guard()
    versioned = "expected_version" in inspect.signature(service).parameters
    extra: dict[str, Any] = {"expected_version": expected_version} if versioned else {}
    path = () if target is None else (target,)

    ready: list[Callable[[uuid.UUID | None], Any]] = []

    def handler(_uow: UnitOfWork) -> StoredResponse:
        if ready:
            return StoredResponse(200, view(ready[0](request_id)))
        return StoredResponse(200, view(service(caller, *path, request_id=request_id, **extra, **body)))

    endpoint = f"command:{prefix}.{operation}"
    try:
        requests = [
            {"target": str(target) if target else None, "version": expected_version, "body": form}
            for form in seal(body)
        ]
        canonical_request("POST", endpoint, requests[0])
    except ValueError:  # UnicodeEncodeError is one
        refuse_as(ErrorCode.VALIDATION_FAILED, "INVALID", field="body", detail="a value cannot be stored")
    request = requests[0]
    if len(requests) > 1 and key is not None:
        stored = IdempotencyRecord.objects.filter(actor_id=caller.user_id, key=key)
        known = stored.values_list("request_hash", flat=True).first()
        request = next((r for r in requests if request_hash("POST", endpoint, r) == known), request)
    return run_idempotent(
        caller.context(request_id),
        key=key,
        method="POST",
        endpoint=endpoint,
        body=request,
        handler=handler,
        require_event=require_event,
        prepare=None if prepare is None else lambda: ready.append(prepare(caller, **body)),
        refused=refused,
    )
