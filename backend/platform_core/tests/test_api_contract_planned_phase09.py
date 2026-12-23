"""Rules for the PHASE_09 operations planned in ``docs/api/planned/phase-09.yaml`` (step 09.1).

The fragment is kept apart from ``openapi-draft.yaml`` while several phases are prepared at the same time.
It is validated here merged into the shared contract, so a clash of path, operation or schema name fails.
"""

from __future__ import annotations

import copy
import functools
import re
from typing import Any

import yaml
from openapi_spec_validator import validate

from platform_core.dispatch.rules import Refusal, ShipmentState

from . import openapi_contract as oc

FRAGMENT = oc.REPO_ROOT / "docs" / "api" / "planned" / "phase-09.yaml"
DISCOVERY = oc.REPO_ROOT / "docs" / "discovery" / "PHASE_09_DISCOVERY.md"
METHODS = ("get", "post", "patch")
MFA = {
    "fg.discrepancy.resolve",
    "fg.receipt.return",
    "fg.count.approve",
    "dispatch.shipment.reconcile",
}
BLOCKED = {
    "pickShipment": {"DEC-019"},
    "dispatchShipment": {"DEC-019"},
}
FORBIDDEN = re.compile(r"(^|_)(cost|price|tax|vat|invoice|amount|discount|phone|address)(_|$)")


@functools.cache
def fragment() -> dict[str, Any]:
    doc: dict[str, Any] = yaml.safe_load(FRAGMENT.read_text(encoding="utf-8"))
    return doc


def ops() -> list[tuple[str, str, dict[str, Any]]]:
    return [(p, m, i[m]) for p, i in fragment()["paths"].items() for m in METHODS if m in i]


def by_id() -> dict[str, dict[str, Any]]:
    return {op["operationId"]: op for _p, _m, op in ops()}


def refs(op: dict[str, Any]) -> set[str]:
    return {p["$ref"].rsplit("/", 1)[-1] for p in op["parameters"] if "$ref" in p}


def test_fragment_merges_into_the_shared_contract() -> None:
    base, part = copy.deepcopy(oc.spec()), fragment()
    assert not set(base["paths"]) & set(part["paths"])
    assert not set(base["components"]["schemas"]) & set(part["components"]["schemas"])
    base["paths"].update(part["paths"])
    base["components"]["schemas"].update(part["components"]["schemas"])
    ids = [i[m]["operationId"] for i in base["paths"].values() for m in oc.HTTP_METHODS if m in i]
    assert len(ids) == len(set(ids))
    validate(base)


def test_nothing_is_routed_and_every_path_is_planned() -> None:
    assert len(ops()) == 49 and len(fragment()["paths"]) == 42
    for path, item in fragment()["paths"].items():
        assert path.startswith(("/fg/", "/dispatch/"))
        assert (item["x-aleekhan-status"], item["x-aleekhan-step"]) == ("planned", "09.4")
        assert path not in oc.spec()["paths"]


def test_permissions_concurrency_and_idempotency() -> None:
    flags: dict[str, set[bool]] = {}
    for path, method, op in ops():
        oid, codes = op["operationId"], set(op["responses"])
        assert re.fullmatch(r"(fg|dispatch)\.[a-z_]+\.[a-z_]+", op["x-aleekhan-permission"]), oid
        flags.setdefault(op["x-aleekhan-permission"], set()).add(bool(op.get("x-aleekhan-mfa-step-up")))
        assert {"401", "403", "429"} <= codes, oid
        if "{" in path:
            assert "404" in codes, oid
        if method == "get":
            assert "IdempotencyKey" not in refs(op), oid
            continue
        assert "IdempotencyKey" in refs(op) and {"409", "422", "428"} <= codes, oid
        if "{" in path:
            assert "IfMatch" in refs(op) and "412" in codes, oid
    assert all(len(f) == 1 for f in flags.values())
    assert {p for p, f in flags.items() if True in f} == MFA


def test_planned_roles_keep_commercial_and_warehouse_apart() -> None:
    """N9-1 (b) and REV9-20: no new role, and the sales document and returns stay with Commercial."""
    commercial = {"commercial_officer", "commercial_manager"}
    roles = {op["x-aleekhan-permission"]: set(op["x-aleekhan-planned-roles"]) for _p, _m, op in ops()}
    for permission in (
        "dispatch.document.enter",
        "dispatch.return.authorize",
    ):
        assert roles[permission] == commercial, permission
    for permission in MFA:
        assert roles[permission] == {"warehouse_manager"}, permission
    assert not roles["dispatch.shipment.match_document"] & commercial
    assert set().union(*roles.values()) == commercial | {
        "warehouse_officer",
        "warehouse_manager",
        "qa_inspector",
    }
    for op in by_id().values():
        assert ", ".join(op["x-aleekhan-planned-roles"]) in op["description"], op["operationId"]


def test_open_decisions_block() -> None:
    assert {
        o: set(op["x-aleekhan-blocked-by"]) for o, op in by_id().items() if "x-aleekhan-blocked-by" in op
    } == (BLOCKED)
    inputs = (DISCOVERY.parent / "PHASE_09_DECISION_INPUTS.md").read_text(encoding="utf-8")
    for oid, op in by_id().items():
        for proposal in op.get("x-aleekhan-pending-proposal", []):
            assert f"## {proposal} " in inputs, (oid, proposal)
            assert "RULE_NOT_APPROVED" in op["description"], oid


def test_a_sales_document_never_posts_stock_and_grade_is_never_entered() -> None:
    """FG-02 and C9-10."""
    schemas = fragment()["components"]["schemas"]
    response = by_id()["enterSalesDocument"]["responses"]
    assert {"200", "201"} <= set(response)
    assert not set(schemas["SalesDocument"]["properties"]) & {"entries", "transaction_id"}
    for name, schema in schemas.items():
        if name.endswith(("Request", "Input")):
            assert not [k for k in schema["properties"] if "grade" in k], name
    assert "qty" not in schemas["ShipmentDispatchRequest"]["properties"]


def test_returned_goods_leave_quarantine_only_through_close_return() -> None:
    """REV9-02 / INV-09-10."""
    api = by_id()
    assert "never goods held under a return" in api["moveFgStock"]["description"]
    assert "not come from a return" in api["postFgReceipt"]["description"]
    assert "only way out of quarantine" in api["closeReturn"]["description"]
    outcome = fragment()["components"]["schemas"]["ReturnOutcome"]["properties"]
    assert {"disposition", "new_qc_release_id"} <= set(outcome)


def test_a_wrong_entry_is_never_reversed_in_place() -> None:
    """DEC-129 (b): it goes through a return, quarantine and QC."""
    assert not [oid for oid in by_id() if "reverse" in oid.lower()]
    origins = fragment()["components"]["schemas"]["DispatchReturn"]["properties"]["origin"]["enum"]
    assert {"DISPATCH_ENTRY_ERROR", "RECEIPT_ENTRY_ERROR"} <= set(origins)
    assert "x-aleekhan-pending-proposal" not in by_id()["returnFgReceipt"]


def test_wrongly_graded_stock_is_inspected_again_without_touching_the_receipt() -> None:
    """INV-09-14: a return of origin GRADE_ERROR, only while PHASE_08 holds the release."""
    op, schemas = by_id()["returnWronglyGradedStock"], fragment()["components"]["schemas"]
    assert "GRADE_ERROR" in schemas["DispatchReturn"]["properties"]["origin"]["enum"]
    assert "ON_HOLD" in op["description"] and "receipt" in op["description"]
    assert set(schemas["FgGradeReturnRequest"]["properties"]) == {"qc_release_id", "reason"}


def test_no_typed_counter_or_approver() -> None:
    """Who counted, entered or approved is the signed-in user (REV9-08)."""
    for name, schema in fragment()["components"]["schemas"].items():
        if name.endswith("Request"):
            assert not [k for k in schema["properties"] if k.endswith("_by")], name


def test_no_money_or_contact_field_and_quantities_are_whole() -> None:
    def walk(name: str, node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.get("properties", {}).items():
                assert not FORBIDDEN.search(key), (name, key)
                if key.endswith("_qty") or key == "qty":
                    kind = value["type"]
                    assert kind == "integer" or kind == ["integer", "null"], (name, key)
                    assert value["minimum"] >= 0, (name, key)
            for value in node.values():
                walk(name, value)
        elif isinstance(node, list):
            for value in node:
                walk(name, value)

    for name, schema in fragment()["components"]["schemas"].items():
        walk(name, schema)


def test_contract_documents_and_rules_agree() -> None:
    schemas, text = fragment()["components"]["schemas"], DISCOVERY.read_text(encoding="utf-8")
    assert set(schemas["ShipmentState"]["enum"]) == set(ShipmentState)
    reasons = set(schemas["FgRefusalReason"]["enum"])
    assert set(Refusal) <= reasons
    mapping = fragment()["x-aleekhan-fragment"]["refusal_reasons"]
    assert set(mapping) == reasons
    assert set(mapping.values()) <= set(oc.spec()["components"]["schemas"]["ErrorCode"]["enum"])
    for reason in reasons:
        assert f"`{reason}`" in text, reason
    for oid in re.findall(r"`((?:get|list|post|create|check)[A-Z]\w+)`", text):
        assert oid in by_id(), oid
