"""PHASE_07 request bodies (docs/api/planned/phase-07.yaml, step 07.4) as field specs of the shared validator.

They mirror the request schemas (``additionalProperties: false``); ``test_api_phase07_contract`` compares
names, required sets and limits. Pieces are JSON integers, never text or a fraction; person-minutes are
decimal text. Material quantities are decimal text."""

from __future__ import annotations

from typing import Final

from ..phase01.common import BODIES, F
from ..phase06.bodies import QTY_REQ

PHASE07_BODIES: Final[dict[str, dict[str, F]]] = {
    "WorkOrderCreateRequest": {
        "serial_id": F("uuid", required=True),
        "note": F("str", max_len=500),
    },
    "SeparatePiecePair": {
        "first_operation_id": F("uuid", required=True),
        "second_operation_id": F("uuid", required=True),
    },
    "WorkOrderReleaseRequest": {
        "confirmed_separate_pairs": F("objlist", required=True, max_items=2000, nested="SeparatePiecePair"),
    },
    "BatchRouteDecision": {
        "opc_operation_id": F("uuid", required=True),
        "decision": F("str", required=True, choices=("EXECUTE", "SKIP")),
        "reason": F("str", required=True, min_len=3, max_len=500),
    },
    "BatchCreateRequest": {
        "planned_qty": F("int", required=True, minimum=1, maximum=1000000),
        "line_id": F("uuid"),
        "route_decisions": F("objlist", max_items=300, nested="BatchRouteDecision"),
    },
    "AssignBatchLineRequest": {
        "line_id": F("uuid", required=True),
        "batch_operation_ids": F("strlist", required=True, max_items=300, min_items=1),
        "reason": F("str", min_len=3, max_len=500),
    },
    "SplitBatchRequest": {
        "qty": F("int", required=True, minimum=1, maximum=1000000),
        "completed_operation_ids": F("strlist", required=True, max_items=300),
        "reason": F("str", required=True, min_len=3, max_len=500),
        "line_split_request_id": F("uuid"),
    },
    "MergeBatchesRequest": {
        "other_batch_ids": F("strlist", required=True, max_items=20, min_items=1),
        "reason": F("str", required=True, min_len=3, max_len=500),
    },
    "LineSplitShare": {
        "line_id": F("uuid", required=True),
        "qty": F("int", required=True, minimum=1, maximum=1000000),
    },
    "LineSplitCreateRequest": {
        "source_batch_id": F("uuid", required=True, nullable=True),
        "opc_operation_ids": F("strlist", required=True, max_items=300, min_items=1),
        "shares": F("objlist", required=True, max_items=10, min_items=2, nested="LineSplitShare"),
        "reason": F("str", required=True, min_len=3, max_len=500),
    },
    "BundleCreateRequest": {
        "qty": F("int", required=True, minimum=1, maximum=1000000),
    },
    "RouteDecisionRequest": {
        "decision": F("str", required=True, choices=("EXECUTE", "SKIP")),
        "reason": F("str", required=True, min_len=3, max_len=500),
    },
    "StartOperationRequest": {
        "member_ids": F("strlist", required=True, max_items=20),
        "station_id": F("uuid"),
        "machine_id": F("uuid"),
    },
    "PauseActivityRequest": {
        "reason_code_id": F("uuid", required=True),
        "note": F("str", max_len=500),
    },
    "RecordOutputRequest": {
        "good_qty": F("int", required=True, minimum=1, maximum=1000000),
        "bundle_id": F("uuid"),
    },
    "RecordScrapRequest": {
        "qty": F("int", required=True, minimum=1, maximum=1000000),
        "reason_code_id": F("uuid", required=True),
        "defect_code": F("str", nullable=True, max_len=40),
        "passed_operation_ids": F("strlist", max_items=300),
        "note": F("str", max_len=500),
        "from_good": F("bool"),
    },
    "StationReworkRequest": {
        "qty": F("int", required=True, minimum=1, maximum=1000000),
        "reason_code_id": F("uuid", required=True),
        "defect_code": F("str", nullable=True, max_len=40),
    },
    "QcSubmissionRequest": {
        "submitted_qty": F("int", required=True, minimum=1, maximum=1000000),
    },
    "ReworkPlanRequest": {
        "work_operation_ids": F("strlist", required=True, max_items=50, min_items=1),
        "note": F("str", max_len=500),
    },
    "ReworkCompleteRequest": {
        "returned_qty": F("int", required=True, minimum=0, maximum=100000000),
        "scrapped_qty": F("int", required=True, minimum=0, maximum=100000000),
        "passed_operation_ids": F("strlist", max_items=300),
        "reason_code_id": F("uuid", required=True, nullable=True),
    },
    "ReplacementCreateRequest": {
        "scrap_entry_ids": F("strlist", required=True, max_items=50, min_items=1),
        "qty": F("int", required=True, minimum=1, maximum=1000000),
        "needs_material": F("bool", required=True),
        "reason": F("str", required=True, min_len=3, max_len=500),
    },
    "BatchTransferCreateRequest": {
        "to_line_id": F("uuid", required=True),
        "qty": F("int", required=True, minimum=1, maximum=1000000),
    },
    "TransferReceiveRequest": {
        "received_qty": F("int", required=True, minimum=0, maximum=100000000),
        "note": F("str", max_len=500),
    },
    "AcceptMaterialRequest": {
        "work_batch_ids": F("strlist", required=True, max_items=100, min_items=1),
        "accepted_qty": QTY_REQ,
        "difference_note": F("str", max_len=500),
    },
    "CorrectMaterialCountRequest": {
        "accepted_qty": QTY_REQ,
        "reason": F("str", required=True, min_len=3, max_len=500),
    },
    "JoinMaterialReturnRequest": {
        "stock_ledger_entry_id": F("uuid", required=True),
    },
    "MeasuredMaterialCreateRequest": {
        "material_id": F("uuid", required=True),
        "material_group": F("str", required=True, choices=("LEATHER", "LINING", "UPPER")),
        "reason": F("str", required=True, min_len=3, max_len=500),
    },
    "ConsumptionRequest": {
        "qty": QTY_REQ,
        "batch_operation_id": F("uuid", required=True),
        "kind": F("str", required=True, choices=("USED", "WASTE")),
        "reason_code_id": F("uuid", required=True, nullable=True),
    },
    "MaterialReturnRequestCreate": {
        "qty": QTY_REQ,
        "as_remnant": F("bool", required=True),
        "reason": F("str", required=True, min_len=3, max_len=500),
    },
    "OpenShiftRequest": {
        "line_id": F("uuid", required=True),
        "business_date": F("date", required=True),
        "shift_id": F("uuid", required=True),
    },
    "ReplaceShiftSupervisorRequest": {
        "supervisor_user_id": F("uuid", required=True),
        "reason": F("str", required=True, min_len=3, max_len=500),
    },
    "ShiftTargetRequest": {
        "target_person_min": F("str", required=True, max_len=32, pattern=r"^-?[0-9]+(\.[0-9]+)?$"),
        "reason": F("str", required=True, min_len=3, max_len=500),
    },
    "ShiftPresenceEntry": {
        "member_id": F("uuid", required=True),
        "present": F("bool", required=True),
    },
    "ShiftPresenceRequest": {
        "entries": F("objlist", required=True, max_items=200, min_items=1, nested="ShiftPresenceEntry"),
    },
    "HandoverSubmitRequest": {
        "note": F("str", required=True, max_len=1000),
    },
    "HandoverCount": {
        "batch_operation_id": F("uuid", required=True),
        "counted_qty": F("int", required=True, minimum=0, maximum=100000000),
    },
    "HandoverDecisionRequest": {
        "counts": F("objlist", required=True, max_items=1000, nested="HandoverCount"),
        "note": F("str", required=True, max_len=1000),
    },
    "ProductionDowntimeCreateRequest": {
        "line_id": F("uuid", required=True),
        "station_id": F("uuid", required=True, nullable=True),
        "activity_id": F("uuid", required=True, nullable=True),
        "reason_code_id": F("uuid", required=True),
        "machine_downtime_id": F("uuid", required=True, nullable=True),
        "started_at": F("ts"),
        "ended_at": F("ts"),
        "late_reason": F("str", min_len=3, max_len=500),
        "note": F("str", max_len=500),
    },
    "ProductionDowntimeResolveRequest": {
        "ended_at": F("ts"),
        "note": F("str", max_len=500),
    },
    "ReasonCodeCreateRequest": {
        "kind": F("str", required=True, choices=("LINE_STOP", "PAUSE", "SCRAP", "REWORK", "MATERIAL_WASTE")),
        "code": F("str", required=True, max_len=40, pattern=r"^[A-Z][A-Z0-9_-]{1,39}$"),
        "title_fa": F("str", required=True, min_len=1, max_len=200),
        "outside_operator_control": F("bool", required=True),
        "needs_machine": F("bool", required=True),
    },
    "StationCreateRequest": {
        "line_id": F("uuid", required=True),
        "code": F("str", required=True, max_len=40, pattern=r"^[A-Z][A-Z0-9_-]{1,39}$"),
        "title_fa": F("str", required=True, min_len=1, max_len=200),
        "operation_template_ids": F("strlist", required=True, max_items=100),
    },
    "StationUpdateRequest": {
        "title_fa": F("str", min_len=1, max_len=200),
        "operation_template_ids": F("strlist", max_items=100),
        "status": F("str", choices=("ACTIVE", "INACTIVE")),
    },
    "TerminalDeviceCreateRequest": {
        "title_fa": F("str", required=True, min_len=1, max_len=200),
        "line_id": F("uuid", required=True, nullable=True),
    },
    "OfflineEvent": {
        "device_event_id": F("uuid", required=True),
        "device_seq": F("int", required=True, minimum=1),
        "kind": F("str", required=True, choices=("OUTPUT", "SCRAP", "PAUSE", "RESUME", "CLOSE")),
        "activity_id": F("uuid", required=True),
        "qty": F("int", minimum=1, maximum=1000000),
        "reason_code_id": F("uuid"),
        "passed_operation_ids": F("strlist", max_items=300),
        "device_time": F("ts", required=True),
    },
    "OfflineSyncRequest": {
        "device_id": F("uuid", required=True),
        "device_time_now": F("ts", required=True),
        "events": F("objlist", required=True, max_items=200, min_items=1, nested="OfflineEvent"),
    },
    "OfflineConflictResolveRequest": {
        "action": F("str", required=True, choices=("APPLY", "DISCARD")),
        "qty": F("int", minimum=1, maximum=1000000),
        "reason": F("str", required=True, min_len=3, max_len=500),
    },
    "MaintenanceOrderCreateRequest": {
        "machine_id": F("uuid", required=True),
        "kind": F("str", required=True, choices=("REPAIR", "PLANNED_SERVICE")),
        "machine_downtime_id": F("uuid", required=True, nullable=True),
        "due_on": F("date", required=True, nullable=True),
        "description": F("str", required=True, min_len=3, max_len=1000),
    },
    "SparePartNeedRequest": {
        "material_id": F("uuid", required=True, nullable=True),
        "description": F("str", required=True, min_len=1, max_len=300),
        "qty": F("str", required=True, max_len=32, pattern=r"^[0-9]{1,18}(\.[0-9]{1,6})?$"),
        "uom": F("str", required=True, pattern=r"^[A-Z][A-Z0-9_]{0,15}$"),
    },
    "MaintenanceOrderCompleteRequest": {
        "completed_at": F("ts"),
        "result_note": F("str", required=True, min_len=3, max_len=1000),
    },
    "InstrumentCreateRequest": {
        "instrument_no": F("str", required=True, min_len=1, max_len=32),
        "title_fa": F("str", required=True, min_len=1, max_len=200),
    },
    "CalibrationRecordRequest": {
        "calibrated_on": F("date", required=True),
        "valid_until": F("date", required=True, nullable=True),
        "certificate_document_revision_id": F("uuid", required=True, nullable=True),
        "result": F("str", required=True, choices=("PASS", "FAIL")),
    },
}

BODIES.update(PHASE07_BODIES)
