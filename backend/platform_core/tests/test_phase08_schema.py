"""PHASE_08 / 08.2 (WORK-AHEAD, independent part) schema contract: names, CHECK / UNIQUE / FK / trigger
guards and the empty seed. Synthetic data only (``phase08_factories``).

Acceptance touched at DB level (docs/discovery/PHASE_08_DISCOVERY.md): QC-03 (no closure without evidence and
verification; a failed action is answered, then the case closes), QC-01 (order of the decided grades, shape
of a permit), P08-INV-02, -10, -11, -12 (shape), -13, -26. Inspections, decisions, release records, returns
and the permit use ledger: ``test_phase08_product_schema.py``."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from importlib import import_module
from typing import Any

import pytest
from django.apps import apps
from django.db import IntegrityError, connection, transaction
from django.db.models.functions import Now

from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase03_factories as f3
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase06_factories as f6
from platform_core.devtools import phase08_factories as f
from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.devtools.phase01_factories import user
from platform_core.identity.models import Permission
from platform_core.quality.models import (
    DeviationState,
    QualityCapaAction,
    QualityCapaCheck,
    QualityDefect,
    QualityDefectReportEvidence,
    QualityDeviationPermit,
    QualityGrade,
    QualityNcr,
    QualityNcrDefect,
    QualityNcrEvidence,
    QualityNcrTransition,
    QualitySamplePlanRule,
    QualitySpecCharacteristic,
    QualitySpecGradeCriterion,
    QualitySpecRevision,
)
from platform_core.tests import phase08_names as names
from platform_core.warehouse.models import MaterialLot, QualityHold

pytestmark = pytest.mark.django_db
GUARDS = import_module(f"platform_core.migrations.{names.GUARDS}")
SEED = import_module(f"platform_core.migrations.{names.ROLLBACK_GUARD}")
TABLES = list(GUARDS.PHASE08_TABLES)


@pytest.fixture(autouse=True)
def _catalogue() -> None:
    ensure_catalogue()
    f2.ensure_phase02_catalogue()
    f3.ensure_phase03_catalogue()
    f4.ensure_phase04_catalogue()
    f5.ensure_phase05_catalogue()
    f6.ensure_phase06_catalogue()
    f.ensure_phase08_catalogue()


@contextmanager
def refused(rule: str) -> Iterator[None]:
    """The statement is refused naming ``rule`` (CHECK / trigger / UNIQUE; deferred rules at the end)."""
    with pytest.raises(IntegrityError) as exc, transaction.atomic():
        yield
        with connection.cursor() as cur:
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert rule in str(exc.value), str(exc.value)


def _commit_checks() -> None:
    """Run the deferred rules now, as a COMMIT would."""
    with connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute("SET CONSTRAINTS ALL DEFERRED")


def _rows(sql: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return list(cur.fetchall())


def _set(obj: Any, **cols: Any) -> None:
    """An edit by the author unless ``updated_by`` says otherwise (an edit names its person, REV-1220)."""
    if hasattr(obj, "updated_by_id"):
        cols.setdefault("updated_by", obj.created_by or user())
    type(obj).objects.filter(pk=obj.pk).update(**cols)


# ======================================================================================== structure
def test_tables_models_and_rollback_guard_agree() -> None:
    models = {m._meta.db_table for m in apps.get_models() if m.__module__ == "platform_core.quality.models"}
    tables = {r[0] for r in _rows("SELECT tablename FROM pg_tables WHERE tablename LIKE 'quality\\_%%'")}
    assert (
        models
        == set(TABLES)
        == set(SEED.DATA_TABLES)
        == tables - set(names.PRODUCT_TABLES) - set(names.LOT_TABLES)
    )
    lots = {m._meta.db_table for m in apps.get_models() if m.__module__ == "platform_core.quality.lot_models"}
    assert lots == set(names.LOT_TABLES) <= tables and len(lots) == 4
    assert len(TABLES) == len(set(TABLES)) == 19


def test_names_follow_the_convention_and_no_name_was_truncated() -> None:
    prefix = {"c": "ck_", "f": "fk_", "u": "uq_", "x": "ex_", "t": "trg_"}
    cons = _rows(
        "SELECT c.conname, t.relname, c.contype FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE t.relname = ANY(%s)",
        [TABLES],
    )
    bad = [
        (t, n)
        for n, t, k in cons
        if not (str(n).endswith("_pkey") if k == "p" else str(n).startswith(prefix.get(str(k), "?")))
    ]
    idx = _rows(
        "SELECT ic.relname, t.relname FROM pg_index i JOIN pg_class ic ON ic.oid = i.indexrelid "
        "JOIN pg_class t ON t.oid = i.indrelid WHERE t.relname = ANY(%s) "
        "AND NOT EXISTS (SELECT 1 FROM pg_constraint c WHERE c.conindid = i.indexrelid)",
        [TABLES],
    )
    bad += [(t, n) for n, t in idx if not str(n).startswith(("ix_", "uq_"))]
    trg = _rows(
        "SELECT g.tgname, c.relname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
        "WHERE NOT g.tgisinternal AND c.relname = ANY(%s)",
        [TABLES],
    )
    bad += [(t, n) for n, t in trg if not str(n).startswith("trg_")]
    assert bad == []
    live = {r[0] for r in cons} | {r[0] for r in idx}
    declared = {
        c.name
        for m in apps.get_models()
        if m._meta.db_table in TABLES
        for c in [*m._meta.constraints, *m._meta.indexes]
    }
    assert declared - live == set()
    funcs = _rows("SELECT proname, proconfig, prosecdef FROM pg_proc WHERE proname LIKE 'phase08%%'")
    assert funcs and all(r[1] == ["search_path=pg_catalog, pg_temp"] for r in funcs)
    assert [r[0] for r in funcs if r[2]] == ["phase08_ncr_history_writer"]  # the only SECURITY DEFINER one


def test_every_fk_is_indexed_and_protect_no_float_and_stamps_are_utc() -> None:
    unindexed = _rows(
        "SELECT t.relname, c.conname FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE c.contype = 'f' AND t.relname = ANY(%s) AND NOT EXISTS ("
        "  SELECT 1 FROM pg_index i WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1])",
        [TABLES],
    )
    assert unindexed == []
    assert _rows(
        "SELECT DISTINCT c.confdeltype FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE c.contype = 'f' AND t.relname = ANY(%s)",
        [TABLES],
    ) == [("a",)]
    cols = _rows(
        "SELECT table_name, column_name, data_type FROM information_schema.columns "
        "WHERE table_name = ANY(%s)",
        [TABLES],
    )
    assert not [c for c in cols if c[2] in ("real", "double precision", "money")]
    assert {c[2] for c in cols if c[1].endswith("_at") or c[1] in ("at", "valid_from", "valid_to")} == {
        "timestamp with time zone"
    }
    assert {c[2] for c in cols if c[1] in ("code", "ncr_no", "permit_no", "required_grade_text")} == {
        "character varying"
    }
    # P08-INV-16: no price, cost, salary or contact column
    money = re.compile(
        r"(^|_)(cost|price|tax|amount|salary|wage|rial|payment|bank|phone|mobile|email|address|contact)(_|$)"
    )
    assert not [c for c in cols if money.search(c[1])]


def test_no_quality_record_is_seeded_and_only_the_matrix_permissions_exist() -> None:
    for t in TABLES:
        assert _rows(f"SELECT count(*) FROM public.{t}") == [(0,)], t  # noqa: S608 - fixed table names
    seeded = Permission.objects.filter(action__startswith="quality.").values_list("action", flat=True)
    assert set(seeded) == set(names.V80.PERMISSIONS)  # N8-1; test_phase08_matrix.py has the details


def test_history_is_evidence_no_delete_and_append_only() -> None:
    trig = {
        (r[1], r[0])
        for r in _rows(
            "SELECT g.tgname, c.relname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
            "WHERE NOT g.tgisinternal AND c.relname = ANY(%s)",
            [TABLES],
        )
    }
    for t in GUARDS.NO_DELETE:
        assert (t, f"trg_{t}_no_delete") in trig, t
    for t in GUARDS.APPEND_ONLY:
        assert (t, f"trg_{t}_append_only") in trig, t
    covered = {*GUARDS.NO_DELETE, *GUARDS.APPEND_ONLY, *GUARDS.DRAFT_CHILDREN, *GUARDS.LINK_ROWS}
    assert covered == set(TABLES)
    case = f.ncr()
    ev = f.evidence(case)
    for sql, pk in (
        ("DELETE FROM quality_ncr WHERE id = %s", case.pk),
        ("UPDATE quality_ncr_evidence SET note = 'x' WHERE id = %s", ev.pk),
        ("DELETE FROM quality_ncr_evidence WHERE id = %s", ev.pk),
        ("UPDATE quality_ncr_transition SET actor_id = actor_id WHERE ncr_id = %s", case.pk),
        ("DELETE FROM quality_grade WHERE id = %s", f.grade().pk),
    ):
        with refused("append-only"), connection.cursor() as cur:
            cur.execute(sql, [pk])


def test_row_version_moves_with_every_update() -> None:
    g = f.grade("A+")
    _set(g, name_fa="نام ساختگی دیگر")
    g.refresh_from_db()
    assert g.row_version == 2


# ======================================================================================== catalogues
def test_product_grades_are_ranked_once_and_material_grades_have_no_rank() -> None:
    grades = f.product_grades()
    assert [g.code for g in QualityGrade.objects.filter(status="APPROVED").order_by("rank")] == [
        "A+",
        "A",
        "B",
        "C",
    ]
    with refused("uq_quality_grade_code"):
        f.grade("A+", rank=9)
    f.grade("A", applies_to="MATERIAL")  # a separate list: the same code is another grade
    with refused("ck_quality_grade_rank_product_only"):
        f.grade(applies_to="MATERIAL", rank=1)
    with refused("ck_quality_grade_rank_product_only"):
        f.grade(rank=0)
    second = f.grade(rank=1)  # a PROPOSED code may still carry a taken rank
    with refused("uq_quality_grade_approved_product_rank"):
        f.approve_code(second)
    with refused("ck_quality_grade_approved_product_ranked"):
        f.approve_code(f.grade())
    assert grades["A+"].rank == 1


def test_grade_approval_needs_a_second_person_and_freezes_the_content() -> None:
    maker = user()
    g = f.grade("A+", maker=maker)
    with refused("ck_quality_grade_decided_by_other"):
        f.approve_code(g, maker)
    with refused("ck_quality_grade_decided_by_other"):
        f.approve_code(f.grade("A", created_by=None))
    by = user()
    with refused("ck_quality_grade_frozen"):  # the approver does not change what he approves
        f.step(g, by, "APPROVED", approved_by=by, approved_at=Now(), rank=2)
    with refused("ck_quality_grade_lifecycle"):
        f.step(g, by, "RETIRED")
    f.approve_code(g, by)
    for change in ({"rank": 2}, {"code": "A"}, {"name_fa": "دیگر"}):
        with refused("ck_quality_grade_frozen"):
            _set(g, **change)
    with refused("ck_quality_grade_step_columns"):
        _set(g, approved_by=user())
    other = f.approve_code(f.grade("SYN-R", rank=9))
    f.step(other, by, "RETIRED")
    with refused("terminal_immutable"):
        _set(other, status="APPROVED")


def test_rev1241_a_decided_grade_and_a_grade_in_use_are_never_retired() -> None:
    for g in f.product_grades().values():
        with refused("ck_quality_grade_decided_not_retired"):
            f.step(g, user(), "RETIRED")
    f.step(f.approve_code(f.grade("A", applies_to="MATERIAL")), user(), "RETIRED")  # another list
    g = f.approve_code(f.grade("SYN-U", rank=9))
    draft, rev = f.spec_revision(), f.spec_revision()
    for r in (draft, rev):  # a draft does not hold the grade back
        f.criterion(r, g)
    f.approve_revision(f.submit(rev))
    with refused("ck_quality_grade_not_in_use"):
        f.step(g, user(), "RETIRED")
    f.end_revision(rev, "RETIRED")
    f.step(g, user(), "RETIRED")


def test_rev1240_a_permit_is_approved_only_on_a_standard_of_its_product_type_and_period() -> None:
    ser = f.a_serial()
    own = ser.style_revision.style.product.product_type

    def approve(kind: Any, start: datetime, **window: Any) -> None:
        rev = f.approve_revision(
            f.submit(f.spec_revision(f.spec(customer=ser.customer, product_class=kind))), effective_from=start
        )
        dp = f.submit(f.permit(serial=ser, spec_revision=rev, **window))
        f.approval(dp)
        f.step(dp, user(), "APPROVED", approved_at=Now())

    usable = "ck_quality_deviation_permit_standard_usable"
    with refused(usable):
        approve(f2.product_type(), f.T0)
    with refused(usable):
        approve(own, f.T1)  # it starts when the window (T0, T1) ends
    approve(own, f.T0)


def test_defect_severity_is_frozen_by_the_approval() -> None:
    d = f.defect(approved=False)
    _set(d, severity="CRITICAL")
    d.refresh_from_db()
    f.approve_code(d)
    with refused("ck_quality_defect_frozen"):
        _set(d, severity="MINOR")
    for change in ({"approved_by": user()}, {"approved_at": f.T1}):
        with refused("ck_quality_defect_step_columns"):
            _set(d, **change)
    with refused("uq_quality_defect_code"):
        f.defect(code=d.code)
    with refused("ck_quality_defect_severity"):
        f.defect(severity="SERIOUS")
    maker = user()
    with refused("ck_quality_defect_decided_by_other"):
        f.approve_code(f.defect(approved=False, created_by=maker), maker)
    assert QualityDefect.objects.filter(status="APPROVED").count() == 1


# ======================================================================================== standards
def test_spec_belongs_to_one_customer_and_its_scope_is_unique() -> None:
    """DEC-019 Q3 (employer, 2026-12-22 19:55 UTC): per customer only."""
    family, cust = f2.product_type(), f2.customer()
    sp = f.spec(customer=cust)
    f.spec(customer=cust, product_class=family)
    f.spec(customer=f2.customer())
    with refused("ck_quality_spec_customer_by_subject"):  # no general and no family standard
        f.spec(customer=None)
    with refused("ck_quality_spec_customer_by_subject"):
        f.spec(customer=None, product_class=family)
    with refused("uq_quality_spec_product_scope"):  # NULL product type counts as a value
        f.spec(customer=cust)
    with refused("uq_quality_spec_product_scope"):
        f.spec(customer=cust, product_class=family)
    with refused("ck_quality_spec_product_type"):
        f.spec(customer=cust, product_class=f2.category(family))
    mat, _unit = f6.material()
    # DECIDED (employer, 2026-12-23 04:32 UTC): one standard of the factory per material
    of_factory = f.spec(subject="MATERIAL", material=mat)
    assert of_factory.customer_id is None
    f.spec(subject="MATERIAL", material=f6.material()[0])
    with refused("uq_quality_spec_material_scope"):
        f.spec(subject="MATERIAL", material=mat)
    with refused("ck_quality_spec_customer_by_subject"):
        f.spec(customer=cust, subject="MATERIAL", material=f6.material()[0])
    with refused("immutable_column"):
        _set(of_factory, customer=cust)
    for bad in (
        {"product_class": family, "material": mat},
        {"material": mat},
        {"subject": "MATERIAL"},
        {"subject": "MATERIAL", "material": f6.material()[0], "product_class": family},
    ):
        with refused("ck_quality_spec_scope_fits_subject"):
            f.spec(**bad)
    for change in ({"customer": f2.customer()}, {"product_class": family}):
        with refused("immutable_column"):
            _set(sp, **change)


def test_a_customer_standard_is_for_all_products_or_per_type_so_none_is_a_fallback() -> None:
    cust = f2.customer()
    whole = f.submit(f.spec_revision(f.spec(customer=cust)))
    bags, belts = (
        f.submit(f.spec_revision(f.spec(customer=cust, product_class=f2.product_type()))) for _ in range(2)
    )
    f.approve_revision(whole)
    with refused("ck_quality_spec_revision_one_level"):
        f.approve_revision(bags)
    f.approve_revision(
        f.submit(f.spec_revision(f.spec(customer=f2.customer(), product_class=f2.product_type())))
    )
    f.end_revision(whole, "RETIRED")  # the way from one level to the other: nothing applies in between
    f.approve_revision(bags)
    f.approve_revision(belts)
    with refused("ck_quality_spec_revision_one_level"):
        f.approve_revision(f.submit(f.spec_revision(whole.spec, 2)))


@pytest.mark.parametrize("make", [f.spec_revision, f.sample_plan_revision])
def test_revision_lifecycle_second_person_and_one_approved(make: Callable[..., Any]) -> None:
    table = make()._meta.db_table
    maker, submitter = user(), user()
    rev = make(created_by=maker)
    with refused(f"ck_{table}_lifecycle"):
        f.approve_revision(rev)
    with refused(f"ck_{table}_submitted"):
        f.step(rev, maker, "IN_REVIEW")
    f.submit(rev, submitter)
    with refused(f"ck_{table}_frozen"):
        _set(rev, change_reason="متن دیگر")
    with refused(f"ck_{table}_decided_by_other"):
        f.approve_revision(rev, maker)
    with refused(f"ck_{table}_decided_not_submitter"):
        f.approve_revision(rev, submitter)
    with refused(f"ck_{table}_rejected_reason"):
        f.step(rev, user(), "REJECTED", decided_by=user(), decided_at=Now())
    f.approve_revision(rev)
    for change in ({"decided_by": user()}, {"submitted_by": user()}):
        with refused(f"ck_{table}_step_columns"):
            _set(rev, **change)
    parent = {"sp": rev.spec} if isinstance(rev, QualitySpecRevision) else {"plan": rev.sample_plan}
    with refused(f"uq_{table}_no"):
        make(**parent)
    nxt = f.submit(make(**parent, no=2))
    one = "ex_quality_spec_revision_in_force" if "sp" in parent else f"uq_{table}_one_approved"
    with refused(one):
        f.approve_revision(nxt)
    f.end_revision(rev, "SUPERSEDED")
    f.approve_revision(nxt)
    with refused("terminal_immutable"):
        _set(rev, status="APPROVED")
    rejected = f.submit(make(**parent, no=3))
    f.step(rejected, user(), "REJECTED", decided_by=user(), decided_at=Now(), decision_reason="دلیل ساختگی")
    with refused("terminal_immutable"):
        f.step(rejected, user(), "DRAFT")


def test_characteristic_limits_units_and_draft_only_rows() -> None:
    rev = f.spec_revision()
    d = Decimal
    f.characteristic(rev, 1, kind="MEASURED", lower=d("1"), target=d("2"), upper=d("3"), uom="SYN")
    f.characteristic(rev, 2, kind="MEASURED", upper=d("3.5"), uom="SYN")
    for bad in (
        {"lower": d("3"), "target": d("2")},
        {"target": d("4"), "upper": d("3")},
        {"lower": d("3.000001"), "upper": d("3")},
    ):
        with refused("ck_quality_spec_characteristic_limit_order"):
            f.characteristic(rev, 9, kind="MEASURED", uom="SYN", **bad)
    for blank in (None, "", " "):
        with refused("ck_quality_spec_characteristic_limit_has_uom"):
            f.characteristic(rev, 9, kind="MEASURED", target=d("1"), uom=blank)
    with refused("uq_quality_spec_characteristic_no"):
        f.characteristic(rev, 1)
    QualitySpecCharacteristic.objects.filter(spec_revision=rev, characteristic_no=2).delete()  # DRAFT
    f.submit(rev)
    with refused("ck_quality_spec_characteristic_draft_only"):
        f.characteristic(rev, 3)
    with refused("ck_quality_spec_characteristic_draft_only"):
        QualitySpecCharacteristic.objects.filter(spec_revision=rev).update(upper=d("9"))
    with refused("ck_quality_spec_characteristic_draft_only"):
        QualitySpecCharacteristic.objects.filter(spec_revision=rev).delete()


def test_grade_criterion_belongs_to_the_subject_and_the_revision() -> None:
    rev, other = f.spec_revision(), f.spec_revision()
    a_plus = f.grade("A+")
    ch = f.characteristic(rev)
    f.criterion(rev, a_plus, characteristic=ch)
    with refused("ck_quality_spec_grade_criterion_characteristic"):
        f.criterion(other, a_plus, characteristic=ch)
    with refused("ck_quality_spec_grade_criterion_grade_subject"):
        f.criterion(rev, f.grade(applies_to="MATERIAL"), 2)
    f.submit(rev)
    with refused("ck_quality_spec_revision_grades_approved"):
        f.approve_revision(rev)
    f.approve_code(a_plus)
    f.approve_revision(rev, effective_from=f.T0)
    with refused("ck_quality_spec_grade_criterion_draft_only"):
        QualitySpecGradeCriterion.objects.filter(spec_revision=rev).update(criterion_fa="دیگر")
    with refused("ck_quality_spec_revision_step_columns"):  # never applied backwards (P08-INV-02)
        _set(rev, effective_from=f.T1)


def test_approved_standard_rests_on_an_approved_plan_and_a_clean_file() -> None:
    plan = f.sample_plan_revision()
    rev = f.spec_revision(sample_plan_revision=plan, source_document_revision=f.clean_file(user()))
    with refused("FILE_NOT_RELEASED"):
        f.spec_revision(source_document_revision=f.clean_file(user(), clean=False))
    f.submit(rev)
    with refused("ck_quality_spec_revision_sample_plan_approved"):
        f.approve_revision(rev)
    f.approve_revision(f.submit(plan))
    f.approve_revision(rev)


def test_sampling_ranges_never_overlap_within_one_class() -> None:
    rev = f.sample_plan_revision()

    def rule(no: int, lo: int, hi: int | None, **over: Any) -> QualitySamplePlanRule:
        return QualitySamplePlanRule.objects.create(
            sample_plan_revision=rev, rule_no=no, quantity_from=lo, quantity_to=hi, created_by=user(), **over
        )

    rule(1, 1, 10, severity="MAJOR", accept_max=0, reject_min=1)
    rule(2, 1, 10, severity="MINOR")  # another class: allowed
    rule(3, 11, None, severity="MAJOR")
    rule(4, 11, 20, severity="MINOR")
    # REV-1224: a row for every class covers the three classes, in both directions
    for lo, hi, sev in ((10, 12, "MAJOR"), (500, 600, "MAJOR"), (5, 5, None), (20, 30, None)):
        with refused("ex_quality_sample_plan_rule_range"):
            rule(9, lo, hi, severity=sev)
    wide = f.sample_plan_revision()
    every = {"sample_plan_revision": wide, "created_by": user(), "quantity_from": 1, "quantity_to": 10}
    QualitySamplePlanRule.objects.create(rule_no=1, sample_size=5, **every)
    for sev in ("CRITICAL", "MAJOR", "MINOR"):
        with refused("ex_quality_sample_plan_rule_range"):
            QualitySamplePlanRule.objects.create(rule_no=2, sample_size=20, severity=sev, **every)
    with refused("ck_quality_sample_plan_rule_range"):
        rule(9, 20, 19, severity="CRITICAL")
    with refused("ck_quality_sample_plan_rule_accept_reject"):
        rule(9, 1, 2, severity="CRITICAL", accept_max=2, reject_min=2)
    with refused("ck_quality_sample_plan_rule_sample_size_pos"):
        rule(9, 1, 2, severity="CRITICAL", sample_size=0)
    QualitySamplePlanRule.objects.create(  # another revision has its own table
        sample_plan_revision=f.sample_plan_revision(),
        rule_no=1,
        quantity_from=1,
        severity="MAJOR",
        created_by=user(),
    )


# ======================================================================================== NCR
def test_ncr_has_exactly_one_subject_and_starts_open() -> None:
    lot = f6.lot(f6.material()[0], user())
    ser = f.a_serial()
    f.ncr(subject_kind="MATERIAL_LOT", material_lot=lot, affected_quantity=Decimal("2.5"), affected_uom="SYN")
    f.ncr(ser)
    for bad in (
        {"subject_kind": "MATERIAL_LOT"},
        {"subject_kind": "MATERIAL_LOT", "material_lot": lot, "serial": ser},
        {"subject_kind": "SERIAL", "no_subject": True},
        {"subject_kind": "SERIAL", "serial": ser, "material_lot": lot},
    ):
        with refused("ck_quality_ncr_one_subject"):
            f.ncr(**bad)
    # WORK_BATCH / QC_SUBMISSION follow with PHASE_07 (two checks refuse them, the first by name reports)
    with refused("ck_quality_ncr_one_subject"):
        f.ncr(subject_kind="WORK_BATCH", serial=ser)
    with refused("ck_quality_ncr_lifecycle"):
        f.ncr(ser, state="CLOSED")
    with refused("ck_quality_ncr_author"):
        f.ncr(ser, created_by=None)
    with refused("ck_quality_ncr_affected_quantity_uom"):
        f.ncr(ser, affected_quantity=Decimal("1"))
    first = f.ncr(ser)
    with refused("uq_quality_ncr_no"):
        f.ncr(ser, ncr_no=first.ncr_no)
    with refused("immutable_column"):
        _set(first, required_grade_text="A+")


def test_qc03_full_path_with_a_failed_action_then_closed_with_history() -> None:
    counts = f.seed_quality_core()
    _commit_checks()
    assert counts == {"closed_cases": 1, "history_rows": 8, "approved_permits": 1}
    case = QualityNcr.objects.get(state="CLOSED")
    history = list(QualityNcrTransition.objects.filter(ncr=case).order_by("id"))
    assert [h.to_state for h in history] == [
        "OPEN",
        "CONTAINED",
        "INVESTIGATED",
        "ACTION_APPROVED",
        "INVESTIGATED",
        "ACTION_APPROVED",
        "VERIFIED",
        "CLOSED",
    ]
    assert history[0].actor_id == case.created_by_id and history[-1].actor_id == case.closed_by_id
    assert list(QualityCapaAction.objects.filter(ncr=case).order_by("action_no").values_list("state")) == [
        ("NOT_EFFECTIVE",),
        ("EFFECTIVE",),
    ]
    with refused("terminal_immutable"):
        _set(case, title_fa="متن دیگر")
    with refused("ck_quality_ncr_evidence_stage_state"):
        f.evidence(case)


def test_the_case_history_is_written_only_by_the_database() -> None:
    case = f.ncr()
    with refused("ck_quality_ncr_transition_database_only"):
        QualityNcrTransition.objects.create(ncr=case, to_state="OPEN", actor=user())
    assert QualityNcrTransition.objects.filter(ncr=case).count() == 1


def test_ncr_step_names_its_actor_and_columns_are_written_once() -> None:
    case, by = f.ncr(), user()
    with refused("ck_quality_ncr_step_actor"):
        f.step(
            case,
            by,
            "CONTAINED",
            containment_note=f.NOTE,
            no_hold_reason=f.NOTE,
            contained_by=user(),
            contained_at=Now(),
        )
    with refused("ck_quality_ncr_step_columns"):
        _set(case, containment_note=f.NOTE)
    with refused("ck_quality_ncr_frozen"):  # content and step never in one statement
        f.contain(case, by, severity="CRITICAL")
    _set(case, severity="MAJOR")
    f.contain(case, by)
    with refused("ck_quality_ncr_frozen"):
        _set(case, severity="MINOR")
    with refused("ck_quality_ncr_step_columns"):
        _set(case, containment_note="یادداشت دیگر")
    with refused("ck_quality_ncr_lifecycle"):
        f.close(case, with_evidence=False)


def test_containment_needs_an_active_hold_of_the_same_lot_or_a_reason() -> None:
    by = user()
    lot = f6.lot(f6.material()[0], by)
    other = f6.lot(f6.material()[0], by)

    def hold(lt: MaterialLot) -> QualityHold:
        MaterialLot.objects.filter(pk=lt.pk).update(quality_status="ON_HOLD")
        return QualityHold.objects.create(lot=lt, kind="QUALITY_HOLD", reason=f.NOTE, applied_by=by)

    mine, foreign = hold(lot), hold(other)
    case = f.ncr(subject_kind="MATERIAL_LOT", material_lot=lot)
    with refused("ck_quality_ncr_hold_or_reason"):
        f.contain(case, no_hold_reason=None)
    with refused("ck_quality_ncr_hold_or_reason"):
        f.contain(case, quality_hold=mine)
    with refused("ck_quality_ncr_hold_active_same_lot"):
        f.contain(case, no_hold_reason=None, quality_hold=foreign)
    with refused("ck_quality_ncr_hold_active_same_lot"):  # a serial case never names a hold
        f.contain(f.ncr(), no_hold_reason=None, quality_hold=mine)
    f.investigate(f.contain(case, no_hold_reason=None, quality_hold=mine))
    act = f.action(case)
    f.approve_plan(case)
    act.refresh_from_db()
    f.check(f.complete(act))
    f.verify(case)
    with refused("ck_quality_ncr_hold_released"):
        f.close(case)
    QualityHold.objects.filter(pk=mine.pk).update(
        status="RELEASED", released_by=user(), released_at=Now(), release_note=f.NOTE
    )
    f.close(case)


def test_ncr_defects_are_approved_codes_and_change_only_while_open() -> None:
    case, d = f.ncr(), f.defect()
    row = QualityNcrDefect.objects.create(ncr=case, defect=d, created_by=user())
    with refused("uq_quality_ncr_defect"):
        QualityNcrDefect.objects.create(ncr=case, defect=d, created_by=user())
    with refused("ck_quality_ncr_defect_approved"):
        QualityNcrDefect.objects.create(ncr=case, defect=f.defect(approved=False), created_by=user())
    with refused("immutable_column"):
        _set(row, defect=f.defect())
    row.delete()
    QualityNcrDefect.objects.create(ncr=case, defect=d, created_by=user())
    f.contain(case)
    with refused("ck_quality_ncr_defect_open_only"):
        QualityNcrDefect.objects.create(ncr=case, defect=f.defect(), created_by=user())
    with refused("ck_quality_ncr_defect_open_only"):
        QualityNcrDefect.objects.filter(ncr=case).delete()


def test_plan_approval_needs_an_action_and_a_person_outside_the_plan() -> None:
    author, owner, planner = user(), user(), user()
    case = f.investigated(by=author)
    with refused("ck_quality_ncr_plan_has_action"):
        f.approve_plan(case)
    act = f.action(case, owner=owner, by=planner)
    for who in (author, owner, planner):
        with refused("ck_quality_ncr_plan_approved_by_other"):
            f.approve_plan(case, who)
    by = user()
    with refused("ck_quality_ncr_plan_complete"):  # at commit: the PLANNED action was left behind
        f.step(case, by, "ACTION_APPROVED", action_plan_approved_by=by, action_plan_approved_at=Now())
    with refused("ck_quality_capa_action_approved_with_plan"):  # no approval outside the plan
        f.step(act, by, "APPROVED", approved_by=by, approved_at=Now())
    f.approve_plan(case, by)
    _commit_checks()
    with refused("ck_quality_capa_action_case_investigated"):
        f.action(case, 2)
    act.refresh_from_db()
    with refused("ck_quality_capa_action_frozen"):
        _set(act, owner=user())


def test_back_to_analysis_only_after_a_failed_or_cancelled_approved_action() -> None:
    case = f.investigated()
    act = f.action(case)
    f.approve_plan(case)
    act.refresh_from_db()
    with refused("ck_quality_ncr_back_needs_failed_action"):
        f.back_to_analysis(case)
    f.cancel(act)
    with refused("ck_quality_ncr_plan_approved"):  # the old approval must be cleared
        f.step(case, user(), "INVESTIGATED")
    f.back_to_analysis(case)
    case.refresh_from_db()
    assert case.action_plan_approved_by_id is None


def test_capa_cancel_done_and_check_rules() -> None:
    owner, planner = user(), user()
    case = f.investigated()
    a1, a2 = f.action(case, 1, owner=owner, by=planner), f.action(case, 2, owner=owner, by=planner)
    with refused("uq_quality_capa_action_no"):
        f.action(case, 2)
    f.cancel(a2, owner)  # a PLANNED action may be cancelled by its owner
    f.approve_plan(case)
    a1.refresh_from_db()
    for who in (owner, planner):
        with refused("ck_quality_capa_action_cancelled_by_other"):
            f.cancel(a1, who)
    with refused("ck_quality_capa_action_cancelled"):
        f.step(a1, user(), "CANCELLED", cancelled_by=user())
    with refused("ck_quality_capa_action_done_has_evidence"):
        f.step(a1, owner, "DONE", completed_by=owner, completed_at=Now(), completion_note=f.NOTE)
    with refused("ck_quality_capa_check_action_done"):
        QualityCapaCheck.objects.create(capa_action=a1, result="EFFECTIVE", note=f.NOTE, checked_by=user())
    doer = user()
    f.complete(a1, doer)
    for who in (owner, doer):
        with refused("ck_quality_capa_check_by_other"):
            f.check(a1, by=who)
    with refused("ck_quality_capa_action_result_checked"):
        f.step(a1, user(), "EFFECTIVE")
    with refused("ck_quality_capa_check_has_evidence"):
        QualityCapaCheck.objects.create(capa_action=a1, result="EFFECTIVE", note=f.NOTE, checked_by=user())
    with refused("ck_quality_capa_check_applied"):
        chk = QualityCapaCheck.objects.create(
            capa_action=a1, result="NOT_EFFECTIVE", note=f.NOTE, checked_by=user()
        )
        f.evidence(case, "EFFECTIVENESS", capa_check=chk)
    f.check(a1)
    _commit_checks()
    with refused("terminal_immutable"):
        _set(a1, state="DONE")


def test_rev1281_who_worked_on_the_case_neither_checks_nor_verifies_nor_closes() -> None:
    """Opener, editor, who contained, who analysed; the owner and the doer of an action when closing."""
    opener, editor, container, analyst, owner, doer, manager = (user() for _ in range(7))
    case = f.ncr(by=opener)
    _set(case, severity="MAJOR", updated_by=editor)
    f.investigate(f.contain(case, container), analyst)
    act = f.action(case, owner=owner)
    f.approve_plan(case, manager)
    act.refresh_from_db()
    f.complete(act, doer)
    workers = (opener, editor, container, analyst)
    for who in workers:
        with refused("ck_quality_capa_check_by_outsider"):
            f.check(act, by=who)
    f.check(act, by=manager)
    for who in workers:
        with refused("ck_quality_ncr_decided_by_outsider"):
            f.verify(case, who)
    f.verify(case, manager)
    for who in (*workers, owner, doer):
        with refused("ck_quality_ncr_decided_by_outsider"):
            f.close(case, who)
    f.close(case, manager)
    _commit_checks()
    assert case.state == "CLOSED"


def test_rev1285_only_an_approved_revision_gets_a_planned_end() -> None:
    rule = "only an APPROVED revision gets a planned end"  # two rules share the name, so the text is asked
    rev, by = f.spec_revision(), user()
    with refused(rule):
        _set(rev, planned_effective_to=f.T1)
    f.submit(rev)
    with refused(rule):
        f.approve_revision(rev, by, effective_to=f.T1, planned_effective_to=f.T1)
    f.approve_revision(rev, by)
    _set(rev, effective_to=f.T1, planned_effective_to=f.T1)
    rev.refresh_from_db()
    assert rev.planned_effective_to == f.T1


def test_an_answer_names_a_failed_action_of_the_same_case_and_there_is_one_live_answer() -> None:
    case, other = f.investigated(), f.investigated()
    a1, a2 = f.action(case, 1), f.action(case, 2)
    f.approve_plan(case)
    a1.refresh_from_db()
    a2.refresh_from_db()
    f.check(f.complete(a1), "NOT_EFFECTIVE")
    f.check(f.complete(a2))
    f.back_to_analysis(case)
    with refused("ck_quality_capa_action_answers_failed"):
        f.action(case, 3, supersedes=a2)
    with refused("ck_quality_capa_action_answers_failed"):
        f.action(other, 1, supersedes=a1)
    ans = f.action(case, 3, supersedes=a1)
    with refused("uq_quality_capa_action_one_live_answer"):
        f.action(case, 4, supersedes=a1)
    f.cancel(ans)  # a cancelled answer frees the place
    f.action(case, 4, supersedes=a1)


def test_inv26_verified_only_when_every_action_is_settled_and_one_is_effective() -> None:
    case = f.investigated()
    a1 = f.action(case, 1)
    f.approve_plan(case)
    a1.refresh_from_db()
    with refused("ck_quality_ncr_actions_effective"):
        f.verify(case)
    f.cancel(a1)
    with refused("ck_quality_ncr_actions_effective"):  # only cancelled actions prove nothing
        f.verify(case)
    f.back_to_analysis(case)
    a2, a3 = f.action(case, 2), f.action(case, 3)
    f.approve_plan(case)
    a2.refresh_from_db()
    a3.refresh_from_db()
    helper = user()
    f.check(f.complete(a2, helper))
    f.check(f.complete(a3), "NOT_EFFECTIVE")
    with refused("ck_quality_ncr_actions_effective"):  # a3 failed and has no answer
        f.verify(case)
    f.back_to_analysis(case)
    a4 = f.action(case, 4, supersedes=a3)
    f.approve_plan(case)
    a4.refresh_from_db()
    f.check(f.complete(a4), "NOT_EFFECTIVE")
    f.back_to_analysis(case)
    a5 = f.action(case, 5, supersedes=a4)
    f.approve_plan(case)
    a5.refresh_from_db()
    with refused("ck_quality_ncr_actions_effective"):
        f.verify(case)
    f.check(f.complete(a5))  # a chain a3 <- a4 <- a5 is settled by its end
    for who in (a2.owner, helper):  # who owns an action, and who did it for him
        with refused("ck_quality_ncr_verified_by_other"):
            f.verify(case, who)
    with refused("ck_quality_ncr_evidence_required"):
        f.verify(case, with_evidence=False)
    f.verify(case)
    with refused("ck_quality_ncr_evidence_required"):
        f.close(case, with_evidence=False)
    f.close(case)
    _commit_checks()


def test_n86_a_case_needs_a_corrective_action_that_worked() -> None:
    case = f.investigated()
    prevent = f.action(case, 1, kind="PREVENTIVE")
    with refused("ck_quality_ncr_corrective_action"):
        f.approve_plan(case)
    correct = f.action(case, 2)
    f.approve_plan(case)
    prevent.refresh_from_db()
    correct.refresh_from_db()
    f.check(f.complete(prevent))
    f.cancel(correct)
    with refused("ck_quality_ncr_corrective_action"):
        f.verify(case)
    f.back_to_analysis(case)  # no dead end: a new corrective action is planned
    again = f.action(case, 3)
    f.approve_plan(case)
    again.refresh_from_db()
    f.check(f.complete(again))
    f.verify(case)


def test_evidence_is_clean_fits_its_stage_and_is_unique() -> None:
    case = f.ncr()
    ev = f.evidence(case)
    with refused("uq_quality_ncr_evidence_document"):
        f.evidence(case, document_revision=ev.document_revision)
    with refused("FILE_NOT_RELEASED"):
        f.evidence(case, document_revision=f.clean_file(user(), clean=False))
    for stage in ("ACTION_COMPLETION", "EFFECTIVENESS"):
        with refused("ck_quality_ncr_evidence_stage_reference"):
            f.evidence(case, stage)
    for stage in ("VERIFICATION", "CLOSURE"):  # never collected in advance
        with refused("ck_quality_ncr_evidence_stage_state"):
            f.evidence(case, stage)
    other = f.investigated()
    act = f.action(other)
    with refused("ck_quality_ncr_evidence_action"):  # another case, and not approved
        f.evidence(case, "ACTION_COMPLETION", capa_action=act)
    assert QualityNcrEvidence.objects.filter(ncr=case).count() == 1


def test_defect_report_triage() -> None:
    rep, case = f.defect_report(), f.ncr()
    QualityDefectReportEvidence.objects.create(
        defect_report=rep, document_revision=f.clean_file(user()), added_by=user()
    )
    with refused("FILE_NOT_RELEASED"):
        QualityDefectReportEvidence.objects.create(
            defect_report=rep, document_revision=f.clean_file(user(), clean=False), added_by=user()
        )
    triage = {"triage_note": f.NOTE, "triaged_by": user(), "triaged_at": Now()}
    with refused("ck_quality_defect_report_linked"):
        f.step(rep, user(), "LINKED_TO_NCR", **triage)
    with refused("ck_quality_defect_report_linked"):
        f.step(rep, user(), "DISMISSED", ncr=case, **triage)
    with refused("ck_quality_defect_report_triaged"):
        f.step(rep, user(), "DISMISSED")
    with refused("ck_quality_defect_report_"):  # the triage columns go with the triage only
        _set(rep, **triage)
    with refused("ck_quality_defect_report_linked"):
        _set(rep, ncr=case)
    with refused("immutable_column"):
        _set(rep, description_fa="متن دیگر")
    f.step(rep, user(), "LINKED_TO_NCR", ncr=case, **triage)
    with refused("terminal_immutable"):
        _set(rep, status="REPORTED")
    with refused("ck_quality_defect_report_evidence_open_only"):
        QualityDefectReportEvidence.objects.create(
            defect_report=rep, document_revision=f.clean_file(user()), added_by=user()
        )


# ======================================================================================== deviation permit
def test_permit_grades_go_with_the_kind_and_a_revision_is_compulsory() -> None:
    g = f.product_grades()
    ser, rev = f.a_serial(), f.spec_revision()  # a draft may still name a draft standard
    base: dict[str, Any] = {"serial": ser, "spec_revision": rev}
    f.permit(g["A+"], g["B"], **base)
    f.permit(**base)
    f.permit(serial=ser, technical_package=f6.released_package(ser.style_revision, user(), user()))
    for bad in (
        {"kind": "GRADE_DIFFERENCE"},
        {"kind": "GRADE_DIFFERENCE", "required_grade": g["A"]},
        {"kind": "GRADE_DIFFERENCE", "accepted_grade": g["A"]},
        {"kind": "APPEARANCE_CHANGE", "required_grade": g["A"], "accepted_grade": g["B"]},
        {"kind": "PROCESS_CHANGE", "accepted_grade": g["B"]},
    ):
        with refused("ck_quality_deviation_permit"):
            f.permit(**base, **bad)
    with refused("ck_quality_deviation_permit_grades_by_kind"):
        f.permit(**base, kind="MATERIAL_SUBSTITUTION", accepted_grade=g["B"])
    with refused("ck_quality_deviation_permit_names_revision"):
        f.permit(g["A+"], g["B"], serial=ser, spec_revision=None)
    for req, acc in (("A", "A"), ("B", "A"), ("C", "A+")):  # same or higher needs no permit (Q1)
        with refused("ck_quality_deviation_permit_"):
            f.permit(g[req], g[acc], **base)
    for grade in (f.grade(rank=9), f.grade(applies_to="MATERIAL"), f.grade()):  # unapproved = refuse
        with refused("ck_quality_deviation_permit_lower_grade"):
            f.permit(g["A"], grade, **base)
    wrong: list[dict[str, Any]] = [{"quantity": 0}, {"unit_id": "SYN"}, {"valid_to": f.T0}]
    for over in wrong:
        with refused("quality_deviation_permit"):
            f.permit(**base, **over)


def test_permit_flow_second_person_window_and_used_up_is_no_state() -> None:
    maker, submitter = user(), user()
    now = datetime.now(UTC)
    dp = f.permit(created_by=maker, valid_from=now - timedelta(days=1), valid_to=now + timedelta(days=1))
    _set(dp, quantity=7)
    with refused("ck_quality_deviation_permit_approval_submitted"):
        f.approval(dp)
    f.submit(dp, submitter)
    with refused("ck_quality_deviation_permit_frozen"):
        _set(dp, quantity=70)
    with refused("ck_quality_deviation_permit_has_approval"):
        f.step(dp, user(), "APPROVED", approved_at=Now())
    for who in (maker, submitter):
        with refused("ck_quality_deviation_permit_approval_by_other"):
            f.approval(dp, by=who)
        with refused("ck_quality_deviation_permit_ended_by_other"):
            f.step(dp, who, "REJECTED", rejected_by=who, rejected_at=Now(), reject_reason=f.NOTE)
    f.approval(dp, "COMMERCIAL")
    with refused("uq_quality_deviation_permit_approval_capacity"):
        f.approval(dp, "COMMERCIAL")
    f.approve_permit(dp)
    assert "EXHAUSTED" not in DeviationState.values  # REV-1208: derived from the open quantity
    with refused("ck_quality_deviation_permit_lifecycle"):
        f.step(dp, user(), "EXHAUSTED")
    with refused("ck_quality_deviation_permit_window_over"):
        f.step(dp, user(), "EXPIRED")
    with refused("ck_quality_deviation_permit_ended_by_other"):
        f.step(dp, maker, "REVOKED", revoked_by=maker, revoked_at=Now(), revoke_reason=f.NOTE)
    by = user()
    f.step(dp, by, "REVOKED", revoked_by=by, revoked_at=Now(), revoke_reason=f.NOTE)
    with refused("terminal_immutable"):
        _set(dp, state="APPROVED")
    f.step(f.permit_past_its_window(), user(), "EXPIRED")
    assert QualityDeviationPermit.objects.filter(state="EXPIRED").count() == 1


def test_q6_a_lower_grade_is_approved_by_quality_and_commercial_with_consent() -> None:
    """DEC-019 Q6 (employer card, 2026-12-23 04:34 UTC)."""
    g = f.product_grades()
    now = datetime.now(UTC)
    window = {"valid_from": now - timedelta(days=1), "valid_to": now + timedelta(days=1)}

    def approve(dp: QualityDeviationPermit) -> None:
        f.step(dp, user(), "APPROVED", approved_at=Now())

    dp = f.submit(f.permit(g["A"], g["B"], **window))
    one = f.approval(dp, "QA").approved_by
    with refused("ck_quality_deviation_permit_two_approvers"):
        approve(dp)
    f.approval(dp, "ENGINEERING")  # another capacity does not stand in for commercial
    with refused("ck_quality_deviation_permit_two_approvers"):
        approve(dp)
    with refused("ck_quality_deviation_permit_approval_two_people"):
        f.approval(dp, "COMMERCIAL", by=one)
    f.approval(dp, "COMMERCIAL")
    approve(dp)
    only_commercial = f.submit(f.permit(g["A"], g["B"], **window))
    f.approval(only_commercial, "COMMERCIAL")
    with refused("ck_quality_deviation_permit_two_approvers"):
        approve(only_commercial)
    no_consent = f.submit(f.permit(g["A"], g["B"], customer_consent_document_revision=None, **window))
    f.approval(no_consent, "QA")
    f.approval(no_consent, "COMMERCIAL")
    with refused("ck_quality_deviation_permit_consent"):
        approve(no_consent)


def test_q6_two_rows_of_one_person_are_not_two_people() -> None:
    """The last check does not trust the check of each approval (two transactions could pass that one)."""
    g = f.product_grades()
    dp = f.submit(f.permit(g["A"], g["B"]))
    one = f.approval(dp, "QA").approved_by
    with connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute(
            "ALTER TABLE quality_deviation_permit_approval"
            " DISABLE TRIGGER trg_quality_deviation_permit_approval_guard"
        )
        f.approval(dp, "COMMERCIAL", by=one)
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute(
            "ALTER TABLE quality_deviation_permit_approval"
            " ENABLE TRIGGER trg_quality_deviation_permit_approval_guard"
        )
        cur.execute("SET CONSTRAINTS ALL DEFERRED")
    with refused("ck_quality_deviation_permit_two_approvers"):
        f.step(dp, user(), "APPROVED", approved_at=Now())


def test_permit_is_refused_when_its_grade_was_retired_before_the_approval() -> None:
    g = f.product_grades()
    low = f.approve_code(f.grade("SYN-R", rank=9))  # a decided grade is never retired (REV-1241)
    dp = f.submit(f.permit(g["A"], low))
    f.approval(dp)
    f.step(low, user(), "RETIRED")
    with refused("ck_quality_deviation_permit_lower_grade"):
        f.step(dp, user(), "APPROVED", approved_at=Now())


def test_consent_file_is_clean() -> None:
    dp = f.permit()
    with refused("FILE_NOT_RELEASED"):
        _set(dp, customer_consent_document_revision=f.clean_file(user(), clean=False))
    _set(dp, customer_consent_document_revision=f.clean_file(user()))


# ======================================================================================rework of the review
def test_rev1220_nobody_decides_a_code_he_edited() -> None:
    """The first probe of REV-1220: B changes A's proposal, then approves it."""
    a, b, c = user(), user(), user()
    for obj, change, table in (
        (f.grade("A+", maker=a), {"name_fa": "نام ساختگی دیگر"}, "quality_grade"),
        (f.defect(approved=False, created_by=a), {"severity": "MAJOR"}, "quality_defect"),
    ):
        _set(obj, updated_by=b, **change)
        _set(obj, updated_by=c, **change)  # B is not the last editor any more
        for who in (b, c):
            with refused(f"ck_{table}_decided_by_editor"):
                f.approve_code(obj, who)
        obj.refresh_from_db()
        assert obj.content_editors == [a.pk, b.pk, c.pk]
        with refused(f"ck_{table}_editors_database_only"):
            _set(obj, content_editors=[])
        with refused(f"ck_{table}_editor_named"):
            _set(obj, updated_by=None, **change)
        f.approve_code(obj)
        with refused(f"ck_{table}_frozen"):
            _set(obj, content_editors=[])


def test_rev1220_nobody_decides_a_revision_whose_rows_he_wrote() -> None:
    """The second probe: B writes criteria, characteristics or sampling rows of A's draft, A submits."""
    grade = f.product_grades()["A"]
    a = user()

    def char(rev: Any, who: Any) -> Any:
        return f.characteristic(rev, created_by=who)

    def crit(rev: Any, who: Any) -> Any:
        return f.criterion(rev, grade, created_by=who)

    def rule(rev: Any, who: Any) -> Any:
        return QualitySamplePlanRule.objects.create(
            sample_plan_revision=rev, rule_no=1, quantity_from=1, created_by=who
        )

    for make, write, column in (
        (f.spec_revision, char, "name_fa"),
        (f.spec_revision, crit, "criterion_fa"),
        (f.sample_plan_revision, rule, "sample_size"),
    ):
        rev, b, c, d = make(created_by=a), user(), user(), user()
        table = rev._meta.db_table
        row = write(rev, b)
        _set(row, updated_by=c, **{column: 3 if column == "sample_size" else "متن ساختگی"})
        _set(rev, updated_by=d, change_reason="دلیل ساختگی دیگر")
        with refused("_editor_named"):
            write(make(created_by=a), None)
        f.submit(rev, a)
        for who in (b, c, d):
            with refused(f"ck_{table}_decided_by_editor"):
                f.approve_revision(rev, who)
            with refused(f"ck_{table}_decided_by_editor"):
                f.step(rev, who, "REJECTED", decided_by=who, decided_at=Now(), decision_reason=f.NOTE)
        f.approve_revision(rev)


def test_rev1220_nobody_approves_a_permit_he_edited() -> None:
    """The third probe: B raises the quantity of A's draft, A submits, B approves."""
    a, b = user(), user()
    dp = f.permit(created_by=a)
    _set(dp, updated_by=b, quantity=5000)
    f.submit(dp, a)
    with refused("ck_quality_deviation_permit_approval_by_other"):
        f.approval(dp, by=b)
    f.approve_permit(dp)


def test_rev1220_nobody_approves_a_plan_he_edited() -> None:
    """The fourth probe: B rewrites a planned action. The same for the content of the case."""
    b, c, d = user(), user(), user()
    case = f.ncr()
    _set(case, updated_by=c, severity="MAJOR")
    QualityNcrDefect.objects.create(ncr=case, defect=f.defect(), created_by=d)
    case.refresh_from_db()
    f.investigate(f.contain(case))
    _set(f.action(case), updated_by=b, description_fa="شرح ساختگی دیگر")
    for who in (b, c, d):
        with refused("ck_quality_ncr_plan_approved_by_other"):
            f.approve_plan(case, who)
    f.approve_plan(case)
    _commit_checks()


def test_rev1221_verification_needs_a_file_of_the_current_plan() -> None:
    case = f.investigated()
    first = f.action(case)
    f.approve_plan(case)
    first.refresh_from_db()
    early = f.evidence(case, "VERIFICATION", added_at=f.T1)  # the time is set by the database
    early.refresh_from_db()
    assert early.added_at < f.T1
    f.check(f.complete(first), "NOT_EFFECTIVE")
    f.back_to_analysis(case)
    second = f.action(case, 2, supersedes=first)
    f.approve_plan(case)
    second.refresh_from_db()
    f.check(f.complete(second))
    with refused("ck_quality_ncr_evidence_required"):
        f.verify(case, with_evidence=False)
    f.verify(case)


def test_rev1222_an_approved_permit_is_usable() -> None:
    ser = f.a_serial()
    draft = f.spec_revision(f.spec(customer=ser.customer))
    foreign = f.approve_revision(f.submit(f.spec_revision()))
    material = f.approve_revision(
        f.submit(f.spec_revision(f.spec(subject="MATERIAL", material=f6.material()[0])))
    )
    for rev in (draft, foreign, material):
        with refused("ck_quality_deviation_permit_standard_usable"):
            f.approve_permit(f.submit(f.permit(serial=ser, spec_revision=rev)))
    f.approve_revision(f.submit(draft))
    f.approve_permit(f.submit(f.permit(serial=ser, spec_revision=draft)))
    waiting = f.submit(f.permit(serial=ser, spec_revision=draft))
    f.end_revision(draft, "RETIRED")
    with refused("ck_quality_deviation_permit_standard_usable"):
        f.approve_permit(waiting)
    now = datetime.now(UTC)
    over = f.permit(valid_from=now - timedelta(days=2), valid_to=now - timedelta(days=1))
    with refused("ck_quality_deviation_permit_window_open"):
        f.approve_permit(f.submit(over))
    other = f6.released_package(f.a_serial().style_revision, user(), user())
    with refused("ck_quality_deviation_permit_package_of_serial"):
        f.approve_permit(f.submit(f.permit(serial=ser, technical_package=other)))
    own = f6.released_package(ser.style_revision, user(), user())
    f.approve_permit(f.submit(f.permit(serial=ser, technical_package=own)))


def test_rev1223_a_new_row_names_no_approver() -> None:
    by = user()
    for given in ({"approved_by": by}, {"approved_at": Now()}, {"approved_by": by, "approved_at": Now()}):
        with refused("ck_quality_grade_approved"):
            f.grade("A+", **given)
        with refused("ck_quality_defect_approved"):
            f.defect(approved=False, **given)


def test_rev1225_a_defect_code_fits_the_subject_of_the_case() -> None:
    lot = f6.lot(f6.material()[0], user())
    on_lot, on_serial = f.ncr(subject_kind="MATERIAL_LOT", material_lot=lot), f.ncr()
    for case, fits, wrong in ((on_lot, "MATERIAL", "PRODUCT"), (on_serial, "PRODUCT", "MATERIAL")):
        for scope in (fits, "BOTH"):
            QualityNcrDefect.objects.create(ncr=case, defect=f.defect(applies_to=scope), created_by=user())
        with refused("ck_quality_ncr_defect_subject"):
            QualityNcrDefect.objects.create(ncr=case, defect=f.defect(applies_to=wrong), created_by=user())


def test_rev1225_an_approved_standard_has_a_start_and_windows_never_overlap() -> None:
    sp = f.spec()
    first, second, third = (f.submit(f.spec_revision(sp, n)) for n in (1, 2, 3))
    with refused("ck_quality_spec_revision_effective_approved"):
        f.approve_revision(first, effective_from=None)
    f.approve_revision(first, effective_from=f.T0)
    with refused("ex_quality_spec_revision_in_force"):  # the first one has no end yet
        f.approve_revision(second, effective_from=f.T1)
    with refused("ck_quality_spec_revision_effective_window"):
        _set(first, effective_to=f.T0 - timedelta(days=1))
    with refused("ck_quality_spec_revision_effective_window"):
        f.step(first, user(), "SUPERSEDED")  # an ended revision says when it ended
    _set(first, effective_to=f.T1)
    f.approve_revision(second, effective_from=f.T1)  # no gap: the first one stays APPROVED until then
    assert QualitySpecRevision.objects.filter(spec=sp, status="APPROVED").count() == 2
    with refused("ex_quality_spec_revision_in_force"):
        f.approve_revision(third, effective_from=f.T0)
    with refused("ex_quality_spec_revision_in_force"):
        _set(first, effective_to=None)
    with refused("ck_quality_spec_revision_window_not_rewritten"):
        _set(third, effective_to=f.T1)
    running = f.approve_revision(f.submit(f.spec_revision()), effective_from=datetime(2020, 1, 1, tzinfo=UTC))
    with refused("ck_quality_spec_revision_window_not_rewritten"):
        _set(running, effective_to=datetime(2020, 6, 1, tzinfo=UTC))


def test_rev1226_step_columns_of_an_action_and_a_permit_are_written_once() -> None:
    case = f.investigated()
    act = f.action(case)
    f.approve_plan(case)
    act.refresh_from_db()
    f.complete(act)
    for change in (
        {"completion_note": "یادداشت ساختگی دیگر"},
        {"approved_by": user()},
        {"approved_at": f.T1},
    ):
        with refused("ck_quality_capa_action_step_columns"):
            _set(act, **change)
    dp = f.approve_permit(f.submit(f.permit()))
    for change in ({"approved_at": f.T1}, {"submitted_by": user()}, {"submitted_at": f.T1}):
        with refused("ck_quality_deviation_permit_step_columns"):
            _set(dp, **change)
