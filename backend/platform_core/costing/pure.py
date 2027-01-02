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

**Set-up** (approved by the employer 2026-12-24): the set-up minutes of an operation, labour and machine,
count once per order, so they are spread over its quantity in the unit cost.

**Overhead** (employer card 2026-12-23) is one line: the approved overhead rate x the minutes of all LABOUR
and SETUP_LABOUR lines. If the minutes of one of them are not known, those of the overhead are not either.
Without a rate in force the line has the problem ``RATE_MISSING``, also when the labour minutes are zero.

**In the overhead rate** (approved by the employer 2026-12-24): tooling, packaging, waiting time and fixed
order cost have no line and no zero; the estimate names them (``policy.in_overhead_rate``). Packaging that
is a BOM line is material.

**Estimated times** (DEC-011, item 7): a line that rests on a standard with the basis ESTIMATE is priced like
any other and says so; the overhead does when one of the labour lines does.

**Undecided rules** become ``COMPONENT_POLICY_MISSING``: a component without a policy, minutes of persons or
machines measured on a WAIT operation (work and not waiting; the operation has the wrong kind), which of
several alternatives or price bases counts, whether an optional operation counts and how minutes are divided
over several skill or machine classes of one operation.

**Limits (technical, not a business rule).** :func:`check_limits` decides alone whether a result fits, before
any rate or price is looked at (REV-1041): an answer that depended on the amount would let a caller find a
hidden rate by trying quantities.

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
from dataclasses import dataclass, replace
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
# Technical limits, see check_limits. MAX_AMOUNT x MAX_USE stays below LIMIT.
MAX_QUANTITY: Final = Decimal(10) ** 7  # products of one estimate
MAX_AMOUNT: Final = Decimal(10) ** 9  # rial per minute, or per unit of a material
MAX_USE: Final = Decimal(10) ** 9 - 1  # all material quantities and minutes of one estimate added up
MAX_DIGITS: Final = 300  # of one quantity; with a factor and an amount (24 digits each) below the precision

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
    period (``hr/labour``)."""
    rows = list(members)
    if not rows:
        raise ValueError("a group has at least one member")
    # lists and not generators: an error report would show the variables of a generator (REV-1248)
    if any([not a.is_finite() or not m.is_finite() or a < 0 or m <= 0 for a, m in rows]):
        raise ValueError("amounts are not negative and minutes are positive")
    with exact():
        amount, minutes = sum([a for a, _m in rows], ZERO), sum([m for _a, m in rows], ZERO)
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
    class_id: uuid.UUID | None  # None = the one overhead rate
    amount: Decimal
    effective_from: dt.date
    effective_to: dt.date | None = None
    card_id: uuid.UUID | None = None  # with revision_no the source of an overhead line
    revision_no: int | None = None


@dataclass(frozen=True)
class StandardIn:
    """The PUBLISHED standard that counts for the operation (``estimate_inputs``). ``None`` = not measured."""

    id: uuid.UUID
    revision_no: int
    output_unit: str | None
    person_min: Decimal | None
    machine_min: Decimal | None
    setup_person_min: Decimal | None
    setup_machine_min: Decimal | None
    wait_min: Decimal | None
    revalidation: bool = False  # flagged by engineering: its minutes are not used until a new revision
    estimated: bool = False  # published with the basis ESTIMATE, not measured (DEC-011, item 7)
    time_group: uuid.UUID | None = None  # of another style, which may stand in through this group (item 6)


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
    ambiguous: bool = (
        False  # several standards are published and nothing says which counts: ``standard`` = None
    )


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
    estimated_time: bool = False  # rests on an estimated time standard; a label, no part of the hash
    # of a time line, no part of the hash: the operation, and the group when the time is of another style
    operation_id: uuid.UUID | None = None
    time_group: uuid.UUID | None = None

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


def _prices(
    m: MaterialIn, inp: CostInputs
) -> tuple[list[PriceIn], list[PriceIn], list[tuple[PriceIn, Decimal]]]:
    """The prices of the material in force, those of them that have not expired, and those of these that the
    line's unit can be converted to, with the factor. No amount is looked at."""
    unit = m.line.unit
    if unit is None or m.line.material_key is None:
        return [], [], []
    known = [
        p
        for p in inp.prices
        if p.material_key == m.line.material_key and _in_force(p.effective_from, p.effective_to, inp.as_of)
    ]
    live = [p for p in known if p.valid_until is None or p.valid_until >= inp.as_of]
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
    return known, live, usable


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
    known, live, usable = _prices(m, inp)
    if not known:
        return line(gross, unit, P.MATERIAL_PRICE_MISSING)
    if not live:
        return line(gross, unit, P.MATERIAL_PRICE_EXPIRED, min(known, key=lambda p: str(p.id)))
    if not usable:
        return line(gross, unit, P.UOM_CONVERSION_MISSING)
    if len(usable) > 1:  # several bases or units: which one counts is not decided (P10-D3)
        return line(gross, unit, P.COMPONENT_POLICY_MISSING)
    price, factor = usable[0]
    if price.amount > MAX_AMOUNT:  # stored before the limit: as if there were none, whatever the quantity
        return line(gross, unit, P.MATERIAL_PRICE_MISSING)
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
def _rate(kind: str, class_id: uuid.UUID | None, inp: CostInputs) -> RateIn | None:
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
            estimated_time=std.estimated,
        )

    if minutes is None:
        return line(None, P.TIME_STANDARD_MISSING)
    if times is None:
        return line(minutes, P.COMPONENT_POLICY_MISSING)
    if std.output_unit != inp.output_unit:  # another unit than the one that is priced, or an unknown one
        return line(None, P.UOM_CONVERSION_MISSING)
    qty = minutes * times
    if len(needed) > 1:
        return line(qty, P.COMPONENT_POLICY_MISSING)
    rate = _rate(RateKind.LABOUR if labour else RateKind.MACHINE, next(iter(needed)), inp) if needed else None
    if rate is None or rate.amount > MAX_AMOUNT:  # above: stored before the limit, as if there were none
        return line(qty, P.RATE_MISSING)
    return line(qty, None, rate)


def _operation(op: OperationIn, chosen: bool, inp: CostInputs, policy: CostPolicy) -> list[CostLine]:
    std = op.standard
    is_setup, is_machine = op.kind == "SETUP", op.kind == "MACHINE"
    needs_person = not is_machine or op.min_persons > 0 or bool(op.skill_classes)
    main = C.SETUP_LABOUR if is_setup else C.LABOUR if needs_person else C.MACHINE
    if std is None or std.revalidation or not chosen:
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
                estimated_time=std is not None and std.estimated,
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


_NO_STANDARD: Final = CostLine(
    C.LABOUR, S.TIME_STANDARD, None, None, None, PERSON_MINUTE, P.TIME_STANDARD_MISSING
)


def _waiting(op: OperationIn) -> list[CostLine]:
    """Minutes of persons or machines measured on a WAIT operation: they are work, not waiting, so each is a
    named problem although waiting itself is in the overhead rate."""
    std = op.standard
    if std is None:
        return [_NO_STANDARD] if op.ambiguous else []
    measured = (
        (C.LABOUR, std.person_min),
        (C.MACHINE, std.machine_min),
        (C.SETUP_LABOUR, std.setup_person_min),
        (C.SETUP_MACHINE, std.setup_machine_min),
    )
    return [
        CostLine(
            component,
            S.TIME_STANDARD,
            std.id,
            std.revision_no,
            None,
            PERSON_MINUTE if component in (C.LABOUR, C.SETUP_LABOUR) else MACHINE_MINUTE,
            P.COMPONENT_POLICY_MISSING,
            estimated_time=std.estimated,
        )
        for component, minutes in measured
        if minutes
    ]


def _of(op: OperationIn, lines: Iterable[CostLine]) -> list[CostLine]:
    group = op.standard.time_group if op.standard else None
    return [replace(ln, operation_id=op.id, time_group=group) for ln in lines]


def _operations(inp: CostInputs, policy: CostPolicy) -> list[CostLine]:
    waiting = [ln for o in inp.operations if o.kind == "WAIT" for ln in _of(o, _waiting(o))]
    work = [o for o in inp.operations if o.kind != "WAIT"]
    if not work:
        return [_NO_STANDARD, *waiting]
    groups = Counter(o.alternative_group for o in work if o.alternative_group)
    return waiting + [
        ln
        for o in work
        for ln in _of(o, _operation(o, not o.optional and groups[o.alternative_group] < 2, inp, policy))
    ]


def _overhead(labour: Sequence[CostLine], inp: CostInputs) -> CostLine:
    """``labour`` = the LABOUR and SETUP_LABOUR lines of the estimate."""

    def line(qty: Decimal | None, problem: P | None, rate: RateIn | None = None) -> CostLine:
        return CostLine(
            C.OVERHEAD,
            S.OVERHEAD_DRIVER,
            rate.card_id if rate else None,
            rate.revision_no if rate else None,
            qty,
            PERSON_MINUTE,
            problem,
            rate_id=rate.id if rate else None,
            amount=round_money(qty * rate.amount) if rate and qty is not None else None,
            estimated_time=any(ln.estimated_time for ln in labour),
        )

    unknown = {ln.problem for ln in labour if ln.input_qty is None}
    if unknown:  # an open rule only when nothing else is missing
        return line(None, P.COMPONENT_POLICY_MISSING if unknown == {P.COMPONENT_POLICY_MISSING}
                    else P.TIME_STANDARD_MISSING)  # fmt: skip
    minutes = sum((ln.input_qty for ln in labour if ln.input_qty is not None), ZERO)
    rate = _rate(RateKind.OVERHEAD, None, inp)
    if rate is None or rate.amount > MAX_AMOUNT:
        return line(minutes, P.RATE_MISSING)
    return line(minutes, None, rate)


def _undecided(inp: CostInputs, policy: CostPolicy) -> list[CostLine]:
    """One line without a source per component that has no approved policy. Waiting time has no component of
    its own in the contract: it is an OVERHEAD line with its own unit. Its minutes are not shown, because
    per what they count (unit, batch, order) is part of the open rule."""
    out = []
    for item in OpenComponent:
        if policy.charges[item] != Charge.NOT_APPROVED:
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


# ---------------------------------------------------------------------------------------------- limits
def check_limits(inp: CostInputs, policy: CostPolicy) -> None:
    """Refuses inputs whose result might not fit (:class:`OutOfRange`), from the quantity, BOM, minutes and
    the conversion to the unit of the price in force. That a price exists and its unit are no secret; no
    amount of a rate or price is looked at, so the answer cannot depend on one. A conversion that no price in
    force needs does not count (REV-1082).

    Proof that nothing after it overflows. A material line is priced only if exactly one price is usable, and
    its quantity u_i is then gross x the factor of that price. Below every line counts with the largest factor
    of all usable prices, at least 1, so with no less than u_i, also when several are in force and none is
    chosen. All measured minutes of work count, those of persons (set-up too) twice when overhead is
    charged on them. So sum(u_i) <= MAX_USE over the priced lines, and a rate or price above MAX_AMOUNT is
    never used, while its factor still counts. Rounding adds at most 0.00005 to each of n lines:
    total <= MAX_USE x MAX_AMOUNT + 0.00005 n = 10^18 - 10^9 + 0.00005 n < 10^18 for n < 2 x 10^13.
    The quantity is whole and at least 1, so unit cost <= total. A unit price is in [0, 10^18), so the margin
    is between -10^18 and 10^18. MAX_DIGITS keeps every product exact, so no amount raises ``Inexact`` either.
    """
    if inp.quantity > MAX_QUANTITY:
        raise OutOfRange("quantity")
    batches = ONE if policy.setup_batches is None else policy.setup_batches
    times = 2 if policy.charges[OpenComponent.OVERHEAD] == Charge.PER_LABOUR_MINUTE else 1
    try:
        with exact():
            used = ZERO
            gross = gross_quantities(inp.nodes, (m.line for m in inp.materials), inp.quantity)
            for m in inp.materials:
                qty = gross[m.id]
                if qty is None:
                    continue
                if len(qty.as_tuple().digits) > MAX_DIGITS:
                    raise OutOfRange("digits")
                used += qty * max([ONE, *(factor for _price, factor in _prices(m, inp)[2])])
            for std in (o.standard for o in inp.operations if o.standard is not None):
                used += ((std.person_min or ZERO) * times + (std.machine_min or ZERO)) * inp.quantity
                used += ((std.setup_person_min or ZERO) * times + (std.setup_machine_min or ZERO)) * batches
    except Inexact:
        raise OutOfRange("digits") from None
    if used > MAX_USE:
        raise OutOfRange("consumption")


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


def cost_lines(inp: CostInputs, policy: CostPolicy) -> list[CostLine]:
    """The lines in their order. ``check_limits`` is not asked here: :func:`calculate` does that."""
    with exact():
        work = _operations(inp, policy)
        lines = [*_materials(inp), *work, *_undecided(inp, policy)]
        if policy.charges[OpenComponent.OVERHEAD] == Charge.PER_LABOUR_MINUTE:
            labour = [ln for ln in work if ln.component in (C.LABOUR, C.SETUP_LABOUR)]
            lines.append(_overhead(labour, inp))
        return sorted(lines, key=lambda ln: (_ORDER[ln.component], _identity(ln)))


def input_hash(inp: CostInputs, lines: Iterable[CostLine], *, rule_version: str) -> str:
    """Exact quantities, no amount; see "Hash"."""
    with exact():
        doc = {
            "rule": rule_version,
            "style_revision": str(inp.style_revision_id),
            "bom_revision": str(inp.bom_revision_id),
            "opc_revision": str(inp.opc_revision_id),
            "quantity": _text(inp.quantity),
            "as_of": inp.as_of.isoformat(),
            "lines": [_identity(ln) for ln in lines],
        }
    return hashlib.sha256(json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def calculate(inp: CostInputs, policy: CostPolicy, *, rule_version: str) -> Calculation:
    if inp.quantity < 1 or inp.quantity % 1:
        raise ValueError("the quantity is a positive whole number")
    check_limits(inp, policy)
    with exact():
        lines = cost_lines(inp, policy)
        amounts = [ln.amount for ln in lines if ln.amount is not None]
        total = sum(amounts, ZERO) if len(amounts) == len(lines) else None
        assert total is None or total < LIMIT  # check_limits
    return Calculation(tuple(lines), total, input_hash(inp, lines, rule_version=rule_version))
