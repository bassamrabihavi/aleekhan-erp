"""PHASE_10 / 10.3 costing concurrency on PostgreSQL: the second call runs on its own connection, is proven to
WAIT for the first (audit chain lock) and then decides on the committed result: one approval, one issued
revision, one estimate per key, never a 500. SYNTHETIC data only."""

from __future__ import annotations

import datetime as dt
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from django.db import connections

from platform_core.costing import commands, estimates, p10common, quotes, rates
from platform_core.costing.models import Estimate, EstimateLine, QuoteRevision, RateRevision
from platform_core.costing.refusals import R10
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.phase02_engine import Who
from platform_core.engine.errors import AleekhanError, ErrorCode, VersionConflict
from platform_core.product_identity import master
from platform_core.tests import phase06_world
from platform_core.tests import phase10_world as w
from platform_core.tests.test_phase05_db_races import _second_session_waits_for_first

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def people(audit_cleanup: None, monkeypatch: pytest.MonkeyPatch) -> tuple[Who, Who, Who]:
    phase06_world.catalogue()
    w.close_policy(monkeypatch)
    return w.holder(*w.COSTING), w.holder(*w.COSTING), w.holder(*w.COSTING)


def _refused(result: Any, reason: R10) -> None:
    assert isinstance(result, AleekhanError), result
    assert reason.value in [e.code for e in result.errors], (result.code, result.errors)


def _approve(who: Who, rev: RateRevision) -> RateRevision:
    return rates.decide_rate(
        who.caller, rev.pk, decision="APPROVE", note="x", expected_version=rev.row_version
    )


def _proposed(who: Who, card: Any, start: str) -> RateRevision:
    return rates.propose_rate(who.caller, card.pk, amount_rial="5", effective_from=start, reason="x")


def test_one_rate_is_approved_once(people: tuple[Who, Who, Who]) -> None:
    maker, a, b = people
    rev = _proposed(maker, f.rate_card("MACHINE"), "2020-01-01")
    result = _second_session_waits_for_first(lambda: _approve(b, rev), lambda: _approve(a, rev))
    assert isinstance(result, VersionConflict), result
    rev.refresh_from_db()
    assert (rev.status, rev.decided_by_id) == ("APPROVED", a.pk)


@pytest.mark.parametrize("later", [True, False])
def test_two_rates_of_one_card_never_overlap(people: tuple[Who, Who, Who], later: bool) -> None:
    maker, a, b = people
    card = f.rate_card("MACHINE")
    one, two = _proposed(maker, card, "2020-01-01"), _proposed(maker, card, "2020-02-01")
    first, second = (one, two) if later else (two, one)
    result = _second_session_waits_for_first(lambda: _approve(b, second), lambda: _approve(a, first))
    one.refresh_from_db()
    two.refresh_from_db()
    if later:
        assert isinstance(result, RateRevision), result
        assert (one.status, one.effective_to) == ("SUPERSEDED", dt.date(2020, 2, 1))
    else:
        _refused(result, R10.RATE_PERIOD_OVERLAP)
        assert one.status == "PROPOSED"
    assert (two.status, two.effective_to) == ("APPROVED", None)


def _reviewed(people: tuple[Who, Who, Who], revisions: int) -> list[QuoteRevision]:
    maker, a, _b = people
    est = estimates.create_estimate(maker.caller, **w.world(labour=False).body)
    estimates.review_estimate(a.caller, est.pk, note="x", expected_version=est.row_version)
    body: dict[str, Any] = {"estimate_id": est.pk, "unit_price_rial": "100", "margin_basis": "x"}
    q = quotes.create_quote(maker.caller, customer_id=f2.customer().pk, **body)
    for _ in range(revisions - 1):
        q.refresh_from_db()
        quotes.revise_quote(maker.caller, q.pk, expected_version=q.row_version, **body)
    return [
        quotes.review_quote_revision(a.caller, r.pk, note="x", expected_version=r.row_version)
        for r in QuoteRevision.objects.filter(quote=q).order_by("revision_no")
    ]


def _issue(who: Who, rev: QuoteRevision) -> QuoteRevision:
    return quotes.issue_quote_revision(
        who.caller, rev.pk, valid_until=w.FAR, note="x", expected_version=rev.row_version
    )


def test_one_revision_is_issued_once(people: tuple[Who, Who, Who]) -> None:
    _maker, a, b = people
    (rev,) = _reviewed(people, 1)
    result = _second_session_waits_for_first(lambda: _issue(b, rev), lambda: _issue(a, rev))
    assert isinstance(result, VersionConflict), result
    rev.refresh_from_db()
    assert (rev.status, rev.issued_by_id) == ("ISSUED", a.pk)


@pytest.mark.parametrize("newer_second", [True, False])
def test_two_revisions_issued_together_leave_one_issued(
    people: tuple[Who, Who, Who], newer_second: bool
) -> None:
    _maker, a, b = people
    one, two = _reviewed(people, 2)
    first, second = (one, two) if newer_second else (two, one)
    result = _second_session_waits_for_first(lambda: _issue(b, second), lambda: _issue(a, first))
    one.refresh_from_db()
    two.refresh_from_db()
    if newer_second:
        assert isinstance(result, QuoteRevision), result
        assert (one.status, two.status) == ("REVISED", "ISSUED")
    else:
        _refused(result, R10.STATE_NOT_ALLOWED)
        assert (one.status, two.status) == ("REVIEWED", "ISSUED")


def test_an_issue_waits_for_a_rate_that_is_being_approved_and_is_refused(
    people: tuple[Who, Who, Who],
) -> None:
    """P10-D13: the offer is judged on the committed rate, not on the one from before the wait."""
    maker, a, b = people
    (rev,) = _reviewed(people, 1)
    line = EstimateLine.objects.filter(estimate=rev.estimate, component="MACHINE").get()
    assert line.rate_revision is not None
    newer = _proposed(maker, line.rate_revision.card, p10common.today().isoformat())
    result = _second_session_waits_for_first(lambda: _issue(b, rev), lambda: _approve(a, newer))
    _refused(result, R10.ESTIMATE_OUTDATED)
    rev.refresh_from_db()
    assert rev.status == "REVIEWED"


@pytest.mark.parametrize("what", ["customer", "style"])
def test_an_issue_waits_for_a_customer_or_style_that_is_being_closed_and_is_refused(
    people: tuple[Who, Who, Who], what: str
) -> None:
    """REV-1325, by the use cases of PHASE_02."""
    _maker, _a, b = people
    (rev,) = _reviewed(people, 1)
    admin = w.holder(master.CUSTOMER_MANAGE, master.PRODUCT_MANAGE)
    close: dict[str, Any] = {"reason": "synthetic"}

    def first() -> None:
        if what == "customer":
            c = rev.quote.customer
            master.update_customer(
                admin.caller, c.pk, status="INACTIVE", expected_version=c.row_version, **close
            )
        else:
            s = rev.estimate.style_revision.style
            master.set_style_status(
                admin.caller, s.pk, status="RETIRED", expected_version=s.row_version, **close
            )

    result = _second_session_waits_for_first(lambda: _issue(b, rev), first)
    _refused(result, R10.MASTER_NOT_ACTIVE if what == "customer" else R10.ESTIMATE_OUTDATED)
    rev.refresh_from_db()
    assert rev.status == "REVIEWED"


def test_an_estimate_waits_for_the_rate_that_is_being_approved(people: tuple[Who, Who, Who]) -> None:
    """Whichever commits first, no estimate keeps a rate that no longer covers its day."""
    maker, a, _b = people
    world = w.world(labour=False)
    rev = _proposed(maker, world.machine.card, w.AS_OF.isoformat())
    result = _second_session_waits_for_first(
        lambda: estimates.create_estimate(maker.caller, **world.body), lambda: _approve(a, rev)
    )
    used = (
        EstimateLine.objects.filter(estimate=result)
        .exclude(rate_revision=None)
        .values_list("rate_revision_id", flat=True)
    )
    assert set(used) == {rev.pk}


def test_the_same_request_sent_twice_at_once_makes_one_estimate(people: tuple[Who, Who, Who]) -> None:
    maker, _a, _b = people
    body, key = w.world(labour=False).body, uuid.uuid4()
    start = threading.Barrier(2)

    def send(_n: int) -> Any:
        try:
            start.wait(timeout=20)
            return commands.run(maker.caller, key=key, operation="createEstimate", body=body)
        except AleekhanError as exc:  # the first one is still running
            return exc
        finally:
            connections.close_all()

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(send, range(2)))
    done = [r for r in results if not isinstance(r, AleekhanError)]
    assert all(r.code == ErrorCode.IDEMPOTENCY_IN_PROGRESS for r in results if isinstance(r, AleekhanError))
    assert [r.replayed for r in done].count(False) == 1
    assert len({r.response.body["id"] for r in done}) == 1 == Estimate.objects.count()
