"""PHASE_04 / 04.3 domain engine - use cases on the test database (no HTTP): material master (conversions,
aliases, CONFLICT never auto-resolved), BOM (BOM-01 lines per role 0 / 5 / 10 / 12, NULL = unknown blocks,
waste sources DEC-031, SoD, copy lineage DEC-078, BOM-02 aggregate), OPC (DEC-010 (a): DAG, parallel, wait
without persons, several resource requirements, shoe route confirmation), time (TIME-01 / TIME-02, TC01-TC07,
TC18: append-only observations, corrections, exclusions, no operator identity DEC-080, draft -> approve ->
publish with SoD, ``NO_APPROVED_STANDARD``), release guard (Gate a, DEC-075 (a): one test per refusal reason),
production sheet (DEC-079 (a): RELEASED package only, snapshot + hash, supersede) and the rules the approved
options keep closed. REV-0422: exclusions frozen at study close (``STUDY_CLOSED``), a stale sample set
refused on standard approval (``STANDARD_SAMPLE_STALE``). Every mutation writes audit + a catalogued outbox
event; every catalogued PHASE_04 event is asserted by name here
(``test_every_phase04_catalogued_event_has_a_service_test``). Every value is SYNTHETIC."""

from __future__ import annotations

import datetime as dt
import threading
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from decimal import Decimal
from functools import partial
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.models.functions import Now

from platform_core.devtools import phase03_factories as f3
from platform_core.devtools import phase04_factories as f
from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.devtools.phase02_engine import Who, chain, confirmed_order, holder
from platform_core.engine.context import Actor, RequestContext
from platform_core.engine.errors import AleekhanError
from platform_core.engineering import (
    bom,
    opc,
    packages,
    phase04_reference,
    production_sheets,
    release,
    time_standards,
    time_study,
)
from platform_core.engineering.bom_models import BomLine, BomNode, BomRevision, WasteRule, WasteRuleRevision
from platform_core.engineering.models import PackageItem, TechnicalPackage
from platform_core.engineering.opc_models import OpcRevision, OperationTemplate
from platform_core.engineering.phase04_refusals import R4, REASON_CODE
from platform_core.engineering.sheet_models import ProductionSheet
from platform_core.engineering.time_method import sheet_policy_fields
from platform_core.engineering.time_models import (
    TimeObservation,
    TimeObservationCorrection,
    TimePolicy,
    TimeStandard,
    TimeStudy,
)
from platform_core.material import aliases, items, units
from platform_core.material.models import MaterialAlias, MaterialUomConversion
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.product_identity.models import Serial

pytestmark = pytest.mark.django_db
D = Decimal
T0 = dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.UTC)


# ---------------------------------------------------------------------------------------------- helpers
def refused(fn: Callable[[], Any], reason: str | None = None, *, code: str | None = None) -> AleekhanError:
    """Refused with ``reason`` (and the top-level code the PHASE_04 catalogue maps it to) or ``code``."""
    with pytest.raises(AleekhanError) as exc:
        fn()
    expected = code or str(REASON_CODE[R4(str(reason))])
    assert str(exc.value.code) == expected, (exc.value.code, exc.value.errors)
    if reason is not None:
        assert reason in [e.code for e in exc.value.errors], exc.value.errors
    return exc.value


def wrote(action: str, event: str) -> None:
    assert AuditEvent.objects.filter(action=action).exists(), action
    assert OutboxEvent.objects.filter(event_type=event).exists(), event


@pytest.fixture
def ppl() -> dict[str, Who]:
    return {
        "engo": holder("engineering_officer"),
        "engo2": holder("engineering_officer"),
        "enga": holder("engineering_approver"),
        "enga2": holder("engineering_approver"),
        "pds": holder("product_data_steward"),
        "tso": holder("time_study_observer"),
        "tso2": holder("time_study_observer"),
        "pm": holder("production_manager"),
        "plm": holder("planning_manager"),  # DEC-011 item 5: planning publishes (matrix v6.3)
        "po": holder("planning_officer"),
        "owner": holder("owner_admin"),
        "viewer": holder("management_viewer"),
    }


def _units() -> tuple[Any, Any]:
    return f.uom("AREA"), f.uom("LENGTH")


def _line_kw(m: Any, unit: Any, **over: Any) -> dict[str, Any]:
    kw: dict[str, Any] = {
        "material_code": m.code,
        "material_text": m.canonical_name_fa,
        "net_qty": "0.5",
        "qty_uom": unit.code,
        "waste_source": "LINE",
        "waste_rate": "0.1",
        "waste_reason": "synthetic engineer value",
    }
    kw.update(over)
    return kw


def _fresh(model: Any, obj: Any) -> Any:
    return model.objects.get(pk=obj.pk)


def _approved_bom(p: dict[str, Who], sr: Any, *, lines: int = 1, **part_fields: Any) -> BomRevision:
    area, _ = _units()
    m = f.material(area)
    r = bom.create_bom_revision(p["engo"].caller, style_revision_id=sr.pk)
    root_id = BomNode.objects.get(bom_revision=r, parent_node__isnull=True).pk
    r = _fresh(BomRevision, r)
    part = bom.add_node(
        p["engo"].caller,
        r.pk,
        expected_version=r.row_version,
        parent_node_id=root_id,
        node_kind="PART",
        name_fa="قطعه ساختگی",
        qty_per_parent="2",
        qty_uom=area.code,
        cut_qty_per_unit=2,
        **part_fields,  # DEC-011 item 6 tests: e.g. the pattern DXF (part shape)
    )
    for _ in range(lines):
        r = _fresh(BomRevision, r)
        bom.add_line(
            p["engo"].caller,
            r.pk,
            expected_version=r.row_version,
            node_id=part.pk,
            role_code="EXTRA_LEATHER",
            **_line_kw(m, area),
        )
    r = _fresh(BomRevision, r)
    r = bom.submit_bom_revision(p["engo"].caller, r.pk, expected_version=r.row_version)
    return bom.decide_bom_revision(p["enga"].caller, r.pk, approve=True, expected_version=r.row_version)


def _opc_with_ops(
    p: dict[str, Who], sr: Any, labels: tuple[str, ...] = ("10", "20")
) -> tuple[OpcRevision, list[Any]]:
    r = opc.create_opc_revision(p["engo"].caller, style_revision_id=sr.pk)
    ops = []
    for lab in labels:
        r = _fresh(OpcRevision, r)
        ops.append(
            opc.add_operation(
                p["engo"].caller,
                r.pk,
                expected_version=r.row_version,
                seq_label=lab,
                title_fa=f"عملیات ساختگی {lab}",
                op_kind="MANUAL",
                min_persons=1,
                max_persons=2,
            )
        )
    return _fresh(OpcRevision, r), ops


def _approve_opc(p: dict[str, Who], r: OpcRevision, **kw: Any) -> OpcRevision:
    r = opc.submit_opc_revision(p["engo"].caller, r.pk, expected_version=_fresh(OpcRevision, r).row_version)
    return opc.decide_opc_revision(p["enga"].caller, r.pk, approve=True, expected_version=r.row_version, **kw)


# ---------------------------------------------------------------------------------------------- material
def test_conversion_proposal_decision_and_group_rule(ppl: dict[str, Who]) -> None:
    pds, enga, owner = ppl["pds"], ppl["enga"], ppl["owner"]
    a1, a2 = f.uom("AREA"), f.uom("AREA")
    kg = f.uom("WEIGHT")
    refused(
        lambda: units.propose_conversion(
            pds.caller, from_uom=kg.code, to_uom=a1.code, factor="12", basis_note="syn"
        ),
        "UOM_GROUP_MISMATCH",
    )
    c = units.propose_conversion(
        pds.caller, from_uom=a1.code, to_uom=a2.code, factor="0.0929", basis_note="syn"
    )
    again = units.propose_conversion(
        pds.caller, from_uom=a1.code, to_uom=a2.code, factor="0.0929", basis_note="syn"
    )
    assert again.pk == c.pk  # idempotent replay of the same open proposal
    refused(lambda: units.convert_quantity(D(10), a1.code, a2.code), "UOM_CONVERSION_NOT_APPROVED")
    refused(
        lambda: units.decide_conversion(
            ppl["viewer"].caller, c.pk, approve=True, expected_version=c.row_version
        ),
        code="ACCESS_DENIED",
    )
    c = units.decide_conversion(enga.caller, c.pk, approve=True, expected_version=c.row_version)
    assert c.status == "APPROVED"
    assert units.convert_quantity(D(10), a1.code, a2.code) == D("0.9290")
    wrote("material.uom_conversion.approve", "material.uom_conversion.approved")
    # cross-group only material-specific, decided by the owner (DEC-074 (a)); proposer never decides
    m = f.material(kg)
    x = units.propose_conversion(
        pds.caller, from_uom=kg.code, to_uom=a1.code, factor="11", basis_note="syn", material_id=m.pk
    )
    x = units.decide_conversion(owner.caller, x.pk, approve=True, expected_version=x.row_version)
    assert units.convert_quantity(D(2), kg.code, a1.code, material_id=m.pk) == D(22)
    refused(lambda: units.convert_quantity(D(2), kg.code, a1.code), "UOM_CONVERSION_NOT_APPROVED")
    assert MaterialUomConversion.objects.filter(status="APPROVED").count() >= 2


def test_conversion_decider_is_never_the_proposer(ppl: dict[str, Who]) -> None:
    both = holder("product_data_steward", "engineering_approver")
    a1, a2 = f.uom("AREA"), f.uom("AREA")
    c = units.propose_conversion(both.caller, from_uom=a1.code, to_uom=a2.code, factor="2", basis_note="syn")
    refused(
        lambda: units.decide_conversion(both.caller, c.pk, approve=True, expected_version=c.row_version),
        "DECIDER_IS_PROPOSER",
    )


def test_alias_resolution_conflict_is_never_auto_resolved(ppl: dict[str, Who]) -> None:
    pds, enga = ppl["pds"], ppl["enga"]
    area = f.uom("AREA")
    m = f.material(area, canonical_name_fa="سرزیپ ساختگی ۵")  # noqa: RUF001 - Persian text
    ok = aliases.resolve_material_text(m.code, "سرزيپ ساختگی 5")  # Arabic yeh, ASCII digit: same folded key
    assert ok.resolution == aliases.Resolution.RESOLVED and ok.material_id == m.pk
    conflict = aliases.resolve_material_text(m.code, "آویز زیپ ساختگی")
    assert conflict.resolution == aliases.Resolution.CONFLICT and conflict.material_id is None
    assert aliases.resolve_material_text("SYN-NOPE", "x").resolution == aliases.Resolution.UNRESOLVED
    assert aliases.resolve_material_text("", "آویز زیپ ساختگی").resolution == aliases.Resolution.UNRESOLVED
    before = MaterialAlias.objects.count()
    sugg = aliases.suggest_material_match(pds.caller, "سرزیپ ساختگی")
    assert sugg and MaterialAlias.objects.count() == before  # suggestions never write
    a = aliases.propose_alias(pds.caller, alias_text="آویز زیپ ساختگی", material_id=m.pk)
    refused(
        lambda: aliases.decide_alias(pds.caller, a.pk, approve=True, expected_version=a.row_version),
        code="ACCESS_DENIED",
    )
    a = aliases.decide_alias(enga.caller, a.pk, approve=True, expected_version=a.row_version)
    assert a.status == "APPROVED"
    assert aliases.resolve_material_text(m.code, "آویز زیپ ساختگی").resolution == aliases.Resolution.RESOLVED
    assert aliases.resolve_material_text("", "آویز زیپ ساختگی").material_id == m.pk
    other = f.material(area)
    # the same folded text never gets a second meaning (one APPROVED meaning per key)
    refused(
        lambda: aliases.propose_alias(pds.caller, alias_text="آویز  زیپ ساختگی", material_id=other.pk),
        "ALIAS_TAKEN",
    )
    wrote("material.alias.approve", "material.alias.approved")


# ---------------------------------------------------------------------------------------------- BOM
def test_bom01_lines_per_role_unbounded_and_labels_derived(ppl: dict[str, Who]) -> None:
    engo = ppl["engo"]
    _s, sr = chain()
    area, length = _units()
    m = f.material(area)
    t = f.material(length)
    r = bom.create_bom_revision(engo.caller, style_revision_id=sr.pk)
    assert r.bom_no.startswith("BM-") and r.output_uom_id == "PIECE" and r.revision_no == 1
    root = BomNode.objects.get(bom_revision=r, parent_node__isnull=True)
    counts = {"MAIN_LEATHER": 0, "EXTRA_LEATHER": 5, "LINING": 10, "THREAD": 12}
    for role, n in counts.items():
        for _ in range(n):
            r = _fresh(BomRevision, r)
            mat, unit = (t, length) if role == "THREAD" else (m, area)
            bom.add_line(
                engo.caller,
                r.pk,
                expected_version=r.row_version,
                node_id=root.pk,
                role_code=role,
                **_line_kw(mat, unit),
            )
    got = {role: BomLine.objects.filter(bom_revision=r, role_id=role).count() for role in counts}
    assert got == counts
    fifth = BomLine.objects.get(bom_revision=r, role_id="EXTRA_LEATHER", display_order=5)
    assert bom.display_label(fifth.role, fifth.display_order) == "خرجکار ۵"  # noqa: RUF001 - Persian text
    assert not bom.validate_bom_revision(engo.caller, r.pk)
    wrote("engineering.bom_revision.create", "engineering.bom_revision.created")
    wrote("engineering.bom_revision.change", "engineering.bom_revision.content_changed")


def test_bom_unknown_values_block_submission_one_reason_each(ppl: dict[str, Who]) -> None:
    engo = ppl["engo"]
    _s, sr = chain()
    area, _ = _units()
    m = f.material(area)
    r = bom.create_bom_revision(engo.caller, style_revision_id=sr.pk)
    root = BomNode.objects.get(bom_revision=r, parent_node__isnull=True)
    refused(
        lambda: bom.submit_bom_revision(
            engo.caller, r.pk, expected_version=_fresh(BomRevision, r).row_version
        ),
        "BOM_EMPTY",
    )
    cases = {
        "BOM_QUANTITY_UNKNOWN": _line_kw(m, area, net_qty=None),
        "WASTE_SOURCE_UNKNOWN": _line_kw(m, area, waste_source="UNKNOWN", waste_rate=None, waste_reason=""),
        "BOM_LINE_UNRESOLVED": _line_kw(m, area, material_code="", material_text="متن ناشناخته ساختگی"),
        "BOM_MATERIAL_CODE_NAME_CONFLICT": _line_kw(m, area, material_text="نام دیگر ساختگی"),
    }
    ids = {}
    for reason, kw in cases.items():
        r = _fresh(BomRevision, r)
        ids[reason] = bom.add_line(
            engo.caller, r.pk, expected_version=r.row_version, node_id=root.pk, role_code="LINING", **kw
        ).pk
    exc = refused(
        lambda: bom.submit_bom_revision(
            engo.caller, r.pk, expected_version=_fresh(BomRevision, r).row_version
        ),
        "BOM_QUANTITY_UNKNOWN",
    )
    codes = {(e.field, e.code) for e in exc.errors}
    for reason, line_id in ids.items():
        assert (str(line_id), reason) in codes, reason
    ln = BomLine.objects.get(pk=ids["BOM_QUANTITY_UNKNOWN"])
    assert ln.net_qty is None  # NULL = unknown, never 0
    refused(lambda: bom.aggregate_bom(engo.caller, r.pk), "BOM_QUANTITY_UNKNOWN")
    # a quantity needs its unit; a LINE waste needs its reason; no float
    r = _fresh(BomRevision, r)
    refused(
        lambda: bom.add_line(
            engo.caller,
            r.pk,
            expected_version=r.row_version,
            node_id=root.pk,
            role_code="LINING",
            **_line_kw(m, area, qty_uom=None),
        ),
        "REQUIRED",
    )
    refused(
        lambda: bom.add_line(
            engo.caller,
            r.pk,
            expected_version=r.row_version,
            node_id=root.pk,
            role_code="LINING",
            **_line_kw(m, area, waste_reason=""),
        ),
        "REQUIRED",
    )
    refused(
        lambda: bom.add_line(
            engo.caller,
            r.pk,
            expected_version=r.row_version,
            node_id=root.pk,
            role_code="LINING",
            **_line_kw(m, area, net_qty=0.5),
        ),
        "QUANTITY_FORMAT",
    )
    refused(
        lambda: bom.add_line(
            engo.caller,
            r.pk,
            expected_version=r.row_version - 1,
            node_id=root.pk,
            role_code="LINING",
            **_line_kw(m, area),
        ),
        code="VERSION_CONFLICT",
    )


def test_bom_waste_rule_source_needs_an_approved_rule_dec031(ppl: dict[str, Who]) -> None:
    engo, enga = ppl["engo"], ppl["enga"]
    _s, sr = chain()
    area, _ = _units()
    m = f.material(area)
    rule = WasteRule.objects.create(scope_kind="ROLE", role_id="LINING", created_by=engo.user)
    r = bom.create_bom_revision(engo.caller, style_revision_id=sr.pk)
    root = BomNode.objects.get(bom_revision=r, parent_node__isnull=True)
    refused(
        lambda: bom.add_line(
            engo.caller,
            r.pk,
            expected_version=r.row_version,
            node_id=root.pk,
            role_code="LINING",
            **_line_kw(m, area, waste_source="RULE", waste_rate=None, waste_reason=""),
        ),
        "REQUIRED",
    )
    rr = WasteRuleRevision.objects.create(
        waste_rule=rule, revision_no=1, waste_rate=D("0.05"), reason="synthetic", created_by=engo.user
    )
    refused(
        lambda: bom.add_line(
            engo.caller,
            r.pk,
            expected_version=r.row_version,
            node_id=root.pk,
            role_code="LINING",
            **_line_kw(
                m, area, waste_source="RULE", waste_rate=None, waste_reason="", waste_rule_revision_id=rr.pk
            ),
        ),
        "WASTE_VALUE_NOT_APPROVED",
    )
    refused(lambda: bom.approve_waste_rule_revision(enga.caller, rr.pk), "WASTE_RULE_NOT_APPROVED")
    refused(lambda: bom.apply_bom_import(enga.caller, uuid.uuid4()), "BOM_IMPORT_MAPPING_NOT_APPROVED")


def test_bom_sod_supersede_and_copy_lineage_dec078(ppl: dict[str, Who]) -> None:
    engo, enga = ppl["engo"], ppl["enga"]
    _s, sr = chain()
    both = holder("engineering_officer", "engineering_approver")
    area, _ = _units()
    m = f.material(area)
    r = bom.create_bom_revision(both.caller, style_revision_id=sr.pk)
    refused(lambda: bom.create_bom_revision(engo.caller, style_revision_id=sr.pk), "OPEN_REVISION_EXISTS")
    root = BomNode.objects.get(bom_revision=r, parent_node__isnull=True)
    bom.add_line(
        both.caller,
        r.pk,
        expected_version=r.row_version,
        node_id=root.pk,
        role_code="LINING",
        **_line_kw(m, area),
    )
    r = bom.submit_bom_revision(both.caller, r.pk, expected_version=_fresh(BomRevision, r).row_version)
    refused(
        lambda: bom.decide_bom_revision(both.caller, r.pk, approve=True, expected_version=r.row_version),
        "APPROVER_IS_MAKER",
    )
    v1 = bom.decide_bom_revision(enga.caller, r.pk, approve=True, expected_version=r.row_version)
    assert v1.status == "APPROVED"
    refused(
        lambda: bom.add_line(
            engo.caller,
            v1.pk,
            expected_version=v1.row_version,
            node_id=root.pk,
            role_code="LINING",
            **_line_kw(m, area),
        ),
        "REVISION_IMMUTABLE",
    )
    refused(
        lambda: bom.create_bom_revision(
            engo.caller, style_revision_id=sr.pk, copy_from_bom_revision_id=v1.pk
        ),
        "REQUIRED",
    )
    v2 = bom.create_bom_revision(
        engo.caller, style_revision_id=sr.pk, copy_from_bom_revision_id=v1.pk, change_reason="synthetic ECR"
    )
    assert (v2.revision_no, v2.parent_revision_id, v2.copied_from_bom_revision_id) == (2, v1.pk, v1.pk)
    assert BomLine.objects.filter(bom_revision=v2).count() == 1
    v2 = bom.submit_bom_revision(engo.caller, v2.pk, expected_version=_fresh(BomRevision, v2).row_version)
    v2 = bom.decide_bom_revision(enga.caller, v2.pk, approve=True, expected_version=v2.row_version)
    assert _fresh(BomRevision, v1).status == "SUPERSEDED" and v2.status == "APPROVED"
    wrote("engineering.bom_revision.supersede", "engineering.bom_revision.superseded")
    wrote("engineering.bom_revision.approve", "engineering.bom_revision.approved")


def test_bom02_multilevel_aggregate_through_the_engine(ppl: dict[str, Who]) -> None:
    """PRODUCT -> ASSEMBLY x2 -> PART x3 with a line of 0.5 (waste 0.1) plus a root line of 1:
    net = 2 x 3 x 0.5 + 1 = 4.0; gross = 3 x 1.1 + 1 x 1.1 = 4.4; for 5 units x5."""
    engo = ppl["engo"]
    _s, sr = chain()
    area, _ = _units()
    m = f.material(area)
    r = bom.create_bom_revision(engo.caller, style_revision_id=sr.pk)
    root = BomNode.objects.get(bom_revision=r, parent_node__isnull=True)
    asm = bom.add_node(
        engo.caller,
        r.pk,
        expected_version=_fresh(BomRevision, r).row_version,
        parent_node_id=root.pk,
        node_kind="ASSEMBLY",
        name_fa="مجموعه ساختگی",
        qty_per_parent="2",
        qty_uom=area.code,
    )
    part = bom.add_node(
        engo.caller,
        r.pk,
        expected_version=_fresh(BomRevision, r).row_version,
        parent_node_id=asm.pk,
        node_kind="PART",
        name_fa="قطعه ساختگی",
        qty_per_parent="3",
        qty_uom=area.code,
    )
    refused(
        lambda: bom.add_node(
            engo.caller,
            r.pk,
            expected_version=_fresh(BomRevision, r).row_version,
            parent_node_id=part.pk,
            node_kind="PART",
            name_fa="x",
            qty_per_parent="1",
            qty_uom=area.code,
        ),
        "BOM_TREE_INVALID",
    )
    refused(
        lambda: bom.add_node(
            engo.caller,
            r.pk,
            expected_version=_fresh(BomRevision, r).row_version,
            parent_node_id=root.pk,
            node_kind="ASSEMBLY",
            name_fa="x",
            qty_per_parent="1",
            qty_uom=area.code,
            cut_qty_per_unit=2,
        ),
        "BOM_TREE_INVALID",  # a PART-only field on an assembly
    )
    bom.add_line(
        engo.caller,
        r.pk,
        expected_version=_fresh(BomRevision, r).row_version,
        node_id=part.pk,
        role_code="LINING",
        **_line_kw(m, area),
    )
    bom.add_line(
        engo.caller,
        r.pk,
        expected_version=_fresh(BomRevision, r).row_version,
        node_id=root.pk,
        role_code="LINING",
        **_line_kw(m, area, net_qty="1"),
    )
    (row,) = bom.aggregate_bom(engo.caller, r.pk)
    assert (row["net_total"], row["gross_total"], row["line_count"]) == ("4", "4.4", 2)
    (five,) = bom.aggregate_bom(engo.caller, r.pk, multiplier="5")
    assert (five["net_total"], five["gross_total"]) == ("20", "22")


# ---------------------------------------------------------------------------------------------- OPC
def test_opc_graph_cycle_parallel_wait_and_resources(ppl: dict[str, Who]) -> None:
    engo = ppl["engo"]
    _s, sr = chain()
    r, (a, b, c, d) = _opc_with_ops(ppl, sr, ("10", "20", "30", "40"))
    assert r.opc_no.startswith("OP-")
    for pred, succ in ((a, b), (a, c), (b, d), (c, d)):
        r = _fresh(OpcRevision, r)
        opc.add_dependency(
            engo.caller, r.pk, predecessor_id=pred.pk, successor_id=succ.pk, expected_version=r.row_version
        )
    r = _fresh(OpcRevision, r)
    refused(
        lambda: opc.add_dependency(
            engo.caller, r.pk, predecessor_id=d.pk, successor_id=a.pk, expected_version=r.row_version
        ),
        "OPC_DEPENDENCY_CYCLE",
    )
    refused(
        lambda: opc.add_dependency(
            engo.caller, r.pk, predecessor_id=a.pk, successor_id=a.pk, expected_version=r.row_version
        ),
        "OPC_DEPENDENCY_CYCLE",
    )
    report = opc.validate_opc_graph(engo.caller, r.pk)
    assert report["cycle"] == [] and report["problems"] == []
    assert [sorted(level) for level in report["levels"]] == [
        [str(a.pk)],
        sorted([str(b.pk), str(c.pk)]),
        [str(d.pk)],
    ]
    refused(
        lambda: opc.add_operation(
            engo.caller,
            r.pk,
            expected_version=r.row_version,
            seq_label="50",
            title_fa="انتظار ساختگی",
            op_kind="WAIT",
            min_persons=1,
            max_persons=1,
        ),
        "WAIT_HAS_PERSONS",
    )
    w = opc.add_operation(
        engo.caller,
        r.pk,
        expected_version=r.row_version,
        seq_label="50",
        title_fa="انتظار ساختگی",
        op_kind="WAIT",
    )
    assert (w.min_persons, w.max_persons) == (0, 0)
    rc1 = opc.create_resource_class(
        engo.caller, kind="SKILL", code=f"SYN_SKILL_{uuid.uuid4().hex[:6].upper()}", label_fa="مهارت ساختگی"
    )
    rc2 = opc.create_resource_class(
        engo.caller,
        kind="MACHINE_CLASS",
        code=f"SYN_MC_{uuid.uuid4().hex[:6].upper()}",
        label_fa="ماشین ساختگی",
    )
    for rc in (rc1, rc2):
        r = _fresh(OpcRevision, r)
        opc.add_resource_requirement(
            engo.caller,
            r.pk,
            expected_version=r.row_version,
            operation_id=b.pk,
            resource_class_id=rc.pk,
            concurrent=True,
        )
    from platform_core.engineering.opc_models import OpcResourceRequirement

    assert OpcResourceRequirement.objects.filter(operation=b).count() == 2
    tpl = OperationTemplate.objects.create(
        revision_no=1,
        operation_code="SYN-990",  # synthetic code outside the real BAG- / SHOE- range
        family="BAG",
        title_fa="الگوی ساختگی",
        op_kind="MANUAL",
        provenance_tag="PROPOSED",
        created_by=engo.user,
    )
    refused(lambda: opc.approve_operation_template(ppl["enga"].caller, uuid.uuid4()), code="NOT_FOUND")
    refused(lambda: opc.approve_operation_template(ppl["enga"].caller, tpl.pk), "TEMPLATE_APPROVAL_CLOSED")
    wrote("engineering.opc_revision.change", "engineering.opc_revision.content_changed")


def test_opc_submit_approve_guards_and_shoe_route_confirmation(ppl: dict[str, Who]) -> None:
    engo, enga = ppl["engo"], ppl["enga"]
    _s, sr = chain()
    empty = opc.create_opc_revision(engo.caller, style_revision_id=sr.pk)
    refused(
        lambda: opc.submit_opc_revision(engo.caller, empty.pk, expected_version=empty.row_version),
        "OPC_EMPTY",
    )
    _s2, shoe_sr = chain(uom="PAIR")
    r, _ops = _opc_with_ops(ppl, shoe_sr)
    assert r.output_uom_id == "PAIR"
    r = opc.submit_opc_revision(engo.caller, r.pk, expected_version=r.row_version)
    refused(
        lambda: opc.decide_opc_revision(enga.caller, r.pk, approve=True, expected_version=r.row_version),
        "SHOE_ROUTE_NOT_CONFIRMED",
    )
    refused(
        lambda: opc.decide_opc_revision(
            engo.caller, r.pk, approve=True, expected_version=r.row_version, shoe_route_confirmed=True
        ),
        code="ACCESS_DENIED",
    )
    r = opc.decide_opc_revision(
        enga.caller, r.pk, approve=True, expected_version=r.row_version, shoe_route_confirmed=True
    )
    assert r.status == "APPROVED"
    wrote("engineering.opc_revision.approve", "engineering.opc_revision.approved")


# ---------------------------------------------------------------------------------------------- time
def _study(ppl: dict[str, Who], sr: Any | None = None) -> tuple[Any, Any, Any]:
    if sr is None:
        _s, sr = chain()
    r, (op, _b) = _opc_with_ops(ppl, sr)
    st = time_study.create_study(
        ppl["engo"].caller,
        opc_operation_id=op.pk,
        purpose="مطالعه ساختگی",
        observation_type="REPETITIVE_UNIT",
        observer_ids=[ppl["tso"].user.pk],
    )
    st = time_study.start_study(ppl["engo"].caller, st.pk, expected_version=st.row_version)
    return r, op, st


def _rec(who: Who, st: Any, key: uuid.UUID | None = None, minutes: int = 0, **over: Any) -> tuple[Any, bool]:
    kw: dict[str, Any] = {
        "idempotency_key": key or uuid.uuid4(),
        "observation_kind": "REPETITIVE_UNIT",
        "start_utc": T0 + dt.timedelta(minutes=minutes),
        "end_utc": T0 + dt.timedelta(minutes=minutes, seconds=60),
        "quantity_input": "2",
        "quantity_good": "2",
        "quantity_scrap": "0",
        "person_active_seconds": ["50", "40"],
        "machine_busy_seconds": "30",
    }
    kw.update(over)
    return time_study.record_observation(who.caller, st.pk, **kw)


def test_time_observations_append_only_idempotent_no_identity(ppl: dict[str, Who]) -> None:
    tso, tso2, enga = ppl["tso"], ppl["tso2"], ppl["enga"]
    _r, op, st = _study(ppl)
    refused(
        lambda: time_study.create_study(
            ppl["engo"].caller,
            opc_operation_id=op.pk,
            purpose="مطالعه ساختگی",
            observation_type="REPETITIVE_UNIT",
            resource_config={"operator_name": "x"},
        ),
        "OBSERVATION_IDENTITY_FORBIDDEN",
    )
    key = uuid.uuid4()
    o, created = _rec(tso, st, key)
    again, created2 = _rec(tso, st, key)
    assert created and not created2 and again.pk == o.pk
    refused(lambda: _rec(tso, st, key, quantity_good="1"), "IDEMPOTENCY_PAYLOAD_MISMATCH")
    refused(lambda: _rec(tso2, st), "OBSERVER_NOT_OF_STUDY")
    refused(lambda: _rec(tso, st, observation_kind="WAIT"), "WAIT_HAS_PERSONS")
    assert o.operator_count == 2 and not hasattr(o, "operator_id")
    corrected = time_study.effective_values(o).correctable()
    corrected["quantity_good"] = "1"
    corrected["quantity_scrap"] = "1"
    c, made = time_study.correct_observation(
        tso.caller, o.pk, idempotency_key=uuid.uuid4(), corrected=corrected, reason="synthetic typo"
    )
    assert made and c.sequence_no == 1
    assert _fresh(TimeObservation, o).quantity_good == D(2)  # the raw row never changes
    assert time_study.effective_values(_fresh(TimeObservation, o)).quantity_good == D(1)
    assert TimeObservationCorrection.objects.filter(observation=o).count() == 1
    o = time_study.flag_anomaly(
        tso.caller,
        o.pk,
        reason="synthetic anomaly",
        expected_version=_fresh(TimeObservation, o).row_version,
        request_exclusion=True,
    )
    both = holder("time_study_observer", "engineering_approver")
    refused(
        lambda: time_study.decide_exclusion(
            tso.caller, o.pk, approve=True, reason="synthetic decision", expected_version=o.row_version
        ),
        code="ACCESS_DENIED",
    )
    o = time_study.decide_exclusion(
        enga.caller, o.pk, approve=True, reason="synthetic outlier", expected_version=o.row_version
    )
    assert o.exclusion == "APPROVED"
    _r2, _op2, st2 = _study({**ppl, "tso": both})
    o2, _ = _rec(both, st2)
    o2 = time_study.flag_anomaly(
        both.caller, o2.pk, reason="synthetic", expected_version=o2.row_version, request_exclusion=True
    )
    refused(
        lambda: time_study.decide_exclusion(
            both.caller, o2.pk, approve=True, reason="synthetic decision", expected_version=o2.row_version
        ),
        "DECIDER_IS_OBSERVER",
    )
    wrote("engineering.time_observation.record", "engineering.time_observation.recorded")
    wrote("engineering.time_observation.correct", "engineering.time_observation.corrected")


def _approved_policy(maker: Any, approver: Any) -> TimePolicy:
    """The APPROVED policy (factory row) = the signed DEC-011 sheet; re-used when one is APPROVED already."""
    existing = TimePolicy.objects.filter(status="APPROVED").first()
    if existing is not None and time_standards.policy_is_implemented(existing):
        return existing
    TimePolicy.objects.filter(status="APPROVED").update(status="SUPERSEDED")
    n = TimePolicy.objects.count() + 1
    p = TimePolicy.objects.create(
        revision_no=n,
        created_by=maker,
        change_reason="" if n == 1 else "synthetic revision",
        **sheet_policy_fields(),
    )
    out: TimePolicy = f.decide(TimePolicy, p, maker, approver)
    return out


def test_time_standard_draft_approve_publish_and_resolution(
    ppl: dict[str, Who], monkeypatch: pytest.MonkeyPatch
) -> None:
    """DEC-011 signed sheet end to end: 3 measurements of 3 operators, median, seated allowance 5 % on the
    person time, the head of engineering approves, planning (planning_manager) publishes - not the production
    manager."""
    engo, enga, pm, plm, tso = ppl["engo"], ppl["enga"], ppl["pm"], ppl["plm"], ppl["tso"]
    _s, sr = chain()
    r, op, st = _study(ppl, sr)
    refused(
        lambda: time_standards.draft_standard(
            engo.caller, study_id=st.pk, method_key="SYN", allowance_class="SEATED"
        ),
        "STUDY_NOT_CLOSED",
    )
    for i in range(3):
        _rec(tso, st, minutes=i, person_active_seconds=[str(60 - 10 * i)], operator_no=i + 1)
    st = time_study.close_study(engo.caller, st.pk, expected_version=_fresh(type(st), st).row_version)
    refused(lambda: _rec(tso, st), "STUDY_NOT_COLLECTING")
    refused(
        lambda: time_standards.draft_standard(engo.caller, study_id=st.pk, method_key="SYN"),
        "REQUIRED",
    )
    s = time_standards.draft_standard(engo.caller, study_id=st.pk, method_key="SYN", allowance_class="SEATED")
    assert s.standard_no.startswith("ST-") and s.status == "DRAFT" and s.basis == "MEASURED"
    # basic = median(60, 50, 40) s / 60 / 2 units = 0.41666..; standard = basic x 1.05 (seated) = 0.4375
    assert s.statistics["person_min_per_unit"]["median"] == "0.4167"
    assert s.std_person_min_per_unit == D("0.4375")
    assert s.allowance_class == "SEATED" and s.allowance_fraction == D("0.05")
    # machine time keeps the basic median (30 s / 2 units = 0.25 min): the allowance is on the person time
    assert s.std_machine_min_per_unit == D("0.2500")
    assert s.wait_calendar_min is None  # not measured = unknown, never 0 (TIME-02)

    def resolve() -> Any:
        return time_standards.resolve_time_standard(
            engo.caller, style_revision_id=sr.pk, opc_operation_id=op.pk
        )

    refused(resolve, "NO_APPROVED_STANDARD")  # TC18 / TIME-01: never 0, never a family average
    s = time_standards.submit_standard(engo.caller, s.pk, expected_version=s.row_version)
    refused(
        lambda: time_standards.decide_standard(
            engo.caller, s.pk, approve=True, expected_version=s.row_version
        ),
        code="ACCESS_DENIED",
    )
    # the gate is the reviewed registry line: without DEC-011 approval closes again (RULE_NOT_APPROVED)
    from types import MappingProxyType

    from platform_core.engine import rules

    without = {k: v for k, v in rules.APPROVED_RULE_DECISIONS.items() if k != "DEC-011"}
    monkeypatch.setattr(rules, "APPROVED_RULE_DECISIONS", MappingProxyType(without))
    refused(
        lambda: time_standards.decide_standard(
            enga.caller, s.pk, approve=True, expected_version=s.row_version
        ),
        "TIME_METHOD_NOT_APPROVED",
    )
    monkeypatch.undo()
    assert time_standards.method_sheet_signed()
    refused(  # signed sheet, but the approval names no approved policy
        lambda: time_standards.decide_standard(
            enga.caller, s.pk, approve=True, expected_version=s.row_version
        ),
        "TIME_POLICY_NOT_APPROVED",
    )
    policy = _approved_policy(engo.user, ppl["enga2"].user)
    s = time_standards.decide_standard(
        enga.caller, s.pk, approve=True, expected_version=s.row_version, policy_revision_id=policy.pk
    )
    assert s.status == "APPROVED"
    refused(resolve, "NO_APPROVED_STANDARD")  # approved is not published
    refused(
        lambda: time_standards.publish_standard(plm.caller, s.pk, expected_version=s.row_version),
        "OPC_NOT_APPROVED",
    )
    _approve_opc(ppl, r)
    s = _fresh(type(s), s)
    for other in (enga, pm):  # the approver and the production manager (matrix v6.3) never publish
        refused(
            partial(time_standards.publish_standard, other.caller, s.pk, expected_version=s.row_version),
            code="ACCESS_DENIED",
        )
    s = time_standards.publish_standard(plm.caller, s.pk, expected_version=s.row_version)
    got = resolve()
    assert got.standard_id == s.pk and got.person_min_per_unit == D("0.4375") and got.basis == "MEASURED"
    assert not hasattr(got, "total")  # TIME-02: four / five durations, never summed
    wrote("engineering.time_standard.publish", "engineering.time_standard.published")


def test_time_policy_must_equal_the_signed_method_sheet(ppl: dict[str, Who]) -> None:
    """DEC-011 items 2-4 and 8 as data: a rating other than UNRATED is refused at once; a policy that differs
    from the signed sheet is refused at creation (never stored, never blocks the sheet); the sheet itself is
    approved by another person."""
    engo, enga = ppl["engo"], ppl["enga"]
    TimePolicy.objects.filter(status__in=("DRAFT", "SUBMITTED")).update(status="SUBMITTED")
    TimePolicy.objects.filter(status="SUBMITTED").update(status="REJECTED")  # factory: no open draft
    sheet = sheet_policy_fields()
    reason = "synthetic revision"
    for rating in ("WESTINGHOUSE", "100%", "RATED"):
        refused(
            partial(
                time_standards.create_time_policy,
                engo.caller,
                **{**sheet, "rating_method": rating},
                change_reason=reason,
            ),
            "RATING_NOT_ALLOWED",
        )
    bad_rows = [{"condition": "SEATED", "fraction": "0.10"}, *sheet["allowance_rows"][1:]]
    for field, value in (
        ("allowance_rows", bad_rows),
        ("sampling_rule", {"min_valid_measurements": 2, "min_distinct_operators": 3}),
        ("centre_method", "TRIMMED_MEAN"),
        ("allowance_basis", "PCT_OF_STANDARD"),
        ("impact_rules", {"restudy_on": ["METHOD"], "no_restudy_on": ["MATERIAL"]}),
        ("decision_id", "DEC-012"),
    ):
        e = refused(
            partial(
                time_standards.create_time_policy,
                engo.caller,
                **{**sheet, field: value},
                change_reason=reason,
            ),
            "TIME_METHOD_NOT_APPROVED",
        )
        assert e.errors[0].field == f"policy.{field}"
    assert not TimePolicy.objects.filter(status="DRAFT").exists()  # nothing stored, nothing blocks the sheet
    p = time_standards.create_time_policy(engo.caller, **sheet, change_reason=reason)
    p = time_standards.submit_time_policy(engo.caller, p.pk, expected_version=p.row_version)
    refused(
        lambda: time_standards.decide_time_policy(
            engo.caller, p.pk, approve=True, expected_version=p.row_version
        ),
        code="ACCESS_DENIED",
    )
    p = time_standards.decide_time_policy(enga.caller, p.pk, approve=True, expected_version=p.row_version)
    assert p.status == "APPROVED" and time_standards.policy_is_implemented(p)
    assert TimePolicy.objects.filter(status="APPROVED").count() == 1  # the previous one is superseded
    wrote("engineering.time_policy.approve", "engineering.time_policy.approved")


# ---------------------------------------------------------------------------------------------- release
def _approved_package(ppl: dict[str, Who], sr: Any, items: tuple[Any, Any] | None = None) -> TechnicalPackage:
    """An APPROVED package of ``sr``; ``items`` = (pattern DXF, die revision) of an earlier package."""
    engo, enga2 = ppl["engo"], ppl["enga2"]
    if items is None:
        art = f3.dxf_artifact(engo.user, purpose="PATTERN", style_revision=sr)
        from platform_core.engineering.models import DxfArtifact

        DxfArtifact.objects.filter(pk=art.pk).update(
            status="CURRENT_APPROVED", approved_by=enga2.user, approved_at=Now()
        )
        _d, drev = f3.approved_die(engo.user, enga2.user)
    else:
        art, drev = items
    pkg = packages.create_package(engo.caller, style_revision_id=sr.pk)
    for kind, ref in (("PATTERN_DXF", art.pk), ("DIE_REVISION", drev.pk)):
        pkg = _fresh(TechnicalPackage, pkg)
        packages.add_package_item(
            engo.caller, pkg.pk, item_kind=kind, ref_id=ref, expected_version=pkg.row_version
        )
    pkg = packages.submit_package(
        engo.caller, pkg.pk, expected_version=_fresh(TechnicalPackage, pkg).row_version
    )
    return packages.decide_package(enga2.caller, pkg.pk, approve=True, expected_version=pkg.row_version)


def _problem_codes(exc: AleekhanError) -> set[str]:
    return {e.code for e in exc.errors}


def test_release_refused_without_an_approved_bom(ppl: dict[str, Who]) -> None:
    _s, sr = chain()
    pkg = _approved_package(ppl, sr)
    r, _ = _opc_with_ops(ppl, sr)
    _approve_opc(ppl, r)
    exc = refused(
        lambda: release.release_technical_package(
            ppl["enga"].caller, pkg.pk, expected_version=pkg.row_version
        ),
        "RELEASE_HAS_PROBLEMS",
    )
    assert "NO_APPROVED_BOM" in _problem_codes(exc)


def test_release_refused_without_an_approved_opc(ppl: dict[str, Who]) -> None:
    _s, sr = chain()
    pkg = _approved_package(ppl, sr)
    _approved_bom(ppl, sr)
    exc = refused(
        lambda: release.release_technical_package(
            ppl["enga"].caller, pkg.pk, expected_version=pkg.row_version
        ),
        "RELEASE_HAS_PROBLEMS",
    )
    assert "NO_APPROVED_OPC" in _problem_codes(exc)


def test_release_refused_when_the_bom_waste_is_unknown(ppl: dict[str, Who]) -> None:
    """An APPROVED BOM whose waste became UNKNOWN is impossible through the engine; the guard is checked
    against a row forced by the test DB owner (TEST-ONLY trigger bypass) to prove the check exists."""
    _s, sr = chain()
    pkg = _approved_package(ppl, sr)
    b = _approved_bom(ppl, sr)
    r, _ = _opc_with_ops(ppl, sr)
    _approve_opc(ppl, r)
    with connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute("ALTER TABLE engineering_bom_line DISABLE TRIGGER USER")
        try:
            BomLine.objects.filter(bom_revision=b).update(
                waste_source="UNKNOWN", waste_rate=None, waste_reason=""
            )
        finally:
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
            cur.execute("ALTER TABLE engineering_bom_line ENABLE TRIGGER USER")
    exc = refused(
        lambda: release.release_technical_package(
            ppl["enga"].caller, pkg.pk, expected_version=pkg.row_version
        ),
        "RELEASE_HAS_PROBLEMS",
    )
    assert "WASTE_SOURCE_UNKNOWN" in _problem_codes(exc)


def test_release_refused_when_a_time_value_is_not_published_and_allowed_without_one(
    ppl: dict[str, Who],
) -> None:
    engo, enga, tso = ppl["engo"], ppl["enga"], ppl["tso"]
    _s, sr = chain()
    pkg = _approved_package(ppl, sr)
    _approved_bom(ppl, sr)
    r, op, st = _study(ppl, sr)
    _rec(tso, st)
    st = time_study.close_study(engo.caller, st.pk, expected_version=_fresh(type(st), st).row_version)
    r = _approve_opc(ppl, r)
    entries = release.release_time_view(r)
    assert all(not e.shows_value for e in entries)  # a draft / approved standard is never a release value
    view = release.check_release(engo.caller, pkg.pk)
    assert view["problems"] == [] and {e["status"] for e in view["time_view"]} == {"NO_APPROVED_STANDARD"}
    refused(
        lambda: release.release_technical_package(engo.caller, pkg.pk, expected_version=pkg.row_version),
        code="ACCESS_DENIED",
    )
    assert release.time_entry_problems([release.TimeEntry(str(op.pk), "s", "APPROVED", True)]) == [
        (str(op.pk), "TIME_VALUE_NOT_PUBLISHED")
    ]
    pkg = release.release_technical_package(
        enga.caller, pkg.pk, expected_version=_fresh(TechnicalPackage, pkg).row_version
    )
    assert pkg.status == "RELEASED" and pkg.released_by_id == enga.user.pk
    wrote("engineering.package.release", "engineering.package.released")


def test_release_refused_for_the_package_maker(ppl: dict[str, Who]) -> None:
    _s, sr = chain()
    maker = holder("engineering_officer", "engineering_approver")
    pkg = _approved_package({**ppl, "engo": maker}, sr)
    refused(
        lambda: release.release_technical_package(maker.caller, pkg.pk, expected_version=pkg.row_version),
        "APPROVER_IS_MAKER",
    )


# ---------------------------------------------------------------------------------------------- sheet
def test_production_sheet_only_for_a_released_package_hash_and_supersede(ppl: dict[str, Who]) -> None:
    po, enga, engo = ppl["po"], ppl["enga"], ppl["engo"]
    order = confirmed_order(holder("commercial_officer"), holder("planning_officer"))
    serial = Serial.objects.filter(customer_id=order.customer_id).order_by("serial_value").first()
    assert serial is not None
    sr = serial.style_revision
    refused(
        lambda: production_sheets.issue_production_sheet(po.caller, serial.pk, form_code="PRD-SYN"),
        "PACKAGE_NOT_RELEASED",
    )
    pkg = _approved_package(ppl, sr)
    _approved_bom(ppl, sr)
    r, _ = _opc_with_ops(ppl, sr)
    _approve_opc(ppl, r)
    release.release_technical_package(
        enga.caller, pkg.pk, expected_version=_fresh(TechnicalPackage, pkg).row_version
    )
    refused(
        lambda: production_sheets.issue_production_sheet(engo.caller, serial.pk, form_code="PRD-SYN"),
        code="ACCESS_DENIED",
    )
    sheet, created = production_sheets.issue_production_sheet(po.caller, serial.pk, form_code="PRD-SYN")
    assert created and sheet.sheet_no.startswith("PS-") and sheet.sheet_revision == 1
    assert production_sheets.verify_production_sheet(sheet)
    assert sheet.header["serial_number"] == serial.serial_number and sheet.cut_rows and sheet.material_rows
    same, created2 = production_sheets.issue_production_sheet(po.caller, serial.pk, form_code="PRD-SYN")
    assert not created2 and same.pk == sheet.pk  # same content: idempotent
    sheet2, created3 = production_sheets.issue_production_sheet(po.caller, serial.pk, form_code="PRD-SYN-2")
    assert created3 and sheet2.sheet_revision == 2
    assert _fresh(ProductionSheet, sheet).status == "SUPERSEDED"
    wrote("engineering.production_sheet.issue", "engineering.production_sheet.issued")
    wrote("engineering.production_sheet.supersede", "engineering.production_sheet.superseded")


# ---------------------------------------------------------------------------------------------- REV-0431
@contextmanager
def db_refused(rule: str) -> Iterator[None]:
    """The statement is refused by the database naming ``rule`` (CHECK or guard trigger)."""
    with pytest.raises(IntegrityError) as exc, transaction.atomic():
        yield
        with connection.cursor() as cur:
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert rule in str(exc.value), str(exc.value)


def _new_bom_revision_from(p: dict[str, Who], b: BomRevision) -> BomRevision:
    r = bom.create_bom_revision(
        p["engo"].caller,
        style_revision_id=b.style_revision_id,
        copy_from_bom_revision_id=b.pk,
        change_reason="synthetic change after release",
    )
    r = bom.submit_bom_revision(p["engo"].caller, r.pk, expected_version=_fresh(BomRevision, r).row_version)
    return bom.decide_bom_revision(p["enga"].caller, r.pk, approve=True, expected_version=r.row_version)


def _new_opc_revision_from(p: dict[str, Who], o: OpcRevision) -> OpcRevision:
    r = opc.create_opc_revision(
        p["engo"].caller,
        style_revision_id=o.style_revision_id,
        copy_from_opc_revision_id=o.pk,
        change_reason="synthetic change after release",
    )
    return _approve_opc(p, r)


def _released_serial_setup(
    ppl: dict[str, Who],
) -> tuple[Serial, TechnicalPackage, BomRevision, OpcRevision]:
    order = confirmed_order(holder("commercial_officer"), holder("planning_officer"))
    serial = Serial.objects.filter(customer_id=order.customer_id).order_by("serial_value").first()
    assert serial is not None
    sr = serial.style_revision
    pkg = _approved_package(ppl, sr)
    b1 = _approved_bom(ppl, sr)
    r, _ = _opc_with_ops(ppl, sr)
    o1 = _approve_opc(ppl, r)
    pkg = release.release_technical_package(
        ppl["enga"].caller, pkg.pk, expected_version=_fresh(TechnicalPackage, pkg).row_version
    )
    return serial, pkg, b1, o1


def test_rev0431_release_pins_bom_opc_and_a_later_approval_does_not_reach_the_sheet(
    ppl: dict[str, Who],
) -> None:
    """Reviewer scenario: release with b1 / o1, then approve b2 (copied from b1) and o2 (copied from o1). The
    package still pins b1 / o1 and the next sheet is built from b1 / o1; only a new release moves to b2 / o2
    (the recommended option: a new revision requires a new release)."""
    po, enga = ppl["po"], ppl["enga"]
    serial, pkg, b1, o1 = _released_serial_setup(ppl)
    assert (pkg.status, pkg.released_bom_revision_id, pkg.released_opc_revision_id) == (
        "RELEASED",
        b1.pk,
        o1.pk,
    )
    released_ev = OutboxEvent.objects.get(event_type="engineering.package.released", payload__id=str(pkg.pk))
    assert released_ev.payload["bom_revision_id"] == str(b1.pk)  # the pin = what the event named
    b2 = _new_bom_revision_from(ppl, b1)
    o2 = _new_opc_revision_from(ppl, o1)
    assert _fresh(BomRevision, b1).status == "SUPERSEDED" and b2.status == "APPROVED"
    assert _fresh(OpcRevision, o1).status == "SUPERSEDED" and o2.status == "APPROVED"
    pkg = _fresh(TechnicalPackage, pkg)
    assert (pkg.status, pkg.released_bom_revision_id, pkg.released_opc_revision_id) == (
        "RELEASED",
        b1.pk,
        o1.pk,
    )
    view = release.check_release(enga.caller, pkg.pk)  # engine read model: pinned vs would-be-released
    assert (view["released_bom_revision_id"], view["released_opc_revision_id"]) == (str(b1.pk), str(o1.pk))
    assert (view["bom_revision_id"], view["opc_revision_id"]) == (str(b2.pk), str(o2.pk))
    preview = production_sheets.preview_production_sheet(po.caller, serial.pk, form_code="PRD-SYN")
    assert preview["header"]["bom_revision_id"] == str(b1.pk)
    sheet, created = production_sheets.issue_production_sheet(po.caller, serial.pk, form_code="PRD-SYN")
    assert created
    assert (sheet.technical_package_id, sheet.bom_revision_id, sheet.opc_revision_id) == (
        pkg.pk,
        b1.pk,
        o1.pk,
    )
    assert sheet.header["bom_revision_id"] == str(b1.pk) and sheet.header["opc_revision_id"] == str(o1.pk)
    assert {r["line_id"] for r in sheet.material_rows} == {
        str(x) for x in BomLine.objects.filter(bom_revision=b1).values_list("pk", flat=True)
    }
    assert production_sheets.verify_production_sheet(sheet)
    # a new release (new package revision) pins b2 / o2; the next sheet follows it and supersedes the old one
    art = PackageItem.objects.get(package=pkg, item_kind="PATTERN_DXF").dxf_artifact
    drev = PackageItem.objects.get(package=pkg, item_kind="DIE_REVISION").die_revision
    p2 = _approved_package(ppl, serial.style_revision, items=(art, drev))
    p2 = release.release_technical_package(
        enga.caller, p2.pk, expected_version=_fresh(TechnicalPackage, p2).row_version
    )
    assert (p2.released_bom_revision_id, p2.released_opc_revision_id) == (b2.pk, o2.pk)
    old = _fresh(TechnicalPackage, pkg)
    assert (old.status, old.released_bom_revision_id) == ("SUPERSEDED", b1.pk)  # pins survive the supersede
    sheet2, created2 = production_sheets.issue_production_sheet(po.caller, serial.pk, form_code="PRD-SYN")
    assert created2 and (sheet2.technical_package_id, sheet2.bom_revision_id) == (p2.pk, b2.pk)
    assert _fresh(ProductionSheet, sheet).status == "SUPERSEDED"


def test_rev0431_issue_refuses_a_released_package_without_pins(ppl: dict[str, Who]) -> None:
    """A RELEASED row without pins cannot exist (CHECK + guard); forced by the test DB owner (TEST-ONLY
    bypass) the engine still refuses the sheet instead of falling back to the APPROVED revisions."""
    po = ppl["po"]
    serial, pkg, _b1, _o1 = _released_serial_setup(ppl)
    with connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute("ALTER TABLE engineering_technical_package DISABLE TRIGGER USER")
        cur.execute(
            "ALTER TABLE engineering_technical_package DROP CONSTRAINT ck_engineering_package_released_pinned"
        )
        try:
            TechnicalPackage.objects.filter(pk=pkg.pk).update(
                released_bom_revision=None, released_opc_revision=None
            )
        finally:
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
            cur.execute("ALTER TABLE engineering_technical_package ENABLE TRIGGER USER")
    refused(
        lambda: production_sheets.issue_production_sheet(po.caller, serial.pk, form_code="PRD-SYN"),
        "PACKAGE_NOT_RELEASED",
    )
    # the dropped CHECK is restored by the test transaction rollback


def test_rev0431_db_guard_pins_are_set_on_release_approved_and_write_once(ppl: dict[str, Who]) -> None:
    enga = ppl["enga"]
    _s, sr = chain()
    pkg = _approved_package(ppl, sr)
    b1 = _approved_bom(ppl, sr)
    r, _ = _opc_with_ops(ppl, sr)
    o1 = _approve_opc(ppl, r)
    b2 = _new_bom_revision_from(ppl, b1)  # b1 SUPERSEDED, b2 APPROVED
    rows = TechnicalPackage.objects.filter(pk=pkg.pk)
    named = {"status": "RELEASED", "released_by": enga.user, "released_at": Now()}
    with db_refused("ck_engineering_package_release_pin_immutable"):  # no pin before the release
        rows.update(released_bom_revision=b2, released_opc_revision=o1)
    with db_refused("ck_engineering_package_released_pinned"):  # a release without pins
        rows.update(**named)
    with db_refused("ck_engineering_package_release_bom_opc"):  # a pin to a SUPERSEDED BOM revision
        rows.update(**named, released_bom_revision=b1, released_opc_revision=o1)
    other_sr = chain()[1]
    ob = _approved_bom(ppl, other_sr)
    with db_refused("ck_engineering_package_release_bom_opc"):  # an APPROVED BOM of another style revision
        rows.update(**named, released_bom_revision=ob, released_opc_revision=o1)
    with db_refused("ck_engineering_package_release_pin_pair"):  # both or none (CHECK, on insert)
        TechnicalPackage.objects.create(
            package_no="SYN-PKG-REV0431",
            style_revision=sr,
            revision_no=99,
            created_by=ppl["engo"].user,
            released_by=enga.user,
            released_at=Now(),
            released_bom_revision=b2,
        )
    with db_refused("ck_engineering_package_release_pin_released"):  # pins only on a released row
        TechnicalPackage.objects.create(
            package_no="SYN-PKG-REV0431",
            style_revision=sr,
            revision_no=99,
            created_by=ppl["engo"].user,
            released_bom_revision=b2,
            released_opc_revision=o1,
        )
    rows.update(
        **named, released_bom_revision=b2, released_opc_revision=o1
    )  # the guard accepts the APPROVED pair
    with db_refused("ck_engineering_package_release_pin_immutable"):
        rows.update(released_bom_revision=b1)
    with db_refused("ck_engineering_package_release_pin_immutable"):
        rows.update(released_opc_revision=None, released_bom_revision=None)


def test_rev0431_db_guard_sheet_uses_the_pinned_revisions(ppl: dict[str, Who]) -> None:
    po = ppl["po"]
    serial, _pkg, b1, o1 = _released_serial_setup(ppl)
    b2 = _new_bom_revision_from(ppl, b1)
    sheet, _ = production_sheets.issue_production_sheet(po.caller, serial.pk, form_code="PRD-SYN")
    assert sheet.bom_revision_id == b1.pk  # SUPERSEDED but pinned: accepted by the DB guard
    kw = {
        "serial": serial,
        "sheet_revision": 99,
        "technical_package_id": sheet.technical_package_id,
        "opc_revision": o1,
        "serial_snapshot_id": sheet.serial_snapshot_id,
        "form_code": "PRD-SYN",
        "header": {},
        "material_rows": [],
        "cut_rows": [],
        "aggregate": {},
        "content_sha256": "0" * 64,
        "issued_by": po.user,
    }
    with db_refused("ck_engineering_production_sheet_released"):  # the APPROVED b2 is not the pinned BOM
        ProductionSheet.objects.create(sheet_no="SYN-PS-REV0431", bom_revision=b2, **kw)


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db")  # transactional; re-seeds the DEC-053 upload types after an earlier flush
def test_rev0431_release_check_locks_the_checked_bom_and_opc_rows() -> None:
    """While a release holds its transaction, the checked BOM / OPC rows are locked: a concurrent supersede
    (which updates that row) cannot slip between the check and the pin."""
    ensure_catalogue()
    ppl = {
        "engo": holder("engineering_officer"),
        "enga": holder("engineering_approver"),
        "enga2": holder("engineering_approver"),
    }
    _s, sr = chain()
    pkg = _approved_package(ppl, sr)
    b1 = _approved_bom(ppl, sr)
    r, _ = _opc_with_ops(ppl, sr)
    o1 = _approve_opc(ppl, r)
    seen: list[str] = []

    def probe(table: str, pk: Any) -> None:
        from django.db import OperationalError, connections

        try:
            with transaction.atomic(), connection.cursor() as cur:
                cur.execute(f"SELECT 1 FROM {table} WHERE id = %s FOR UPDATE NOWAIT", [pk])  # noqa: S608 - fixed names
            seen.append("free")
        except OperationalError:
            seen.append("locked")
        finally:
            connections.close_all()

    with transaction.atomic():
        rc = release.release_check(_fresh(TechnicalPackage, pkg), lock_rows=True)
        assert rc.problems == [] and rc.bom is not None and rc.bom.pk == b1.pk
        for table, pk in (("engineering_bom_revision", b1.pk), ("engineering_opc_revision", o1.pk)):
            t = threading.Thread(target=probe, args=(table, pk))
            t.start()
            t.join()
    assert seen == ["locked", "locked"]
    with transaction.atomic():
        release.release_check(_fresh(TechnicalPackage, pkg))  # the read-only check takes no lock
        t = threading.Thread(target=probe, args=("engineering_bom_revision", b1.pk))
        t.start()
        t.join()
    assert seen[-1] == "free"


# ---------------------------------------------------------------------------------------------- race
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("audit_cleanup")
def test_concurrent_dependency_edits_one_wins_the_other_gets_a_version_conflict() -> None:
    ensure_catalogue()
    engo = holder("engineering_officer")
    _s, sr = chain()
    ppl = {"engo": engo}
    r, (a, b) = _opc_with_ops(ppl, sr)
    c = opc.add_operation(
        engo.caller,
        r.pk,
        expected_version=_fresh(OpcRevision, r).row_version,
        seq_label="30",
        title_fa="ساختگی",
        op_kind="MANUAL",
        min_persons=1,
        max_persons=1,
    )
    version = _fresh(OpcRevision, r).row_version
    barrier = threading.Barrier(2)
    results: list[str] = []

    def worker(pred: Any, succ: Any) -> None:
        from django.db import connections

        try:
            barrier.wait()
            opc.add_dependency(
                engo.caller, r.pk, predecessor_id=pred.pk, successor_id=succ.pk, expected_version=version
            )
            results.append("ok")
        except AleekhanError as exc:
            results.append(str(exc.code))
        finally:
            connections.close_all()

    threads = [threading.Thread(target=worker, args=pair) for pair in ((a, b), (b, c))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == ["VERSION_CONFLICT", "ok"]


# ---------------------------------------------------------------------------------------------- REV-0422
def _decide_excl(who: Who, o: Any, *, approve: bool = True) -> Any:
    o = _fresh(TimeObservation, o)
    return time_study.decide_exclusion(
        who.caller, o.pk, approve=approve, reason="synthetic decision", expected_version=o.row_version
    )


def _request_excl(who: Who, o: Any) -> Any:
    o = _fresh(TimeObservation, o)
    return time_study.flag_anomaly(
        who.caller, o.pk, reason="synthetic anomaly", expected_version=o.row_version, request_exclusion=True
    )


def test_exclusion_is_refused_after_the_study_is_closed_or_cancelled(ppl: dict[str, Who]) -> None:
    """REV-0422 (conservative default, STATE_TRANSITIONS 7.5 note): the included sample set is frozen at
    close. An exclusion decided while COLLECTING changes the live sample hash; its audit row carries it."""
    engo, enga, tso = ppl["engo"], ppl["enga"], ppl["tso"]
    _r, _op, st = _study(ppl)
    o1, _ = _rec(tso, st, minutes=0)
    o2, _ = _rec(tso, st, minutes=1, person_active_seconds=["30"])
    o3, _ = _rec(tso, st, minutes=2, person_active_seconds=["20"])
    before = time_study.evaluate_study(engo.caller, st.pk)["sample_set_sha256"]
    _request_excl(tso, o1)
    assert (
        time_study.evaluate_study(engo.caller, st.pk)["sample_set_sha256"] == before
    )  # a request excludes nothing
    o1 = _decide_excl(enga, o1)
    now = time_study.evaluate_study(engo.caller, st.pk)
    assert o1.exclusion == "APPROVED" and now["included"] == 2 and now["sample_set_sha256"] != before
    audit = AuditEvent.objects.filter(
        action="engineering.time_observation.decide_exclusion", resource_id=str(o1.pk)
    ).get()
    assert audit.after is not None and audit.after["sample_set_sha256"] == now["sample_set_sha256"]
    _request_excl(tso, o2)  # still REQUESTED when the study closes
    st = time_study.close_study(engo.caller, st.pk, expected_version=_fresh(type(st), st).row_version)
    frozen = time_study.evaluate_study(engo.caller, st.pk)["sample_set_sha256"]
    refused(lambda: _decide_excl(enga, o2), "STUDY_CLOSED")
    refused(lambda: _decide_excl(enga, o2, approve=False), "STUDY_CLOSED")
    refused(lambda: _request_excl(tso, o3), "STUDY_CLOSED")
    assert _fresh(TimeObservation, o2).exclusion == "REQUESTED"  # undecided, still included
    assert _fresh(TimeObservation, o3).exclusion == "NONE"
    # a plain anomaly flag changes no sample and stays possible after close
    o3 = _fresh(TimeObservation, o3)
    o3 = time_study.flag_anomaly(tso.caller, o3.pk, reason="synthetic note", expected_version=o3.row_version)
    assert o3.anomaly_flag and o3.exclusion == "NONE"
    assert time_study.evaluate_study(engo.caller, st.pk)["sample_set_sha256"] == frozen
    # cancelled study: STUDY_NOT_COLLECTING
    _r2, _op2, st2 = _study(ppl)
    c1, _ = _rec(tso, st2)
    _request_excl(tso, c1)
    st2 = time_study.cancel_study(
        engo.caller, st2.pk, expected_version=_fresh(type(st2), st2).row_version, reason="synthetic cancel"
    )
    refused(lambda: _decide_excl(enga, c1), "STUDY_NOT_COLLECTING")


def test_standard_approval_is_refused_when_the_included_sample_set_changed(ppl: dict[str, Who]) -> None:
    """REV-0422 regression: the standard stores the hash of the sample it was drafted from; if the included
    set changes afterwards (simulated by the pre-REV-0422 path: an exclusion decided after close, written by
    the test straight to the row), approval is refused as stale; a new draft of the current set passes."""
    engo, enga, tso = ppl["engo"], ppl["enga"], ppl["tso"]
    _s, sr = chain()
    _r, _op, st = _study(ppl, sr)
    obs = [
        _rec(tso, st, minutes=i, person_active_seconds=[str(60 - 10 * i)], operator_no=i + 1)[0]
        for i in range(3)
    ]
    _request_excl(tso, obs[0])
    st = time_study.close_study(engo.caller, st.pk, expected_version=_fresh(type(st), st).row_version)
    s = time_standards.draft_standard(engo.caller, study_id=st.pk, method_key="SYN", allowance_class="SEATED")
    assert s.sample_set_hash == time_study.evaluate_study(engo.caller, st.pk)["sample_set_sha256"]
    assert s.sample_count == 3
    s = time_standards.submit_standard(engo.caller, s.pk, expected_version=s.row_version)
    TimeObservation.objects.filter(pk=obs[0].pk).update(
        exclusion="APPROVED",
        exclusion_decided_by=enga.user,
        exclusion_decided_at=Now(),
        exclusion_reason="synthetic late decision",
    )
    policy = _approved_policy(engo.user, ppl["enga2"].user)
    refused(
        lambda: time_standards.decide_standard(
            enga.caller, s.pk, approve=True, expected_version=s.row_version, policy_revision_id=policy.pk
        ),
        "STANDARD_SAMPLE_STALE",
    )
    assert _fresh(TimeStandard, s).status == "UNDER_REVIEW"
    s = time_standards.decide_standard(
        enga.caller, s.pk, approve=False, expected_version=s.row_version, reason="synthetic stale sample"
    )
    assert s.status == "REJECTED"  # rejecting a stale draft stays possible
    # two included measurements left: a MEASURED standard misses DEC-011 item 1, an ESTIMATE is stored
    refused(
        lambda: time_standards.draft_standard(
            engo.caller,
            study_id=st.pk,
            method_key="SYN",
            allowance_class="SEATED",
            change_reason="synthetic re-draft",
        ),
        "SAMPLE_RULE_NOT_MET",
    )
    s2 = time_standards.draft_standard(
        engo.caller,
        study_id=st.pk,
        method_key="SYN",
        allowance_class="SEATED",
        basis="ESTIMATE",
        change_reason="synthetic re-draft",
    )
    assert s2.sample_count == 2 and s2.sample_set_hash != s.sample_set_hash and s2.basis == "ESTIMATE"
    s2 = time_standards.submit_standard(engo.caller, s2.pk, expected_version=s2.row_version)
    s2 = time_standards.decide_standard(
        enga.caller, s2.pk, approve=True, expected_version=s2.row_version, policy_revision_id=policy.pk
    )
    assert s2.status == "APPROVED"


# ---------------------------------------------------------------------------------------------- events
def emitted(event: str, obj: Any) -> None:
    """The catalogued outbox event ``event`` and its audit row exist for exactly this aggregate."""
    resource, _event = event.rsplit(".", 1)
    rows = OutboxEvent.objects.filter(event_type=event, aggregate_id=str(obj.pk))
    assert rows.exists(), event
    assert all(r.aggregate_type == resource for r in rows), event
    assert AuditEvent.objects.filter(resource_type=resource, resource_id=str(obj.pk)).exists(), event


def test_material_events_proposed_rejected_retired_and_item_status(ppl: dict[str, Who]) -> None:
    pds, enga = ppl["pds"], ppl["enga"]
    a1, a2 = f.uom("AREA"), f.uom("AREA")
    c = units.propose_conversion(pds.caller, from_uom=a1.code, to_uom=a2.code, factor="3", basis_note="syn")
    emitted("material.uom_conversion.proposed", c)
    c = units.decide_conversion(
        enga.caller, c.pk, approve=False, expected_version=c.row_version, reason="synthetic reject"
    )
    assert c.status == "RETIRED"
    emitted("material.uom_conversion.rejected", c)
    k = units.propose_conversion(pds.caller, from_uom=a1.code, to_uom=a2.code, factor="4", basis_note="syn")
    k = units.decide_conversion(enga.caller, k.pk, approve=True, expected_version=k.row_version)
    emitted("material.uom_conversion.approved", k)
    k = units.retire_conversion(enga.caller, k.pk, expected_version=k.row_version, reason="synthetic retire")
    assert k.status == "RETIRED"
    emitted("material.uom_conversion.retired", k)
    refused(lambda: units.convert_quantity(D(1), a1.code, a2.code), "UOM_CONVERSION_NOT_APPROVED")
    m = f.material(a1)
    al = aliases.propose_alias(pds.caller, alias_text="نام ساختگی رد", material_id=m.pk)
    emitted("material.alias.proposed", al)
    al = aliases.decide_alias(
        enga.caller, al.pk, approve=False, expected_version=al.row_version, reason="synthetic reject"
    )
    assert al.status == "REJECTED"
    emitted("material.alias.rejected", al)
    assert m.status == "IMPORTED_UNVERIFIED"
    m = items.transition_material_item(
        RequestContext(Actor.system()), m.pk, target="ACTIVE", reason="synthetic import verify"
    )
    assert m.status == "ACTIVE"
    emitted("material.item.status_changed", m)
    out = OutboxEvent.objects.get(event_type="material.item.status_changed", aggregate_id=str(m.pk))
    assert out.actor_type == "SYSTEM"
    refused(
        lambda: items.transition_material_item(
            RequestContext(Actor.system()), m.pk, target="IMPORTED_UNVERIFIED", reason="synthetic back"
        ),
        "STATE_NOT_ALLOWED",
    )


def test_bom_and_opc_revision_events(ppl: dict[str, Who]) -> None:
    engo, enga = ppl["engo"], ppl["enga"]
    _s, sr = chain()
    area, _ = _units()
    m = f.material(area)
    b = bom.create_bom_revision(engo.caller, style_revision_id=sr.pk)
    emitted("engineering.bom_revision.created", b)
    root = BomNode.objects.get(bom_revision=b, parent_node__isnull=True)
    bom.add_line(
        engo.caller,
        b.pk,
        expected_version=b.row_version,
        node_id=root.pk,
        role_code="LINING",
        **_line_kw(m, area),
    )
    emitted("engineering.bom_revision.content_changed", b)
    b = bom.submit_bom_revision(engo.caller, b.pk, expected_version=_fresh(BomRevision, b).row_version)
    emitted("engineering.bom_revision.submitted", b)
    b = bom.decide_bom_revision(
        enga.caller, b.pk, approve=False, expected_version=b.row_version, reason="synthetic reject"
    )
    assert b.status == "REJECTED"
    emitted("engineering.bom_revision.rejected", b)
    _s2, sr2 = chain()  # a fresh style revision: a second revision of ``sr`` would need a change reason
    v1 = _approved_bom(ppl, sr2)
    emitted("engineering.bom_revision.approved", v1)
    v2 = bom.create_bom_revision(
        engo.caller, style_revision_id=sr2.pk, copy_from_bom_revision_id=v1.pk, change_reason="synthetic ECR"
    )
    v2 = bom.submit_bom_revision(engo.caller, v2.pk, expected_version=_fresh(BomRevision, v2).row_version)
    bom.decide_bom_revision(enga.caller, v2.pk, approve=True, expected_version=v2.row_version)
    emitted("engineering.bom_revision.superseded", v1)

    r, _ops = _opc_with_ops(ppl, sr)
    emitted("engineering.opc_revision.created", r)
    emitted("engineering.opc_revision.content_changed", r)
    r = opc.submit_opc_revision(engo.caller, r.pk, expected_version=r.row_version)
    emitted("engineering.opc_revision.submitted", r)
    r = opc.decide_opc_revision(
        enga.caller, r.pk, approve=False, expected_version=r.row_version, reason="synthetic reject"
    )
    assert r.status == "REJECTED"
    emitted("engineering.opc_revision.rejected", r)
    o1, _ = _opc_with_ops(ppl, sr2)
    o1 = _approve_opc(ppl, o1)
    emitted("engineering.opc_revision.approved", o1)
    o2 = opc.create_opc_revision(
        engo.caller, style_revision_id=sr2.pk, copy_from_opc_revision_id=o1.pk, change_reason="synthetic ECR"
    )
    _approve_opc(ppl, o2)
    assert _fresh(OpcRevision, o1).status == "SUPERSEDED"
    emitted("engineering.opc_revision.superseded", o1)
    rc = opc.create_resource_class(
        engo.caller, kind="SKILL", code=f"SYN_EV_{uuid.uuid4().hex[:6].upper()}", label_fa="مهارت ساختگی"
    )
    emitted("engineering.resource_class.created", rc)


def test_time_study_policy_and_standard_events(ppl: dict[str, Who]) -> None:
    engo, enga, plm, tso = ppl["engo"], ppl["enga"], ppl["plm"], ppl["tso"]
    _s, sr = chain()
    r, op, st = _study(ppl, sr)
    emitted("engineering.time_study.created", st)
    emitted("engineering.time_study.started", st)
    o1, _ = _rec(tso, st, minutes=0, operator_no=1)
    emitted("engineering.time_observation.recorded", o1)
    o2, _ = _rec(tso, st, minutes=1, person_active_seconds=["30"], operator_no=2)
    _rec(tso, st, minutes=2, person_active_seconds=["20"], operator_no=3)
    o1 = _fresh(TimeObservation, o1)
    time_study.flag_anomaly(tso.caller, o1.pk, reason="synthetic note", expected_version=o1.row_version)
    emitted("engineering.time_observation.anomaly_flagged", o1)
    _request_excl(tso, o2)
    emitted("engineering.time_observation.exclusion_requested", o2)
    _decide_excl(enga, o2, approve=False)
    emitted("engineering.time_observation.exclusion_decided", o2)
    st = time_study.close_study(engo.caller, st.pk, expected_version=_fresh(TimeStudy, st).row_version)
    emitted("engineering.time_study.closed", st)
    _r2, _op2, st2 = _study(ppl)
    st2 = time_study.cancel_study(
        engo.caller, st2.pk, expected_version=_fresh(TimeStudy, st2).row_version, reason="synthetic cancel"
    )
    emitted("engineering.time_study.cancelled", st2)

    # DEC-011 signed sheet: a policy equal to the sheet is submitted and approved (or rejected)
    TimePolicy.objects.filter(status__in=("DRAFT", "SUBMITTED")).update(status="REJECTED")
    p = time_standards.create_time_policy(
        engo.caller, change_reason="synthetic revision", **sheet_policy_fields()
    )
    emitted("engineering.time_policy.created", p)
    p = time_standards.submit_time_policy(engo.caller, p.pk, expected_version=p.row_version)
    emitted("engineering.time_policy.submitted", p)
    p = time_standards.decide_time_policy(
        enga.caller, p.pk, approve=False, expected_version=p.row_version, reason="synthetic reject"
    )
    emitted("engineering.time_policy.rejected", p)
    policy = time_standards.create_time_policy(
        engo.caller, change_reason="synthetic revision", **sheet_policy_fields()
    )
    policy = time_standards.submit_time_policy(engo.caller, policy.pk, expected_version=policy.row_version)
    policy = time_standards.decide_time_policy(
        enga.caller, policy.pk, approve=True, expected_version=policy.row_version
    )
    emitted("engineering.time_policy.approved", policy)

    s = time_standards.draft_standard(
        engo.caller, study_id=st.pk, method_key="SYN", allowance_class="STANDING"
    )
    emitted("engineering.time_standard.drafted", s)
    s = time_standards.submit_standard(engo.caller, s.pk, expected_version=s.row_version)
    emitted("engineering.time_standard.submitted", s)
    s = time_standards.decide_standard(
        enga.caller, s.pk, approve=False, expected_version=s.row_version, reason="synthetic reject"
    )
    emitted("engineering.time_standard.rejected", s)
    _approve_opc(ppl, r)

    def approved_and_published(reason: str) -> TimeStandard:
        x = time_standards.draft_standard(
            engo.caller, study_id=st.pk, method_key="SYN", allowance_class="STANDING", change_reason=reason
        )
        x = time_standards.submit_standard(engo.caller, x.pk, expected_version=x.row_version)
        x = time_standards.decide_standard(
            enga.caller, x.pk, approve=True, expected_version=x.row_version, policy_revision_id=policy.pk
        )
        emitted("engineering.time_standard.approved", x)
        return time_standards.publish_standard(plm.caller, x.pk, expected_version=x.row_version)

    first = approved_and_published("synthetic second draft")
    emitted("engineering.time_standard.published", first)
    second = approved_and_published("synthetic third draft")
    assert _fresh(TimeStandard, first).status == "SUPERSEDED" and second.status == "PUBLISHED"
    emitted("engineering.time_standard.superseded", first)
    second = time_standards.flag_revalidation(
        enga.caller, second.pk, reason="synthetic ECO", cause="METHOD", expected_version=second.row_version
    )
    assert second.revalidation_required and second.revalidation_cause == "METHOD"
    emitted("engineering.time_standard.revalidation_flagged", second)
    assert time_standards.resolve_time_standard(
        engo.caller, style_revision_id=sr.pk, opc_operation_id=op.pk
    ).revalidation_required


def test_package_superseded_event_on_a_second_release(ppl: dict[str, Who]) -> None:
    enga = ppl["enga"]
    _s, sr = chain()
    p1 = _approved_package(ppl, sr)
    _approved_bom(ppl, sr)
    r, _ = _opc_with_ops(ppl, sr)
    _approve_opc(ppl, r)
    p1 = release.release_technical_package(
        enga.caller, p1.pk, expected_version=_fresh(TechnicalPackage, p1).row_version
    )
    emitted("engineering.package.released", p1)
    art = PackageItem.objects.get(package=p1, item_kind="PATTERN_DXF").dxf_artifact
    drev = PackageItem.objects.get(package=p1, item_kind="DIE_REVISION").die_revision
    p2 = _approved_package(ppl, sr, items=(art, drev))
    p2 = release.release_technical_package(
        enga.caller, p2.pk, expected_version=_fresh(TechnicalPackage, p2).row_version
    )
    assert p2.status == "RELEASED" and _fresh(TechnicalPackage, p1).status == "SUPERSEDED"
    emitted("engineering.package.superseded", p1)


# events of the PHASE_04 engine that no service can emit today, with the reason (reviewed list)
UNREACHABLE_EVENTS: dict[str, str] = {}
PHASE04_EVENT_PREFIXES = (
    "material.",
    "engineering.bom_revision.",
    "engineering.opc_revision.",
    "engineering.resource_class.",
    "engineering.material_role.",
    "engineering.bom_attribute.",
    "engineering.operation_template.",
    "engineering.waste_rule.",
    "engineering.bom_import.",
    "engineering.bom_column_map.",  # 04.6
    "engineering.time_",
    "engineering.package.released",
    "engineering.package.superseded",
    "engineering.production_sheet.",
)


def test_04_4_reference_and_draft_edit_events(ppl: dict[str, Who]) -> None:
    """The services behind the 04.4 routed operations (phase04_reference) audit + emit their events."""
    from platform_core.devtools.phase01_factories import document, revision, stored_object
    from platform_core.documents.models import DocumentRevision

    ref, pds, engo = phase04_reference, ppl["pds"], ppl["engo"]
    role = ref.create_material_role(pds.caller, code="SYN_EVT_ROLE", label_fa="نقش رویداد")
    emitted("engineering.material_role.created", role)
    role = ref.update_material_role(pds.caller, role.code, expected_version=role.row_version, sort_order=3)
    emitted("engineering.material_role.changed", role)
    attr = ref.create_bom_attribute(pds.caller, kind="COLOUR", label_fa="رنگ رویداد ساختگی")
    emitted("engineering.bom_attribute.created", attr)
    _k, attr = ref.update_bom_attribute(
        pds.caller, attr.pk, expected_version=attr.row_version, label_fa="رنگ رویداد ساختگی ۲"
    )
    emitted("engineering.bom_attribute.changed", attr)
    rc = opc.create_resource_class(engo.caller, kind="MACHINE_CLASS", code="SYN_EVT_RC", label_fa="ماشین")
    rc = ref.update_resource_class(engo.caller, rc.pk, expected_version=rc.row_version, label_fa="ماشین ۲")
    emitted("engineering.resource_class.changed", rc)
    tpl = ref.create_operation_template(
        engo.caller,
        family="SHOE",
        operation_code="EVT-901",
        title_fa="عملیات رویداد",
        op_kind="MANUAL",
        provenance="PROPOSED",
    )
    emitted("engineering.operation_template.created", tpl)
    tpl = ref.update_operation_template(engo.caller, tpl.pk, expected_version=tpl.row_version, optional=True)
    emitted("engineering.operation_template.changed", tpl)
    w = ref.create_waste_rule_revision(
        engo.caller, scope_kind="ROLE", scope_ref="EXTRA_LEATHER", waste_rate="0.05", reason="جدول ساختگی"
    )
    wrote("engineering.waste_rule.create", "engineering.waste_rule.created")
    ref.submit_waste_rule_revision(engo.caller, w.pk, expected_version=w.row_version)
    wrote("engineering.waste_rule.submit", "engineering.waste_rule.submitted")
    doc = revision(document(engo.user), engo.user, obj=stored_object(), upload_type_id="xlsx")
    DocumentRevision.objects.filter(pk=doc.pk).update(
        scan_status="CLEAN", scanned_at=Now(), scanner_version="s"
    )
    imp, created = ref.stage_bom_import(engo.caller, document_revision_id=doc.pk)
    assert created
    emitted("engineering.bom_import.staged", imp)
    _r, _op, st = _study(ppl)
    st = ref.update_study(engo.caller, st.pk, expected_version=st.row_version, planned_sample_note="ده نمونه")
    emitted("engineering.time_study.changed", st)


def test_every_phase04_catalogued_event_has_a_service_test() -> None:
    """Gap 7 of 04.3: every outbox event added by the PHASE_04 engine is asserted by name in this module
    (``emitted`` / ``wrote``), except the reviewed unreachable list."""
    from pathlib import Path

    from platform_core.engine.events import CATALOGUE

    here = Path(__file__)
    # 04.6: the integration events (legacy BOM dry run, column-map decision) are asserted in their own module
    src = here.read_text(encoding="utf-8") + (here.parent / "test_phase04_integration.py").read_text(
        encoding="utf-8"
    )
    events = sorted(e for e in CATALOGUE.event_types if e.startswith(PHASE04_EVENT_PREFIXES))
    assert len(events) == 60, events
    missing = [
        e
        for e in events
        if e not in UNREACHABLE_EVENTS and f'emitted("{e}"' not in src and f'"{e}")' not in src
    ]
    assert missing == []
