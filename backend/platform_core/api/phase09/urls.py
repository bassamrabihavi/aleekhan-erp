"""PHASE_09 routes, part A (09.4, work-ahead): the paths marked ``routed`` in
``docs/api/planned/phase-09.yaml``. Its other paths (receipt, stock, count, pick, departure, return, closeout)
are part B and not routed."""

from __future__ import annotations

from django.urls import URLPattern, path

from . import views as V

FG, DI = "fg", "dispatch"
DOCUMENT = f"{DI}/sales-documents/<uuid:sales_document_id>"
SHIPMENT = f"{DI}/shipments/<uuid:shipment_id>"

urlpatterns: list[URLPattern] = [
    path(f"{FG}/locations", V.LocationsView.as_view()),
    path(f"{FG}/locations/<uuid:location_id>", V.LocationView.as_view()),
    path(f"{DI}/commitments", V.OpenCommitmentsView.as_view()),
    path(f"{DI}/sales-documents", V.SalesDocumentsView.as_view()),
    path(DOCUMENT, V.SalesDocumentView.as_view()),
    path(f"{DOCUMENT}/cancel", V.CancelSalesDocumentView.as_view()),
    path(f"{DI}/shipments", V.ShipmentsView.as_view()),
    path(SHIPMENT, V.ShipmentView.as_view()),
    path(f"{SHIPMENT}/eligibility", V.ShipmentEligibilityView.as_view()),
    path(f"{SHIPMENT}/match-document", V.MatchShipmentDocumentView.as_view()),
    path(f"{SHIPMENT}/reopen-draft", V.ReopenShipmentDraftView.as_view()),
    path(f"{SHIPMENT}/cancel", V.CancelShipmentView.as_view()),
]
