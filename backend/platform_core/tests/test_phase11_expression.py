"""PHASE_11 / 11.3 part A: checker and interpreter of the rule expression, with properties (hypothesis).

Invented inputs and units only. The last test compares the checker with the database guard of 1102."""

from __future__ import annotations

import ast
import decimal
import json
from collections.abc import Callable, Mapping
from datetime import date
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
from django.db import connection
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from platform_core.engine.errors import AleekhanError
from platform_core.rules import expression as X
from platform_core.rules import refusals
from platform_core.rules.refusals import R11, REASON_CODE

KG = "syn_kg"
INPUTS = X.parse_inputs(
    [
        {"key": "syn_dec", "value_type": "DECIMAL", "uom": None},
        {"key": "syn_int", "value_type": "INTEGER", "uom": None},
        {"key": "syn_mass", "value_type": "DECIMAL", "uom": KG},
        {"key": "syn_flag", "value_type": "BOOLEAN", "uom": None},
        {"key": "syn_day", "value_type": "DATE", "uom": None},
        {"key": "syn_text", "value_type": "TEXT", "uom": None},
    ]
)
RUN_TIME = {R11.RULE_DIVISION_BY_ZERO, R11.RULE_RESULT_OUT_OF_RANGE}  # all that a checked rule can answer
Tree = dict[str, Any]


def lit(v: str, uom: str | None = None) -> Tree:
    return {"op": "LITERAL", "literal": v, **({"uom": uom} if uom else {})}


def var(v: str) -> Tree:
    return {"op": "VARIABLE", "variable": v}


def op(name: str, *args: Tree) -> Tree:
    return {"op": name, "args": list(args)}


def run(tree: Any, kind: str = "DECIMAL", uom: str | None = None, **values: Any) -> str | None:
    c = X.compile_expression(tree, INPUTS, X.result_type(kind, uom))
    out = X.evaluate(c, values)
    return None if out is None else X.format_value(out, kind)


def refused(tree: Any, reason: R11, kind: str = "DECIMAL", uom: str | None = None, **values: Any) -> None:
    with pytest.raises(AleekhanError) as exc:
        run(tree, kind, uom, **values)
    assert exc.value.errors[0].code == reason, exc.value.errors


# ------------------------------------------------------------------------------------------------ examples
D = Decimal


@pytest.mark.parametrize(
    ("tree", "kind", "expected"),
    [
        (op("ADD", lit("0.1"), lit("0.2")), "DECIMAL", "0.3"),
        (op("SUBTRACT", lit("1"), lit("1")), "DECIMAL", "0"),
        (op("DIVIDE", lit("2"), lit("3")), "DECIMAL", "0.666667"),
        (op("ROUND", lit("2.5")), "INTEGER", "3"),
        (op("ROUND", lit("-2.5")), "INTEGER", "-3"),
        (op("ROUND", lit("1.005"), lit("2")), "DECIMAL", "1.01"),
        (op("MIN", lit("3"), lit("-1"), lit("2")), "INTEGER", "-1"),
        (op("MAX", var("syn_int"), lit("2")), "INTEGER", "4"),
        (op("GT", var("syn_day"), lit("2030-01-01")), "BOOLEAN", "true"),
        (op("EQ", var("syn_text"), lit("x'; DROP TABLE t; --")), "BOOLEAN", "false"),
        (op("IF", var("syn_flag"), lit("a"), lit("b")), "TEXT", "a"),
        (
            op("IF", op("EQ", var("syn_int"), lit("0")), lit("0"), op("DIVIDE", lit("8"), var("syn_int"))),
            "DECIMAL",
            "2",
        ),
        (op("OR", var("syn_flag"), op("EQ", op("DIVIDE", lit("1"), lit("0")), lit("1"))), "BOOLEAN", "true"),
    ],
)
def test_examples(tree: Tree, kind: str, expected: str) -> None:
    values: dict[str, Any] = {"syn_int": D(4), "syn_day": date(2030, 1, 2), "syn_text": "x", "syn_flag": True}
    assert run(tree, kind, **values) == expected


@pytest.mark.parametrize(
    ("tree", "kind", "uom", "reason"),
    [
        (op("ADD", var("syn_mass"), lit("1")), "DECIMAL", KG, R11.RULE_UOM_MISMATCH),
        (op("MULTIPLY", var("syn_mass"), var("syn_mass")), "DECIMAL", KG, R11.RULE_UOM_MISMATCH),
        (var("syn_mass"), "DECIMAL", None, R11.RULE_UOM_MISMATCH),
        (op("DIVIDE", lit("1"), var("syn_mass")), "DECIMAL", None, R11.RULE_UOM_MISMATCH),
        (op("ADD", var("syn_day"), lit("1")), "DATE", None, R11.RULE_TYPE_MISMATCH),
        (op("GT", var("syn_text"), lit("a")), "BOOLEAN", None, R11.RULE_TYPE_MISMATCH),
        (op("EQ", lit("1"), lit("1")), "BOOLEAN", None, R11.RULE_TYPE_MISMATCH),
        (var("syn_dec"), "INTEGER", None, R11.RULE_TYPE_MISMATCH),
        (op("ROUND", var("syn_dec"), var("syn_int")), "DECIMAL", None, R11.RULE_TYPE_MISMATCH),
        (op("ADD", var("syn_dec"), lit("1e5")), "DECIMAL", None, R11.RULE_TYPE_MISMATCH),
        (op("ADD", var("syn_dec"), lit("NaN")), "DECIMAL", None, R11.RULE_TYPE_MISMATCH),
        (var("not_given"), "DECIMAL", None, R11.RULE_EXPRESSION_INVALID),
        (op("EVAL", lit("1")), "DECIMAL", None, R11.RULE_EXPRESSION_INVALID),
        (op("NOT", var("syn_flag"), var("syn_flag")), "BOOLEAN", None, R11.RULE_EXPRESSION_INVALID),
        ({"op": "ADD", "args": [var("syn_dec")] * 17}, "DECIMAL", None, R11.RULE_EXPRESSION_INVALID),
        ({**lit("1"), "sql": "select 1"}, "DECIMAL", None, R11.RULE_EXPRESSION_INVALID),
        ("1 + 1", "DECIMAL", None, R11.RULE_EXPRESSION_INVALID),
        (None, "DECIMAL", None, R11.RULE_EXPRESSION_INVALID),
    ],
)
def test_refused_trees(tree: Any, kind: str, uom: str | None, reason: R11) -> None:
    refused(tree, reason, kind, uom)


def test_units_of_products_and_ratios() -> None:
    m: dict[str, Any] = {"syn_mass": D(6), "syn_int": D(2)}
    assert run(op("MULTIPLY", var("syn_mass"), var("syn_int")), uom=KG, **m) == "12"
    assert run(op("DIVIDE", var("syn_mass"), var("syn_int")), uom=KG, **m) == "3"
    assert run(op("DIVIDE", var("syn_mass"), lit("4", KG)), **m) == "1.5"


def test_depth_nodes_and_a_tree_that_contains_itself() -> None:
    def chain(n: int) -> Tree:
        tree = var("syn_flag")
        for _ in range(n - 1):
            tree = op("NOT", tree)
        return tree

    assert run(chain(X.MAX_DEPTH), "BOOLEAN", syn_flag=True) == "false"
    refused(chain(X.MAX_DEPTH + 1), R11.RULE_EXPRESSION_INVALID, "BOOLEAN")
    wide = {"op": "ADD", "args": [{"op": "ADD", "args": [var("syn_dec")] * 16}] * 16}
    assert run(wide, syn_dec=D(1)) == "256"
    refused({"op": "ADD", "args": [wide, wide]}, R11.RULE_EXPRESSION_INVALID)
    loop: Tree = {"op": "NOT", "args": []}
    loop["args"].append(loop)
    refused(loop, R11.RULE_EXPRESSION_INVALID, "BOOLEAN")


def test_run_time_refusals_are_never_a_default() -> None:
    refused(op("DIVIDE", lit("1"), var("syn_dec")), R11.RULE_DIVISION_BY_ZERO, syn_dec=D(0))
    big = lit("9" * 18)
    refused(op("ADD", big, big), R11.RULE_RESULT_OUT_OF_RANGE)


def test_unknown_values_follow_three_valued_logic() -> None:
    known: dict[str, Any] = {"syn_flag": False}
    q = op("EQ", var("syn_text"), lit("a"))  # syn_text is unknown
    assert run(q, "BOOLEAN", **known) is None
    assert run(op("AND", q, var("syn_flag")), "BOOLEAN", **known) == "false"
    assert run(op("OR", q, var("syn_flag")), "BOOLEAN", **known) is None
    assert run(op("OR", q, op("NOT", var("syn_flag"))), "BOOLEAN", **known) == "true"
    assert run(op("NOT", q), "BOOLEAN", **known) is None


def test_the_engine_contains_no_way_to_run_text() -> None:
    root = Path(X.__file__).parent
    banned = {"eval", "exec", "compile", "__import__", "globals", "getattr"}
    for path in root.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                used = banned & {node.func.id}
                # getattr reads model columns in effective/lifecycle; the interpreter must not use it at all
                assert not used - ({"getattr"} if path.name != "expression.py" else set()), (path.name, used)


# ---------------------------------------------------------------------------------------------- properties
numbers = st.decimals(-(10**6), 10**6, places=3, allow_nan=False).map(lambda d: d.normalize())
texts = numbers.map(lambda d: X.format_value(d + 0, "DECIMAL"))


def _num(uom: str | None) -> Callable[[st.SearchStrategy[Tree]], st.SearchStrategy[Tree]]:
    def extend(inner: st.SearchStrategy[Tree]) -> st.SearchStrategy[Tree]:
        pair = st.tuples(inner, inner)
        out = [
            pair.flatmap(
                lambda p: st.sampled_from(["ADD", "SUBTRACT", "MIN", "MAX"]).map(lambda o: op(o, *p))
            ),
            inner.map(lambda a: op("ROUND", a, lit("3"))),
            st.tuples(inner, texts).map(lambda p: op("MULTIPLY", p[0], lit(p[1]))),
            st.tuples(inner, texts).map(lambda p: op("DIVIDE", p[0], lit(p[1]))),
            st.tuples(booleans, inner, inner).map(lambda p: op("IF", *p)),
        ]
        return st.one_of(out)

    return extend


atoms = st.one_of(
    st.sampled_from(["LT", "LTE", "GT", "GTE", "EQ", "NE"]).flatmap(
        lambda o: st.one_of(
            texts.map(lambda t: op(o, var("syn_dec"), lit(t))),
            texts.map(lambda t: op(o, var("syn_mass"), lit(t, KG))),
            st.dates().map(lambda d: op(o, var("syn_day"), lit(d.isoformat()))),
        )
    ),
    st.just(var("syn_flag")),
)
booleans = st.recursive(
    atoms,
    lambda b: st.one_of(
        b.map(lambda a: op("NOT", a)),
        st.tuples(st.sampled_from(["AND", "OR"]), b, b).map(lambda t: op(t[0], t[1], t[2])),
    ),
    max_leaves=6,
)
plain = st.recursive(
    st.one_of(texts.map(lit), st.sampled_from([var("syn_dec"), var("syn_int")])), _num(None), max_leaves=12
)
masses = st.recursive(
    st.one_of(texts.map(lambda t: lit(t, KG)), st.just(var("syn_mass"))), _num(KG), max_leaves=12
)
values_ = st.fixed_dictionaries(
    {
        "syn_dec": numbers,
        "syn_int": st.integers(-(10**6), 10**6).map(Decimal),
        "syn_mass": numbers,
        "syn_flag": st.booleans(),
        "syn_day": st.dates(),
        "syn_text": st.just("x"),
    }
)
well_typed = st.one_of(
    plain.map(lambda t: (t, X.Ty("DECIMAL"))),
    masses.map(lambda t: (t, X.Ty("DECIMAL", KG))),
    booleans.map(lambda t: (t, X.Ty("BOOLEAN"))),
)
MANY = settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow])


def outcome(c: X.Compiled, values: Mapping[str, Any]) -> Any:
    try:
        return X.evaluate(c, values)
    except AleekhanError as exc:
        assert exc.errors[0].code in RUN_TIME, exc.errors
        return exc.errors[0].code


@MANY
@given(well_typed, values_)
def test_a_well_typed_rule_gives_its_type_or_a_known_refusal(t: tuple[Tree, X.Ty], v: dict[str, Any]) -> None:
    tree, ty = t
    c = X.compile_expression(tree, INPUTS, ty)
    out = outcome(c, v)
    if not isinstance(out, str):
        assert isinstance(out, bool) if ty.kind == "BOOLEAN" else isinstance(out, Decimal)
        text = X.format_value(out, ty.kind)
        assert X.parse_value(text, ty.kind, where="x") == out  # canonical and lossless
    with decimal.localcontext() as ctx:  # the surroundings do not change a result
        ctx.prec, ctx.rounding = 3, decimal.ROUND_UP
        assert outcome(X.compile_expression(tree, INPUTS, ty), v) == out


@MANY
@given(st.lists(numbers, min_size=2, max_size=8), st.sampled_from(["ADD", "SUBTRACT", "MULTIPLY"]))
def test_arithmetic_is_exact(xs: list[Decimal], name: str) -> None:
    xs = xs if name == "ADD" else xs[:2]
    out = X.evaluate(
        X.compile_expression(
            op(name, *(lit(X.format_value(x + 0, "DECIMAL")) for x in xs)), INPUTS, X.Ty("DECIMAL")
        ),
        {},
    )
    fr = [Fraction(x) for x in xs]
    want = sum(fr) if name == "ADD" else fr[0] - fr[1] if name == "SUBTRACT" else fr[0] * fr[1]
    assert isinstance(out, Decimal) and Fraction(out) == want


junk = st.recursive(
    st.one_of(st.none(), st.booleans(), st.integers(), st.text(max_size=5), st.floats(), texts.map(lit)),
    lambda i: st.one_of(
        st.lists(i, max_size=4),
        st.dictionaries(st.sampled_from(["op", "literal", "variable", "uom", "args", "x"]), i, max_size=5),
        st.tuples(st.sampled_from([*X.ARITY, "EVAL"]), st.lists(i, max_size=3)).map(
            lambda t: {"op": t[0], "args": t[1]}
        ),
    ),
    max_leaves=15,
)


@MANY
@given(junk, st.sampled_from(["DECIMAL", "INTEGER", "BOOLEAN", "DATE", "TEXT"]))
def test_anything_else_is_a_validation_refusal(tree: Any, kind: str) -> None:
    try:
        X.compile_expression(tree, INPUTS, X.Ty(kind))
    except AleekhanError as exc:
        assert str(exc.code) == "VALIDATION_FAILED"


@pytest.mark.django_db
@settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(st.one_of(well_typed.map(lambda t: t[0]), junk))
def test_what_the_checker_accepts_the_database_accepts(tree: Any) -> None:
    accepted = False
    for kind, uom in (("DECIMAL", None), ("DECIMAL", KG), ("BOOLEAN", None), ("TEXT", None), ("DATE", None)):
        try:
            X.compile_expression(tree, INPUTS, X.Ty(kind, uom))
            accepted = True
        except AleekhanError:
            pass
    if accepted:
        with connection.cursor() as cur:
            cur.execute("SELECT phase11_expr_problem(%s::jsonb)", [json.dumps(tree)])
            assert cur.fetchone()[0] is None


# ------------------------------------------------------------------------------------------ refusal catalogue
GOLDEN = Path(__file__).parent / "golden" / "phase11_refusals.golden.json"


def test_refusal_reasons_equal_the_reviewed_golden() -> None:
    assert json.loads(GOLDEN.read_text(encoding="utf-8")) == {
        r.value: str(c.value) for r, c in REASON_CODE.items()
    }


def test_an_undecided_proposal_is_named_without_a_decision_number() -> None:
    exc = refusals.ProposalNotDecided("PHASE_06_GATE")
    assert str(exc.code) == "RULE_NOT_APPROVED" and not getattr(exc, "decision_id", "")
    assert [(e.field, e.code) for e in exc.errors] == [
        ("", "PROPOSAL_NOT_DECIDED"),
        ("pending_proposal", "PHASE_06_GATE"),
    ]
