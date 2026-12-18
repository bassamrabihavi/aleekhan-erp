"""Time policy (method sheet), standard-time revisions and their resolution (PHASE_04 / 04.3; TIME-01,
TIME-02, TC01, TC18, TC19, TC21; INV-04-10, INV-04-12, INV-04-13; STATE_TRANSITIONS 7.6; C-112 ... C-118).

Decision applied: DEC-011 (a) APPROVED (employer 2026-12-17): recording now, approving /
publishing later. Concretely:

* The **time policy** (method sheet: sampling, centre, rating, allowance, impact rules) is data. Engineering
  drafts and submits it (complete + citing the employer's decision id); **approving it stays closed** until
  the employer and Production sign the sheet: :func:`decide_time_policy` with ``approve=True`` answers
  ``RULE_NOT_APPROVED`` (``TIME_METHOD_NOT_APPROVED``, DEC-011: method sheet not signed). The approved option
  (a) itself keeps it closed; DEC-011 enters the reviewed in-code registry (``engine/rules.py``) only in the
  reviewed commit that records the signed sheet - no setting or environment variable can unlock it.
* A **standard** is drafted only from a CLOSED study (values from observations only, C-112): per duration the
  median of the included observations (basic time, ``UNRATED``, no allowance) with the statistics and a hash
  of the sample set. Draft -> UNDER_REVIEW (maker) -> APPROVED (``engineering.time_standard.approve``, fresh
  MFA, BA; approver != maker; needs an APPROVED policy whose method this engine implements: median, UNRATED,
  no allowance rows - otherwise ``TIME_METHOD_NOT_APPROVED``; the study's live included sample set must still
  hash to the stored ``sample_set_hash`` - otherwise ``STANDARD_SAMPLE_STALE``, REV-0422) -> PUBLISHED
  (``engineering.time_standard.publish``, production manager; publisher != approver and != maker; the
  operation's OPC revision must be APPROVED; the previous published revision of the same scope is superseded).
  Nothing is automatic.
* :func:`resolve_time_standard` returns a value only for a PUBLISHED standard of the **exact** scope (style
  revision + operation [+ method + resource configuration]); otherwise ``NO_APPROVED_STANDARD`` - never 0,
  never a family or neighbour average (TIME-01, TC01, TC18). The five durations are returned as separate
  fields; there is no total (TIME-02).
"""

from __future__ import annotations

import datetime as dt
import re
import uuid
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any, Final

from django.db.models import Max
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engine.rules import is_rule_approved
from platform_core.engine.uow import UnitOfWork, unit_of_work
from platform_core.schema_common import DECISION_ID_PATTERN

from .common import authorize, check_version, lock, via_role
from .models import RevisionStatus
from .opc_models import OpcOperation, OpcRevision
from .phase04_common import edge4, next_number4, not_same, reason4, record4, sha256_of, text
from .phase04_machines import STANDARD, TIME_POLICY
from .phase04_refusals import R4, refuse
from .time_models import (
    TIME_POLICY_CODE,
    AllowanceBasis,
    CentreMethod,
    StandardStatus,
    StudyStatus,
    TimePolicy,
    TimeStandard,
    TimeStudy,
)
from .time_study import DURATIONS, included_observations, median, sample_hash, statistics, study_sample

POLICY_MANAGE: Final = "engineering.time_policy.manage"
POLICY_APPROVE: Final = "engineering.time_policy.approve"
STD_READ: Final = "engineering.time_standard.read"
STD_MANAGE: Final = "engineering.time_standard.manage"
STD_APPROVE: Final = "engineering.time_standard.approve"
STD_PUBLISH: Final = "engineering.time_standard.publish"
POLICY_RES: Final = "engineering.time_policy"
STD_RES: Final = "engineering.time_standard"
DEC_011: Final = "DEC-011"
UNRATED: Final = "UNRATED"
_MIN: Final = Decimal("0.0001")
FIELDS: Final = {
    "person_min_per_unit": "std_person_min_per_unit",
    "machine_min_per_unit": "std_machine_min_per_unit",
    "setup_person_min_per_batch": "setup_person_min_per_batch",
    "setup_machine_min_per_batch": "setup_machine_min_per_batch",
    "wait_calendar_min": "wait_calendar_min",
}
assert tuple(FIELDS) == DURATIONS
_DECISION_RE: Final = re.compile(DECISION_ID_PATTERN)


# ------------------------------------------------------------------------------------------- policy
def _policy_write(uow: UnitOfWork, verb: str, event: str, p: TimePolicy, **kw: Any) -> None:
    record4(
        uow,
        resource=POLICY_RES,
        verb=verb,
        event=event,
        obj=p,
        payload={"id": str(p.pk), "revision_no": p.revision_no, "status": p.status},
        after={"status": p.status},
        **kw,
    )


def create_time_policy(
    caller: Caller,
    *,
    decision_id: str = "",
    sampling_rule: dict[str, Any] | None = None,
    centre_method: str | None = None,
    rating_method: str = "",
    allowance_basis: str | None = None,
    allowance_rows: list[Any] | None = None,
    impact_rules: dict[str, Any] | None = None,
    change_reason: str = "",
    request_id: uuid.UUID | None = None,
) -> TimePolicy:
    """A DRAFT method sheet (the employer's answer typed in, never invented). One open draft at a time."""
    authorize(caller, POLICY_MANAGE)
    if centre_method is not None and centre_method not in CentreMethod.values:
        refuse(R4.INVALID, field="centre_method")
    if allowance_basis is not None and allowance_basis not in AllowanceBasis.values:
        refuse(R4.INVALID, field="allowance_basis")
    if decision_id and not _DECISION_RE.fullmatch(decision_id):
        refuse(R4.INVALID, field="decision_id")
    with unit_of_work(caller.context(request_id)) as uow:
        if TimePolicy.objects.filter(status__in=(RevisionStatus.DRAFT, RevisionStatus.SUBMITTED)).exists():
            refuse(R4.OPEN_REVISION_EXISTS, field="policy")
        last = TimePolicy.objects.aggregate(m=Max("revision_no"))["m"] or 0
        why = reason4(change_reason, field="change_reason") if last else ""
        parent = TimePolicy.objects.filter(status=RevisionStatus.APPROVED).first()
        p = TimePolicy.objects.create(
            policy_code=TIME_POLICY_CODE,
            revision_no=last + 1,
            parent_revision=parent,
            change_reason=why,
            decision_id=decision_id,
            sampling_rule=dict(sampling_rule or {}),
            centre_method=centre_method,
            rating_method=text(rating_method, field="rating_method", max_len=64),
            allowance_basis=allowance_basis,
            allowance_rows=list(allowance_rows or []),
            impact_rules=dict(impact_rules or {}),
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        p.refresh_from_db()
        _policy_write(uow, "create", "created", p)
    return p


def submit_time_policy(
    caller: Caller, policy_id: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> TimePolicy:
    authorize(caller, POLICY_MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        p = lock(TimePolicy, policy_id)
        check_version(p, expected_version)
        edge4(TIME_POLICY, p.status, RevisionStatus.SUBMITTED)
        if not (
            _DECISION_RE.fullmatch(p.decision_id or "")
            and p.centre_method
            and p.allowance_basis
            and p.rating_method.strip()
        ):
            refuse(R4.REQUIRED, field="policy", detail="a submitted sheet is complete and cites the decision")
        TimePolicy.objects.filter(pk=p.pk).update(
            status=RevisionStatus.SUBMITTED,
            submitted_by_id=caller.user_id,
            submitted_at=Now(),
            updated_by_id=caller.user_id,
        )
        p.refresh_from_db()
        _policy_write(uow, "submit", "submitted", p, before={"status": RevisionStatus.DRAFT})
    return p


def decide_time_policy(
    caller: Caller,
    policy_id: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> TimePolicy:
    """Reject any time; approve only once the signed method sheet is recorded (DEC-011 in the reviewed rule
    registry) - the approved DEC-011 (a) keeps approval closed until then."""
    decision = authorize(caller, POLICY_APPROVE)
    if approve and not is_rule_approved(DEC_011):
        if not TimePolicy.objects.filter(pk=policy_id).exists():
            raise NotFound()
        refuse(
            R4.TIME_METHOD_NOT_APPROVED,
            field="policy",
            detail="the time-study method sheet is not signed by the employer (DEC-011 (a))",
        )
    note = reason4(reason) if not approve else text(reason, field="reason", max_len=1000)
    target = RevisionStatus.APPROVED if approve else RevisionStatus.REJECTED
    with unit_of_work(caller.context(request_id)) as uow:  # pragma: no branch - approve is locked today
        p = lock(TimePolicy, policy_id)
        check_version(p, expected_version)
        not_same(caller, p.created_by_id, R4.APPROVER_IS_MAKER, field="policy")
        edge4(TIME_POLICY, p.status, target)
        if approve:
            TimePolicy.objects.filter(status=RevisionStatus.APPROVED).update(status=RevisionStatus.SUPERSEDED)
        TimePolicy.objects.filter(pk=p.pk).update(
            status=target,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            decision_reason=note,
            updated_by_id=caller.user_id,
        )
        p.refresh_from_db()
        _policy_write(
            uow,
            "approve" if approve else "reject",
            "approved" if approve else "rejected",
            p,
            before={"status": RevisionStatus.SUBMITTED},
            reason=note,
            scope=via_role(decision),
        )
    return p


def policy_is_implemented(p: TimePolicy) -> bool:
    """The only method this engine computes: median of the sample, UNRATED, no allowance rows."""
    return p.centre_method == CentreMethod.MEDIAN and p.rating_method == UNRATED and not p.allowance_rows


# ------------------------------------------------------------------------------------------- standard
def _std_payload(s: TimeStandard) -> dict[str, Any]:
    return {
        "id": str(s.pk),
        "standard_no": s.standard_no,
        "opc_operation_id": str(s.opc_operation_id),
        "revision_no": s.revision_no,
        "status": s.status,
    }


def _std_write(uow: UnitOfWork, verb: str, event: str, s: TimeStandard, **kw: Any) -> None:
    record4(
        uow,
        resource=STD_RES,
        verb=verb,
        event=event,
        obj=s,
        payload=_std_payload(s),
        after={"status": s.status},
        **kw,
    )


def resource_config_hash(config: dict[str, Any]) -> str:
    return sha256_of(config or {})


def draft_standard(
    caller: Caller,
    *,
    study_id: uuid.UUID,
    method_key: str,
    change_reason: str = "",
    request_id: uuid.UUID | None = None,
) -> TimeStandard:
    """A DRAFT standard of the study's exact scope with the median of every measured duration (unmeasured
    stays NULL = unknown, never 0). One open (DRAFT / UNDER_REVIEW) revision per scope."""
    authorize(caller, STD_MANAGE)
    method = text(method_key, field="method_key", max_len=64, required=True)
    st = TimeStudy.objects.filter(pk=study_id).first()
    if st is None:
        raise NotFound()
    if st.status != StudyStatus.CLOSED:
        refuse(R4.STUDY_NOT_CLOSED, field="study_id")
    samples, obs = study_sample(st)
    if not obs:
        refuse(R4.STUDY_HAS_NO_SAMPLE, field="study_id")
    stats = statistics(samples)
    values: dict[str, Decimal | None] = {}
    for d, col in FIELDS.items():
        measured = [v for v in (row[d] for row in samples) if v is not None]
        values[col] = median(measured).quantize(_MIN, rounding=ROUND_HALF_EVEN) if measured else None
    if all(v is None for v in values.values()):
        refuse(R4.STUDY_HAS_NO_SAMPLE, field="study_id", detail="no duration was measured")
    config_hash = resource_config_hash(st.resource_config)
    scope = {
        "style_revision_id": st.style_revision_id,
        "opc_operation_id": st.opc_operation_id,
        "method_key": method,
        "resource_config_hash": config_hash,
    }
    with unit_of_work(caller.context(request_id)) as uow:
        if TimeStandard.objects.filter(
            **scope, status__in=(StandardStatus.DRAFT, StandardStatus.UNDER_REVIEW)
        ).exists():
            refuse(R4.OPEN_REVISION_EXISTS, field="study_id")
        last = TimeStandard.objects.filter(**scope).aggregate(m=Max("revision_no"))["m"] or 0
        why = reason4(change_reason, field="change_reason") if last else ""
        parent = TimeStandard.objects.filter(**scope).order_by("-revision_no").first()
        s = TimeStandard.objects.create(
            standard_no=next_number4("time_standard"),
            revision_no=last + 1,
            parent_revision=parent,
            change_reason=why,
            output_uom_id=st.output_uom_id,
            study=st,
            sample_set_hash=sample_hash(obs),
            sample_count=len(obs),
            statistics=stats,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
            **scope,
            **values,
        )
        s.refresh_from_db()
        _std_write(uow, "draft", "drafted", s, scope={"sample_count": len(obs), "study_id": str(st.pk)})
    return s


def submit_standard(
    caller: Caller, standard_id: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> TimeStandard:
    authorize(caller, STD_MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        s = lock(TimeStandard, standard_id)
        check_version(s, expected_version)
        edge4(STANDARD, s.status, StandardStatus.UNDER_REVIEW)
        TimeStandard.objects.filter(pk=s.pk).update(
            status=StandardStatus.UNDER_REVIEW,
            submitted_by_id=caller.user_id,
            submitted_at=Now(),
            updated_by_id=caller.user_id,
        )
        s.refresh_from_db()
        _std_write(uow, "submit", "submitted", s, before={"status": StandardStatus.DRAFT})
    return s


def _sample_still_current(s: TimeStandard) -> None:
    """REV-0422: the standard's values are the medians of the sample set it was drafted from; if the study's
    included set (or an effective value) differs now, the draft is stale - approve nothing, draft again.
    The study row is locked so no exclusion decision can interleave (they lock the study first)."""
    st = lock(TimeStudy, s.study_id)
    if not s.sample_set_hash or sample_hash(included_observations(st)) != s.sample_set_hash:
        refuse(
            R4.STANDARD_SAMPLE_STALE,
            field="standard",
            detail="the study's included sample set changed after this draft; draft a new revision",
        )


def method_sheet_signed() -> bool:
    """DEC-011 (a): standard time is approved / published only under a signed method sheet - the decision in
    the reviewed rule registry or an APPROVED time policy (whose approval needs the same signature)."""
    return is_rule_approved(DEC_011) or TimePolicy.objects.filter(status=RevisionStatus.APPROVED).exists()


def _closed_until_signed(standard_id: uuid.UUID) -> None:
    """04.4: approving / publishing a standard answers ``RULE_NOT_APPROVED`` (DEC-011) while no method
    sheet is
    signed - the same gate as the policy approval (permission first, then 404, then the gate)."""
    if method_sheet_signed():
        return
    if not TimeStandard.objects.filter(pk=standard_id).exists():
        raise NotFound()
    refuse(
        R4.TIME_METHOD_NOT_APPROVED,
        field="standard",
        detail="the time-study method sheet is not signed by the employer (DEC-011 (a))",
    )


def decide_standard(
    caller: Caller,
    standard_id: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    policy_revision_id: uuid.UUID | None = None,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> TimeStandard:
    decision = authorize(caller, STD_APPROVE)
    if approve:
        _closed_until_signed(standard_id)
    note = reason4(reason) if not approve else text(reason, field="reason", max_len=1000)
    target = StandardStatus.APPROVED if approve else StandardStatus.REJECTED
    with unit_of_work(caller.context(request_id)) as uow:
        s = lock(TimeStandard, standard_id)
        check_version(s, expected_version)
        not_same(caller, s.created_by_id, R4.APPROVER_IS_MAKER, field="standard")
        edge4(STANDARD, s.status, target)
        values: dict[str, Any] = {}
        if approve:
            _sample_still_current(s)
            policy = (
                TimePolicy.objects.select_for_update().filter(pk=policy_revision_id).first()
                if policy_revision_id
                else None
            )
            if policy is None or policy.status != RevisionStatus.APPROVED:
                refuse(R4.TIME_POLICY_NOT_APPROVED, field="policy_revision_id")
            if not policy_is_implemented(policy):
                refuse(
                    R4.TIME_METHOD_NOT_APPROVED, field="policy_revision_id", detail="method not implemented"
                )
            values["policy_revision_id"] = policy.pk
        TimeStandard.objects.filter(pk=s.pk).update(
            status=target,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            decision_reason=note,
            updated_by_id=caller.user_id,
            **values,
        )
        s.refresh_from_db()
        _std_write(
            uow,
            "approve" if approve else "reject",
            "approved" if approve else "rejected",
            s,
            before={"status": StandardStatus.UNDER_REVIEW},
            reason=note,
            scope={**via_role(decision), "decision": DEC_011},
        )
    return s


def publish_standard(
    caller: Caller,
    standard_id: uuid.UUID,
    *,
    expected_version: int,
    effective_from_utc: dt.datetime | None = None,
    request_id: uuid.UUID | None = None,
) -> TimeStandard:
    """APPROVED -> PUBLISHED by a second person (publisher != approver, != maker); supersedes the previous
    published revision of the exact scope (one PUBLISHED per scope, DB UNIQUE)."""
    decision = authorize(caller, STD_PUBLISH)
    _closed_until_signed(standard_id)
    if effective_from_utc is not None and effective_from_utc.tzinfo is None:
        refuse(R4.INVALID, field="effective_from_utc")
    with unit_of_work(caller.context(request_id)) as uow:
        s = lock(TimeStandard, standard_id)
        check_version(s, expected_version)
        not_same(caller, s.decided_by_id, R4.PUBLISHER_IS_APPROVER, field="standard")
        not_same(caller, s.created_by_id, R4.APPROVER_IS_MAKER, field="standard")
        edge4(STANDARD, s.status, StandardStatus.PUBLISHED)
        op = OpcOperation.objects.get(pk=s.opc_operation_id)
        if not OpcRevision.objects.filter(pk=op.opc_revision_id, status=RevisionStatus.APPROVED).exists():
            refuse(R4.OPC_NOT_APPROVED, field="standard", detail="the operation's route is not approved")
        for old in TimeStandard.objects.select_for_update().filter(
            style_revision_id=s.style_revision_id,
            opc_operation_id=s.opc_operation_id,
            method_key=s.method_key,
            resource_config_hash=s.resource_config_hash,
            status=StandardStatus.PUBLISHED,
        ):
            TimeStandard.objects.filter(pk=old.pk).update(
                status=StandardStatus.SUPERSEDED, updated_by_id=caller.user_id
            )
            old.refresh_from_db()
            _std_write(
                uow,
                "supersede",
                "superseded",
                old,
                before={"status": StandardStatus.PUBLISHED},
                scope={"by": str(s.pk)},
            )
        TimeStandard.objects.filter(pk=s.pk).update(
            status=StandardStatus.PUBLISHED,
            published_by_id=caller.user_id,
            published_at=Now(),
            effective_from_utc=effective_from_utc or Now(),
            updated_by_id=caller.user_id,
        )
        s.refresh_from_db()
        _std_write(
            uow,
            "publish",
            "published",
            s,
            before={"status": StandardStatus.APPROVED},
            scope=via_role(decision),
        )
    return s


def flag_revalidation(
    caller: Caller,
    standard_id: uuid.UUID,
    *,
    reason: str,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> TimeStandard:
    """C-142: a published standard is marked for re-study (flag + reason, never cleared, never deleted)."""
    decision = authorize(caller, STD_APPROVE)
    note = reason4(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        s = lock(TimeStandard, standard_id)
        check_version(s, expected_version)
        if s.status != StandardStatus.PUBLISHED or s.revalidation_required:
            refuse(R4.STATE_NOT_ALLOWED, field="revalidation_required")
        TimeStandard.objects.filter(pk=s.pk).update(
            revalidation_required=True, revalidation_reason=note, updated_by_id=caller.user_id
        )
        s.refresh_from_db()
        _std_write(uow, "flag_revalidation", "revalidation_flagged", s, reason=note, scope=via_role(decision))
    return s


# ------------------------------------------------------------------------------------------- resolve
@dataclass(frozen=True)
class ResolvedStandard:
    """Five separate durations (minutes; ``None`` = not measured) - deliberately no total (TIME-02)."""

    standard_id: uuid.UUID
    standard_no: str
    revision_no: int
    output_uom: str | None
    person_min_per_unit: Decimal | None
    machine_min_per_unit: Decimal | None
    setup_person_min_per_batch: Decimal | None
    setup_machine_min_per_batch: Decimal | None
    wait_calendar_min: Decimal | None
    revalidation_required: bool


def find_published(
    *,
    style_revision_id: uuid.UUID,
    opc_operation_id: uuid.UUID,
    method_key: str | None = None,
    resource_config_hash: str | None = None,
) -> TimeStandard | None:
    """The PUBLISHED standard of the exact scope; ``None`` if absent or ambiguous (several methods /
    configurations published and the caller did not say which)."""
    qs = TimeStandard.objects.filter(
        style_revision_id=style_revision_id,
        opc_operation_id=opc_operation_id,
        status=StandardStatus.PUBLISHED,
    )
    if method_key is not None:
        qs = qs.filter(method_key=method_key)
    if resource_config_hash is not None:
        qs = qs.filter(resource_config_hash=resource_config_hash)
    rows = list(qs[:2])
    return rows[0] if len(rows) == 1 else None


def resolve_time_standard(
    caller: Caller,
    *,
    style_revision_id: uuid.UUID,
    opc_operation_id: uuid.UUID,
    method_key: str | None = None,
    resource_config_hash: str | None = None,
) -> ResolvedStandard:
    """TIME-01 / TC01 / TC18: a value only from a PUBLISHED standard of the exact scope, else
    ``NO_APPROVED_STANDARD`` (409) - never 0, never a family average, never a DRAFT / APPROVED value."""
    authorize(caller, STD_READ)
    s = find_published(
        style_revision_id=style_revision_id,
        opc_operation_id=opc_operation_id,
        method_key=method_key,
        resource_config_hash=resource_config_hash,
    )
    if s is None:
        refuse(
            R4.NO_APPROVED_STANDARD,
            field="opc_operation_id",
            detail="no published standard time of this exact scope",
        )
    return ResolvedStandard(
        s.pk,
        s.standard_no,
        s.revision_no,
        s.output_uom_id,
        s.std_person_min_per_unit,
        s.std_machine_min_per_unit,
        s.setup_person_min_per_batch,
        s.setup_machine_min_per_batch,
        s.wait_calendar_min,
        s.revalidation_required,
    )
