"""PHASE_10 / 10.4: pay over HTTP. A pay value is in the answers of the two ``POST .../view`` operations and
nowhere else: not in other answers, errors, logs, error reports, idempotency records, audit, events or cache.
SYNTHETIC values only."""

from __future__ import annotations

import io
import json
import logging
import sys
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from django.core.cache import cache
from django.views.debug import ExceptionReporter
from django.views.decorators.debug import sensitive_variables

from platform_core.api import problems
from platform_core.api.logging import JsonFormatter, RequestIdLogFilter
from platform_core.costing import p10engine
from platform_core.devtools import phase05_factories as f5
from platform_core.engine import idempotency
from platform_core.hr import pay, vault
from platform_core.hr.models import PayAccessLog, PayChangeRequest, PayRecord
from platform_core.models import AuditEvent, IdempotencyRecord, OutboxEvent
from platform_core.tests import phase01_api as api
from platform_core.tests import phase10_world as w
from platform_core.tests.phase10_api import Session, call, client_of
from platform_core.tests.test_phase10_hr_services import (
    DIGITS,
    READER,
    REQUEST,
    STAGES,
    VALUE,
    _tables_with,
    own_member,
)

pytestmark = pytest.mark.django_db(transaction=True)
YES = {"decision": "APPROVE", "note": "synthetic"}
WHY = {"purpose": "synthetic purpose"}


@pytest.fixture(autouse=True)
def http(api_db: None, clear_cache: None) -> None:
    from platform_core.tests import phase06_world

    phase06_world.catalogue()


@pytest.fixture
def logs() -> Iterator[io.StringIO]:
    """Everything any logger writes, as the formatter of production writes it and with the raw message."""
    buf = io.StringIO()
    handlers = [logging.StreamHandler(buf), logging.StreamHandler(buf)]
    handlers[0].setFormatter(JsonFormatter())
    handlers[0].addFilter(RequestIdLogFilter())
    root, level = logging.getLogger(), logging.getLogger().level
    for h in handlers:
        h.setLevel(logging.DEBUG)
        root.addHandler(h)
    root.setLevel(logging.DEBUG)
    yield buf
    root.setLevel(level)
    for h in handlers:
        root.removeHandler(h)


def draft(member: Any = None, value: str = VALUE, start: str = "2020-01-01") -> dict[str, Any]:
    return {
        "member_id": str((member or f5.member()).pk), "proposed_salary_value": value,
        "effective_from": start, "reason": "synthetic",
    }  # fmt: skip


def denied(who: Session) -> list[AuditEvent]:
    return list(AuditEvent.objects.filter(outcome="DENIED", actor_id=who.who.pk).order_by("occurred_at"))


def cached() -> str:
    return repr(getattr(cache, "_cache", {}))


# ------------------------------------------------------------------------------------------------ leaks
def test_a_pay_value_is_only_in_the_two_views(logs: io.StringIO, settings: Any) -> None:
    maker, reader = Session.of(w.holder(*REQUEST)), Session.of(w.holder(*READER))
    people = [Session.of(w.holder(pay.DECIDE, p)) for p in STAGES]
    outsider = Session.of(w.holder(*(p for p in w.PERMISSIONS if not p.startswith("hr.payroll"))))
    member = f5.member()
    body, other = draft(member), []
    key = str(uuid.uuid4())

    def keep(resp: Any) -> Any:
        other.append(resp.content.decode() + repr(dict(resp.items())))
        return resp

    for _ in range(2):
        made = keep(call(maker.client, "createPayChangeRequest", body, key=key))
    assert made.status_code == 201 and made["Idempotent-Replayed"] == "true"
    pk = api.body(made)["id"]
    keep(call(maker.client, "createPayChangeRequest", {**body, "zzz": VALUE}))
    keep(call(maker.client, "createPayChangeRequest", {**body, VALUE: VALUE}))
    keep(call(maker.client, "createPayChangeRequest", {**body, "proposed_salary_value": f"{VALUE}9"}))
    keep(call(maker.client, "createPayChangeRequest", {**body, "proposed_salary_value": float(VALUE)}))
    keep(call(maker.client, "createPayChangeRequest", {**body, "effective_from": VALUE}))
    keep(call(maker.client, "createPayChangeRequest", {**body, "proposed_salary_value": "1"}, key=key))
    keep(call(maker.client, "createPayChangeRequest", raw=('{"proposed_salary_value": ' + VALUE).encode()))
    keep(call(maker.client, "createPayChangeRequest", {**body, "member_id": str(uuid.uuid4())}))
    keep(call(outsider.client, "createPayChangeRequest", body))
    keep(maker.client.post(f"{api.API}/hr/pay-change-requests", body))  # a form, not JSON
    keep(maker.client.put(f"{api.API}/hr/pay-change-requests", json.dumps(body), "application/json"))
    keep(call(maker.client, "submitPayChangeRequest", target=pk, version=1))
    for version, person in enumerate(people, 2):
        keep(call(person.client, "decidePayChangeRequest", YES, target=pk, version=version))
    assert PayRecord.objects.count() == 1
    keep(call(maker.client, "createPayChangeRequest", body))  # not after the newest record
    keep(call(maker.client, "listPayChangeRequests"))
    for person in (maker, outsider, people[0]):
        keep(call(person.client, "getMemberPay", WHY, target=member.pk))
        keep(call(person.client, "getPayChangeRequest", WHY, target=pk))
    assert DIGITS not in "".join(other)

    for op_id, target in (("getMemberPay", member.pk), ("getPayChangeRequest", pk)):
        assert VALUE in json.dumps(reader.ask(op_id, WHY, target=target))
        reader.fail(op_id, {**WHY, "zzz": VALUE}, status=400, target=target)
        reader.fail(op_id, {}, status=400, target=target)
        reader.fail(op_id, {"purpose": " "}, status=400, target=target)
    assert PayAccessLog.objects.count() == 2  # one per answer, none for a refusal

    for needle in (DIGITS, DIGITS.encode().hex()):
        assert _tables_with(needle) == {}
        assert needle not in logs.getvalue() and needle not in cached()
    assert "synthetic purpose" not in logs.getvalue() and maker.who.user.pk.hex in cached()
    assert not OutboxEvent.objects.filter(event_type__contains="pay").exists()


def test_the_record_of_the_key_holds_no_plain_hash_and_nothing_else_stores_one() -> None:
    maker, outsider = Session.of(w.holder(*REQUEST)), Session.of(w.holder(pay.READ))
    body, key = draft(), str(uuid.uuid4())
    assert call(maker.client, "createPayChangeRequest", body, key=key).status_code == 201
    assert call(outsider.client, "createPayChangeRequest", body, key=key).status_code == 403
    row = IdempotencyRecord.objects.get()  # one, and it is that of the engine
    assert row.endpoint == "command:hr.createPayChangeRequest" and str(row.key) == key
    guesses: list[Any] = [body, {"target": None, "version": None, "body": body}]
    for endpoint in (row.endpoint, "/api/v1/hr/pay-change-requests"):
        for guess in guesses:
            assert row.request_hash != idempotency.request_hash("POST", endpoint, guess)
    # REV-1061: the same request of another person has another hash
    rival = Session.of(w.holder(*REQUEST))
    assert call(rival.client, "createPayChangeRequest", body, key=key).status_code == 201
    assert IdempotencyRecord.objects.values("request_hash").distinct().count() == 2


@pytest.mark.parametrize("debug", [False, True])
def test_a_crash_shows_no_value(
    logs: io.StringIO, settings: Any, monkeypatch: pytest.MonkeyPatch, debug: bool
) -> None:
    """The answer and the log of an error; and with DEBUG off a report of Django made of the same error, as
    an error mail would be: every frame that holds the request or a value is marked."""
    settings.DEBUG = debug
    maker, reader = Session.of(w.holder(*REQUEST)), Session.of(w.holder(*READER))
    member = f5.member()
    pk = maker.do("createPayChangeRequest", draft(member))["id"]
    reports: list[str] = []
    log = problems._log

    def report(exc: BaseException, err: Any) -> None:
        log(exc, err)
        if err.http_status >= 500:
            kind, value, trace = type(exc), exc, exc.__traceback__
            reporter = ExceptionReporter(None, kind, value, trace)
            reports.append(reporter.get_traceback_text() + reporter.get_traceback_html())

    @sensitive_variables()  # its own arguments: the functions it stands for are marked too
    def broken(*_a: Any, **_kw: Any) -> Any:
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(problems, "_log", report)
    for c in (maker.client, reader.client):
        c.raise_request_exception = False
    with monkeypatch.context() as m:
        m.setattr(vault, "seal", broken)
        got = [call(maker.client, "createPayChangeRequest", draft(member, start="2020-02-01"))]
    with monkeypatch.context() as m:
        m.setattr(p10engine, "run_idempotent", broken)
        got.append(call(maker.client, "createPayChangeRequest", draft(member)))
    with monkeypatch.context() as m:
        m.setattr(PayAccessLog.objects, "create", broken)
        got.append(call(reader.client, "getPayChangeRequest", WHY, target=pk))
    assert [g.status_code for g in got] == [500] * 3 and len(reports) == 3
    for g in got:
        assert api.code(g) == "INTERNAL_ERROR" and "synthetic failure" not in g.content.decode()
    text = "".join(g.content.decode() for g in got) + logs.getvalue() + ("" if debug else "".join(reports))
    assert "Traceback" in "".join(reports)
    assert not [text[i - 200 : i + 20] for i in range(len(text)) if text.startswith(DIGITS, i)]
    assert PayAccessLog.objects.count() == 0 and sys.exc_info() == (None, None, None)


# -------------------------------------------------------------------------------------- audit and access log
def test_each_view_is_logged_once_with_its_purpose() -> None:
    maker, reader = Session.of(w.holder(*REQUEST)), Session.of(w.holder(*READER))
    pk = maker.do("createPayChangeRequest", draft())["id"]
    http = str(uuid.uuid4())
    for n in (1, 2):  # the same request twice is two reads
        got = call(reader.client, "getPayChangeRequest", WHY, target=pk, HTTP_X_REQUEST_ID=http,
                   HTTP_IDEMPOTENCY_KEY=http)  # fmt: skip
        assert got.status_code == 200 and "no-store" in got["Cache-Control"]
        assert PayAccessLog.objects.count() == n
        row = PayAccessLog.objects.get(pk=api.body(got)["access_log_id"])
        assert (row.actor_id, row.purpose) == (reader.who.pk, WHY["purpose"])
        assert str(row.request_id) == got["X-Request-ID"]
    assert api.get(reader.client, f"/hr/pay-change-requests/{pk}/view").status_code == 405


def test_every_refusal_on_pay_leaves_one_row_with_the_person_named() -> None:
    member = f5.member()
    nobody, both = Session.of(w.holder("hr.skill.read")), Session.of(w.holder(*REQUEST, pay.PAY_READ))
    nobody.fail("createPayChangeRequest", draft(member), status=403)
    nobody.fail("createPayChangeRequest", raw=b"{", status=403)
    nobody.fail("createPayChangeRequest", {"member_id": VALUE}, status=403)
    nobody.fail("getMemberPay", WHY, target=member.pk, status=403)
    nobody.fail("listPayChangeRequests", status=403)
    rows = denied(nobody)
    assert [(r.action, (r.after or {}).get("member_id")) for r in rows] == [
        ("hr.pay_change_request.write", str(member.pk)), ("hr.pay_change_request.write", None),
        ("hr.pay_change_request.write", None), ("hr.pay.read", None), ("hr.pay_change_request.list", None),
    ]  # fmt: skip
    assert rows[3].resource_id == str(member.pk)
    assert DIGITS not in repr([(r.after, r.before, r.reason, r.resource_id) for r in rows])
    # the refusals of the engine (own pay, unknown person) and of the step-up
    both.fail("createPayChangeRequest", draft(own_member(both.who)), status=403, reason="OWN_RECORD")
    both.fail("getMemberPay", WHY, target=uuid.uuid4(), status=404)
    late = client_of(both.who, mfa=False)
    assert call(late, "getMemberPay", WHY, target=member.pk).status_code == 401
    assert [(r.after or {})["code"] for r in denied(both)] == [
        "SELF_APPROVAL_FORBIDDEN", "NOT_FOUND", "MFA_REQUIRED",
    ]  # fmt: skip
    # an ordinary mistake is no attempt
    both.fail("createPayChangeRequest", {**draft(member), "zzz": 1}, status=400)
    assert len(denied(both)) == 3 and not PayAccessLog.objects.exists()


def test_a_second_value_with_a_known_key_is_audited_and_limited(settings: Any) -> None:
    """REV-1102 (guessing a value with a known key), and the limits of writes and views apart."""
    settings.ALEEKHAN_THROTTLE_RATES = {
        **settings.ALEEKHAN_THROTTLE_RATES, "pay_write": "3/min", "pay_view": "2/min",
    }  # fmt: skip
    maker = Session.of(w.holder(*REQUEST, pay.PAY_READ))
    body, key = draft(), str(uuid.uuid4())
    pk = api.body(call(maker.client, "createPayChangeRequest", body, key=key))["id"]
    for guess in ("98765", "98766"):
        sent = {**body, "proposed_salary_value": guess}
        got = call(maker.client, "createPayChangeRequest", sent, key=key)
        assert (got.status_code, api.code(got)) == (422, "IDEMPOTENCY_KEY_REUSED")
    rows = denied(maker)
    assert [(r.after or {})["code"] for r in rows] == ["IDEMPOTENCY_KEY_REUSED"] * 2
    assert "9876" not in repr([(r.after, r.before, r.reason) for r in rows])
    for op_id, kw in (
        ("createPayChangeRequest", {}),
        ("submitPayChangeRequest", {"target": pk, "version": 1}),
    ):
        got = call(maker.client, op_id, body if not kw else None, **kw)
        assert got.status_code == 429 and int(got["Retry-After"]) >= 1, op_id
    assert len(denied(maker)) == 2  # the limit comes first: nobody fills the audit
    assert PayChangeRequest.objects.count() == 1
    for status in (200, 200, 429):
        maker.ask("getPayChangeRequest", WHY, target=pk, status=status)
    assert PayAccessLog.objects.count() == 2
    maker.ask("listPayChangeRequests")  # no value, no limit of its own
    other = Session.of(w.holder(*REQUEST))
    assert call(other.client, "createPayChangeRequest", draft()).status_code == 201  # per person
