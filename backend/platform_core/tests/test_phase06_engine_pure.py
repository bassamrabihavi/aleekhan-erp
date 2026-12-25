"""PHASE_06 / 06.3 domain engine - pure rules (no database): quantities, the stock book (no negative stock,
no double reservation, conservation of quantity - hypothesis properties), lot eligibility (DEC-096 / 097 /
099 (a) PROVISIONAL), snapshot freshness without a configured threshold (UNKNOWN, DEC-016), Rahkaran row
balance and control totals, reconciliation (differences only, DEC-102 (a)), BOM-02 separation requirements,
the DEC-106 (a) net requirement formula, the state machines (= 0052 LIFECYCLES), the refusal reasons /
error codes (golden + OpenAPI contract), the rule gates (= ``x-aleekhan-blocked-by``), the import mapping
checks and the price / tax deny-list (R-104). Every value is SYNTHETIC."""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from importlib import import_module
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from platform_core.engine import rules
from platform_core.engine.errors import AleekhanError, ErrorCode
from platform_core.engine.redaction import is_sensitive_key
from platform_core.integration import phase06_import as imp
from platform_core.tests.phase08_world import planned_block
from platform_core.warehouse import gates, machines, pure
from platform_core.warehouse.pure import (
    ZERO,
    Book,
    Entry,
    LineFacts,
    LotFacts,
    NetInput,
    SnapshotFreshness,
    SnapshotRow,
)
from platform_core.warehouse.refusals import CONTRACT_REASONS, GATE_REASON, R6, REASON_CODE

from . import openapi_contract as oc

D = Decimal
GOLDEN = Path(__file__).parent / "golden" / "phase06_refusals.golden.json"
TODAY = dt.date(2030, 4, 1)  # synthetic


def refused(fn: Any, reason: R6) -> AleekhanError:
    with pytest.raises(AleekhanError) as exc:
        fn()
    assert str(exc.value.code) == str(REASON_CODE[reason])
    assert reason.value in [e.code for e in exc.value.errors]
    return exc.value


# ------------------------------------------------------------------------------------------- quantities
@pytest.mark.parametrize("v", ["1", "0.5", "123456789012345678.123456", 7, D("2.5")])
def test_qty_accepts_decimal_text_int_and_decimal(v: Any) -> None:
    assert pure.qty(v) == D(str(v))


@pytest.mark.parametrize("v", [1.5, True, "-1", "1e3", "1.1234567", "abc", "0", "1234567890123456789"])
def test_qty_refuses_float_bool_negative_exponent_too_precise_zero_and_too_long(v: Any) -> None:
    refused(lambda: pure.qty(v), R6.QUANTITY_FORMAT)


def test_qty_missing_is_required_and_zero_allowed_when_not_positive() -> None:
    refused(lambda: pure.qty(None), R6.REQUIRED)
    assert pure.qty("0", positive=False) == 0


def test_signed_evidence_and_ceil6_and_text6() -> None:
    assert pure.signed("-1,200.5") == D("-1200.5")
    assert pure.signed(0.1) == D("0.1")  # shortest repr, never binary noise
    assert pure.signed("x") is None and pure.signed(None) is None and pure.signed(True) is None
    assert pure.signed("NaN") is None
    assert pure.ceil6(D("1.0000001")) == D("1.000001")
    assert pure.text6(D("2.500000")) == "2.5" and pure.text6(D(0)) == "0" and pure.text6(None) is None


# ------------------------------------------------------------------------------------------- the book
def test_book_refuses_negative_stock_and_taking_reserved_stock() -> None:
    b = Book()
    b.post(Entry("L", D(5), to="A"))
    assert b.check(Entry("L", D(6), frm="A", to="B")) == R6.NEGATIVE_STOCK_REFUSED
    b.reserve("L", "A", D(3))
    assert b.check(Entry("L", D(3), frm="A", to="B")) == R6.RESERVED_STOCK_NOT_FREE
    assert b.check(Entry("L", D(2), frm="A", to="B")) is None
    refused(lambda: b.reserve("L", "A", D(3)), R6.INSUFFICIENT_AVAILABLE_STOCK)  # no double reservation
    refused(lambda: b.post(Entry("L", D(9), frm="A")), R6.NEGATIVE_STOCK_REFUSED)
    assert b.check(Entry("L", D(1), frm="A", to="A")) == R6.INVALID
    assert b.check(Entry("L", D(0), to="A")) == R6.INVALID


def test_book_issue_lowers_on_hand_and_reserved_together() -> None:
    b = Book()
    b.post(Entry("L", D(5), to="A"))
    b.reserve("L", "A", D(4))
    b.issue("L", "A", D(3))
    assert b.get("L", "A") == pure.Balance(D(2), D(1))
    refused(lambda: b.issue("L", "A", D(2)), R6.ISSUE_EXCEEDS_RESERVATION)


_OPS = st.lists(
    st.tuples(
        st.sampled_from(["in", "move", "out", "reserve", "unreserve", "issue"]),
        st.sampled_from(["L1", "L2"]),
        st.sampled_from(["A", "B", "C"]),
        st.sampled_from(["A", "B", "C"]),
        st.integers(min_value=1, max_value=20).map(lambda n: D(n) / 2),
    ),
    max_size=60,
)


@settings(max_examples=300, deadline=None)
@given(_OPS)
def test_property_no_negative_no_double_reservation_and_conservation(ops: list[Any]) -> None:
    """Whatever sequence arrives, a refused operation changes nothing; balances never go negative, reserved
    never exceeds on hand, and every lot's total = received - shipped out (moves conserve quantity)."""
    b = Book()
    net: dict[str, Decimal] = {"L1": ZERO, "L2": ZERO}
    for op, lot, a, c, q in ops:
        before = dict(b.balances)
        try:
            if op == "in":
                b.post(Entry(lot, q, to=a))
                net[lot] += q
            elif op == "move":
                b.post(Entry(lot, q, frm=a, to=c))
            elif op == "out":
                b.post(Entry(lot, q, frm=a))
                net[lot] -= q
            elif op == "reserve":
                b.reserve(lot, a, q)
            elif op == "unreserve":
                b.unreserve(lot, a, q)
            else:
                b.issue(lot, a, q)
                net[lot] -= q
        except AleekhanError:
            assert b.balances == before  # a refusal never half-applies
        assert b.invariant_violations() == []
        for lt, total in net.items():
            assert b.lot_total(lt) == total


@settings(max_examples=200, deadline=None)
@given(
    st.integers(min_value=0, max_value=40).map(lambda n: D(n) / 4),
    st.lists(st.integers(min_value=0, max_value=10).map(D), max_size=6),
)
def test_property_plan_reservation_never_over_reserves(need: Decimal, frees: list[Decimal]) -> None:
    cands = [(f"L{i}", "A", f) for i, f in enumerate(frees)]
    picks, short = pure.plan_reservation(need, cands)
    taken = sum((p.qty for p in picks), ZERO)
    assert taken + short == need and short >= 0
    assert taken <= need
    free: dict[Any, Decimal] = {c[0]: c[2] for c in cands}
    for p in picks:
        assert 0 < p.qty <= free[p.lot]
    assert len({p.lot for p in picks}) == len(picks)  # each candidate at most once


# ------------------------------------------------------------------------------------------- eligibility
def _lot(**over: Any) -> LotFacts:
    data: dict[str, Any] = {
        "id": "L",
        "material_id": "M",
        "quality_status": "RELEASED",
        "grade_text": None,
        "expiry_date": None,
        "owner_kind": "COMPANY",
        "owner_customer_id": None,
    }
    data.update(over)
    return LotFacts(**data)


@pytest.mark.parametrize(
    ("over", "line", "reason"),
    [
        ({"material_id": "X"}, LineFacts("M", None, None), R6.LOT_MATERIAL_MISMATCH),
        ({"quality_status": "QUARANTINE"}, LineFacts("M", None, None), R6.LOT_IN_QUARANTINE),
        ({"quality_status": "ON_HOLD"}, LineFacts("M", None, None), R6.LOT_ON_QUALITY_HOLD),
        ({"quality_status": "REJECTED"}, LineFacts("M", None, None), R6.LOT_REJECTED),
        ({"expiry_date": TODAY - dt.timedelta(days=1)}, LineFacts("M", None, None), R6.LOT_EXPIRED),
        (
            {"owner_kind": "CUSTOMER_SUPPLIED", "owner_customer_id": "C1"},
            LineFacts("M", None, "C2"),
            R6.LOT_OWNER_INELIGIBLE,
        ),
        ({}, LineFacts("M", "SYN-G1", None), R6.LOT_GRADE_INELIGIBLE),  # ungraded never serves graded
        ({"grade_text": "SYN-G2"}, LineFacts("M", "SYN-G1", None), R6.LOT_GRADE_INELIGIBLE),
    ],
)
def test_lot_refusal(over: dict[str, Any], line: LineFacts, reason: R6) -> None:
    assert pure.lot_refusal(_lot(**over), line, TODAY) == reason


def test_lot_eligible_cases() -> None:
    assert pure.lot_refusal(_lot(grade_text="SYN-G1"), LineFacts("M", " SYN-G1 ", None), TODAY) is None
    assert pure.lot_refusal(_lot(expiry_date=TODAY), LineFacts("M", None, None), TODAY) is None
    own = _lot(owner_kind="CUSTOMER_SUPPLIED", owner_customer_id="C1")
    assert pure.lot_refusal(own, LineFacts("M", None, "C1"), TODAY) is None


def test_suggestion_order_nearest_expiry_then_oldest() -> None:
    t = dt.datetime(2030, 1, 1, tzinfo=dt.UTC)
    a = _lot(id="a", expiry_date=None, created_at=t)
    b = _lot(id="b", expiry_date=TODAY + dt.timedelta(days=9), created_at=t)
    c = _lot(id="c", expiry_date=TODAY + dt.timedelta(days=2), created_at=t + dt.timedelta(days=1))
    d = _lot(id="d", expiry_date=None, created_at=t - dt.timedelta(days=1))
    assert [x.id for x in pure.suggest_order([a, b, c, d])] == ["c", "b", "d", "a"]


# ------------------------------------------------------------------------------------------- snapshot
def test_freshness_is_unknown_without_a_threshold_or_as_of() -> None:
    now = dt.datetime(2030, 4, 2, tzinfo=dt.UTC)
    as_of = dt.datetime(2030, 4, 1, tzinfo=dt.UTC)
    assert pure.freshness(as_of, None, now) == SnapshotFreshness.UNKNOWN  # DEC-016: no default number
    assert pure.freshness(None, dt.timedelta(hours=1), now) == SnapshotFreshness.UNKNOWN
    assert pure.freshness(as_of, dt.timedelta(hours=1), now) == SnapshotFreshness.STALE
    assert pure.freshness(as_of, dt.timedelta(days=2), now) == SnapshotFreshness.FRESH
    with pytest.raises(ValueError):
        pure.freshness(as_of, dt.timedelta(0), now)


def test_balance_check_and_control_totals_per_unit_label() -> None:
    assert pure.balance_check(D(1), D(2), D(1), D(2)) == "OK"
    assert pure.balance_check(D(1), D(2), D(1), D(3)) == "MISMATCH"
    assert pure.balance_check(None, D(2), D(1), D(3)) == "INCOMPLETE"
    rows = [
        SnapshotRow("u1", "SYN_U1", D(1), D(2), D(1), D(2)),
        SnapshotRow("u1", "SYN_U1", D(3), D(0), D(1), D(2)),
        SnapshotRow("u2", None, None, D(1), D(0), D(1)),
    ]
    totals = pure.control_totals(rows)
    assert [t["uom_label"] for t in totals] == ["u1", "u2"]  # never summed across units
    assert totals[0]["closing_total"] == "4" and totals[1]["opening_total"] is None
    assert pure.totals_consistent(totals)
    assert not pure.totals_consistent([{**totals[0], "closing_total": "5"}])


@settings(max_examples=200, deadline=None)
@given(
    st.dictionaries(st.sampled_from("abcde"), st.integers(-5, 5).map(D), max_size=5),
    st.dictionaries(st.sampled_from("abcde"), st.integers(0, 5).map(D), max_size=5),
)
def test_property_reconcile_lists_differences_only(erp: dict[str, Decimal], op: dict[str, Decimal]) -> None:
    e: dict[tuple[Any, str], Decimal | None] = {(k, "U"): v for k, v in erp.items()}
    o: dict[tuple[Any, str], Decimal] = {(k, "U"): v for k, v in op.items()}
    diffs = pure.reconcile(e, o)
    keys = {(d.material_id, d.uom) for d in diffs}
    for k in set(e) | set(o):
        equal = e.get(k, ZERO) == o.get(k, ZERO)
        assert (k in keys) == (not equal)
    for d in diffs:
        assert d.difference == (d.erp_value or ZERO) - (d.operational_value or ZERO)


def test_reconcile_incomplete_erp_figure_is_a_finding_without_difference() -> None:
    (d,) = pure.reconcile({("m", "U"): None}, {("m", "U"): D(1)})
    assert d.erp_value is None and d.difference is None


# ------------------------------------------------------------------------------------------- separation
def test_separation_requirements_count_each_line_once_and_refuse_unknown_quantities() -> None:
    paths: dict[Any, Decimal] = {"n1": D(2), "n2": D(1)}
    lines = [
        pure.BomLineIn("l1", "n1", "M", "R", None, None, "U", D("1.5"), D("0.1")),
        pure.BomLineIn("l2", "n2", "M", "R", None, None, "U", D(1), D(0)),
        pure.BomLineIn("l3", "n2", "M", "R2", None, None, "U", D(1), D(0)),
    ]
    out = pure.separation_requirements(paths, lines, D(3))
    assert out[pure.RequirementKey("M", "R", None, None, "U")] == (D(2) * D("1.5") * D("1.1") + 1) * 3
    assert out[pure.RequirementKey("M", "R2", None, None, "U")] == D(3)
    bad = pure.BomLineIn("l4", "n1", "M", "R", None, None, "U", D(1), None)  # unknown waste
    refused(lambda: pure.separation_requirements(paths, [bad], D(1)), R6.BOM_INCOMPLETE)
    orphan = pure.BomLineIn("l5", "nX", "M", "R", None, None, "U", D(1), D(0))
    refused(lambda: pure.separation_requirements(paths, [orphan], D(1)), R6.BOM_INCOMPLETE)


@settings(max_examples=200, deadline=None)
@given(*(st.integers(0, 50).map(D) for _ in range(4)))
def test_property_net_requirement_formula(
    gross: Decimal, free: Decimal, supply: Decimal, used: Decimal
) -> None:
    (row,) = pure.net_requirement([NetInput("M", "U", None, gross, used, free, ZERO, supply)])
    assert row["net_qty"] == max(ZERO, gross - free - supply) >= 0
    assert row["forecast_consumed_qty"] == used  # shown, never subtracted or added again


# ------------------------------------------------------------------------------------------- machines
def test_state_machines_equal_the_0052_lifecycles() -> None:
    g = import_module("platform_core.migrations.0052_phase06_db_guards")
    db = {t: tuple(v) for (t, _col), v in g.LIFECYCLES.items()}
    assert {k: tuple(v) for k, v in machines.EDGES.items()} == {t: db[t] for t in machines.EDGES}
    # supplier / requisition / supply order use cases are not part of the 06.3 engine (proposed for later)
    assert {t for t in db if t not in machines.EDGES} <= {
        "supply_supplier",
        "supply_purchase_requisition",
        "supply_order",
    }
    assert machines.SNAPSHOT.can("STAGED", "ACCOUNTED") and not machines.SNAPSHOT.can("ACCOUNTED", "STAGED")
    assert not machines.GAP.can("CLOSED", "OPEN")  # DEC-098: never re-opened


# ------------------------------------------------------------------------------------------- error codes
def test_every_reason_has_one_top_level_code_and_the_golden_pins_it() -> None:
    assert set(REASON_CODE) == set(R6)
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert golden["reasons"] == {r.value: str(REASON_CODE[r]) for r in sorted(R6, key=lambda x: x.value)}
    assert golden["gates"] == {d: r.value for d, r in sorted(GATE_REASON.items())}


def added_by_phase08() -> dict[str, str]:
    added: dict[str, str] = planned_block()["refusal_reasons_added_to_phase06"]
    return added


def test_contract_refusal_reasons_are_implemented_with_the_contract_codes() -> None:
    reasons = oc.spec()["x-aleekhan-conventions"]["phase06_refusal_reasons"]
    # 06.4: the contract lists the whole engine catalogue (the 06.1 contract reasons included)
    # 08.3c (DEC-151): this one waits in the planned contract of PHASE_08 until the integration
    reasons = {**reasons, **added_by_phase08()}
    assert set(CONTRACT_REASONS) <= set(reasons) == {r.value for r in REASON_CODE}
    for name, code in reasons.items():
        assert str(REASON_CODE[R6(name)]) == code, name


def test_gate_reasons_are_rule_not_approved_and_name_their_decision(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rules, "APPROVED_RULE_DECISIONS", MappingProxyType({}))  # 06.4: DEC-015 open
    for decision, reason in GATE_REASON.items():
        assert REASON_CODE[reason] == ErrorCode.RULE_NOT_APPROVED
        exc = refused(lambda d=decision: gates.require((d,)), reason)
        assert exc.decision_id == decision


def test_operation_gates_cover_the_contract_blocked_by_decisions() -> None:
    impl = oc.spec()["x-aleekhan-conventions"]["implemented_phase06"]
    for key in ("blocked_by_decisions", "provisional_operations"):
        for op, decisions in impl[key].items():
            assert set(decisions) <= set(gates.OPERATION_GATES[op]), op
    for op, decisions in impl["blocked_by_decisions"].items():
        assert set(decisions) == set(gates.closed_decisions(op)), op
    assert set(gates.OPERATION_GATES["startRequirementRun"]) == {"DEC-015", "DEC-017", "DEC-106"}


OPENED_06_8 = {
    "DEC-015": "(a)",
    "DEC-016": "(c)",
    "DEC-095": "(c)",
    "DEC-097": "(a)",
    "DEC-096": "(a)",
    "DEC-098": "(a)",
    "DEC-017": "(b)",
    "DEC-101": "(a)",
    "DEC-106": "(a)",
}


def test_every_gate_is_closed_in_the_registry_and_opens_by_the_registry_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 06.4: the production registry opened DEC-015 (PROVISIONAL, DEC-068 default) and DEC-095 (APPROVED (c));
    # 06.8: DEC-015 APPROVED (a), DEC-016 APPROVED (c) and DEC-097 APPROVED (a) by the employer; 06.8 final
    # wiring: DEC-096 (a), DEC-098 (a), DEC-017 (b), DEC-101 (a), DEC-106 (a) - every gate is open
    opened = set(OPENED_06_8)
    assert {d for d in gates.DECISION_STATE if gates.is_open(d)} == opened
    assert all(set(decisions) <= opened for decisions in gates.OPERATION_GATES.values())
    for condition in gates.CONDITIONAL_GATES:
        gates.require_condition(condition)  # unit_conversion_used (DEC-017), grade_not_exact (DEC-096), ...
    for op, decisions in gates.OPERATION_GATES.items():
        if set(decisions) <= opened:
            gates.require_operation(op)  # gated by open decisions only: usable
            continue
        with pytest.raises(AleekhanError) as exc:
            gates.require_operation(op)
        assert str(exc.value.code) == "RULE_NOT_APPROVED"
        assert exc.value.decision_id not in opened, op
    gates.require_condition("opening_snapshot_unlotted")  # DEC-095 (c): SNAPSHOT_UNLOTTED is built
    monkeypatch.setattr(rules, "APPROVED_RULE_DECISIONS", MappingProxyType({}))
    for op in gates.OPERATION_GATES:
        with pytest.raises(AleekhanError) as exc:
            gates.require_operation(op)
        assert str(exc.value.code) == "RULE_NOT_APPROVED"
    approved = MappingProxyType({"DEC-015": "test", "DEC-016": "test"})
    monkeypatch.setattr(rules, "APPROVED_RULE_DECISIONS", approved)
    gates.require_operation("createReconciliation")
    refused(lambda: gates.require_operation("postMaterialReceipt"), R6.UOM_RULE_NOT_APPROVED)
    refused(lambda: gates.require_condition("opening_snapshot_unlotted"), R6.OPENING_RULE_NOT_APPROVED)


def test_provisional_choices_name_only_open_decisions_of_phase06() -> None:
    assert set(gates.PROVISIONAL) <= {f"DEC-{n:03d}" for n in (15, 16, 17, *range(95, 107))}
    assert "DEC-094" not in gates.PROVISIONAL
    # REV-0633: an implemented recommendation is neither an approval nor a DEC-068 default
    assert set(gates.PROVISIONAL) <= set(gates.DECISION_STATE)
    # REV-0636 (06.4): DEC-015 was PROVISIONAL (DEC-068 default) with its registry line open; 06.8: the
    # employer APPROVED DEC-015 (a) (2026-12-23 10:32 UTC) and DEC-016 (c) (11:30 UTC); DEC-095 is APPROVED
    # option (c) (2026-12-22 13:33 UTC); DEC-097 (a) is APPROVED (2026-12-23 11:46 UTC); 06.8 final wiring:
    # DEC-096 (a), DEC-098 (a), DEC-017 (b), DEC-101 (a), DEC-106 (a) APPROVED (2026-12-24); DEC-099 ..
    # DEC-105 are not yet asked and gate no operation
    opened = set(OPENED_06_8)
    assert {d: gates.DECISION_STATE[d] for d in opened} == dict.fromkeys(opened, "APPROVED")
    assert "PROVISIONAL" not in gates.DECISION_STATE.values()
    assert {gates.DECISION_STATE[d] for d in gates.PROVISIONAL if d not in opened} == {"NOT_YET_ASKED"}
    assert "approved" not in gates.PROVISIONAL_LABEL.lower()
    assert not any(rules.is_rule_approved(d) for d in gates.PROVISIONAL if d not in opened)
    assert all(rules.is_rule_approved(d) for d in opened)
    assert {d for d in gates.PROVISIONAL if d not in opened} == {
        "DEC-099",
        "DEC-100",
        "DEC-102",
        "DEC-103",
        "DEC-105",
    }
    for decision, option in OPENED_06_8.items():
        assert rules.APPROVED_RULE_DECISIONS[decision].startswith(f"APPROVED option {option}"), decision
        assert gates.PROVISIONAL[decision].startswith(f"APPROVED option {option}"), decision


# ------------------------------------------------------------------------------------------- import mapping
def _maps(*pairs: tuple[str, str]) -> list[dict[str, str]]:
    return [{"source_header": h, "target_field": t} for h, t in pairs]


REQ = (("کد ساختگی", "item_code"), ("واحد ساختگی", "uom_label"), ("مانده ساختگی", "closing_qty"))


def test_mapping_check_refuses_sensitive_column_not_ignored_and_duplicates() -> None:
    imp.check_mapping(_maps(*REQ, ("قیمت ساختگی", "IGNORED_SENSITIVE")), [{"source_label": "x", "uom": "U"}])
    refused(lambda: imp.check_mapping(_maps(*REQ, ("قیمت واحد", "IGNORED")), []), R6.MAPPING_INVALID)
    refused(lambda: imp.check_mapping(_maps(*REQ, ("مبلغ کل", "inbound_qty")), []), R6.MAPPING_INVALID)
    refused(lambda: imp.check_mapping(_maps(*REQ, ("کد ساختگی", "IGNORED")), []), R6.MAPPING_INVALID)
    refused(lambda: imp.check_mapping(_maps(*REQ, ("دیگر", "item_code")), []), R6.MAPPING_INVALID)
    refused(lambda: imp.check_mapping(_maps(*REQ[:2]), []), R6.MAPPING_INVALID)
    refused(lambda: imp.check_mapping(_maps(*REQ, ("x", "price")), []), R6.MAPPING_INVALID)
    dup = [{"source_label": "x", "uom": "U"}, {"source_label": " x", "uom": "U"}]
    refused(lambda: imp.check_mapping(_maps(*REQ), dup), R6.MAPPING_INVALID)


def test_row_validator_codes() -> None:
    ok = {"item_code": {"v": "0012", "t": "STRING"}, "uom_code": "U", "closing_qty": {"v": "1"}}
    assert imp.row_validator(ok) == []
    assert imp.row_validator({**ok, "item_code": {"v": " "}}) == ["ITEM_CODE_MISSING"]
    assert imp.row_validator({**ok, "item_code": {"v": "12", "t": "NUMBER"}}) == ["ITEM_CODE_NUMERIC"]
    assert imp.row_validator({**ok, "uom_code": None}) == ["UOM_LABEL_UNDECLARED"]
    assert imp.row_validator({**ok, "closing_qty": {"v": "abc"}}) == ["QUANTITY_NOT_NUMBER"]


# ------------------------------------------------------------------------------------------- deny-list
@pytest.mark.parametrize(
    "key",
    ["price", "unit_price", "Amount", "tax", "VAT", "tax_rate", "قیمت", "قیمت واحد", "مبلغ کل", "ریال",
     "مالیات", "ارزش افزوده", "ارزش", "فی", "بها", "تخفیف", "cost", "unit_cost"],
)  # fmt: skip
def test_price_value_and_tax_words_are_sensitive(key: str) -> None:
    assert is_sensitive_key(key)


@pytest.mark.parametrize(
    "key",
    ["reservation", "reservation_id", "syntax", "raw_value", "normalized_value", "cached_value", "value",
     "erp_value", "operational_value", "quantity", "closing_qty", "item_code", "فیلد", "cost_center_free",
     "مقدار", "واحد", "کد کالا", "مانده"],
)  # fmt: skip
def test_innocent_keys_stay_allowed(key: str) -> None:
    assert not is_sensitive_key(key)  # "cost" / "vat" / "فی" / "ارزش" only as the whole key


def test_error_codes_doc_lists_every_phase06_reason() -> None:
    doc = (Path(__file__).resolve().parents[3] / "docs" / "engine" / "ERROR_CODES.md").read_text(
        encoding="utf-8"
    )
    section = doc.split("## PHASE_06 refusal reasons", 1)[1]
    missing = [r.value for r in R6 if f"`{r.value}`" not in section]
    # its row for that document stands in PHASE_08_INTEGRATION_NOTES.md
    assert missing == list(added_by_phase08()) == ["LOT_INSPECTION_REQUIRED"]


# ------------------------------------------------------------------------------------------- DEC-095 (c)
def _snap_line(
    m: Any, closing: str | None, *, uom: str | None = "U", match: str = "MATCHED", check: str = "OK"
):
    return pure.SnapshotTotalLine(m, match, check, uom, None if closing is None else Decimal(closing))


def test_unlotted_totals_sum_every_store_line_or_exclude_the_material_as_a_whole() -> None:
    lines = [
        _snap_line("m1", "4"),
        _snap_line("m1", "6.5"),
        _snap_line("m2", "3"),
        _snap_line("m2", "1", check="MISMATCH"),
        _snap_line("m3", "2", uom="OTHER"),
        _snap_line("m4", "-1"),
        _snap_line("m5", "0"),
        _snap_line("m6", "5", match="DISPUTED"),
        _snap_line("m7", None, check="INCOMPLETE"),
        _snap_line("m8", "2"),  # not usable (e.g. RETIRED)
        _snap_line(None, "9", match="UNMATCHED", uom=None),  # never creates a material
    ]
    base = {f"m{i}": "U" for i in range(1, 9)}
    totals, excluded = pure.unlotted_totals(lines, base, usable=[f"m{i}" for i in range(1, 8)])
    E = pure.UnlottedExclusion
    assert totals == {"m1": Decimal("10.5")}
    assert excluded == {
        "m2": E.BALANCE_NOT_OK, "m3": E.UNIT_DIFFERS, "m4": E.NEGATIVE_TOTAL, "m5": E.ZERO_TOTAL,
        "m6": E.MATERIAL_DISPUTED, "m7": E.BALANCE_NOT_OK, "m8": E.MATERIAL_DISPUTED,
    }  # fmt: skip


def test_an_unlotted_lot_serves_only_lines_without_a_grade_requirement() -> None:
    day = dt.date(2030, 1, 1)
    unl = pure.LotFacts("u", "m", "RELEASED", None, None, "COMPANY", None, lot_kind=pure.UNLOTTED)
    assert pure.lot_refusal(unl, pure.LineFacts("m", None, "c"), day) is None
    assert pure.lot_refusal(unl, pure.LineFacts("m", "  ", "c"), day) is None
    assert pure.lot_refusal(unl, pure.LineFacts("m", "SYN-A", "c"), day) == R6.LOT_GRADE_INELIGIBLE


def test_replacement_plan_closes_the_unlotted_lot_and_opens_the_counted_rolls() -> None:
    on_hand = {("U", "root"): Decimal(10), ("R", "a"): Decimal(3), ("R", "b"): Decimal(1)}
    counted = {("N1", "a"): Decimal(6), ("R", "a"): Decimal(2), ("N2", "b"): Decimal(0)}
    plan = pure.replacement_plan(on_hand, counted, new_lots={"N1", "N2"}, unlotted_lots={"U"})
    assert [(e.kind, e.lot, e.location, e.qty) for e in plan] == [
        ("COUNT_ADJUSTMENT_OUT", "R", "a", Decimal(1)),
        ("COUNT_ADJUSTMENT_OUT", "R", "b", Decimal(1)),
        ("COUNT_ADJUSTMENT_OUT", "U", "root", Decimal(10)),
        ("OPENING", "N1", "a", Decimal(6)),
    ]
    refused(lambda: pure.replacement_plan(on_hand, {("U", "root"): Decimal(1)}, (), {"U"}), R6.INVALID)


_QTY = st.decimals(min_value=0, max_value=1000, places=6, allow_nan=False, allow_infinity=False)
_LOTS = ("U", "R1", "R2", "N1", "N2")
_LOCS = ("root", "a", "b")


@settings(max_examples=300, deadline=None)
@given(
    existing=st.dictionaries(st.tuples(st.sampled_from(("U", "R1", "R2")), st.sampled_from(_LOCS)), _QTY),
    counted=st.dictionaries(
        st.tuples(st.sampled_from(("R1", "R2", "N1", "N2")), st.sampled_from(_LOCS)), _QTY
    ),
)
def test_property_replacement_conserves_the_counted_total_never_double_counts_never_negative(
    existing: dict[tuple[str, str], Decimal], counted: dict[tuple[str, str], Decimal]
) -> None:
    """DEC-095 (c): whatever the group held (unlotted + received lots) and whatever was counted, after the
    plan the group's total = the counted total (never unlotted + counted), every pair = its counted quantity,
    the unlotted lot is 0, no balance is negative and every entry passes the book check."""
    book = pure.Book({k: pure.Balance(v, Decimal(0)) for k, v in existing.items()})
    plan = pure.replacement_plan(existing, counted, new_lots={"N1", "N2"}, unlotted_lots={"U"})
    for e in plan:
        assert e.qty > 0
        book.post(e.entry())  # refuses negative / uncovered reservations
    assert book.invariant_violations() == []
    total = sum((b.on_hand for b in book.balances.values()), Decimal(0))
    assert total == sum(counted.values(), Decimal(0))
    assert book.lot_total("U") == 0
    for k in set(existing) | set(counted):
        assert book.get(*k).on_hand == counted.get(k, Decimal(0)), k
    assert (
        pure.replacement_plan(  # applying the same count again changes nothing
            {k: b.on_hand for k, b in book.balances.items() if b.on_hand}, counted, (), {"U"}
        )
        == []
    )
