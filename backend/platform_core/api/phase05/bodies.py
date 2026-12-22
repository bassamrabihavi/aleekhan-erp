"""PHASE_05 request bodies (contract 0.15.0-draft, steps 05.4 / 05.6) as field specs of the shared validator.

They mirror the OpenAPI request schemas (``additionalProperties: false``; ``test_api_phase05_contract``
compares field names, required sets and constraints with docs/api/openapi-draft.yaml). Quantities and
durations are decimal TEXT (``DecimalText``), never a JSON number; the engine checks them again. Codes are
text (``CODE_PATTERN``), never a number. Calendar clock times are local wall times ``HH:MM`` (Asia/Tehran).
"""

from __future__ import annotations

from typing import Final

from platform_core.planning.common import CODE_PATTERN, CREW_PATTERN, PROGRAM_CODE_PATTERN, SHIFT_CODE_PATTERN

from ..phase01.common import BODIES, F

DEC: Final = r"^-?[0-9]+(\.[0-9]+)?$"
HHMM: Final = r"^([01][0-9]|2[0-3]):[0-5][0-9]$"
ROTATION_ITEM: Final = r"^([A-Z][A-Z0-9_]{0,15}|-)$"  # a shift code, or "-" = off that cycle day
SHA256: Final = r"^[0-9a-f]{64}$"
NOTE: Final = F("str", max_len=500)
REASON: Final = F("str", required=True, min_len=3, max_len=500)
CODE: Final = F("str", required=True, max_len=32, pattern=CODE_PATTERN)
TITLE: Final = F("str", min_len=1, max_len=200)
TITLE_REQ: Final = F("str", required=True, min_len=1, max_len=200)
DECIMAL: Final = F("str", max_len=32, pattern=DEC)
DURATION: Final = F("str", required=True, nullable=True, max_len=32, pattern=DEC)
CREW: Final = F("str", nullable=True, pattern=CREW_PATTERN)
UUIDS: Final = F("strlist", max_items=500)
PROGRAM_KINDS: Final = ("SEASON", "MONTH", "WEEK", "CAMPAIGN")
SCENARIO_KINDS: Final = ("WHAT_IF", "WHAT_IF_UNVERIFIED", "COMMIT_CANDIDATE", "REPAIR")

PHASE05_BODIES: Final[dict[str, dict[str, F]]] = {
    # ---------------------------------------------------------------------------- programs / forecast
    "PlanningProgramCreateRequest": {
        "kind": F("str", required=True, choices=PROGRAM_KINDS),
        "code": F("str", required=True, max_len=16, pattern=PROGRAM_CODE_PATTERN),
        "title_fa": TITLE_REQ,
        "parent_program_id": F("uuid", nullable=True),
        "period_start": F("date", required=True),
        "period_end": F("date", required=True),
    },
    "ProgramVersionCreateRequest": {
        "based_on_version_id": F("uuid", nullable=True),
        "change_reason": F("str", max_len=1000),
    },
    "ForecastLineCreateRequest": {
        "customer_id": F("uuid", nullable=True),
        "product_id": F("uuid", required=True),
        "style_id": F("uuid", nullable=True),
        "quantity": F("str", required=True, max_len=32, pattern=DEC),
        "period_start": F("date", required=True),
        "period_end": F("date", required=True),
        "note": NOTE,
    },
    "ForecastLineUpdateRequest": {
        "quantity": DECIMAL,
        "period_start": F("date"),
        "period_end": F("date"),
    },
    "ForecastConsumptionPreviewRequest": {"program_version_id": F("uuid", required=True)},
    "ForecastConsumptionApplyRequest": {"preview_hash": F("str", required=True, pattern=SHA256)},
    # ---------------------------------------------------------------------------- lines / calendars
    "LineInstanceCreateRequest": {
        "code": CODE,
        "title_fa": TITLE_REQ,
        "product_type_ids": F("strlist", max_items=20),
        "calendar_id": F("uuid", nullable=True),
        "org_unit_id": F("uuid", nullable=True),
    },
    "LineInstanceUpdateRequest": {
        "title_fa": TITLE,
        "product_type_ids": F("strlist", max_items=20),
        "calendar_id": F("uuid", nullable=True),
        "org_unit_id": F("uuid", nullable=True),
        "status": F("str", choices=("ACTIVE", "INACTIVE")),
    },
    "ResourceCalendarCreateRequest": {
        "code": CODE,
        "title_fa": TITLE_REQ,
        "scope_kind": F("str", required=True, choices=("FACTORY", "LINE", "CREW")),
    },
    "CalendarRevisionCreateRequest": {
        "copy_from_revision_id": F("uuid", nullable=True),
        "valid_from": F("date", required=True),
        "valid_to": F("date", nullable=True),
        "change_reason": F("str", max_len=1000),
    },
    "CalendarRevisionUpdateRequest": {
        "valid_from": F("date"),
        "valid_to": F("date", nullable=True),
        "shifts": F("objlist", max_items=6, nested="ShiftDefinition"),
        "week_pattern": F("objlist", max_items=7, nested="CalendarWeekDay"),
        "rotation": F("obj", nullable=True, nested="CalendarRotation"),
        "exceptions": F("objlist", max_items=400, nested="CalendarException"),
    },
    "ShiftDefinition": {
        "shift_code": F("str", required=True, pattern=SHIFT_CODE_PATTERN),
        "title_fa": F("str", required=True, min_len=1, max_len=100),
        "start_local": F("str", required=True, pattern=HHMM),
        "end_local": F("str", required=True, pattern=HHMM),
        "crosses_midnight": F("bool", required=True),
        "breaks": F("objlist", required=True, max_items=10, nested="CalendarBreak"),
    },
    "CalendarBreak": {
        "start_local": F("str", required=True, pattern=HHMM),
        "end_local": F("str", required=True, pattern=HHMM),
        "counts_as_work": F("bool", required=True, nullable=True),
    },
    "CalendarWeekDay": {
        "iso_weekday": F("int", required=True, minimum=1, maximum=7),
        "shift_codes": F("strlist", required=True, max_items=6, item_pattern=SHIFT_CODE_PATTERN),
    },
    "CalendarRotation": {
        "cycle_days": F("int", required=True, nullable=True, minimum=1, maximum=366),
        "crews": F("objlist", required=True, max_items=10, nested="CalendarRotationCrew"),
    },
    "CalendarRotationCrew": {
        "crew_code": F("str", required=True, pattern=CREW_PATTERN),
        "shift_sequence": F("strlist", required=True, max_items=366, item_pattern=ROTATION_ITEM),
    },
    "CalendarException": {
        "date": F("date", required=True),
        "kind": F("str", required=True, choices=("HOLIDAY", "CLOSURE", "SHORT_DAY", "EXTRA_DAY")),
        "shift_codes": F("strlist", required=True, max_items=4, item_pattern=SHIFT_CODE_PATTERN),
        "note": F("str", required=True, max_len=500),
    },
    # ---------------------------------------------------------------------------- roster
    "WorkforceMemberCreateRequest": {
        "display_label": F("str", required=True, min_len=1, max_len=64),
        "user_id": F("uuid", nullable=True),
        "home_line_id": F("uuid", nullable=True),
        "crew_code": CREW,
    },
    "WorkforceMemberUpdateRequest": {
        "display_label": F("str", min_len=1, max_len=64),
        "home_line_id": F("uuid", nullable=True),
        "crew_code": CREW,
        "status": F("str", choices=("ACTIVE", "INACTIVE")),
    },
    "MemberSkillProposeRequest": {
        "resource_class_id": F("uuid", required=True),
        "skill_status": F("str", required=True, choices=("TRAINED", "LEARNER")),
        "valid_from": F("date", required=True),
        "valid_to": F("date", nullable=True),
    },
    "PlannedAbsenceCreateRequest": {
        "start_at": F("ts", required=True),
        "end_at": F("ts", required=True),
        "kind": F("str", required=True, choices=("PLANNED_LEAVE", "TRAINING", "OTHER")),
    },
    "ShiftAssignmentCreateRequest": {
        "member_id": F("uuid", required=True),
        "line_id": F("uuid", required=True),
        "calendar_id": F("uuid", required=True),
        "crew_code": CREW,
        "valid_from": F("date", required=True),
        "valid_to": F("date", nullable=True),
    },
    "ShiftAssignmentEndRequest": {"valid_to": F("date", required=True), "reason": REASON},
    # ---------------------------------------------------------------------------- maintenance
    "MachineRegisterRequest": {
        "code": CODE,
        "title_fa": TITLE_REQ,
        "resource_class_id": F("uuid", required=True),
        "home_line_id": F("uuid", nullable=True),
        "shared": F("bool", required=True),
        "slots_proposed": F("int", nullable=True, minimum=1),
    },
    "MachineUpdateRequest": {
        "title_fa": TITLE,
        "home_line_id": F("uuid", nullable=True),
        "shared": F("bool"),
        "slots_proposed": F("int", nullable=True, minimum=1),
    },
    "MachineSlotsApproveRequest": {"slots": F("int", required=True, minimum=1), "note": NOTE},
    "DowntimeCreateRequest": {
        "machine_id": F("uuid", required=True),
        "kind": F("str", required=True, choices=("PLANNED_SERVICE", "BREAKDOWN", "CLEANING", "RESERVED")),
        "reason_text": F("str", required=True, min_len=3, max_len=500),
        "start_at": F("ts", required=True),
        "estimated_recovery_at": F("ts", nullable=True),
    },
    "DowntimeUpdateRequest": {
        "estimated_recovery_at": F("ts", nullable=True),
        "reason_text": F("str", min_len=3, max_len=500),
    },
    "DowntimeReleaseRequest": {"actual_recovery_at": F("ts", required=True), "note": NOTE},
    # ---------------------------------------------------------------------------- scenarios / runs
    "CapacityScenarioCreateRequest": {
        "code": CODE,
        "title_fa": TITLE_REQ,
        "kind": F("str", required=True, choices=SCENARIO_KINDS),
        "horizon_from": F("ts", required=True),
        "horizon_to": F("ts", required=True),
        "demand_scope": F("obj", required=True, nested="CapacityScenarioDemandScope"),
    },
    "CapacityScenarioDemandScope": {
        "program_version_id": F("uuid", nullable=True),
        "order_line_ids": UUIDS,
    },
    "CapacityScenarioUpdateRequest": {
        "order_line_ids": UUIDS,
        "status": F("str", choices=("ARCHIVED",)),
    },
    "ResourceTransferCreateRequest": {
        "from_line_id": F("uuid", required=True),
        "to_line_id": F("uuid", required=True),
        "member_ids": F("strlist", max_items=50),
        "machine_ids": F("strlist", max_items=20),
        "start_at": F("ts", required=True),
        "end_at": F("ts", required=True),
        "reason": REASON,
    },
    "PlanningEstimateCreateRequest": {
        "opc_operation_id": F("uuid", required=True),
        "style_revision_id": F("uuid", required=True),
        "durations": F("obj", required=True, nested="DurationSet"),
        "confidence": F("str", required=True, choices=("LOW", "MEDIUM", "HIGH")),
        "basis_text": F("str", required=True, min_len=3, max_len=1000),
    },
    "DurationSet": {
        "person_min_per_unit": DURATION,
        "machine_min_per_unit": DURATION,
        "setup_person_min_per_batch": DURATION,
        "setup_machine_min_per_batch": DURATION,
        "wait_calendar_min": DURATION,
    },
    "ScenarioRunStartRequest": {"time_limit_seconds": F("int", nullable=True, minimum=1, maximum=3600)},
    "RunApproveRequest": {
        "note": NOTE,
        "acknowledged_warning_codes": F("strlist", max_items=50, item_max_len=64),
    },
    "ScheduleRepairRequest": {
        "trigger_kind": F("str", required=True, choices=("DOWNTIME", "ABSENCE", "CALENDAR_CHANGE", "MANUAL")),
        "trigger_ref_id": F("uuid", nullable=True),
        "code": CODE,
        "title_fa": TITLE_REQ,
    },
    # ---------------------------------------------------------------------------- FastTrack
    "FastTrackCreateRequest": {"serial_id": F("uuid", required=True), "reason": REASON},
    "FastTrackApproveRequest": {"impact_run_id": F("uuid", required=True), "note": NOTE},
    # ---------------------------------------------------------------------------- 05.6 repair needs
    "RepairNeedResolveRequest": {
        "outcome": F("str", required=True, choices=("RESOLVED", "DISMISSED")),
        "note": REASON,
    },
}

BODIES.update(PHASE05_BODIES)
