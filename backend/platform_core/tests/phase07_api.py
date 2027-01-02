"""A synthetic plant behind the HTTP API: every answer is checked against the planned contract."""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from platform_core.authz.policy import Caller
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.engine_fixtures import with_role
from platform_core.identity.models import User
from platform_core.models import AuditEvent, IdempotencyRecord, OutboxEvent
from platform_core.production import models as m
from platform_core.production.refusals import R7

from . import openapi_contract as oc
from .phase01_api import body, session_client
from .phase07_floor import new_line, supervisor
from .phase07_plant import Plant

DOC = oc.spec07()
WHY = "دلیل ساختگی آزمون"
_PATHS = {
    re.compile("^" + re.sub(r"\{[a-z_]+\}", "[^/]+", p) + "$"): p
    for p in sorted(DOC["paths"], key=lambda p: p.count("{"))
}


# the commands on quantities and those that add a maintenance record: their key is kept
# for ever (P07-INV-05), longer than the stored answers
KEYED = (
    "/production/batch-operations/{batch_operation_id}/activities",
    "/production/activities/{activity_id}/outputs",
    "/production/activities/{activity_id}/scraps",
    "/production/ledger-entries/{entry_id}/reverse",
    "/production/activities/{activity_id}/station-reworks",
    "/production/rework-orders/{rework_order_id}/activities",
    "/production/rework-orders/{rework_order_id}/complete",
    "/production/batch-operations/{batch_operation_id}/qc-submissions",
    "/production/batches/{work_batch_id}/replacement-requests",
    "/production/batches/{work_batch_id}/transfers",
    "/production/material-receipts/{material_receipt_id}/consumptions",
    "/production/material-receipts/{material_receipt_id}/return-requests",
    "/production/material-consumptions/{consumption_id}/reversals",
    "/production/work-orders/{work_order_id}/batches",
    "/production/batches/{work_batch_id}/split",
    "/production/batches/{work_batch_id}/merge",
    "/production/work-orders/{work_order_id}/line-split-requests",
    "/maintenance/orders",
    "/maintenance/orders/{maintenance_order_id}/spare-part-needs",
    "/maintenance/instruments",
    "/maintenance/instruments/{instrument_id}/calibrations",
)


def template(path: str) -> str:
    return str(next(p for shape, p in _PATHS.items() if shape.match(path)))


class Person:
    """One signed-in person. ``last``: the last answer."""

    def __init__(self, caller: Caller) -> None:
        self.caller, self.c = caller, session_client(User.objects.get(pk=caller.user_id))
        self.last: Any = None

    def send(self, method: str, path: str, data: Any = None, **headers: Any) -> Any:
        url = f"{oc.BASE_PATH}{path}"
        if method == "get":
            r = self.c.get(url, data or {}, **headers)
        else:
            r = getattr(self.c, method)(
                url, json.dumps(data or {}), content_type="application/json", **headers
            )
        oc.validate_response(template(path), method, r, DOC)
        self.last = r
        return r

    def get(self, path: str, expect: int = 200, **query: Any) -> Any:
        r = self.send("get", path, query)
        assert r.status_code == expect, r.content
        return body(r)

    def do(
        self,
        path: str,
        data: Any = None,
        *,
        v: Any = None,
        status: int | None = None,
        key: Any = None,
        method: str = "post",
    ) -> Any:
        """A write; ``v``: a version, or an answer that carries one. Any success if no ``status`` is given."""
        headers = {"HTTP_IDEMPOTENCY_KEY": str(key or uuid.uuid4())}
        if v is not None:
            headers["HTTP_IF_MATCH"] = f'"{v["row_version"] if isinstance(v, dict) else v}"'
        r = self.send(method, path, data, **headers)
        assert r.status_code == status if status else r.status_code in (200, 201), r.content
        out = body(r)
        if r.status_code < 300 and "row_version" in out:
            assert r["ETag"] == f'"{out["row_version"]}"'
        return out

    def whole(
        self, path: str, data: Any = None, *, v: Any = None, other: Person | None = None, method: str = "post"
    ) -> Any:
        """What every write has in common: another line's record is not found, an old version is refused, the
        same key does it once and answers the same; a permanent key also when the stored answer is gone."""
        if other is not None:
            other.do(path, data, v=v, status=404, method=method)
        if v is not None:
            old = (v["row_version"] if isinstance(v, dict) else v) + 1
            assert self.do(path, data, v=old, status=412, method=method)["code"] == "VERSION_CONFLICT"
        key = uuid.uuid4()
        out = self.do(path, data, v=v, key=key, method=method)
        status, before = self.last.status_code, audit_and_outbox()
        again = self.do(path, data, v=v, key=key, method=method)
        assert again == out and self.last.status_code == status and audit_and_outbox() == before
        assert self.last["Idempotent-Replayed"] == "true"
        if template(path) in KEYED:
            IdempotencyRecord.objects.all().delete()  # as after 24 hours
            with nothing_changes():
                assert self.do(path, data, v=v, key=key, method=method) == out
            assert self.last.status_code == status and "Idempotent-Replayed" not in self.last
        return out

    def refused(
        self, reason: R7 | str, path: str, data: Any = None, *, status: int = 409, **over: Any
    ) -> None:
        out = self.do(path, data, status=status, **over)
        assert out["errors"][0]["code"] == str(reason), out


class Hall:
    """The plant with its people signed in; ``other``: the supervisor of another line."""

    def __init__(self, facts: Any, quantity: int = 6) -> None:
        f7.ensure_phase07_catalogue()
        self.p = Plant(facts, quantity)
        self.pm, self.sup, self.op = Person(self.p.pm), Person(self.p.sup), Person(self.p.operator)
        self.line, self.other_line = self.p.line, new_line()
        self.other = Person(supervisor(self.other_line))

    def person(self, role: str) -> Person:
        return Person(with_role(role)[1])

    def running(self, *sizes: int) -> Hall:
        self.p.running(*sizes)
        return self

    @property
    def order(self) -> str:
        return f"/production/work-orders/{self.p.order.pk}"

    def batch(self, i: int = 0) -> str:
        return f"/production/batches/{self.p.batch(i).pk}"

    def operation(self, name: str, i: Any = 0) -> str:
        return f"/production/batch-operations/{self.p.op(name, i).pk}"

    def start(self, name: str, who: Person | None = None, i: Any = 0) -> dict[str, Any]:
        out: dict[str, Any] = (who or self.op).do(f"{self.operation(name, i)}/activities", {"member_ids": []})
        return out

    def make(self, activity: dict[str, Any], n: int, who: Person | None = None) -> dict[str, Any]:
        path = f"/production/activities/{activity['activity_id']}/outputs"
        out: dict[str, Any] = (who or self.op).do(path, {"good_qty": n})
        return out


@contextmanager
def nothing_changes() -> Iterator[None]:
    """One audit row says that a write found nothing to do; no event, no entry in the ledger (REV-1026)."""
    audit, outbox, ledger = audit_and_outbox()
    yield
    assert audit_and_outbox() == (audit + 1, outbox, ledger)
    row = AuditEvent.objects.order_by("-chain_seq").first()
    assert row is not None and row.action.endswith(".no_change") and row.scope == {"effect": "none"}


def audit_and_outbox() -> tuple[int, int, int]:
    return AuditEvent.objects.count(), OutboxEvent.objects.count(), m.QuantityLedgerEntry.objects.count()
