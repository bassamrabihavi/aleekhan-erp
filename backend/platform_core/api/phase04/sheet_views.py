"""``/engineering/production-sheets`` (PRD.Form / listGH, PHASE_04 / 04.4) over the 04.3 engine.

DEC-079 (a) APPROVED: a sheet is generated only from a RELEASED technical package of the serial's style
revision
(APPROVED BOM / OPC revisions), from the serial snapshot (no personal data) with a content hash; re-issuing
the same
content returns the current sheet (no write), new content supersedes it. DEC-080: never an operator name.
``form_code`` is typed by the planner (no parameter source is decided). No PDF renderer is wired yet: the
PDF download
answers 404 for a sheet without a stored PDF; the content is served as JSON (sheet + cut list).
"""

from __future__ import annotations

import uuid
from typing import Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.errors import AleekhanError, NotFound
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.engineering import production_sheets
from platform_core.engineering.sheet_models import ProductionSheet, SheetStatus
from platform_core.product_identity.models import Serial

from ..phase01.common import NO_STORE, body_of, etag_response, query_choice, query_uuid
from ..phase02.common import object_or_404, scoped
from ..phase03.common import audit_noop, paginate_batch, stored, write
from . import serializers as S
from .common import Phase04View

SHEET_READ: Final = "engineering.production_sheet.read"
SHEET_ISSUE: Final = "engineering.production_sheet.issue"
NOT_ISSUABLE: Final = ("PACKAGE_NOT_RELEASED", "OUTPUT_UNIT_MISMATCH")


class ProductionSheetsView(Phase04View):
    required_action = SHEET_READ
    write_action = SHEET_ISSUE

    def get(self, request: Request) -> Response:
        qs = scoped(self, ProductionSheet.objects.all())
        serial = query_uuid(request, "serial_id")
        if serial is not None:
            qs = qs.filter(serial_id=serial)
        status = query_choice(request, "status", SheetStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(
            request, self, qs, S.rows_of(S.production_sheet), ordering=("-issued_at", "-id")
        )

    def post(self, request: Request) -> Response:
        data = body_of(request, "ProductionSheetIssueRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            sheet, created = production_sheets.issue_production_sheet(
                caller, data["serial_id"], form_code=data["form_code"], request_id=rid
            )
            audit_noop(
                uow,
                action="engineering.production_sheet.issue_same",
                resource_type=production_sheets.RESOURCE,
                resource_id=sheet.pk,
            )
            sheet.refresh_from_db()
            return stored(201 if created else 200, S.production_sheet(sheet), sheet.row_version)

        return write(self, run)


class PreviewProductionSheetView(Phase04View):
    """Side-effect free; a serial that cannot get a sheet is a preview with ``issuable`` false (BLOCKING
    warning)."""

    required_action = SHEET_READ
    idempotent = False

    def post(self, request: Request) -> Response:
        self.in_scope()
        data = body_of(request, "ProductionSheetPreviewRequest")
        serial_id = data["serial_id"]
        if not Serial.objects.filter(pk=serial_id).exists():
            raise NotFound()
        try:
            content = production_sheets.preview_production_sheet(
                self.caller(), serial_id, form_code=data["form_code"]
            )
        except AleekhanError as exc:
            reason = next((e.code for e in exc.errors if e.code in NOT_ISSUABLE), None)
            if reason is None:
                raise
            return Response(S.sheet_preview(serial_id, None, reason), headers=NO_STORE)
        return Response(S.sheet_preview(serial_id, content, None), headers=NO_STORE)


class ProductionSheetView(Phase04View):
    required_action = SHEET_READ

    def get(self, request: Request, production_sheet_id: uuid.UUID) -> Response:
        sh = object_or_404(self, ProductionSheet.objects.all(), production_sheet_id)
        return etag_response(S.production_sheet(sh), sh.row_version)


class ProductionSheetCutListView(Phase04View):
    required_action = SHEET_READ

    def get(self, request: Request, production_sheet_id: uuid.UUID) -> Response:
        sh = object_or_404(self, ProductionSheet.objects.all(), production_sheet_id)
        body = {"production_sheet_id": str(sh.pk), "header": sh.header, "cut_rows": sh.cut_rows}
        return etag_response(body, sh.row_version)


class ProductionSheetPdfView(Phase04View):
    """No PDF renderer is wired (no stored PDF exists): 404 after the permission and record checks."""

    required_action = SHEET_READ

    def get(self, request: Request, production_sheet_id: uuid.UUID) -> Response:
        object_or_404(self, ProductionSheet.objects.all(), production_sheet_id)
        raise NotFound("no stored PDF for this production sheet")
