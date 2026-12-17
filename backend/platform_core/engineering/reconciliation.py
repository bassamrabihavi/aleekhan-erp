"""BOM <-> pattern DXF reconciliation comparator (PHASE_04 / 04.3; Gate item b; C-126).

Decision applied: DEC-077 (a) APPROVED (employer 2026-12-17): the PART nodes of a BOM
revision are compared with the closed pieces of the CURRENT_APPROVED pattern DXF by **count and label**, and
every cut part needs exactly one APPROVED die revision. Areas are not compared (option (b) needs a
golden-tested AutoBOM rule first). The comparator is pure (no DB, no file access): 04.4 feeds it from the
stored pattern pieces; the Gate golden test feeds it from the private PRD279 sample and is SKIPPED where the
private sources are absent (DEC-028), never faked.

Labels are matched on the folded key (:func:`platform_core.material.aliases.fold`: Persian / Arabic letters,
ZWNJ, digits, case and spacing), never fuzzily; an unmatched label is a discrepancy, not a guess. The verdict
is ``MATCH`` only when there is no discrepancy. Not part of the release rule set: the approved DEC-077 (a)
keeps the reconciliation outside release until golden samples exist (a later reviewed change adds it).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, Final

from platform_core.material.aliases import fold

MATCH: Final = "MATCH"
MISMATCH: Final = "MISMATCH"
D_COUNT: Final = "PIECE_COUNT_MISMATCH"
D_MISSING_IN_DXF: Final = "PART_NOT_IN_DXF"
D_EXTRA_IN_DXF: Final = "DXF_PIECE_NOT_IN_BOM"
D_NO_DIE: Final = "CUT_PART_WITHOUT_APPROVED_DIE"
D_DUPLICATE_LABEL: Final = "DUPLICATE_LABEL"
D_NO_LABEL: Final = "PIECE_WITHOUT_LABEL"


@dataclass(frozen=True)
class BomPart:
    ref: str
    label: str
    cut_qty_per_unit: int | None
    approved_die_count: int  # APPROVED die revisions linked to this part (0, 1, more)


@dataclass(frozen=True)
class DxfPiece:
    ref: str
    label: str


@dataclass(frozen=True)
class Discrepancy:
    code: str
    ref: str = ""
    label: str = ""
    detail: str = ""

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "ref": self.ref, "label": self.label, "detail": self.detail}


@dataclass(frozen=True)
class Reconciliation:
    verdict: str
    part_count: int
    piece_count: int
    discrepancies: list[Discrepancy] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict,
            "part_count": self.part_count,
            "piece_count": self.piece_count,
            "discrepancies": [d.as_dict() for d in self.discrepancies],
        }


def reconcile(parts: Iterable[BomPart], pieces: Iterable[DxfPiece]) -> Reconciliation:
    """Compare BOM PART nodes with DXF pieces (count + folded label) and the die per cut part."""
    ps = list(parts)
    ds = list(pieces)
    out: list[Discrepancy] = []
    if len(ps) != len(ds):
        out.append(Discrepancy(D_COUNT, detail=f"{len(ps)} part(s) vs {len(ds)} piece(s)"))
    part_keys: Counter[str] = Counter()
    for p in ps:
        key = fold(p.label)
        if not key:
            out.append(Discrepancy(D_NO_LABEL, ref=p.ref))
            continue
        part_keys[key] += 1
        if (p.cut_qty_per_unit or 0) > 0 and p.approved_die_count != 1:
            out.append(
                Discrepancy(
                    D_NO_DIE, ref=p.ref, label=p.label, detail=f"{p.approved_die_count} approved die(s)"
                )
            )
    piece_keys: Counter[str] = Counter()
    for d in ds:
        key = fold(d.label)
        if not key:
            out.append(Discrepancy(D_NO_LABEL, ref=d.ref))
            continue
        piece_keys[key] += 1
    for key, n in sorted(part_keys.items()):
        if n > 1:
            out.append(Discrepancy(D_DUPLICATE_LABEL, label=key, detail=f"{n} BOM parts"))
    for key, n in sorted(piece_keys.items()):
        if n > 1:
            out.append(Discrepancy(D_DUPLICATE_LABEL, label=key, detail=f"{n} DXF pieces"))
    for key in sorted(set(part_keys) - set(piece_keys)):
        out.append(Discrepancy(D_MISSING_IN_DXF, label=key))
    for key in sorted(set(piece_keys) - set(part_keys)):
        out.append(Discrepancy(D_EXTRA_IN_DXF, label=key))
    return Reconciliation(MATCH if not out else MISMATCH, len(ps), len(ds), out)
