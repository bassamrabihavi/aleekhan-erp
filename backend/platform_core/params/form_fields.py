"""The five forms of D8 and the fields their modules own (PHASE_11 / 11.3 part A).

``docs/api/openapi-draft.yaml`` is the source: a field is *editable* when a create or update request of the
module takes it, *mandatory* when the create request demands it (``test_phase11_fields.py`` compares both).
A layout can hide or narrow these fields, never open one (P11-INV-12), and it must show the mandatory ones.

``update`` = the permission of the module that changes the record. A serial has none (its data comes from the
order and from tracking), so dynamic values of a serial wait for N11-1 (gate ``serial_values``).

``options`` = the closed list of a status, as the module stores it, with the words of its pages
(``frontend/src/lib/labels02.ts``; ``frontend/src/formOptions.test.ts`` compares them). What the module reads
from a table of its own (customer, brand, class, order type) is no closed list: it stays with the module and
its permission.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from types import MappingProxyType
from typing import Any, Final

from django.db import models

from platform_core.authz.policy import Caller
from platform_core.commercial import orders
from platform_core.commercial.models import CustomerOrder
from platform_core.product_identity.models import Customer, Product, Serial, Style
from platform_core.rules.expression import Ty, Value
from platform_core.rules.models import RuleValueType as VT
from platform_core.rules.refusals import R11, refuse


@dataclass(frozen=True)
class Own:
    attr: str
    label_fa: str  # the wording of the existing pages
    kind: str = VT.TEXT
    editable: bool = False
    mandatory: bool = False
    options: Mapping[str, str] | None = None  # code -> label


@dataclass(frozen=True)
class Form:
    scope: str
    model: type[models.Model]
    read: str
    update: str | None
    fields: Mapping[str, Own]
    created: str = "created_at"
    editable_status: str | None = None  # the module changes the record directly only in this state

    def created_at(self, record: Any) -> Any:
        return getattr(record, self.created)

    def value(self, record: Any, key: str) -> Value | None:
        raw = getattr(record, self.fields[key].attr)
        if isinstance(raw, bool | date | str) or raw is None:
            return raw
        return Decimal(raw) if isinstance(raw, int) else str(raw)


def _edit(
    attr: str,
    label_fa: str,
    kind: str = VT.TEXT,
    *,
    must: bool = False,
    options: Mapping[str, str] | None = None,
) -> Own:
    return Own(attr, label_fa, kind, editable=True, mandatory=must, options=options)


PARTY_STATUS: Final = MappingProxyType({"ACTIVE": "فعال", "INACTIVE": "غیرفعال"})
MASTER_STATUS: Final = MappingProxyType({"DRAFT": "پیش‌نویس", "ACTIVE": "فعال", "RETIRED": "بازنشسته"})
ORDER_STATUS: Final = MappingProxyType(
    {
        "DRAFT": "پیش‌نویس",
        "VALIDATED": "بررسی‌شده (منتظر تأیید برنامه‌ریزی)",
        "CONFIRMED": "تأییدشده (سریال تخصیص یافت)",
        "RELEASED_TO_PLAN": "ارسال‌شده به برنامه‌ریزی",
        "ON_HOLD": "متوقف",
        "CANCELLED": "لغوشده",
        "PARTIAL_FULFILLED": "تحویل بخشی",
        "FULFILLED": "تحویل کامل",
        "CLOSED": "بسته",
    }
)
SERIAL_STATUS: Final = MappingProxyType(
    {
        "ALLOCATED": "تخصیص‌یافته",
        "CANCELLED": "لغوشده (شماره دوباره استفاده نمی‌شود)",
        # later phases write these; the pages have no word yet, so those of an order are used
        "IN_PRODUCTION": "در حال تولید",
        "PARTIALLY_DELIVERED": "تحویل بخشی",
        "DELIVERED": "تحویل کامل",
        "CLOSED": "بسته",
    }
)


FORMS: Final[Mapping[str, Form]] = MappingProxyType(
    {
        "customer": Form(
            "customer",
            Customer,
            "identity.customer.read",
            "identity.customer.manage",
            {
                "customer_no": Own("customer_no", "شماره مشتری"),
                "display_name_fa": _edit("display_name_fa", "نام نمایشی", must=True),
                "legal_name_fa": _edit("legal_name_fa", "نام حقوقی"),
                "status": _edit("status", "وضعیت", options=PARTY_STATUS),
                "default_required_quality_ref": _edit("default_required_quality_ref", "گرید پیش‌فرض موردنیاز"),
            },
        ),
        "product": Form(
            "product",
            Product,
            "identity.product.read",
            "identity.product.manage",
            {
                "product_no": Own("product_no", "شماره محصول"),
                "product_class_id": _edit("product_type_id", "نوع محصول", must=True),
                "name_fa": _edit("name_fa", "نام محصول", must=True),
                "buckle_type_code": _edit("buckle_type_code", "کد نوع سگک"),
                "belt_width_code": _edit("belt_width_code", "عرض کمربند"),
                "status": _edit("status", "وضعیت", options=MASTER_STATUS),
            },
        ),
        "style": Form(
            "style",
            Style,
            "identity.product.read",
            "identity.product.manage",
            {
                "style_no": Own("style_no", "شماره استایل"),
                "product_id": Own("product_id", "محصول"),
                "category_id": _edit("category_id", "دسته", must=True),
                "name_fa": _edit("name_fa", "نام استایل", must=True),
                "status": _edit("status", "وضعیت", options=MASTER_STATUS),
            },
        ),
        "order": Form(
            "order",
            CustomerOrder,
            "commercial.order.read",
            "commercial.order.manage",
            {
                "order_no": Own("order_no", "شماره سفارش"),
                "status": Own("status", "وضعیت", options=ORDER_STATUS),
                "customer_id": _edit("customer_id", "مشتری", must=True),
                "order_type": _edit("order_type_id", "نوع سفارش", must=True),
                "order_date": _edit("order_date", "تاریخ سفارش", VT.DATE, must=True),
                "brand_id": _edit("brand_id", "برند مشتری"),
                "external_po_number": _edit("external_po_number", "PO مشتری"),
                "program_ref": _edit("program_ref", "برنامه مشتری"),
                "requested_due_date": _edit("requested_due_date", "تاریخ تحویل درخواستی", VT.DATE),
                "required_quality_requirement": _edit("required_quality_requirement", "گرید موردنیاز"),
                "customer_representative_name": _edit("customer_representative_name", "نماینده مشتری"),
            },
            editable_status="DRAFT",
        ),
        "serial": Form(
            "serial",
            Serial,
            "identity.serial.read",
            None,
            {
                "serial_number": Own("serial_number", "شماره سریال"),
                "status": Own("status", "وضعیت", options=SERIAL_STATUS),
                "customer_id": Own("customer_id", "مشتری"),
                "style_id": Own("style_id", "استایل"),
                "style_revision_id": Own("style_revision_id", "نسخه استایل"),
            },
            created="allocated_at",
        ),
    }
)

# built-in fields that need more than the read permission of the module (DEC-058)
MASKED: Final[Mapping[tuple[str, str], Callable[[Caller], bool]]] = MappingProxyType(
    {("order", "customer_representative_name"): orders.representative_visible}
)
_DATATYPE_KIND: Final = {"STRING": VT.TEXT, "REFERENCE": VT.TEXT}


def form(entity_scope: object) -> Form:
    found = FORMS.get(entity_scope) if isinstance(entity_scope, str) else None
    if found is None:
        refuse(R11.FORM_NOT_SUPPORTED, field="entity_scope", detail="customer, product, style, order, serial")
    return found


def sees_own_field(caller: Caller, scope: str, key: str) -> bool:
    check = MASKED.get((scope, key))
    return check is None or check(caller)


def type_of(datatype: str) -> Ty:
    """The type of a dynamic field inside a condition."""
    return Ty(str(_DATATYPE_KIND.get(datatype, datatype)))


def record_of(f: Form, entity_id: uuid.UUID) -> Any | None:
    return f.model._default_manager.filter(pk=entity_id).first()
