"""Shared machinery of the PHASE_10 endpoints (10.4) on top of the PHASE_01 / PHASE_02 helpers.

* **Permission** per operation as in ``docs/api/phase10-planned.yaml``, with a fresh MFA where the permission
  asks for it. The matrix v10.4 (1004, 1005, 1007, 1010, 1013) gives them to roles; no person holds a new role
  until the owner assigns one, and without a role every operation answers 403. A permission held outside
  the GLOBAL scope gives an empty list, and 404 everywhere else (the engine).
* **Order**: rate limit, permission, ``Idempotency-Key``, ``If-Match``, body, engine.
* **Writes** go only through ``commands.run`` of their module (:func:`write`), never through
  ``api.idempotent``: the engine checks and hashes the request, for pay as a keyed fingerprint. The stored
  answer has the status 200; the status of the contract and the ``ETag`` are added here, also to a replay.
* **Bodies** are checked against ``bodies``: an unknown, missing or reserved field is 400. The refusal
  repeats a name only when it looks like a field: an unknown name is typed text and could hold a value
  (REV-1085).
* **Pay** (:class:`PayView`): the two reads and the writes have rate limits of their own, and a refusal for
  the permission leaves the DENIED row that the engine would write. Nothing here logs, stores, hashes or
  caches a request of pay; the frames that hold one are marked for error reports.
* Every answer is ``no-store``.
"""

from __future__ import annotations

import base64
import binascii
import re
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Any, Final, Protocol

from django.views.decorators.debug import sensitive_variables
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.analytics import commands as metric_commands
from platform_core.authz import policy as P
from platform_core.authz.policy import Caller
from platform_core.costing import commands as cost_commands
from platform_core.costing.read import Slice
from platform_core.engine.concurrency import make_etag
from platform_core.engine.errors import FieldError, ValidationFailed
from platform_core.engine.idempotency import IdempotentResult, parse_idempotency_key
from platform_core.hr import commands as hr_commands
from platform_core.hr import pay

from ..idempotent import REPLAY_HEADER
from ..pagination import AleekhanCursorPagination
from ..permissions import principal_of
from ..phase01.common import NO_STORE, F, _decode_key_cursor, _encode_key_cursor, _object, if_match
from ..phase02.common import GLOBAL, Phase02View
from ..throttling import AnonIpThrottle, PayViewThrottle, PayWriteThrottle, PrincipalThrottle
from .bodies import PHASE10_BODIES

FIELD_NAME: Final = re.compile(r"[a-z][a-z_]{0,63}(\[[0-9]{1,4}\])?")


class Phase10View(Phase02View):
    """PHASE_10 endpoint: session + action permission (+ MFA step-up) + GLOBAL record scope."""

    def finalize_response(self, request: Request, response: Any, *args: Any, **kwargs: Any) -> Any:
        out = super().finalize_response(request, response, *args, **kwargs)
        for name, value in NO_STORE.items():
            out[name] = value
        return out


class PayView(Phase10View):
    """An operation on pay. The refusal of the permission is audited as in the engine (INV-10-08): the same
    action, resource and person, and no value."""

    throttle_classes = [AnonIpThrottle, PrincipalThrottle, PayWriteThrottle]
    audit_action: str = f"{pay.REQUEST}.write"
    audit_resource: str = pay.REQUEST

    def check_permissions(self, request: Request) -> None:
        self.check_throttles(request)  # first: it also limits the number of audit rows
        caller = getattr(principal_of(request), "caller", None)
        if not isinstance(caller, Caller):  # no session: 401, there is nobody to name
            super().check_permissions(request)
            return
        target = next((v for v in self.kwargs.values() if isinstance(v, uuid.UUID)), None)
        with pay.refusal_audited(
            caller,
            self.audit_action,
            self.audit_resource,
            target,
            self.rid(),
            member_id=lambda: self._named_member(request),
        ):
            super().check_permissions(request)

    def _named_member(self, request: Request) -> str | None:
        """Read only after the refusal, so a wrong body never answers before the permission."""
        try:
            data = request.data
        except Exception:  # not readable: the attempt is audited without the person
            return None
        return hr_commands.uuid_text(data.get("member_id")) if isinstance(data, dict) else None


class PayReadView(PayView):
    """``POST .../view``: no ``Idempotency-Key``: each call is a read of its own with its own log row."""

    throttle_classes = [AnonIpThrottle, PrincipalThrottle, PayViewThrottle]
    idempotent = False
    audit_action = "hr.pay.read"


# ------------------------------------------------------------------------------------------------ bodies
@sensitive_variables()
def read_body(request: Request, spec: Mapping[str, F]) -> dict[str, Any]:
    """The JSON request exactly as it was typed, after the check; the engine converts it."""
    data = request.data
    raw = dict(data) if isinstance(data, dict) else data
    errors: list[FieldError] = []
    _object(spec, raw, "", errors)
    if errors:
        raise ValidationFailed(
            errors=[e if FIELD_NAME.fullmatch(e.field) else replace(e, field="body") for e in errors[:100]]
        )
    assert isinstance(raw, dict)
    return raw


# ------------------------------------------------------------------------------------------------ writes
class Run(Protocol):
    def __call__(
        self,
        caller: Caller,
        *,
        key: uuid.UUID | None,
        operation: str,
        body: Mapping[str, Any],
        target: uuid.UUID | None,
        expected_version: int | None,
        request_id: uuid.UUID | None,
    ) -> IdempotentResult: ...


@dataclass(frozen=True)
class Write:
    run: Run
    body: str | None = None  # a name of PHASE10_BODIES; None = no request body
    created: bool = False  # 201
    versioned: bool = False  # If-Match
    one_of: tuple[str, ...] = ()  # exactly one of these fields


_cost, _hr, _metric = cost_commands.run, hr_commands.run, metric_commands.run
WRITES: Final[Mapping[str, Write]] = MappingProxyType(
    {
        "createCostRateCard": Write(_cost, "CostRateCardCreateRequest", created=True),
        "proposeCostRateRevision": Write(
            _cost,
            "CostRateRevisionProposeRequest",
            created=True,
            one_of=("amount_rial", "labour_rate_run_id"),
        ),
        "decideCostRateRevision": Write(_cost, "DecisionRequest", versioned=True),
        "proposeMaterialPrice": Write(_cost, "MaterialPriceProposeRequest", created=True),
        "decideMaterialPrice": Write(_cost, "DecisionRequest", versioned=True),
        "createEstimate": Write(_cost, "EstimateCreateRequest", created=True),
        "reviewEstimate": Write(_cost, "EstimateReviewRequest", versioned=True),
        "createQuote": Write(_cost, "QuoteCreateRequest", created=True),
        "createQuoteRevision": Write(_cost, "QuoteRevisionCreateRequest", created=True, versioned=True),
        "reviewQuoteRevision": Write(_cost, "EstimateReviewRequest", versioned=True),
        "issueQuoteRevision": Write(_cost, "QuoteIssueRequest", versioned=True),
        "withdrawQuoteRevision": Write(_cost, "LongReasonRequest", versioned=True),
        "proposeSkillAssessment": Write(_hr, "SkillAssessmentProposeRequest", created=True),
        "decideSkillAssessment": Write(_hr, "DecisionRequest", versioned=True),
        "createCertificate": Write(_hr, "CertificateCreateRequest", created=True),
        "revokeCertificate": Write(_hr, "LongReasonRequest", versioned=True),
        "createTrainingRecord": Write(_hr, "TrainingRecordCreateRequest", created=True),
        "completeTrainingRecord": Write(_hr, "TrainingRecordCompleteRequest", versioned=True),
        "createLabourRateRun": Write(_hr, "LabourRateRunCreateRequest", created=True),
        "createPayChangeRequest": Write(_hr, "PayChangeRequestCreateRequest", created=True),
        "submitPayChangeRequest": Write(_hr, versioned=True),
        "withdrawPayChangeRequest": Write(_hr, versioned=True),
        "decidePayChangeRequest": Write(_hr, "DecisionRequest", versioned=True),
        "requestPayChangeCancellation": Write(_hr, "PayChangeCancellationRequest", versioned=True),
        "decidePayChangeCancellation": Write(_hr, "DecisionRequest", versioned=True),
        "proposeMetricRevision": Write(_metric, "MetricRevisionProposeRequest", created=True),
        "decideMetricRevision": Write(_metric, "DecisionRequest", versioned=True),
        "publishMetricRevision": Write(_metric, versioned=True),
        "retireMetricRevision": Write(_metric, versioned=True),
    }
)


@sensitive_variables("body")
def write(view: Phase10View, operation: str, target: uuid.UUID | None = None) -> Response:
    """``operation`` once per ``Idempotency-Key``; ``target`` = the id in the path."""
    spec = WRITES[operation]
    request = view.request
    expected = if_match(view) if spec.versioned else None
    body = read_body(request, PHASE10_BODIES[spec.body] if spec.body else {})
    if spec.one_of and sum(name in body for name in spec.one_of) != 1:
        raise ValidationFailed(
            "exactly one of these fields", errors=[FieldError(name, "INVALID") for name in spec.one_of]
        )
    result = spec.run(
        view.caller(),
        key=parse_idempotency_key(request.headers.get("Idempotency-Key")),
        operation=operation,
        body=body,
        target=target,
        expected_version=expected,
        request_id=view.rid(),
    )
    stored = result.response
    headers = {k: v for k, v in stored.headers.items() if k.lower() != "content-type"}
    content_type = next((v for k, v in stored.headers.items() if k.lower() == "content-type"), None)
    status = stored.status
    if status == 200:  # anything else is the problem of a replayed refusal
        status = 201 if spec.created else 200
        if "row_version" in stored.body:
            headers["ETag"] = make_etag(stored.body["row_version"])
    if result.replayed:
        headers[REPLAY_HEADER] = "true"
    return Response(stored.body, status=status, headers=headers, content_type=content_type)


# ------------------------------------------------------------------------------------------------ reads
def page_size(request: Request) -> int:
    if len(request.query_params.get("page_size", "")) > 3:  # before int() meets thousands of digits
        raise ValidationFailed(errors=[FieldError("page_size", "OUT_OF_RANGE")])
    return AleekhanCursorPagination().get_page_size(request)


def _page(size: int, next_cursor: str | None) -> dict[str, Any]:
    return {"page_size": size, "next_cursor": next_cursor}


def listing(view: Phase10View, load: Callable[[uuid.UUID | None, int], Slice[dict[str, Any]]]) -> Response:
    """One page in the order of the ids. Outside the GLOBAL scope it is empty (list == object check)."""
    request = view.request
    size = page_size(request)
    after = _decode_key_cursor(request.query_params.get("cursor"))
    if not P.can(view.caller(), view.required_action, GLOBAL):
        return Response({"items": [], "page": _page(size, None)})
    rows = load(after, size)
    last = _encode_key_cursor(uuid.UUID(rows[-1]["id"])) if rows.more else None
    return Response({"items": rows, "page": _page(size, last)})


def versioned(body: dict[str, Any]) -> Response:
    return Response(body, headers={"ETag": make_etag(body["row_version"])})


def decode_number(raw: str | None) -> int:
    """Cursor over the numbered rows of one record; 0 = from the start."""
    if raw is None:
        return 0
    try:
        text = base64.b64decode(raw.encode("ascii"), altchars=b"-_", validate=True).decode("ascii")
    except (ValueError, binascii.Error):
        text = ""
    if len(raw) > 64 or not re.fullmatch(r"n:[0-9]{1,9}", text):
        raise ValidationFailed(
            "cursor is malformed or expired", errors=[FieldError("cursor", "INVALID_CURSOR")]
        )
    return int(text[2:])


def encode_number(value: int) -> str:
    return base64.urlsafe_b64encode(f"n:{value}".encode("ascii")).decode("ascii")
