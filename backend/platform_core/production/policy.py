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

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final

from .refusals import GATE_REASON, refuse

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
        "DEC-121": frozenset({"a"}),  # hall board without a person; the display account is not built
        "DEC-124": frozenset({"a"}),  # the maintenance officer owns repair orders and calibration
        "DEC-018": frozenset({"a", "b"}),  # (a) nothing offline, (b) limited offline work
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
APPROVED: Final = Policy(  # by the employer, 2026-12-22 to 2026-12-24
    MappingProxyType(
        dict.fromkeys(
            (
                *("DEC-113", "DEC-114", "DEC-115", "DEC-116", "DEC-117", "DEC-119"),
                *("DEC-124", "DEC-018"),
            ),
            "a",
        )
        | {"DEC-120": "c"}
    )
)
# DEC-121 is not approved: no answer within two hours, applied on 2026-12-23 20:55 UTC; an answer replaces it
PROVISIONAL: Final[Mapping[str, str]] = MappingProxyType({"DEC-121": "a"})
IN_FORCE: Final = Policy(MappingProxyType({**APPROVED.options, **PROVISIONAL}))
RECOMMENDED: Final = Policy(MappingProxyType({**IN_FORCE.options}))  # nothing is only recommended now
