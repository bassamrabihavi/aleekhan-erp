"""Reads of the costing engine (PHASE_10 / 10.3): permission, field filtering (``access``) and the audit row
of a pay-restricted figure. Lists are ordered by id; ``after`` = the last id of the page before."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence
from typing import Any, Final

from django.db import models

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound

from . import views
from .access import Access, log_restricted, restricted_runs, run_restricted
from .models import (
    Estimate,
    EstimateLine,
    MaterialPriceRevision,
    Quote,
    QuoteRevision,
    RateCard,
    RateRevision,
)
from .p10common import authorize

RATE_READ: Final = "costing.rate.read"
PRICE_READ: Final = "costing.material_price.read"
ESTIMATE_READ: Final = "costing.estimate.read"
QUOTE_READ: Final = "costing.quote.read"
MAX_PAGE: Final = 200


def _page[M: models.Model](qs: models.QuerySet[M], after: uuid.UUID | None, limit: int) -> list[M]:
    rows = qs.order_by("pk")
    if after is not None:
        rows = rows.filter(pk__gt=after)
    return list(rows[: max(1, min(limit, MAX_PAGE))])


def list_rate_cards(
    caller: Caller, *, after: uuid.UUID | None = None, limit: int = 50
) -> list[dict[str, Any]]:
    authorize(caller, RATE_READ)
    return [views.rate_card(c) for c in _page(RateCard.objects.all(), after, limit)]


def list_rate_revisions(
    caller: Caller,
    card_id: uuid.UUID,
    *,
    after: uuid.UUID | None = None,
    limit: int = 50,
    request_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    authorize(caller, RATE_READ)
    if not RateCard.objects.filter(pk=card_id).exists():
        raise NotFound()
    access = Access.of(caller)
    qs = RateRevision.objects.filter(card_id=card_id).select_related("labour_rate_run")
    rows = _page(qs, after, limit)
    if access.payroll:
        runs = [r.labour_rate_run_id for r in rows if run_restricted(r.labour_rate_run)]
        log_restricted(caller, "costing.rate_revision", [r for r in runs if r is not None], request_id)
    return [views.rate_revision(r, access) for r in rows]


def list_material_prices(
    caller: Caller, *, material_id: uuid.UUID | None = None, after: uuid.UUID | None = None, limit: int = 50
) -> list[dict[str, Any]]:
    authorize(caller, PRICE_READ)
    qs = MaterialPriceRevision.objects.all()
    if material_id is not None:
        qs = qs.filter(material_id=material_id)
    return [views.material_price(p) for p in _page(qs, after, limit)]


def _estimates(
    caller: Caller, rows: Sequence[Estimate], request_id: uuid.UUID | None
) -> list[dict[str, Any]]:
    access = Access.of(caller)
    ids = [e.pk for e in rows]
    restricted = restricted_runs(ids)
    lines: dict[uuid.UUID, list[EstimateLine]] = defaultdict(list)
    for ln in EstimateLine.objects.filter(estimate_id__in=ids).order_by("estimate_id", "line_no"):
        lines[ln.estimate_id].append(ln)
    if views.shows_cost(access, True):
        log_restricted(
            caller, "costing.estimate", {r for runs in restricted.values() for r in runs}, request_id
        )
    return [views.estimate(e, lines[e.pk], access, restricted=e.pk in restricted) for e in rows]


def get_estimate(
    caller: Caller, estimate_id: uuid.UUID, *, request_id: uuid.UUID | None = None
) -> dict[str, Any]:
    authorize(caller, ESTIMATE_READ)
    row = Estimate.objects.filter(pk=estimate_id).first()
    if row is None:
        raise NotFound()
    return _estimates(caller, [row], request_id)[0]


def list_estimates(
    caller: Caller,
    *,
    style_revision_id: uuid.UUID | None = None,
    after: uuid.UUID | None = None,
    limit: int = 50,
    request_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    authorize(caller, ESTIMATE_READ)
    qs = Estimate.objects.all()
    if style_revision_id is not None:
        qs = qs.filter(style_revision_id=style_revision_id)
    return _estimates(caller, _page(qs, after, limit), request_id)


def _quotes(caller: Caller, rows: Sequence[Quote], request_id: uuid.UUID | None) -> list[dict[str, Any]]:
    access = Access.of(caller)
    revisions: dict[uuid.UUID, list[QuoteRevision]] = defaultdict(list)
    for r in QuoteRevision.objects.filter(quote__in=[q.pk for q in rows]).order_by("quote_id", "revision_no"):
        revisions[r.quote_id].append(r)
    restricted = restricted_runs({r.estimate_id for rs in revisions.values() for r in rs})
    if views.shows_cost(access, True):
        log_restricted(caller, "costing.quote", {r for runs in restricted.values() for r in runs}, request_id)
    return [views.quote(q, revisions[q.pk], access, restricted=restricted) for q in rows]


def get_quote(caller: Caller, quote_id: uuid.UUID, *, request_id: uuid.UUID | None = None) -> dict[str, Any]:
    authorize(caller, QUOTE_READ)
    row = Quote.objects.filter(pk=quote_id).first()
    if row is None:
        raise NotFound()
    return _quotes(caller, [row], request_id)[0]


def list_quotes(
    caller: Caller,
    *,
    customer_id: uuid.UUID | None = None,
    after: uuid.UUID | None = None,
    limit: int = 50,
    request_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    authorize(caller, QUOTE_READ)
    qs = Quote.objects.all()
    if customer_id is not None:
        qs = qs.filter(customer_id=customer_id)
    return _quotes(caller, _page(qs, after, limit), request_id)
