"""The assistant (11.4, page 45) over ``ai/``. Nothing here sends anything: a question is stored, its user
confirms the exact text, and ``manage.py run_ai_requests`` sends it.

* Conversations, questions and notes belong to their user; for anybody else they do not exist (404).
* The answer of a write never holds a title, question, answer or note, because it is stored for replay
  outside the encrypted tables and longer than their period. The page reads the text with GET.
* No text of a person appears in a log, an error or a URL.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from typing import Any

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.ai import budget, conversations, gateway, my_limits, proposals, tool_policy
from platform_core.ai.models import AiActionProposal, AiConversation, AiRequest
from platform_core.ai.policy import USE
from platform_core.authz.policy import Caller
from platform_core.engine.errors import AccessDenied, FieldError, MfaRequired, ValidationFailed

from ..permissions import principal_of
from ..phase01.common import if_match
from ..phase05.common import query_date, query_ts
from ..throttling import AssistantAskThrottle
from .common import AskView, AssistantView, Phase11View, body11, page_of, plain, rows_of, versioned, write11


def _conversation_ref(c: AiConversation) -> dict[str, Any]:
    return {"conversation_id": str(c.pk), "status": c.status, "row_version": c.row_version}


def _request_ref(r: AiRequest) -> dict[str, Any]:
    return {"request_id": str(r.pk), "state": r.state, "row_version": r.row_version}


# ------------------------------------------------------------------------------------------ the user
class ConversationsView(AskView):
    required_action = USE

    def get(self, request: Request) -> Response:
        rows = conversations.conversation_rows(self.caller())
        return page_of(self, rows, rows_of(conversations.conversation_view), "-created_at", "id")

    def post(self, request: Request) -> Response:
        title = body11(request, "AiConversationCreateRequest")["title"]

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return _conversation_ref(conversations.create_conversation(caller, title=title, request_id=rid))

        return write11(self, run, status=201, private=True)


class ConversationView(AssistantView):
    required_action = USE

    def get(self, request: Request, conversation_id: uuid.UUID) -> Response:
        return versioned(conversations.conversation(self.caller(), conversation_id))


class ArchiveConversationView(AssistantView):
    required_action = USE

    def post(self, request: Request, conversation_id: uuid.UUID) -> Response:
        expected = if_match(self)

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return _conversation_ref(
                conversations.archive(caller, conversation_id, expected_version=expected, request_id=rid)
            )

        return write11(self, run)


class QuestionsView(AskView):
    required_action = USE

    def get(self, request: Request, conversation_id: uuid.UUID) -> Response:
        caller = self.caller()
        rows = conversations.request_rows(caller, conversation_id)
        return page_of(self, rows, lambda page: conversations.request_views(caller, page), "created_at", "id")

    def post(self, request: Request, conversation_id: uuid.UUID) -> Response:
        question = body11(request, "AiQuestionRequest")["question"]

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return _request_ref(conversations.ask(caller, conversation_id, question=question, request_id=rid))

        return write11(self, run, status=202, private=True)


class ConfirmQuestionView(AskView):
    required_action = USE

    def post(self, request: Request, request_id: uuid.UUID) -> Response:
        expected = if_match(self)

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return _request_ref(
                conversations.confirm(caller, request_id, expected_version=expected, request_id=rid)
            )

        return write11(self, run, status=202)


class QuestionView(AssistantView):
    required_action = USE

    def get(self, request: Request, request_id: uuid.UUID) -> Response:
        return versioned(conversations.request(self.caller(), request_id))


class TraceView(AssistantView):
    required_action = USE

    def get(self, request: Request, request_id: uuid.UUID) -> Response:
        return plain(conversations.trace(self.caller(), request_id))


class CancelQuestionView(AssistantView):
    required_action = USE

    def post(self, request: Request, request_id: uuid.UUID) -> Response:
        expected = if_match(self)

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return _request_ref(
                conversations.cancel(caller, request_id, expected_version=expected, request_id=rid)
            )

        return write11(self, run)


class MyToolsView(AssistantView):
    required_action = USE

    def get(self, request: Request) -> Response:
        items = tool_policy.my_tools(self.caller())  # checks the permission first
        return plain({**gateway.user_status(), "items": items})


class MyLimitsView(AssistantView):
    """The limits of the engine, and the narrow rate of :class:`AskView` as it is configured."""

    required_action = USE

    def get(self, request: Request) -> Response:
        rate = AssistantAskThrottle()
        most, seconds = rate.parse_rate(rate.get_rate())
        sends = {"max": most, "per_seconds": seconds}
        return plain({**my_limits.mine(self.caller()), "sends": sends})


# ------------------------------------------------------------------------------------------ notes
def _note_ref(p: AiActionProposal) -> dict[str, Any]:
    return {"proposal_id": str(p.pk), "status": p.status, "row_version": p.row_version}


class CreateNoteView(AskView):
    required_action = proposals.CREATE

    def post(self, request: Request, request_id: uuid.UUID) -> Response:
        data = body11(request, "AiProposalCreateRequest")

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return _note_ref(proposals.create(caller, request_id, **data, request_id=rid))

        return write11(self, run, status=201, private=True)


class NotesView(AssistantView):
    required_action = proposals.CREATE

    def get(self, request: Request) -> Response:
        caller = self.caller()
        rows = proposals.my_rows(caller)
        return page_of(self, rows, lambda page: proposals.views(caller, page), "-created_at", "id")


class DismissNoteView(AssistantView):
    required_action = proposals.CREATE

    def post(self, request: Request, proposal_id: uuid.UUID) -> Response:
        expected = if_match(self)
        reason = body11(request, "ReasonRequest")["reason"]

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return _note_ref(
                proposals.dismiss(
                    caller, proposal_id, expected_version=expected, reason=reason, request_id=rid
                )
            )

        return write11(self, run)


# ------------------------------------------------------------------------------------------ administration
class _OwnerView(Phase11View):
    """Only the owner, and every refused attempt is audited. This is asked here, before ``run_idempotent``
    opens the unit of work that would take the audit row back."""

    def require_owner(self, caller: Caller) -> None:
        raise NotImplementedError

    def check_permissions(self, request: Request) -> None:
        refused: AccessDenied | MfaRequired | None = None
        try:
            super().check_permissions(request)
        except (AccessDenied, MfaRequired) as exc:
            refused = exc
        caller = getattr(principal_of(request), "caller", None)
        if request.method == "POST" and isinstance(caller, Caller):
            self.require_owner(caller)
        if refused is not None:
            raise refused


class GatewayView(Phase11View):
    required_action = gateway.READ

    def get(self, request: Request) -> Response:
        return versioned(gateway.status(self.caller()))


class _SwitchView(_OwnerView):
    def require_owner(self, caller: Caller) -> None:
        assert self.required_action is not None
        gateway.require_switch(caller, self.required_action, request_id=self.rid())


class EnableGatewayView(_SwitchView):
    required_action = gateway.ENABLE

    def post(self, request: Request) -> Response:
        expected = if_match(self)
        data = body11(request, "AiEnableRequest")

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return gateway.enable(
                caller,
                provider_key=data["provider_key"],
                retention_days=data["text_retention_days"],
                expected_version=expected,
                reason=data["reason"],
                request_id=rid,
            )

        return write11(self, run)


class DisableGatewayView(_SwitchView):
    """The stop: the owner and a reason. No ``If-Match``, no MFA, none of the narrow rate limits."""

    required_action = gateway.DISABLE

    def post(self, request: Request) -> Response:
        reason = body11(request, "ReasonRequest")["reason"]

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return gateway.disable(caller, reason=reason, request_id=rid)

        return write11(self, run)


class ToolCatalogueView(Phase11View):
    required_action = tool_policy.READ

    def get(self, request: Request) -> Response:
        return plain({"items": tool_policy.catalogue(self.caller())})


class ToolPermissionsView(Phase11View):
    required_action = tool_policy.READ
    write_action = tool_policy.PROPOSE

    def get(self, request: Request) -> Response:
        rows = tool_policy.permission_rows(self.caller())
        return page_of(self, rows, rows_of(tool_policy.view), "-proposed_at", "id")

    def post(self, request: Request) -> Response:
        data = body11(request, "AiToolPermissionProposal")

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return tool_policy.view(tool_policy.propose(caller, **data, request_id=rid))

        return write11(self, run, status=201)


class ToolPermissionView(Phase11View):
    required_action = tool_policy.READ

    def get(self, request: Request, tool_permission_id: uuid.UUID) -> Response:
        return versioned(tool_policy.permission(self.caller(), tool_permission_id))


class _DecideToolView(Phase11View):
    service: Callable[..., Any]

    def post(self, request: Request, tool_permission_id: uuid.UUID) -> Response:
        expected = if_match(self)
        reason = body11(request, "ReasonRequest")["reason"]
        service = type(self).service

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return tool_policy.view(
                service(caller, tool_permission_id, expected_version=expected, reason=reason, request_id=rid)
            )

        return write11(self, run)


class ApproveToolPermissionView(_DecideToolView):
    required_action = tool_policy.APPROVE
    service = tool_policy.approve


class RejectToolPermissionView(_DecideToolView):
    required_action = tool_policy.APPROVE
    service = tool_policy.reject


class RevokeToolPermissionView(_OwnerView, _DecideToolView):
    required_action = tool_policy.REVOKE
    service = tool_policy.revoke

    def require_owner(self, caller: Caller) -> None:
        tool_policy.require_revoker(caller, self.kwargs["tool_permission_id"], request_id=self.rid())


class BudgetView(Phase11View):
    required_action = budget.READ
    write_action = budget.SET

    def get(self, request: Request) -> Response:
        return versioned(budget.get_budget(self.caller()))

    def patch(self, request: Request) -> Response:
        expected = if_match(self)
        data = body11(request, "AiBudgetUpdateRequest")

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            budget.set_budget(caller, expected_version=expected, **data, request_id=rid)
            return budget.view()

        return write11(self, run)


class UsageView(Phase11View):
    required_action = budget.READ

    def get(self, request: Request) -> Response:
        first, last = query_date(request, "day_from"), query_date(request, "day_to")
        if first > last:
            raise ValidationFailed(errors=[FieldError("day_to", "INTERVAL_INVALID")])
        rows = budget.usage_query(self.caller(), day_from=first, day_to=last)
        views = lambda page: budget.usage_views(list(page))  # noqa: E731
        return page_of(self, rows, views, "-day", "provider_key", "currency")


class RequestAuditView(Phase11View):
    """Who asked, when, and how it ended. No text (DEC-137)."""

    required_action = conversations.AUDIT_READ

    def get(self, request: Request) -> Response:
        start, end = query_ts(request, "from"), query_ts(request, "to")
        assert start is not None and end is not None
        if not start < end:
            raise ValidationFailed(errors=[FieldError("to", "INTERVAL_INVALID")])
        rows = conversations.audit_query(self.caller(), from_time=start, to_time=end)
        return page_of(self, rows, conversations.audit_views, "-created_at", "id")
