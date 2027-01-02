"""PHASE_08 routes (``docs/api/planned/phase-08.yaml``, step 08.4, WORK-AHEAD): the 113 operations that have a
service in the engine. Their paths carry ``x-aleekhan-status: implemented-work-ahead``; every
other path of that file stays planned and is not routed."""

from __future__ import annotations

from django.urls import URLPattern, path

from . import case_views as C
from . import inspection_views as I
from . import release_views as R
from . import standard_views as V

U = "<uuid:{}>".format
GRADE, SPEC, SPEC_REV = U("grade_id"), U("quality_spec_id"), U("quality_spec_revision_id")
PLAN, PLAN_REV, DEFECT = U("sample_plan_id"), U("sample_plan_revision_id"), U("defect_id")
NCR, ACTION, PERMIT = U("ncr_id"), U("capa_action_id"), U("deviation_permit_id")
FILE = U("document_revision_id")
INSPECTION, RECORD = U("inspection_id"), U("release_record_id")
HOLD, BLOCKED = U("product_hold_id"), U("blocked_goods_disposition_id")

urlpatterns: list[URLPattern] = [
    path("quality/grades", V.GradesView.as_view()),
    path(f"quality/grades/{GRADE}/approve", V.ApproveGradeView.as_view()),
    path(f"quality/grades/{GRADE}/retire", V.RetireGradeView.as_view()),
    path("quality/specs", V.SpecsView.as_view()),
    path(f"quality/specs/{SPEC}", V.SpecView.as_view()),
    path(f"quality/specs/{SPEC}/revisions", V.SpecRevisionsView.as_view()),
    path(f"quality/spec-revisions/{SPEC_REV}", V.SpecRevisionView.as_view()),
    path(f"quality/spec-revisions/{SPEC_REV}/submit", V.SubmitSpecRevisionView.as_view()),
    path(f"quality/spec-revisions/{SPEC_REV}/approve", V.ApproveSpecRevisionView.as_view()),
    path(f"quality/spec-revisions/{SPEC_REV}/reject", V.RejectSpecRevisionView.as_view()),
    path(f"quality/spec-revisions/{SPEC_REV}/retire", V.RetireSpecRevisionView.as_view()),
    path("quality/sample-plans", V.SamplePlansView.as_view()),
    path(f"quality/sample-plans/{PLAN}/revisions", V.SamplePlanRevisionsView.as_view()),
    path(f"quality/sample-plan-revisions/{PLAN_REV}", V.SamplePlanRevisionView.as_view()),
    path(f"quality/sample-plan-revisions/{PLAN_REV}/submit", V.SubmitSamplePlanRevisionView.as_view()),
    path(f"quality/sample-plan-revisions/{PLAN_REV}/approve", V.ApproveSamplePlanRevisionView.as_view()),
    path(f"quality/sample-plan-revisions/{PLAN_REV}/reject", V.RejectSamplePlanRevisionView.as_view()),
    path("quality/defects", V.DefectsView.as_view()),
    path(f"quality/defects/{DEFECT}", V.DefectView.as_view()),
    path(f"quality/defects/{DEFECT}/approve", V.ApproveDefectView.as_view()),
    path(f"quality/defects/{DEFECT}/retire", V.RetireDefectView.as_view()),
    path("quality/defect-reports", C.DefectReportsView.as_view()),
    path(f"quality/defect-reports/{U('defect_report_id')}/triage", C.TriageDefectReportView.as_view()),
    path("quality/ncrs", C.NcrsView.as_view()),
    path(f"quality/ncrs/{NCR}", C.NcrView.as_view()),
    path(f"quality/ncrs/{NCR}/files", C.NcrFilesView.as_view()),
    path(f"quality/ncrs/{NCR}/files/{FILE}/content", C.NcrFileContentView.as_view()),
    path(f"quality/ncrs/{NCR}/contain", C.ContainNcrView.as_view()),
    path(f"quality/ncrs/{NCR}/investigate", C.InvestigateNcrView.as_view()),
    path(f"quality/ncrs/{NCR}/approve-action", C.ApproveActionNcrView.as_view()),
    path(f"quality/ncrs/{NCR}/verify", C.VerifyNcrView.as_view()),
    path(f"quality/ncrs/{NCR}/close", C.CloseNcrView.as_view()),
    path(f"quality/ncrs/{NCR}/capa-actions", C.NcrCapaActionsView.as_view()),
    path("quality/capa-actions", C.CapaActionsView.as_view()),
    path(f"quality/capa-actions/{ACTION}", C.CapaActionView.as_view()),
    path(f"quality/capa-actions/{ACTION}/cancel", C.CancelCapaActionView.as_view()),
    path(f"quality/capa-actions/{ACTION}/cancel-approved", C.CancelApprovedCapaActionView.as_view()),
    path(f"quality/capa-actions/{ACTION}/complete", C.CompleteCapaActionView.as_view()),
    path(f"quality/capa-actions/{ACTION}/effectiveness-checks", C.CheckCapaActionView.as_view()),
    path("quality/deviation-permits", C.PermitsView.as_view()),
    path(f"quality/deviation-permits/{PERMIT}", C.PermitView.as_view()),
    path(f"quality/deviation-permits/{PERMIT}/files", C.PermitFilesView.as_view()),
    path(f"quality/deviation-permits/{PERMIT}/files/{FILE}/content", C.PermitFileContentView.as_view()),
    path(f"quality/deviation-permits/{PERMIT}/submit", C.SubmitPermitView.as_view()),
    path(f"quality/deviation-permits/{PERMIT}/approve", C.ApprovePermitView.as_view()),
    path(f"quality/deviation-permits/{PERMIT}/reject", C.RejectPermitView.as_view()),
    path(f"quality/deviation-permits/{PERMIT}/revoke", C.RevokePermitView.as_view()),
    path("quality/inspections", I.InspectionsView.as_view()),
    path("quality/incoming-inspections", I.StartIncomingInspectionView.as_view()),
    path("quality/product-inspections", I.StartProductInspectionView.as_view()),
    path("quality/return-inspections", I.StartReturnInspectionView.as_view()),
    path(f"quality/inspections/{INSPECTION}", I.InspectionView.as_view()),
    path(f"quality/inspections/{INSPECTION}/measurements", I.InspectionMeasurementsView.as_view()),
    path(f"quality/inspections/{INSPECTION}/defects", I.InspectionDefectsView.as_view()),
    path(f"quality/inspections/{INSPECTION}/attach-evidence", I.AttachInspectionEvidenceView.as_view()),
    path(f"quality/inspections/{INSPECTION}/files", I.InspectionFilesView.as_view()),
    path(f"quality/inspections/{INSPECTION}/files/{FILE}/content", I.InspectionFileContentView.as_view()),
    path(f"quality/inspections/{INSPECTION}/submit", I.SubmitInspectionView.as_view()),
    path(f"quality/inspections/{INSPECTION}/cancel", I.CancelInspectionView.as_view()),
    path(f"quality/inspections/{INSPECTION}/decide-incoming", I.DecideIncomingInspectionView.as_view()),
    path(f"quality/inspections/{INSPECTION}/actual-grades", I.ActualGradesView.as_view()),
    path(f"quality/inspections/{INSPECTION}/propose-grades", I.ProposeActualGradesView.as_view()),
    path(f"quality/inspections/{INSPECTION}/disposition", R.DispositionView.as_view()),
    path(f"quality/inspections/{INSPECTION}/decide-disposition", R.DecideDispositionView.as_view()),
    path(f"quality/inspections/{INSPECTION}/decide-return", R.DecideReturnView.as_view()),
    path(f"quality/dispositions/{U('qc_disposition_id')}/reverse", R.ReverseDispositionView.as_view()),
    path(f"quality/dispositions/{U('qc_disposition_id')}/files", R.DispositionFilesView.as_view()),
    path(
        f"quality/dispositions/{U('qc_disposition_id')}/files/{FILE}/content",
        R.DispositionFileContentView.as_view(),
    ),
    path("quality/qc-submissions", R.SubmissionsView.as_view()),
    path("quality/release-records", R.ReleaseRecordsView.as_view()),
    path(f"quality/release-records/{RECORD}", R.ReleaseRecordView.as_view()),
    path(f"quality/release-records/{RECORD}/files", R.ReleaseRecordFilesView.as_view()),
    path(f"quality/release-records/{RECORD}/files/{FILE}/content", R.ReleaseRecordFileContentView.as_view()),
    path(f"quality/release-records/{RECORD}/withdraw", R.WithdrawReleaseRecordView.as_view()),
    path(f"quality/release-records/{RECORD}/correct", R.CorrectReleaseRecordView.as_view()),
    path(f"quality/release-records/{RECORD}/blocked-goods-dispositions", R.RecordBlockedGoodsView.as_view()),
    path("quality/release-status", R.ReleaseStatusView.as_view()),
    path("quality/grade-allowance", R.GradeAllowanceView.as_view()),
    path("quality/product-holds", R.ProductHoldsView.as_view()),
    path(f"quality/product-holds/{HOLD}", R.ProductHoldView.as_view()),
    path(f"quality/product-holds/{HOLD}/files", R.ProductHoldFilesView.as_view()),
    path(f"quality/product-holds/{HOLD}/files/{FILE}/content", R.ProductHoldFileContentView.as_view()),
    path(f"quality/product-holds/{HOLD}/release", R.ReleaseProductHoldView.as_view()),
    path("quality/return-reinspections", R.ReturnReinspectionsView.as_view()),
    path(f"quality/return-reinspections/{U('return_reinspection_id')}", R.ReturnReinspectionView.as_view()),
    path(f"quality/blocked-goods-dispositions/{BLOCKED}", R.BlockedGoodsView.as_view()),
    path(f"quality/blocked-goods-dispositions/{BLOCKED}/end", R.EndBlockedGoodsView.as_view()),
    path(f"quality/deviation-permits/{PERMIT}/uses", R.PermitUsesView.as_view()),
]
