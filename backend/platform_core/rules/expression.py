"""Typed expression tree of a rule (PHASE_11, D10): checker and interpreter. Pure: no database, no clock.

The input is the JSON tree of the contract (``RuleExpression``). It is **data**: every node is matched against
the closed table :data:`ARITY` and handled by our own code. Nothing is ever compiled, imported, formatted into
SQL or handed to ``eval`` / ``exec``; a text literal stays a text.

:func:`compile_expression` -> :class:`Compiled` (typed nodes) or a refusal; :func:`evaluate` runs only
compiled trees. A published rule therefore cannot fail on a type; what can still happen is a division by zero
or a result outside the storable range, and both are refusals, never a default value.

Types and units
* Numbers are DECIMAL or INTEGER; INTEGER fits where DECIMAL is expected, not the other way (use ROUND).
  TEXT and ENUM compare with each other. There is no date arithmetic.
* A literal has no type in the contract. It takes the type of its context: the operator, the other arguments
  or the result. If the context has none (two constants compared) the tree is refused.
* A unit is a label that must be **equal**; nothing is converted and no compound unit is built. ADD, SUBTRACT,
  MIN, MAX, IF and comparisons need the same unit on both sides; a literal without ``uom`` has none. MULTIPLY
  allows one argument with a unit. DIVIDE allows a divisor without unit, or the same unit (result: none).
* ``uom`` on an inner node is a statement of the author and must match the computed unit.

Numbers: :class:`~decimal.Decimal` in a private context (60 digits), never float, independent of the
caller's context. |x| < 10^18 at every node. ROUND is half up, 0..6 digits (TECHNICAL DEFAULT). A DECIMAL
result is stored with 6 digits like every quantity of the system, half up.

Unknown values (``None``) exist only for form conditions: they follow three-valued logic (a comparison with an
unknown value is unknown; ``false AND unknown`` = false). Rules get every input or are refused before.
AND, OR and IF evaluate from left to right and stop early, so ``IF(x = 0, 0, 1 / x)`` is safe.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Context, Decimal, DivisionByZero, InvalidOperation, Overflow
from enum import StrEnum
from typing import Any, Final

from .models import RuleValueType as VT
from .refusals import R11, refuse

MAX_DEPTH: Final = 32  # = phase11_expr_problem
MAX_NODES: Final = 500  # TECHNICAL DEFAULT
MAX_LITERAL: Final = 100
MAX_INPUTS: Final = 32
MAX_ARGS: Final = 16
MAX_DIGITS: Final = 6
LIMIT: Final = Decimal(10) ** 18
KEY_RE: Final = re.compile(r"[a-z][a-z0-9_]{2,63}")
INTEGER_RE: Final = re.compile(r"0|-?[1-9][0-9]{0,17}")
DECIMAL_RE: Final = re.compile(r"-?(0|[1-9][0-9]{0,17})(\.[0-9]{1,6})?")
DATE_RE: Final = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
NODE_KEYS: Final = frozenset({"op", "literal", "variable", "uom", "args"})
_CTX: Final = Context(
    prec=60, rounding=ROUND_HALF_UP, Emin=-999, Emax=999, traps=[InvalidOperation, DivisionByZero, Overflow]
)

ARITHMETIC: Final = ("ADD", "SUBTRACT", "MULTIPLY", "DIVIDE", "ROUND")
EQUALITY: Final = ("EQ", "NE")
ORDERING: Final = ("LT", "LTE", "GT", "GTE")
LOGIC: Final = ("AND", "OR", "NOT")
CHOICE: Final = ("MIN", "MAX")
ARITY: Final[Mapping[str, tuple[int, int]]] = {
    "LITERAL": (0, 0),
    "VARIABLE": (0, 0),
    "NOT": (1, 1),
    "ROUND": (1, 2),
    "IF": (3, 3),
    **{op: (2, 2) for op in ("SUBTRACT", "DIVIDE", *EQUALITY, *ORDERING)},
    **{op: (2, MAX_ARGS) for op in ("ADD", "MULTIPLY", "MIN", "MAX", "AND", "OR")},
}

type Value = Decimal | bool | str | date


class Cls(StrEnum):
    NUMBER = "NUMBER"
    BOOLEAN = "BOOLEAN"
    TEXT = "TEXT"
    DATE = "DATE"


CLASS_OF: Final[Mapping[str, Cls]] = {
    VT.DECIMAL: Cls.NUMBER,
    VT.INTEGER: Cls.NUMBER,
    VT.BOOLEAN: Cls.BOOLEAN,
    VT.TEXT: Cls.TEXT,
    VT.ENUM: Cls.TEXT,
    VT.DATE: Cls.DATE,
}


@dataclass(frozen=True)
class Ty:
    kind: str
    uom: str | None = None

    @property
    def cls(self) -> Cls:
        return CLASS_OF[self.kind]


@dataclass(frozen=True)
class InputSpec:
    key: str
    ty: Ty

    def as_json(self) -> dict[str, Any]:
        return {"key": self.key, "value_type": self.ty.kind, "uom": self.ty.uom}


@dataclass(frozen=True)
class Node:
    """A checked node. ``value`` for LITERAL, ``name`` for VARIABLE."""

    op: str
    ty: Ty
    args: tuple[Node, ...] = ()
    value: Value | None = None
    name: str = ""


@dataclass(frozen=True)
class Compiled:
    root: Node
    inputs: tuple[InputSpec, ...]
    result: Ty
    variables: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class _Raw:
    op: str
    path: str
    cls: Cls | None  # None = decided by the context
    uom: str | None
    literal: str
    variable: str
    args: tuple[_Raw, ...]


# ------------------------------------------------------------------------------------------------ values
def is_clean_text(value: object, max_len: int) -> bool:
    """A str without control characters or lone surrogates (PostgreSQL cannot store NUL or surrogates)."""
    return (
        isinstance(value, str)
        and len(value) <= max_len
        and not any(unicodedata.category(c) in ("Cc", "Cs") for c in value)
    )


def parse_value(text: object, kind: str, *, where: str, reason: R11 = R11.RULE_INPUT_INVALID) -> Value:
    """Canonical text (the forms of ``phase11_canonical_ok``) -> value. Never guesses, never trims."""
    if is_clean_text(text, MAX_LITERAL):
        assert isinstance(text, str)
        if kind == VT.INTEGER and INTEGER_RE.fullmatch(text):
            return Decimal(text)
        if kind == VT.DECIMAL and DECIMAL_RE.fullmatch(text):
            return _norm(Decimal(text))
        if kind == VT.BOOLEAN and text in ("true", "false"):
            return text == "true"
        if kind == VT.DATE and DATE_RE.fullmatch(text):
            try:
                return date.fromisoformat(text)
            except ValueError:
                pass
        if kind == VT.TEXT or (kind == VT.ENUM and text.strip()):
            return text
    refuse(reason, field=where, detail=f"not a canonical {kind} value")


def format_value(value: Value, kind: str) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        if kind == VT.INTEGER:
            return str(int(value))
        text = f"{value:f}"
        return text.rstrip("0").rstrip(".") if "." in text else text
    return value.isoformat() if isinstance(value, date) else value


def _norm(x: Decimal) -> Decimal:
    return Decimal(0) if x.is_zero() else x


def _bounded(x: Decimal) -> Decimal:
    if abs(x) >= LIMIT:
        refuse(R11.RULE_RESULT_OUT_OF_RANGE, detail="a number has more than 18 digits before the point")
    return _norm(x)


def _round(x: Decimal, digits: int) -> Decimal:
    return _bounded(x.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP, context=_CTX))


# ------------------------------------------------------------------------------------------------ inputs
def _uom(raw: object, *, where: str) -> str | None:
    if raw is None:
        return None
    if not is_clean_text(raw, 32) or not str(raw).strip() or str(raw) != str(raw).strip():
        refuse(R11.RULE_EXPRESSION_INVALID, field=where, detail="a unit is a short text without outer spaces")
    return str(raw)


def result_type(kind: object, uom: object, *, where: str = "result_type") -> Ty:
    if kind not in VT.values:
        refuse(R11.RULE_EXPRESSION_INVALID, field=where, detail="unknown value type")
    ty = Ty(str(kind), _uom(uom, where=where))
    if ty.uom is not None and ty.cls is not Cls.NUMBER:
        refuse(R11.RULE_UOM_MISMATCH, field=where, detail="only numbers have a unit")
    return ty


def parse_inputs(raw: object, *, where: str = "inputs") -> tuple[InputSpec, ...]:
    if not isinstance(raw, list) or len(raw) > MAX_INPUTS:
        refuse(R11.RULE_EXPRESSION_INVALID, field=where, detail=f"a list of at most {MAX_INPUTS} inputs")
    out: list[InputSpec] = []
    for i, item in enumerate(raw):
        at = f"{where}[{i}]"
        if not isinstance(item, Mapping) or set(item) - {"key", "value_type", "uom"}:
            refuse(R11.RULE_EXPRESSION_INVALID, field=at, detail="an input is {key, value_type, uom}")
        key = item.get("key")
        if not isinstance(key, str) or not KEY_RE.fullmatch(key):
            refuse(R11.RULE_EXPRESSION_INVALID, field=at, detail="an input key is a system key")
        out.append(InputSpec(key, result_type(item.get("value_type"), item.get("uom"), where=at)))
    if len({i.key for i in out}) != len(out):
        refuse(R11.RULE_EXPRESSION_INVALID, field=where, detail="an input appears twice")
    return tuple(out)


# ------------------------------------------------------------------------------------------------ checker
def compile_expression(
    raw: object, inputs: Iterable[InputSpec], result: Ty, *, where: str = "expression"
) -> Compiled:
    specs = tuple(inputs)
    known = {s.key: s.ty for s in specs}
    seen: set[str] = set()
    tree = _parse(raw, known, where, 1, [0], seen)
    root = _type(tree, known, result.cls)
    if root.ty.cls is not result.cls or (root.ty.kind == VT.DECIMAL and result.kind == VT.INTEGER):
        _mismatch(where, "the expression does not give the result type")
    if root.ty.uom != result.uom:
        _uom_mismatch(where)
    return Compiled(root, specs, result, frozenset(seen))


def _mismatch(where: str, detail: str) -> None:
    refuse(R11.RULE_TYPE_MISMATCH, field=where, detail=detail)


def _uom_mismatch(where: str) -> None:
    refuse(R11.RULE_UOM_MISMATCH, field=where, detail="the units are not the same; nothing is converted")


def _parse(
    raw: object, known: Mapping[str, Ty], path: str, depth: int, count: list[int], seen: set[str]
) -> _Raw:
    """Shape only. Depth is checked on the way down and nodes are counted, so a huge tree, or a Python object
    that contains itself, stops here."""

    def bad(detail: str) -> None:
        refuse(R11.RULE_EXPRESSION_INVALID, field=path, detail=detail)

    count[0] += 1
    if depth > MAX_DEPTH:
        bad(f"more than {MAX_DEPTH} levels")
    if count[0] > MAX_NODES:
        bad(f"more than {MAX_NODES} nodes")
    if not isinstance(raw, Mapping) or set(raw) - NODE_KEYS:
        bad("a node has the keys op, literal, variable, uom, args only")
    assert isinstance(raw, Mapping)
    op = raw.get("op")
    if not isinstance(op, str) or op not in ARITY:
        bad("unknown operator")
    assert isinstance(op, str)
    literal, variable, args = raw.get("literal"), raw.get("variable"), raw.get("args")
    if (literal is not None) != (op == "LITERAL") or (variable is not None) != (op == "VARIABLE"):
        bad("literal belongs to LITERAL and variable to VARIABLE")
    if op == "LITERAL" and not is_clean_text(literal, MAX_LITERAL):
        bad(f"a literal is a text of at most {MAX_LITERAL} characters")
    if op == "VARIABLE" and (not isinstance(variable, str) or variable not in known):
        bad("a variable is a declared input")
    if args is None:
        args = []
    lo, hi = ARITY[op]
    if not isinstance(args, list) or not lo <= len(args) <= hi:
        bad(f"{op} takes {lo} to {hi} arguments")
    uom = _uom(raw.get("uom"), where=path)
    children = tuple(
        _parse(a, known, f"{path}.args[{i}]", depth + 1, count, seen) for i, a in enumerate(args)
    )
    cls: Cls | None
    if op == "LITERAL":
        cls = None
    elif op == "VARIABLE":
        cls = known[str(variable)].cls
        seen.add(str(variable))
    elif op in ARITHMETIC:
        cls = Cls.NUMBER
    elif op in CHOICE or op == "IF":
        cls = _first_cls(children[1:] if op == "IF" else children)
    else:
        cls = Cls.BOOLEAN
    return _Raw(op, path, cls, uom, str(literal or ""), str(variable or ""), children)


def _first_cls(nodes: Iterable[_Raw]) -> Cls | None:
    return next((n.cls for n in nodes if n.cls is not None), None)


def _number(kinds: Iterable[Node]) -> str:
    return VT.INTEGER if all(n.ty.kind == VT.INTEGER for n in kinds) else VT.DECIMAL


def _type(n: _Raw, known: Mapping[str, Ty], want: Cls | None) -> Node:
    """Type one node; ``want`` = the class its context demands (None = the context leaves it open)."""
    if n.cls is not None and want is not None and n.cls is not want:
        _mismatch(n.path, f"{want} expected, {n.cls} given")
    node = _leaf(n, known, want) if not n.args else _inner(n, known, want)
    if n.args and n.uom is not None and n.uom != node.ty.uom:
        _uom_mismatch(n.path)
    return node


def _leaf(n: _Raw, known: Mapping[str, Ty], want: Cls | None) -> Node:
    if n.op == "VARIABLE":
        ty = known[n.variable]
        if n.uom is not None and n.uom != ty.uom:
            _uom_mismatch(n.path)
        return Node(n.op, ty, name=n.variable)
    if want is None:
        _mismatch(n.path, "the type of a constant is unknown here")
    kind: str = VT.DATE if want is Cls.DATE else VT.BOOLEAN if want is Cls.BOOLEAN else VT.TEXT
    if want is Cls.NUMBER:
        kind = VT.INTEGER if INTEGER_RE.fullmatch(n.literal) else VT.DECIMAL
    elif n.uom is not None:
        _uom_mismatch(n.path)
    value = parse_value(n.literal, kind, where=n.path, reason=R11.RULE_TYPE_MISMATCH)
    return Node(n.op, Ty(kind, n.uom), value=value)


def _inner(n: _Raw, known: Mapping[str, Ty], want: Cls | None) -> Node:
    def typed(items: Iterable[_Raw], cls: Cls | None) -> tuple[Node, ...]:
        return tuple(_type(a, known, cls) for a in items)

    def same_uom(items: tuple[Node, ...]) -> str | None:
        if len({a.ty.uom for a in items}) != 1:
            _uom_mismatch(n.path)
        return items[0].ty.uom

    op = n.op
    if op in LOGIC:
        return Node(op, Ty(VT.BOOLEAN), typed(n.args, Cls.BOOLEAN))
    if op in EQUALITY or op in ORDERING:
        cls = _first_cls(n.args)
        if op in ORDERING and cls in (Cls.TEXT, Cls.BOOLEAN):
            _mismatch(n.path, "only numbers and dates have an order")
        args = typed(n.args, cls)
        same_uom(args)
        return Node(op, Ty(VT.BOOLEAN), args)
    if op == "IF":
        cond = _type(n.args[0], known, Cls.BOOLEAN)
        a, b = typed(n.args[1:], n.cls or want)
        uom = same_uom((a, b))
        kind = _number((a, b)) if a.ty.cls is Cls.NUMBER else (a.ty.kind if a.ty == b.ty else VT.TEXT)
        return Node(op, Ty(kind, uom), (cond, a, b))
    if op in CHOICE:
        args = typed(n.args, n.cls or want)
        if args[0].ty.cls not in (Cls.NUMBER, Cls.DATE):
            _mismatch(n.path, "only numbers and dates have an order")
        kind = _number(args) if args[0].ty.cls is Cls.NUMBER else VT.DATE
        return Node(op, Ty(kind, same_uom(args)), args)
    if op == "ROUND":
        x = _type(n.args[0], known, Cls.NUMBER)
        digits = 0
        if len(n.args) == 2:
            d = n.args[1]
            if d.op != "LITERAL" or d.uom is not None or not re.fullmatch(f"[0-{MAX_DIGITS}]", d.literal):
                _mismatch(d.path, f"the digits are a constant from 0 to {MAX_DIGITS}")
            digits = int(d.literal)
        ty = Ty(VT.DECIMAL if digits else VT.INTEGER, x.ty.uom)
        return Node(op, ty, (x,), value=Decimal(digits))
    args = typed(n.args, Cls.NUMBER)
    if op == "MULTIPLY":
        units = [a.ty.uom for a in args if a.ty.uom is not None]
        if len(units) > 1:
            _uom_mismatch(n.path)
        return Node(op, Ty(_number(args), units[0] if units else None), args)
    if op == "DIVIDE":
        a, b = args
        if b.ty.uom is not None and b.ty.uom != a.ty.uom:
            _uom_mismatch(n.path)
        return Node(op, Ty(VT.DECIMAL, a.ty.uom if b.ty.uom is None else None), args)
    return Node(op, Ty(_number(args), same_uom(args)), args)  # ADD, SUBTRACT


# ------------------------------------------------------------------------------------------------ interpreter
def evaluate(compiled: Compiled, values: Mapping[str, Value | None]) -> Value | None:
    """The result as a value of ``compiled.result``. A missing key counts as unknown (``None``)."""
    out = _eval(compiled.root, values)
    if isinstance(out, Decimal) and compiled.result.kind == VT.DECIMAL:
        return _round(out, MAX_DIGITS)
    return out


def _dec(value: Value | None) -> Decimal:
    assert isinstance(value, Decimal)  # guaranteed by the checker
    return value


def _eval(n: Node, values: Mapping[str, Value | None]) -> Value | None:
    op = n.op
    if op == "LITERAL":
        return n.value
    if op == "VARIABLE":
        return values.get(n.name)
    if op == "IF":
        cond = _eval(n.args[0], values)
        return None if cond is None else _eval(n.args[1 if cond else 2], values)
    if op == "AND" or op == "OR":
        stop, unknown = op == "OR", False
        for a in n.args:
            v = _eval(a, values)
            if v is stop:
                return stop
            unknown = unknown or v is None
        return None if unknown else not stop
    args = [_eval(a, values) for a in n.args]
    if any(a is None for a in args):
        return None
    if op == "NOT":
        return not args[0]
    if op == "EQ":
        return args[0] == args[1]
    if op == "NE":
        return args[0] != args[1]
    if op in ORDERING or op in CHOICE:
        return _ordered(op, args)
    if op == "ROUND":
        return _round(_dec(args[0]), int(_dec(n.value)))
    return _arithmetic(op, [_dec(a) for a in args])


def _ordered(op: str, args: list[Any]) -> Value:
    # one type per call (checker): Decimal with Decimal, date with date
    if op == "MIN":
        return min(args)  # type: ignore[no-any-return]
    if op == "MAX":
        return max(args)  # type: ignore[no-any-return]
    a, b = args
    return bool(a < b if op == "LT" else a <= b if op == "LTE" else a > b if op == "GT" else a >= b)


def _arithmetic(op: str, args: list[Decimal]) -> Decimal:
    if op == "DIVIDE":
        if args[1].is_zero():
            refuse(R11.RULE_DIVISION_BY_ZERO, detail="a divisor is zero")
        return _bounded(_CTX.divide(args[0], args[1]))
    step = {"ADD": _CTX.add, "SUBTRACT": _CTX.subtract, "MULTIPLY": _CTX.multiply}[op]
    out = args[0]
    for a in args[1:]:
        out = _bounded(step(out, a))
    return out
