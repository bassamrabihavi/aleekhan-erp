"""PHASE_10 / 10.3 costing: the calculation without a database (INV-10-01, -03, -04, -06, FIN-01). Every
number is SYNTHETIC and every expected amount is computed by hand in the comment next to it."""

from __future__ import annotations

import dataclasses
import datetime as dt
import random
import uuid
from decimal import Decimal
from importlib import import_module
from typing import Any

import pytest
from hypothesis import given
from hypothesis import settings as hyp
from hypothesis import strategies as st

from platform_core.costing import machines, policy, pure, refusals
from platform_core.costing.models import CostComponent as C
from platform_core.costing.models import EstimateProblem as P
from platform_core.costing.pure import (
    CostInputs,
    MaterialIn,
    OperationIn,
    PriceIn,
    RateIn,
    StandardIn,
    calculate,
)
from platform_core.engine.errors import ErrorCode
from platform_core.engineering.bom_aggregate import LineIn, NodeIn, aggregate
from platform_core.material.units import Factor
from platform_core.tests.phase10_world import POLICY

D = Decimal
DAY = dt.date(2020, 2, 1)
START = dt.date(2020, 1, 1)
RULE = "syn-rule"


def uid(n: int) -> uuid.UUID:
    return uuid.UUID(int=n)


ROOT, PART, LINE_A, LINE_B, MAT_A, MAT_B = (uid(n) for n in range(1, 7))
OP_L, OP_M, STD_L, STD_M, SKILL, TOOL = (uid(n) for n in range(11, 17))
PRICE_A, PRICE_B, RATE_L, RATE_M = (uid(n) for n in range(21, 25))


def material(pk: uuid.UUID, mat: uuid.UUID, net: str | None = "1", waste: str | None = "0") -> MaterialIn:
    line = LineIn(pk, PART, str(mat), None, None, "SQM", D(net) if net else None, D(waste) if waste else None)
    return MaterialIn(line, 1)


def standard(pk: uuid.UUID, person: Any = 0, machine: Any = 0, sp: Any = 0, sm: Any = 0) -> StandardIn:
    def d(v: Any) -> Decimal | None:
        return None if v is None else D(str(v))

    return StandardIn(pk, 1, "PIECE", d(person), d(machine), d(sp), d(sm), D(0))


def base(**over: Any) -> CostInputs:
    """Quantity 3, two parts per product:

    A   2 x 1.5 x 1.1 x 3 = 9.9     at 7       = 69.3
    B   2 x 0.25 x 1 x 3  = 1.5     at 3.3333  = 4.99995 -> 5.0000 (half up)
    labour  1.25 x 3      = 3.75    at 10      = 37.5
    machine 0.5 x 3       = 1.5     at 20      = 30
    set-up  4 x 1 batch   = 4       at 20      = 80
    total 221.8, per product 73.9333
    """
    data: dict[str, Any] = {
        "style_revision_id": uid(101),
        "bom_revision_id": uid(102),
        "opc_revision_id": uid(103),
        "output_unit": "PIECE",
        "quantity": D(3),
        "as_of": DAY,
        "nodes": (NodeIn(ROOT, None, D(1)), NodeIn(PART, ROOT, D(2))),
        "materials": (material(LINE_A, MAT_A, "1.5", "0.1"), material(LINE_B, MAT_B, "0.25")),
        "operations": (
            OperationIn(OP_L, "MANUAL", standard(STD_L, person="1.25"), (SKILL,)),
            OperationIn(OP_M, "MACHINE", standard(STD_M, machine="0.5", sm=4), (), (TOOL,), 0),
        ),
        "prices": (
            PriceIn(PRICE_A, str(MAT_A), "SQM", D(7), START),
            PriceIn(PRICE_B, str(MAT_B), "SQM", D("3.3333"), START),
        ),
        "rates": (
            RateIn(RATE_L, "LABOUR", SKILL, D(10), START),
            RateIn(RATE_M, "MACHINE", TOOL, D(20), START),
        ),
        "units": {"SQM": "AREA", "SQDM": "AREA", "KG": "MASS"},
        "factors": (),
    }
    return CostInputs(**{**data, **over})


def run(pol: policy.CostPolicy = POLICY, **over: Any) -> pure.Calculation:
    return calculate(base(**over), pol, rule_version=RULE)


def problems(result: pure.Calculation) -> list[tuple[C, P]]:
    if result.problems:
        assert result.total is None and not result.complete
    return [(ln.component, ln.problem) for ln in result.lines if ln.problem]


# ------------------------------------------------------------------------------------------------ golden
def test_golden_every_line_and_the_total() -> None:
    result = run()
    assert [(ln.component, ln.source_id, ln.input_qty, ln.amount) for ln in result.lines] == [
        (C.MATERIAL, LINE_A, D("9.9"), D("69.3000")),
        (C.MATERIAL, LINE_B, D("1.5"), D("5.0000")),
        (C.LABOUR, STD_L, D("3.75"), D("37.5000")),
        (C.MACHINE, STD_M, D("1.5"), D("30.0000")),
        (C.SETUP_MACHINE, STD_M, D(4), D("80.0000")),
    ]
    assert result.total == D("221.8") and result.complete
    assert pure.unit_cost(result.total, D(3)) == D("73.9333")


def test_waste_counts_once_and_the_quantity_equals_the_bom_aggregate() -> None:
    inp = base()
    lines = [m.line for m in inp.materials]
    gross = pure.gross_quantities(inp.nodes, lines, inp.quantity)
    rows = aggregate(inp.nodes, lines, multiplier=inp.quantity)
    assert {r.material_key: r.gross_total for r in rows} == {
        str(MAT_A): gross[LINE_A],
        str(MAT_B): gross[LINE_B],
    }
    assert gross[LINE_A] == D("9.9")  # not 2 x 1.5 x 1.1 x 1.1 x 3 = 10.89


@pytest.mark.parametrize(
    ("exact", "stored"),
    [("0.00005", "0.0001"), ("0.00004999", "0.0000"), ("2.00015", "2.0002"), ("2.00025", "2.0003")],
)
def test_money_is_rounded_half_up_at_the_stored_amount(exact: str, stored: str) -> None:
    assert pure.round_money(D(exact)) == D(stored)


def test_only_the_stored_amount_is_rounded() -> None:
    # 3 x 2 x 0.0000004 = 0.0000024 (shown 0.000002) at 1000000 = 2.4, not 2.0
    m = material(LINE_A, MAT_A, "0.0000004")
    line = run(materials=(m,), prices=(PriceIn(PRICE_A, str(MAT_A), "SQM", D(1_000_000), START),)).lines[0]
    assert (line.stored_qty, line.amount) == (D("0.000002"), D("2.4000"))


def test_a_quantity_is_a_positive_whole_number_within_the_limit() -> None:
    for quantity in ("0", "0.5", "1.000001"):  # REV-1047
        with pytest.raises(ValueError, match="whole number"):
            run(quantity=D(quantity))
    assert run(quantity=pure.MAX_QUANTITY).complete
    with pytest.raises(pure.OutOfRange):
        run(quantity=pure.MAX_QUANTITY + 1)


# ------------------------------------------------------------------------------------------------ limits
def _answer(inp: CostInputs, pol: policy.CostPolicy) -> Any:
    """All that a caller without a cost permission could learn."""
    try:
        r = calculate(inp, pol, rule_version=RULE)
    except pure.OutOfRange:
        return "refused"
    return r.complete, r.problems, r.input_hash, [ln.stored_qty for ln in r.lines]


def _amounts(inp: CostInputs, amount: Decimal) -> CostInputs:
    rows: dict[str, Any] = {
        n: tuple(dataclasses.replace(r, amount=amount) for r in getattr(inp, n)) for n in ("prices", "rates")
    }
    return dataclasses.replace(inp, **rows)


def test_the_largest_consumption_fits_and_the_next_does_not_whatever_the_amounts() -> None:
    """REV-1041, -1043: only material of 999999998 units per product; the machine has no minutes."""
    op_l, op_m = base().operations
    idle = (
        dataclasses.replace(op_l, standard=standard(STD_L, person=1)),
        dataclasses.replace(op_m, standard=standard(STD_M)),
    )
    root = NodeIn(ROOT, None, D(1))
    line = material(LINE_A, MAT_A, str(pure.MAX_USE - 1))
    fits = _amounts(
        base(quantity=D(1), nodes=(root, NodeIn(PART, ROOT, D(1))), materials=(line,), operations=idle),
        pure.MAX_AMOUNT,
    )
    result = calculate(fits, POLICY, rule_version=RULE)
    assert result.total == pure.MAX_USE * pure.MAX_AMOUNT < pure.LIMIT
    assert pure.unit_cost(result.total, D(1)) == result.total
    for amount in (D(0), D("0.0001"), pure.MAX_AMOUNT):
        with pytest.raises(pure.OutOfRange):
            calculate(_amounts(dataclasses.replace(fits, quantity=D(2)), amount), POLICY, rule_version=RULE)


def test_the_limit_counts_the_conversion_of_a_price_in_force_and_no_other() -> None:
    """REV-1082, with REV-1041: the same answer for every amount."""
    huge = (Factor("SQM", "SQDM", pure.MAX_USE),)
    a, b = base().prices
    other_unit = dataclasses.replace(a, id=uid(93), unit="SQDM")
    late, expired = (
        dataclasses.replace(other_unit, effective_from=dt.date(2020, 2, 2)),
        dataclasses.replace(other_unit, valid_until=dt.date(2020, 1, 31)),
    )
    for amount in (D(0), D("0.0001"), pure.MAX_AMOUNT, pure.LIMIT - 1):

        def go(*prices: PriceIn, amount: Decimal = amount) -> pure.Calculation:
            return calculate(_amounts(base(prices=prices, factors=huge), amount), POLICY, rule_version=RULE)

        for fits in ((a, b), (), (a, b, late), (a, b, expired)):
            go(*fits)
        for refused in ((other_unit, b), (a, other_unit, b), (other_unit, a, b)):  # also when none is chosen
            with pytest.raises(pure.OutOfRange):
                go(*refused)
        # one of two prices in force above the limit hides neither the other nor its factor
        with pytest.raises(pure.OutOfRange):
            run(prices=(a, dataclasses.replace(other_unit, amount=amount), b), factors=huge)
    assert run(factors=huge, quantity=D(10_000)).complete


def test_a_deep_tree_with_many_digits_is_refused_whatever_the_amounts() -> None:
    """The exact arithmetic raises beyond its precision: that must not depend on the digits of a rate."""
    seen = set()
    for depth in range(5, 80, 3):
        nodes = [NodeIn(ROOT, None, D(1))]
        for i in range(depth):
            nodes.append(NodeIn(uid(7000 + i), nodes[-1].id, D("0.999983")))
        nodes.append(NodeIn(PART, nodes[-1].id, D(1)))
        inp = base(nodes=tuple(nodes))
        got = [
            _answer(_amounts(inp, D(a)), POLICY)
            for a in ("1", "999999999.9999", "123456789.1234", "1000000000")
        ]
        assert all(g == got[0] for g in got), depth
        seen.add(got[0] == "refused")
    assert seen == {True, False}


def test_a_stored_amount_above_the_limit_counts_as_absent_at_every_quantity() -> None:
    """REV-1041: rows of before the limit; the answer is constant, so nothing can be found by trying."""
    a, b = base().prices
    rate_l, rate_m = base().rates
    huge = D(10) ** 18 - 1
    for quantity in (D(1), D(1000), pure.MAX_QUANTITY):
        over = run(quantity=quantity, rates=(dataclasses.replace(rate_l, amount=huge), rate_m))
        assert problems(over) == [(C.LABOUR, P.RATE_MISSING)]
        assert over.lines[2].rate_id is None
        over = run(quantity=quantity, prices=(dataclasses.replace(a, amount=huge), b))
        assert problems(over) == [(C.MATERIAL, P.MATERIAL_PRICE_MISSING)]
        assert over.lines[0].price_id is None or over.lines[1].price_id is None


big = st.sampled_from([D(0), D("0.000001"), D(1), D("99999.999999"), D(10) ** 9, D(10) ** 12 - 1])


@hyp(max_examples=200, deadline=None)
@given(
    st.lists(st.tuples(big, big), min_size=1, max_size=4),
    st.lists(st.sampled_from([D(0), D("0.0001"), D(60), D("99999999.9999")]), min_size=5, max_size=5),
    big.filter(lambda q: q > 0),
    st.integers(1, 10**7 + 2) | st.sampled_from([1, 10**7]),
    st.sampled_from([D("0.000000000001"), D(1), D(10) ** 12 - 1]),
    st.booleans(),
)
def test_no_accepted_input_overflows_and_the_answer_never_depends_on_an_amount(
    lines: list[tuple[Decimal, Decimal]],
    mins: list[Decimal],
    parts: Decimal,
    quantity: int,
    factor: Decimal,
    closed: bool,
) -> None:
    pol = POLICY if closed else policy.CURRENT
    std_l = StandardIn(STD_L, 1, "PIECE", mins[0], mins[4], mins[1], D(0), D(0))
    inp = base(
        quantity=D(quantity),
        nodes=(NodeIn(ROOT, None, D(1)), NodeIn(PART, ROOT, parts)),
        materials=tuple(
            MaterialIn(
                LineIn(uid(1000 + i), PART, str(uid(2000 + i)), None, None, "SQM", net, waste % 1000), 1
            )
            for i, (net, waste) in enumerate(lines)
        ),
        prices=tuple(
            PriceIn(uid(3000 + i), str(uid(2000 + i)), "SQDM" if i % 2 else "SQM", D(1), START)
            for i in range(len(lines))
        ),
        factors=(Factor("SQM", "SQDM", factor),),
        operations=(
            OperationIn(OP_L, "MANUAL", std_l, (SKILL,), (TOOL,)),
            OperationIn(OP_M, "MACHINE", standard(STD_M, machine=mins[2], sm=mins[3]), (), (TOOL,), 0),
        ),
    )
    got = [_answer(_amounts(inp, a), pol) for a in (D(0), D("0.0001"), D("7.1234"), pure.MAX_AMOUNT)]
    assert all(g == got[0] for g in got)
    if got[0] != "refused" and closed:
        total = calculate(_amounts(inp, pure.MAX_AMOUNT), pol, rule_version=RULE).total
        assert total is not None and pure.unit_cost(total, inp.quantity) <= total < pure.LIMIT


def test_unit_conversion_uses_the_exact_factor() -> None:
    price = PriceIn(PRICE_A, str(MAT_A), "SQDM", D("0.07"), START)
    b = base().prices[1]
    result = run(prices=(price, b), factors=(Factor("SQM", "SQDM", D(100)),))
    assert (result.lines[0].input_qty, result.lines[0].input_unit) == (D(990), "SQDM")
    assert result.lines[0].amount == D("69.3")  # 990 x 0.07
    assert problems(run(prices=(price, b))) == [(C.MATERIAL, P.UOM_CONVERSION_MISSING)]


# ------------------------------------------------------------------------------------------------ problems
def test_each_missing_material_input_is_one_named_problem() -> None:
    a, b = base().prices
    price = dataclasses.replace
    M = C.MATERIAL
    assert problems(run(prices=(b,))) == [(M, P.MATERIAL_PRICE_MISSING)]
    assert problems(run(prices=(price(a, effective_from=dt.date(2020, 2, 2)), b))) == [
        (M, P.MATERIAL_PRICE_MISSING)
    ]
    expired = run(prices=(price(a, valid_until=dt.date(2020, 1, 31)), b))
    assert problems(expired) == [(M, P.MATERIAL_PRICE_EXPIRED)]
    assert [ln.price_id for ln in expired.lines if ln.problem] == [PRICE_A]
    assert run(prices=(price(a, valid_until=DAY), b)).complete  # the last valid day counts
    # the end of a period does not
    assert problems(run(prices=(price(a, effective_to=DAY), b))) == [(M, P.MATERIAL_PRICE_MISSING)]
    # two bases are usable and nothing says which one counts (P10-D3)
    assert problems(run(prices=(a, b, price(a, id=uid(99))))) == [(M, P.COMPONENT_POLICY_MISSING)]


def test_an_incomplete_bom_is_named() -> None:
    b = base().materials[1]
    for broken in (material(LINE_A, MAT_A, None), material(LINE_A, MAT_A, "1", None)):
        assert problems(run(materials=(broken, b))) == [(C.MATERIAL, P.BOM_INCOMPLETE)]
    assert problems(run(materials=())) == [(C.MATERIAL, P.BOM_INCOMPLETE)]
    assert problems(run(nodes=())) == [(C.MATERIAL, P.BOM_INCOMPLETE)] * 2
    pair = tuple(dataclasses.replace(m, alternative_set="x") for m in base().materials)
    assert problems(run(materials=pair)) == [(C.MATERIAL, P.COMPONENT_POLICY_MISSING)] * 2


def test_each_missing_operation_input_is_one_named_problem() -> None:
    op_l, op_m = base().operations
    rate_l, rate_m = base().rates
    change = dataclasses.replace
    missing = P.TIME_STANDARD_MISSING
    assert problems(run(rates=(rate_m,))) == [(C.LABOUR, P.RATE_MISSING)]
    assert problems(run(rates=(rate_l,))) == [(C.MACHINE, P.RATE_MISSING), (C.SETUP_MACHINE, P.RATE_MISSING)]
    assert problems(run(rates=(change(rate_l, kind="MACHINE"), rate_m))) == [(C.LABOUR, P.RATE_MISSING)]
    assert problems(run(rates=(change(rate_l, effective_to=DAY), rate_m))) == [(C.LABOUR, P.RATE_MISSING)]
    assert problems(run(operations=(change(op_l, standard=None), op_m))) == [(C.LABOUR, missing)]
    assert problems(run(operations=(change(op_l, skill_classes=()), op_m))) == [(C.LABOUR, P.RATE_MISSING)]
    assert problems(run(operations=())) == [(C.LABOUR, missing)]
    # not measured is not zero
    for std, component in (
        (standard(STD_L, person=None), C.LABOUR),
        (standard(STD_L, person=1, sp=None), C.SETUP_LABOUR),
    ):
        assert problems(run(operations=(change(op_l, standard=std), op_m))) == [(component, missing)]
    other_unit = change(standard(STD_L, person=1), output_unit="PAIR")
    assert problems(run(operations=(change(op_l, standard=other_unit), op_m))) == [
        (C.LABOUR, P.UOM_CONVERSION_MISSING)
    ]
    # REV-1044: an unknown output unit is not the priced one
    unknown = change(standard(STD_L, person=1), output_unit=None)
    assert problems(run(operations=(change(op_l, standard=unknown), op_m))) == [
        (C.LABOUR, P.UOM_CONVERSION_MISSING)
    ]
    in_pairs = tuple(
        change(o, standard=change(o.standard, output_unit="PAIR")) for o in (op_l, op_m) if o.standard
    )
    assert run(operations=in_pairs, output_unit="PAIR").total == D("221.8")
    # REV-1045: flagged for revalidation
    flagged = run(
        operations=(change(op_l, standard=change(standard(STD_L, person=1), revalidation=True)), op_m)
    )
    assert problems(flagged) == [(C.LABOUR, missing)]
    assert [ln.source_id for ln in flagged.lines if ln.problem] == [STD_L]
    # what nobody decided: optional work, alternatives, minutes divided over two classes
    undecided = [(C.LABOUR, P.COMPONENT_POLICY_MISSING)]
    assert problems(run(operations=(change(op_l, optional=True), op_m))) == undecided
    assert problems(run(operations=(change(op_l, skill_classes=(SKILL, TOOL)), op_m))) == undecided
    twins = (change(op_l, alternative_group="g"), change(op_l, id=uid(98), alternative_group="g"), op_m)
    assert problems(run(operations=twins)) == undecided * 2


def test_minutes_measured_on_a_waiting_operation_are_never_dropped() -> None:
    """REV-1046; waiting is in the overhead rate, work is not."""
    undecided = P.COMPONENT_POLICY_MISSING

    def wait(std: StandardIn | None, **over: Any) -> list[tuple[C, P]]:
        return problems(run(operations=(*base().operations, OperationIn(uid(97), "WAIT", std, **over))))

    assert wait(None) == wait(standard(uid(96))) == wait(standard(uid(96), None, None, None, None)) == []
    assert wait(standard(uid(96), person=5)) == [(C.LABOUR, undecided)]
    assert wait(standard(uid(96), machine=5)) == [(C.MACHINE, undecided)]
    assert wait(standard(uid(96), sp=5, sm=5)) == [(C.SETUP_LABOUR, undecided), (C.SETUP_MACHINE, undecided)]
    assert wait(None, ambiguous=True) == [(C.LABOUR, P.TIME_STANDARD_MISSING)]
    only = OperationIn(uid(97), "WAIT", standard(uid(96), person=5))
    assert len(problems(run(operations=(only,)))) == 2  # no work at all, and the measured minutes


OVERHEAD = RateIn(uid(99), "OVERHEAD", None, D(4), START, card_id=uid(98), revision_no=2)


def shipped(**over: Any) -> pure.Calculation:
    """The shipped policy with an overhead rate of 4, and 6 minutes of set-up labour."""
    op_l, op_m = base().operations
    op_l = dataclasses.replace(op_l, standard=standard(STD_L, person="1.25", sp=6))
    data: dict[str, Any] = {"operations": (op_l, op_m), "rates": (*base().rates, OVERHEAD), **over}
    return run(policy.CURRENT, **data)


@pytest.mark.parametrize(
    ("quantity", "total", "per_unit"),
    [
        # set-up 6 x 10 + 4 x 20 + overhead on it 6 x 4 = 164, whatever the quantity
        # 1: 23.1 + 1.6667 (0.5 x 3.3333 = 1.66665) + 12.5 + 10 + 5 + 164
        (1, "216.2667", "216.2667"),
        # 3: 221.8 (see base) + set-up labour 60 + overhead (3.75 + 6) x 4 = 39
        (3, "320.8", "106.9333"),
        # 1000: 23100 + 1666.65 + 12500 + 10000 + 5000 + 164
        (1000, "52430.65", "52.4307"),
    ],
)
def test_golden_the_shipped_policy_gives_a_complete_estimate(
    quantity: int, total: str, per_unit: str
) -> None:
    result = shipped(quantity=D(quantity))
    assert result.complete and result.total == D(total)
    assert pure.unit_cost(result.total, D(quantity)) == D(per_unit)
    lines = {ln.component: (ln.input_qty, ln.amount) for ln in result.lines}
    assert lines[C.SETUP_LABOUR] == (D(6), D(60)) and lines[C.SETUP_MACHINE] == (D(4), D(80))
    assert lines[C.OVERHEAD] == (D("1.25") * quantity + 6, (D("1.25") * quantity + 6) * 4)
    # in the overhead rate: no line, so no zero either
    assert not {C.TOOLING, C.PACKAGING, C.FIXED_ORDER} & set(lines)


def test_the_shipped_policy_and_what_an_estimate_says_about_the_overhead_rate() -> None:
    assert policy.CURRENT.setup_batches == 1 and policy.SMALL_GROUP_BELOW == 3
    charges = dict(policy.CURRENT.charges)
    assert charges.pop(policy.OpenComponent.OVERHEAD) == policy.Charge.PER_LABOUR_MINUTE
    assert set(charges.values()) == {policy.Charge.IN_OVERHEAD_RATE}
    assert policy.in_overhead_rate(policy.RULE_VERSION) == sorted(charges, key=list(charges).index)
    for old in (None, "", "p10-standard-cost-3"):
        assert policy.in_overhead_rate(old) == []
    # they are paid with the overhead rate, so without that rate there is no total
    assert problems(shipped(rates=base().rates)) == [(C.OVERHEAD, P.RATE_MISSING)]
    waiting = OperationIn(uid(97), "WAIT", dataclasses.replace(standard(uid(96)), wait_min=D(30)))
    assert shipped(operations=(*base().operations, waiting)).complete


def test_a_component_without_a_policy_is_a_named_problem() -> None:
    """Not the shipped policy: what an answer of the employer could open again."""
    charges = dict.fromkeys(policy.OpenComponent, policy.Charge.NOT_APPROVED)
    pol = policy.CostPolicy(charges=charges, setup_batches=None)
    waiting = OperationIn(uid(97), "WAIT", None)
    result = run(pol, operations=(*base().operations, waiting))
    named = [C.SETUP_MACHINE, C.TOOLING, C.PACKAGING, C.FIXED_ORDER, C.OVERHEAD, C.OVERHEAD]
    assert problems(result) == [(c, P.COMPONENT_POLICY_MISSING) for c in named]
    assert all(ln.amount is None for ln in result.lines if ln.problem)


# ------------------------------------------------------------------------------------------------ overhead
CARD, RATE_O = uid(98), uid(99)


def overhead_of(rate: Any = "4", **over: Any) -> tuple[Any, ...]:
    """The one overhead line of the example, with the shipped rule for it."""
    rates = tuple(base().rates)
    if rate is not None:
        rates += (RateIn(RATE_O, "OVERHEAD", None, D(rate), START, card_id=CARD, revision_no=2),)
    pol = dataclasses.replace(
        POLICY, charges={**POLICY.charges, policy.OpenComponent.OVERHEAD: policy.Charge.PER_LABOUR_MINUTE}
    )
    result = run(pol, **{"rates": rates, **over})
    (ln,) = [ln for ln in result.lines if ln.component == C.OVERHEAD]
    if ln.problem is None:
        assert (ln.source_id, ln.source_revision_no, ln.rate_id) == (CARD, 2, RATE_O)
    else:
        assert (ln.source_id, ln.source_revision_no, ln.rate_id) == (None, None, None) and not result.complete
    return ln.input_qty, ln.problem, ln.amount, result.total


def test_golden_overhead_is_the_rate_times_the_minutes_of_all_labour() -> None:
    """3.75 minutes at 4 = 15 on top of 221.8. 6 minutes of set-up labour are charged as labour (60) and
    are in the driver, (3.75 + 6) x 4 = 39; so is a second operation."""
    op_l, op_m = base().operations
    assert overhead_of() == (D("3.75"), None, D("15.0000"), D("236.8"))
    with_setup = dataclasses.replace(op_l, standard=standard(STD_L, person="1.25", sp=6))
    assert overhead_of(operations=(with_setup, op_m)) == (D("9.75"), None, D("39.0000"), D("320.8"))
    second = OperationIn(uid(97), "MANUAL", standard(uid(96), person=1), (SKILL,))
    assert overhead_of(operations=(op_l, second, op_m))[:3] == (D("6.75"), None, D("27.0000"))
    assert overhead_of("0.33335")[2] == D("1.2501")  # 1.2500625, half up, once


def test_overhead_without_a_rate_or_with_unknown_minutes_is_a_problem_and_never_zero() -> None:
    op_l, op_m = base().operations
    assert overhead_of(None) == (D("3.75"), P.RATE_MISSING, None, None)
    late = RateIn(RATE_O, "OVERHEAD", None, D(4), dt.date(2020, 2, 2), card_id=CARD, revision_no=2)
    assert overhead_of(None, rates=(*base().rates, late))[1] == P.RATE_MISSING
    assert overhead_of(str(pure.MAX_AMOUNT + 1))[1] == P.RATE_MISSING  # stored before the limit
    for std in (None, standard(STD_L, person=None), standard(STD_L, person=1, sp=None)):
        unknown = dataclasses.replace(op_l, standard=std)
        assert overhead_of(operations=(unknown, op_m)) == (None, P.TIME_STANDARD_MISSING, None, None)
    unclear = dataclasses.replace(op_l, optional=True)
    assert overhead_of(operations=(unclear, op_m))[:2] == (None, P.COMPONENT_POLICY_MISSING)
    # no labour at all: a known zero, and still not without a rate
    assert overhead_of(operations=(op_m,))[:3] == (D(0), None, D("0.0000"))
    assert overhead_of(None, operations=(op_m,))[:2] == (D(0), P.RATE_MISSING)
    # minutes are known while the labour rate is not: only the labour line lacks a rate
    only_overhead = (
        base().rates[1],
        RateIn(RATE_O, "OVERHEAD", None, D(4), START, card_id=CARD, revision_no=2),
    )
    assert overhead_of(None, rates=only_overhead) == (D("3.75"), None, D("15.0000"), None)


def test_the_overhead_rate_is_not_in_the_hash_but_its_revision_is() -> None:
    def hashed(amount: str, pk: uuid.UUID = RATE_O) -> str:
        rate = RateIn(pk, "OVERHEAD", None, D(amount), START, card_id=CARD, revision_no=2)
        return run(policy.CURRENT, rates=(*base().rates, rate)).input_hash

    assert hashed("4") == hashed("5") != hashed("4", uid(77))


# ------------------------------------------------------------------------------------------------ properties
amounts = st.decimals(min_value=0, max_value=10**6, places=4)
minutes = st.none() | st.decimals(min_value=0, max_value=500, places=4)


@st.composite
def cases(draw: st.DrawFn) -> CostInputs:
    n = draw(st.integers(1, 5))
    m = draw(st.integers(1, 4))
    nets = st.none() | st.decimals(min_value=0, max_value=50, places=6)
    waste = st.none() | st.decimals(min_value=0, max_value=1, places=6)
    materials, prices = [], []
    for i in range(n):
        net, rate = draw(nets), draw(waste)
        line = LineIn(uid(1000 + i), PART, str(uid(2000 + i)), None, None, "SQM", net, rate)
        materials.append(MaterialIn(line, 1))
        if draw(st.integers(0, 9)):
            prices.append(PriceIn(uid(3000 + i), str(uid(2000 + i)), "SQM", draw(amounts), START))
    operations = tuple(
        OperationIn(
            uid(4000 + i),
            draw(st.sampled_from(["MANUAL", "MACHINE", "SETUP"])),
            StandardIn(
                uid(5000 + i), 1, "PIECE", draw(minutes), draw(minutes), draw(minutes), draw(minutes), D(0)
            ),
            (SKILL,),
            (TOOL,),
        )
        for i in range(m)
    )
    return base(
        materials=tuple(materials),
        prices=tuple(prices),
        operations=operations,
        quantity=D(draw(st.integers(1, 10**5))),
        rates=(
            RateIn(RATE_L, "LABOUR", SKILL, draw(amounts), START),
            RateIn(RATE_M, "MACHINE", TOOL, draw(amounts), START),
        ),
    )


@hyp(max_examples=150, deadline=None)
@given(cases(), st.randoms(use_true_random=False), st.booleans())
def test_order_never_matters_and_the_total_is_the_sum_of_the_lines(
    inp: CostInputs, rnd: random.Random, closed: bool
) -> None:
    pol = POLICY if closed else policy.CURRENT
    result = calculate(inp, pol, rule_version=RULE)

    def mixed(rows: Any) -> tuple[Any, ...]:
        out = list(rows)
        rnd.shuffle(out)
        return tuple(out)

    names = ("nodes", "materials", "operations", "prices", "rates")
    shuffled: dict[str, Any] = {n: mixed(getattr(inp, n)) for n in names}
    again = dataclasses.replace(inp, **shuffled)
    assert calculate(again, pol, rule_version=RULE) == result
    for ln in result.lines:
        assert (ln.amount is None) is (ln.problem is not None)
        assert ln.amount is None or ln.amount == ln.amount.quantize(D("0.0001"))
    if result.problems:
        assert result.total is None
    else:
        assert result.total == sum((ln.amount for ln in result.lines if ln.amount is not None), D(0))
    if not closed:
        assert result.total is None


@hyp(max_examples=100, deadline=None)
@given(
    st.lists(st.tuples(amounts, st.decimals(min_value=1, max_value=10**5, places=4)), min_size=1, max_size=9)
)
def test_a_group_rate_lies_between_the_rates_of_its_members(rows: list[tuple[Decimal, Decimal]]) -> None:
    rate = pure.group_rate(rows)
    assert rate == pure.group_rate(reversed(rows))
    each = [a / m for a, m in rows]
    assert min(each) - D("0.0001") <= rate <= max(each) + D("0.0001")


def test_golden_group_rate() -> None:
    # (1000 + 2000) / (100 + 50) = 20, not the mean of 10 and 40
    assert pure.group_rate([(D(1000), D(100)), (D(2000), D(50))]) == D("20.0000")
    assert pure.group_rate([(D(2), D(3))]) == D("0.6667")
    bad: list[list[tuple[Decimal, Decimal]]] = [[], [(D(1), D(0))], [(D(-1), D(1))], [(D("NaN"), D(1))]]
    for rows in bad:
        with pytest.raises(ValueError, match=r"group|amounts"):
            pure.group_rate(rows)


# ------------------------------------------------------------------------------------------------ hash
def test_the_hash_names_the_inputs_but_no_amount() -> None:
    first = run().input_hash
    assert run().input_hash == first and len(first) == 64
    rate_l, rate_m = base().rates
    # an amount could be found by trying, so it is not covered; its revision id is
    assert run(rates=(dataclasses.replace(rate_l, amount=D(11)), rate_m)).input_hash == first
    changes: list[dict[str, Any]] = [
        {"rates": (dataclasses.replace(rate_l, id=uid(96)), rate_m)},
        {"quantity": D(4)},
        {"as_of": dt.date(2020, 2, 2)},
        {"bom_revision_id": uid(95)},
        {"materials": base().materials[:1]},
    ]
    hashes = {run(**c).input_hash for c in changes}
    hashes.add(calculate(base(), POLICY, rule_version="other").input_hash)
    assert len(hashes | {first}) == len(changes) + 2


# ------------------------------------------------------------------------------------------------ contracts
def test_state_machines_and_reasons_match_the_database_and_the_error_codes() -> None:
    m1002: Any = next(
        import_module(f"platform_core.migrations.{p.stem}")
        for p in (import_module("pathlib").Path(__file__).parents[1] / "migrations").glob("1002_*.py")
    )
    assert machines.EDGES == {t: tuple(m1002.LIFECYCLES[t]) for t in machines.EDGES}
    assert set(refusals.REASON_CODE) == set(refusals.R10)
    for reason, code in refusals.REASON_CODE.items():
        exc = refusals.error(reason, field="x")
        assert exc.code == code and [e.code for e in exc.errors] == [reason.value]
    assert refusals.REASON_CODE[refusals.R10.COSTING_METHOD_NOT_APPROVED] == ErrorCode.RULE_NOT_APPROVED


def test_the_group_threshold_is_one_value(monkeypatch: pytest.MonkeyPatch) -> None:
    # P10-D8, PROVISIONAL: fewer than 3
    assert [policy.pay_restricted(n, flagged_small=False) for n in (1, 2, 3, 4)] == [True, True, False, False]
    monkeypatch.setattr(policy, "SMALL_GROUP_BELOW", None)
    assert policy.pay_restricted(1000, flagged_small=False)  # no threshold: every group
    monkeypatch.setattr(policy, "SMALL_GROUP_BELOW", 5)
    got = [policy.pay_restricted(n, flagged_small=False) for n in (1, 4, 5, 6)]
    assert got == [True, True, False, False]
    assert policy.pay_restricted(6, flagged_small=True)
