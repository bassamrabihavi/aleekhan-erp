"""``/planning/capacity...``, ``/planning/capacity-scenarios``, ``/planning/resource-transfers``,
``/planning/estimates`` and ``/planning/scenario-runs`` (PHASE_05 / 05.4, pages 27 / 31) over the 05.3 engine.

* Available capacity = APPROVED calendars only, minus planned absences / downtimes, per line / roster entry /
  machine and local date; an unknown day is ``null`` (never 0) and is reported as a problem.
* A scenario run is an asynchronous ``capacity_solve`` job: ``startScenarioRun`` answers **202** with the
  QUEUED run (the HTTP ``Idempotency-Key`` is the engine's run key); ``manage.py run_capacity_solves`` (the
  worker; no Celery before ADR D4 is wired) executes the queue and fails stale runs. A time limit is never
  reported as optimal (TC14); WHAT_IF output never becomes a commitment.
* Approve (``planning.scenario.approve``, fresh MFA, never the scenario creator) needs every WARNING / SOFT
  violation code of the run acknowledged; apply (``planning.schedule.apply``, fresh MFA) writes the COMMITTED
  schedule - TENTATIVE only until the firm-commit rule set is approved (DEC-085 (a), DEC-013 PROVISIONAL).
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.planning import apply as apply_mod
from platform_core.planning import runs, scenarios
from platform_core.planning.capacity import CAPACITY_READ, compute_available
from platform_core.planning.models import (
    CapacityScenario,
    ConstraintViolation,
    PlanningEstimate,
    ResourceAllocation,
    ResourceTransfer,
    ScenarioKind,
    ScenarioRun,
    Severity,
)
from platform_core.planning.read_models import run_impact
from platform_core.resources.models import LineInstance

from ..phase01.common import NO_STORE, body_of, etag_response, if_match, query_choice, query_uuid
from ..phase02.common import object_or_404, scoped
from ..phase03.common import http_key, paginate_batch, stored, write
from . import serializers as S
from .common import (
    NEWEST,
    Phase05View,
    check_version,
    line_filter,
    locked_version,
    query_date,
    require_line,
    uuids,
)

SC_READ: Final = runs.SC_READ
SC_MANAGE: Final = runs.SC_MANAGE
SC_APPROVE: Final = runs.SC_APPROVE
TR_APPROVE: Final = scenarios.TRANSFER_APPROVE
EST_APPROVE: Final = scenarios.ESTIMATE_APPROVE
APPLY: Final = apply_mod.APPLY
NO_CALENDAR_FA: Final = "برای این روزها تقویم تأییدشده وجود ندارد؛ ظرفیت نامعلوم است (صفر فرض نمی‌شود)."
WORKFORCE_READ: Final = "resource.workforce.read"
PERSONS_HIDDEN_FA: Final = (
    "ظرفیت روزانهٔ هر نفر فقط برای دارندگان مجوز مشاهدهٔ نفرات نمایش داده می‌شود؛ جمع ظرفیت خطوط برقرار است."
)


# =============================================================================================== capacity
class AvailableCapacityView(Phase05View):
    required_action = CAPACITY_READ

    def get(self, request: Request) -> Response:
        first, last = query_date(request, "first_day"), query_date(request, "last_day")
        line_id = query_uuid(request, "line_id")
        if line_id is not None:
            require_line(self, line_id)
        out = compute_available(first_day=first, last_day=last, line_id=line_id)
        visible = {
            str(x)
            for x in LineInstance.objects.filter(line_filter(self, "org_unit_id")).values_list(
                "pk", flat=True
            )
        }
        lines = [x for x in out["lines"] if x["line_id"] in visible]
        # REV-0538 (05.7, least privilege): per-person daily minutes (net of planned absences) are roster
        # data - only for the lines on which the caller holds ``resource.workforce.read`` (matrix v5.0:
        # never management_viewer / maintenance_officer); the line / machine totals stay visible.
        roster_lines = {
            str(x)
            for x in LineInstance.objects.filter(
                line_filter(self, "org_unit_id", WORKFORCE_READ)
            ).values_list("pk", flat=True)
        }
        persons = [x for x in out["persons"] if x["line_id"] in visible and x["line_id"] in roster_lines]
        hidden = sum(
            1 for x in out["persons"] if x["line_id"] in visible and x["line_id"] not in roster_lines
        )
        machines = [x for x in out["machines"] if x["line_id"] in visible]
        problems = [
            S.check_problem(
                "NO_APPROVED_CALENDAR",
                NO_CALENDAR_FA,
                severity="WARNING",
                ref_kind="line",
                ref_id=x["line_id"],
            )
            for x in lines
            if any(d["minutes"] is None for d in x["days"])
        ]
        if hidden:
            problems.append(S.check_problem("PERSONS_NOT_VISIBLE", PERSONS_HIDDEN_FA, severity="WARNING"))
        body = {
            "first_day": out["first_day"],
            "last_day": out["last_day"],
            "basis": out["basis"],
            "lines": lines,
            "persons": persons,
            "machines": machines,
            "problems": problems,
        }
        return Response(body, headers=NO_STORE)


# =============================================================================================== scenarios
class ScenariosView(Phase05View):
    required_action = SC_READ
    write_action = SC_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, CapacityScenario.objects.all())
        kind = query_choice(request, "kind", ScenarioKind.values)
        if kind:
            qs = qs.filter(kind=kind)
        status = query_choice(request, "status", ("DRAFT", "ARCHIVED"))
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.scenarios, ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "CapacityScenarioCreateRequest")
        scope = data["demand_scope"]
        order_lines = uuids(scope.get("order_line_ids"), "demand_scope.order_line_ids")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            sc = scenarios.create_scenario(
                caller,
                code=data["code"],
                title_fa=data["title_fa"],
                kind=data["kind"],
                horizon_from=data["horizon_from"],
                horizon_to=data["horizon_to"],
                program_version_id=scope.get("program_version_id"),
                request_id=rid,
            )
            if order_lines:
                sc = scenarios.set_scenario_scope(
                    caller, sc.pk, expected_version=sc.row_version, order_line_ids=order_lines, request_id=rid
                )
            return stored(201, S.scenario(sc), sc.row_version)

        return write(self, run)


class ScenarioView(Phase05View):
    required_action = SC_READ
    write_action = SC_MANAGE

    def get(self, request: Request, scenario_id: uuid.UUID) -> Response:
        sc = object_or_404(self, CapacityScenario.objects.all(), scenario_id)
        return etag_response(S.scenario(sc), sc.row_version)

    def patch(self, request: Request, scenario_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "CapacityScenarioUpdateRequest")
        order_lines = uuids(data["order_line_ids"], "order_line_ids") if "order_line_ids" in data else None

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            version = expected
            sc = None
            if order_lines is not None:
                sc = scenarios.set_scenario_scope(
                    caller, scenario_id, expected_version=version, order_line_ids=order_lines, request_id=rid
                )
                version = sc.row_version
            if data.get("status") == "ARCHIVED":
                sc = scenarios.archive_scenario(caller, scenario_id, expected_version=version, request_id=rid)
            if sc is None:  # an empty patch: nothing to change, the version is still checked
                check_version(locked_version(CapacityScenario, scenario_id), expected)
                sc = CapacityScenario.objects.get(pk=scenario_id)
                uow.audit(
                    action="planning.capacity_scenario.update_same",
                    resource_type=scenarios.SC_RES,
                    resource_id=str(scenario_id),
                    scope={"effect": "none"},
                )
            return stored(200, S.scenario(sc), sc.row_version)

        return write(self, run)


# =============================================================================================== transfers
class TransfersView(Phase05View):
    required_action = SC_READ
    write_action = SC_MANAGE

    def get(self, request: Request, scenario_id: uuid.UUID) -> Response:
        object_or_404(self, CapacityScenario.objects.all(), scenario_id)
        qs = ResourceTransfer.objects.filter(scenario_id=scenario_id)
        return paginate_batch(request, self, qs, S.transfers, ordering=NEWEST)

    def post(self, request: Request, scenario_id: uuid.UUID) -> Response:
        data = body_of(request, "ResourceTransferCreateRequest")
        members = uuids(data.get("member_ids"), "member_ids")
        machines = uuids(data.get("machine_ids"), "machine_ids")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            t = scenarios.propose_resource_transfer(
                caller,
                scenario_id,
                from_line_id=data["from_line_id"],
                to_line_id=data["to_line_id"],
                start_at=data["start_at"],
                end_at=data["end_at"],
                reason=data["reason"],
                member_ids=members,
                machine_ids=machines,
                request_id=rid,
            )
            return stored(201, S.transfer(t), t.row_version)

        return write(self, run)


class RemoveTransferView(Phase05View):
    required_action = SC_MANAGE

    def post(self, request: Request, transfer_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ReasonRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            t = scenarios.remove_resource_transfer(
                caller, transfer_id, expected_version=expected, reason=data["reason"], request_id=rid
            )
            return stored(200, S.transfer(t), t.row_version)

        return write(self, run)


def _decision(
    approve: bool, action: str, kind: str, decide: Any, serialize: Any, param: str
) -> type[Phase05View]:
    class _View(Phase05View):
        required_action = action

        def post(self, request: Request, **kwargs: uuid.UUID) -> Response:
            pk = kwargs[param]
            expected = if_match(self)
            data = body_of(request, "OptionalNoteRequest" if approve else "ReasonRequest")

            def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
                obj = decide(
                    caller,
                    pk,
                    approve=approve,
                    expected_version=expected,
                    reason=data.get("note", "") if approve else data["reason"],
                    request_id=rid,
                )
                return stored(200, serialize(obj), obj.row_version)

            return write(self, run)

    _View.__name__ = _View.__qualname__ = ("Approve" if approve else "Reject") + kind + "View"
    return _View


ApproveTransferView = _decision(
    True, TR_APPROVE, "Transfer", scenarios.decide_resource_transfer, S.transfer, "transfer_id"
)
RejectTransferView = _decision(
    False, TR_APPROVE, "Transfer", scenarios.decide_resource_transfer, S.transfer, "transfer_id"
)


# =============================================================================================== estimates
class EstimatesView(Phase05View):
    required_action = SC_READ
    write_action = SC_MANAGE

    def get(self, request: Request, scenario_id: uuid.UUID) -> Response:
        object_or_404(self, CapacityScenario.objects.all(), scenario_id)
        qs = PlanningEstimate.objects.filter(scenario_id=scenario_id)
        return paginate_batch(request, self, qs, S.rows_of(S.estimate), ordering=NEWEST)

    def post(self, request: Request, scenario_id: uuid.UUID) -> Response:
        data = body_of(request, "PlanningEstimateCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            e = scenarios.create_planning_estimate(
                caller,
                scenario_id,
                opc_operation_id=data["opc_operation_id"],
                style_revision_id=data["style_revision_id"],
                confidence=data["confidence"],
                basis_text=data["basis_text"],
                durations=dict(data["durations"]),
                request_id=rid,
            )
            return stored(201, S.estimate(e), e.row_version)

        return write(self, run)


ApproveEstimateView = _decision(
    True, EST_APPROVE, "Estimate", scenarios.decide_planning_estimate, S.estimate, "estimate_id"
)
RejectEstimateView = _decision(
    False, EST_APPROVE, "Estimate", scenarios.decide_planning_estimate, S.estimate, "estimate_id"
)


# =============================================================================================== runs
class RunsView(Phase05View):
    required_action = SC_READ
    write_action = SC_MANAGE

    def get(self, request: Request, scenario_id: uuid.UUID) -> Response:
        object_or_404(self, CapacityScenario.objects.all(), scenario_id)
        qs = ScenarioRun.objects.filter(scenario_id=scenario_id)
        return paginate_batch(request, self, qs, S.rows_of(S.run), ordering=("-queued_at", "-id"))

    def post(self, request: Request, scenario_id: uuid.UUID) -> Response:
        """202: the run is QUEUED (job ``capacity_solve``); poll ``getScenarioRun``."""
        expected = if_match(self)
        data = body_of(request, "ScenarioRunStartRequest")
        key = http_key(self)

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            check_version(locked_version(CapacityScenario, scenario_id), expected)
            r, _created = runs.start_scenario_run(
                caller,
                scenario_id,
                idempotency_key=key,
                time_limit_seconds=data.get("time_limit_seconds"),
                request_id=rid,
            )
            return stored(202, S.run(r), r.row_version)

        return write(self, run)


class RunView(Phase05View):
    required_action = SC_READ

    def get(self, request: Request, run_id: uuid.UUID) -> Response:
        r = object_or_404(self, ScenarioRun.objects.all(), run_id)
        return etag_response(S.run(r), r.row_version)


class CancelRunView(Phase05View):
    required_action = SC_MANAGE

    def post(self, request: Request, run_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ReasonRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            r = runs.cancel_scenario_run(
                caller, run_id, reason=data["reason"], expected_version=expected, request_id=rid
            )
            return stored(200, S.run(r), r.row_version)

        return write(self, run)


class RunAllocationsView(Phase05View):
    required_action = SC_READ

    def get(self, request: Request, run_id: uuid.UUID) -> Response:
        object_or_404(self, ScenarioRun.objects.all(), run_id)
        qs = ResourceAllocation.objects.filter(run_id=run_id)
        line_id = query_uuid(request, "line_id")
        if line_id is not None:
            qs = qs.filter(line_id=line_id)
        resource_id = query_uuid(request, "resource_id")
        if resource_id is not None:
            qs = qs.filter(resource_id=resource_id)
        return paginate_batch(request, self, qs, S.allocations, ordering=("start_at", "id"))


class RunViolationsView(Phase05View):
    required_action = SC_READ

    def get(self, request: Request, run_id: uuid.UUID) -> Response:
        object_or_404(self, ScenarioRun.objects.all(), run_id)
        qs = ConstraintViolation.objects.filter(run_id=run_id)
        severity = query_choice(request, "severity", Severity.values)
        if severity:
            qs = qs.filter(severity=severity)
        return paginate_batch(request, self, qs, S.rows_of(S.violation), ordering=("code", "id"))


class RunImpactView(Phase05View):
    required_action = SC_READ

    def get(self, request: Request, run_id: uuid.UUID) -> Response:
        r = object_or_404(self, ScenarioRun.objects.all(), run_id)
        return etag_response(run_impact(r), r.row_version)


class ApproveRunView(Phase05View):
    required_action = SC_APPROVE

    def post(self, request: Request, run_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "RunApproveRequest")
        acked = set(data.get("acknowledged_warning_codes") or [])

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            warn = set(
                ConstraintViolation.objects.filter(
                    run_id=run_id, severity__in=(Severity.WARNING, Severity.SOFT)
                ).values_list("code", flat=True)
            )
            r = runs.decide_scenario_run(
                caller,
                run_id,
                approve=True,
                expected_version=expected,
                reason=data.get("note", ""),
                acknowledge_warnings=bool(warn) and warn <= acked,
                request_id=rid,
            )
            return stored(200, S.run(r), r.row_version)

        return write(self, run)


class RejectRunView(Phase05View):
    required_action = SC_APPROVE

    def post(self, request: Request, run_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ReasonRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            r = runs.decide_scenario_run(
                caller,
                run_id,
                approve=False,
                expected_version=expected,
                reason=data["reason"],
                request_id=rid,
            )
            return stored(200, S.run(r), r.row_version)

        return write(self, run)


class ApplyRunView(Phase05View):
    required_action = APPLY

    def post(self, request: Request, run_id: uuid.UUID) -> Response:
        expected = if_match(self)

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            v = apply_mod.apply_scenario_run(caller, run_id, expected_version=expected, request_id=rid)
            return stored(200, S.schedule_version(v), v.row_version)

        return write(self, run)
