"""Rules for the PHASE_07 operations PLANNED in docs/api/planned/phase-07.yaml (step 07.1, work ahead).

PHASE_07 is not formally started, so its contract part lives next to the shared contract instead of inside it.
Nothing here is routed. The tests pin what step 07.4 may not weaken, and that the part can be merged:

* the part is valid OpenAPI 3.1 and self-contained; paths, operationIds, tags and new component names do not
  collide with docs/api/openapi-draft.yaml, and every component it shares is an exact copy;
* session + proposed permission on every operation; ``Idempotency-Key`` on every mutation; ``If-Match`` on
  every action on an existing resource; no DELETE;
* blocked operations name registered decisions that are not APPROVED; pending ones name an N7 proposal;
* Gate rules: piece quantities are integers (WIP-01), production writes no quality result, the public board
  and the terminal show no personal data, no salary / price / cost field, no SWU field (its
  number is not given).
"""

from __future__ import annotations

import csv
import functools
import re
from collections.abc import Iterator
from typing import Any

import yaml
from openapi_spec_validator import validate

from platform_core.production.route import UnitKind, Warning7
from platform_core.production.separate import SeparateKind

from . import openapi_contract as oc

PART_PATH = oc.REPO_ROOT / "docs" / "api" / "planned" / "phase-07.yaml"
DISCOVERY = oc.REPO_ROOT / "docs" / "discovery" / "PHASE_07_DISCOVERY.md"
INPUTS = oc.REPO_ROOT / "docs" / "discovery" / "PHASE_07_DECISION_INPUTS.md"
STEP = "07.4"
PREFIXES = ("/production/", "/maintenance/")
PERMISSION = re.compile(r"^(production|maintenance)\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
PROPOSAL = re.compile(r"^DEC-123$")  # N7-k = DEC-(111+k)
MUTATING = {"post", "put", "patch", "delete"}
REQUIRED_BLOCKS = {
    "issueBundleLabel": {"DEC-018"},
    "lookUpBundleLabel": {"DEC-018"},
    "registerTerminalDevice": {"DEC-018"},
    "revokeTerminalDevice": {"DEC-018"},
    "syncOfflineEvents": {"DEC-018"},
    "resolveOfflineConflict": {"DEC-018"},
}
REQUIRED_PENDING = {
    "cancelWorkOrder": {"DEC-123"},
}
MFA_PERMISSIONS = {
    "production.line_split.approve",
    "production.replacement.approve",
    "production.order.cancel",
    "production.reason_code.approve",
    "production.terminal_device.manage",
}
EXISTING_TOP_LEVEL = {
    "VALIDATION_FAILED",
    "STATE_TRANSITION_NOT_ALLOWED",
    "ACCESS_DENIED",
    "SELF_APPROVAL_FORBIDDEN",
    "RULE_NOT_APPROVED",
}
MONEY = re.compile(
    r"(^|_)(cost|price|prices|tax|vat|salary|wage|bonus|pay|payroll|rial|toman|amount|discount)(_|$)", re.I
)
QUALITY_RESULT = re.compile(r"(^|_)(grade|swu)(_|$)", re.I)
PERSONAL = re.compile(
    r"(^|_)(member|user|person|operator|participant|participants|employee|display|captured|recorded|serial|customer|order)(_|$)",
    re.I,
)
# Material quantities are decimal text with a unit; everything else that ends in _qty counts pieces.
MATERIAL_SCHEMAS = {
    "ProductionMaterialReceipt",
    "AcceptMaterialRequest",
    "CorrectMaterialCountRequest",
    "MaterialCountCorrection",
    "ConsumptionRequest",
    "MaterialReturnRequestCreate",
    "MaterialReturnRequestRecord",
    "BatchMaterialItem",
    "MaterialConsumptionEntry",
    "SparePartNeed",
    "SparePartNeedRequest",
}
QTY = re.compile(r"(^|_)(qty|quantity)$")
UNIQUE_KINDS = ("parameters", "schemas", "headers", "responses", "requestBodies")


@functools.cache
def part() -> dict[str, Any]:
    with PART_PATH.open(encoding="utf-8") as fh:
        doc: dict[str, Any] = yaml.safe_load(fh)
    return doc


def _ops() -> Iterator[tuple[str, str, dict[str, Any]]]:
    for path, item in part()["paths"].items():
        for method in oc.HTTP_METHODS:
            if method in item:
                yield path, method, item[method]


def _by_id() -> dict[str, dict[str, Any]]:
    return {op["operationId"]: op for _p, _m, op in _ops()}


def _conv() -> dict[str, Any]:
    conv: dict[str, Any] = part()["x-aleekhan-conventions"]["planned_phase07"]
    return conv


def _shared() -> dict[str, list[str]]:
    shared: dict[str, list[str]] = part()["x-aleekhan-conventions"]["shared_components"]
    return shared


def _own_schemas() -> dict[str, dict[str, Any]]:
    schemas: dict[str, dict[str, Any]] = part()["components"]["schemas"]
    return {n: s for n, s in schemas.items() if n not in _shared()["schemas"]}


def _schema(name: str) -> dict[str, Any]:
    node: dict[str, Any] = part()["components"]["schemas"][name]
    return node


def _refs(node: Any) -> Iterator[str]:
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str):
            yield ref
        for value in node.values():
            yield from _refs(value)
    elif isinstance(node, list):
        for value in node:
            yield from _refs(value)


def _reachable(node: Any) -> set[str]:
    seen: set[str] = set()
    todo = [node]
    while todo:
        for ref in _refs(todo.pop()):
            if ref.startswith("#/components/schemas/"):
                name = ref.rsplit("/", 1)[-1]
                if name not in seen:
                    seen.add(name)
                    todo.append(_schema(name))
    return seen


def _properties(names: set[str]) -> set[str]:
    return {prop for n in names for prop in _schema(n).get("properties", {})}


def _param_refs(path: str, op: dict[str, Any]) -> set[str]:
    refs = [p.get("$ref", "") for p in part()["paths"][path].get("parameters", []) + op["parameters"]]
    return {r.rsplit("/", 1)[-1] for r in refs}


def _decision_status() -> tuple[set[str], dict[str, str]]:
    registered: set[str] = set()
    status: dict[str, str] = {}
    control = oc.REPO_ROOT / "control" / "decisions"
    for path in (
        oc.REPO_ROOT / "handoff" / "11_PROJECT_MANAGEMENT" / "DECISION_REGISTER.csv",
        control / "DECISIONS_ADDENDUM.csv",
        control / "DECISION_LOG.csv",
    ):
        with path.open(encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                registered.add(row["decision_id"].strip())
                if path.name == "DECISION_LOG.csv":
                    status[row["decision_id"].strip()] = row["status"]  # last row wins
    return registered, status


# ------------------------------------------------------------------------------- validity and merge
def test_part_is_valid_openapi_and_marked_as_planned_work_ahead() -> None:
    validate(part())
    assert part()["openapi"] == oc.spec()["openapi"]
    assert part()["servers"] == oc.spec()["servers"]
    assert _conv()["formally_started"] is False and _conv()["step"] == STEP
    assert "not formally started" in part()["info"]["summary"]
    assert (len(list(_ops())), len(part()["paths"])) == (122, 109)
    for path, item in part()["paths"].items():
        assert item[oc.PLANNED_MARKER] == oc.PLANNED_VALUE and item["x-aleekhan-step"] == STEP, path
        assert path.startswith(PREFIXES), path


def test_part_has_no_duplicate_mapping_key() -> None:
    class Loader(yaml.SafeLoader):
        pass

    def no_duplicates(loader: yaml.SafeLoader, node: yaml.MappingNode, deep: bool = False) -> Any:
        keys = [loader.construct_object(k, deep=True) for k, _v in node.value]
        assert len(keys) == len(set(keys)), (node.start_mark.line + 1, keys)
        return yaml.SafeLoader.construct_mapping(loader, node, deep=True)

    Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, no_duplicates)
    yaml.load(PART_PATH.read_text(encoding="utf-8"), Loader=Loader)  # noqa: S506


def _shape(path: str) -> str:
    return re.sub(r"{[^}]+}", "{}", path)


def test_part_merges_into_the_shared_contract_without_collision() -> None:
    main = oc.spec()
    ids = [op["operationId"] for _p, _m, op in _ops()]
    assert len(ids) == len(set(ids))
    # Before the merge nothing may overlap. After it the shared file carries the PHASE_07 paths and this part
    # is removed together with this test, so an overlap here is always a mistake.
    assert not {_shape(p) for p in part()["paths"]} & {_shape(p) for p in main["paths"]}
    assert not set(ids) & {op["operationId"] for _p, _m, op in oc.operations()}
    tags = {t["name"] for t in part()["tags"]}
    assert tags == set(_conv()["tags"]) == {t for _p, _m, op in _ops() for t in op["tags"]}
    assert not tags & {t["name"] for t in main["tags"]}
    for kind in UNIQUE_KINDS:
        mine, theirs = part()["components"].get(kind, {}), main["components"].get(kind, {})
        assert set(mine) & set(theirs) == set(_shared().get(kind, [])), kind
        for name in _shared().get(kind, []):
            assert mine[name] == theirs[name], f"{kind}/{name} differs from the shared contract"
    assert part()["components"]["securitySchemes"] == main["components"]["securitySchemes"]


def test_every_component_is_used() -> None:
    used = set(_refs(part()))
    for kind in UNIQUE_KINDS:
        for name in part()["components"].get(kind, {}):
            assert f"#/components/{kind}/{name}" in used, (kind, name)


# ------------------------------------------------------------------------------- access and mutations
def test_every_operation_needs_session_and_a_proposed_permission() -> None:
    assert part()["security"] == [{"sessionCookie": []}]
    existing = {op.get("x-aleekhan-permission") for _p, _m, op in oc.operations()}
    for path, method, op in _ops():
        op_id = op["operationId"]
        assert "security" not in op, op_id  # nothing opts out of the session, the hall board included
        permission = op["x-aleekhan-permission"]
        assert PERMISSION.match(permission) and permission not in existing, op_id
        assert "DEC-112" in op["description"], op_id
        assert {"400", "401", "403", "429"} <= set(op["responses"]), op_id
        assert "RequestId" in _param_refs(path, op), op_id
        if "{" in path:
            assert "404" in op["responses"], (method, path)  # out of scope = 404 (BOLA/IDOR)


def test_mutations_require_idempotency_and_actions_require_if_match() -> None:
    subs = set(_conv()["sub_collections"])
    assert _conv()["side_effect_free_operations"] == []
    for path, method, op in _ops():
        op_id, refs, last = op["operationId"], _param_refs(path, op), path.rsplit("/", 1)[-1]
        assert method != "delete", op_id
        if method not in MUTATING:
            assert not {"IdempotencyKey", "IfMatch"} & refs, op_id
            continue
        assert "IdempotencyKey" in refs, op_id
        assert {"409", "422", "428"} <= set(op["responses"]), op_id
        if method == "patch" or ("{" in path and last not in subs):
            assert "IfMatch" in refs and "412" in op["responses"], op_id


def test_lists_are_paged() -> None:
    for path, method, op in _ops():
        if method == "get" and any(r.endswith("/PageMeta") for r in _refs(_response(op))):
            assert {"Cursor", "PageSize"} <= _param_refs(path, op), op["operationId"]


def _response_name(op: dict[str, Any]) -> str:
    ok = next(r for status, r in op["responses"].items() if status in {"200", "201"})
    ref: str = ok["content"]["application/json"]["schema"]["$ref"]
    return ref.rsplit("/", 1)[-1]


def _response(op: dict[str, Any]) -> dict[str, Any]:
    return _schema(_response_name(op))


# ------------------------------------------------------------------------------- open decisions
def test_blocked_operations_name_open_registered_decisions() -> None:
    registered, status = _decision_status()
    blocked = {
        i: set(op["x-aleekhan-blocked-by"]) for i, op in _by_id().items() if "x-aleekhan-blocked-by" in op
    }
    assert blocked == REQUIRED_BLOCKS
    assert {k: set(v) for k, v in _conv()["blocked_by_decisions"].items()} == REQUIRED_BLOCKS
    for op_id, decisions in blocked.items():
        op = _by_id()[op_id]
        assert "409" in op["responses"] and "RULE_NOT_APPROVED" in op["description"], op_id
        for decision in decisions:
            assert decision in registered and status.get(decision) != "APPROVED", (op_id, decision)
            assert decision in op["description"], op_id


def test_pending_operations_name_a_documented_proposal() -> None:
    key = "x-aleekhan-pending-proposal"
    pending = {i: set(op[key]) for i, op in _by_id().items() if key in op}
    assert pending == REQUIRED_PENDING
    assert {k: set(v) for k, v in _conv()["pending_new_decisions"].items()} == REQUIRED_PENDING
    documented = set(re.findall(r"^## .*?(DEC-[0-9]+)\b", INPUTS.read_text(encoding="utf-8"), re.M))
    for op_id, proposals in pending.items():
        op = _by_id()[op_id]
        assert all(PROPOSAL.match(p) for p in proposals) and proposals <= documented, op_id
        assert "409" in op["responses"] and "RULE_NOT_APPROVED" in op["description"], op_id


def _decided() -> dict[str, str]:
    """DEC id -> its row, wherever and however the register writes it: ``N7-k`` or ``DEC-(111+k)`` in the
    first cell of the temporary register, or a row of the decision log. The newest file wins."""
    control = oc.REPO_ROOT / "control" / "decisions"
    out: dict[str, str] = {}
    for name in ("PHASE_07_WORKAHEAD_DECISIONS.md", "DECISION_LOG.md"):
        path = control / name
        for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
            if not line.startswith("|"):
                continue
            first = line.split("|")[1].strip()
            # F-3, N7-13b, "DEC-122, wrong count": a later part of a decision, not its row
            if not re.match(r"(N7|DEC)-\d+\b(?!,)", first):
                continue
            if m := re.search(r"\bDEC-(\d+)\b", first):
                out[f"DEC-{int(m[1])}"] = line
            elif m := re.search(r"\bN7-(\d+)\b", first):
                out[f"DEC-{111 + int(m[1])}"] = line
    return out


def test_decided_proposals_are_no_longer_pending() -> None:
    decided = _decided()
    approved = {f"DEC-{n}" for n in range(112, 125) if n != 123}
    for item in approved:
        option = "(c)" if item == "DEC-120" else "(a)"
        assert "APPROVED" in decided[item] and option in decided[item], item
    assert not approved & {p for v in REQUIRED_PENDING.values() for p in v}
    assert _conv()["permission_matrix"].startswith("APPROVED v7.0")
    for op_id in ("releaseWorkOrder", "startOperation", "startReworkActivity"):
        text = " ".join(_by_id()[op_id]["description"].split())
        assert "DEC-116 (a) APPROVED" in text and "RULE_NOT_APPROVED" not in text, op_id
    said = {
        "DEC-113": ("reviseShiftTarget",),
        "DEC-114": ("requestLineSplit", "approveLineSplit"),
        "DEC-115": ("recordScrap", "requestReplacement", "approveReplacement", "completeReworkOrder"),
        "DEC-117": ("reverseProductionEntry",),
        "DEC-118": ("submitShiftHandover", "acceptShiftHandover", "disputeShiftHandover"),
        "DEC-119": ("startProductionDowntime", "approveReasonCode"),
        "DEC-121": ("getPublicLineBoard",),
        "DEC-122": ("acceptIssuedMaterial", "recordMaterialConsumption", "getBatchMaterialUse"),
        "DEC-124": (
            *("openMaintenanceOrder", "addSparePartNeed", "completeMaintenanceOrder"),
            *("cancelMaintenanceOrder", "registerMeasuringInstrument", "recordCalibration"),
        ),
    }
    for op_id in ("getOperatorPerformance", "recordShiftPresence"):  # N7-9
        text = " ".join(_by_id()[op_id]["description"].split())
        assert "DEC-120 (c) APPROVED" in text and "409 RULE" not in text, op_id
    row = _schema("OperatorPerformanceRow")
    assert not [f for f in row["properties"] if re.search("rank|score|swu|pay|salary|price", f)]
    assert "retention" in " ".join(
        INPUTS.read_text(encoding="utf-8").split("## 9.")[1].split("## 10.")[0].split()
    )
    assert "NOT decided" in _conv()["performance_rule"]
    for item, op_ids in said.items():
        for op_id in op_ids:
            text = " ".join(_by_id()[op_id]["description"].split())
            assert re.search(rf"{item} \(a\),? APPROVED", text), op_id
            assert "PROVISIONAL" not in text and "409 RULE" not in text, op_id


def test_a_release_carries_the_confirmed_separate_pairs() -> None:
    op = _by_id()["releaseWorkOrder"]
    assert op["requestBody"]["required"] is True and "WorkOrderReleaseRequest" in str(op["requestBody"])
    request = _schema("WorkOrderReleaseRequest")
    pairs = request["properties"]["confirmed_separate_pairs"]
    assert request["required"] == ["confirmed_separate_pairs"]
    assert pairs["uniqueItems"] is True and "minItems" not in pairs  # nothing asked, nothing stated
    check = _schema("WorkOrderRouteCheck")
    assert {"warnings", "derived_units", "refused_choices", "separate_pairs_to_confirm"} <= set(
        check["required"]
    )
    assert "confirmed_separate_pairs" in _schema("WorkOrder")["required"]
    ends = {"first_operation_id", "second_operation_id"}  # as stored: production_work_order_separate_pair
    assert set(_schema("SeparatePiecePair")["required"]) == ends
    assert set(_schema("SeparatePieceConfirmation")["required"]) == ends | {"confirmed_by", "confirmed_at"}
    question = _schema("SeparatePieceQuestion")
    assert ends < set(question["required"])
    assert set(question["properties"]["kind"]["enum"]) == {k.value for k in SeparateKind}
    assert "SEPARATE_PIECES_NOT_CONFIRMED" in " ".join(op["description"].split())
    assert "SEPARATE_PIECES_NOT_CONFIRMED" in _conv()["refusal_reasons"]
    assert "KIT_NOT_CONFIRMED" not in str(_conv())


def test_attainable_says_when_it_can_be_too_high() -> None:
    for name in ("WorkBatch", "WorkOrderProgress"):
        text = _schema(name)["properties"]["attainable_qty"]["description"]
        assert "too high" in text and "finished_qty never is" in " ".join(text.split())


def test_the_codes_of_the_route_check_are_those_of_the_engine() -> None:
    codes = _schema("RouteCheckWarning")["properties"]["code"]["enum"]
    assert set(codes) == {w.value for w in Warning7}
    assert set(_schema("DerivedOperationUnit")["properties"]["unit"]["enum"]) == {u.value for u in UnitKind}


def test_mfa_belongs_to_the_permission() -> None:
    flags: dict[str, set[bool]] = {}
    for _p, _m, op in _ops():
        flags.setdefault(op["x-aleekhan-permission"], set()).add(op.get("x-aleekhan-mfa-step-up", False))
    assert all(len(f) == 1 for f in flags.values())
    assert {p for p, f in flags.items() if True in f} == MFA_PERMISSIONS


def test_refusal_reasons_map_to_existing_error_codes() -> None:
    reasons = _conv()["refusal_reasons"]
    codes = set(_schema("ErrorCode")["enum"])
    assert set(reasons.values()) <= EXISTING_TOP_LEVEL & codes
    assert not set(reasons) & codes
    assert {"OUTPUT_EXCEEDS_INPUT", "PARALLEL_LINE_NEEDS_SPLIT_APPROVAL", "OFFLINE_ACTOR_MISMATCH"} <= set(
        reasons
    )


FIXED_BLOCKERS = {
    "TOOL_NOT_READY",
    "BATCH_ON_QUALITY_HOLD",
    "LOT_ON_QUALITY_HOLD",
    "QUALITY_HOLD_UNKNOWN",
    "MACHINE_DOWN",
}


def test_tool_and_quality_hold_are_fixed_start_blockers() -> None:
    """REV-0901: TC/03 and TC13 block the start; no option of DEC-116 may weaken them."""
    reasons, rule = _conv()["refusal_reasons"], _conv()["start_blocker_rule"]
    for reason in FIXED_BLOCKERS | {"SKILL_NOT_APPROVED", "SKILL_NOT_VALID"}:
        assert reasons[reason] == "STATE_TRANSITION_NOT_ALLOWED" and reason in rule, reason
    fixed = rule.split("SKILL_NOT_VALID")[0]
    assert "never overridden" in fixed and all(r in fixed for r in FIXED_BLOCKERS)
    for op_id in ("startOperation", "startReworkActivity", "resumeActivity"):
        assert "start_blocker_rule" in _by_id()[op_id]["description"], op_id


def test_the_rule_of_the_own_line_is_told_where_work_begins() -> None:
    """DEC-160 (a), APPROVED 2026-12-30."""
    rule = _conv()["own_line_rule"]
    assert "DEC-160 (a) APPROVED" in rule
    for reason in ("LINE_NOT_OWN", "PERSON_HAS_NO_LINE"):
        assert _conv()["refusal_reasons"][reason] == "STATE_TRANSITION_NOT_ALLOWED" and reason in rule
        for op_id in ("startOperation", "startReworkActivity", "resumeActivity"):
            text = _by_id()[op_id]["description"]
            assert reason in text and "own_line_rule" in text, op_id


def test_no_earned_figure_is_readable_without_a_state_while_the_swu_number_is_open() -> None:
    """REV-0904: earned minutes are a credit. DEC-113 (a) settles who earns, not the number."""
    assert "NOT_DECIDED" in _schema("StandardState")["enum"]
    assert "DEC-113" in _schema("StandardState")["description"]
    earned = set()
    for name, schema in _own_schemas().items():
        for prop, node in schema.get("properties", {}).items():
            if prop.startswith(("earned", "credited")):
                assert "standard_state" in schema["required"], (name, prop)
                assert {"type": "null"} in node["oneOf"], (name, prop)
                earned.add(name)
    readers = {i for i, op in _by_id().items() if earned & _reachable(op["responses"])}
    assert readers == set(_conv()["earned_figures_pending"]) == {"getLineBoard", "getOperatorPerformance"}
    assert all(v == ["DEC-113"] for v in _conv()["earned_figures_pending"].values())


def test_replacement_and_final_batch_state() -> None:
    """REV-0902 / REV-0903 / REV-0905."""
    reasons = _conv()["refusal_reasons"]
    assert {"SCRAP_USED_BY_REPLACEMENT", "REPLACEMENT_ALREADY_USED", "REPLACEMENT_EXCEEDS_SCRAP"} <= set(
        reasons
    )
    assert (
        "ceil(" in _conv()["replacement_rule"] and "allowances" in _schema("ReplacementRequest")["required"]
    )
    assert {"SCRAPPED", "FG_RECEIVED"} <= set(_schema("WorkBatchStatus")["enum"])
    # a state with a human decision has a command
    assert {"closeWorkOrder", "withdrawLineSplit", "cancelReplacement"} <= set(_by_id())
    # finished goods and customer returns enter through events / other phases, never through an operation here
    assert not {p for p, _m, _op in _ops() if re.search(r"finished|receipts/fg|customer|return-batch", p)}
    assert "PARTIALLY_DELIVERED" in _conv()["finished_goods_rule"]


def test_quality_interface_with_reversal_final_gate_and_customer_returns() -> None:
    """Points agreed with PHASE_08 / PHASE_09: services only, never an HTTP operation of Production."""
    services = {"apply_quality_disposition", "reverse_quality_disposition", "open_returned_goods_rework"}
    services |= {"apply_fg_receipt", "reverse_fg_receipt"}
    assert set(_conv()["service_interfaces"]) == services | {"receivable_quantity"}
    discovery = DISCOVERY.read_text(encoding="utf-8")
    assert all(f"\n{s}(caller, *," in discovery for s in services)
    reasons = _conv()["refusal_reasons"]
    for reason in (
        "DISPOSITION_GOODS_RECEIVED",
        "DISPOSITION_REWORK_STARTED",
        "DISPOSITION_UNITS_MOVED",
        "DISPOSITION_REVERSED",
        "QUALITY_ENTRY_NOT_REVERSIBLE",
        "FINAL_GATE_UNCLEAR",
        "RETURN_EXCEEDS_RETURNED_QTY",
        "RETURN_BATCH_NOT_ALLOWED",
        "WORK_ORDER_CLOSED",
    ):
        assert reasons[reason] == "STATE_TRANSITION_NOT_ALLOWED" and f"`{reason}`" in discovery, reason
    assert "QUALITY_ENTRY_NOT_REVERSIBLE" in _by_id()["reverseProductionEntry"]["description"]
    assert {"reversal_id", "reversed_at"} <= set(_schema("QcDispositionLine")["required"])
    submission = _schema("QcSubmission")
    assert {"is_final_gate", "parent_submission_id", "source_id"} <= set(submission["required"])
    assert submission["properties"]["is_final_gate"] == {"type": "boolean"}
    assert _schema("WorkBatchKind")["enum"] == ["STANDARD", "RETURNED_GOODS"]
    assert {"batch_kind", "source_id", "source_work_batch_id"} <= set(_schema("WorkBatch")["required"])
    for op in (
        o for _p, m, o in _ops() if m in MUTATING
    ):  # nobody opens a return batch or sets a gate by HTTP
        body = _properties(_reachable(op.get("requestBody", {})))
        assert not body & {"batch_kind", "source_id", "is_final_gate", "reversal_id", "source_receipt_id"}, (
            op["operationId"]
        )
    assert "fg.receipt.confirmed" in _conv()["finished_goods_rule"]
    assert "fg.receipt.reversed" in _conv()["finished_goods_rule"]


def test_finished_goods_follow_the_last_operation_and_units_with_quality_do_not_move() -> None:
    """REV-0909 to REV-0913."""
    reasons, rule = _conv()["refusal_reasons"], _conv()["finished_goods_rule"]
    assert "min(released at the final gate, good output of the last operation)" in rule
    assert "in its own transaction under the batch lock" in rule
    discovery = DISCOVERY.read_text(encoding="utf-8")
    for reason in (
        "RECEIPT_EXCEEDS_FINISHED",
        "RECEIPT_EXCEEDS_RELEASED",
        "RECEIPT_CONTENT_DIFFERS",
        "RECEIPT_REVERSED",
        "QC_RELEASE_UNKNOWN",
        "RECEIPT_GOODS_SENT_BACK",
        "GOODS_ALREADY_RECEIVED",
        "SPLIT_UNITS_NOT_FREE",
        "SPLIT_TAKES_WHOLE_BATCH",
        "MERGE_BATCH_NOT_FREE",
        "ENTRY_NOT_REVERSIBLE",
    ):
        assert reasons[reason] == "STATE_TRANSITION_NOT_ALLOWED" and f"`{reason}`" in discovery, reason
    assert {"finished_qty", "fg_received_qty", "receivable_qty"} <= set(_schema("WorkBatch")["required"])
    assert "SPLIT_UNITS_NOT_FREE" in _schema("SplitBatchRequest")["description"]
    assert "MERGE_BATCH_NOT_FREE" in _schema("MergeBatchesRequest")["description"]
    assert "never per request" in _schema("ReplacementAllowance")["description"]
    assert "cumulative totals" in _conv()["replacement_rule"]
    assert "ENTRY_NOT_REVERSIBLE" in _by_id()["reverseProductionEntry"]["description"]
    kinds = ["ORDER", "CUSTOMER_RETURN", "STORE_BLOCKED", "RECEIPT_REVERSED"]
    assert _schema("GoodsSourceKind")["enum"] == kinds
    assert all(f"`{k}`" in discovery or k in discovery for k in kinds)


def test_a_wrong_entry_is_corrected_as_decided() -> None:
    """DEC-117 (a), APPROVED 2026-12-23: who and until when is a check of the service."""
    op, rule = _by_id()["reverseProductionEntry"], _conv()["reversal_rule"]
    text = " ".join(op["description"].split())
    assert "DEC-117 (a) APPROVED" in text and "PENDING" not in text
    assert "REVERSAL_WINDOW_CLOSED" in text and "REVERSAL_BREAKS_NEXT_OPERATION" in text
    assert "The service checks who and until when" in rule and "DEC-117 (a) APPROVED" in rule
    section = DISCOVERY.read_text(encoding="utf-8").split("### 7.3.2")[1].split("### 7.3.3")[0]
    for reason in ("REVERSAL_WINDOW_CLOSED", "REVERSAL_BREAKS_NEXT_OPERATION"):
        assert reason in rule and f"`{reason}`" in section and reason in _conv()["refusal_reasons"], reason
    body = op["requestBody"]["content"]["application/json"]["schema"]
    assert body["$ref"].endswith("/ReasonRequest") and op["requestBody"]["required"]


def test_the_day_is_handed_to_the_next_supervisor() -> None:
    """DEC-118 (a), APPROVED 2026-12-23."""
    rule = _conv()["handover_rule"]
    for said in (
        "DEC-118 (a) APPROVED",
        "next working day",
        "same_person",
        "production manager",
        "SHIFT_NOT_TODAY",
    ):
        assert said in rule, said
    assert "same_person" in _schema("ShiftHandover")["required"]
    assert "same_person" in _schema("ShiftHandover")["description"]
    for op_id in ("submitShiftHandover", "acceptShiftHandover", "disputeShiftHandover", "withdrawShift"):
        assert _by_id()[op_id]["x-aleekhan-permission"] == "production.shift.manage"
        body = _properties(_reachable(_by_id()[op_id]["requestBody"]))
        assert not body & {"same_person", "given_by", "received_by"}, op_id  # the server sets them


def test_the_numbers_of_the_later_rules() -> None:
    """DEC-158 and DEC-159 are PROVISIONAL, the others APPROVED."""
    for rule, said in (
        ("send_back_rule", ("DEC-158 (a), PROVISIONAL", "SEND_BACK_RULE_NOT_APPROVED")),
        ("late_stop_rule", ("DEC-159 (a), PROVISIONAL", "LATE_STOP_RULE_NOT_APPROVED")),
        ("own_line_rule", ("DEC-160 (a) APPROVED", "OWN_LINE_RULE_NOT_APPROVED")),
        ("supervisor_rule", ("DEC-161 (a) APPROVED", "SUPERVISOR_RULE_NOT_APPROVED")),
        ("void_stop_rule", ("DEC-164 (a) APPROVED", "VOID_STOP_RULE_NOT_APPROVED")),
    ):
        assert all(x in _conv()[rule] for x in said), rule
    assert "DEC-165" in _schema("ReasonCode")["description"]
    everything = PART_PATH.read_text(encoding="utf-8") + DISCOVERY.read_text(encoding="utf-8")
    assert not re.search(r"question (6|7|9|10)\b", everything)
    for rule in ("own_line_rule", "supervisor_rule", "void_stop_rule"):
        assert "PROVISIONAL" not in _conv()[rule], rule


def test_a_person_is_marked_only_where_somebody_is_chosen() -> None:
    """REV-1964: null, or the username when another active user has the same name."""
    for name in ("LineHelper", "ShiftSupervisorCandidate", "ShiftPresencePerson"):
        assert "name_mark" in _schema(name)["required"]
        assert _schema(name)["properties"]["name_mark"]["type"] == ["string", "null"]
    assert "name_mark" not in _schema("ShiftSupervisorPerson")["properties"]


def test_an_absent_supervisor_is_replaced_by_the_production_manager() -> None:
    """DEC-161 (a), APPROVED 2026-12-30."""
    rule, reasons = _conv()["supervisor_rule"], _conv()["refusal_reasons"]
    text = _by_id()["replaceShiftSupervisor"]["description"]
    for reason, code in (
        ("NO_HANDOVER_WAITS", "STATE_TRANSITION_NOT_ALLOWED"),
        ("SUPERVISOR_NOT_OF_LINE", "STATE_TRANSITION_NOT_ALLOWED"),
        ("SUPERVISOR_HANDED_OVER", "SELF_APPROVAL_FORBIDDEN"),
        ("SUPERVISOR_IS_MANAGER", "SELF_APPROVAL_FORBIDDEN"),
    ):
        assert reasons[reason] == code and reason in rule and reason in text, reason
    for op_id in ("replaceShiftSupervisor", "getShiftSupervisorChoice"):
        assert _by_id()[op_id]["x-aleekhan-permission"] == "production.shift.manage"
        assert "supervisor_rule" in _by_id()[op_id]["description"]
    # the reason may speak of a person: only the read of the production manager has it
    assert "replace_reason" in _schema("ShiftSupervisorChoice")["required"]
    assert not [p for p in _schema("ShiftInstance")["properties"] if "reason" in p]


def test_nothing_is_recorded_offline_for_now() -> None:
    """DEC-018, offline part (a) APPROVED; its other parts still block the same six operations."""
    conv, inputs = _conv(), " ".join(INPUTS.read_text(encoding="utf-8").split())
    for text in (conv["offline_rule"], _by_id()["syncOfflineEvents"]["description"]):
        assert "(a) APPROVED" in text and "OFFLINE_NOT_ALLOWED" in text
    assert "Offline part APPROVED (a)" in inputs
    assert "until DEC-018 is decided" not in PART_PATH.read_text(encoding="utf-8")


def test_units_of_a_reversed_receipt_are_settled() -> None:
    conv, discovery = _conv(), DISCOVERY.read_text(encoding="utf-8")
    assert "source_receipt_id" in discovery.split("open_returned_goods_rework(caller, *,")[1].split("```")[0]
    returned = conv["returned_goods_rule"]
    assert "RECEIPT_REVERSED needs source_receipt_id" in returned
    for reason in (
        "STATE_NOT_ALLOWED",
        "RETURN_EXCEEDS_RETURNED_QTY",
        "GOODS_ALREADY_RECEIVED",
        "DISPOSITION_REVERSED",
    ):
        assert reason in returned, reason
    assert "net received + settled" in conv["finished_goods_rule"]
    batch = _schema("WorkBatch")
    assert "- fg_received_qty - fg_settled_qty" in batch["description"]
    assert {"fg_settled_qty", "source_receipt_id"} <= set(batch["required"])
    piece = {"$ref": "#/components/schemas/PieceBalance"}
    assert batch["properties"]["fg_settled_qty"] == piece
    for name in (
        "fg_received_qty",
        "receivable_qty",
    ):  # null = hidden from who is counting (DEC-188), never 0
        assert batch["properties"][name] == {"oneOf": [piece, {"type": "null"}]}
    assert batch["properties"]["source_receipt_id"] == {"type": ["string", "null"], "format": "uuid"}


def test_a_failed_calibration_is_its_own_state() -> None:
    states = _schema("CalibrationState")
    assert set(states["enum"]) == {"VALID", "EXPIRED", "FAILED", "NEVER_CALIBRATED"}
    assert "ranks above EXPIRED" in states["description"]
    assert "PASS and FAIL on the same day are FAILED" in " ".join(states["description"].split())  # REV-0920
    assert "null" in _schema("CalibrationRecordRequest")["properties"]["valid_until"]["type"]


def test_parallel_work_on_one_unit_and_closed_orders() -> None:
    """REV-0915 / REV-0918, changed by 07.3 part A."""
    conv, reasons = _conv(), _conv()["refusal_reasons"]
    discovery = DISCOVERY.read_text(encoding="utf-8")
    for reason in (
        "SHARED_UNIT_ROUTE_NOT_SUPPORTED",
        "OPERATION_UNIT_UNCLEAR",
        "OPERATION_ON_BUILT_IN_PART",
        "PART_RATIO_NOT_WHOLE",
        "LAST_OPERATION_UNCLEAR",
        "UNIT_POSITION_UNCLEAR",
    ):
        assert reason in reasons and reason in conv["shared_unit_rule"] and f"`{reason}`" in discovery, reason
    for body in ("RecordScrapRequest", "ReworkCompleteRequest"):
        assert "passed_operation_ids" in _schema(body)["properties"], body
        assert "passed_operation_ids" not in _schema(body)["required"], body
    assert {"withdrawn_qty", "parallel_operation_ids"} <= set(_schema("BatchOperation")["required"])
    assert "withdrawn(p, s)" in " ".join(conv["quantity_rule"].split())
    assert "reverse_fg_receipt" in conv["closed_order_rule"]


def test_numbers_quoted_in_the_documents_match_the_contract() -> None:
    conv, text = _conv(), " ".join(DISCOVERY.read_text(encoding="utf-8").split())
    ops, permissions = list(_ops()), {op["x-aleekhan-permission"] for _p, _m, op in _ops()}
    assert f"({len(ops)} operations on {len(part()['paths'])} paths, {len(part()['tags'])} tags, " in text
    assert f"{len(permissions)} permissions)" in text
    assert f"{len(conv['blocked_by_decisions'])} operations blocked by DEC-018" in text
    assert f"{len(conv['pending_new_decisions'])} wait for open proposals" in text
    assert f"{len(conv['refusal_reasons'])} refusal reasons" in text


# ------------------------------------------------------------------------------- Gate rules
def test_piece_quantities_are_integers() -> None:
    assert _schema("PieceCount")["type"] == "integer" and _schema("PieceCount")["minimum"] == 1
    assert _schema("PieceBalance")["type"] == "integer" and _schema("PieceBalance")["minimum"] == 0
    checked = 0
    for name, schema in _own_schemas().items():
        for prop, node in schema.get("properties", {}).items():
            if not QTY.search(prop):
                continue
            targets = {r.rsplit("/", 1)[-1] for r in _refs(node)}
            allowed = {"StockQuantityText"} if name in MATERIAL_SCHEMAS else {"PieceCount", "PieceBalance"}
            assert len(targets) == 1 and targets <= allowed, (name, prop, targets)
            checked += 1
    assert checked > 60
    for name, schema in _own_schemas().items():
        assert '"number"' not in str(schema).replace("'", '"'), name  # no binary float anywhere


def test_wip_rules_are_visible_in_the_contract() -> None:
    operation = _schema("BatchOperation")["properties"]
    assert {"units_per_output", "input_limit_qty", "intake_qty", "out_qty", "wip_ready_qty"} <= set(operation)
    assert "WIP-01" in _conv()["quantity_rule"]
    split = _schema("LineSplitRequest")["properties"]
    assert split["shares"]["minItems"] == 2 and {"requested_by", "decided_by"} <= set(split)  # WIP-02
    assert _schema("GenealogyLink")["properties"]["kind"]["enum"] == ["SPLIT", "MERGE", "RETURNED_GOODS"]
    kinds = set(_schema("ProductionLedgerKind")["enum"])  # WIP-03: a rework return is its own kind
    assert {"OUTPUT", "REWORK_RETURN", "REVERSAL"} <= kinds and "REWORK_OUTPUT" not in kinds
    event = _schema("OfflineEvent")  # WIP-04
    assert {"device_event_id", "device_seq", "device_time"} <= set(event["required"])
    assert "passed_operation_ids" in event["properties"]  # REV-0934: scrap in a section, optional as online
    assert "passed_operation_ids" not in event["required"]
    assert set(_schema("OfflineEventKind")["enum"]) == {"OUTPUT", "SCRAP", "PAUSE", "RESUME", "CLOSE"}
    assert set(_schema("OfflineResult")["enum"]) == {"APPLIED", "DUPLICATE", "CONFLICT", "REJECTED"}


def test_the_ledger_is_append_only() -> None:
    touching = {i for i, op in _by_id().items() if "ledger-entries" in str(_path_of(i)) and op}
    assert touching == {"listBatchLedgerEntries", "reverseProductionEntry"}
    assert "row_version" not in _schema("ProductionLedgerEntry")["properties"]
    assert "Append-only" in _schema("ProductionLedgerEntry")["description"]


def _path_of(op_id: str) -> str:
    return next(p for p, _m, op in _ops() if op["operationId"] == op_id)


def test_production_writes_no_quality_result_and_no_stock() -> None:
    for name, schema in _own_schemas().items():
        for prop in schema.get("properties", {}):
            assert not QUALITY_RESULT.search(prop), (name, prop)
    for path, method, op in _ops():
        if method in MUTATING:
            body = _properties(_reachable(op.get("requestBody", {})))
            assert not {"disposition_id", "outcome", "dispositions"} & body, op["operationId"]
            assert "disposition" not in path, path
    submission = _schema("QcSubmission")["properties"]
    assert {"undecided_qty", "released_qty", "rework_qty", "scrap_qty", "held_qty"} <= set(submission)
    line = _schema("QcDispositionLine")["properties"]
    assert set(line["outcome"]["enum"]) == {"RELEASED", "REWORK", "SCRAP", "HOLD"}
    assert "Never a stock posting" in _schema("ProductionMaterialReceipt")["description"]


def test_no_money_field() -> None:
    for name, schema in _own_schemas().items():
        for prop in schema.get("properties", {}):
            assert not MONEY.search(prop), (name, prop)


def test_public_board_and_terminal_show_no_personal_data() -> None:
    board = _properties(_reachable(_by_id()["getPublicLineBoard"]["responses"]["200"]))
    assert not {p for p in board if PERSONAL.search(p)}
    assert "as_of" in board  # page 48: time of the last figure is always visible
    terminal = _properties(_reachable(_by_id()["getMyTerminalWork"]["responses"]["200"]))
    assert not {p for p in terminal if re.search(r"(^|_)(member|customer|operator)(_|$)", p)}


def test_performance_never_adds_raw_counts_of_different_operations() -> None:
    row = _schema("OperatorPerformanceRow")
    assert {"member_id", "opc_operation_id", "standard_state"} <= set(row["required"])
    whole = {"shift_instance_id", "rows", "as_of", "truncated"}  # no total anywhere
    assert set(_schema("OperatorPerformance")["properties"]) == whole
    users = {i for i, op in _by_id().items() if "OperatorPerformanceRow" in _reachable(op["responses"])}
    assert users == {"getOperatorPerformance"}


def test_discovery_document_covers_every_operation_and_permission() -> None:
    text = DISCOVERY.read_text(encoding="utf-8")
    missing = {i for i in _by_id() if f"`{i}`" not in text}
    assert missing == set()
    permissions = {op["x-aleekhan-permission"] for _p, _m, op in _ops()}
    assert {p for p in permissions if f"`{p}`" not in text} == set()
