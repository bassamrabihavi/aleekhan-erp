"""Synthetic PHASE_04 builders (04.2). Every value here is SYNTHETIC and labelled
«محیط آزمایشی — داده ساختگی»: no real Rahkaran item code, material name, unit list, colour, waste rate,
route, operation template or time (DEC-028 / DEC-046; sign-off rows 16 / 18: no mockup number is data).
Synthetic item codes start with ``SYN-`` and unit codes with ``SYN_`` so they read as test data at a glance.

* :func:`ensure_phase04_catalogue` re-creates the 0041 seed (seven handoff role codes, two disabled sources)
  after a transactional flush, with the same frozen values.
* The builders write rows directly (the 04.3 engine owns the use cases, audit and outbox).
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from decimal import Decimal
from importlib import import_module
from typing import Any

from django.db.models.functions import Now

from platform_core.engineering.bom_models import BomLine, BomNode, BomRevision, MaterialRole
from platform_core.engineering.opc_models import OpcDependency, OpcOperation, OpcRevision
from platform_core.engineering.time_models import TimeObservation, TimeStudy
from platform_core.identity.models import Permission, User
from platform_core.integration.models import IntegrationSource
from platform_core.material.models import MaterialItem, MaterialUom
from platform_core.product_identity.models import StyleRevision

from .phase01_factories import SYN

__all__ = ["SYN"]


def _n() -> str:
    return secrets.token_hex(4)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


# ----------------------------------------------------------------------------------------- catalogue
def ensure_phase04_catalogue() -> None:
    """After a transactional flush: the 0041 material roles / sources (enabled as 0045 leaves them), the 0042
    matrix v4.0 rows (DEC-074 (a) APPROVED) and the 0045 job type, same frozen values. The 0042 / 0043
    guard functions are DDL (not flushed)."""
    from .phase03_factories import _ensure_matrix_v30

    v40 = import_module("platform_core.migrations.0042_dec074_matrix_v40")
    if not Permission.objects.filter(action__in=list(v40.PERMISSIONS)).exists():
        _ensure_matrix_v30(v40)  # generic: permissions, new roles, grants, re-used roles -> 4.0
    seed = import_module("platform_core.migrations.0041_phase04_seed_catalogue")
    for code, label, prefix, order in seed.ROLES:
        MaterialRole.objects.get_or_create(
            code=code,
            defaults={
                "label_fa": label,
                "display_prefix_fa": prefix,
                "sort_order": order,
                "provenance": "MIGRATION_SEED",
            },
        )
    m45 = import_module("platform_core.migrations.0045_phase04_integration")
    for row in seed.SOURCES:
        IntegrationSource.objects.get_or_create(
            code=row["code"],
            defaults={
                **{k: v for k, v in row.items() if k != "code"},
                "direction": "READ_ONLY",
                "threshold_basis": "TECHNICAL_DEFAULT",
                "is_enabled": row["code"] in m45.SOURCES,  # 04.6: 0045 enables both (DEC-076 / DEC-031)
            },
        )
    from platform_core.jobs.models import JobDefinition

    JobDefinition.objects.get_or_create(  # 04.6: the legacy BOM dry-run job type of 0045
        job_type=m45.JOB_TYPE, defaults={"name_fa": m45.JOB_NAME_FA, "cancellable": False, "protected": False}
    )


# ----------------------------------------------------------------------------------------- material
def uom(group: str = "COUNT", **over: Any) -> MaterialUom:
    data: dict[str, Any] = {
        "code": f"SYN_{_n().upper()}",
        "label_fa": f"واحد ساختگی {SYN}",
        "unit_group": group,
        "provenance": "SEED_SYNTHETIC",
    }
    data.update(over)
    return MaterialUom.objects.create(**data)


def material(base: MaterialUom, **over: Any) -> MaterialItem:
    data: dict[str, Any] = {
        "code": f"SYN-{_n()}",
        "canonical_name_fa": f"ماده ساختگی {_n()} {SYN}",
        "base_uom": base,
        "material_kind": "LEATHER",
        "status": "IMPORTED_UNVERIFIED",
    }
    data.update(over)
    return MaterialItem.objects.create(**data)


# ----------------------------------------------------------------------------------------- revisions
def decide(model: Any, rev: Any, maker: User, approver: User, status: str = "APPROVED") -> Any:
    """DRAFT -> SUBMITTED -> ``status`` (maker != approver), returns the refreshed revision."""
    model.objects.filter(pk=rev.pk).update(status="SUBMITTED", submitted_by=maker, submitted_at=Now())
    extra = {"decision_reason": "synthetic reason"} if status == "REJECTED" else {}
    model.objects.filter(pk=rev.pk).update(status=status, decided_by=approver, decided_at=Now(), **extra)
    rev.refresh_from_db()
    return rev


def bom_revision(style_rev: StyleRevision, maker: User, **over: Any) -> BomRevision:
    data: dict[str, Any] = {
        "bom_no": f"BM-SYN-{_n()}",
        "style_revision": style_rev,
        "revision_no": 1,
        "output_uom_id": "PIECE",
        "created_by": maker,
    }
    data.update(over)
    return BomRevision.objects.create(**data)


def root(rev: BomRevision, **over: Any) -> BomNode:
    data: dict[str, Any] = {
        "bom_revision": rev,
        "node_kind": "PRODUCT",
        "name_fa": f"محصول ساختگی {SYN}",
        "qty_per_parent": Decimal(1),
    }
    data.update(over)
    return BomNode.objects.create(**data)


def node(parent: BomNode, unit: MaterialUom, kind: str = "PART", qty: str = "1", **over: Any) -> BomNode:
    data: dict[str, Any] = {
        "bom_revision_id": parent.bom_revision_id,
        "parent_node": parent,
        "node_kind": kind,
        "name_fa": f"قطعه ساختگی {_n()}",
        "qty_per_parent": Decimal(qty),
        "qty_uom": unit,
    }
    data.update(over)
    return BomNode.objects.create(**data)


def line(at: BomNode, role: str = "EXTRA_LEATHER", order: int = 1, **over: Any) -> BomLine:
    data: dict[str, Any] = {
        "bom_revision_id": at.bom_revision_id,
        "node": at,
        "role_id": role,
        "display_order": order,
        "material_text_raw": f"متن خام ساختگی {SYN}",
    }
    data.update(over)
    return BomLine.objects.create(**data)


def opc_revision(style_rev: StyleRevision, maker: User, **over: Any) -> OpcRevision:
    data: dict[str, Any] = {
        "opc_no": f"OPC-SYN-{_n()}",
        "style_revision": style_rev,
        "revision_no": 1,
        "output_uom_id": "PIECE",
        "created_by": maker,
    }
    data.update(over)
    return OpcRevision.objects.create(**data)


def operation(rev: OpcRevision, seq: str, kind: str = "MANUAL", **over: Any) -> OpcOperation:
    data: dict[str, Any] = {
        "opc_revision": rev,
        "seq_label": seq,
        "title_fa": f"عملیات ساختگی {seq} {SYN}",
        "op_kind": kind,
        "min_persons": 1 if kind != "WAIT" else 0,
        "max_persons": 1 if kind != "WAIT" else 0,
    }
    data.update(over)
    return OpcOperation.objects.create(**data)


def edge(pred: OpcOperation, succ: OpcOperation, **over: Any) -> OpcDependency:
    data: dict[str, Any] = {"opc_revision_id": pred.opc_revision_id, "predecessor": pred, "successor": succ}
    data.update(over)
    return OpcDependency.objects.create(**data)


# ----------------------------------------------------------------------------------------- time study
def study(op: OpcOperation, owner: User, observers: list[User] | None = None, **over: Any) -> TimeStudy:
    rev = OpcRevision.objects.get(pk=op.opc_revision_id)
    data: dict[str, Any] = {
        "study_no": f"TS-SYN-{_n()}",
        "opc_operation": op,
        "opc_revision": rev,
        "style_revision_id": rev.style_revision_id,
        "purpose": f"مطالعه ساختگی {SYN}",
        "observation_type": "REPETITIVE_UNIT",
        "owner": owner,
        "observer_ids": [str(u.pk) for u in observers or []],
        "created_by": owner,
    }
    data.update(over)
    return TimeStudy.objects.create(**data)


def observation(
    st: TimeStudy, observer: User, persons: list[str] | None = None, **over: Any
) -> TimeObservation:
    person_seconds = persons if persons is not None else ["42.5"]
    data: dict[str, Any] = {
        "time_study": st,
        "observation_kind": "REPETITIVE_UNIT",
        "start_utc": "2026-12-17T06:00:00+00:00",
        "end_utc": "2026-12-17T06:01:00+00:00",
        "elapsed_seconds": Decimal("60.000"),
        "quantity_input": Decimal(1),
        "quantity_good": Decimal(1),
        "quantity_scrap": Decimal(0),
        "person_active_seconds": [float(p) for p in person_seconds],
        "operator_count": len(person_seconds),
        "observer": observer,
        "idempotency_key": uuid.uuid4(),
        "created_by": observer,
    }
    data.update(over)
    return TimeObservation.objects.create(**data)
