"""PHASE_10 / 10.3 costing use cases on PostgreSQL: permission, field filtering, maker-checker, periods,
estimates, the life of a quote, audit and outbox without amounts, idempotent replay. SYNTHETIC data only."""

from __future__ import annotations

import datetime as dt
import functools
import inspect
import json
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import jsonschema  # type: ignore[import-untyped]
import pytest
from django.db import transaction
from django.db.models.functions import Now

from platform_core.analytics import commands as metric_commands
from platform_core.costing import commands, estimate_inputs, estimates, p10common, policy, quotes, rates, read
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
from platform_core.engine.errors import (
    AccessDenied,
    AleekhanError,
    EngineContractError,
    ErrorCode,
    MfaRequired,
    VersionConflict,
)
from platform_core.engine.events import CATALOGUE
from platform_core.engine.redaction import REDACTED
from platform_core.engineering.bom_models import BomRevision
from platform_core.engineering.opc_models import OpcResourceRequirement
from platform_core.engineering.time_models import TimeStandard
from platform_core.hr import commands as hr_commands
from platform_core.hr import labour_runs
from platform_core.hr.models import PayAccessLog
from platform_core.material.models import MaterialUomConversion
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


def refused(reason: R10, fn: Callable[..., Any], /, *args: Any, **kw: Any) -> AleekhanError:
    with pytest.raises(AleekhanError) as info:
        fn(*args, **kw)
    assert reason.value in [e.code for e in info.value.errors], (info.value.code, info.value.errors)
    return info.value


def estimated(who: Who, world: w.World, **over: Any) -> Estimate:
    return estimates.create_estimate(who.caller, **{**world.body, **over})


def reviewed(maker: Who, checker: Who, world: w.World, **over: Any) -> Estimate:
    est = estimated(maker, world, **over)
    who = w.reviewer(est, checker)
    return estimates.review_estimate(who.caller, est.pk, note=SECRET, expected_version=est.row_version)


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
        lambda: labour_runs.create_labour_rate_run(nobody, resource_class_id=pk, as_of="2020-01-01"),
        lambda: labour_runs.list_labour_rate_runs(nobody),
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
        lambda: quotes.withdraw_quote_revision(nobody, pk, reason="x", **v),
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
    refused(R10.REQUIRED, new, code="SYN-C4", kind="OVERHEAD")
    driver: dict[str, Any] = {"kind": "OVERHEAD", "overhead_driver": policy.OVERHEAD_DRIVER}
    refused(R10.INVALID, new, code="SYN-C4", resource_class_id=tool.pk, **driver)
    refused(R10.INVALID, new, code="SYN-C4", kind="LABOUR", overhead_driver=policy.OVERHEAD_DRIVER)
    card = new(code="SYN-C4", **driver)
    assert (card.rate_unit, card.resource_class_id) == ("PER_OVERHEAD_DRIVER_UNIT", None)
    refused(R10.CARD_ALREADY_EXISTS, new, code="SYN-C5", **driver)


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


def overhead(maker: Who, checker: Who, amount: str = "4") -> RateRevision:
    card = f.rate_card("OVERHEAD", overhead_driver="LABOUR_MINUTE")
    return _decide(checker, _propose_rate(maker, card, "2020-01-01", amount))


def test_the_shipped_policy_without_an_overhead_rate_gives_no_total(
    maker: Who, checker: Who, paid: Who
) -> None:
    est = estimated(maker, w.world())
    assert (est.completeness, est.total_amount_rial) == ("INCOMPLETE", None)
    refused(
        R10.ESTIMATE_INCOMPLETE, estimates.review_estimate, w.reviewer(est, checker).caller, est.pk,
        note="x", expected_version=est.row_version,
    )  # fmt: skip
    shown = read.get_estimate(paid.caller, est.pk)
    assert shown["total_amount_rial"] is None and shown["unit_cost_rial"] is None
    (line,) = [ln for ln in shown["lines"] if ln["problem"]]
    assert (line["component"], line["problem"], line["source_id"], line["input_qty"]) == (
        "OVERHEAD", "RATE_MISSING", None, "3.75",
    )  # fmt: skip
    _q, rev = offer(maker, est)
    assert rev.margin_amount_rial is None
    refused(R10.ESTIMATE_INCOMPLETE, review, checker, rev)


@pytest.mark.parametrize(
    ("quantity", "total", "per_unit"),
    # per unit 23.1 + 12.5 + 10 + 1.25 x 4 = 50.6; once 6 x 10 + 4 x 20 + 6 x 4 = 164
    [("1", "214.6", "214.6"), ("1000", "50764", "50.764")],
)
def test_with_the_shipped_policy_an_estimate_is_complete_and_can_be_offered(
    maker: Who, checker: Who, paid: Who, quantity: str, total: str, per_unit: str
) -> None:
    """No test-only policy: approved rates, prices and standards are enough."""
    overhead(maker, checker)
    world = w.world(labour_minutes={"setup_person_min_per_batch": D(6)}, wait={"wait_calendar_min": D(30)})
    est = reviewed(maker, checker, world, quantity=quantity)
    assert (est.completeness, est.rule_version) == ("COMPLETE", policy.RULE_VERSION)
    shown = read.get_estimate(paid.caller, est.pk)
    assert (shown["total_amount_rial"], shown["unit_cost_rial"]) == (total, per_unit)
    assert shown["in_overhead_rate"] == ["WAITING", "TOOLING", "PACKAGING", "FIXED_ORDER"]
    components = [ln["component"] for ln in shown["lines"]]
    assert components == ["MATERIAL", "LABOUR", "MACHINE", "SETUP_LABOUR", "SETUP_MACHINE", "OVERHEAD"]
    _q, rev = offer(maker, est, "60000")
    assert issue(checker, review(checker, rev)).status == "ISSUED"


def test_an_estimate_of_an_older_rule_does_not_say_what_its_rule_did_not(maker: Who, paid: Who) -> None:
    est = estimated(maker, w.world())
    with w.unguarded():
        Estimate.objects.filter(pk=est.pk).update(rule_version="p10-standard-cost-3")
    assert read.get_estimate(paid.caller, est.pk)["in_overhead_rate"] == []


def test_set_up_and_overhead_do_not_help_to_find_a_hidden_labour_rate(maker: Who, checker: Who) -> None:
    """The hidden rate is only in the set-up line (no minutes per unit), so with that line, the overhead line
    or two totals of different quantities it would be known. Finance gets none of them, also when the
    estimate is not complete, and the margin of an offer neither."""
    finance = w.holder(*w.COSTING)
    only_setup = {"std_person_min_per_unit": D(0), "setup_person_min_per_batch": D(6)}
    world = w.world(labour_minutes=only_setup)
    made = [estimated(maker, world)]  # INCOMPLETE: no overhead rate yet
    overhead(maker, checker)
    made += [estimated(maker, world, quantity=q) for q in ("1", "1000")]
    assert [e.completeness for e in made] == ["INCOMPLETE", "COMPLETE", "COMPLETE"]
    # the attack is real: total - lines without labour = 6 x 10
    known = D("23.1") + D(10) + D(80) + D(24)
    assert made[1].total_amount_rial == known + 60
    listed = {e["id"]: e for e in read.list_estimates(finance.caller)}
    for est in made:
        for shown in (read.get_estimate(finance.caller, est.pk), listed[str(est.pk)]):
            assert not {"lines", "total_amount_rial", "unit_cost_rial"} & set(shown)
    _q, rev = offer(maker, made[1], "500")
    (seen,) = read.get_quote(finance.caller, rev.quote_id)["revisions"]
    assert not {"margin_amount_rial", "margin_basis"} & set(seen)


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


def test_a_huge_resource_requirement_needs_no_memory() -> None:
    """The calculation asks for "one or more"; the number of the requirement is never written out."""
    opc = f4.opc_revision(f2.styled()[4], user())
    op = f4.operation(opc, "10", "MACHINE")
    for kind, quantity in (("MACHINE_CLASS", 2_147_483_647), ("SKILL", 1)):
        OpcResourceRequirement.objects.create(
            opc_revision=opc, operation=op, resource_class=f5.resource_class(kind), quantity=quantity
        )
    (got,) = estimate_inputs._operations(opc, w.AS_OF)
    assert (len(got.machine_classes), len(set(got.machine_classes)), len(got.skill_classes)) == (2, 1, 1)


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


def test_a_small_labour_group_is_pay_restricted(maker: Who, checker: Who, paid: Who, complete: None) -> None:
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


@pytest.mark.parametrize("members", [2, 3])
def test_a_group_of_three_is_readable_without_the_pay_permission_and_a_smaller_one_not(
    maker: Who, checker: Who, complete: None, members: int
) -> None:
    """P10-D8: fewer than 3 members are hidden."""
    world = w.world(members=members)
    assert world.labour is not None
    est = reviewed(maker, checker, world)
    q, _rev = offer(maker, est)
    rate = read.list_rate_revisions(maker.caller, world.labour.card_id)[0]
    shown = read.get_estimate(maker.caller, est.pk)
    rev = read.get_quote(maker.caller, q.pk)["revisions"][0]
    if members >= 3:
        assert (rate["amount_rial"], rate["small_group"], rate["reason"]) == ("10", False, "synthetic")
        assert (shown["total_amount_rial"], len(shown["lines"])) == ("216.8", 4)
        assert rev["margin_amount_rial"] == "27.7333"
    else:
        assert "amount_rial" not in rate and rate["small_group"] is True and rate["reason"] == REDACTED
        assert not (COST | {"lines"}) & set(shown)
        assert not {"margin_amount_rial", "margin_basis"} & set(rev)
    # nothing restricted was shown, so nothing is logged
    assert not AuditEvent.objects.filter(action="costing.restricted_rate.read").exists()


def test_a_failed_access_log_fails_the_read(
    maker: Who, paid: Who, complete: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    est = estimated(maker, w.world())

    def broken(**_kw: Any) -> None:
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(PayAccessLog.objects, "create", broken)
    with pytest.raises(RuntimeError):
        read.get_estimate(paid.caller, est.pk)


def test_a_restricted_figure_is_not_read_inside_an_outer_transaction(
    maker: Who, checker: Who, paid: Who, complete: None
) -> None:
    """As REV-1068: a rollback of the caller would take the log with it."""
    world = w.world()
    assert world.labour is not None
    card = world.labour.card_id
    est = reviewed(maker, checker, world)
    q, _rev = offer(maker, est)
    calls: list[Callable[[Who], Any]] = [
        lambda who: read.list_rate_revisions(who.caller, card),
        lambda who: read.get_estimate(who.caller, est.pk),
        lambda who: read.list_estimates(who.caller),
        lambda who: read.get_quote(who.caller, q.pk),
        lambda who: read.list_quotes(who.caller),
    ]
    for call in calls:
        with pytest.raises(EngineContractError, match="outer transaction"), transaction.atomic():
            call(paid)
        with transaction.atomic():
            call(maker)  # sees nothing restricted, so nothing has to be logged
    assert not PayAccessLog.objects.exists()
    assert not AuditEvent.objects.filter(action="costing.restricted_rate.read").exists()
    for call in calls:
        call(paid)
    assert PayAccessLog.objects.count() == len(calls)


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
    end: dict[str, Any] = {"reason": SECRET, "expected_version": third.row_version}
    third = quotes.withdraw_quote_revision(checker.caller, third.pk, **end)
    assert (third.status, third.close_reason) == ("WITHDRAWN", SECRET)
    shown = read.get_quote(maker.caller, q.pk)
    assert [r["status"] for r in shown["revisions"]] == ["REVISED", "REVIEWED", "WITHDRAWN"]
    f.flush_deferred()


def test_issue_needs_a_reviewed_estimate(maker: Who, checker: Who, complete: None) -> None:
    _q, rev = offer(maker, estimated(maker, w.world(labour=False)))
    refused(R10.ESTIMATE_NOT_REVIEWED, issue, checker, review(checker, rev))


def ended_yesterday(rev: QuoteRevision) -> None:
    """Let time pass: the guards refuse a past day, so they are off here."""
    with w.unguarded() as cur:
        cur.execute(
            "UPDATE costing_quote_revision SET valid_until = %s WHERE id = %s",
            [p10common.today() - dt.timedelta(days=1), rev.pk],
        )


def test_after_the_validity_a_new_revision_needs_a_later_estimate(
    maker: Who, checker: Who, complete: None
) -> None:
    world = w.world(labour=False)
    est = reviewed(maker, checker, world)
    q, first = offer(maker, est)
    first = issue(checker, review(checker, first))
    today = p10common.today()
    ended_yesterday(first)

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


def again(who: Who, q: Quote, est: Estimate) -> QuoteRevision:
    q.refresh_from_db()
    return quotes.revise_quote(
        who.caller, q.pk, estimate_id=est.pk, unit_price_rial="1", margin_basis="x",
        expected_version=q.row_version,
    )  # fmt: skip


def withdraw(who: Who, rev: QuoteRevision) -> QuoteRevision:
    rev.refresh_from_db()
    return quotes.withdraw_quote_revision(
        who.caller, rev.pk, reason="synthetic reason", expected_version=rev.row_version
    )


def test_withdrawing_an_ended_offer_does_not_renew_its_prices(
    maker: Who, checker: Who, complete: None
) -> None:
    """REV-1042 (a)."""
    est = reviewed(maker, checker, w.world(labour=False))
    q, first = offer(maker, est)
    draft = review(checker, again(maker, q, est))  # made while the offer was valid
    first.refresh_from_db()
    issue(checker, review(checker, first))
    ended_yesterday(first)
    closed = withdraw(checker, first)
    assert (closed.status, closed.close_reason) == ("EXPIRED", "synthetic reason")
    assert OutboxEvent.objects.filter(event_type="costing.quote_revision.expired").count() == 1
    assert not OutboxEvent.objects.filter(event_type="costing.quote_revision.withdrawn").exists()
    refused(R10.QUOTE_EXPIRED, again, maker, q, est)
    refused(R10.QUOTE_EXPIRED, issue, checker, draft)
    refused(R10.STATE_NOT_ALLOWED, withdraw, checker, closed)


def test_an_offer_withdrawn_in_time_counts_once_its_last_day_is_over(
    maker: Who, checker: Who, complete: None
) -> None:
    est = reviewed(maker, checker, w.world(labour=False))
    q, first = offer(maker, est)
    first = withdraw(checker, issue(checker, review(checker, first)))
    assert first.status == "WITHDRAWN"
    again(maker, q, est)  # the validity is not over
    ended_yesterday(first)
    refused(R10.QUOTE_EXPIRED, again, maker, q, est)


def test_an_estimate_of_a_future_day_or_calculated_before_the_end_is_not_fresh(
    maker: Who, checker: Who, complete: None
) -> None:
    """REV-1042 (b)."""
    world, today = w.world(labour=False), p10common.today()
    future = reviewed(maker, checker, world, as_of="2098-01-01")
    refused(R10.INVALID, offer, maker, future)
    est = reviewed(maker, checker, world)
    q, first = offer(maker, est)
    first = issue(checker, review(checker, first))
    ended_yesterday(first)
    refused(R10.INVALID, again, maker, q, future)
    # its day has come, but it was calculated before the validity ended
    early = reviewed(maker, checker, world, as_of=today)
    with w.unguarded() as cur:
        cur.execute(
            "UPDATE costing_estimate SET created_at = created_at - interval '5 days' WHERE id = %s",
            [early.pk],
        )
    refused(R10.QUOTE_EXPIRED, again, maker, q, early)
    again(maker, q, reviewed(maker, checker, world, as_of=today))


def test_fresh_prices_hold_per_customer_and_style_and_not_per_quote(
    maker: Who, checker: Who, complete: None
) -> None:
    """REV-1042 (c), P10-D10."""
    world = w.world(labour=False)
    est = reviewed(maker, checker, world)
    q, first = offer(maker, est)
    pending = QuoteRevision.objects.get(quote=offer(maker, est, customer_id=q.customer_id)[0])
    pending = review(checker, pending)
    ended_yesterday(issue(checker, review(checker, first)))
    refused(R10.QUOTE_EXPIRED, offer, maker, est, customer_id=q.customer_id)
    refused(R10.QUOTE_EXPIRED, issue, checker, pending)  # another quote, drafted before the end
    offer(maker, est)  # another customer
    offer(maker, estimated(maker, w.world(labour=False)), customer_id=q.customer_id)  # another style
    offer(maker, reviewed(maker, checker, world, as_of=p10common.today()), customer_id=q.customer_id)


# -------------------------------------------------------------------------------- limits (REV-1041, -1043)
LARGEST = "1000000000"  # pure.MAX_AMOUNT


@pytest.mark.parametrize("shipped", [True, False])
def test_the_answer_for_a_quantity_never_depends_on_a_hidden_amount(
    monkeypatch: pytest.MonkeyPatch, shipped: bool
) -> None:
    if not shipped:
        w.close_policy(monkeypatch)
    outsider = w.holder("costing.estimate.manage", "costing.estimate.read")
    worlds = [
        w.world(),
        w.world(labour_amount=LARGEST),
        w.world(price_amount=LARGEST, machine_amount=LARGEST),
        w.world(labour_amount="0.0001"),
    ]

    def answer(world: w.World, quantity: str) -> Any:
        try:
            est = estimated(outsider, world, quantity=quantity)
        except AleekhanError as exc:
            return exc.code, exc.errors, str(exc)
        shown = read.get_estimate(outsider.caller, est.pk)
        assert not (COST | {"lines"}) & set(shown)
        return shown["completeness"], shown["problem_count"]

    outcomes = set()
    for quantity in ("1", "3", "9999", "9999999", "10000000", "10000001", "9" * 18, "9" * 19):
        got = [answer(world, quantity) for world in worlds]
        assert all(g == got[0] for g in got), (quantity, got)
        outcomes.add(got[0][0])
    assert outcomes == {"INCOMPLETE" if shipped else "COMPLETE", ErrorCode.VALIDATION_FAILED}


def test_the_consumption_limit_is_an_invalid_quantity(maker: Who, complete: None) -> None:
    minutes = {"std_person_min_per_unit": D("99999999")}
    for amount in ("0.0001", LARGEST):
        world = w.world(labour_amount=amount, labour_minutes=minutes)
        assert estimated(maker, world, quantity="9").completeness == "COMPLETE"
        exc = refused(R10.INVALID, estimated, maker, world, quantity="11")
        assert exc.code == ErrorCode.VALIDATION_FAILED and exc.errors[0].field == "quantity"


def test_an_approved_conversion_that_no_price_needs_does_not_block_an_order(
    maker: Who, complete: None
) -> None:
    """REV-1082: square metre to square millimetre, while the price is per square metre."""
    world = w.world()
    small, unit = f4.uom("AREA"), world.line.qty_uom_id
    assert unit is not None
    row = MaterialUomConversion.objects.create(
        from_uom_id=unit, to_uom=small, factor=D(1_000_000), basis_note=SECRET,
        created_by=user(),
    )  # fmt: skip
    MaterialUomConversion.objects.filter(pk=row.pk).update(
        status="APPROVED", decided_by=user(), decided_at=Now()
    )
    assert estimated(maker, world, quantity="10000").completeness == "COMPLETE"


def test_amounts_above_the_limit_are_refused_at_entry_and_at_approval(maker: Who, checker: Who) -> None:
    card = f.rate_card("MACHINE")
    refused(R10.INVALID, _propose_rate, maker, card, "2020-01-01", "1000000000.0001")
    assert _propose_rate(maker, card, "2020-01-01", LARGEST).amount_rial == D(LARGEST)
    ln = w.world(labour=False).line
    refused(
        R10.INVALID, rates.propose_material_price, maker.caller, material_id=ln.material_id,
        uom_id=ln.qty_uom_id, basis="AGREED_STANDARD", amount_rial="1000000001",
        effective_from="2020-05-01", reason="x",
    )  # fmt: skip
    by = user()
    old = f.rate(card, no=2, amount="1000000001", by=by, created_by=by)  # proposed before the limit
    old.refresh_from_db()
    refused(R10.INVALID, _decide, checker, old)
    assert _decide(checker, old, "REJECT").status == "REJECTED"


def test_a_stored_rate_above_the_limit_reads_as_no_rate_at_every_quantity(maker: Who, complete: None) -> None:
    world = w.world(labour_amount="9" * 18)
    for quantity in ("1", "1000", "10000000"):
        est = estimated(maker, world, quantity=quantity)
        found = EstimateLine.objects.filter(estimate=est).exclude(problem=None)
        assert [(ln.component, ln.problem, ln.rate_revision_id) for ln in found] == [
            ("LABOUR", "RATE_MISSING", None)
        ]


def test_the_smallest_quantity_with_the_largest_amounts_can_be_read_listed_and_quoted(
    maker: Who, paid: Who, checker: Who, complete: None
) -> None:
    """REV-1043, -1047."""
    world = w.world(labour_amount=LARGEST, price_amount=LARGEST, machine_amount=LARGEST)
    for quantity in ("0.1", "0.000001", "2.5"):
        refused(R10.INVALID, estimated, maker, world, quantity=quantity)
    est = reviewed(maker, checker, world, quantity="1.000000")
    # 3.3 + 1.25 + 0.5 + 4 = 9.05 at 10^9
    assert read.get_estimate(paid.caller, est.pk)["unit_cost_rial"] == "9050000000"
    assert len(read.list_estimates(paid.caller)) == 1
    q, _rev = offer(maker, est, "0")
    assert read.get_quote(paid.caller, q.pk)["revisions"][0]["margin_amount_rial"] == "-9050000000"
    estimated(maker, world, quantity="10000000")
    assert len(read.list_estimates(paid.caller)) == 2


# -------------------------------------------------------------------------------- standards, bad input
def _problems(est: Estimate) -> list[tuple[str, str | None, bool]]:
    rows = EstimateLine.objects.filter(estimate=est).exclude(problem=None).order_by("line_no")
    return [(r.component, r.problem, r.source_id is not None) for r in rows]


def test_a_standard_without_its_output_unit_is_a_named_problem(maker: Who, complete: None) -> None:
    """REV-1044."""
    est = estimated(maker, w.world(output_unit=None))
    unit = "UOM_CONVERSION_MISSING"
    assert est.total_amount_rial is None
    assert _problems(est) == [("LABOUR", unit, True), ("MACHINE", unit, True), ("SETUP_MACHINE", unit, True)]


def test_a_standard_counts_from_its_start_and_not_while_flagged(maker: Who, complete: None) -> None:
    """REV-1045."""
    world = w.world()
    of_labour = TimeStandard.objects.filter(
        opc_operation__opc_revision=world.opc, opc_operation__op_kind="MANUAL"
    )
    # 2020-01-31 21:00 UTC is 2020-02-01 in Tehran, the day of the estimate
    of_labour.update(effective_from_utc=dt.datetime(2020, 1, 31, 21, tzinfo=dt.UTC))
    assert estimated(maker, world).completeness == "COMPLETE"
    for start in (dt.datetime(2020, 2, 1, 21, tzinfo=dt.UTC), dt.datetime(2099, 1, 1, tzinfo=dt.UTC)):
        of_labour.update(effective_from_utc=start)
        assert _problems(estimated(maker, world)) == [("LABOUR", "TIME_STANDARD_MISSING", False)]
    of_labour.update(
        effective_from_utc=w.START_UTC, revalidation_required=True, revalidation_reason="synthetic"
    )
    assert _problems(estimated(maker, world)) == [("LABOUR", "TIME_STANDARD_MISSING", True)]


def test_minutes_that_engineering_only_estimated_are_priced_like_measured(
    maker: Who, paid: Who, complete: None
) -> None:
    """What we do today, not a rule of PHASE_10: DEC-011 lets engineering publish a standard with the basis
    ESTIMATE. The line names that standard; neither line nor estimate says that it was not measured."""
    est = estimated(maker, w.world(labour_minutes={"basis": "ESTIMATE"}))
    seen = read.get_estimate(paid.caller, est.pk)
    (line,) = [ln for ln in seen["lines"] if ln["component"] == "LABOUR"]
    assert TimeStandard.objects.get(pk=line["source_id"]).basis == "ESTIMATE"
    assert (seen["completeness"], line["amount_rial"], line["problem"]) == ("COMPLETE", "37.5", None)
    assert "basis" not in line and "ESTIMATE" not in str(seen)


def test_minutes_measured_while_waiting_make_the_estimate_incomplete(maker: Who, complete: None) -> None:
    """REV-1046."""
    assert estimated(maker, w.world(wait={})).completeness == "COMPLETE"
    est = estimated(maker, w.world(wait={"std_person_min_per_unit": D(5)}))
    assert _problems(est) == [("LABOUR", "COMPONENT_POLICY_MISSING", True)]


def test_input_that_cannot_be_stored_is_invalid(maker: Who) -> None:
    """REV-1048."""
    for bad in ("a\x00b", "a\ud800b", "\udfff"):
        refused(R10.INVALID, p10common.text, bad, field="x")
    assert p10common.text(" متن \U0001f600 ", field="x") == "متن \U0001f600"
    numbers = (10**5000, -(10**5000), 10**18, D("1e999999999"), D("1e-999999999"), D("NaN"), D("Infinity"))
    for number in numbers:
        refused(R10.INVALID, p10common.decimal_in, number, field="x", places=4)
    assert p10common.decimal_in(10**18 - 1, field="x", places=4) == D(10**18 - 1)
    card = f.rate_card("MACHINE")
    refused(R10.INVALID, _propose_rate, maker, card, "2020-01-01", "5\x00")
    ln = w.world(labour=False).line
    for uom in ("A\x00", "\ud800"):
        refused(
            R10.INVALID, rates.propose_material_price, maker.caller, material_id=ln.material_id, uom_id=uom,
            basis="AGREED_STANDARD", amount_rial="1", effective_from="2020-05-01", reason="x",
        )  # fmt: skip
        refused(R10.INVALID, offer, maker, estimated(maker, w.world(labour=False)), margin_basis=uom)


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


# ------------------------------------------------------------------------------------------------ bodies
@pytest.mark.parametrize("module", [commands, hr_commands, metric_commands], ids=["costing", "hr", "metrics"])
def test_a_body_with_a_wrong_key_is_invalid_and_names_the_field(module: Any) -> None:
    """REV-1085, for every operation. The refusal comes before the idempotency record."""
    who = w.holder(*w.PERMISSIONS)
    schemas = contract._schemas()
    asked = {op["operationId"]: op for _path, _method, op in contract._operations()}

    def send(operation: str, body: dict[Any, Any]) -> tuple[str, str]:
        exc = refused(
            R10.INVALID, module.run, who.caller,
            key=uuid.uuid4(), operation=operation, body=body, target=uuid.uuid4(), expected_version=1,
        )  # fmt: skip
        assert exc.code == ErrorCode.VALIDATION_FAILED and "987654" not in f"{exc} {exc.errors}"
        return exc.errors[0].field, str(exc)

    for operation in sorted(module.OPERATIONS):
        for key in ("zzz", "request_id", "expected_version", "caller", "card_id", "quote_id"):
            assert send(operation, {key: "987654"})[0] == key, operation
        for bad in ("987654", "a987654", "salary\x00", "\ud800", "x" * 5000, "", 987654, None):
            assert send(operation, {bad: "987654"})[0] == "body", operation
        asks = asked[operation].get("requestBody")
        ref = asks["content"]["application/json"]["schema"]["$ref"] if asks else None
        schema = schemas[ref.rsplit("/", 1)[1]] if ref else {"properties": {}}
        required = schema.get("required", [])
        taken = {
            n: p.default is p.empty
            for n, p in inspect.signature(module._COMMANDS[operation][0]).parameters.items()
            if p.kind is p.KEYWORD_ONLY and n not in ("request_id", "expected_version")
        }
        assert set(taken) == set(schema["properties"]), operation  # a request of the contract is accepted
        assert {n for n, needed in taken.items() if needed} == set(required), operation
        for missing in required:
            body = {n: "987654" for n in required if n != missing}
            assert send(operation, body)[0] == missing, operation
    assert not IdempotencyRecord.objects.exists()


# ------------------------------------------------------------------------------------------------ idempotency
@pytest.mark.django_db(transaction=True)
def test_a_replayed_refusal_is_a_refusal(audit_cleanup: None) -> None:
    from platform_core.tests import phase06_world

    phase06_world.catalogue()
    maker = w.holder(*w.COSTING)
    body = {**w.world(labour=False).body, "quantity": "0.5"}
    send = functools.partial(commands.run, maker.caller, operation="createEstimate")
    key = uuid.uuid4()
    first = refused(R10.INVALID, send, key=key, body=body)
    again = send(key=key, body=body)
    assert again.replayed and again.response.status == first.http_status == 400
    assert again.response.body["code"] == ErrorCode.VALIDATION_FAILED
    assert again.response.body["errors"][0]["code"] == "INVALID"
    assert not Estimate.objects.exists()
    # REV-1048: a body without a canonical form is refused before it is hashed
    for quantity in ("\ud800", 10**5000):
        refused(R10.INVALID, send, key=uuid.uuid4(), body={**body, "quantity": quantity})
    assert IdempotencyRecord.objects.count() == 1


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
    first = send(body=world.body)
    answer = first.response.body
    counts = AuditEvent.objects.count(), OutboxEvent.objects.count()
    again = send(body=world.body)
    assert (first.replayed, again.replayed) == (False, True)
    assert (again.response.status, again.response.body) == (200, answer)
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
    quote = commands.run(maker.caller, key=uuid.uuid4(), operation="createQuote", body=body).response.body
    matches("Quote", quote)
    review_key = uuid.uuid4()
    note = {"note": SECRET}
    rev_id = uuid.UUID(quote["revisions"][0]["id"])
    for expect in (False, True):
        done = commands.run(
            checker.caller, key=review_key, operation="reviewQuoteRevision", body=note, target=rev_id,
            expected_version=1,
        )  # fmt: skip
        assert (done.response.body["status"], done.replayed) == ("REVIEWED", expect)
    for row in IdempotencyRecord.objects.all():
        stored = json.dumps({k: str(v) for k, v in vars(row).items() if k != "_state"}, ensure_ascii=False)
        assert "margin" not in stored and "216.8" not in stored and SECRET not in stored
