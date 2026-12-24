"""Dropping an own write whose answer was lost (07.5, REV-1071, REV-1073).

A page may not say «not recorded» while the request can still arrive (a queue of a proxy or of the server).
So the question closes the ``Idempotency-Key`` in the same transaction: either the write is recorded, or its
key is taken by a marker in ``platform_idempotency_record`` and a late request with it is refused with
``COMMAND_CANCELLED``. No column is added: the marker is a finished record of the endpoint :data:`CLOSED`,
which no request can have.

«Not recorded» is said for good (REV-1183), so whatever stands behind it never runs out: the marker, and a
refusal that was asked about, get the end :data:`NEVER` instead of the 24 hours of an ordinary record. Neither
``begin`` nor ``purge_expired`` frees such a key again.

Lock order as in every write: first the audit chain, then the record. A write that is already inside its
transaction is therefore finished before the marker is set; one that comes later finds the marker. One whose
lease has run out loses its claim, so it cannot finish any more (``engine.idempotency.complete``).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import uuid
from enum import StrEnum
from typing import Any, Final

from django.db import IntegrityError, transaction

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import IdempotencyInProgress
from platform_core.engine.idempotency import IN_PROGRESS_LEASE
from platform_core.engine.uow import NothingToDo, unit_of_work_or_nothing
from platform_core.models import HttpMethod, IdempotencyRecord, IdempotencyState

from .models import MaintenancePosting, ProductionPosting

CLOSED: Final = "production:command-cancelled"
NEVER: Final = dt.datetime(9999, 1, 1, tzinfo=dt.UTC)  # expires_at of an answer that holds for ever


class Outcome(StrEnum):
    RECORDED = "RECORDED"
    NOT_RECORDED = "NOT_RECORDED"  # and closed: it never will be
    IN_PROGRESS = "IN_PROGRESS"


def is_closed(actor_id: uuid.UUID, key: uuid.UUID) -> bool:
    return IdempotencyRecord.objects.filter(actor_id=actor_id, key=key, endpoint=CLOSED).exists()


def _known(caller: Caller, key: uuid.UUID, rec: IdempotencyRecord | None) -> Outcome | None:
    """The answer that needs no change; ``None``: the key is still open."""
    now = db_now()
    if rec is not None and rec.state == IdempotencyState.COMPLETED:
        if rec.response_status is not None and rec.response_status < 400:
            return Outcome.RECORDED
        if rec.expires_at >= NEVER:
            return Outcome.NOT_RECORDED  # closed, or refused and asked about: a late request gets that answer
    if rec is not None and rec.state == IdempotencyState.IN_PROGRESS:
        if rec.expires_at > now and rec.updated_at + IN_PROGRESS_LEASE > now:
            return Outcome.IN_PROGRESS
    # the record of a request lives for 24 hours, the key of a posting for ever (P07-INV-05): quantities, and
    # what maintenance adds. The other commands take a version; their record is all that is known of them.
    mine = {"posting_key": str(key), "recorded_by_id": caller.user_id}
    if (
        ProductionPosting.objects.filter(**mine).exists()
        or MaintenancePosting.objects.filter(**mine).exists()
    ):
        return Outcome.RECORDED
    return None


def _close(caller: Caller, key: uuid.UUID, rec: IdempotencyRecord | None) -> bool:
    """False: another session changed the record first. A refusal that still stands is kept as it is for ever:
    the late request gets the same refusal. Anything else becomes the marker."""
    if rec is not None and rec.state == IdempotencyState.COMPLETED and rec.expires_at > db_now():
        same = IdempotencyRecord.objects.filter(pk=rec.pk, row_version=rec.row_version)
        return same.update(expires_at=NEVER) == 1
    marker: dict[str, Any] = {
        "method": HttpMethod.POST,
        "endpoint": CLOSED,
        "request_hash": hashlib.sha256(CLOSED.encode()).hexdigest(),
        "state": IdempotencyState.COMPLETED,
        "response_status": 409,
        "response_headers": {},
        "response_body": None,
        "expires_at": NEVER,
    }
    if rec is not None:
        same = IdempotencyRecord.objects.filter(pk=rec.pk, row_version=rec.row_version)
        return same.update(**marker) == 1
    try:
        with transaction.atomic():
            IdempotencyRecord.objects.create(actor_id=caller.user_id, key=key, **marker)
    except IntegrityError:  # the request arrived at this moment
        return False
    return True


def close_command(caller: Caller, key: uuid.UUID, *, request_id: uuid.UUID | None = None) -> Outcome:
    """What became of the caller's own write ``key``; when it is not recorded, it cannot be any more."""
    own = IdempotencyRecord.objects.filter(actor_id=caller.user_id, key=key)
    # without a lock first: a write that is still running must not make the person wait for it
    out = _known(caller, key, own.first())
    for _ in range(3):
        if out is not None:
            return out
        with unit_of_work_or_nothing(caller.context(request_id), require_event=False) as uow:
            rec = own.select_for_update().first()
            out = _known(caller, key, rec)
            if out is not None or not _close(caller, key, rec):
                raise NothingToDo
            uow.audit(
                action="production.command.cancel",
                resource_type="production.command",
                resource_id=str(key),
            )
            out = Outcome.NOT_RECORDED
    if out is None:
        raise IdempotencyInProgress("the record of this key changes; ask again")
    return out
