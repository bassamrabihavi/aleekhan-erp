"""BOM revisions, nodes and material lines (PHASE_04 / 04.3; page 15; BOM-01, BOM-02; STATE_TRANSITIONS 7.1;
INV-04-01 ... INV-04-06).

Decisions applied (APPROVED by the employer 2026-12-17; DECISION_LOG):
* DEC-078 (a): a BOM revision belongs to a **style revision**; it is created empty (one PRODUCT root = one
  output unit) or by copying a decided revision (a product base of another style, or the current approved
  revision of the same style = the next revision). Lineage (parent, copied-from) is written once (0040).
* DEC-031 (a): every material is one **line** (role + display order; «خرجکار n» is derived by
  :func:`display_label`, never stored); each line has its own material, colour, finish, print, unit, net
  quantity and waste. Waste names its source: ``RULE`` (an APPROVED waste-rule revision, value copied),
  ``LINE`` (an engineer's value with a reason, approved with the BOM) or ``UNKNOWN`` (no value; blocks
  submission). No default waste exists; NULL is unknown, 0 is a real value (INV-04-03). Approving waste
  **rules** and applying legacy imports stay blocked (``WASTE_RULE_NOT_APPROVED`` /
  ``BOM_IMPORT_MAPPING_NOT_APPROVED``, DEC-031).

Life cycle: DRAFT (editable: ``engineering.bom.manage``) -> SUBMITTED (no problem) -> APPROVED
(``engineering.bom.approve``, fresh MFA, BA; approver != maker) | REJECTED (reason); approving supersedes the
previous approved revision of the style revision in the same transaction. A child edit needs the revision's
``expected_version`` and moves it (optimistic lock of the whole revision). An approved revision is never
edited (0040 trigger; engine ``REVISION_IMMUTABLE``).
"""

from __future__ import annotations

import uuid
from collections import deque
from decimal import Decimal
from typing import Any, Final

from django.db.models import Max
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import FieldError, NotFound
from platform_core.engine.uow import UnitOfWork, unit_of_work
from platform_core.material.aliases import Resolution, resolve_material_text
from platform_core.material.models import MaterialItem, MaterialStatus, MaterialUom
from platform_core.product_identity.models import StyleRevision

from .bom_aggregate import BomIncomplete, BomTreeInvalid, LineIn, NodeIn, aggregate, path_quantities
from .bom_models import (
    BomLine,
    BomNode,
    BomOrigin,
    BomRevision,
    CatalogueStatus,
    Colour,
    Finish,
    LineResolution,
    MaterialRole,
    NodeKind,
    PrintType,
    WasteRule,
    WasteRuleRevision,
    WasteScope,
    WasteSource,
)
from .common import authorize, check_version, lock, via_role
from .models import DieRevision, RevisionStatus
from .phase04_common import (
    bump,
    decimal_text,
    edge4,
    next_number4,
    not_same,
    reason4,
    record4,
    text,
)
from .phase04_machines import BOM_REVISION
from .phase04_refusals import R4, refuse

READ: Final = "engineering.bom.read"
MANAGE: Final = "engineering.bom.manage"
APPROVE: Final = "engineering.bom.approve"
RESOURCE: Final = "engineering.bom_revision"
OPEN: Final = (RevisionStatus.DRAFT, RevisionStatus.SUBMITTED)
DECIDED_SOURCES: Final = (RevisionStatus.APPROVED, RevisionStatus.SUPERSEDED)
LIVE_MATERIAL: Final = (MaterialStatus.IMPORTED_UNVERIFIED, MaterialStatus.ACTIVE)
_PERSIAN_DIGITS: Final = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
PART_FIELDS: Final = (
    "pattern_dxf_artifact_id",
    "die_revision_id",
    "skiving_plan_id",
    "print_type_id",
    "cut_qty_per_unit",
    "mirror",
    "crop_direction",
    "cut_mix_label",
)


# ------------------------------------------------------------------------------------------- helpers
def display_label(role: MaterialRole, display_order: int) -> str:
    """«خرجکار ۲» / «آستر ۱» for numbered roles, the role label otherwise (C-105)."""  # noqa: RUF002
    if role.display_prefix_fa:
        return f"{role.display_prefix_fa} {str(display_order).translate(_PERSIAN_DIGITS)}"
    return role.label_fa


def product_output_uom(style_revision_id: uuid.UUID) -> str:
    """The order unit of the style revision's product type (DEC-058: shoe = PAIR, every other type PIECE)."""
    uom = (
        StyleRevision.objects.filter(pk=style_revision_id)
        .values_list("style__product__product_type__uom_id", flat=True)
        .first()
    )
    if not uom:
        refuse(
            R4.OUTPUT_UNIT_MISMATCH, field="style_revision_id", detail="the product type has no order unit"
        )
    return str(uom)


def _payload(r: BomRevision, **extra: Any) -> dict[str, Any]:
    return {"id": str(r.pk), "bom_no": r.bom_no, "revision_no": r.revision_no, "status": r.status, **extra}


def _write(uow: UnitOfWork, verb: str, event: str, r: BomRevision, **kw: Any) -> None:
    record4(
        uow,
        resource=RESOURCE,
        verb=verb,
        event=event,
        obj=r,
        payload=_payload(r),
        after={"status": r.status},
        **kw,
    )


def _changed(uow: UnitOfWork, r: BomRevision, change: str, ref: uuid.UUID) -> None:
    r.refresh_from_db()
    record4(
        uow,
        resource=RESOURCE,
        verb="change",
        event="content_changed",
        obj=r,
        payload=_payload(r, change=change, ref_id=str(ref)),
        scope={"change": change, "ref_id": str(ref)},
    )


def _draft(revision_id: uuid.UUID, expected_version: int) -> BomRevision:
    r = lock(BomRevision, revision_id)
    check_version(r, expected_version)
    if r.status != RevisionStatus.DRAFT:
        refuse(R4.REVISION_IMMUTABLE, field="bom_revision", detail="only a DRAFT revision is edited")
    return r


def _unit(code: Any, *, field: str) -> str | None:
    if code in (None, ""):
        return None
    if not isinstance(code, str) or not MaterialUom.objects.filter(code=code).exists():
        refuse(R4.INVALID, field=field, detail="unknown unit")
    return code


def _controlled(model: Any, value: Any, *, field: str) -> uuid.UUID | None:
    if value in (None, ""):
        return None
    pk = value if isinstance(value, uuid.UUID) else None
    if pk is None:
        try:
            pk = uuid.UUID(str(value))
        except ValueError:
            refuse(R4.INVALID, field=field)
    if not model.objects.filter(pk=pk, status=CatalogueStatus.ACTIVE).exists():
        refuse(R4.INVALID, field=field, detail="unknown or retired list value")
    return pk


# ------------------------------------------------------------------------------------------- revision
def create_bom_revision(
    caller: Caller,
    *,
    style_revision_id: uuid.UUID,
    copy_from_bom_revision_id: uuid.UUID | None = None,
    change_reason: str = "",
    note: str = "",
    request_id: uuid.UUID | None = None,
) -> BomRevision:
    """A new DRAFT revision: empty (root only) or a copy of a decided revision (DEC-078 (a)). One open (DRAFT
    / SUBMITTED) revision per style revision: a replayed create is refused (``OPEN_REVISION_EXISTS``)."""
    authorize(caller, MANAGE)
    if not StyleRevision.objects.filter(pk=style_revision_id).exists():
        raise NotFound()
    note_text = text(note, field="note", max_len=2000)
    with unit_of_work(caller.context(request_id)) as uow:
        sr = lock(StyleRevision, style_revision_id)
        if BomRevision.objects.filter(style_revision=sr, status__in=OPEN).exists():
            refuse(R4.OPEN_REVISION_EXISTS, field="style_revision_id")
        last = BomRevision.objects.filter(style_revision=sr).aggregate(m=Max("revision_no"))["m"] or 0
        why = (
            reason4(change_reason, field="change_reason")
            if last
            else text(change_reason, field="change_reason", max_len=1000)
        )
        parent = BomRevision.objects.filter(style_revision=sr, status=RevisionStatus.APPROVED).first()
        output_uom = product_output_uom(sr.pk)
        src: BomRevision | None = None
        if copy_from_bom_revision_id is not None:
            src = BomRevision.objects.filter(pk=copy_from_bom_revision_id).first()
            if src is None:
                raise NotFound()
            if src.status not in DECIDED_SOURCES:
                refuse(
                    R4.STATE_NOT_ALLOWED, field="copy_from_bom_revision_id", detail="copy a decided revision"
                )
            if src.output_uom_id != output_uom:
                refuse(
                    R4.OUTPUT_UNIT_MISMATCH,
                    field="copy_from_bom_revision_id",
                    detail="pieces are never pairs",
                )
        r = BomRevision.objects.create(
            bom_no=next_number4("bom_revision"),
            style_revision=sr,
            revision_no=last + 1,
            parent_revision=parent,
            change_reason=why,
            output_uom_id=output_uom,
            origin=BomOrigin.COPY if src else BomOrigin.MANUAL,
            copied_from_bom_revision=src,
            note=note_text,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        counts = _copy_tree(src, r, caller) if src else _root(r, caller)
        r.refresh_from_db()
        _write(
            uow,
            "create",
            "created",
            r,
            scope={
                "origin": r.origin,
                "copied_from": str(src.pk) if src else "",
                "parent_revision": str(parent.pk) if parent else "",
                **counts,
            },
        )
    return r


def _root(r: BomRevision, caller: Caller) -> dict[str, int]:
    sr = StyleRevision.objects.select_related("style").get(pk=r.style_revision_id)
    BomNode.objects.create(
        bom_revision=r,
        node_kind=NodeKind.PRODUCT,
        name_fa=f"{sr.style.name_fa}"[:200] or "محصول",
        qty_per_parent=Decimal(1),
        created_by_id=caller.user_id,
        updated_by_id=caller.user_id,
    )
    return {"nodes": 1, "lines": 0}


def _copy_tree(src: BomRevision, r: BomRevision, caller: Caller) -> dict[str, int]:
    """Copy nodes (parents first) and lines. A RULE waste whose rule revision is no longer APPROVED becomes
    UNKNOWN, a line whose material is no longer live becomes UNRESOLVED (raw text kept) - the copy never
    carries a value the database would no longer accept as approved."""
    nodes = list(BomNode.objects.filter(bom_revision=src))
    children: dict[uuid.UUID | None, list[BomNode]] = {}
    for n in nodes:
        children.setdefault(n.parent_node_id, []).append(n)
    mapping: dict[uuid.UUID, uuid.UUID] = {}
    queue = deque(sorted(children.get(None, []), key=lambda n: (n.sort_order, n.name_fa)))
    while queue:
        n = queue.popleft()
        new = BomNode.objects.create(
            bom_revision=r,
            parent_node_id=mapping[n.parent_node_id] if n.parent_node_id else None,
            node_kind=n.node_kind,
            name_fa=n.name_fa,
            qty_per_parent=n.qty_per_parent,
            qty_uom_id=n.qty_uom_id,
            sort_order=n.sort_order,
            **{f: getattr(n, f) for f in PART_FIELDS},
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        mapping[n.pk] = new.pk
        queue.extend(sorted(children.get(n.pk, []), key=lambda c: (c.sort_order, c.name_fa)))
    approved_rules = set(
        WasteRuleRevision.objects.filter(status=RevisionStatus.APPROVED).values_list("id", flat=True)
    )
    live = set(MaterialItem.objects.filter(status__in=LIVE_MATERIAL).values_list("id", flat=True))
    lines = 0
    for ln in BomLine.objects.filter(bom_revision=src).order_by("node_id", "role_id", "display_order"):
        values = {
            f.attname: getattr(ln, f.attname)
            for f in BomLine._meta.concrete_fields
            if f.attname
            not in ("id", "bom_revision_id", "node_id", "created_at", "updated_at", "row_version")
        }
        if (
            values["waste_source"] == WasteSource.RULE
            and values["waste_rule_revision_id"] not in approved_rules
        ):
            values.update(waste_source=WasteSource.UNKNOWN, waste_rate=None, waste_rule_revision_id=None)
        if values["material_id"] is not None and values["material_id"] not in live:
            values.update(
                material_id=None,
                resolution=LineResolution.UNRESOLVED,
                material_text_raw=ln.material_text_raw or ln.material_code_snapshot or "?",
            )
        values.update(created_by_id=caller.user_id, updated_by_id=caller.user_id)
        BomLine.objects.create(bom_revision=r, node_id=mapping[ln.node_id], **values)
        lines += 1
    return {"nodes": len(mapping), "lines": lines}


# ------------------------------------------------------------------------------------------- nodes
def add_node(
    caller: Caller,
    bom_revision_id: uuid.UUID,
    *,
    expected_version: int,
    parent_node_id: uuid.UUID,
    node_kind: str,
    name_fa: str,
    qty_per_parent: Any,
    qty_uom: str,
    sort_order: int = 0,
    request_id: uuid.UUID | None = None,
    **part: Any,
) -> BomNode:
    """An ASSEMBLY or PART under a non-PART node of the same revision (BOM-02). PART-only fields (pattern DXF,
    die revision, skiving plan, print, cut quantity, mirror, crop, cut mix) only on a PART."""
    authorize(caller, MANAGE)
    unknown = set(part) - set(PART_FIELDS)
    if unknown:
        refuse(R4.INVALID, field=sorted(unknown)[0])
    if node_kind not in (NodeKind.ASSEMBLY, NodeKind.PART):
        refuse(R4.BOM_TREE_INVALID, field="node_kind", detail="the PRODUCT root exists once")
    name = text(name_fa, field="name_fa", max_len=200, required=True)
    qty = decimal_text(qty_per_parent, field="qty_per_parent", positive=True, nullable=False)
    unit = _unit(qty_uom, field="qty_uom")
    if unit is None:
        refuse(R4.REQUIRED, field="qty_uom")
    if node_kind != NodeKind.PART and any(v not in (None, "", "NONE") for v in part.values()):
        refuse(R4.BOM_TREE_INVALID, field="node_kind", detail="cut fields belong to a PART")
    if (
        part.get("die_revision_id")
        and not DieRevision.objects.filter(
            pk=part["die_revision_id"], status=RevisionStatus.APPROVED
        ).exists()
    ):
        refuse(R4.PART_DIE_NOT_USABLE, field="die_revision_id")
    if part.get("print_type_id"):
        part["print_type_id"] = _controlled(PrintType, part["print_type_id"], field="print_type_id")
    with unit_of_work(caller.context(request_id)) as uow:
        r = _draft(bom_revision_id, expected_version)
        parent = BomNode.objects.filter(pk=parent_node_id, bom_revision=r).first()
        if parent is None or parent.node_kind == NodeKind.PART:
            refuse(
                R4.BOM_TREE_INVALID,
                field="parent_node_id",
                detail="the parent is a non-PART node of this revision",
            )
        n = BomNode.objects.create(
            bom_revision=r,
            parent_node=parent,
            node_kind=node_kind,
            name_fa=name,
            qty_per_parent=qty,
            qty_uom_id=unit,
            sort_order=max(0, int(sort_order)),
            **{k: v for k, v in part.items() if v not in (None, "")},
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        bump(BomRevision, r.pk, caller)
        _changed(uow, r, "NODE_ADDED", n.pk)
    return n


def remove_node(
    caller: Caller,
    bom_revision_id: uuid.UUID,
    *,
    node_id: uuid.UUID,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> BomRevision:
    """Only a leaf without lines, never the root (explicit, audited)."""
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        r = _draft(bom_revision_id, expected_version)
        n = BomNode.objects.filter(pk=node_id, bom_revision=r).first()
        if n is None:
            raise NotFound()
        if (
            n.parent_node_id is None
            or BomNode.objects.filter(parent_node=n).exists()
            or BomLine.objects.filter(node=n).exists()
        ):
            refuse(R4.BOM_TREE_INVALID, field="node_id", detail="only a leaf without lines is removed")
        n.delete()
        bump(BomRevision, r.pk, caller)
        _changed(uow, r, "NODE_REMOVED", node_id)
    return r


# ------------------------------------------------------------------------------------------- lines
def _line_values(
    r: BomRevision, *, slot_node: uuid.UUID, role_code: str, display_order: int | None, **f: Any
) -> dict[str, Any]:
    if not BomNode.objects.filter(pk=slot_node, bom_revision=r).exists():
        refuse(R4.INVALID, field="node_id", detail="the node is not in this revision")
    role = MaterialRole.objects.filter(code=role_code, status=CatalogueStatus.ACTIVE).first()
    if role is None:
        refuse(R4.INVALID, field="role_code", detail="unknown or retired material role")
    if display_order is None:
        top = BomLine.objects.filter(bom_revision=r, node_id=slot_node, role=role).aggregate(
            m=Max("display_order")
        )
        display_order = (top["m"] or 0) + 1
    if not isinstance(display_order, int) or isinstance(display_order, bool) or display_order < 1:
        refuse(R4.INVALID, field="display_order")
    raw = f.get("material_text") or ""
    if not isinstance(raw, str) or len(raw) > 300:
        refuse(R4.INVALID, field="material_text")
    code = text(f.get("material_code"), field="material_code", max_len=32)
    if not raw.strip() and not code:
        refuse(R4.REQUIRED, field="material_text", detail="a line names its material (code or text)")
    res = resolve_material_text(code, raw)
    net = decimal_text(f.get("net_qty"), field="net_qty")
    unit = _unit(f.get("qty_uom"), field="qty_uom")
    if net is not None and unit is None:
        refuse(R4.REQUIRED, field="qty_uom", detail="a quantity has a unit")
    source = f.get("waste_source") or WasteSource.UNKNOWN
    rate = decimal_text(f.get("waste_rate"), field="waste_rate")
    rule_rev_id = f.get("waste_rule_revision_id")
    reason = text(f.get("waste_reason"), field="waste_reason", max_len=1000)
    if source == WasteSource.UNKNOWN:
        if rate is not None or rule_rev_id:
            refuse(R4.INVALID, field="waste_source", detail="an UNKNOWN waste has no value")
    elif source == WasteSource.LINE:
        if rate is None:
            refuse(R4.REQUIRED, field="waste_rate")
        if rule_rev_id:
            refuse(R4.INVALID, field="waste_rule_revision_id")
        if len(reason) < 3:
            refuse(R4.REQUIRED, field="waste_reason", detail="an engineer's waste value states its reason")
    elif source == WasteSource.RULE:
        rule_rev = WasteRuleRevision.objects.filter(pk=rule_rev_id).first() if rule_rev_id else None
        if rule_rev is None:
            refuse(R4.REQUIRED, field="waste_rule_revision_id")
        if rule_rev.status != RevisionStatus.APPROVED or (rate is not None and rate != rule_rev.waste_rate):
            refuse(R4.WASTE_VALUE_NOT_APPROVED, field="waste_rule_revision_id")
        rule = WasteRule.objects.get(pk=rule_rev.waste_rule_id)
        kind = (
            MaterialItem.objects.filter(pk=res.material_id).values_list("material_kind", flat=True).first()
            if res.material_id
            else None
        )
        if not (
            (rule.scope_kind == WasteScope.ROLE and rule.role_id == role.code)
            or (
                rule.scope_kind == WasteScope.MATERIAL_KIND
                and kind is not None
                and rule.material_kind == kind
            )
            or (rule.scope_kind == WasteScope.MATERIAL and rule.material_id == res.material_id)
        ):
            refuse(
                R4.INVALID, field="waste_rule_revision_id", detail="the waste rule does not cover this line"
            )
        rate = rule_rev.waste_rate
    else:
        refuse(R4.INVALID, field="waste_source")
    return {
        "node_id": slot_node,
        "role_id": role.code,
        "display_order": display_order,
        "material_id": res.material_id,
        "material_text_raw": raw if (raw or res.material_id) else code,
        "material_code_snapshot": res.code_snapshot,
        "resolution": {
            Resolution.RESOLVED: LineResolution.RESOLVED,
            Resolution.CONFLICT: LineResolution.CONFLICT,
        }.get(res.resolution, LineResolution.UNRESOLVED),
        "colour_id": _controlled(Colour, f.get("colour_id"), field="colour_id"),
        "finish_id": _controlled(Finish, f.get("finish_id"), field="finish_id"),
        "print_type_id": _controlled(PrintType, f.get("print_type_id"), field="print_type_id"),
        "net_qty": net,
        "qty_uom_id": unit,
        "waste_rate": rate,
        "waste_source": source,
        "waste_rule_revision_id": rule_rev_id if source == WasteSource.RULE else None,
        "waste_reason": reason if source == WasteSource.LINE else "",
        "usage_location": text(f.get("usage_location"), field="usage_location", max_len=200),
        "required_grade_text": text(f.get("required_grade_text"), field="required_grade_text", max_len=100),
        "alternative_set_label": text(
            f.get("alternative_set_label"), field="alternative_set_label", max_len=60
        ),
    }


LINE_FIELDS: Final = (
    "material_code",
    "material_text",
    "colour_id",
    "finish_id",
    "print_type_id",
    "net_qty",
    "qty_uom",
    "waste_source",
    "waste_rate",
    "waste_rule_revision_id",
    "waste_reason",
    "usage_location",
    "required_grade_text",
    "alternative_set_label",
)


def add_line(
    caller: Caller,
    bom_revision_id: uuid.UUID,
    *,
    expected_version: int,
    node_id: uuid.UUID,
    role_code: str,
    display_order: int | None = None,
    request_id: uuid.UUID | None = None,
    **fields: Any,
) -> BomLine:
    """One material line (BOM-01: any number per role). The material is resolved deterministically
    (:func:`~platform_core.material.aliases.resolve_material_text`): RESOLVED / UNRESOLVED / CONFLICT."""
    authorize(caller, MANAGE)
    unknown = set(fields) - set(LINE_FIELDS)
    if unknown:
        refuse(R4.INVALID, field=sorted(unknown)[0])
    with unit_of_work(caller.context(request_id)) as uow:
        r = _draft(bom_revision_id, expected_version)
        values = _line_values(
            r, slot_node=node_id, role_code=role_code, display_order=display_order, **fields
        )
        ln = BomLine.objects.create(
            bom_revision=r, created_by_id=caller.user_id, updated_by_id=caller.user_id, **values
        )
        bump(BomRevision, r.pk, caller)
        _changed(uow, r, "LINE_ADDED", ln.pk)
    return ln


def update_line(
    caller: Caller,
    bom_revision_id: uuid.UUID,
    *,
    line_id: uuid.UUID,
    expected_version: int,
    node_id: uuid.UUID,
    role_code: str,
    display_order: int,
    request_id: uuid.UUID | None = None,
    **fields: Any,
) -> BomLine:
    """Replace the editable content of one line (PUT semantics: an omitted field is cleared). Editing one line
    never changes another (INV-04-02); the slot may move (deferrable UNIQUE)."""
    authorize(caller, MANAGE)
    unknown = set(fields) - set(LINE_FIELDS)
    if unknown:
        refuse(R4.INVALID, field=sorted(unknown)[0])
    with unit_of_work(caller.context(request_id)) as uow:
        r = _draft(bom_revision_id, expected_version)
        ln = BomLine.objects.filter(pk=line_id, bom_revision=r).first()
        if ln is None:
            raise NotFound()
        values = _line_values(
            r, slot_node=node_id, role_code=role_code, display_order=display_order, **fields
        )
        BomLine.objects.filter(pk=ln.pk).update(updated_by_id=caller.user_id, **values)
        bump(BomRevision, r.pk, caller)
        _changed(uow, r, "LINE_CHANGED", ln.pk)
        ln.refresh_from_db()
    return ln


def remove_line(
    caller: Caller,
    bom_revision_id: uuid.UUID,
    *,
    line_id: uuid.UUID,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> BomRevision:
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        r = _draft(bom_revision_id, expected_version)
        deleted, _ = BomLine.objects.filter(pk=line_id, bom_revision=r).delete()
        if not deleted:
            raise NotFound()
        bump(BomRevision, r.pk, caller)
        _changed(uow, r, "LINE_REMOVED", line_id)
    return r


# ------------------------------------------------------------------------------------------- validation
def bom_problems(r: BomRevision) -> list[tuple[str, R4]]:
    """(ref, reason) for everything that keeps the revision from submission / approval / release."""
    problems: list[tuple[str, R4]] = []
    nodes = list(BomNode.objects.filter(bom_revision=r))
    try:
        path_quantities(NodeIn(n.pk, n.parent_node_id, n.qty_per_parent) for n in nodes)
    except BomTreeInvalid:
        problems.append(("", R4.BOM_TREE_INVALID))
    approved_dies = set(
        DieRevision.objects.filter(status=RevisionStatus.APPROVED).values_list("id", flat=True)
    )
    for n in nodes:
        if n.die_revision_id and n.die_revision_id not in approved_dies:
            problems.append((str(n.pk), R4.PART_DIE_NOT_USABLE))
    lines = list(BomLine.objects.filter(bom_revision=r).order_by("node_id", "role_id", "display_order"))
    if not lines:
        problems.append(("", R4.BOM_EMPTY))
    live = set(
        MaterialItem.objects.filter(
            pk__in=[ln.material_id for ln in lines if ln.material_id], status__in=LIVE_MATERIAL
        ).values_list("id", flat=True)
    )
    rules = {
        rr.pk: rr
        for rr in WasteRuleRevision.objects.filter(
            pk__in=[ln.waste_rule_revision_id for ln in lines if ln.waste_rule_revision_id]
        )
    }
    for ln in lines:
        ref = str(ln.pk)
        if ln.resolution == LineResolution.UNRESOLVED:
            problems.append((ref, R4.BOM_LINE_UNRESOLVED))
        elif ln.resolution == LineResolution.CONFLICT:
            problems.append((ref, R4.BOM_MATERIAL_CODE_NAME_CONFLICT))
        elif ln.material_id not in live:
            problems.append((ref, R4.MATERIAL_NOT_LIVE))
        if ln.net_qty is None:
            problems.append((ref, R4.BOM_QUANTITY_UNKNOWN))
        if ln.waste_source == WasteSource.UNKNOWN or ln.waste_rate is None:
            problems.append((ref, R4.WASTE_SOURCE_UNKNOWN))
        elif ln.waste_source == WasteSource.RULE:
            rr = rules.get(ln.waste_rule_revision_id) if ln.waste_rule_revision_id else None
            if rr is None or rr.status not in DECIDED_SOURCES or rr.waste_rate != ln.waste_rate:
                problems.append((ref, R4.WASTE_VALUE_NOT_APPROVED))
    return problems


def problem_errors(problems: list[tuple[str, R4]]) -> tuple[FieldError, ...]:
    return tuple(FieldError(ref, code.value) for ref, code in problems)


def _refuse_problems(problems: list[tuple[str, R4]]) -> None:
    if problems:
        ref, first = problems[0]
        refuse(first, field=ref, detail=f"{len(problems)} problem(s)", extra=problem_errors(problems[1:]))


def validate_bom_revision(caller: Caller, bom_revision_id: uuid.UUID) -> list[dict[str, str]]:
    """Side-effect free problem list (codes only) - empty = submittable."""
    authorize(caller, READ)
    r = BomRevision.objects.filter(pk=bom_revision_id).first()
    if r is None:
        raise NotFound()
    return [{"ref_id": ref, "code": code.value} for ref, code in bom_problems(r)]


def submit_bom_revision(
    caller: Caller, bom_revision_id: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> BomRevision:
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(BomRevision, bom_revision_id)
        check_version(r, expected_version)
        edge4(BOM_REVISION, r.status, RevisionStatus.SUBMITTED)
        _refuse_problems(bom_problems(r))
        BomRevision.objects.filter(pk=r.pk).update(
            status=RevisionStatus.SUBMITTED,
            submitted_by_id=caller.user_id,
            submitted_at=Now(),
            updated_by_id=caller.user_id,
        )
        r.refresh_from_db()
        _write(uow, "submit", "submitted", r, before={"status": RevisionStatus.DRAFT})
    return r


def decide_bom_revision(
    caller: Caller,
    bom_revision_id: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> BomRevision:
    """Approve (no problem; supersedes the prior approved one) or reject (reason). Approver != maker."""
    decision = authorize(caller, APPROVE)
    note = reason4(reason) if not approve else text(reason, field="reason", max_len=1000)
    target = RevisionStatus.APPROVED if approve else RevisionStatus.REJECTED
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(BomRevision, bom_revision_id)
        check_version(r, expected_version)
        not_same(caller, r.created_by_id, R4.APPROVER_IS_MAKER, field="bom_revision")
        edge4(BOM_REVISION, r.status, target)
        if approve:
            _refuse_problems(bom_problems(r))
            for old in BomRevision.objects.select_for_update().filter(
                style_revision_id=r.style_revision_id, status=RevisionStatus.APPROVED
            ):
                BomRevision.objects.filter(pk=old.pk).update(
                    status=RevisionStatus.SUPERSEDED, updated_by_id=caller.user_id
                )
                old.refresh_from_db()
                _write(
                    uow,
                    "supersede",
                    "superseded",
                    old,
                    before={"status": RevisionStatus.APPROVED},
                    scope={"by": str(r.pk)},
                )
        BomRevision.objects.filter(pk=r.pk).update(
            status=target,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            decision_reason=note,
            updated_by_id=caller.user_id,
        )
        r.refresh_from_db()
        _write(
            uow,
            "approve" if approve else "reject",
            "approved" if approve else "rejected",
            r,
            before={"status": RevisionStatus.SUBMITTED},
            reason=note,
            scope=via_role(decision),
        )
    return r


# ------------------------------------------------------------------------------------------- aggregate
def aggregate_rows(r: BomRevision, *, multiplier: Decimal = Decimal(1)) -> list[dict[str, Any]]:
    nodes = [NodeIn(n.pk, n.parent_node_id, n.qty_per_parent) for n in BomNode.objects.filter(bom_revision=r)]
    lines = [
        LineIn(
            ln.pk,
            ln.node_id,
            str(ln.material_id) if ln.material_id and ln.resolution == LineResolution.RESOLVED else None,
            str(ln.colour_id) if ln.colour_id else None,
            str(ln.finish_id) if ln.finish_id else None,
            ln.qty_uom_id,
            ln.net_qty,
            ln.waste_rate if ln.waste_source != WasteSource.UNKNOWN else None,
        )
        for ln in BomLine.objects.filter(bom_revision=r)
    ]
    try:
        return [row.as_dict() for row in aggregate(nodes, lines, multiplier=multiplier)]
    except BomTreeInvalid:
        refuse(R4.BOM_TREE_INVALID, field="bom_revision")
    except BomIncomplete as exc:
        problems = [(str(ref), R4(code)) for ref, code in exc.problems]
        _refuse_problems(problems)
        raise  # pragma: no cover - _refuse_problems always raises here


def aggregate_bom(
    caller: Caller, bom_revision_id: uuid.UUID, *, multiplier: Any = "1"
) -> list[dict[str, Any]]:
    """Read model (never stored as truth): Σ path-qty x net (x (1 + waste)) per (material, colour, finish,
    unit) for ``multiplier`` output units (BOM-02). Refused while a line is unknown / unresolved."""
    authorize(caller, READ)
    r = BomRevision.objects.filter(pk=bom_revision_id).first()
    if r is None:
        raise NotFound()
    m = decimal_text(multiplier, field="multiplier", positive=True, nullable=False)
    assert m is not None
    return aggregate_rows(r, multiplier=m)


# ------------------------------------------------------------------------------------------- blocked rules
def approve_waste_rule_revision(caller: Caller, waste_rule_revision_id: uuid.UUID, **_kw: Any) -> None:
    """DEC-031 (a) APPROVED: the approved option keeps waste-rule approval closed - no waste-rule library is
    signed (option (b), a signed waste table, was not chosen).
    Permission first (403 / 401), then always ``RULE_NOT_APPROVED``."""
    authorize(caller, APPROVE)
    if not WasteRuleRevision.objects.filter(pk=waste_rule_revision_id).exists():
        raise NotFound()
    refuse(
        R4.WASTE_RULE_NOT_APPROVED,
        field="waste_rule_revision_id",
        detail="no waste-rule library is approved; waste is set per line (DEC-031 (a))",
    )


def apply_bom_import(caller: Caller, bom_import_id: uuid.UUID, **_kw: Any) -> None:
    """DEC-031 (a): old workbook columns map to lines only after engineering confirms the column map on a dry
    run - until then an import is never applied (``RULE_NOT_APPROVED``)."""
    authorize(caller, MANAGE)
    refuse(
        R4.BOM_IMPORT_MAPPING_NOT_APPROVED,
        field="bom_import_id",
        detail="the legacy column map is not confirmed by engineering (DEC-031 (a))",
    )
