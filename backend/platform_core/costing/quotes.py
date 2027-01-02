"""Quotes and their revisions (PHASE_10 / 10.3; discovery 6.3, INV-10-05).

DRAFT -> REVIEWED -> ISSUED -> EXPIRED | REVISED | WITHDRAWN. The content of a revision never changes after
its insert; a change is a new revision. The price and the margin basis are typed (P10-D4 is open: no fixed
margin or validity); the margin is price minus unit cost, stored only when the estimate is COMPLETE. The
author neither reviews nor issues. Issuing needs a REVIEWED estimate and a last valid day that is not past;
it closes the revision issued before, and an older revision never replaces a newer one. Nothing is extended in
place, and fresh prices are needed after a validity has ended (:func:`_fresh_prices`). Draft, review and issue
also need an ACTIVE customer and an estimate that is still up to date (``outdated``, P10-D13). Both can change
in between, so issue asks again under the lock of the unit of work. A valid offer is therefore renewed on
the same estimate only while nothing in it has changed, and only once (:func:`_renewal`, DEC-176). An issued
offer is never touched by any of this; it becomes EXPIRED by :func:`quote_sweep` after its last valid day
(Tehran); a draft or reviewed one has no such state and cannot be issued with a past day.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any, Final

from django.db.models import Max, QuerySet
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.context import Actor, RequestContext
from platform_core.engine.uow import NothingToDo, UnitOfWork, unit_of_work, unit_of_work_or_nothing
from platform_core.jobs.sweeps import PAGE, Sweep
from platform_core.product_identity.jalali import TEHRAN
from platform_core.product_identity.models import Customer, PartyStatus

from . import machines, policy
from .models import (
    QUOTE_ISSUED,
    Completeness,
    Estimate,
    EstimateStatus,
    Quote,
    QuoteRevision,
    QuoteStatus,
)
from .outdated import require_current
from .p10common import (
    authorize,
    check_version,
    day,
    decimal_in,
    document_no,
    edge,
    lock,
    not_maker,
    one,
    text,
    today,
    write,
)
from .pure import exact, unit_cost
from .refusals import R10, refuse

MANAGE: Final = "costing.quote.manage"
ISSUE: Final = "costing.quote.issue"
QUOTE: Final = "costing.quote"
REVISION: Final = "costing.quote_revision"


def _write(uow: UnitOfWork, verb: str, event: str, rev: QuoteRevision, before: str | None = None) -> None:
    write(
        uow,
        REVISION,
        verb,
        event,
        rev,
        before=before,
        quote_id=rev.quote_id,
        estimate_id=rev.estimate_id,
        revision_no=rev.revision_no,
    )


def _touch(quote_id: uuid.UUID, by: uuid.UUID | None) -> None:
    """The quote is shown with its revisions, so every change of one moves the version of the quote."""
    Quote.objects.filter(pk=quote_id).update(updated_by_id=by)


def _fresh_prices(customer_id: uuid.UUID, estimate: Estimate, on: dt.date) -> None:
    """After the validity of an offer has ended, the same customer gets the same style revision only with an
    estimate that is later in both its date and the day it was calculated. This holds over all quotes of the
    customer: DEC-176, first question. A withdrawn offer counts once its last valid day is
    over. An estimate of a future day is not usable yet."""
    if estimate.as_of > on:
        refuse(R10.INVALID, field="estimate_id", detail="the estimate is of a future day")
    ended = QuoteRevision.objects.filter(
        quote__customer_id=customer_id,
        estimate__style_revision_id=estimate.style_revision_id,
        status__in=(QuoteStatus.ISSUED, QuoteStatus.EXPIRED, QuoteStatus.WITHDRAWN),
        valid_until__lt=on,
        valid_until__gte=min(estimate.as_of, estimate.created_at.astimezone(TEHRAN).date()),
    )
    if ended.exists():
        refuse(
            R10.QUOTE_EXPIRED,
            field="estimate_id",
            detail="the validity has ended: a new revision needs an estimate of a later date",
        )


def _renewal(customer_id: uuid.UUID, estimate: Estimate, last_day: dt.date | None) -> None:
    """DEC-176, second question (REV-1084), PROVISIONAL: a valid offer is renewed once on old figures.

    Offers are compared only with offers of the same customer, style revision and quantity, over all quotes,
    in the order of their issue; withdrawn and replaced ones count. A RENEWAL has a later last valid day than
    the offer issued just before it, on an estimate that was calculated before that one was issued. So first
    offers for several quantities are none (REV-1622), a corrected price until the same or an earlier day is
    none, and a far day that was withdrawn or shortened hides nothing (REV-1623). The price does not matter.
    After ``policy.RENEWALS_WITHOUT_FRESH_ESTIMATE`` of them the next one needs an estimate calculated after
    the last renewal was issued. Issue decides, under the lock of the unit of work; a draft without a last
    valid day is not judged yet."""
    limit = policy.RENEWALS_WITHOUT_FRESH_ESTIMATE
    if limit is None or last_day is None:
        return
    rows = (
        QuoteRevision.objects.filter(
            quote__customer_id=customer_id,
            estimate__style_revision_id=estimate.style_revision_id,
            estimate__quantity=estimate.quantity,
            status__in=QUOTE_ISSUED,
        )
        .order_by("issued_at")
        .values_list("estimate__created_at", "issued_at", "valid_until")
    )
    used, before = 0, None
    for calculated, issued_at, until in rows:
        assert issued_at is not None and until is not None  # ck_costing_quote_revision_issued_pair, _validity
        if issued_at >= estimate.created_at and _prolongs(until, calculated, before):
            used += 1
        before = (issued_at, until)
    if used >= limit and _prolongs(last_day, estimate.created_at, before):
        refuse(
            R10.QUOTE_RENEWAL_USED,
            field="estimate_id",
            detail="a longer validity needs an estimate calculated after the last renewal of the offer",
        )


def _prolongs(until: dt.date, calculated: dt.datetime, before: tuple[dt.datetime, dt.date] | None) -> bool:
    """``before`` = the issue and the last valid day of the offer just before; the old figures are those from
    before its issue."""
    return before is not None and calculated <= before[0] and until > before[1]


def _usable(customer_id: uuid.UUID, estimate: Estimate, last_day: dt.date | None) -> None:
    """The customer is ACTIVE, as for orders (``commercial/orders``), and a new offer until ``last_day``
    may be based on the estimate today."""
    if not Customer.objects.filter(pk=customer_id, status=PartyStatus.ACTIVE).exists():
        refuse(R10.MASTER_NOT_ACTIVE, field="customer_id")
    on = today()
    _fresh_prices(customer_id, estimate, on)
    require_current(estimate, on)
    _renewal(customer_id, estimate, last_day)


def _margin(price: Decimal, estimate: Estimate) -> Decimal | None:
    if estimate.completeness != Completeness.COMPLETE or estimate.total_amount_rial is None:
        return None
    with exact():
        return price - unit_cost(estimate.total_amount_rial, estimate.quantity)


def _insert(
    uow: UnitOfWork,
    caller: Caller,
    quote: Quote,
    *,
    estimate_id: Any,
    unit_price_rial: Any,
    margin_basis: Any,
    valid_until: Any,
) -> QuoteRevision:
    price = decimal_in(unit_price_rial, field="unit_price_rial", places=4)
    basis = text(margin_basis, field="margin_basis")
    last_day = None if valid_until is None else day(valid_until, field="valid_until")
    estimate = one(
        Estimate.objects.filter(status__in=(EstimateStatus.CALCULATED, EstimateStatus.REVIEWED)),
        estimate_id,
        field="estimate_id",
    )
    _usable(quote.customer_id, estimate, last_day)
    last = QuoteRevision.objects.filter(quote=quote).aggregate(m=Max("revision_no"))["m"] or 0
    rev = QuoteRevision.objects.create(
        quote=quote,
        revision_no=last + 1,
        estimate=estimate,
        unit_price_rial=price,
        margin_amount_rial=_margin(price, estimate),
        margin_basis=basis,
        valid_until=last_day,
        created_by_id=caller.user_id,
        updated_by_id=caller.user_id,
    )
    rev.refresh_from_db()
    _write(uow, "create", "created", rev)
    return rev


def create_quote(
    caller: Caller,
    *,
    customer_id: Any,
    estimate_id: Any,
    unit_price_rial: Any,
    margin_basis: Any,
    valid_until: Any = None,
    request_id: uuid.UUID | None = None,
) -> Quote:
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        customer = one(Customer.objects.all(), customer_id, field="customer_id")
        quote = Quote.objects.create(
            quote_no=document_no("QT"),
            customer=customer,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        quote.refresh_from_db()
        write(uow, QUOTE, "create", "created", quote)
        _insert(
            uow,
            caller,
            quote,
            estimate_id=estimate_id,
            unit_price_rial=unit_price_rial,
            margin_basis=margin_basis,
            valid_until=valid_until,
        )
    return quote


def revise_quote(
    caller: Caller,
    quote_id: uuid.UUID,
    *,
    estimate_id: Any,
    unit_price_rial: Any,
    margin_basis: Any,
    valid_until: Any = None,
    expected_version: int | None,
    request_id: uuid.UUID | None = None,
) -> QuoteRevision:
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        quote = lock(Quote, quote_id)
        check_version(quote, expected_version)
        rev = _insert(
            uow,
            caller,
            quote,
            estimate_id=estimate_id,
            unit_price_rial=unit_price_rial,
            margin_basis=margin_basis,
            valid_until=valid_until,
        )
        _touch(quote.pk, caller.user_id)
    return rev


def _locked(revision_id: uuid.UUID, expected_version: int | None) -> QuoteRevision:
    rev = lock(QuoteRevision, revision_id)
    check_version(rev, expected_version)
    return rev


def _not_issued(rev: QuoteRevision) -> None:
    if rev.status in QUOTE_ISSUED:
        refuse(R10.QUOTE_ISSUED_IMMUTABLE, field="status", detail="make a new revision")


def review_quote_revision(
    caller: Caller,
    revision_id: uuid.UUID,
    *,
    note: Any,
    expected_version: int | None,
    request_id: uuid.UUID | None = None,
) -> QuoteRevision:
    authorize(caller, MANAGE)
    why = text(note, field="note")
    with unit_of_work(caller.context(request_id)) as uow:
        rev = _locked(revision_id, expected_version)
        not_maker(caller, rev.created_by_id)
        _not_issued(rev)
        edge(machines.QUOTE, rev.status, QuoteStatus.REVIEWED)
        if rev.margin_amount_rial is None:
            refuse(R10.ESTIMATE_INCOMPLETE, field="estimate_id")
        _usable(rev.quote.customer_id, rev.estimate, rev.valid_until)
        QuoteRevision.objects.filter(pk=rev.pk).update(
            status=QuoteStatus.REVIEWED,
            reviewed_by_id=caller.user_id,
            reviewed_at=Now(),
            review_note=why,
            updated_by_id=caller.user_id,
        )
        rev.refresh_from_db()
        _touch(rev.quote_id, caller.user_id)
        _write(uow, "review", "reviewed", rev, before=QuoteStatus.DRAFT)
    return rev


def _close(
    uow: UnitOfWork, by: uuid.UUID | None, rev: QuoteRevision, to: QuoteStatus, reason: str = ""
) -> None:
    """``by`` = the acting person, None for the sweep."""
    edge(machines.QUOTE, rev.status, to)
    QuoteRevision.objects.filter(pk=rev.pk).update(
        status=to, closed_at=Now(), close_reason=reason, updated_by_id=by
    )
    rev.refresh_from_db()
    verb, event = {
        QuoteStatus.REVISED: ("revise", "revised"),
        QuoteStatus.EXPIRED: ("expire", "expired"),
        QuoteStatus.WITHDRAWN: ("withdraw", "withdrawn"),
    }[to]
    _write(uow, verb, event, rev, before=QuoteStatus.ISSUED)


def issue_quote_revision(
    caller: Caller,
    revision_id: uuid.UUID,
    *,
    valid_until: Any,
    note: Any,
    expected_version: int | None,
    request_id: uuid.UUID | None = None,
) -> QuoteRevision:
    authorize(caller, ISSUE)
    last_day = day(valid_until, field="valid_until")
    why = text(note, field="note")
    with unit_of_work(caller.context(request_id)) as uow:
        rev = _locked(revision_id, expected_version)
        not_maker(caller, rev.created_by_id)
        _not_issued(rev)
        edge(machines.QUOTE, rev.status, QuoteStatus.ISSUED)
        on = today()
        if last_day < on:
            refuse(R10.QUOTE_EXPIRED, field="valid_until", detail="the last valid day is past")
        estimate = lock(Estimate, rev.estimate_id)
        if estimate.status != EstimateStatus.REVIEWED:
            refuse(R10.ESTIMATE_NOT_REVIEWED, field="estimate_id")
        _usable(rev.quote.customer_id, estimate, last_day)
        if QuoteRevision.objects.filter(
            quote_id=rev.quote_id, revision_no__gt=rev.revision_no, status__in=QUOTE_ISSUED
        ).exists():
            refuse(R10.STATE_NOT_ALLOWED, field="revision_no", detail="a newer revision was already issued")
        old = QuoteRevision.objects.select_for_update().filter(
            quote_id=rev.quote_id, status=QuoteStatus.ISSUED
        )
        for issued in old:
            assert issued.valid_until is not None  # ck_costing_quote_revision_validity
            ended = issued.valid_until < on
            _close(uow, caller.user_id, issued, QuoteStatus.EXPIRED if ended else QuoteStatus.REVISED)
        QuoteRevision.objects.filter(pk=rev.pk).update(
            status=QuoteStatus.ISSUED,
            valid_until=last_day,
            issued_by_id=caller.user_id,
            issued_at=Now(),
            issue_note=why,
            updated_by_id=caller.user_id,
        )
        rev.refresh_from_db()
        _touch(rev.quote_id, caller.user_id)
        _write(uow, "issue", "issued", rev, before=QuoteStatus.REVIEWED)
    return rev


def withdraw_quote_revision(
    caller: Caller,
    revision_id: uuid.UUID,
    *,
    reason: Any,
    expected_version: int | None,
    request_id: uuid.UUID | None = None,
) -> QuoteRevision:
    """Ends an issued offer. The author may do it with the issue permission: it approves nothing.
    After the last valid day the offer has ended by itself: it becomes EXPIRED, with the reason kept."""
    authorize(caller, ISSUE)
    why = text(reason, field="reason")
    with unit_of_work(caller.context(request_id)) as uow:
        rev = _locked(revision_id, expected_version)
        ended = rev.valid_until is not None and rev.valid_until < today()
        _close(uow, caller.user_id, rev, QuoteStatus.EXPIRED if ended else QuoteStatus.WITHDRAWN, why)
        _touch(rev.quote_id, caller.user_id)
    return rev


# ---------------------------------------------------------------------------------------------- sweep
def ended_quote_revisions(after: uuid.UUID | None = None) -> QuerySet[QuoteRevision, uuid.UUID]:
    """ISSUED ones after their last valid day (Tehran), in the order of the sweep."""
    due = QuoteRevision.objects.filter(status=QuoteStatus.ISSUED, valid_until__lt=today())
    if after is not None:
        due = due.filter(pk__gt=after)
    return due.order_by("pk").values_list("pk", flat=True)


def quote_sweep(*, page: int = PAGE, request_id: uuid.UUID | None = None) -> Sweep:
    """One run of the job ``quote_expiry_sweep`` (system actor), one transaction per revision."""

    def expire(revision_id: uuid.UUID) -> int:
        done = 0
        with unit_of_work_or_nothing(RequestContext(Actor.system(), request_id=request_id)) as uow:
            rev = (
                QuoteRevision.objects.select_for_update()
                .filter(pk=revision_id, status=QuoteStatus.ISSUED, valid_until__lt=today())
                .first()
            )
            if rev is None:  # closed meanwhile by another run, a newer issue or a withdrawal
                raise NothingToDo
            _close(uow, None, rev, QuoteStatus.EXPIRED)
            _touch(rev.quote_id, None)
            done = 1
        return done

    return Sweep(REVISION, ended_quote_revisions, expire, page=page)
