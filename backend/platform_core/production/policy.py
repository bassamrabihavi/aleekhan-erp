"""Open PHASE_07 decisions as an explicit input. The engine never assumes an option: a rule that needs a
decision asks :meth:`Policy.require`, and an item without an option is refused (409 ``RULE_NOT_APPROVED``).

Decision ids: DEC-112 to DEC-124 are the PHASE_07 proposals N7-1 to N7-13
(``control/decisions/PHASE_07_WORKAHEAD_DECISIONS.md``). DEC-112 (permissions, APPROVED (a)) is no input of
the engine.

* :data:`APPROVED`: decided by the employer.
* :data:`IN_FORCE`: with the options that are PROVISIONAL by DEC-068 (:data:`PROVISIONAL`).
* :data:`RECOMMENDED`: with the options that are only *recommended*. **Not** an approval; for tests and
  simulations. None at the moment.

DEC-018 is APPROVED (a) for offline work only (2026-12-23 06:40 UTC, "for now"): nothing is recorded while the
network of the hall is down. Labels, devices and limits stay open. The code of option (b) stays, switched off.

The services of 07.3 part B build the policy from the approved-rule registry.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from platform_core.planning.calendar_windows import TEHRAN

from .refusals import GATE_REASON, LATE_STOP, OWN_LINE, SEND_BACK, SUPERVISOR, VOID_STOP, refuse

# options with an implementation; every other option is refused like an open decision
IMPLEMENTED: Final[Mapping[str, frozenset[str]]] = MappingProxyType(
    {
        # only first-pass good units earn (``creditable_first_pass``). A quantity: the SWU number is not
        # given, so there is no SWU figure anywhere
        "DEC-113": frozenset({"a"}),
        "DEC-114": frozenset({"a"}),  # approved line split, given to the engine as a flag
        "DEC-115": frozenset({"a"}),  # scrap with replacement only after approval by another person
        "DEC-116": frozenset({"a"}),  # no skill record stops the start, no committed plan warns
        "DEC-117": frozenset({"a"}),  # undo; who and until when is checked by the service
        "DEC-119": frozenset({"a"}),  # the supervisor records a stop, another person approves reasons
        "DEC-120": frozenset({"c"}),  # figures of one person: himself, his supervisor, both managements
        "DEC-121": frozenset({"a"}),  # hall board without a person, with a display account
        # the supervisor counts each delivery; real use and waste only of the items named for it, the rest
        # from the BOM and labelled as calculated. What the answer leaves open stands in
        # ``materials.MaterialRules``
        "DEC-122": frozenset({"a"}),
        "DEC-124": frozenset({"a"}),  # the maintenance officer owns repair orders and calibration
        "DEC-018": frozenset({"a", "b"}),  # (a) nothing offline, (b) limited offline work
        # a count both lines confirmed wrongly: the receiver sends back what he did not use, with a reason,
        # and the sender counts again
        SEND_BACK: frozenset({"a"}),
        # a stop of an earlier day that nobody recorded: the production manager, with a reason, marked
        LATE_STOP: frozenset({"a"}),
        # own work (``ownline``): (a) on the own lines only, (b) on every line, as before the question
        OWN_LINE: frozenset({"a", "b"}),
        # the supervisor of a shift is absent and a handover waits for him: the production manager names
        # another one of the line, with a reason
        SUPERVISOR: frozenset({"a"}),
        # a finished late stop that was entered wrongly: the production manager voids it, with a reason
        VOID_STOP: frozenset({"a"}),
    }
)


@dataclass(frozen=True)
class Policy:
    options: Mapping[str, str] = field(default_factory=dict)

    def require(self, item: str) -> str:
        """The chosen option of ``item``; refused when there is none or it has no implementation."""
        option = self.options.get(item)
        if option is None or option not in IMPLEMENTED.get(item, frozenset()):
            refuse(GATE_REASON[item])
        return option


NOTHING_DECIDED: Final = Policy()
APPROVED: Final = Policy(  # by the employer, 2026-12-22 to 2026-12-30
    MappingProxyType(
        dict.fromkeys(
            (
                *("DEC-113", "DEC-114", "DEC-115", "DEC-116", "DEC-117", "DEC-119"),
                *("DEC-121", "DEC-122", "DEC-124", "DEC-018"),
            ),
            "a",
        )
        | {"DEC-120": "c"}
        | {
            # DEC-160, 2026-12-30 13:17:18 UTC. "b" lets everybody start on every line again; without this
            # line a start on another line is refused as undecided. Work that runs is not touched by either
            OWN_LINE: "a",
            # DEC-161, 2026-12-30 13:17:28 UTC. Without this line nobody replaces a supervisor (409
            # RULE_NOT_APPROVED); who was named before stays
            SUPERVISOR: "a",
            # DEC-164, 2026-12-30 13:17:54 UTC. Without this line no late stop is voided (409
            # RULE_NOT_APPROVED); what was voided before stays voided
            VOID_STOP: "a",
        }
    )
)
PROVISIONAL: Final[Mapping[str, str]] = MappingProxyType(  # DEC-068 default, no answer of the employer yet
    # DEC-158, asked 2026-12-24 15:38 UTC, applied 19:03. Without this line nothing is sent back any more (409
    # RULE_NOT_APPROVED); what was sent back before stays sent back and can still be counted again
    {
        SEND_BACK: "a",
        # DEC-159, asked 2026-12-24 19:04 UTC, applied 21:19. Without this line late_reason is refused (409
        # RULE_NOT_APPROVED) and an earlier day follows only DEC-154 and REV-1031 again; marks stay
        LATE_STOP: "a",
    }
)
IN_FORCE: Final = Policy(MappingProxyType({**APPROVED.options, **PROVISIONAL}))
RECOMMENDED: Final = Policy(MappingProxyType({**IN_FORCE.options}))  # nothing is only recommended now


# DEC-165 (APPROVED, 2026-12-30 13:48:34 UTC), which reasons of a line stop are outside the control of the
# operator, opens no operation and so is no option here: the answer stands in the six rows of migration 0702


# ------------------------------------------------------------------------------------------- corrections
class CorrectedBy(StrEnum):
    """Whose turn a correction is. Whether the entry can be reversed at all is a rule of the engine."""

    LINE = "LINE"  # the operator his own entry, the supervisor those of his line
    PRODUCTION_MANAGER = "PRODUCTION_MANAGER"


def line_corrects_until(business_date: dt.date, planned_end_at: dt.datetime) -> dt.datetime:
    """The end of the calendar day of the shift in the factory (Asia/Tehran), the first moment that no longer
    belongs to it. Employer, 2026-12-24 14:07:36 UTC (register entry "DEC-154" (a)).

    A shift that runs past midnight is still at work then, and DEC-117 (a) leaves its corrections to the line
    until its end: for such a shift the later of the two moments counts (a reading of ours)."""
    midnight = dt.datetime.combine(business_date + dt.timedelta(days=1), dt.time(0), tzinfo=TEHRAN)
    return max(midnight, planned_end_at).astimezone(dt.UTC)


def corrected_by(
    status: str, business_date: dt.date, planned_end_at: dt.datetime, now: dt.datetime
) -> CorrectedBy:
    """DEC-117 (a) and the decision above: the line while its shift is open and its day has not ended.
    Handing over ends the turn of the line at once; a late handover changes nothing in it."""
    if status == "OPEN" and now < line_corrects_until(business_date, planned_end_at):
        return CorrectedBy.LINE
    return CorrectedBy.PRODUCTION_MANAGER
