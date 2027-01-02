"""PHASE_09 / 09.3 part B (work-ahead): contract, rule names, machines and imports of the stock side and of
the delivery side, without a database."""

from __future__ import annotations

import ast
import inspect
import re
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest

from platform_core.dispatch import commands, delivery_models, guard_names, stock_models
from platform_core.dispatch import models as core_models
from platform_core.dispatch.commands import (
    ACTION,
    COUNT,
    DB_RULES,
    DELIVERY_PERMISSION,
    DISCREPANCY,
    PERMISSION,
    RETURN,
    STOCK_PERMISSION,
)
from platform_core.dispatch.partners import THEIRS
from platform_core.dispatch.refusals import R9
from platform_core.dispatch.services import receipts, stock_reads
from platform_core.production.refusals import R7
from platform_core.quality.commands import _DB_RULES as QUALITY_RULES
from platform_core.quality.refusals import R8
from platform_core.quality.services import blocked, permit_use
from platform_core.quality.services import returns as quality_returns

from . import phase09_names as names
from .phase09_delivery_world import DELIVERY_COMMANDS, DELIVERY_READS
from .phase09_stock_world import STOCK_COMMANDS
from .test_api_contract_planned_phase09 import by_id, fragment

STOCK = import_module(f"platform_core.migrations.{names.STOCK_GUARDS}")
DELIVERY = import_module(f"platform_core.migrations.{names.DELIVERY_GUARDS}")
CANCEL = import_module(f"platform_core.migrations.{names.COUNT_CANCEL}")
OF_THE_PATH = {"location_id", "receipt_id", "discrepancy_id", "count_id", "shipment_id", "return_id"}


def _named(module: Any) -> set[str]:
    texts = [v for k, v in vars(module).items() if k.endswith("SQL") and isinstance(v, str)]
    return {n for t in texts for n in re.findall(r"'((?:ck|uq)_[a-z0-9_]+)[:']", t)}


def _constraints(*modules: Any) -> set[str]:
    return {
        c.name
        for module in modules
        for m in vars(module).values()
        if isinstance(m, type) and m.__module__ == module.__name__ and hasattr(m, "_meta")
        for c in m._meta.constraints
    }


# Only a wrong statement of the engine can break these: it takes the values from the locked rows, or writes
# the rows in the order that they ask for. They stay a generic refusal, never a 500.
UNREACHABLE_STOCK = {
    "ck_fg_count_line_expected_by_submit",
    "ck_fg_count_line_serial",
    "ck_fg_count_posted",
    "ck_fg_count_step_by_actor",
    "ck_fg_receipt_booked_in_production",
    "ck_fg_receipt_discrepancy_facts",
    "ck_fg_receipt_discrepancy_needed",
    "ck_fg_receipt_discrepancy_of_receipt",
    "ck_fg_receipt_discrepancy_of_return",
    "ck_fg_receipt_discrepancy_resolver_is_actor",
    "ck_fg_receipt_discrepancy_return_closed",
    "ck_fg_receipt_discrepancy_returned",
    "ck_fg_receipt_erp_by_actor",
    "ck_fg_receipt_erp_later",
    "ck_fg_receipt_in_ledger",
    "ck_fg_receipt_of_release",
    "ck_fg_receipt_shortfall_open",
    "ck_fg_receipt_stands_in_production",
    "ck_fg_stock_balance_exact",
    "ck_fg_stock_balance_ledger_only",
    "ck_fg_stock_balance_pick_closed",
    "ck_fg_stock_balance_pick_exact",
    "ck_fg_stock_ledger_booked_again",
    "ck_fg_stock_ledger_count_fits",
    "ck_fg_stock_ledger_dispatch_fits",
    "ck_fg_stock_ledger_issue_fits",
    "ck_fg_stock_ledger_kind_closed",
    "ck_fg_stock_ledger_outcome_fits",
    "ck_fg_stock_ledger_receipt_fits",
    "ck_fg_stock_ledger_released_location",
    "ck_fg_stock_ledger_return_in_fits",
    "ck_fg_stock_ledger_return_serial",
    "ck_fg_stock_ledger_sent_back_fits",
    "ck_fg_stock_ledger_serial",
}
# The same for the delivery side: a command writes its rows in one transaction, in the order of the notes
# (s.28), with the values and the person of the locked rows.
UNREACHABLE_DELIVERY = {
    "ck_dispatch_delivery_proof_results_by_database",
    "ck_dispatch_delivery_proof_superseded_once",
    "ck_dispatch_pick_freed_by_shipment",
    "ck_dispatch_pick_with_picked",
    "ck_dispatch_return_booked_in_production",
    "ck_dispatch_return_closer_is_actor",
    "ck_dispatch_return_closes_discrepancy",
    "ck_dispatch_return_counter_is_actor",
    "ck_dispatch_return_follows_reversal",  # Production's reversal is called by returnFgReceipt alone
    "ck_dispatch_return_in_quarantine",
    "ck_dispatch_return_nothing_found",
    "ck_dispatch_return_noticed",
    "ck_dispatch_return_outcome_posted",
    "ck_dispatch_return_requested",
    "ck_dispatch_return_reversed_in_production",
    "ck_dispatch_return_serial",
    "ck_dispatch_return_shortfall_open",
    "ck_dispatch_return_taken_out",
    "ck_dispatch_return_whole_receipt",
    "ck_dispatch_serial_closeout_caused",
    "ck_dispatch_serial_closeout_facts",
    "ck_dispatch_serial_closeout_follows",
    "ck_dispatch_serial_closeout_order",
    "ck_dispatch_serial_closeout_true",
    "ck_dispatch_shipment_all_received",
    "ck_dispatch_shipment_back_by_correction",
    "ck_dispatch_shipment_departure_facts",
    "ck_dispatch_shipment_departure_kept",
    "ck_dispatch_shipment_line_only_results",
    "ck_dispatch_shipment_line_refused_returned",
    "ck_dispatch_shipment_line_results_after_departure",
    "ck_dispatch_shipment_posted",
    "ck_dispatch_shipment_proof",
    "ck_dispatch_shipment_return_exists",
    "ck_dispatch_shipment_state_follows",
}


def test_operations_permissions_and_inputs_are_those_of_the_contract() -> None:
    api, schemas = by_id(), fragment()["components"]["schemas"]
    parts = [set(PERMISSION), set(STOCK_PERMISSION), set(DELIVERY_PERMISSION)]
    assert sum(map(len, parts)) == len(ACTION) and set(ACTION) == set(api)
    for operation, permission in {**STOCK_PERMISSION, **DELIVERY_PERMISSION}.items():
        assert api[operation]["x-aleekhan-permission"] == permission, operation
    assert set(STOCK_COMMANDS) == {o for o in STOCK_PERMISSION if not o.startswith(("list", "get"))}
    assert {*DELIVERY_COMMANDS, *DELIVERY_READS} == set(DELIVERY_PERMISSION)
    for operation, fn in {**STOCK_COMMANDS, **DELIVERY_COMMANDS}.items():
        op, given = api[operation], inspect.signature(fn).parameters
        used = set(given) - {"caller", "idempotency_key", "request_id", "expected_version"}
        body: dict[str, Any] = {"properties": {}, "required": []}
        if "requestBody" in op:
            ref = op["requestBody"]["content"]["application/json"]["schema"]["$ref"]
            body = schemas[ref.rsplit("/", 1)[-1]]
        assert used - set(body["properties"]) <= OF_THE_PATH, operation
        assert set(body["properties"]) <= used, operation
        needed = {n for n in body["properties"] if given[n].default is inspect.Parameter.empty}
        assert needed == set(body["required"]), operation
        if_match = any(p.get("$ref", "").endswith("/IfMatch") for p in op["parameters"])
        assert ("expected_version" in given) == if_match, operation


def test_every_rule_of_the_stock_side_is_mapped_or_known_as_unreachable() -> None:
    """A new guard without a decision here fails, so none reaches the user as a bare rule name by accident."""
    guards = _named(STOCK) | _named(DELIVERY) | _named(CANCEL)
    named = guards | _constraints(stock_models, delivery_models, core_models)
    mapped = set(guard_names.STOCK) | set(guard_names.DELIVERY)
    assert mapped <= named, mapped - named
    assert not set(guard_names.STOCK) & set(guard_names.DELIVERY)
    assert not mapped & set(DB_RULES)
    left = guards - mapped - set(DB_RULES)
    known = UNREACHABLE_STOCK | UNREACHABLE_DELIVERY
    assert left == known, left ^ known


def test_machines_are_the_life_cycles_of_the_database() -> None:
    for machine, key in ((COUNT, ("fg_count", "state")), (DISCREPANCY, ("fg_receipt_discrepancy", "state"))):
        edges = {f"{a}>{b}" for a, to in machine.transitions.items() for b in to}
        of_database = {*STOCK.LIFECYCLES[key], *([CANCEL.EDGE] if machine is COUNT else [])}
        assert edges == {e for e in of_database if not e.startswith(">")}, key
    edges = {f"{a}>{b}" for a, to in RETURN.transitions.items() for b in to}
    of_returns = DELIVERY.LIFECYCLES[("dispatch_return", "state")]
    assert edges == {e for e in of_returns if not e.startswith(">")}


def test_the_answers_of_a_person_are_those_of_the_contract() -> None:
    assert fragment()["components"]["schemas"]["DiscrepancyResolution"]["enum"] == receipts.RESOLUTIONS
    assert fragment()["components"]["schemas"]["FgReceiptState"]["enum"] == stock_reads.RECEIPT_STATES


def test_reasons_of_the_partners_exist() -> None:
    theirs = {r.value for r in R7} | {r.value for r in R8}
    assert set(THEIRS) <= theirs
    assert set(THEIRS.values()) <= set(R9)


def test_every_reason_of_quality_inside_our_commands_is_one_of_ours() -> None:
    """Read from the source of the functions that we call, and from the names of the database rules behind
    them: a new reason there fails here until :data:`THEIRS` says what the user is told."""
    called = (
        quality_returns.announce,
        quality_returns.request_reinspection,
        quality_returns._notice,
        quality_returns._within_line,
        quality_returns._shipped,
        quality_returns.counted_zero,
        blocked.goods_issued,
        permit_use.book_use,
    )
    found = {name for fn in called for name in re.findall(r"\bR8\.([A-Z_]+)", inspect.getsource(fn))}
    behind = ("_quality_return_reinspection", "_quality_return_notice", "_quality_deviation_permit_use")
    found |= {r.value for rule, r in QUALITY_RULES if rule[2:].startswith(behind)}
    assert {"RETURN_QUANTITY_EXCEEDED", "RETURN_REQUEST_CONTENT_DIFFERS"} <= found  # the search is not blind
    assert found - set(THEIRS) <= {r.value for r in R9}
    # refusals of Quality's own commands that ask the store; a command of ours never meets them
    assert not found & {"BLOCKED_GOODS_STILL_IN_STORE", "GRADED_RETURN_STILL_OPEN"}


@pytest.mark.parametrize("package", ["production", "quality"])
def test_no_partner_table_is_written_here(package: str) -> None:
    """Their models are read; ``cmd.create`` / ``cmd.update`` / ``cmd.step`` never get one of their
    classes."""
    folder = Path(commands.__file__).parent
    for path in [*folder.glob("*.py"), *(folder / "services").glob("*.py")]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        theirs = {
            a.asname or a.name
            for n in ast.walk(tree)
            if isinstance(n, ast.ImportFrom) and (n.module or "").startswith(f"platform_core.{package}")
            for a in n.names
        }
        for call in (n for n in ast.walk(tree) if isinstance(n, ast.Call)):
            if isinstance(call.func, ast.Attribute) and call.func.attr in {
                "create",
                "update",
                "step",
                "delete",
            }:
                names = {n.id for a in call.args[:2] for n in ast.walk(a) if isinstance(n, ast.Name)}
                names |= {n.id for n in ast.walk(call.func) if isinstance(n, ast.Name)}
                assert not names & theirs, (path.name, ast.unparse(call))
