"""Metric dictionary, snapshots and their reads (PHASE_10 / 10.3; discovery 6.5, INV-10-07, -12 .. -14).

* PROPOSED -> APPROVED -> PUBLISHED -> RETIRED, PROPOSED -> REJECTED. Publishing retires the published
  revision before it in the same transaction; an older revision is not published over a newer one. A changed
  formula is a new revision and a snapshot keeps the one it was computed with.
* No metric and no target is shipped (P10-D7), and there is no calculation yet: :func:`store_snapshot` is what
  the job of a metric calls (10.6). It takes source rows, never a value, and is no operation of the API.
* Only the dimensions and sources of ``policy`` are accepted (both lists are empty: P10-D5, P10-D7). A pay,
  labour rate, estimate or quote table is refused besides, also by the database.
* The newest snapshot is the one with the newest sources: a computation that read a source earlier than a
  stored one stores nothing. How old a source may become is not decided (``policy``).
* Lineage shows only rows of tables whose read permission is in :data:`SOURCE_READ`. It is empty until the
  first metrics are chosen: every row is counted as hidden.
"""

from __future__ import annotations

import datetime as dt
import re
import uuid
from collections.abc import Iterable, Mapping
from itertools import islice
from types import MappingProxyType
from typing import Any, Final

from django.db.models import Max
from django.db.models.functions import Now

from platform_core.authz.policy import Caller, can
from platform_core.costing.p10common import (
    authorize,
    check_version,
    day,
    edge,
    lock,
    not_maker,
    text,
    write,
)
from platform_core.costing.read import MAX_PAGE, Slice, _page
from platform_core.costing.refusals import R10
from platform_core.costing.refusals import refuse as refuse10
from platform_core.engine.context import Actor, RequestContext, db_now
from platform_core.engine.errors import AccessDenied, NotFound
from platform_core.engine.state import StateMachine
from platform_core.engine.uow import NothingToDo, UnitOfWork, unit_of_work, unit_of_work_or_nothing
from platform_core.product_identity.usecase import GLOBAL_RECORD
from platform_core.schema_common import ENTITY_TYPE_PATTERN, SYSTEM_KEY_PATTERN
from platform_core.warehouse.machines import _machine

from . import policy, pure, views
from .models import Metric, MetricLineage, MetricRevision, MetricSnapshot, MetricStatus
from .refusals import M10, refuse

READ: Final = "analytics.metric.read"
MANAGE: Final = "analytics.metric.manage"
APPROVE: Final = "analytics.metric.approve"
REVISION: Final = "analytics.metric_revision"
SNAPSHOT: Final = "analytics.metric_snapshot"
EDGES: Final = (
    ">PROPOSED",
    "PROPOSED>APPROVED",
    "PROPOSED>REJECTED",
    "APPROVED>PUBLISHED",
    "PUBLISHED>RETIRED",
)
MACHINE: Final[StateMachine] = _machine("analytics_metric_revision", EDGES)
MAX_NAMES: Final = 32
MAX_QUERY_DIMENSIONS: Final = 3  # contract MetricQueryRequest
MAX_VALUES: Final = 1000  # of one query; technical limit, contract MetricValueList
VALUE_MAX: Final = 128
# source table -> permission that shows its rows to anybody who holds it without a scope. With one hidden row
# its contribution is the value minus the visible rows: give the sources of one metric one permission, or
# none.
SOURCE_READ: Mapping[str, str] = MappingProxyType({})


def _key(value: Any, *, field: str) -> str:
    key = text(value, field=field, max_len=64)
    if not re.fullmatch(SYSTEM_KEY_PATTERN, key):
        refuse10(R10.INVALID, field=field, detail="lower-case letters, digits and underscores")
    return key


def _names(value: Any, *, field: str) -> list[str]:
    """Distinct table-like names, so none can hide behind a capital letter, a space or a schema."""
    if not isinstance(value, (list, tuple)) or len(value) > MAX_NAMES:
        refuse10(R10.INVALID, field=field, detail="a list of names")
    if any(not isinstance(v, str) or not re.fullmatch(ENTITY_TYPE_PATTERN, v) for v in value):
        refuse10(R10.INVALID, field=field, detail="lower-case letters, digits and underscores")
    if len(set(value)) != len(value):
        refuse10(R10.INVALID, field=field, detail="a name is listed twice")
    return list(value)


def _listed(sources: Iterable[str], dimensions: Iterable[str]) -> None:
    if any(pure.restricted_source(s) for s in sources):
        refuse(M10.METRIC_SOURCE_NOT_ALLOWED, field="required_sources")
    if not set(sources) <= policy.SOURCES:
        refuse(
            M10.METRIC_SOURCE_NOT_LISTED,
            field="required_sources",
            detail="P10-D7: a source is not on the list of approved sources",
        )
    if not set(dimensions) <= policy.DIMENSIONS:
        refuse(
            M10.METRIC_DIMENSION_NOT_LISTED,
            field="allowed_dimensions",
            detail="P10-D5: a dimension is not on the list of those that name no person",
        )


def _write(uow: UnitOfWork, verb: str, event: str, rev: MetricRevision, before: str | None = None) -> None:
    write(
        uow, REVISION, verb, event, rev, before=before, metric_id=rev.metric_id, revision_no=rev.revision_no
    )


# ---------------------------------------------------------------------------------------------- dictionary
def propose_metric(
    caller: Caller,
    *,
    metric_code: Any,
    name_fa: Any,
    formula_key: Any,
    formula_text: Any,
    unit: Any,
    required_sources: Any,
    allowed_dimensions: Any,
    owner_unit: Any,
    request_id: uuid.UUID | None = None,
) -> MetricRevision:
    """A new code is a new metric, a known one gets its next revision. A source that does not exist yet may be
    named: its metric stays UNAVAILABLE (INV-10-13)."""
    authorize(caller, MANAGE)
    code = _key(metric_code, field="metric_code")
    sources = _names(required_sources, field="required_sources")
    if not sources:
        refuse10(R10.REQUIRED, field="required_sources")
    dimensions = _names(allowed_dimensions, field="allowed_dimensions")
    _listed(sources, dimensions)
    values = {
        "name_fa": text(name_fa, field="name_fa", max_len=128),
        "formula_key": _key(formula_key, field="formula_key"),
        "formula_text": text(formula_text, field="formula_text"),
        "unit": text(unit, field="unit", max_len=64),
        "owner_unit": text(owner_unit, field="owner_unit", max_len=128),
    }
    with unit_of_work(caller.context(request_id)) as uow:
        metric = Metric.objects.filter(code=code).first()
        if metric is None:
            metric = Metric.objects.create(code=code, created_by_id=caller.user_id)
        last = MetricRevision.objects.filter(metric=metric).aggregate(m=Max("revision_no"))["m"] or 0
        rev = MetricRevision.objects.create(
            metric=metric,
            revision_no=last + 1,
            required_sources=sources,
            allowed_dimensions=dimensions,
            proposed_by_id=caller.user_id,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
            **values,
        )
        rev.refresh_from_db()
        _write(uow, "propose", "proposed", rev)
    return rev


def decide_metric(
    caller: Caller,
    revision_id: uuid.UUID,
    *,
    decision: Any,
    note: Any,
    expected_version: int | None,
    request_id: uuid.UUID | None = None,
) -> MetricRevision:
    authorize(caller, APPROVE)
    if decision not in ("APPROVE", "REJECT"):
        refuse10(R10.INVALID, field="decision")
    why = text(note, field="note")
    target = MetricStatus.APPROVED if decision == "APPROVE" else MetricStatus.REJECTED
    with unit_of_work(caller.context(request_id)) as uow:
        rev = lock(MetricRevision, revision_id)
        check_version(rev, expected_version)
        not_maker(caller, rev.proposed_by_id, rev.created_by_id)
        edge(MACHINE, rev.status, target)
        if target == MetricStatus.APPROVED:
            _listed(rev.required_sources, rev.allowed_dimensions)
        MetricRevision.objects.filter(pk=rev.pk).update(
            status=target,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            decision_note=why,
            updated_by_id=caller.user_id,
        )
        rev.refresh_from_db()
        verb, event = ("approve", "approved") if target == MetricStatus.APPROVED else ("reject", "rejected")
        _write(uow, verb, event, rev, before=MetricStatus.PROPOSED)
    return rev


def _retire(uow: UnitOfWork, caller: Caller, rev: MetricRevision) -> None:
    MetricRevision.objects.filter(pk=rev.pk).update(
        status=MetricStatus.RETIRED,
        retired_by_id=caller.user_id,
        retired_at=Now(),
        updated_by_id=caller.user_id,
    )
    rev.refresh_from_db()
    _write(uow, "retire", "retired", rev, before=MetricStatus.PUBLISHED)


def publish_metric(
    caller: Caller,
    revision_id: uuid.UUID,
    *,
    expected_version: int | None,
    request_id: uuid.UUID | None = None,
) -> MetricRevision:
    """Takes no reason: no column holds one, and a text is never accepted and lost."""
    authorize(caller, APPROVE)
    with unit_of_work(caller.context(request_id)) as uow:
        rev = lock(MetricRevision, revision_id)
        check_version(rev, expected_version)
        edge(MACHINE, rev.status, MetricStatus.PUBLISHED)
        _listed(rev.required_sources, rev.allowed_dimensions)
        old = (
            MetricRevision.objects.select_for_update()
            .filter(metric_id=rev.metric_id, status=MetricStatus.PUBLISHED)
            .first()
        )
        if old is not None:
            if old.revision_no > rev.revision_no:
                refuse10(R10.STATE_NOT_ALLOWED, field="status", detail="a newer revision is published")
            _retire(uow, caller, old)
        MetricRevision.objects.filter(pk=rev.pk).update(
            status=MetricStatus.PUBLISHED,
            published_by_id=caller.user_id,
            published_at=Now(),
            updated_by_id=caller.user_id,
        )
        rev.refresh_from_db()
        _write(uow, "publish", "published", rev, before=MetricStatus.APPROVED)
    return rev


def retire_metric(
    caller: Caller,
    revision_id: uuid.UUID,
    *,
    expected_version: int | None,
    request_id: uuid.UUID | None = None,
) -> MetricRevision:
    """Retire without a successor; no reason, as in :func:`publish_metric`."""
    authorize(caller, APPROVE)
    with unit_of_work(caller.context(request_id)) as uow:
        rev = lock(MetricRevision, revision_id)
        check_version(rev, expected_version)
        edge(MACHINE, rev.status, MetricStatus.RETIRED)
        _retire(uow, caller, rev)
    return rev


def list_metrics(caller: Caller, *, after: uuid.UUID | None = None, limit: int = 50) -> Slice[dict[str, Any]]:
    authorize(caller, READ)
    return _page(MetricRevision.objects.select_related("metric"), after, limit).map(views.metric_revision)


# ---------------------------------------------------------------------------------------------- snapshots
def _period(first: Any, last: Any) -> tuple[dt.date, dt.date]:
    start, end = day(first, field="period_from"), day(last, field="period_to")
    if end < start:
        refuse10(R10.INVALID, field="period_to", detail="the period ends before it starts")
    return start, end


def store_snapshot(
    revision_id: uuid.UUID,
    *,
    dimensions: Mapping[str, str],
    period_from: dt.date,
    period_to: dt.date,
    computation: pure.Computation,
    request_id: uuid.UUID | None = None,
) -> tuple[MetricSnapshot, bool]:
    """``(snapshot, stored)``: value, state and lineage of ``computation`` (system actor). The same inputs as
    in the newest snapshot of this revision, period and dimensions, or an older source than in any of them,
    store nothing and return the newest one."""
    period = _period(period_from, period_to)
    ctx = RequestContext(Actor.system(), request_id=request_id)
    found: MetricSnapshot | None = None
    with unit_of_work_or_nothing(ctx) as uow:
        rev = lock(MetricRevision, revision_id)
        if rev.status != MetricStatus.PUBLISHED:
            refuse(M10.METRIC_NOT_PUBLISHED, field="metric_revision_id")
        _listed(rev.required_sources, rev.allowed_dimensions)
        if not set(dimensions) <= set(rev.allowed_dimensions):
            refuse(M10.METRIC_DIMENSION_NOT_ALLOWED, field="dimensions")
        dims = {k: text(v, field="dimensions", max_len=VALUE_MAX) for k, v in dimensions.items()}
        resolved = pure.resolve(computation, rev.required_sources, now=db_now())
        digest = pure.input_hash(computation, resolved, revision_id=rev.pk, dimensions=dims, period=period)
        series = MetricSnapshot.objects.filter(
            metric_revision=rev, dimensions=dims, period_from=period[0], period_to=period[1]
        )
        found = series.order_by("-computed_at", "-pk").first()
        if found is not None and (
            found.input_hash == digest
            or pure.is_older(computation, series.values_list("source_watermarks", flat=True))
        ):
            raise NothingToDo
        snap = MetricSnapshot.objects.create(
            metric_revision=rev,
            dimensions=dims,
            period_from=period[0],
            period_to=period[1],
            value=resolved.value,
            state=resolved.state,
            coverage_known=computation.coverage[0],
            coverage_total=computation.coverage[1],
            source_watermarks=pure.watermark_rows(computation),
            input_hash=digest,
            lineage_count=len(resolved.lineage),
        )
        for seq, row in enumerate(resolved.lineage, 1):  # one by one: the database checks each source row
            MetricLineage.objects.create(
                snapshot=snap,
                seq=seq,
                source_type=row.table,
                source_id=row.id,
                contribution=row.contribution,
            )
        snap.refresh_from_db()
        write(uow, SNAPSHOT, "store", "stored", snap, metric_revision_id=rev.pk)
        return snap, True
    assert found is not None
    return found, False


def query_metric(
    caller: Caller, *, metric_code: Any, period_from: Any, period_to: Any, dimensions: Any = ()
) -> list[dict[str, Any]]:
    """The newest snapshot of the PUBLISHED revision for exactly this period, one ``MetricValue`` per
    combination of values of ``dimensions``. Nothing stored gives an empty list, never a zero; nothing is
    added up over dimensions or periods. More than :data:`MAX_VALUES` are refused, never cut off silently."""
    authorize(caller, READ)
    code = text(metric_code, field="metric_code", max_len=64)
    period = _period(period_from, period_to)
    if not isinstance(dimensions, (list, tuple)) or len(dimensions) > MAX_QUERY_DIMENSIONS:
        refuse10(R10.INVALID, field="dimensions", detail="a list of at most 3 names")
    names = _names(dimensions, field="dimensions")
    rev = (
        MetricRevision.objects.select_related("metric")
        .filter(metric__code=code, status=MetricStatus.PUBLISHED)
        .first()
    )
    if rev is None:
        refuse(M10.METRIC_NOT_PUBLISHED, field="metric_code")
    _listed(rev.required_sources, rev.allowed_dimensions)
    if not set(names) <= set(rev.allowed_dimensions):
        refuse(M10.METRIC_DIMENSION_NOT_ALLOWED, field="dimensions")
    newest = (
        MetricSnapshot.objects.filter(metric_revision=rev, period_from=period[0], period_to=period[1])
        .order_by("dimensions", "-computed_at", "-pk")
        .distinct("dimensions")
    )
    exact = (s for s in newest.filter(dimensions__has_keys=names) if set(s.dimensions) == set(names))
    found = list(islice(exact, MAX_VALUES + 1))
    if len(found) > MAX_VALUES:
        refuse10(R10.INVALID, field="dimensions", detail="more values than one answer may hold")
    return [views.metric_value(rev, s, names) for s in found]


def _visible_tables(caller: Caller) -> list[str]:
    def may(permission: str) -> bool:
        try:
            return can(caller, permission, GLOBAL_RECORD)
        except AccessDenied:  # not in the catalogue
            return False

    return [t for t, permission in SOURCE_READ.items() if may(permission)]


def get_lineage(caller: Caller, snapshot_id: uuid.UUID, *, after: int = 0, limit: int = 50) -> dict[str, Any]:
    """``after`` = the ``next_cursor`` of the page before. Hidden rows are counted over the whole snapshot."""
    authorize(caller, READ)
    snap = MetricSnapshot.objects.select_related("metric_revision").filter(pk=snapshot_id).first()
    if snap is None:
        raise NotFound()
    _listed(snap.metric_revision.required_sources, snap.metric_revision.allowed_dimensions)  # REV-1101
    rows = MetricLineage.objects.filter(snapshot_id=snapshot_id)
    visible = rows.filter(source_type__in=_visible_tables(caller))
    size = max(1, min(limit, MAX_PAGE))
    page = list(visible.filter(seq__gt=after).order_by("seq")[: size + 1])
    return {
        "snapshot_id": str(snapshot_id),
        "rows": [views.lineage_row(r) for r in page[:size]],
        "hidden_row_count": rows.count() - visible.count(),
        "next_cursor": str(page[size - 1].seq) if len(page) > size else None,
    }
