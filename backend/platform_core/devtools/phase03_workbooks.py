"""Synthetic PHASE_03 legacy workbooks (03.6): the die tracker and the cliche book, for the import tests,
the E2E seed and the ops drill.

SYNTHETIC only, labelled «ساختگی»: die-code prefix ``9999``, product numbers ``0xxx`` / ``9xxx``, cliche
codes ``SYN…``; no real code, die name, brand, supplier or file name (DEC-008: P and T never in Git;
DEC-028 / DEC-046, R-38). Written with openpyxl to a caller-given path **outside the repository**.

A formula-built register code is written as a real formula cell whose cached value is the code (openpyxl
writes no cached values, so the sheet XML is patched): the reader sees the formula in the formula view and
the code in the value view - exactly like the live ``Sheet3!M`` cells.
"""

from __future__ import annotations

import hashlib
import io
import re
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SYN = "ساختگی"
REGISTER_HEADER = (
    "تاریخ",
    "نوع",
    "کد محصول",
    "نام فایل",
    "نام تیغه",
    "نوع محصول",
    "Code1",
    "Code2",
    "Code3",
    "Code4",
    "وضعیت تیغه",
    "",
    "کد عالیخان",
    "",
    "",
    "شرح عالیخان",
)
CODE_COL = "M"  # 13th column, as in the live register
SUPPLY_HEADER = (
    "ردیف",
    "کد",
    "نوع محصول",
    "تعداد",
    "نوع تیغه",
    "تامین کننده",
    "نام فایل",
    "تاریخ ارسال فایل",
    "تاریخ دریافت تیغه",
    "چک کننده",
    "وضعیت",
    "توضیحات",
)
CLICHE_HEADER = (
    "ردیف",
    "برند",
    "علامت اختصاری",
    "طول cm",
    "عرض cm",
    "تصویر",
    "سایز",
    "کد کلیشه",
    "مدل",
    "تعداد",
)


@dataclass(frozen=True)
class RegisterRow:
    product: Any  # "0001" text or a number (zero-padded by the reader)
    name: str
    material: str = "چوب"  # «چوب» wood / «فلز» metal
    ptype: str = "کفش"
    code: Any = None  # the cell value (text); None = empty
    formula: bool = False  # the cell holds the live formula (cached value = ``code``)
    desc: str = ""
    file: str = ""
    date: Any = 14030101


def _cached_cell(ref: str, value: str) -> Callable[[re.Match[str]], str]:
    def put(m: re.Match[str]) -> str:
        return f'<c r="{ref}" t="str"><f>{m.group(1)}</f><v>{value}</v></c>'

    return put


def _patch_cached_values(data: bytes, sheet_xml: str, cached: Mapping[str, str]) -> bytes:
    src = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            body = src.read(item.filename)
            if item.filename == sheet_xml:
                text = body.decode("utf-8")
                for ref, value in cached.items():
                    pattern = re.compile(rf'<c r="{ref}"><f>(.*?)</f><v\s*/>(?:</v>)?</c>')
                    text, n = pattern.subn(_cached_cell(ref, value), text)
                    assert n == 1, f"formula cell {ref} not found"
                body = text.encode("utf-8")
            dst.writestr(item, body)
    return out.getvalue()


def write_tracker(
    path: Path,
    register: Sequence[RegisterRow],
    *,
    supply: Sequence[Mapping[str, Any]] = (),
    rahkaran: Sequence[tuple[str, str]] = (),
) -> Path:
    """Sheet1 (supply log, header row 2), Sheet3 (code register, header row 1), Rahkaran export paste."""
    import openpyxl

    wb = openpyxl.Workbook()
    s1 = wb.active
    assert s1 is not None
    s1.title = "Sheet1"
    s1["A1"] = f"پیگیری تیغه {SYN}"
    for i, h in enumerate(SUPPLY_HEADER, start=1):
        s1.cell(row=2, column=i, value=h)
    for r, row in enumerate(supply, start=3):
        for i, h in enumerate(SUPPLY_HEADER, start=1):
            if h in row:
                s1.cell(row=r, column=i, value=row[h])
    s3 = wb.create_sheet("Sheet3")  # sheet2.xml
    for i, h in enumerate(REGISTER_HEADER, start=1):
        if h:
            s3.cell(row=1, column=i, value=h)
    cached: dict[str, str] = {}
    for r, reg in enumerate(register, start=2):
        s3.cell(row=r, column=1, value=reg.date)
        s3.cell(row=r, column=2, value=reg.material)
        s3.cell(row=r, column=3, value=reg.product)
        s3.cell(row=r, column=4, value=reg.file or f"فایل {SYN} {r}")
        s3.cell(row=r, column=5, value=reg.name)
        s3.cell(row=r, column=6, value=reg.ptype)
        if reg.desc:
            s3.cell(row=r, column=16, value=reg.desc)
        if reg.formula:
            s3[f"{CODE_COL}{r}"] = f'="{reg.code or ""}"'
            cached[f"{CODE_COL}{r}"] = str(reg.code or "")
        elif reg.code is not None:
            s3[f"{CODE_COL}{r}"] = reg.code
    ex = wb.create_sheet("خروجی تیغه راهکاران")
    ex["A1"] = "عنوان"
    ex["B1"] = "کد"
    for r, (title, code) in enumerate(rahkaran, start=2):
        ex.cell(row=r, column=1, value=title)
        ex.cell(row=r, column=2, value=code)
    buf = io.BytesIO()
    wb.save(buf)
    data = (
        _patch_cached_values(buf.getvalue(), "xl/worksheets/sheet2.xml", cached) if cached else buf.getvalue()
    )
    path.write_bytes(data)
    return path


def write_cliche_book(path: Path, rows: Sequence[Mapping[str, Any]]) -> Path:
    """One sheet, header row 1 (PHASE_03_SOURCE_FACTS B.1); ``rows`` keyed by the header titles."""
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Sheet1"
    for i, h in enumerate(CLICHE_HEADER, start=1):
        ws.cell(row=1, column=i, value=h)
    for r, row in enumerate(rows, start=2):
        for i, h in enumerate(CLICHE_HEADER, start=1):
            if h in row:
                ws.cell(row=r, column=i, value=row[h])
    wb.save(path)
    return path


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
