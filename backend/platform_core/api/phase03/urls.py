"""PHASE_03 routes (openapi-draft 0.10.0-draft, step 03.4). Every path is in the contract (route parity)."""

from __future__ import annotations

from django.urls import URLPattern, path

from . import eng_views as E
from . import flow_views as W

U = "<uuid:{}>".format
ENG = "engineering"

urlpatterns: list[URLPattern] = [
    # page 7: DXF artifacts, extraction runs, candidates
    path(f"{ENG}/dxf-artifacts", E.DxfArtifactsView.as_view()),
    path(f"{ENG}/dxf-artifacts/counts", E.DxfCountsView.as_view()),
    path(f"{ENG}/dxf-artifacts/{U('dxf_artifact_id')}", E.DxfArtifactView.as_view()),
    path(f"{ENG}/dxf-artifacts/{U('dxf_artifact_id')}/approve-current", E.ApproveDxfArtifactView.as_view()),
    path(f"{ENG}/dxf-artifacts/{U('dxf_artifact_id')}/reject", E.RejectDxfArtifactView.as_view()),
    path(f"{ENG}/dxf-artifacts/{U('dxf_artifact_id')}/extraction-runs", E.ExtractionRunsView.as_view()),
    path(f"{ENG}/extraction-runs/{U('extraction_run_id')}", E.ExtractionRunView.as_view()),
    path(f"{ENG}/extraction-runs/{U('extraction_run_id')}/retry", E.RetryExtractionRunView.as_view()),
    path(f"{ENG}/die-candidates", E.DieCandidatesView.as_view()),
    path(f"{ENG}/die-candidates/{U('die_candidate_id')}", E.DieCandidateView.as_view()),
    path(f"{ENG}/die-candidates/{U('die_candidate_id')}/similar-dies", E.SimilarDiesView.as_view()),
    path(f"{ENG}/die-candidates/{U('die_candidate_id')}/triage", E.TriageDieCandidateView.as_view()),
    path(f"{ENG}/die-candidates/{U('die_candidate_id')}/register", E.RegisterDieCandidateView.as_view()),
    # page 8: tracker evidence and links (DEC-007 C)
    path(f"{ENG}/die-tracker-entries", E.DieTrackerEntriesView.as_view()),
    path(f"{ENG}/die-tracker-entries/{U('tracker_entry_id')}", E.DieTrackerEntryView.as_view()),
    path(f"{ENG}/die-tracker-entries/{U('tracker_entry_id')}/links", E.DieTrackerLinksView.as_view()),
    path(
        f"{ENG}/die-tracker-entries/{U('tracker_entry_id')}/link-suggestions",
        E.DieTrackerLinkSuggestionsView.as_view(),
    ),
    path(f"{ENG}/die-tracker-links/{U('tracker_link_id')}/decide", E.DecideDieTrackerLinkView.as_view()),
    # pages 8, 9: dies, revisions, compatibility, codes (DEC-008)
    path(f"{ENG}/dies", E.DiesView.as_view()),
    path(f"{ENG}/dies/counts", E.DieCountsView.as_view()),
    path(f"{ENG}/dies/{U('die_id')}", E.DieView.as_view()),
    path(f"{ENG}/dies/{U('die_id')}/revisions", E.DieRevisionsView.as_view()),
    path(f"{ENG}/dies/{U('die_id')}/compatibilities", E.DieCompatibilitiesView.as_view()),
    path(f"{ENG}/dies/{U('die_id')}/die-codes", E.ReserveDieCodeView.as_view()),
    path(f"{ENG}/die-revisions/{U('die_revision_id')}/submit", E.SubmitDieRevisionView.as_view()),
    path(f"{ENG}/die-revisions/{U('die_revision_id')}/approve", E.ApproveDieRevisionView.as_view()),
    path(f"{ENG}/die-revisions/{U('die_revision_id')}/reject", E.RejectDieRevisionView.as_view()),
    path(
        f"{ENG}/die-compatibilities/{U('die_compatibility_id')}/approve",
        E.ApproveDieCompatibilityView.as_view(),
    ),
    path(
        f"{ENG}/die-compatibilities/{U('die_compatibility_id')}/reject",
        E.RejectDieCompatibilityView.as_view(),
    ),
    path(
        f"{ENG}/die-compatibilities/{U('die_compatibility_id')}/withdraw",
        E.WithdrawDieCompatibilityView.as_view(),
    ),
    path(f"{ENG}/die-codes", E.DieCodesView.as_view()),
    path(f"{ENG}/die-codes/validate", E.ValidateDieCodeView.as_view()),
    path(f"{ENG}/die-codes/{U('die_code_id')}", E.DieCodeView.as_view()),
    path(f"{ENG}/die-codes/{U('die_code_id')}/confirm", E.ConfirmDieCodeView.as_view()),
    path(f"{ENG}/die-codes/{U('die_code_id')}/cancel", E.CancelDieCodeView.as_view()),
    path(f"{ENG}/die-codes/{U('die_code_id')}/reissue", E.ReissueDieCodeView.as_view()),
    path(f"{ENG}/die-code-rules", E.DieCodeRulesView.as_view()),
    path(f"{ENG}/die-code-rules/{U('die_code_rule_id')}", E.DieCodeRuleView.as_view()),
    path(
        f"{ENG}/die-code-rules/{U('die_code_rule_id')}/golden-run", E.RecordDieCodeRuleGoldenRunView.as_view()
    ),
    path(f"{ENG}/die-code-rules/{U('die_code_rule_id')}/activate", E.ActivateDieCodeRuleView.as_view()),
    # pages 11, 12: cliches, artwork (C-88), conflicts (DEC-009)
    path(f"{ENG}/cliches", E.ClichesView.as_view()),
    path(f"{ENG}/cliches/counts", E.ClicheCountsView.as_view()),
    path(f"{ENG}/cliches/{U('cliche_id')}", E.ClicheView.as_view()),
    path(f"{ENG}/cliches/{U('cliche_id')}/revisions", E.ClicheRevisionsView.as_view()),
    path(f"{ENG}/cliche-revisions/{U('cliche_revision_id')}/submit", E.SubmitClicheRevisionView.as_view()),
    path(
        f"{ENG}/cliche-revisions/{U('cliche_revision_id')}/engineering-approve",
        E.ApproveClicheRevisionView.as_view(),
    ),
    path(f"{ENG}/cliche-revisions/{U('cliche_revision_id')}/reject", E.RejectClicheRevisionView.as_view()),
    path(
        f"{ENG}/cliche-revisions/{U('cliche_revision_id')}/customer-approval",
        E.ClicheArtworkDecisionView.as_view(),
    ),
    path(f"{ENG}/cliche-conflicts", E.ClicheConflictsView.as_view()),
    path(f"{ENG}/cliche-conflicts/{U('cliche_conflict_id')}", E.ClicheConflictView.as_view()),
    path(f"{ENG}/cliche-conflicts/{U('cliche_conflict_id')}/resolve", E.ResolveClicheConflictView.as_view()),
    # page 13: jigs
    path(f"{ENG}/jigs", E.JigsView.as_view()),
    path(f"{ENG}/jigs/counts", E.JigCountsView.as_view()),
    path(f"{ENG}/jigs/{U('jig_id')}", E.JigView.as_view()),
    path(f"{ENG}/jigs/{U('jig_id')}/revisions", E.JigRevisionsView.as_view()),
    path(f"{ENG}/jig-revisions/{U('jig_revision_id')}/submit", E.SubmitJigRevisionView.as_view()),
    path(f"{ENG}/jig-revisions/{U('jig_revision_id')}/approve", E.ApproveJigRevisionView.as_view()),
    path(f"{ENG}/jig-revisions/{U('jig_revision_id')}/reject", E.RejectJigRevisionView.as_view()),
    # page 14: skiving
    path(f"{ENG}/skiving-plans", E.SkivingPlansView.as_view()),
    path(f"{ENG}/skiving-plans/{U('skiving_plan_id')}", E.SkivingPlanView.as_view()),
    path(f"{ENG}/skiving-plans/{U('skiving_plan_id')}/revisions", E.SkivingRevisionsView.as_view()),
    path(f"{ENG}/skiving-revisions/{U('skiving_revision_id')}/submit", E.SubmitSkivingRevisionView.as_view()),
    path(
        f"{ENG}/skiving-revisions/{U('skiving_revision_id')}/approve", E.ApproveSkivingRevisionView.as_view()
    ),
    path(f"{ENG}/skiving-revisions/{U('skiving_revision_id')}/reject", E.RejectSkivingRevisionView.as_view()),
    # engineering change requests
    path(f"{ENG}/change-requests", W.EngineeringChangesView.as_view()),
    path(f"{ENG}/change-requests/{U('engineering_change_id')}", W.EngineeringChangeView.as_view()),
    path(
        f"{ENG}/change-requests/{U('engineering_change_id')}/submit", W.SubmitEngineeringChangeView.as_view()
    ),
    path(
        f"{ENG}/change-requests/{U('engineering_change_id')}/withdraw",
        W.WithdrawEngineeringChangeView.as_view(),
    ),
    path(
        f"{ENG}/change-requests/{U('engineering_change_id')}/decide", W.DecideEngineeringChangeView.as_view()
    ),
    # page 17: technical packages
    path(f"{ENG}/technical-packages", W.TechnicalPackagesView.as_view()),
    path(f"{ENG}/technical-packages/{U('technical_package_id')}", W.TechnicalPackageView.as_view()),
    path(f"{ENG}/technical-packages/{U('technical_package_id')}/items", W.PackageItemsView.as_view()),
    path(
        f"{ENG}/technical-packages/{U('technical_package_id')}/items/{U('package_item_id')}/remove",
        W.RemovePackageItemView.as_view(),
    ),
    path(
        f"{ENG}/technical-packages/{U('technical_package_id')}/compatibility-check",
        W.CheckTechnicalPackageView.as_view(),
    ),
    path(
        f"{ENG}/technical-packages/{U('technical_package_id')}/submit", W.SubmitTechnicalPackageView.as_view()
    ),
    path(
        f"{ENG}/technical-packages/{U('technical_package_id')}/approve",
        W.ApproveTechnicalPackageView.as_view(),
    ),
    path(
        f"{ENG}/technical-packages/{U('technical_package_id')}/reject", W.RejectTechnicalPackageView.as_view()
    ),
    path(
        f"{ENG}/technical-packages/{U('technical_package_id')}/release",
        W.ReleaseTechnicalPackageView.as_view(),
    ),
    # page 10: fabrication (engineering stages 1, 2, 6), supply (3, 4), toolroom (5)
    path(f"{ENG}/tool-fabrication-requests", W.CreateToolFabricationRequestView.as_view()),
    path(
        f"{ENG}/tool-fabrication-requests/{U('fabrication_request_id')}/approve",
        W.ApproveToolFabricationRequestView.as_view(),
    ),
    path(
        f"{ENG}/tool-fabrication-requests/{U('fabrication_request_id')}/cancel",
        W.CancelToolFabricationRequestView.as_view(),
    ),
    path(
        f"{ENG}/tool-fabrication-requests/{U('fabrication_request_id')}/confirm-fit",
        W.ConfirmToolFitView.as_view(),
    ),
    path("supply/tool-fabrication-requests", W.ToolFabricationRequestsView.as_view()),
    path("supply/tool-fabrication-requests/counts", W.ToolFabricationCountsView.as_view()),
    path(
        f"supply/tool-fabrication-requests/{U('fabrication_request_id')}",
        W.ToolFabricationRequestView.as_view(),
    ),
    path(
        f"supply/tool-fabrication-requests/{U('fabrication_request_id')}/accept",
        W.AcceptToolFabricationRequestView.as_view(),
    ),
    path(
        f"supply/tool-fabrication-requests/{U('fabrication_request_id')}/start",
        W.StartToolFabricationView.as_view(),
    ),
    path(
        f"supply/tool-fabrication-requests/{U('fabrication_request_id')}/follow-ups",
        W.FabricationFollowUpsView.as_view(),
    ),
    path(
        f"supply/tool-fabrication-requests/{U('fabrication_request_id')}/supplier-promises",
        W.SupplierPromisesView.as_view(),
    ),
    path(
        f"supply/tool-fabrication-requests/{U('fabrication_request_id')}/announce-ready",
        W.AnnounceFabricationReadyView.as_view(),
    ),
    path("toolroom/locations", W.ToolroomLocationsView.as_view()),
    path("toolroom/tool-instances", W.ToolInstancesView.as_view()),
    path(f"toolroom/tool-instances/{U('tool_instance_id')}", W.ToolInstanceView.as_view()),
    path("toolroom/tool-receipts", W.ToolReceiptsView.as_view()),
    path(f"toolroom/tool-instances/{U('tool_instance_id')}/move", W.MoveToolInstanceView.as_view()),
    path(f"toolroom/tool-instances/{U('tool_instance_id')}/inspect", W.InspectToolInstanceView.as_view()),
    path(f"{ENG}/tool-locations", W.ToolLocationsView.as_view()),
]
