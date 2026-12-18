"""PHASE_04 / 04.3 domain engine - pure parts (no database): BOM-02 aggregate (hand-computed synthetic example
+ property test against the occurrence reference model), OPC graph cycle detection (property test against a
transitive-closure reference), unit conversion (PIECE / PAIR, Gate d / TC17), alias folding, observation
validation and the five separate durations (TIME-02), the release time view (Gate a), the BOM / DXF comparator
(DEC-077 (a) APPROVED), the state machines (= the 0040 DB guard edges) and the refusal golden. Every value
is SYNTHETIC."""

from __future__ import annotations

import datetime as dt
import itertools
import json
import random
import uuid
from decimal import Decimal
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from platform_core.engine.errors import AleekhanError, RuleNotApproved
from platform_core.engineering import opc_graph, phase04_machines, phase04_refusals, reconciliation
from platform_core.engineering.bom_aggregate import (
    BomIncomplete,
    BomTreeInvalid,
    LineIn,
    NodeIn,
    aggregate,
    expand_occurrences,
    path_quantities,
)
from platform_core.engineering.phase04_common import canonical_json, decimal_text, sha256_of
from platform_core.engineering.phase04_refusals import R4
from platform_core.engineering.release import TimeEntry, time_entry_problems
from platform_core.engineering.time_study import (
    DURATIONS,
    median,
    observation_durations,
    statistics,
    validate_observation,
)
from platform_core.material.aliases import fold
from platform_core.material.items import NAME_CONFLICT, NEW, UNCHANGED, classify_item_row
from platform_core.material.units import Factor, Unit, convert, find_factor, require_same_output_unit

GOLDEN = Path(__file__).parent / "golden" / "phase04_refusals.golden.json"
GUARDS = import_module("platform_core.migrations.0040_phase04_db_guards")
D = Decimal


def refused(fn: Any, reason: str) -> AleekhanError:
    """The call is refused with ``reason`` and the stable top-level code the catalogue maps it to."""
    with pytest.raises(AleekhanError) as exc:
        fn()
    assert str(exc.value.code) == str(phase04_refusals.REASON_CODE[R4(reason)]), exc.value.code
    assert reason in [e.code for e in exc.value.errors], exc.value.errors
    return exc.value


# ------------------------------------------------------------------------------------------ BOM-02
def test_bom02_hand_computed_multilevel_example() -> None:
    """Synthetic shoe-like tree, computed by hand:

    PRODUCT (1)
      +- UPPER  assembly, 1 per product
      |    +- VAMP part, 2 per upper   line L1: leather A 0.50 ft2, waste 10 %
      |    +- TAB  part, 4 per upper   line L2: leather A 0.05 ft2, waste 10 %
      +- SOLE   part, 1 per product    line L3: rubber B 1 piece,   waste 0
      line L4 on PRODUCT itself:        thread C 3 m, waste 0.2

    leather A net  = 1x2x0.50 + 1x4x0.05 = 1.00 + 0.20 = 1.20 ft2; gross = 1.20 x 1.1 = 1.32
    rubber B net   = 1 piece; thread C net = 3 m, gross = 3.6
    for 10 products everything x 10. Each line counts once (no double count through the UPPER level)."""
    nodes = [
        NodeIn("P", None, D(1)),
        NodeIn("UPPER", "P", D(1)),
        NodeIn("VAMP", "UPPER", D(2)),
        NodeIn("TAB", "UPPER", D(4)),
        NodeIn("SOLE", "P", D(1)),
    ]
    lines = [
        LineIn("L1", "VAMP", "A", "black", None, "FT2", D("0.50"), D("0.10")),
        LineIn("L2", "TAB", "A", "black", None, "FT2", D("0.05"), D("0.10")),
        LineIn("L3", "SOLE", "B", None, None, "PC", D(1), D(0)),
        LineIn("L4", "P", "C", None, None, "M", D(3), D("0.2")),
    ]
    rows = {r.material_key: r for r in aggregate(nodes, lines)}
    assert (rows["A"].net_total, rows["A"].gross_total, rows["A"].line_count) == (D("1.20"), D("1.320"), 2)
    assert (rows["B"].net_total, rows["B"].gross_total) == (D(1), D(1))
    assert (rows["C"].net_total, rows["C"].gross_total) == (D(3), D("3.6"))
    ten = {r.material_key: r.as_dict() for r in aggregate(nodes, lines, multiplier=D(10))}
    assert (ten["A"]["net_total"], ten["A"]["gross_total"]) == ("12", "13.2")
    assert ten["C"]["gross_total"] == "36"


def test_bom02_colours_and_units_are_never_added_together() -> None:
    nodes = [NodeIn("P", None, D(1))]
    lines = [
        LineIn("a", "P", "A", "black", None, "FT2", D(1), D(0)),
        LineIn("b", "P", "A", "brown", None, "FT2", D(1), D(0)),
        LineIn("c", "P", "A", "black", None, "KG", D(1), D(0)),
    ]
    assert len(aggregate(nodes, lines)) == 3


def test_bom02_unknown_values_block_the_aggregate_and_name_the_lines() -> None:
    nodes = [NodeIn("P", None, D(1))]
    lines = [
        LineIn("x", "P", None, None, None, "FT2", D(1), D(0)),
        LineIn("y", "P", "A", None, None, "FT2", None, D(0)),
        LineIn("z", "P", "A", None, None, "FT2", D(1), None),
    ]
    with pytest.raises(BomIncomplete) as exc:
        aggregate(nodes, lines)
    assert sorted(exc.value.problems) == [
        ("x", "BOM_LINE_UNRESOLVED"),
        ("y", "BOM_QUANTITY_UNKNOWN"),
        ("z", "WASTE_SOURCE_UNKNOWN"),
    ]
    # 0 is a real value, not unknown
    assert aggregate(nodes, [LineIn("w", "P", "A", None, None, "FT2", D(0), D(0))])[0].net_total == 0


@pytest.mark.parametrize(
    "nodes",
    [
        [NodeIn("P", None, D(1)), NodeIn("Q", None, D(1))],  # two roots
        [NodeIn("P", None, D(1)), NodeIn("A", "MISSING", D(1))],  # missing parent
        [NodeIn("P", None, D(1)), NodeIn("A", "B", D(1)), NodeIn("B", "A", D(1))],  # cycle
        [NodeIn("P", None, D(1)), NodeIn("A", "P", D(0))],  # non-positive quantity
        [NodeIn("P", None, D(2))],  # root is one output unit
    ],
)
def test_bom_tree_invalid(nodes: list[NodeIn]) -> None:
    with pytest.raises(BomTreeInvalid):
        path_quantities(nodes)


def _random_tree(rng: random.Random, n: int) -> list[NodeIn]:
    nodes = [NodeIn(0, None, D(1))]
    for i in range(1, n):
        nodes.append(NodeIn(i, rng.randrange(i), D(rng.randint(1, 5)) / D(rng.choice([1, 2, 4]))))
    return nodes


@given(st.integers(min_value=1, max_value=40), st.integers(min_value=0, max_value=60), st.randoms())
@settings(max_examples=150, deadline=None)
def test_bom02_property_aggregate_equals_the_occurrence_walk(n: int, m: int, rng: random.Random) -> None:
    nodes = _random_tree(rng, n)
    lines = [
        LineIn(
            f"l{j}",
            rng.randrange(n),
            rng.choice("ABC"),
            None,
            None,
            "U",
            D(rng.randint(0, 999)) / D(100),
            D(rng.randint(0, 30)) / D(100),
        )
        for j in range(m)
    ]
    reference = expand_occurrences(nodes, lines)
    assert set(reference) == {ln.id for ln in lines}  # every line visited, once
    expected: dict[str, D] = {}
    for ln in lines:
        expected[str(ln.material_key)] = expected.get(str(ln.material_key), D(0)) + reference[ln.id]
    got = {r.material_key: r.net_total for r in aggregate(nodes, lines)}
    assert got == {k: v for k, v in expected.items()}
    assert sum(r.line_count for r in aggregate(nodes, lines)) == m


# ------------------------------------------------------------------------------------------ OPC graph
def _closure_has_cycle(nodes: list[int], edges: list[tuple[int, int]]) -> bool:
    """Reference: Floyd-Warshall transitive closure; a cycle iff some node reaches itself."""
    idx = {v: i for i, v in enumerate(nodes)}
    n = len(nodes)
    reach = [[False] * n for _ in range(n)]
    for a, b in edges:
        reach[idx[a]][idx[b]] = True
    for k in range(n):
        for i in range(n):
            if reach[i][k]:
                for j in range(n):
                    if reach[k][j]:
                        reach[i][j] = True
    return any(reach[i][i] for i in range(n))


_graphs = st.integers(min_value=1, max_value=12).flatmap(
    lambda n: st.tuples(
        st.just(list(range(n))),
        st.lists(st.tuples(st.integers(0, n - 1), st.integers(0, n - 1)), max_size=3 * n),
    )
)


@given(_graphs)
@settings(max_examples=400, deadline=None)
def test_opc_cycle_property_matches_the_closure_reference(g: tuple[list[int], list[tuple[int, int]]]) -> None:
    nodes, edges = g
    expected = _closure_has_cycle(nodes, edges)
    cycle = opc_graph.find_cycle(nodes, edges)
    assert (cycle is not None) is expected
    if cycle is not None:
        assert cycle[0] == cycle[-1]
        assert all((a, b) in set(edges) for a, b in itertools.pairwise(cycle))
        with pytest.raises(ValueError):
            opc_graph.topological_levels(nodes, edges)
    else:
        levels = opc_graph.topological_levels(nodes, edges)
        level_of = {v: i for i, lv in enumerate(levels) for v in lv}
        assert sorted(level_of) == sorted(nodes)
        assert all(level_of[a] < level_of[b] for a, b in edges)


@given(_graphs, st.integers(0, 11), st.integers(0, 11))
@settings(max_examples=200, deadline=None)
def test_would_close_cycle_equals_adding_the_edge(
    g: tuple[list[int], list[tuple[int, int]]], a: int, b: int
) -> None:
    nodes, edges = g
    if a >= len(nodes) or b >= len(nodes) or opc_graph.has_cycle(nodes, edges):
        return
    assert opc_graph.would_close_cycle(nodes, edges, (a, b)) is _closure_has_cycle(nodes, [*edges, (a, b)])


def test_parallel_operations_share_a_level() -> None:
    levels = opc_graph.topological_levels(
        ["cut", "skive", "print", "stitch"],
        [
            ("cut", "skive"),
            ("cut", "print"),
            ("skive", "stitch"),
            ("print", "stitch"),
        ],
    )
    assert levels == [["cut"], ["print", "skive"], ["stitch"]]
    assert opc_graph.find_cycle(["a"], [("a", "a")]) == ["a", "a"]
    with pytest.raises(ValueError):
        opc_graph.find_cycle(["a"], [("a", "b")])


# ------------------------------------------------------------------------------------------ units
PIECE, PAIR = Unit("PIECE", "COUNT"), Unit("PAIR", "COUNT")
FT2, KG = Unit("FT2", "AREA"), Unit("KG", "WEIGHT")


def test_tc17_two_pieces_are_never_two_pairs() -> None:
    refused(lambda: convert(D(2), PIECE, PAIR, []), "UOM_CONVERSION_NOT_APPROVED")
    refused(lambda: require_same_output_unit("PAIR", "PIECE"), "OUTPUT_UNIT_MISMATCH")
    require_same_output_unit("PAIR", "PAIR")
    approved = [Factor("PAIR", "PIECE", D(2))]
    assert convert(D(3), PAIR, PIECE, approved) == D(6)
    # no inverse is derived: PIECE -> PAIR still needs its own approved row
    refused(lambda: convert(D(2), PIECE, PAIR, approved), "UOM_CONVERSION_NOT_APPROVED")
    assert convert(D(7), PIECE, PIECE, []) == D(7)


def test_cross_group_needs_a_material_specific_factor() -> None:
    mat = uuid.uuid4()
    generic = [Factor("KG", "FT2", D("12.5"))]
    assert find_factor(KG, FT2, generic) is None  # a generic cross-group row never applies
    own = [*generic, Factor("KG", "FT2", D("11"), mat)]
    assert convert(D(2), KG, FT2, own, material_id=mat) == D(22)
    refused(
        lambda: convert(D(2), KG, FT2, own, material_id=uuid.uuid4()),
        "UOM_CONVERSION_NOT_APPROVED",
    )
    # no chain: KG -> FT2 -> M2 is not composed
    assert (
        find_factor(KG, Unit("M2", "AREA"), [*own, Factor("FT2", "M2", D("0.0929"))], material_id=mat) is None
    )


def test_quantities_are_never_floats() -> None:
    refused(lambda: decimal_text(1.5, field="q"), "QUANTITY_FORMAT")
    refused(lambda: decimal_text(True, field="q"), "QUANTITY_FORMAT")
    assert decimal_text("1.250", field="q") == D("1.25")
    assert decimal_text(None, field="q") is None
    assert decimal_text(0, field="q") == 0
    refused(lambda: decimal_text(0, field="q", positive=True), "QUANTITY_FORMAT")


# ------------------------------------------------------------------------------------------ aliases
def test_fold_normalises_persian_arabic_spacing_digits_and_case() -> None:
    assert fold("نيم حلقه ۹ ميل") == fold("نیم  حلقه 9 میل")
    assert fold("Nim  Halghe ۹mil") == fold("nim halghe 9mil")
    assert fold("سر\u200cزیپ") == fold("سر زیپ")
    assert fold("نیم حلقه") != fold("nim halghe")  # no transliteration guessed
    assert classify_item_row({"SYN-1": "ماده يک"}, "SYN-1", "ماده یک") == UNCHANGED
    assert classify_item_row({"SYN-1": "ماده یک"}, "SYN-1", "ماده دو") == NAME_CONFLICT
    assert classify_item_row({}, "SYN-2", "ماده دو") == NEW


# ------------------------------------------------------------------------------------------ time
T0 = dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.UTC)


def _obs(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "start_utc": T0,
        "end_utc": T0 + dt.timedelta(minutes=10),
        "quantity_input": "10",
        "quantity_good": "8",
        "quantity_scrap": "2",
        "person_active_seconds": ["480", "300"],
        "machine_busy_seconds": "360",
    }
    base.update(over)
    return base


def test_time02_five_durations_stay_separate_and_never_sum() -> None:
    v = validate_observation("REPETITIVE_UNIT", _obs())
    d = observation_durations(v)
    assert set(d) == set(DURATIONS) and len(DURATIONS) == 5
    assert d["person_min_per_unit"] == D(780) / D(60) / D(8)  # TC03: two persons add up to person-seconds
    assert d["machine_min_per_unit"] == D(6) / D(8)
    assert d["setup_person_min_per_batch"] is None and d["wait_calendar_min"] is None
    setup = observation_durations(validate_observation("SETUP", _obs(person_active_seconds=["600"])))
    assert setup["setup_person_min_per_batch"] == D(10) and setup["person_min_per_unit"] is None
    wait = observation_durations(
        validate_observation("WAIT", _obs(person_active_seconds=[], machine_busy_seconds=None))
    )
    assert wait["wait_calendar_min"] == D(10) and wait["person_min_per_unit"] is None
    assert "total" not in str(sorted(d))  # no summed field exists


def test_observation_validation_refusals() -> None:
    refused(lambda: validate_observation("WAIT", _obs()), "WAIT_HAS_PERSONS")
    refused(lambda: validate_observation("MANUAL", _obs(end_utc=T0)), "OBSERVATION_INVALID_INTERVAL")
    refused(
        lambda: validate_observation("MANUAL", _obs(person_active_seconds=["601"])),
        "OBSERVATION_INVALID_INTERVAL",
    )
    refused(
        lambda: validate_observation("MANUAL", _obs(quantity_good="9")),
        "OBSERVATION_QUANTITY_INCONSISTENT",
    )
    refused(lambda: validate_observation("GUESS", _obs()), "INVALID")


def test_statistics_report_median_and_range_without_a_verdict() -> None:
    assert median([D(3), D(1), D(2)]) == D(2)
    assert median([D(4), D(1), D(2), D(3)]) == D("2.5")
    s = statistics(
        [{"person_min_per_unit": D(1)}, {"person_min_per_unit": D(3)}, {"person_min_per_unit": None}]
    )
    assert s["person_min_per_unit"] == {
        "count": 2,
        "median": "2.0000",
        "min": "1.0000",
        "max": "3.0000",
        "range": "2.0000",
    }
    assert s["wait_calendar_min"]["count"] == 0 and s["wait_calendar_min"]["median"] is None


# ------------------------------------------------------------------------------------------ release
def test_gate_a_release_shows_only_published_time_values() -> None:
    entries = [
        TimeEntry("op1", None, None, False),  # no standard: allowed, shown as NO_APPROVED_STANDARD
        TimeEntry("op2", "s2", "PUBLISHED", True),
        TimeEntry("op3", "s3", "APPROVED", True),
        TimeEntry("op4", "s4", "DRAFT", True),
    ]
    assert time_entry_problems(entries) == [
        ("op3", "TIME_VALUE_NOT_PUBLISHED"),
        ("op4", "TIME_VALUE_NOT_PUBLISHED"),
    ]
    assert entries[0].as_dict()["status"] == "NO_APPROVED_STANDARD"


# ------------------------------------------------------------------------------------------ reconciliation
def test_bom_dxf_comparator_dec077_a() -> None:
    parts = [
        reconciliation.BomPart("n1", "رویه", 2, 1),
        reconciliation.BomPart("n2", "زبانه", 1, 1),
    ]
    pieces = [reconciliation.DxfPiece("p1", "رويه"), reconciliation.DxfPiece("p2", "زبانه")]
    assert reconciliation.reconcile(parts, pieces).verdict == reconciliation.MATCH
    bad = reconciliation.reconcile(
        [*parts, reconciliation.BomPart("n3", "پاشنه", 1, 0)],
        [*pieces, reconciliation.DxfPiece("p3", "آستر")],
    )
    codes = sorted(d.code for d in bad.discrepancies)
    assert bad.verdict == reconciliation.MISMATCH
    assert codes == ["CUT_PART_WITHOUT_APPROVED_DIE", "DXF_PIECE_NOT_IN_BOM", "PART_NOT_IN_DXF"]
    count = reconciliation.reconcile(parts, pieces[:1])
    assert "PIECE_COUNT_MISMATCH" in {d.code for d in count.discrepancies}


# ------------------------------------------------------------------------------------------ hashing
def test_content_hash_is_canonical() -> None:
    assert sha256_of({"b": 1, "a": D("1.5")}) == sha256_of({"a": D("1.5"), "b": 1})
    assert canonical_json({"a": "خ"}) == '{"a":"خ"}'


# ------------------------------------------------------------------------------------------ machines
def test_engine_machines_equal_the_0040_db_guard_edges() -> None:
    assert dict(phase04_machines.EDGES4) == dict(GUARDS.LIFECYCLES)


# ------------------------------------------------------------------------------------------ refusals
def _catalogue() -> dict[str, Any]:
    return {
        r.value: {
            "code": str(phase04_refusals.REASON_CODE[r]),
            "decision": phase04_refusals.REASON_DECISION.get(r),
        }
        for r in R4
    }


def test_refusal_catalogue_matches_golden() -> None:
    assert json.loads(GOLDEN.read_text(encoding="utf-8"))["refusals"] == _catalogue()


def test_closed_rules_are_rule_not_approved_with_their_decision() -> None:
    for reason, dec in (
        (R4.TEMPLATE_APPROVAL_CLOSED, "DEC-010"),
        (R4.TIME_METHOD_NOT_APPROVED, "DEC-011"),
        (R4.WASTE_RULE_NOT_APPROVED, "DEC-031"),
        (R4.BOM_IMPORT_MAPPING_NOT_APPROVED, "DEC-031"),
        (R4.RECONCILIATION_RULE_NOT_DECIDED, "DEC-077"),
    ):
        exc = phase04_refusals.error(reason)
        assert isinstance(exc, RuleNotApproved) and dec in str(exc.decision_id), reason
