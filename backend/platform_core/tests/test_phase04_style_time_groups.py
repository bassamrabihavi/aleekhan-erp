"""DEC-011 signed time-study method sheet item 6 (control/decisions/DECISION_LOG.md 2026-12-24 11:33 UTC):
"a time may be reused for other styles in groups approved by engineering" (REV-1115; migration 0064, matrix
v6.4, ``engineering/time_groups.py``).

* a style time group is drafted by engineering_officer and approved by engineering_approver (fresh MFA,
  maker != approver: permission, engine and DB CHECK); every change writes audit + outbox;
* a published standard of one style stands for the same operation code of another style only inside an
  APPROVED group and only when no re-study cause of item 8 differs (machine / tool, method, number of
  people, part shape); a material difference alone does not block it;
* the resolution (engine + HTTP) marks the value as reused with the group and the source style revision;
  PHASE_05 schedules it and makes it FIRM only when the source is MEASURED and not flagged (an ESTIMATE
  source never);
* 0064 is reversible (matrix v6.3 and the 0063 schema come back; forward again restores v6.4) and refuses to
  roll back over existing groups.

Every value is SYNTHETIC."""

from __future__ import annotations

import itertools
import uuid
from functools import partial
from importlib import import_module
from types import MappingProxyType
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase03_factories as f3
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools.phase02_engine import Who, chain, holder
from platform_core.engine import rules
from platform_core.engineering import bom, opc, time_groups, time_standards, time_study
from platform_core.engineering.bom_models import BomNode, BomRevision
from platform_core.engineering.opc_models import OpcRevision, OperationTemplate
from platform_core.engineering.time_models import (
    StyleTimeGroup,
    StyleTimeGroupMember,
    TimeStandard,
    TimeStudy,
)
from platform_core.identity.models import Permission, Role, RolePermission
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.product_identity.models import StyleRevision
from platform_core.tests.test_phase04_dec011 import THREE, _draft, _published
from platform_core.tests.test_phase04_dec011 import p5 as p5  # pytest fixture
from platform_core.tests.test_phase04_engine_services import (
    _approve_opc,
    _fresh,
    _line_kw,
    _rec,
    refused,
)
from platform_core.tests.test_phase04_engine_services import ppl as ppl  # pytest fixture
from platform_core.tests.test_phase04_migrations import _applied, _leaf, _migrate, _snapshot
from platform_core.tests.test_phase04_migrations import phase04_tx as phase04_tx  # pytest fixture

pytestmark = pytest.mark.django_db
APP = "platform_core"
V64 = import_module("platform_core.migrations.0064_dec011_style_time_groups")
HEAD = (APP, "1015_phase10_deputy_apart")  # PHASE_10 (temporary numbers) on top of 0064
BEFORE = (APP, "0063_dec011_time_method")
_N = itertools.count(100)
LABEL = "زمان استاندارد گروه"


# ---------------------------------------------------------------------------------------------- helpers
def _template(user: Any, code: str | None = None) -> OperationTemplate:
    """A synthetic template (its code is the stable operation key; ``SYN-`` is outside the real ranges)."""
    return OperationTemplate.objects.create(
        revision_no=1,
        operation_code=code or f"SYN-{next(_N):03d}",
        family="BAG",
        title_fa="الگوی ساختگی",
        op_kind="MANUAL",
        provenance_tag="PROPOSED",
        created_by=user,
    )


def _part(ppl: dict[str, Who], sr: Any, *, pattern: Any | None) -> BomNode:
    """A DRAFT BOM of ``sr`` with one PART (pattern DXF = the part shape) and one line of a NEW material each
    time (so two styles always differ in material)."""
    area = f4.uom("AREA")
    r = bom.create_bom_revision(ppl["engo"].caller, style_revision_id=sr.pk)
    root = BomNode.objects.get(bom_revision=r, parent_node__isnull=True)
    r = _fresh(BomRevision, r)
    part = bom.add_node(
        ppl["engo"].caller,
        r.pk,
        expected_version=r.row_version,
        parent_node_id=root.pk,
        node_kind="PART",
        name_fa="قطعه ساختگی",
        qty_per_parent="2",
        qty_uom=area.code,
        cut_qty_per_unit=2,
        **({"pattern_dxf_artifact_id": pattern.pk} if pattern is not None else {}),
    )
    r = _fresh(BomRevision, r)
    bom.add_line(
        ppl["engo"].caller,
        r.pk,
        expected_version=r.row_version,
        node_id=part.pk,
        role_code="EXTRA_LEATHER",
        **_line_kw(f4.material(area), area),
    )
    return part


def _route(
    ppl: dict[str, Who],
    sr: Any,
    tpl: OperationTemplate | None,
    *,
    node: BomNode | None,
    kind: str = "MANUAL",
    persons: tuple[int, int] = (1, 2),
    resource_class: Any | None = None,
) -> tuple[OpcRevision, Any]:
    r = opc.create_opc_revision(ppl["engo"].caller, style_revision_id=sr.pk)
    op = opc.add_operation(
        ppl["engo"].caller,
        r.pk,
        expected_version=r.row_version,
        seq_label="10",
        title_fa="عملیات ساختگی",
        op_kind=kind,
        min_persons=persons[0],
        max_persons=persons[1],
        bom_node_id=node.pk if node is not None else None,
        template_id=tpl.pk if tpl is not None else None,
    )
    if resource_class is not None:
        r = _fresh(OpcRevision, r)
        opc.add_resource_requirement(
            ppl["engo"].caller,
            r.pk,
            expected_version=r.row_version,
            operation_id=op.pk,
            resource_class_id=resource_class.pk,
        )
    return _fresh(OpcRevision, r), op


def _source(
    ppl: dict[str, Who],
    tpl: OperationTemplate,
    pattern: Any,
    *,
    basis: str = "MEASURED",
    on: tuple[Any, Any] | None = None,
    **route: Any,
) -> tuple[Any, Any, Any, TimeStandard]:
    """Style A: an approved route whose operation has a PUBLISHED standard (3 operators, DEC-011); ``on`` =
    an existing (style, style revision) instead of a fresh chain."""
    style, sr = on if on is not None else chain()
    r, op = _route(ppl, sr, tpl, node=_part(ppl, sr, pattern=pattern), **route)
    st = time_study.create_study(
        ppl["engo"].caller,
        opc_operation_id=op.pk,
        purpose="مطالعه ساختگی",
        observation_type="REPETITIVE_UNIT",
        observer_ids=[ppl["tso"].user.pk],
    )
    st = time_study.start_study(ppl["engo"].caller, st.pk, expected_version=st.row_version)
    for i, (sec, no) in enumerate(THREE):
        _rec(ppl["tso"], st, minutes=i, person_active_seconds=[sec], operator_no=no)
    st = time_study.close_study(ppl["engo"].caller, st.pk, expected_version=_fresh(TimeStudy, st).row_version)
    _approve_opc(ppl, r)
    std = _published(ppl, _draft(ppl, st, basis=basis))
    return style, sr, op, std


def _group(ppl: dict[str, Who], styles: list[Any], *, approve: bool = True, code: str | None = None) -> Any:
    g = time_groups.create_group(
        ppl["engo"].caller,
        group_code=code or f"SYN-G{next(_N)}",
        name_fa="گروه ساختگی",
        style_ids=[s.pk for s in styles],
    )
    g = time_groups.submit_group(ppl["engo"].caller, g.pk, expected_version=g.row_version)
    if approve:
        g = time_groups.decide_group(ppl["enga"].caller, g.pk, approve=True, expected_version=g.row_version)
    return g


def _resolve(ppl: dict[str, Who], sr: Any, op: Any) -> Any:
    return time_standards.resolve_time_standard(
        ppl["plm"].caller, style_revision_id=sr.pk, opc_operation_id=op.pk
    )


def _no_value(ppl: dict[str, Who], sr: Any, op: Any) -> None:
    refused(partial(_resolve, ppl, sr, op), "NO_APPROVED_STANDARD")


# ---------------------------------------------------------------------------------------------- matrix v6.4
def test_matrix_v64_grants_and_flags() -> None:
    def holders(action: str) -> set[str]:
        return set(RolePermission.objects.filter(permission_id=action).values_list("role__code", flat=True))

    assert holders("engineering.style_time_group.manage") == {"engineering_officer"}
    assert holders("engineering.style_time_group.approve") == {"engineering_approver"}
    assert holders("engineering.style_time_group.read") == {
        "engineering_officer",
        "engineering_approver",
        "planning_manager",
        "production_manager",
    }
    rows = {p.action: p for p in Permission.objects.filter(action__in=list(V64.NEW_PERMISSIONS))}
    assert {a: (p.mfa_step_up, p.business_approval, p.maker_checker) for a, p in rows.items()} == {
        "engineering.style_time_group.read": (False, False, False),
        "engineering.style_time_group.manage": (False, False, False),
        "engineering.style_time_group.approve": (True, True, True),
    }
    assert {(p.matrix_version, p.decision_id) for p in rows.values()} == {("6.4", "DEC-011")}
    versions = dict(Role.objects.filter(code__in=list(V64.ROLES)).values_list("code", "matrix_version"))
    # 1005 (PHASE_10) moved production_manager on to 10.1
    assert versions == dict.fromkeys(V64.ROLES, "6.4") | {"production_manager": "10.1"}


# ------------------------------------------------------------------------------------------ group lifecycle
def test_group_maker_approver_mfa_audit_and_outbox(ppl: dict[str, Who]) -> None:
    a, _ = chain()
    b, _ = chain()
    g = time_groups.create_group(
        ppl["engo"].caller, group_code="SYN-LIFE", name_fa="گروه ساختگی", style_ids=[a.pk, b.pk, a.pk]
    )
    assert g.status == "DRAFT" and sorted(time_groups.member_style_ids(g.pk)) == sorted([a.pk, b.pk])
    # the approver role does not make; the maker role does not approve (matrix v6.4)
    refused(
        lambda: time_groups.create_group(
            ppl["enga"].caller, group_code="SYN-X", name_fa="گروه", style_ids=[a.pk, b.pk]
        ),
        code="ACCESS_DENIED",
    )
    g = time_groups.submit_group(ppl["engo"].caller, g.pk, expected_version=g.row_version)
    refused(
        lambda: time_groups.decide_group(
            ppl["engo"].caller, g.pk, approve=True, expected_version=g.row_version
        ),
        code="ACCESS_DENIED",
    )
    for reader in ("pm", "plm", "viewer"):
        refused(
            partial(
                time_groups.decide_group,
                ppl[reader].caller,
                g.pk,
                approve=True,
                expected_version=g.row_version,
            ),
            code="ACCESS_DENIED",
        )
    # fresh MFA is required for the approval
    stale = holder("engineering_approver", mfa=False)
    refused(
        lambda: time_groups.decide_group(stale.caller, g.pk, approve=True, expected_version=g.row_version),
        code="MFA_REQUIRED",
    )
    g = time_groups.decide_group(ppl["enga"].caller, g.pk, approve=True, expected_version=g.row_version)
    assert g.status == "APPROVED" and g.decided_by_id == ppl["enga"].user.pk
    for verb, event in (("create", "created"), ("submit", "submitted"), ("approve", "approved")):
        assert AuditEvent.objects.filter(
            action=f"engineering.style_time_group.{verb}", resource_id=str(g.pk)
        ).exists(), verb
        assert OutboxEvent.objects.filter(
            event_type=f"engineering.style_time_group.{event}", payload__id=str(g.pk)
        ).exists(), event
    ev = OutboxEvent.objects.get(event_type="engineering.style_time_group.approved", payload__id=str(g.pk))
    assert ev.payload["member_count"] == 2 and ev.payload["group_code"] == "SYN-LIFE"
    # a new revision of the code supersedes the approved one (with a reason); the open revision is unique
    c, _ = chain()
    refused(
        lambda: time_groups.create_group(
            ppl["engo"].caller, group_code="SYN-LIFE", name_fa="گروه ساختگی", style_ids=[a.pk, b.pk, c.pk]
        ),
        "REQUIRED",
    )
    g2 = time_groups.create_group(
        ppl["engo"].caller,
        group_code="SYN-LIFE",
        name_fa="گروه ساختگی",
        style_ids=[a.pk, b.pk, c.pk],
        change_reason="مدل ساختگی سوم اضافه شد",
    )
    assert g2.revision_no == 2 and g2.parent_revision_id == g.pk
    refused(
        lambda: time_groups.create_group(
            ppl["engo"].caller,
            group_code="SYN-LIFE",
            name_fa="گروه",
            style_ids=[a.pk, b.pk],
            change_reason="دوباره",
        ),
        "OPEN_REVISION_EXISTS",
    )
    g2 = time_groups.submit_group(ppl["engo"].caller, g2.pk, expected_version=g2.row_version)
    g2 = time_groups.decide_group(ppl["enga2"].caller, g2.pk, approve=True, expected_version=g2.row_version)
    assert _fresh(StyleTimeGroup, g).status == "SUPERSEDED"
    assert OutboxEvent.objects.filter(
        event_type="engineering.style_time_group.superseded", payload__id=str(g.pk)
    ).exists()


def test_group_separation_of_duties_engine_and_db(ppl: dict[str, Who]) -> None:
    """A person who holds both roles still never approves his own group (engine), and the DB CHECK refuses a
    decided row whose decider is the maker."""
    both = holder("engineering_officer", "engineering_approver")
    a, _ = chain()
    b, _ = chain()
    g = time_groups.create_group(
        both.caller, group_code="SYN-SOD", name_fa="گروه ساختگی", style_ids=[a.pk, b.pk]
    )
    g = time_groups.submit_group(both.caller, g.pk, expected_version=g.row_version)
    refused(
        lambda: time_groups.decide_group(both.caller, g.pk, approve=True, expected_version=g.row_version),
        "APPROVER_IS_MAKER",
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        StyleTimeGroup.objects.filter(pk=g.pk).update(
            status="APPROVED", decided_by=both.user, decided_at=g.created_at
        )
    # a rejection needs a reason and is final
    refused(
        lambda: time_groups.decide_group(
            ppl["enga"].caller, g.pk, approve=False, expected_version=g.row_version, reason=""
        ),
        "REQUIRED",
    )
    g = time_groups.decide_group(
        ppl["enga"].caller, g.pk, approve=False, expected_version=g.row_version, reason="مدل ساختگی دیگر"
    )
    assert g.status == "REJECTED"
    assert OutboxEvent.objects.filter(
        event_type="engineering.style_time_group.rejected", payload__id=str(g.pk)
    ).exists()
    refused(
        lambda: time_groups.decide_group(
            ppl["enga"].caller, g.pk, approve=True, expected_version=g.row_version
        ),
        "STATE_NOT_ALLOWED",
    )


def test_group_validation(ppl: dict[str, Who]) -> None:
    a, _ = chain()
    b, _ = chain()
    create = partial(time_groups.create_group, ppl["engo"].caller, name_fa="گروه ساختگی")
    refused(lambda: create(group_code="SYN-ONE", style_ids=[a.pk, a.pk]), "REQUIRED")  # one distinct style
    refused(lambda: create(group_code="syn-lower", style_ids=[a.pk, b.pk]), "INVALID")
    refused(lambda: create(group_code="SYN-UNK", style_ids=[a.pk, uuid.uuid4()]), "INVALID")
    refused(
        lambda: time_groups.create_group(
            ppl["engo"].caller, group_code="SYN-NAME", name_fa="  ", style_ids=[a.pk, b.pk]
        ),
        "REQUIRED",
    )
    g = create(group_code="SYN-VER", style_ids=[a.pk, b.pk])
    refused(
        lambda: time_groups.submit_group(ppl["engo"].caller, g.pk, expected_version=g.row_version + 1),
        code="VERSION_CONFLICT",
    )
    refused(
        lambda: time_groups.decide_group(
            ppl["enga"].caller, g.pk, approve=True, expected_version=g.row_version
        ),
        "STATE_NOT_ALLOWED",
    )


def test_group_db_guards(ppl: dict[str, Who]) -> None:
    a, _ = chain()
    b, _ = chain()
    c, _ = chain()
    g = _group(ppl, [a, b], approve=False)  # SUBMITTED
    m = StyleTimeGroupMember.objects.filter(group=g).first()
    assert m is not None
    with pytest.raises(IntegrityError, match="draft_only"), transaction.atomic():
        StyleTimeGroupMember.objects.create(group=g, style=c, created_by=ppl["engo"].user)
    with pytest.raises(IntegrityError, match="append-only"), transaction.atomic():
        StyleTimeGroupMember.objects.filter(pk=m.pk).update(style=c)
    with pytest.raises(IntegrityError, match="append-only"), transaction.atomic():
        StyleTimeGroupMember.objects.filter(pk=m.pk).delete()
    with pytest.raises(IntegrityError), transaction.atomic():
        StyleTimeGroup.objects.filter(pk=g.pk).delete()
    with pytest.raises(IntegrityError), transaction.atomic():  # content frozen after DRAFT
        StyleTimeGroup.objects.filter(pk=g.pk).update(name_fa="نام دیگر")
    with pytest.raises(IntegrityError), transaction.atomic():  # SUBMITTED -> SUPERSEDED is no edge
        StyleTimeGroup.objects.filter(pk=g.pk).update(status="SUPERSEDED")
    with pytest.raises(IntegrityError), transaction.atomic():
        StyleTimeGroupMember.objects.create(group=g, style=a, created_by=ppl["engo"].user)
    with pytest.raises(IntegrityError), transaction.atomic():  # code shape (CHECK)
        StyleTimeGroup.objects.create(group_code="bad code", name_fa="x", revision_no=1)


def test_group_names_and_triggers_follow_the_conventions() -> None:
    with connection.cursor() as cur:
        cur.execute(
            "SELECT c.conname, c.contype FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
            "WHERE t.relname = ANY(%s)",
            [list(V64.TABLES)],
        )
        prefix = {"c": "ck_", "f": "fk_", "u": "uq_"}
        bad = [
            n for n, k in cur.fetchall() if not (n.endswith("_pkey") if k == "p" else n.startswith(prefix[k]))
        ]
        cur.execute(
            "SELECT ic.relname FROM pg_index i JOIN pg_class ic ON ic.oid = i.indexrelid "
            "JOIN pg_class t ON t.oid = i.indrelid WHERE t.relname = ANY(%s)",
            [list(V64.TABLES)],
        )
        bad += [n for (n,) in cur.fetchall() if not n.startswith(("ix_", "uq_")) and not n.endswith("_pkey")]
        cur.execute(
            "SELECT g.tgname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
            "WHERE NOT g.tgisinternal AND c.relname = ANY(%s) AND g.tgenabled = 'O'",
            [list(V64.TABLES)],
        )
        triggers = {n for (n,) in cur.fetchall()}
    assert bad == []
    assert triggers == {
        "trg_engineering_style_time_group_touch",
        "trg_engineering_style_time_group_no_delete",
        "trg_engineering_style_time_group_a_terminal",
        "trg_engineering_style_time_group_b_immutable",
        "trg_engineering_style_time_group_c_lifecycle",
        "trg_engineering_style_time_group_d_frozen",
        "trg_engineering_style_time_group_member_append_only",
        "trg_engineering_style_time_group_member_e_draft_only",
    }
    assert time_groups.GROUP_EDGES == V64._EDGES  # engine machine == the DB lifecycle


# ---------------------------------------------------------------------------------------------- reuse
def test_reuse_inside_an_approved_group_when_only_material_differs(ppl: dict[str, Who]) -> None:
    tpl = _template(ppl["engo"].user)
    art = f3.dxf_artifact(ppl["engo"].user)
    style_a, sr_a, op_a, std = _source(ppl, tpl, art)
    style_b, sr_b = chain()
    _r, op_b = _route(ppl, sr_b, tpl, node=_part(ppl, sr_b, pattern=art))  # other material, same shape
    assert time_groups.restudy_differences(op_a, op_b) == []
    _no_value(ppl, sr_b, op_b)  # no group yet
    g = _group(ppl, [style_a, style_b], approve=False)
    _no_value(ppl, sr_b, op_b)  # SUBMITTED is not approved
    g = time_groups.decide_group(ppl["enga"].caller, g.pk, approve=True, expected_version=g.row_version)
    got = _resolve(ppl, sr_b, op_b)
    assert got.standard_id == std.pk and got.basis == "MEASURED" and got.reuse is not None
    assert got.reuse.style_time_group_id == g.pk and got.reuse.group_code == g.group_code
    assert got.reuse.source_style_revision_id == sr_a.pk and got.reuse.source_opc_operation_id == op_a.pk
    assert got.person_min_per_unit == std.std_person_min_per_unit  # the source values, unchanged
    # the source's own scope is still the exact standard (not marked as reused)
    own = _resolve(ppl, sr_a, op_a)
    assert own.standard_id == std.pk and own.reuse is None
    # a style outside the group never reuses
    _style_c, sr_c = chain()
    _r, op_c = _route(ppl, sr_c, tpl, node=_part(ppl, sr_c, pattern=art))
    _no_value(ppl, sr_c, op_c)


def test_no_reuse_after_the_group_is_rejected_or_without_dec011(
    ppl: dict[str, Who], monkeypatch: pytest.MonkeyPatch
) -> None:
    tpl = _template(ppl["engo"].user)
    art = f3.dxf_artifact(ppl["engo"].user)
    style_a, _sr_a, _op_a, _std = _source(ppl, tpl, art)
    style_b, sr_b = chain()
    _r, op_b = _route(ppl, sr_b, tpl, node=_part(ppl, sr_b, pattern=art))
    g = _group(ppl, [style_a, style_b], approve=False)
    time_groups.decide_group(
        ppl["enga"].caller, g.pk, approve=False, expected_version=g.row_version, reason="شبیه نیستند"
    )
    _no_value(ppl, sr_b, op_b)
    g = _group(ppl, [style_a, style_b])
    assert _resolve(ppl, sr_b, op_b).reuse is not None
    # DEC-011 out of the reviewed rule registry: no reuse, and no group approval
    monkeypatch.setattr(
        rules,
        "APPROVED_RULE_DECISIONS",
        MappingProxyType({k: v for k, v in rules.APPROVED_RULE_DECISIONS.items() if k != "DEC-011"}),
    )
    _no_value(ppl, sr_b, op_b)
    g2 = _group(ppl, [style_a, style_b], approve=False)
    refused(
        lambda: time_groups.decide_group(
            ppl["enga"].caller, g2.pk, approve=True, expected_version=g2.row_version
        ),
        "TIME_METHOD_NOT_APPROVED",
    )


CAUSES = [
    "MACHINE_OR_TOOL",
    "METHOD",
    "PERSON_COUNT",
    "PART_SHAPE",
    "PART_SHAPE_NOT_ON_RECORD",
    "OPERATION_CODE",
]


@pytest.mark.parametrize("cause", CAUSES)
def test_no_reuse_when_a_restudy_cause_differs(ppl: dict[str, Who], cause: str) -> None:
    tpl = _template(ppl["engo"].user)
    art = f3.dxf_artifact(ppl["engo"].user)
    style_a, _sr_a, op_a, _std = _source(ppl, tpl, art)
    style_b, sr_b = chain()
    route: dict[str, Any] = {}
    pattern: Any = art
    target_tpl: OperationTemplate | None = tpl
    if cause == "MACHINE_OR_TOOL":
        route["resource_class"] = opc.create_resource_class(
            ppl["engo"].caller, kind="MACHINE_CLASS", code=f"SYN_M_{next(_N)}", label_fa="ماشین ساختگی"
        )
    elif cause == "METHOD":
        route["kind"] = "QC"  # the source operation is MANUAL
    elif cause == "PERSON_COUNT":
        route["persons"] = (2, 2)
    elif cause == "PART_SHAPE":
        pattern = f3.dxf_artifact(ppl["engo"].user)  # another pattern file = another shape
    elif cause == "PART_SHAPE_NOT_ON_RECORD":
        pattern = None
    else:
        target_tpl = _template(ppl["engo"].user)  # another operation code
    node = _part(ppl, sr_b, pattern=pattern)
    _r, op_b = _route(ppl, sr_b, target_tpl, node=node, **route)
    _group(ppl, [style_a, style_b])
    expected = {"PART_SHAPE_NOT_ON_RECORD": "PART_SHAPE"}.get(cause, cause)
    if cause != "OPERATION_CODE":
        assert expected in time_groups.restudy_differences(op_a, op_b)
    else:
        assert time_groups.restudy_differences(op_a, op_b) == []  # the key differs, not a cause
    _no_value(ppl, sr_b, op_b)


def test_no_reuse_for_an_operation_without_a_template(ppl: dict[str, Who]) -> None:
    tpl = _template(ppl["engo"].user)
    art = f3.dxf_artifact(ppl["engo"].user)
    style_a, _sr_a, _op_a, _std = _source(ppl, tpl, art)
    style_b, sr_b = chain()
    _r, op_b = _route(ppl, sr_b, None, node=_part(ppl, sr_b, pattern=art))
    _group(ppl, [style_a, style_b])
    assert time_groups.operation_code(op_b) is None
    _no_value(ppl, sr_b, op_b)


def test_two_qualifying_sources_are_ambiguous(ppl: dict[str, Who]) -> None:
    tpl = _template(ppl["engo"].user)
    art = f3.dxf_artifact(ppl["engo"].user)
    style_a, _sr_a, _op_a, _std_a = _source(ppl, tpl, art)
    style_c, _sr_c, _op_c, _std_c = _source(ppl, tpl, art)
    style_b, sr_b = chain()
    _r, op_b = _route(ppl, sr_b, tpl, node=_part(ppl, sr_b, pattern=art))
    _group(ppl, [style_a, style_b, style_c])
    _no_value(ppl, sr_b, op_b)  # never an average of two styles


def test_estimate_source_is_reused_with_its_label(ppl: dict[str, Who]) -> None:
    tpl = _template(ppl["engo"].user)
    art = f3.dxf_artifact(ppl["engo"].user)
    style_a, _sr_a, _op_a, std = _source(ppl, tpl, art, basis="ESTIMATE")
    style_b, sr_b = chain()
    _r, op_b = _route(ppl, sr_b, tpl, node=_part(ppl, sr_b, pattern=art))
    _group(ppl, [style_a, style_b])
    got = _resolve(ppl, sr_b, op_b)
    assert got.standard_id == std.pk and got.basis == "ESTIMATE" and got.reuse is not None


def _next_revision(style: Any, sr: Any) -> Any:
    """The style's next revision (the PHASE_02 lifecycle: the ACTIVE one becomes SUPERSEDED, the new one is
    ACTIVE); its BOM gets a new material through ``_part``."""
    StyleRevision.objects.filter(pk=sr.pk).update(status="SUPERSEDED")
    return f2.style_revision(style, revision_no=sr.revision_no + 1, status="ACTIVE")


def test_new_revision_of_the_same_style_reuses_its_earlier_time_when_only_material_differs(
    ppl: dict[str, Who],
) -> None:
    """REV-1115 / REV-1117 (a): style A revision 2 (only its material differs) reuses the time of A revision 1
    inside an approved group; A is a member of its own group (a group has at least two styles)."""
    tpl = _template(ppl["engo"].user)
    art = f3.dxf_artifact(ppl["engo"].user)
    style_a, sr_a1, op_a1, std = _source(ppl, tpl, art)
    sr_a2 = _next_revision(style_a, sr_a1)
    _r, op_a2 = _route(ppl, sr_a2, tpl, node=_part(ppl, sr_a2, pattern=art))  # new material, same shape
    assert time_groups.restudy_differences(op_a1, op_a2) == []
    _no_value(ppl, sr_a2, op_a2)  # a new revision is a new scope: no group, no reuse
    style_b, _sr_b = chain()
    g = _group(ppl, [style_a, style_b])
    got = _resolve(ppl, sr_a2, op_a2)
    assert got.standard_id == std.pk and got.reuse is not None
    assert got.reuse.style_time_group_id == g.pk
    assert got.reuse.source_style_revision_id == sr_a1.pk and got.reuse.source_opc_operation_id == op_a1.pk
    assert got.person_min_per_unit == std.std_person_min_per_unit


def test_the_newest_qualifying_revision_of_a_source_style_wins(ppl: dict[str, Who]) -> None:
    """REV-1117 (b): two revisions of source style A both qualify -> the newest (A revision 2) is used; that
    is not an ambiguity (one source style) and never an average."""
    tpl = _template(ppl["engo"].user)
    art = f3.dxf_artifact(ppl["engo"].user)
    style_a, sr_a1, _op_a1, std1 = _source(ppl, tpl, art)
    sr_a2 = _next_revision(style_a, sr_a1)
    _style, _sr, op_a2, std2 = _source(ppl, tpl, art, on=(style_a, sr_a2))
    assert std1.pk != std2.pk
    style_b, sr_b = chain()
    _r, op_b = _route(ppl, sr_b, tpl, node=_part(ppl, sr_b, pattern=art))
    _group(ppl, [style_a, style_b])
    got = _resolve(ppl, sr_b, op_b)
    assert got.standard_id == std2.pk and got.reuse is not None
    assert got.reuse.source_style_revision_id == sr_a2.pk and got.reuse.source_opc_operation_id == op_a2.pk


# ---------------------------------------------------------------------------------------------- HTTP
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
def test_http_group_flow_and_resolution_reuse_block() -> None:
    from platform_core.devtools.engine_fixtures import ensure_catalogue

    from . import openapi_contract as oc
    from .phase01_api import body, code, get, idem, if_match, post, session_client

    ensure_catalogue()
    people = {
        "engo": holder("engineering_officer"),
        "enga": holder("engineering_approver"),
        "enga2": holder("engineering_approver"),
        "tso": holder("time_study_observer"),
        "plm": holder("planning_manager"),
        "pm": holder("production_manager"),
        "po": holder("planning_officer"),
    }
    tpl = _template(people["engo"].user)
    art = f3.dxf_artifact(people["engo"].user)
    style_a, sr_a, _op_a, std = _source(people, tpl, art)
    style_b, sr_b = chain()
    _r, op_b = _route(people, sr_b, tpl, node=_part(people, sr_b, pattern=art))
    c = {k: session_client(v.user) for k, v in people.items()}
    G = "/engineering/style-time-groups"
    S_ = "/engineering/style-time-group-styles"
    r = get(c["engo"], S_, {"page_size": 100})
    assert r.status_code == 200, r.content
    oc.validate_response(S_, "get", r)
    options = {x["style_id"] for x in body(r)["items"]}
    assert {str(style_a.pk), str(style_b.pk)} <= options  # both have an OPC revision
    assert get(c["po"], S_).status_code == 403
    r = post(
        c["engo"],
        G,
        {"group_code": "SYN-HTTP", "name_fa": "گروه ساختگی", "style_ids": [str(style_a.pk), str(style_b.pk)]},
        **idem(),
    )
    assert r.status_code == 201, r.content
    oc.validate_response(G, "post", r)
    g = body(r)
    assert g["status"] == "DRAFT" and {m["style_id"] for m in g["members"]} == {
        str(style_a.pk),
        str(style_b.pk),
    }
    r = post(
        c["plm"],
        G,
        {"group_code": "SYN-NO", "name_fa": "گروه", "style_ids": [str(style_a.pk), str(style_b.pk)]},
        **idem(),
    )
    assert r.status_code == 403 and code(r) == "ACCESS_DENIED"
    one = G + "/{style_time_group_id}"
    path = f"{G}/{g['style_time_group_id']}"
    r = post(c["engo"], f"{path}/submit", {}, **if_match(g["row_version"]))
    assert r.status_code == 200, r.content
    oc.validate_response(one + "/submit", "post", r)
    v = int(r["ETag"].strip('"'))
    r = post(c["engo"], f"{path}/approve", {}, **if_match(v))
    assert r.status_code == 403 and code(r) == "ACCESS_DENIED"
    stale = session_client(people["enga"].user, mfa=False)
    r = post(stale, f"{path}/approve", {}, **if_match(v))
    assert r.status_code == 401 and code(r) == "MFA_REQUIRED", r.content
    r = post(c["enga"], f"{path}/approve", {"note": "شکل یکسان"}, **if_match(v))
    assert r.status_code == 200, r.content
    oc.validate_response(one + "/approve", "post", r)
    assert body(r)["status"] == "APPROVED"
    for who in ("pm", "plm", "enga"):
        r = get(c[who], G, {"status": "APPROVED"})
        assert r.status_code == 200 and any(x["group_code"] == "SYN-HTTP" for x in body(r)["items"])
        oc.validate_response(G, "get", r)
    assert get(c["po"], G).status_code == 403
    R = "/engineering/time-standard-resolution"
    r = get(c["plm"], R, {"style_revision_id": str(sr_b.pk), "opc_operation_id": str(op_b.pk)})
    assert r.status_code == 200, r.content
    oc.validate_response(R, "get", r)
    res = body(r)
    assert res["result"] == "MATCHED" and res["time_standard_id"] == str(std.pk)
    assert res["reuse"] == {
        "style_time_group_id": g["style_time_group_id"],
        "group_code": "SYN-HTTP",
        "source_style_revision_id": str(sr_a.pk),
        "source_opc_operation_id": str(_op_a.pk),
    }
    r = get(c["plm"], R, {"style_revision_id": str(sr_a.pk), "opc_operation_id": str(_op_a.pk)})
    assert body(r)["reuse"] is None


# ---------------------------------------------------------------------------------------------- PHASE_05
@pytest.mark.parametrize("basis", ["MEASURED", "ESTIMATE"])
def test_phase05_schedules_the_reused_standard_firm_only_if_measured(p5: dict[str, Who], basis: str) -> None:
    """The serial of style B (no own standard) is scheduled with style A's published standard of the same
    operation code inside an APPROVED group; FIRM-eligible only when that source is MEASURED and not
    flagged."""
    from platform_core.planning import apply as apply_mod
    from platform_core.planning.models import ConstraintViolation
    from platform_core.tests import phase05_world as w5
    from platform_core.tests.test_phase05_engine_services import _run, _scenario

    tpl = _template(p5["engo"].user)
    art = f3.dxf_artifact(p5["engo"].user)
    spec = w5.OpSpec("10", skills=("K",), publish=False, template=tpl, on_part=True)
    w = w5.world(p5, [spec], n=1, pattern=art)
    w5.add_line(w, "L1")
    w5.add_member(w, "A", "L1", skills=("K",))
    # style A: the same operation (same code, persons, skill class, pattern) with a published standard
    src_style, src_sr = chain()
    src_spec = w5.OpSpec("10", skills=("K",), basis=basis, template=tpl, on_part=True)
    _pkg, _r, ops, stds = w5.engineering(p5, src_sr, [src_spec], w.classes, pattern=art)
    std = stds["10"]
    assert time_groups.restudy_differences(ops["10"], w.ops["10"]) == []
    r0 = _run(w, _scenario(w))
    assert any(v.code == "NO_APPROVED_STANDARD" for v in ConstraintViolation.objects.filter(run=r0))
    g = _group(p5, [src_style, w.style])
    r = _run(w, _scenario(w))
    assert r.state == "SUCCEEDED"
    op = next(o for o in r.input_snapshot["operations"] if o["opc_operation_id"] == str(w.ops["10"].pk))
    assert op["time_standard_id"] == str(std.pk) and op["time_source"] == "PUBLISHED_STANDARD"
    assert op["time_reuse"] == {"style_time_group_id": str(g.pk), "source_style_revision_id": str(src_sr.pk)}
    firm = r.input_snapshot["serials"][0]["firm_ok"]
    assert firm is (basis == "MEASURED")
    assert apply_mod._standards_firm({str(std.pk)}) is (basis == "MEASURED")
    if basis == "MEASURED":  # a flag on the source takes FIRM away again
        TimeStandard.objects.filter(pk=std.pk).update(
            revalidation_required=True,
            revalidation_reason="synthetic method change",
            revalidation_cause="METHOD",
        )
        assert apply_mod._standards_firm({str(std.pk)}) is False


@pytest.mark.parametrize("basis", ["MEASURED", "ESTIMATE"])
def test_release_time_view_and_firm_demand_use_the_snapshot_resolution(
    p5: dict[str, Who], basis: str
) -> None:
    """DEC-011 item 6 (PHASE_10 gap): the package release view and the firm demand list resolve a time the
    same way as the PHASE_05 snapshot - a style whose operation has no own standard shows the standard of
    another style of an APPROVED group, marked as reused with the group and the source. The demand stays
    committable, but FIRM is still the snapshot's: never from an ESTIMATE or a flagged source."""
    from platform_core.engineering import release
    from platform_core.tests import phase05_world as w5
    from platform_core.tests.test_phase05_engine_services import _run, _scenario

    from . import openapi_contract as oc
    from .phase01_api import body, get, session_client

    tpl = _template(p5["engo"].user)
    art = f3.dxf_artifact(p5["engo"].user)
    w = w5.world(
        p5, [w5.OpSpec("10", skills=("K",), publish=False, template=tpl, on_part=True)], n=1, pattern=art
    )
    w5.add_line(w, "L1")
    w5.add_member(w, "A", "L1", skills=("K",))
    src_style, src_sr = chain()
    src_spec = w5.OpSpec("10", skills=("K",), basis=basis, template=tpl, on_part=True)
    _pkg, _r, src_ops, stds = w5.engineering(p5, src_sr, [src_spec], w.classes, pattern=art)
    std = stds["10"]
    op_id = str(w.ops["10"].pk)
    D = "/planning/demands"
    viewer = session_client(p5["viewer"].user)
    product = {"product_id": str(w.style.product_id)}

    def demand() -> dict[str, Any]:
        r = get(viewer, D, product)
        assert r.status_code == 200, r.content
        oc.validate_response(D, "get", r)
        items = [x for x in body(r)["items"] if x["order_line_id"] == str(w.order_lines[0].pk)]
        assert len(items) == 1
        out: dict[str, Any] = items[0]
        return out

    # before the group: no time (release view and demand agree with the snapshot)
    [before] = release.release_time_view(w.opc_revision)
    assert before.as_dict() == {
        "operation_id": op_id,
        "standard_id": None,
        "status": "NO_APPROVED_STANDARD",
        "reuse": None,
    }
    d = demand()
    assert d["committable"] is False
    assert d["standard_coverage"] == {
        "operation_count": 1,
        "with_published_standard": 0,
        "with_group_standard": 0,
    }

    g = _group(p5, [src_style, w.style])
    reuse = {
        "style_time_group_id": str(g.pk),
        "group_code": g.group_code,
        "source_style_revision_id": str(src_sr.pk),
        "source_opc_operation_id": str(src_ops["10"].pk),
    }
    [entry] = release.release_time_view(w.opc_revision)
    assert entry.shows_value and entry.reuse is not None
    assert entry.as_dict() == {
        "operation_id": op_id,
        "standard_id": str(std.pk),
        "status": "PUBLISHED",
        "reuse": reuse,
    }
    assert release.time_entry_problems([entry]) == []
    view = release.check_release(p5["engo"].caller, w.package.pk)
    assert [e for e in view["time_view"] if e["operation_id"] == op_id] == [entry.as_dict()]
    # the source's own package shows its standard as the exact scope (no reuse marker)
    [own] = release.release_time_view(_r)
    assert own.standard_id == str(std.pk) and own.reuse is None
    d = demand()
    assert d["committable"] is True
    assert d["standard_coverage"] == {
        "operation_count": 1,
        "with_published_standard": 1,
        "with_group_standard": 1,
    }
    # FIRM is unchanged: the snapshot decides it, only from a MEASURED, unflagged source
    run = _run(w, _scenario(w))
    assert run.state == "SUCCEEDED"
    assert run.input_snapshot["serials"][0]["firm_ok"] is (basis == "MEASURED")
    if basis == "MEASURED":
        TimeStandard.objects.filter(pk=std.pk).update(
            revalidation_required=True,
            revalidation_reason="synthetic method change",
            revalidation_cause="METHOD",
        )
        # the flagged source is still the shown value (labelled by the resolution), never FIRM
        [flagged] = release.release_time_view(w.opc_revision)
        assert flagged.standard_id == str(std.pk) and flagged.reuse is not None
        assert demand()["committable"] is True
        assert _run(w, _scenario(w)).input_snapshot["serials"][0]["firm_ok"] is False


# ---------------------------------------------------------------------------------------------- migration
def _grants(action: str) -> set[str]:
    return set(RolePermission.objects.filter(permission_id=action).values_list("role__code", flat=True))


def _tables() -> set[str]:
    with connection.cursor() as cur:
        cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        return {r[0] for r in cur.fetchall()}


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase04_tx")
def test_0064_reverse_restores_v63_and_forward_restores_v64() -> None:
    from platform_core.tests.migration_helpers import drop_all_added_kind_counters

    assert _leaf() == HEAD
    drop_all_added_kind_counters()
    schema_before = _snapshot()
    approve = "engineering.style_time_group.approve"
    assert _grants(approve) == {"engineering_approver"}
    try:
        _migrate(BEFORE)
        assert "0064_dec011_style_time_groups" not in _applied()
        assert not set(V64.TABLES) & _tables()
        assert not Permission.objects.filter(action__in=list(V64.NEW_PERMISSIONS)).exists()
        versions = dict(Role.objects.filter(code__in=list(V64.ROLES)).values_list("code", "matrix_version"))
        assert versions == dict(V64.PREVIOUS_VERSIONS)
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema_before
    assert _grants(approve) == {"engineering_approver"}
    versions = dict(Role.objects.filter(code__in=list(V64.ROLES)).values_list("code", "matrix_version"))
    # 1005 (PHASE_10) moved production_manager on to 10.1
    assert versions == dict.fromkeys(V64.ROLES, "6.4") | {"production_manager": "10.1"}
    assert set(V64.TABLES) <= _tables()


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase04_tx")
def test_0064_rollback_is_refused_while_a_group_exists() -> None:
    from django.core.management import call_command

    engo = holder("engineering_officer")
    a, _ = chain()
    b, _ = chain()
    g = time_groups.create_group(
        engo.caller, group_code="SYN-KEEP", name_fa="گروه ساختگی", style_ids=[a.pk, b.pk]
    )
    try:
        with pytest.raises(RuntimeError, match="STYLE_TIME_GROUP_ROLLBACK_REFUSED"):
            call_command("migrate", APP, BEFORE[1], verbosity=0)
        assert "0064_dec011_style_time_groups" in _applied()
        assert StyleTimeGroup.objects.filter(pk=g.pk).exists()
    finally:
        _migrate(_leaf())
