"""Open PHASE_07 decisions as an explicit input. The engine never assumes an option: a rule that needs a
decision asks :meth:`Policy.require`, and an item without an option is refused (409 ``RULE_NOT_APPROVED``).

:data:`APPROVED` holds what the employer decided (``control/decisions/PHASE_07_WORKAHEAD_DECISIONS.md``).
:data:`RECOMMENDED` adds the options that ``PHASE_07_DECISION_INPUTS.md`` only *recommends*. That is **not**
an approval: it exists for tests and simulations. N7-1 (permissions, APPROVED (a)) is no input of the engine.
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
        "N7-3": frozenset({"a"}),  # approved line split, given to the engine as a flag
        "N7-4": frozenset({"a"}),  # scrap with replacement only after approval by another person
        "N7-5": frozenset({"a"}),  # APPROVED (a), 2026-12-22: no skill record stops, no committed plan warns
        "N7-6": frozenset({"a"}),  # undo; who and until when is checked by the service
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
APPROVED: Final = Policy(MappingProxyType({"N7-5": "a"}))  # by the employer, 2026-12-22
RECOMMENDED: Final = Policy(
    MappingProxyType({**APPROVED.options, "N7-3": "a", "N7-4": "a", "N7-6": "a", "DEC-018": "b"})
)  # all but N7-5 recommended, NOT approved
