"""Idempotent form of every HR write (PHASE_10 / 10.3), as ``costing/commands``. The names are the operation
ids of ``docs/api/phase10-planned.yaml``.

Pay operations differ in four ways: they emit no event, a refusal is audited, a decision also asks whether the
caller may know the request before anything is stored, and the record hashes a keyed fingerprint of the
request instead of the request (``vault.fingerprints``). The HTTP layer (``api/phase10``) therefore uses
:func:`run` for them and never hashes or stores the body itself. Stored answers hold no pay value.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Any, Final

from django.views.decorators.debug import sensitive_variables

from platform_core.authz.policy import Caller
from platform_core.costing.p10common import today
from platform_core.costing.p10engine import Command, run_command
from platform_core.engine.idempotency import IdempotentResult

from . import labour_runs, pay, pay_cancel, skills, vault, views
from .models import Certificate, SkillAssessment


def _assessment(a: SkillAssessment) -> dict[str, Any]:
    return views.assessment(a, today())


def _certificate(c: Certificate) -> dict[str, Any]:
    return views.certificate(c, today())


_PAY: Final[Mapping[str, Command]] = MappingProxyType(
    {
        "createPayChangeRequest": (pay.create_pay_request, views.pay_request_summary, pay.CREATE),
        "submitPayChangeRequest": (pay.submit_pay_request, views.pay_request_summary, pay.CREATE),
        "withdrawPayChangeRequest": (pay.withdraw_pay_request, views.pay_request_summary, pay.CREATE),
        "decidePayChangeRequest": (pay.decide_pay_request, views.pay_request_summary, pay.DECIDE),
        "requestPayChangeCancellation": (
            pay_cancel.request_cancellation,
            views.pay_request_summary,
            pay.CREATE,
        ),
        "decidePayChangeCancellation": (
            pay_cancel.decide_cancellation,
            views.pay_request_summary,
            pay.DECIDE,
        ),
    }
)
_COMMANDS: Final[Mapping[str, Command]] = MappingProxyType(
    {
        "proposeSkillAssessment": (skills.propose_assessment, _assessment, skills.MANAGE),
        "decideSkillAssessment": (skills.decide_assessment, _assessment, skills.APPROVE),
        "createCertificate": (skills.create_certificate, _certificate, skills.MANAGE),
        "revokeCertificate": (skills.revoke_certificate, _certificate, skills.APPROVE),
        "createTrainingRecord": (skills.create_training, views.training, skills.MANAGE),
        "completeTrainingRecord": (skills.complete_training, views.training, skills.MANAGE),
        "createLabourRateRun": (labour_runs.create_labour_rate_run, views.labour_rate_run, labour_runs.RUN),
        **_PAY,
    }
)
_DECISIONS: Final = frozenset({"decidePayChangeRequest", "decidePayChangeCancellation"})
OPERATIONS: Final = frozenset(_COMMANDS)


def uuid_text(value: Any) -> str | None:
    try:
        return str(uuid.UUID(str(value)))
    except ValueError:
        return None


@sensitive_variables("body", "send")
def run(
    caller: Caller,
    *,
    key: uuid.UUID | None,
    operation: str,
    body: Mapping[str, Any],
    target: uuid.UUID | None = None,
    expected_version: int | None = None,
    request_id: uuid.UUID | None = None,
) -> IdempotentResult:
    """Arguments as ``costing.commands.run``."""
    send: dict[str, Any] = {
        "key": key,
        "operation": operation,
        "body": body,
        "target": target,
        "expected_version": expected_version,
        "request_id": request_id,
    }
    if operation not in _PAY:
        early = labour_runs.prepare_labour_rate_run if operation == "createLabourRateRun" else None
        return run_command(_COMMANDS, "hr", caller, **send, prepare=early)

    def seal(typed: Mapping[str, Any]) -> Sequence[str]:
        return vault.fingerprints(typed, actor_id=caller.user_id, key=key)

    def known() -> None:
        if operation in _DECISIONS and target is not None:
            pay.check_decider(caller, target, cancellation=operation == "decidePayChangeCancellation")

    about = uuid_text(body.get("member_id"))
    with pay.refusal_audited(
        caller, f"{pay.REQUEST}.write", pay.REQUEST, target, request_id, member_id=about
    ) as refused:
        return run_command(
            _COMMANDS, "hr", caller, **send, require_event=False, seal=seal, guard=known, refused=refused
        )
