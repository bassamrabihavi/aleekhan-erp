# ruff: noqa: RUF001
"""PHASE_11 / 11.4 follow-up, REV-1162: letters in an id or a placeholder that the system made are no word.
Everything a person or the model wrote is judged as before. Synthetic data only."""

from __future__ import annotations

import uuid

import pytest

from platform_core.ai import outbound, placeholders, proposals
from platform_core.ai.outbound import NameBook, Party

from . import phase11_ai_world as a
from .phase11_ai_world import AiWorld, answered, running, say, use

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
