"""``/admin/rules`` and ``/admin/rule-simulations`` (11.4, page 47) over ``rules/registry.py`` and
``rules/simulation.py``.

Versions: a revision is changed with its own ``ETag``; a rollback names the version of the **rule**
(``getRule``), so whoever decided on an older view gets 412. A simulation is only requested here
(202); ``manage.py run_rule_simulations`` computes it.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from typing import Any, Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.rules import registry, simulation
from platform_core.rules.models import RuleGroup

from ..phase01.common import if_match, query_choice, query_uuid
from ..phase05.common import query_ts
from .common import (
    RULE_PEOPLE,
    CostlyView,
    Phase11View,
    body11,
    key_page,
    page_of,
    plain,
    rows_of,
    versioned,
    with_names,
    write11,
)

READ: Final = registry.READ
DRAFT: Final = registry.DRAFT


class RulesView(Phase11View):
    required_action = READ
    write_action = DRAFT

    def get(self, request: Request) -> Response:
        group = query_choice(request, "group", RuleGroup.values)
        return key_page(
            request, lambda after, n: registry.rule_page(self.caller(), group=group, after=after, limit=n)
        )

    def post(self, request: Request) -> Response:
        data = body11(request, "RuleCreateRequest")

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return registry.rule_view(registry.create_rule(caller, **data, request_id=rid))

        return write11(self, run, status=201)


class RuleView(Phase11View):
    required_action = READ

    def get(self, request: Request, rule_id: uuid.UUID) -> Response:
        return versioned(registry.get_rule(self.caller(), rule_id))


class EffectiveRuleView(Phase11View):
    required_action = READ

    def get(self, request: Request, rule_id: uuid.UUID) -> Response:
        at = query_ts(request, "at", required=False)
        scope = query_uuid(request, "scope_entity_id")
        caller = self.caller()
        body = registry.effective_rule(caller, rule_id, at=at, scope_entity_id=scope)
        if body["revision"] is not None:
            [body["revision"]] = with_names(caller, [body["revision"]], *RULE_PEOPLE)
        return plain(body)


class RuleRevisionsView(Phase11View):
    required_action = READ
    write_action = DRAFT

    def get(self, request: Request, rule_id: uuid.UUID) -> Response:
        caller = self.caller()
        rows = registry.revision_rows(caller, rule_id)
        views = lambda page: with_names(caller, registry.revision_views(page), *RULE_PEOPLE)  # noqa: E731
        return page_of(self, rows, views, "-revision_no")

    def post(self, request: Request, rule_id: uuid.UUID) -> Response:
        data = body11(request, "RuleRevisionDraftRequest")

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return registry.revision_view(registry.draft_revision(caller, rule_id, **data, request_id=rid))

        return write11(self, run, status=201)


class RuleRevisionView(Phase11View):
    required_action = READ
    write_action = DRAFT

    def get(self, request: Request, rule_id: uuid.UUID, revision_id: uuid.UUID) -> Response:
        caller = self.caller()
        [body] = with_names(caller, [registry.get_revision(caller, rule_id, revision_id)], *RULE_PEOPLE)
        return versioned(body)

    def patch(self, request: Request, rule_id: uuid.UUID, revision_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body11(request, "RuleRevisionUpdateRequest")

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return registry.revision_view(
                registry.update_revision(
                    caller, rule_id, revision_id, expected_version=expected, **data, request_id=rid
                )
            )

        return write11(self, run)


class RuleRevisionDiffView(Phase11View):
    required_action = READ

    def get(self, request: Request, rule_id: uuid.UUID, revision_id: uuid.UUID) -> Response:
        base = query_uuid(request, "base_revision_id")
        return plain(registry.diff(self.caller(), rule_id, revision_id, base_revision_id=base))


class RuleGoldenCasesView(Phase11View):
    """GET shows what the revision was tested with. POST adds cases (a number that exists is refused);
    PATCH also overwrites the numbers given."""

    required_action = READ
    write_action = DRAFT

    def get(self, request: Request, rule_id: uuid.UUID, revision_id: uuid.UUID) -> Response:
        rows, passes = registry.golden_case_rows(self.caller(), rule_id, revision_id)
        return page_of(self, rows, rows_of(lambda c: registry.golden_case_view(c, passes)), "case_no")

    def post(self, request: Request, rule_id: uuid.UUID, revision_id: uuid.UUID) -> Response:
        return self._save(rule_id, revision_id, replace=False, status=201)

    def patch(self, request: Request, rule_id: uuid.UUID, revision_id: uuid.UUID) -> Response:
        return self._save(rule_id, revision_id, replace=True, status=200)

    def _save(self, rule_id: uuid.UUID, revision_id: uuid.UUID, *, replace: bool, status: int) -> Response:
        expected = if_match(self)
        cases = body11(self.request, "RuleGoldenCasesRequest")["cases"]

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return registry.revision_view(
                registry.add_golden_cases(
                    caller,
                    rule_id,
                    revision_id,
                    expected_version=expected,
                    cases=cases,
                    replace=replace,
                    request_id=rid,
                )
            )

        return write11(self, run, status=status)


class SimulateRuleView(CostlyView):
    required_action = simulation.SIMULATE

    def post(self, request: Request, rule_id: uuid.UUID, revision_id: uuid.UUID) -> Response:
        expected = if_match(self)

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return simulation.view(
                simulation.request_simulation(
                    caller, rule_id, revision_id, expected_version=expected, request_id=rid
                )
            )

        return write11(self, run, status=202)


class RuleSimulationsView(Phase11View):
    required_action = simulation.SIMULATE

    def get(self, request: Request, rule_id: uuid.UUID, revision_id: uuid.UUID) -> Response:
        rows = simulation.simulation_rows(self.caller(), rule_id, revision_id)
        return page_of(self, rows, rows_of(simulation.view), "-created_at", "-id")


class RuleSimulationView(Phase11View):
    required_action = simulation.SIMULATE

    def get(self, request: Request, simulation_id: uuid.UUID) -> Response:
        return versioned(simulation.get_simulation(self.caller(), simulation_id))


class SubmitRuleRevisionView(Phase11View):
    required_action = DRAFT

    def post(self, request: Request, rule_id: uuid.UUID, revision_id: uuid.UUID) -> Response:
        expected = if_match(self)
        note = body11(request, "OptionalNoteRequest").get("note", "")

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return registry.revision_view(
                registry.submit_revision(
                    caller, rule_id, revision_id, expected_version=expected, note=note, request_id=rid
                )
            )

        return write11(self, run)


class _DecideRuleView(Phase11View):
    service: Callable[..., Any]

    def post(self, request: Request, rule_id: uuid.UUID, revision_id: uuid.UUID) -> Response:
        expected = if_match(self)
        reason = body11(request, "ReasonRequest")["reason"]
        service = type(self).service

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return registry.revision_view(
                service(
                    caller, rule_id, revision_id, expected_version=expected, reason=reason, request_id=rid
                )
            )

        return write11(self, run)


class ApproveRuleRevisionView(_DecideRuleView):
    required_action = registry.APPROVE
    service = registry.approve_revision


class RejectRuleRevisionView(_DecideRuleView):
    required_action = registry.APPROVE
    service = registry.reject_revision


class PublishRuleRevisionView(_DecideRuleView):
    required_action = registry.PUBLISH
    service = registry.publish_revision


class RollbackRuleView(Phase11View):
    required_action = registry.PUBLISH

    def post(self, request: Request, rule_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body11(request, "RuleRollbackRequest")

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return registry.revision_view(
                registry.rollback_rule(caller, rule_id, expected_version=expected, **data, request_id=rid)
            )

        return write11(self, run)
