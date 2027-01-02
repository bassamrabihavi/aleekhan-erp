"""PHASE_10 routes (step 10.4): every path of ``docs/api/phase10-planned.yaml`` except
``/hr/performance-summary``, which waits for the credited minutes of PHASE_07 (tested)."""

from __future__ import annotations

from django.urls import URLPattern, path

from . import cost_views as C
from . import hr_views as H
from . import metric_views as M

U = "<uuid:{}>".format
CO, HR, AN = "costing", "hr", "analytics"

urlpatterns: list[URLPattern] = [
    path(f"{CO}/rate-cards", C.RateCardsView.as_view()),
    path(f"{CO}/rate-cards/{U('card_id')}/revisions", C.RateRevisionsView.as_view()),
    path(f"{CO}/rate-revisions/{U('revision_id')}/decide", C.DecideRateView.as_view()),
    path(f"{CO}/skill-groups", C.CostSkillGroupsView.as_view()),
    path(f"{CO}/labour-rate-runs", C.LabourRateRunListView.as_view()),
    path(f"{CO}/material-prices", C.MaterialPricesView.as_view()),
    path(f"{CO}/material-prices/{U('price_id')}/decide", C.DecideMaterialPriceView.as_view()),
    path(f"{CO}/estimates", C.EstimatesView.as_view()),
    path(f"{CO}/estimate-bases", C.EstimateBasesView.as_view()),
    path(f"{CO}/estimates/{U('estimate_id')}", C.EstimateView.as_view()),
    path(f"{CO}/estimates/{U('estimate_id')}/review", C.ReviewEstimateView.as_view()),
    path(f"{CO}/quotes", C.QuotesView.as_view()),
    path(f"{CO}/quotes/{U('quote_id')}", C.QuoteView.as_view()),
    path(f"{CO}/quotes/{U('quote_id')}/revisions", C.QuoteRevisionsView.as_view()),
    path(f"{CO}/quote-revisions/{U('quote_revision_id')}/review", C.ReviewQuoteRevisionView.as_view()),
    path(f"{CO}/quote-revisions/{U('quote_revision_id')}/issue", C.IssueQuoteRevisionView.as_view()),
    path(f"{CO}/quote-revisions/{U('quote_revision_id')}/withdraw", C.WithdrawQuoteRevisionView.as_view()),
    path(f"{HR}/members", H.MembersView.as_view()),
    path(f"{HR}/skill-groups", H.SkillGroupsView.as_view()),
    path(f"{HR}/skill-assessments", H.SkillAssessmentsView.as_view()),
    path(f"{HR}/skill-assessments/{U('assessment_id')}/decide", H.DecideSkillAssessmentView.as_view()),
    path(f"{HR}/certificates", H.CertificatesView.as_view()),
    path(f"{HR}/certificates/{U('certificate_id')}/revoke", H.RevokeCertificateView.as_view()),
    path(f"{HR}/training-records", H.TrainingRecordsView.as_view()),
    path(f"{HR}/training-records/{U('training_id')}/complete", H.CompleteTrainingRecordView.as_view()),
    path(f"{HR}/labour-rate-runs", H.LabourRateRunsView.as_view()),
    path(f"{HR}/members/{U('member_id')}/pay/view", H.MemberPayView.as_view()),
    path(f"{HR}/pay-change-requests", H.PayChangeRequestsView.as_view()),
    path(f"{HR}/pay-change-requests/{U('pay_request_id')}/view", H.PayChangeRequestView.as_view()),
    path(f"{HR}/pay-change-requests/{U('pay_request_id')}/submit", H.SubmitPayChangeRequestView.as_view()),
    path(
        f"{HR}/pay-change-requests/{U('pay_request_id')}/withdraw", H.WithdrawPayChangeRequestView.as_view()
    ),
    path(f"{HR}/pay-change-requests/{U('pay_request_id')}/decide", H.DecidePayChangeRequestView.as_view()),
    path(f"{HR}/pay-change-requests/{U('pay_request_id')}/cancel", H.CancelPayChangeRequestView.as_view()),
    path(
        f"{HR}/pay-change-requests/{U('pay_request_id')}/cancellation/decide",
        H.DecidePayChangeCancellationView.as_view(),
    ),
    path(f"{AN}/metrics", M.MetricsView.as_view()),
    path(f"{AN}/metric-revisions/{U('metric_revision_id')}/decide", M.DecideMetricView.as_view()),
    path(f"{AN}/metric-revisions/{U('metric_revision_id')}/publish", M.PublishMetricView.as_view()),
    path(f"{AN}/metric-revisions/{U('metric_revision_id')}/retire", M.RetireMetricView.as_view()),
    path(f"{AN}/query", M.MetricQueryView.as_view()),
    path(f"{AN}/snapshots/{U('snapshot_id')}/lineage", M.MetricLineageView.as_view()),
]
