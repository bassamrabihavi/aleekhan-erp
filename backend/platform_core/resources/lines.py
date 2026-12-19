"""Production lines as planning resource groups (PHASE_05 / 05.4; page 31 / 51 line list; C-154, DEC-084 (a)
PROVISIONAL).

* A line carries a code, a title, the product types it can make (link rows), an optional working calendar and
  an optional org unit (the ``line_supervisor`` LINE scope of matrix v5.0). **No capacity figure**: the
  capacity of a line is the sum of the resources assigned to it (C-154).
* ``resource.line.manage`` creates / changes a line; ACTIVE <-> INACTIVE (0047 lifecycle). Every write is one
  unit of work (audit + catalogued outbox event ``resource.line.created`` / ``changed``, ids and codes only).
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Sequence
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.uow import unit_of_work
from platform_core.org.models import OrgUnit
from platform_core.planning.common import CODE_PATTERN
from platform_core.planning.machines import LINE
from platform_core.planning.p5common import (
    authorize,
    check_version,
    edge5,
    lock,
    record5,
    text5,
    uuid5_of,
)
from platform_core.planning.refusals import R5, refuse
from platform_core.product_identity.models import ProductClass

from .models import LineInstance, LineProductType, ResourceCalendar

READ: Final = "resource.line.read"
MANAGE: Final = "resource.line.manage"
LINE_RES: Final = "resource.line"
MAX_PRODUCT_TYPES: Final = 20  # OpenAPI LineInstance.product_type_ids maxItems
_CODE_RE: Final = re.compile(CODE_PATTERN)
UNSET: Final = object()


def _payload(ln: LineInstance) -> dict[str, Any]:
    return {"id": str(ln.pk), "status": ln.status}


def _types(values: Sequence[Any]) -> list[uuid.UUID]:
    ids = sorted({uuid5_of(x, field="product_type_ids") for x in values})
    if len(ids) > MAX_PRODUCT_TYPES:
        refuse(R5.INVALID, field="product_type_ids")
    if ProductClass.objects.filter(pk__in=ids).count() != len(ids):
        refuse(R5.INVALID, field="product_type_ids", detail="every product type exists")
    return ids


def _calendar(value: Any) -> uuid.UUID | None:
    if value is None:
        return None
    cid = uuid5_of(value, field="calendar_id")
    if not ResourceCalendar.objects.filter(pk=cid).exists():
        refuse(R5.INVALID, field="calendar_id")
    return cid


def _org_unit(value: Any) -> uuid.UUID | None:
    if value is None:
        return None
    uid = uuid5_of(value, field="org_unit_id")
    if not OrgUnit.objects.filter(pk=uid).exists():
        refuse(R5.INVALID, field="org_unit_id")
    return uid


def _set_types(ln: LineInstance, ids: list[uuid.UUID], user_id: uuid.UUID) -> None:
    LineProductType.objects.filter(line=ln).exclude(product_class_id__in=ids).delete()
    have = set(LineProductType.objects.filter(line=ln).values_list("product_class_id", flat=True))
    LineProductType.objects.bulk_create(
        [LineProductType(line=ln, product_class_id=x, created_by_id=user_id) for x in ids if x not in have]
    )


def create_line(
    caller: Caller,
    *,
    code: str,
    title_fa: str,
    product_type_ids: Sequence[Any] = (),
    calendar_id: Any = None,
    org_unit_id: Any = None,
    request_id: uuid.UUID | None = None,
) -> LineInstance:
    authorize(caller, MANAGE)
    c = text5(code, field="code", max_len=32, required=True)
    if not _CODE_RE.fullmatch(c):
        refuse(R5.INVALID, field="code")
    title = text5(title_fa, field="title_fa", max_len=200, required=True)
    with unit_of_work(caller.context(request_id)) as uow:
        if LineInstance.objects.filter(code=c).exists():
            refuse(R5.INVALID, field="code", detail="the line code is taken")
        types = _types(product_type_ids)
        ln = LineInstance.objects.create(
            code=c,
            title_fa=title,
            calendar_id=_calendar(calendar_id),
            org_unit_id=_org_unit(org_unit_id),
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        _set_types(ln, types, caller.user_id)
        ln.refresh_from_db()
        record5(uow, resource=LINE_RES, verb="create", event="created", obj=ln, payload=_payload(ln))
    return ln


def update_line(
    caller: Caller,
    line_id: uuid.UUID,
    *,
    expected_version: int,
    title_fa: Any = UNSET,
    product_type_ids: Any = UNSET,
    calendar_id: Any = UNSET,
    org_unit_id: Any = UNSET,
    status: Any = UNSET,
    request_id: uuid.UUID | None = None,
) -> LineInstance:
    """Partial change; a field left ``UNSET`` stays. ACTIVE <-> INACTIVE only (no delete)."""
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        ln = lock(LineInstance, line_id)
        check_version(ln, expected_version)
        values: dict[str, Any] = {}
        if title_fa is not UNSET:
            values["title_fa"] = text5(title_fa, field="title_fa", max_len=200, required=True)
        if calendar_id is not UNSET:
            values["calendar_id"] = _calendar(calendar_id)
        if org_unit_id is not UNSET:
            values["org_unit_id"] = _org_unit(org_unit_id)
        if status is not UNSET and status != ln.status:
            edge5(LINE, ln.status, str(status))
            values["status"] = status
        before = _payload(ln)
        LineInstance.objects.filter(pk=ln.pk).update(updated_by_id=caller.user_id, updated_at=Now(), **values)
        if product_type_ids is not UNSET:
            _set_types(ln, _types(product_type_ids), caller.user_id)
        ln.refresh_from_db()
        record5(
            uow,
            resource=LINE_RES,
            verb="update",
            event="changed",
            obj=ln,
            payload=_payload(ln),
            before=before,
            after={
                "fields": sorted([*values, *(["product_type_ids"] if product_type_ids is not UNSET else [])])
            },
        )
    return ln


__all__ = ["MANAGE", "READ", "UNSET", "create_line", "update_line"]
