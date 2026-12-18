"""PHASE_04 state machines of the engine (04.3), STATE_TRANSITIONS section 7.

Every machine lists exactly the edges of the 04.2 DB guard (migration 0040 ``LIFECYCLES``; the test
``test_phase04_engine_pure.py::test_machines_equal_the_0040_lifecycles`` proves the two are identical), so the
engine refuses a transition with the stable 409 ``STATE_TRANSITION_NOT_ALLOWED`` before the database would.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from platform_core.engine.state import StateMachine

from .machines import _machine

_CATALOGUE = (">ACTIVE", "ACTIVE>RETIRED", "RETIRED>ACTIVE")
_REV = (">DRAFT", "DRAFT>SUBMITTED", "SUBMITTED>APPROVED", "SUBMITTED>REJECTED", "APPROVED>SUPERSEDED")
_REVISION_TABLES = (
    "engineering_waste_rule_revision",
    "engineering_bom_revision",
    "engineering_operation_template",
    "engineering_opc_revision",
    "engineering_time_policy",
)
EDGES4: Final[Mapping[tuple[str, str], tuple[str, ...]]] = MappingProxyType(
    {
        ("material_uom", "status"): _CATALOGUE,
        ("material_uom_conversion", "status"): (
            ">PROPOSED",
            "PROPOSED>APPROVED",
            "PROPOSED>RETIRED",
            "APPROVED>RETIRED",
        ),
        ("material_item", "status"): (
            ">IMPORTED_UNVERIFIED",
            ">DISPUTED",
            "IMPORTED_UNVERIFIED>ACTIVE",
            "IMPORTED_UNVERIFIED>DISPUTED",
            "IMPORTED_UNVERIFIED>RETIRED",
            "DISPUTED>IMPORTED_UNVERIFIED",
            "DISPUTED>ACTIVE",
            "DISPUTED>RETIRED",
            "ACTIVE>DISPUTED",
            "ACTIVE>RETIRED",
        ),
        ("material_alias", "status"): (">PROPOSED", "PROPOSED>APPROVED", "PROPOSED>REJECTED"),
        ("engineering_material_role", "status"): _CATALOGUE,
        ("engineering_colour", "status"): _CATALOGUE,
        ("engineering_finish", "status"): _CATALOGUE,
        ("engineering_print_type", "status"): _CATALOGUE,
        ("engineering_resource_class", "status"): _CATALOGUE,
        ("engineering_waste_rule", "status"): (">ACTIVE", "ACTIVE>RETIRED"),
        **{(t, "status"): _REV for t in _REVISION_TABLES},
        ("engineering_bom_import", "state"): (
            ">STAGED",
            "STAGED>VALIDATED",
            "STAGED>FAILED",
            "VALIDATED>APPLIED",
            "VALIDATED>FAILED",
        ),
        ("engineering_time_study", "status"): (
            ">STUDY_PLANNED",
            "STUDY_PLANNED>COLLECTING",
            "STUDY_PLANNED>CANCELLED",
            "COLLECTING>CLOSED",
            "COLLECTING>CANCELLED",
        ),
        ("engineering_time_observation", "exclusion"): (
            ">NONE",
            "NONE>REQUESTED",
            "REQUESTED>APPROVED",
            "REQUESTED>REJECTED",
        ),
        ("engineering_time_observation", "anomaly_flag"): (">false", ">true", "false>true"),
        ("engineering_time_standard", "status"): (
            ">DRAFT",
            "DRAFT>UNDER_REVIEW",
            "UNDER_REVIEW>APPROVED",
            "UNDER_REVIEW>REJECTED",
            "APPROVED>PUBLISHED",
            "PUBLISHED>SUPERSEDED",
        ),
        ("engineering_time_standard", "revalidation_required"): (">false", "false>true"),
        ("engineering_production_sheet", "status"): (">ISSUED", "ISSUED>SUPERSEDED"),
    }
)
MACHINES4: Final[Mapping[tuple[str, str], StateMachine]] = MappingProxyType(
    {key: _machine(f"{key[0]}.{key[1]}", edges)[0] for key, edges in EDGES4.items()}
)

CONVERSION: Final = MACHINES4[("material_uom_conversion", "status")]
MATERIAL_ITEM: Final = MACHINES4[("material_item", "status")]
ALIAS: Final = MACHINES4[("material_alias", "status")]
BOM_REVISION: Final = MACHINES4[("engineering_bom_revision", "status")]
OPC_REVISION: Final = MACHINES4[("engineering_opc_revision", "status")]
TIME_POLICY: Final = MACHINES4[("engineering_time_policy", "status")]
STUDY: Final = MACHINES4[("engineering_time_study", "status")]
EXCLUSION: Final = MACHINES4[("engineering_time_observation", "exclusion")]
STANDARD: Final = MACHINES4[("engineering_time_standard", "status")]
SHEET: Final = MACHINES4[("engineering_production_sheet", "status")]
