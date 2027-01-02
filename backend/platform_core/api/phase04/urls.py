"""PHASE_04 routes (openapi-draft 0.12.0-draft, step 04.4). Every path is in the contract (route parity)."""

from __future__ import annotations

from django.urls import URLPattern, path

from . import bom_views as B
from . import material_views as M
from . import opc_views as O
from . import sheet_views as P
from . import time_views as T

U = "<uuid:{}>".format
MAT = "materials"
ENG = "engineering"

urlpatterns: list[URLPattern] = [
    # materials (C-127: read-only master, suggestions never applied)
    path(f"{MAT}/items", M.MaterialsView.as_view()),
    path(f"{MAT}/items/match", M.MaterialMatchView.as_view()),
    path(f"{MAT}/items/{U('material_id')}", M.MaterialView.as_view()),
    path(f"{MAT}/aliases", M.MaterialAliasesView.as_view()),
    path(f"{MAT}/aliases/{U('material_alias_id')}/approve", M.ApproveMaterialAliasView.as_view()),
    path(f"{MAT}/aliases/{U('material_alias_id')}/reject", M.RejectMaterialAliasView.as_view()),
    path(f"{MAT}/uoms", M.MaterialUomsView.as_view()),
    path(f"{MAT}/uom-conversions", M.UomConversionsView.as_view()),
    path(f"{MAT}/uom-conversions/{U('uom_conversion_id')}/approve", M.ApproveUomConversionView.as_view()),
    # BOM reference lists (DEC-031 (a))
    path(f"{ENG}/material-roles", M.MaterialRolesView.as_view()),
    path(f"{ENG}/material-roles/<str:material_role_code>", M.MaterialRoleView.as_view()),
    path(f"{ENG}/bom-attributes", M.BomAttributesView.as_view()),
    path(f"{ENG}/bom-attributes/{U('bom_attribute_id')}", M.BomAttributeView.as_view()),
    # page 15: BOM
    path(f"{ENG}/boms", B.BomRevisionsView.as_view()),
    path(f"{ENG}/boms/{U('bom_revision_id')}", B.BomRevisionView.as_view()),
    path(f"{ENG}/boms/{U('bom_revision_id')}/nodes", B.BomNodesView.as_view()),
    path(f"{ENG}/bom-nodes/{U('bom_node_id')}", B.BomNodeView.as_view()),
    path(f"{ENG}/bom-nodes/{U('bom_node_id')}/remove", B.RemoveBomNodeView.as_view()),
    path(f"{ENG}/boms/{U('bom_revision_id')}/lines", B.BomLinesView.as_view()),
    path(f"{ENG}/bom-lines/{U('bom_line_id')}", B.BomLineView.as_view()),
    path(f"{ENG}/bom-lines/{U('bom_line_id')}/remove", B.RemoveBomLineView.as_view()),
    path(f"{ENG}/boms/{U('bom_revision_id')}/line-order", B.ReorderBomLinesView.as_view()),
    path(f"{ENG}/boms/{U('bom_revision_id')}/validate", B.ValidateBomRevisionView.as_view()),
    path(f"{ENG}/boms/{U('bom_revision_id')}/submit", B.SubmitBomRevisionView.as_view()),
    path(f"{ENG}/boms/{U('bom_revision_id')}/approve", B.ApproveBomRevisionView.as_view()),
    path(f"{ENG}/boms/{U('bom_revision_id')}/reject", B.RejectBomRevisionView.as_view()),
    path(f"{ENG}/boms/{U('bom_revision_id')}/aggregate", B.BomAggregateView.as_view()),
    path(f"{ENG}/boms/{U('bom_revision_id')}/comparison", B.BomComparisonView.as_view()),
    path(f"{ENG}/boms/{U('bom_revision_id')}/dxf-reconciliation", B.BomDxfReconciliationView.as_view()),
    path(f"{ENG}/bom-imports", B.BomImportsView.as_view()),
    path(f"{ENG}/bom-imports/{U('bom_import_id')}", B.BomImportView.as_view()),
    path(f"{ENG}/bom-imports/{U('bom_import_id')}/apply", B.ApplyBomImportView.as_view()),
    path(f"{ENG}/waste-rules", B.WasteRulesView.as_view()),
    path(f"{ENG}/waste-rules/{U('waste_rule_id')}", B.WasteRuleView.as_view()),
    path(f"{ENG}/waste-rules/{U('waste_rule_id')}/submit", B.SubmitWasteRuleView.as_view()),
    path(f"{ENG}/waste-rules/{U('waste_rule_id')}/approve", B.ApproveWasteRuleView.as_view()),
    # page 16: OPC (DEC-010 (a))
    path(f"{ENG}/resource-classes", O.ResourceClassesView.as_view()),
    path(f"{ENG}/resource-classes/{U('resource_class_id')}", O.ResourceClassView.as_view()),
    path(f"{ENG}/operation-templates", O.OperationTemplatesView.as_view()),
    path(f"{ENG}/operation-templates/{U('operation_template_id')}", O.OperationTemplateView.as_view()),
    path(
        f"{ENG}/operation-templates/{U('operation_template_id')}/approve",
        O.ApproveOperationTemplateView.as_view(),
    ),
    path(f"{ENG}/opc", O.OpcRevisionsView.as_view()),
    path(f"{ENG}/opc/{U('opc_revision_id')}", O.OpcRevisionView.as_view()),
    path(f"{ENG}/opc/{U('opc_revision_id')}/operations", O.OpcOperationsView.as_view()),
    path(f"{ENG}/opc-operations/{U('opc_operation_id')}", O.OpcOperationView.as_view()),
    path(f"{ENG}/opc-operations/{U('opc_operation_id')}/remove", O.RemoveOpcOperationView.as_view()),
    path(f"{ENG}/opc/{U('opc_revision_id')}/dependencies", O.OpcDependenciesView.as_view()),
    path(f"{ENG}/opc-dependencies/{U('opc_dependency_id')}/remove", O.RemoveOpcDependencyView.as_view()),
    path(
        f"{ENG}/opc-operations/{U('opc_operation_id')}/resource-requirements",
        O.OperationResourceRequirementsView.as_view(),
    ),
    path(
        f"{ENG}/opc-resource-requirements/{U('resource_requirement_id')}/remove",
        O.RemoveOperationResourceRequirementView.as_view(),
    ),
    path(f"{ENG}/opc/{U('opc_revision_id')}/validate", O.ValidateOpcGraphView.as_view()),
    path(f"{ENG}/opc/{U('opc_revision_id')}/submit", O.SubmitOpcRevisionView.as_view()),
    path(f"{ENG}/opc/{U('opc_revision_id')}/approve", O.ApproveOpcRevisionView.as_view()),
    path(f"{ENG}/opc/{U('opc_revision_id')}/reject", O.RejectOpcRevisionView.as_view()),
    # pages 17 / 18: time study, standards, policy (DEC-011 (a), DEC-080)
    path(f"{ENG}/time-studies", T.TimeStudiesView.as_view()),
    path(f"{ENG}/time-studies/{U('time_study_id')}", T.TimeStudyView.as_view()),
    path(f"{ENG}/time-studies/{U('time_study_id')}/start", T.StartTimeStudyView.as_view()),
    path(f"{ENG}/time-studies/{U('time_study_id')}/close", T.CloseTimeStudyView.as_view()),
    path(f"{ENG}/time-studies/{U('time_study_id')}/cancel", T.CancelTimeStudyView.as_view()),
    path(f"{ENG}/time-studies/{U('time_study_id')}/observations", T.TimeObservationsView.as_view()),
    path(
        f"{ENG}/time-observations/{U('time_observation_id')}/corrections",
        T.TimeObservationCorrectionsView.as_view(),
    ),
    path(
        f"{ENG}/time-observations/{U('time_observation_id')}/anomaly",
        T.FlagTimeObservationAnomalyView.as_view(),
    ),
    path(
        f"{ENG}/time-observations/{U('time_observation_id')}/exclusion-decision",
        T.DecideObservationExclusionView.as_view(),
    ),
    path(f"{ENG}/time-studies/{U('time_study_id')}/evaluation", T.EvaluateTimeStudyView.as_view()),
    path(f"{ENG}/time-standards", T.TimeStandardsView.as_view()),
    path(f"{ENG}/time-standards/{U('time_standard_id')}", T.TimeStandardView.as_view()),
    path(f"{ENG}/time-standards/{U('time_standard_id')}/submit", T.SubmitTimeStandardView.as_view()),
    path(f"{ENG}/time-standards/{U('time_standard_id')}/approve", T.ApproveTimeStandardView.as_view()),
    path(f"{ENG}/time-standards/{U('time_standard_id')}/reject", T.RejectTimeStandardView.as_view()),
    path(f"{ENG}/time-standards/{U('time_standard_id')}/publish", T.PublishTimeStandardView.as_view()),
    path(
        f"{ENG}/time-standards/{U('time_standard_id')}/revalidation", T.RevalidateTimeStandardView.as_view()
    ),
    path(f"{ENG}/time-standard-resolution", T.TimeStandardResolutionView.as_view()),
    # DEC-011 item 6: style time groups (matrix v6.4, migration 0064)
    path(f"{ENG}/style-time-groups", T.StyleTimeGroupsView.as_view()),
    path(f"{ENG}/style-time-group-styles", T.StyleTimeGroupStyleOptionsView.as_view()),
    path(f"{ENG}/style-time-groups/{U('style_time_group_id')}", T.StyleTimeGroupView.as_view()),
    path(f"{ENG}/style-time-groups/{U('style_time_group_id')}/submit", T.SubmitStyleTimeGroupView.as_view()),
    path(
        f"{ENG}/style-time-groups/{U('style_time_group_id')}/approve", T.ApproveStyleTimeGroupView.as_view()
    ),
    path(f"{ENG}/style-time-groups/{U('style_time_group_id')}/reject", T.RejectStyleTimeGroupView.as_view()),
    path(f"{ENG}/time-policies", T.TimePoliciesView.as_view()),
    path(f"{ENG}/time-policies/{U('time_policy_id')}/submit", T.SubmitTimePolicyView.as_view()),
    path(f"{ENG}/time-policies/{U('time_policy_id')}/approve", T.ApproveTimePolicyView.as_view()),
    # production sheets (DEC-079 (a))
    path(f"{ENG}/production-sheets", P.ProductionSheetsView.as_view()),
    path(f"{ENG}/production-sheets/preview", P.PreviewProductionSheetView.as_view()),
    path(f"{ENG}/production-sheets/{U('production_sheet_id')}", P.ProductionSheetView.as_view()),
    path(
        f"{ENG}/production-sheets/{U('production_sheet_id')}/cut-list", P.ProductionSheetCutListView.as_view()
    ),
    path(f"{ENG}/production-sheets/{U('production_sheet_id')}/pdf", P.ProductionSheetPdfView.as_view()),
]
