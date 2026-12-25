"""PHASE_11 / 11.2: the database guards of 1102 under two real transactions (raw writes, no engine).

Each test proves with ``pg_blocking_pids`` that the second session waits for the first, then checks who loses.
Preparatory (PHASE_11 is not formally started); synthetic data only, removed by the transactional flush."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.db.models.functions import Now

from platform_core.ai.models import AiBudget, AiRequest, AiUsage
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase11_factories as f
from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.devtools.phase01_factories import user
from platform_core.params.layout_models import DynamicFieldValue, DynamicFieldValueSet, FormLayoutRevision
from platform_core.params.models import DynamicFieldDefinition
from platform_core.rules.models import RuleGoldenCase, RuleRevision
from platform_core.tests.test_phase05_db_races import _second_session_waits_for_first as waits


@pytest.fixture
def phase11_race(audit_cleanup: None) -> None:
    ensure_catalogue()
    f2.ensure_phase02_catalogue()


pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase11_race")]


def _lost(result: Any, rule: str) -> None:
    assert isinstance(result, IntegrityError), result
    assert rule in str(result)


def test_two_reservations_cannot_pass_the_ceiling_together() -> None:
    f.budget("10")
    f.gateway_on()
    result = waits(
        lambda: f.usage(provider_key="syn_second", reserved_amount=Decimal("6")),
        lambda: f.usage(reserved_amount=Decimal("6")),
    )
    _lost(result, "ck_ai_usage_ceiling")
    assert [u.reserved_amount for u in AiUsage.objects.all()] == [Decimal("6")]


def test_a_reservation_next_to_a_stop_of_the_gateway_is_refused() -> None:
    f.gateway_on()
    result = waits(lambda: f.usage(reserved_amount=Decimal("1")), f.gateway_stop)
    _lost(result, "ck_ai_usage_gateway_on")
    assert not AiUsage.objects.exists()


def test_a_question_next_to_a_stop_of_the_gateway_is_refused() -> None:
    f.gateway_on()
    conv = f.conversation()
    _lost(waits(lambda: f.ai_request(conversation=conv), f.gateway_stop), "ck_ai_request_gateway_on")


def test_two_new_ceilings_get_one_version() -> None:
    by = user()
    result = waits(
        lambda: f.budget("5", version_no=1, set_by=by), lambda: f.budget("9", version_no=1, set_by=by)
    )
    _lost(result, "uq_ai_budget_version")
    assert [b.ceiling_amount for b in AiBudget.objects.all()] == [Decimal("9")]


def test_two_rules_published_together_cannot_close_a_cycle() -> None:
    first, second = f.rule(), f.rule()
    a = f.rule_draft(first, depends_on=second.rule_key)
    b = f.rule_draft(second, depends_on=first.rule_key)
    for rev in (a, b):  # neither is in effect yet, so both can be approved
        f.golden(rev)
        f.submit(rev)
        f.approve(rev)
    by = user()

    def publish(rev: RuleRevision) -> None:
        RuleRevision.objects.filter(pk=rev.pk).update(status="PUBLISHED", published_by=by, published_at=Now())

    _lost(waits(lambda: publish(b), lambda: publish(a)), "ck_rule_revision_no_cycle")
    assert [r.pk for r in RuleRevision.objects.filter(status="PUBLISHED")] == [a.pk]


def test_a_golden_case_cannot_be_added_next_to_the_submission() -> None:
    rev = f.rule_draft()
    f.golden(rev)
    result = waits(lambda: f.golden(rev, case_no=2), lambda: f.submit(rev))
    _lost(result, "platform_rule_golden_case")
    assert RuleGoldenCase.objects.filter(revision=rev).count() == 1


def test_a_value_next_to_the_retirement_of_its_field_is_refused() -> None:
    fld, by = f.dynamic_field(), user()
    held = DynamicFieldValueSet.objects.create(
        entity_scope="customer", entity_id=f2.customer().pk, updated_by=by
    )

    asked = f.retirement(fld)

    def retire() -> None:
        with transaction.atomic():
            f.close_retirement(asked, "APPROVED", by)
            DynamicFieldDefinition.objects.filter(pk=fld.pk).update(
                status="RETIRED", retired_by=by, retired_at=Now()
            )

    def write() -> None:
        DynamicFieldValue.objects.create(value_set=held, field=fld, value="syn", created_by=by)

    _lost(waits(write, retire), "ck_dynamic_field_value_published")
    assert not DynamicFieldValue.objects.exists()


@pytest.mark.parametrize("retire_first", [True, False])
def test_a_mandatory_field_and_its_layout_do_not_pass_each_other(retire_first: bool) -> None:
    """REV-1127: publication reads the definition ``FOR SHARE``; whoever comes second is refused."""
    fld, by = f.dynamic_field(), user()
    rev = f.layout_draft(fields=[f.entry(fld.field_key, required=True)])
    f.submit(rev)
    f.approve(rev)

    asked = f.retirement(fld)

    def retire() -> None:
        with transaction.atomic():
            f.close_retirement(asked, "APPROVED", by)
            DynamicFieldDefinition.objects.filter(pk=fld.pk).update(
                status="RETIRED", retired_by=by, retired_at=Now()
            )

    def publish() -> None:
        FormLayoutRevision.objects.filter(pk=rev.pk).update(
            status="PUBLISHED", published_by=by, published_at=Now()
        )

    if retire_first:
        _lost(waits(publish, retire), "ck_form_layout_revision_field_published")
    else:
        _lost(waits(retire, publish), "ck_dynamic_field_not_mandatory")
    fld.refresh_from_db()
    rev.refresh_from_db()
    assert (fld.status, rev.status) == (
        ("RETIRED", "APPROVED") if retire_first else ("PUBLISHED", "PUBLISHED")
    )


@pytest.mark.parametrize("retire_first", [True, False])
def test_a_field_in_a_condition_and_its_layout_do_not_pass_each_other(retire_first: bool) -> None:
    """REV-1201: the same for a field that only the condition of another field reads."""
    read, by = f.dynamic_field(), user()
    condition = {"op": "EQ", "args": [f.var(read.field_key), f.lit("x")]}
    rev = f.layout_draft(
        fields=[f.entry(read.field_key, 1), f.entry("builtin_name", 2, required_if=condition)]
    )
    f.submit(rev)
    f.approve(rev)
    asked = f.retirement(read)

    def retire() -> None:
        with transaction.atomic():
            f.close_retirement(asked, "APPROVED", by)
            DynamicFieldDefinition.objects.filter(pk=read.pk).update(
                status="RETIRED", retired_by=by, retired_at=Now()
            )

    def publish() -> None:
        FormLayoutRevision.objects.filter(pk=rev.pk).update(
            status="PUBLISHED", published_by=by, published_at=Now()
        )

    if retire_first:
        _lost(waits(publish, retire), "ck_form_layout_revision_field_published")
    else:
        _lost(waits(retire, publish), "ck_dynamic_field_not_in_condition")
    for row in (read, rev, asked):
        row.refresh_from_db()
    assert (read.status, rev.status, asked.status) == (
        ("RETIRED", "APPROVED", "APPROVED") if retire_first else ("PUBLISHED", "PUBLISHED", "PENDING")
    )


def test_two_questions_cannot_start_on_one_reservation() -> None:
    """REV-1123: the start locks the usage row."""
    f.gateway_on()
    use = f.usage(reserved_amount=Decimal("1"))
    first, second = f.ai_request(), f.ai_request()

    def start(req: AiRequest) -> None:
        AiRequest.objects.filter(pk=req.pk).update(
            state="RUNNING",
            started_at=Now(),
            provider_key=f.PROVIDER,
            usage=use,
            reserved_amount=Decimal("1"),
        )

    _lost(waits(lambda: start(second), lambda: start(first)), "ck_ai_request_reserved")
