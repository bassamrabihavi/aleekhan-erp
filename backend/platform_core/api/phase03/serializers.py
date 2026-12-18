"""PHASE_03 response bodies (contract 0.10.0-draft). Every function returns the properties of its OpenAPI
schema (response-schema validation in the API tests). Instants are UTC, dates ISO calendar dates, decimals
TEXT (``format(d, "f")``; a millimetre value is never a float), 14-digit die codes text (``Code14``).

Batch serialisers (``*_many``) read the related rows of a whole page at once (die codes, projections, package
items) - never one query per row. Numbers come only from stored rows; a figure that a later phase or an open
decision owns is an explicit marker (``unavailable`` sections, ``at_risk``), never a zero.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date
from decimal import Decimal
from typing import Any, Final

from platform_core.commercial.models import ClicheArtworkApproval
from platform_core.engineering.dxf_parse import normalise_name
from platform_core.engineering.models import (
    Cliche,
    ClicheConflict,
    ClicheConflictStatus,
    ClicheConflictVariant,
    ClicheRevision,
    Die,
    DieCandidate,
    DieCode,
    DieCodeRuleRevision,
    DieCodeStatus,
    DieCompatibility,
    DieRevision,
    DieTrackerEntry,
    DieTrackerLink,
    DxfArtifact,
    DxfExtractionRun,
    EngineeringChangeRequest,
    Jig,
    JigRevision,
    PackageItem,
    SkivingPlan,
    SkivingRegion,
    SkivingRevision,
    TechnicalPackage,
    ToolFabricationRequest,
    ToolLocationProjection,
    TrackerLinkStatus,
)
from platform_core.supply.models import FabricationFollowUp, SupplierPromise
from platform_core.toolroom.models import ToolInstance, ToolMovement, ToolReceipt, ToolroomLocation

from ..phase01.common import sid, utc, utc_req
from ..phase02.serializers import provenance
from .common import AT_RISK_NOT_DECIDED

LIVE_CODE: Final = (DieCodeStatus.RESERVED, DieCodeStatus.CONFIRMED)
# later-phase sections per resource (shown «در دست ساخت», never a number)
DIE_UNAVAILABLE: Final = [
    {"section": "serial_usage", "phase": "PHASE_07"},
    {"section": "rahkaran_reconciliation", "phase": "PHASE_06"},
]
CLICHE_UNAVAILABLE: Final = [
    {"section": "serial_usage", "phase": "PHASE_07"},
    {"section": "rahkaran_reconciliation", "phase": "PHASE_06"},
]
FABRICATION_UNAVAILABLE: Final = [
    {"section": "rahkaran_reconciliation", "phase": "PHASE_06"},
    {"section": "supplier_master", "phase": "PHASE_06"},
]
RELEASE_RULE_SET_FA: Final = "آزادسازی با کنترل‌های BOM/OPC/زمان"
# 04.4: the release follows the DEC-075 release rule set (no PHASE_04 lock any more; contract 0.12.0)
PACKAGE_RELEASE_LOCK: Final = {
    "locked": False,
    "reason": "RELEASE_RULE_SET",
    "decision_id": "DEC-075",
    "message_fa": RELEASE_RULE_SET_FA,
}
FABRICATION_STAGE: Final = {
    "NEED_DRAFT": 1,
    "NEED_APPROVED": 2,
    "IN_SUPPLY": 3,
    "IN_FABRICATION": 3,
    "READY_ANNOUNCED": 4,
    "PARTIALLY_RECEIVED": 5,
    "RECEIVED": 5,
    "READY_FOR_USE": 6,
    "CANCELLED": None,
}
TOOL_KIND_OF_SPEC: Final = {"die": "DIE", "cliche": "CLICHE", "jig": "JIG", "skiving": "SKIVING"}


def dec(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def d(value: date | None) -> str | None:
    return value.isoformat() if value else None


def text_or_null(value: str) -> str | None:
    return value or None


# --------------------------------------------------------------------------------------- projection
def location_summary(p: ToolLocationProjection | None) -> dict[str, Any] | None:
    if p is None:
        return None
    return {
        "copies_total": p.copies_total,
        "copies_available": p.copies_available,
        "copies_quarantined": p.copies_quarantined,
        "copies_issued": p.copies_issued,
        "copies_under_repair": p.copies_under_repair,
        "copies_missing": p.copies_missing,
        "copies_scrapped": p.copies_scrapped,
        "locations": [
            {
                "location_id": str(x.get("location_id", "")),
                "code": str(x.get("code", ""))[:32],
                "copies": int(x.get("copies", 0)),
            }
            for x in (p.locations or [])
            if isinstance(x, dict)
        ],
        "as_of": utc_req(p.as_of),
    }


def tool_location(p: ToolLocationProjection) -> dict[str, Any]:
    out = location_summary(p)
    assert out is not None
    return {"tool_kind": p.tool_kind, "tool_id": str(p.tool_id), **out, "row_version": p.row_version}


def projections(kind: str, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, ToolLocationProjection]:
    return {
        p.tool_id: p for p in ToolLocationProjection.objects.filter(tool_kind=kind, tool_id__in=list(ids))
    }


# ----------------------------------------------------------------------------------------------- DXF
def dxf_artifact(a: DxfArtifact) -> dict[str, Any]:
    return {
        "dxf_artifact_id": str(a.pk),
        "document_revision_id": str(a.document_revision_id),
        "sha256": a.sha256,
        "original_name": a.original_name,
        "aliases": [str(x) for x in a.aliases][:50],
        "purpose": a.purpose,
        "style_revision_id": sid(a.style_revision_id),
        "filename_version_hint": text_or_null(a.filename_version_hint),
        "dxf_version": text_or_null(a.dxf_version),
        "insunits_code": a.insunits_code,
        "source_unit": a.source_unit,
        "status": a.status,
        "approved_by": sid(a.approved_by_id),
        "approved_at": utc(a.approved_at),
        "superseded_at": utc(a.superseded_at),
        "rejected_reason": text_or_null(a.rejected_reason),
        "registered_by": sid(a.created_by_id),
        "registered_at": utc_req(a.created_at),
        "row_version": a.row_version,
    }


def extraction_run(r: DxfExtractionRun) -> dict[str, Any]:
    return {
        "extraction_run_id": str(r.pk),
        "dxf_artifact_id": str(r.dxf_artifact_id),
        "source_sha256": r.source_sha256,
        "rule_version": r.rule_version,
        "parser_version": r.parser_version,
        "state": r.state,
        "entity_count": r.entity_count,
        "candidate_count": r.candidate_count,
        "warnings": [
            {"code": str(w.get("code", ""))[:64], "count": int(w.get("count", 0))}
            for w in (r.warnings or [])
            if isinstance(w, dict)
        ],
        "coverage_note": text_or_null(r.coverage_note),
        "error_code": text_or_null(r.error_code),
        "attempt_no": r.attempt_no,
        "retry_of_id": sid(r.retry_of_id),
        "requested_by": sid(r.created_by_id),
        "requested_at": utc_req(r.created_at),
        "started_at": utc(r.started_at),
        "finished_at": utc(r.finished_at),
        "row_version": r.row_version,
    }


def live_codes(die_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, DieCode]:
    out: dict[uuid.UUID, DieCode] = {}
    for c in DieCode.objects.filter(die_id__in=list(die_ids), status__in=LIVE_CODE).order_by("created_at"):
        if c.die_id is not None:
            out[c.die_id] = c
    return out


def candidates_many(rows: Sequence[DieCandidate]) -> list[dict[str, Any]]:
    codes = live_codes(c.linked_die_id for c in rows if c.linked_die_id)
    runs = dict(
        DxfExtractionRun.objects.filter(pk__in={c.extraction_run_id for c in rows}).values_list(
            "pk", "dxf_artifact_id"
        )
    )
    return [_candidate(c, codes, runs) for c in rows]


def candidate(c: DieCandidate) -> dict[str, Any]:
    return candidates_many([c])[0]


def _candidate(
    c: DieCandidate, codes: dict[uuid.UUID, DieCode], runs: dict[uuid.UUID, uuid.UUID]
) -> dict[str, Any]:
    code = codes.get(c.linked_die_id) if c.linked_die_id else None
    return {
        "die_candidate_id": str(c.pk),
        "extraction_run_id": str(c.extraction_run_id),
        "dxf_artifact_id": str(runs[c.extraction_run_id]),
        "group_index": c.group_index,
        "source_entity_handles": [str(h) for h in c.source_entity_handles][:5000],
        "source_aci_color": c.source_aci_color,
        "source_layer": c.source_layer,
        "geometry_types": [str(g) for g in c.geometry_types][:50],
        "member_count": c.member_count,
        "bounding_box": {
            "min_x": dec(c.bbox_min_x),
            "min_y": dec(c.bbox_min_y),
            "max_x": dec(c.bbox_max_x),
            "max_y": dec(c.bbox_max_y),
            "unit": c.bbox_unit,
        },
        "extracted_text_raw": [str(t) for t in c.extracted_text_raw][:200],
        "candidate_name_normalized": c.candidate_name_normalized,
        "warnings": [str(w) for w in c.warnings][:50],
        "status": c.status,
        "triage_decision": c.triage_decision,
        "linked_die_id": sid(c.linked_die_id),
        "linked_die_code": code.code if code is not None else None,
        "reviewed_by": sid(c.reviewed_by_id),
        "reviewed_at": utc(c.reviewed_at),
        "review_reason": text_or_null(c.review_reason),
        "row_version": c.row_version,
    }


# ------------------------------------------------------------------------------------------- tracker
def match_status(e: DieTrackerEntry) -> str:
    """Display fact of the two descriptions (normalised text compare, page 8 KPI); never a link or a merge."""
    a, r = normalise_name(e.aleekhan_description), normalise_name(e.rahkaran_description)
    if not a and not r:
        return "NONE"
    if not r:
        return "ALEEKHAN_ONLY"
    if not a:
        return "RAHKARAN_ONLY"
    return "SAME" if a == r else "DIFFERENT"


def tracker_entries_many(rows: Sequence[DieTrackerEntry]) -> list[dict[str, Any]]:
    confirmed = dict(
        DieTrackerLink.objects.filter(
            tracker_entry_id__in=[e.pk for e in rows], status=TrackerLinkStatus.CONFIRMED
        ).values_list("tracker_entry_id", "die_id")
    )
    return [
        {
            "tracker_entry_id": str(e.pk),
            "source_kind": e.source_kind,
            "code_namespace": "die_code",
            "die_code": e.die_code or None,
            "die_code_raw": e.die_code_raw,
            "code_validation": e.code_validation,
            "legacy_exception": e.legacy_exception,
            "is_duplicate_code": e.is_duplicate_code,
            "product_ref_raw": e.product_ref_raw,
            "product_type_raw": e.product_type_raw,
            "die_name_raw": e.die_name_raw,
            "die_type_raw": e.die_type_raw,
            "file_name_raw": e.file_name_raw,
            "sent_on_raw": e.sent_on_raw,
            "received_on_raw": e.received_on_raw,
            "supplier_raw": e.supplier_raw,
            "status_raw": e.status_raw,
            "aleekhan_description": e.aleekhan_description,
            "rahkaran_description": e.rahkaran_description,
            "match_status": match_status(e),
            "confirmed_die_id": sid(confirmed.get(e.pk)),
            "provenance": provenance(e),
            "row_version": e.row_version,
        }
        for e in rows
    ]


def tracker_link(link: DieTrackerLink) -> dict[str, Any]:
    return {
        "tracker_link_id": str(link.pk),
        "tracker_entry_id": str(link.tracker_entry_id),
        "die_id": str(link.die_id),
        "basis": link.basis,
        "status": link.status,
        "suggested_by_system": link.suggested_by_system,
        "decided_by": sid(link.decided_by_id),
        "decided_at": utc(link.decided_at),
        "reason": text_or_null(link.reason),
        "created_at": utc_req(link.created_at),
        "row_version": link.row_version,
    }


# ---------------------------------------------------------------------------------------------- dies
def die_code(c: DieCode) -> dict[str, Any]:
    return {
        "die_code_id": str(c.pk),
        "code": c.code,
        "code_namespace": "die_code",
        "die_id": sid(c.die_id),
        "product_id": sid(c.product_id),
        "material": c.material,
        "status": c.status,
        "legacy_exception": c.legacy_exception,
        "issued_by": sid(c.issued_by_id),
        "issued_at": utc(c.issued_at),
        "confirmed_by": sid(c.confirmed_by_id),
        "confirmed_at": utc(c.confirmed_at),
        "cancel_reason": text_or_null(c.cancel_reason),
        "reissue_of": sid(c.reissue_of_id),
        "reissue_reason": text_or_null(c.reissue_reason),
        "provenance": provenance(c),
        "row_version": c.row_version,
    }


def dies_many(rows: Sequence[Die], *, detail: bool = False) -> list[dict[str, Any]]:
    ids = [x.pk for x in rows]
    codes = live_codes(ids)
    projs = projections("DIE", ids)
    product_nos = dict(
        Die.objects.filter(pk__in=ids, product__isnull=False).values_list("pk", "product__product_no")
    )
    out = []
    for x in rows:
        code = codes.get(x.pk)
        item: dict[str, Any] = {
            "die_id": str(x.pk),
            "die_name": x.die_name,
            "material": x.material,
            "product_id": sid(x.product_id),
            "product_no": product_nos.get(x.pk),
            "product_ref_raw": x.product_ref_raw,
            "description_fa": x.description_fa,
            "description_original": x.description_original,
            "status": x.status,
            "current_revision_id": sid(x.current_revision_id),
            "code_namespace": "die_code",
            "die_code": code.code if code is not None else None,
            "die_code_id": str(code.pk) if code is not None else None,
            "code_status": code.status if code is not None else "NONE",
            "physical_summary": location_summary(projs.get(x.pk)),
            "provenance": provenance(x),
            "created_at": utc_req(x.created_at),
            "row_version": x.row_version,
        }
        if detail:
            item["unavailable"] = DIE_UNAVAILABLE
        out.append(item)
    return out


def die(x: Die) -> dict[str, Any]:
    return dies_many([x], detail=True)[0]


def _revision_base(r: Any) -> dict[str, Any]:
    return {
        "revision_no": r.revision_no,
        "parent_revision_id": sid(r.parent_revision_id),
        "change_reason": text_or_null(r.change_reason),
        "status": r.status,
        "submitted_by": sid(r.submitted_by_id),
        "submitted_at": utc(r.submitted_at),
        "decided_by": sid(r.decided_by_id),
        "decided_at": utc(r.decided_at),
        "decision_reason": text_or_null(r.decision_reason),
        "created_by": sid(r.created_by_id),
        "created_at": utc_req(r.created_at),
        "row_version": r.row_version,
    }


def die_revision(r: DieRevision) -> dict[str, Any]:
    return {
        "die_revision_id": str(r.pk),
        "die_id": str(r.die_id),
        **_revision_base(r),
        "dxf_artifact_id": sid(r.dxf_artifact_id),
        "geometry_fingerprint": text_or_null(r.geometry_fingerprint),
        "length_mm": dec(r.length_mm),
        "width_mm": dec(r.width_mm),
        "tolerance_mm": dec(r.tolerance_mm),
    }


def compatibility(c: DieCompatibility) -> dict[str, Any]:
    return {
        "die_compatibility_id": str(c.pk),
        "die_id": str(c.die_id),
        "product_id": str(c.product_id),
        "style_id": sid(c.style_id),
        "style_revision_id": sid(c.style_revision_id),
        "status": c.status,
        "reason": text_or_null(c.reason),
        "decided_by": sid(c.decided_by_id),
        "decided_at": utc(c.decided_at),
        "created_by": sid(c.created_by_id),
        "created_at": utc_req(c.created_at),
        "row_version": c.row_version,
    }


def die_code_rule(r: DieCodeRuleRevision) -> dict[str, Any]:
    """Status, golden counts and the two people (DEC-071 two-person rule) only: the prefix P and the type
    table stay on the server (DEC-008)."""
    return {
        "die_code_rule_id": str(r.pk),
        "revision_no": r.revision_no,
        "status": r.status,
        "decision_id": r.decision_id,
        "golden_total": r.golden_total,
        "golden_matched": r.golden_matched,
        "golden_skipped": r.golden_skipped,
        "golden_formula_rows": r.golden_formula_rows,
        "golden_invalid_code_rows": r.golden_invalid_code_rows,
        "golden_batch_id": sid(r.golden_batch_id),
        "golden_checked_at": utc(r.golden_checked_at),
        "created_by": sid(r.created_by_id),
        "activated_by": sid(r.activated_by_id),
        "activated_at": utc(r.activated_at),
        "retired_at": utc(r.retired_at),
        "row_version": r.row_version,
    }


# ------------------------------------------------------------------------------------------- cliches
def cliches_many(rows: Sequence[Cliche], *, detail: bool = False) -> list[dict[str, Any]]:
    ids = [x.pk for x in rows]
    projs = projections("CLICHE", ids)
    open_conflicts = dict(
        ClicheConflictVariant.objects.filter(
            cliche_id__in=ids, conflict__status=ClicheConflictStatus.OPEN
        ).values_list("cliche_id", "conflict_id")
    )
    out = []
    for x in rows:
        item: dict[str, Any] = {
            "cliche_id": str(x.pk),
            "cliche_code": x.cliche_code,
            "brand_id": sid(x.brand_id),
            "brand_label": x.brand_label,
            "abbreviation": x.abbreviation,
            "model_label": x.model_label,
            "size_label": x.size_label,
            "source_row_count": x.source_count,
            "length_mm": dec(x.length_mm),
            "width_mm": dec(x.width_mm),
            "source_dim_unit": x.source_dim_unit,
            "source_length": dec(x.source_length),
            "source_width": dec(x.source_width),
            "status": x.status,
            "current_revision_id": sid(x.current_revision_id),
            "open_conflict_id": sid(open_conflicts.get(x.pk)),
            "physical_summary": location_summary(projs.get(x.pk)),
            "provenance": provenance(x),
            "created_at": utc_req(x.created_at),
            "row_version": x.row_version,
        }
        if detail:
            item["unavailable"] = CLICHE_UNAVAILABLE
        out.append(item)
    return out


def cliche(x: Cliche) -> dict[str, Any]:
    return cliches_many([x], detail=True)[0]


def cliche_revision(r: ClicheRevision) -> dict[str, Any]:
    last = (
        ClicheArtworkApproval.objects.filter(cliche_revision_id=r.pk).order_by("-decided_at", "-id").first()
    )
    return {
        "cliche_revision_id": str(r.pk),
        "cliche_id": str(r.cliche_id),
        **_revision_base(r),
        "artwork_document_revision_id": sid(r.artwork_document_revision_id),
        "placement_dxf_artifact_id": sid(r.placement_dxf_artifact_id),
        "placement_note": text_or_null(r.placement_note),
        "print_colour_ref": text_or_null(r.print_colour_ref),
        "length_mm": dec(r.length_mm),
        "width_mm": dec(r.width_mm),
        "customer_approval": r.customer_approval,
        "last_artwork_decision": None
        if last is None
        else {
            "decision": last.decision,
            "decided_by": str(last.decided_by_id),
            "decided_at": utc_req(last.decided_at),
            "evidence_document_revision_id": sid(last.customer_evidence_document_revision_id),
        },
    }


def conflict(c: ClicheConflict) -> dict[str, Any]:
    variants = (
        ClicheConflictVariant.objects.filter(conflict=c).select_related("cliche").order_by("created_at", "id")
    )
    return {
        "cliche_conflict_id": str(c.pk),
        "cliche_code": c.cliche_code,
        "kind": c.kind,
        "differences": [str(x) for x in c.differences][:20],
        "status": c.status,
        "raised_by_system": c.raised_by_system,
        "resolution": c.resolution,
        "resolution_note": text_or_null(c.resolution_note),
        "resolved_by": sid(c.resolved_by_id),
        "resolved_at": utc(c.resolved_at),
        "variants": [
            {
                "cliche_id": str(v.cliche_id),
                "cliche_code": v.cliche.cliche_code,
                "status": v.cliche.status,
                "brand_label": v.cliche.brand_label,
                "length_mm": dec(v.cliche.length_mm),
                "width_mm": dec(v.cliche.width_mm),
                "size_label": v.cliche.size_label,
            }
            for v in variants[:50]
        ],
        "created_at": utc_req(c.created_at),
        "row_version": c.row_version,
    }


# ----------------------------------------------------------------------------------- jigs, skiving
def jigs_many(rows: Sequence[Jig]) -> list[dict[str, Any]]:
    projs = projections("JIG", [x.pk for x in rows])
    return [
        {
            "jig_id": str(x.pk),
            "jig_type": x.jig_type,
            "name_fa": x.name_fa,
            "style_revision_id": str(x.style_revision_id),
            "current_revision_id": sid(x.current_revision_id),
            "status": x.status,
            "review_reason": text_or_null(x.review_reason),
            "physical_summary": location_summary(projs.get(x.pk)),
            "created_at": utc_req(x.created_at),
            "row_version": x.row_version,
        }
        for x in rows
    ]


def jig(x: Jig) -> dict[str, Any]:
    return jigs_many([x])[0]


def jig_revision(r: JigRevision) -> dict[str, Any]:
    return {
        "jig_revision_id": str(r.pk),
        "jig_id": str(r.jig_id),
        **_revision_base(r),
        "dxf_artifact_id": sid(r.dxf_artifact_id),
        "pattern_dxf_artifact_id": sid(r.pattern_dxf_artifact_id),
    }


def skiving_plans_many(rows: Sequence[SkivingPlan]) -> list[dict[str, Any]]:
    current = [x.current_revision_id for x in rows if x.current_revision_id]
    counts: dict[uuid.UUID, int] = defaultdict(int)
    for rev_id in SkivingRegion.objects.filter(revision_id__in=current).values_list("revision_id", flat=True):
        counts[rev_id] += 1
    return [
        {
            "skiving_plan_id": str(x.pk),
            "style_revision_id": str(x.style_revision_id),
            "piece_label": x.piece_label,
            "material_ref": x.material_ref,
            "current_revision_id": sid(x.current_revision_id),
            "current_region_count": counts.get(x.current_revision_id, 0) if x.current_revision_id else None,
            "status": x.status,
            "review_reason": text_or_null(x.review_reason),
            "created_at": utc_req(x.created_at),
            "row_version": x.row_version,
        }
        for x in rows
    ]


def skiving_plan(x: SkivingPlan) -> dict[str, Any]:
    return skiving_plans_many([x])[0]


def skiving_revisions_many(rows: Sequence[SkivingRevision]) -> list[dict[str, Any]]:
    regions: dict[uuid.UUID, list[SkivingRegion]] = defaultdict(list)
    for g in SkivingRegion.objects.filter(revision_id__in=[r.pk for r in rows]).order_by("seq"):
        regions[g.revision_id].append(g)
    return [
        {
            "skiving_revision_id": str(r.pk),
            "skiving_plan_id": str(r.skiving_plan_id),
            **_revision_base(r),
            "dxf_artifact_id": sid(r.dxf_artifact_id),
            "regions": [
                {
                    "seq": g.seq,
                    "region_label": g.region_label,
                    "edge_ref": g.edge_ref,
                    "skiving_kind": g.skiving_kind,
                    "target_f_label": g.target_f_label,
                    "target_thickness_mm": dec(g.target_thickness_mm),
                    "width_mm": dec(g.width_mm),
                    "machine_ref": g.machine_ref,
                    "direction": g.direction,
                    "reason": text_or_null(g.reason),
                }
                for g in regions.get(r.pk, [])
            ],
        }
        for r in rows
    ]


def skiving_revision(r: SkivingRevision) -> dict[str, Any]:
    return skiving_revisions_many([r])[0]


# ---------------------------------------------------------------------------------- change requests
def change(e: EngineeringChangeRequest) -> dict[str, Any]:
    impact = e.impact if isinstance(e.impact, dict) else {}
    return {
        "engineering_change_id": str(e.pk),
        "change_no": e.change_no,
        "target_kind": e.target_kind,
        "target_id": str(e.target_id),
        "reason": e.reason,
        "proposed_effectivity": text_or_null(e.proposed_effectivity),
        "impact": None
        if not impact
        else {
            "packages": int(impact.get("packages", 0)),
            "open_fabrication_requests": int(impact.get("open_fabrication_requests", 0)),
            "material": str(impact.get("material", "")),
            "wip": str(impact.get("wip", "")),
            "at_risk": AT_RISK_NOT_DECIDED,
        },
        "status": e.status,
        "requested_by": sid(e.created_by_id),
        "submitted_at": utc(e.submitted_at),
        "decided_by": sid(e.decided_by_id),
        "decided_at": utc(e.decided_at),
        "decision_reason": text_or_null(e.decision_reason),
        "implemented_ref_id": sid(e.implemented_ref_id),
        "implemented_at": utc(e.implemented_at),
        "created_at": utc_req(e.created_at),
        "row_version": e.row_version,
    }


# ----------------------------------------------------------------------------------------- packages
def packages_many(rows: Sequence[TechnicalPackage]) -> list[dict[str, Any]]:
    items: dict[uuid.UUID, list[PackageItem]] = defaultdict(list)
    for i in PackageItem.objects.filter(package_id__in=[p.pk for p in rows]).order_by("item_kind", "id"):
        items[i.package_id].append(i)
    return [
        {
            "technical_package_id": str(p.pk),
            "package_no": p.package_no,
            "style_revision_id": str(p.style_revision_id),
            "revision_no": p.revision_no,
            "parent_package_id": sid(p.parent_package_id),
            "status": p.status,
            "items": [
                {
                    "package_item_id": str(i.pk),
                    "item_kind": i.item_kind,
                    "ref_id": sid(i.ref_id),
                    "availability": i.availability,
                }
                for i in items.get(p.pk, [])
            ],
            "submitted_at": utc(p.submitted_at),
            "decided_by": sid(p.decided_by_id),
            "decided_at": utc(p.decided_at),
            "decision_reason": text_or_null(p.decision_reason),
            "released_by": sid(p.released_by_id),
            "released_at": utc(p.released_at),
            # REV-0431 (04.3 rework): the BOM / OPC revision the release pinned (null before the release)
            "released_bom_revision_id": sid(p.released_bom_revision_id),
            "released_opc_revision_id": sid(p.released_opc_revision_id),
            "release_lock": PACKAGE_RELEASE_LOCK,
            "created_by": sid(p.created_by_id),
            "created_at": utc_req(p.created_at),
            "row_version": p.row_version,
        }
        for p in rows
    ]


def package(p: TechnicalPackage) -> dict[str, Any]:
    return packages_many([p])[0]


def package_check(p: TechnicalPackage, problems: list[dict[str, str]]) -> dict[str, Any]:
    return {
        "technical_package_id": str(p.pk),
        "ready": not problems,
        "problems": [
            {
                "code": x["code"],
                "item_kind": x.get("item_kind") or None,
                "ref_id": x.get("ref_id") or None,
            }
            for x in problems
        ],
    }


# -------------------------------------------------------------------------------------- fabrication
def _revision_of(r: ToolFabricationRequest) -> uuid.UUID | None:
    rev: uuid.UUID | None = (
        r.die_revision_id or r.cliche_revision_id or r.jig_revision_id or r.skiving_revision_id
    )
    return rev


def fabrication_summary(r: ToolFabricationRequest) -> dict[str, Any]:
    return {
        "fabrication_request_id": str(r.pk),
        "request_no": r.request_no,
        "tool_kind": r.tool_kind,
        "tool_id": str(r.tool_id),
        "revision_id": sid(_revision_of(r)),
        "need_type": r.need_type,
        "quantity": r.quantity,
        "needed_by": d(r.needed_by),
        "status": r.status,
        "stage": FABRICATION_STAGE[r.status],
        "supplier_ref": text_or_null(r.supplier_ref),
        "received_quantity": r.received_quantity,
        "quarantined_quantity": r.quarantined_quantity,
        "requested_by": sid(r.created_by_id),
        "requested_at": utc_req(r.created_at),
        "approved_by": sid(r.approved_by_id),
        "approved_at": utc(r.approved_at),
        "accepted_by": sid(r.accepted_by_id),
        "accepted_at": utc(r.accepted_at),
        "at_risk": AT_RISK_NOT_DECIDED,
        "row_version": r.row_version,
    }


def fabrication(r: ToolFabricationRequest) -> dict[str, Any]:
    follow_ups = FabricationFollowUp.objects.filter(fabrication_request=r).order_by("recorded_at", "id")
    promises = SupplierPromise.objects.filter(fabrication_request=r).order_by("seq")
    receipts = ToolReceipt.objects.filter(fabrication_request=r).order_by("received_at", "id")
    return {
        **fabrication_summary(r),
        "similar_check_note": text_or_null(r.similar_check_note),
        "cancel_reason": text_or_null(r.cancel_reason),
        "follow_ups": [
            {
                "kind": x.kind,
                "note": text_or_null(x.note),
                "recorded_by": str(x.recorded_by_id),
                "recorded_at": utc_req(x.recorded_at),
            }
            for x in follow_ups[:200]
        ],
        "promises": [
            {
                "seq": x.seq,
                "promised_date": x.promised_date.isoformat(),
                "supplier_ref": text_or_null(x.supplier_ref),
                "note": text_or_null(x.note),
                "recorded_by": str(x.recorded_by_id),
                "recorded_at": utc_req(x.recorded_at),
            }
            for x in promises[:100]
        ],
        "receipts": [receipt_summary(x) for x in receipts[:100]],
        "unavailable": FABRICATION_UNAVAILABLE,
    }


# ----------------------------------------------------------------------------------------- toolroom
def receipt_summary(x: ToolReceipt) -> dict[str, Any]:
    return {
        "tool_receipt_id": str(x.pk),
        "received_quantity": x.received_quantity,
        "quarantined_quantity": x.quarantined_quantity,
        "location_id": str(x.location_id),
        "received_by": str(x.received_by_id),
        "received_at": utc_req(x.received_at),
    }


def receipt(x: ToolReceipt) -> dict[str, Any]:
    return {
        **receipt_summary(x),
        "fabrication_request_id": sid(x.fabrication_request_id),
        "tool_kind": x.tool_kind,
        "tool_id": str(x.tool_id),
        "note": text_or_null(x.note),
        "tool_instance_ids": [
            str(i) for i in ToolInstance.objects.filter(receipt=x).order_by("id").values_list("id", flat=True)
        ],
    }


def instances_many(rows: Sequence[ToolInstance], *, detail: bool = False) -> list[dict[str, Any]]:
    codes = dict(
        ToolroomLocation.objects.filter(pk__in={i.location_id for i in rows if i.location_id}).values_list(
            "pk", "code"
        )
    )
    requests = dict(
        ToolReceipt.objects.filter(pk__in={i.receipt_id for i in rows}).values_list(
            "pk", "fabrication_request_id"
        )
    )
    out = []
    for i in rows:
        item: dict[str, Any] = {
            "tool_instance_id": str(i.pk),
            "tool_kind": i.tool_kind,
            "tool_id": str(i.tool_id),
            "receipt_id": str(i.receipt_id),
            "fabrication_request_id": sid(requests.get(i.receipt_id)),
            "physical_tag": i.physical_tag,
            "received_condition": i.received_condition,
            "condition": i.condition,
            "location_id": sid(i.location_id),
            "location_code": codes.get(i.location_id) if i.location_id else None,
            "issued_to_serial_id": sid(i.issued_to_serial_id),
            "fit_confirmed": i.fit_confirmed,
            "fit_confirmed_by": sid(i.fit_confirmed_by_id),
            "fit_confirmed_at": utc(i.fit_confirmed_at),
            "created_at": utc_req(i.created_at),
            "row_version": i.row_version,
        }
        if detail:
            item["movements"] = [
                movement(m) for m in ToolMovement.objects.filter(instance=i).order_by("-seq")[:200]
            ]
        out.append(item)
    return out


def instance(i: ToolInstance) -> dict[str, Any]:
    return instances_many([i], detail=True)[0]


def movement(m: ToolMovement) -> dict[str, Any]:
    return {
        "seq": m.seq,
        "movement_kind": m.movement_kind,
        "from_condition": m.from_condition,
        "to_condition": m.to_condition,
        "from_location_id": sid(m.from_location_id),
        "to_location_id": sid(m.to_location_id),
        "serial_id": sid(m.serial_id),
        "reason": text_or_null(m.reason),
        "recorded_by": str(m.recorded_by_id),
        "recorded_at": utc_req(m.recorded_at),
    }


def location(x: ToolroomLocation) -> dict[str, Any]:
    return {"location_id": str(x.pk), "code": x.code, "name_fa": x.name_fa, "status": x.status}
