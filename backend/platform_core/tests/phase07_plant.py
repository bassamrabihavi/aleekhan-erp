"""An order that lives from its release to its receipt through the services only (synthetic data).

:class:`Plant` holds the people and the line. It calls the public functions of ``production`` and nothing
else; only what belongs to other phases (package, demand, calendar, skills, reasons) is
written by factories."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from typing import Any

from platform_core.authz.policy import Caller
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.engine_fixtures import with_role
from platform_core.devtools.phase02_engine import holder
from platform_core.engineering.models import TechnicalPackage
from platform_core.production import batches, orders, store
from platform_core.production import models as m
from platform_core.production.route import RouteFacts

from .phase06_world import released_demand
from .phase07_floor import key, new_line, supervisor, write_facts


class Plant:
    def __init__(self, facts: RouteFacts, quantity: int = 6, materials: Sequence[Any] = ()) -> None:
        self.facts = facts
        self.serial = released_demand(holder("planning_officer"), materials, quantity)
        self.package = TechnicalPackage.objects.get(style_revision_id=self.serial.style_revision_id)
        self.ops, self.nodes = write_facts(self.package, facts)
        self.names = {o.pk: name for name, o in self.ops.items()}
        self.line = new_line()
        self.pm: Caller = with_role("production_manager")[1]
        self.sup: Caller = supervisor(self.line)
        self.operator, self.member = self.person(self.line)
        self.reasons = {k: f7.reason(k) for k in ("SCRAP", "REWORK", "PAUSE")}

    @staticmethod
    def person(line: Any, **over: Any) -> tuple[Caller, Any]:
        user, caller = with_role("operator_terminal", scope_kind="ORG_UNIT", scope_unit=line.org_unit)
        return caller, f5.member(user=user, home_line=line, **over)

    # ---- the order
    def create(self) -> m.WorkOrder:
        self.order = orders.create_work_order(self.pm, serial_id=self.serial.pk)
        return self.order

    def pairs(self) -> list[dict[str, uuid.UUID]]:
        found = orders.route_check(self.pm, self.order.pk).pairs
        return [{"first_operation_id": a, "second_operation_id": b} for a, b in found]

    def release(self) -> m.WorkOrder:
        self.order = orders.release_work_order(
            self.pm,
            self.order.pk,
            expected_version=self.order.row_version,
            confirmed_separate_pairs=self.pairs(),
        )
        return self.order

    def running(self, *sizes: int) -> Plant:
        self.create()
        self.release()
        for n in sizes:
            self.new_batch(n)
        return self

    def new_batch(self, n: Any, **over: Any) -> m.WorkBatch:
        given: dict[str, Any] = {"planned_qty": n, "line_id": self.line.pk, "idempotency_key": key()}
        return batches.create_batch(over.pop("caller", self.sup), self.order.pk, **{**given, **over})

    # ---- look-ups
    def fresh(self) -> m.WorkOrder:
        self.order.refresh_from_db()
        return self.order

    def batch(self, i: int = 0) -> m.WorkBatch:
        return m.WorkBatch.objects.filter(work_order=self.order).order_by("created_at", "pk")[i]

    def op(self, name: str, batch: Any = 0) -> m.BatchOperation:
        of = self.batch(batch) if isinstance(batch, int) else batch
        return m.BatchOperation.objects.get(work_batch=of, opc_operation=self.ops[name])

    def op_ids(self, names: Iterable[str], batch: Any = 0) -> list[uuid.UUID]:
        return [self.op(n, batch).pk for n in names]

    @property
    def book(self) -> Any:
        return store.Store(self.order.pk).book
