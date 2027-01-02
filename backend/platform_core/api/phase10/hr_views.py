"""``/hr``: skill levels, certificates, training, pay change requests and the logged reads of pay (PHASE_10 /
10.4, page 38) over the 10.3 engine.

A pay value leaves the server only in the two ``POST .../view`` operations (``hr/pay.py``): they ask for a
purpose and a fresh MFA and write one access-log row each. The answer of a labour rate run holds no amount.
The performance summary waits for PHASE_07 and is not routed."""

from __future__ import annotations

import uuid

from django.views.decorators.debug import sensitive_variables
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.hr import labour_runs, pay, skills

from ..phase01.common import query_uuid
from ..throttling import AnonIpThrottle, LabourRunThrottle, PrincipalThrottle
from .bodies import PHASE10_BODIES
from .common import PayReadView, PayView, Phase10View, listing, page_size, read_body, versioned, write


class MembersView(Phase10View):
    required_action = skills.READ

    def get(self, request: Request) -> Response:
        caller = self.caller()
        return listing(self, lambda after, limit: skills.list_members(caller, after=after, limit=limit))


class SkillGroupsView(Phase10View):
    required_action = skills.READ

    def get(self, request: Request) -> Response:
        caller = self.caller()
        return listing(self, lambda after, limit: skills.list_skill_groups(caller, after=after, limit=limit))


class SkillAssessmentsView(Phase10View):
    required_action = skills.READ
    write_action = skills.MANAGE

    def get(self, request: Request) -> Response:
        caller, member = self.caller(), query_uuid(request, "member_id")
        return listing(
            self,
            lambda after, limit: skills.list_assessments(caller, member_id=member, after=after, limit=limit),
        )

    def post(self, request: Request) -> Response:
        return write(self, "proposeSkillAssessment")


class DecideSkillAssessmentView(Phase10View):
    required_action = skills.APPROVE

    def post(self, request: Request, assessment_id: uuid.UUID) -> Response:
        return write(self, "decideSkillAssessment", assessment_id)


class CertificatesView(Phase10View):
    required_action = skills.READ
    write_action = skills.MANAGE

    def get(self, request: Request) -> Response:
        caller, member = self.caller(), query_uuid(request, "member_id")
        return listing(
            self,
            lambda after, limit: skills.list_certificates(caller, member_id=member, after=after, limit=limit),
        )

    def post(self, request: Request) -> Response:
        return write(self, "createCertificate")


class RevokeCertificateView(Phase10View):
    required_action = skills.APPROVE

    def post(self, request: Request, certificate_id: uuid.UUID) -> Response:
        return write(self, "revokeCertificate", certificate_id)


class TrainingRecordsView(Phase10View):
    required_action = skills.READ
    write_action = skills.MANAGE

    def get(self, request: Request) -> Response:
        caller, member = self.caller(), query_uuid(request, "member_id")
        return listing(
            self,
            lambda after, limit: skills.list_trainings(caller, member_id=member, after=after, limit=limit),
        )

    def post(self, request: Request) -> Response:
        return write(self, "createTrainingRecord")


class CompleteTrainingRecordView(Phase10View):
    required_action = skills.MANAGE

    def post(self, request: Request, training_id: uuid.UUID) -> Response:
        return write(self, "completeTrainingRecord", training_id)


class LabourRateRunsView(Phase10View):
    required_action = labour_runs.RUN
    throttle_classes = [AnonIpThrottle, PrincipalThrottle, LabourRunThrottle]

    def post(self, request: Request) -> Response:
        return write(self, "createLabourRateRun")


# ------------------------------------------------------------------------------------------------ pay
class MemberPayView(PayReadView):
    required_action = pay.PAY_READ
    audit_resource = "hr.pay"

    @sensitive_variables()
    def post(self, request: Request, member_id: uuid.UUID) -> Response:
        body = read_body(request, PHASE10_BODIES["PurposeRequest"])
        answer = pay.get_member_pay(self.caller(), member_id, purpose=body["purpose"], request_id=self.rid())
        return Response(answer)


class PayChangeRequestView(PayReadView):
    required_action = pay.READ

    @sensitive_variables()
    def post(self, request: Request, pay_request_id: uuid.UUID) -> Response:
        body = read_body(request, PHASE10_BODIES["PurposeRequest"])
        answer = pay.get_pay_request(
            self.caller(), pay_request_id, purpose=body["purpose"], request_id=self.rid()
        )
        return versioned(answer)


class PayChangeRequestsView(PayView):
    required_action = pay.READ
    write_action = pay.CREATE

    def check_permissions(self, request: Request) -> None:
        if request.method != "POST":
            self.audit_action = f"{pay.REQUEST}.list"
        super().check_permissions(request)

    def get(self, request: Request) -> Response:
        """No value. Outside the GLOBAL scope 404 and not an empty page: the engine audits this refusal."""
        page_size(request)
        caller, rid = self.caller(), self.rid()
        with pay.refusal_audited(caller, self.audit_action, self.audit_resource, None, rid):
            self.in_scope()
        return listing(
            self,
            lambda after, limit: pay.list_pay_requests(caller, after=after, limit=limit, request_id=rid),
        )

    def post(self, request: Request) -> Response:
        return write(self, "createPayChangeRequest")


class SubmitPayChangeRequestView(PayView):
    required_action = pay.CREATE

    def post(self, request: Request, pay_request_id: uuid.UUID) -> Response:
        return write(self, "submitPayChangeRequest", pay_request_id)


class WithdrawPayChangeRequestView(PayView):
    required_action = pay.CREATE

    def post(self, request: Request, pay_request_id: uuid.UUID) -> Response:
        return write(self, "withdrawPayChangeRequest", pay_request_id)


class CancelPayChangeRequestView(PayView):
    required_action = pay.CREATE

    def post(self, request: Request, pay_request_id: uuid.UUID) -> Response:
        return write(self, "requestPayChangeCancellation", pay_request_id)


class DecidePayChangeCancellationView(PayView):
    required_action = pay.DECIDE

    def post(self, request: Request, pay_request_id: uuid.UUID) -> Response:
        return write(self, "decidePayChangeCancellation", pay_request_id)


class DecidePayChangeRequestView(PayView):
    required_action = pay.DECIDE

    def post(self, request: Request, pay_request_id: uuid.UUID) -> Response:
        return write(self, "decidePayChangeRequest", pay_request_id)
