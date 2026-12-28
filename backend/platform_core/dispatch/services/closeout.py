"""The delivery commitment of a serial (INV-09-07, DEC-020): it is closed exactly when its full quantity has
left the factory and no return of its shipments is open. Nobody closes or re-opens by hand. Every command that
changes these facts calls :func:`follow` at its end, under the locks of the order and its line; the commit
refuses a missing row and a serial or an order whose status does not follow."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass

from django.db import connection

from platform_core.product_identity.models import Serial

from .. import partners
from ..commands import Command
from ..delivery_models import CloseoutAction, CloseoutCause, DispatchSerialCloseout
from ..rules import SerialQuantities, delivery_status


@dataclass(frozen=True)
class Delivery:
    """The quantities of DISCOVERY s.6.2 and the open returns of one serial."""

    quantities: SerialQuantities
    open_returns: int


def deliveries(serial_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Delivery]:
    """The database function is the one definition of these sums."""
    with connection.cursor() as cur:
        cur.execute(
            "SELECT s, f.ordered, f.in_transit, f.delivered, f.open_returns, f.ever_shipped"
            " FROM unnest(%s::uuid[]) AS s, LATERAL public.phase09_serial_facts(s) AS f"
            " WHERE f.ordered IS NOT NULL",
            [sorted({str(s) for s in serial_ids})],
        )
        return {
            row[0]: Delivery(SerialQuantities(int(row[1]), int(row[2]), int(row[3]), row[5]), int(row[4]))
            for row in cur.fetchall()
        }


def last_row(serial_id: uuid.UUID) -> DispatchSerialCloseout | None:
    return DispatchSerialCloseout.objects.filter(serial_id=serial_id).order_by("-seq").first()


def follow(
    cmd: Command,
    serial_ids: Iterable[uuid.UUID],
    *,
    close: CloseoutCause | None = None,
    reopen: CloseoutCause | None = None,
    of: Iterable[uuid.UUID] | None = None,
) -> None:
    """Write CLOSE or REOPEN where the quantities ask for it, and bring the serial and its order along.
    ``close`` and ``reopen`` are what this command can cause, for the serials ``of`` (default: all).
    Any other change was made by a new ordered quantity, the only fact that is not ours."""
    touched = None if of is None else set(of)
    found = deliveries(serial_ids)
    for serial_id in sorted(found):
        d = found[serial_id]
        q = d.quantities
        status = delivery_status(q, open_returns=d.open_returns)
        if status is None:
            continue
        last = last_row(serial_id)
        closed = last is not None and last.action == CloseoutAction.CLOSE
        if (status == "CLOSED") != closed:
            action, cause = (CloseoutAction.REOPEN, reopen) if closed else (CloseoutAction.CLOSE, close)
            if touched is not None and serial_id not in touched:
                cause = None
            row = cmd.add(
                DispatchSerialCloseout,
                serial_id=serial_id,
                seq=last.seq + 1 if last else 1,
                action=action,
                cause=cause or CloseoutCause.ORDER_QTY_CHANGED,
                ordered_qty=q.ordered,
                in_transit_qty=q.in_transit,
                delivered_qty=q.delivered,
                open_returns=d.open_returns,
                triggered_by_id=cmd.by,
            )
            steps = [("reopen", "reopened")] if closed else [("deliver", "delivered"), ("close", "closed")]
            serial = Serial.objects.get(pk=serial_id)
            for verb, event in steps:
                cmd.record(
                    serial,
                    verb,
                    event,
                    what=("dispatch.serial", {"id": serial_id, "closeout_id": row.pk}),
                    new={"seq": row.seq, "cause": str(row.cause)},
                )
        partners.serial_delivery(cmd, serial_id, status)
