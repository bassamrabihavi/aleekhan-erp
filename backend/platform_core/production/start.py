"""What stops a start (discovery 8.1): ``startOperation``, ``startReworkActivity``, ``resumeActivity`` and the
replay of an offline RESUME. A piece Quality holds (QC_HELD) stops nothing but itself (DEC-150 (a)): it is
never among ``units_waiting``. A pure function over facts the service has read; every fact must be given,
and a fact that could not be read (``None`` / UNKNOWN) blocks like a bad one."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum

from .policy import Policy
from .refusals import R7
from .status import OrderState


class Hold(StrEnum):
    """Answer of ``quality_hold_state`` (PHASE_08)."""

    CLEAR = "CLEAR"
    ON_HOLD = "ON_HOLD"
    UNKNOWN = "UNKNOWN"


class Skill(StrEnum):
    NOT_REQUIRED = "NOT_REQUIRED"  # the operation asks for no skill
    VALID = "VALID"
    NO_RECORD = "NO_RECORD"
    EXPIRED = "EXPIRED"
    REVOKED = "REVOKED"
    LEARNER = "LEARNER"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class StartFacts:
    """``None`` = could not be read. Collections are empty when the operation needs none of them."""

    order_state: OrderState
    returned_goods: bool  # RETURNED_GOODS batch: no material, no predecessor, its order may be CLOSED
    serial_live: bool | None  # its customer order line was not cancelled
    package_released: bool | None
    units_waiting: int | None  # units the operation (or the rework order) may still take
    tools_ready: Collection[bool | None]
    machine_up: bool | None  # True when the operation needs no machine
    batch_hold: Hold
    lot_holds: Collection[Hold]
    material_accepted: bool | None
    delivery_uncounted: bool  # a later delivery waits for its count; the work goes on without it
    transfer_received: bool | None  # True when there was no handover between lines
    skill: Skill
    plan_committed: bool | None


@dataclass(frozen=True)
class StartCheck:
    blockers: tuple[R7, ...]  # nobody overrides them
    warnings: tuple[R7, ...]  # the supervisor confirms with a reason

    @property
    def allowed(self) -> bool:
        return not self.blockers


def start_check(f: StartFacts, policy: Policy) -> StartCheck:
    """Every blocker at once, in a fixed order. ``policy`` must hold DEC-116 (409 otherwise). APPROVED is
    (a): no skill record stops, no committed plan warns."""
    policy.require("DEC-116")
    out: list[R7] = []

    def stop(reason: R7, when: bool) -> None:
        if when and reason not in out:
            out.append(reason)

    running = f.order_state in (OrderState.RELEASED, OrderState.IN_PROGRESS)
    stop(R7.WORK_ORDER_ON_HOLD, f.order_state == OrderState.ON_HOLD)
    stop(R7.WORK_ORDER_CLOSED, f.order_state == OrderState.CLOSED and not f.returned_goods)
    known = (OrderState.ON_HOLD, OrderState.CLOSED)
    stop(R7.STATE_NOT_ALLOWED, not running and not f.returned_goods and f.order_state not in known)
    stop(R7.SERIAL_CANCELLED, f.serial_live is not True and not f.returned_goods)
    stop(R7.PACKAGE_NOT_RELEASED, f.package_released is not True)
    stop(R7.TOOL_NOT_READY, any(t is not True for t in f.tools_ready))
    stop(R7.MACHINE_DOWN, f.machine_up is not True)
    stop(R7.BATCH_ON_QUALITY_HOLD, f.batch_hold == Hold.ON_HOLD)
    stop(R7.LOT_ON_QUALITY_HOLD, Hold.ON_HOLD in f.lot_holds)
    unclear = any(h not in (Hold.CLEAR, Hold.ON_HOLD) for h in (f.batch_hold, *f.lot_holds))
    stop(R7.QUALITY_HOLD_UNKNOWN, unclear)
    if not f.returned_goods:
        stop(R7.MATERIAL_NOT_ACCEPTED, f.material_accepted is not True)
        stop(R7.TRANSFER_NOT_RECEIVED, f.transfer_received is not True)
        stop(R7.OUTPUT_EXCEEDS_INPUT, f.units_waiting is None or f.units_waiting < 1)
    stop(R7.SKILL_NOT_APPROVED, f.skill == Skill.NO_RECORD)  # DEC-116 (a)
    good = (Skill.NOT_REQUIRED, Skill.VALID, Skill.NO_RECORD)
    stop(R7.SKILL_NOT_VALID, f.skill not in good)  # expired, revoked, learner, unreadable
    no_plan = f.plan_committed is not True and not f.returned_goods
    warnings = [R7.PLAN_NOT_COMMITTED] if no_plan else []
    if f.delivery_uncounted and not f.returned_goods:
        warnings.append(R7.MATERIAL_NOT_COUNTED)
    return StartCheck(tuple(out), tuple(warnings))
