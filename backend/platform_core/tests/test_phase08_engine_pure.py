"""PHASE_08 / 08.3 (work-ahead) pure rules: grade comparison (DEC-019 Q1), permit match, what is left of a
permit, lot eligibility (= PHASE_06 today), the NCR / CAPA guards, the state machines (= LIFECYCLES of 0057),
refusal reasons (golden + planned contract), gates and the shape of every command. SYNTHETIC values only."""

from __future__ import annotations

import ast
import datetime as dt
import inspect
import itertools
import json
import random
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest

from platform_core.engine.errors import EngineContractError, ErrorCode
from platform_core.engine.events import CATALOGUE
from platform_core.quality import commands, gates, machines, pure, refusals
from platform_core.quality.pure import (
    ActionFacts,
    GoodsFacts,
    GradeAnswer,
    GradeFacts,
    LineRequirement,
    PermitFacts,
)
from platform_core.quality.refusals import GATE_REASON, R8, REASON_CODE
from platform_core.quality.services import (
    blocked,
    capa,
    defects,
    dispositions,
    grades,
    holds,
    inspections,
    lots,
    ncr,
    permits,
    records,
    returns,
    sampling,
    standards,
    uploads,
)
from platform_core.warehouse import pure as p6
from platform_core.warehouse.refusals import R6

from .phase08_world import planned, planned_block

GOLDEN = Path(__file__).parent / "golden" / "phase08_refusals.golden.json"
SERVICES = (grades, standards, sampling, defects, ncr, capa, permits, inspections, dispositions, records,
holds,
            returns, blocked, lots, uploads)  # fmt: skip
T0 = dt.datetime(2030, 5, 1, 8, tzinfo=dt.UTC)
T1 = dt.datetime(2030, 6, 1, 8, tzinfo=dt.UTC)
RANKED = {c: GradeFacts(c, "PRODUCT", "APPROVED", r) for c, r in pure.DECIDED_PRODUCT_GRADES.items()}


# ------------------------------------------------------------------------------------------- grades
def test_decided_order_of_the_product_grades() -> None:
    assert dict(pure.DECIDED_PRODUCT_GRADES) == {"A+": 1, "A": 2, "B": 3, "C": 4}


@pytest.mark.parametrize(("required", "actual"), list(itertools.product("A+ A B C".split(), repeat=2)))
def test_q1_same_or_higher_passes_lower_needs_a_permit(required: str, actual: str) -> None:
    order = ["A+", "A", "B", "C"]
    want = GradeAnswer.ALLOWED if order.index(actual) <= order.index(required) else GradeAnswer.PERMIT_NEEDED
    got = pure.compare_grades(RANKED[required], RANKED[actual])
    assert (got.answer, got.reason) == (want, None)


def test_comparison_is_total_and_transitive_over_any_ranked_grades() -> None:
    many = [GradeFacts(i, "PRODUCT", "APPROVED", r) for i, r in enumerate((1, 2, 2, 5, 9, 100))]
    ok = {(x.id, y.id): pure.compare_grades(x, y).answer for x in many for y in many}
    assert GradeAnswer.REFUSED not in ok.values()
    allowed = GradeAnswer.ALLOWED
    for x, y, z in itertools.product(many, repeat=3):
        assert ok[x.id, y.id] == allowed or ok[y.id, x.id] == allowed
        if ok[x.id, y.id] == ok[y.id, z.id] == allowed:
            assert ok[x.id, z.id] == allowed


@pytest.mark.parametrize(
    ("bad", "reason"),
    [
        (GradeFacts(9, "PRODUCT", "APPROVED", None), R8.GRADE_NOT_RANKED),
        (GradeFacts(9, "PRODUCT", "PROPOSED", 1), R8.QUALITY_GRADE_NOT_ELIGIBLE),
        (GradeFacts(9, "PRODUCT", "RETIRED", 1), R8.QUALITY_GRADE_NOT_ELIGIBLE),
        (GradeFacts(9, "MATERIAL", "APPROVED", None), R8.QUALITY_GRADE_NOT_ELIGIBLE),
        (GradeFacts(9, "PRODUCT", "SYN-UNKNOWN", 1), R8.QUALITY_GRADE_NOT_ELIGIBLE),
    ],
)
def test_what_cannot_be_compared_is_refused_on_both_sides(bad: GradeFacts, reason: R8) -> None:
    good = RANKED["A"]
    for pair in ((bad, good), (good, bad)):
        assert pure.compare_grades(*pair) == pure.GradeComparison(GradeAnswer.REFUSED, reason)


def test_an_unknown_grade_is_refused() -> None:
    assert pure.compare_grades(None, RANKED["A"]).reason == R8.REQUIRED_GRADE_NOT_MAPPED
    assert pure.compare_grades(RANKED["A"], None).reason == R8.QUALITY_GRADE_NOT_ELIGIBLE


# ------------------------------------------------------------------------------------------- permit
def _permit(**over: Any) -> PermitFacts:
    data: dict[str, Any] = {
        "kind": "GRADE_DIFFERENCE",
        "state": "APPROVED",
        "serial_id": "s",
        "unit": "PIECE",
        "required_grade_id": "A+",
        "accepted_grade_id": "B",
        "spec_revision_id": "r",
        "technical_package_id": "p",
        "valid_from": T0,
        "valid_to": T1,
    }
    return PermitFacts(**{**data, **over})


def _goods(**over: Any) -> GoodsFacts:
    data: dict[str, Any] = {
        "serial_id": "s",
        "unit": "PIECE",
        "required_grade_id": "A+",
        "actual_grade_id": "B",
        "spec_revision_id": "r",
        "technical_package_id": "p",
    }
    return GoodsFacts(**{**data, **over})


def test_permit_matches_exactly_its_goods() -> None:
    assert pure.permit_refusal(_permit(), _goods(), T0) is None
    assert pure.permit_refusal(_permit(spec_revision_id=None), _goods(spec_revision_id=None), T0) is None
    for name in ("serial_id", "unit", "required_grade_id", "actual_grade_id", "spec_revision_id",
                 "technical_package_id"):  # fmt: skip
        for other in ("other", None):
            got = pure.permit_refusal(_permit(), _goods(**{name: other}), T0)
            assert got == R8.DEVIATION_DOES_NOT_MATCH, (name, other)
    # DEC-019 Q6: a permit for B never covers the grade between (A)
    assert pure.permit_refusal(_permit(), _goods(actual_grade_id="A"), T0) == R8.DEVIATION_DOES_NOT_MATCH
    no_revision = _permit(spec_revision_id=None, technical_package_id=None)
    assert pure.permit_refusal(no_revision, _goods(), T0) == R8.DEVIATION_DOES_NOT_MATCH
    other_kind = _permit(kind="APPEARANCE_CHANGE")
    assert pure.permit_refusal(other_kind, _goods(), T0) == R8.DEVIATION_DOES_NOT_MATCH


def test_permit_is_valid_only_while_approved_and_inside_its_window() -> None:
    tick = dt.timedelta(microseconds=1)
    for now, good in ((T0 - tick, False), (T0, True), (T1 - tick, True), (T1, False)):
        assert (pure.permit_refusal(_permit(), _goods(), now) is None) == good, now
    for state in machines.PERMIT.states - {"APPROVED"}:
        assert pure.permit_refusal(_permit(state=state), _goods(), T0) == R8.DEVIATION_NOT_VALID


def test_remaining_quantity_formula() -> None:
    assert pure.remaining_quantity(10, []) == 10
    assert pure.remaining_quantity(10, [(4, "RELEASED", 0), (3, "WITHDRAWN", 0), (8, "HELD", 2)]) == 0
    with pytest.raises(EngineContractError):
        pure.remaining_quantity(10, [(11, "RELEASED", 0)])
    for bad in ((0, []), (5, [(0, "RELEASED", 0)]), (5, [(-1, "WITHDRAWN", 0)]), (5, [(2, "RELEASED", 3)])):
        with pytest.raises(EngineContractError):
            pure.remaining_quantity(*bad)


def test_remaining_quantity_is_never_negative_whatever_happens() -> None:
    """Property: releases and withdrawals through ``release_refusal`` keep 0 <= left <= permitted."""
    rnd = random.Random(803)  # noqa: S311 - reproducible test data
    for _ in range(300):
        permitted = rnd.randint(1, 30)
        rows: list[tuple[int, str, int]] = []
        for _ in range(25):
            if rows and rnd.random() < 0.3:
                i = rnd.randrange(len(rows))
                rows[i] = (rows[i][0], "WITHDRAWN", 0)
            else:
                q = rnd.randint(1, 12)
                before = pure.remaining_quantity(permitted, rows)
                reason = pure.release_refusal(
                    RANKED["A+"], _goods(), RANKED["B"], q, T0, permit=_permit(), permitted=permitted,
                    releases=rows,
                )  # fmt: skip
                assert (reason is None) == (q <= before)
                if reason is None:
                    rows.append((q, "RELEASED", 0))
                else:
                    assert reason == R8.DEVIATION_QUANTITY_EXCEEDED
            assert 0 <= pure.remaining_quantity(permitted, rows) <= permitted


def test_release_needs_the_named_permit_only_for_a_lower_grade() -> None:
    high = _goods(required_grade_id="B", actual_grade_id="A+")
    assert pure.release_refusal(RANKED["B"], high, RANKED["A+"], 1, T0) is None
    low = pure.release_refusal(RANKED["A+"], _goods(), RANKED["B"], 1, T0)
    assert low == R8.DEVIATION_PERMIT_NOT_NAMED
    unknown = _goods(required_grade_id=None)
    assert pure.release_refusal(None, unknown, RANKED["B"], 1, T0) == R8.REQUIRED_GRADE_NOT_MAPPED
    with pytest.raises(EngineContractError):  # grades that are not those of the goods are a program error
        pure.release_refusal(RANKED["A"], _goods(), RANKED["B"], 1, T0)


def test_a_critical_defect_releases_nothing() -> None:
    """DEC-149."""
    kinds = ("RELEASED", "REWORK", "HOLD", "SCRAP")
    for n in range(1, 5):
        for some in itertools.combinations(kinds, n):
            want = R8.CRITICAL_DEFECT_HOLDS_WORK if "RELEASED" in some else None
            assert (pure.critical_refusal(True, some), pure.critical_refusal(False, some)) == (want, None)


# ------------------------------------------------------------------------------------------- lots
def test_eligible_answers_exactly_as_phase06_today() -> None:
    day = dt.date(2030, 5, 1)
    seen = set()
    for mat, status, grade, exp, owner, cust, kind, want in itertools.product(
        ("m", "x"),
        ("RELEASED", "QUARANTINE", "ON_HOLD", "REJECTED"),
        (None, "SYN-G1", " SYN-G1 ", "SYN-G2"),
        (None, day, day - dt.timedelta(days=1)),
        ("COMPANY", "CUSTOMER_SUPPLIED"),
        (None, "c"),
        ("LOT", "UNLOTTED"),
        (None, "", "SYN-G1"),
    ):
        lot = p6.LotFacts(id="lot", material_id=mat, quality_status=status, grade_text=grade, expiry_date=exp,
                          owner_kind=owner, owner_customer_id=cust, lot_kind=kind)  # fmt: skip
        mine = pure.eligible(lot, LineRequirement("m", want, "c", day))
        line = p6.LineFacts("m", want, "c")
        theirs = p6.lot_refusal(lot, line, day)
        assert (mine.value if mine else None) == (theirs.value if theirs else None)
        seen.add(mine)
    assert seen == {None, *pure.LotRefusal}
    assert {R6(r.value) for r in pure.LotRefusal}  # every value is a reason of PHASE_06


def test_a_later_grade_rule_never_lets_an_ungraded_lot_pass() -> None:
    day = dt.date(2030, 5, 1)
    lot = p6.LotFacts(id="lot", material_id="m", quality_status="RELEASED", grade_text=None, expiry_date=None,
                      owner_kind="COMPANY", owner_customer_id=None, lot_kind="LOT")  # fmt: skip
    line = LineRequirement("m", "SYN-G1", None, day)
    assert pure.eligible(lot, line, grade_rule=lambda _r, _l: True) == pure.LotRefusal.LOT_GRADE_INELIGIBLE


# ------------------------------------------------------------------------------------------- machines
def test_machines_are_the_lifecycles_of_the_database_guard() -> None:
    db = import_module("platform_core.migrations.0801_phase08_quality_core_guards").LIFECYCLES
    product = import_module("platform_core.migrations.0805_phase08_product_quality_guards").LIFECYCLES
    assert {t for t, _c in product} == {m.name for m in machines.PRODUCT}
    db = {**db, **product}
    assert {t for t, _c in db} == {m.name for m in (*machines.ALL, *machines.PRODUCT)}
    edges = import_module("platform_core.migrations.0807_phase08_incoming_inspection")._EDGES
    (lot,) = machines.LOT
    assert set(edges) == {f"{a}>{b}" for a, ends in lot.transitions.items() for b in ends} | {">DRAFT"}
    assert machines.INITIAL[lot.name] == "DRAFT"
    for m in (*machines.ALL, *machines.PRODUCT):
        edges = {f">{machines.INITIAL[m.name]}"} | {f"{s}>{d}" for s, ds in m.transitions.items() for d in ds}
        assert edges == {e for (t, _c), es in db.items() if t == m.name for e in es}, m.name


def test_every_state_is_reachable_and_leads_to_an_end() -> None:
    for m in machines.ALL:
        ends = {s for s in m.states if not m.transitions.get(s)}
        assert ends, m.name

        def reach(start: str, m: Any = m) -> set[str]:
            seen, todo = {start}, [start]
            while todo:
                for d in m.transitions.get(todo.pop(), ()):
                    if d not in seen:
                        seen.add(d)
                        todo.append(d)
            return seen

        assert reach(machines.INITIAL[m.name]) == set(m.states), m.name
        for s in m.states:
            assert reach(s) & ends, (m.name, s)


# ------------------------------------------------------------------------------------------- NCR / CAPA
def _advance(case: str, acts: list[ActionFacts], rnd: random.Random) -> tuple[str, list[ActionFacts]]:
    """One random allowed command on a case, by the same rules as the services."""
    moves: list[Any] = []
    for i, a in enumerate(acts):
        for dst in machines.CAPA.transitions.get(a.state, ()):
            if dst != "APPROVED":
                moves.append(("act", i, dst))
    failed = [a.id for a in acts if pure.may_answer(acts, a.id) is None]
    if case == "INVESTIGATED" or (case == "ACTION_APPROVED" and pure.may_reopen_plan(acts)):
        moves += [("plan", f, None) for f in [None, *failed]]
    if case == "INVESTIGATED" and any(a.state == "PLANNED" for a in acts):
        moves.append(("approve", None, None))
    move: tuple[str, Any, Any] = rnd.choice(moves) if moves else ("none", None, None)
    kind, ref, to = move
    if kind == "act":
        a = acts[ref]
        acts = [*acts[:ref], ActionFacts(a.id, to, a.supersedes, a.was_approved), *acts[ref + 1 :]]
    elif kind == "plan":
        case, acts = "INVESTIGATED", [*acts, ActionFacts(len(acts), "PLANNED", ref)]
    elif kind == "approve":
        case = "ACTION_APPROVED"
        acts = [
            ActionFacts(a.id, "APPROVED", a.supersedes, True) if a.state == "PLANNED" else a for a in acts
        ]
    return case, acts


def _finish(case: str, acts: list[ActionFacts]) -> bool:
    """A person who always takes the good way out can close the case (REV-1202: never a dead end)."""
    for _ in range(60):
        if case == "ACTION_APPROVED" and pure.verify_refusal(acts) is None:
            return True
        open_ones = [i for i, a in enumerate(acts) if a.state in ("APPROVED", "DONE")]
        failed = [a.id for a in acts if pure.may_answer(acts, a.id) is None]
        if open_ones:
            i, a = open_ones[0], acts[open_ones[0]]
            dst = "DONE" if a.state == "APPROVED" else "EFFECTIVE"
            acts = [*acts[:i], ActionFacts(a.id, dst, a.supersedes, True), *acts[i + 1 :]]
        elif failed or not any(a.state in ("PLANNED", "EFFECTIVE") for a in acts):
            if case != "INVESTIGATED" and not pure.may_reopen_plan(acts):
                return False
            case, acts = (
                "INVESTIGATED",
                [*acts, ActionFacts(len(acts), "PLANNED", failed[0] if failed else None)],
            )
        elif case == "INVESTIGATED":
            if not any(a.state == "PLANNED" for a in acts):  # the plan needs a PLANNED action
                acts = [*acts, ActionFacts(len(acts), "PLANNED")]
            case = "ACTION_APPROVED"
            acts = [
                ActionFacts(a.id, "APPROVED", a.supersedes, True) if a.state == "PLANNED" else a for a in acts
            ]
        else:
            return False
    return False


def test_a_case_never_reaches_a_dead_end() -> None:
    rnd = random.Random(8031)  # noqa: S311 - reproducible test data
    for _ in range(400):
        case = "INVESTIGATED"
        acts: list[ActionFacts] = []
        for _ in range(rnd.randint(0, 14)):
            case, acts = _advance(case, acts, rnd)
            assert _finish(case, acts), (case, acts)


def test_verify_rule() -> None:
    def a(i: int, state: str, sup: int | None = None) -> ActionFacts:
        return ActionFacts(i, state, sup, True)

    assert pure.verify_refusal([]) == R8.CAPA_ACTION_MISSING
    assert pure.verify_refusal([a(1, "CANCELLED")]) == R8.CAPA_ACTION_MISSING
    assert pure.verify_refusal([a(1, "DONE")]) == R8.CAPA_NOT_EFFECTIVE
    # N8-6: a preventive action alone neither gets a plan approved nor closes a case
    prevent = ActionFacts(1, "EFFECTIVE", None, True, "PREVENTIVE")
    assert pure.verify_refusal([prevent]) == R8.CAPA_ACTION_MISSING
    assert pure.verify_refusal([prevent, a(2, "CANCELLED")]) == R8.CAPA_ACTION_MISSING
    assert pure.verify_refusal([prevent, a(2, "EFFECTIVE")]) is None
    assert not pure.has_live_corrective([prevent, a(2, "CANCELLED"), a(3, "NOT_EFFECTIVE")])
    assert pure.has_live_corrective([a(1, "PLANNED")])
    assert pure.verify_refusal([a(1, "EFFECTIVE"), a(2, "APPROVED")]) == R8.CAPA_NOT_EFFECTIVE
    assert pure.verify_refusal([a(1, "NOT_EFFECTIVE"), a(2, "EFFECTIVE")]) == R8.CAPA_ACTION_NOT_ANSWERED
    assert pure.verify_refusal([a(1, "NOT_EFFECTIVE"), a(2, "CANCELLED", 1)]) == R8.CAPA_ACTION_NOT_ANSWERED
    assert pure.verify_refusal([a(1, "NOT_EFFECTIVE"), a(2, "EFFECTIVE", 1)]) is None
    mixed = [a(1, "APPROVED"), a(2, "NOT_EFFECTIVE")]
    assert pure.verify_refusal(mixed) == pure.verify_refusal(mixed[::-1]) == R8.CAPA_ACTION_NOT_ANSWERED
    chain = [a(1, "NOT_EFFECTIVE"), a(2, "NOT_EFFECTIVE", 1), a(3, "EFFECTIVE", 2), a(4, "CANCELLED")]
    assert pure.verify_refusal(chain) is None


# ------------------------------------------------------------------------------------------- reasons, gates
def test_reasons_are_pinned_and_agree_with_the_planned_contract() -> None:
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert golden["reasons"] == {r.value: str(REASON_CODE[r]) for r in sorted(R8, key=lambda x: x.value)}
    assert golden["gates"] == {d: r.value for d, r in sorted(GATE_REASON.items())}
    contract = planned_block()["refusal_reasons"]
    listed = {reason: code for code, reasons in contract.items() for reason in reasons}
    for r in R8:
        assert listed.get(r.value) == str(REASON_CODE[r]), r


def test_only_the_decided_gate_is_open_and_every_gate_names_one_decision() -> None:
    assert set(gates.APPROVED_GATES) == {"DEC-019-Q6", "N8-2", "N8-3", "N8-4", "N8-5", "N8-6"}
    assert "2026-12-24 08:13 UTC (DEC-151 APPROVED, option a)" in gates.APPROVED_GATES["N8-4"]
    assert "2026-12-24 04:36 UTC (DEC-150 APPROVED, option a)" in gates.APPROVED_GATES["N8-5"]
    # a default of DEC-068 is open, but never an approval
    assert not gates.PROVISIONAL_GATES  # DEC-149 was one until 2026-12-24 08:23 UTC
    assert gates.APPROVED_GATES["N8-2"].startswith("DEC-149 APPROVED, option a") and gates.is_open("N8-2")
    assert "2026-12-24 08:23 UTC" in gates.APPROVED_GATES["N8-2"]
    assert "2026-12-23 10:32 UTC" in gates.APPROVED_GATES["N8-6"]
    assert "2026-12-23 06:31 UTC" in gates.APPROVED_GATES["N8-3"]
    # no approved table: all of them; a table never asks for more than there is
    assert [pure.least_inspected(20, n) for n in (None, 5, 50)] == [20, 5, 20]
    reference = gates.APPROVED_GATES["DEC-019-Q6"]
    assert "employer card, 2026-12-23 04:34 UTC" in reference and "two different people" in reference
    assert set(gates.IMPLEMENTED) == set(GATE_REASON) - set(gates.APPROVED_GATES) - set(
        gates.PROVISIONAL_GATES
    )
    assert "NOT approved" in gates.IMPLEMENTED_LABEL
    used = {g for gs in gates.OPERATION_GATES.values() for g in gs} | set(gates.CONDITIONAL_GATES.values())
    assert used == set(GATE_REASON) and len(set(GATE_REASON.values())) == len(GATE_REASON)
    for gate, reason in GATE_REASON.items():
        exc = refusals.error(reason)
        assert exc.code == ErrorCode.RULE_NOT_APPROVED and gate in exc.detail
        assert (getattr(exc, "decision_id", None) or "") == ("DEC-019" if gate.startswith("DEC-019") else "")
    with pytest.raises(ValueError):
        gates.is_open("DEC-019")


# ------------------------------------------------------------------------------------------- commands
def _commands() -> dict[str, Any]:
    out = {}
    for module in SERVICES:
        for name, fn in vars(module).items():
            if inspect.isfunction(fn) and fn.__module__ == module.__name__ and not name.startswith("_"):
                if "idempotency_key" in inspect.signature(fn).parameters:
                    out[name] = fn
    return out


def test_every_command_hashes_all_its_arguments_and_is_an_operation_of_the_contract() -> None:
    operations = set()
    for name, fn in _commands().items():
        tree = ast.parse(inspect.getsource(fn)).body[0]
        assert isinstance(tree, ast.FunctionDef)
        body = tree.body[1:] if ast.get_docstring(tree) else tree.body
        assert ast.unparse(body[0]) == "arguments = dict(locals())", name
        last = ast.unparse(body[-1])
        assert last.startswith("return run('") and ", arguments, work" in last, name
        operations.add(last.split("'")[1])
    assert operations == set(commands.PERMISSION)
    # one operation of the contract, two kinds of inspection: a product or a material lot
    shared = {"recordInspectionMeasurement", "recordInspectionDefect", "attachInspectionEvidence",
              "submitInspection", "cancelInspection"}  # fmt: skip
    assert len(_commands()) == len(operations) + len(shared) and shared <= operations
    api = {
        op["operationId"]: op
        for path in planned()["paths"].values()
        for op in path.values()
        if isinstance(op, dict) and "operationId" in op
    }
    for operation, permission in commands.PERMISSION.items():
        assert api[operation]["x-aleekhan-permission"] == permission, operation


def test_quality_events_are_ids_and_states_only() -> None:
    allowed = {"id", "spec_id", "sample_plan_id", "ncr_id", "serial_id", "status", "state", "inspection_id",
               "qc_submission_id", "release_record_id", "material_lot_id"}  # fmt: skip
    specs = [CATALOGUE.get(t) for t in CATALOGUE.as_dict() if t.startswith("quality.")]
    assert len(specs) == 84
    for spec in specs:
        assert spec is not None and set(spec.versions[1]) <= allowed, spec
