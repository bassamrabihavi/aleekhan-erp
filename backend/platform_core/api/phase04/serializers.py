"""PHASE_04 read models (contract 0.12.0-draft, 04.4): the engine rows as the OpenAPI schemas name them.

* Every figure comes from a stored row or an engine computation; an unknown value is ``null`` (never 0), a
  time
  value that is not a PUBLISHED standard is ``NO_APPROVED_STANDARD`` (TIME-01), the time-study candidate is
  the
  DEC-011 marker until the method sheet is signed.
* Lists are serialised per page in one batch (counts and related rows read once per page, never per row).
* No person identity beyond the platform user ids the contract names (observer, decider; DEC-080).
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from decimal import Decimal
from typing import Any, Final

from django.db.models import Count, Q

from platform_core.engineering.bom import display_label
from platform_core.engineering.bom_models import (
    BomImport,
    BomLine,
    BomNode,
    BomRevision,
    LineResolution,
    MaterialRole,
    WasteRuleRevision,
)
from platform_core.engineering.opc_models import (
    OpcDependency,
    OpcOperation,
    OpcResourceRequirement,
    OpcRevision,
    OperationTemplate,
    ResourceClass,
)
from platform_core.engineering.phase04_common import dec_text
from platform_core.engineering.phase04_reference import template_output_uom, waste_scope_ref
from platform_core.engineering.production_sheets import verify_production_sheet
from platform_core.engineering.sheet_models import ProductionSheet
from platform_core.engineering.time_models import (
    StandardStatus,
    StyleTimeGroup,
    StyleTimeGroupMember,
    TimeObservation,
    TimeObservationCorrection,
    TimePolicy,
    TimeStandard,
    TimeStudy,
)
from platform_core.material.models import MaterialAlias, MaterialItem, MaterialUom, MaterialUomConversion
from platform_core.product_identity.models import Product, Style

from ..phase01.common import sid, utc, utc_req

UNITS: Final = ("PIECE", "PAIR")
DURATION_FIELDS: Final = {
    "person_min_per_unit": "std_person_min_per_unit",
    "machine_min_per_unit": "std_machine_min_per_unit",
    "setup_person_min_per_batch": "setup_person_min_per_batch",
    "setup_machine_min_per_batch": "setup_machine_min_per_batch",
    "wait_calendar_min": "wait_calendar_min",
}
NO_APPROVED_STANDARD: Final = "NO_APPROVED_STANDARD"
METHOD_NOT_SIGNED: Final = {"status": "RULE_NOT_APPROVED", "decision_id": "DEC-011"}
CORRECTED_KEYS: Final = (
    "start_utc",
    "end_utc",
    "quantity_input",
    "quantity_good",
    "quantity_scrap",
    "person_active_seconds",
    "machine_busy_seconds",
    "waiting_seconds",
    "setup_seconds",
    "batch_size",
)
# Persian text of the problems a validation / preview can list (the stable code is the contract, the text
# is not)
PROBLEM_FA: Final = {
    "BOM_TREE_INVALID": "ساختار درخت BOM معتبر نیست.",
    "BOM_EMPTY": "این BOM هیچ ردیف موادی ندارد.",
    "PART_DIE_NOT_USABLE": "قطعه به نسخهٔ تیغه‌ای اشاره دارد که تأیید نشده است.",
    "BOM_LINE_UNRESOLVED": "ماده این ردیف شناخته نشده است.",
    "BOM_MATERIAL_CODE_NAME_CONFLICT": "کد و نام ماده با هم نمی‌خوانند؛ باید دستی حل شود.",
    "MATERIAL_NOT_LIVE": "ماده این ردیف فعال نیست (مورد اختلاف یا بازنشسته).",
    "BOM_QUANTITY_UNKNOWN": "مقدار مصرف این ردیف معلوم نیست.",
    "WASTE_SOURCE_UNKNOWN": "منبع و مقدار پرت این ردیف معلوم نیست.",
    "WASTE_VALUE_NOT_APPROVED": "مقدار پرت با قاعدهٔ تأییدشده نمی‌خواند.",
    "OPC_EMPTY": "این مسیر هیچ عملیاتی ندارد.",
    "OPC_DEPENDENCY_CYCLE": "وابستگی‌های عملیات یک حلقه می‌سازند.",
    "WAIT_HAS_PERSONS": "عملیات انتظار نباید نفر داشته باشد.",
    "PACKAGE_NOT_RELEASED": "بستهٔ فنی آزادشده یا BOM/OPC تأییدشده برای این سریال نیست.",
    "OUTPUT_UNIT_MISMATCH": "واحد سفارش با واحد خروجی BOM یکی نیست.",
    "STATE_NOT_ALLOWED": "در وضعیت فعلی این کار مجاز نیست.",
}
GENERIC_FA: Final = "این مورد باید بررسی شود."


def _text(value: str) -> str | None:
    return value or None


def _dec(value: Decimal | None) -> str | None:
    return dec_text(value)


def _unit(value: str | None, fallback: str) -> str:
    return value if value in UNITS else fallback


def problem(
    code: str, ref_kind: str | None, ref_id: str | None, severity: str = "BLOCKING"
) -> dict[str, Any]:
    return {
        "code": code[:64],
        "severity": severity,
        "ref_kind": ref_kind,
        "ref_id": (ref_id or None) and str(ref_id)[:64],
        "message_fa": PROBLEM_FA.get(code, GENERIC_FA),
    }


def _revision_fields(r: Any) -> dict[str, Any]:
    return {
        "revision_no": r.revision_no,
        "parent_revision_id": sid(r.parent_revision_id),
        "status": r.status,
        "change_reason": r.change_reason,
        "submitted_at": utc(r.submitted_at),
        "decided_by": sid(r.decided_by_id),
        "decided_at": utc(r.decided_at),
        "created_at": utc_req(r.created_at),
        "created_by": sid(r.created_by_id),
    }


# ============================================================================================ materials
def material_item(m: MaterialItem) -> dict[str, Any]:
    return {
        "material_id": str(m.pk),
        "code": m.code,
        "code_namespace": m.code_namespace,
        "canonical_name_fa": m.canonical_name_fa,
        "base_uom": m.base_uom_id,
        "material_kind": m.material_kind,
        "status": m.status,
        "provenance": m.provenance_kind,
        "as_of": utc(m.as_of),
        "row_version": m.row_version,
    }


def material_uom(u: MaterialUom) -> dict[str, Any]:
    return {"code": u.code, "label_fa": u.label_fa, "unit_group": u.unit_group, "status": u.status}


def material_alias(a: MaterialAlias) -> dict[str, Any]:
    return {
        "material_alias_id": str(a.pk),
        "alias_text_raw": a.alias_text_raw,
        "alias_folded": a.alias_folded,
        "material_id": str(a.material_id),
        "status": a.status,
        "proposed_by": sid(a.created_by_id),
        "decided_by": sid(a.decided_by_id),
        "decided_at": utc(a.decided_at),
        "reason": a.reason,
        "row_version": a.row_version,
    }


def uom_conversion(c: MaterialUomConversion) -> dict[str, Any]:
    return {
        "uom_conversion_id": str(c.pk),
        "from_uom": c.from_uom_id,
        "to_uom": c.to_uom_id,
        "factor": _dec(c.factor),
        "material_id": sid(c.material_id),
        "status": c.status,
        "basis_note": c.basis_note,
        "proposed_by": sid(c.created_by_id),
        "decided_by": sid(c.decided_by_id),
        "decided_at": utc(c.decided_at),
        "row_version": c.row_version,
    }


MATCH_BASIS: Final = {"ALIAS": ("APPROVED_ALIAS", "SIMILAR_ALIAS"), "NAME": ("FOLDED_NAME", "SIMILAR_NAME")}


def match_suggestion(s: dict[str, Any]) -> dict[str, Any]:
    exact = s["score"] == "1.000"
    via = s["via"]
    basis = "CODE_EXACT" if via == "CODE" else MATCH_BASIS[via][0 if exact else 1]
    return {
        "material_id": s["material_id"],
        "code": s["code"],
        "canonical_name_fa": s["canonical_name_fa"],
        "basis": basis,
        "score": s["score"],
    }


# ============================================================================================ reference
def material_role(r: MaterialRole) -> dict[str, Any]:
    return {
        "code": r.code,
        "label_fa": r.label_fa,
        "display_prefix_fa": r.display_prefix_fa,
        "sort_order": r.sort_order,
        "status": r.status,
        "row_version": r.row_version,
    }


def bom_attribute(kind: str, row: Any) -> dict[str, Any]:
    return {
        "bom_attribute_id": str(row.pk),
        "kind": kind,
        "label_fa": row.label_fa,
        "legacy_texts": [str(t) for t in (row.legacy_texts or [])][:50],
        "status": row.status,
        "row_version": row.row_version,
    }


def resource_class(c: ResourceClass) -> dict[str, Any]:
    return {
        "resource_class_id": str(c.pk),
        "kind": c.kind,
        "code": c.code,
        "label_fa": c.label_fa,
        "status": c.status,
        "row_version": c.row_version,
    }


def operation_template(t: OperationTemplate) -> dict[str, Any]:
    return {
        "operation_template_id": str(t.pk),
        "family": t.family,
        "operation_code": t.operation_code,
        "title_fa": t.title_fa,
        "route_stage": t.route_stage,
        "output_uom": _unit(t.output_uom_id, template_output_uom(t.family)),
        "op_kind": t.op_kind,
        "optional": t.optional,
        "provenance": t.provenance_tag,
        "legacy_aliases": [str(a) for a in (t.legacy_aliases or [])][:50],
        **_revision_fields(t),
        "row_version": t.row_version,
    }


def waste_rule(r: WasteRuleRevision) -> dict[str, Any]:
    rule = r.waste_rule
    return {
        "waste_rule_id": str(r.pk),
        "scope_kind": rule.scope_kind,
        "scope_ref": waste_scope_ref(rule),
        "waste_rate": _dec(r.waste_rate),
        "basis": r.basis,
        "reason": r.reason,
        **_revision_fields(r),
        "row_version": r.row_version,
    }


def bom_import(i: BomImport) -> dict[str, Any]:
    return {
        "bom_import_id": str(i.pk),
        "document_revision_id": str(i.document_revision_id),
        "source_sha256": i.source_sha256,
        "layout_version": i.layout_version,
        "state": i.state,
        "row_count": i.rows_total,
        "mapped_count": i.rows_mapped,
        "unmapped_count": i.rows_unmapped,
        "conflict_count": i.conflicts,
        "target_style_revision_id": sid(i.target_style_revision_id),
        "applied_bom_revision_id": sid(i.applied_bom_revision_id),
        "unmapped_cells": list(i.unmapped_cells or [])[:5000],
        "created_at": utc_req(i.created_at),
        "row_version": i.row_version,
    }


# ============================================================================================ BOM
def bom_revisions(rows: Sequence[BomRevision]) -> list[dict[str, Any]]:
    counts: dict[Any, dict[str, Any]] = {
        x["bom_revision_id"]: dict(x)
        for x in BomLine.objects.filter(bom_revision_id__in=[r.pk for r in rows])
        .values("bom_revision_id")
        .annotate(n=Count("id"), open=Count("id", filter=~Q(resolution=LineResolution.RESOLVED)))
    }
    out = []
    for r in rows:
        c = counts.get(r.pk, {})
        out.append(
            {
                "bom_revision_id": str(r.pk),
                "bom_no": r.bom_no,
                "style_revision_id": str(r.style_revision_id),
                "output_uom": r.output_uom_id,
                "origin": r.origin,
                "copied_from_bom_revision_id": sid(r.copied_from_bom_revision_id),
                "bom_import_id": sid(r.bom_import_id),
                "note": r.note,
                "line_count": int(c.get("n", 0)),
                "unresolved_line_count": int(c.get("open", 0)),
                **_revision_fields(r),
                "row_version": r.row_version,
            }
        )
    return out


def bom_revision(r: BomRevision) -> dict[str, Any]:
    return bom_revisions([r])[0]


def bom_node(n: BomNode) -> dict[str, Any]:
    return {
        "bom_node_id": str(n.pk),
        "bom_revision_id": str(n.bom_revision_id),
        "parent_node_id": sid(n.parent_node_id),
        "node_kind": n.node_kind,
        "name_fa": n.name_fa,
        "qty_per_parent": _dec(n.qty_per_parent),
        "qty_uom": n.qty_uom_id,
        "sort_order": n.sort_order,
        "pattern_dxf_artifact_id": sid(n.pattern_dxf_artifact_id),
        "die_revision_id": sid(n.die_revision_id),
        "skiving_plan_id": sid(n.skiving_plan_id),
        "cut_qty_per_unit": n.cut_qty_per_unit,
        "mirror": n.mirror,
        "crop_direction": n.crop_direction,
        "print_type_id": sid(n.print_type_id),
        "cut_mix_label": n.cut_mix_label,
        "row_version": n.row_version,
    }


def bom_line(ln: BomLine) -> dict[str, Any]:
    """``ln.role`` must be loaded (``select_related("role")``) - the display label is derived (C-105)."""
    return {
        "bom_line_id": str(ln.pk),
        "bom_revision_id": str(ln.bom_revision_id),
        "node_id": str(ln.node_id),
        "role_code": ln.role_id,
        "display_order": ln.display_order,
        "display_label_fa": display_label(ln.role, ln.display_order)[:100],
        "material_id": sid(ln.material_id),
        "material_text_raw": ln.material_text_raw,
        "material_code_snapshot": _text(ln.material_code_snapshot),
        "colour_id": sid(ln.colour_id),
        "finish_id": sid(ln.finish_id),
        "print_type_id": sid(ln.print_type_id),
        "net_qty": _dec(ln.net_qty),
        "qty_uom": ln.qty_uom_id,
        "waste_rate": _dec(ln.waste_rate),
        "waste_source": ln.waste_source,
        "waste_rule_revision_id": sid(ln.waste_rule_revision_id),
        "waste_reason": ln.waste_reason,
        "usage_location": ln.usage_location,
        "required_grade_text": ln.required_grade_text,
        "alternative_set_label": ln.alternative_set_label,
        "resolution": ln.resolution,
        "origin": ln.origin,
        "row_version": ln.row_version,
    }


def bom_validation(r: BomRevision, problems: list[dict[str, str]]) -> dict[str, Any]:
    nodes = {str(x) for x in BomNode.objects.filter(bom_revision=r).values_list("id", flat=True)}

    def kind(ref: str) -> str | None:
        if not ref:
            return "BOM_REVISION"
        return "NODE" if ref in nodes else "LINE"

    rows = [problem(p["code"], kind(p["ref_id"]), p["ref_id"] or str(r.pk)) for p in problems]
    return {"bom_revision_id": str(r.pk), "ready": not rows, "problems": rows[:1000]}


def bom_aggregate(
    r: BomRevision, quantity: Decimal, rows: list[dict[str, Any]], computed_at: Any
) -> dict[str, Any]:
    ids = [x["material_id"] for x in rows if x["material_id"]]
    mats = {str(m.pk): m for m in MaterialItem.objects.filter(pk__in=ids)}
    out = []
    for x in rows:
        m = mats.get(str(x["material_id"])) if x["material_id"] else None
        out.append(
            {
                "material_id": x["material_id"],
                "material_code": m.code if m else None,
                "material_text_raw": m.canonical_name_fa if m else "",
                "colour_id": x["colour_id"],
                "finish_id": x["finish_id"],
                "qty_uom": x["unit"] or "",
                "net_total": x["net_total"],
                "gross_total": x["gross_total"],
                "line_count": x["line_count"],
                "complete": True,
            }
        )
    return {
        "bom_revision_id": str(r.pk),
        "quantity": dec_text(quantity),
        "output_uom": r.output_uom_id,
        "computed_at": utc_req(computed_at),
        "rows": out,
    }


# ============================================================================================ OPC
def opc_revisions(rows: Sequence[OpcRevision]) -> list[dict[str, Any]]:
    counts = dict(
        OpcOperation.objects.filter(opc_revision_id__in=[r.pk for r in rows])
        .values_list("opc_revision_id")
        .annotate(n=Count("id"))
        .values_list("opc_revision_id", "n")
    )
    return [
        {
            "opc_revision_id": str(r.pk),
            "opc_no": r.opc_no,
            "style_revision_id": str(r.style_revision_id),
            "output_uom": r.output_uom_id,
            "copied_from_opc_revision_id": sid(r.copied_from_opc_revision_id),
            "operation_count": int(counts.get(r.pk, 0)),
            # a PAIR route is approved only with the explicit shoe-route confirmation
            # (SHOE_ROUTE_NOT_CONFIRMED)
            "shoe_route_confirmed": True
            if r.output_uom_id == "PAIR" and r.status in ("APPROVED", "SUPERSEDED")
            else None,
            **_revision_fields(r),
            "row_version": r.row_version,
        }
        for r in rows
    ]


def opc_revision(r: OpcRevision) -> dict[str, Any]:
    return opc_revisions([r])[0]


def opc_dependency(d: OpcDependency) -> dict[str, Any]:
    return {
        "opc_dependency_id": str(d.pk),
        "opc_revision_id": str(d.opc_revision_id),
        "predecessor_id": str(d.predecessor_id),
        "successor_id": str(d.successor_id),
        "kind": d.kind,
        "row_version": d.row_version,
    }


def resource_requirement(q: OpcResourceRequirement) -> dict[str, Any]:
    return {
        "resource_requirement_id": str(q.pk),
        "opc_operation_id": str(q.operation_id),
        "resource_class_id": str(q.resource_class_id),
        "quantity": q.quantity,
        "concurrent": q.concurrent,
        "die_revision_id": sid(q.die_revision_id),
        "jig_revision_id": sid(q.jig_revision_id),
        "cliche_revision_id": sid(q.cliche_revision_id),
        "row_version": q.row_version,
    }


def durations(s: TimeStandard) -> dict[str, str | None]:
    return {k: _dec(getattr(s, f)) for k, f in DURATION_FIELDS.items()}


def opc_operations(rows: Sequence[OpcOperation]) -> list[dict[str, Any]]:
    """TIME-01: ``standard`` = the one PUBLISHED standard of the operation (not flagged for revalidation),
    else
    ``NO_APPROVED_STANDARD`` (two published method variants are not merged into one value)."""
    ids = [o.pk for o in rows]
    revs = {r.pk: r for r in OpcRevision.objects.filter(pk__in={o.opc_revision_id for o in rows})}
    templates = dict(
        OperationTemplate.objects.filter(pk__in={o.template_id for o in rows if o.template_id}).values_list(
            "id", "revision_no"
        )
    )
    deps: dict[uuid.UUID, list[OpcDependency]] = defaultdict(list)
    for d in OpcDependency.objects.filter(successor_id__in=ids).order_by("created_at", "id"):
        deps[d.successor_id].append(d)
    reqs: dict[uuid.UUID, list[OpcResourceRequirement]] = defaultdict(list)
    for q in OpcResourceRequirement.objects.filter(operation_id__in=ids).order_by("created_at", "id"):
        reqs[q.operation_id].append(q)
    published: dict[uuid.UUID, list[TimeStandard]] = defaultdict(list)
    for s in TimeStandard.objects.filter(
        opc_operation_id__in=ids, status=StandardStatus.PUBLISHED, revalidation_required=False
    ):
        published[s.opc_operation_id].append(s)
    out = []
    for o in rows:
        rev = revs[o.opc_revision_id]
        std = published.get(o.pk, [])
        out.append(
            {
                "opc_operation_id": str(o.pk),
                "opc_revision_id": str(o.opc_revision_id),
                "seq_label": o.seq_label,
                "operation_template_id": sid(o.template_id),
                "template_revision_no": templates.get(o.template_id) if o.template_id else None,
                "title_fa": o.title_fa,
                "op_kind": o.op_kind,
                "output_uom": _unit(o.output_uom_id, rev.output_uom_id),
                "optional": o.optional,
                "alternative_group": _text(o.alternative_group),
                "min_persons": o.min_persons,
                "max_persons": o.max_persons,
                "bom_node_id": sid(o.bom_node_id),
                "quality_gate": o.quality_gate,
                "predecessor_ids": [str(d.predecessor_id) for d in deps.get(o.pk, [])],
                "standard": durations(std[0]) if len(std) == 1 else NO_APPROVED_STANDARD,
                "row_version": o.row_version,
                "dependencies": [opc_dependency(d) for d in deps.get(o.pk, [])],
                "resource_requirements": [resource_requirement(q) for q in reqs.get(o.pk, [])],
            }
        )
    return out


def opc_validation(r: OpcRevision, result: dict[str, Any]) -> dict[str, Any]:
    rows = [
        problem(p["code"], "OPERATION" if p["ref_id"] else "OPC_REVISION", p["ref_id"] or str(r.pk))
        for p in result["problems"]
    ]
    return {
        "opc_revision_id": str(r.pk),
        "acyclic": not result["cycle"],
        "cycle_operation_ids": result["cycle"][:500],
        "ready": not rows,
        "problems": rows[:1000],
        "parallel_levels": result["levels"][:500],
    }


# ============================================================================================ time
def _resource_config(raw: Any) -> dict[str, Any]:
    cfg = raw if isinstance(raw, dict) else {}
    out: dict[str, Any] = {}
    if isinstance(cfg.get("persons"), int) and not isinstance(cfg.get("persons"), bool):
        out["persons"] = cfg["persons"]
    if "machine_class_id" in cfg:
        out["machine_class_id"] = cfg["machine_class_id"]
    if isinstance(cfg.get("tool_refs"), list):
        out["tool_refs"] = [str(x) for x in cfg["tool_refs"]][:20]
    return out


def time_studies(rows: Sequence[TimeStudy]) -> list[dict[str, Any]]:
    counts = dict(
        TimeObservation.objects.filter(time_study_id__in=[s.pk for s in rows])
        .values_list("time_study_id")
        .annotate(n=Count("id"))
        .values_list("time_study_id", "n")
    )
    units = dict(
        OpcRevision.objects.filter(pk__in={s.opc_revision_id for s in rows}).values_list(
            "id", "output_uom_id"
        )
    )
    return [
        {
            "time_study_id": str(s.pk),
            "study_no": s.study_no,
            "opc_operation_id": str(s.opc_operation_id),
            "opc_revision_id": str(s.opc_revision_id),
            "style_revision_id": str(s.style_revision_id),
            "purpose": s.purpose,
            "observation_type": s.observation_type,
            "method_text": s.method_text,
            "output_uom": _unit(s.output_uom_id, units.get(s.opc_revision_id, "PIECE")),
            "resource_config": _resource_config(s.resource_config),
            "planned_sample_note": s.planned_sample_note,
            "observer_ids": [str(x) for x in (s.observer_ids or [])][:20],
            "owner_id": str(s.owner_id),
            "status": s.status,
            "observation_count": int(counts.get(s.pk, 0)),
            "created_at": utc_req(s.created_at),
            "row_version": s.row_version,
        }
        for s in rows
    ]


def time_study(s: TimeStudy) -> dict[str, Any]:
    return time_studies([s])[0]


def time_observations(rows: Sequence[TimeObservation]) -> list[dict[str, Any]]:
    corrected = set(
        TimeObservationCorrection.objects.filter(observation_id__in=[o.pk for o in rows]).values_list(
            "observation_id", flat=True
        )
    )
    return [
        {
            "time_observation_id": str(o.pk),
            "time_study_id": str(o.time_study_id),
            "observation_kind": o.observation_kind,
            "reason_code": _text(o.reason_code),
            "start_utc": utc_req(o.start_utc),
            "end_utc": utc_req(o.end_utc),
            "quantity_input": _dec(o.quantity_input),
            "quantity_good": _dec(o.quantity_good),
            "quantity_scrap": _dec(o.quantity_scrap),
            "elapsed_seconds": _dec(o.elapsed_seconds),
            "person_active_seconds": [dec_text(Decimal(str(x))) for x in (o.person_active_seconds or [])][
                :20
            ],
            "skill_status": o.skill_status,
            "machine_busy_seconds": _dec(o.machine_busy_seconds),
            "waiting_seconds": _dec(o.waiting_seconds),
            "setup_seconds": _dec(o.setup_seconds),
            "batch_ref": _text(o.batch_ref),
            "batch_size": _dec(o.batch_size),
            "machine_ref": _text(o.machine_ref),
            "condition_note": o.condition_note,
            "source_hash": _text(o.source_hash),
            "operator_count": o.operator_count,
            "operator_no": o.operator_no,
            "anomaly_flag": o.anomaly_flag,
            "anomaly_reason": o.anomaly_reason,
            "exclusion": o.exclusion,
            "observer_id": str(o.observer_id),
            "recorded_at": utc_req(o.recorded_at),
            "corrected": o.pk in corrected,
            "row_version": o.row_version,
        }
        for o in rows
    ]


def time_observation(o: TimeObservation) -> dict[str, Any]:
    return time_observations([o])[0]


def _corrected_values(payload: dict[str, Any]) -> dict[str, Any]:
    from datetime import datetime

    out: dict[str, Any] = {}
    for k in CORRECTED_KEYS:
        if k not in payload:
            continue
        v = payload[k]
        if k in ("start_utc", "end_utc"):
            out[k] = utc(datetime.fromisoformat(str(v)))
        elif k == "person_active_seconds":
            out[k] = [dec_text(Decimal(str(x))) for x in (v or [])]
        else:
            out[k] = None if v is None else dec_text(Decimal(str(v)))
    return out


def time_observation_correction(c: TimeObservationCorrection) -> dict[str, Any]:
    return {
        "correction_id": str(c.pk),
        "time_observation_id": str(c.observation_id),
        "sequence_no": c.sequence_no,
        "corrected": _corrected_values(c.corrected_payload or {}),
        "reason": c.reason,
        "actor": str(c.created_by_id),
        "at": utc_req(c.created_at),
    }


def time_study_evaluation(result: dict[str, Any], *, method_signed: bool) -> dict[str, Any]:
    stats = {
        k: {f: result["statistics"][k][f] for f in ("count", "median", "min", "max", "range")}
        for k in DURATION_FIELDS
    }
    candidate: Any = (
        {k: stats[k]["median"] for k in DURATION_FIELDS} if method_signed else dict(METHOD_NOT_SIGNED)
    )
    return {
        "time_study_id": result["study_id"],
        "status": result["status"],
        "observation_count": result["observations"],
        "valid_count": result["included"],
        "excluded_count": result["excluded"],
        "sample_set_sha256": result["sample_set_sha256"],
        "statistics": stats,
        "candidate": candidate,
        # DEC-011 item 1 (signed sheet): >= 3 included measurements from >= 3 operators per measured duration
        "distinct_operators": result["distinct_operators"],
        "sampling_rule_met": result["sampling_rule_met"],
        "sampling_shortfall": [
            {"duration": d, "measurements": v["measurements"], "operators": v["operators"]}
            for d, v in sorted(result["sampling_shortfall"].items())
        ],
    }


def time_standard(s: TimeStandard) -> dict[str, Any]:
    return {
        "time_standard_id": str(s.pk),
        "standard_no": s.standard_no,
        "style_revision_id": str(s.style_revision_id),
        "opc_operation_id": str(s.opc_operation_id),
        "method_key": s.method_key,
        "resource_config_hash": s.resource_config_hash,
        "output_uom": _unit(s.output_uom_id, "PIECE"),
        "durations": durations(s),
        "policy_revision_id": sid(s.policy_revision_id),
        "time_study_id": str(s.study_id),
        "sample_count": s.sample_count,
        "sample_set_hash": s.sample_set_hash,
        "status": s.status,
        "revalidation_required": s.revalidation_required,
        "revalidation_reason": s.revalidation_reason,
        "revalidation_cause": s.revalidation_cause or None,
        "basis": s.basis,
        "allowance_class": s.allowance_class or None,
        "allowance_fraction": _dec(s.allowance_fraction),
        "submitted_at": utc(s.submitted_at),
        "decided_by": sid(s.decided_by_id),
        "decided_at": utc(s.decided_at),
        "published_by": sid(s.published_by_id),
        "published_at": utc(s.published_at),
        "effective_from_utc": utc(s.effective_from_utc),
        "created_at": utc_req(s.created_at),
        "created_by": sid(s.created_by_id),
        "row_version": s.row_version,
    }


def time_policy(p: TimePolicy) -> dict[str, Any]:
    return {
        "time_policy_id": str(p.pk),
        "decision_id": p.decision_id,
        "sampling_rule": p.sampling_rule if isinstance(p.sampling_rule, dict) else {},
        "centre_method": p.centre_method,
        "rating_method": p.rating_method,
        "allowance_basis": p.allowance_basis,
        "allowance_rows": list(p.allowance_rows or [])[:100],
        "impact_rules": p.impact_rules if isinstance(p.impact_rules, dict) else {},
        **_revision_fields(p),
        "row_version": p.row_version,
    }


# ========================================================================================== style time groups
def style_time_groups(rows: Sequence[StyleTimeGroup]) -> list[dict[str, Any]]:
    """DEC-011 item 6: group revisions with their member styles (id, number, name; no person data)."""
    members: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for gid, style_id in (
        StyleTimeGroupMember.objects.filter(group_id__in=[g.pk for g in rows])
        .order_by("style_id")
        .values_list("group_id", "style_id")
    ):
        members[gid].append(style_id)
    styles = {st.pk: st for st in Style.objects.filter(pk__in={x for v in members.values() for x in v})}
    out = []
    for g in rows:
        out.append(
            {
                "style_time_group_id": str(g.pk),
                "group_code": g.group_code,
                "name_fa": g.name_fa,
                "members": [
                    {
                        "style_id": str(x),
                        "style_no": styles[x].style_no if x in styles else "",
                        "name_fa": styles[x].name_fa if x in styles else "",
                    }
                    for x in members.get(g.pk, [])
                ][:200],
                "decision_reason": g.decision_reason,
                "submitted_by": sid(g.submitted_by_id),
                **_revision_fields(g),
                "row_version": g.row_version,
            }
        )
    return out


def style_options(rows: Sequence[Style]) -> list[dict[str, Any]]:
    """Styles that have an OPC revision (the candidates of a style time group): number and names only."""
    products = dict(
        Product.objects.filter(pk__in={st.product_id for st in rows}).values_list("id", "name_fa")
    )
    return [
        {
            "style_id": str(st.pk),
            "style_no": st.style_no,
            "name_fa": st.name_fa,
            "product_name_fa": products.get(st.product_id, ""),
        }
        for st in rows
    ]


def style_time_group(g: StyleTimeGroup) -> dict[str, Any]:
    return style_time_groups([g])[0]


def time_reuse(reuse: Any) -> dict[str, Any] | None:
    """The resolution's ``reuse`` block (DEC-011 item 6): the approved group and the source scope."""
    if reuse is None:
        return None
    return {
        "style_time_group_id": str(reuse.style_time_group_id),
        "group_code": reuse.group_code,
        "source_style_revision_id": str(reuse.source_style_revision_id),
        "source_opc_operation_id": str(reuse.source_opc_operation_id),
    }


# ============================================================================================ sheets
def production_sheet(sh: ProductionSheet) -> dict[str, Any]:
    return {
        "production_sheet_id": str(sh.pk),
        "sheet_no": sh.sheet_no,
        "serial_id": str(sh.serial_id),
        "sheet_revision": sh.sheet_revision,
        "technical_package_id": str(sh.technical_package_id),
        "bom_revision_id": str(sh.bom_revision_id),
        "opc_revision_id": str(sh.opc_revision_id),
        "form_code": sh.form_code,
        "header": sh.header,
        "material_rows": sh.material_rows,
        "cut_rows": sh.cut_rows,
        "aggregate": sh.aggregate,
        "content_sha256": sh.content_sha256,
        "content_verified": verify_production_sheet(sh),
        "pdf_document_revision_id": sid(sh.pdf_document_revision_id),
        "status": sh.status,
        "issued_by": str(sh.issued_by_id),
        "issued_at": utc_req(sh.issued_at),
        "superseded_at": utc(sh.superseded_at),
        "row_version": sh.row_version,
    }


def sheet_preview(
    serial_id: uuid.UUID, content: dict[str, Any] | None, refusal: str | None
) -> dict[str, Any]:
    if content is None:
        return {
            "serial_id": str(serial_id),
            "issuable": False,
            "header": None,
            "material_rows": [],
            "cut_rows": [],
            "aggregate": None,
            "content_sha256": None,
            "warnings": [problem(refusal or "STATE_NOT_ALLOWED", "SERIAL", str(serial_id))],
        }
    return {
        "serial_id": str(serial_id),
        "issuable": True,
        "header": content["header"],
        "material_rows": content["material_rows"],
        "cut_rows": content["cut_rows"],
        "aggregate": content["aggregate"],
        "content_sha256": content["content_sha256"],
        "warnings": [],
    }


def rows_of[T](fn: Any) -> Any:
    def run(rows: Iterable[T]) -> list[dict[str, Any]]:
        return [fn(x) for x in rows]

    return run
