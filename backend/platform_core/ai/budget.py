"""Cost ceiling of the assistant (PHASE_11 / 11.3, D15; P11-INV-18).

* Before a question runs, the most it can cost is reserved: calls x (largest message + longest answer) x
  tariff. A token is at least one byte, so the bytes of a message bound its tokens. Reserving, and the step to
  RUNNING, are one transaction; the database refuses a reservation above the ceiling, also between two
  runners.
* When the question ends, the reservation is given back and the reported use is booked, in the transaction
  that stores the end. A call without a report costs its upper bound; a call that was never sent costs
  nothing. A report above the reservation is booked up to the reservation, so one wrong figure cannot use up
  the period; ``ai/runner.py`` then stops the gateway, and ``usage_rows`` counts it (``excess_count``).
* There is no ceiling, tariff or currency in the code: until the owner has set them (N11-9) nothing is sent.
"""

from __future__ import annotations

import re
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import ROUND_UP, Decimal
from typing import Any, Final
from zoneinfo import ZoneInfo

from django.db import connection, models
from django.db.models import F, Q

from platform_core.authz.policy import Caller, require_owner_admin
from platform_core.engine.errors import VersionConflict
from platform_core.engine.uow import unit_of_work
from platform_core.rules import gates
from platform_core.rules.p11common import authorize, db_guard, reason_of, record11
from platform_core.rules.refusals import R11, refuse

from .models import AiBudget, AiRequest, AiRequestState, AiUsage, BudgetCalendar, BudgetPeriod
from .policy import LIMITS

SET: Final = "ai.budget.set"
READ: Final = "ai.usage.read"
RESOURCE: Final = "platform.ai_budget"
UNIT: Final = Decimal("0.000001")
COST_ABOVE_BOUND: Final = "COST_REPORT_ABOVE_BOUND"  # error code of a question with an impossible report
_AMOUNT = re.compile(r"[0-9]{1,18}(\.[0-9]{1,6})?")


@dataclass(frozen=True)
class Cost:
    """Use of one question so far."""

    amount: Decimal = Decimal(0)
    input_tokens: int = 0
    output_tokens: int = 0
    unreported: int = 0

    def __add__(self, other: Cost) -> Cost:
        return Cost(
            self.amount + other.amount,
            self.input_tokens + other.input_tokens,
            self.output_tokens + other.output_tokens,
            self.unreported + other.unreported,
        )


def newest() -> AiBudget | None:
    return AiBudget.objects.order_by("-version_no").first()


def price_of(b: AiBudget, input_tokens: int, output_tokens: int) -> Decimal:
    raw: Decimal = (b.input_price * input_tokens + b.output_price * output_tokens) / b.tariff_unit_tokens
    return raw.quantize(UNIT, rounding=ROUND_UP)


def upper_bound_of_call(b: AiBudget, message_bytes: int) -> Cost:
    return Cost(price_of(b, message_bytes + LIMITS.framing_tokens, LIMITS.max_output_tokens), unreported=1)


def upper_bound_of_question(b: AiBudget) -> Decimal:
    one = upper_bound_of_call(b, LIMITS.max_message_bytes).amount
    return max(
        one * LIMITS.max_provider_calls, UNIT
    )  # the database wants a real reservation, also at tariff 0


def _period(b: AiBudget) -> tuple[Any, Any, Decimal]:
    """(today, first day of the period, used and reserved in the period)."""
    with connection.cursor() as cur:
        cur.execute(
            "SELECT t.d, (public.phase11_ai_period(%s, %s, t.d)).first_day,"
            " public.phase11_ai_period_used(%s, t.d, NULL) FROM (SELECT public.phase11_ai_today() AS d) t",
            [b.period, b.month_calendar, b.pk],
        )
        row = cur.fetchone()
    assert row is not None
    return row[0], row[1], Decimal(row[2] or 0)


def state() -> str:
    b = newest()
    if b is None:
        return "NOT_SET"
    return "REACHED" if _period(b)[2] + upper_bound_of_question(b) > b.ceiling_amount else "WITHIN"


def require_room() -> None:
    now = state()
    if now == "NOT_SET":
        refuse(R11.AI_BUDGET_NOT_SET, detail="the owner sets the cost ceiling first")
    if now == "REACHED":
        refuse(R11.AI_BUDGET_REACHED, detail="the cost ceiling of this period is reached")


# ------------------------------------------------------------------------------------- reserve and settle
def reserve(provider_key: str) -> tuple[AiUsage, Decimal, AiBudget]:
    """Inside the unit of work that starts the question. Refused by the database above the ceiling."""
    b = newest()
    if b is None:
        refuse(R11.AI_BUDGET_NOT_SET)
    today, first, _used = _period(b)
    amount = upper_bound_of_question(b)
    row, _new = AiUsage.objects.get_or_create(
        day=today,
        provider_key=provider_key,
        currency=b.currency,
        defaults={"budget": b, "period_started_on": first},
    )
    row = AiUsage.objects.select_for_update().get(pk=row.pk)
    with db_guard():
        AiUsage.objects.filter(pk=row.pk).update(
            budget=b,
            period_started_on=first,
            reserved_amount=F("reserved_amount") + amount,
            request_count=F("request_count") + 1,
        )
    return row, amount, b


def settle(request: AiRequest, cost: Cost) -> None:
    """After the request has left RUNNING, in the same unit of work. A settled request is left alone."""
    if request.usage_id is None or request.charged_amount is not None:
        return
    booked = min(cost.amount, request.reserved_amount or Decimal(0))
    AiRequest.objects.filter(pk=request.pk).update(
        charged_amount=booked, input_tokens=cost.input_tokens, output_tokens=cost.output_tokens
    )
    AiUsage.objects.filter(pk=request.usage_id).update(
        reserved_amount=F("reserved_amount") - (request.reserved_amount or 0),
        spent_amount=F("spent_amount") + booked,
        input_tokens=F("input_tokens") + cost.input_tokens,
        output_tokens=F("output_tokens") + cost.output_tokens,
        unreported_count=F("unreported_count") + cost.unreported,
        refused_count=F("refused_count") + (1 if request.state == AiRequestState.REFUSED else 0),
        failed_count=F("failed_count") + (1 if request.state == AiRequestState.FAILED else 0),
    )


# ------------------------------------------------------------------------------------------ administration
def _amount(value: object, field: str) -> Decimal:
    if not isinstance(value, str) or not _AMOUNT.fullmatch(value):
        refuse(R11.INVALID, field=field, detail="a decimal number as text")
    return Decimal(value)


def set_budget(
    caller: Caller,
    *,
    expected_version: int,
    period: str,
    ceiling_amount: str,
    currency: str,
    input_price: str,
    output_price: str,
    tariff_unit_tokens: int,
    reason: str,
    month_calendar: str | None = None,
    request_id: uuid.UUID | None = None,
) -> AiBudget:
    """A new version. ``expected_version`` = the ``row_version`` that was shown (1 while nothing is set)."""
    authorize(caller, SET)
    require_owner_admin(caller)
    gates.require_operation("setAiBudget")
    why = reason_of(reason)
    ceiling = _amount(ceiling_amount, "ceiling_amount")
    if ceiling <= 0:
        refuse(R11.INVALID, field="ceiling_amount", detail="more than zero")
    prices = [_amount(input_price, "input_price"), _amount(output_price, "output_price")]
    if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
        refuse(R11.INVALID, field="currency")
    if type(tariff_unit_tokens) is not int or not 1 <= tariff_unit_tokens <= 2**31 - 1:
        refuse(R11.INVALID, field="tariff_unit_tokens")
    if period not in BudgetPeriod.values:
        refuse(R11.INVALID, field="period")
    if period == BudgetPeriod.MONTH and month_calendar not in BudgetCalendar.values:
        refuse(R11.REQUIRED, field="month_calendar", detail="Jalali or Gregorian month: part of N11-9")
    if period == BudgetPeriod.DAY and month_calendar is not None:
        refuse(R11.INVALID, field="month_calendar", detail="only for a month")
    with unit_of_work(caller.context(request_id)) as uow:  # its chain lock makes the version check safe
        before = newest()
        if expected_version != row_version(before):
            raise VersionConflict()
        with db_guard():
            b = AiBudget.objects.create(
                version_no=before.version_no + 1 if before else 1,
                period=period,
                month_calendar=month_calendar,
                ceiling_amount=ceiling,
                currency=currency,
                input_price=prices[0],
                output_price=prices[1],
                tariff_unit_tokens=tariff_unit_tokens,
                set_by_id=caller.user_id,
                reason=why,
            )
        b.refresh_from_db()
        record11(
            uow,
            RESOURCE,
            "set",
            "set",
            b,
            {"id": str(b.pk), "version_no": b.version_no, "period": b.period},
            before=_facts(before) if before else None,
            after=_facts(b),
            reason=why,
        )
    return b


def row_version(b: AiBudget | None) -> int:
    return 1 if b is None else b.version_no + 1


def _facts(b: AiBudget) -> dict[str, Any]:
    """Names without ``price`` or ``amount``: the audit filter would hide the value (engine/redaction.py)."""
    return {
        "version_no": b.version_no,
        "period": b.period,
        "month_calendar": b.month_calendar,
        "ceiling": str(b.ceiling_amount),
        "currency": b.currency,
        "tariff_in": str(b.input_price),
        "tariff_out": str(b.output_price),
        "tariff_unit": b.tariff_unit_tokens,
    }


def _text(value: Decimal) -> str:
    return format(value, "f")


def get_budget(caller: Caller) -> dict[str, Any]:
    authorize(caller, READ)
    return view()


def view() -> dict[str, Any]:
    """The newest version and its use in the running period. The caller has checked the right."""
    b = newest()
    out: dict[str, Any] = dict.fromkeys(
        (
            "period",
            "month_calendar",
            "ceiling_amount",
            "currency",
            "input_price",
            "output_price",
            "tariff_unit_tokens",
            "period_started_at",
            "spent_amount",
            "reserved_amount",
            "set_by",
            "set_at",
        )
    )
    out |= {"state": state(), "row_version": row_version(b)}
    if b is None:
        return out
    _today, first, used = _period(b)
    rows = AiUsage.objects.filter(currency=b.currency, day__gte=first).values_list(
        "reserved_amount", flat=True
    )
    reserved = sum(rows, Decimal(0))
    return out | {
        "period": b.period,
        "month_calendar": b.month_calendar,
        "ceiling_amount": _text(b.ceiling_amount),
        "currency": b.currency,
        "input_price": _text(b.input_price),
        "output_price": _text(b.output_price),
        "tariff_unit_tokens": b.tariff_unit_tokens,
        "period_started_at": datetime.combine(first, time(0), ZoneInfo("Asia/Tehran")),
        "spent_amount": _text(used - reserved),
        "reserved_amount": _text(reserved),
        "set_by": str(b.set_by_id),
        "set_at": b.set_at,
    }


def usage_query(
    caller: Caller, *, day_from: date | None = None, day_to: date | None = None
) -> models.QuerySet[AiUsage]:
    """Newest day first, both days included; the view pages through it."""
    authorize(caller, READ)
    rows = AiUsage.objects.order_by("-day", "provider_key", "currency")
    if day_from is not None:
        rows = rows.filter(day__gte=day_from)
    if day_to is not None:
        rows = rows.filter(day__lte=day_to)
    return rows


def usage_rows(caller: Caller, *, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
    return usage_views(list(usage_query(caller)[offset : offset + min(limit, 100)]))


def usage_views(rows: list[AiUsage]) -> list[dict[str, Any]]:
    """``refused_count`` counts questions that had started; a question the filter refused never had a cost
    row."""
    excess = _excess(rows)
    return [
        {
            "day": u.day,
            "provider_key": u.provider_key,
            "request_count": u.request_count,
            "refused_count": u.refused_count,
            "failed_count": u.failed_count,
            "input_tokens": u.input_tokens,
            "output_tokens": u.output_tokens,
            "unreported_count": u.unreported_count,
            "excess_count": excess[u.pk],
            "spent_amount": _text(u.spent_amount),
            "currency": u.currency,
        }
        for u in rows
    ]


def _excess(rows: list[AiUsage]) -> Counter[uuid.UUID | None]:
    """Questions with an impossible report. They are booked in full; without the error code (cancelled in
    between) the reported tokens show it."""
    found = AiRequest.objects.filter(usage__in=rows, charged_amount=F("reserved_amount"))
    return Counter(
        found.filter(
            Q(error_code=COST_ABOVE_BOUND) | Q(input_tokens__gt=0) | Q(output_tokens__gt=0)
        ).values_list("usage_id", flat=True)
    )
