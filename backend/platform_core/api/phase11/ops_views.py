"""Queues, subsystems, dead letters and job retry (11.4, page 36) over ``ops/`` and ``jobs/``.

``requestJobForceCancel`` (SEC-02) has no success: nothing in the system can stop a job by force. Every
attempt is recorded, also the one of a person without the right, so this view hands a refused permission to
the engine, which writes the audit row and answers the refusal. It must not run inside ``run_idempotent``
(the row would be rolled back with the refusal); the ``Idempotency-Key`` is demanded like everywhere, and a
repeated key is a new attempt with a new row.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict
from typing import Any, NoReturn

from django.core.exceptions import RequestDataTooBig
from rest_framework.exceptions import APIException
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.errors import AccessDenied, FieldError, MfaRequired, ValidationFailed
from platform_core.jobs import retry
from platform_core.jobs import service as jobs
from platform_core.models import OutboxEvent
from platform_core.ops import dead_letters, health
from platform_core.schema_common import SYSTEM_KEY_PATTERN

from ..permissions import principal_of
from ..phase01 import serializers as S1
from ..phase01.common import if_match, query_pattern
from ..phase05.common import query_ts
from .common import CostlyView, Phase11View, body11, page_of, plain, rows_of, write11


class SubsystemHealthView(CostlyView):
    required_action = health.HEALTH_READ

    def get(self, request: Request) -> Response:
        return plain(health.subsystem_health(self.caller()))


class HealthHistoryView(Phase11View):
    required_action = health.HEALTH_READ

    def get(self, request: Request) -> Response:
        start, end = query_ts(request, "from"), query_ts(request, "to")
        assert start is not None and end is not None
        if not start < end:
            raise ValidationFailed(errors=[FieldError("to", "INTERVAL_INVALID")])
        key = query_pattern(request, "subsystem_key", SYSTEM_KEY_PATTERN, 64)
        rows = health.health_samples(self.caller(), subsystem_key=key, from_time=start, to_time=end)
        return page_of(self, rows, rows_of(health.sample_view), "-sampled_at", "-id")


class QueuesView(Phase11View):
    required_action = health.QUEUE_READ

    def get(self, request: Request) -> Response:
        return plain({"items": health.queues(self.caller())})


class QueueView(Phase11View):
    required_action = health.QUEUE_READ

    def get(self, request: Request, queue_key: str) -> Response:
        return plain(health.queue(self.caller(), queue_key))


def _letter(x: dead_letters.DeadLetter) -> dict[str, Any]:
    return {**asdict(x.row), "row_version": x.row_version}


def _letter_rows(rows: Sequence[OutboxEvent]) -> list[dict[str, Any]]:
    return [_letter(x) for x in dead_letters.letters(rows)]


class DeadLettersView(Phase11View):
    required_action = dead_letters.READ

    def get(self, request: Request) -> Response:
        return page_of(self, dead_letters.dead_letter_rows(self.caller()), _letter_rows, "id")


class _MoveDeadLetterView(Phase11View):
    service: Callable[..., dead_letters.DeadLetter]

    def post(self, request: Request, event_id: uuid.UUID) -> Response:
        expected = if_match(self)
        reason = body11(request, "ReasonRequest")["reason"]
        service = type(self).service

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return _letter(
                service(caller, event_id, expected_version=expected, reason=reason, request_id=rid)
            )

        return write11(self, run)


class ReplayDeadLetterView(_MoveDeadLetterView):
    required_action = dead_letters.PERMISSION["replay"]
    service = dead_letters.replay


class DiscardDeadLetterView(_MoveDeadLetterView):
    required_action = dead_letters.PERMISSION["discard"]
    service = dead_letters.discard


class RetryJobView(Phase11View):
    """The answer is the new run; the failed one stays as it is."""

    required_action = retry.RETRY

    def post(self, request: Request, job_id: uuid.UUID) -> Response:
        expected = if_match(self)
        reason = body11(request, "ReasonRequest")["reason"]

        def run(caller: Caller, rid: uuid.UUID) -> Mapping[str, Any]:
            return S1.job(
                retry.retry_job(caller, job_id, expected_version=expected, reason=reason, request_id=rid)
            )

        return write11(self, run)


class RequestJobForceCancelView(CostlyView):
    """Module docstring. Never answers 2xx."""

    required_action = jobs.FORCE_CANCEL

    def check_permissions(self, request: Request) -> None:
        try:
            super().check_permissions(request)
        except (AccessDenied, MfaRequired):
            caller = getattr(principal_of(request), "caller", None)
            if request.method == "POST" and isinstance(caller, Caller):
                self._refuse(caller, None)
            raise

    def post(self, request: Request, job_id: uuid.UUID) -> Response:
        self._refuse(self.caller(), if_match(self))

    def _refuse(self, caller: Caller, expected: int | None) -> NoReturn:
        jobs.force_kill(
            caller,
            self.kwargs["job_id"],
            reason=self._reason(),
            expected_version=expected,
            request_id=self.rid(),
        )

    def _reason(self) -> str:
        """As typed; the engine keeps what it can and refuses the rest. A wrong body, also one above the size
        limit, is an attempt too."""
        try:
            data = self.request.data
        except (APIException, ValidationFailed, RequestDataTooBig, RecursionError):
            return ""
        reason = data.get("reason") if isinstance(data, dict) else None
        return reason if isinstance(reason, str) else ""
