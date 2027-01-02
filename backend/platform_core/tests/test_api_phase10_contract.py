"""PHASE_10 / 10.4: the routes and request checks against ``docs/api/phase10-planned.yaml``, and every
operation once through its life over HTTP. SYNTHETIC data only (``phase10_world``)."""

from __future__ import annotations

import json
import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.db.models.functions import Now

from platform_core.analytics import policy as metric_policy
from platform_core.analytics.models import MetricRevision, MetricSnapshot
from platform_core.api.phase01.common import BODIES
from platform_core.api.phase10.bodies import PHASE10_BODIES
from platform_core.api.phase10.common import WRITES, PayReadView, PayView, Phase10View
from platform_core.api.throttling import LabourRunThrottle, PayViewThrottle, PayWriteThrottle
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import holder as role_holder
from platform_core.engineering.opc_models import ResourceClass
from platform_core.hr import pay, policy
from platform_core.models import IdempotencyRecord
from platform_core.tests import openapi_contract as oc
from platform_core.tests import phase10_world as w
from platform_core.tests import test_phase10_metrics_engine as metrics_test
from platform_core.tests.authz_urls import production_routes
from platform_core.tests.phase10_api import (
    OPS,
    PAY,
    WAITING,
    Session,
    body_for,
    body_name,
    call,
    declared,
    names_of,
    resolved,
    version_for,
)
from platform_core.tests.test_api_phase02_contract import _check_field
from platform_core.workforce.models import SkillValidity

API = "/api/v1"
TEXT = "synthetic note"
db = pytest.mark.django_db(transaction=True)
YES = {"decision": "APPROVE", "note": TEXT}


@pytest.fixture
def http(api_db: None, clear_cache: None) -> None:
    from platform_core.tests import phase06_world

    phase06_world.catalogue()


# ------------------------------------------------------------------------------------------------ static
def _routes() -> dict[str, Any]:
    import re

    out = {}
    for route, view in production_routes():
        path = "/" + re.sub(r"<\w+:(\w+)>", r"{\1}", route).removeprefix("api/v1/").lstrip("/")
        if path.startswith(oc.PHASE10_PREFIXES) and path not in oc.spec()["paths"]:
            out[path] = view
    return out


def test_the_routes_are_those_of_the_contract_and_ask_for_its_permission() -> None:
    routes = _routes()
    assert set(routes) == {path for _m, path, _op in OPS.values()} == oc.phase10_paths()
    assert WAITING == {"getPerformanceSummary"} and len(OPS) == 50
    for path, view in routes.items():
        assert issubclass(view, Phase10View), path
        asked = {m: (op_id, op) for op_id, (m, p, op) in OPS.items() if p == path}
        assert {m for m in ("get", "post", "put", "patch", "delete") if hasattr(view, m)} == set(asked), path
        for method, (op_id, op) in asked.items():
            action = view.write_action if method == "post" and view.write_action else view.required_action
            assert action == op["x-aleekhan-permission"], op_id
            limit = op.get("x-aleekhan-rate-limit")
            assert issubclass(view, PayView) is (op_id in PAY), op_id
            assert (PayWriteThrottle in view.throttle_classes) is (path.startswith("/hr/pay") and not (
                limit == "pay_view")), op_id  # fmt: skip
            assert (PayViewThrottle in view.throttle_classes) is (limit == "pay_view"), op_id
            assert issubclass(view, PayReadView) is (limit == "pay_view"), op_id
            assert (LabourRunThrottle in view.throttle_classes) is (limit == "labour_run"), op_id


def test_the_writes_are_those_of_the_contract() -> None:
    writes = {i for i, (_m, _p, op) in OPS.items() if "IdempotencyKey" in names_of(op)}
    assert writes == set(WRITES)
    for op_id, spec in WRITES.items():
        op = OPS[op_id][2]
        assert spec.versioned is ("IfMatch" in names_of(op)), op_id
        assert spec.created is ("201" in op["responses"]), op_id
        assert spec.body == body_name(op), op_id
    named = {body_name(op) for _m, _p, op in OPS.values()} - {None}
    assert named == set(PHASE10_BODIES) and not named & set(BODIES)


def test_the_body_specs_are_the_request_schemas() -> None:
    from platform_core.tests.phase10_api import _inline_all
    from platform_core.tests.test_api_contract_planned_phase10 import _schemas

    for name, spec in PHASE10_BODIES.items():
        schema = _schemas()[name]
        assert schema["additionalProperties"] is False
        assert set(spec) == set(schema["properties"]), name
        assert {k for k, one in spec.items() if one.required} == set(schema.get("required", [])), name
        for prop, one in spec.items():
            _check_field(f"{name}.{prop}", one, _inline_all(schema["properties"][prop]))


# ------------------------------------------------------------------------------------------ every operation
COSTING = {i for i, (_m, p, _o) in OPS.items() if p.startswith("/costing/")}
HR = {i for i, (_m, p, _o) in OPS.items() if p.startswith("/hr/")}
METRICS = {i for i, (_m, p, _o) in OPS.items() if p.startswith("/analytics/")}


@db
def test_every_costing_operation(http: None, monkeypatch: pytest.MonkeyPatch) -> None:
    w.close_policy(monkeypatch)
    seen: set[str] = set()
    one, two = (Session.of(w.holder(*w.COSTING, w.PAYROLL), seen=seen) for _ in range(2))
    world = w.world()

    card = one.do("createCostRateCard", {
        "code": "SYN-HTTP", "name_fa": "کارت ساختگی", "kind": "MACHINE",
        "resource_class_id": str(f5.resource_class("MACHINE_CLASS").pk),
    })  # fmt: skip
    assert card["id"] in [c["id"] for c in one.ask("listCostRateCards")["items"]]
    proposal = {"amount_rial": "5.25", "effective_from": "2020-01-01", "reason": TEXT}
    rate = one.do("proposeCostRateRevision", proposal, target=card["id"])
    one.fail("decideCostRateRevision", YES, status=403, reason="APPROVER_IS_MAKER", target=rate["id"],
             version=1)  # fmt: skip
    assert two.do("decideCostRateRevision", YES, target=rate["id"], version=1)["status"] == "APPROVED"
    shown = one.ask("listCostRateRevisions", target=card["id"])["items"]
    assert [(r["amount_rial"], r["status"]) for r in shown] == [("5.25", "APPROVED")]
    (item,) = one.ask("listLabourRateRuns")["items"]  # of the labour rate of the world: one member
    assert (item["hidden"], item["hidden_reason"]) == (True, "SMALL_GROUP")

    line = world.line
    price = one.do("proposeMaterialPrice", {
        "material_id": str(line.material_id), "uom_id": line.qty_uom_id, "basis": "AGREED_STANDARD",
        "amount_rial": "8", "effective_from": "2098-05-01", "reason": TEXT,
    })  # fmt: skip
    two.do("decideMaterialPrice", YES, target=price["id"], version=price["row_version"])
    found = one.ask("listMaterialPrices", query={"material_id": str(line.material_id)})["items"]
    assert len(found) == 2 and one.ask("listMaterialPrices", query={"material_id": str(uuid.uuid4())})[
        "items"] == []  # fmt: skip

    groups = one.ask("listCostSkillGroups", query={"page_size": 100})["items"]
    assert groups and {g["id"] for g in groups} == {
        str(pk) for pk in ResourceClass.objects.filter(kind="SKILL").values_list("pk", flat=True)
    }

    (basis,) = one.ask("listEstimateBases")["items"]
    assert [basis["id"], basis["bom_revision_id"], basis["opc_revision_id"]] == [
        world.body[f"{name}_revision_id"] for name in ("style", "bom", "opc")
    ]

    est = one.do("createEstimate", world.body)
    assert not {"lines", "total_amount_rial"} & set(est)  # the answer of a write holds no cost
    resp = call(two.client, "getEstimate", target=est["id"])
    shown = json.loads(resp.content)
    assert (shown["total_amount_rial"], shown["unit_cost_rial"]) == ("216.8", "72.2667")
    seen.add("getEstimate")
    query = {"style_revision_id": world.body["style_revision_id"]}
    assert [e["id"] for e in one.ask("listEstimates", query=query)["items"]] == [est["id"]]
    owner = Session.of(role_holder("owner_admin"), seen=seen)  # one member behind the labour rate (P10-D16)
    est = owner.do("reviewEstimate", {"note": TEXT}, target=est["id"], version=est["row_version"])

    customer = str(f2.customer().pk)
    offer = {"estimate_id": est["id"], "unit_price_rial": "100", "margin_basis": TEXT}
    quote = one.do("createQuote", {"customer_id": customer, **offer})
    first = quote["revisions"][0]
    first = two.do("reviewQuoteRevision", {"note": TEXT}, target=first["id"], version=first["row_version"])
    until = {"valid_until": w.FAR.isoformat(), "note": TEXT}
    first = two.do("issueQuoteRevision", until, target=first["id"], version=first["row_version"])
    quote = one.ask("getQuote", target=quote["id"])
    assert quote["revisions"][0]["margin_amount_rial"] == "27.7333"
    second = one.do("createQuoteRevision", {**offer, "unit_price_rial": "90"}, target=quote["id"],
                    version=quote["row_version"])  # fmt: skip
    assert (second["revision_no"], second["status"]) == (2, "DRAFT")
    gone = two.do("withdrawQuoteRevision", {"reason": TEXT}, target=first["id"], version=first["row_version"])
    assert gone["status"] == "WITHDRAWN"
    assert [q["id"] for q in one.ask("listQuotes", query={"customer_id": customer})["items"]] == [quote["id"]]
    assert seen == COSTING


@db
def test_every_hr_operation(http: None, monkeypatch: pytest.MonkeyPatch, settings: Any) -> None:
    settings.ALEEKHAN_THROTTLE_RATES = dict.fromkeys(settings.ALEEKHAN_THROTTLE_RATES, "9999/s")
    monkeypatch.setattr(policy, "SKILL_LEVELS", frozenset(range(1, 6)))  # TEST-ONLY, P10-D6 is open
    seen: set[str] = set()
    hr = ("hr.skill.read", "hr.skill.manage", "hr.skill.approve", "hr.labour_rate.run")
    ask = ("hr.payroll_request.create", "hr.payroll_request.read")
    one, two = Session.of(w.holder(*hr, *ask), seen=seen), Session.of(w.holder(*hr), seen=seen)
    member, skill = f5.member(), f5.resource_class("SKILL")
    mine = {"member_id": str(member.pk)}
    sv = SkillValidity.objects.create(
        member=member, resource_class=skill, skill_status="LEARNER", valid_from=f.D0, proposed_by=user()
    )
    level = one.do("proposeSkillAssessment", {
        "skill_validity_id": str(sv.pk), "level": 3, "assessed_on": "2020-01-01", "review_due": "2021-01-01",
    })  # fmt: skip
    level = two.do("decideSkillAssessment", YES, target=level["id"], version=level["row_version"])
    assert one.ask("listSkillAssessments", query=mine)["items"] == [level]

    assert one.ask("listHrMembers")["items"] == [
        {"id": str(member.pk), "member_name": member.display_label, "active": True, "skills": []}
    ]  # a proposed skill is no skill yet
    SkillValidity.objects.filter(pk=sv.pk).update(status="APPROVED", decided_by=user(), decided_at=Now())
    f5.resource_class("MACHINE_CLASS")
    (shown,) = one.ask("listHrMembers")["items"]
    assert shown["skills"] == [{"skill_validity_id": str(sv.pk), "resource_class_id": str(skill.pk)}]
    assert str(skill.pk) in [g["id"] for g in one.ask("listHrSkillGroups")["items"]]
    assert ResourceClass.objects.filter(kind="SKILL").count() == len(one.ask("listHrSkillGroups")["items"])

    cert = one.do("createCertificate", {
        **mine, "resource_class_id": str(skill.pk), "title": "گواهی ساختگی", "issued_on": "2020-01-01",
    })  # fmt: skip
    cert = two.do("revokeCertificate", {"reason": TEXT}, target=cert["id"], version=cert["row_version"])
    assert cert["status"] == "REVOKED" and one.ask("listCertificates", query=mine)["items"] == [cert]

    course = one.do("createTrainingRecord", {
        **mine, "title": "دوره ساختگی", "started_on": "2020-02-01", "result": "IN_PROGRESS",
    })  # fmt: skip
    done = {"result": "PASSED", "ended_on": "2020-03-01"}
    course = one.do("completeTrainingRecord", done, target=course["id"], version=course["row_version"])
    assert course["result"] == "PASSED" and one.ask("listTrainingRecords", query=mine)["items"] == [course]

    # the runs that work are in test_phase10_labour
    run = {"resource_class_id": str(skill.pk), "as_of": "2019-01-01"}  # before the skill
    one.fail("createLabourRateRun", run, status=400, reason="LABOUR_GROUP_EMPTY")
    assert one.fail("createLabourRateRun", {}, status=400)

    stages = [Session.of(w.holder("hr.payroll_request.decide", p), seen=seen)
              for p in pay.STAGE_PERMISSION.values()]  # fmt: skip
    reader = Session.of(w.holder("hr.payroll.read", "hr.payroll_request.read"), seen=seen)
    draft = {**mine, "proposed_salary_value": "321.5", "effective_from": "2020-01-01", "reason": TEXT}
    req = one.do("createPayChangeRequest", draft)
    extra = one.do("createPayChangeRequest", {**draft, "effective_from": "2020-06-01"})
    assert one.do("withdrawPayChangeRequest", target=extra["id"], version=1)["stage"] == "WITHDRAWN"
    req = one.do("submitPayChangeRequest", target=req["id"], version=req["row_version"])
    for person in stages:
        req = person.do("decidePayChangeRequest", YES, target=req["id"], version=req["row_version"])
    assert req["stage"] == "EFFECTIVE"
    later = one.do("createPayChangeRequest", {**draft, "effective_from": "2090-01-01"})
    later = one.do("submitPayChangeRequest", target=later["id"], version=later["row_version"])
    for person in stages:
        later = person.do("decidePayChangeRequest", YES, target=later["id"], version=later["row_version"])
    why = {"reason": TEXT}
    later = one.do("requestPayChangeCancellation", why, target=later["id"], version=later["row_version"])
    gone = stages[2].do("decidePayChangeCancellation", YES, target=later["id"], version=later["row_version"])
    assert gone["stage"] == "CANCELLED"
    made = {req["id"], extra["id"], later["id"]}
    assert {r["id"] for r in one.ask("listPayChangeRequests")["items"]} == made
    shown = reader.ask("getPayChangeRequest", {"purpose": TEXT}, target=req["id"])
    assert (shown["proposed_salary_value"], len(shown["decisions"])) == ("321.5", 3)
    records = reader.ask("getMemberPay", {"purpose": TEXT}, target=member.pk)["records"]
    assert [r["salary_value"] for r in records] == ["321.5"]
    assert seen == HR - {"createLabourRateRun"}


@db
def test_every_metric_operation(http: None, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: set[str] = set()
    one, two = (Session.of(w.holder(*metrics_test.METRIC), seen=seen) for _ in range(2))
    body = metrics_test.BODY
    # as shipped: no approved source, no approved dimension
    one.fail("proposeMetricRevision", body, status=409)
    w.approve_metric_names(monkeypatch)
    rev = one.do("proposeMetricRevision", body)
    rev = two.do("decideMetricRevision", YES, target=rev["id"], version=rev["row_version"])
    rev = two.do("publishMetricRevision", target=rev["id"], version=rev["row_version"])
    assert one.ask("listMetrics")["items"] == [rev]
    ask = {"metric_code": "syn_metric", "period_from": "2020-01-01", "period_to": "2020-01-31"}
    assert one.ask("queryMetric", ask)["items"] == []  # nothing stored is not a zero
    row = MetricRevision.objects.get(pk=rev["id"])
    for name, value in (("A", "1.5"), ("B", "4")):
        metrics_test.store(row, metrics_test.computed(*metrics_test.rows(value)), line=name)
    got = one.ask("queryMetric", {**ask, "dimensions": ["line"]})["items"]
    assert sorted((*p["points"][0]["dimension_values"], p["points"][0]["value"]) for p in got) == [
        ("A", "1.5"), ("B", "4"),
    ]  # fmt: skip
    snap = MetricSnapshot.objects.first()
    assert snap is not None
    assert one.ask("getMetricLineage", target=snap.pk)["hidden_row_count"] == 1  # SOURCE_READ is empty
    assert two.do("retireMetricRevision", target=rev["id"], version=rev["row_version"])["status"] == "RETIRED"
    one.fail("queryMetric", ask, status=409)
    assert seen == METRICS


# ------------------------------------------------------------------------------------------------ requests
@db
def test_every_body_is_strict(http: None, settings: Any) -> None:
    """Unknown, missing, reserved and wrongly typed fields, no object, no JSON, and a body where none is
    asked: 400 before anything is stored, and the typed text is not repeated."""
    settings.ALEEKHAN_THROTTLE_RATES = dict.fromkeys(settings.ALEEKHAN_THROTTLE_RATES, "9999/s")
    who = Session.of(w.holder(*w.PERMISSIONS))
    typed_text = "987654"
    for op_id, (method, _path, _op) in OPS.items():
        if method == "get":
            continue
        good, kw = body_for(op_id), version_for(op_id)

        def bad(body: Any, op_id: str = op_id, kw: dict[str, Any] = kw, **more: Any) -> list[str]:
            stored = IdempotencyRecord.objects.count()
            got = call(who.client, op_id, body, **{**kw, **more})
            assert IdempotencyRecord.objects.count() == stored, op_id
            text = got.content.decode()
            assert got.status_code == 400 and typed_text not in text, (op_id, body, text)
            assert "VALIDATION_FAILED" in text
            return [e["field"] for e in json.loads(text).get("errors", [])]

        # an unknown record: the good body is accepted and nothing is found (or its rule is not approved)
        assert call(who.client, op_id, good, **kw).status_code in (404, 409, 400, 201), op_id
        for extra in ("zzz", "id", "row_version", "status", "created_by", "request_id", "expected_version",
                      "caller", "member_name"):  # fmt: skip
            assert bad({**good, extra: typed_text}) == ["body"], op_id
        for odd in (typed_text, f"a{typed_text}", "pay\x00", "\ud800", "حقوق"):
            assert bad({**good, odd: typed_text}) == ["body"], op_id
        for prop in good:
            if op_id == "proposeCostRateRevision" and prop == "amount_rial":
                continue
            assert prop in bad({k: v for k, v in good.items() if k != prop}), op_id
            for wrong in (None, 1.5, {"a": typed_text}, [[typed_text]], True):
                assert bad({**good, prop: wrong})[0].startswith(prop), (op_id, prop, wrong)
        assert bad([typed_text]) and bad(typed_text)
        bad(None, raw=b'{"' + typed_text.encode())
        bad(None, raw=b"\xff\xfe")


@db
def test_exactly_one_source_of_a_rate_and_reserved_text_fields(http: None) -> None:
    who = Session.of(w.holder(*w.PERMISSIONS))
    base = {"effective_from": "2020-01-01", "reason": TEXT}
    both = {**base, "amount_rial": "1", "labour_rate_run_id": str(uuid.uuid4())}
    for body in (base, both):
        got = who.fail("proposeCostRateRevision", body, status=400)
        assert {e["field"] for e in got["errors"]} == {"amount_rial", "labour_rate_run_id"}
    # a reason is not accepted and lost
    for op_id in ("submitPayChangeRequest", "withdrawPayChangeRequest", "publishMetricRevision",
                  "retireMetricRevision"):  # fmt: skip
        got = who.fail(op_id, {"reason": TEXT}, status=400, version=1)
        assert got["errors"] == [{"field": "body", "code": "UNKNOWN_FIELD"}], op_id


@db
def test_an_unknown_record_is_404(http: None) -> None:
    who = Session.of(w.holder(*w.PERMISSIONS))
    for op_id, (_method, path, _op) in OPS.items():
        if "{" in path:
            who.fail(op_id, body_for(op_id), status=404, reason="NOT_FOUND", **version_for(op_id))
            assert who.client.post(f"{API}{path.replace('{', '').replace('}', '')}").status_code == 404


def test_every_declared_success_names_its_headers() -> None:
    for op_id, (_method, _path, op) in OPS.items():
        good = declared(op, 201 if op_id in WRITES and WRITES[op_id].created else 200)
        assert good is not None
        headers = good.get("headers", {})
        if op_id in WRITES:
            assert "ETag" in headers or op_id == "createLabourRateRun", op_id
        if op_id in ("getMemberPay", "getPayChangeRequest"):
            assert "Cache-Control" in headers and resolved(headers["Cache-Control"])


# ------------------------------------------------------------------------------------------------ lists
@db
def test_the_lists_are_paged_and_name_the_next_page(http: None) -> None:
    who = Session.of(w.holder(*w.PERMISSIONS))
    for _ in range(5):
        f.rate_card("MACHINE")
    ids, cursor, sizes = [], None, []
    while True:
        page = who.ask("listCostRateCards", query={"page_size": 2, **({"cursor": cursor} if cursor else {})})
        ids += [c["id"] for c in page["items"]]
        sizes.append(len(page["items"]))
        assert page["page"]["page_size"] == 2
        cursor = page["page"]["next_cursor"]
        if cursor is None:
            break
    assert sizes == [2, 2, 1] and len(set(ids)) == 5 and ids == sorted(ids)
    assert who.ask("listCostRateCards", query={"page_size": 5})["page"]["next_cursor"] is None  # exactly full
    lists = [i for i, (_m, _p, op) in OPS.items() if "Cursor" in names_of(op)]
    assert len(lists) == 16
    for op_id in lists:
        for query in ({"page_size": "0"}, {"page_size": "9" * 5000}, {"page_size": "201"}, {"page_size": "x"},
                      {"cursor": "%%%"}, {"cursor": "x" * 500}, {"cursor": "حقوق"}):  # fmt: skip
            who.fail(op_id, status=400, query=query)
    for op_id, name in (("listMaterialPrices", "material_id"), ("listEstimates", "style_revision_id"),
                        ("listQuotes", "customer_id"), ("listCertificates", "member_id")):  # fmt: skip
        who.fail(op_id, status=400, query={name: "x"})


@db
def test_the_lineage_is_paged(http: None, monkeypatch: pytest.MonkeyPatch) -> None:
    from types import MappingProxyType

    from platform_core.analytics import metrics

    w.approve_metric_names(monkeypatch)
    monkeypatch.setattr(
        metrics, "SOURCE_READ", MappingProxyType({metrics_test.CLASS: "commercial.order.read"})
    )
    maker, checker = w.holder(*metrics_test.METRIC), w.holder(*metrics_test.METRIC)
    rev = metrics_test.publish(checker, metrics_test.decide(checker, metrics_test.propose(maker)))
    snap, _ = metrics_test.store(rev, metrics_test.computed(*metrics_test.rows("1", "2", "3")))
    reader = Session.of(w.holder("analytics.metric.read", "commercial.order.read"))
    first = reader.ask("getMetricLineage", target=snap.pk, query={"page_size": 2})
    assert len(first["rows"]) == 2 and first["page"]["next_cursor"]
    rest = reader.ask("getMetricLineage", target=snap.pk,
                      query={"page_size": 2, "cursor": first["page"]["next_cursor"]})  # fmt: skip
    assert sorted(Decimal(r["contribution"]) for r in first["rows"] + rest["rows"]) == [1, 2, 3]
    assert rest["page"]["next_cursor"] is None
    # REV-1101: a name taken off the list closes the lineage and the query of what was made with it
    monkeypatch.setattr(metric_policy, "SOURCES", frozenset())
    reader.fail("getMetricLineage", status=409, target=snap.pk)
    ask = {"metric_code": "syn_metric", "period_from": "2020-01-01", "period_to": "2020-01-31"}
    reader.fail("queryMetric", ask, status=409)
