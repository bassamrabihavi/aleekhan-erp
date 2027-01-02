"""PHASE_10 / 10.3o: an estimate takes the time of another style through an approved style time group (signed
DEC-011 item 6, DEC-167; 1014). SYNTHETIC data only."""

from __future__ import annotations

from collections.abc import Callable
from importlib import import_module
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from platform_core.costing import estimates, p10common, read
from platform_core.costing.models import Estimate, EstimateLine
from platform_core.costing.outdated import outdated_kinds
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.engine_fixtures import ensure_upload_types
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import Who
from platform_core.devtools.phase02_engine import holder as role_holder
from platform_core.engine.errors import StateTransitionNotAllowed
from platform_core.engineering.opc_models import OpcOperation
from platform_core.engineering.time_models import StyleTimeGroup, TimeStandard
from platform_core.engineering.time_standards import find_for_operation
from platform_core.tests import phase10_world as w
from platform_core.tests.migration_helpers import drop_all_added_kind_counters
from platform_core.tests.phase10_api import Session
from platform_core.tests.test_api_phase10_access import http as http  # pytest fixture
from platform_core.tests.test_phase04_migrations import _applied, _leaf, _migrate, _snapshot
from platform_core.tests.test_phase04_migrations import phase04_tx as phase04_tx  # pytest fixture

db = pytest.mark.django_db
tx = pytest.mark.django_db(transaction=True)


@pytest.fixture(autouse=True)
def no_overhead(monkeypatch: pytest.MonkeyPatch) -> None:
    w.close_policy(monkeypatch)


def pair(**source: Any) -> tuple[w.World, w.World]:
    """A style with a published time for its labour operation, and one without."""
    shape = w.Shape.new()
    return w.world(shape=shape, members=3, labour_minutes=source), w.world(shape=shape, own_time=False)


def op(world: w.World, seq: str = "10") -> OpcOperation:
    return OpcOperation.objects.get(opc_revision=world.opc, seq_label=seq)


def std(world: w.World) -> TimeStandard:
    return TimeStandard.objects.get(opc_operation=op(world))


def made(world: w.World, **over: Any) -> Estimate:
    est = estimates.create_estimate(role_holder("cost_officer").caller, **{**world.body, **over})
    est.refresh_from_db()
    return est


def labour(est: Estimate) -> EstimateLine:
    return EstimateLine.objects.get(estimate=est, component="LABOUR")


def kinds(est: Estimate) -> list[str]:
    return outdated_kinds(Estimate.objects.get(pk=est.pk), p10common.today())


# --------------------------------------------------------------------------------------------- what it reads
@tx
@pytest.mark.parametrize("basis", ["MEASURED", "ESTIMATE"])
def test_the_line_names_the_standard_of_the_other_style_the_group_and_its_own_operation(
    http: None, basis: str
) -> None:
    source, target = pair(basis=basis)
    cost = Session.of(role_holder("cost_officer"))

    def calculated() -> Any:
        return cost.ask("getEstimate", target=cost.do("createEstimate", target.body)["id"])

    before = calculated()
    (line,) = [ln for ln in before["lines"] if ln["component"] == "LABOUR"]
    assert (before["completeness"], line["problem"]) == ("INCOMPLETE", "TIME_STANDARD_MISSING")
    assert (line["source_id"], line["opc_operation_id"]) == (None, str(op(target).pk))

    group = w.time_group(source, target)
    got = calculated()
    (line,) = [ln for ln in got["lines"] if ln["component"] == "LABOUR"]
    assert (line["source_id"], line["source_revision_no"]) == (str(std(source).pk), std(source).revision_no)
    assert (line["style_time_group_id"], line["opc_operation_id"]) == (str(group.pk), str(op(target).pk))
    assert line["estimated_time"] is got["estimated_time"] is (basis == "ESTIMATE")  # DEC-011 item 7
    assert {ln["style_time_group_id"] for ln in got["lines"] if ln is not line} == {None}
    assert (got["completeness"], got["total_amount_rial"]) == ("COMPLETE", "216.8")
    # the same time as planning takes
    found = find_for_operation(style_revision_id=target.opc.style_revision_id, opc_operation_id=op(target).pk)
    assert found is not None and str(found[0].pk) == line["source_id"]
    # the style with its own time does not ask the group
    own = labour(made(source))
    assert (own.source_id, own.style_time_group_id, own.opc_operation_id) == (
        std(source).pk, None, op(source).pk,
    )  # fmt: skip


@db
def test_two_operations_may_take_their_time_from_the_same_standard() -> None:
    shape = w.Shape.new()
    source = w.world(shape=shape)
    target = w.world(shape=shape, own_time=False, labour_ops=("10", "11"))
    w.time_group(source, target)
    est = made(target)
    lines = EstimateLine.objects.filter(estimate=est, component="LABOUR")
    assert {ln.opc_operation_id for ln in lines} == {op(target).pk, op(target, "11").pk}
    assert {ln.source_id for ln in lines} == {std(source).pk}
    assert (est.completeness, est.total_amount_rial) == ("COMPLETE", w.D("254.3"))  # 216.8 + 37.5
    assert kinds(est) == []


@db
def test_when_a_group_gives_no_time() -> None:
    def missing(world: w.World, **over: Any) -> bool:
        ln = labour(made(world, **over))
        return (ln.problem, ln.source_id, ln.style_time_group_id) == ("TIME_STANDARD_MISSING", None, None)

    shape = w.Shape.new()
    source, other = w.world(shape=shape), w.world(shape=w.Shape.new(), own_time=False)
    target = w.world(shape=shape, own_time=False)
    w.time_group(source, other, target)
    assert missing(other)  # another operation and another part
    assert not missing(target)
    assert missing(target, as_of="2019-11-30")  # the time of the source starts on 2019-12-01
    with w.unguarded():  # an own one that starts later: known, and the group does not stand in for it
        own = w.world(shape=shape)
        TimeStandard.objects.filter(pk=std(own).pk).update(effective_from_utc=timezone.now())
    w.time_group(source, own, code="SYN-OWN")
    assert missing(own)
    assert labour(made(own, as_of=p10common.today().isoformat())).source_id == std(own).pk


# ------------------------------------------------------------------------------------------------- outdated
def _without_source(source: w.World, target: w.World) -> None:
    w.time_group(target, w.world(own_time=False), why="synthetic")


def _a_second_source(source: w.World, target: w.World) -> None:
    op_ = op(source)
    node = op_.bom_node
    assert node is not None
    skill = source.labour.card.resource_class if source.labour else None
    second = w.world(shape=w.Shape(op_.template, node.pattern_dxf_artifact, skill))
    w.time_group(source, second, target, why="synthetic")


def _flagged(source: w.World, target: w.World) -> None:
    with w.unguarded():
        TimeStandard.objects.filter(pk=std(source).pk).update(
            revalidation_required=True, revalidation_reason="synthetic"
        )


def _own_time(source: w.World, target: w.World) -> None:
    w._publish(op(target), user(), user(), {"output_uom_id": "PIECE", "std_person_min_per_unit": w.D("1.25")})


@db
@pytest.mark.parametrize("change", [_without_source, _a_second_source, _flagged, _own_time])
def test_a_change_that_takes_the_time_away_makes_the_estimate_outdated(
    change: Callable[[w.World, w.World], None],
) -> None:
    source, target = pair()
    w.time_group(source, target)
    est = made(target)
    assert kinds(est) == []
    change(source, target)
    assert kinds(est) == ["TIME_STANDARD"]
    owner_of_review: Who = w.reviewer(est, role_holder("finance_manager"))
    with pytest.raises(StateTransitionNotAllowed, match="outdated"):
        estimates.review_estimate(
            owner_of_review.caller, est.pk, note="synthetic", expected_version=est.row_version
        )
    shown = read.get_estimate(role_holder("cost_officer").caller, est.pk)
    assert shown["outdated_kinds"] == ["TIME_STANDARD"]
    assert labour(est).source_id == std(source).pk  # what it was calculated with stays


@db
def test_a_new_revision_of_the_group_with_the_same_time_is_no_change() -> None:
    source, target = pair()
    old = w.time_group(source, target)
    est = made(target)
    w.time_group(source, target, w.world(own_time=False), why="synthetic")
    old.refresh_from_db()
    assert old.status == "SUPERSEDED" and kinds(est) == []
    assert labour(est).style_time_group_id == old.pk


@db
def test_a_group_approved_later_makes_an_estimate_without_a_time_outdated() -> None:
    source, target = pair()
    est = made(target)
    assert kinds(est) == []
    w.time_group(source, target)
    assert kinds(est) == ["TIME_STANDARD"]


# ------------------------------------------------------------------------------------------------- database
@db
def test_the_database_takes_a_time_of_another_style_only_through_an_approved_group_of_both() -> None:
    source, target = pair()
    stranger = w.world(own_time=False)
    other_group = w.time_group(source, stranger, code="SYN-OTHER")
    est = f.estimate(target.bom, target.opc, as_of=w.AS_OF)
    number = iter(range(1, 99))

    def line(**over: Any) -> EstimateLine:
        data = {
            "component": "LABOUR", "source_kind": "TIME_STANDARD", "source_id": std(source).pk,
            "price_revision": None, "rate_revision": target.labour, "line_no": next(number),
            "opc_operation": op(target), **over,
        }  # fmt: skip
        row: EstimateLine = f.material_line(est, None, None, **data)
        return row

    def no(rule: str, **over: Any) -> None:
        with pytest.raises(IntegrityError, match=f"ck_costing_estimate_line_{rule}"), transaction.atomic():
            line(**over)

    no("source_exists")
    no("source_exists", opc_operation=None)
    no("source_exists", style_time_group=other_group)
    group = w.time_group(source, target)
    no("source_exists", style_time_group=group, opc_operation=op(target, "20"))  # another operation code
    no("operation_of_opc", style_time_group=group, opc_operation=op(source))
    no("source_exists", style_time_group=group, opc_operation=None)
    no("operation", style_time_group=group, source_id=None, source_revision_no=None, rate_revision=None,
       input_qty=None, amount_rial=None, problem="TIME_STANDARD_MISSING")  # fmt: skip
    line(style_time_group=group)
    with pytest.raises(IntegrityError, match="uq_costing_estimate_line_operation"), transaction.atomic():
        line(style_time_group=group)
    StyleTimeGroup.objects.filter(pk=group.pk).update(status="SUPERSEDED")
    no("source_exists", style_time_group=group, component="SETUP_LABOUR")


@tx
@pytest.mark.usefixtures("phase04_tx")
def test_1014_goes_down_and_up_and_not_while_a_line_names_a_group() -> None:
    drop_all_added_kind_counters()
    ensure_upload_types()
    schema, name = _snapshot(), "1014_phase10_group_time"
    before = ("platform_core", "1013_phase10_hr_deputy")
    source, target = pair()
    est = made(source)

    def body(function: str) -> str:
        with connection.cursor() as cur:
            cur.execute("SELECT prosrc FROM pg_proc WHERE proname = %s", [function])
            ((src,),) = cur.fetchall()
            return str(src)

    first = import_module("platform_core.migrations.1002_phase10_db_guards").FUNCTIONS_SQL
    guards = ("phase10_estimate_line_guard", "phase10_estimate_guard")
    try:
        _migrate(before)
        assert name not in _applied() and Estimate.objects.filter(pk=est.pk).exists()
        assert all(f"AS $fn${body(g)}$fn$;" in first for g in guards)
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema and not [g for g in guards if f"AS $fn${body(g)}$fn$;" in first]
    # the line of before says nothing of its operation; the answer finds it through the standard
    assert labour(est).opc_operation_id is None and kinds(est) == []
    shown = read.get_estimate(role_holder("cost_officer").caller, est.pk)
    assert str(op(source).pk) in {ln["opc_operation_id"] for ln in shown["lines"]}
    w.time_group(source, target)
    made(target)
    try:
        with pytest.raises(RuntimeError, match="PHASE10_GROUP_TIME_ROLLBACK_REFUSED"):
            _migrate(before)
        assert name in _applied()
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema
