"""Rules for the PHASE_06 operations PLANNED in docs/api/openapi-draft.yaml 0.16.0-draft (step 06.1).

The operations are contract drafts for step 06.4 and are NOT routed (route parity in ``test_api_contract``
covers implemented paths only and asserts that no planned path is served). These tests pin what 06.4 may not
weaken:

* every PHASE_06 path is planned for 06.4 under an owning-module prefix and only PHASE_06 adds planned paths
  next to the two PHASE_05 operations kept planned in 05.4;
* every operation needs the session and a proposed PHASE_06 permission (deny by default until matrix v6.0,
  proposal N6-1); out-of-scope records answer 404 (BOLA/IDOR);
* mutations carry ``Idempotency-Key``; PATCH and actions on an existing resource carry ``If-Match``;
* blocked operations name decisions that EXIST in the decision register and are not APPROVED (DEC-015 stock
  meaning, DEC-016 snapshot validity, DEC-017 units) and declare 409; rules waiting for a NEW proposal (N6-x)
  declare 409 too;
* business approvals need fresh MFA and every operation sharing a permission shares the flag;
* Gate / acceptance rules visible in the contract: only Warehouse posts a physical receipt and no supply
  operation produces stock (WH-04); Rahkaran is read only (no write operation); a snapshot carries
  ``as_of`` and freshness and availability shows the snapshot date next to the operational figures (stale
  banner); operational quantities are non-negative decimal text with a unit (no negative stock, no float);
  raw cells keep the formula text (WH-05); no price / cost / tax / salary field (Gate);
* the refusal reasons proposed for 06.3 map onto existing top-level error codes;
* the document has no duplicate mapping key (``test_api_phase04_contract`` pins it for the whole file).
"""

from __future__ import annotations

import csv
import re
from typing import Any

from . import openapi_contract as oc

PHASE06_TAGS = {
    "integration-import",
    "integration-reconciliation",
    "warehouse-snapshot",
    "warehouse-stock",
    "material-quality",
    "warehouse-reservation",
    "warehouse-gap",
    "supply-material",
}
PHASE06_STEP = "06.4"
PREFIXES = ("/warehouse/", "/supply/", "/qa/", "/integration/")
PERMISSION = re.compile(r"^(warehouse|supply|qa|integration)\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
DEC = re.compile(r"^DEC-[0-9]{3}$")
PROPOSAL = re.compile(r"^N6-[0-9]+$")
MUTATING = {"post", "put", "patch", "delete"}
SUB_COLLECTIONS = {"revisions", "lines", "eta-revisions"}
KEPT_PLANNED_PHASE05 = {"getProgramMaterialRequirements", "screenCapacity"}
REQUIRED_BLOCKS = {
    "accountSourceSnapshot": {"DEC-016"},
    "createReconciliation": {"DEC-015", "DEC-016"},
    "getWarehouseAvailability": {"DEC-015"},
    "postMaterialReceipt": {"DEC-015", "DEC-017"},
    "postMaterialReturn": {"DEC-015"},
    "postOpeningBalance": {"DEC-015"},
    "approveCountAdjustment": {"DEC-015"},
    "releaseQualityHold": {"DEC-015"},
    "reserveSeparation": {"DEC-015", "DEC-017"},
    "issueSeparation": {"DEC-015"},
    "startRequirementRun": {"DEC-015", "DEC-017"},
}
REQUIRED_PENDING = {
    "createImportProfile": {"N6-7"},
    "proposeImportProfileRevision": {"N6-7"},
    "approveImportProfileRevision": {"N6-7"},
    "createImportBatch": {"N6-7"},
    "listRawCells": {"N6-8"},
    "requestErpAdjustment": {"N6-9"},
    "signOffReconciliation": {"N6-9"},
    "postMaterialReceipt": {"N6-6"},
    "postMaterialReturn": {"N6-12"},
    "postOpeningBalance": {"N6-2"},
    "approveCountAdjustment": {"N6-9"},
    "releaseQualityHold": {"N6-6"},
    "setLotGrade": {"N6-3"},
    "reserveSeparation": {"N6-3", "N6-4"},
    "closeGapCase": {"N6-5"},
    "createSupplier": {"N6-11"},
    "approvePurchaseRequisition": {"N6-11"},
    "createSupplyOrder": {"N6-11"},
    "startRequirementRun": {"N6-13"},
}
# Business approvals (maker-checker) or irreversible postings: fresh MFA (PERMISSION_MATRIX_DRAFT s.14, N6-1).
MFA_PERMISSIONS = {
    "warehouse.snapshot.account",
    "integration.import_profile.approve",
    "integration.reconciliation.signoff",
    "warehouse.opening.post",
    "warehouse.count.approve",
    "qa.material_hold.release",
    "qa.material_grade.set",
    "supply.requisition.approve",
}
EXISTING_TOP_LEVEL = {
    "VALIDATION_FAILED",
    "STATE_TRANSITION_NOT_ALLOWED",
    "ACCESS_DENIED",
    "SELF_APPROVAL_FORBIDDEN",
    "RULE_NOT_APPROVED",
}
FORBIDDEN_PROPERTY = re.compile(
    r"(^|_)(cost|price|prices|tax|vat|salary|wage|rial|toman|amount|value_rial|discount)(_|$)", re.IGNORECASE
)
QTY_PROPERTY = re.compile(r"(^|_)qty$")


def phase06_operations() -> list[tuple[str, str, dict[str, Any]]]:
    return [(p, m, op) for p, m, op in oc.operations() if set(op["tags"]) & PHASE06_TAGS]


def _ops() -> dict[str, dict[str, Any]]:
    return {op["operationId"]: op for _p, _m, op in phase06_operations()}


def _conv() -> dict[str, Any]:
    conv: dict[str, Any] = oc.spec()["x-aleekhan-conventions"]["planned_phase06"]
    return conv


def _param_refs(path: str, op: dict[str, Any]) -> set[str]:
    item = oc.spec()["paths"][path]
    refs = [p.get("$ref", "") for p in item.get("parameters", []) + op.get("parameters", [])]
    return {r.rsplit("/", 1)[-1] for r in refs}


def _decision_status() -> dict[str, str]:
    log = oc.REPO_ROOT / "control" / "decisions" / "DECISION_LOG.csv"
    status: dict[str, str] = {}
    with log.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            status[row["decision_id"]] = row["status"]  # the last row of a decision wins
    return status


def _registered_decisions() -> set[str]:
    ids: set[str] = set()
    for path in (
        oc.REPO_ROOT / "handoff" / "11_PROJECT_MANAGEMENT" / "DECISION_REGISTER.csv",
        oc.REPO_ROOT / "control" / "decisions" / "DECISIONS_ADDENDUM.csv",
        oc.REPO_ROOT / "control" / "decisions" / "DECISION_LOG.csv",
    ):
        with path.open(encoding="utf-8-sig", newline="") as fh:
            ids |= {row["decision_id"].strip() for row in csv.DictReader(fh)}
    return ids


def _schema(name: str) -> dict[str, Any]:
    node: dict[str, Any] = oc.spec()["components"]["schemas"][name]
    return node


def _reachable(nodes: list[Any]) -> set[str]:
    """Schema names reachable from the given request / response nodes."""
    schemas = oc.spec()["components"]["schemas"]
    seen: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            ref = node.get("$ref", "")
            if ref.startswith("#/components/schemas/"):
                name = ref.rsplit("/", 1)[-1]
                if name not in seen:
                    seen.add(name)
                    walk(schemas[name])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(nodes)
    return seen


def _phase06_schema_names() -> set[str]:
    nodes: list[Any] = []
    for _p, _m, op in phase06_operations():
        nodes += [op.get("requestBody", {}), op["responses"]]
    return _reachable(nodes)


def _response_schema(op: dict[str, Any]) -> str:
    for status in ("200", "201", "202"):
        if status in op["responses"]:
            ref: str = op["responses"][status]["content"]["application/json"]["schema"]["$ref"]
            return ref.rsplit("/", 1)[-1]
    raise AssertionError(op["operationId"])


# ------------------------------------------------------------------------------------------- tests
def test_phase06_paths_are_planned_for_06_4_and_only_phase06_is_newly_planned() -> None:
    ops = phase06_operations()
    assert len(ops) == 81
    paths = {p for p, _m, _op in ops}
    assert len(paths) == 68
    for path in paths:
        item = oc.spec()["paths"][path]
        assert oc.is_planned(path), path
        assert item["x-aleekhan-step"] == PHASE06_STEP, path
        assert path.startswith(PREFIXES), path
    kept = {p for p, _m, op in oc.operations() if op["operationId"] in KEPT_PLANNED_PHASE05}
    assert oc.planned_paths() == paths | kept
    tags = {t["name"] for t in oc.spec()["tags"]}
    assert tags >= PHASE06_TAGS
    assert set(_conv()["tags"]) == PHASE06_TAGS and _conv()["step"] == PHASE06_STEP
    assert tuple(_conv()["prefixes"]) == PREFIXES
    assert oc.spec()["info"]["version"] == "0.16.0-draft"


def test_every_phase06_operation_needs_session_and_a_proposed_permission() -> None:
    schemes = set(oc.spec()["components"]["securitySchemes"])
    for path, method, op in phase06_operations():
        sec = op.get("security", oc.spec()["security"])
        assert sec and all(req and set(req) <= schemes for req in sec), (method, path)
        assert PERMISSION.match(op.get("x-aleekhan-permission", "")), op["operationId"]
        assert "N6-1" in op["description"], op["operationId"]  # deny by default until matrix v6.0
        assert {"401", "403", "429"} <= set(op["responses"]), op["operationId"]
        if "{" in path:
            assert "404" in op["responses"], op["operationId"]  # out of scope = 404 (BOLA/IDOR)


def test_phase06_mutations_require_idempotency_and_if_match() -> None:
    assert _conv()["side_effect_free_operations"] == []
    assert set(_conv()["sub_collections"]) == SUB_COLLECTIONS
    for path, method, op in phase06_operations():
        op_id = op["operationId"]
        refs = _param_refs(path, op)
        assert method != "delete", op_id  # removal / cancel is an explicit audited action
        if method not in MUTATING:
            assert "IdempotencyKey" not in refs, op_id
            continue
        assert "IdempotencyKey" in refs, op_id
        assert {"409", "422", "428"} <= set(op["responses"]), op_id
        last = path.rsplit("/", 1)[-1]
        is_action = (
            method == "post" and "{" in path and not last.startswith("{") and last not in SUB_COLLECTIONS
        )
        if method == "patch" or is_action:
            assert "IfMatch" in refs and "412" in op["responses"], op_id


def test_blocked_operations_name_open_registered_decisions() -> None:
    registered, status = _registered_decisions(), _decision_status()
    blocked: dict[str, set[str]] = {}
    for _path, _method, op in phase06_operations():
        decisions = op.get("x-aleekhan-blocked-by")
        if decisions is None:
            continue
        assert decisions, op["operationId"]
        for d in decisions:
            assert DEC.match(d), (op["operationId"], d)
            assert d in registered, (op["operationId"], d)
            assert status.get(d) != "APPROVED", (op["operationId"], d)
        assert "409" in op["responses"], op["operationId"]
        assert "RULE_NOT_APPROVED" in op["description"], op["operationId"]
        assert "x-aleekhan-decided-by" not in op, op["operationId"]
        blocked[op["operationId"]] = set(decisions)
    assert blocked == REQUIRED_BLOCKS
    assert {k: set(v) for k, v in _conv()["blocked_by_decisions"].items()} == REQUIRED_BLOCKS


def test_operations_waiting_for_a_new_proposal_are_refused_until_decided() -> None:
    pending = {
        op["operationId"]: set(op["x-aleekhan-pending-proposal"])
        for _p, _m, op in phase06_operations()
        if "x-aleekhan-pending-proposal" in op
    }
    assert pending == REQUIRED_PENDING
    assert {k: set(v) for k, v in _conv()["pending_new_decisions"].items()} == REQUIRED_PENDING
    ops = _ops()
    for op_id, proposals in pending.items():
        assert all(PROPOSAL.match(p) for p in proposals), op_id
        assert "409" in ops[op_id]["responses"] and "RULE_NOT_APPROVED" in ops[op_id]["description"], op_id


def test_business_approvals_require_fresh_mfa_and_permissions_share_the_flag() -> None:
    flags: dict[str, set[bool]] = {}
    for _path, _method, op in phase06_operations():
        flags.setdefault(op["x-aleekhan-permission"], set()).add(
            bool(op.get("x-aleekhan-mfa-step-up", False))
        )
    assert {p: f for p, f in flags.items() if len(f) > 1} == {}
    assert {p for p, f in flags.items() if True in f} == MFA_PERMISSIONS
    for op_id, op in _ops().items():
        if re.match(r"^(approve|signOff|account|postOpening|release(Quality)|setLot)", op_id):
            assert op.get("x-aleekhan-mfa-step-up") is True, op_id


def test_only_warehouse_posts_receipts_and_supply_never_produces_stock() -> None:
    """WH-04 + Gate «تأیید دریافت فقط Warehouse»: ETA / delivery notice never becomes a receipt."""
    stock_schemas = {"MaterialReceipt", "StockLedgerEntry", "StockPostingResult", "MaterialLot"}
    creators = {
        op["operationId"]
        for _p, method, op in phase06_operations()
        if method == "post" and _response_schema(op) == "MaterialReceipt"
    }
    assert creators == {"postMaterialReceipt"}
    assert _ops()["postMaterialReceipt"]["x-aleekhan-permission"] == "warehouse.receipt.post"
    for _p, _m, op in phase06_operations():
        if "supply-material" in op["tags"]:
            assert op["x-aleekhan-permission"].startswith("supply."), op["operationId"]
            reach = _reachable([op.get("requestBody", {}), op["responses"]])
            assert not reach & stock_schemas, (op["operationId"], reach & stock_schemas)
    # a GAP is closed by Warehouse only; its open quantity is reduced by receipt allocations only
    assert _ops()["closeGapCase"]["x-aleekhan-permission"] == "warehouse.gap.close"
    assert "SUPPLY_ANNOUNCED" in _schema("GapState")["enum"]
    assert "never closes" in _schema("GapState")["description"]
    assert "receipt_allocations" in _schema("GapCase")["properties"]
    line = _schema("SupplyOrderLine")["properties"]
    assert {"announced_qty", "received_qty"} <= set(line)
    assert "warehouse receipts only" in _schema("SupplyOrderLine")["description"]
    assert "WH-04" in _conv()["receipt_rule"]


def test_rahkaran_stays_read_only_and_snapshots_show_their_date() -> None:
    for path, method, _op in phase06_operations():
        assert "rahkaran" not in path.lower(), (method, path)
    erp = _ops()["requestErpAdjustment"]
    assert "no write-back" in erp["summary"]
    assert "task_id" in _schema("ReconciliationFinding")["properties"]
    assert "read only" in _conv()["rahkaran_rule"]
    snap = _schema("SourceSnapshot")
    assert {"as_of", "freshness", "control_totals", "balance_mismatch_count"} <= set(snap["required"])
    avail = _schema("WarehouseAvailabilityPage")
    assert {"snapshot_as_of", "snapshot_stale"} <= set(avail["required"])
    row = _schema("WarehouseAvailabilityRow")["properties"]
    assert {"snapshot_closing_qty", "snapshot_as_of", "snapshot_freshness", "available_qty"} <= set(row)
    # one accounted snapshot per batch (WH-01) and the snapshot is never stock
    assert "exactly once" in _ops()["accountSourceSnapshot"]["summary"]
    assert "never available-to-promise" in _ops()["listSourceSnapshots"]["summary"]
    # no PHASE_06 operation creates snapshot lines or edits a snapshot value
    for _p, method, op in phase06_operations():
        if method in MUTATING:
            assert _schema_name_of_body(op) not in {"SourceSnapshotLine", "SourceSnapshot"}, op["operationId"]


def _schema_name_of_body(op: dict[str, Any]) -> str:
    body = op.get("requestBody")
    if not body:
        return ""
    ref: str = body["content"]["application/json"]["schema"]["$ref"]
    return ref.rsplit("/", 1)[-1]


def test_quantities_are_text_with_a_unit_and_operational_quantities_never_negative() -> None:
    qty = _schema("StockQuantityText")
    assert qty["type"] == "string" and not qty["pattern"].startswith("^-")
    assert re.fullmatch(qty["pattern"], "0012.5") and not re.fullmatch(qty["pattern"], "-1")
    schemas = oc.spec()["components"]["schemas"]
    for name in _phase06_schema_names():
        props = schemas[name].get("properties", {})
        for prop, node in props.items():
            if not QTY_PROPERTY.search(prop):
                continue
            refs = {node.get("$ref", "")} | {alt.get("$ref", "") for alt in node.get("oneOf", [])}
            refs.discard("")
            assert refs, (name, prop)  # never an inline JSON number
            assert refs <= {"#/components/schemas/StockQuantityText", "#/components/schemas/DecimalText"}, (
                name,
                prop,
            )
            assert node.get("type") not in ("number", "integer"), (name, prop)
    # operational ledger / lots / reservations use the non-negative type; signed text only for evidence
    for name, prop in (
        ("StockLedgerEntry", "qty"),
        ("MaterialLot", "on_hand_qty"),
        ("Reservation", "qty"),
        ("SeparationLine", "required_qty"),
        ("GapCase", "qty_open"),
        ("WarehouseAvailabilityRow", "available_qty"),
    ):
        assert schemas[name]["properties"][prop] == {"$ref": "#/components/schemas/StockQuantityText"}, (
            name,
            prop,
        )
    for name in ("StockLedgerEntry", "Reservation", "MaterialLot", "ReceiptLineRequest", "SeparationLine"):
        assert "uom" in schemas[name]["properties"], name
    assert "REVERSAL" in _schema("StockLedgerKind")["enum"]  # corrections are new entries (append-only)


def test_raw_cells_keep_formula_and_cached_value_apart() -> None:
    """WH-05: original cell preserved and traceable next to the normalised value."""
    props = set(_schema("RawCell")["properties"])
    assert {
        "sheet_name",
        "cell_ref",
        "cell_type",
        "raw_value",
        "formula_text",
        "cached_value",
        "normalized_value",
        "transform_rule_version",
        "error_code",
    } == props
    assert _ops()["listRawCells"]["x-aleekhan-permission"] == "integration.raw_cell.read"
    mapping = _schema("ImportTargetField")
    assert "IGNORED_SENSITIVE" in mapping["enum"] and "never stored" in mapping["description"]


def test_no_money_or_personal_field_in_phase06_schemas() -> None:
    schemas = oc.spec()["components"]["schemas"]
    for name in _phase06_schema_names():
        for prop in schemas[name].get("properties", {}):
            assert not FORBIDDEN_PROPERTY.search(prop), (name, prop)
    supplier = set(_schema("Supplier")["properties"])
    assert supplier == {"supplier_id", "code", "name_fa", "rahkaran_party_ref", "status", "row_version"}
    assert "No price" in _conv()["money_rule"]


def test_holds_and_grades_block_reservation_and_only_qa_releases() -> None:
    """WH-02 / WH-03: overbooking, held or ineligible lots refused; QA (not Warehouse) releases a hold."""
    reasons = _conv()["refusal_reasons"]
    assert {
        "INSUFFICIENT_AVAILABLE_STOCK",
        "NEGATIVE_STOCK_REFUSED",
        "LOT_ON_QUALITY_HOLD",
        "LOT_IN_QUARANTINE",
        "LOT_GRADE_INELIGIBLE",
        "GAP_UNCONFIRMED_RECEIPT",
        "SNAPSHOT_ALREADY_ACCOUNTED",
        "QA_RELEASE_NOT_BY_WAREHOUSE",
        "RECEIPT_NOT_BY_SUPPLY",
    } <= set(reasons)
    assert _ops()["releaseQualityHold"]["x-aleekhan-permission"] == "qa.material_hold.release"
    assert _ops()["applyQualityHold"]["x-aleekhan-permission"] == "qa.material_hold.apply"
    assert "x-aleekhan-blocked-by" not in _ops()["applyQualityHold"]  # adding a restriction is always allowed
    assert set(_schema("ReservationState")["enum"]) == {
        "REQUESTED",
        "RESERVED",
        "SHORTAGE",
        "PARTIALLY_ISSUED",
        "ISSUED",
        "CLOSED",
        "RELEASED",
    }
    assert "available_qty" in _schema("MaterialLot")["properties"]
    assert "null while DEC-015" in _schema("MaterialLot")["description"]


def test_proposed_refusal_reasons_use_existing_top_level_codes() -> None:
    conv = oc.spec()["x-aleekhan-conventions"]
    implemented = set(_schema("ErrorCode")["enum"])
    reasons = _conv()["refusal_reasons"]
    assert set(reasons.values()) <= EXISTING_TOP_LEVEL <= implemented
    assert not set(reasons) & implemented  # reasons live in errors[].code, ErrorCode is unchanged
    assert conv["planned_error_codes"] == {}
    assert conv["out_of_scope_phase_06"]
