"""Rows of the costing tables in the shape of ``docs/api/phase10-planned.yaml``. A field the reader may not
see is absent, never null (``access``). Money and quantities are decimal text."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from decimal import Decimal
from types import MappingProxyType
from typing import Any

from platform_core.engine.redaction import REDACTED
from platform_core.engineering.bom_models import BomRevision
from platform_core.engineering.opc_models import OpcRevision, ResourceClass
from platform_core.product_identity.models import StyleRevision

from .access import FINANCE_VIEW, Access, run_hidden
from .models import (
    CostComponent,
    Estimate,
    EstimateLine,
    LineSourceKind,
    MaterialPriceRevision,
    Quote,
    QuoteRevision,
    RateCard,
    RateRevision,
)
from .policy import HiddenReason, ReviewBy, in_overhead_rate
from .pure import WAITING_UNIT, exact, unit_cost


def dec(value: Decimal | None) -> str | None:
    if value is None:
        return None
    with exact():
        return "0" if value == 0 else format(value.normalize(), "f")


def _id(value: Any) -> str | None:
    return None if value is None else str(value)


def _iso(value: Any) -> str | None:
    return None if value is None else value.isoformat()


def _head(row: Any) -> dict[str, Any]:
    return {"id": str(row.pk), "row_version": row.row_version}


def skill_group(c: ResourceClass) -> dict[str, Any]:
    return {"id": str(c.pk), "code": c.code, "name_fa": c.label_fa, "active": c.status == "ACTIVE"}


def rate_card(c: RateCard) -> dict[str, Any]:
    return {
        **_head(c),
        "code": c.code,
        "name_fa": c.name_fa,
        "kind": c.kind,
        "resource_class_id": _id(c.resource_class_id),
        "rate_unit": c.rate_unit,
        "overhead_driver": c.overhead_driver,
    }


def _period(r: RateRevision | MaterialPriceRevision) -> dict[str, Any]:
    return {
        **_head(r),
        "amount_rial": dec(r.amount_rial),
        "effective_from": _iso(r.effective_from),
        "effective_to": _iso(r.effective_to),
        "status": r.status,
        "reason": r.reason,
        "proposed_by": str(r.proposed_by_id),
        "decided_by": _id(r.decided_by_id),
        "decided_at": _iso(r.decided_at),
    }


def rate_revision(r: RateRevision, access: Access) -> dict[str, Any]:
    """``hidden_reason`` = why the amount needs ``hr.payroll.read`` (P10-D8), whoever reads; null = it does
    not. ``small_group`` = the group is below the threshold."""
    why = run_hidden(r.labour_rate_run)
    out = {
        **_period(r),
        "card_id": str(r.card_id),
        "revision_no": r.revision_no,
        "labour_rate_run_id": _id(r.labour_rate_run_id),
        "small_group": why == HiddenReason.SMALL_GROUP,
        "hidden_reason": why,
    }
    if why and not access.payroll:
        del out["amount_rial"]
        out["reason"] = REDACTED
    return out


def material_price(p: MaterialPriceRevision) -> dict[str, Any]:
    return {
        **_period(p),
        "material_id": str(p.material_id),
        "uom_id": str(p.uom_id),
        "basis": p.basis,
        "valid_until": _iso(p.valid_until),
        "supplier_id": _id(p.supplier_id),
    }


def _line(ln: EstimateLine, operations: Mapping[Any, Any]) -> dict[str, Any]:
    """Waiting time has no component of its own in the table: an estimate of an older rule has it as the
    OVERHEAD line with the unit that only waiting has (``pure``)."""
    waiting = ln.component == CostComponent.OVERHEAD and ln.input_unit == WAITING_UNIT
    timed = ln.source_kind == LineSourceKind.TIME_STANDARD
    return {
        "component": "WAITING" if waiting else ln.component,
        "source_kind": ln.source_kind,
        "source_id": _id(ln.source_id),
        "source_revision_no": ln.source_revision_no,
        "opc_operation_id": _id(ln.opc_operation_id or operations.get(ln.source_id)) if timed else None,
        "input_qty": dec(ln.input_qty),
        "input_unit": ln.input_unit,
        "price_revision_id": _id(ln.price_revision_id),
        "rate_revision_id": _id(ln.rate_revision_id),
        "amount_rial": dec(ln.amount_rial),
        "problem": ln.problem,
        "estimated_time": ln.estimated_time,
        "style_time_group_id": _id(ln.style_time_group_id),
    }


def shows_cost(access: Access, restricted: bool) -> bool:
    return access.margin and (access.payroll or not restricted)


def review_by(restricted: bool) -> ReviewBy:
    """P10-D16 (a): the owner reviews an estimate whose amounts the finance manager does not see, the finance
    manager every other one. The same test as for showing them (:func:`shows_cost`), not a second rule."""
    return ReviewBy.FINANCE if shows_cost(FINANCE_VIEW, restricted) else ReviewBy.OWNER


def estimate(
    e: Estimate,
    lines: Sequence[EstimateLine],
    access: Access,
    *,
    restricted: bool,
    operations: Mapping[Any, Any] = MappingProxyType({}),
) -> dict[str, Any]:
    """``operations`` = time standard -> operation, for shown lines of before 1014, which have none."""
    out = {
        **_head(e),
        "estimate_no": e.estimate_no,
        "style_revision_id": str(e.style_revision_id),
        "bom_revision_id": str(e.bom_revision_id),
        "opc_revision_id": str(e.opc_revision_id),
        "quantity": dec(e.quantity),
        "as_of": _iso(e.as_of),
        "status": e.status,
        "completeness": e.completeness,
        "input_hash": e.input_hash,
        "rule_version": e.rule_version,
        "in_overhead_rate": in_overhead_rate(e.rule_version),
        "problem_count": sum(1 for ln in lines if ln.problem),
        "estimated_time": e.estimated_time,
    }
    if shows_cost(access, restricted):
        total = e.total_amount_rial
        out["total_amount_rial"] = dec(total)
        out["unit_cost_rial"] = None if total is None else dec(unit_cost(total, e.quantity))
        if access.breakdown:
            out["lines"] = [_line(ln, operations) for ln in lines]
    return out


def _style_names(r: StyleRevision) -> dict[str, Any]:
    style, product = r.style, r.style.product
    return {
        "product_type_name_fa": product.product_type.label_fa,
        "category_name_fa": style.category.label_fa,
        "product_no": product.product_no,
        "product_name_fa": product.name_fa,
        "style_no": style.style_no,
        "style_name_fa": style.name_fa,
        "style_revision_no": r.revision_no,
    }


def basis_names(r: StyleRevision, bom: BomRevision, opc: OpcRevision) -> dict[str, Any]:
    """Names and numbers only, nothing of the contents of a BOM or an OPC (P10-D15)."""
    return {
        **_style_names(r),
        "bom_no": bom.bom_no,
        "bom_revision_no": bom.revision_no,
        "opc_no": opc.opc_no,
        "opc_revision_no": opc.revision_no,
    }


def estimate_basis(r: Any) -> dict[str, Any]:
    """``r`` = a style revision with the columns that ``read.list_estimate_bases`` adds."""
    return {
        "id": str(r.pk),
        "bom_revision_id": str(r.bom_pk),
        "opc_revision_id": str(r.opc_pk),
        "names": {
            **_style_names(r),
            "bom_no": r.bom_no,
            "bom_revision_no": r.bom_revision_no,
            "opc_no": r.opc_no,
            "opc_revision_no": r.opc_revision_no,
        },
    }


def quote_revision(r: QuoteRevision, access: Access, *, restricted: bool) -> dict[str, Any]:
    """The margin is absent as well while it is unknown (INCOMPLETE estimate): the contract has no null
    margin."""
    out = {
        **_head(r),
        "quote_id": str(r.quote_id),
        "revision_no": r.revision_no,
        "estimate_id": str(r.estimate_id),
        "estimated_time": r.estimate.estimated_time,  # of the estimate, says nothing of its amounts
        "unit_price_rial": dec(r.unit_price_rial),
        "valid_until": _iso(r.valid_until),
        "status": r.status,
        "created_by": str(r.created_by_id),
        "issued_by": _id(r.issued_by_id),
        "issued_at": _iso(r.issued_at),
    }
    if shows_cost(access, restricted):
        out["margin_basis"] = r.margin_basis
        if r.margin_amount_rial is not None:
            out["margin_amount_rial"] = dec(r.margin_amount_rial)
    return out


def quote(
    q: Quote, revisions: Sequence[QuoteRevision], access: Access, *, restricted: Collection[Any]
) -> dict[str, Any]:
    return {
        **_head(q),
        "quote_no": q.quote_no,
        "customer_id": str(q.customer_id),
        "revisions": [quote_revision(r, access, restricted=r.estimate_id in restricted) for r in revisions],
    }
