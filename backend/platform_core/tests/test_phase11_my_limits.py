"""PHASE_11 / 11.8: ``GET /ai/limits``, the limits that apply to one user of the assistant (page 45).
Synthetic data only. What is shown must be what is enforced, of this person alone, and of the cost only what
he may see."""

from __future__ import annotations

import json
import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.test import override_settings

from platform_core.ai import conversations, gateway, my_limits, retention
from platform_core.ai import policy as ai_policy
from platform_core.ai.models import AiRequest
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.engine.context import db_now
from platform_core.engine.errors import AccessDenied, AleekhanError

from . import phase11_ai_world as a
from .phase01_api import get, session_client
from .phase11_ai_world import AiWorld, running, say
from .phase11_api import ok, refused
from .test_api_phase11_flows import rates

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
TOP = "/ai/limits"
LATE = "کدام تعهدها دیر است؟"


@pytest.fixture
def aw(monkeypatch: pytest.MonkeyPatch) -> AiWorld:
    return a.world(monkeypatch)


def read(who: Who) -> dict[str, Any]:
    return ok(get(session_client(who.user), TOP), TOP, "get")


def test_off_is_said_and_every_value_is_the_one_of_the_program(aw: AiWorld) -> None:
    got = read(aw.plain)
    assert (got["state"], got["stopped_by"]) == ("OFF", None)
    lim = ai_policy.LIMITS
    assert got["questions_per_hour"] == {"max": lim.questions_per_hour, "used": 0}
    assert got["open_questions"] == {"max": lim.open_questions, "used": 0}
    assert got["max_question_chars"] == lim.max_question_chars
    assert got["max_answer_chars"] == lim.max_answer_chars
    assert got["max_note_chars"] == lim.max_note_chars
    assert got["max_rows_per_read"] == lim.max_rows
    assert got["max_steps"] == lim.max_provider_calls
    assert got["question_timeout_seconds"] == lim.question_timeout_s
    assert got["queue_timeout_seconds"] == lim.queue_timeout.total_seconds()
    assert got["text_retention_days"] == ai_policy.RETENTION_DAYS


def test_the_state_follows_the_switch_and_the_period_is_the_entered_one(
    aw: AiWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    with running(aw, say("x")):
        assert read(aw.plain)["state"] == "ON"
        gateway.suspend_for_cost(uuid.uuid4(), reported=None, bound=Decimal(1))
        got = read(aw.plain)
        assert (got["state"], got["stopped_by"]) == ("SUSPENDED", "COST_REPORT")
    monkeypatch.setattr(retention, "entered_days", lambda: 45)  # today only 90 can be entered
    assert read(aw.plain)["text_retention_days"] == 45


def test_the_ceiling_only_with_the_right_and_never_an_amount_or_provider(aw: AiWorld) -> None:
    assert read(aw.plain)["budget_state"] is None and read(aw.owner)["budget_state"] == "NOT_SET"
    with running(aw, say("x"), ceiling="987654"):
        plain, owner = read(aw.plain), read(aw.owner)
    assert plain["budget_state"] is None and owner["budget_state"] == "WITHIN"
    assert set(plain) == set(owner)
    for got in (plain, owner):
        text = json.dumps(got)
        for word in ("987654", "XTS", "syn_provider", "price", "amount", "provider", "currency"):
            assert word not in text, word


def test_the_numbers_used_are_his_own_and_those_of_the_quota(
    aw: AiWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """At the maximum shown the next question is refused; one before it, it is not."""
    with running(aw, say("x")):
        talk = a.talk(aw.seer).pk
        for n in range(1, ai_policy.LIMITS.open_questions + 1):
            a.ask(aw.seer, LATE, talk_id=talk)
            assert read(aw.seer)["open_questions"]["used"] == n
        got = read(aw.seer)
        assert got["open_questions"]["used"] == got["open_questions"]["max"]
        with pytest.raises(AleekhanError, match="too many questions"):
            conversations.ask(aw.seer.caller, talk, question=LATE)
        other = read(aw.blind)
        assert other["open_questions"]["used"] == other["questions_per_hour"]["used"] == 0
        # a cancelled question is no longer open, and still counts in its hour
        AiRequest.objects.filter(conversation_id=talk).update(state="CANCELLED", finished_at=db_now())
        for minutes, used in ((58, ai_policy.LIMITS.open_questions), (61, 0)):
            monkeypatch.setattr(conversations, "db_now", lambda m=minutes: db_now() + timedelta(minutes=m))
            got = read(aw.seer)
            assert (got["open_questions"]["used"], got["questions_per_hour"]["used"]) == (0, used)


def test_the_rate_is_the_configured_one_and_reading_does_not_use_it(aw: AiWorld) -> None:
    with override_settings(ALEEKHAN_THROTTLE_RATES=rates(assistant_ask="2/hour")):
        for _ in range(4):
            assert read(aw.plain)["sends"] == {"max": 2, "per_seconds": 3600}


def test_only_for_users_of_the_assistant(aw: AiWorld) -> None:
    nobody = holder("it_ops")
    refused(get(session_client(nobody.user), TOP), TOP, "get", 403, "ACCESS_DENIED")
    with pytest.raises(AccessDenied):  # the engine asks too
        my_limits.mine(nobody.caller)
