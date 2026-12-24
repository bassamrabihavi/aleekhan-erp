"""N7-13b (employer, 2026-12-24): a calibration without its certificate, and the certificate that comes later;
the units of a spare part need. Synthetic files and data only."""

from __future__ import annotations

import datetime as dt
import uuid
from pathlib import Path
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction

from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.engine_fixtures import ensure_upload_types, with_role
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase03_factories import dxf_document_revision
from platform_core.documents import scanner, service
from platform_core.documents.models import Document, DocumentRevision, StoredObject
from platform_core.engine.errors import AccessDenied, FileTypeNotAllowed, NotFound
from platform_core.identity.models import RolePermission, User
from platform_core.models import IdempotencyRecord
from platform_core.production import maintenance as mt
from platform_core.production import models as m
from platform_core.production.refusals import R7

from . import openapi_contract as oc
from .phase01_api import body, code, session_client
from .phase07_api import DOC, Person, audit_and_outbox, nothing_changes, template
from .phase07_floor import key, refuses
from .test_phase07_maintenance import calibrate, officer, today, tool
from .test_phase07_orders import logged, sent
from .test_phase07_service_races import race, refused

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
PDF = b"%PDF-1.7\n% synthetic certificate\n1 0 obj << >> endobj\ntrailer << >>\n%%EOF\n"
BAD = PDF + b"SYN-MALWARE"


@pytest.fixture(autouse=True)
def files(api_db: None, settings: Any, tmp_path: Path) -> Path:
    settings.ALEEKHAN_DOCUMENT_STORAGE_ROOT = str(tmp_path)
    ensure_upload_types()
    f7.ensure_phase07_catalogue()
    return tmp_path


def stored_files(root: Path) -> int:
    return sum(p.is_file() for p in root.rglob("*"))


def attach(caller: Any, c: m.CalibrationRecord, data: bytes = PDF, **over: Any) -> m.CalibrationRecord:
    given = {"filename": "syn.pdf", "data": data, "idempotency_key": key(), **over}
    return mt.attach_certificate(caller, c.instrument_id, c.pk, **given)


def scan(*, bad: bool = False) -> DocumentRevision:
    rev = DocumentRevision.objects.filter(scan_status="QUARANTINED").latest("uploaded_at")
    double = scanner.FakeScannerForTests(extra_markers=(b"SYN-MALWARE",) if bad else ())
    service.scan_revision(rev.pk, double)
    rev.refresh_from_db()
    return rev


def state(c: m.CalibrationRecord) -> str:
    return str(mt.certificates([c])[c.pk].state)


def test_a_certificate_comes_later_and_counts_after_the_scan(files: Path) -> None:
    me = officer()
    c = calibrate(me, tool(me))
    assert state(c) == "NONE"
    attach(me, c)
    assert state(c) == "CHECKING" and mt.certificates([c])[c.pk].document_revision_id is None
    rev = scan()
    assert mt.certificates([c])[c.pk] == mt.Certificate(mt.CertificateState.ATTACHED, rev.pk)
    d = rev.document
    assert (d.owner_entity_type, d.owner_entity_id) == ("maintenance_calibration", str(c.pk))
    assert (d.sensitivity, rev.uploaded_by_id, stored_files(files)) == ("S2", me.user_id, 1)
    row = m.CalibrationCertificate.objects.get()
    assert sent("maintenance.calibration_certificate.attached", calibration_record_id=c.pk) == 1
    assert logged("maintenance.calibration_certificate.attach") == 1 and row.attached_by_id == me.user_id
    for data in (PDF, PDF + b"other"):
        with refuses(R7.STATE_NOT_ALLOWED):
            attach(me, c, data)
    # REV-1184: no other document ends the warning, no drawing and no certificate of another instrument
    other = tool(me, "SYN-I2")
    for given in (dxf_document_revision(user()), rev):
        with refuses(R7.INVALID):
            calibrate(me, other, certificate_document_revision_id=given.pk)
    assert state(calibrate(me, other)) == "NONE"
    assert (DocumentRevision.objects.count(), stored_files(files)) == (2, 1)  # a refused file leaves nothing


def test_a_file_the_scan_refuses_is_no_certificate_and_another_may_come(files: Path) -> None:
    me = officer()
    c = calibrate(me, tool(me))
    attach(me, c, BAD)
    with refuses(R7.STATE_NOT_ALLOWED):  # the first is still being checked
        attach(me, c)
    assert scan(bad=True).scan_status == "REJECTED"
    assert state(c) == "REJECTED"
    attach(me, c)
    assert state(c) == "CHECKING"
    good = scan()
    assert mt.certificates([c])[c.pk].document_revision_id == good.pk


def test_who_brings_it_and_what_is_refused_leaves_nothing(files: Path) -> None:
    me = officer()
    c = calibrate(me, tool(me))
    before = audit_and_outbox()
    for role in ("qa_inspector", "production_manager", "line_supervisor", "document_controller"):
        with pytest.raises(AccessDenied):
            attach(with_role(role)[1], c)
    with pytest.raises(NotFound):
        mt.attach_certificate(me, uuid.uuid4(), c.pk, filename="a.pdf", data=PDF, idempotency_key=key())
    with pytest.raises(NotFound):  # the calibration of another instrument
        other = tool(me, "SYN-I2")
        mt.attach_certificate(me, other.pk, c.pk, filename="a.pdf", data=PDF, idempotency_key=key())
    for name, data in (("a.exe", b"MZ"), ("a.pdf", b"not a pdf"), ("a.xlsm", PDF)):
        with pytest.raises(FileTypeNotAllowed):
            attach(me, c, data, filename=name)
    assert audit_and_outbox() != before  # only the second instrument
    assert not Document.objects.exists() and not StoredObject.objects.exists() and stored_files(files) == 0


def test_the_officer_gets_no_right_on_documents() -> None:
    me = officer()
    c = calibrate(me, tool(me))
    attach(me, c)
    rev = scan()
    held = RolePermission.objects.filter(role__code="maintenance_officer")
    writes = ("platform.document.upload", "platform.document.create")
    assert not held.filter(permission_id__in=writes).exists()
    d = rev.document_id
    for act in (
        lambda: service.upload_revision(me, d, filename="b.pdf", data=PDF),
        lambda: service.create_document(me, document_type="syn", title_fa="ساختگی", sensitivity="S1"),
        lambda: service.download(me, rev.pk),
    ):
        with pytest.raises((AccessDenied, NotFound)):
            act()
    c_ = session_client(User.objects.get(pk=me.user_id))
    for path in ("/documents", f"/documents/{d}", f"/documents/{d}/revisions/{rev.pk}/content"):
        assert c_.get(f"{oc.BASE_PATH}{path}").status_code in (403, 404), path


def test_a_permanent_key_brings_it_once(files: Path) -> None:
    me = officer()
    c, k = calibrate(me, tool(me)), key()
    attach(me, c, idempotency_key=k)
    before = (audit_and_outbox(), DocumentRevision.objects.count(), stored_files(files))
    attach(me, c, idempotency_key=k)
    for act in (
        lambda: attach(me, c, PDF + b" ", idempotency_key=k),
        lambda: attach(me, c, filename="other.pdf", idempotency_key=k),
        lambda: attach(officer(), c, idempotency_key=k),
        lambda: tool(me, "SYN-I9", idempotency_key=k),
    ):
        with refuses(R7.IDEMPOTENCY_PAYLOAD_MISMATCH):
            act()
    now = (audit_and_outbox(), DocumentRevision.objects.count(), stored_files(files))
    assert now[1:] == before[1:] and m.CalibrationCertificate.objects.count() == 1


def test_two_files_at_the_same_time_are_one_certificate(files: Path) -> None:
    me = officer()
    c = calibrate(me, tool(me))
    refused(race(lambda: attach(me, c), lambda: attach(me, c, PDF + b"2")), R7.STATE_NOT_ALLOWED)
    assert (m.CalibrationCertificate.objects.count(), DocumentRevision.objects.count()) == (1, 1)
    assert stored_files(files) == 1


def test_the_database_takes_only_a_new_document_of_this_calibration() -> None:
    me = officer()
    first = calibrate(me, tool(me))
    second = calibrate(me, tool(me, "SYN-I2"))
    attach(me, first)
    mine = scan()

    def put(record: m.CalibrationRecord, rev: DocumentRevision, by: Any) -> None:
        with transaction.atomic():
            m.CalibrationCertificate.objects.create(
                calibration_record=record, document_revision=rev, attached_by_id=by
            )

    foreign = dxf_document_revision(user())
    for record, rev, by, rule in (
        (first, foreign, me.user_id, "ck_maintenance_calibration_certificate_once"),
        (second, foreign, foreign.uploaded_by_id, "ck_maintenance_calibration_certificate_own"),
        (second, mine, me.user_id, "ck_maintenance_calibration_certificate_own"),
    ):
        with pytest.raises(Exception, match=rule):
            put(record, rev, by)
    mine_only = m.CalibrationCertificate.objects.all()
    for change in (
        lambda: mine_only.update(attached_at=dt.datetime.now(dt.UTC)),
        lambda: mine_only.delete(),
    ):
        with pytest.raises(Exception, match=r"append.only"), transaction.atomic():
            change()


def upload(who: Person, path: str, status: int, *, k: Any = None, **form: Any) -> Any:
    r = who.c.post(f"{oc.BASE_PATH}{path}", form, HTTP_IDEMPOTENCY_KEY=str(k or uuid.uuid4()))
    assert r.status_code == status, r.content
    oc.validate_response(template(path), "post", r, DOC)
    who.last = r
    return body(r)


def pdf(data: bytes = PDF, name: str = "syn.pdf") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, data, content_type="application/pdf")


def test_over_http(settings: Any) -> None:
    who = Person(officer())
    tools = "/maintenance/instruments"
    i = who.do(tools, {"instrument_no": "SYN-1", "title_fa": "ساختگی"})
    assert i["certificate_state"] is None  # never calibrated: nothing is missing yet
    history = f"{tools}/{i['instrument_id']}/calibrations"
    paper = {
        "calibrated_on": today().isoformat(),
        "valid_until": (today() + dt.timedelta(days=9)).isoformat(),
        "certificate_document_revision_id": None,
        "result": "PASS",
    }
    c = who.do(history, paper)
    assert (c["certificate_state"], c["certificate_document_revision_id"]) == ("NONE", None)
    (seen,) = who.get(tools)["items"]
    assert (seen["certificate_state"], seen["calibration_state"]) == ("NONE", "VALID")  # it warns, no more
    path = f"{history}/{c['calibration_record_id']}/certificates"
    k = uuid.uuid4()
    out = upload(who, path, 202, k=k, file=pdf())
    assert out == {**c, "certificate_state": "CHECKING"}
    assert upload(who, path, 202, k=k, file=pdf()) == out and who.last["Idempotent-Replayed"] == "true"
    upload(who, path, 422, k=k, file=pdf(PDF + b" "))
    IdempotencyRecord.objects.all().delete()  # as after 24 hours
    with nothing_changes():
        assert upload(who, path, 202, k=k, file=pdf()) == out
    upload(who, path, 409, file=pdf())
    rev = scan()
    (seen,) = who.get(history)["items"]
    assert (seen["certificate_state"], seen["certificate_document_revision_id"]) == ("ATTACHED", str(rev.pk))
    assert who.get(tools)["items"][0]["certificate_state"] == "ATTACHED"

    second = who.do(history, paper)  # on the same day, without one: the warning is back
    assert who.get(tools)["items"][0]["certificate_state"] == "NONE"
    path = f"{history}/{second['calibration_record_id']}/certificates"
    upload(who, path, 400)
    upload(who, path, 400, file=pdf(), document_id=str(rev.document_id))
    upload(who, path, 415, file=pdf(b"MZ", "a.exe"))
    upload(Person(with_role("qa_inspector")[1]), path, 403, file=pdf())
    elsewhere = f"{tools}/{uuid.uuid4()}/calibrations/{c['calibration_record_id']}/certificates"
    upload(who, elsewhere, 404, file=pdf())
    r = who.c.post(f"{oc.BASE_PATH}{path}", {"file": pdf()})
    assert (r.status_code, code(r)) == (428, "IDEMPOTENCY_KEY_REQUIRED")
    assert StoredObject.objects.count() == 1


def test_the_units_of_a_need_and_nothing_else_of_the_material_master() -> None:
    used, gone = f4.uom(), f4.uom()
    type(gone).objects.filter(pk=gone.pk).update(status="RETIRED")
    who = Person(officer())
    items = who.get("/maintenance/units")["items"]
    assert {"code": used.pk, "label_fa": used.label_fa} in items
    assert gone.pk not in {x["code"] for x in items} and all(set(x) == {"code", "label_fa"} for x in items)
    for role in ("qa_inspector", "production_manager", "line_supervisor"):
        Person(with_role(role)[1]).get("/maintenance/units", 403)
    for path in ("/material/uoms", "/materials"):
        assert who.c.get(f"{oc.BASE_PATH}{path}").status_code in (403, 404)
