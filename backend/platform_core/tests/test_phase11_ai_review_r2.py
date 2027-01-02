# ruff: noqa: RUF001
"""PHASE_11 / 11.3, review R2: regression tests of REV-1151 to REV-1153. Synthetic data only."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from platform_core.ai import budget, conversations, gateway, outbound, policy, runner, tool_policy, tools
from platform_core.ai.models import AiGateway, AiRequest, AiToolPermission, AiUsage
from platform_core.ai.outbound import MARKER, NameBook
from platform_core.ai.provider import Usage
from platform_core.models import AuditEvent
from platform_core.planning.read_models import control_tower

from . import phase11_ai_world as a
from . import phase11_world as w
from .phase11_ai_world import AiWorld, answered, ask, running, say, use
from .test_phase11_ai_review_r1 import AMOUNTS, SPLIT, lose_orders


def screened(text: str, *, sees: bool = True) -> outbound.Screened:
    return outbound.screen_question(text, sees_customers=sees, resolve=lambda _k, _c: None, names=NameBook())


def blocked(text: str, *values: str, sources: int = 1) -> bool:
    return outbound.answer_problem(text, values, NameBook(), sources=sources)


# ----------------------------------------------------------------- REV-1151: ordinary numbers, questions
@pytest.mark.parametrize("sees", [True, False])
@pytest.mark.parametrize(
    "text",
    [
        "مقدار 2500 و 3600 متر",
        "مقدار 2500، 3600 و 1200 متر",
        "مقدار 1,200 تا 2,500 متر",
        "مقدار 2500-3600 متر",
        "مقدار 12.5 و 1200.25 و 300 کیلوگرم",
        "ساعت 14:30 تا 16:45",
        "ساعت 09:30 تا 10:45 و 120 متر",
        "ساعت 8:00 و 9:15 و 10:30 و 11:45",
        "تاریخ 1405/10/02 ساعت 14:30 تا 16:45",
        "between 14:30 and 16:45",
        "هفته 12 و 13 و 14 و 15",
        "هفته‌های 12، 13، 14 و 15",
        "خط 10 تا 15 و 20 تا 25",
        "بار 80% و 95% و 100%",
        "week 12, 13, 14 and 15",
    ],
)
def test_rev1151_ordinary_numbers_stay_in_a_question(text: str, sees: bool) -> None:
    s = screened(text, sees=sees)
    assert (s.refusal, s.outbound) == (None, outbound.canonical(text))


@pytest.mark.parametrize("sees", [True, False])
@pytest.mark.parametrize("text", ["سریال 7731 و 7732", "سریال‌های 97731، 97732 و 97733", "serials 7731, 7732"])
def test_rev1151_serials_that_are_not_found_become_markers(text: str, sees: bool) -> None:
    s = screened(text, sees=sees)
    assert s.refusal is None and s.outbound and MARKER in s.outbound
    assert not any(x.isdigit() for x in s.outbound)
    assert [r.outcome for r in s.references] == ["NOT_FOUND"] * len(s.references) and s.references


FORMS = ["{}", "{} متر", "ساعت {}", "هفته {}", "سریال {}", "خط 1: {} دقیقه", "مقدار {} و 1200 متر", "{}%"]
MORE_SPLITS = [
    "0912 و 345 و 6789",
    "0912، 345، 6789",
    "912 و 345 و 6789",
    "912، 345، 6789",
    "09:12 و 345 و 6789",
    "09:12 12:34 5:34",
    "09:12-12:34-5:34",
    "98 912 345 6789",
    "+98 و 912 و 345 و 6789",
    "0912%345%6789",
    "912%345%6789",
    "0912\n345\n6789",
    "021 8812 3456",
    "6037 9911 1111 1111",
    "88 12 34 56",
]


def allowed_form(number: str, form: str) -> bool:
    """A quantity up to six digits with its unit, or one group after «سریال» (it becomes the marker)."""
    quantity = number == "۸۵۰,۰۰۰" and form.endswith((" متر", "دقیقه", "%"))
    return quantity or (form == "سریال {}" and "\u20e3" in number)


HIDDEN = [
    form.format(number)
    for number in SPLIT + AMOUNTS + MORE_SPLITS
    for form in FORMS
    if not allowed_form(number, form)
]


@pytest.mark.parametrize("text", HIDDEN)
def test_rev1151_no_split_number_hides_in_an_ordinary_form(text: str) -> None:
    for sees in (True, False):
        assert screened(text, sees=sees).refusal is not None, text
    assert blocked(text), text


# ------------------------------------------------------------------------- REV-1151: answers
VALUES = (
    "480.000000",
    "600.000000",
    "520.000000",
    "1250.500000",
    "333.333333",
    "12",
    "2030-01-10T10:00:00+00:00",
)


@pytest.mark.parametrize(
    "text",
    [
        "خط ۱: ۴۸۰ از ۶۰۰ دقیقه، خط ۲: ۵۲۰ از ۶۰۰ دقیقه [1]",
        "بار ۴۸۰ و ۵۲۰، ظرفیت ۶۰۰ و ۶۰۰ [1]",
        "480/600 و 520/600 [1]",
        "| خط | بار | ظرفیت |\n| 1 | 480 | 600 |\n| 2 | 520 | 600 | [1]",
        "بار:\n480\n520\n600\n1,250.5 [1]",
        "مقدار 1250.5، 1251، 333.33 و 333 است [1]",
        "از 2030-01-10T10:00 تا 2030-01-10T12:30 [1]",
        "از ساعت 10:00 تا 12:30 و 14:30 تا 16:45 [1]",
        "مجموع 1000 از 1200 دقیقه [1]",
    ],
)
def test_rev1151_returned_figures_pass_in_an_answer(text: str) -> None:
    assert not blocked(text, *VALUES)


@pytest.mark.parametrize("number", SPLIT + MORE_SPLITS)
def test_rev1151_returned_figures_do_not_cover_a_phone_number(number: str) -> None:
    for values in ((), VALUES, ("234", "567", "89", "345", "12")):
        assert blocked(f"شماره {number} است [1]", *values), (number, values)


def test_rev1151_a_figure_that_was_not_returned_is_judged() -> None:
    text = "بار 8812 و 3456 [1]"
    assert blocked(text) and blocked(text, "480.000000") and not blocked(text, "8812.0", "3456.000000")
    assert blocked("شماره 021، 8812، 3456 [1]", "8812", "3456")  # an unknown group with a leading zero
    assert not outbound.KnownNumbers(["91"]).holds("091") and outbound.KnownNumbers(["091"]).holds("091")


@pytest.fixture
def aw(monkeypatch: pytest.MonkeyPatch, db: None) -> AiWorld:
    return a.world(monkeypatch)


def test_rev1151_a_plan_answer_with_four_figures_works(aw: AiWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    def load(used: str) -> dict[str, Any]:
        return {
            "line_id": str(uuid.uuid4()),
            "demand_person_min": used,
            "available_person_min": "6000.000000",
            "demand_machine_min": None,
            "available_machine_min": None,
        }

    plan = control_tower() | {
        "schedule_version_id": str(uuid.uuid4()),
        "active_serial_count": 1875,
        "line_load": [load("4800.000000"), load("5200.000000")],
    }
    monkeypatch.setattr(tools, "control_tower", lambda **_k: plan)
    text = "بار ۴۸۰۰ و ۵۲۰۰، ظرفیت ۶۰۰۰ و ۶۰۰۰، سریال فعال ۱۸۷۵ [1]"
    with running(aw, use("planning_overview"), say(text)):
        r = answered(aw.seer, "بار خط‌ها در هفته 12 و 13 و 14 و 15 چقدر است؟")
        assert (r.state, r.refusal_reason) == ("ANSWERED", None)
        assert conversations.request(aw.seer.caller, r.pk)["answer_text"] == outbound.canonical(text)
    with running(aw, use("planning_overview"), say("بار ۴۸۰۰، تماس ۸۸۱۲ و ۳۴۵۶ [1]")):
        bad = answered(aw.seer, "بار خط‌ها چقدر است؟")
    assert (bad.state, bad.refusal_reason) == ("REFUSED", "OUTPUT_BLOCKED")


# ----------------------------------------------------------------------- REV-1152: both halves of the recheck
def test_rev1152_only_the_tool_permission_is_revoked(aw: AiWorld) -> None:
    no = aw.order.order_no

    def revoke(_m: Any) -> Any:
        assert AiToolPermission.objects.filter(tool_key="order_lookup", status="ACTIVE").exists()
        for p in AiToolPermission.objects.filter(tool_key="order_lookup", status="ACTIVE"):
            tool_policy.revoke(aw.owner.caller, p.pk, expected_version=p.row_version, reason="synthetic")
        return say(f"سفارش {no} آماده [1]")

    with running(aw, use("order_lookup", order=no), revoke):
        r = answered(aw.seer, f"وضعیت سفارش {no}")
    assert (r.state, r.refusal_reason, r.answer_ciphertext) == ("REFUSED", "TOOL_DENIED", None)


def test_rev1152_only_the_right_of_a_section_is_lost(aw: AiWorld) -> None:
    serial = aw.serial.serial_number

    w.grant("employee", "identity.serial.read")  # the serial, but not its order

    def lose(_m: Any) -> Any:
        lose_orders(aw)
        # the tool itself is still open for this person
        assert tools.closed_for(aw.seer.caller, policy.TOOLS["serial_tracking"]) is None
        return say("آماده [1]")

    with running(aw, use("serial_tracking", serial=serial), lose):
        r = answered(aw.seer, f"ردیابی سریال {serial}")
    assert (r.state, r.refusal_reason, r.answer_ciphertext) == ("REFUSED", "TOOL_DENIED", None)


# ------------------------------------------------------------------------------- REV-1153: impossible reports
IMPOSSIBLE = [Usage(-5, 1), Usage(1, -1), Usage(10**12, 1), Usage(1, 10**30), Usage(float("nan"), 1)]  # type: ignore[arg-type]


@pytest.mark.parametrize("usage", IMPOSSIBLE)
def test_rev1153_an_impossible_report_stops_the_gateway(aw: AiWorld, usage: Usage) -> None:
    no = aw.order.order_no
    with running(aw, use("order_lookup", order=no), say("x"), usage=usage) as p:
        r = ask(aw.seer, f"وضعیت سفارش {no}")
        waiting = ask(aw.seer, f"وضعیت سفارش {no}")
        runner.run_queued()
        r.refresh_from_db()
        waiting.refresh_from_db()
        assert (r.state, r.error_code) == ("FAILED", "COST_REPORT_ABOVE_BOUND") and len(p.messages) == 1
        assert r.charged_amount == r.reserved_amount and (r.input_tokens, r.output_tokens) == (0, 0)
        assert waiting.refusal_reason == "PROVIDER_DISABLED"
        assert AiUsage.objects.get().reserved_amount == 0
        assert budget.usage_rows(aw.owner.caller)[0]["excess_count"] == 1
        assert gateway.status(aw.owner.caller)["stopped_by"] == "COST_REPORT"
    audit = AuditEvent.objects.get(action="platform.ai_gateway.disable")
    assert audit.after and audit.after["reported"] == "IMPOSSIBLE"


def test_rev1153_also_when_the_question_was_cancelled(aw: AiWorld) -> None:
    def cancel(_m: Any) -> Any:
        r = AiRequest.objects.get(state="RUNNING")
        conversations.cancel(aw.seer.caller, r.pk, expected_version=r.row_version)
        return say("x")

    with running(aw, cancel, usage=Usage(-1, 0)):
        r = answered(aw.seer, "کدام تعهدها دیر است؟")
    assert r.state == "CANCELLED" and r.charged_amount == r.reserved_amount
    assert AiGateway.objects.get().state == "SUSPENDED"
