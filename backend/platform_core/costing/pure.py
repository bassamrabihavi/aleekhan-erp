"""Standard cost calculation (PHASE_10 / 10.3): pure functions, no database, :class:`~decimal.Decimal` only,
independent of the order of the inputs (INV-10-01, -03, -04, -06, FIN-01).

**Rounding (technical choice, not a business rule).** Intermediate values are exact: the arithmetic context
raises on an inexact result. Only the stored amount of a line is rounded, half up to 4 decimals
(``numeric(24,4)``). The total is the sum of the stored lines, so it is exact too. ``input_qty`` is stored
half up to 6 decimals for display; the amount is computed from the exact quantity. Unit cost = total /
quantity, half up to 4 decimals, never stored.

**Lines.** One line per BOM line (gross consumption: path quantity x net x (1 + waste) of
``engineering/bom_aggregate``, so waste counts once) and per component of an operation. A missing input is a
line with one named problem and no amount; one problem removes the total. Nothing is replaced by zero, an
average or an expired value, and ``None`` minutes mean "not measured", which is not zero.

**Undecided rules** become ``COMPONENT_POLICY_MISSING``: the components of :class:`~.policy.CostPolicy`, the
number of set-up batches, which of several alternatives or price bases counts, whether an optional operation
counts and how minutes are divided over several skill or machine classes of one operation.

**Hash.** ``input_hash`` covers ids, revision numbers, quantities, dates and problems, never a rate or
price: with everything else known the hash of one amount could be found by trying, and a labour rate may be
pay data. The amount of a decided revision never changes, so its id is enough.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import uuid
from collections import Counter
from collections.abc import Hashable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import (
    MAX_EMAX,
    MIN_EMIN,
    ROUND_HALF_UP,
    Context,
    Decimal,
    Inexact,
    InvalidOperation,
    localcontext,
)
from typing import Final

from platform_core.engineering.bom_aggregate import (
    BomTreeInvalid,
    LineIn,
    NodeIn,
    line_problems,
    path_quantities,
)
from platform_core.material.units import Factor, Unit, find_factor

from .models import CostComponent as C
from .models import EstimateProblem as P
from .models import LineSourceKind as S
from .models import RateKind
from .policy import Charge, CostPolicy, OpenComponent

ZERO: Final = Decimal(0)
ONE: Final = Decimal(1)
MONEY_STEP: Final = Decimal("0.0001")
QTY_STEP: Final = Decimal("0.000001")
LIMIT: Final = Decimal(10) ** 18  # contract MoneyRial / DecimalText: at most 18 integer digits

PERSON_MINUTE: Final = "person-minute"
MACHINE_MINUTE: Final = "machine-minute"
_BATCH: Final = " per batch"
WAITING_UNIT: Final = "waiting-minute"
UNDECIDED_UNIT: Final = "not decided"
_ORDER: Final = {c: n for n, c in enumerate(C)}


class OutOfRange(ValueError):
    """A result has more than 18 integer digits."""


# ---------------------------------------------------------------------------------------------- arithmetic
@contextmanager
def exact() -> Iterator[None]:
    """Exact products and sums: more precision than any input can need, and an error instead of a silent
    rounding."""
    with localcontext(Context(prec=400, Emax=MAX_EMAX, Emin=MIN_EMIN, traps=[Inexact, InvalidOperation])):
        yield


def _half_up(value: Decimal, step: Decimal) -> Decimal:
    with localcontext(Context(prec=400, rounding=ROUND_HALF_UP)):
        out = value.quantize(step)
    if abs(out) >= LIMIT:
        raise OutOfRange("more than 18 integer digits")
    return out


def round_money(value: Decimal) -> Decimal:
    return _half_up(value, MONEY_STEP)


def _divide(numerator: Decimal, denominator: Decimal) -> Decimal:
    with localcontext(Context(prec=400, rounding=ROUND_HALF_UP)):
        return round_money(numerator / denominator)


def unit_cost(total: Decimal, quantity: Decimal) -> Decimal:
    if quantity <= 0:
        raise ValueError("the quantity is positive")
    return _divide(total, quantity)


def group_rate(members: Iterable[tuple[Decimal, Decimal]]) -> Decimal:
    """Rial per person-minute of one skill group: the sum of the amounts divided by the sum of the minutes,
    half up to 4 decimals. ``members`` = (full cost to the employer, minutes) of each member for the same
    period. WHICH minutes and which period are not decided (DEC-021 follow-up), so no service calls this
    function yet."""
    rows = list(members)
    if not rows:
        raise ValueError("a group has at least one member")
    if any(not a.is_finite() or not m.is_finite() or a < 0 or m <= 0 for a, m in rows):
        raise ValueError("amounts are not negative and minutes are positive")
    with exact():
        amount, minutes = sum((a for a, _m in rows), ZERO), sum((m for _a, m in rows), ZERO)
    return _divide(amount, minutes)


# ---------------------------------------------------------------------------------------------- inputs
@dataclass(frozen=True)
class MaterialIn:
    line: LineIn  # ``line.id`` = :attr:`id`
    revision_no: int
    alternative_set: str = ""

    @property
    def id(self) -> uuid.UUID:
        assert isinstance(self.line.id, uuid.UUID)
        return self.line.id


@dataclass(frozen=True)
class PriceIn:
    """A decided material price; valid on ``effective_from <= day < effective_to``; ``valid_until``
    inclusive."""

    id: uuid.UUID
    material_key: str
    unit: str
    amount: Decimal
    effective_from: dt.date
    effective_to: dt.date | None = None
    valid_until: dt.date | None = None


@dataclass(frozen=True)
class RateIn:
    id: uuid.UUID
    kind: str
    class_id: uuid.UUID
    amount: Decimal
    effective_from: dt.date
    effective_to: dt.date | None = None


@dataclass(frozen=True)
class StandardIn:
    """The PUBLISHED standard of the exact scope. ``None`` = not measured."""

    id: uuid.UUID
    revision_no: int
    output_unit: str | None
    person_min: Decimal | None
    machine_min: Decimal | None
    setup_person_min: Decimal | None
    setup_machine_min: Decimal | None
    wait_min: Decimal | None


@dataclass(frozen=True)
class OperationIn:
    id: uuid.UUID
    kind: str
    standard: StandardIn | None
    skill_classes: tuple[uuid.UUID, ...] = ()
    machine_classes: tuple[
        uuid.UUID, ...
    ] = ()  # one entry per machine, so two machines of a class = two entries
    min_persons: int = 1
    optional: bool = False
    alternative_group: str = ""


@dataclass(frozen=True)
class CostInputs:
    style_revision_id: uuid.UUID
    bom_revision_id: uuid.UUID
    opc_revision_id: uuid.UUID
    output_unit: str
    quantity: Decimal
    as_of: dt.date
    nodes: Sequence[NodeIn]
    materials: Sequence[MaterialIn]
    operations: Sequence[OperationIn]
    prices: Sequence[PriceIn]
    rates: Sequence[RateIn]
    units: Mapping[str, str]  # unit code -> unit group
    factors: Sequence[Factor]


# ---------------------------------------------------------------------------------------------- result
@dataclass(frozen=True)
class CostLine:
    component: C
    source_kind: S
    source_id: uuid.UUID | None
    source_revision_no: int | None
    input_qty: Decimal | None  # exact
    input_unit: str
    problem: P | None = None
    rate_id: uuid.UUID | None = None
    price_id: uuid.UUID | None = None
    amount: Decimal | None = None  # rounded, as stored

    @property
    def stored_qty(self) -> Decimal | None:
        return None if self.input_qty is None else _half_up(self.input_qty, QTY_STEP)


@dataclass(frozen=True)
class Calculation:
    lines: tuple[CostLine, ...]
    total: Decimal | None
    input_hash: str

    @property
    def complete(self) -> bool:
        return self.total is not None

    @property
    def problems(self) -> list[P]:
        return [ln.problem for ln in self.lines if ln.problem is not None]


# ---------------------------------------------------------------------------------------------- material
def _in_force(first: dt.date, end: dt.date | None, day: dt.date) -> bool:
    return first <= day and (end is None or day < end)


def _material_line(m: MaterialIn, gross: Decimal | None, chosen: bool, inp: CostInputs) -> CostLine:
    def line(qty: Decimal | None, unit: str, problem: P | None, price: PriceIn | None = None) -> CostLine:
        amount = None if problem or price is None or qty is None else round_money(qty * price.amount)
        return CostLine(
            C.MATERIAL,
            S.BOM_LINE,
            m.id,
            m.revision_no,
            qty,
            unit,
            problem,
            price_id=price.id if price else None,
            amount=amount,
        )

    unit = m.line.unit
    if gross is None or unit is None or m.line.material_key is None:
        return line(None, unit or UNDECIDED_UNIT, P.BOM_INCOMPLETE)
    if not chosen:
        return line(gross, unit, P.COMPONENT_POLICY_MISSING)
    known = [
        p
        for p in inp.prices
        if p.material_key == m.line.material_key and _in_force(p.effective_from, p.effective_to, inp.as_of)
    ]
    live = [p for p in known if p.valid_until is None or p.valid_until >= inp.as_of]
    if not known:
        return line(gross, unit, P.MATERIAL_PRICE_MISSING)
    if not live:
        return line(gross, unit, P.MATERIAL_PRICE_EXPIRED, min(known, key=lambda p: str(p.id)))
    usable: list[tuple[PriceIn, Decimal]] = []
    for p in live:
        if p.unit == unit:
            usable.append((p, ONE))
        elif unit in inp.units and p.unit in inp.units:
            f = find_factor(
                Unit(unit, inp.units[unit]),
                Unit(p.unit, inp.units[p.unit]),
                inp.factors,
                material_id=uuid.UUID(m.line.material_key),
            )
            if f is not None:
                usable.append((p, f.factor))
    if not usable:
        return line(gross, unit, P.UOM_CONVERSION_MISSING)
    if len(usable) > 1:  # several bases or units: which one counts is not decided (P10-D3)
        return line(gross, unit, P.COMPONENT_POLICY_MISSING)
    price, factor = usable[0]
    return line(gross * factor, price.unit, None, price)


def gross_quantities(
    nodes: Sequence[NodeIn], lines: Iterable[LineIn], quantity: Decimal
) -> dict[Hashable, Decimal | None]:
    """Gross consumption of every BOM line; ``None`` when the line or the tree is incomplete. Summed per
    material it equals ``bom_aggregate.aggregate`` (tested)."""
    rows = list(lines)
    try:
        paths = path_quantities(nodes)
    except BomTreeInvalid:
        paths = {}
    bad = {line_id for line_id, _code in line_problems(rows)}
    return {
        ln.id: None
        if ln.id in bad or ln.node_id not in paths or ln.net_qty is None or ln.waste_rate is None
        else paths[ln.node_id] * ln.net_qty * (ONE + ln.waste_rate) * quantity
        for ln in rows
    }


def _materials(inp: CostInputs) -> list[CostLine]:
    if not inp.materials:  # a product without material is not a known BOM (REV-1032)
        return [CostLine(C.MATERIAL, S.BOM_LINE, None, None, None, UNDECIDED_UNIT, P.BOM_INCOMPLETE)]
    gross = gross_quantities(inp.nodes, (m.line for m in inp.materials), inp.quantity)
    sets = Counter(m.alternative_set for m in inp.materials if m.alternative_set)
    return [_material_line(m, gross[m.id], sets[m.alternative_set] < 2, inp) for m in inp.materials]


# ---------------------------------------------------------------------------------------------- operations
def _rate(kind: str, class_id: uuid.UUID, inp: CostInputs) -> RateIn | None:
    found = [
        r
        for r in inp.rates
        if r.kind == kind
        and r.class_id == class_id
        and _in_force(r.effective_from, r.effective_to, inp.as_of)
    ]
    if len(found) > 1:  # excluded by the database (INV-10-02)
        raise ValueError("two rates are in force for one class")
    return found[0] if found else None


def _timed(
    component: C,
    std: StandardIn,
    minutes: Decimal | None,
    times: Decimal | None,
    classes: tuple[uuid.UUID, ...],
    inp: CostInputs,
) -> CostLine:
    """``minutes`` per unit (or batch) of ``std`` x ``times``; ``times=None`` = the multiplier is not
    decided."""
    labour = component in (C.LABOUR, C.SETUP_LABOUR)
    unit = PERSON_MINUTE if labour else MACHINE_MINUTE
    # person minutes are the sum over all persons, so a class counts once; machine minutes are of one machine
    needed = set(classes) if labour else classes

    def line(qty: Decimal | None, problem: P | None, rate: RateIn | None = None) -> CostLine:
        amount = None if rate is None or qty is None else round_money(qty * rate.amount)
        return CostLine(
            component,
            S.TIME_STANDARD,
            std.id,
            std.revision_no,
            qty,
            unit if times is not None else unit + _BATCH,
            problem,
            rate_id=rate.id if rate else None,
            amount=amount,
        )

    if minutes is None:
        return line(None, P.TIME_STANDARD_MISSING)
    if times is None:
        return line(minutes, P.COMPONENT_POLICY_MISSING)
    if std.output_unit is not None and std.output_unit != inp.output_unit:
        return line(None, P.UOM_CONVERSION_MISSING)  # minutes per another unit than the one that is priced
    qty = minutes * times
    if len(needed) > 1:
        return line(qty, P.COMPONENT_POLICY_MISSING)
    rate = _rate(RateKind.LABOUR if labour else RateKind.MACHINE, next(iter(needed)), inp) if needed else None
    return line(qty, None, rate) if rate else line(qty, P.RATE_MISSING)


def _operation(op: OperationIn, chosen: bool, inp: CostInputs, policy: CostPolicy) -> list[CostLine]:
    std = op.standard
    is_setup, is_machine = op.kind == "SETUP", op.kind == "MACHINE"
    needs_person = not is_machine or op.min_persons > 0 or bool(op.skill_classes)
    main = C.SETUP_LABOUR if is_setup else C.LABOUR if needs_person else C.MACHINE
    if std is None or not chosen:
        problem = P.TIME_STANDARD_MISSING if chosen else P.COMPONENT_POLICY_MISSING
        return [
            CostLine(
                main,
                S.TIME_STANDARD,
                std.id if std else None,
                std.revision_no if std else None,
                None,
                MACHINE_MINUTE if main == C.MACHINE else PERSON_MINUTE,
                problem,
            )
        ]
    uses_machine = is_machine or bool(op.machine_classes)
    out: list[CostLine] = []
    # per unit: demanded by the kind of the operation, or measured
    if (needs_person and not is_setup) or std.person_min:
        out.append(_timed(C.LABOUR, std, std.person_min, inp.quantity, op.skill_classes, inp))
    if (uses_machine and not is_setup) or std.machine_min:
        out.append(_timed(C.MACHINE, std, std.machine_min, inp.quantity, op.machine_classes, inp))
    # per batch: a measured zero is no set-up, "not measured" is a problem
    if is_setup or std.setup_person_min is None or std.setup_person_min > 0:
        out.append(
            _timed(C.SETUP_LABOUR, std, std.setup_person_min, policy.setup_batches, op.skill_classes, inp)
        )
    if (uses_machine and std.setup_machine_min is None) or std.setup_machine_min:
        out.append(
            _timed(C.SETUP_MACHINE, std, std.setup_machine_min, policy.setup_batches, op.machine_classes, inp)
        )
    return out


def _operations(inp: CostInputs, policy: CostPolicy) -> list[CostLine]:
    work = [o for o in inp.operations if o.kind != "WAIT"]
    if not work:
        return [CostLine(C.LABOUR, S.TIME_STANDARD, None, None, None, PERSON_MINUTE, P.TIME_STANDARD_MISSING)]
    groups = Counter(o.alternative_group for o in work if o.alternative_group)
    return [
        ln
        for o in work
        for ln in _operation(o, not o.optional and groups[o.alternative_group] < 2, inp, policy)
    ]


def _undecided(inp: CostInputs, policy: CostPolicy) -> list[CostLine]:
    """One line without a source per component that has no approved policy. Waiting time has no component of
    its own in the contract: it is an OVERHEAD line with its own unit. Its minutes are not shown, because
    per what they count (unit, batch, order) is part of the open rule."""
    out = []
    for item in OpenComponent:
        if policy.charges[item] == Charge.NOT_CHARGED:
            continue
        waiting = item == OpenComponent.WAITING
        if waiting and not any(
            o.kind == "WAIT" or (o.standard is not None and o.standard.wait_min != 0) for o in inp.operations
        ):
            continue
        overhead = waiting or item == OpenComponent.OVERHEAD
        out.append(
            CostLine(
                C.OVERHEAD if overhead else C(item.value),
                S.OVERHEAD_DRIVER if overhead else S.COMPONENT_POLICY,
                None,
                None,
                None,
                WAITING_UNIT if waiting else UNDECIDED_UNIT,
                P.COMPONENT_POLICY_MISSING,
            )
        )
    return out


# ---------------------------------------------------------------------------------------------- calculation
def _text(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return "0" if value == 0 else format(value.normalize(), "f")


def _identity(ln: CostLine) -> list[str]:
    parts = (
        ln.source_kind.value,
        ln.source_id,
        ln.source_revision_no,
        ln.input_unit,
        _text(ln.input_qty),
        ln.rate_id,
        ln.price_id,
        ln.problem.value if ln.problem else None,
    )
    return [ln.component.value, *("" if p is None else str(p) for p in parts)]


def calculate(inp: CostInputs, policy: CostPolicy, *, rule_version: str) -> Calculation:
    if inp.quantity <= 0:
        raise ValueError("the quantity is positive")
    with exact():
        lines = [*_materials(inp), *_operations(inp, policy), *_undecided(inp, policy)]
        lines.sort(key=lambda ln: (_ORDER[ln.component], _identity(ln)))
        amounts = [ln.amount for ln in lines if ln.amount is not None]
        total = sum(amounts, ZERO) if len(amounts) == len(lines) else None
        if total is not None and total >= LIMIT:
            raise OutOfRange("more than 18 integer digits")
        doc = {
            "rule": rule_version,
            "style_revision": str(inp.style_revision_id),
            "bom_revision": str(inp.bom_revision_id),
            "opc_revision": str(inp.opc_revision_id),
            "quantity": _text(inp.quantity),
            "as_of": inp.as_of.isoformat(),
            "lines": [_identity(ln) for ln in lines],
        }
    for ln in lines:
        _ = ln.stored_qty  # range check
    digest = hashlib.sha256(json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return Calculation(tuple(lines), total, digest)
