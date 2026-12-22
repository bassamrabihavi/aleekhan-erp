"""Separation, reservation and issue of the material of one serial (PHASE_06 / 06.3; page 18; WH-02 / WH-03,
BOM-02, INV-06-03 / -05 / -06, STATE_TRANSITIONS section 9.4).

* ``create_separation`` (``warehouse.reservation.request``, not gated): the serial must be in the planning
  demand (released order, confirmed line) and its style revision must have a RELEASED technical package
  (``PACKAGE_NOT_RELEASED``); the lines are the PHASE_04 BOM of that package x the order-line quantity, one
  per
  (material, role, colour, finish) - each BOM line counts exactly once (BOM-02). A BOM unit other than the
  material's stock unit needs an APPROVED PHASE_04 factor (``UOM_CONVERSION_MISSING`` otherwise, DEC-017 /
  INV-04-08);
  the requirement is rounded **up** to the 6 decimals of the stock columns (PROVISIONAL). The required grade
  is
  the order's quality requirement text (DEC-058). One OPEN separation per serial
  (``SEPARATION_ALREADY_OPEN``).
* ``reserve_separation`` (``warehouse.reservation.confirm``; gated DEC-015, and DEC-017 for a line that uses a
  conversion): DEC-097 (a) PROVISIONAL - hard reservations of lots; the caller may name the lots (the
  warehouse confirms), otherwise the suggestion order is nearest expiry first, then the oldest lot; DEC-096
  (a)
  exact eligibility (``pure.lot_refusal``); only free stock (on hand - reserved) of RELEASED lots; the
  uncovered
  rest leaves the line in SHORTAGE (raise a GAP). Converging: a replay reserves only what is still missing,
  never twice (WH-02; the 0052 trigger re-checks Σ per line and per balance).
* ``issue_separation`` (``warehouse.issue.post``; gated DEC-015): ISSUE entries only out of active, not
  suspended
  reservations, never more than left (``ISSUE_EXCEEDS_RESERVATION``); idempotent by key.
* ``release_reservation`` / ``cancel_separation`` (``warehouse.reservation.confirm``, not gated: they only
  undo
  reservations, PHASE_06_DISCOVERY section 10), with a reason.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any, Final

from django.db import connection
from django.db.models import Sum
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.commercial.models import CustomerOrder
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import UnitOfWork, unit_of_work
from platform_core.engineering.bom_aggregate import BomTreeInvalid, NodeIn, path_quantities
from platform_core.engineering.bom_models import BomLine, BomNode, LineResolution, WasteSource
from platform_core.engineering.models import TechnicalPackage
from platform_core.material.models import MaterialItem, MaterialUom, MaterialUomConversion
from platform_core.material.units import Unit, approved_factors, find_factor
from platform_core.product_identity.models import Serial

from . import gates
from .holds import reservation_payload
from .machines import LINE, RESERVATION, SEPARATION
from .models import (
    ACTIVE_RESERVATION_STATES,
    ConversionCheck,
    LedgerKind,
    LineState,
    LotBalance,
    LotQualityStatus,
    MaterialLot,
    MaterialReservation,
    ReservationState,
    Separation,
    SeparationLine,
    SeparationStatus,
    StockLedgerEntry,
)
from .postings import PostingResult, Replayed, _post, book_for, guard_replay
from .pure import (
    ZERO,
    Balance,
    BomLineIn,
    LineFacts,
    LotFacts,
    ceil6,
    lot_refusal,
    plan_reservation,
    qty,
    separation_requirements,
    suggest_order,
)
from .pure import text6 as dtext
from .refusals import R6, refuse
from .w6common import (
    authorize,
    check_version,
    db_guard,
    doc_number,
    edge6,
    lock,
    reason6,
    record6,
    text6,
    uuid6,
)

REQUEST: Final = "warehouse.reservation.request"
CONFIRM: Final = "warehouse.reservation.confirm"
ISSUE: Final = "warehouse.issue.post"
SEP_RES: Final = "warehouse.separation"
RES_RES: Final = "warehouse.reservation"
_OPEN_LINE: Final = (LineState.REQUESTED, LineState.RESERVED, LineState.SHORTAGE, LineState.PARTIALLY_ISSUED)


def _sep_payload(s: Separation, lines: int) -> dict[str, Any]:
    return {"id": str(s.pk), "serial_id": str(s.serial_id), "status": s.status, "line_count": lines}


def _demand(serial_id: uuid.UUID) -> tuple[uuid.UUID, Decimal, str] | None:
    with connection.cursor() as cur:
        cur.execute(
            "SELECT order_id, quantity, uom_code FROM public.planning_demand_v WHERE serial_id = %s LIMIT 1",
            [serial_id],
        )
        row = cur.fetchone()
    return (row[0], Decimal(row[1]), str(row[2])) if row else None


def bom_requirements(bom_revision_id: uuid.UUID, multiplier: Decimal) -> dict[Any, Decimal]:
    """BOM-02 aggregate of a (released) BOM revision per (material, role, colour, finish, unit)."""
    nodes = [
        NodeIn(n.pk, n.parent_node_id, n.qty_per_parent)
        for n in BomNode.objects.filter(bom_revision_id=bom_revision_id)
    ]
    try:
        paths = path_quantities(nodes)
    except BomTreeInvalid:
        refuse(R6.BOM_INCOMPLETE, field="bom_revision", detail="the released BOM is not a valid tree")
    lines = [
        BomLineIn(
            ln.pk,
            ln.node_id,
            ln.material_id if ln.resolution == LineResolution.RESOLVED else None,
            ln.role_id,
            ln.colour_id,
            ln.finish_id,
            ln.qty_uom_id,
            ln.net_qty,
            ln.waste_rate if ln.waste_source != WasteSource.UNKNOWN else None,
        )
        for ln in BomLine.objects.filter(bom_revision_id=bom_revision_id).order_by("display_order", "id")
    ]
    return separation_requirements(paths, lines, multiplier)


def create_separation(
    caller: Caller, *, serial_id: Any, note: Any = "", request_id: uuid.UUID | None = None
) -> Separation:
    authorize(caller, REQUEST)
    text6(note, field="note", max_len=500)
    sid = uuid6(serial_id, field="serial_id")
    with unit_of_work(caller.context(request_id)) as uow:
        ser = lock(Serial, sid)
        demand = _demand(ser.pk)
        if demand is None:
            refuse(R6.SERIAL_NOT_IN_DEMAND, field="serial_id")
        order_id, quantity, _unit = demand
        if Separation.objects.filter(serial=ser, status=SeparationStatus.OPEN).exists():
            refuse(R6.SEPARATION_ALREADY_OPEN, field="serial_id")
        pkg = TechnicalPackage.objects.filter(
            style_revision_id=ser.style_revision_id, status="RELEASED"
        ).first()
        if pkg is None or pkg.released_bom_revision_id is None:
            refuse(R6.PACKAGE_NOT_RELEASED, field="serial_id")
        reqs = bom_requirements(pkg.released_bom_revision_id, quantity)
        if not reqs:
            refuse(R6.BOM_INCOMPLETE, field="bom_revision", detail="the released BOM has no material line")
        grade = (
            CustomerOrder.objects.filter(pk=order_id)
            .values_list("required_quality_requirement", flat=True)
            .first()
            or ""
        ).strip()
        units = dict(MaterialUom.objects.values_list("code", "unit_group"))
        mats = {m.pk: m for m in MaterialItem.objects.filter(pk__in={k.material_id for k in reqs})}
        planned: list[dict[str, Any]] = []
        for key, bom_qty in sorted(
            reqs.items(), key=lambda kv: (str(kv[0].material_id), kv[0].role, str(kv[0].colour_id))
        ):
            m = mats[key.material_id]
            bq = ceil6(bom_qty)
            row: dict[str, Any] = {
                "material": m,
                "material_role_id": key.role,
                "colour_id": key.colour_id,
                "finish_id": key.finish_id,
                "bom_qty": bq,
                "bom_uom_id": key.unit,
                "uom_id": m.base_uom_id,
            }
            if key.unit == m.base_uom_id:
                row.update(required_qty=bq, conversion=None, conversion_check=ConversionCheck.NOT_NEEDED)
            else:
                f = find_factor(
                    Unit(key.unit, units[key.unit]),
                    Unit(m.base_uom_id, units[m.base_uom_id]),
                    approved_factors(m.pk),
                    material_id=m.pk,
                )
                if f is None:
                    refuse(
                        R6.UOM_CONVERSION_MISSING,
                        field="material_id",
                        detail="no APPROVED factor from the BOM unit",
                    )
                conv = MaterialUomConversion.objects.get(
                    status="APPROVED", from_uom_id=f.from_code, to_uom_id=f.to_code, material_id=f.material_id
                )
                row.update(
                    required_qty=ceil6(bom_qty * f.factor),
                    conversion=conv,
                    conversion_check=ConversionCheck.APPROVED,
                )
            planned.append(row)
        with db_guard(field="serial_id"):
            sep = Separation.objects.create(
                separation_no=doc_number("separation"),
                serial=ser,
                technical_package=pkg,
                bom_revision_id=pkg.released_bom_revision_id,
                required_grade_text=grade[:64] or None,
                requested_by_id=caller.user_id,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        for row in planned:
            SeparationLine.objects.create(
                separation=sep, created_by_id=caller.user_id, updated_by_id=caller.user_id, **row
            )
        sep.refresh_from_db()
        record6(
            uow,
            resource=SEP_RES,
            verb="create",
            event="created",
            obj=sep,
            payload=_sep_payload(sep, len(planned)),
        )
    return sep


# ------------------------------------------------------------------------------------------- line state
def _covered(line: SeparationLine) -> tuple[Decimal, Decimal]:
    """(reserved-or-issued, issued) of a line: active reservations count fully, closed ones their issue."""
    reserved = ZERO
    issued = ZERO
    for r in MaterialReservation.objects.filter(separation_line=line):
        issued += r.issued_qty
        reserved += (
            r.qty
            if r.state in ACTIVE_RESERVATION_STATES or r.state == ReservationState.ISSUED
            else r.issued_qty
        )
    return reserved, issued


def target_line_state(current: str, required: Decimal, covered: Decimal, issued: Decimal) -> str:
    if issued >= required:
        return LineState.ISSUED
    if issued > 0:
        return LineState.PARTIALLY_ISSUED
    if current == LineState.PARTIALLY_ISSUED:
        return current
    return LineState.RESERVED if covered >= required else LineState.SHORTAGE


def _set_line(caller: Caller, line: SeparationLine, dst: str) -> None:
    if dst == line.state:
        return
    edge6(LINE, line.state, dst, field="state")
    SeparationLine.objects.filter(pk=line.pk).update(
        state=dst, updated_by_id=caller.user_id, updated_at=Now()
    )
    line.refresh_from_db()


def _refresh_line(caller: Caller, line: SeparationLine) -> None:
    covered, issued = _covered(line)
    _set_line(caller, line, target_line_state(line.state, line.required_qty, covered, issued))


# ------------------------------------------------------------------------------------------- reserve
def _lot_facts(lt: MaterialLot) -> LotFacts:
    return LotFacts(
        lt.pk,
        lt.material_id,
        lt.quality_status,
        lt.grade_text,
        lt.expiry_date,
        lt.owner_kind,
        lt.owner_customer_id,
        lt.created_at,
    )


def reserve_separation(
    caller: Caller,
    separation_id: Any,
    *,
    line_ids: Sequence[Any] | None = None,
    picks: Sequence[Mapping[str, Any]] | None = None,
    note: Any = "",
    today: dt.date | None = None,
    request_id: uuid.UUID | None = None,
) -> Separation:
    """``picks`` = [{separation_line_id, lot_id, location_id, qty}] chosen by the warehouse (in that order);
    without picks every open line takes the suggestion order (DEC-097 (a))."""
    authorize(caller, CONFIRM)
    gates.require_operation("reserveSeparation")
    text6(note, field="note", max_len=500)
    with unit_of_work(caller.context(request_id)) as uow:
        sep = lock(Separation, uuid6(separation_id, field="separation_id"))
        if sep.status != SeparationStatus.OPEN:
            refuse(R6.STATE_NOT_ALLOWED, field="status")
        day = today or db_now().date()
        ser = Serial.objects.get(pk=sep.serial_id)
        lines = {
            ln.pk: ln
            for ln in SeparationLine.objects.select_for_update().filter(separation=sep).order_by("id")
        }
        wanted = (
            [uuid6(x, field="separation_line_ids") for x in line_ids]
            if line_ids
            else [k for k, v in lines.items() if v.state in _OPEN_LINE]
        )
        for lid in wanted:
            if lid not in lines:
                raise NotFound()
        if any(lines[lid].conversion_check == ConversionCheck.APPROVED for lid in wanted):
            gates.require_condition("unit_conversion_used", field="separation_line_ids")
        if any(lines[lid].conversion_check == ConversionCheck.MISSING for lid in wanted):
            refuse(R6.UOM_CONVERSION_MISSING, field="separation_line_ids")
        explicit: dict[uuid.UUID, list[tuple[uuid.UUID, uuid.UUID, Decimal]]] = {}
        for i, p in enumerate(picks or ()):
            lid = uuid6(p.get("separation_line_id"), field=f"picks[{i}].separation_line_id")
            if lid not in lines:
                raise NotFound()
            explicit.setdefault(lid, []).append(
                (
                    uuid6(p.get("lot_id"), field=f"picks[{i}].lot_id"),
                    uuid6(p.get("location_id"), field=f"picks[{i}].location_id"),
                    qty(p.get("qty"), field=f"picks[{i}].qty"),
                )
            )
        made = 0
        for lid in wanted if not explicit else list(explicit):
            line = lines[lid]
            if line.state not in (LineState.REQUESTED, LineState.SHORTAGE, LineState.RESERVED):
                refuse(
                    R6.STATE_NOT_ALLOWED, field="separation_line_ids", detail="the line is issued or released"
                )
            covered, _issued = _covered(line)
            need = line.required_qty - covered
            facts = LineFacts(line.material_id, sep.required_grade_text, ser.customer_id)
            if lid in explicit:
                total = sum((q for _l, _loc, q in explicit[lid]), ZERO)
                if total > need:
                    refuse(R6.RESERVATION_EXCEEDS_REQUIREMENT, field="picks")
                plan = []
                for lot_id, loc_id, q in explicit[lid]:
                    lt = lock(MaterialLot, lot_id)
                    reason = lot_refusal(_lot_facts(lt), facts, day)
                    if reason is not None:
                        refuse(reason, field="picks")
                    plan.append((lt, loc_id, q))
            else:
                if need <= 0:
                    _refresh_line(caller, line)
                    continue
                eligible = [
                    lt
                    for lt in MaterialLot.objects.filter(
                        material_id=line.material_id, quality_status=LotQualityStatus.RELEASED
                    )
                    if lot_refusal(_lot_facts(lt), facts, day) is None
                ]
                order = {f.id: n for n, f in enumerate(suggest_order(_lot_facts(lt) for lt in eligible))}
                by_id = {lt.pk: lt for lt in eligible}
                bals = sorted(
                    LotBalance.objects.select_for_update().filter(lot_id__in=list(by_id)),
                    key=lambda b: (order[b.lot_id], str(b.location_id)),
                )
                picked, _short = plan_reservation(
                    need, [(b.lot_id, b.location_id, b.on_hand_qty - b.reserved_qty) for b in bals]
                )
                plan = [(by_id[pk.lot], pk.location, pk.qty) for pk in picked]  # type: ignore[index, misc]
            book = book_for([lt.pk for lt, _l, _q in plan])
            for lt, loc_id, q in plan:
                if book.get(lt.pk, loc_id).free < q:
                    refuse(R6.INSUFFICIENT_AVAILABLE_STOCK, field="picks")
                book.reserve(lt.pk, loc_id, q)
                with db_guard(field="picks"):
                    r = MaterialReservation.objects.create(
                        separation=sep,
                        separation_line=line,
                        serial_id=sep.serial_id,
                        material_id=line.material_id,
                        lot=lt,
                        location_id=loc_id,
                        qty=q,
                        uom_id=line.uom_id,
                        reserved_by_id=caller.user_id,
                        created_by_id=caller.user_id,
                        updated_by_id=caller.user_id,
                    )
                r.refresh_from_db()
                made += 1
                record6(
                    uow,
                    resource=RES_RES,
                    verb="create",
                    event="created",
                    obj=r,
                    payload=reservation_payload(r),
                )
            _refresh_line(caller, line)
        sep.refresh_from_db()
        shortages = SeparationLine.objects.filter(separation=sep, state=LineState.SHORTAGE).count()
        uow.audit(
            action=f"{SEP_RES}.reserve",
            resource_type=SEP_RES,
            resource_id=str(sep.pk),
            resource_version=sep.row_version,
            after={"reservation_count": made, "shortage_line_count": shortages},
        )
        uow.emit(
            event_type=f"{SEP_RES}.reserved",
            aggregate_type=SEP_RES,
            aggregate_id=str(sep.pk),
            aggregate_version=sep.row_version,
            payload={
                "id": str(sep.pk),
                "status": sep.status,
                "reservation_count": made,
                "shortage_line_count": shortages,
            },
        )
    return sep


# ------------------------------------------------------------------------------------------- release / cancel
def _release(uow: UnitOfWork, caller: Caller, r: MaterialReservation, why: str) -> None:
    if r.suspended_at is not None:
        refuse(
            R6.RESERVATION_SUSPENDED,
            field="reservation",
            detail="a suspended reservation is released by QA first",
        )
    dst = ReservationState.RELEASED if r.state == ReservationState.RESERVED else ReservationState.CLOSED
    edge6(RESERVATION, r.state, dst, field="state")
    MaterialReservation.objects.filter(pk=r.pk).update(
        state=dst,
        released_by_id=caller.user_id,
        released_at=Now(),
        release_reason=why,
        updated_by_id=caller.user_id,
        updated_at=Now(),
    )
    r.refresh_from_db()
    record6(
        uow,
        resource=RES_RES,
        verb="release",
        event="released" if dst == ReservationState.RELEASED else "closed",
        obj=r,
        payload=reservation_payload(r),
        reason=why,
    )


def release_reservation(
    caller: Caller,
    reservation_id: Any,
    *,
    reason: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> MaterialReservation:
    authorize(caller, CONFIRM)
    why = reason6(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(MaterialReservation, uuid6(reservation_id, field="reservation_id"))
        check_version(r, expected_version)
        sep = lock(Separation, r.separation_id)
        if sep.status != SeparationStatus.OPEN:
            refuse(R6.STATE_NOT_ALLOWED, field="separation")
        if r.state not in ACTIVE_RESERVATION_STATES:
            refuse(R6.STATE_NOT_ALLOWED, field="state")
        _release(uow, caller, r, why)
        _refresh_line(caller, SeparationLine.objects.get(pk=r.separation_line_id))
    return r


def cancel_separation(
    caller: Caller,
    separation_id: Any,
    *,
    reason: Any,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> Separation:
    authorize(caller, CONFIRM)
    why = reason6(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        sep = lock(Separation, uuid6(separation_id, field="separation_id"))
        check_version(sep, expected_version)
        edge6(SEPARATION, sep.status, SeparationStatus.CANCELLED)
        for r in (
            MaterialReservation.objects.select_for_update()
            .filter(separation=sep, state__in=ACTIVE_RESERVATION_STATES)
            .order_by("id")
        ):
            _release(uow, caller, r, why)
        n = 0
        for line in SeparationLine.objects.select_for_update().filter(separation=sep).order_by("id"):
            n += 1
            if line.state in (LineState.REQUESTED, LineState.RESERVED, LineState.SHORTAGE):
                _set_line(caller, line, LineState.RELEASED)
            elif line.state in (LineState.PARTIALLY_ISSUED, LineState.ISSUED):
                _set_line(caller, line, LineState.CLOSED)
        Separation.objects.filter(pk=sep.pk).update(
            status=SeparationStatus.CANCELLED,
            cancel_reason=why,
            updated_by_id=caller.user_id,
            updated_at=Now(),
        )
        sep.refresh_from_db()
        record6(
            uow,
            resource=SEP_RES,
            verb="cancel",
            event="cancelled",
            obj=sep,
            payload=_sep_payload(sep, n),
            reason=why,
        )
    return sep


# ------------------------------------------------------------------------------------------- issue
def issue_separation(
    caller: Caller,
    separation_id: Any,
    *,
    items: Sequence[Mapping[str, Any]],
    note: Any = "",
    idempotency_key: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> PostingResult:
    authorize(caller, ISSUE)
    gates.require_operation("issueSeparation")
    memo = text6(note, field="note", max_len=500)
    if not items or len(items) > 200:
        refuse(R6.REQUIRED, field="items")
    parsed = [
        (
            uuid6(it.get("reservation_id"), field=f"items[{i}].reservation_id"),
            qty(it.get("qty"), field=f"items[{i}].qty"),
        )
        for i, it in enumerate(items)
    ]
    try:
        return _issue(caller, separation_id, parsed, memo, idempotency_key, request_id)
    except Replayed as rp:
        result: PostingResult = rp.result
        if sorted((str(e.reservation_id), dtext(e.qty)) for e in result.entries) != sorted(
            (str(a), dtext(b)) for a, b in parsed
        ):
            refuse(R6.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
        return result


def _issue(
    caller: Caller,
    separation_id: Any,
    parsed: list[tuple[uuid.UUID, Decimal]],
    memo: str,
    key: uuid.UUID | None,
    request_id: uuid.UUID | None,
) -> PostingResult:
    with unit_of_work(caller.context(request_id)) as uow:
        guard_replay("issue", key, ("ISSUE",), None)
        sep = lock(Separation, uuid6(separation_id, field="separation_id"))
        if sep.status != SeparationStatus.OPEN:
            refuse(R6.STATE_NOT_ALLOWED, field="status")
        rows: list[dict[str, Any]] = []
        asked: dict[uuid.UUID, Decimal] = {}
        for rid, q in parsed:
            asked[rid] = asked.get(rid, ZERO) + q
        res = {
            r.pk: r
            for r in MaterialReservation.objects.select_for_update().filter(
                pk__in=list(asked), separation=sep
            )
        }
        for rid, q in asked.items():
            r = res.get(rid)
            if r is None:
                raise NotFound()
            if r.state not in ACTIVE_RESERVATION_STATES:
                refuse(R6.STATE_NOT_ALLOWED, field="items")
            if r.suspended_at is not None:
                refuse(R6.RESERVATION_SUSPENDED, field="items")
            lt = MaterialLot.objects.get(pk=r.lot_id)
            if lt.quality_status != LotQualityStatus.RELEASED:
                refuse(R6.LOT_ON_QUALITY_HOLD, field="items")
            if q > r.qty - r.issued_qty:
                refuse(R6.ISSUE_EXCEEDS_RESERVATION, field="items")
        for rid, q in parsed:
            r = res[rid]
            rows.append(
                {
                    "kind": LedgerKind.ISSUE,
                    "material_id": r.material_id,
                    "lot_id": r.lot_id,
                    "qty": q,
                    "uom_id": r.uom_id,
                    "from_location_id": r.location_id,
                    "reservation_id": r.pk,
                    "serial_id": r.serial_id,
                    "separation_id": sep.pk,
                    "reason": memo,
                }
            )
        tx = uuid.uuid4()
        entries = _post(
            uow, caller, _issue_book(res), rows, tx=tx, key=key, event="issued", kind_code="ISSUE"
        )
        for line in SeparationLine.objects.select_for_update().filter(separation=sep).order_by("id"):
            _refresh_line(caller, line)
        if (
            not SeparationLine.objects.filter(separation=sep)
            .exclude(state__in=[LineState.ISSUED, LineState.CLOSED])
            .exists()
        ):
            edge6(SEPARATION, sep.status, SeparationStatus.CLOSED)
            Separation.objects.filter(pk=sep.pk).update(
                status=SeparationStatus.CLOSED, updated_by_id=caller.user_id, updated_at=Now()
            )
            sep.refresh_from_db()
            n = SeparationLine.objects.filter(separation=sep).count()
            record6(
                uow, resource=SEP_RES, verb="close", event="closed", obj=sep, payload=_sep_payload(sep, n)
            )
        lots = list(MaterialLot.objects.filter(pk__in={r.lot_id for r in res.values()}))
    return PostingResult(tx, entries, lots)


def _issue_book(res: Mapping[uuid.UUID, MaterialReservation]) -> Any:
    """An ISSUE posts against the reservation's own reserved part: for the pre-check the reserved quantity of
    the issued reservations is set aside (the trigger lowers it with the entry)."""
    book = book_for(list({r.lot_id for r in res.values()}))
    for r in res.values():
        b = book.get(r.lot_id, r.location_id)
        open_part = r.qty - r.issued_qty
        book.balances[(r.lot_id, r.location_id)] = Balance(b.on_hand, b.reserved - open_part)
    return book


def separation_summary(separation_id: uuid.UUID) -> dict[str, Any]:
    """Read model for tests / 06.4: per line required / reserved / issued (decimal text)."""
    out = []
    for line in SeparationLine.objects.filter(separation_id=separation_id).order_by("id"):
        covered, issued = _covered(line)
        out.append(
            {
                "line_id": str(line.pk),
                "state": line.state,
                "required": dtext(line.required_qty),
                "covered": dtext(covered),
                "issued": dtext(issued),
            }
        )
    issued_total = (
        StockLedgerEntry.objects.filter(separation_id=separation_id, kind=LedgerKind.ISSUE).aggregate(
            s=Sum("qty")
        )["s"]
        or ZERO
    )
    return {"lines": out, "issued_total": dtext(issued_total)}
