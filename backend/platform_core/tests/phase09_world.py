"""Synthetic PHASE_09 world for the 09.3 engine tests (not a test module; the stock side:
``phase09_stock_world``). Every value is SYNTHETIC («محیط آزمایشی — داده ساختگی»).

* :func:`seed_permissions` - TEST-ONLY: the permissions of the built operations and their planned roles, read
  from ``docs/api/planned/phase-09.yaml``. The product has none of them.
* :class:`World` - people, and :meth:`World.do`, which runs a command and at once proves for this very call:
  audit and event written with ids and states only, every UPDATE names the person (REV-0948), the same key
  replays without a second effect, and **every** changed argument is refused with 422.
"""

from __future__ import annotations

import inspect
import re
import uuid
from collections.abc import Callable, Iterable, Mapping
from typing import Any, Final

import pytest
from django.conf import settings
from django.db import connection, models, transaction
from django.test.utils import CaptureQueriesContext

from platform_core.commercial.models import CustomerOrder
from platform_core.devtools import phase09_factories as f9
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.devtools.phase01_factories import SYN, org_unit
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.dispatch import delivery_models, stock_models
from platform_core.dispatch.commands import ACTION, Outcome
from platform_core.dispatch.models import (
    DispatchSalesDocument,
    DispatchSalesDocumentLine,
    DispatchShipment,
    DispatchShipmentLine,
    FgLocation,
)
from platform_core.dispatch.refusals import R9, REASON_CODE
from platform_core.dispatch.services import documents, locations, shipments
from platform_core.engine.errors import AleekhanError, IdempotencyKeyReused
from platform_core.identity.models import Permission, Role, RolePermission
from platform_core.models import AuditEvent, IdempotencyRecord, OutboxEvent
from platform_core.product_identity.models import Serial
from platform_core.production.models import FgReceiptMirror, WorkBatch
from platform_core.quality.product_models import (
    QualityBlockedGoodsDisposition,
    QualityDeviationPermitUse,
    QualityReleaseRecord,
    QualityReturnNotice,
    QualityReturnReinspection,
)

from .test_api_contract_planned_phase09 import by_id

COMMANDS: dict[str, Callable[..., Outcome]] = {
    "createFgLocation": locations.create_location,
    "updateFgLocation": locations.update_location,
    "enterSalesDocument": documents.enter_sales_document,
    "cancelSalesDocument": documents.cancel_sales_document,
    "createShipment": shipments.create_shipment,
    "updateShipment": shipments.update_shipment,
    "matchShipmentDocument": shipments.match_shipment_document,
    "reopenShipmentDraft": shipments.reopen_shipment_draft,
    "cancelShipment": shipments.cancel_shipment,
}
TABLES: tuple[type[models.Model], ...] = (
    FgLocation,
    DispatchSalesDocument,
    DispatchSalesDocumentLine,
    DispatchShipment,
    DispatchShipmentLine,
)
# everything a command may write, here and at the partners it calls
EFFECTS: tuple[type[models.Model], ...] = (
    *TABLES,
    stock_models.FgReceipt,
    stock_models.FgReceiptDiscrepancy,
    stock_models.FgStockLedgerEntry,
    stock_models.FgStockBalance,
    stock_models.FgCount,
    stock_models.FgCountLine,
    delivery_models.DispatchPick,
    delivery_models.DispatchDeliveryProof,
    delivery_models.DispatchReturn,
    delivery_models.DispatchReturnOutcome,
    delivery_models.DispatchSerialCloseout,
    CustomerOrder,
    Serial,
    FgReceiptMirror,
    WorkBatch,
    QualityReleaseRecord,
    QualityBlockedGoodsDisposition,
    QualityDeviationPermitUse,
    QualityReturnNotice,
    QualityReturnReinspection,
)
OURS = ("fg.", "dispatch.")
PARTNERS = ("production.", "quality.", "identity.serial.", "commercial.order.")
NOTE = f9.REASON
YEAR = f9.YEAR
_UPDATE = re.compile(r'^UPDATE "(?:fg|dispatch)_\w+" SET (.*?) WHERE ', re.S)


def seed_permissions() -> None:
    """TEST-ONLY (module docstring)."""
    from .conftest import assert_throwaway_test_db

    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    built = {ACTION[o]: op for o, op in by_id().items() if o in ACTION}
    roles = {action: op["x-aleekhan-planned-roles"] for action, op in built.items()}
    for action, op in built.items():
        permission(action, mfa=bool(op.get("x-aleekhan-mfa-step-up")))
    grant(roles)


def permission(action: str, *, mfa: bool = False) -> None:
    Permission.objects.create(
        action=action, module=action.partition(".")[0], description_fa=f"مجوز ساختگی {SYN}",
        mfa_step_up=mfa, business_approval=False, maker_checker=True, matrix_version="99.0",
        decision_id="DEC-032",
    )  # fmt: skip


def grant(roles: dict[str, list[str]]) -> None:
    """TEST-ONLY: permission -> role codes, past the guard that lets only a migration do it."""
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
        try:
            for action, codes in roles.items():
                for role in Role.objects.filter(code__in=codes):
                    RolePermission.objects.create(role=role, permission_id=action, grant_mode="SCOPE")
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            cur.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
            cur.execute("SET CONSTRAINTS ALL DEFERRED")


def rows() -> list[list[Any]]:
    """Everything a command may write, for "a refused command writes nothing"."""
    written = [list(m._default_manager.order_by("pk").values_list()) for m in EFFECTS]
    counts = [m._default_manager.count() for m in (AuditEvent, OutboxEvent, IdempotencyRecord)]
    return [*written, counts]


def codes(exc: Any) -> list[str]:
    assert isinstance(exc, AleekhanError), exc
    return [e.code for e in exc.errors]


GUARD: Final = "refused by the database guard"


def refused(fn: Callable[[], Any], *reasons: R9 | str, code: str | None = None) -> AleekhanError:
    """``fn`` is refused with this reason (or this top-level code) and writes nothing. The refusal is the
    engine's own, except when :data:`GUARD` is given: then the database guard behind it refused."""
    before = rows()
    with pytest.raises(AleekhanError) as exc:
        fn()
    expected = [R9(r) for r in reasons if r != GUARD]
    assert str(exc.value.code) == (code or str(REASON_CODE[expected[0]])), (exc.value.code, exc.value.errors)
    if expected:
        assert codes(exc.value) == [r.value for r in expected]
    assert (exc.value.detail == GUARD) == (GUARD in reasons), exc.value.detail
    assert rows() == before
    return exc.value


def engine_fields(schema: Mapping[str, Any]) -> set[str]:
    """What a view of the engine has to have. ``hidden_by_count`` is added by the API (``blind.py``)."""
    return set(schema["required"]) - {"hidden_by_count"}


def updates_name_their_person(queries: Iterable[dict[str, str]]) -> int:
    """REV-0948: the database keeps the last person when a statement leaves the column out. Returns how many
    UPDATE statements were looked at."""
    sets = [m.group(1) for q in queries if (m := _UPDATE.match(q["sql"]))]
    assert all('"updated_by_id" = ' in s for s in sets), sets
    return len(sets)


class World:
    """``co`` / ``co2`` commercial officers (enter documents, plan), ``wo`` / ``wo2`` warehouse officers
    (match, plan), ``wm`` warehouse manager (locations), ``both`` commercial **and** warehouse officer,
    ``unit`` every role but only for one org unit, ``nobody`` another role."""

    def __init__(self) -> None:
        self.co, self.co2 = holder("commercial_officer"), holder("commercial_officer")
        self.wo, self.wo2 = holder("warehouse_officer"), holder("warehouse_officer")
        self.wm, self.nobody = holder("warehouse_manager"), holder("employee")
        self.both = holder("commercial_officer", "warehouse_officer")
        u, unit = person(), org_unit()
        for role in ("commercial_officer", "warehouse_officer", "warehouse_manager"):
            give_role(u, role, scope_kind="ORG_UNIT", scope_unit=unit)
        self.unit = Who(u, caller(u))

    def call(self, fn: Callable[..., Outcome], who: Who, *args: Any, **kw: Any) -> Outcome:
        """Run ``fn`` with a new key and, where it takes one, the current version of its record."""
        kw.setdefault("idempotency_key", uuid.uuid4())
        if "expected_version" in inspect.signature(fn).parameters and "expected_version" not in kw:
            kw["expected_version"] = type(args[0])._default_manager.get(pk=args[0].pk).row_version
        return fn(who.caller, *[a.pk if isinstance(a, models.Model) else a for a in args], **kw)

    def do(self, fn: Callable[..., Outcome], who: Who, *args: Any, **kw: Any) -> Outcome:
        key = kw.pop("idempotency_key", uuid.uuid4())
        if "expected_version" in inspect.signature(fn).parameters:
            args[0].refresh_from_db()
            kw.setdefault("expected_version", args[0].row_version)
        events, audit = set(OutboxEvent.objects.values_list("pk")), AuditEvent.objects.count()
        with CaptureQueriesContext(connection) as seen:
            out = self.call(fn, who, *args, **kw, idempotency_key=key)
        updates = updates_name_their_person(seen.captured_queries)
        versioned = "expected_version" in inspect.signature(fn).parameters
        # the return of a receipt changes no row of the store that has a version; it only adds
        assert updates or not versioned or fn.__name__ == "return_receipt"
        with connection.cursor() as cur:  # what a real commit would check
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
            cur.execute("SET CONSTRAINTS ALL DEFERRED")
        new = [e for e in OutboxEvent.objects.all() if (e.pk,) not in events]
        assert new and AuditEvent.objects.count() - audit == len(new) and not out.replayed
        assert any(e.event_type.startswith(OURS) for e in new)
        for e in new:
            assert e.event_type.startswith((*OURS, *PARTNERS)) and e.actor_id == who.pk
            if e.event_type.startswith(OURS):  # ids and states, nothing else
                assert all(k in {"id", "state", "kind", "status"} or k.endswith("_id") for k in e.payload)
        done = rows()
        again = self.call(fn, who, *args, **kw, idempotency_key=key)
        assert again.replayed and again.as_body() == out.as_body()
        given = inspect.signature(fn).bind(
            who.caller, *[a.pk if isinstance(a, models.Model) else a for a in args], **kw, idempotency_key=key
        )
        given.apply_defaults()
        for name in given.arguments:
            if name not in ("caller", "idempotency_key", "request_id"):
                with pytest.raises(IdempotencyKeyReused):
                    fn(**{**given.arguments, name: "SYN-OTHER"})
        assert rows() == done
        for obj in args[:1]:
            if isinstance(obj, models.Model):
                obj.refresh_from_db()
        return out

    # --- short forms
    def document(self, ln: Any, qty: int = 10, *, no: str | None = None, who: Who | None = None) -> Any:
        """One document line entered through the engine; returns the line."""
        out = self.call(
            documents.enter_sales_document, who or self.co, fiscal_year=YEAR,
            document_no=no or f"SYN-{uuid.uuid4().hex[:8]}", customer_id=ln.order.customer_id,
            lines=[{"line_no": 1, "serial_id": ln.serial_id, "qty": qty}],
        )  # fmt: skip
        return DispatchSalesDocumentLine.objects.select_related("sales_document").get(sales_document=out.id)

    def shipment(self, *lines: tuple[Any, int], who: Who | None = None) -> DispatchShipment:
        out = self.call(
            shipments.create_shipment, who or self.wo, customer_id=lines[0][0].order.customer_id,
            lines=[{"serial_id": ln.serial_id, "qty": q} for ln, q in lines],
        )  # fmt: skip
        return DispatchShipment.objects.get(pk=out.id)


def pairs(sh: DispatchShipment, *document_lines: Any) -> list[dict[str, Any]]:
    """The match request: one document line per shipment line, in ``line_no`` order."""
    return [
        {"shipment_line_id": sl.pk, "document_line_id": dl.pk}
        for sl, dl in zip(f9.sh_lines(sh), document_lines, strict=True)
    ]


def world() -> World:
    seed_permissions()
    return World()
