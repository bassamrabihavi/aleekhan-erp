"""DEC-017 (b) APPROVED (PHASE_06 / 06.8): the exact physical factors ft -> m (0.3048) and ft2 -> m2
(0.09290304) are pre-filled as PROPOSALS that a second person approves; nothing else is pre-filled.

Pins ``material/exact_factors.py`` and ``manage.py propose_exact_unit_factors``: the proposals exist after a
run, are never approved by it, a second person approves them through the PHASE_04 engine, the proposer cannot,
a rerun proposes nothing new, a conflicting factor is never overridden, and only exact defined factors exist.
Synthetic units and users only.
"""

from __future__ import annotations

import io
import json
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from platform_core.devtools import phase04_factories as f
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.engine.errors import AleekhanError
from platform_core.material import exact_factors as ef
from platform_core.material import units
from platform_core.material.models import MaterialUomConversion
from platform_core.models import AuditEvent, OutboxEvent

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def world() -> dict[str, Any]:
    return {
        "ft": f.uom("LENGTH"),
        "m": f.uom("LENGTH"),
        "ft2": f.uom("AREA"),
        "m2": f.uom("AREA"),
        "pds": holder("product_data_steward"),  # proposes (material.uom_conversion.propose)
        "enga": holder("engineering_approver"),  # approves (material.uom_conversion.approve)
    }


def _map(w: dict[str, Any]) -> dict[str, str]:
    return {k: w[k].code for k in ("ft", "m", "ft2", "m2")}


def _run(w: dict[str, Any], *extra: str, proposer: Who | None = None) -> dict[str, Any]:
    who = proposer or w["pds"]
    out = io.StringIO()
    call_command(
        "propose_exact_unit_factors",
        "--proposer",
        who.user.username,
        *[f"--unit={k}={c}" for k, c in _map(w).items()],
        *extra,
        stdout=out,
    )
    report: dict[str, Any] = json.loads(out.getvalue())
    return report


def _rows(w: dict[str, Any]) -> dict[tuple[str, str], MaterialUomConversion]:
    return {
        (c.from_uom_id, c.to_uom_id): c
        for c in MaterialUomConversion.objects.filter(
            from_uom_id__in=[w["ft"].code, w["ft2"].code], material__isnull=True
        )
    }


def test_only_the_exact_defined_factors_exist() -> None:
    assert [(x.from_key, x.to_key, x.group, x.factor) for x in ef.EXACT_FACTORS] == [
        ("ft", "m", "LENGTH", D("0.3048")),
        ("ft2", "m2", "AREA", D("0.09290304")),
    ]
    assert ef.EXACT_FACTORS[0].factor ** 2 == ef.EXACT_FACTORS[1].factor
    assert ef.PHYSICAL_KEYS == {"ft", "m", "ft2", "m2"}  # no leather / roll / weight factor


def test_run_creates_proposals_that_are_not_approved(world: dict[str, Any]) -> None:
    report = _run(world)
    assert report["counts"] == {"proposed": 2} and report["dry_run"] is False
    rows = _rows(world)
    assert set(rows) == {(world["ft"].code, world["m"].code), (world["ft2"].code, world["m2"].code)}
    ft_m = rows[(world["ft"].code, world["m"].code)]
    ft2_m2 = rows[(world["ft2"].code, world["m2"].code)]
    assert (ft_m.factor, ft2_m2.factor) == (D("0.3048"), D("0.09290304"))
    for c in rows.values():
        assert c.status == "PROPOSED" and c.decided_by_id is None and c.decided_at is None
        assert c.created_by_id == world["pds"].user.pk and c.material_id is None
        assert c.basis_note.startswith("DEC-017 (b)")
    # not approved: nothing converts yet, no inverse row was made
    with pytest.raises(AleekhanError):
        units.convert_quantity(D(10), world["ft"].code, world["m"].code)
    assert not MaterialUomConversion.objects.filter(from_uom_id=world["m"].code).exists()
    assert not MaterialUomConversion.objects.filter(status="APPROVED").exists()
    assert AuditEvent.objects.filter(action="material.uom_conversion.propose").count() >= 2
    assert OutboxEvent.objects.filter(event_type="material.uom_conversion.proposed").count() >= 2


def test_rerun_and_dry_run_are_idempotent(world: dict[str, Any]) -> None:
    assert _run(world, "--dry-run")["counts"] == {"would_propose": 2}
    assert not _rows(world)  # dry run wrote nothing
    _run(world)
    before = MaterialUomConversion.objects.count()
    assert _run(world)["counts"] == {"already_proposed": 2}
    assert MaterialUomConversion.objects.count() == before


def test_a_second_person_approves_and_the_proposer_cannot(world: dict[str, Any]) -> None:
    both = holder("product_data_steward", "engineering_approver")  # may propose and approve
    _run(world, proposer=both)
    c = _rows(world)[(world["ft"].code, world["m"].code)]
    assert c.created_by_id == both.user.pk
    with pytest.raises(AleekhanError) as exc:  # the proposer never decides his own proposal
        units.decide_conversion(both.caller, c.pk, approve=True, expected_version=c.row_version)
    assert "DECIDER_IS_PROPOSER" in [e.code for e in exc.value.errors]
    with pytest.raises(AleekhanError) as exc:  # a steward without the approval permission
        units.decide_conversion(world["pds"].caller, c.pk, approve=True, expected_version=c.row_version)
    assert str(exc.value.code) == "ACCESS_DENIED"
    c.refresh_from_db()
    assert c.status == "PROPOSED"
    c = units.decide_conversion(world["enga"].caller, c.pk, approve=True, expected_version=c.row_version)
    assert c.status == "APPROVED" and c.decided_by_id == world["enga"].user.pk
    assert units.convert_quantity(D(10), world["ft"].code, world["m"].code) == D("3.048")
    assert _run(world)["counts"] == {"already_approved": 1, "already_proposed": 1}


def test_a_rejection_or_a_different_factor_is_never_overridden(world: dict[str, Any]) -> None:
    other = units.propose_conversion(
        world["pds"].caller, from_uom=world["ft"].code, to_uom=world["m"].code, factor="0.3", basis_note="syn"
    )
    first = _run(world)
    assert first["counts"] == {"conflict": 1, "proposed": 1}
    c = _rows(world)[(world["ft2"].code, world["m2"].code)]
    units.decide_conversion(
        world["enga"].caller, c.pk, approve=False, expected_version=c.row_version, reason="رد ساختگی"
    )
    report = _run(world)
    assert report["counts"] == {"conflict": 1, "previously_retired": 1}
    assert {x["conversion_id"] for x in report["factors"]} == {str(other.pk), str(c.pk)}
    assert MaterialUomConversion.objects.filter(from_uom_id=world["ft"].code).count() == 1  # only the 0.3 row
    assert MaterialUomConversion.objects.filter(from_uom_id=world["ft2"].code).count() == 1  # not re-proposed


def test_refusals_unmapped_wrong_group_and_no_permission(world: dict[str, Any]) -> None:
    out = io.StringIO()
    call_command(
        "propose_exact_unit_factors",
        "--proposer",
        world["pds"].user.username,
        f"--unit=ft={world['ft'].code}",
        f"--unit=m={world['m'].code}",
        stdout=out,
    )
    assert json.loads(out.getvalue())["counts"] == {"proposed": 1, "not_mapped": 1}
    with pytest.raises(CommandError, match="UOM_GROUP_MISMATCH"):
        call_command(
            "propose_exact_unit_factors",
            "--proposer",
            world["pds"].user.username,
            f"--unit=ft2={world['ft'].code}",
            f"--unit=m2={world['m2'].code}",
            stdout=io.StringIO(),
        )
    with pytest.raises(CommandError, match="ACCESS_DENIED"):
        _run(world, proposer=holder("management_viewer"))  # no material.uom_conversion.propose
    with pytest.raises(CommandError, match="ACTIVE"):
        call_command("propose_exact_unit_factors", "--proposer", "no_such_user_x", stdout=io.StringIO())
    with pytest.raises(CommandError, match="name=CODE"):
        call_command(
            "propose_exact_unit_factors",
            "--proposer",
            world["pds"].user.username,
            "--unit=ft",
            stdout=io.StringIO(),
        )
    with pytest.raises(CommandError, match="INVALID"):
        call_command(
            "propose_exact_unit_factors",
            "--proposer",
            world["pds"].user.username,
            f"--unit=leather_ft2={world['ft2'].code}",
            stdout=io.StringIO(),
        )
