"""PHASE_04 Gate item (b): BOM / DXF sample reconciliation golden (04.3 harness; DEC-077 (a) APPROVED rule,
docs/discovery/PHASE_04_DISCOVERY.md section 7).

The comparison runs only where the private factory sources exist (``ALEEKHAN_PRIVATE_DIR``, read-only, outside
the repository; DEC-028). It reads a reviewed, anonymised extract of the PRD279 pattern DXF pieces and the
BOM-0279 PART rows (``<ALEEKHAN_PRIVATE_DIR>/phase04_gate_b/reconciliation_extract.json``: labels, counts, die
counts only - never the raw workbook or drawing) and feeds
:func:`platform_core.engineering.reconciliation.reconcile`. The expected verdict comes from the same extract
(signed by engineering), never from this code.

On a machine without the private sources the test is SKIPPED with the reason - it is never faked and never
counted as a pass. Nothing here opens, copies or executes a raw private file.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from platform_core.engineering import reconciliation

ENV = "ALEEKHAN_PRIVATE_DIR"
EXTRACT = Path("phase04_gate_b") / "reconciliation_extract.json"


def _extract() -> dict[str, Any]:
    root = os.environ.get(ENV, "").strip()
    if not root:
        pytest.skip(
            f"Gate (b) BOM/DXF golden needs the private PRD279 / BOM-0279 samples: {ENV} is not set on this "
            "machine (DEC-028; never faked)"
        )
    path = Path(root) / EXTRACT
    if not path.is_file():
        pytest.skip(
            f"Gate (b) BOM/DXF golden: {ENV} is set but the reviewed extract {EXTRACT} does not exist yet "
            "(PHASE_04_DISCOVERY section 7 G facts pending; never faked)"
        )
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def test_gate_b_bom_dxf_reconciliation_golden() -> None:
    data = _extract()
    parts = [
        reconciliation.BomPart(
            str(p["ref"]), str(p["label"]), p.get("cut_qty_per_unit"), int(p["approved_die_count"])
        )
        for p in data["bom_parts"]
    ]
    pieces = [reconciliation.DxfPiece(str(p["ref"]), str(p["label"])) for p in data["dxf_pieces"]]
    result = reconciliation.reconcile(parts, pieces)
    expected = data["expected"]
    assert result.verdict == expected["verdict"]
    assert (result.part_count, result.piece_count) == (expected["part_count"], expected["piece_count"])
    assert sorted(d.code for d in result.discrepancies) == sorted(expected.get("discrepancy_codes", []))
