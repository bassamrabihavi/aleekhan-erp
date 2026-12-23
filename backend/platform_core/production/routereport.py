"""What ``getWorkOrderRouteCheck`` shows (07.4): the check of the release, told with ids. A route that cannot
be released is an answer here, not an error."""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Final

from platform_core.authz.policy import Caller
from platform_core.engine.errors import AleekhanError

from .models import WorkOrder
from .orders import READ, _find, _package
from .p7common import authorize, order_scope
from .refusals import reason_of
from .route import Decision, RefusedChoice, UnitKind, Warning7, check_release
from .separate import SeparateLine
from .store import read_route_facts

_NAMED: Final = re.compile(r"(operation|node|pair):([0-9a-f-]{36})(?::([0-9a-f-]{36}))?")
_NODES: Final = frozenset({Warning7.LEFT_RIGHT_NOT_SEPARATE, Warning7.PART_WITHOUT_OPERATION})


@dataclass(frozen=True)
class Named:
    """A reason or a warning with the operations and BOM nodes it speaks of."""

    code: str
    operation_ids: tuple[uuid.UUID, ...] = ()
    bom_node_ids: tuple[uuid.UUID, ...] = ()


@dataclass(frozen=True)
class RefusedReport:
    executed: tuple[uuid.UUID, ...]
    skipped: tuple[uuid.UUID, ...]
    why: Named


@dataclass(frozen=True)
class RouteReport:
    work_order_id: uuid.UUID
    technical_package_id: uuid.UUID | None = None
    opc_revision_id: uuid.UUID | None = None
    refusal: Named | None = None
    warnings: tuple[Named, ...] = ()
    derived_units: tuple[tuple[uuid.UUID, UnitKind, int], ...] = ()
    refused_choices: tuple[RefusedReport, ...] = ()
    all_choices_tried: bool = True
    questions: tuple[SeparateLine, ...] = ()


def _named(code: str, fields: Iterable[str]) -> Named:
    ops: dict[uuid.UUID, None] = {}
    nodes: dict[uuid.UUID, None] = {}
    for field in fields:
        if found := _NAMED.fullmatch(field):
            kind, *ids = found.groups()
            (nodes if kind == "node" else ops).update({uuid.UUID(x): None for x in ids if x})
    return Named(code, tuple(ops), tuple(nodes))


def _choice(c: RefusedChoice) -> RefusedReport:
    def of(d: Decision) -> tuple[Any, ...]:
        return tuple(o for o, x in c.decisions.items() if x == d)

    return RefusedReport(of(Decision.EXECUTE), of(Decision.SKIP), _named(c.reason, c.operations))


def _warnings(found: Iterable[tuple[Warning7, tuple[Any, ...]]]) -> tuple[Named, ...]:
    return tuple(Named(w, (), ids) if w in _NODES else Named(w, ids) for w, ids in found)


def route_warnings(order: WorkOrder) -> tuple[Warning7, ...]:
    """Of the pinned route, which passed the check when it was released."""
    if order.opc_revision_id is None or order.bom_revision_id is None:
        return ()
    facts = read_route_facts(order.opc_revision_id, order.bom_revision_id)
    return tuple(w for w, _ in check_release(facts, uom=order.uom_id).warnings)


def route_report(caller: Caller, work_order_id: Any) -> RouteReport:
    """The released package of a DRAFT order, afterwards the pinned one."""
    order = _find(work_order_id)
    authorize(caller, READ, order_scope(order.pk))
    pins = (order.technical_package_id, order.opc_revision_id, order.bom_revision_id)
    if order.opc_revision_id is None:
        try:
            package = _package(order)
        except AleekhanError as exc:
            return RouteReport(order.pk, refusal=_named(reason_of(exc), ()))
        pins = (package.pk, package.released_opc_revision_id, package.released_bom_revision_id)
    package_id, opc_id, bom_id = pins
    assert opc_id is not None and bom_id is not None
    try:
        facts = read_route_facts(opc_id, bom_id)
        found = check_release(facts, uom=order.uom_id)
    except AleekhanError as exc:
        why = _named(reason_of(exc), [e.field for e in exc.errors])
        return RouteReport(order.pk, package_id, opc_id, refusal=why)
    units: Any = found.units
    return RouteReport(
        order.pk,
        package_id,
        opc_id,
        warnings=_warnings(found.warnings),
        derived_units=tuple((o, k, found.multipliers[o]) for o, k in units.items()),
        refused_choices=tuple(_choice(c) for c in found.refused_choices),
        all_choices_tried=found.all_choices_tried,
        questions=found.separate,
    )
