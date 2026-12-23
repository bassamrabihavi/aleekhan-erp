"""Commands whose rule the employer has not decided. They check the permission, so that nobody learns more
than he may, and then answer 409 ``RULE_NOT_APPROVED`` with the number of the decision. They write nothing."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any, Final, NoReturn

from platform_core.authz.policy import Caller

from .p7common import has_action, undecided

#: command -> (permission, open decision)
WAITING: Final[Mapping[str, tuple[str, str]]] = MappingProxyType(
    {
        "startProductionDowntime": ("production.downtime.record", "DEC-119"),
        "resolveProductionDowntime": ("production.downtime.record", "DEC-119"),
        "cancelProductionDowntime": ("production.downtime.record", "DEC-119"),
        "approveReasonCode": ("production.reason_code.approve", "DEC-119"),
        "recordShiftPresence": ("production.shift.manage", "DEC-120"),
        "getOperatorPerformance": ("production.performance.read", "DEC-120"),
        "getPublicLineBoard": ("production.public_board.read", "DEC-121"),
        "acceptIssuedMaterial": ("production.material.accept", "DEC-122"),
        "requestMaterialReturn": ("production.material.accept", "DEC-122"),
        "cancelMaterialReturnRequest": ("production.material.accept", "DEC-122"),
        "recordMaterialConsumption": ("production.material.consume", "DEC-122"),
        "openMaintenanceOrder": ("maintenance.order.manage", "DEC-124"),
        "registerMeasuringInstrument": ("maintenance.instrument.manage", "DEC-124"),
        "recordCalibration": ("maintenance.instrument.manage", "DEC-124"),
        "issueBundleLabel": ("production.label.issue", "DEC-018"),
        "lookUpBundleLabel": ("production.activity.read", "DEC-018"),
        "registerTerminalDevice": ("production.terminal_device.manage", "DEC-018"),
        "revokeTerminalDevice": ("production.terminal_device.manage", "DEC-018"),
    }
)


def not_decided_yet(caller: Caller, command: str, **_: Any) -> NoReturn:
    """403 without the permission. Some of these permissions are held by nobody until the decision."""
    permission, decision = WAITING[command]
    has_action(caller, permission)
    undecided(decision)
