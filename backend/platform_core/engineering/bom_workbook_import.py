"""Dry-run reader of a legacy BOM workbook + the column-map confirmation (PHASE_04 / 04.6; DEC-031 (a)
APPROVED).

DEC-031 (a): "old Excel columns are mapped to lines only after engineering confirms the column map on a
dry run". This module is that dry run and that confirmation - and nothing more: **applying stays closed**
(``applyBomImport`` -> 409 ``RULE_NOT_APPROVED`` / ``BOM_IMPORT_MAPPING_NOT_APPROVED``; the source
``legacy_bom_xlsx`` has no apply policy, so the integration batch can never be APPLIED either). No BOM
revision, node or line is ever written here.

Dry run (:func:`dry_run_bom_import`, console ``manage.py bom_import_dry_run <bom_import_id>``, system
actor):

* runs under a job run (job type ``bom_import_dry_run``, page 36 / ``job_status``). The stored bytes of
  the CLEAN document revision are read with retries + exponential backoff on transient I/O errors (the DXF
  runner's ``retrying`` loader, TECHNICAL DEFAULT 3 attempts); purged / unreadable / wrong-hash bytes are
  permanent.
* the workbook is opened like every legacy book (``keep_vba=False``, cached values, in-memory decryption
  with ``ALEEKHAN_SRC_PASSWORD``; no macro or formula ever runs).
* per sheet the header row is the row (within the first :data:`HEADER_SCAN_ROWS`) with the most text cells
  (at least two). Each header is **proposed** a target only on an exact folded match: a material-role
  label of the role catalogue (``engineering_material_role.label_fa`` / ``display_prefix_fa``, optionally
  followed by a number = display order - the fixed «خرجکار 1/2/3» columns of DEC-031) or one of the listGH
  header labels documented in the handoff (:data:`HEADER_HINTS`). Everything else is proposed ``null``
  (unmapped) - the reader never guesses; engineering confirms or rejects the whole map.
* every data row below the header is staged in the integration framework (source ``legacy_bom_xlsx``:
  receive by file hash -> stage -> validate; the batch stays VALIDATED forever). Cells above the header
  and cells of unmapped columns are listed in ``engineering_bom_import.unmapped_cells`` (sheet, address,
  raw text <= 500; at most 5000, the rest counted) - never dropped silently.
* one unit of work: the PROPOSED ``engineering_bom_import_column_map`` row + the import STAGED ->
  VALIDATED with its counts + audit + ``engineering.bom_import.validated``. A second run returns the same
  map (idempotent; one map per import, UNIQUE). A permanent read failure -> import FAILED with a stable
  code (``engineering.bom_import.failed``); a transient one that outlives the retries leaves the import
  STAGED (nothing written = compensation) and fails the job run only.
* a crashed console run (04.7): the next run of the same import first finishes its dry-run job runs that
  are RUNNING longer than the runner lease (``dxf_jobs.RUNNER_POLICY.lease``) FAILED ``RUN_STALE``, so the
  ``BOM_DRY_RUN_STALE`` monitoring warning clears (``ops.monitoring.bom_dry_run_health``). 04.8
  (REV-0471): a run is closed only if it is still RUNNING under its row lock (concurrent sweeps close it
  once), and the import's VALIDATED edge commits together with its job run SUCCEEDED - a slow run closed by
  a sweep meanwhile discards its result (import stays STAGED, ``failure_code`` ``RUN_STALE``, no error).

Decision (:func:`decide_column_map`): ``engineering.bom.approve`` (business approval, fresh MFA), never
the person who staged the import (``DECIDER_IS_PROPOSER``), a reason (3+ characters), ``If-Match`` row
version. CONFIRMED or REJECTED is final (DB triggers); audit +
``engineering.bom_column_map.confirmed|rejected``. There is no HTTP operation for it in the contract yet
(a contract item) - the engine function is the reviewed entry point.
"""

from __future__ import annotations

import hashlib
import re
import time
import uuid
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.documents.models import DocumentRevision
from platform_core.engine.context import Actor, RequestContext, db_now
from platform_core.engine.errors import AleekhanError, NotFound, StateTransitionNotAllowed
from platform_core.engine.state import StateMachine
from platform_core.engine.uow import NothingToDo, unit_of_work, unit_of_work_or_nothing
from platform_core.integration import imports as im
from platform_core.integration.models import BatchStatus, ImportBatch
from platform_core.jobs import service as jobs
from platform_core.jobs.models import JobRun, JobState
from platform_core.material.aliases import fold

from . import dxf, dxf_jobs, dxf_parse
from . import legacy_import as li
from .bom import APPROVE
from .bom_models import BomImport, BomImportColumnMap, BomImportState, ColumnMapStatus, MaterialRole
from .common import authorize, check_version, lock
from .phase04_common import edge4, not_same, reason4, record4, sha256_of
from .phase04_machines import MACHINES4
from .phase04_refusals import R4, refuse

SOURCE_CODE: Final = "legacy_bom_xlsx"
JOB_TYPE: Final = "bom_import_dry_run"
E_RUN_STALE: Final = "RUN_STALE"
READER_VERSION: Final = "bom_dry_run.v1"
IMPORT_RES: Final = "engineering.bom_import"
MAP_RES: Final = "engineering.bom_column_map"
HEADER_SCAN_ROWS: Final = 30
MAX_COLUMNS: Final = 100  # columns staged per row (TECHNICAL DEFAULT; the rest is counted)
MAX_UNMAPPED_CELLS: Final = 5000  # OpenAPI BomImport.unmapped_cells maxItems
MAX_RAW: Final = 500  # OpenAPI unmapped_cells[].raw maxLength
IMPORT_MACHINE: Final = MACHINES4[("engineering_bom_import", "state")]
MAP_MACHINE: Final = StateMachine(
    name="engineering_bom_import_column_map",
    states=frozenset(ColumnMapStatus.values),
    transitions={ColumnMapStatus.PROPOSED: frozenset({ColumnMapStatus.CONFIRMED, ColumnMapStatus.REJECTED})},
)
# listGH!B11:M11 header labels (handoff 05_06_prd_listgh/README_FA.md finding 3) -> proposed line field. Only
# labels the handoff names; a header is proposed only on an exact folded match, engineering confirms the map.
HEADER_HINTS: Final[Mapping[str, str]] = {
    "جنس آستر": "material_text",
    "قطعات برش چرم": "part_label",
    "لیست قطعات آستر": "part_label",
    "تعداد برش": "cut_qty_per_unit",
    "چاپ": "print_type",
    "توضیحات": "note",
}
_NUMBERED: Final = re.compile(r"^(?P<label>.*?)\s*(?P<n>\d{1,2})?$")


# ------------------------------------------------------------------------------------------------ reading
@dataclass(frozen=True)
class ProposedColumn:
    column: str
    header: str
    target: str | None
    role_code: str | None = None
    display_order: int | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "column": self.column,
            "header": self.header[:MAX_RAW],
            "target": self.target,
            "role_code": self.role_code,
            "display_order": self.display_order,
        }


@dataclass
class ReadResult:
    sheets: list[dict[str, Any]] = field(default_factory=list)
    rows: list[im.StagingInput] = field(default_factory=list)
    unmapped: list[dict[str, str]] = field(default_factory=list)
    rows_total: int = 0
    rows_mapped: int = 0
    counts: Counter[str] = field(default_factory=Counter)

    def add_unmapped(self, sheet: str, address: str, raw: Any) -> None:
        if len(self.unmapped) >= MAX_UNMAPPED_CELLS:
            self.counts["unmapped_cells_not_listed"] += 1
            return
        self.unmapped.append({"sheet": sheet[:100], "address": address[:16], "raw": _text(raw)[:MAX_RAW]})


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def role_labels() -> dict[str, str]:
    """Folded role label / display prefix -> role code (from the role catalogue, never a hard-coded list)."""
    out: dict[str, str] = {}
    for code, label, prefix in MaterialRole.objects.filter(status="ACTIVE").values_list(
        "code", "label_fa", "display_prefix_fa"
    ):
        for text in (label, prefix):
            if text and fold(text) not in out:
                out[fold(text)] = code
    return out


def propose(column: str, header: Any, roles: Mapping[str, str]) -> ProposedColumn:
    text = _text(header).strip()
    key = fold(text)
    if key in HEADER_HINTS_FOLDED:
        return ProposedColumn(column, text, HEADER_HINTS_FOLDED[key])
    m = _NUMBERED.match(key)
    if m is not None and m.group("label") in roles:
        n = m.group("n")
        return ProposedColumn(column, text, "role_material", roles[m.group("label")], int(n) if n else 1)
    return ProposedColumn(column, text, None)


HEADER_HINTS_FOLDED: Final[Mapping[str, str]] = {fold(k): v for k, v in HEADER_HINTS.items()}


def _header_row(rows: Sequence[tuple[int, tuple[Any, ...]]]) -> int | None:
    best, best_n = None, 1
    for r, values in rows:
        n = sum(1 for v in values[:MAX_COLUMNS] if isinstance(v, str) and v.strip())
        if n > best_n:
            best, best_n = r, n
    return best


def read_workbook(books: li.Workbooks, roles: Mapping[str, str]) -> ReadResult:
    out = ReadResult()
    for ws in books.values.worksheets:
        name = str(ws.title)
        all_rows = list(li.rows_of(ws, first_row=1))
        header_at = _header_row([(r, v) for r, v in all_rows if r <= HEADER_SCAN_ROWS])
        sheet: dict[str, Any] = {"sheet": name[:100], "header_row": header_at, "columns": []}
        out.sheets.append(sheet)
        if header_at is None:
            out.counts["sheets_without_header"] += 1
        hdr_values: tuple[Any, ...] = dict(all_rows).get(header_at, ()) if header_at else ()
        cols: dict[int, ProposedColumn] = {}
        for i, v in enumerate(hdr_values[:MAX_COLUMNS]):
            if v is not None and _text(v).strip():
                cols[i] = propose(li.column_letter(i), v, roles)
        sheet["columns"] = [c.as_dict() for _i, c in sorted(cols.items())]
        mapped_idx = {i for i, c in cols.items() if c.target is not None}
        for r, values in all_rows:
            if header_at is not None and r == header_at:
                continue
            filled = [(i, v) for i, v in enumerate(values) if v is not None and _text(v) != ""]
            if not filled:
                continue
            if len(values) > MAX_COLUMNS and any(i >= MAX_COLUMNS for i, _v in filled):
                out.counts["cells_beyond_column_limit"] += sum(1 for i, _v in filled if i >= MAX_COLUMNS)
            filled = [(i, v) for i, v in filled if i < MAX_COLUMNS]
            if header_at is None or r < header_at:  # preamble (title, form code, ...) or no header at all
                for i, v in filled:
                    out.add_unmapped(name, f"{li.column_letter(i)}{r}", v)
                continue
            cells: dict[str, Any] = {}
            for i, v in filled:
                cell = li.cell_value(v)
                if cell is not None and isinstance(cell.get("v"), str) and len(cell["v"]) > MAX_RAW:
                    cell = {**cell, "v": cell["v"][:MAX_RAW], "cut": True}
                    out.counts["cells_cut_to_500"] += 1
                if cell is not None:
                    cells[li.column_letter(i)] = cell
                if i not in mapped_idx:
                    out.add_unmapped(name, f"{li.column_letter(i)}{r}", v)
            out.rows.append(im.StagingInput(row_number=r, sheet_name=name[:100], payload={"cells": cells}))
            out.rows_total += 1
            if any(i in mapped_idx for i, _v in filled):
                out.rows_mapped += 1
    out.counts["sheets"] = len(out.sheets)
    return out


# ------------------------------------------------------------------------------------------------ dry run
@dataclass(frozen=True)
class DryRunResult:
    bom_import_id: uuid.UUID
    state: str
    column_map_id: uuid.UUID | None
    batch_id: uuid.UUID | None
    already: bool
    failure_code: str
    counts: Mapping[str, int]


def _system() -> RequestContext:
    return RequestContext(Actor.system(), request_id=uuid.uuid4())


def _result(imp: BomImport, *, already: bool, counts: Mapping[str, int] | None = None) -> DryRunResult:
    cmap = BomImportColumnMap.objects.filter(bom_import=imp).first()
    return DryRunResult(
        imp.pk,
        imp.state,
        cmap.pk if cmap else None,
        cmap.import_batch_id if cmap else None,
        already,
        imp.failure_code,
        dict(counts or {"rows_total": imp.rows_total, "rows_mapped": imp.rows_mapped}),
    )


class _Permanent(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _fail(imp_id: uuid.UUID, code: str) -> BomImport:
    with unit_of_work(_system()) as uow:
        imp = lock(BomImport, imp_id)
        if imp.state != BomImportState.STAGED:
            return imp
        edge4(IMPORT_MACHINE, imp.state, BomImportState.FAILED, field="state")
        BomImport.objects.filter(pk=imp.pk).update(state=BomImportState.FAILED, failure_code=code)
        imp.refresh_from_db()
        record4(
            uow,
            resource=IMPORT_RES,
            verb="dry_run_failed",
            event="failed",
            obj=imp,
            payload={"id": str(imp.pk), "state": imp.state, "failure_code": code},
            before={"state": BomImportState.STAGED},
            after={"state": imp.state, "failure_code": code},
            scope={"decision": "DEC-031", "job_type": JOB_TYPE},
        )
    return imp


def _stage(data: bytes, original_name: str, rows: list[im.StagingInput]) -> uuid.UUID:
    ctx = _system()
    batch = im.receive_file(ctx, source_code=SOURCE_CODE, content=data, original_name=original_name).batch
    try:
        if batch.status == BatchStatus.RECEIVED:
            batch = im.stage_rows(ctx, batch.id, rows)
        if batch.status == BatchStatus.STAGED:
            batch = im.validate_batch(ctx, batch.id)
    except StateTransitionNotAllowed:  # 04.8: a concurrent dry run of the same bytes staged it first
        batch = ImportBatch.objects.get(pk=batch.id)
    if batch.status != BatchStatus.VALIDATED:  # REJECTED by a person: never reused
        raise _Permanent("BATCH_CLOSED")
    return batch.id


def _finish_stale_runs(imp_id: uuid.UUID, policy: dxf_jobs.RunnerPolicy) -> int:
    """Finish FAILED ``RUN_STALE`` the dry-run job runs of this import that are RUNNING longer than the lease
    (the console process died mid-read; nothing of that run was recorded). Returns how many this call closed.

    04.8 / REV-0471: each candidate is closed by :func:`jobs.finish_stale`, which re-checks RUNNING + age
    under the row lock and skips a row locked by its own finisher - two concurrent sweeps close a run once and
    neither fails; a slow healthy run that is closed here discards its own result (see :func:`_record`)."""
    cutoff = db_now() - policy.lease
    stale = JobRun.objects.filter(
        job_type_id=JOB_TYPE,
        task_key__startswith=f"{JOB_TYPE}:{imp_id}:",
        state=JobState.RUNNING,
        started_at__lt=cutoff,
    ).values_list("pk", flat=True)
    closed = [
        jobs.finish_stale(run_id, started_before=cutoff, error_code=E_RUN_STALE) for run_id in list(stale)
    ]
    return sum(closed)


def dry_run_bom_import(
    bom_import_id: uuid.UUID,
    *,
    loader: dxf.Loader | None = None,
    policy: dxf_jobs.RunnerPolicy = dxf_jobs.RUNNER_POLICY,
    sleep: Callable[[float], None] = time.sleep,
    password: str | None = None,
) -> DryRunResult:
    imp = BomImport.objects.filter(pk=bom_import_id).first()
    if imp is None:
        raise NotFound()
    if imp.state != BomImportState.STAGED:  # VALIDATED: the same map again; APPLIED / FAILED: final
        return _result(imp, already=True)
    _finish_stale_runs(imp.pk, policy)
    job = jobs.enqueue(_system(), job_type=JOB_TYPE, task_key=f"{JOB_TYPE}:{imp.pk}:{uuid.uuid4().hex[:12]}")
    jobs.start(job.pk, worker_task_id=f"bom-dry-run:{uuid.uuid4().hex[:12]}")
    retries: dict[str, int] = {}
    try:
        rev = DocumentRevision.objects.get(pk=imp.document_revision_id)
        try:
            data = dxf_jobs.retrying(loader or dxf.stored_bytes, policy, sleep, retries)(rev)
        except dxf_parse.DxfParseError:
            raise _Permanent("SOURCE_UNAVAILABLE") from None
        if hashlib.sha256(data).hexdigest() != imp.source_sha256:
            raise _Permanent("SOURCE_HASH_MISMATCH")
        try:
            books = li.open_workbooks(data, password=password, with_formulas=False)
        except AleekhanError as exc:
            raise _Permanent(
                exc.errors[0].code if getattr(exc, "errors", None) else "WORKBOOK_UNREADABLE"
            ) from None
        try:
            read = read_workbook(books, role_labels())
        finally:
            books.close()
        batch_id = _stage(data, rev.original_name or "bom.xlsx", read.rows)
        return _record(imp.pk, job.pk, batch_id, read)
    except _Permanent as exc:
        _fail(imp.pk, exc.code)
        jobs.finish_if_open(job.pk, ok=False, error_code=exc.code)
        return _result(BomImport.objects.get(pk=imp.pk), already=False)
    except Exception:  # transient I/O beyond the retries or a bug: nothing written, the import stays STAGED
        jobs.finish_if_open(job.pk, ok=False, error_code="JOB_FAILED")
        raise


def _record(imp_id: uuid.UUID, job_id: uuid.UUID, batch_id: uuid.UUID, read: ReadResult) -> DryRunResult:
    """STAGED -> VALIDATED **and** the job run SUCCEEDED in one unit of work (04.8 / REV-0471): a run that a
    sweep already closed (it outlived the lease) rolls the whole recording back - the import stays STAGED, the
    job stays FAILED ``RUN_STALE`` and the run returns without an error (``failure_code`` ``RUN_STALE``); the
    operator's next dry run records it. So a VALIDATED import always has a SUCCEEDED dry-run job."""
    proposal = {"reader_version": READER_VERSION, "sheets": read.sheets}
    fingerprint = sha256_of(
        [
            [s["sheet"], s["header_row"], [(c["column"], fold(c["header"])) for c in s["columns"]]]
            for s in read.sheets
        ]
    )
    counts = {
        "rows_total": read.rows_total,
        "rows_mapped": read.rows_mapped,
        "rows_unmapped": read.rows_total - read.rows_mapped,
        "unmapped_cells": len(read.unmapped),
        "columns_proposed": sum(1 for s in read.sheets for c in s["columns"] if c["target"] is not None),
        "columns_unmapped": sum(1 for s in read.sheets for c in s["columns"] if c["target"] is None),
        **dict(read.counts),
    }
    with unit_of_work_or_nothing(_system()) as uow:
        imp = lock(BomImport, imp_id)
        if imp.state != BomImportState.STAGED:  # a concurrent run won: nothing to record
            raise NothingToDo()
        edge4(IMPORT_MACHINE, imp.state, BomImportState.VALIDATED, field="state")
        cmap = BomImportColumnMap.objects.create(
            bom_import_id=imp.pk,
            import_batch_id=batch_id,
            reader_version=READER_VERSION,
            header_fingerprint=fingerprint,
            proposed_map=proposal,
        )
        BomImport.objects.filter(pk=imp.pk).update(
            state=BomImportState.VALIDATED,
            rows_total=read.rows_total,
            rows_mapped=read.rows_mapped,
            rows_unmapped=read.rows_total - read.rows_mapped,
            unmapped_cells=read.unmapped,
        )
        imp.refresh_from_db()
        record4(
            uow,
            resource=IMPORT_RES,
            verb="dry_run",
            event="validated",
            obj=imp,
            payload={"id": str(imp.pk), "state": imp.state, "column_map_id": str(cmap.pk)},
            before={"state": BomImportState.STAGED},
            after={"state": imp.state, "counts": dict(sorted(counts.items()))},
            scope={"decision": "DEC-031", "batch_id": str(batch_id), "reader": READER_VERSION},
        )
        if jobs.finish_if_open(job_id, ok=True) is None:  # swept RUN_STALE meanwhile: discard (rolls back)
            raise NothingToDo()
        return DryRunResult(imp.pk, imp.state, cmap.pk, batch_id, False, "", counts)
    cur = BomImport.objects.get(pk=imp_id)
    if cur.state == BomImportState.STAGED:  # this run was swept: the import stays STAGED, no error
        return DryRunResult(cur.pk, cur.state, None, batch_id, False, E_RUN_STALE, counts)
    jobs.finish_if_open(job_id, ok=True)  # the concurrent winner recorded the same map
    return _result(cur, already=True)


# ----------------------------------------------------------------------------------------------- decision
def decide_column_map(
    caller: Caller,
    column_map_id: uuid.UUID,
    *,
    expected_version: int,
    decision: str,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> BomImportColumnMap:
    """Engineering confirms or rejects the proposed map (DEC-031 (a)). Never applies anything."""
    authorize(caller, APPROVE)
    if decision not in (ColumnMapStatus.CONFIRMED, ColumnMapStatus.REJECTED):
        refuse(R4.INVALID, field="decision", detail="CONFIRMED or REJECTED")
    note = reason4(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        cmap = lock(BomImportColumnMap, column_map_id)
        check_version(cmap, expected_version)
        imp = BomImport.objects.get(pk=cmap.bom_import_id)
        not_same(caller, imp.created_by_id, R4.DECIDER_IS_PROPOSER, field="column_map_id")
        edge4(MAP_MACHINE, cmap.status, decision)
        BomImportColumnMap.objects.filter(pk=cmap.pk).update(
            status=decision,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            decision_reason=note,
            updated_by_id=caller.user_id,
        )
        cmap.refresh_from_db()
        record4(
            uow,
            resource=MAP_RES,
            verb="decide",
            event=decision.lower(),
            obj=cmap,
            payload={"id": str(cmap.pk), "bom_import_id": str(imp.pk), "status": cmap.status},
            before={"status": ColumnMapStatus.PROPOSED},
            after={"status": cmap.status, "header_fingerprint": cmap.header_fingerprint},
            reason=note,
            scope={"decision": "DEC-031", "apply": "closed"},
        )
    return cmap


__all__ = [
    "HEADER_HINTS",
    "JOB_TYPE",
    "DryRunResult",
    "decide_column_map",
    "dry_run_bom_import",
    "propose",
    "read_workbook",
]
