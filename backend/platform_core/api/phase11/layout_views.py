"""Dynamic fields, form layouts and field values (11.4, page 42) over ``params/``.

Creating a field and editing its label stay in PHASE_01 (``/admin/dynamic-fields``); the options of an ENUM
or REFERENCE field are a sub-resource, so the existing answer does not change. A layout, a preview and a value
never open more than the module of the record and the security class of the field allow; an unknown record and
one the caller may not read give the same 404.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable, Mapping
from typing import Any, Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.errors import FieldError, NotFound, ValidationFailed
from platform_core.params import field_values, fields, layouts
from platform_core.params.service import FIELD_DEFINE
from platform_core.schema_common import SYSTEM_KEY_PATTERN

from ..phase01.common import if_match, query_pattern, query_uuid
from . import bodies as B
from .common import (
    LAYOUT_PEOPLE,
    RETIREMENT_PEOPLE,
    CostlyView,
    Phase11View,
    body11,
    key_page,
    page_of,
    plain,
    rows_of,
    value_map,
    versioned,
    with_names,
    write11,
)

_KEY: Final = re.compile(SYSTEM_KEY_PATTERN)


def _key(field_key: str) -> str:
    if not _KEY.fullmatch(field_key):
        raise NotFound()
    return field_key


# ------------------------------------------------------------------------------------------------ fields
class DynamicFieldOptionsView(Phase11View):
    required_action = fields.FIELD_READ
    write_action = FIELD_DEFINE

    def get(self, request: Request, field_key: str) -> Response:
        return versioned(fields.field_options(self.caller(), _key(field_key)))

    def patch(self, request: Request, field_key: str) -> Response:
        expected = if_match(self)
        data = body11(request, "DynamicFieldOptionsRequest")

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return fields.options_view(
                fields.set_field_options(
                    caller, _key(field_key), expected_version=expected, **data, request_id=rid
                )
            )

        return write11(self, run)


class PublishDynamicFieldView(Phase11View):
    required_action = fields.FIELD_PUBLISH

    def post(self, request: Request, field_key: str) -> Response:
        expected = if_match(self)
        reason = body11(request, "ReasonRequest")["reason"]

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return fields.view(
                fields.publish_field(
                    caller, _key(field_key), expected_version=expected, reason=reason, request_id=rid
                )
            )

        return write11(self, run)


class RetireDynamicFieldView(Phase11View):
    """The request; ``If-Match`` = the version of the field. Another person decides (DEC-135)."""

    required_action = fields.FIELD_PUBLISH

    def post(self, request: Request, field_key: str) -> Response:
        expected = if_match(self)
        reason = body11(request, "ReasonRequest")["reason"]

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return fields.retirement_view(
                fields.retire_field(
                    caller, _key(field_key), expected_version=expected, reason=reason, request_id=rid
                )
            )

        return write11(self, run, status=201)


class DynamicFieldRetirementsView(Phase11View):
    required_action = fields.FIELD_READ

    def get(self, request: Request, field_key: str) -> Response:
        caller = self.caller()
        rows = fields.retirement_rows(caller, _key(field_key))
        views = lambda page: with_names(  # noqa: E731
            caller, [fields.retirement_view(r) for r in page], *RETIREMENT_PEOPLE
        )
        return page_of(self, rows, views, "-created_at", "-id")


class _DecideRetirementView(Phase11View):
    required_action = fields.FIELD_PUBLISH
    service: Callable[..., Any]

    def post(self, request: Request, field_key: str, retirement_id: uuid.UUID) -> Response:
        expected = if_match(self)
        reason = body11(request, "ReasonRequest")["reason"]
        service = type(self).service

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            done = service(
                caller,
                _key(field_key),
                retirement_id,
                expected_version=expected,
                reason=reason,
                request_id=rid,
            )
            return fields.retirement_view(done)

        return write11(self, run)


class ApproveRetirementView(_DecideRetirementView):
    service = fields.approve_retirement


class RejectRetirementView(_DecideRetirementView):
    service = fields.reject_retirement


class WithdrawRetirementView(_DecideRetirementView):
    service = fields.withdraw_retirement


# ------------------------------------------------------------------------------------------------ layouts
class FormLayoutsView(Phase11View):
    required_action = layouts.READ
    write_action = layouts.DRAFT

    def get(self, request: Request) -> Response:
        rows = layouts.layout_rows(self.caller())
        return page_of(self, rows, rows_of(layouts.layout_view), "entity_scope")

    def post(self, request: Request) -> Response:
        data = body11(request, "FormLayoutCreateRequest")

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return layouts.layout_view(layouts.create_layout(caller, **data, request_id=rid))

        return write11(self, run, status=201)


class FormLayoutView(Phase11View):
    required_action = layouts.READ

    def get(self, request: Request, layout_id: uuid.UUID) -> Response:
        return versioned(layouts.get_layout(self.caller(), layout_id))


class FormLayoutFieldsView(Phase11View):
    required_action = layouts.READ

    def get(self, request: Request, layout_id: uuid.UUID) -> Response:
        return key_page(
            request, lambda after, n: layouts.field_page(self.caller(), layout_id, after=after, limit=n)
        )


class FormLayoutRevisionsView(Phase11View):
    required_action = layouts.READ
    write_action = layouts.DRAFT

    def get(self, request: Request, layout_id: uuid.UUID) -> Response:
        caller = self.caller()
        rows = layouts.revision_rows(caller, layout_id)
        views = lambda page: with_names(  # noqa: E731
            caller, [layouts.revision_view(r) for r in page], *LAYOUT_PEOPLE
        )
        return page_of(self, rows, views, "-revision_no")

    def post(self, request: Request, layout_id: uuid.UUID) -> Response:
        data = body11(request, "FormLayoutDraftRequest")

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return layouts.revision_view(layouts.draft_revision(caller, layout_id, **data, request_id=rid))

        return write11(self, run, status=201)


class FormLayoutRevisionView(Phase11View):
    required_action = layouts.READ
    write_action = layouts.DRAFT

    def get(self, request: Request, layout_id: uuid.UUID, revision_id: uuid.UUID) -> Response:
        caller = self.caller()
        [body] = with_names(caller, [layouts.get_revision(caller, layout_id, revision_id)], *LAYOUT_PEOPLE)
        return versioned(body)

    def patch(self, request: Request, layout_id: uuid.UUID, revision_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body11(request, "FormLayoutUpdateRequest")

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return layouts.revision_view(
                layouts.update_revision(
                    caller, layout_id, revision_id, expected_version=expected, **data, request_id=rid
                )
            )

        return write11(self, run)


class FormLayoutRevisionDiffView(Phase11View):
    required_action = layouts.READ

    def get(self, request: Request, layout_id: uuid.UUID, revision_id: uuid.UUID) -> Response:
        base = query_uuid(request, "base_revision_id")
        return plain(layouts.diff(self.caller(), layout_id, revision_id, base_revision_id=base))


class FormLayoutValidationView(Phase11View):
    required_action = layouts.READ

    def get(self, request: Request, layout_id: uuid.UUID, revision_id: uuid.UUID) -> Response:
        return plain(layouts.validation(self.caller(), layout_id, revision_id))


class PreviewFormLayoutView(CostlyView):
    """Side-effect free: no write, no event, no ``Idempotency-Key``."""

    required_action = layouts.READ
    idempotent = False

    def post(self, request: Request, layout_id: uuid.UUID, revision_id: uuid.UUID) -> Response:
        values = value_map(body11(request, "LayoutPreviewRequest")["values"])
        return plain(layouts.preview(self.caller(), layout_id, revision_id, values=values))


class SubmitFormLayoutRevisionView(Phase11View):
    required_action = layouts.DRAFT

    def post(self, request: Request, layout_id: uuid.UUID, revision_id: uuid.UUID) -> Response:
        expected = if_match(self)
        note = body11(request, "OptionalNoteRequest").get("note", "")

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return layouts.revision_view(
                layouts.submit_revision(
                    caller, layout_id, revision_id, expected_version=expected, note=note, request_id=rid
                )
            )

        return write11(self, run)


class _DecideLayoutView(Phase11View):
    service: Callable[..., Any]

    def post(self, request: Request, layout_id: uuid.UUID, revision_id: uuid.UUID) -> Response:
        expected = if_match(self)
        reason = body11(request, "ReasonRequest")["reason"]
        service = type(self).service

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return layouts.revision_view(
                service(
                    caller, layout_id, revision_id, expected_version=expected, reason=reason, request_id=rid
                )
            )

        return write11(self, run)


class ApproveFormLayoutRevisionView(_DecideLayoutView):
    required_action = layouts.APPROVE
    service = layouts.approve_revision


class RejectFormLayoutRevisionView(_DecideLayoutView):
    required_action = layouts.APPROVE
    service = layouts.reject_revision


class PublishFormLayoutRevisionView(_DecideLayoutView):
    required_action = layouts.PUBLISH
    service = layouts.publish_revision


class RollbackFormLayoutView(Phase11View):
    required_action = layouts.PUBLISH

    def post(self, request: Request, layout_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body11(request, "LayoutRollbackRequest")

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return layouts.revision_view(
                layouts.rollback_layout(caller, layout_id, expected_version=expected, **data, request_id=rid)
            )

        return write11(self, run)


# ------------------------------------------------------------------------------------------------ use
class EffectiveFormLayoutView(Phase11View):
    required_action = layouts.USE

    def get(self, request: Request) -> Response:
        scope = query_pattern(request, "entity_scope", B.ENTITY_SCOPE, 64)
        if scope is None:
            raise ValidationFailed(errors=[FieldError("entity_scope", "REQUIRED")])
        return plain(layouts.effective_layout(self.caller(), scope))


class DynamicFieldValuesView(Phase11View):
    """The answer of a write holds ids and the version only: values may be confidential (class S2) and would
    otherwise stay readable in the idempotency record after the caller lost his right to them."""

    required_action = layouts.VALUE_READ
    write_action = layouts.VALUE_UPDATE

    def get(self, request: Request, entity_scope: str, entity_id: uuid.UUID) -> Response:
        return versioned(field_values.get_values(self.caller(), entity_scope, entity_id))

    def patch(self, request: Request, entity_scope: str, entity_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body11(request, "DynamicFieldValuesUpdate")

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            done = field_values.update_values(
                caller, entity_scope, entity_id, expected_version=expected, **data, request_id=rid
            )
            return {k: done[k] for k in ("entity_scope", "entity_id", "row_version")}

        return write11(self, run, private=True)
