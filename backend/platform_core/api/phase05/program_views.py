"""``/planning/programs``, ``/planning/program-versions``, ``/planning/forecast-lines``, forecast consumption,
aggregate demand and the firm demand list (PHASE_05 / 05.4, pages 30 / 32) over the 05.3 engine.

* A program version is DRAFT -> SUBMITTED -> APPROVED (``planning.program.approve``, fresh MFA, approver !=
  maker, DEC-090 (a) APPROVED) / REJECTED; forecast lines change only while DRAFT and are versioned by the
  version (its ``row_version`` is the ``ETag`` / ``If-Match`` of a line write).
* Forecast consumption (DEC-089 (a) APPROVED) runs only on an APPROVED version: preview (side-effect free,
  ``preview_hash``) then apply with the same hash (a different hash = ``CONSUMPTION_PREVIEW_STALE``).
* Aggregate demand (INV-05-01): per forecast line ``total = firm + max(0, forecast - consumed)``; ``firm`` is
  every matching firm order line (REV-0536) and a matching order without a ledger row while forecast remains
  is reported as the WARNING ``CONSUMPTION_NOT_APPLIED`` - never silently.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any, Final

from django.db import connection
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.engineering.models import PackageStatus, TechnicalPackage
from platform_core.engineering.opc_models import OpcOperation
from platform_core.engineering.time_standards import find_for_operation
from platform_core.planning import programs as prg
from platform_core.planning.models import (
    Commitment,
    CommitmentStatus,
    ForecastConsumption,
    ForecastLine,
    PlanningProgram,
    ProgramKind,
    ProgramVersion,
)
from platform_core.planning.p5common import dec_text

from ..pagination import AleekhanCursorPagination
from ..phase01.common import (
    NO_STORE,
    _decode_key_cursor,
    _encode_key_cursor,
    body_of,
    etag_response,
    if_match,
    query_choice,
    query_uuid,
    utc_req,
)
from ..phase02.common import object_or_404, scoped
from ..phase03.common import paginate_batch, query_bool, stored, write
from . import serializers as S
from .common import Phase05View, check_version, locked_version, version_of

READ: Final = prg.READ
MANAGE: Final = prg.MANAGE
APPROVE: Final = prg.APPROVE
DEMAND_READ: Final = "planning.demand.read"


# =============================================================================================== programs
class ProgramsView(Phase05View):
    required_action = READ
    write_action = MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, PlanningProgram.objects.all())
        kind = query_choice(request, "kind", ProgramKind.values)
        if kind:
            qs = qs.filter(kind=kind)
        parent = query_uuid(request, "parent_program_id")
        if parent is not None:
            qs = qs.filter(parent_program_id=parent)
        return paginate_batch(request, self, qs, S.programs, ordering=("-period_start", "id"))

    def post(self, request: Request) -> Response:
        data = body_of(request, "PlanningProgramCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            p = prg.create_program(
                caller,
                kind=data["kind"],
                code=data["code"],
                title_fa=data["title_fa"],
                period_start=data["period_start"],
                period_end=data["period_end"],
                parent_program_id=data.get("parent_program_id"),
                request_id=rid,
            )
            return stored(201, S.program(p), p.row_version)

        return write(self, run)


class ProgramView(Phase05View):
    required_action = READ

    def get(self, request: Request, program_id: uuid.UUID) -> Response:
        p = object_or_404(self, PlanningProgram.objects.all(), program_id)
        return etag_response(S.program(p), p.row_version)


class ProgramVersionsView(Phase05View):
    required_action = READ
    write_action = MANAGE

    def get(self, request: Request, program_id: uuid.UUID) -> Response:
        object_or_404(self, PlanningProgram.objects.all(), program_id)
        qs = ProgramVersion.objects.filter(program_id=program_id)
        return paginate_batch(request, self, qs, S.program_versions, ordering=("-version_no", "id"))

    def post(self, request: Request, program_id: uuid.UUID) -> Response:
        data = body_of(request, "ProgramVersionCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            v = prg.create_program_version(
                caller,
                program_id,
                based_on_version_id=data.get("based_on_version_id"),
                change_reason=data.get("change_reason", ""),
                request_id=rid,
            )
            return stored(201, S.program_version(v), v.row_version)

        return write(self, run)


class ProgramVersionView(Phase05View):
    required_action = READ

    def get(self, request: Request, program_version_id: uuid.UUID) -> Response:
        v = object_or_404(self, ProgramVersion.objects.all(), program_version_id)
        return etag_response(S.program_version(v), v.row_version)


class ForecastLinesView(Phase05View):
    required_action = READ
    write_action = MANAGE

    def get(self, request: Request, program_version_id: uuid.UUID) -> Response:
        object_or_404(self, ProgramVersion.objects.all(), program_version_id)
        qs = ForecastLine.objects.filter(program_version_id=program_version_id)
        return paginate_batch(request, self, qs, S.rows_of(S.forecast_line), ordering=("period_start", "id"))

    def post(self, request: Request, program_version_id: uuid.UUID) -> Response:
        data = body_of(request, "ForecastLineCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            expected = locked_version(ProgramVersion, program_version_id)
            ln = prg.add_forecast_line(
                caller,
                program_version_id,
                expected_version=expected,
                product_id=data["product_id"],
                quantity=data["quantity"],
                period_start=data["period_start"],
                period_end=data["period_end"],
                customer_id=data.get("customer_id"),
                style_id=data.get("style_id"),
                note=data.get("note", ""),
                request_id=rid,
            )
            return stored(201, S.forecast_line(ln), version_of(ProgramVersion, program_version_id))

        return write(self, run)


class ForecastLineView(Phase05View):
    required_action = READ
    write_action = MANAGE

    def patch(self, request: Request, forecast_line_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ForecastLineUpdateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            current = ForecastLine.objects.filter(pk=forecast_line_id).first()
            if current is None:
                raise NotFound()
            ln = prg.update_forecast_line(
                caller,
                forecast_line_id,
                expected_version=expected,
                quantity=data.get("quantity", current.quantity),
                period_start=data.get("period_start"),
                period_end=data.get("period_end"),
                request_id=rid,
            )
            return stored(200, S.forecast_line(ln), version_of(ProgramVersion, ln.program_version_id))

        return write(self, run)


class RemoveForecastLineView(Phase05View):
    required_action = MANAGE

    def post(self, request: Request, forecast_line_id: uuid.UUID) -> Response:
        expected = if_match(self)

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            v = prg.remove_forecast_line(caller, forecast_line_id, expected_version=expected, request_id=rid)
            return stored(200, S.program_version(v), v.row_version)

        return write(self, run)


class SubmitProgramVersionView(Phase05View):
    required_action = MANAGE

    def post(self, request: Request, program_version_id: uuid.UUID) -> Response:
        expected = if_match(self)

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            v = prg.submit_program_version(
                caller, program_version_id, expected_version=expected, request_id=rid
            )
            return stored(200, S.program_version(v), v.row_version)

        return write(self, run)


def _version_decision(approve: bool) -> type[Phase05View]:
    class _View(Phase05View):
        required_action = APPROVE

        def post(self, request: Request, program_version_id: uuid.UUID) -> Response:
            expected = if_match(self)
            data = body_of(request, "OptionalNoteRequest" if approve else "ReasonRequest")

            def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
                v = prg.decide_program_version(
                    caller,
                    program_version_id,
                    approve=approve,
                    expected_version=expected,
                    reason=data.get("note", "") if approve else data["reason"],
                    request_id=rid,
                )
                return stored(200, S.program_version(v), v.row_version)

            return write(self, run)

    _View.__name__ = _View.__qualname__ = ("Approve" if approve else "Reject") + "ProgramVersionView"
    return _View


ApproveProgramVersionView = _version_decision(True)
RejectProgramVersionView = _version_decision(False)


# =============================================================================================== demand
_PENDING_FA: Final = (
    "سفارش قطعی منطبق هنوز از پیش‌بینی مصرف نشده است؛ تا اعمال مصرف (DEC-089) هم در سفارش قطعی و هم در "
    "پیش‌بینی باقی‌مانده شمرده می‌شود."
)


_STALE_FA: Final = (
    "بخشی از مصرف ثبت‌شده این خط پیش‌بینی به سفارشی تعلق دارد که دیگر با آن منطبق نیست (لغو، جابه‌جایی موعد یا "
    "تغییر کالا)؛ این مقدار از پیش‌بینی باقی‌مانده کم نمی‌شود و تقاضای کل بدون آن محاسبه شده است. برگشت مصرف "
    "هنوز تصمیم‌گیری نشده است (DEC-089)."
)


class AggregateDemandView(Phase05View):
    required_action = READ

    def get(self, request: Request, program_version_id: uuid.UUID) -> Response:
        v = object_or_404(self, ProgramVersion.objects.all(), program_version_id)
        rows = prg.demand_buckets(self.caller(), v.pk)
        problems = [
            S.check_problem(
                "CONSUMPTION_NOT_APPLIED",
                _PENDING_FA,
                severity="WARNING",
                ref_kind="forecast_line",
                ref_id=r["forecast_line_id"],
            )
            for r in rows
            if r["consumption_pending"]
        ] + [
            S.check_problem(
                "CONSUMPTION_STALE",
                _STALE_FA,
                severity="WARNING",
                ref_kind="forecast_line",
                ref_id=r["forecast_line_id"],
            )
            for r in rows
            if r["consumption_stale"]
        ]
        body = {
            "program_version_id": str(v.pk),
            "as_of": utc_req(db_now()),
            "consumption_rule_version": prg.RULE_VERSION,
            "rows": [
                {
                    "forecast_line_id": r["forecast_line_id"],
                    "period_start": r["period_start"],
                    "period_end": r["period_end"],
                    "product_id": r["product_id"],
                    "style_id": r["style_id"],
                    "customer_id": r["customer_id"],
                    "uom_code": r["uom"],
                    "forecast_qty": r["forecast"],
                    "firm_qty": r["firm"],
                    "firm_order_count": r["firm_orders"],
                    "forecast_consumed_qty": r["consumed"],
                    "forecast_remaining_qty": r["remaining_forecast"],
                    "total_demand_qty": r["total_demand"],
                    "consumption_pending": r["consumption_pending"],
                    "forecast_consumed_stale_qty": r["consumed_stale"],
                    "consumption_stale": r["consumption_stale"],
                }
                for r in rows
            ],
            "problems": problems[:200],
        }
        return etag_response(body, v.row_version)


def _preview_body(v: ProgramVersion, pv: dict[str, Any]) -> dict[str, Any]:
    matched = {r["order_line_id"] for r in pv["rows"]}
    done = {
        str(x)
        for x in ForecastConsumption.objects.filter(program_version=v).values_list("order_line_id", flat=True)
    }
    products = {
        str(p) for p in ForecastLine.objects.filter(program_version=v).values_list("product_id", flat=True)
    }
    unmatched = sorted(
        str(o["order_line_id"])
        for o in prg.firm_demand()
        if str(o["product_id"]) in products
        and str(o["order_line_id"]) not in matched
        and str(o["order_line_id"]) not in done
    )
    return {
        "program_version_id": str(v.pk),
        "rule_version": pv["rule_version"],
        "preview_hash": pv["preview_hash"],
        "consumptions": [
            {
                "forecast_line_id": str(r["forecast_line_id"]),
                "order_line_id": str(r["order_line_id"]),
                "serial_id": str(r["serial_id"]) if r["serial_id"] else None,
                "consumed_qty": str(r["consumed_qty"]),
                "uom_code": r["uom"],
            }
            for r in pv["rows"]
        ][:1000],
        "unmatched_order_line_ids": unmatched[:1000],
        "problems": [],
    }


class PreviewForecastConsumptionView(Phase05View):
    """Side-effect free (no write, no outbox, no Idempotency-Key)."""

    required_action = READ
    idempotent = False

    def post(self, request: Request) -> Response:
        data = body_of(request, "ForecastConsumptionPreviewRequest")
        v = object_or_404(self, ProgramVersion.objects.all(), data["program_version_id"])
        pv = prg.preview_consumption(self.caller(), v.pk)
        return Response(_preview_body(v, pv), headers=NO_STORE)


class ForecastConsumptionsView(Phase05View):
    required_action = READ

    def get(self, request: Request, program_version_id: uuid.UUID) -> Response:
        object_or_404(self, ProgramVersion.objects.all(), program_version_id)
        qs = ForecastConsumption.objects.filter(program_version_id=program_version_id)
        return paginate_batch(request, self, qs, S.rows_of(S.consumption), ordering=("-consumed_at", "id"))


class ApplyForecastConsumptionView(Phase05View):
    required_action = MANAGE

    def post(self, request: Request, program_version_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ForecastConsumptionApplyRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            check_version(locked_version(ProgramVersion, program_version_id), expected)
            pv = prg.apply_consumption(
                caller, program_version_id, preview_hash=data["preview_hash"], request_id=rid
            )
            v = ProgramVersion.objects.get(pk=program_version_id)
            body = _preview_body(v, pv)
            body["unmatched_order_line_ids"] = []  # recomputed after the apply: the ledger now holds the rows
            return stored(200, body, v.row_version)

        return write(self, run)


# ------------------------------------------------------------------------------------------- firm demand
_DEMAND_SQL: Final = (
    "SELECT order_line_id, order_id, serial_id, product_id, style_revision_id, quantity, uom_code, "
    "requested_due_date, technical_package_status, fast_track FROM public.planning_demand_v "
    "WHERE (%s::uuid IS NULL OR order_line_id > %s::uuid) AND (%s::uuid IS NULL OR product_id = %s::uuid) "
    "ORDER BY order_line_id LIMIT %s"
)
_SCAN_CAP: Final = 1000


def _coverage(sr_ids: set[Any]) -> dict[Any, tuple[str | None, int, int, int]]:
    """Per style revision: (released OPC revision, operations, operations with a PUBLISHED standard, of them
    the ones whose standard comes from another style of an APPROVED style time group). The resolution is the
    PHASE_05 snapshot's (``find_for_operation``, DEC-011 item 6); FIRM stays the snapshot's decision (an
    ESTIMATE or a re-study-flagged source is never FIRM)."""
    out: dict[Any, tuple[str | None, int, int, int]] = {}
    for sr in sr_ids:
        pkg = (
            TechnicalPackage.objects.filter(style_revision_id=sr, status=PackageStatus.RELEASED)
            .order_by("-revision_no")
            .first()
        )
        if pkg is None or pkg.released_opc_revision_id is None:
            out[sr] = (None, 0, 0, 0)
            continue
        ops = list(
            OpcOperation.objects.filter(
                opc_revision_id=pkg.released_opc_revision_id, optional=False
            ).values_list("pk", flat=True)
        )
        published = reused = 0
        for o in ops:
            found = find_for_operation(style_revision_id=sr, opc_operation_id=o)
            if found is not None:
                published += 1
                reused += found[1] is not None
        out[sr] = (str(pkg.released_opc_revision_id), len(ops), published, reused)
    return out


class DemandsView(Phase05View):
    """Firm demand (``planning_demand_v``: CONFIRMED lines of RELEASED_TO_PLAN orders, C-194) with the
    planning facts of each line. ``committable`` = RELEASED package and a PUBLISHED standard for every
    operation - of the exact scope or reused from an APPROVED style time group (DEC-011 item 6,
    ``with_group_standard``) - the serial-level DEC-085 (a) blockers."""

    required_action = DEMAND_READ

    def get(self, request: Request) -> Response:
        self.in_scope()
        size = AleekhanCursorPagination().get_page_size(request)
        after = _decode_key_cursor(request.query_params.get("cursor"))
        product = query_uuid(request, "product_id")
        committable = query_bool(request, "committable")
        a, p = (str(after) if after else None), (str(product) if product else None)
        with connection.cursor() as cur:
            cur.execute(_DEMAND_SQL, [a, a, p, p, _SCAN_CAP + 1])
            cols = [c[0] for c in cur.description or ()]
            rows = [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]
        scan = rows[:_SCAN_CAP]
        cov = _coverage({r["style_revision_id"] for r in scan if r["style_revision_id"]})
        serials = [r["serial_id"] for r in scan if r["serial_id"]]
        current = dict(
            Commitment.objects.filter(serial_id__in=serials)
            .exclude(status=CommitmentStatus.SUPERSEDED)
            .values_list("serial_id", "id")
        )
        items: list[dict[str, Any]] = []
        last, scanned = None, 0
        for r in scan:
            scanned += 1
            last = r["order_line_id"]
            opc_rev, n_ops, n_pub, n_group = cov.get(r["style_revision_id"], (None, 0, 0, 0))
            ok = r["technical_package_status"] == "RELEASED" and n_ops > 0 and n_pub == n_ops
            if committable is not None and ok is not committable:
                continue
            items.append(
                {
                    "order_line_id": str(r["order_line_id"]),
                    "order_id": str(r["order_id"]),
                    "serial_id": str(r["serial_id"]) if r["serial_id"] else None,
                    "product_id": str(r["product_id"]),
                    "style_revision_id": str(r["style_revision_id"]) if r["style_revision_id"] else None,
                    "quantity": dec_text(Decimal(r["quantity"])),
                    "uom_code": r["uom_code"],
                    "requested_due_date": r["requested_due_date"].isoformat()
                    if r["requested_due_date"]
                    else None,
                    "order_status": "RELEASED_TO_PLAN",
                    "technical_package_status": r["technical_package_status"],
                    "opc_revision_id": opc_rev,
                    "standard_coverage": {
                        "operation_count": n_ops,
                        "with_published_standard": n_pub,
                        "with_group_standard": n_group,
                    },
                    "committable": ok,
                    "current_commitment_id": str(current[r["serial_id"]])
                    if r["serial_id"] in current
                    else None,
                    "fast_track": bool(r["fast_track"]),
                }
            )
            if len(items) >= size:
                break
        more = scanned < len(rows)
        nxt = _encode_key_cursor(last) if more and last is not None else None
        return Response({"items": items, "page": {"page_size": size, "next_cursor": nxt}}, headers=NO_STORE)


__all__ = [
    "AggregateDemandView",
    "ApplyForecastConsumptionView",
    "ApproveProgramVersionView",
    "DemandsView",
    "ForecastConsumptionsView",
    "ForecastLineView",
    "ForecastLinesView",
    "PreviewForecastConsumptionView",
    "ProgramVersionView",
    "ProgramVersionsView",
    "ProgramView",
    "ProgramsView",
    "RejectProgramVersionView",
    "RemoveForecastLineView",
    "SubmitProgramVersionView",
]
