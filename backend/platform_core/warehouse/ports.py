"""What the warehouse asks another module (PHASE_08 / 08.3c, agreed with PHASE_06): Quality, before a hold of
a lot is ended (DEC-151 APPROVED: no release without a recorded inspection).

Quality connects itself at start-up (``PlatformCoreConfig.ready``); the warehouse never imports it. Not
connected = no release, the safe side. The database refuses the same for every other writer (0807)."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Refusal:
    detail: str  # what is missing, and whose rule it is; no content of the inspection
    own_work: bool = False  # this person may not do it, another one may


class InspectionPort(Protocol):
    def refusal(
        self, *, material_lot_id: uuid.UUID, quality_hold_id: uuid.UUID, disposition: str, person: uuid.UUID
    ) -> Refusal | None: ...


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
