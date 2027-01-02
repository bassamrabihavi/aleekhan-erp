"""PHASE_07 / 07.3 part A - unit tests of the pure production engine (no database): the worked examples and
every refusal row of ``PHASE_07_DISCOVERY.md`` sections 7 and 8, the reviewer's case REV-0915 and REV-0916 /
0918 / 0920. Every operation, part, quantity, person, device and date is SYNTHETIC."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from collections.abc import Callable, Mapping
from dataclasses import replace
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import Any

import pytest
import yaml

from platform_core.engine.errors import AleekhanError, ErrorCode
from platform_core.production import machines, offline, start, status
from platform_core.production.book import (
    MOVES,
    REVERSIBLE,
    Bucket,
    Kind,
    Line,
    OrderBook,
    Outcome,
    ReworkState,
    Source,
    SourceKind,
    pieces,
)
from platform_core.production.calibration import Calibration, CalibrationState, calibration_state
from platform_core.production.locks import BATCH_TABLE, ORDER_TABLE, lock_order
from platform_core.production.policy import (
    APPROVED,
    IN_FORCE,
    NOTHING_DECIDED,
    PROVISIONAL,
    RECOMMENDED,
    Policy,
)
from platform_core.production.refusals import (
    ENGINE_ONLY,
    GATE_REASON,
    LATE_STOP,
    OWN_LINE,
    R7,
    REASON_CODE,
    SEND_BACK,
    SUPERVISOR,
    VOID_STOP,
    refuse,
)
from platform_core.production.route import (
    Decision,
    NodeFacts,
    OpFacts,
    RefusedChoice,
    RouteFacts,
    UnitKind,
    Warning7,
    build_route,
    check_release,
)
from platform_core.production.status import BatchState, OrderState

from . import openapi_contract as oc
from .phase07_world import check_ledger

GOLDEN = Path(__file__).parent / "golden" / "phase07_refusals.golden.json"
PART = yaml.safe_load((oc.REPO_ROOT / "docs/api/planned/phase-07.yaml").read_text(encoding="utf-8"))
SCHEMAS = PART["components"]["schemas"]
GOOD, UNDECIDED, HELD = Bucket.GOOD, Source.UNDECIDED, Source.HELD


def refused(fn: Callable[[], Any], reason: R7) -> AleekhanError:
    with pytest.raises(AleekhanError) as exc:
        fn()
    assert exc.value.errors[0].code == reason.value, exc.value.errors
    assert str(exc.value.code) == str(REASON_CODE[reason])
    return exc.value


# ------------------------------------------------------------------------------------------- small routes
def nodes(**parts: int | tuple[int, str]) -> tuple[NodeFacts, ...]:
    out = [NodeFacts("root", None, Decimal(1))]
    for name, given in parts.items():
        q, parent = given if isinstance(given, tuple) else (given, "root")
        out.append(NodeFacts(name, parent, Decimal(q)))
    return tuple(out)


def route(spec: Mapping[str, tuple[str | None, str]], parts: tuple[NodeFacts, ...] = ()) -> RouteFacts:
    """``{"asm": (part, "body handle")}``; an operation whose name starts with ``gate`` is a quality gate."""
    ops = tuple(OpFacts(o, node=part, gate=o.startswith("gate")) for o, (part, _) in spec.items())
    deps = tuple((p, o) for o, (_, preds) in spec.items() for p in preds.split())
    return RouteFacts(ops, deps, parts)


BAG = route(
    {
        "body": ("body", ""),
        "handle": ("handle", ""),
        "asm": (None, "body handle"),
        "gate": (None, "asm"),
        "pack": (None, "gate"),
    },
    nodes(body=1, handle=2),
)
CHAIN = route({"cut": (None, ""), "mid": (None, "cut"), "gate": (None, "mid"), "pack": (None, "gate")})
# one body, painted and stamped in any order, then built into the bag
SHARED = route(
    {
        "cut": ("body", ""),
        "paint": ("body", "cut"),
        "stamp": ("body", "cut"),
        "asm": (None, "paint stamp"),
        "gate": (None, "asm"),
    },
    nodes(body=1),
)


class Floor:
    """A book with one batch and short commands."""

    def __init__(self, facts: RouteFacts, planned: int = 10, policy: Policy = RECOMMENDED) -> None:
        self.book, self.n = OrderBook(planned, policy, check_release(facts, uom="PIECE").pairs), 0
        self.b = self.book.create_batch(planned, facts)

    def key(self) -> str:
        self.n += 1
        return f"key-{self.n}"

    @property
    def batch(self) -> Any:
        return self.book.batches[self.b]

    def out(self, op: str, qty: int, batch: int | None = None) -> int:
        return self.book.output(self.b if batch is None else batch, op, qty, key=self.key())

    def scrap(self, op: str, qty: int = 1, **more: Any) -> int:
        return self.book.scrap(self.b, op, qty, key=self.key(), **more)

    def to_gate(self, *ops: tuple[str, int], gate: str = "gate") -> int:
        for op, q in ops:
            self.out(op, q)
        return self.book.submit(self.b, gate, ops[-1][1], key=self.key())

    def decide(self, sub: int, *lines: tuple[Outcome, int] | tuple[Outcome, int, Source]) -> str:
        d = f"decision-{self.key()}"
        self.book.apply_disposition(
            sub, d, [Line(x[0], x[2] if len(x) > 2 else UNDECIDED, x[1]) for x in lines]
        )
        return d

    def again(self, entry: int, qty: int = 1) -> int:
        q = self.book.request_replacement([entry], qty, requested_by="syn-a", key=self.key())
        self.book.decide_replacement(q, True, decided_by="syn-b")
        return q

    def undo(self, entry: int) -> int:
        return self.book.reverse_entry(entry, key=self.key())

    def released(self, qty: int = 10) -> tuple[int, str]:
        """CHAIN up to a release of ``qty`` units at the final gate."""
        sub = self.to_gate(("cut", qty), ("mid", qty))
        return sub, self.decide(sub, (Outcome.RELEASED, qty))

    def receive(self, rid: str, sub: int, d: str, qty: int) -> None:
        self.book.receive(rid, self.b, sub, d, "syn-release", qty)


# ------------------------------------------------------------------------------------------- refusals, policy
def test_refusal_reasons_are_golden_and_equal_the_contract() -> None:
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert golden["reasons"] == {r.value: str(REASON_CODE[r]) for r in sorted(R7, key=lambda x: x.value)}
    assert golden["gates"] == {d: r.value for d, r in sorted(GATE_REASON.items())}
    contract = PART["x-aleekhan-conventions"]["planned_phase07"]["refusal_reasons"]
    assert contract == {r.value: str(REASON_CODE[r]) for r in R7 if r not in ENGINE_ONLY}


def test_nothing_is_decided_by_default_and_unbuilt_options_are_refused() -> None:
    f = Floor(CHAIN, policy=NOTHING_DECIDED)
    e = f.out("cut", 2)  # output needs no decision
    exc = refused(lambda: f.scrap("cut"), R7.SCRAP_RULE_NOT_APPROVED)
    assert exc.code == ErrorCode.RULE_NOT_APPROVED and exc.decision_id == "DEC-115"
    refused(lambda: f.undo(e), R7.REVERSAL_RULE_NOT_APPROVED)
    refused(lambda: Policy({"DEC-116": "b"}).require("DEC-116"), R7.START_RULE_NOT_APPROVED)
    refused(lambda: NOTHING_DECIDED.require("DEC-113"), R7.CREDIT_RULE_NOT_APPROVED)
    assert refused(lambda: NOTHING_DECIDED.require("DEC-018"), R7.OFFLINE_RULE_NOT_APPROVED).decision_id == (
        "DEC-018"
    )
    assert dict(APPROVED.options) == dict.fromkeys(
        [f"DEC-{n}" for n in ("113", "114", "115", "116", "117", "119", "121", "122", "124", "018")], "a"
    ) | {"DEC-120": "c", "DEC-160": "a", "DEC-161": "a", "DEC-164": "a"}
    assert (SEND_BACK, LATE_STOP, OWN_LINE) == ("DEC-158", "DEC-159", "DEC-160")
    assert (SUPERVISOR, VOID_STOP) == ("DEC-161", "DEC-164")
    assert dict(PROVISIONAL) == {SEND_BACK: "a", LATE_STOP: "a"}
    assert dict(IN_FORCE.options) == dict(APPROVED.options) | dict(PROVISIONAL)
    for item, why, number in (
        (OWN_LINE, R7.OWN_LINE_RULE_NOT_APPROVED, "DEC-160"),
        (SUPERVISOR, R7.SUPERVISOR_RULE_NOT_APPROVED, "DEC-161"),
        (VOID_STOP, R7.VOID_STOP_RULE_NOT_APPROVED, "DEC-164"),
        (SEND_BACK, R7.SEND_BACK_RULE_NOT_APPROVED, "DEC-158"),
        (LATE_STOP, R7.LATE_STOP_RULE_NOT_APPROVED, "DEC-159"),
    ):
        exc = refused(partial(NOTHING_DECIDED.require, item), why)
        assert (exc.code, exc.decision_id) == (ErrorCode.RULE_NOT_APPROVED, number)
    assert dict(RECOMMENDED.options) == dict(IN_FORCE.options)  # REV-0983: equal to the register
    g = Floor(CHAIN, policy=APPROVED)
    g.undo(g.out("cut", 2))  # DEC-117 (a): the engine reverses; who and until when is checked by the service
    for item, reason in GATE_REASON.items():  # every gate tells which decision is missing
        assert refused(partial(NOTHING_DECIDED.require, item), reason).decision_id == item


@pytest.mark.parametrize("bad", [0, -1, True, 1.0, "3"])
def test_quantities_are_whole_pieces(bad: Any) -> None:
    refused(lambda: pieces(bad), R7.QUANTITY_NOT_INTEGER)
    refused(lambda: Floor(CHAIN).out("cut", bad), R7.QUANTITY_NOT_INTEGER)


# ------------------------------------------------------------------------------------------- route
def test_multipliers_and_edges_implied_by_a_longer_path() -> None:
    r = build_route(BAG)
    assert dict(r.m) == {"body": 1, "handle": 2, "asm": 1, "gate": 1, "pack": 1}
    assert (r.final, r.last) == ("gate", "pack") and not r.sections
    extra = replace(BAG, deps=(*BAG.deps, ("body", "pack"), ("asm", "pack")))
    assert build_route(extra).pred == r.pred


def test_setup_is_no_counted_step_and_wait_is() -> None:
    f = route({"cut": (None, ""), "x": (None, "cut"), "gate": (None, "x")})
    setup = replace(f, ops=tuple(replace(o, kind="SETUP") if o.id == "x" else o for o in f.ops))
    wait = replace(f, ops=tuple(replace(o, kind="WAIT") if o.id == "x" else o for o in f.ops))
    assert build_route(setup).pred["gate"] == ("cut",)
    assert build_route(wait).pred["gate"] == ("x",)


def test_optional_and_alternative_operations() -> None:
    f = route(
        {"cut": (None, ""), "a": (None, "cut"), "b": (None, "cut"), "o": (None, "a b"), "gate": (None, "o")}
    )
    kinds = {"a": {"group": "g"}, "b": {"group": "g"}, "o": {"optional": True}}
    f = replace(f, ops=tuple(replace(o, **kinds.get(str(o.id), {})) for o in f.ops))  # type: ignore[arg-type]
    refused(lambda: build_route(f), R7.ALTERNATIVE_NOT_CHOSEN)
    pick: dict[Any, Decision] = {"a": Decision.EXECUTE, "o": Decision.SKIP}
    assert build_route(f, pick).order == ("cut", "a", "gate")
    both: dict[Any, Decision] = {"a": Decision.EXECUTE, "b": Decision.EXECUTE}
    refused(lambda: build_route(f, both), R7.ALTERNATIVE_NOT_CHOSEN)
    refused(lambda: build_route(f, {"cut": Decision.SKIP}), R7.OPERATION_NOT_OPTIONAL)
    assert check_release(f, uom="PIECE").multipliers["b"] == 1  # every alternative is looked at

    book = OrderBook(4, RECOMMENDED)
    b = book.create_batch(4, f, {"a": Decision.EXECUTE})
    book.output(b, "cut", 4, key=1)
    book.decide_route(b, "b", Decision.EXECUTE)  # the choice moves, nothing was done at a or b
    book.output(b, "b", 1, key=2)
    refused(lambda: book.decide_route(b, "a", Decision.EXECUTE), R7.STATE_NOT_ALLOWED)
    book.decide_route(b, "o", Decision.SKIP)
    assert book.batches[b].route.pred["gate"] == ("b",)


@pytest.mark.parametrize(
    ("facts", "reason"),
    [
        (route({"cut": (None, ""), "pack": (None, "cut")}), R7.FINAL_GATE_UNCLEAR),  # no gate
        (route({"c": (None, ""), "gate1": (None, "c"), "gate2": (None, "c"), "p": (None, "gate1 gate2")}),
         R7.FINAL_GATE_UNCLEAR),  # two last gates
        (route({"c": (None, ""), "gate": (None, "c"), "x": (None, "c")}),
         R7.FINAL_GATE_UNCLEAR),  # x comes after no gate
        (route({"c": ("h", ""), "gate": ("h", "c")}, nodes(h=2)), R7.FINAL_GATE_UNCLEAR),  # counts pieces
        (route({"c": (None, ""), "gate": (None, "c"), "pack": (None, "gate"), "tag": (None, "gate")}),
         R7.LAST_OPERATION_UNCLEAR),
        (route({"p": ("p", ""), "c": ("c", "p"), "gate": (None, "c")}, nodes(p=2, c=3)),
         R7.PART_RATIO_NOT_WHOLE),
        (route({"h": ("h", ""), "asm": ("root", "h"), "polish": ("h", "asm"), "gate": (None, "polish")},
               nodes(h=2)), R7.OPERATION_ON_BUILT_IN_PART),
        (route({"h": ("h", ""), "x": (None, "h"), "polish": ("h", "x"), "gate": (None, "polish")},
               nodes(h=2)), R7.OPERATION_ON_BUILT_IN_PART),
        (route({"a": (None, ""), "b": (None, ""), "gate": (None, "a b")}), R7.OPERATION_UNIT_UNCLEAR),
        (route({"c": (None, ""), "a": (None, "c"), "b": (None, "c"), "d": (None, "b"), "e": (None, "b"),
                "gate": (None, "a d e")}), R7.SHARED_UNIT_ROUTE_NOT_SUPPORTED),  # a branch forks again
        (route({"c": (None, ""), "gate1": (None, "c"), "b": (None, "c"), "gate": (None, "gate1 b")}),
         R7.SHARED_UNIT_ROUTE_NOT_SUPPORTED),  # a gate inside a section
        (route({"c": ("h", ""), "asm": (None, "c"), "p": ("h", "c"), "gate": (None, "asm p")}, nodes(h=2)),
         R7.SHARED_UNIT_ROUTE_NOT_SUPPORTED),  # painting handles that may already be sewn on
    ],
)  # fmt: skip
def test_routes_that_cannot_be_counted_are_refused_with_the_operation(facts: RouteFacts, reason: R7) -> None:
    exc = refused(lambda: check_release(facts, uom="PIECE"), reason)
    assert exc.errors[0].field.startswith("operation:")


@pytest.mark.parametrize(
    ("facts", "parallel"),
    [
        # does x put body and lining together, or treat both?
        (route({"b": ("b", ""), "l": ("l", ""), "x": (None, "b l"), "b2": ("b", "x"), "l2": ("l", "x"),
                "gate": (None, "b2 l2")}, nodes(b=1, l=1)), {"b2", "l2"}),
        # two preparations of what?
        (route({"k": (None, ""), "k1": (None, "k"), "k2": (None, "k"), "b": ("b", "k1 k2"),
                "gate": (None, "b")}, nodes(b=1)), {"k1", "k2"}),
        # which material does x take out of the kit?
        (route({"k": (None, ""), "x": (None, "k"), "b": ("b", "k"), "gate": (None, "x b")}, nodes(b=1)),
         {"x", "b"}),
        (route({"s": ("s", ""), "a": (None, "s"), "b": (None, "s"), "gate": (None, "a b")}, nodes(s=1)),
         {"a", "b"}),
    ],
)  # fmt: skip
def test_what_is_not_stated_counts_as_one_unit_and_is_named(facts: RouteFacts, parallel: set[str]) -> None:
    found = check_release(facts, uom="PIECE")
    assert len(found.sections) == 1
    assert set(dict(found.warnings)[Warning7.COUNTED_AS_ONE_UNIT]) == parallel


def test_part_quantities_at_release() -> None:
    f = replace(BAG, nodes=(*nodes(body=1), NodeFacts("handle", "root", Decimal("1.5"))))
    refused(lambda: check_release(f, uom="PIECE"), R7.NODE_QUANTITY_NOT_COUNTABLE)
    cut = replace(BAG, nodes=(*nodes(body=1), NodeFacts("handle", "root", Decimal(2), Decimal(3))))
    refused(lambda: check_release(cut, uom="PIECE"), R7.CUT_QTY_MISMATCH)
    refused(lambda: build_route(replace(CHAIN, deps=(*CHAIN.deps, ("mid", "cut")))), R7.INVALID)  # a cycle


def test_release_warnings() -> None:
    assert check_release(BAG, uom="PIECE").warnings == ()
    assert check_release(BAG, uom="PAIR").warnings == ((Warning7.LEFT_RIGHT_NOT_SEPARATE, ("handle",)),)
    assert check_release(CHAIN, uom="PIECE").warnings == ((Warning7.OPERATION_WITHOUT_PART, ("cut",)),)


def test_different_parts_from_one_strip_are_no_shared_unit() -> None:
    f = route(
        {
            "strip": (None, ""),
            "body": ("b", "strip"),
            "handle": ("h", "strip"),
            "gate": (None, "body handle"),
        },
        nodes(b=1, h=2),
    )
    assert build_route(f).sections == ()
    x = Floor(f)
    x.out("strip", 10)
    x.scrap("body")
    x.scrap("handle")  # pieces of two different strips
    x.out("body", 9)
    x.out("handle", 19)
    assert x.batch.attainable == 9


# -------------------------------------------------------------------------------- REV-0931, 0932: kits
KIT = route(
    {"prep": (None, ""), "body": ("b", "prep"), "lining": ("l", "prep"), "asm": (None, "body lining"),
     "gate": (None, "asm"), "pack": (None, "gate")},
    nodes(b=1, l=1),
)  # fmt: skip


def test_rev_0932_body_and_lining_of_one_kit_are_different_units() -> None:
    """The reviewer's case: 10 kits, one body and one lining spoiled: 9 bags, not 8."""
    found = check_release(KIT, uom="PIECE")
    assert found.sections == () and found.units["prep"] == UnitKind.KIT
    assert found.units["asm"] == found.units["pack"] == UnitKind.PRODUCT
    assert (Warning7.OPERATION_WITHOUT_PART, ("prep",)) in found.warnings
    f = Floor(KIT)
    f.out("prep", 10)
    f.scrap("body")
    f.scrap("lining")
    f.out("body", 9)
    f.out("lining", 9)
    assert f.batch.attainable == 9
    f.decide(f.to_gate(("asm", 9)), (Outcome.RELEASED, 9))
    f.out("pack", 9)
    assert f.batch.finished == 9
    f = Floor(KIT)
    f.scrap("prep")  # a spoiled kit is one bag less on both branches
    f.out("prep", 9)
    refused(lambda: f.out("lining", 10), R7.OUTPUT_EXCEEDS_INPUT)


def test_rev_0931_several_pieces_out_of_one_kit() -> None:
    f = route(
        {"prep": (None, ""), "body": ("b", "prep"), "handle": ("h", "prep"), "asm": (None, "body handle"),
         "gate": (None, "asm")},
        nodes(b=1, h=2),
    )  # fmt: skip
    x = Floor(f)
    x.out("prep", 10)
    x.out("body", 10)
    x.out("handle", 19)
    x.scrap("handle")
    assert x.batch.attainable == 9
    named = replace(f, ops=tuple(replace(o, node="root") if o.id == "prep" else o for o in f.ops))
    exc = refused(lambda: check_release(named, uom="PIECE"), R7.OPERATION_ON_BUILT_IN_PART)
    assert "it names no part" in exc.detail  # says what engineering must correct


def test_waiting_steps_without_a_part_wait_with_the_part_before_them() -> None:
    f = route(
        {"prep": (None, ""), "body": ("b", "prep"), "dry1": (None, "body"), "handle": ("h", "prep"),
         "dry2": (None, "handle"), "asm": (None, "dry1 dry2"), "gate": (None, "asm")},
        nodes(b=1, h=2),
    )  # fmt: skip
    f = replace(f, ops=tuple(replace(o, kind="WAIT") if str(o.id).startswith("dry") else o for o in f.ops))
    found = check_release(f, uom="PIECE")
    assert (found.multipliers["dry1"], found.multipliers["dry2"]) == (1, 2)
    assert found.units["dry1"] == found.units["dry2"] == UnitKind.PART and found.sections == ()


def test_a_box_used_at_packing_makes_no_kit_of_the_route_before_it() -> None:
    f = route(
        {"cut": (None, ""), "paint": (None, "cut"), "stamp": (None, "cut"), "asm": (None, "paint stamp"),
         "gate": (None, "asm"), "box": ("box", "gate")},
        nodes(box=1),
    )  # fmt: skip
    found = check_release(f, uom="PIECE")
    assert set(found.units.values()) == {UnitKind.PRODUCT} and len(found.sections) == 1


# ------------------------------------------------------------------------------- REV-0935, 0933: choices
def optional_ops(f: RouteFacts, *names: str) -> RouteFacts:
    return replace(f, ops=tuple(replace(o, optional=o.id in names) for o in f.ops))


def test_rev_0935_release_reports_the_skips_that_cannot_be_counted() -> None:
    f = route(
        {"asm": (None, ""), "gate": (None, "asm"), "pack": (None, "gate"), "tag": (None, "gate"),
         "seal": (None, "pack tag")}
    )  # fmt: skip
    f = optional_ops(f, "seal", "tag")
    found = check_release(f, uom="PIECE")
    assert found.all_choices_tried
    assert found.refused_choices == (
        RefusedChoice(
            {"seal": Decision.SKIP}, R7.LAST_OPERATION_UNCLEAR, ("operation:pack", "operation:tag")
        ),
    )  # without tag as well there is one last operation again
    refused(
        lambda: OrderBook(4, RECOMMENDED).create_batch(4, f, {"seal": Decision.SKIP}),
        R7.LAST_OPERATION_UNCLEAR,
    )


def test_the_skips_tried_at_release_are_bounded() -> None:
    names = [f"s{i:02}" for i in range(30)]
    chain = {n: (None, p) for n, p in zip(names, ["", *names], strict=False)}
    f = route({**chain, "gate": (None, names[-1]), "a": (None, "gate"), "b": (None, "gate"),
               "end": (None, "a b")})  # fmt: skip
    six = check_release(optional_ops(f, *names[:6]), uom="PIECE")
    assert six.all_choices_tried and not six.refused_choices  # 64 combinations
    many = check_release(optional_ops(f, *names, "end"), uom="PIECE")
    assert not many.all_choices_tried
    assert {"end": Decision.SKIP} in [c.decisions for c in many.refused_choices]  # every single skip is tried


def test_rev_0933_a_branch_is_not_switched_on_after_its_section_was_used() -> None:
    f = optional_ops(SHARED, "stamp")
    book = OrderBook(10, RECOMMENDED)
    b = book.create_batch(10, f, {"stamp": Decision.SKIP})
    book.output(b, "cut", 10, key=1)
    book.decide_route(b, "stamp", Decision.EXECUTE)  # nothing was done in the section yet
    book.decide_route(b, "stamp", Decision.SKIP)
    book.scrap(b, "paint", 1, key=2)
    refused(lambda: book.decide_route(b, "stamp", Decision.EXECUTE), R7.STATE_NOT_ALLOWED)
    assert book.batches[b].route.sections == () and book.batches[b].attainable == 9


def test_a_choice_that_changes_the_unit_of_a_used_operation_is_refused() -> None:
    """Without the pairing the waiting step counts handles (2), with it pairs (1)."""
    f = route(
        {"h": ("h", ""), "p": ("p", "h"), "dry": (None, "p"), "gate": (None, "dry")}, nodes(p=1, h=(2, "p"))
    )
    f = optional_ops(
        replace(f, ops=tuple(replace(o, kind="WAIT") if o.id == "dry" else o for o in f.ops)), "p"
    )
    book = OrderBook(4, RECOMMENDED, check_release(f, uom="PIECE").pairs)
    b = book.create_batch(4, f, {"p": Decision.SKIP})
    assert book.batches[b].route.m["dry"] == 2
    book.output(b, "h", 8, key=1)
    book.output(b, "dry", 1, key=2)
    refused(lambda: book.decide_route(b, "p", Decision.EXECUTE), R7.STATE_NOT_ALLOWED)


def test_rev_0936_a_reworked_unit_is_not_creditable_until_dec_113_decides() -> None:
    f = Floor(CHAIN)
    rw = f.book.station_rework(f.b, "cut", 2, key="rw")
    f.out("cut", 8)
    f.book.complete_rework(rw, returned=2, key="back")
    assert f.batch.out("cut") == 10 and f.book.creditable_first_pass("cut") == 8


# ------------------------------------------------------------------------------------------- input rule
def test_the_scarcest_part_limits_the_sets() -> None:
    """Discovery 7.2: 10 bodies and 14 handles are 7 bags."""
    f = Floor(BAG)
    f.out("body", 10)
    f.out("handle", 14)
    assert f.batch.input_limit("asm") == 7
    refused(lambda: f.out("asm", 8), R7.OUTPUT_EXCEEDS_INPUT)
    f.out("asm", 7)
    refused(lambda: f.out("body", 1), R7.OUTPUT_EXCEEDS_INPUT)  # ceiling
    refused(lambda: f.out("gate", 1), R7.INVALID)  # a gate takes submissions only
    refused(lambda: f.book.submit(f.b, "gate", 8, key="s"), R7.SUBMISSION_EXCEEDS_READY)


def allow(f: Floor) -> dict[Any, int]:
    return {o: n for o, n in f.batch.allowance().items() if n}


def test_replacement_examples_of_the_discovery_document() -> None:
    f = Floor(BAG)
    f.out("body", 10)
    f.out("handle", 20)
    q = f.again(f.scrap("asm"))
    assert allow(f) == {"asm": 1, "body": 1, "handle": 2} == f.book.adds(q)
    f.book.cancel_replacement(q)
    assert allow(f) == {}

    strip = route({"strip": (None, ""), "handle": ("h", "strip"), "gate": (None, "handle")}, nodes(h=2))
    f = Floor(strip)
    f.out("strip", 10)
    f.again(f.scrap("handle"))
    assert allow(f) == {"handle": 1, "strip": 1}
    f.out("strip", 1)
    f.out("handle", 20)
    refused(lambda: f.out("handle", 1), R7.OUTPUT_EXCEEDS_INPUT)  # the second piece of the new strip is waste
    f = Floor(strip)
    f.out("strip", 10)
    f.again(f.scrap("handle"))
    f.again(f.scrap("handle"))
    assert allow(f) == {"handle": 2, "strip": 1}  # no second strip


def test_a_kit_is_replaced_whole() -> None:
    """4 straps come out of one kit and are sewn in pairs: one pair needs 2 straps, so one whole kit."""
    f = Floor(
        route(
            {"kit": (None, ""), "strap": ("s", "kit"), "pair": ("p", "strap"), "gate": (None, "pair")},
            nodes(p=2, s=(4, "p")),
        )
    )
    f.out("kit", 10)
    f.out("strap", 40)
    e = f.scrap("pair", 3)
    f.again(e)
    assert allow(f) == {"kit": 1, "strap": 2, "pair": 1}
    f.again(e)
    assert allow(f) == {"kit": 1, "strap": 4, "pair": 2}
    f.again(e)
    assert allow(f) == {"kit": 2, "strap": 6, "pair": 3}


def test_a_box_that_joins_at_packing_does_not_disturb_the_kit() -> None:
    f = replace(KIT, ops=(*KIT.ops, OpFacts("box", node="x"), OpFacts("ship")), nodes=nodes(b=1, l=1, x=1))
    f = replace(f, deps=(*f.deps, ("box", "ship"), ("pack", "ship")))
    found = check_release(f, uom="PIECE")
    assert found.sections == () and Warning7.COUNTED_AS_ONE_UNIT not in dict(found.warnings)


def test_scrap_in_use_is_not_undone_and_a_used_approval_stays() -> None:
    f = Floor(CHAIN)
    f.out("cut", 10)
    e = f.scrap("mid", 2)
    refused(
        lambda: f.book.request_replacement([e], 3, requested_by="a", key="q"), R7.REPLACEMENT_EXCEEDS_SCRAP
    )
    q = f.book.request_replacement([e], 1, requested_by="syn-a", key="q1")
    refused(lambda: f.undo(e), R7.SCRAP_USED_BY_REPLACEMENT)
    refused(lambda: f.book.decide_replacement(q, True, decided_by="syn-a"), R7.APPROVER_IS_REQUESTER)
    f.book.decide_replacement(q, True, decided_by="syn-b")
    refused(lambda: f.book.decide_replacement(q, True, decided_by="syn-b"), R7.STATE_NOT_ALLOWED)
    f.again(e)  # the second unit of the same entry, by a later request
    refused(
        lambda: f.book.request_replacement([e], 1, requested_by="a", key="q3"), R7.REPLACEMENT_EXCEEDS_SCRAP
    )
    f.out("cut", 1)
    f.book.cancel_replacement(q)  # one of the two new units is made, the other approval is still unused
    refused(lambda: f.book.cancel_replacement(1), R7.REPLACEMENT_ALREADY_USED)
    good = f.out("mid", 1)
    refused(
        lambda: f.book.request_replacement([good], 1, requested_by="a", key="q4"),
        R7.REPLACEMENT_EXCEEDS_SCRAP,
    )


# ------------------------------------------------------------------------------------------- REV-0915
def test_rev_0915_two_bags_spoiled_on_two_parallel_operations() -> None:
    """The reviewer's case, with a closing step that gives the route one last operation: bag A is spoiled
    at pack, bag B at tag. 8 bags are whole, not 9; replacing both needs 2 new bags, not 1."""
    facts = route(
        {"asm": (None, ""), "gate": (None, "asm"), "pack": (None, "gate"), "tag": (None, "gate"),
         "seal": (None, "pack tag")}
    )  # fmt: skip
    f = Floor(facts)
    sub = f.to_gate(("asm", 10))
    f.decide(sub, (Outcome.RELEASED, 10))
    f.out("tag", 1)  # bag A
    a = f.scrap("pack", passed=["tag"])
    f.out("pack", 1)  # bag B
    b = f.scrap("tag", passed=["pack"])
    f.out("pack", 8)
    f.out("tag", 8)
    refused(lambda: f.out("seal", 9), R7.OUTPUT_EXCEEDS_INPUT)
    f.out("seal", 8)
    assert f.batch.finished == 8 == f.batch.attainable
    f.again(a)
    f.again(b)
    assert allow(f) == {"asm": 2, "gate": 2, "pack": 2, "tag": 2}
    f.decide(f.to_gate(("asm", 2)), (Outcome.RELEASED, 2))
    f.out("pack", 2)
    f.out("tag", 2)
    f.out("seal", 2)
    assert f.batch.finished == 10
    check_ledger(f.book)


def test_a_unit_lost_before_the_other_branch_took_it_is_not_taken_any_more() -> None:
    f = Floor(SHARED)
    f.out("cut", 10)
    e = f.scrap("paint", passed=[])
    refused(lambda: f.out("stamp", 10), R7.OUTPUT_EXCEEDS_INPUT)
    f.out("stamp", 9)
    assert f.batch.attainable == 9
    assert f.book.entries[e].withdrawn == (("cut", "stamp"),)
    f.again(e)
    assert allow(f) == {"cut": 1, "paint": 1}  # stamp never took the lost unit: it needs no extra room
    f.book.cancel_replacement(0)
    f.undo(e)
    f.out("stamp", 1)


def test_the_position_is_asked_only_when_it_is_not_clear() -> None:
    f = Floor(SHARED)
    f.out("cut", 10)
    assert f.book.entries[f.scrap("paint")].withdrawn == (("cut", "stamp"),)  # all wait before stamp
    f.out("stamp", 4)
    refused(lambda: f.scrap("paint"), R7.UNIT_POSITION_UNCLEAR)  # 4 are stamped, 5 are not
    refused(lambda: f.scrap("paint", 5, passed=["stamp"]), R7.UNIT_POSITION_UNCLEAR)  # not that many there
    refused(lambda: f.scrap("paint", passed=["asm"]), R7.UNIT_POSITION_UNCLEAR)
    f.scrap("paint", 2, passed=["stamp"])
    check_ledger(f.book)


# ------------------------------------------------------------------------------------------- undo (7.3.2)
def test_every_ledger_kind_is_reversible_or_not() -> None:
    f = Floor(CHAIN)
    out = f.out("cut", 10)
    sc = f.scrap("cut", from_good=True)
    rw = f.book.station_rework(f.b, "mid", 3, key="rw")
    opened = len(f.book.entries) - 1
    f.undo(sc)
    refused(lambda: f.undo(sc), R7.ALREADY_REVERSED)
    refused(lambda: f.undo(len(f.book.entries) - 1), R7.ENTRY_NOT_REVERSIBLE)  # a REVERSAL
    refused(lambda: f.undo(out), R7.REVERSAL_BREAKS_NEXT_OPERATION)
    f.undo(opened)
    assert f.book.reworks[rw].state == ReworkState.CANCELLED
    rw = f.book.station_rework(f.b, "mid", 3, key="rw2")
    opened = len(f.book.entries) - 1
    f.book.start_rework(rw)
    refused(lambda: f.undo(opened), R7.BATCH_HAS_OPEN_WORK)
    f.book.complete_rework(rw, returned=2, scrapped=1, key="done")
    assert f.book.reworks[rw].state == ReworkState.DONE
    back, lost = len(f.book.entries) - 1, len(f.book.entries) - 2
    f.undo(back)
    f.undo(lost)
    assert f.book.reworks[rw].open_qty == 3 and f.book.reworks[rw].state == ReworkState.IN_PROGRESS
    refused(lambda: f.book.complete_rework(rw, returned=4, key="much"), R7.REWORK_EXCEEDS_OPEN)
    f.book.complete_rework(rw, returned=3, key="ok")
    sub = f.book.submit(f.b, "gate", 3, key="s")
    refused(lambda: f.undo(len(f.book.entries) - 1), R7.QUALITY_ENTRY_NOT_REVERSIBLE)
    d = f.book.apply_disposition(
        sub, "d", [Line(Outcome.REWORK, UNDECIDED, 2), Line(Outcome.HOLD, UNDECIDED, 1)]
    )
    for e in d.entries:
        refused(partial(f.undo, e), R7.QUALITY_ENTRY_NOT_REVERSIBLE)
    f.book.complete_rework(d.rework[0], returned=1, scrapped=1, key="q")
    refused(lambda: f.undo(len(f.book.entries) - 1), R7.QUALITY_ENTRY_NOT_REVERSIBLE)  # return at a gate
    f.undo(len(f.book.entries) - 2)  # scrap out of a rework order of Quality is a production entry
    f.book.split(f.b, 2, {"cut"}, key="split")
    for i in (1, 2):
        refused(partial(f.undo, len(f.book.entries) - i), R7.ENTRY_NOT_REVERSIBLE)
    check_ledger(f.book)
    assert set(MOVES) == set(Kind) - {Kind.REVERSAL} and set(MOVES) > REVERSIBLE


def test_a_repeated_key_has_one_effect_and_other_content_is_refused() -> None:
    f = Floor(CHAIN)
    e = f.book.output(f.b, "cut", 3, key="k")
    assert f.book.output(f.b, "cut", 3, key="k") == e and f.batch.intake("cut") == 3
    refused(lambda: f.book.output(f.b, "cut", 4, key="k"), R7.IDEMPOTENCY_PAYLOAD_MISMATCH)
    refused(lambda: f.book.scrap(f.b, "cut", 3, key="k"), R7.IDEMPOTENCY_PAYLOAD_MISMATCH)
    refused(lambda: f.book.output(f.b, "cut", 3, key=""), R7.REQUIRED)
    refused(lambda: f.book.output(f.b, "cut", 99, key="late"), R7.OUTPUT_EXCEEDS_INPUT)
    f.book.output(f.b, "cut", 1, key="late")  # a refused posting does not use its key up


# ------------------------------------------------------------------------------------------- quality
def test_disposition_rework_and_the_next_submission() -> None:
    f = Floor(CHAIN)
    sub = f.to_gate(("cut", 10), ("mid", 10))
    refused(lambda: f.decide(sub, (Outcome.RELEASED, 11)), R7.DISPOSITION_EXCEEDS_UNDECIDED)
    refused(lambda: f.decide(sub, (Outcome.HOLD, 1, HELD)), R7.INVALID)
    d = f.book.apply_disposition(
        sub, "d", [Line(Outcome.REWORK, UNDECIDED, 4), Line(Outcome.HOLD, UNDECIDED, 2)]
    )
    assert f.book.apply_disposition(sub, "d", d.lines) is d
    refused(
        lambda: f.book.apply_disposition(sub, "d", [Line(Outcome.HOLD, UNDECIDED, 2)]),
        R7.DISPOSITION_CONTENT_DIFFERS,
    )
    new = f.book.complete_rework(d.rework[0], returned=3, scrapped=1, key="r")
    s = f.book.submissions[new or -1]
    assert (s.no, s.origin, s.parent, s.qty, s.is_final_gate) == (2, "REWORK", sub, 3, True)
    assert f.batch.intake("gate") == 10  # never a second intake
    f.decide(sub, (Outcome.RELEASED, 4), (Outcome.SCRAP, 2, HELD))
    f.decide(s.id, (Outcome.RELEASED, 3))
    assert f.batch.out("gate") == 7
    assert f.book.creditable_first_pass("gate") == 4  # the 3 reworked units are never creditable


def test_every_refusal_of_taking_a_disposition_back() -> None:
    f = Floor(CHAIN)
    sub, d = f.released(6)
    f.book.reverse_disposition(d, "x1", "syn")
    f.book.reverse_disposition(d, "x1", "syn")  # repeated: no second effect
    refused(lambda: f.book.reverse_disposition(d, "x1", "other"), R7.DISPOSITION_CONTENT_DIFFERS)
    refused(lambda: f.book.reverse_disposition(d, "x2", "syn"), R7.DISPOSITION_REVERSED)
    refused(
        lambda: f.book.apply_disposition(sub, d, [Line(Outcome.RELEASED, UNDECIDED, 6)]),
        R7.DISPOSITION_REVERSED,
    )
    d = f.decide(sub, (Outcome.RELEASED, 1))
    f.out("pack", 1)
    refused(lambda: f.book.reverse_disposition(d, "x3", "syn"), R7.REVERSAL_BREAKS_NEXT_OPERATION)
    f.receive("r1", sub, d, 1)
    refused(lambda: f.book.reverse_disposition(d, "x3", "syn"), R7.DISPOSITION_GOODS_RECEIVED)
    held = f.decide(sub, (Outcome.HOLD, 2))
    scrap = f.decide(sub, (Outcome.SCRAP, 1, HELD))
    refused(lambda: f.book.reverse_disposition(held, "x4", "syn"), R7.DISPOSITION_UNITS_MOVED)
    q = f.again(f.book.dispositions[scrap].entries[0])
    refused(lambda: f.book.reverse_disposition(scrap, "x5", "syn"), R7.SCRAP_USED_BY_REPLACEMENT)
    f.book.cancel_replacement(q)
    f.book.reverse_disposition(scrap, "x5", "syn")
    f.book.reverse_disposition(held, "x4", "syn")
    rw = f.decide(sub, (Outcome.REWORK, 1))
    f.book.start_rework(f.book.dispositions[rw].rework[0])
    refused(lambda: f.book.reverse_disposition(rw, "x6", "syn"), R7.DISPOSITION_REWORK_STARTED)
    check_ledger(f.book)


# ------------------------------------------------------------------------------------------- split and merge
GATED = route(
    {
        "cut": (None, ""),
        "gate1": (None, "cut"),
        "sew": (None, "gate1"),
        "gate": (None, "sew"),
        "pack": (None, "gate"),
    }
)


def test_split_conserves_and_refuses_what_is_not_free() -> None:
    f = Floor(GATED)
    sub = f.to_gate(("cut", 10), gate="gate1")
    d = f.decide(sub, (Outcome.RELEASED, 6), (Outcome.HOLD, 2))
    f.out("sew", 2)

    def split(q: int, *done: str, **more: Any) -> int:
        return f.book.split(f.b, q, done, key=f.key(), **more)

    refused(lambda: split(10, "cut"), R7.SPLIT_TAKES_WHOLE_BATCH)
    refused(lambda: split(1, "gate1"), R7.SPLIT_POINT_NOT_UNIFORM)
    refused(lambda: split(1, "cut", "gate1", "sew", "gate"), R7.SPLIT_UNITS_NOT_FREE)
    refused(lambda: split(5, "cut", "gate1"), R7.SPLIT_UNITS_NOT_FREE)  # 4 are free after gate1
    refused(lambda: split(1, "cut"), R7.SPLIT_UNITS_NOT_FREE)  # all 10 already went to gate1
    refused(lambda: split(1), R7.SPLIT_UNITS_NOT_FREE)
    refused(lambda: split(3, "cut", "gate1", to_other_line=True), R7.PARALLEL_LINE_NEEDS_SPLIT_APPROVAL)
    new = split(3, "cut", "gate1", to_other_line=True, line_split_approved=True)
    assert (f.batch.planned, f.book.batches[new].planned) == (7, 3)
    assert f.book.batches[new].out("gate1") == 3 and f.batch.out("gate1") == 3
    refused(lambda: f.book.reverse_disposition(d, "x", "syn"), R7.DISPOSITION_UNITS_MOVED)
    check_ledger(f.book)
    refused(lambda: f.book.merge(f.b, [new], key="m"), R7.MERGE_BATCH_NOT_FREE)  # two units on hold
    f.decide(sub, (Outcome.RELEASED, 2, HELD), (Outcome.SCRAP, 2))
    refused(lambda: f.book.merge(f.b, [new], key="m", running=[new]), R7.MERGE_BATCH_NOT_FREE)
    scrap = len(f.book.entries) - 1
    f.book.merge(new, [f.b], key="m")
    assert f.book.batches[new].planned == 10 and f.book.batches[f.b].merged_into == new
    refused(lambda: f.out("cut", 1), R7.STATE_NOT_ALLOWED)
    refused(lambda: f.undo(0), R7.ENTRY_NOT_REVERSIBLE)
    refused(lambda: f.book.reverse_disposition(d, "x", "syn"), R7.DISPOSITION_UNITS_MOVED)
    q = f.again(scrap, 2)  # scrap of the merged batch is replaced in the batch that has its units now
    assert f.book.batches[new].allowance()["cut"] == 2 and q == 0
    check_ledger(f.book)
    assert f.book.creditable_first_pass("cut") == 10


def test_a_batch_with_a_receipt_is_not_split_and_sums_stay_within_the_order() -> None:
    f = Floor(CHAIN)
    sub, d = f.released(2)
    f.out("pack", 2)
    f.receive("r", sub, d, 1)
    refused(lambda: f.book.split(f.b, 5, (), key="s"), R7.SPLIT_UNITS_NOT_FREE)
    refused(lambda: f.book.create_batch(1, CHAIN), R7.BATCH_QTY_EXCEEDS_ORDER)


def test_one_operation_on_two_lines_needs_an_approved_split() -> None:
    status.check_line(NOTHING_DECIDED, "L1", ["L1"], split_approved=False)
    status.check_line(NOTHING_DECIDED, "L1", [], split_approved=False)
    refused(
        lambda: status.check_line(NOTHING_DECIDED, "L2", ["L1"], split_approved=True),
        R7.LINE_SPLIT_RULE_NOT_APPROVED,
    )
    refused(
        lambda: status.check_line(RECOMMENDED, "L2", ["L1"], split_approved=False),
        R7.PARALLEL_LINE_NEEDS_SPLIT_APPROVAL,
    )
    status.check_line(RECOMMENDED, "L2", ["L1"], split_approved=True)


# ------------------------------------------------------------------------------------------- finished goods
def test_receipts_follow_the_last_operation_and_are_idempotent() -> None:
    f = Floor(CHAIN)
    sub, d = f.released()
    refused(lambda: f.receive("r1", sub, d, 1), R7.RECEIPT_EXCEEDS_FINISHED)  # released, not packed
    f.out("pack", 4)
    refused(lambda: f.receive("r1", sub, d, 11), R7.RECEIPT_EXCEEDS_RELEASED)
    refused(lambda: f.receive("r1", sub, "other", 1), R7.QC_RELEASE_UNKNOWN)
    f.receive("r1", sub, d, 3)
    f.receive("r1", sub, d, 3)
    assert f.book.receivable(f.b) == 1
    refused(lambda: f.receive("r1", sub, d, 2), R7.RECEIPT_CONTENT_DIFFERS)
    packed = next(e.id for e in f.book.entries if e.op == "pack")
    refused(lambda: f.undo(packed), R7.GOODS_ALREADY_RECEIVED)
    refused(lambda: f.scrap("pack", 2, from_good=True), R7.GOODS_ALREADY_RECEIVED)
    f.book.reverse_receipt("r1", "y1", "syn")
    f.book.reverse_receipt("r1", "y1", "syn")
    refused(lambda: f.book.reverse_receipt("r1", "y1", "other"), R7.RECEIPT_CONTENT_DIFFERS)
    refused(lambda: f.book.reverse_receipt("r1", "y2", "syn"), R7.RECEIPT_REVERSED)
    refused(lambda: f.receive("r1", sub, d, 3), R7.RECEIPT_REVERSED)
    f.undo(packed)


def test_a_release_at_an_earlier_gate_is_no_finished_good() -> None:
    f = Floor(GATED)
    sub = f.to_gate(("cut", 1), gate="gate1")
    d = f.decide(sub, (Outcome.RELEASED, 1))
    refused(lambda: f.receive("r", sub, d, 1), R7.QC_RELEASE_UNKNOWN)


def finished_order(planned: int = 3) -> tuple[Floor, int, str]:
    f = Floor(CHAIN, planned)
    sub, d = f.released(planned)
    f.out("pack", planned)
    f.receive("r", sub, d, planned)
    return f, sub, d


def test_returned_goods_have_their_own_batch_outside_the_order() -> None:
    f, _, _ = finished_order()
    status.close_order(f.book, OrderState.IN_PROGRESS, open_material_returns=False)

    def back(q: int, outcome: Outcome, src: str = "ret-1", total: int = 2, key: str | None = None) -> int:
        kind = SourceKind.CUSTOMER_RETURN
        return f.book.open_returned_goods(
            kind, src, f.b, outcome, returned_qty=total, qty=q, key=key or f.key()
        )

    b = back(1, Outcome.REWORK, key="open")
    assert back(1, Outcome.REWORK, key="open") == b  # a repeated call opens nothing
    refused(lambda: back(1, Outcome.REWORK, total=3), R7.RETURN_EXCEEDS_RETURNED_QTY)
    refused(lambda: back(2, Outcome.SCRAP), R7.RETURN_EXCEEDS_RETURNED_QTY)
    refused(lambda: back(3, Outcome.SCRAP, "ret-2", 3), R7.RETURN_EXCEEDS_RETURNED_QTY)  # above the received
    dead = back(1, Outcome.SCRAP)
    assert status.batch_state(f.book, dead) == BatchState.SCRAPPED
    assert status.batch_state(f.book, b) == BatchState.REWORK
    refused(lambda: f.book.reverse_receipt("r", "y", "syn"), R7.RECEIPT_GOODS_SENT_BACK)
    refused(lambda: f.book.submit(b, "gate", 1, key="s"), R7.SUBMISSION_EXCEEDS_READY)
    refused(lambda: f.book.split(b, 1, (), key="x"), R7.RETURN_BATCH_NOT_ALLOWED)
    refused(lambda: f.book.merge(b, [dead], key="x"), R7.RETURN_BATCH_NOT_ALLOWED)
    scrap = next(e.id for e in f.book.entries if e.batch == dead)
    refused(
        lambda: f.book.request_replacement([scrap], 1, requested_by="a", key="x"), R7.RETURN_BATCH_NOT_ALLOWED
    )
    refused(lambda: f.undo(scrap), R7.ENTRY_NOT_REVERSIBLE)
    sub = f.book.complete_rework(0, returned=1, key="rw")
    s = f.book.submissions[sub or -1]
    assert (s.no, s.origin, s.parent, s.source_id, s.is_final_gate) == (1, "REWORK", None, "ret-1", True)
    d = f.decide(s.id, (Outcome.RELEASED, 1))
    f.book.receive("r2", b, s.id, d, "syn-release", 1)
    assert status.batch_state(f.book, b) == BatchState.FG_RECEIVED
    again = f.book.open_returned_goods(
        SourceKind.STORE_BLOCKED, "blk", b, Outcome.REWORK, returned_qty=1, qty=1, key="again"
    )  # it comes back a second time: the returned batch is the source
    assert f.book.batches[again].source_batch == b
    assert status.order_state(f.book, OrderState.CLOSED) == OrderState.CLOSED
    assert f.book.batched == 3 and f.book.creditable_first_pass("gate") == 3
    check_ledger(f.book)


def settle(
    f: Floor, qty: int, src: str = "qd", *, receipt: Any = "r40", total: int | None = None, **over: Any
) -> int:
    data: dict[str, Any] = {"outcome": Outcome.REWORK, "source_batch": f.b, "key": f.key(), **over}
    kind = data.pop("source_kind", SourceKind.RECEIPT_REVERSED)
    return f.book.open_returned_goods(
        kind, src, returned_qty=total or qty, qty=qty, source_receipt=receipt, **data
    )


def wrong_receipt() -> tuple[Floor, int, str]:
    """100 finished in one release, receipts of 60 and 40; the 40 was wrong and is reversed."""
    f = Floor(CHAIN, 100)
    sub, d = f.released(100)
    f.out("pack", 100)
    f.receive("r60", sub, d, 60)
    f.receive("r40", sub, d, 40)
    refused(lambda: settle(f, 5), R7.STATE_NOT_ALLOWED)  # not reversed yet
    f.book.reverse_receipt("r40", "y40", "syn")
    assert f.book.receivable(f.b) == 40
    return f, sub, d


def test_units_of_a_reversed_receipt_are_settled() -> None:
    f, sub, d = wrong_receipt()
    book = f.book
    settle(f, 5)
    assert (book.receivable(f.b), book.net_received(f.b), book.sent_back(f.b)) == (35, 60, 0)
    assert book.settled(f.b, submission=sub) == book.settled(f.b, disposition=d) == 5
    f.receive("r25", sub, d, 25)
    assert book.receivable(f.b) == 10
    refused(lambda: settle(f, 11, "qd2"), R7.GOODS_ALREADY_RECEIVED)
    refused(lambda: f.receive("r11", sub, d, 11), R7.RECEIPT_EXCEEDS_RELEASED)
    refused(lambda: book.reverse_disposition(d, "v", "syn"), R7.DISPOSITION_GOODS_RECEIVED)
    refused(lambda: f.scrap("pack", 11, from_good=True), R7.GOODS_ALREADY_RECEIVED)
    packed = next(e.id for e in book.entries if e.op == "pack")
    refused(lambda: f.undo(packed), R7.GOODS_ALREADY_RECEIVED)
    refused(lambda: book.split(f.b, 1, (), key="x"), R7.SPLIT_UNITS_NOT_FREE)
    check_ledger(book)
    # the rest: 4 are scrap, 6 are good; nothing is left and the order closes
    assert status.batch_state(book, settle(f, 4, "qd2", outcome=Outcome.SCRAP)) == BatchState.SCRAPPED
    refused(lambda: status.close_order(book, OrderState.IN_PROGRESS, open_material_returns=False),
            R7.WORK_ORDER_NOT_SETTLED)  # fmt: skip
    assert status.batch_state(book, f.b) == BatchState.QC_RELEASED
    f.receive("r6", sub, d, 6)
    assert book.receivable(f.b) == 0 and status.batch_state(book, f.b) == BatchState.FG_RECEIVED
    end = partial(status.close_order, book, OrderState.IN_PROGRESS, open_material_returns=False)
    refused(end, R7.REQUIRED)  # the 4 were never delivered (DEC-146); the 5 in rework still can be
    assert status.short_qty(book) == 4
    end(short_reason="syn")
    # the settled 5 go on in their own batch, also on the CLOSED order
    s = book.complete_rework(0, returned=5, key="rw")
    sub2 = book.submissions[s or -1]
    assert (sub2.no, sub2.parent, sub2.source_kind, sub2.source_id) == (1, None, "RECEIPT_REVERSED", "qd")
    d2 = f.decide(sub2.id, (Outcome.RELEASED, 5))
    book.receive("r5", sub2.batch, sub2.id, d2, "syn-release", 5)
    assert book.closed and book.creditable_first_pass("gate") == 100 and book.batched == 100
    # that receipt can be wrong as well: the source is then the returned batch, the order stays CLOSED
    book.reverse_receipt("r5", "y5", "syn")
    again = settle(f, 5, "qd3", receipt="r5", source_batch=sub2.batch, outcome=Outcome.SCRAP)
    assert book.closed and status.batch_state(book, again) == BatchState.SCRAPPED
    assert status.batch_state(book, sub2.batch) == BatchState.FG_RECEIVED
    check_ledger(book)


def test_dec_146_goods_of_a_wrong_receipt_that_became_scrap_are_short() -> None:
    """REV-0981: 100 released, receipts 60 and 40, the 40 reversed and settled."""
    for outcome, short in ((Outcome.SCRAP, 40), (Outcome.REWORK, 0)):
        f, _, _ = wrong_receipt()
        b = settle(f, 40, outcome=outcome)
        end = partial(status.close_order, f.book, OrderState.COMPLETED, open_material_returns=False)
        assert status.short_qty(f.book) == status.lost_after_receipt(f.book) == short
        assert status.batch_state(f.book, f.b) == BatchState.FG_RECEIVED
        assert (f.batch.attainable, f.batch.finished) == (100, 100)
        if outcome == Outcome.REWORK:
            f.book.complete_rework(0, scrapped=3, key="lost")  # what rework loses is lost as well
            assert status.short_qty(f.book) == 3
        for reason in ("", "  "):
            refused(partial(end, short_reason=reason), R7.REQUIRED)
        again = partial(f.book.request_replacement, [f.book.entries[-1].id], 1, requested_by="a", key="q")
        refused(again, R7.RETURN_BATCH_NOT_ALLOWED)  # making them again was not part of the question
        end(short_reason="syn")
        assert f.book.closed and f.book.batches[b].planned == 40


def test_dec_146_counts_only_goods_that_were_never_received() -> None:
    f, _, _ = finished_order(5)
    book = f.book
    for i, kind in enumerate((SourceKind.CUSTOMER_RETURN, SourceKind.STORE_BLOCKED)):
        settle(f, 1, f"s{i}", source_kind=kind, receipt=None, outcome=Outcome.SCRAP)
    assert status.short_qty(book) == 0  # they were delivered, or received into the store
    back = settle(f, 2, "c", source_kind=SourceKind.CUSTOMER_RETURN, receipt=None)
    new = book.complete_rework(0, returned=2, key="rw")
    assert new is not None
    d = f.decide(new, (Outcome.RELEASED, 2))
    book.receive("r2", back, new, d, "syn-release", 2)
    book.reverse_receipt("r2", "y2", "syn")
    settle(f, 2, "x", receipt="r2", source_batch=back, outcome=Outcome.SCRAP)
    assert status.short_qty(book) == 0  # goods a customer had already received once
    # over two wrong receipts in a row it still is the first delivery
    f, _, _ = wrong_receipt()
    book, one = f.book, settle(f, 4)
    new = book.complete_rework(0, returned=4, key="rw")
    assert new is not None
    d = f.decide(new, (Outcome.RELEASED, 4))
    book.receive("r4", one, new, d, "syn-release", 4)
    book.reverse_receipt("r4", "y4", "syn")
    settle(f, 3, "z", receipt="r4", source_batch=one, outcome=Outcome.SCRAP)
    assert status.short_qty(book) == 3


def test_all_units_can_be_received_again_first_or_settled_first() -> None:
    f, sub, d = wrong_receipt()
    f.receive("again", sub, d, 40)
    refused(lambda: settle(f, 1), R7.GOODS_ALREADY_RECEIVED)
    f, sub, d = wrong_receipt()
    settle(f, 40)
    refused(lambda: f.receive("again", sub, d, 1), R7.RECEIPT_EXCEEDS_RELEASED)


def test_the_order_of_settling_and_receiving_again_does_not_matter() -> None:
    """40 recounted: 5 to rework, 35 good. The good ones come with a NEW release record of Quality, which
    names the original disposition and submission."""

    def end(settle_first: bool) -> tuple[Any, ...]:
        f, sub, d = wrong_receipt()
        book = f.book
        if settle_first:
            settle(f, 5)
        refused(
            lambda: book.receive("good", f.b, sub, "new-disposition", "new-release", 35),
            R7.QC_RELEASE_UNKNOWN,
        )
        book.receive("good", f.b, sub, d, "new-release", 35)
        if not settle_first:
            settle(f, 5)
        assert book.receipts["good"].release != book.receipts["r40"].release
        refused(lambda: settle(f, 1, "more"), R7.GOODS_ALREADY_RECEIVED)
        refused(lambda: f.receive("more", sub, d, 1), R7.RECEIPT_EXCEEDS_RELEASED)
        check_ledger(book)
        figures = [
            (b.kind, b.planned, b.finished, b.attainable, +b.stock,
             book.net_received(b.id), book.settled(b.id),
             book.receivable(b.id), book.sent_back(b.id), status.batch_state(book, b.id))
            for b in book.batches
        ]  # fmt: skip
        return figures, status.short_qty(book), status.order_state(book, OrderState.IN_PROGRESS)

    first = end(settle_first=True)
    assert first == end(settle_first=False)
    _, _, finished, _, _, received, settled, receivable, back, state = first[0][0]
    assert (finished, received, settled, receivable, back) == (100, 95, 5, 0, 0)
    assert state == BatchState.FG_RECEIVED


def test_what_a_settlement_names() -> None:
    f, _, _ = wrong_receipt()
    refused(lambda: settle(f, 1, receipt=None), R7.REQUIRED)
    refused(lambda: settle(f, 1, receipt="nobody"), R7.INVALID)
    refused(lambda: settle(f, 1, receipt="r60"), R7.STATE_NOT_ALLOWED)
    for kind in (SourceKind.CUSTOMER_RETURN, SourceKind.STORE_BLOCKED):
        refused(partial(settle, f, 1, source_kind=kind), R7.INVALID)
    refused(lambda: settle(f, 1, outcome=Outcome.HOLD), R7.INVALID)
    b = settle(f, 1, key="same", total=2)
    assert settle(f, 1, key="same", total=2) == b
    refused(lambda: settle(f, 1, key="same", total=2, receipt="r60"), R7.IDEMPOTENCY_PAYLOAD_MISMATCH)
    refused(lambda: settle(f, 2, total=2), R7.RETURN_EXCEEDS_RETURNED_QTY)  # above what Quality counted
    refused(lambda: settle(f, 1, total=3), R7.RETURN_EXCEEDS_RETURNED_QTY)  # it counted 2 before
    refused(lambda: settle(f, 1, source_batch=b), R7.INVALID)  # the receipt is of another batch


def test_settled_units_stay_below_their_receipt_and_their_release() -> None:
    f = Floor(CHAIN, 10)
    sub, d = f.released(4)
    sub2 = f.to_gate(("cut", 6), ("mid", 6))
    d2 = f.decide(sub2, (Outcome.RELEASED, 6))
    f.out("pack", 10)
    f.receive("r3", sub, d, 3)
    f.book.reverse_receipt("r3", "y3", "syn")
    refused(lambda: settle(f, 1, receipt="r3", total=4), R7.RETURN_EXCEEDS_RETURNED_QTY)
    settle(f, 2, receipt="r3")
    refused(lambda: settle(f, 2, "other", receipt="r3"), R7.RETURN_EXCEEDS_RETURNED_QTY)
    f.receive("r2", sub, d, 2)
    assert f.book.receivable(f.b) == 6  # all of the other release
    refused(lambda: settle(f, 1, "other", receipt="r3"), R7.GOODS_ALREADY_RECEIVED)
    refused(lambda: f.receive("r1", sub, d, 1), R7.RECEIPT_EXCEEDS_RELEASED)
    f.receive("r6", sub2, d2, 6)
    check_ledger(f.book)


def test_no_settlement_when_quality_took_the_release_back() -> None:
    f = Floor(CHAIN, 3)
    sub, d = f.released(3)
    f.out("pack", 3)
    f.receive("r40", sub, d, 3)
    f.book.reverse_receipt("r40", "y", "syn")
    for e in [e.id for e in f.book.entries if e.op == "pack"]:
        f.undo(e)
    f.book.reverse_disposition(d, "v", "syn")
    refused(lambda: settle(f, 1), R7.DISPOSITION_REVERSED)


def _settled_units_are_sent_back(mp: pytest.MonkeyPatch) -> None:
    mp.setattr(OrderBook, "sent_back", lambda s, b: sum(x.planned for x in s.batches if x.source_batch == b))


def _no_unit_is_settled(mp: pytest.MonkeyPatch) -> None:
    mp.setattr(OrderBook, "settled", lambda *_a, **_k: 0)


def _any_receipt_is_settled(mp: pytest.MonkeyPatch) -> None:
    mp.setattr(OrderBook, "_settle", lambda *_: None)


@pytest.mark.parametrize("off", [_settled_units_are_sent_back, _no_unit_is_settled, _any_receipt_is_settled])
def test_a_switched_off_settlement_rule_is_noticed(
    off: Callable[[pytest.MonkeyPatch], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    off(monkeypatch)
    with pytest.raises((AssertionError, AleekhanError, pytest.fail.Exception)):
        test_units_of_a_reversed_receipt_are_settled()
        test_settled_units_stay_below_their_receipt_and_their_release()


# ------------------------------------------------------------------------------------------- states
def test_batch_states_along_the_way() -> None:
    f = Floor(CHAIN, 2)

    def state(**more: Any) -> BatchState:
        return status.batch_state(f.book, f.b, cutting={"cut"}, **more)

    assert state() == BatchState.PLANNED and state(material_accepted=True) == BatchState.MATERIAL_READY
    f.out("cut", 2)
    assert state() == BatchState.CUTTING
    f.out("mid", 2)
    assert state() == BatchState.WORK_IN_PROGRESS
    sub = f.book.submit(f.b, "gate", 2, key="s")
    assert state() == BatchState.QC_PENDING
    f.decide(sub, (Outcome.HOLD, 1), (Outcome.REWORK, 1))
    assert state() == BatchState.HOLD
    f.decide(sub, (Outcome.SCRAP, 1, HELD))
    assert state() == BatchState.REWORK
    f.book.complete_rework(0, scrapped=1, key="r")
    assert state() == BatchState.SCRAPPED and f.batch.attainable == 0
    assert status.order_state(f.book, OrderState.IN_PROGRESS) == OrderState.COMPLETED
    assert status.short_qty(f.book) == 2
    f.again(len(f.book.entries) - 1)
    assert state() == BatchState.WORK_IN_PROGRESS
    assert status.order_state(f.book, OrderState.COMPLETED) == OrderState.IN_PROGRESS


def test_ten_released_and_one_spoiled_in_packing() -> None:
    """Discovery section 8, with and without a replacement."""
    f = Floor(CHAIN)
    sub, d = f.released()
    e = f.scrap("pack")
    f.out("pack", 9)
    assert (f.batch.finished, f.batch.attainable, status.short_qty(f.book)) == (9, 9, 1)
    assert status.batch_state(f.book, f.b) == BatchState.QC_RELEASED
    refused(lambda: status.close_order(f.book, OrderState.IN_PROGRESS, open_material_returns=False),
            R7.WORK_ORDER_NOT_SETTLED)  # fmt: skip
    f.receive("r", sub, d, 9)
    assert status.batch_state(f.book, f.b) == BatchState.FG_RECEIVED
    f.again(e)
    assert status.batch_state(f.book, f.b) == BatchState.WORK_IN_PROGRESS
    d2 = f.decide(f.to_gate(("cut", 1), ("mid", 1)), (Outcome.RELEASED, 1))
    f.out("pack", 1)
    assert f.batch.out("gate") == 11 and f.batch.finished == 10
    f.receive("r2", 1, d2, 1)
    assert f.book.receivable(f.b) == 0 and status.batch_state(f.book, f.b) == BatchState.FG_RECEIVED


def test_an_order_closes_only_when_settled() -> None:
    f = Floor(CHAIN, 3)
    sub, d = f.released(3)
    e = f.scrap("pack")
    f.out("pack", 2)
    f.receive("r", sub, d, 2)
    close = status.close_order
    refused(
        lambda: close(f.book, OrderState.IN_PROGRESS, open_material_returns=True, short_reason="x"),
        R7.WORK_ORDER_NOT_SETTLED,
    )
    refused(lambda: close(f.book, OrderState.IN_PROGRESS, open_material_returns=False), R7.REQUIRED)  # short
    q = f.book.request_replacement([e], 1, requested_by="syn-a", key="q")
    refused(
        lambda: close(f.book, OrderState.COMPLETED, open_material_returns=False, short_reason="x"),
        R7.WORK_ORDER_NOT_SETTLED,
    )
    f.book.decide_replacement(q, False, decided_by="syn-b")
    refused(
        lambda: close(f.book, OrderState.ON_HOLD, open_material_returns=False, short_reason="x"),
        R7.WORK_ORDER_NOT_SETTLED,
    )
    close(f.book, OrderState.COMPLETED, open_material_returns=False, short_reason="synthetic")
    assert status.order_state(f.book, OrderState.COMPLETED) == OrderState.CLOSED


def test_rev_0918_a_closed_order_takes_no_quantity_change() -> None:
    f, sub, d = finished_order()
    status.close_order(f.book, OrderState.IN_PROGRESS, open_material_returns=False)
    before, entry = len(f.book.entries), f.book.entries[0].id
    b, book = f.b, f.book
    for change in (
        lambda: f.out("cut", 1),
        lambda: f.scrap("pack", from_good=True),
        lambda: book.station_rework(b, "cut", 1, key="1"),
        lambda: book.submit(b, "gate", 1, key="2"),
        lambda: f.undo(entry),
        lambda: book.split(b, 1, (), key="3"),
        lambda: book.create_batch(1, CHAIN),
        lambda: f.decide(sub, (Outcome.RELEASED, 1)),
        lambda: book.reverse_disposition(d, "x", "syn"),
        lambda: book.decide_route(b, "cut", Decision.SKIP),
    ):
        refused(change, R7.WORK_ORDER_CLOSED)
    assert len(book.entries) == before
    book.reverse_receipt("r", "y", "syn")  # the only way back: it opens the order again
    assert status.order_state(book, OrderState.CLOSED) == OrderState.COMPLETED
    f.scrap("pack", from_good=True)


def test_rev_0918_scrap_of_a_closed_order_is_neither_undone_nor_replaced() -> None:
    f = Floor(CHAIN, 2)
    e = f.scrap("cut", 2)
    status.close_order(f.book, OrderState.IN_PROGRESS, open_material_returns=False, short_reason="syn")
    refused(lambda: f.undo(e), R7.WORK_ORDER_CLOSED)
    refused(lambda: f.book.request_replacement([e], 1, requested_by="a", key="q"), R7.WORK_ORDER_CLOSED)


def test_quantity_without_a_batch_keeps_an_order_open() -> None:
    book = OrderBook(3, RECOMMENDED)
    b = book.create_batch(1, CHAIN)
    book.scrap(b, "cut", 1, key=1)
    assert status.short_qty(book) == 3
    assert status.order_state(book, OrderState.RELEASED) == OrderState.IN_PROGRESS
    assert status.order_state(OrderBook(3, RECOMMENDED), OrderState.RELEASED) == OrderState.RELEASED


def test_machines_equal_the_states_of_the_contract() -> None:
    for table, schema in {
        "production_work_order": "WorkOrderStatus",
        "production_work_batch": "WorkBatchStatus",
        "production_batch_operation": "BatchOperationState",
        "production_activity": "ActivityState",
        "production_rework_order": "ReworkState",
        "production_line_split_request": "LineSplitStatus",
        "production_shift_instance": "ShiftInstanceStatus",
    }.items():
        assert set(machines.MACHINES[table].states) == set(SCHEMAS[schema]["enum"]), table
    assert set(BatchState) == set(SCHEMAS["WorkBatchStatus"]["enum"])
    assert set(OrderState) == set(SCHEMAS["WorkOrderStatus"]["enum"])
    assert set(Bucket) == set(SCHEMAS["WipBucket"]["enum"])
    assert set(Kind) == set(SCHEMAS["ProductionLedgerKind"]["enum"])
    assert set(SourceKind) == set(SCHEMAS["GoodsSourceKind"]["enum"])
    assert set(offline.EventKind) == set(SCHEMAS["OfflineEventKind"]["enum"])
    assert set(offline.Result) == set(SCHEMAS["OfflineResult"]["enum"])
    assert set(CalibrationState) == set(SCHEMAS["CalibrationState"]["enum"])


# ------------------------------------------------------------------------------------------- start blockers
READY = start.StartFacts(
    order_state=OrderState.RELEASED,
    returned_goods=False,
    serial_live=True,
    package_released=True,
    units_waiting=1,
    tools_ready=(True,),
    machine_up=True,
    batch_hold=start.Hold.CLEAR,
    lot_holds=(start.Hold.CLEAR,),
    material_accepted=True,
    delivery_uncounted=False,
    transfer_received=True,
    skill=start.Skill.VALID,
    plan_committed=True,
)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"order_state": OrderState.ON_HOLD}, R7.WORK_ORDER_ON_HOLD),
        ({"order_state": OrderState.CLOSED}, R7.WORK_ORDER_CLOSED),
        ({"order_state": OrderState.DRAFT}, R7.STATE_NOT_ALLOWED),
        ({"serial_live": False}, R7.SERIAL_CANCELLED),
        ({"serial_live": None}, R7.SERIAL_CANCELLED),
        ({"package_released": False}, R7.PACKAGE_NOT_RELEASED),
        ({"package_released": None}, R7.PACKAGE_NOT_RELEASED),
        ({"tools_ready": (True, False)}, R7.TOOL_NOT_READY),
        ({"tools_ready": (True, None)}, R7.TOOL_NOT_READY),
        ({"machine_up": False}, R7.MACHINE_DOWN),
        ({"machine_up": None}, R7.MACHINE_DOWN),
        ({"batch_hold": start.Hold.ON_HOLD}, R7.BATCH_ON_QUALITY_HOLD),
        ({"batch_hold": start.Hold.UNKNOWN}, R7.QUALITY_HOLD_UNKNOWN),
        ({"lot_holds": (start.Hold.CLEAR, start.Hold.ON_HOLD)}, R7.LOT_ON_QUALITY_HOLD),
        ({"lot_holds": (start.Hold.UNKNOWN,)}, R7.QUALITY_HOLD_UNKNOWN),
        ({"material_accepted": False}, R7.MATERIAL_NOT_ACCEPTED),
        ({"material_accepted": None}, R7.MATERIAL_NOT_ACCEPTED),
        ({"transfer_received": False}, R7.TRANSFER_NOT_RECEIVED),
        ({"transfer_received": None}, R7.TRANSFER_NOT_RECEIVED),
        ({"units_waiting": 0}, R7.OUTPUT_EXCEEDS_INPUT),
        ({"units_waiting": None}, R7.OUTPUT_EXCEEDS_INPUT),
        ({"skill": start.Skill.NO_RECORD}, R7.SKILL_NOT_APPROVED),
        ({"skill": start.Skill.EXPIRED}, R7.SKILL_NOT_VALID),
        ({"skill": start.Skill.REVOKED}, R7.SKILL_NOT_VALID),
        ({"skill": start.Skill.LEARNER}, R7.SKILL_NOT_VALID),
        ({"skill": start.Skill.UNKNOWN}, R7.SKILL_NOT_VALID),
    ],
)
def test_every_row_of_8_1_stops_a_start(change: dict[str, Any], reason: R7) -> None:
    assert start.start_check(READY, RECOMMENDED) == start.StartCheck((), ())
    found = start.start_check(replace(READY, **change), APPROVED)
    assert found.blockers == (reason,) and not found.allowed


def test_dec_116_is_approved_as_a_and_still_a_policy_input() -> None:
    refused(lambda: start.start_check(READY, NOTHING_DECIDED), R7.START_RULE_NOT_APPROVED)
    for option in ("b", "c"):  # not what the employer chose
        refused(lambda o=option: start.start_check(READY, Policy({"DEC-116": o})), R7.START_RULE_NOT_APPROVED)  # type: ignore[misc]
    for plan in (False, None):
        found = start.start_check(replace(READY, plan_committed=plan), APPROVED)
        assert found.allowed and found.warnings == (R7.PLAN_NOT_COMMITTED,)


def test_a_later_delivery_that_waits_for_its_count_only_warns() -> None:
    """REV-2144, a reading that was not asked; ``MaterialRules.uncounted_stops_start`` is the strict one."""
    found = start.start_check(replace(READY, delivery_uncounted=True), APPROVED)
    assert found.allowed and found.warnings == (R7.MATERIAL_NOT_COUNTED,)


def test_returned_goods_need_no_material_and_no_open_order() -> None:
    facts = replace(
        READY,
        returned_goods=True,
        order_state=OrderState.CLOSED,
        material_accepted=None,
        delivery_uncounted=True,
        transfer_received=None,
        units_waiting=None,
        plan_committed=None,
    )
    assert start.start_check(facts, RECOMMENDED) == start.StartCheck((), ())
    assert start.start_check(replace(facts, tools_ready=(None,)), RECOMMENDED).blockers == (
        R7.TOOL_NOT_READY,
    )


# ------------------------------------------------------------------------------------------- offline
NOW = dt.datetime(2030, 4, 1, 12, 0, tzinfo=dt.UTC)  # synthetic
LIMITS = offline.Limits(dt.timedelta(minutes=7), dt.timedelta(hours=30))  # synthetic, no factory value


def minutes(n: float) -> dt.timedelta:
    return dt.timedelta(minutes=n)


def event(seq: int, kind: str = "OUTPUT", activity: str = "act", **more: Any) -> offline.OfflineEvent:
    qty = 1 if kind in ("OUTPUT", "SCRAP") else None
    base = {"id": f"ev-{seq}", "device_time": NOW - minutes(60 - seq), "person": "op", "qty": qty}
    return offline.OfflineEvent(seq=seq, kind=kind, activity=activity, **{**base, **more})


OFFLINE_ON = Policy({**APPROVED.options, "DEC-018": "b"})  # NOT approved: the code stays, switched off


def sync(*events: offline.OfflineEvent, **more: Any) -> tuple[offline.SyncResult, list[Any]]:
    done: list[Any] = []

    def post(e: offline.OfflineEvent, at: dt.datetime) -> None:
        if e.qty == 99:
            refuse(R7.OUTPUT_EXCEEDS_INPUT)  # the online rules say no
        done.append((e.id, at))

    running = offline.Activity(offline.ActivityState.RUNNING, "op", NOW - minutes(90), NOW - minutes(90))
    given: dict[str, Any] = {
        "policy": OFFLINE_ON,
        "limits": LIMITS,
        "seen": offline.Seen({}, 0, ()),
        "activities": {"act": running, "act2": running},
        "person": "op",
        "device_revoked": False,
        "device_now": NOW,
        "server_now": NOW,
        "apply": post,
    }
    return offline.replay(events, **{**given, **more}), done


def answers(result: offline.SyncResult) -> list[tuple[str, str | None]]:
    return [(str(r.result), r.reason) for r in result.results]


def test_offline_events_run_in_device_order_with_the_clock_offset() -> None:
    result, done = sync(
        event(3, "RESUME"), event(1), event(2, "PAUSE"), event(4, "CLOSE"), device_now=NOW - minutes(5)
    )
    assert answers(result) == [("APPLIED", None)] * 4 and result.clock_offset == minutes(5)
    assert [i for i, _ in done] == ["ev-1", "ev-2", "ev-3", "ev-4"]
    assert done[0][1] == NOW - minutes(59) + minutes(5)


def test_offline_replay_has_one_effect_for_ever() -> None:
    first = event(1)
    seen = offline.Seen({first.id: first.content()}, 1, ())
    result, done = sync(first, seen=seen)
    assert answers(result) == [("DUPLICATE", None)] and done == []
    result, done = sync(event(1, qty=2), seen=seen)
    assert answers(result) == [("REJECTED", R7.IDEMPOTENCY_PAYLOAD_MISMATCH)] and done == []
    result, done = sync(first, first)
    assert [r.result for r in result.results] == ["APPLIED", "DUPLICATE"] and len(done) == 1
    # the posting key is the device_event_id: even two syncs at the same time post once
    f = Floor(CHAIN)
    for _ in range(2):
        f.book.output(f.b, "cut", 1, key=first.id)
    assert f.batch.intake("cut") == 1


def test_without_limits_every_offline_event_waits_for_the_supervisor() -> None:
    for limits in (offline.Limits(), replace(LIMITS, age=None), replace(LIMITS, clock_error=None)):
        result, done = sync(event(1), event(2, activity="act2"), limits=limits)
        assert answers(result) == [("CONFLICT", R7.OFFLINE_LIMITS_NOT_SET)] * 2 and done == []


@pytest.mark.parametrize(
    ("events", "more", "expected"),
    [
        ([event(1)], {"device_now": NOW - minutes(8)}, ("CONFLICT", R7.OFFLINE_TIME_IMPLAUSIBLE)),
        ([event(1, device_time=NOW + minutes(1))], {}, ("CONFLICT", R7.OFFLINE_TIME_IMPLAUSIBLE)),
        ([event(1, device_time=NOW - minutes(95))], {}, ("CONFLICT", R7.OFFLINE_TIME_IMPLAUSIBLE)),
        ([event(1)], {"server_now": NOW + minutes(1800), "device_now": NOW + minutes(1800)},
         ("CONFLICT", R7.OFFLINE_TIME_IMPLAUSIBLE)),  # too old
        ([event(1, "RESUME")], {}, ("CONFLICT", R7.OFFLINE_ACTIVITY_CHANGED)),
        ([event(1, activity="unknown")], {}, ("CONFLICT", R7.OFFLINE_ACTIVITY_CHANGED)),
        ([event(1)], {"seen": offline.Seen({}, 5, ())}, ("CONFLICT", R7.OFFLINE_OUT_OF_ORDER)),
        ([event(1)], {"seen": offline.Seen({}, 0, ("act",))}, ("CONFLICT", R7.OFFLINE_EARLIER_CONFLICT)),
        ([event(1, qty=99)], {}, ("CONFLICT", R7.OUTPUT_EXCEEDS_INPUT)),
        ([event(1, qty=None)], {}, ("REJECTED", R7.INVALID)),
        ([event(1, "PAUSE", qty=1)], {}, ("REJECTED", R7.INVALID)),
        ([event(1, "SPLIT")], {}, ("REJECTED", R7.INVALID)),
        ([event(1, person="someone")], {}, ("REJECTED", R7.OFFLINE_ACTOR_MISMATCH)),
        ([event(1)], {"device_revoked": True}, ("REJECTED", R7.DEVICE_REVOKED)),
    ],
)  # fmt: skip
def test_offline_classification(events: Any, more: dict[str, Any], expected: tuple[str, str]) -> None:
    result, done = sync(*events, **more)
    assert answers(result) == [expected] and done == []


def test_one_conflict_holds_back_the_rest_of_its_activity_only() -> None:
    result, done = sync(event(1, qty=99), event(2), event(3, activity="act2"), event(4, "CLOSE"))
    assert [r.result for r in result.results] == ["CONFLICT", "CONFLICT", "APPLIED", "CONFLICT"]
    assert [i for i, _ in done] == ["ev-3"]


def test_rev_0934_offline_scrap_in_a_section_says_where_the_unit_stood() -> None:
    f = Floor(SHARED)
    f.out("cut", 10)
    f.out("stamp", 4)

    def post(e: offline.OfflineEvent, _at: dt.datetime) -> None:
        f.book.scrap(f.b, "paint", e.qty or 0, key=e.id, passed=e.passed)

    result, _ = sync(event(1, "SCRAP"), event(2, "SCRAP", "act2", passed=("stamp",)), apply=post)
    assert answers(result) == [("CONFLICT", R7.UNIT_POSITION_UNCLEAR), ("APPLIED", None)]
    assert f.book.entries[-1].withdrawn == (("stamp", "asm"),)
    # the place is part of the content; its order is not
    one, two = (event(3, "SCRAP", passed=p) for p in (("a", "b"), ("b", "a")))
    assert one.content() == two.content() != event(3, "SCRAP", passed=()).content()
    assert event(3, "SCRAP", passed=()).content() != event(3, "SCRAP").content()
    result, done = sync(event(1, passed=("stamp",)))  # only scrap has a place
    assert answers(result) == [("REJECTED", R7.INVALID)] and done == []


def test_offline_work_is_a_decision() -> None:
    refused(lambda: sync(event(1), policy=NOTHING_DECIDED), R7.OFFLINE_RULE_NOT_APPROVED)
    refused(lambda: sync(event(1), policy=APPROVED), R7.OFFLINE_NOT_ALLOWED)  # (a), APPROVED


# -------------------------------------------------------------------------------- calibration, locks
D1, D2, D3 = dt.date(2030, 1, 10), dt.date(2030, 2, 10), dt.date(2030, 3, 10)  # synthetic
PASS1, PASS2 = Calibration(D1, True, D3), Calibration(D2, True, D3)
FAIL1, FAIL2 = Calibration(D1, False, None), Calibration(D2, False, None)


@pytest.mark.parametrize(
    ("records", "today", "state"),
    [
        ([], D2, "NEVER_CALIBRATED"),
        ([PASS2], D1, "NEVER_CALIBRATED"),  # dated in the future
        ([PASS1], D2, "VALID"),
        ([PASS1], D3, "VALID"),  # the last day counts
        ([PASS1], D3 + dt.timedelta(1), "EXPIRED"),
        ([PASS1, FAIL2], D2, "FAILED"),
        ([PASS1, FAIL2], D3 + dt.timedelta(1), "FAILED"),  # above EXPIRED
        ([FAIL1, PASS2], D2, "VALID"),
        ([FAIL1, PASS1], D2, "FAILED"),  # REV-0920: same day
        ([PASS1, FAIL1, PASS2], D2, "VALID"),
        ([PASS1, Calibration(D1, True, D1)], D2, "EXPIRED"),  # two PASS on one day: the shorter
    ],
)
def test_calibration_state(records: list[Calibration], today: dt.date, state: str) -> None:
    assert calibration_state(records, today) == state == calibration_state(records[::-1], today)


def test_calibration_records_are_checked() -> None:
    refused(lambda: Calibration(D1, True, None), R7.INVALID)
    refused(lambda: Calibration(D1, False, D2), R7.INVALID)
    refused(lambda: Calibration(D2, True, D1), R7.INVALID)


def test_rev_0916_one_lock_order_for_everybody() -> None:
    a, b, c = (uuid.UUID(int=n) for n in (1, 2, 2**100))
    order = lock_order(work_order_ids=[b], work_batch_ids=[c, a, c, b])
    assert order == ((ORDER_TABLE, b), (BATCH_TABLE, a), (BATCH_TABLE, b), (BATCH_TABLE, c))
    assert lock_order(work_batch_ids=[a, c]) == lock_order(work_batch_ids=[c, a])
