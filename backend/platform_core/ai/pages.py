"""The pages a note may point to (DEC-138): a closed list, number -> address inside the program.

A note holds the number only. Address and name come from this list at display, so a stored note can never lead
out of the program, to a form filled in beforehand or to a record. Which pages are in it is our reading: every
page of the menu with a number, except the assistant itself and «ثبت سفارش جدید», which opens a form.

``frontend/src/lib/nav.ts`` has the same pages, names and rights; ``frontend/src/notePages.test.ts`` compares
them. The right to open a page is the one of its menu entry: any one of :attr:`NotePage.any_of`. The page
itself checks again."""

# ruff: noqa: RUF001 - Persian names of the pages

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from platform_core.authz.policy import Caller, can


@dataclass(frozen=True)
class NotePage:
    path: str
    label_fa: str
    any_of: tuple[str, ...]


_WORK: Final = (
    "platform.workflow.task.read",
    "platform.workflow.approval.read",
    "commercial.order.confirm",
    "commercial.change.decide",
    "commercial.change.planning_approve",
    "identity.code_rule.approve",
)
_OPS: Final = ("platform.ops.health.read", "platform.ops.job.read", "platform.audit.integrity.read")
_CONFIG: Final = (
    "platform.config.parameter.read",
    "platform.config.layout.read",
    "platform.config.field.read",
)
_SECURITY: Final = (
    "platform.identity.user.read",
    "platform.identity.role.read",
    "platform.identity.assignment.read",
)
# fmt: off
PAGES: Final[Mapping[int, NotePage]] = MappingProxyType({
    1: NotePage("/serials", "مرکز کنترل سریال", ("identity.serial.read",)),
    3: NotePage("/planning", "اتاق کنترل برنامه‌ریزی", ("planning.schedule.read",)),
    4: NotePage("/products", "محصولات و استایل‌ها", ("identity.product.read",)),
    5: NotePage("/engineering/production-sheets", "برگه تولید و لیست برش",
                ("engineering.production_sheet.read",)),
    7: NotePage("/engineering/dxf", "استخراج تیغه از DXF", ("engineering.dxf.read",)),
    8: NotePage("/engineering/dies", "بانک تیغه‌ها", ("engineering.die.read",)),
    10: NotePage("/supply/fabrication", "ساخت و تأمین ابزار", ("supply.tool_fabrication.read",)),
    11: NotePage("/engineering/cliches", "بانک کلیشه‌ها", ("engineering.cliche.read",)),
    13: NotePage("/engineering/jigs", "مقر و جیگ", ("engineering.jig.read",)),
    14: NotePage("/engineering/skiving", "لیویس", ("engineering.skiving.read",)),
    15: NotePage("/engineering/bom", "ساختار مواد (BOM)", ("engineering.bom.read",)),
    16: NotePage("/engineering/opc", "مسیر عملیات (OPC)", ("engineering.opc.read",)),
    17: NotePage("/engineering/packages", "بسته فنی", ("engineering.package.read",)),
    18: NotePage("/warehouse/separations", "جداسازی و رزرو مواد", ("warehouse.reservation.read",)),
    19: NotePage("/warehouse/gaps", "کسری‌ها و پرونده GAP", ("warehouse.gap.read",)),
    20: NotePage("/supply/requirements", "نیازسنجی تجمیعی", ("supply.requirement.read",)),
    24: NotePage("/qa/materials", "QA مواد و قرنطینه", ("qa.material_hold.read",)),
    29: NotePage("/orders", "ثبت سفارش و کدگذاری", ("commercial.order.read",)),
    30: NotePage("/planning/programs", "برنامه سفارش فصل/ماه/هفته", ("planning.program.read",)),
    31: NotePage("/planning/schedule", "زمان‌بندی تفصیلی", ("planning.schedule.read",)),
    32: NotePage("/planning/scenarios", "شبیه‌ساز ظرفیت", ("planning.scenario.read",)),
    33: NotePage("/changes", "تغییرات سفارش", ("commercial.change.read",)),
    36: NotePage("/ops", "سلامت سامانه و Job", _OPS),
    39: NotePage("/work", "کارها و تأییدها", _WORK),
    40: NotePage("/documents", "اسناد", ("platform.document.read",)),
    42: NotePage("/parameters", "پارامترها", _CONFIG),
    43: NotePage("/integration/imports", "ورود اطلاعات راهکاران", ("integration.import.read",)),
    44: NotePage("/integration/reconciliation", "مغایرت و تطبیق", ("integration.reconciliation.read",)),
    46: NotePage("/security", "امنیت و کاربران", _SECURITY),
    47: NotePage("/rules", "داده‌های پایه و قوانین", ("platform.rule.read",)),
    49: NotePage("/warehouse/stock", "موجودی و شمارش", ("warehouse.stock.read",)),
    51: NotePage("/maintenance/machines", "نگهداری ماشین‌ها", ("maintenance.machine.read",)),
})
# fmt: on


def may_open(caller: Caller, page: int | None) -> bool:
    """The page is in the list and the caller has one of its rights."""
    target = None if page is None else PAGES.get(page)
    return target is not None and any(can(caller, action) for action in target.any_of)


def link(page: int, *, openable: bool) -> dict[str, object] | None:
    """What the reader gets: number, name and address inside the program; nothing for a page closed to him."""
    return {"page": page, "label_fa": PAGES[page].label_fa, "path": PAGES[page].path} if openable else None
