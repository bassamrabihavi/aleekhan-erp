"""DEC-011 signed method sheet item 6: "a time may be reused for other styles in groups approved by
engineering" (control/decisions/DECISION_LOG.md 2026-12-24 11:33 UTC; migration 0064, matrix v6.4).

* A **style time group** is a revision (``group_code`` + ``revision_no``) with its member styles.
  Engineering (``engineering.style_time_group.manage``: engineering_officer) drafts and submits it; the head
  of engineering (``engineering.style_time_group.approve``: engineering_approver, fresh MFA, business
  approval) approves or rejects it; approver != maker (DB CHECK + engine). Approving a new revision
  supersedes the approved one of the same code. Every change writes one audit row and one outbox event
  (``engineering.style_time_group.*``). Approval is open only while DEC-011 is in the reviewed rule
  registry (else 409 RULE_NOT_APPROVED ``TIME_METHOD_NOT_APPROVED``).
* **Reuse** (:func:`find_reusable`): when the exact scope (style revision + operation) has no PUBLISHED
  standard, a PUBLISHED standard of another style revision stands in only when ALL of these hold:

  1. the two styles are members of the same APPROVED group (the same style's other revision counts: it
     is a member too);
  2. the two operations carry the same operation code - the stable key the OPC already uses: the
     ``operation_code`` of the operation template the OPC operation was created from. An operation
     without a template has no stable key and is never reused;
  3. no re-study cause of sheet item 8 applies (:func:`restudy_differences`): machine or tool (the
     resource requirements: class, quantity, concurrency and the die / jig / cliche revision), method
     (operation kind), number of people (min / max persons) and part shape (the PART node of the
     operation: pattern DXF bytes and die revision) are equal. A part shape that is not on record on
     either side cannot be shown equal, so it blocks reuse (safe side). Material is never compared (a
     material change alone needs no re-study). The output unit must also be the same (a time per piece is
     never a time per pair, DEC-058);
  4. exactly one source remains (per source style its newest style revision; two styles or two method
     variants that both qualify are ambiguous -> no value, never an average).

  The result carries the group and the source style revision; the UI labels it «زمان استاندارد گروه».
  PHASE_05 reads the source standard itself, so it is FIRM-eligible only when that standard is MEASURED and
  not flagged for re-study (``planning/apply._standards_firm``); an ESTIMATE source is never FIRM.
"""

from __future__ import annotations

import re
import uuid
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Final

from django.db.models import Max
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engine.rules import is_rule_approved
from platform_core.engine.uow import UnitOfWork, unit_of_work
from platform_core.product_identity.models import Style, StyleRevision

from .bom_models import BomNode, NodeKind
from .common import authorize, check_version, lock, via_role
from .machines import _machine
from .models import DxfArtifact, RevisionStatus
from .opc_models import OpcOperation, OpcResourceRequirement, OperationTemplate
from .phase04_common import edge4, not_same, reason4, record4, text
from .phase04_refusals import R4, refuse
from .time_models import (
    STYLE_TIME_GROUP_CODE_PATTERN,
    RestudyCause,
    StandardStatus,
    StyleTimeGroup,
    StyleTimeGroupMember,
    TimeStandard,
)

GROUP_READ: Final = "engineering.style_time_group.read"
GROUP_MANAGE: Final = "engineering.style_time_group.manage"
GROUP_APPROVE: Final = "engineering.style_time_group.approve"
GROUP_RES: Final = "engineering.style_time_group"
DEC_011: Final = "DEC-011"
MIN_MEMBERS: Final = 2
MAX_MEMBERS: Final = 200
OUTPUT_UNIT: Final = "OUTPUT_UNIT"  # not a re-study cause: a different unit makes the time incomparable
_CODE_RE: Final = re.compile(STYLE_TIME_GROUP_CODE_PATTERN)
# the 0064 lifecycle (= 0040 _REV_EDGES; test_phase04_style_time_groups pins the DB trigger arguments)
GROUP_EDGES: Final = (
    ">DRAFT",
    "DRAFT>SUBMITTED",
    "SUBMITTED>APPROVED",
    "SUBMITTED>REJECTED",
    "APPROVED>SUPERSEDED",
)
GROUP_MACHINE: Final = _machine("engineering_style_time_group.status", GROUP_EDGES)[0]


# ------------------------------------------------------------------------------------------- writes
def _write(uow: UnitOfWork, verb: str, event: str, g: StyleTimeGroup, **kw: Any) -> None:
    record4(
        uow,
        resource=GROUP_RES,
        verb=verb,
        event=event,
        obj=g,
        payload={
            "id": str(g.pk),
            "group_code": g.group_code,
            "revision_no": g.revision_no,
            "status": g.status,
            "member_count": StyleTimeGroupMember.objects.filter(group_id=g.pk).count(),
        },
        after={"status": g.status},
        **kw,
    )


def member_style_ids(group_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        StyleTimeGroupMember.objects.filter(group_id=group_id)
        .order_by("style_id")
        .values_list("style_id", flat=True)
    )


def create_group(
    caller: Caller,
    *,
    group_code: str,
    name_fa: str,
    style_ids: list[uuid.UUID],
    change_reason: str = "",
    request_id: uuid.UUID | None = None,
) -> StyleTimeGroup:
    """A DRAFT group revision with at least two distinct member styles. One open (DRAFT / SUBMITTED)
    revision per code; a later revision states why it changes."""
    authorize(caller, GROUP_MANAGE)
    code = text(group_code, field="group_code", max_len=32, required=True)
    if not _CODE_RE.fullmatch(code):
        refuse(
            R4.INVALID, field="group_code", detail="A-Z first, then A-Z, 0-9, '_' or '-' (2-32 characters)"
        )
    name = text(name_fa, field="name_fa", max_len=200, required=True)
    styles = sorted(set(style_ids))
    if len(styles) < MIN_MEMBERS:
        refuse(R4.REQUIRED, field="style_ids", detail="a group has at least two different styles")
    if len(styles) > MAX_MEMBERS:
        refuse(R4.INVALID, field="style_ids", detail=f"at most {MAX_MEMBERS} styles")
    if Style.objects.filter(pk__in=styles).count() != len(styles):
        refuse(R4.INVALID, field="style_ids", detail="an unknown style")
    with unit_of_work(caller.context(request_id)) as uow:
        same = StyleTimeGroup.objects.select_for_update().filter(group_code=code)
        if same.filter(status__in=(RevisionStatus.DRAFT, RevisionStatus.SUBMITTED)).exists():
            refuse(R4.OPEN_REVISION_EXISTS, field="group_code")
        last = same.aggregate(m=Max("revision_no"))["m"] or 0
        why = reason4(change_reason, field="change_reason") if last else ""
        parent = StyleTimeGroup.objects.filter(group_code=code, status=RevisionStatus.APPROVED).first()
        g = StyleTimeGroup.objects.create(
            group_code=code,
            name_fa=name,
            revision_no=last + 1,
            parent_revision=parent,
            change_reason=why,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        StyleTimeGroupMember.objects.bulk_create(
            [StyleTimeGroupMember(group=g, style_id=s, created_by_id=caller.user_id) for s in styles]
        )
        g.refresh_from_db()
        _write(uow, "create", "created", g, scope={"style_ids": [str(s) for s in styles]})
    return g


def submit_group(
    caller: Caller, group_id: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> StyleTimeGroup:
    authorize(caller, GROUP_MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        g = lock(StyleTimeGroup, group_id)
        check_version(g, expected_version)
        edge4(GROUP_MACHINE, g.status, RevisionStatus.SUBMITTED)
        StyleTimeGroup.objects.filter(pk=g.pk).update(
            status=RevisionStatus.SUBMITTED,
            submitted_by_id=caller.user_id,
            submitted_at=Now(),
            updated_by_id=caller.user_id,
        )
        g.refresh_from_db()
        _write(uow, "submit", "submitted", g, before={"status": RevisionStatus.DRAFT})
    return g


def decide_group(
    caller: Caller,
    group_id: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> StyleTimeGroup:
    """SUBMITTED -> APPROVED / REJECTED by the head of engineering (fresh MFA via the permission flag);
    never by the maker or the submitter. Approval supersedes the approved revision of the same code."""
    decision = authorize(caller, GROUP_APPROVE)
    if approve and not is_rule_approved(DEC_011):
        if not StyleTimeGroup.objects.filter(pk=group_id).exists():
            raise NotFound()
        refuse(
            R4.TIME_METHOD_NOT_APPROVED,
            field="style_time_group",
            detail="the time-study method sheet (DEC-011) is not in the reviewed rule registry",
        )
    note = reason4(reason) if not approve else text(reason, field="reason", max_len=1000)
    target = RevisionStatus.APPROVED if approve else RevisionStatus.REJECTED
    with unit_of_work(caller.context(request_id)) as uow:
        g = lock(StyleTimeGroup, group_id)
        check_version(g, expected_version)
        not_same(caller, g.created_by_id, R4.APPROVER_IS_MAKER, field="style_time_group")
        not_same(caller, g.submitted_by_id, R4.APPROVER_IS_MAKER, field="style_time_group")
        edge4(GROUP_MACHINE, g.status, target)
        if approve:
            for old in StyleTimeGroup.objects.select_for_update().filter(
                group_code=g.group_code, status=RevisionStatus.APPROVED
            ):
                StyleTimeGroup.objects.filter(pk=old.pk).update(
                    status=RevisionStatus.SUPERSEDED, updated_by_id=caller.user_id
                )
                old.refresh_from_db()
                _write(
                    uow,
                    "supersede",
                    "superseded",
                    old,
                    before={"status": RevisionStatus.APPROVED},
                    scope={"by": str(g.pk)},
                )
        StyleTimeGroup.objects.filter(pk=g.pk).update(
            status=target,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            decision_reason=note,
            updated_by_id=caller.user_id,
        )
        g.refresh_from_db()
        _write(
            uow,
            "approve" if approve else "reject",
            "approved" if approve else "rejected",
            g,
            before={"status": RevisionStatus.SUBMITTED},
            reason=note,
            scope={**via_role(decision), "decision": DEC_011},
        )
    return g


# ------------------------------------------------------------------------------------------- reuse
@dataclass(frozen=True)
class Reuse:
    """Why a standard of another style stands in: the approved group and the source scope."""

    style_time_group_id: uuid.UUID
    group_code: str
    source_style_revision_id: uuid.UUID
    source_opc_operation_id: uuid.UUID


def operation_code(op: OpcOperation) -> str | None:
    """The stable key of an OPC operation: the operation code of its template (``None`` = no template)."""
    if op.template_id is None:
        return None
    code = (
        OperationTemplate.objects.filter(pk=op.template_id).values_list("operation_code", flat=True).first()
    )
    return str(code) if code else None


def _tools(op: OpcOperation) -> list[tuple[str, ...]]:
    return sorted(
        (
            str(r.resource_class_id),
            str(r.quantity),
            str(r.concurrent),
            str(r.die_revision_id or ""),
            str(r.jig_revision_id or ""),
            str(r.cliche_revision_id or ""),
        )
        for r in OpcResourceRequirement.objects.filter(operation_id=op.pk)
    )


def part_shape(op: OpcOperation) -> tuple[str, str] | None:
    """The part shape on record for the operation: (pattern DXF SHA-256, die revision) of its PART node;
    ``None`` = no shape on record (no node, not a PART, neither pattern nor die)."""
    if op.bom_node_id is None:
        return None
    node = BomNode.objects.filter(pk=op.bom_node_id).first()
    if node is None or node.node_kind != NodeKind.PART:
        return None
    sha = ""
    if node.pattern_dxf_artifact_id is not None:
        sha = str(
            DxfArtifact.objects.filter(pk=node.pattern_dxf_artifact_id)
            .values_list("sha256", flat=True)
            .first()
            or ""
        )
    die = str(node.die_revision_id or "")
    if not sha and not die:
        return None
    return (sha, die)


def restudy_differences(source: OpcOperation, target: OpcOperation) -> list[str]:
    """DEC-011 item 8 between two operations: the re-study causes that differ (empty = the time may be
    reused). Material is never compared; a part shape not on record on either side counts as different
    (unverifiable); a different output unit is listed as ``OUTPUT_UNIT``."""
    out: list[str] = []
    if _tools(source) != _tools(target):
        out.append(RestudyCause.MACHINE_OR_TOOL)
    if source.op_kind != target.op_kind:
        out.append(RestudyCause.METHOD)
    if (source.min_persons, source.max_persons) != (target.min_persons, target.max_persons):
        out.append(RestudyCause.PERSON_COUNT)
    a, b = part_shape(source), part_shape(target)
    if a is None or b is None or a != b:
        out.append(RestudyCause.PART_SHAPE)
    if source.output_uom_id != target.output_uom_id:
        out.append(OUTPUT_UNIT)
    return out


def _groups_of(style_id: uuid.UUID) -> dict[uuid.UUID, list[StyleTimeGroup]]:
    """Member style -> the APPROVED groups it shares with ``style_id`` (sorted by code)."""
    groups = list(
        StyleTimeGroup.objects.filter(
            status=RevisionStatus.APPROVED,
            pk__in=StyleTimeGroupMember.objects.filter(style_id=style_id).values("group_id"),
        ).order_by("group_code")
    )
    shared: dict[uuid.UUID, list[StyleTimeGroup]] = defaultdict(list)
    by_id = {g.pk: g for g in groups}
    for gid, sid in StyleTimeGroupMember.objects.filter(group_id__in=list(by_id)).values_list(
        "group_id", "style_id"
    ):
        shared[sid].append(by_id[gid])
    for v in shared.values():
        v.sort(key=lambda g: g.group_code)
    return shared


def find_reusable(
    *,
    style_revision_id: uuid.UUID,
    opc_operation_id: uuid.UUID,
    method_key: str | None = None,
    resource_config_hash: str | None = None,
) -> tuple[TimeStandard, Reuse] | None:
    """The one PUBLISHED standard of another style revision that the target scope may reuse (module docstring,
    rules 1-4), else ``None``. Never an average, never a guess."""
    if not is_rule_approved(DEC_011):
        return None
    target = OpcOperation.objects.filter(pk=opc_operation_id).first()
    if target is None:
        return None
    code = operation_code(target)
    style_id = StyleRevision.objects.filter(pk=style_revision_id).values_list("style_id", flat=True).first()
    if code is None or style_id is None:
        return None
    shared = _groups_of(style_id)
    if not shared:
        return None
    qs = TimeStandard.objects.filter(
        status=StandardStatus.PUBLISHED,
        style_revision__style_id__in=list(shared),
        opc_operation__template__operation_code=code,
    ).exclude(style_revision_id=style_revision_id)
    if method_key is not None:
        qs = qs.filter(method_key=method_key)
    if resource_config_hash is not None:
        qs = qs.filter(resource_config_hash=resource_config_hash)
    passing: list[tuple[TimeStandard, StyleRevision]] = []
    for s in qs.order_by("id"):
        source = OpcOperation.objects.get(pk=s.opc_operation_id)
        if restudy_differences(source, target):
            continue
        passing.append((s, StyleRevision.objects.get(pk=s.style_revision_id)))
    if not passing:
        return None
    # per source style: its newest style revision only; then exactly one standard must remain
    newest: dict[uuid.UUID, int] = {}
    for _s, sr in passing:
        newest[sr.style_id] = max(newest.get(sr.style_id, 0), sr.revision_no)
    left = [(s, sr) for s, sr in passing if sr.revision_no == newest[sr.style_id]]
    if len(left) != 1:
        return None
    s, sr = left[0]
    group = shared[sr.style_id][0]
    return s, Reuse(group.pk, group.group_code, sr.pk, s.opc_operation_id)
