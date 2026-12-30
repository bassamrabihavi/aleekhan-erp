"""``/engineering/time-studies``, ``time-observations``, ``time-standards``, ``time-standard-resolution``,
``time-policies`` (pages 17 / 18, PHASE_04 / 04.4) over the 04.3 engine.

* TIME-01 / TC01 / TC18: a standard value only from a PUBLISHED standard of the exact scope; otherwise the
  resolution
  answers ``NO_APPROVED_STANDARD`` (never 0, never a draft or family value).
* TIME-02: person-, machine-, setup- and wait-minutes stay separate fields (never summed).
* Observations are append-only (the raw row never changes; corrections are numbered rows); the HTTP
  ``Idempotency-Key`` is the engine's observation / correction key; no operator identity (DEC-080).
* DEC-011 (a) APPROVED + the method sheet signed (2026-12-24): DEC-011 is in the reviewed rule registry, so
  the time policy approval and standard approval / publication are open (the policy must equal the signed
  sheet; removing the registry line closes them again: 409 RULE_NOT_APPROVED TIME_METHOD_NOT_APPROVED after
  the permission, record and If-Match checks, and the evaluation's ``candidate`` becomes the DEC-011 marker).
  Observations carry the study-local ``operator_no`` (item 1, never an identity); a draft names its
  ``allowance_class`` and ``basis`` (MEASURED / ESTIMATE «تخمین»); a re-study flag names its cause (item 8).
* ``/engineering/style-time-groups`` (DEC-011 item 6, matrix v6.4 / 0064): engineering drafts / submits a
  group of styles, the head of engineering approves or rejects it (fresh MFA, approver != maker); the
  resolution may then answer a reused standard with its ``reuse`` block.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Final

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.errors import AleekhanError, FieldError, ValidationFailed
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.rules import is_rule_approved
from platform_core.engine.uow import UnitOfWork
from platform_core.engineering import phase04_reference as ref
from platform_core.engineering import time_groups, time_standards, time_study
from platform_core.engineering.models import RevisionStatus
from platform_core.engineering.opc_models import OpcRevision
from platform_core.engineering.time_models import (
    StandardStatus,
    StudyStatus,
    StyleTimeGroup,
    TimeObservation,
    TimePolicy,
    TimeStandard,
    TimeStudy,
)
from platform_core.product_identity.models import Style, StyleRevision

from ..phase01.common import (
    NO_STORE,
    body_of,
    etag_response,
    if_match,
    query_choice,
    query_pattern,
    query_uuid,
)
from ..phase02.common import object_or_404, scoped
from ..phase03.common import audit_noop, http_key, paginate_batch, stored, write
from . import serializers as S
from .bom_views import closed_check
from .common import NEWEST, Phase04View, uuids

STUDY_READ: Final = "engineering.time_study.read"
STUDY_MANAGE: Final = "engineering.time_study.manage"
OBS_RECORD: Final = "engineering.time_observation.record"
OBS_REVIEW: Final = "engineering.time_observation.review"
STD_READ: Final = "engineering.time_standard.read"
STD_MANAGE: Final = "engineering.time_standard.manage"
STD_APPROVE: Final = "engineering.time_standard.approve"
STD_PUBLISH: Final = "engineering.time_standard.publish"
POLICY_MANAGE: Final = "engineering.time_policy.manage"
POLICY_APPROVE: Final = "engineering.time_policy.approve"
SHA_RE: Final = r"^[0-9a-f]{64}$"
OBSERVATION_FIELDS: Final = (
    "reason_code",
    "quantity_input",
    "quantity_good",
    "quantity_scrap",
    "person_active_seconds",
    "machine_busy_seconds",
    "waiting_seconds",
    "setup_seconds",
    "batch_ref",
    "batch_size",
    "machine_ref",
    "condition_note",
    "skill_status",
    "source_hash",
    "operator_no",
)


def _study_out(pk: uuid.UUID, status: int = 200) -> StoredResponse:
    s = TimeStudy.objects.get(pk=pk)
    return stored(status, S.time_study(s), s.row_version)


def _obs_out(pk: uuid.UUID, status: int = 200) -> StoredResponse:
    o = TimeObservation.objects.get(pk=pk)
    return stored(status, S.time_observation(o), o.row_version)


def _std_out(pk: uuid.UUID, status: int = 200) -> StoredResponse:
    s = TimeStandard.objects.get(pk=pk)
    return stored(status, S.time_standard(s), s.row_version)


def _resource_config(raw: dict[str, Any] | None) -> dict[str, Any]:
    cfg = dict(raw or {})
    if cfg.get("machine_class_id") is not None:
        cfg["machine_class_id"] = str(cfg["machine_class_id"])
    if "tool_refs" in cfg:
        cfg["tool_refs"] = [str(x) for x in uuids(cfg["tool_refs"], "resource_config.tool_refs")]
    return cfg


def _text_or_empty(value: Any) -> Any:
    return "" if value is None else value


# ============================================================================================ studies
class TimeStudiesView(Phase04View):
    required_action = STUDY_READ
    write_action = STUDY_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, TimeStudy.objects.all())
        rev = query_uuid(request, "opc_revision_id")
        if rev is not None:
            qs = qs.filter(opc_revision_id=rev)
        status = query_choice(request, "status", StudyStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.time_studies, ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "TimeStudyCreateRequest")
        observers = uuids(data["observer_ids"], "observer_ids")
        config = _resource_config(data.get("resource_config"))

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            s = time_study.create_study(
                caller,
                opc_operation_id=data["opc_operation_id"],
                purpose=data["purpose"],
                observation_type=data["observation_type"],
                observer_ids=observers,
                method_text=data.get("method_text", ""),
                resource_config=config,
                planned_sample_note=data.get("planned_sample_note", ""),
                request_id=rid,
            )
            return _study_out(s.pk, 201)

        return write(self, run)


class TimeStudyView(Phase04View):
    required_action = STUDY_READ
    write_action = STUDY_MANAGE

    def get(self, request: Request, time_study_id: uuid.UUID) -> Response:
        s = object_or_404(self, TimeStudy.objects.all(), time_study_id)
        return etag_response(S.time_study(s), s.row_version)

    def patch(self, request: Request, time_study_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "TimeStudyUpdateRequest")
        if "observer_ids" in data:
            data["observer_ids"] = uuids(data["observer_ids"], "observer_ids")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            ref.update_study(caller, time_study_id, expected_version=expected, request_id=rid, **data)
            return _study_out(time_study_id)

        return write(self, run)


def _study_action(verb: str) -> type[Phase04View]:
    schema = "ReasonRequest" if verb == "cancel" else "EmptyRequest"

    class _View(Phase04View):
        required_action = STUDY_MANAGE

        def post(self, request: Request, time_study_id: uuid.UUID) -> Response:
            expected = if_match(self)
            data = body_of(request, schema)

            def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
                if verb == "start":
                    time_study.start_study(caller, time_study_id, expected_version=expected, request_id=rid)
                elif verb == "close":
                    time_study.close_study(caller, time_study_id, expected_version=expected, request_id=rid)
                else:
                    time_study.cancel_study(
                        caller,
                        time_study_id,
                        expected_version=expected,
                        reason=data["reason"],
                        request_id=rid,
                    )
                return _study_out(time_study_id)

            return write(self, run)

    _View.__name__ = _View.__qualname__ = f"{verb.capitalize()}TimeStudyView"
    return _View


StartTimeStudyView = _study_action("start")
CloseTimeStudyView = _study_action("close")
CancelTimeStudyView = _study_action("cancel")


class EvaluateTimeStudyView(Phase04View):
    """Side-effect free statistics (no write, no Idempotency-Key)."""

    required_action = STUDY_READ
    idempotent = False

    def post(self, request: Request, time_study_id: uuid.UUID) -> Response:
        s = object_or_404(self, TimeStudy.objects.all(), time_study_id)
        body_of(request, "EmptyRequest")
        result = time_study.evaluate_study(self.caller(), s.pk)
        body = S.time_study_evaluation(result, method_signed=time_standards.method_sheet_signed())
        return Response(body, headers=NO_STORE)


# ============================================================================================ observations
class TimeObservationsView(Phase04View):
    required_action = STUDY_READ
    write_action = OBS_RECORD

    def get(self, request: Request, time_study_id: uuid.UUID) -> Response:
        s = object_or_404(self, TimeStudy.objects.all(), time_study_id)
        qs = TimeObservation.objects.filter(time_study=s)
        return paginate_batch(request, self, qs, S.time_observations, ordering=("start_utc", "id"))

    def post(self, request: Request, time_study_id: uuid.UUID) -> Response:
        data = body_of(request, "TimeObservationFields")
        key = http_key(self)

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            fields = {
                k: _text_or_empty(data[k])
                if k in ("reason_code", "batch_ref", "machine_ref", "source_hash")
                else data[k]
                for k in OBSERVATION_FIELDS
                if k in data
            }
            o, created = time_study.record_observation(
                caller,
                time_study_id,
                idempotency_key=key,
                observation_kind=data["observation_kind"],
                start_utc=data["start_utc"],
                end_utc=data["end_utc"],
                request_id=rid,
                **fields,
            )
            audit_noop(
                uow,
                action="engineering.time_observation.record_same",
                resource_type=time_study.OBS_RES,
                resource_id=o.pk,
            )
            return _obs_out(o.pk, 201 if created else 200)

        return write(self, run)


def _corrected(values: dict[str, Any]) -> dict[str, Any]:
    return {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in values.items()}


class TimeObservationCorrectionsView(Phase04View):
    required_action = OBS_RECORD

    def post(self, request: Request, time_observation_id: uuid.UUID) -> Response:
        data = body_of(request, "TimeObservationCorrectionRequest")
        key = http_key(self)

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            c, _created = time_study.correct_observation(
                caller,
                time_observation_id,
                idempotency_key=key,
                corrected=_corrected(data["corrected"]),
                reason=data["reason"],
                request_id=rid,
            )
            audit_noop(
                uow,
                action="engineering.time_observation.correct_same",
                resource_type=time_study.OBS_RES,
                resource_id=time_observation_id,
            )
            return stored(201, S.time_observation_correction(c))

        return write(self, run)


class FlagTimeObservationAnomalyView(Phase04View):
    required_action = OBS_RECORD

    def post(self, request: Request, time_observation_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "AnomalyFlagRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            time_study.flag_anomaly(
                caller,
                time_observation_id,
                reason=data["reason"],
                expected_version=expected,
                request_exclusion=data["request_exclusion"],
                request_id=rid,
            )
            return _obs_out(time_observation_id)

        return write(self, run)


class DecideObservationExclusionView(Phase04View):
    required_action = OBS_REVIEW

    def post(self, request: Request, time_observation_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ExclusionDecisionRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            time_study.decide_exclusion(
                caller,
                time_observation_id,
                approve=data["decision"] == "APPROVED",
                reason=data["reason"],
                expected_version=expected,
                request_id=rid,
            )
            return _obs_out(time_observation_id)

        return write(self, run)


# ============================================================================================ standards
class TimeStandardsView(Phase04View):
    required_action = STD_READ
    write_action = STD_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, TimeStandard.objects.all())
        sr = query_uuid(request, "style_revision_id")
        if sr is not None:
            qs = qs.filter(style_revision_id=sr)
        status = query_choice(request, "status", StandardStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.rows_of(S.time_standard), ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "TimeStandardDraftRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            s = time_standards.draft_standard(
                caller,
                study_id=data["time_study_id"],
                method_key=data["method_key"],
                allowance_class=data["allowance_class"],
                basis=data.get("basis") or "MEASURED",
                change_reason=data["change_reason"],
                request_id=rid,
            )
            return _std_out(s.pk, 201)

        return write(self, run)


class TimeStandardView(Phase04View):
    required_action = STD_READ

    def get(self, request: Request, time_standard_id: uuid.UUID) -> Response:
        s = object_or_404(self, TimeStandard.objects.all(), time_standard_id)
        return etag_response(S.time_standard(s), s.row_version)


def _standard_action(verb: str) -> type[Phase04View]:
    schema = {
        "submit": "EmptyRequest",
        "approve": "TimeStandardApproveRequest",
        "reject": "ReasonRequest",
        "publish": "TimeStandardPublishRequest",
        "revalidation": "TimeStandardRevalidationRequest",
    }[verb]
    action = {
        "submit": STD_MANAGE,
        "approve": STD_APPROVE,
        "reject": STD_APPROVE,
        "publish": STD_PUBLISH,
        "revalidation": STD_APPROVE,
    }[verb]

    class _View(Phase04View):
        required_action = action

        def post(self, request: Request, time_standard_id: uuid.UUID) -> Response:
            expected = if_match(self)
            data = body_of(request, schema)

            def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
                pk = time_standard_id
                if verb in ("approve", "publish") and not time_standards.method_sheet_signed():
                    closed_check(
                        TimeStandard, pk, expected
                    )  # 404 / 412 first, then the engine's DEC-011 refusal
                if verb == "submit":
                    time_standards.submit_standard(caller, pk, expected_version=expected, request_id=rid)
                elif verb in ("approve", "reject"):
                    time_standards.decide_standard(
                        caller,
                        pk,
                        approve=verb == "approve",
                        expected_version=expected,
                        policy_revision_id=data.get("policy_revision_id"),
                        reason=data.get("note", "") if verb == "approve" else data["reason"],
                        request_id=rid,
                    )
                elif verb == "publish":
                    time_standards.publish_standard(
                        caller,
                        pk,
                        expected_version=expected,
                        effective_from_utc=data.get("effective_from_utc"),
                        request_id=rid,
                    )
                else:
                    time_standards.flag_revalidation(
                        caller,
                        pk,
                        reason=data["reason"],
                        cause=data["cause"],
                        expected_version=expected,
                        request_id=rid,
                    )
                return _std_out(pk)

            return write(self, run)

    _View.__name__ = _View.__qualname__ = f"{verb.capitalize()}TimeStandardView"
    return _View


SubmitTimeStandardView = _standard_action("submit")
ApproveTimeStandardView = _standard_action("approve")
RejectTimeStandardView = _standard_action("reject")
PublishTimeStandardView = _standard_action("publish")
RevalidateTimeStandardView = _standard_action("revalidation")


class TimeStandardResolutionView(Phase04View):
    """TIME-01: MATCHED only for a PUBLISHED standard of the exact scope - or, DEC-011 item 6, of another
    style of an APPROVED style time group (``reuse`` names the group and the source; UI label «زمان
    استاندارد گروه»); else NO_APPROVED_STANDARD (200)."""

    required_action = STD_READ

    def get(self, request: Request) -> Response:
        self.in_scope()
        sr = query_uuid(request, "style_revision_id")
        op = query_uuid(request, "opc_operation_id")
        missing = [n for n, v in (("style_revision_id", sr), ("opc_operation_id", op)) if v is None]
        if missing:
            raise ValidationFailed(errors=[FieldError(n, "REQUIRED") for n in missing])
        assert sr is not None and op is not None
        method = query_pattern(request, "method_key", r"^.{1,64}$", max_len=64)
        config = query_pattern(request, "resource_config_hash", SHA_RE, max_len=64)
        body: dict[str, Any] = {
            "style_revision_id": str(sr),
            "opc_operation_id": str(op),
            "method_key": method,
            "result": S.NO_APPROVED_STANDARD,
            "time_standard_id": None,
            "durations": None,
            "revalidation_required": None,
            "basis": None,
            "reuse": None,
        }
        try:
            got = time_standards.resolve_time_standard(
                self.caller(),
                style_revision_id=sr,
                opc_operation_id=op,
                method_key=method,
                resource_config_hash=config,
            )
        except AleekhanError as exc:
            if not any(e.code == "NO_APPROVED_STANDARD" for e in exc.errors):
                raise
            return Response(body, headers=NO_STORE)
        s = TimeStandard.objects.get(pk=got.standard_id)
        body.update(
            {
                "result": "MATCHED",
                "time_standard_id": str(s.pk),
                "durations": S.durations(s),
                "revalidation_required": s.revalidation_required,
                "basis": s.basis,
                "reuse": S.time_reuse(got.reuse),
            }
        )
        return Response(body, headers=NO_STORE)


# ============================================================================================ policies
class TimePoliciesView(Phase04View):
    required_action = STD_READ
    write_action = POLICY_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, TimePolicy.objects.all())
        status = query_choice(request, "status", RevisionStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.rows_of(S.time_policy), ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "TimePolicyCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            p = time_standards.create_time_policy(
                caller,
                decision_id=data.get("decision_id", ""),
                sampling_rule=data.get("sampling_rule"),
                centre_method=data.get("centre_method"),
                rating_method=data.get("rating_method", ""),
                allowance_basis=data.get("allowance_basis"),
                allowance_rows=data.get("allowance_rows"),
                impact_rules=data.get("impact_rules"),
                change_reason=data["change_reason"],
                request_id=rid,
            )
            p.refresh_from_db()
            return stored(201, S.time_policy(p), p.row_version)

        return write(self, run)


class SubmitTimePolicyView(Phase04View):
    """DRAFT -> SUBMITTED (engineering); the policy must equal the signed DEC-011 method sheet."""

    required_action = POLICY_MANAGE

    def post(self, request: Request, time_policy_id: uuid.UUID) -> Response:
        expected = if_match(self)
        body_of(request, "EmptyRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            object_or_404(self, TimePolicy.objects.all(), time_policy_id)
            p = time_standards.submit_time_policy(
                caller, time_policy_id, expected_version=expected, request_id=rid
            )
            p.refresh_from_db()
            return stored(200, S.time_policy(p), p.row_version)

        return write(self, run)


class ApproveTimePolicyView(Phase04View):
    """DEC-011: open while the signed sheet is in the reviewed rule registry; only a policy equal to the
    sheet."""

    required_action = POLICY_APPROVE

    def post(self, request: Request, time_policy_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "OptionalDecisionNoteRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            if not time_standards.method_sheet_signed():
                closed_check(TimePolicy, time_policy_id, expected)
            p = time_standards.decide_time_policy(
                caller,
                time_policy_id,
                approve=True,
                expected_version=expected,
                reason=data.get("note", ""),
                request_id=rid,
            )
            p.refresh_from_db()
            return stored(200, S.time_policy(p), p.row_version)

        return write(self, run)


# ========================================================================================== style time groups
GROUP_READ: Final = time_groups.GROUP_READ
GROUP_MANAGE: Final = time_groups.GROUP_MANAGE
GROUP_APPROVE: Final = time_groups.GROUP_APPROVE


def _group_out(pk: uuid.UUID, status: int = 200) -> StoredResponse:
    g = StyleTimeGroup.objects.get(pk=pk)
    return stored(status, S.style_time_group(g), g.row_version)


class StyleTimeGroupsView(Phase04View):
    """DEC-011 item 6: style time groups (engineering makes, the head of engineering approves; v6.4)."""

    required_action = GROUP_READ
    write_action = GROUP_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, StyleTimeGroup.objects.all())
        status = query_choice(request, "status", RevisionStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(request, self, qs, S.style_time_groups, ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "StyleTimeGroupCreateRequest")
        styles = uuids(data["style_ids"], "style_ids")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            g = time_groups.create_group(
                caller,
                group_code=data["group_code"],
                name_fa=data["name_fa"],
                style_ids=styles,
                change_reason=data.get("change_reason", ""),
                request_id=rid,
            )
            return _group_out(g.pk, 201)

        return write(self, run)


class StyleTimeGroupStyleOptionsView(Phase04View):
    """The styles a group may name: every style with at least one OPC revision (for the group form)."""

    required_action = GROUP_READ

    def get(self, request: Request) -> Response:
        with_route = StyleRevision.objects.filter(
            pk__in=OpcRevision.objects.values("style_revision_id")
        ).values("style_id")
        qs = scoped(self, Style.objects.filter(pk__in=with_route))
        return paginate_batch(request, self, qs, S.style_options, ordering=NEWEST)


class StyleTimeGroupView(Phase04View):
    required_action = GROUP_READ

    def get(self, request: Request, style_time_group_id: uuid.UUID) -> Response:
        g = object_or_404(self, StyleTimeGroup.objects.all(), style_time_group_id)
        return etag_response(S.style_time_group(g), g.row_version)


def _group_action(verb: str) -> type[Phase04View]:
    schemas = {"submit": "EmptyRequest", "approve": "OptionalDecisionNoteRequest", "reject": "ReasonRequest"}
    schema = schemas[verb]

    class _View(Phase04View):
        required_action = GROUP_MANAGE if verb == "submit" else GROUP_APPROVE

        def post(self, request: Request, style_time_group_id: uuid.UUID) -> Response:
            expected = if_match(self)
            data = body_of(request, schema)

            def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
                pk = style_time_group_id
                if verb == "submit":
                    time_groups.submit_group(caller, pk, expected_version=expected, request_id=rid)
                else:
                    if verb == "approve" and not is_rule_approved(time_groups.DEC_011):
                        closed_check(StyleTimeGroup, pk, expected)
                    time_groups.decide_group(
                        caller,
                        pk,
                        approve=verb == "approve",
                        expected_version=expected,
                        reason=data.get("note", "") if verb == "approve" else data["reason"],
                        request_id=rid,
                    )
                return _group_out(pk)

            return write(self, run)

    _View.__name__ = _View.__qualname__ = f"{verb.capitalize()}StyleTimeGroupView"
    return _View


SubmitStyleTimeGroupView = _group_action("submit")
ApproveStyleTimeGroupView = _group_action("approve")
RejectStyleTimeGroupView = _group_action("reject")
