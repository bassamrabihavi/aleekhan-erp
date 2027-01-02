"""07.2: permission matrix v7.0 (DEC-112 = N7-1 (a), APPROVED) against the discovery, section 9, and the
planned operations."""

from __future__ import annotations

import re
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest
import yaml

from platform_core.authz import policy
from platform_core.identity.models import Permission, Role, RoleAssignment, RolePermission
from platform_core.tests.migration_helpers import drop_all_added_kind_counters
from platform_core.tests.test_phase04_migrations import APP, _applied, _catalogue, _leaf, _migrate, _snapshot
from platform_core.tests.test_phase04_migrations import phase04_tx as phase04_tx  # pytest fixture

from ..devtools import phase07_factories as f7

DOCS = Path(__file__).resolve().parents[3] / "docs"
V70 = f7.migration("phase07_matrix_v70")
V61 = import_module("platform_core.migrations.0060_dec015_matrix_v61")
V62 = import_module("platform_core.migrations.0061_dec017_matrix_v62")
V63 = import_module("platform_core.migrations.0062_dec011_matrix_v63")
V64 = import_module("platform_core.migrations.0064_dec011_style_time_groups")
SHORT = {
    "OPT": ("operator_terminal",),
    "LSUP": ("line_supervisor",),
    "PM": ("production_manager",),
    "PLM": ("planning_manager",),
    "PO": ("planning_officer",),
    "MNT": ("maintenance_officer",),
    "WH": ("warehouse_officer", "warehouse_manager"),
    "QA": ("qa_inspector",),
    "MV": ("management_viewer",),
    "IT": ("it_ops",),
    "DSP": ("hall_display",),
}
# APPROVED (a) by the employer (control/decisions/PHASE_07_WORKAHEAD_DECISIONS.md, 2026-12-22 and 2026-12-23)
DECIDED = {f"DEC-{n}" for n in range(112, 125) if n != 123}


def _section_9() -> dict[str, tuple[str, str, set[str]]]:
    """permission -> (flags, holders, operations)"""
    text = (DOCS / "discovery/PHASE_07_DISCOVERY.md").read_text(encoding="utf-8")
    part = text.split("\n## 9.")[1].split("\n## 10.")[0]
    rows = re.findall(r"^\| `([a-z_.]+)`([^|]*)\|([^|]*)\|([^|]*)\|$", part, re.M)
    return {a: (flags, who, set(re.findall(r"`(\w+)`", ops))) for a, flags, who, ops in rows}


def _operations() -> list[dict[str, Any]]:
    doc = yaml.safe_load((DOCS / "api/planned/phase-07.yaml").read_text(encoding="utf-8"))
    return [
        op
        for item in doc["paths"].values()
        for op in item.values()
        if isinstance(op, dict) and op.get("x-aleekhan-permission")
    ]


def _decision(item: str) -> str:
    """N7-k of the discovery is DEC-(111 + k)."""
    n7 = re.fullmatch(r"N7-(\d+)", item)
    return f"DEC-{111 + int(n7[1])}" if n7 else item


def test_the_cells_are_section_9() -> None:
    rows = _section_9()
    assert len(rows) == len(V70.PERMISSIONS) == 44 and set(rows) == set(V70.MATRIX)
    for action, (flags, who, _ops) in rows.items():
        cells = {c for s in re.findall(r"\b[A-Z]{2,4}\b", re.sub(r"\(.*?\)", "", who)) for c in SHORT[s]}
        assert set(V70.MATRIX[action]) == cells, action
        _desc, mfa, ba, sod = V70.PERMISSIONS[action]
        assert (mfa, ba, sod) == ("MFA" in flags, "BA" in flags, "BA" in flags), action
        assert ("S3" in flags) == (V70.SENSITIVITY.get(action) == "S3"), action
        own = "OPT own" in who
        assert ((action, "operator_terminal") in V70.OWN_CELLS) == own, action
    assert {c for _a, c in V70.OWN_CELLS} == {"operator_terminal"}


def test_permissions_and_mfa_are_those_of_the_planned_operations() -> None:
    planned: dict[str, set[str]] = {}
    for op in _operations():
        action = op["x-aleekhan-permission"]
        planned.setdefault(action, set()).add(op["operationId"])
        assert bool(op.get("x-aleekhan-mfa-step-up")) == V70.PERMISSIONS[action][1], op["operationId"]
    assert planned == {a: ops for a, (_f, _w, ops) in _section_9().items()}


def test_withheld_are_the_permissions_with_only_undecided_operations() -> None:
    waits: dict[str, list[set[str]]] = {}
    for op in _operations():
        open_items = op.get("x-aleekhan-blocked-by", []) + op.get("x-aleekhan-pending-proposal", [])
        items = {_decision(i) for i in open_items} - DECIDED
        waits.setdefault(op["x-aleekhan-permission"], []).append(items)
    expected = {a: set().union(*per_op) for a, per_op in waits.items() if all(per_op)}
    assert {a: set(d) for a, d in V70.WITHHELD.items()} == expected


def test_duties_stay_apart() -> None:
    def held(role: str) -> set[str]:
        return {a for a, codes in V70.MATRIX.items() if role in codes}

    approvals = {a for a, v in V70.PERMISSIONS.items() if v[2]}
    for role in ("operator_terminal", "line_supervisor", "it_ops", "qa_inspector", "planning_officer"):
        assert not held(role) & approvals, role
    assert "owner_admin" not in set().union(*V70.MATRIX.values())
    assert all(a.endswith(".read") for a in held("management_viewer") | held("qa_inspector"))
    assert not {a for a in policy.OWNER_BA_ACTIONS if a.startswith("production.")}


@pytest.mark.django_db
def test_the_database_has_these_rights_and_no_other() -> None:
    seeded = {
        p.action: (p.description_fa, p.mfa_step_up, p.business_approval, p.maker_checker)
        for p in Permission.objects.filter(decision_id="DEC-112", matrix_version="7.0")
    }
    assert seeded == V70.PERMISSIONS
    assert Permission.objects.get(action="production.performance.read").sensitivity == "S3"
    grants = set(
        RolePermission.objects.filter(permission__decision_id="DEC-112").values_list(
            "permission_id", "role__code", "grant_mode", "max_sensitivity"
        )
    )
    assert grants == {(a, r, V70.grant_mode(a, r), "") for a, codes in V70.GRANTS.items() for r in codes}
    assert not {a for a, *_ in grants} & set(V70.WITHHELD)
    assert (len({a for a, *_ in grants}), len(V70.WITHHELD)) == (40, 4)
    assert {(r, mode) for a, r, mode, _ in grants if a == "production.ledger.reverse"} == {  # DEC-117 (a)
        ("operator_terminal", "OWN"),
        ("line_supervisor", "SCOPE"),
        ("production_manager", "SCOPE"),
    }
    assert {r for a, r, *_ in grants if a == "production.reason_code.approve"} == {"production_manager"}
    for action in ("maintenance.order.manage", "maintenance.instrument.manage"):  # DEC-124 (a)
        assert {(r, mode) for a, r, mode, _ in grants if a == action} == {("maintenance_officer", "SCOPE")}
    assert {(r, mode) for a, r, mode, _ in grants if a == "production.performance.read"} == {  # DEC-120 (c)
        ("operator_terminal", "OWN"),
        ("line_supervisor", "SCOPE"),
        ("production_manager", "SCOPE"),
        ("management_viewer", "SCOPE"),
    }
    assert "operator_terminal" not in {r for a, r, *_ in grants if a == "production.downtime.record"}
    handover = {(a, r) for a, r, *_ in grants if a.startswith("production.shift.")}  # DEC-118 (a)
    assert {r for a, r in handover if a == "production.shift.manage"} == {
        "line_supervisor",
        "production_manager",
    }
    assert ("production.shift.read", "production_manager") in handover  # he sees the marker
    changed = Role.objects.filter(matrix_version="7.0")
    assert {r.code for r in changed} == set(V70.PREVIOUS_VERSIONS) | {"hall_display"}
    screen = Role.objects.get(code="hall_display")  # DEC-121: a device, one right of all phases
    assert (screen.kind, screen.status, screen.decision_id) == ("TECHNICAL", "ACTIVE", "DEC-121")
    held = RolePermission.objects.filter(role=screen).values_list("permission_id", "grant_mode")
    assert list(held) == [("production.public_board.read", "SCOPE")]
    assert Role.objects.get(code="owner_admin").matrix_version == "6.1"  # 0060 (DEC-015 (a)) stays
    assert not RoleAssignment.objects.filter(role__in=changed).exists()  # DEC-003


def _grants() -> set[tuple[str, str, str, str]]:
    """Every grant of every other phase."""
    rows = RolePermission.objects.exclude(permission__decision_id="DEC-112")
    return set(rows.values_list("role__code", "permission_id", "grant_mode", "max_sensitivity"))


@pytest.mark.django_db
def test_nothing_of_v61_to_v64_is_lost() -> None:
    """0060 (DEC-015 (a)), 0061 (DEC-017 (b), DEC-098 (a)), 0062 (DEC-011) and 0064 (DEC-011 item 6): what
    they granted stays, what 0061 still withholds and what 0062 took away stays so."""
    held = {(a, r) for r, a, *_ in _grants()}
    granted = V61.GRANTS | V62.GRANTS | V62.NEW_GRANTS | V63.GRANTS | V64.GRANTS
    assert {(a, r) for a, codes in granted.items() for r in codes} <= held
    assert not {a for a, _r in held} & set(V62.STILL_WITHHELD)
    assert not {(a, r) for a, codes in V63.REVOKES.items() for r in codes} & held
    rows = {(a, r) for a, r in held if a in V64.NEW_PERMISSIONS}
    assert rows == {(a, r) for a, codes in V64.GRANTS.items() for r in codes}  # to nobody else either
    # the two managers came from 6.3 (0062) to 6.4 (0064) and v7.0 takes them from there
    assert {c: V64.PREVIOUS_VERSIONS[c] for c in V63.ROLES} == dict.fromkeys(V63.ROLES, V63.MATRIX_VERSION)
    assert {c: v for c, v in V70.PREVIOUS_VERSIONS.items() if c in V64.ROLES} == dict.fromkeys(
        V63.ROLES, V64.MATRIX_VERSION
    )
    engineering = set(V64.ROLES) - set(V63.ROLES)  # no right of PHASE_07: they stay on 6.4
    assert engineering == {"engineering_officer", "engineering_approver"}
    assert set(Role.objects.filter(matrix_version="6.4").values_list("code", flat=True)) == engineering
    assert {c: v for c, v in V70.PREVIOUS_VERSIONS.items() if c in V61.ROLES} == dict.fromkeys(
        V62.ROLES, V62.MATRIX_VERSION
    )
    for role in ("warehouse_officer", "warehouse_manager"):  # they book receipts for PHASE_09
        assert ("production.batch.read", role) in {(a, c) for a, cs in V70.GRANTS.items() for c in cs}


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase04_tx")
def test_reverse_puts_every_role_back() -> None:
    drop_all_added_kind_counters()
    leaf, schema, catalogue, others = _leaf(), _snapshot(), _catalogue(), _grants()
    try:
        _migrate((APP, f7.migration_name("phase07_rollback_guard")))
        assert f7.migration_name("phase07_matrix_v70") not in _applied()
        assert not Permission.objects.filter(action__in=list(V70.PERMISSIONS)).exists()
        versions = Role.objects.filter(code__in=list(V70.PREVIOUS_VERSIONS))
        assert dict(versions.values_list("code", "matrix_version")) == V70.PREVIOUS_VERSIONS
        assert not Role.objects.filter(code="hall_display").exists()
        assert Permission.objects.get(action="warehouse.gap.cancel").matrix_version == "6.2"  # DEC-098 (a)
        kept = Permission.objects.filter(matrix_version="6.4", decision_id="DEC-011")
        assert set(kept.values_list("action", flat=True)) == set(V64.NEW_PERMISSIONS)
        assert _grants() == others  # v7.0 only adds: v6.4 before it is v6.4 after it
        now = dict(Role.objects.values_list("code", "matrix_version"))
        assert {c for c, v in now.items() if v == "6.4"} == set(V64.ROLES)
        assert not {c for c, v in now.items() if v == "6.3"}  # 0064 moved both roles of 6.3 on
        assert {c for c, v in now.items() if v == "6.2"} == set(V62.ROLES)
        assert {c for c, v in now.items() if v == "6.1"} == set(V61.ROLES) - set(V62.ROLES)
    finally:
        _migrate(leaf)
    assert _grants() == others
    assert (_snapshot(), _catalogue()) == (schema, catalogue)
