"""Impact of a rule revision on orders and plan before it is published (PHASE_11 / 11.3 part A, D11).

``request_simulation`` stores the request (QUEUED); ``run_simulation`` computes and closes it. The API answers
202 after the first; the console runner (:func:`run_queued`, ``manage.py run_rule_simulations``) calls the
second. The rule is not changed and no business record is written.

**A runner that dies** leaves the run RUNNING. A later pass closes it as FAILED ``RUN_STALE`` after
:data:`LEASE` (``ops/liveness``: a slow runner that is alive is left alone); it is not computed again by
itself, the person asks again. A late runner finds the run closed and changes nothing.

**What the figure means.** Every record is judged twice, each time by the version that the lookup of the
modules (``effective.choose``) finds for it among all scopes: once as things are now, once as if this revision
were in force in its own scope and everything else unchanged. ``affected_count`` = orders or serials with a
different outcome, so also those that lose their result or get a first one; the stored format has no own
figure for them. A refusal such as a division by zero is an outcome too. No result: nothing is in force for
the record, a value the version needs is missing in it, or two scopes fit while DEC-144 is not applied.

**What it cannot see.** An order knows no line and no unit, so versions of a line or unit are left out. Rules
that use this one are not judged. The moment is that of the run, not the start of the revision: a published
version that has not started yet is left out (REV-1261).

**Deterministic.** The run is a read-only REPEATABLE READ transaction, so all figures describe one state of
the data, and it fails when the draft changed after the request. Same data, same revision: same figures.

**Never estimated.** ``NOT_AVAILABLE`` with a code: the domain needs a later phase, it cannot supply an input
(``INPUT_NOT_PROVIDED``), a quantity has another unit (``UNIT_NOT_COMPARABLE``), the scope is a line or unit,
or a used rule cannot be resolved. ``DENIED``: the person who asked may not read that domain.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from django.db import connection, models, transaction
from django.db.models.functions import Now

from platform_core.authz.policy import Caller, RecordScope, can
from platform_core.engine.context import Actor, RequestContext, db_now
from platform_core.engine.errors import AleekhanError, NotFound, RuleNotApproved, StateTransitionNotAllowed
from platform_core.engine.uow import NothingToDo, unit_of_work, unit_of_work_or_nothing
from platform_core.ops import liveness

from . import adapters, golden, lifecycle
from . import effective as E
from . import expression as X
from .models import RuleRevision, RuleSimulation, SimulationState
from .p11common import authorize, db_guard, lock, record11
from .refusals import R11, refuse
from .registry import _own

logger = logging.getLogger(__name__)
LEASE: Final = timedelta(minutes=30)  # TECHNICAL DEFAULT, as for the other runners
BATCH: Final = 5  # TECHNICAL DEFAULT
E_RUN_STALE: Final = "RUN_STALE"
SIMULATE: Final = "platform.rule.simulate"
RESOURCE: Final = "platform.rule_simulation"
Q = SimulationState


class NotAvailable(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _payload(s: RuleSimulation) -> dict[str, Any]:
    return {"id": str(s.pk), "revision_id": str(s.revision_id), "state": str(s.state)}


def view(s: RuleSimulation) -> dict[str, Any]:
    keys = ("domain", "availability", "unavailable_reason", "affected_count", "as_of")
    return {
        "simulation_id": str(s.pk),
        "revision_id": str(s.revision_id),
        "state": s.state,
        "started_by": str(s.started_by_id),
        "requested_at": s.created_at,
        "golden_passed": s.golden_passed,
        "impacts": [{k: i.get(k) for k in keys} for i in s.impacts],
        "error_code": s.error_code or None,
        "row_version": s.row_version,
    }


def request_simulation(
    caller: Caller,
    rule_id: uuid.UUID,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> RuleSimulation:
    authorize(caller, SIMULATE)
    _own(rule_id)
    with unit_of_work(caller.context(request_id)) as uow:
        _rule, rev = lifecycle.lock_pair(E.RULES, rule_id, revision_id, expected_version)
        s = RuleSimulation.objects.create(revision=rev, started_by_id=caller.user_id)
        s.refresh_from_db()
        record11(uow, RESOURCE, "request", "requested", s, _payload(s))
    return s


def get_simulation(caller: Caller, simulation_id: uuid.UUID) -> dict[str, Any]:
    authorize(caller, SIMULATE)
    s = RuleSimulation.objects.filter(pk=simulation_id).first()
    if s is None:
        raise NotFound()
    return view(s)


def simulation_rows(
    caller: Caller, rule_id: uuid.UUID, revision_id: uuid.UUID
) -> models.QuerySet[RuleSimulation]:
    """The simulations of one revision, newest first; whoever may ask for one reads them all."""
    authorize(caller, SIMULATE)
    _own(rule_id)
    rev = lifecycle.load(E.RULES, rule_id, revision_id)
    return RuleSimulation.objects.filter(revision=rev).order_by("-created_at", "-id")


def run_simulation(simulation_id: uuid.UUID) -> RuleSimulation:
    """Called by the system. The rights that count are those of the person who asked, at this moment."""
    with liveness.owning(liveness.SIMULATION, simulation_id) as mine:
        if not mine:
            refuse(R11.STATE_NOT_ALLOWED, field="state", detail="another runner computes it")
        return _run(simulation_id)


def _run(simulation_id: uuid.UUID) -> RuleSimulation:
    ctx = RequestContext(Actor.system())
    with unit_of_work(ctx) as uow:
        s = lock(RuleSimulation, simulation_id)
        if s.state != Q.QUEUED:
            refuse(R11.STATE_NOT_ALLOWED, field="state", detail="the simulation already started")
        RuleSimulation.objects.filter(pk=s.pk).update(state=Q.RUNNING)
        s.refresh_from_db()
        record11(uow, RESOURCE, "start", "started", s, _payload(s))
    values: dict[str, Any]
    try:
        passed, impacts = _compute(s)
        values = {"state": Q.SUCCEEDED, "golden_passed": passed, "impacts": impacts}
    except AleekhanError as exc:
        values = {"state": Q.FAILED, "error_code": exc.errors[0].code if exc.errors else str(exc.code)}
    except Exception:
        _finish(ctx, s, {"state": Q.FAILED, "error_code": "INTERNAL_ERROR"})
        raise
    return _finish(ctx, s, values)


def _finish(
    ctx: RequestContext,
    s: RuleSimulation,
    values: Mapping[str, Any],
    *,
    started_before: datetime | None = None,
) -> RuleSimulation:
    return _close(ctx, s, values, started_before)[0]


def _close(
    ctx: RequestContext, s: RuleSimulation, values: Mapping[str, Any], started_before: datetime | None
) -> tuple[RuleSimulation, bool]:
    """Close a RUNNING run once; ``True`` when this call did it (REV-1194).
    ``started_before``: only if it is silent for that long (sweep)."""
    with unit_of_work_or_nothing(ctx) as uow:
        s = lock(RuleSimulation, s.pk)
        # RUNNING is written once, so ``updated_at`` is the time of the start
        if s.state != Q.RUNNING or (started_before is not None and s.updated_at >= started_before):
            raise NothingToDo()
        with db_guard():
            RuleSimulation.objects.filter(pk=s.pk).update(finished_at=Now(), **values)
        s.refresh_from_db()
        after = {**_payload(s), "impacts": s.impacts, "error_code": s.error_code}
        record11(uow, RESOURCE, "finish", "finished", s, _payload(s), after=after)
        return s, True
    return s, False


def fail_stale(*, lease: timedelta = LEASE) -> int:
    return fail_stale_rows(lease=lease)[0]


def fail_stale_rows(*, lease: timedelta = LEASE) -> tuple[int, int]:
    """``(closed by this call, failed)``: a run that cannot be closed does not stop the others (REV-1192)."""
    ctx = RequestContext(Actor.system())
    before = db_now() - lease
    silent = {s.pk: s for s in RuleSimulation.objects.filter(state=Q.RUNNING, updated_at__lt=before)}
    alive = liveness.owned(liveness.SIMULATION, silent)
    values = {"state": Q.FAILED, "error_code": E_RUN_STALE}
    dead = [pk for pk in silent if pk not in alive]
    return liveness.each(
        liveness.SIMULATION, dead, lambda pk: int(_close(ctx, silent[pk], values, before)[1])
    )


def run_queued(*, on_step: Callable[[], None] = lambda: None) -> dict[str, int]:
    """One pass: close dead runs, then compute up to :data:`BATCH` queued ones, oldest first."""
    stale, stuck = fail_stale_rows()
    stats = {"stale_failed": stale, "picked": 0, "failed": stuck}
    ids = (
        RuleSimulation.objects.filter(state=Q.QUEUED)
        .order_by("created_at", "id")
        .values_list("pk", flat=True)
    )
    for pk in list(ids[:BATCH]):
        on_step()
        try:
            done = run_simulation(pk)
        except StateTransitionNotAllowed:  # another runner was faster
            continue
        except Exception:  # already stored as FAILED; the next one still runs. Type and frames only
            logger.warning("rule simulation failed", exc_info=True, extra={"simulation_id": str(pk)})
            stats["picked"] += 1
            stats["failed"] += 1
            continue
        stats["picked"] += 1
        stats["failed"] += done.state == Q.FAILED
    return stats


def _compute(s: RuleSimulation) -> tuple[bool, list[dict[str, Any]]]:
    own_transaction = not connection.in_atomic_block  # a test may already be inside one
    with transaction.atomic():
        if own_transaction:
            with connection.cursor() as cur:
                cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        rev = RuleRevision.objects.get(pk=s.revision_id)
        if rev.row_version != s.revision_version:
            refuse(R11.STATE_NOT_ALLOWED, field="revision_id", detail="the draft changed after the request")
        at = db_now()
        total, failed = golden.failures(rev, E.compiled(rev))
        user = Caller(user_id=s.started_by_id)
        return total > 0 and not failed, [_impact(a, rev, at, user) for a in adapters.ADAPTERS] + [
            _row(domain, "NOT_AVAILABLE", reason=code) for domain, code in adapters.NOT_AVAILABLE.items()
        ]


def _row(domain: str, availability: str, *, reason: str | None = None, **figure: Any) -> dict[str, Any]:
    return {"domain": domain, "availability": availability, "unavailable_reason": reason, **figure}


def _impact(a: adapters.Adapter, rev: RuleRevision, at: datetime, user: Caller) -> dict[str, Any]:
    if not can(user, a.permission, RecordScope()):
        return _row(a.domain, "DENIED", reason="ACCESS_DENIED")
    try:
        count = _count(a, rev, at)
    except NotAvailable as exc:
        return _row(a.domain, "NOT_AVAILABLE", reason=exc.code)
    as_of = at.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
    return _row(a.domain, "COMPUTED", affected_count=count, as_of=as_of)


def _count(a: adapters.Adapter, rev: RuleRevision, at: datetime) -> int:
    if rev.scope_level not in adapters.SCOPE_LEVELS:
        raise NotAvailable("SCOPE_NOT_PROVIDED")
    book = E.RuleBook(at, many_places=True)
    key = rev.rule.rule_key
    today = book.versions(rev.rule_id)
    then = {**today, E.scope_of(rev): rev}  # a revision that is in force now replaces itself: no difference
    affected: set[uuid.UUID] = set()
    for f in a.facts():
        scopes = E.scopes_of(_place(f))
        before, after = _applies(scopes, today), _applies(scopes, then)
        if before == after:  # this revision does not decide about the record
            continue
        if _outcome(book, a, key, before, f) != _outcome(book, a, key, after, f):
            affected.add(f.counted_as)
    return len(affected)


def _place(f: adapters.Fact) -> E.Place:
    return E.Place(style_id=f.style_id, product_id=f.product_id)


def _applies(scopes: list[E.Scope], among: Mapping[E.Scope, RuleRevision]) -> RuleRevision | None:
    try:
        return E.choose(scopes, among)
    except RuleNotApproved:  # two scopes fit and DEC-144 is not applied: a module gets no result either
        return None


def _outcome(
    book: E.RuleBook, a: adapters.Adapter, key: str, rev: RuleRevision | None, f: adapters.Fact
) -> str | None:
    """The result as text, a refusal as its code, ``None`` = the rule says nothing about this record."""
    if rev is None:
        return None
    place = _place(f)
    try:
        needed = book.external(rev, place, (key,))
    except AleekhanError as exc:  # a used rule is not in force, or its decision is not in the registry
        raise NotAvailable("USED_RULE_NOT_RESOLVED") from exc
    values: dict[str, X.Value] = {}
    for name, ty in needed.items():
        kind = a.inputs.get(name)
        if kind is None or X.CLASS_OF[kind] is not ty.cls or (kind, ty.kind) == ("DECIMAL", "INTEGER"):
            raise NotAvailable("INPUT_NOT_PROVIDED")
        if ty.uom != f.units.get(name):
            raise NotAvailable("UNIT_NOT_COMPARABLE")
        value = f.values[name]
        if value is None:
            return None
        values[name] = value
    try:
        out = book.run(rev, values, place, None, (key,))
    except AleekhanError as exc:
        return f"!{exc.errors[0].code}"
    return f"={X.format_value(out, rev.result_type)}"
