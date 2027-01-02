"""Programs, program versions, forecast lines, forecast consumption and demand buckets (PHASE_05 / 05.3;
STATE_TRANSITIONS 8.1; PLAN-01; INV-05-01, -12, -13; DEC-089 (a) / DEC-090 (a) APPROVED; 29_36 QA 30).

* Programs (DEC-090 (a)): explicit start / end dates (Jalali labels in the UI), kinds SEASON / MONTH / WEEK /
  CAMPAIGN, a child inside its parent (DB); no period generator.
* Versions: DRAFT (forecast lines editable) -> SUBMITTED (at least one line) -> APPROVED (``planning.program.
  approve``, MFA + BA, approver != maker; the previous APPROVED version of the program -> SUPERSEDED in
  the same
  transaction) / REJECTED (reason). One open (DRAFT / SUBMITTED) version per program; a new version may copy
  the lines of a previous one (lineage ``based_on_version``).
* Forecast lines: the order unit is the product type's unit (DEC-058; never chosen by the caller, so
  pieces and
  pairs are never mixed - INV-05-12); the period lies inside the program period.
* **Forecast consumption (DEC-089 (a))**, on an APPROVED version: a firm order line (``planning_demand_v``)
  consumes the forecast line of the **same program version, same product, same unit**, whose period contains
  the order line's requested due date (an order line without a due date has no period and consumes nothing -
  the 05.2 "period match" gap), and - when the forecast line names them - the same style / customer (a
  customer-specific forecast is consumed only by that customer). Oldest open forecast first (period start,
  creation, id); an order line consumes at most once per version (one ledger row), at most the remaining
  forecast; beyond it the order counts as firm only. **One forecast line per order (REV-0531):** the lines of
  a version never overlap - same product and unit, overlapping periods and overlapping style / customer scopes
  (an empty style / customer overlaps every style / customer) are refused (``FORECAST_LINE_OVERLAP``) when a
  line is added / changed, when a version is submitted and when consumption is previewed, so an order line
  can match at most one forecast line and its excess over that line is counted once, as firm.
  :func:`preview_consumption` returns the rows and a ``preview_hash``; :func:`apply_consumption` recomputes
  and refuses a different hash
  (``CONSUMPTION_PREVIEW_STALE``). Each row records the rule version.
* :func:`demand_buckets`: per forecast line ``total = firm + max(0, forecast - consumed)`` (INV-05-01;
  QA 30: forecast 10000 + order 2000 -> 10000); with non-overlapping lines this equals
  ``max(firm, forecast)`` per line (:func:`bucket_total`).
"""

from __future__ import annotations

import datetime as dt
import re
import uuid
from collections.abc import Iterable
from decimal import Decimal
from typing import Any, Final

from django.db import connection
from django.db.models import Max, Sum
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.commercial.models import CustomerOrderLine
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import unit_of_work
from platform_core.product_identity.models import Product, Style

from .common import PROGRAM_CODE_PATTERN
from .machines import PROGRAM_VERSION
from .models import (
    ForecastConsumption,
    ForecastLine,
    PlanningProgram,
    ProgramKind,
    ProgramVersion,
    ProgramVersionStatus,
)
from .p5common import (
    authorize,
    check_version,
    dec_text,
    decimal_text,
    edge5,
    lock,
    not_same,
    reason5,
    record5,
    sha256_of,
    text5,
)
from .refusals import R5, refuse

READ: Final = "planning.program.read"
MANAGE: Final = "planning.program.manage"
APPROVE: Final = "planning.program.approve"
PRG_RES: Final = "planning.program"
PV_RES: Final = "planning.program_version"
RULE_VERSION: Final = "DEC-089-a-v1"
_CODE_RE: Final = re.compile(PROGRAM_CODE_PATTERN)
_OPEN: Final = (ProgramVersionStatus.DRAFT, ProgramVersionStatus.SUBMITTED)


def _pv_payload(v: ProgramVersion) -> dict[str, Any]:
    return {"id": str(v.pk), "program_id": str(v.program_id), "version_no": v.version_no, "status": v.status}


def _date(value: Any, *, field: str) -> dt.date:
    if not isinstance(value, dt.date) or isinstance(value, dt.datetime):
        refuse(R5.INVALID, field=field)
    return value


def _bump(v: ProgramVersion, caller: Caller) -> None:
    ProgramVersion.objects.filter(pk=v.pk).update(updated_by_id=caller.user_id, updated_at=Now())


# ------------------------------------------------------------------------------------------- programs
def create_program(
    caller: Caller,
    *,
    kind: str,
    code: str,
    title_fa: str,
    period_start: dt.date,
    period_end: dt.date,
    parent_program_id: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> PlanningProgram:
    authorize(caller, MANAGE)
    if kind not in ProgramKind.values:
        refuse(R5.INVALID, field="kind")
    c = text5(code, field="code", max_len=16, required=True)
    if not _CODE_RE.fullmatch(c):
        refuse(R5.INVALID, field="code")
    s, e = _date(period_start, field="period_start"), _date(period_end, field="period_end")
    if e < s:
        refuse(R5.INTERVAL_INVALID, field="period_end")
    title = text5(title_fa, field="title_fa", max_len=200, required=True)
    with unit_of_work(caller.context(request_id)) as uow:
        if PlanningProgram.objects.filter(code=c).exists():
            refuse(R5.INVALID, field="code", detail="the program code is taken")
        if parent_program_id is not None:
            parent = PlanningProgram.objects.filter(pk=parent_program_id).first()
            if parent is None:
                refuse(R5.INVALID, field="parent_program_id")
            if not (parent.period_start <= s and e <= parent.period_end):
                refuse(
                    R5.PERIOD_OUTSIDE_PROGRAM, field="period_start", detail="a child lies inside its parent"
                )
        p = PlanningProgram.objects.create(
            kind=kind,
            code=c,
            title_fa=title,
            period_start=s,
            period_end=e,
            parent_program_id=parent_program_id,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        p.refresh_from_db()
        record5(
            uow,
            resource=PRG_RES,
            verb="create",
            event="created",
            obj=p,
            payload={"id": str(p.pk), "kind": p.kind},
        )
    return p


def create_program_version(
    caller: Caller,
    program_id: uuid.UUID,
    *,
    based_on_version_id: uuid.UUID | None = None,
    change_reason: str = "",
    request_id: uuid.UUID | None = None,
) -> ProgramVersion:
    """A DRAFT version (optionally a copy of the lines of a version of the same program)."""
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        prog = lock(PlanningProgram, program_id)
        if ProgramVersion.objects.filter(program=prog, status__in=_OPEN).exists():
            refuse(R5.OPEN_VERSION_EXISTS, field="program_id")
        last = ProgramVersion.objects.filter(program=prog).aggregate(m=Max("version_no"))["m"] or 0
        why = (
            reason5(change_reason, field="change_reason")
            if last
            else text5(change_reason, field="change_reason", max_len=1000)
        )
        base = None
        if based_on_version_id is not None:
            base = ProgramVersion.objects.filter(pk=based_on_version_id, program=prog).first()
            if base is None:
                refuse(R5.INVALID, field="based_on_version_id")
        v = ProgramVersion.objects.create(
            program=prog,
            version_no=last + 1,
            based_on_version=base,
            change_reason=why,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        if base is not None:
            ForecastLine.objects.bulk_create(
                [
                    ForecastLine(
                        program_version=v,
                        customer_id=ln.customer_id,
                        product_id=ln.product_id,
                        style_id=ln.style_id,
                        quantity=ln.quantity,
                        uom_id=ln.uom_id,
                        period_start=ln.period_start,
                        period_end=ln.period_end,
                        note=ln.note,
                        created_by_id=caller.user_id,
                        updated_by_id=caller.user_id,
                    )
                    for ln in ForecastLine.objects.filter(program_version=base).order_by("period_start", "id")
                ]
            )
        v.refresh_from_db()
        record5(uow, resource=PV_RES, verb="create", event="created", obj=v, payload=_pv_payload(v))
    return v


def _draft_version(version_id: uuid.UUID, expected_version: int) -> ProgramVersion:
    v = lock(ProgramVersion, version_id)
    check_version(v, expected_version)
    if v.status != ProgramVersionStatus.DRAFT:
        refuse(
            R5.STATE_NOT_ALLOWED,
            field="status",
            detail="forecast lines change only while the version is DRAFT",
        )
    return v


def _line_values(
    v: ProgramVersion,
    *,
    product_id: Any,
    style_id: Any,
    customer_id: Any,
    quantity: Any,
    period_start: Any,
    period_end: Any,
) -> dict[str, Any]:
    prog = PlanningProgram.objects.get(pk=v.program_id)
    s, e = _date(period_start, field="period_start"), _date(period_end, field="period_end")
    if e < s:
        refuse(R5.INTERVAL_INVALID, field="period_end")
    if not (prog.period_start <= s and e <= prog.period_end):
        refuse(R5.PERIOD_OUTSIDE_PROGRAM, field="period_start")
    product = Product.objects.select_related("product_type").filter(pk=product_id).first()
    if product is None:
        refuse(R5.INVALID, field="product_id")
    if style_id is not None and not Style.objects.filter(pk=style_id, product_id=product.pk).exists():
        refuse(R5.INVALID, field="style_id", detail="the style belongs to the forecast product")
    return {
        "product_id": product.pk,
        "style_id": style_id,
        "customer_id": customer_id,
        "quantity": decimal_text(quantity, field="quantity", scale=6),
        "uom_id": product.product_type.uom_id,  # DEC-058: the product type's order unit, never chosen
        "period_start": s,
        "period_end": e,
    }


def _scope_overlaps(a: Any, b: Any) -> bool:
    return a is None or b is None or str(a) == str(b)


def lines_overlap(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Pure (REV-0531): two forecast lines could be matched by the same order line - same product and unit,
    overlapping periods (inclusive dates), overlapping style and customer scopes (``None`` = every one)."""
    return (
        str(a["product_id"]) == str(b["product_id"])
        and a["uom"] == b["uom"]
        and a["period_start"] <= b["period_end"]
        and b["period_start"] <= a["period_end"]
        and _scope_overlaps(a["style_id"], b["style_id"])
        and _scope_overlaps(a["customer_id"], b["customer_id"])
    )


def first_overlap(lines: list[dict[str, Any]]) -> tuple[str, str] | None:
    """Pure: the ids of the first pair of overlapping lines (stable order), else ``None``."""
    ordered = sorted(lines, key=lambda f: (f["period_start"], str(f["id"])))
    for i, a in enumerate(ordered):
        for b in ordered[i + 1 :]:
            if b["period_start"] > a["period_end"]:
                break
            if lines_overlap(a, b):
                return str(a["id"]), str(b["id"])
    return None


def _line_dict(ln: ForecastLine) -> dict[str, Any]:
    return {
        "id": str(ln.pk),
        "product_id": ln.product_id,
        "style_id": ln.style_id,
        "customer_id": ln.customer_id,
        "uom": ln.uom_id,
        "period_start": ln.period_start,
        "period_end": ln.period_end,
        "quantity": ln.quantity,
        "created_at": ln.created_at,
    }


def _refuse_overlap(v: ProgramVersion, values: dict[str, Any], *, exclude: uuid.UUID | None = None) -> None:
    """REV-0531: a new / changed line must not overlap another line of the same version (the version row is
    locked by the caller, so two concurrent edits are serialised)."""
    me = {**values, "uom": values["uom_id"], "id": str(exclude or "")}
    others = ForecastLine.objects.filter(program_version=v, product_id=values["product_id"])
    if exclude is not None:
        others = others.exclude(pk=exclude)
    for ln in others:
        if lines_overlap(me, _line_dict(ln)):
            refuse(
                R5.FORECAST_LINE_OVERLAP,
                field="period_start",
                detail="another forecast line of this version covers the same product, period and scope",
            )


def _refuse_overlapping_version(v: ProgramVersion) -> None:
    if first_overlap([_line_dict(ln) for ln in ForecastLine.objects.filter(program_version=v)]) is not None:
        refuse(
            R5.FORECAST_LINE_OVERLAP,
            field="lines",
            detail="two forecast lines of this version cover the same product, period and scope",
        )


def add_forecast_line(
    caller: Caller,
    version_id: uuid.UUID,
    *,
    expected_version: int,
    product_id: uuid.UUID,
    quantity: Any,
    period_start: dt.date,
    period_end: dt.date,
    customer_id: uuid.UUID | None = None,
    style_id: uuid.UUID | None = None,
    note: str = "",
    request_id: uuid.UUID | None = None,
) -> ForecastLine:
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        v = _draft_version(version_id, expected_version)
        values = _line_values(
            v,
            product_id=product_id,
            style_id=style_id,
            customer_id=customer_id,
            quantity=quantity,
            period_start=period_start,
            period_end=period_end,
        )
        _refuse_overlap(v, values)
        ln = ForecastLine.objects.create(
            program_version=v,
            note=text5(note, field="note", max_len=500),
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
            **values,
        )
        _bump(v, caller)
        v.refresh_from_db()
        record5(
            uow,
            resource=PV_RES,
            verb="add_forecast_line",
            event="forecast_changed",
            obj=v,
            payload={**_pv_payload(v), "change": "LINE_ADDED", "ref_id": str(ln.pk)},
        )
    return ln


def update_forecast_line(
    caller: Caller,
    line_id: uuid.UUID,
    *,
    expected_version: int,
    quantity: Any,
    period_start: dt.date | None = None,
    period_end: dt.date | None = None,
    request_id: uuid.UUID | None = None,
) -> ForecastLine:
    """``expected_version`` is the version's row version (the optimistic-lock unit of its lines)."""
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        ln = ForecastLine.objects.filter(pk=line_id).first()
        if ln is None:
            raise NotFound()
        v = _draft_version(ln.program_version_id, expected_version)
        values = _line_values(
            v,
            product_id=ln.product_id,
            style_id=ln.style_id,
            customer_id=ln.customer_id,
            quantity=quantity,
            period_start=period_start or ln.period_start,
            period_end=period_end or ln.period_end,
        )
        _refuse_overlap(v, values, exclude=ln.pk)
        ForecastLine.objects.filter(pk=ln.pk).update(updated_by_id=caller.user_id, updated_at=Now(), **values)
        _bump(v, caller)
        v.refresh_from_db()
        ln.refresh_from_db()
        record5(
            uow,
            resource=PV_RES,
            verb="update_forecast_line",
            event="forecast_changed",
            obj=v,
            payload={**_pv_payload(v), "change": "LINE_UPDATED", "ref_id": str(ln.pk)},
        )
    return ln


def remove_forecast_line(
    caller: Caller, line_id: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> ProgramVersion:
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        ln = ForecastLine.objects.filter(pk=line_id).first()
        if ln is None:
            raise NotFound()
        v = _draft_version(ln.program_version_id, expected_version)
        ForecastLine.objects.filter(pk=ln.pk).delete()
        _bump(v, caller)
        v.refresh_from_db()
        record5(
            uow,
            resource=PV_RES,
            verb="remove_forecast_line",
            event="forecast_changed",
            obj=v,
            payload={**_pv_payload(v), "change": "LINE_REMOVED", "ref_id": str(line_id)},
        )
    return v


def submit_program_version(
    caller: Caller, version_id: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> ProgramVersion:
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        v = lock(ProgramVersion, version_id)
        check_version(v, expected_version)
        edge5(PROGRAM_VERSION, v.status, ProgramVersionStatus.SUBMITTED)
        if not ForecastLine.objects.filter(program_version=v).exists():
            refuse(R5.PROGRAM_VERSION_EMPTY, field="lines")
        _refuse_overlapping_version(v)  # e.g. lines copied from a version written before REV-0531
        ProgramVersion.objects.filter(pk=v.pk).update(
            status=ProgramVersionStatus.SUBMITTED,
            submitted_by_id=caller.user_id,
            submitted_at=Now(),
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        v.refresh_from_db()
        record5(uow, resource=PV_RES, verb="submit", event="submitted", obj=v, payload=_pv_payload(v))
    return v


def decide_program_version(
    caller: Caller,
    version_id: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> ProgramVersion:
    authorize(caller, APPROVE)
    note = text5(reason, field="reason", max_len=1000) if approve else reason5(reason, max_len=1000)
    target = ProgramVersionStatus.APPROVED if approve else ProgramVersionStatus.REJECTED
    with unit_of_work(caller.context(request_id)) as uow:
        v = lock(ProgramVersion, version_id)
        check_version(v, expected_version)
        not_same(caller, v.created_by_id, R5.APPROVER_IS_MAKER, field="version")
        edge5(PROGRAM_VERSION, v.status, target)
        if approve:
            for old in ProgramVersion.objects.select_for_update().filter(
                program_id=v.program_id, status=ProgramVersionStatus.APPROVED
            ):
                ProgramVersion.objects.filter(pk=old.pk).update(
                    status=ProgramVersionStatus.SUPERSEDED, updated_by_id=caller.user_id, updated_at=Now()
                )
                old.refresh_from_db()
                record5(
                    uow,
                    resource=PV_RES,
                    verb="supersede",
                    event="superseded",
                    obj=old,
                    payload=_pv_payload(old),
                )
        ProgramVersion.objects.filter(pk=v.pk).update(
            status=target,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            decision_reason=note,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        v.refresh_from_db()
        record5(
            uow,
            resource=PV_RES,
            verb="approve" if approve else "reject",
            event="approved" if approve else "rejected",
            obj=v,
            payload=_pv_payload(v),
            reason=note,
        )
    return v


# ------------------------------------------------------------------------------------------- consumption
# ``quantity`` is what is still owed (09.6), ``ordered_quantity`` what the line consumes of a forecast.
# Delivered pieces were real demand: a line that has left altogether owes nothing, but it still consumes its
# forecast.
_DEMAND_SQL: Final = """
SELECT d.order_line_id, d.customer_id, d.serial_id, d.product_id, d.style_id, d.quantity, d.uom_code,
       d.requested_due_date, l.quantity AS ordered_quantity
  FROM public.planning_demand_v d JOIN public.commercial_customer_order_line l ON l.id = d.order_line_id
UNION ALL
SELECT l.id, o.customer_id, l.serial_id, st.product_id, l.style_id, 0, l.uom_code,
       l.requested_due_date, l.quantity
  FROM public.commercial_customer_order_line l
  JOIN public.commercial_customer_order o ON o.id = l.order_id
  JOIN public.identity_style st ON st.id = l.style_id
 WHERE o.status IN ('PARTIAL_FULFILLED', 'FULFILLED') AND l.status = 'CONFIRMED'
   AND NOT EXISTS (SELECT 1 FROM public.planning_demand_v d WHERE d.order_line_id = l.id)
"""


def _demand() -> list[dict[str, Any]]:
    with connection.cursor() as cur:
        cur.execute(_DEMAND_SQL)
        cols = [c[0] for c in cur.description or ()]
        rows = [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]
    created = dict(
        CustomerOrderLine.objects.filter(pk__in=[r["order_line_id"] for r in rows]).values_list(
            "pk", "created_at"
        )
    )
    return sorted(rows, key=lambda r: (created.get(r["order_line_id"]), str(r["order_line_id"])))


def line_matches(f: dict[str, Any], o: dict[str, Any]) -> bool:
    """Pure DEC-089 (a) predicate: the firm order line ``o`` falls in the forecast line ``f`` (same product
    and unit, due date inside the period, same style / customer when the forecast names them)."""
    due = o["requested_due_date"]
    return not (
        due is None
        or str(f["product_id"]) != str(o["product_id"])
        or f["uom"] != o["uom_code"]
        or not f["period_start"] <= due <= f["period_end"]
        or (f["style_id"] is not None and str(f["style_id"]) != str(o["style_id"]))
        or (f["customer_id"] is not None and str(f["customer_id"]) != str(o["customer_id"]))
    )


def match_consumption(
    forecast: list[dict[str, Any]], consumed: dict[str, Decimal], orders: list[dict[str, Any]], done: set[str]
) -> list[dict[str, Any]]:
    """Pure DEC-089 (a) matcher. ``forecast`` rows: id, product_id, style_id, customer_id, uom, period_start,
    period_end, quantity (Decimal), created_at; ``consumed``: forecast id -> already consumed;
    ``orders``: firm order lines in processing order (``ordered_quantity``, if given, is what they consume);
    ``done``: order lines that already consumed in this version.

    The lines must not overlap (:func:`first_overlap` is ``None``, REV-0531): then an order line matches at
    most one forecast line and consumes ``min(order, remaining)`` of it - the excess is firm demand only."""
    if first_overlap(forecast) is not None:
        raise ValueError("overlapping forecast lines (REV-0531): refuse before matching")
    remaining = {f["id"]: f["quantity"] - consumed.get(f["id"], Decimal(0)) for f in forecast}
    ordered = sorted(forecast, key=lambda f: (f["period_start"], f["created_at"], f["id"]))
    rows = []
    for o in orders:
        olid = str(o["order_line_id"])
        due = o["requested_due_date"]
        if olid in done or due is None:
            continue
        for f in ordered:
            if remaining[f["id"]] <= 0:
                continue
            if not line_matches(f, o):
                continue
            qty = min(Decimal(o.get("ordered_quantity", o["quantity"])), remaining[f["id"]])
            remaining[f["id"]] -= qty
            rows.append(
                {
                    "forecast_line_id": f["id"],
                    "order_line_id": olid,
                    "serial_id": str(o["serial_id"]) if o["serial_id"] else None,
                    "consumed_qty": dec_text(qty),
                    "uom": f["uom"],
                }
            )
            break
    return rows


def _preview(v: ProgramVersion) -> dict[str, Any]:
    forecast = [_line_dict(ln) for ln in ForecastLine.objects.filter(program_version=v)]
    if first_overlap(forecast) is not None:  # never split / double count an order (REV-0531)
        refuse(
            R5.FORECAST_LINE_OVERLAP,
            field="lines",
            detail="two forecast lines of this version cover the same product, period and scope",
        )
    consumed = {
        str(k): Decimal(s)
        for k, s in ForecastConsumption.objects.filter(program_version=v)
        .values("forecast_line_id")
        .annotate(s=Sum("consumed_qty"))
        .values_list("forecast_line_id", "s")
    }
    done = {
        str(x)
        for x in ForecastConsumption.objects.filter(program_version=v).values_list("order_line_id", flat=True)
    }
    rows = match_consumption(forecast, consumed, _demand(), done)
    body = {"program_version_id": str(v.pk), "rule_version": RULE_VERSION, "rows": rows}
    return {**body, "preview_hash": sha256_of(body)}


def firm_demand() -> list[dict[str, Any]]:
    """The firm demand rows (``planning_demand_v``) the consumption rule matches against (05.4
    read models); without the lines that have left altogether."""
    return [o for o in _demand() if o["quantity"] > 0]


def preview_consumption(caller: Caller, version_id: uuid.UUID) -> dict[str, Any]:
    """The ledger rows ``apply_consumption`` would write (always allowed to read)."""
    authorize(caller, READ)
    v = ProgramVersion.objects.filter(pk=version_id).first()
    if v is None:
        raise NotFound()
    if v.status != ProgramVersionStatus.APPROVED:
        refuse(
            R5.STATE_NOT_ALLOWED, field="status", detail="a forecast is consumed only on an APPROVED version"
        )
    return _preview(v)


def apply_consumption(
    caller: Caller, version_id: uuid.UUID, *, preview_hash: str, request_id: uuid.UUID | None = None
) -> dict[str, Any]:
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        v = lock(ProgramVersion, version_id)
        if v.status != ProgramVersionStatus.APPROVED:
            refuse(
                R5.STATE_NOT_ALLOWED,
                field="status",
                detail="a forecast is consumed only on an APPROVED version",
            )
        pv = _preview(v)
        if pv["preview_hash"] != preview_hash:
            refuse(R5.CONSUMPTION_PREVIEW_STALE, field="preview_hash")
        for row in pv["rows"]:
            ForecastConsumption.objects.create(
                program_version=v,
                forecast_line_id=row["forecast_line_id"],
                order_line_id=row["order_line_id"],
                serial_id=row["serial_id"],
                consumed_qty=Decimal(row["consumed_qty"]),
                uom_id=row["uom"],
                rule_version=RULE_VERSION,
                preview_hash=preview_hash,
                created_by_id=caller.user_id,
            )
        record5(
            uow,
            resource=PV_RES,
            verb="apply_consumption",
            event="consumption_applied",
            obj=v,
            payload={
                **_pv_payload(v),
                "consumed_lines": len(pv["rows"]),
                "preview_sha256": preview_hash,
                "rule_version": RULE_VERSION,
            },
        )
    return pv


def bucket_total(forecast: Decimal, consumed: Decimal, firm: Decimal) -> Decimal:
    """Pure INV-05-01: ``firm + max(0, forecast - consumed)``. With non-overlapping lines ``consumed`` =
    ``min(firm, forecast)``, so the total is ``max(firm, forecast)`` (never a double count)."""
    return firm + max(Decimal(0), forecast - consumed)


def valid_consumption(forecast: Decimal, ordered: Iterable[Decimal]) -> Decimal:
    """Pure (REV-1947): how much of a forecast line its consumption really covers now. ``ordered`` = the
    present ordered quantities of the matching order lines that have a ledger row. Together they cover what
    they order, at most the whole forecast - whichever of them took it first."""
    return min(forecast, sum(ordered, Decimal(0)))


def demand_buckets(caller: Caller, version_id: uuid.UUID) -> list[dict[str, Any]]:
    """INV-05-01 per forecast line: total = firm + max(0, forecast - consumed) (quantities as text, one unit).

    05.4 (REV-0536): ``firm`` is **every** firm order line matching the forecast line (:func:`line_matches`:
    product, unit, due date in the period, style / customer when named) - also the orders that found the line
    already exhausted and have no ledger row - so the bucket never under-states firm demand. With
    non-overlapping lines (REV-0531) an order matches at most one line, so no order is counted twice across
    buckets. ``consumption_pending`` = a matching order has no ledger row while the line still has forecast
    left: until the consumption is applied (DEC-089 (a)) that order is counted as firm AND inside the
    remaining forecast (the API reports it as a problem, never silently).

    05.6 (REV-0539): a ledger row whose order line no longer matches the forecast line (the order was
    cancelled / released back, its due date moved out of the period or its product / style changed) is
    **stale**: it is still shown in ``consumed`` (the ledger is append-only and a consumption reversal is not
    decided, DEC-089) but it no longer reduces the remaining forecast - ``remaining`` / ``total`` are
    recomputed from the valid rows only (``consumed_stale`` = the excluded quantity, ``consumption_stale``
    flags the bucket).

    09.6: ``firm`` is what is still owed. Pieces that have left keep their part of the forecast consumed, so a
    delivery lowers the total and never gives the forecast back. A **lowered quantity** does (REV-1941): the
    customer no longer wants these pieces and the forecast expects them again. What the ledger holds is
    weighed per forecast line, not row by row (REV-1947, :func:`valid_consumption`): what one order gives back
    is first taken by the other orders of the line that found too little of it left. ``consumed_stale`` is
    what the ledger holds beyond that."""
    authorize(caller, READ)
    v = ProgramVersion.objects.filter(pk=version_id).first()
    if v is None:
        raise NotFound()
    orders = _demand()
    out = []
    for ln in ForecastLine.objects.filter(program_version=v).order_by("period_start", "created_at", "id"):
        ledger = list(ForecastConsumption.objects.filter(program_version=v, forecast_line=ln))
        consumed = sum((c.consumed_qty for c in ledger), Decimal(0))
        in_ledger = {str(c.order_line_id) for c in ledger}
        f = _line_dict(ln)
        matching = [o for o in orders if line_matches(f, o)]
        ordered = {str(o["order_line_id"]): Decimal(o["ordered_quantity"]) for o in matching}
        firm = sum((Decimal(o["quantity"]) for o in matching), Decimal(0))
        valid = valid_consumption(ln.quantity, (q for k, q in ordered.items() if k in in_ledger))
        stale = max(Decimal(0), consumed - valid)
        remaining = max(Decimal(0), ln.quantity - valid)
        total = bucket_total(ln.quantity, valid, firm)
        pending = remaining > 0 and any(str(o["order_line_id"]) not in in_ledger for o in matching)
        out.append(
            {
                "forecast_line_id": str(ln.pk),
                "product_id": str(ln.product_id),
                "style_id": str(ln.style_id) if ln.style_id else None,
                "customer_id": str(ln.customer_id) if ln.customer_id else None,
                "period_start": ln.period_start.isoformat(),
                "period_end": ln.period_end.isoformat(),
                "uom": ln.uom_id,
                "forecast": dec_text(ln.quantity),
                "consumed": dec_text(consumed),
                "firm": dec_text(firm),
                "firm_orders": sum(1 for o in matching if o["quantity"] > 0),
                "remaining_forecast": dec_text(remaining),
                "total_demand": dec_text(total),
                "consumption_pending": pending,
                "consumed_stale": dec_text(stale),
                "consumption_stale": stale > 0,
            }
        )
    return out
