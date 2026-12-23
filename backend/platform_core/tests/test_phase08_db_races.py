"""PHASE_08 / 08.2 (WORK-AHEAD) concurrency on PostgreSQL: two transactions on separate connections. The
second session waits on the case (or permit) row and re-checks against the committed result (READ
COMMITTED). Synthetic data only; raw rows, no engine."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.db.models.functions import Now

from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase08_factories as f
from platform_core.devtools.engine_fixtures import ensure_upload_types
from platform_core.devtools.phase01_factories import user
from platform_core.quality.models import (
    QualityCapaAction,
    QualityDeviationPermit,
    QualityNcr,
    QualityNcrDefect,
    QualitySpecRevision,
)
from platform_core.tests.test_phase05_db_races import _second_session_waits_for_first
from platform_core.tests.test_phase06_db_races import phase06_race as phase06_race  # pytest fixture


@pytest.fixture
def phase08_race(phase06_race: None) -> None:
    ensure_upload_types()  # the evidence files; the flush of an earlier race test removes the allow-list


pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase08_race")]


def _refused(result: Any, rule: str) -> None:
    assert isinstance(result, IntegrityError), result
    assert rule in str(result), str(result)


def _approve(case: QualityNcr, by: Any) -> None:
    with transaction.atomic():
        f.approve_plan(QualityNcr.objects.get(pk=case.pk), by)


def test_an_action_planned_during_the_plan_approval_waits_and_is_refused() -> None:
    case, by, owner = f.investigated(), user(), user()
    f.action(case)
    result = _second_session_waits_for_first(
        lambda: f.action(case, 2, owner=owner, by=owner), lambda: f.approve_plan(case, by)
    )
    _refused(result, "ck_quality_capa_action_case_investigated")
    assert not QualityCapaAction.objects.filter(ncr=case, state="PLANNED").exists()


def test_a_plan_approval_waits_for_a_new_action_and_sees_its_owner() -> None:
    case, by = f.investigated(), user()
    f.action(case)
    result = _second_session_waits_for_first(lambda: _approve(case, by), lambda: f.action(case, 2, owner=by))
    _refused(result, "ck_quality_ncr_plan_approved_by_other")
    assert QualityNcr.objects.get(pk=case.pk).state == "INVESTIGATED"


def test_a_verification_waits_for_a_cancellation_and_sees_that_nothing_is_effective() -> None:
    case, by = f.investigated(), user()
    f.action(case)
    _approve(case, user())
    act = QualityCapaAction.objects.get(ncr=case)
    case.refresh_from_db()
    f.evidence(case, "VERIFICATION")
    result = _second_session_waits_for_first(
        lambda: f.verify(case, by, with_evidence=False), lambda: f.cancel(act)
    )
    _refused(result, "ck_quality_ncr_actions_effective")


def test_a_defect_added_during_containment_waits_and_is_refused() -> None:
    case, d = f.ncr(), f.defect()
    by = case.created_by  # an editor already, so only the row lock makes him wait, not an update of the case
    result = _second_session_waits_for_first(
        lambda: QualityNcrDefect.objects.create(ncr=case, defect=d, created_by=by), lambda: f.contain(case)
    )
    _refused(result, "ck_quality_ncr_defect_open_only")


def test_an_approval_during_a_rejection_waits_and_is_refused() -> None:
    dp, by, approver = f.submit(f.permit()), user(), user()
    result = _second_session_waits_for_first(
        lambda: f.approval(dp, by=approver),
        lambda: f.step(dp, by, "REJECTED", rejected_by=by, rejected_at=Now(), reject_reason=f.NOTE),
    )
    _refused(result, "ck_quality_deviation_permit_approval_submitted")
    assert QualityDeviationPermit.objects.get(pk=dp.pk).state == "REJECTED"


def test_two_standards_of_one_customer_on_different_levels_are_never_both_approved() -> None:
    cust, by, other = f2.customer(), user(), user()
    whole = f.submit(f.spec_revision(f.spec(customer=cust)))
    per_type = f.submit(f.spec_revision(f.spec(customer=cust, product_class=f2.product_type())))
    result = _second_session_waits_for_first(
        lambda: f.approve_revision(per_type, by), lambda: f.approve_revision(whole, other)
    )
    _refused(result, "ck_quality_spec_revision_one_level")
    assert QualitySpecRevision.objects.filter(status="APPROVED").count() == 1


def test_two_revisions_of_one_standard_are_never_both_in_force() -> None:
    sp, by, other = f.spec(), user(), user()
    first, second = (f.submit(f.spec_revision(sp, n)) for n in (1, 2))
    result = _second_session_waits_for_first(
        lambda: f.approve_revision(second, other), lambda: f.approve_revision(first, by)
    )
    _refused(result, "ex_quality_spec_revision_in_force")
    assert QualitySpecRevision.objects.filter(status="APPROVED").count() == 1


def test_a_row_is_removed_only_by_a_named_editor() -> None:
    """REV-1220: a DELETE names nobody, so the parent is written first in the same transaction."""
    remover = user()
    rev, case = f.spec_revision(), f.ncr()
    row = f.characteristic(rev)
    link = QualityNcrDefect.objects.create(ncr=case, defect=f.defect(), created_by=user())
    for child, parent in ((row, rev), (link, case)):
        with pytest.raises(IntegrityError, match="_delete_names_editor"):
            type(child).objects.filter(pk=child.pk).delete()
        with transaction.atomic():
            type(parent).objects.filter(pk=parent.pk).update(updated_by=remover)
            type(child).objects.filter(pk=child.pk).delete()
        parent.refresh_from_db()
        assert remover.pk in parent.content_editors


def test_a_permit_approval_waits_for_the_retirement_of_its_standard() -> None:
    dp, by = f.submit(f.permit()), user()
    f.approval(dp, by=by)
    result = _second_session_waits_for_first(
        lambda: f.step(dp, by, "APPROVED", approved_at=Now()),
        lambda: f.end_revision(dp.spec_revision, "RETIRED"),
    )
    _refused(result, "ck_quality_deviation_permit_standard_usable")


def test_rev1241_a_grade_is_not_retired_while_a_standard_that_uses_it_is_approved() -> None:
    """Both ways round: whoever comes second waits for the row of the grade and is refused."""
    by, other = user(), user()
    g, h = (f.approve_code(f.grade(f"SYN-{i}", rank=9 + i)) for i in range(2))
    revs = [f.spec_revision(), f.spec_revision()]
    for rev, used in zip(revs, (g, h), strict=True):
        f.criterion(rev, used)
        f.submit(rev)
    result = _second_session_waits_for_first(
        lambda: f.step(g, by, "RETIRED"), lambda: f.approve_revision(revs[0], other)
    )
    _refused(result, "ck_quality_grade_not_in_use")
    result = _second_session_waits_for_first(
        lambda: f.approve_revision(revs[1], other), lambda: f.step(h, by, "RETIRED")
    )
    _refused(result, "ck_quality_spec_revision_grades_approved")
