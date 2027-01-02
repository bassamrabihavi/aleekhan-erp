"""08.4 HTTP flows of inspection, decision, release, holds, returned and blocked goods, permit uses and
material lots (WORK-AHEAD), against PostgreSQL with real sessions and committed rows. Synthetic data only.

**The people hold the roles of the product** (matrix 8.1), no test permission: a material and a product
inspector, two quality managers, the store. ``phase08_world`` only makes the goods that they work on.

:meth:`Desk.prove` runs one write and proves for this very request: refused for everybody without the right
and for a stale version; the same key with the same body gives the stored answer and writes nothing, with
another body it is refused; the same request with a new key meets the state it left. The answers are validated
against the contract. :func:`proves` pins which operations a test proves this way, and
:func:`test_every_new_write_is_proved` that together they are all of them."""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from django.db import connection, transaction

from platform_core.commercial.models import CustomerOrderLine
from platform_core.devtools import phase08_factories as f8
from platform_core.devtools import phase08_lot_factories as lf
from platform_core.devtools.engine_fixtures import give_role
from platform_core.devtools.phase01_factories import org_unit
from platform_core.devtools.phase02_engine import holder
from platform_core.documents import scanner
from platform_core.documents import service as documents
from platform_core.identity.models import RolePermission
from platform_core.models import OutboxEvent
from platform_core.quality import product_models as q
from platform_core.quality.services import blocked, permit_use
from platform_core.warehouse.models import LotBalance, MaterialLot, QualityHold, StockLedgerEntry

from . import openapi_contract as oc
from .phase01_api import body, code, get, idem, if_match, post, session_client, with_roles
from .phase08_product_world import Plant, file_for, receive, with_store
from .phase08_world import NOTE, catalogue, world
from .test_api_phase01_flows import PDF, _upload
from .test_api_phase08_contract import OPS
from .test_api_phase08_flows import BAD, CONFLICT, GONE, MISSING, SELF, Api, _written

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
QAI, QCI, QM = "qa_inspector", "qc_inspector", "quality_manager"
INS, REC = "/quality/inspections/{inspection_id}", "/quality/release-records/{release_record_id}"
HOLD = "/quality/product-holds/{product_hold_id}"
BLOCKED = "/quality/blocked-goods-dispositions/{blocked_goods_disposition_id}"
BACK = "/quality/return-reinspections/{return_reinspection_id}"
USES = "/quality/deviation-permits/{deviation_permit_id}/uses"
note, reason = {"note": NOTE}, {"reason": NOTE}
FORBIDDEN = (403, "ACCESS_DENIED", None)
BY_PATH = {(path, method): op for path, method, op in OPS}
NEW_WRITES = {
    op["operationId"]
    for path, method, op in OPS
    if method != "get" and op["x-aleekhan-build-order"] != "INDEPENDENT"
    and not path.endswith("/files")  # test_api_phase08_uploads.py
}  # fmt: skip
PROVED: dict[str, frozenset[str]] = {}


def proves(*operations: str) -> Callable[[Any], Any]:
    def keep(fn: Any) -> Any:
        PROVED[fn.__name__] = frozenset(operations)
        return fn

    return keep


class Desk:
    """The people of the product, each with a session."""

    def __init__(self) -> None:
        catalogue()
        self.w = world()  # makes the goods; acts nowhere over HTTP
        self.lots_by, self.products_by = holder(QAI), holder(QCI)
        self.manager, self.manager2 = holder(QM), holder(QM)
        self.both = holder(QAI, QCI, QM)
        self.qai, self.qci = Api(self.lots_by), Api(self.products_by)
        self.qm, self.qm2 = Api(self.manager), Api(self.manager2)
        self.doubled = Api(self.both)
        self.sales, self.store = Api(holder("commercial_manager")), Api(holder("warehouse_officer"))
        self.nobody = Api(holder("employee"))
        self.done: set[str] = set()

    def prove(
        self,
        who: Api,
        tpl: str,
        data: dict[str, Any],
        record: Any = None,
        version: int | None = None,
        *,
        again: tuple[int, str, str | None] | None = None,
        other: dict[str, Any] | None = None,
    ) -> tuple[Any, int]:
        """``again``: the refusal of the same request with a new key and the current version (None: allowed
        twice). ``other``: the changed body; default another note or reason."""
        op = BY_PATH[(tpl, "post")]
        want = next(int(s) for s in op["responses"] if s.startswith("2"))
        right = op["x-aleekhan-permission"]
        wrong = [self.nobody, self.sales, self.store]
        for role, api in ((QAI, self.qai), (QCI, self.qci), (QM, self.qm)):
            if not RolePermission.objects.filter(role__code=role, permission_id=right).exists():
                wrong.append(api)
        for api in wrong:
            api.no(tpl, data, FORBIDDEN, record, version)
        if version is not None:
            who.no(tpl, data, GONE, record, version + 1)
            if version > 1:
                who.no(tpl, data, GONE, record, version - 1)
        headers = idem() if version is None else if_match(version)
        before = _written()
        r = who.send(tpl, record, data, version, "post", **headers)
        assert r.status_code == want, (tpl, r.status_code, r.content.decode())
        done = _written()
        assert done[0] > before[0] and done[1] > before[1], tpl
        same = who.send(tpl, record, data, version, "post", **headers)
        assert (same.status_code, body(same), same["ETag"]) == (want, body(r), r["ETag"]), tpl
        if other is None:
            key = next(k for k in ("note", "reason") if isinstance(data.get(k), str))
            other = {**data, key: f"{data[key]} 2"}
        reused = who.send(tpl, record, other, version, "post", **headers)
        assert (reused.status_code, code(reused)) == (422, "IDEMPOTENCY_KEY_REUSED"), (tpl, reused.content)
        assert _written() == done
        at = int(r["ETag"].strip('"'))
        if again is not None:
            who.no(tpl, data, again, record, None if version is None else at)
        self.done.add(op["operationId"])
        return body(r), at


@pytest.fixture
def d(request: pytest.FixtureRequest) -> Any:
    desk = Desk()
    yield desk
    name = request.node.function.__name__
    assert desk.done == PROVED[name], name
    for event in OutboxEvent.objects.filter(aggregate_type__startswith="quality."):
        assert NOTE not in str(event.payload), event.event_type


def test_every_new_write_is_proved() -> None:
    assert set().union(*PROVED.values()) == NEW_WRITES and len(NEW_WRITES) == 19


# ------------------------------------------------------------------------------------------- material lots
def _lot(d: Desk) -> tuple[MaterialLot, Any]:
    lt, h = lf.quarantined()
    lf.material_standard(lt.material)
    return lt, h


@proves("startIncomingInspection", "recordInspectionMeasurement", "recordInspectionDefect",
        "attachInspectionEvidence", "submitInspection", "decideIncomingInspection")  # fmt: skip
def test_a_received_lot_is_inspected_and_released_through_http(d: Desk) -> None:
    lt, h = _lot(d)
    ask = {"material_lot_id": str(lt.pk)}
    made, at = d.prove(
        d.qai, "/quality/incoming-inspections", ask, other={**ask, **note},
        again=(*CONFLICT, "INSPECTION_ALREADY_OPEN"),
    )  # fmt: skip
    pk = made["inspection_id"]
    assert (made["kind"], made["status"], made["material_lot_id"]) == ("INCOMING", "DRAFT", str(lt.pk))
    value = {"characteristic_no": 1, "sample_no": 1, "visual_result": "CONFORMING"}
    row, at = d.prove(d.qai, f"{INS}/measurements", value, pk, other={**value, "sample_no": 2})
    assert row["judgement"] == "WITHIN"
    flaw = f8.defect(applies_to="MATERIAL")
    found = {"defect_id": str(flaw.pk), "quantity_text": "0.5", "note": NOTE}
    d.qai.no(f"{INS}/defects", {**found, "quantity": 1}, (*BAD, "INVALID"), pk)
    entry, at = d.prove(d.qai, f"{INS}/defects", found, pk)
    assert (entry["quantity"], entry["quantity_text"]) == (None, "0.5")
    file = str(file_for(d.lots_by)[0])
    _, at = d.prove(
        d.qai, f"{INS}/attach-evidence", {"evidence_document_revision_ids": [file], "note": NOTE}, pk, at
    )
    done = {"inspected_quantity_text": "2.5", **note}
    d.qai.no(f"{INS}/submit", {"inspected_quantity": 2, **note}, (*BAD, "INVALID"), pk, at)
    out, at = d.prove(d.qai, f"{INS}/submit", done, pk, at, again=(*CONFLICT, None))
    assert (out["status"], out["inspected_quantity_text"]) == ("SUBMITTED", "2.5")
    assert out["evidence_document_revision_ids"] == [file]
    # the decider sees the evidence although he has no right on documents
    listed = d.qm.get(f"{INS}/files", pk)["items"]
    assert [f["document_revision_id"] for f in listed] == [file]
    assert [m["measurement_id"] for m in d.qm.get(f"{INS}/measurements", pk)["items"]] == [
        row["measurement_id"]
    ]
    assert [m["inspection_defect_id"] for m in d.qm.get(f"{INS}/defects", pk)["items"]] == [
        entry["inspection_defect_id"]
    ]
    say = {"disposition": "RELEASE", "quality_hold_id": str(h.pk), "quality_hold_row_version": h.row_version,
           **note}  # fmt: skip
    d.qm.no(
        f"{INS}/decide-incoming", {**say, "actual_grade_text": "SYN"},
        (409, "RULE_NOT_APPROVED", "GRADE_POLICY_NOT_DECIDED"), pk, at,
    )  # fmt: skip
    d.qm.no(f"{INS}/decide-incoming", {**say, "quality_hold_row_version": 9}, GONE, pk, at)
    stock = StockLedgerEntry.objects.count()
    out, at = d.prove(d.qm, f"{INS}/decide-incoming", say, pk, at, again=GONE)  # the hold moved on
    assert (out["status"], out["incoming_disposition"], out["quality_hold_id"]) == (
        "DECIDED", "RELEASE", str(h.pk),
    )  # fmt: skip
    assert out["decided_by"] == str(d.manager.pk) and out["lot_without_standard"] is False
    lt.refresh_from_db()
    h.refresh_from_db()
    now = {**say, "quality_hold_row_version": h.row_version}
    d.qm.no(f"{INS}/decide-incoming", now, (*CONFLICT, None), pk, at)
    assert (lt.quality_status, h.status) == ("RELEASED", "RELEASED")
    assert StockLedgerEntry.objects.count() >= stock
    assert d.sales.get(INS, pk, want=403)["code"] == "ACCESS_DENIED"


@proves()
def test_nobody_decides_on_the_lot_that_he_inspected(d: Desk) -> None:
    lt, h = _lot(d)
    pk = d.doubled.do("/quality/incoming-inspections", {"material_lot_id": str(lt.pk)})["inspection_id"]
    value = {"characteristic_no": 1, "sample_no": 1, "visual_result": "CONFORMING"}
    at = int(d.doubled.send(f"{INS}/measurements", pk, value, None, "post")["ETag"].strip('"'))
    at = d.doubled.do(f"{INS}/submit", {"inspected_quantity_text": "1", **note}, pk, at)["row_version"]
    say = {"disposition": "RELEASE", "quality_hold_id": str(h.pk), "quality_hold_row_version": h.row_version,
           **note}  # fmt: skip
    d.doubled.no(f"{INS}/decide-incoming", say, (*SELF, "APPROVER_IS_MAKER"), pk, at)
    d.qm.do(f"{INS}/decide-incoming", say, pk, at)


@proves()
def test_a_lot_without_a_standard_needs_the_written_result_and_the_reason(d: Desk) -> None:
    """DEC-156 (b), employer 2026-12-30."""
    lt, h = lf.quarantined()
    pk = d.qai.do("/quality/incoming-inspections", {"material_lot_id": str(lt.pk)})["inspection_id"]
    done = {"inspected_quantity_text": "1", **note}
    d.qai.no(f"{INS}/submit", done, (400, "VALIDATION_FAILED", None), pk, 1)
    at = d.qai.do(f"{INS}/submit", {**done, "written_result": NOTE}, pk, 1)["row_version"]
    say = {"disposition": "RELEASE", "quality_hold_id": str(h.pk), "quality_hold_row_version": h.row_version,
           **note}  # fmt: skip
    d.qm.no(f"{INS}/decide-incoming", say, (400, "VALIDATION_FAILED", None), pk, at)
    out = d.qm.do(f"{INS}/decide-incoming", {**say, "without_standard_reason": NOTE}, pk, at)
    assert out["lot_without_standard"] is True and out["without_standard_reason"] == NOTE


@proves()
def test_the_product_inspector_stays_with_products(d: Desk) -> None:
    """One permission serves both inspectors; a lot also asks the right to read its hold."""
    lt, _h = _lot(d)
    ask = {"material_lot_id": str(lt.pk)}
    d.qci.no("/quality/incoming-inspections", ask, FORBIDDEN)
    pk = d.qai.do("/quality/incoming-inspections", ask)["inspection_id"]
    # REV-1370: he writes nothing into the inspection of his colleague either
    value = {"characteristic_no": 1, "sample_no": 1, "visual_result": "CONFORMING"}
    flaw = f8.defect(severity="CRITICAL", applies_to="MATERIAL")
    found = {"defect_id": str(flaw.pk), "quantity_text": "0.5", **note}
    file = {"evidence_document_revision_ids": [str(file_for(d.products_by)[0])]}
    done = {"inspected_quantity_text": "1", **note}
    d.qci.no(f"{INS}/measurements", value, FORBIDDEN, pk)
    d.qci.no(f"{INS}/defects", found, FORBIDDEN, pk)
    d.qci.no(f"{INS}/attach-evidence", file, FORBIDDEN, pk, 1)
    d.qci.no(f"{INS}/submit", done, FORBIDDEN, pk, 1)
    d.qci.no(f"{INS}/cancel", reason, FORBIDDEN, pk, 1)
    seen = d.qai.get(INS, pk)
    assert (seen["row_version"], seen["evidence_document_revision_ids"]) == (1, [])
    assert d.qai.do(f"{INS}/cancel", reason, pk, 1)["status"] == "CANCELLED"  # no foreign finding stops him


@proves()
def test_the_files_of_an_inspection_and_no_other_file(d: Desk, settings: Any, tmp_path: Any) -> None:
    settings.ALEEKHAN_DOCUMENT_STORAGE_ROOT = str(tmp_path)
    ids, files = [], []
    for data in (b"synthetic one", b"synthetic two"):
        lt, _h = _lot(d)
        pk = d.qai.do("/quality/incoming-inspections", {"material_lot_id": str(lt.pk)})["inspection_id"]
        file = str(f8.clean_file(d.lots_by.user, data=data).pk)
        d.qai.do(f"{INS}/attach-evidence", {"evidence_document_revision_ids": [file]}, pk, 1)
        ids.append(pk)
        files.append(file)
    tpl = f"{INS}/files/{{document_revision_id}}/content"

    def content(who: Api, pk: str, file: str) -> Any:
        r = get(who.c, tpl.replace("{inspection_id}", pk).replace("{document_revision_id}", file))
        oc.validate_response(tpl, "get", r)
        return r

    for who in (d.qm, d.qai):
        r = content(who, ids[0], files[0])
        assert (r.status_code, r.content) == (200, b"synthetic one")
        assert r["Content-Disposition"].startswith("attachment;")
        for pk, file in ((ids[0], files[1]), (str(uuid.uuid4()), files[0]), (ids[0], str(uuid.uuid4()))):
            r = content(who, pk, file)
            assert (r.status_code, code(r)) == (404, "NOT_FOUND")
    assert content(d.sales, ids[0], files[0]).status_code == 403


# ------------------------------------------------------------------------------------------- products
def _standard(plant: Plant) -> str:
    assert plant.g.spec is not None
    return str(plant.g.spec.pk)


def _inspected(d: Desk, plant: Plant, sub: Any, qty: int, who: Api | None = None) -> tuple[str, int]:
    """Started, answered and submitted over HTTP; id and version."""
    who = who or d.qci
    ask = {"qc_submission_id": str(sub.pk), "spec_revision_id": _standard(plant)}
    made = who.do("/quality/product-inspections", ask)
    pk = made["inspection_id"]
    at = _answered(who, pk)
    return pk, who.do(f"{INS}/submit", {"inspected_quantity": qty, **note}, pk, at)["row_version"]


def _answered(who: Api, pk: str) -> int:
    values: list[dict[str, Any]] = [{"value": "2.0"}, {"visual_result": "CONFORMING"}, {"value": "1"}]
    for no, row in enumerate(values, 1):
        r = who.send(
            f"{INS}/measurements", pk, {"characteristic_no": no, "sample_no": 1, **row}, None, "post"
        )
        assert r.status_code == 201, r.content
    return int(r["ETag"].strip('"'))


def _line(plant: Plant, kind: str, qty: int, grade: str | None = None, **kw: Any) -> dict[str, Any]:
    more = {} if grade is None else {"grade_id": str(plant.g.grades[grade].pk)}
    return {"kind": kind, "source": "UNDECIDED", "quantity": qty, **more, **kw}


@proves("startProductInspection", "cancelInspection", "proposeActualGrades", "decideQcDisposition",
        "reverseQcDisposition")  # fmt: skip
def test_pieces_are_inspected_graded_decided_and_the_decision_is_taken_back(d: Desk) -> None:
    plant = Plant(d.w)
    sub = plant.g.submission(10)
    waiting = d.qci.get("/quality/qc-submissions", open_only="true")["items"]
    assert [(s["qc_submission_id"], s["undecided_quantity"]) for s in waiting] == [(str(sub.pk), 10)]
    ask = {"qc_submission_id": str(sub.pk), "spec_revision_id": _standard(plant)}
    made, at = d.prove(d.qci, "/quality/product-inspections", ask, other={**ask, **note})
    first = made["inspection_id"]
    assert (made["kind"], made["serial_id"]) == ("PRODUCT", str(plant.g.serial.pk))
    out, _ = d.prove(d.qci, f"{INS}/cancel", reason, first, at, again=(*CONFLICT, None))
    assert (out["status"], out["cancel_reason"]) == ("CANCELLED", NOTE)

    pk, at = _inspected(d, plant, sub, 10)
    grade = str(plant.g.grades["A+"].pk)
    lines = {"lines": [{"grade_id": grade, "quantity": 7}]}
    other = {"lines": [{"grade_id": grade, "quantity": 6}]}
    sheet, at = d.prove(d.qci, f"{INS}/propose-grades", lines, pk, at, other=other)
    assert (sheet["ungraded_quantity"], sheet["lines"][0]["state"]) == (3, "PROPOSED")
    assert sheet["lines"][0]["proposed_by"] == str(d.products_by.pk)
    assert d.qm.get(f"{INS}/actual-grades", pk) == sheet
    assert d.qm.get(f"{INS}/disposition", pk, want=404)["code"] == "NOT_FOUND"
    say = {"lines": [_line(plant, "RELEASED", 7, "A+"), _line(plant, "HOLD", 3)], **note}
    out, at = d.prove(d.qm, f"{INS}/decide-disposition", say, pk, at, again=(*CONFLICT, None))
    assert [(x["kind"], x["quantity"]) for x in out["lines"]] == [("RELEASED", 7), ("HOLD", 3)]
    assert out["decided_quantity"] == {"quantity": 10, "unit": "PIECE"} and out["reversal"] is None
    record = out["lines"][0]["release_record_id"]
    shown = d.qci.get(REC, record)
    assert (shown["state"], shown["quantity"], shown["disposition_id"]) == (
        "ACTIVE", 7, out["disposition_id"],
    )  # fmt: skip
    assert d.qm.get(f"{INS}/disposition", pk) == out
    row = d.qci.get("/quality/qc-submissions", serial_id=str(plant.g.serial.pk))["items"][0]
    assert (row["released_quantity"], row["held_quantity"], row["undecided_quantity"]) == (7, 3, 0)
    sheet = d.qci.get(f"{INS}/actual-grades", pk)
    assert {x["state"] for x in sheet["lines"]} == {"FINAL"}

    back = "/quality/dispositions/{qc_disposition_id}/reverse"
    why = {**reason, "evidence_document_revision_ids": [str(file_for(d.manager)[0])]}
    out, _ = d.prove(
        d.qm, back, why, out["disposition_id"], at, again=(*CONFLICT, "DISPOSITION_ALREADY_REVERSED")
    )
    assert out["reversal"]["withdrawn_release_record_ids"] == [record]
    row = d.qci.get("/quality/qc-submissions", serial_id=str(plant.g.serial.pk))["items"][0]
    assert (row["released_quantity"], row["undecided_quantity"]) == (0, 10)


@proves()
def test_nobody_decides_on_the_pieces_that_he_inspected(d: Desk) -> None:
    plant = Plant(d.w)
    pk, at = _inspected(d, plant, plant.g.submission(4), 4, d.doubled)
    say = {"lines": [_line(plant, "RELEASED", 4, "A+")], **note}
    d.doubled.no(f"{INS}/decide-disposition", say, (*SELF, "APPROVER_IS_MAKER"), pk, at)
    d.doubled.no(f"{INS}/decide-incoming",
                 {"disposition": "RELEASE", "quality_hold_id": str(uuid.uuid4()),
                  "quality_hold_row_version": 1, **note}, MISSING, pk, at)  # fmt: skip
    # a decision of somebody else: the one who inspected takes nothing back either
    out = d.qm.send(f"{INS}/decide-disposition", pk, say, at, "post")
    made, at = body(out), int(out["ETag"].strip('"'))
    why = {**reason, "evidence_document_revision_ids": [str(file_for(d.both)[0])]}
    d.doubled.no("/quality/dispositions/{qc_disposition_id}/reverse", why, (*SELF, "APPROVER_IS_MAKER"),
                 made["disposition_id"], at)  # fmt: skip
    record = made["lines"][0]["release_record_id"]
    d.doubled.no(f"{REC}/withdraw", reason, (*SELF, "APPROVER_IS_MAKER"), record, 1)
    new = {"grade_id": str(plant.g.grades["A+"].pk), "quantity": 4}
    d.doubled.no(f"{REC}/correct", {**why, "replacements": [new]}, (*SELF, "APPROVER_IS_MAKER"), record, 1)


@proves("applyProductHold", "releaseProductHold", "withdrawReleaseRecord", "correctReleaseRecord")
def test_a_release_is_held_freed_withdrawn_and_corrected(d: Desk) -> None:
    plant = Plant(d.w)
    rec = plant.released(6)
    pk, serial = str(rec.pk), str(rec.serial_id)
    ask = {"release_record_id": pk, **reason}
    held, at = d.prove(d.qm, "/quality/product-holds", ask, again=(*CONFLICT, None))
    assert held["status"] == "ACTIVE" and d.qci.get(REC, pk)["state"] == "ON_HOLD"
    status = d.sales.get("/quality/release-status", serial_id=serial)
    assert (status["active_quantity"], status["on_hold_quantity"], status["unit"]) == (0, 6, "PIECE")
    d.qm.no(f"{HOLD}/release", note, (*SELF, "HOLD_RELEASED_BY_APPLIER"), held["product_hold_id"], at)
    d.prove(d.qm2, f"{HOLD}/release", note, held["product_hold_id"], at, again=(*CONFLICT, None))
    grade = str(plant.g.grades["A+"].pk)
    may = d.sales.get("/quality/grade-allowance", serial_id=serial, grade_id=grade)
    assert (may["verdict"], may["allowed_quantity"]) == ("ALLOWED_SAME_OR_HIGHER", 6)
    at = d.qm.get(REC, pk)["row_version"]
    out, at = d.prove(d.qm, f"{REC}/withdraw", reason, pk, at, again=(*CONFLICT, None))
    assert out["state"] == "WITHDRAWN"
    for asked, seen in (("true", [pk]), ("false", [])):
        listed = d.qm.get("/quality/release-records", awaiting_correction=asked, serial_id=serial)["items"]
        assert [r["release_record_id"] for r in listed] == seen
    new = {"replacements": [{"grade_id": grade, "quantity": n} for n in (4, 2)], **reason,
           "evidence_document_revision_ids": [str(file_for(d.manager)[0])]}  # fmt: skip
    out, _ = d.prove(d.qm, f"{REC}/correct", new, pk, at, again=(*CONFLICT, None))
    assert out["withdrawn"]["release_record_id"] == pk
    assert [(r["quantity"], r["replaces_record_id"]) for r in out["replacements"]] == [(4, pk), (2, pk)]
    active = d.qci.get("/quality/release-records", state="ACTIVE", serial_id=serial)["items"]
    assert {r["release_record_id"] for r in active} == {r["release_record_id"] for r in out["replacements"]}
    assert d.qm.get("/quality/release-records", awaiting_correction="true")["items"] == []


@proves()
def test_the_files_of_a_record_a_hold_and_a_reversal(d: Desk, settings: Any, tmp_path: Any) -> None:
    """Who may read the record opens its files, attached or declared; never a file of another record."""
    settings.ALEEKHAN_DOCUMENT_STORAGE_ROOT = str(tmp_path)
    plant = Plant(d.w)
    first, second, third = (plant.released(3) for _ in range(3))
    holds = [d.qm.do("/quality/product-holds", {"release_record_id": str(r.pk), **reason})["product_hold_id"]
             for r in (first, second)]  # fmt: skip
    attached, declared, foreign = {}, {}, {}

    def made(kind: str, owner: str | None = None, pk: Any = None) -> str:
        by = d.manager2 if "hold" in kind else d.manager  # who attaches it can open it
        over = {"owner_entity_type": owner, "owner_entity_id": pk} if owner else {}
        return str(f8.clean_file(by.user, data=f"{kind} {owner}".encode(), **over).pk)

    for kind, pk, other, owner in (
        ("product-holds/{product_hold_id}", holds[0], holds[1], "quality_product_hold"),
        ("release-records/{release_record_id}", str(first.pk), str(second.pk), "quality_release_record"),
        ("dispositions/{qc_disposition_id}", str(third.disposition_id), str(first.disposition_id),
         "quality_disposition"),
    ):  # fmt: skip
        attached[kind], declared[kind] = made(kind), made(kind, owner, uuid.UUID(pk))
        foreign[kind] = (pk, other)

    def why(kind: str) -> dict[str, Any]:
        return {"evidence_document_revision_ids": [attached[kind]]}

    k_hold, k_rec, k_dis = attached
    at = q.QualityProductHold.objects.get(pk=holds[0]).row_version
    d.qm2.do(f"{HOLD}/release", {**note, **why(k_hold)}, holds[0], at)
    first.refresh_from_db()
    d.qm.do(f"{REC}/withdraw", {**reason, **why(k_rec)}, first.pk, first.row_version)
    assert third.disposition is not None
    i = third.disposition.inspection
    back = "/quality/dispositions/{qc_disposition_id}/reverse"
    r = d.qm.send(back, third.disposition_id, {**reason, **why(k_dis)}, i.row_version, "post")
    assert r.status_code == 200, r.content

    for kind, (pk, other) in foreign.items():
        tpl = f"/quality/{kind}/files/{{document_revision_id}}/content"
        name = kind[kind.index("{") : kind.index("}") + 1]

        def content(who: Api, pk: str, file: str, tpl: str = tpl, name: str = name) -> Any:
            r = get(who.c, tpl.replace(name, pk).replace("{document_revision_id}", file))
            oc.validate_response(tpl, "get", r)
            return r

        listed = d.qm.get(f"/quality/{kind}/files", pk)["items"]
        assert {f["document_revision_id"] for f in listed} == {attached[kind], declared[kind]}, kind
        assert d.qm.get(f"/quality/{kind}/files", other)["items"] == []
        for file in (attached[kind], declared[kind]):
            assert content(d.qm, pk, file).status_code == 200
        r = content(d.qm, pk, attached[kind])
        assert r.content == f"{kind} None".encode()
        assert r["Content-Disposition"].startswith("attachment;")
        elsewhere = next(f for k, f in attached.items() if k != kind)
        for a, b in ((other, attached[kind]), (pk, elsewhere), (str(uuid.uuid4()), attached[kind])):
            r = content(d.qm, a, b)
            assert (r.status_code, code(r)) == (404, "NOT_FOUND"), kind
        d.nobody.get(f"/quality/{kind}/files", pk, want=403)
        assert content(d.nobody, pk, attached[kind]).status_code == 403


def _registered(owner: str, record: str) -> str:
    """What a document controller does today for the file of a quality record: he registers the document for
    this record and uploads the file, both over HTTP; the scanner passes it. Its revision."""
    c = session_client(with_roles("document_controller"))
    about = {"document_type": "syn_doc", "title_fa": "مدرک ساختگی", "sensitivity": "S2",
             "owner_entity": {"entity_type": owner, "entity_id": record}}  # fmt: skip
    made = post(c, "/documents", about, **idem())
    assert made.status_code == 201, made.content
    sent = _upload(c, body(made)["document_id"], "syn.pdf", PDF)
    assert sent.status_code == 202, sent.content
    rev = str(body(sent)["revision_id"])
    documents.scan_revision(uuid.UUID(rev), scanner.FakeScannerForTests())
    return rev


@proves()
def test_a_document_controller_registers_the_file_of_a_reversal_and_a_correction(
    d: Desk, settings: Any, tmp_path: Any
) -> None:
    """REV-1371: the way through document control stays; the own one: test_api_phase08_uploads.py."""
    settings.ALEEKHAN_DOCUMENT_STORAGE_ROOT = str(tmp_path)
    about = {"document_type": "syn_doc", "title_fa": "مدرک ساختگی", "sensitivity": "S2"}
    for who in (d.qm, d.qci, d.qai):
        assert post(who.c, "/documents", about, **idem()).status_code == 403
    plant = Plant(d.w)
    one, two = plant.released(3), plant.released(4)
    assert one.disposition is not None
    back, pk = "/quality/dispositions/{qc_disposition_id}/reverse", str(one.disposition_id)
    at, field = one.disposition.inspection.row_version, "evidence_document_revision_ids"
    d.qm.no(back, {**reason, field: []}, (*BAD, None), pk, at)
    file, other = _registered("quality_disposition", pk), _registered("quality_release_record", str(two.pk))
    d.qm.no(back, {**reason, field: [other]}, (*MISSING[:2], None), pk, at)  # a file of another record
    r = d.qm.send(back, pk, {**reason, field: [file]}, at, "post")
    assert r.status_code == 200, r.content
    grade = str(plant.g.grades["A+"].pk)
    new = {"replacements": [{"grade_id": grade, "quantity": 4}], **reason, field: [other]}
    r = d.qm.send(f"{REC}/correct", two.pk, new, two.row_version, "post")
    assert r.status_code == 200, r.content
    for tpl, record, f in (("/quality/dispositions/{qc_disposition_id}/files", pk, file),
                           (f"{REC}/files", str(two.pk), other)):  # fmt: skip
        assert [x["document_revision_id"] for x in d.qm.get(tpl, record)["items"]] == [f]


@proves()
def test_an_inspection_names_the_standard_that_is_in_force(d: Desk) -> None:
    plant = Plant(d.w)
    ask = {"qc_submission_id": str(plant.g.submission(2).pk)}
    d.qci.no("/quality/product-inspections", ask, (*BAD, "REQUIRED"))
    assert not q.QualityInspection.objects.filter(qc_submission_id=ask["qc_submission_id"]).exists()
    out = d.qci.do("/quality/product-inspections", {**ask, "spec_revision_id": _standard(plant)})
    assert out["spec_revision_id"] == _standard(plant)


@proves()
def test_a_count_that_adds_to_a_released_lot_holds_it_over_http(d: Desk) -> None:
    """DEC-162 (REV-1382). The hold follows from the approved count, so it is recorded also when the approver
    lacks the right to apply one (the matrix gives it to the warehouse manager; taken away here)."""
    lt, _h = lf.quarantined("5")
    with transaction.atomic():
        lf.cleared(lt)
        for h in QualityHold.objects.filter(lot=lt, status="ACTIVE"):
            lf.lift(h, d.manager.user)
        lf.lot_status(lt, d.manager.user)
    place = LotBalance.objects.get(lot=lt).location_id
    store, boss = d.store, Api(holder("warehouse_manager"))
    counts, one = "/warehouse/cycle-counts", "/warehouse/cycle-counts/{cycle_count_id}"
    r = store.send(counts, None, {"kind": "AD_HOC", "blind": True}, None, "post")
    pk = body(r)["cycle_count_id"]
    line = {"material_id": str(lt.material_id), "material_lot_id": str(lt.pk), "location_id": str(place),
            "counted_qty": "7", "uom": lt.uom_id}  # fmt: skip
    r = store.send(f"{one}/lines", pk, line, None, "post")
    assert r.status_code == 201, r.content
    r = store.send(f"{one}/submit", pk, None, body(r)["row_version"], "post")
    assert r.status_code == 200, r.content
    with _without("warehouse_manager", "qa.material_hold.apply"):
        boss.no("/qa/material-holds", {"material_lot_id": str(lt.pk), "reason": NOTE}, FORBIDDEN)
        r = boss.send(f"{one}/approve", pk, {"note": NOTE}, body(r)["row_version"], "post")
    assert r.status_code == 200, r.content  # send() has compared the body with the contract
    assert (body(r)["status"], body(r)["lines"][0]["variance_qty"]) == ("APPROVED", "2")
    lt.refresh_from_db()
    (held,) = QualityHold.objects.filter(lot=lt, status="ACTIVE")
    assert (lt.quality_status, held.kind) == ("ON_HOLD", "QUALITY_HOLD")


# ------------------------------------------------------------- rules of this layer alone (REV-1372)
@proves()
@pytest.mark.parametrize("of_lot", [True, False])
def test_the_decider_sees_that_a_critical_entry_was_replaced(d: Desk, of_lot: bool) -> None:
    """REV-1344: with his decision he confirms the replacement, so he has to see it."""
    if of_lot:
        lt, _h = _lot(d)
        who, start, ask = d.qai, "/quality/incoming-inspections", {"material_lot_id": str(lt.pk)}
        amount: dict[str, Any] = {"quantity_text": "1"}
    else:
        plant = Plant(d.w)
        who, start = d.qci, "/quality/product-inspections"
        ask = {"qc_submission_id": str(plant.g.submission(3).pk), "spec_revision_id": _standard(plant)}
        amount = {"quantity": 1}
    kind = "MATERIAL" if of_lot else "PRODUCT"
    worst, small = (f8.defect(severity=x, applies_to=kind) for x in ("CRITICAL", "MINOR"))
    pk = who.do(start, ask)["inspection_id"]

    def found(defect: Any, **kw: Any) -> str:
        r = who.send(
            f"{INS}/defects", pk, {"defect_id": str(defect.pk), **amount, **note, **kw}, None, "post"
        )
        assert r.status_code == 201, r.content
        return str(body(r)["inspection_defect_id"])

    first = found(worst)
    assert d.qm.get(INS, pk)["replaced_critical_defect_ids"] == []
    second = found(small, supersedes_inspection_defect_id=first)
    found(small, supersedes_inspection_defect_id=second)  # not critical: not in the list
    assert d.qm.get(INS, pk)["replaced_critical_defect_ids"] == [first]
    listed = {i["inspection_id"]: i for i in d.qm.get("/quality/inspections")["items"]}
    assert listed[pk]["replaced_critical_defect_ids"] == [first]


@proves()
def test_a_submission_of_which_only_held_pieces_are_left_is_still_open(d: Desk) -> None:
    plant = Plant(d.w)
    sub, done = plant.g.submission(4), plant.g.submission(2)
    plant.decide(plant.inspect(sub), ("HOLD", "UNDECIDED", 4, None))
    plant.decide(plant.inspect(done), ("RELEASED", "UNDECIDED", 2, "A+"))
    rows = d.qci.get("/quality/qc-submissions", open_only="true")["items"]
    assert [(r["qc_submission_id"], r["undecided_quantity"], r["held_quantity"]) for r in rows] == [
        (str(sub.pk), 0, 4)
    ]


@proves()
def test_a_cancelled_inspection_of_a_return_is_not_decided(d: Desk) -> None:
    plant = Plant(d.w)
    with with_store() as store:
        seen, at, version = _came_back(d, plant, store, 3, d.doubled)
        old = q.QualityInspection.objects.get(
            return_reinspection_id=seen["return_reinspection_id"], status="CANCELLED"
        )
        say = {"inspection_row_version": at, "parts": _parts(plant, seen, ("RELEASED", 3)), **note}
        tpl = f"{INS}/decide-return"
        d.qm.no(tpl, say, (*CONFLICT, "INSPECTION_NOT_SUBMITTED"), old.pk, version)
        assert d.qm.send(tpl, seen["inspection_id"], say, version, "post").status_code == 200


@proves()
def test_a_written_result_of_products_is_refused_not_dropped(d: Desk) -> None:
    plant = Plant(d.w)
    ask = {"qc_submission_id": str(plant.g.submission(2).pk), "spec_revision_id": _standard(plant)}
    pk = d.qci.do("/quality/product-inspections", ask)["inspection_id"]
    at = _answered(d.qci, pk)
    say = {"inspected_quantity": 2, "written_result": NOTE, **note}
    out = d.qci.no(f"{INS}/submit", say, (*BAD, "INVALID"), pk, at)
    assert [e["field"] for e in out["errors"]] == ["written_result"]


@proves()
def test_the_last_full_page_of_both_kinds_has_no_cursor(d: Desk) -> None:
    lt, _h = _lot(d)
    d.qai.do("/quality/incoming-inspections", {"material_lot_id": str(lt.pk)})
    plant = Plant(d.w)
    ask = {"qc_submission_id": str(plant.g.submission(2).pk), "spec_revision_id": _standard(plant)}
    d.qci.do("/quality/product-inspections", ask)
    whole = d.qm.get("/quality/inspections", page_size=2)
    assert (len(whole["items"]), whole["page"]["next_cursor"]) == (2, None)
    one = d.qm.get("/quality/inspections", page_size=1)
    two = d.qm.get("/quality/inspections", page_size=1, cursor=one["page"]["next_cursor"])
    assert one["items"] + two["items"] == whole["items"] and two["page"]["next_cursor"] is None


# ------------------------------------------------------------------------------------------- returned goods
def _stored(plant: Plant, qty: int) -> q.QualityReleaseRecord:
    rec = plant.released(qty)
    assert rec.disposition is not None
    plant.g.tell(rec.disposition)
    receive(rec, qty)
    return rec


def _came_back(
    d: Desk, plant: Plant, store: Any, qty: int, who: Api, origin: str = "REFUSED"
) -> tuple[dict[str, Any], int, int]:
    """Sent back and counted (what PHASE_09 does), then inspected over HTTP: the return, the version of its
    inspection, the version of the return."""
    rec = plant.released(qty)
    assert rec.disposition is not None
    plant.g.tell(rec.disposition)
    receipt = receive(rec, qty)
    if origin == "GRADE_ERROR":
        plant.hold(rec)
    wrong = receipt if origin == "RECEIPT_ENTRY_ERROR" else None
    q_ = plant.came_back([rec], qty, origin, receipt=wrong, port=store)
    i = q.QualityInspection.objects.get(return_reinspection=q_)
    # the inspection of the helper is replaced by one of the product inspector
    Api(d.w.m).do(f"{INS}/cancel", reason, i.pk, i.row_version)
    ask = {"return_reinspection_id": str(q_.pk), "spec_revision_id": _standard(plant)}
    if who is d.qci:
        made, _ = d.prove(who, "/quality/return-inspections", ask, other={**ask, **note})
    else:
        made = who.do("/quality/return-inspections", ask)
    pk = made["inspection_id"]
    at = who.do(f"{INS}/submit", {"inspected_quantity": qty, **note}, pk, _answered(who, pk))["row_version"]
    seen = d.qm.get(BACK, q_.pk)
    assert (seen["inspection_id"], seen["disposition"]) == (pk, None)
    assert seen["original_release_record_ids"] == [str(rec.pk)]
    return seen, at, seen["row_version"]


def _parts(plant: Plant, seen: dict[str, Any], *rows: tuple[str, int], **kw: Any) -> list[dict[str, Any]]:
    old = seen["original_release_record_ids"][0]
    good = {"grade_id": str(plant.g.grades["A+"].pk)}
    return [
        {"outcome": o, "quantity": n, "original_release_record_id": old, **(good if o == "RELEASED" else kw)}
        for o, n in rows
    ]


@proves("startReturnInspection", "decideReturnDisposition")
def test_returned_goods_are_inspected_and_decided(d: Desk) -> None:
    plant = Plant(d.w)
    with with_store() as store:
        seen, at, version = _came_back(d, plant, store, 5, d.qci)
        pk = seen["inspection_id"]
        tpl = f"{INS}/decide-return"
        say = {"inspection_row_version": at, "parts": _parts(plant, seen, ("RELEASED", 3), ("REWORK", 2)),
               **note}  # fmt: skip
        d.qm.no(tpl, {**say, "inspection_row_version": at + 1}, GONE, pk, version)
        d.qm.no(f"{INS}/decide-disposition", {"lines": [_line(plant, "HOLD", 5)], **note},
                (*BAD, "INVALID"), pk, at)  # fmt: skip
        out, _ = d.prove(d.qm, tpl, say, pk, version, again=(*CONFLICT, "RETURN_ALREADY_DECIDED"))
        assert [(x["outcome"], x["quantity"]) for x in out["parts"]] == [("RELEASED", 3), ("REWORK", 2)]
        assert out["parts"][0]["release_record_id"] and out["parts"][1]["release_record_id"] is None
        shown = d.qm.get(BACK, seen["return_reinspection_id"])
        assert (shown["state"], shown["disposition"]) == ("DECIDED", out)
        listed = d.qci.get("/quality/return-reinspections", state="DECIDED", return_id=seen["return_id"])
        assert [x["return_reinspection_id"] for x in listed["items"]] == [seen["return_reinspection_id"]]


@proves()
@pytest.mark.parametrize("origin", ["GRADE_ERROR", "RECEIPT_ENTRY_ERROR"])
def test_the_quality_manager_without_the_hand_over_sends_no_stored_goods_back(d: Desk, origin: str) -> None:
    """Goods that never left the factory: Production asks ``quality.blocked_goods.hand_over`` of the person
    who decides. (For a customer return it asks the right to decide, which he has.)"""
    plant = Plant(d.w)
    with with_store() as store:
        seen, at, version = _came_back(d, plant, store, 4, d.doubled, origin)
        tpl, pk = f"{INS}/decide-return", seen["inspection_id"]
        say = {"inspection_row_version": at, "parts": _parts(plant, seen, ("RELEASED", 1), ("REWORK", 3)),
               **note}  # fmt: skip
        d.doubled.no(tpl, say, (*SELF, "APPROVER_IS_MAKER"), pk, version)
        with _without(QM, "quality.blocked_goods.hand_over"):
            d.qm.no(tpl, say, FORBIDDEN, pk, version)
            no = d.qm.send(tpl, pk, say, version, "post")
            assert "quality.blocked_goods.hand_over" in body(no)["detail"]  # REV-1363: the missing right
            assert d.qm.get(BACK, seen["return_reinspection_id"]) == seen  # nothing is half decided
        assert d.qm.send(tpl, pk, say, version, "post").status_code == 200


@proves()
def test_goods_of_a_customer_go_back_without_the_hand_over(d: Desk) -> None:
    """The other half: Production asks for the right to decide, not for the hand-over."""
    plant = Plant(d.w)
    with with_store() as store:
        seen, at, version = _came_back(d, plant, store, 4, d.doubled)
        say = {"inspection_row_version": at, "parts": _parts(plant, seen, ("REWORK", 4)), **note}
        with _without(QM, "quality.blocked_goods.hand_over"):
            r = d.qm.send(f"{INS}/decide-return", seen["inspection_id"], say, version, "post")
        assert (r.status_code, body(r)["parts"][0]["outcome"]) == (200, "REWORK"), r.content


class _without:
    """TEST-ONLY: the matrix without one cell, as the schema owner; put back at the end."""

    def __init__(self, role: str, action: str) -> None:
        self.cell = RolePermission.objects.filter(role__code=role, permission_id=action)
        self.row = self.cell.get()

    def _change(self, act: Callable[[], Any]) -> None:
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
            act()
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
            cur.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")

    def __enter__(self) -> None:
        self._change(lambda: self.cell.delete())

    def __exit__(self, *_: Any) -> None:
        cell = RolePermission(role_id=self.row.role_id, permission_id=self.row.permission_id,
                              grant_mode=self.row.grant_mode)  # fmt: skip
        self._change(lambda: cell.save(force_insert=True))


# ------------------------------------------------------------------------------------------- blocked goods
@proves("decideBlockedGoods", "endBlockedGoodsDisposition")
def test_blocked_goods_are_decided_and_the_rest_is_ended_by_another_person(d: Desk) -> None:
    plant = Plant(d.w)
    of = f"{REC}/blocked-goods-dispositions"
    with with_store() as store:
        rec, foreign = _stored(plant, 6), _stored(plant, 3)
        h = plant.hold(rec)
        cut: dict[str, Any] = {"product_hold_id": str(h.pk), "kind": "SCRAP", "quantity": 4, **reason}
        d.qm.no(of, cut, (*BAD, "SCRAP_NOT_CONFIRMED"), rec.pk, h.row_version)
        cut["scrap_confirmed"] = True
        d.qm.no(of, cut, (*BAD, "SUBJECT_REFERENCE_MISMATCH"), foreign.pk, h.row_version)
        out, at = d.prove(d.qm, of, cut, rec.pk, h.row_version)
        assert (out["state"], out["issued_quantity"], out["release_record_id"]) == ("OPEN", 0, str(rec.pk))
        pk = out["blocked_goods_disposition_id"]
        assert d.sales.get(BLOCKED, pk) == out and d.qci.get(of, rec.pk)["items"] == [out]
        assert d.qci.get(of, foreign.pk)["items"] == []
        assert d.qci.get(of, uuid.uuid4(), want=404)["code"] == "NOT_FOUND"
        with transaction.atomic():
            blocked.goods_issued(
                holder("warehouse_officer").caller,
                blocked_goods_disposition_id=out["blocked_goods_disposition_id"],
                issued_quantity=1,
            )
        d.qm.no(f"{BLOCKED}/end", reason, GONE, pk, at)
        at = d.qm.get(BLOCKED, pk)["row_version"]
        d.qm.no(f"{BLOCKED}/end", reason, (*SELF, "APPROVER_IS_MAKER"), pk, at)
        store.gone = False  # PHASE_09 still has a piece of the release
        d.qm2.no(f"{BLOCKED}/end", reason, (*CONFLICT, "BLOCKED_GOODS_STILL_IN_STORE"), pk, at)
        store.gone = True
        out, _ = d.prove(d.qm2, f"{BLOCKED}/end", reason, pk, at, again=(*CONFLICT, None))
        assert (out["state"], out["issued_quantity"]) == ("ENDED", 1)


# ------------------------------------------------------------------------------------------- lists and access
@proves()
def test_the_uses_of_a_permit_are_a_list_without_a_write(d: Desk) -> None:
    plant = Plant(d.w)
    permit = plant.g.permit(quantity=5)
    with with_store():
        rec = plant.released(5, "A", permit)
        assert rec.disposition is not None
        plant.g.tell(rec.disposition)
        receive(rec, 5)
        line = uuid.uuid4()
        with transaction.atomic():
            booked = {"shipment_line_id": line, "release_record_id": rec.pk, "quantity": 3}
            permit_use.book_use(d.w.o.caller, lines=[booked])
    for who in (d.qci, d.sales):
        (one,) = who.get(USES, permit.pk)["items"]
        assert (one["quantity"], one["shipment_line_id"], one["return_id"]) == (3, str(line), None)
    assert d.qai.get(USES, permit.pk, want=403)["code"] == "ACCESS_DENIED"
    assert d.qci.get(USES, uuid.uuid4(), want=404)["code"] == "NOT_FOUND"
    url = USES.replace("{deviation_permit_id}", str(permit.pk))
    assert post(d.qci.c, url, {}, **idem()).status_code == 405


@proves()
def test_the_list_of_inspections_mixes_both_kinds_and_pages_without_a_gap(d: Desk) -> None:
    lots_ = [lf.draft(lf.quarantined()[0]) for _ in range(3)]
    plant = Plant(d.w)
    made = []
    for n in range(3):
        made.append(plant.start(plant.g.submission(2)))
        lots_.append(lf.draft(lf.quarantined()[0]))
        assert n < 3
    want = sorted([*lots_, *made], key=lambda i: (i.created_at, i.pk), reverse=True)
    seen, cursor = [], None
    for _ in range(20):
        params: dict[str, Any] = {"page_size": "2", **({"cursor": cursor} if cursor else {})}
        got = d.qm.get("/quality/inspections", **params)
        assert len(got["items"]) <= 2
        seen += [i["inspection_id"] for i in got["items"]]
        cursor = got["page"]["next_cursor"]
        if cursor is None:
            break
    assert seen == [str(i.pk) for i in want]

    def ids(**kw: Any) -> set[str]:
        return {i["inspection_id"] for i in d.qm.get("/quality/inspections", **kw)["items"]}

    of_lots, of_products = {str(i.pk) for i in lots_}, {str(i.pk) for i in made}
    assert ids(kind="INCOMING") == of_lots and ids(kind="PRODUCT") == of_products and not ids(kind="RETURN")
    assert ids(status="DRAFT") == of_lots | of_products and not ids(status="DECIDED")
    assert ids(material_lot_id=str(lots_[0].material_lot_id)) == {str(lots_[0].pk)}
    assert ids(serial_id=str(plant.g.serial.pk)) == of_products
    assert not ids(serial_id=str(plant.g.serial.pk), kind="INCOMING")
    for bad, reason_ in (
        ({"kind": "LOT"}, "INVALID_CHOICE"),
        ({"status": "OPEN"}, "INVALID_CHOICE"),
        ({"cursor": "!"}, "INVALID_CURSOR"),
        ({"cursor": "bTpub3BlfHg"}, "INVALID_CURSOR"),
        ({"cursor": "x" * 513}, "INVALID_CURSOR"),
        ({"page_size": "101"}, "OUT_OF_RANGE"),
    ):
        out = d.qm.get("/quality/inspections", want=400, **bad)
        assert [e["code"] for e in out["errors"]] == [reason_], bad


@proves()
def test_a_missing_or_unknown_filter_and_a_foreign_id_tell_nothing(d: Desk) -> None:
    serial = str(uuid.uuid4())
    asked: tuple[tuple[str, dict[str, Any], int], ...] = (
        ("/quality/release-status", {}, 400),
        ("/quality/release-status", {"serial_id": serial}, 404),
        ("/quality/grade-allowance", {"serial_id": serial}, 404),
        ("/quality/grade-allowance", {"serial_id": serial, "grade_id": serial}, 404),
        ("/quality/release-records", {"state": "GONE"}, 400),
        ("/quality/release-records", {"awaiting_correction": "yes"}, 400),
        ("/quality/product-holds", {"serial_id": "x"}, 400),
        ("/quality/return-reinspections", {"state": "x"}, 400),
        ("/quality/qc-submissions", {"open_only": "1"}, 400),
    )
    for path, params, want in asked:
        d.qm.get(path, want=want, **params)
        assert d.nobody.get(path, want=403, **params)["code"] == "ACCESS_DENIED"
    # an id of the other kind of inspection is not found where only one kind belongs
    lot = lf.draft(lf.quarantined()[0])
    for part in ("actual-grades", "disposition"):
        assert d.qm.get(f"{INS}/{part}", lot.pk, want=404)["code"] == "NOT_FOUND"


# ------------------------------------------------------------------------------------- DEC-187 and DEC-189
SUBS = "/quality/qc-submissions"


@proves()
def test_the_product_inspector_sees_batch_and_serial_number_and_nothing_of_the_order(d: Desk) -> None:
    plant = Plant(d.w)
    sub = plant.g.submission(4)
    batch, serial = sub.work_batch, sub.work_batch.serial
    row = d.qci.get(SUBS, serial_id=str(serial.pk))["items"][0]
    assert (row["batch_no"], row["serial_number"]) == (batch.batch_no, serial.serial_number)
    # the answer has the fields of the contract and no other, and no value of the order is in it
    schema = oc.ahead_spec("08")["components"]["schemas"]["InspectionSubmission"]
    assert set(row) == set(schema["properties"]) == set(schema["required"])
    assert not [k for k in row if any(x in k for x in ("customer", "order", "line_id", "po_"))]
    text, line = json.dumps(row, ensure_ascii=False), CustomerOrderLine.objects.get(serial=serial)
    hidden = [
        line.pk,
        line.order_id,
        line.order.customer_id,
        batch.work_order_id,
        batch.work_order.order_no,
    ]
    assert not [x for x in hidden if str(x) in text]
    # the two fields are all that he got: the doors of the other departments stay shut
    for path in (f"/production/batches/{batch.pk}", f"/identity/serials/{serial.pk}", "/production/batches"):
        r = get(d.qci.c, path)
        assert (r.status_code, code(r)) == (403, "ACCESS_DENIED"), path


@proves()
def test_nobody_else_learns_a_number_from_the_hand_over(d: Desk) -> None:
    plant = Plant(d.w)
    sub = plant.g.submission(4)
    numbers = (sub.work_batch.batch_no, sub.work_batch.serial.serial_number)

    def seen(who: Api) -> tuple[Any, Any]:
        row = who.get(SUBS)["items"][0]
        assert row["serial_id"] == str(plant.g.serial.pk)
        return row["batch_no"], row["serial_number"]

    # may read the hand-overs, but no batch
    assert seen(Api(holder("owner_admin"))) == (None, None)
    # may read batches anyway: the same numbers as there
    for who in (d.qai, d.qm):
        there = body(get(who.c, f"/production/batches/{sub.work_batch_id}"))
        assert seen(who) == numbers == (there["batch_no"], there["serial_number"])
    # may read the batches of one line only: still none here
    both = holder("owner_admin")
    give_role(both.user, "line_supervisor", scope_kind="ORG_UNIT", scope_unit=org_unit(unit_type_id="LINE"))
    assert seen(Api(both)) == (None, None)
    for who in (d.sales, d.store, d.nobody):
        assert who.get(SUBS, want=403)["code"] == "ACCESS_DENIED"
