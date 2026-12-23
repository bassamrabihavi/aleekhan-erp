"""Figures of batches and operations for lists (07.4): one statement for a whole page, over the functions of
0701 (tests compare them with the engine). Nothing here checks a permission: the caller filters the records
first and asks only for what he may see."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Final

from django.db import connection, transaction

QUIET: Final = frozenset(
    {"PLANNED", "MATERIAL_READY", "MERGED", "CANCELLED", "SCRAPPED", "FG_RECEIVED"}
)  # nothing begun, or nothing left


@contextmanager
def one_moment() -> Iterator[None]:
    """Several statements that see the same moment (read only). Inside an open transaction it only reads."""
    if connection.in_atomic_block:
        yield
        return
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        yield


@dataclass(frozen=True)
class OpFigures:
    """Names of the contract: ``limit`` = input_limit_qty, ``out`` = good or released units. ``ceiling`` = the
    whole job of the operation (planned and replaced units); ``first``: no operation before it."""

    work_batch_id: uuid.UUID
    batch_operation_id: uuid.UUID
    opc_operation_id: uuid.UUID
    units_per_output: int
    is_final: bool
    first: bool
    limit: int
    ceiling: int
    intake: int
    out: int
    scrap: int
    withdrawn: int
    rework: int
    undecided: int
    held: int

    @property
    def ready(self) -> int:
        return self.limit - self.intake


@dataclass(frozen=True)
class BatchSums:
    attainable: int
    finished: int
    received: int
    settled: int

    @property
    def receivable(self) -> int:
        return self.finished - self.received - self.settled


_OPERATIONS: Final = """
WITH b AS MATERIALIZED (
    SELECT id, planned_qty::bigint AS planned, status IN ('MERGED', 'CANCELLED') AS gone
      FROM production_work_batch WHERE id = ANY(%s::uuid[])),
f AS MATERIALIZED (SELECT b.id AS batch, b.planned, b.gone, x.* FROM b, LATERAL phase07_figures(b.id) x),
g AS (
    SELECT e.successor_id AS op,
           min(div(((p.good - e.withdrawn_qty) * s.m)::numeric, p.m::numeric))::bigint AS given,
           max(ceil((e.withdrawn_qty * s.m)::numeric / p.m))::bigint AS withdrawn
      FROM production_batch_route_edge e
      JOIN f p ON p.op = e.predecessor_id JOIN f s ON s.op = e.successor_id
     GROUP BY e.successor_id),
w AS (
    SELECT batch_operation_id AS op, sum(qty) FILTER (WHERE bucket = 'REWORK') AS rework,
           sum(qty) FILTER (WHERE bucket = 'QC_UNDECIDED') AS undecided,
           sum(qty) FILTER (WHERE bucket = 'QC_HELD') AS held
      FROM production_wip_balance WHERE batch_operation_id IN (SELECT op FROM f) GROUP BY batch_operation_id)
SELECT f.batch, f.op, f.opc, f.m, f.final, g.op IS NULL,
       CASE WHEN f.gone THEN 0 ELSE least(f.planned * f.m + f.extra, g.given) END,
       CASE WHEN f.gone THEN 0 ELSE f.planned * f.m + f.extra END,
       f.intake, f.good, f.scrap, COALESCE(g.withdrawn, 0),
       COALESCE(w.rework, 0)::bigint, COALESCE(w.undecided, 0)::bigint, COALESCE(w.held, 0)::bigint
  FROM f LEFT JOIN g ON g.op = f.op LEFT JOIN w ON w.op = f.op
 ORDER BY f.batch, f.pos
"""


def operation_figures(batch_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, OpFigures]:
    """By batch operation, in the order of the route. Skipped operations and times without pieces (SETUP) have
    no figures."""
    if not batch_ids:
        return {}
    with connection.cursor() as cur:
        cur.execute(_OPERATIONS, [list(batch_ids)])
        return {r[1]: OpFigures(*r) for r in cur.fetchall()}


def by_batch(figures: dict[uuid.UUID, OpFigures]) -> dict[uuid.UUID, list[OpFigures]]:
    out: dict[uuid.UUID, list[OpFigures]] = defaultdict(list)
    for f in figures.values():
        out[f.work_batch_id].append(f)
    return out


def batch_sums(batch_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, BatchSums]:
    if not batch_ids:
        return {}
    with connection.cursor() as cur:
        cur.execute(
            "SELECT id, CASE WHEN status = 'MERGED' THEN 0 ELSE phase07_attainable(id) END, "
            "COALESCE(phase07_finished(id), 0), phase07_net_received(id), phase07_settled(id, NULL) "
            "FROM production_work_batch WHERE id = ANY(%s::uuid[])",
            [list(batch_ids)],
        )
        return {r[0]: BatchSums(*r[1:]) for r in cur.fetchall()}


def complete_sets(operations: Collection[OpFigures]) -> tuple[int, uuid.UUID | None]:
    """Whole output units for which every part has left its first operation, used ones included; and the first
    operation that limits them (``None`` when no part is scarcer than another). Which operations are "cutting"
    is not recorded anywhere (F-2), therefore the first operation of every part counts."""
    sets = [(f.out // f.units_per_output, f.batch_operation_id) for f in operations if f.first]
    if not sets:
        return 0, None
    least = min(n for n, _ in sets)
    scarce = [op for n, op in sets if n == least]
    return least, scarce[0] if len(scarce) < len(sets) else None


def has_open_wip(status: str, operations: Collection[OpFigures]) -> bool:
    """As ``reads.open_wip``: units of a batch that was begun still stand somewhere."""
    return status not in QUIET and any(f.ready > 0 or f.rework or f.undecided or f.held for f in operations)


def lost_after_receipt(work_order_id: uuid.UUID) -> int:
    with connection.cursor() as cur:
        cur.execute("SELECT phase07_lost_after_receipt(%s)", [work_order_id])
        return int(cur.fetchone()[0])
