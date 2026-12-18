# Gate (b) — BOM / DXF reconciliation golden on the work machine (Aio-Prog)

PHASE_04 Gate item (b) "نمونه BOM/DXF تطبیق" (DEC-077 (a) APPROVED: BOM PART nodes ↔ closed pieces of the
CURRENT_APPROVED pattern DXF by count + label, exactly one APPROVED die per cut part). The test
`backend/platform_core/tests/test_phase04_gate_b_golden.py` is **SKIPPED with its reason** on every machine
without `ALEEKHAN_PRIVATE_DIR` (cloud VM, CI) and is never faked (DEC-028).

## 1. Prepare the extract (on Aio-Prog only, never in the repository)
Path: `$ALEEKHAN_PRIVATE_DIR/phase04_gate_b/reconciliation_extract.json` (UTF-8). Engineering prepares it from the
PRD279 pattern DXF and BOM-0279 (verify both SHA-256 against `control/SOURCE_INTAKE.csv` first, DEC-037). Labels,
counts and die counts only - no drawing, no workbook dump, no customer or person:

```json
{
  "schema": "aleekhan.gate_b.extract.v1",
  "sample": "PRD279",
  "sources": {"dxf_sha256": "<64 hex>", "bom_sha256": "<64 hex>"},
  "bom_parts": [{"ref": "P1", "label": "<part label>", "cut_qty_per_unit": 2, "approved_die_count": 1}],
  "dxf_pieces": [{"ref": "G1", "label": "<piece label>"}],
  "expected": {"verdict": "MATCH", "part_count": 1, "piece_count": 1, "discrepancy_codes": [],
               "signed_by": "<engineering signer's username>", "signed_on": "2026-12-20"}
}
```

- `bom_parts`: the PART nodes of BOM-0279 (label as engineering writes it; `cut_qty_per_unit` null when not cut;
  `approved_die_count` = APPROVED die revisions linked to that part).
- `dxf_pieces`: the closed pieces of the pattern DXF (the platform's DXF extraction run on page 8 lists them).
- `expected`: written and signed by engineering (not by code). `verdict` MATCH only with no discrepancy; codes from
  `PIECE_COUNT_MISMATCH`, `PART_NOT_IN_DXF`, `DXF_PIECE_NOT_IN_BOM`, `CUT_PART_WITHOUT_APPROVED_DIE`,
  `DUPLICATE_LABEL`, `PIECE_WITHOUT_LABEL`.

`engineering/gate_b_extract.parse_extract` checks the file strictly (exact keys, hashes, counts consistent, signer
and ISO date). A present but invalid extract makes the test **FAIL** with the JSON path of the problem - it does
not skip.

## 2. Run
```bash
cd backend
export ALEEKHAN_PRIVATE_DIR=<private dir>   # read-only, outside the repo
python -m pytest platform_core/tests/test_phase04_gate_b_golden.py -rs -q
```
PASS = the comparator's verdict, counts and discrepancy codes equal engineering's signed expectation. Save the
redacted log under `reports/phase-04/step-8/logs/` (no labels needed in the log; pytest prints only the outcome).
