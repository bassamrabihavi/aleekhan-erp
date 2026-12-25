"""PHASE_04 / 04.3 permission grid at the engine (no PHASE_04 HTTP operation exists before 04.4): every
seeded role (PHASE_01 + 02 + 03 + the two PHASE_04 business roles ``time_study_observer`` /
``production_manager`` of 0042) x every one of the 25 PHASE_04 permissions of matrix v4.0 (DEC-074 (a),
APPROVED 2026-12-17). The expected grid is the frozen seed constant ``0042.GRANTS`` - no hand-written list. A
holder of only that role (fresh MFA) is allowed exactly where the seed grants the role (with matrix v6.3 of
0062, DEC-011 item 5: the publication moved from ``production_manager`` to ``planning_manager``, who also
reads time studies / standards - ``0062.REVOKES`` / ``0062.GRANTS``); everywhere else the
engine answers 403 ``ACCESS_DENIED``. Without a fresh MFA every MFA-flagged grant answers 401
``MFA_REQUIRED``. Synthetic users only (DEC-060)."""

from __future__ import annotations

from importlib import import_module

import pytest

from platform_core.devtools.phase02_engine import holder
from platform_core.engine.errors import AleekhanError
from platform_core.engineering.common import authorize

pytestmark = pytest.mark.django_db

_SEED = import_module("platform_core.migrations.0010_seed_phase01_catalogue")
_V20 = import_module("platform_core.migrations.0022_dec057_matrix_v20")
_V30 = import_module("platform_core.migrations.0033_dec062_matrix_v30")
_V40 = import_module("platform_core.migrations.0042_dec074_matrix_v40")
_V63 = import_module("platform_core.migrations.0062_dec011_matrix_v63")

ROLES: tuple[str, ...] = tuple(sorted({*_SEED.ROLES, *_V20.ROLES, *_V30.ROLES, *_V40.ROLES, *_V63.ROLES}))
ACTIONS: tuple[str, ...] = tuple(sorted(_V40.PERMISSIONS))
MFA_ACTIONS = frozenset(a for a, (_d, mfa, _ba, _sod) in _V40.PERMISSIONS.items() if mfa)


def granted(role: str) -> frozenset[str]:
    v40 = {a for a, codes in _V40.GRANTS.items() if role in codes}
    revoked = {a for a, codes in _V63.REVOKES.items() if role in codes}
    added = {a for a, codes in _V63.GRANTS.items() if role in codes}
    return frozenset((v40 - revoked) | added)


def test_grid_scope() -> None:
    # 20 of PHASE_01..03 + time_study_observer + production_manager + planning_manager (v6.3 publisher)
    assert len(ROLES) == 23, ROLES
    assert {"time_study_observer", "production_manager", "planning_manager"} <= set(ROLES)
    assert len(ACTIONS) == 25
    # matrix v6.3 (DEC-011 item 5): planning_manager is the only publisher of a standard
    assert {r for r in ROLES if "engineering.time_standard.publish" in granted(r)} == {"planning_manager"}
    assert granted("time_study_observer") >= {"engineering.time_observation.record"}
    assert "engineering.time_standard.publish" not in granted("owner_admin")
    assert "engineering.time_observation.review" not in granted("time_study_observer")  # TC04 SoD by role


@pytest.mark.parametrize("role", ROLES)
def test_every_role_is_allowed_exactly_the_phase04_actions_the_seed_grants(role: str) -> None:
    who = holder(role)
    held = granted(role)
    allowed = denied = 0
    for action in ACTIONS:
        if action in held:
            authorize(who.caller, action)
            allowed += 1
            continue
        with pytest.raises(AleekhanError) as exc:
            authorize(who.caller, action)
        assert str(exc.value.code) == "ACCESS_DENIED", (role, action, exc.value.code)
        denied += 1
    assert allowed + denied == len(ACTIONS)
    assert allowed == len(held), role


@pytest.mark.parametrize("role", sorted(r for r in ROLES if granted(r) & MFA_ACTIONS))
def test_mfa_flagged_phase04_grants_need_a_fresh_step_up(role: str) -> None:
    stale = holder(role, mfa=False)
    checked = 0
    for action in sorted(granted(role) & MFA_ACTIONS):
        with pytest.raises(AleekhanError) as exc:
            authorize(stale.caller, action)
        assert str(exc.value.code) == "MFA_REQUIRED", (role, action, exc.value.code)
        checked += 1
    assert checked > 0
