"""PHASE_09 routes (09.4, work-ahead): every path of ``docs/api/planned/phase-09.yaml``."""

from __future__ import annotations

from django.urls import URLPattern, path

from . import delivery_views as D
from . import stock_views as S
from . import views as V

FG, DI = "fg", "dispatch"
RECEIPT = f"{FG}/receipts/<uuid:receipt_id>"
COUNT = f"{FG}/counts/<uuid:count_id>"
DOCUMENT = f"{DI}/sales-documents/<uuid:sales_document_id>"
SHIPMENT = f"{DI}/shipments/<uuid:shipment_id>"
RETURN = f"{DI}/returns/<uuid:return_id>"

urlpatterns: list[URLPattern] = [
    # --- the store (page 26)
    path(f"{FG}/summary", S.FgSummaryView.as_view()),
    path(f"{FG}/locations", V.LocationsView.as_view()),
    path(f"{FG}/locations/<uuid:location_id>", V.LocationView.as_view()),
    path(f"{FG}/receivable-releases", S.ReceivableReleasesView.as_view()),
    path(f"{FG}/receipts", S.ReceiptsView.as_view()),
    path(RECEIPT, S.ReceiptView.as_view()),
    path(f"{RECEIPT}/match-document", S.MatchReceiptDocumentView.as_view()),
    path(f"{RECEIPT}/return", S.ReturnReceiptView.as_view()),
    path(f"{FG}/grade-returns", S.GradeReturnsView.as_view()),
    path(f"{FG}/discrepancies", S.DiscrepanciesView.as_view()),
    path(f"{FG}/discrepancies/<uuid:discrepancy_id>/resolve", S.ResolveDiscrepancyView.as_view()),
    path(f"{FG}/stock", S.StockView.as_view()),
    path(f"{FG}/ledger-entries", S.LedgerView.as_view()),
    path(f"{FG}/stock-moves", S.StockMovesView.as_view()),
    path(f"{FG}/blocked-stock-issues", S.BlockedStockIssuesView.as_view()),
    path(f"{FG}/counts", S.CountsView.as_view()),
    path(COUNT, S.CountView.as_view()),
    path(f"{COUNT}/goods", S.CountGoodsView.as_view()),
    path(f"{COUNT}/lines", S.CountLinesView.as_view()),
    path(f"{COUNT}/submit", S.SubmitCountView.as_view()),
    path(f"{COUNT}/cancel", S.CancelCountView.as_view()),
    path(f"{COUNT}/approve", S.ApproveCountView.as_view()),
    path(f"{COUNT}/reject", S.RejectCountView.as_view()),
    # --- dispatch (page 27)
    path(f"{DI}/summary", D.DispatchSummaryView.as_view()),
    path(f"{DI}/commitments", V.OpenCommitmentsView.as_view()),
    path(f"{DI}/sales-documents", V.SalesDocumentsView.as_view()),
    path(DOCUMENT, V.SalesDocumentView.as_view()),
    path(f"{DOCUMENT}/cancel", V.CancelSalesDocumentView.as_view()),
    path(f"{DI}/shipments", V.ShipmentsView.as_view()),
    path(SHIPMENT, V.ShipmentView.as_view()),
    path(f"{SHIPMENT}/eligibility", V.ShipmentEligibilityView.as_view()),
    path(f"{SHIPMENT}/match-document", V.MatchShipmentDocumentView.as_view()),
    path(f"{SHIPMENT}/pick", D.PickShipmentView.as_view()),
    path(f"{SHIPMENT}/reopen-draft", V.ReopenShipmentDraftView.as_view()),
    path(f"{SHIPMENT}/dispatch", D.DispatchShipmentView.as_view()),
    path(f"{SHIPMENT}/cancel", V.CancelShipmentView.as_view()),
    path(f"{SHIPMENT}/confirm-customer-receipt", D.ConfirmCustomerReceiptView.as_view()),
    path(f"{SHIPMENT}/correct-customer-receipt", D.CorrectCustomerReceiptView.as_view()),
    path(f"{SHIPMENT}/reconcile", D.ReconcileShipmentView.as_view()),
    path(f"{DI}/returns", D.ReturnsView.as_view()),
    path(RETURN, D.ReturnView.as_view()),
    path(f"{RETURN}/receive", D.ReceiveReturnView.as_view()),
    path(f"{RETURN}/close", D.CloseReturnView.as_view()),
    path(f"{RETURN}/cancel", D.CancelReturnView.as_view()),
    path(f"{DI}/serials/<uuid:serial_id>/closeout", D.SerialCloseoutView.as_view()),
]
