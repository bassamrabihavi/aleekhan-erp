"""Synthetic PHASE_03 builders (03.2). Every value here is SYNTHETIC and labelled
«محیط آزمایشی — داده ساختگی»: no real die code, die-code prefix P, product-type segment T, cliche code,
brand, DXF file or tracker row (DEC-008: P and T never in Git; DEC-028 / DEC-046, rule R-38). The synthetic
prefix ``9999`` and type segments ``9x`` read as test data at a glance; they say nothing about the real rule.

* :func:`ensure_phase03_catalogue` re-creates the 0032 sources and the matrix v3.0 rows of 0033 after a
  transactional flush (race / API tests), with the same frozen values.
* The builders write rows directly (the 03.3 engine owns the real use cases, audit and outbox).
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from decimal import Decimal
from importlib import import_module
from typing import Any

from django.db import connection
from django.db.models.functions import Now

from platform_core.documents.models import DocumentRevision
from platform_core.engineering.models import (
    Cliche,
    ClicheRevision,
    Die,
    DieCodeRuleRevision,
    DieRevision,
    DxfArtifact,
    DxfExtractionRun,
    Jig,
    JigRevision,
    SkivingPlan,
    SkivingRevision,
)
from platform_core.identity.models import Permission, Role, RolePermission, User
from platform_core.integration.models import IntegrationSource
from platform_core.jobs.models import JobDefinition
from platform_core.product_identity.models import StyleRevision
from platform_core.toolroom.models import ToolroomLocation

from .phase01_factories import SYN, document, revision, stored_object

__all__ = ["SYN"]

SYN_PREFIX = "9999"  # synthetic die-code prefix P (the real P lives only on the server, DEC-008)
SHA = "0" * 63 + "3"  # synthetic tracker hash (not the registered baseline)


def _n() -> str:
    return secrets.token_hex(4)


# ----------------------------------------------------------------------------------------- catalogue
def ensure_phase03_catalogue() -> None:
    """After a transactional flush: the 0032 sources, the 0033 / 0036 / 0038 matrix rows and the 0037 job type
    (same frozen values)."""
    seed = import_module("platform_core.migrations.0032_phase03_seed_sources")
    for row in seed.SOURCES:
        IntegrationSource.objects.get_or_create(
            code=row["code"], defaults={k: v for k, v in row.items() if k != "code"}
        )
    v30 = import_module("platform_core.migrations.0033_dec062_matrix_v30")
    if not Permission.objects.filter(action__in=list(v30.PERMISSIONS)).exists():
        _ensure_matrix_v30(v30)
    _ensure_matrix_v31()
    _ensure_matrix_v32()
    # 0037: the job type of the DXF extraction runner (a flush removes it like every seeded row)
    v37 = import_module("platform_core.migrations.0037_phase03_integration")
    JobDefinition.objects.get_or_create(
        job_type=v37.JOB_TYPE, defaults={"name_fa": v37.JOB_NAME_FA, "cancellable": False, "protected": False}
    )


def _ensure_matrix_v32() -> None:
    """The 0038 matrix v3.2 row (DEC-073 (a) PROVISIONAL, same frozen values): engineering_approver
    re-queues a FAILED DXF extraction run."""
    v32 = import_module("platform_core.migrations.0038_dec073_dxf_run_retry")
    role = Role.objects.filter(code=v32.ROLE).first()
    if role is None or Permission.objects.filter(action=v32.ACTION).exists():
        return
    Permission.objects.create(
        action=v32.ACTION,
        module="engineering",
        description_fa=v32.DESCRIPTION_FA,
        mfa_step_up=False,
        business_approval=False,
        maker_checker=False,
        matrix_version=v32.MATRIX_VERSION,
        decision_id=v32.DECISION,
    )
    with connection.cursor() as cur:  # test DB owner: same bypass as the migration for the ACTIVE role
        cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
        try:
            RolePermission.objects.create(role=role, permission_id=v32.ACTION, grant_mode="SCOPE")
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            cur.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
        cur.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
        try:
            Role.objects.filter(pk=role.pk).update(matrix_version=v32.MATRIX_VERSION)
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            cur.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")


def _ensure_matrix_v31() -> None:
    """The 0036 matrix v3.1 rows (DEC-062 amendment 2026-12-15, same frozen values): engineering roles read
    documents (S2 cap) and products."""
    v31 = import_module("platform_core.migrations.0036_dec062_engineering_read_rights")
    roles = {r.code: r for r in Role.objects.filter(code__in=list(v31.ROLES))}
    present = Permission.objects.filter(action__in=list(v31.ADDED_GRANTS)).count() == len(v31.ADDED_GRANTS)
    if len(roles) != len(v31.ROLES) or not present:
        return
    if RolePermission.objects.filter(
        role__code__in=list(v31.ROLES), permission_id__in=list(v31.ADDED_GRANTS)
    ).exists():
        return
    with connection.cursor() as cur:  # test DB owner: same bypass as the migration for ACTIVE roles
        cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
        try:
            for action, cap in v31.ADDED_GRANTS.items():
                for code in v31.ROLES:
                    RolePermission.objects.create(
                        role=roles[code], permission_id=action, grant_mode="SCOPE", max_sensitivity=cap
                    )
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            cur.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
        cur.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
        try:
            Role.objects.filter(code__in=list(v31.ROLES)).update(matrix_version=v31.MATRIX_VERSION)
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            cur.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")


def _ensure_matrix_v30(v30: Any) -> None:
    """``decision_of``: a matrix (8.1) whose permissions do not all come from one decision."""
    decision_of = getattr(v30, "decision_of", lambda action: v30.DECISION)
    for action, (desc, mfa, ba, sod) in v30.PERMISSIONS.items():
        Permission.objects.create(
            action=action,
            module=action.split(".")[0],
            description_fa=desc,
            mfa_step_up=mfa,
            business_approval=ba,
            maker_checker=sod,
            matrix_version=v30.MATRIX_VERSION,
            decision_id=decision_of(action),
        )
    new_roles = {
        code: Role.objects.create(
            code=code,
            name_fa=name,
            kind="BUSINESS",
            status="DRAFT",
            decision_id=v30.DECISION,
            provenance="MIGRATION_SEED",
        )
        for code, name in v30.ROLES.items()
    }
    existing = {r.code: r for r in Role.objects.filter(code__in=list(v30.PREVIOUS_VERSIONS))}
    # the PHASE_08 matrix has cells for the own records; every other grant is SCOPE
    own: frozenset[tuple[str, str]] = getattr(v30, "OWN_CELLS", frozenset())
    with connection.cursor() as cur:  # test DB owner: same bypass as the migration for ACTIVE roles
        cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
        try:
            for action, codes in v30.GRANTS.items():
                for code in codes:
                    target = new_roles.get(code) or existing.get(code)
                    if target is not None:
                        mode = "OWN" if (action, code) in own else "SCOPE"
                        RolePermission.objects.create(role=target, permission_id=action, grant_mode=mode)
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            cur.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
        Role.objects.filter(code__in=list(v30.ROLES)).update(
            status="ACTIVE", matrix_version=v30.MATRIX_VERSION
        )
        if len(existing) == len(v30.PREVIOUS_VERSIONS):
            cur.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
            try:
                Role.objects.filter(code__in=list(existing)).update(matrix_version=v30.MATRIX_VERSION)
                cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
            finally:
                cur.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")


# ----------------------------------------------------------------------------------------------- DXF
def dxf_document_revision(uploader: User, *, clean: bool = True, **over: Any) -> DocumentRevision:
    """A document revision of a synthetic DXF (random bytes hash; no real drawing). It starts QUARANTINED
    (SEC-03) and is marked CLEAN by the synthetic scanner unless ``clean=False``."""
    obj = stored_object(sha256=hashlib.sha256(secrets.token_bytes(16)).hexdigest())
    data: dict[str, Any] = {"upload_type_id": "dxf", "original_name": f"syn-{_n()}.dxf"}
    data.update(over)
    rev = revision(document(uploader), uploader, obj=obj, **data)
    if clean:
        DocumentRevision.objects.filter(pk=rev.pk).update(
            scan_status="CLEAN", scanned_at=Now(), scanner_version="syn-scanner"
        )
        rev.refresh_from_db()
    return rev


def dxf_artifact(registrant: User, **over: Any) -> DxfArtifact:
    doc_rev = over.pop("document_revision", None) or dxf_document_revision(registrant)
    data: dict[str, Any] = {
        "document_revision": doc_rev,
        "sha256": doc_rev.sha256,
        "original_name": doc_rev.original_name,
        "purpose": "PATTERN",
        "insunits_code": 5,  # the real samples are cm (PHASE_03_SOURCE_FACTS C); synthetic file
        "source_unit": "CM",
        "created_by": registrant,
    }
    data.update(over)
    return DxfArtifact.objects.create(**data)


def extraction_run(artifact: DxfArtifact, requester: User, **over: Any) -> DxfExtractionRun:
    data: dict[str, Any] = {
        "dxf_artifact": artifact,
        "source_sha256": artifact.sha256,
        "rule_version": "LEGACY_ACI1_V1",
        "parser_version": "syn-0.0.1",
        "created_by": requester,
    }
    data.update(over)
    run = DxfExtractionRun.objects.create(**data)
    return run


def candidate_data(run: DxfExtractionRun, group_index: int = 0, **over: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "extraction_run": run,
        "group_index": group_index,
        "source_entity_handles": ["A1", "A2", "A3"],
        "source_aci_color": 1,
        "source_layer": "syn_layer",
        "geometry_types": ["LWPOLYLINE", "TEXT"],
        "member_count": 3,
        "bbox_min_x": Decimal("0"),
        "bbox_min_y": Decimal("0"),
        "bbox_max_x": Decimal("10.5"),
        "bbox_max_y": Decimal("4.25"),
        "bbox_unit": run.dxf_artifact.source_unit,
        "extracted_text_raw": [f"متن ساختگی {SYN}"],
    }
    data.update(over)
    return data


# ---------------------------------------------------------------------------------------- tools
def approve_revision(model: Any, rev: Any, maker: User, approver: User) -> Any:
    """DRAFT -> SUBMITTED -> APPROVED (maker != approver), returns the refreshed revision."""
    model.objects.filter(pk=rev.pk).update(status="SUBMITTED", submitted_by=maker, submitted_at=Now())
    model.objects.filter(pk=rev.pk).update(status="APPROVED", decided_by=approver, decided_at=Now())
    rev.refresh_from_db()
    return rev


def die(maker: User, **over: Any) -> Die:
    data: dict[str, Any] = {
        "die_name": f"تیغه ساختگی {_n()} {SYN}",
        "material": "WOOD",
        "created_by": maker,
    }
    data.update(over)
    return Die.objects.create(**data)


def die_revision(d: Die, maker: User, artifact: DxfArtifact | None, **over: Any) -> DieRevision:
    data: dict[str, Any] = {"die": d, "revision_no": 1, "dxf_artifact": artifact, "created_by": maker}
    data.update(over)
    return DieRevision.objects.create(**data)


def approved_die(maker: User, approver: User) -> tuple[Die, DieRevision]:
    d = die(maker)
    art = dxf_artifact(maker, purpose="DIE")
    rev = approve_revision(DieRevision, die_revision(d, maker, art), maker, approver)
    Die.objects.filter(pk=d.pk).update(current_revision=rev, status="ACTIVE")
    d.refresh_from_db()
    return d, rev


def cliche(maker: User, **over: Any) -> Cliche:
    data: dict[str, Any] = {
        "cliche_code": f"SYN{secrets.randbelow(10**6):06d}",
        "brand_label": f"برند ساختگی {SYN}",
        "created_by": maker,
    }
    data.update(over)
    return Cliche.objects.create(**data)


def cliche_revision(c: Cliche, maker: User, **over: Any) -> ClicheRevision:
    data: dict[str, Any] = {"cliche": c, "revision_no": 1, "created_by": maker}
    data.update(over)
    return ClicheRevision.objects.create(**data)


def jig(style_rev: StyleRevision, maker: User, **over: Any) -> Jig:
    data: dict[str, Any] = {
        "jig_type": "syn_jig",
        "name_fa": f"مقر ساختگی {SYN}",
        "style_revision": style_rev,
        "created_by": maker,
    }
    data.update(over)
    return Jig.objects.create(**data)


def jig_revision(j: Jig, maker: User, **over: Any) -> JigRevision:
    data: dict[str, Any] = {"jig": j, "revision_no": 1, "created_by": maker}
    data.update(over)
    return JigRevision.objects.create(**data)


def skiving_plan(style_rev: StyleRevision, maker: User, **over: Any) -> SkivingPlan:
    data: dict[str, Any] = {
        "style_revision": style_rev,
        "piece_label": f"قطعه ساختگی {_n()}",
        "created_by": maker,
    }
    data.update(over)
    return SkivingPlan.objects.create(**data)


def skiving_revision(p: SkivingPlan, maker: User, **over: Any) -> SkivingRevision:
    data: dict[str, Any] = {"skiving_plan": p, "revision_no": 1, "created_by": maker}
    data.update(over)
    return SkivingRevision.objects.create(**data)


def die_code_rule(maker: User, **over: Any) -> DieCodeRuleRevision:
    data: dict[str, Any] = {
        "revision_no": DieCodeRuleRevision.objects.count() + 1,
        "prefix_segment": SYN_PREFIX,
        "rule_spec": {"synthetic": True},
        "source_workbook_sha256": SHA,
        "created_by": maker,
    }
    data.update(over)
    return DieCodeRuleRevision.objects.create(**data)


def location(**over: Any) -> ToolroomLocation:
    data: dict[str, Any] = {"code": f"SYN-{_n().upper()}", "name_fa": f"قفسه ساختگی {SYN}"}
    data.update(over)
    return ToolroomLocation.objects.create(**data)


def key() -> uuid.UUID:
    return uuid.uuid4()


def golden_tracker_batch(
    workdir: Any, ptype_label: str, seg: str, register: Any = None, *, prefix: str = SYN_PREFIX
) -> Any:
    """03.6: a synthetic tracker workbook written to ``workdir`` (outside the repository) and imported through
    the server-side reader (``tracker_import``) - the only source of a golden run (REV-0334). The default
    register is two formula-built codes of product ``0001`` (``…0101``, ``…0102``) of the given type label."""
    from pathlib import Path

    from platform_core.engineering import tracker_import
    from platform_core.integration.models import ImportBatch

    from .phase03_workbooks import RegisterRow, sha, write_tracker

    rows = register or [
        RegisterRow("0001", "a", ptype=ptype_label, code=f"{prefix}{seg}00010101", formula=True),
        RegisterRow("0001", "b", ptype=ptype_label, code=f"{prefix}{seg}00010102", formula=True),
    ]
    path = write_tracker(Path(workdir) / f"tracker-{uuid.uuid4().hex[:8]}.xlsx", rows)
    report = tracker_import.import_tracker_workbook(path, expected_sha256=sha(path))
    return ImportBatch.objects.get(pk=report.batch_id)


def activate_golden_rule(
    maker: Any,
    checker: Any,
    ptype: Any,
    seg: str,
    workdir: Any,
    *,
    scope: str = "PRODUCT",
    register: Any = None,
) -> DieCodeRuleRevision:
    """Create (maker) -> golden run from a synthetic imported tracker -> activate (checker), engine only."""
    from platform_core.engineering import die_codes

    batch = golden_tracker_batch(workdir, ptype.label_fa, seg, register)
    rule = die_codes.create_rule_revision(
        maker,
        prefix_segment=SYN_PREFIX,
        seq_scope=scope,
        type_segments={ptype.pk: seg},
        source_workbook_sha256=batch.file_sha256,
    )
    rule, _res = die_codes.record_golden_run(
        maker, rule.pk, batch_id=batch.pk, expected_version=rule.row_version
    )
    return die_codes.activate_rule_revision(checker, rule.pk, expected_version=rule.row_version)
