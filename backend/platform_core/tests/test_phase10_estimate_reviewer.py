"""PHASE_10 / 10.3h (P10-D16 (a), PROVISIONAL): the owner reviews an estimate whose amounts are hidden from
the finance manager, the finance manager every other one. Real roles, SYNTHETIC people and values only."""

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest
from django.db import transaction

from platform_core.costing import commands, estimates, policy, read
from platform_core.costing.access import FINANCE_VIEW, Access
from platform_core.costing.models import Estimate
from platform_core.costing.refusals import R10
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools.phase02_engine import Who
from platform_core.devtools.phase02_engine import holder as role_holder
from platform_core.engine.errors import AleekhanError, ErrorCode
from platform_core.hr.models import LabourRateRun, LabourRateRunInput, PayAccessLog
from platform_core.models import AuditEvent
from platform_core.tests import phase10_world as w
from platform_core.tests.phase10_api import Session
from platform_core.tests.test_api_phase10_access import http as http  # pytest fixture
from platform_core.tests.test_phase05_db_races import _second_session_waits_for_first

pytestmark = pytest.mark.django_db(transaction=True)
NOTE = {"note": "synthetic"}
BY_OWNER, BY_FINANCE = R10.ESTIMATE_REVIEW_BY_OWNER, R10.ESTIMATE_REVIEW_BY_FINANCE
AMOUNTS = {"total_amount_rial", "unit_cost_rial", "lines"}


@pytest.fixture(autouse=True)
def complete(http: None, monkeypatch: pytest.MonkeyPatch) -> None:
    w.close_policy(monkeypatch)


def made(by: Who, members: int, **over: Any) -> Estimate:
    return estimates.create_estimate(by.caller, **{**w.world(members=members).body, **over})


def reviewed(who: Who, est: Estimate) -> Estimate:
    return estimates.review_estimate(who.caller, est.pk, note="x", expected_version=est.row_version)


def refused(who: Who, est: Estimate, reason: R10) -> AleekhanError:
    with pytest.raises(AleekhanError) as info:
        reviewed(who, est)
    assert [e.code for e in info.value.errors] == [reason]
    est.refresh_from_db()
    assert est.status == "CALCULATED"
    return info.value


def test_the_finance_view_is_what_the_role_sees() -> None:
    assert Access.of(role_holder("finance_manager").caller) == FINANCE_VIEW


@pytest.mark.parametrize("members", [1, 2, 3])
def test_each_reviews_his_own_kind_and_the_read_says_whose_it_is(members: int) -> None:
    cost, finance, owner = (
        Session.of(role_holder(r)) for r in ("cost_officer", "finance_manager", "owner_admin")
    )
    est = cost.do("createEstimate", w.world(members=members).body)
    assert "review_by" not in est  # the answer of a write is stored for a repetition
    hidden = members < 3
    shown = finance.ask("getEstimate", target=est["id"])
    assert shown["review_by"] == ("OWNER" if hidden else "FINANCE")
    assert (not AMOUNTS & set(shown)) if hidden else AMOUNTS <= set(shown)
    for role in ("cost_officer", "finance_manager", "commercial_officer", "commercial_manager"):
        who = Session.of(role_holder(role))
        (item,) = who.ask("listEstimates")["items"]
        assert (
            item["review_by"] == who.ask("getEstimate", target=est["id"])["review_by"] == shown["review_by"]
        )

    wrong, right, reason = (finance, owner, BY_OWNER) if hidden else (owner, finance, BY_FINANCE)
    ask: dict[str, Any] = {"target": est["id"], "version": est["row_version"]}
    wrong.fail("reviewEstimate", NOTE, status=403, reason=reason, **ask)
    done = right.do("reviewEstimate", NOTE, **ask)
    assert done["status"] == "REVIEWED" and not AMOUNTS & set(done)
    assert finance.ask("getEstimate", target=est["id"])["review_by"] == shown["review_by"]
    # nothing hidden was shown to anybody
    assert not PayAccessLog.objects.exists()
    assert not AuditEvent.objects.filter(action="costing.restricted_rate.read").exists()


@pytest.mark.parametrize("members", [1, 2])
def test_the_owner_sees_the_amounts_he_decides_on_and_each_look_is_logged(members: int) -> None:
    """As for every reader of pay: an audit row with the runs, and for a group of one a row for the person."""
    cost, finance, owner = (
        Session.of(role_holder(r)) for r in ("cost_officer", "finance_manager", "owner_admin")
    )
    est = cost.do("createEstimate", w.world(members=members).body)
    run = LabourRateRun.objects.get()

    def looks() -> tuple[int, int]:
        seen = AuditEvent.objects.filter(action="costing.restricted_rate.read")
        assert all(
            (row.actor_id, row.resource_type, row.scope)
            == (owner.who.pk, "costing.estimate", {"labour_rate_run_ids": [str(run.pk)]})
            for row in seen
        )
        pay = PayAccessLog.objects.all()
        person = set(LabourRateRunInput.objects.filter(run=run).values_list("member_id", flat=True))
        assert all(row.actor_id == owner.who.pk and {row.member_id} == person for row in pay)
        return len(seen), len(pay)

    of_a_person = 1 if members == 1 else 0
    stale = Session.of(owner.who, mfa=False)  # no fresh MFA: hr.payroll.read does not count
    for who in (stale, finance):
        shown = who.ask("getEstimate", target=est["id"])
        assert shown["review_by"] == "OWNER" and not AMOUNTS & set(shown)
    assert looks() == (0, 0)

    call = owner.ask("getEstimate", target=est["id"])
    assert (call["total_amount_rial"], call["unit_cost_rial"]) == ("216.8", "72.2667")
    assert {ln["component"] for ln in call["lines"]} >= {"MATERIAL", "LABOUR", "MACHINE"}
    assert all(ln["amount_rial"] for ln in call["lines"])
    assert "basis" not in call and looks() == (1, of_a_person)
    (item,) = owner.ask("listEstimates")["items"]
    assert AMOUNTS <= set(item) and looks() == (2, 2 * of_a_person)

    done = owner.do("reviewEstimate", NOTE, target=est["id"], version=call["row_version"])
    assert done["status"] == "REVIEWED" and not AMOUNTS & set(done) and looks() == (2, 2 * of_a_person)
    assert not AMOUNTS & set(finance.ask("getEstimate", target=est["id"]))
    for op_id in ("listCostRateCards", "listMaterialPrices", "listQuotes", "listLabourRateRuns"):
        owner.ask(op_id, status=403)


def test_the_refusals_give_no_cause_and_are_audited() -> None:
    """Two causes (small group, comparison) and any world give the same words."""
    cost, finance, owner = map(role_holder, ("cost_officer", "finance_manager", "owner_admin"))
    small, compared, plain = made(cost, 1), made(cost, 4), made(cost, 3)
    with transaction.atomic(), w.unguarded():
        LabourRateRun.objects.filter(member_count=4).update(reveals_pay=True)
    texts: dict[str, set[str]] = {}
    for who, est, reason in (
        (finance, small, BY_OWNER),
        (finance, compared, BY_OWNER),
        (owner, plain, BY_FINANCE),
    ):
        before, request_id = AuditEvent.objects.count(), uuid.uuid4()
        send: dict[str, Any] = {"operation": "reviewEstimate", "body": NOTE, "target": est.pk,
                                "expected_version": est.row_version, "key": uuid.uuid4()}  # fmt: skip
        with pytest.raises(AleekhanError) as info:
            commands.run(who.caller, request_id=request_id, **send)
        assert info.value.code == ErrorCode.ACCESS_DENIED
        problem = info.value.to_problem(request_id)
        texts.setdefault(reason, set()).add(
            json.dumps({**problem, "request_id": None}, sort_keys=True, default=str)
        )
        row = AuditEvent.objects.get(action="costing.estimate.review", resource_id=str(est.pk))
        assert AuditEvent.objects.count() == before + 1
        assert (row.outcome, row.resource_id, row.actor_id) == ("DENIED", str(est.pk), who.pk)
        assert row.after == {"code": "ACCESS_DENIED", "reasons": [reason]}
        # a repetition gives the stored refusal and no second row
        again = commands.run(who.caller, **send)
        assert again.replayed and again.response.status == 403
        assert AuditEvent.objects.count() == before + 1
    assert {reason: len(t) for reason, t in texts.items()} == {BY_OWNER: 1, BY_FINANCE: 1}
    for word in ("rate", "pay", "group", "member", "labour", "small"):
        assert not [t for found in texts.values() for t in found if word in t.lower()], word


def test_the_wrong_reviewer_learns_nothing_of_the_state() -> None:
    """Reviewed, incomplete or outdated: he always gets the same refusal, in both directions."""
    cost, finance, owner = map(role_holder, ("cost_officer", "finance_manager", "owner_admin"))
    for members, wrong, right, reason in ((1, finance, owner, BY_OWNER), (3, owner, finance, BY_FINANCE)):
        incomplete = made(cost, members, as_of="2019-01-01")
        assert incomplete.completeness == "INCOMPLETE"
        # without a labour rate for the day nothing in it is hidden: Finance's, whatever the group is
        refused(owner, incomplete, BY_FINANCE)
        refused(finance, incomplete, R10.ESTIMATE_INCOMPLETE)
        outdated, done = made(cost, members), made(cost, members)
        with transaction.atomic(), w.unguarded():
            type(outdated.bom_revision).objects.filter(pk=outdated.bom_revision_id).update(
                status="SUPERSEDED"
            )
        refused(wrong, outdated, reason)
        refused(right, outdated, R10.ESTIMATE_OUTDATED)
        done = reviewed(right, done)
        with pytest.raises(AleekhanError) as info:
            reviewed(wrong, done)
        assert [e.code for e in info.value.errors] == [reason]


def test_a_rate_that_becomes_hidden_after_the_read_counts() -> None:
    cost, finance, owner = map(role_holder, ("cost_officer", "finance_manager", "owner_admin"))
    est = made(cost, 3)
    assert read.get_estimate(finance.caller, est.pk)["review_by"] == "FINANCE"

    def hide() -> None:
        """TEST-ONLY: a stored run never changes (1002). Waits for the review like any other write."""
        from platform_core.engine.uow import unit_of_work

        with unit_of_work(cost.caller.context(None), require_event=False) as uow:
            with w.unguarded():
                LabourRateRun.objects.update(reveals_pay=True)
            uow.audit(action="platform.synthetic", resource_type="platform.synthetic", resource_id="x")

    got = _second_session_waits_for_first(lambda: reviewed(finance, est), hide)
    assert isinstance(got, AleekhanError) and [e.code for e in got.errors] == [BY_OWNER], got
    est.refresh_from_db()
    assert est.status == "CALCULATED"
    assert read.get_estimate(finance.caller, est.pk)["review_by"] == "OWNER"
    assert reviewed(owner, est).reviewed_by_id == owner.pk


def test_a_higher_threshold_moves_the_estimate_to_the_owner(monkeypatch: pytest.MonkeyPatch) -> None:
    """One function for the read and the review: with another threshold both change together."""
    cost, finance = map(role_holder, ("cost_officer", "finance_manager"))
    est = made(cost, 3)
    monkeypatch.setattr(policy, "SMALL_GROUP_BELOW", 4)
    shown = read.get_estimate(finance.caller, est.pk)
    assert shown["review_by"] == "OWNER" and not AMOUNTS & set(shown)
    refused(finance, est, BY_OWNER)


def test_the_maker_never_reviews_also_as_owner_and_two_roles_review_both() -> None:
    maker, other = (role_holder("cost_officer", "owner_admin", "finance_manager") for _ in range(2))
    for members in (1, 3):
        est = made(maker, members)
        refused(maker, est, R10.APPROVER_IS_MAKER)
        assert reviewed(other, est).status == "REVIEWED"
    # the owner role alone, as maker of an ordinary one: still his own first
    owner = role_holder("cost_officer", "owner_admin")
    refused(owner, made(owner, 3), R10.APPROVER_IS_MAKER)
    refused(owner, made(maker, 3), BY_FINANCE)


def test_a_grant_outside_the_global_scope_is_no_reviewer() -> None:
    owner = role_holder("owner_admin", "finance_manager")
    est = made(role_holder("cost_officer"), 1)
    w.narrow(owner)
    with pytest.raises(AleekhanError) as info:
        reviewed(owner, est)
    assert info.value.code == ErrorCode.NOT_FOUND


def test_the_offer_on_such_an_estimate_is_as_before() -> None:
    """Not changed by P10-D16, written down here: the commercial manager reviews and issues without the
    margin; Finance and the owner see no offer."""
    cost, owner, finance, seller, head = (
        Session.of(role_holder(r))
        for r in (
            "cost_officer",
            "owner_admin",
            "finance_manager",
            "commercial_officer",
            "commercial_manager",
        )
    )
    est = cost.do("createEstimate", w.world(members=1).body)
    quote = seller.do("createQuote", {
        "customer_id": str(f2.customer().pk), "estimate_id": est["id"], "unit_price_rial": "100",
        "margin_basis": "synthetic",
    })  # fmt: skip
    rev = quote["revisions"][0]
    rev = head.do("reviewQuoteRevision", NOTE, target=rev["id"], version=rev["row_version"])
    until = {"valid_until": w.FAR.isoformat(), **NOTE}
    head.fail("issueQuoteRevision", until, status=409, reason="ESTIMATE_NOT_REVIEWED", target=rev["id"],
              version=rev["row_version"])  # fmt: skip
    owner.do("reviewEstimate", NOTE, target=est["id"], version=est["row_version"])
    head.do("issueQuoteRevision", until, target=rev["id"], version=rev["row_version"])
    for who in (seller, head):
        (shown,) = who.ask("getQuote", target=quote["id"])["revisions"]
        assert not {"margin_amount_rial", "margin_basis"} & set(shown) and shown["unit_price_rial"] == "100"
    for who in (finance, owner):
        who.ask("getQuote", target=quote["id"], status=403)
