"""Shared schema vocabulary of the PHASE_06 tables (warehouse_*, supply_* material purchasing, integration_*).

Design: docs/discovery/PHASE_06_DISCOVERY.md section 7 (INV-06-01 .. INV-06-14), physical choices in
docs/db/ERD.md section 11. Quantities are ``numeric(24,6)`` (OpenAPI ``StockQuantityText``: at most 18 integer
and 6 fraction digits), never a float; every quantity column sits next to its unit. Operational quantities are
never negative (the direction of a movement is its kind); Rahkaran snapshot figures are signed evidence.
No price, cost, tax, value or salary column exists in any PHASE_06 table (INV-06-12, DEC-103 proposal).
"""

from __future__ import annotations

from django.db import models
from django.db.models import CheckConstraint, F, Func, Q, Value
from django.db.models.lookups import Exact

DOC_NO_MAX = (
    32  # receipt_no / count_no / separation_no / gap_no / requisition_no / order_no (OpenAPI maxLength)
)
LOCATION_CODE_PATTERN = r"^[A-Z0-9][A-Z0-9-]{0,31}$"  # OpenAPI WarehouseLocation.code / Supplier.code
EXTERNAL_REF_MAX = 64  # Rahkaran document / PO / party reference (text, never parsed)
CELL_REF_PATTERN = r"^[A-Z]{1,3}[1-9][0-9]{0,6}$"  # A1 notation of one cell


def qty(*, null: bool = False) -> models.DecimalField:  # type: ignore[type-arg]
    """``numeric(24,6)`` quantity (exact decimal; API decimal text)."""
    return models.DecimalField(max_digits=24, decimal_places=6, null=null, blank=null)


def positive(stem: str, field: str) -> CheckConstraint:
    return CheckConstraint(condition=Q(**{f"{field}__gt": 0}), name=f"ck_{stem}_{field}_pos")


def nonneg(stem: str, field: str, *, null: bool = False) -> CheckConstraint:
    q = Q(**{f"{field}__gte": 0})
    if null:
        q = Q(**{f"{field}__isnull": True}) | q
    return CheckConstraint(condition=q, name=f"ck_{stem}_{field}_nonneg")


def json_array(field: str) -> Q:
    """``jsonb_typeof(<field>) = 'array'``."""
    return Q(Exact(Func(F(field), function="jsonb_typeof", output_field=models.CharField()), Value("array")))
