"""DEC-008 B die-code rule as pure functions (PHASE_03 / 03.3; ID-01, DIE-01..03): build / parse a 14-digit
die
code, propose the sequence of a new die, and replay a tracker history (golden).

Rule (DECISION_LOG 2026-12-07, live formula ``Sheet3!M``, PHASE_03_SOURCE_FACTS A.4)::

    code = P (4) + T (2, product type) + product number (4) + material (01 wood / 02 metal) + sequence (2)

* Every segment is **text** with its leading zeros; integers are refused, never padded.
* The sequence follows the live ``Sheet3`` formula (REV-0332, read from the formulas by the orchestrator):
  the sequence of a **new** (product, material, die name) = 1 + the number of earlier *first occurrences* of
  the same **product number** (column C only: not T, not the material); the same (product, material, die
  name) reuses the sequence of its first row. It is a count, not ``max + 1`` (legacy gaps do not matter).
  A first occurrence is a row whose key had not appeared above it: the key is (product, material, name) on
  formula-built / engine-issued rows and (product, name) on static legacy rows (their ``COUNTIFS`` ignores the
  material). Two digits, 01..99; above 99 the issue is refused (``DIE_CODE_SEQUENCE_EXHAUSTED``).
* The literal prefix P and the product-type -> T table are server data (``DieCodeRuleRevision`` /
  ``DieCodeTypeSegment``); they are never in Git. Tests use the synthetic prefix ``9999`` and ``9x`` types.

A rule revision stores :func:`rule_spec` and can only be activated after the golden run reproduces **every**
formula-built code of the tracker (DEC-008 activation, DB CHECK ``ck_engineering_die_rule_activation``). A
spec this engine does not implement (including the superseded spec_version 1 readings) is refused at issue
time (``RULE_SPEC_NOT_IMPLEMENTED``, DEC-008).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Final

from .dxf_parse import normalise_name
from .refusals import Reason, refuse

DECISION: Final = "DEC-008"
MATERIAL_SEGMENT: Final[Mapping[str, str]] = MappingProxyType({"WOOD": "01", "METAL": "02"})
SEGMENT_MATERIAL: Final[Mapping[str, str]] = MappingProxyType({v: k for k, v in MATERIAL_SEGMENT.items()})
SCOPE_PRODUCT: Final = "PRODUCT"  # the only sequence scope: the product number (REV-0332)
MAX_SEQ: Final = 99
_D2: Final = re.compile(r"[0-9]{2}")
_D4: Final = re.compile(r"[0-9]{4}")
_D14: Final = re.compile(r"[0-9]{14}")


def rule_spec(seq_scope: str) -> dict[str, Any]:
    """The ``rule_spec`` JSON of a DEC-008 B rule revision with the given sequence scope."""
    if seq_scope != SCOPE_PRODUCT:
        refuse(Reason.INVALID, field="seq_scope", detail="the live rule counts per product number only")
    return {
        "decision": DECISION,
        "option": "B",
        "layout": ["PREFIX4", "TYPE2", "PRODUCT4", "MATERIAL2", "SEQ2"],
        "material_segments": dict(MATERIAL_SEGMENT),
        "seq": "FIRST_OCCURRENCES_IN_SCOPE_PLUS_1",
        "seq_scope": seq_scope,
        "scope_key": ["product_no"],
        "first_occurrence_key": {
            "issued": ["product_no", "material", "name_key"],
            "legacy": ["product_no", "name_key"],
        },
        "reuse_key": ["product_no", "material", "name_key"],
        "spec_version": 2,
    }


IMPLEMENTED_SPECS: Final = (rule_spec(SCOPE_PRODUCT),)


def spec_scope(spec: Mapping[str, Any]) -> str:
    """The sequence scope of an implemented spec; anything else is ``RULE_SPEC_NOT_IMPLEMENTED`` (DEC-008)."""
    for known in IMPLEMENTED_SPECS:
        if dict(spec) == known:
            return str(known["seq_scope"])
    refuse(Reason.RULE_SPEC_NOT_IMPLEMENTED, field="rule_revision")


def _segment(value: Any, pattern: re.Pattern[str], fld: str) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        refuse(Reason.SEGMENT_FORMAT, field=fld, detail=f"{fld} must be ASCII digits as text")
    return value


@dataclass(frozen=True)
class DieCodeParts:
    prefix: str
    type_segment: str
    product_segment: str
    material_segment: str
    seq_segment: str

    @property
    def code(self) -> str:
        return (
            self.prefix + self.type_segment + self.product_segment + self.material_segment + self.seq_segment
        )

    @property
    def material(self) -> str | None:
        return SEGMENT_MATERIAL.get(self.material_segment)

    @property
    def seq(self) -> int:
        return int(self.seq_segment)


def seq_segment(seq: int) -> str:
    if not isinstance(seq, int) or isinstance(seq, bool) or seq < 1:
        refuse(Reason.INVALID, field="seq")
    if seq > MAX_SEQ:
        refuse(
            Reason.DIE_CODE_SEQUENCE_EXHAUSTED, field="seq", detail="the two-digit sequence would exceed 99"
        )
    return f"{seq:02d}"


def build_parts(prefix: str, type_segment: str, product_no: str, material: str, seq: int) -> DieCodeParts:
    if material not in MATERIAL_SEGMENT:
        refuse(Reason.INVALID, field="material")
    return DieCodeParts(
        _segment(prefix, _D4, "prefix_segment"),
        _segment(type_segment, _D2, "type_segment"),
        _segment(product_no, _D4, "product_segment"),
        MATERIAL_SEGMENT[material],
        seq_segment(seq),
    )


def build_die_code(prefix: str, type_segment: str, product_no: str, material: str, seq: int) -> str:
    return build_parts(prefix, type_segment, product_no, material, seq).code


def is_valid_die_code(code: Any) -> bool:
    return isinstance(code, str) and bool(_D14.fullmatch(code))


def parse_die_code(code: Any) -> DieCodeParts:
    """Split a 14-digit text into its five segments (format only; the material / seq may be legacy values)."""
    if not is_valid_die_code(code):
        refuse(Reason.DIE_CODE_FORMAT, field="code")
    return DieCodeParts(code[0:4], code[4:6], code[6:10], code[10:12], code[12:14])


# --------------------------------------------------------------------------------------------- proposals
def name_key(name: str) -> str:
    key = normalise_name(name)
    if not key:
        refuse(Reason.REQUIRED, field="die_name")
    return key[:200]


@dataclass
class SequenceState:
    """The live-formula state of one or more product numbers, fed in register order.

    ``firsts``   product -> number of first occurrences so far (the formula's ``SUMIFS(H, H, 1, C, Cn)``)
    ``seen_pmk`` (product, material, name) keys seen (formula ``COUNTIFS(C, E, B)``)
    ``seen_pk``  (product, name) keys seen (legacy ``COUNTIFS(C, E)``)
    ``seq_of_key`` the sequence of the FIRST row of every (product, material, name) (formula ``MATCH`` on J);
    ``None`` when that row's sequence is unknown (a legacy row without a readable code)."""

    scope: str = SCOPE_PRODUCT
    firsts: dict[str, int] = field(default_factory=dict)
    seen_pmk: set[tuple[str, str, str]] = field(default_factory=set)
    seen_pk: set[tuple[str, str]] = field(default_factory=set)
    seq_of_key: dict[tuple[str, str, str], int | None] = field(default_factory=dict)

    def propose(self, product: str, material: str, key: str) -> tuple[int | None, bool]:
        """``(seq, reused)`` of a new formula-built / issued row - pure, the state is not changed."""
        pmk = (product, material, key)
        if pmk in self.seen_pmk:
            return self.seq_of_key.get(pmk), True
        return self.firsts.get(product, 0) + 1, False

    def record(self, product: str, material: str, key: str, seq: int | None, *, legacy: bool = False) -> None:
        """Feed one register row (after :meth:`propose` for a formula row). ``legacy`` = a static row whose
        first occurrence is per (product, name)."""
        pmk = (product, material, key)
        first = (product, key) not in self.seen_pk if legacy else pmk not in self.seen_pmk
        if first:
            self.firsts[product] = self.firsts.get(product, 0) + 1
        self.seen_pmk.add(pmk)
        self.seen_pk.add((product, key))
        self.seq_of_key.setdefault(pmk, seq)


def state_from(scope: str, used: Iterable[tuple[str, str, str, int | None, bool]]) -> SequenceState:
    """``used`` = (product number, material, name key, seq, legacy) of the registry rows in register order."""
    if scope != SCOPE_PRODUCT:
        refuse(Reason.RULE_SPEC_NOT_IMPLEMENTED, field="rule_revision")
    state = SequenceState(scope)
    for product, material, key, seq, legacy in used:
        state.record(product, material, key, seq, legacy=legacy)
    return state


# ---------------------------------------------------------------------------------------------- golden
@dataclass(frozen=True)
class TrackerRow:
    """One code-register row for the golden replay (values as text; never logged)."""

    prefix: str
    type_segment: str  # T of the row's product type (from the engineering table), '' if unmapped
    product_no: str
    material: str  # WOOD / METAL / '' (unknown)
    die_name: str
    code: str  # the cell value as text
    formula_built: bool  # the row carries the live Sheet3!M formula (else a static legacy row)
    material_key: str = ""  # the raw material cell for the occurrence keys ('' = use ``material``)


@dataclass(frozen=True)
class GoldenReplay:
    scope: str
    rows: int
    formula_rows: int
    formula_matched: int
    mismatch_indexes: tuple[int, ...]
    skipped_indexes: tuple[int, ...]  # formula rows that cannot be checked (no T, unknown material, no name)

    @property
    def complete(self) -> bool:
        return (
            self.formula_rows > 0 and self.formula_matched == self.formula_rows and not self.skipped_indexes
        )

    @property
    def checkable(self) -> int:
        return self.formula_rows - len(self.skipped_indexes)

    @property
    def reproduces_all_checkable(self) -> bool:
        """Golden evidence: every checkable formula row reproduced (activation needs :attr:`complete`)."""
        return self.checkable > 0 and self.formula_matched == self.checkable

    def summary(self) -> dict[str, Any]:
        return {
            "scope": self.scope,
            "rows": self.rows,
            "formula_rows": self.formula_rows,
            "formula_matched": self.formula_matched,
            "not_reproduced": len(self.mismatch_indexes),
            "first_mismatch_indexes": list(self.mismatch_indexes[:20]),
            "skipped": len(self.skipped_indexes),
            "checkable": self.checkable,
            "reproduces_all_checkable": self.reproduces_all_checkable,
            "complete": self.complete,
        }


def _legacy_seq(code: str) -> int | None:
    """A static row's ``I`` = ``RIGHT(M, 2)``."""
    tail = (code or "")[-2:]
    return int(tail) if len(tail) == 2 and tail.isascii() and tail.isdigit() else None


def replay(
    rows: Iterable[TrackerRow],
    scope: str = SCOPE_PRODUCT,
    *,
    key_fn: Callable[[str], str] = normalise_name,
) -> GoldenReplay:
    """Replay the register in row order under the live formula: every checkable formula-built row must equal
    the code the rule proposes from the rows above it. Every row with a product (formula or static) feeds the
    state; a static row's sequence is its own code's last two digits. ``key_fn`` turns a die name into the
    occurrence key (the engine's :func:`normalise_name` by default)."""
    if scope != SCOPE_PRODUCT:
        refuse(Reason.RULE_SPEC_NOT_IMPLEMENTED, field="rule_revision")
    state = SequenceState(scope)
    total = formula = matched = 0
    mismatch: list[int] = []
    skipped: list[int] = []
    for i, row in enumerate(rows):
        total += 1
        product = row.product_no or ""
        if not product:
            continue  # a blank row (no die): never a formula row, never in the state
        material = row.material
        mkey = row.material_key or material
        key = key_fn(row.die_name)
        if not row.formula_built:
            state.record(product, mkey, key, _legacy_seq(row.code), legacy=True)
            continue
        formula += 1
        seq, _reused = state.propose(product, mkey, key)
        state.record(product, mkey, key, seq)
        checkable = bool(
            _D2.fullmatch(row.type_segment or "")
            and material in MATERIAL_SEGMENT
            and key
            and _D4.fullmatch(product)
            and _D4.fullmatch(row.prefix or "")
        )
        if not checkable:
            skipped.append(i)
            continue
        expected = (
            row.prefix + row.type_segment + product + MATERIAL_SEGMENT[material] + f"{seq:02d}"
            if seq is not None and 1 <= seq <= MAX_SEQ
            else ""
        )
        if expected and expected == row.code:
            matched += 1
        else:
            mismatch.append(i)
    return GoldenReplay(scope, total, formula, matched, tuple(mismatch), tuple(skipped))
