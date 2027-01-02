"""PHASE_07 routes (docs/api/planned/phase-07.yaml, step 07.4). Every path is marked ``x-aleekhan-served`` in
the planned contract (route parity). Operations whose rule is not
decided are routed and answer 409 ``RULE_NOT_APPROVED``."""

from __future__ import annotations

from django.urls import URLPattern, path

from . import floor_views as L
from . import material_views as X
from . import order_views as O
from . import shift_views as T

U = "<uuid:{}>".format
P, M = "production", "maintenance"
ORDER = f"{P}/work-orders/{U('work_order_id')}"
BATCH = f"{P}/batches/{U('work_batch_id')}"
OPERATION = f"{P}/batch-operations/{U('batch_operation_id')}"
ACTIVITY = f"{P}/activities/{U('activity_id')}"
REWORK = f"{P}/rework-orders/{U('rework_order_id')}"
REPLACEMENT = f"{P}/replacement-requests/{U('replacement_request_id')}"
TRANSFER = f"{P}/batch-transfers/{U('batch_transfer_id')}"
SHIFT = f"{P}/shifts/{U('shift_instance_id')}"
HANDOVER = f"{P}/shift-handovers/{U('handover_id')}"
STOP = f"{P}/downtimes/{U('production_downtime_id')}"
REASON = f"{P}/reason-codes/{U('reason_code_id')}"
SPLIT = f"{P}/line-split-requests/{U('line_split_request_id')}"
BUNDLE = f"{P}/bundles/{U('bundle_id')}"
RECEIPT = f"{P}/material-receipts/{U('material_receipt_id')}"
REPAIR = f"{M}/orders/{U('maintenance_order_id')}"

urlpatterns: list[URLPattern] = [
    # work orders
    path(f"{P}/work-orders", O.WorkOrdersView.as_view()),
    path(ORDER, O.WorkOrderView.as_view()),
    path(f"{ORDER}/route-check", O.RouteCheckView.as_view()),
    path(f"{ORDER}/release", O.ReleaseWorkOrderView.as_view()),
    path(f"{ORDER}/hold", O.HoldWorkOrderView.as_view()),
    path(f"{ORDER}/resume", O.ResumeWorkOrderView.as_view()),
    path(f"{ORDER}/cancel", O.CancelWorkOrderView.as_view()),
    path(f"{ORDER}/close", O.CloseWorkOrderView.as_view()),
    path(f"{ORDER}/progress", O.ProgressView.as_view()),
    path(f"{ORDER}/genealogy", O.GenealogyView.as_view()),
    # batches
    path(f"{P}/batches", O.BatchesView.as_view()),
    path(f"{ORDER}/batches", O.OrderBatchesView.as_view()),
    path(BATCH, O.BatchView.as_view()),
    path(f"{BATCH}/assign-line", O.AssignLineView.as_view()),
    path(f"{BATCH}/split", O.SplitBatchView.as_view()),
    path(f"{BATCH}/merge", O.MergeBatchesView.as_view()),
    path(f"{BATCH}/operations", O.BatchOperationsView.as_view()),
    path(f"{OPERATION}/route-decision", O.RouteDecisionView.as_view()),
    # one order on two lines
    path(f"{P}/line-split-requests", O.LineSplitsView.as_view()),
    path(f"{ORDER}/line-split-requests", O.RequestLineSplitView.as_view()),
    path(f"{SPLIT}/approve", O.ApproveLineSplitView.as_view()),
    path(f"{SPLIT}/reject", O.RejectLineSplitView.as_view()),
    path(f"{SPLIT}/withdraw", O.WithdrawLineSplitView.as_view()),
    # bundles and labels
    path(f"{BATCH}/bundles", O.BundlesView.as_view()),
    path(f"{BUNDLE}/void", O.VoidBundleView.as_view()),
    path(f"{BUNDLE}/labels", O.IssueLabelView.as_view()),
    path(f"{P}/labels/<str:label>", O.LookUpLabelView.as_view()),
    # work at the stations
    path(f"{P}/activities", L.ActivitiesView.as_view()),
    path(f"{OPERATION}/activities", L.StartOperationView.as_view()),
    path(f"{OPERATION}/start-needs", L.StartNeedsView.as_view()),
    path(f"{P}/lines/{U('line_id')}/helpers", L.LineHelpersView.as_view()),
    path(f"{ACTIVITY}/pause", L.PauseActivityView.as_view()),
    path(f"{ACTIVITY}/resume", L.ResumeActivityView.as_view()),
    path(f"{ACTIVITY}/close", L.CloseActivityView.as_view()),
    path(f"{ACTIVITY}/outputs", L.RecordOutputView.as_view()),
    path(f"{ACTIVITY}/scraps", L.RecordScrapView.as_view()),
    path(f"{ACTIVITY}/station-reworks", L.SendToReworkView.as_view()),
    path(f"{P}/ledger-entries/{U('entry_id')}/reverse", L.ReverseEntryView.as_view()),
    path(f"{BATCH}/ledger-entries", L.LedgerView.as_view()),
    # Quality hand-over, rework, replacement
    path(f"{OPERATION}/qc-submissions", L.SubmitToQualityView.as_view()),
    path(f"{P}/qc-submissions", L.QcSubmissionsView.as_view()),
    path(f"{P}/qc-submissions/{U('qc_submission_id')}", L.QcSubmissionView.as_view()),
    path(f"{P}/rework-orders", L.ReworkOrdersView.as_view()),
    path(REWORK, L.ReworkOrderView.as_view()),
    path(f"{REWORK}/plan", L.PlanReworkView.as_view()),
    path(f"{REWORK}/activities", L.StartReworkView.as_view()),
    path(f"{REWORK}/complete", L.CompleteReworkView.as_view()),
    path(f"{P}/replacement-requests", L.ReplacementsView.as_view()),
    path(f"{BATCH}/replacement-requests", L.RequestReplacementView.as_view()),
    path(f"{REPLACEMENT}/approve", L.ApproveReplacementView.as_view()),
    path(f"{REPLACEMENT}/reject", L.RejectReplacementView.as_view()),
    path(f"{REPLACEMENT}/cancel", L.CancelReplacementView.as_view()),
    # handing over between lines
    path(f"{P}/batch-transfers", L.TransfersView.as_view()),
    path(f"{BATCH}/transfers", L.ProposeTransferView.as_view()),
    path(f"{TRANSFER}/receive", L.ReceiveTransferView.as_view()),
    path(f"{TRANSFER}/withdraw", L.WithdrawTransferView.as_view()),
    path(f"{TRANSFER}/send-back", L.SendBackTransferView.as_view()),
    # material on the floor
    path(f"{P}/material-receipts", X.MaterialReceiptsView.as_view()),
    path(f"{RECEIPT}/accept", X.AcceptMaterialView.as_view()),
    path(f"{RECEIPT}/count-corrections", X.CorrectCountView.as_view()),
    path(f"{RECEIPT}/consumptions", X.RecordConsumptionView.as_view()),
    path(f"{RECEIPT}/return-requests", X.RequestMaterialReturnView.as_view()),
    path(f"{P}/material-consumptions/{U('consumption_id')}/reversals", X.ReverseConsumptionView.as_view()),
    path(f"{P}/material-return-requests", X.MaterialReturnRequestsView.as_view()),
    path(
        f"{P}/material-return-requests/{U('return_request_id')}/cancel", X.CancelMaterialReturnView.as_view()
    ),
    path(f"{P}/material-return-requests/{U('return_request_id')}/join", X.JoinMaterialReturnView.as_view()),
    path(f"{P}/measured-materials", X.MeasuredMaterialsView.as_view()),
    path(
        f"{P}/measured-materials/{U('measured_material_id')}/retire", X.RetireMeasuredMaterialView.as_view()
    ),
    path(f"{BATCH}/material-use", X.BatchMaterialUseView.as_view()),
    # shifts and stops
    path(f"{P}/shifts", T.ShiftsView.as_view()),
    path(f"{P}/shift-plan", T.ShiftPlanView.as_view()),
    path(SHIFT, T.ShiftView.as_view()),
    path(f"{SHIFT}/targets", T.ShiftTargetsView.as_view()),
    path(f"{SHIFT}/withdraw", T.WithdrawShiftView.as_view()),
    path(f"{SHIFT}/supervisor", T.ShiftSupervisorView.as_view()),
    path(f"{SHIFT}/presence", T.PresenceView.as_view()),
    path(f"{SHIFT}/handover", T.SubmitHandoverView.as_view()),
    path(f"{SHIFT}/operator-performance", T.PerformanceView.as_view()),
    path(HANDOVER, T.HandoverView.as_view()),
    path(f"{HANDOVER}/accept", T.AcceptHandoverView.as_view()),
    path(f"{HANDOVER}/dispute", T.DisputeHandoverView.as_view()),
    path(f"{P}/downtimes", T.DowntimesView.as_view()),
    path(f"{STOP}/resolve", T.ResolveDowntimeView.as_view()),
    path(f"{STOP}/cancel", T.CancelDowntimeView.as_view()),
    path(f"{STOP}/void", T.VoidDowntimeView.as_view()),
    # lists of the factory
    path(f"{P}/reason-codes", T.ReasonCodesView.as_view()),
    path(f"{REASON}/approve", T.ApproveReasonCodeView.as_view()),
    path(f"{REASON}/retire", T.RetireReasonCodeView.as_view()),
    path(f"{P}/stations", T.StationsView.as_view()),
    path(f"{P}/stations/{U('station_id')}", T.StationView.as_view()),
    path(f"{P}/terminal-devices", T.DevicesView.as_view()),
    path(f"{P}/terminal-devices/{U('device_id')}/revoke", T.RevokeDeviceView.as_view()),
    path(f"{P}/offline-syncs", T.OfflineSyncView.as_view()),
    path(f"{P}/offline-conflicts", T.OfflineConflictsView.as_view()),
    path(f"{P}/offline-conflicts/{U('offline_conflict_id')}/resolve", T.ResolveConflictView.as_view()),
    # boards
    path(f"{P}/terminal/my-work", T.TerminalWorkView.as_view()),
    path(f"{P}/line-board", T.LineBoardView.as_view()),
    path(f"{P}/cutting-board", T.CuttingBoardView.as_view()),
    path(f"{P}/command-outcome", T.CommandOutcomeView.as_view()),
    path(f"{P}/public-board", T.PublicBoardView.as_view()),
    # maintenance, part of PHASE_07
    path(f"{M}/orders", T.MaintenanceOrdersView.as_view()),
    path(REPAIR, T.MaintenanceOrderView.as_view()),
    path(f"{REPAIR}/spare-part-needs", T.SparePartNeedsView.as_view()),
    path(f"{REPAIR}/complete", T.CompleteMaintenanceOrderView.as_view()),
    path(f"{REPAIR}/cancel", T.CancelMaintenanceOrderView.as_view()),
    path(f"{M}/instruments", T.InstrumentsView.as_view()),
    path(f"{M}/instruments/{U('instrument_id')}/calibrations", T.CalibrationsView.as_view()),
    path(
        f"{M}/instruments/{U('instrument_id')}/calibrations/{U('calibration_record_id')}/certificates",
        T.CalibrationCertificateView.as_view(),
    ),
    path(f"{M}/units", T.MaintenanceUnitsView.as_view()),
]
