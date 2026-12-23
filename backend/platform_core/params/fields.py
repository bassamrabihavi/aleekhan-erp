"""Life of a dynamic field (PHASE_11 / 11.3 part A, D8): DRAFT -> PUBLISHED -> RETIRED.

Create and edit label / help: ``params/service.py`` (01.4). Here: the options of an ENUM or REFERENCE field,
publication and retirement. Publication and retirement have the gate of DEC-136 (N11-4; employer 2026-12-23
11:30 UTC: five forms, a second person, never an author). Key, type, scope
and security class never change after the creation; nothing is deleted, and the values of a retired field stay
readable. A class S3 field is not published (a limit of the design, not part of
the answer): such data belongs into a module with its own rules.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import UnitOfWork, unit_of_work
from platform_core.rules import gates
from platform_core.rules.expression import is_clean_text
from platform_core.rules.p11common import authorize, check_version, db_guard, reason_of
from platform_core.rules.refusals import R11, refuse

from .form_fields import form
from .models import DynamicFieldDefinition
from .service import FIELD_DEFINE

FIELD_READ: Final = "platform.config.field.read"
FIELD_PUBLISH: Final = "platform.config.field.publish"
MAX_OPTIONS: Final = 200  # = ck_dynamic_field_enum_list
MAX_OPTION: Final = 100


def view(f: DynamicFieldDefinition) -> dict[str, Any]:
    """Contract ``PublishedDynamicField``."""
    keys = ("field_key", "entity_scope", "label_fa", "datatype", "security_class", "status", "row_version")
    return {k: getattr(f, k) for k in keys}


def options_view(f: DynamicFieldDefinition) -> dict[str, Any]:
    """Contract ``DynamicFieldOptions``."""
    return {
        "field_key": f.field_key,
        "datatype": f.datatype,
        "status": f.status,
        "allowed_values": None if f.allowed_values is None else list(f.allowed_values),
        "reference_scope": f.reference_scope or None,
        "author_ids": sorted(authors(f)),
        "row_version": f.row_version,
    }


def authors(f: DynamicFieldDefinition) -> set[str]:
    """Who may not publish the field. A PHASE_01 draft has no list: creator and last editor count."""
    last = {str(f.updated_by_id)} if f.status == "DRAFT" and f.updated_by_id else set()
    return {str(f.created_by_id), *f.author_ids} | last


def field_options(caller: Caller, field_key: str) -> dict[str, Any]:
    authorize(caller, FIELD_READ)
    f = DynamicFieldDefinition.objects.filter(field_key=field_key).first()
    if f is None:
        raise NotFound()
    return options_view(f)


def _locked(field_key: str, expected_version: int | None) -> DynamicFieldDefinition:
    f = DynamicFieldDefinition.objects.select_for_update().filter(field_key=field_key).first()
    if f is None:
        raise NotFound()
    check_version(f, expected_version)
    return f


def _write(
    uow: UnitOfWork, f: DynamicFieldDefinition, verb: str, values: dict[str, Any], reason: str
) -> None:
    before = {"status": f.status, "row_version": f.row_version}
    with db_guard(field="field_key"):
        DynamicFieldDefinition.objects.filter(pk=f.pk).update(**values)
    f.refresh_from_db()
    after = {
        "status": f.status,
        "entity_scope": f.entity_scope,
        "datatype": f.datatype,
        "security_class": f.security_class,
    }
    uow.audit(
        action=f"platform.config.field.{verb}",
        resource_type="platform.dynamic_field",
        resource_id=f.field_key,
        resource_version=f.row_version,
        before=before,
        after=after,
        reason=reason,
    )
    uow.emit(
        event_type="platform.config.field.changed",
        aggregate_type="platform.dynamic_field",
        aggregate_id=f.field_key,
        aggregate_version=f.row_version,
        payload={"key": f.field_key, "status": f.status},
    )


def set_field_options(
    caller: Caller,
    field_key: str,
    *,
    expected_version: int,
    reason: str,
    allowed_values: Sequence[str] | None = None,
    reference_scope: str | None = None,
    request_id: uuid.UUID | None = None,
) -> DynamicFieldDefinition:
    """The list of an ENUM field or the form a REFERENCE field points to; DRAFT only."""
    authorize(caller, FIELD_DEFINE)
    why = reason_of(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        f = _locked(field_key, expected_version)
        if f.status != "DRAFT":
            refuse(R11.STATE_NOT_ALLOWED, field="status", detail="only a DRAFT can be changed")
        if f.datatype == "ENUM" and reference_scope is None:
            values: dict[str, Any] = {"allowed_values": _options(allowed_values)}
        elif f.datatype == "REFERENCE" and allowed_values is None:
            values = {"reference_scope": form(reference_scope).scope}
        else:
            refuse(R11.FIELD_OPTIONS_INVALID, detail="ENUM takes a list, REFERENCE a form, others nothing")
        _write(uow, f, "options", {**values, "updated_by_id": caller.user_id}, why)
    return f


def _options(raw: object) -> list[str]:
    ok = (
        isinstance(raw, list | tuple)
        and 1 <= len(raw) <= MAX_OPTIONS
        and all(is_clean_text(v, MAX_OPTION) and v and v == v.strip() for v in raw)
        and len(set(raw)) == len(raw)
    )
    if not ok:
        refuse(R11.FIELD_OPTIONS_INVALID, field="allowed_values", detail="1 to 200 different short texts")
    assert isinstance(raw, list | tuple)
    return list(raw)


def publish_field(
    caller: Caller,
    field_key: str,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> DynamicFieldDefinition:
    """DRAFT -> PUBLISHED by somebody who neither created nor edited it. It shows up nowhere until a layout
    names it."""
    authorize(caller, FIELD_PUBLISH)
    gates.require_operation("publishDynamicField")
    why = reason_of(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        f = _locked(field_key, expected_version)
        if f.status != "DRAFT":
            refuse(R11.STATE_NOT_ALLOWED, field="status", detail=f"{f.status} -> PUBLISHED is not allowed")
        if str(caller.user_id) in authors(f):
            refuse(R11.PUBLISHER_IS_AUTHOR, detail="an author of the field never publishes it")
        own = form(f.entity_scope)
        if f.security_class == "S3":
            refuse(R11.FIELD_CLASS_NOT_ALLOWED, field="security_class", detail="no S3 data in a form field")
        if f.field_key in own.fields:
            refuse(R11.FIELD_KEY_IS_BUILTIN, field="field_key", detail="the module has a field of this name")
        missing = {"ENUM": not f.allowed_values, "REFERENCE": not f.reference_scope}
        if missing.get(f.datatype):
            refuse(R11.FIELD_OPTIONS_INVALID, detail="the list or the referenced form is missing")
        values = {
            "status": "PUBLISHED",
            "published_by_id": caller.user_id,
            "published_at": Now(),
            "updated_by_id": caller.user_id,
        }
        _write(uow, f, "publish", values, why)
    return f


def retire_field(
    caller: Caller,
    field_key: str,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> DynamicFieldDefinition:
    """PUBLISHED -> RETIRED: old values stay. Waits for DEC-135 (one person or two; two need a new
    step). Refused while a layout in use demands the field."""
    authorize(caller, FIELD_PUBLISH)
    gates.require_operation("retireDynamicField")
    why = reason_of(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        f = _locked(field_key, expected_version)
        if f.status != "PUBLISHED":
            refuse(R11.STATE_NOT_ALLOWED, field="status", detail=f"{f.status} -> RETIRED is not allowed")
        values = {
            "status": "RETIRED",
            "retired_by_id": caller.user_id,
            "retired_at": Now(),
            "updated_by_id": caller.user_id,
        }
        _write(uow, f, "retire", values, why)
    return f
