"""HR rules that are NOT approved yet, one value each (PHASE_10 / 10.3), as in ``costing/policy``: changed
only by a reviewed commit. The minutes basis (DEC-021 follow-up) is closed in ``costing``; the small group
(P10-D8, PROVISIONAL: fewer than 3 members) is ``costing.policy.SMALL_GROUP_BELOW``."""

from __future__ import annotations

# P10-D6, open: the skill levels in use. None = no scale is approved: no level is proposed or approved. The
# table takes 1 to 5 at most.
SKILL_LEVELS: frozenset[int] | None = None
