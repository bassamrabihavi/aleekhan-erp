"""PHASE_04 / 04.4 read models behind ``compareBomRevisions`` and ``getBomDxfReconciliation`` (side-effect
free).

* :func:`compare_bom_revisions` - the structural difference of two BOM revisions: nodes keyed by their name
  path
  from the root, lines by (node path, role, display order); ADDED / REMOVED / CHANGED with the changed
  field names.
  Values are never shown here (the revisions themselves are), so the comparison carries no quantity.
* :func:`bom_dxf_reconciliation` - DEC-077 (a) APPROVED (employer 2026-12-17): feeds the pure comparator
  (``reconciliation.reconcile``) from the stored data: BOM PART nodes vs the closed pieces (die candidates) of
  the newest SUCCEEDED extraction run of the CURRENT_APPROVED pattern DXF of the BOM's style revision, by
  count
  and folded label, plus one APPROVED die revision per cut part. It is a comparator report, **not** part of
  the
  release rule set (DEC-077 (a): outside release until golden samples exist). Without an approved pattern
  DXF or
  a succeeded run the verdict is ``NO_PATTERN_PIECES`` (never a guessed match).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from typing import Any, Final

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound

from . import bom as _bom
from .bom_models import BomLine, BomNode, BomRevision, NodeKind
from .common import authorize
from .models import (
    DieCandidate,
    DieRevision,
    DxfArtifact,
    DxfArtifactStatus,
    DxfExtractionRun,
    DxfPurpose,
    RevisionStatus,
    RunState,
)
from .reconciliation import BomPart, DxfPiece, reconcile

NO_PATTERN_PIECES: Final = "NO_PATTERN_PIECES"
NODE_FIELDS: Final = (
    "node_kind",
    "qty_per_parent",
    "qty_uom_id",
    "sort_order",
    "pattern_dxf_artifact_id",
    "die_revision_id",
    "skiving_plan_id",
    "print_type_id",
    "cut_qty_per_unit",
    "mirror",
    "crop_direction",
    "cut_mix_label",
)
LINE_FIELDS: Final = (
    "material_id",
    "material_text_raw",
    "material_code_snapshot",
    "colour_id",
    "finish_id",
    "print_type_id",
    "net_qty",
    "qty_uom_id",
    "waste_rate",
    "waste_source",
    "waste_rule_revision_id",
    "waste_reason",
    "usage_location",
    "required_grade_text",
    "alternative_set_label",
)
_PUBLIC: Final = {"qty_uom_id": "qty_uom"}


def _revision(caller: Caller, bom_revision_id: uuid.UUID) -> BomRevision:
    authorize(caller, _bom.READ)
    r = BomRevision.objects.filter(pk=bom_revision_id).first()
    if r is None:
        raise NotFound()
    return r


def _paths(nodes: Iterable[BomNode]) -> dict[uuid.UUID, str]:
    by_id = {n.pk: n for n in nodes}
    out: dict[uuid.UUID, str] = {}

    def path(n: BomNode) -> str:
        if n.pk in out:
            return out[n.pk]
        parts: list[str] = []
        cur: BomNode | None = n
        seen: set[uuid.UUID] = set()
        while cur is not None and cur.pk not in seen:
            seen.add(cur.pk)
            parts.append(cur.name_fa if cur.parent_node_id is not None else "")
            cur = by_id.get(cur.parent_node_id) if cur.parent_node_id else None
        out[n.pk] = "/".join(reversed(parts)) or "/"
        return out[n.pk]

    for n in by_id.values():
        path(n)
    return out


def _snapshot(r: BomRevision) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    nodes = list(BomNode.objects.filter(bom_revision=r))
    paths = _paths(nodes)
    node_rows: dict[str, dict[str, Any]] = {}
    for n in nodes:
        key = paths[n.pk]
        if key in node_rows:  # two siblings with one name: keep both, distinguishable by order
            key = f"{key}#{n.sort_order}:{n.pk}"
        node_rows[key] = {f: getattr(n, f) for f in NODE_FIELDS}
    line_rows: dict[str, dict[str, Any]] = {}
    for ln in BomLine.objects.filter(bom_revision=r):
        key = f"{paths.get(ln.node_id, '?')}|{ln.role_id}#{ln.display_order}"
        line_rows[key] = {f: getattr(ln, f) for f in LINE_FIELDS}
    return node_rows, line_rows


def _diff(kind: str, a: dict[str, dict[str, Any]], b: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for key in sorted(set(a) | set(b)):
        if key not in b:
            out.append({"change": "REMOVED", "ref_kind": kind, "key": key[:300], "fields": []})
        elif key not in a:
            out.append({"change": "ADDED", "ref_kind": kind, "key": key[:300], "fields": []})
        else:
            changed = [_PUBLIC.get(f, f) for f in a[key] if a[key][f] != b[key][f]]
            if changed:
                out.append({"change": "CHANGED", "ref_kind": kind, "key": key[:300], "fields": changed})
    return out


def compare_bom_revisions(
    caller: Caller, bom_revision_id: uuid.UUID, other_bom_revision_id: uuid.UUID
) -> list[dict[str, Any]]:
    """Changes going FROM ``other`` TO ``bom_revision_id`` (ADDED = only in this revision)."""
    this = _revision(caller, bom_revision_id)
    other = BomRevision.objects.filter(pk=other_bom_revision_id).first()
    if other is None:
        raise NotFound()
    n_this, l_this = _snapshot(this)
    n_other, l_other = _snapshot(other)
    return _diff("NODE", n_other, n_this) + _diff("LINE", l_other, l_this)


def bom_dxf_reconciliation(caller: Caller, bom_revision_id: uuid.UUID) -> dict[str, Any]:
    r = _revision(caller, bom_revision_id)
    parts_rows = list(
        BomNode.objects.filter(bom_revision=r, node_kind=NodeKind.PART).order_by("sort_order", "id")
    )
    approved = set(
        DieRevision.objects.filter(
            pk__in=[n.die_revision_id for n in parts_rows if n.die_revision_id],
            status=RevisionStatus.APPROVED,
        ).values_list("id", flat=True)
    )
    parts = [
        BomPart(str(n.pk), n.name_fa, n.cut_qty_per_unit, 1 if n.die_revision_id in approved else 0)
        for n in parts_rows
    ]
    patterns = list(
        DxfArtifact.objects.filter(
            style_revision_id=r.style_revision_id,
            purpose=DxfPurpose.PATTERN,
            status=DxfArtifactStatus.CURRENT_APPROVED,
        ).order_by("id")
    )
    run = (
        DxfExtractionRun.objects.filter(dxf_artifact__in=patterns, state=RunState.SUCCEEDED)
        .order_by("-finished_at", "-created_at", "-id")
        .first()
    )
    base: dict[str, Any] = {
        "bom_revision_id": str(r.pk),
        "pattern_dxf_artifact_ids": [str(a.pk) for a in patterns],
        "extraction_run_id": str(run.pk) if run else None,
        "part_count": len(parts),
        "parts_without_pattern": sum(1 for n in parts_rows if n.pattern_dxf_artifact_id is None),
        "cut_parts_without_approved_die": sum(
            1 for p in parts if (p.cut_qty_per_unit or 0) > 0 and p.approved_die_count != 1
        ),
        "decision_id": "DEC-077",
        "part_of_release": False,
    }
    if run is None:
        return {**base, "piece_count": None, "verdict": NO_PATTERN_PIECES, "discrepancies": []}
    pieces = [
        DxfPiece(str(c.pk), c.candidate_name_normalized)
        for c in DieCandidate.objects.filter(extraction_run=run).order_by("group_index")
    ]
    out = reconcile(parts, pieces)
    return {
        **base,
        "piece_count": out.piece_count,
        "verdict": out.verdict,
        "discrepancies": [d.as_dict() for d in out.discrepancies],
    }
