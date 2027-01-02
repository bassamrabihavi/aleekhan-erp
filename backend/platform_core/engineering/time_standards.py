"""Time policy (method sheet), standard-time revisions and their resolution (PHASE_04 / 04.3; TIME-01,
TIME-02, TC01, TC18, TC19, TC21; INV-04-10, INV-04-12, INV-04-13; STATE_TRANSITIONS 7.6; C-112 ... C-118).

Decision applied: DEC-011 (a) APPROVED (employer 2026-12-17) and the **method sheet signed** by Engineering
and Production (1405/10/03, delivered 2026-12-24 11:33 UTC; the eight items are ``time_method.py``). DEC-011
is in the reviewed rule registry (``engine/rules.py``), so policy approval and standard approval /
publication are open; removing that line closes them again (``RULE_NOT_APPROVED``
``TIME_METHOD_NOT_APPROVED``).

* The **time policy** is the signed sheet as data. Engineering drafts and submits it; a policy whose
  rating is not ``UNRATED`` is refused at once (``RATING_NOT_ALLOWED``, item 3); submit and approval need it
  to equal the signed sheet field by field (sampling 3 / 3, median, unrated, % of basic time with seated 5 %,
  standing 7 %, heavy or hot 7 %, re-study causes) - otherwise ``TIME_METHOD_NOT_APPROVED``. Approver !=
  maker.
* A **standard** is drafted only from a CLOSED study (values from observations only, C-112): per duration the
  median of the included observations is the basic time (item 2, unrated); the person durations get the
  allowance of the drafted ``allowance_class`` (item 4, the fraction stored with the standard); machine and
  wait keep the basic time. ``basis`` MEASURED needs, per measured duration, at least 3 included measurements
  from 3 different study-local operator numbers (item 1; a wait only the 3 measurements) - otherwise
  ``SAMPLE_RULE_NOT_MET``; ``basis`` ESTIMATE (item 7) stores any sample with the label «تخمین»; it is never
  a FIRM delivery commitment (PHASE_05 snapshot / apply) and never supersedes a published MEASURED standard
  (``ESTIMATE_CANNOT_REPLACE_MEASURED``).
* Draft -> UNDER_REVIEW (maker) -> APPROVED (``engineering.time_standard.approve``: the head of
  engineering, item 5; fresh MFA, BA; approver != maker; needs the APPROVED policy = the signed sheet and its
  allowance fraction for the standard's class; the study's live included sample set must still hash to the
  stored ``sample_set_hash`` - otherwise ``STANDARD_SAMPLE_STALE``, REV-0422; a MEASURED standard re-checks
  the sampling rule) -> PUBLISHED (``engineering.time_standard.publish``: planning, matrix v6.3 / 0062 =
  planning_manager; publisher != approver and != maker; the operation's OPC revision must be APPROVED; the
  previous published revision of the same scope is superseded). Nothing is automatic.
* Re-study (item 8): :func:`flag_revalidation` names its cause (machine or tool, method, number of
  people, part shape); a material change alone is refused (``MATERIAL_CHANGE_NEEDS_NO_RESTUDY``). Approving a
  new revision of a die / jig / cliche flags every published standard of an operation that requires the
  superseded revision (:func:`flag_for_tool_change`, cause MACHINE_OR_TOOL, same transaction). A flagged
  standard stays resolvable (values unchanged, the flag is returned) but PHASE_05 never makes it FIRM.
* :func:`resolve_time_standard` returns a value only for a PUBLISHED standard of the **exact** scope (style
  revision + operation [+ method + resource configuration]); otherwise ``NO_APPROVED_STANDARD`` - never 0,
  never a family or neighbour average (TIME-01, TC01, TC18). The five durations are returned as separate
  fields; there is no total (TIME-02).
* DEC-011 item 6 (migration 0064): when the exact scope has no published standard at all,
  :func:`find_for_operation` may return the published standard of another style of an APPROVED style
  time group (same operation code, no re-study cause; ``time_groups.py``); the resolution carries
  ``reuse``.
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
from .opc_models import OpcOperation, OpcResourceRequirement, OpcRevision
from .phase04_common import edge4, next_number4, not_same, reason4, record4, sha256_of, text
from .phase04_machines import STANDARD, TIME_POLICY
from .phase04_refusals import R4, refuse
from .time_groups import Reuse, find_reusable
from .time_method import (
    ALLOWANCE,
    UNRATED,
    allowance_table,
    policy_matches_sheet,
    policy_mismatches,
    sampling_shortfall,
    with_allowance,
)
from .time_models import (
    TIME_POLICY_CODE,
    AllowanceBasis,
    AllowanceClass,
    CentreMethod,
    RestudyCause,
    StandardBasis,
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
    """A DRAFT method sheet (the employer's answer typed in, never invented). One open draft at a time; it
    must equal the signed DEC-011 sheet (``TIME_METHOD_NOT_APPROVED`` otherwise; a rating:
    ``RATING_NOT_ALLOWED``)."""
    authorize(caller, POLICY_MANAGE)
    if centre_method is not None and centre_method not in CentreMethod.values:
        refuse(R4.INVALID, field="centre_method")
    if allowance_basis is not None and allowance_basis not in AllowanceBasis.values:
        refuse(R4.INVALID, field="allowance_basis")
    if decision_id and not _DECISION_RE.fullmatch(decision_id):
        refuse(R4.INVALID, field="decision_id")
    if rating_method.strip() and rating_method.strip() != UNRATED:
        refuse(
            R4.RATING_NOT_ALLOWED,
            field="rating_method",
            detail="times are unrated: no operator rating factor (DEC-011 signed sheet, item 3)",
        )
    # a draft cannot be edited: one that differs from the signed sheet is refused at once (it could never be
    # submitted and would block the next draft)
    _refuse_mismatch(
        policy_mismatches(
            decision_id=decision_id,
            sampling_rule=sampling_rule or {},
            centre_method=centre_method,
            rating_method=rating_method.strip(),
            allowance_basis=allowance_basis,
            allowance_rows=allowance_rows or [],
            impact_rules=impact_rules or {},
        )
    )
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
        _equals_signed_sheet(p)
        TimePolicy.objects.filter(pk=p.pk).update(
            status=RevisionStatus.SUBMITTED,
            submitted_by_id=caller.user_id,
            submitted_at=Now(),
            updated_by_id=caller.user_id,
        )
        p.refresh_from_db()
        _policy_write(uow, "submit", "submitted", p, before={"status": RevisionStatus.DRAFT})
    return p


def _equals_signed_sheet(p: TimePolicy) -> None:
    """DEC-011: a policy is submitted / approved only as the signed sheet (field by field)."""
    _refuse_mismatch(
        policy_mismatches(
            decision_id=p.decision_id,
            sampling_rule=p.sampling_rule if isinstance(p.sampling_rule, dict) else {},
            centre_method=p.centre_method,
            rating_method=p.rating_method,
            allowance_basis=p.allowance_basis,
            allowance_rows=p.allowance_rows if isinstance(p.allowance_rows, list) else [],
            impact_rules=p.impact_rules if isinstance(p.impact_rules, dict) else {},
        )
    )


def _refuse_mismatch(bad: list[str]) -> None:
    if bad:
        refuse(
            R4.TIME_METHOD_NOT_APPROVED,
            field=f"policy.{bad[0]}",
            detail="the policy differs from the signed DEC-011 method sheet",
        )


def decide_time_policy(
    caller: Caller,
    policy_id: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> TimePolicy:
    """Reject any time; approve only while DEC-011 is in the reviewed rule registry (the signed method sheet)
    and only a policy that equals the signed sheet."""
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
    with unit_of_work(caller.context(request_id)) as uow:
        p = lock(TimePolicy, policy_id)
        check_version(p, expected_version)
        not_same(caller, p.created_by_id, R4.APPROVER_IS_MAKER, field="policy")
        edge4(TIME_POLICY, p.status, target)
        if approve:
            _equals_signed_sheet(p)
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
    """The only method this engine computes: the signed DEC-011 sheet (median, UNRATED, % of basic time with
    the three signed allowance rows, sampling 3 / 3)."""
    return policy_matches_sheet(p)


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


def _sample_rule(samples: list[dict[str, Decimal | None]], obs: list[Any], *, field: str) -> None:
    """DEC-011 item 1 for a MEASURED standard: >= 3 included measurements from >= 3 operators per duration."""
    short = sampling_shortfall(samples, [o.operator_no for o in obs])
    if short:
        name = sorted(short)[0]
        refuse(
            R4.SAMPLE_RULE_NOT_MET,
            field=f"{field}.{name}",
            detail=(
                "a measured standard needs at least 3 valid measurements from 3 different operators per "
                "duration (DEC-011 item 1); store it as an ESTIMATE instead"
            ),
        )


def draft_standard(
    caller: Caller,
    *,
    study_id: uuid.UUID,
    method_key: str,
    allowance_class: str = "",
    basis: str = StandardBasis.MEASURED,
    change_reason: str = "",
    request_id: uuid.UUID | None = None,
) -> TimeStandard:
    """A DRAFT standard of the study's exact scope: per measured duration the median of the included
    observations (basic time, unrated) and, for the person durations, the signed allowance of
    ``allowance_class`` (unmeasured stays NULL = unknown, never 0). ``basis`` MEASURED needs the sampling
    rule; ESTIMATE stores any sample, labelled «تخمین». One open (DRAFT / UNDER_REVIEW) revision per scope."""
    authorize(caller, STD_MANAGE)
    method = text(method_key, field="method_key", max_len=64, required=True)
    if not allowance_class:
        refuse(
            R4.REQUIRED, field="allowance_class", detail="seated, standing or heavy / hot (DEC-011 item 4)"
        )
    if allowance_class not in AllowanceClass.values:
        refuse(R4.INVALID, field="allowance_class")
    if basis not in StandardBasis.values:
        refuse(R4.INVALID, field="basis")
    fraction = ALLOWANCE[allowance_class]
    st = TimeStudy.objects.filter(pk=study_id).first()
    if st is None:
        raise NotFound()
    if st.status != StudyStatus.CLOSED:
        refuse(R4.STUDY_NOT_CLOSED, field="study_id")
    samples, obs = study_sample(st)
    if not obs:
        refuse(R4.STUDY_HAS_NO_SAMPLE, field="study_id")
    if basis == StandardBasis.MEASURED:
        _sample_rule(samples, obs, field="study_id")
    stats = statistics(samples)
    basic: dict[str, Decimal | None] = {}
    for d in FIELDS:
        measured = [v for v in (row[d] for row in samples) if v is not None]
        basic[d] = median(measured) if measured else None
    if all(v is None for v in basic.values()):
        refuse(R4.STUDY_HAS_NO_SAMPLE, field="study_id", detail="no duration was measured")
    allowed = with_allowance(basic, fraction)
    values: dict[str, Decimal | None] = {}
    for d, col in FIELDS.items():
        v = allowed[d]
        values[col] = None if v is None else v.quantize(_MIN, rounding=ROUND_HALF_EVEN)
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
            basis=basis,
            allowance_class=allowance_class,
            allowance_fraction=fraction,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
            **scope,
            **values,
        )
        s.refresh_from_db()
        _std_write(
            uow,
            "draft",
            "drafted",
            s,
            scope={
                "sample_count": len(obs),
                "study_id": str(st.pk),
                "basis": basis,
                "allowance_class": allowance_class,
                "allowance_fraction": str(fraction),
            },
        )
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


def _allowance_of_policy(s: TimeStandard, policy: TimePolicy) -> None:
    """DEC-011 item 4: the standard carries an allowance class and exactly the policy's fraction for it (a
    draft from before the signed sheet has none: draft a new revision)."""
    if not s.allowance_class or s.allowance_fraction is None:
        refuse(
            R4.REQUIRED,
            field="allowance_class",
            detail="the draft has no allowance class (DEC-011 item 4); draft a new revision",
        )
    table = allowance_table(policy.allowance_rows if isinstance(policy.allowance_rows, list) else []) or {}
    if table.get(s.allowance_class) != s.allowance_fraction:
        refuse(
            R4.TIME_METHOD_NOT_APPROVED,
            field="allowance_class",
            detail="the standard's allowance differs from the approved policy",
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
                    R4.TIME_METHOD_NOT_APPROVED,
                    field="policy_revision_id",
                    detail="the policy differs from the signed DEC-011 method sheet",
                )
            _allowance_of_policy(s, policy)
            if s.basis == StandardBasis.MEASURED:
                samples, obs = study_sample(TimeStudy.objects.get(pk=s.study_id))
                _sample_rule(samples, obs, field="standard")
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
        published = list(
            TimeStandard.objects.select_for_update().filter(
                style_revision_id=s.style_revision_id,
                opc_operation_id=s.opc_operation_id,
                method_key=s.method_key,
                resource_config_hash=s.resource_config_hash,
                status=StandardStatus.PUBLISHED,
            )
        )
        if s.basis == StandardBasis.ESTIMATE and any(o.basis == StandardBasis.MEASURED for o in published):
            refuse(
                R4.ESTIMATE_CANNOT_REPLACE_MEASURED,
                field="standard",
                detail="an estimate never supersedes a published measured standard (DEC-011 item 7)",
            )
        for old in published:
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
            scope={**via_role(decision), "basis": s.basis},
        )
    return s


def _restudy_cause(cause: str) -> str:
    if cause in ("MATERIAL", "MATERIAL_ONLY"):
        refuse(
            R4.MATERIAL_CHANGE_NEEDS_NO_RESTUDY,
            field="cause",
            detail="a change of material alone needs no re-study (DEC-011 item 8)",
        )
    if not cause:
        refuse(R4.REQUIRED, field="cause")
    if cause not in RestudyCause.values:
        refuse(R4.INVALID, field="cause")
    return cause


def _mark(uow: UnitOfWork, s: TimeStandard, *, cause: str, note: str, user_id: Any, scope: Any) -> None:
    TimeStandard.objects.filter(pk=s.pk).update(
        revalidation_required=True,
        revalidation_reason=note,
        revalidation_cause=cause,
        updated_by_id=user_id,
    )
    s.refresh_from_db()
    _std_write(
        uow,
        "flag_revalidation",
        "revalidation_flagged",
        s,
        reason=note,
        scope={**scope, "cause": cause},
    )


def flag_revalidation(
    caller: Caller,
    standard_id: uuid.UUID,
    *,
    reason: str,
    expected_version: int,
    cause: str = "",
    request_id: uuid.UUID | None = None,
) -> TimeStandard:
    """C-142 / DEC-011 item 8: a published standard is marked for re-study with its cause (machine or tool,
    method, number of people, part shape) and a reason - never cleared, never deleted; a material change
    alone is refused."""
    decision = authorize(caller, STD_APPROVE)
    note = reason4(reason)
    why = _restudy_cause(cause)
    with unit_of_work(caller.context(request_id)) as uow:
        s = lock(TimeStandard, standard_id)
        check_version(s, expected_version)
        if s.status != StandardStatus.PUBLISHED or s.revalidation_required:
            refuse(R4.STATE_NOT_ALLOWED, field="revalidation_required")
        _mark(uow, s, cause=why, note=note, user_id=caller.user_id, scope=via_role(decision))
    return s


# tool kind of ``engineering/tools.py`` -> the resource-requirement column that names its revision
TOOL_REQUIREMENT_FIELD: Final = {"die": "die_revision", "jig": "jig_revision", "cliche": "cliche_revision"}
_TOOL_FA: Final = {"die": "قالب", "jig": "جیگ", "cliche": "کلیشه"}


def flag_for_tool_change(uow: UnitOfWork, *, kind: str, old_revision_id: uuid.UUID, user_id: Any) -> int:
    """DEC-011 item 8, inside the approval of a new die / jig / cliche revision (the caller's transaction):
    every PUBLISHED standard of an operation that requires the superseded revision is flagged for re-study
    (MACHINE_OR_TOOL). Returns the number flagged; already flagged standards are left as they are."""
    col = TOOL_REQUIREMENT_FIELD.get(kind)
    if col is None:
        return 0
    ops = OpcResourceRequirement.objects.filter(**{f"{col}_id": old_revision_id}).values_list(
        "operation_id", flat=True
    )
    n = 0
    for s in (
        TimeStandard.objects.select_for_update()
        .filter(opc_operation_id__in=list(ops), status=StandardStatus.PUBLISHED, revalidation_required=False)
        .order_by("id")
    ):
        _mark(
            uow,
            s,
            cause=RestudyCause.MACHINE_OR_TOOL,
            note=f"نسخه جدید {_TOOL_FA[kind]} تأیید شد؛ زمان این عملیات باید دوباره مطالعه شود",
            user_id=user_id,
            scope={"tool_kind": kind, "superseded_revision_id": str(old_revision_id), "automatic": True},
        )
        n += 1
    return n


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
    basis: str = StandardBasis.MEASURED
    # DEC-011 item 6 (``time_groups``): set when the value is a published standard of another style of an
    # APPROVED style time group (UI label «زمان استاندارد گروه»)
    reuse: Reuse | None = None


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


def find_for_operation(
    *,
    style_revision_id: uuid.UUID,
    opc_operation_id: uuid.UUID,
    method_key: str | None = None,
    resource_config_hash: str | None = None,
) -> tuple[TimeStandard, Reuse | None] | None:
    """The PUBLISHED standard of the exact scope; when the exact scope has none at all, the one standard of
    another style of an APPROVED style time group that the operation may reuse (DEC-011 item 6,
    :func:`time_groups.find_reusable`); else ``None``. Two published variants of the exact scope stay
    ambiguous (no fall-back to a group)."""
    exact = find_published(
        style_revision_id=style_revision_id,
        opc_operation_id=opc_operation_id,
        method_key=method_key,
        resource_config_hash=resource_config_hash,
    )
    if exact is not None:
        return exact, None
    qs = TimeStandard.objects.filter(
        style_revision_id=style_revision_id,
        opc_operation_id=opc_operation_id,
        status=StandardStatus.PUBLISHED,
    )
    if method_key is not None:
        qs = qs.filter(method_key=method_key)
    if resource_config_hash is not None:
        qs = qs.filter(resource_config_hash=resource_config_hash)
    if qs.exists():
        return None
    found = find_reusable(
        style_revision_id=style_revision_id,
        opc_operation_id=opc_operation_id,
        method_key=method_key,
        resource_config_hash=resource_config_hash,
    )
    if found is None:
        return None
    return found[0], found[1]


def resolve_time_standard(
    caller: Caller,
    *,
    style_revision_id: uuid.UUID,
    opc_operation_id: uuid.UUID,
    method_key: str | None = None,
    resource_config_hash: str | None = None,
) -> ResolvedStandard:
    """TIME-01 / TC01 / TC18: a value only from a PUBLISHED standard of the exact scope - or, DEC-011 item 6,
    of another style of an APPROVED style time group under the reuse rules (``reuse`` set) - else
    ``NO_APPROVED_STANDARD`` (409) - never 0, never a family average, never a DRAFT / APPROVED value."""
    authorize(caller, STD_READ)
    found = find_for_operation(
        style_revision_id=style_revision_id,
        opc_operation_id=opc_operation_id,
        method_key=method_key,
        resource_config_hash=resource_config_hash,
    )
    if found is None:
        refuse(
            R4.NO_APPROVED_STANDARD,
            field="opc_operation_id",
            detail="no published standard time of this exact scope",
        )
    s, reuse = found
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
        s.basis,
        reuse,
    )
