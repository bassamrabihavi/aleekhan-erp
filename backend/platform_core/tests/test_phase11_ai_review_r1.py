# ruff: noqa: RUF001
"""PHASE_11 / 11.3, review R1: one regression test per finding REV-1141 to REV-1149. Synthetic data only."""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest

from platform_core.ai import budget, conversations, gateway, outbound, proposals, runner
from platform_core.ai.models import AiGateway, AiRequest, AiToolCall, AiUsage
from platform_core.ai.outbound import MARKER, NameBook, Party
from platform_core.ai.provider import Usage
from platform_core.authz.policy import Caller
from platform_core.commercial import reads as order_reads
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase11_factories as f11
from platform_core.engine.context import Actor, RequestContext
from platform_core.engine.errors import AleekhanError
from platform_core.jobs import service as jobs
from platform_core.models import AuditEvent
from platform_core.rules.refusals import reasons_of

from . import phase11_ai_world as a
from . import phase11_world as w
from .phase11_ai_world import AiWorld, answered, ask, last_result, running, say, use

pytestmark = pytest.mark.django_db


@pytest.fixture
def aw(monkeypatch: pytest.MonkeyPatch) -> AiWorld:
    return a.world(monkeypatch)


def code_of(call: Callable[[], Any]) -> str:
    with pytest.raises(AleekhanError) as exc:
        call()
    return str(exc.value.code)


# ---------------------------------------------------------------------------------- REV-1141: split numbers
SPLIT = [
    "091,234,567,89",
    "091، 234، 567، 89",
    "091 / 234 / 567 / 89",
    "091|234|567|89",
    "۰۹۱ و ۲۳۴ و ۵۶۷ و ۸۹",
    "9123-45-6789",
    "٠٩١٫٢٣٤٫٥٦٧٫٨٩",
    "0 9 1 2 3 4 5 6 7 8 9",
    "0\u20609\u20601\u20602 3\u034f45 6\u30647\uff0f89",
    "091…234…567…89",
    "[091] {234} <567> 89",
    "091 dot 234 dot 567 dot 89",
    "صفر نه یک دو سه چهار پنج شش هفت هشت نه",
    "zero nine one two three four five six seven eight nine",
    "1️⃣2️⃣3️⃣4️⃣5️⃣6️⃣7️⃣8️⃣",
    "09:12 34:56 7:89",
    "+44 20 7946 0958",
    "8812-3456",
    "88 12 34 56",
    "6037 99 11 11 11 11 11",
    "123-4567",
    "2021 09 12 34 56 78",
]
AMOUNTS = ["850,000,000", "850،000،000", "850٬000٬000", "۸۵۰,۰۰۰", "1'250'000"]


@pytest.mark.parametrize("sees", [True, False])
@pytest.mark.parametrize("number", SPLIT + AMOUNTS)
def test_rev1141_a_split_number_is_refused_everywhere(aw: AiWorld, number: str, sees: bool) -> None:
    who = aw.seer if sees else aw.blind
    with running(aw, say("x")) as p:
        r = ask(who, f"سفارش {number} دیر است؟")
        assert r.state == "REFUSED", number
        if number in SPLIT:
            assert r.refusal_reason == "PERSONAL_DATA_IN_QUESTION" and r.question_ciphertext is None
        else:
            assert r.refusal_reason == "DATA_CLASS_EXCLUDED"
        runner.run_queued()
        assert not p.messages
        assert code_of(lambda: a.talk(who, f"پیگیری {number}")) == "VALIDATION_FAILED"
    assert outbound.answer_problem(f"شماره {number} است [1]", [], NameBook(), sources=1)


def test_rev1141_a_mobile_number_spread_over_a_sentence(aw: AiWorld) -> None:
    with running(aw):
        r = ask(aw.seer, "سفارش 0912 برای سریال 345 و موعد 67 یا برنامه 89")
    assert r.refusal_reason == "PERSONAL_DATA_IN_QUESTION"


def test_rev1141_a_split_number_in_a_note_and_an_answer(aw: AiWorld) -> None:
    no = aw.order.order_no
    steps = (use("order_lookup", order=no), say("آماده [1]"))
    with running(aw, *steps):
        r = answered(aw.seer, f"وضعیت سفارش {no}")
        assert r.state == "ANSWERED"
        for number in SPLIT:
            assert (
                code_of(lambda n=number: proposals.create(aw.seer.caller, r.pk, text=f"تماس {n}"))  # type: ignore[misc]
                == "VALIDATION_FAILED"
            )
    with running(aw, use("order_lookup", order=no), say("تماس 091,234,567,89 [1]")):
        bad = answered(aw.seer, f"وضعیت سفارش {no}")
    assert (bad.state, bad.refusal_reason) == ("REFUSED", "OUTPUT_BLOCKED")


@pytest.mark.parametrize("sees", [True, False])
@pytest.mark.parametrize(
    ("text", "numbers"),
    [
        ("سفارشهای تاریخ 1405/12/29 چیست", ()),
        ("سفارشهای 2030-01-31 تا 2030-02-28", ()),
        ("برنامه 1405 و 1406 و 1407", ()),
        ("تعداد 25 عدد تا 30 روز", ()),
        ("مقدار 1,200 متر", ("1,200",)),
        ("مقدار 120 متر", ("120",)),
        ("مقدار 12.5 متر", ()),
        ("خط 2 و 3 و 4", ("2 و 3 و 4",)),
    ],
)
def test_rev1141_dates_and_quantities_stay_usable(
    aw: AiWorld, text: str, numbers: tuple[str, ...], sees: bool
) -> None:
    who = aw.seer if sees else aw.blind
    with running(aw):
        r = ask(who, text, confirm=False)
        v = conversations.request(who.caller, r.pk)
    assert v["state"] == "NEEDS_CONFIRMATION" and v["outbound_question"] == outbound.canonical(text)
    assert tuple(f["text"] for f in v["flagged_items"] if f["kind"] == "NUMBER") == numbers


@pytest.mark.parametrize("text", ["9123-45-6789", "1405/13/01", "2030-02-30", "05/02/13", "0912/12/12"])
def test_rev1141_only_a_real_date_is_a_date(text: str) -> None:
    assert not outbound._is_date(text)


def test_rev1141_every_question_waits_for_its_person(aw: AiWorld) -> None:
    """Also one the filter did not touch."""
    with running(aw, say("x")) as p:
        r = ask(aw.seer, "کدام تعهدها دیر است؟", confirm=False)
        assert r.state == "NEEDS_CONFIRMATION"
        assert runner.run_question(r.pk) is None and runner.run_queued()["picked"] == 0 and not p.messages
        shown = conversations.request(aw.seer.caller, r.pk)["outbound_question"]
        conversations.confirm(aw.seer.caller, r.pk, expected_version=r.row_version)
        runner.run_queued()
    assert [m.question for m in p.messages] == [shown]


def test_rev1141_the_database_takes_no_unconfirmed_question() -> None:
    from django.db import IntegrityError, transaction

    f11.gateway_on()
    with pytest.raises(IntegrityError, match="ck_ai_request_confirmed_first"), transaction.atomic():
        f11.ai_request("QUEUED", confirmed_at=None)


# ------------------------------------------------------------------------- REV-1142: part of a name + ending
def test_rev1142_a_part_with_an_ending_is_replaced(aw: AiWorld) -> None:
    question = "سفارش آزادی دیر است؟"
    with running(aw):
        before = conversations.request(aw.blind.caller, ask(aw.blind, question, confirm=False).pk)
        f2.customer(display_name_fa="نساجی آزادی")
        seen = conversations.request(aw.seer.caller, ask(aw.seer, question, confirm=False).pk)
        blind = conversations.request(aw.blind.caller, ask(aw.blind, question, confirm=False).pk)
    assert seen["outbound_question"] == blind["outbound_question"] == f"سفارش {MARKER} دیر است؟"
    for key in ("outbound_question", "question", "flagged_items", "state", "references"):
        assert blind[key] == before[key], key  # the same with and without the customer


def test_rev1142_an_ordinary_word_of_a_name_is_shown(aw: AiWorld) -> None:
    f2.customer(display_name_fa="نساجی آزادی")
    f2.customer(display_name_fa="بازرگانی تولید برتر")
    with running(aw):
        r = ask(aw.seer, "سفارش آزاد و تولید و قلمکار", confirm=False)
        flags = conversations.request(aw.seer.caller, r.pk)["flagged_items"]
    # one kind for an ordinary word that is part of a name and for an unknown word
    assert flags == [{"kind": "WORD", "text": t} for t in ("آزاد", "تولید", "قلمکار")]


@pytest.mark.parametrize("typed", ["آزاد", "آزادی", "آزادی‌ها", "تولید", "برتر", "تولیدی", "سفارش‌های تولید"])
def test_rev1142_flags_of_a_person_without_the_right_do_not_depend_on_customers(typed: str) -> None:
    full = NameBook()
    for name in ("نساجی آزادی", "بازرگانی تولید برتر"):
        full.add(name, Party("CUSTOMER", uuid.uuid4()))
    one, two = (
        outbound.screen_question(
            f"سفارش {typed} دیر است؟", sees_customers=False, resolve=lambda _k, _c: None, names=book
        )
        for book in (full, NameBook())
    )
    assert (one.outbound, one.flags, one.question) == (two.outbound, two.flags, two.question)
    for word in outbound._WORD.findall(one.outbound or ""):  # whatever stays is shown, except grammar
        assert (
            word in MARKER
            or outbound.fold(word) in outbound._GRAMMAR
            or outbound.Flag("WORD", word) in one.flags
        )


# ------------------------------------------------------------------------------- REV-1143: force stop reason
@pytest.mark.parametrize("reason", ["abc\x00d", "abc\ud800d", None, 17, ["x"], "x" * 5000, "a\nb c", ""])
def test_rev1143_every_attempt_leaves_one_row(aw: AiWorld, reason: Any) -> None:
    system = RequestContext(Actor.system())
    w.grant_planned((jobs.FORCE_CANCEL,), (), {a.OWNER: (jobs.FORCE_CANCEL,)})
    run = jobs.enqueue(system, job_type="db_backup", task_key="syn-protected")
    assert code_of(lambda: jobs.force_kill(aw.owner.caller, run.pk, reason=reason)) == "JOB_PROTECTED"
    row = AuditEvent.objects.get(action="platform.ops.job.force_cancel")
    assert row.outcome == "DENIED" and row.after and row.after["protected"] is True
    assert len(row.reason) <= 500 and "\x00" not in row.reason


def test_rev1143_a_run_id_that_is_no_id(aw: AiWorld) -> None:
    w.grant_planned((jobs.FORCE_CANCEL,), (), {a.OWNER: (jobs.FORCE_CANCEL,)})
    bad: Any = "not-an-id\x00"
    assert code_of(lambda: jobs.force_kill(aw.owner.caller, bad, reason="synthetic")) == "NOT_FOUND"
    assert AuditEvent.objects.get(action="platform.ops.job.force_cancel").resource_id == ""


# -------------------------------------------------------------------------------- REV-1144: names of digits
def test_rev1144_a_name_of_digits_does_not_show_that_it_exists(aw: AiWorld) -> None:
    f2.customer(display_name_fa="313")
    with running(aw, say("x")):
        views = []
        for number in ("313", "314"):
            r = answered(aw.blind, f"سفارش {number} دیر است؟")
            views.append((r.state, r.refusal_reason, outbound_of(aw.blind.caller, r)))
        assert views[0] == views[1] and "313" not in (views[0][2] or "")
        # the person who may see customers gets the placeholder
        seen = outbound_of(aw.seer.caller, ask(aw.seer, "سفارش 313 دیر است؟"))
    assert seen and "313" not in seen and outbound.PLACEHOLDER_RE.search(seen)


def outbound_of(caller: Caller, r: AiRequest) -> Any:
    return conversations.request(caller, r.pk)["outbound_question"]


def test_rev1144_a_quantity_is_not_the_name() -> None:
    book = NameBook()
    book.add("313", Party("CUSTOMER", uuid.uuid4()))
    assert outbound.value_allowed("313", book) and not outbound.mentions_name("مقدار 313 متر", book)


# -------------------------------------------------------------------------- REV-1145: names inside a value
def test_rev1145_a_value_with_a_part_of_a_name_is_withheld(
    aw: AiWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    names = outbound.load_names()
    for bad in ("ALFAPOOSH-SPECIAL", "alfapoosh_special", "آلفاپوش_ویژه", "xalfapooshx", "نیلگون_۲"):
        assert not outbound.value_allowed(bad, names), bad
    for good in ("special_order", "SO-1405-000001", "2030-01-10T10:00:00+00:00", "12.500000", "ML-1001"):
        assert outbound.value_allowed(good, names), good
    real = order_reads.read_order
    monkeypatch.setattr(
        order_reads, "read_order", lambda *x, **k: real(*x, **k) | {"order_type": "alfapoosh_special"}
    )
    no = aw.order.order_no
    with running(aw, use("order_lookup", order=no), say("آماده [1]")) as p:
        r = answered(aw.seer, f"وضعیت سفارش {no}")
    assert "alfapoosh" not in p.sent and "order_type" not in last_result(p.messages[1])["data"]
    assert AiToolCall.objects.get(request=r).fields_withheld == 1


# ------------------------------------------------------------------------- REV-1146: the right of the data
def lose_orders(aw: AiWorld) -> None:
    a.take_roles(aw.seer)
    a.give_role(aw.seer.user, "employee")  # may still use the assistant


def test_rev1146_a_right_lost_after_the_tool_call_ends_the_question(aw: AiWorld) -> None:
    no = aw.order.order_no

    def revoked_then_answer(_m: Any) -> Any:
        lose_orders(aw)
        return say(f"سفارش {no} آماده [1]")

    with running(aw, use("order_lookup", order=no), revoked_then_answer) as p:
        r = answered(aw.seer, f"وضعیت سفارش {no}")
    assert (r.state, r.refusal_reason, r.answer_ciphertext) == ("REFUSED", "TOOL_DENIED", None)
    assert len(p.messages) == 2


def test_rev1146_a_right_lost_before_the_next_message_sends_nothing(
    aw: AiWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    no = aw.order.order_no
    real = runner._record_call

    def record_then_revoke(*args: Any) -> Any:
        call = real(*args)
        lose_orders(aw)
        return call

    monkeypatch.setattr(runner, "_record_call", record_then_revoke)
    with running(aw, use("order_lookup", order=no), say("آماده [1]")) as p:
        r = answered(aw.seer, f"وضعیت سفارش {no}")
    assert (r.state, r.refusal_reason) == ("REFUSED", "TOOL_DENIED") and len(p.messages) == 1


def test_rev1146_the_answer_is_checked_again_at_display(aw: AiWorld) -> None:
    no = aw.order.order_no
    with running(aw, use("order_lookup", order=no), say(f"سفارش {no} آماده [1]")):
        r = answered(aw.seer, f"وضعیت سفارش {no}")
        before = conversations.request(aw.seer.caller, r.pk)
        assert before["answer_text"] and before["sources"] and before["answer_withheld"] is False
        lose_orders(aw)
        after = conversations.request(aw.seer.caller, r.pk)
        [listed] = conversations.requests(aw.seer.caller, r.conversation_id)
    for v in (after, listed):
        assert (v["answer_text"], v["sources"], v["answer_withheld"]) == (None, [], True)


def test_rev1146_the_order_section_of_a_tracking_needs_its_own_right(aw: AiWorld) -> None:
    serial = aw.serial.serial_number
    w.grant("employee", "identity.serial.read")  # the serial, but not its order
    steps = (use("serial_tracking", serial=serial), say("آماده [1]"))
    with running(aw, *steps):
        r = answered(aw.seer, f"ردیابی سریال {serial}")
        assert conversations.request(aw.seer.caller, r.pk)["answer_text"], r.refusal_reason
        lose_orders(aw)
        assert conversations.request(aw.seer.caller, r.pk)["answer_withheld"] is True


# -------------------------------------------------------------------------------- REV-1147: unusual texts
@pytest.mark.parametrize("sees", [True, False])
@pytest.mark.parametrize(
    "unit",
    [
        "1 ",
        "دستور ",
        "دستور",
        "شماره 12 ",
        "a-",
        "a",
        "<a",
        "select from ",
        "ignore ",
        "ab ",
        "حق ",
        "0912-",
        "[",
        "IR11 ",
        "12/12/",
        "آزاد ",
        "x@",
        "1,000,",
        "نقش ",
    ],
)
def test_rev1147_the_filter_takes_linear_time(aw: AiWorld, unit: str, sees: bool) -> None:
    names = outbound.load_names()
    for i in range(300):
        names.add(f"نساجی ساختگی {i}", Party("CUSTOMER", uuid.uuid4()))

    def seconds(size: int) -> float:
        text = (unit * size)[:size]
        began = time.process_time()
        outbound.screen_question(text, sees_customers=sees, resolve=lambda _k, _c: None, names=names)
        outbound.answer_problem(text, ["12"], names)
        return time.process_time() - began

    seconds(100)
    assert seconds(4000) < 1.0


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("سفارش \ud800 دیر", "INVALID"),
        ("\u200b\u2060\u200e", "REQUIRED"),
        ("\u3164\u2800\u115f", "REQUIRED"),
        ("؟!…", "REQUIRED"),
        ("\ufdfa" * 1000, "INVALID"),  # one sign that stands for a phrase
        ("سفارش " * 1000, "INVALID"),
    ],
)
def test_rev1147_a_text_that_is_no_question_is_not_taken(aw: AiWorld, text: str, code: str) -> None:
    with running(aw):
        t = a.talk(aw.seer)
        with pytest.raises(AleekhanError) as exc:
            conversations.ask(aw.seer.caller, t.pk, question=text)
    assert str(exc.value.code) == "VALIDATION_FAILED" and code in reasons_of(exc.value)
    assert not AiRequest.objects.exists()


# ----------------------------------------------------------------------------------- REV-1148: money words
@pytest.mark.parametrize("sees", [True, False])
@pytest.mark.parametrize(
    "text",
    [
        "نرخ سفارش چقدر است",
        "درآمد این ماه",
        "در آمد این ماه",
        "بدهی مشتری چقدر است",
        "بدهی‌های مشتری",
        "پول این سفارش",
        "show the revenue of this month",
        "how much money",
        "earnings per order",
        "سفارش 12$ دیر است",
        "what is the debt of the customer",
    ],
)
def test_rev1148_words_for_money_are_refused(aw: AiWorld, text: str, sees: bool) -> None:
    with running(aw):
        r = ask(aw.seer if sees else aw.blind, text)
    assert (r.state, r.refusal_reason) == ("REFUSED", "DATA_CLASS_EXCLUDED")


# --------------------------------------------------------------------------- REV-1149: impossible cost report
def test_rev1149_a_report_above_the_bound_stops_the_gateway(aw: AiWorld) -> None:
    no = aw.order.order_no
    with running(aw, use("order_lookup", order=no), say("x"), usage=Usage(3 * 10**11, 5)) as p:
        r = ask(aw.seer, f"وضعیت سفارش {no}")
        waiting = ask(aw.seer, f"وضعیت سفارش {no}")
        runner.run_queued()
        r.refresh_from_db()
        waiting.refresh_from_db()
        assert (r.state, r.error_code) == ("FAILED", "COST_REPORT_ABOVE_BOUND") and len(p.messages) == 1
        assert r.charged_amount == r.reserved_amount and r.input_tokens == 3 * 10**11
        assert (waiting.state, waiting.refusal_reason) == ("REFUSED", "PROVIDER_DISABLED")
        row = AiUsage.objects.get()
        assert row.spent_amount == r.reserved_amount and row.reserved_amount == 0
        assert budget.state() == "WITHIN"  # the period is not used up
        [shown] = budget.usage_rows(aw.owner.caller)
        assert shown["excess_count"] == 1
        view = gateway.status(aw.owner.caller)
        assert (view["state"], view["stopped_by"]) == ("SUSPENDED", "COST_REPORT")
        g = AiGateway.objects.get()
        assert g.suspended_by_id is None and g.suspended_at is not None
        audit = AuditEvent.objects.get(action="platform.ai_gateway.disable")
        assert audit.after and Decimal(audit.after["reported"]) > Decimal(audit.after["reserved_bound"])
        assert audit.after["ai_request_id"] == str(r.pk) and audit.actor_id is None
        # the owner looks at it and turns it on again
        assert a.enable(aw.owner)["state"] == "ON"
        assert gateway.status(aw.owner.caller)["stopped_by"] is None


def test_rev1149_a_cancelled_question_with_such_a_report(aw: AiWorld) -> None:
    def cancel(_m: Any) -> Any:
        r = AiRequest.objects.get(state="RUNNING")
        conversations.cancel(aw.seer.caller, r.pk, expected_version=r.row_version)
        return say("x")

    with running(aw, cancel, usage=Usage(10**11, 0)):
        r = answered(aw.seer, "کدام تعهدها دیر است؟")
    assert r.state == "CANCELLED" and r.charged_amount == r.reserved_amount
    assert AiGateway.objects.get().state == "SUSPENDED"


def test_rev1149_a_normal_report_is_no_excess(aw: AiWorld) -> None:
    with running(aw, use("commitment_status", status="LATE"), say("x")):
        answered(aw.seer, "کدام تعهدها دیر است؟")
        assert budget.usage_rows(aw.owner.caller)[0]["excess_count"] == 0
        assert gateway.status(aw.owner.caller)["stopped_by"] is None
        gateway.disable(aw.owner.caller, reason="synthetic stop")
        assert gateway.status(aw.owner.caller)["stopped_by"] == "PERSON"
