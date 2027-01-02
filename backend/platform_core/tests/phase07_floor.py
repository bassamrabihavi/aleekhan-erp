"""A synthetic work order for the PHASE_07 services: its BOM and OPC are rows, and the services read them.

:class:`Floor` keeps the names of a synthetic route next to the ids. :class:`Doubles` stands for PHASE_08,
PHASE_09 and the material receipts: **test doubles only**, nothing of it exists outside the tests."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Collection, Iterator, Mapping
from contextlib import contextmanager
from datetime import timedelta
from functools import partial
from typing import Any

import pytest
from django.db import connection, transaction
from django.db.models import F

from platform_core.authz.policy import Caller
from platform_core.commercial.models import CustomerOrderLine
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.engine_fixtures import with_role
from platform_core.devtools.phase01_factories import org_unit
from platform_core.engine.errors import AleekhanError
from platform_core.engine.uow import unit_of_work
from platform_core.engineering.bom_models import BomNode
from platform_core.identity.models import Permission, Role, RolePermission
from platform_core.product_identity.serials import cancel_serial
from platform_core.production import models as m
from platform_core.production import ports, store
from platform_core.production.refusals import R7, REASON_CODE
from platform_core.production.route import RouteFacts, check_release
from platform_core.production.start import Hold


def write_facts(pkg: Any, facts: RouteFacts) -> tuple[dict[Any, Any], dict[Any, BomNode]]:
    """BOM nodes and OPC rows of a synthetic route; engine name -> row."""
    nodes: dict[Any, BomNode] = {}
    unit = f4.uom()
    for i, n in enumerate(facts.nodes):
        if n.parent is None:
            rev = pkg.released_bom_revision
            old = BomNode.objects.filter(bom_revision=rev, parent_node=None).first()
            nodes[n.id] = old or f4.root(rev, sort_order=i)
        else:
            ratio = n.path_qty / next(x.path_qty for x in facts.nodes if x.id == n.parent)
            nodes[n.id] = f4.node(nodes[n.parent], unit, qty=str(ratio), sort_order=i)
    ops = {
        o.id: f4.operation(
            pkg.released_opc_revision,
            f"{i:03d}",
            o.kind,
            quality_gate=o.gate,
            optional=o.optional,
            alternative_group=o.group,
            bom_node=None if o.node is None else nodes[o.node],
        )
        for i, o in enumerate(facts.ops)
    }
    for p, s in facts.deps:
        f4.edge(ops[p], ops[s])
    return ops, nodes


def _other_phases(d: Doubles) -> None:
    """The rights PHASE_08 and PHASE_09 will seed, as rows of the test database only (names of their planned
    contracts)."""
    held = {
        "qa_inspector": (d.rights.decide, d.rights.reverse),
        "warehouse_officer": (d.receipt_rights.receive, d.receipt_rights.reverse, d.rights.hand_over),
    }
    with as_owner():  # a grant is a migration's matter
        for role, actions in held.items():
            for action in actions:
                Permission.objects.get_or_create(
                    action=action,
                    defaults={
                        "module": action.split(".")[0],
                        "description_fa": "مجوز ساختگی آزمون",
                        "mfa_step_up": False,
                        "business_approval": False,
                        "maker_checker": False,
                        "matrix_version": "7.0",
                        "decision_id": "DEC-112",
                    },
                )
                RolePermission.objects.get_or_create(
                    role=Role.objects.get(code=role), permission_id=action, defaults={"grant_mode": "SCOPE"}
                )


class Doubles:
    """What a connected Quality, finished goods and Warehouse would answer."""

    def __init__(self) -> None:
        self.releases: dict[uuid.UUID, ports.QcRelease] = {}
        self.returns: dict[uuid.UUID, ports.CustomerReturn] = {}
        self.hold: Hold = Hold.CLEAR
        self.material: bool | None = True
        self.uncounted_waits = False
        self.returns_open: bool | None = False
        self.lot_holds: dict[uuid.UUID, Hold] = {}
        self.goods_decisions: dict[uuid.UUID, tuple[ports.GoodsDecision, ...]] = {}
        self.rights = ports.QualityRights(
            "quality.qc_disposition.decide",
            "quality.qc_disposition.reverse",
            "quality.blocked_goods.hand_over",
        )
        self.receipt_rights = ports.ReceiptRights("fg.receipt.post", "fg.receipt.return")
        _other_phases(self)

    def qc_release(self, qc_release_id: uuid.UUID) -> ports.QcRelease | None:
        return self.releases.get(qc_release_id)

    def quality_hold_state(self, caller: Caller, **of: Any) -> Hold:
        lot = of.get("material_lot_id")
        return self.hold if lot is None else self.lot_holds[lot]

    def goods_decision(self, disposition_id: uuid.UUID) -> tuple[ports.GoodsDecision, ...]:
        return self.goods_decisions.get(disposition_id, ())

    def customer_return(self, return_id: uuid.UUID) -> ports.CustomerReturn | None:
        return self.returns.get(return_id)

    def states(self, work_batch_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, ports.MaterialState]:
        state = ports.MaterialState(self.material, self.uncounted_waits, frozenset(self.lot_holds))
        return dict.fromkeys(work_batch_ids, state)

    def open_returns(self, work_order_id: uuid.UUID) -> bool | None:
        return self.returns_open

    def uncounted(self, work_order_id: uuid.UUID) -> bool:
        return False

    @property
    def ports(self) -> ports.Ports:
        return ports.Ports(quality=self, finished_goods=self, material=self)


@pytest.fixture
def doubles() -> Iterator[Doubles]:
    d = Doubles()
    with ports.connected(d.ports):
        yield d


def new_line() -> Any:
    """A line with its own org unit, so that a supervisor can be bound to it."""
    return f5.line(org_unit=org_unit(unit_type_id="LINE"))


def supervisor(line: Any) -> Caller:
    return with_role("line_supervisor", scope_kind="ORG_UNIT", scope_unit=line.org_unit)[1]


def key() -> str:
    return f"syn-{uuid.uuid4()}"


class Floor:
    """A released work order with one or more batches on one line, written with the store."""

    def __init__(self, facts: RouteFacts, quantity: int = 6, *batches: int, line: Any = None) -> None:
        self.facts = facts
        order, pkg, self.serial = f7.draft_order(quantity)
        self.ops, self.nodes = write_facts(pkg, facts)
        named = {o.pk: name for name, o in self.ops.items()}
        self.names = named
        opc_id, bom_id = pkg.released_opc_revision_id, pkg.released_bom_revision_id
        assert opc_id is not None and bom_id is not None
        mine = store.read_route_facts(opc_id, bom_id)
        by_id = {o.pk: o for o in self.ops.values()}
        pairs = check_release(mine, uom="PIECE").pairs
        self.order = f7.release(order, pkg, pairs=[(by_id[a], by_id[b]) for a, b in pairs])
        self.line = line or new_line()
        self.reasons = {"SCRAP": f7.reason("SCRAP"), "REWORK": f7.reason("REWORK")}
        for n in batches:
            self.do(
                partial(_create, n, mine),
                lines={o.pk: self.line.pk for o in self.ops.values()},
            )

    def do[T](self, act: Callable[[Any], T], *, reason: str | None = None, **info: Any) -> T:
        """One action of the engine, stored as a service stores it."""
        with transaction.atomic():
            posting = f7.posting(self.order)
            s = store.Store(self.order.pk)
            out = act(s.book)
            if reason:
                info["reason_code_id"] = self.reasons[reason].pk
            s.save(posting, store.Info(**info))
            settle()
        return out

    def load(self) -> store.Store:
        return store.Store(self.order.pk)

    @property
    def book(self) -> Any:
        return self.load().book

    def batch(self, i: int = 0) -> m.WorkBatch:
        return m.WorkBatch.objects.filter(work_order=self.order).order_by("created_at", "pk")[i]

    def op(self, name: str, i: int = 0) -> m.BatchOperation:
        return m.BatchOperation.objects.get(work_batch=self.batch(i), opc_operation=self.ops[name])

    def make(self, *names: str, qty: int = 1, batch: int = 0) -> None:
        for name in names:
            self.do(partial(_output, batch, self.ops[name].pk, qty))

    def submit(self, gate: str = "gate", qty: int = 1, batch: int = 0) -> m.QcSubmission:
        self.do(lambda b: b.submit(batch, self.ops[gate].pk, qty, key=key()))
        rows = m.QcSubmission.objects.filter(batch_operation=self.op(gate, batch))
        return rows.order_by("-submission_no")[0]

    def stock(self, i: int = 0) -> dict[tuple[str, str], int]:
        rows = m.WipBalance.objects.filter(batch_operation__work_batch=self.batch(i), qty__gt=0)
        return {
            (self.names[r.batch_operation.opc_operation_id], r.bucket): r.qty
            for r in rows.select_related("batch_operation")
        }


def _create(n: int, facts: RouteFacts, book: Any) -> int:
    return int(book.create_batch(n, facts))


def _output(batch: int, op: uuid.UUID, qty: int, book: Any) -> int:
    return int(book.output(batch, op, qty, key=key()))


@contextmanager
def as_owner() -> Iterator[None]:
    """Rows as time would have made them: no trigger fires. Only the owner of the test database can."""
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("SET LOCAL session_replication_role = replica")
        yield
        cur.execute("SET LOCAL session_replication_role = origin")


def days_ago(shift: m.ShiftInstance, days: int = 1) -> m.ShiftInstance:
    """The shift, as if it had been opened ``days`` before. A shift is opened on its own day only."""
    back = timedelta(days=days)
    with as_owner():
        m.ShiftInstance.objects.filter(pk=shift.pk).update(
            business_date=F("business_date") - back,
            planned_start_at=F("planned_start_at") - back,
            planned_end_at=F("planned_end_at") - back,
            created_at=F("created_at") - back,
        )
    shift.refresh_from_db()
    return shift


def settle() -> None:
    with connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute("SET CONSTRAINTS ALL DEFERRED")


@contextmanager
def refuses(reason: R7, **fields: Any) -> Iterator[None]:
    with pytest.raises(AleekhanError) as exc:
        yield
    assert exc.value.errors, exc.value
    assert exc.value.errors[0].code == str(reason), exc.value.errors
    assert str(exc.value.code) == str(REASON_CODE[reason])


def figures(book: Any, name: Callable[[Any], Any] = lambda o: o) -> Mapping[str, Any]:
    """Everything of a book that has a meaning outside of it, free of its internal numbers."""

    def op(o: Any) -> str:
        return str(name(o))

    def edges(c: Any) -> list[Any]:
        return sorted((op(p), op(s), n) for (p, s), n in c.items() if n)

    def batch(b: Any) -> tuple[Any, ...]:
        live = b.merged_into is None
        ends = (b.finished, b.attainable, book.receivable(b.id)) if live else None
        stock = sorted((op(o), str(x), n) for (o, x), n in b.stock.items() if n)
        replaced = sorted((op(o), n) for o, n in b.replaced.items() if n)
        lost = (edges(b.withdrawn), edges(b.replaced_withdrawn))
        return (str(b.kind), b.planned, str(ends), str(b.source_id), stock, replaced, lost)

    def source(s: Any) -> str:
        return str(book.batches[s.batch].source_id)

    counted = {o for b in book.batches for o in b.route.m}
    return {
        "closed": book.closed,
        "batches": sorted(batch(b) for b in book.batches),
        "entries": sorted((op(e.op), str(e.kind), e.qty, e.id in book.reversed) for e in book.entries),
        "submissions": sorted(
            (op(s.op), s.no, s.qty, s.origin, s.is_final_gate, source(s)) for s in book.submissions
        ),
        "reworks": sorted(
            (op(w.op), w.origin, w.qty, w.returned, w.scrapped, str(w.state)) for w in book.reworks
        ),
        "requests": sorted((op(q.op), sum(n for _, n in q.takes), str(q.state)) for q in book.replacements),
        "receipts": sorted((str(r.id), r.qty, r.reversal is None) for r in book.receipts.values()),
        "reversals": sorted(str(d) for d in book.disposition_reversals),
        "credit": sorted((op(o), book.creditable_first_pass(o)) for o in counted),
    }


def cancel_line(serial_id: uuid.UUID, caller: Caller) -> None:
    """The order line and its serial cancelled together. After the release to planning the services and the
    guards of PHASE_02 refuse that until a decision allows it (``CANCEL_AFTER_RELEASE``), so the line is
    written without them; the serial goes through its own service and lock."""
    with unit_of_work(caller.context(None)) as uow:
        with as_owner():
            CustomerOrderLine.objects.filter(serial_id=serial_id).update(
                status="CANCELLED", cancel_reason="synthetic"
            )
        cancel_serial(uow, serial_id, reason="synthetic")
