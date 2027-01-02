"""What the warehouse asks another module (PHASE_08 / 08.3c, agreed with PHASE_06): Quality, before a hold of
a lot is ended (DEC-151 APPROVED: no release without a recorded inspection).

Quality connects itself at start-up (``PlatformCoreConfig.ready``); the warehouse never imports it. Not
connected = no release, the safe side. The database refuses the same for every other writer (0807, 0809,
0810).

Second question: which lots carry the mark "without standard" (DEC-156); every reader of a lot sees it.

Third question: which remnants stop with a lot that is held or rejected (DEC-170).

Fourth question, PROVISIONAL by DEC-068: which released lots a count made larger, so that they are put on hold
(DEC-162)."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Refusal:
    detail: str  # what is missing, and whose rule it is; no content of the inspection
    own_work: bool = False  # this person may not do it, another one may
    cause: str = ""  # machine name of the missing thing; the second entry of ``errors`` (REV-1401)


class InspectionPort(Protocol):
    def refusal(
        self, *, material_lot_id: uuid.UUID, quality_hold_id: uuid.UUID, disposition: str, person: uuid.UUID
    ) -> Refusal | None: ...

    def without_standard(self, material_lot_ids: Iterable[uuid.UUID]) -> frozenset[uuid.UUID]:
        """Which of these lots were released without an approved standard of their material (DEC-156)."""
        ...

    def remnants_to_stop(self, material_lot_id: uuid.UUID) -> Mapping[uuid.UUID, str]:
        """The free remnants in the store of a lot that was just held or rejected, at any depth, each with the
        reason of its own hold (DEC-170)."""
        ...

    def raised_by_count(self, cycle_count_id: uuid.UUID) -> Mapping[uuid.UUID, str]:
        """Released lots that the posted count made larger and that need a new inspection, each with the
        reason of its hold (DEC-162, PROVISIONAL by DEC-068)."""
        ...


_inspection: InspectionPort | None = None


def connect(inspection: InspectionPort) -> None:
    global _inspection
    _inspection = inspection


def inspection() -> InspectionPort | None:
    return _inspection


@contextmanager
def connected(port: InspectionPort | None) -> Iterator[None]:
    """Exactly ``port`` for the duration of the block (tests)."""
    global _inspection
    before, _inspection = _inspection, port
    try:
        yield
    finally:
        _inspection = before
