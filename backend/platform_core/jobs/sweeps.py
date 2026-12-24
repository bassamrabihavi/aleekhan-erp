"""One run of a sweep over due records (PHASE_10 / 10.6).

A sweep reads the keys of the due records page by page and handles each key in a transaction of its own. A
failing key does not stop the others: it is logged with its id and the type of the error, never with a
message, and the run ends with :class:`SweepIncomplete`, so its job is FAILED and is tried again later.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from typing import Any, Final

from django.db.models import QuerySet

from platform_core.engine.errors import EngineContractError

logger = logging.getLogger(__name__)
PAGE: Final = 500
PHASE10_TYPES: Final = ("pay_effect_sweep", "certificate_expiry_sweep", "quote_expiry_sweep")


class SweepIncomplete(EngineContractError):
    """Some records could not be handled; all others were. Ids and counts only."""

    job_error_code = "SWEEP_INCOMPLETE"

    def __init__(self, written: int, failed: tuple[uuid.UUID, ...]) -> None:
        super().__init__(f"{written} rows written, {len(failed)} records failed")
        self.written = written
        self.failed = failed


class Sweep:
    """Called once per page, as ``jobs.service.run_job`` does between two checkpoints: returns the number of
    keys it handled, 0 at the end. ``due(after)`` gives the due keys above ``after`` in ascending order and
    ``apply`` the number of rows it wrote, 0 when another run was first."""

    def __init__(
        self,
        what: str,
        due: Callable[[uuid.UUID | None], QuerySet[Any, uuid.UUID]],
        apply: Callable[[uuid.UUID], int],
        *,
        page: int = PAGE,
        incomplete: type[SweepIncomplete] = SweepIncomplete,
    ) -> None:
        self.what, self.due, self.apply = what, due, apply
        self.page, self.incomplete = page, incomplete
        self.after: uuid.UUID | None = None
        self.written = 0
        self.failed: list[uuid.UUID] = []

    def __call__(self) -> int:
        keys = list(self.due(self.after)[: self.page])
        for key in keys:
            try:
                self.written += self.apply(key)
            except Exception as exc:
                logger.error("sweep %s: record %s failed: %s", self.what, key, type(exc).__name__)
                self.failed.append(key)
            self.after = key
        if not keys and self.failed:
            raise self.incomplete(self.written, tuple(self.failed))
        return len(keys)

    def run(self) -> int:
        while self():
            pass
        return self.written
