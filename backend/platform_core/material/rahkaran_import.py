"""Read-only import of the Rahkaran item list into the minimal material master (PHASE_04 / 04.6).

Decision applied: DEC-076 (a) APPROVED (employer 2026-12-17): the system operator imports the Rahkaran
item list read-only; the material steward verifies items and approves aliases / unit conversions. Hard
guardrail ADR-001: Rahkaran is never written (source ``rahkaran_item_list_xlsx`` is READ_ONLY by DB
CHECK); the file is an Excel export read with the PHASE_02 / 03 file guards (outside the repository,
SHA-256 checked while streaming, ``keep_vba=False``, cached values only, password only from
``ALEEKHAN_SRC_PASSWORD``).

Pipeline (integration framework, same as the PHASE_03 legacy books): receive (one batch per file hash) ->
stage -> validate (row codes ``CODE_MISSING`` / ``NAME_MISSING`` / ``UNIT_MISSING``) -> ``--dry-run`` (the
applier runs in a rolled-back transaction) | apply (``apply_batch_with_retry``: transient SQLSTATEs
retried with backoff; any failure rolls everything back = compensation, the batch stays VALIDATED and is
applied again by the next run; the failure is recorded as ``batch_apply_failed`` and shown by
``job_status``). Freshness of the source advances only in the apply transaction (apply policy registered,
REV-0265).

**The layout is never guessed.** The header texts of the real export are not known in the repository
(PHASE_04_DECISION_INPUTS section 7 C is answered on the work machine only), so the operator passes a
layout file (JSON, kept outside the repository) naming the sheet, the header row, the header titles of the
code / name / unit (and optionally kind) columns, the declared unit of every source unit label (code,
Persian label, unit group) and optionally the material kind of every source kind label.
:func:`parse_layout` refuses anything else.

Applied (the material module writes only its own tables; anything not decided becomes a conflict item):

* every complete row whose code cell is **text** -> one IMPORTED_UNVERIFIED item (``rahkaran_item``
  namespace, provenance IMP: batch, staging row, sheet, cell, raw cells, transform version; ``as_of`` =
  the file time). A numeric code cell may have lost leading zeros -> ``item_code_numeric`` (never
  imported, never padded: C-127, a code is never a number). Code > 32 / name > 200 characters ->
  ``value_too_long`` (never cut).
* a unit label that the layout does not declare -> ``item_unit_unknown`` (one item per distinct label with
  the row count); the item is not imported (a material always has its base unit). A declared unit whose
  code already exists with another unit group -> ``unit_declaration_mismatch`` (the group never changes,
  0040).
* same code + another name (in the file or against the live master) -> the new variant is created
  DISPUTED, the live item moves to DISPUTED (``material.item.status_changed``), never merged (C-127) -
  conflict ``item_code_name_mismatch``. Same code + same name + another unit ->
  ``item_code_unit_mismatch`` (the live base unit is never changed). Same code + same name + same unit ->
  unchanged (idempotent re-import). A code that is only DISPUTED in the master is never silently made live
  by a later file.
* a kind label that the layout does not map, or no kind column -> ``OTHER`` (counted:
  ``kind_unclassified``).
* live items missing from the file are only counted (``live_items_absent_from_file``): retiring them is
  the re-import policy of DEC-016 (OPEN) - never automatic.

Conflict keys and details are value-free (cell references, row ids, counts, SHA-256 prefixes; the declared
unit code and the unit label, which are not sensitive). No stock, price, supplier or person column is ever
read.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from django.db import connection

from platform_core.engine.dbrules import db_rules
from platform_core.engine.uow import UnitOfWork
from platform_core.engineering import legacy_import as li
from platform_core.engineering.phase04_common import edge4, record4
from platform_core.engineering.phase04_machines import MATERIAL_ITEM
from platform_core.engineering.tracker_import import ImportReport, run_pipeline
from platform_core.integration import imports as im
from platform_core.integration.conflicts import raise_conflict
from platform_core.integration.models import ImportBatch, RowStatus, StagingRow
from platform_core.product_identity.planning_import import outside_repository
from platform_core.schema_common import ProvenanceKind

from .aliases import fold
from .models import (
    RAHKARAN_ITEM_NAMESPACE,
    UOM_CODE_PATTERN,
    MaterialItem,
    MaterialKind,
    MaterialStatus,
    MaterialUom,
    UnitGroup,
)

SOURCE_CODE: Final = "rahkaran_item_list_xlsx"
TRANSFORM_VERSION: Final = "rahkaran_item_list.v1"
PART: Final = "item"
MAX_CODE: Final = 32
MAX_NAME: Final = 200
MAX_REFS: Final = 50  # cell references per conflict item (details stay far below 8 KiB)
MAX_LAYOUT_BYTES: Final = 256 * 1024
REQUIRED_COLUMNS: Final = ("code", "name", "unit")
LIVE: Final = (MaterialStatus.IMPORTED_UNVERIFIED, MaterialStatus.ACTIVE)
ROW_CODE_MISSING: Final = "CODE_MISSING"
ROW_NAME_MISSING: Final = "NAME_MISSING"
ROW_UNIT_MISSING: Final = "UNIT_MISSING"
_LOCK_KEY: Final = "material.rahkaran_item_import"


# ------------------------------------------------------------------------------------------------- layout
@dataclass(frozen=True)
class DeclaredUnit:
    code: str
    label_fa: str
    unit_group: str


@dataclass(frozen=True)
class Layout:
    """Operator-confirmed layout of the export (never a default: the real headers are not in the repo)."""

    columns: Mapping[str, str]
    units: Mapping[str, DeclaredUnit]  # folded source unit label -> declared unit
    kinds: Mapping[str, str] = field(default_factory=dict)  # folded source kind label -> MaterialKind
    sheet: str | None = None
    header_row: int = 1
    layout_version: str = "operator.v1"


def _bad(field_name: str, detail: str) -> Exception:
    return li.refuse("LAYOUT_INVALID", field_name, detail)


def parse_layout(data: Mapping[str, Any]) -> Layout:
    """Strict check of the operator's layout JSON; refuses (``LAYOUT_INVALID``) an unknown key or value."""
    if not isinstance(data, Mapping):
        raise _bad("layout", "a JSON object")
    unknown = set(data) - {"layout_version", "sheet", "header_row", "columns", "units", "kinds"}
    if unknown:
        raise _bad(sorted(unknown)[0], "unknown layout key")
    cols = data.get("columns")
    if not isinstance(cols, Mapping) or any(
        not isinstance(cols.get(k), str) or not cols[k].strip() for k in REQUIRED_COLUMNS
    ):
        raise _bad("columns", "header titles of code, name and unit are required")
    if set(cols) - {*REQUIRED_COLUMNS, "kind"} or ("kind" in cols and not str(cols["kind"]).strip()):
        raise _bad("columns", "only code, name, unit and kind")
    header_row = data.get("header_row", 1)
    if not isinstance(header_row, int) or isinstance(header_row, bool) or not 1 <= header_row <= 1000:
        raise _bad("header_row", "an integer 1..1000")
    sheet = data.get("sheet")
    if sheet is not None and (not isinstance(sheet, str) or not sheet.strip() or len(sheet) > 100):
        raise _bad("sheet", "a sheet name or null (= the first sheet)")
    raw_units = data.get("units")
    if not isinstance(raw_units, Mapping) or not raw_units:
        raise _bad("units", "declare every source unit label: {label: {code, label_fa, unit_group}}")
    units: dict[str, DeclaredUnit] = {}
    for label, spec in raw_units.items():
        if not isinstance(label, str) or not fold(label) or not isinstance(spec, Mapping):
            raise _bad("units", "a non-empty label with an object")
        code, label_fa, group = spec.get("code"), spec.get("label_fa"), spec.get("unit_group")
        if not isinstance(code, str) or not re.fullmatch(UOM_CODE_PATTERN, code):
            raise _bad("units.code", f"pattern {UOM_CODE_PATTERN}")
        if not isinstance(label_fa, str) or not label_fa.strip() or len(label_fa) > 60:
            raise _bad("units.label_fa", "1..60 characters")
        if group not in UnitGroup.values:
            raise _bad("units.unit_group", f"one of {UnitGroup.values}")
        key = fold(label)
        if key in units and units[key].code != code:
            raise _bad("units", "two declarations of the same folded label")
        units[key] = DeclaredUnit(code, label_fa.strip(), str(group))
    by_code: dict[str, str] = {}
    for u in units.values():
        if by_code.setdefault(u.code, u.unit_group) != u.unit_group or any(
            v.code == u.code and v.label_fa != u.label_fa for v in units.values()
        ):
            raise _bad("units", f"unit {u.code} declared twice differently")
    raw_kinds = data.get("kinds", {})
    if not isinstance(raw_kinds, Mapping):
        raise _bad("kinds", "an object {label: kind}")
    kinds: dict[str, str] = {}
    for label, kind in raw_kinds.items():
        if not isinstance(label, str) or not fold(label) or kind not in MaterialKind.values:
            raise _bad("kinds", f"labels mapped to one of {MaterialKind.values}")
        kinds[fold(label)] = str(kind)
    version = data.get("layout_version", "operator.v1")
    if not isinstance(version, str) or not version.strip() or len(version) > 32:
        raise _bad("layout_version", "1..32 characters")
    return Layout(
        columns={k: str(v) for k, v in cols.items()},
        units=units,
        kinds=kinds,
        sheet=sheet,
        header_row=header_row,
        layout_version=version.strip(),
    )


def load_layout(path: Path) -> Layout:
    """The layout file (outside the repository, like the export itself)."""
    resolved = outside_repository(path)
    try:
        raw = resolved.read_bytes()
    except OSError:
        raise li.refuse("LAYOUT_UNREADABLE", "layout") from None
    if len(raw) > MAX_LAYOUT_BYTES:
        raise _bad("layout", "file too large")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise _bad("layout", "UTF-8 JSON") from None
    return parse_layout(data)


# ------------------------------------------------------------------------------------------------ extract
def extract(books: li.Workbooks, layout: Layout) -> tuple[list[im.StagingInput], Counter[str]]:
    wb = books.values
    ws = li.sheet(wb, layout.sheet) if layout.sheet else wb.worksheets[0]
    header = next(ws.iter_rows(min_row=layout.header_row, max_row=layout.header_row, values_only=True), ())
    cols = li.header_columns(header, layout.columns, sheet_name=str(ws.title))
    letters = {role: li.column_letter(i) for role, i in cols.items()}
    rows: list[im.StagingInput] = []
    counts: Counter[str] = Counter()
    for r, values in li.rows_of(ws, first_row=layout.header_row + 1):
        cells: dict[str, dict[str, Any]] = {}
        for role, idx in cols.items():
            if idx < len(values):
                v = li.cell_value(values[idx])
                if v is not None:
                    cells[role] = v
        if not cells:
            continue
        rows.append(
            im.StagingInput(
                row_number=r,
                sheet_name=str(ws.title),
                payload={"part": PART, "cells": cells, "cols": letters},
            )
        )
        counts["item_rows"] += 1
    return rows, counts


def _cells(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    cells = payload.get("cells", {})
    return cells if isinstance(cells, Mapping) else {}


def row_errors(payload: Mapping[str, Any]) -> list[str]:
    """Row validator (structural, value-free codes)."""
    cells = _cells(payload)
    out = []
    for role, code in (("code", ROW_CODE_MISSING), ("name", ROW_NAME_MISSING), ("unit", ROW_UNIT_MISSING)):
        cell = cells.get(role)
        if not li.raw_text(cell if isinstance(cell, Mapping) else None).strip():
            out.append(code)
    return out


# -------------------------------------------------------------------------------------------------- apply
def _hash_key(prefix: str, value: str) -> str:
    return f"{prefix}:{hashlib.sha256(value.encode('utf-8')).hexdigest()[:24]}"


def _ref(row: StagingRow, role: str) -> str:
    cols = row.payload.get("cols", {})
    letter = cols.get(role, "") if isinstance(cols, dict) else ""
    return f"{letter}{row.row_number}"


@dataclass
class _Line:
    row: StagingRow
    code: str
    name: str
    unit: DeclaredUnit
    kind: str

    @property
    def variant(self) -> tuple[str, str]:
        return fold(self.name), self.unit.code


@dataclass
class _State:
    uow: UnitOfWork
    batch: ImportBatch
    layout: Layout
    counts: Counter[str] = field(default_factory=Counter)
    conflicts: int = 0

    def conflict(self, kind: str, key: str, details: Mapping[str, Any]) -> None:
        result = raise_conflict(
            self.uow.ctx, source_code=SOURCE_CODE, kind=kind, key=key, details=details, batch_id=self.batch.id
        )
        self.conflicts += 1
        self.counts[f"conflict.{kind}"] += 1
        if not result.created:
            self.counts["conflicts_already_open"] += 1


def _refs(rows: Sequence[StagingRow], role: str) -> dict[str, Any]:
    return {
        "row_count": len(rows),
        "cells": [f"{r.sheet_name}!{_ref(r, role)}" for r in rows[:MAX_REFS]],
        "staging_row_ids": [r.pk for r in rows[:MAX_REFS]],
        "truncated": len(rows) > MAX_REFS,
    }


def _signature(row: StagingRow) -> str:
    return json.dumps(_cells(row.payload), sort_keys=True, ensure_ascii=False, separators=(",", ":"))[:4000]


def _parse_rows(state: _State, rows: Sequence[StagingRow]) -> list[_Line]:
    lines: list[_Line] = []
    unknown_units: dict[str, list[StagingRow]] = defaultdict(list)
    unknown_labels: dict[str, str] = {}
    for row in rows:
        cells = _cells(row.payload)
        details = {"sheet": row.sheet_name, "row": row.row_number, "staging_row_id": row.pk}
        code_cell = cells.get("code")
        raw = li.raw_python(code_cell if isinstance(code_cell, Mapping) else None)
        if not isinstance(raw, str):  # C-127: a code is text; a numeric cell may have lost its leading zeros
            state.conflict(
                "item_code_numeric", f"{row.sheet_name}!{_ref(row, 'code')}", {**details, "reason": "C-127"}
            )
            continue
        code = raw.strip()
        name = li.raw_text(cells.get("name")).strip()
        too_long = [r for r, v, n in (("code", code, MAX_CODE), ("name", name, MAX_NAME)) if len(v) > n]
        if too_long:
            ref = _ref(row, too_long[0])
            limit = MAX_CODE if too_long[0] == "code" else MAX_NAME
            state.conflict(
                "value_too_long", f"{row.sheet_name}!{ref}", {**details, "cell": ref, "limit": limit}
            )
            continue
        unit_label = li.raw_text(cells.get("unit")).strip()
        unit = state.layout.units.get(fold(unit_label))
        if unit is None:
            unknown_units[fold(unit_label)].append(row)
            unknown_labels.setdefault(fold(unit_label), unit_label)
            continue
        kind = MaterialKind.OTHER.value
        if "kind" in state.layout.columns:
            mapped = state.layout.kinds.get(fold(li.raw_text(cells.get("kind"))))
            if mapped is None:
                state.counts["kind_unclassified"] += 1
            else:
                kind = mapped
        else:
            state.counts["kind_unclassified"] += 1
        lines.append(_Line(row, code, name, unit, kind))
    for folded, urows in sorted(unknown_units.items()):
        state.conflict(
            "item_unit_unknown",
            _hash_key("unit", folded),
            {"unit_label": unknown_labels[folded][:60], **_refs(urows, "unit")},
        )
        state.counts["rows_unit_unknown"] += len(urows)
    return lines


def _units(state: _State, lines: Sequence[_Line]) -> list[_Line]:
    """Create the declared units that are used and do not exist yet (SYS rows of the material module); a
    declared code that exists with another group refuses its rows (the group of a unit never changes)."""
    wanted = {ln.unit.code: ln.unit for ln in lines}
    existing = {u.code: u for u in MaterialUom.objects.filter(code__in=list(wanted))}
    bad: set[str] = set()
    created: list[str] = []
    for code, unit in sorted(wanted.items()):
        have = existing.get(code)
        if have is None:
            with db_rules():
                MaterialUom.objects.create(code=code, label_fa=unit.label_fa, unit_group=unit.unit_group)
            created.append(code)
        elif have.unit_group != unit.unit_group:
            bad.add(code)
    for code in sorted(bad):
        bad_rows = [ln.row for ln in lines if ln.unit.code == code]
        state.conflict(
            "unit_declaration_mismatch", f"uom:{code}", {"unit_code": code, **_refs(bad_rows, "unit")}
        )
    state.counts["units_created"] = len(created)
    if created:
        state.uow.audit(
            action="material.uom.import_create",
            resource_type="platform.import_batch",
            resource_id=str(state.batch.id),
            resource_version=state.batch.row_version,
            after={"codes": created},
            scope={"batch_id": str(state.batch.id), "source_code": SOURCE_CODE, "decision": "DEC-076"},
        )
    return [ln for ln in lines if ln.unit.code not in bad]


def _new_item(state: _State, ln: _Line, status: str) -> MaterialItem:
    return MaterialItem(
        code_namespace=RAHKARAN_ITEM_NAMESPACE,
        code=ln.code,
        canonical_name_fa=ln.name,
        base_uom_id=ln.unit.code,
        material_kind=ln.kind,
        status=status,
        as_of=state.batch.source_as_of,
        provenance_kind=ProvenanceKind.IMP,
        import_batch=state.batch,
        staging_row=ln.row,
        source_sheet=ln.row.sheet_name,
        source_cell_ref=_ref(ln.row, "code"),
        source_raw_value=_signature(ln.row),
        transform_rule_version=TRANSFORM_VERSION,
    )


def _to_disputed(state: _State, item: MaterialItem) -> None:
    before = item.status
    edge4(MATERIAL_ITEM, before, MaterialStatus.DISPUTED)
    with db_rules():
        MaterialItem.objects.filter(pk=item.pk).update(status=MaterialStatus.DISPUTED)
    item.refresh_from_db()
    record4(
        state.uow,
        resource="material.item",
        verb="status_change",
        event="status_changed",
        obj=item,
        payload={"id": str(item.pk), "status": item.status},
        before={"status": before},
        after={"status": item.status},
        reason="same code, another name in the Rahkaran item list (C-127)",
        scope={"batch_id": str(state.batch.id), "by": "import"},
    )
    state.counts["live_items_disputed"] += 1


def apply_item_batch(uow: UnitOfWork, batch: ImportBatch, *, layout: Layout) -> im.ApplyOutcome:
    """The material module's applier of a ``rahkaran_item_list_xlsx`` batch (in ``imports.apply_batch``)."""
    with connection.cursor() as cur:  # one apply of this source at a time (two files never race on a code)
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [_LOCK_KEY])
    state = _State(uow, batch, layout)
    rows = sorted(
        StagingRow.objects.filter(batch=batch, validation_status=RowStatus.PENDING_REVIEW),
        key=lambda r: (r.sheet_name, r.row_number),
    )
    state.counts["identical_rows_in_file"] = StagingRow.objects.filter(
        batch=batch, validation_status=RowStatus.ERROR, error_codes=[im.ROW_DUPLICATE_PAYLOAD]
    ).count()
    lines = _units(state, _parse_rows(state, rows))
    by_code: dict[str, list[_Line]] = defaultdict(list)
    for ln in lines:
        by_code[ln.code].append(ln)
    known: dict[str, list[MaterialItem]] = defaultdict(list)
    for m in (
        MaterialItem.objects.select_for_update()
        .filter(code_namespace=RAHKARAN_ITEM_NAMESPACE, code__in=list(by_code))
        .exclude(status=MaterialStatus.RETIRED)
        .order_by("created_at", "id")
    ):
        known[m.code].append(m)
    created: list[MaterialItem] = []
    for code, group in sorted(by_code.items()):
        variants: dict[tuple[str, str], _Line] = {}
        for ln in group:
            if ln.variant in variants:
                state.counts["same_item_on_several_rows"] += 1
            else:
                variants.setdefault(ln.variant, ln)
        _apply_code(state, code, list(variants.values()), group, known[code], created)
    with db_rules():
        for start in range(0, len(created), im.BULK_CHUNK):
            MaterialItem.objects.bulk_create(created[start : start + im.BULK_CHUNK])
    state.counts["items_created"] = sum(1 for m in created if m.status == MaterialStatus.IMPORTED_UNVERIFIED)
    state.counts["items_created_disputed"] = sum(1 for m in created if m.status == MaterialStatus.DISPUTED)
    state.counts["live_items_absent_from_file"] = (
        MaterialItem.objects.filter(code_namespace=RAHKARAN_ITEM_NAMESPACE, status__in=LIVE)
        .exclude(code__in=list(by_code))
        .count()
    )
    uow.audit(
        action="material.item.import",
        resource_type="platform.import_batch",
        resource_id=str(batch.id),
        resource_version=batch.row_version,
        after={
            "items": len(created),
            "conflicts": state.conflicts,
            "counts": dict(sorted(state.counts.items())),
        },
        scope={
            "source_code": SOURCE_CODE,
            "decision": "DEC-076",
            "transform": TRANSFORM_VERSION,
            "layout_version": layout.layout_version,
        },
    )
    return im.ApplyOutcome(
        applied_count=len(created), conflict_count=state.conflicts, counts=dict(state.counts)
    )


def _apply_code(
    state: _State,
    code: str,
    variants: list[_Line],
    group: list[_Line],
    known: list[MaterialItem],
    created: list[MaterialItem],
) -> None:
    live = [m for m in known if m.status in LIVE]
    existing = {(fold(m.canonical_name_fa), m.base_uom_id): m for m in known}
    names = {v.variant[0] for v in variants} | {fold(m.canonical_name_fa) for m in live}
    new = [v for v in variants if v.variant not in existing]
    if len(variants) == 1 and not new:  # same code, name and unit as a row already in the master
        state.counts["unchanged" if existing[variants[0].variant].status in LIVE else "still_disputed"] += 1
        return
    if len(names) == 1 and not any(m.status == MaterialStatus.DISPUTED for m in known):
        # one name everywhere: either a brand-new code, or another unit for a live item (never changed)
        if not live and len(variants) == 1:
            created.append(_new_item(state, variants[0], MaterialStatus.IMPORTED_UNVERIFIED))
            return
        state.conflict(
            "item_code_unit_mismatch",
            _hash_key("code", code),
            {"material_ids": [str(m.pk) for m in live], **_refs([ln.row for ln in group], "unit")},
        )
        state.counts["rows_unit_mismatch"] += len(group)
        return
    # C-127: another name for the same code (in this file and / or the master): every variant DISPUTED
    changed = bool(new) or bool(live)
    for v in new:
        created.append(_new_item(state, v, MaterialStatus.DISPUTED))
    for m in live:
        _to_disputed(state, m)
    if changed:
        state.conflict(
            "item_code_name_mismatch",
            _hash_key("code", code),
            {
                "material_ids": [str(m.pk) for m in known],
                "new_variants": len(new),
                "reason": "C-127",
                **_refs([ln.row for ln in group], "code"),
            },
        )
    else:
        state.counts["still_disputed"] += 1


# ------------------------------------------------------------------------------------------------- driver
def import_item_list(
    path: Path,
    *,
    expected_sha256: str,
    layout: Layout,
    password: str | None = None,
    dry_run: bool = False,
    retry: im.ApplyRetryPolicy = im.APPLY_RETRY_POLICY,
) -> ImportReport:
    """Console import (``manage.py import_rahkaran_items``) by the system operator (DEC-076 (a))."""
    src = li.read_source_file(path, expected_sha256=expected_sha256, max_bytes=li.MAX_LEGACY_WORKBOOK_BYTES)

    def rows() -> tuple[list[im.StagingInput], Counter[str]]:
        books = li.open_workbooks(src.data, password=password, with_formulas=False)
        try:
            return extract(books, layout)
        finally:
            books.close()

    def applier(uow: UnitOfWork, batch: ImportBatch) -> im.ApplyOutcome:
        return apply_item_batch(uow, batch, layout=layout)

    return run_pipeline(
        source_code=SOURCE_CODE,
        src=src,
        extract_rows=rows,
        applier=applier,
        dry_run=dry_run,
        retry=retry,
        max_bytes=li.MAX_LEGACY_WORKBOOK_BYTES,
        validators=(row_errors,),
    )
