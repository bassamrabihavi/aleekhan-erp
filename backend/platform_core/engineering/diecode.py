"""DEC-008 B die-code rule as pure functions (PHASE_03 / 03.3; ID-01, DIE-01..03): build / parse a 14-digit
die
code, propose the sequence of a new die, and replay a tracker history (golden).

Rule (DECISION_LOG 2026-12-07, live formula ``Sheet3!M``, PHASE_03_SOURCE_FACTS A.4)::

    code = P (4) + T (2, product type) + product number (4) + material (01 wood / 02 metal) + sequence (2)

* Every segment is **text** with its leading zeros; integers are refused, never padded.
* The sequence of a new (product, die name, material) = the number of distinct die names already used in the
  sequence scope + 1, two digits, 01..99; the same (product, die name, material) reuses its code.
* The literal prefix P and the product-type -> T table are server data (``DieCodeRuleRevision`` /
  ``DieCodeTypeSegment``); they are never in Git. Tests use the synthetic prefix ``9999`` and ``9x`` types.

Sequence scope (open technical question for the golden run, not a business choice): the source facts
describe the
count both "per product" (A.4) and as "(T, product, type) groups" (A.6). The two readings are the two
implemented
specs below; a rule revision names one of them in ``rule_spec`` and can only be activated after the golden run
reproduces **every** formula-built code of the tracker under that spec (DEC-008 activation, DB CHECK
``ck_engineering_die_rule_activation``). A spec this engine does not implement is refused at issue time
(``RULE_SPEC_NOT_IMPLEMENTED``, DEC-008).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Final

from .dxf_parse import normalise_name
from .refusals import Reason, refuse

DECISION: Final = "DEC-008"
MATERIAL_SEGMENT: Final[Mapping[str, str]] = MappingProxyType({"WOOD": "01", "METAL": "02"})
SEGMENT_MATERIAL: Final[Mapping[str, str]] = MappingProxyType({v: k for k, v in MATERIAL_SEGMENT.items()})
SCOPE_PRODUCT: Final = "PRODUCT"
SCOPE_PRODUCT_MATERIAL: Final = "PRODUCT_MATERIAL"
MAX_SEQ: Final = 99
_D2: Final = re.compile(r"[0-9]{2}")
_D4: Final = re.compile(r"[0-9]{4}")
_D14: Final = re.compile(r"[0-9]{14}")


def rule_spec(seq_scope: str) -> dict[str, Any]:
    """The ``rule_spec`` JSON of a DEC-008 B rule revision with the given sequence scope."""
    if seq_scope not in (SCOPE_PRODUCT, SCOPE_PRODUCT_MATERIAL):
        refuse(Reason.INVALID, field="seq_scope")
    return {
        "decision": DECISION,
        "option": "B",
        "layout": ["PREFIX4", "TYPE2", "PRODUCT4", "MATERIAL2", "SEQ2"],
        "material_segments": dict(MATERIAL_SEGMENT),
        "seq": "DISTINCT_NAMES_IN_SCOPE_PLUS_1",
        "seq_scope": seq_scope,
        "reuse_key": ["product", "material", "name_key"],
        "spec_version": 1,
    }


IMPLEMENTED_SPECS: Final = (rule_spec(SCOPE_PRODUCT), rule_spec(SCOPE_PRODUCT_MATERIAL))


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
    """What is already used: distinct names per scope and the sequence of every reuse key."""

    scope: str
    names: dict[tuple[str, ...], list[str]] = field(default_factory=dict)  # scope key -> names in order
    seq_of_key: dict[tuple[str, str, str], int] = field(default_factory=dict)  # (product, material, name)

    def scope_key(self, product: str, material: str) -> tuple[str, ...]:
        return (product,) if self.scope == SCOPE_PRODUCT else (product, material)

    def propose(self, product: str, material: str, key: str) -> tuple[int, bool]:
        """``(seq, reused)`` for (product, material, name key) - pure, the state is not changed."""
        reused = self.seq_of_key.get((product, material, key))
        if reused is not None:
            return reused, True
        used = self.names.get(self.scope_key(product, material), [])
        return len(set(used)) + 1, False

    def record(self, product: str, material: str, key: str, seq: int) -> None:
        bucket = self.names.setdefault(self.scope_key(product, material), [])
        if key not in bucket:
            bucket.append(key)
        self.seq_of_key.setdefault((product, material, key), seq)


def state_from(scope: str, used: Iterable[tuple[str, str, str, int]]) -> SequenceState:
    """``used`` = (product key, material, name key, seq) of the codes already in the registry, in issue
    order."""
    state = SequenceState(scope)
    for product, material, key, seq in used:
        state.record(product, material, key, seq)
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
    formula_built: bool  # the row carries the live Sheet3!M formula


@dataclass(frozen=True)
class GoldenReplay:
    scope: str
    rows: int
    formula_rows: int
    formula_matched: int
    mismatch_indexes: tuple[int, ...]
    skipped_indexes: tuple[int, ...]  # formula rows that cannot be checked (unmapped T, unknown material)

    @property
    def complete(self) -> bool:
        return (
            self.formula_rows > 0 and self.formula_matched == self.formula_rows and not self.skipped_indexes
        )

    def summary(self) -> dict[str, Any]:
        return {
            "scope": self.scope,
            "rows": self.rows,
            "formula_rows": self.formula_rows,
            "formula_matched": self.formula_matched,
            "not_reproduced": len(self.mismatch_indexes),
            "first_mismatch_indexes": list(self.mismatch_indexes[:20]),
            "skipped": len(self.skipped_indexes),
            "complete": self.complete,
        }


def replay(rows: Iterable[TrackerRow], scope: str) -> GoldenReplay:
    """Replay the register in row order: every formula-built row must equal the code the rule proposes from
    the
    rows above it. Every row (formula or pasted) then records its own name and sequence (history counts)."""
    state = SequenceState(scope)
    total = formula = matched = 0
    mismatch: list[int] = []
    skipped: list[int] = []
    for i, row in enumerate(rows):
        total += 1
        product = f"{row.type_segment}:{row.product_no}"
        material = row.material
        key = normalise_name(row.die_name)
        checkable = bool(
            row.type_segment and material in MATERIAL_SEGMENT and key and _D4.fullmatch(row.product_no or "")
        )
        if row.formula_built:
            formula += 1
            if not checkable or not _D4.fullmatch(row.prefix or "") or not _D2.fullmatch(row.type_segment):
                skipped.append(i)
            else:
                seq, _reused = state.propose(product, material, key)
                expected = (
                    row.prefix + row.type_segment + row.product_no + MATERIAL_SEGMENT[material] + f"{seq:02d}"
                    if seq <= MAX_SEQ
                    else ""
                )
                if expected and expected == row.code:
                    matched += 1
                else:
                    mismatch.append(i)
        if checkable and is_valid_die_code(row.code):
            state.record(product, material, key, int(row.code[12:14]))
    return GoldenReplay(scope, total, formula, matched, tuple(mismatch), tuple(skipped))
