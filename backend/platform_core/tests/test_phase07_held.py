"""DEC-150 (a): a piece Quality holds stops nothing but itself. Work on the other pieces of the batch goes on;
the held one is never worked on, handed over, received or shown as available. A hold of the whole batch or of
one of its material lots stops the work as before (TC13). Synthetic data, doubles for the other phases."""

from __future__ import annotations

from typing import Any

import pytest

from platform_core.production import batches, floor, preview, reads, transfers
from platform_core.production import figures as fig
from platform_core.production import models as m
from platform_core.production.book import Line, Outcome, Source
from platform_core.production.refusals import R7
from platform_core.production.start import Hold

from .phase07_floor import Doubles, doubles, key, new_line, refuses, supervisor
from .phase07_plant import Plant
from .test_phase07_floor_services import CHAIN, begin, count, hand_in, pause
from .test_phase07_orders import rows, uid

__all__ = ["doubles"]
pytestmark = pytest.mark.django_db


class Shop(Plant):
    """6 planned, 4 cut and submitted: ``held`` of them on hold, ``free`` released, the rest undecided."""

    def __init__(self, held: int, free: int) -> None:
        super().__init__(CHAIN)
        self.running(6)
        self.cutting = begin(self)
        count(self, self.cutting, 4)
        self.sub = hand_in(self, 4)
        parts = [(Outcome.HOLD, held), (Outcome.RELEASED, free)]
        self.decide(*[Line(o, Source.UNDECIDED, n) for o, n in parts if n])

    def decide(self, *parts: Line) -> None:
        from .phase07_floor import Floor

        Floor.do(self, lambda b: b.apply_disposition(0, uid(), list(parts)))  # type: ignore[arg-type]

    def shown(self, name: str) -> tuple[int, tuple[str, ...]]:
        """Units ready for the operation and what stops it, as the screens show them."""
        ops = m.BatchOperation.objects.select_related(
            "work_batch__work_order__technical_package", "work_batch__serial"
        ).filter(work_batch=self.batch())
        found = fig.operation_figures([self.batch().pk])
        op = self.op(name).pk
        return found[op].ready, preview.start_blockers(self.pm, list(ops), found)[op]


def test_held_pieces_stop_neither_a_start_nor_a_resume(doubles: Doubles) -> None:
    p = Shop(held=1, free=2)
    a = pause(p, p.cutting)
    again = floor.resume_activity(p.operator, a.pk, expected_version=a.row_version)
    assert again.state == "RUNNING"
    count(p, again, 2)  # the two that were not cut yet
    assert p.shown("pack") == (2, ())
    pack = begin(p, "pack")
    before = rows()
    with refuses(R7.OUTPUT_EXCEEDS_INPUT):  # the third is held, the fourth undecided
        count(p, pack, 3)
    assert rows() == before
    count(p, pack, 2)
    assert reads.receivable_quantity(p.sup, p.batch().pk) == 2


def test_held_pieces_alone_are_no_work(doubles: Doubles) -> None:
    p = Shop(held=4, free=0)
    assert p.shown("pack") == (0, (str(R7.OUTPUT_EXCEEDS_INPUT),))
    with refuses(R7.OUTPUT_EXCEEDS_INPUT):
        begin(p, "pack")
    assert reads.receivable_quantity(p.sup, p.batch().pk) == 0
    p.decide(Line(Outcome.RELEASED, Source.HELD, 1))  # Quality lets one go
    assert p.shown("pack") == (1, ())
    count(p, begin(p, "pack"), 1)


def test_held_pieces_are_not_handed_over(doubles: Doubles) -> None:
    p, far = Shop(held=1, free=2), new_line()
    batch = p.batch()
    batches.assign_batch_line(
        p.pm,
        batch.pk,
        line_id=far.pk,
        batch_operation_ids=p.op_ids(["pack"]),
        expected_version=batch.row_version,
        reason="synthetic",
    )

    def give(n: int) -> m.BatchTransfer:
        return transfers.propose_transfer(p.sup, batch.pk, to_line_id=far.pk, qty=n, idempotency_key=key())

    with refuses(R7.COMPLETE_SETS_EXCEEDED):
        give(3)
    t = give(2)
    transfers.receive_transfer(supervisor(far), t.pk, received_qty=2, expected_version=t.row_version)
    worker, _ = p.person(far)
    pack = begin(p, "pack", caller=worker)
    with refuses(R7.OUTPUT_EXCEEDS_INPUT):
        count(p, pack, 3, caller=worker)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"hold": Hold.ON_HOLD}, R7.BATCH_ON_QUALITY_HOLD),
        ({"hold": Hold.UNKNOWN}, R7.QUALITY_HOLD_UNKNOWN),
        ({"lot_holds": {uid(): Hold.ON_HOLD}}, R7.LOT_ON_QUALITY_HOLD),
        ({"material": False}, R7.MATERIAL_NOT_ACCEPTED),
    ],
)
def test_tc13_a_hold_of_the_batch_or_a_lot_or_missing_material_still_stops(
    doubles: Doubles, change: dict[str, Any], reason: R7
) -> None:
    p = Shop(held=1, free=2)
    a = pause(p, p.cutting)
    for name, value in change.items():
        setattr(doubles, name, value)
    before = rows()
    with refuses(reason):
        begin(p, "pack")
    with refuses(reason):
        floor.resume_activity(p.operator, a.pk, expected_version=a.row_version)
    assert rows() == before
    assert p.shown("pack")[1] == (str(reason),)
