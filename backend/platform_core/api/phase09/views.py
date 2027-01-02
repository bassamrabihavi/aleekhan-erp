"""Locations, sales documents and shipment plans (PHASE_09 / 09.4) over the engine of 09.3
(``dispatch/services``): nine commands and seven reads. Nothing here moves stock."""

from __future__ import annotations

import functools
import uuid
from collections.abc import Iterable
from typing import Any, Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.dispatch.commands import ACTION
from platform_core.dispatch.models import DispatchSalesDocument, DispatchShipment, FgLocation
from platform_core.dispatch.rules import ShipmentState
from platform_core.dispatch.services import documents, locations, reads, shipments

from ..phase01.common import NO_STORE, etag_response, query_choice, query_uuid
from . import blind
from .common import Phase09View, command, listing, plain, record_of


def _locations(rows: Iterable[FgLocation]) -> list[dict[str, Any]]:
    return [reads.location_view(loc) for loc in rows]


_location: Final = functools.partial(
    command, answer=record_of(FgLocation, _locations), resource="fg.location"
)
_document: Final = functools.partial(
    command,
    answer=record_of(DispatchSalesDocument, reads.sales_document_views),
    resource="dispatch.sales_document",
)
_shipment: Final = functools.partial(
    command,
    answer=record_of(DispatchShipment, reads.shipment_views, blind.shipments),
    resource="dispatch.shipment",
)


# ----------------------------------------------------------------------------------------------- locations
class LocationsView(Phase09View):
    required_action = ACTION["listFgLocations"]
    write_action = ACTION["createFgLocation"]

    def get(self, request: Request) -> Response:
        return listing(self, reads.query_locations(self.caller()), _locations, ordering=("code", "id"))

    def post(self, request: Request) -> Response:
        return _location(self, locations.create_location, schema="FgLocationCreateRequest", status=201)


class LocationView(Phase09View):
    required_action = ACTION["updateFgLocation"]

    def patch(self, request: Request, location_id: uuid.UUID) -> Response:
        return _location(self, locations.update_location, location_id, schema="FgLocationUpdateRequest")


# ------------------------------------------------------------------------------------------- sales documents
class SalesDocumentsView(Phase09View):
    required_action = ACTION["listSalesDocuments"]
    write_action = ACTION["enterSalesDocument"]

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
    required_action = ACTION["getSalesDocument"]

    def get(self, request: Request, sales_document_id: uuid.UUID) -> Response:
        out = plain(reads.get_sales_document(self.caller(), sales_document_id))
        return etag_response(out, out["row_version"])


class CancelSalesDocumentView(Phase09View):
    required_action = ACTION["cancelSalesDocument"]

    def post(self, request: Request, sales_document_id: uuid.UUID) -> Response:
        return _document(self, documents.cancel_sales_document, sales_document_id, schema="FgReasonRequest")


# ------------------------------------------------------------------------------------------------- shipments
class ShipmentsView(Phase09View):
    required_action = ACTION["listShipments"]
    write_action = ACTION["createShipment"]

    def get(self, request: Request) -> Response:
        rows = reads.query_shipments(
            self.caller(),
            serial_id=query_uuid(request, "serial_id"),
            customer_id=query_uuid(request, "customer_id"),
            state=query_choice(request, "state", [s.value for s in ShipmentState]),
        )
        return listing(self, rows, reads.shipment_views, cut=blind.shipments)

    def post(self, request: Request) -> Response:
        return _shipment(self, shipments.create_shipment, schema="ShipmentCreateRequest", status=201)


class ShipmentView(Phase09View):
    required_action = ACTION["getShipment"]
    write_action = ACTION["updateShipment"]

    def get(self, request: Request, shipment_id: uuid.UUID) -> Response:
        caller = self.caller()
        out = plain(blind.shipments(caller, [reads.get_shipment(caller, shipment_id)])[0])
        return etag_response(out, out["row_version"])

    def patch(self, request: Request, shipment_id: uuid.UUID) -> Response:
        return _shipment(self, shipments.update_shipment, shipment_id, schema="ShipmentUpdateRequest")


class MatchShipmentDocumentView(Phase09View):
    required_action = ACTION["matchShipmentDocument"]

    def post(self, request: Request, shipment_id: uuid.UUID) -> Response:
        return _shipment(self, shipments.match_shipment_document, shipment_id, schema="ShipmentMatchRequest")


class ReopenShipmentDraftView(Phase09View):
    required_action = ACTION["reopenShipmentDraft"]

    def post(self, request: Request, shipment_id: uuid.UUID) -> Response:
        return _shipment(self, shipments.reopen_shipment_draft, shipment_id, schema="FgReasonRequest")


class CancelShipmentView(Phase09View):
    required_action = ACTION["cancelShipment"]

    def post(self, request: Request, shipment_id: uuid.UUID) -> Response:
        return _shipment(self, shipments.cancel_shipment, shipment_id, schema="FgReasonRequest")


class ShipmentEligibilityView(Phase09View):
    """Information only: pick and departure check again under their locks. No ``ETag``: the answer depends on
    the order, the serial, the document and the store too."""

    required_action = ACTION["checkShipmentEligibility"]

    def get(self, request: Request, shipment_id: uuid.UUID) -> Response:
        return Response(plain(reads.check_shipment_eligibility(self.caller(), shipment_id)), headers=NO_STORE)


class OpenCommitmentsView(Phase09View):
    required_action = ACTION["listOpenCommitments"]

    def get(self, request: Request) -> Response:
        rows = reads.query_open_commitments(
            self.caller(),
            serial_id=query_uuid(request, "serial_id"),
            customer_id=query_uuid(request, "customer_id"),
        )
        return listing(self, rows, reads.commitment_views, cut=blind.commitments)
