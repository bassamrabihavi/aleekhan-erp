"""Gate item (b) extract: the reviewed, anonymised input of the BOM / DXF golden (PHASE_04 / 04.6; DEC-077
(a)).

The golden test ``tests/test_phase04_gate_b_golden.py`` runs only on the work machine (Aio-Prog), where
``ALEEKHAN_PRIVATE_DIR`` holds ``phase04_gate_b/reconciliation_extract.json`` (outside the repository,
DEC-028). This module checks that file strictly **before** the comparison so a wrong or unsigned extract
fails loudly instead of passing or skipping silently:

* ``schema`` = :data:`SCHEMA`; ``sample`` = a short id (e.g. the PRD / BOM numbers);
* ``sources``: SHA-256 of the pattern DXF and of the BOM workbook the extract was taken from (the intake
  hashes, DEC-037) - the test never opens those files, it only records which ones were used;
* ``bom_parts`` (ref, label, cut_qty_per_unit, approved_die_count) and ``dxf_pieces`` (ref, label):
  labels, counts and die counts only - never a drawing, a workbook cell dump, a customer or a person;
* ``expected``: verdict (MATCH / MISMATCH), part / piece counts, discrepancy codes - written by
  engineering, not by code - and ``signed_by`` (the signer's platform username or role label) +
  ``signed_on`` (ISO date): DEC-077 (a) makes engineering's signature the source of the expected answer.

Pure: no file access, no database. Format and how-to: docs/integration/GATE_B_AIO_PROG.md.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any, Final

from .reconciliation import (
    D_COUNT,
    D_DUPLICATE_LABEL,
    D_EXTRA_IN_DXF,
    D_MISSING_IN_DXF,
    D_NO_DIE,
    D_NO_LABEL,
    MATCH,
    MISMATCH,
    BomPart,
    DxfPiece,
)

SCHEMA: Final = "aleekhan.gate_b.extract.v1"
CODES: Final = frozenset({D_COUNT, D_DUPLICATE_LABEL, D_EXTRA_IN_DXF, D_MISSING_IN_DXF, D_NO_DIE, D_NO_LABEL})
_SHA: Final = re.compile(r"[0-9a-f]{64}")
_REF: Final = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
MAX_ITEMS: Final = 500


class ExtractInvalid(ValueError):
    """The extract does not follow :data:`SCHEMA` (message = the JSON path, never a value)."""


@dataclass(frozen=True)
class Expected:
    verdict: str
    part_count: int
    piece_count: int
    discrepancy_codes: tuple[str, ...]
    signed_by: str
    signed_on: date


@dataclass(frozen=True)
class GateBExtract:
    sample: str
    dxf_sha256: str
    bom_sha256: str
    parts: tuple[BomPart, ...]
    pieces: tuple[DxfPiece, ...]
    expected: Expected


def _need(cond: bool, path: str) -> None:
    if not cond:
        raise ExtractInvalid(path)


def _count(value: Any, path: str) -> int:
    _need(isinstance(value, int) and not isinstance(value, bool) and value >= 0, path)
    return int(value)


def _label(value: Any, path: str) -> str:
    _need(isinstance(value, str) and len(value) <= 200, path)
    return str(value)


def parse_extract(data: Any) -> GateBExtract:
    _need(isinstance(data, Mapping), "$")
    _need(set(data) == {"schema", "sample", "sources", "bom_parts", "dxf_pieces", "expected"}, "$.keys")
    _need(data["schema"] == SCHEMA, "$.schema")
    _need(isinstance(data["sample"], str) and bool(_REF.fullmatch(data["sample"])), "$.sample")
    src = data["sources"]
    _need(isinstance(src, Mapping) and set(src) == {"dxf_sha256", "bom_sha256"}, "$.sources")
    for k in ("dxf_sha256", "bom_sha256"):
        _need(isinstance(src[k], str) and bool(_SHA.fullmatch(src[k])), f"$.sources.{k}")
    raw_parts, raw_pieces = data["bom_parts"], data["dxf_pieces"]
    _need(isinstance(raw_parts, list) and 0 < len(raw_parts) <= MAX_ITEMS, "$.bom_parts")
    _need(isinstance(raw_pieces, list) and 0 < len(raw_pieces) <= MAX_ITEMS, "$.dxf_pieces")
    parts = []
    for i, p in enumerate(raw_parts):
        at = f"$.bom_parts[{i}]"
        _need(
            isinstance(p, Mapping) and set(p) == {"ref", "label", "cut_qty_per_unit", "approved_die_count"},
            at,
        )
        _need(isinstance(p["ref"], str) and bool(_REF.fullmatch(p["ref"])), f"{at}.ref")
        cut = p["cut_qty_per_unit"]
        parts.append(
            BomPart(
                p["ref"],
                _label(p["label"], f"{at}.label"),
                None if cut is None else _count(cut, f"{at}.cut_qty_per_unit"),
                _count(p["approved_die_count"], f"{at}.approved_die_count"),
            )
        )
    pieces = []
    for i, d in enumerate(raw_pieces):
        at = f"$.dxf_pieces[{i}]"
        _need(isinstance(d, Mapping) and set(d) == {"ref", "label"}, at)
        _need(isinstance(d["ref"], str) and bool(_REF.fullmatch(d["ref"])), f"{at}.ref")
        pieces.append(DxfPiece(d["ref"], _label(d["label"], f"{at}.label")))
    e = data["expected"]
    keys = {"verdict", "part_count", "piece_count", "discrepancy_codes", "signed_by", "signed_on"}
    _need(isinstance(e, Mapping) and set(e) == keys, "$.expected")
    _need(e["verdict"] in (MATCH, MISMATCH), "$.expected.verdict")
    codes = e["discrepancy_codes"]
    _need(isinstance(codes, list) and all(c in CODES for c in codes), "$.expected.discrepancy_codes")
    _need((e["verdict"] == MATCH) == (not codes), "$.expected.discrepancy_codes")
    _need(isinstance(e["signed_by"], str) and 2 <= len(e["signed_by"].strip()) <= 64, "$.expected.signed_by")
    try:
        signed_on = date.fromisoformat(str(e["signed_on"]))
    except ValueError:
        raise ExtractInvalid("$.expected.signed_on") from None
    expected = Expected(
        e["verdict"],
        _count(e["part_count"], "$.expected.part_count"),
        _count(e["piece_count"], "$.expected.piece_count"),
        tuple(codes),
        e["signed_by"].strip(),
        signed_on,
    )
    _need(expected.part_count == len(parts), "$.expected.part_count")
    _need(expected.piece_count == len(pieces), "$.expected.piece_count")
    return GateBExtract(
        data["sample"], src["dxf_sha256"], src["bom_sha256"], tuple(parts), tuple(pieces), expected
    )
