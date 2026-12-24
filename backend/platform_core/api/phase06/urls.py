"""PHASE_06 routes (openapi-draft 0.18.0-draft; step 06.4, + 06.6 input freshness / needs). Every path is in
the contract (route parity); the operations kept PLANNED (supply engine of DEC-104, requirement-run input
assembly, batch re-validation, ERP adjustment task, location update) are not routed."""

from __future__ import annotations

from django.urls import URLPattern, path

from . import import_views as I
from . import integration_views as X
from . import reservation_views as R
from . import stock_views as W

U = "<uuid:{}>".format
IN, WH, QA, SU = "integration", "warehouse", "qa", "supply"

urlpatterns: list[URLPattern] = [
    # page 43: import profiles and batches
    path(f"{IN}/import-profiles", I.ImportProfilesView.as_view()),
    path(f"{IN}/import-profiles/{U('import_profile_id')}", I.ImportProfileView.as_view()),
    path(f"{IN}/import-profiles/{U('import_profile_id')}/revisions", I.ImportProfileRevisionsView.as_view()),
    path(
        f"{IN}/import-profile-revisions/{U('import_profile_revision_id')}/approve",
        I.ApproveImportProfileRevisionView.as_view(),
    ),
    path(f"{IN}/import-batches", I.ImportBatchesView.as_view()),
    path(f"{IN}/import-batches/{U('import_batch_id')}", I.ImportBatchView.as_view()),
    path(f"{IN}/import-batches/{U('import_batch_id')}/findings", I.ImportFindingsView.as_view()),
    path(f"{IN}/import-batches/{U('import_batch_id')}/staging-rows", I.StagingRowsView.as_view()),
    path(f"{IN}/import-batches/{U('import_batch_id')}/raw-cells", I.RawCellsView.as_view()),
    path(f"{IN}/import-batches/{U('import_batch_id')}/reject", I.RejectImportBatchView.as_view()),
    # Rahkaran snapshots (stale banner)
    path(f"{WH}/source-snapshots", I.SourceSnapshotsView.as_view()),
    path(f"{WH}/source-snapshots/{U('source_snapshot_id')}", I.SourceSnapshotView.as_view()),
    path(f"{WH}/source-snapshots/{U('source_snapshot_id')}/lines", I.SourceSnapshotLinesView.as_view()),
    path(f"{WH}/source-snapshots/{U('source_snapshot_id')}/account", I.AccountSourceSnapshotView.as_view()),
    path(f"{WH}/source-snapshots/{U('source_snapshot_id')}/reject", I.RejectSourceSnapshotView.as_view()),
    # page 44: reconciliation
    path(f"{IN}/reconciliations", I.ReconciliationsView.as_view()),
    path(f"{IN}/reconciliations/{U('reconciliation_id')}", I.ReconciliationView.as_view()),
    path(f"{IN}/reconciliations/{U('reconciliation_id')}/findings", I.ReconciliationFindingsView.as_view()),
    path(
        f"{IN}/reconciliation-findings/{U('reconciliation_finding_id')}/decide", I.DecideFindingView.as_view()
    ),
    path(f"{IN}/reconciliations/{U('reconciliation_id')}/sign-off", I.SignOffReconciliationView.as_view()),
    # page 49: stock
    path(f"{WH}/locations", W.LocationsView.as_view()),
    path(f"{WH}/lots", W.LotsView.as_view()),
    path(f"{WH}/lots/{U('material_lot_id')}", W.LotView.as_view()),
    path(f"{WH}/lots/{U('material_lot_id')}/ledger", W.LotLedgerView.as_view()),
    path(f"{WH}/ledger", W.StockLedgerView.as_view()),
    path(f"{WH}/availability", W.AvailabilityView.as_view()),
    path(f"{WH}/receipts", W.ReceiptsView.as_view()),
    path(f"{WH}/moves", W.MovesView.as_view()),
    path(f"{WH}/returns", W.ReturnsView.as_view()),
    path(f"{WH}/opening-balances", W.OpeningBalancesView.as_view()),
    path(f"{WH}/cycle-counts", W.CycleCountsView.as_view()),
    path(f"{WH}/cycle-counts/{U('cycle_count_id')}", W.CycleCountView.as_view()),
    path(f"{WH}/cycle-counts/{U('cycle_count_id')}/lines", W.CountLinesView.as_view()),
    path(f"{WH}/cycle-counts/{U('cycle_count_id')}/submit", W.SubmitCycleCountView.as_view()),
    path(f"{WH}/cycle-counts/{U('cycle_count_id')}/approve", W.ApproveCycleCountView.as_view()),
    path(f"{WH}/cycle-counts/{U('cycle_count_id')}/reject", W.RejectCycleCountView.as_view()),
    # page 24 (PHASE_06 part): QA holds and grade
    path(f"{QA}/material-holds", R.HoldsView.as_view()),
    path(f"{QA}/material-holds/{U('quality_hold_id')}", R.HoldView.as_view()),
    path(f"{QA}/material-holds/{U('quality_hold_id')}/release", R.ReleaseHoldView.as_view()),
    path(f"{QA}/material-lots/{U('material_lot_id')}/grade", R.LotGradeView.as_view()),
    # page 18: separation, reservation, issue
    path(f"{WH}/separations", R.SeparationsView.as_view()),
    path(f"{WH}/separations/{U('separation_id')}", R.SeparationView.as_view()),
    path(f"{WH}/separations/{U('separation_id')}/reserve", R.ReserveSeparationView.as_view()),
    path(f"{WH}/separations/{U('separation_id')}/issue", R.IssueSeparationView.as_view()),
    path(f"{WH}/separations/{U('separation_id')}/cancel", R.CancelSeparationView.as_view()),
    path(f"{WH}/reservations", R.ReservationsView.as_view()),
    path(f"{WH}/reservations/{U('reservation_id')}", R.ReservationView.as_view()),
    path(f"{WH}/reservations/{U('reservation_id')}/release", R.ReleaseReservationView.as_view()),
    # page 19: GAP
    path(f"{WH}/gaps", R.GapsView.as_view()),
    path(f"{WH}/gaps/{U('gap_case_id')}", R.GapView.as_view()),
    path(f"{WH}/gaps/{U('gap_case_id')}/refer", R.ReferGapView.as_view()),
    path(f"{WH}/gaps/{U('gap_case_id')}/receipt-candidates", R.GapReceiptCandidatesView.as_view()),
    path(f"{WH}/gaps/{U('gap_case_id')}/allocate-receipt", R.AllocateGapReceiptView.as_view()),
    path(f"{WH}/gaps/{U('gap_case_id')}/close", R.CloseGapView.as_view()),
    path(f"{WH}/gaps/{U('gap_case_id')}/cancel", R.CancelGapView.as_view()),
    # 06.6: warehouse input freshness (incl. the Rahkaran queue) and the input-need queue
    path(f"{WH}/input-freshness", X.WarehouseInputFreshnessView.as_view()),
    path(f"{WH}/input-needs", X.WarehouseInputNeedsView.as_view()),
    path(f"{WH}/input-needs/{U('input_need_id')}", X.WarehouseInputNeedView.as_view()),
    path(f"{WH}/input-needs/{U('input_need_id')}/resolve", X.ResolveWarehouseInputNeedView.as_view()),
    # page 20: one requirement run (read; the list and the start stay PLANNED)
    path(f"{SU}/requirement-runs/{U('requirement_run_id')}", R.RequirementRunView.as_view()),
]
