"""Bundles (07.4): units of one batch that move together. A bundle holds no quantity; the ledger does. The
printed label waits for DEC-018, a bundle does not need one."""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db.models import Sum
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import UnitOfWork

from .batches import MANAGE, find_batch
from .book import pieces
from .models import Bundle
from .p7common import (
    authorize,
    batch_scope,
    changing,
    check_version,
    doc_number,
    has_action,
    reason7,
    record7,
    uuid7,
)
from .refusals import R7, refuse

_RES: Final = "production.bundle"


def _event(uow: UnitOfWork, b: Bundle, verb: str, event: str, before: str = "", reason: str = "") -> None:
    b.refresh_from_db()
    record7(
        uow,
        _RES,
        verb,
        event,
        b,
        {"bundle_id": b.pk, "work_batch_id": b.work_batch_id},
        before={"status": before} if before else None,
        after={"status": b.status, "qty": b.qty},
        reason=reason,
    )


def create_bundle(
    caller: Caller, work_batch_id: Any, *, qty: Any, request_id: uuid.UUID | None = None
) -> Bundle:
    """``qty`` output units. A unit lies in one bundle, so the bundles in use never hold more than the batch
    has."""
    batch, n = find_batch(caller, MANAGE, work_batch_id), pieces(qty)

    def may() -> None:
        authorize(caller, MANAGE, batch_scope(batch.pk))

    with changing(caller, batch.work_order_id, may, request_id) as uow:
        batch.refresh_from_db()
        if batch.status in ("MERGED", "CANCELLED", "SCRAPPED", "FG_RECEIVED"):
            refuse(R7.STATE_NOT_ALLOWED, field="work_batch_id", detail="the batch is over")
        used = Bundle.objects.filter(work_batch=batch, status="ACTIVE").aggregate(n=Sum("qty"))["n"] or 0
        if used + n > batch.planned_qty:
            refuse(R7.STATE_NOT_ALLOWED, field="qty", detail="more units in bundles than the batch has")
        row = Bundle.objects.create(
            bundle_no=doc_number("BN"), work_batch=batch, qty=n, created_by_id=caller.user_id
        )
        _event(uow, row, "create", "created")
    return row


def void_bundle(
    caller: Caller, bundle_id: Any, *, reason: Any, expected_version: int, request_id: uuid.UUID | None = None
) -> Bundle:
    """The entries that name it keep it."""
    has_action(caller, MANAGE)
    row = Bundle.objects.select_related("work_batch").filter(pk=uuid7(bundle_id, field="bundle_id")).first()
    if row is None:
        raise NotFound()

    def may() -> None:
        authorize(caller, MANAGE, batch_scope(row.work_batch_id))

    may()
    why = reason7(reason)
    with changing(caller, row.work_batch.work_order_id, may, request_id) as uow:
        row.refresh_from_db()
        check_version(row, expected_version)
        if row.status != "ACTIVE":
            refuse(R7.STATE_NOT_ALLOWED, field="status", detail="the bundle is void")
        Bundle.objects.filter(pk=row.pk).update(
            status="VOID", void_reason=why, updated_by_id=caller.user_id, updated_at=Now()
        )
        _event(uow, row, "void", "voided", "ACTIVE", why)
    return row
