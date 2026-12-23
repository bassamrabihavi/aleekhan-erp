"""PHASE_10 / 10.4: who may call what over HTTP, and what a caller sees. The real roles are tested in
``test_phase10_matrix``. SYNTHETIC roles, people and values only (``phase10_world``)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from platform_core.authz.policy import Caller
from platform_core.costing import p10common, read
from platform_core.costing.models import Quote, QuoteRevision
from platform_core.devtools import phase01_factories as f1
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.devtools.phase02_engine import Who
from platform_core.engineering.opc_models import OpcOperation
from platform_core.hr import pay
from platform_core.hr.models import PayAccessLog
from platform_core.identity.models import Permission, RoleAssignment
from platform_core.material.models import MaterialUomConversion
from platform_core.models import AuditEvent, IdempotencyRecord, OutboxEvent
from platform_core.tests import phase01_api as api
from platform_core.tests import phase10_world as w
from platform_core.tests import test_phase10_engine_services as engine
from platform_core.tests.phase10_api import (
    OPS,
    PAY,
    Session,
    body_for,
    call,
    client_of,
    names_of,
    version_for,
)

D = Decimal
db = pytest.mark.django_db(transaction=True)


@pytest.fixture
def http(api_db: None, clear_cache: None) -> None:
    from platform_core.tests import phase06_world

    phase06_world.catalogue()


def scoped(*permissions: str) -> Who:
    """The same permissions, but only inside one organisation unit."""
    role = RoleAssignment.objects.get(user=w.holder(*permissions).user).role
    who = person()
    give_role(who, role.code, scope_kind="ORG_UNIT", scope_unit=f1.org_unit())
    return Who(who, caller(who))


def everything(c: Any, op_id: str) -> Any:
    return call(c, op_id, body_for(op_id), **version_for(op_id))


# ------------------------------------------------------------------------------------------------ matrix
@db
def test_without_a_role_every_operation_is_403(http: None) -> None:
    """The state after migration 1004: the roles exist, and no person holds one (DEC-003)."""
    ours = {op["x-aleekhan-permission"] for _m, _p, op in OPS.values()} | set(pay.STAGE_PERMISSION.values())
    assert Permission.objects.filter(action__in=ours).count() == len(ours)
    assert not RoleAssignment.objects.filter(role__code__in=list(w.MATRIX.ROLES)).exists()
    nobody = person()
    client = api.session_client(nobody)
    for op_id in OPS:
        got = everything(client, op_id)
        assert (got.status_code, api.code(got)) == (403, "ACCESS_DENIED"), op_id
        # the permission comes before the key, the version and the body
        assert call(client, op_id, {"zzz": 1}, HTTP_IDEMPOTENCY_KEY="x").status_code == 403
        assert call(Client(), op_id).status_code == 401
    assert not IdempotencyRecord.objects.exists() and not PayAccessLog.objects.exists()
    denied = AuditEvent.objects.filter(outcome="DENIED", action__startswith="hr.pay")
    assert denied.count() == 2 * len(PAY) and set(denied.values_list("actor_id", flat=True)) == {nobody.pk}
    assert api.get(client, "/hr/performance-summary").status_code == 404


@db
def test_each_operation_needs_its_own_permission_and_a_fresh_mfa(http: None) -> None:
    full = w.holder(*w.PERMISSIONS)
    stale = client_of(full, mfa=False)
    without = {
        action: api.session_client(w.holder(*(p for p in w.PERMISSIONS if p != action)).user)
        for action in {op["x-aleekhan-permission"] for _m, _p, op in OPS.values()}
    }
    for op_id, (_m, _p, op) in OPS.items():
        action = op["x-aleekhan-permission"]
        got = everything(without[action], op_id)
        assert (got.status_code, api.code(got)) == (403, "ACCESS_DENIED"), op_id
        assert call(without[action], op_id, {"zzz": 1}).status_code == 403, op_id
        got = everything(stale, op_id)
        if op.get("x-aleekhan-mfa-step-up"):
            assert (got.status_code, api.code(got)) == (401, "MFA_REQUIRED"), op_id
        else:
            assert got.status_code not in (401, 403), (op_id, got.content)
    assert not PayAccessLog.objects.exists()
    asks_mfa = {i for i in PAY if OPS[i][2].get("x-aleekhan-mfa-step-up")}
    denied = AuditEvent.objects.filter(outcome="DENIED", action__startswith="hr.pay")
    assert denied.filter(after__code="ACCESS_DENIED").count() == 2 * len(PAY)
    assert denied.filter(actor_id=full.pk, after__code="MFA_REQUIRED").count() == len(asks_mfa) == 4


@db
def test_outside_the_global_scope_a_list_is_empty_and_the_rest_404(http: None) -> None:
    world = w.world()
    f.pay_request()
    f.assessment()
    who = api.session_client(scoped(*w.PERMISSIONS).user)
    empty = 0
    for op_id, (_m, path, op) in OPS.items():
        got = everything(who, op_id)
        if "Cursor" in names_of(op) and "{" not in path and op_id != "listPayChangeRequests":
            assert got.status_code == 200 and api.body(got)["items"] == [], op_id
            assert api.body(got)["page"]["next_cursor"] is None
            empty += 1
        else:
            assert (got.status_code, api.code(got)) == (404, "NOT_FOUND"), (op_id, got.content)
    assert empty == 9
    assert world.labour is not None
    assert call(who, "listCostRateRevisions", target=world.labour.card_id).status_code == 404
    assert not PayAccessLog.objects.exists() and not IdempotencyRecord.objects.filter(
        endpoint__contains="Pay").exists()  # fmt: skip


@db
def test_pay_needs_the_permission_of_the_stage_and_of_the_value(http: None) -> None:
    req = f.pay_request()
    f.submit_pay(req)
    req.refresh_from_db()
    general = Session.of(w.holder(pay.DECIDE))
    yes = {"decision": "APPROVE", "note": "x"}
    general.fail("decidePayChangeRequest", yes, status=404, target=req.pk, version=req.row_version)
    hr = Session.of(w.holder(pay.DECIDE, "hr.payroll_hr.decide"))
    hr.fail("decidePayChangeRequest", yes, status=404, target=req.pk, version=req.row_version)
    for only in (pay.READ, pay.PAY_READ):
        who = Session.of(w.holder(only))
        who.fail("getPayChangeRequest", {"purpose": "x"}, status=403, target=req.pk)
    assert not PayAccessLog.objects.exists()
    assert AuditEvent.objects.filter(outcome="DENIED", after__code="ACCESS_DENIED").count() == 2
    assert AuditEvent.objects.filter(outcome="DENIED", after__code="NOT_FOUND").count() == 2


# ------------------------------------------------------------------------------------------------ fields
COST = {"total_amount_rial", "unit_cost_rial", "lines"}


@db
def test_hidden_fields_are_absent_and_a_restricted_figure_is_logged(
    http: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    w.close_policy(monkeypatch)
    world = w.world()  # one person behind the labour rate: the rate is that person's pay
    maker = Session.of(w.holder(*w.COSTING))
    est = maker.do("createEstimate", world.body)
    second = maker.do("createEstimate", world.body)
    maker.do("createQuote", {
        "customer_id": str(f2.customer().pk), "estimate_id": est["id"], "unit_price_rial": "100",
        "margin_basis": "synthetic",
    })  # fmt: skip
    blind, paid = Session.of(w.holder(*w.BLIND)), Session.of(w.holder(*w.COSTING, w.PAYROLL))
    stale = Session.of(paid.who, mfa=False)
    assert world.labour is not None
    card = world.labour.card_id
    for who in (blind, maker, stale):
        assert not COST & set(who.ask("getEstimate", target=est["id"]))
        assert all(not COST & set(e) for e in who.ask("listEstimates")["items"])
        rev = who.ask("listQuotes")["items"][0]["revisions"][0]
        assert not {"margin_amount_rial", "margin_basis"} & set(rev) and rev["unit_price_rial"] == "100"
        assert "amount_rial" not in who.ask("listCostRateRevisions", target=card)["items"][0]
    assert not PayAccessLog.objects.exists()
    shown = paid.ask("getEstimate", target=est["id"])
    assert set(shown) >= COST and PayAccessLog.objects.count() == 1
    # one row of a page of one: the next estimate is neither shown nor logged
    before = AuditEvent.objects.filter(action="costing.restricted_rate.read").count()
    page = paid.ask("listEstimates", query={"page_size": 1})
    assert len(page["items"]) == 1 and page["page"]["next_cursor"]
    assert AuditEvent.objects.filter(action="costing.restricted_rate.read").count() == before + 1
    rest = paid.ask("listEstimates", query={"page_size": 1, "cursor": page["page"]["next_cursor"]})
    assert {page["items"][0]["id"], rest["items"][0]["id"]} == {est["id"], second["id"]}
    assert rest["page"]["next_cursor"] is None


@db
def test_a_line_names_its_operation_and_waiting_is_a_component(http: None) -> None:
    """With the shipped policy: whether waiting costs anything is open."""
    who = Session.of(w.holder(*w.COSTING, w.PAYROLL))
    world = w.world(wait={"wait_calendar_min": D(30)})
    est = who.do("createEstimate", world.body)
    lines = who.ask("getEstimate", target=est["id"])["lines"]
    named = {(ln["component"], _label(ln["opc_operation_id"])) for ln in lines}
    assert {("MATERIAL", None), ("LABOUR", "10"), ("MACHINE", "20")} <= named
    waiting = [ln for ln in lines if ln["component"] == "WAITING"]
    assert waiting and all(ln["input_unit"] == "waiting-minute" and ln["problem"] for ln in waiting)
    assert "waiting-minute" not in {ln["input_unit"] for ln in lines if ln["component"] != "WAITING"}


def _label(operation_id: str | None) -> str | None:
    return OpcOperation.objects.get(pk=operation_id).seq_label if operation_id else None


# -------------------------------------------------------------------------------------------- rules over HTTP
@db
def test_a_conversion_that_no_price_needs_does_not_block_an_order(
    http: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REV-1082."""
    w.close_policy(monkeypatch)
    world, by = w.world(), f1.user()
    small, unit = f4.uom("AREA"), world.line.qty_uom_id
    assert unit is not None
    row = MaterialUomConversion.objects.create(
        from_uom_id=unit, to_uom=small, factor=D(1_000_000), basis_note="synthetic", created_by=by
    )
    MaterialUomConversion.objects.filter(pk=row.pk).update(
        status="APPROVED", decided_by=f1.user(), decided_at=dt.datetime.now(dt.UTC)
    )
    who = Session.of(w.holder(*w.COSTING))
    est = who.do("createEstimate", {**world.body, "quantity": "10000"})
    assert est["completeness"] == "COMPLETE"


@db
def test_the_life_of_an_offer_at_the_end_of_its_validity(http: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """REV-1084: on its last valid day an offer is renewed on the same estimate, as documented (P10-D10 is
    open). Withdrawing an ended one answers EXPIRED."""
    w.close_policy(monkeypatch)
    one, two = Session.of(w.holder(*w.COSTING)), Session.of(w.holder(*w.COSTING))
    est = engine.reviewed(one.who, two.who, w.world(labour=False))
    q, first = engine.offer(one.who, est)
    today = p10common.today()
    first = engine.issue(two.who, engine.review(two.who, first), today)
    q.refresh_from_db()
    offer = {"estimate_id": str(est.pk), "unit_price_rial": "90", "margin_basis": "synthetic"}
    second = one.do("createQuoteRevision", offer, target=q.pk, version=q.row_version)
    second = two.do("reviewQuoteRevision", {"note": "x"}, target=second["id"], version=second["row_version"])
    until = {"valid_until": w.FAR.isoformat(), "note": "x"}
    second = two.do("issueQuoteRevision", until, target=second["id"], version=second["row_version"])
    assert second["status"] == "ISSUED"

    _end(QuoteRevision.objects.get(pk=second["id"]))
    shown = one.ask("getQuote", target=q.pk)["revisions"]
    ended = next(r for r in shown if r["id"] == second["id"])
    done = two.do("withdrawQuoteRevision", {"reason": "x"}, target=ended["id"], version=ended["row_version"])
    assert done["status"] == "EXPIRED"
    two.fail("withdrawQuoteRevision", {"reason": "x"}, status=409, reason="STATE_NOT_ALLOWED",
             target=done["id"], version=done["row_version"])  # fmt: skip
    q = Quote.objects.get(pk=q.pk)
    one.fail("createQuoteRevision", offer, status=409, reason="QUOTE_EXPIRED", target=q.pk,
             version=q.row_version)  # fmt: skip


def _end(rev: QuoteRevision) -> None:
    from django.db import transaction

    with transaction.atomic():
        engine.ended_yesterday(rev)


@db
def test_a_replayed_refusal_keeps_its_status(http: None) -> None:
    who = Session.of(w.holder(*w.COSTING))
    body = {**w.world(labour=False).body, "bom_revision_id": str(uuid.uuid4())}
    key = str(uuid.uuid4())
    first, again = (call(who.client, "createEstimate", body, key=key) for _ in range(2))
    assert first.status_code == again.status_code >= 400
    assert api.code(first) == api.code(again) and again["Idempotent-Replayed"] == "true"
    assert not first.get("Idempotent-Replayed") and not again.get("ETag")
    other = call(who.client, "createEstimate", {**body, "quantity": "4"}, key=key)
    assert (other.status_code, api.code(other)) == (422, "IDEMPOTENCY_KEY_REUSED")
    assert not OutboxEvent.objects.filter(event_type__startswith="costing.estimate").exists()


@db
def test_a_page_knows_whether_there_is_more() -> None:
    who: Caller = w.holder(*w.COSTING).caller
    for _ in range(3):
        f.rate_card("MACHINE")
    assert [(len(p), p.more) for p in (read.list_rate_cards(who, limit=n) for n in (2, 3, 4))] == [
        (2, True), (3, False), (3, False),
    ]  # fmt: skip
