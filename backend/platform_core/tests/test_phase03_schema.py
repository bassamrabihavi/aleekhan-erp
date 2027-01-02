"""PHASE_03 / 03.2 schema contract: tables, names, CHECK/UNIQUE/FK/trigger guards, seeds and the matrix
v3.0 (DEC-062). Synthetic data only (``phase03_factories``): no real die code, prefix P, type segment T,
cliche code, brand, DXF or tracker row (DEC-008: P and T are never in Git).

Acceptance touched at DB level: ENG-01..05, DIE-01..06, CLI-01..04, SUP-01..05, INV-03-01..09 (the engine and
the API of 03.3 / 03.4 add audit, outbox and the HTTP contract on top of these guards).
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.models import F
from django.db.models.functions import Now

from platform_core.commercial.models import ClicheArtworkApproval
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase03_factories as f
from platform_core.devtools.phase01_factories import SYN, user
from platform_core.engineering.models import (
    Cliche,
    ClicheConflict,
    ClicheConflictVariant,
    ClicheRevision,
    Die,
    DieCandidate,
    DieCode,
    DieCodeRuleRevision,
    DieCodeTypeSegment,
    DieRevision,
    DieTrackerEntry,
    DieTrackerLink,
    DxfArtifact,
    DxfExtractionRun,
    EngineeringChangeRequest,
    PackageItem,
    SkivingRegion,
    SkivingRevision,
    TechnicalPackage,
    ToolFabricationRequest,
    ToolLocationProjection,
)
from platform_core.identity.models import Permission, Role, RoleAssignment, RolePermission, User
from platform_core.integration.models import IntegrationSource
from platform_core.supply.models import FabricationFollowUp, SupplierPromise
from platform_core.toolroom.models import ToolInspection, ToolInstance, ToolMovement, ToolReceipt

pytestmark = pytest.mark.django_db
GUARDS = import_module("platform_core.migrations.0031_phase03_db_guards")
SEED32 = import_module("platform_core.migrations.0032_phase03_seed_sources")
V30 = import_module("platform_core.migrations.0033_dec062_matrix_v30")
PHASE03_TABLES = list(GUARDS.PHASE03_TABLES)


@contextmanager
def refused(rule: str) -> Iterator[None]:
    """The statement (or the deferred check at the end of the block) is refused with ``rule`` in the
    message."""
    with pytest.raises(IntegrityError) as exc, transaction.atomic():
        yield
        with connection.cursor() as cur:
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert rule in str(exc.value), str(exc.value)


def _rows(sql: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return list(cur.fetchall())


def _raw_delete(table: str, pk: Any) -> None:
    with connection.cursor() as cur:
        cur.execute(f"DELETE FROM {table} WHERE id = %s", [pk])  # noqa: S608 - fixed test table names


def _immediate() -> None:
    with connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute("SET CONSTRAINTS ALL DEFERRED")


def _users(n: int = 3) -> list[User]:
    return [user() for _ in range(n)]


# ---------------------------------------------------------------------------------------- structure
def test_phase03_tables_exist_with_owning_module_prefix() -> None:
    tables = {r[0] for r in _rows("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}
    assert set(PHASE03_TABLES) <= tables
    assert all(t.startswith(("engineering_", "supply_", "toolroom_", "commercial_")) for t in PHASE03_TABLES)
    assert len(PHASE03_TABLES) == len(set(PHASE03_TABLES)) == 33
    # DEC-066 OPEN: no watched-folder table; DEC-067 OPEN: no at-risk column
    assert not [t for t in tables if "watch" in t]
    assert not _rows(
        "SELECT 1 FROM information_schema.columns WHERE table_name = ANY(%s) AND column_name LIKE %s",
        [PHASE03_TABLES, "%at_risk%"],
    )


def test_phase03_constraint_and_index_names_follow_convention() -> None:
    prefix = {"c": "ck_", "f": "fk_", "u": "uq_", "x": "ex_", "t": "trg_"}
    bad = [
        (t, n)
        for n, t, k in _rows(
            "SELECT c.conname, t.relname, c.contype FROM pg_constraint c "
            "JOIN pg_class t ON t.oid = c.conrelid WHERE t.relname = ANY(%s)",
            [PHASE03_TABLES],
        )
        if not (str(n).endswith("_pkey") if k == "p" else str(n).startswith(prefix.get(str(k), "?")))
    ]
    bad += [
        (t, n)
        for n, t in _rows(
            "SELECT ic.relname, t.relname FROM pg_index i JOIN pg_class ic ON ic.oid = i.indexrelid "
            "JOIN pg_class t ON t.oid = i.indrelid WHERE t.relname = ANY(%s) "
            "AND NOT EXISTS (SELECT 1 FROM pg_constraint c WHERE c.conindid = i.indexrelid)",
            [PHASE03_TABLES],
        )
        if not str(n).startswith(("ix_", "uq_"))
    ]
    assert bad == []


def test_phase03_timestamps_are_timestamptz_and_codes_are_varchar14() -> None:
    rows = _rows(
        "SELECT table_name, column_name, data_type, character_maximum_length FROM information_schema.columns "
        "WHERE table_name = ANY(%s)",
        [PHASE03_TABLES],
    )
    stamps = {r[2] for r in rows if str(r[1]).endswith("_at") or r[1] == "as_of"}
    assert stamps == {"timestamp with time zone"}
    by_col = {(r[0], r[1]): (r[2], r[3]) for r in rows}
    assert by_col[("engineering_die_code", "code")] == ("character varying", 14)
    assert by_col[("engineering_die_tracker_entry", "die_code")] == ("character varying", 14)
    raw = by_col[("engineering_die_tracker_entry", "die_code_raw")]
    assert raw[0] == "character varying" and raw[1] > 14  # malformed values kept as read, never cut
    # DEC-065 OPEN: F label and thickness are separate, nullable, no FK
    assert by_col[("engineering_skiving_region", "target_f_label")][0] == "character varying"
    assert by_col[("engineering_skiving_region", "target_thickness_mm")][0] == "numeric"
    fk_cols = {
        str(c)
        for (c,) in _rows(
            "SELECT a.attname FROM pg_constraint c JOIN pg_attribute a ON a.attrelid = c.conrelid "
            "AND a.attnum = ANY(c.conkey) WHERE c.contype = 'f' "
            "AND c.conrelid = 'public.engineering_skiving_region'::regclass"
        )
    }
    assert not fk_cols & {"target_f_label", "target_thickness_mm"}


def test_every_phase03_foreign_key_is_protect_and_indexed() -> None:
    rows = _rows(
        "SELECT t.relname, c.conname, c.confdeltype, "
        "  EXISTS (SELECT 1 FROM pg_index i WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1]) "
        "FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE c.contype = 'f' AND t.relname = ANY(%s)",
        [PHASE03_TABLES],
    )
    assert len(rows) >= 100
    assert {r[2] for r in rows} == {"a"}
    assert [r[:2] for r in rows if not r[3]] == []


def test_every_phase03_table_has_its_generic_triggers_and_the_deferred_receipt_check() -> None:
    trig = {
        (str(t), str(n))
        for t, n in _rows(
            "SELECT c.relname, tg.tgname FROM pg_trigger tg JOIN pg_class c ON c.oid = tg.tgrelid "
            "WHERE NOT tg.tgisinternal AND c.relname = ANY(%s)",
            [PHASE03_TABLES],
        )
    }
    for t in GUARDS.TOUCH + GUARDS.BUMP:
        assert (t, f"trg_{t}_touch") in trig, t
    for t in GUARDS.NO_DELETE:
        assert (t, f"trg_{t}_no_delete") in trig, t
    for t in GUARDS.APPEND_ONLY:
        assert (t, f"trg_{t}_append_only") in trig, t
    for t in GUARDS.FROZEN:
        assert (t, f"trg_{t}_d_frozen") in trig, t
    every = {t for t, _ in trig}
    assert every == set(PHASE03_TABLES)  # no table without a guard
    deferred = {
        str(n)
        for (n,) in _rows(
            "SELECT tgname FROM pg_trigger WHERE tgdeferrable AND tginitdeferred AND tgname LIKE 'trg_%%'"
        )
    }
    assert "trg_toolroom_tool_receipt_committed" in deferred
    # every PHASE_03 function pins its search_path (no hijack through a temporary schema)
    loose = _rows(
        "SELECT proname FROM pg_proc WHERE (proname LIKE 'engineering_%%' OR proname LIKE 'phase03_%%' "
        "OR proname LIKE 'toolroom_%%' OR proname LIKE 'supply_%%' OR proname LIKE 'commercial_artwork_%%') "
        "AND NOT coalesce(proconfig, '{}') @> ARRAY['search_path=pg_catalog, pg_temp']"
    )
    assert loose == []


# -------------------------------------------------------------------------------------------- seeds
def test_seed_is_two_integration_sources_and_no_real_engineering_data() -> None:
    src = {s.code: s for s in IntegrationSource.objects.filter(code__in=[r["code"] for r in SEED32.SOURCES])}
    assert set(src) == {"legacy_die_tracker_xlsx", "legacy_cliche_xlsx"}
    assert {(s.kind, s.direction) for s in src.values()} == {("EXCEL_FILE", "READ_ONLY")}
    # DEC-008: no rule revision, prefix P, type segment T, code, die, cliche, tracker row or DXF in Git
    for model in (
        DieCodeRuleRevision,
        DieCodeTypeSegment,
        DieCode,
        Die,
        DieTrackerEntry,
        Cliche,
        DxfArtifact,
        ToolInstance,
    ):
        assert not model.objects.exists(), model
    for (prefix,) in _rows("SELECT prefix_segment FROM engineering_die_code_rule_revision"):
        assert prefix == f.SYN_PREFIX  # unreachable: the table is empty after migrate


# ------------------------------------------------------------------------------- matrix v3.0 (DEC-062)
MATRIX_DOC = Path(__file__).resolve().parents[3] / "docs" / "security" / "PERMISSION_MATRIX_DRAFT.md"
V30_COLUMNS = {
    "OA": "owner_admin",
    "MGT": "management_viewer",
    "ENG": "engineering_officer",
    "ENGA": "engineering_approver",
    "SUPO": "supply_officer",
    "TRK": "toolroom_keeper",
    "CM": "commercial_manager",
    "PO": "planning_officer",
    "PDS": "product_data_steward",
}


def _matrix_v30_doc() -> dict[str, tuple[set[str], set[str]]]:
    lines = MATRIX_DOC.read_text(encoding="utf-8").splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith("## 9. Matrix v3.0"))
    header_idx = next(i for i in range(start, len(lines)) if lines[i].startswith("| Permission"))
    header = [c.strip() for c in lines[header_idx].strip("|").split("|")]
    out: dict[str, tuple[set[str], set[str]]] = {}
    for ln in lines[header_idx + 2 :]:
        if not ln.startswith(("| engineering.", "| supply.", "| toolroom.", "| commercial.")):
            break
        row = dict(zip(header, [c.strip() for c in ln.strip("|").split("|")], strict=True))
        flags = set(re.findall(r"\b(MFA|BA|SoD)\b", row["Flags"]))
        holders = {code for col, code in V30_COLUMNS.items() if row[col] == "●"}
        assert all(row[col] in ("●", "—") for col in V30_COLUMNS), ln
        for action in row[header[0]].split(" / "):
            out[action.strip()] = (flags, holders)
    return out


def test_matrix_v30_seed_equals_section_9_of_the_matrix_document_cell_by_cell() -> None:
    doc = _matrix_v30_doc()
    assert set(doc) == set(V30.PERMISSIONS) and len(doc) == 38
    for action, (flags, holders) in doc.items():
        p = Permission.objects.get(action=action)
        assert (p.mfa_step_up, p.business_approval, p.maker_checker) == (
            "MFA" in flags,
            "BA" in flags,
            "SoD" in flags,
        ), action
        assert (p.matrix_version, p.decision_id) == ("3.0", "DEC-062")
        grants = set(RolePermission.objects.filter(permission=p).values_list("role__code", "grant_mode"))
        assert grants == {(code, "SCOPE") for code in holders}, action
    roles = {r.code: r for r in Role.objects.filter(code__in=list(V30_COLUMNS.values()))}
    # 0036, DEC-062 amendment 2026-12-15 (section 10): both engineering roles 3.1; 0038, DEC-073 PROVISIONAL
    # (section 11): engineering_approver 3.2
    # 0042, DEC-074 (a) APPROVED (section 12): every role re-used by PHASE_04 moved to 4.0
    v40 = import_module("platform_core.migrations.0042_dec074_matrix_v40")
    later = {"engineering_officer": "3.1", "engineering_approver": "3.2"}
    later.update({c: v40.MATRIX_VERSION for c in v40.PREVIOUS_VERSIONS})
    # 0049, DEC-084 = N5-1 (a) APPROVED (section 13): every role re-used by PHASE_05 moved to 5.0
    v50 = import_module("platform_core.migrations.0049_dec084_matrix_v50")
    later.update({c: v50.MATRIX_VERSION for c in v50.PREVIOUS_VERSIONS})
    # 0054, DEC-094 = N6-1 (a) APPROVED (section 14): every role re-used by PHASE_06 moved to 6.0
    v60 = import_module("platform_core.migrations.0054_dec094_matrix_v60")
    later.update({c: v60.MATRIX_VERSION for c in v60.PREVIOUS_VERSIONS})
    # 0060, DEC-015 (a) APPROVED (matrix v6.1): owner_admin (+ the two warehouse roles) moved to 6.1
    v61 = import_module("platform_core.migrations.0060_dec015_matrix_v61")
    later.update({c: v61.MATRIX_VERSION for c in v61.ROLES})
    # 0061, DEC-017 (b) APPROVED (matrix v6.2): the two warehouse roles moved to 6.2
    v62 = import_module("platform_core.migrations.0061_dec017_matrix_v62")
    later.update({c: v62.MATRIX_VERSION for c in v62.ROLES})
    # 0062, DEC-011 signed sheet (matrix v6.3): publish moves to planning_manager
    v63 = import_module("platform_core.migrations.0062_dec011_matrix_v63")
    later.update({c: v63.MATRIX_VERSION for c in v63.ROLES})
    # 0064, DEC-011 rule 6 (matrix v6.4): style time groups for the engineering, planning, production roles
    v64 = import_module("platform_core.migrations.0064_dec011_style_time_groups")
    later.update({c: v64.MATRIX_VERSION for c in v64.PREVIOUS_VERSIONS})
    v100 = import_module("platform_core.migrations.1004_phase10_matrix_v100")  # P10-D1 (a) PROVISIONAL
    later.update({c: v100.MATRIX_VERSION for c in v100.PREVIOUS_VERSIONS})
    v101 = import_module("platform_core.migrations.1005_phase10_labour_overhead")  # DEC-022
    later.update({c: v101.MATRIX_VERSION for c in v101.PREVIOUS_VERSIONS})
    v102 = import_module("platform_core.migrations.1007_phase10_owner_review")  # P10-D16
    later.update({c: v102.MATRIX_VERSION for c in v102.PREVIOUS_VERSIONS})
    assert {c: (r.status, r.matrix_version) for c, r in roles.items()} == {
        c: ("ACTIVE", later.get(c, "3.0")) for c in V30_COLUMNS.values()
    }
    new = [roles[c] for c in V30.ROLES]
    assert {(r.kind, r.decision_id) for r in new} == {("BUSINESS", "DEC-062")}
    assert not RoleAssignment.objects.filter(role__code__in=list(V30.ROLES)).exists()  # DEC-003: no user
    others = RolePermission.objects.filter(permission_id__in=list(V30.PERMISSIONS)).exclude(
        role__code__in=list(V30_COLUMNS.values())
    )
    assert not others.exists()


def test_dec062_answers_and_dec029_flags() -> None:
    def holders(action: str) -> set[str]:
        return set(RolePermission.objects.filter(permission_id=action).values_list("role__code", flat=True))

    assert holders("engineering.die_code.issue") == {"engineering_approver"}
    assert holders("commercial.cliche_artwork.approve") == {"commercial_manager"}
    assert holders("engineering.package.release") == {"engineering_approver"}
    dxf = Permission.objects.get(action="engineering.dxf.approve")
    assert (dxf.mfa_step_up, dxf.business_approval, dxf.maker_checker) == (True, False, False)
    # SUP-03: Supply never posts a physical receipt; the keeper does
    assert holders("toolroom.receipt.post") == {"toolroom_keeper"}
    assert "supply_officer" not in holders("engineering.die.manage")


def test_dec062_amendment_engineering_roles_read_documents_and_products_only() -> None:
    """Matrix v3.1 (0036, DEC-062 amendment 2026-12-15): engineering_officer and engineering_approver
    hold ``platform.document.read`` (S2 cap) and ``identity.product.read``; outside section 9 nothing else but
    the matrix v3.2 re-queue cell of engineering_approver (0038, DEC-073 PROVISIONAL, section 11)."""
    doc = _matrix_v30_doc()
    reads = {("platform.document.read", "SCOPE", "S2"), ("identity.product.read", "SCOPE", "")}
    v32 = {"engineering_approver": {("engineering.extraction_run.retry", "SCOPE", "")}}
    v40 = import_module("platform_core.migrations.0042_dec074_matrix_v40")  # section 12, DEC-074 (a)
    v64 = import_module("platform_core.migrations.0064_dec011_style_time_groups")  # DEC-011 rule 6
    for code in ("engineering_officer", "engineering_approver"):
        p04 = {(a, "SCOPE", "") for a, holders in v40.GRANTS.items() if code in holders}
        p04 |= {(a, "SCOPE", "") for a, holders in v64.GRANTS.items() if code in holders}
        extra = reads | v32.get(code, set()) | p04
        held = set(
            RolePermission.objects.filter(role__code=code).values_list(
                "permission_id", "grant_mode", "max_sensitivity"
            )
        )
        section9 = {(a, "SCOPE", "") for a, (_flags, holders) in doc.items() if code in holders}
        assert held == section9 | extra, code
        outside = {a for a, _m, _c in held if a not in V30.PERMISSIONS}
        assert outside == {a for a, _m, _c in extra}, code
        assert (
            not Permission.objects.filter(action__in=outside)
            .exclude(action__in=list(v40.PERMISSIONS))
            .exclude(action__in=list(v64.NEW_PERMISSIONS))
            .exclude(mfa_step_up=False, business_approval=False, maker_checker=False)
            .exists()
        )
    others = RolePermission.objects.filter(
        role__code__in=list(V30.ROLES), permission_id__in=["platform.document.read", "identity.product.read"]
    ).exclude(role__code__in=["engineering_officer", "engineering_approver"])
    assert not others.exists()  # supply_officer / toolroom_keeper unchanged


def test_owner_decides_engineering_directly_but_no_other_technical_role_can() -> None:
    from platform_core.authz import policy as P

    ba_technical = set(
        RolePermission.objects.filter(role__kind="TECHNICAL", permission__business_approval=True).values_list(
            "role__code", "permission_id"
        )
    )
    assert ba_technical == {("owner_admin", a) for a in P.OWNER_BA_ACTIONS}
    # 13 of v3.0 (0033) + 6 of v4.0 (0042, DEC-074 (a) APPROVED) + 7 of v5.0 (0049, DEC-084 (a) APPROVED)
    # + 5 of v6.0 (0054, DEC-094 (a) APPROVED) + 1 of v6.1 (0060, DEC-015 (a) APPROVED: the opening balance)
    # + 2 of v10.1 (1005, DEC-022)
    assert len(P.OWNER_BA_ACTIONS) == 34
    tech = Role.objects.create(code="syn_tech_role3", name_fa=f"نقش فنی ساختگی {SYN}", kind="TECHNICAL")
    for action in ("engineering.die.approve", "engineering.package.approve", "engineering.die_code.issue"):
        with refused("ck_role_technical_no_business_approval"):
            RolePermission.objects.create(role=tech, permission_id=action, grant_mode="SCOPE")
    # the owner is ACTIVE: any further grant is a new matrix version (DEC-062 "only" rows are not his)
    owner = Role.objects.get(code="owner_admin")
    with refused("ck_role_permission_draft_only"):
        RolePermission.objects.create(
            role=owner, permission_id="engineering.die_code.issue", grant_mode="SCOPE"
        )


# ---------------------------------------------------------------------------------------------- DXF
def test_dxf_unit_is_stored_as_read_and_never_assumed() -> None:
    (u,) = _users(1)
    a = f.dxf_artifact(u)
    assert (a.insunits_code, a.source_unit) == (5, "CM")
    with refused("ck_engineering_dxf_unit_matches_insunits"):
        f.dxf_artifact(u, insunits_code=5, source_unit="MM")
    with refused("ck_engineering_dxf_unit_matches_insunits"):
        f.dxf_artifact(u, insunits_code=None, source_unit="MM")  # no header -> UNKNOWN, never mm
    assert f.dxf_artifact(u, insunits_code=None, source_unit="UNKNOWN").source_unit == "UNKNOWN"
    assert f.dxf_artifact(u, insunits_code=13, source_unit="UNKNOWN").insunits_code == 13


def test_dxf_hash_is_unique_clean_and_equal_to_the_document() -> None:
    (u,) = _users(1)
    a = f.dxf_artifact(u)
    with refused("uq_engineering_dxf_artifact_"):  # the same bytes are registered once (DEC-029)
        f.dxf_artifact(u, document_revision=a.document_revision)
    with refused("ck_engineering_dxf_sha256_of_document"):
        f.dxf_artifact(u, sha256="a" * 64)
    with refused("ck_engineering_dxf_document_clean"):
        f.dxf_artifact(u, document_revision=f.dxf_document_revision(u, clean=False))


def test_dec029_one_current_approved_per_style_revision_and_purpose_self_approval_allowed() -> None:
    (u,) = _users(1)
    *_, srev = f2.styled()
    a1 = f.dxf_artifact(u, style_revision=srev)
    a2 = f.dxf_artifact(u, style_revision=srev)
    DxfArtifact.objects.filter(pk=a1.pk).update(status="CURRENT_APPROVED", approved_by=u, approved_at=Now())
    with refused("uq_engineering_dxf_artifact_one_current"):
        DxfArtifact.objects.filter(pk=a2.pk).update(
            status="CURRENT_APPROVED", approved_by=u, approved_at=Now()
        )
    with transaction.atomic():  # previous one SUPERSEDED in the same transaction
        DxfArtifact.objects.filter(pk=a1.pk).update(status="SUPERSEDED", superseded_at=Now())
        DxfArtifact.objects.filter(pk=a2.pk).update(
            status="CURRENT_APPROVED", approved_by=u, approved_at=Now()
        )
    with refused("ck_engineering_dxf_scope_frozen"):
        DxfArtifact.objects.filter(pk=a2.pk).update(purpose="DIE")
    with refused("terminal_immutable"):
        DxfArtifact.objects.filter(pk=a1.pk).update(status="CURRENT_APPROVED")
    with refused("ck_engineering_dxf_artifact_lifecycle"):
        DxfArtifact.objects.filter(pk=f.dxf_artifact(u).pk).update(status="SUPERSEDED", superseded_at=Now())
    with refused("approved_scope"):
        DxfArtifact.objects.filter(pk=f.dxf_artifact(u).pk).update(
            status="CURRENT_APPROVED", approved_by=u, approved_at=Now()
        )  # no style revision -> cannot become current
    with refused("append-only"):
        _raw_delete("engineering_dxf_artifact", a1.pk)


def test_extraction_run_publishes_candidates_only_while_running_and_counts_them() -> None:
    (u,) = _users(1)
    art = f.dxf_artifact(u)
    run = f.extraction_run(art, u)
    with refused("ck_engineering_candidate_run_running"):
        DieCandidate.objects.create(**f.candidate_data(run))
    DxfExtractionRun.objects.filter(pk=run.pk).update(state="RUNNING", started_at=Now())
    DieCandidate.objects.create(**f.candidate_data(run, 0))
    with refused("ck_engineering_candidate_unit_of_artifact"):
        DieCandidate.objects.create(**f.candidate_data(run, 1, bbox_unit="MM"))
    with refused("ck_engineering_candidate_v1_group_size"):
        DieCandidate.objects.create(
            **f.candidate_data(run, 1, member_count=2, source_entity_handles=["A", "B"])
        )
    with refused("uq_engineering_candidate_group"):
        DieCandidate.objects.create(**f.candidate_data(run, 0))
    with refused("ck_engineering_dxf_run_candidate_count"):
        DxfExtractionRun.objects.filter(pk=run.pk).update(
            state="SUCCEEDED", finished_at=Now(), entity_count=3, candidate_count=2
        )
    DxfExtractionRun.objects.filter(pk=run.pk).update(
        state="SUCCEEDED", finished_at=Now(), entity_count=3, candidate_count=1
    )
    with refused("ck_engineering_candidate_run_running"):
        DieCandidate.objects.create(**f.candidate_data(run, 5))
    run2 = f.extraction_run(art, u, parser_version="syn-0.0.2")
    DxfExtractionRun.objects.filter(pk=run2.pk).update(state="RUNNING", started_at=Now())
    DieCandidate.objects.create(**f.candidate_data(run2, 0))
    with refused("ck_engineering_dxf_run_no_partial_publish"):  # T12: no partial publish
        DxfExtractionRun.objects.filter(pk=run2.pk).update(
            state="FAILED", finished_at=Now(), error_code="PARSE_ERROR"
        )
    with refused("ck_engineering_dxf_run_sha256_of_artifact"):
        f.extraction_run(art, u, parser_version="syn-0.0.3", source_sha256="b" * 64)
    with refused("uq_engineering_dxf_run_input"):
        f.extraction_run(art, u)


# ---------------------------------------------------------------------------------- die code (DEC-008)
def _golden_source() -> dict[str, Any]:
    """03.6: a golden run names its tracker batch and that batch's hash (= the rule's workbook hash)."""
    batch, _row = f2.staging("Sheet3")
    return {"golden_batch": batch, "golden_source_sha256": F("source_workbook_sha256")}


def _active_rule(maker: User, approver: User, ptype: Any, segment: str = "97") -> DieCodeRuleRevision:
    rule = f.die_code_rule(maker)
    DieCodeTypeSegment.objects.create(
        rule_revision=rule, product_type=ptype, type_segment=segment, created_by=maker
    )
    DieCodeRuleRevision.objects.filter(pk=rule.pk).update(
        golden_total=3, golden_matched=3, golden_checked_at=Now(), decision_id="DEC-008", **_golden_source()
    )
    DieCodeRuleRevision.objects.filter(pk=rule.pk).update(
        status="ACTIVE", activated_by=approver, activated_at=Now()
    )
    rule.refresh_from_db()
    return rule


def _sys_code(rule: DieCodeRuleRevision, product: Any, issuer: User, **over: Any) -> DieCode:
    seg = {
        "prefix_segment": rule.prefix_segment,
        "type_segment": over.pop("type_segment", "97"),
        "product_segment": product.product_no,
        "material_segment": "01",
        "seq_segment": over.pop("seq_segment", "01"),
    }
    data: dict[str, Any] = {
        "code": "".join(seg.values()),
        "rule_revision": rule,
        "product": product,
        "material": "WOOD",
        "name_key": f"syn-{uuid.uuid4().hex[:6]}",
        "issued_by": issuer,
        "issued_at": Now(),
        "issue_idempotency_key": uuid.uuid4(),
        "status": "RESERVED",
        "created_by": issuer,
        **seg,
    }
    data.update(over)
    return DieCode.objects.create(**data)


def test_die_code_rule_activation_needs_full_golden_run_by_another_user() -> None:
    maker, approver = _users(2)
    rule = f.die_code_rule(maker)
    with refused("ck_engineering_die_rule_activation"):
        DieCodeRuleRevision.objects.filter(pk=rule.pk).update(
            status="ACTIVE", activated_by=approver, activated_at=Now()
        )
    DieCodeRuleRevision.objects.filter(pk=rule.pk).update(
        golden_total=4, golden_matched=3, golden_checked_at=Now()
    )
    with refused("ck_engineering_die_rule_activation"):
        DieCodeRuleRevision.objects.filter(pk=rule.pk).update(
            status="ACTIVE", activated_by=approver, activated_at=Now()
        )
    DieCodeRuleRevision.objects.filter(pk=rule.pk).update(golden_matched=4)
    with refused("ck_engineering_die_rule_activation"):  # 03.6: no server-side golden source recorded
        DieCodeRuleRevision.objects.filter(pk=rule.pk).update(
            status="ACTIVE", activated_by=approver, activated_at=Now()
        )
    batch, _row = f2.staging("Sheet3")
    with refused("ck_engineering_die_rule_golden_source"):  # a batch without its hash
        DieCodeRuleRevision.objects.filter(pk=rule.pk).update(golden_batch=batch)
    DieCodeRuleRevision.objects.filter(pk=rule.pk).update(golden_batch=batch, golden_source_sha256="e" * 64)
    with refused("ck_engineering_die_rule_activation"):  # the golden file is not the rule's workbook
        DieCodeRuleRevision.objects.filter(pk=rule.pk).update(
            status="ACTIVE", activated_by=approver, activated_at=Now()
        )
    DieCodeRuleRevision.objects.filter(pk=rule.pk).update(
        golden_source_sha256=F("source_workbook_sha256"), golden_skipped=1
    )
    with refused("ck_engineering_die_rule_activation"):  # a skipped formula code blocks activation
        DieCodeRuleRevision.objects.filter(pk=rule.pk).update(
            status="ACTIVE", activated_by=approver, activated_at=Now()
        )
    DieCodeRuleRevision.objects.filter(pk=rule.pk).update(golden_skipped=0)
    with refused("ck_engineering_die_rule_activation"):
        DieCodeRuleRevision.objects.filter(pk=rule.pk).update(
            status="ACTIVE", activated_by=maker, activated_at=Now()
        )
    DieCodeRuleRevision.objects.filter(pk=rule.pk).update(
        status="ACTIVE", activated_by=approver, activated_at=Now()
    )
    with refused("ck_engineering_die_code_rule_revision_frozen"):
        DieCodeRuleRevision.objects.filter(pk=rule.pk).update(prefix_segment="9998")
    with refused("uq_engineering_die_rule_one_active"):
        r2 = f.die_code_rule(maker, golden_total=1, golden_matched=1, golden_checked_at=Now())
        DieCodeRuleRevision.objects.filter(pk=r2.pk).update(**_golden_source())
        DieCodeRuleRevision.objects.filter(pk=r2.pk).update(
            status="ACTIVE", activated_by=approver, activated_at=Now()
        )
    with refused("ck_engineering_die_rule_prefix"):
        f.die_code_rule(maker, prefix_segment="P999")


def test_die_code_is_refused_without_an_active_rule_and_equals_its_segments() -> None:
    maker, approver = _users(2)
    ptype = f2.product_type(f2.free_type_segment())
    prod = f2.product(ptype, "0042")
    draft = f.die_code_rule(maker)
    DieCodeTypeSegment.objects.create(
        rule_revision=draft, product_type=ptype, type_segment="97", created_by=maker
    )
    with refused("RULE_NOT_APPROVED"):
        _sys_code(draft, prod, maker)
    DieCodeTypeSegment.objects.filter(rule_revision=draft).delete()  # DRAFT: segments may still change
    rule = _active_rule(maker, approver, ptype)
    with refused("ck_engineering_die_type_seg_rule_draft"):
        DieCodeTypeSegment.objects.filter(rule_revision=rule).update(type_segment="98")
    with refused("ck_engineering_die_code_type_mapped"):
        _sys_code(rule, prod, approver, type_segment="98")
    with refused("ck_engineering_die_code_product_segment"):
        _sys_code(rule, prod, approver, product_segment="0043", code=f"{f.SYN_PREFIX}9700430101")
    with refused("ck_engineering_die_code_sys_issued"):
        _sys_code(rule, prod, approver, code=f"{f.SYN_PREFIX}9700430102")  # code <> segments
    with refused("ck_engineering_die_code_sys_issued"):
        _sys_code(rule, prod, approver, seq_segment="00")
    with refused("ck_engineering_die_code_sys_issued"):
        _sys_code(rule, prod, approver, material="METAL")  # 01 is wood
    code = _sys_code(rule, prod, approver)
    code.refresh_from_db()
    assert code.code == "99999700420101" and len(code.code) == 14  # leading zeros of 0042 kept (text)
    with refused("uq_engineering_die_code_reuse_key"):  # same (product, name, material) reuses its code
        _sys_code(rule, prod, approver, seq_segment="02", name_key=code.name_key)
    with refused("uq_engineering_die_code_ns_code"):
        _sys_code(rule, prod, approver)
    with refused("uq_engineering_die_code_issue_key"):
        _sys_code(rule, prod, approver, seq_segment="03", issue_idempotency_key=code.issue_idempotency_key)
    with refused("immutable_column"):
        DieCode.objects.filter(pk=code.pk).update(seq_segment="05")
    d = f.die(maker)
    DieCode.objects.filter(pk=code.pk).update(die=d)
    with refused("ck_engineering_die_code_die_set_once"):
        DieCode.objects.filter(pk=code.pk).update(die=f.die(maker))
    with refused("ck_engineering_die_code_lifecycle"):
        DieCode.objects.filter(pk=code.pk).update(status="LEGACY")
    with refused("ck_engineering_die_code_fmt"):
        _sys_code(rule, prod, approver, seq_segment="0A")


def test_cancelled_die_code_comes_back_only_as_the_linked_reissue_row() -> None:
    """DEC-008 amendment 2026-12-08 (REV-0335), migration 0035: a cancelled code is never repeated by a plain
    insert; the explicit re-issue is a RESERVED row of the same code, die and key, with a reason, once."""
    maker, approver = _users(2)
    ptype = f2.product_type(f2.free_type_segment())
    prod = f2.product(ptype, "0043")
    rule = _active_rule(maker, approver, ptype)
    d, other = f.die(maker), f.die(maker)
    old = _sys_code(rule, prod, approver, die=d)
    DieCode.objects.filter(pk=old.pk).update(status="CANCELLED", cancel_reason="synthetic cancel")
    same = {"die": d, "name_key": old.name_key}
    with refused("uq_engineering_die_code_ns_code"):  # never automatic: no link, no re-issue
        _sys_code(rule, prod, approver, **same)
    with refused("ck_engineering_die_code_reissue"):  # the reason is mandatory
        _sys_code(rule, prod, approver, reissue_of=old, **same)
    with refused("ck_engineering_die_code_reissue_of"):  # same die only
        _sys_code(rule, prod, approver, die=other, name_key=old.name_key, reissue_of=old, reissue_reason="r")
    with refused("ck_engineering_die_code_reissue_of"):  # same code only
        _sys_code(rule, prod, approver, seq_segment="02", reissue_of=old, reissue_reason="r", **same)
    new = _sys_code(rule, prod, approver, reissue_of=old, reissue_reason="synthetic reissue", **same)
    assert new.code == old.code and new.pk != old.pk
    with refused("uq_engineering_die_code_ns_code"):  # one live row per code
        _sys_code(rule, prod, approver, name_key="syn-other", die=other)
    with refused("immutable_column"):
        DieCode.objects.filter(pk=new.pk).update(reissue_reason="edited")
    DieCode.objects.filter(pk=new.pk).update(status="CANCELLED", cancel_reason="synthetic cancel 2")
    with refused("reissue_of_id"):  # one re-issue per cancelled row
        _sys_code(rule, prod, approver, reissue_of=old, reissue_reason="again", **same)
    again = _sys_code(rule, prod, approver, reissue_of=new, reissue_reason="from the latest", **same)
    assert again.code == old.code
    with refused("terminal"):
        DieCode.objects.filter(pk=old.pk).update(status="RESERVED")


def test_legacy_codes_keep_their_exception_and_are_never_corrected() -> None:
    (u,) = _users(1)
    batch, row = f2.staging("SyntheticTracker")
    legacy = DieCode.objects.create(
        code="99990012340199",
        provenance_kind="LEG",
        import_batch=batch,
        staging_row=row,
        status="LEGACY",
        legacy_exception=True,
        legacy_exception_reason="TYPE_SEGMENT_00",
        source_raw_value="99990012340199",
        created_by=u,
    )
    with refused("immutable_column"):
        DieCode.objects.filter(pk=legacy.pk).update(code="99990112340199")
    with refused("ck_engineering_die_code_legacy_exception"):
        DieCode.objects.create(
            code="99990012340198",
            provenance_kind="LEG",
            import_batch=batch,
            staging_row=row,
            status="LEGACY",
            legacy_exception=True,
            created_by=u,
        )  # an exception always names its reason
    with refused("ck_engineering_die_code_legacy_status"):
        DieCode.objects.create(
            code="99990012340197",
            provenance_kind="LEG",
            import_batch=batch,
            staging_row=row,
            status="RESERVED",
            created_by=u,
        )


def _tracker(u: User, **over: Any) -> DieTrackerEntry:
    batch, row = f2.staging("SyntheticTracker")
    data: dict[str, Any] = {
        "provenance_kind": "LEG",
        "import_batch": batch,
        "staging_row": row,
        "source_kind": "SUPPLY_LOG",
        "die_code": "99999700420101",
        "die_code_raw": "99999700420101",
        "code_validation": "VALID",
        "die_name_raw": f"تیغه ساختگی {SYN}",
        "created_by": u,
    }
    data.update(over)
    return DieTrackerEntry.objects.create(**data)


def test_tracker_rows_are_read_only_legacy_and_malformed_codes_stay_raw_text() -> None:
    (u,) = _users(1)
    e = _tracker(u)
    bad = _tracker(u, die_code=None, die_code_raw="١٢٣-45", code_validation="NOT_DIGITS")
    assert bad.die_code is None and bad.die_code_raw == "١٢٣-45"
    with refused("ck_engineering_tracker_code_validation"):
        _tracker(u, die_code="99999700420101", die_code_raw="9999970042010", code_validation="WRONG_LENGTH")
    with refused("ck_engineering_tracker_is_legacy"):
        _tracker(u, provenance_kind="IMP")
    with refused("ck_engineering_die_tracker_entry_frozen"):  # DEC-007: Excel stays the evidence
        DieTrackerEntry.objects.filter(pk=e.pk).update(supplier_raw="changed")
    DieTrackerEntry.objects.filter(pk=e.pk).update(is_duplicate_code=True)
    with refused("uq_engineering_tracker_staging_row"):
        _tracker(u, import_batch=e.import_batch, staging_row=e.staging_row)


def test_tracker_link_suggested_confirmed_one_confirmed_per_row() -> None:
    u, v = _users(2)
    e = _tracker(u)
    d1, d2 = f.die(u), f.die(u)
    l1 = DieTrackerLink.objects.create(tracker_entry=e, die=d1, basis="CODE_EXACT", suggested_by_system=True)
    l2 = DieTrackerLink.objects.create(
        tracker_entry=e, die=d2, basis="NAME_PRODUCT", suggested_by_system=True
    )
    DieTrackerLink.objects.filter(pk=l1.pk).update(status="CONFIRMED", decided_by=v, decided_at=Now())
    with refused("uq_engineering_tracker_link_one"):
        DieTrackerLink.objects.filter(pk=l2.pk).update(status="CONFIRMED", decided_by=v, decided_at=Now())
    with refused("uq_engineering_tracker_link_live_pair"):
        DieTrackerLink.objects.create(tracker_entry=e, die=d1, basis="MANUAL", created_by=u)
    with refused("ck_engineering_die_tracker_link_lifecycle"):
        DieTrackerLink.objects.filter(pk=l1.pk).update(status="SUGGESTED")


# -------------------------------------------------------------------------------- revisions (ENG-03)
def test_revision_maker_checker_frozen_content_and_current_revision() -> None:
    maker, approver = _users(2)
    d = f.die(maker)
    art = f.dxf_artifact(maker, purpose="DIE")
    with refused("ck_engineering_die_revision_dxf_purpose"):
        f.die_revision(d, maker, f.dxf_artifact(maker, purpose="PATTERN"))
    rev = f.die_revision(d, maker, art, length_mm=Decimal("120.500"))
    with refused("ck_engineering_die_current_revision_approved"):
        Die.objects.filter(pk=d.pk).update(current_revision=rev)
    with refused("ck_engineering_die_revision_decided_by_other"):
        f.approve_revision(DieRevision, rev, maker, maker)
    rev = f.approve_revision(DieRevision, rev, maker, approver)
    with refused("ck_engineering_die_revision_frozen"):
        DieRevision.objects.filter(pk=rev.pk).update(length_mm=Decimal("121"))
    Die.objects.filter(pk=d.pk).update(current_revision=rev, status="ACTIVE")
    rev2 = f.die_revision(d, maker, art, revision_no=2, parent_revision=rev, change_reason="اصلاح ساختگی")
    DieRevision.objects.filter(pk=rev2.pk).update(status="SUBMITTED", submitted_by=maker, submitted_at=Now())
    with refused("uq_engineering_die_revision_one_approved"):
        DieRevision.objects.filter(pk=rev2.pk).update(
            status="APPROVED", decided_by=approver, decided_at=Now()
        )
    with transaction.atomic():
        DieRevision.objects.filter(pk=rev.pk).update(status="SUPERSEDED")
        DieRevision.objects.filter(pk=rev2.pk).update(
            status="APPROVED", decided_by=approver, decided_at=Now()
        )
        Die.objects.filter(pk=d.pk).update(current_revision=rev2)
    with refused("ck_engineering_die_revision_lifecycle"):
        f.die_revision(d, maker, art, revision_no=3, status="APPROVED")
    with refused("append-only"):
        _raw_delete("engineering_die_revision", rev.pk)
    with refused("ck_engineering_die_revision_submit_has_dxf"):
        r4 = f.die_revision(
            d, maker, None, revision_no=4, parent_revision=rev2, change_reason="بدون فایل ساختگی"
        )
        DieRevision.objects.filter(pk=r4.pk).update(
            status="SUBMITTED", submitted_by=maker, submitted_at=Now()
        )


# ---------------------------------------------------------------------------------- cliche (DEC-009)
def test_cliche_duplicates_are_kept_as_disputed_variants_and_only_active_codes_are_unique() -> None:
    u, v = _users(2)
    batch, row = f2.staging("SyntheticCliche")
    _b2, row2 = f2.staging("SyntheticCliche")
    common = {
        "provenance_kind": "IMP",
        "import_batch": batch,
        "cliche_code": "SYN-DUP-1",
        "status": "DISPUTED",
    }
    c1 = f.cliche(u, staging_row=row, **common)
    c2 = f.cliche(u, staging_row=row2, **common)
    k = ClicheConflict.objects.create(cliche_code="SYN-DUP-1", kind="DUPLICATE_CODE", import_batch=batch)
    ClicheConflictVariant.objects.create(conflict=k, cliche=c1)
    ClicheConflictVariant.objects.create(conflict=k, cliche=c2)
    with refused("uq_engineering_cliche_conflict_open"):
        ClicheConflict.objects.create(cliche_code="SYN-DUP-1", kind="DUPLICATE_CODE", import_batch=batch)
    with refused("ck_engineering_cliche_variant_disputed"):
        ClicheConflictVariant.objects.create(conflict=k, cliche=f.cliche(u, cliche_code="SYN-DUP-1"))
    with refused("ck_engineering_cliche_variant_same_code"):
        ClicheConflictVariant.objects.create(
            conflict=k, cliche=f.cliche(u, cliche_code="SYN-OTHER", status="DRAFT")
        )
    with refused("append-only"):
        ClicheConflictVariant.objects.filter(conflict=k).update(cliche=c2)
    # resolution: a distinct code for one variant (only while DISPUTED), then one ACTIVE per code
    Cliche.objects.filter(pk=c2.pk).update(cliche_code="SYN-DUP-1B")
    with refused("ck_engineering_cliche_conflict_closed"):
        ClicheConflict.objects.filter(pk=k.pk).update(
            status="RESOLVED", resolution="KEEP_AS_SEPARATE", resolution_note="کد جدا شد", resolved_at=Now()
        )
    manual = ClicheConflict.objects.create(
        cliche_code="SYN-MAN-1", kind="DUPLICATE_CODE", raised_by_system=False, created_by=u
    )
    with refused("ck_engineering_cliche_conflict_resolver_not_raiser"):
        ClicheConflict.objects.filter(pk=manual.pk).update(
            status="DISMISSED", resolution_note="تکراری نیست", resolved_by=u, resolved_at=Now()
        )
    ClicheConflict.objects.filter(pk=k.pk).update(
        status="RESOLVED",
        resolution="KEEP_AS_SEPARATE",
        resolution_note="کد جدا شد",
        resolved_by=v,
        resolved_at=Now(),
    )
    rev1 = f.approve_revision(ClicheRevision, f.cliche_revision(c1, u), u, v)
    Cliche.objects.filter(pk=c1.pk).update(status="ACTIVE", current_revision=rev1)
    d = f.cliche(u, cliche_code="SYN-DUP-1")
    rev_d = f.approve_revision(ClicheRevision, f.cliche_revision(d, u), u, v)
    with refused("uq_engineering_cliche_active_code"):
        Cliche.objects.filter(pk=d.pk).update(status="ACTIVE", current_revision=rev_d)
    with refused("ck_engineering_cliche_code_frozen"):
        Cliche.objects.filter(pk=c1.pk).update(cliche_code="SYN-DUP-9")


def test_cliche_source_dimensions_in_cm_are_normalised_to_mm() -> None:
    (u,) = _users(1)
    c = f.cliche(
        u,
        source_dim_unit="CM",
        source_length=Decimal("12.5"),
        source_width=Decimal("3"),
        length_mm=Decimal("125"),
        width_mm=Decimal("30"),
    )
    assert (c.length_mm, c.width_mm) == (Decimal("125"), Decimal("30"))
    with refused("ck_engineering_cliche_mm_from_source"):
        f.cliche(
            u,
            source_dim_unit="CM",
            source_length=Decimal("12.5"),
            source_width=Decimal("3"),
            length_mm=Decimal("12.5"),
            width_mm=Decimal("3"),
        )  # never assume mm
    with refused("ck_engineering_cliche_mm_from_source"):
        f.cliche(u, source_dim_unit="CM", source_length=Decimal("12.5"), source_width=Decimal("3"))


def test_disputed_cliche_is_unusable_and_customer_artwork_is_a_commercial_record() -> None:
    eng, enga, cm = _users(3)
    c = f.cliche(eng, status="DRAFT")
    rev = f.approve_revision(ClicheRevision, f.cliche_revision(c, eng), eng, enga)
    with refused("ck_commercial_artwork_revision_pending"):
        ClicheArtworkApproval.objects.create(
            cliche_revision=rev, decision="APPROVED", decided_by=cm, decided_at=Now()
        )
    ClicheRevision.objects.filter(pk=rev.pk).update(customer_approval="PENDING")
    with refused("ck_engineering_cliche_revision_artwork_recorded"):
        ClicheRevision.objects.filter(pk=rev.pk).update(customer_approval="APPROVED")
    with refused("ck_commercial_artwork_decider_not_engineering_approver"):
        ClicheArtworkApproval.objects.create(
            cliche_revision=rev, decision="APPROVED", decided_by=enga, decided_at=Now()
        )
    with refused("ck_commercial_artwork_reason"):
        ClicheArtworkApproval.objects.create(
            cliche_revision=rev, decision="REJECTED", decided_by=cm, decided_at=Now()
        )
    ClicheArtworkApproval.objects.create(
        cliche_revision=rev, decision="APPROVED", decided_by=cm, decided_at=Now()
    )
    ClicheRevision.objects.filter(pk=rev.pk).update(customer_approval="APPROVED")
    Cliche.objects.filter(pk=c.pk).update(status="ACTIVE", current_revision=rev)
    # the fabrication guard: an approved artwork is required, a disputed cliche is refused
    common = {
        "tool_kind": "CLICHE",
        "tool_id": c.pk,
        "cliche": c,
        "cliche_revision": rev,
        "quantity": 1,
        "created_by": eng,
    }
    ToolFabricationRequest.objects.create(
        need_type="NEW", request_no="SYN-FR-C1", create_idempotency_key=uuid.uuid4(), **common
    )
    bb, rr = f2.staging("SyntheticCliche")
    disp = f.cliche(eng, provenance_kind="IMP", import_batch=bb, staging_row=rr, status="DISPUTED")
    drev = f.approve_revision(ClicheRevision, f.cliche_revision(disp, eng), eng, enga)
    with refused("ck_engineering_fab_request_cliche_not_disputed"):
        ToolFabricationRequest.objects.create(
            need_type="NEW",
            request_no="SYN-FR-C2",
            create_idempotency_key=uuid.uuid4(),
            **{**common, "tool_id": disp.pk, "cliche": disp, "cliche_revision": drev},
        )
    *_, srev = f2.styled()
    pkg = TechnicalPackage.objects.create(
        package_no="SYN-PKG-C", style_revision=srev, revision_no=1, created_by=eng
    )
    with refused("ck_engineering_package_item_cliche_not_disputed"):
        PackageItem.objects.create(
            package=pkg, item_kind="CLICHE_REVISION", cliche_revision=drev, created_by=eng
        )


# ------------------------------------------------------------------------------- skiving (DEC-065 OPEN)
def test_skiving_revision_needs_a_region_and_regions_change_only_while_draft() -> None:
    maker, approver = _users(2)
    *_, srev = f2.styled()
    plan = f.skiving_plan(srev, maker)
    rev = f.skiving_revision(plan, maker)
    with refused("ck_engineering_skiving_revision_has_region"):
        SkivingRevision.objects.filter(pk=rev.pk).update(
            status="SUBMITTED", submitted_by=maker, submitted_at=Now()
        )
    region = SkivingRegion.objects.create(
        revision=rev,
        seq=1,
        region_label="لبه ساختگی",
        edge_ref="E1",
        skiving_kind="syn",
        width_mm=Decimal("8"),
        target_f_label=None,  # DEC-065 OPEN: neither value is invented
        target_thickness_mm=None,
        created_by=maker,
    )
    with refused("ck_engineering_skiving_region_width_pos"):
        SkivingRegion.objects.create(
            revision=rev,
            seq=2,
            region_label="x",
            edge_ref="E2",
            skiving_kind="syn",
            width_mm=0,
            created_by=maker,
        )
    f.approve_revision(SkivingRevision, rev, maker, approver)
    with refused("ck_engineering_skiving_region_draft_only"):
        SkivingRegion.objects.filter(pk=region.pk).update(width_mm=Decimal("9"))
    with refused("ck_engineering_skiving_region_draft_only"):
        _raw_delete("engineering_skiving_region", region.pk)


# ------------------------------------------------------------------------- package (DEC-063) and ECR
def test_package_release_is_refused_in_phase03_and_placeholders_name_phase04() -> None:
    eng, enga = _users(2)
    *_, srev = f2.styled()
    pkg = TechnicalPackage.objects.create(
        package_no="SYN-PKG-1", style_revision=srev, revision_no=1, created_by=eng
    )
    PackageItem.objects.create(
        package=pkg, item_kind="BOM", availability="NOT_AVAILABLE_IN_PHASE_03", created_by=eng
    )
    with refused("ck_engineering_package_item_ref_by_kind"):  # OPC is PHASE_04: never a fake reference
        PackageItem.objects.create(package=pkg, item_kind="OPC", availability="REFERENCED", created_by=eng)
    TechnicalPackage.objects.filter(pk=pkg.pk).update(status="UNDER_REVIEW", submitted_at=Now())
    with refused("ck_engineering_package_item_draft_only"):
        PackageItem.objects.create(
            package=pkg, item_kind="QUALITY_SPEC", availability="NOT_AVAILABLE_IN_PHASE_03", created_by=eng
        )
    with refused("ck_engineering_package_decided_by_other"):
        TechnicalPackage.objects.filter(pk=pkg.pk).update(status="APPROVED", decided_by=eng, decided_at=Now())
    TechnicalPackage.objects.filter(pk=pkg.pk).update(status="APPROVED", decided_by=enga, decided_at=Now())
    with refused("RULE_NOT_APPROVED"):
        TechnicalPackage.objects.filter(pk=pkg.pk).update(
            status="RELEASED", released_by=enga, released_at=Now()
        )


def test_change_request_one_open_per_target_and_another_decider() -> None:
    eng, enga = _users(2)
    target = uuid.uuid4()
    ecr = EngineeringChangeRequest.objects.create(
        change_no="SYN-ECR-1",
        target_kind="DIE_REVISION",
        target_id=target,
        reason="دلیل ساختگی",
        created_by=eng,
    )
    with refused("uq_engineering_ecr_one_open_per_target"):
        EngineeringChangeRequest.objects.create(
            change_no="SYN-ECR-2",
            target_kind="DIE_REVISION",
            target_id=target,
            reason="دلیل ساختگی",
            created_by=eng,
        )
    EngineeringChangeRequest.objects.filter(pk=ecr.pk).update(status="SUBMITTED", submitted_at=Now())
    with refused("ck_engineering_change_request_frozen"):
        EngineeringChangeRequest.objects.filter(pk=ecr.pk).update(reason="دلیل دیگر ساختگی")
    with refused("ck_engineering_ecr_decided_by_other"):
        EngineeringChangeRequest.objects.filter(pk=ecr.pk).update(
            status="APPROVED", decided_by=eng, decided_at=Now()
        )
    EngineeringChangeRequest.objects.filter(pk=ecr.pk).update(
        status="APPROVED", decided_by=enga, decided_at=Now()
    )


# ------------------------------------------------------------------------- fabrication (SUP-01..05)
def _approved_request(eng: User, enga: User, quantity: int = 2) -> tuple[Die, ToolFabricationRequest]:
    """NEED_DRAFT -> NEED_APPROVED (another user) -> IN_SUPPLY (accepted by Supply)."""
    d, rev = f.approved_die(eng, enga)
    req = ToolFabricationRequest.objects.create(
        need_type="NEW",
        tool_kind="DIE",
        tool_id=d.pk,
        die=d,
        die_revision=rev,
        request_no=f"SYN-FR-{uuid.uuid4().hex[:6]}",
        quantity=quantity,
        create_idempotency_key=uuid.uuid4(),
        created_by=eng,
    )
    ToolFabricationRequest.objects.filter(pk=req.pk).update(
        status="NEED_APPROVED", approved_by=enga, approved_at=Now()
    )
    ToolFabricationRequest.objects.filter(pk=req.pk).update(
        status="IN_SUPPLY", accepted_by=user(), accepted_at=Now()
    )
    req.refresh_from_db()
    return d, req


def test_fabrication_request_names_an_approved_revision_and_is_decided_by_another_user() -> None:
    eng, enga = _users(2)
    d = f.die(eng)
    draft = f.die_revision(d, eng, f.dxf_artifact(eng, purpose="DIE"))
    with refused("ck_engineering_fab_request_revision_approved"):
        ToolFabricationRequest.objects.create(
            need_type="NEW",
            tool_kind="DIE",
            tool_id=d.pk,
            die=d,
            die_revision=draft,
            request_no="SYN-FR-X",
            quantity=1,
            create_idempotency_key=uuid.uuid4(),
            created_by=eng,
        )
    d2, rev2 = f.approved_die(eng, enga)
    with refused("ck_engineering_fab_request_tool_ref"):  # tool_id is the typed FK of its kind
        ToolFabricationRequest.objects.create(
            need_type="NEW",
            tool_kind="DIE",
            tool_id=uuid.uuid4(),
            die=d2,
            die_revision=rev2,
            request_no="SYN-FR-Y",
            quantity=1,
            create_idempotency_key=uuid.uuid4(),
            created_by=eng,
        )
    key = uuid.uuid4()
    req = ToolFabricationRequest.objects.create(
        need_type="NEW",
        tool_kind="DIE",
        tool_id=d2.pk,
        die=d2,
        die_revision=rev2,
        request_no="SYN-FR-Z",
        quantity=1,
        create_idempotency_key=key,
        created_by=eng,
    )
    with refused("uq_engineering_fab_request_key"):
        ToolFabricationRequest.objects.create(
            need_type="NEW",
            tool_kind="DIE",
            tool_id=d2.pk,
            die=d2,
            die_revision=rev2,
            request_no="SYN-FR-Z2",
            quantity=1,
            create_idempotency_key=key,
            created_by=eng,
        )
    with refused("uq_engineering_fab_request_one_open"):
        ToolFabricationRequest.objects.create(
            need_type="NEW",
            tool_kind="DIE",
            tool_id=d2.pk,
            die=d2,
            die_revision=rev2,
            request_no="SYN-FR-Z3",
            quantity=1,
            create_idempotency_key=uuid.uuid4(),
            created_by=eng,
        )
    with refused("ck_engineering_fab_request_approved_by_other"):
        ToolFabricationRequest.objects.filter(pk=req.pk).update(
            status="NEED_APPROVED", approved_by=eng, approved_at=Now()
        )
    with refused("ck_supply_follow_up_request_open"):
        FabricationFollowUp.objects.create(fabrication_request=req, kind="ACCEPTED", recorded_by=enga)


def test_supply_promises_are_numbered_without_gaps_and_append_only() -> None:
    eng, enga, sup = _users(3)
    _d, req = _approved_request(eng, enga)
    FabricationFollowUp.objects.create(fabrication_request=req, kind="ACCEPTED", recorded_by=sup)
    p1 = SupplierPromise.objects.create(
        fabrication_request=req, seq=1, promised_date="2026-12-20", recorded_by=sup
    )
    with refused("ck_supply_promise_contiguous"):
        SupplierPromise.objects.create(
            fabrication_request=req, seq=3, promised_date="2026-12-25", recorded_by=sup
        )
    SupplierPromise.objects.create(
        fabrication_request=req, seq=2, promised_date="2026-12-25", recorded_by=sup
    )
    with refused("append-only"):
        SupplierPromise.objects.filter(pk=p1.pk).update(promised_date="2026-12-30")
    with refused("ck_supply_follow_up_note"):
        FabricationFollowUp.objects.create(fabrication_request=req, kind="FOLLOW_UP", recorded_by=sup)


# ---------------------------------------------------------------------------------- toolroom (DEC-064)
def _receive(
    req: ToolFabricationRequest, d: Die, keeper: User, loc: Any, n: int, quarantined: int = 0
) -> list[ToolInstance]:
    rec = ToolReceipt.objects.create(
        tool_kind="DIE",
        tool_id=d.pk,
        die=d,
        fabrication_request=req,
        received_quantity=n,
        quarantined_quantity=quarantined,
        location=loc,
        idempotency_key=uuid.uuid4(),
        received_by=keeper,
    )
    out = []
    for i in range(n):
        cond = "QUARANTINED" if i < quarantined else "AVAILABLE"
        inst = ToolInstance.objects.create(
            tool_kind="DIE",
            tool_id=d.pk,
            die=d,
            receipt=rec,
            received_condition=cond,
            condition=cond,
            location=loc,
            created_by=keeper,
        )
        mv = ToolMovement.objects.create(
            instance=inst,
            seq=1,
            movement_kind="RECEIVE",
            to_condition=cond,
            to_location=loc,
            idempotency_key=uuid.uuid4(),
            recorded_by=keeper,
        )
        ToolInstance.objects.filter(pk=inst.pk).update(last_movement=mv)
        inst.refresh_from_db()
        out.append(inst)
    return out


def _in_fabrication(eng: User, enga: User, quantity: int = 2) -> tuple[Die, ToolFabricationRequest]:
    d, req = _approved_request(eng, enga, quantity)
    ToolFabricationRequest.objects.filter(pk=req.pk).update(status="IN_FABRICATION")
    req.refresh_from_db()
    return d, req


def test_receipt_has_exactly_its_copies_and_never_exceeds_the_request() -> None:
    eng, enga, trk = _users(3)
    d, req = _in_fabrication(eng, enga, quantity=2)
    loc = f.location()
    with transaction.atomic():
        copies = _receive(req, d, trk, loc, 1, quarantined=1)
        _immediate()
    assert copies[0].condition == "QUARANTINED"
    with refused("ck_toolroom_receipt_instances_match"):  # deferred: a receipt without its copies
        ToolReceipt.objects.create(
            tool_kind="DIE",
            tool_id=d.pk,
            die=d,
            fabrication_request=req,
            received_quantity=1,
            location=loc,
            idempotency_key=uuid.uuid4(),
            received_by=trk,
        )
    with refused("ck_toolroom_receipt_within_request"):
        _receive(req, d, trk, loc, 2)
    with refused("uq_toolroom_receipt_key"):
        ToolReceipt.objects.create(
            tool_kind="DIE",
            tool_id=d.pk,
            die=d,
            fabrication_request=req,
            received_quantity=1,
            location=loc,
            idempotency_key=ToolReceipt.objects.get().idempotency_key,
            received_by=trk,
        )
    d2 = f.die(eng)
    with refused("ck_toolroom_receipt_tool_of_request"):
        ToolReceipt.objects.create(
            tool_kind="DIE",
            tool_id=d2.pk,
            die=d2,
            fabrication_request=req,
            received_quantity=1,
            location=loc,
            idempotency_key=uuid.uuid4(),
            received_by=trk,
        )
    with refused("append-only"):
        ToolReceipt.objects.filter(fabrication_request=req).update(note="x")
    with refused("ck_engineering_fab_request_counts_monotonic"):
        ToolFabricationRequest.objects.filter(pk=req.pk).update(quarantined_quantity=1)
        ToolFabricationRequest.objects.filter(pk=req.pk).update(quarantined_quantity=0)


def test_copy_moves_only_with_a_movement_and_missing_returns_only_by_inspection() -> None:
    eng, enga, trk = _users(3)
    d, req = _in_fabrication(eng, enga, quantity=1)
    loc, loc2 = f.location(), f.location()
    with transaction.atomic():
        (inst,) = _receive(req, d, trk, loc, 1)
        _immediate()
    with refused("ck_toolroom_instance_change_has_movement"):
        ToolInstance.objects.filter(pk=inst.pk).update(location=loc2)
    with refused("ck_toolroom_movement_from_current"):
        ToolMovement.objects.create(
            instance=inst,
            seq=2,
            movement_kind="MOVE",
            from_condition="AVAILABLE",
            from_location=loc2,
            to_condition="AVAILABLE",
            to_location=loc,
            idempotency_key=uuid.uuid4(),
            recorded_by=trk,
        )
    with refused("ck_toolroom_movement_contiguous"):
        ToolMovement.objects.create(
            instance=inst,
            seq=3,
            movement_kind="MOVE",
            from_condition="AVAILABLE",
            from_location=loc,
            to_condition="AVAILABLE",
            to_location=loc2,
            idempotency_key=uuid.uuid4(),
            recorded_by=trk,
        )
    lost = ToolMovement.objects.create(
        instance=inst,
        seq=2,
        movement_kind="CONDITION",
        from_condition="AVAILABLE",
        from_location=loc,
        to_condition="MISSING",
        to_location=None,
        reason="پیدا نشد (ساختگی)",
        idempotency_key=uuid.uuid4(),
        recorded_by=trk,
    )
    ToolInstance.objects.filter(pk=inst.pk).update(condition="MISSING", location=None, last_movement=lost)
    found = ToolMovement.objects.create(
        instance=inst,
        seq=3,
        movement_kind="CONDITION",
        from_condition="MISSING",
        from_location=None,
        to_condition="AVAILABLE",
        to_location=loc,
        reason="پیدا شد (ساختگی)",
        idempotency_key=uuid.uuid4(),
        recorded_by=trk,
    )
    with refused(
        "ck_toolroom_instance_inspection_required"
    ):  # DIE-05: MISSING -> AVAILABLE by inspection only
        ToolInstance.objects.filter(pk=inst.pk).update(
            condition="AVAILABLE", location=loc, last_movement=found
        )
    insp = ToolInspection.objects.create(
        instance=inst,
        result_condition="AVAILABLE",
        location=loc,
        reason="بازرسی ساختگی",
        idempotency_key=uuid.uuid4(),
        inspected_by=trk,
    )
    with refused("ck_toolroom_movement_inspection_matches"):
        ToolMovement.objects.create(
            instance=inst,
            seq=4,
            movement_kind="INSPECTION",
            inspection=insp,
            from_condition="MISSING",
            to_condition="AVAILABLE",
            to_location=loc2,
            reason="بازرسی ساختگی",
            idempotency_key=uuid.uuid4(),
            recorded_by=trk,
        )
    ok = ToolMovement.objects.create(
        instance=inst,
        seq=4,
        movement_kind="INSPECTION",
        inspection=insp,
        from_condition="MISSING",
        to_condition="AVAILABLE",
        to_location=loc,
        reason="بازرسی ساختگی",
        idempotency_key=uuid.uuid4(),
        recorded_by=trk,
    )
    ToolInstance.objects.filter(pk=inst.pk).update(condition="AVAILABLE", location=loc, last_movement=ok)
    with refused("ck_toolroom_instance_one_place"):  # ISSUED needs a serial and no shelf
        bad = ToolMovement.objects.create(
            instance=inst,
            seq=5,
            movement_kind="CONDITION",
            from_condition="AVAILABLE",
            from_location=loc,
            to_condition="ISSUED",
            to_location=loc,
            reason="بدون سریال (ساختگی)",
            idempotency_key=uuid.uuid4(),
            recorded_by=trk,
        )
        ToolInstance.objects.filter(pk=inst.pk).update(condition="ISSUED", last_movement=bad)
    with refused("uq_toolroom_movement_key"):
        ToolMovement.objects.create(
            instance=inst,
            seq=5,
            movement_kind="MOVE",
            from_condition="AVAILABLE",
            from_location=loc,
            to_condition="AVAILABLE",
            to_location=loc2,
            idempotency_key=ok.idempotency_key,
            recorded_by=trk,
        )
    with refused("append-only"):
        _raw_delete("toolroom_tool_movement", ok.pk)
    with refused("append-only"):
        _raw_delete("toolroom_tool_instance", inst.pk)


def test_location_projection_counts_add_up_and_one_row_per_tool() -> None:
    (u,) = _users(1)
    d = f.die(u)
    p = ToolLocationProjection.objects.create(
        tool_kind="DIE", tool_id=d.pk, copies_total=2, copies_available=1, copies_issued=1, as_of=Now()
    )
    with refused("ck_engineering_tool_projection_counts"):
        ToolLocationProjection.objects.filter(pk=p.pk).update(copies_missing=1)
    with refused("uq_engineering_tool_projection_tool"):
        ToolLocationProjection.objects.create(tool_kind="DIE", tool_id=d.pk, copies_total=0, as_of=Now())
