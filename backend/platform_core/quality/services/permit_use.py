"""Use of a deviation permit at dispatch (agreed with PHASE_09, INV-09-11). PHASE_09 calls :func:`book_use`
once per shipment with all its lines, inside its own transaction and before it locks its stock balance.
Quality locks the release records and then the permits, each ascending; never an order line or a stock
balance.

Every shipped piece of a record that names a permit is booked, also when the order asks for a lower grade by
now (REV-1313: a technical choice of this step, not an employer decision); without the entry these pieces
could never come back."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from platform_core.authz.policy import Caller

from .. import inputs
from ..commands import Command
from ..models import QualityDeviationPermit
from ..product_models import QualityDeviationPermitUse, QualityReleaseRecord
from ..refusals import R8, refuse
from . import returns


def book_use(
    caller: Caller, *, lines: Sequence[Any], request_id: uuid.UUID | None = None
) -> tuple[uuid.UUID, ...]:
    """``lines``: ``{shipment_line_id, release_record_id, quantity}``. A line whose record names no permit is
    left out. The same line again returns the same entry; another quantity is refused."""
    wanted: dict[tuple[uuid.UUID, uuid.UUID], int] = {}
    for n, r in enumerate(inputs.rows(lines, "lines", ("shipment_line_id", "release_record_id", "quantity"))):
        at = f"lines[{n}]"
        key = (
            inputs.ident(r.get("release_record_id"), f"{at}.release_record_id"),
            inputs.ident(r.get("shipment_line_id"), f"{at}.shipment_line_id"),
        )
        if key in wanted:
            refuse(R8.INVALID, field=at, detail="a line and record twice")
        wanted[key] = inputs.integer(r.get("quantity"), f"{at}.quantity")

    def work(c: Command) -> tuple[tuple[uuid.UUID, ...], bool]:
        records = c.lock_all(QualityReleaseRecord, (record for record, _line in wanted))
        named = {pk: r.deviation_permit_id for pk, r in records.items() if r.deviation_permit_id is not None}
        permits = c.lock_all(QualityDeviationPermit, named.values())
        out, wrote = [], set()
        for (record, line), qty in sorted(wanted.items()):
            permit = named.get(record)
            if permit is None:
                continue
            old = QualityDeviationPermitUse.objects.filter(
                permit_id=permit, release_record_id=record, shipment_line_id=line, entry_kind="USE"
            ).first()
            if old is None:
                old = c.add(
                    QualityDeviationPermitUse,
                    permit_id=permit,
                    release_record_id=record,
                    shipment_line_id=line,
                    entry_kind="USE",
                    quantity=qty,
                    booked_by_id=c.by,
                )
                wrote.add(permit)
            elif old.quantity != qty:
                refuse(
                    R8.INVALID, field="lines", detail="this shipment line was booked with another quantity"
                )
            out.append(old.pk)
        for pk in sorted(wrote):
            p = permits[pk]
            payload = {"id": str(p.pk), "serial_id": str(p.serial_id), "state": p.state}
            c.record(p, "quality.deviation_permit", "book_use", "use_booked", payload=payload)
        return tuple(out), bool(wrote)

    return returns.joined(caller, "bookPermitUse", request_id, work)
