"""Pre-filled exact physical unit factors as PROPOSALS (PHASE_06 / 06.8; DEC-017 (b) APPROVED by the employer,
card 2026-12-24 04:35 UTC, ``control/decisions/DECISION_LOG.md``).

DEC-017 (b): "units come from Rahkaran; the exact physical conversion factors (ft <-> m 0.3048, ft2 <-> m2
0.09290304) are pre-filled as proposals that a second person approves; per-material conversions are entered by
hand". This module is the pre-fill only:

* ``EXACT_FACTORS`` holds the two factors that are exact by definition (international foot, 1959:
  1 ft = 0.3048 m, so 1 ft2 = 0.3048^2 m2 = 0.09290304 m2). Nothing else is pre-filled: no leather, roll,
  weight
  or other per-material factor (those stay hand-entered, PHASE_04 workflow).
* Direction: only ``ft -> m`` and ``ft2 -> m2``. The inverses (1 / 0.3048 = 3.28083989501312...) are not
  finite
  decimals, and the unit engine never derives an inverse (``material/units.py``: each direction is its own
  row,
  ``1 / factor`` is not exact). An inverse row, if wanted, is entered by hand like any other factor.
* Units are not seeded (they come from the Rahkaran item list, codes declared by the operator in the import
  layout), so the operator maps the physical names ``ft`` / ``m`` / ``ft2`` / ``m2`` to the unit codes that
  exist.
  The group of each unit must be LENGTH (ft, m) or AREA (ft2, m2), else ``UOM_GROUP_MISMATCH``.
* Each factor goes through the existing PHASE_04 engine call ``units.propose_conversion`` (permission
  ``material.uom_conversion.propose``, audit + outbox ``material.uom_conversion.proposed``): a generic
  (material NULL) PROPOSED row whose proposer (``created_by``) is the named operator. It is **never approved
  here**: approval is ``decide_conversion`` by a second person holding ``material.uom_conversion.approve``
  (fresh MFA, ``DECIDER_IS_PROPOSER`` for the proposer; DB CHECK
  ``ck_material_uom_conversion_decided_by_other``).
* Idempotent: a pair that already has a generic row with the same factor (PROPOSED, APPROVED or RETIRED - a
  rejection by the second person is never re-proposed automatically) is skipped; a pair with an open or
  approved
  generic row of a *different* factor is reported as ``conflict`` and never overridden.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from platform_core.authz.policy import Caller
from platform_core.engineering.common import authorize
from platform_core.engineering.phase04_refusals import R4, refuse

from . import units
from .models import ConversionStatus, MaterialUomConversion, UnitGroup


@dataclass(frozen=True)
class ExactFactor:
    """``1 from_key = factor x to_key`` (physical names; the operator maps them to unit codes)."""

    from_key: str
    to_key: str
    group: str
    factor: Decimal
    basis: str


EXACT_FACTORS: Final[tuple[ExactFactor, ...]] = (
    ExactFactor(
        "ft",
        "m",
        UnitGroup.LENGTH,
        Decimal("0.3048"),
        "exact by definition (international foot, 1959): 1 ft = 0.3048 m",
    ),
    ExactFactor(
        "ft2",
        "m2",
        UnitGroup.AREA,
        Decimal("0.09290304"),
        "exact by definition: 1 ft2 = 0.3048^2 m2 = 0.09290304 m2",
    ),
)
PHYSICAL_KEYS: Final = frozenset(k for f in EXACT_FACTORS for k in (f.from_key, f.to_key))
BASIS_PREFIX: Final = "DEC-017 (b) pre-filled exact factor, awaiting a second person's approval; "

assert EXACT_FACTORS[1].factor == EXACT_FACTORS[0].factor ** 2  # ft2 is the square of ft, exactly


@dataclass(frozen=True)
class Outcome:
    from_key: str
    to_key: str
    # proposed | would_propose (dry run) | already_proposed | already_approved | previously_retired |
    # conflict |
    # not_mapped
    result: str
    conversion_id: uuid.UUID | None = None


def plan(unit_map: dict[str, str]) -> None:
    """Validate the operator's mapping (known physical names, distinct codes, the right unit group)."""
    unknown = set(unit_map) - PHYSICAL_KEYS
    if unknown:
        refuse(R4.INVALID, field="unit", detail="only the physical names ft, m, ft2, m2 are mapped")
    if len(set(unit_map.values())) != len(unit_map):
        refuse(R4.INVALID, field="unit", detail="two physical names map to the same unit code")
    for f in EXACT_FACTORS:
        for key in (f.from_key, f.to_key):
            code = unit_map.get(key)
            if code is not None and units.unit_of(code, field=key).group != f.group:
                refuse(R4.UOM_GROUP_MISMATCH, field=key, detail=f"{key} must be a {f.group} unit")


def _existing(from_code: str, to_code: str, factor: Decimal) -> Outcome | None:
    rows = list(
        MaterialUomConversion.objects.filter(
            from_uom_id=from_code, to_uom_id=to_code, material__isnull=True
        ).values_list("id", "status", "factor")
    )
    for status, result in (
        (ConversionStatus.PROPOSED, "already_proposed"),
        (ConversionStatus.APPROVED, "already_approved"),
        (ConversionStatus.RETIRED, "previously_retired"),
    ):
        same = [pk for pk, st, fac in rows if st == status and fac == factor]
        if same:
            return Outcome("", "", result, same[0])
    other = [pk for pk, st, fac in rows if st != ConversionStatus.RETIRED and fac != factor]
    if other:
        return Outcome("", "", "conflict", other[0])
    return None


def propose_exact_factors(
    caller: Caller, unit_map: dict[str, str], *, dry_run: bool = False
) -> list[Outcome]:
    """Propose the exact factors whose two units are mapped; never approves anything."""
    authorize(caller, units.PROPOSE)  # before anything is read
    plan(unit_map)
    out: list[Outcome] = []
    for f in EXACT_FACTORS:
        frm, to = unit_map.get(f.from_key), unit_map.get(f.to_key)
        if frm is None or to is None:
            out.append(Outcome(f.from_key, f.to_key, "not_mapped"))
            continue
        seen = _existing(frm, to, f.factor)
        if seen is not None:
            out.append(Outcome(f.from_key, f.to_key, seen.result, seen.conversion_id))
            continue
        if dry_run:
            out.append(Outcome(f.from_key, f.to_key, "would_propose"))
            continue
        c = units.propose_conversion(
            caller,
            from_uom=frm,
            to_uom=to,
            factor=str(f.factor),
            basis_note=BASIS_PREFIX + f.basis,
        )
        assert c.status == ConversionStatus.PROPOSED  # never approved here
        out.append(Outcome(f.from_key, f.to_key, "proposed", c.pk))
    return out
