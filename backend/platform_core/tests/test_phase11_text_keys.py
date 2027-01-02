"""PHASE_11 / 11.7: a key per month for the texts of the assistant, destroyed after its last text (DEC-137,
employer 2026-12-24). Synthetic data and keys of temporary directories only."""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from django.core.management import CommandError, call_command
from django.db import DatabaseError, connection, transaction

from platform_core.ai import conversations, gateway, proposals, retention, runner, text_keys, texts
from platform_core.ai.models import AiActionProposal, AiConversation, AiGateway, AiRequest, AiUsage
from platform_core.devtools import phase11_factories as f
from platform_core.devtools.engine_fixtures import give_role, person
from platform_core.engine.context import db_now
from platform_core.engine.errors import AleekhanError, DependencyUnavailable, EngineContractError
from platform_core.identity import crypto, key_store
from platform_core.identity.key_store import KeyMissing, KeyStoreUnusable
from platform_core.identity.models import User
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.ops import health
from platform_core.ops.assistant_health import assistant_health, assistant_verdict

from . import phase11_ai_world as a
from .phase11_ai_world import AiWorld, answered, ask, running, say, talk, use
from .test_phase05_db_races import _second_session_waits_for_first
from .test_phase11_step7_privacy import key_forms
from .threads import run_concurrently

QUESTION = "کدام تعهدها دیر است؟"
MONTH = "ai-2026-12"
BACKEND = Path(__file__).resolve().parents[2]


@pytest.fixture
def aw(db: None, monkeypatch: pytest.MonkeyPatch) -> AiWorld:
    return a.world(monkeypatch)


@pytest.fixture
def aw_real(transactional_db: None, audit_cleanup: None, monkeypatch: pytest.MonkeyPatch) -> AiWorld:
    return a.world(monkeypatch)


def root(settings: Any) -> Path:
    return Path(settings.ALEEKHAN_AI_KEY_DIR)


def clock(monkeypatch: pytest.MonkeyPatch, module: Any, at: datetime) -> None:
    monkeypatch.setattr(module, "db_now", lambda using="default": at)


def this_month() -> str:
    return text_keys.ref_of(db_now())


def due(ref: str) -> datetime:
    return text_keys.month_end(ref) + timedelta(days=90)


def records(ref: str) -> list[dict[str, Any]]:
    rows = AuditEvent.objects.filter(action="platform.ai_retention.destroy_key", resource_id=ref)
    sent = OutboxEvent.objects.filter(event_type="platform.ai_retention.key_destroyed", aggregate_id=ref)
    found = [e.payload for e in sent.order_by("aggregate_version")]
    assert [r.after for r in rows.order_by("resource_version")] == found
    return found


def code_of(call: Callable[[], Any]) -> str:
    with pytest.raises(AleekhanError) as exc:
        call()
    return str(exc.value.code)


# ------------------------------------------------------------------------------------------ the files
def test_a_key_is_a_private_file_and_is_never_replaced(settings: Any) -> None:
    key = key_store.create(MONTH)
    file = root(settings) / f"{MONTH}.key"
    assert len(key) == 32 and file.read_bytes() == key and stat.S_IMODE(file.stat().st_mode) == 0o600
    assert key_store.create(MONTH) == key == key_store.read(MONTH)
    assert [p.name for p in root(settings).iterdir()] == [file.name]  # nothing half made is left
    assert key_store.create("ai-2027-01") != key


def test_many_creators_and_readers_get_one_whole_key(settings: Any) -> None:
    """Threads that create and read at the same moment, and other processes."""
    stop, seen = threading.Event(), set()

    def read() -> None:
        while not stop.is_set():
            try:
                seen.add(key_store.read(MONTH))
            except KeyMissing:
                pass
            except KeyStoreUnusable:
                seen.add(b"half a key")

    readers = [threading.Thread(target=read) for _ in range(3)]
    for t in readers:
        t.start()
    try:
        made = run_concurrently(lambda _i: key_store.create(MONTH), 12)
    finally:
        stop.set()
        for t in readers:
            t.join()
    assert len(set(made)) == 1 and len(made[0]) == 32 and seen <= set(made)
    code = (
        "import django; django.setup(); import hashlib; from platform_core.identity import key_store as k; "
        "print(hashlib.sha256(k.create('ai-2027-02')).hexdigest())"
    )
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "aleekhan.settings_test"}
    procs = [
        subprocess.Popen([sys.executable, "-c", code], cwd=BACKEND, env=env, stdout=subprocess.PIPE)
        for _ in range(4)
    ]
    prints = {p.communicate(timeout=60)[0] for p in procs}
    assert len(prints) == 1 and all(p.returncode == 0 for p in procs)


def test_nobody_sees_a_key_before_it_is_complete(settings: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Between the first byte and the name a reader finds nothing, not a part."""
    link, linked = os.link, []

    def slow(src: Any, dst: Any) -> None:
        assert Path(src).stat().st_size == 32
        with pytest.raises(KeyMissing):
            key_store.read(MONTH)
        link(src, dst)
        linked.append(dst)

    monkeypatch.setattr(os, "link", slow)
    assert len(key_store.create(MONTH)) == 32 and len(linked) == 1


def test_a_destroyed_name_never_comes_back(settings: Any) -> None:
    key = key_store.create(MONTH)
    file = root(settings) / f"{MONTH}.key"
    left = root(settings) / f".{MONTH}.{'0' * 16}.tmp"
    os.link(file, left)  # a crash of the creator between the name and the cleaning: the same key again
    assert key_store.destroy(MONTH) is True and key_store.destroy(MONTH) is False
    [marker] = root(settings).iterdir()
    assert marker.name == f"{MONTH}.destroyed" and marker.read_bytes() == b""
    for call in (key_store.read, key_store.create):
        with pytest.raises(KeyMissing):
            call(MONTH)
    assert [p.name for p in root(settings).iterdir()] == [marker.name]  # the attempt made no file either
    file.write_bytes(key)  # an old copy of the directory
    file.chmod(0o600)
    with pytest.raises(KeyMissing):
        key_store.read(MONTH)
    assert key_store.holds(MONTH) and key_store.destroy(MONTH) is True and not file.exists()


def _break(name: str, path: Path, settings: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    if name == "not configured":
        settings.ALEEKHAN_AI_KEY_DIR = ""
    elif name == "missing":
        settings.ALEEKHAN_AI_KEY_DIR = str(path / "nothing")
    elif name == "a file":
        (path / "file").write_text("")
        settings.ALEEKHAN_AI_KEY_DIR = str(path / "file")
    elif name == "a link":
        (path / "real").mkdir(mode=0o700)
        (path / "link").symlink_to(path / "real")
        settings.ALEEKHAN_AI_KEY_DIR = str(path / "link")
    elif name in ("open to others", "read only"):
        path.chmod(0o750 if name == "open to others" else 0o500)
    elif name == "another owner":
        monkeypatch.setattr(os, "geteuid", lambda: 4242)
    elif name == "volume read only":
        monkeypatch.setattr(os, "access", lambda _p, mode: not mode & os.W_OK)
    elif name == "disk full":

        def full(_fd: int) -> None:
            raise OSError(28, "No space left on device", str(path))

        monkeypatch.setattr(os, "fsync", full)
    elif name == "inside the stored files":
        settings.ALEEKHAN_DOCUMENT_STORAGE_ROOT = str(path.parent)
    else:
        file = path / f"{BROKEN}.key"
        file.write_bytes(b"\x01" * (31 if name == "short key" else 32))
        file.chmod(0o644 if name == "readable key" else 0o600)
        if name == "linked key":
            file.rename(path / "elsewhere")
            file.symlink_to(path / "elsewhere")


BROKEN = "ai-2031-05"
FAULTS = ("none", "not configured", "missing", "a file", "a link", "open to others", "read only",
          "another owner",
          "volume read only", "disk full", "inside the stored files", "short key", "readable key",
          "linked key")  # fmt: skip


@pytest.mark.parametrize("fault", FAULTS)
def test_without_a_safe_directory_nothing_is_stored_and_nothing_is_turned_on(
    aw: AiWorld, settings: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fault: str
) -> None:
    path = tmp_path / "keys"
    path.mkdir(mode=0o700)
    settings.ALEEKHAN_AI_KEY_DIR = str(path)
    with running(aw, say("x")):
        gateway.disable(aw.owner.caller, reason="synthetic stop")
        clock(monkeypatch, text_keys, datetime(2031, 5, 1, tzinfo=UTC))  # a month nobody has a key for
        before = (AiConversation.objects.count(), AiRequest.objects.count(), AuditEvent.objects.count())
        if fault != "none":
            _break(fault, path, settings, monkeypatch)
            for call in (lambda: talk(aw.seer), lambda: a.enable(aw.owner)):
                with pytest.raises(KeyStoreUnusable) as exc:
                    call()
                problem = json.dumps(exc.value.to_problem(aw.seer.pk))
                assert exc.value.http_status == 503 and str(exc.value.code) == "DEPENDENCY_UNAVAILABLE"
                assert str(tmp_path) not in problem and "/keys" not in problem
        after = (AiConversation.objects.count(), AiRequest.objects.count(), AuditEvent.objects.count())
        assert before == after and AiGateway.objects.get().state == "SUSPENDED"
        if fault == "none":  # the control: without a fault both work
            assert talk(aw.seer).key_ref == BROKEN and a.enable(aw.owner)["state"] == "ON"
    path.chmod(0o700)


def test_the_directory_must_be_named_in_full() -> None:
    env = {**os.environ, "ALEEKHAN_AI_KEY_DIR": "keys", "DJANGO_SETTINGS_MODULE": "aleekhan.settings"}
    done = subprocess.run(
        [sys.executable, "-c", "import aleekhan.settings"],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
    )
    assert done.returncode != 0 and "ALEEKHAN_AI_KEY_DIR must be an absolute path" in done.stderr


# ------------------------------------------------------------------------------------- which key, and when
def test_the_texts_and_the_secrets_of_the_server_have_different_keys(aw: AiWorld, settings: Any) -> None:
    ref, sealed = crypto.encrypt(b"seed", aad=b"mfa:x")
    settings.ALEEKHAN_AI_KEY_DIR, keep = "", settings.ALEEKHAN_AI_KEY_DIR
    assert crypto.decrypt(sealed, key_ref=ref, aad=b"mfa:x") == b"seed"
    settings.ALEEKHAN_AI_KEY_DIR = keep
    settings.ALEEKHAN_DATA_KEYS, settings.ALEEKHAN_DATA_KEY_CURRENT = {}, ""
    no = aw.order.order_no
    with running(aw, use("order_lookup", order=no), say("آماده [1]")):
        r = answered(aw.seer, f"وضعیت سفارش {no}")
        note = proposals.create(aw.seer.caller, r.pk, text="پیگیری")
    c = r.conversation
    assert r.state == "ANSWERED" and {c.key_ref, r.key_ref, note.key_ref} == {this_month()}
    assert conversations.request(aw.seer.caller, r.pk)["answer_text"] == "آماده [1]"
    assert [x["text"] for x in proposals.list_mine(aw.seer.caller)] == ["پیگیری"]
    (root(settings) / f"{note.key_ref}.key").write_bytes(b"\x01")  # REV-1245
    assert [x["text"] for x in proposals.list_mine(aw.seer.caller)] == [texts.CLOSED_FOR_NOW]


def test_the_month_changes_at_midnight_utc(aw: AiWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    last = datetime(2026, 12, 31, 23, 59, 59, 999999, tzinfo=UTC)
    assert text_keys.month_end("ai-2026-12") == datetime(2027, 1, 1, tzinfo=UTC)
    assert text_keys.month_end("ai-2027-01") == datetime(2027, 2, 1, tzinfo=UTC)
    refs = []
    for at in (last, last + timedelta(microseconds=1)):
        clock(monkeypatch, text_keys, at)
        refs.append(talk(aw.seer).key_ref)
    assert refs == ["ai-2026-12", "ai-2027-01"]
    assert len({key_store.read(ref) for ref in refs}) == 2


def test_an_answer_of_the_next_month_stays_under_the_key_of_its_row(
    aw: AiWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    no, ref = aw.order.order_no, this_month()
    with running(aw, use("order_lookup", order=no), say("آماده [1]")):
        r = ask(aw.seer, f"وضعیت سفارش {no}")
        clock(monkeypatch, text_keys, text_keys.month_end(ref) + timedelta(hours=1))
        runner.run_question(r.pk)
        note = proposals.create(aw.seer.caller, r.pk, text="پیگیری")
    r.refresh_from_db()
    assert (r.state, r.key_ref) == ("ANSWERED", ref) and note.key_ref == ref  # REV-1287
    assert conversations.request(aw.seer.caller, r.pk)["answer_text"] == "آماده [1]"


@pytest.mark.parametrize("name", ["test-key-1", "syn-key", "ai-2026-13", "ai-2026-12/../x", "../ai-2026-12"])
def test_only_a_key_of_a_month_is_a_key_of_a_text(name: str) -> None:
    """A row from before this change names a data key of the server: it never opens."""
    for call in (lambda: texts.seal("x", uuid.uuid4(), "title", name), lambda: text_keys.read(name)):
        with pytest.raises(KeyMissing):
            call()


# -------------------------------------------------------------------------------------------- destruction
def _old_question(aw: AiWorld) -> tuple[AiRequest, str]:
    with running(aw, say("x")):
        r = ask(aw.seer, QUESTION, confirm=False)
    return r, r.key_ref


def test_a_key_is_destroyed_when_the_last_text_of_its_month_can_be_gone(
    aw: AiWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    r, ref = _old_question(aw)
    sealed = bytes(AiRequest.objects.get(pk=r.pk).question_ciphertext or b"")
    clock(monkeypatch, retention, due(ref))
    stats = retention.purge_all()
    assert (stats["questions"], stats["keys_destroyed"]) == (1, 0) and key_store.holds(ref)
    clock(monkeypatch, retention, due(ref) + timedelta(microseconds=1))
    assert retention.purge_all()["keys_destroyed"] == 1
    assert not key_store.holds(ref) and records(ref) == [{"key_ref": ref, "late": False}]
    with pytest.raises(KeyMissing):  # what a backup still holds
        texts.reveal(sealed, r.pk, "question", ref)
    assert retention.purge_all()["keys_destroyed"] == 0 and len(records(ref)) == 1


def test_a_month_without_rows_waits_for_the_same_day(aw: AiWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    """A restored database that lacks the newest rows says «no text needs it»; the time says no."""
    with running(aw, say("x")):
        pass
    for ref in ("ai-2030-01", "ai-2030-02"):
        key_store.create(ref)
    clock(monkeypatch, retention, due("ai-2030-01") - timedelta(minutes=1))
    retention.purge_all()
    assert key_store.holds("ai-2030-01")
    clock(monkeypatch, retention, due("ai-2030-01") + timedelta(minutes=1))
    retention.purge_all()
    assert not key_store.holds("ai-2030-01") and key_store.holds("ai-2030-02")


def test_the_key_of_the_running_month_is_never_destroyed(aw: AiWorld) -> None:
    with running(aw, say("x")):
        assert retention.purge_all()["keys_destroyed"] == 0
    gateway.disable(aw.owner.caller, reason="synthetic stop")
    AiGateway.objects.filter(pk=1).update(text_retention_days=1)  # an entry that is not the approved one
    assert retention.purge_all()["keys_destroyed"] == 0 and key_store.holds(this_month())
    assert retention._key_due(MONTH) == due(MONTH)  # never earlier than the approved period


def test_a_database_from_before_the_first_use_still_destroys_the_keys_when_due(
    aw: AiWorld, settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REV-1225: a restored dump without a period, beside keys that newer dumps need. The approved 90 days
    count, not «at once» and not «never»; the monitoring sees the keys."""
    assert retention.entered_days() is None
    key_store.create(MONTH)
    for at_, left in ((due(MONTH), True), (due(MONTH) + timedelta(seconds=1), False)):
        clock(monkeypatch, retention, at_)
        assert retention.purge_all()["keys_destroyed"] == (not left) and key_store.holds(MONTH) is left
    assert records(MONTH) == [{"key_ref": MONTH, "late": False}]
    key_store.create("ai-2020-01")
    seen = assistant_health()
    assert (seen.key_store, assistant_verdict(seen)) == ("OK", ["AI_KEYS_OVERDUE"])
    settings.ALEEKHAN_AI_KEY_DIR = ""  # a server that never had the assistant: no fault, exit code 0
    call_command("run_ai_retention")


def test_no_key_is_destroyed_when_a_text_could_not_be_deleted(
    aw: AiWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    ref = "ai-2020-01"
    key_store.create(ref)  # due since years, no row
    with running(aw, say("x")):
        pass
    monkeypatch.setattr(retention, "sweep_rows", lambda: (0, 1))
    with pytest.raises(CommandError):
        call_command("run_ai_retention")
    assert key_store.holds(ref)
    monkeypatch.undo()
    call_command("run_ai_retention")
    assert not key_store.holds(ref)


@pytest.mark.parametrize("kind", ["title", "question", "outbound_question", "references", "note"])
def test_one_text_left_keeps_the_key(aw: AiWorld, monkeypatch: pytest.MonkeyPatch, kind: str) -> None:
    ref = "ai-2020-01"
    key_store.create(ref)
    with running(aw, say("x")):
        pass
    if kind == "title":
        row: Any = f.conversation()
    elif kind == "note":
        row = f.proposal(f.answered_request())
    else:
        row = f.ai_request(state="REFUSED", refusal_reason="NO_SOURCE", finished_at=db_now())
    table = row._meta.db_table
    columns = {"title": ["title"], "note": ["text"]}.get(
        kind, ["question", "outbound_question", "references"]
    )
    with connection.cursor() as cur:  # one column only, whatever the guards of the table say
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute("SET LOCAL session_replication_role = replica")
        kept = {"title": "title", "note": "text"}.get(kind, kind)
        values = ", ".join(f"{c}_ciphertext = {'%s' if c == kept else 'NULL'}" for c in columns)
        sql = f"UPDATE {table} SET key_ref = %s, {values} WHERE id = %s"  # noqa: S608 - names of this test
        cur.execute(sql, [ref, b"AKE1x", row.pk])
        cur.execute("SET LOCAL session_replication_role = origin")
    assert text_keys.used(ref)
    stats = retention.destroy_keys()
    assert (stats["keys_in_use"], stats["keys_destroyed"]) == (1, 0)
    assert stats["titles_closed"] == (kind == "title")  # this one does not open, or it would be sealed again
    assert key_store.holds(ref) and records(ref) == []


# ------------------------------------------------------------------------------------- titles that live on
def _long_talk(
    aw: AiWorld, monkeypatch: pytest.MonkeyPatch, who: Any = None
) -> tuple[AiConversation, datetime]:
    """A conversation of this month that is still in use when the key of this month is due."""
    who = who or aw.seer
    t = talk(who)
    later = due(t.key_ref) + timedelta(days=1)
    with monkeypatch.context() as m:
        clock(m, text_keys, later)
        young = ask(who, QUESTION, confirm=False, talk_id=t.pk)
    without_guards("UPDATE platform_ai_request SET created_at = %s WHERE id = %s", [later, young.pk])
    return t, later


def without_guards(sql: str, values: list[Any]) -> None:
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute("SET LOCAL session_replication_role = replica")
        cur.execute(sql, values)
        cur.execute("SET LOCAL session_replication_role = origin")


def at(monkeypatch: pytest.MonkeyPatch, moment: datetime) -> None:
    for module in (retention, text_keys):
        clock(monkeypatch, module, moment)


def resealed(ref: str) -> list[Any]:
    rows = AuditEvent.objects.filter(action="platform.ai_retention.reseal_titles", resource_id=ref)
    return [r.after for r in rows.order_by("id")]


def test_a_living_title_gets_the_new_key_and_the_old_copy_stays_closed(
    aw: AiWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    with running(aw, say("x")):
        t, later = _long_talk(aw, monkeypatch)
        old, backup = t.key_ref, bytes(t.title_ciphertext or b"")
        assert texts.reveal(backup, t.pk, "title", old) == "گزارش هفته"
        at(monkeypatch, later)
        events = OutboxEvent.objects.count()
        stats = retention.purge_all()
    new = text_keys.ref_of(later)
    assert {k: stats[k] for k in retention.KEY_STATS} == {
        "titles_resealed": 1, "titles_closed": 0, "keys_destroyed": 1, "keys_in_use": 0, "key_store_failed": 0
    }  # fmt: skip
    t.refresh_from_db()
    assert t.key_ref == new > old and t.status == "ACTIVE" and t.text_deleted_at is None
    assert conversations.conversation(aw.seer.caller, t.pk)["title"] == "گزارش هفته"
    with pytest.raises(KeyMissing):  # the row as an older backup holds it
        texts.reveal(backup, t.pk, "title", old)
    assert resealed(old) == [{"key_ref": old, "new_key_ref": new, "title_count": 1}]
    assert len(records(old)) == 1 and OutboxEvent.objects.count() == events + 1  # the destruction only
    assert assistant_verdict(assistant_health(now=later)) == []
    # and the whole row restored from that backup: named as closed, no other title stops, no new key
    sql = "UPDATE platform_ai_conversation SET title_ciphertext = %s, key_ref = %s WHERE id = %s"
    without_guards(sql, [backup, old, t.pk])
    fresh = talk(aw.seer, "گفتگوی تازه")
    shown = {c["conversation_id"]: c["title"] for c in conversations.conversations(aw.seer.caller)}
    assert shown == {str(t.pk): texts.CLOSED, str(fresh.pk): "گفتگوی تازه"}
    assert not key_store.holds(old)


@pytest.mark.parametrize("why", ["tampered", "key gone"])
def test_a_title_that_does_not_open_stops_no_other_title(
    aw: AiWorld, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, why: str
) -> None:
    monkeypatch.setattr(retention, "BATCH", 1)
    with running(aw, say("x")):
        talks = [_long_talk(aw, monkeypatch, who) for who in (aw.seer, aw.blind, aw.plain)]
        later, old = talks[0][1], talks[0][0].key_ref
        bad = min((t for t, _ in talks), key=lambda t: t.pk)  # the first one of the pass
        if why == "tampered":
            sql = "UPDATE platform_ai_conversation SET title_ciphertext = %s WHERE id = %s"
            without_guards(sql, [b"AKE1" + b"\x00" * 40, bad.pk])
        else:
            key_store.destroy(old)
        at(monkeypatch, later)
        stats = retention.purge_all()
        again = retention.purge_all()
    closed = 1 if why == "tampered" else 3
    assert (stats["titles_resealed"], stats["titles_closed"]) == (3 - closed, closed)
    assert (again["titles_resealed"], again["titles_closed"]) == (0, closed)
    assert (stats["keys_in_use"], stats["keys_destroyed"]) == (1, 0) and records(old) == []
    for t, _ in talks:
        t.refresh_from_db()
        assert (t.key_ref == old) is (why == "key gone" or t.pk == bad.pk)
    assert key_store.holds(old) is (why == "tampered")
    verdict = assistant_verdict(assistant_health(now=later))
    assert ("AI_KEYS_OVERDUE" in verdict) is (why == "tampered")
    assert "گزارش" not in caplog.text


def test_a_title_whose_conversation_has_ended_is_deleted_not_sealed_again(
    aw: AiWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    with running(aw, say("x")):
        t = talk(aw.seer)
        at(monkeypatch, due(t.key_ref) + timedelta(days=1))
        stats = retention.purge_all()
    t.refresh_from_db()
    assert (stats["titles_resealed"], stats["keys_destroyed"]) == (0, 1) and t.title_ciphertext is None


@pytest.mark.parametrize("where", ["in the second batch", "after the titles", "after the file"])
def test_a_crash_between_the_titles_and_the_key_loses_no_title(
    aw: AiWorld, monkeypatch: pytest.MonkeyPatch, where: str
) -> None:
    monkeypatch.setattr(retention, "BATCH", 1)
    with running(aw, say("x")):
        talks = [_long_talk(aw, monkeypatch, who) for who in (aw.seer, aw.blind)]
        old = talks[0][0].key_ref
        at(monkeypatch, talks[0][1])
        with monkeypatch.context() as m:
            if where != "in the second batch":
                remove = key_store.destroy if where == "after the file" else bool
                m.setattr(key_store, "destroy", lambda n: remove(n) and 1 / 0)
            else:
                real, calls = retention._reseal, []

                def second(c: AiConversation, new: str) -> bool:
                    calls.append(c)
                    return real(c, new) if len(calls) == 1 else bool(1 / 0)

                m.setattr(retention, "_reseal", second)
            with pytest.raises(ZeroDivisionError):
                retention.purge_all()
        assert key_store.holds(old) is (where != "after the file") and records(old) == []
        done = 1 if where == "in the second batch" else 2
        assert len(resealed(old)) == done
        assert AiConversation.objects.filter(key_ref=old).count() == 2 - done
        for t, _ in talks:
            t.refresh_from_db()
            assert texts.reveal(t.title_ciphertext, t.pk, "title", t.key_ref) == "گزارش هفته"
        stats = retention.purge_all()
    assert (stats["titles_resealed"], stats["keys_destroyed"]) == (2 - done, 1)
    assert sum(x["title_count"] for x in resealed(old)) == 2
    assert records(old) == [{"key_ref": old, "late": where == "after the file"}]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("first", ["archive", "delete"])
def test_a_change_of_the_same_row_at_the_same_moment(
    aw_real: AiWorld, monkeypatch: pytest.MonkeyPatch, first: str
) -> None:
    """The other change is not committed yet: the pass waits for it and works on what it left."""
    aw = aw_real
    with running(aw, say("x")):
        t, later = _long_talk(aw, monkeypatch)
        old = t.key_ref
        at(monkeypatch, later)

        def change() -> None:
            if first == "archive":
                version = AiConversation.objects.get(pk=t.pk).row_version
                conversations.archive(aw.seer.caller, t.pk, expected_version=version)
            else:  # a row lock alone, without the lock of a unit of work
                AiConversation.objects.filter(pk=t.pk).update(title_ciphertext=None, text_deleted_at=db_now())

        stats = _second_session_waits_for_first(retention.destroy_keys, change)
    t.refresh_from_db()
    assert stats["keys_destroyed"] == 1 and not key_store.holds(old)
    if first == "archive":
        assert (t.status, stats["titles_resealed"], t.key_ref > old) == ("ARCHIVED", 1, True)
        assert texts.reveal(t.title_ciphertext, t.pk, "title", t.key_ref) == "گزارش هفته"
    else:
        assert (t.title_ciphertext, stats["titles_resealed"], stats["titles_closed"]) == (None, 0, 0)


@pytest.mark.django_db(transaction=True)
def test_many_passes_seal_a_title_once(aw_real: AiWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    with running(aw_real, say("x")):
        t, later = _long_talk(aw_real, monkeypatch)
        at(monkeypatch, later)
        stats = run_concurrently(lambda _i: retention.destroy_keys(), 4)
    assert sum(s["titles_resealed"] for s in stats) == 1 == sum(s["keys_destroyed"] for s in stats)
    assert len(resealed(t.key_ref)) == 1 == len(records(t.key_ref))
    t.refresh_from_db()
    assert texts.reveal(t.title_ciphertext, t.pk, "title", t.key_ref) == "گزارش هفته"


# --------------------------------------------------------------------- the guard of the database (1102)
SEALED, OTHER = b"AKE1" + b"a" * 40, b"AKE1" + b"b" * 40
OLD, LATER = "ai-2026-11", "ai-2026-12"
_NOW = object()
REFUSED: dict[str, tuple[str, dict[str, Any]]] = {
    "the title alone": (OLD, {"title_ciphertext": OTHER}),
    "the key alone": (OLD, {"key_ref": LATER}),
    "the key and the same title": (OLD, {"title_ciphertext": SEALED, "key_ref": LATER}),
    "the same month": (OLD, {"title_ciphertext": OTHER, "key_ref": OLD}),
    "an earlier month": (LATER, {"title_ciphertext": OTHER, "key_ref": OLD}),
    "an earlier year": (OLD, {"title_ciphertext": OTHER, "key_ref": "ai-2025-12"}),
    "to a key of the server": (OLD, {"title_ciphertext": OTHER, "key_ref": "zz-key-1"}),
    "to a month 13": (OLD, {"title_ciphertext": OTHER, "key_ref": "ai-2026-13"}),
    "to a month with more behind it": (OLD, {"title_ciphertext": OTHER, "key_ref": "ai-2026-12-x"}),
    "to a month and a line break": (OLD, {"title_ciphertext": OTHER, "key_ref": "ai-2026-12\n"}),
    "from a key of the server": ("aa-key-1", {"title_ciphertext": OTHER, "key_ref": LATER}),
    "together with the status": (OLD, {"title_ciphertext": OTHER, "key_ref": LATER, "status": "ARCHIVED"}),
    "together with a deletion": (OLD, {"title_ciphertext": OTHER, "key_ref": LATER, "text_deleted_at": _NOW}),
}


def _row(ref: str) -> AiConversation:
    owner = f.conversation().owner
    return AiConversation.objects.create(owner=owner, title_ciphertext=SEALED, key_ref=ref)


@pytest.mark.django_db
def test_the_database_lets_a_living_title_move_to_a_later_month() -> None:
    for old, new in ((OLD, LATER), (LATER, "ai-2027-01")):
        c = _row(old)
        c.refresh_from_db()
        AiConversation.objects.filter(pk=c.pk).update(title_ciphertext=OTHER, key_ref=new)
        version = c.row_version
        c.refresh_from_db()
        assert (bytes(c.title_ciphertext or b""), c.key_ref, c.row_version) == (OTHER, new, version + 1)


@pytest.mark.django_db
@pytest.mark.parametrize("what", REFUSED)
def test_the_database_refuses_every_other_change_of_a_title(what: str) -> None:
    ref, change = REFUSED[what]
    c = _row(ref)
    values = {k: db_now() if v is _NOW else v for k, v in change.items()}
    with pytest.raises(DatabaseError, match="ck_ai_text_write_once"), transaction.atomic():
        AiConversation.objects.filter(pk=c.pk).update(**values)


@pytest.mark.django_db
def test_the_database_brings_no_deleted_title_back_and_moves_no_note() -> None:
    c = _row(OLD)
    AiConversation.objects.filter(pk=c.pk).update(title_ciphertext=None, text_deleted_at=db_now())
    for change in ({"text_deleted_at": None}, {}):
        with pytest.raises(DatabaseError), transaction.atomic():
            AiConversation.objects.filter(pk=c.pk).update(title_ciphertext=OTHER, key_ref=LATER, **change)
    d = _row(OLD)  # another person or another time would be another conversation
    for column, value in (("owner_id", _row(OLD).owner_id), ("created_at", db_now())):
        with pytest.raises(DatabaseError), transaction.atomic():
            moved: Any = {"title_ciphertext": OTHER, "key_ref": LATER, column: value}
            AiConversation.objects.filter(pk=d.pk).update(**moved)
    note = AiActionProposal.objects.create(
        request=f.answered_request(), text_ciphertext=SEALED, key_ref=OLD, target_page=12
    )
    with pytest.raises(DatabaseError, match="ck_ai_text_write_once"), transaction.atomic():
        AiActionProposal.objects.filter(pk=note.pk).update(text_ciphertext=OTHER, key_ref=LATER)


# ------------------------------------------------------------------------------------------- crash points
def _due_key(aw: AiWorld) -> str:
    with running(aw, say("x")):
        pass
    key_store.create("ai-2020-01")
    return "ai-2020-01"


def test_a_crash_before_the_file_is_gone_is_finished_by_the_next_pass(
    aw: AiWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    ref = _due_key(aw)
    unlink = Path.unlink

    def broken(self: Path, missing_ok: bool = False) -> None:
        raise OSError(5, "Input/output error", str(self))

    monkeypatch.setattr(Path, "unlink", broken)
    with pytest.raises(CommandError, match="key directory"):
        call_command("run_ai_retention")
    assert key_store.holds(ref) and records(ref) == []  # not gone, so not claimed
    with pytest.raises(KeyMissing):  # and used by nobody any more
        key_store.read(ref)
    monkeypatch.setattr(Path, "unlink", unlink)
    assert retention.purge_all()["keys_destroyed"] == 1
    assert not key_store.holds(ref) and records(ref) == [{"key_ref": ref, "late": False}]


def test_a_crash_after_the_file_is_gone_leaves_no_false_record_and_the_next_pass_writes_it(
    aw: AiWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    ref = _due_key(aw)
    with monkeypatch.context() as m:
        m.setattr("platform_core.engine.uow.UnitOfWork.emit", lambda *_a, **_k: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            retention.destroy_keys()
    assert not key_store.holds(ref) and records(ref) == []
    assert retention.destroy_keys()["keys_destroyed"] == 1
    assert records(ref) == [{"key_ref": ref, "late": True}]
    assert retention.destroy_keys()["keys_destroyed"] == 0 and len(records(ref)) == 1


@pytest.mark.django_db(transaction=True)
def test_many_passes_at_once_write_one_record(aw_real: AiWorld) -> None:
    ref = _due_key(aw_real)
    stats = run_concurrently(lambda _i: retention.destroy_keys(), 4)
    assert sum(s["keys_destroyed"] for s in stats) == 1 and not key_store.holds(ref)
    assert records(ref) == [{"key_ref": ref, "late": False}]


@pytest.mark.django_db(transaction=True)
def test_a_writer_that_was_first_keeps_the_key(aw_real: AiWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    """The title is stored but not committed yet when the destruction starts: it waits and sees the row."""
    ref = _due_key(aw_real)
    clock(monkeypatch, text_keys, text_keys.month_end(ref) - timedelta(seconds=1))
    stats = _second_session_waits_for_first(lambda: retention._destroy_key(ref), lambda: talk(aw_real.seer))
    assert stats is False and key_store.holds(ref) and text_keys.used(ref)


def test_a_writer_that_was_late_stores_nothing(aw: AiWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    """Sealed before the destruction, stored after it: every way a new text is stored looks again."""
    no, real = aw.order.order_no, texts.seal
    with running(aw, use("order_lookup", order=no), say("آماده [1]")):
        done = answered(aw.seer, f"وضعیت سفارش {no}")
        t = talk(aw.seer)

        def late(*args: Any) -> Any:
            out = real(*args)
            key_store.destroy(out[0])
            return out

        for i, call in enumerate(
            (
                lambda: talk(aw.seer),
                lambda: conversations.ask(aw.seer.caller, t.pk, question=QUESTION),
                lambda: proposals.create(aw.seer.caller, done.pk, text="پیگیری"),
            )
        ):
            clock(monkeypatch, text_keys, datetime(2031, 1 + i, 1, tzinfo=UTC))
            n = [m.objects.count() for m in (AiConversation, AiRequest, AiActionProposal)]
            monkeypatch.setattr(texts, "seal", late)
            if i == 1:  # the second text of the same row finds the key gone already while it is sealed
                key_store.create("ai-2031-02")
            # a note hangs on the key of its question: gone for good, so a later attempt is no use (REV-1292)
            assert code_of(call) == ("STATE_TRANSITION_NOT_ALLOWED" if i == 2 else "DEPENDENCY_UNAVAILABLE")
            assert n == [m.objects.count() for m in (AiConversation, AiRequest, AiActionProposal)]


# ------------------------------------------------------------------------------- restored or lost directory
def test_texts_whose_key_is_gone_are_named_and_deleted_and_stop_nothing(
    aw: AiWorld, settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An older backup beside the directory of today: its rows are back, their key is not."""
    no = aw.order.order_no
    with running(aw, use("order_lookup", order=no), say("آماده [1]")) as p:
        gone = answered(aw.seer, f"وضعیت سفارش {no}")
        note = proposals.create(aw.seer.caller, gone.pk, text="پیگیری")
        waiting, open_ = ask(aw.blind, QUESTION), ask(aw.plain, QUESTION, confirm=False)
        old, sent = gone.key_ref, len(p.messages)
        key_store.destroy(old)
        clock(monkeypatch, text_keys, text_keys.month_end(old))
        new = talk(aw.seer, "گفتگوی تازه")

        shown = {c["conversation_id"]: c["title"] for c in conversations.conversations(aw.seer.caller)}
        closed = texts.CLOSED
        assert shown == {str(new.pk): "گفتگوی تازه", str(gone.conversation_id): closed}
        [view] = conversations.requests(aw.seer.caller, gone.conversation_id)
        assert view["state"] == "ANSWERED" and view["sources"] == [] and view["answer_withheld"] is False
        assert (view["question"], view["outbound_question"], view["answer_text"]) == (None, None, None)
        assert [x["text"] for x in proposals.list_mine(aw.seer.caller)] == [texts.CLOSED]
        assert conversations.trace(aw.seer.caller, gone.pk)["tool_calls"]
        # nothing unreadable is confirmed or sent, and nothing is reserved for it
        version = AiRequest.objects.get(pk=open_.pk).row_version
        confirm = lambda: conversations.confirm(aw.plain.caller, open_.pk, expected_version=version)  # noqa: E731
        assert code_of(confirm) == "DEPENDENCY_UNAVAILABLE"
        spent = AiUsage.objects.get().request_count
        assert runner.run_queued()["failed"] == 1
        waiting.refresh_from_db()
        assert (waiting.state, waiting.error_code) == ("FAILED", "AI_TEXT_KEY_MISSING")
        assert len(p.messages) == sent and AiUsage.objects.get().request_count == spent
        assert assistant_health().key_store == "OK"  # the right directory: it knows the name as destroyed

        clock(monkeypatch, retention, due(old) + timedelta(hours=1))
        stats = retention.purge_all()
    assert (stats["questions"], stats["failed"], stats["keys_destroyed"]) == (3, 0, 1)
    assert records(old) == [{"key_ref": old, "late": True}]  # the restored audit had no record of it
    for row in (gone, note, waiting, open_):
        row.refresh_from_db()
        assert row.text_deleted_at is not None
    assert not key_store.holds(old)


def test_a_key_that_is_lost_is_not_replaced(aw: AiWorld, settings: Any) -> None:
    """An empty directory was mounted: another key of the same name would be a second key for one name."""
    t = talk(aw.seer)
    file = root(settings) / f"{t.key_ref}.key"
    key = file.read_bytes()
    file.unlink()
    assert code_of(lambda: talk(aw.seer)) == "DEPENDENCY_UNAVAILABLE"
    AiConversation.objects.filter(pk=t.pk).update(title_ciphertext=None, text_deleted_at=db_now())
    assert code_of(lambda: talk(aw.seer)) == "DEPENDENCY_UNAVAILABLE" and not file.exists()
    file.write_bytes(key)  # IT brings the copy back
    file.chmod(0o600)
    assert talk(aw.seer).key_ref == t.key_ref


def test_a_creator_that_was_overtaken_uses_the_key_of_the_other(
    aw: AiWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first read finds nothing, the rows of the other process are already there: read again."""
    first, real = talk(aw.seer), key_store.read
    answers = iter([KeyMissing("synthetic")])

    def read(name: str) -> bytes:
        for problem in answers:
            raise problem
        return real(name)

    monkeypatch.setattr(key_store, "read", read)
    assert text_keys.current() == (first.key_ref, real(first.key_ref))


def test_a_key_that_an_old_copy_brings_back_is_not_used_and_goes_again(aw: AiWorld, settings: Any) -> None:
    ref = _due_key(aw)
    copy = (root(settings) / f"{ref}.key").read_bytes()
    retention.destroy_keys()
    for with_marker in (True, False):
        if not with_marker:
            (root(settings) / f"{ref}.destroyed").unlink()
        (root(settings) / f"{ref}.key").write_bytes(copy)
        (root(settings) / f"{ref}.key").chmod(0o600)
        assert retention.keys_overdue() == 1
        assert retention.destroy_keys()["keys_destroyed"] == 1 and not key_store.holds(ref)
    versions = OutboxEvent.objects.filter(aggregate_id=ref).order_by("aggregate_version")
    assert list(versions.values_list("aggregate_version", flat=True)) == [1, 2, 3]


def test_a_wrong_key_of_the_right_name_opens_nothing_and_stops_no_list(aw: AiWorld, settings: Any) -> None:
    with running(aw, say("x")):
        r = ask(aw.seer, QUESTION, confirm=False)
    file = root(settings) / f"{r.key_ref}.key"
    file.write_bytes(b"\x07" * 32)
    with pytest.raises(EngineContractError):
        texts.reveal(r.question_ciphertext, r.pk, "question", r.key_ref)
    [view] = conversations.requests(aw.seer.caller, r.conversation_id)
    assert view["question"] is None
    assert conversations.conversations(aw.seer.caller)[0]["title"] == texts.CLOSED


@pytest.mark.parametrize("lost", ["key", "directory"])
def test_an_answer_that_cannot_be_sealed_is_no_answer(aw: AiWorld, settings: Any, lost: str) -> None:
    """The key disappears while the provider works: a named failure, the cost is booked, nothing readable."""
    no = aw.order.order_no

    def vanish(_m: Any) -> Any:
        if lost == "key":
            key_store.destroy(this_month())
        else:
            settings.ALEEKHAN_AI_KEY_DIR = ""
        return say("آماده [1]")

    with running(aw, use("order_lookup", order=no), vanish):
        r = answered(aw.seer, f"وضعیت سفارش {no}")
    code = "AI_TEXT_KEY_MISSING" if lost == "key" else "AI_KEY_STORE_UNUSABLE"
    assert (r.state, r.error_code, r.answer_ciphertext) == ("FAILED", code, None)
    assert r.charged_amount and AiUsage.objects.get().reserved_amount == 0


def test_a_store_that_fails_for_a_moment_loses_no_question(aw: AiWorld, settings: Any) -> None:
    with running(aw, say("x")) as p:
        r = ask(aw.seer, QUESTION)
        settings.ALEEKHAN_AI_KEY_DIR, keep = "", settings.ALEEKHAN_AI_KEY_DIR
        assert runner.run_queued()["failed"] == 1 and not p.messages
        r.refresh_from_db()
        assert r.state == "QUEUED" and not AiUsage.objects.exists()
        with pytest.raises(KeyStoreUnusable):  # not «deleted»: every text is closed, and that is a fault
            conversations.conversations(aw.seer.caller)
        settings.ALEEKHAN_AI_KEY_DIR = keep
        runner.run_queued()
    r.refresh_from_db()
    assert r.state == "REFUSED" and p.messages  # it ran: this model names no source


# ---------------------------------------------------- one bad file, a lost key, an unmounted volume (review)
@pytest.mark.parametrize("fault", ["short", "open to others"])
def test_a_bad_file_stops_no_other_month_and_goes_when_nobody_needs_it(
    aw: AiWorld, settings: Any, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """REV-1221: the first month in order is the bad one."""
    refs = ["ai-2020-01", "ai-2020-02", "ai-2020-03"]
    with running(aw, say("x")):
        pass
    for ref in refs:
        key_store.create(ref)
    file = root(settings) / f"{refs[0]}.key"
    file.write_bytes(b"\x01" * 5) if fault == "short" else file.chmod(0o640)
    call_command("run_ai_retention")  # exit code 0
    assert not any(key_store.holds(ref) for ref in refs) and [len(records(ref)) for ref in refs] == [1, 1, 1]


@pytest.mark.parametrize("fault", ["short", "open to others"])
def test_a_bad_file_that_a_living_title_needs_stays_and_is_named(
    aw: AiWorld, settings: Any, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    with running(aw, say("x")):
        t, later = _long_talk(aw, monkeypatch)
        old, new = t.key_ref, text_keys.ref_of(later)
        after = text_keys.ref_of(text_keys.month_end(old))  # the month behind the bad one, due as well
        key_store.create(after)
        at(monkeypatch, later := max(later, due(after) + timedelta(days=1)))
        file = root(settings) / f"{old}.key"
        good = file.read_bytes()
        file.write_bytes(b"\x01" * 5) if fault == "short" else file.chmod(0o640)
        with pytest.raises(CommandError, match="cannot be used: 1"):
            call_command("run_ai_retention")
        assert key_store.holds(old) and records(old) == [] and not key_store.holds(after)
        assert assistant_verdict(assistant_health(now=later)) == ["AI_KEY_STORE_UNUSABLE", "AI_KEYS_OVERDUE"]
        file.write_bytes(good)  # IT brings the file back from the copy
        file.chmod(0o600)
        stats = retention.purge_all()
    assert (stats["titles_resealed"], stats["keys_destroyed"], stats["key_store_failed"]) == (1, 1, 0)
    t.refresh_from_db()
    assert t.key_ref >= new and texts.reveal(t.title_ciphertext, t.pk, "title", t.key_ref) == "گزارش هفته"


def _unmounted(settings: Any, tmp_path: Path) -> tuple[str, Path]:
    real, empty = settings.ALEEKHAN_AI_KEY_DIR, tmp_path / "mountpoint"
    empty.mkdir(mode=0o700)
    settings.ALEEKHAN_AI_KEY_DIR = str(empty)
    return real, empty


def test_an_unmounted_volume_gets_no_new_key_and_the_alarm_stays(
    aw: AiWorld, settings: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """REV-1222, the case of the reviewer: a new month begins while the empty directory below is seen."""
    with running(aw, say("x")):
        t = talk(aw.seer)  # a real first month: an empty directory is right, nothing is known yet
        ask(aw.seer, QUESTION, confirm=False, talk_id=t.pk)
        old = t.key_ref
        real, empty = _unmounted(settings, tmp_path)
        at(monkeypatch, text_keys.month_end(old) + timedelta(hours=1))
        for call in (lambda: talk(aw.seer), lambda: talk(aw.blind), lambda: a.enable(aw.owner)):
            assert code_of(call) == "DEPENDENCY_UNAVAILABLE"
            assert list(empty.iterdir()) == [] and assistant_health().key_store == "UNUSABLE"
        # also after every text has expired: the key of the month was never destroyed
        at(monkeypatch, due(old) + timedelta(days=1))
        assert retention.purge_all()["questions"] == 1 and not text_keys.needed()
        assert text_keys.absent() == [old] and assistant_health().key_store == "UNUSABLE"
        assert code_of(lambda: talk(aw.seer)) == "DEPENDENCY_UNAVAILABLE" and list(empty.iterdir()) == []
        settings.ALEEKHAN_AI_KEY_DIR = real  # mounted again: everything goes on by itself
        assert retention.purge_all()["keys_destroyed"] == 1 and assistant_verdict(assistant_health()) == []
        assert talk(aw.seer).key_ref > old
        settings.ALEEKHAN_AI_KEY_DIR = str(empty)  # the destroyed month is missed too: its marker is not here
        assert text_keys.absent() == [old, text_keys.ref_of(due(old) + timedelta(days=1))]


def test_an_unmounted_volume_is_seen_when_every_month_is_destroyed(
    aw: AiWorld, settings: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """REV-1232, the case of the reviewer: idle for months, no text and no row under a living key."""
    with running(aw, say("x")):
        old = talk(aw.seer).key_ref
        at(monkeypatch, later := due(old) + timedelta(days=1))
        assert retention.purge_all()["keys_destroyed"] == 1
        assert not text_keys.needed() and [len(records(old))] == [1]
        real, empty = _unmounted(settings, tmp_path)
        assert text_keys.absent() == [old] and assistant_health().key_store == "UNUSABLE"
        assert code_of(lambda: talk(aw.seer)) == "DEPENDENCY_UNAVAILABLE" and list(empty.iterdir()) == []
        settings.ALEEKHAN_AI_KEY_DIR = real
        assert text_keys.absent() == [] and talk(aw.seer).key_ref == text_keys.ref_of(later)


def test_a_month_that_only_the_audit_knows_is_missed_too(
    aw: AiWorld, settings: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """REV-1232: the only text of the month was a title that moved to a later key, so no row names it."""
    with running(aw, say("x")):
        t, later = _long_talk(aw, monkeypatch)
        old = t.key_ref
        at(monkeypatch, later)
        assert retention.purge_all()["keys_destroyed"] == 1
        assert not any(m._default_manager.filter(key_ref=old).exists() for m in text_keys._MODELS)
        real, _empty = _unmounted(settings, tmp_path)
        assert old in text_keys.absent()
        settings.ALEEKHAN_AI_KEY_DIR = real
        assert text_keys.absent() == []


def test_a_marker_that_is_lost_can_be_declared_too(
    aw: AiWorld, settings: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Directory and copy are gone: the same way on for a destroyed month. The refusal names it."""
    with running(aw, say("x")):
        old = talk(aw.seer).key_ref
        at(monkeypatch, due(old) + timedelta(days=1))
        retention.purge_all()
        _unmounted(settings, tmp_path)
        with pytest.raises(ValueError, match=old):
            retention.declare_lost("ai-2020-01", username=it_person(), reason="synthetic")
        assert retention.declare_lost(old, username=it_person(), reason="synthetic") is True
        assert text_keys.absent() == [] and talk(aw.seer).key_ref > old


def it_person(role: str = "it_ops", **over: Any) -> str:
    who = person(**over)
    give_role(who, role)
    return str(who.username)


def losses(ref: str) -> list[AuditEvent]:
    rows = AuditEvent.objects.filter(action="platform.ai_retention.declare_key_lost", resource_id=ref)
    return list(rows.order_by("id"))


def test_a_key_that_is_lost_for_good_is_declared_and_the_work_goes_on(
    aw: AiWorld, settings: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    with running(aw, say("x")):
        t = talk(aw.seer)
        ask(aw.seer, QUESTION, confirm=False, talk_id=t.pk)
        old, why = t.key_ref, "دیسک و نسخه از دست رفت"
        file = root(settings) / f"{old}.key"
        at(monkeypatch, text_keys.month_end(old) + timedelta(hours=1))

        user = it_person()

        def lost(ref: str, reason: str = why) -> None:
            call_command("run_ai_retention", "--key-lost", ref, "--user", user, "--reason", reason)

        def refused(ref: str, reason: str, match: str) -> None:
            before = AuditEvent.objects.count()
            with pytest.raises(CommandError, match=match):
                lost(ref, reason)
            assert AuditEvent.objects.count() == before and not key_store.destroyed(old)

        refused(old, why, "can be read")  # nobody destroys a good key this way
        file.chmod(0o640)
        refused(old, why, "nothing was changed")  # nor one whose mode is wrong
        file.unlink()
        refused(old, " ", "reason")
        refused("ai-2020-01", why, "does not miss")
        refused("../ai-2020-01", why, "nothing was changed")
        assert code_of(lambda: talk(aw.blind)) == "DEPENDENCY_UNAVAILABLE"
        with monkeypatch.context() as m:  # a crash between the marker and the record
            m.setattr("platform_core.engine.uow.UnitOfWork.audit", lambda *_a, **_k: 1 / 0)
            with pytest.raises(ZeroDivisionError):
                lost(old)
        lost(old)
        lost(old)  # said twice, recorded once
        [row] = losses(old)
        assert (row.resource_id, row.after, row.reason) == (old, {"key_ref": old}, why)
        assert str(root(settings)) not in capsys.readouterr().out
        assert text_keys.absent() == []  # the loss ends the search for this month
        assert assistant_health().key_store == "OK" and talk(aw.blind).key_ref > old
        shown = conversations.conversations(aw.seer.caller)
        assert [c["title"] for c in shown] == [texts.CLOSED]
        at(monkeypatch, due(old) + timedelta(days=1))
        assert retention.purge_all()["questions"] == 1
    assert records(old) == [{"key_ref": old, "late": True}] and not text_keys.used(old)


def test_a_damaged_key_without_a_good_copy_can_be_declared_lost(aw: AiWorld, settings: Any) -> None:
    t, user = talk(aw.seer), it_person()
    (root(settings) / f"{t.key_ref}.key").write_bytes(b"\x01" * 5)
    assert retention.declare_lost(t.key_ref, username=user, reason="synthetic") is True
    assert not key_store.holds(t.key_ref) and key_store.destroyed(t.key_ref)
    assert retention.declare_lost(t.key_ref, username=user, reason="synthetic") is False


@pytest.mark.parametrize(
    ("role", "over", "allowed"),
    [
        ("it_ops", {}, True),
        ("owner_admin", {}, True),
        ("security_auditor", {}, False),
        ("it_ops", {"status": "DISABLED"}, False),
    ],
)
def test_a_loss_is_declared_by_a_named_person(
    aw: AiWorld, settings: Any, role: str, over: dict[str, Any], allowed: bool
) -> None:
    """REV-1234."""
    ref = talk(aw.seer).key_ref
    (root(settings) / f"{ref}.key").unlink()
    user = it_person(role)
    User.objects.filter(username=user).update(**over)
    for name in ("", "nobody.synthetic"):
        with pytest.raises(CommandError, match=r"nothing was changed.*active role"):
            call_command("run_ai_retention", "--key-lost", ref, "--user", name, "--reason", "synthetic")
    if not allowed:
        with pytest.raises(CommandError, match=r"nothing was changed.*active role"):
            call_command("run_ai_retention", "--key-lost", ref, "--user", user, "--reason", "synthetic")
        assert losses(ref) == [] and not key_store.destroyed(ref)
        return
    call_command("run_ai_retention", "--key-lost", ref, "--user", user, "--reason", "synthetic")
    [row] = losses(ref)
    assert str(row.actor_id) == str(User.objects.get(username=user).pk)


def test_a_loss_declared_on_the_wrong_directory_can_be_declared_again(
    aw: AiWorld, settings: Any, tmp_path: Path
) -> None:
    """REV-1233 (a): said while the volume was away; later the file is really damaged."""
    t, user = talk(aw.seer), it_person()
    real, _empty = _unmounted(settings, tmp_path)
    assert retention.declare_lost(t.key_ref, username=user, reason="synthetic") is True
    settings.ALEEKHAN_AI_KEY_DIR = real
    assert texts.reveal(t.title_ciphertext, t.pk, "title", t.key_ref) == "گزارش هفته"
    with pytest.raises(ValueError, match="can be read"):
        retention.declare_lost(t.key_ref, username=user, reason="synthetic")
    (root(settings) / f"{t.key_ref}.key").write_bytes(b"\x01" * 5)
    assert retention.declare_lost(t.key_ref, username=user, reason="synthetic") is True
    assert key_store.destroyed(t.key_ref) and not key_store.holds(t.key_ref) and len(losses(t.key_ref)) == 2
    assert retention.declare_lost(t.key_ref, username=user, reason="synthetic") is False


def test_a_loss_is_recorded_after_a_crash_also_when_the_texts_are_gone(
    aw: AiWorld, settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REV-1233 (b): the marker is there, no text needs the month any more, and nothing is recorded."""
    with running(aw, say("x")):
        t, user = talk(aw.seer), it_person()
        ref = t.key_ref
        file = root(settings) / f"{ref}.key"
        file.write_bytes(b"\x01" * 5)
        with monkeypatch.context() as m:
            m.setattr("platform_core.engine.uow.UnitOfWork.audit", lambda *_a, **_k: 1 / 0)
            with pytest.raises(ZeroDivisionError):
                retention.declare_lost(ref, username=user, reason="synthetic")
        file.write_bytes(b"\x01" * 5)  # a crash even before the file was gone
        AiConversation.objects.filter(pk=t.pk).update(title_ciphertext=None, text_deleted_at=db_now())
        assert text_keys.absent() == [] and text_keys.needed() == [] and losses(ref) == []
        assert retention.declare_lost(ref, username=user, reason="synthetic") is True
    assert len(losses(ref)) == 1 and not key_store.holds(ref)


def test_a_damaged_key_closes_its_own_texts_only(
    aw: AiWorld, settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REV-1235: the list names them; it is no 503, and it is over when the file is back."""
    with running(aw, say("x")):
        bad = talk(aw.seer)
        asked = ask(aw.seer, QUESTION, confirm=False, talk_id=bad.pk)
        at(monkeypatch, text_keys.month_end(bad.key_ref) + timedelta(hours=1))
        good = talk(aw.seer)
        assert good.key_ref != bad.key_ref
        file = root(settings) / f"{bad.key_ref}.key"
        whole = file.read_bytes()

        def titles() -> dict[str, str]:
            return {c["conversation_id"]: c["title"] for c in conversations.conversations(aw.seer.caller)}

        file.write_bytes(whole[:5])
        assert titles() == {str(bad.pk): texts.CLOSED_FOR_NOW, str(good.pk): "گزارش هفته"}
        [row] = conversations.requests(aw.seer.caller, bad.pk)
        assert row["request_id"] == str(asked.pk) and row["question"] is None
        assert (row["state"], row["error_code"]) == ("NEEDS_CONFIRMATION", None)
        assert assistant_health().key_store == "UNUSABLE"  # the alarm is there
        file.write_bytes(whole)
        assert set(titles().values()) == {"گزارش هفته"}


def test_a_waiting_question_says_that_its_key_is_damaged(aw: AiWorld, settings: Any) -> None:
    """REV-1245: the reason is computed, not stored, and the question goes on when the file is back."""
    with running(aw, say("پاسخ")) as p:
        t = talk(aw.seer)
        r = ask(aw.seer, QUESTION, talk_id=t.pk)

        def seen() -> tuple[str, str | None]:
            [row] = conversations.requests(aw.seer.caller, t.pk)
            assert row == conversations.request(aw.seer.caller, r.pk)
            return row["state"], row["error_code"]

        assert seen() == ("QUEUED", None)
        file = root(settings) / f"{t.key_ref}.key"
        whole = file.read_bytes()
        file.write_bytes(whole[:5])
        assert seen() == ("QUEUED", "AI_KEY_STORE_UNUSABLE")
        runner.run_queued()
        r.refresh_from_db()
        assert (r.state, r.error_code, p.messages) == ("QUEUED", None, [])
        file.write_bytes(whole)
        assert seen() == ("QUEUED", None)
        runner.run_queued()
        assert seen() == ("REFUSED", None) and len(p.messages) == 1  # it was sent; an answer without a source
        file.write_bytes(whole[:5])
        assert seen() == ("REFUSED", None)


def test_a_lost_key_of_today_ends_no_pass_and_stops_no_other_month(
    aw: AiWorld, settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REV-1224: the living title cannot move, so its key stays; the texts and the other months go on."""
    with running(aw, say("x")):
        t, later = _long_talk(aw, monkeypatch)
        old, new = t.key_ref, text_keys.ref_of(later)
        key_store.create("ai-2020-01")
        key_store.create(after := text_keys.ref_of(text_keys.month_end(old)))
        at(monkeypatch, later := due(after) + timedelta(days=1))
        now = text_keys.ref_of(later)
        with monkeypatch.context() as m:
            clock(m, text_keys, later)
            talk(aw.blind)
        good = (root(settings) / f"{now}.key").read_bytes()
        (root(settings) / f"{now}.key").unlink()
        with pytest.raises(CommandError, match="cannot be used: 1"):
            call_command("run_ai_retention")
        t.refresh_from_db()
        assert t.key_ref == old and key_store.holds(old) and new <= now
        assert not key_store.holds("ai-2020-01") and not key_store.holds(after)
        (root(settings) / f"{now}.key").write_bytes(good)
        (root(settings) / f"{now}.key").chmod(0o600)
        stats = retention.purge_all()
    assert (stats["titles_resealed"], stats["key_store_failed"]) == (1, 0) and not key_store.holds(old)


# ------------------------------------------------------------------------------- monitoring, no key anywhere
def test_the_monitoring_names_both_faults(
    aw: AiWorld, settings: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def seen() -> tuple[list[str], str]:
        r = health._assistant_texts()
        assert assistant_verdict(assistant_health()) == list(r.reason_codes)
        return list(r.reason_codes), str(r.state)

    settings.ALEEKHAN_AI_KEY_DIR, keep = "", settings.ALEEKHAN_AI_KEY_DIR
    assert seen() == ([], "UP") and assistant_health().key_store == "NOT_NEEDED"  # never turned on
    settings.ALEEKHAN_AI_KEY_DIR = keep
    with running(aw, say("x")):
        ask(aw.seer, QUESTION, confirm=False)
    assert seen() == ([], "UP") and assistant_health().key_store == "OK"
    key_store.create("ai-2020-01")
    assert seen() == (["AI_KEYS_OVERDUE"], "DEGRADED")
    late = due("ai-2020-01")
    assert retention.keys_overdue(now=late + timedelta(hours=2)) == 0
    assert retention.keys_overdue(now=late + timedelta(hours=4)) == 1
    retention.destroy_keys()
    assert seen() == ([], "UP")
    settings.ALEEKHAN_AI_KEY_DIR = ""
    assert seen() == (["AI_KEY_STORE_UNUSABLE"], "DOWN")
    with pytest.raises(CommandError, match="key directory"):
        call_command("run_ai_retention")
    settings.ALEEKHAN_AI_KEY_DIR = keep
    (root(settings) / f"{this_month()}.key").unlink()  # an empty directory in the place of the right one
    assert seen() == (["AI_KEY_STORE_UNUSABLE"], "DOWN")
    capsys.readouterr()
    call_command("job_status", "--json")
    out = capsys.readouterr().out
    assert json.loads(out)["assistant"]["key_store"] == "UNUSABLE" and keep not in out


def test_no_key_leaves_its_file(
    aw: AiWorld, settings: Any, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Audit, events, errors, log and output of a whole life, destruction and faults included."""
    caplog.set_level("DEBUG")
    r, ref = _old_question(aw)
    key = key_store.read(ref)
    said = [json.dumps(assistant_health().as_dict())]
    clock(monkeypatch, retention, due(ref) + timedelta(days=1))
    said.append(json.dumps(retention.purge_all()))
    problems = (lambda: texts.seal("x", r.pk, "title", ref), lambda: key_store.create(ref))
    for call in problems:
        with pytest.raises(DependencyUnavailable) as exc:
            call()
        said += [json.dumps(exc.value.to_problem(r.pk)), repr(exc.value)]
    (root(settings) / f"{MONTH}.key").write_bytes(key[:31])
    with pytest.raises(DependencyUnavailable) as bad:
        key_store.read(MONTH) if ref != MONTH else key_store.create(MONTH)
    said.append(repr(bad.value))
    said += [str(x.after) + x.reason for x in AuditEvent.objects.all()]
    said += [str(x.payload) for x in OutboxEvent.objects.all()] + [caplog.text]
    everything = "\n".join(said)
    assert ref in everything  # the name may be read
    for name, shape in key_forms(key).items():
        assert shape not in everything, name
    assert str(root(settings)) not in everything


def test_the_test_directory_belongs_to_this_process(settings: Any) -> None:
    """The tests destroy keys: never in the directory of a server, also when the shell names one."""
    env = {k: v for k, v in os.environ.items() if k != "ALEEKHAN_TEST_AI_KEY_BASE"}
    env |= {"ALEEKHAN_AI_KEY_DIR": "/srv/real", "DJANGO_SETTINGS_MODULE": "aleekhan.settings_test"}
    code = "from django.conf import settings as s; print(s.ALEEKHAN_AI_KEY_DIR)"
    dirs = []
    for worker in ("gw0", "gw1"):
        run = [sys.executable, "-c", code]
        done = subprocess.run(run, cwd=BACKEND, env={**env, "PYTEST_XDIST_WORKER": worker},
                              capture_output=True, text=True, check=True)  # fmt: skip
        dirs.append(Path(done.stdout.strip()))
    assert [d.name for d in dirs] == ["gw0", "gw1"] and Path("/srv/real") not in dirs
    assert not any(d.exists() for d in dirs) and root(settings) not in dirs
    assert shutil.rmtree.avoids_symlink_attacks
