"""Idempotent form of every HR write (PHASE_10 / 10.3), as ``costing/commands``. The names are the operation
ids of ``docs/api/phase10-planned.yaml``; ``completeTrainingRecord`` is missing there (10.4).

Pay operations differ in three ways: they emit no event, a refusal is audited, and the record hashes a keyed
fingerprint of the request instead of the request (``vault.fingerprint``). The HTTP layer must therefore use
:func:`run` for them and never hash or store the body itself. Stored answers hold no pay value.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from contextlib import nullcontext
from types import MappingProxyType
from typing import Any, Final

from django.views.decorators.debug import sensitive_variables

from platform_core.authz.policy import Caller
from platform_core.costing import rates
from platform_core.costing.p10common import today
from platform_core.costing.p10engine import Command, run_command
from platform_core.engine.idempotency import IdempotentResult

from . import pay, skills, vault, views
from .models import Certificate, SkillAssessment


def _assessment(a: SkillAssessment) -> dict[str, Any]:
    return views.assessment(a, today())


def _certificate(c: Certificate) -> dict[str, Any]:
    return views.certificate(c, today())


_PAY: Final[Mapping[str, Command]] = MappingProxyType(
    {
        "createPayChangeRequest": (pay.create_pay_request, views.pay_request_summary),
        "submitPayChangeRequest": (pay.submit_pay_request, views.pay_request_summary),
        "withdrawPayChangeRequest": (pay.withdraw_pay_request, views.pay_request_summary),
        "decidePayChangeRequest": (pay.decide_pay_request, views.pay_request_summary),
    }
)
_COMMANDS: Final[Mapping[str, Command]] = MappingProxyType(
    {
        "proposeSkillAssessment": (skills.propose_assessment, _assessment),
        "decideSkillAssessment": (skills.decide_assessment, _assessment),
        "createCertificate": (skills.create_certificate, _certificate),
        "revokeCertificate": (skills.revoke_certificate, _certificate),
        "createTrainingRecord": (skills.create_training, views.training),
        "completeTrainingRecord": (skills.complete_training, views.training),
        "createLabourRateRun": (rates.create_labour_rate_run, views.labour_rate_run),  # refuses, DEC-021
        **_PAY,
    }
)
OPERATIONS: Final = frozenset(_COMMANDS)


@sensitive_variables("body")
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
    is_pay = operation in _PAY
    audited = (
        pay.refusal_audited(caller, f"{pay.REQUEST}.write", pay.REQUEST, target, request_id)
        if is_pay
        else nullcontext()
    )
    with audited:
        return run_command(
            _COMMANDS,
            "hr",
            caller,
            key=key,
            operation=operation,
            body=body,
            target=target,
            expected_version=expected_version,
            request_id=request_id,
            require_event=not is_pay,
            seal=vault.fingerprint if is_pay else dict,
        )
