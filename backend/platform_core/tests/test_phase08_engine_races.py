"""PHASE_08 / 08.3 engine concurrency on PostgreSQL (work-ahead): the same record from two connections. The
second call is proven to WAIT for the first (``pg_blocking_pids``), then decides on the committed result.
SYNTHETIC values only; committed rows go with the transactional flush (``audit_cleanup``)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from django.db import transaction

from platform_core.devtools import phase08_factories as f8
from platform_core.engine.context import db_now
from platform_core.engine.errors import AleekhanError
from platform_core.models import OutboxEvent
from platform_core.quality.models import (
    QualityCapaAction,
    QualityDeviationPermitApproval,
    QualityGrade,
    QualitySpecRevision,
)
from platform_core.quality.refusals import R8
from platform_core.quality.services import capa, defects, grades, permits, standards

from .phase08_world import ALL_GATES, NOTE, World, catalogue, open_gates, world
from .test_phase05_db_races import _second_session_waits_for_first
from .test_phase08_engine_services import DAY, _permit
from .threads import run_concurrently

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def w(audit_cleanup: None, monkeypatch: pytest.MonkeyPatch) -> World:
    catalogue()
    open_gates(monkeypatch, *ALL_GATES)
    return world()


def _race(first: Callable[[], Any], second: Callable[[], Any]) -> Any:
    return _second_session_waits_for_first(second, first)


def _code(result: Any) -> str:
    assert isinstance(result, AleekhanError), result
    return str(result.code)


def test_same_key_twice_writes_once(w: World) -> None:
    key = uuid.uuid4()

    def propose() -> Any:
        return w.call(grades.propose_grade, w.m, code="A", name_fa=NOTE, applies_to="PRODUCT", rank=2,
                      idempotency_key=key)  # fmt: skip

    second = _race(propose, propose)
    assert second.replayed and QualityGrade.objects.count() == 1
    assert OutboxEvent.objects.filter(event_type="quality.grade.proposed").count() == 1


def test_two_decisions_on_one_record(w: World) -> None:
    g = f8.grade("A")
    result = _race(
        lambda: w.call(grades.approve_grade, w.a, g, note=NOTE),
        lambda: w.call(grades.approve_grade, w.a2, g, note=NOTE),
    )
    assert _code(result) == "VERSION_CONFLICT"


def test_two_revisions_of_one_standard_are_never_both_approved(w: World) -> None:
    g = f8.product_grades()["A"]
    s = f8.spec()
    revisions = []
    for no in (1, 2):
        r = f8.spec_revision(s, no)
        f8.criterion(r, g)
        revisions.append(f8.submit(r))
    result = _race(
        lambda: w.call(standards.approve_spec_revision, w.a, revisions[1], note=NOTE),
        lambda: w.call(standards.approve_spec_revision, w.a2, revisions[0], note=NOTE),
    )
    assert [e.code for e in result.errors] == [R8.REVISION_OLDER_THAN_APPROVED.value]
    assert QualitySpecRevision.objects.filter(spec=s, status="APPROVED").count() == 1


def test_two_new_revisions_get_two_numbers(w: World) -> None:
    s = f8.spec()

    def create() -> Any:
        return w.call(standards.create_spec_revision, w.m, s, characteristics=[], grade_criteria=[],
                      change_reason=NOTE)  # fmt: skip

    _race(create, create)
    assert sorted(QualitySpecRevision.objects.filter(spec=s).values_list("revision_no", flat=True)) == [1, 2]


def test_one_failed_action_gets_one_answer(w: World) -> None:
    case = f8.investigated()
    failed = f8.action(case)
    with transaction.atomic():
        f8.approve_plan(case)
        failed.refresh_from_db()
        f8.check(f8.complete(failed), "NOT_EFFECTIVE")

    def answer() -> Any:
        return w.call(capa.create_action, w.m, case, kind="CORRECTIVE", description_fa=NOTE,
                      owner_user_id=w.op.pk, supersedes_action_id=failed.pk)  # fmt: skip

    result = _race(answer, answer)
    assert [e.code for e in result.errors] == [R8.CAPA_ALREADY_ANSWERED.value]
    assert QualityCapaAction.objects.filter(supersedes=failed).count() == 1


def test_two_capacities_at_once_need_a_second_look(w: World) -> None:
    p = _permit(w, f8.product_grades())
    w.do(permits.submit_permit, w.m, p, note=NOTE)
    result = _race(
        lambda: w.call(permits.approve_permit, w.a, p, capacity="QA", note=NOTE),
        lambda: w.call(permits.approve_permit, w.com, p, capacity="COMMERCIAL", note=NOTE),
    )
    assert _code(result) == "VERSION_CONFLICT"
    p.refresh_from_db()
    assert p.state == "SUBMITTED" and QualityDeviationPermitApproval.objects.filter(permit=p).count() == 1


def test_expiry_and_revocation_never_both_happen(w: World) -> None:
    g = f8.product_grades()
    p = f8.permit_past_its_window(g["A"], g["B"])
    result = _race(permits.expire_due, lambda: w.call(permits.revoke_permit, w.a, p, reason=NOTE))
    assert _code(result) == "VERSION_CONFLICT"
    p.refresh_from_db()
    assert p.state == "EXPIRED"
    swept = run_concurrently(lambda _i: permits.expire_due(), 3)
    assert swept == [0, 0, 0]
    assert OutboxEvent.objects.filter(event_type="quality.deviation_permit.expired").count() == 1


def test_commands_on_one_case_from_many_connections_never_deadlock(w: World) -> None:
    case = f8.investigated()
    act = f8.action(case)
    report = f8.defect_report()

    def work(i: int) -> Any:
        if i % 3 == 0:
            return w.call(capa.update_action, w.m, act, changes={"description_fa": f"{NOTE} {i}"})
        if i % 3 == 1:
            return w.call(capa.create_action, w.m, case, kind="CORRECTIVE", description_fa=NOTE,
                          owner_user_id=w.op.pk)  # fmt: skip
        return w.call(defects.triage_defect_report, w.a, report, outcome="LINK_TO_NCR", note=NOTE,
                      ncr_id=case.pk)  # fmt: skip

    results = run_concurrently(work, 6)
    refusals = [r for r in results if isinstance(r, BaseException)]
    assert all(isinstance(r, AleekhanError) and str(r.code) == "VERSION_CONFLICT" for r in refusals), results
    assert len(refusals) == 2 and QualityCapaAction.objects.filter(ncr=case).count() == 3


def test_commands_wait_for_the_row_lock_alone(w: World) -> None:
    """The audit chain lock already puts the engine commands one after the other. A writer that holds only the
    row (another module, a trigger) must make them wait too. NO KEY UPDATE: a foreign key check would pass."""
    s, case, g = f8.spec(), f8.investigated(), f8.product_grades()
    draft = f8.permit(g["A"], g["B"], valid_from=db_now() - DAY, valid_to=db_now() + DAY)
    commands: list[tuple[Any, Callable[[], Any]]] = [
        (s, lambda: w.call(standards.create_spec_revision, w.m, s, characteristics=[], grade_criteria=[],
                           change_reason=NOTE)),
        (case, lambda: w.call(capa.create_action, w.m, case, kind="CORRECTIVE", description_fa=NOTE,
                              owner_user_id=w.op.pk)),
        (draft, lambda: w.call(permits.update_permit, w.m, draft, changes={"quantity": 1})),
    ]  # fmt: skip
    for row, command in commands:

        def hold(row: Any = row) -> None:
            type(row).objects.select_for_update(no_key=True).get(pk=row.pk)

        _race(hold, command)
