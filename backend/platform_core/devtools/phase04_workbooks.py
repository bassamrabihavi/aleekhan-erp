"""Synthetic PHASE_04 workbooks (04.6): a Rahkaran-like item list export and a legacy-BOM-like workbook, for
the integration tests. SYNTHETIC only, labelled «ساختگی»: item codes ``SYN-…`` / ``0…`` (text), material
names «… ساختگی», no real code, material, supplier, customer or file name (DEC-028 / DEC-046). The header
titles are invented test labels - the real export / BOM headers are unknown in the repository
(PHASE_04_DECISION_INPUTS section 7) and are given by the operator's layout file on the work machine.
Written with openpyxl to a caller-given path **outside the repository**.
"""

from __future__ import annotations

import io
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

SYN = "ساختگی"
ITEM_HEADER = ("ردیف ساختگی", "کد کالا ساختگی", "شرح کالا ساختگی", "واحد ساختگی", "گروه ساختگی")
ITEM_LAYOUT: dict[str, Any] = {
    "layout_version": "syn.v1",
    "sheet": "Items",
    "header_row": 2,
    "columns": {
        "code": "کد کالا ساختگی",
        "name": "شرح کالا ساختگی",
        "unit": "واحد ساختگی",
        "kind": "گروه ساختگی",
    },
    "units": {
        "عدد ساختگی": {"code": "SYN_PC", "label_fa": "عدد ساختگی", "unit_group": "COUNT"},
        "متر ساختگی": {"code": "SYN_M", "label_fa": "متر ساختگی", "unit_group": "LENGTH"},
        "فوت مربع ساختگی": {"code": "SYN_FT2", "label_fa": "فوت مربع ساختگی", "unit_group": "AREA"},
    },
    "kinds": {"چرم ساختگی": "LEATHER", "نخ ساختگی": "THREAD"},
}


def item(code: Any, name: str, unit: str = "عدد ساختگی", kind: str = "چرم ساختگی") -> dict[str, Any]:
    return {"کد کالا ساختگی": code, "شرح کالا ساختگی": name, "واحد ساختگی": unit, "گروه ساختگی": kind}


def write_item_list(
    path: Path, rows: Sequence[Mapping[str, Any]], *, title: str = f"فهرست کالا {SYN}"
) -> Path:
    """Sheet ``Items``: a title row, the header on row 2, one row per item (keyed by header title)."""
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Items"
    ws.cell(row=1, column=1, value=title)
    for i, h in enumerate(ITEM_HEADER, start=1):
        ws.cell(row=2, column=i, value=h)
    for r, row in enumerate(rows, start=3):
        ws.cell(row=r, column=1, value=r - 2)
        for i, h in enumerate(ITEM_HEADER, start=1):
            if h in row:
                ws.cell(row=r, column=i, value=row[h])
    wb.save(path)
    return path


def bom_book_bytes(sheets: Mapping[str, Sequence[Sequence[Any]]]) -> bytes:
    """A workbook with the given sheets (rows of cell values, row 1 first); returned as bytes."""
    import openpyxl

    wb = openpyxl.Workbook()
    first = True
    for name, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet()
        assert ws is not None
        ws.title = name
        first = False
        for r, values in enumerate(rows, start=1):
            for c, v in enumerate(values, start=1):
                if v is not None:
                    ws.cell(row=r, column=c, value=v)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def bom_book() -> bytes:
    """Legacy-BOM-like synthetic book: a title / form row, a header with role columns («چرم اصلی»,
    «خرجکار 1», «خرجکار 2», «آستر»), two listGH labels («تعداد برش», «توضیحات») and one unknown header,
    three data rows."""
    return bom_book_bytes(
        {
            "BOM": [
                [f"BOM {SYN} SYN-0001"],
                [],
                [
                    "قطعه ساختگی",
                    "چرم اصلی",
                    "خرجکار 1",
                    "خرجکار 2",
                    "آستر",
                    "تعداد برش",
                    "ستون ناشناخته",
                    "توضیحات",
                ],
                ["رویه", f"چرم {SYN} 1", f"چرم {SYN} 2", None, f"آستر {SYN}", 2, "x", "بدون توضیح"],
                ["زبانه", f"چرم {SYN} 1", None, None, None, 1, None, None],
                [None, None, None, None, None, None, "فقط ستون ناشناخته", None],
            ]
        }
    )
