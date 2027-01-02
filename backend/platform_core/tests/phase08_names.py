"""TEST-ONLY: the migration names of the PHASE_08 quality core (work-ahead) in **one** place.

The numbers follow PHASE_07 (0700-0703) and are temporary like them
(docs/discovery/PHASE_08_INTEGRATION_NOTES.md section 2). Tests that pin the migration head read
:data:`HEAD`."""

from __future__ import annotations

from importlib import import_module
from typing import Any, Final

APP: Final = "platform_core"
CORE: Final = "0800_phase08_quality_core"
# the last migration of PHASE_07, read from the dependency of the first quality migration (the only place)
BEFORE: Final[str] = import_module(f"{APP}.migrations.{CORE}").Migration.dependencies[0][1]
GUARDS: Final = "0801_phase08_quality_core_guards"
ROLLBACK_GUARD: Final = "0802_phase08_rollback_guard"
MATRIX: Final = "0803_phase08_matrix_v80"
PRODUCT: Final = "0804_phase08_product_quality"  # 08.2b: inspection, decision, release, returns
PRODUCT_GUARDS: Final = "0805_phase08_product_quality_guards"
PRODUCT_ROLLBACK_GUARD: Final = "0806_phase08_product_quality_rollback_guard"
INCOMING: Final = "0807_phase08_incoming_inspection"  # 08.3c: inspection of a material lot (DEC-151)
MATRIX_V81: Final = "0808_phase08_matrix_v81"  # 08.4: rights of inspection, decision and release
COUNT_RAISE: Final = "0809_phase08_count_raises_released_lot"  # 08.4c: DEC-162, PROVISIONAL
REMNANTS: Final = "0810_phase08_remnants_stop_with_the_lot"  # 08.5c: DEC-170
MATRIX_V82: Final = "0811_phase08_matrix_v82"  # 08.5e: read rights, PROVISIONAL
MIGRATIONS: Final = (
    CORE,
    GUARDS,
    ROLLBACK_GUARD,
    MATRIX,
    PRODUCT,
    PRODUCT_GUARDS,
    PRODUCT_ROLLBACK_GUARD,
    INCOMING,
    MATRIX_V81,
    COUNT_RAISE,
    REMNANTS,
    MATRIX_V82,
)
HEAD: Final = (APP, MATRIX_V82)
TABLES: Final[tuple[str, ...]] = import_module(f"{APP}.migrations.{GUARDS}").PHASE08_TABLES
PRODUCT_TABLES: Final[tuple[str, ...]] = import_module(f"{APP}.migrations.{PRODUCT_GUARDS}").PRODUCT_TABLES
LOT_TABLES: Final[tuple[str, ...]] = import_module(f"{APP}.migrations.{INCOMING}").LOT_TABLES
V80: Final = import_module(f"{APP}.migrations.{MATRIX}")
V81: Final = import_module(f"{APP}.migrations.{MATRIX_V81}")
V82: Final = import_module(f"{APP}.migrations.{MATRIX_V82}")
PERMISSIONS: Final[dict[str, tuple[str, bool, bool, bool]]] = {**V80.PERMISSIONS, **V81.PERMISSIONS}
MOVED_ON: Final[dict[str, str]] = {
    **dict.fromkeys(V80.PREVIOUS_VERSIONS, V80.MATRIX_VERSION),
    **dict.fromkeys(V81.PREVIOUS_VERSIONS, V81.MATRIX_VERSION),
    **dict.fromkeys(V82.PREVIOUS_VERSIONS, V82.MATRIX_VERSION),
}
_BEFORE_P08: Final[dict[str, str]] = {
    **V82.PREVIOUS_VERSIONS,
    **V81.PREVIOUS_VERSIONS,
    **V80.PREVIOUS_VERSIONS,
}


def versions(expected: dict[str, str]) -> dict[str, str]:
    """``expected`` role versions of an earlier phase, with the roles that the quality matrices moved on."""
    return {code: MOVED_ON.get(code, version) for code, version in expected.items()}


def holders(expected: dict[str, set[str]]) -> dict[str, set[str]]:
    """``expected`` holders per permission of an earlier phase, with the cells that the quality matrix gave or
    took (``EXTRA_GRANTS``, ``CELLS``, ``TAKEN``)."""
    out = {action: set(codes) for action, codes in expected.items()}
    for code, action in (*V80.EXTRA_GRANTS, *V82.CELLS):
        if action in out:
            out[action].add(code)
    for code, action in V80.TAKEN:
        if action in out:
            out[action].remove(code)
    return out


def without_v80(catalogue: dict[str, list[tuple[Any, ...]]]) -> dict[str, list[tuple[Any, ...]]]:
    """The catalogue as the reverse of both quality matrices leaves it."""
    return {
        "sources": catalogue["sources"],
        "permissions": [p for p in catalogue["permissions"] if p[0] not in PERMISSIONS],
        "roles": [
            (code, kind, status, _BEFORE_P08.get(code, version))
            for code, kind, status, version in catalogue["roles"]
            if code not in V80.ROLES
        ],
    }
