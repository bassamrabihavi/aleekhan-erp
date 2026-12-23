# ruff: noqa: RUF001
"""PHASE_11 / 11.4 follow-up, REV-1162: letters in an id or a placeholder that the system made are no word.
Everything a person or the model wrote is judged as before. Synthetic data only."""

from __future__ import annotations

import random
import uuid

import pytest

from platform_core.ai import outbound, placeholders, proposals, texts
from platform_core.ai.outbound import MARKER, NameBook, Party
from platform_core.engine.errors import ValidationFailed

from . import phase11_ai_world as a
from .phase11_ai_world import AiWorld, answered, ask, running, say, use

IDS = [
    "39fee67e-0000-4000-8000-000000000001",
    "10000000-0000-4000-8000-00000000f6ee",
    "1000000f-ee00-4000-8000-000000000001",
    "fee00000-fee0-4fee-8fee-fee000000fee",
]


def blocked(text: str, pk: str, *, known: bool = True) -> bool:
    ids = {uuid.UUID(pk)} if known else set()
    return outbound.answer_problem(text, [], NameBook(), sources=1, system_ids=ids)


@pytest.mark.parametrize("pk", IDS)
@pytest.mark.parametrize(
    "text", ["ماده {} آماده است [1]", "ماده:{}", "ماده{}است", "({})", "{}، {}", "ماده {}.", "شناسه «{}»"]
)
def test_a_known_id_is_no_money_word(pk: str, text: str) -> None:
    assert not blocked(text.replace("{}", pk), pk)
    assert not blocked(text.replace("{}", pk.upper()), pk)


@pytest.mark.parametrize("pk", IDS)
@pytest.mark.parametrize(
    "text",
    [
        "ماده {} fee",
        "fee: {}",
        "ماده {}fee",  # glued: no longer the id alone
        "f {} e e",  # a word split by the id
        "ماده {} قیمت بالا",
        "ماده {} ریال",
        "ماده {} مبلغ 12",
        "$ {}",
        "ماده {} 12,500,000",
        "0912 345 67 89 برای {}",
        "09{}12 345 67 89",
        "0912 {} 345 6789",
        "{} 02188776655",
    ],
)
def test_money_words_amounts_and_phone_numbers_next_to_an_id_are_refused(pk: str, text: str) -> None:
    assert blocked(text.replace("{}", pk), pk)


@pytest.mark.parametrize("pk", IDS)
def test_an_id_that_the_question_does_not_know_stays_judged(pk: str) -> None:
    assert blocked(f"ماده {pk}", pk, known=False)
    typed = outbound.screen_question(
        f"وضعیت {pk}", sees_customers=True, resolve=lambda _k, _c: None, names=NameBook()
    )
    assert str(typed.refusal) == "DATA_CLASS_EXCLUDED"


@pytest.mark.parametrize("word", ["fee", "Fee", "f-e-e", "FEES"])
def test_the_word_itself_is_refused_in_a_question(word: str) -> None:
    s = outbound.screen_question(
        f"{word} این ماده", sees_customers=True, resolve=lambda _k, _c: None, names=NameBook()
    )
    assert str(s.refusal) == "DATA_CLASS_EXCLUDED"


def test_a_note_may_copy_ids_and_placeholders_of_its_question_only() -> None:
    mine, other = "CUSTOMER_FEE2AAAABBBB", "CUSTOMER_FEE3AAAABBBB"
    pk = uuid.UUID(IDS[0])

    def kept(text: str) -> str | None:
        return outbound.screen_note(
            text,
            sees_customers=True,
            names=NameBook(),
            known_names={mine: Party("CUSTOMER", uuid.uuid4())},
            system_ids={pk},
        )

    assert kept(f"پیگیری {mine} و {pk}") == f"پیگیری {mine} و {pk}"
    for bad in (f"پیگیری {other}", f"پیگیری {IDS[1]}", f"{mine} fee", f"{pk} قیمت", "پیگیری fee"):
        assert kept(bad) is None, bad


@pytest.mark.django_db
def test_a_placeholder_with_such_letters_works_from_question_to_note(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    aw: AiWorld = a.world(monkeypatch)

    def made(kind: str) -> str:
        return f"{kind}_FEE2AAAABBBB"

    monkeypatch.setattr(outbound, "new_placeholder", made)
    monkeypatch.setattr(placeholders, "new_placeholder", made)
    no, mark = aw.order.order_no, "CUSTOMER_FEE2AAAABBBB"
    with running(aw, use("order_lookup", order=no), say(f"سفارش {mark}ها آماده است [1]")) as p:
        r = answered(aw.seer, f"وضعیت سفارش {no} برای {a.CUSTOMER} چیست")
        assert (r.state, r.refusal_reason) == ("ANSWERED", None)
        assert mark in p.sent and a.CUSTOMER not in p.sent
        note = proposals.create(aw.seer.caller, r.pk, text=f"پیگیری {mark}")
    assert a.CUSTOMER in proposals.view(aw.seer.caller, note)["text"]


# ------------------------------------------------------------------- REV-1165: glued to an id that is known
FA, LATIN = "آلفاپوش", "Alfapoosh"
GLUED_NAMES = [
    "سفارش {n}{} آماده است",
    "سفارش {}{n} آماده است",
    "سفارش {n}_{} آماده است",
    "سفارش {}_{n} آماده است",
    "سفارش {n}-{} آماده است",
    "سفارش {n}:{} آماده است",
    "{n}__{}__",
]
GLUED_NUMBERS = [
    "1_{}_2500000",
    "021887_{}_76655",
    "021887{}76655",
    "021887-{}-76655",
    "021887 {} 76655",
    "0912{}3456789",
    "0912_{}_345_6789",
    "12,500,000{}",
    "{}_12,500,000",
    "12,500_{}_,000 ریال",
    "قیمت{}",
    "fee_{}",
    "{}_fee",
    "قی{}مت",
]


def book(*names: str) -> NameBook:
    out = NameBook()
    for n in names:
        out.add(n, Party("CUSTOMER", uuid.uuid4()))
    return out


def noted(text: str, pk: str, names: NameBook, *, sees: bool = True) -> str | None:
    return outbound.screen_note(
        text, sees_customers=sees, names=names, known_names={}, system_ids={uuid.UUID(pk)}
    )


RANDOM = [str(uuid.UUID(int=random.Random(n).getrandbits(128), version=4)) for n in range(60)]  # noqa: S311 - test data


@pytest.mark.parametrize("name", [FA, LATIN])
@pytest.mark.parametrize("form", GLUED_NAMES)
def test_rev1165_a_name_glued_to_an_id(form: str, name: str) -> None:
    names = book(FA, LATIN)
    for pk in (*IDS, *RANDOM):
        for shown in (pk, pk.upper()):
            text = form.replace("{n}", name).replace("{}", shown)
            assert outbound.answer_problem(text, [], names, sources=1, system_ids={uuid.UUID(pk)}), text
            for sees in (True, False):  # a note never keeps the name: marker, or refused
                kept = noted(text, pk, names, sees=sees)
                assert kept is None or (name not in kept and MARKER in kept), (text, kept)


@pytest.mark.parametrize("name", [FA, LATIN])
@pytest.mark.parametrize("form", GLUED_NAMES)
def test_rev1176_a_name_glued_to_an_id_that_the_model_invented(form: str, name: str) -> None:
    names = book(FA, LATIN)
    for n in range(300):
        pk = str(uuid.UUID(int=random.Random(n + 1000).getrandbits(128), version=4))  # noqa: S311 - test data
        text = form.replace("{n}", name).replace("{}", pk)
        assert outbound.answer_problem(text, [], names, sources=1), text


def test_rev1165_a_name_split_by_an_id_and_no_oracle() -> None:
    names, pk = book(FA), IDS[0]
    text = f"سفارش آلفا{pk}پوش"
    assert outbound.answer_problem(text, [], names, sources=1, system_ids={uuid.UUID(pk)})
    assert noted(text, pk, names) is None
    # a person who may not see customers gets the same for an existing and an invented name
    for form in GLUED_NAMES:
        real, invented = (
            noted(form.replace("{n}", n).replace("{}", pk), pk, names, sees=False) for n in (FA, "بتاپوش")
        )
        assert real == invented and real is not None


@pytest.mark.parametrize("form", GLUED_NUMBERS)
def test_rev1165_an_amount_or_a_phone_number_glued_to_an_id(form: str) -> None:
    for pk in (*IDS, *RANDOM):
        text = form.replace("{}", pk)
        assert blocked(text, pk), text
        assert noted(text, pk, NameBook()) is None, text


def test_rev1162_stays_closed_for_ordinary_answers_about_records() -> None:
    values = ["480.000000", "1200", "7731", "2030-03-01"]
    for pk in (*IDS, *RANDOM):
        for text in (
            f"ماده {pk}: 480 متر، ماده {pk} : 1200 متر [1]",
            f"- {pk}: 480\n- {pk}: 1200",
            f"| {pk} | 480 | 1200 |",
            f"سریال 7731 ({pk}) تا 2030-03-01",
            f"«{pk}»، ماده:{pk}، ماده{pk}است",
        ):
            assert not outbound.answer_problem(
                text, values, book(FA), sources=1, system_ids={uuid.UUID(pk)}
            ), text
        assert noted(f"ماده {pk} بررسی شود", pk, book(FA)) == f"ماده {pk} بررسی شود"


@pytest.mark.django_db
def test_rev1165_from_the_answer_of_the_model_to_the_note(monkeypatch: pytest.MonkeyPatch) -> None:
    aw: AiWorld = a.world(monkeypatch)
    no, pk = aw.order.order_no, str(aw.order.pk)
    for glued in (f"{a.CUSTOMER}{pk}", f"Alfapoosh Leather Co_{pk}", f"021887_{pk}_76655"):
        with running(aw, use("order_lookup", order=no), say(f"سفارش {glued} آماده است [1]")):
            r = answered(aw.seer, f"وضعیت سفارش {no}")
            assert (r.state, r.refusal_reason) == ("REFUSED", "OUTPUT_BLOCKED"), glued
    with running(aw, use("order_lookup", order=no), say(f"سفارش {pk} آماده است [1]")):
        r = answered(aw.seer, f"وضعیت سفارش {no}")
        assert r.state == "ANSWERED"
        note = proposals.create(aw.seer.caller, r.pk, text=f"پیگیری {a.CUSTOMER}{pk}")
        kept = texts.reveal(note.text_ciphertext, note.pk, "text", note.key_ref)
        assert kept and a.CUSTOMER not in kept and pk in kept
        with pytest.raises(ValidationFailed):
            proposals.create(aw.seer.caller, r.pk, text=f"پیگیری 021887_{pk}_76655")


# ------------------------------------------------------------------------------- REV-1166: no server error
@pytest.mark.parametrize("word", ["ماده", "سریال", "محصول", "کالا", "serial"])
@pytest.mark.parametrize("number", ["12,500,000", "12.500.000", "1,250,0000", "12-500-000", "123 456 78"])
def test_rev1166_a_ten_character_number_with_separators_after_a_code_word(word: str, number: str) -> None:
    s = outbound.screen_question(
        f"وضعیت {word} {number}", sees_customers=True, resolve=lambda _k, _c: None, names=NameBook()
    )
    assert s.refusal is not None
    assert blocked(f"وضعیت {word} {number}", IDS[0])
    assert noted(f"وضعیت {word} {number}", IDS[0], NameBook()) is None


@pytest.mark.django_db
def test_rev1166_the_question_is_refused_and_stored(monkeypatch: pytest.MonkeyPatch) -> None:
    aw: AiWorld = a.world(monkeypatch)
    with running(aw, say("x")) as p:
        r = ask(aw.seer, "وضعیت ماده 12,500,000")
        assert (r.state, r.refusal_reason) == ("REFUSED", "DATA_CLASS_EXCLUDED") and not p.messages
