"""06.4 contract parity of the PHASE_06 endpoints with docs/api/openapi-draft.yaml (0.21.0-draft; 06.6 adds
the warehouse input freshness / input-need operations; 06.8 moves the APPROVED DEC-015 (a) / DEC-016 (c) to
``x-aleekhan-decided-by`` and grants matrix v6.1; the 06.8 final wiring moves DEC-096 (a), DEC-098 (a),
DEC-017 (b), DEC-101 (a) and DEC-106 (a) as well - no PHASE_06 operation is blocked any more - and grants
matrix v6.2).

Successor of ``test_api_contract_planned_phase06`` (06.1 planned rules): 69 of the 87 PHASE_06 operations are
IMPLEMENTED (06.8 GAP allocation: + allocateGapReceipt, listGapReceiptCandidates), so the rules pin what is
served:

* the 18 operations kept PLANNED (supply engine of DEC-104, requirement-run list / start, batch re-validation,
  ERP adjustment task, location update) carry ``x-aleekhan-planned-reason`` and are not routed; every other
  PHASE_06 path is routed under its owning-module prefix with exactly its contract permission;
* session + matrix v6.0 permission everywhere (DEC-094 APPROVED = ``x-aleekhan-decided-by``); the seeded
  permission catalogue == the operations' permissions, MFA flags and holders (matrix v6.2, 0061: two
  WITHHELD grants held by nobody); approvals / QA decisions need fresh MFA;
* rule gates == the engine (``warehouse/gates.py``): ``x-aleekhan-blocked-by`` = the CLOSED decisions of the
  operation's gate (06.8 final: none), ``x-aleekhan-decided-by`` = DEC-094 + the APPROVED open ones (every
  PHASE_06 P0 decision); no ``x-aleekhan-provisional-by`` left (06.8); no
  ``x-aleekhan-pending-proposal`` left; P1 / P2 recommended
  options not yet asked are named by ``x-aleekhan-recommended-option`` (registered, not APPROVED);
* mutations carry ``Idempotency-Key``; PATCH and actions on an existing record carry ``If-Match``;
  request-body specs (``api/phase06/bodies``) == the OpenAPI request schemas; raw cells are an offset
  page with bounds (REV-0635) and the stale banner names threshold_hours / threshold_basis / flags;
* no money / tax / cost field; quantities are text with a unit; refusal reasons == the engine catalogue
  (``ErrorCode`` unchanged); only Warehouse posts a receipt; Rahkaran read only;
* real sessions on EVERY implemented operation: no Idempotency-Key 428, missing / weak / malformed If-Match
  428 / 412 / 400, an unknown record 404 (409 RULE_NOT_APPROVED for a gated one; never 500), and the role x
  operation grid of matrix v6.0 - each response validated against the contract.
"""

from __future__ import annotations

import csv
import re
import uuid
from typing import Any

import pytest

from platform_core.api import permissions
from platform_core.api.phase01.common import BODIES, F
from platform_core.api.phase06.bodies import PHASE06_BODIES
from platform_core.engine import rules
from platform_core.identity.models import Permission, RolePermission
from platform_core.tests.phase08_world import planned_block
from platform_core.warehouse import gates
from platform_core.warehouse.refusals import REASON_CODE

from . import openapi_contract as oc
from .authz_urls import production_routes
from .phase01_api import code, session_client, superuser, with_roles
from .test_api_phase02_contract import _check_field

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
PREFIXES = ("/warehouse/", "/supply/", "/qa/", "/integration/")
PERMISSION = re.compile(r"^(warehouse|supply|qa|integration)\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
DEC = re.compile(r"^DEC-[0-9]{3}$")
MUTATING = {"post", "put", "patch", "delete"}
SUB_COLLECTIONS = {"revisions", "lines", "eta-revisions"}
SUPPLY_PLANNED = {
    "listSuppliers",
    "createSupplier",
    "listPurchaseRequisitions",
    "createPurchaseRequisition",
    "getPurchaseRequisition",
    "approvePurchaseRequisition",
    "cancelPurchaseRequisition",
    "listSupplyOrders",
    "createSupplyOrder",
    "getSupplyOrder",
    "recordSupplierEta",
    "announceSupplyDelivery",
    "cancelSupplyOrder",
}
KEPT_PLANNED = SUPPLY_PLANNED | {
    "validateImportBatch",
    "requestErpAdjustment",
    "updateWarehouseLocation",
    "listRequirementRuns",
    "startRequirementRun",
}
# the engine's CLOSED decisions per routed operation (06.8 final wiring: every PHASE_06 P0 decision is
# APPROVED and open - DEC-015 (a), DEC-016 (c), DEC-095 (c), DEC-096 (a), DEC-097 (a), DEC-098 (a),
# DEC-017 (b), DEC-101 (a), DEC-106 (a); the P1 / P2 decisions gate no operation)
BLOCKED: dict[str, set[str]] = {}
# 06.8: DEC-015 is APPROVED (a) - no PROVISIONAL decision is left on a PHASE_06 operation
PROVISIONAL: dict[str, set[str]] = {}
USABLE_WITH_DEC015 = {"postMaterialReturn", "approveCountAdjustment", "releaseQualityHold", "issueSeparation",
                      "getWarehouseAvailability", "postOpeningBalance", "accountSourceSnapshot",
                      "createReconciliation", "postMaterialReceipt", "reserveSeparation", "setLotGrade",
                      "closeGapCase", "cancelGapCase", "allocateGapReceipt", "listRawCells"}  # fmt: skip
# decisions APPROVED by the employer that decide an operation besides DEC-094 (x-aleekhan-decided-by): DEC-095
# option (c) (06.4, card 2026-12-22 13:33 UTC); DEC-015 option (a) (card 2026-12-23 10:32 UTC) and DEC-016
# option (c) (card 2026-12-23 11:30 UTC), 06.8
_DEC015_OPS = (
    "postMaterialReceipt",
    "postMaterialReturn",
    "postOpeningBalance",
    "approveCountAdjustment",
    "releaseQualityHold",
    "reserveSeparation",
    "issueSeparation",
    "getWarehouseAvailability",
    "createReconciliation",
)
DECIDED: dict[str, set[str]] = {op: {"DEC-015"} for op in _DEC015_OPS}
DECIDED["postOpeningBalance"] |= {"DEC-095"}
DECIDED["createReconciliation"] |= {"DEC-016"}
DECIDED["accountSourceSnapshot"] = {"DEC-016"}
DECIDED["reserveSeparation"] |= {"DEC-097"}  # 06.8: option (a), card 2026-12-23 11:46 UTC
# 06.8 final wiring (cards 2026-12-24 04:34 .. 04:36 UTC): DEC-017 (b), DEC-096 (a), DEC-098 (a), DEC-101 (a)
DECIDED["postMaterialReceipt"] |= {"DEC-017"}
DECIDED["reserveSeparation"] |= {"DEC-017", "DEC-096"}
DECIDED["setLotGrade"] = {"DEC-096"}
DECIDED["closeGapCase"] = {"DEC-098"}
DECIDED["cancelGapCase"] = {"DEC-098"}
# 06.8 GAP allocation (DEC-098 (a)): a receipt lowers / closes the GAP; its lot matches exactly (DEC-096 a)
DECIDED["allocateGapReceipt"] = {"DEC-096", "DEC-098"}
DECIDED["listRawCells"] = {"DEC-101"}
# the planned run (not routed) names its three APPROVED gate decisions (no DEC-094: its permission is
# withheld)
PLANNED_RUN_DECIDED = ["DEC-015", "DEC-017", "DEC-106"]
RECOMMENDED = {
    "createImportProfile": {"DEC-100"},
    "proposeImportProfileRevision": {"DEC-100", "DEC-103"},
    "approveImportProfileRevision": {"DEC-100"},
    "createImportBatch": {"DEC-100", "DEC-103"},
    "createReconciliation": {"DEC-102"},
    "signOffReconciliation": {"DEC-102"},
    "approveCountAdjustment": {"DEC-102"},
    "postMaterialReceipt": {"DEC-099"},
    "releaseQualityHold": {"DEC-099"},
    "postMaterialReturn": {"DEC-105"},
}
MFA_PERMISSIONS = {
    "warehouse.snapshot.account",
    "integration.import_profile.approve",
    "integration.reconciliation.signoff",
    "warehouse.opening.post",
    "warehouse.count.approve",
    "qa.material_hold.release",
    "qa.material_grade.set",
}
NESTED_BODIES = {"HeaderMapping", "UnitDeclaration", "ReceiptLineRequest", "IssueItem"}
FORBIDDEN_PROPERTY = re.compile(
    r"(^|_)(cost|price|prices|tax|vat|salary|wage|rial|toman|amount|value_rial|discount)(_|$)", re.IGNORECASE
)
QTY_PROPERTY = re.compile(r"(^|_)qty$")
OA, MGT, WHO, WHM, QAI = (
    "owner_admin",
    "management_viewer",
    "warehouse_officer",
    "warehouse_manager",
    "qa_inspector",
)
SUPO, SUPM, DIO, PO, PM, CM = (
    "supply_officer",
    "supply_manager",
    "data_integration_officer",
    "planning_officer",
    "production_manager",
    "commercial_manager",
)
# matrix v6.0 (DEC-094 APPROVED, PERMISSION_MATRIX_DRAFT section 14) for the routed operations - pinned
# independently of migrations 0054 / 0060 / 0061; matrix v6.1 (0060, 06.8, DEC-015 (a) APPROVED) granted
# warehouse.issue.post and warehouse.opening.post, matrix v6.2 (0061, DEC-017 (b) APPROVED)
# warehouse.receipt.post and split warehouse.gap.cancel (DEC-098 (a): warehouse_manager only) off
# warehouse.gap.close; the four cells of the quality manager come from matrix
# v8.0 (DEC-143), the release of a hold among them (REV-1286); the still WITHHELD run is held by nobody
QM = "quality_manager"
GRANTS: dict[str, set[str]] = {
    "warehouse.snapshot.read": {OA, MGT, WHO, WHM, SUPO, SUPM, DIO, PO, PM},
    "warehouse.snapshot.account": {OA, WHM},
    "integration.import.read": {OA, WHO, WHM, SUPO, DIO, PO},
    "integration.import.upload": {DIO},
    "integration.import_profile.manage": {DIO},
    "integration.import_profile.approve": {OA, WHM},
    "integration.raw_cell.read": {OA, WHM, DIO},
    "integration.reconciliation.read": {OA, MGT, WHO, WHM, QAI, SUPO, DIO, PO, PM},
    "integration.reconciliation.manage": {WHO, WHM, DIO},
    "integration.reconciliation.signoff": {OA, WHM},
    "warehouse.stock.read": {OA, MGT, WHO, WHM, QAI, QM, SUPO, SUPM, DIO, PO, PM, CM},
    "warehouse.location.manage": {WHO, WHM},
    "warehouse.receipt.post": {WHO, WHM},
    "warehouse.stock.move": {WHO, WHM},
    "warehouse.issue.post": {WHO, WHM},
    "warehouse.opening.post": {OA, WHM},
    "warehouse.count.manage": {WHO, WHM},
    "warehouse.count.approve": {OA, WHM},
    "qa.material_hold.read": {OA, MGT, WHO, WHM, QAI, QM, SUPO, PO, PM},
    "qa.material_hold.apply": {WHO, WHM, QAI},
    "qa.material_hold.release": {QM},
    "qa.material_grade.set": {QM},
    "warehouse.reservation.read": {OA, MGT, WHO, WHM, SUPO, PO, PM, CM},
    "warehouse.reservation.request": {WHO, WHM, PO},
    "warehouse.reservation.confirm": {WHO, WHM},
    "warehouse.gap.read": {OA, MGT, WHO, WHM, SUPO, SUPM, PO, PM, CM},
    "warehouse.gap.manage": {WHO, WHM},
    "warehouse.gap.close": {WHO, WHM},
    "warehouse.gap.cancel": {WHM},  # matrix v6.2 (0061): DEC-098 (a), the warehouse manager cancels
    "supply.requirement.read": {OA, MGT, WHM, SUPO, SUPM, PO},
}
GRID_ROLES = (OA, MGT, WHO, WHM, QAI, QM, SUPO, SUPM, DIO, PO, PM, CM, "employee")


def all_phase06_operations() -> list[tuple[str, str, dict[str, Any]]]:
    return [(p, m, op) for p, m, op in oc.operations() if set(op["tags"]) & PHASE06_TAGS]


def phase06_operations() -> list[tuple[str, str, dict[str, Any]]]:
    return [o for o in all_phase06_operations() if o[2]["operationId"] not in KEPT_PLANNED]


def _ops() -> dict[str, dict[str, Any]]:
    return {op["operationId"]: op for _p, _m, op in phase06_operations()}


def _conv() -> dict[str, Any]:
    conv: dict[str, Any] = oc.spec()["x-aleekhan-conventions"]["implemented_phase06"]
    return conv


def _param_refs(path: str, op: dict[str, Any]) -> set[str]:
    item = oc.spec()["paths"][path]
    refs = [p.get("$ref", "") for p in item.get("parameters", []) + op.get("parameters", [])]
    return {r.rsplit("/", 1)[-1] for r in refs}


def _decision_status() -> dict[str, str]:
    log = oc.REPO_ROOT / "control" / "decisions" / "DECISION_LOG.csv"
    with log.open(encoding="utf-8", newline="") as fh:
        return {row["decision_id"]: row["status"] for row in csv.DictReader(fh)}  # last row wins


def _registered() -> set[str]:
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
    schemas = oc.spec()["components"]["schemas"]
    seen: set[str] = set()
    todo = list(nodes)
    while todo:
        node = todo.pop()
        if isinstance(node, dict):
            ref = node.get("$ref", "")
            if ref.startswith("#/components/schemas/"):
                name = ref.rsplit("/", 1)[-1]
                if name not in seen:
                    seen.add(name)
                    todo.append(schemas[name])
            todo.extend(node.values())
        elif isinstance(node, list):
            todo.extend(node)
    return seen


# ---------------------------------------------------------------------------------------- static rules
def test_phase06_operations_are_implemented_except_the_kept_planned() -> None:
    every = all_phase06_operations()
    # 06.6: + getWarehouseInputFreshness, listWarehouseInputNeeds, getWarehouseInputNeed,
    #       resolveWarehouseInputNeed
    # 06.8 GAP allocation: + allocateGapReceipt, listGapReceiptCandidates
    assert len(every) == 87 and len(phase06_operations()) == 69
    planned = oc.planned_paths()
    for path, _m, op in every:
        item = oc.spec()["paths"][path]
        assert path.startswith(PREFIXES), path
        if op["operationId"] in KEPT_PLANNED:
            assert path in planned and item["x-aleekhan-step"] == "06.4", path
            assert len(item.get("x-aleekhan-planned-reason", "")) > 40, path
        else:
            assert path not in planned and "x-aleekhan-step" not in item, path
    assert {op["operationId"] for p, _m, op in every if p in planned} == KEPT_PLANNED
    assert oc.spec()["info"]["version"] == "0.22.0-draft"


def test_contract_conventions_name_the_phase06_rules() -> None:
    conv = oc.spec()["x-aleekhan-conventions"]
    assert "planned_phase06" not in conv
    impl = _conv()
    assert set(impl["tags"]) == PHASE06_TAGS and impl["step"] == "06.4"
    assert tuple(impl["prefixes"]) == PREFIXES
    assert impl["side_effect_free_operations"] == []
    assert set(impl["sub_collections"]) == SUB_COLLECTIONS
    assert set(impl["planned_operations"]) == KEPT_PLANNED
    assert all(len(v) > 40 for v in impl["planned_operations"].values())
    assert {k: set(v) for k, v in impl["blocked_by_decisions"].items()} == BLOCKED
    assert {k: set(v) for k, v in impl["provisional_operations"].items()} == PROVISIONAL
    assert {k: set(v) for k, v in impl["decided_operations"].items()} == DECIDED
    assert {k: set(v) for k, v in impl["recommended_option_operations"].items()} == RECOMMENDED
    # 08.3c (DEC-151): one reason waits in the planned contract of PHASE_08 until the integration
    waiting = planned_block()["refusal_reasons_added_to_phase06"]
    assert conv["phase06_refusal_reasons"] | waiting == {r.value: c.value for r, c in REASON_CODE.items()}
    assert set(waiting) == {"LOT_INSPECTION_REQUIRED"}
    implemented = set(_schema("ErrorCode")["enum"])
    assert set(conv["phase06_refusal_reasons"].values()) <= implemented
    assert not set(conv["phase06_refusal_reasons"]) & implemented  # reasons live in errors[].code
    assert conv["planned_error_codes"] == {}


def test_every_phase06_operation_needs_session_and_a_matrix_v6_permission() -> None:
    schemes = set(oc.spec()["components"]["securitySchemes"])
    status, registered = _decision_status(), _registered()
    seen: dict[str, dict[str, set[str]]] = {"blocked": {}, "provisional": {}, "recommended": {}}
    for path, method, op in phase06_operations():
        op_id = op["operationId"]
        sec = op.get("security", oc.spec()["security"])
        assert sec and all(req and set(req) <= schemes for req in sec), op_id
        assert PERMISSION.match(op.get("x-aleekhan-permission", "")), op_id
        assert op["x-aleekhan-permission"] in GRANTS, op_id
        assert {"401", "403", "429"} <= set(op["responses"]), op_id
        if "{" in path or method == "post":
            assert "404" in op["responses"], op_id  # out of scope / unknown reference = 404 (BOLA)
        assert "x-aleekhan-pending-proposal" not in op, op_id
        assert "deny by default; no role holds it" not in op["description"], op_id
        assert "PENDING NEW DECISION" not in op["description"], op_id
        assert op["x-aleekhan-decided-by"] == ["DEC-094", *sorted(DECIDED.get(op_id, ()))], op_id
        assert "x-aleekhan-provisional-by" not in op, op_id  # 06.8: none left
        assert all(status[d] == "APPROVED" for d in op["x-aleekhan-decided-by"]), op_id
        for key, marker in (
            ("blocked", "x-aleekhan-blocked-by"),
            ("provisional", "x-aleekhan-provisional-by"),
            ("recommended", "x-aleekhan-recommended-option"),
        ):
            for d in op.get(marker, []):
                assert DEC.match(d) and d in registered, (op_id, d)
                assert status.get(d) != "APPROVED", (op_id, d)
                seen[key].setdefault(op_id, set()).add(d)
        for d in op.get("x-aleekhan-provisional-by", []):
            assert status[d] == "PROVISIONAL", (op_id, d)
        if "x-aleekhan-blocked-by" in op:
            assert "409" in op["responses"] and "RULE_NOT_APPROVED" in op["description"], op_id
    assert seen["blocked"] == BLOCKED
    assert seen["provisional"] == PROVISIONAL
    assert seen["recommended"] == RECOMMENDED


def test_contract_markers_equal_the_engine_rule_gates() -> None:
    """REV-0636 / 06.8 final wiring: every PHASE_06 P0 decision is APPROVED by the employer and its registry
    line is open (``x-aleekhan-decided-by``); no gate of an operation is closed (``x-aleekhan-blocked-by`` is
    gone); the planned requirement run names its three decisions."""
    opened = {
        "DEC-015",
        "DEC-016",
        "DEC-095",
        "DEC-097",
        "DEC-096",
        "DEC-098",
        "DEC-017",
        "DEC-101",
        "DEC-106",
    }
    phase07 = {  # 07.3 / 07.4, work ahead: checked one by one in test_engine_rules_state
        "DEC-113",
        "DEC-114",
        "DEC-115",
        "DEC-116",
        "DEC-117",
        "DEC-119",
        "DEC-120",
        "DEC-121",
        "DEC-124",
    }
    assert {d: gates.DECISION_STATE[d] for d in opened} == dict.fromkeys(opened, "APPROVED")
    # the registry also opens DEC-011 (PHASE_04 engine: the signed time-study method sheet), not a PHASE_06
    # gate
    assert dict(rules.APPROVED_RULE_DECISIONS).keys() == opened | phase07 | {"DEC-011"}
    assert {d: _decision_status()[d] for d in opened} == dict.fromkeys(opened, "APPROVED")
    ops = _ops()
    for op_id, decisions in gates.OPERATION_GATES.items():
        if op_id not in ops:
            assert op_id in {"reverseEntry"} | KEPT_PLANNED, op_id  # reverseEntry: no contract operation
            continue
        op = ops[op_id]
        assert set(op.get("x-aleekhan-blocked-by", [])) == set(gates.closed_decisions(op_id)), op_id
        decided = set(op.get("x-aleekhan-decided-by", [])) - {"DEC-094"}  # DEC-015 / 016 / 095 APPROVED
        assert set(op.get("x-aleekhan-blocked-by", [])) | set(op.get("x-aleekhan-provisional-by", [])) | (
            decided
        ) == set(decisions), op_id
    for op_id in USABLE_WITH_DEC015:
        assert gates.closed_decisions(op_id) == [] and "x-aleekhan-blocked-by" not in ops[op_id], op_id
    assert {op for op in gates.OPERATION_GATES if gates.closed_decisions(op)} == set()
    run = {op["operationId"]: op for _p, _m, op in all_phase06_operations()}["startRequirementRun"]
    assert run["x-aleekhan-decided-by"] == PLANNED_RUN_DECIDED
    assert PLANNED_RUN_DECIDED == list(gates.OPERATION_GATES["startRequirementRun"])
    assert "x-aleekhan-blocked-by" not in run and "x-aleekhan-pending-proposal" not in run
    assert all(_decision_status()[d] == "APPROVED" for d in PLANNED_RUN_DECIDED)


def test_phase06_mutations_require_idempotency_and_if_match() -> None:
    for path, method, op in phase06_operations():
        op_id = op["operationId"]
        refs = _param_refs(path, op)
        assert method != "delete", op_id
        if method not in MUTATING:
            assert "IdempotencyKey" not in refs, op_id
            continue
        assert "IdempotencyKey" in refs, op_id
        assert {"409", "422", "428"} <= set(op["responses"]), op_id
        last = path.rsplit("/", 1)[-1]
        is_action = (
            method == "post" and "{" in path and not last.startswith("{") and last not in SUB_COLLECTIONS
        )
        assert ("IfMatch" in refs) is (method == "patch" or is_action), op_id
        if "IfMatch" in refs:
            assert "412" in op["responses"], op_id
    assert set(_conv()["idempotent_postings"]) == {
        "postMaterialReceipt",
        "moveStock",
        "postMaterialReturn",
        "postOpeningBalance",
        "issueSeparation",
    }


def test_business_approvals_require_fresh_mfa_and_permissions_share_the_flag() -> None:
    flags: dict[str, set[bool]] = {}
    for _path, _method, op in phase06_operations():
        flags.setdefault(op["x-aleekhan-permission"], set()).add(
            bool(op.get("x-aleekhan-mfa-step-up", False))
        )
    assert {p: f for p, f in flags.items() if len(f) > 1} == {}
    assert {p for p, f in flags.items() if True in f} == MFA_PERMISSIONS


def _phase06_schema_names() -> set[str]:
    nodes: list[Any] = []
    for _p, _m, op in phase06_operations():
        nodes += [op.get("requestBody", {}), op["responses"]]
    return _reachable(nodes)


def test_no_money_field_and_quantities_are_text_with_a_unit() -> None:
    schemas = oc.spec()["components"]["schemas"]
    for name in _phase06_schema_names():
        for prop, node in schemas[name].get("properties", {}).items():
            assert not FORBIDDEN_PROPERTY.search(prop), (name, prop)
            if QTY_PROPERTY.search(prop):
                refs = {node.get("$ref", "")} | {alt.get("$ref", "") for alt in node.get("oneOf", [])}
                refs.discard("")
                assert refs and refs <= {
                    "#/components/schemas/StockQuantityText",
                    "#/components/schemas/DecimalText",
                }, (name, prop)
    for _p, _m, op in phase06_operations():
        for resp in op["responses"].values():
            for media in resp.get("content", {}):
                assert media == "application/json", (op["operationId"], media)
    for name in ("StockLedgerEntry", "Reservation", "MaterialLot", "ReceiptLineRequest", "SeparationLine"):
        assert "uom" in schemas[name]["properties"], name


def test_only_warehouse_posts_receipts_and_rahkaran_stays_read_only() -> None:
    ops = _ops()
    assert ops["postMaterialReceipt"]["x-aleekhan-permission"] == "warehouse.receipt.post"
    for path, _m, op in all_phase06_operations():
        assert "rahkaran" not in path.lower(), path
        if "supply-material" in op["tags"] and op["operationId"] in ops:
            reach = _reachable([op.get("requestBody", {}), op["responses"]])
            assert not reach & {"MaterialReceipt", "StockLedgerEntry", "StockPostingResult"}, op[
                "operationId"
            ]
    assert "read only" in _conv()["rahkaran_rule"]
    assert "WH-04" in _conv()["receipt_rule"]


def test_raw_cells_bounds_and_stale_banner_fields() -> None:
    """REV-0635 bounds in the contract; 06.3 R1 banner fields (threshold_hours, threshold_basis, flags)."""
    op = _ops()["listRawCells"]
    params = {p["name"]: p["schema"] for p in op["parameters"] if "name" in p}
    assert params["offset"] == {"type": "integer", "minimum": 0, "default": 0}
    assert params["limit"] == {"type": "integer", "minimum": 1, "maximum": 100, "default": 100}
    assert set(_schema("RawCellPage")["required"]) == {"items", "offset", "limit", "next_offset"}
    banner = _schema("SnapshotBanner")
    assert {
        "as_of",
        "freshness",
        "threshold_hours",
        "threshold_basis",
        "threshold_configured",
        "flags",
        "blocked_by_decisions",
    } <= set(banner["required"])
    assert "TECHNICAL_DEFAULT" in _schema("SnapshotThresholdBasis")["enum"]
    assert "PARAMETER" in _schema("SnapshotThresholdBasis")["enum"]
    assert _schema("SnapshotFlag")["enum"] == ["SAME_AS_OF"]
    assert _schema("SourceSnapshotPage")["properties"]["banner"] == {
        "$ref": "#/components/schemas/SnapshotBanner"
    }
    assert "flags" in _schema("SourceSnapshot")["required"]
    assert _schema("WarehouseAvailability")["properties"]["snapshot"]["$ref"].endswith("SnapshotBanner")


# ---------------------------------------------------------------------------------------- body parity
def _phase06_body_names() -> set[str]:
    names: set[str] = set()
    for _p, _m, op in phase06_operations():
        ref = (
            op.get("requestBody", {})
            .get("content", {})
            .get("application/json", {})
            .get("schema", {})
            .get("$ref")
        )
        if ref:
            names.add(ref.rsplit("/", 1)[-1])
    return names


def test_request_body_specs_equal_the_openapi_request_schemas() -> None:
    names = _phase06_body_names() | NESTED_BODIES
    assert names <= set(BODIES), sorted(names - set(BODIES))
    assert set(PHASE06_BODIES) <= names, sorted(set(PHASE06_BODIES) - names)
    for name in sorted(names):
        schema = _schema(name)
        assert schema.get("additionalProperties") is False, name
        props = schema["properties"]
        assert set(BODIES[name]) == set(props), (name, sorted(set(BODIES[name]) ^ set(props)))
        assert {k for k, f in BODIES[name].items() if f.required} == set(schema.get("required", [])), name
        for prop, spec in BODIES[name].items():
            _check(f"{name}.{prop}", spec, props[prop])


def _check(where: str, spec: F, schema: dict[str, Any]) -> None:
    _check_field(where, spec, schema)


def _template(route: str) -> str:
    return re.sub(r"<(?:[a-z]+:)?([a-z_]+)>", lambda m: "{" + m.group(1) + "}", route)


def test_every_phase06_operation_is_routed_with_its_contract_permission() -> None:
    routed = {_template(route).removeprefix("api/v1"): view for route, view in production_routes()}
    for path, method, op in phase06_operations():
        view = routed[path]
        assert hasattr(view, method), (method, path)
        assert set(view.permission_classes) == {permissions.ScopedPermission}, op["operationId"]
        unsafe = method in MUTATING
        action = view.write_action if unsafe and view.write_action else view.required_action
        assert action == op["x-aleekhan-permission"], (op["operationId"], action)
        if unsafe:
            assert view.idempotent is True, op["operationId"]
    for path, _m, op in all_phase06_operations():
        if op["operationId"] in KEPT_PLANNED:
            assert path not in routed, path


@pytest.mark.django_db
def test_seeded_phase06_permissions_equal_the_operations_mfa_flags_and_holders() -> None:
    operations: dict[str, set[bool]] = {}
    for _p, _m, op in phase06_operations():
        operations.setdefault(op["x-aleekhan-permission"], set()).add(
            bool(op.get("x-aleekhan-mfa-step-up", False))
        )
    seeded = {p.action: p.mfa_step_up for p in Permission.objects.filter(decision_id="DEC-094")}
    assert len(seeded) == 37
    # matrix v6.2 (0061): DEC-098 (a) adds exactly one row, the manager's GAP cancel
    added = {p.action: p.mfa_step_up for p in Permission.objects.filter(decision_id="DEC-098")}
    assert added == {"warehouse.gap.cancel": False}
    seeded |= added
    assert {a: {seeded[a]} for a in operations} == operations
    held: dict[str, set[str]] = {a: set() for a in operations}
    for action, role in RolePermission.objects.filter(permission__action__in=list(operations)).values_list(
        "permission__action", "role__code"
    ):
        held[action].add(role)
    assert held == GRANTS


# ------------------------------------------------------------------------- real-session preconditions
def _url(path: str) -> str:
    return oc.BASE_PATH + re.sub(r"\{([a-z_]+)\}", lambda m: str(uuid.uuid4()), path)


def _call(c: Any, method: str, url: str, **headers: Any) -> Any:
    return getattr(c, method)(url, "{}", content_type="application/json", **headers)


ALL_OPS = phase06_operations()
WRITES = [(p, m, op) for p, m, op in ALL_OPS if m in MUTATING]
IF_MATCH_WRITES = [w for w in WRITES if "IfMatch" in _param_refs(w[0], w[2])]
RECORD_OPS = [o for o in ALL_OPS if "{" in o[0]]
RECORD_READS = [o for o in RECORD_OPS if o[1] == "get"]
RECORD_WRITES = [o for o in RECORD_OPS if o[1] != "get"]


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@pytest.mark.parametrize(("path", "method", "op"), WRITES, ids=[w[2]["operationId"] for w in WRITES])
def test_every_write_requires_an_idempotency_key(path: str, method: str, op: dict[str, Any]) -> None:
    c = session_client(superuser())
    r = _call(c, method, _url(path))
    assert r.status_code == 428 and code(r) == "IDEMPOTENCY_KEY_REQUIRED", (op["operationId"], r.content)
    oc.validate_response(path, method, r)
    r = _call(c, method, _url(path), HTTP_IDEMPOTENCY_KEY="not-a-uuid")
    assert r.status_code == 400 and code(r) == "VALIDATION_FAILED", op["operationId"]


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@pytest.mark.parametrize(
    ("path", "method", "op"), IF_MATCH_WRITES, ids=[w[2]["operationId"] for w in IF_MATCH_WRITES]
)
def test_every_versioned_write_requires_if_match(path: str, method: str, op: dict[str, Any]) -> None:
    c = session_client(superuser())
    key = {"HTTP_IDEMPOTENCY_KEY": str(uuid.uuid4())}
    r = _call(c, method, _url(path), **key)
    assert r.status_code == 428 and code(r) == "PRECONDITION_REQUIRED", (op["operationId"], r.content)
    oc.validate_response(path, method, r)
    r = _call(c, method, _url(path), HTTP_IF_MATCH='W/"1"', **key)
    assert r.status_code == 412 and code(r) == "VERSION_CONFLICT", op["operationId"]
    oc.validate_response(path, method, r)
    r = _call(c, method, _url(path), HTTP_IF_MATCH="garbage", **key)
    assert r.status_code == 400 and code(r) == "VALIDATION_FAILED", op["operationId"]


def _probe(c: Any, path: str, method: str) -> Any:
    if method == "get":
        return c.get(_url(path))
    return _call(c, method, _url(path), HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()), HTTP_IF_MATCH='"1"')


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
@pytest.mark.parametrize(
    ("path", "method", "op"), RECORD_READS, ids=[o[2]["operationId"] for o in RECORD_READS]
)
def test_unknown_record_read_is_404_never_500(path: str, method: str, op: dict[str, Any]) -> None:
    r = _probe(session_client(superuser()), path, method)
    allowed = (404, 409) if op["operationId"] in BLOCKED else (404,)
    assert r.status_code in allowed, (op["operationId"], r.status_code, r.content)
    if r.status_code == 409:
        assert code(r) == "RULE_NOT_APPROVED", op["operationId"]
    oc.validate_response(path, method, r)


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
@pytest.mark.parametrize(
    ("path", "method", "op"), RECORD_WRITES, ids=[o[2]["operationId"] for o in RECORD_WRITES]
)
def test_unknown_record_write_is_404_or_a_body_error_never_500(
    path: str, method: str, op: dict[str, Any]
) -> None:
    r = _probe(session_client(superuser()), path, method)
    allowed = (400, 404, 409) if op["operationId"] in BLOCKED else (400, 404)
    assert r.status_code in allowed, (op["operationId"], r.status_code, r.content)
    if r.status_code == 409:
        assert code(r) == "RULE_NOT_APPROVED", (op["operationId"], r.content)
    oc.validate_response(path, method, r)


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
@pytest.mark.parametrize("role", GRID_ROLES)
def test_role_by_operation_grid_of_matrix_v6(role: str) -> None:
    """Every implemented PHASE_06 operation for one role of matrix v6.0 (GLOBAL assignment): without the
    permission 403 ACCESS_DENIED (the three still WITHHELD permissions of matrix v6.1: every role); a holder
    passes the
    permission gate (any answer but 403 / 5xx: 404 for a random id, 400 for an empty body, 409 for a closed
    rule gate, 200 for a list). Each response is validated against the contract."""
    c = session_client(with_roles(role))
    for path, method, op in ALL_OPS:
        holds = role in GRANTS[op["x-aleekhan-permission"]]
        r = _probe(c, path, method)
        if holds:
            assert r.status_code != 403 and r.status_code < 500, (
                role,
                op["operationId"],
                r.status_code,
                r.content,
            )
        else:
            assert r.status_code == 403 and code(r) == "ACCESS_DENIED", (
                role,
                op["operationId"],
                r.status_code,
            )
        oc.validate_response(path, method, r)


def test_dec095c_opening_contract_names_the_approved_option_and_the_unlotted_lot() -> None:
    """DEC-095 APPROVED option (c) (06.4): both methods, the unlotted location, the UNLOTTED lot kind (= the
    model), the snapshot reference of an opening entry and the counts of a posting result."""
    from platform_core.warehouse.models import LotKind

    op = _ops()["postOpeningBalance"]
    assert "x-aleekhan-blocked-by" not in op and "x-aleekhan-provisional-by" not in op
    assert op["x-aleekhan-decided-by"] == ["DEC-094", "DEC-015", "DEC-095"]
    assert "option (c)" in op["description"] and "never unlotted" in op["description"]
    assert set(_schema("OpeningBalanceMethod")["enum"]) == {"PHYSICAL_COUNT", "SNAPSHOT_UNLOTTED"}
    req = _schema("OpeningBalanceRequest")["properties"]
    assert {"method", "cycle_count_id", "source_snapshot_id", "location_id", "reason"} == set(req)
    assert set(_schema("LotKind")["enum"]) == set(LotKind.values) and "UNLOTTED" in LotKind.values
    assert "source_snapshot_id" in _schema("StockLedgerEntry")["required"]
    res = _schema("StockPostingResult")
    assert {"entry_count", "lot_count"} <= set(res["required"])
    assert (
        "DEC-095" in _conv()["opening_rule"] and "postOpeningBalance" not in _conv()["blocked_by_decisions"]
    )
