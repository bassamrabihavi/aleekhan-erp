"""Is the process that works on a run still there? (PHASE_11 / 11.6)

A runner holds a PostgreSQL session lock (``pg_try_advisory_lock``) on its run from before the run is RUNNING
until it has ended. PostgreSQL frees the lock when the session ends: exit, crash, ``kill -9``, lost
connection. So:

* **lock held**: the process, or the statement it sent, is still working. The run is left alone however long
  it takes. Nothing here stops a process (DEC-024: safe stop only).
* **lock free and the lease has passed**: nobody can finish the run. A RUNNING run is never taken over, so it
  stays dead and a sweep may close it. The lease only covers a runner that lost its connection or runs an
  older version without the lock.

**The exception.** A process can lose its database session and live on: Django opens a new one, and the
locks are gone. :func:`keep` takes the lock again at the next checkpoint (housekeeping batch, step of a
question, sign of a runner). Between the loss and that checkpoint the run looks dead, and if its lease passes
in this time a sweep closes it although the process lives. A simulation has no checkpoint; it computes in one
transaction and fails with it.

A free lock is never enough alone to change a row: every sweep checks the state again under the row lock, and
a late runner that finds its run closed changes nothing. The lock lives in the server that holds the data; it
does not work through a pooler that shares sessions (none is used).
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from typing import Final

from django.db import Error, connections

logger = logging.getLogger(__name__)
JOB_RUN: Final = "job_run"
SIMULATION: Final = "rule_simulation"
AI_REQUEST: Final = "ai_request"
RUNNER: Final = "runner"


def _key(kind: str, pk: uuid.UUID) -> int:
    digest = hashlib.sha256(f"aleekhan.run_owner:{kind}:{pk}".encode()).digest()
    return int.from_bytes(digest[:8], "big", signed=True)


@contextmanager
def owning(kind: str, pk: uuid.UUID, *, using: str = "default") -> Iterator[bool]:
    """Hold the lock of one run. Yields ``False`` when another process has it."""
    key = _key(kind, pk)
    with connections[using].cursor() as cur:
        cur.execute("SELECT pg_try_advisory_lock(%s)", [key])
        row = cur.fetchone()
    mine = bool(row and row[0])
    try:
        yield mine
    finally:
        if mine:
            try:
                with connections[using].cursor() as cur:
                    cur.execute("SELECT pg_advisory_unlock(%s)", [key])
            except Error:  # the session is gone, and its locks with it
                logger.warning("the lock of a run was not released", extra={"run_kind": kind})


def keep(kind: str, pk: uuid.UUID) -> bool:
    """At a checkpoint: hold the lock, again after a lost session. ``False``: another process has it."""
    key = _key(kind, pk)
    with connections["default"].cursor() as cur:
        cur.execute(
            "SELECT CASE WHEN EXISTS (SELECT 1 FROM pg_locks WHERE locktype = 'advisory' AND objsubid = 1"
            " AND granted AND pid = pg_backend_pid() AND (classid::bigint << 32) | objid::bigint = %s)"
            " THEN true ELSE pg_try_advisory_lock(%s) END",
            [key, key],
        )
        row = cur.fetchone()
    return bool(row and row[0])


def each(kind: str, pks: Iterable[uuid.UUID], close: Callable[[uuid.UUID], int]) -> tuple[int, int]:
    """A sweep row by row: ``(done, failed)``. A row that cannot be closed is logged, the rest goes on."""
    done = failed = 0
    for pk in pks:
        try:
            done += close(pk)
        except Exception:  # type and frames only
            logger.warning("a run was not closed", exc_info=True, extra={"run_kind": kind, "run_id": str(pk)})
            failed += 1
    return done, failed


def owned(kind: str, pks: Iterable[uuid.UUID], *, using: str = "default") -> set[uuid.UUID]:
    """Those of ``pks`` whose process is alive. Only reads ``pg_locks``; takes no lock."""
    by_key = {_key(kind, pk): pk for pk in pks}
    if not by_key:
        return set()
    with connections[using].cursor() as cur:
        cur.execute(
            "SELECT (l.classid::bigint << 32) | l.objid::bigint FROM pg_locks l"
            " JOIN pg_database d ON d.oid = l.database AND d.datname = current_database()"
            " WHERE l.locktype = 'advisory' AND l.objsubid = 1 AND l.granted"
        )
        held = {row[0] for row in cur.fetchall()}
    return {pk for key, pk in by_key.items() if key in held}
