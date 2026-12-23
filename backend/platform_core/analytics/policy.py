"""Metric rules that are NOT approved yet (PHASE_10 / 10.3), as in ``costing/policy``: changed only by a
reviewed commit. Everything that is not listed is refused with a named reason, so a new name fails closed.

The lists are checked when a definition is proposed, approved and published, when a snapshot is stored and
when it is read: taking a name off a list also closes what was made with it.
"""

from __future__ import annotations

# P10-D5, open: no figure per person. A dimension is listed only when none of its values can name or single
# out a person (not a member, a badge, a skill validity, a crew of one).
DIMENSIONS: frozenset[str] = frozenset()

# P10-D7, open: the tables the first metrics read. A value is shown to every reader of metrics, whatever this
# reader may see of the table behind it, so a table with prices or with data about persons is not listed.
SOURCES: frozenset[str] = frozenset()

# Open, no number yet (asked with P10-D7): from which age of a source a stored value is no longer OK.
# There is no value here on purpose. Until it is decided the state is that of the moment of calculation, and
# every answer shows this moment (``computed_at``) and the times of the sources.
