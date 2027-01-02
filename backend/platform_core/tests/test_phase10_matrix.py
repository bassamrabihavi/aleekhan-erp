"""PHASE_10: permission matrix v10.0 of migration 1004 (P10-D1 (a), approved by the employer) and
v10.1 of 1005 (labour rate runs for the HR officer; the approvers of a pay change, DEC-022) and v10.2 of 1007
(the owner reviews an estimate, P10-D16), v10.3 of 1010 and v10.4 of 1013 (the deputies, P10-D18, -D20).

The expected matrix is written out here (:data:`GOLDEN`), apart from the constants of the migration. It is the
table of docs/security/PHASE_10_PERMISSION_MATRIX.md. Synthetic people and values only.
"""

from __future__ import annotations

import re
from importlib import import_module
from typing import Any

import pytest
from django.conf import settings
from django.db import connection

from platform_core.authz import policy as P
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import holder
from platform_core.hr import pay, policy
from platform_core.hr.models import PayAccessLog, PayChangeRequest
from platform_core.identity.models import Permission, Role, RoleAssignment, RolePermission
from platform_core.models import AuditEvent, IdempotencyRecord, OutboxEvent
from platform_core.tests import openapi_contract as oc
from platform_core.tests import phase10_world as w
from platform_core.tests import test_api_contract_planned_phase10 as contract
from platform_core.tests.conftest import assert_throwaway_test_db
from platform_core.tests.migration_helpers import drop_all_added_kind_counters
from platform_core.tests.phase10_api import OPS, Session, body_for, call, version_for
from platform_core.tests.test_phase04_migrations import _applied, _catalogue, _leaf, _migrate, _snapshot
from platform_core.tests.test_phase04_migrations import phase04_tx as phase04_tx  # pytest fixture
from platform_core.tests.test_phase10_schema import without_v100
from platform_core.workforce.models import SkillValidity, WorkforceMember

V100 = import_module("platform_core.migrations.1004_phase10_matrix_v100")
APP = "platform_core"
HEAD = (APP, "1015_phase10_deputy_apart")
V101 = "1005_phase10_labour_overhead"
BEFORE = (APP, "1003_phase10_rollback_guard")
BEFORE_1008 = (APP, "1007_phase10_owner_review")
DOC = oc.REPO_ROOT / "docs" / "security" / "PHASE_10_PERMISSION_MATRIX.md"

COLUMNS = {
    "COST": "cost_officer",
    "FIN": "finance_manager",
    "HRO": "hr_officer",
    "HRM": "hr_manager",
    "CO": "commercial_officer",
    "CM": "commercial_manager",
    "SO": "supply_officer",
    "SM": "supply_manager",
    "OA": "owner_admin",
    "MGT": "management_viewer",
    "PM": "production_manager",
    "DPM": "pay_deputy_production",
    "DHR": "pay_deputy_hr",
    "DOA": "pay_deputy_owner",
}
NEW = ("cost_officer", "finance_manager", "hr_officer", "hr_manager")
DEPUTIES = ("pay_deputy_production", "pay_deputy_hr", "pay_deputy_owner")
# permission -> (flags, holders); MBS = fresh MFA, business approval, maker != checker
GOLDEN: dict[str, tuple[str, str]] = {
    "costing.rate.read": ("", "COST FIN"),
    "costing.rate.propose": ("", "COST"),
    "costing.rate.approve": ("MBS", "FIN"),
    "costing.material_price.read": ("", "COST FIN SO SM"),
    "costing.material_price.propose": ("", "SO"),
    "costing.material_price.approve": ("MBS", "SM"),
    "costing.estimate.read": ("", "COST FIN CO CM OA"),
    "costing.estimate.manage": ("", "COST"),
    "costing.estimate.review": ("S", "FIN OA"),
    "costing.breakdown.read": ("", "COST FIN OA"),
    "costing.margin.read": ("", "COST FIN CM OA"),
    "costing.quote.read": ("", "CO CM"),
    "costing.quote.manage": ("", "CO CM"),
    "costing.quote.issue": ("MBS", "CM"),
    "hr.skill.read": ("", "HRO HRM"),
    "hr.skill.manage": ("", "HRO"),
    "hr.skill.approve": ("MBS", "HRM"),
    "hr.performance.read": ("", ""),
    "hr.labour_rate.run": ("M", "HRO"),
    "hr.payroll.read": ("M", "HRO HRM OA"),
    "hr.payroll_request.read": ("M", "HRO HRM OA PM DPM DHR DOA"),
    "hr.payroll_request.create": ("", "HRO"),
    "hr.payroll_request.decide": ("MBS", "HRM OA PM DPM DHR DOA"),
    "hr.payroll_performance.decide": ("MBS", "PM"),
    "hr.payroll_hr.decide": ("MBS", "HRM"),
    "hr.payroll_management.decide": ("MBS", "OA"),
    "hr.payroll_performance.deputise": ("MBS", "DPM"),
    "hr.payroll_hr.deputise": ("MBS", "DHR"),
    "hr.payroll_management.deputise": ("MBS", "DOA"),
    "analytics.metric.read": ("", "OA MGT"),
    "analytics.metric.manage": ("", ""),
    "analytics.metric.approve": ("MBS", ""),
}
HELD = {role: {a for a, (_f, who) in GOLDEN.items() if c in who.split()} for c, role in COLUMNS.items()}
YES = {"decision": "APPROVE", "note": "synthetic"}
db = pytest.mark.django_db
tx = pytest.mark.django_db(transaction=True)


@pytest.fixture
def http(api_db: None, clear_cache: None) -> None:
    from platform_core.tests import phase06_world

    phase06_world.catalogue()


def flags(p: Permission) -> str:
    return "M" * p.mfa_step_up + "B" * p.business_approval + "S" * p.maker_checker


# -------------------------------------------------------------------------------- contract and document
def test_every_permission_of_the_contract_is_in_the_matrix_with_its_mfa_flag() -> None:
    asked: dict[str, bool] = {}
    for _path, _method, op in contract._operations():
        name, mfa = op["x-aleekhan-permission"], op.get("x-aleekhan-mfa-step-up", False)
        assert asked.setdefault(name, mfa) is mfa, name
        for key in ("stage", "deputy"):
            asked.update(dict.fromkeys(op.get(f"x-aleekhan-{key}-permissions", {}).values(), True))
        for more in op.get("x-aleekhan-additional-permissions", []):
            assert more in GOLDEN, more
    assert {*pay.STAGE_PERMISSION.values(), *pay.DEPUTY_PERMISSION.values()} <= set(asked)
    asked.update({"costing.breakdown.read": False, "costing.margin.read": False})  # permissions of fields
    assert {a: "M" in of for a, (of, _who) in GOLDEN.items()} == asked
    text = contract.PLANNED_PATH.read_text(encoding="utf-8")
    verbs = "read|propose|manage|approve|review|issue|run|create|decide|deputise"
    named = set(re.findall(rf"\b(?:costing|hr|analytics)\.[a-z_]+\.(?:{verbs})\b", text))
    assert named == set(GOLDEN)
    assert set(w.PERMISSIONS) == {*GOLDEN, "commercial.order.read"}


def test_the_document_shows_the_same_table() -> None:
    lines = DOC.read_text(encoding="utf-8").splitlines()
    rows = [[c.strip() for c in ln.strip("|").split("|")] for ln in lines if ln.startswith("|")]
    head = next(r for r in rows if r[0] == "Permission")
    assert head[2:] == list(COLUMNS)
    words = {"": "", "M": "MFA", "S": "SoD", "MBS": "MFA, BA, SoD"}
    shown = {r[0].strip("`"): r[1:] for r in rows if r[0].strip("`") in GOLDEN and len(r) == len(head)}
    assert shown == {
        a: [words[of], *("●" if c in who.split() else "—" for c in COLUMNS)]
        for a, (of, who) in GOLDEN.items()
    }


# ------------------------------------------------------------------------------------------------ database
@db
def test_the_database_holds_the_golden_matrix_and_nobody_is_assigned() -> None:
    ours = Permission.objects.filter(action__regex=r"^(costing|hr|analytics)[.]")
    assert {p.action: flags(p) for p in ours} == {a: of for a, (of, _who) in GOLDEN.items()}
    assert {(p.matrix_version, p.decision_id, p.module == p.action.split(".")[0]) for p in ours} == {
        ("10.0", "DEC-068", True),
        ("10.3", "DEC-022", True),  # 1010, P10-D18
        ("10.4", "DEC-022", True),  # 1013, P10-D20
    }
    rows = RolePermission.objects.filter(permission__in=ours)
    held: dict[str, set[str]] = {}
    for role, action in rows.values_list("role__code", "permission_id"):
        held.setdefault(role, set()).add(action)
    assert held == HELD  # every other role holds none
    assert set(rows.values_list("grant_mode", "max_sensitivity")) == {("SCOPE", "")}
    roles = {r.code: r for r in Role.objects.filter(code__in=list(COLUMNS.values()))}
    versions = {c: r.matrix_version for c, r in roles.items()}
    moved = {"hr_officer": "10.1", "production_manager": "10.1", "owner_admin": "10.2"}  # 1005, 1007
    moved |= dict.fromkeys(DEPUTIES, "10.3") | {"pay_deputy_hr": "10.4"}  # 1010, 1013
    assert versions == {c: moved.get(c, "10.0") for c in COLUMNS.values()}
    assert {(roles[c].kind, roles[c].status, roles[c].provenance) for c in (*NEW, *DEPUTIES)} == {
        ("BUSINESS", "ACTIVE", "MIGRATION_SEED")
    }
    # the new roles hold nothing of another module
    others = RolePermission.objects.filter(role__code__in=(*NEW, *DEPUTIES)).exclude(permission__in=ours)
    assert not others.exists()
    assert not RoleAssignment.objects.filter(role__code__in=(*NEW, *DEPUTIES)).exists()  # DEC-003


@db
def test_pay_is_read_by_hr_and_the_owner_and_decided_by_the_named_roles_only() -> None:
    pay_actions = [a for a in GOLDEN if a.startswith("hr.payroll")]
    rows = RolePermission.objects.filter(permission_id__in=pay_actions)
    assert set(rows.values_list("role__code", flat=True)) == {
        "hr_officer", "hr_manager", "owner_admin", "production_manager", *DEPUTIES,
    }  # fmt: skip
    assert set(rows.filter(permission_id=pay.PAY_READ).values_list("role__code", flat=True)) == {
        "hr_officer", "hr_manager", "owner_admin",
    }  # fmt: skip
    decider = {pay.READ, pay.DECIDE}
    for code, held in (
        ("owner_admin", decider | {pay.PAY_READ, "hr.payroll_management.decide"}),
        ("production_manager", decider | {"hr.payroll_performance.decide"}),
        ("pay_deputy_production", decider | {"hr.payroll_performance.deputise"}),
        ("pay_deputy_hr", decider | {"hr.payroll_hr.deputise"}),
        ("pay_deputy_owner", decider | {"hr.payroll_management.deputise"}),
    ):
        mine = RolePermission.objects.filter(role__code=code, permission__action__startswith="hr.")
        assert set(mine.values_list("permission_id", flat=True)) == held
    for role in ("finance_manager", "cost_officer", "it_ops", "security_auditor", "management_viewer",
                 "commercial_officer", "commercial_manager", "supply_officer", "supply_manager",
                 "line_supervisor", "planning_manager", "unit_manager",
                 "employee"):  # fmt: skip
        assert Role.objects.filter(code=role).exists(), role
        assert not RolePermission.objects.filter(
            role__code=role, permission__action__startswith="hr."
        ).exists()


def test_maker_and_checker_are_apart_and_the_owner_approves_only_the_last_stage_of_pay() -> None:
    pairs = [
        ("costing.rate.propose", "costing.rate.approve"),
        ("costing.material_price.propose", "costing.material_price.approve"),
        ("costing.estimate.manage", "costing.estimate.review"),
        ("hr.skill.manage", "hr.skill.approve"),
        ("hr.payroll_request.create", "hr.payroll_request.decide"),
    ]
    for maker, checker in pairs:
        assert not [r for r, held in HELD.items() if {maker, checker} <= held], maker
    # the one exception: the contract reviews an offer with the permission that drafts it; the engine
    # refuses the author (the flow test below)
    assert [r for r, held in HELD.items() if {"costing.quote.manage", "costing.quote.issue"} <= held] == [
        "commercial_manager"
    ]
    last = {pay.DECIDE, "hr.payroll_management.decide"}
    assert {a for a in HELD["owner_admin"] if "B" in GOLDEN[a][0]} == last
    assert {a for a in P.OWNER_BA_ACTIONS if a.split(".")[0] in ("costing", "hr", "analytics")} == last
    # nobody can decide more than one stage of a pay request
    stages = set(pay.STAGE_PERMISSION.values())
    assert {r: held & stages for r, held in HELD.items() if held & stages} == {
        "production_manager": {"hr.payroll_performance.decide"},
        "hr_manager": {"hr.payroll_hr.decide"},
        "owner_admin": {"hr.payroll_management.decide"},
    }


# ------------------------------------------------------------------------------------------------ over HTTP
@tx
def test_names_and_skill_groups_are_open_and_nothing_else_of_the_roster_and_the_opc(http: None) -> None:
    """P10-D14. ``resource.workforce.read`` would also show shifts and accounts, ``engineering.opc.read``
    every OPC: the new roles hold neither."""
    member, skill = f5.member(), f5.resource_class("SKILL")
    machine = f5.resource_class("MACHINE_CLASS")
    opens = {
        "hr_officer": {"listHrMembers", "listHrSkillGroups"},
        "hr_manager": {"listHrMembers", "listHrSkillGroups"},
        "cost_officer": {"listCostSkillGroups"},
        "finance_manager": set(),
    }
    for role, ops in opens.items():
        who = Session.of(holder(role))
        for op_id in ("listHrMembers", "listHrSkillGroups", "listCostSkillGroups"):
            got = who.ask(op_id, status=200 if op_id in ops else 403)
            if op_id == "listHrMembers" and op_id in ops:
                assert got["items"] == [
                    {"id": str(member.pk), "member_name": member.display_label, "active": True, "skills": []}
                ]
            elif op_id in ops:
                assert str(machine.pk) not in str(got)
                assert {
                    "id": str(skill.pk),
                    "code": skill.code,
                    "name_fa": skill.label_fa,
                    "active": True,
                } in (got["items"])
        for path in ("/resources/workforce", "/resources/shift-assignments", "/engineering/opc",
                     "/engineering/resource-classes", "/engineering/operation-templates"):  # fmt: skip
            assert who.client.get(f"/api/v1{path}").status_code == 403, (role, path)


@tx
def test_each_role_can_do_its_operations_and_no_other(http: None, settings: Any) -> None:
    settings.ALEEKHAN_THROTTLE_RATES = dict.fromkeys(settings.ALEEKHAN_THROTTLE_RATES, "9999/s")
    roles = list(Role.objects.order_by("code").values_list("code", flat=True))
    assert set(COLUMNS.values()) < set(roles) and len(roles) > 25
    done: dict[str, set[str]] = {}
    for role in roles:
        who = Session.of(holder(role))
        for op_id, (_m, _p, op) in OPS.items():
            got = call(who.client, op_id, body_for(op_id), **version_for(op_id))
            if op["x-aleekhan-permission"] in HELD.get(role, set()):
                assert got.status_code not in (401, 403), (role, op_id, got.content)
                done.setdefault(role, set()).add(op_id)
            else:
                assert got.status_code == 403, (role, op_id, got.content)
    assert set(done) == set(COLUMNS.values())
    asks = {
        "listPayChangeRequests", "getPayChangeRequest", "decidePayChangeRequest",
        "decidePayChangeCancellation",
    }  # fmt: skip
    assert done["owner_admin"] == asks | {
        "getMemberPay", "listMetrics", "queryMetric", "getMetricLineage", "reviewEstimate",
        "getEstimate", "listEstimates",
    }  # fmt: skip
    assert done["production_manager"] == asks
    assert done["pay_deputy_production"] == done["pay_deputy_owner"] == asks
    assert not PayAccessLog.objects.exists()  # every person asked for is unknown


@tx
def test_a_price_and_an_offer_go_through_the_roles(http: None, monkeypatch: pytest.MonkeyPatch) -> None:
    w.close_policy(monkeypatch)
    cost, fin, supply, supply_head, seller, seller2, head = (
        Session.of(holder(r))
        for r in ("cost_officer", "finance_manager", "supply_officer", "supply_manager", "commercial_officer",
                  "commercial_officer", "commercial_manager")
    )  # fmt: skip
    card = cost.do("createCostRateCard", {
        "code": "SYN-MATRIX", "name_fa": "کارت ساختگی", "kind": "MACHINE",
        "resource_class_id": str(f5.resource_class("MACHINE_CLASS").pk),
    })  # fmt: skip
    proposal = {"amount_rial": "5", "effective_from": "2020-01-01", "reason": "synthetic"}
    rate = cost.do("proposeCostRateRevision", proposal, target=card["id"])
    cost.fail("decideCostRateRevision", YES, status=403, target=rate["id"], version=1)
    assert fin.do("decideCostRateRevision", YES, target=rate["id"], version=1)["status"] == "APPROVED"

    world = w.world(labour=False)
    price = supply.do("proposeMaterialPrice", {
        "material_id": str(world.line.material_id), "uom_id": world.line.qty_uom_id,
        "basis": "AGREED_STANDARD", "amount_rial": "8", "effective_from": "2098-05-01", "reason": "synthetic",
    })  # fmt: skip
    ask = {"target": price["id"], "version": price["row_version"]}
    supply.fail("decideMaterialPrice", YES, status=403, **ask)
    fin.fail("decideMaterialPrice", YES, status=403, **ask)
    assert supply_head.do("decideMaterialPrice", YES, **ask)["status"] == "APPROVED"

    est = cost.do("createEstimate", world.body)
    est = fin.do("reviewEstimate", {"note": "synthetic"}, target=est["id"], version=est["row_version"])
    figures = {"total_amount_rial", "unit_cost_rial"}
    for who, shown in (
        (cost, figures | {"lines"}),
        (fin, figures | {"lines"}),
        (head, figures),
        (seller, set()),
    ):
        assert (figures | {"lines"}) & set(who.ask("getEstimate", target=est["id"])) == shown

    offer = {"estimate_id": est["id"], "unit_price_rial": "100", "margin_basis": "synthetic"}
    until = {"valid_until": w.FAR.isoformat(), "note": "synthetic"}
    quote = seller.do("createQuote", {"customer_id": str(f2.customer().pk), **offer})
    rev = quote["revisions"][0]
    ask = {"target": rev["id"], "version": rev["row_version"]}
    seller.fail("reviewQuoteRevision", {"note": "x"}, status=403, reason="APPROVER_IS_MAKER", **ask)
    rev = head.do("reviewQuoteRevision", {"note": "synthetic"}, **ask)
    ask = {"target": rev["id"], "version": rev["row_version"]}
    for other in (seller, seller2, fin):
        other.fail("issueQuoteRevision", until, status=403, reason="ACCESS_DENIED", **ask)
    assert head.do("issueQuoteRevision", until, **ask)["status"] == "ISSUED"
    assert "margin_amount_rial" in head.ask("getQuote", target=quote["id"])["revisions"][0]
    assert "margin_amount_rial" not in seller.ask("getQuote", target=quote["id"])["revisions"][0]
    # an offer the manager wrote himself is issued by another manager
    own = head.do("createQuote", {"customer_id": str(f2.customer().pk), **offer})["revisions"][0]
    own = seller.do("reviewQuoteRevision", {"note": "x"}, target=own["id"], version=own["row_version"])
    head.fail("issueQuoteRevision", until, status=403, reason="APPROVER_IS_MAKER", target=own["id"],
              version=own["row_version"])  # fmt: skip


@tx
def test_a_skill_level_goes_through_the_roles(http: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(policy, "SKILL_LEVELS", frozenset(range(1, 6)))  # TEST-ONLY, P10-D6 is open
    officer, manager = Session.of(holder("hr_officer")), Session.of(holder("hr_manager"))
    sv = SkillValidity.objects.create(
        member=f5.member(), resource_class=f5.resource_class("SKILL"), skill_status="LEARNER",
        valid_from=f.D0, proposed_by=user(),
    )  # fmt: skip
    level = {"skill_validity_id": str(sv.pk), "level": 3, "assessed_on": "2020-01-01"}
    row = officer.do("proposeSkillAssessment", level)
    ask = {"target": row["id"], "version": row["row_version"]}
    officer.fail("decideSkillAssessment", YES, status=403, **ask)
    assert manager.do("decideSkillAssessment", YES, **ask)["status"] == "APPROVED"


WHY = {"purpose": "synthetic"}


def sent(officer: Session, member: Any, value: str = "321.5", start: str = "2020-01-01") -> Any:
    """A pay request at the first stage."""
    req = officer.do("createPayChangeRequest", {
        "member_id": str(member.pk), "proposed_salary_value": value, "effective_from": start,
        "reason": "synthetic",
    })  # fmt: skip
    return officer.do("submitPayChangeRequest", target=req["id"], version=req["row_version"])


def decided(who: Session, req: Any, **body: Any) -> Any:
    return who.do("decidePayChangeRequest", {**YES, **body}, target=req["id"], version=req["row_version"])


@tx
def test_a_pay_change_goes_through_the_production_manager_hr_and_the_owner(http: None) -> None:
    """DEC-022, 2026-12-23: every other role is refused at every stage; each view is logged."""
    makers = ("hr_officer", "production_manager", "hr_manager", "owner_admin")
    officer, production, manager, owner = (Session.of(holder(r)) for r in makers)
    member = f5.member()
    req = sent(officer, member)
    everybody = [(r, Session.of(holder(r))) for r in Role.objects.values_list("code", flat=True)]
    stages = (
        (production, "production_manager", "PERFORMANCE_REVIEW", "HR_REVIEW"),
        (manager, "hr_manager", "HR_REVIEW", "MANAGEMENT_APPROVAL"),
        (owner, "owner_admin", "MANAGEMENT_APPROVAL", "EFFECTIVE"),
    )
    for n, (who, role, stage, after) in enumerate(stages, 1):
        assert req["stage"] == stage
        for other, session in everybody:
            if other != role:
                got = call(session.client, "decidePayChangeRequest", YES, target=req["id"],
                           version=req["row_version"])  # fmt: skip
                assert got.status_code in (403, 404), (stage, other, got.content)
        # the person of an earlier stage and the requester do not decide this one either
        assert [i["id"] for i in who.ask("listPayChangeRequests")["items"]] == [req["id"]]
        shown = who.ask("getPayChangeRequest", WHY, target=req["id"])
        assert (shown["proposed_salary_value"], len(shown["decisions"])) == ("321.5", n - 1)
        assert PayAccessLog.objects.filter(actor_id=who.who.pk).count() == 1
        stale = Session.of(who.who, mfa=False)
        for op_id, body, more in (("getPayChangeRequest", WHY, {}),
                                  ("decidePayChangeRequest", YES, {"version": req["row_version"]}),
                                 ):  # fmt: skip
            stale.fail(op_id, body, status=401, reason="MFA_REQUIRED", target=req["id"], **more)
        req = decided(who, req)
        assert req["stage"] == after
    record = manager.ask("getMemberPay", WHY, target=member.pk)["records"]
    assert [r["salary_value"] for r in record] == ["321.5"]


@tx
def test_whoever_decides_sees_whose_pay_it_is_and_the_name_is_stored_nowhere(
    http: None, caplog: pytest.LogCaptureFixture
) -> None:
    """REV-1262: the HR manager has no permission for the roster, so the name is in the request itself."""
    caplog.set_level("DEBUG")
    makers = ("hr_officer", "production_manager", "hr_manager", "owner_admin")
    officer, *deciders = (Session.of(holder(r)) for r in makers)
    member = f5.member(display_label="Synthetic Name 4711")
    req = sent(officer, member)
    assert "member_name" not in req
    call(deciders[1].client, "listPayChangeRequests")  # not at his stage yet
    for who in deciders:
        (item,) = who.ask("listPayChangeRequests")["items"]
        shown = who.ask("getPayChangeRequest", WHY, target=req["id"])
        assert item["member_name"] == shown["member_name"] == "Synthetic Name 4711"
        assert "proposed_salary_value" not in item
        req = decided(who, req)
        assert "member_name" not in req
    stored = [
        *AuditEvent.objects.values(), *OutboxEvent.objects.values(), *IdempotencyRecord.objects.values(),
        *PayAccessLog.objects.values(), *(r.getMessage() for r in caplog.records),
    ]  # fmt: skip
    assert len(stored) > 10 and "Name 4711" not in repr(stored)  # a random id can hold the digits


@tx
def test_the_production_manager_sees_only_the_amount_that_waits_for_him(http: None) -> None:
    officer, production, manager, owner = (
        Session.of(holder(r)) for r in ("hr_officer", "production_manager", "hr_manager", "owner_admin")
    )
    member = f5.member()
    f.pay_record(f.approved_pay_request(member))  # has pay already
    draft = officer.do("createPayChangeRequest", {
        "member_id": str(f5.member().pk), "proposed_salary_value": "5", "effective_from": "2020-01-01",
        "reason": "synthetic",
    })  # fmt: skip
    old = PayChangeRequest.objects.get(member=member)
    req = sent(officer, member, "987.5", "2020-02-01")

    def closed(pk: Any) -> None:
        denied, seen = AuditEvent.objects.filter(outcome="DENIED").count(), PayAccessLog.objects.count()
        got = production.fail("getPayChangeRequest", WHY, status=404, target=pk)
        assert "987.5" not in str(got) and "stage" not in str(got)
        assert AuditEvent.objects.filter(outcome="DENIED").count() == denied + 1
        assert PayAccessLog.objects.count() == seen

    assert [i["id"] for i in production.ask("listPayChangeRequests")["items"]] == [req["id"]]
    assert "proposed_salary_value" not in production.ask("listPayChangeRequests")["items"][0]
    for hidden in (draft["id"], old.pk):
        closed(hidden)
    production.fail("getMemberPay", WHY, status=403, target=member.pk)
    production.fail("createPayChangeRequest", {}, status=403)
    assert production.ask("getPayChangeRequest", WHY, target=req["id"])["proposed_salary_value"] == "987.5"
    req = decided(production, req)
    closed(req["id"])  # after his decision
    assert production.ask("listPayChangeRequests")["items"] == []
    decided(manager, req, decision="REJECT")
    closed(req["id"])
    # the owner reads all pay (DEC-022), also of this request
    assert owner.ask("getPayChangeRequest", WHY, target=req["id"])["stage"] == "REJECTED"


@tx
@pytest.mark.parametrize("role", ["production_manager", "owner_admin"])
def test_a_request_about_the_decider_himself_waits_for_another_holder_of_the_role(
    http: None, role: str
) -> None:
    officer, production, manager, owner = (
        Session.of(holder(r)) for r in ("hr_officer", "production_manager", "hr_manager", "owner_admin")
    )
    mine = production if role == "production_manager" else owner
    member = f5.member()
    WorkforceMember.objects.filter(pk=member.pk).update(user_id=mine.who.pk)
    req = sent(officer, member)
    if role == "owner_admin":
        req = decided(manager, decided(production, req))
    waits = req["stage"]
    ask = {"target": req["id"], "version": req["row_version"]}
    if role == "production_manager":  # it does not exist for him (REV-1243); another one is still listed
        other_one = sent(officer, f5.member())
        assert [i["id"] for i in mine.ask("listPayChangeRequests")["items"]] == [other_one["id"]]
        mine.fail("decidePayChangeRequest", YES, status=404, **ask)
        mine.fail("getPayChangeRequest", WHY, status=404, target=req["id"])
        assert not PayAccessLog.objects.exists()
        second = Session.of(holder(role))
        assert {i["id"] for i in second.ask("listPayChangeRequests")["items"]} == {req["id"], other_one["id"]}
    else:  # the owner may read all pay, also his own
        assert [i["id"] for i in mine.ask("listPayChangeRequests")["items"]] == [req["id"]]
        mine.fail("decidePayChangeRequest", YES, status=403, reason="OWN_RECORD", **ask)
    for other in (officer, manager, owner if mine is production else production):  # nobody steps in
        got = call(other.client, "decidePayChangeRequest", YES, target=req["id"], version=req["row_version"])
        assert got.status_code in (403, 404)
    assert PayChangeRequest.objects.get(pk=req["id"]).stage == waits
    assert decided(Session.of(holder(role)), req)["stage"] != waits


@tx
def test_one_person_with_two_roles_decides_one_stage_and_never_his_own_request(http: None) -> None:
    officer = Session.of(holder("hr_officer"))
    both = Session.of(holder("production_manager", "owner_admin"))
    req = decided(both, sent(officer, f5.member()))
    req = decided(Session.of(holder("hr_manager")), req)
    both.fail("decidePayChangeRequest", YES, status=403, reason="PAY_STAGE_ALREADY_DECIDED",
              target=req["id"], version=req["row_version"])  # fmt: skip
    maker = Session.of(holder("hr_officer", "production_manager"))
    own = sent(maker, f5.member())
    maker.fail("decidePayChangeRequest", YES, status=403, reason="APPROVER_IS_MAKER", target=own["id"],
               version=own["row_version"])  # fmt: skip


# ------------------------------------------------------------------------------------------------ migration
@tx
@pytest.mark.usefixtures("phase04_tx")
def test_down_and_up_restores_the_catalogue_and_the_schema() -> None:
    assert _leaf() == HEAD
    drop_all_added_kind_counters()
    schema, catalogue = _snapshot(), _catalogue()

    def grants() -> set[tuple[str, str]]:
        return set(RolePermission.objects.values_list("role__code", "permission_id"))

    full = grants()
    try:
        _migrate(BEFORE)
        assert _catalogue() == without_v100(catalogue)
        assert full - grants() == {(r, a) for r, held in HELD.items() for a in held}
        assert grants() <= full
    finally:
        _migrate(_leaf())
    assert (_catalogue(), _snapshot(), grants()) == (catalogue, schema, full)


@tx
@pytest.mark.usefixtures("phase04_tx")
@pytest.mark.parametrize("role", NEW)
def test_down_is_refused_while_a_person_holds_a_new_role(role: str) -> None:
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    drop_all_added_kind_counters()
    holder(role)
    try:
        with pytest.raises(RuntimeError, match=rf"PHASE10_MATRIX_ROLLBACK_REFUSED: .*{role}"):
            _migrate(BEFORE)
        # 1015 to 1005 went first, then 1004 refused
        assert "1004_phase10_matrix_v100" in _applied() and V101 not in _applied()
        assert Role.objects.filter(code__in=NEW).count() == 4
    finally:
        _migrate(_leaf())


@tx
@pytest.mark.usefixtures("phase04_tx")
def test_1005_goes_down_and_up_and_not_while_a_run_or_a_charged_overhead_exists() -> None:
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    drop_all_added_kind_counters()
    schema, catalogue = _snapshot(), _catalogue()
    before = (APP, "1004_phase10_matrix_v100")

    def held() -> bool:
        return RolePermission.objects.filter(
            role__code="hr_officer", permission_id="hr.labour_rate.run"
        ).exists()

    def version() -> str:
        return str(Role.objects.get(code="hr_officer").matrix_version)

    assert held() and version() == "10.1"
    try:
        _migrate(before)
        assert not held() and version() == "10.0" and V101 not in _applied()
        pay_grants = RolePermission.objects.filter(permission__action__startswith="hr.payroll")
        assert not pay_grants.filter(role__code="production_manager").exists()
        assert list(pay_grants.filter(role__code="owner_admin").values_list("permission_id", flat=True)) == [
            pay.PAY_READ
        ]
        assert _snapshot() != schema
    finally:
        _migrate(_leaf())
    assert (_snapshot(), _catalogue()) == (schema, catalogue) and held()

    f.labour_run()
    catalogue_1007 = _catalogue()
    try:
        _migrate(BEFORE_1008)
        schema_1007 = _snapshot()
        with pytest.raises(RuntimeError, match=r"PHASE10_LABOUR_ROLLBACK_REFUSED: .*hr_labour_rate_run"):
            _migrate(before)
        assert V101 in _applied() and held() and _snapshot() == schema_1007
    finally:
        _migrate(_leaf())
    assert _catalogue() == catalogue_1007


@tx
@pytest.mark.usefixtures("phase04_tx")
def test_1007_goes_down_and_up_also_while_the_owner_role_is_held() -> None:
    """P10-D16: the four grants and one version, nothing else; the exception list of the owner stays at 34."""
    drop_all_added_kind_counters()
    schema, catalogue = _snapshot(), _catalogue()
    holder("owner_admin")

    def grants() -> set[tuple[str, str]]:
        return set(RolePermission.objects.values_list("role__code", "permission_id"))

    full = grants()
    mine = {
        ("owner_admin", f"costing.{a}")
        for a in ("estimate.review", "estimate.read", "margin.read", "breakdown.read")
    }
    assert mine < full and not {a for _r, a in mine} & P.OWNER_BA_ACTIONS and len(P.OWNER_BA_ACTIONS) == 34
    try:
        _migrate(BEFORE_1008)
        schema_1007 = _snapshot()
        _migrate((APP, "1006_phase10_jobs"))
        deputies = {(r, a) for r in DEPUTIES for a in HELD[r]}  # 1013 and 1010 went first
        assert full - grants() == mine | deputies and grants() < full
        assert _snapshot() == schema_1007  # no guard, no table
        down = {r[0]: r[3] for r in _catalogue()["roles"]}
        up = {r[0]: r[3] for r in catalogue["roles"]}
        assert {r: (up[r], v) for r, v in down.items() if up[r] != v} == {"owner_admin": ("10.2", "10.1")}
    finally:
        _migrate(_leaf())
    assert (_snapshot(), _catalogue(), grants()) == (schema, catalogue, full)
