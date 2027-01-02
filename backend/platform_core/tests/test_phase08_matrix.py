"""PHASE_08 (WORK-AHEAD): permission matrix of the routed quality operations (N8-1, employer card 2026-12-23
06:06 UTC, DEC-143), versions 8.0 (0803), 8.1 (0808) and 8.2 (0811, only read
rights) on top of the production matrix 7.0.

* the 28 + 13 permissions are exactly those of the routed operations of
  ``docs/api/planned/phase-08.yaml``, with the same MFA flag; 8.1 adds
  the hand-over of blocked goods, which only Production asks. What no routed
  operation asks is listed as ``LATER`` and not seeded;
* :data:`GRID` is written out here a second time, independently of the migration;
* no role both prepares and decides; one person with both roles still never decides on his own record;
* the owner reads and decides nothing (DEC-003); no user is assigned; the grants of 6.0 and 7.0 do not change;
* every role x every routed operation over HTTP: allowed, 403, and 401 without fresh MFA;
* the reverse restores matrix 7.0 and is refused while a new role has an assignment.

Synthetic data only."""

from __future__ import annotations

import uuid
from datetime import timedelta
from importlib import import_module
from typing import Any

import pytest
from django.conf import settings as django_settings
from django.db import IntegrityError, connection, transaction
from django.db.models.functions import Now

from platform_core.api.phase01.common import utc
from platform_core.authz import policy
from platform_core.devtools import phase06_factories as f6
from platform_core.devtools import phase08_factories as f8
from platform_core.devtools.engine_fixtures import INTERNAL_CIDRS
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import holder
from platform_core.engine.context import db_now
from platform_core.engine.errors import AleekhanError
from platform_core.identity.models import Permission, Role, RoleAssignment, RolePermission
from platform_core.models import AuditEvent
from platform_core.quality.models import QualityDeviationPermit, QualityNcr
from platform_core.quality.services import capa, defects, grades, ncr, permits, reads

from . import openapi_contract as oc
from . import phase08_names as names
from . import phase09_names as p09
from .conftest import assert_throwaway_test_db
from .phase01_api import body, code, get, idem, if_match, patch, post, session_client, with_roles
from .phase08_world import planned_block
from .test_api_phase08_contract import OPS, _call
from .test_phase04_migrations import _applied, _catalogue, _leaf, _migrate, _rows, _snapshot
from .test_phase04_migrations import phase04_tx as phase04_tx  # pytest fixture

M, M81, M82 = names.V80, names.V81, names.V82
DAY = timedelta(days=1)
V60 = import_module("platform_core.migrations.0054_dec094_matrix_v60")
V70 = import_module(f"platform_core.migrations.{names.BEFORE}")
OWNER, QAI, QCI, QM = "owner_admin", "qa_inspector", "qc_inspector", "quality_manager"
CM, OPERATOR = "commercial_manager", "operator_terminal"
STORE = ("warehouse_officer", "warehouse_manager")
P07_HEAD = (names.APP, names.BEFORE)

# permission (without "quality.") -> roles; "*" = own records only. Pinned independently of the migration.
GRID: dict[str, str] = {
    "grade.read": "owner_admin qa_inspector qc_inspector quality_manager commercial_manager",
    "grade.manage": "qa_inspector",
    "grade.approve": "quality_manager",
    "spec.read": "owner_admin qa_inspector qc_inspector quality_manager",
    "spec.manage": "qa_inspector",
    "spec.approve": "quality_manager",
    "sample_plan.read": "owner_admin qa_inspector qc_inspector quality_manager",
    "sample_plan.manage": "qa_inspector",
    "sample_plan.approve": "quality_manager",
    "defect.read": "owner_admin qa_inspector qc_inspector quality_manager",
    "defect.manage": "qa_inspector qc_inspector",
    "defect.approve": "quality_manager",
    "defect_report.read": "owner_admin qa_inspector qc_inspector quality_manager operator_terminal*",
    "defect_report.create": "qa_inspector qc_inspector operator_terminal*",
    "defect_report.triage": "quality_manager",
    "ncr.read": "owner_admin qa_inspector qc_inspector quality_manager",
    "ncr.create": "qa_inspector qc_inspector",
    "ncr.manage": "qa_inspector qc_inspector",
    "ncr.approve_action": "quality_manager",
    "ncr.verify": "quality_manager",
    "ncr.close": "quality_manager",
    "capa.manage": "qa_inspector qc_inspector",
    "capa.complete": "qa_inspector* qc_inspector*",
    "capa.verify_effectiveness": "quality_manager",
    "deviation.read": "owner_admin qc_inspector quality_manager commercial_manager",
    "deviation.request": "qc_inspector",
    "deviation.approve": "quality_manager commercial_manager",
    "deviation.revoke": "quality_manager",
    # 8.1
    "inspection.read": "owner_admin qa_inspector qc_inspector quality_manager",
    "inspection.record": "qa_inspector qc_inspector",
    "actual_grade.propose": "qc_inspector",
    "incoming_inspection.decide": "quality_manager",
    "qc_disposition.decide": "quality_manager",
    "qc_disposition.reverse": "quality_manager",
    "release_status.read": "owner_admin qc_inspector quality_manager commercial_manager",
    "release_record.withdraw": "quality_manager",
    "release_record.correct": "quality_manager",
    "product_hold.read": "owner_admin qc_inspector quality_manager commercial_manager",
    "product_hold.apply": "qc_inspector quality_manager",
    "product_hold.release": "quality_manager",
    "blocked_goods.hand_over": "warehouse_officer warehouse_manager quality_manager",
    "evidence.upload": "qa_inspector qc_inspector quality_manager",
}
HAND_OVER = "quality.blocked_goods.hand_over"
UPLOAD = "quality.evidence.upload"  # DEC-169
CELLS = {(f"quality.{a}", r.rstrip("*"), "OWN" if r[-1] == "*" else "SCOPE")
         for a, roles in GRID.items() for r in roles.split()}  # fmt: skip
HELD: dict[str, set[str]] = {
    role: {a for a, r, _mode in CELLS if r == role} for role in (OWNER, QAI, QCI, QM, CM, OPERATOR, *STORE)
}
# cells of earlier phases that this matrix changes, written out a second time. The quality manager decides on
# the material grade (DEC-143). No right on documents: the files of a record come with the record (REV-1280)
GIVEN = {
    (QM, action, "SCOPE", "")
    for action in (
        "warehouse.stock.read",
        "qa.material_hold.read",
        "qa.material_hold.release",
        "qa.material_grade.set",
        "production.batch.read",  # PHASE_07 refuses his disposition without it
    )
}
# matrix 8.2 (0811), two blocks; written out a second time as well
NAMES = {(r, "material.master.read", "SCOPE", "") for r in (QAI, QCI, QM)}
TOOLS = {(QCI, "maintenance.instrument.read", "SCOPE", "")}
GIVEN |= NAMES | TOOLS
TAKEN = {(QAI, "qa.material_grade.set", "SCOPE", "")}
DECIDES = {a for a, v in names.PERMISSIONS.items() if v[2]} | {"quality.defect_report.triage"}
PREPARES = {
    a
    for a in names.PERMISSIONS
    if a.endswith((".manage", ".create", ".request", ".complete", ".record", ".propose"))
}
SHOWN_BY = {  # the read right of a record that has none of its own name
    "quality.actual_grade": "quality.inspection",
    "quality.incoming_inspection": "quality.inspection",
    "quality.qc_disposition": "quality.inspection",
    "quality.release_record": "quality.release_status",
}
# stops or moves goods, or brings a file: says nothing about their quality
NEITHER = {"quality.product_hold.apply", HAND_OVER, UPLOAD}


# --------------------------------------------------------------------------- constants vs contract (no DB)
def test_the_permissions_are_those_of_the_routed_operations_with_the_same_mfa_flag() -> None:
    routed: dict[str, set[bool]] = {}
    for _p, _m, op in OPS:
        routed.setdefault(op["x-aleekhan-permission"], set()).add(bool(op.get("x-aleekhan-mfa-step-up")))
    assert (len(M.PERMISSIONS), len(M81.PERMISSIONS)) == (28, 14)
    assert routed == {a: {v[1]} for a, v in names.PERMISSIONS.items() if a != HAND_OVER} and len(routed) == 41
    block = planned_block()
    assert set(M81.LATER) == set(block["permissions"]) - set(routed) == {"quality.summary.read"}
    assert set(M.LATER) - set(M81.LATER) == set(M81.PERMISSIONS) - {HAND_OVER, UPLOAD}
    assert HAND_OVER in block["permission_without_operation"] and not names.PERMISSIONS[HAND_OVER][1]
    assert {a for a, v in names.PERMISSIONS.items() if v[1]} == set(block["mfa_permissions"])
    # MFA, business approval and maker != checker come together or not at all (DB CHECK, DEC-032)
    assert {v[1:] for v in names.PERMISSIONS.values()} == {(True, True, True), (False, False, False)}


def test_no_role_prepares_and_decides_and_the_quality_manager_decides_everything() -> None:
    assert {a for a in names.PERMISSIONS if not a.endswith(".read")} == DECIDES | PREPARES | NEITHER
    assert not DECIDES & PREPARES
    for role, held in HELD.items():
        assert not (held & DECIDES and held & PREPARES), role
        # nobody works with a record that he cannot open
        for action in held - {"quality.capa.manage", "quality.capa.complete",
                              "quality.capa.verify_effectiveness", HAND_OVER, UPLOAD}:  # fmt: skip
            record = action.rsplit(".", 1)[0]
            assert SHOWN_BY.get(record, record) + ".read" in held, (role, action)
        if {a for a in held if a.startswith("quality.capa.")}:
            assert "quality.ncr.read" in held, role
    assert HELD[QM] & DECIDES == DECIDES
    assert HELD[CM] & DECIDES == {"quality.deviation.approve"}
    assert HELD[OWNER] == {a for a in names.PERMISSIONS if a.endswith(".read")}
    for capacity in ("QA", "COMMERCIAL"):  # DEC-019 Q6: both capacities can really act
        assert all("quality.deviation.approve" in HELD[r] for r in permits.CAPACITY_ROLES[capacity])


# ------------------------------------------------------------------------------------ DB (as migrated)
@pytest.mark.django_db
def test_the_migrated_rows_equal_the_grid_and_nobody_is_assigned() -> None:
    rows = Permission.objects.filter(action__startswith="quality.")
    seeded = {p.action: (p.description_fa, p.mfa_step_up, p.business_approval, p.maker_checker) for p in rows}
    assert seeded == names.PERMISSIONS
    assert {p.module for p in rows} == {"quality"}
    # REV-1373: DEC-143 stands only on what it settles; the other approval has its own number
    settled = {"quality.inspection.record", "quality.incoming_inspection.decide"}
    settled |= {"quality.qc_disposition.decide", "quality.qc_disposition.reverse"}
    decided = {p.action for p in rows if p.decision_id == "DEC-143" and p.matrix_version == "8.1"}
    assert decided == settled == set(M81.SETTLED)
    others = set(M81.PERMISSIONS) - settled - {UPLOAD}
    assert {p.decision_id for p in rows if p.action in others} == {M81.LISTED} == {"DEC-166"}
    assert rows.get(action=UPLOAD).decision_id == "DEC-169"
    assert {p.action for p in rows if p.matrix_version == "8.1"} == set(M81.PERMISSIONS)
    assert {p.action for p in rows if p.matrix_version == "8.0"} == set(M.PERMISSIONS)
    grants = RolePermission.objects.filter(permission__action__startswith="quality.")
    assert set(grants.values_list("permission_id", "role__code", "grant_mode")) == CELLS
    assert set(grants.values_list("max_sensitivity", flat=True)) == {""}
    new = Role.objects.filter(code__in=(QCI, QM))
    assert {(r.code, r.name_fa, r.kind, r.status, r.matrix_version, r.provenance) for r in new} == {
        (c, n, "BUSINESS", "ACTIVE", "8.2", "MIGRATION_SEED") for c, n in M.ROLES.items()
    }
    # outside quality exactly the given cells; no user holds the new roles (DEC-003)
    outside = RolePermission.objects.exclude(permission__action__startswith="quality.")
    row = ("role__code", "permission_id", "grant_mode", "max_sensitivity")
    assert set(outside.filter(role__in=new).values_list(*row)) == {g for g in GIVEN if g[0] in (QCI, QM)}
    of_four = outside.filter(role__code__in=(CM, QAI, QCI, QM))
    assert not of_four.filter(permission__action__startswith="platform.document.").exists()
    # REV-1286: 0060 left the release to this matrix; the quality manager has it and nobody else
    release = RolePermission.objects.filter(permission_id="qa.material_hold.release")
    assert list(release.values_list("role__code", "grant_mode")) == [(QM, "SCOPE")]
    assert not RoleAssignment.objects.filter(role__in=new).exists()
    assert dict(Role.objects.filter(code__in=M.PREVIOUS_VERSIONS).values_list("code", "matrix_version")) == {
        OWNER: "8.1",
        QAI: "8.2",
        CM: "8.1",
        OPERATOR: "8.0",
    }
    store = Role.objects.filter(code__in=STORE)
    assert set(store.values_list("matrix_version", flat=True)) == {"8.1"}


@pytest.mark.django_db
def test_the_material_inspector_loses_only_the_grade() -> None:
    held = RolePermission.objects.filter(role__code=QAI).exclude(permission__action__startswith="quality.")
    before = {a for grants in (V60.GRANTS, V70.GRANTS) for a, roles in grants.items() if QAI in roles}
    now = (before - {a for _r, a, *_ in TAKEN}) | {a for r, a, *_ in GIVEN if r == QAI}
    assert set(held.values_list("permission_id", flat=True)) == now
    assert {
        "qa.material_hold.apply",
        "qa.material_hold.read",
        "warehouse.stock.read",
    } <= now  # inspects, records


@pytest.mark.django_db
def test_the_owner_gets_no_quality_decision_and_an_active_role_is_frozen() -> None:
    assert not {a for a in policy.OWNER_BA_ACTIONS if a.startswith("quality.")}
    tech = Role.objects.create(code="syn_tech_role8", name_fa="نقش فنی ساختگی", kind="TECHNICAL")
    for role, action, rule in (
        (tech, "quality.ncr.close", "ck_role_technical_no_business_approval"),
        (Role.objects.get(code=OWNER), "quality.grade.approve", "ck_role_permission_draft_only"),
        (Role.objects.get(code=QCI), "quality.defect.approve", "ck_role_permission_draft_only"),
        (Role.objects.get(code=QAI), "quality.incoming_inspection.decide", "ck_role_permission_draft_only"),
        (Role.objects.get(code=OWNER), "quality.qc_disposition.decide", "ck_role_permission_draft_only"),
    ):
        with pytest.raises(IntegrityError, match=rule), transaction.atomic():
            RolePermission.objects.create(role=role, permission_id=action, grant_mode="SCOPE")


# ------------------------------------------------------------------------------------------- HTTP grid
ALL_ROLES = (*M.PREVIOUS_VERSIONS, *M.ROLES, *STORE)
# roles of the earlier phases that got nothing here: one user with all of them
NO_CELL = "every other role"


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
@pytest.mark.parametrize("role", [*ALL_ROLES, NO_CELL])
def test_every_role_reaches_exactly_the_operations_of_its_cells(role: str, settings: Any) -> None:
    settings.ALEEKHAN_INTERNAL_CIDRS = INTERNAL_CIDRS  # inside the network only the step-up asks for MFA
    if role == NO_CELL:
        # the hall screen (PHASE_07, DEC-121) holds its one role alone: nobody has it beside another
        screen = RolePermission.objects.filter(role__code="hall_display")
        assert screen.exists() and not screen.filter(permission__action__startswith="quality.").exists()
        others = Role.objects.filter(status="ACTIVE").exclude(code__in=[*ALL_ROLES, "hall_display"])
        assert others.count() >= 20
        codes, held = tuple(others.values_list("code", flat=True)), set()
    else:
        codes, held = (role,), HELD[role]
    user = with_roles(*codes)
    fresh, stale = session_client(user), session_client(user, mfa=False)
    allowed = 0
    reading = {path: op["x-aleekhan-permission"] for path, method, op in OPS if method.upper() == "GET"}
    for path, method, op in OPS:
        op_id, mine = op["operationId"], op["x-aleekhan-permission"] in held
        if op["x-aleekhan-permission"] == "quality.evidence.upload":  # DEC-169: nobody brings a file blindly
            mine = mine and reading[path] in held
        r = _call(fresh, path, method, **if_match(1))
        if mine:
            assert r.status_code not in (401, 403, 500), (op_id, r.content)
        else:
            assert (r.status_code, code(r)) == (403, "ACCESS_DENIED"), (op_id, r.content)
        oc.validate_response(path, method, r)
        allowed += mine
        r = _call(stale, path, method, **if_match(1))
        if mine and op.get("x-aleekhan-mfa-step-up"):
            assert (r.status_code, code(r)) == (401, "MFA_REQUIRED"), (op_id, r.content)
        elif mine:
            assert r.status_code not in (401, 403, 500), (op_id, r.content)
        else:
            assert (r.status_code, code(r)) == (403, "ACCESS_DENIED"), (op_id, r.content)
        oc.validate_response(path, method, r)
    unread = sum(
        op["x-aleekhan-permission"] == "quality.evidence.upload" and reading[p] not in held
        for p, _m, op in OPS
        if op["x-aleekhan-permission"] in held
    )
    assert allowed == sum(op["x-aleekhan-permission"] in held for _p, _m, op in OPS) - unread
    assert unread == (3 if role == QAI else 0)  # permits, releases and product holds are not his
    assert (allowed > 0) is (role not in (NO_CELL, *STORE))  # the hand-over has no operation here


# --------------------------------------------------------------------------------- people, not only roles
def _refusal(fn: Any) -> tuple[str, list[str]]:
    with pytest.raises(AleekhanError) as exc:
        fn()
    return str(exc.value.code), [e.code for e in exc.value.errors]


@pytest.mark.django_db
def test_one_person_with_both_roles_never_decides_on_his_own_record() -> None:
    both, manager = holder(QAI, QM), holder(QM)
    out = grades.propose_grade(
        both.caller,
        code="A",
        name_fa=f8.NOTE,
        applies_to="PRODUCT",
        rank=2,
        idempotency_key=uuid.uuid4(),
    )
    made = out.as_body()
    args = {"note": f8.NOTE, "expected_version": made["row_version"]}

    def approve(who: Any) -> Any:
        return grades.approve_grade(who.caller, uuid.UUID(made["id"]), **args, idempotency_key=uuid.uuid4())

    assert _refusal(lambda: approve(both)) == ("SELF_APPROVAL_FORBIDDEN", ["APPROVER_IS_MAKER"])
    assert _refusal(lambda: approve(holder(QAI))) == ("ACCESS_DENIED", [])
    assert approve(manager).as_body()["state"] == "APPROVED"


@pytest.mark.django_db
def test_an_operator_reports_and_sees_only_his_own_reports() -> None:
    one, two, inspector = holder(OPERATOR), holder(OPERATOR), holder(QCI)
    mine = defects.create_defect_report(
        one.caller, description_fa=f8.NOTE, idempotency_key=uuid.uuid4()
    ).as_body()["id"]
    assert [str(r.pk) for r in reads.list_records(one.caller, "defect_report")] == [mine]
    assert list(reads.list_records(two.caller, "defect_report")) == []
    assert [str(r.pk) for r in reads.list_records(inspector.caller, "defect_report")] == [mine]
    assert _refusal(lambda: reads.list_records(one.caller, "ncr"))[0] == "ACCESS_DENIED"


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
def test_rev1263_both_approvers_open_the_permit_and_its_consent_file_and_approve() -> None:
    """With the roles of the product: nobody here holds a role of another phase."""
    inspector, manager, commercial = with_roles(QCI), with_roles(QM), with_roles(CM)
    g, ser, now = f8.product_grades(), f8.a_serial(), db_now()
    standard = f8.spec_revision(f8.spec(customer=ser.customer))
    f8.criterion(standard, g["A"])
    standard = f8.approve_revision(f8.submit(standard))
    ask = session_client(inspector)
    r = post(ask, "/quality/deviation-permits", {
        "kind": "GRADE_DIFFERENCE", "serial_id": str(ser.pk), "quantity": 1,
        "valid_from": utc(now - DAY), "valid_to": utc(now + DAY), "justification_fa": f8.NOTE,
        "required_grade_id": str(g["A"].pk), "accepted_grade_id": str(g["B"].pk),
        "spec_revision_id": str(standard.pk),
    }, **idem())  # fmt: skip
    assert r.status_code == 201, r.content
    path = f"/quality/deviation-permits/{body(r)['deviation_permit_id']}"
    # the consent is registered for the permit by somebody of the documents module; the inspector attaches it
    permit = QualityDeviationPermit.objects.get(pk=body(r)["deviation_permit_id"])
    stranger, consent = f8.clean_file(user()), f8.file_for(permit)
    name = "customer_consent_document_revision_id"
    version = body(r)["row_version"]
    assert patch(ask, path, {name: str(stranger.pk)}, **if_match(version)).status_code == 404
    listed = body(get(ask, f"{path}/files"))["items"]
    assert [(f["document_revision_id"], f["attached"]) for f in listed] == [(str(consent.pk), False)]
    r = patch(ask, path, {name: str(consent.pk)}, **if_match(version))
    assert r.status_code == 200, r.content
    r = post(ask, f"{path}/submit", {"note": f8.NOTE}, **if_match(body(r)["row_version"]))
    assert r.status_code == 200, r.content
    for who, capacity, state in ((manager, "QA", "SUBMITTED"), (commercial, "COMMERCIAL", "APPROVED")):
        c = session_client(who)
        seen = body(get(c, path))
        file = seen["customer_consent_document_revision_id"]
        assert file == str(consent.pk)
        listed = body(get(c, f"{path}/files"))["items"]
        assert [(f["document_revision_id"], f["attached"]) for f in listed] == [(file, True)]
        # not through the documents module
        assert get(c, f"/documents/{consent.document_id}/revisions/{file}").status_code == 403
        r = post(
            c, f"{path}/approve", {"capacity": capacity, "note": f8.NOTE}, **if_match(seen["row_version"])
        )
        assert (r.status_code, body(r)["state"]) == (200, state), r.content


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
@pytest.mark.parametrize("with_hold", [False, True])
def test_n86_a_case_is_closed_by_the_quality_manager_who_did_not_act(with_hold: bool) -> None:
    """The roles, rights and gates of the product: an action that was done, evidence, another person."""
    lot = f6.received_lot()[0]
    maker, both, manager = with_roles(QAI), with_roles(QAI, QM), with_roles(QM)
    inspector, doubled, qm = (session_client(u) for u in (maker, both, manager))
    proof: dict[str, Any] = {"note": f8.NOTE}

    def send(c: Any, path: str, data: dict[str, Any], *want: Any) -> Any:
        """A write with the current version; ``want`` = (status, code, reason) of a refusal."""
        kind = path.rsplit("/", 1)[0] if path.count("/") > 3 else path
        r = post(c, path, data, **if_match(body(get(qm, kind))["row_version"]))
        if want:
            assert (r.status_code, code(r)) == want[:2], r.content
            assert want[2] is None or want[2] in [e["code"] for e in body(r)["errors"]], r.content
        else:
            assert r.status_code == 200, r.content
        return body(r)

    hold = None
    if with_hold:
        r = post(doubled, "/qa/material-holds", {"material_lot_id": str(lot.pk), "reason": f8.NOTE}, **idem())
        hold = body(r)["quality_hold_id"]
    r = post(inspector, "/quality/ncrs", {
        "subject_kind": "MATERIAL_LOT", "material_lot_id": str(lot.pk), "severity": "MINOR",
        "title_fa": f8.NOTE, "description_fa": f8.NOTE, "defect_ids": [],
    }, **idem())  # fmt: skip
    assert r.status_code == 201, r.content
    case = f"/quality/ncrs/{body(r)['ncr_id']}"
    file = f8.file_for(QualityNcr.objects.get(pk=body(r)["ncr_id"]))
    proof["evidence_document_revision_ids"] = [str(file.pk)]
    why = {"quality_hold_id": hold} if hold else {"no_hold_reason": f8.NOTE}
    send(inspector, f"{case}/contain", {"containment_note": f8.NOTE, **why})
    send(inspector, f"{case}/investigate", {"root_cause_fa": f8.NOTE, "evidence_document_revision_ids": []})
    note = {"note": f8.NOTE}
    send(qm, f"{case}/approve-action", note, 409, "STATE_TRANSITION_NOT_ALLOWED", "CAPA_ACTION_MISSING")
    actions = []
    for _ in range(2):
        plan = {"kind": "CORRECTIVE", "description_fa": f8.NOTE, "owner_user_id": str(both.pk)}
        r = post(inspector, f"{case}/capa-actions", plan, **idem())
        assert r.status_code == 201, r.content
        actions.append(f"/quality/capa-actions/{body(r)['capa_action_id']}")
    denied = (403, "ACCESS_DENIED", None)
    send(inspector, f"{case}/approve-action", note, *denied)
    send(qm, f"{case}/approve-action", note)
    act, lost = actions
    send(inspector, f"{lost}/cancel-approved", {"reason": f8.NOTE}, *denied)
    send(qm, f"{lost}/cancel-approved", {"reason": f8.NOTE})
    not_yet = (409, "STATE_TRANSITION_NOT_ALLOWED", "CAPA_NOT_EFFECTIVE")
    send(qm, f"{case}/verify", proof, *not_yet)  # approved, but nobody has done it
    send(doubled, f"{act}/complete", proof)
    send(qm, f"{case}/verify", proof, *not_yet)  # done, the effect is not checked

    effect, itself = (
        {"result": "EFFECTIVE", **proof},
        (403, "SELF_APPROVAL_FORBIDDEN", "VERIFIER_IS_ACTION_OWNER"),
    )
    bare = {"note": f8.NOTE, "evidence_document_revision_ids": []}
    send(inspector, f"{act}/effectiveness-checks", effect, *denied)
    send(doubled, f"{act}/effectiveness-checks", effect, *itself)  # a quality manager, but he did it
    send(qm, f"{act}/effectiveness-checks", {**effect, **bare}, 400, "VALIDATION_FAILED", None)
    send(qm, f"{act}/effectiveness-checks", effect)
    send(inspector, f"{case}/verify", proof, *denied)
    send(doubled, f"{case}/verify", proof, *itself)
    send(qm, f"{case}/verify", bare, 400, "VALIDATION_FAILED", None)
    last = {**proof, "verification_acknowledged": True}
    send(qm, f"{case}/close", last, 409, "STATE_TRANSITION_NOT_ALLOWED", "NCR_NOT_VERIFIED")
    send(qm, f"{case}/verify", proof)
    send(inspector, f"{case}/close", last, *denied)
    send(qm, f"{case}/close", {**last, **bare}, 400, "VALIDATION_FAILED", None)
    if with_hold:
        send(qm, f"{case}/close", last, 409, "STATE_TRANSITION_NOT_ALLOWED", "NCR_HOLD_STILL_ACTIVE")
        assert body(get(qm, case))["state"] == "VERIFIED"
        # REV-1286: the quality manager releases it, but not the one who applied it
        end = {"disposition": "RELEASE", "note": f8.NOTE}
        kept = f"/qa/material-holds/{hold}"
        for who, status, reason in ((inspector, 403, "ACCESS_DENIED"), (doubled, 403, "APPROVER_IS_MAKER")):
            r = post(who, f"{kept}/release", end, **if_match(1))
            assert r.status_code == status and reason in {
                code(r),
                *(e["code"] for e in body(r).get("errors", [])),
            }
        r = post(qm, f"{kept}/release", end, **if_match(1))
        assert (r.status_code, body(r)["status"]) == (200, "RELEASED"), r.content
    send(qm, f"{case}/close", last)
    assert body(get(qm, case))["state"] == "CLOSED"


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
def test_rev1280_the_files_of_a_record_and_no_other_file(settings: Any, tmp_path: Any) -> None:
    """The four roles with the files of one case and one permit; the bytes are real (encrypted, synthetic)."""
    settings.ALEEKHAN_DOCUMENT_STORAGE_ROOT = str(tmp_path)
    case, other = f8.ncr(), f8.ncr()
    by_code = f8.product_grades()
    stored: dict[str, Any] = {"data": b"synthetic bytes"}
    consent = f8.clean_file(user(), **stored)
    permit = f8.permit(by_code["A"], by_code["B"], customer_consent_document_revision=consent)
    declared, proof = f8.file_for(case, **stored), f8.clean_file(user(), **stored)
    f8.evidence(case, document_revision=proof)
    secret, foreign = f8.file_for(case, sensitivity="S3", **stored), f8.file_for(other, **stored)
    f8.evidence(case, document_revision=secret)  # attached, and still above the level
    supplier = f8.clean_file(user(), document_type="supplier_contract", sensitivity="S2", **stored)
    waiting = f8.file_for(case, clean=False)
    of_case, of_permit = f"/quality/ncrs/{case.pk}", f"/quality/deviation-permits/{permit.pk}"
    tpl = {
        of_case: "/quality/ncrs/{ncr_id}/files",
        of_permit: "/quality/deviation-permits/{deviation_permit_id}/files",
    }
    may = {QAI: (of_case,), QCI: (of_case, of_permit), QM: (of_case, of_permit), CM: (of_permit,)}
    for role, open_to in may.items():
        who = with_roles(role)
        c = session_client(who)
        for path in (of_case, of_permit):
            mine = {declared.pk, proof.pk} if path == of_case else {consent.pk}
            r = get(c, f"{path}/files")
            oc.validate_response(tpl[path], "get", r)
            if path not in open_to:
                assert r.status_code == 403
                assert get(c, f"{path}/files/{proof.pk}/content").status_code == 403
                continue
            assert {f["document_revision_id"] for f in body(r)["items"]} == {str(pk) for pk in mine}
            for pk in mine:
                before = AuditEvent.objects.filter(action="platform.document.download").count()
                r = get(c, f"{path}/files/{pk}/content")
                oc.validate_response(f"{tpl[path]}/{{document_revision_id}}/content", "get", r)
                assert (r.status_code, r.content) == (200, b"synthetic bytes")
                assert r["Content-Disposition"].startswith("attachment;")
                assert r["X-Content-Type-Options"] == "nosniff"
                seen = AuditEvent.objects.filter(action="platform.document.download")
                row = seen.order_by("-occurred_at").first()
                assert seen.count() == before + 1 and row is not None
                assert (row.actor_id, row.resource_id) == (who.pk, str(pk))
            for rev in (secret, foreign, supplier, waiting):
                r = get(c, f"{path}/files/{rev.pk}/content")
                assert (r.status_code, code(r)) == (404, "NOT_FOUND"), (role, r.content)
        # the way of the review: an unrelated supplier contract, and the documents module as a whole
        assert get(c, "/documents").status_code == 403
        at = f"/documents/{supplier.document_id}/revisions/{supplier.pk}"
        assert get(c, at).status_code == get(c, f"{at}/content").status_code == 403


@pytest.mark.django_db
def test_rev1281_who_worked_on_a_case_never_decides_it_whatever_roles_he_holds() -> None:
    """The path of the review: one person with both roles, everything else done by other people."""
    both, manager, inspector = holder(QAI, QM), holder(QM), holder(QCI)

    def call(fn: Any, who: Any, record: Any, **kw: Any) -> Any:
        record.refresh_from_db()
        key = uuid.uuid4()
        return fn(who.caller, record.pk, **kw, expected_version=record.row_version, idempotency_key=key)

    def proof(who: Any) -> dict[str, Any]:
        return {"note": f8.NOTE, "evidence_document_revision_ids": [str(f8.clean_file(who.user).pk)]}

    def refused(fn: Any, record: Any, **kw: Any) -> None:
        want = ("SELF_APPROVAL_FORBIDDEN", ["VERIFIER_WORKED_ON_CASE"])
        assert _refusal(lambda: call(fn, both, record, **proof(both), **kw)) == want

    # each kind of work is enough: (opened, contained, analysed)
    for mine in range(3):
        people = [both.user if n == mine else inspector.user for n in range(3)]
        case = f8.investigate(f8.contain(f8.ncr(by=people[0]), people[1]), people[2])
        act = f8.action(case, owner=inspector.user, by=inspector.user)
        call(ncr.approve_action_plan, manager, case, note=f8.NOTE)
        call(capa.complete_action, inspector, act, **proof(inspector))
        refused(capa.check_effectiveness, act, result="EFFECTIVE")
        call(capa.check_effectiveness, manager, act, result="EFFECTIVE", **proof(manager))
        refused(ncr.verify_ncr, case)
        call(ncr.verify_ncr, manager, case, **proof(manager))
        refused(ncr.close_ncr, case, verification_acknowledged=True)
        done = call(ncr.close_ncr, manager, case, **proof(manager), verification_acknowledged=True)
        assert done.state == "CLOSED"  # the manager who approved, checked and verified may close


@pytest.mark.django_db
def test_rev1282_the_owner_of_an_action_can_complete_it() -> None:
    inspector, manager = holder(QCI), holder(QM)
    case = f8.investigated()

    def plan(who: Any) -> Any:
        return capa.create_action(
            inspector.caller, case.pk, kind="CORRECTIVE", description_fa=f8.NOTE,
            owner_user_id=str(who.pk), idempotency_key=uuid.uuid4(),
        )  # fmt: skip

    want = ("VALIDATION_FAILED", ["ACTION_OWNER_CANNOT_COMPLETE"])
    for who in (manager, holder("production_manager"), holder("employee")):
        assert _refusal(lambda who=who: plan(who)) == want
    made = plan(holder(QAI))

    def change(who: Any) -> Any:
        return capa.update_action(
            inspector.caller, made.id, changes={"owner_user_id": str(who.pk)}, expected_version=1,
            idempotency_key=uuid.uuid4(),
        )  # fmt: skip

    assert _refusal(lambda: change(manager)) == want
    assert change(inspector).state == "PLANNED"


# ------------------------------------------------------------------------------------------- reverse
def _versions() -> dict[str, str]:
    return {c: v for c, _k, _s, v in _catalogue()["roles"] if c in M81.PREVIOUS_VERSIONS}


def _cells() -> set[tuple[Any, ...]]:
    return set(
        _rows(
            "SELECT r.code, g.permission_action, g.grant_mode, g.max_sensitivity "
            "FROM platform_role_permission g JOIN platform_role r ON r.id = g.role_id"
        )
    )


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase04_tx")
def test_the_reverse_of_v81_restores_v80_also_with_people_in_the_roles() -> None:
    whole, catalogue, before = _snapshot(), _catalogue(), _cells()
    try:
        _migrate((names.APP, names.MATRIX_V81))  # what came later is not the subject here
        rows_only = _snapshot()
        _migrate((names.APP, names.INCOMING))
        assert names.MATRIX_V81 not in _applied() and names.MATRIX in _applied()
        assert _versions() == {OWNER: "8.0", QAI: "8.0", CM: "8.0", QCI: "8.0", QM: "8.0"} | dict.fromkeys(
            STORE, "7.0"
        )
        assert _cells() == {c for c in before if c[1] not in M81.PERMISSIONS} - NAMES - TOOLS  # 0811 too
        assert _snapshot() == rows_only
        assert not _rows("SELECT tgname FROM pg_trigger WHERE tgname LIKE 'trg_role%%' AND tgenabled = 'D'")
    finally:
        _migrate(_leaf())
    assert (_snapshot(), _catalogue(), _cells()) == (whole, catalogue, before)
    assert not _rows("SELECT tgname FROM pg_trigger WHERE tgname LIKE 'trg_role%%' AND tgenabled = 'D'")


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase04_tx")
def test_v82_has_two_independent_blocks_and_its_reverse_restores_v81() -> None:
    assert set(M82.BLOCKS) == {"material_names", "instruments"}
    assert {(*cell, "SCOPE", "") for cell in M82.MATERIAL_NAMES} == NAMES
    assert {(*cell, "SCOPE", "") for cell in M82.INSTRUMENTS} == TOOLS
    # only reading, only existing rights, and none of those that open more than was asked for
    assert all(a.endswith(".read") for _r, a in M82.CELLS) and not hasattr(M82, "PERMISSIONS")
    wide = {
        "warehouse.snapshot.read",
        "identity.serial.read",
        "identity.customer.read",
        "commercial.order.read",
    }
    for role in (QAI, QCI, QM):
        held = set(RolePermission.objects.filter(role__code=role).values_list("permission_id", flat=True))
        assert not held & wide, role
        assert role != QCI or not {a for a in held if a.startswith(("production.", "warehouse."))}
    schema, catalogue, before = _snapshot(), _catalogue(), _cells()
    try:
        _migrate((names.APP, names.MATRIX_V82))  # first the phases on top (PHASE_09), which change the schema
        below = _snapshot()
        _migrate((names.APP, names.REMNANTS))
        assert names.MATRIX_V82 not in _applied()
        assert _cells() == before - NAMES - TOOLS
        assert {c: v for c, v in _versions().items() if c in (QAI, QCI, QM)} == dict.fromkeys(
            (QAI, QCI, QM), "8.1"
        )
        assert _snapshot() == below
    finally:
        _migrate(_leaf())
    assert (_snapshot(), _catalogue(), _cells()) == (schema, catalogue, before)
    assert not _rows("SELECT tgname FROM pg_trigger WHERE tgname LIKE 'trg_role%%' AND tgenabled = 'D'")


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase04_tx")
def test_v81_never_replaces_a_newer_version_of_another_phase() -> None:
    assert_throwaway_test_db(connection.settings_dict, django_settings.ALEEKHAN_ENV)

    def set_version(version: str) -> None:
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
            cur.execute(
                "UPDATE platform_role SET matrix_version = %s WHERE code = 'warehouse_officer'", [version]
            )
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
            cur.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")

    try:
        _migrate((names.APP, names.INCOMING))
        set_version("7.1")
        with pytest.raises(
            RuntimeError, match=r"PHASE08_MATRIX_VERSION_CONFLICT: .*warehouse_officer.* 7\.1"
        ):
            _migrate(_leaf())
        assert names.MATRIX_V81 not in _applied()
        assert not Permission.objects.filter(action=HAND_OVER).exists()
    finally:
        set_version("7.0")
        _migrate(_leaf())
    assert _leaf() == p09.HEAD


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase04_tx")
def test_the_reverse_restores_matrix_v70_and_forward_the_same_rows() -> None:
    def cells() -> set[tuple[Any, ...]]:
        return set(
            _rows(
                "SELECT r.code, g.permission_action, g.grant_mode, g.max_sensitivity "
                "FROM platform_role_permission g JOIN platform_role r ON r.id = g.role_id"
            )
        )

    assert _leaf() == p09.HEAD
    schema, catalogue, before = _snapshot(), _catalogue(), cells()
    try:
        _migrate((names.APP, names.ROLLBACK_GUARD))
        assert names.MATRIX not in _applied() and names.ROLLBACK_GUARD in _applied()
        assert _catalogue() == names.without_v80(catalogue)
        assert cells() == {c for c in before if not c[1].startswith("quality.")} - GIVEN | TAKEN
        versions = {c: v for c, _k, _s, v in _catalogue()["roles"] if c in M.PREVIOUS_VERSIONS}
        assert versions == {OWNER: "6.1", QAI: "7.0", CM: "6.0", OPERATOR: "7.0"}
        # the guards are on again
        assert not _rows("SELECT tgname FROM pg_trigger WHERE tgname LIKE 'trg_role%%' AND tgenabled = 'D'")
    finally:
        _migrate(_leaf())
    assert (_snapshot(), _catalogue(), cells()) == (schema, catalogue, before)
    assert not _rows("SELECT tgname FROM pg_trigger WHERE tgname LIKE 'trg_role%%' AND tgenabled = 'D'")


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase04_tx")
@pytest.mark.parametrize(("role", "ended"), [(QCI, False), (QM, False), (QM, True)])
def test_the_reverse_is_refused_while_a_new_role_has_an_assignment(role: str, ended: bool) -> None:
    assert_throwaway_test_db(connection.settings_dict, django_settings.ALEEKHAN_ENV)
    who = holder(role)
    if ended:
        RoleAssignment.objects.filter(role__code=role, user=who.user).update(
            status="REVOKED", revoked_at=Now(), revoked_by=who.user, revoke_reason=f8.NOTE
        )
    try:
        with pytest.raises(RuntimeError, match=rf"PHASE08_MATRIX_ROLLBACK_REFUSED: .*{role}"):
            _migrate(P07_HEAD)
        # the empty product tables above it are gone already: every migration is its own transaction
        assert _applied() & set(names.MIGRATIONS) == {
            names.CORE,
            names.GUARDS,
            names.ROLLBACK_GUARD,
            names.MATRIX,
        }
        assert set(Role.objects.filter(code__in=M.ROLES).values_list("code", flat=True)) == {QCI, QM}
        assert RoleAssignment.objects.filter(role__code=role, user=who.user).count() == 1
    finally:
        _migrate(_leaf())
    assert _leaf() == p09.HEAD
