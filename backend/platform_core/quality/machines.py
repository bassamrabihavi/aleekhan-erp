"""State machines of the PHASE_08 engine (08.3) = the ``LIFECYCLES`` edges of the 08.2 guard migration
(asserted by ``test_phase08_engine_pure.py``); the database enforces the same edges underneath."""

from __future__ import annotations

from typing import Final

from platform_core.engine.state import StateMachine


def _machine(name: str, **edges: str) -> StateMachine:
    transitions = {src: frozenset(dsts.split()) for src, dsts in edges.items()}
    states = frozenset(transitions).union(*transitions.values())
    return StateMachine(name, states, transitions)


GRADE: Final = _machine("quality_grade", PROPOSED="APPROVED", APPROVED="RETIRED")
DEFECT: Final = _machine("quality_defect", PROPOSED="APPROVED", APPROVED="RETIRED")
_REVISION: Final = {"DRAFT": "IN_REVIEW", "IN_REVIEW": "APPROVED REJECTED", "APPROVED": "SUPERSEDED RETIRED"}
SPEC_REVISION: Final = _machine("quality_spec_revision", **_REVISION)
SAMPLE_REVISION: Final = _machine("quality_sample_plan_revision", **_REVISION)
DEFECT_REPORT: Final = _machine("quality_defect_report", REPORTED="LINKED_TO_NCR DISMISSED")
NCR: Final = _machine(
    "quality_ncr",
    OPEN="CONTAINED",
    CONTAINED="INVESTIGATED",
    INVESTIGATED="ACTION_APPROVED",
    ACTION_APPROVED="INVESTIGATED VERIFIED",
    VERIFIED="CLOSED",
)
CAPA: Final = _machine(
    "quality_capa_action",
    PLANNED="APPROVED CANCELLED",
    APPROVED="DONE CANCELLED",
    DONE="EFFECTIVE NOT_EFFECTIVE",
)
PERMIT: Final = _machine(
    "quality_deviation_permit",
    DRAFT="SUBMITTED",
    SUBMITTED="APPROVED REJECTED",
    APPROVED="EXPIRED REVOKED",
)
INSPECTION: Final = _machine("quality_inspection", DRAFT="SUBMITTED CANCELLED", SUBMITTED="DECIDED CANCELLED")
# 0807: a submitted inspection of a lot is decided, never cancelled
LOT_INSPECTION: Final = _machine("quality_lot_inspection", DRAFT="SUBMITTED CANCELLED", SUBMITTED="DECIDED")
RELEASE: Final = _machine("quality_release_record", ACTIVE="ON_HOLD WITHDRAWN", ON_HOLD="ACTIVE WITHDRAWN")
HOLD: Final = _machine("quality_product_hold", ACTIVE="RELEASED RECORD_WITHDRAWN")
RETURN: Final = _machine(
    "quality_return_reinspection", REQUESTED="IN_INSPECTION", IN_INSPECTION="REQUESTED DECIDED"
)
BLOCKED: Final = _machine("quality_blocked_goods_disposition", OPEN="ISSUED ENDED")
ALL: Final = (GRADE, DEFECT, SPEC_REVISION, SAMPLE_REVISION, DEFECT_REPORT, NCR, CAPA, PERMIT)
PRODUCT: Final = (INSPECTION, RELEASE, HOLD, RETURN, BLOCKED)
LOT: Final = (LOT_INSPECTION,)
INITIAL: Final = {
    "quality_grade": "PROPOSED",
    "quality_defect": "PROPOSED",
    "quality_spec_revision": "DRAFT",
    "quality_sample_plan_revision": "DRAFT",
    "quality_defect_report": "REPORTED",
    "quality_ncr": "OPEN",
    "quality_capa_action": "PLANNED",
    "quality_deviation_permit": "DRAFT",
    "quality_inspection": "DRAFT",
    "quality_lot_inspection": "DRAFT",
    "quality_release_record": "ACTIVE",
    "quality_product_hold": "ACTIVE",
    "quality_return_reinspection": "REQUESTED",
    "quality_blocked_goods_disposition": "OPEN",
}
