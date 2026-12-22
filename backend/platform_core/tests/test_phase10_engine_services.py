"""PHASE_10 / 10.3 costing use cases on PostgreSQL: permission, field filtering, maker-checker, periods,
estimates, the life of a quote, audit and outbox without amounts, idempotent replay. SYNTHETIC data only."""

from __future__ import annotations

import datetime as dt
import functools
import json
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import jsonschema  # type: ignore[import-untyped]
import pytest
from django.db import connection

from platform_core.costing import commands, estimates, p10common, policy, quotes, rates, read
from platform_core.costing.models import (
    Estimate,
    EstimateLine,
    MaterialPriceRevision,
    Quote,
    QuoteRevision,
    RateCard,
    RateRevision,
)
from platform_core.costing.refusals import R10
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.engine_fixtures import caller
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import Who
from platform_core.engine.errors import AccessDenied, AleekhanError, ErrorCode, MfaRequired, VersionConflict
from platform_core.engine.events import CATALOGUE
from platform_core.engine.redaction import REDACTED
from platform_core.engineering.bom_models import BomRevision
from platform_core.hr.models import LabourRateRun, PayAccessLog
from platform_core.models import AuditEvent, IdempotencyRecord, OutboxEvent
from platform_core.tests import phase10_world as w
from platform_core.tests import test_api_contract_planned_phase10 as contract

pytestmark = pytest.mark.django_db
D = Decimal
SECRET = "synthetic secret 987654"  # a typed text that must not leave its column


@pytest.fixture
def maker() -> Who:
    return w.holder(*w.COSTING)


@pytest.fixture
def checker() -> Who:
    return w.holder(*w.COSTING)


@pytest.fixture
def paid() -> Who:
    return w.holder(*w.COSTING, w.PAYROLL)


@pytest.fixture
def complete(monkeypatch: pytest.MonkeyPatch) -> None:
    w.close_policy(monkeypatch)


def refused(reason: R10, fn: Callable[..., Any], *args: Any, **kw: Any) -> AleekhanError:
    with pytest.raises(AleekhanError) as info:
        fn(*args, **kw)
    assert reason.value in [e.code for e in info.value.errors], (info.value.code, info.value.errors)
    return info.value


def estimated(who: Who, world: w.World, **over: Any) -> Estimate:
    return estimates.create_estimate(who.caller, **{**world.body, **over})


def reviewed(maker: Who, checker: Who, world: w.World, **over: Any) -> Estimate:
    est = estimated(maker, world, **over)
    return estimates.review_estimate(checker.caller, est.pk, note=SECRET, expected_version=est.row_version)


def offer(who: Who, est: Estimate, price: str = "100", **over: Any) -> tuple[Quote, QuoteRevision]:
    q = quotes.create_quote(
        who.caller,
        **{
            "customer_id": f2.customer().pk,
            "estimate_id": est.pk,
            "unit_price_rial": price,
            "margin_basis": SECRET,
            **over,
        },
    )
    return q, QuoteRevision.objects.get(quote=q)


def review(who: Who, rev: QuoteRevision) -> QuoteRevision:
    return quotes.review_quote_revision(who.caller, rev.pk, note=SECRET, expected_version=rev.row_version)


def issue(who: Who, rev: QuoteRevision, until: Any = w.FAR) -> QuoteRevision:
    return quotes.issue_quote_revision(
        who.caller, rev.pk, valid_until=until, note=SECRET, expected_version=rev.row_version
    )


# ------------------------------------------------------------------------------------------------ permission
def test_the_test_permissions_are_those_of_the_contract() -> None:
    for _path, _method, op in contract._operations():
        name = op["x-aleekhan-permission"]
        if name in w.PERMISSIONS:
            assert op.get("x-aleekhan-mfa-step-up", False) is w.PERMISSIONS[name], name


def test_without_the_permission_every_use_case_is_403_and_nothing_is_written() -> None:
    nobody = w.holder().caller
    pk = uuid.uuid4()
    v: dict[str, Any] = {"expected_version": 1}
    note: dict[str, Any] = {"note": "x", **v}
    rev: dict[str, Any] = {"estimate_id": pk, "unit_price_rial": "1", "margin_basis": "x"}
    calls: list[Callable[[], Any]] = [
        lambda: rates.create_rate_card(nobody, code="A", name_fa="x", kind="MACHINE"),
        lambda: rates.create_labour_rate_run(nobody, resource_class_id=pk, as_of="2020-01-01"),
        lambda: rates.propose_rate(nobody, pk, effective_from="2020-01-01", reason="x"),
        lambda: rates.propose_material_price(
            nobody,
            material_id=pk, uom_id="X", basis="AGREED_STANDARD", amount_rial="1",
            effective_from="2020-01-01", reason="x",
        ),
        lambda: rates.decide_rate(nobody, pk, decision="APPROVE", **note),
        lambda: rates.decide_material_price(nobody, pk, decision="APPROVE", **note),
        lambda: estimates.create_estimate(
            nobody,
            style_revision_id=pk, bom_revision_id=pk, opc_revision_id=pk, quantity="1", as_of="2020-01-01",
        ),
        lambda: estimates.review_estimate(nobody, pk, **note),
        lambda: quotes.create_quote(nobody, customer_id=pk, **rev),
        lambda: quotes.revise_quote(nobody, pk, **rev, **v),
        lambda: quotes.review_quote_revision(nobody, pk, **note),
        lambda: quotes.issue_quote_revision(nobody, pk, valid_until="2099-01-01", **note),
        lambda: quotes.withdraw_quote_revision(nobody, pk, **note),
        lambda: read.list_rate_cards(nobody),
        lambda: read.list_rate_revisions(nobody, pk),
        lambda: read.list_material_prices(nobody),
        lambda: read.get_estimate(nobody, pk),
        lambda: read.list_estimates(nobody),
        lambda: read.get_quote(nobody, pk),
        lambda: read.list_quotes(nobody),
    ]  # fmt: skip
    before = AuditEvent.objects.count(), OutboxEvent.objects.count()
    for call in calls:
        with pytest.raises(AccessDenied):
            call()
    assert (AuditEvent.objects.count(), OutboxEvent.objects.count()) == before


def test_an_unknown_id_is_404_and_a_stale_version_412(maker: Who, checker: Who) -> None:
    for fn in (read.get_estimate, read.get_quote, read.list_rate_revisions):
        with pytest.raises(AleekhanError) as info:
            fn(maker.caller, uuid.uuid4())
        assert info.value.code == ErrorCode.NOT_FOUND
    est = estimated(maker, w.world(labour=False))
    with pytest.raises(VersionConflict):
        estimates.review_estimate(checker.caller, est.pk, note="x", expected_version=est.row_version + 1)


def test_deciding_and_issuing_need_a_fresh_mfa(maker: Who, checker: Who, complete: None) -> None:
    old = caller(checker.user, mfa=False)
    card = f.rate_card("MACHINE")
    rate = rates.propose_rate(maker.caller, card.pk, amount_rial="1", effective_from="2020-01-01", reason="x")
    note: dict[str, Any] = {"note": "x", "expected_version": rate.row_version}
    with pytest.raises(MfaRequired):
        rates.decide_rate(old, rate.pk, decision="APPROVE", **note)
    _q, rev = offer(maker, reviewed(maker, checker, w.world(labour=False)))
    rev = review(checker, rev)
    with pytest.raises(MfaRequired):
        issue(Who(checker.user, old), rev)


# ------------------------------------------------------------------------------------------------ rates
def test_a_card_has_the_class_of_its_kind(maker: Who) -> None:
    tool, skill = f5.resource_class("MACHINE_CLASS"), f5.resource_class("SKILL")
    new = functools.partial(rates.create_rate_card, maker.caller, name_fa="کارت ساختگی")
    card = new(code="SYN-C1", kind="MACHINE", resource_class_id=str(tool.pk))
    assert (card.rate_unit, card.created_by_id) == ("PER_MACHINE_MINUTE", maker.pk)
    assert new(code="SYN-C2", kind="LABOUR", resource_class_id=skill.pk).rate_unit == "PER_PERSON_MINUTE"
    refused(R10.RATE_CLASS_MISMATCH, new, code="SYN-C3", kind="LABOUR", resource_class_id=tool.pk)
    refused(R10.REQUIRED, new, code="SYN-C3", kind="LABOUR")
    refused(
        R10.CARD_ALREADY_EXISTS,
        new,
        code="SYN-C1",
        kind="MACHINE",
        resource_class_id=f5.resource_class("MACHINE_CLASS").pk,
    )
    closed = refused(
        R10.COSTING_METHOD_NOT_APPROVED, new, code="SYN-C4", kind="OVERHEAD", overhead_driver="x"
    )
    assert closed.code == ErrorCode.RULE_NOT_APPROVED


def test_a_labour_rate_is_never_typed_and_no_run_can_be_made(maker: Who) -> None:
    card = f.rate_card("LABOUR")
    new = functools.partial(
        rates.propose_rate, maker.caller, card.pk, effective_from="2020-01-01", reason="x"
    )
    refused(R10.INVALID, new, amount_rial="5")
    run = f.labour_run(card.resource_class)
    assert (
        refused(R10.COSTING_METHOD_NOT_APPROVED, new, labour_rate_run_id=run.pk).code == "RULE_NOT_APPROVED"
    )
    hr = w.holder("hr.labour_rate.run")
    before = LabourRateRun.objects.count()
    exc = refused(
        R10.COSTING_METHOD_NOT_APPROVED, rates.create_labour_rate_run, hr.caller,
        resource_class_id=card.resource_class_id, as_of="2020-01-01",
    )  # fmt: skip
    assert exc.code == ErrorCode.RULE_NOT_APPROVED
    assert LabourRateRun.objects.count() == before and not RateRevision.objects.filter(card=card).exists()


def _propose_rate(who: Who, card: RateCard, start: str, amount: str = "5") -> RateRevision:
    return rates.propose_rate(who.caller, card.pk, amount_rial=amount, effective_from=start, reason=SECRET)


def _decide(who: Who, rev: RateRevision, decision: str = "APPROVE") -> RateRevision:
    return rates.decide_rate(
        who.caller, rev.pk, decision=decision, note=SECRET, expected_version=rev.row_version
    )


def test_approving_a_rate_ends_the_one_before_on_its_start_date(maker: Who, checker: Who) -> None:
    card = f.rate_card("MACHINE")
    first = _decide(checker, _propose_rate(maker, card, "2020-01-01"))
    second = _decide(checker, _propose_rate(maker, card, "2020-03-01", "6"))
    first.refresh_from_db()
    assert (first.status, first.effective_to) == ("SUPERSEDED", dt.date(2020, 3, 1))
    assert (second.status, second.effective_to, second.revision_no) == ("APPROVED", None, 2)
    assert first.amount_rial == D(5)  # history keeps its amount
    for start in ("2020-02-01", "2020-03-01"):  # on or before the start of a decided revision
        refused(R10.RATE_PERIOD_OVERLAP, _decide, checker, _propose_rate(maker, card, start))
    third = _decide(checker, _propose_rate(maker, card, "2020-04-01"), "REJECT")
    second.refresh_from_db()
    assert (third.status, second.status) == ("REJECTED", "APPROVED")
    refused(R10.STATE_NOT_ALLOWED, _decide, checker, third)
    f.flush_deferred()


def test_a_rate_that_an_estimate_used_is_not_cut_behind_it(maker: Who, checker: Who) -> None:
    world = w.world(labour=False)
    estimated(maker, world)  # as of 2020-02-01
    late = _propose_rate(maker, world.machine.card, "2020-01-15")
    refused(R10.PERIOD_ALREADY_USED, _decide, checker, late)
    world.machine.refresh_from_db()
    assert world.machine.status == "APPROVED"
    _decide(checker, _propose_rate(maker, world.machine.card, "2020-02-02"))
    f.flush_deferred()


def test_a_material_price_is_proposed_and_decided_per_unit_and_basis(maker: Who, checker: Who) -> None:
    unit = f4.uom("AREA")
    material = f4.material(unit)

    def propose(start: str, **over: Any) -> MaterialPriceRevision:
        data = {"uom_id": unit.pk, "basis": "AGREED_STANDARD", "amount_rial": "7.25", "reason": SECRET}
        return rates.propose_material_price(
            maker.caller, material_id=material.pk, effective_from=start, **{**data, **over}
        )

    def decide(row: MaterialPriceRevision) -> MaterialPriceRevision:
        return rates.decide_material_price(
            checker.caller, row.pk, decision="APPROVE", note=SECRET, expected_version=row.row_version
        )

    first = decide(propose("2020-01-01", valid_until="2020-06-01"))
    second = decide(propose("2020-02-01"))
    first.refresh_from_db()
    assert (first.status, first.effective_to, second.revision_no) == ("SUPERSEDED", dt.date(2020, 2, 1), 2)
    refused(R10.PRICE_PERIOD_OVERLAP, decide, propose("2020-01-15"))
    refused(R10.INVALID, propose, "2020-05-01", valid_until="2020-04-01")
    refused(R10.INVALID, propose, "2020-05-01", amount_rial=1.5)
    refused(R10.INVALID, propose, "2020-05-01", amount_rial="-1")
    refused(R10.INVALID, propose, "2020-05-01", uom_id="NO_SUCH")
    refused(R10.INVALID, propose, "2020-05-01", basis="GUESS")
    f.flush_deferred()


def test_the_maker_never_decides_whether_proposer_or_writer(maker: Who, checker: Who, complete: None) -> None:
    card = f.rate_card("MACHINE")
    refused(R10.APPROVER_IS_MAKER, _decide, maker, _propose_rate(maker, card, "2020-01-01"))
    # written by the checker for somebody else, and the reverse
    for by, writer in ((maker.user, checker.user), (checker.user, maker.user)):
        row = f.rate(card, no=RateRevision.objects.filter(card=card).count() + 1, by=by, created_by=writer)
        row.refresh_from_db()
        assert refused(R10.APPROVER_IS_MAKER, _decide, checker, row).code == "SELF_APPROVAL_FORBIDDEN"
    world = w.world(labour=False)
    price = f.price(world.line, no=2, start=w.FAR, proposed_by=user(), created_by=checker.user)
    price.refresh_from_db()
    refused(
        R10.APPROVER_IS_MAKER, rates.decide_material_price, checker.caller, price.pk,
        decision="REJECT", note="x", expected_version=price.row_version,
    )  # fmt: skip
    refused(R10.APPROVER_IS_MAKER, reviewed, maker, maker, world)
    _q, rev = offer(maker, reviewed(maker, checker, world))
    refused(R10.APPROVER_IS_MAKER, review, maker, rev)
    rev = review(checker, rev)
    refused(R10.APPROVER_IS_MAKER, issue, maker, rev)


# ------------------------------------------------------------------------------------------------ estimates
def test_golden_estimate_is_stored_with_its_sources(maker: Who, paid: Who, complete: None) -> None:
    world = w.world()
    assert world.labour is not None
    est = estimated(maker, world)
    assert (est.status, est.completeness, est.total_amount_rial) == ("CALCULATED", "COMPLETE", D("216.8"))
    rows = EstimateLine.objects.filter(estimate=est).order_by("line_no")
    assert [(r.component, r.input_qty, r.amount_rial) for r in rows] == [
        ("MATERIAL", D("9.9"), D("69.3")),
        ("LABOUR", D("3.75"), D("37.5")),
        ("MACHINE", D("1.5"), D("30")),
        ("SETUP_MACHINE", D(4), D("80")),
    ]
    assert [r.price_revision_id or r.rate_revision_id for r in rows] == [
        world.price.pk, world.labour.pk, world.machine.pk, world.machine.pk,
    ]  # fmt: skip
    f.flush_deferred()
    shown = read.get_estimate(paid.caller, est.pk)
    assert (shown["total_amount_rial"], shown["unit_cost_rial"]) == ("216.8", "72.2667")
    again = estimated(maker, world)
    assert again.input_hash == est.input_hash and again.pk != est.pk


def test_with_the_shipped_policy_an_estimate_is_incomplete_and_cannot_be_reviewed(
    maker: Who, checker: Who, paid: Who
) -> None:
    est = estimated(maker, w.world())
    assert (est.completeness, est.total_amount_rial) == ("INCOMPLETE", None)
    refused(
        R10.ESTIMATE_INCOMPLETE, estimates.review_estimate, checker.caller, est.pk,
        note="x", expected_version=est.row_version,
    )  # fmt: skip
    shown = read.get_estimate(paid.caller, est.pk)
    assert shown["total_amount_rial"] is None and shown["unit_cost_rial"] is None
    named = {ln["component"] for ln in shown["lines"] if ln["problem"] == "COMPONENT_POLICY_MISSING"}
    assert named == {"SETUP_MACHINE", "OVERHEAD", "TOOLING", "PACKAGING", "FIXED_ORDER"}
    _q, rev = offer(maker, est)
    assert rev.margin_amount_rial is None
    refused(R10.ESTIMATE_INCOMPLETE, review, checker, rev)


def test_an_approved_bom_without_a_line_never_gives_a_complete_estimate(maker: Who, complete: None) -> None:
    """REV-1032: the database guard has no BOM line to look for, so the engine names the missing material."""
    world = w.world(labour=False)
    BomRevision.objects.filter(pk=world.bom.pk).update(status="SUPERSEDED")
    author = user()
    empty = f4.bom_revision(world.bom.style_revision, author, revision_no=2, change_reason="synthetic")
    f4.root(empty)
    f4.decide(BomRevision, empty, author, user())
    est = estimated(maker, world, bom_revision_id=empty.pk)
    assert (est.completeness, est.total_amount_rial) == ("INCOMPLETE", None)
    problems = EstimateLine.objects.filter(estimate=est, component="MATERIAL").values_list(
        "problem", flat=True
    )
    assert list(problems) == ["BOM_INCOMPLETE"]


def test_rates_and_prices_are_those_of_the_day_and_history_stays(
    maker: Who, checker: Who, complete: None
) -> None:
    world = w.world(labour=False)
    before = estimated(maker, world)
    _decide(checker, _propose_rate(maker, world.machine.card, "2020-03-01", "40"))
    assert estimated(maker, world).total_amount_rial == D("179.3")
    assert estimated(maker, world, as_of="2020-03-01").total_amount_rial == D("289.3")  # 69.3 + 60 + 160
    before.refresh_from_db()
    assert before.total_amount_rial == D("179.3")
    early = estimated(maker, world, as_of="2019-12-31")
    problems = EstimateLine.objects.filter(estimate=early).values_list("problem", flat=True)
    assert set(problems) == {"RATE_MISSING", "MATERIAL_PRICE_MISSING"}


def test_an_estimate_names_decided_revisions_of_one_style(maker: Who) -> None:
    a, b = w.world(labour=False), w.world(labour=False)
    refused(R10.INVALID, estimated, maker, a, bom_revision_id=b.bom.pk)
    draft = f4.bom_revision(a.bom.style_revision, user(), revision_no=2, change_reason="synthetic")
    refused(R10.INVALID, estimated, maker, a, bom_revision_id=draft.pk)
    for quantity in ("0", "-1", 1.5, "1e3", None):
        with pytest.raises(AleekhanError):
            estimated(maker, a, quantity=quantity)


# ------------------------------------------------------------------------------------------------ filtering
COST = {"total_amount_rial", "unit_cost_rial"}


def test_fields_are_absent_without_their_permission(maker: Who, checker: Who, complete: None) -> None:
    est = reviewed(maker, checker, w.world(labour=False))
    q, _rev = offer(maker, est)
    blind = w.holder(*w.BLIND)
    margin = w.holder(*w.BLIND, "costing.margin.read")
    lines_only = w.holder(*w.BLIND, "costing.breakdown.read")
    for who in (blind, lines_only):  # the lines add up to the total
        shown = read.get_estimate(who.caller, est.pk)
        assert not (COST | {"lines"}) & set(shown)
        assert not {"margin_amount_rial", "margin_basis"} & set(
            read.get_quote(who.caller, q.pk)["revisions"][0]
        )
    shown = read.get_estimate(margin.caller, est.pk)
    assert shown["total_amount_rial"] == "179.3" and "lines" not in shown
    shown = read.get_estimate(maker.caller, est.pk)
    assert sum(D(ln["amount_rial"]) for ln in shown["lines"]) == D(shown["total_amount_rial"])
    # 100 - 59.7667 (179.3 / 3)
    assert read.get_quote(margin.caller, q.pk)["revisions"][0]["margin_amount_rial"] == "40.2333"


def test_every_labour_group_is_pay_restricted(maker: Who, checker: Who, paid: Who, complete: None) -> None:
    world = w.world()
    assert world.labour is not None and world.labour.labour_rate_run is not None
    est = reviewed(maker, checker, world)
    q, _rev = offer(maker, est)
    stale = Who(paid.user, caller(paid.user, mfa=False))
    for who in (maker, stale):  # every costing permission, but not the pay permission with a fresh MFA
        shown = read.get_estimate(who.caller, est.pk)
        assert not (COST | {"lines"}) & set(shown)
        listed = read.list_estimates(who.caller, style_revision_id=est.style_revision_id)
        assert not (COST | {"lines"}) & set(listed[0])
        rev = read.get_quote(who.caller, q.pk)["revisions"][0]
        assert not {"margin_amount_rial", "margin_basis"} & set(rev)
        rate = read.list_rate_revisions(who.caller, world.labour.card_id)[0]
        assert "amount_rial" not in rate and rate["reason"] == REDACTED and rate["small_group"] is True
        machine = read.list_rate_revisions(who.caller, world.machine.card_id)[0]
        assert machine["amount_rial"] == "20" and machine["small_group"] is False
    assert not PayAccessLog.objects.exists()
    assert not AuditEvent.objects.filter(action="costing.restricted_rate.read").exists()

    assert read.list_rate_revisions(paid.caller, world.labour.card_id)[0]["amount_rial"] == "10"
    assert len(read.get_estimate(paid.caller, est.pk)["lines"]) == 4
    assert read.get_quote(paid.caller, q.pk)["revisions"][0]["margin_amount_rial"] == "27.7333"
    # a group of one: the rate is that person's pay, so each of the three reads is logged for the person
    assert set(PayAccessLog.objects.values_list("actor_id", flat=True)) == {paid.pk}
    assert PayAccessLog.objects.count() == 3
    assert AuditEvent.objects.filter(action="costing.restricted_rate.read").count() == 3


def test_an_approved_threshold_opens_large_groups_only(
    maker: Who, complete: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    card = f.rate_card("LABOUR")
    records = [f.pay_record(f.approved_pay_request()) for _ in range(3)]
    f.rate(card, labour_rate_run=f.labour_run(card.resource_class, records))
    assert "amount_rial" not in read.list_rate_revisions(maker.caller, card.pk)[0]
    monkeypatch.setattr(policy, "SMALL_GROUP_BELOW", 4)
    assert "amount_rial" not in read.list_rate_revisions(maker.caller, card.pk)[0]
    monkeypatch.setattr(policy, "SMALL_GROUP_BELOW", 3)
    shown = read.list_rate_revisions(maker.caller, card.pk)[0]
    assert shown["amount_rial"] == "10" and shown["small_group"] is False


def test_a_failed_access_log_fails_the_read(
    maker: Who, paid: Who, complete: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    est = estimated(maker, w.world())

    def broken(**_kw: Any) -> None:
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(PayAccessLog.objects, "create", broken)
    with pytest.raises(RuntimeError):
        read.get_estimate(paid.caller, est.pk)


# ------------------------------------------------------------------------------------------------ quotes
def test_the_life_of_a_quote(maker: Who, checker: Who, complete: None) -> None:
    est = reviewed(maker, checker, w.world(labour=False))
    q, first = offer(maker, est)
    assert (first.revision_no, first.status, first.margin_amount_rial) == (1, "DRAFT", D("40.2333"))
    refused(R10.STATE_NOT_ALLOWED, issue, checker, first)  # not reviewed
    first = review(checker, first)
    refused(R10.QUOTE_EXPIRED, issue, checker, first, "2020-01-01")
    first = issue(checker, first)
    assert (first.status, first.valid_until, first.issued_by_id) == ("ISSUED", w.FAR, checker.pk)
    refused(R10.QUOTE_ISSUED_IMMUTABLE, review, checker, first)
    refused(R10.QUOTE_ISSUED_IMMUTABLE, issue, checker, first)

    def revise(price: str) -> QuoteRevision:
        q.refresh_from_db()
        return quotes.revise_quote(
            maker.caller, q.pk, estimate_id=est.pk, unit_price_rial=price, margin_basis=SECRET,
            expected_version=q.row_version,
        )  # fmt: skip

    second, third = review(checker, revise("50")), review(checker, revise("90"))
    assert second.margin_amount_rial == D("-9.7667")  # a loss is shown as one
    first.refresh_from_db()
    assert (first.status, first.unit_price_rial) == ("ISSUED", D(100))
    third = issue(checker, third)
    first.refresh_from_db()
    assert first.status == "REVISED" and first.closed_at is not None
    refused(R10.STATE_NOT_ALLOWED, issue, checker, second)  # older than the issued one
    end: dict[str, Any] = {"note": SECRET, "expected_version": third.row_version}
    third = quotes.withdraw_quote_revision(checker.caller, third.pk, **end)
    assert (third.status, third.close_reason) == ("WITHDRAWN", SECRET)
    shown = read.get_quote(maker.caller, q.pk)
    assert [r["status"] for r in shown["revisions"]] == ["REVISED", "REVIEWED", "WITHDRAWN"]
    f.flush_deferred()


def test_issue_needs_a_reviewed_estimate(maker: Who, checker: Who, complete: None) -> None:
    _q, rev = offer(maker, estimated(maker, w.world(labour=False)))
    refused(R10.ESTIMATE_NOT_REVIEWED, issue, checker, review(checker, rev))


def test_after_the_validity_a_new_revision_needs_a_later_estimate(
    maker: Who, checker: Who, complete: None
) -> None:
    world = w.world(labour=False)
    est = reviewed(maker, checker, world)
    q, first = offer(maker, est)
    first = issue(checker, review(checker, first))
    today = p10common.today()
    with connection.cursor() as cur:  # let time pass: the guards refuse a past day, so they are off here
        cur.execute("SET LOCAL session_replication_role = replica")
        cur.execute(
            "UPDATE costing_quote_revision SET valid_until = %s WHERE id = %s",
            [today - dt.timedelta(days=1), first.pk],
        )
        cur.execute("SET LOCAL session_replication_role = origin")

    def revise(e: Estimate) -> QuoteRevision:
        q.refresh_from_db()
        return quotes.revise_quote(
            maker.caller, q.pk, estimate_id=e.pk, unit_price_rial="1", margin_basis="x",
            expected_version=q.row_version,
        )  # fmt: skip

    refused(R10.QUOTE_EXPIRED, revise, est)
    second = issue(checker, review(checker, revise(reviewed(maker, checker, world, as_of=today))))
    first.refresh_from_db()
    assert (first.status, second.status, second.revision_no) == ("EXPIRED", "ISSUED", 2)
    assert OutboxEvent.objects.filter(event_type="costing.quote_revision.expired").count() == 1


# -------------------------------------------------------------------------------- audit, events
def test_audit_and_events_hold_no_amount_and_no_typed_text(maker: Who, checker: Who, complete: None) -> None:
    before = set(AuditEvent.objects.values_list("pk", flat=True))
    world = w.world(labour=False)
    card = f.rate_card("MACHINE")
    _decide(checker, _propose_rate(maker, card, "2020-01-01", "987654.3211"))
    _decide(checker, _propose_rate(maker, card, "2020-02-01", "987654.3211"))
    _q, rev = offer(maker, reviewed(maker, checker, world), "987654.3211")
    issue(checker, review(checker, rev))
    events = list(OutboxEvent.objects.filter(event_type__startswith="costing."))
    assert {e.event_type for e in events} == {
        "costing.rate_revision.proposed", "costing.rate_revision.approved",
        "costing.rate_revision.superseded",
        "costing.estimate.calculated", "costing.estimate.reviewed", "costing.quote.created",
        "costing.quote_revision.created", "costing.quote_revision.reviewed", "costing.quote_revision.issued",
    }  # fmt: skip
    audits = AuditEvent.objects.exclude(pk__in=before).filter(action__startswith="costing.")
    assert audits.count() == len(events) == 5 + 2 + 4
    for row in (*events, *audits):
        text = json.dumps({k: str(v) for k, v in vars(row).items() if k != "_state"}, ensure_ascii=False)
        for secret in ("987654", "179.3", "59.7667", "synthetic secret"):
            assert secret not in text, (secret, text)
    for e in events:
        for key, value in e.payload.items():
            assert key.endswith(("id", "_no")) or key == "row_version", key
            assert isinstance(value, int) or uuid.UUID(value), key


def test_every_costing_event_of_the_catalogue_is_documented() -> None:
    from django.conf import settings

    doc = (settings.BASE_DIR.parent / "docs/integration/PHASE_10_EVENTS.md").read_text(encoding="utf-8")
    ours = [name for name in CATALOGUE.event_types if name.startswith("costing.")]
    assert len(ours) == 18
    assert [name for name in ours if f"`{name}`" not in doc] == []


# ------------------------------------------------------------------------------------------------ contract
def _inline(node: Any) -> Any:
    if isinstance(node, dict):
        if "$ref" in node:
            return _inline(contract._follow(node["$ref"]))
        return {k: _inline(v) for k, v in node.items()}
    return [_inline(v) for v in node] if isinstance(node, list) else node


def matches(name: str, answer: dict[str, Any]) -> None:
    jsonschema.Draft202012Validator(_inline(contract._schemas()[name])).validate(answer)


def test_answers_have_the_shape_of_the_contract(maker: Who, checker: Who, paid: Who, complete: None) -> None:
    world = w.world()
    est = reviewed(maker, checker, world)
    q, _rev = offer(maker, est)
    for who in (maker, paid):
        matches("Estimate", read.get_estimate(who.caller, est.pk))
        matches("Quote", read.get_quote(who.caller, q.pk))
        for card in read.list_rate_cards(who.caller):
            matches("CostRateCard", card)
        assert world.labour is not None
        matches("CostRateRevision", read.list_rate_revisions(who.caller, world.labour.card_id)[0])
        matches("MaterialPriceRevision", read.list_material_prices(who.caller)[0])
    ids = {op["operationId"] for _p, _m, op in contract._operations()}
    assert ids >= commands.OPERATIONS and len(commands.OPERATIONS) == 12


def test_lists_are_paged_by_id(maker: Who) -> None:
    for _ in range(3):
        f.rate_card("MACHINE")
    first = read.list_rate_cards(maker.caller, limit=2)
    rest = read.list_rate_cards(maker.caller, limit=2, after=uuid.UUID(first[-1]["id"]))
    assert [len(first), len(rest)] == [2, 1] and first[-1]["id"] < rest[0]["id"]


# ------------------------------------------------------------------------------------------------ idempotency
@pytest.mark.django_db(transaction=True)
def test_a_replay_answers_the_same_and_writes_nothing(
    audit_cleanup: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from platform_core.tests import phase06_world

    phase06_world.catalogue()
    w.close_policy(monkeypatch)
    maker, checker = w.holder(*w.COSTING, w.PAYROLL), w.holder(*w.COSTING, w.PAYROLL)
    world = w.world()
    key = uuid.uuid4()
    send = functools.partial(commands.run, maker.caller, key=key, operation="createEstimate")
    answer, replayed = send(body=world.body)
    counts = AuditEvent.objects.count(), OutboxEvent.objects.count()
    again, second = send(body=world.body)
    assert (replayed, second) == (False, True) and again == answer
    assert Estimate.objects.count() == 1
    assert (AuditEvent.objects.count(), OutboxEvent.objects.count()) == counts
    # the stored answer holds no cost even for a caller who may read it
    assert not (COST | {"lines"}) & set(answer)
    matches("Estimate", answer)
    with pytest.raises(AleekhanError) as info:
        send(body={**world.body, "quantity": "4"})
    assert info.value.code == ErrorCode.IDEMPOTENCY_KEY_REUSED

    est = Estimate.objects.get()
    body: dict[str, Any] = {
        "customer_id": str(f2.customer().pk), "estimate_id": str(est.pk),
        "unit_price_rial": "987654", "margin_basis": SECRET,
    }  # fmt: skip
    quote, _ = commands.run(maker.caller, key=uuid.uuid4(), operation="createQuote", body=body)
    matches("Quote", quote)
    review_key = uuid.uuid4()
    note = {"note": SECRET}
    rev_id = uuid.UUID(quote["revisions"][0]["id"])
    for expect in (False, True):
        done, replayed = commands.run(
            checker.caller, key=review_key, operation="reviewQuoteRevision", body=note, target=rev_id,
            expected_version=1,
        )  # fmt: skip
        assert (done["status"], replayed) == ("REVIEWED", expect)
    for row in IdempotencyRecord.objects.all():
        stored = json.dumps({k: str(v) for k, v in vars(row).items() if k != "_state"}, ensure_ascii=False)
        assert "margin" not in stored and "216.8" not in stored and SECRET not in stored
