"""Server-side reader + importer of the legacy die tracker (PHASE_03 / 03.6; DEC-007 C, DEC-008 B,
REV-0334/0336).

Owned by the Engineering module: the applier below is the only writer of ``engineering_die_tracker_entry``
rows and of the LEGACY ``engineering_die_code`` registry rows of the tracker. The integration framework stores
provenance, staging rows, freshness and the conflict queue (source ``legacy_die_tracker_xlsx``); it never
writes Engineering tables. Nothing is ever written back to the workbook (DEC-007: Excel stays read-only).

What is read (and nothing else)::

    Sheet3 (code register, header row 1)   تاریخ, نوع (wood / metal), کد محصول, نام فایل, نام تیغه, نوع محصول,
                                            وضعیت تیغه, کد عالیخان (code, + whether the cell holds a formula),
                                            شرح عالیخان
    Sheet1 (supply log, header row 2)      کد (product number shapes), نوع محصول, نوع تیغه, تامین کننده,
                                            نام فایل, تاریخ ارسال فایل, تاریخ دریافت تیغه, وضعیت
                                            («چک کننده» (a person) and «توضیحات» are never read)
    خروجی تیغه راهکاران (Rahkaran export paste, header row 1)   A title, B code - evidence only (Rahkaran is
                                            read-only, ADR-001)

Pipeline (the PHASE_01 import framework, ``integration.imports``): receive (hash + provenance; same file =
same batch) -> stage (one staging row per non-empty source row) -> validate -> **dry run** (the applier runs
in a transaction that is rolled back: the preview counts, nothing kept) or **apply** (one transaction with
retries + backoff on transient DB failures; a failure rolls everything back, the batch stays VALIDATED and can
be applied again = compensation by rollback). Re-importing the same file is a no-op (the batch is already
APPLIED).

Applied (APPROVED decisions only; anything else becomes a conflict item, never a guess):

* every staged row -> one ``DieTrackerEntry`` (LEG, raw values exactly as read, one per staging row). Sheet3
  rows also carry their row number, the formula flag and the register keys (REV-0336, migration 0037): 4-digit
  product text (a numeric cell is zero-padded, as the live formula compares it), WOOD / METAL from the «نوع»
  text («چوب» / «فلز»), the die name keyed like Excel ``COUNTIFS`` (``diecode.excel_name_key``). The Rahkaran
  description of a register code is the title of the export row with the same code (only when exactly one
  distinct title exists).
* every distinct VALID code of the register -> one LEGACY registry row (``engineering_die_code``, LEG) -
  unless the code is already in the registry (never overwritten; a different reading becomes
  ``legacy_die_code_already_registered``). A code on several register rows with different (product, material,
  name) keys becomes DISPUTED + ``legacy_die_code_conflicting_rows``; repeated rows with the same key only set
  ``is_duplicate_code`` (C-81). Legacy exceptions (DEC-008): product digits, ``00`` / unknown material
  segment; other prefix / unmapped T only when an ACTIVE rule revision exists at import time.
* a register code cell that is not 14 digits -> ``tracker_code_invalid`` (the raw text stays on the entry,
  never corrected, C-79).
"""

from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any, Final

from django.db import transaction

from platform_core.engine.dbrules import db_rules
from platform_core.engine.redaction import normalize_key
from platform_core.engine.uow import UnitOfWork, unit_of_work
from platform_core.integration import imports as im
from platform_core.integration.conflicts import raise_conflict
from platform_core.integration.models import (
    BatchStatus,
    ImportBatch,
    IntegrationSource,
    RowStatus,
    StagingRow,
)
from platform_core.product_identity.models import ProductClass
from platform_core.schema_common import ProvenanceKind

from . import diecode, tracker_rules
from . import legacy_import as li
from .dxf_parse import normalise_name
from .models import (
    DIE_CODE_NAMESPACE,
    DieCode,
    DieCodeRuleRevision,
    DieCodeRuleStatus,
    DieCodeStatus,
    DieCodeTypeSegment,
    DieMaterial,
    DieTrackerEntry,
    TrackerSourceKind,
)

SOURCE_CODE: Final = "legacy_die_tracker_xlsx"
TRANSFORM_VERSION: Final = "die_tracker.v1"
PART_REGISTER: Final = "register"
PART_SUPPLY: Final = "supply"
PART_RAHKARAN: Final = "rahkaran"
WOOD_HINT: Final = "چوب"
METAL_HINT: Final = "فلز"
_ZW: Final = "‎‏‪‫‬‭‮﻿"


@dataclass(frozen=True)
class Layout:
    """Sheet names / header rows / header titles of the tracker (PHASE_03_SOURCE_FACTS A.2-A.3, A.10)."""

    register_sheet: str = "Sheet3"
    register_header_row: int = 1
    supply_sheet: str = "Sheet1"
    supply_header_row: int = 2
    rahkaran_sheet: str = "خروجی تیغه راهکاران"
    rahkaran_header_row: int = 1
    register_cols: Mapping[str, str] = field(
        default_factory=lambda: {
            "date": "تاریخ",
            "material": "نوع",
            "product": "کد محصول",
            "file": "نام فایل",
            "name": "نام تیغه",
            "ptype": "نوع محصول",
            "status": "وضعیت تیغه",
            "code": "کد عالیخان",
            "desc": "شرح عالیخان",
        }
    )
    supply_cols: Mapping[str, str] = field(
        default_factory=lambda: {
            "product": "کد",
            "ptype": "نوع محصول",
            "die_type": "نوع تیغه",
            "supplier": "تامین کننده",
            "file": "نام فایل",
            "sent": "تاریخ ارسال فایل",
            "received": "تاریخ دریافت تیغه",
            "status": "وضعیت",
        }
    )


# ------------------------------------------------------------------------------------------- extraction
@dataclass
class Extraction:
    rows: list[im.StagingInput]
    counts: Counter[str]


def _role_cells(values: Sequence[Any], cols: Mapping[str, int]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for role, idx in cols.items():
        if idx < len(values):
            v = li.cell_value(values[idx])
            if v is not None:
                out[role] = v
    return out


def extract(books: li.Workbooks, layout: Layout) -> Extraction:
    """Staging rows (sheet + row number; payload = part + the read cells by role + their column letters)."""
    rows: list[im.StagingInput] = []
    counts: Counter[str] = Counter()
    # Sheet3: values + the formula flag of the code cell
    ws = li.sheet(books.values, layout.register_sheet)
    header = next(
        ws.iter_rows(
            min_row=layout.register_header_row, max_row=layout.register_header_row, values_only=True
        ),
        (),
    )
    cols = li.header_columns(header, layout.register_cols, sheet_name=layout.register_sheet)
    letters = {role: li.column_letter(i) for role, i in cols.items()}
    formula_rows: set[int] = set()
    if books.formulas is not None:
        fws = li.sheet(books.formulas, layout.register_sheet)
        code_idx = cols["code"]
        for r, values in li.rows_of(fws, first_row=layout.register_header_row + 1):
            if code_idx < len(values) and li.is_formula(values[code_idx]):
                formula_rows.add(r)
    for r, values in li.rows_of(ws, first_row=layout.register_header_row + 1):
        cells = _role_cells(values, cols)
        if not cells:
            continue
        formula = r in formula_rows
        rows.append(
            im.StagingInput(
                row_number=r,
                sheet_name=layout.register_sheet,
                payload={"part": PART_REGISTER, "cells": cells, "cols": letters, "formula": formula},
            )
        )
        counts["register_rows"] += 1
        counts["register_formula_rows"] += int(formula)
    # Sheet1: supply log
    ws = li.sheet(books.values, layout.supply_sheet)
    header = next(
        ws.iter_rows(min_row=layout.supply_header_row, max_row=layout.supply_header_row, values_only=True), ()
    )
    cols = li.header_columns(header, layout.supply_cols, sheet_name=layout.supply_sheet)
    letters = {role: li.column_letter(i) for role, i in cols.items()}
    for r, values in li.rows_of(ws, first_row=layout.supply_header_row + 1):
        cells = _role_cells(values, cols)
        if not cells:
            continue
        rows.append(
            im.StagingInput(
                row_number=r,
                sheet_name=layout.supply_sheet,
                payload={"part": PART_SUPPLY, "cells": cells, "cols": letters},
            )
        )
        counts["supply_rows"] += 1
    # Rahkaran export paste: A title, B code (evidence only)
    ws = li.sheet(books.values, layout.rahkaran_sheet)
    rcols = {"title": 0, "code": 1}
    letters = {"title": "A", "code": "B"}
    for r, values in li.rows_of(ws, first_row=layout.rahkaran_header_row + 1):
        cells = _role_cells(values, rcols)
        if not cells:
            continue
        rows.append(
            im.StagingInput(
                row_number=r,
                sheet_name=layout.rahkaran_sheet,
                payload={"part": PART_RAHKARAN, "cells": cells, "cols": letters},
            )
        )
        counts["rahkaran_rows"] += 1
    return Extraction(rows, counts)


# ----------------------------------------------------------------------------------------- register keys
def register_product_no(cell: Mapping[str, Any] | None) -> str | None:
    """The 4-digit product number text the live formula compares: a whole number is zero-padded (as the
    golden harness reads it), a text must be exactly 4 ASCII digits (outer spaces ignored); else ``None``."""
    v = li.raw_python(cell)
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, float):
        if not v.is_integer():
            return None
        v = int(v)
    if isinstance(v, int):
        return f"{v:04d}" if 0 <= v <= 9999 else None
    text = str(v).strip()
    return text if len(text) == 4 and text.isascii() and text.isdigit() else None


def register_material(cell: Mapping[str, Any] | None) -> str | None:
    """WOOD / METAL from the «نوع» text («چوب» / «فلز»); anything else (both, none) -> ``None`` (never
    guessed)."""
    text = normalise_name(li.raw_text(cell))
    wood, metal = WOOD_HINT in text, METAL_HINT in text
    if wood == metal:
        return None
    return DieMaterial.WOOD if wood else DieMaterial.METAL


def register_name_key(cell: Mapping[str, Any] | None) -> str | None:
    key = diecode.excel_name_key(li.raw_python(cell))
    return key if len(key) <= 255 else None


# ------------------------------------------------------------------------------------------------- apply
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


def _cell(row: StagingRow, role: str) -> dict[str, Any] | None:
    cells = row.payload.get("cells", {})
    value = cells.get(role) if isinstance(cells, dict) else None
    return value if isinstance(value, dict) else None


def _ref(row: StagingRow, role: str) -> str:
    cols = row.payload.get("cols", {})
    letter = cols.get(role, "") if isinstance(cols, dict) else ""
    return f"{letter}{row.row_number}" if letter else f"#{row.row_number}"


def _text(row: StagingRow, role: str, limit: int, state: ApplyState) -> str:
    """Raw text of a cell for a raw column; a longer value is never cut: left empty + a ``value_too_long``
    conflict item (cell reference only, never the value)."""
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


def _active_rule_view() -> tracker_rules.RuleView | None:
    rule = DieCodeRuleRevision.objects.filter(
        code_namespace=DIE_CODE_NAMESPACE, status=DieCodeRuleStatus.ACTIVE
    ).first()
    if rule is None:
        return None
    segs = DieCodeTypeSegment.objects.filter(rule_revision=rule).values_list("type_segment", flat=True)
    return tracker_rules.RuleView(prefix=rule.prefix_segment, type_segments=frozenset(segs))


def legacy_reason(code: str, product_no: str | None, rule: tracker_rules.RuleView | None) -> str | None:
    """DEC-008 legacy exception of a VALID legacy code. Without an ACTIVE rule only the rule-independent
    checks run (product digits, ``00`` / unknown material segment); prefix / T need the rule's server data."""
    if rule is not None:
        return tracker_rules.legacy_exception(code, product_no=product_no, rule=rule)
    if product_no is not None and code[6:10] != product_no:
        return "PRODUCT_MISMATCH"
    if code[10:12] == "00":
        return "TYPE_SEGMENT_00"
    if code[10:12] not in diecode.MATERIAL_SEGMENT.values():
        return "OTHER"
    return None


def _provenance(row: StagingRow, batch: ImportBatch, ref: str, raw: str) -> dict[str, Any]:
    return {
        "provenance_kind": ProvenanceKind.LEG,
        "import_batch": batch,
        "staging_row": row,
        "source_sheet": row.sheet_name,
        "source_cell_ref": ref[:32],
        "source_raw_value": raw[:4000] or None,
        "transform_rule_version": TRANSFORM_VERSION,
    }


def _code_fields(cell: Mapping[str, Any] | None) -> tuple[tracker_rules.CodeCell, dict[str, Any]]:
    cc = tracker_rules.classify_code_cell(li.raw_python(cell))
    return cc, {"die_code": cc.code, "die_code_raw": cc.raw, "code_validation": cc.validation}


def _rahkaran_titles(rows: Iterable[StagingRow]) -> dict[str, str | None]:
    """code -> the single distinct export title (``None`` when the export has several titles for it)."""
    titles: dict[str, set[str]] = defaultdict(set)
    for r in rows:
        cc = tracker_rules.classify_code_cell(li.raw_python(_cell(r, "code")))
        if cc.code:
            titles[cc.code].add(li.raw_text(_cell(r, "title")))
    return {c: (next(iter(t)) if len(t) == 1 else None) for c, t in titles.items()}


def _entry(row: StagingRow, batch: ImportBatch, **values: Any) -> DieTrackerEntry:
    code_ref = values.pop("code_ref")
    return DieTrackerEntry(
        **values,
        **_provenance(row, batch, code_ref, values.get("die_code_raw") or ""),
    )


def apply_tracker_batch(uow: UnitOfWork, batch: ImportBatch) -> im.ApplyOutcome:
    """The Engineering applier of a ``legacy_die_tracker_xlsx`` batch (inside ``imports.apply_batch``)."""
    state = ApplyState(uow, batch)
    rows = list(
        StagingRow.objects.filter(batch=batch)
        .filter(
            # an identical repeated row (DUPLICATE_PAYLOAD only) is still a row of the register (REV-0261
            # pattern)
            validation_status=RowStatus.PENDING_REVIEW
        )
        .order_by("sheet_name", "row_number")
    ) + list(
        StagingRow.objects.filter(
            batch=batch, validation_status=RowStatus.ERROR, error_codes=[im.ROW_DUPLICATE_PAYLOAD]
        ).order_by("sheet_name", "row_number")
    )
    parts: dict[str, list[StagingRow]] = defaultdict(list)
    for r in rows:
        parts[str(r.payload.get("part"))].append(r)
    for part in parts.values():
        part.sort(key=lambda r: r.row_number)
    rule = _active_rule_view()
    titles = _rahkaran_titles(parts[PART_RAHKARAN])
    entries: list[DieTrackerEntry] = []
    register_codes: Counter[str] = Counter()
    for r in parts[PART_REGISTER]:
        cc = tracker_rules.classify_code_cell(li.raw_python(_cell(r, "code")))
        if cc.code:
            register_codes[cc.code] += 1
    by_code: dict[str, list[tuple[StagingRow, str | None, str | None, str | None]]] = defaultdict(list)
    for r in parts[PART_REGISTER]:
        code_cell = _cell(r, "code")
        cc, code_values = _code_fields(code_cell)
        product_no = register_product_no(_cell(r, "product"))
        material = register_material(_cell(r, "material"))
        name_key = register_name_key(_cell(r, "name"))
        if name_key is None:
            state.counts["register_name_too_long"] += 1
        reason = legacy_reason(cc.code, product_no, rule) if cc.code else None
        rahkaran = titles.get(cc.code) if cc.code else None
        if cc.code and cc.code in titles and rahkaran is None:
            state.counts["rahkaran_title_ambiguous"] += 1
        if cc.validation in (tracker_rules.WRONG_LENGTH, tracker_rules.NOT_DIGITS):
            state.conflict(
                "tracker_code_invalid",
                f"{r.sheet_name}!{_ref(r, 'code')}",
                {
                    "sheet": r.sheet_name,
                    "cell": _ref(r, "code"),
                    "staging_row_id": r.pk,
                    "reason": cc.validation,
                },
            )
        entries.append(
            _entry(
                r,
                batch,
                code_ref=_ref(r, "code"),
                source_kind=TrackerSourceKind.CODE_REGISTER,
                **code_values,
                legacy_exception=reason is not None,
                legacy_exception_reason=reason,
                product_ref_raw=_text(r, "product", 64, state),
                product_type_raw=_text(r, "ptype", 100, state),
                die_name_raw=_text(r, "name", 255, state),
                die_type_raw=_text(r, "material", 64, state),
                file_name_raw=_text(r, "file", 255, state),
                sent_on_raw=_text(r, "date", 64, state),
                status_raw=_text(r, "status", 100, state),
                aleekhan_description=li.raw_text(_cell(r, "desc")),
                rahkaran_description=rahkaran or "",
                is_duplicate_code=bool(cc.code and register_codes[cc.code] > 1),
                source_row_no=r.row_number,
                formula_built=bool(r.payload.get("formula")),
                register_product_no=product_no,
                register_material=material,
                register_name_key=name_key,
            )
        )
        state.counts["register_entries"] += 1
        if cc.code:
            by_code[cc.code].append((r, product_no, material, name_key))
    for r in parts[PART_SUPPLY]:
        entries.append(
            _entry(
                r,
                batch,
                code_ref=_ref(r, "product"),
                source_kind=TrackerSourceKind.SUPPLY_LOG,
                die_code=None,
                die_code_raw=None,
                code_validation=tracker_rules.EMPTY,
                product_ref_raw=_text(r, "product", 64, state),
                product_type_raw=_text(r, "ptype", 100, state),
                die_type_raw=_text(r, "die_type", 64, state),
                supplier_raw=_text(r, "supplier", 200, state),
                file_name_raw=_text(r, "file", 255, state),
                sent_on_raw=_text(r, "sent", 64, state),
                received_on_raw=_text(r, "received", 64, state),
                status_raw=_text(r, "status", 100, state),
            )
        )
        state.counts["supply_entries"] += 1
    for r in parts[PART_RAHKARAN]:
        _cc, code_values = _code_fields(_cell(r, "code"))
        entries.append(
            _entry(
                r,
                batch,
                code_ref=_ref(r, "code"),
                source_kind=TrackerSourceKind.RAHKARAN_EXPORT,
                **code_values,
                rahkaran_description=li.raw_text(_cell(r, "title")),
            )
        )
        state.counts["rahkaran_entries"] += 1
    with db_rules():
        for start in range(0, len(entries), im.BULK_CHUNK):
            DieTrackerEntry.objects.bulk_create(entries[start : start + im.BULK_CHUNK])
    state.applied += len(entries)
    state.counts["duplicate_register_codes"] = sum(1 for n in register_codes.values() if n > 1)
    _register_codes(state, by_code, rule)
    uow.audit(
        action="engineering.die_tracker.import",
        resource_type="platform.import_batch",
        resource_id=str(batch.id),
        resource_version=batch.row_version,
        after={
            "entries": len(entries),
            "conflicts": state.conflicts,
            "counts": dict(sorted(state.counts.items())),
        },
        scope={"source_code": SOURCE_CODE, "decision": "DEC-007", "transform": TRANSFORM_VERSION},
    )
    return im.ApplyOutcome(
        applied_count=state.applied, conflict_count=state.conflicts, counts=dict(state.counts)
    )


def _register_codes(
    state: ApplyState,
    by_code: Mapping[str, list[tuple[StagingRow, str | None, str | None, str | None]]],
    rule: tracker_rules.RuleView | None,
) -> None:
    """One LEGACY / DISPUTED registry row per distinct VALID register code (never overwriting the
    registry)."""
    existing: dict[str, DieCode] = {}
    for c in DieCode.objects.filter(code_namespace=DIE_CODE_NAMESPACE, code__in=list(by_code)).order_by(
        "created_at", "id"
    ):
        # a live / legacy row wins over a cancelled one; a cancelled code is in the registry too (never
        # re-used)
        if c.code not in existing or existing[c.code].status == DieCodeStatus.CANCELLED:
            existing[c.code] = c
    new_codes: list[DieCode] = []
    for code, occurrences in by_code.items():
        first, product_no, material, name_key = occurrences[0]
        keys = {(p, m, n) for _r, p, m, n in occurrences}
        refs = [f"{r.sheet_name}!{_ref(r, 'code')}" for r, *_ in occurrences]
        known = existing.get(code)
        if known is not None:
            same = (known.product_segment, known.material, known.name_key) == (
                code[6:10],
                material,
                name_key if name_key is None or len(name_key) <= 200 else None,
            )
            state.counts["codes_already_registered"] += 1
            if not same or known.provenance_kind == ProvenanceKind.SYS:
                state.conflict(
                    "legacy_die_code_already_registered",
                    f"code:{code}",
                    {"code": code, "cells": refs[:20], "registry_status": known.status},
                )
            continue
        disputed = len(keys) > 1
        if disputed:
            state.conflict(
                "legacy_die_code_conflicting_rows",
                f"code:{code}",
                {"code": code, "row_count": len(occurrences), "cells": refs[:20]},
            )
        reason = legacy_reason(code, product_no, rule)
        parts = diecode.parse_die_code(code)
        new_codes.append(
            DieCode(
                code=code,
                material=material,
                name_key=name_key if name_key is not None and len(name_key) <= 200 else None,
                prefix_segment=parts.prefix,
                type_segment=parts.type_segment,
                product_segment=parts.product_segment,
                material_segment=parts.material_segment,
                seq_segment=parts.seq_segment,
                status=DieCodeStatus.DISPUTED if disputed else DieCodeStatus.LEGACY,
                legacy_exception=reason is not None,
                legacy_exception_reason=reason,
                **_provenance(first, state.batch, _ref(first, "code"), li.raw_text(_cell(first, "code"))),
            )
        )
        state.counts["codes_disputed" if disputed else "codes_legacy"] += 1
        if reason is not None:
            state.counts[f"codes_exception.{reason}"] += 1
    with db_rules():
        for start in range(0, len(new_codes), im.BULK_CHUNK):
            DieCode.objects.bulk_create(new_codes[start : start + im.BULK_CHUNK])
    state.applied += len(new_codes)
    state.counts["codes_registered"] = len(new_codes)


# ------------------------------------------------------------------------------------- golden replay rows
def tracker_type_index() -> dict[str, list[uuid.UUID]]:
    """Normalised product-type label -> product types (``redaction.normalize_key``: NFKC, case, ي/ی, ك/ک,
    ZWNJ / spaces). The tracker names a type by text only; two catalogue types with one label stay
    ambiguous."""
    out: dict[str, list[uuid.UUID]] = defaultdict(list)
    for pk, label in ProductClass.objects.filter(level_key="product_type").values_list("pk", "label_fa"):
        out[normalize_key(label)].append(pk)
    return out


def register_rows(
    batch: ImportBatch, rule: DieCodeRuleRevision
) -> tuple[list[diecode.TrackerRow], Counter[str]]:
    """The code register of an APPLIED tracker batch as golden rows, in source row order, with T from the rule
    revision's own type table (DEC-008: the T table comes from engineering, never from the sheet's lookup).
    Counts only in the second value (``t_unmapped`` rows, ``t_ambiguous`` rows)."""
    seg_by_type = dict(
        DieCodeTypeSegment.objects.filter(rule_revision=rule).values_list("product_type_id", "type_segment")
    )
    types = tracker_type_index()
    counts: Counter[str] = Counter()
    out: list[diecode.TrackerRow] = []
    qs = (
        DieTrackerEntry.objects.filter(import_batch=batch, source_kind=TrackerSourceKind.CODE_REGISTER)
        .order_by("source_row_no", "id")
        .values_list(
            "register_product_no",
            "product_ref_raw",
            "register_material",
            "register_name_key",
            "product_type_raw",
            "die_code",
            "formula_built",
            "die_type_raw",
        )
    )
    for product_no, product_raw, material, name_key, ptype, code, formula, mat_raw in qs.iterator(
        chunk_size=2000
    ):
        candidates = types.get(normalize_key(ptype or ""), [])
        if len(candidates) > 1:
            counts["t_ambiguous"] += 1
        seg = seg_by_type.get(candidates[0], "") if len(candidates) == 1 else ""
        if not seg:
            counts["t_unmapped"] += 1
        out.append(
            diecode.TrackerRow(
                prefix=rule.prefix_segment,
                type_segment=seg,
                product_no=product_no or (product_raw or "").strip(),
                material=material or "",
                die_name=name_key or "",
                code=code or "",
                formula_built=bool(formula),
                # the live COUNTIFS compares the «نوع» TEXT (REV-0333), not the WOOD / METAL reading
                material_key=diecode.excel_name_key(mat_raw) if material else "",
            )
        )
    return out, counts


def register_used(batch_id: uuid.UUID, product_no: str) -> list[tuple[str, str, str, int | None, bool]]:
    """The register rows of one product NUMBER of the golden batch, in source row order, as
    ``(product, material, name key, seq, legacy)`` for ``diecode.state_from`` (REV-0336)."""
    out: list[tuple[str, str, str, int | None, bool]] = []
    qs = (
        DieTrackerEntry.objects.filter(
            import_batch_id=batch_id,
            source_kind=TrackerSourceKind.CODE_REGISTER,
            register_product_no=product_no,
        )
        .order_by("source_row_no", "id")
        .values_list("register_material", "register_name_key", "die_code", "formula_built")
    )
    for material, name_key, code, formula in qs:
        seq = int(code[12:14]) if code and diecode.is_valid_die_code(code) else None
        out.append((product_no, material or "", name_key or "", seq, not formula))
    return out


# --------------------------------------------------------------------------------------------- pipeline
@dataclass(frozen=True)
class ImportReport:
    batch_id: uuid.UUID
    status: str
    already_applied: bool
    dry_run: bool
    attempts: int
    counts: Mapping[str, int]


class _DryRunRollback(Exception):
    pass


def dry_run_apply(
    batch_id: uuid.UUID, applier: Callable[[UnitOfWork, ImportBatch], im.ApplyOutcome]
) -> im.ApplyOutcome:
    """Preview: the owning applier runs on the VALIDATED batch inside a transaction that is always rolled back
    (official rows, conflicts, audit and outbox rows included). The batch stays VALIDATED."""
    out: list[im.ApplyOutcome] = []
    try:
        with transaction.atomic():
            batch = ImportBatch.objects.select_for_update().select_related("source").get(pk=batch_id)
            if batch.status != BatchStatus.VALIDATED:
                raise li.refuse("BATCH_NOT_VALIDATED", "batch")
            with unit_of_work(li.system_ctx(), require_event=False) as uow:
                out.append(applier(uow, batch))
            raise _DryRunRollback
    except _DryRunRollback:
        pass
    return out[0]


def run_pipeline(
    *,
    source_code: str,
    src: li.SourceFile,
    extract_rows: Callable[[], tuple[list[im.StagingInput], Counter[str]]],
    applier: Callable[[UnitOfWork, ImportBatch], im.ApplyOutcome],
    dry_run: bool,
    retry: im.ApplyRetryPolicy,
    max_bytes: int,
    validators: Sequence[im.RowValidator] = (),
) -> ImportReport:
    """receive -> stage -> validate -> dry run | apply (resumes a batch left at an earlier state; a no-op
    for an APPLIED one). Shared by the tracker and cliche importers (and the PHASE_04 Rahkaran item list,
    which passes its row ``validators``)."""
    source = IntegrationSource.objects.filter(code=source_code).first()
    if source is None:
        raise li.refuse("SOURCE_NOT_SEEDED", "source")
    existing = ImportBatch.objects.filter(source=source, file_sha256=src.sha256).first()
    if existing is not None and existing.status == BatchStatus.APPLIED:
        return ImportReport(existing.id, existing.status, True, dry_run, 0, {"row_count": existing.row_count})
    rows: list[im.StagingInput] | None = None
    extra: Counter[str] = Counter()
    if existing is None or existing.status == BatchStatus.RECEIVED:
        rows, extra = extract_rows()
    ctx = li.system_ctx()
    batch = im.receive_file(
        ctx,
        source_code=source_code,
        content=src.data,
        original_name=src.path.name,
        source_as_of=src.mtime,
        max_bytes=max_bytes,
    ).batch
    if batch.status in (BatchStatus.REJECTED, BatchStatus.SUPERSEDED, BatchStatus.COMPENSATED):
        raise li.refuse("BATCH_CLOSED", "batch")
    if batch.status == BatchStatus.APPLIED:  # applied concurrently by another run
        return ImportReport(batch.id, batch.status, True, dry_run, 0, {"row_count": batch.row_count})
    if batch.status == BatchStatus.RECEIVED:
        assert rows is not None
        batch = im.stage_rows(ctx, batch.id, rows)
    if batch.status == BatchStatus.STAGED:
        batch = im.validate_batch(ctx, batch.id, validators=validators)
    base = {"row_count": batch.row_count, "error_row_count": batch.error_row_count, **dict(extra)}
    if dry_run:
        outcome = dry_run_apply(batch.id, applier)
        counts = {
            **base,
            "applied": outcome.applied_count,
            "conflicts": outcome.conflict_count,
            **outcome.counts,
        }
        return ImportReport(batch.id, batch.status, False, True, 0, counts)
    run = im.apply_batch_with_retry(ctx, batch.id, applier=applier, policy=retry)
    counts = {
        **base,
        "applied": run.outcome.applied_count,
        "conflicts": run.outcome.conflict_count,
        **dict(run.outcome.counts),
    }
    return ImportReport(run.batch.id, run.batch.status, False, False, run.attempts, counts)


def import_tracker_workbook(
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
        books = li.open_workbooks(src.data, password=password, with_formulas=True)
        try:
            ex = extract(books, lay)
        finally:
            books.close()
        return ex.rows, ex.counts

    return run_pipeline(
        source_code=SOURCE_CODE,
        src=src,
        extract_rows=rows,
        applier=partial(apply_tracker_batch),
        dry_run=dry_run,
        retry=retry,
        max_bytes=li.MAX_LEGACY_WORKBOOK_BYTES,
    )


def applied_tracker_batch(batch_id: uuid.UUID) -> ImportBatch | None:
    return (
        ImportBatch.objects.select_related("source")
        .filter(pk=batch_id, source__code=SOURCE_CODE, status=BatchStatus.APPLIED)
        .first()
    )
