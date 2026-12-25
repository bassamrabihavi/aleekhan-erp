"""Helpers shared by the PHASE_11 services (rules, layouts, dynamic fields, assistant)."""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Final

from django.db import DatabaseError, IntegrityError, models, transaction

from platform_core.engine.context import db_now
from platform_core.engine.uow import UnitOfWork
from platform_core.engineering.common import record
from platform_core.product_identity.usecase import authorize, check_version, lock

from .expression import is_clean_text
from .refusals import R11, error, refuse

__all__ = [
    "authorize",
    "check_version",
    "clean",
    "db_guard",
    "future_start",
    "iso",
    "lock",
    "reason_of",
    "record11",
    "uuid_of",
]


def clean(value: object, *, field: str, max_len: int, min_len: int = 1) -> str:
    text = value.strip() if isinstance(value, str) else ""
    if len(text) < min_len:
        refuse(R11.REQUIRED, field=field, detail=f"at least {min_len} characters")
    if not is_clean_text(text, max_len):
        refuse(R11.INVALID, field=field, detail=f"at most {max_len} characters, no control characters")
    return text


def reason_of(value: object, *, min_len: int = 3) -> str:
    """Mandatory justification (contract ``ReasonRequest``: 3; draft and create requests: 1)."""
    return clean(value, field="reason", max_len=500, min_len=min_len)


def uuid_of(value: object, *, field: str, reason: R11 = R11.INVALID) -> uuid.UUID:
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except ValueError:
        refuse(reason, field=field)


def future_start(value: object, reason: R11) -> datetime:
    """Time zone aware and not in the past: a revision never reaches back into history."""
    if not isinstance(value, datetime) or value.tzinfo is None:
        refuse(R11.INVALID, field="effective_from", detail="a time with a time zone is required")
    if value < db_now():
        refuse(reason, field="effective_from", detail="the start time is in the past")
    return value


def iso(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat()


def record11(
    uow: UnitOfWork,
    resource: str,
    verb: str,
    past: str,
    obj: models.Model,
    payload: Mapping[str, Any],
    *,
    before: Mapping[str, Any] | None = None,
    after: Mapping[str, Any] | None = None,
    reason: str = "",
    scope: Mapping[str, Any] | None = None,
) -> None:
    """One audit row ``<resource>.<verb>`` and one event ``<resource>.<past>``."""
    record(
        uow,
        action=f"{resource}.{verb}",
        resource_type=resource,
        obj=obj,
        event=f"{resource}.{past}",
        payload=payload,
        before=before,
        after=payload if after is None else after,
        reason=reason,
        scope=scope,
    )


# guard names of 1101 / 1102 / 1104 -> refusal reason (first match wins). The engine checks all of them
# before; this table keeps a lost race or a missed case from becoming a server error.
_DB_RULES: Final[tuple[tuple[str, R11], ...]] = (
    ("ck_platform_rule_revision_published_by_other", R11.PUBLISHER_IS_AUTHOR),
    ("ck_platform_form_layout_revision_published_by_other", R11.PUBLISHER_IS_AUTHOR),
    ("ck_dynamic_field_published_by_other", R11.PUBLISHER_IS_AUTHOR),
    ("_decided_by_other", R11.APPROVER_IS_AUTHOR),
    ("ck_rule_revision_not_backdated", R11.RULE_EFFECTIVE_IN_PAST),
    ("ck_form_layout_revision_not_backdated", R11.LAYOUT_EFFECTIVE_IN_PAST),
    ("ck_rule_revision_no_cycle", R11.RULE_EXPRESSION_CYCLE),
    ("ck_rule_revision_golden_required", R11.RULE_GOLDEN_MISSING),
    ("ck_rule_revision_inputs", R11.RULE_EXPRESSION_INVALID),
    ("ck_rule_revision_expression", R11.RULE_EXPRESSION_INVALID),
    ("ck_rule_revision_variables", R11.RULE_EXPRESSION_INVALID),
    ("ck_form_layout_revision_field_published", R11.LAYOUT_FIELD_NOT_PUBLISHED),
    ("ck_form_layout_revision_hidden_required", R11.LAYOUT_REQUIRED_HIDDEN),
    ("ck_form_layout_revision_condition", R11.LAYOUT_CONDITION_INVALID),
    ("ck_form_layout_revision_scope_ready", R11.FORM_NOT_SUPPORTED),
    ("ck_form_layout_revision_fields", R11.INVALID),
    ("ck_dynamic_field_not_mandatory", R11.FIELD_MANDATORY_IN_USE),
    ("ck_dynamic_field_not_in_condition", R11.FIELD_CONDITION_IN_USE),
    ("ck_dynamic_field_retirement_published", R11.STATE_NOT_ALLOWED),
    ("uq_dynamic_field_retirement_one_pending", R11.STATE_NOT_ALLOWED),
    ("ck_dynamic_field_scope_ready", R11.FORM_NOT_SUPPORTED),
    ("ck_dynamic_field_enum", R11.FIELD_OPTIONS_INVALID),
    ("ck_dynamic_field_reference", R11.FIELD_OPTIONS_INVALID),
    ("ck_dynamic_field_value_type", R11.FIELD_VALUE_INVALID),
    ("ck_dynamic_field_value_published", R11.FIELD_NOT_EDITABLE),
    ("ck_ai_usage_ceiling", R11.AI_BUDGET_REACHED),
    ("ck_ai_request_ceiling", R11.AI_BUDGET_REACHED),
    ("ck_ai_gateway_on_budget", R11.AI_BUDGET_NOT_SET),
    ("ck_ai_usage_gateway_on", R11.AI_GATEWAY_OFF),
    ("ck_ai_request_gateway_on", R11.AI_GATEWAY_OFF),
    ("uq_ai_tool_permission_active", R11.ALREADY_EXISTS),
    ("ck_ai_tool_permission_approved_data", R11.AI_DATA_NOT_APPROVED),
    ("uq_rule_definition_key", R11.ALREADY_EXISTS),
    ("uq_rule_golden_case_no", R11.ALREADY_EXISTS),
    ("uq_form_layout_scope", R11.ALREADY_EXISTS),
)


@contextmanager
def db_guard(*, field: str = "") -> Iterator[None]:
    """Run a write in a savepoint; a refusal of a database guard becomes its refusal reason."""
    try:
        with transaction.atomic():
            yield
    except (IntegrityError, DatabaseError) as exc:
        text = str(exc)
        for token, reason in _DB_RULES:
            if token in text:
                raise error(reason, field=field, detail="refused by the database guard") from None
        raise
