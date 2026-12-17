"""Engineering change requests, technical packages (page 17), tool fabrication (page 10), the toolroom
and the engineering projection of tool copies (PHASE_03 / 03.4) over the 03.3 engine.

* Six fabrication stages, one role per stage (STATE_TRANSITIONS 6.8): need + cancel (engineering officer),
  approve (engineering approver / owner, fresh MFA, != requester), accept / start / follow-ups / promises /
  ready (supply officer - never a receipt, SUP-03), physical receipt (toolroom keeper only, ENG-05 / DEC-064),
  fit (engineering). The receipt, movement and inspection use the HTTP ``Idempotency-Key`` as the engine's
  key (no double count, REV-0323).
* ``releaseTechnicalPackage`` (04.4) runs the PHASE_04 release rule set (DEC-075 (a), N-2:
  ``engineering.release.release_technical_package``): an APPROVED package with APPROVED BOM / OPC revisions
  and no
  proposed time or consumption, releaser != package maker; otherwise 409 ``RELEASE_HAS_PROBLEMS`` listing
  every
  problem. The PHASE_03 lock (``PACKAGE_RELEASE_BLOCKED``, DEC-063) is no longer served.
* "At risk" (page 10 KPI / filter, ECR impact) is not decided (DEC-067 OPEN): the filter answers 409
  ``AT_RISK_NOT_DECIDED`` and read models carry the explicit marker, never a number.
* Movements and inspections lock the copy and check its ``If-Match`` inside the write transaction before the
  engine runs (the engine itself is idempotent on the key and serialises per copy).
"""

from __future__ import annotations

import uuid
from typing import Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.engineering import changes, fabrication, packages, release
from platform_core.engineering.models import (
    FABRICATION_CLOSED,
    EcrStatus,
    EcrTargetKind,
    EngineeringChangeRequest,
    FabricationStatus,
    PackageStatus,
    TechnicalPackage,
    ToolFabricationRequest,
    ToolKind,
    ToolLocationProjection,
)
from platform_core.toolroom import services as toolroom
from platform_core.toolroom.models import ToolCondition, ToolInstance, ToolReceipt, ToolroomLocation

from ..phase01.common import body_of, etag_response, if_match, lock_checked, query_choice, query_uuid, utc_req
from ..phase02.common import apply_search, object_or_404, scoped
from . import serializers as S
from .common import (
    AT_RISK_NOT_DECIDED,
    Phase03View,
    audit_noop,
    http_key,
    paginate_batch,
    query_bool,
    stored,
    write,
)
from .eng_views import NEWEST, _counts, _rows

CHANGE_READ: Final = "engineering.change.read"
CHANGE_REQUEST: Final = "engineering.change.request"
CHANGE_DECIDE: Final = "engineering.change.decide"
PACKAGE_READ: Final = "engineering.package.read"
PACKAGE_MANAGE: Final = "engineering.package.manage"
PACKAGE_APPROVE: Final = "engineering.package.approve"
PACKAGE_RELEASE: Final = "engineering.package.release"
FAB_REQUEST: Final = "engineering.tool_fabrication.request"
FAB_APPROVE: Final = "engineering.tool_fabrication.approve"
FIT: Final = "engineering.tool.confirm_fit"
LOCATION_READ: Final = "engineering.tool_location.read"
SUPPLY_READ: Final = "supply.tool_fabrication.read"
SUPPLY_MANAGE: Final = "supply.tool_fabrication.manage"
INSTANCE_READ: Final = "toolroom.instance.read"
RECEIPT_POST: Final = "toolroom.receipt.post"
INSTANCE_MOVE: Final = "toolroom.instance.move"
INSTANCE_INSPECT: Final = "toolroom.instance.inspect"
SPEC_OF_KIND: Final = {"DIE": "die", "CLICHE": "cliche", "JIG": "jig", "SKIVING": "skiving"}


# ================================================================================== change requests
class EngineeringChangesView(Phase03View):
    required_action = CHANGE_READ
    write_action = CHANGE_REQUEST

    def get(self, request: Request) -> Response:
        qs = scoped(self, EngineeringChangeRequest.objects.all())
        status = query_choice(request, "status", EcrStatus.values)
        if status:
            qs = qs.filter(status=status)
        kind = query_choice(request, "target_kind", EcrTargetKind.values)
        if kind:
            qs = qs.filter(target_kind=kind)
        target = query_uuid(request, "target_id")
        if target is not None:
            qs = qs.filter(target_id=target)
        return paginate_batch(request, self, qs, _rows(S.change), ordering=("-change_no",))

    def post(self, request: Request) -> Response:
        data = body_of(request, "EngineeringChangeCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            e = changes.create_change_request(
                caller,
                target_kind=data["target_kind"],
                target_id=data["target_id"],
                reason=data["reason"],
                proposed_effectivity=data.get("proposed_effectivity", ""),
                request_id=rid,
            )
            e.refresh_from_db()
            return stored(201, S.change(e), e.row_version)

        return write(self, run)


class EngineeringChangeView(Phase03View):
    required_action = CHANGE_READ

    def get(self, request: Request, engineering_change_id: uuid.UUID) -> Response:
        e = object_or_404(self, EngineeringChangeRequest.objects.all(), engineering_change_id)
        return etag_response(S.change(e), e.row_version)


def change_action(verb: str) -> type[Phase03View]:
    schema = {
        "submit": "EmptyRequest",
        "withdraw": "ReasonRequest",
        "decide": "EngineeringChangeDecisionRequest",
    }[verb]

    class _View(Phase03View):
        required_action = CHANGE_DECIDE if verb == "decide" else CHANGE_REQUEST

        def post(self, request: Request, engineering_change_id: uuid.UUID) -> Response:
            expected = if_match(self)
            data = body_of(request, schema)

            def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
                pk = engineering_change_id
                if verb == "submit":
                    e = changes.submit_change_request(caller, pk, expected_version=expected, request_id=rid)
                elif verb == "withdraw":
                    e = changes.withdraw_change_request(
                        caller, pk, expected_version=expected, reason=data["reason"], request_id=rid
                    )
                else:
                    e = changes.decide_change_request(
                        caller,
                        pk,
                        approve=data["decision"] == "APPROVE",
                        expected_version=expected,
                        reason=data.get("reason", ""),
                        request_id=rid,
                    )
                e.refresh_from_db()
                return stored(200, S.change(e), e.row_version)

            return write(self, run)

    _View.__name__ = f"{verb.capitalize()}EngineeringChangeView"
    _View.__qualname__ = _View.__name__
    return _View


SubmitEngineeringChangeView = change_action("submit")
WithdrawEngineeringChangeView = change_action("withdraw")
DecideEngineeringChangeView = change_action("decide")


# ========================================================================================= packages
def _package_out(pk: uuid.UUID, status: int = 200) -> StoredResponse:
    p = TechnicalPackage.objects.get(pk=pk)
    return stored(status, S.package(p), p.row_version)


class TechnicalPackagesView(Phase03View):
    required_action = PACKAGE_READ
    write_action = PACKAGE_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, TechnicalPackage.objects.all())
        status = query_choice(request, "status", PackageStatus.values)
        if status:
            qs = qs.filter(status=status)
        style_rev = query_uuid(request, "style_revision_id")
        if style_rev is not None:
            qs = qs.filter(style_revision_id=style_rev)
        qs = apply_search(request, qs, "package_no")
        return paginate_batch(request, self, qs, S.packages_many, ordering=("-package_no",))

    def post(self, request: Request) -> Response:
        data = body_of(request, "TechnicalPackageCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            p = packages.create_package(caller, style_revision_id=data["style_revision_id"], request_id=rid)
            return _package_out(p.pk, 201)

        return write(self, run)


class TechnicalPackageView(Phase03View):
    required_action = PACKAGE_READ

    def get(self, request: Request, technical_package_id: uuid.UUID) -> Response:
        p = object_or_404(self, TechnicalPackage.objects.all(), technical_package_id)
        return etag_response(S.package(p), p.row_version)


class PackageItemsView(Phase03View):
    """Add an item to a DRAFT package (the package's If-Match: its row version covers the items)."""

    required_action = PACKAGE_MANAGE

    def post(self, request: Request, technical_package_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "PackageItemCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            packages.add_package_item(
                caller,
                technical_package_id,
                item_kind=data["item_kind"],
                ref_id=data["ref_id"],
                expected_version=expected,
                request_id=rid,
            )
            return _package_out(technical_package_id, 201)

        return write(self, run)


class RemovePackageItemView(Phase03View):
    required_action = PACKAGE_MANAGE

    def post(self, request: Request, technical_package_id: uuid.UUID, package_item_id: uuid.UUID) -> Response:
        expected = if_match(self)
        body_of(request, "EmptyRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            packages.remove_package_item(
                caller,
                technical_package_id,
                item_id=package_item_id,
                expected_version=expected,
                request_id=rid,
            )
            return _package_out(technical_package_id)

        return write(self, run)


class CheckTechnicalPackageView(Phase03View):
    """Side-effect free: the problem list of the package (codes only); empty = ready."""

    required_action = PACKAGE_READ
    idempotent = False

    def post(self, request: Request, technical_package_id: uuid.UUID) -> Response:
        p = object_or_404(self, TechnicalPackage.objects.all(), technical_package_id)
        body_of(request, "EmptyRequest")
        problems = packages.check_package(self.caller(), p.pk)
        return Response(S.package_check(p, problems), headers={"Cache-Control": "no-store"})


def package_action(verb: str) -> type[Phase03View]:
    schema = {
        "submit": "EmptyRequest",
        "approve": "OptionalDecisionNoteRequest",
        "reject": "ReasonRequest",
        "release": "EmptyRequest",
    }[verb]
    action = {
        "submit": PACKAGE_MANAGE,
        "approve": PACKAGE_APPROVE,
        "reject": PACKAGE_APPROVE,
        "release": PACKAGE_RELEASE,
    }[verb]

    class _View(Phase03View):
        required_action = action

        def post(self, request: Request, technical_package_id: uuid.UUID) -> Response:
            expected = if_match(self)
            data = body_of(request, schema)

            def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
                pk = technical_package_id
                if verb == "submit":
                    packages.submit_package(caller, pk, expected_version=expected, request_id=rid)
                elif verb == "release":  # 04.4: the DEC-075 release rule set (N-2), no longer locked
                    release.release_technical_package(caller, pk, expected_version=expected, request_id=rid)
                else:
                    packages.decide_package(
                        caller,
                        pk,
                        approve=verb == "approve",
                        expected_version=expected,
                        reason=data.get("note", "") if verb == "approve" else data["reason"],
                        request_id=rid,
                    )
                return _package_out(pk)

            return write(self, run)

    _View.__name__ = f"{verb.capitalize()}TechnicalPackageView"
    _View.__qualname__ = _View.__name__
    return _View


SubmitTechnicalPackageView = package_action("submit")
ApproveTechnicalPackageView = package_action("approve")
RejectTechnicalPackageView = package_action("reject")
ReleaseTechnicalPackageView = package_action("release")


# ===================================================================================== fabrication
def _fabrication_out(pk: uuid.UUID, status: int = 200) -> StoredResponse:
    r = ToolFabricationRequest.objects.get(pk=pk)
    return stored(status, S.fabrication(r), r.row_version)


class CreateToolFabricationRequestView(Phase03View):
    """Stage 1 (need): an APPROVED revision of a live tool; the HTTP Idempotency-Key is the engine's key."""

    required_action = FAB_REQUEST

    def post(self, request: Request) -> Response:
        data = body_of(request, "ToolFabricationRequestCreate")
        key = http_key(self)

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            r, _replayed = fabrication.create_fabrication_request(
                caller,
                tool_kind=SPEC_OF_KIND[data["tool_kind"]],
                revision_id=data["revision_id"],
                need_type=data["need_type"],
                quantity=data["quantity"],
                idempotency_key=key,
                needed_by=data.get("needed_by"),
                similar_check_note=data.get("similar_check_note", ""),
                request_id=rid,
            )
            audit_noop(
                uow,
                action="engineering.tool_fabrication.request_same",
                resource_type="engineering.tool_fabrication",
                resource_id=r.pk,
            )
            return _fabrication_out(r.pk, 201)

        return write(self, run)


def fabrication_action(verb: str) -> type[Phase03View]:
    schema = {
        "approve": "EmptyRequest",
        "cancel": "ReasonRequest",
        "accept": "FabricationAcceptRequest",
        "start": "EmptyRequest",
        "ready": "OptionalDecisionNoteRequest",
        "fit": "ConfirmFitRequest",
    }[verb]
    action = {
        "approve": FAB_APPROVE,
        "cancel": FAB_REQUEST,
        "accept": SUPPLY_MANAGE,
        "start": SUPPLY_MANAGE,
        "ready": SUPPLY_MANAGE,
        "fit": FIT,
    }[verb]

    class _View(Phase03View):
        required_action = action

        def post(self, request: Request, fabrication_request_id: uuid.UUID) -> Response:
            expected = if_match(self)
            data = body_of(request, schema)

            def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
                pk, v = fabrication_request_id, expected
                if verb == "approve":
                    fabrication.approve_fabrication_request(caller, pk, expected_version=v, request_id=rid)
                elif verb == "cancel":
                    fabrication.cancel_fabrication_request(
                        caller, pk, expected_version=v, reason=data["reason"], request_id=rid
                    )
                elif verb == "accept":
                    fabrication.accept_fabrication_request(
                        caller,
                        pk,
                        expected_version=v,
                        supplier_ref=data.get("supplier_ref", ""),
                        note=data.get("note", ""),
                        request_id=rid,
                    )
                elif verb == "start":
                    fabrication.start_fabrication(caller, pk, expected_version=v, request_id=rid)
                elif verb == "ready":
                    fabrication.announce_ready(
                        caller, pk, expected_version=v, note=data.get("note", ""), request_id=rid
                    )
                else:
                    fabrication.confirm_fit(
                        caller, pk, instance_id=data["tool_instance_id"], expected_version=v, request_id=rid
                    )
                return _fabrication_out(pk)

            return write(self, run)

    _View.__name__ = f"{verb.capitalize()}ToolFabricationView"
    _View.__qualname__ = _View.__name__
    return _View


ApproveToolFabricationRequestView = fabrication_action("approve")
CancelToolFabricationRequestView = fabrication_action("cancel")
AcceptToolFabricationRequestView = fabrication_action("accept")
StartToolFabricationView = fabrication_action("start")
AnnounceFabricationReadyView = fabrication_action("ready")
ConfirmToolFitView = fabrication_action("fit")


class ToolFabricationRequestsView(Phase03View):
    required_action = SUPPLY_READ

    def get(self, request: Request) -> Response:
        qs = scoped(self, ToolFabricationRequest.objects.all())
        if request.query_params.get("at_risk") is not None:
            self.in_scope()
            changes.at_risk_count()  # DEC-067 OPEN: 409 AT_RISK_NOT_DECIDED, never a guess
        status = query_choice(request, "status", FabricationStatus.values)
        if status:
            qs = qs.filter(status=status)
        kind = query_choice(request, "tool_kind", ToolKind.values)
        if kind:
            qs = qs.filter(tool_kind=kind)
        tool = query_uuid(request, "tool_id")
        if tool is not None:
            qs = qs.filter(tool_id=tool)
        is_open = query_bool(request, "open")
        if is_open is not None:
            qs = (
                qs.exclude(status__in=FABRICATION_CLOSED)
                if is_open
                else qs.filter(status__in=FABRICATION_CLOSED)
            )
        qs = apply_search(request, qs, "request_no", "supplier_ref")
        return paginate_batch(request, self, qs, _rows(S.fabrication_summary), ordering=("-request_no",))


class ToolFabricationCountsView(Phase03View):
    """Page 10 KPI cards: ``by_status`` facts plus three groups; «ریسک تأخیر» is DEC-067 (marker)."""

    required_action = SUPPLY_READ

    def get(self, request: Request) -> Response:
        self.in_scope()
        by = _counts(ToolFabricationRequest.objects.all(), "status", FabricationStatus.values)
        body = {
            "by_status": by,
            "awaiting_review": by["NEED_DRAFT"],
            "in_fabrication": by["IN_SUPPLY"] + by["IN_FABRICATION"],
            "awaiting_receipt": by["READY_ANNOUNCED"] + by["PARTIALLY_RECEIVED"],
            "at_risk": AT_RISK_NOT_DECIDED,
            "as_of": utc_req(db_now()),
        }
        return Response(body, headers={"Cache-Control": "no-store"})


class ToolFabricationRequestView(Phase03View):
    required_action = SUPPLY_READ

    def get(self, request: Request, fabrication_request_id: uuid.UUID) -> Response:
        r = object_or_404(self, ToolFabricationRequest.objects.all(), fabrication_request_id)
        return etag_response(S.fabrication(r), r.row_version)


class FabricationFollowUpsView(Phase03View):
    required_action = SUPPLY_MANAGE

    def post(self, request: Request, fabrication_request_id: uuid.UUID) -> Response:
        data = body_of(request, "FabricationFollowUpRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            fabrication.add_follow_up(caller, fabrication_request_id, note=data["note"], request_id=rid)
            return _fabrication_out(fabrication_request_id, 201)

        return write(self, run)


class SupplierPromisesView(Phase03View):
    required_action = SUPPLY_MANAGE

    def post(self, request: Request, fabrication_request_id: uuid.UUID) -> Response:
        data = body_of(request, "SupplierPromiseRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            fabrication.add_supplier_promise(
                caller,
                fabrication_request_id,
                promised_date=data["promised_date"],
                supplier_ref=data.get("supplier_ref", ""),
                note=data.get("note", ""),
                request_id=rid,
            )
            return _fabrication_out(fabrication_request_id, 201)

        return write(self, run)


# ======================================================================================== toolroom
class ToolroomLocationsView(Phase03View):
    required_action = INSTANCE_READ

    def get(self, request: Request) -> Response:
        qs = scoped(self, ToolroomLocation.objects.all())
        status = query_choice(request, "status", ("ACTIVE", "INACTIVE"))
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, _rows(S.location), ordering=("code", "id"))


class ToolInstancesView(Phase03View):
    required_action = INSTANCE_READ

    def get(self, request: Request) -> Response:
        qs = scoped(self, ToolInstance.objects.all())
        kind = query_choice(request, "tool_kind", ToolKind.values)
        if kind:
            qs = qs.filter(tool_kind=kind)
        tool = query_uuid(request, "tool_id")
        if tool is not None:
            qs = qs.filter(tool_id=tool)
        condition = query_choice(request, "condition", ToolCondition.values)
        if condition:
            qs = qs.filter(condition=condition)
        loc = query_uuid(request, "location_id")
        if loc is not None:
            qs = qs.filter(location_id=loc)
        fab = query_uuid(request, "fabrication_request_id")  # REV-0344: copies of one request, server-side
        if fab is not None:
            qs = qs.filter(receipt__fabrication_request_id=fab)
        return paginate_batch(request, self, qs, S.instances_many, ordering=NEWEST)


class ToolInstanceView(Phase03View):
    required_action = INSTANCE_READ

    def get(self, request: Request, tool_instance_id: uuid.UUID) -> Response:
        i = object_or_404(self, ToolInstance.objects.all(), tool_instance_id)
        return etag_response(S.instance(i), i.row_version)


class ToolReceiptsView(Phase03View):
    """Stage 5: physical receipt by the toolroom keeper only (DEC-064); never above the requested quantity."""

    required_action = RECEIPT_POST

    def post(self, request: Request) -> Response:
        data = body_of(request, "ToolReceiptRequest")
        key = http_key(self)

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            rec, _replayed = toolroom.record_receipt(
                caller,
                data["fabrication_request_id"],
                received_quantity=data["received_quantity"],
                location_id=data["location_id"],
                idempotency_key=key,
                quarantined_quantity=data.get("quarantined_quantity", 0),
                physical_tags=data.get("physical_tags"),
                note=data.get("note", ""),
                request_id=rid,
            )
            audit_noop(
                uow, action="toolroom.receipt.post_same", resource_type="toolroom.receipt", resource_id=rec.pk
            )
            return stored(201, S.receipt(ToolReceipt.objects.get(pk=rec.pk)))

        return write(self, run)


def _instance_out(pk: uuid.UUID) -> StoredResponse:
    i = ToolInstance.objects.get(pk=pk)
    return stored(200, S.instance(i), i.row_version)


class MoveToolInstanceView(Phase03View):
    required_action = INSTANCE_MOVE

    def post(self, request: Request, tool_instance_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ToolMoveRequest")
        key = http_key(self)

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            lock_checked(ToolInstance, tool_instance_id, scope=lambda _i: None, expected=expected)
            mv, _replayed = toolroom.move_instance(
                caller,
                tool_instance_id,
                movement_kind=data["movement_kind"],
                idempotency_key=key,
                to_location_id=data.get("to_location_id"),
                serial_id=data.get("serial_id"),
                reason=data.get("reason", ""),
                request_id=rid,
            )
            audit_noop(
                uow,
                action="toolroom.instance.move_same",
                resource_type="toolroom.instance",
                resource_id=mv.pk,
            )
            return _instance_out(tool_instance_id)

        return write(self, run)


class InspectToolInstanceView(Phase03View):
    """The only way to change a copy's condition (and out of MISSING / QUARANTINED, DIE-05)."""

    required_action = INSTANCE_INSPECT

    def post(self, request: Request, tool_instance_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ToolInspectionRequest")
        key = http_key(self)

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            lock_checked(ToolInstance, tool_instance_id, scope=lambda _i: None, expected=expected)
            isp, _replayed = toolroom.inspect_instance(
                caller,
                tool_instance_id,
                result_condition=data["result_condition"],
                reason=data["reason"],
                idempotency_key=key,
                location_id=data.get("location_id"),
                request_id=rid,
            )
            audit_noop(
                uow,
                action="toolroom.instance.inspect_same",
                resource_type="toolroom.instance",
                resource_id=isp.pk,
            )
            return _instance_out(tool_instance_id)

        return write(self, run)


class ToolLocationsView(Phase03View):
    """Engineering's read model of the copies (projection with ``as_of``); engineering never reads or moves a
    copy itself (DEC-064)."""

    required_action = LOCATION_READ

    def get(self, request: Request) -> Response:
        qs = scoped(self, ToolLocationProjection.objects.all())
        kind = query_choice(request, "tool_kind", ToolKind.values)
        if kind:
            qs = qs.filter(tool_kind=kind)
        tool = query_uuid(request, "tool_id")
        if tool is not None:
            qs = qs.filter(tool_id=tool)
        return paginate_batch(request, self, qs, _rows(S.tool_location), ordering=("tool_kind", "tool_id"))
