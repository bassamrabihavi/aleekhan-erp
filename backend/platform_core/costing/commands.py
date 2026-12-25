"""Idempotent form of every costing write (PHASE_10 / 10.3): ``run(caller, key=, operation=, body=,
target=...)``.

The engine protocol of ``engine/idempotency`` (at most once per person, key and request; a replay returns the
stored answer; another request with the same key is 422). The key of the answers is the operation id of
``docs/api/phase10-planned.yaml``. Stored answers are built with ``access.WRITE``: no cost, margin or labour
rate.

``engine.commands.execute`` refuses payloads with money keys, because it is made for ids and states. Here the
request is only hashed, never stored, so ``p10engine.run_command`` uses ``run_idempotent`` directly, as the
HTTP layer does.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any, Final

from platform_core.authz.policy import Caller
from platform_core.engine.errors import AleekhanError
from platform_core.engine.idempotency import IdempotentResult
from platform_core.engine.uow import unit_of_work
from platform_core.models import AuditOutcome

from . import estimates, quotes, rates, views
from .access import WRITE
from .models import Estimate, EstimateLine, Quote, QuoteRevision, RateRevision
from .p10engine import Command, run_command
from .refusals import R10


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


_COMMANDS: Final[Mapping[str, Command]] = MappingProxyType(
    {
        "createCostRateCard": (rates.create_rate_card, views.rate_card, rates.RATE_PROPOSE),
        "proposeCostRateRevision": (rates.propose_rate, _rate, rates.RATE_PROPOSE),
        "decideCostRateRevision": (rates.decide_rate, _rate, rates.RATE_APPROVE),
        "proposeMaterialPrice": (rates.propose_material_price, views.material_price, rates.PRICE_PROPOSE),
        "decideMaterialPrice": (rates.decide_material_price, views.material_price, rates.PRICE_APPROVE),
        "createEstimate": (estimates.create_estimate, _estimate, estimates.MANAGE),
        "reviewEstimate": (estimates.review_estimate, _estimate, estimates.REVIEW),
        "createQuote": (quotes.create_quote, _quote, quotes.MANAGE),
        "createQuoteRevision": (quotes.revise_quote, _quote_revision, quotes.MANAGE),
        "reviewQuoteRevision": (quotes.review_quote_revision, _quote_revision, quotes.MANAGE),
        "issueQuoteRevision": (quotes.issue_quote_revision, _quote_revision, quotes.ISSUE),
        "withdrawQuoteRevision": (quotes.withdraw_quote_revision, _quote_revision, quotes.ISSUE),
    }
)
OPERATIONS: Final = frozenset(_COMMANDS)
_WRONG_REVIEWER: Final = frozenset({R10.ESTIMATE_REVIEW_BY_OWNER, R10.ESTIMATE_REVIEW_BY_FINANCE})


def run(
    caller: Caller,
    *,
    key: uuid.UUID | None,
    operation: str,
    body: Mapping[str, Any],
    target: uuid.UUID | None = None,
    expected_version: int | None = None,
    request_id: uuid.UUID | None = None,
) -> IdempotentResult:
    """``body`` = the JSON request; ``target`` = the id in the path; ``expected_version`` = ``If-Match``, part
    of the request hash like the target. The result keeps the HTTP status: a replayed refusal comes back as
    the stored problem and not as an exception."""
    try:
        return run_command(
            _COMMANDS,
            "costing",
            caller,
            key=key,
            operation=operation,
            body=body,
            target=target,
            expected_version=expected_version,
            request_id=request_id,
        )
    except AleekhanError as exc:
        reasons = [e.code for e in exc.errors]
        if _WRONG_REVIEWER.isdisjoint(reasons):
            raise
        # P10-D16: as a refusal on pay (``hr.pay.refusal_audited``), in a transaction of its own
        with unit_of_work(caller.context(request_id), require_event=False) as uow:
            uow.audit(
                action=f"{estimates.ESTIMATE}.review",
                resource_type=estimates.ESTIMATE,
                resource_id=str(target),
                outcome=AuditOutcome.DENIED,
                after={"code": exc.code.value, "reasons": reasons},
            )
        raise
