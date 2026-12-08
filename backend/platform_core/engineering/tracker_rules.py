"""DEC-007 C / DEC-008 B tracker rules as pure functions (PHASE_03 / 03.3): classify a legacy code cell,
name the
legacy exception of a code that breaks the rule (never correct it), and suggest tracker-row -> die links.

Nothing here writes the Excel tracker or "fixes" a value: raw values stay as they are (C-79, C-81); a
suggestion is
only a suggestion - an engineering user confirms every link (DEC-007 C).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from .diecode import MATERIAL_SEGMENT, is_valid_die_code
from .dxf_parse import normalise_name

VALID: Final = "VALID"
EMPTY: Final = "EMPTY"
WRONG_LENGTH: Final = "WRONG_LENGTH"
NOT_DIGITS: Final = "NOT_DIGITS"
_ZW: Final = "‎‏‪‫‬‭‮﻿"  # direction / BOM marks (Rahkaran export)


@dataclass(frozen=True)
class CodeCell:
    raw: str | None  # the cell as text, unchanged (None = empty cell)
    validation: str
    code: str | None  # only when VALID


def classify_code_cell(value: Any) -> CodeCell:
    """A tracker code cell. A number that lost its leading zero is never padded: it is WRONG_LENGTH (13
    digits);
    a float cell is NOT_DIGITS. Direction marks around a pasted Rahkaran value are ignored for the check
    only."""
    if value is None:
        return CodeCell(None, EMPTY, None)
    if isinstance(value, bool):
        return CodeCell(str(value), NOT_DIGITS, None)
    if isinstance(value, int):
        raw = str(value)
    elif isinstance(value, float):
        raw = repr(value)
    else:
        raw = str(value)
    text = raw.strip().strip(_ZW).strip()
    if not text:
        return CodeCell(raw if raw else None, EMPTY, None)
    if is_valid_die_code(text):
        return CodeCell(raw[:64], VALID, text)
    if text.isascii() and text.isdigit():
        return CodeCell(raw[:64], WRONG_LENGTH, None)
    return CodeCell(raw[:64], NOT_DIGITS, None)


@dataclass(frozen=True)
class RuleView:
    """What the ACTIVE rule says (server data): prefix and the known type segments."""

    prefix: str
    type_segments: frozenset[str]


def legacy_exception(code: str, *, product_no: str | None, rule: RuleView) -> str | None:
    """The DEC-008 legacy exception reason of a VALID legacy code, or ``None`` when it follows the rule shape.

    Order of checks (one reason per code): other prefix, product digits differ from the product column,
    material
    segment ``00``, type segment not in the current table, material segment unknown."""
    if not is_valid_die_code(code):
        raise ValueError("a legacy exception is computed for a valid 14-digit code only")
    if code[0:4] != rule.prefix:
        return "OTHER_PREFIX"
    if product_no is not None and code[6:10] != product_no:
        return "PRODUCT_MISMATCH"
    if code[10:12] == "00":
        return "TYPE_SEGMENT_00"
    if code[4:6] not in rule.type_segments:
        return "TYPE_SEGMENT_UNMAPPED"
    if code[10:12] not in MATERIAL_SEGMENT.values():
        return "OTHER"
    return None


# ------------------------------------------------------------------------------------------- suggestions
@dataclass(frozen=True)
class DieFacts:
    die_id: str
    code: str | None  # live code of the die (any registry status), if any
    name_key: str
    product_no: str | None
    file_names: frozenset[str]  # normalised original names of the die's DXF artifacts


@dataclass(frozen=True)
class EntryFacts:
    code: str | None
    die_name_raw: str
    product_ref_raw: str
    file_name_raw: str


@dataclass(frozen=True)
class Suggestion:
    die_id: str
    basis: str  # TrackerLinkBasis value


def suggest_links(entry: EntryFacts, dies: Iterable[DieFacts]) -> list[Suggestion]:
    """Deterministic suggestions, strongest basis first, at most one per die: CODE_EXACT (same 14-digit code),
    NAME_PRODUCT (same normalised die name + same product digits), FILE_NAME (same normalised file name)."""
    name = normalise_name(entry.die_name_raw)
    product = (entry.product_ref_raw or "").strip()
    file_name = normalise_name(entry.file_name_raw)
    out: dict[str, Suggestion] = {}
    ordered = sorted(dies, key=lambda d: d.die_id)
    for d in ordered:
        if entry.code and d.code == entry.code:
            out.setdefault(d.die_id, Suggestion(d.die_id, "CODE_EXACT"))
    for d in ordered:
        if name and product and d.name_key == name and d.product_no == product:
            out.setdefault(d.die_id, Suggestion(d.die_id, "NAME_PRODUCT"))
    for d in ordered:
        if file_name and file_name in d.file_names:
            out.setdefault(d.die_id, Suggestion(d.die_id, "FILE_NAME"))
    rank = {"CODE_EXACT": 0, "NAME_PRODUCT": 1, "FILE_NAME": 2}
    return sorted(out.values(), key=lambda s: (rank[s.basis], s.die_id))


def description_shape(die_type: str, die_name: str, product: str) -> str:
    """The legacy description formula shape (PHASE_03_SOURCE_FACTS A.8), for comparison only - the system
    never
    rewrites a stored description."""
    return f"تیغه {die_type} {die_name} کد محصول: {product}"


def description_differs(aleekhan: str, rahkaran: str) -> bool:
    """A text comparison after the same normalisation on both sides (``Code search!K`` is a plain compare)."""
    return normalise_name(aleekhan) != normalise_name(rahkaran)


def duplicate_codes(codes: Iterable[str | None]) -> Mapping[str, int]:
    """Codes that appear on more than one row (C-81) -> their row count."""
    counts: dict[str, int] = {}
    for c in codes:
        if c:
            counts[c] = counts.get(c, 0) + 1
    return {c: n for c, n in sorted(counts.items()) if n > 1}
