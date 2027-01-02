"""PHASE_11 routes (11.4). The contract is ``docs/api/planned/phase-11.yaml``, which is not merged into
``openapi-draft.yaml``: the phase is not formally started. Every operation of that file is routed."""

from __future__ import annotations

from django.urls import URLPattern, path

from . import ai_views as A
from . import layout_views as L
from . import ops_views as O
from . import rule_views as R

U = "<uuid:{}>".format
RULE = f"admin/rules/{U('rule_id')}"
REV = f"{RULE}/revisions/{U('revision_id')}"
LAYOUT = f"admin/form-layouts/{U('layout_id')}"
LAYOUT_REV = f"{LAYOUT}/revisions/{U('revision_id')}"
FIELD = "admin/dynamic-fields/<str:field_key>"
RETIREMENT = f"{FIELD}/retirements/{U('retirement_id')}"
LETTER = f"admin/dead-letters/{U('event_id')}"
TALK = f"ai/conversations/{U('conversation_id')}"
ASK = f"ai/requests/{U('request_id')}"
TOOLS = "admin/ai/tool-permissions"
TOOL = f"{TOOLS}/{U('tool_permission_id')}"

urlpatterns: list[URLPattern] = [
    # page 47: rules
    path("admin/rules", R.RulesView.as_view()),
    path(RULE, R.RuleView.as_view()),
    path(f"{RULE}/effective", R.EffectiveRuleView.as_view()),
    path(f"{RULE}/rollback", R.RollbackRuleView.as_view()),
    path(f"{RULE}/revisions", R.RuleRevisionsView.as_view()),
    path(REV, R.RuleRevisionView.as_view()),
    path(f"{REV}/diff", R.RuleRevisionDiffView.as_view()),
    path(f"{REV}/golden-cases", R.RuleGoldenCasesView.as_view()),
    path(f"{REV}/simulations", R.RuleSimulationsView.as_view()),
    path(f"{REV}/simulate", R.SimulateRuleView.as_view()),
    path(f"{REV}/submit-review", R.SubmitRuleRevisionView.as_view()),
    path(f"{REV}/approve", R.ApproveRuleRevisionView.as_view()),
    path(f"{REV}/reject", R.RejectRuleRevisionView.as_view()),
    path(f"{REV}/publish", R.PublishRuleRevisionView.as_view()),
    path(f"admin/rule-simulations/{U('simulation_id')}", R.RuleSimulationView.as_view()),
    # page 36: monitoring and jobs
    path("admin/health/subsystems", O.SubsystemHealthView.as_view()),
    path("admin/health/history", O.HealthHistoryView.as_view()),
    path("admin/queues", O.QueuesView.as_view()),
    path("admin/queues/<str:queue_key>", O.QueueView.as_view()),
    path("admin/dead-letters", O.DeadLettersView.as_view()),
    path(f"{LETTER}/replay", O.ReplayDeadLetterView.as_view()),
    path(f"{LETTER}/discard", O.DiscardDeadLetterView.as_view()),
    path(f"admin/jobs/{U('job_id')}/retry", O.RetryJobView.as_view()),
    path(f"admin/jobs/{U('job_id')}/request-force-cancel", O.RequestJobForceCancelView.as_view()),
    # page 42: fields and layouts
    path(f"{FIELD}/options", L.DynamicFieldOptionsView.as_view()),
    path(f"{FIELD}/publish", L.PublishDynamicFieldView.as_view()),
    path(f"{FIELD}/retire", L.RetireDynamicFieldView.as_view()),
    path(f"{FIELD}/retirements", L.DynamicFieldRetirementsView.as_view()),
    path(f"{RETIREMENT}/approve", L.ApproveRetirementView.as_view()),
    path(f"{RETIREMENT}/reject", L.RejectRetirementView.as_view()),
    path(f"{RETIREMENT}/withdraw", L.WithdrawRetirementView.as_view()),
    path("admin/form-layouts", L.FormLayoutsView.as_view()),
    path(LAYOUT, L.FormLayoutView.as_view()),
    path(f"{LAYOUT}/fields", L.FormLayoutFieldsView.as_view()),
    path(f"{LAYOUT}/rollback", L.RollbackFormLayoutView.as_view()),
    path(f"{LAYOUT}/revisions", L.FormLayoutRevisionsView.as_view()),
    path(LAYOUT_REV, L.FormLayoutRevisionView.as_view()),
    path(f"{LAYOUT_REV}/diff", L.FormLayoutRevisionDiffView.as_view()),
    path(f"{LAYOUT_REV}/validation", L.FormLayoutValidationView.as_view()),
    path(f"{LAYOUT_REV}/preview", L.PreviewFormLayoutView.as_view()),
    path(f"{LAYOUT_REV}/submit-review", L.SubmitFormLayoutRevisionView.as_view()),
    path(f"{LAYOUT_REV}/approve", L.ApproveFormLayoutRevisionView.as_view()),
    path(f"{LAYOUT_REV}/reject", L.RejectFormLayoutRevisionView.as_view()),
    path(f"{LAYOUT_REV}/publish", L.PublishFormLayoutRevisionView.as_view()),
    path("form-layouts/effective", L.EffectiveFormLayoutView.as_view()),
    path(f"dynamic-field-values/<str:entity_scope>/{U('entity_id')}", L.DynamicFieldValuesView.as_view()),
    # page 45: the assistant, its user
    path("ai/conversations", A.ConversationsView.as_view()),
    path(TALK, A.ConversationView.as_view()),
    path(f"{TALK}/archive", A.ArchiveConversationView.as_view()),
    path(f"{TALK}/requests", A.QuestionsView.as_view()),
    path(ASK, A.QuestionView.as_view()),
    path(f"{ASK}/confirm-send", A.ConfirmQuestionView.as_view()),
    path(f"{ASK}/trace", A.TraceView.as_view()),
    path(f"{ASK}/cancel", A.CancelQuestionView.as_view()),
    path(f"{ASK}/action-proposals", A.CreateNoteView.as_view()),
    path("ai/tools", A.MyToolsView.as_view()),
    path("ai/limits", A.MyLimitsView.as_view()),
    path("ai/action-proposals", A.NotesView.as_view()),
    path(f"ai/action-proposals/{U('proposal_id')}/dismiss", A.DismissNoteView.as_view()),
    # page 45: administration
    path("admin/ai/gateway", A.GatewayView.as_view()),
    path("admin/ai/gateway/enable", A.EnableGatewayView.as_view()),
    path("admin/ai/gateway/disable", A.DisableGatewayView.as_view()),
    path("admin/ai/tools", A.ToolCatalogueView.as_view()),
    path(TOOLS, A.ToolPermissionsView.as_view()),
    path(TOOL, A.ToolPermissionView.as_view()),
    path(f"{TOOL}/approve", A.ApproveToolPermissionView.as_view()),
    path(f"{TOOL}/reject", A.RejectToolPermissionView.as_view()),
    path(f"{TOOL}/revoke", A.RevokeToolPermissionView.as_view()),
    path("admin/ai/budget", A.BudgetView.as_view()),
    path("admin/ai/usage", A.UsageView.as_view()),
    path("admin/ai/requests", A.RequestAuditView.as_view()),
]
