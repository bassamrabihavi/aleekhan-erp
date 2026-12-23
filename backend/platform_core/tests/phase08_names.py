"""TEST-ONLY: the migration names of the PHASE_08 quality core (work-ahead) in **one** place.

The names are temporary: the four files are renumbered when PHASE_06 is accepted
(docs/discovery/PHASE_08_INTEGRATION_NOTES.md section 2). Tests that pin the migration head read
:data:`HEAD`."""

from __future__ import annotations

from importlib import import_module
from typing import Any, Final

APP: Final = "platform_core"
BEFORE: Final = "0057_phase06_count_entry_mark"
CORE: Final = "0057_wa08a_quality_core"
GUARDS: Final = "0057_wa08b_quality_core_guards"
ROLLBACK_GUARD: Final = "0057_wa08c_quality_core_rollback_guard"
MATRIX: Final = "0057_wa08d_quality_matrix"
MIGRATIONS: Final = (CORE, GUARDS, ROLLBACK_GUARD, MATRIX)
HEAD: Final = (APP, MATRIX)
V80: Final = import_module(f"{APP}.migrations.{MATRIX}")  # temporary version label
MOVED_ON: Final[dict[str, str]] = dict.fromkeys(V80.PREVIOUS_VERSIONS, V80.MATRIX_VERSION)


def versions(expected: dict[str, str]) -> dict[str, str]:
    """``expected`` role versions of an earlier phase, with the roles that the quality matrix moved on."""
    return {code: MOVED_ON.get(code, version) for code, version in expected.items()}


def without_v80(catalogue: dict[str, list[tuple[Any, ...]]]) -> dict[str, list[tuple[Any, ...]]]:
    """The catalogue as the reverse of the quality matrix leaves it."""
    return {
        "sources": catalogue["sources"],
        "permissions": [p for p in catalogue["permissions"] if p[0] not in V80.PERMISSIONS],
        "roles": [
            (code, kind, status, V80.PREVIOUS_VERSIONS.get(code, version))
            for code, kind, status, version in catalogue["roles"]
            if code not in V80.ROLES
        ],
    }
