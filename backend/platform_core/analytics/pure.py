"""Value, state and hash of one metric snapshot (PHASE_10 / 10.3; INV-10-04, -12, -14): pure functions.

**Value.** The calculation of a metric delivers source rows with their contributions, never a value: the
value IS their exact sum, so the lineage always adds up. Nothing is rounded; a contribution with more than 6
decimals is an error of the calculation. The same row counts once.

**State**, first match: a needed rule is not approved -> NOT_APPROVED; a required source was never read (no
watermark, or one without a time) -> UNAVAILABLE; a required source is stale -> STALE; else OK. Only OK has a
value and lineage.

**True zero.** No contribution while every source was read is a zero only if it can be opened like any other
value: the calculation names at least one ``evidence`` row that it read (the line, the order, the import that
turned out to hold nothing). It becomes lineage with the contribution 0. Without evidence the state is
UNAVAILABLE and never a zero.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import uuid
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from platform_core.costing.pure import LIMIT, QTY_STEP, ZERO, exact

from .models import MetricState

# = the guards ``phase10_metric_revision_guard`` / ``phase10_metric_lineage_guard`` of 1002 (asserted by the
# pure tests). A labour rate may be one person's pay (P10-D8), and estimates and quotes are made from it.
RESTRICTED_SOURCE: Final = r"(hr_(pay|labour_rate)|costing_(rate_revision|estimate|quote))"
# P10-D5 is open: no figure per person. A list of names, so a reviewer of the definition still has to look.
PERSON_DIMENSION: Final = r"(member|person|employee|worker|operator|user)"


def restricted_source(name: str) -> bool:
    return re.search(RESTRICTED_SOURCE, name.lower()) is not None


def person_dimension(name: str) -> bool:
    return re.search(PERSON_DIMENSION, name.lower()) is not None


@dataclass(frozen=True)
class SourceRow:
    table: str
    id: uuid.UUID
    contribution: Decimal = ZERO


@dataclass(frozen=True)
class Watermark:
    source: str
    as_of: dt.datetime | None
    stale: bool = False


@dataclass(frozen=True)
class Computation:
    """What the calculation of a metric delivers. ``coverage`` = (known, total) parts of the scope."""

    watermarks: Sequence[Watermark]
    coverage: tuple[int, int]
    rows: Sequence[SourceRow] = ()
    evidence: Sequence[SourceRow] = ()
    rule_missing: bool = False


@dataclass(frozen=True)
class Resolved:
    state: MetricState
    value: Decimal | None
    lineage: tuple[SourceRow, ...]


def _state(c: Computation, required: Collection[str]) -> MetricState:
    read = {w.source: w for w in c.watermarks if w.as_of is not None}
    if c.rule_missing:
        return MetricState.NOT_APPROVED
    if any(s not in read for s in required):
        return MetricState.UNAVAILABLE
    if any(w.stale for w in read.values()):
        return MetricState.STALE
    return MetricState.OK if c.rows or c.evidence else MetricState.UNAVAILABLE


def resolve(c: Computation, required: Collection[str]) -> Resolved:
    """``ValueError`` = an error of the calculation, never something to store."""
    known, total = c.coverage
    if not 0 <= known <= total:
        raise ValueError("coverage is 0 <= known <= total")
    if not required or len({w.source for w in c.watermarks}) != len(c.watermarks):
        raise ValueError("a metric has a source and one watermark per source")
    if {w.source for w in c.watermarks} - set(required):
        raise ValueError("a watermark names a required source")
    for w in c.watermarks:
        if w.as_of is not None and w.as_of.utcoffset() is None:
            raise ValueError("a watermark time has a time zone")
    for group in (c.rows, c.evidence):
        if len({(r.table, r.id) for r in group}) != len(group):
            raise ValueError("a source row counts once")
        for r in group:
            if r.table not in required or restricted_source(r.table):
                raise ValueError("a source row is of a required and unrestricted source")
            if not r.contribution.is_finite() or abs(r.contribution) >= LIMIT:
                raise ValueError("a contribution is a number of at most 18 integer digits")
            with exact():
                if r.contribution % QTY_STEP:
                    raise ValueError("a contribution has at most 6 decimals")
    if any(r.contribution for r in c.evidence):
        raise ValueError("evidence of a zero contributes nothing")
    state = _state(c, required)
    if state != MetricState.OK:
        return Resolved(state, None, ())
    lineage = tuple(sorted(c.rows or c.evidence, key=lambda r: (r.table, r.id)))
    with exact():
        value = sum((r.contribution for r in lineage), ZERO)
    if abs(value) >= LIMIT:
        raise ValueError("a value has at most 18 integer digits")
    return Resolved(state, value, lineage)


def watermark_rows(c: Computation) -> list[dict[str, str | bool | None]]:
    """Contract ``SourceWatermark``, times in UTC."""
    return [
        {
            "source": w.source,
            "as_of": None if w.as_of is None else w.as_of.astimezone(dt.UTC).isoformat(),
            "stale": w.stale,
        }
        for w in sorted(c.watermarks, key=lambda w: w.source)
    ]


def input_hash(
    c: Computation,
    resolved: Resolved,
    *,
    revision_id: uuid.UUID,
    dimensions: Mapping[str, str],
    period: tuple[dt.date, dt.date],
) -> str:
    """Independent of the order of the rows. No pay can be in it: no source is a pay or rate table."""
    doc = {
        "revision": str(revision_id),
        "dimensions": dict(dimensions),
        "period": [d.isoformat() for d in period],
        "coverage": list(c.coverage),
        "watermarks": watermark_rows(c),
        "state": resolved.state.value,
        "rows": [
            [r.table, str(r.id), format(r.contribution.quantize(QTY_STEP), "f")] for r in resolved.lineage
        ],
    }
    text = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
