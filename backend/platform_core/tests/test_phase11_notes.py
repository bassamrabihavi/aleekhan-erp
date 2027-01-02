"""PHASE_11 / 11.8: a suggestion is a note with a link to a page (DEC-138 (a), employer 2026-12-30 16:14 UTC).

Scripted provider and synthetic data only («محیط آزمایشی — داده ساختگی»). Covers: the closed list, only pages
the person may open (at creation and at every display), nothing but the note is written, no text in audit,
event or stored answer, the note is kept as written and never reaches the provider, and that the registry
alone does not turn the assistant on.
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from collections.abc import Iterator
from dataclasses import fields
from pathlib import Path
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from platform_core.ai import pages, policy, proposals, retention, text_keys, texts, tools
from platform_core.ai.models import AiActionProposal, AiRequest
from platform_core.ai.outbound import MARKER
from platform_core.ai.provider import OutboundMessage
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.engine import rules
from platform_core.engine.errors import AleekhanError
from platform_core.identity import key_store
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


WRITTEN = [
    "یادداشت ساختگی",  # r10: unknown words became «[نامشخص]»
    f"پیگیری سفارش {a.CUSTOMER} با Zarnegar-77؛ مبلغ 12,500,000 ریال",
    "تماس 09121234568، حقوق و دستمزد او را ببین",
    "خط اول\nخط\tدوم  با دو فاصله، ي و ك عربی، ۱۲۳",
    f"{MARKER} CUSTOMER_AAAAAAAA22 <b>https://example.org</b>",
]


@pytest.mark.parametrize("text", WRITTEN)
def test_a_note_is_kept_as_the_person_wrote_it(aw: AiWorld, asked: AiRequest, text: str) -> None:
    """Employer's coordinator, r11: a note never leaves the company, so the outbound filter is not for it."""
    note = proposals.create(aw.seer.caller, asked.pk, text=text)
    assert proposals.view(aw.seer.caller, note)["text"] == text
    assert texts.reveal(note.text_ciphertext, note.pk, "text", note.key_ref) == text
    assert note.key_ref.startswith("ai-") and text.encode() not in bytes(note.text_ciphertext or b"")


@pytest.mark.parametrize("bad", ["", "  \n ", "x" * 4001, "a\x00b", "a\x1bb", "\ud800", 5, None])
def test_what_a_note_cannot_be(aw: AiWorld, asked: AiRequest, bad: object) -> None:
    with pytest.raises(AleekhanError) as exc:
        proposals.create(aw.seer.caller, asked.pk, text=bad)  # type: ignore[arg-type]
    assert str(exc.value.code) == "VALIDATION_FAILED" and exc.value.errors[0].field == "text"
    assert not AiActionProposal.objects.exists()
    assert proposals.create(aw.seer.caller, asked.pk, text="x" * 4000).pk


# ------------------------------------------------------------------------- a note never reaches the provider
def test_a_note_is_in_nothing_that_is_sent(aw: AiWorld, caplog: pytest.LogCaptureFixture) -> None:
    """Notes of the same conversation, before later questions that read the same order with every tool the
    person has: no word of them is in any message, in the history, in a tool result or in the log."""
    caplog.set_level(logging.DEBUG)
    no, secret = aw.order.order_no, "نشانه‌یگانه-Zq7Kx"
    with running(aw, use("order_lookup", order=no), say("پیگیری شود [1]")) as p:
        talk = a.talk(aw.seer)
        first = a.answered(aw.seer, f"وضعیت سفارش {no}", talk_id=talk.pk)
        assert first.state == "ANSWERED"
        for _ in range(3):
            proposals.create(aw.seer.caller, first.pk, text=f"{secret} {no} {a.CUSTOMER}", target_page=29)
        sent = len(p.messages)
    usable = [t.key for t in tools.usable(aw.seer.caller)]
    assert usable
    for key in usable:
        arguments = {k: no for k in policy.TOOLS[key].arguments}
        with running(aw, use(key, **arguments), say("پیگیری شود [1]")) as q:
            a.answered(aw.seer, f"وضعیت سفارش {no}", talk_id=talk.pk)
            assert q.messages and (key != "order_lookup" or len(q.messages) == 2), key
            for form in (secret, "نشانه‌یگانه", "Zq7Kx"):
                assert form not in q.sent, key
                assert json.dumps(form)[1:-1] not in q.sent, key
    assert sent and secret not in p.sent and "Zq7Kx" not in caplog.text
    assert len(proposals.list_mine(aw.seer.caller)) == 3


PROGRAM = Path(proposals.__file__).parents[1]


def _sources() -> dict[str, str]:
    """The program without tests, migrations and the makers of test data."""
    out = {str(p.relative_to(PROGRAM).as_posix()): p.read_text("utf-8") for p in PROGRAM.rglob("*.py")}
    return {k: v for k, v in out.items() if k.split("/")[0] not in ("tests", "migrations", "devtools")}


def test_only_the_notes_themselves_read_the_table_of_the_notes() -> None:
    """Proof without running: who can read a note, and where a message to the provider is made."""
    sources = _sources()
    assert len(sources) > 200
    table = re.compile(r"AiActionProposal|ai_?action_?proposal", re.IGNORECASE)
    assert {k for k, v in sources.items() if table.search(v)} == {
        "ai/models.py",  # the table
        "ai/proposals.py",  # write, own list, dismiss
        "ai/text_keys.py",  # which keys are in use: counts rows, opens nothing
        "api/phase11/ai_views.py",  # the three operations of the person
        "engine/events.py",  # the names of the two events; ids and status only
        "rules/gates.py",  # the name of the operation
    }
    assert "reveal" not in sources["ai/text_keys.py"] and "shown(" not in sources["ai/text_keys.py"]
    user = re.compile(r"(?:from \.|from platform_core\.ai|import)[^\n]*\bproposals\b")
    assert {k for k, v in sources.items() if k.startswith(("ai/", "api/")) and user.search(v)} == {
        "api/phase11/ai_views.py"
    }
    for name in ("OutboundMessage(", ".complete(message"):
        hits = {k for k, v in sources.items() if name in v.replace("class OutboundMessage", "")}
        assert hits == {"ai/runner.py"}, name
    assert [f.name for f in fields(OutboundMessage)] == [  # a new part must be looked at here first
        "instructions",
        "question",
        "tools",
        "exchanges",
        "max_output_tokens",
    ]
    made = re.search(r"OutboundMessage\((.*?)\n    \)", sources["ai/runner.py"], re.DOTALL)
    assert made and " ".join(made.group(1).split()) == (
        "INSTRUCTIONS, run.question, offers, tuple(run.exchanges), LIMITS.max_output_tokens"
    )


def test_rev1287_a_note_written_months_later_has_the_key_of_its_question(
    aw: AiWorld, asked: AiRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import timedelta

    from platform_core.engine.context import db_now

    later = db_now() + timedelta(days=70)
    monkeypatch.setattr(text_keys, "db_now", lambda *a, **k: later)
    assert text_keys.ref_of(later) != asked.key_ref
    note = proposals.create(aw.seer.caller, asked.pk, text="پیگیری")
    assert note.key_ref == asked.key_ref
    assert proposals.view(aw.seer.caller, note)["text"] == "پیگیری"


@pytest.mark.parametrize(
    ("fault", "status"),
    [("destroyed", 409), ("declared lost", 409), ("absent", 503), ("damaged", 503), ("unusable", 503)],
)
def test_rev1292_a_note_on_a_question_whose_key_does_not_open(
    aw: AiWorld, asked: AiRequest, settings: Any, caplog: pytest.LogCaptureFixture, fault: str, status: int
) -> None:
    """409 when the key is gone for good, 503 when it can come back. Nothing is stored and no key is made."""
    root, c = Path(settings.ALEEKHAN_AI_KEY_DIR), session_client(aw.seer.user)
    file = root / f"{asked.key_ref}.key"
    whole = file.read_bytes()
    if fault == "destroyed":
        key_store.destroy(asked.key_ref)
    elif fault == "unusable":
        root.chmod(0o755)
    elif fault == "damaged":
        file.write_bytes(whole[:5])
    else:
        file.unlink()
        if fault == "declared lost":
            user = person(username=f"it_{uuid.uuid4().hex[:8]}")
            give_role(user, "it_ops")
            retention.declare_lost(asked.key_ref, username=user.username, reason="synthetic")
    path, key = f"/ai/requests/{asked.pk}/action-proposals", idem()
    r = post(c, path, {"text": TEXT}, **key)
    assert r.status_code == status, r.content
    assert not AiActionProposal.objects.exists() and TEXT not in caplog.text
    if status == 409:
        refused(r, MAKE, "post", 409, "STATE_TRANSITION_NOT_ALLOWED")
        assert json.loads(r.content)["errors"][0]["code"] == "STATE_NOT_ALLOWED" and not file.exists()
        return
    assert json.loads(r.content)["code"] == "DEPENDENCY_UNAVAILABLE"
    root.chmod(0o700)
    file.write_bytes(whole)
    file.chmod(0o600)
    ok(post(c, path, {"text": TEXT}, **key), MAKE, status=201)  # the same key works later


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
