"""08.4 HTTP flows of the routed PHASE_08 operations against PostgreSQL (real sessions, committed rows).

SYNTHETIC data only («محیط آزمایشی — داده ساختگی»); the quality permissions exist only in this throw-away
database (``phase08_world.seed_permissions``) and a gate is open only where a test opens it.
Every response is validated against ``docs/api/planned/phase-08.yaml``.

Covers: life cycles through HTTP, second person, ETag / If-Match 412 on real records, idempotent replay and a
changed payload (422), rule gates closed by default on records in the right state, NO_APPROVED_SPEC,
evidence (not CLEAN 409, not visible 404), fields of PHASE_07 refused by name, record scope (IDOR: a foreign
record and an unknown one give the same 404, lists show the same set), paging and filter validation, error
shape, rate limit, request id, and no criterion, name or note in an event or a log line.
"""

from __future__ import annotations

import datetime as dt
import logging
import time
import uuid
from typing import Any

import pytest
from django.db import transaction
from django.test import Client, override_settings

from platform_core.api.phase01.common import utc
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase06_factories as f6
from platform_core.devtools import phase08_factories as f8
from platform_core.devtools.phase01_factories import org_unit
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.documents.models import Document
from platform_core.engine.context import db_now
from platform_core.identity.models import User
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.quality.models import QualityNcr, QualitySpecRevision

from . import openapi_contract as oc
from .phase01_api import body, code, get, idem, if_match, patch, post, session_client, with_roles
from .phase08_world import ALL_GATES, NOTE, World, catalogue, open_gates, world
from .test_phase08_engine_services import CHAR, DAY, RULE, _standard_of, files

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
Q = "/quality"
GRADE, SPEC, SPEC_REV = "grade_id", "quality_spec_id", "quality_spec_revision_id"
PLAN, PLAN_REV, DEFECT = "sample_plan_id", "sample_plan_revision_id", "defect_id"
REPORT, NCR, ACTION, PERMIT = "defect_report_id", "ncr_id", "capa_action_id", "deviation_permit_id"


@pytest.fixture
def w() -> World:
    catalogue()
    return world()


@pytest.fixture
def opened(w: World, monkeypatch: pytest.MonkeyPatch) -> World:
    open_gates(monkeypatch, *ALL_GATES)
    return w


# ------------------------------------------------------------------------------------------- helpers
class Api:
    """One person. ``tpl`` is a path of the contract with at most one ``{id}``; every answer is validated."""

    def __init__(self, who: Who | User) -> None:
        self.c: Client = session_client(who.user if isinstance(who, Who) else who)

    def _path(self, tpl: str, record: Any) -> str:
        return tpl if record is None else tpl[: tpl.index("{")] + str(record) + tpl[tpl.index("}") + 1 :]

    def get(self, tpl: str, record: Any = None, want: int = 200, **params: Any) -> Any:
        r = get(self.c, self._path(tpl, record), params)
        assert r.status_code == want, (tpl, r.status_code, r.content.decode())
        oc.validate_response(tpl, "get", r)
        return body(r)

    def send(self, tpl: str, record: Any, data: Any, version: int | None, method: str, **headers: Any) -> Any:
        headers = headers or (idem() if version is None else if_match(version))
        call = patch if method == "patch" else post
        r = call(self.c, self._path(tpl, record), data, **headers)
        oc.validate_response(tpl, method, r)
        return r

    def do(
        self, tpl: str, data: Any, record: Any = None, version: int | None = None, method: str = "post"
    ) -> Any:
        """The write succeeds; its answer carries the new version as ETag and equals a later read."""
        r = self.send(tpl, record, data, version, method)
        created = version is None
        assert r.status_code == (201 if created else 200), (tpl, r.status_code, r.content.decode())
        out = body(r)
        assert r["ETag"] == f'"{out["row_version"]}"'
        assert version is None or out["row_version"] > version
        return out

    def no(
        self,
        tpl: str,
        data: Any,
        want: tuple[int, str, str | None],
        record: Any = None,
        version: int | None = None,
        method: str = "post",
    ) -> Any:
        """The write is refused with (status, code, reason) and leaves no quality audit row and no event."""
        before = _written()
        r = self.send(tpl, record, data, version, method)
        out = body(r)
        assert (r.status_code, code(r)) == want[:2], (tpl, out)
        if want[2] is not None:
            assert want[2] in [e["code"] for e in out["errors"]], out
        assert {"type", "title", "status", "code", "request_id"} <= set(out)
        assert _written() == before
        return out


def _written() -> tuple[int, int]:
    return (
        AuditEvent.objects.filter(resource_type__startswith="quality.").count(),
        OutboxEvent.objects.filter(aggregate_type__startswith="quality.").count(),
    )


def _last_event() -> str:
    event = OutboxEvent.objects.order_by("-id").first()
    assert event is not None
    return event.event_type


BAD: tuple[int, str] = (400, "VALIDATION_FAILED")
CONFLICT: tuple[int, str] = (409, "STATE_TRANSITION_NOT_ALLOWED")
SELF: tuple[int, str] = (403, "SELF_APPROVAL_FORBIDDEN")
MISSING = (404, "NOT_FOUND", None)
GONE = (412, "VERSION_CONFLICT", None)
note = {"note": NOTE}
reason = {"reason": NOTE}


# ------------------------------------------------------------------------------------------- grades
def test_grade_replay_changed_payload_stale_version_and_second_person(w: World) -> None:
    m, a = Api(w.m), Api(w.a)
    L, approve = f"{Q}/grades", f"{Q}/grades/{{{GRADE}}}/approve"
    data = {"code": "A", "name_fa": NOTE, "applies_to": "PRODUCT", "rank": 2}
    key = idem()
    first = m.send(L, None, data, None, "post", **key)
    assert first.status_code == 201 and _last_event() == "quality.grade.proposed"
    g, before = body(first), _written()
    again = m.send(L, None, data, None, "post", **key)
    assert again.status_code == 201 and body(again) == g and again["Idempotent-Replayed"] == "true"
    other = m.send(L, None, {**data, "name_fa": NOTE + "2"}, None, "post", **key)
    assert (other.status_code, code(other)) == (422, "IDEMPOTENCY_KEY_REUSED") and _written() == before
    m.no(L, data, (*BAD, "CODE_ALREADY_EXISTS"))
    m.no(L, {**data, "code": "SYN-X"}, (409, "RULE_NOT_APPROVED", "PRODUCT_GRADE_NOT_DECIDED"))
    m.no(L, {**data, "extra": 1}, (*BAD, None))
    m.no(L, {**data, "rank": "2"}, (*BAD, None))

    m.no(approve, note, (*SELF, "APPROVER_IS_MAKER"), g[GRADE], g["row_version"])
    a.no(approve, note, GONE, g[GRADE], g["row_version"] + 1)
    done = a.do(approve, note, g[GRADE], g["row_version"])
    assert (done["status"], done["approved_by"]) == ("APPROVED", str(w.a.pk))
    a.no(approve, note, GONE, g[GRADE], g["row_version"])  # the version before the approval
    a.no(approve, note, (*CONFLICT, "STATE_NOT_ALLOWED"), g[GRADE], done["row_version"])
    listed = a.get(L)
    assert [x[GRADE] for x in listed["items"]] == [g[GRADE]] and listed["items"][0] == done
    retire = f"{Q}/grades/{{{GRADE}}}/retire"
    a.no(retire, reason, (*CONFLICT, "GRADE_IS_DECIDED"), g[GRADE], done["row_version"])
    used = f8.approve_code(f8.grade("SYN-R", rank=9))
    standard = _standard_of(f2.customer(), used)
    a.no(retire, reason, (*CONFLICT, "GRADE_IN_USE"), used.pk, used.row_version)
    f8.end_revision(standard, "RETIRED")
    assert a.do(retire, reason, used.pk, used.row_version)["status"] == "RETIRED"


# ------------------------------------------------------------------------------------------- standards
def _content(grade: Any, text: str = NOTE) -> dict[str, Any]:
    full = {"characteristic_no": 1, "name_fa": text, "method_fa": None, "target": None, "lower": None,
            "upper": None, "uom": None, "instrument_required": False}  # fmt: skip
    return {
        "characteristics": [{**full, **CHAR, "name_fa": text}],
        "grade_criteria": [{"grade_id": str(grade.pk), "characteristic_no": 1, "criterion_fa": text}],
        "change_reason": NOTE,
    }


def test_a_product_standard_from_draft_to_approved(w: World) -> None:
    m, a = Api(w.m), Api(w.a)
    g = f8.product_grades()["A"]
    L, one = f"{Q}/specs", f"{Q}/specs/{{{SPEC}}}"
    revs, rev = f"{one}/revisions", f"{Q}/spec-revisions/{{{SPEC_REV}}}"
    data = {"code": "SYN-QS-1", "title_fa": NOTE, "subject": "PRODUCT", "customer_id": str(f2.customer().pk)}
    m.no(L, {**data, "customer_id": None}, (*BAD, "REQUIRED"))
    m.no(L, {k: v for k, v in data.items() if k != "customer_id"}, (*BAD, "REQUIRED"))
    m.no(L, {**data, "customer_id": str(uuid.uuid4())}, MISSING)
    s = m.do(L, data)
    assert s["approved_revision_id"] is None and s == m.get(one, s["spec_id"])
    m.no(L, {**data, "code": "SYN-QS-2"}, (*BAD, "SPEC_SCOPE_ALREADY_EXISTS"))

    r1 = m.do(revs, _content(g), s["spec_id"])
    assert (r1["revision_no"], r1["status"], r1["characteristics"][0]["lower"]) == (1, "DRAFT", "1.5")
    m.no(rev, {}, (*BAD, None), r1["spec_revision_id"], r1["row_version"], "patch")
    r1 = m.do(rev, {"change_reason": NOTE + "2"}, r1["spec_revision_id"], r1["row_version"], "patch")
    r1 = m.do(f"{rev}/submit", note, r1["spec_revision_id"], r1["row_version"])
    m.no(f"{rev}/approve", note, (*SELF, "APPROVER_IS_MAKER"), r1["spec_revision_id"], r1["row_version"])
    past = {**note, "effective_from": "2020-01-01T00:00:00Z"}
    a.no(f"{rev}/approve", past, (*BAD, "INVALID"), r1["spec_revision_id"], r1["row_version"])
    r1 = a.do(f"{rev}/approve", note, r1["spec_revision_id"], r1["row_version"])
    assert r1["status"] == "APPROVED" and r1 == a.get(rev, r1["spec_revision_id"])
    m.no(rev, {"change_reason": NOTE}, (*CONFLICT, "SPEC_REVISION_IMMUTABLE"),
         r1["spec_revision_id"], r1["row_version"], "patch")  # fmt: skip
    assert m.get(one, s["spec_id"])["approved_revision_id"] == r1["spec_revision_id"]

    r2 = m.do(revs, _content(g), s["spec_id"])
    r2 = m.do(f"{rev}/submit", note, r2["spec_revision_id"], r2["row_version"])
    r2 = a.do(f"{rev}/reject", reason, r2["spec_revision_id"], r2["row_version"])
    assert r2["status"] == "REJECTED"
    assert [r["revision_no"] for r in m.get(revs, s["spec_id"])["items"]] == [2, 1]
    assert a.do(f"{rev}/retire", reason, r1["spec_revision_id"], r1["row_version"])["status"] == "RETIRED"
    assert m.get(one, s["spec_id"])["approved_revision_id"] is None
    only = m.get(L, customer_id=data["customer_id"], subject="PRODUCT")["items"]
    assert [x["spec_id"] for x in only] == [s["spec_id"]]
    assert m.get(L, customer_id=str(uuid.uuid4()))["items"] == []


def test_the_level_of_a_standard_changes_without_a_gap(w: World) -> None:
    a = Api(w.a)
    g = f8.product_grades()["A"]
    customer = f2.customer()
    whole = _standard_of(customer, g)
    typed = f8.spec_revision(f8.spec(customer=customer, product_class=f2.product_type()))
    f8.criterion(typed, g)
    f8.submit(typed)
    rev = f"{Q}/spec-revisions/{{{SPEC_REV}}}"
    start = utc(db_now() + DAY)
    approve = {**note, "effective_from": start}
    a.no(f"{rev}/approve", approve, (*CONFLICT, "SPEC_LEVEL_CONFLICT"), typed.pk, typed.row_version)
    past = {**reason, "effective_to": "2020-01-01T00:00:00Z"}
    a.no(f"{rev}/retire", past, (*BAD, "INVALID"), whole.pk, whole.row_version)
    old = a.do(f"{rev}/retire", {**reason, "effective_to": start}, whole.pk, whole.row_version)
    new = a.do(f"{rev}/approve", approve, typed.pk, typed.row_version)
    assert old["status"] == new["status"] == "APPROVED"
    assert old["effective_to"] == new["effective_from"] == start


def test_text_and_times_that_no_database_takes_are_400(w: World) -> None:
    """REV-1242: a lone surrogate (value or field name) and a time far outside, in every kind of body."""
    m, a = Api(w.m), Api(w.a)
    bad = "x\ud800y"
    m.no(f"{Q}/grades", {"code": "A", "name_fa": bad, "applies_to": "PRODUCT", "rank": 2}, (*BAD, "INVALID"))
    m.no(f"{Q}/sample-plans", {"code": "SYN-1", "title_fa": NOTE, bad: 1}, (*BAD, None))
    case = f8.ncr()
    m.no(f"{Q}/ncrs/{{{NCR}}}", {"title_fa": bad}, (*BAD, None), case.pk, case.row_version, "patch")
    g = f8.product_grades()
    draft = f8.spec_revision()
    content = _content(g["A"], bad)
    m.no(f"{Q}/specs/{{{SPEC}}}/revisions", content, (*BAD, None), draft.spec_id)
    data = _permit_data(w, g)
    for name, value in (
        ("valid_to", "9999-12-31T23:59:59-12:00"),
        ("valid_to", "9999-12-31T23:59:59Z"),
        ("valid_from", "0001-01-01T00:00:00+14:00"),
        ("valid_from", "0001-01-01T00:00:00Z"),
    ):
        out = m.no(f"{Q}/deviation-permits", {**data, name: value}, (*BAD, None))
        assert out["errors"][0]["field"] == name
    f8.criterion(draft, g["A"])
    f8.submit(draft)
    far = {**note, "effective_from": "9999-01-01T00:00:00Z"}
    a.no(f"{Q}/spec-revisions/{{{SPEC_REV}}}/approve", far, (*BAD, "INVALID"), draft.pk, draft.row_version)


def test_a_material_has_one_factory_standard_without_a_customer(w: World) -> None:
    """DECIDED (employer, card 2026-12-23 04:32 UTC): the same standard for all customers."""
    m = Api(w.m)
    L = f"{Q}/specs"
    data = {
        "code": "SYN-MS-1",
        "title_fa": NOTE,
        "subject": "MATERIAL",
        "material_id": str(f6.material()[0].pk),
    }
    m.no(L, {**data, "customer_id": str(f2.customer().pk)}, (*BAD, "SUBJECT_REFERENCE_MISMATCH"))
    s = m.do(L, data)
    assert s["customer_id"] is None and s["material_id"] == data["material_id"]
    m.no(L, {**data, "code": "SYN-MS-2", "customer_id": None}, (*BAD, "SPEC_SCOPE_ALREADY_EXISTS"))


# ------------------------------------------------------------------------------------------- plans, defects
def test_sampling_plan_and_defect_code(opened: World) -> None:
    m, a = Api(opened.m), Api(opened.a)
    L, revs = f"{Q}/sample-plans", f"{Q}/sample-plans/{{{PLAN}}}/revisions"
    rev = f"{Q}/sample-plan-revisions/{{{PLAN_REV}}}"
    p = m.do(L, {"code": "SYN-SP", "title_fa": NOTE})
    rule = {"severity": None, "accept_max": None, "reject_min": None, **RULE}
    data = {"method": "TABLE", "rules": [rule], "source_reference_fa": NOTE, "change_reason": NOTE}
    overlap = [rule, {**rule, "rule_no": 2, "quantity_to": None}]
    m.no(revs, {**data, "rules": overlap}, (*BAD, "SAMPLE_RANGES_OVERLAP"), p[PLAN])
    states = []
    for verb, sent in (("approve", note), ("reject", reason)):
        r = m.do(revs, data, p[PLAN])
        r = m.do(rev, {"source_reference_fa": NOTE + "2"}, r[PLAN_REV], r["row_version"], "patch")
        r = m.do(f"{rev}/submit", note, r[PLAN_REV], r["row_version"])
        m.no(f"{rev}/{verb}", sent, (*SELF, "APPROVER_IS_MAKER"), r[PLAN_REV], r["row_version"])
        r = a.do(f"{rev}/{verb}", sent, r[PLAN_REV], r["row_version"])
        assert r == a.get(rev, r[PLAN_REV])
        states.append(r["status"])
    assert states == ["APPROVED", "REJECTED"]
    listed = m.get(revs, p[PLAN])["items"]
    assert [r["revision_no"] for r in listed] == [2, 1]
    assert m.get(L)["items"][0]["approved_revision_id"] == listed[1][PLAN_REV]

    D, one = f"{Q}/defects", f"{Q}/defects/{{{DEFECT}}}"
    data = {"code": "SYN-D", "name_fa": NOTE, "applies_to": "BOTH", "severity": "MINOR"}
    d = m.do(D, data)
    d = m.do(one, {"severity": "MAJOR"}, d[DEFECT], d["row_version"], "patch")
    d = a.do(f"{one}/approve", note, d[DEFECT], d["row_version"])
    assert d == m.get(one, d[DEFECT]) and d["severity"] == "MAJOR"
    assert [x[DEFECT] for x in m.get(D, status="APPROVED", severity="MAJOR")["items"]] == [d[DEFECT]]
    assert m.get(D, severity="MINOR")["items"] == []
    assert a.do(f"{one}/retire", reason, d[DEFECT], d["row_version"])["status"] == "RETIRED"


def test_rev1261_lists_belong_to_their_parent_and_a_standard_past_its_end_is_not_in_force(w: World) -> None:
    a = Api(w.a)
    one, other = f8.spec_revision(), f8.spec_revision()
    listed = a.get(f"{Q}/specs/{{{SPEC}}}/revisions", one.spec_id)["items"]
    assert [r["spec_revision_id"] for r in listed] == [str(one.pk)] and other.spec_id != one.spec_id
    table, _other = f8.sample_plan_revision(), f8.sample_plan_revision()
    listed = a.get(f"{Q}/sample-plans/{{{PLAN}}}/revisions", table.sample_plan_id)["items"]
    assert [r[PLAN_REV] for r in listed] == [str(table.pk)]

    used = _standard_of(f2.customer(), f8.product_grades()["A"])
    path = f"{Q}/specs/{{{SPEC}}}"
    assert a.get(path, used.spec_id)["approved_revision_id"] == str(used.pk)
    soon = db_now() + dt.timedelta(seconds=1)
    data = {**reason, "effective_to": utc(soon)}
    a.do(f"{Q}/spec-revisions/{{{SPEC_REV}}}/retire", data, used.pk, used.row_version)
    used.refresh_from_db()
    assert used.status == "APPROVED" and used.effective_to is not None
    time.sleep(max(0.0, (used.effective_to - db_now()).total_seconds() + 0.05))
    assert a.get(path, used.spec_id)["approved_revision_id"] is None


# ------------------------------------------------------------------------------------------- the case
def test_a_case_from_report_to_closure(w: World) -> None:
    """QC-03, N8-6: closed only with evidence, an effective action and a verification, by other people. No
    gate is opened by the test."""
    m, a, a2, op = Api(w.m), Api(w.a), Api(w.a2), Api(w.op)
    R, C, one = f"{Q}/defect-reports", f"{Q}/ncrs", f"{Q}/ncrs/{{{NCR}}}"
    A = f"{Q}/capa-actions/{{{ACTION}}}"
    ser = f8.a_serial()
    rep = op.do(R, {"serial_id": str(ser.pk), "description_fa": NOTE,
                    "evidence_document_revision_ids": files(w.op)})  # fmt: skip
    data = {"subject_kind": "SERIAL", "serial_id": str(ser.pk), "severity": "MINOR", "title_fa": NOTE,
            "description_fa": NOTE, "affected_quantity_text": "2.5", "affected_uom": "SYN",
            "defect_ids": [str(f8.defect().pk)]}  # fmt: skip
    m.no(C, {**data, "affected_uom": None}, (*BAD, "REQUIRED"))
    n = m.do(C, data)
    assert (n["state"], n["affected_quantity_text"], n["work_batch_id"]) == ("OPEN", "2.5", None)
    n = m.do(one, {"affected_quantity_text": "3"}, n[NCR], n["row_version"], "patch")
    assert n["affected_quantity_text"] == "3"
    link = {"outcome": "LINK_TO_NCR", "ncr_id": n[NCR], **note}
    rep = a.do(f"{R}/{{{REPORT}}}/triage", link, rep[REPORT], rep["row_version"])
    assert (rep["status"], rep["ncr_id"]) == ("LINKED_TO_NCR", n[NCR])

    def step(who: Api, verb: str, sent: dict[str, Any]) -> dict[str, Any]:
        now = who.get(one, n[NCR])
        out: dict[str, Any] = who.do(f"{one}/{verb}", sent, n[NCR], now["row_version"])
        return out

    # 08.5e: who did it, and when, so that the page can warn this person before he tries to check or close
    assert {n[k] for k in ("contained_by", "contained_at", "investigated_by", "investigated_at")} == {None}
    n = step(m, "contain", {"containment_note": NOTE, "no_hold_reason": NOTE})
    assert (n["contained_by"], n["investigated_by"]) == (str(w.m.pk), None) and n["contained_at"]
    n = step(m, "investigate", {"root_cause_fa": NOTE, "evidence_document_revision_ids": files(w.m)})
    assert n["investigated_by"] == str(w.m.pk) and n["investigated_at"]
    plan = {"kind": "CORRECTIVE", "description_fa": NOTE, "owner_user_id": str(w.op.pk)}
    acts = [m.do(f"{one}/capa-actions", plan, n[NCR]) for _ in range(3)]
    acts[1] = m.do(A, {"kind": "PREVENTIVE"}, acts[1][ACTION], acts[1]["row_version"], "patch")
    dropped = m.do(f"{A}/cancel", reason, acts[2][ACTION], acts[2]["row_version"])
    assert (dropped["state"], dropped["cancelled_by"]) == ("CANCELLED", str(w.m.pk))
    assert step(a, "approve-action", note)["state"] == "ACTION_APPROVED"
    lost = a.get(A, acts[1][ACTION])
    a.do(f"{A}/cancel-approved", reason, lost[ACTION], lost["row_version"])
    version = a.get(A, acts[0][ACTION])["row_version"]
    done = op.do(f"{A}/complete", {**note, "evidence_document_revision_ids": files(w.op)},
                 acts[0][ACTION], version)  # fmt: skip
    assert done["state"] == "DONE" and len(done["completion_evidence_document_revision_ids"]) == 1
    verify = {**note, "evidence_document_revision_ids": files(w.a)}
    now = a.get(one, n[NCR])["row_version"]
    a.no(f"{one}/verify", verify, (*CONFLICT, None), n[NCR], now)
    checked = a2.do(f"{A}/effectiveness-checks",
                    {"result": "EFFECTIVE", **note, "evidence_document_revision_ids": files(w.a2)},
                    done[ACTION], done["row_version"])  # fmt: skip
    assert checked["effectiveness_checks"][0]["result"] == "EFFECTIVE" and checked == a.get(A, done[ACTION])
    close = {**verify, "evidence_document_revision_ids": files(w.a), "verification_acknowledged": True}
    seen, now = now, a.get(one, n[NCR])["row_version"]
    a.no(f"{one}/verify", verify, (412, "VERSION_CONFLICT", None), n[NCR], seen)  # older than the check
    a.no(f"{one}/close", close, (*CONFLICT, "NCR_NOT_VERIFIED"), n[NCR], now)
    a.no(f"{one}/verify", {**note, "evidence_document_revision_ids": []}, (*BAD, None), n[NCR], now)
    assert step(a, "verify", verify)["verification"]["verified_by"] == str(w.a.pk)
    end = step(a, "close", close)
    assert end["state"] == "CLOSED"
    for stage, sent in (("verification", verify), ("closure", close)):  # each step shows its own files
        assert end[stage]["evidence_document_revision_ids"] == sent["evidence_document_revision_ids"]
    assert end == m.get(one, n[NCR])
    assert [x[NCR] for x in m.get(C, state="CLOSED", serial_id=str(ser.pk))["items"]] == [n[NCR]]
    assert m.get(C, state="OPEN")["items"] == []
    L = f"{Q}/capa-actions"
    assert len(m.get(L, ncr_id=n[NCR])["items"]) == 3
    assert m.get(L, mine="true")["items"] == [] and len(m.get(L, mine="false")["items"]) == 3
    assert {x[ACTION] for x in m.get(L, state="CANCELLED")["items"]} == {x[ACTION] for x in acts[1:]}


# ------------------------------------------------------------------------------------------- permits
def _permit_data(w: World, g: dict[str, Any], **over: Any) -> dict[str, Any]:
    ser = f8.a_serial("A")
    now = db_now()
    return {
        "kind": "GRADE_DIFFERENCE",
        "serial_id": str(ser.pk),
        "quantity": 3,
        "valid_from": utc(now - DAY),
        "valid_to": utc(now + DAY),
        "justification_fa": NOTE,
        "required_grade_id": str(g["A"].pk),
        "accepted_grade_id": str(g["B"].pk),
        "spec_revision_id": str(_standard_of(ser.customer, g["A"]).pk),
        "customer_consent_document_revision_id": files(w.m)[0],
        **over,
    }


def test_a_permit_needs_two_people_in_two_capacities(opened: World) -> None:
    w = opened
    m, a, com = Api(w.m), Api(w.a), Api(w.com)
    g = f8.product_grades()
    L, one = f"{Q}/deviation-permits", f"{Q}/deviation-permits/{{{PERMIT}}}"
    data = _permit_data(w, g)
    m.no(L, {**data, "accepted_grade_id": str(g["A+"].pk)}, (*BAD, "DEVIATION_GRADES_NOT_LOWER"))
    secret = f8.clean_file(w.op.user)  # not his, and above the level that he may read (S2)
    Document.objects.filter(pk=secret.document_id).update(sensitivity="S3")
    m.no(L, {**data, "customer_consent_document_revision_id": str(secret.pk)}, MISSING)
    p = m.do(L, data)
    assert (p["remaining_quantity"], p["reserved_quantity"], p["dispatched_quantity"]) == (3, 0, 0)
    p = m.do(one, {"quantity": 2}, p[PERMIT], p["row_version"], "patch")
    p = m.do(f"{one}/submit", note, p[PERMIT], p["row_version"])
    assert p["missing_capacities"] == ["COMMERCIAL", "QA"]
    qa, commercial = {"capacity": "QA", **note}, {"capacity": "COMMERCIAL", **note}
    m.no(f"{one}/approve", qa, (*SELF, "APPROVER_IS_MAKER"), p[PERMIT], p["row_version"])
    com.no(f"{one}/approve", qa, (403, "ACCESS_DENIED", "DEVIATION_CAPACITY_NOT_HELD"),
           p[PERMIT], p["row_version"])  # fmt: skip
    p = a.do(f"{one}/approve", qa, p[PERMIT], p["row_version"])
    assert (p["state"], p["missing_capacities"]) == ("SUBMITTED", ["COMMERCIAL"])
    p = com.do(f"{one}/approve", commercial, p[PERMIT], p["row_version"])
    assert p["state"] == "APPROVED" and p == a.get(one, p[PERMIT]) and len(p["approvals"]) == 2
    assert [x[PERMIT] for x in a.get(L, state="APPROVED", serial_id=p["serial_id"])["items"]] == [p[PERMIT]]
    assert a.do(f"{one}/revoke", reason, p[PERMIT], p["row_version"])["state"] == "REVOKED"
    q = m.do(L, _permit_data(w, g))
    q = m.do(f"{one}/submit", note, q[PERMIT], q["row_version"])
    assert a.do(f"{one}/reject", reason, q[PERMIT], q["row_version"])["state"] == "REJECTED"


def test_a_permit_never_rests_on_a_standard_that_is_not_approved(w: World) -> None:
    m = Api(w.m)
    g = f8.product_grades()
    L = f"{Q}/deviation-permits"
    data = _permit_data(w, g)
    used = QualitySpecRevision.objects.get(pk=data["spec_revision_id"])
    draft = f8.spec_revision(used.spec, no=2)
    m.no(L, {**data, "spec_revision_id": str(draft.pk)}, (*CONFLICT, "NO_APPROVED_SPEC"))
    p = m.do(L, data)
    f8.end_revision(used, "RETIRED")
    m.no(f"{L}/{{{PERMIT}}}/submit", note, (*CONFLICT, "NO_APPROVED_SPEC"), p[PERMIT], p["row_version"])


# ------------------------------------------------------------------------------------------- gates
def test_the_open_questions_are_closed_on_records_in_the_right_state(w: World) -> None:
    a = Api(w.a)
    material = f8.grade(applies_to="MATERIAL")
    other = f8.submit(f8.permit(valid_from=db_now() - DAY, valid_to=db_now() + DAY))
    qa = {"capacity": "QA", **note}
    dec = "DEC-019"
    rows: list[tuple[str, Any, dict[str, Any], str, str | None, str]] = [
        (f"{Q}/grades/{{{GRADE}}}/approve", material, note, "GRADE_POLICY_NOT_DECIDED", dec, "DEC-019-Q2"),
        (f"{Q}/deviation-permits/{{{PERMIT}}}/approve", other, qa, "DEVIATION_KIND_NOT_DECIDED", None,
         "N8-8"),
    ]  # fmt: skip
    for tpl, obj, sent, why, decision, named in rows:
        obj.refresh_from_db()
        version = obj.row_version
        out = a.no(tpl, sent, (409, "RULE_NOT_APPROVED", why), obj.pk, version)
        assert out.get("decision_id") == decision and named in out["detail"], out
        obj.refresh_from_db()
        assert obj.row_version == version


def test_a_lower_grade_is_approved_by_two_people_as_the_product_ships(w: World) -> None:
    """DEC-019 Q6 (employer card, 2026-12-23 04:34 UTC): quality and commercial, two people, with consent."""
    g = f8.product_grades()
    window: dict[str, Any] = {"valid_from": db_now() - DAY, "valid_to": db_now() + DAY}
    approve = f"{Q}/deviation-permits/{{{PERMIT}}}/approve"
    qa, commercial = {"capacity": "QA", **note}, {"capacity": "COMMERCIAL", **note}
    p = f8.submit(f8.permit(g["A"], g["B"], **window))
    both = Api(holder("quality_manager", "commercial_manager"))
    first = both.do(approve, qa, p.pk, p.row_version)
    assert (first["state"], first["missing_capacities"]) == ("SUBMITTED", ["COMMERCIAL"])
    both.no(approve, commercial, (403, "SELF_APPROVAL_FORBIDDEN", "APPROVER_ALREADY_APPROVED"), p.pk,
            first["row_version"])  # fmt: skip
    Api(w.a).no(approve, commercial, (403, "ACCESS_DENIED", "DEVIATION_CAPACITY_NOT_HELD"), p.pk,
                first["row_version"])  # fmt: skip
    last = Api(w.com).do(approve, commercial, p.pk, first["row_version"])
    assert (last["state"], last["missing_capacities"]) == ("APPROVED", [])
    bare = f8.submit(f8.permit(g["A"], g["B"], customer_consent_document_revision=None, **window))
    Api(w.a).no(approve, qa, (*CONFLICT, "DEVIATION_CONSENT_MISSING"), bare.pk, bare.row_version)


# ------------------------------------------------------------------------------------------- evidence, later
def test_evidence_is_a_clean_file_that_the_caller_may_see(w: World) -> None:
    op = Api(w.op)
    L = f"{Q}/defect-reports"
    data = {"description_fa": NOTE}
    waiting = f8.clean_file(w.op.user, clean=False)
    refused = (409, "FILE_NOT_RELEASED", "EVIDENCE_NOT_CLEAN")
    op.no(L, {**data, "evidence_document_revision_ids": [str(waiting.pk)]}, refused)
    op.no(L, {**data, "evidence_document_revision_ids": [str(uuid.uuid4())]}, MISSING)
    op.no(L, {**data, "evidence_document_revision_ids": files(w.nobody)}, MISSING)  # of somebody else
    op.no(L, {**data, "evidence_document_revision_ids": files(w.op) * 2}, (*BAD, None))
    op.no(L, {**data, "evidence_document_revision_ids": ["x"]}, (*BAD, None))
    mine = files(w.op, 2)
    assert set(
        op.do(L, {**data, "evidence_document_revision_ids": mine})["evidence_document_revision_ids"]
    ) == set(mine)


def test_a_field_of_a_later_phase_is_refused_by_name(w: World) -> None:
    m = Api(w.m)
    some = str(uuid.uuid4())
    want = (*CONFLICT, "UPSTREAM_PHASE_NOT_AVAILABLE")
    out = m.no(f"{Q}/defect-reports", {"description_fa": NOTE, "work_batch_id": some}, want)
    assert out["errors"][0]["field"] == "work_batch_id"
    data = {"subject_kind": "SERIAL", "serial_id": str(f8.a_serial().pk), "severity": "MINOR",
            "title_fa": NOTE, "description_fa": NOTE}  # fmt: skip
    for name in ("work_batch_id", "qc_submission_id", "inspection_id"):
        out = m.no(f"{Q}/ncrs", {**data, name: some}, want)
        assert out["errors"][0]["field"] == name
    m.no(f"{Q}/ncrs", {**data, "subject_kind": "WORK_BATCH", "serial_id": None}, want)
    case = f8.ncr()
    sent = {"containment_note": NOTE, "product_hold_id": some}
    m.no(f"{Q}/ncrs/{{{NCR}}}/contain", sent, want, case.pk, case.row_version)
    assert m.do(f"{Q}/ncrs", {**data, "work_batch_id": None})["state"] == "OPEN"


# ------------------------------------------------------------------------------------------- scope (IDOR)
def test_a_foreign_record_and_an_unknown_one_look_the_same(w: World) -> None:
    op = Api(w.op)
    L = f"{Q}/defect-reports"
    mine, foreign = f8.defect_report(created_by=w.op.user), f8.defect_report()
    assert [x[REPORT] for x in op.get(L)["items"]] == [str(mine.pk)]
    assert {x[REPORT] for x in Api(w.a).get(L)["items"]} == {str(mine.pk), str(foreign.pk)}
    case = f8.investigated()
    act = f8.action(case, owner=w.o.user)
    with transaction.atomic():
        f8.approve_plan(case)
    act.refresh_from_db()
    sent = {**note, "evidence_document_revision_ids": files(w.op)}
    tpl = f"{Q}/capa-actions/{{{ACTION}}}/complete"
    answers = []
    for record in (act.pk, uuid.uuid4()):
        out = op.no(tpl, sent, MISSING, record, act.row_version)
        answers.append({k: v for k, v in out.items() if k not in ("request_id", "instance")})
    assert answers[0] == answers[1]


def test_a_unit_scope_reaches_no_quality_record(w: World) -> None:
    """Quality records name no unit, so a grant limited to a unit reaches none of them (fail closed)."""
    c = Api(with_roles("syn_quality_all", scope_kind="ORG_UNIT", scope_unit=org_unit()))
    ser = f8.a_serial()
    draft = f8.spec_revision()
    plan = f8.sample_plan_revision()
    records = {
        f"{Q}/specs/{{{SPEC}}}": draft.spec,
        f"{Q}/specs/{{{SPEC}}}/revisions": draft.spec,
        f"{Q}/spec-revisions/{{{SPEC_REV}}}": draft,
        f"{Q}/sample-plans/{{{PLAN}}}/revisions": plan.sample_plan,
        f"{Q}/sample-plan-revisions/{{{PLAN_REV}}}": plan,
        f"{Q}/defects/{{{DEFECT}}}": f8.defect(),
        f"{Q}/ncrs/{{{NCR}}}": (case := f8.investigated(serial=ser)),
        f"{Q}/capa-actions/{{{ACTION}}}": f8.action(case),
        f"{Q}/deviation-permits/{{{PERMIT}}}": f8.permit(),
    }
    full = Api(w.a)
    for tpl, obj in records.items():
        full.get(tpl, obj.pk)
        assert c.get(tpl, obj.pk, want=404)["code"] == "NOT_FOUND"
    for name in ("grades", "specs", "sample-plans", "defects", "defect-reports", "ncrs", "capa-actions",
                 "deviation-permits"):  # fmt: skip
        assert c.get(f"{Q}/{name}")["items"] == [], name
    case.refresh_from_db()
    edit = {"title_fa": NOTE}
    c.no(f"{Q}/ncrs/{{{NCR}}}", edit, MISSING, case.pk, case.row_version, "patch")
    c.no(
        f"{Q}/defects", {"code": "SYN-U", "name_fa": NOTE, "applies_to": "BOTH", "severity": "MINOR"}, MISSING
    )


# ------------------------------------------------------------------------------------------- paging
def test_pages_filters_and_their_validation(w: World) -> None:
    a = Api(w.a)
    L = f"{Q}/ncrs"
    ser = f8.a_serial()
    made = [f8.ncr(ser) for _ in range(5)]
    seen: list[str] = []
    cursor: dict[str, Any] = {}
    while True:
        page = a.get(L, page_size=2, **cursor)
        assert len(page["items"]) <= 2
        seen += [x[NCR] for x in page["items"]]
        if page["page"]["next_cursor"] is None:
            break
        cursor = {"cursor": page["page"]["next_cursor"]}
    newest = QualityNcr.objects.order_by("-created_at", "-pk").values_list("pk", flat=True)
    assert seen == [str(pk) for pk in newest] and len(seen) == len(made)
    for name, value in (
        ("cursor", "tampered"),
        ("state", "SYN"),
        ("severity", "minor"),
        ("serial_id", "x"),
        ("material_lot_id", "1"),
    ):
        out = a.get(L, want=400, **{name: value})
        assert out["code"] == "VALIDATION_FAILED", (name, out)
    for path, name in (("grades", "status"), ("specs", "subject"), ("specs", "customer_id"),
                       ("defects", "severity"), ("defect-reports", "status"), ("capa-actions", "mine"),
                       ("capa-actions", "ncr_id"), ("deviation-permits", "state")):  # fmt: skip
        assert a.get(f"{Q}/{path}", want=400, **{name: "SYN"})["errors"][0]["field"] == name


# ------------------------------------------------------------------------------------------- cross-cutting
@override_settings(
    ALEEKHAN_THROTTLE_RATES={
        "anon": "1000/min",
        "principal": "3/min",
        "health": "1000/min",
        "login_ip": "1000/min",
        "login_user": "1000/min",
    }
)
def test_rate_limit_and_request_id(w: World) -> None:
    c, tpl = session_client(w.a.user), f"{Q}/grades"
    rid = str(uuid.uuid4())
    assert get(c, tpl, HTTP_X_REQUEST_ID=rid)["X-Request-ID"] == rid
    for _ in range(2):
        assert get(c, tpl).status_code == 200
    r = get(c, tpl)
    assert (r.status_code, code(r)) == (429, "RATE_LIMITED") and int(r["Retry-After"]) >= 1
    oc.validate_response(tpl, "get", r)
    assert get(session_client(w.m.user), tpl).status_code == 200  # a bucket per person


def test_no_criterion_name_or_note_reaches_a_log_line_or_an_event(
    w: World, caplog: pytest.LogCaptureFixture
) -> None:
    secret = "SYNTHETIC-MARK-7Q"
    m, a = Api(w.m), Api(w.a)
    g = f8.product_grades()["A"]
    rev, one = f"{Q}/spec-revisions/{{{SPEC_REV}}}", f"{Q}/ncrs/{{{NCR}}}"
    with caplog.at_level(logging.DEBUG):
        spec = {
            "code": secret,
            "title_fa": secret,
            "subject": "PRODUCT",
            "customer_id": str(f2.customer().pk),
        }
        s = m.do(f"{Q}/specs", spec)
        m.no(f"{Q}/specs", {**spec, "subject": secret}, (*BAD, None))
        r = m.do(f"{Q}/specs/{{{SPEC}}}/revisions", _content(g, secret), s["spec_id"])
        r = m.do(f"{rev}/submit", {"note": secret}, r["spec_revision_id"], r["row_version"])
        a.do(f"{rev}/approve", {"note": secret}, r["spec_revision_id"], r["row_version"])
        sent = {"subject_kind": "SERIAL", "serial_id": str(f8.a_serial().pk), "severity": "MINOR",
                "title_fa": secret, "description_fa": secret}  # fmt: skip
        n = m.do(f"{Q}/ncrs", sent)
        m.no(one, {"severity": secret}, (*BAD, None), n[NCR], n["row_version"], "patch")
        m.do(
            f"{one}/contain", {"containment_note": secret, "no_hold_reason": secret}, n[NCR], n["row_version"]
        )
        a.get(f"{Q}/specs")
        a.get(rev, r["spec_revision_id"])
    assert caplog.records
    for record in caplog.records:
        assert secret not in record.getMessage() and secret not in repr(record.__dict__), record.name
    events = list(OutboxEvent.objects.filter(aggregate_type__startswith="quality."))
    assert len(events) >= 6
    for event in events:
        assert secret not in repr(event.payload), event.event_type
        for name, value in event.payload.items():
            assert name in ("status", "state") or uuid.UUID(value), (event.event_type, name)


def test_the_validity_of_a_standard_follows_the_clock_of_the_database(w: World) -> None:
    """``approved_revision_id`` names the revision in force now, not one that starts later."""
    g = f8.product_grades()["A"]
    s = f8.spec()
    r = f8.spec_revision(s)
    f8.criterion(r, g)
    f8.submit(r)
    start = utc(db_now() + dt.timedelta(hours=1))
    a = Api(w.a)
    out = a.do(
        f"{Q}/spec-revisions/{{{SPEC_REV}}}/approve", {**note, "effective_from": start}, r.pk, r.row_version
    )
    assert out["status"] == "APPROVED"
    assert a.get(f"{Q}/specs/{{{SPEC}}}", s.pk)["approved_revision_id"] is None


def test_a_person_without_any_quality_role_learns_nothing(w: World) -> None:
    """403 on the permission, before the record is looked at: a real and an unknown id look the same."""
    c = Api(holder("employee"))
    real = f8.ncr()
    for record in (real.pk, uuid.uuid4()):
        assert c.get(f"{Q}/ncrs/{{{NCR}}}", record, want=403)["code"] == "ACCESS_DENIED"
