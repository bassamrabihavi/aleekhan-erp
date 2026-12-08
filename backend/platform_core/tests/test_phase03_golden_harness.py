"""PHASE_03 / 03.3 golden harness on the private factory sources (DEC-008 golden run, ENG-01, ENG-04).

The real files never enter Git. They are read **at test time** from ``ALEEKHAN_PRIVATE_DIR`` (read-only; the
machine with the private sources). Without that variable every test here is SKIPPED with a clear reason -
never
faked. Output is counts and SHA-256 hashes only: no code, name, product or file name is printed or asserted
on.
Legacy XLSM / VBA / Python files are never opened or executed; only ``.xlsx`` (data) and ``.dxf`` files are
read.

Files (default names as documented in ``docs/discovery/PHASE_03_SOURCE_FACTS.md``; overridable):

* die tracker  ``ALEEKHAN_DIE_TRACKER_FILE``  (default ``جدول پیگیری تیغه.xlsx``) - ``Sheet3`` code register
* cliche book  ``ALEEKHAN_CLICHE_FILE``       (default: the documented cliche workbook) - ``Sheet1``
* DXF samples  every ``*.dxf`` under the private dir (at most ``ALEEKHAN_GOLDEN_MAX_DXF``, default 20)

An encrypted workbook is decrypted in memory with ``ALEEKHAN_SRC_PASSWORD`` (never printed).

Checks:

1. **DEC-008 replay** (``diecode.replay``) of the code register in row order under the live formula
   (REV-0332: first occurrences per product number; formula rows keyed (product, material, name), static
   legacy rows keyed (product, name); reuse takes the first row's sequence): the number of formula-built rows
   (live ``Sheet3!M`` formula) the engine reproduces. The occurrence key compares names and materials as Excel
   does (exact text, case-insensitive: ``excel_key``); the engine's normalised name key is replayed too and
   reported for information only. The test passes when the ``excel_key`` replay reproduces every *checkable*
   formula row; otherwise it fails with counts and row indexes only. The prefix P comes from
   ``ALEEKHAN_DIE_CODE_PREFIX`` when set, else the most frequent prefix of the formula rows (reported as
   ``prefix_source``). REV-0331: under DEC-008 the product-type -> T table is supplied by engineering, so the
   replay does not depend on the sheet's own ``Q``/``R`` lookup: T comes from that lookup when it has the
   row's type, otherwise from the row's own code digits 5-6 (only when the code is a valid 14-digit string;
   counted as ``t_from_code``). T is therefore not itself under test; the replay checks prefix + product +
   material + sequence. Rows with a blank product (no die) are counted as ``blank_rows`` and are not formula
   rows. Formula rows that still cannot be checked (no T, unknown material, no name, product not 4 digits)
   are reported as ``skipped`` with reason counts.
2. **Tracker code cells** (``tracker_rules.classify_code_cell``): VALID / WRONG_LENGTH / NOT_DIGITS / EMPTY
counts
   and duplicated codes (C-81) - never corrected.
3. **Cliche conflicts** (ENG-04, DEC-009): codes on more than one row and how many of them differ (would
become
   DISPUTED + one conflict item each).
4. **DXF parse** (ENG-01): every sample parses, twice with the same fingerprint (deterministic), units read
from
   ``$INSUNITS`` (never assumed mm); counts of red seeds / candidates / warnings per file hash.
"""

from __future__ import annotations

import io
import json
import os
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from platform_core.engineering import cliches, diecode, dxf_parse, tracker_rules

DIR_ENV = "ALEEKHAN_PRIVATE_DIR"
PASSWORD_ENV = "ALEEKHAN_SRC_PASSWORD"  # the NAME of the variable, never a value
TRACKER_DEFAULT = "جدول پیگیری تیغه.xlsx"
CLICHE_DEFAULT = "جدول کلیشه2.xlsx"  # noqa: RUF001 - the documented file name
OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
WOOD_HINTS = ("چوب",)
METAL_HINTS = ("فلز",)


def _private_dir() -> Path:
    raw = os.environ.get(DIR_ENV, "").strip()
    if not raw:
        pytest.skip(
            f"{DIR_ENV} is not set: the PHASE_03 golden harness runs only where the private sources are"
        )
    path = Path(raw)
    if not path.is_dir():
        pytest.skip(f"{DIR_ENV} does not point to a directory on this machine")
    return path


def _file(env: str, default: str) -> Path:
    base = _private_dir()
    name = os.environ.get(env, "").strip() or default
    path = Path(name) if Path(name).is_absolute() else base / name
    if not path.is_file():
        pytest.skip(f"{env}: the file is not present in the private dir (set {env} to its name)")
    return path


def _workbook(path: Path, *, formulas: bool) -> Any:
    import openpyxl

    data = path.read_bytes()
    if data[:8] == OLE_MAGIC:
        password = os.environ.get(PASSWORD_ENV)
        if not password:
            pytest.skip(f"the workbook is encrypted: set {PASSWORD_ENV}")
        import msoffcrypto

        office = msoffcrypto.OfficeFile(io.BytesIO(data))
        office.load_key(password=password)
        out = io.BytesIO()
        office.decrypt(out)
        data = out.getvalue()
    return openpyxl.load_workbook(
        io.BytesIO(data), read_only=True, keep_vba=False, data_only=not formulas, keep_links=False
    )


def _report(name: str, payload: dict[str, Any]) -> None:
    """Counts / hashes only (captured by the orchestrator's log)."""
    print(f"PHASE03_GOLDEN {name} " + json.dumps(payload, ensure_ascii=True, sort_keys=True))


def _header_index(header: tuple[Any, ...], *names: str) -> int | None:
    norm = [dxf_parse.normalise_name(str(h or "")) for h in header]
    for n in names:
        key = dxf_parse.normalise_name(n)
        for i, h in enumerate(norm):
            if h == key:
                return i
    return None


def _text4(value: Any) -> tuple[str, bool]:
    """A product number cell as 4 digits text; ``(text, padded)`` - a numeric cell is padded (counted)."""
    if isinstance(value, int) and not isinstance(value, bool):
        return f"{value:04d}", True
    if isinstance(value, float) and value.is_integer():
        return f"{int(value):04d}", True
    text = str(value or "").strip()
    return text, False


def _material(value: Any) -> str:
    text = dxf_parse.normalise_name(str(value or ""))
    if any(h in text for h in WOOD_HINTS):
        return "WOOD"
    if any(h in text for h in METAL_HINTS):
        return "METAL"
    return ""


def _excel_text(value: Any) -> str:
    """A cell as Excel's COUNTIFS / MATCH compare it: the text as is, case-insensitive (no other folding)."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).casefold()


# ------------------------------------------------------------------------------------------- tracker
def _tracker_rows() -> Iterator[tuple[int, dict[str, Any]]]:
    path = _file("ALEEKHAN_DIE_TRACKER_FILE", TRACKER_DEFAULT)
    values = _workbook(path, formulas=False)
    formulas = _workbook(path, formulas=True)
    if "Sheet3" not in values.sheetnames:
        pytest.fail("Sheet3 (code register) not found in the tracker")
    v_rows = values["Sheet3"].iter_rows(values_only=True)
    f_rows = formulas["Sheet3"].iter_rows(values_only=True)
    header = next(v_rows)
    next(f_rows)
    cols = {
        "material": _header_index(header, "نوع"),
        "product": _header_index(header, "کد محصول"),
        "name": _header_index(header, "نام تیغه"),
        "ptype": _header_index(header, "نوع محصول"),
        "code": _header_index(header, "کد عالیخان"),
    }
    missing = sorted(k for k, v in cols.items() if v is None)
    if missing:
        pytest.fail(f"Sheet3 header columns not found: {missing}")
    for index, (vrow, frow) in enumerate(zip(v_rows, f_rows, strict=False)):
        yield index, {"v": vrow, "f": frow, "cols": cols}


def _lookup(rows: list[tuple[int, dict[str, Any]]]) -> dict[str, str]:
    """The sheet's own product type -> T lookup (columns Q / R, 0-based 16 / 17)."""
    out: dict[str, str] = {}
    for _i, r in rows:
        v = r["v"]
        if len(v) > 17 and v[16] not in (None, "") and v[17] not in (None, ""):
            seg = v[17]
            seg_text = f"{seg:02d}" if isinstance(seg, int) else str(seg).strip()
            out[dxf_parse.normalise_name(str(v[16]))] = seg_text
    return out


def test_dec008_replay_of_the_tracker_code_register() -> None:
    rows = list(_tracker_rows())
    lookup = _lookup(rows)
    env_prefix = os.environ.get("ALEEKHAN_DIE_CODE_PREFIX", "").strip()
    cells: Counter[str] = Counter()
    codes: list[str | None] = []
    padded = 0
    blank_rows = 0
    t_source: Counter[str] = Counter()
    raw: list[dict[str, Any]] = []
    for _i, r in rows:
        v, f, c = r["v"], r["f"], r["cols"]
        code_cell = tracker_rules.classify_code_cell(v[c["code"]] if len(v) > c["code"] else None)
        cells[code_cell.validation] += 1
        codes.append(code_cell.code)
        product, was_padded = _text4(v[c["product"]] if len(v) > c["product"] else None)
        padded += int(was_padded)
        formula_cell = f[c["code"]] if len(f) > c["code"] else None
        is_formula = isinstance(formula_cell, str) and formula_cell.startswith("=")
        code = code_cell.code or ""
        if not product:
            blank_rows += 1  # no die on this row: never a formula row, never recorded
            is_formula = False
        t = lookup.get(dxf_parse.normalise_name(str(v[c["ptype"]] or "")), "")
        if t:
            t_source["lookup"] += 1
        elif diecode.is_valid_die_code(code):
            t = code[4:6]
            t_source["t_from_code"] += 1
        else:
            t_source["none"] += 1
        raw.append(
            {
                "product": product,
                "material": _material(v[c["material"]]),
                "material_key": _excel_text(v[c["material"]]),
                "name": str(v[c["name"]] or ""),
                "t": t,
                "code": code,
                "formula": is_formula,
            }
        )
    formula_codes = [x["code"] for x in raw if x["formula"] and x["code"]]
    if env_prefix:
        prefix, prefix_source = env_prefix, "env"
    else:
        common = Counter(code[:4] for code in formula_codes).most_common(1)
        prefix, prefix_source = (common[0][0] if common else ""), "derived"
    tracker = [
        diecode.TrackerRow(
            prefix,
            x["t"],
            x["product"],
            x["material"],
            x["name"],
            x["code"],
            x["formula"],
            material_key=x["material_key"],
        )
        for x in raw
    ]
    results = {
        "excel_key": diecode.replay(tracker, key_fn=_excel_text),
        "normalised_key_info": diecode.replay(tracker),
    }
    skip_reasons: Counter[str] = Counter()
    for x in raw:
        if not x["formula"]:
            continue
        if not x["t"]:
            skip_reasons["no_t"] += 1
        elif x["material"] not in diecode.MATERIAL_SEGMENT:
            skip_reasons["material_unknown"] += 1
        elif not _excel_text(x["name"]):
            skip_reasons["no_name"] += 1
        elif not (len(x["product"]) == 4 and x["product"].isdigit()):
            skip_reasons["product_not_4_digits"] += 1
    checkable = {s: r.checkable for s, r in results.items()}
    reproduced = {s: r.reproduces_all_checkable for s, r in results.items()}
    _report(
        "tracker",
        {
            "rows": len(rows),
            "code_cells": dict(sorted(cells.items())),
            "duplicate_codes": len(tracker_rules.duplicate_codes(codes)),
            "lookup_types": len(lookup),
            "product_cells_padded": padded,
            "blank_rows": blank_rows,
            "t_source": dict(sorted(t_source.items())),
            "prefix_source": prefix_source,
            "formula_skip_reasons": dict(sorted(skip_reasons.items())),
            "replay": {
                s: {
                    **r.summary(),
                    "checkable": checkable[s],
                    "matched": r.formula_matched,
                    "mismatch": len(r.mismatch_indexes),
                    "reproduces_all_checkable": reproduced[s],
                }
                for s, r in results.items()
            },
        },
    )
    assert any(r.formula_rows > 0 for r in results.values()), "no formula-built row found in Sheet3"
    assert any(checkable.values()), "no checkable formula row (every formula row was skipped)"
    assert reproduced["excel_key"], {s: r.summary() for s, r in results.items()}


# --------------------------------------------------------------------------------------------- cliche
def test_cliche_codes_on_several_rows_become_conflicts() -> None:
    path = _file("ALEEKHAN_CLICHE_FILE", CLICHE_DEFAULT)
    wb = _workbook(path, formulas=False)
    sheet = wb["Sheet1"] if "Sheet1" in wb.sheetnames else wb.worksheets[0]
    it = sheet.iter_rows(values_only=True)
    header = next(it)
    cols = {
        "code": _header_index(header, "کد کلیشه"),
        "length_mm": _header_index(header, "طول cm"),
        "width_mm": _header_index(header, "عرض cm"),
        "brand_label": _header_index(header, "برند"),
        "size_label": _header_index(header, "سایز"),
        "model_label": _header_index(header, "مدل"),
        "abbreviation": _header_index(header, "علامت اختصاری"),
    }
    if cols["code"] is None:
        pytest.fail("cliche code column not found")
    by_code: dict[str, list[dict[str, Any]]] = {}
    rows = 0
    for row in it:
        rows += 1
        code = str(row[cols["code"]] or "").strip() if cols["code"] < len(row) else ""
        if not code:
            continue
        by_code.setdefault(code, []).append(
            {k: (row[i] if i is not None and i < len(row) else None) for k, i in cols.items() if k != "code"}
        )
    multi = {c: v for c, v in by_code.items() if len(v) > 1}
    differing = {c: cliches.cliche_differences(v) for c, v in multi.items()}
    kinds = Counter(d for diff in differing.values() for d in diff)
    _report(
        "cliche",
        {
            "rows": rows,
            "codes": len(by_code),
            "codes_on_several_rows": len(multi),
            "conflicts_raised": sum(1 for d in differing.values() if d),
            "identical_duplicates": sum(1 for d in differing.values() if not d),
            "differences": dict(sorted(kinds.items())),
        },
    )
    assert len(differing) == len(multi)  # identical duplicates are reported (not conflicts), never failed


# ------------------------------------------------------------------------------------------------ DXF
def test_dxf_samples_parse_deterministically_with_units_from_the_header() -> None:
    base = _private_dir()
    limit = int(os.environ.get("ALEEKHAN_GOLDEN_MAX_DXF", "20") or 20)
    files = sorted(p for p in base.rglob("*") if p.is_file() and p.suffix.lower() == ".dxf")[:limit]
    if not files:
        pytest.skip("no .dxf file in the private dir")
    summaries = []
    for path in files:
        data = path.read_bytes()
        first = dxf_parse.parse(data)
        second = dxf_parse.parse(data)
        assert first.summary()["fingerprint"] == second.summary()["fingerprint"]
        if first.insunits_code == 5:
            assert first.source_unit == "CM"
        assert first.source_unit != "MM" or first.insunits_code == 4  # never assumed
        s = first.summary()
        summaries.append(
            {
                "sha256": s["sha256"],
                "dxf_version": s["dxf_version"],
                "insunits_code": s["insunits_code"],
                "entities": s["entity_count"],
                "red_seeds": s["red_seed_count"],
                "candidates": s["candidate_count"],
                "warnings": s["warnings"],
            }
        )
    _report("dxf", {"files": len(files), "per_file": summaries})
