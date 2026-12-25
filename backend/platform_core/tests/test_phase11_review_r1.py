"""PHASE_11 / 11.2: regression tests of the first review (REV-1121 ... REV-1128). Each repeats a repro that
the first version of 1102 accepted. The lock test of REV-1127 is in ``test_phase11_db_races.py``, the rollback
of REV-1125 in ``test_phase11_migrations.py``. Preparatory; synthetic data only."""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models.functions import Now

from platform_core.ai import models as ai
from platform_core.devtools import phase11_factories as f
from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.devtools.phase01_factories import user
from platform_core.product_identity.jalali import to_jalali
from platform_core.rules.models import RuleGoldenCase, RuleRevision, RuleSimulation
from platform_core.tests.test_phase11_schema import CONTRACT, GUARDS, _rows, _update, refused

pytestmark = pytest.mark.django_db
ONE = Decimal("1")


@pytest.fixture(autouse=True)
def _catalogue() -> None:
    ensure_catalogue()


# ====================================================================== REV-1121 golden-case authors
def test_every_editor_of_a_golden_case_is_an_author_of_the_rule() -> None:
    rev, first, last = f.rule_draft(), user(), user()
    case = f.golden(rev)
    _update(case, expected="3", updated_by=first)
    _update(case, source_ref="synthetic second source", updated_by=last)
    f.submit(rev)
    for who in (first, last, rev.created_by):
        with refused("decided_by_other"):
            f.approve(rev, who)
        rev.refresh_from_db()
    f.approve(rev)
    for who in (first, last):
        with refused("published_by_other"):
            f.publish(rev, who)
        rev.refresh_from_db()
    f.publish(rev)


def test_a_change_of_a_golden_case_names_its_editor() -> None:
    case = f.golden(f.rule_draft())
    with refused("ck_rule_golden_case_editor"):
        _update(case, expected="3")
    editor = user()
    _update(case, expected="3", updated_by=editor)
    with refused("ck_rule_golden_case_editor"):
        _update(case, expected="4", updated_by=None)
    _update(case, author_ids=[])
    case.refresh_from_db()
    assert set(case.author_ids) == {str(case.created_by_id), str(editor.pk)}  # the list cannot be emptied


# ====================================================================== REV-1122 restored revisions
def _restored(first: Any, by: Any, submitter: Any) -> Any:
    values = f.rollback_values(first, by) | {
        "status": "IN_REVIEW",
        "published_by": None,
        "published_at": None,
        "submitted_by": submitter,
        "submitted_at": Now(),
        "effective_from": f.later(),
    }
    return type(first).objects.create(**values)


@pytest.mark.parametrize("make", [f.published_rule, f.published_layout])
def test_nobody_decides_a_restored_revision_he_wrote_restored_or_submitted(make: Any) -> None:
    first, by, submitter = make(), user(), user()
    rev = _restored(first, by, submitter)
    for who in (submitter, by, first.created_by):
        with refused("decided_by_other"):
            f.approve(rev, who)
        rev.refresh_from_db()
    f.approve(rev)
    f.publish(rev)
    assert rev.status == "PUBLISHED"


# ====================================================================== REV-1123 start of a question
def _start(req: ai.AiRequest, use: ai.AiUsage, amount: Decimal) -> None:
    _update(
        req, state="RUNNING", started_at=Now(), provider_key=f.PROVIDER, usage=use, reserved_amount=amount
    )


def test_a_question_starts_only_inside_a_real_reservation() -> None:
    f.budget("10")
    f.gateway_on()
    use = f.usage()
    req = f.ai_request()
    with refused("ck_ai_request_reserved"):  # nothing reserved on the usage row
        _start(req, use, Decimal("5"))
    _update(use, reserved_amount=Decimal("5"))
    with refused("ck_ai_request_started"):
        _start(req, use, Decimal("0"))
    with refused("ck_ai_request_reserved"):
        _start(req, use, Decimal("5.000001"))
    _start(req, use, Decimal("3"))
    second = f.ai_request()
    with refused("ck_ai_request_reserved"):  # the reservation of a running question is not used twice
        _start(second, use, Decimal("3"))
    _start(second, use, Decimal("2"))
    with refused("ck_ai_usage_running"):  # and is not given back while the question runs
        _update(use, reserved_amount=Decimal("4"))
    _update(second, state="FAILED", error_code="PROVIDER_UNREACHABLE", finished_at=Now())
    _update(use, reserved_amount=Decimal("3"), spent_amount=Decimal("2"))


def test_no_question_starts_when_the_ceiling_is_reached() -> None:
    f.budget("10")
    f.gateway_on()
    use = f.usage(reserved_amount=ONE)
    _update(use, spent_amount=Decimal("12"))
    with refused("ck_ai_request_ceiling"):
        _start(f.ai_request(), use, ONE)
    with refused("ck_ai_request_started"):
        _start(f.ai_request(), use, Decimal("0"))


def test_a_question_uses_the_row_of_its_provider_budget_and_day() -> None:
    f.budget("10")
    f.gateway_on()
    foreign = f.usage(provider_key="syn_second", reserved_amount=ONE)
    use = f.usage(reserved_amount=ONE)
    with refused("ck_ai_request_usage_row"):
        _start(f.ai_request(), foreign, ONE)
    f.budget("20")
    with refused("ck_ai_request_usage_row"):  # reserved under an older budget
        _start(f.ai_request(), use, ONE)


# ====================================================================== REV-1124 period of the ceiling
def _jalali_start(day: date) -> date:
    return day - timedelta(days=to_jalali(day)[2] - 1)


def _other_day_of_the_month(day: date) -> date:
    later = day + timedelta(days=1)
    return later if later.month == day.month else day - timedelta(days=1)


def test_every_day_of_the_period_counts_also_a_later_one() -> None:
    f.budget("10", period="MONTH", month_calendar="GREGORIAN")
    f.gateway_on()
    today = f.today()
    first = today.replace(day=1)
    f.usage(day=_other_day_of_the_month(today), period_started_on=first, spent_amount=Decimal("7"))
    with refused("ck_ai_usage_ceiling"):
        f.usage(period_started_on=first, reserved_amount=Decimal("4"))
    f.usage(period_started_on=first, reserved_amount=Decimal("3"))


def test_the_period_sum_covers_both_directions_and_stops_at_its_borders() -> None:
    bud = f.budget("10", period="MONTH", month_calendar="GREGORIAN")
    for day in (date(2029, 12, 31), date(2030, 1, 1), date(2030, 1, 20), date(2030, 1, 31), date(2030, 2, 1)):
        f.usage(day=day, period_started_on=day.replace(day=1), spent_amount=ONE)
    sql = "SELECT phase11_ai_period_used(%s, %s::date, NULL)"
    assert [_rows(sql, [bud.pk, d])[0][0] for d in ("2030-01-01", "2030-01-20", "2030-02-01")] == [3, 3, 1]


def test_a_jalali_period_has_one_start_that_cannot_be_chosen_or_moved() -> None:
    f.budget("10", period="MONTH", month_calendar="JALALI")
    f.gateway_on()
    start = _jalali_start(f.today())
    for wrong in (start + timedelta(days=1), start - timedelta(days=1)):
        with refused("ck_ai_usage_period"):
            f.usage(period_started_on=wrong, reserved_amount=ONE)
    use = f.usage(period_started_on=start, reserved_amount=ONE)
    with refused("ck_ai_usage_period"):
        _update(use, period_started_on=start + timedelta(days=1))


def test_a_reservation_is_made_for_today_only() -> None:
    f.gateway_on()
    for day in (date(1999, 1, 1), f.today() - timedelta(days=1), f.today() + timedelta(days=1)):
        with refused("ck_ai_usage_today"):
            f.usage(day=day, period_started_on=day, reserved_amount=ONE)


def test_the_jalali_month_in_sql_equals_the_calendar_of_the_application() -> None:
    first, last = date(2020, 1, 1), date(2090, 12, 31)
    rows = _rows(
        "SELECT d::date, p.first_day, p.next_first FROM generate_series(%s::date, %s::date, '1 day') d,"
        " LATERAL phase11_ai_period('MONTH', 'JALALI', d::date) p",
        [first, last],
    )
    assert len(rows) == (last - first).days + 1
    for day, start, after in rows:
        assert start == _jalali_start(day)
        assert after > day and to_jalali(after)[2] == 1 and (after - start).days in (29, 30, 31)


# ====================================================================== REV-1126 trace columns
def test_the_trace_takes_only_listed_field_names_record_ids_and_numbers() -> None:
    req = f.running_request()
    for fields in (["ahmadi"], ["representative_name"], ["order_no", "serial_id"]):
        with refused("ck_ai_tool_call_field_names"):
            f.tool_call(req, fields_sent=fields)
    call = f.tool_call(req)
    for revision in ("Ahmadi", "09121234567", "9121234567"):
        with refused("ck_ai_source_reference_revision"):
            f.source(req, call, revision=revision)
    with refused("ck_ai_source_reference_type"):
        f.source(req, call, entity_type="ahmadi")
    with pytest.raises(ValidationError), transaction.atomic():  # a uuid column
        f.source(req, call, entity_id="09121234567")
    assert f.source(req, call, entity_id=uuid.uuid4()).pk
    for ref in ("https://api.example.com/v1/k@sk-123", "api.example.com/v1", "user@host"):
        with refused("ck_ai_request_model_ref"):
            _update(req, model_ref=ref)
    _update(req, model_ref="syn-model-1.5:2030-01")


def test_the_field_list_in_the_database_is_the_allow_list_of_the_contract() -> None:
    tools = CONTRACT["x-aleekhan-conventions"]["ai_outbound_allow_list"]["tools"]
    assert {k: set(v) for k, v in GUARDS.OUTBOUND_FIELDS.items()} == {
        k: {*t["fields"], *t["placeholder_fields"]} for k, t in tools.items()
    }
    assert set(GUARDS.OUTBOUND_FIELDS) == {str(t) for t in ai.APPROVED_TOOLS}


# ====================================================================== REV-1127 retired layout field
def test_a_mandatory_field_of_a_layout_in_use_cannot_be_retired() -> None:
    fld, optional = f.dynamic_field(), f.dynamic_field()
    condition = {"op": "EQ", "args": [f.var(optional.field_key), f.lit("x")]}
    other = f.dynamic_field()
    first = f.published_layout(
        fields=[
            f.entry(fld.field_key, 1, required=True),
            f.entry(optional.field_key, 2),
            f.entry(other.field_key, 3, required_if=condition),
        ]
    )
    for used in (fld, other):
        with refused("ck_dynamic_field_not_mandatory"):
            f.retire(used)
    with refused("ck_dynamic_field_not_in_condition"):  # REV-1201: the condition of another field reads it
        f.retire(optional)
    # the next layout has it no more, but starts later: until then the first one is still in use
    f.published_layout(first.layout, fields=[f.entry("builtin_name")])
    with refused("ck_dynamic_field_not_mandatory"):
        f.retire(fld)
    with refused("ck_dynamic_field_not_in_condition"):
        f.retire(optional)


# ====================================================================== REV-1128 small points
def test_no_returned_call_of_a_tool_that_is_not_approved() -> None:
    req = f.running_request()
    for tool in ("machine_downtime", "capacity_available"):
        with refused("ck_ai_tool_call_field_names"):
            f.tool_call(req, tool_key=tool, fields_sent=[])
        assert f.tool_call(req, len(tool), tool_key=tool, outcome="DENIED", record_count=0, fields_sent=[]).pk


def test_a_change_of_a_draft_field_names_its_editor() -> None:
    fld = f.dynamic_field(published=False)
    with refused("ck_dynamic_field_editor"):
        _update(fld, label_fa="برچسب دوم")
    _update(fld, label_fa="برچسب دوم", updated_by=user())


def test_the_key_reference_stays_with_its_text() -> None:
    req = f.answered_request()
    for row in (f.conversation(), f.proposal(req)):
        with refused("ck_ai_text_write_once"):
            _update(row, key_ref="syn-other-key")


def test_a_simulation_holds_codes_and_times_not_text() -> None:
    rev = f.rule_draft()
    sim = RuleSimulation.objects.create(revision=rev, started_by=user())
    _update(sim, state="RUNNING")
    none = {"domain": "WAREHOUSE", "availability": "NOT_AVAILABLE", "unavailable_reason": "free text here"}
    done = {"domain": "ORDERS", "availability": "COMPUTED", "affected_count": 1, "as_of": "yesterday"}
    for bad in (none, done):
        with refused("ck_rule_simulation_impacts"):
            _update(sim, impacts=[bad], state="SUCCEEDED", golden_passed=True, finished_at=Now())


# ================================================================== second round: REV-1131, REV-1132
@pytest.mark.parametrize("make", [f.rule_draft, f.layout_draft])
def test_an_editor_named_when_the_draft_is_created_is_an_author(make: Any) -> None:
    editor = user()
    rev = make(updated_by=editor)
    if isinstance(rev, RuleRevision):
        f.golden(rev)
    f.submit(rev)
    assert set(rev.author_ids) == {str(rev.created_by_id), str(editor.pk)}
    with refused("decided_by_other"):
        f.approve(rev, editor)
    rev.refresh_from_db()
    f.approve(rev)
    if isinstance(rev, RuleRevision):
        with refused("published_by_other"):
            f.publish(rev, editor)


def test_an_editor_named_when_the_golden_case_is_created_is_an_author() -> None:
    rev, editor = f.rule_draft(), user()
    RuleGoldenCase.objects.create(
        revision=rev,
        case_no=1,
        inputs={"syn_input": "1"},
        expected="2",
        source_ref="synthetic",
        created_by=rev.created_by,
        updated_by=editor,
    )
    f.submit(rev)
    with refused("decided_by_other"):
        f.approve(rev, editor)
    rev.refresh_from_db()
    f.approve(rev)
    with refused("published_by_other"):
        f.publish(rev, editor)


def test_an_editor_named_when_a_restored_revision_goes_to_review_is_an_author() -> None:
    first, by, editor = f.published_rule(), user(), user()
    values = f.rollback_values(first, by) | {
        "status": "IN_REVIEW",
        "published_by": None,
        "published_at": None,
        "submitted_by": by,
        "submitted_at": Now(),
        "updated_by": editor,
    }
    with refused("decided_by_other"):
        f.approve(RuleRevision.objects.create(**values), editor)


@pytest.mark.parametrize("edited_again", [True, False])
def test_an_editor_named_when_a_draft_field_is_created_cannot_publish_it(edited_again: bool) -> None:
    editor = user()
    fld = f.dynamic_field(published=False, updated_by=editor)
    if edited_again:
        _update(fld, label_fa="برچسب دوم", updated_by=user())
    with refused("ck_dynamic_field_published_by_other"):
        _update(fld, status="PUBLISHED", published_by=editor, published_at=Now())


def test_a_question_does_not_start_on_a_row_in_another_currency() -> None:
    f.budget("10")
    f.gateway_on()
    use = f.usage(reserved_amount=ONE, spent_amount=Decimal("9"))
    _update(use, budget=f.budget("10", currency="XXX"))
    with refused("ck_ai_request_usage_row"):
        _start(f.ai_request(), use, ONE)


def test_a_simulation_time_is_a_real_time() -> None:
    sim = RuleSimulation.objects.create(revision=f.rule_draft(), started_by=user())
    _update(sim, state="RUNNING")
    done = {"state": "SUCCEEDED", "golden_passed": True, "finished_at": Now()}
    row = {"domain": "ORDERS", "availability": "COMPUTED", "affected_count": 1}
    for bad in ("2026-99-99T99:99:99Z", "2026-02-30T10:00:00Z", "2026-02-20T24:00:00Z"):
        with refused("ck_rule_simulation_impacts"):
            _update(sim, impacts=[{**row, "as_of": bad}], **done)
    _update(sim, impacts=[{**row, "as_of": "2026-02-20T10:00:00.5Z"}], **done)


def test_a_model_name_is_not_a_host_with_a_port() -> None:
    req = f.running_request()
    for ref in ("api.example.com:443", "localhost:8000"):
        with refused("ck_ai_request_model_ref"):
            _update(req, model_ref=ref)
    _update(req, model_ref="syn-model:7b")
