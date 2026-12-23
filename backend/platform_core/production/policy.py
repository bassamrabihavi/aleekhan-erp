"""Open PHASE_07 decisions as an explicit input. The engine never assumes an option: a rule that needs a
decision asks :meth:`Policy.require`, and an item without an option is refused (409 ``RULE_NOT_APPROVED``).

Decision ids: DEC-112 to DEC-124 are the PHASE_07 proposals N7-1 to N7-13
(``control/decisions/PHASE_07_WORKAHEAD_DECISIONS.md``). DEC-112 (permissions, APPROVED (a)) is no input of
the engine.

* :data:`APPROVED`: decided by the employer.
* :data:`IN_FORCE`: with DEC-115 (a) and DEC-114 (a), PROVISIONAL since 2026-12-23 00:33 and 02:38 UTC
  (DEC-068: no answer in 2 hours).
  A later answer of the employer replaces it.
* :data:`RECOMMENDED`: with the options that are only *recommended*. **Not** an approval; for tests and
  simulations.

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
        "DEC-114": frozenset({"a"}),  # approved line split, given to the engine as a flag
        "DEC-115": frozenset({"a"}),  # scrap with replacement only after approval by another person
        "DEC-116": frozenset({"a"}),  # no skill record stops the start, no committed plan warns
        "DEC-117": frozenset({"a"}),  # undo; who and until when is checked by the service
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
APPROVED: Final = Policy(MappingProxyType({"DEC-116": "a"}))  # by the employer, 2026-12-22
IN_FORCE: Final = Policy(
    MappingProxyType({**APPROVED.options, "DEC-114": "a", "DEC-115": "a"})
)  # DEC-114 and DEC-115 PROVISIONAL
RECOMMENDED: Final = Policy(
    MappingProxyType({**IN_FORCE.options, "DEC-117": "a", "DEC-018": "b"})
)  # DEC-117 and DEC-018 recommended only, NOT approved
