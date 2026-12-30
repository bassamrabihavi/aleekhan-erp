"""PHASE_04 / 04.7 privacy and permission tests (gaps left by the 04.3 engine grid and the 04.4 HTTP grid).
Real session authentication, real PostgreSQL, synthetic users and data only (R-38, DEC-060).

1. The matrix is the seed: on the migrated database (non-transactional), the grants of every PHASE_04 action
   for every one of the 23 seeded roles equal the frozen constant ``0042.GRANTS`` (DEC-074 (a) APPROVED) with
   the matrix v6.3 move of 0062 (DEC-011 item 5: ``0062.REVOKES`` / ``0062.GRANTS``); MFA flags equal
   ``0042.PERMISSIONS``. Threat rows of docs/security/PHASE_04_SECURITY_CHECKLIST.md pinned here: the planner
   (``planning_officer``) cannot approve or publish anything; ``planning_manager`` is the only publisher of a
   standard (matrix v6.3); ``owner_admin`` (the employer's admin role) holds no observation, review, publish
   or sheet-issue right - admin rights are not business approval (DEC-003); the technical / audit roles
   (``it_ops``, ``security_auditor``) and ``employee`` hold no PHASE_04 permission at all.
2. HTTP allow / deny for the 12 roles the 04.4 grid (``test_api_phase04_contract``, 10 roles) does not walk:
   every PHASE_04 operation, 403 ``ACCESS_DENIED`` without the grant, never 401 / ACCESS_DENIED / 5xx with it;
   responses validated against the contract. Together with 04.4: every seeded role x every operation.
3. Fresh MFA over HTTP: every MFA-flagged PHASE_04 operation answers 401 ``MFA_REQUIRED`` to every holder role
   whose session has no fresh MFA verification (the 04.3 grid checks the engine only).
4. Observer A vs B (object scope, TC04): an observer not listed on the study can neither record into it nor
   correct / flag an observation of it; the observer never decides the exclusion of an own observation
   (no review right: ``ACCESS_DENIED``); no observation carries an operator identity (DEC-080).
5. The final log is not deletable: no DELETE operation exists for observations / corrections in the contract;
   raw observations and corrections cannot be deleted or rewritten even by the schema owner (triggers);
   the audit rows written by PHASE_04 use cases are append-only and the hash chain verifies.
6. No cost / price / salary / wage column in any PHASE_04 table (material_* and the PHASE_04 engineering
   tables) and no such property in any PHASE_04 response schema; no export operation (CSV injection n/a).
"""

from __future__ import annotations

import re
import uuid
from importlib import import_module
from typing import Any

import pytest
from django.db import IntegrityError, InternalError, connection, transaction

from platform_core.devtools.phase02_engine import Who, chain, holder
from platform_core.devtools.phase04_engine import approved_opc
from platform_core.engine.errors import AleekhanError
from platform_core.engineering import time_study
from platform_core.engineering.time_models import TimeObservation, TimeObservationCorrection
from platform_core.identity.models import Permission, RolePermission
from platform_core.models import AuditEvent

from . import openapi_contract as oc
from .phase01_api import code, session_client, with_roles
from .test_api_phase04_contract import ALL_OPS, FORBIDDEN_PROPERTY, _probe
from .test_api_phase04_contract import GRID_ROLES as GRID_ROLES_044

_SEED = import_module("platform_core.migrations.0010_seed_phase01_catalogue")
_V20 = import_module("platform_core.migrations.0022_dec057_matrix_v20")
_V30 = import_module("platform_core.migrations.0033_dec062_matrix_v30")
_V40 = import_module("platform_core.migrations.0042_dec074_matrix_v40")
_V63 = import_module("platform_core.migrations.0062_dec011_matrix_v63")
_V64 = import_module("platform_core.migrations.0064_dec011_style_time_groups")

ROLES: tuple[str, ...] = tuple(sorted({*_SEED.ROLES, *_V20.ROLES, *_V30.ROLES, *_V40.ROLES, *_V63.ROLES}))
# matrix v6.4 (0064, DEC-011 item 6): the three style time group permissions join the PHASE_04 set
_PERMISSIONS = {**_V40.PERMISSIONS, **_V64.NEW_PERMISSIONS}
ACTIONS = frozenset(_PERMISSIONS)
MFA_ACTIONS = frozenset(a for a, (_d, mfa, _ba, _sod) in _PERMISSIONS.items() if mfa)


def _effective(r: str) -> frozenset[str]:
    v40 = {a for a, codes in _V40.GRANTS.items() if r in codes}
    revoked = {a for a, codes in _V63.REVOKES.items() if r in codes}
    v63 = {a for a, codes in _V63.GRANTS.items() if r in codes}
    v64 = {a for a, codes in _V64.GRANTS.items() if r in codes}
    return frozenset((v40 - revoked) | v63 | v64)


MATRIX: dict[str, frozenset[str]] = {r: _effective(r) for r in ROLES}
GAP_ROLES: tuple[str, ...] = tuple(r for r in ROLES if r not in GRID_ROLES_044)
OPS = [(p, m, op) for p, m, op in ALL_OPS if op.get("x-aleekhan-permission")]


# ------------------------------------------------------------------------------- 1. matrix == the seed
def test_scope_every_role_and_every_phase04_operation() -> None:
    assert len(ROLES) == 23, ROLES  # + planning_manager (matrix v6.3 publisher)
    assert set(GRID_ROLES_044) <= set(ROLES) and len(GAP_ROLES) == 12, GAP_ROLES
    assert {op["x-aleekhan-permission"] for _p, _m, op in OPS} == ACTIONS
    assert len(OPS) == len(ALL_OPS)  # every PHASE_04 operation names a permission (none public)


@pytest.mark.django_db
def test_migrated_phase04_grants_equal_the_seed_constant() -> None:
    rows = RolePermission.objects.filter(permission__action__in=ACTIONS).values_list(
        "role__code", "permission__action"
    )
    db: dict[str, set[str]] = {r: set() for r in ROLES}
    for role, action in rows:
        db[role].add(action)
    assert {r: frozenset(a) for r, a in db.items()} == MATRIX
    flagged = set(
        Permission.objects.filter(action__in=ACTIONS, mfa_step_up=True).values_list("action", flat=True)
    )
    assert flagged == MFA_ACTIONS
    holders = {a: {r for r, held in MATRIX.items() if a in held} for a in ACTIONS}
    # threat rows: planner cannot approve / publish; one publisher; admin != business approval
    assert not {a for a in MATRIX["planning_officer"] if a.endswith((".approve", ".publish", ".review"))}
    assert holders["engineering.time_standard.publish"] == {"planning_manager"}  # matrix v6.3
    assert holders["engineering.production_sheet.issue"] == {"planning_officer"}
    owner = MATRIX["owner_admin"]
    for action in (
        "engineering.time_standard.publish",
        "engineering.time_observation.record",
        "engineering.time_observation.review",
        "engineering.production_sheet.issue",
        "engineering.bom.manage",
        "engineering.opc.manage",
    ):
        assert action not in owner, action
    for role in ("it_ops", "security_auditor", "employee"):
        assert MATRIX[role] == frozenset(), role
    assert all(a.endswith(".read") for a in MATRIX["management_viewer"]), MATRIX["management_viewer"]
    # the observer records and reads; never manages, reviews, approves or publishes
    assert MATRIX["time_study_observer"] == {
        "engineering.opc.read",
        "engineering.time_study.read",
        "engineering.time_observation.record",
        "engineering.time_standard.read",
    }


# --------------------------------------------------------- 2. HTTP allow / deny, the roles 04.4 does not walk
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
@pytest.mark.parametrize("role", GAP_ROLES)
def test_every_other_role_gets_exactly_the_phase04_operations_the_matrix_grants(role: str) -> None:
    c = session_client(with_roles(role))
    held = MATRIX[role]
    allowed = refused = 0
    for path, method, op in OPS:
        r = _probe(c, path, method)
        assert r.status_code < 500, (role, op["operationId"], r.content[:300])
        oc.validate_response(path, method, r)
        if op["x-aleekhan-permission"] in held:
            assert r.status_code != 401 and not (r.status_code == 403 and code(r) == "ACCESS_DENIED"), (
                role,
                op["operationId"],
                r.status_code,
            )
            allowed += 1
        else:
            assert r.status_code == 403 and code(r) == "ACCESS_DENIED", (
                role,
                op["operationId"],
                r.status_code,
            )
            refused += 1
    assert allowed + refused == len(OPS)
    assert (allowed > 0) is bool(held), role


# ------------------------------------------------------------------------------- 3. fresh MFA over HTTP
MFA_CASES = [
    (path, method, op, role)
    for path, method, op in OPS
    if op["x-aleekhan-permission"] in MFA_ACTIONS
    for role in ROLES
    if op["x-aleekhan-permission"] in MATRIX[role]
]
MFA_HOLDERS = sorted({h for *_x, h in MFA_CASES})


def test_every_mfa_operation_has_holders_and_the_contract_flag() -> None:
    # matrix v6.3: planning_manager publishes (MFA); production_manager keeps the time-policy approval (MFA)
    assert MFA_HOLDERS == ["engineering_approver", "owner_admin", "planning_manager", "production_manager"]
    ops = {op["operationId"] for _p, _m, op, _h in MFA_CASES}
    assert ops == {op["operationId"] for _p, _m, op in OPS if op["x-aleekhan-permission"] in MFA_ACTIONS}
    for _p, _m, op, _h in MFA_CASES:
        assert op.get("x-aleekhan-mfa-step-up") is True, op["operationId"]


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
@pytest.mark.parametrize("holder_role", MFA_HOLDERS)
def test_mfa_operations_need_a_fresh_step_up_over_http(holder_role: str) -> None:
    stale = session_client(with_roles(holder_role), mfa=False)
    checked = 0
    for path, method, op, h in MFA_CASES:
        if h != holder_role:
            continue
        r = _probe(stale, path, method)
        assert r.status_code == 401 and code(r) == "MFA_REQUIRED", (
            holder_role,
            op["operationId"],
            r.status_code,
        )
        oc.validate_response(path, method, r)
        checked += 1
    assert checked > 0


# ------------------------------------------------------------------------------- 4. observer A vs B
def _refused(fn: Any, reason: str) -> None:
    with pytest.raises(AleekhanError) as exc:
        fn()
    assert reason in [e.code for e in exc.value.errors] or str(exc.value.code) == reason, exc.value.errors


def _observe(who: Who, study_id: uuid.UUID, minute: int = 0) -> Any:
    import datetime as dt

    t0 = dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.UTC) + dt.timedelta(minutes=minute)
    return time_study.record_observation(
        who.caller,
        study_id,
        idempotency_key=uuid.uuid4(),
        observation_kind="REPETITIVE_UNIT",
        start_utc=t0,
        end_utc=t0 + dt.timedelta(seconds=60),
        quantity_input="1",
        quantity_good="1",
        quantity_scrap="0",
        person_active_seconds=["40"],
    )[0]


@pytest.mark.django_db
def test_observer_b_never_writes_into_the_study_of_observer_a() -> None:
    engo, enga = holder("engineering_officer"), holder("engineering_approver")
    a, b, pm = holder("time_study_observer"), holder("time_study_observer"), holder("production_manager")
    _s, sr = chain()
    _opc, ops = approved_opc(engo, enga, sr.pk)
    st = time_study.create_study(
        engo.caller,
        opc_operation_id=ops[0].pk,
        purpose="مطالعه ساختگی",
        observation_type="REPETITIVE_UNIT",
        observer_ids=[a.user.pk],
    )
    st = time_study.start_study(engo.caller, st.pk, expected_version=st.row_version)
    mine = _observe(a, st.pk)
    _refused(lambda: _observe(b, st.pk, 5), "OBSERVER_NOT_OF_STUDY")
    corrected = time_study.effective_values(mine).correctable()
    corrected["quantity_good"] = "0"
    corrected["quantity_scrap"] = "1"
    _refused(
        lambda: time_study.correct_observation(
            b.caller, mine.pk, idempotency_key=uuid.uuid4(), corrected=corrected, reason="دلیل ساختگی"
        ),
        "OBSERVER_NOT_OF_STUDY",
    )
    _refused(
        lambda: time_study.flag_anomaly(
            b.caller, mine.pk, reason="دلیل ساختگی", expected_version=mine.row_version, request_exclusion=True
        ),
        "OBSERVER_NOT_OF_STUDY",
    )
    # A requests the exclusion of A's own observation; A cannot decide it (no review right, and SoD)
    flagged = time_study.flag_anomaly(
        a.caller, mine.pk, reason="ناهنجاری ساختگی", expected_version=mine.row_version, request_exclusion=True
    )
    with pytest.raises(AleekhanError) as exc:
        time_study.decide_exclusion(
            a.caller, flagged.pk, approve=True, reason="دلیل ساختگی", expected_version=flagged.row_version
        )
    assert str(exc.value.code) == "ACCESS_DENIED"
    decided = time_study.decide_exclusion(
        pm.caller, flagged.pk, approve=True, reason="تأیید ساختگی", expected_version=flagged.row_version
    )
    assert decided.exclusion == "APPROVED"
    # DEC-080: no operator identity on a raw observation
    cols = {f.name for f in TimeObservation._meta.get_fields()}
    assert not {c for c in cols if re.search(r"operator_(id|name|code)|personnel|employee", c)}, cols


# --------------------------------------------------------------------------- 5. final log not deletable
def test_contract_has_no_delete_for_observations_or_corrections() -> None:
    for path, method, op in ALL_OPS:
        if "observation" in path or "correction" in path:
            assert method != "delete", op["operationId"]
            assert not op["operationId"].lower().startswith(("delete", "remove")), op["operationId"]


@pytest.mark.django_db
def test_raw_observations_corrections_and_audit_are_append_only_at_the_db() -> None:
    engo, enga = holder("engineering_officer"), holder("engineering_approver")
    tso = holder("time_study_observer")
    _s, sr = chain()
    _opc, ops = approved_opc(engo, enga, sr.pk)
    st = time_study.create_study(
        engo.caller,
        opc_operation_id=ops[0].pk,
        purpose="مطالعه ساختگی",
        observation_type="REPETITIVE_UNIT",
        observer_ids=[tso.user.pk],
    )
    st = time_study.start_study(engo.caller, st.pk, expected_version=st.row_version)
    o = _observe(tso, st.pk)
    corrected = time_study.effective_values(o).correctable()
    corrected["quantity_good"] = "0"
    corrected["quantity_scrap"] = "1"
    c, _made = time_study.correct_observation(
        tso.caller, o.pk, idempotency_key=uuid.uuid4(), corrected=corrected, reason="اصلاح ساختگی"
    )
    attempts = {
        "delete observation": ("DELETE FROM engineering_time_observation WHERE id = %s", [o.pk]),
        "rewrite raw value": (
            "UPDATE engineering_time_observation SET quantity_good = 9 WHERE id = %s",
            [o.pk],
        ),
        "delete correction": ("DELETE FROM engineering_time_observation_correction WHERE id = %s", [c.pk]),
        "rewrite correction": (
            "UPDATE engineering_time_observation_correction SET reason = 'x' WHERE id = %s",
            [c.pk],
        ),
    }
    for name, (sql, params) in attempts.items():
        with pytest.raises((IntegrityError, InternalError)), transaction.atomic(), connection.cursor() as cur:
            cur.execute(sql, params)  # even as the test DB owner: refused by the 0040 triggers
        assert TimeObservation.objects.filter(pk=o.pk, quantity_good=1).exists(), name
    assert TimeObservationCorrection.objects.filter(pk=c.pk).exists()
    # the PHASE_04 audit rows (study, observation, correction, OPC approval) are append-only too
    ids = list(
        AuditEvent.objects.filter(resource_type__startswith="engineering.").values_list("id", flat=True)
    )
    assert len(ids) >= 5
    for sql in (
        "DELETE FROM platform_audit_event WHERE id = ANY(%s)",
        "UPDATE platform_audit_event SET reason = 'x' WHERE id = ANY(%s)",
    ):
        with pytest.raises((IntegrityError, InternalError)), transaction.atomic(), connection.cursor() as cur:
            cur.execute(sql, [ids])
    from platform_core.engine.audit_chain import verify_chain

    assert verify_chain().status == "OK"


# ------------------------------------------------------------------- 6. no cost / salary data, no export
@pytest.mark.django_db
def test_no_cost_price_salary_or_wage_column_in_phase04_tables() -> None:
    with connection.cursor() as cur:
        cur.execute(
            "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'public' "
            "AND (table_name LIKE 'material\\_%' OR table_name ~ '^engineering_(material_role|colour|finish|"
            "print_type|waste_rule|waste_rule_revision|bom_[a-z_]+|resource_class|operation_template|opc_[a-z_]+|"
            "time_[a-z_]+|production_sheet)$')"
        )
        cols = cur.fetchall()
    assert len({t for t, _c in cols}) >= 27, sorted({t for t, _c in cols})
    bad = [(t, c) for t, c in cols if FORBIDDEN_PROPERTY.search(c) or re.search(r"stock|supplier", c)]
    assert bad == []


def _properties(node: Any, seen: set[int]) -> set[str]:
    out: set[str] = set()
    if isinstance(node, dict):
        if "$ref" in node:
            ref = node["$ref"].rsplit("/", 1)[-1]
            target = oc.spec()["components"]["schemas"].get(ref)
            if target is not None and id(target) not in seen:
                seen.add(id(target))
                out |= _properties(target, seen)
        for k, v in node.get("properties", {}).items():
            out.add(k)
            out |= _properties(v, seen)
        for key in ("items", "allOf", "oneOf", "anyOf", "additionalProperties"):
            if key in node:
                out |= _properties(node[key], seen)
    elif isinstance(node, list):
        for x in node:
            out |= _properties(x, seen)
    return out


def test_no_cost_or_salary_property_and_no_export_in_phase04_responses() -> None:
    props: set[str] = set()
    for _path, _method, op in ALL_OPS:
        for resp in op.get("responses", {}).values():
            for media, content in resp.get("content", {}).items():
                assert "csv" not in media and "spreadsheet" not in media, (op["operationId"], media)
                props |= _properties(content.get("schema", {}), set())
    assert len(props) > 50
    assert not {p for p in props if FORBIDDEN_PROPERTY.search(p) or p in ("operator_id", "operator_name")}
