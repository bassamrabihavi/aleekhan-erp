"""REV-1071 / REV-1073: a dropped write is closed on the server. Whatever the order of the late request and
the question, the answer to the person and the ledger agree. Synthetic data only."""

from __future__ import annotations

import datetime as dt
import json
import threading
import uuid
from collections.abc import Callable
from contextlib import contextmanager
from functools import partial
from typing import Any

import pytest
from django.db import connection, connections
from django.db.models import F

from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.phase01_factories import user
from platform_core.engine import idempotency as engine
from platform_core.engine.context import db_now
from platform_core.engine.uow import unit_of_work
from platform_core.maintenance.models import Downtime
from platform_core.models import AuditEvent, IdempotencyRecord
from platform_core.production import closed_keys, floor
from platform_core.production import models as m
from platform_core.production.closed_keys import Outcome, close_command
from platform_core.production.refusals import R7

from .phase01_api import body
from .phase07_api import WHY, Hall, Person, audit_and_outbox
from .phase07_floor import Doubles, as_owner, doubles
from .test_phase05_db_races import _second_session_waits_for_first
from .test_phase07_floor_services import CHAIN, open_shift

__all__ = ["doubles"]
pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.usefixtures("api_db", "clear_cache", "doubles"),
]
OUTCOME = "/production/command-outcome"


class Work:
    """One running operation; ``send``: one piece under ``key``."""

    def __init__(self) -> None:
        self.h = Hall(CHAIN, 60).running(60)
        open_shift(self.h.p)
        self.act = self.h.start("cut")["activity_id"]
        self.url = f"/production/activities/{self.act}/outputs"

    def send(self, key: Any, qty: int = 1, who: Person | None = None) -> tuple[int, str]:
        r = (who or self.h.op).send("post", self.url, {"good_qty": qty}, HTTP_IDEMPOTENCY_KEY=str(key))
        found = body(r)
        return r.status_code, found["errors"][0]["code"] if r.status_code >= 400 else ""

    def ask(self, key: Any, who: Person | None = None) -> str:
        out = (who or self.h.op).do(OUTCOME, key=key, status=200)
        assert set(out) == {"state", "as_of"}
        return str(out["state"])

    @staticmethod
    def pieces() -> int:
        return m.QuantityLedgerEntry.objects.filter(kind="OUTPUT").count()


@pytest.fixture
def w(doubles: Doubles) -> Work:
    return Work()


LATE = (409, R7.COMMAND_CANCELLED.value)


def test_recorded_or_closed_for_ever(w: Work) -> None:
    good, held, bad, other = (uuid.uuid4() for _ in range(4))
    assert w.send(good) == (201, "") and w.pieces() == 1
    before = audit_and_outbox()
    assert (w.ask(good), w.ask(good)) == ("RECORDED", "RECORDED")
    assert w.h.op.last["Cache-Control"] == "no-store" and audit_and_outbox() == before

    # never received: closed, once in the audit; the late request books nothing, however often it comes
    assert (w.ask(held), w.ask(held)) == ("NOT_RECORDED", "NOT_RECORDED")
    audit = AuditEvent.objects.get(action="production.command.cancel")
    assert (audit.resource_id, audit.actor_id) == (str(held), w.h.op.caller.user_id)
    assert (w.send(held), w.send(held), w.send(held, 2)) == (LATE, LATE, LATE) and w.pieces() == 1
    # also a write without a permanent key
    r = w.h.op.send(
        "post", f"/production/activities/{w.act}/close", HTTP_IDEMPOTENCY_KEY=str(held), HTTP_IF_MATCH='"1"'
    )
    assert (r.status_code, body(r)["errors"][0]["code"]) == LATE

    # refused: the refusal stays the answer
    status, reason = w.send(bad, 999)
    assert status == 409 and w.ask(bad) == "NOT_RECORDED" and w.send(bad, 999) == (409, reason)
    # the key of somebody else is an unknown one; closing it touches only the own request
    assert w.ask(good, w.h.sup) == "NOT_RECORDED" and w.ask(good) == "RECORDED"
    assert w.ask(other, w.h.sup) == "NOT_RECORDED" and w.send(other) == (201, "")
    w.h.person("management_viewer").do(OUTCOME, status=403)
    w.h.op.do(OUTCOME, key="no", status=400)


def test_lease_and_expiry_of_a_key(w: Work, monkeypatch: pytest.MonkeyPatch) -> None:
    """REV-1073: a request that crashed is not «in progress» for ever, and a recorded quantity stays recorded
    when its request record is gone."""
    crashed, booked, gone, failed, wrong = (uuid.uuid4() for _ in range(5))

    def claim(key: uuid.UUID) -> engine.IdempotencyClaim:
        path = f"/api/v1{w.url}"
        digest = engine.request_hash("POST", path, {"good_qty": 1})
        found = engine.begin(
            actor_id=w.h.op.caller.user_id, key=key, method="POST", endpoint=path, req_hash=digest
        )
        assert found.claim
        return found.claim

    claim(crashed)
    assert w.ask(crashed) == "IN_PROGRESS"
    engine.release_for_retry(claim(failed))
    assert w.ask(failed) == "NOT_RECORDED" and w.send(failed) == LATE
    monkeypatch.setattr(closed_keys, "IN_PROGRESS_LEASE", dt.timedelta(0))
    assert w.ask(crashed) == "NOT_RECORDED" and w.send(crashed) == LATE and w.pieces() == 0

    def expire(key: uuid.UUID) -> None:
        now = db_now()
        with connection.cursor() as cur:  # the trigger keeps created_at
            cur.execute("ALTER TABLE platform_idempotency_record DISABLE TRIGGER USER")
        IdempotencyRecord.objects.filter(key=key).update(
            created_at=now - dt.timedelta(days=2), expires_at=now
        )
        with connection.cursor() as cur:
            cur.execute("ALTER TABLE platform_idempotency_record ENABLE TRIGGER USER")

    for key in (booked, gone):
        assert w.send(key) == (201, "")
    expire(booked)
    IdempotencyRecord.objects.filter(key=gone).delete()
    assert (w.ask(booked), w.ask(gone)) == ("RECORDED", "RECORDED") and w.pieces() == 2
    assert w.send(wrong, 999)[0] == 409
    expire(wrong)
    assert w.ask(wrong) == "NOT_RECORDED" and w.send(wrong, 1) == LATE and w.pieces() == 2


def test_a_closed_key_never_opens_again(w: Work) -> None:
    """REV-1183: days later, and after the cleaning job, the answer is still the one the person was given."""
    held, bad = uuid.uuid4(), uuid.uuid4()
    refusal = w.send(bad, 999)
    assert refusal[0] == 409
    assert (w.ask(held), w.ask(bad)) == ("NOT_RECORDED", "NOT_RECORDED")
    with as_owner():
        IdempotencyRecord.objects.update(
            created_at=F("created_at") - dt.timedelta(days=30),
            expires_at=F("expires_at") - dt.timedelta(days=30),
        )
    engine.purge_expired()
    assert w.send(held) == LATE and w.send(bad, 999) == refusal and w.pieces() == 0
    assert (w.ask(held), w.ask(bad)) == ("NOT_RECORDED", "NOT_RECORDED")


def test_the_machine_stops_of_phase_05_know_a_closed_key(w: Work) -> None:
    """REV-1163, and REV-1165: a machine is not released before it runs again (clock of the server)."""
    stops, mnt = "/maintenance/downtimes", w.h.person("maintenance_officer")
    now = db_now()
    text = partial(lambda at: at.isoformat().replace("+00:00", "Z"))
    new = {
        "machine_id": str(f5.machine(user(), home_line=w.h.line).pk),
        "kind": "BREAKDOWN",
        "reason_text": WHY,
        "start_at": text(now - dt.timedelta(hours=1)),
    }

    def call(method: str, path: str, data: Any, **over: Any) -> Any:
        act = getattr(mnt.c, method)
        return act(f"/api/v1{path}", json.dumps(data), content_type="application/json", **over)

    def send(method: str, path: str, data: Any, **over: Any) -> tuple[int, str]:
        r = call(method, path, data, **over)
        return r.status_code, body(r)["errors"][0]["code"] if r.status_code >= 400 else ""

    def closed(method: str, path: str, data: Any, **over: Any) -> None:
        key = uuid.uuid4()
        assert w.ask(key, mnt) == "NOT_RECORDED"
        assert send(method, path, data, HTTP_IDEMPOTENCY_KEY=str(key), **over) == LATE

    closed("post", stops, new)
    assert Downtime.objects.count() == 0
    r = call("post", stops, new, HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()))
    assert r.status_code == 201, r.content
    d = body(r)
    at, v = f"{stops}/{d['downtime_id']}", {"HTTP_IF_MATCH": f'"{d["row_version"]}"'}
    closed("patch", at, {"reason_text": WHY + "2"}, **v)
    closed("post", f"{at}/release", {"actual_recovery_at": text(now)}, **v)
    closed("post", f"{at}/cancel", {"reason": WHY}, **v)
    v["HTTP_IDEMPOTENCY_KEY"] = str(uuid.uuid4())
    ahead = text(db_now() + dt.timedelta(minutes=1))
    assert send("post", f"{at}/release", {"actual_recovery_at": ahead}, **v)[0] == 400
    assert Downtime.objects.get().status == "OPEN"
    v["HTTP_IDEMPOTENCY_KEY"] = str(uuid.uuid4())
    assert send("post", f"{at}/release", {"actual_recovery_at": text(now)}, **v) == (200, "")


def test_a_late_request_waits_for_the_question_and_books_nothing(w: Work) -> None:
    """The marker is written but not committed when the request arrives."""
    key = uuid.uuid4()
    out = _second_session_waits_for_first(lambda: w.send(key), lambda: close_command(w.h.op.caller, key))
    assert out == LATE and w.pieces() == 0 and w.ask(key) == "NOT_RECORDED"


def _between(monkeypatch: pytest.MonkeyPatch, step: Callable[[], None]) -> None:
    """``step`` runs when a request has its claim and has not begun its transaction."""
    done: list[int] = []

    @contextmanager
    def later(*args: Any, **kw: Any) -> Any:
        if not done:
            done.append(1)
            step()
        with unit_of_work(*args, **kw) as uow:
            yield uow

    monkeypatch.setattr(engine, "unit_of_work", later)


def test_a_request_that_lost_its_lease_cannot_finish(w: Work, monkeypatch: pytest.MonkeyPatch) -> None:
    key = uuid.uuid4()
    said: list[Outcome] = []
    monkeypatch.setattr(closed_keys, "IN_PROGRESS_LEASE", dt.timedelta(0))
    _between(monkeypatch, lambda: said.append(close_command(w.h.op.caller, key)))
    r = w.h.op.send("post", w.url, {"good_qty": 1}, HTTP_IDEMPOTENCY_KEY=str(key))
    assert (r.status_code, body(r)["code"]) == (409, "IDEMPOTENCY_IN_PROGRESS")
    assert said == [Outcome.NOT_RECORDED] and w.pieces() == 0
    assert w.send(key) == LATE


def test_a_request_inside_its_transaction_is_not_dropped(w: Work, monkeypatch: pytest.MonkeyPatch) -> None:
    """Asked while the write is under way: «in progress» at once, without waiting; with a lease that has run
    out the question waits for the transaction and finds the record."""
    real, at_work = floor.record_output, uuid.uuid4()
    said: list[Any] = []
    waiting: list[threading.Thread] = []

    def ask_elsewhere(into: list[Any]) -> threading.Thread:
        def go() -> None:
            try:
                into.append(close_command(w.h.op.caller, at_work))
            finally:
                connections.close_all()

        t = threading.Thread(target=go)
        t.start()
        return t

    late: list[Any] = []

    def slow(*args: Any, **kw: Any) -> Any:
        out = real(*args, **kw)
        t = ask_elsewhere(said)
        t.join(timeout=10)
        assert not t.is_alive()  # it did not wait
        monkeypatch.setattr(closed_keys, "IN_PROGRESS_LEASE", dt.timedelta(0))
        waiting.append(ask_elsewhere(late))
        waiting[0].join(timeout=0.5)
        assert waiting[0].is_alive() and late == []
        return out

    slow.__name__ = real.__name__
    monkeypatch.setattr(floor, "record_output", slow)
    assert w.send(at_work) == (201, "")
    waiting[0].join(timeout=10)
    assert said == [Outcome.IN_PROGRESS] and late == [Outcome.RECORDED] and w.pieces() == 1


def test_both_at_the_same_moment(w: Work) -> None:
    """Two sessions start together, many times: what the person is told is what the ledger holds."""
    seen: set[str] = set()
    booked = 0
    for n in range(24):
        key, gate = uuid.uuid4(), threading.Barrier(2)
        sent: list[Any] = []
        told: list[Any] = []

        def run(act: Callable[[], Any], into: list[Any], wait: float, gate: threading.Barrier = gate) -> None:
            try:
                connections["default"].ensure_connection()
                gate.wait(timeout=10)
                if wait:
                    threading.Event().wait(wait)
                into.append(act())
            except BaseException as exc:  # asserted below
                into.append(exc)
            finally:
                connections.close_all()

        # the question starts a little earlier or later than the request
        a = threading.Thread(target=run, args=(partial(w.send, key), sent, 0 if n % 3 else 0.02))
        b = threading.Thread(
            target=run, args=(partial(close_command, w.h.op.caller, key), told, (n % 3) * 0.01)
        )
        for t in (a, b):
            t.start()
        for t in (a, b):
            t.join(30)
        assert isinstance(told[0], Outcome) and isinstance(sent[0], tuple), (told, sent)
        final = w.ask(key)
        if told[0] is not Outcome.IN_PROGRESS:
            assert final == told[0].value
        assert sent[0] == ((201, "") if final == "RECORDED" else LATE), (told, sent, final)
        booked += final == "RECORDED"
        assert w.pieces() == booked
        seen.add(final)
    assert w.pieces() == booked and seen == {"RECORDED", "NOT_RECORDED"}


# ------------------------------------------------------------------- maintenance, and who may ask at all
def _tool(who: Person, key: Any, no: str) -> tuple[int, str]:
    r = who.send(
        "post",
        "/maintenance/instruments",
        {"instrument_no": no, "title_fa": "ساختگی"},
        HTTP_IDEMPOTENCY_KEY=str(key),
    )
    found = body(r)
    return r.status_code, found["errors"][0]["code"] if r.status_code >= 400 else ""


def test_the_maintenance_officer_closes_his_own_keys(w: Work) -> None:
    """He holds no permission on activities; his permanent keys stand in ``maintenance_posting``."""
    officer, colleague = (w.h.person("maintenance_officer") for _ in range(2))
    done, dropped = uuid.uuid4(), uuid.uuid4()
    assert _tool(officer, done, "SYN-K1") == (201, "")
    assert w.ask(done, officer) == "RECORDED"
    IdempotencyRecord.objects.all().delete()  # as after 24 hours
    before = audit_and_outbox()
    assert w.ask(done, officer) == "RECORDED" and audit_and_outbox() == before
    assert w.ask(done, colleague) == "NOT_RECORDED"  # the key of another person is an unknown one
    assert w.ask(dropped, officer) == "NOT_RECORDED"
    assert _tool(officer, dropped, "SYN-K2") == LATE
    assert list(m.MeasuringInstrument.objects.values_list("instrument_no", flat=True)) == ["SYN-K1"]
    # it opened nothing else to him
    for path in ("/production/activities", "/production/terminal/my-work", "/production/batches"):
        officer.get(path, 403)


@pytest.mark.parametrize(
    ("role", "status"),
    [
        ("line_supervisor", 200),
        ("production_manager", 200),
        ("planning_manager", 200),  # decides line splits
        ("planning_officer", 200),
        ("it_ops", 403),  # the right to register devices is withheld until the rule is approved
        ("qa_inspector", 403),
        ("warehouse_officer", 403),
        ("management_viewer", 403),
        ("owner_admin", 403),
    ],
)
def test_who_sends_no_write_closes_no_key(w: Work, role: str, status: int) -> None:
    """No fresh second factor is asked for, also where the write itself needs one."""
    key = uuid.uuid4()
    out = w.h.person(role).do(OUTCOME, key=key, status=status)
    assert out.get("state") == ("NOT_RECORDED" if status == 200 else None)
    assert IdempotencyRecord.objects.filter(key=key).exists() == (status == 200)
