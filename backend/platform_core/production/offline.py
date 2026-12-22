"""Replay of events a terminal captured without a connection (WIP-04, discovery 7.5, DEC-018).

``device_event_id`` is unique for ever: an event has at most one effect. Events run in device order under the
online rules, which the caller gives as ``apply``. What is doubtful goes to the supervisor's queue and is
never posted silently. While the clock and age limits are not given (F-4) that is **every** event; no number
is assumed.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from collections.abc import Callable, Collection, Hashable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from platform_core.engine.errors import AleekhanError

from .policy import Policy
from .refusals import R7, reason_of, refuse


class EventKind(StrEnum):
    OUTPUT = "OUTPUT"
    SCRAP = "SCRAP"
    PAUSE = "PAUSE"
    RESUME = "RESUME"
    CLOSE = "CLOSE"


class Result(StrEnum):
    APPLIED = "APPLIED"
    DUPLICATE = "DUPLICATE"
    CONFLICT = "CONFLICT"
    REJECTED = "REJECTED"


class ActivityState(StrEnum):
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    CLOSED = "CLOSED"


@dataclass(frozen=True)
class OfflineEvent:
    id: Hashable
    seq: int
    kind: str
    activity: Hashable
    person: Hashable  # who captured it
    device_time: dt.datetime
    qty: int | None = None
    reason_code: Hashable | None = None
    # SCRAP in a section: ``passed_operation_ids`` as online; None = the terminal did not ask
    passed: tuple[Hashable, ...] | None = None

    def content(self) -> str:
        """Hash of everything but the id: the same id with another content is refused."""
        fields = [self.seq, self.kind, str(self.activity), str(self.person), self.device_time.isoformat()]
        passed = None if self.passed is None else sorted(map(str, self.passed))
        reason = None if self.reason_code is None else str(self.reason_code)
        text = json.dumps([*fields, self.qty, reason, passed])
        return hashlib.sha256(text.encode()).hexdigest()


@dataclass(frozen=True)
class Limits:
    """Given by the factory (F-4); ``None`` = not given."""

    clock_error: dt.timedelta | None = None
    age: dt.timedelta | None = None


@dataclass(frozen=True)
class Activity:
    """An activity that was started online."""

    state: ActivityState
    person: Hashable
    started_at: dt.datetime
    last_change_at: dt.datetime  # last online or replayed change


@dataclass(frozen=True)
class Seen:
    """What the server already knows of a device."""

    content: Mapping[Hashable, str]  # device_event_id -> content hash, for ever, whatever the result was
    last_seq: int  # highest device number seen
    waiting: Collection[Hashable]  # activities with an OPEN conflict


@dataclass(frozen=True)
class EventResult:
    event: Hashable
    result: Result
    reason: str | None = None
    corrected_time: dt.datetime | None = None


@dataclass(frozen=True)
class SyncResult:
    clock_offset: dt.timedelta  # server minus device
    results: tuple[EventResult, ...]


_AFTER: Final = {  # kind -> (state it needs, state it leads to)
    EventKind.OUTPUT: (ActivityState.RUNNING, ActivityState.RUNNING),
    EventKind.SCRAP: (ActivityState.RUNNING, ActivityState.RUNNING),
    EventKind.PAUSE: (ActivityState.RUNNING, ActivityState.PAUSED),
    EventKind.RESUME: (ActivityState.PAUSED, ActivityState.RUNNING),
}


def _malformed(e: OfflineEvent) -> bool:
    counted = e.kind in (EventKind.OUTPUT, EventKind.SCRAP)
    whole = isinstance(e.qty, int) and not isinstance(e.qty, bool) and e.qty > 0
    place = e.passed is not None and e.kind != EventKind.SCRAP
    return (
        e.kind not in set(EventKind) or e.seq < 1 or e.device_time.tzinfo is None or whole != counted or place
    )


def replay(  # one request of one device and one signed-in person
    events: Sequence[OfflineEvent],
    *,
    policy: Policy,
    limits: Limits,
    seen: Seen,
    activities: Mapping[Hashable, Activity],
    person: Hashable,
    device_revoked: bool,
    device_now: dt.datetime,
    server_now: dt.datetime,
    apply: Callable[[OfflineEvent, dt.datetime], None],
) -> SyncResult:
    """Classify and apply. ``apply(event, corrected time)`` posts under the online rules (for RESUME with
    the start blockers) and raises a refusal, which becomes a conflict. Results come in device order."""
    if policy.require("DEC-018") == "a":
        refuse(R7.OFFLINE_NOT_ALLOWED)
    offset = server_now - device_now
    content, last_seq = dict(seen.content), seen.last_seq
    waiting, known = set(seen.waiting), dict(activities)
    out: list[EventResult] = []

    for e in sorted(events, key=lambda x: x.seq):
        if device_revoked:
            out.append(EventResult(e.id, Result.REJECTED, R7.DEVICE_REVOKED))
            continue
        if _malformed(e):
            out.append(EventResult(e.id, Result.REJECTED, R7.INVALID))
            continue
        if e.id in content:
            same = content[e.id] == e.content()
            result = Result.DUPLICATE if same else Result.REJECTED
            out.append(EventResult(e.id, result, None if same else R7.IDEMPOTENCY_PAYLOAD_MISMATCH))
            continue
        if e.person != person:
            out.append(EventResult(e.id, Result.REJECTED, R7.OFFLINE_ACTOR_MISMATCH))
            continue
        content[e.id] = e.content()
        at = e.device_time + offset
        reason = _conflict(e, at, offset, limits, last_seq, waiting, known.get(e.activity), server_now)
        last_seq = max(last_seq, e.seq)
        if reason is None:
            try:
                apply(e, at)
            except AleekhanError as exc:
                reason = reason_of(exc)
        if reason is not None:
            waiting.add(e.activity)
            out.append(EventResult(e.id, Result.CONFLICT, reason, at))
            continue
        act = known[e.activity]
        after = ActivityState.CLOSED if e.kind == EventKind.CLOSE else _AFTER[EventKind(e.kind)][1]
        known[e.activity] = Activity(after, act.person, act.started_at, at)
        out.append(EventResult(e.id, Result.APPLIED, None, at))
    return SyncResult(offset, tuple(out))


def _conflict(
    e: OfflineEvent,
    at: dt.datetime,
    offset: dt.timedelta,
    limits: Limits,
    last_seq: int,
    waiting: Collection[Hashable],
    act: Activity | None,
    server_now: dt.datetime,
) -> str | None:
    """Why an event goes to the queue before the online rules are asked."""
    if e.activity in waiting:  # its later events depend on the one that waits
        return R7.OFFLINE_EARLIER_CONFLICT
    if limits.clock_error is None or limits.age is None:
        return R7.OFFLINE_LIMITS_NOT_SET
    if e.seq <= last_seq:
        return R7.OFFLINE_OUT_OF_ORDER
    if act is None or act.person != e.person or act.state == ActivityState.CLOSED:
        return R7.OFFLINE_ACTIVITY_CHANGED
    if e.kind != EventKind.CLOSE and act.state != _AFTER[EventKind(e.kind)][0]:
        return R7.OFFLINE_ACTIVITY_CHANGED
    late = server_now - at
    if abs(offset) > limits.clock_error or late > limits.age or late < dt.timedelta(0):
        return R7.OFFLINE_TIME_IMPLAUSIBLE
    if at < act.started_at or at < act.last_change_at:
        return R7.OFFLINE_TIME_IMPLAUSIBLE
    return None
