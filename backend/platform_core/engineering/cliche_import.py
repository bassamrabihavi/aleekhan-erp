"""Server-side reader + importer of the legacy cliche workbook (PHASE_03 / 03.6; DEC-009 A, ENG-04, C-87,
C-97).

Owned by the Engineering module: the applier is the only writer of imported ``engineering_cliche`` rows (LEG,
IMPORTED_UNVERIFIED / DISPUTED) and of the conflicts it raises (``engineering_cliche_conflict``, raised by the
system). Same pipeline as the tracker (``tracker_import.run_pipeline``): receive (hash + provenance) -> stage
-> validate -> dry run (rolled back preview) | apply (one transaction, retries + backoff; a failure rolls
back, the batch stays VALIDATED and can be applied again).

What is read (header row 1 of the first sheet; nothing else - «ردیف» and the «تصویر» pictures are not read)::

    برند, علامت اختصاری, طول cm, عرض cm, سایز, کد کلیشه, مدل, تعداد

Applied (DEC-009 A; anything not decided becomes a conflict item, never a guess):

* every row with a valid code (C-87: letters / digits / hyphen, 1..32; never Code14) -> one cliche, LEG, raw
  labels as read, dimensions in cm kept next to the mm value (x 10, CHECK), «تعداد» as ``source_count`` (a
  source count, never a physical count). A row without a code / with an invalid code -> platform conflict item
  (``cliche_row_without_code`` / ``cliche_code_format``), not imported. A dimension that is not a positive
  number with at most 4 decimals, or only one of the two -> ``cliche_dimension_invalid`` and the cliche is
  imported without dimensions.
* a code on several rows (this file and live cliches) whose dimensions / labels differ -> every imported
  variant DISPUTED + ONE OPEN ``ClicheConflict`` for the code (an open one gets the new variants) - ENG-04; a
  DISPUTED cliche is refused in packages and fabrication requests (engine + DB guard, 0031). A row repeated
  identically in one file is one cliche (not a conflict).
* **never destructive**: an existing cliche is never changed by an import (except an imported variant that
  becomes DISPUTED). A row whose raw values equal an earlier imported row of this source
  (``source_raw_value``) is ``unchanged`` - even when engineering later re-coded or activated that cliche - so
  a re-import of a newer file does not re-raise a resolved conflict; a changed row is a new variant.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Final

from platform_core.engine.dbrules import db_rules
from platform_core.engine.uow import UnitOfWork
from platform_core.integration import imports as im
from platform_core.integration.conflicts import raise_conflict
from platform_core.integration.models import ImportBatch, RowStatus, StagingRow
from platform_core.schema_common import ProvenanceKind

from . import legacy_import as li
from . import machines
from .cliches import COMPARED, CONFLICT, cliche_differences
from .common import edge, record
from .models import (
    Cliche,
    ClicheConflict,
    ClicheConflictStatus,
    ClicheConflictVariant,
    ClicheStatus,
    DimUnit,
)
from .tools import CLICHE_CODE_RE
from .tracker_import import ImportReport, run_pipeline

SOURCE_CODE: Final = "legacy_cliche_xlsx"
TRANSFORM_VERSION: Final = "cliche_book.v1"
PART: Final = "cliche"
MAX_SOURCE_DECIMALS: Final = 4  # engineering_cliche.source_length / source_width (12, 4)


@dataclass(frozen=True)
class Layout:
    """Sheet (``None`` = the first sheet), header row and header titles (PHASE_03_SOURCE_FACTS B.1)."""

    sheet: str | None = None
    header_row: int = 1
    cols: Mapping[str, str] = field(
        default_factory=lambda: {
            "brand": "برند",
            "abbreviation": "علامت اختصاری",
            "length": "طول cm",
            "width": "عرض cm",
            "size": "سایز",
            "code": "کد کلیشه",
            "model": "مدل",
            "count": "تعداد",
        }
    )


def extract(books: li.Workbooks, layout: Layout) -> tuple[list[im.StagingInput], Counter[str]]:
    wb = books.values
    ws = li.sheet(wb, layout.sheet) if layout.sheet else wb.worksheets[0]
    header = next(ws.iter_rows(min_row=layout.header_row, max_row=layout.header_row, values_only=True), ())
    cols = li.header_columns(header, layout.cols, sheet_name=str(ws.title))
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
        counts["cliche_rows"] += 1
    return rows, counts


# ------------------------------------------------------------------------------------------------- apply
def _cell(row: StagingRow, role: str) -> dict[str, Any] | None:
    cells = row.payload.get("cells", {})
    v = cells.get(role) if isinstance(cells, dict) else None
    return v if isinstance(v, dict) else None


def _ref(row: StagingRow, role: str) -> str:
    cols = row.payload.get("cols", {})
    letter = cols.get(role, "") if isinstance(cols, dict) else ""
    return f"{letter}{row.row_number}"


def source_cm(cell: Mapping[str, Any] | None) -> Decimal | str | None:
    """A positive number with at most 4 decimals as a Decimal; ``None`` when empty; ``"INVALID"`` otherwise
    (text, zero / negative, more decimals - never rounded)."""
    v = li.raw_python(cell)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, int | float):
        return "INVALID"
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        return "INVALID"
    if not d.is_finite() or d <= 0:
        return "INVALID"
    exponent = d.normalize().as_tuple().exponent
    if isinstance(exponent, int) and -exponent > MAX_SOURCE_DECIMALS:
        return "INVALID"
    return d


def raw_signature(row: StagingRow) -> str:
    """Canonical JSON of the read cells (type + value): the identity of a source row across re-imports."""
    cells = row.payload.get("cells", {})
    return json.dumps(cells, sort_keys=True, ensure_ascii=False, separators=(",", ":"))[:4000]


@dataclass
class ApplyState:
    uow: UnitOfWork
    batch: ImportBatch
    counts: Counter[str] = field(default_factory=Counter)
    conflicts: int = 0
    applied: int = 0

    def conflict(self, kind: str, key: str, details: Mapping[str, Any]) -> None:
        result = raise_conflict(
            self.uow.ctx, source_code=SOURCE_CODE, kind=kind, key=key, details=details, batch_id=self.batch.id
        )
        self.conflicts += 1
        self.counts[f"conflict.{kind}"] += 1
        if not result.created:
            self.counts["conflicts_already_open"] += 1


def _label(row: StagingRow, role: str, limit: int, state: ApplyState) -> str:
    """Raw label; a longer value is never cut: left empty + a ``value_too_long`` conflict item (cell only)."""
    text = li.raw_text(_cell(row, role))
    if len(text) > limit:
        ref = _ref(row, role)
        state.conflict(
            "value_too_long",
            f"{row.sheet_name}!{ref}",
            {"sheet": row.sheet_name, "cell": ref, "staging_row_id": row.pk, "limit": limit},
        )
        return ""
    return text


def _new_cliche(state: ApplyState, row: StagingRow, code: str) -> Cliche:
    details = {"sheet": row.sheet_name, "row": row.row_number, "staging_row_id": row.pk}
    length, width = source_cm(_cell(row, "length")), source_cm(_cell(row, "width"))
    dims: dict[str, Any] = {}
    if isinstance(length, Decimal) and isinstance(width, Decimal):
        dims = {
            "source_dim_unit": DimUnit.CM,
            "source_length": length,
            "source_width": width,
            "length_mm": length * 10,
            "width_mm": width * 10,
        }
    elif not (length is None and width is None):
        state.conflict(
            "cliche_dimension_invalid",
            f"{row.sheet_name}!{_ref(row, 'length')}",
            {**details, "reason": "NOT_A_POSITIVE_CM_PAIR"},
        )
    count_raw = li.raw_python(_cell(row, "count"))
    count = (
        count_raw
        if isinstance(count_raw, int) and not isinstance(count_raw, bool) and count_raw >= 0
        else None
    )
    if count is None and count_raw is not None:
        state.counts["count_not_a_whole_number"] += 1
    return Cliche(
        cliche_code=code,
        brand_label=_label(row, "brand", 200, state),
        abbreviation=_label(row, "abbreviation", 32, state),
        model_label=_label(row, "model", 200, state),
        size_label=_label(row, "size", 64, state),
        source_count=count,
        status=ClicheStatus.IMPORTED_UNVERIFIED,
        provenance_kind=ProvenanceKind.LEG,
        import_batch=state.batch,
        staging_row=row,
        source_sheet=row.sheet_name,
        source_cell_ref=_ref(row, "code"),
        source_raw_value=raw_signature(row),
        transform_rule_version=TRANSFORM_VERSION,
        **dims,
    )


def _compared(c: Cliche) -> dict[str, Any]:
    return {f: getattr(c, f) for f in COMPARED}


def _conflict_event(uow: UnitOfWork, c: ClicheConflict, verb: str, **kw: Any) -> None:
    record(
        uow,
        action=f"{CONFLICT}.{verb}",
        resource_type=CONFLICT,
        obj=c,
        event=f"{CONFLICT}.raised",
        payload={"id": str(c.pk), "cliche_code": c.cliche_code, "status": c.status},
        after={"status": c.status, "differences": list(c.differences)},
        **kw,
    )


def apply_cliche_batch(uow: UnitOfWork, batch: ImportBatch) -> im.ApplyOutcome:
    """The Engineering applier of a ``legacy_cliche_xlsx`` batch (inside ``imports.apply_batch``)."""
    state = ApplyState(uow, batch)
    rows = sorted(
        [
            *StagingRow.objects.filter(batch=batch, validation_status=RowStatus.PENDING_REVIEW),
            *StagingRow.objects.filter(
                batch=batch, validation_status=RowStatus.ERROR, error_codes=[im.ROW_DUPLICATE_PAYLOAD]
            ),
        ],
        key=lambda r: (r.sheet_name, r.row_number),
    )
    known = set(
        Cliche.objects.filter(
            provenance_kind=ProvenanceKind.LEG, import_batch__source__code=SOURCE_CODE
        ).values_list("source_raw_value", flat=True)
    )
    in_file: set[str] = set()
    created: list[Cliche] = []
    for row in rows:
        code = li.raw_text(_cell(row, "code"))
        details = {"sheet": row.sheet_name, "row": row.row_number, "staging_row_id": row.pk}
        if not code.strip():
            state.conflict(
                "cliche_row_without_code", f"{row.sheet_name}!{_ref(row, 'code') or row.row_number}", details
            )
            continue
        if not CLICHE_CODE_RE.fullmatch(code):
            state.conflict(
                "cliche_code_format", f"{row.sheet_name}!{_ref(row, 'code')}", {**details, "reason": "C-87"}
            )
            continue
        signature = raw_signature(row)
        if signature in known:  # imported by an earlier batch: never touched again
            state.counts["unchanged"] += 1
            continue
        if signature in in_file:  # the same row twice in this file is one cliche (not a conflict)
            state.counts["identical_rows_in_file"] += 1
            continue
        in_file.add(signature)
        created.append(_new_cliche(state, row, code))
    # DEC-009 A: group by code over the new rows and the live cliches of the same code
    by_code: dict[str, list[Cliche]] = defaultdict(list)
    for cl in created:
        by_code[cl.cliche_code].append(cl)
    live: dict[str, list[Cliche]] = defaultdict(list)
    for cl in (
        Cliche.objects.select_for_update()
        .filter(cliche_code__in=list(by_code))
        .exclude(status=ClicheStatus.RETIRED)
        .order_by("created_at", "id")
    ):
        live[cl.cliche_code].append(cl)
    disputed_codes: dict[str, list[str]] = {}
    for code, new_rows in by_code.items():
        group = [*live[code], *new_rows]
        if len(group) < 2:
            continue
        diff = cliche_differences([_compared(c) for c in group])
        if not diff:
            state.counts["identical_duplicates"] += 1
            continue
        disputed_codes[code] = diff
        for cl in new_rows:
            cl.status = ClicheStatus.DISPUTED
    with db_rules():
        for start in range(0, len(created), im.BULK_CHUNK):
            Cliche.objects.bulk_create(created[start : start + im.BULK_CHUNK])
    state.applied += len(created)
    state.counts["cliches_imported"] = len(created)
    state.counts["cliches_disputed"] = sum(1 for c in created if c.status == ClicheStatus.DISPUTED)
    for code, diff in sorted(disputed_codes.items()):
        _raise(state, code, diff, by_code[code], live[code])
    uow.audit(
        action="engineering.cliche.import",
        resource_type="platform.import_batch",
        resource_id=str(batch.id),
        resource_version=batch.row_version,
        after={
            "cliches": len(created),
            "conflicts": state.conflicts,
            "counts": dict(sorted(state.counts.items())),
        },
        scope={"source_code": SOURCE_CODE, "decision": "DEC-009", "transform": TRANSFORM_VERSION},
    )
    return im.ApplyOutcome(
        applied_count=state.applied, conflict_count=state.conflicts, counts=dict(state.counts)
    )


def _raise(
    state: ApplyState, code: str, diff: list[str], new_rows: Sequence[Cliche], live: Sequence[Cliche]
) -> None:
    """Imported variants of ``code`` -> DISPUTED; one OPEN conflict (an existing open one gets the
    variants)."""
    for cl in live:  # an earlier imported variant that now conflicts (edge IMPORTED_UNVERIFIED > DISPUTED)
        if cl.status == ClicheStatus.IMPORTED_UNVERIFIED:
            edge(machines.CLICHE, cl.status, ClicheStatus.DISPUTED)
            with db_rules():
                Cliche.objects.filter(pk=cl.pk).update(status=ClicheStatus.DISPUTED)
            cl.refresh_from_db()
            record(
                state.uow,
                action="engineering.cliche.status",
                resource_type="engineering.cliche",
                obj=cl,
                event="engineering.cliche.status_changed",
                payload={"id": str(cl.pk), "status": cl.status},
                before={"status": ClicheStatus.IMPORTED_UNVERIFIED},
                after={"status": cl.status, "cliche_code": cl.cliche_code},
                scope={"batch_id": str(state.batch.id), "by": "import"},
            )
    variants = [c for c in (*live, *new_rows) if c.status == ClicheStatus.DISPUTED]
    conflict = (
        ClicheConflict.objects.select_for_update()
        .filter(cliche_code=code, status=ClicheConflictStatus.OPEN)
        .first()
    )
    created = conflict is None
    with db_rules():
        if conflict is None:
            conflict = ClicheConflict.objects.create(
                cliche_code=code, differences=diff, raised_by_system=True, import_batch=state.batch
            )
        attached = set(
            ClicheConflictVariant.objects.filter(conflict=conflict).values_list("cliche_id", flat=True)
        )
        for v in variants:
            if v.pk not in attached:
                ClicheConflictVariant.objects.create(conflict=conflict, cliche=v)
    conflict.refresh_from_db()
    if created:
        _conflict_event(
            state.uow,
            conflict,
            "import_raise",
            scope={"variants": len(variants), "batch_id": str(state.batch.id), "by": "import"},
        )
    else:
        state.uow.audit(
            action=f"{CONFLICT}.variants_added",
            resource_type=CONFLICT,
            resource_id=str(conflict.pk),
            resource_version=conflict.row_version,
            after={"status": conflict.status, "variants": len(variants)},
            scope={"batch_id": str(state.batch.id), "by": "import"},
        )
    state.counts["cliche_conflicts_raised" if created else "cliche_conflicts_extended"] += 1
    state.conflicts += 1


def import_cliche_workbook(
    path: Path,
    *,
    expected_sha256: str,
    layout: Layout | None = None,
    password: str | None = None,
    dry_run: bool = False,
    retry: im.ApplyRetryPolicy = im.APPLY_RETRY_POLICY,
) -> ImportReport:
    lay = layout or Layout()
    src = li.read_source_file(path, expected_sha256=expected_sha256, max_bytes=li.MAX_LEGACY_WORKBOOK_BYTES)

    def rows() -> tuple[list[im.StagingInput], Counter[str]]:
        books = li.open_workbooks(src.data, password=password, with_formulas=False)
        try:
            return extract(books, lay)
        finally:
            books.close()

    return run_pipeline(
        source_code=SOURCE_CODE,
        src=src,
        extract_rows=rows,
        applier=apply_cliche_batch,
        dry_run=dry_run,
        retry=retry,
        max_bytes=li.MAX_LEGACY_WORKBOOK_BYTES,
    )
