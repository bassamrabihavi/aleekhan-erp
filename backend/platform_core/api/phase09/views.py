"""Locations, sales documents and shipment plans (PHASE_09 / 09.4, part A) over the engine of 09.3
(``dispatch/services``): nine commands and seven reads. Nothing here moves stock."""

from __future__ import annotations

import functools
import uuid
from collections.abc import Iterable
from typing import Any, Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.dispatch.commands import PERMISSION
from platform_core.dispatch.models import DispatchSalesDocument, DispatchShipment, FgLocation
from platform_core.dispatch.rules import ShipmentState
from platform_core.dispatch.services import documents, locations, reads, shipments

from ..phase01.common import NO_STORE, etag_response, query_choice, query_uuid
from .common import Phase09View, command, listing, plain


def _locations(rows: Iterable[FgLocation]) -> list[dict[str, Any]]:
    return [reads.location_view(loc) for loc in rows]


_location: Final = functools.partial(command, model=FgLocation, views=_locations, resource="fg.location")
_document: Final = functools.partial(
    command,
    model=DispatchSalesDocument,
    views=reads.sales_document_views,
    resource="dispatch.sales_document",
)
_shipment: Final = functools.partial(
    command, model=DispatchShipment, views=reads.shipment_views, resource="dispatch.shipment"
)


# ----------------------------------------------------------------------------------------------- locations
class LocationsView(Phase09View):
    required_action = PERMISSION["listFgLocations"]
    write_action = PERMISSION["createFgLocation"]

    def get(self, request: Request) -> Response:
        return listing(self, reads.query_locations(self.caller()), _locations, ordering=("code", "id"))

    def post(self, request: Request) -> Response:
        return _location(self, locations.create_location, schema="FgLocationCreateRequest", status=201)


class LocationView(Phase09View):
    required_action = PERMISSION["updateFgLocation"]

    def patch(self, request: Request, location_id: uuid.UUID) -> Response:
        return _location(self, locations.update_location, location_id, schema="FgLocationUpdateRequest")


# ------------------------------------------------------------------------------------------- sales documents
class SalesDocumentsView(Phase09View):
    required_action = PERMISSION["listSalesDocuments"]
    write_action = PERMISSION["enterSalesDocument"]

    def get(self, request: Request) -> Response:
        rows = reads.query_sales_documents(self.caller(), serial_id=query_uuid(request, "serial_id"))
        return listing(self, rows, reads.sales_document_views)

    def post(self, request: Request) -> Response:
        return _document(
            self,
            documents.enter_sales_document,
            schema="SalesDocumentCreateRequest",
            status=201,
            with_warnings=True,
        )


class SalesDocumentView(Phase09View):
    required_action = PERMISSION["getSalesDocument"]

    def get(self, request: Request, sales_document_id: uuid.UUID) -> Response:
        out = plain(reads.get_sales_document(self.caller(), sales_document_id))
        return etag_response(out, out["row_version"])


class CancelSalesDocumentView(Phase09View):
    required_action = PERMISSION["cancelSalesDocument"]

    def post(self, request: Request, sales_document_id: uuid.UUID) -> Response:
        return _document(self, documents.cancel_sales_document, sales_document_id, schema="FgReasonRequest")


# ------------------------------------------------------------------------------------------------- shipments
class ShipmentsView(Phase09View):
    required_action = PERMISSION["listShipments"]
    write_action = PERMISSION["createShipment"]

    def get(self, request: Request) -> Response:
        rows = reads.query_shipments(
            self.caller(),
            serial_id=query_uuid(request, "serial_id"),
            customer_id=query_uuid(request, "customer_id"),
            state=query_choice(request, "state", [s.value for s in ShipmentState]),
        )
        return listing(self, rows, reads.shipment_views)

    def post(self, request: Request) -> Response:
        return _shipment(self, shipments.create_shipment, schema="ShipmentCreateRequest", status=201)


class ShipmentView(Phase09View):
    required_action = PERMISSION["getShipment"]
    write_action = PERMISSION["updateShipment"]

    def get(self, request: Request, shipment_id: uuid.UUID) -> Response:
        out = plain(reads.get_shipment(self.caller(), shipment_id))
        return etag_response(out, out["row_version"])

    def patch(self, request: Request, shipment_id: uuid.UUID) -> Response:
        return _shipment(self, shipments.update_shipment, shipment_id, schema="ShipmentUpdateRequest")


class MatchShipmentDocumentView(Phase09View):
    required_action = PERMISSION["matchShipmentDocument"]

    def post(self, request: Request, shipment_id: uuid.UUID) -> Response:
        return _shipment(self, shipments.match_shipment_document, shipment_id, schema="ShipmentMatchRequest")


class ReopenShipmentDraftView(Phase09View):
    required_action = PERMISSION["reopenShipmentDraft"]

    def post(self, request: Request, shipment_id: uuid.UUID) -> Response:
        return _shipment(self, shipments.reopen_shipment_draft, shipment_id, schema="FgReasonRequest")


class CancelShipmentView(Phase09View):
    required_action = PERMISSION["cancelShipment"]

    def post(self, request: Request, shipment_id: uuid.UUID) -> Response:
        return _shipment(self, shipments.cancel_shipment, shipment_id, schema="FgReasonRequest")


class ShipmentEligibilityView(Phase09View):
    """Information only. Part A never answers ``eligible: true``. No ``ETag``: the answer depends on the
    order, the serial and the document too."""

    required_action = PERMISSION["checkShipmentEligibility"]

    def get(self, request: Request, shipment_id: uuid.UUID) -> Response:
        return Response(plain(reads.check_shipment_eligibility(self.caller(), shipment_id)), headers=NO_STORE)


class OpenCommitmentsView(Phase09View):
    required_action = PERMISSION["listOpenCommitments"]

    def get(self, request: Request) -> Response:
        rows = reads.query_open_commitments(
            self.caller(),
            serial_id=query_uuid(request, "serial_id"),
            customer_id=query_uuid(request, "customer_id"),
        )
        return listing(self, rows, reads.commitment_views)
