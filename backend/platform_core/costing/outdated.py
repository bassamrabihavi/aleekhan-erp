"""Is an estimate still what a calculation today would give? (PHASE_10 / 10.3d, P10-D13.) The one place that
decides it: the review of an estimate, every step of an offer up to its issue, and the warning in
``read.get_estimate`` ask :func:`outdated_kinds`.

The inputs of the estimate are read again for today and its lines are built again with the shipped rule. What
differs is named by its KIND only. No amount takes part: all are replaced by zero before, except one above the
technical limit, which stays above it and so is missing today as it was then (REV-1324). Every rate, also a
hidden labour rate, is just ``RATE``.

* ``STYLE_REVISION``: the revision, its style, product or product type is not ACTIVE, as for order lines
  (``commercial/orders``).
* ``BOM``, ``OPC``: the revision is not the APPROVED one any more.
* ``TIME_STANDARD``: other standards, or other minutes of them (also flagged for revalidation). Also when a
  style time group gives another standard than before, or none; a new revision of the group that leaves the
  same standard is no change.
* ``RATE``, ``MATERIAL_PRICE``: another revision is in force, or none; a price also when its last valid day is
  over. The same revision on a later day is no change.
* ``UNIT_CONVERSION``: the same price with another factor, or a factor that came or went. The lines keep 6
  decimals of a quantity; a smaller difference is found with ``input_hash``, which covers the exact ones
  (REV-1321).
* ``CALCULATION_RULE``: calculated with another ``policy.RULE_VERSION``.

A technical package is no input of a calculation. It pins BOM and OPC revisions, and a change of these is seen
in the revisions themselves.

An estimate of a future day is compared with that day. Callers that decide hold the audit chain lock (their
unit of work), under which all these inputs are written; a read only warns.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import uuid
from collections import Counter
from collections.abc import Collection, Iterable
from decimal import Decimal
from enum import StrEnum
from typing import Final

from django.db.models import Exists, F, OuterRef, Q, Value
from django.db.models.functions import Greatest

from platform_core.engine.errors import FieldError, StateTransitionNotAllowed
from platform_core.engineering.models import RevisionStatus
from platform_core.engineering.time_models import StandardStatus, TimeStandard
from platform_core.product_identity.models import MasterStatus, StyleRevision, StyleRevisionStatus

from . import policy
from .estimate_inputs import IN_FORCE, collect_inputs
from .models import CostComponent as C
from .models import Estimate, EstimateLine
from .models import EstimateProblem as P
from .models import LineSourceKind as S
from .pure import MAX_AMOUNT, ZERO, CostInputs, CostLine, OutOfRange, cost_lines, input_hash
from .refusals import R10

# a style revision that a calculation of today may use; also the filter of ``read.list_estimate_bases``
ACTIVE_STYLE: Final = {
    "status": StyleRevisionStatus.ACTIVE,
    "style__status": MasterStatus.ACTIVE,
    "style__product__status": MasterStatus.ACTIVE,
    "style__product__product_type__status": MasterStatus.ACTIVE,
}


class Outdated(StrEnum):
    STYLE_REVISION = "STYLE_REVISION"
    BOM = "BOM"
    OPC = "OPC"
    TIME_STANDARD = "TIME_STANDARD"
    RATE = "RATE"
    MATERIAL_PRICE = "MATERIAL_PRICE"
    UNIT_CONVERSION = "UNIT_CONVERSION"
    CALCULATION_RULE = "CALCULATION_RULE"


_UNUSUAL: Final = Decimal(-1)  # a quantity that could not be stored: different from every stored one


def _blind(amount: Decimal) -> Decimal:
    return MAX_AMOUNT + 1 if amount > MAX_AMOUNT else ZERO


def _qty(ln: CostLine) -> Decimal | None:
    try:
        return ln.stored_qty
    except OutOfRange:
        return _UNUSUAL


def _material(old: EstimateLine, new: CostLine | None) -> Outdated | None:
    if new is None:  # another BOM only; that is named by itself
        return None
    if P.UOM_CONVERSION_MISSING in (old.problem, new.problem) and old.problem != new.problem:
        return Outdated.UNIT_CONVERSION
    if (old.price_revision_id, old.problem) != (new.price_id, new.problem):
        return Outdated.MATERIAL_PRICE
    return Outdated.UNIT_CONVERSION if old.input_qty != _qty(new) else None


def _differences(stored: Iterable[EstimateLine], fresh: Iterable[CostLine], inp: CostInputs) -> set[Outdated]:
    old, new = list(stored), list(fresh)
    out: set[Outdated] = set()
    today = {ln.source_id: ln for ln in new if ln.component == C.MATERIAL}
    for ln in old:
        if ln.component == C.MATERIAL and (kind := _material(ln, today.get(ln.source_id))):
            out.add(kind)
    timed_old = [ln for ln in old if ln.source_kind == S.TIME_STANDARD]
    timed_new = [ln for ln in new if ln.source_kind == S.TIME_STANDARD]
    if Counter((ln.component, ln.source_id, ln.input_qty) for ln in timed_old) != Counter(
        (ln.component, ln.source_id, _qty(ln)) for ln in timed_new
    ):
        out.add(Outdated.TIME_STANDARD)
    # a rate that is not in force any more, or one that is missing on one side only
    in_force = {r.id for r in inp.rates}
    unpriced = [
        {(ln.component, ln.source_id if ln.component != C.OVERHEAD else None) for ln in side
         if ln.problem == P.RATE_MISSING}
        for side in (old, new)
    ]  # fmt: skip
    if unpriced[0] != unpriced[1] or any(
        ln.rate_revision_id is not None and ln.rate_revision_id not in in_force for ln in old
    ):
        out.add(Outdated.RATE)
    return out


def outdated_kinds(estimate: Estimate, today: dt.date) -> list[str]:
    """What has changed since the estimate was calculated, in the order of :class:`Outdated`; empty = it is
    up to date."""
    bom, opc = estimate.bom_revision, estimate.opc_revision
    found: set[Outdated] = set()
    if not StyleRevision.objects.filter(pk=estimate.style_revision_id, **ACTIVE_STYLE).exists():
        found.add(Outdated.STYLE_REVISION)
    if bom.status != RevisionStatus.APPROVED:
        found.add(Outdated.BOM)
    if opc.status != RevisionStatus.APPROVED:
        found.add(Outdated.OPC)
    if estimate.rule_version != policy.RULE_VERSION:
        found.add(Outdated.CALCULATION_RULE)
    inp = collect_inputs(bom, opc, quantity=estimate.quantity, as_of=max(today, estimate.as_of))
    inp = dataclasses.replace(
        inp,
        prices=[dataclasses.replace(p, amount=_blind(p.amount)) for p in inp.prices],
        rates=[dataclasses.replace(r, amount=_blind(r.amount)) for r in inp.rates],
    )
    stored = EstimateLine.objects.filter(estimate=estimate)
    lines = cost_lines(inp, policy.CURRENT)
    found |= _differences(stored, lines, inp)
    if not found:  # same revisions, so only a factor can still give another exact quantity
        then = dataclasses.replace(inp, as_of=estimate.as_of)
        if input_hash(then, lines, rule_version=policy.RULE_VERSION) != estimate.input_hash:
            found.add(Outdated.UNIT_CONVERSION)
    return [kind.value for kind in Outdated if kind in found]


def known_outdated(estimates: Collection[Estimate], today: dt.date) -> set[uuid.UUID]:
    """Those of ``estimates`` that are outdated for certain, for a list: three queries for all of them and no
    calculation. Every one has a kind in :func:`outdated_kinds`. The others are NOT proven up to date: a new
    standard, rate, price or unit conversion where another or none was used, a changed style time group, and
    other changes of an incomplete estimate, are found only there."""
    ids = [e.pk for e in estimates]
    fresh = set(
        Estimate.objects.filter(
            pk__in=ids,
            rule_version=policy.RULE_VERSION,
            bom_revision__status=RevisionStatus.APPROVED,
            opc_revision__status=RevisionStatus.APPROVED,
            **{f"style_revision__{field}": value for field, value in ACTIVE_STYLE.items()},
        ).values_list("pk", flat=True)
    )
    out = set(ids) - fresh
    day = Greatest(Value(today), F("estimate__as_of"))
    lines = EstimateLine.objects.filter(estimate_id__in=ids).alias(day=day)
    ended = Q()
    for source in ("rate_revision", "price_revision"):
        ended |= Q(**{f"{source}__isnull": False}) & (
            ~Q(**{f"{source}__status__in": IN_FORCE})
            | Q(**{f"{source}__effective_from__gt": F("day")})
            | Q(**{f"{source}__effective_to__lte": F("day")})
        )
    # a price that had expired already when it was used is the same problem today
    ended |= Q(problem__isnull=True, price_revision__valid_until__lt=F("day"))
    out |= set(lines.filter(ended).values_list("estimate_id", flat=True))
    timed = lines.filter(source_kind=S.TIME_STANDARD, source_id__isnull=False)
    standard = TimeStandard.objects.filter(pk=OuterRef("source_id"))
    replaced = standard.exclude(status=StandardStatus.PUBLISHED)
    flagged = standard.filter(revalidation_required=True)
    timed = timed.filter(Exists(replaced) | Q(input_qty__isnull=False) & Exists(flagged))
    return out | set(timed.values_list("estimate_id", flat=True))


def require_current(estimate: Estimate, today: dt.date) -> None:
    """One error per kind: ``errors[].field`` = ``outdated:<kind>``, code ``ESTIMATE_OUTDATED``."""
    kinds = outdated_kinds(estimate, today)
    if kinds:
        raise StateTransitionNotAllowed(
            "the estimate is outdated: calculate and review a new one",
            errors=tuple(FieldError(f"outdated:{kind}", R10.ESTIMATE_OUTDATED.value) for kind in kinds),
        )
