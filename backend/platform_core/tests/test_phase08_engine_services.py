"""PHASE_08 / 08.3 domain engine (work-ahead) - use cases on the test database, no HTTP. Every command goes
through ``World.do``: audit + event written, replay without a second effect, every changed argument 422.
Permissions and open gates exist only through the fixtures of ``phase08_world``. SYNTHETIC values only."""

from __future__ import annotations

import datetime as dt
import inspect
import time
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from django.db import transaction
from django.db.models.functions import Now

from platform_core.commercial.models import CustomerOrderLine
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase06_factories as f6
from platform_core.devtools import phase08_factories as f8
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.engine.context import db_now
from platform_core.engine.errors import EngineContractError, IdempotencyKeyRequired, PreconditionRequired
from platform_core.engine.events import CATALOGUE
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.quality import commands, gates
from platform_core.quality.models import (
    QualityCapaAction,
    QualityDefect,
    QualityDefectReport,
    QualityDeviationPermit,
    QualityDeviationPermitApproval,
    QualityGrade,
    QualityNcr,
    QualityNcrTransition,
    QualitySamplePlan,
    QualitySamplePlanRevision,
    QualitySpec,
    QualitySpecCharacteristic,
    QualitySpecGradeCriterion,
    QualitySpecRevision,
)
from platform_core.quality.refusals import GATE_REASON, R8
from platform_core.quality.services import (
    capa,
    defects,
    grades,
    holds,
    ncr,
    permits,
    reads,
    sampling,
    standards,
)
from platform_core.warehouse import holds as p6_holds
from platform_core.warehouse.models import MaterialLot, QualityHold

from .phase08_world import ALL_GATES, NOTE, World, open_gates, refused, world
from .test_phase08_engine_pure import _commands

pytestmark = pytest.mark.django_db
DAY = dt.timedelta(days=1)
CHAR = {"characteristic_no": 1, "name_fa": NOTE, "kind": "MEASURED", "lower": "1.5", "target": "2",
        "upper": "2.5", "uom": "SYN"}  # fmt: skip
RULE = {"rule_no": 1, "quantity_from": 1, "quantity_to": 10, "sample_size": 2}


@pytest.fixture
def w() -> World:
    return world()


@pytest.fixture
def opened(w: World, monkeypatch: pytest.MonkeyPatch) -> World:
    open_gates(monkeypatch, *ALL_GATES)
    return w


def files(who: Who, n: int = 1) -> list[str]:
    return [str(f8.clean_file(who.user).pk) for _ in range(n)]


# ------------------------------------------------------------------------------------------ permission, gates
def _attempts(w: World, who: Who) -> dict[str, Callable[[], Any]]:
    """One valid call of every operation that a gate closes, on records in the right state."""
    material = f8.grade(applies_to="MATERIAL")
    plan = f8.submit(f8.sample_plan_revision(method="FULL_INSPECTION"))
    planned = f8.investigated()
    f8.action(planned)
    ready = f8.investigated()
    act = f8.action(ready)
    f8.approve_plan(ready)
    act.refresh_from_db()
    f8.check(f8.complete(act))
    done_case = f8.investigated()
    done = f8.action(done_case)
    running = f8.action(done_case, 2)
    f8.approve_plan(done_case)
    done.refresh_from_db()
    f8.complete(done)
    running.refresh_from_db()
    g = f8.product_grades()
    ser = f8.a_serial()
    standard = _standard_of(ser.customer, g["A"])
    low = f8.submit(
        f8.permit(g["A"], g["B"], serial=ser, spec_revision=standard, valid_to=db_now() + DAY,
                  valid_from=db_now() - DAY, customer_consent_document_revision=None)
    )  # fmt: skip
    other = f8.submit(f8.permit())
    return {
        "approveQualityGrade": lambda: w.call(grades.approve_grade, who, material, note=NOTE),
        "approveDefectCode": lambda: w.call(
            defects.approve_defect, who, f8.defect(approved=False), note=NOTE
        ),
        "approveSamplePlanRevision": lambda: w.call(
            sampling.approve_sample_plan_revision, who, plan, note=NOTE
        ),
        "approveNcrAction": lambda: w.call(ncr.approve_action_plan, who, planned, note=NOTE),
        "verifyNcr": lambda: w.call(
            ncr.verify_ncr, who, ready, note=NOTE, evidence_document_revision_ids=files(who)
        ),
        "closeNcr": lambda: w.call(
            ncr.close_ncr, who, ready, note=NOTE, evidence_document_revision_ids=files(who),
            verification_acknowledged=True,
        ),
        "cancelApprovedCapaAction": lambda: w.call(capa.cancel_approved_action, who, running, reason=NOTE),
        "recordCapaEffectiveness": lambda: w.call(
            capa.check_effectiveness, who, done, result="EFFECTIVE", note=NOTE,
            evidence_document_revision_ids=files(who),
        ),
        "approveDeviationPermit": lambda: w.call(permits.approve_permit, who, low, capacity="QA", note=NOTE),
        "approveDeviationPermit/kind": lambda: w.call(
            permits.approve_permit, who, other, capacity="QA", note=NOTE
        ),
    }  # fmt: skip


GATE_OF = {
    "approveQualityGrade": "DEC-019-Q2-MATERIAL",
    "approveDeviationPermit/kind": "N8-8",
}
# decided (N8-3, N8-6) or provisionally open (N8-2: DEC-149): a second person acts, no gate is in the way
DECIDED = {"approveDefectCode", "approveSamplePlanRevision", "approveNcrAction", "verifyNcr", "closeNcr",
           "cancelApprovedCapaAction", "recordCapaEffectiveness"}  # fmt: skip
CLOSED_GATES = sorted(set(ALL_GATES) - set(gates.APPROVED_GATES) - set(gates.PROVISIONAL_GATES))
# test_phase08_product_engine.py
PRODUCT = {op for op, names in gates.OPERATION_GATES.items() if names == ("N8-5",)}


def test_closed_gates_refuse_with_their_own_decision_and_write_nothing(w: World) -> None:
    gated = set(gates.OPERATION_GATES) | {op for op, _c in gates.CONDITIONAL_GATES}
    assert {name.partition("/")[0] for name in GATE_OF} == gated - DECIDED - PRODUCT
    assert set(GATE_OF.values()) == set(CLOSED_GATES)
    for name, attempt in _attempts(w, w.a).items():
        if name == "approveDeviationPermit":  # decided (DEC-019 Q6): past the gate, the file is missing
            refused(attempt, R8.DEVIATION_CONSENT_MISSING)
            continue
        if name == "closeNcr":  # verifyNcr ran just before on the same object: past the gate, old version
            refused(attempt, code="VERSION_CONFLICT")
            continue
        if name in DECIDED:
            attempt()
            continue
        gate = GATE_OF[name]
        exc = refused(attempt, GATE_REASON[gate])
        assert gate in exc.detail, name


@pytest.mark.parametrize("gate", CLOSED_GATES)
def test_an_open_gate_opens_no_other(w: World, monkeypatch: pytest.MonkeyPatch, gate: str) -> None:
    open_gates(monkeypatch, gate)
    for name, attempt in _attempts(w, w.a).items():
        if name == "approveDeviationPermit":
            refused(attempt, R8.DEVIATION_CONSENT_MISSING)  # its own decision is made (DEC-019 Q6)
        elif name == "closeNcr":  # verifyNcr ran just before on the same object: past the gate, old version
            refused(attempt, code="VERSION_CONFLICT")
        elif name in DECIDED:
            attempt()
        elif GATE_OF[name] != gate:
            refused(attempt, GATE_REASON[GATE_OF[name]])
        else:
            attempt()


def test_the_gate_of_a_grade_permit_still_works_when_the_decision_is_taken_back(
    w: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gates, "APPROVED_GATES", {})
    g = f8.product_grades()
    p = f8.submit(f8.permit(g["A"], g["B"]))
    refused(
        lambda: w.call(permits.approve_permit, w.a, p, capacity="QA", note=NOTE),
        R8.DEVIATION_POLICY_NOT_DECIDED,
    )


def test_roles_outside_the_quality_matrix_reach_nothing_in_the_product() -> None:
    """Without the test seed: 403 on every command and read; the owner reads and decides nothing (DEC-003)."""
    who = holder("engineering_approver", "planning_manager", "production_manager", "management_viewer")
    out = World.__new__(World)
    g = f8.grade("A")
    refused(lambda: out.call(grades.approve_grade, who, g, note=NOTE), code="ACCESS_DENIED")
    refused(lambda: out.call(defects.create_defect_report, who, description_fa=NOTE), code="ACCESS_DENIED")
    refused(lambda: out.call(permits.revoke_permit, who, f8.permit(), reason=NOTE), code="ACCESS_DENIED")
    for kind in reads.READS:
        refused(lambda k=kind: reads.list_records(who.caller, k), code="ACCESS_DENIED")  # type: ignore[misc]
    owner = holder("owner_admin")
    refused(lambda: out.call(grades.approve_grade, owner, g, note=NOTE), code="ACCESS_DENIED")


def test_every_command_asks_its_permission_first(w: World) -> None:
    for name, fn in _commands().items():
        blank = {
            p.name: None
            for p in inspect.signature(fn).parameters.values()
            if p.name not in ("caller", "idempotency_key", "request_id")
        }
        if name == "complete_action":
            blank["capa_action_id"] = uuid.uuid4()  # type: ignore[assignment]
        refused(
            lambda f=fn, b=blank: f(w.nobody.caller, **b, idempotency_key=uuid.uuid4()),  # type: ignore[misc]
            code="ACCESS_DENIED",
        )


def test_step_up_key_and_version_are_required(w: World) -> None:
    g = f8.grade("A")
    stale = holder("quality_manager", mfa=False)
    refused(lambda: w.call(grades.approve_grade, stale, g, note=NOTE), code="MFA_REQUIRED")
    with pytest.raises(IdempotencyKeyRequired):
        w.call(grades.approve_grade, w.a, g, note=NOTE, idempotency_key=None)
    with pytest.raises(PreconditionRequired):
        w.call(grades.approve_grade, w.a, g, note=NOTE, expected_version=None)
    refused(
        lambda: w.call(grades.approve_grade, w.a, g, note=NOTE, expected_version=99), code="VERSION_CONFLICT"
    )
    refused(lambda: w.call(grades.approve_grade, w.a, g, note=NOTE, expected_version=True), R8.INVALID)
    refused(lambda: grades.approve_grade(w.a.caller, uuid.uuid4(), note=NOTE, expected_version=1,
                                         idempotency_key=uuid.uuid4()), code="NOT_FOUND")  # fmt: skip


def test_a_refused_command_does_not_use_up_its_key(w: World) -> None:
    g, key = f8.grade("A"), uuid.uuid4()
    refused(lambda: w.call(grades.approve_grade, w.a, g, note="x", idempotency_key=key), R8.INVALID)
    assert w.call(grades.approve_grade, w.a, g, note=NOTE, idempotency_key=key).state == "APPROVED"


def test_a_command_inside_an_outer_transaction_rolls_back_with_it(w: World) -> None:
    g, before = f8.grade("A"), OutboxEvent.objects.count()
    with pytest.raises(RuntimeError), transaction.atomic():
        w.call(grades.approve_grade, w.a, g, note=NOTE)
        raise RuntimeError("SYNTHETIC")
    g.refresh_from_db()
    assert g.status == "PROPOSED" and OutboxEvent.objects.count() == before


def test_locks_are_taken_in_one_order_only(w: World) -> None:
    case = f8.investigated()
    act = f8.action(case)
    c = commands.Command(w.a.caller, None, "test")  # type: ignore[arg-type]
    with transaction.atomic():
        c.lock(QualityCapaAction, act.pk)
        with pytest.raises(EngineContractError):
            c.lock(QualityNcr, case.pk)


# ------------------------------------------------------------------------------------------- grades
def test_product_grades_are_the_decided_four(w: World) -> None:
    for code, rank in {"A+": 1, "A": 2, "B": 3, "C": 4}.items():
        out = w.do(grades.propose_grade, w.m, code=code, name_fa=NOTE, applies_to="PRODUCT", rank=rank)
        g = QualityGrade.objects.get(pk=out.id)
        refused(lambda g=g: w.call(grades.approve_grade, w.m, g, note=NOTE), R8.APPROVER_IS_MAKER)  # type: ignore[misc]
        assert w.do(grades.approve_grade, w.a, g, note=NOTE).state == "APPROVED"
    undecided: list[tuple[str, int | None]] = [("D", 5), ("A", 1), ("A", None), ("a", 2), ("SYN", 1)]
    for code, place in undecided:
        refused(
            lambda c=code, r=place: w.call(  # type: ignore[misc]
                grades.propose_grade, w.m, code=c, name_fa=NOTE, applies_to="PRODUCT", rank=r
            ),
            R8.PRODUCT_GRADE_NOT_DECIDED,
        )
    refused(
        lambda: w.call(grades.propose_grade, w.m, code="A", name_fa=NOTE, applies_to="PRODUCT", rank=2),
        R8.CODE_ALREADY_EXISTS,
    )


def test_an_undecided_product_code_from_elsewhere_is_never_approved(w: World) -> None:
    g = f8.grade("SYN-X", rank=1)
    refused(lambda: w.call(grades.approve_grade, w.a, g, note=NOTE), R8.PRODUCT_GRADE_NOT_DECIDED)


def test_material_grade_has_no_rank_and_waits_for_its_list(w: World) -> None:
    def propose(**kw: Any) -> Any:
        return w.do(grades.propose_grade, w.m, code="SYN-MG", name_fa=NOTE, applies_to="MATERIAL", **kw)

    refused(lambda: propose(rank=1), R8.MATERIAL_GRADE_HAS_NO_RANK)
    g = QualityGrade.objects.get(pk=propose().id)
    refused(lambda: w.call(grades.approve_grade, w.a, g, note=NOTE), R8.GRADE_POLICY_NOT_DECIDED)


def test_retiring_a_grade(w: World) -> None:
    g = f8.approve_code(f8.grade("SYN-R", rank=9, maker=w.m.user))
    refused(lambda: w.call(grades.retire_grade, w.m, g, reason=NOTE), R8.APPROVER_IS_MAKER)
    assert w.do(grades.retire_grade, w.a, g, reason=NOTE).state == "RETIRED"
    refused(lambda: w.call(grades.retire_grade, w.a, g, reason=NOTE), R8.STATE_NOT_ALLOWED)


def test_rev1241_a_decided_grade_is_never_retired(w: World) -> None:
    for g in f8.product_grades().values():
        refused(lambda g=g: w.call(grades.retire_grade, w.a, g, reason=NOTE), R8.GRADE_IS_DECIDED)  # type: ignore[misc]
        assert QualityGrade.objects.get(pk=g.pk).status == "APPROVED"


def test_rev1241_a_grade_that_an_approved_standard_uses_is_not_retired(w: World) -> None:
    """Also while the standard has not started yet; the material list has the same rule."""
    product = f8.approve_code(f8.grade("SYN-U", rank=9))
    material = f8.approve_code(f8.grade("SYN-U", applies_to="MATERIAL"))
    now = _standard_of(f2.customer(), product)
    later = f8.spec_revision(f8.spec(subject="MATERIAL", material=f6.material()[0]))
    f8.criterion(later, material)
    f8.approve_revision(f8.submit(later), effective_from=db_now() + DAY)
    for g, r in ((product, now), (material, later)):
        refused(lambda g=g: w.call(grades.retire_grade, w.a, g, reason=NOTE), R8.GRADE_IN_USE)  # type: ignore[misc]
        w.do(standards.retire_spec_revision, w.a, r, reason=NOTE)
        assert w.do(grades.retire_grade, w.a, g, reason=NOTE).state == "RETIRED"


# ------------------------------------------------------------------------------------------- standards
def _draft(w: World, grade: QualityGrade, s: QualitySpec | None = None, **over: Any) -> QualitySpecRevision:
    s = s or f8.spec()
    data: dict[str, Any] = {
        "characteristics": [CHAR],
        "grade_criteria": [{"grade_id": str(grade.pk), "characteristic_no": 1, "criterion_fa": NOTE}],
        "change_reason": NOTE,
    }
    out = w.do(standards.create_spec_revision, w.m, s, **{**data, **over})
    return QualitySpecRevision.objects.get(pk=out.id)


def test_a_standard_from_draft_to_the_next_revision(w: World) -> None:
    g = f8.product_grades()["A"]
    customer = f2.customer()
    out = w.do(
        standards.create_spec, w.m, code="SYN-QS-1", title_fa=NOTE, subject="PRODUCT", customer_id=customer.pk
    )
    s = QualitySpec.objects.get(pk=out.id)
    refused(lambda: standards.approved_standard(w.m.caller, customer_id=customer.pk), R8.NO_APPROVED_SPEC)
    r1 = _draft(w, g, s)
    w.do(
        standards.update_spec_revision,
        w.o,
        r1,
        changes={"characteristics": [{**CHAR, "name_fa": NOTE + "2"}]},
    )
    assert QualitySpecCharacteristic.objects.get(spec_revision=r1).name_fa.endswith("2")
    assert QualitySpecGradeCriterion.objects.get(spec_revision=r1).characteristic is not None  # kept
    w.do(standards.submit_spec_revision, w.m, r1, note=NOTE)
    for who in (w.m, w.o):  # the author and somebody who only edited the draft
        refused(
            lambda who=who: w.call(standards.approve_spec_revision, who, r1, note=NOTE),  # type: ignore[misc]
            R8.APPROVER_IS_MAKER,
        )
        refused(
            lambda who=who: w.call(standards.reject_spec_revision, who, r1, reason=NOTE),  # type: ignore[misc]
            R8.APPROVER_IS_MAKER,
        )
    refused(
        lambda: w.call(standards.update_spec_revision, w.m, r1, changes={"change_reason": NOTE}),
        R8.SPEC_REVISION_IMMUTABLE,
    )
    w.do(standards.approve_spec_revision, w.a, r1, note=NOTE)
    found = standards.approved_standard(w.m.caller, customer_id=customer.pk)
    assert found.pk == r1.pk and found.revision_no == 1

    r2 = _draft(w, g, s)
    r3 = _draft(w, g, s)
    for r in (r2, r3):
        w.do(standards.submit_spec_revision, w.m, r, note=NOTE)
    w.do(standards.approve_spec_revision, w.a, r3, note=NOTE)
    r1.refresh_from_db()
    assert (r1.status, r2.revision_no, r3.revision_no) == ("SUPERSEDED", 2, 3)
    refused(
        lambda: w.call(standards.approve_spec_revision, w.a, r2, note=NOTE), R8.REVISION_OLDER_THAN_APPROVED
    )
    w.do(standards.reject_spec_revision, w.a, r2, reason=NOTE)
    w.do(standards.retire_spec_revision, w.a, r3, reason=NOTE)
    refused(lambda: standards.approved_standard(w.m.caller, customer_id=customer.pk), R8.NO_APPROVED_SPEC)


def test_a_standard_without_criteria_is_never_submitted_nor_approved(w: World) -> None:
    r = _draft(w, f8.product_grades()["A"], grade_criteria=[])
    refused(lambda: w.call(standards.submit_spec_revision, w.m, r, note=NOTE), R8.SPEC_WITHOUT_CRITERIA)
    forced = f8.submit(r)
    refused(lambda: w.call(standards.approve_spec_revision, w.a, forced, note=NOTE), R8.SPEC_WITHOUT_CRITERIA)


def test_no_fallback_to_another_standard(w: World) -> None:
    g = f8.product_grades()["A"]
    mine, other = f2.customer(), f2.customer()
    line = f8.a_serial().style_revision.style.product.product_type
    for s in (f8.spec(customer=other), f8.spec(customer=mine, product_class=line)):
        r = f8.spec_revision(s)
        f8.criterion(r, g)
        f8.approve_revision(f8.submit(r), effective_from=Now())

    def ask(**kw: Any) -> QualitySpecRevision:
        return standards.approved_standard(w.m.caller, customer_id=mine.pk, **kw)

    refused(ask, R8.NO_APPROVED_SPEC)  # the one for a product type is not the one for all products
    assert ask(product_class_id=line.pk).spec.customer_id == mine.pk


def test_effective_from_never_lies_in_the_past_and_is_respected(w: World) -> None:
    g = f8.product_grades()["A"]
    r = _draft(w, g)
    w.do(standards.submit_spec_revision, w.m, r, note=NOTE)
    refused(
        lambda: w.call(standards.approve_spec_revision, w.a, r, note=NOTE, effective_from=db_now() - DAY),
        R8.INVALID,
    )
    w.do(standards.approve_spec_revision, w.a, r, note=NOTE, effective_from=db_now() + DAY)
    refused(
        lambda: standards.approved_standard(w.m.caller, customer_id=r.spec.customer_id), R8.NO_APPROVED_SPEC
    )


def test_rev1245_a_customer_changes_the_level_of_his_standard_without_a_gap(w: World) -> None:
    g = f8.product_grades()["A"]
    customer, kind = f2.customer(), f2.product_type()
    whole = _standard_of(customer, g)
    typed = _submitted(w, g, f8.spec(customer=customer, product_class=kind))
    start = db_now() + dt.timedelta(seconds=3)
    approve: dict[str, Any] = {"note": NOTE, "effective_from": start}
    refused(lambda: w.call(standards.approve_spec_revision, w.a, typed, **approve), R8.SPEC_LEVEL_CONFLICT)
    retire = standards.retire_spec_revision
    for wrong in (db_now() - DAY, db_now()):
        refused(lambda t=wrong: w.call(retire, w.a, whole, reason=NOTE, effective_to=t), R8.INVALID)  # type: ignore[misc]
    out = w.do(retire, w.a, whole, reason=NOTE, effective_to=start)
    assert out.state == "APPROVED" and QualitySpecRevision.objects.get(pk=whole.pk).effective_to == start
    w.do(standards.approve_spec_revision, w.a, typed, **approve)
    # the end cannot move into the period of the new standard
    late = db_now() + DAY
    refused(lambda: w.call(retire, w.a, whole, reason=NOTE, effective_to=late), R8.SPEC_LEVEL_CONFLICT)

    def in_force() -> Any:
        return standards.approved_standard(w.m.caller, customer_id=customer.pk, product_class_id=kind.pk).pk

    assert in_force() == whole.pk
    time.sleep(max(0.0, (start - db_now()).total_seconds() + 0.05))
    assert in_force() == typed.pk
    refused(lambda: w.call(retire, w.a, whole, reason=NOTE, effective_to=late), R8.STATE_NOT_ALLOWED)


def test_rev1243_who_only_submitted_does_not_decide(opened: World) -> None:
    """The submitter neither wrote nor edited the record here."""
    w = opened
    g = f8.product_grades()
    r = f8.spec_revision()
    f8.criterion(r, g["A"])
    f8.submit(r, w.o.user)
    refused(lambda: w.call(standards.approve_spec_revision, w.o, r, note=NOTE), R8.APPROVER_IS_MAKER)
    refused(lambda: w.call(standards.reject_spec_revision, w.o, r, reason=NOTE), R8.APPROVER_IS_MAKER)
    f8.approve_revision(r)
    refused(lambda: w.call(standards.retire_spec_revision, w.o, r, reason=NOTE), R8.APPROVER_IS_MAKER)
    p = f8.submit(f8.permit(valid_from=db_now() - DAY, valid_to=db_now() + DAY), w.o.user)
    refused(lambda: w.call(permits.approve_permit, w.o, p, capacity="QA", note=NOTE), R8.APPROVER_IS_MAKER)
    refused(lambda: w.call(permits.reject_permit, w.o, p, reason=NOTE), R8.APPROVER_IS_MAKER)
    f8.approve_permit(p)
    refused(lambda: w.call(permits.revoke_permit, w.o, p, reason=NOTE), R8.APPROVER_IS_MAKER)
    s = f8.submit(f8.sample_plan_revision(method="FULL_INSPECTION"), w.o.user)
    refused(lambda: w.call(sampling.approve_sample_plan_revision, w.o, s, note=NOTE), R8.APPROVER_IS_MAKER)
    refused(lambda: w.call(sampling.reject_sample_plan_revision, w.o, s, reason=NOTE), R8.APPROVER_IS_MAKER)


def test_rev1243_an_older_sampling_revision_is_not_approved_after_a_newer_one(opened: World) -> None:
    w = opened
    old = f8.submit(f8.sample_plan_revision(method="FULL_INSPECTION"))
    new = f8.submit(f8.sample_plan_revision(old.sample_plan, 2, method="FULL_INSPECTION"))
    w.do(sampling.approve_sample_plan_revision, w.a, new, note=NOTE)
    refused(
        lambda: w.call(sampling.approve_sample_plan_revision, w.a, old, note=NOTE),
        R8.REVISION_OLDER_THAN_APPROVED,
    )


def test_rev1242_text_and_times_that_no_database_takes_are_refused(w: World) -> None:
    broken = "x\ud800y"
    refused(
        lambda: w.call(grades.propose_grade, w.m, code="A", name_fa=broken, applies_to="PRODUCT", rank=2),
        R8.INVALID,
    )
    refused(lambda: w.call(ncr.update_ncr, w.m, f8.ncr(), changes={broken: "x"}), R8.INVALID)
    g = f8.product_grades()
    west = dt.datetime(9999, 12, 31, 23, 59, 59, tzinfo=dt.timezone(-dt.timedelta(hours=12)))
    for name, value in (
        ("valid_to", "9999-12-31T23:59:59-12:00"),
        ("valid_to", west),
        ("valid_to", "2200-01-01T00:00:00Z"),
        ("valid_from", "0001-01-01T00:00:00+14:00"),
        ("valid_from", "1999-12-31T23:59:59Z"),
    ):
        serial = f8.a_serial()
        used = _standard_of(serial.customer, g["A"])
        refused(
            lambda n=name, v=value, s=serial, u=used: _permit(  # type: ignore[misc]
                w, g, serial=s, spec_revision_id=u.pk, **{n: v}
            ),
            R8.INVALID,
        )


def _submitted(w: World, g: QualityGrade, s: QualitySpec) -> QualitySpecRevision:
    r = _draft(w, g, s)
    w.do(standards.submit_spec_revision, w.m, r, note=NOTE)
    return r


def _windows(s: QualitySpec) -> dict[int, tuple[str, Any, Any]]:
    rows = QualitySpecRevision.objects.filter(spec=s)
    return {r.revision_no: (r.status, r.effective_from, r.effective_to) for r in rows}


def test_a_later_revision_leaves_no_gap(w: World) -> None:
    g = f8.product_grades()["A"]
    s = f8.spec()

    def approve(start: Any = None) -> QualitySpecRevision:
        r = _submitted(w, g, s)
        w.do(standards.approve_spec_revision, w.a, r, note=NOTE, effective_from=start)
        return r

    def in_force() -> int:
        return standards.approved_standard(w.m.caller, customer_id=s.customer_id).revision_no

    approve()
    first = _windows(s)[1][1]
    later, soon = db_now() + 2 * DAY, db_now() + DAY
    r2 = approve(later)
    assert _windows(s) == {1: ("APPROVED", first, later), 2: ("APPROVED", later, None)} and in_force() == 1

    # the scheduled one is withdrawn: the first keeps running without an end
    w.do(standards.retire_spec_revision, w.a, r2, reason=NOTE)
    assert _windows(s) == {1: ("APPROVED", first, None), 2: ("RETIRED", later, later)} and in_force() == 1

    # an earlier start replaces a scheduled one, a start now replaces everything
    approve(later)
    approve(soon)
    now = _windows(s)
    assert now[1] == ("APPROVED", first, soon) and now[3] == ("SUPERSEDED", later, later)
    assert now[4] == ("APPROVED", soon, None) and in_force() == 1
    approve()
    now = _windows(s)
    start = now[5][1]
    assert now[1] == ("SUPERSEDED", first, start) and now[4] == ("SUPERSEDED", soon, soon)
    assert now[5] == ("APPROVED", start, None) and in_force() == 5


def test_rev1260_retiring_a_scheduled_revision_gives_the_earlier_one_its_own_end_back(w: World) -> None:
    g = f8.product_grades()["A"]
    retire = standards.retire_spec_revision

    def approve(s: QualitySpec, start: Any = None) -> QualitySpecRevision:
        r = _submitted(w, g, s)
        w.do(standards.approve_spec_revision, w.a, r, note=NOTE, effective_from=start)
        return r

    def end(r: QualitySpecRevision) -> Any:
        return QualitySpecRevision.objects.get(pk=r.pk).effective_to

    t1, t2, t3 = (db_now() + n * DAY for n in (1, 2, 3))
    # (1) a planned end stays, whether the successor starts at that time or before it
    for start in (t2, t1):
        s = f8.spec()
        first = approve(s)
        w.do(retire, w.a, first, reason=NOTE, effective_to=t2)
        second = approve(s, start)
        assert end(first) == start
        w.do(retire, w.a, second, reason=NOTE)
        assert end(first) == t2
    # (2) an open one stays open, although the successor had a planned end; that end lies after its start
    s = f8.spec()
    first, second = approve(s), approve(s, t1)
    for wrong in (t1, t1 - DAY / 2):
        refused(lambda t=wrong, r=second: w.call(retire, w.a, r, reason=NOTE, effective_to=t), R8.INVALID)  # type: ignore[misc]
    w.do(retire, w.a, second, reason=NOTE, effective_to=t3)
    w.do(retire, w.a, second, reason=NOTE)
    assert end(first) is None
    # (3) three in a row: the middle one goes, the first runs until the third; then that goes too
    second, third = approve(s, t1), approve(s, t2)
    second.refresh_from_db()  # approving the third gave it an end
    w.do(retire, w.a, second, reason=NOTE)
    assert end(first) == t2
    w.do(retire, w.a, third, reason=NOTE)
    assert end(first) is None


def test_rev1283_a_refused_retirement_says_what_to_do(w: World) -> None:
    """Revision 1 is open, 2 follows with a planned end, then a standard per product type starts."""
    g = f8.product_grades()["A"]
    whole = f8.spec()
    per_type = f8.spec(customer=whole.customer, product_class=f2.product_type())
    t1, t3 = db_now() + DAY, db_now() + 3 * DAY
    approve, retire = standards.approve_spec_revision, standards.retire_spec_revision
    first, second, of_type = _submitted(w, g, whole), _submitted(w, g, whole), None
    w.do(approve, w.a, first, note=NOTE)
    w.do(approve, w.a, second, note=NOTE, effective_from=t1)
    w.do(retire, w.a, second, reason=NOTE, effective_to=t3)
    of_type = _submitted(w, g, per_type)
    w.do(approve, w.a, of_type, note=NOTE, effective_from=t3)
    exc = refused(lambda: w.call(retire, w.a, second, reason=NOTE), R8.SPEC_LEVEL_CONFLICT)
    assert "give the revision before it an end" in exc.detail and "other level" in exc.detail
    first.refresh_from_db()  # the way that the text names
    w.do(retire, w.a, first, reason=NOTE, effective_to=t1)
    w.do(retire, w.a, second, reason=NOTE)
    first.refresh_from_db()
    assert (first.status, first.effective_to) == ("APPROVED", t1)


def test_a_scheduled_revision_takes_over_at_its_time_without_a_command(w: World) -> None:
    g = f8.product_grades()["A"]
    s = f8.spec()
    first, second = _submitted(w, g, s), _submitted(w, g, s)
    w.do(standards.approve_spec_revision, w.a, first, note=NOTE)
    start = db_now() + dt.timedelta(seconds=2)
    w.call(standards.approve_spec_revision, w.a, second, note=NOTE, effective_from=start)
    assert standards.approved_standard(w.m.caller, customer_id=s.customer_id).pk == first.pk
    time.sleep(max(0.0, (start - db_now()).total_seconds() + 0.05))
    assert standards.approved_standard(w.m.caller, customer_id=s.customer_id).pk == second.pk
    first.refresh_from_db()
    assert first.status == "APPROVED"  # its period is over; the next approval writes SUPERSEDED
    third = _submitted(w, g, s)
    w.do(standards.approve_spec_revision, w.a, third, note=NOTE)
    assert _windows(s)[1][0::2] == ("SUPERSEDED", start) and _windows(s)[2][0] == "SUPERSEDED"


def test_standard_input_and_database_refusals_have_reasons(w: World) -> None:
    g = f8.product_grades()
    c = f2.customer()

    def create(**kw: Any) -> Any:
        data = {
            "code": f"SYN-{uuid.uuid4().hex[:6]}",
            "title_fa": NOTE,
            "subject": "PRODUCT",
            "customer_id": c.pk,
        }
        return w.call(standards.create_spec, w.m, **{**data, **kw})

    refused(lambda: create(subject="MATERIAL", customer_id=None), R8.SUBJECT_REFERENCE_MISMATCH)
    refused(lambda: create(material_id=f6.material()[0].pk), R8.SUBJECT_REFERENCE_MISMATCH)
    refused(lambda: create(customer_id=None), R8.REQUIRED)  # DEC-019 Q3: no general standard
    refused(lambda: create(customer_id=uuid.uuid4()), code="NOT_FOUND")
    create()
    refused(create, R8.SPEC_SCOPE_ALREADY_EXISTS)
    # DECIDED (employer, 2026-12-23 04:32 UTC): one standard of the factory per material
    of_material = {"subject": "MATERIAL", "material_id": f6.material()[0].pk}
    refused(lambda: create(**of_material), R8.SUBJECT_REFERENCE_MISMATCH)
    made = create(**of_material, customer_id=None)
    assert QualitySpec.objects.get(pk=made.id).customer_id is None
    refused(lambda: create(**of_material, customer_id=None), R8.SPEC_SCOPE_ALREADY_EXISTS)

    def draft(**kw: Any) -> Any:
        data = {"characteristics": [CHAR], "grade_criteria": [], "change_reason": NOTE}
        return w.call(standards.create_spec_revision, w.m, f8.spec(), **{**data, **kw})

    refused(lambda: draft(characteristics=[{**CHAR, "lower": "3"}]), R8.LIMITS_NOT_ORDERED)
    refused(lambda: draft(characteristics=[CHAR, CHAR]), R8.INVALID)
    refused(lambda: draft(characteristics=[{**CHAR, "uom": None}]), R8.REQUIRED)
    refused(lambda: draft(characteristics=[{**CHAR, "syn_unknown": 1}]), R8.INVALID)
    refused(lambda: draft(characteristics=[{**CHAR, "lower": 1.5}]), R8.INVALID)  # float
    bad = [{"grade_id": str(g["A"].pk), "characteristic_no": 7, "criterion_fa": NOTE}]
    refused(lambda: draft(grade_criteria=bad), R8.INVALID)
    material = f8.grade(applies_to="MATERIAL")
    wrong = [{"grade_id": str(material.pk), "criterion_fa": NOTE}]
    refused(lambda: draft(grade_criteria=wrong), R8.SUBJECT_REFERENCE_MISMATCH)
    # approval rests on approved grades and an approved sampling plan
    r = f8.spec_revision(sample_plan_revision=f8.sample_plan_revision())
    f8.criterion(r, g["A"])
    f8.submit(r)
    refused(lambda: w.call(standards.approve_spec_revision, w.a, r, note=NOTE), R8.SAMPLE_PLAN_NOT_APPROVED)


# ------------------------------------------------------------------------------------------ sampling, defects
def test_sampling_plan(opened: World) -> None:
    w = opened
    out = w.do(sampling.create_sample_plan, w.m, code="SYN-SP", title_fa=NOTE)
    plan = QualitySamplePlan.objects.get(pk=out.id)

    def draft(rules: list[Any], method: str = "TABLE") -> QualitySamplePlanRevision:
        out = w.do(sampling.create_sample_plan_revision, w.m, plan, method=method, rules=rules,
                   source_reference_fa=NOTE, change_reason=NOTE)  # fmt: skip
        return QualitySamplePlanRevision.objects.get(pk=out.id)

    empty = draft([])
    refused(lambda: w.call(sampling.submit_sample_plan_revision, w.m, empty, note=NOTE), R8.SAMPLE_PLAN_EMPTY)
    overlap = [RULE, {**RULE, "rule_no": 2, "quantity_from": 5, "quantity_to": None}]
    refused(lambda: draft(overlap), R8.SAMPLE_RANGES_OVERLAP)
    refused(lambda: draft([{**RULE, "accept_max": 2, "reject_min": 2}]), R8.LIMITS_NOT_ORDERED)
    w.do(sampling.update_sample_plan_revision, w.o, empty, changes={"rules": [RULE]})
    w.do(sampling.submit_sample_plan_revision, w.m, empty, note=NOTE)
    refused(
        lambda: w.call(sampling.update_sample_plan_revision, w.m, empty, changes={"rules": []}),
        R8.SPEC_REVISION_IMMUTABLE,
    )
    for who in (w.m, w.o):
        refused(
            lambda who=who: w.call(sampling.approve_sample_plan_revision, who, empty, note=NOTE),  # type: ignore[misc]
            R8.APPROVER_IS_MAKER,
        )
    w.do(sampling.approve_sample_plan_revision, w.a, empty, note=NOTE)
    second, third = draft([RULE]), draft([RULE])
    for r in (second, third):
        w.do(sampling.submit_sample_plan_revision, w.m, r, note=NOTE)
    w.do(sampling.reject_sample_plan_revision, w.a, second, reason=NOTE)
    w.do(sampling.approve_sample_plan_revision, w.a, third, note=NOTE)
    empty.refresh_from_db()
    assert (empty.status, second.status, third.status) == ("SUPERSEDED", "REJECTED", "APPROVED")


def test_defect_master(opened: World) -> None:
    w = opened
    out = w.do(defects.propose_defect, w.m, code="SYN-DF", name_fa=NOTE, applies_to="BOTH", severity="MINOR")
    d = QualityDefect.objects.get(pk=out.id)
    w.do(defects.update_defect, w.o, d, changes={"severity": "MAJOR"})
    for who in (w.m, w.o):
        refused(lambda who=who: w.call(defects.approve_defect, who, d, note=NOTE), R8.APPROVER_IS_MAKER)  # type: ignore[misc]
    w.do(defects.approve_defect, w.a, d, note=NOTE)
    refused(
        lambda: w.call(defects.update_defect, w.m, d, changes={"severity": "MINOR"}), R8.STATE_NOT_ALLOWED
    )
    refused(lambda: w.call(defects.update_defect, w.m, d, changes={}), R8.REQUIRED)
    refused(lambda: w.call(defects.update_defect, w.m, d, changes={"code": "SYN"}), R8.INVALID)
    w.do(defects.retire_defect, w.a, d, reason=NOTE)
    assert d.status == "RETIRED"


def test_defect_reports(w: World) -> None:
    serial = f8.a_serial()

    def report(**kw: Any) -> QualityDefectReport:
        out = w.do(defects.create_defect_report, w.op, description_fa=NOTE, **kw)
        return QualityDefectReport.objects.get(pk=out.id)

    r = report(serial_id=serial.pk, evidence_document_revision_ids=files(w.op))
    foreign = str(f8.clean_file(user()).pk)
    refused(lambda: report(evidence_document_revision_ids=[foreign]), code="NOT_FOUND")
    dirty = str(f8.clean_file(w.op.user, clean=False).pk)
    refused(lambda: report(evidence_document_revision_ids=[dirty]), R8.EVIDENCE_NOT_CLEAN)

    triage = defects.triage_defect_report
    refused(lambda: w.call(triage, w.a, r, outcome="LINK_TO_NCR", note=NOTE), R8.REQUIRED)
    refused(lambda: w.call(triage, w.a, r, outcome="DISMISS", note=NOTE, ncr_id=f8.ncr().pk), R8.INVALID)
    refused(
        lambda: w.call(triage, w.a, r, outcome="LINK_TO_NCR", note=NOTE, ncr_id=f8.ncr().pk),
        R8.SUBJECT_REFERENCE_MISMATCH,
    )
    w.do(triage, w.a, r, outcome="LINK_TO_NCR", note=NOTE, ncr_id=f8.ncr(serial).pk)
    refused(lambda: w.call(triage, w.a, r, outcome="DISMISS", note=NOTE), R8.STATE_NOT_ALLOWED)
    assert w.do(triage, w.a, report(), outcome="DISMISS", note=NOTE).state == "DISMISSED"


# ------------------------------------------------------------------------------------------- NCR / CAPA
def _case(w: World, **over: Any) -> QualityNcr:
    data = {"subject_kind": "SERIAL", "severity": "MINOR", "title_fa": NOTE, "description_fa": NOTE}
    if "material_lot_id" not in over:
        over.setdefault("serial_id", f8.a_serial().pk)
    return QualityNcr.objects.get(pk=w.do(ncr.create_ncr, w.m, **{**data, **over}).id)


def _plan(w: World, case: QualityNcr, **over: Any) -> QualityCapaAction:
    data = {"kind": "CORRECTIVE", "description_fa": NOTE, "owner_user_id": w.op.pk}
    out = w.do(capa.create_action, w.m, case, **{**data, **over})
    assert out.related["ncr_id"] == str(case.pk)
    return QualityCapaAction.objects.get(pk=out.id)


def _act(w: World, a: QualityCapaAction, result: str, by: Who | None = None) -> None:
    by = by or w.a2
    a.refresh_from_db()
    w.do(capa.complete_action, w.op, a, note=NOTE, evidence_document_revision_ids=files(w.op))
    w.do(capa.check_effectiveness, by, a, result=result, note=NOTE,
         evidence_document_revision_ids=files(by))  # fmt: skip


def test_a_case_with_a_failed_and_an_impossible_action_is_closed(opened: World) -> None:
    w = opened
    case = _case(w, defect_ids=[str(f8.defect().pk)], affected_quantity="2", affected_uom="SYN")
    w.do(ncr.update_ncr, w.a2, case, changes={"severity": "MAJOR", "defect_ids": []})
    w.do(ncr.contain_ncr, w.m, case, containment_note=NOTE, no_hold_reason=NOTE)
    w.do(ncr.investigate_ncr, w.m, case, root_cause_fa=NOTE, evidence_document_revision_ids=files(w.m))
    refused(lambda: w.call(ncr.approve_action_plan, w.a, case, note=NOTE), R8.CAPA_ACTION_MISSING)
    first, lost = _plan(w, case), _plan(w, case)
    dropped = _plan(w, case)
    w.do(capa.update_action, w.o, first, changes={"due_at": "2030-05-01T08:00:00+00:00"})
    w.do(capa.cancel_action, w.m, dropped, reason=NOTE)
    for who in (w.m, w.o, w.a2):  # who planned, who edited the action, who edited the case
        refused(lambda who=who: w.call(ncr.approve_action_plan, who, case, note=NOTE), R8.APPROVER_IS_MAKER)  # type: ignore[misc]
    w.do(ncr.approve_action_plan, w.a, case, note=NOTE)
    refused(lambda: _plan(w, case), R8.STATE_NOT_ALLOWED)  # nothing failed yet
    first.refresh_from_db()
    lost.refresh_from_db()
    refused(
        lambda: w.call(capa.update_action, w.m, first, changes={"kind": "PREVENTIVE"}), R8.STATE_NOT_ALLOWED
    )
    refused(lambda: w.call(capa.cancel_action, w.a2, lost, reason=NOTE), R8.STATE_NOT_ALLOWED)
    refused(lambda: w.call(capa.cancel_approved_action, w.m, lost, reason=NOTE), R8.APPROVER_IS_MAKER)

    _act(w, first, "NOT_EFFECTIVE", w.a)  # not w.a2, who edited the case (REV-1281)
    verify: dict[str, Any] = {"note": NOTE, "evidence_document_revision_ids": files(w.a)}
    refused(lambda: w.call(ncr.verify_ncr, w.a, case, **verify), R8.CAPA_ACTION_NOT_ANSWERED)
    w.do(capa.cancel_approved_action, w.a, lost, reason=NOTE)

    answer = _plan(w, case, supersedes_action_id=str(first.pk))
    case.refresh_from_db()
    assert case.state == "INVESTIGATED" and case.action_plan_approved_by_id is None
    refused(lambda: _plan(w, case, supersedes_action_id=str(first.pk)), R8.CAPA_ALREADY_ANSWERED)
    refused(lambda: _plan(w, case, supersedes_action_id=str(answer.pk)), R8.STATE_NOT_ALLOWED)
    w.do(ncr.approve_action_plan, w.a, case, note=NOTE)
    refused(lambda: w.call(ncr.verify_ncr, w.a, case, **verify), R8.CAPA_NOT_EFFECTIVE)
    _act(w, answer, "EFFECTIVE", w.a)

    close: dict[str, Any] = {**verify, "verification_acknowledged": True}
    refused(lambda: w.call(ncr.close_ncr, w.a, case, **close), R8.NCR_NOT_VERIFIED)
    refused(
        lambda: w.call(ncr.verify_ncr, w.a, case, note=NOTE, evidence_document_revision_ids=[]),
        R8.NCR_EVIDENCE_MISSING,
    )
    w.do(ncr.verify_ncr, w.a, case, **verify)
    refused(
        lambda: w.call(ncr.close_ncr, w.a, case, **{**close, "verification_acknowledged": False}), R8.REQUIRED
    )
    refused(  # REV-1285: the engine itself asks for a file
        lambda: w.call(ncr.close_ncr, w.a, case, **{**close, "evidence_document_revision_ids": []}),
        R8.NCR_EVIDENCE_MISSING,
    )
    w.do(ncr.close_ncr, w.a, case, note=NOTE, evidence_document_revision_ids=files(w.a),
         verification_acknowledged=True)  # fmt: skip
    assert case.state == "CLOSED"
    steps = list(
        QualityNcrTransition.objects.filter(ncr=case).order_by("pk").values_list("to_state", flat=True)
    )
    assert steps.count("ACTION_APPROVED") == 2 and steps[-1] == "CLOSED"
    link: dict[str, Any] = {"outcome": "LINK_TO_NCR", "note": NOTE, "ncr_id": case.pk}
    late = f8.defect_report()
    refused(lambda: w.call(defects.triage_defect_report, w.a, late, **link), R8.STATE_NOT_ALLOWED)


def test_who_acted_never_checks_verifies_or_cancels(opened: World) -> None:
    w = opened
    case = f8.investigated()
    mine = f8.action(case, owner=w.a.user)
    f8.approve_plan(case)
    mine.refresh_from_db()
    refused(lambda: w.call(capa.cancel_approved_action, w.a, mine, reason=NOTE), R8.CANCELLER_IS_ACTION_OWNER)
    w.do(capa.complete_action, w.o, mine, note=NOTE, evidence_document_revision_ids=files(w.o))
    for who in (w.a, w.o):  # the owner, and who did it for him
        refused(
            lambda who=who: w.call(  # type: ignore[misc]
                capa.check_effectiveness, who, mine, result="EFFECTIVE", note=NOTE,
                evidence_document_revision_ids=files(who),
            ),
            R8.VERIFIER_IS_ACTION_OWNER,
        )  # fmt: skip
    w.do(capa.check_effectiveness, w.a2, mine, result="EFFECTIVE", note=NOTE,
         evidence_document_revision_ids=files(w.a2))  # fmt: skip
    for who in (w.a, w.o):
        refused(
            lambda who=who: w.call(  # type: ignore[misc]
                ncr.verify_ncr, who, case, note=NOTE, evidence_document_revision_ids=files(who)
            ),
            R8.VERIFIER_IS_ACTION_OWNER,
        )


def test_n86_a_preventive_action_alone_does_not_close_a_case(w: World) -> None:
    """No gate is opened here: the decision is in the product."""
    case = f8.investigated()
    prevent = _plan(w, case, kind="PREVENTIVE")
    refused(lambda: w.call(ncr.approve_action_plan, w.a, case, note=NOTE), R8.CAPA_ACTION_MISSING)
    correct = _plan(w, case)
    w.do(ncr.approve_action_plan, w.a, case, note=NOTE)
    verify: dict[str, Any] = {"note": NOTE, "evidence_document_revision_ids": files(w.a)}
    refused(lambda: w.call(ncr.verify_ncr, w.a, case, **verify), R8.CAPA_NOT_EFFECTIVE)  # nothing done yet
    _act(w, prevent, "EFFECTIVE")
    correct.refresh_from_db()
    w.do(capa.cancel_approved_action, w.a, correct, reason=NOTE)
    refused(lambda: w.call(ncr.verify_ncr, w.a, case, **verify), R8.CAPA_ACTION_MISSING)
    again = _plan(w, case)
    case.refresh_from_db()
    w.do(ncr.approve_action_plan, w.a, case, note=NOTE)
    _act(w, again, "EFFECTIVE")
    w.do(ncr.verify_ncr, w.a, case, **verify)


def test_an_owner_completes_only_his_own_action(w: World) -> None:
    case = f8.investigated()
    his, other = f8.action(case, owner=w.op.user), f8.action(case, 2)
    f8.approve_plan(case)
    his.refresh_from_db()
    other.refresh_from_db()

    def complete(a: QualityCapaAction, **kw: Any) -> Any:
        return w.call(capa.complete_action, w.op, a, note=NOTE,
                      **{"evidence_document_revision_ids": files(w.op), **kw})  # fmt: skip

    refused(lambda: complete(other), code="NOT_FOUND")
    refused(lambda: complete(his, evidence_document_revision_ids=[]), R8.NCR_EVIDENCE_MISSING)
    assert complete(his).state == "DONE"


def test_containment_with_a_hold(opened: World) -> None:
    w = opened
    lot, _where, _entry = f6.received_lot()
    case = _case(w, subject_kind="MATERIAL_LOT", material_lot_id=lot.pk)
    assert case.required_grade_text is None
    contain = ncr.contain_ncr
    refused(lambda: w.call(contain, w.m, case, containment_note=NOTE), R8.NCR_CONTAINMENT_MISSING)
    foreign, _w2, _e2 = f6.received_lot()
    qa = holder("qa_inspector")

    def hold(lt: MaterialLot) -> Any:
        return p6_holds.apply_quality_hold(qa.caller, lot_id=lt.pk, reason=NOTE)

    refused(
        lambda: w.call(contain, w.m, case, containment_note=NOTE, quality_hold_id=hold(foreign).pk),
        R8.LOT_HOLD_NOT_ACTIVE,
    )
    h = hold(lot)
    on_serial = f8.ncr()
    refused(
        lambda: w.call(contain, w.m, on_serial, containment_note=NOTE, quality_hold_id=h.pk),
        R8.SUBJECT_REFERENCE_MISMATCH,
    )
    w.do(contain, w.m, case, containment_note=NOTE, quality_hold_id=h.pk)
    f8.investigate(case)
    act = f8.action(case)
    f8.approve_plan(case)
    act.refresh_from_db()
    f8.check(f8.complete(act))
    f8.verify(case)
    refused(
        lambda: w.call(ncr.close_ncr, w.a, case, note=NOTE, evidence_document_revision_ids=files(w.a),
                       verification_acknowledged=True),
        R8.NCR_HOLD_STILL_ACTIVE,
    )  # fmt: skip


def test_case_subject_and_defects(w: World) -> None:
    serial = f8.a_serial()
    for kind in ("WORK_BATCH", "QC_SUBMISSION"):
        refused(lambda k=kind: _case(w, subject_kind=k), R8.UPSTREAM_PHASE_NOT_AVAILABLE)  # type: ignore[misc]
    refused(lambda: _case(w, serial_id=None), R8.SUBJECT_REFERENCE_MISMATCH)
    refused(lambda: _case(w, material_lot_id=f6.received_lot()[0].pk), R8.SUBJECT_REFERENCE_MISMATCH)
    proposed = f8.defect(approved=False)
    refused(lambda: _case(w, defect_ids=[str(proposed.pk)]), R8.DEFECT_CODE_NOT_APPROVED)
    refused(lambda: _case(w, affected_quantity="1"), R8.REQUIRED)
    material = f8.defect(applies_to="MATERIAL")  # REV-1225
    refused(lambda: _case(w, defect_ids=[str(material.pk)]), R8.SUBJECT_REFERENCE_MISMATCH)
    case = _case(w, serial_id=serial.pk)
    text = CustomerOrderLine.objects.get(serial=serial).order.required_quality_requirement
    assert case.required_grade_text == ((text or "").strip() or None)
    f8.contain(case)
    refused(lambda: w.call(ncr.update_ncr, w.m, case, changes={"severity": "MAJOR"}), R8.STATE_NOT_ALLOWED)


# ------------------------------------------------------------------------------------------- permits
def _standard_of(customer: Any, g: QualityGrade) -> QualitySpecRevision:
    r = f8.spec_revision(f8.spec(customer=customer))
    f8.criterion(r, g)
    f8.approve_revision(f8.submit(r))
    return r


def _permit(
    w: World, g: dict[str, QualityGrade], *, serial: Any = None, **over: Any
) -> QualityDeviationPermit:
    serial = serial or f8.a_serial()
    data: dict[str, Any] = {
        "kind": "GRADE_DIFFERENCE",
        "serial_id": serial.pk,
        "quantity": 3,
        "valid_from": db_now() - DAY,
        "valid_to": db_now() + DAY,
        "justification_fa": NOTE,
        "required_grade_id": g["A"].pk,
        "accepted_grade_id": g["B"].pk,
        "customer_consent_document_revision_id": files(w.m)[0],
        **over,
    }
    if "spec_revision_id" not in over:
        data["spec_revision_id"] = _standard_of(serial.customer, g["A"]).pk
    return QualityDeviationPermit.objects.get(pk=w.do(permits.create_permit, w.m, **data).id)


def test_permit_needs_quality_and_commercial_by_two_people(w: World) -> None:
    """DEC-019 Q6 (decided), with the gates as the product ships them."""
    p = _permit(w, f8.product_grades())
    w.do(permits.update_permit, w.o, p, changes={"quantity": 2})
    w.do(permits.submit_permit, w.m, p, note=NOTE)
    refused(lambda: w.call(permits.update_permit, w.m, p, changes={"quantity": 9}), R8.STATE_NOT_ALLOWED)

    def approve(who: Who, capacity: str) -> Any:
        return w.do(permits.approve_permit, who, p, capacity=capacity, note=NOTE)

    for who in (w.m, w.o):
        refused(lambda who=who: approve(who, "QA"), R8.APPROVER_IS_MAKER)  # type: ignore[misc]
    refused(lambda: approve(w.com, "QA"), R8.DEVIATION_CAPACITY_NOT_HELD)
    refused(lambda: approve(w.eng, "ENGINEERING"), R8.INVALID)  # not needed for a grade permit
    version = p.row_version
    out = approve(w.a, "QA")
    assert out.state == "SUBMITTED" and out.row_version > version
    refused(lambda: approve(w.a2, "QA"), R8.STATE_NOT_ALLOWED)
    assert approve(w.com, "COMMERCIAL").state == "APPROVED"
    for who in (w.m, w.o):
        refused(lambda who=who: w.call(permits.revoke_permit, who, p, reason=NOTE), R8.APPROVER_IS_MAKER)  # type: ignore[misc]
    assert w.do(permits.revoke_permit, w.a, p, reason=NOTE).state == "REVOKED"


def test_one_person_never_approves_in_two_capacities(w: World) -> None:
    both = holder("quality_manager", "commercial_manager")
    p = _permit(w, f8.product_grades())
    w.do(permits.submit_permit, w.m, p, note=NOTE)
    w.do(permits.approve_permit, both, p, capacity="QA", note=NOTE)
    refused(
        lambda: w.call(permits.approve_permit, both, p, capacity="COMMERCIAL", note=NOTE),
        R8.APPROVER_ALREADY_APPROVED,
    )
    p.refresh_from_db()
    assert p.state == "SUBMITTED"


def test_a_grade_permit_needs_the_consent_of_the_customer(w: World) -> None:
    p = _permit(w, f8.product_grades(), customer_consent_document_revision_id=None)
    w.do(permits.submit_permit, w.m, p, note=NOTE)
    refused(
        lambda: w.call(permits.approve_permit, w.a, p, capacity="QA", note=NOTE), R8.DEVIATION_CONSENT_MISSING
    )
    assert w.do(permits.reject_permit, w.a, p, reason=NOTE).state == "REJECTED"


def test_a_material_permit_also_needs_engineering(opened: World) -> None:
    w = opened
    p = _permit(w, f8.product_grades(), kind="MATERIAL_SUBSTITUTION", required_grade_id=None,
                accepted_grade_id=None, customer_consent_document_revision_id=None)  # fmt: skip
    w.do(permits.submit_permit, w.m, p, note=NOTE)
    for who, capacity, state in (
        (w.eng, "ENGINEERING", "SUBMITTED"),
        (w.com, "COMMERCIAL", "SUBMITTED"),
        (w.a, "QA", "APPROVED"),
    ):
        assert w.do(permits.approve_permit, who, p, capacity=capacity, note=NOTE).state == state


def test_permit_content(w: World) -> None:
    g = f8.product_grades()

    def bad(reason: R8, **over: Any) -> None:
        refused(lambda: _permit(w, g, **over), reason)

    for same_or_higher in ("A", "A+"):
        bad(R8.DEVIATION_GRADES_NOT_LOWER, accepted_grade_id=g[same_or_higher].pk)
    bad(R8.DEVIATION_GRADES_MISSING, accepted_grade_id=None)
    bad(R8.DEVIATION_GRADES_MISSING, kind="PROCESS_CHANGE")
    unapproved = f8.grade("SYN-P", rank=9)
    bad(R8.QUALITY_GRADE_NOT_ELIGIBLE, accepted_grade_id=unapproved.pk)
    bad(R8.DEVIATION_REVISION_MISSING, spec_revision_id=None)
    bad(R8.SUBJECT_REFERENCE_MISMATCH, spec_revision_id=_standard_of(f2.customer(), g["A"]).pk)
    serial = f8.a_serial()
    never = f8.spec_revision(f8.spec(customer=serial.customer))
    bad(R8.NO_APPROVED_SPEC, serial=serial, spec_revision_id=never.pk)
    package = f6.released_package(serial.style_revision, user(), user())
    bad(R8.SUBJECT_REFERENCE_MISMATCH, technical_package_id=package.pk)  # another serial
    _permit(w, g, serial=serial, spec_revision_id=None, technical_package_id=package.pk)
    bad(R8.VALIDITY_WINDOW_INVALID, valid_to=db_now() - 2 * DAY)
    for quantity in (0, -1, "3", True):
        bad(R8.INVALID, quantity=quantity)
    serial = f8.a_serial()
    long_ago = f8.spec_revision(f8.spec(customer=serial.customer))
    f8.criterion(long_ago, g["A"])
    f8.approve_revision(f8.submit(long_ago), effective_from=db_now() - 4 * DAY)
    over = _permit(w, g, serial=serial, spec_revision_id=long_ago.pk, valid_from=db_now() - 3 * DAY,
                   valid_to=db_now() - DAY)  # fmt: skip
    refused(lambda: w.call(permits.submit_permit, w.m, over, note=NOTE), R8.DEVIATION_NOT_VALID)


def test_rev1222_a_permit_is_not_approved_on_a_standard_that_ended(opened: World) -> None:
    w = opened
    g = f8.product_grades()
    serial = f8.a_serial()
    rev = _standard_of(serial.customer, g["A"])
    p = _permit(w, g, serial=serial, spec_revision_id=rev.pk)
    w.do(permits.submit_permit, w.m, p, note=NOTE)
    w.do(standards.retire_spec_revision, w.a, rev, reason=NOTE)
    refused(lambda: w.call(permits.approve_permit, w.a, p, capacity="QA", note=NOTE), R8.NO_APPROVED_SPEC)
    refused(lambda: _permit(w, g, serial=serial, spec_revision_id=rev.pk), R8.NO_APPROVED_SPEC)


def test_rev1240_a_permit_fits_the_product_type_and_the_period_of_its_standard(opened: World) -> None:
    w = opened
    g = f8.product_grades()
    serial = f8.a_serial()
    own = serial.style_revision.style.product.product_type

    def standard(kind: Any, **window: Any) -> QualitySpecRevision:
        r = f8.spec_revision(f8.spec(customer=serial.customer, product_class=kind))
        f8.criterion(r, g["A"])
        return f8.approve_revision(f8.submit(r), **window)  # type: ignore[no-any-return]

    other = standard(f2.product_type())
    refused(lambda: _permit(w, g, serial=serial, spec_revision_id=other.pk), R8.SUBJECT_REFERENCE_MISMATCH)
    soon = standard(own, effective_from=db_now() + 2 * DAY)
    early: dict[str, Any] = {"serial": serial, "spec_revision_id": soon.pk}
    refused(lambda: _permit(w, g, **early), R8.NO_APPROVED_SPEC)  # the permit ends tomorrow
    refused(lambda: _permit(w, g, **early, valid_to=soon.effective_from), R8.NO_APPROVED_SPEC)
    p = _permit(w, g, **early, valid_to=db_now() + 3 * DAY)
    w.do(permits.submit_permit, w.m, p, note=NOTE)
    # the standard changes between the submission and the approval: checked again
    w.do(standards.retire_spec_revision, w.a2, soon, reason=NOTE, effective_to=db_now() + 5 * DAY)
    w.do(permits.approve_permit, w.a, p, capacity="QA", note=NOTE)
    assert w.do(permits.approve_permit, w.com, p, capacity="COMMERCIAL", note=NOTE).state == "APPROVED"
    # a permit that starts only after the end of the standard
    after = {"valid_from": db_now() + 6 * DAY, "valid_to": db_now() + 7 * DAY}
    refused(lambda: _permit(w, g, **early, **after), R8.NO_APPROVED_SPEC)


def test_expiry_is_written_once_by_the_system(w: World) -> None:
    g = f8.product_grades()
    past = f8.permit_past_its_window(g["A"], g["B"])
    live = f8.approve_permit(
        f8.submit(f8.permit(g["A"], g["B"], valid_from=db_now() - DAY, valid_to=db_now() + DAY))
    )
    assert permits.expire_due() == 1 and permits.expire_due() == 0
    past.refresh_from_db()
    live.refresh_from_db()
    assert (past.state, live.state) == ("EXPIRED", "APPROVED")
    row = AuditEvent.objects.get(resource_id=str(past.pk), action="quality.deviation_permit.expire")
    assert row.actor_id is None
    assert OutboxEvent.objects.filter(event_type="quality.deviation_permit.expired").count() == 1


# ------------------------------------------------------------------------------------------- events
def test_every_quality_event_is_emitted_by_a_command(opened: World) -> None:
    """The scenarios of this file once more in one transaction; together they emit the whole catalogue."""
    w = opened
    g = QualityGrade.objects.get(
        pk=w.do(grades.propose_grade, w.m, code="C", name_fa=NOTE, applies_to="PRODUCT", rank=4).id
    )
    w.do(grades.approve_grade, w.a, g, note=NOTE)
    w.do(grades.retire_grade, w.a, f8.approve_code(f8.grade("SYN-R", rank=9)), reason=NOTE)
    test_sampling_plan(w)
    test_defect_master(w)
    test_defect_reports(w)
    test_a_case_with_a_failed_and_an_impossible_action_is_closed(w)
    rest = {c: f8.approve_code(f8.grade(c)) for c in ("A+", "A", "B")}
    _standard_events(w, rest["A"])
    _permit_events(w, rest)
    seen = set(OutboxEvent.objects.values_list("event_type", flat=True))
    want = {t for t in CATALOGUE.as_dict() if t.startswith("quality.")} - product_events()
    assert want <= seen, want - seen


def product_events() -> set[str]:
    """Emitted by the product part (``test_phase08_product_engine_returns``)."""
    kinds = ["inspection", "disposition", "release_record", "product_hold", "return_notice"]
    kinds += ["return_reinspection", "blocked_goods_disposition"]
    names = {t for t in CATALOGUE.as_dict() if t.startswith(tuple(f"quality.{k}." for k in kinds))}
    return names | {"quality.deviation_permit.use_booked"}


def _standard_events(w: World, g: QualityGrade) -> None:
    out = w.do(standards.create_spec, w.m, code="SYN-EV", title_fa=NOTE, subject="PRODUCT",
               customer_id=f2.customer().pk)  # fmt: skip
    s = QualitySpec.objects.get(pk=out.id)
    for ending in ("approve", "approve", "reject"):
        r = _draft(w, g, s)
        w.do(standards.update_spec_revision, w.m, r, changes={"change_reason": NOTE + "2"})
        w.do(standards.submit_spec_revision, w.m, r, note=NOTE)
        if ending == "approve":
            w.do(standards.approve_spec_revision, w.a, r, note=NOTE)
            last = r
        else:
            w.do(standards.reject_spec_revision, w.a, r, reason=NOTE)
    later = _submitted(w, g, s)
    w.do(standards.approve_spec_revision, w.a, later, note=NOTE, effective_from=db_now() + DAY)
    last.refresh_from_db()
    w.do(standards.retire_spec_revision, w.a, last, reason=NOTE)


def _permit_events(w: World, g: dict[str, QualityGrade]) -> None:
    for ending in ("revoke", "reject"):
        p = _permit(w, g)
        w.do(permits.update_permit, w.m, p, changes={"quantity": 1})
        w.do(permits.submit_permit, w.m, p, note=NOTE)
        if ending == "reject":
            w.do(permits.reject_permit, w.a, p, reason=NOTE)
            continue
        w.do(permits.approve_permit, w.a, p, capacity="QA", note=NOTE)
        w.do(permits.approve_permit, w.com, p, capacity="COMMERCIAL", note=NOTE)
        w.do(permits.revoke_permit, w.a, p, reason=NOTE)
    f8.permit_past_its_window(g["A"], g["B"])
    assert permits.expire_due() == 1
    assert QualityDeviationPermitApproval.objects.count() == 4


def test_no_text_grade_or_quantity_leaves_in_an_event(opened: World) -> None:
    test_permit_needs_quality_and_commercial_by_two_people(opened)
    for e in OutboxEvent.objects.filter(event_type__startswith="quality."):
        for key, value in e.payload.items():
            assert key in ("status", "state") or uuid.UUID(value), (e.event_type, key)


# ------------------------------------------------------------------------------------------- reads
def test_hold_state(w: World) -> None:
    keeper = holder("warehouse_manager")

    def ask(**kw: Any) -> str:
        return holds.quality_hold_state(keeper.caller, **kw).value

    assert ask(work_batch_id=uuid.uuid4()) == "UNKNOWN"
    assert ask(material_lot_id=uuid.uuid4()) == "UNKNOWN"
    mat = f6.material()[0]
    for start, status, state in (
        ("RELEASED", "RELEASED", "CLEAR"),
        ("QUARANTINE", "QUARANTINE", "ON_HOLD"),
        ("RELEASED", "ON_HOLD", "ON_HOLD"),
        ("QUARANTINE", "REJECTED", "ON_HOLD"),
    ):
        lot = f6.lot(mat, user(), start)
        if status != start:
            MaterialLot.objects.filter(pk=lot.pk).update(quality_status=status)
        assert ask(material_lot_id=lot.pk) == state
    # an active hold wins over a status that says released
    held = f6.lot(mat, user(), "RELEASED")
    QualityHold.objects.create(lot=held, kind="QUALITY_HOLD", reason=NOTE, applied_by=user())
    assert ask(material_lot_id=held.pk) == "ON_HOLD"
    refused(ask, R8.INVALID)
    refused(lambda: ask(work_batch_id=uuid.uuid4(), material_lot_id=uuid.uuid4()), R8.INVALID)
    refused(
        lambda: holds.quality_hold_state(w.nobody.caller, material_lot_id=uuid.uuid4()), code="ACCESS_DENIED"
    )


def test_reads_scope_and_paging(w: World) -> None:
    mine = f8.defect_report(created_by=w.op.user)
    other = f8.defect_report()
    assert [r.pk for r in reads.list_records(w.op.caller, "defect_report")] == [mine.pk]
    assert {r.pk for r in reads.list_records(w.a.caller, "defect_report")} == {mine.pk, other.pk}
    assert reads.get_record(w.op.caller, "defect_report", mine.pk) == mine
    refused(lambda: reads.get_record(w.op.caller, "defect_report", other.pk), code="NOT_FOUND")
    refused(lambda: reads.list_records(w.op.caller, "ncr"), code="ACCESS_DENIED")
    for kind in reads.READS:
        reads.list_records(w.a.caller, kind)
        refused(lambda k=kind: reads.get_record(w.a.caller, k, uuid.uuid4()), code="NOT_FOUND")  # type: ignore[misc]
    pages: list[dict[str, Any]] = [
        {"limit": 0}, {"limit": 101}, {"limit": True}, {"limit": "5"}, {"offset": -1}, {"offset": True},
        {"state": "SYN"},
    ]  # fmt: skip
    for page in pages:
        refused(lambda p=page: reads.list_records(w.a.caller, "defect_report", **p), R8.INVALID)  # type: ignore[misc]
    refused(lambda: reads.list_records(w.a.caller, "spec", state="APPROVED"), R8.INVALID)
    assert len(reads.list_records(w.a.caller, "defect_report", limit=1, offset=1)) == 1
