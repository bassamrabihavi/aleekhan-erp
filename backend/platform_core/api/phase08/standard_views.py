"""``/quality/grades``, ``/specs``, ``/spec-revisions``, ``/sample-plans``, ``/sample-plan-revisions`` and
``/defects`` (PHASE_08 / 08.4, independent part): catalogues, versioned or approved by a second person.

Closed until decided (409 ``RULE_NOT_APPROVED``): approval of a material grade, a sampling plan and a defect
code. ``/quality/effective-spec`` is not routed: which standard a running order uses is DEC-019 Q5 (open)."""

from __future__ import annotations

import uuid

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.quality.common import CatalogueStatus, DefectSeverity, SubjectKind
from platform_core.quality.models import (
    QualityDefect,
    QualityGrade,
    QualitySamplePlan,
    QualitySamplePlanRevision,
    QualitySpec,
    QualitySpecRevision,
)
from platform_core.quality.services import defects, grades, reads, sampling, standards

from ..phase01.common import query_choice, query_uuid
from . import serializers as S
from .common import NEWEST_REVISION, Phase08View, command, one, page


# ------------------------------------------------------------------------------------------- grades
class GradesView(Phase08View):
    required_action = "quality.grade.read"
    write_action = "quality.grade.manage"

    def get(self, request: Request) -> Response:
        filters = {
            "status": query_choice(request, "status", CatalogueStatus.values),
        }
        return page(self, reads.visible(self.caller(), "grade"), S.grades, filters)

    def post(self, request: Request) -> Response:
        return command(
            self,
            grades.propose_grade,
            "QualityGradeCreateRequest",
            QualityGrade,
            S.grades,
            versioned=False,
            status=201,
        )


class ApproveGradeView(Phase08View):
    required_action = "quality.grade.approve"

    def post(self, request: Request, grade_id: uuid.UUID) -> Response:
        return command(self, grades.approve_grade, "QualityNoteRequest", QualityGrade, S.grades, grade_id)


class RetireGradeView(Phase08View):
    required_action = "quality.grade.approve"

    def post(self, request: Request, grade_id: uuid.UUID) -> Response:
        return command(self, grades.retire_grade, "ReasonRequest", QualityGrade, S.grades, grade_id)


# ------------------------------------------------------------------------------------------- standards
class SpecsView(Phase08View):
    required_action = "quality.spec.read"
    write_action = "quality.spec.manage"

    def get(self, request: Request) -> Response:
        filters = {
            "customer_id": query_uuid(request, "customer_id"),
            "subject": query_choice(request, "subject", SubjectKind.values),
        }
        return page(self, reads.visible(self.caller(), "spec"), S.specs, filters)

    def post(self, request: Request) -> Response:
        return command(
            self,
            standards.create_spec,
            "QualitySpecCreateRequest",
            QualitySpec,
            S.specs,
            versioned=False,
            status=201,
        )


class SpecView(Phase08View):
    required_action = "quality.spec.read"

    def get(self, request: Request, quality_spec_id: uuid.UUID) -> Response:
        return one("spec", self, quality_spec_id, S.specs)


class SpecRevisionsView(Phase08View):
    required_action = "quality.spec.read"
    write_action = "quality.spec.manage"

    def get(self, request: Request, quality_spec_id: uuid.UUID) -> Response:
        parent = reads.get_record(self.caller(), "spec", quality_spec_id)
        found = reads.visible(self.caller(), "spec_revision")
        return page(self, found, S.spec_revisions, {"spec_id": parent.pk}, ordering=NEWEST_REVISION)

    def post(self, request: Request, quality_spec_id: uuid.UUID) -> Response:
        return command(
            self,
            standards.create_spec_revision,
            "QualitySpecRevisionCreateRequest",
            QualitySpecRevision,
            S.spec_revisions,
            quality_spec_id,
            versioned=False,
            status=201,
        )


class SpecRevisionView(Phase08View):
    required_action = "quality.spec.read"
    write_action = "quality.spec.manage"

    def get(self, request: Request, quality_spec_revision_id: uuid.UUID) -> Response:
        return one("spec_revision", self, quality_spec_revision_id, S.spec_revisions)

    def patch(self, request: Request, quality_spec_revision_id: uuid.UUID) -> Response:
        return command(
            self,
            standards.update_spec_revision,
            "QualitySpecRevisionUpdateRequest",
            QualitySpecRevision,
            S.spec_revisions,
            quality_spec_revision_id,
            edit=True,
        )


class SubmitSpecRevisionView(Phase08View):
    required_action = "quality.spec.manage"

    def post(self, request: Request, quality_spec_revision_id: uuid.UUID) -> Response:
        return command(
            self,
            standards.submit_spec_revision,
            "QualityNoteRequest",
            QualitySpecRevision,
            S.spec_revisions,
            quality_spec_revision_id,
        )


class ApproveSpecRevisionView(Phase08View):
    required_action = "quality.spec.approve"

    def post(self, request: Request, quality_spec_revision_id: uuid.UUID) -> Response:
        return command(
            self,
            standards.approve_spec_revision,
            "RevisionApproveRequest",
            QualitySpecRevision,
            S.spec_revisions,
            quality_spec_revision_id,
        )


class RejectSpecRevisionView(Phase08View):
    required_action = "quality.spec.approve"

    def post(self, request: Request, quality_spec_revision_id: uuid.UUID) -> Response:
        return command(
            self,
            standards.reject_spec_revision,
            "ReasonRequest",
            QualitySpecRevision,
            S.spec_revisions,
            quality_spec_revision_id,
        )


class RetireSpecRevisionView(Phase08View):
    required_action = "quality.spec.approve"

    def post(self, request: Request, quality_spec_revision_id: uuid.UUID) -> Response:
        return command(
            self,
            standards.retire_spec_revision,
            "QualitySpecRetireRequest",
            QualitySpecRevision,
            S.spec_revisions,
            quality_spec_revision_id,
        )


# ------------------------------------------------------------------------------------------- sampling plans
class SamplePlansView(Phase08View):
    required_action = "quality.sample_plan.read"
    write_action = "quality.sample_plan.manage"

    def get(self, request: Request) -> Response:
        return page(self, reads.visible(self.caller(), "sample_plan"), S.sample_plans, {})

    def post(self, request: Request) -> Response:
        return command(
            self,
            sampling.create_sample_plan,
            "SamplePlanCreateRequest",
            QualitySamplePlan,
            S.sample_plans,
            versioned=False,
            status=201,
        )


class SamplePlanRevisionsView(Phase08View):
    required_action = "quality.sample_plan.read"
    write_action = "quality.sample_plan.manage"

    def get(self, request: Request, sample_plan_id: uuid.UUID) -> Response:
        parent = reads.get_record(self.caller(), "sample_plan", sample_plan_id)
        found = reads.visible(self.caller(), "sample_plan_revision")
        return page(
            self, found, S.sample_plan_revisions, {"sample_plan_id": parent.pk}, ordering=NEWEST_REVISION
        )

    def post(self, request: Request, sample_plan_id: uuid.UUID) -> Response:
        return command(
            self,
            sampling.create_sample_plan_revision,
            "SamplePlanRevisionCreateRequest",
            QualitySamplePlanRevision,
            S.sample_plan_revisions,
            sample_plan_id,
            versioned=False,
            status=201,
        )


class SamplePlanRevisionView(Phase08View):
    required_action = "quality.sample_plan.read"
    write_action = "quality.sample_plan.manage"

    def get(self, request: Request, sample_plan_revision_id: uuid.UUID) -> Response:
        return one("sample_plan_revision", self, sample_plan_revision_id, S.sample_plan_revisions)

    def patch(self, request: Request, sample_plan_revision_id: uuid.UUID) -> Response:
        return command(
            self,
            sampling.update_sample_plan_revision,
            "SamplePlanRevisionUpdateRequest",
            QualitySamplePlanRevision,
            S.sample_plan_revisions,
            sample_plan_revision_id,
            edit=True,
        )


class SubmitSamplePlanRevisionView(Phase08View):
    required_action = "quality.sample_plan.manage"

    def post(self, request: Request, sample_plan_revision_id: uuid.UUID) -> Response:
        return command(
            self,
            sampling.submit_sample_plan_revision,
            "QualityNoteRequest",
            QualitySamplePlanRevision,
            S.sample_plan_revisions,
            sample_plan_revision_id,
        )


class ApproveSamplePlanRevisionView(Phase08View):
    required_action = "quality.sample_plan.approve"

    def post(self, request: Request, sample_plan_revision_id: uuid.UUID) -> Response:
        return command(
            self,
            sampling.approve_sample_plan_revision,
            "QualityNoteRequest",
            QualitySamplePlanRevision,
            S.sample_plan_revisions,
            sample_plan_revision_id,
        )


class RejectSamplePlanRevisionView(Phase08View):
    required_action = "quality.sample_plan.approve"

    def post(self, request: Request, sample_plan_revision_id: uuid.UUID) -> Response:
        return command(
            self,
            sampling.reject_sample_plan_revision,
            "ReasonRequest",
            QualitySamplePlanRevision,
            S.sample_plan_revisions,
            sample_plan_revision_id,
        )


# ------------------------------------------------------------------------------------------- defect codes
class DefectsView(Phase08View):
    required_action = "quality.defect.read"
    write_action = "quality.defect.manage"

    def get(self, request: Request) -> Response:
        filters = {
            "status": query_choice(request, "status", CatalogueStatus.values),
            "severity": query_choice(request, "severity", DefectSeverity.values),
        }
        return page(self, reads.visible(self.caller(), "defect"), S.defects, filters)

    def post(self, request: Request) -> Response:
        return command(
            self,
            defects.propose_defect,
            "DefectCodeCreateRequest",
            QualityDefect,
            S.defects,
            versioned=False,
            status=201,
        )


class DefectView(Phase08View):
    required_action = "quality.defect.read"
    write_action = "quality.defect.manage"

    def get(self, request: Request, defect_id: uuid.UUID) -> Response:
        return one("defect", self, defect_id, S.defects)

    def patch(self, request: Request, defect_id: uuid.UUID) -> Response:
        return command(
            self,
            defects.update_defect,
            "DefectCodeUpdateRequest",
            QualityDefect,
            S.defects,
            defect_id,
            edit=True,
        )


class ApproveDefectView(Phase08View):
    required_action = "quality.defect.approve"

    def post(self, request: Request, defect_id: uuid.UUID) -> Response:
        return command(
            self, defects.approve_defect, "QualityNoteRequest", QualityDefect, S.defects, defect_id
        )


class RetireDefectView(Phase08View):
    required_action = "quality.defect.approve"

    def post(self, request: Request, defect_id: uuid.UUID) -> Response:
        return command(self, defects.retire_defect, "ReasonRequest", QualityDefect, S.defects, defect_id)
