"""PHASE_10 / 10.3d: an offer needs an estimate that is still up to date (P10-D13) and an active
customer. SYNTHETIC data only."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext

from platform_core.costing import estimates, p10common, policy, pure, quotes, read
from platform_core.costing.models import Estimate, EstimateLine, QuoteRevision
from platform_core.costing.outdated import Outdated, known_outdated, outdated_kinds
from platform_core.costing.refusals import R10
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import Who
from platform_core.devtools.phase02_engine import holder as role_holder
from platform_core.engine.errors import AleekhanError, ErrorCode
from platform_core.engineering.bom_models import BomRevision
from platform_core.engineering.opc_models import OpcOperation, OpcRevision
from platform_core.engineering.time_models import TimeStandard
from platform_core.material.models import MaterialUomConversion
from platform_core.product_identity.models import Customer, Product, Style, StyleRevision
from platform_core.tests import phase10_world as w
from platform_core.tests import test_phase10_engine_services as engine
from platform_core.tests.phase10_api import Session
from platform_core.tests.test_api_phase10_access import http as http  # pytest fixture

pytestmark = pytest.mark.django_db
D = Decimal
DAY = dt.timedelta(days=1)


@pytest.fixture
def maker() -> Who:
    return w.holder(*w.COSTING)


@pytest.fixture
def checker() -> Who:
    return w.holder(*w.COSTING)


@pytest.fixture(autouse=True)
def no_overhead(monkeypatch: pytest.MonkeyPatch) -> None:
    """The worlds of this file have no overhead rate; the one test that needs it takes the shipped policy."""
    w.close_policy(monkeypatch)


def kinds(est: Estimate) -> list[str]:
    """Also asks for the mark of the list in every world of this file: it never says more than the kinds."""
    est.refresh_from_db()
    fresh = Estimate.objects.get(pk=est.pk)
    found = outdated_kinds(fresh, p10common.today())
    assert found or not known_outdated([fresh], p10common.today()), "the list marks what is up to date"
    return found


def marked(est: Estimate) -> bool:
    return known_outdated([Estimate.objects.get(pk=est.pk)], p10common.today()) == {est.pk}


def refused_kinds(fn: Callable[..., Any], /, *args: Any, **kw: Any) -> list[str]:
    """The kinds in the refusal. It names nothing else."""
    with pytest.raises(AleekhanError) as info:
        fn(*args, **kw)
    exc = info.value
    assert exc.code == ErrorCode.STATE_TRANSITION_NOT_ALLOWED
    assert {e.code for e in exc.errors} == {"ESTIMATE_OUTDATED"}, exc.errors
    assert str(exc).endswith("the estimate is outdated: calculate and review a new one"), str(exc)
    return [e.field.removeprefix("outdated:") for e in exc.errors]


def replace_rate(world: w.World, which: str, amount: str = "20", start: dt.date | None = None) -> None:
    """A newer approved revision of the machine or labour rate or of the material price, from ``start``."""
    by = user()
    more: dict[str, Any] = {}
    row: Any
    start = start or p10common.today()
    old = getattr(world, which)
    f.supersede(old, start)
    if which == "price":
        row = f.price(world.line, no=2, start=start, amount=amount, proposed_by=by, created_by=by)
    else:
        if which == "labour":
            records = [f.pay_record(f.approved_pay_request())]
            more["labour_rate_run"] = f.labour_run(old.card.resource_class, records)
        row = f.rate(old.card, no=2, start=start, amount=amount, by=by, created_by=by, **more)
    f.decide(row)


# ------------------------------------------------------------------------------------------------ the kinds
def test_a_later_day_alone_makes_nothing_outdated(maker: Who) -> None:
    """The estimate is of 2020; the same revisions are in force today. Only its own words count: a revision
    that starts tomorrow, or a proposal, changes nothing yet."""
    world = w.world(wait={"wait_calendar_min": D(30)})
    est = engine.estimated(maker, world)
    assert kinds(est) == []
    replace_rate(world, "machine", "33", p10common.today() + DAY)
    by = user()
    f.price(world.line, no=2, start=p10common.today(), proposed_by=by, created_by=by)
    assert kinds(est) == []
    assert outdated_kinds(est, p10common.today() + DAY) == ["RATE"]


@pytest.mark.parametrize(
    ("which", "amount", "kind"),
    [("machine", "33", "RATE"), ("machine", "20", "RATE"), ("labour", "10", "RATE"),
     ("price", "8", "MATERIAL_PRICE"), ("price", "7", "MATERIAL_PRICE")],
)  # fmt: skip
def test_a_replaced_rate_or_price_counts_whatever_its_amount(
    maker: Who, which: str, amount: str, kind: str
) -> None:
    """Also with the same amount, so the answer says nothing about it. A labour rate is only a rate."""
    world = w.world()
    est = engine.estimated(maker, world)
    replace_rate(world, which, amount)
    assert kinds(est) == [kind]
    assert kinds(engine.estimated(maker, world, as_of=p10common.today())) == []


def test_a_price_after_its_last_valid_day(maker: Who) -> None:
    today, world = p10common.today(), w.world(labour=False)
    est = engine.estimated(maker, world)
    with w.unguarded():
        type(world.price).objects.filter(pk=world.price.pk).update(valid_until=today)
    assert kinds(est) == []
    assert outdated_kinds(est, today + DAY) == ["MATERIAL_PRICE"]


def test_another_overhead_rate(maker: Who, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(policy, "CURRENT", policy.CostPolicy())
    est = engine.estimated(maker, w.world())  # INCOMPLETE without an overhead rate
    assert kinds(est) == []
    last: Any = None
    card = f.rate_card("OVERHEAD", overhead_driver="LABOUR_MINUTE")
    for no, start in ((1, w.D0), (2, p10common.today())):
        by = user()
        if last is not None:
            f.supersede(last, start)
        last = f.decide(f.rate(card, no=no, start=start, amount="4", by=by, created_by=by))
        assert kinds(est) == ["RATE"]
    assert kinds(engine.estimated(maker, w.world(), as_of=p10common.today())) == []


def test_a_newer_bom_and_opc(maker: Who) -> None:
    world = w.world(labour=False)
    est = engine.estimated(maker, world)
    BomRevision.objects.filter(pk=world.bom.pk).update(status="SUPERSEDED")
    assert kinds(est) == ["BOM"]
    OpcRevision.objects.filter(pk=world.opc.pk).update(status="SUPERSEDED")
    assert kinds(est) == ["BOM", "OPC"]


def test_another_time_standard(maker: Who) -> None:
    world = w.world()
    est = engine.estimated(maker, world)
    (op,) = OpcOperation.objects.filter(opc_revision=world.opc, op_kind="MANUAL")
    std = TimeStandard.objects.filter(opc_operation=op)
    std.update(revalidation_required=True, revalidation_reason="synthetic")
    assert kinds(est) == ["TIME_STANDARD"]
    with w.unguarded():
        std.update(revalidation_required=False, revalidation_reason="")
        assert kinds(est) == []
        std.update(status="SUPERSEDED")
    assert "TIME_STANDARD" in kinds(est)


@pytest.mark.parametrize(
    ("old", "new"), [("100", "200"), ("0.0008", "0.00080004"), ("0.000001", "0.00000104")]
)
def test_another_unit_conversion(maker: Who, old: str, new: str) -> None:
    """The price is per small unit; the approved factor is replaced. REV-1321: also when the 6 stored decimals
    of the quantity stay the same."""
    world = w.world(labour=False)
    small = f4.uom("AREA")
    with w.unguarded():
        type(world.price).objects.filter(pk=world.price.pk).update(uom=small)

    def factor(value: str) -> MaterialUomConversion:
        row = MaterialUomConversion.objects.create(
            from_uom=world.line.qty_uom, to_uom=small, factor=D(value), basis_note="synthetic",
            created_by=user(),
        )  # fmt: skip
        MaterialUomConversion.objects.filter(pk=row.pk).update(
            status="APPROVED", decided_by=user(), decided_at=dt.datetime.now(dt.UTC)
        )
        return row

    missing = engine.estimated(maker, world)
    first = factor(old)
    est = engine.estimated(maker, world)
    assert (missing.completeness, est.completeness) == ("INCOMPLETE", "COMPLETE")
    assert (kinds(missing), kinds(est)) == (["UNIT_CONVERSION"], [])
    with w.unguarded():
        MaterialUomConversion.objects.filter(pk=first.pk).update(factor=D(new))
    assert kinds(est) == ["UNIT_CONVERSION"] and not marked(est)  # not known without a calculation


@pytest.mark.parametrize("which", ["machine", "price"])
def test_an_amount_above_the_technical_limit_is_missing_then_and_today(maker: Who, which: str) -> None:
    """REV-1324. Such a row is older than the limit; the engine takes none."""
    world = w.world(labour=False)
    row = getattr(world, which)
    with w.unguarded():
        type(row).objects.filter(pk=row.pk).update(amount_rial=pure.MAX_AMOUNT + 1)
    est = engine.estimated(maker, world)
    assert est.completeness == "INCOMPLETE" and kinds(est) == []
    replace_rate(world, which)
    assert kinds(est) == ["RATE" if which == "machine" else "MATERIAL_PRICE"]


@pytest.mark.parametrize("what", ["revision", "style", "product"])
def test_a_style_that_is_not_active_any_more(maker: Who, what: str) -> None:
    est = engine.estimated(maker, w.world(labour=False))
    style = est.style_revision.style
    with w.unguarded():
        if what == "revision":
            StyleRevision.objects.filter(pk=est.style_revision_id).update(status="SUPERSEDED")
        elif what == "style":
            Style.objects.filter(pk=style.pk).update(status="RETIRED")
        else:
            Product.objects.filter(pk=style.product_id).update(status="RETIRED")
    assert kinds(est) == ["STYLE_REVISION"]


def test_another_calculation_rule(maker: Who, monkeypatch: pytest.MonkeyPatch) -> None:
    est = engine.estimated(maker, w.world(labour=False))
    monkeypatch.setattr(policy, "RULE_VERSION", "p10-standard-cost-99")
    assert kinds(est) == ["CALCULATION_RULE"]


def test_an_estimate_of_a_future_day_is_compared_with_that_day(maker: Who) -> None:
    world, today = w.world(labour=False), p10common.today()
    replace_rate(world, "machine", "33", today + DAY)
    est = engine.estimated(maker, world, as_of=today + 2 * DAY)
    assert outdated_kinds(est, today) == outdated_kinds(est, today + 3 * DAY) == []


@pytest.mark.parametrize(
    "what", ["rate", "rate_ended", "price", "expired", "bom", "opc", "style", "standard", "flagged", "rule"]
)
def test_the_list_marks_what_is_outdated_for_certain(
    maker: Who, monkeypatch: pytest.MonkeyPatch, what: str
) -> None:
    """REV-1374, one of two estimates each time. What only a calculation finds has no mark."""
    today, world = p10common.today(), w.world()
    est, other = engine.estimated(maker, world), engine.estimated(maker, w.world())
    (op,) = OpcOperation.objects.filter(opc_revision=world.opc, op_kind="MANUAL")
    standard = TimeStandard.objects.filter(opc_operation=op)
    assert not marked(est)
    if what in ("rate", "price"):
        replace_rate(world, "machine" if what == "rate" else what)
    with w.unguarded():
        if what == "rate_ended":
            type(world.machine).objects.filter(pk=world.machine.pk).update(
                status="SUPERSEDED", effective_to=today
            )
        elif what == "expired":
            type(world.price).objects.filter(pk=world.price.pk).update(valid_until=today - DAY)
        elif what in ("bom", "opc"):
            row: Any = getattr(world, what)
            type(row).objects.filter(pk=row.pk).update(status="SUPERSEDED")
        elif what == "style":
            Style.objects.filter(pk=est.style_revision.style_id).update(status="RETIRED")
        elif what == "standard":
            standard.update(status="SUPERSEDED")
        elif what == "flagged":
            standard.update(revalidation_required=True, revalidation_reason="synthetic")
    if what == "rule":
        monkeypatch.setattr(policy, "RULE_VERSION", "p10-standard-cost-99")
        assert known_outdated([est, other], today) == {est.pk, other.pk}
    else:
        assert known_outdated([est, other], today) == {est.pk}
        assert kinds(other) == []
    assert kinds(est)
    if what in ("expired", "flagged"):  # an estimate that was made so is as good as a new one
        again = engine.estimated(maker, world, as_of=today)
        assert again.completeness == "INCOMPLETE" and kinds(again) == [] and not marked(again)


def test_future_days_cost_no_more_queries_and_each_is_compared_with_its_own_day(maker: Who) -> None:
    """REV-1401."""
    today, world = p10common.today(), w.world()
    days = [today - DAY, *(today + n * DAY for n in (1, 2, 5, 6, 30))]
    rows = [engine.estimated(maker, world, as_of=day) for day in days]
    with w.unguarded():
        type(world.price).objects.filter(pk=world.price.pk).update(valid_until=today + 5 * DAY)
    counts = []
    for some in (rows[:1], rows[:2], rows):
        with CaptureQueriesContext(connection) as q:
            got = known_outdated(some, today)
        counts.append(len(q))
        assert got == {e.pk for e in some if e.as_of > today + 5 * DAY}
    assert counts == [3, 3, 3]
    assert [marked(e) for e in rows] == [bool(kinds(e)) for e in rows]


# ------------------------------------------------------------------------------------------------ the steps
def test_every_step_refuses_an_outdated_estimate_and_issue_decides(maker: Who, checker: Who) -> None:
    """The replacement comes before each step in turn; what was done before it stays as it is."""
    for step in ("estimate", "draft", "review", "issue"):
        world = w.world(labour=False)
        est = engine.estimated(maker, world)
        if step == "estimate":
            replace_rate(world, "machine")
            assert refused_kinds(
                estimates.review_estimate, checker.caller, est.pk, note="x",
                expected_version=est.row_version,
            ) == ["RATE"]  # fmt: skip
            assert read.get_estimate(maker.caller, est.pk)["status"] == "CALCULATED"
            continue
        est = estimates.review_estimate(checker.caller, est.pk, note="x", expected_version=est.row_version)
        if step == "draft":
            replace_rate(world, "price")
            assert refused_kinds(engine.offer, maker, est) == ["MATERIAL_PRICE"]
            assert not QuoteRevision.objects.filter(estimate=est).exists()
            continue
        _q, rev = engine.offer(maker, est)
        if step == "issue":
            rev = engine.review(checker, rev)
        BomRevision.objects.filter(pk=world.bom.pk).update(status="SUPERSEDED")
        replace_rate(world, "machine")
        act = engine.review if step == "review" else engine.issue
        assert refused_kinds(act, checker, rev) == ["BOM", "RATE"]
        rev.refresh_from_db()
        assert rev.status == ("DRAFT" if step == "review" else "REVIEWED")


def test_an_issued_offer_stays_and_is_renewed_only_while_nothing_changed(maker: Who, checker: Who) -> None:
    """With REV-1084: a valid offer is renewed on the same estimate, until something in it is replaced."""
    world = w.world(labour=False)
    est = engine.reviewed(maker, checker, world)
    q, rev = engine.offer(maker, est)
    first = engine.issue(checker, engine.review(checker, rev))
    second = engine.issue(checker, engine.review(checker, engine.again(maker, q, est)))
    first.refresh_from_db()
    assert (first.status, second.status) == ("REVISED", "ISSUED")
    before = QuoteRevision.objects.filter(pk=second.pk).values().get()
    replace_rate(world, "machine")
    assert refused_kinds(engine.again, maker, q, est) == ["RATE"]
    assert QuoteRevision.objects.filter(pk=second.pk).values().get() == before
    fresh = engine.reviewed(maker, checker, world, as_of=p10common.today())
    assert engine.issue(checker, engine.review(checker, engine.again(maker, q, fresh))).status == "ISSUED"


def test_after_the_end_of_an_offer_the_validity_is_named_first(maker: Who, checker: Who) -> None:
    """P10-D10 needs a later estimate also when nothing has changed; with a change it still says so."""
    world = w.world(labour=False)
    est = engine.reviewed(maker, checker, world)
    q, rev = engine.offer(maker, est)
    engine.ended_yesterday(engine.issue(checker, engine.review(checker, rev)))
    engine.refused(R10.QUOTE_EXPIRED, engine.again, maker, q, est)
    replace_rate(world, "machine")
    engine.refused(R10.QUOTE_EXPIRED, engine.again, maker, q, est)


def test_no_offer_for_a_customer_who_is_not_active(maker: Who, checker: Who) -> None:
    """As for orders (PHASE_02). The offer issued before stays valid and can be withdrawn."""
    est = engine.reviewed(maker, checker, w.world(labour=False))
    q, rev = engine.offer(maker, est)
    issued = engine.issue(checker, engine.review(checker, rev))
    ready = engine.review(checker, engine.again(maker, q, est))
    draft = engine.again(maker, q, est)
    customer = Customer.objects.filter(pk=q.customer_id)
    customer.update(status="INACTIVE")
    for call in (
        lambda: engine.offer(maker, est, customer_id=q.customer_id),
        lambda: engine.again(maker, q, est),
        lambda: engine.review(checker, draft),
        lambda: engine.issue(checker, ready),
    ):
        exc = engine.refused(R10.MASTER_NOT_ACTIVE, call)
        assert (exc.code, exc.errors[0].field) == (ErrorCode.STATE_TRANSITION_NOT_ALLOWED, "customer_id")
    issued.refresh_from_db()
    assert issued.status == "ISSUED"
    assert (
        quotes.withdraw_quote_revision(
            checker.caller, issued.pk, reason="x", expected_version=issued.row_version
        ).status
        == "WITHDRAWN"
    )
    customer.update(status="ACTIVE")
    ready.refresh_from_db()
    assert engine.issue(checker, ready).status == "ISSUED"


# ------------------------------------------------------------------------------------------------ over HTTP
def test_the_warning_is_in_the_opened_estimate_only_and_tells_no_amount(http: None) -> None:
    """The commercial role sees the kinds and no figure. A hidden labour rate is just a rate."""
    one, two = Session.of(w.holder(*w.COSTING)), Session.of(role_holder("owner_admin"))
    blind = Session.of(w.holder(*w.BLIND))
    world = w.world()  # one person behind the labour rate: hidden, so the owner reviews it (P10-D16)
    made = one.do("createEstimate", world.body)
    assert "outdated_kinds" not in made
    assert one.ask("getEstimate", target=made["id"])["outdated_kinds"] == []
    assert [e["known_outdated"] for e in one.ask("listEstimates")["items"]] == [False]
    with transaction.atomic():
        replace_rate(world, "labour", "987654.4321")
    for who in (one, blind):
        shown = who.ask("getEstimate", target=made["id"])
        assert shown["outdated_kinds"] == ["RATE"]
        assert not {"lines", "total_amount_rial", "unit_cost_rial"} & set(shown)
        (listed,) = who.ask("listEstimates")["items"]
        assert "outdated_kinds" not in listed and listed["known_outdated"] is True
    got = two.fail("reviewEstimate", {"note": "x"}, status=409, reason="ESTIMATE_OUTDATED",
                   target=made["id"], version=made["row_version"])  # fmt: skip
    text = str(got)
    assert "outdated:RATE" in text and "LABOUR" not in text and "987654" not in text


def test_the_kinds_are_those_of_the_contract_and_a_line_is_needed_for_none() -> None:
    from platform_core.tests import test_api_contract_planned_phase10 as contract

    assert contract.planned()["components"]["schemas"]["OutdatedKind"]["enum"] == [k.value for k in Outdated]
    assert not EstimateLine.objects.exists()
