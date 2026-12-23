"""Request bodies of PHASE_09, part A, as field specs of the shared validator. They mirror the request schemas
of ``docs/api/planned/phase-09.yaml`` (``test_api_phase09_contract`` compares them). The field names are the
arguments of the engine commands, which check the content again."""

from __future__ import annotations

from typing import Final

from platform_core.dispatch.inputs import MAX_LINES, MAX_NUMBER
from platform_core.dispatch.models import SALES_DOC_NO_MAX, FgLocationKind, FgLocationStatus

from ..phase01.common import BODIES, F

UUID_REQ: Final = F("uuid", required=True)
NUMBER_REQ: Final = F("int", required=True, minimum=1, maximum=MAX_NUMBER)


def _lines(nested: str, *, required: bool = True) -> F:
    return F("objlist", required=required, nested=nested, min_items=1, max_items=MAX_LINES)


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
    "FgReasonRequest": {"reason": F("str", required=True, min_len=3, max_len=500)},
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
}

assert not set(PHASE09_BODIES) & set(BODIES)
BODIES.update(PHASE09_BODIES)
