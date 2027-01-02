"""Rules for the PHASE_11 operations of docs/api/planned/phase-11.yaml (preparatory; implemented in 11.4).

PHASE_11 is not formally started; the file is separate from ``openapi-draft.yaml`` and not merged into it.
The tests need no database. They pin what a later step may not weaken:

* the document is valid OpenAPI 3.1, every path says that it is not merged, and no operationId or path
  clashes with the main contract; paths below an existing resource are declared
  (``x-aleekhan-extends-resource``);
* every operation needs the session and a permission; mutations carry ``Idempotency-Key``; PATCH and actions
  on a versioned row carry ``If-Match`` (exemptions are listed with a reason);
* AI-02: AI operations write only ``platform_ai_*`` tables, every tool is a READ of an existing GET operation
  with that operation's own permission, and nothing executes a proposal;
* AI-01: no AI tool or field covers payroll, price, contact data or credentials;
* SEC-02: force cancel has no success response, for good (DEC-024: safe stop only);
* DEC-023 (external cloud service) fixes the kind of provider only and DEC-137 the period of the texts: every
  operation that starts or sends a question stays refused by DEC-140 (provider, account, ceiling);
* the decision markers are exactly the gates of ``rules/gates.py``;
* DEC-110 was answered (2026-12-22): orders, serials, plan and stock without customer names may be sent. The
  outbound allow-list is pinned field by field; anything the card did not name is not sendable;
* review REV-1101..1107: names only for readers of the customer, no history, local resolution of typed codes,
  owner-set cost ceiling, closed trace / audit fields, closed list of read functions;
* shared components restated here stay equal to the main contract.
"""

from __future__ import annotations

import csv
import functools
import re
from collections import Counter
from typing import Any

import yaml
from openapi_spec_validator import validate

from platform_core.ai import pages
from platform_core.engine import rules
from platform_core.rules import gates
from platform_core.rules.refusals import REASON_CODE

from . import openapi_contract as oc

PLANNED_PATH = oc.REPO_ROOT / "docs" / "api" / "planned" / "phase-11.yaml"
PERMISSION = re.compile(r"^(platform|ai)(\.[a-z][a-z0-9_]*){2,3}$")
MUTATING = {"post", "put", "patch", "delete"}
AI_TAGS = {"ai-assistant", "ai-administration"}
AI_TABLE = re.compile(r"^platform_ai_[a-z_]+$")
# what refuses the operation today (OPEN) and what already carries it (APPROVED)
_LAYOUT = (
    "approveFormLayoutRevision",
    "rejectFormLayoutRevision",
    "publishFormLayoutRevision",
    "rollbackFormLayout",
)
_RETIRE = ("retireDynamicField", "approveDynamicFieldRetirement", "rejectDynamicFieldRetirement")
_FIELD = ("publishDynamicField", *_RETIRE, "updateDynamicFieldValues")
_QUESTION = ("createAiConversation", "askAiQuestion", "confirmAiQuestion", "enableAiGateway")
REQUIRED_BLOCKS: dict[str, set[str]] = {
    **{k: {"DEC-140"} for k in (*_QUESTION, "setAiBudget")},
}
DECIDED: dict[str, set[str]] = {
    "createRule": {"DEC-133"},
    **{k: {"DEC-111"} for k in ("approveRuleRevision", "rejectRuleRevision", "publishRuleRevision")},
    "rollbackRule": {"DEC-111", "DEC-135"},
    "approveAiToolPermission": {"DEC-110"},
    **{k: {"DEC-136"} for k in (*_LAYOUT, *_FIELD)},
    **{k: {"DEC-135", "DEC-136"} for k in ("rollbackFormLayout", *_RETIRE)},
    **{k: {"DEC-137"} for k in _QUESTION},
    "getEffectiveRule": {"DEC-144"},  # PROVISIONAL until 2026-12-27 05:09 UTC
    "createAiActionProposal": {"DEC-138"},
    "requestJobForceCancel": {"DEC-024"},  # decided: no. The operation refuses for good
    # PROVISIONAL until 2026-12-30 13:17 UTC
    **{k: {"DEC-139"} for k in ("replayDeadLetter", "discardDeadLetter", "retryJob")},
}
# applied by default because nobody answered (DEC-068); never shown as decided by the employer
# (DEC-135, DEC-144 and DEC-139 were such defaults; none is left)
PROVISIONAL: dict[str, set[str]] = {}
IN_PART = {"updateDynamicFieldValues": {"DEC-134"}}
# DEC-110: exactly what may leave the company: tool -> (category, fields, fields sent only as a placeholder)
OUTBOUND: dict[str, tuple[str, set[str], set[str]]] = {
    "order_lookup": (
        "ORDERS",
        {"order_no", "order_type", "order_date", "requested_due_date", "status"}
        | {f"lines.{f}" for f in ("line_no", "product_code", "quantity", "uom", "requested_due_date")}
        | {"lines.status", "lines.serial_number"},
        {"customer_id", "brand_id"},
    ),
    "serial_lookup": (
        "SERIALS",
        {"serial_id", "serial_number", "line_no", "product_code", "status", "allocated_at"},
        {"customer_id"},
    ),
    "serial_tracking": (
        "SERIALS",
        {f"serial.{f}" for f in ("serial_id", "serial_number", "product_code", "status")}
        | {f"order_versions.{f}" for f in ("version", "reason", "created_at")}
        | {"events.occurred_at", "events.kind"},
        set(),
    ),
    "commitment_status": (
        "PLAN",
        {f"items.{f}" for f in ("serial_id", "version_no", "committed_date", "requested_due_date")}
        | {f"items.{f}" for f in ("firmness", "status", "unverified_constraints")},
        set(),
    ),
    "planning_overview": (
        "PLAN",
        {"as_of", "active_serial_count", "commitment_counts", "line_load.line_id"}
        | {f"line_load.{a}_{b}_min" for a in ("demand", "available") for b in ("person", "machine")}
        | {f"bottlenecks.{f}" for f in ("resource_kind", "load_minutes", "available_minutes")},
        set(),
    ),
    "stock_availability": (
        "STOCK",
        {"material_id", "snapshot.as_of", "snapshot.freshness"}
        | {f"balances.{f}" for f in ("on_hand_qty", "reserved_qty", "free_qty", "uom")},
        set(),
    ),
}
NOT_APPROVED = {"capacity_available", "machine_downtime", "material_gap_status", "production_status"}
EVENT_KINDS = {
    "ORDER_DRAFTED",
    "ORDER_VALIDATED",
    "ORDER_CONFIRMED",
    "SERIAL_ALLOCATED",
    "ORDER_RELEASED_TO_PLAN",
    "CHANGE_REQUESTED",
    "CHANGE_DECIDED",
    "CHANGE_APPLIED",
    "ORDER_CANCELLED",
    "LINE_CANCELLED",
    "SERIAL_CANCELLED",
}
IDENTITY_OR_TEXT = re.compile(
    r"(name|reason_text|note|comment|description|representative|po_number|program_ref|hold_reason|cancel_reason"
    r"|requirement|actor|supplier|audit)",
    re.IGNORECASE,
)
# Pinned word for word (REV-1105): a changed sentence is a changed promise and needs a review.
OUTBOUND_RULE: dict[str, str] = {
    "egress": (
        "Only the server calls the provider, at one address from server configuration. No "
        "redirect, no second provider, no call from the browser."
    ),
    "fields": "Allow-list per tool (ai_outbound_allow_list); everything else is withheld.",
    "customer_identity": (
        "Customer and brand names, customer order numbers and other customer identifiers become "
        "random placeholders, new for each question, before sending; the mapping stays local."
    ),
    "name_display": (
        "Question and answer are stored with placeholders. At display time a placeholder becomes "
        "a name only if the reader holds identity.customer.read for that record at that moment; "
        "otherwise the placeholder is shown."
    ),
    "typed_name_without_permission": (
        "If the asking user does not hold identity.customer.read, every word the filter does not "
        "recognise is replaced by one fixed marker, with the same message, whether or not such a "
        "customer exists. No placeholder is issued for it."
    ),
    "history": (
        "Each question is sent alone. No earlier question, answer, tool result or conversation title is sent."
    ),
    "free_text": "No factory free-text field is sent.",
    "user_question": (
        "Filtered locally; blocked when it contains contact, payroll or price data; every question is "
        "confirmed by its user, who sees the exact text and the flagged items."
    ),
    "offline": "The request fails with PROVIDER_UNREACHABLE; nothing is queued for later.",
    "budget": "No ceiling set or ceiling reached: refused before sending (ai_budget_rule).",
    "open": "Nothing is sent until DEC-140 is decided.",
}
BUDGET_RULE: dict[str, str] = {
    "set_by": "setAiBudget: owner only, MFA step-up, reason, audited with old and new values.",
    "measured_by": (
        "Token usage reported by the provider for each call, multiplied by the tariff the owner "
        "entered. No usage reported: the reserved upper bound is charged. A report above the possible "
        "bound is charged at the bound, the question fails with COST_REPORT_ABOVE_BOUND and the assistant "
        "stops itself."
    ),
    "before_sending": (
        "The upper bound of the call is reserved in one transaction with a row lock. Spent + "
        "reserved + this call above the ceiling: refused with BUDGET_REACHED, nothing is sent."
    ),
    "at_the_ceiling": (
        "Every question is refused until the next period or a new budget by the owner. It does not only warn."
    ),
    "values": "None proposed; the owner enters them (DEC-140).",
}
# The only cost words allowed in AI schemas: the tariff of the AI provider (REV-1104), never a factory price.
PROVIDER_TARIFF = {
    (name, prop) for name in ("AiBudget", "AiBudgetUpdateRequest") for prop in ("input_price", "output_price")
}
MFA_PERMISSIONS = {
    "platform.rule.approve",
    "platform.rule.publish",
    "platform.config.field.publish",
    "platform.config.layout.approve",
    "platform.config.layout.publish",
    "platform.ops.dead_letter.replay",
    "platform.ops.dead_letter.discard",
    "platform.ops.job.retry",
    "platform.ops.job.force_cancel",
    "ai.gateway.enable",
    "ai.budget.set",
    "ai.tool_policy.approve",
    "ai.audit.read",
}
EXTENDED_RESOURCES = {"/admin/health", "/admin/jobs/{job_id}", "/admin/dynamic-fields/{field_key}"}
CONFIDENTIAL = re.compile(
    r"(^|_)(salary|wage|payroll|price|cost|rial|toman|phone|address|mobile|national|iban|password|secret|token|sql)"
    r"(_|$)",
    re.IGNORECASE,
)


@functools.cache
def doc() -> dict[str, Any]:
    out: dict[str, Any] = yaml.safe_load(PLANNED_PATH.read_text(encoding="utf-8"))
    return out


def operations() -> list[tuple[str, str, dict[str, Any]]]:
    return [(p, m, item[m]) for p, item in doc()["paths"].items() for m in oc.HTTP_METHODS if m in item]


def _ops() -> dict[str, dict[str, Any]]:
    return {op["operationId"]: op for _p, _m, op in operations()}


def _conv() -> dict[str, Any]:
    conv: dict[str, Any] = doc()["x-aleekhan-conventions"]
    return conv


def _schema(name: str) -> dict[str, Any]:
    node: dict[str, Any] = doc()["components"]["schemas"][name]
    return node


def _params(path: str, op: dict[str, Any]) -> set[str]:
    refs = doc()["paths"][path].get("parameters", []) + op.get("parameters", [])
    return {r["$ref"].rsplit("/", 1)[-1] for r in refs}


def _reachable(node: Any, seen: set[str] | None = None) -> set[str]:
    seen = set() if seen is None else seen
    if isinstance(node, dict):
        ref = node.get("$ref", "")
        name = ref.rsplit("/", 1)[-1]
        if ref.startswith("#/components/schemas/") and name not in seen:
            seen.add(name)
            _reachable(_schema(name), seen)
        for value in node.values():
            _reachable(value, seen)
    elif isinstance(node, list):
        for value in node:
            _reachable(value, seen)
    return seen


def _decisions() -> tuple[set[str], dict[str, str]]:
    base = oc.REPO_ROOT / "control" / "decisions"
    register = oc.REPO_ROOT / "handoff" / "11_PROJECT_MANAGEMENT" / "DECISION_REGISTER.csv"
    ids: set[str] = set()
    status: dict[str, str] = {}
    for path in (register, base / "DECISIONS_ADDENDUM.csv", base / "DECISION_LOG.csv"):
        with path.open(encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                ids.add(row["decision_id"].strip())
                if path.name == "DECISION_LOG.csv":
                    status[row["decision_id"]] = row["status"]  # the last row of a decision wins
    return ids, status


# ------------------------------------------------------------------------------------------- document
def test_document_is_valid_and_says_that_it_is_not_merged() -> None:
    validate(doc())
    assert doc()["openapi"].startswith("3.1") and doc()["info"]["version"] == "0.20.0-unmerged"
    for path, item in doc()["paths"].items():
        assert item["x-aleekhan-merged-into-main-contract"] is False, path
        assert not {"x-aleekhan-status", "x-aleekhan-step"} & set(item), (
            path
        )  # implemented: no planned marker
    for path, method, op in operations():
        assert "x-aleekhan-status" not in op and "x-aleekhan-pending-proposal" not in op, (method, path)
        assert len(op["tags"]) == 1 and op["tags"][0] in _conv()["tags"], op["operationId"]
    assert (
        "not formally started" in _conv()["status"] and "not part of openapi-draft.yaml" in _conv()["status"]
    )
    done = _conv()["implemented_phase11"]
    assert done["merged_into_main_contract"] is False and done["not_routed"] == []
    assert "N11-" not in str(doc()["paths"]) + str(doc()["components"])  # the log has numbers now


def test_no_clash_with_the_main_contract_except_declared_extensions() -> None:
    counts = Counter(op["operationId"] for _p, _m, op in operations())
    assert [k for k, n in counts.items() if n > 1] == []
    assert not set(counts) & {op["operationId"] for _p, _m, op in oc.operations()}
    main = set(oc.spec()["paths"])
    assert not set(doc()["paths"]) & main
    declared = set()
    for path, item in doc()["paths"].items():
        parents = {m for m in main if path.startswith(m + "/")}
        ext = item.get("x-aleekhan-extends-resource")
        if parents:
            assert ext == max(parents, key=len), path
            declared.add(ext)
        else:
            assert ext is None, path
    assert declared == set(_conv()["extends_resources"]) == EXTENDED_RESOURCES


def test_restated_components_equal_the_main_contract() -> None:
    main = oc.spec()["components"]
    for section, names in _conv()["restated_components"].items():
        for name in names:
            mine = doc()["components"][section][name]
            if name == "ErrorCode":  # other phases may add codes; this file adds none
                assert set(mine["enum"]) <= set(main[section][name]["enum"])
            else:
                assert mine == main[section][name], (section, name)
        own = set(doc()["components"][section]) - set(names)
        assert not own & set(main.get(section, {})) or section == "parameters", section


# ------------------------------------------------------------------------------------------- conventions
def test_every_operation_needs_session_and_a_permission() -> None:
    assert doc()["security"] == [{"sessionCookie": []}]
    existing = {op.get("x-aleekhan-permission") for _p, _m, op in oc.operations()}
    for path, _method, op in operations():
        op_id, perm = op["operationId"], op["x-aleekhan-permission"]
        assert "security" not in op, op_id  # nothing overrides the document-level session requirement
        assert PERMISSION.match(perm) and perm in op["description"], op_id
        assert perm in existing or "PROPOSED, DEC-134" in op["description"], op_id
        assert {"401", "403", "429"} <= set(op["responses"]), op_id
        if "{" in path:
            assert "404" in op["responses"], op_id  # out of scope = 404 (BOLA/IDOR)
        assert (perm.startswith("ai.")) is (op["tags"][0] in AI_TAGS), op_id


def test_mutations_require_idempotency_and_if_match() -> None:
    exempt, on_create = set(_conv()["if_match_exempt"]), set(_conv()["if_match_on_create"])
    assert exempt == {"disableAiGateway"} and on_create == {"addRuleGoldenCases", "enableAiGateway"}
    for path, method, op in operations():
        op_id, refs = op["operationId"], _params(path, op)
        assert method != "delete", op_id
        if method not in MUTATING:
            assert not refs & {"IdempotencyKey", "IfMatch"} and "requestBody" not in op, op_id
            continue
        if op_id in _conv()["side_effect_free_operations"]:
            assert not refs & {"IdempotencyKey", "IfMatch"} and "Side-effect free" in op["description"], op_id
            continue
        assert "IdempotencyKey" in refs and {"409", "422", "428"} <= set(op["responses"]), op_id
        last = path.rsplit("/", 1)[-1]
        action = method == "post" and "{" in path and last not in _conv()["sub_collections"]
        needs = (method == "patch" or action or op_id in on_create) and op_id not in exempt
        assert ("IfMatch" in refs) is needs, op_id
        assert ("412" in op["responses"]) is needs, op_id


def _marks(key: str) -> dict[str, set[str]]:
    return {k: set(op[key]) for k, op in _ops().items() if key in op}


def test_blocked_operations_are_refused_and_decided_ones_are_logged() -> None:
    registered, status = _decisions()
    blocked, decided = _marks("x-aleekhan-blocked-by"), _marks("x-aleekhan-decided-by")
    part = _marks("x-aleekhan-blocked-in-part-by")
    assert blocked == REQUIRED_BLOCKS == {k: set(v) for k, v in _conv()["blocked_by_decisions"].items()}
    assert part == IN_PART == {k: set(v) for k, v in _conv()["blocked_in_part_by_decisions"].items()}
    assert decided == DECIDED
    applied = _marks("x-aleekhan-provisional-by")
    assert applied == PROVISIONAL == {k: set(v) for k, v in _conv()["provisional_by_decisions"].items()}
    for op_id, numbers in applied.items():
        assert all(f"{d} PROVISIONAL" in " ".join(_ops()[op_id]["description"].split()) for d in numbers), (
            op_id
        )
    for op_id in blocked.keys() | part.keys():
        op = _ops()[op_id]
        assert "409" in op["responses"] and "RULE_NOT_APPROVED" in op["description"], op_id
        for decision in blocked.get(op_id, set()) | part.get(op_id, set()):
            assert decision in op["description"], (op_id, decision)
    for decision in set().union(*blocked.values(), *part.values()):
        assert decision in registered and status.get(decision) != "APPROVED", decision
    assert {status.get(d) for v in decided.values() for d in v} == {"APPROVED"}
    assert {status.get(d) for v in applied.values() for d in v} <= {"PROVISIONAL"}


def test_decision_markers_are_the_gates_of_the_engine() -> None:
    applied = _marks("x-aleekhan-provisional-by")
    blocked, decided = _marks("x-aleekhan-blocked-by"), _marks("x-aleekhan-decided-by")
    assert _conv()["proposal_decisions"] == {
        **{k: v for k, v in gates.PROPOSAL_DECISION.items() if v is not None},
        "N11-5": "DEC-110",
    }
    for name, refs in gates.OPERATION_GATES.items():
        if name == "sampleHealth":  # a runner of the server, no operation
            continue
        numbers = {str(gates.decision_of(r)) for r in refs}
        shut = {str(gates.decision_of(r)) for r in gates.closed(name)}
        assert blocked.get(name, set()) == shut, name
        label = {d: rules.APPROVED_RULE_DECISIONS[d].split(" ")[0] for d in numbers - shut}
        assert decided.get(name, set()) == {d for d, x in label.items() if x == "APPROVED"}, name
        assert applied.get(name, set()) == {d for d, x in label.items() if x == "PROVISIONAL"}, name
    # a condition, no gate of the operation: decided, but not in the list of the gates
    assert gates.is_open(gates.CONDITIONAL_GATES["scope_precedence"])
    assert rules.APPROVED_RULE_DECISIONS["DEC-144"].startswith("APPROVED option (a)")
    assert decided["getEffectiveRule"] == {"DEC-144"} and "getEffectiveRule" not in applied
    assert set(blocked) <= set(gates.OPERATION_GATES)
    assert set(decided) - set(gates.OPERATION_GATES) == {"getEffectiveRule", "requestJobForceCancel"}
    # answered with no: nothing behind it, so it is in no list of things that are open
    assert not rules.is_rule_approved("DEC-024") and "DEC-024" not in gates.PROPOSAL_DECISION.values()


def test_the_pages_of_a_note_are_the_closed_list_of_the_program() -> None:
    listed = {n: p.path for n, p in pages.PAGES.items()}
    assert _conv()["ai_note_pages"] == listed
    path = doc()["components"]["schemas"]["AiNoteLink"]["properties"]["path"]
    assert path["enum"] == list(listed.values())
    assert all(
        re.fullmatch(r"(/[a-z][a-z-]*)+", p) for p in listed.values()
    )  # inside the program, no form, no record


def test_no_ai_call_can_succeed_while_its_blockers_are_open() -> None:
    # no other operation accepts text for the provider or switches it on
    accepts = {k for k, op in _ops().items() if "AiRequestAccepted" in _reachable(op["responses"])}
    assert accepts - set(_QUESTION) == {"cancelAiRequest"}
    answer = _conv()["provider_decision"]
    assert answer["decision_id"] == "DEC-023" and answer["answer"].startswith("(b) external cloud service")
    assert answer["still_open"] == ["DEC-140"]
    if _decisions()[1].get("DEC-023") != "APPROVED":  # answered in part only: nothing may lean on it
        assert "the decision log keeps DEC-023 OPEN" in answer["note"]


def test_operations_sharing_a_permission_share_the_mfa_flag() -> None:
    flags: dict[str, set[bool]] = {}
    for _p, _m, op in operations():
        flags.setdefault(op["x-aleekhan-permission"], set()).add(op.get("x-aleekhan-mfa-step-up", False))
    assert {p for p, f in flags.items() if len(f) > 1} == set()
    assert {p for p, f in flags.items() if True in f} == MFA_PERMISSIONS


def test_refusal_reasons_use_existing_top_level_codes() -> None:
    codes = set(oc.spec()["components"]["schemas"]["ErrorCode"]["enum"])
    reasons = _conv()["refusal_reasons"]
    assert set(reasons.values()) <= codes and not set(reasons) & codes
    assert reasons == {k.value: v.value for k, v in REASON_CODE.items()}


# ------------------------------------------------------------------------------------------- SEC-02
def test_force_cancel_has_no_success_response_before_dec_024() -> None:
    force = [k for k, op in _ops().items() if re.search(r"force|kill", k + op["x-aleekhan-permission"], re.I)]
    assert force == ["requestJobForceCancel"]
    op = _ops()["requestJobForceCancel"]
    assert not [s for s in op["responses"] if s.startswith(("1", "2", "3"))]
    assert "JOB_PROTECTED" in op["description"] and "audited" in op["description"]
    assert not [p for p in doc()["paths"] if "kill" in p]
    assert "JOB_OWNED_BY_MODULE" in _ops()["retryJob"]["description"]  # DEC-073: no way around the module


# ------------------------------------------------------------------------------------------- AI-01 / AI-02
def test_ai_operations_never_write_business_data() -> None:
    ai = [(p, m, op) for p, m, op in operations() if op["tags"][0] in AI_TAGS]
    assert ai and all(p.startswith(("/ai/", "/admin/ai/")) for p, _m, _op in ai)
    for _path, method, op in ai:
        writes = op.get("x-aleekhan-writes")
        if method in MUTATING:
            assert writes and all(AI_TABLE.match(t) for t in writes), op["operationId"]
        else:
            assert writes is None, op["operationId"]
        assert not re.match(r"^(execute|apply|commit|run|convert)", op["operationId"]), op["operationId"]
    assert _schema("AiTool")["properties"]["effect"]["const"] == "READ"
    assert _schema("AiActionProposal")["properties"]["executable"]["const"] is False
    # outside the AI tags nothing touches the AI tables or reuses an AI permission
    assert not [
        op for _p, _m, op in operations() if op["tags"][0] not in AI_TAGS and "x-aleekhan-writes" in op
    ]


def test_ai_tools_are_existing_read_operations_with_their_own_permission() -> None:
    main = {op["operationId"]: (m, op) for _p, m, op in oc.operations()}
    tools = _conv()["ai_tool_catalogue"]
    assert [t["tool_key"] for t in tools] == _schema("AiToolKey")["enum"]
    for tool in tools:
        assert tool["effect"] == "READ", tool
        source = tool["source_operation"]
        if source is None:  # nothing to call yet: the tool stays unavailable
            assert tool["depends_on"] == "PHASE_07" and tool["required_permission"] is None, tool
            continue
        method, op = main[source]
        assert method == "get" and not op.get("x-aleekhan-mfa-step-up"), tool
        assert op["x-aleekhan-permission"] == tool["required_permission"], tool
    assert {t["tool_key"] for t in tools if t["depends_on"] in ("PHASE_06", "PHASE_07")} == {
        "stock_availability",
        "material_gap_status",
        "production_status",
    }


def test_ai_has_no_confidential_domain_field_or_free_query() -> None:
    assert {"PAYROLL", "PRICE_AND_COST", "CUSTOMER_CONTACT", "CREDENTIALS"} <= set(
        _conv()["ai_excluded_domains"]
    )
    for tool in _conv()["ai_tool_catalogue"]:
        assert not CONFIDENTIAL.search(tool["tool_key"]), tool
        assert not (tool["required_permission"] or "").startswith(("hr.", "payroll.", "costing.")), tool
    nodes = [
        [op.get("requestBody", {}), op["responses"]] for op in _ops().values() if op["tags"][0] in AI_TAGS
    ]
    for name in _reachable(nodes):
        for prop in _schema(name).get("properties", {}):
            assert (name, prop) in PROVIDER_TARIFF or not CONFIDENTIAL.search(prop), (name, prop)
    assert set(_schema("AiQuestionRequest")["properties"]) == {
        "question"
    }  # no scope, tool or role from the client
    assert "S3" not in _schema("AiToolPermission")["properties"]["max_security_class"]["enum"]


def test_ai_gateway_is_off_by_default_and_answers_need_a_source() -> None:
    status = _schema("AiGatewayStatus")
    assert "OFF is the installed state" in status["properties"]["state"]["description"]
    assert {"NONE", "LOCAL", "EXTERNAL"} == set(status["properties"]["provider_kind"]["enum"])
    assert "endpoint" not in status["properties"]
    assert "x-aleekhan-blocked-by" not in _ops()["disableAiGateway"]  # the stop always works
    assert "at least one source" in _schema("AiRequest")["description"]
    assert set(_schema("AiRequestAccepted")["properties"]) == {"request_id", "state", "row_version"}
    assert not {"question", "answer_text"} & set(_schema("AiAuditRow")["properties"])


def _source_field(schema: dict[str, Any], path: str) -> dict[str, Any]:
    """The field of the main contract behind a dotted allow-list path (KeyError when it does not exist)."""
    node = schema
    for part in path.split("."):
        node = oc._resolve(node)
        if node.get("type") == "array":
            node = oc._resolve(node["items"])
        node = node["properties"][part]
    return node


def test_outbound_allow_list_is_exactly_the_approved_one() -> None:
    allow = _conv()["ai_outbound_allow_list"]
    assert allow["categories"] == ["ORDERS", "SERIALS", "PLAN", "STOCK"]
    tools = allow["tools"]
    got = {k: (t["category"], set(t["fields"]), set(t["placeholder_fields"])) for k, t in tools.items()}
    assert got == OUTBOUND
    # every tool is either approved or listed as not approved; no overlap, no third state
    assert set(_conv()["ai_outbound_not_approved"]) == NOT_APPROVED
    assert set(got) | NOT_APPROVED == set(_schema("AiToolKey")["enum"]) and not set(got) & NOT_APPROVED
    assert tools["stock_availability"]["release_after"] == "PHASE_06 Gate"
    assert set(allow["event_kinds"]) == EVENT_KINDS
    decision = _conv()["outbound_data_decision"]
    assert decision["decision_id"] == "DEC-110" and "without customer names" in decision["answer"]


def test_no_unapproved_category_or_customer_name_is_sendable() -> None:
    tools = _conv()["ai_outbound_allow_list"]["tools"]
    catalogue = {t["tool_key"]: t for t in _conv()["ai_tool_catalogue"]}
    main = {op["operationId"]: op for _p, _m, op in oc.operations()}
    for key, tool in tools.items():
        assert key not in NOT_APPROVED, key
        op = main[catalogue[key]["source_operation"]]
        body = op["responses"]["200"]["content"]["application/json"]["schema"]
        for field in tool["fields"]:
            _source_field(body, field)  # a real field of the source, not an invented one
            assert not IDENTITY_OR_TEXT.search(field) and not CONFIDENTIAL.search(field), (key, field)
            assert not re.search(r"customer|brand|resource_id|quality|downtime|gap", field), (key, field)
        for field in tool["placeholder_fields"]:  # identity leaves only as a random placeholder
            _source_field(body, field)
            assert field in {"customer_id", "brand_id"} and field not in tool["fields"], (key, field)
    for op_id in ("approveAiToolPermission", "askAiQuestion"):
        assert "409" in _ops()[op_id]["responses"], op_id
    assert "AI_DATA_NOT_APPROVED" in _ops()["approveAiToolPermission"]["description"]
    assert _conv()["refusal_reasons"]["AI_DATA_NOT_APPROVED"] == "RULE_NOT_APPROVED"
    rules = " ".join(_conv()["ai_outbound_allow_list"]["row_rules"])
    assert "PERSON or SKILL are dropped" in rules


def test_only_filtered_data_may_leave_the_company() -> None:
    """DEC-023 (b): egress, allow-list, placeholders, the user's own text, ceiling and outage."""
    rule = _conv()["ai_outbound_rule"]
    assert rule == OUTBOUND_RULE
    assert "NEEDS_CONFIRMATION" in _schema("AiRequestState")["enum"]
    assert "outbound_question" in _schema("AiRequest")["properties"]  # the user sees what is sent
    assert {"PERSONAL_DATA_IN_QUESTION", "BUDGET_REACHED"} <= set(_schema("AiRefusalReason")["enum"])
    assert "always waits in NEEDS_CONFIRMATION" in _ops()["askAiQuestion"]["description"]
    call = _schema("AiToolCall")["properties"]
    assert "never their values" in call["fields_sent"]["description"] and "pseudonym_count" in call
    budget = _schema("AiGatewayStatus")["properties"]["budget_state"]
    assert "NOT_SET" in budget["enum"] and "refuse every question" in budget["description"]


def test_names_are_shown_only_to_readers_of_the_customer() -> None:
    """REV-1101: placeholders become names at display time, for holders of identity.customer.read only."""
    rule = _conv()["ai_outbound_rule"]
    main = {op["operationId"]: op for _p, _m, op in oc.operations()}
    assert main["getCustomer"]["x-aleekhan-permission"] == "identity.customer.read"
    assert "only if the reader holds identity.customer.read" in rule["name_display"]
    answer = _schema("AiRequest")["properties"]["answer_text"]["description"]
    assert "Stored with placeholders" in answer and "otherwise the placeholder is shown" in answer
    assert "whether or not such a customer exists" in rule["typed_name_without_permission"]


def test_a_question_is_sent_without_history() -> None:
    """REV-1102: no earlier turn leaves the company again."""
    assert _conv()["ai_outbound_rule"]["history"].startswith("Each question is sent alone.")
    assert "Each question is sent alone" in _ops()["askAiQuestion"]["description"]
    assert set(_schema("AiQuestionRequest")["properties"]) == {"question"}  # no way to attach a history


def test_typed_codes_are_resolved_locally_with_the_users_permission() -> None:
    """REV-1103: order, serial and material codes -> internal id, before anything is sent."""
    rule = _conv()["ai_local_resolution"]
    main = {op["operationId"]: (m, op) for _p, m, op in oc.operations()}
    got = {k: (r["source_operation"], r["match_field"], r["returns"]) for k, r in rule["resolvers"].items()}
    assert got == {
        "ORDER": ("listCustomerOrders", "order_no", "order_id"),
        "SERIAL": ("listSerials", "serial_number", "serial_id"),
        "MATERIAL": ("listMaterials", "code", "material_id"),
    }
    assert set(got) == set(_schema("AiLocalReference")["properties"]["kind"]["enum"])
    for resolver in rule["resolvers"].values():
        method, op = main[resolver["source_operation"]]
        assert method == "get" and resolver["effect"] == "READ", resolver
        assert op["x-aleekhan-permission"] == resolver["required_permission"], resolver
        body = op["responses"]["200"]["content"]["application/json"]["schema"]
        _source_field(body, f"items.{resolver['match_field']}")
        _source_field(body, f"items.{resolver['returns']}")
    assert rule["when"].startswith("Before anything is sent") and rule["match"].startswith("Exact equality")
    assert set(_schema("AiLocalReference")["properties"]["outcome"]["enum"]) == {"RESOLVED", "NOT_FOUND"}
    assert "never sent" in rule["output"] and "asking user" in rule["access"]


def test_cost_ceiling_is_set_by_the_owner_and_stops_the_gateway() -> None:
    """REV-1104: where the ceiling is set, how use is measured, what happens at the ceiling. No values."""
    assert _conv()["ai_budget_rule"] == BUDGET_RULE
    op = _ops()["setAiBudget"]
    assert op["x-aleekhan-permission"] == "ai.budget.set" and op["x-aleekhan-mfa-step-up"] is True
    assert "audited" in op["description"] and op["x-aleekhan-writes"] == ["platform_ai_budget"]
    body = _schema("AiBudgetUpdateRequest")
    assert {"ceiling_amount", "input_price", "output_price", "currency", "period", "reason"} <= set(
        body["required"]
    )
    for name in ("AiBudget", "AiBudgetUpdateRequest"):  # no value is proposed anywhere
        assert not re.search(r"'(default|example|examples|const)':", str(_schema(name))), name
    assert {"input_tokens", "output_tokens", "unreported_count", "spent_amount"} <= set(
        _schema("AiUsageRow")["properties"]
    )
    assert "setAiBudget" in _ops()["enableAiGateway"]["description"]


def test_trace_and_audit_rows_carry_no_returned_values() -> None:
    """REV-1105: the exact property sets; a new field needs a review."""
    assert set(_schema("AiToolCall")["properties"]) == {
        "call_no",
        "tool_key",
        "outcome",
        "permission_checked",
        "record_count",
        "fields_sent",
        "pseudonym_count",
        "fields_withheld",
        "started_at",
        "duration_ms",
    }
    assert set(_schema("AiAuditRow")["properties"]) == {
        "request_id",
        "user_id",
        "state",
        "refusal_reason",
        "tool_call_count",
        "denied_call_count",
        "created_at",
    }
    assert set(_schema("AiTrace")["properties"]) == {
        "request_id",
        "provider_key",
        "model_ref",
        "policy_version",
        "tool_calls",
        "refusal_reason",
    }
    for name in ("AiToolCall", "AiAuditRow", "AiTrace"):
        assert _schema(name)["additionalProperties"] is False, name


def test_tools_call_only_the_listed_read_functions() -> None:
    """REV-1107: a closed list of read functions, each call in a READ ONLY transaction."""
    rule = _conv()["ai_tool_execution"]
    sendable = set(_conv()["ai_outbound_allow_list"]["tools"])
    assert set(rule["read_functions"]) == sendable | {"resolve_order", "resolve_serial", "resolve_material"}
    for key, entry in rule["read_functions"].items():
        assert entry["exists"] or entry["needed"], key
        if entry["exists"]:  # the named function is really there
            module, name = entry["exists"].rsplit(".", 1)
            source = oc.REPO_ROOT / "backend" / "platform_core" / (module.replace(".", "/") + ".py")
            assert f"\ndef {name}(" in source.read_text(encoding="utf-8"), key
    assert "READ ONLY transaction" in rule["rule"] and "in its own transaction" in rule["rule"]
    assert "without the representative name" in rule["order_lookup"]


# ------------------------------------------------------------------------------------------- rules / layouts
def test_rules_are_closed_trees_with_rollback_as_a_new_revision() -> None:
    ops = set(_schema("RuleExpression")["properties"]["op"]["enum"])
    assert not ops & {"CALL", "FUNCTION", "SQL", "SCRIPT", "EVAL"}
    assert "restored_from_revision_id" in _schema("RuleRevision")["properties"]
    assert "restored_from_revision_id" in _schema("FormLayoutRevision")["properties"]
    assert "never uses a default" in _schema("EffectiveRule")["description"]
    assert "NOT_AVAILABLE" in _schema("SimulationImpact")["properties"]["availability"]["enum"]
    assert _schema("LayoutValidation")["properties"]["history_affected_count"]["const"] == 0
