"""``/engineering/resource-classes``, ``operation-templates``, ``opc``, ``opc-operations``,
``opc-dependencies``,
``opc-resource-requirements`` (page 16, PHASE_04 / 04.4) over the 04.3 engine.

* DEC-010 (a) APPROVED: a route (OPC revision) is approved per style revision (approver != maker; a PAIR
  route needs
  the explicit shoe-route confirmation). Operation templates are reference routes: drafted / edited, never
  approved
  generically - ``approveOperationTemplate`` answers 409 RULE_NOT_APPROVED TEMPLATE_APPROVAL_CLOSED.
* The graph is a DAG of FINISH_START edges (cycles refused at submission, listed by ``validateOpcGraph``
  with the
  parallel levels); a WAIT step has no persons; several resource requirements per operation.
* DEC-058: the output unit is the product type's (shoe = PAIR); an operation never counts in another unit.
"""

from __future__ import annotations

import uuid
from typing import Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.engineering import opc
from platform_core.engineering import phase04_reference as ref
from platform_core.engineering.models import RevisionStatus
from platform_core.engineering.opc_models import (
    Family,
    OpcDependency,
    OpcOperation,
    OpcRevision,
    OperationTemplate,
    ResourceClass,
    ResourceKind,
)
from platform_core.engineering.phase04_refusals import R4, refuse

from ..phase01.common import NO_STORE, body_of, etag_response, if_match, query_choice, query_uuid
from ..phase02.common import object_or_404, scoped
from ..phase03.common import paginate_batch, stored, write
from . import serializers as S
from .bom_views import closed_check
from .common import NEWEST, Phase04View, locked_version, uuids, version_of

OPC_READ: Final = "engineering.opc.read"
OPC_MANAGE: Final = "engineering.opc.manage"
OPC_REFERENCE: Final = "engineering.opc_reference.manage"
OPC_APPROVE: Final = "engineering.opc.approve"
OPS_CAP: Final = 500
OPERATION_FIELDS: Final = (
    "optional",
    "alternative_group",
    "min_persons",
    "max_persons",
    "bom_node_id",
    "quality_gate",
)


def opc_out(pk: uuid.UUID, status: int = 200) -> StoredResponse:
    r = OpcRevision.objects.get(pk=pk)
    return stored(status, S.opc_revision(r), r.row_version)


def op_out(pk: uuid.UUID, status: int = 200) -> StoredResponse:
    op = OpcOperation.objects.get(pk=pk)
    return stored(status, S.opc_operations([op])[0], version_of(OpcRevision, op.opc_revision_id))


# ============================================================================================ resource
# classes
class ResourceClassesView(Phase04View):
    required_action = OPC_READ
    write_action = OPC_REFERENCE

    def get(self, request: Request) -> Response:
        qs = scoped(self, ResourceClass.objects.all())
        kind = query_choice(request, "kind", ResourceKind.values)
        if kind:
            qs = qs.filter(kind=kind)
        return paginate_batch(request, self, qs, S.rows_of(S.resource_class), ordering=("code", "id"))

    def post(self, request: Request) -> Response:
        data = body_of(request, "ResourceClassCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            c = opc.create_resource_class(
                caller, kind=data["kind"], code=data["code"], label_fa=data["label_fa"], request_id=rid
            )
            created = bool(uow.audit_events)
            if not created:
                uow.audit(
                    action="engineering.resource_class.create_same",
                    resource_type=ref.CLASS_RES,
                    resource_id=str(c.pk),
                    scope={"effect": "none"},
                )
            c.refresh_from_db()
            return stored(201 if created else 200, S.resource_class(c), c.row_version)

        return write(self, run)


class ResourceClassView(Phase04View):
    required_action = OPC_REFERENCE

    def patch(self, request: Request, resource_class_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ResourceClassUpdateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            c = ref.update_resource_class(
                caller, resource_class_id, expected_version=expected, request_id=rid, **data
            )
            c.refresh_from_db()
            return stored(200, S.resource_class(c), c.row_version)

        return write(self, run)


# ============================================================================================ templates
class OperationTemplatesView(Phase04View):
    required_action = OPC_READ
    write_action = OPC_REFERENCE

    def get(self, request: Request) -> Response:
        qs = scoped(self, OperationTemplate.objects.all())
        family = query_choice(request, "family", Family.values)
        if family:
            qs = qs.filter(family=family)
        status = query_choice(request, "status", RevisionStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(
            request,
            self,
            qs,
            S.rows_of(S.operation_template),
            ordering=("operation_code", "-revision_no", "id"),
        )

    def post(self, request: Request) -> Response:
        data = body_of(request, "OperationTemplateCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            t = ref.create_operation_template(
                caller,
                family=data["family"],
                operation_code=data["operation_code"],
                title_fa=data["title_fa"],
                op_kind=data["op_kind"],
                provenance=data["provenance"],
                route_stage=data.get("route_stage", ""),
                optional=data.get("optional", False),
                legacy_aliases=data.get("legacy_aliases"),
                change_reason=data["change_reason"],
                request_id=rid,
            )
            t.refresh_from_db()
            return stored(201, S.operation_template(t), t.row_version)

        return write(self, run)


class OperationTemplateView(Phase04View):
    required_action = OPC_READ
    write_action = OPC_REFERENCE

    def get(self, request: Request, operation_template_id: uuid.UUID) -> Response:
        t = object_or_404(self, OperationTemplate.objects.all(), operation_template_id)
        return etag_response(S.operation_template(t), t.row_version)

    def patch(self, request: Request, operation_template_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "OperationTemplateUpdateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            t = ref.update_operation_template(
                caller, operation_template_id, expected_version=expected, request_id=rid, **data
            )
            t.refresh_from_db()
            return stored(200, S.operation_template(t), t.row_version)

        return write(self, run)


class ApproveOperationTemplateView(Phase04View):
    """DEC-010 (a): closed - routes are approved per style revision (409 TEMPLATE_APPROVAL_CLOSED)."""

    required_action = OPC_APPROVE

    def post(self, request: Request, operation_template_id: uuid.UUID) -> Response:
        expected = if_match(self)
        body_of(request, "OptionalDecisionNoteRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            closed_check(OperationTemplate, operation_template_id, expected)
            opc.approve_operation_template(caller, operation_template_id)
            raise AssertionError("unreachable")  # pragma: no cover - the engine always refuses

        return write(self, run)


# ============================================================================================ revisions
class OpcRevisionsView(Phase04View):
    required_action = OPC_READ
    write_action = OPC_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, OpcRevision.objects.all())
        sr = query_uuid(request, "style_revision_id")
        if sr is not None:
            qs = qs.filter(style_revision_id=sr)
        status = query_choice(request, "status", RevisionStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.opc_revisions, ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "OpcRevisionCreateRequest")
        template_ids = uuids(data.get("operation_template_ids"), "operation_template_ids")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            r = opc.create_opc_revision(
                caller,
                style_revision_id=data["style_revision_id"],
                copy_from_opc_revision_id=data.get("copy_from_opc_revision_id"),
                change_reason=data.get("change_reason", ""),
                request_id=rid,
            )
            templates = {t.pk: t for t in OperationTemplate.objects.filter(pk__in=template_ids)}
            for i, tid in enumerate(template_ids, start=1):
                t = templates.get(tid)
                if t is None:
                    refuse(R4.INVALID, field=f"operation_template_ids[{i - 1}]", detail="unknown template")
                opc.add_operation(
                    caller,
                    r.pk,
                    expected_version=version_of(OpcRevision, r.pk),
                    seq_label=str(i * 10),
                    title_fa=t.title_fa,
                    op_kind=t.op_kind,
                    optional=t.optional,
                    template_id=t.pk,
                    request_id=rid,
                )
            return opc_out(r.pk, 201)

        return write(self, run)


class OpcRevisionView(Phase04View):
    required_action = OPC_READ

    def get(self, request: Request, opc_revision_id: uuid.UUID) -> Response:
        r = object_or_404(self, OpcRevision.objects.all(), opc_revision_id)
        return etag_response(S.opc_revision(r), r.row_version)


def _revision_action(verb: str) -> type[Phase04View]:
    schema = {"submit": "EmptyRequest", "approve": "OpcApproveRequest", "reject": "ReasonRequest"}[verb]

    class _View(Phase04View):
        required_action = OPC_MANAGE if verb == "submit" else OPC_APPROVE

        def post(self, request: Request, opc_revision_id: uuid.UUID) -> Response:
            expected = if_match(self)
            data = body_of(request, schema)

            def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
                if verb == "submit":
                    opc.submit_opc_revision(
                        caller, opc_revision_id, expected_version=expected, request_id=rid
                    )
                else:
                    opc.decide_opc_revision(
                        caller,
                        opc_revision_id,
                        approve=verb == "approve",
                        expected_version=expected,
                        reason=data.get("note", "") if verb == "approve" else data["reason"],
                        shoe_route_confirmed=bool(data.get("shoe_route_confirmed", False)),
                        request_id=rid,
                    )
                return opc_out(opc_revision_id)

            return write(self, run)

    _View.__name__ = _View.__qualname__ = f"{verb.capitalize()}OpcRevisionView"
    return _View


SubmitOpcRevisionView = _revision_action("submit")
ApproveOpcRevisionView = _revision_action("approve")
RejectOpcRevisionView = _revision_action("reject")


class ValidateOpcGraphView(Phase04View):
    """Side-effect free: problems, the cycle and the parallel levels (no write, no Idempotency-Key)."""

    required_action = OPC_READ
    idempotent = False

    def post(self, request: Request, opc_revision_id: uuid.UUID) -> Response:
        r = object_or_404(self, OpcRevision.objects.all(), opc_revision_id)
        body_of(request, "EmptyRequest")
        result = opc.validate_opc_graph(self.caller(), r.pk)
        return Response(S.opc_validation(r, result), headers=NO_STORE)


# ============================================================================================ operations
class OpcOperationsView(Phase04View):
    required_action = OPC_READ
    write_action = OPC_MANAGE

    def get(self, request: Request, opc_revision_id: uuid.UUID) -> Response:
        r = object_or_404(self, OpcRevision.objects.all(), opc_revision_id)
        rows = list(OpcOperation.objects.filter(opc_revision=r).order_by("created_at", "id")[:OPS_CAP])
        return etag_response({"items": S.opc_operations(rows)}, r.row_version)

    def post(self, request: Request, opc_revision_id: uuid.UUID) -> Response:
        data = body_of(request, "OpcOperationCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            expected = locked_version(OpcRevision, opc_revision_id)
            unit = (
                OpcRevision.objects.filter(pk=opc_revision_id).values_list("output_uom_id", flat=True).get()
            )
            if "output_uom" in data and data["output_uom"] != unit:
                refuse(
                    R4.OUTPUT_UNIT_MISMATCH, field="output_uom", detail="the revision counts in its own unit"
                )
            op = opc.add_operation(
                caller,
                opc_revision_id,
                expected_version=expected,
                seq_label=data["seq_label"],
                title_fa=data["title_fa"],
                op_kind=data["op_kind"],
                template_id=data.get("operation_template_id"),
                request_id=rid,
                **{k: data[k] for k in OPERATION_FIELDS if k in data},
            )
            return op_out(op.pk, 201)

        return write(self, run)


class OpcOperationView(Phase04View):
    required_action = OPC_MANAGE

    def patch(self, request: Request, opc_operation_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "OpcOperationUpdateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            op = ref.update_operation(
                caller, opc_operation_id, expected_version=expected, request_id=rid, **data
            )
            return op_out(op.pk)

        return write(self, run)


class RemoveOpcOperationView(Phase04View):
    required_action = OPC_MANAGE

    def post(self, request: Request, opc_operation_id: uuid.UUID) -> Response:
        expected = if_match(self)
        body_of(request, "EmptyRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            rev = ref.opc_operation_revision(opc_operation_id)
            opc.remove_operation(
                caller, rev, operation_id=opc_operation_id, expected_version=expected, request_id=rid
            )
            return opc_out(rev)

        return write(self, run)


class OpcDependenciesView(Phase04View):
    required_action = OPC_MANAGE

    def post(self, request: Request, opc_revision_id: uuid.UUID) -> Response:
        data = body_of(request, "OpcDependencyCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            expected = locked_version(OpcRevision, opc_revision_id)
            d = opc.add_dependency(
                caller,
                opc_revision_id,
                predecessor_id=data["predecessor_id"],
                successor_id=data["successor_id"],
                expected_version=expected,
                request_id=rid,
            )
            d.refresh_from_db()
            return stored(201, S.opc_dependency(d), version_of(OpcRevision, opc_revision_id))

        return write(self, run)


class RemoveOpcDependencyView(Phase04View):
    required_action = OPC_MANAGE

    def post(self, request: Request, opc_dependency_id: uuid.UUID) -> Response:
        expected = if_match(self)
        body_of(request, "EmptyRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            rev = (
                OpcDependency.objects.filter(pk=opc_dependency_id)
                .values_list("opc_revision_id", flat=True)
                .first()
            )
            if rev is None:
                raise NotFound()
            opc.remove_dependency(
                caller, rev, dependency_id=opc_dependency_id, expected_version=expected, request_id=rid
            )
            return opc_out(rev)

        return write(self, run)


class OperationResourceRequirementsView(Phase04View):
    required_action = OPC_MANAGE

    def post(self, request: Request, opc_operation_id: uuid.UUID) -> Response:
        data = body_of(request, "OpcResourceRequirementCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            rev = ref.opc_operation_revision(opc_operation_id)
            expected = locked_version(OpcRevision, rev)
            q = opc.add_resource_requirement(
                caller,
                rev,
                expected_version=expected,
                operation_id=opc_operation_id,
                resource_class_id=data["resource_class_id"],
                quantity=data["quantity"],
                concurrent=data.get("concurrent", False),
                die_revision_id=data.get("die_revision_id"),
                jig_revision_id=data.get("jig_revision_id"),
                cliche_revision_id=data.get("cliche_revision_id"),
                request_id=rid,
            )
            q.refresh_from_db()
            return stored(201, S.resource_requirement(q), version_of(OpcRevision, rev))

        return write(self, run)


class RemoveOperationResourceRequirementView(Phase04View):
    required_action = OPC_MANAGE

    def post(self, request: Request, resource_requirement_id: uuid.UUID) -> Response:
        expected = if_match(self)
        body_of(request, "EmptyRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            r = ref.remove_resource_requirement(
                caller, resource_requirement_id, expected_version=expected, request_id=rid
            )
            return opc_out(r.pk)

        return write(self, run)
