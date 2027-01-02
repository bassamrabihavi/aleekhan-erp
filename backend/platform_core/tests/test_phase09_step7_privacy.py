"""PHASE_09 / 09.7 privacy and permission tests: what the tests of 09.3, 09.4 and 09.6 leave open. Real
sessions, real PostgreSQL, SYNTHETIC people and goods only; the permissions exist only through the test seed.

1. The name of the receiver, over a receipt, its correction, every kind of refusal and a crash: in no column
   of any table, in no answer (except masked in ``getShipment``) and in no log record.
2. Nobody has a right of PHASE_09 in the product: no row of any catalogue, and no migration of this phase
   writes one.
3. Ids: every id of every request body replaced by an unknown one, and a path id of another kind of record.
4. The goods list of a count says nothing by its content either: picked, held or free goods look the same.
5. ``no-store`` on every answer: reads, writes, replays and refusals.
6. Hostile values in every field of every body, in every query parameter and in the two write headers: 4xx,
   nothing written, nothing of the value in the answer."""

from __future__ import annotations

import copy
import json
import logging
import re
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Final

import pytest
from django.db import connection
from django.test import override_settings

from platform_core import migrations
from platform_core.api.logging import JsonFormatter
from platform_core.api.phase09.common import plain
from platform_core.devtools import phase08_factories as f8
from platform_core.devtools import phase08_product_factories as p8
from platform_core.dispatch import inputs
from platform_core.dispatch.delivery_models import DispatchDeliveryProof
from platform_core.identity.models import Permission, Role, RolePermission

from .phase01_api import idem
from .phase09_api import (
    ON_A_RECORD,
    READS,
    WHERE,
    WRITES,
    Unchanged,
    call,
    check,
    cl,
    doer,
    everything,
    ok,
    refused,
)
from .phase09_delivery_world import Depot, depot
from .phase09_world import NOTE
from .test_api_contract_planned_phase09 import by_id
from .test_perf_phase01 import RATES
from .test_phase03_step7_pii import _tables

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
FIRST, LAST = "زرین‌تاج", "ناموجودیان"  # SYNTHETIC; words that no other synthetic text has
NAME: Final = f"{FIRST} {LAST}"
MASKED: Final = "ز*** ن***"


@pytest.fixture
def w() -> Depot:
    return depot()


@pytest.fixture
def logged() -> Iterator[list[str]]:
    """Every record of every logger as the product writes it, at the most talkative level."""
    lines: list[str] = []

    class Keep(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            lines.append(self.format(record))

    keep = Keep()
    keep.setFormatter(JsonFormatter())
    loggers = [logging.getLogger(n) for n in ("aleekhan", "platform_core", "django.request", "")]
    levels = [x.level for x in loggers]
    for x in loggers:
        x.addHandler(keep)
        x.setLevel(logging.DEBUG)
    yield lines
    for x, level in zip(loggers, levels, strict=True):
        x.removeHandler(keep)
        x.setLevel(level)


def _places_with(*texts: str) -> set[str]:
    """Tables of the whole schema in which a row has one of these texts."""
    found = set()
    with connection.cursor() as cur:
        for table in _tables():
            sql = f'SELECT EXISTS (SELECT 1 FROM public."{table}" t WHERE t::text LIKE ANY(%s))'  # noqa: S608
            cur.execute(sql, [[f"%{x}%" for x in texts]])
            if cur.fetchone()[0]:
                found.add(table)
    return found


# ------------------------------------------------------------------------------------------- 1. the receiver
def test_the_receiver_is_nowhere_but_masked_in_his_proof(
    w: Depot, logged: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    sh, waiting = w.gone(9), w.shipment((w.ln, 1))
    confirm, correct = "confirmCustomerReceipt", "correctCustomerReceipt"
    co, wm, wo = cl(w.co), cl(w.wm), cl(w.wo)
    file = f8.clean_file(w.wm.user, sensitivity="S2")
    first = {**w.said(sh, 6), "receiver_name": NAME}
    second = {**w.said(sh, 7), "receiver_name": NAME, "reason": NOTE, "proof_document_revision_id": file.pk}
    shown = [call(co, confirm, sh, first)]
    ok(shown[0], confirm)
    # refused at every gate: permission, second factor, version, shape, rule, a key with another body
    key = idem()
    shown += [
        call(cl(w.nobody), confirm, sh, first),
        call(cl(w.wm, mfa=False), correct, sh, second),
        call(co, confirm, sh, first, HTTP_IF_MATCH='"1"'),
        call(co, confirm, sh, {**first, "receiver_name": [NAME]}),
        call(co, confirm, sh, {**first, "receiver_name": NAME + "\x00"}),
        call(co, confirm, sh, {**first, "receiver_name": NAME * 20}),
        call(co, confirm, sh, {**first, "received_on": "2001-01-01"}),
        call(co, confirm, sh, {**w.said(sh, 60), "receiver_name": NAME}),
        call(co, confirm, waiting, {**w.said(waiting, 1), "receiver_name": NAME}),
        call(wm, correct, sh, second, **key),
        call(wm, correct, sh, {**second, "receiver_name": LAST}, **key),
    ]
    assert [r.status_code for r in shown[1:10]] == [403, 401, 412, 400, 400, 400, 400, 400, 409]
    assert [r.status_code for r in shown[10:]] == [200, 422]
    with monkeypatch.context() as m:  # a crash with the name on the stack
        m.setattr(inputs, "masked_name", lambda value, **_k: {}[value])
        wm.raise_request_exception = False
        shown.append(call(wm, correct, sh, {**second, "received_on": w.today()}))
    assert shown[-1].status_code == 500
    for who in (co, wm, wo):
        shown += [call(who, "listShipments"), call(who, "listReturns"), call(who, "getDispatchSummary")]
    for r in shown:
        text = json.dumps(json.loads(r.content), ensure_ascii=False)
        assert not [x for x in (FIRST, LAST, "***") if x in text], (r.status_code, text)
    assert ok(call(wm, "getShipment", sh), "getShipment")["delivery"]["receiver_name_masked"] == MASKED
    assert DispatchDeliveryProof.objects.count() == 2
    assert _places_with(FIRST, LAST) == set()
    assert _places_with(MASKED) == {"dispatch_delivery_proof"}
    assert len(logged) >= len(shown) and any('"stack"' in x for x in logged)
    assert not [x for x in logged if FIRST in x or LAST in x or "***" in x]


# ------------------------------------------------------------------------------------------- 2. no rights
@pytest.mark.django_db  # runs before every test that empties tables: the rows are those of the migrations
def test_no_migration_of_this_phase_gives_a_right() -> None:
    """The world of the test seed is not loaded here: this is the migrated product."""
    ours = r"^(fg|dispatch)\."
    assert Permission.objects.exists()
    assert not Permission.objects.filter(action__regex=ours).exists()
    assert not RolePermission.objects.filter(permission__action__regex=ours).exists()
    assert not Role.objects.filter(matrix_version__startswith="9").exists()
    folder = Path(next(iter(migrations.__path__)))
    files = sorted(folder.glob("09*.py"))
    assert len(files) >= 10
    for f in files:
        assert not re.search(r"platform_(permission|role|user|parameter)", f.read_text("utf-8")), f.name


# ------------------------------------------------------------------------------------------- 3. ids
def _leaves(value: Any, path: tuple[Any, ...] = ()) -> Iterator[tuple[tuple[Any, ...], Any]]:
    if isinstance(value, dict | list):
        pairs = value.items() if isinstance(value, dict) else enumerate(value)
        for k, v in pairs:
            yield from _leaves(v, (*path, k))
    elif path:
        yield path, value


def _with(body: Any, path: tuple[Any, ...], value: Any) -> Any:
    out = copy.deepcopy(body)
    at = out
    for k in path[:-1]:
        at = at[k]
    at[path[-1]] = value
    return out


def _is_id(value: Any) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", value))


def test_an_unknown_id_in_a_body_is_refused(w: Depot) -> None:
    """404, or the refusal that the contract has for it; never 500 and nothing written."""
    tried = 0
    for operation, (record, data) in everything(w).items():
        if operation not in WRITES or data is None:
            continue
        c, body = cl(doer(w, operation)), plain(data)
        for path, value in _leaves(body):
            if not _is_id(value):
                continue
            with Unchanged():
                r = call(c, operation, record, _with(body, path, str(uuid.uuid4())))
            assert r.status_code in (400, 404, 409), (operation, path, r.status_code)
            check(r, operation)
            tried += 1
    assert tried >= 25, tried


def test_the_id_of_another_kind_of_record_is_404(w: Depot) -> None:
    """A right on one kind of record opens no other one."""
    given = everything(w)
    for operation, (record, data) in given.items():
        if record is None:
            continue
        other = given["getReturn" if "eturn" not in operation else "getShipment"][0]
        r = call(cl(doer(w, operation)), operation, other.pk, data, HTTP_IF_MATCH='"1"')
        refused(r, operation, 404, "NOT_FOUND")


# ------------------------------------------------------------------------------------------- 4. the count
def test_picked_and_held_goods_look_like_all_others_to_the_counter(w: Depot) -> None:
    """The counter does not learn that goods are reserved or stopped, so he has no reason to count them
    differently. (He can still read the stock list: integration notes s.31, for the matrix.)"""
    name, count, wo = "listFgCountGoods", w.count(), cl(w.wo)
    before = call(wo, name, count).content
    w.pick(w.plan(4))
    assert call(wo, name, count).content == before
    p8.hold(w.rec)
    assert call(wo, name, count).content == before
    numbers = [v for _p, v in _leaves(json.loads(before)["items"]) if not isinstance(v, str)]
    assert json.loads(before)["items"] and numbers == []


# ------------------------------------------------------------------------------------------- 5. no-store
def test_no_answer_is_kept_by_a_browser_or_a_proxy(w: Depot) -> None:
    given = everything(w)
    for operation, (record, data) in given.items():
        c, key = cl(doer(w, operation)), idem() if operation in WRITES else {}
        if operation in ON_A_RECORD:
            key["HTTP_IF_MATCH"] = f'"{type(record)._default_manager.get(pk=record.pk).row_version}"'
        answers = [
            call(cl(w.nobody), operation, record, data),
            call(c, operation, record, data, **key),
            call(c, operation, record, data, **key),
        ]
        assert [r.status_code for r in answers] in ([403, 200, 200], [403, 201, 201]), operation
        assert operation in READS or answers[2]["Idempotent-Replayed"] == "true"
        assert {r.get("Cache-Control") for r in answers} == {"no-store"}, operation


# ------------------------------------------------------------------------------------------- 6. hostile input
MARK: Final = "SYNHOSTILE"
HOSTILE: Final[tuple[Any, ...]] = (
    f"{MARK}\x00",
    f"{MARK}\ud800",
    MARK * 2000,
    f"{MARK}'; DROP TABLE dispatch_shipment; --",
    [MARK],
    {MARK: MARK},
    -1,
    2**63,
    10**400,
    1.5,
    float("nan"),
    float("inf"),
    None,
)
# free text: what is no error there. Everything else is refused in every field
FREE_TEXT: Final = {"reason", "late_entry_reason", "receiver_name", "erp_document_ref", "name_fa", "code",
                    "document_no"}  # fmt: skip
NULLABLE: Final = {"new_qc_release_id", "to_location_id"}


@override_settings(ALEEKHAN_THROTTLE_RATES=RATES)  # more requests than a person may send in a minute
def test_hostile_values_in_every_field_are_refused(w: Depot) -> None:
    tried = 0
    for operation, (record, data) in everything(w).items():
        if operation not in WRITES or not data:
            continue
        c, body = cl(doer(w, operation)), plain(data)
        for path, _value in _leaves(body):
            for bad in HOSTILE:
                if path[-1] in FREE_TEXT and isinstance(bad, str) and "DROP" in bad:
                    continue  # a text like any other; the ORM binds it
                if path[-1] in NULLABLE and bad is None:
                    continue
                with Unchanged():
                    r = call(c, operation, record, _with(body, path, bad))
                refused(r, operation, 400, "VALIDATION_FAILED")
                assert MARK not in r.content.decode(), (operation, path)
                tried += 1
    assert tried > 500, tried


@override_settings(ALEEKHAN_THROTTLE_RATES=RATES)  # more requests than a person may send in a minute
def test_hostile_query_parameters_are_refused(w: Depot) -> None:
    everything(w)
    bad_values = ("\x00", "x" * 5000, "-1", "' OR 1=1 --", "٣", "{}")
    for operation in READS:
        names = [p["name"] for p in by_id()[operation]["parameters"] if p.get("in") == "query"]
        if operation.startswith("list"):
            names += ["cursor", "page_size"]
        record = w.count(w.b) if "{" in WHERE[operation][0] else None
        if record is not None and not names:
            continue
        for name in names:
            for bad in bad_values:
                if name == "serial_number" and bad == "٣":
                    continue  # a Persian digit is a digit of a serial number
                r = call(cl(w.both), operation, record, {name: bad})
                if name == "cursor" and r.status_code == 200:
                    continue  # a text without any base64 character is an empty cursor: the first page
                refused(r, operation, 400, "VALIDATION_FAILED")
                assert "OR 1=1" not in r.content.decode()


def test_hostile_write_headers_are_refused(w: Depot) -> None:
    sh, name = w.shipment((w.ln, 1)), "cancelShipment"
    c = cl(w.co)
    with Unchanged():
        for bad in ('"99999999999999999999999999"', '"-1"', '"1\x00"', '"٣"', "1", '"1", "2"', "x" * 5000):
            r = call(c, name, sh, {"reason": NOTE}, HTTP_IF_MATCH=bad)
            assert r.status_code in (400, 412), (bad[:20], r.status_code)
            check(r, name)
        for bad in ("\x00", "x" * 5000, "0" * 32 + "'"):
            r = call(c, name, sh, {"reason": NOTE}, HTTP_IDEMPOTENCY_KEY=bad)
            refused(r, name, 400, "VALIDATION_FAILED")
