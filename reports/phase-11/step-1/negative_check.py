"""Negative check of the PHASE_11 planned contract: each mutation must make its named test fail.

Run from any directory: ``python reports/phase-11/step-1/negative_check.py`` (dev requirements installed, no
database). Changes nothing on disk. Exit code = number of mutations that were not caught.
"""

from __future__ import annotations

import copy
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "aleekhan.settings_test")

import django

django.setup()

from platform_core.tests import test_api_contract_planned_phase11 as t  # noqa: E402 (needs django.setup)

Doc = dict[str, Any]
OK = {"description": "x"}
TEXT = {"type": "string"}
BLOCKERS = "test_no_ai_call_can_succeed_while_its_blockers_are_open"
ALLOW = "test_outbound_allow_list_is_exactly_the_approved_one"
SENDABLE = "test_no_unapproved_category_or_customer_name_is_sendable"
FILTERED = "test_only_filtered_data_may_leave_the_company"
TRACE = "test_trace_and_audit_rows_carry_no_returned_values"
CONFIDENTIAL = "test_ai_has_no_confidential_domain_field_or_free_query"
RESOLVE = "test_typed_codes_are_resolved_locally_with_the_users_permission"
BUDGET = "test_cost_ceiling_is_set_by_the_owner_and_stops_the_gateway"
READS = "test_tools_call_only_the_listed_read_functions"


def op(d: Doc, op_id: str) -> Doc:
    for item in d["paths"].values():
        for node in item.values():
            if isinstance(node, dict) and node.get("operationId") == op_id:
                return node
    raise KeyError(op_id)


def conv(d: Doc) -> Doc:
    return d["x-aleekhan-conventions"]


def tools(d: Doc) -> Doc:
    return conv(d)["ai_outbound_allow_list"]["tools"]


def props(d: Doc, schema: str) -> Doc:
    return d["components"]["schemas"][schema]["properties"]


# (what is changed, test that must fail, its parameter or None, the change)
MUTATIONS: list[tuple[str, str, str | None, Callable[[Doc], object]]] = [
    (
        "force cancel gets a 200",
        "test_force_cancel_has_no_success_response_before_dec_024",
        None,
        lambda d: op(d, "requestJobForceCancel")["responses"].update({"200": OK}),
    ),
    (
        "AI writes the stock ledger",
        "test_ai_operations_never_write_business_data",
        None,
        lambda d: op(d, "askAiQuestion")["x-aleekhan-writes"].append("warehouse_stock_ledger"),
    ),
    (
        "AI tool on a POST operation",
        "test_ai_tools_are_existing_read_operations_with_their_own_permission",
        None,
        lambda d: conv(d)["ai_tool_catalogue"][7].update(source_operation="moveStock"),
    ),
    (
        "answer schema gets a salary",
        CONFIDENTIAL,
        None,
        lambda d: props(d, "AiRequest").update(salary_amount=TEXT),
    ),
    (
        "no Idempotency-Key on publish",
        "test_mutations_require_idempotency_and_if_match",
        None,
        lambda d: op(d, "publishRuleRevision").update(parameters=[]),
    ),
    (
        "operation without security",
        "test_every_operation_needs_session_and_a_permission",
        None,
        lambda d: op(d, "listAiUsage").update(security=[]),
    ),
    (
        "operationId clash",
        "test_no_clash_with_the_main_contract_except_declared_extensions",
        None,
        lambda d: op(d, "getQueue").update(operationId="getJob"),
    ),
    (
        "N11-9 removed from askAiQuestion",
        BLOCKERS,
        "APPROVED",
        lambda d: op(d, "askAiQuestion")["x-aleekhan-pending-proposal"].remove("N11-9"),
    ),
    (
        "all blockers removed from enableAiGateway",
        BLOCKERS,
        "APPROVED",
        lambda d: op(d, "enableAiGateway").pop("x-aleekhan-pending-proposal"),
    ),
    (
        "all blockers removed from confirmAiQuestion",
        BLOCKERS,
        "not_recorded",
        lambda d: op(d, "confirmAiQuestion").pop("x-aleekhan-pending-proposal"),
    ),
    (
        "downtime added to the outbound tools",
        ALLOW,
        None,
        lambda d: tools(d).update(
            machine_downtime={"category": "PLAN", "fields": ["items.start_at"], "placeholder_fields": []}
        ),
    ),
    (
        "GAP moved out of the not-approved list",
        ALLOW,
        None,
        lambda d: conv(d)["ai_outbound_not_approved"].pop("material_gap_status"),
    ),
    (
        "new outbound category",
        ALLOW,
        None,
        lambda d: conv(d)["ai_outbound_allow_list"]["categories"].append("PRODUCTION"),
    ),
    (
        "customer_id sent as it is",
        SENDABLE,
        None,
        lambda d: tools(d)["order_lookup"]["fields"].append("customer_id"),
    ),
    (
        "representative name sent",
        SENDABLE,
        None,
        lambda d: tools(d)["order_lookup"]["fields"].append("customer_representative_name"),
    ),
    (
        "person id of a bottleneck sent",
        SENDABLE,
        None,
        lambda d: tools(d)["planning_overview"]["fields"].append("bottlenecks.resource_id"),
    ),
    (
        "outgoing text hidden from the user",
        FILTERED,
        None,
        lambda d: props(d, "AiRequest").pop("outbound_question"),
    ),
    (
        "REV-1101 names shown to everyone",
        "test_names_are_shown_only_to_readers_of_the_customer",
        None,
        lambda d: conv(d)["ai_outbound_rule"].update(name_display="Names are always filled in."),
    ),
    (
        "REV-1102 history sent",
        "test_a_question_is_sent_without_history",
        None,
        lambda d: conv(d)["ai_outbound_rule"].update(history="Earlier answers are sent again."),
    ),
    (
        "REV-1102 client attaches a history",
        "test_a_question_is_sent_without_history",
        None,
        lambda d: props(d, "AiQuestionRequest").update(history=TEXT),
    ),
    (
        "REV-1103 resolver without its permission",
        RESOLVE,
        None,
        lambda d: conv(d)["ai_local_resolution"]["resolvers"]["SERIAL"].update(required_permission=None),
    ),
    (
        "REV-1103 resolver matches the customer order number",
        RESOLVE,
        None,
        lambda d: conv(d)["ai_local_resolution"]["resolvers"]["ORDER"].update(
            match_field="external_po_number"
        ),
    ),
    (
        "REV-1103 out-of-scope record told apart",
        RESOLVE,
        None,
        lambda d: props(d, "AiLocalReference")["outcome"]["enum"].append("FORBIDDEN"),
    ),
    (
        "REV-1104 ceiling without MFA",
        BUDGET,
        None,
        lambda d: op(d, "setAiBudget").update({"x-aleekhan-mfa-step-up": False}),
    ),
    (
        "REV-1104 ceiling only warns",
        BUDGET,
        None,
        lambda d: conv(d)["ai_budget_rule"].update(at_the_ceiling="A warning is shown."),
    ),
    (
        "REV-1104 a price outside the provider tariff",
        CONFIDENTIAL,
        None,
        lambda d: props(d, "AiUsageRow").update(unit_price=TEXT),
    ),
    (
        "REV-1105 AiToolCall.returned_values",
        TRACE,
        None,
        lambda d: props(d, "AiToolCall").update(returned_values=TEXT),
    ),
    ("REV-1105 AiAuditRow.note", TRACE, None, lambda d: props(d, "AiAuditRow").update(note=TEXT)),
    (
        "REV-1105 names are sent",
        FILTERED,
        None,
        lambda d: conv(d)["ai_outbound_rule"].update(customer_identity="Names are sent; mapping stays local"),
    ),
    (
        "REV-1107 unlisted function",
        READS,
        None,
        lambda d: conv(d)["ai_tool_execution"]["read_functions"].update(
            confirm={"exists": "commercial.orders.confirm_order", "needed": None}
        ),
    ),
    (
        "REV-1107 no READ ONLY transaction",
        READS,
        None,
        lambda d: conv(d)["ai_tool_execution"].update(rule="The gateway calls the functions."),
    ),
]


def main() -> int:
    base = copy.deepcopy(t.doc())
    current: dict[str, Doc] = {}
    t.doc = lambda: current["doc"]  # type: ignore[assignment]
    missed = 0
    for what, test, param, change in MUTATIONS:
        args = () if param is None else (param,)
        current["doc"] = copy.deepcopy(base)
        getattr(t, test)(*args)  # passes unchanged
        change(current["doc"])
        try:
            getattr(t, test)(*args)
        except AssertionError:
            print(f"caught      {what} -> {test}")
        else:
            missed += 1
            print(f"NOT CAUGHT  {what} -> {test}")
    print(f"{len(MUTATIONS)} mutations, {missed} not caught")
    return missed


if __name__ == "__main__":
    sys.exit(main())
