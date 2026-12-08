"""Technical packages (PHASE_03 / 03.3; page 17, C-91, C-92, DEC-063, STATE_TRANSITIONS 6.7).

create    -> DRAFT          engineering.package.manage; per style revision, revision_no = last + 1; the
                            PHASE_04+ items (BOM, OPC, QUALITY_SPEC, SAMPLE_APPROVAL) are added as
                            NOT_AVAILABLE_IN_PHASE_03 placeholders (C-92), never as fake content
add/remove item   DRAFT only (DB guard); a referenced revision must be APPROVED (a cliche revision also
                            customer-APPROVED and not DISPUTED, DEC-009); a PATTERN_DXF is the
                            CURRENT_APPROVED
                            pattern of the package's style revision
check     the problem list (codes only) - empty = ready
submit    DRAFT -> UNDER_REVIEW   no problem
approve   UNDER_REVIEW -> APPROVED   engineering.package.approve (fresh MFA, BA), approver != maker; check
                            again (a DISPUTED cliche or a superseded revision blocks)
reject    UNDER_REVIEW -> REJECTED   reason
release   APPROVED -> RELEASED   **locked**: DEC-063 REJECTED a tooling-only release; the release waits for
                            PHASE_04 (BOM / OPC). Always ``RULE_NOT_APPROVED`` «در دست ساخت — فاز ۴».
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db.models import Max
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.dbrules import db_rules
from platform_core.engine.errors import FieldError, NotFound
from platform_core.engine.uow import UnitOfWork, unit_of_work
from platform_core.product_identity.models import StyleRevision

from . import machines
from .common import (
    authorize,
    check_version,
    edge,
    lock,
    next_number,
    not_maker,
    optional_text,
    reason_text,
    record,
    via_role,
)
from .models import (
    PLACEHOLDER_ITEM_KINDS,
    ClicheRevision,
    ClicheStatus,
    CustomerApproval,
    DieRevision,
    DxfArtifact,
    DxfArtifactStatus,
    DxfPurpose,
    JigRevision,
    PackageItem,
    PackageItemAvailability,
    PackageItemKind,
    PackageStatus,
    RevisionStatus,
    SkivingRevision,
    TechnicalPackage,
)
from .refusals import PHASE_04_LOCK_FA, Reason, refuse

MANAGE: Final = "engineering.package.manage"
APPROVE: Final = "engineering.package.approve"
RELEASE: Final = "engineering.package.release"
PKG: Final = "engineering.package"
REVISION_KINDS: Final[dict[str, tuple[Any, str]]] = {
    PackageItemKind.DIE_REVISION: (DieRevision, "die_revision"),
    PackageItemKind.CLICHE_REVISION: (ClicheRevision, "cliche_revision"),
    PackageItemKind.JIG_REVISION: (JigRevision, "jig_revision"),
    PackageItemKind.SKIVING_REVISION: (SkivingRevision, "skiving_revision"),
}
# problem codes of :func:`package_problems` (stable; shown as a list, never as free text)
P_NO_PATTERN: Final = "PATTERN_DXF_MISSING"
P_PATTERN_NOT_CURRENT: Final = "PATTERN_DXF_NOT_CURRENT"
P_REVISION_NOT_APPROVED: Final = "REVISION_NOT_APPROVED"
P_CLICHE_CUSTOMER: Final = "CLICHE_CUSTOMER_NOT_APPROVED"
P_CLICHE_DISPUTED: Final = "CLICHE_DISPUTED"
P_NO_TOOL: Final = "NO_TOOL_REVISION"


def _write(uow: UnitOfWork, verb: str, event: str, p: TechnicalPackage, **kw: Any) -> None:
    record(
        uow,
        action=f"{PKG}.{verb}",
        resource_type=PKG,
        obj=p,
        event=f"{PKG}.{event}",
        payload={"id": str(p.pk), "package_no": p.package_no, "status": p.status},
        after={"status": p.status},
        **kw,
    )


def problem_errors(problems: list[dict[str, str]]) -> tuple[FieldError, ...]:
    """The problem list as ``Problem.errors[]`` entries (field = the item ref / kind, code = the problem)."""
    return tuple(FieldError(p.get("ref_id") or p.get("item_kind", ""), p["code"]) for p in problems)


def package_problems(package: TechnicalPackage) -> list[dict[str, str]]:
    problems: list[dict[str, str]] = []
    items = list(PackageItem.objects.filter(package=package).order_by("item_kind", "ref_id"))
    patterns = [i for i in items if i.item_kind == PackageItemKind.PATTERN_DXF]
    if not patterns:
        problems.append({"code": P_NO_PATTERN, "item_kind": PackageItemKind.PATTERN_DXF})
    for i in patterns:
        a = DxfArtifact.objects.get(pk=i.dxf_artifact_id or i.ref_id or uuid.UUID(int=0))
        if (
            a.status != DxfArtifactStatus.CURRENT_APPROVED
            or a.purpose != DxfPurpose.PATTERN
            or a.style_revision_id != package.style_revision_id
        ):
            problems.append({"code": P_PATTERN_NOT_CURRENT, "ref_id": str(i.ref_id)})
    tools = [i for i in items if i.item_kind in REVISION_KINDS]
    if not tools:
        problems.append({"code": P_NO_TOOL, "item_kind": "TOOL"})
    for i in tools:
        model, fk = REVISION_KINDS[PackageItemKind(i.item_kind)]
        rev = model.objects.get(pk=getattr(i, f"{fk}_id"))
        if rev.status != RevisionStatus.APPROVED:
            problems.append({"code": P_REVISION_NOT_APPROVED, "ref_id": str(i.ref_id)})
        if isinstance(rev, ClicheRevision):
            if rev.customer_approval != CustomerApproval.APPROVED:
                problems.append({"code": P_CLICHE_CUSTOMER, "ref_id": str(i.ref_id)})
            if rev.cliche.status == ClicheStatus.DISPUTED:
                problems.append({"code": P_CLICHE_DISPUTED, "ref_id": str(i.ref_id)})
    return problems


def check_package(caller: Caller, package_id: uuid.UUID) -> list[dict[str, str]]:
    authorize(caller, "engineering.package.read")
    p = TechnicalPackage.objects.filter(pk=package_id).first()
    if p is None:
        raise NotFound()
    return package_problems(p)


def create_package(
    caller: Caller, *, style_revision_id: uuid.UUID, request_id: uuid.UUID | None = None
) -> TechnicalPackage:
    authorize(caller, MANAGE)
    if not StyleRevision.objects.filter(pk=style_revision_id).exists():
        raise NotFound()
    with unit_of_work(caller.context(request_id)) as uow:
        sr = lock(StyleRevision, style_revision_id)
        last = TechnicalPackage.objects.filter(style_revision=sr).aggregate(m=Max("revision_no"))["m"] or 0
        with db_rules():
            p = TechnicalPackage.objects.create(
                package_no=next_number("tech_package"),
                style_revision=sr,
                revision_no=last + 1,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
            for kind in PLACEHOLDER_ITEM_KINDS:
                PackageItem.objects.create(
                    package=p,
                    item_kind=kind,
                    availability=PackageItemAvailability.NOT_AVAILABLE_IN_PHASE_03,
                    created_by_id=caller.user_id,
                )
        p.refresh_from_db()
        _write(uow, "create", "created", p, scope={"placeholders": len(PLACEHOLDER_ITEM_KINDS)})
    return p


def add_package_item(
    caller: Caller,
    package_id: uuid.UUID,
    *,
    item_kind: str,
    ref_id: uuid.UUID,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> PackageItem:
    authorize(caller, MANAGE)
    if item_kind not in PackageItemKind.values or item_kind in PLACEHOLDER_ITEM_KINDS:
        refuse(Reason.ITEM_KIND_INVALID, field="item_kind")
    with unit_of_work(caller.context(request_id)) as uow:
        p = lock(TechnicalPackage, package_id)
        check_version(p, expected_version)
        if p.status != PackageStatus.DRAFT:
            refuse(
                Reason.STATE_NOT_ALLOWED,
                field="status",
                detail="items change only while the package is DRAFT",
            )
        fields: dict[str, Any] = {}
        if item_kind == PackageItemKind.PATTERN_DXF:
            a = DxfArtifact.objects.filter(pk=ref_id).first()
            if a is None:
                raise NotFound()
            if (
                a.purpose != DxfPurpose.PATTERN
                or a.status != DxfArtifactStatus.CURRENT_APPROVED
                or a.style_revision_id != p.style_revision_id
            ):
                refuse(Reason.ARTIFACT_NOT_CURRENT, field="ref_id")
            fields["dxf_artifact"] = a
        else:
            model, fk = REVISION_KINDS[PackageItemKind(item_kind)]
            rev = model.objects.filter(pk=ref_id).first()
            if rev is None:
                raise NotFound()
            if rev.status != RevisionStatus.APPROVED:
                refuse(Reason.TOOL_REVISION_NOT_APPROVED, field="ref_id")
            if isinstance(rev, ClicheRevision):
                if rev.cliche.status == ClicheStatus.DISPUTED:
                    refuse(Reason.CLICHE_DISPUTED, field="ref_id")
                if rev.customer_approval != CustomerApproval.APPROVED:
                    refuse(Reason.CLICHE_CUSTOMER_NOT_APPROVED, field="ref_id")
            fields[fk] = rev
        if PackageItem.objects.filter(package=p, item_kind=item_kind, ref_id=ref_id).exists():
            refuse(Reason.DUPLICATE_ITEM, field="ref_id")
        with db_rules():
            item = PackageItem.objects.create(
                package=p,
                item_kind=item_kind,
                ref_id=ref_id,
                availability=PackageItemAvailability.REFERENCED,
                created_by_id=caller.user_id,
                **fields,
            )
            TechnicalPackage.objects.filter(pk=p.pk).update(updated_by_id=caller.user_id)
        p.refresh_from_db()
        _write(uow, "item_add", "item_added", p, scope={"item_kind": item_kind, "ref_id": str(ref_id)})
    return item


def remove_package_item(
    caller: Caller,
    package_id: uuid.UUID,
    *,
    item_id: uuid.UUID,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> TechnicalPackage:
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        p = lock(TechnicalPackage, package_id)
        check_version(p, expected_version)
        if p.status != PackageStatus.DRAFT:
            refuse(
                Reason.STATE_NOT_ALLOWED,
                field="status",
                detail="items change only while the package is DRAFT",
            )
        item = PackageItem.objects.filter(pk=item_id, package=p).first()
        if item is None:
            raise NotFound()
        if item.item_kind in PLACEHOLDER_ITEM_KINDS:
            refuse(
                Reason.ITEM_KIND_INVALID,
                field="item_id",
                detail="a later-phase placeholder stays in the package",
            )
        kind = item.item_kind
        with db_rules():
            item.delete()
            TechnicalPackage.objects.filter(pk=p.pk).update(updated_by_id=caller.user_id)
        p.refresh_from_db()
        _write(uow, "item_remove", "item_removed", p, scope={"item_kind": kind})
    return p


def submit_package(
    caller: Caller, package_id: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> TechnicalPackage:
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        p = lock(TechnicalPackage, package_id)
        check_version(p, expected_version)
        edge(machines.PACKAGE, p.status, PackageStatus.UNDER_REVIEW)
        problems = package_problems(p)
        if problems:
            refuse(Reason.PACKAGE_HAS_PROBLEMS, field="package", extra=problem_errors(problems))
        with db_rules():
            TechnicalPackage.objects.filter(pk=p.pk).update(
                status=PackageStatus.UNDER_REVIEW, submitted_at=Now(), updated_by_id=caller.user_id
            )
        p.refresh_from_db()
        _write(uow, "submit", "submitted", p, before={"status": "DRAFT"})
    return p


def decide_package(
    caller: Caller,
    package_id: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> TechnicalPackage:
    decision = authorize(caller, APPROVE)
    text = reason_text(reason) if not approve else optional_text(reason, max_len=1000, field="reason")
    target = PackageStatus.APPROVED if approve else PackageStatus.REJECTED
    with unit_of_work(caller.context(request_id)) as uow:
        p = lock(TechnicalPackage, package_id)
        check_version(p, expected_version)
        not_maker(caller, p.created_by_id, Reason.APPROVER_IS_MAKER, field="package")
        edge(machines.PACKAGE, p.status, target)
        if approve:
            problems = package_problems(p)
            if problems:
                refuse(Reason.PACKAGE_HAS_PROBLEMS, field="package", extra=problem_errors(problems))
        with db_rules():
            TechnicalPackage.objects.filter(pk=p.pk).update(
                status=target,
                decided_by_id=caller.user_id,
                decided_at=Now(),
                decision_reason=text,
                updated_by_id=caller.user_id,
            )
        p.refresh_from_db()
        _write(
            uow,
            "approve" if approve else "reject",
            "approved" if approve else "rejected",
            p,
            before={"status": "UNDER_REVIEW"},
            reason=text,
            scope=via_role(decision),
        )
    return p


def release_package(caller: Caller, package_id: uuid.UUID, **_kw: Any) -> TechnicalPackage:
    """DEC-063 REJECTED: no release before PHASE_04. Permission first (403 / 401), then always locked."""
    authorize(caller, RELEASE)
    if not TechnicalPackage.objects.filter(pk=package_id).exists():
        raise NotFound()
    refuse(
        Reason.PACKAGE_RELEASE_BLOCKED,
        field="package_id",
        detail="technical package release waits for PHASE_04 (BOM / OPC; DEC-063)",
        message_fa=PHASE_04_LOCK_FA,
    )
