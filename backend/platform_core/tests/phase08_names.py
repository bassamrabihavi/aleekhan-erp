"""TEST-ONLY: the migration names of the PHASE_08 quality core (work-ahead) in **one** place.

The names are temporary: the three files are renumbered when PHASE_06 is accepted
(docs/discovery/PHASE_08_INTEGRATION_NOTES.md section 2). Tests that pin the migration head read
:data:`HEAD`."""

from __future__ import annotations

from typing import Final

APP: Final = "platform_core"
BEFORE: Final = "0057_phase06_count_entry_mark"
CORE: Final = "0057_wa08a_quality_core"
GUARDS: Final = "0057_wa08b_quality_core_guards"
ROLLBACK_GUARD: Final = "0057_wa08c_quality_core_rollback_guard"
MIGRATIONS: Final = (CORE, GUARDS, ROLLBACK_GUARD)
HEAD: Final = (APP, ROLLBACK_GUARD)
