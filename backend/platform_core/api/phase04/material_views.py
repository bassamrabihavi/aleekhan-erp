"""``/materials/...`` and the BOM reference lists ``/engineering/material-roles`` /
``/engineering/bom-attributes``
(PHASE_04 / 04.4) over the 04.3 engine: material master (read-only import, C-127), match suggestions (never
applied), aliases and unit conversions (steward approval with fresh MFA, decider != proposer), material
roles and the
colour / finish / print lists (DEC-031 (a) controlled values; the old free texts are kept, never dropped)."""

from __future__ import annotations

import uuid
from typing import Any, Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.errors import FieldError, ValidationFailed
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.engineering import phase04_reference as ref
from platform_core.engineering.bom_models import MaterialRole
from platform_core.material import aliases, units
from platform_core.material.models import (
    AliasStatus,
    ConversionStatus,
    MaterialAlias,
    MaterialItem,
    MaterialStatus,
    MaterialUom,
    MaterialUomConversion,
)

from ..phase01.common import NO_STORE, body_of, etag_response, if_match, query_choice, query_uuid
from ..phase02.common import apply_search, object_or_404, scoped
from ..phase03.common import audit_noop, paginate_batch, stored, write
from . import serializers as S
from .common import LIST_CAP, NEWEST, Phase04View

MASTER_READ: Final = "material.master.read"
ALIAS_PROPOSE: Final = "material.alias.propose"
ALIAS_APPROVE: Final = "material.alias.approve"
CONV_PROPOSE: Final = "material.uom_conversion.propose"
CONV_APPROVE: Final = "material.uom_conversion.approve"
BOM_READ: Final = "engineering.bom.read"
BOM_REFERENCE: Final = "engineering.bom_reference.manage"
ATTRIBUTE_KINDS: Final = tuple(ref.ATTRIBUTE_MODELS)


# =============================================================================================== materials
class MaterialsView(Phase04View):
    required_action = MASTER_READ

    def get(self, request: Request) -> Response:
        qs = scoped(self, MaterialItem.objects.all())
        kind = request.query_params.get("material_kind")
        if kind is not None:
            if not 1 <= len(kind) <= 32:
                raise ValidationFailed(errors=[FieldError("material_kind", "PATTERN_MISMATCH")])
            qs = qs.filter(material_kind=kind)
        status = query_choice(request, "status", MaterialStatus.values)
        if status:
            qs = qs.filter(status=status)
        qs = apply_search(request, qs, "code", "canonical_name_fa")
        return paginate_batch(request, self, qs, S.rows_of(S.material_item), ordering=("code", "id"))


class MaterialView(Phase04View):
    required_action = MASTER_READ

    def get(self, request: Request, material_id: uuid.UUID) -> Response:
        m = object_or_404(self, MaterialItem.objects.all(), material_id)
        return etag_response(S.material_item(m), m.row_version)


class MaterialMatchView(Phase04View):
    """Side-effect free: ranked suggestions, never applied (C-127; no write, no outbox, no
    Idempotency-Key)."""

    required_action = MASTER_READ
    idempotent = False

    def post(self, request: Request) -> Response:
        self.in_scope()
        data = body_of(request, "MaterialMatchRequest")
        found = aliases.suggest_material_match(self.caller(), data["text"], limit=data.get("limit") or 5)
        body = {
            "text": data["text"],
            "folded": aliases.fold(data["text"])[:300],
            "suggestions": [S.match_suggestion(s) for s in found],
        }
        return Response(body, headers=NO_STORE)


class MaterialAliasesView(Phase04View):
    required_action = MASTER_READ
    write_action = ALIAS_PROPOSE

    def get(self, request: Request) -> Response:
        qs = scoped(self, MaterialAlias.objects.all())
        mid = query_uuid(request, "material_id")
        if mid is not None:
            qs = qs.filter(material_id=mid)
        status = query_choice(request, "status", AliasStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.rows_of(S.material_alias), ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "MaterialAliasCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            a = aliases.propose_alias(
                caller,
                alias_text=data["alias_text_raw"],
                material_id=data["material_id"],
                reason=data["reason"],
                request_id=rid,
            )
            audit_noop(
                uow, action="material.alias.propose_same", resource_type=aliases.RESOURCE, resource_id=a.pk
            )
            a.refresh_from_db()
            return stored(201, S.material_alias(a), a.row_version)

        return write(self, run)


def _alias_decision(approve: bool) -> type[Phase04View]:
    class _View(Phase04View):
        required_action = ALIAS_APPROVE

        def post(self, request: Request, material_alias_id: uuid.UUID) -> Response:
            expected = if_match(self)
            data = body_of(request, "OptionalDecisionNoteRequest" if approve else "ReasonRequest")

            def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
                a = aliases.decide_alias(
                    caller,
                    material_alias_id,
                    approve=approve,
                    expected_version=expected,
                    reason=data.get("note", "") if approve else data["reason"],
                    request_id=rid,
                )
                a.refresh_from_db()
                return stored(200, S.material_alias(a), a.row_version)

            return write(self, run)

    _View.__name__ = _View.__qualname__ = ("Approve" if approve else "Reject") + "MaterialAliasView"
    return _View


ApproveMaterialAliasView = _alias_decision(True)
RejectMaterialAliasView = _alias_decision(False)


class MaterialUomsView(Phase04View):
    required_action = MASTER_READ

    def get(self, request: Request) -> Response:
        rows = scoped(self, MaterialUom.objects.all()).order_by("unit_group", "code")[:LIST_CAP]
        return Response({"items": [S.material_uom(u) for u in rows]}, headers=NO_STORE)


class UomConversionsView(Phase04View):
    required_action = MASTER_READ
    write_action = CONV_PROPOSE

    def get(self, request: Request) -> Response:
        qs = scoped(self, MaterialUomConversion.objects.all())
        mid = query_uuid(request, "material_id")
        if mid is not None:
            qs = qs.filter(material_id=mid)
        status = query_choice(request, "status", ConversionStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.rows_of(S.uom_conversion), ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "UomConversionCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            c = units.propose_conversion(
                caller,
                from_uom=data["from_uom"],
                to_uom=data["to_uom"],
                factor=data["factor"],
                basis_note=data["basis_note"],
                material_id=data.get("material_id"),
                request_id=rid,
            )
            audit_noop(
                uow,
                action="material.uom_conversion.propose_same",
                resource_type=units.RESOURCE,
                resource_id=c.pk,
            )
            c.refresh_from_db()
            return stored(201, S.uom_conversion(c), c.row_version)

        return write(self, run)


class ApproveUomConversionView(Phase04View):
    required_action = CONV_APPROVE

    def post(self, request: Request, uom_conversion_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "OptionalDecisionNoteRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            c = units.decide_conversion(
                caller,
                uom_conversion_id,
                approve=True,
                expected_version=expected,
                reason=data.get("note", ""),
                request_id=rid,
            )
            c.refresh_from_db()
            return stored(200, S.uom_conversion(c), c.row_version)

        return write(self, run)


# =============================================================================================== roles
class MaterialRolesView(Phase04View):
    required_action = BOM_READ
    write_action = BOM_REFERENCE

    def get(self, request: Request) -> Response:
        rows = scoped(self, MaterialRole.objects.all()).order_by("sort_order", "code")[:LIST_CAP]
        return Response({"items": [S.material_role(r) for r in rows]}, headers=NO_STORE)

    def post(self, request: Request) -> Response:
        data = body_of(request, "MaterialRoleCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            r = ref.create_material_role(
                caller,
                code=data["code"],
                label_fa=data["label_fa"],
                display_prefix_fa=data.get("display_prefix_fa", ""),
                sort_order=data.get("sort_order", 0),
                request_id=rid,
            )
            r.refresh_from_db()
            return stored(201, S.material_role(r), r.row_version)

        return write(self, run)


class MaterialRoleView(Phase04View):
    required_action = BOM_REFERENCE

    def patch(self, request: Request, material_role_code: str) -> Response:
        expected = if_match(self)
        data = body_of(request, "MaterialRoleUpdateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            r = ref.update_material_role(
                caller, material_role_code, expected_version=expected, request_id=rid, **data
            )
            r.refresh_from_db()
            return stored(200, S.material_role(r), r.row_version)

        return write(self, run)


# =============================================================================================== attributes
class BomAttributesView(Phase04View):
    required_action = BOM_READ
    write_action = BOM_REFERENCE

    def get(self, request: Request) -> Response:
        kind = query_choice(request, "kind", ATTRIBUTE_KINDS)
        if kind is None:
            raise ValidationFailed(errors=[FieldError("kind", "REQUIRED")])
        model: Any = ref.ATTRIBUTE_MODELS[kind]
        qs = apply_search(request, scoped(self, model.objects.all()), "label_fa")
        return paginate_batch(
            request,
            self,
            qs,
            lambda rows: [S.bom_attribute(kind, x) for x in rows],
            ordering=("label_folded", "id"),
        )

    def post(self, request: Request) -> Response:
        data = body_of(request, "BomAttributeValueCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            row = ref.create_bom_attribute(
                caller,
                kind=data["kind"],
                label_fa=data["label_fa"],
                legacy_texts=data.get("legacy_texts"),
                request_id=rid,
            )
            row.refresh_from_db()
            return stored(201, S.bom_attribute(data["kind"], row), row.row_version)

        return write(self, run)


class BomAttributeView(Phase04View):
    required_action = BOM_REFERENCE

    def patch(self, request: Request, bom_attribute_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "BomAttributeValueUpdateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            kind, row = ref.update_bom_attribute(
                caller, bom_attribute_id, expected_version=expected, request_id=rid, **data
            )
            row.refresh_from_db()
            return stored(200, S.bom_attribute(kind, row), row.row_version)

        return write(self, run)
