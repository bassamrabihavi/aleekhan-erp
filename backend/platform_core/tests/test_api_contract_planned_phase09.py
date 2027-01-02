"""Rules for the PHASE_09 operations in ``docs/api/planned/phase-09.yaml`` (step 09.1). Since 09.4 all
paths are marked ``routed`` and served; ``test_api_phase09_contract`` and the ``_flows`` files check them on
real responses.

The fragment is kept apart from ``openapi-draft.yaml`` while several phases are prepared at the same time.
It is validated here merged into the shared contract, so a clash of path, operation or schema name fails.
"""

from __future__ import annotations

import re
from typing import Any

from openapi_spec_validator import validate

from platform_core.dispatch.commands import ACTION
from platform_core.dispatch.rules import Refusal, ShipmentState

from . import openapi_contract as oc

DISCOVERY = oc.REPO_ROOT / "docs" / "discovery" / "PHASE_09_DISCOVERY.md"
METHODS = ("get", "post", "patch")
MFA = {
    "fg.discrepancy.resolve",
    "fg.receipt.return",
    "fg.count.approve",
    "dispatch.shipment.reconcile",
    "dispatch.delivery.correct",
}
# DEC-019 is OPEN (REV-1901). The answered parts are built (phase09_grade_allowed); nobody gets the permission
# before the decision is APPROVED: test_the_departure_is_given_to_nobody_while_dec019_is_open
BLOCKED = {"pickShipment": {"DEC-019"}, "dispatchShipment": {"DEC-019"}}
FORBIDDEN = re.compile(r"(^|_)(cost|price|tax|vat|invoice|amount|discount|phone|address)(_|$)")


def fragment() -> dict[str, Any]:
    return oc.phase09_fragment()


def ops() -> list[tuple[str, str, dict[str, Any]]]:
    return [(p, m, i[m]) for p, i in fragment()["paths"].items() for m in METHODS if m in i]


def by_id() -> dict[str, dict[str, Any]]:
    return {op["operationId"]: op for _p, _m, op in ops()}


def refs(op: dict[str, Any]) -> set[str]:
    return {p["$ref"].rsplit("/", 1)[-1] for p in op["parameters"] if "$ref" in p}


def test_fragment_merges_into_the_shared_contract() -> None:
    base = oc.spec_with_phase09()  # refuses a clash of path or schema names
    ids = [i[m]["operationId"] for i in base["paths"].values() for m in oc.HTTP_METHODS if m in i]
    assert len(ids) == len(set(ids))
    validate(base)


def test_every_path_is_routed() -> None:
    assert len(ops()) == 51 and len(fragment()["paths"]) == 44
    routed = set()
    for path, item in fragment()["paths"].items():
        assert path.startswith(("/fg/", "/dispatch/"))
        assert item["x-aleekhan-step"] == "09.4" and item["x-aleekhan-status"] == "routed"
        assert path not in oc.spec()["paths"]
        routed |= {item[m]["operationId"] for m in METHODS if m in item}
    assert routed == set(ACTION)


def test_a_hidden_quantity_is_null_in_answers_and_never_in_requests() -> None:
    """09.7b: every schema with the flag has a nullable quantity; what the client sends stays a number."""
    schemas = fragment()["components"]["schemas"]
    flagged = {n for n, s in schemas.items() if "hidden_by_count" in s.get("properties", {})}
    assert flagged == {
        "FgStockRow",
        "FgReceipt",
        "FgDiscrepancy",
        "ReceivableRelease",
        "FgLedgerEntry",
        "FgCountLine",
        "FgSummary",
        "OpenCommitment",
        "ShownPick",
        "DispatchReturn",
    }
    for name in flagged:
        fields = schemas[name]["properties"]
        assert any(k.endswith("qty") and "null" in v["type"] for k, v in fields.items() if "type" in v), name
        assert "hidden_by_count" in schemas[name]["required"]
    for name in ("ShipmentPick", "ReturnOutcome"):  # of the requests
        assert schemas[name]["properties"]["qty"]["type"] == "integer"


def test_the_values_of_part_b_are_required_and_a_gap_has_no_form() -> None:
    """09.4 named them in ``not_available``; since 09.3 part B everything can be answered."""

    def valid(schema: str, body: dict[str, Any]) -> bool:
        ref = {"$ref": f"#/components/schemas/{schema}"}
        return bool(oc.validator(ref, oc.spec_with_phase09()).is_valid(body))

    some_id = "00000000-0000-4000-8000-00000000a0a0"
    line: dict[str, Any] = dict.fromkeys(
        ("shipment_line_id", "serial_id", "order_line_id", "document_line_id"), some_id
    )
    line |= {"line_no": 1, "serial_number": "1", "qty": 3, "document_state": "CONFLICT"}
    known = {"actual_grades": ["SYN"], "picks": [], "received_qty": 1, "refused_qty": 1, "lost_qty": 1}
    order: dict[str, Any] = dict.fromkeys(("serial_id", "order_id", "order_line_id", "customer_id"), some_id)
    order |= {"serial_number": "1", "required_grade": None, "requested_due_date": None}
    order |= {"ordered_qty": 10, "planned_qty": 3}
    quantities = dict.fromkeys(("in_transit_qty", "delivered_qty", "net_shipped_qty", "outstanding_qty"), 1)
    quantities["ordered_qty"] = 10
    for schema, record, values in (
        ("ShipmentLine", line, known),
        ("OpenCommitment", order, {"quantities": quantities, "dispatchable_qty": 1, "hidden_by_count": None}),
    ):
        assert valid(schema, {**record, **values}), schema
        for name in values:
            assert not valid(schema, {**record, **{k: v for k, v in values.items() if k != name}}), name
        assert not valid(schema, {**record, **values, "not_available": [name]}), schema
    check = {"shipment_id": some_id, "eligible": False, "checked_at": "2030-01-01T00:00:00Z"}
    check |= {"findings": [], "warnings": []}
    assert valid("EligibilityResult", {**check, "not_checked": []})
    assert not valid("EligibilityResult", check)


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
    for permission in MFA:  # the correction of a delivery result too (DEC-155)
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
    } == BLOCKED
    for oid, decisions in BLOCKED.items():
        op = by_id()[oid]
        assert {"403", "409"} <= set(op["responses"])
        assert all(f"BLOCKED by {d}" in op["description"] for d in decisions), oid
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


def test_what_adds_up_from_an_order_has_no_upper_limit() -> None:
    """REV-0955: an order line has no limit in PHASE_02, so an answer must not promise one."""
    schemas = fragment()["components"]["schemas"]
    commitment = schemas["OpenCommitment"]["properties"]
    totals = [commitment["ordered_qty"], commitment["planned_qty"]]
    totals += schemas["SerialQuantities"]["properties"].values()
    # what several receipts, returns or places add up to
    for name, quantities in {
        "ReceivableRelease": ("released_qty", "received_qty", "receivable_qty"),
        "FgReceipt": ("released_qty",),
        "FgStockRow": ("on_hand_qty", "picked_qty", "dispatchable_qty"),
        "FgSummary": ("receivable_qty", "dispatchable_qty"),
        "FgDiscrepancy": ("released_qty", "counted_qty"),
        "FgLedgerEntry": ("qty",),
        "DispatchReturn": ("qty",),
        "OpenCommitment": ("dispatchable_qty",),
    }.items():
        totals += [schemas[name]["properties"][q] for q in quantities]
    assert not [q for q in totals if "maximum" in q]
