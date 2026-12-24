"""Is the process that works on a run still there? (PHASE_11 / 11.6)

A runner holds a PostgreSQL session lock (``pg_try_advisory_lock``) on its run from before the run is RUNNING
until it has ended. PostgreSQL frees the lock when the session ends: exit, crash, ``kill -9``, lost
connection. So:

* **lock held**: the process, or the statement it sent, is still working. The run is left alone however long
  it takes. Nothing here stops a process (DEC-024 is open).
* **lock free and the lease has passed**: nobody can finish the run. A RUNNING run is never taken over, so it
  stays dead and a sweep may close it. The lease only covers a runner that lost its connection or runs an
  older version without the lock.

A free lock is never enough alone to change a row: every sweep checks the state again under the row lock, and
a late runner that finds its run closed changes nothing. The lock lives in the server that holds the data; it
does not work through a pooler that shares sessions (none is used).
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from collections.abc import Iterable, Iterator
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
