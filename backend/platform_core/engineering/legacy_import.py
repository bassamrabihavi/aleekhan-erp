"""Shared server-side reader helpers of the PHASE_03 legacy workbooks (03.6; DEC-007 C, DEC-008 B, DEC-009 A).

Both engineering workbooks (the die tracker and the cliche book) are read the same way as the Planning
workbook (``product_identity.planning_import``, 02.6), whose file guards are reused unchanged:

* the file lives **outside the repository**, its SHA-256 must equal the operator's ``--expected-sha256`` (the
  registered intake hash, DEC-037; never stored in the repo), the bytes are hashed while streaming and read
  once;
* an encrypted workbook is decrypted **in memory** only with ``ALEEKHAN_SRC_PASSWORD`` (never printed /
  logged);
* openpyxl opens it ``read_only`` + ``keep_vba=False`` (macros are neither loaded nor run). The values are the
  cached cell values (``data_only``); the formula view (``data_only=False``) is opened only where a formula
  flag is needed (tracker ``Sheet3!M``) and only the *presence* of a formula is kept - never its text (the
  literal die-code prefix P lives in it, DEC-008: server data only).

Nothing here writes a business table; the owning importers (``tracker_import``, ``cliche_import``) do, inside
the integration framework's apply transaction.
"""

from __future__ import annotations

import io
import uuid
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from platform_core.engine.context import Actor, RequestContext
from platform_core.product_identity import planning_import as pi

from .dxf_parse import normalise_name

PASSWORD_ENV: Final = pi.PASSWORD_ENV
MAX_LEGACY_WORKBOOK_BYTES: Final = 64 * 1024 * 1024  # TECHNICAL DEFAULT (the real books are a few MB)

refuse = pi.refuse
read_source_file = pi.read_source_file
password_from_env = pi.password_from_env
cell_value = pi.cell_value
SourceFile = pi.SourceFile


def system_ctx() -> RequestContext:
    return RequestContext(Actor.system(), request_id=uuid.uuid4())


def _decrypted(data: bytes, password: str | None) -> bytes:
    if data[:8] == pi.OLE_MAGIC:
        if not password:
            raise refuse("WORKBOOK_ENCRYPTED", detail=f"encrypted workbook: set {PASSWORD_ENV}")
        import msoffcrypto

        try:
            office = msoffcrypto.OfficeFile(io.BytesIO(data))
            office.load_key(password=password)
            out = io.BytesIO()
            office.decrypt(out)
        except Exception:  # never echo the library message
            raise refuse("WORKBOOK_DECRYPT_FAILED") from None
        return out.getvalue()
    if data[:2] != pi.ZIP_MAGIC:
        raise refuse("WORKBOOK_UNREADABLE")
    return data


@dataclass
class Workbooks:
    """The cached-value workbook and (optionally) the formula view of the same bytes."""

    values: Any
    formulas: Any | None

    def close(self) -> None:
        self.values.close()
        if self.formulas is not None:
            self.formulas.close()


def open_workbooks(data: bytes, *, password: str | None, with_formulas: bool) -> Workbooks:
    import openpyxl

    buf = _decrypted(data, password)

    def load(data_only: bool) -> Any:
        try:
            return openpyxl.load_workbook(
                io.BytesIO(buf), read_only=True, keep_vba=False, data_only=data_only, keep_links=False
            )
        except Exception:
            raise refuse("WORKBOOK_UNREADABLE") from None

    return Workbooks(load(True), load(False) if with_formulas else None)


def is_formula(value: Any) -> bool:
    """A formula cell of the ``data_only=False`` view (plain or array formula); the text is never kept."""
    if isinstance(value, str):
        return value.startswith("=")
    return type(value).__name__ in ("ArrayFormula", "DataTableFormula")


def sheet(wb: Any, name: str) -> Any:
    if name in wb.sheetnames:
        return wb[name]
    raise refuse("SHEET_MISSING", "sheet", f"sheet {name!r} not found")


def _header_key(value: Any) -> str:
    return "".join(normalise_name(str(value)).split()) if value is not None else ""


def header_columns(header: Sequence[Any], wanted: Mapping[str, str], *, sheet_name: str) -> dict[str, int]:
    """0-based column index of every wanted header (matched with :func:`normalise_name`, spaces ignored: the
    cliche book writes «عرضcm» next to «طول cm»); a missing one is refused (``HEADER_MISSING``) - the layout
    is never guessed."""
    norm = [_header_key(h) for h in header]
    out: dict[str, int] = {}
    missing: list[str] = []
    for key, title in wanted.items():
        want = _header_key(title)
        idx = next((i for i, h in enumerate(norm) if h == want), None)
        if idx is None:
            missing.append(key)
        else:
            out[key] = idx
    if missing:
        raise refuse(
            "HEADER_MISSING", "sheet", f"{sheet_name}: header column(s) not found: {sorted(missing)}"
        )
    return out


def column_letter(index0: int) -> str:
    from openpyxl.utils import get_column_letter

    return str(get_column_letter(index0 + 1))


def rows_of(ws: Any, *, first_row: int) -> Iterator[tuple[int, tuple[Any, ...]]]:
    for r, values in enumerate(ws.iter_rows(min_row=first_row, values_only=True), start=first_row):
        yield r, tuple(values)


def staged_cells(values: Sequence[Any], cols: Mapping[str, int]) -> dict[str, dict[str, Any]]:
    """``{column letter: cell_value}`` of the wanted columns that are not empty (staging payload)."""
    out: dict[str, dict[str, Any]] = {}
    for idx in sorted(set(cols.values())):
        if idx < len(values):
            v = cell_value(values[idx])
            if v is not None:
                out[column_letter(idx)] = v
    return out


def raw_python(cell: Mapping[str, Any] | None) -> Any:
    """The staged ``{"t", "v"}`` cell back as the value openpyxl gave (int / float / str / bool / ISO date
    text); ``None`` for an empty cell."""
    if not cell:
        return None
    return cell.get("v")


def raw_text(cell: Mapping[str, Any] | None) -> str:
    """Text of a staged cell exactly as read (numbers as Python prints them, a whole float as its integer)."""
    v = raw_python(cell)
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)
