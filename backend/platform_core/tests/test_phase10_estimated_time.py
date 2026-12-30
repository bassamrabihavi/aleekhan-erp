"""PHASE_10 / 10.3l (signed DEC-011, item 7; REV-1476): estimate, line and offer say that a time was estimated
and not measured. SYNTHETIC values only."""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from platform_core.costing import policy, pure
from platform_core.costing.estimate_inputs import collect_inputs
from platform_core.costing.models import Estimate, EstimateLine
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.phase02_engine import holder as role_holder
from platform_core.engineering.time_models import TimeStandard
from platform_core.tests import phase10_world as w
from platform_core.tests.migration_helpers import drop_all_added_kind_counters
from platform_core.tests.phase10_api import Session
from platform_core.tests.test_api_phase10_access import http as http  # pytest fixture
from platform_core.tests.test_phase04_migrations import _applied, _leaf, _migrate, _snapshot
from platform_core.tests.test_phase04_migrations import phase04_tx as phase04_tx  # pytest fixture

tx = pytest.mark.django_db(transaction=True)
ESTIMATED = {"basis": "ESTIMATE"}


def labels(e: Any) -> dict[str, bool | None]:
    return {ln["component"]: ln["estimated_time"] for ln in e["lines"]}


@tx
@pytest.mark.parametrize("members", [1, 3])
@pytest.mark.parametrize("estimated", [False, True])
def test_estimate_list_and_offer_say_it_also_when_the_amounts_are_hidden(
    http: None, monkeypatch: pytest.MonkeyPatch, estimated: bool, members: int
) -> None:
    w.close_policy(monkeypatch)
    cost, finance, owner, seller, head = (
        Session.of(role_holder(r))
        for r in (
            "cost_officer",
            "finance_manager",
            "owner_admin",
            "commercial_officer",
            "commercial_manager",
        )
    )
    made = cost.do(
        "createEstimate", w.world(members=members, labour_minutes=ESTIMATED if estimated else {}).body
    )
    assert made["estimated_time"] is estimated and made["completeness"] == "COMPLETE"  # not refused
    for who in (cost, finance, owner, seller, head):
        assert who.ask("getEstimate", target=made["id"])["estimated_time"] is estimated
        assert who.ask("listEstimates")["items"][0]["estimated_time"] is estimated
    shown = owner.ask("getEstimate", target=made["id"])
    assert shown["total_amount_rial"] == "216.8"  # the price is that of measured minutes
    assert labels(shown) == {"MATERIAL": False, "LABOUR": estimated, "MACHINE": False, "SETUP_MACHINE": False}
    assert ("lines" in finance.ask("getEstimate", target=made["id"])) is (members == 3)  # hidden stays hidden
    quote = seller.do("createQuote", {
        "customer_id": str(f2.customer().pk), "estimate_id": made["id"], "unit_price_rial": "100",
        "margin_basis": "synthetic",
    })  # fmt: skip
    assert quote["revisions"][0]["estimated_time"] is estimated
    for who in (seller, head):
        for got in (who.ask("getQuote", target=quote["id"]), who.ask("listQuotes")["items"][0]):
            assert got["revisions"][0]["estimated_time"] is estimated


@pytest.mark.django_db
def test_the_overhead_rests_on_the_labour_minutes_and_the_label_is_no_part_of_the_hash() -> None:
    world = w.world(labour_minutes=ESTIMATED)
    inp = collect_inputs(world.bom, world.opc, quantity=w.D(3), as_of=w.AS_OF)
    assert [o.standard.estimated for o in inp.operations if o.standard] in ([True, False], [False, True])

    def run(estimated: tuple[bool, bool]) -> pure.Calculation:
        ops = [
            dataclasses.replace(
                o, standard=dataclasses.replace(o.standard, estimated=estimated[o.kind == "MACHINE"])
            )
            for o in inp.operations
            if o.standard
        ]
        return pure.calculate(dataclasses.replace(inp, operations=ops), policy.CURRENT, rule_version="syn")

    def said(result: pure.Calculation) -> set[str]:
        return {ln.component.value for ln in result.lines if ln.estimated_time}

    none, labour, machine = run((False, False)), run((True, False)), run((False, True))
    assert (said(none), said(labour)) == (set(), {"LABOUR", "OVERHEAD"})
    assert said(machine) == {"MACHINE", "SETUP_MACHINE"}
    assert len({r.input_hash for r in (none, labour, machine)}) == 1 and none.total == labour.total


@pytest.mark.django_db
def test_the_label_stays_when_the_standard_is_replaced_or_relabelled(monkeypatch: pytest.MonkeyPatch) -> None:
    w.close_policy(monkeypatch)
    est = _made()
    with w.unguarded():
        TimeStandard.objects.update(basis="MEASURED")
    est.refresh_from_db()
    assert est.estimated_time is True
    assert EstimateLine.objects.get(estimate=est, component="LABOUR").estimated_time is True
    with pytest.raises(IntegrityError, match="immutable_column"), transaction.atomic():
        Estimate.objects.filter(pk=est.pk).update(estimated_time=False)


def _made() -> Estimate:
    from platform_core.costing import estimates

    maker = role_holder("cost_officer")
    return estimates.create_estimate(maker.caller, **w.world(labour_minutes=ESTIMATED).body)


@pytest.mark.django_db
def test_the_database_writes_the_label_whatever_is_sent() -> None:
    world = w.world(labour_minutes=ESTIMATED)
    est = f.estimate(world.bom, world.opc, as_of=w.AS_OF, estimated_time=True)
    est.refresh_from_db()
    assert est.estimated_time is None  # only the calculation says it
    std = TimeStandard.objects.get(basis="ESTIMATE")
    line: dict[str, Any] = {"component": "LABOUR", "source_kind": "TIME_STANDARD", "source_id": std.pk,
                            "price_revision": None, "rate_revision": world.labour}  # fmt: skip
    ln = f.material_line(est, None, None, **line, estimated_time=False)
    ln.refresh_from_db()
    assert ln.estimated_time is True
    with pytest.raises(IntegrityError, match="ck_costing_estimate_line_material_time"), transaction.atomic():
        f.material_line(est, world.line, world.price, line_no=2, estimated_time=True)
    # an overhead line that contradicts the labour lines stops the calculation
    card = f.rate_card("OVERHEAD", overhead_driver="LABOUR_MINUTE")
    rate = f.decide(f.rate(card))
    f.material_line(est, world.line, world.price, line_no=3)
    f.material_line(est, None, None, line_no=4, component="OVERHEAD", source_kind="OVERHEAD_DRIVER",
                    source_id=card.pk, rate_revision=rate, estimated_time=False)  # fmt: skip
    with pytest.raises(IntegrityError) as info, transaction.atomic():
        f.calculate(est, "63")
    assert "ck_costing_estimate" in str(info.value)


@tx
@pytest.mark.usefixtures("phase04_tx")
def test_1011_goes_down_and_up_and_an_older_estimate_says_that_it_was_not_recorded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    w.close_policy(monkeypatch)
    drop_all_added_kind_counters()
    schema, name = _snapshot(), "1011_phase10_estimated_time"
    est = _made()
    try:
        _migrate(("platform_core", "1010_phase10_pay_deputies"))
        assert name not in _applied() and _snapshot() != schema
        with connection.cursor() as cur:
            cur.execute("SELECT status FROM costing_estimate")
            assert cur.fetchall() == [("CALCULATED",)]
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema and name in _applied()
    est.refresh_from_db()
    assert est.estimated_time is None
    assert set(EstimateLine.objects.values_list("estimated_time", flat=True)) == {None}
    # it can still be reviewed, and an offer says the same
    f.review(est)
    assert f.quote_revision(est).estimate.estimated_time is None
