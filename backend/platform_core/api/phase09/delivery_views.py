"""Pick, departure, delivery, returns, the closeout of a serial and the figures of page 27 (PHASE_09 / 09.4,
part B) over ``dispatch/services``."""

from __future__ import annotations

import functools
import uuid
from typing import Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.dispatch.commands import ACTION
from platform_core.dispatch.delivery_models import DispatchReturn
from platform_core.dispatch.models import DispatchShipment
from platform_core.dispatch.services import deliveries, delivery_reads, reads, returns

from ..phase01.common import NO_STORE, etag_response, query_uuid
from . import blind
from .bodies import NO_BODY
from .common import Phase09View, command, listing, plain, record_of

# the masked name of a receiver stands only in ``getShipment`` (C9-11), so in no answer here
_shipment: Final = functools.partial(
    command,
    answer=record_of(DispatchShipment, reads.shipment_views, blind.shipments),
    resource="dispatch.shipment",
)
on_return: Final = functools.partial(
    command,
    answer=record_of(DispatchReturn, delivery_reads.return_views, blind.returns),
    resource="dispatch.return",
)


# ------------------------------------------------------------------------------------------- shipments
class PickShipmentView(Phase09View):
    required_action = ACTION["pickShipment"]

    def post(self, request: Request, shipment_id: uuid.UUID) -> Response:
        return _shipment(self, deliveries.pick_shipment, shipment_id, schema="ShipmentPickRequest")


class DispatchShipmentView(Phase09View):
    """The answer has ``warnings``: goods without a Rahkaran receipt number leave all the same (DEC-107)."""

    required_action = ACTION["dispatchShipment"]

    def post(self, request: Request, shipment_id: uuid.UUID) -> Response:
        return _shipment(
            self,
            deliveries.dispatch_shipment,
            shipment_id,
            schema="ShipmentDispatchRequest",
            with_warnings=True,
        )


class ConfirmCustomerReceiptView(Phase09View):
    required_action = ACTION["confirmCustomerReceipt"]

    def post(self, request: Request, shipment_id: uuid.UUID) -> Response:
        return _shipment(
            self, deliveries.confirm_customer_receipt, shipment_id, schema="CustomerReceiptRequest"
        )


class CorrectCustomerReceiptView(Phase09View):
    required_action = ACTION["correctCustomerReceipt"]

    def post(self, request: Request, shipment_id: uuid.UUID) -> Response:
        return _shipment(
            self,
            deliveries.correct_customer_receipt,
            shipment_id,
            schema="CustomerReceiptCorrectionRequest",
        )


class ReconcileShipmentView(Phase09View):
    required_action = ACTION["reconcileShipment"]

    def post(self, request: Request, shipment_id: uuid.UUID) -> Response:
        return _shipment(self, deliveries.reconcile_shipment, shipment_id, schema=NO_BODY)


# ------------------------------------------------------------------------------------------- returns
class ReturnsView(Phase09View):
    required_action = ACTION["listReturns"]
    write_action = ACTION["authorizeReturn"]

    def get(self, request: Request) -> Response:
        rows = delivery_reads.query_returns(self.caller(), serial_id=query_uuid(request, "serial_id"))
        return listing(self, rows, delivery_reads.return_views, cut=blind.returns)

    def post(self, request: Request) -> Response:
        return on_return(self, returns.authorize_return, schema="ReturnAuthorizeRequest", status=201)


class ReturnView(Phase09View):
    required_action = ACTION["getReturn"]

    def get(self, request: Request, return_id: uuid.UUID) -> Response:
        caller = self.caller()
        out = plain(blind.returns(caller, [delivery_reads.get_return(caller, return_id)])[0])
        return etag_response(out, out["row_version"])


class ReceiveReturnView(Phase09View):
    required_action = ACTION["receiveReturn"]

    def post(self, request: Request, return_id: uuid.UUID) -> Response:
        return on_return(self, returns.receive_return, return_id, schema="ReturnReceiveRequest")


class CloseReturnView(Phase09View):
    """The good part of a wrong receipt is received again: that needs ``fg.receipt.post`` too (403)."""

    required_action = ACTION["closeReturn"]

    def post(self, request: Request, return_id: uuid.UUID) -> Response:
        return on_return(self, returns.close_return, return_id, schema="ReturnCloseRequest")


class CancelReturnView(Phase09View):
    required_action = ACTION["cancelReturn"]

    def post(self, request: Request, return_id: uuid.UUID) -> Response:
        return on_return(self, returns.cancel_return, return_id, schema="FgReasonRequest")


# ------------------------------------------------------------------------------------------- figures
class SerialCloseoutView(Phase09View):
    """No ``ETag``: ``row_version`` is that of the serial, and the quantities change without it."""

    required_action = ACTION["getSerialCloseout"]

    def get(self, request: Request, serial_id: uuid.UUID) -> Response:
        return Response(plain(delivery_reads.get_serial_closeout(self.caller(), serial_id)), headers=NO_STORE)


class DispatchSummaryView(Phase09View):
    required_action = ACTION["getDispatchSummary"]

    def get(self, request: Request) -> Response:
        return Response(plain(delivery_reads.get_dispatch_summary(self.caller())), headers=NO_STORE)
