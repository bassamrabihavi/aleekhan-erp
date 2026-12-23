"""PHASE_10: permission matrix v10.0 of migration 1004 (P10-D1 (a), PROVISIONAL by the DEC-068 default) and
v10.1 of 1005 (labour rate runs for the HR officer).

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
from platform_core.models import AuditEvent
from platform_core.tests import openapi_contract as oc
from platform_core.tests import phase10_world as w
from platform_core.tests import test_api_contract_planned_phase10 as contract
from platform_core.tests.conftest import assert_throwaway_test_db
from platform_core.tests.migration_helpers import drop_all_added_kind_counters
from platform_core.tests.phase10_api import OPS, Session, body_for, call, version_for
from platform_core.tests.test_phase04_migrations import _applied, _catalogue, _leaf, _migrate, _snapshot
from platform_core.tests.test_phase04_migrations import phase04_tx as phase04_tx  # pytest fixture
from platform_core.tests.test_phase10_schema import without_v100
from platform_core.workforce.models import SkillValidity

V100 = import_module("platform_core.migrations.1004_phase10_matrix_v100")
APP = "platform_core"
HEAD = (APP, "1005_phase10_labour_overhead")
BEFORE = (APP, "1003_phase10_rollback_guard")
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
}
NEW = ("cost_officer", "finance_manager", "hr_officer", "hr_manager")
# permission -> (flags, holders); MBS = fresh MFA, business approval, maker != checker
GOLDEN: dict[str, tuple[str, str]] = {
    "costing.rate.read": ("", "COST FIN"),
    "costing.rate.propose": ("", "COST"),
    "costing.rate.approve": ("MBS", "FIN"),
    "costing.material_price.read": ("", "COST FIN SO SM"),
    "costing.material_price.propose": ("", "SO"),
    "costing.material_price.approve": ("MBS", "SM"),
    "costing.estimate.read": ("", "COST FIN CO CM"),
    "costing.estimate.manage": ("", "COST"),
    "costing.estimate.review": ("S", "FIN"),
    "costing.breakdown.read": ("", "COST FIN"),
    "costing.margin.read": ("", "COST FIN CM"),
    "costing.quote.read": ("", "CO CM"),
    "costing.quote.manage": ("", "CO CM"),
    "costing.quote.issue": ("MBS", "CM"),
    "hr.skill.read": ("", "HRO HRM"),
    "hr.skill.manage": ("", "HRO"),
    "hr.skill.approve": ("MBS", "HRM"),
    "hr.performance.read": ("", ""),
    "hr.labour_rate.run": ("M", "HRO"),
    "hr.payroll.read": ("M", "HRO HRM OA"),
    "hr.payroll_request.read": ("M", "HRO HRM"),
    "hr.payroll_request.create": ("", "HRO"),
    "hr.payroll_request.decide": ("MBS", "HRM"),
    "hr.payroll_performance.decide": ("MBS", ""),
    "hr.payroll_hr.decide": ("MBS", "HRM"),
    "hr.payroll_management.decide": ("MBS", ""),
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
        asked.update(dict.fromkeys(op.get("x-aleekhan-stage-permissions", {}).values(), True))
        for more in op.get("x-aleekhan-additional-permissions", []):
            assert more in GOLDEN, more
    assert set(pay.STAGE_PERMISSION.values()) <= set(asked)
    asked.update({"costing.breakdown.read": False, "costing.margin.read": False})  # permissions of fields
    assert {a: "M" in of for a, (of, _who) in GOLDEN.items()} == asked
    text = contract.PLANNED_PATH.read_text(encoding="utf-8")
    verbs = "read|propose|manage|approve|review|issue|run|create|decide"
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
        ("10.0", "DEC-068", True)
    }
    rows = RolePermission.objects.filter(permission__in=ours)
    held: dict[str, set[str]] = {}
    for role, action in rows.values_list("role__code", "permission_id"):
        held.setdefault(role, set()).add(action)
    assert held == HELD  # every other role holds none
    assert set(rows.values_list("grant_mode", "max_sensitivity")) == {("SCOPE", "")}
    roles = {r.code: r for r in Role.objects.filter(code__in=list(COLUMNS.values()))}
    versions = {c: r.matrix_version for c, r in roles.items()}
    assert versions == {c: "10.1" if c == "hr_officer" else "10.0" for c in COLUMNS.values()}  # 1005
    assert {(roles[c].kind, roles[c].status, roles[c].provenance) for c in NEW} == {
        ("BUSINESS", "ACTIVE", "MIGRATION_SEED")
    }
    # the new roles hold nothing of another module
    others = RolePermission.objects.filter(role__code__in=NEW).exclude(permission__in=ours)
    assert not others.exists()
    assert not RoleAssignment.objects.filter(role__code__in=NEW).exists()  # DEC-003


@db
def test_pay_is_read_by_hr_and_the_owner_only() -> None:
    pay_actions = [a for a in GOLDEN if a.startswith("hr.payroll")]
    rows = RolePermission.objects.filter(permission_id__in=pay_actions)
    assert set(rows.values_list("role__code", flat=True)) == {"hr_officer", "hr_manager", "owner_admin"}
    assert set(rows.filter(role__code="owner_admin").values_list("permission_id", flat=True)) == {
        pay.PAY_READ
    }
    for role in ("finance_manager", "cost_officer", "it_ops", "security_auditor", "management_viewer",
                 "commercial_officer", "commercial_manager", "supply_officer", "supply_manager",
                 "production_manager", "line_supervisor", "planning_manager", "unit_manager",
                 "employee"):  # fmt: skip
        assert Role.objects.filter(code=role).exists(), role
        assert not RolePermission.objects.filter(
            role__code=role, permission__action__startswith="hr."
        ).exists()


def test_maker_and_checker_are_apart_and_the_owner_approves_nothing_of_phase_10() -> None:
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
    assert not {a for a in HELD["owner_admin"] if "B" in GOLDEN[a][0]}
    assert not [a for a in P.OWNER_BA_ACTIONS if a.split(".")[0] in ("costing", "hr", "analytics")]
    # nobody can decide more than one stage of a pay request
    stages = set(pay.STAGE_PERMISSION.values())
    assert {r: held & stages for r, held in HELD.items() if held & stages} == {
        "hr_manager": {"hr.payroll_hr.decide"}
    }


# ------------------------------------------------------------------------------------------------ over HTTP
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
    assert done["owner_admin"] == {"getMemberPay", "listMetrics", "queryMetric", "getMetricLineage"}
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
        "basis": "AGREED_STANDARD", "amount_rial": "8", "effective_from": "2020-05-01", "reason": "synthetic",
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
def test_skills_and_pay_go_through_the_roles_until_an_open_stage(
    http: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(policy, "SKILL_LEVELS", frozenset(range(1, 6)))  # TEST-ONLY, P10-D6 is open
    officer, manager, owner, fin = (
        Session.of(holder(r)) for r in ("hr_officer", "hr_manager", "owner_admin", "finance_manager")
    )
    member, skill = f5.member(), f5.resource_class("SKILL")
    sv = SkillValidity.objects.create(
        member=member, resource_class=skill, skill_status="LEARNER", valid_from=f.D0, proposed_by=user()
    )
    level = {"skill_validity_id": str(sv.pk), "level": 3, "assessed_on": "2020-01-01"}
    row = officer.do("proposeSkillAssessment", level)
    ask = {"target": row["id"], "version": row["row_version"]}
    officer.fail("decideSkillAssessment", YES, status=403, **ask)
    assert manager.do("decideSkillAssessment", YES, **ask)["status"] == "APPROVED"

    req = officer.do("createPayChangeRequest", {
        "member_id": str(member.pk), "proposed_salary_value": "321.5", "effective_from": "2020-01-01",
        "reason": "synthetic",
    })  # fmt: skip
    req = officer.do("submitPayChangeRequest", target=req["id"], version=req["row_version"])
    everybody = [Session.of(holder(r)) for r in Role.objects.values_list("code", flat=True)]

    def nobody_decides(stage: str) -> None:
        now = manager.ask("listPayChangeRequests")["items"][0]
        assert now["stage"] == stage
        for who in everybody:
            who.fail("decidePayChangeRequest", YES, status=403, target=now["id"], version=now["row_version"])

    nobody_decides("PERFORMANCE_REVIEW")  # DEC-022: the names are open
    f.pay_decision(PayChangeRequest.objects.get(pk=req["id"]), "PERFORMANCE_REVIEW")  # TEST-ONLY
    now = manager.ask("listPayChangeRequests")["items"][0]
    manager.do("decidePayChangeRequest", YES, target=now["id"], version=now["row_version"])
    nobody_decides("MANAGEMENT_APPROVAL")

    f.pay_record(f.approved_pay_request(member, start=f.D0.replace(year=2021)))
    why = {"purpose": "synthetic"}
    for who in (officer, manager, owner):
        assert who.ask("getMemberPay", why, target=member.pk)["member_id"] == str(member.pk)
    assert PayAccessLog.objects.count() == 3
    owner.fail("getPayChangeRequest", why, status=403, target=req["id"])
    before = AuditEvent.objects.filter(outcome="DENIED").count()
    fin.fail("getMemberPay", why, status=403, target=member.pk)
    assert AuditEvent.objects.filter(outcome="DENIED").count() == before + 1
    assert PayAccessLog.objects.count() == 3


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
        # 1005 went first, then 1004 refused
        assert "1004_phase10_matrix_v100" in _applied() and HEAD[1] not in _applied()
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
        assert not held() and version() == "10.0" and HEAD[1] not in _applied()
        assert _snapshot() != schema
    finally:
        _migrate(_leaf())
    assert (_snapshot(), _catalogue()) == (schema, catalogue) and held()

    f.labour_run()
    try:
        with pytest.raises(RuntimeError, match=r"PHASE10_LABOUR_ROLLBACK_REFUSED: .*hr_labour_rate_run"):
            _migrate(before)
        assert HEAD[1] in _applied() and held() and _snapshot() == schema
    finally:
        _migrate(_leaf())
