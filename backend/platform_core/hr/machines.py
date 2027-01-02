"""State machines of the HR engine = the ``LIFECYCLES`` edges of migration 1002 and the one of 1012
(asserted by the pure tests)."""

from __future__ import annotations

from typing import Final

from platform_core.engine.state import StateMachine
from platform_core.warehouse.machines import _machine

EDGES: Final[dict[str, tuple[str, ...]]] = {
    "hr_skill_assessment": (
        ">PROPOSED",
        "PROPOSED>APPROVED",
        "PROPOSED>REJECTED",
        "APPROVED>SUPERSEDED",
    ),
    "hr_certificate": (">VALID", "VALID>EXPIRED", "VALID>REVOKED"),
    "hr_training_record": (
        ">IN_PROGRESS",
        ">PASSED",
        ">NOT_PASSED",
        "IN_PROGRESS>PASSED",
        "IN_PROGRESS>NOT_PASSED",
    ),
    "hr_pay_change_request": (
        ">DRAFT",
        "DRAFT>PERFORMANCE_REVIEW",
        "DRAFT>WITHDRAWN",
        "PERFORMANCE_REVIEW>HR_REVIEW",
        "HR_REVIEW>MANAGEMENT_APPROVAL",
        "MANAGEMENT_APPROVAL>APPROVED",
        "APPROVED>EFFECTIVE",
        "PERFORMANCE_REVIEW>REJECTED",
        "HR_REVIEW>REJECTED",
        "MANAGEMENT_APPROVAL>REJECTED",
        "APPROVED>CANCELLED",  # 1012, P10-D11
    ),
}
ASSESSMENT: Final[StateMachine] = _machine("hr_skill_assessment", EDGES["hr_skill_assessment"])
CERTIFICATE: Final[StateMachine] = _machine("hr_certificate", EDGES["hr_certificate"])
TRAINING: Final[StateMachine] = _machine("hr_training_record", EDGES["hr_training_record"])
PAY: Final[StateMachine] = _machine("hr_pay_change_request", EDGES["hr_pay_change_request"])
