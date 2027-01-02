"""Reads of the costing engine (PHASE_10 / 10.3): permission, field filtering (``access``) and the audit row
of a pay-restricted figure. Lists are ordered by id, the bases of an estimate by name; ``after`` = the last
id of the page before."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from typing import Any, Final

from django.db import models
from django.db.models import Exists, F, OuterRef, Q, Subquery
from django.db.models.functions import Collate

from platform_core.authz.policy import Caller, can
from platform_core.engine.errors import FieldError, NotFound, ValidationFailed
from platform_core.engineering.bom_models import BomRevision
from platform_core.engineering.models import RevisionStatus
from platform_core.engineering.opc_models import OpcRevision, ResourceClass, ResourceKind
from platform_core.engineering.time_models import TimeStandard
from platform_core.product_identity.models import StyleRevision
from platform_core.product_identity.usecase import GLOBAL_RECORD

from . import machines, views
from .access import Access, log_restricted, restricted_runs, reviewer_kinds, run_restricted
from .models import (
    Completeness,
    Estimate,
    EstimateLine,
    EstimateStatus,
    LineSourceKind,
    MaterialPriceRevision,
    Quote,
    QuoteRevision,
    RateCard,
    RateRevision,
)
from .outdated import ACTIVE_STYLE, known_outdated, outdated_kinds
from .p10common import authorize, today

RATE_READ: Final = "costing.rate.read"
RATE_PROPOSE: Final = "costing.rate.propose"
PRICE_READ: Final = "costing.material_price.read"
ESTIMATE_READ: Final = "costing.estimate.read"
ESTIMATE_MANAGE: Final = "costing.estimate.manage"
BASIS_ORDER: Final = ("style__product__name_fa", "style__name_fa")
BASIS_SEARCH: Final = (
    "style__product__product_type__label_fa",
    "style__category__label_fa",
    *BASIS_ORDER,
    "style__product__product_no",
    "style__style_no",
    "bom_no",
    "opc_no",
)
QUOTE_READ: Final = "costing.quote.read"
MAX_PAGE: Final = 200


class Slice[T](list[T]):
    """One page; ``more`` = there are rows after it. The row that proves it is not part of the page, so it is
    neither shown nor logged as read."""

    def __init__(self, rows: Iterable[T], *, more: bool) -> None:
        super().__init__(rows)
        self.more = more

    def map[U](self, view: Callable[[T], U]) -> Slice[U]:
        return Slice((view(row) for row in self), more=self.more)


def _page_by_name[M: models.Model](
    qs: models.QuerySet[M], names: Sequence[str], after: uuid.UUID | None, limit: int
) -> Slice[M]:
    """One page in the Persian order of ``names``, then by id. ``after`` = the last row of the page before;
    its names are read now, so also a row that has left the list since then still marks its place."""
    keys = {f"_n{i}": Collate(F(name), "fa-x-icu") for i, name in enumerate(names)}
    rows = qs.annotate(**keys).order_by(*keys, "pk")
    if after is not None:
        last = qs.model._default_manager.filter(pk=after).values_list(*names).first()
        if last is None:
            raise ValidationFailed(
                "cursor is malformed or expired", errors=[FieldError("cursor", "INVALID_CURSOR")]
            )
        beyond, same = Q(), Q()
        for key, value in (*zip(keys, last, strict=True), ("pk", after)):
            beyond |= same & Q(**{f"{key}__gt": value})
            same &= Q(**{key: value})
        rows = rows.filter(beyond)
    size = max(1, min(limit, MAX_PAGE))
    found = list(rows[: size + 1])
    return Slice(found[:size], more=len(found) > size)


def _page[M: models.Model](qs: models.QuerySet[M], after: uuid.UUID | None, limit: int) -> Slice[M]:
    rows = qs.order_by("pk")
    if after is not None:
        rows = rows.filter(pk__gt=after)
    size = max(1, min(limit, MAX_PAGE))
    found = list(rows[: size + 1])
    return Slice(found[:size], more=len(found) > size)


def skill_groups(after: uuid.UUID | None, limit: int) -> Slice[dict[str, Any]]:
    """Names of the skill groups and nothing else of the engineering catalogue (P10-D14). The caller has
    checked the permission."""
    return _page(ResourceClass.objects.filter(kind=ResourceKind.SKILL), after, limit).map(views.skill_group)


def list_skill_groups(
    caller: Caller, *, after: uuid.UUID | None = None, limit: int = 50
) -> Slice[dict[str, Any]]:
    """For the person who proposes a rate of a group: the cost officer (P10-D14)."""
    authorize(caller, RATE_PROPOSE)
    return skill_groups(after, limit)


def list_rate_cards(
    caller: Caller, *, after: uuid.UUID | None = None, limit: int = 50
) -> Slice[dict[str, Any]]:
    authorize(caller, RATE_READ)
    return _page(RateCard.objects.all(), after, limit).map(views.rate_card)


def list_rate_revisions(
    caller: Caller,
    card_id: uuid.UUID,
    *,
    after: uuid.UUID | None = None,
    limit: int = 50,
    request_id: uuid.UUID | None = None,
) -> Slice[dict[str, Any]]:
    authorize(caller, RATE_READ)
    if not RateCard.objects.filter(pk=card_id).exists():
        raise NotFound()
    access = Access.of(caller)
    qs = RateRevision.objects.filter(card_id=card_id).select_related("labour_rate_run")
    rows = _page(qs, after, limit)
    if access.payroll:
        runs = [r.labour_rate_run_id for r in rows if run_restricted(r.labour_rate_run)]
        log_restricted(caller, "costing.rate_revision", [r for r in runs if r is not None], request_id)
    return rows.map(lambda r: views.rate_revision(r, access))


def list_material_prices(
    caller: Caller, *, material_id: uuid.UUID | None = None, after: uuid.UUID | None = None, limit: int = 50
) -> Slice[dict[str, Any]]:
    authorize(caller, PRICE_READ)
    qs = MaterialPriceRevision.objects.all()
    if material_id is not None:
        qs = qs.filter(material_id=material_id)
    return _page(qs, after, limit).map(views.material_price)


def _operations_of(lines: Iterable[EstimateLine]) -> dict[uuid.UUID, uuid.UUID]:
    """Time standard -> its OPC operation, for the lines of before 1014: they name no operation."""
    timed = (ln for ln in lines if ln.source_kind == LineSourceKind.TIME_STANDARD)
    ids = {ln.source_id for ln in timed if ln.source_id and ln.opc_operation_id is None}
    return dict(TimeStandard.objects.filter(pk__in=ids).values_list("pk", "opc_operation_id"))


def _estimates(caller: Caller, rows: Slice[Estimate], request_id: uuid.UUID | None) -> Slice[dict[str, Any]]:
    access = Access.of(caller)
    ids = [e.pk for e in rows]
    restricted = restricted_runs(ids)
    lines: dict[uuid.UUID, list[EstimateLine]] = defaultdict(list)
    for ln in EstimateLine.objects.filter(estimate_id__in=ids).order_by("estimate_id", "line_no"):
        lines[ln.estimate_id].append(ln)
    if views.shows_cost(access, True):
        log_restricted(
            caller, "costing.estimate", {r for runs in restricted.values() for r in runs}, request_id
        )
    operations = _operations_of(ln for shown in lines.values() for ln in shown) if access.breakdown else {}
    mine = reviewer_kinds(caller) if access.margin else frozenset()

    def review(e: Estimate) -> dict[str, Any]:
        """Only for readers of cost: that a rate is hidden is news to anybody else (REV-1463).
        ``may_review`` adds only what he knows of himself; it is no promise, the review asks again."""
        if not access.margin:
            return {}
        by = views.review_by(e.pk in restricted)
        open_ = machines.ESTIMATE.can(e.status, EstimateStatus.REVIEWED)
        complete = e.completeness == Completeness.COMPLETE
        may = by in mine and e.created_by_id != caller.user_id and open_ and complete
        return {"review_by": by, "may_review": may}

    return rows.map(
        lambda e: {
            **views.estimate(e, lines[e.pk], access, restricted=e.pk in restricted, operations=operations),
            **review(e),
        }
    )


def _not_if_outdated(shown: dict[str, Any], outdated: bool) -> None:
    if outdated and "may_review" in shown:
        shown["may_review"] = False


def get_estimate(
    caller: Caller, estimate_id: uuid.UUID, *, request_id: uuid.UUID | None = None
) -> dict[str, Any]:
    authorize(caller, ESTIMATE_READ)
    row = Estimate.objects.filter(pk=estimate_id).first()
    if row is None:
        raise NotFound()
    shown = _estimates(caller, Slice([row], more=False), request_id)[0]
    # only here: in a list it would cost a calculation per row, and answers of writes are stored for replays
    shown["outdated_kinds"] = outdated_kinds(row, today())
    _not_if_outdated(shown, bool(shown["outdated_kinds"]))
    if can(caller, ESTIMATE_MANAGE, GLOBAL_RECORD):  # the names are open to the cost officer only (P10-D15)
        shown["basis"] = views.basis_names(row.style_revision, row.bom_revision, row.opc_revision)
    return shown


def list_estimates(
    caller: Caller,
    *,
    style_revision_id: uuid.UUID | None = None,
    after: uuid.UUID | None = None,
    limit: int = 50,
    request_id: uuid.UUID | None = None,
) -> Slice[dict[str, Any]]:
    authorize(caller, ESTIMATE_READ)
    qs = Estimate.objects.all()
    if style_revision_id is not None:
        qs = qs.filter(style_revision_id=style_revision_id)
    rows = _page(qs, after, limit)
    known = known_outdated(rows, today())
    shown = _estimates(caller, rows, request_id)
    for e in shown:
        e["known_outdated"] = uuid.UUID(e["id"]) in known
        _not_if_outdated(e, e["known_outdated"])
    return shown


def _current(model: type[BomRevision] | type[OpcRevision], field: str) -> Subquery:
    """Of the one APPROVED revision of the style revision (one at most, by the database)."""
    found = model.objects.filter(style_revision=OuterRef("pk"), status=RevisionStatus.APPROVED)
    return Subquery(found.values(field)[:1])


def list_estimate_bases(
    caller: Caller,
    *,
    style_of: uuid.UUID | None = None,
    search: Callable[[models.QuerySet[StyleRevision]], models.QuerySet[StyleRevision]] | None = None,
    after: uuid.UUID | None = None,
    limit: int = 50,
) -> Slice[dict[str, Any]]:
    """What a new estimate can be calculated on without being outdated at once (P10-D15): every active style
    revision with its approved BOM and OPC revision, by name and number. ``create_estimate`` also takes
    replaced revisions; these are not offered here. ``style_of`` = a style revision: only its style, so the
    present basis is found from an outdated estimate. In the order of the names."""
    authorize(caller, ESTIMATE_MANAGE)
    qs = (
        StyleRevision.objects.filter(**ACTIVE_STYLE)
        .select_related("style__product__product_type", "style__category")
        .annotate(
            **{
                f"{name}_{field}": _current(model, column)
                for name, model in (("bom", BomRevision), ("opc", OpcRevision))
                for field, column in (("pk", "pk"), ("no", f"{name}_no"), ("revision_no", "revision_no"))
            }
        )
        .filter(
            *(
                Exists(m.objects.filter(style_revision=OuterRef("pk"), status=RevisionStatus.APPROVED))
                for m in (BomRevision, OpcRevision)
            )
        )
    )
    if style_of is not None:
        qs = qs.filter(style__in=StyleRevision.objects.filter(pk=style_of).values("style"))
    if search is not None:
        qs = search(qs)
    return _page_by_name(qs, BASIS_ORDER, after, limit).map(views.estimate_basis)


def _quotes(caller: Caller, rows: Slice[Quote], request_id: uuid.UUID | None) -> Slice[dict[str, Any]]:
    access = Access.of(caller)
    revisions: dict[uuid.UUID, list[QuoteRevision]] = defaultdict(list)
    for r in (
        QuoteRevision.objects.filter(quote__in=[q.pk for q in rows])
        .select_related("estimate")
        .order_by("quote_id", "revision_no")
    ):
        revisions[r.quote_id].append(r)
    restricted = restricted_runs({r.estimate_id for rs in revisions.values() for r in rs})
    if views.shows_cost(access, True):
        log_restricted(caller, "costing.quote", {r for runs in restricted.values() for r in runs}, request_id)
    return rows.map(lambda q: views.quote(q, revisions[q.pk], access, restricted=restricted))


def get_quote(caller: Caller, quote_id: uuid.UUID, *, request_id: uuid.UUID | None = None) -> dict[str, Any]:
    authorize(caller, QUOTE_READ)
    row = Quote.objects.filter(pk=quote_id).first()
    if row is None:
        raise NotFound()
    return _quotes(caller, Slice([row], more=False), request_id)[0]


def list_quotes(
    caller: Caller,
    *,
    customer_id: uuid.UUID | None = None,
    after: uuid.UUID | None = None,
    limit: int = 50,
    request_id: uuid.UUID | None = None,
) -> Slice[dict[str, Any]]:
    authorize(caller, QUOTE_READ)
    qs = Quote.objects.all()
    if customer_id is not None:
        qs = qs.filter(customer_id=customer_id)
    return _quotes(caller, _page(qs, after, limit), request_id)
