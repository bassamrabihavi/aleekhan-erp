"""Idempotent form of every costing write (PHASE_10 / 10.3): ``run(caller, key=, operation=, body=,
target=...)``.

The engine protocol of ``engine/idempotency`` (at most once per person, key and request; a replay returns the
stored answer; another request with the same key is 422). The key of the answers is the operation id of
``docs/api/phase10-planned.yaml``. Stored answers are built with ``access.WRITE``: no cost, margin or labour
rate.

``engine.commands.execute`` refuses payloads with money keys, because it is made for ids and states. Here the
request is only hashed, never stored, so ``run_idempotent`` is used directly, as the HTTP layer does.
"""

from __future__ import annotations

import inspect
import uuid
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Any, Final

from platform_core.authz.policy import Caller
from platform_core.engine.idempotency import StoredResponse, run_idempotent
from platform_core.engine.uow import UnitOfWork

from . import estimates, quotes, rates, views
from .access import WRITE
from .models import Estimate, EstimateLine, Quote, QuoteRevision, RateRevision


def _estimate(e: Estimate) -> dict[str, Any]:
    lines = list(EstimateLine.objects.filter(estimate=e).order_by("line_no"))
    return views.estimate(e, lines, WRITE, restricted=True)


def _quote(q: Quote) -> dict[str, Any]:
    revisions = list(QuoteRevision.objects.filter(quote=q).order_by("revision_no"))
    return views.quote(q, revisions, WRITE, restricted={r.estimate_id for r in revisions})


def _quote_revision(r: QuoteRevision) -> dict[str, Any]:
    return views.quote_revision(r, WRITE, restricted=True)


def _rate(r: RateRevision) -> dict[str, Any]:
    return views.rate_revision(r, WRITE)


_COMMANDS: Final[Mapping[str, tuple[Callable[..., Any], Callable[[Any], dict[str, Any]]]]] = MappingProxyType(
    {
        "createCostRateCard": (rates.create_rate_card, views.rate_card),
        "proposeCostRateRevision": (rates.propose_rate, _rate),
        "decideCostRateRevision": (rates.decide_rate, _rate),
        "proposeMaterialPrice": (rates.propose_material_price, views.material_price),
        "decideMaterialPrice": (rates.decide_material_price, views.material_price),
        "createEstimate": (estimates.create_estimate, _estimate),
        "reviewEstimate": (estimates.review_estimate, _estimate),
        "createQuote": (quotes.create_quote, _quote),
        "createQuoteRevision": (quotes.revise_quote, _quote_revision),
        "reviewQuoteRevision": (quotes.review_quote_revision, _quote_revision),
        "issueQuoteRevision": (quotes.issue_quote_revision, _quote_revision),
        "withdrawQuoteRevision": (quotes.withdraw_quote_revision, _quote_revision),
    }
)
OPERATIONS: Final = frozenset(_COMMANDS)


def run(
    caller: Caller,
    *,
    key: uuid.UUID | None,
    operation: str,
    body: Mapping[str, Any],
    target: uuid.UUID | None = None,
    expected_version: int | None = None,
    request_id: uuid.UUID | None = None,
) -> tuple[dict[str, Any], bool]:
    """``(answer, replayed)``. ``body`` = the JSON request; ``target`` = the id in the path;
    ``expected_version`` = ``If-Match``, part of the request hash like the target."""
    service, view = _COMMANDS[operation]
    versioned = "expected_version" in inspect.signature(service).parameters
    extra: dict[str, Any] = {"expected_version": expected_version} if versioned else {}
    path = () if target is None else (target,)

    def handler(_uow: UnitOfWork) -> StoredResponse:
        return StoredResponse(200, view(service(caller, *path, request_id=request_id, **extra, **body)))

    done = run_idempotent(
        caller.context(request_id),
        key=key,
        method="POST",
        endpoint=f"command:costing.{operation}",
        body={"target": str(target) if target else None, "version": expected_version, "body": dict(body)},
        handler=handler,
    )
    return dict(done.response.body), done.replayed
