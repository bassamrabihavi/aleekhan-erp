"""Pure domain rules of the PHASE_06 engine (06.3): no database, exact :class:`~decimal.Decimal` arithmetic,
no float anywhere. The services (``postings`` / ``separations`` / ``holds`` / ``gaps`` / ``snapshots`` and
``integration/reconciliation``, ``supply/requirements``) call these functions inside their unit of work; the
0052 DB triggers re-check the stock invariants underneath (defence in depth).

* :class:`Book` - the operational stock of (lot, location) pairs as the ledger trigger keeps it: an entry
  moves a positive quantity out of one location and / or into another; ``on_hand`` never negative and never
  below the reserved quantity (INV-06-01 / -03, WH-02; NEGATIVE_STOCK_REFUSED / RESERVED_STOCK_NOT_FREE);
  reservations only out of free stock (RESERVATION_EXCEEDS_FREE_STOCK -> INSUFFICIENT_AVAILABLE_STOCK).
* :func:`lot_refusal` - DEC-096 (a) APPROVED (06.8) / DEC-099 (a) / DEC-105 (a) recommended eligibility of a
  lot for a line.
* :func:`suggest_order` / :func:`plan_reservation` - DEC-097 (a) APPROVED (06.8): nearest expiry first, then
the
  oldest lot; the uncovered rest is a shortage.
* :func:`freshness` - snapshot age against a threshold that is **unset** until the employer gives it
  (DEC-016): ``UNKNOWN`` then, never a default number.
* :func:`balance_check` / :func:`control_totals` - Rahkaran export rows (signed evidence).
* :func:`reconcile` - differences only between the accounted snapshot and the ledger (DEC-102 (a)).
* :func:`separation_requirements` - BOM-02: each BOM line counts once per (material, role, colour, finish,
  unit); a different stock unit only through an APPROVED factor (DEC-017 / INV-04-08).
* :func:`net_requirement` - DEC-106 (a) APPROVED (06.8; the run itself stays PLANNED).
* :func:`unlotted_totals` / :func:`replacement_plan` - DEC-095 option (c) APPROVED (06.4): the opening
  from the accounted Rahkaran totals (one UNLOTTED lot per material) and its replacement by an approved
  physical count of a material group (the group's stock afterwards is exactly the counted quantity).
"""

from __future__ import annotations

import datetime as dt
import re
from collections import defaultdict
from collections.abc import Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_CEILING, Decimal, InvalidOperation
from enum import StrEnum
from typing import Any, Final

from .refusals import R6, refuse

ZERO: Final = Decimal(0)
SCALE: Final = Decimal("0.000001")  # numeric(24,6)
QTY_TEXT_RE: Final = re.compile(r"^[0-9]{1,18}(\.[0-9]{1,6})?$")  # OpenAPI StockQuantityText
SIGNED_TEXT_RE: Final = re.compile(r"^-?[0-9]{1,18}(\.[0-9]{1,6})?$")


# ------------------------------------------------------------------------------------------- quantities
def qty(value: Any, *, field: str = "qty", positive: bool = True) -> Decimal:
    """A stock quantity given as text / int / Decimal (never a float or a bool), <= 18 + 6 digits."""
    if value is None or value == "":
        refuse(R6.REQUIRED, field=field)
    if isinstance(value, (float, bool)) or not isinstance(value, (str, int, Decimal)):
        refuse(R6.QUANTITY_FORMAT, field=field, detail="a quantity is decimal text, never a float")
    text = str(value).strip() if not isinstance(value, Decimal) else format(value, "f")
    if not QTY_TEXT_RE.fullmatch(text):
        refuse(R6.QUANTITY_FORMAT, field=field, detail="non-negative decimal, at most 18 + 6 digits")
    d = Decimal(text)
    if positive and d == 0:
        refuse(R6.QUANTITY_FORMAT, field=field, detail="the quantity must be greater than zero")
    return d


def signed(value: Any) -> Decimal | None:
    """A signed source figure (Rahkaran evidence) or ``None`` when absent / not a number."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, float):
        value = repr(value)  # openpyxl numbers: shortest repr, never binary noise
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        d = Decimal(text)
    except InvalidOperation:
        return None
    if not d.is_finite():
        return None
    return d


def ceil6(d: Decimal) -> Decimal:
    """Round up to the 6 decimals of the stock columns (a requirement is never rounded down)."""
    return d.quantize(SCALE, rounding=ROUND_CEILING)


def text6(d: Decimal | None) -> str | None:
    if d is None:
        return None
    q = d.quantize(SCALE) if d.as_tuple().exponent < -6 else d  # type: ignore[operator]
    return "0" if q == 0 else format(q.normalize(), "f")


# ------------------------------------------------------------------------------------------- the book
@dataclass
class Balance:
    on_hand: Decimal = ZERO
    reserved: Decimal = ZERO

    @property
    def free(self) -> Decimal:
        return self.on_hand - self.reserved


@dataclass(frozen=True)
class Entry:
    """One ledger entry: ``qty`` (> 0) of ``lot`` out of ``frm`` and / or into ``to``."""

    lot: Hashable
    qty: Decimal
    frm: Hashable | None = None
    to: Hashable | None = None


@dataclass
class Book:
    balances: dict[tuple[Hashable, Hashable], Balance] = field(default_factory=dict)

    def get(self, lot: Hashable, loc: Hashable) -> Balance:
        return self.balances.get((lot, loc), Balance())

    def check(self, e: Entry) -> R6 | None:
        """The refusal an entry would get (same order as ``phase06_ledger_post``), ``None`` if it posts."""
        if e.qty <= 0 or (e.frm is None and e.to is None) or e.frm == e.to:
            return R6.INVALID
        if e.frm is not None:
            b = self.get(e.lot, e.frm)
            if b.on_hand < e.qty:
                return R6.NEGATIVE_STOCK_REFUSED
            if b.on_hand - e.qty < b.reserved:
                return R6.RESERVED_STOCK_NOT_FREE
        return None

    def post(self, e: Entry) -> None:
        reason = self.check(e)
        if reason is not None:
            refuse(reason, field="qty")
        if e.frm is not None:
            self.balances[(e.lot, e.frm)] = Balance(
                self.get(e.lot, e.frm).on_hand - e.qty, self.get(e.lot, e.frm).reserved
            )
        if e.to is not None:
            b = self.get(e.lot, e.to)
            self.balances[(e.lot, e.to)] = Balance(b.on_hand + e.qty, b.reserved)

    def reserve(self, lot: Hashable, loc: Hashable, q: Decimal) -> None:
        b = self.get(lot, loc)
        if q <= 0:
            refuse(R6.QUANTITY_FORMAT, field="qty")
        if b.reserved + q > b.on_hand:
            refuse(R6.INSUFFICIENT_AVAILABLE_STOCK, field="qty")
        self.balances[(lot, loc)] = Balance(b.on_hand, b.reserved + q)

    def unreserve(self, lot: Hashable, loc: Hashable, q: Decimal) -> None:
        b = self.get(lot, loc)
        if q <= 0 or q > b.reserved:
            refuse(R6.INVALID, field="qty")
        self.balances[(lot, loc)] = Balance(b.on_hand, b.reserved - q)

    def issue(self, lot: Hashable, loc: Hashable, q: Decimal) -> None:
        """An ISSUE out of a reservation: on hand and reserved fall together (the reservation's open part)."""
        b = self.get(lot, loc)
        if q <= 0 or q > b.reserved:
            refuse(R6.ISSUE_EXCEEDS_RESERVATION, field="qty")
        self.balances[(lot, loc)] = Balance(b.on_hand - q, b.reserved - q)

    def lot_total(self, lot: Hashable) -> Decimal:
        return sum((b.on_hand for (lt, _loc), b in self.balances.items() if lt == lot), ZERO)

    def invariant_violations(self) -> list[tuple[Hashable, Hashable]]:
        return [
            k for k, b in self.balances.items() if b.on_hand < 0 or b.reserved < 0 or b.reserved > b.on_hand
        ]


# ------------------------------------------------------------------------------------------- eligibility
UNLOTTED: Final = "UNLOTTED"  # lot kind of the DEC-095 (c) opening from the Rahkaran totals (0056)


@dataclass(frozen=True)
class LotFacts:
    id: Hashable
    material_id: Hashable
    quality_status: str
    grade_text: str | None
    expiry_date: dt.date | None
    owner_kind: str
    owner_customer_id: Hashable | None
    created_at: dt.datetime | None = None
    lot_kind: str = "LOT"


@dataclass(frozen=True)
class LineFacts:
    material_id: Hashable
    required_grade_text: str | None
    customer_id: Hashable | None


_STATUS_REASON: Final = {
    "QUARANTINE": R6.LOT_IN_QUARANTINE,
    "ON_HOLD": R6.LOT_ON_QUALITY_HOLD,
    "REJECTED": R6.LOT_REJECTED,
}


def lot_refusal(lot: LotFacts, line: LineFacts, today: dt.date) -> R6 | None:
    """Why ``lot`` may not serve ``line`` (WH-03; DEC-096 (a) exact match, APPROVED 06.8); ``None`` if it
    may."""
    if lot.material_id != line.material_id:
        return R6.LOT_MATERIAL_MISMATCH
    if lot.quality_status != "RELEASED":
        return _STATUS_REASON.get(lot.quality_status, R6.LOT_ON_QUALITY_HOLD)
    if lot.expiry_date is not None and lot.expiry_date < today:
        return R6.LOT_EXPIRED
    return lot_match_refusal(lot, line)


def lot_match_refusal(lot: LotFacts, line: LineFacts) -> R6 | None:
    """The DEC-096 (a) exact-match part of :func:`lot_refusal` (material, owner, grade) without the quality
    status and expiry: also the eligibility of a receipt allocated to a GAP (DEC-098 (a), 06.8 GAP
    allocation), whose lot is normally still in QUARANTINE when it is received."""
    if lot.material_id != line.material_id:
        return R6.LOT_MATERIAL_MISMATCH
    if lot.owner_kind == "CUSTOMER_SUPPLIED" and lot.owner_customer_id != line.customer_id:
        return R6.LOT_OWNER_INELIGIBLE
    want = (line.required_grade_text or "").strip()
    if want and lot.lot_kind == UNLOTTED:  # DEC-095 (c): the unlotted opening serves ungraded lines only
        return R6.LOT_GRADE_INELIGIBLE
    have = (lot.grade_text or "").strip()
    if want and have != want:  # exact match; an ungraded lot never serves a graded line
        return R6.LOT_GRADE_INELIGIBLE
    return None


# ------------------------------------------------------------------------------------------- DEC-095 (c)


class UnlottedExclusion(StrEnum):
    """Why a material of the accounted snapshot gets no unlotted opening (it waits for its physical count)."""

    MATERIAL_DISPUTED = "MATERIAL_DISPUTED"  # a line matched a DISPUTED material / the material is not usable
    BALANCE_NOT_OK = "BALANCE_NOT_OK"  # a line's opening + in - out != closing, or a figure is missing
    UNIT_DIFFERS = "UNIT_DIFFERS"  # a line is not in the material's base unit (never converted, DEC-017)
    NEGATIVE_TOTAL = "NEGATIVE_TOTAL"  # the summed closing total is below zero (no negative stock)
    ZERO_TOTAL = "ZERO_TOTAL"  # nothing to open
    HAS_STOCK_ENTRIES = "HAS_STOCK_ENTRIES"  # the material already has ledger entries (no double count)


@dataclass(frozen=True)
class SnapshotTotalLine:
    """One accounted snapshot line as the unlotted opening reads it (an UNMATCHED line has no material)."""

    material_id: Hashable | None
    match_status: str
    balance_check: str
    uom: str | None
    closing_qty: Decimal | None


def unlotted_totals(
    lines: Iterable[SnapshotTotalLine], base_unit: Mapping[Any, str], usable: Iterable[Hashable] = ()
) -> tuple[dict[Hashable, Decimal], dict[Hashable, UnlottedExclusion]]:
    """DEC-095 (c): per material the sum of the closing figures of its snapshot lines (every store), or the
    reason it is excluded as a whole (never a partial total). UNMATCHED lines name no material and are
    ignored (an import never creates a material, C-209). ``usable`` = materials that may take stock (a
    material not in it is excluded as MATERIAL_DISPUTED). Returns ``(totals, excluded)``, totals > 0."""
    ok = set(usable)
    by: dict[Hashable, list[SnapshotTotalLine]] = defaultdict(list)
    for ln in lines:
        if ln.material_id is not None:
            by[ln.material_id].append(ln)
    totals: dict[Hashable, Decimal] = {}
    excluded: dict[Hashable, UnlottedExclusion] = {}
    for m, group in by.items():
        if m not in ok or any(ln.match_status != "MATCHED" for ln in group):
            excluded[m] = UnlottedExclusion.MATERIAL_DISPUTED
        elif any(ln.balance_check != "OK" or ln.closing_qty is None for ln in group):
            excluded[m] = UnlottedExclusion.BALANCE_NOT_OK
        elif any(ln.uom is None or ln.uom != base_unit.get(m) for ln in group):
            excluded[m] = UnlottedExclusion.UNIT_DIFFERS
        else:
            total = sum((ln.closing_qty for ln in group if ln.closing_qty is not None), ZERO)
            if total < 0:
                excluded[m] = UnlottedExclusion.NEGATIVE_TOTAL
            elif total == 0:
                excluded[m] = UnlottedExclusion.ZERO_TOTAL
            else:
                totals[m] = total
    return totals, excluded


@dataclass(frozen=True)
class PlannedEntry:
    kind: str  # OPENING / COUNT_ADJUSTMENT_IN / COUNT_ADJUSTMENT_OUT
    lot: Hashable
    location: Hashable
    qty: Decimal

    def entry(self) -> Entry:
        if self.kind == "COUNT_ADJUSTMENT_OUT":
            return Entry(self.lot, self.qty, frm=self.location)
        return Entry(self.lot, self.qty, to=self.location)


def replacement_plan(
    on_hand: Mapping[tuple[Any, Any], Decimal],
    counted: Mapping[tuple[Any, Any], Decimal],
    new_lots: Iterable[Hashable],
    unlotted_lots: Iterable[Hashable] = (),
) -> list[PlannedEntry]:
    """DEC-095 (c) wave replacement for one material group: ``on_hand`` = every (lot, location) balance of
    the group now (incl. its UNLOTTED lots), ``counted`` = the approved physical count per (lot, location),
    ``new_lots`` = lots registered by the count (no ledger entry yet). Every pair ends at exactly its counted
    quantity (0 if not counted): a new lot opens (OPENING), an existing lot moves by its difference
    (COUNT_ADJUSTMENT_IN / _OUT), an UNLOTTED lot is closed out (it is never counted). So the group's total
    after the plan = the counted total, never unlotted + counted. Deterministic order (outflows first)."""
    fresh, unl = set(new_lots), set(unlotted_lots)
    if any(k[0] in unl and q != 0 for k, q in counted.items()):
        refuse(R6.INVALID, field="lines", detail="the unlotted lot is never counted; count its rolls")
    if any(q < 0 for q in counted.values()) or any(q < 0 for q in on_hand.values()):
        refuse(R6.INVALID, field="lines")
    out: list[PlannedEntry] = []
    inn: list[PlannedEntry] = []
    for k in sorted(set(on_hand) | set(counted), key=lambda x: (str(x[0]), str(x[1]))):
        have, want = on_hand.get(k, ZERO), counted.get(k, ZERO)
        lot, loc = k
        if lot in fresh:
            if have != 0:  # pragma: no cover - a lot without entries has no balance
                refuse(R6.OPENING_BALANCE_EXISTS, field="lines")
            if want > 0:
                inn.append(PlannedEntry("OPENING", lot, loc, want))
        elif want > have:
            inn.append(PlannedEntry("COUNT_ADJUSTMENT_IN", lot, loc, want - have))
        elif want < have:
            out.append(PlannedEntry("COUNT_ADJUSTMENT_OUT", lot, loc, have - want))
    return out + inn


_FAR: Final = dt.date.max
_EPOCH: Final = dt.datetime.min.replace(tzinfo=dt.UTC)


def suggest_order(lots: Iterable[LotFacts]) -> list[LotFacts]:
    """DEC-097 (a): nearest expiry first (no expiry last), then the oldest lot, then the id
    (deterministic)."""
    return sorted(lots, key=lambda x: (x.expiry_date or _FAR, x.created_at or _EPOCH, str(x.id)))


@dataclass(frozen=True)
class Pick:
    lot: Hashable
    location: Hashable
    qty: Decimal


def plan_reservation(
    need: Decimal, candidates: Sequence[tuple[Hashable, Hashable, Decimal]]
) -> tuple[list[Pick], Decimal]:
    """Greedy cover of ``need`` from ``(lot, location, free)`` in the given order. Returns picks +
    shortage."""
    left = need
    picks: list[Pick] = []
    for lot, loc, free in candidates:
        if left <= 0:
            break
        take = min(left, free)
        if take > 0:
            picks.append(Pick(lot, loc, take))
            left -= take
    return picks, max(left, ZERO)


# ------------------------------------------------------------------------------------------- freshness
class SnapshotFreshness(StrEnum):
    FRESH = "FRESH"
    STALE = "STALE"
    UNKNOWN = "UNKNOWN"


def freshness(
    as_of: dt.datetime | None, threshold: dt.timedelta | None, now: dt.datetime
) -> SnapshotFreshness:
    """DEC-016: the employer gives the allowed age; until then the banner passes the source's labelled
    TECHNICAL_DEFAULT (06.3 R1, REV-0634). Without a threshold (``None``) or without ``as_of`` -> UNKNOWN."""
    if as_of is None or threshold is None:
        return SnapshotFreshness.UNKNOWN
    if threshold <= dt.timedelta(0):
        raise ValueError("a staleness threshold is positive")
    return SnapshotFreshness.STALE if now - as_of > threshold else SnapshotFreshness.FRESH


# ------------------------------------------------------------------------------------------- snapshot rows
def balance_check(
    opening: Decimal | None, inbound: Decimal | None, outbound: Decimal | None, closing: Decimal | None
) -> str:
    """``OK`` / ``MISMATCH`` / ``INCOMPLETE`` of opening + inbound - outbound = closing (= DB CHECK)."""
    if opening is None or inbound is None or outbound is None or closing is None:
        return "INCOMPLETE"
    return "OK" if closing == opening + inbound - outbound else "MISMATCH"


@dataclass(frozen=True)
class SnapshotRow:
    uom_label: str
    uom: str | None
    opening: Decimal | None
    inbound: Decimal | None
    outbound: Decimal | None
    closing: Decimal | None


def control_totals(rows: Iterable[SnapshotRow]) -> list[dict[str, Any]]:
    """Totals per source unit label (never summed across units); a total is null when a row lacks it."""
    groups: dict[str, list[SnapshotRow]] = defaultdict(list)
    for r in rows:
        groups[r.uom_label].append(r)
    out: list[dict[str, Any]] = []
    for label in sorted(groups):
        rs = groups[label]

        def total(attr: str, rs: list[SnapshotRow] = rs) -> str | None:
            vals = [getattr(r, attr) for r in rs]
            return None if any(v is None for v in vals) else text6(sum(vals, ZERO))

        out.append(
            {
                "uom_label": label,
                "uom": rs[0].uom,
                "row_count": len(rs),
                "opening_total": total("opening"),
                "inbound_total": total("inbound"),
                "outbound_total": total("outbound"),
                "closing_total": total("closing"),
            }
        )
    return out


def totals_consistent(totals: Iterable[Mapping[str, Any]]) -> bool:
    """SNAPSHOT_CONTROL_TOTALS_FAILED when a complete unit group does not balance."""
    for t in totals:
        vals = [t[k] for k in ("opening_total", "inbound_total", "outbound_total", "closing_total")]
        if any(v is None for v in vals):
            continue
        o, i, x, c = (Decimal(v) for v in vals)
        if c != o + i - x:
            return False
    return True


# ------------------------------------------------------------------------------------------- reconciliation
@dataclass(frozen=True)
class Difference:
    material_id: Hashable
    uom: str | None
    erp_value: Decimal | None
    operational_value: Decimal | None

    @property
    def difference(self) -> Decimal | None:
        if self.erp_value is None or self.operational_value is None:
            return None
        return self.erp_value - self.operational_value


def reconcile(
    erp: Mapping[tuple[Hashable, str], Decimal | None], operational: Mapping[tuple[Hashable, str], Decimal]
) -> list[Difference]:
    """Differences only, per (material, unit): the accounted Rahkaran closing figure (signed evidence; None =
    incomplete in the export) against the ledger's on hand in the same unit. Equal figures are no finding;
    nothing is adjusted (DEC-102 (a), C-218)."""
    out: list[Difference] = []
    for key in sorted(set(erp) | set(operational), key=lambda k: (str(k[0]), k[1])):
        e = erp.get(key) if key in erp else ZERO
        o = operational.get(key, ZERO)
        if e is not None and e == o:
            continue
        out.append(Difference(key[0], key[1], e, o))
    return out


# ------------------------------------------------------------------------------------------- separation
@dataclass(frozen=True)
class BomLineIn:
    id: Hashable
    node_id: Hashable
    material_id: Hashable | None
    role: str
    colour_id: Hashable | None
    finish_id: Hashable | None
    unit: str | None
    net_qty: Decimal | None
    waste_rate: Decimal | None


@dataclass(frozen=True)
class RequirementKey:
    material_id: Hashable
    role: str
    colour_id: Hashable | None
    finish_id: Hashable | None
    unit: str


def separation_requirements(
    path_qty: Mapping[Hashable, Decimal], lines: Iterable[BomLineIn], multiplier: Decimal
) -> dict[RequirementKey, Decimal]:
    """BOM-02: Σ path_qty x net x (1 + waste) x multiplier per key; every line counts exactly once. A line
    without material / quantity / unit / waste -> BOM_INCOMPLETE (never a guessed zero)."""
    out: dict[RequirementKey, Decimal] = defaultdict(lambda: ZERO)
    for ln in lines:
        if ln.material_id is None or ln.net_qty is None or ln.unit is None or ln.waste_rate is None:
            refuse(
                R6.BOM_INCOMPLETE, field="bom_revision", detail="a released BOM line has no known quantity"
            )
        if ln.node_id not in path_qty:
            refuse(R6.BOM_INCOMPLETE, field="bom_revision", detail="a BOM line hangs on an unknown node")
        key = RequirementKey(ln.material_id, ln.role, ln.colour_id, ln.finish_id, ln.unit)
        out[key] += path_qty[ln.node_id] * ln.net_qty * (1 + ln.waste_rate) * multiplier
    return {k: v for k, v in out.items() if v > 0}


# ------------------------------------------------------------------------------------------- net requirement
@dataclass(frozen=True)
class NetInput:
    material_id: Hashable
    uom: str
    grade: str | None
    gross: Decimal
    forecast_consumed: Decimal
    eligible_free: Decimal
    reserved: Decimal
    open_supply: Decimal


def net_requirement(rows: Iterable[NetInput]) -> list[dict[str, Any]]:
    """DEC-106 (a): ``net = max(0, gross - eligible free - open supply)``; the gross already contains firm
    demand plus only the *remaining* forecast (the consumed part is shown, never added twice, PLAN-01)."""
    out: list[dict[str, Any]] = []
    for r in sorted(rows, key=lambda x: (str(x.material_id), x.uom, x.grade or "")):
        net = max(ZERO, r.gross - r.eligible_free - r.open_supply)
        out.append(
            {
                "material_id": r.material_id,
                "uom": r.uom,
                "required_grade_text": r.grade,
                "gross_qty": r.gross,
                "forecast_consumed_qty": r.forecast_consumed,
                "eligible_stock_qty": r.eligible_free,
                "reserved_qty": r.reserved,
                "open_supply_qty": r.open_supply,
                "net_qty": net,
            }
        )
    return out
