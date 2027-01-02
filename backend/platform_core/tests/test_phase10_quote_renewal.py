"""PHASE_10 / 10.3r (DEC-176 second question, REV-1084; PROVISIONAL): a valid offer is prolonged once
on old figures. The next time it needs an estimate calculated after the renewal was issued. SYNTHETIC only."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from platform_core.costing import p10common, policy, quotes
from platform_core.costing.models import Estimate, Quote, QuoteRevision
from platform_core.costing.refusals import R10
from platform_core.devtools.phase02_engine import Who
from platform_core.engine.errors import ErrorCode
from platform_core.models import AuditEvent
from platform_core.tests import phase10_world as w
from platform_core.tests import test_phase10_engine_services as engine
from platform_core.tests.phase10_api import Session
from platform_core.tests.test_api_phase10_access import http as http  # pytest fixture
from platform_core.tests.test_phase05_db_races import _second_session_waits_for_first
from platform_core.tests.test_phase10_engine_races import people as people  # pytest fixture
from platform_core.tests.test_phase10_engine_services import checker as checker  # pytest fixture
from platform_core.tests.test_phase10_engine_services import complete as complete  # pytest fixture
from platform_core.tests.test_phase10_engine_services import maker as maker  # pytest fixture

pytestmark = pytest.mark.django_db
tx = pytest.mark.django_db(transaction=True)
USED = R10.QUOTE_RENEWAL_USED


def until(days: int) -> dt.date:
    return p10common.today() + dt.timedelta(days=days)


class Desk:
    """One customer, one style: drafts are reviewed and issued at once."""

    def __init__(self, maker: Who, checker: Who) -> None:
        self.maker, self.checker, self.world = maker, checker, w.world(labour=False)
        self.est = self.calculate()
        self.quote, self.first = engine.offer(maker, self.est)

    def calculate(self, **over: Any) -> Estimate:
        return engine.reviewed(self.maker, self.checker, self.world, **over)

    def second_quote(self, est: Estimate | None = None) -> tuple[Quote, QuoteRevision]:
        return engine.offer(self.maker, est or self.est, customer_id=self.quote.customer_id)

    def ready(self, est: Estimate | None = None, quote: Quote | None = None) -> QuoteRevision:
        return engine.review(self.checker, engine.again(self.maker, quote or self.quote, est or self.est))

    def issue(self, rev: QuoteRevision, days: int) -> QuoteRevision:
        return engine.issue(self.checker, rev, until(days))

    def start(self, days: int = 10) -> QuoteRevision:
        return self.issue(engine.review(self.checker, self.first), days)

    def renewed(self) -> QuoteRevision:
        self.start()
        return self.issue(self.ready(), 20)

    def refused(self, rev: QuoteRevision, days: int) -> None:
        before = AuditEvent.objects.count()
        exc = engine.refused(USED, engine.issue, self.checker, rev, until(days))
        assert exc.code == ErrorCode.STATE_TRANSITION_NOT_ALLOWED
        assert [(e.field, e.code) for e in exc.errors] == [("estimate_id", "QUOTE_RENEWAL_USED")]
        rev.refresh_from_db()
        assert rev.status == "REVIEWED" and AuditEvent.objects.count() == before


@pytest.fixture
def desk(maker: Who, checker: Who, complete: None) -> Desk:
    return Desk(maker, checker)


def test_once_and_then_only_with_an_estimate_calculated_after_the_renewal(desk: Desk) -> None:
    first = desk.start()
    between = desk.calculate()  # after the first offer, before its renewal
    renewal = desk.issue(desk.ready(), 20)
    first.refresh_from_db()
    assert (first.status, renewal.status) == ("REVISED", "ISSUED")
    desk.refused(desk.ready(), 30)
    desk.refused(desk.ready(between), 30)
    renewal.refresh_from_db()
    assert renewal.status == "ISSUED"  # the refusal leaves the valid offer alone
    fresh = desk.calculate()
    assert desk.issue(desk.ready(fresh), 30).status == "ISSUED"
    # a new round: the fresh estimate can be used for one renewal too, and then not again
    assert desk.issue(desk.ready(fresh), 40).status == "ISSUED"
    desk.refused(desk.ready(fresh), 50)


def test_offers_on_fresh_estimates_are_no_renewals(desk: Desk) -> None:
    desk.start()
    for days in (20, 30, 40):
        assert desk.issue(desk.ready(desk.calculate()), days).status == "ISSUED"


def test_it_holds_over_all_quotes_of_the_customer(desk: Desk) -> None:
    early = engine.review(desk.checker, desk.second_quote()[1])  # drafted before anything was issued
    desk.renewed()
    desk.refused(early, 30)
    desk.refused(engine.review(desk.checker, desk.second_quote()[1]), 30)
    fresh = desk.calculate()
    assert desk.issue(engine.review(desk.checker, desk.second_quote(fresh)[1]), 30).status == "ISSUED"


def test_a_second_quote_can_be_the_one_renewal(desk: Desk) -> None:
    desk.start()
    desk.issue(engine.review(desk.checker, desk.second_quote()[1]), 20)
    desk.refused(desk.ready(), 30)


def test_another_customer_and_another_style_are_free(desk: Desk) -> None:
    desk.renewed()
    _q, other = engine.offer(desk.maker, desk.est)
    desk.issue(engine.review(desk.checker, other), 90)
    world = w.world(labour=False)
    est = engine.reviewed(desk.maker, desk.checker, world)
    desk.issue(engine.review(desk.checker, desk.second_quote(est)[1]), 90)


def test_many_estimates_calculated_in_advance_do_not_help(desk: Desk) -> None:
    stock = [desk.calculate() for _ in range(3)]
    desk.start()
    desk.issue(desk.ready(stock[0]), 20)
    for est in stock:
        desk.refused(desk.ready(est), 30)


@pytest.mark.parametrize("days", [(10, 20, 30), (30, 20, 10), (20, 30, 10)])
def test_first_offers_for_several_quantities_are_no_renewals(desk: Desk, days: tuple[int, ...]) -> None:
    """REV-1622: whatever the order of the days. Each quantity has one renewal of its own afterwards."""
    sizes = [desk.calculate(quantity=n) for n in ("10", "100", "1000")]
    made = [desk.second_quote(est) for est in sizes]
    for (_q, rev), day_ in zip(made, days, strict=True):
        assert desk.issue(engine.review(desk.checker, rev), day_).status == "ISSUED"
    for (quote, _rev), est in zip(made, sizes, strict=True):
        assert desk.issue(desk.ready(est, quote), 40).status == "ISSUED"
        desk.refused(desk.ready(est, quote), 50)


def test_the_same_quantity_written_otherwise_is_the_same(desk: Desk) -> None:
    one, two = desk.calculate(quantity="100"), desk.calculate(quantity="100.000")
    for est, day_ in ((one, 10), (two, 20)):
        desk.issue(engine.review(desk.checker, desk.second_quote(est)[1]), day_)
    desk.refused(engine.review(desk.checker, desk.second_quote(one)[1]), 30)


@pytest.mark.parametrize("how", ["withdrawn", "shortened", "shortened in another quote"])
def test_a_far_day_that_is_gone_does_not_switch_the_rule_off(desk: Desk, how: str) -> None:
    """REV-1623: five prolongations after it; only the first is allowed."""
    far = desk.start(3650)
    if how == "withdrawn":
        engine.withdraw(desk.checker, far)
    short = (
        desk.second_quote()[1] if how.endswith("quote") else engine.again(desk.maker, desk.quote, desk.est)
    )
    desk.issue(engine.review(desk.checker, short), 10)
    assert desk.issue(desk.ready(), 20).status == "ISSUED"
    for days in (30, 40, 50, 60):
        desk.refused(desk.ready(), days)


def test_what_prolongs_nothing_is_no_renewal(desk: Desk) -> None:
    """A corrected price until the same or an earlier day. The one renewal is still there after it; going back
    to a day that was given up is one."""
    desk.start()
    desk.issue(desk.ready(), 10)
    desk.issue(desk.ready(), 5)
    desk.issue(desk.ready(), 20)
    desk.issue(desk.ready(), 20)
    desk.refused(desk.ready(), 21)
    desk.issue(desk.ready(), 12)
    desk.refused(desk.ready(), 20)


def test_a_withdrawn_offer_counts(desk: Desk) -> None:
    renewal = desk.renewed()
    engine.withdraw(desk.checker, renewal)
    desk.refused(desk.ready(), 30)


def test_draft_and_review_refuse_when_the_day_is_given_and_changes_are_named_first(desk: Desk) -> None:
    desk.start()
    ready = quotes.revise_quote(
        desk.maker.caller, desk.quote.pk, estimate_id=desk.est.pk, unit_price_rial="1", margin_basis="x",
        valid_until=until(30), expected_version=Quote.objects.get(pk=desk.quote.pk).row_version,
    )  # fmt: skip
    desk.issue(desk.ready(), 20)
    engine.refused(USED, engine.review, desk.checker, ready)
    count = QuoteRevision.objects.count()
    for day_, refused in ((until(30), True), (until(20), False), (None, False)):
        desk.quote.refresh_from_db()
        body: dict[str, Any] = {
            "estimate_id": desk.est.pk, "unit_price_rial": "1", "margin_basis": "x", "valid_until": day_,
        }  # fmt: skip
        both = (
            lambda b=body: quotes.revise_quote(
                desk.maker.caller, desk.quote.pk, expected_version=desk.quote.row_version, **b
            ),
            lambda b=body: quotes.create_quote(desk.maker.caller, customer_id=desk.quote.customer_id, **b),
        )
        for call in both:
            if refused:
                engine.refused(USED, call)
            else:
                call()
    assert QuoteRevision.objects.count() == count + 4


def test_after_the_end_the_end_is_named_and_not_the_renewal(desk: Desk) -> None:
    engine.ended_yesterday(desk.renewed())
    engine.refused(R10.QUOTE_EXPIRED, engine.again, desk.maker, desk.quote, desk.est)


@pytest.mark.parametrize(("limit", "allowed"), [(None, 4), (2, 2), (0, 0)])
def test_a_later_answer_is_one_value(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, limit: int | None, allowed: int
) -> None:
    monkeypatch.setattr(policy, "RENEWALS_WITHOUT_FRESH_ESTIMATE", limit)
    desk.start()
    for n in range(allowed):
        desk.issue(desk.ready(), 20 + n)
    if limit is not None:
        desk.refused(desk.ready(), 90)
    assert desk.issue(desk.ready(desk.calculate()), 90).status == "ISSUED"


@tx
@pytest.mark.parametrize("separate", [False, True])
def test_two_issues_at_once_make_one_renewal(people: tuple[Who, Who, Who], separate: bool) -> None:
    """In one quote or in two: the second waits for the first and is judged on its committed offer."""
    maker, a, b = people
    desk = Desk(maker, a)
    desk.start()
    one = desk.ready()
    two = engine.review(a, desk.second_quote()[1]) if separate else desk.ready()
    result = _second_session_waits_for_first(
        lambda: engine.issue(b, two, until(30)), lambda: engine.issue(a, one, until(20))
    )
    assert [e.code for e in getattr(result, "errors", ())] == ["QUOTE_RENEWAL_USED"], result
    one.refresh_from_db()
    two.refresh_from_db()
    assert (one.status, two.status) == ("ISSUED", "REVIEWED")


@tx
def test_over_http_the_reason_is_named(http: None, monkeypatch: pytest.MonkeyPatch) -> None:
    w.close_policy(monkeypatch)
    one, two = Session.of(w.holder(*w.COSTING)), Session.of(w.holder(*w.COSTING))
    desk = Desk(one.who, two.who)
    desk.renewed()
    rev = desk.ready()
    body = {"valid_until": until(30).isoformat(), "note": "x"}
    two.fail("issueQuoteRevision", body, status=409, reason="QUOTE_RENEWAL_USED", target=rev.pk,
             version=rev.row_version)  # fmt: skip
