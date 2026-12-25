"""Dies, cliches, jigs, skiving plans and their revisions (PHASE_03 / 03.3; ENG-03, DIE-01..06, CLI-01..04,
INV-03-03 / 09, STATE_TRANSITIONS 6.3-6.5).

Tool revision machine (same for the four kinds)::

    create   -> DRAFT              <kind>.manage; parent = the tool's current APPROVED revision (never
    edited);
                                   a later revision states why it changes; a revision whose parent is
                                   referenced
                                   by a RELEASED package needs an APPROVED change request (ECR, 6.6)
    submit   DRAFT -> SUBMITTED    <kind>.manage; required content (die: DXF of purpose DIE; jig: JIG +
    PATTERN
                                   DXF; skiving: >= 1 region)
    approve  SUBMITTED -> APPROVED <kind>.approve (fresh MFA, BA): approver != maker; the parent must still
    be the
                                   current revision (``STALE_PARENT``); the previous APPROVED revision becomes
                                   SUPERSEDED in the same transaction (ENG-03: it is never changed
                                   otherwise); the
                                   tool becomes ACTIVE with the new current revision; an APPROVED ECR on the
                                   old
                                   revision becomes IMPLEMENTED; a cliche revision waits for Commercial
                                   (customer approval PENDING, C-88)
    reject   SUBMITTED -> REJECTED <kind>.approve, approver != maker, reason (a correction is a new revision)

A DISPUTED cliche (DEC-009) or a DISPUTED / RETIRED die is never approved here: the dispute is resolved first
(``cliches.resolve_cliche_conflict``). Skiving regions keep the F label and the thickness in separate fields
and
are never converted (DEC-065 OPEN: :func:`f_label_to_thickness` is refused with RULE_NOT_APPROVED).
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Final

from django.db.models import Max, Q
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.dbrules import db_rules
from platform_core.engine.errors import NotFound
from platform_core.engine.state import StateMachine
from platform_core.engine.uow import UnitOfWork, unit_of_work
from platform_core.product_identity.models import Product, Style, StyleRevision
from platform_core.schema_common import ProvenanceKind

from . import machines
from .common import (
    authorize,
    check_version,
    dimension,
    edge,
    lock,
    not_maker,
    optional_text,
    reason_text,
    record,
    via_role,
)
from .mirror import advance_candidates
from .models import (
    CandidateStatus,
    Cliche,
    ClicheRevision,
    ClicheStatus,
    CompatibilityStatus,
    CustomerApproval,
    Die,
    DieCompatibility,
    DieMaterial,
    DieRevision,
    DieStatus,
    DimUnit,
    DxfArtifact,
    DxfArtifactStatus,
    DxfPurpose,
    EcrStatus,
    EngineeringChangeRequest,
    Jig,
    JigRevision,
    PackageItem,
    PackageStatus,
    RevisionStatus,
    SkivingPlan,
    SkivingRegion,
    SkivingRevision,
    ToolStatus,
)
from .refusals import Reason, refuse

CLICHE_CODE_RE: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,31}")
MAX_REGIONS: Final = 200


@dataclass(frozen=True)
class ToolSpec:
    kind: str  # die / cliche / jig / skiving
    tool_kind: str  # ToolKind value
    tool_model: Any
    rev_model: Any
    owner: str  # FK of the revision to its tool
    manage: str
    approve: str
    tool_machine: StateMachine
    tool_resource: str
    rev_resource: str
    ecr_kind: str


SPECS: Final[Mapping[str, ToolSpec]] = {
    "die": ToolSpec(
        "die",
        "DIE",
        Die,
        DieRevision,
        "die",
        "engineering.die.manage",
        "engineering.die.approve",
        machines.DIE,
        "engineering.die",
        "engineering.die_revision",
        "DIE_REVISION",
    ),
    "cliche": ToolSpec(
        "cliche",
        "CLICHE",
        Cliche,
        ClicheRevision,
        "cliche",
        "engineering.cliche.manage",
        "engineering.cliche.approve",
        machines.CLICHE,
        "engineering.cliche",
        "engineering.cliche_revision",
        "CLICHE_REVISION",
    ),
    "jig": ToolSpec(
        "jig",
        "JIG",
        Jig,
        JigRevision,
        "jig",
        "engineering.jig.manage",
        "engineering.jig.approve",
        machines.JIG,
        "engineering.jig",
        "engineering.jig_revision",
        "JIG_REVISION",
    ),
    "skiving": ToolSpec(
        "skiving",
        "SKIVING",
        SkivingPlan,
        SkivingRevision,
        "skiving_plan",
        "engineering.skiving.manage",
        "engineering.skiving.approve",
        machines.SKIVING_PLAN,
        "engineering.skiving_plan",
        "engineering.skiving_revision",
        "SKIVING_REVISION",
    ),
}
# package item / fabrication FK of each revision kind
REVISION_ITEM_FIELD: Final = {
    "die": "die_revision",
    "cliche": "cliche_revision",
    "jig": "jig_revision",
    "skiving": "skiving_revision",
}


def spec(kind: str) -> ToolSpec:
    if kind not in SPECS:
        refuse(Reason.INVALID, field="tool_kind")
    return SPECS[kind]


def f_label_to_thickness(_f_label: str) -> Decimal:
    """DEC-065 (OPEN): the F number -> thickness table is not decided; the engine never converts."""
    refuse(
        Reason.SKIVING_F_CONVERSION_NOT_DECIDED,
        field="target_f_label",
        detail="the F label -> thickness table is not approved (DEC-065)",
    )


# ------------------------------------------------------------------------------------------------ views
def _tool_payload(t: Any) -> dict[str, Any]:
    return {"id": str(t.pk), "status": t.status}


def _rev_payload(s: ToolSpec, r: Any) -> dict[str, Any]:
    return {
        "id": str(r.pk),
        "tool_id": str(getattr(r, f"{s.owner}_id")),
        "revision_no": r.revision_no,
        "status": r.status,
    }


def _rev_view(r: Any) -> dict[str, Any]:
    out = {"status": r.status, "revision_no": r.revision_no}
    if isinstance(r, ClicheRevision):
        out["customer_approval"] = r.customer_approval
    return out


def _tool_write(uow: UnitOfWork, s: ToolSpec, verb: str, event: str, t: Any, **kw: Any) -> None:
    record(
        uow,
        action=f"{s.tool_resource}.{verb}",
        resource_type=s.tool_resource,
        obj=t,
        event=f"{s.tool_resource}.{event}",
        payload=_tool_payload(t),
        after={"status": t.status},
        **kw,
    )


def _rev_write(uow: UnitOfWork, s: ToolSpec, verb: str, r: Any, **kw: Any) -> None:
    past = {
        "create": "created",
        "submit": "submitted",
        "approve": "approved",
        "reject": "rejected",
        "supersede": "superseded",
    }[verb]
    record(
        uow,
        action=f"{s.rev_resource}.{verb}",
        resource_type=s.rev_resource,
        obj=r,
        event=f"{s.rev_resource}.{past}",
        payload=_rev_payload(s, r),
        after=_rev_view(r),
        **kw,
    )


# ----------------------------------------------------------------------------------------- tool identity
def create_die(
    caller: Caller,
    *,
    die_name: str,
    material: str,
    product_id: uuid.UUID | None = None,
    description_fa: str = "",
    request_id: uuid.UUID | None = None,
) -> Die:
    """A DRAFT die created in the system (SYS provenance; wood / metal required for its future code,
    DEC-008)."""
    authorize(caller, SPECS["die"].manage)
    with unit_of_work(caller.context(request_id)) as uow:
        d = new_die(
            uow, caller, die_name=die_name, material=material, product_id=product_id, desc=description_fa
        )
    return d


def new_die(
    uow: UnitOfWork,
    caller: Caller,
    *,
    die_name: str,
    material: str,
    product_id: uuid.UUID | None,
    desc: str = "",
) -> Die:
    """Insert + audit of a DRAFT die inside an open unit of work (also used by the candidate triage)."""
    name = optional_text(die_name, max_len=200, field="die_name")
    if not name:
        refuse(Reason.REQUIRED, field="die_name")
    if material not in DieMaterial.values:
        refuse(Reason.REQUIRED if not material else Reason.INVALID, field="material")
    if product_id is not None and not Product.objects.filter(pk=product_id).exists():
        raise NotFound()
    with db_rules():
        d = Die.objects.create(
            die_name=name,
            material=material,
            product_id=product_id,
            description_fa=optional_text(desc, max_len=2000, field="description_fa"),
            provenance_kind=ProvenanceKind.SYS,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
    d.refresh_from_db()
    _tool_write(uow, SPECS["die"], "create", "created", d)
    return d


def _cliche_code(value: Any) -> str:
    code = value.strip() if isinstance(value, str) else ""
    if not CLICHE_CODE_RE.fullmatch(code):
        refuse(Reason.CLICHE_CODE_FORMAT, field="cliche_code")
    return code


def cliche_code_taken(code: str, *, exclude: Sequence[uuid.UUID] = ()) -> bool:
    """A live (not RETIRED) cliche already carries this code (case-insensitive)."""
    return (
        Cliche.objects.filter(cliche_code__iexact=code)
        .exclude(status=ClicheStatus.RETIRED)
        .exclude(pk__in=list(exclude))
        .exists()
    )


def _cm_pair(length_cm: Any, width_cm: Any) -> dict[str, Any]:
    length = dimension(length_cm, field="length_cm")
    width = dimension(width_cm, field="width_cm")
    if (length is None) != (width is None):
        refuse(Reason.REQUIRED, field="width_cm" if width is None else "length_cm")
    if length is None or width is None:
        return {}
    return {"length_mm": length * 10, "width_mm": width * 10, "source_length": length, "source_width": width}


def create_cliche(
    caller: Caller,
    *,
    cliche_code: str,
    brand_label: str,
    brand_id: uuid.UUID | None = None,
    abbreviation: str = "",
    model_label: str = "",
    size_label: str = "",
    length_cm: Any = None,
    width_cm: Any = None,
    request_id: uuid.UUID | None = None,
) -> Cliche:
    """A DRAFT cliche (C-87: alphanumeric code, never Code14). A code that a live cliche already has is
    refused
    (DEC-009: ACTIVE codes are unique; a second physical cliche gets a new distinct code)."""
    authorize(caller, SPECS["cliche"].manage)
    code = _cliche_code(cliche_code)
    label = optional_text(brand_label, max_len=200, field="brand_label")
    if not label:
        refuse(Reason.REQUIRED, field="brand_label")
    dims = _cm_pair(length_cm, width_cm)
    with unit_of_work(caller.context(request_id)) as uow:
        if cliche_code_taken(code):
            refuse(
                Reason.CLICHE_CODE_CONFLICT,
                field="cliche_code",
                detail="a live cliche has this code (DEC-009)",
            )
        with db_rules():
            c = Cliche.objects.create(
                cliche_code=code,
                brand_id=brand_id,
                brand_label=label,
                abbreviation=optional_text(abbreviation, max_len=32, field="abbreviation"),
                model_label=optional_text(model_label, max_len=200, field="model_label"),
                size_label=optional_text(size_label, max_len=64, field="size_label"),
                source_dim_unit=DimUnit.CM if dims else None,
                status=ClicheStatus.DRAFT,
                provenance_kind=ProvenanceKind.SYS,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
                **dims,
            )
        c.refresh_from_db()
        _tool_write(uow, SPECS["cliche"], "create", "created", c)
    return c


def _style_revision(style_revision_id: uuid.UUID) -> StyleRevision:
    sr = StyleRevision.objects.filter(pk=style_revision_id).first()
    if sr is None:
        raise NotFound()
    return sr


def create_jig(
    caller: Caller,
    *,
    style_revision_id: uuid.UUID,
    jig_type: str,
    name_fa: str,
    request_id: uuid.UUID | None = None,
) -> Jig:
    authorize(caller, SPECS["jig"].manage)
    jtype = optional_text(jig_type, max_len=64, field="jig_type")
    name = optional_text(name_fa, max_len=200, field="name_fa")
    if not jtype or not name:
        refuse(Reason.REQUIRED, field="jig_type" if not jtype else "name_fa")
    _style_revision(style_revision_id)
    with unit_of_work(caller.context(request_id)) as uow:
        j = Jig.objects.create(
            style_revision_id=style_revision_id,
            jig_type=jtype,
            name_fa=name,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        j.refresh_from_db()
        _tool_write(uow, SPECS["jig"], "create", "created", j)
    return j


def create_skiving_plan(
    caller: Caller,
    *,
    style_revision_id: uuid.UUID,
    piece_label: str,
    material_ref: str = "",
    request_id: uuid.UUID | None = None,
) -> SkivingPlan:
    authorize(caller, SPECS["skiving"].manage)
    piece = optional_text(piece_label, max_len=100, field="piece_label")
    if not piece:
        refuse(Reason.REQUIRED, field="piece_label")
    _style_revision(style_revision_id)
    with unit_of_work(caller.context(request_id)) as uow:
        if (
            SkivingPlan.objects.filter(style_revision_id=style_revision_id, piece_label=piece)
            .exclude(status=ToolStatus.RETIRED)
            .exists()
        ):
            refuse(Reason.DUPLICATE_ITEM, field="piece_label")
        p = SkivingPlan.objects.create(
            style_revision_id=style_revision_id,
            piece_label=piece,
            material_ref=optional_text(material_ref, max_len=100, field="material_ref"),
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        p.refresh_from_db()
        _tool_write(uow, SPECS["skiving"], "create", "created", p)
    return p


# --------------------------------------------------------------------------------------------- revisions
def _artifact(artifact_id: Any, purpose: str, *, field: str) -> DxfArtifact:
    a = DxfArtifact.objects.filter(pk=artifact_id).first()
    if a is None:
        raise NotFound()
    if a.purpose != purpose:
        refuse(Reason.DXF_PURPOSE_MISMATCH, field=field, detail=f"{field} must be a {purpose} DXF artifact")
    if a.status == DxfArtifactStatus.REJECTED:
        refuse(Reason.STATE_NOT_ALLOWED, field=field, detail="a rejected DXF artifact is never referenced")
    return a


def _regions(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)) or not raw or len(raw) > MAX_REGIONS:
        refuse(Reason.REQUIRED if not raw else Reason.INVALID, field="regions")
    out: list[dict[str, Any]] = []
    for i, item in enumerate(raw):
        if not isinstance(item, Mapping):
            refuse(Reason.INVALID, field=f"regions[{i}]")
        width = dimension(item.get("width_mm"), field=f"regions[{i}].width_mm")
        if width is None:
            refuse(Reason.REQUIRED, field=f"regions[{i}].width_mm")
        f_label = optional_text(item.get("target_f_label"), max_len=16, field=f"regions[{i}].target_f_label")
        out.append(
            {
                "seq": i + 1,
                "region_label": optional_text(item.get("region_label"), max_len=100, field="region_label"),
                "edge_ref": optional_text(item.get("edge_ref"), max_len=100, field="edge_ref"),
                "skiving_kind": optional_text(item.get("skiving_kind"), max_len=64, field="skiving_kind"),
                # DEC-065 OPEN: label and thickness are stored as given, never derived from each other
                "target_f_label": f_label or None,
                "target_thickness_mm": dimension(
                    item.get("target_thickness_mm"), field=f"regions[{i}].target_thickness_mm"
                ),
                "width_mm": width,
                "machine_ref": optional_text(item.get("machine_ref"), max_len=100, field="machine_ref"),
                "direction": optional_text(item.get("direction"), max_len=64, field="direction"),
                "reason": optional_text(item.get("reason"), max_len=1000, field="reason"),
            }
        )
    return out


def _content(s: ToolSpec, data: Mapping[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Validated revision content per kind -> (model fields, skiving regions)."""
    allowed = {
        "die": {"dxf_artifact_id", "length_mm", "width_mm", "tolerance_mm", "geometry_fingerprint"},
        "cliche": {
            "artwork_document_revision_id",
            "placement_dxf_artifact_id",
            "placement_note",
            "print_colour_ref",
            "length_cm",
            "width_cm",
        },
        "jig": {"dxf_artifact_id", "pattern_dxf_artifact_id"},
        "skiving": {"dxf_artifact_id", "regions"},
    }[s.kind]
    unknown = sorted(set(data) - allowed)
    if unknown:
        refuse(Reason.INVALID, field=str(unknown[0])[:40])
    fields: dict[str, Any] = {}
    regions: list[dict[str, Any]] = []
    if s.kind == "die":
        if data.get("dxf_artifact_id") is not None:
            fields["dxf_artifact"] = _artifact(
                data["dxf_artifact_id"], DxfPurpose.DIE, field="dxf_artifact_id"
            )
        for k in ("length_mm", "width_mm"):
            fields[k] = dimension(data.get(k), field=k)
        tol = data.get("tolerance_mm")
        fields["tolerance_mm"] = None if tol in (None, "") else _tolerance(tol)
        fields["geometry_fingerprint"] = optional_text(
            data.get("geometry_fingerprint"), max_len=64, field="geometry_fingerprint"
        )
    elif s.kind == "cliche":
        if data.get("placement_dxf_artifact_id") is not None:
            fields["placement_dxf_artifact"] = _artifact(
                data["placement_dxf_artifact_id"],
                DxfPurpose.CLICHE_PLACEMENT,
                field="placement_dxf_artifact_id",
            )
        fields["artwork_document_revision_id"] = data.get("artwork_document_revision_id")
        fields["placement_note"] = optional_text(
            data.get("placement_note"), max_len=2000, field="placement_note"
        )
        fields["print_colour_ref"] = optional_text(
            data.get("print_colour_ref"), max_len=100, field="print_colour_ref"
        )
        dims = _cm_pair(data.get("length_cm"), data.get("width_cm"))
        fields["length_mm"] = dims.get("length_mm")
        fields["width_mm"] = dims.get("width_mm")
    elif s.kind == "jig":
        if data.get("dxf_artifact_id") is not None:
            fields["dxf_artifact"] = _artifact(
                data["dxf_artifact_id"], DxfPurpose.JIG, field="dxf_artifact_id"
            )
        if data.get("pattern_dxf_artifact_id") is not None:
            fields["pattern_dxf_artifact"] = _artifact(
                data["pattern_dxf_artifact_id"], DxfPurpose.PATTERN, field="pattern_dxf_artifact_id"
            )
    else:
        if data.get("dxf_artifact_id") is not None:
            fields["dxf_artifact"] = _artifact(
                data["dxf_artifact_id"], DxfPurpose.SKIVING, field="dxf_artifact_id"
            )
        regions = _regions(data.get("regions"))
    return fields, regions


def _tolerance(value: Any) -> Decimal:
    if value in ("0", 0, "0.0", "0.00", "0.000"):
        return Decimal("0")
    d = dimension(value, field="tolerance_mm")
    assert d is not None
    return d


def _released_reference(s: ToolSpec, revision_id: uuid.UUID) -> bool:
    return PackageItem.objects.filter(
        **{REVISION_ITEM_FIELD[s.kind]: revision_id}, package__status=PackageStatus.RELEASED
    ).exists()


def create_revision(
    kind: str,
    caller: Caller,
    tool_id: uuid.UUID,
    *,
    change_reason: str = "",
    content: Mapping[str, Any] | None = None,
    request_id: uuid.UUID | None = None,
) -> Any:
    """A DRAFT revision of a tool; its parent is the tool's current APPROVED revision (never edited,
    ENG-03)."""
    s = spec(kind)
    authorize(caller, s.manage)
    fields, regions = _content(s, content or {})
    with unit_of_work(caller.context(request_id)) as uow:
        t = lock(s.tool_model, tool_id)
        if t.status == "RETIRED":
            refuse(Reason.TOOL_NOT_ACTIVE, field="tool_id")
        last = s.rev_model.objects.filter(**{s.owner: t}).aggregate(m=Max("revision_no"))["m"] or 0
        parent_id = t.current_revision_id
        why = (change_reason or "").strip()
        if last >= 1:
            why = reason_text(change_reason, field="change_reason")
        if parent_id is not None and _released_reference(s, parent_id):
            approved_ecr = EngineeringChangeRequest.objects.filter(
                target_kind=s.ecr_kind, target_id=parent_id, status=EcrStatus.APPROVED
            ).exists()
            if not approved_ecr:
                refuse(
                    Reason.CHANGE_REQUIRED,
                    field="tool_id",
                    detail="the current revision is in a RELEASED package",
                )
        with db_rules():
            r = s.rev_model.objects.create(
                **{s.owner: t},
                revision_no=last + 1,
                parent_revision_id=parent_id,
                change_reason=why[:1000],
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
                **fields,
            )
            for region in regions:
                SkivingRegion.objects.create(revision=r, created_by_id=caller.user_id, **region)
        r.refresh_from_db()
        _rev_write(uow, s, "create", r, scope={"regions": len(regions)} if regions else None)
    return r


def submit_revision(
    kind: str,
    caller: Caller,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> Any:
    s = spec(kind)
    authorize(caller, s.manage)
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(s.rev_model, revision_id)
        check_version(r, expected_version)
        edge(machines.REVISION, r.status, RevisionStatus.SUBMITTED)
        if s.kind in ("die", "jig") and r.dxf_artifact_id is None:
            refuse(Reason.REQUIRED, field="dxf_artifact_id")
        if s.kind == "jig" and r.pattern_dxf_artifact_id is None:
            refuse(Reason.REQUIRED, field="pattern_dxf_artifact_id")
        if s.kind == "skiving" and not SkivingRegion.objects.filter(revision=r).exists():
            refuse(Reason.REQUIRED, field="regions")
        before = _rev_view(r)
        with db_rules():
            s.rev_model.objects.filter(pk=r.pk).update(
                status=RevisionStatus.SUBMITTED,
                submitted_by_id=caller.user_id,
                submitted_at=Now(),
                updated_by_id=caller.user_id,
            )
        r.refresh_from_db()
        _rev_write(uow, s, "submit", r, before=before)
    return r


def _check_tool_approvable(s: ToolSpec, t: Any) -> None:
    if s.kind == "cliche" and t.status == ClicheStatus.DISPUTED:
        refuse(
            Reason.CLICHE_DISPUTED, field="cliche_id", detail="resolve the cliche conflict first (DEC-009)"
        )
    if s.kind == "die" and t.status == DieStatus.DISPUTED:
        refuse(Reason.DIE_NOT_USABLE, field="die_id", detail="a disputed die is decided first")
    if t.status == "RETIRED":
        refuse(Reason.TOOL_NOT_ACTIVE, field="tool_id")


def approve_revision(
    kind: str,
    caller: Caller,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    note: str = "",
    request_id: uuid.UUID | None = None,
) -> Any:
    s = spec(kind)
    decision = authorize(caller, s.approve)
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(s.rev_model, revision_id)
        check_version(r, expected_version)
        not_maker(caller, r.created_by_id, Reason.APPROVER_IS_MAKER, field="revision")
        edge(machines.REVISION, r.status, RevisionStatus.APPROVED)
        t = lock(s.tool_model, getattr(r, f"{s.owner}_id"))
        _check_tool_approvable(s, t)
        if r.parent_revision_id != t.current_revision_id:
            refuse(Reason.STALE_PARENT, field="revision", detail="another revision was approved meanwhile")
        old = None
        if t.current_revision_id is not None:
            old = lock(s.rev_model, t.current_revision_id)
            edge(machines.REVISION, old.status, RevisionStatus.SUPERSEDED)
            s.rev_model.objects.filter(pk=old.pk).update(
                status=RevisionStatus.SUPERSEDED, updated_by_id=caller.user_id
            )
            old.refresh_from_db()
            _rev_write(uow, s, "supersede", old, before={"status": RevisionStatus.APPROVED})
        before = _rev_view(r)
        extra: dict[str, Any] = {}
        if s.kind == "cliche":
            edge(
                machines.CUSTOMER_APPROVAL,
                r.customer_approval,
                CustomerApproval.PENDING,
                field="customer_approval",
            )
            extra["customer_approval"] = CustomerApproval.PENDING
        with db_rules():
            s.rev_model.objects.filter(pk=r.pk).update(
                status=RevisionStatus.APPROVED,
                decided_by_id=caller.user_id,
                decided_at=Now(),
                decision_reason=(note or "").strip()[:1000],
                updated_by_id=caller.user_id,
                **extra,
            )
        r.refresh_from_db()
        _rev_write(
            uow, s, "approve", r, before=before, reason=(note or "").strip()[:500], scope=via_role(decision)
        )
        tool_before = t.status
        new_status = t.status if t.status == "ACTIVE" else "ACTIVE"
        edge_needed = new_status != t.status
        if edge_needed:
            edge(s.tool_machine, t.status, new_status)
        with db_rules():
            s.tool_model.objects.filter(pk=t.pk).update(
                current_revision_id=r.pk, status=new_status, updated_by_id=caller.user_id
            )
        t.refresh_from_db()
        _tool_write(
            uow,
            s,
            "current_revision",
            "status_changed",
            t,
            before={"status": tool_before},
            scope={"current_revision_id": str(r.pk)},
        )
        if old is not None:
            for ecr in EngineeringChangeRequest.objects.select_for_update().filter(
                target_kind=s.ecr_kind, target_id=old.pk, status=EcrStatus.APPROVED
            ):
                edge(machines.CHANGE, ecr.status, EcrStatus.IMPLEMENTED)
                EngineeringChangeRequest.objects.filter(pk=ecr.pk).update(
                    status=EcrStatus.IMPLEMENTED,
                    implemented_ref_id=r.pk,
                    implemented_at=Now(),
                    updated_by_id=caller.user_id,
                )
                ecr.refresh_from_db()
                record(
                    uow,
                    action="engineering.change.implement",
                    resource_type="engineering.change",
                    obj=ecr,
                    event="engineering.change.implemented",
                    payload={
                        "id": str(ecr.pk),
                        "change_no": ecr.change_no,
                        "target_kind": ecr.target_kind,
                        "status": ecr.status,
                    },
                    after={"status": ecr.status},
                    scope={"implemented_ref_id": str(r.pk)},
                )
        if old is not None:
            # DEC-011 item 8: a new tool revision means a re-study of the times measured with the old one
            from .time_standards import flag_for_tool_change

            flag_for_tool_change(uow, kind=s.kind, old_revision_id=old.pk, user_id=caller.user_id)
        if s.kind == "die":
            advance_candidates(uow, t.pk, CandidateStatus.ENGINEERING_APPROVED, user_id=caller.user_id)
    return r


def reject_revision(
    kind: str,
    caller: Caller,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> Any:
    s = spec(kind)
    decision = authorize(caller, s.approve)
    text = reason_text(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(s.rev_model, revision_id)
        check_version(r, expected_version)
        not_maker(caller, r.created_by_id, Reason.APPROVER_IS_MAKER, field="revision")
        edge(machines.REVISION, r.status, RevisionStatus.REJECTED)
        before = _rev_view(r)
        with db_rules():
            s.rev_model.objects.filter(pk=r.pk).update(
                status=RevisionStatus.REJECTED,
                decided_by_id=caller.user_id,
                decided_at=Now(),
                decision_reason=text,
                updated_by_id=caller.user_id,
            )
        r.refresh_from_db()
        _rev_write(uow, s, "reject", r, before=before, reason=text, scope=via_role(decision))
    return r


# ----------------------------------------------------------------------------------------- compatibility
def _compat_payload(c: DieCompatibility) -> dict[str, Any]:
    return {"id": str(c.pk), "die_id": str(c.die_id), "product_id": str(c.product_id), "status": c.status}


def _compat_write(uow: UnitOfWork, verb: str, c: DieCompatibility, **kw: Any) -> None:
    past = {"propose": "proposed", "approve": "approved", "reject": "rejected", "withdraw": "withdrawn"}[verb]
    record(
        uow,
        action=f"engineering.die_compatibility.{verb}",
        resource_type="engineering.die_compatibility",
        obj=c,
        event=f"engineering.die_compatibility.{past}",
        payload=_compat_payload(c),
        after={"status": c.status},
        **kw,
    )


def propose_compatibility(
    caller: Caller,
    die_id: uuid.UUID,
    *,
    product_id: uuid.UUID,
    style_id: uuid.UUID | None = None,
    style_revision_id: uuid.UUID | None = None,
    note: str = "",
    request_id: uuid.UUID | None = None,
) -> DieCompatibility:
    authorize(caller, SPECS["die"].manage)
    if not Product.objects.filter(pk=product_id).exists():
        raise NotFound()
    if style_id is not None and not Style.objects.filter(pk=style_id, product_id=product_id).exists():
        raise NotFound()
    if style_revision_id is not None:
        sr = StyleRevision.objects.filter(pk=style_revision_id).first()
        if sr is None or (style_id is not None and sr.style_id != style_id):
            raise NotFound()
    with unit_of_work(caller.context(request_id)) as uow:
        d = lock(Die, die_id)
        if d.status in (DieStatus.RETIRED, DieStatus.DISPUTED):
            refuse(Reason.DIE_NOT_USABLE, field="die_id")
        scope: dict[str, Any] = {
            "style_id": style_id if style_id is not None else None,
            "style_revision_id": style_revision_id,
        }
        lookup = {
            k if v is not None else f"{k}__isnull": v if v is not None else True for k, v in scope.items()
        }
        live = DieCompatibility.objects.filter(
            die=d,
            product_id=product_id,
            status__in=[CompatibilityStatus.PROPOSED, CompatibilityStatus.APPROVED],
            **lookup,
        )
        if live.exists():
            refuse(Reason.DUPLICATE_ITEM, field="product_id")
        with db_rules():
            c = DieCompatibility.objects.create(
                die=d,
                product_id=product_id,
                style_id=style_id,
                style_revision_id=style_revision_id,
                reason=optional_text(note, max_len=1000, field="note"),
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        c.refresh_from_db()
        _compat_write(uow, "propose", c)
    return c


def decide_compatibility(
    caller: Caller,
    compatibility_id: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> DieCompatibility:
    decision = authorize(caller, SPECS["die"].approve)
    text = reason_text(reason) if not approve else (reason or "").strip()[:1000]
    target = CompatibilityStatus.APPROVED if approve else CompatibilityStatus.REJECTED
    with unit_of_work(caller.context(request_id)) as uow:
        c = lock(DieCompatibility, compatibility_id)
        check_version(c, expected_version)
        not_maker(caller, c.created_by_id, Reason.DECIDER_IS_REQUESTER, field="compatibility")
        edge(machines.COMPATIBILITY, c.status, target)
        with db_rules():
            DieCompatibility.objects.filter(pk=c.pk).update(
                status=target,
                decided_by_id=caller.user_id,
                decided_at=Now(),
                reason=text or c.reason,
                updated_by_id=caller.user_id,
            )
        c.refresh_from_db()
        _compat_write(
            uow,
            "approve" if approve else "reject",
            c,
            before={"status": "PROPOSED"},
            reason=text,
            scope=via_role(decision),
        )
    return c


def withdraw_compatibility(
    caller: Caller,
    compatibility_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> DieCompatibility:
    authorize(caller, SPECS["die"].manage)
    text = reason_text(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        c = lock(DieCompatibility, compatibility_id)
        check_version(c, expected_version)
        before = c.status
        edge(machines.COMPATIBILITY, c.status, CompatibilityStatus.WITHDRAWN)
        DieCompatibility.objects.filter(pk=c.pk).update(
            status=CompatibilityStatus.WITHDRAWN, reason=text, updated_by_id=caller.user_id
        )
        c.refresh_from_db()
        _compat_write(uow, "withdraw", c, before={"status": before}, reason=text)
    return c


def usable_cliche_revision_q() -> Q:
    """A cliche revision usable in a package / fabrication request (6.4): engineering APPROVED, customer
    APPROVED, its cliche not DISPUTED."""
    return Q(status=RevisionStatus.APPROVED, customer_approval=CustomerApproval.APPROVED) & ~Q(
        cliche__status=ClicheStatus.DISPUTED
    )
