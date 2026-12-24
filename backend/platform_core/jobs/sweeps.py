"""One run of a sweep over due records (PHASE_10 / 10.6).

A sweep reads the keys of the due records page by page and handles each key in a transaction of its own. A
failing key does not stop the others: it is logged with its id and the type of the error, never with a
message, and gets an audit row (:data:`RECORD_FAILED`). From these rows :func:`failures` tells how often and
when a record failed, so each one has a waiting time of its own (``jobs.phase10``). A run that leaves a failed
record behind, also one it did not try again yet, ends with :class:`SweepIncomplete`: its job is FAILED.
"""

from __future__ import annotations

import datetime as dt
import logging
import uuid
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Final

from django.db.models import QuerySet

from platform_core.engine.context import Actor, RequestContext
from platform_core.engine.errors import EngineContractError
from platform_core.engine.uow import unit_of_work
from platform_core.models import AuditEvent, AuditOutcome

logger = logging.getLogger(__name__)
PAGE: Final = 500
PHASE10_TYPES: Final = ("pay_effect_sweep", "certificate_expiry_sweep", "quote_expiry_sweep")
RECORD_FAILED: Final = "platform.ops.job.record_failed"
RESOURCE: Final = "platform.job_record"


class SweepIncomplete(EngineContractError):
    """Some records could not be handled; all others were. Ids and counts only."""

    job_error_code = "SWEEP_INCOMPLETE"

    def __init__(self, written: int, failed: tuple[uuid.UUID, ...]) -> None:
        super().__init__(f"{written} rows written, {len(failed)} records failed")
        self.written = written
        self.failed = failed


def failures(
    keys: Sequence[uuid.UUID], *, since: Mapping[uuid.UUID, dt.datetime], using: str = "default"
) -> dict[uuid.UUID, list[dt.datetime]]:
    """The times at which each record failed, oldest first; only those after ``since`` where it is given."""
    out: dict[uuid.UUID, list[dt.datetime]] = defaultdict(list)
    rows = AuditEvent.objects.using(using).filter(
        action=RECORD_FAILED, resource_type=RESOURCE, resource_id__in=[str(k) for k in keys]
    )
    for text, at in rows.order_by("occurred_at").values_list("resource_id", "occurred_at"):
        key = uuid.UUID(text)
        if key not in since or at > since[key]:
            out[key].append(at)
    return dict(out)


class Sweep:
    """Called once per page, as ``jobs.service.run_job`` does between two checkpoints: returns the number of
    keys it handled, 0 at the end. ``due(after)`` gives the due keys above ``after`` in ascending order and
    ``apply`` the number of rows it wrote, 0 when another run was first. The keys in ``skip`` are not tried
    in this run and count as failed."""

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
        self.skip: frozenset[uuid.UUID] = frozenset()
        self.after: uuid.UUID | None = None
        self.written = 0
        self.failed: list[uuid.UUID] = []

    def __call__(self) -> int:
        keys = list(self.due(self.after)[: self.page])
        for key in keys:
            if key in self.skip:
                self.failed.append(key)
            else:
                self._try(key)
            self.after = key
        if not keys:
            self.close()
        return len(keys)

    def _try(self, key: uuid.UUID) -> None:
        try:
            self.written += self.apply(key)
        except Exception as exc:
            error = type(exc).__name__
            logger.error("sweep %s: record %s failed: %s", self.what, key, error)
            self.failed.append(key)
            with unit_of_work(RequestContext(Actor.system()), require_event=False) as uow:
                uow.audit(
                    action=RECORD_FAILED,
                    resource_type=RESOURCE,
                    resource_id=str(key),
                    outcome=AuditOutcome.FAILED,
                    after={"sweep": self.what, "error": error},
                )

    def close(self) -> None:
        """The end of the run, also when ``run_job`` stops it at its limit of pages."""
        if self.failed:
            raise self.incomplete(self.written, tuple(self.failed))

    def run(self) -> int:
        while self():
            pass
        return self.written
