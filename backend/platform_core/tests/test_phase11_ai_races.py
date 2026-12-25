"""PHASE_11 / 11.3: the assistant from two connections: ceiling, stop, one runner (P11-INV-08, -18, -19)."""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest

from platform_core.ai import budget, conversations, gateway, policy, runner
from platform_core.ai.models import AiRequest, AiUsage
from platform_core.engine.errors import AleekhanError

from . import phase11_ai_world as a
from .phase11_ai_world import AiWorld, ask, running, say, use
from .test_phase05_db_races import _second_session_waits_for_first
from .threads import run_concurrently

pytestmark = pytest.mark.django_db(transaction=True)
QUESTION = "کدام تعهدها دیر است؟"


@pytest.fixture
def aw(audit_cleanup: None, monkeypatch: pytest.MonkeyPatch) -> AiWorld:
    return a.world(monkeypatch)


def one_question_costs(aw: AiWorld) -> Decimal:
    b = budget.newest()
    assert b is not None
    return budget.upper_bound_of_question(b)


def test_many_runners_never_pass_the_ceiling(aw: AiWorld) -> None:
    """Room for two questions and a half; six start at the same moment."""
    with running(aw, say("x")) as p:
        most = one_question_costs(aw)
        a.set_budget(aw.owner, str(most * 5 / 2))
        people = [aw.seer, aw.blind, aw.plain, *(a.holder("employee") for _ in range(3))]
        ids = [ask(who, QUESTION).pk for who in people]
        started = threading.Barrier(2, timeout=30)

        def hold(_m: Any) -> Any:  # both running questions are inside their call at the same time
            started.wait()
            return say("x")

        p.steps = (hold,)
        results = run_concurrently(lambda i: runner.run_question(ids[i]), len(ids))
    assert not [x for x in results if isinstance(x, BaseException)], results
    states = sorted(str(r) for r in AiRequest.objects.values_list("refusal_reason", flat=True))
    assert states == ["BUDGET_REACHED"] * 4 + ["NO_SOURCE"] * 2 and len(p.messages) == 2
    row = AiUsage.objects.get()
    assert row.reserved_amount == 0 and row.request_count == 2
    assert row.spent_amount == sum(x.charged_amount or 0 for x in AiRequest.objects.all())


def test_one_question_is_run_by_one_runner(aw: AiWorld) -> None:
    with running(aw, say("x")) as p:
        r = ask(aw.seer, QUESTION)
        results = run_concurrently(lambda _i: runner.run_question(r.pk), 4)
    assert not [x for x in results if isinstance(x, BaseException)], results
    assert len(p.messages) == 1 and AiUsage.objects.get().request_count == 1


def test_a_stop_waits_for_the_start_and_then_wins(aw: AiWorld) -> None:
    with running(aw, say("x")) as p:
        r = ask(aw.seer, QUESTION)
        result = _second_session_waits_for_first(
            lambda: gateway.disable(aw.owner.caller, reason="synthetic stop"), lambda: runner._start(r.pk)
        )
        assert result["state"] == "SUSPENDED" and not p.messages
        r.refresh_from_db()
        assert r.state == "RUNNING"  # started before the stop; its next step finds the gateway stopped
        assert runner.sweep(lease=timedelta(0)) == 1
    assert AiUsage.objects.get().reserved_amount == 0


def test_a_start_waits_for_the_stop_and_sends_nothing(aw: AiWorld) -> None:
    with running(aw, say("x")) as p:
        r = ask(aw.seer, QUESTION)
        _second_session_waits_for_first(
            lambda: runner.run_question(r.pk),
            lambda: gateway.disable(aw.owner.caller, reason="synthetic stop"),
        )
    r.refresh_from_db()
    assert (r.state, r.refusal_reason) == ("REFUSED", "PROVIDER_DISABLED") and not p.messages
    assert not AiUsage.objects.exists()


def test_cancel_and_answer_at_the_same_moment(aw: AiWorld) -> None:
    no = aw.order.order_no
    with running(aw, use("order_lookup", order=no), say("آماده [1]")):
        r = ask(aw.seer, f"وضعیت سفارش {no}")

        def cancel() -> Any:
            for _ in range(200):
                now = AiRequest.objects.get(pk=r.pk)
                try:
                    return conversations.cancel(aw.seer.caller, r.pk, expected_version=now.row_version)
                except AleekhanError as exc:
                    if str(exc.code) != "VERSION_CONFLICT":
                        return exc
            return None

        both: list[Callable[[], Any]] = [lambda: runner.run_question(r.pk), cancel]
        results = run_concurrently(lambda i: both[i](), 2)
    r.refresh_from_db()
    assert r.state in ("ANSWERED", "CANCELLED"), results
    assert (r.answer_ciphertext is None) is (r.state == "CANCELLED")
    for row in AiUsage.objects.all():
        assert row.reserved_amount == 0 and row.spent_amount == r.charged_amount


def test_the_quota_holds_for_questions_confirmed_at_once(aw: AiWorld) -> None:
    with running(aw):
        talk = a.talk(aw.seer)
        waiting = [conversations.ask(aw.seer.caller, talk.pk, question=QUESTION) for _ in range(6)]
        results = run_concurrently(
            lambda i: conversations.confirm(
                aw.seer.caller, waiting[i].pk, expected_version=waiting[i].row_version
            ),
            6,
        )
    lost = [x for x in results if isinstance(x, AleekhanError)]
    assert len(lost) == 6 - policy.LIMITS.open_questions and {str(x.code) for x in lost} == {"RATE_LIMITED"}
    assert AiRequest.objects.filter(state="QUEUED").count() == policy.LIMITS.open_questions


def test_two_budgets_at_once_give_one_version(aw: AiWorld) -> None:
    results = run_concurrently(lambda i: a.set_budget(aw.owner, str(10 + i), expected_version=1), 3)
    lost = [str(x.code) for x in results if isinstance(x, AleekhanError)]
    assert lost == ["VERSION_CONFLICT"] * 2, results
