"""Request bodies of PHASE_09 as field specs of the shared validator. They mirror the request schemas
of ``docs/api/planned/phase-09.yaml`` (``test_api_phase09_contract`` compares them). The field names are the
arguments of the engine commands, which check the content again."""

from __future__ import annotations

from typing import Final

from platform_core.dispatch.delivery_models import DispatchReturnDisposition
from platform_core.dispatch.inputs import MAX_LINES, MAX_NUMBER
from platform_core.dispatch.models import SALES_DOC_NO_MAX, FgLocationKind, FgLocationStatus
from platform_core.dispatch.services.deliveries import MAX_PICKS
from platform_core.dispatch.services.receipts import RESOLUTIONS
from platform_core.dispatch.services.returns import AUTHORIZED_ORIGINS, MAX_OUTCOMES
from platform_core.dispatch.stock_models import ERP_REF_MAX

from ..phase01.common import BODIES, F

UUID_REQ: Final = F("uuid", required=True)
NUMBER_REQ: Final = F("int", required=True, minimum=1, maximum=MAX_NUMBER)


COUNTED_REQ: Final = F("int", required=True, minimum=0, maximum=MAX_NUMBER)  # nothing found is an answer
REASON_REQ: Final = F("str", required=True, min_len=3, max_len=500)
NO_BODY: Final = "FgNoBody"


def _lines(nested: str, *, required: bool = True) -> F:
    return F("objlist", required=required, nested=nested, min_items=1, max_items=MAX_LINES)


_DELIVERY: Final = {
    "received_on": F("date", required=True),
    "lines": _lines("DeliveredLine"),
    "proof_document_revision_id": F("uuid"),
    "receiver_name": F("str", max_len=100),
}
PHASE09_BODIES: Final[dict[str, dict[str, F]]] = {
    "FgLocationCreateRequest": {
        "code": F("str", required=True, max_len=32),
        "name_fa": F("str", required=True, max_len=100),
        "kind": F("str", required=True, choices=tuple(FgLocationKind.values)),
    },
    "FgLocationUpdateRequest": {
        "name_fa": F("str", max_len=100),
        "status": F("str", choices=tuple(FgLocationStatus.values)),
    },
    "FgReasonRequest": {"reason": REASON_REQ},
    "SalesDocumentCreateRequest": {
        "fiscal_year": F("str", required=True, pattern=r"^[0-9]{4}$"),
        "document_no": F("str", required=True, min_len=1, max_len=SALES_DOC_NO_MAX),
        "customer_id": UUID_REQ,
        "lines": _lines("SalesDocumentLineInput"),
    },
    "SalesDocumentLineInput": {"line_no": NUMBER_REQ, "serial_id": UUID_REQ, "qty": NUMBER_REQ},
    "ShipmentCreateRequest": {
        "customer_id": UUID_REQ,
        "planned_date": F("date"),
        "lines": _lines("ShipmentLineInput"),
    },
    "ShipmentUpdateRequest": {
        "planned_date": F("date"),
        "lines": _lines("ShipmentLineInput", required=False),
    },
    "ShipmentLineInput": {"serial_id": UUID_REQ, "qty": NUMBER_REQ},
    "ShipmentMatchRequest": {"lines": _lines("ShipmentMatchLine")},
    "ShipmentMatchLine": {"shipment_line_id": UUID_REQ, "document_line_id": UUID_REQ},
    # --- the store
    NO_BODY: {},  # an operation without a body in the contract: nothing or {}
    "FgReceiptCreateRequest": {
        "qc_release_id": UUID_REQ,
        "counted_qty": NUMBER_REQ,
        "location_id": UUID_REQ,
        "final_count": F("bool", required=True),
    },
    "ReceiptDocumentMatchRequest": {"erp_document_ref": F("str", required=True, max_len=ERP_REF_MAX)},
    "DiscrepancyResolveRequest": {
        "resolution": F("str", required=True, choices=tuple(RESOLUTIONS)),
        "reason": REASON_REQ,
    },
    "FgMoveRequest": {
        "serial_id": UUID_REQ,
        "qc_release_id": UUID_REQ,
        "from_location_id": UUID_REQ,
        "to_location_id": UUID_REQ,
        "qty": NUMBER_REQ,
        "reason": REASON_REQ,
    },
    "FgBlockedIssueRequest": {"qc_disposition_id": UUID_REQ, "location_id": UUID_REQ, "qty": NUMBER_REQ},
    "FgCountCreateRequest": {"location_id": UUID_REQ},
    "FgCountLineRequest": {"serial_id": UUID_REQ, "qc_release_id": UUID_REQ, "counted_qty": COUNTED_REQ},
    "FgCountApproveRequest": {"reason": F("str", min_len=3, max_len=500)},
    "FgGradeReturnRequest": {"qc_release_id": UUID_REQ, "reason": REASON_REQ},
    # --- departure, delivery, returns
    "ShipmentPickRequest": {"lines": _lines("ShipmentPickLine")},
    "ShipmentPickLine": {
        "shipment_line_id": UUID_REQ,
        "picks": F("objlist", required=True, nested="ShipmentPick", min_items=1, max_items=MAX_PICKS),
    },
    "ShipmentPick": {"qc_release_id": UUID_REQ, "location_id": UUID_REQ, "qty": NUMBER_REQ},
    "ShipmentDispatchRequest": {
        "left_at": F("ts", required=True),
        "late_entry_reason": F("str", min_len=3, max_len=500),
    },
    "CustomerReceiptRequest": _DELIVERY,
    "CustomerReceiptCorrectionRequest": {**_DELIVERY, "reason": REASON_REQ},
    "DeliveredLine": {
        "shipment_line_id": UUID_REQ,
        "received_qty": COUNTED_REQ,
        "refused_qty": COUNTED_REQ,
        "lost_qty": COUNTED_REQ,
    },
    "ReturnAuthorizeRequest": {
        "shipment_line_id": UUID_REQ,
        "origin": F("str", required=True, choices=tuple(AUTHORIZED_ORIGINS)),
        "qty": NUMBER_REQ,
        "reason": REASON_REQ,
    },
    "ReturnReceiveRequest": {"counted_qty": COUNTED_REQ, "location_id": UUID_REQ},
    "ReturnCloseRequest": {
        "outcomes": F("objlist", required=True, nested="ReturnOutcome", min_items=1, max_items=MAX_OUTCOMES)
    },
    "ReturnOutcome": {
        "disposition": F("str", required=True, choices=tuple(DispatchReturnDisposition.values)),
        "qty": NUMBER_REQ,
        "new_qc_release_id": F("uuid", required=True, nullable=True),
        "to_location_id": F("uuid", required=True, nullable=True),
    },
}

assert not set(PHASE09_BODIES) & set(BODIES)
BODIES.update(PHASE09_BODIES)
