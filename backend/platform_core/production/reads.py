"""Reads of Production for other phases (07.3 part B, discovery section 15): caller first, permission-checked,
a record out of scope is "not found", and no personal field. Every figure of one answer comes from one SQL
statement over the functions of 0701, so it is one consistent moment without a lock; tests compare them with
the engine."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass

from django.db import connection

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound

from .models import ProductionDowntime
from .p7common import authorize, batch_scope, line_scope, visible_lines

BATCH_READ = "production.batch.read"
DOWNTIME_READ = "production.downtime.read"


@dataclass(frozen=True)
class BatchFigures:
    work_batch_id: uuid.UUID
    work_order_id: uuid.UUID
    serial_id: uuid.UUID
    batch_kind: str
    status: str
    planned_qty: int
    attainable_qty: int
    finished_qty: int
    fg_net_received_qty: int
    fg_settled_qty: int
    merged_into_id: uuid.UUID | None

    @property
    def receivable_qty(self) -> int:
        return self.finished_qty - self.fg_net_received_qty - self.fg_settled_qty


@dataclass(frozen=True)
class WipRow:
    """``ready_qty``: units the operation may still take in (``wip_ready_qty`` of the contract)."""

    work_batch_id: uuid.UUID
    serial_id: uuid.UUID
    batch_operation_id: uuid.UUID
    opc_operation_id: uuid.UUID
    line_id: uuid.UUID | None
    station_id: uuid.UUID | None
    ready_qty: int
    rework_open_qty: int
    qc_undecided_qty: int
    qc_held_qty: int


@dataclass(frozen=True)
class OpenDowntime:
    production_downtime_id: uuid.UUID
    line_id: uuid.UUID
    station_id: uuid.UUID | None
    reason_code_id: uuid.UUID
    machine_downtime_id: uuid.UUID | None
    started_at: dt.datetime


def batch_status(caller: Caller, work_batch_id: uuid.UUID) -> BatchFigures:
    authorize(caller, BATCH_READ, batch_scope(work_batch_id))
    with connection.cursor() as cur:
        cur.execute(
            "SELECT id, work_order_id, serial_id, batch_kind, status, planned_qty, "
            "CASE WHEN status = 'MERGED' THEN 0 ELSE phase07_attainable(id) END, phase07_finished(id), "
            "phase07_net_received(id), phase07_settled(id, NULL), merged_into_id "
            "FROM production_work_batch WHERE id = %s",
            [work_batch_id],
        )
        row = cur.fetchone()
    if row is None:
        raise NotFound()
    return BatchFigures(*row)


def receivable_quantity(caller: Caller, work_batch_id: uuid.UUID) -> int:
    """What finished goods may still receive of this batch."""
    return batch_status(caller, work_batch_id).receivable_qty


_WIP = """
WITH b AS MATERIALIZED (
    SELECT w.id, w.serial_id, w.planned_qty FROM production_work_batch w
     WHERE w.status NOT IN ('PLANNED', 'MATERIAL_READY', 'MERGED', 'CANCELLED', 'SCRAPPED', 'FG_RECEIVED')
       AND (%(serial)s::uuid IS NULL OR w.serial_id = %(serial)s::uuid)),
f AS MATERIALIZED (
    SELECT b.id AS batch, b.serial_id, b.planned_qty, x.* FROM b, LATERAL phase07_figures(b.id) x),
r AS (
    SELECT f.batch, f.serial_id, f.op, f.opc, f.pos,
           least(f.planned_qty * f.m + f.extra,
                 (SELECT min(div(((p.good - e.withdrawn_qty) * f.m)::numeric, p.m::numeric))
                    FROM production_batch_route_edge e JOIN f p ON p.op = e.predecessor_id
                   WHERE e.successor_id = f.op))::bigint - f.intake AS ready
      FROM f)
SELECT r.batch, r.serial_id, r.op, r.opc, o.line_id, o.station_id, r.ready,
       COALESCE(sum(w.qty) FILTER (WHERE w.bucket = 'REWORK'), 0)::bigint,
       COALESCE(sum(w.qty) FILTER (WHERE w.bucket = 'QC_UNDECIDED'), 0)::bigint,
       COALESCE(sum(w.qty) FILTER (WHERE w.bucket = 'QC_HELD'), 0)::bigint
  FROM r JOIN production_batch_operation o ON o.id = r.op
  LEFT JOIN production_wip_balance w ON w.batch_operation_id = r.op
 WHERE (%(line)s::uuid IS NULL OR o.line_id = %(line)s::uuid)
   AND (%(station)s::uuid IS NULL OR o.station_id = %(station)s::uuid)
 GROUP BY r.batch, r.serial_id, r.op, r.opc, r.pos, o.line_id, o.station_id, r.ready
HAVING r.ready > 0
    OR COALESCE(sum(w.qty) FILTER (WHERE w.bucket IN ('REWORK', 'QC_UNDECIDED', 'QC_HELD')), 0) > 0
 ORDER BY r.batch, r.pos
"""


def open_wip(
    caller: Caller,
    *,
    serial_id: uuid.UUID | None = None,
    line_id: uuid.UUID | None = None,
    station_id: uuid.UUID | None = None,
) -> list[WipRow]:
    """Where units of started batches stand. Lines outside the scope of the caller are left out; asking for
    one by its id is "not found"."""
    if line_id is not None:
        authorize(caller, BATCH_READ, line_scope(line_id))
    with connection.cursor() as cur:
        cur.execute(_WIP, {"serial": serial_id, "line": line_id, "station": station_id})
        rows = [WipRow(*r) for r in cur.fetchall()]
    seen = visible_lines(caller, BATCH_READ, [r.line_id for r in rows])
    return [r for r in rows if r.line_id in seen]


def open_downtimes(caller: Caller, *, line_id: uuid.UUID | None = None) -> list[OpenDowntime]:
    """Line stops that are still open. Machine stops come from the read of Maintenance (PHASE_05)."""
    rows = ProductionDowntime.objects.filter(status="OPEN").order_by("started_at", "pk")
    if line_id is not None:
        authorize(caller, DOWNTIME_READ, line_scope(line_id))
        rows = rows.filter(line_id=line_id)
    found = list(rows)
    seen = visible_lines(caller, DOWNTIME_READ, [r.line_id for r in found])
    return [
        OpenDowntime(r.pk, r.line_id, r.station_id, r.reason_code_id, r.machine_downtime_id, r.started_at)
        for r in found
        if r.line_id in seen
    ]
