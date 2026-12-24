"""``/costing``: rate cards and rates, material prices, estimates and quotes (PHASE_10 / 10.4, page 34) over
the 10.3 engine. A figure the reader may not see is absent (``costing/access.py``); an answer of a write never
holds a cost or a margin."""

from __future__ import annotations

import uuid
from typing import Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.costing import estimates, quotes, rates, read
from platform_core.engine.errors import FieldError, ValidationFailed
from platform_core.hr import labour_runs

from ..phase01.common import query_uuid
from ..phase02.common import apply_search
from .common import Phase10View, listing, versioned, write

RATE_READ: Final = read.RATE_READ


class RateCardsView(Phase10View):
    required_action = RATE_READ
    write_action = rates.RATE_PROPOSE

    def get(self, request: Request) -> Response:
        caller = self.caller()
        return listing(self, lambda after, limit: read.list_rate_cards(caller, after=after, limit=limit))

    def post(self, request: Request) -> Response:
        return write(self, "createCostRateCard")


class CostSkillGroupsView(Phase10View):
    required_action = read.RATE_PROPOSE

    def get(self, request: Request) -> Response:
        caller = self.caller()
        return listing(self, lambda after, limit: read.list_skill_groups(caller, after=after, limit=limit))


class RateRevisionsView(Phase10View):
    required_action = RATE_READ
    write_action = rates.RATE_PROPOSE

    def get(self, request: Request, card_id: uuid.UUID) -> Response:
        caller = self.in_scope()  # the list of one card: 404 like the card itself
        return listing(
            self,
            lambda after, limit: read.list_rate_revisions(
                caller, card_id, after=after, limit=limit, request_id=self.rid()
            ),
        )

    def post(self, request: Request, card_id: uuid.UUID) -> Response:
        return write(self, "proposeCostRateRevision", card_id)


class LabourRateRunListView(Phase10View):
    """The runs of HR as Finance may know them, to propose a labour rate from one."""

    required_action = RATE_READ

    def get(self, request: Request) -> Response:
        caller, cls = self.caller(), query_uuid(request, "resource_class_id")
        return listing(
            self,
            lambda after, limit: labour_runs.list_labour_rate_runs(
                caller, resource_class_id=cls, after=after, limit=limit
            ),
        )


class DecideRateView(Phase10View):
    required_action = rates.RATE_APPROVE

    def post(self, request: Request, revision_id: uuid.UUID) -> Response:
        return write(self, "decideCostRateRevision", revision_id)


class MaterialPricesView(Phase10View):
    required_action = read.PRICE_READ
    write_action = rates.PRICE_PROPOSE

    def get(self, request: Request) -> Response:
        caller, material = self.caller(), query_uuid(request, "material_id")
        return listing(
            self,
            lambda after, limit: read.list_material_prices(
                caller, material_id=material, after=after, limit=limit
            ),
        )

    def post(self, request: Request) -> Response:
        return write(self, "proposeMaterialPrice")


class DecideMaterialPriceView(Phase10View):
    required_action = rates.PRICE_APPROVE

    def post(self, request: Request, price_id: uuid.UUID) -> Response:
        return write(self, "decideMaterialPrice", price_id)


class EstimatesView(Phase10View):
    required_action = read.ESTIMATE_READ
    write_action = estimates.MANAGE

    def get(self, request: Request) -> Response:
        caller, style = self.caller(), query_uuid(request, "style_revision_id")
        return listing(
            self,
            lambda after, limit: read.list_estimates(
                caller, style_revision_id=style, after=after, limit=limit, request_id=self.rid()
            ),
        )

    def post(self, request: Request) -> Response:
        return write(self, "createEstimate")


class EstimateBasesView(Phase10View):
    required_action = estimates.MANAGE

    def get(self, request: Request) -> Response:
        caller, style_of = self.caller(), query_uuid(request, "style_of_revision_id")
        if "\x00" in request.query_params.get("q", ""):
            raise ValidationFailed(errors=[FieldError("q", "PATTERN_MISMATCH")])
        return listing(
            self,
            lambda after, limit: read.list_estimate_bases(
                caller,
                style_of=style_of,
                search=lambda qs: apply_search(request, qs, *read.BASIS_SEARCH),
                after=after,
                limit=limit,
            ),
        )


class EstimateView(Phase10View):
    required_action = read.ESTIMATE_READ

    def get(self, request: Request, estimate_id: uuid.UUID) -> Response:
        return versioned(read.get_estimate(self.caller(), estimate_id, request_id=self.rid()))


class ReviewEstimateView(Phase10View):
    required_action = estimates.REVIEW

    def post(self, request: Request, estimate_id: uuid.UUID) -> Response:
        return write(self, "reviewEstimate", estimate_id)


class QuotesView(Phase10View):
    required_action = read.QUOTE_READ
    write_action = quotes.MANAGE

    def get(self, request: Request) -> Response:
        caller, customer = self.caller(), query_uuid(request, "customer_id")
        return listing(
            self,
            lambda after, limit: read.list_quotes(
                caller, customer_id=customer, after=after, limit=limit, request_id=self.rid()
            ),
        )

    def post(self, request: Request) -> Response:
        return write(self, "createQuote")


class QuoteView(Phase10View):
    required_action = read.QUOTE_READ

    def get(self, request: Request, quote_id: uuid.UUID) -> Response:
        return versioned(read.get_quote(self.caller(), quote_id, request_id=self.rid()))


class QuoteRevisionsView(Phase10View):
    """``If-Match`` is the version of the quote, the ``ETag`` of the answer that of the new revision."""

    required_action = quotes.MANAGE

    def post(self, request: Request, quote_id: uuid.UUID) -> Response:
        return write(self, "createQuoteRevision", quote_id)


class ReviewQuoteRevisionView(Phase10View):
    required_action = quotes.MANAGE

    def post(self, request: Request, quote_revision_id: uuid.UUID) -> Response:
        return write(self, "reviewQuoteRevision", quote_revision_id)


class IssueQuoteRevisionView(Phase10View):
    required_action = quotes.ISSUE

    def post(self, request: Request, quote_revision_id: uuid.UUID) -> Response:
        return write(self, "issueQuoteRevision", quote_revision_id)


class WithdrawQuoteRevisionView(Phase10View):
    required_action = quotes.ISSUE

    def post(self, request: Request, quote_revision_id: uuid.UUID) -> Response:
        return write(self, "withdrawQuoteRevision", quote_revision_id)
