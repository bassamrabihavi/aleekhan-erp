"""PHASE_06 request bodies (contract 0.17.0-draft, step 06.4) as field specs of the shared validator.

They mirror the OpenAPI request schemas (``additionalProperties: false``; ``test_api_phase06_contract``
compares field names, required sets and constraints with docs/api/openapi-draft.yaml). Quantities are
non-negative decimal TEXT (``StockQuantityText``), never a JSON number; the engine checks them again. Item /
location codes are text, never a number. No body carries a price, cost, tax or value field.
"""

from __future__ import annotations

from typing import Final

from ..phase01.common import BODIES, F

QTY: Final = r"^[0-9]{1,18}(\.[0-9]{1,6})?$"  # StockQuantityText
UOM: Final = r"^[A-Z][A-Z0-9_]{0,15}$"  # UomCode
SYSTEM_KEY: Final = r"^[a-z][a-z0-9_]{2,63}$"
LOCATION_CODE: Final = r"^[A-Z0-9][A-Z0-9-]{0,31}$"
SHA256: Final = r"^[0-9a-f]{64}$"
NOTE: Final = F("str", max_len=500)
REASON: Final = F("str", required=True, min_len=3, max_len=500)
QTY_REQ: Final = F("str", required=True, max_len=32, pattern=QTY)
QTY_NULL: Final = F("str", nullable=True, max_len=32, pattern=QTY)
UOM_REQ: Final = F("str", required=True, pattern=UOM)
UUIDS: Final = F("strlist", max_items=500)
LOT_KINDS: Final = ("LOT", "ROLL", "REMNANT")
OWNER_KINDS: Final = ("COMPANY", "CUSTOMER_SUPPLIED")
TARGET_FIELDS: Final = (
    "item_code",
    "item_name",
    "uom_label",
    "store_code",
    "opening_qty",
    "inbound_qty",
    "outbound_qty",
    "closing_qty",
    "document_no",
    "document_date",
    "IGNORED",
    "IGNORED_SENSITIVE",
)
RESOLUTIONS: Final = (
    "EXPLAINED",
    "COUNT_REQUESTED",
    "ERP_ADJUSTMENT_REQUESTED",
    "OPERATIONAL_CORRECTION_REQUESTED",
    "DUPLICATE_SOURCE_ROW",
)

PHASE06_BODIES: Final[dict[str, dict[str, F]]] = {
    # ---------------------------------------------------------------------------- import (page 43)
    "ImportProfileCreateRequest": {
        "code": F("str", required=True, pattern=SYSTEM_KEY),
        "name_fa": F("str", required=True, min_len=2, max_len=200),
        "target": F(
            "str", required=True, choices=("RAHKARAN_STOCK_SNAPSHOT", "RAHKARAN_ITEM_LIST", "LEGACY_WH_RAW")
        ),
    },
    "HeaderMapping": {
        "source_header": F("str", required=True, min_len=1, max_len=200),
        "target_field": F("str", required=True, choices=TARGET_FIELDS),
    },
    "UnitDeclaration": {
        "source_label": F("str", required=True, min_len=1, max_len=64),
        "uom": UOM_REQ,
    },
    "ImportProfileRevisionCreateRequest": {
        "sheet_name": F("str", required=True, min_len=1, max_len=100),
        "header_row": F("int", required=True, minimum=1, maximum=1000),
        "header_mappings": F("objlist", required=True, nested="HeaderMapping", min_items=1, max_items=100),
        "unit_declarations": F("objlist", required=True, nested="UnitDeclaration", max_items=200),
        "change_reason": REASON,
    },
    "ImportBatchCreateRequest": {
        "import_profile_revision_id": F("uuid", required=True),
        "document_revision_id": F("uuid", required=True),
        "expected_sha256": F("str", required=True, pattern=SHA256),
        "source_as_of": F("ts", nullable=True),
    },
    # ---------------------------------------------------------------------------- reconciliation (page 44)
    "ReconciliationCreateRequest": {"source_snapshot_id": F("uuid", required=True)},
    "FindingDecisionRequest": {
        "resolution_type": F("str", required=True, choices=RESOLUTIONS),
        "note": REASON,
    },
    # ---------------------------------------------------------------------------- stock (page 49)
    "WarehouseLocationCreateRequest": {
        "code": F("str", required=True, pattern=LOCATION_CODE),
        "name_fa": F("str", required=True, min_len=1, max_len=200),
        "kind": F("str", required=True, choices=("WAREHOUSE", "ZONE", "RACK", "BIN")),
        "parent_id": F("uuid", required=True, nullable=True),
        "is_quarantine_area": F("bool"),
    },
    "ReceiptLineRequest": {
        "material_id": F("uuid", required=True),
        "lot_no": F("str", required=True, min_len=1, max_len=64),
        "lot_kind": F("str", required=True, choices=LOT_KINDS),
        "qty": QTY_REQ,
        "uom": UOM_REQ,
        "to_location_id": F("uuid", required=True),
        "expiry_date": F("date", nullable=True),
        "owner_kind": F("str", required=True, choices=OWNER_KINDS),
        "owner_customer_id": F("uuid", nullable=True),
        "nominal_qty": QTY_NULL,
        "usable_qty": QTY_NULL,
        "supply_order_line_id": F("uuid", nullable=True),
        "physical_tag": F("str", nullable=True, max_len=64),
    },
    "MaterialReceiptCreateRequest": {
        "supply_order_id": F("uuid", nullable=True),
        "external_ref": F("str", nullable=True, max_len=64),
        "received_at": F("ts", required=True),
        "lines": F("objlist", required=True, nested="ReceiptLineRequest", min_items=1, max_items=100),
        "note": NOTE,
    },
    "StockMoveRequest": {
        "material_lot_id": F("uuid", required=True),
        "qty": QTY_REQ,
        "uom": UOM_REQ,
        "from_location_id": F("uuid", required=True),
        "to_location_id": F("uuid", required=True),
        "reason": REASON,
    },
    "MaterialReturnRequest": {
        "material_lot_id": F("uuid", required=True),
        "serial_id": F("uuid", required=True),
        "qty": QTY_REQ,
        "uom": UOM_REQ,
        "to_location_id": F("uuid", required=True),
        "as_remnant": F("bool", required=True),
        "remnant_usable_qty": QTY_NULL,
        "reason": REASON,
    },
    "OpeningBalanceRequest": {
        "method": F("str", required=True, choices=("PHYSICAL_COUNT", "SNAPSHOT_UNLOTTED")),
        "cycle_count_id": F("uuid", nullable=True),
        "source_snapshot_id": F("uuid", nullable=True),
        "location_id": F("uuid", nullable=True),  # DEC-095 (c): SNAPSHOT_UNLOTTED (WAREHOUSE level)
        "reason": REASON,
    },
    "CycleCountCreateRequest": {
        "kind": F("str", required=True, choices=("OPENING", "CYCLE", "AD_HOC")),
        "scope_location_id": F("uuid", nullable=True),
        "scope_material_ids": UUIDS,
        "blind": F("bool"),
        "note": NOTE,
    },
    "CountLineRequest": {
        "material_id": F("uuid", required=True),
        "material_lot_id": F("uuid", nullable=True),
        "location_id": F("uuid", required=True),
        "counted_qty": QTY_REQ,
        "uom": UOM_REQ,
    },
    # ---------------------------------------------------------------------------- quality (page 24)
    "QualityHoldCreateRequest": {"material_lot_id": F("uuid", required=True), "reason": REASON},
    "QualityHoldReleaseRequest": {
        "disposition": F("str", required=True, choices=("RELEASE", "REJECT_LOT")),
        "note": REASON,
    },
    "LotGradeRequest": {"grade_text": F("str", required=True, min_len=1, max_len=64), "note": NOTE},
    # ---------------------------------------------------------------------------- separation / GAP (18 / 19)
    "SeparationCreateRequest": {"serial_id": F("uuid", required=True), "note": NOTE},
    "SeparationReserveRequest": {"separation_line_ids": UUIDS, "note": NOTE},
    "IssueItem": {"reservation_id": F("uuid", required=True), "qty": QTY_REQ},
    "SeparationIssueRequest": {
        "items": F("objlist", required=True, nested="IssueItem", min_items=1, max_items=500),
        "note": NOTE,
    },
    "GapCaseCreateRequest": {
        "separation_line_id": F("uuid", nullable=True),
        "serial_id": F("uuid", required=True),
        "material_id": F("uuid", required=True),
        "qty": QTY_REQ,
        "uom": UOM_REQ,
        "note": NOTE,
    },
    # 06.8 GAP allocation (DEC-098 (a)): part of one posted RECEIPT entry, in the GAP's unit
    "GapReceiptAllocationRequest": {
        "receipt_entry_id": F("uuid", required=True),
        "qty": QTY_REQ,
        "uom": UOM_REQ,
    },
    # ---------------------------------------------------------------------------- 06.6 input needs
    "WarehouseInputNeedResolveRequest": {
        "outcome": F("str", required=True, choices=("RESOLVED", "DISMISSED")),
        "note": REASON,
    },
}

BODIES.update(PHASE06_BODIES)
