"""DEC-169 (APPROVED (a), employer card 2027-01-02 07:19 UTC): inspectors and the quality manager bring files
themselves, only for their own quality records. Over HTTP with the roles of the product (matrix 8.1) and the
real document pipeline (encrypted synthetic bytes, quarantine, scan). Also here: what the hold page and the
list of lots say about quality (REV-1401, REV-1402). Synthetic data only."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.core.files.base import ContentFile
from django.db import transaction

from platform_core.devtools import phase08_factories as f8
from platform_core.devtools import phase08_lot_factories as lf
from platform_core.devtools.phase02_engine import holder
from platform_core.documents import scanner
from platform_core.documents import service as documents
from platform_core.documents.models import Document, DocumentRevision, StoredObject
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.quality import product_models as q
from platform_core.quality.models import QualityCapaAction
from platform_core.quality.services import inspections, lots

from . import openapi_contract as oc
from .phase01_api import body, code, get, idem, post, with_roles
from .phase08_product_world import Plant, receive, with_store
from .phase08_world import NOTE
from .test_api_phase01_flows import PDF
from .test_api_phase08_contract import OPS
from .test_api_phase08_flows import CONFLICT, MISSING, _written
from .test_api_phase08_products import INS, QCI, Desk, note, reason
from .test_phase08_lot_inspection import decide as lot_decide
from .test_phase08_lot_inspection import inspect as lot_inspect
from .test_phase08_lot_inspection import measure as lot_measure
from .test_phase08_lot_inspection import start as lot_start
from .test_phase08_lot_inspection import submit as lot_submit

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
NCR, PERMIT = "/quality/ncrs/{ncr_id}", "/quality/deviation-permits/{deviation_permit_id}"
DECISION = "/quality/dispositions/{qc_disposition_id}"
RECORD, HOLD = "/quality/release-records/{release_record_id}", "/quality/product-holds/{product_hold_id}"
LOTS, LOT = "/warehouse/lots", "/warehouse/lots/{material_lot_id}"
NOT_YOURS = (403, "ACCESS_DENIED", "RECORD_NOT_YOURS")
PNG = b"\x89PNG\r\n\x1a\n" + b"synthetic"
UPLOADS = {p for p, m, op in OPS if m == "post" and p.endswith("/files")}


@pytest.fixture
def d(settings: Any, tmp_path: Any) -> Desk:
    settings.ALEEKHAN_DOCUMENT_STORAGE_ROOT = str(tmp_path)
    return Desk()


def send(who: Any, tpl: str, pk: Any, name: str = "syn.pdf", data: bytes = PDF, **headers: Any) -> Any:
    path = f"{oc.BASE_PATH}{tpl}/files".replace(tpl[tpl.index("{") : tpl.index("}") + 1], str(pk))
    r = who.c.post(path, {"file": ContentFile(data, name)}, **(headers or idem()))
    oc.validate_response(f"{tpl}/files", "post", r)
    return r


def no(who: Any, tpl: str, pk: Any, want: tuple[int, str, str | None], **kw: Any) -> None:
    """Refused, and nothing is left: no document, no bytes, no quality audit row."""
    before = (_written(), Document.objects.count(), StoredObject.objects.count())
    r = send(who, tpl, pk, **kw)
    assert (r.status_code, code(r)) == want[:2], r.content
    if want[2] is not None:
        assert [e["code"] for e in body(r)["errors"]] == [want[2]]
    assert before == (_written(), Document.objects.count(), StoredObject.objects.count())


def scan(pk: str) -> None:
    documents.scan_revision(uuid.UUID(pk), scanner.FakeScannerForTests())


def brought(who: Any, tpl: str, pk: Any, **kw: Any) -> str:
    """Uploaded and passed by the scan."""
    r = send(who, tpl, pk, **kw)
    assert r.status_code == 202, r.content
    rev: str = body(r)["document_revision_id"]
    scan(rev)
    return rev


def _lot_draft(d: Desk) -> tuple[Any, Any, str]:
    lt, h = lf.quarantined()
    lf.material_standard(lt.material)
    made = d.qai.do("/quality/incoming-inspections", {"material_lot_id": str(lt.pk)})
    return lt, h, made["inspection_id"]


def _finish(d: Desk, pk: str) -> int:
    value = {"characteristic_no": 1, "sample_no": 1, "visual_result": "CONFORMING"}
    at = int(d.qai.send(f"{INS}/measurements", pk, value, None, "post")["ETag"].strip('"'))
    done = d.qai.do(f"{INS}/submit", {"inspected_quantity_text": "1", **note}, pk, at)
    return int(done["row_version"])


# -------------------------------------------------------------------------------- the way of a file
def test_an_inspector_brings_a_photo_and_attaches_it_once_the_scan_has_passed(d: Desk) -> None:
    _lt, _h, pk = _lot_draft(d)
    key = idem()
    r = send(d.qai, INS, pk, "syn photo.png", PNG, **key)
    assert r.status_code == 202, r.content
    line = body(r)
    rev = line["document_revision_id"]
    assert (line["scan_status"], line["attached"], line["original_name"]) == (
        "QUARANTINED",
        False,
        "syn photo.png",
    )

    # the same key: the same answer and no second document; another file under it is refused
    made = Document.objects.count(), StoredObject.objects.count()
    again = send(d.qai, INS, pk, "syn photo.png", PNG, **key)
    assert (again.status_code, body(again)) == (202, line) and again["Idempotent-Replayed"] == "true"
    other = send(d.qai, INS, pk, "syn photo.png", PNG + b"2", **key)
    assert (other.status_code, code(other)) == (422, "IDEMPOTENCY_KEY_REUSED")
    assert made == (Document.objects.count(), StoredObject.objects.count())

    # before the scan only he sees it, and nobody opens or attaches it
    content = f"{INS}/files/{{document_revision_id}}/content"
    path = content.replace("{inspection_id}", pk).replace("{document_revision_id}", rev)
    attach = {"evidence_document_revision_ids": [rev], "note": NOTE}
    assert [f["scan_status"] for f in d.qai.get(f"{INS}/files", pk)["items"]] == ["QUARANTINED"]
    assert d.qm.get(f"{INS}/files", pk)["items"] == []
    assert get(d.qai.c, path).status_code == 404
    d.qai.no(f"{INS}/attach-evidence", attach, (409, "FILE_NOT_RELEASED", "EVIDENCE_NOT_CLEAN"), pk, 1)

    scan(rev)
    d.qai.do(f"{INS}/attach-evidence", attach, pk, 1)
    listed = d.qm.get(f"{INS}/files", pk)["items"]
    assert [(f["document_revision_id"], f["attached"], f["scan_status"]) for f in listed] == [
        (rev, True, "CLEAN")
    ]
    assert get(d.qm.c, path).content == PNG

    doc = Document.objects.get(pk=line["document_id"])
    assert (doc.owner_entity_type, doc.owner_entity_id) == ("quality_lot_inspection", pk)
    assert (doc.sensitivity, doc.document_type) == ("S2", "quality_evidence")
    row = AuditEvent.objects.get(action="quality.evidence.upload")
    assert (row.actor_id, row.resource_id) == (d.lots_by.pk, pk)
    assert AuditEvent.objects.filter(action="platform.document.create", resource_id=str(doc.pk)).exists()
    for event in (*AuditEvent.objects.all(), *OutboxEvent.objects.all()):  # no name of a file
        assert "syn photo" not in str(vars(event)), event


def test_a_file_that_the_scan_refuses_says_so_to_its_owner_only(d: Desk) -> None:
    _lt, _h, pk = _lot_draft(d)
    scan(body(send(d.qai, INS, pk, data=PDF + scanner.EICAR_MARKER))["document_revision_id"])
    assert [f["scan_status"] for f in d.qai.get(f"{INS}/files", pk)["items"]] == ["REJECTED"]
    assert d.qm.get(f"{INS}/files", pk)["items"] == []


def test_the_limits_are_those_of_the_documents_module(d: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    _lt, _h, pk = _lot_draft(d)
    no(d.qai, INS, pk, (415, "FILE_TYPE_NOT_ALLOWED", "TYPE_NOT_ALLOWED"), name="syn.exe")
    no(d.qai, INS, pk, (415, "FILE_TYPE_NOT_ALLOWED", "MAGIC_MISMATCH"), name="syn.png")
    monkeypatch.setattr("platform_core.api.phase08.common.effective_int", lambda _key: 3)
    no(d.qai, INS, pk, (413, "PAYLOAD_TOO_LARGE", None))
    url = f"{oc.BASE_PATH}{INS}/files".replace("{inspection_id}", pk)
    for form, want in (
        ({}, "REQUIRED"),
        ({"file": ContentFile(PDF, "a.pdf"), "title": "x"}, "UNKNOWN_FIELD"),
    ):
        r = d.qai.c.post(url, form, **idem())
        assert r.status_code == 400 and [e["code"] for e in body(r)["errors"]] == [want]


# -------------------------------------------------------------------------------- whose record
def test_a_lot_inspection_takes_files_of_its_inspector_then_of_who_decides_then_of_nobody(d: Desk) -> None:
    _lt, h, pk = _lot_draft(d)
    colleague = type(d.qai)(holder("qa_inspector"))
    no(colleague, INS, pk, NOT_YOURS)  # the same role, the record of another person
    no(d.qci, INS, pk, (403, "ACCESS_DENIED", None))  # he inspects products (REV-1370)
    no(d.qm, INS, pk, NOT_YOURS)  # nothing to decide yet
    for outsider in (d.sales, d.store, d.nobody):
        no(outsider, INS, pk, (403, "ACCESS_DENIED", None))
    brought(d.qai, INS, pk)
    at = _finish(d, pk)
    no(d.qai, INS, pk, (*CONFLICT, "INSPECTION_NOT_DRAFT"))  # frozen with the submission
    no(colleague, INS, pk, NOT_YOURS)
    brought(d.qm, INS, pk)
    say = {"disposition": "RELEASE", "quality_hold_id": str(h.pk), "quality_hold_row_version": h.row_version}
    d.qm.do(f"{INS}/decide-incoming", {**say, **note}, pk, at)
    for who in (d.qm, d.qm2, d.qai):  # decided
        no(who, INS, pk, (*CONFLICT, "INSPECTION_NOT_DRAFT"))
    no(d.qai, INS, uuid.uuid4(), MISSING)


def test_a_product_inspection_a_decision_a_release_and_a_hold(d: Desk) -> None:
    plant = Plant(d.w)
    assert plant.g.spec is not None
    made = d.qci.do("/quality/product-inspections", {
        "qc_submission_id": str(plant.g.submission(2).pk), "spec_revision_id": str(plant.g.spec.pk)
    })  # fmt: skip
    pk = made["inspection_id"]
    brought(d.qci, INS, pk)
    no(type(d.qci)(holder(QCI)), INS, pk, NOT_YOURS)
    d.qci.do(f"{INS}/cancel", reason, pk, 1)
    no(d.qci, INS, pk, (*CONFLICT, "INSPECTION_NOT_DRAFT"))

    # the two that need a file: no second department any more (REV-1371)
    one, two = plant.released(3), plant.released(4)
    assert one.disposition is not None
    for tpl, record in ((DECISION, one.disposition_id), (RECORD, two.pk)):
        no(d.qci, tpl, record, NOT_YOURS)
    own = plant.decide(plant.inspect(plant.g.submission(2), by=d.both), ("RELEASED", "UNDECIDED", 2, "A+"))
    no(d.doubled, DECISION, own.pk, NOT_YOURS)  # DEC-143: he inspected these goods, so he never decides
    no(d.doubled, RECORD, q.QualityReleaseRecord.objects.get(disposition=own).pk, NOT_YOURS)
    file, other = brought(d.qm, DECISION, one.disposition_id), brought(d.qm, RECORD, two.pk)
    field = "evidence_document_revision_ids"
    at = one.disposition.inspection.row_version
    r = d.qm.send(f"{DECISION}/reverse", one.disposition_id, {**reason, field: [file]}, at, "post")
    assert r.status_code == 200, r.content
    no(d.qm, DECISION, one.disposition_id, (*CONFLICT, "DISPOSITION_ALREADY_REVERSED"))
    new = {
        "replacements": [{"grade_id": str(plant.g.grades["A+"].pk), "quantity": 4}],
        **reason,
        field: [other],
    }
    r = d.qm.send(f"{RECORD}/correct", two.pk, new, two.row_version, "post")
    assert r.status_code == 200, r.content
    no(d.qm, RECORD, two.pk, (*CONFLICT, "RELEASE_RECORD_WITHDRAWN"))

    three = plant.released(3)
    hold = d.qci.do("/quality/product-holds", {"release_record_id": str(three.pk), **reason})
    brought(d.qci, HOLD, hold["product_hold_id"])  # he applied it
    no(type(d.qci)(holder(QCI)), HOLD, hold["product_hold_id"], NOT_YOURS)
    mine = brought(d.qm, HOLD, hold["product_hold_id"])  # he lifts it
    at = q.QualityProductHold.objects.get(pk=hold["product_hold_id"]).row_version
    d.qm.do(f"{HOLD}/release", {**note, field: [mine]}, hold["product_hold_id"], at)
    no(d.qm, HOLD, hold["product_hold_id"], (*CONFLICT, "RELEASE_NOT_ON_HOLD"))


def test_rev1412_who_found_a_critical_defect_in_another_inspection_brings_no_file_either(d: Desk) -> None:
    """The same question as the decision, for lots and for products; ``doubled`` has all three roles."""
    w, critical = d.w, f8.defect(severity="CRITICAL")
    lt, h = lf.quarantined()
    lf.material_standard(lt.material)
    first = lot_start(w, lt, d.both)
    lot_measure(w, first, d.both)
    w.call(lots.record_lot_defect, d.both, first, defect_id=critical.pk, quantity="1")
    lot_submit(w, first, d.both)
    lot_decide(w, first, h, "KEEP_ON_HOLD", by=d.manager, ncr_id=lf.case(lt).pk)
    second = lot_inspect(w, lt, d.lots_by)
    no(d.doubled, INS, second.pk, NOT_YOURS)
    brought(d.qm, INS, second.pk)

    plant = Plant(w)
    sub = plant.g.submission(5)
    found = plant.start(sub, d.both)
    plant.answer(found, d.both)
    w.call(
        inspections.record_defect, d.both, found,
        defect_id=f8.defect(severity="CRITICAL", applies_to="PRODUCT").pk, quantity=1,
    )  # fmt: skip
    found.refresh_from_db()
    w.call(inspections.submit_inspection, d.both, found, inspected_quantity=5, note=NOTE)
    found.refresh_from_db()
    plant.open_case()
    plant.decide(found, ("SCRAP", "UNDECIDED", 1, None), by=d.manager)
    clean = plant.inspect(sub, by=d.products_by)
    no(d.doubled, INS, clean.pk, NOT_YOURS)
    brought(d.qm, INS, clean.pk)


def test_rev1412_returned_goods_ask_for_who_released_them_first(d: Desk) -> None:
    plant = Plant(d.w)
    i = plant.inspect(plant.g.submission(3), by=d.both)
    first = plant.decide(i, ("RELEASED", "UNDECIDED", 3, "A+"), by=d.manager)
    record = q.QualityReleaseRecord.objects.get(disposition=first)
    plant.g.tell(first)
    with with_store() as store:
        receive(record, 3)
        back = plant.came_back([record], 3, port=store)
    again = q.QualityInspection.objects.get(return_reinspection=back)
    no(d.doubled, INS, again.pk, NOT_YOURS)  # he inspected these goods before they left
    brought(d.qm, INS, again.pk)


def test_a_case_and_a_permit(d: Desk) -> None:
    ser = f8.a_serial()
    case = d.qci.do("/quality/ncrs", {
        "subject_kind": "SERIAL", "serial_id": str(ser.pk), "severity": "MINOR", "title_fa": NOTE,
        "description_fa": NOTE,
    })["ncr_id"]  # fmt: skip
    brought(d.qci, NCR, case)
    brought(d.qm, NCR, case)  # he verifies and closes it
    no(d.qai, NCR, case, NOT_YOURS)
    other = f8.investigated()
    f8.action(other, owner=d.lots_by.user)
    with transaction.atomic():
        f8.approve_plan(other)
    brought(d.qai, NCR, other.pk)  # an action of the case is his
    act = QualityCapaAction.objects.get(ncr=other)
    with transaction.atomic():
        f8.check(f8.complete(act))
        f8.close(f8.verify(other))
    for who in (d.qai, d.qm):
        no(who, NCR, other.pk, (*CONFLICT, "STATE_NOT_ALLOWED"))

    g = f8.product_grades()
    permit = f8.permit(g["A"], g["B"], created_by=d.products_by.user)
    brought(d.qci, PERMIT, permit.pk)
    no(type(d.qci)(holder(QCI)), PERMIT, permit.pk, NOT_YOURS)
    no(d.qm, PERMIT, permit.pk, NOT_YOURS)  # not asked yet
    no(d.qai, PERMIT, permit.pk, (403, "ACCESS_DENIED", None))
    f8.submit(permit)
    no(d.qci, PERMIT, permit.pk, (*CONFLICT, "STATE_NOT_ALLOWED"))
    brought(d.qm, PERMIT, permit.pk)
    f8.approve_permit(permit)
    no(d.qm, PERMIT, permit.pk, (*CONFLICT, "STATE_NOT_ALLOWED"))


# -------------------------------------------------------------------------------- nothing else opens
def test_the_right_opens_no_document_of_another_department(d: Desk) -> None:
    """Neither the documents module nor a foreign file through a quality record."""
    _lt, _h, pk = _lot_draft(d)
    theirs = f8.clean_file(with_roles("document_controller"))
    brought(d.qai, INS, pk)
    about = {"document_type": "syn_doc", "title_fa": "مدرک ساختگی", "sensitivity": "S2"}
    for who in (d.qai, d.qci, d.qm):
        assert post(who.c, "/documents", about, **idem()).status_code == 403
        for path in ("/documents", f"/documents/{theirs.document_id}",
                     f"/documents/{theirs.document_id}/revisions/{theirs.pk}/content"):  # fmt: skip
            assert get(who.c, path).status_code == 403, path
        upload = {"file": ContentFile(PDF, "syn.pdf")}
        url = f"{oc.BASE_PATH}/documents/{theirs.document_id}/revisions"
        assert who.c.post(url, upload, **idem()).status_code == 403
    attach = {"evidence_document_revision_ids": [str(theirs.pk)], "note": NOTE}
    d.qai.no(f"{INS}/attach-evidence", attach, MISSING, pk, 1)
    assert str(theirs.pk) not in str(d.qai.get(f"{INS}/files", pk))
    theirs.refresh_from_db()
    assert DocumentRevision.objects.filter(document_id=theirs.document_id).count() == 1


def test_all_six_uploads_are_tried_here() -> None:
    assert {f"{t}/files" for t in (INS, NCR, PERMIT, DECISION, RECORD, HOLD)} == UPLOADS


# -------------------------------------------------------------------------------- hold page, lots
def test_rev1401_a_refused_hold_release_names_the_cause_as_a_code(d: Desk) -> None:
    lt, h, pk = _lot_draft(d)
    tpl = "/qa/material-holds/{quality_hold_id}/release"

    def cause(what: str) -> list[str]:
        r = d.qm.send(tpl, h.pk, {"disposition": what, "note": NOTE}, h.row_version, "post")
        assert (r.status_code, code(r)) == (409, "STATE_TRANSITION_NOT_ALLOWED"), r.content
        errors = body(r)["errors"]
        assert (
            errors[0] == {"field": "hold", "code": "LOT_INSPECTION_REQUIRED"} and errors[1]["field"] == "hold"
        )
        return [e["code"] for e in errors[1:]]

    assert cause("RELEASE") == cause("REJECT_LOT") == ["INSPECTION_WAITS"]
    d.qai.do(f"{INS}/cancel", reason, pk, 1)
    assert cause("RELEASE") == ["INSPECTION_MISSING"]
    pk = d.qai.do("/quality/incoming-inspections", {"material_lot_id": str(lt.pk)})["inspection_id"]
    flaw = f8.defect(severity="CRITICAL", applies_to="MATERIAL")
    d.qai.send(
        f"{INS}/defects", pk, {"defect_id": str(flaw.pk), "quantity_text": "0.5", **note}, None, "post"
    )
    at = _finish(d, pk)
    case = d.qai.do("/quality/ncrs", {
        "subject_kind": "MATERIAL_LOT", "material_lot_id": str(lt.pk), "severity": "CRITICAL",
        "title_fa": NOTE, "description_fa": NOTE,
    })["ncr_id"]  # fmt: skip
    say = {"disposition": "KEEP_ON_HOLD", "quality_hold_id": str(h.pk), "ncr_id": case,
           "quality_hold_row_version": h.row_version, **note}  # fmt: skip
    d.qm.do(f"{INS}/decide-incoming", say, pk, at)
    assert cause("RELEASE") == ["INSPECTION_KEEPS_HOLD"]


def test_rev1402_everybody_who_reads_a_lot_sees_that_it_has_no_standard(d: Desk) -> None:
    lt, h = lf.quarantined()
    assert d.store.get(LOT, lt.pk)["without_standard"] is False
    pk = d.qai.do("/quality/incoming-inspections", {"material_lot_id": str(lt.pk)})["inspection_id"]
    done = {"inspected_quantity_text": "1", "written_result": NOTE, **note}
    at = d.qai.do(f"{INS}/submit", done, pk, 1)["row_version"]
    say = {"disposition": "RELEASE", "quality_hold_id": str(h.pk), "quality_hold_row_version": h.row_version}
    d.qm.do(f"{INS}/decide-incoming", {**say, "without_standard_reason": NOTE, **note}, pk, at)
    d.store.get(INS, pk, want=403)  # he may not read the inspection, and he hands the material out
    assert d.store.get(LOT, lt.pk)["without_standard"] is True
    assert [x["without_standard"] for x in d.store.get(LOTS, None)["items"]] == [True]
    lf.material_standard(lt.material)
    assert d.store.get(LOT, lt.pk)["without_standard"] is False
