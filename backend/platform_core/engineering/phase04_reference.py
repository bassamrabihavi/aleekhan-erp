"""PHASE_04 / 04.4 use cases behind the routed operations that the 04.3 engine did not cover yet: reference
data
(material roles, colour / finish / print lists, resource classes, operation templates, waste-rule revisions),
legacy BOM import staging, and the small DRAFT edits of a BOM / OPC revision and a time study.

Same service style as the 04.3 modules: permission first (403 / 404 / 401 fresh MFA via ``authorize``), one
unit of
work per write (write + audit + catalogued outbox event), the caller's ``expected_version`` on every change
of an
existing row (412), stable refusal reasons of ``phase04_refusals``. Decisions applied (APPROVED 2026-12-17):

* DEC-031 (a): a waste-rule revision can be drafted and submitted (the library is optional); its
  **approval** stays
  closed (``bom.approve_waste_rule_revision``). A legacy BOM workbook is only **staged** (file + hash
  recorded,
  nothing read, every count 0 = "not read yet"): the dry-run reader and the column map wait for the
  engineering-confirmed map; ``apply`` stays closed.
* DEC-010 (a): operation templates are reference routes - drafted and edited, never approved generically
  (``opc.approve_operation_template``). The output unit of a template follows DEC-058 (SHOE = PAIR, every
  other
  family PIECE); it is derived, never typed.
* DEC-080 (b): a time study edit never adds an operator identity (observers are platform users).

A child edit of a BOM / OPC revision uses the revision's ``expected_version`` (the revision is the optimistic
lock unit of its children, as in 04.3) and moves it.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterable
from decimal import Decimal
from typing import Any, Final

from django.db import connection
from django.db.models import Max
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.documents.models import DocumentRevision
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import unit_of_work
from platform_core.material.aliases import fold
from platform_core.material.models import MaterialItem, MaterialKind
from platform_core.product_identity.models import StyleRevision

from . import bom as _bom
from . import opc as _opc
from . import time_study as _ts
from .bom_models import (
    ROLE_CODE_PATTERN,
    BomImport,
    BomLine,
    BomNode,
    BomRevision,
    CatalogueStatus,
    Colour,
    Finish,
    MaterialRole,
    NodeKind,
    PrintType,
    WasteRule,
    WasteRuleRevision,
    WasteScope,
)
from .common import authorize, check_version, lock
from .models import DieRevision, RevisionStatus
from .opc_models import (
    OPERATION_CODE_PATTERN,
    Family,
    OpcOperation,
    OpcResourceRequirement,
    OpcRevision,
    OperationKind,
    OperationTemplate,
    ResourceClass,
    TemplateProvenance,
)
from .phase04_common import bump, decimal_text, edge4, reason4, record4, text
from .phase04_machines import MACHINES4
from .phase04_refusals import R4, refuse
from .time_models import StudyStatus, TimeStudy

ROLE_RES: Final = "engineering.material_role"
ATTR_RES: Final = "engineering.bom_attribute"
CLASS_RES: Final = "engineering.resource_class"
TEMPLATE_RES: Final = "engineering.operation_template"
WASTE_RES: Final = "engineering.waste_rule"
IMPORT_RES: Final = "engineering.bom_import"
BOM_REFERENCE: Final = "engineering.bom_reference.manage"
ATTRIBUTE_MODELS: Final[dict[str, Any]] = {"COLOUR": Colour, "FINISH": Finish, "PRINT_TYPE": PrintType}
LEGACY_LAYOUT: Final = "UNCONFIRMED"  # DEC-031 (a): the column map is not confirmed; nothing is read yet
PAIR_FAMILY: Final = Family.SHOE  # DEC-058: shoe = pair, every other family piece


def _catalogue_status(table: str, src: str, dst: str) -> None:
    if src != dst:
        edge4(MACHINES4[(table, "status")], src, dst)


def _texts(values: Any, *, field: str, max_items: int = 50, max_len: int = 200) -> list[str]:
    if values is None:
        return []
    if not isinstance(values, list | tuple) or len(values) > max_items:
        refuse(R4.INVALID, field=field)
    out: list[str] = []
    for v in values:
        t = text(v, field=field, max_len=max_len, required=True)
        if t not in out:
            out.append(t)
    return out


# ============================================================================================ material roles
def create_material_role(
    caller: Caller,
    *,
    code: str,
    label_fa: str,
    display_prefix_fa: str = "",
    sort_order: int = 0,
    request_id: uuid.UUID | None = None,
) -> MaterialRole:
    """A new material role (DEC-031 (a): the role list is reference data, never a column)."""
    authorize(caller, BOM_REFERENCE)
    c = text(code, field="code", max_len=32, required=True)
    if not re.fullmatch(ROLE_CODE_PATTERN, c):
        refuse(R4.INVALID, field="code", detail="an upper-case system code")
    label = text(label_fa, field="label_fa", max_len=60, required=True)
    prefix = text(display_prefix_fa, field="display_prefix_fa", max_len=30)
    if not isinstance(sort_order, int) or isinstance(sort_order, bool) or not 0 <= sort_order <= 9999:
        refuse(R4.INVALID, field="sort_order")
    with unit_of_work(caller.context(request_id)) as uow:
        if MaterialRole.objects.filter(code=c).exists():
            refuse(R4.INVALID, field="code", detail="the role code exists")
        r = MaterialRole.objects.create(
            code=c,
            label_fa=label,
            display_prefix_fa=prefix,
            sort_order=sort_order,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        r.refresh_from_db()
        record4(
            uow,
            resource=ROLE_RES,
            verb="create",
            event="created",
            obj=r,
            payload={"code": r.code, "status": r.status},
            after={"status": r.status},
        )
    return r


def update_material_role(
    caller: Caller,
    code: str,
    *,
    expected_version: int,
    request_id: uuid.UUID | None = None,
    **fields: Any,
) -> MaterialRole:
    """Label, display prefix, order or status (ACTIVE <-> RETIRED). The code never changes; a retired role is
    refused on new lines, existing lines keep it."""
    authorize(caller, BOM_REFERENCE)
    unknown = set(fields) - {"label_fa", "display_prefix_fa", "sort_order", "status"}
    if unknown:
        refuse(R4.INVALID, field=sorted(unknown)[0])
    values: dict[str, Any] = {}
    if "label_fa" in fields:
        values["label_fa"] = text(fields["label_fa"], field="label_fa", max_len=60, required=True)
    if "display_prefix_fa" in fields:
        values["display_prefix_fa"] = text(fields["display_prefix_fa"], field="display_prefix_fa", max_len=30)
    if "sort_order" in fields:
        so = fields["sort_order"]
        if not isinstance(so, int) or isinstance(so, bool) or not 0 <= so <= 9999:
            refuse(R4.INVALID, field="sort_order")
        values["sort_order"] = so
    if "status" in fields and fields["status"] not in CatalogueStatus.values:
        refuse(R4.INVALID, field="status")
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(MaterialRole, code)
        check_version(r, expected_version)
        before = r.status
        if "status" in fields:
            _catalogue_status("engineering_material_role", before, fields["status"])
            values["status"] = fields["status"]
        MaterialRole.objects.filter(pk=r.pk).update(updated_by_id=caller.user_id, **values)
        r.refresh_from_db()
        record4(
            uow,
            resource=ROLE_RES,
            verb="change",
            event="changed",
            obj=r,
            payload={"code": r.code, "status": r.status},
            before={"status": before},
            after={"status": r.status},
            scope={"fields": sorted(values)},
        )
    return r


# ====================================================================================== colour / finish /
# print
def find_attribute(attribute_id: uuid.UUID) -> tuple[str, Any]:
    """(kind, row) of a controlled list value; 404 if no list has it."""
    for kind, model in ATTRIBUTE_MODELS.items():
        row = model.objects.filter(pk=attribute_id).first()
        if row is not None:
            return kind, row
    raise NotFound()


def _attr_payload(kind: str, row: Any) -> dict[str, Any]:
    return {"id": str(row.pk), "kind": kind, "status": row.status}


def create_bom_attribute(
    caller: Caller,
    *,
    kind: str,
    label_fa: str,
    legacy_texts: Iterable[str] | None = None,
    request_id: uuid.UUID | None = None,
) -> Any:
    """A colour / finish / print value (DEC-031 (a) controlled lists); the old free texts are kept as
    ``legacy_texts``. One ACTIVE value per folded label (DB UNIQUE)."""
    authorize(caller, BOM_REFERENCE)
    model = ATTRIBUTE_MODELS.get(kind)
    if model is None:
        refuse(R4.INVALID, field="kind")
    label = text(label_fa, field="label_fa", max_len=100, required=True)
    key = fold(label)
    if not key:
        refuse(R4.REQUIRED, field="label_fa")
    legacy = _texts(list(legacy_texts) if legacy_texts is not None else None, field="legacy_texts")
    with unit_of_work(caller.context(request_id)) as uow:
        if model.objects.filter(label_folded=key, status=CatalogueStatus.ACTIVE).exists():
            refuse(R4.INVALID, field="label_fa", detail="an active value with this label exists")
        row = model.objects.create(
            label_fa=label,
            label_folded=key[:100],
            legacy_texts=legacy,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        row.refresh_from_db()
        record4(
            uow,
            resource=ATTR_RES,
            verb="create",
            event="created",
            obj=row,
            payload=_attr_payload(kind, row),
            after={"status": row.status},
        )
    return row


def update_bom_attribute(
    caller: Caller,
    attribute_id: uuid.UUID,
    *,
    expected_version: int,
    request_id: uuid.UUID | None = None,
    **fields: Any,
) -> tuple[str, Any]:
    authorize(caller, BOM_REFERENCE)
    unknown = set(fields) - {"label_fa", "legacy_texts", "status"}
    if unknown:
        refuse(R4.INVALID, field=sorted(unknown)[0])
    kind, _row = find_attribute(attribute_id)
    model = ATTRIBUTE_MODELS[kind]
    values: dict[str, Any] = {}
    if "label_fa" in fields:
        values["label_fa"] = text(fields["label_fa"], field="label_fa", max_len=100, required=True)
        values["label_folded"] = fold(values["label_fa"])[:100]
        if not values["label_folded"]:
            refuse(R4.REQUIRED, field="label_fa")
    if "legacy_texts" in fields:
        values["legacy_texts"] = _texts(fields["legacy_texts"], field="legacy_texts")
    if "status" in fields and fields["status"] not in CatalogueStatus.values:
        refuse(R4.INVALID, field="status")
    with unit_of_work(caller.context(request_id)) as uow:
        row = lock(model, attribute_id)
        check_version(row, expected_version)
        before = row.status
        if "status" in fields:
            _catalogue_status(model._meta.db_table, before, fields["status"])
            values["status"] = fields["status"]
        target_status = values.get("status", before)
        key = values.get("label_folded", row.label_folded)
        if (
            target_status == CatalogueStatus.ACTIVE
            and model.objects.filter(label_folded=key, status=CatalogueStatus.ACTIVE)
            .exclude(pk=row.pk)
            .exists()
        ):
            refuse(R4.INVALID, field="label_fa", detail="an active value with this label exists")
        model.objects.filter(pk=row.pk).update(updated_by_id=caller.user_id, **values)
        row.refresh_from_db()
        record4(
            uow,
            resource=ATTR_RES,
            verb="change",
            event="changed",
            obj=row,
            payload=_attr_payload(kind, row),
            before={"status": before},
            after={"status": row.status},
            scope={"fields": sorted(k for k in values if k != "label_folded")},
        )
    return kind, row


# ============================================================================================ resource
# classes
def update_resource_class(
    caller: Caller,
    resource_class_id: uuid.UUID,
    *,
    expected_version: int,
    request_id: uuid.UUID | None = None,
    **fields: Any,
) -> ResourceClass:
    """Label or status of an OPC resource class (kind and code never change)."""
    authorize(caller, _opc.REFERENCE)
    unknown = set(fields) - {"label_fa", "status"}
    if unknown:
        refuse(R4.INVALID, field=sorted(unknown)[0])
    values: dict[str, Any] = {}
    if "label_fa" in fields:
        values["label_fa"] = text(fields["label_fa"], field="label_fa", max_len=100, required=True)
    if "status" in fields and fields["status"] not in CatalogueStatus.values:
        refuse(R4.INVALID, field="status")
    with unit_of_work(caller.context(request_id)) as uow:
        rc = lock(ResourceClass, resource_class_id)
        check_version(rc, expected_version)
        before = rc.status
        if "status" in fields:
            _catalogue_status("engineering_resource_class", before, fields["status"])
            values["status"] = fields["status"]
        ResourceClass.objects.filter(pk=rc.pk).update(updated_by_id=caller.user_id, **values)
        rc.refresh_from_db()
        record4(
            uow,
            resource=CLASS_RES,
            verb="change",
            event="changed",
            obj=rc,
            payload={"id": str(rc.pk), "kind": rc.kind, "status": rc.status},
            before={"status": before},
            after={"status": rc.status},
            scope={"fields": sorted(values)},
        )
    return rc


# ========================================================================================= operation
# templates
def template_output_uom(family: str) -> str:
    """DEC-058: the order unit of a family - SHOE = PAIR, every other family PIECE (derived, never typed)."""
    return "PAIR" if family == PAIR_FAMILY else "PIECE"


def _template_payload(t: OperationTemplate) -> dict[str, Any]:
    return {"id": str(t.pk), "revision_no": t.revision_no, "status": t.status}


def create_operation_template(
    caller: Caller,
    *,
    family: str,
    operation_code: str,
    title_fa: str,
    op_kind: str,
    provenance: str,
    route_stage: str = "",
    optional: bool = False,
    legacy_aliases: Iterable[str] | None = None,
    change_reason: str = "",
    request_id: uuid.UUID | None = None,
) -> OperationTemplate:
    """A DRAFT reference-route operation (a new revision when the code exists). DEC-010 (a): a template is
    never
    approved generically; routes are approved style by style. One open (DRAFT / SUBMITTED) revision per
    code."""
    authorize(caller, _opc.REFERENCE)
    if family not in Family.values:
        refuse(R4.INVALID, field="family")
    code = text(operation_code, field="operation_code", max_len=16, required=True)
    if not re.fullmatch(OPERATION_CODE_PATTERN, code):
        refuse(R4.INVALID, field="operation_code")
    title = text(title_fa, field="title_fa", max_len=200, required=True)
    if op_kind not in OperationKind.values:
        refuse(R4.INVALID, field="op_kind")
    if provenance not in TemplateProvenance.values:
        refuse(R4.INVALID, field="provenance")
    stage = text(route_stage, field="route_stage", max_len=60)
    aliases = _texts(list(legacy_aliases) if legacy_aliases is not None else None, field="legacy_aliases")
    with unit_of_work(caller.context(request_id)) as uow:
        with connection.cursor() as cur:  # serialise revisions of one code (no row to lock before the first)
            cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [f"operation_template:{code}"])
        rows = OperationTemplate.objects.filter(operation_code=code)
        if rows.filter(status__in=(RevisionStatus.DRAFT, RevisionStatus.SUBMITTED)).exists():
            refuse(R4.OPEN_REVISION_EXISTS, field="operation_code")
        if rows.exclude(family=family).exists():
            refuse(R4.INVALID, field="family", detail="the operation code belongs to another family")
        last = rows.aggregate(m=Max("revision_no"))["m"] or 0
        why = (
            reason4(change_reason, field="change_reason")
            if last
            else text(change_reason, field="change_reason", max_len=1000)
        )
        parent = rows.filter(status=RevisionStatus.APPROVED).first() or rows.order_by("-revision_no").first()
        t = OperationTemplate.objects.create(
            operation_code=code,
            family=family,
            title_fa=title,
            route_stage=stage,
            op_kind=op_kind,
            optional=bool(optional),
            provenance_tag=provenance,
            legacy_aliases=aliases,
            revision_no=last + 1,
            parent_revision=parent,
            change_reason=why,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        t.refresh_from_db()
        record4(
            uow,
            resource=TEMPLATE_RES,
            verb="create",
            event="created",
            obj=t,
            payload=_template_payload(t),
            after={"status": t.status},
            scope={"family": family},
        )
    return t


def update_operation_template(
    caller: Caller,
    template_id: uuid.UUID,
    *,
    expected_version: int,
    request_id: uuid.UUID | None = None,
    **fields: Any,
) -> OperationTemplate:
    """Edit a DRAFT template revision (title, stage, kind, optional, legacy aliases)."""
    authorize(caller, _opc.REFERENCE)
    unknown = set(fields) - {"title_fa", "route_stage", "op_kind", "optional", "legacy_aliases"}
    if unknown:
        refuse(R4.INVALID, field=sorted(unknown)[0])
    values: dict[str, Any] = {}
    if "title_fa" in fields:
        values["title_fa"] = text(fields["title_fa"], field="title_fa", max_len=200, required=True)
    if "route_stage" in fields:
        values["route_stage"] = text(fields["route_stage"], field="route_stage", max_len=60)
    if "op_kind" in fields:
        if fields["op_kind"] not in OperationKind.values:
            refuse(R4.INVALID, field="op_kind")
        values["op_kind"] = fields["op_kind"]
    if "optional" in fields:
        if not isinstance(fields["optional"], bool):
            refuse(R4.INVALID, field="optional")
        values["optional"] = fields["optional"]
    if "legacy_aliases" in fields:
        values["legacy_aliases"] = _texts(fields["legacy_aliases"], field="legacy_aliases")
    with unit_of_work(caller.context(request_id)) as uow:
        t = lock(OperationTemplate, template_id)
        check_version(t, expected_version)
        if t.status != RevisionStatus.DRAFT:
            refuse(
                R4.REVISION_IMMUTABLE, field="operation_template", detail="only a DRAFT revision is edited"
            )
        OperationTemplate.objects.filter(pk=t.pk).update(updated_by_id=caller.user_id, **values)
        t.refresh_from_db()
        record4(
            uow,
            resource=TEMPLATE_RES,
            verb="change",
            event="changed",
            obj=t,
            payload=_template_payload(t),
            scope={"fields": sorted(values)},
        )
    return t


# ============================================================================================ waste rules
def waste_scope_ref(rule: WasteRule) -> str:
    if rule.scope_kind == WasteScope.ROLE:
        return str(rule.role_id)
    if rule.scope_kind == WasteScope.MATERIAL_KIND:
        return str(rule.material_kind)
    return str(rule.material_id)


def _waste_payload(r: WasteRuleRevision) -> dict[str, Any]:
    return {"id": str(r.pk), "revision_no": r.revision_no, "status": r.status}


def create_waste_rule_revision(
    caller: Caller,
    *,
    scope_kind: str,
    scope_ref: str,
    waste_rate: Any,
    reason: str,
    waste_rule_revision_id: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> WasteRuleRevision:
    """A DRAFT waste-rule revision (fraction of the net quantity, with its reason). ``waste_rule_revision_id``
    names an earlier revision of the same rule (a new revision of it); otherwise the rule of the scope is
    found
    or created. DEC-031 (a): approval stays closed - the value never reaches a BOM line before that."""
    authorize(caller, _bom.MANAGE)
    if scope_kind not in WasteScope.values:
        refuse(R4.INVALID, field="scope_kind")
    ref = text(scope_ref, field="scope_ref", max_len=64, required=True)
    rate = decimal_text(waste_rate, field="waste_rate", nullable=False, max_value=_MAX_RATE)
    why = reason4(reason)
    scope: dict[str, Any] = {"role_id": None, "material_kind": None, "material_id": None}
    if scope_kind == WasteScope.ROLE:
        if not MaterialRole.objects.filter(code=ref, status=CatalogueStatus.ACTIVE).exists():
            refuse(R4.INVALID, field="scope_ref", detail="unknown or retired material role")
        scope["role_id"] = ref
    elif scope_kind == WasteScope.MATERIAL_KIND:
        if ref not in MaterialKind.values:
            refuse(R4.INVALID, field="scope_ref", detail="unknown material kind")
        scope["material_kind"] = ref
    else:
        try:
            mid = uuid.UUID(ref)
        except ValueError:
            refuse(R4.INVALID, field="scope_ref", detail="a material id")
        if not MaterialItem.objects.filter(pk=mid).exists():
            refuse(R4.INVALID, field="scope_ref", detail="unknown material")
        scope["material_id"] = mid
    with unit_of_work(caller.context(request_id)) as uow:
        if waste_rule_revision_id is not None:
            earlier = WasteRuleRevision.objects.filter(pk=waste_rule_revision_id).first()
            if earlier is None:
                raise NotFound()
            rule = lock(WasteRule, earlier.waste_rule_id)
            if rule.scope_kind != scope_kind or waste_scope_ref(rule) != str(scope[_SCOPE_FIELD[scope_kind]]):
                refuse(R4.INVALID, field="scope_ref", detail="a new revision keeps the rule's scope")
        else:
            with connection.cursor() as cur:
                cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [f"waste_rule:{scope_kind}:{ref}"])
            rule = WasteRule.objects.filter(
                scope_kind=scope_kind, status=CatalogueStatus.ACTIVE, **scope
            ).first() or WasteRule.objects.create(
                scope_kind=scope_kind, created_by_id=caller.user_id, updated_by_id=caller.user_id, **scope
            )
        revs = WasteRuleRevision.objects.filter(waste_rule=rule)
        if revs.filter(status__in=(RevisionStatus.DRAFT, RevisionStatus.SUBMITTED)).exists():
            refuse(R4.OPEN_REVISION_EXISTS, field="waste_rule")
        last = revs.aggregate(m=Max("revision_no"))["m"] or 0
        parent = revs.filter(status=RevisionStatus.APPROVED).first() or revs.order_by("-revision_no").first()
        r = WasteRuleRevision.objects.create(
            waste_rule=rule,
            waste_rate=rate,
            reason=why,
            revision_no=last + 1,
            parent_revision=parent,
            change_reason=why if last else "",
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        r.refresh_from_db()
        record4(
            uow,
            resource=WASTE_RES,
            verb="create",
            event="created",
            obj=r,
            payload=_waste_payload(r),
            after={"status": r.status},
            scope={"scope_kind": scope_kind},
        )
    return r


_MAX_RATE: Final = Decimal("999.999999")  # numeric(9,6)
_SCOPE_FIELD: Final[dict[str, str]] = {
    WasteScope.ROLE: "role_id",
    WasteScope.MATERIAL_KIND: "material_kind",
    WasteScope.MATERIAL: "material_id",
}


def submit_waste_rule_revision(
    caller: Caller, revision_id: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> WasteRuleRevision:
    authorize(caller, _bom.MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(WasteRuleRevision, revision_id)
        check_version(r, expected_version)
        edge4(MACHINES4[("engineering_waste_rule_revision", "status")], r.status, RevisionStatus.SUBMITTED)
        WasteRuleRevision.objects.filter(pk=r.pk).update(
            status=RevisionStatus.SUBMITTED,
            submitted_by_id=caller.user_id,
            submitted_at=Now(),
            updated_by_id=caller.user_id,
        )
        r.refresh_from_db()
        record4(
            uow,
            resource=WASTE_RES,
            verb="submit",
            event="submitted",
            obj=r,
            payload=_waste_payload(r),
            before={"status": RevisionStatus.DRAFT},
            after={"status": r.status},
        )
    return r


# ============================================================================================ legacy BOM
# import
def stage_bom_import(
    caller: Caller,
    *,
    document_revision_id: uuid.UUID,
    target_style_revision_id: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> tuple[BomImport, bool]:
    """Record a legacy BOM workbook (a CLEAN ``xlsx`` document revision) as a STAGED import: the file and its
    SHA-256 only. DEC-031 (a): nothing is read or mapped before engineering confirms the column map on a
    dry run
    (counts stay 0 = "not read yet"). The same file again returns the existing import (``created`` False)."""
    authorize(caller, _bom.MANAGE)
    doc = DocumentRevision.objects.filter(pk=document_revision_id).first()
    if doc is None:
        raise NotFound()
    if doc.scan_status != "CLEAN" or doc.upload_type_id != "xlsx":
        refuse(R4.INVALID, field="document_revision_id", detail="a CLEAN xlsx document revision")
    if (
        target_style_revision_id is not None
        and not StyleRevision.objects.filter(pk=target_style_revision_id).exists()
    ):
        raise NotFound()
    existing = BomImport.objects.filter(source_sha256=doc.sha256, layout_version=LEGACY_LAYOUT).first()
    if existing is not None:
        return existing, False
    with unit_of_work(caller.context(request_id)) as uow:
        imp = BomImport.objects.create(
            document_revision_id=doc.pk,
            source_sha256=doc.sha256,
            layout_version=LEGACY_LAYOUT,
            target_style_revision_id=target_style_revision_id,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        imp.refresh_from_db()
        record4(
            uow,
            resource=IMPORT_RES,
            verb="stage",
            event="staged",
            obj=imp,
            payload={"id": str(imp.pk), "state": imp.state, "source_sha256": imp.source_sha256},
            after={"state": imp.state},
            scope={"decision": "DEC-031"},
        )
    return imp, True


# ============================================================================================ BOM edits
def update_bom_revision(
    caller: Caller,
    bom_revision_id: uuid.UUID,
    *,
    expected_version: int,
    request_id: uuid.UUID | None = None,
    **fields: Any,
) -> BomRevision:
    """Note / change reason of a DRAFT revision (the first revision may have an empty reason)."""
    authorize(caller, _bom.MANAGE)
    unknown = set(fields) - {"note", "change_reason"}
    if unknown:
        refuse(R4.INVALID, field=sorted(unknown)[0])
    values: dict[str, Any] = {}
    if "note" in fields:
        values["note"] = text(fields["note"], field="note", max_len=2000)
    if "change_reason" in fields:
        values["change_reason"] = reason4(fields["change_reason"], field="change_reason")
    with unit_of_work(caller.context(request_id)) as uow:
        r = _bom._draft(bom_revision_id, expected_version)
        BomRevision.objects.filter(pk=r.pk).update(updated_by_id=caller.user_id, **values)
        _bom._changed(uow, r, "HEADER_CHANGED", r.pk)
    return r


def bom_node_revision(node_id: uuid.UUID) -> uuid.UUID:
    rev = BomNode.objects.filter(pk=node_id).values_list("bom_revision_id", flat=True).first()
    if rev is None:
        raise NotFound()
    return rev


def update_node(
    caller: Caller,
    node_id: uuid.UUID,
    *,
    expected_version: int,
    request_id: uuid.UUID | None = None,
    **fields: Any,
) -> BomNode:
    """Edit a node of a DRAFT revision (PATCH: only the given fields). ``expected_version`` is the revision's
    version. The node kind and parent never change (remove + add); cut fields belong to a PART."""
    authorize(caller, _bom.MANAGE)
    allowed = {"name_fa", "qty_per_parent", "qty_uom", "sort_order", *_bom.PART_FIELDS}
    unknown = set(fields) - allowed
    if unknown:
        refuse(R4.INVALID, field=sorted(unknown)[0])
    values: dict[str, Any] = {}
    if "name_fa" in fields:
        values["name_fa"] = text(fields["name_fa"], field="name_fa", max_len=200, required=True)
    if "qty_per_parent" in fields:
        values["qty_per_parent"] = decimal_text(
            fields["qty_per_parent"], field="qty_per_parent", positive=True, nullable=False
        )
    if "qty_uom" in fields:
        unit = _bom._unit(fields["qty_uom"], field="qty_uom")
        if unit is None:
            refuse(R4.REQUIRED, field="qty_uom")
        values["qty_uom_id"] = unit
    if "sort_order" in fields:
        so = fields["sort_order"]
        if not isinstance(so, int) or isinstance(so, bool) or so < 0:
            refuse(R4.INVALID, field="sort_order")
        values["sort_order"] = so
    part = {k: fields[k] for k in _bom.PART_FIELDS if k in fields}
    if (
        part.get("die_revision_id")
        and not DieRevision.objects.filter(
            pk=part["die_revision_id"], status=RevisionStatus.APPROVED
        ).exists()
    ):
        refuse(R4.PART_DIE_NOT_USABLE, field="die_revision_id")
    if part.get("print_type_id"):
        part["print_type_id"] = _bom._controlled(PrintType, part["print_type_id"], field="print_type_id")
    if "cut_qty_per_unit" in part and part["cut_qty_per_unit"] is not None:
        cq = part["cut_qty_per_unit"]
        if not isinstance(cq, int) or isinstance(cq, bool) or cq < 1:
            refuse(R4.INVALID, field="cut_qty_per_unit")
    for k in ("crop_direction", "cut_mix_label"):
        if k in part:
            part[k] = text(part[k], field=k, max_len=60)
    if "mirror" in part and part["mirror"] not in ("NONE", "PAIR_LEFT_RIGHT"):
        refuse(R4.INVALID, field="mirror")
    rev_id = bom_node_revision(node_id)
    with unit_of_work(caller.context(request_id)) as uow:
        r = _bom._draft(rev_id, expected_version)
        n = BomNode.objects.select_for_update().get(pk=node_id)
        if n.node_kind != NodeKind.PART and any(v not in (None, "", "NONE") for v in part.values()):
            refuse(R4.BOM_TREE_INVALID, field="node_kind", detail="cut fields belong to a PART")
        if n.parent_node_id is None and ("qty_per_parent" in values or part):
            refuse(R4.BOM_TREE_INVALID, field="node_id", detail="the PRODUCT root is one output unit")
        for k in ("crop_direction", "cut_mix_label"):
            if k in part and part[k] is None:
                part[k] = ""
        if "mirror" in part and part["mirror"] is None:
            part["mirror"] = "NONE"
        BomNode.objects.filter(pk=n.pk).update(updated_by_id=caller.user_id, **values, **part)
        bump(BomRevision, r.pk, caller)
        _bom._changed(uow, r, "NODE_CHANGED", n.pk)
        n.refresh_from_db()
    return n


def reorder_lines(
    caller: Caller,
    bom_revision_id: uuid.UUID,
    *,
    expected_version: int,
    node_id: uuid.UUID,
    role_code: str,
    line_ids: list[uuid.UUID],
    request_id: uuid.UUID | None = None,
) -> list[BomLine]:
    """New display order 1..n of the lines of one (node, role); the list is exactly those lines (no line
    added,
    dropped or moved to another slot; identities never change - 05_06 API). One statement set under the
    deferrable slot UNIQUE."""
    authorize(caller, _bom.MANAGE)
    if len(set(line_ids)) != len(line_ids):
        refuse(R4.INVALID, field="bom_line_ids", detail="a line is listed twice")
    with unit_of_work(caller.context(request_id)) as uow:
        r = _bom._draft(bom_revision_id, expected_version)
        current = list(
            BomLine.objects.select_for_update().filter(bom_revision=r, node_id=node_id, role_id=role_code)
        )
        if not current or {ln.pk for ln in current} != set(line_ids):
            refuse(R4.INVALID, field="bom_line_ids", detail="exactly the lines of this node and role")
        for i, lid in enumerate(line_ids, start=1):
            BomLine.objects.filter(pk=lid).update(display_order=i, updated_by_id=caller.user_id)
        bump(BomRevision, r.pk, caller)
        _bom._changed(uow, r, "LINES_REORDERED", node_id)
    return list(BomLine.objects.filter(bom_revision_id=bom_revision_id, node_id=node_id, role_id=role_code))


# ============================================================================================ OPC edits
def opc_operation_revision(operation_id: uuid.UUID) -> uuid.UUID:
    rev = OpcOperation.objects.filter(pk=operation_id).values_list("opc_revision_id", flat=True).first()
    if rev is None:
        raise NotFound()
    return rev


def update_operation(
    caller: Caller,
    operation_id: uuid.UUID,
    *,
    expected_version: int,
    request_id: uuid.UUID | None = None,
    **fields: Any,
) -> OpcOperation:
    """Edit an operation of a DRAFT OPC revision (``expected_version`` = the revision's). A WAIT needs no
    person
    (``WAIT_HAS_PERSONS``); the BOM node belongs to a BOM of the same style revision."""
    authorize(caller, _opc.MANAGE)
    allowed = {
        "seq_label",
        "title_fa",
        "op_kind",
        "optional",
        "alternative_group",
        "min_persons",
        "max_persons",
        "bom_node_id",
        "quality_gate",
    }
    unknown = set(fields) - allowed
    if unknown:
        refuse(R4.INVALID, field=sorted(unknown)[0])
    rev_id = opc_operation_revision(operation_id)
    with unit_of_work(caller.context(request_id)) as uow:
        r = _opc._draft(rev_id, expected_version)
        op = OpcOperation.objects.select_for_update().get(pk=operation_id)
        values: dict[str, Any] = {}
        if "seq_label" in fields:
            seq = text(fields["seq_label"], field="seq_label", max_len=16, required=True)
            if OpcOperation.objects.filter(opc_revision=r, seq_label=seq).exclude(pk=op.pk).exists():
                refuse(R4.INVALID, field="seq_label", detail="the sequence label is used in this revision")
            values["seq_label"] = seq
        if "title_fa" in fields:
            values["title_fa"] = text(fields["title_fa"], field="title_fa", max_len=200, required=True)
        if "op_kind" in fields:
            if fields["op_kind"] not in OperationKind.values:
                refuse(R4.INVALID, field="op_kind")
            values["op_kind"] = fields["op_kind"]
        for b in ("optional", "quality_gate"):
            if b in fields:
                if not isinstance(fields[b], bool):
                    refuse(R4.INVALID, field=b)
                values[b] = fields[b]
        if "alternative_group" in fields:
            values["alternative_group"] = text(
                fields["alternative_group"], field="alternative_group", max_len=32
            )
        for name in ("min_persons", "max_persons"):
            if name in fields:
                v = fields[name]
                if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 99:
                    refuse(R4.INVALID, field=name)
                values[name] = v
        lo = values.get("min_persons", op.min_persons)
        hi = values.get("max_persons", op.max_persons)
        if hi < lo:
            refuse(R4.INVALID, field="max_persons")
        if values.get("op_kind", op.op_kind) == OperationKind.WAIT and (lo or hi):
            refuse(R4.WAIT_HAS_PERSONS, field="max_persons", detail="a wait / cure needs no person-minutes")
        if "bom_node_id" in fields:
            node = fields["bom_node_id"]
            if (
                node is not None
                and not BomNode.objects.filter(
                    pk=node, bom_revision__style_revision_id=r.style_revision_id
                ).exists()
            ):
                refuse(
                    R4.INVALID,
                    field="bom_node_id",
                    detail="the node belongs to a BOM of the same style revision",
                )
            values["bom_node_id"] = node
        OpcOperation.objects.filter(pk=op.pk).update(updated_by_id=caller.user_id, **values)
        bump(OpcRevision, r.pk, caller)
        _opc._changed(uow, r, "OPERATION_CHANGED", op.pk)
        op.refresh_from_db()
    return op


def requirement_revision(requirement_id: uuid.UUID) -> uuid.UUID:
    rev = (
        OpcResourceRequirement.objects.filter(pk=requirement_id)
        .values_list("opc_revision_id", flat=True)
        .first()
    )
    if rev is None:
        raise NotFound()
    return rev


def remove_resource_requirement(
    caller: Caller,
    requirement_id: uuid.UUID,
    *,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> OpcRevision:
    authorize(caller, _opc.MANAGE)
    rev_id = requirement_revision(requirement_id)
    with unit_of_work(caller.context(request_id)) as uow:
        r = _opc._draft(rev_id, expected_version)
        deleted, _ = OpcResourceRequirement.objects.filter(pk=requirement_id, opc_revision=r).delete()
        if not deleted:  # pragma: no cover - the requirement was read above inside the same revision
            raise NotFound()
        bump(OpcRevision, r.pk, caller)
        _opc._changed(uow, r, "RESOURCE_REMOVED", requirement_id)
    return r


# ============================================================================================ time study edit
def update_study(
    caller: Caller,
    study_id: uuid.UUID,
    *,
    expected_version: int,
    request_id: uuid.UUID | None = None,
    **fields: Any,
) -> TimeStudy:
    """Purpose, method text, planned-sample note or observer list of a PLANNED / COLLECTING study.
    Observers are
    platform users only (DEC-080 (b), DB trigger); the owner never changes."""
    authorize(caller, _ts.MANAGE)
    unknown = set(fields) - {"purpose", "method_text", "planned_sample_note", "observer_ids"}
    if unknown:
        refuse(R4.INVALID, field=sorted(unknown)[0])
    values: dict[str, Any] = {}
    if "purpose" in fields:
        values["purpose"] = text(fields["purpose"], field="purpose", max_len=2000, required=True, min_len=3)
    if "method_text" in fields:
        values["method_text"] = text(fields["method_text"], field="method_text", max_len=2000)
    if "planned_sample_note" in fields:
        values["planned_sample_note"] = text(
            fields["planned_sample_note"], field="planned_sample_note", max_len=2000
        )
    if "observer_ids" in fields:
        raw = fields["observer_ids"]
        if not isinstance(raw, list | tuple) or len(raw) > 20:
            refuse(R4.INVALID, field="observer_ids")
        values["observer_ids"] = sorted({str(uuid.UUID(str(u))) for u in raw})
    with unit_of_work(caller.context(request_id)) as uow:
        s = lock(TimeStudy, study_id)
        check_version(s, expected_version)
        if s.status not in (StudyStatus.STUDY_PLANNED, StudyStatus.COLLECTING):
            refuse(R4.STATE_NOT_ALLOWED, field="status", detail="a closed / cancelled study is not edited")
        TimeStudy.objects.filter(pk=s.pk).update(updated_by_id=caller.user_id, **values)
        s.refresh_from_db()
        record4(
            uow,
            resource=_ts.STUDY_RES,
            verb="change",
            event="changed",
            obj=s,
            payload={"id": str(s.pk), "study_no": s.study_no, "status": s.status},
            scope={"fields": sorted(values), "observers": len(s.observer_ids or [])},
        )
    return s
