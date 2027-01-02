"""PHASE_05 / 05.3 domain engine - pure parts (no database): the state machines (= the 0047 DB lifecycle
guards), the refusal golden, calendar materialisation (Asia/Tehran wall time -> UTC windows, breaks, crew
rotation, exceptions, midnight crossing), DEC-089 (a) forecast consumption (QA 30 example), the CP-SAT solver
(hand-made SYN golden, property test: zero person / machine overlap, Gate (a)), the independent checker,
the status mapping (TC14: a limit never reports OPTIMAL), the DEC-085 (a) firm-commit blockers (Gate (e))
and the cancel seam (Gate (b)). Every value is SYNTHETIC (SYN): no shift time, duration, headcount or slot
count here is a factory value."""

from __future__ import annotations

import datetime as dt
import itertools
import json
import random
from decimal import Decimal
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from platform_core.engine.errors import AleekhanError, RuleNotApproved
from platform_core.planning import calendar_windows as cw
from platform_core.planning import machines, refusals, solver
from platform_core.planning.programs import (
    bucket_total,
    first_overlap,
    lines_overlap,
    match_consumption,
    valid_consumption,
)
from platform_core.planning.refusals import R5, REASON_CODE, Violation
from platform_core.planning.runs import firm_blockers
from platform_core.planning.snapshot import TECHNICAL_DEFAULT_RULE_SET, snapshot_hash

GOLDEN = Path(__file__).parent / "golden" / "phase05_refusals.golden.json"
SOLVER_GOLDEN = Path(__file__).parent / "golden" / "phase05_solver_syn.golden.json"
GUARDS = import_module("platform_core.migrations.0047_phase05_db_guards")
D = Decimal
UTC = dt.UTC


def refused(fn: Any, reason: str) -> AleekhanError:
    with pytest.raises(AleekhanError) as exc:
        fn()
    assert str(exc.value.code) == str(REASON_CODE[R5(reason)]), exc.value.code
    assert reason in [e.code for e in exc.value.errors], exc.value.errors
    return exc.value


# ------------------------------------------------------------------------------------------ machines
def _edges(m: Any) -> set[str]:
    return {f"{a}>{b}" for a, bs in m.transitions.items() for b in bs}


def test_engine_machines_equal_the_0047_db_lifecycle_edges() -> None:
    assert set(machines.BY_TABLE) <= set(GUARDS.LIFECYCLES)
    for key, m in machines.BY_TABLE.items():
        db = {e for e in GUARDS.LIFECYCLES[key] if not e.startswith(">")}
        assert _edges(m) == db, key
        initial = {e[1:] for e in GUARDS.LIFECYCLES[key] if e.startswith(">")}
        assert initial <= m.states, key


def test_terminal_states_have_no_outgoing_edge() -> None:
    for table, (col, *terminal) in GUARDS.TERMINAL.items():
        m = machines.BY_TABLE.get((table, col))
        if m is None:
            continue
        for t in terminal:
            assert not m.transitions.get(t), (table, t)


# ------------------------------------------------------------------------------------------ refusals
def _catalogue() -> dict[str, Any]:
    return {r.value: {"code": str(REASON_CODE[r]), "decision": refusals.REASON_DECISION.get(r)} for r in R5}


def test_refusal_catalogue_matches_golden() -> None:
    assert json.loads(GOLDEN.read_text(encoding="utf-8"))["refusals"] == _catalogue()


def test_every_reason_has_a_top_level_code_and_fasttrack_approval_is_rule_not_approved() -> None:
    assert set(REASON_CODE) == set(R5)
    exc = refusals.error(R5.FASTTRACK_RULE_NOT_APPROVED)
    assert isinstance(exc, RuleNotApproved) and "DEC-014" in str(exc.decision_id)
    assert str(refusals.error(R5.IDEMPOTENCY_PAYLOAD_MISMATCH).code) == "IDEMPOTENCY_KEY_REUSED"
    assert str(refusals.error(R5.APPROVER_IS_SCENARIO_CREATOR).code) == "SELF_APPROVAL_FORBIDDEN"


def test_every_violation_has_an_owner_and_a_persian_message() -> None:
    assert set(refusals.VIOLATION_OWNER) == set(Violation)
    assert set(refusals.VIOLATION_FA) == set(Violation)
    assert all(refusals.VIOLATION_FA[v].strip() for v in Violation)


# ------------------------------------------------------------------------------------------ calendars
def _cal(**over: Any) -> cw.CalendarDef:
    s1 = cw.ShiftDef(
        "S1",
        dt.time(7, 0),
        dt.time(15, 0),
        False,
        (
            cw.BreakDef(dt.time(12, 0), dt.time(12, 30), None),
            cw.BreakDef(dt.time(10, 0), dt.time(10, 15), True),
        ),
    )
    s2 = cw.ShiftDef(
        "S2", dt.time(22, 0), dt.time(6, 0), True, (cw.BreakDef(dt.time(1, 0), dt.time(1, 30), False),)
    )
    data: dict[str, Any] = {
        "revision_id": "r1",
        "calendar_id": "c1",
        "status": "APPROVED",
        "valid_from": dt.date(2030, 3, 2),
        "valid_to": dt.date(2030, 4, 1),
        "rotation_cycle_days": None,
        "shifts": {"S1": s1, "S2": s2},
        "week": {1: ("S1",), 2: ("S1", "S2"), 6: ("S1",)},
    }
    data.update(over)
    return cw.CalendarDef(**data)


def _utc(y: int, mo: int, d: int, h: int, mi: int = 0) -> dt.datetime:
    return dt.datetime(y, mo, d, h, mi, tzinfo=UTC)


def test_syn_shift_minus_undecided_break_in_tehran_wall_time() -> None:
    """2030-03-04 is a Monday (ISO 1); Tehran is UTC+03:30 (no DST since 2022): 07:00-15:00 local =
    03:30-11:30 UTC; the undecided break 12:00-12:30 is excluded (DEC-013 (a)), the paid break stays."""
    ws, short = cw.windows(_cal(), dt.date(2030, 3, 4), dt.date(2030, 3, 4))
    assert short == []
    assert ws == [
        (_utc(2030, 3, 4, 3, 30), _utc(2030, 3, 4, 8, 30)),
        (_utc(2030, 3, 4, 9, 0), _utc(2030, 3, 4, 11, 30)),
    ]
    assert cw.total_minutes(ws) == 450


def test_syn_night_shift_crosses_midnight_and_its_break_falls_on_the_next_day() -> None:
    ws, _ = cw.windows(_cal(), dt.date(2030, 3, 5), dt.date(2030, 3, 5))  # Tuesday: S1 + S2
    night = [w for w in ws if w[0] >= _utc(2030, 3, 5, 18, 0)]
    # 22:00 local = 18:30 UTC; break 01:00-01:30 next day = 21:30-22:00 UTC; end 06:00 = 02:30 UTC
    assert night == [
        (_utc(2030, 3, 5, 18, 30), _utc(2030, 3, 5, 21, 30)),
        (_utc(2030, 3, 5, 22, 0), _utc(2030, 3, 6, 2, 30)),
    ]


def test_exceptions_holiday_short_day_extra_day_and_validity() -> None:
    cal = _cal(
        exceptions=(
            cw.ExceptionDef(dt.date(2030, 3, 4), "HOLIDAY", None),
            cw.ExceptionDef(dt.date(2030, 3, 5), "SHORT_DAY", "S2"),
            cw.ExceptionDef(dt.date(2030, 3, 6), "EXTRA_DAY", "S1"),
        )
    )
    assert cw.shifts_on(cal, dt.date(2030, 3, 4)) == ([], False)
    assert cw.shifts_on(cal, dt.date(2030, 3, 5)) == (["S1"], True)  # short day: excluded, flagged
    assert cw.shifts_on(cal, dt.date(2030, 3, 6)) == (["S1"], False)  # Wednesday not in the week: extra
    assert cw.shifts_on(cal, dt.date(2030, 3, 1)) == ([], False)  # before valid_from
    assert cw.shifts_on(cal, dt.date(2030, 4, 1)) == ([], False)  # valid_to is exclusive


def test_crew_rotation_follows_the_cycle_from_valid_from() -> None:
    cal = _cal(
        rotation_cycle_days=3,
        rotation={("A", 1): "S1", ("A", 2): "S2", ("A", 3): None, ("B", 1): None},
    )
    days = [dt.date(2030, 3, 2) + dt.timedelta(days=i) for i in range(6)]
    assert [cw.shifts_on(cal, d, "A")[0] for d in days] == [["S1"], ["S2"], [], ["S1"], ["S2"], []]
    assert cw.shifts_on(cal, dt.date(2030, 3, 2), "B")[0] == []
    assert cw.shifts_on(cal, dt.date(2030, 3, 4), "Z")[0] == ["S1"]  # a crew outside the rotation: week


def test_window_algebra_merge_subtract_clip() -> None:
    a = (_utc(2030, 1, 1, 0), _utc(2030, 1, 1, 4))
    b = (_utc(2030, 1, 1, 3), _utc(2030, 1, 1, 6))
    assert cw.merge([b, a]) == [(a[0], b[1])]
    cut = (_utc(2030, 1, 1, 1), _utc(2030, 1, 1, 2))
    assert cw.subtract([a], [cut]) == [(a[0], cut[0]), (cut[1], a[1])]
    assert cw.clip([a], _utc(2030, 1, 1, 2), _utc(2030, 1, 1, 3)) == [
        (_utc(2030, 1, 1, 2), _utc(2030, 1, 1, 3))
    ]


# ------------------------------------------------------------------------------------------ consumption
def _fc(fid: str, qty: str, start: dt.date, end: dt.date, **over: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": fid,
        "product_id": "P",
        "style_id": None,
        "customer_id": None,
        "uom": "PIECE",
        "period_start": start,
        "period_end": end,
        "quantity": D(qty),
        "created_at": dt.datetime(2030, 1, 1, tzinfo=UTC),
    }
    row.update(over)
    return row


def _order(olid: str, qty: str, due: dt.date | None, **over: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "order_line_id": olid,
        "serial_id": f"s-{olid}",
        "product_id": "P",
        "style_id": "ST",
        "customer_id": "C",
        "uom_code": "PIECE",
        "quantity": D(qty),
        "requested_due_date": due,
    }
    row.update(over)
    return row


def test_qa30_forecast_10000_order_2000_total_stays_10000() -> None:
    """29_36 QA 30 (DEC-089 (a)): forecast 10000 + firm order 2000 in the period -> 2000 consumed; the demand
    is firm 2000 + remaining forecast 8000 = 10000 (never 12000)."""
    f = [_fc("F", "10000", dt.date(2030, 3, 1), dt.date(2030, 3, 31))]
    rows = match_consumption(f, {}, [_order("O1", "2000", dt.date(2030, 3, 15))], set())
    assert rows == [
        {
            "forecast_line_id": "F",
            "order_line_id": "O1",
            "serial_id": "s-O1",
            "consumed_qty": "2000",
            "uom": "PIECE",
        }
    ]
    firm = D(2000)
    remaining = max(D(0), D(10000) - D(rows[0]["consumed_qty"]))
    assert firm + remaining == D(10000)


def test_consumption_matches_period_product_unit_style_customer_and_never_exceeds_the_forecast() -> None:
    f = [
        _fc("F-MAR", "100", dt.date(2030, 3, 1), dt.date(2030, 3, 31)),
        _fc("F-APR", "100", dt.date(2030, 4, 1), dt.date(2030, 4, 30)),
        _fc("F-CUST", "50", dt.date(2030, 5, 1), dt.date(2030, 5, 31), customer_id="OTHER"),
        _fc("F-PAIR", "50", dt.date(2030, 3, 1), dt.date(2030, 3, 31), uom="PAIR"),
    ]
    orders = [
        _order("A", "80", dt.date(2030, 3, 10)),
        _order("B", "80", dt.date(2030, 3, 20)),  # only 20 left in March
        _order("C", "10", dt.date(2030, 4, 2)),
        _order("D", "10", None),  # no due date: no period, consumes nothing (05.2 gap)
        _order("E", "10", dt.date(2030, 3, 5), product_id="Q"),
        _order("F", "10", dt.date(2030, 3, 5), uom_code="PAIR"),
        _order("G", "10", dt.date(2030, 5, 5)),  # customer C: never the forecast of customer OTHER
    ]
    rows = {r["order_line_id"]: r for r in match_consumption(f, {}, orders, set())}
    assert (rows["A"]["forecast_line_id"], rows["A"]["consumed_qty"]) == ("F-MAR", "80")
    assert (rows["B"]["forecast_line_id"], rows["B"]["consumed_qty"]) == ("F-MAR", "20")
    assert rows["C"]["forecast_line_id"] == "F-APR"
    assert rows["F"]["forecast_line_id"] == "F-PAIR"  # pieces and pairs never mixed (INV-05-12)
    assert "D" not in rows and "E" not in rows and "G" not in rows
    assert all(r["forecast_line_id"] != "F-CUST" for r in rows.values())  # other customer only
    again = match_consumption(f, {"F-MAR": D(100)}, orders, {"A", "B"})
    assert {r["order_line_id"] for r in again} == {"C", "F"}


@settings(max_examples=60, deadline=None)
@given(
    st.lists(st.integers(min_value=1, max_value=500), min_size=1, max_size=4),
    st.lists(st.tuples(st.integers(min_value=0, max_value=3), st.integers(1, 300)), min_size=0, max_size=8),
)
def test_property_consumption_never_exceeds_forecast_or_order(
    fq: list[int], oq: list[tuple[int, int]]
) -> None:
    """Non-overlapping lines (one style each, REV-0531): every order matches at most one line, consumes
    min(order, remaining); per line consumed = min(forecast, firm) and firm + remaining forecast =
    max(firm, forecast)."""
    f = [
        _fc(f"F{i}", str(q), dt.date(2030, 3, 1), dt.date(2030, 3, 31), style_id=f"ST{i}")
        for i, q in enumerate(fq)
    ]
    assert first_overlap(f) is None
    orders = [_order(f"O{i}", str(q), dt.date(2030, 3, 10), style_id=f"ST{k}") for i, (k, q) in enumerate(oq)]
    rows = match_consumption(f, {}, orders, set())
    per_f: dict[str, Decimal] = {}
    firm: dict[str, Decimal] = {}
    for r in rows:
        per_f[r["forecast_line_id"]] = per_f.get(r["forecast_line_id"], D(0)) + D(r["consumed_qty"])
        o = next(x for x in orders if x["order_line_id"] == r["order_line_id"])
        firm[r["forecast_line_id"]] = firm.get(r["forecast_line_id"], D(0)) + o["quantity"]
    assert len({r["order_line_id"] for r in rows}) == len(rows)  # one ledger row per order line
    for o in orders:
        got = sum((D(r["consumed_qty"]) for r in rows if r["order_line_id"] == o["order_line_id"]), D(0))
        assert got <= o["quantity"]
    for i, fc in enumerate(f):
        wanted = sum((o["quantity"] for o in orders if o["style_id"] == f"ST{i}"), D(0))
        consumed = per_f.get(fc["id"], D(0))
        ledger_firm = firm.get(fc["id"], D(0))  # orders with a ledger row on this line
        assert consumed == min(fc["quantity"], wanted) == min(fc["quantity"], ledger_firm)
        # orders that came after the line was used up have no row: they are firm demand outside the bucket
        bucket = bucket_total(fc["quantity"], consumed, ledger_firm)
        assert bucket + (wanted - ledger_firm) == max(fc["quantity"], wanted)  # never a double count


@pytest.mark.parametrize(
    ("forecast", "ordered", "gone", "total"),
    [
        (25, [10, 10], 0, 25),  # 20 and 10 took 20 and 5; the first one is lowered to 10
        (25, [5], 3, 22),  # REV-1941: 10 took 10, 3 have left, lowered to 5
        (25, [10], 3, 22),  # a delivery alone gives nothing back
        (25, [10], 0, 25),  # 20 and 10 took 20 and 5; the first one is cancelled
        (25, [20, 10], 0, 30),  # more ordered than expected
        (25, [], 0, 25),
    ],
)
def test_rev1947_orders_of_one_forecast_line_cover_it_together(
    forecast: int, ordered: list[int], gone: int, total: int
) -> None:
    valid = valid_consumption(D(forecast), [D(x) for x in ordered])
    assert bucket_total(D(forecast), valid, D(sum(ordered) - gone)) == D(total)


@settings(max_examples=200, deadline=None)
@given(
    st.integers(1, 40),
    st.lists(st.tuples(st.integers(1, 20), st.integers(0, 20), st.integers(0, 20)), min_size=1, max_size=5),
)
def test_property_rev1947_demand_is_what_is_expected_or_ordered(
    fq: int, oq: list[tuple[int, int, int]]
) -> None:
    """Orders consume one line; then each is lowered (``to``; 0 = cancelled) and some of it leaves. What is
    still to be made plus what has left = the larger one of forecast and present orders. An order that came
    when the line was used up has no ledger row: then the total is never too low (``consumption_pending``)."""
    f = [_fc("F", str(fq), dt.date(2030, 3, 1), dt.date(2030, 3, 31))]
    orders = [_order(f"O{i}", str(q), dt.date(2030, 3, 10)) for i, (q, _to, _out) in enumerate(oq)]
    rows = {r["order_line_id"] for r in match_consumption(f, {}, orders, set())}
    now = {f"O{i}": min(q, to) for i, (q, to, _out) in enumerate(oq)}
    left = {f"O{i}": min(now[f"O{i}"], out) for i, (_q, _to, out) in enumerate(oq)}
    valid = valid_consumption(D(fq), [D(now[k]) for k in rows])
    total = bucket_total(D(fq), valid, D(sum(now.values()) - sum(left.values())))
    want = max(fq, sum(now.values())) - sum(left.values())
    assert total >= want
    if rows == set(now):
        assert total == want


def test_rev0531_overlapping_forecast_lines_are_detected_and_never_matched() -> None:
    """Reviewer repro: A (P, any style, March, 100, older) + B (P, style S, March, 1000); order style S 500.
    Before the fix A consumed 100, B kept 1000 -> total 1500 (400 counted twice). Overlapping lines are now
    refused, so the matcher never sees them."""
    a = _fc("A", "100", dt.date(2030, 3, 1), dt.date(2030, 3, 31))
    b = _fc(
        "B",
        "1000",
        dt.date(2030, 3, 1),
        dt.date(2030, 3, 31),
        style_id="S",
        created_at=dt.datetime(2030, 1, 2, tzinfo=UTC),
    )
    assert lines_overlap(a, b) and lines_overlap(b, a)
    assert first_overlap([b, a]) == ("A", "B")
    with pytest.raises(ValueError):
        match_consumption([a, b], {}, [_order("O", "500", dt.date(2030, 3, 10), style_id="S")], set())
    # same scope twice, partially overlapping periods, customer NULL vs customer X: all overlap
    assert lines_overlap(a, _fc("A2", "5", dt.date(2030, 3, 31), dt.date(2030, 4, 30)))
    assert lines_overlap(a, _fc("A3", "5", dt.date(2030, 3, 1), dt.date(2030, 3, 31), customer_id="X"))
    # no overlap: other product, other unit, adjacent period, two different styles / customers
    assert not lines_overlap(a, _fc("N1", "5", dt.date(2030, 3, 1), dt.date(2030, 3, 31), product_id="Q"))
    assert not lines_overlap(a, _fc("N2", "5", dt.date(2030, 3, 1), dt.date(2030, 3, 31), uom="PAIR"))
    assert not lines_overlap(a, _fc("N3", "5", dt.date(2030, 4, 1), dt.date(2030, 4, 30)))
    s1 = _fc("S1", "5", dt.date(2030, 3, 1), dt.date(2030, 3, 31), style_id="S")
    assert not lines_overlap(s1, _fc("S2", "5", dt.date(2030, 3, 1), dt.date(2030, 3, 31), style_id="T"))
    c1 = _fc("C1", "5", dt.date(2030, 3, 1), dt.date(2030, 3, 31), customer_id="X")
    assert not lines_overlap(c1, _fc("C2", "5", dt.date(2030, 3, 1), dt.date(2030, 3, 31), customer_id="Y"))


def test_rev0531_non_overlapping_lines_count_the_excess_once_as_firm() -> None:
    """Same quantities, scopes made disjoint (A style T, B style S): order S 500 consumes 500 of B; A keeps
    100 -> total 100 + 1000 = 1100 (no double count). An order above its line: B 300 + order 500 -> 500."""
    a = _fc("A", "100", dt.date(2030, 3, 1), dt.date(2030, 3, 31), style_id="T")
    b = _fc("B", "1000", dt.date(2030, 3, 1), dt.date(2030, 3, 31), style_id="S")
    rows = match_consumption([a, b], {}, [_order("O", "500", dt.date(2030, 3, 10), style_id="S")], set())
    assert [(r["forecast_line_id"], r["consumed_qty"]) for r in rows] == [("B", "500")]
    assert bucket_total(D(100), D(0), D(0)) + bucket_total(D(1000), D(500), D(500)) == D(1100)
    small = _fc("B", "300", dt.date(2030, 3, 1), dt.date(2030, 3, 31), style_id="S")
    rows = match_consumption([small], {}, [_order("O", "500", dt.date(2030, 3, 10), style_id="S")], set())
    assert rows[0]["consumed_qty"] == "300"
    assert bucket_total(D(300), D(300), D(500)) == D(500)  # 200 above the forecast counted once, as firm
    assert bucket_total(D(10000), D(2000), D(2000)) == D(10000)  # QA 30 unchanged


# ------------------------------------------------------------------------------------------ solver
def _syn_snapshot() -> dict[str, Any]:
    """Hand-made SYN instance (minutes from the horizon start). Line L1 open [0, 480); P1 skill K, both
    lines; P2 no skill, L1 only, open from 300; machine M1 (class MC, 1 slot) on L1.
    S1: a (K, 100 min) -> w (WAIT 30) -> c (K + M1, 50); due 200.  S2: a (K + 1 free person, 120), due 480.
    Optimum by hand: S1 a 0-100 P1, w 100-130, c 130-180 P1+M1; S2 a needs P1 and P2 together -> 300-420."""
    sk, mc = "K", "MC"
    op = {
        "op_kind": "MANUAL",
        "skills": [],
        "free_persons": 0,
        "machine_classes": [],
        "preds": [],
        "fixed": None,
        "frozen": None,
        "fixed_resources": [],
        "base_start": None,
    }
    ops = [
        {**op, "key": "S1:a", "serial_id": "S1", "duration": 100, "skills": [sk]},
        {**op, "key": "S1:w", "serial_id": "S1", "duration": 30, "op_kind": "WAIT", "preds": ["S1:a"]},
        {
            **op,
            "key": "S1:c",
            "serial_id": "S1",
            "duration": 50,
            "skills": [sk],
            "machine_classes": [mc],
            "preds": ["S1:w"],
        },
        {**op, "key": "S2:a", "serial_id": "S2", "duration": 120, "skills": [sk], "free_persons": 1},
    ]
    return {
        "horizon_minutes": 480,
        "release_minute": 0,
        "lines": [{"id": "L1", "windows": [[0, 480]]}],
        "persons": [
            {"id": "P1", "skills": [sk], "windows": {"L1": [[0, 480]]}},
            {"id": "P2", "skills": [], "windows": {"L1": [[300, 480]]}},
        ],
        "machines": [
            {
                "id": "M1",
                "class_id": mc,
                "slots": 1,
                "shared": False,
                "home_line": "L1",
                "windows": {"L1": [[0, 480]]},
            }
        ],
        "serials": [
            {"serial_id": "S1", "lines": ["L1"], "due": 200, "fast_track": False},
            {"serial_id": "S2", "lines": ["L1"], "due": 480, "fast_track": False},
        ],
        "operations": ops,
        "frozen": [],
    }


def _result_json(res: solver.SolveResult) -> dict[str, Any]:
    return {
        "cp_status": res.cp_status,
        "scheduled": res.scheduled,
        "unscheduled": res.unscheduled,
        "ops": {
            k: {
                "start": r.start,
                "end": r.end,
                "line": r.line,
                "persons": r.persons,
                "machines": [list(m) for m in r.machines],
            }
            for k, r in sorted(res.ops.items())
        },
        "late_minutes": res.late_minutes,
    }


def test_solver_golden_syn_instance_is_optimal_reproducible_and_checked() -> None:
    snap = _syn_snapshot()
    params = solver.SolveParams(time_limit_s=10)
    res = solver.solve(snap, params)
    assert solver.check_plan(snap, res) == []
    got = _result_json(res)
    assert got == json.loads(SOLVER_GOLDEN.read_text(encoding="utf-8"))["result"]
    assert _result_json(solver.solve(snap, params)) == got  # single worker + fixed seed: same plan
    assert solver.map_status(res) == ("OPTIMAL", "COMPLETED")


def test_checker_finds_double_booking_wrong_window_missing_operation_and_precedence() -> None:
    snap = _syn_snapshot()
    res = solver.solve(snap, solver.SolveParams(time_limit_s=10))
    bad = solver.SolveResult(cp_status="OPTIMAL", scheduled=list(res.scheduled), ops=dict(res.ops))
    s2 = bad.ops["S2:a"]
    bad.ops["S2:a"] = solver.OpResult("S2:a", "S2", 0, 120, "L1", ["P1", "P2"], [])
    defects = solver.check_plan(snap, bad)
    assert any(d.startswith("OVERLAP:PERSON/P1") for d in defects)  # Gate (a)
    assert "PERSON_WINDOW:S2:a:P2" in defects
    bad.ops["S2:a"] = s2
    del bad.ops["S1:w"]
    assert "MISSING:S1:w" in solver.check_plan(snap, bad)
    bad.ops = dict(res.ops)
    c = bad.ops["S1:c"]
    bad.ops["S1:c"] = solver.OpResult("S1:c", "S1", 50, 100, "L1", c.persons, c.machines)
    assert any(d.startswith("PRECEDENCE:S1:w->S1:c") for d in solver.check_plan(snap, bad))


def test_frozen_operations_keep_their_resources_busy() -> None:
    snap = _syn_snapshot()
    snap["frozen"] = [
        {
            "instance_id": "I1",
            "serial_id": "X",
            "opc_operation_id": "x",
            "line_id": "L1",
            "start": 0,
            "end": 200,
            "resources": [["PERSON", "P1", 1]],
        }
    ]
    res = solver.solve(snap, solver.SolveParams(time_limit_s=10))
    assert solver.check_plan(snap, res) == []
    assert res.ops["S1:a"].start >= 200  # P1 is the only skilled person and is frozen until 200


def test_rev1959_frozen_uses_that_share_a_minute_are_one_block() -> None:
    """A version with seconds under a horizon without: the minutes are rounded outwards."""
    use = {"resources": [["PERSON", "P1", 1]], "opc_operation_id": "x", "line_id": "L1", "serial_id": "X"}
    snap = _syn_snapshot()
    snap["frozen"] = [
        {**use, "instance_id": f"I{n}", "start": a, "end": b} for n, (a, b) in enumerate([(60, 121), (0, 61)])
    ]
    assert solver.frozen_uses(snap) == {("PERSON", "P1"): [(0, 121)]}
    res = solver.solve(snap, solver.SolveParams(time_limit_s=10))
    assert res.cp_status == "OPTIMAL" and solver.check_plan(snap, res) == []
    assert res.ops["S1:a"].start >= 121
    snap["frozen"][0]["start"] = 61  # whole minutes that touch: as they are
    assert solver.frozen_uses(snap) == {("PERSON", "P1"): [(0, 61), (61, 121)]}
    snap["frozen"][0]["start"] = 40  # REV-1966: more than a shared minute is not hidden
    assert solver.frozen_uses(snap) == {("PERSON", "P1"): [(0, 61), (40, 121)]}
    assert any("P1" in problem for problem in solver.check_plan(snap, res))


def _fixed(snap: dict[str, Any], sid: str, start: int, end: int, lines: list[str]) -> None:
    """A serial that is there only with one frozen operation of P1."""
    f = {"instance_id": f"I-{sid}", "serial_id": sid, "opc_operation_id": "x", "line_id": "L1",
         "start": start, "end": end, "resources": [["PERSON", "P1", 1]]}  # fmt: skip
    snap["frozen"].append(f)
    snap["serials"].append({"serial_id": sid, "lines": lines, "due": None, "fast_track": False})
    snap["operations"].append(
        {**_syn_snapshot()["operations"][0], "key": f"{sid}:x", "serial_id": sid,
         "duration": end - start, "skills": [], "fixed": [start, end],
         "frozen": f["instance_id"], "fixed_resources": f["resources"]}
    )  # fmt: skip


def test_rev1948_frozen_work_outside_the_horizon_does_not_stop_the_plan() -> None:
    """Long past, far ahead, or without a line of its own: it stays as it is and the others are planned."""
    plain = solver.solve(_syn_snapshot(), solver.SolveParams(time_limit_s=10))
    snap = _syn_snapshot()
    _fixed(snap, "OLD", -50000, -49940, ["L1"])
    _fixed(snap, "FAR", 50000, 50060, [])
    res = solver.solve(snap, solver.SolveParams(time_limit_s=10))
    assert res.cp_status == "OPTIMAL" and solver.check_plan(snap, res) == []
    assert (res.ops["OLD:x"].start, res.ops["FAR:x"].end) == (-50000, 50060)
    assert res.serial_end == {**plain.serial_end, "OLD": -49940, "FAR": 50060}


def test_rev1948_a_wait_after_long_past_work_starts_at_the_release() -> None:
    snap = _syn_snapshot()
    snap["release_minute"] = 60
    snap["operations"] = [o for o in snap["operations"] if o["key"] != "S1:a"]
    _fixed(snap, "S1", -500, -400, ["L1"])
    snap["serials"].pop()  # S1 is there already
    (wait,) = [o for o in snap["operations"] if o["key"] == "S1:w"]
    wait["preds"] = ["S1:x"]
    res = solver.solve(snap, solver.SolveParams(time_limit_s=10))
    assert res.cp_status == "OPTIMAL" and solver.check_plan(snap, res) == []
    assert (res.ops["S1:w"].start, res.ops["S1:c"].start) == (60, 90)


@pytest.mark.parametrize(("start", "end"), [(0, 60), (-50000, -49940), (50000, 50060)])
@pytest.mark.parametrize("kind", ["MANUAL", "WAIT"])
def test_rev1952_open_work_that_does_not_fit_is_left_out_as_a_whole(start: int, end: int, kind: str) -> None:
    """Fixed work now, long past or after the horizon; behind it work that is longer than the horizon."""
    snap = _syn_snapshot()
    _fixed(snap, "OLD", start, end, ["L1"])
    alone = solver.solve(snap, solver.SolveParams(time_limit_s=10))
    row = {**snap["operations"][0], "serial_id": "OLD", "skills": [], "preds": ["OLD:x"]}
    snap["operations"] += [
        {**row, "key": "OLD:w", "op_kind": "WAIT", "duration": 10},
        {**row, "key": "OLD:y", "op_kind": kind, "duration": 1000, "preds": ["OLD:w"]},
    ]
    snap["operations"][-1]["free_persons"] = 1 if kind == "MANUAL" else 0
    snap["serials"][-1]["due"] = 100
    params = solver.SolveParams(time_limit_s=10)
    res = solver.solve(snap, params)
    assert res.cp_status == "OPTIMAL" and solver.check_plan(snap, res) == []
    assert (res.scheduled, res.unscheduled) == (["S1", "S2"], ["OLD"])
    assert {k for k in res.ops if k.startswith("OLD")} == {"OLD:x"}
    assert (res.ops["OLD:x"].start, res.ops["OLD:x"].end) == (start, end)
    assert "OLD" not in res.serial_end and "OLD" not in res.late_minutes
    for sid in ("S1", "S2"):  # the others are planned as without it
        assert res.serial_end[sid] == alone.serial_end[sid]
    assert _result_json(solver.solve(snap, params)) == _result_json(res)
    res.ops["OLD:w"] = solver.OpResult("OLD:w", "OLD", 60, 70, None)
    assert "PARTIAL:OLD:w" in solver.check_plan(snap, res)


def test_rev1952_open_work_that_fits_is_planned_after_the_fixed_work() -> None:
    snap = _syn_snapshot()
    _fixed(snap, "OLD", 0, 60, ["L1"])
    snap["operations"].append(
        {**snap["operations"][0], "key": "OLD:y", "serial_id": "OLD", "duration": 20, "preds": ["OLD:x"]}
    )
    res = solver.solve(snap, solver.SolveParams(time_limit_s=10))
    assert solver.check_plan(snap, res) == [] and res.unscheduled == []
    assert res.ops["OLD:y"].start >= 60


def _in_work(
    snap: dict[str, Any], sid: str, minutes: int, due: int | None, *, fixed: tuple[int, int] | None
) -> None:
    """A serial with one open operation of P1; with ``fixed`` it has started."""
    if fixed is not None:
        _fixed(snap, sid, *fixed, ["L1"])
    else:
        snap["serials"].append({"serial_id": sid, "lines": ["L1"], "due": None, "fast_track": False})
    snap["serials"][-1]["due"] = due
    snap["operations"].append(
        {**_syn_snapshot()["operations"][0], "key": f"{sid}:open", "serial_id": sid, "duration": minutes,
         "preds": [f"{sid}:x"] if fixed is not None else []}
    )  # fmt: skip


def _only(snap: dict[str, Any]) -> dict[str, Any]:
    return {**snap, "serials": [], "operations": [], "frozen": []}


@pytest.mark.parametrize(
    ("wip", "due", "new"),
    [
        (400, None, [(200, None), (200, None)]),  # one in work against two new ones
        (300, -10, [(300, 480)]),  # late already, the new one would be in time
    ],
)
def test_rev1956_a_started_serial_comes_before_new_ones(
    wip: int, due: int | None, new: list[tuple[int, int | None]]
) -> None:
    """480 minutes of P1. Before 09.6d the started serial was forced into the plan; that holds again."""
    snap = _only(_syn_snapshot())
    _in_work(snap, "WIP", wip, due, fixed=(-100, -50))
    for i, (minutes, new_due) in enumerate(new):
        _in_work(snap, f"NEW{i}", minutes, new_due, fixed=None)
    res = solver.solve(snap, solver.SolveParams(time_limit_s=10))
    assert res.cp_status == "OPTIMAL" and solver.check_plan(snap, res) == []
    assert res.scheduled == ["WIP"] and len(res.unscheduled) == len(new)
    # when it cannot fit, it is left out and the new ones are planned (REV-1952)
    next(o for o in snap["operations"] if o["key"] == "WIP:open")["duration"] = 481
    res = solver.solve(snap, solver.SolveParams(time_limit_s=10))
    assert res.cp_status == "OPTIMAL" and res.unscheduled == ["WIP"]


def _forced(snap: dict[str, Any], sids: set[str]) -> tuple[str, float | None]:
    """The model as it was before 09.6d, in which these serials have to be planned."""
    model = solver._Model(snap)
    model.build()
    for sid in sids:
        model.m.add(model.present[sid] == 1)
    found, status, _ = solver._search(model, solver.SolveParams(time_limit_s=20), None)
    return status, float(found.objective_value) if status == "OPTIMAL" else None


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.integers(min_value=0, max_value=10**6))
def test_property_rev1956_started_serials_are_planned_as_when_they_were_forced(seed: int) -> None:
    """Oracle: the forced model. If it has a plan, every started serial is planned and the plan is as good as
    the one of that model; if not, as many started serials are planned as any forced subset allows."""
    rng = random.Random(seed)  # noqa: S311 - reproducible SYN instances, not crypto
    snap = _only(_syn_snapshot())
    started = set()
    for i in range(rng.randint(2, 5)):
        minutes, due = rng.randint(60, 300), rng.choice([None, -10, 200, 480])
        has_begun = rng.random() < 0.6
        _in_work(snap, f"S{i}", minutes, due, fixed=(-60 * i - 60, -60 * i) if has_begun else None)
        if has_begun:
            started.add(f"S{i}")
    _fixed(snap, "DONE", 0, rng.choice([30, 120]), ["L1"])  # owes nothing open: does not count
    res = solver.solve(snap, solver.SolveParams(time_limit_s=20))
    assert res.cp_status == "OPTIMAL" and solver.check_plan(snap, res) == []
    status, objective = _forced(snap, started)
    planned = started & set(res.scheduled)
    if status == "OPTIMAL":
        assert planned == started and res.objective == objective
        return
    assert status == "INFEASIBLE" and planned != started
    best = max(
        n
        for n in range(len(started) + 1)
        if any(_forced(snap, set(c))[0] == "OPTIMAL" for c in itertools.combinations(sorted(started), n))
    )
    assert len(planned) == best


def test_rev1956_without_open_work_in_progress_there_is_no_first_step(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def never(*_args: Any) -> Any:
        raise AssertionError("no serial is in work")

    monkeypatch.setattr(solver, "_most_started", never)
    snap = _syn_snapshot()
    _fixed(snap, "DONE", 0, 60, ["L1"])
    assert solver.solve(snap, solver.SolveParams(time_limit_s=10)).cp_status == "OPTIMAL"


def test_rev1956_an_unproven_first_step_is_never_optimal(monkeypatch: pytest.MonkeyPatch) -> None:
    """TC14: the time ran out while the number of started serials was not proven: FEASIBLE, with its gap."""
    snap = _only(_syn_snapshot())
    _in_work(snap, "WIP", 100, None, fixed=(-100, -50))
    monkeypatch.setattr(solver, "_most_started", lambda *_a: solver._Started(0, 0.5, False, 0.0))
    res = solver.solve(snap, solver.SolveParams(time_limit_s=10))
    assert solver.map_status(res) == ("FEASIBLE", "TIME_LIMIT") and res.has_plan
    gap = solver.relative_gap(res)
    assert gap is not None and gap >= 0.5
    monkeypatch.setattr(solver, "_most_started", lambda *_a: solver._Started(0, 0.0, True, 0.0))
    res = solver.solve(snap, solver.SolveParams(time_limit_s=10))
    assert res.stopped and not res.has_plan


def test_no_candidate_means_unscheduled_never_an_invented_resource() -> None:
    snap = _syn_snapshot()
    snap["persons"] = [p for p in snap["persons"] if p["id"] != "P1"]  # nobody has skill K
    res = solver.solve(snap, solver.SolveParams(time_limit_s=10))
    assert res.has_plan and res.scheduled == [] and sorted(res.unscheduled) == ["S1", "S2"]
    assert solver.check_plan(snap, res) == []


def _random_snapshot(rng: random.Random) -> dict[str, Any]:
    lines = ["L1", "L2"]
    H = 600
    skills = ["K1", "K2"]
    persons = []
    for i in range(rng.randint(1, 4)):
        windows = {}
        for ln in rng.sample(lines, rng.randint(1, 2)):
            a = rng.randrange(0, 200)
            windows[ln] = [[a, min(H, a + rng.randint(150, 600))]]
        persons.append({"id": f"P{i}", "skills": rng.sample(skills, rng.randint(0, 2)), "windows": windows})
    machines_ = [
        {
            "id": f"M{i}",
            "class_id": "MC",
            "slots": rng.randint(1, 2),
            "shared": rng.random() < 0.3,
            "home_line": rng.choice(lines),
            "windows": {},
        }
        for i in range(rng.randint(0, 2))
    ]
    for mc in machines_:
        mc["windows"] = {mc["home_line"]: [[0, H]]}
    serials, ops = [], []
    for s in range(rng.randint(1, 4)):
        sid = f"S{s}"
        prev = None
        for k in range(rng.randint(1, 3)):
            kind = "WAIT" if prev is not None and rng.random() < 0.2 else "MANUAL"
            o = {
                "key": f"{sid}:{k}",
                "serial_id": sid,
                "op_kind": kind,
                "duration": rng.randint(10, 120),
                "skills": [] if kind == "WAIT" else rng.sample(skills, rng.randint(0, 1)),
                "free_persons": 0 if kind == "WAIT" else rng.randint(0, 1),
                "machine_classes": ["MC"] if kind != "WAIT" and rng.random() < 0.3 else [],
                "preds": [prev] if prev else [],
                "fixed": None,
                "frozen": None,
                "fixed_resources": [],
                "base_start": None,
            }
            if kind != "WAIT" and not o["skills"] and not o["free_persons"] and not o["machine_classes"]:
                o["free_persons"] = 1
            ops.append(o)
            prev = o["key"]
        serials.append(
            {
                "serial_id": sid,
                "lines": rng.sample(lines, rng.randint(1, 2)),
                "due": rng.choice([None, 300, 600]),
                "fast_track": rng.random() < 0.2,
            }
        )
    return {
        "horizon_minutes": H,
        "release_minute": 0,
        "lines": [{"id": ln, "windows": [[0, 280], [320, H]]} for ln in lines],
        "persons": persons,
        "machines": machines_,
        "serials": serials,
        "operations": ops,
        "frozen": [],
    }


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.integers(min_value=0, max_value=10**6))
def test_property_every_plan_has_zero_person_and_machine_overlap(seed: int) -> None:
    """Gate (a): for random SYN instances every plan passes the independent checker (no person or machine
    slot holds two overlapping intervals; windows, skills, precedence, horizon respected)."""
    snap = _random_snapshot(random.Random(seed))  # noqa: S311 - reproducible SYN instances, not crypto
    res = solver.solve(snap, solver.SolveParams(time_limit_s=5))
    assert res.cp_status in ("OPTIMAL", "FEASIBLE")
    assert solver.check_plan(snap, res) == [], seed
    assert set(res.scheduled) | set(res.unscheduled) == {s["serial_id"] for s in snap["serials"]}


# ------------------------------------------------------------------------------------------ status / stop
def test_tc14_status_mapping_a_limit_never_reports_optimal() -> None:
    assert solver.map_status(solver.SolveResult("OPTIMAL")) == ("OPTIMAL", "COMPLETED")
    assert solver.map_status(solver.SolveResult("FEASIBLE")) == ("FEASIBLE", "TIME_LIMIT")
    assert solver.map_status(solver.SolveResult("UNKNOWN")) == ("UNKNOWN", "TIME_LIMIT")
    assert solver.map_status(solver.SolveResult("INFEASIBLE")) == ("INFEASIBLE", "COMPLETED")
    assert solver.map_status(solver.SolveResult("FEASIBLE", stopped=True)) == ("FEASIBLE", "CANCELLED")
    assert solver.map_status(solver.SolveResult("MODEL_INVALID")) == ("MODEL_INVALID", "ERROR")
    assert not solver.SolveResult("FEASIBLE", stopped=True).has_plan  # a stopped search is never a plan
    assert solver.relative_gap(solver.SolveResult("FEASIBLE", objective=110.0, bound=100.0)) == pytest.approx(
        10 / 110
    )


def test_cancel_before_and_during_the_search_stops_without_a_plan() -> None:
    snap = _syn_snapshot()
    res = solver.solve(snap, solver.SolveParams(time_limit_s=10), should_stop=lambda: True)
    assert res.stopped and not res.has_plan and res.ops == {}
    calls = {"n": 0}

    def later() -> bool:
        calls["n"] += 1
        return calls["n"] > 1

    big = _random_snapshot(random.Random(7))  # noqa: S311 - reproducible SYN instance
    res2 = solver.solve(big, solver.SolveParams(time_limit_s=10, poll_s=0.001), should_stop=later)
    assert res2.stopped or res2.cp_status == "OPTIMAL"  # a tiny model may finish before the 2nd poll
    if res2.stopped:
        assert not res2.has_plan


def test_weights_dominate_and_overflow_is_model_too_large() -> None:
    w = solver._weights([10, 5, 3])
    assert w[1] > 10 * w[0] and w[2] > 10 * w[0] + 5 * w[1]
    with pytest.raises(solver.ModelTooLarge):
        solver._weights([10**9, 10**9, 10**9])


def test_closed_complement_of_windows() -> None:
    assert solver.closed([[10, 20], [30, 40]], 0, 50) == [(0, 10), (20, 30), (40, 50)]
    assert solver.closed([], 0, 5) == [(0, 5)]
    assert solver.closed([[0, 50]], 0, 50) == []


# ------------------------------------------------------------------------------------------ DEC-085 (a)
def _firm_snap(**over: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "kind": "COMMIT_CANDIDATE",
        "rule_set": dict(TECHNICAL_DEFAULT_RULE_SET),
        "calendar_revisions": {"r1": "APPROVED"},
        "violations": [],
        "operations": [{"time_source": "PUBLISHED_STANDARD"}],
    }
    data.update(over)
    return data


def test_gate_e_unapproved_inputs_never_make_a_run_firm_eligible() -> None:
    assert firm_blockers(_firm_snap()) == ["RULE_SET_NOT_APPROVED"]  # the 05.3 state: TECHNICAL DEFAULT
    approved = {**TECHNICAL_DEFAULT_RULE_SET, "status": "APPROVED"}  # hypothetical future approved rule set
    assert firm_blockers(_firm_snap(rule_set=approved)) == []
    assert "SCENARIO_NOT_COMMITTABLE" in firm_blockers(_firm_snap(kind="WHAT_IF", rule_set=approved))
    assert "CALENDAR_NOT_APPROVED" in firm_blockers(
        _firm_snap(rule_set=approved, calendar_revisions={"r1": "DRAFT"})
    )
    assert "CALENDAR_NOT_APPROVED" in firm_blockers(_firm_snap(rule_set=approved, calendar_revisions={}))
    assert "CALENDAR_NOT_APPROVED" in firm_blockers(
        _firm_snap(rule_set=approved, violations=[{"code": "NO_CALENDAR"}])
    )
    assert "PLANNING_ESTIMATE_USED" in firm_blockers(
        _firm_snap(rule_set=approved, operations=[{"time_source": "PLANNING_ESTIMATE"}])
    )
    assert TECHNICAL_DEFAULT_RULE_SET["status"] == "TECHNICAL_DEFAULT"


def test_snapshot_hash_is_canonical() -> None:
    a = {"b": [1, 2], "a": {"y": "1", "x": None}}
    b = {"a": {"x": None, "y": "1"}, "b": [1, 2]}
    assert snapshot_hash(a) == snapshot_hash(b) and len(snapshot_hash(a)) == 64
    assert snapshot_hash(a) != snapshot_hash({**a, "b": [2, 1]})
