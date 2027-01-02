"""``/integration/import-profiles``, ``/integration/import-batches``, ``/warehouse/source-snapshots`` and
``/integration/reconciliations`` (PHASE_06 / 06.4, pages 43 / 44) over the 06.3 engine.

* Import profiles (DEC-100 (a), recommended option, not yet asked; P1): header mapping kept in the database,
  proposed by the data-integration officer, approved by another person (fresh MFA, ``APPROVER_IS_MAKER``).
* ``createImportBatch``: a CLEAN ``xlsx`` document revision (quarantined upload, SEC-03) whose SHA-256 equals
  ``expected_sha256``, imported against the profile's CURRENT APPROVED revision (``PROFILE_NOT_APPROVED``).
  The workbook is read as data only (no macro, no link, formulas never evaluated); the same file twice is the
  same batch and the same snapshot (WH-01, 200 instead of 201). Nothing is written to Rahkaran.
* ``listRawCells`` (DEC-101 (a) APPROVED, gate open, 06.8): ``offset`` >= 0, 1 <= ``limit`` <= 100
  (REV-0635).
* Snapshots: accounting is gated by DEC-016 (APPROVED (c), open); every list carries the stale banner
  (``banner``: as_of, FRESH / STALE / UNKNOWN, threshold and its basis - TECHNICAL_DEFAULT until the employer
  gives the allowed age - and flags such as SAME_AS_OF).
* Reconciliation (gated by DEC-015 / DEC-016, both APPROVED and open): differences only; never adjusts the
  ledger or Rahkaran; sign-off by another person than the creator with fresh MFA.
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.documents import storage
from platform_core.documents.models import DocumentRevision, StoredObject
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.integration import phase06_import as imp
from platform_core.integration import reconciliation as recon
from platform_core.integration.models import BatchStatus, ImportBatch, RowStatus, StagingRow
from platform_core.integration.phase06_models import (
    ErpReconciliation,
    FindingStatus,
    ImportProfile,
    ImportProfileRevision,
    ProfileRevisionStatus,
    ReconciliationFinding,
    ReconciliationStatus,
)
from platform_core.warehouse import snapshots as snap
from platform_core.warehouse.models import (
    SnapshotBalanceCheck,
    SnapshotLineMatch,
    SourceSnapshot,
    SourceSnapshotLine,
    SourceSnapshotStatus,
)
from platform_core.warehouse.refusals import R6, refuse

from ..phase01.common import NO_STORE, body_of, etag_response, if_match, query_choice, query_uuid
from ..phase02.common import object_or_404, scoped
from ..phase03.common import paginate_batch, stored, write
from . import serializers as S
from .common import NEWEST, Phase06View, expect_version

IMPORT_READ: Final = "integration.import.read"
UPLOAD: Final = imp.UPLOAD
PROFILE_MANAGE: Final = imp.PROFILE_MANAGE
PROFILE_APPROVE: Final = imp.PROFILE_APPROVE
RAW_READ: Final = imp.RAW_READ
SNAP_READ: Final = snap.READ
SNAP_ACCOUNT: Final = snap.ACCOUNT
RECON_READ: Final = "integration.reconciliation.read"
RECON_MANAGE: Final = recon.MANAGE
RECON_SIGNOFF: Final = recon.SIGNOFF
XLSX: Final = "xlsx"


def load_document_bytes(rev: DocumentRevision) -> bytes:
    """The bytes of a CLEAN document revision from the encrypted store (read only)."""
    obj = StoredObject.objects.filter(pk=rev.stored_object_id).first()
    if obj is None or obj.bytes_purged_at is not None:
        refuse(
            R6.WORKBOOK_UNREADABLE, field="document_revision_id", detail="the file bytes are not available"
        )
    return storage.read(obj.storage_key, key_ref=obj.key_ref)


# =============================================================================================== profiles
class ImportProfilesView(Phase06View):
    required_action = IMPORT_READ
    write_action = PROFILE_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, ImportProfile.objects.select_related("source"))
        source = request.query_params.get("source_code")
        if source is not None:
            qs = qs.filter(source__code=source[:64])
        return paginate_batch(request, self, qs, S.rows_of(S.import_profile), ordering=("code", "id"))

    def post(self, request: Request) -> Response:
        data = body_of(request, "ImportProfileCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            p = imp.create_import_profile(
                caller, code=data["code"], name_fa=data["name_fa"], target=data["target"], request_id=rid
            )
            p = ImportProfile.objects.select_related("source").get(pk=p.pk)
            return stored(201, S.import_profile(p, with_revisions=True), p.row_version)

        return write(self, run)


class ImportProfileView(Phase06View):
    required_action = IMPORT_READ

    def get(self, request: Request, import_profile_id: uuid.UUID) -> Response:
        p = object_or_404(self, ImportProfile.objects.select_related("source"), import_profile_id)
        return etag_response(S.import_profile(p, with_revisions=True), p.row_version)


class ImportProfileRevisionsView(Phase06View):
    required_action = PROFILE_MANAGE

    def post(self, request: Request, import_profile_id: uuid.UUID) -> Response:
        data = body_of(request, "ImportProfileRevisionCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            r = imp.propose_profile_revision(
                caller,
                import_profile_id,
                sheet_name=data["sheet_name"],
                header_row=data["header_row"],
                header_mappings=data["header_mappings"],
                unit_declarations=data["unit_declarations"],
                change_reason=data["change_reason"],
                request_id=rid,
            )
            return stored(201, S.import_profile_revision(r), r.row_version)

        return write(self, run)


class ApproveImportProfileRevisionView(Phase06View):
    required_action = PROFILE_APPROVE

    def post(self, request: Request, import_profile_revision_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "OptionalNoteRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            if not ImportProfileRevision.objects.filter(pk=import_profile_revision_id).exists():
                raise NotFound()
            r = imp.decide_profile_revision(
                caller,
                import_profile_revision_id,
                approve=True,
                expected_version=expected,
                reason=data.get("note", ""),
                request_id=rid,
            )
            return stored(200, S.import_profile_revision(r), r.row_version)

        return write(self, run)


# =============================================================================================== batches
def _batch(view: Phase06View, batch_id: uuid.UUID) -> ImportBatch:
    return object_or_404(view, ImportBatch.objects.select_related("source"), batch_id)


class ImportBatchesView(Phase06View):
    required_action = IMPORT_READ
    write_action = UPLOAD

    def get(self, request: Request) -> Response:
        qs = scoped(
            self, ImportBatch.objects.select_related("source").filter(source__code=imp.RAHKARAN_SOURCE)
        )
        source = request.query_params.get("source_code")
        if source is not None:
            qs = qs.filter(source__code=source[:64])
        status = query_choice(request, "status", BatchStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.import_batches, ordering=("-received_at", "-id"))

    def post(self, request: Request) -> Response:
        data = body_of(request, "ImportBatchCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            rev = (
                ImportProfileRevision.objects.select_related("profile")
                .filter(pk=data["import_profile_revision_id"])
                .first()
            )
            if rev is None:
                raise NotFound()
            if rev.status != ProfileRevisionStatus.APPROVED or rev.profile.current_revision_id != rev.pk:
                refuse(R6.PROFILE_NOT_APPROVED, field="import_profile_revision_id")
            doc = DocumentRevision.objects.filter(pk=data["document_revision_id"]).first()
            if doc is None:
                raise NotFound()
            if doc.scan_status != "CLEAN" or doc.upload_type_id != XLSX:
                refuse(R6.INVALID, field="document_revision_id", detail="a CLEAN xlsx document revision")
            if doc.sha256 != data["expected_sha256"]:
                refuse(R6.INVALID, field="expected_sha256", detail="the file is not the expected one")
            res = imp.import_stock_workbook_with_retry(  # 06.6: retries + backoff on transient failures
                caller,
                rev.profile_id,
                content=load_document_bytes(doc),
                original_name=doc.original_name,
                source_as_of=data.get("source_as_of"),
                request_id=rid,
            ).result
            b = ImportBatch.objects.select_related("source").get(pk=res.batch.pk)
            return stored(201 if res.created else 200, S.import_batch(b), b.row_version)

        # 06.7 REV-0661: the give-up record of the retries is written after the request transaction rolled
        # back (its own unit of work), so the 503 leaves exactly one committed FAILED audit + import_failed
        with imp.import_failure_survives():
            return write(self, run)


class ImportBatchView(Phase06View):
    required_action = IMPORT_READ

    def get(self, request: Request, import_batch_id: uuid.UUID) -> Response:
        b = _batch(self, import_batch_id)
        return etag_response(S.import_batch(b), b.row_version)


class ImportFindingsView(Phase06View):
    required_action = IMPORT_READ

    def get(self, request: Request, import_batch_id: uuid.UUID) -> Response:
        b = _batch(self, import_batch_id)
        return Response({"items": S.import_findings(b)[:100]}, headers=NO_STORE)


class StagingRowsView(Phase06View):
    required_action = IMPORT_READ

    def get(self, request: Request, import_batch_id: uuid.UUID) -> Response:
        b = _batch(self, import_batch_id)
        qs = StagingRow.objects.filter(batch=b)
        status = query_choice(request, "status", RowStatus.values)
        if status:
            qs = qs.filter(validation_status=status)
        return paginate_batch(request, self, qs, S.rows_of(S.staging_row), ordering=("row_number", "id"))


class RawCellsView(Phase06View):
    """Field-level permission ``integration.raw_cell.read`` (formula text); DEC-101 gate first (engine)."""

    required_action = RAW_READ

    def get(self, request: Request, import_batch_id: uuid.UUID) -> Response:
        caller = self.in_scope()
        offset = _int_or_raw(request.query_params.get("offset"), 0)
        limit = _int_or_raw(request.query_params.get("limit"), imp.RAW_CELLS_MAX_LIMIT)
        cells = imp.raw_cells(caller, import_batch_id, limit=limit, offset=offset)  # type: ignore[arg-type]
        assert isinstance(offset, int) and isinstance(limit, int)
        body = {
            "items": cells,
            "offset": offset,
            "limit": limit,
            "next_offset": offset + limit if len(cells) == limit else None,
        }
        return Response(body, headers=NO_STORE)


def _int_or_raw(raw: str | None, default: int) -> int | str:
    """An integer of the query; anything else is handed to the engine as text (400 INVALID after its gate)."""
    if raw is None:
        return default
    try:
        return int(raw) if len(raw) <= 9 else raw
    except ValueError:
        return raw


class RejectImportBatchView(Phase06View):
    required_action = UPLOAD

    def post(self, request: Request, import_batch_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ReasonRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            expect_version(ImportBatch, import_batch_id, expected)
            imp.reject_import_batch(caller, import_batch_id, reason=data["reason"], request_id=rid)
            b = ImportBatch.objects.select_related("source").get(pk=import_batch_id)
            return stored(200, S.import_batch(b), b.row_version)

        return write(self, run)


# =============================================================================================== snapshots
def _snapshots() -> Any:
    return SourceSnapshot.objects.select_related("source", "import_batch")


class SourceSnapshotsView(Phase06View):
    required_action = SNAP_READ

    def get(self, request: Request) -> Response:
        qs = scoped(self, _snapshots())
        status = query_choice(request, "status", SourceSnapshotStatus.values)
        if status:
            qs = qs.filter(status=status)
        now = db_now()
        response = paginate_batch(
            request, self, qs, lambda page: [S.source_snapshot(s, now=now) for s in page], ordering=NEWEST
        )
        response.data["banner"] = S.banner(snap.snapshot_status(self.caller()))
        return response


class SourceSnapshotView(Phase06View):
    required_action = SNAP_READ

    def get(self, request: Request, source_snapshot_id: uuid.UUID) -> Response:
        s = object_or_404(self, _snapshots(), source_snapshot_id)
        return etag_response(S.source_snapshot(s, now=db_now()), s.row_version)


class SourceSnapshotLinesView(Phase06View):
    required_action = SNAP_READ

    def get(self, request: Request, source_snapshot_id: uuid.UUID) -> Response:
        s = object_or_404(self, SourceSnapshot.objects.all(), source_snapshot_id)
        qs = SourceSnapshotLine.objects.filter(snapshot=s)
        material = query_uuid(request, "material_id")
        if material is not None:
            qs = qs.filter(material_id=material)
        match = query_choice(request, "match_status", SnapshotLineMatch.values)
        if match:
            qs = qs.filter(match_status=match)
        check = query_choice(request, "balance_check", SnapshotBalanceCheck.values)
        if check:
            qs = qs.filter(balance_check=check)
        return paginate_batch(request, self, qs, S.rows_of(S.snapshot_line), ordering=("created_at", "id"))


class AccountSourceSnapshotView(Phase06View):
    required_action = SNAP_ACCOUNT

    def post(self, request: Request, source_snapshot_id: uuid.UUID) -> Response:
        expected = if_match(self)

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            s = snap.account_snapshot(caller, source_snapshot_id, expected_version=expected, request_id=rid)
            s = _snapshots().get(pk=s.pk)
            return stored(200, S.source_snapshot(s, now=db_now()), s.row_version)

        return write(self, run)


class RejectSourceSnapshotView(Phase06View):
    required_action = SNAP_ACCOUNT

    def post(self, request: Request, source_snapshot_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ReasonRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            s = snap.reject_snapshot(
                caller, source_snapshot_id, expected_version=expected, reason=data["reason"], request_id=rid
            )
            s = _snapshots().get(pk=s.pk)
            return stored(200, S.source_snapshot(s, now=db_now()), s.row_version)

        return write(self, run)


# =========================================================================================== reconciliation
def _recons() -> Any:
    return ErpReconciliation.objects.select_related("source_snapshot")


class ReconciliationsView(Phase06View):
    required_action = RECON_READ
    write_action = RECON_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, _recons())
        status = query_choice(request, "status", ReconciliationStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.reconciliations, ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "ReconciliationCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            r = recon.create_reconciliation(caller, data["source_snapshot_id"], request_id=rid)
            r = _recons().get(pk=r.pk)
            return stored(201, S.reconciliation(r), r.row_version)

        return write(self, run)


class ReconciliationView(Phase06View):
    required_action = RECON_READ

    def get(self, request: Request, reconciliation_id: uuid.UUID) -> Response:
        r = object_or_404(self, _recons(), reconciliation_id)
        return etag_response(S.reconciliation(r), r.row_version)


class ReconciliationFindingsView(Phase06View):
    required_action = RECON_READ

    def get(self, request: Request, reconciliation_id: uuid.UUID) -> Response:
        r = object_or_404(self, ErpReconciliation.objects.all(), reconciliation_id)
        qs = ReconciliationFinding.objects.filter(reconciliation=r)
        status = query_choice(request, "status", FindingStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.rows_of(S.finding), ordering=("created_at", "id"))


class DecideFindingView(Phase06View):
    required_action = RECON_MANAGE

    def post(self, request: Request, reconciliation_finding_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "FindingDecisionRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            if not ReconciliationFinding.objects.filter(pk=reconciliation_finding_id).exists():
                raise NotFound()
            f = recon.decide_finding(
                caller,
                reconciliation_finding_id,
                resolution_type=data["resolution_type"],
                note=data["note"],
                expected_version=expected,
                request_id=rid,
            )
            return stored(200, S.finding(f), f.row_version)

        return write(self, run)


class SignOffReconciliationView(Phase06View):
    required_action = RECON_SIGNOFF

    def post(self, request: Request, reconciliation_id: uuid.UUID) -> Response:
        expected = if_match(self)

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            if not ErpReconciliation.objects.filter(pk=reconciliation_id).exists():
                raise NotFound()
            r = recon.sign_off(caller, reconciliation_id, expected_version=expected, request_id=rid)
            r = _recons().get(pk=r.pk)
            return stored(200, S.reconciliation(r), r.row_version)

        return write(self, run)
