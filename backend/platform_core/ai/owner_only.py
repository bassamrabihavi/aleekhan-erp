"""Actions of the assistant's administration that belong to the owner alone (employer, 2026-12-23): turning
it on and off (08:14 UTC), and taking a tool from a role. The permission is needed as well."""

from __future__ import annotations

import uuid

from platform_core.authz.policy import Caller, RecordScope, require_owner_admin, require_record
from platform_core.engine.errors import AccessDenied
from platform_core.engine.uow import inside_unit_of_work, unit_of_work
from platform_core.models import AuditOutcome


def require_owner(
    caller: Caller,
    permission: str,
    *,
    audited_as: str,
    resource_type: str,
    resource_id: str,
    state: str | None,
    version: int | None,
    request_id: uuid.UUID | None = None,
) -> None:
    """``permission`` **and** the owner. A refusal leaves an audit row of its own.

    Inside a unit of work the row would be rolled back with the refusal, so there none is written: the API
    asks before it opens one. A fresh MFA is the caller's next question."""
    try:
        require_record(caller, permission, RecordScope())
        require_owner_admin(caller)
    except AccessDenied as refusal:
        if not inside_unit_of_work():
            with unit_of_work(caller.context(request_id), require_event=False) as uow:
                uow.audit(
                    action=audited_as,
                    resource_type=resource_type,
                    resource_id=resource_id,
                    resource_version=version,
                    outcome=AuditOutcome.DENIED,
                    after={"refused_with": str(refusal.code), "state": state},
                )
        raise
