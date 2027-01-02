"""PHASE_11 / 11.8: a suggestion is a note with a link to a page (DEC-138 (a), employer 2026-12-30 16:14 UTC).

Scripted provider and synthetic data only («محیط آزمایشی — داده ساختگی»). Covers: the closed list, only pages
the person may open (at creation and at every display), nothing but the note is written, no text in audit,
event or stored answer, and that the registry alone does not turn the assistant on.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from platform_core.ai import pages, proposals, retention
from platform_core.ai.models import AiActionProposal, AiRequest
from platform_core.devtools.engine_fixtures import caller, give_role
from platform_core.engine import rules
from platform_core.engine.errors import AleekhanError
from platform_core.identity.models import Permission
from platform_core.models import AuditEvent, IdempotencyRecord, OutboxEvent
from platform_core.rules import gates
from platform_core.rules.refusals import reasons_of

from . import phase11_ai_world as a
from .phase01_api import get, idem, post, session_client
from .phase11_ai_world import AiWorld, running, say, use
from .phase11_api import BODY, ok, refused
from .test_phase11_ai import business_tables

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
NOTES, MAKE = "/ai/action-proposals", "/ai/requests/{request_id}/action-proposals"
TEXT = "یادداشت-محرمانه پیگیری شود"


@pytest.fixture
def aw(monkeypatch: pytest.MonkeyPatch) -> AiWorld:
    return a.world(monkeypatch)


@pytest.fixture
def asked(aw: AiWorld) -> Iterator[AiRequest]:
    no = aw.order.order_no
    with running(aw, use("order_lookup", order=no), say("بهتر است پیگیری شود [1]")):
        r = a.answered(aw.seer, f"وضعیت سفارش {no}")
        assert r.state == "ANSWERED"
        yield r


def test_the_decision_opens_the_note_and_nothing_else() -> None:
    assert rules.APPROVED_RULE_DECISIONS["DEC-138"].startswith("APPROVED option (a)")
    assert gates.closed("createAiActionProposal") == []
    for other in (
        "createAiConversation",
        "askAiQuestion",
        "confirmAiQuestion",
        "enableAiGateway",
        "setAiBudget",
    ):
        assert gates.closed(other) == ["N11-9"]  # DEC-140: no question, so no answered question to note


def test_every_page_of_the_list_has_a_real_right() -> None:
    from .phase11_api import catalogue_rows

    catalogue_rows()
    known = set(Permission.objects.values_list("action", flat=True))
    for no, page in pages.PAGES.items():
        assert page.any_of and set(page.any_of) <= known, no
        assert re.fullmatch(r"(/[a-z][a-z-]*)+", page.path) and page.label_fa, no
    assert not {45, 2, 6, 52} & set(pages.PAGES)  # the assistant itself, and pages that are not built


@pytest.mark.parametrize("bad", [0, 2, 45, 53, 46, True, "29", "/orders", "https://example.org/x"])
def test_only_a_page_of_the_list_that_the_person_may_open(aw: AiWorld, asked: AiRequest, bad: object) -> None:
    """46 (users and security) is in the list, but this person may not open it: the same answer."""
    with pytest.raises(AleekhanError) as exc:
        proposals.create(aw.seer.caller, asked.pk, text="پیگیری", target_page=bad)  # type: ignore[arg-type]
    assert str(exc.value.code) == "VALIDATION_FAILED" and reasons_of(exc.value) == ["INVALID"]
    assert exc.value.errors[0].field == "target_page" and not AiActionProposal.objects.exists()


def test_the_link_follows_the_rights_of_the_moment(aw: AiWorld, asked: AiRequest) -> None:
    note = proposals.create(aw.seer.caller, asked.pk, text="پیگیری", target_page=29)
    plain = proposals.create(aw.seer.caller, asked.pk, text="پیگیری")
    shown = proposals.view(aw.seer.caller, note)
    assert shown["target_link"] == {"page": 29, "label_fa": "ثبت سفارش و کدگذاری", "path": "/orders"}
    assert proposals.view(aw.seer.caller, plain)["target_link"] is None
    a.take_roles(aw.seer)
    give_role(aw.seer.user, "employee")
    now = proposals.view(caller(aw.seer.user), note)
    assert (
        now["target_page"] == 29 and now["target_link"] is None
    )  # the number is no secret, the way is closed
    AiActionProposal.objects.bulk_create(
        [
            AiActionProposal(
                request=asked, text_ciphertext=note.text_ciphertext, key_ref=note.key_ref, target_page=52
            )
        ]
    )
    assert {n["target_link"] is None for n in proposals.list_mine(caller(aw.seer.user))} == {True}


def test_a_note_over_http_writes_the_note_only(aw: AiWorld, asked: AiRequest) -> None:
    c, before = session_client(aw.seer.user), business_tables_committed()
    path = f"/ai/requests/{asked.pk}/action-proposals"
    made = ok(post(c, path, {"text": TEXT, "target_page": 29}, **idem()), MAKE, status=201)
    assert set(made) == {"proposal_id", "status", "row_version"}
    assert business_tables_committed() == before  # no task, no order, no other table of the company
    [shown] = ok(get(c, NOTES), NOTES, "get")["items"]
    assert shown["executable"] is False and shown["target_link"]["path"] == "/orders"
    for extra in (
        "path",
        "url",
        "task",
        "values",
        "command",
        "target_link",
    ):  # no way to carry a write or an address
        data = {"text": "x", "target_page": 29, extra: "https://example.org"}
        refused(post(c, path, data, **idem()), MAKE, "post", 400, "VALIDATION_FAILED")
    for bad in (46, 45, 99):
        refused(
            post(c, path, {"text": "x", "target_page": bad}, **idem()), MAKE, "post", 400, "VALIDATION_FAILED"
        )
    assert AiActionProposal.objects.count() == 1
    kept = json.dumps(
        [list(m.objects.values()) for m in (AuditEvent, OutboxEvent, IdempotencyRecord)],
        default=str,
        ensure_ascii=False,
    )
    assert made["proposal_id"] in kept and "محرمانه" not in kept
    assert "محرمانه".encode() not in bytes(AiActionProposal.objects.get().text_ciphertext or b"")
    assert BODY["createAiActionProposal"]  # the contract test sends one too


def business_tables_committed() -> dict[str, int]:
    """Rows per table that is no table of the assistant, the platform log or the session."""
    skip = ("platform_ai_", "platform_audit", "platform_outbox", "platform_idempotency", "platform_session")
    with connection.cursor() as cur:
        out = {}
        for name in [n for n in business_tables() if not n.startswith(skip)]:
            cur.execute(f"SELECT count(*) FROM {connection.ops.quote_name(name)}")  # noqa: S608 - own table names
            out[name] = cur.fetchone()[0]
        return out


def test_the_words_of_the_filter_count_for_a_note(aw: AiWorld, asked: AiRequest) -> None:
    with pytest.raises(AleekhanError) as exc:
        proposals.create(aw.seer.caller, asked.pk, text="حقوق و دستمزد او را ببین", target_page=29)
    assert str(exc.value.code) == "VALIDATION_FAILED" and exc.value.errors[0].field == "text"


def test_the_text_goes_with_its_question(
    aw: AiWorld, asked: AiRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import timedelta

    from platform_core.engine.context import db_now

    note = proposals.create(aw.seer.caller, asked.pk, text="پیگیری", target_page=29)
    now = db_now()
    for days, kept in ((89, True), (91, False)):
        monkeypatch.setattr(retention, "db_now", lambda using="default", d=days: now + timedelta(days=d))
        retention.purge_texts()
        note.refresh_from_db()
        assert (note.text_ciphertext is not None) is kept, days
    shown = proposals.view(aw.seer.caller, note)
    assert shown["text"] == proposals.DELETED_TEXT


def test_a_longer_list_of_notes_reads_no_more(aw: AiWorld) -> None:
    """Also when every note holds a customer's name, which is read from its own table at display."""

    def cost() -> int:
        with CaptureQueriesContext(connection) as got:
            shown = proposals.list_mine(aw.seer.caller)
        assert all(a.CUSTOMER in n["text"] and n["target_link"] for n in shown)
        return len(got.captured_queries)

    no = aw.order.order_no
    with running(aw, use("order_lookup", order=no), say("پیگیری شود [1]")):
        r = a.answered(aw.seer, f"وضعیت سفارش {no} برای {a.CUSTOMER}")
    for n in range(5):
        proposals.create(aw.seer.caller, r.pk, text=f"پیگیری {a.CUSTOMER}", target_page=29)
        if n == 0:
            one = cost()
    assert cost() == one
