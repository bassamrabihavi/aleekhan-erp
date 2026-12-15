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
* Names are compared as the formula's ``COUNTIFS`` / ``MATCH`` do (REV-0333, :func:`excel_name_key`): exact
  text, case-insensitive; ي / ی, ك / ک, ZWNJ and extra spaces are different names for the sequence.
* The literal prefix P and the product-type -> T table are server data (``DieCodeRuleRevision`` /
  ``DieCodeTypeSegment``); they are never in Git. Tests use the synthetic prefix ``9999`` and ``9x`` types.

A rule revision stores :func:`rule_spec` and can only be activated after the golden run reproduces **every**
formula-built code of the tracker (DEC-008 activation, DB CHECK ``ck_engineering_die_rule_activation``). A
spec this engine does not implement (including the superseded spec_version 1 readings) is refused at issue
time (``RULE_SPEC_NOT_IMPLEMENTED``, DEC-008).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Final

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
        "name_key": "EXCEL_TEXT_CASEFOLD",  # REV-0333: exact text, case-insensitive, no other folding
        "spec_version": 3,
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
NAME_KEY_MAX: Final = 200  # engineering_die_code.name_key


def excel_name_key(value: Any) -> str:
    """The die-name occurrence key exactly as the live formula's ``COUNTIFS`` / ``MATCH`` compare it
    (REV-0333, DEC-008 "formalise the live formula"): the text as is, case-insensitive. NO other folding -
    Arabic ي / ك and Persian ی / ک, ZWNJ, and extra / leading / trailing spaces are DIFFERENT keys. A
    whole-number float cell reads as its integer text. :func:`normalise_name` is for display, search and
    candidate matching only and never drives the code sequence.

    REV-0340 (pinned in ``test_phase03_name_key``): case-insensitivity uses ``str.casefold``, a documented
    deviation from Excel for a few non-Persian letters - ``casefold`` folds German sharp s (``ß``) to ``ss``
    and the final sigma like the other sigma, Excel's compare does not. Persian / Arabic letters, digits and
    ASCII behave exactly like ``lower()`` (no case), so the tracker's die names are unaffected."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).casefold()


def name_key(name: str) -> str:
    """The reuse / sequence key of a die name for an issue (:func:`excel_name_key`); a blank name is refused
    and a key longer than the column is refused (never truncated: truncation would merge two names)."""
    key = excel_name_key(name)
    if not key.strip():
        refuse(Reason.REQUIRED, field="die_name")
    if len(key) > NAME_KEY_MAX:
        refuse(Reason.INVALID, field="die_name", detail=f"a die name is at most {NAME_KEY_MAX} characters")
    return key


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
    """Result of :func:`replay` (counts and row indexes only).

    ``formula_rows``  every formula row with a product (the live ``Sheet3!M`` formula is in the cell);
    ``invalid_code_indexes`` formula rows whose cell is NOT a 14-digit code (the formula built no code, e.g. a
    4-character or 13-character result - PHASE_03_SOURCE_FACTS A.5): they feed the sequence state like any row
    but are not formula-built codes, so they are counted and never checked (03.6);
    ``formula_codes`` = ``formula_rows`` - invalid = the formula-built codes DEC-008 asks to reproduce;
    ``skipped_indexes`` formula-built codes that cannot be checked (no T, unknown material, no name,
    product not 4 digits, prefix not 4 digits) - any skipped code blocks activation."""

    scope: str
    rows: int
    formula_rows: int
    formula_matched: int
    mismatch_indexes: tuple[int, ...]
    skipped_indexes: tuple[int, ...]
    invalid_code_indexes: tuple[int, ...] = ()

    @property
    def formula_codes(self) -> int:
        return self.formula_rows - len(self.invalid_code_indexes)

    @property
    def complete(self) -> bool:
        return (
            self.formula_codes > 0 and self.formula_matched == self.formula_codes and not self.skipped_indexes
        )

    @property
    def checkable(self) -> int:
        return self.formula_codes - len(self.skipped_indexes)

    @property
    def reproduces_all_checkable(self) -> bool:
        """Golden evidence: every checkable formula row reproduced (activation needs :attr:`complete`)."""
        return self.checkable > 0 and self.formula_matched == self.checkable

    def summary(self) -> dict[str, Any]:
        return {
            "scope": self.scope,
            "rows": self.rows,
            "formula_rows": self.formula_rows,
            "formula_invalid_code_rows": len(self.invalid_code_indexes),
            "formula_codes": self.formula_codes,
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


def replay(rows: Iterable[TrackerRow], scope: str = SCOPE_PRODUCT) -> GoldenReplay:
    """Replay the register in row order under the live formula: every checkable formula-built code must equal
    the code the rule proposes from the rows above it. Every row with a product (formula or static) feeds the
    state; a static row's sequence is its own code's last two digits. Names are keyed with
    :func:`excel_name_key` - the same key :func:`name_key` gives an issue (one key for engine and golden). A
    formula row whose cell is not a 14-digit code is not a formula-built code (counted, never checked)."""
    if scope != SCOPE_PRODUCT:
        refuse(Reason.RULE_SPEC_NOT_IMPLEMENTED, field="rule_revision")
    state = SequenceState(scope)
    total = formula = matched = 0
    mismatch: list[int] = []
    skipped: list[int] = []
    invalid: list[int] = []
    for i, row in enumerate(rows):
        total += 1
        product = row.product_no or ""
        if not product:
            continue  # a blank row (no die): never a formula row, never in the state
        material = row.material
        mkey = row.material_key or material
        key = excel_name_key(row.die_name)
        if not row.formula_built:
            state.record(product, mkey, key, _legacy_seq(row.code), legacy=True)
            continue
        formula += 1
        seq, _reused = state.propose(product, mkey, key)
        state.record(product, mkey, key, seq)
        if not is_valid_die_code(row.code):
            invalid.append(i)
            continue
        checkable = bool(
            _D2.fullmatch(row.type_segment or "")
            and material in MATERIAL_SEGMENT
            and key.strip()  # the engine refuses a blank name (name_key)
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
    return GoldenReplay(scope, total, formula, matched, tuple(mismatch), tuple(skipped), tuple(invalid))
