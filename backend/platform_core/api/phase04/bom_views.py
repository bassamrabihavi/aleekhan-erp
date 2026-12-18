"""``/engineering/boms``, ``bom-nodes``, ``bom-lines``, ``bom-imports``, ``waste-rules`` (page 15, PHASE_04
/ 04.4)
over the 04.3 engine.

* BOM-01: any number of lines per (node, role); the display label is derived (C-105); a line names its
  material by
  ``material_id`` or by the text as written - the engine resolves it (RESOLVED / UNRESOLVED / CONFLICT),
  never a guess.
* NULL = unknown (blocks submission), 0 = zero; waste is a fraction of net with an explicit source (DEC-031
  (a): LINE
  with a reason, RULE only from an APPROVED rule revision - none exists while rule approval is closed - or
  UNKNOWN).
* Closed by the approved options (409 RULE_NOT_APPROVED after permission, record and If-Match):
  ``approveWasteRule``
  and ``applyBomImport`` (DEC-031 (a)).
* ``getBomDxfReconciliation`` is the DEC-077 (a) comparator report: outside the release rule set.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any, Final

from django.db import models
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import FieldError, NotFound, ValidationFailed, VersionConflict
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.engineering import bom, phase04_read
from platform_core.engineering import phase04_reference as ref
from platform_core.engineering.bom_models import (
    BomImport,
    BomImportState,
    BomLine,
    BomNode,
    BomRevision,
    WasteRuleRevision,
)
from platform_core.engineering.models import RevisionStatus
from platform_core.engineering.phase04_common import dec_text, decimal_text
from platform_core.material.models import MaterialItem

from ..phase01.common import NO_STORE, body_of, etag_response, if_match, query_choice, query_uuid
from ..phase02.common import object_or_404, scoped
from ..phase03.common import audit_noop, paginate_batch, stored, write
from . import serializers as S
from .common import CHILD_CAP, NEWEST, Phase04View, locked_version, uuids, version_of

BOM_READ: Final = "engineering.bom.read"
BOM_MANAGE: Final = "engineering.bom.manage"
BOM_APPROVE: Final = "engineering.bom.approve"
LINE_ORDER: Final = ("node__sort_order", "node_id", "role__sort_order", "role_id", "display_order", "id")
NODE_ORDER: Final = ("sort_order", "created_at", "id")
PART_FIELDS: Final = bom.PART_FIELDS
LINE_COPY: Final = (
    "colour_id",
    "finish_id",
    "print_type_id",
    "waste_source",
    "waste_rule_revision_id",
    "waste_reason",
    "usage_location",
    "required_grade_text",
    "alternative_set_label",
)


def bom_out(pk: uuid.UUID, status: int = 200) -> StoredResponse:
    r = BomRevision.objects.get(pk=pk)
    return stored(status, S.bom_revision(r), r.row_version)


def closed_check(model: type[models.Model], pk: uuid.UUID, expected: int) -> None:
    """A closed operation still answers 404 for an unknown record and 412 for a stale If-Match first."""
    v = model._default_manager.filter(pk=pk).values_list("row_version", flat=True).first()
    if v is None:
        raise NotFound()
    if int(v) != expected:
        raise VersionConflict("row_version does not match the current version")


# ============================================================================================ revisions
class BomRevisionsView(Phase04View):
    required_action = BOM_READ
    write_action = BOM_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, BomRevision.objects.all())
        sr = query_uuid(request, "style_revision_id")
        if sr is not None:
            qs = qs.filter(style_revision_id=sr)
        status = query_choice(request, "status", RevisionStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.bom_revisions, ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "BomRevisionCreateRequest")
        copy_from = data.get("copy_from_bom_revision_id")
        if data["origin"] == "COPY" and copy_from is None:
            raise ValidationFailed(errors=[FieldError("copy_from_bom_revision_id", "REQUIRED")])
        if data["origin"] == "MANUAL" and copy_from is not None:
            raise ValidationFailed(errors=[FieldError("copy_from_bom_revision_id", "INVALID")])

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            r = bom.create_bom_revision(
                caller,
                style_revision_id=data["style_revision_id"],
                copy_from_bom_revision_id=copy_from,
                change_reason=data.get("change_reason", ""),
                note=data.get("note", ""),
                request_id=rid,
            )
            return bom_out(r.pk, 201)

        return write(self, run)


class BomRevisionView(Phase04View):
    required_action = BOM_READ
    write_action = BOM_MANAGE

    def get(self, request: Request, bom_revision_id: uuid.UUID) -> Response:
        r = object_or_404(self, BomRevision.objects.all(), bom_revision_id)
        return etag_response(S.bom_revision(r), r.row_version)

    def patch(self, request: Request, bom_revision_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "BomRevisionUpdateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            ref.update_bom_revision(
                caller, bom_revision_id, expected_version=expected, request_id=rid, **data
            )
            return bom_out(bom_revision_id)

        return write(self, run)


def _revision_action(verb: str) -> type[Phase04View]:
    schema = {"submit": "EmptyRequest", "approve": "OptionalDecisionNoteRequest", "reject": "ReasonRequest"}[
        verb
    ]

    class _View(Phase04View):
        required_action = BOM_MANAGE if verb == "submit" else BOM_APPROVE

        def post(self, request: Request, bom_revision_id: uuid.UUID) -> Response:
            expected = if_match(self)
            data = body_of(request, schema)

            def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
                if verb == "submit":
                    bom.submit_bom_revision(
                        caller, bom_revision_id, expected_version=expected, request_id=rid
                    )
                else:
                    bom.decide_bom_revision(
                        caller,
                        bom_revision_id,
                        approve=verb == "approve",
                        expected_version=expected,
                        reason=data.get("note", "") if verb == "approve" else data["reason"],
                        request_id=rid,
                    )
                return bom_out(bom_revision_id)

            return write(self, run)

    _View.__name__ = _View.__qualname__ = f"{verb.capitalize()}BomRevisionView"
    return _View


SubmitBomRevisionView = _revision_action("submit")
ApproveBomRevisionView = _revision_action("approve")
RejectBomRevisionView = _revision_action("reject")


class ValidateBomRevisionView(Phase04View):
    """Side-effect free problem list (no write, no outbox, no Idempotency-Key)."""

    required_action = BOM_READ
    idempotent = False

    def post(self, request: Request, bom_revision_id: uuid.UUID) -> Response:
        r = object_or_404(self, BomRevision.objects.all(), bom_revision_id)
        body_of(request, "EmptyRequest")
        problems = bom.validate_bom_revision(self.caller(), r.pk)
        return Response(S.bom_validation(r, problems), headers=NO_STORE)


class BomAggregateView(Phase04View):
    required_action = BOM_READ

    def get(self, request: Request, bom_revision_id: uuid.UUID) -> Response:
        r = object_or_404(self, BomRevision.objects.all(), bom_revision_id)
        raw = request.query_params.get("quantity", "1")
        qty = decimal_text(raw, field="quantity", positive=True, nullable=False)
        assert qty is not None
        rows = bom.aggregate_bom(self.caller(), r.pk, multiplier=raw)
        return Response(S.bom_aggregate(r, Decimal(qty), rows, db_now()), headers=NO_STORE)


class BomComparisonView(Phase04View):
    required_action = BOM_READ

    def get(self, request: Request, bom_revision_id: uuid.UUID) -> Response:
        r = object_or_404(self, BomRevision.objects.all(), bom_revision_id)
        other = query_uuid(request, "other_bom_revision_id")
        if other is None:
            raise ValidationFailed(errors=[FieldError("other_bom_revision_id", "REQUIRED")])
        changes = phase04_read.compare_bom_revisions(self.caller(), r.pk, other)
        body = {
            "bom_revision_id": str(r.pk),
            "other_bom_revision_id": str(other),
            "changes": changes[:2000],
        }
        return Response(body, headers=NO_STORE)


class BomDxfReconciliationView(Phase04View):
    """DEC-077 (a): comparator report, not part of the release."""

    required_action = BOM_READ

    def get(self, request: Request, bom_revision_id: uuid.UUID) -> Response:
        r = object_or_404(self, BomRevision.objects.all(), bom_revision_id)
        out = phase04_read.bom_dxf_reconciliation(self.caller(), r.pk)
        out["discrepancies"] = [
            {
                "code": d["code"],
                "ref": str(d["ref"])[:64],
                "label": str(d["label"])[:300],
                "detail": str(d["detail"])[:500],
            }
            for d in out["discrepancies"][:1000]
        ]
        return Response(out, headers=NO_STORE)


# ============================================================================================ nodes
class BomNodesView(Phase04View):
    required_action = BOM_READ
    write_action = BOM_MANAGE

    def get(self, request: Request, bom_revision_id: uuid.UUID) -> Response:
        r = object_or_404(self, BomRevision.objects.all(), bom_revision_id)
        rows = BomNode.objects.filter(bom_revision=r).order_by(*NODE_ORDER)[:CHILD_CAP]
        return etag_response({"items": [S.bom_node(n) for n in rows]}, r.row_version)

    def post(self, request: Request, bom_revision_id: uuid.UUID) -> Response:
        data = body_of(request, "BomNodeCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            expected = locked_version(BomRevision, bom_revision_id)
            part = {k: data[k] for k in PART_FIELDS if k in data}
            n = bom.add_node(
                caller,
                bom_revision_id,
                expected_version=expected,
                parent_node_id=data["parent_node_id"],
                node_kind=data["node_kind"],
                name_fa=data["name_fa"],
                qty_per_parent=data["qty_per_parent"],
                qty_uom=data["qty_uom"],
                sort_order=data.get("sort_order", 0),
                request_id=rid,
                **part,
            )
            n.refresh_from_db()
            return stored(201, S.bom_node(n), version_of(BomRevision, bom_revision_id))

        return write(self, run)


class BomNodeView(Phase04View):
    required_action = BOM_MANAGE

    def patch(self, request: Request, bom_node_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "BomNodeUpdateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            n = ref.update_node(caller, bom_node_id, expected_version=expected, request_id=rid, **data)
            n.refresh_from_db()
            return stored(200, S.bom_node(n), version_of(BomRevision, n.bom_revision_id))

        return write(self, run)


class RemoveBomNodeView(Phase04View):
    required_action = BOM_MANAGE

    def post(self, request: Request, bom_node_id: uuid.UUID) -> Response:
        expected = if_match(self)
        body_of(request, "EmptyRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            rev = ref.bom_node_revision(bom_node_id)
            bom.remove_node(caller, rev, node_id=bom_node_id, expected_version=expected, request_id=rid)
            return bom_out(rev)

        return write(self, run)


# ============================================================================================ lines
def _material_code(material_id: uuid.UUID) -> str:
    code = MaterialItem.objects.filter(pk=material_id).values_list("code", flat=True).first()
    if code is None:
        raise ValidationFailed(errors=[FieldError("material_id", "INVALID")])
    return str(code)


def _line_fields(data: dict[str, Any], base: dict[str, Any] | None = None) -> dict[str, Any]:
    """The engine's line fields (PUT semantics) from a create body or a PATCH merged over ``base``."""
    out: dict[str, Any] = dict(base or {})
    if "material_id" in data:
        out["material_code"] = _material_code(data["material_id"]) if data["material_id"] else ""
        if "material_text_raw" not in data and data["material_id"]:
            out["material_text"] = ""
    if "material_text_raw" in data:
        out["material_text"] = data["material_text_raw"]
        if "material_id" not in data:
            out["material_code"] = ""
    for k in ("net_qty", "qty_uom", "waste_rate", *LINE_COPY):
        if k in data:
            out[k] = data[k]
    return out


def _current_line(ln: BomLine) -> dict[str, Any]:
    code = ln.material.code if ln.material_id and ln.material else ln.material_code_snapshot
    return {
        "material_code": code,
        "material_text": ln.material_text_raw,
        "net_qty": dec_text(ln.net_qty),
        "qty_uom": ln.qty_uom_id,
        "waste_rate": dec_text(ln.waste_rate),
        **{k: getattr(ln, k) for k in LINE_COPY},
    }


def _line_out(pk: uuid.UUID, status: int = 200) -> StoredResponse:
    ln = BomLine.objects.select_related("role").get(pk=pk)
    return stored(status, S.bom_line(ln), version_of(BomRevision, ln.bom_revision_id))


class BomLinesView(Phase04View):
    required_action = BOM_READ
    write_action = BOM_MANAGE

    def get(self, request: Request, bom_revision_id: uuid.UUID) -> Response:
        r = object_or_404(self, BomRevision.objects.all(), bom_revision_id)
        qs = BomLine.objects.filter(bom_revision=r).select_related("role")
        node = query_uuid(request, "node_id")
        if node is not None:
            qs = qs.filter(node_id=node)
        rows = qs.order_by(*LINE_ORDER)[:CHILD_CAP]
        return etag_response({"items": [S.bom_line(x) for x in rows]}, r.row_version)

    def post(self, request: Request, bom_revision_id: uuid.UUID) -> Response:
        data = body_of(request, "BomLineCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            expected = locked_version(BomRevision, bom_revision_id)
            ln = bom.add_line(
                caller,
                bom_revision_id,
                expected_version=expected,
                node_id=data["node_id"],
                role_code=data["role_code"],
                display_order=data.get("display_order"),
                request_id=rid,
                **_line_fields(data),
            )
            return _line_out(ln.pk, 201)

        return write(self, run)


class BomLineView(Phase04View):
    required_action = BOM_MANAGE

    def patch(self, request: Request, bom_line_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "BomLineUpdateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            ln = BomLine.objects.select_related("material").filter(pk=bom_line_id).first()
            if ln is None:
                raise NotFound()
            bom.update_line(
                caller,
                ln.bom_revision_id,
                line_id=ln.pk,
                expected_version=expected,
                node_id=ln.node_id,
                role_code=ln.role_id,
                display_order=ln.display_order,
                request_id=rid,
                **_line_fields(data, _current_line(ln)),
            )
            return _line_out(ln.pk)

        return write(self, run)


class RemoveBomLineView(Phase04View):
    required_action = BOM_MANAGE

    def post(self, request: Request, bom_line_id: uuid.UUID) -> Response:
        expected = if_match(self)
        body_of(request, "EmptyRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            rev = BomLine.objects.filter(pk=bom_line_id).values_list("bom_revision_id", flat=True).first()
            if rev is None:
                raise NotFound()
            bom.remove_line(caller, rev, line_id=bom_line_id, expected_version=expected, request_id=rid)
            return bom_out(rev)

        return write(self, run)


class ReorderBomLinesView(Phase04View):
    required_action = BOM_MANAGE

    def post(self, request: Request, bom_revision_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "BomLineOrderRequest")
        ids = uuids(data["bom_line_ids"], "bom_line_ids")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            rows = ref.reorder_lines(
                caller,
                bom_revision_id,
                expected_version=expected,
                node_id=data["node_id"],
                role_code=data["role_code"],
                line_ids=ids,
                request_id=rid,
            )
            lines = (
                BomLine.objects.filter(pk__in=[x.pk for x in rows])
                .select_related("role")
                .order_by(*LINE_ORDER)
            )
            return stored(
                200, {"items": [S.bom_line(x) for x in lines]}, version_of(BomRevision, bom_revision_id)
            )

        return write(self, run)


# ============================================================================================ imports
class BomImportsView(Phase04View):
    required_action = BOM_READ
    write_action = BOM_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, BomImport.objects.all())
        state = query_choice(request, "state", BomImportState.values)
        if state:
            qs = qs.filter(state=state)
        return paginate_batch(request, self, qs, S.rows_of(S.bom_import), ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "BomImportCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            imp, created = ref.stage_bom_import(
                caller,
                document_revision_id=data["document_revision_id"],
                target_style_revision_id=data.get("target_style_revision_id"),
                request_id=rid,
            )
            audit_noop(
                uow,
                action="engineering.bom_import.stage_same",
                resource_type=ref.IMPORT_RES,
                resource_id=imp.pk,
            )
            imp.refresh_from_db()
            return stored(201 if created else 200, S.bom_import(imp), imp.row_version)

        return write(self, run)


class BomImportView(Phase04View):
    required_action = BOM_READ

    def get(self, request: Request, bom_import_id: uuid.UUID) -> Response:
        imp = object_or_404(self, BomImport.objects.all(), bom_import_id)
        return etag_response(S.bom_import(imp), imp.row_version)


class ApplyBomImportView(Phase04View):
    """DEC-031 (a): closed - the column map is not confirmed (409 BOM_IMPORT_MAPPING_NOT_APPROVED)."""

    required_action = BOM_MANAGE

    def post(self, request: Request, bom_import_id: uuid.UUID) -> Response:
        expected = if_match(self)
        body_of(request, "BomImportApplyRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            closed_check(BomImport, bom_import_id, expected)
            bom.apply_bom_import(caller, bom_import_id)
            raise AssertionError("unreachable")  # pragma: no cover - the engine always refuses

        return write(self, run)


# ============================================================================================ waste rules
def _waste_qs() -> Any:
    return WasteRuleRevision.objects.select_related("waste_rule")


def _waste_out(pk: uuid.UUID, status: int = 200) -> StoredResponse:
    r = _waste_qs().get(pk=pk)
    return stored(status, S.waste_rule(r), r.row_version)


class WasteRulesView(Phase04View):
    required_action = BOM_READ
    write_action = BOM_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, _waste_qs())
        status = query_choice(request, "status", RevisionStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.rows_of(S.waste_rule), ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "WasteRuleCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            r = ref.create_waste_rule_revision(
                caller,
                scope_kind=data["scope_kind"],
                scope_ref=data["scope_ref"],
                waste_rate=data["waste_rate"],
                reason=data["reason"],
                waste_rule_revision_id=data.get("waste_rule_id"),
                request_id=rid,
            )
            return _waste_out(r.pk, 201)

        return write(self, run)


class WasteRuleView(Phase04View):
    required_action = BOM_READ

    def get(self, request: Request, waste_rule_id: uuid.UUID) -> Response:
        r = object_or_404(self, _waste_qs(), waste_rule_id)
        return etag_response(S.waste_rule(r), r.row_version)


class SubmitWasteRuleView(Phase04View):
    required_action = BOM_MANAGE

    def post(self, request: Request, waste_rule_id: uuid.UUID) -> Response:
        expected = if_match(self)
        body_of(request, "EmptyRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            ref.submit_waste_rule_revision(caller, waste_rule_id, expected_version=expected, request_id=rid)
            return _waste_out(waste_rule_id)

        return write(self, run)


class ApproveWasteRuleView(Phase04View):
    """DEC-031 (a): closed - no waste-rule library is approved (409 WASTE_RULE_NOT_APPROVED)."""

    required_action = BOM_APPROVE

    def post(self, request: Request, waste_rule_id: uuid.UUID) -> Response:
        expected = if_match(self)
        body_of(request, "OptionalDecisionNoteRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            closed_check(WasteRuleRevision, waste_rule_id, expected)
            bom.approve_waste_rule_revision(caller, waste_rule_id)
            raise AssertionError("unreachable")  # pragma: no cover - the engine always refuses

        return write(self, run)
