"""Units and conversions of consumption quantities (PHASE_04 / 04.3; INV-04-08, INV-04-09, Gate item d,
C-108).

Rules (DEC-076 (a) APPROVED: the steward approves unit conversions; DEC-058 APPROVED: shoe = pair):

* The same unit never needs a factor. Two **different** units are converted only with an APPROVED factor row
  (``material_uom_conversion``): inside one unit group a generic factor or a material-specific one; across
  unit groups (kg <-> foot2 of one leather) only a material-specific one (CHECK + engine). Never automatic,
  never by name similarity, never through a chain of factors, never the inverse of a row (``1 / factor`` is
  not exact): each direction is its own approved row. Without a row: ``UOM_CONVERSION_NOT_APPROVED``.
* Shoe pair (TC17): PIECE and PAIR are both counted units, but two pieces are never two pairs - piece <-> pair
  is a conversion like any other and needs its approved row; the output unit of a BOM / OPC / standard is the
  order unit of the product type (DB trigger 0040), and a quantity in one order unit is never read as the
  other (:func:`require_same_output_unit`, ``OUTPUT_UNIT_MISMATCH``).
* Proposal -> decision -> retirement: ``material.uom_conversion.propose`` proposes (proposer =
  ``created_by``); ``material.uom_conversion.approve`` (fresh MFA, BA) approves or rejects (decider !=
  proposer, ``DECIDER_IS_PROPOSER``) and retires. A new factor is a new row; an approved row is never edited
  (0040).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import unit_of_work
from platform_core.engineering.common import authorize, check_version, lock, via_role
from platform_core.engineering.phase04_common import (
    decimal_text,
    edge4,
    not_same,
    reason4,
    record4,
    text,
)
from platform_core.engineering.phase04_machines import CONVERSION
from platform_core.engineering.phase04_refusals import R4, refuse

from .models import (
    ConversionStatus,
    MaterialItem,
    MaterialStatus,
    MaterialUom,
    MaterialUomConversion,
)

PROPOSE: Final = "material.uom_conversion.propose"
APPROVE: Final = "material.uom_conversion.approve"
RESOURCE: Final = "material.uom_conversion"
FACTOR_SCALE: Final = 12


@dataclass(frozen=True)
class Unit:
    code: str
    group: str


@dataclass(frozen=True)
class Factor:
    """``1 from_code = factor x to_code`` (an APPROVED row)."""

    from_code: str
    to_code: str
    factor: Decimal
    material_id: uuid.UUID | None = None


def find_factor(
    frm: Unit, to: Unit, factors: Iterable[Factor], *, material_id: uuid.UUID | None = None
) -> Factor | None:
    """The approved factor for ``frm -> to``: the material's own row first, then (same group only) the generic
    row. ``None`` if there is none (no inverse, no chain)."""
    rows = [f for f in factors if f.from_code == frm.code and f.to_code == to.code]
    if material_id is not None:
        own = [f for f in rows if f.material_id == material_id]
        if own:
            return own[0]
    if frm.group == to.group:
        generic = [f for f in rows if f.material_id is None]
        if generic:
            return generic[0]
    return None


def convert(
    qty: Decimal,
    frm: Unit,
    to: Unit,
    factors: Iterable[Factor],
    *,
    material_id: uuid.UUID | None = None,
) -> Decimal:
    """``qty`` in ``frm`` expressed in ``to`` (exact Decimal product). Refused without an approved factor."""
    if frm.code == to.code:
        return qty
    f = find_factor(frm, to, factors, material_id=material_id)
    if f is None:
        detail = (
            "no approved factor between these units"
            if frm.group == to.group
            else "units of different groups need an approved material-specific factor"
        )
        refuse(R4.UOM_CONVERSION_NOT_APPROVED, field="unit", detail=detail)
    return qty * f.factor


def require_same_output_unit(expected: str, given: str, *, field: str = "unit") -> None:
    """DEC-058 / TC17: an order / output quantity in PIECE is never a quantity in PAIR (and vice versa)."""
    if expected != given:
        refuse(R4.OUTPUT_UNIT_MISMATCH, field=field, detail="pieces are never pairs (DEC-058)")


# ------------------------------------------------------------------------------------------- DB side
def approved_factors(material_id: uuid.UUID | None = None) -> list[Factor]:
    qs = MaterialUomConversion.objects.filter(status=ConversionStatus.APPROVED)
    qs = qs.filter(material__isnull=True) | qs.filter(material_id=material_id) if material_id else qs
    return [
        Factor(c.from_uom_id, c.to_uom_id, c.factor, c.material_id)
        for c in qs.order_by("from_uom_id", "to_uom_id", "id")
    ]


def unit_of(code: str, *, field: str = "unit") -> Unit:
    u = MaterialUom.objects.filter(code=code).values_list("code", "unit_group").first()
    if u is None:
        refuse(R4.INVALID, field=field, detail="unknown unit")
    return Unit(u[0], u[1])


def convert_quantity(
    qty: Decimal, from_code: str, to_code: str, *, material_id: uuid.UUID | None = None
) -> Decimal:
    """Database form of :func:`convert` (approved rows only)."""
    return convert(
        qty,
        unit_of(from_code, field="from_unit"),
        unit_of(to_code, field="to_unit"),
        approved_factors(material_id),
        material_id=material_id,
    )


def _write(uow: Any, verb: str, event: str, c: MaterialUomConversion, **kw: Any) -> None:
    record4(
        uow,
        resource=RESOURCE,
        verb=verb,
        event=event,
        obj=c,
        payload={
            "id": str(c.pk),
            "status": c.status,
            "material_id": str(c.material_id) if c.material_id else None,
        },
        after={"status": c.status},
        **kw,
    )


def propose_conversion(
    caller: Caller,
    *,
    from_uom: str,
    to_uom: str,
    factor: Any,
    basis_note: str,
    material_id: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> MaterialUomConversion:
    """Propose ``1 from_uom = factor x to_uom``. The same open proposal again returns it (idempotent)."""
    authorize(caller, PROPOSE)
    value = decimal_text(factor, field="factor", scale=FACTOR_SCALE, positive=True, nullable=False)
    assert value is not None
    note = text(basis_note, field="basis_note", max_len=1000, required=True, min_len=3)
    frm, to = unit_of(from_uom, field="from_uom"), unit_of(to_uom, field="to_uom")
    if frm.code == to.code:
        refuse(R4.INVALID, field="to_uom", detail="a unit is never converted into itself")
    if frm.group != to.group and material_id is None:
        refuse(R4.UOM_GROUP_MISMATCH, field="material_id", detail="a cross-group factor is material-specific")
    if material_id is not None:
        m = MaterialItem.objects.filter(pk=material_id).values_list("status", flat=True).first()
        if m is None:
            raise NotFound()
        if m not in (MaterialStatus.IMPORTED_UNVERIFIED, MaterialStatus.ACTIVE):
            refuse(R4.MATERIAL_NOT_LIVE, field="material_id")
    existing = MaterialUomConversion.objects.filter(
        from_uom_id=frm.code,
        to_uom_id=to.code,
        material_id=material_id,
        factor=value,
        status=ConversionStatus.PROPOSED,
    ).first()
    if existing is not None:
        return existing
    with unit_of_work(caller.context(request_id)) as uow:
        c = MaterialUomConversion.objects.create(
            from_uom_id=frm.code,
            to_uom_id=to.code,
            factor=value,
            material_id=material_id,
            basis_note=note,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        c.refresh_from_db()
        _write(uow, "propose", "proposed", c)
    return c


def decide_conversion(
    caller: Caller,
    conversion_id: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> MaterialUomConversion:
    """APPROVED (one per (from, to, material), the DB keeps it unique) or rejected = RETIRED with a reason."""
    decision = authorize(caller, APPROVE)
    note = reason4(reason) if not approve else text(reason, field="reason", max_len=1000)
    target = ConversionStatus.APPROVED if approve else ConversionStatus.RETIRED
    with unit_of_work(caller.context(request_id)) as uow:
        c = lock(MaterialUomConversion, conversion_id)
        check_version(c, expected_version)
        not_same(caller, c.created_by_id, R4.DECIDER_IS_PROPOSER, field="conversion")
        if c.status != ConversionStatus.PROPOSED:
            refuse(R4.STATE_NOT_ALLOWED, field="status", detail="only a PROPOSED factor is decided")
        edge4(CONVERSION, c.status, target)
        if approve and (
            MaterialUomConversion.objects.filter(
                from_uom_id=c.from_uom_id,
                to_uom_id=c.to_uom_id,
                material_id=c.material_id,
                status=ConversionStatus.APPROVED,
            ).exists()
        ):
            refuse(R4.STATE_NOT_ALLOWED, field="conversion", detail="retire the approved factor first")
        values: dict[str, Any] = {
            "status": target,
            "decided_by_id": caller.user_id,
            "decided_at": Now(),
            "updated_by_id": caller.user_id,
        }
        if not approve:
            values["retired_at"] = Now()
        MaterialUomConversion.objects.filter(pk=c.pk).update(**values)
        c.refresh_from_db()
        _write(
            uow,
            "approve" if approve else "reject",
            "approved" if approve else "rejected",
            c,
            before={"status": ConversionStatus.PROPOSED},
            reason=note,
            scope=via_role(decision),
        )
    return c


def retire_conversion(
    caller: Caller,
    conversion_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> MaterialUomConversion:
    decision = authorize(caller, APPROVE)
    note = reason4(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        c = lock(MaterialUomConversion, conversion_id)
        check_version(c, expected_version)
        if c.status != ConversionStatus.APPROVED:
            refuse(R4.STATE_NOT_ALLOWED, field="status", detail="only an APPROVED factor is retired")
        edge4(CONVERSION, c.status, ConversionStatus.RETIRED)
        MaterialUomConversion.objects.filter(pk=c.pk).update(
            status=ConversionStatus.RETIRED, retired_at=Now(), updated_by_id=caller.user_id
        )
        c.refresh_from_db()
        _write(
            uow,
            "retire",
            "retired",
            c,
            before={"status": ConversionStatus.APPROVED},
            reason=note,
            scope=via_role(decision),
        )
    return c
