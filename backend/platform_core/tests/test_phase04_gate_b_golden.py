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

04.6: the extract is checked strictly first (``engineering.gate_b_extract.parse_extract``, schema
``aleekhan.gate_b.extract.v1``: source hashes, labels / counts only, engineering's signed expectation); a
present but invalid or unsigned extract FAILS - it never skips. How to prepare and run it on Aio-Prog:
docs/integration/GATE_B_AIO_PROG.md.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from platform_core.engineering import reconciliation
from platform_core.engineering.gate_b_extract import GateBExtract, parse_extract

ENV = "ALEEKHAN_PRIVATE_DIR"
EXTRACT = Path("phase04_gate_b") / "reconciliation_extract.json"


def _extract() -> GateBExtract:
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
    data: Any = json.loads(path.read_text(encoding="utf-8"))
    return parse_extract(data)  # ExtractInvalid -> the test fails (an invalid extract is never skipped)


def test_gate_b_bom_dxf_reconciliation_golden() -> None:
    ex = _extract()
    result = reconciliation.reconcile(ex.parts, ex.pieces)
    expected = ex.expected
    assert result.verdict == expected.verdict
    assert (result.part_count, result.piece_count) == (expected.part_count, expected.piece_count)
    assert sorted(d.code for d in result.discrepancies) == sorted(expected.discrepancy_codes)
