"""Files of a quality record (REV-1280): who may open the record opens its files, and no
other file. The quality roles hold no right on the documents module.

A file belongs to a record in one of two ways:

* **attached**: evidence of the case, the inspection, the release record, the hold or the reversal of a
  decision, or the consent file that the permit names;
* **declared**: whoever registered the document named the record as its owner entity (:data:`OWNER_TYPE`).
  That is how an inspector, who cannot browse documents, gets the file that he attaches. Since DEC-169 he
  brings it himself (``uploads``). The owner entity of a document never changes afterwards (PHASE_01).

Always: scan CLEAN, sensitivity S1 or S2 (:data:`SENSITIVITIES`); an S3 file is "not found" also when it is
attached. A download is audited by the document service like every other one. Nothing in
``documents/service.py`` was changed for this."""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db import models
from django.db.models import Q

from platform_core.authz.policy import Caller
from platform_core.documents import service as documents
from platform_core.documents import storage
from platform_core.documents.models import DocumentRevision
from platform_core.engine.errors import FileNotReleased, NotFound

from .. import inputs
from ..lot_models import QualityLotEvidence
from ..models import QualityNcrEvidence
from ..product_models import QualityProductEvidence
from .reads import get_record

SENSITIVITIES: Final = ("S1", "S2")
# kind of record (services.reads) -> owner entity type of a document
OWNER_TYPE: Final = {
    "ncr": inputs.CASE,
    "deviation_permit": inputs.PERMIT,
    "inspection": "quality_inspection",
    "lot_inspection": "quality_lot_inspection",
    "disposition": "quality_disposition",
    "release_record": "quality_release_record",
    "product_hold": "quality_product_hold",
}


def _attached(kind: str, record: Any) -> Q:
    if kind == "ncr":
        return Q(pk__in=QualityNcrEvidence.objects.filter(ncr=record).values("document_revision_id"))
    if kind != "deviation_permit":
        return Q(pk__in=_product_files(kind, record.pk).values("document_revision_id"))
    return Q(pk=record.customer_consent_document_revision_id)


def _product_files(kind: str, record_id: Any) -> models.QuerySet[Any]:
    """Files of an inspection include those of its defects."""
    if kind == "lot_inspection":
        return QualityLotEvidence.objects.filter(inspection_id=record_id)
    if kind == "disposition":  # a decision has no files of its own, its reversal has
        return QualityProductEvidence.objects.filter(disposition_reversal__disposition_id=record_id)
    of = Q(**{f"{kind}_id": record_id})
    if kind == "inspection":
        of |= Q(inspection_defect__inspection_id=record_id)
    return QualityProductEvidence.objects.filter(of)


def files(caller: Caller, kind: str, record_id: Any) -> models.QuerySet[DocumentRevision]:
    """The files of one record, for whoever may read that record (403 / 404 as the record itself)."""
    record = get_record(caller, kind, record_id)
    declared = Q(document__owner_entity_type=OWNER_TYPE[kind], document__owner_entity_id=str(record.pk))
    return DocumentRevision.objects.select_related("document", "stored_object").filter(
        _attached(kind, record) | declared, scan_status="CLEAN", document__sensitivity__in=SENSITIVITIES
    )


def listed(caller: Caller, kind: str, record_id: Any) -> models.QuerySet[DocumentRevision]:
    """:func:`files`, and his own uploads for this record that the scan has not passed yet or has refused: he
    sees how far they are and can neither open nor attach them."""
    record = get_record(caller, kind, record_id)
    his = DocumentRevision.objects.filter(
        document__owner_entity_type=OWNER_TYPE[kind],
        document__owner_entity_id=str(record.pk),
        uploaded_by_id=caller.user_id,
        scan_status__in=("QUARANTINED", "SCANNING", "REJECTED"),
    )
    passed = files(caller, kind, record_id)
    both = Q(pk__in=passed.values("pk")) | Q(pk__in=his.values("pk"))
    return DocumentRevision.objects.select_related("document", "stored_object").filter(both)


def attached_ids(kind: str, record_id: Any) -> set[uuid.UUID]:
    """Which of them the record itself names; the rest is only declared."""
    if kind == "ncr":
        rows = QualityNcrEvidence.objects.filter(ncr_id=record_id)
        return set(rows.values_list("document_revision_id", flat=True))
    if kind != "deviation_permit":
        return set(_product_files(kind, record_id).values_list("document_revision_id", flat=True))
    from ..models import QualityDeviationPermit

    permits = QualityDeviationPermit.objects.filter(pk=record_id)
    found = permits.values_list("customer_consent_document_revision_id", flat=True)
    return {pk for pk in found if pk is not None}


def download(
    caller: Caller, kind: str, record_id: Any, revision_id: Any, *, request_id: uuid.UUID | None = None
) -> tuple[DocumentRevision, documents.DownloadFile]:
    """A file of exactly this record; any other file is 404, whether it exists or not."""
    rev = files(caller, kind, record_id).filter(pk=inputs.ident(revision_id, "document_revision_id")).first()
    if rev is None:
        raise NotFound()
    if rev.stored_object.bytes_purged_at is not None:
        raise FileNotReleased()
    data = storage.read(rev.stored_object.storage_key, key_ref=rev.stored_object.key_ref)
    documents.record_download(caller, rev, request_id=request_id)
    return rev, documents.DownloadFile(
        data=data,
        filename=rev.original_name,
        sha256=rev.sha256,
        headers=documents.download_headers(rev.original_name, len(data)),
    )
