"""PHASE_09 / 09.3 part A (work-ahead): the engine against the contract fragment, the 09.2 guards and its own
input rules. No database."""

from __future__ import annotations

import ast
import datetime as dt
import inspect
import re
import uuid
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest

from platform_core.dispatch import commands, inputs
from platform_core.dispatch import models as dispatch_models
from platform_core.dispatch.commands import (
    ACTION,
    DB_RULES,
    LOCATION,
    LOCK_RANK,
    PERMISSION,
    SALES_DOCUMENT,
    edge,
)
from platform_core.dispatch.models import SalesDocumentState
from platform_core.dispatch.refusals import R9, REASON_CODE
from platform_core.dispatch.rules import SHIPMENT_MACHINE, ShipmentState
from platform_core.engine.errors import AleekhanError, EngineContractError, NotFound
from platform_core.engine.events import CATALOGUE

from .phase09_names import GUARDS
from .phase09_world import COMMANDS
from .test_api_contract_planned_phase09 import by_id, fragment

guards = import_module(f"platform_core.migrations.{GUARDS}")


def _code(fn: Any, *args: Any, **kw: Any) -> list[str]:
    with pytest.raises(AleekhanError) as exc:
        fn(*args, **kw)
    return [e.code for e in exc.value.errors]


def test_operations_and_permissions_are_those_of_the_contract() -> None:
    api = by_id()
    assert set(PERMISSION) <= set(api)
    for operation, permission in PERMISSION.items():
        assert api[operation]["x-aleekhan-permission"] == permission, operation
    assert set(COMMANDS) == {o for o in PERMISSION if not o.startswith(("list", "get", "check"))}
    assert set(ACTION) == set(api)  # every operation of the contract has its function


def test_commands_take_exactly_the_contract_input() -> None:
    schemas = fragment()["components"]["schemas"]
    for operation, fn in COMMANDS.items():
        op = by_id()[operation]
        ref = op["requestBody"]["content"]["application/json"]["schema"]["$ref"]
        body = schemas[ref.rsplit("/", 1)[-1]]
        given = inspect.signature(fn).parameters
        used = set(given) - {"caller", "idempotency_key", "request_id", "expected_version"}
        used -= {"location_id", "sales_document_id", "shipment_id"}
        assert used == set(body["properties"]), operation
        assert ("expected_version" in given) == any(
            p.get("$ref", "").endswith("/IfMatch") for p in op["parameters"]
        )
        required = {n for n in used if given[n].default is inspect.Parameter.empty}
        assert required == set(body["required"]), operation


def test_every_reason_has_the_code_of_the_contract() -> None:
    contract = fragment()["x-aleekhan-fragment"]["refusal_reasons"]
    for reason in R9:
        assert REASON_CODE[reason].value == contract[reason.value], reason
    assert REASON_CODE[R9.APPROVER_IS_MAKER].value == "SELF_APPROVAL_FORBIDDEN"


def test_machines_are_the_life_cycles_of_the_database() -> None:
    for machine, key in (
        (LOCATION, ("fg_location", "status")),
        (SALES_DOCUMENT, ("dispatch_sales_document", "state")),
        (SHIPMENT_MACHINE, ("dispatch_shipment", "state")),
    ):
        edges = {f"{a}>{b}" for a, to in machine.transitions.items() for b in to}
        assert edges == {str(e) for e in guards.LIFECYCLES[key] if not e.startswith(">")}, key


def test_no_step_from_or_to_a_state_of_part_b() -> None:
    open_edges = set()
    for src in ShipmentState:
        for dst in ShipmentState:
            try:
                edge(SHIPMENT_MACHINE, src, dst)
                open_edges.add((src.value, dst.value))
            except AleekhanError as exc:
                assert [e.code for e in exc.errors] == [R9.STATE_NOT_ALLOWED.value]
    assert open_edges == {
        ("DRAFT", "DOCUMENT_MATCHED"),
        ("DRAFT", "CANCELLED"),
        ("DOCUMENT_MATCHED", "DRAFT"),
        ("DOCUMENT_MATCHED", "CANCELLED"),
        ("DOCUMENT_MATCHED", "PICKED"),
        ("PICKED", "DRAFT"),
        ("PICKED", "CANCELLED"),
        ("PICKED", "DISPATCHED"),
        ("DISPATCHED", "CUSTOMER_RECEIVED"),
        ("DISPATCHED", "RETURN_PENDING"),
        ("CUSTOMER_RECEIVED", "RETURN_PENDING"),
        ("CUSTOMER_RECEIVED", "RECONCILED"),
        ("RETURN_PENDING", "RECONCILED"),
    }


def test_every_database_rule_is_mapped_or_known_as_unreachable() -> None:
    """A new guard without a decision here fails, so none reaches the user as a bare rule name by accident."""
    named = set(re.findall(r"'((?:ck|uq)_[a-z0-9_]+)[:']", guards.FUNCTIONS_SQL))
    constraints = {
        c.name
        for m in vars(dispatch_models).values()
        if isinstance(m, type) and m.__module__ == dispatch_models.__name__ and hasattr(m, "_meta")
        for c in m._meta.constraints
    }
    named |= constraints
    assert set(DB_RULES) <= named, set(DB_RULES) - named
    # the engine cannot cause these: it checks the shape first, or it never writes such a statement
    unreachable = named - set(DB_RULES)
    assert {n for n in unreachable if n.startswith("uq_")} == {
        "uq_dispatch_shipment_no",
        "uq_dispatch_sales_document_line_no",
        "uq_dispatch_shipment_line_no",
    }
    guards_only = unreachable - constraints
    assert guards_only == {
        "ck_dispatch_shipment_pick_not_provable",  # 0907 replaces the function that raised it
        "ck_phase09_read_committed",
        "ck_dispatch_sales_document_author_only",
        "ck_dispatch_sales_document_matched_by_shipment",
        "ck_dispatch_sales_document_line_drawn_exact",
        "ck_dispatch_sales_document_line_frozen",
        "ck_dispatch_sales_document_line_author_only",
        "ck_dispatch_shipment_line_results_after_departure",
        "ck_dispatch_shipment_line_document_only_matched",
        "ck_dispatch_shipment_reopen_needs_reason",
        "ck_dispatch_shipment_matcher_is_actor",
    }


def test_lock_order() -> None:
    names = [m.__name__ for m, _r in sorted(LOCK_RANK.items(), key=lambda x: x[1])]
    assert names == [
        "FgCount",
        "DispatchShipment",
        "DispatchReturn",
        "CustomerOrderLine",
        "DispatchSalesDocument",
        "DispatchSalesDocumentLine",
        "WorkOrder",
        "WorkBatch",
        "QualityReturnNotice",
        "QualityReleaseRecord",
        "QualityDeviationPermit",
        "FgReceipt",
        "FgReceiptDiscrepancy",
        "FgLocation",
    ]
    assert len(set(LOCK_RANK.values())) == len(LOCK_RANK)
    cmd = commands.Command.__new__(commands.Command)
    cmd.operation, cmd._rank = "syn", 40
    with pytest.raises(EngineContractError, match="lock order"):
        cmd.lock_all(dispatch_models.DispatchShipment, [uuid.uuid4()])


def test_only_the_command_writes_rows() -> None:
    """One place for INSERT and one for UPDATE, so ``updated_by`` cannot be forgotten in a service."""
    folder = Path(commands.__file__).parent
    found = set()
    for path in (folder / "services").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                name = node.func.attr
                on = ast.unparse(node.func.value)
                if name in {"save", "bulk_create", "bulk_update", "get_or_create", "update_or_create"}:
                    found.add((path.name, on, name))
                if name == "delete":
                    found.add((path.name, on, name))
                if name in {"update", "create"} and on != "cmd":
                    found.add((path.name, on, name))
    assert found == {("shipments.py", "old", "delete")}


def test_events_say_nothing_but_ids_and_states() -> None:
    ours = {t for t in CATALOGUE.event_types if t.startswith(("fg.", "dispatch."))}
    assert ours == {
        "fg.location.created",
        "fg.location.updated",
        "fg.location.retired",
        "dispatch.sales_document.entered",
        "dispatch.sales_document.matched",
        "dispatch.sales_document.conflicted",
        "dispatch.sales_document.cancelled",
        "dispatch.shipment.created",
        "dispatch.shipment.updated",
        "dispatch.shipment.document_matched",
        "dispatch.shipment.reopened",
        "dispatch.shipment.cancelled",
        "fg.receipt.confirmed",
        "fg.receipt.document_matched",
        "fg.receipt.reversed",
        "fg.discrepancy.opened",
        "fg.discrepancy.resolved",
        "fg.stock.moved",
        "fg.stock.issued_blocked",
        "fg.stock.adjusted",
        "fg.count.started",
        "fg.count.line_recorded",
        "fg.count.submitted",
        "fg.count.approved",
        "fg.count.rejected",
        "fg.count.cancelled",
        "dispatch.shipment.picked",
        "dispatch.shipment.dispatched",
        "dispatch.shipment.delivery_recorded",
        "dispatch.shipment.delivery_corrected",
        "dispatch.shipment.customer_received",
        "dispatch.shipment.return_pending",
        "dispatch.shipment.reconciled",
        "dispatch.return.authorized",
        "dispatch.return.received",
        "dispatch.return.reinspection_requested",
        "dispatch.return.closed",
        "dispatch.return.cancelled",
        "dispatch.serial.delivered",
        "dispatch.serial.closed",
        "dispatch.serial.reopened",
    }
    for t in ours:
        spec = CATALOGUE.get(t)
        assert spec is not None
        assert all(k in {"id", "state", "kind", "status"} or k.endswith("_id") for k in spec.versions[1]), t


# ------------------------------------------------------------------------------------------- input
@pytest.mark.parametrize("value", [0, -1, 1_000_001, True, 1.5, "3", [1]])
def test_a_number_is_whole_and_within_the_limits(value: Any) -> None:
    assert _code(inputs.number, value, field="qty") == ["INVALID"]


def test_numbers_at_the_limits() -> None:
    assert (inputs.number(1, field="q"), inputs.number(1_000_000, field="q")) == (1, 1_000_000)
    assert _code(inputs.number, None, field="q") == ["REQUIRED"]


@pytest.mark.parametrize(
    ("value", "code"),
    [(None, "REQUIRED"), ("  ", "REQUIRED"), ("ab ", "REQUIRED"), ("x" * 501, "INVALID"), (7, "INVALID"),
     ("abc\x00", "INVALID"), ("abc\ud800", "INVALID")],
)  # fmt: skip
def test_a_reason_is_a_real_text(value: Any, code: str) -> None:
    assert _code(inputs.reason, value) == [code]
    assert inputs.reason(" abc ") == "abc" and len(inputs.reason("x" * 500)) == 500


@pytest.mark.parametrize("value", ["\u200b\u200b\u200b", "a\u200b\u200b", "abc\x01"])
def test_a_reason_can_be_seen(value: str) -> None:
    with pytest.raises(AleekhanError) as exc:
        inputs.reason(value)
    assert [e.code for e in exc.value.errors] == ["INVALID"]


def test_persian_text_and_lines_stay_as_they_are() -> None:
    text = "نمی\u200cشود\nرد"  # half-space and a second line
    assert inputs.reason(text) == text
    with pytest.raises(AleekhanError):
        inputs.text("A\nB", field="code", max_len=32)


@pytest.mark.parametrize("value", ["2030-02-30", "20300101", "2030-1-1", 5, dt.datetime(2030, 1, 1), ""])
def test_a_date_is_a_calendar_day(value: Any) -> None:
    assert _code(inputs.date, value, field="planned_date") == ["INVALID"]
    assert (
        inputs.date("2030-01-31", field="d")
        == dt.date(2030, 1, 31)
        == inputs.date(dt.date(2030, 1, 31), field="d")
    )


def test_rows_have_exactly_their_keys() -> None:
    row = {"serial_id": "x", "qty": 1}
    keys = ("serial_id", "qty")
    assert inputs.rows([row] * 200, keys=keys) == [row] * 200
    for bad in ([row] * 201, "x", [1], [{**row, "grade": "A"}], ({**row},)):
        assert _code(inputs.rows, bad, keys=keys) == ["INVALID"], bad
    for empty in (None, [], [{"serial_id": "x"}], [{"serial_id": "x", "qty": None}]):
        assert _code(inputs.rows, empty, keys=keys) == ["REQUIRED"], empty


def test_ids_and_choices() -> None:
    u = uuid.uuid4()
    assert inputs.uid(str(u), field="x") == u
    assert _code(inputs.uid, "no", field="x") == ["INVALID"]
    assert _code(inputs.uid, None, field="x") == ["REQUIRED"]
    assert _code(inputs.choice, "B", ["A"], field="x") == ["INVALID"]
    assert _code(inputs.choice, None, ["A"], field="x") == ["REQUIRED"]


@pytest.mark.parametrize("value", [1.5, dt.datetime(2030, 1, 1), (1,), "a\x00", {"k": object()}])
def test_the_payload_hash_takes_no_ambiguous_value(value: Any) -> None:
    assert _code(commands.canonical, value) == ["INVALID"]


def test_canonical_keeps_types_apart() -> None:
    u = uuid.uuid4()
    assert commands.canonical({"a": [u, dt.date(2030, 1, 1), None, 1, True]}) == {
        "a": [str(u), "2030-01-01", None, 1, True]
    }


def test_conflict_is_left_only_by_a_cancellation() -> None:
    assert SALES_DOCUMENT.transitions[SalesDocumentState.CONFLICT] == {SalesDocumentState.CANCELLED}
    assert issubclass(NotFound, AleekhanError)
