"""PHASE_08 / 08.2b (WORK-AHEAD) schema contract of product inspection, QC decision, release and returns:
names, CHECK / UNIQUE / FK / trigger guards. Synthetic data only (``phase08_product_factories``).

Rules touched at DB level (docs/discovery/PHASE_08_DISCOVERY.md): P08-INV-01, -02, -04 to -08, -11 to -14,
-17, -18, -20 to -25; DEC-145 (every piece is inspected without an approved sampling table)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from importlib import import_module
from typing import Any

import pytest
from django.apps import apps
from django.db.models.functions import Now

from platform_core.commercial.models import CustomerOrder
from platform_core.devtools import phase08_factories as f
from platform_core.devtools import phase08_product_factories as p
from platform_core.devtools import phase09_factories as f9
from platform_core.devtools.phase01_factories import user
from platform_core.production.calibration import Calibration, calibration_state
from platform_core.production.models import CalibrationRecord, MeasuringInstrument
from platform_core.quality import product_models as q
from platform_core.tests import phase08_names as names
from platform_core.tests.test_phase08_schema import _catalogue as _catalogue  # pytest fixture (autouse)
from platform_core.tests.test_phase08_schema import _commit_checks, _rows, _set, refused

pytestmark = pytest.mark.django_db
GUARDS = import_module(f"platform_core.migrations.{names.PRODUCT_GUARDS}")
SEED = import_module(f"platform_core.migrations.{names.PRODUCT_ROLLBACK_GUARD}")
TABLES = list(names.PRODUCT_TABLES)
Q = q  # the models


@pytest.fixture
def goods() -> p.Goods:
    return p.Goods()


# ======================================================================================== structure
def test_tables_models_and_rollback_guard_agree() -> None:
    module = "platform_core.quality.product_models"
    models = {m._meta.db_table for m in apps.get_models() if m.__module__ == module}
    assert models == set(TABLES) == set(SEED.DATA_TABLES)
    assert len(TABLES) == len(set(TABLES)) == 17
    for t in TABLES:
        assert _rows(f"SELECT count(*) FROM public.{t}") == [(0,)], t  # noqa: S608 - fixed table names


def test_names_foreign_keys_and_types_follow_the_convention() -> None:
    cons = _rows(
        "SELECT c.conname, t.relname, c.contype, c.confdeltype FROM pg_constraint c "
        "JOIN pg_class t ON t.oid = c.conrelid WHERE t.relname = ANY(%s)",
        [TABLES],
    )
    prefix = {"c": "ck_", "f": "fk_", "u": "uq_", "t": "trg_"}
    assert not [n for n, _t, k, _d in cons if k != "p" and not str(n).startswith(prefix.get(str(k), "?"))]
    assert {d for _n, _t, k, d in cons if k == "f"} == {"a"}
    indexes = _rows("SELECT indexname FROM pg_indexes WHERE tablename = ANY(%s)", [TABLES])
    assert not [
        n for (n,) in indexes if not str(n).startswith(("ix_", "uq_")) and not str(n).endswith("_pkey")
    ]
    live = {str(r[0]) for r in cons} | {str(n) for (n,) in indexes}
    declared = {
        c.name
        for m in apps.get_models()
        if m._meta.db_table in TABLES
        for c in [*m._meta.constraints, *m._meta.indexes]
    }
    assert declared - live == set()
    unindexed = _rows(
        "SELECT t.relname, c.conname FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE c.contype = 'f' AND t.relname = ANY(%s) AND NOT EXISTS ("
        "  SELECT 1 FROM pg_index i WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1])",
        [TABLES],
    )
    assert unindexed == []
    cols = _rows(
        "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = ANY(%s)", [TABLES]
    )
    assert not [c for c in cols if c[1] in ("real", "double precision", "money")]
    assert {t for n, t in cols if n.endswith("_at")} == {"timestamp with time zone"}
    assert {t for n, t in cols if n in ("return_id", "receipt_id", "shipment_line_id")} == {"uuid"}


def test_the_ids_that_other_phases_store_are_uuids() -> None:
    """PHASE_07 stores disposition, reversal and release ids; PHASE_09 puts a foreign key on the release."""
    for t in ("quality_release_record", "quality_disposition", "quality_disposition_reversal"):
        assert _rows(
            "SELECT data_type FROM information_schema.columns WHERE table_name = %s AND column_name = 'id'",
            [t],
        ) == [("uuid",)]


def test_no_row_is_deleted_and_evidence_is_append_only(goods: p.Goods) -> None:
    assert set(GUARDS.NO_DELETE) | set(GUARDS.APPEND_ONLY) == set(TABLES)
    trig = {
        str(r[0])
        for r in _rows(
            "SELECT g.tgname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
            "WHERE NOT g.tgisinternal AND c.relname = ANY(%s)",
            [TABLES],
        )
    }
    assert {f"trg_{t}_no_delete" for t in GUARDS.NO_DELETE} <= trig
    assert {f"trg_{t}_append_only" for t in GUARDS.APPEND_ONLY} <= trig
    rec = goods.released(4)
    with refused("append-only"):
        Q.QualityDispositionLine.objects.filter(pk=rec.disposition_line.pk).update(quantity=3)
    with refused("append-only"):
        Q.QualityReleaseRecord.objects.filter(pk=rec.pk).delete()


def test_the_whole_path_runs() -> None:
    assert p.seed_product_quality() == {"records": 4, "withdrawn": 1, "given_back": 1, "issued": 1}


# ======================================================================================== inspection
def test_an_inspection_copies_the_order_and_pins_the_standard_in_force(goods: p.Goods) -> None:
    assert goods.spec is not None
    sub = goods.submission(5)
    other = p.Goods(grades=goods.grades)
    for over, rule in (
        ({"serial": other.serial}, "ck_quality_inspection_serial"),
        ({"required_grade_text": "B", "required_grade": goods.grades["B"]}, "required_as_ordered"),
        ({"required_order_version": 99}, "required_as_ordered"),
        ({"required_grade": None, "required_grade_mapping": "NOT_MAPPED"}, "required_as_ordered"),
        ({"spec_revision": other.spec}, "standard_in_force"),
        ({"spec_revision": f.spec_revision(goods.spec.spec, 2)}, "standard_in_force"),
        (
            {"sample_plan_revision": f.approve_revision(f.submit(f.sample_plan_revision()))},
            "plan_of_standard",
        ),
        ({"kind": "RETURN"}, "ck_quality_inspection_s"),
        ({"created_by": None}, "ck_quality_inspection_starter"),
    ):
        with refused(rule):
            goods.inspection(sub, **over)
    insp = goods.inspection(sub)
    f.end_revision(goods.spec, "RETIRED")  # it keeps the revision it pinned (P08-INV-02)
    for cols in ({"spec_revision": None}, {"required_grade_text": "B"}, {"serial": other.serial}):
        with refused("immutable_column"):
            _set(insp, **cols)
    with refused("standard_in_force"):
        goods.inspection(goods.submission(1))
    assert other.spec is not None  # retired, although its window is still open
    f.step(other.spec, user(), "RETIRED", effective_to=Now() + timedelta(days=1))
    with refused("standard_in_force"):
        other.inspection(other.submission(1))


@pytest.mark.parametrize("text", ["a+", "A+ ", None])
def test_a_text_that_is_no_approved_grade_code_stays_unmapped(text: str | None) -> None:
    g = p.Goods(required=text)
    insp = g.inspected(g.submission(2), 2)
    assert insp.required_grade is None
    assert insp.required_grade_mapping == ("NOT_MAPPED" if text else "NO_REQUIREMENT")
    with refused("ck_quality_release_record_required_grade"):
        g.decide(insp, [("RELEASED", "UNDECIDED", 2, "A+", None)])
    g.decide(insp, [("HOLD", "UNDECIDED", 2, None, None)])  # the pieces can still be held


def test_one_open_inspection_per_submission_and_its_life_cycle(goods: p.Goods) -> None:
    sub = goods.submission(5)
    insp = goods.inspection(sub)
    with refused("uq_quality_inspection_one_open_submission"):
        goods.inspection(sub)
    by = user()
    with refused("ck_quality_inspection_lifecycle"):
        f.step(insp, by, "DECIDED", decided_by=by, decided_at=Now())
    p.cancel_inspection(insp)
    with refused("terminal"):
        _set(insp, note="x")
    again = p.submit_inspection(goods.inspection(sub), 5)
    with refused("ck_quality_inspection_frozen"):
        _set(again, inspected_quantity=4)
    with refused("ck_quality_inspection_step_columns"):
        _set(again, inspected_by=by)
    with refused("ck_quality_inspection_has_disposition"):
        f.step(again, by, "DECIDED", decided_by=by, decided_at=Now())


def test_dec145_every_open_piece_is_inspected_without_a_sampling_table(goods: p.Goods) -> None:
    sub = goods.submission(10)
    insp = goods.inspection(sub)
    for qty in (9, 11):
        with refused("ck_quality_inspection_quantity"):
            p.submit_inspection(insp, qty)
    goods.decide(
        p.submit_inspection(insp, 10),
        [("RELEASED", "UNDECIDED", 6, "A+", None), ("HOLD", "UNDECIDED", 3, None, None)],
    )
    later = goods.inspection(sub)  # 3 held and 1 undecided are left
    for qty in (3, 5):
        with refused("ck_quality_inspection_quantity"):
            p.submit_inspection(later, qty)
    p.submit_inspection(later, 4)


def test_a_sampling_table_lowers_the_number_only_where_it_names_one() -> None:
    g = p.Goods(sample=(8, 3), quantity=40)
    assert g.spec is not None
    plan = g.spec.sample_plan_revision
    insp = g.inspection(g.submission(8), sample_plan_revision=plan)
    with refused("ck_quality_inspection_quantity"):
        p.submit_inspection(insp, 2)
    d = g.decide(p.submit_inspection(insp, 3), [("RELEASED", "UNDECIDED", 8, "A+", None)])
    assert d.sequence_no == 1
    full = g.inspection(g.submission(8))  # the table exists, but this inspection does not use it
    with refused("ck_quality_inspection_quantity"):
        p.submit_inspection(full, 3)
    beyond = g.inspection(g.submission(9), sample_plan_revision=plan)  # above the last range
    with refused("ck_quality_inspection_quantity"):
        p.submit_inspection(beyond, 8)
    p.submit_inspection(beyond, 9)


def test_a_sampling_table_that_is_silent_about_one_class_lowers_nothing() -> None:
    g = p.Goods(sample=(8, 3), silent_class=True)
    assert g.spec is not None
    insp = g.inspection(g.submission(8), sample_plan_revision=g.spec.sample_plan_revision)
    with refused("ck_quality_inspection_quantity"):
        p.submit_inspection(insp, 3)
    p.submit_inspection(insp, 8)


def test_values_belong_to_the_standard_and_are_judged_by_its_limits(goods: p.Goods) -> None:
    insp = goods.inspection(goods.submission(3))
    alien = f.characteristic(f.spec_revision())
    look = {"value": None, "visual_result": "CONFORMING"}
    for char, over, rule in (
        (alien, look, "measurement_characteristic"),
        (goods.width, look, "kind_unit"),
        (goods.width, {"value": Decimal(2), "uom": "cm"}, "kind_unit"),
        (goods.look, {"value": Decimal(2)}, "kind_unit"),
        (goods.width, {"value": Decimal("1.4")}, "measurement_judgement"),
        (goods.width, {"value": Decimal("2.6")}, "measurement_judgement"),
        (goods.width, {"value": Decimal(2), "judgement": "OUTSIDE"}, "measurement_judgement"),
        (goods.look, {"visual_result": "NON_CONFORMING"}, "measurement_judgement"),
        (goods.width, {"value": Decimal(2), "visual_result": "CONFORMING"}, "one_result"),
        (goods.width, {"value": Decimal(2), "sample_no": 0}, "sample_no"),
        (
            goods.width,
            {"value": Decimal(2), "instrument_calibration": "VALID"},
            "ck_quality_measurement_calibration",
        ),
        (goods.tool, {"value": Decimal(2), "judgement": "NOT_JUDGED"}, "calibration_true"),
    ):
        with refused(rule):
            p.measurement(insp, char, **over)
    first = p.measurement(insp, goods.width, value=Decimal("1.5"))
    p.measurement(insp, goods.width, value=Decimal("2.6"), judgement="OUTSIDE", sample_no=2)
    p.measurement(insp, goods.look, visual_result="NON_CONFORMING", judgement="OUTSIDE")
    p.measurement(
        insp, goods.tool, value=Decimal(9), judgement="NOT_JUDGED", instrument_calibration="NOT_VERIFIED"
    )
    with refused("uq_quality_measurement_first"):
        p.measurement(insp, goods.width, value=Decimal(2))
    with refused("supersedes_same"):
        p.measurement(insp, goods.width, value=Decimal(2), sample_no=2, supersedes=first)
    p.measurement(insp, goods.width, value=Decimal(2), supersedes=first)
    with refused("uq_quality_measurement_one_successor"):
        p.measurement(insp, goods.width, value=Decimal(2), supersedes=first)
    p.submit_inspection(insp, 3)
    with refused("ck_quality_measurement_draft_only"):
        p.measurement(insp, goods.width, value=Decimal(2), sample_no=3)


DAYS: list[list[tuple[int, int | None]]] = [
    [],
    [(-5, 5)],
    [(-5, 0)],
    [(-5, -1)],
    [(-5, 5), (-1, None)],
    [(-1, None), (0, 9)],
    [(-1, 9), (-1, None)],
    [(-2, 9), (-2, -1)],
]  # no day to come: PHASE_07 refuses such a record (0701, ck_maintenance_calibration_record_not_ahead)


@pytest.mark.parametrize("days", DAYS)
def test_inv14_the_calibration_state_is_the_one_of_the_register(
    goods: p.Goods, days: list[tuple[int, int | None]]
) -> None:
    today: date = _rows("SELECT (now() AT TIME ZONE 'Asia/Tehran')::date")[0][0]
    tool = MeasuringInstrument.objects.create(instrument_no=f"SYN-{uuid.uuid4().hex[:8]}", title_fa="ساختگی")
    records = []
    for done, until in days:
        end = None if until is None else today + timedelta(days=until)
        records.append(Calibration(today + timedelta(days=done), until is not None, end))
        CalibrationRecord.objects.create(
            instrument=tool,
            calibrated_on=today + timedelta(days=done),
            valid_until=end,
            result="FAIL" if until is None else "PASS",
            recorded_by=user(),
        )
    want = str(calibration_state(records, today))
    insp = goods.inspection(goods.submission(3))
    states = ("VALID", "EXPIRED", "FAILED", "NEVER_CALIBRATED")
    for i, state in enumerate(states):
        given = {"value": Decimal(2), "judgement": "NOT_JUDGED", "instrument": tool, "sample_no": i + 1}
        if state == want:
            p.measurement(insp, goods.tool, instrument_calibration=state, **given)
        else:
            with refused("calibration_true"):
                p.measurement(insp, goods.tool, instrument_calibration=state, **given)


def test_defects_and_files_of_an_inspection(goods: p.Goods) -> None:
    insp = goods.inspection(goods.submission(3))
    for over in (
        {"defect": f.defect(approved=False)},
        {"defect": f.defect(applies_to="MATERIAL")},
        {"severity": "CRITICAL"},
    ):
        with refused("ck_quality_inspection_defect_code"):
            p.found_defect(insp, **over)
    row = p.found_defect(insp)
    other = p.Goods(grades=goods.grades)
    with refused("defect_supersedes_same"):
        p.found_defect(other.inspection(other.submission(1)), supersedes=row)
    p.found_defect(insp, supersedes=row, quantity=2)
    p.evidence(inspection_defect=row)
    p.evidence(inspection=insp)
    with refused("clean_file"):
        p.evidence(inspection=insp, document_revision=f.clean_file(user(), clean=False))
    with refused("one_owner"):
        p.evidence(inspection=insp, inspection_defect=row)
    p.submit_inspection(insp, 3)
    with refused("ck_quality_inspection_defect_draft_only"):
        p.found_defect(insp)
    for owner in ({"inspection": insp}, {"inspection_defect": row}):
        with refused("ck_quality_product_evidence_draft_only"):
            p.evidence(**owner)


def test_grades_come_from_the_pinned_standard_of_the_customer(goods: p.Goods) -> None:
    by = user()
    insp = goods.inspection(goods.submission(5))
    unnamed = f.approve_code(f.grade("SYN-Z", rank=9))
    with refused("ck_quality_grade_result_standard"):
        p.grade_result(insp, unnamed, 1, by)
    p.grade_result(insp, goods.grades["A"], 3, by)
    with refused("ck_quality_grade_result_quantity"):
        p.grade_result(insp, goods.grades["A+"], 3, by)
    p.grade_result(insp, goods.grades["A+"], 5, by, proposal_no=2)
    with refused("ck_quality_grade_result_stage"):
        p.grade_result(insp, goods.grades["A+"], 5, by, stage="FINAL")
    without = p.Goods(grades=goods.grades, standard=False)
    bare = without.inspected(without.submission(2), 2)
    with refused("ck_quality_grade_result_standard"):
        p.grade_result(bare, goods.grades["A+"], 1, by)
    with refused("NO_APPROVED_SPEC"):
        without.decide(bare, [("RELEASED", "UNDECIDED", 2, "A+", None)])
    without.decide(bare, [("REWORK", "UNDECIDED", 2, None, None)])


# ======================================================================================== decision
def _start(i: q.QualityInspection, by: Any, g: p.Goods) -> None:
    pass  # created_by


def _measures(i: q.QualityInspection, by: Any, g: p.Goods) -> None:
    p.measurement(i, g.look, visual_result="CONFORMING", recorded_by=by)


def _finds(i: q.QualityInspection, by: Any, g: p.Goods) -> None:
    p.found_defect(i, recorded_by=by)


def _files(i: q.QualityInspection, by: Any, g: p.Goods) -> None:
    p.evidence(by, inspection=i)


def _files_defect(i: q.QualityInspection, by: Any, g: p.Goods) -> None:
    p.evidence(by, inspection_defect=p.found_defect(i))


def _proposes(i: q.QualityInspection, by: Any, g: p.Goods) -> None:
    p.grade_result(i, g.grades["A+"], 1, by)


@pytest.mark.parametrize("work", [_start, _measures, _finds, _files, _files_defect, _proposes])
def test_inv11_nobody_decides_on_an_inspection_he_worked_on(
    goods: p.Goods, work: Callable[[q.QualityInspection, Any, p.Goods], None]
) -> None:
    by, inspector = user(), user()
    insp = goods.inspection(goods.submission(4), by=by if work is _start else inspector)
    work(insp, by, goods)
    p.submit_inspection(insp, 4, inspector)
    part: list[p.Part] = [("RELEASED", "UNDECIDED", 4, "A+", None)]
    with refused("ck_quality_inspection_decided_by_outsider"):
        goods.decide(insp, part, by)
    with refused("ck_quality_inspection_decided_by"):
        goods.decide(insp, part, inspector)
    d = goods.decide(insp, part)
    rec = Q.QualityReleaseRecord.objects.get(disposition=d)
    with refused("ck_quality_release_record_by_outsider"):
        p.withdraw(rec, by)
    with refused("ck_quality_disposition_reversal_by_outsider"):
        Q.QualityDispositionReversal.objects.create(disposition=d, reason=f.NOTE, reversed_by=by)
    with refused("ck_quality_blocked_goods_disposition_by_outsider"):
        p.blocked(p.hold(rec), 1, decided_by=by)


def test_inv06_a_line_takes_at_most_what_its_source_holds(goods: p.Goods) -> None:
    sub = goods.submission(10)
    insp = goods.inspected(sub, 10)
    for parts in (
        [("SCRAP", "UNDECIDED", 11, None, None)],
        [("SCRAP", "UNDECIDED", 6, None, None), ("REWORK", "UNDECIDED", 5, None, None)],
        [("SCRAP", "HELD", 1, None, None)],
        [("HOLD", "UNDECIDED", 3, None, None), ("SCRAP", "HELD", 1, None, None)],
    ):
        with refused("ck_quality_disposition_line_quantity"):
            goods.decide(insp, parts)
    with refused("ck_quality_disposition_has_lines"):
        goods.decide(insp, [], booked=False)
    first = goods.decide(insp, [("HOLD", "UNDECIDED", 4, None, None), ("SCRAP", "UNDECIDED", 1, None, None)])
    second = goods.decide(goods.inspected(sub, 9), [("REWORK", "HELD", 3, None, None)])
    assert (first.sequence_no, second.sequence_no) == (1, 2)
    third = goods.inspected(sub, 6)  # 5 undecided, 1 held
    with refused("ck_quality_disposition_line_hold_undecided"):
        goods.decide(third, [("HOLD", "HELD", 1, None, None)])
    with refused("ck_quality_disposition_line_quantity"):
        goods.decide(third, [("SCRAP", "HELD", 2, None, None)])
    goods.decide(third, [("SCRAP", "HELD", 1, None, None), ("RELEASED", "UNDECIDED", 5, "A+", None)])
    with refused("ck_quality_inspection_quantity"):  # nothing is left to inspect
        goods.inspected(sub, 1)


def test_only_inspected_pieces_are_decided(goods: p.Goods) -> None:
    """A decision taken back while the next inspection is submitted opens pieces that nobody looked at."""
    sub = goods.submission(10)
    d = goods.decide(goods.inspected(sub, 10), [("RELEASED", "UNDECIDED", 6, "A+", None)])
    insp = goods.inspected(sub, 4)
    p.reverse(d)
    with refused("ck_quality_disposition_line_inspected"):
        goods.decide(insp, [("SCRAP", "UNDECIDED", 5, None, None)])
    goods.decide(insp, [("SCRAP", "UNDECIDED", 4, None, None)])


def test_a_grade_only_at_the_final_gate_and_only_as_decided(goods: p.Goods) -> None:
    g = p.Goods(grades=goods.grades, mid_gate=True)
    insp = g.inspected(g.submission(5, "mid"), 5)
    with refused("ck_quality_grade_result_final_gate"):
        g.decide(insp, [("RELEASED", "UNDECIDED", 5, "A+", None)])
    d = g.decide(insp, [("RELEASED", "UNDECIDED", 5, None, None)])  # no grade, no release record
    assert not Q.QualityReleaseRecord.objects.filter(disposition=d).exists()
    line = Q.QualityDispositionLine.objects.get(disposition=d)
    with refused("ck_quality_release_record_final_gate"):
        g.record(line, grade=g.grades["A+"])

    at_final = goods.inspected(goods.submission(5), 5)
    with refused("grade_final_gate"):
        goods.decide(at_final, [("RELEASED", "UNDECIDED", 5, None, None)])
    with refused("grade_released"):
        goods.decide(at_final, [("SCRAP", "UNDECIDED", 5, "A+", None)])

    def ungraded() -> None:
        by = goods._final(at_final, [("A+", 2)], None)
        Q.QualityDispositionLine.objects.create(
            disposition=p.disposition(at_final, by),
            line_no=1,
            kind="RELEASED",
            source="UNDECIDED",
            quantity=3,
            grade=goods.grades["A+"],
        )

    with refused("ck_quality_disposition_line_final_grade"):
        ungraded()


def test_a_decision_belongs_to_its_inspection_and_is_numbered(goods: p.Goods) -> None:
    sub, other = goods.submission(3), goods.submission(4)
    alien = p.Goods(grades=goods.grades).submission(1)
    insp = goods.inspected(sub, 3)
    by = goods._final(insp, [("A+", 3)], None)
    over: dict[str, Any]
    for over, rule in (
        ({"qc_submission": other}, "of_inspection"),
        ({"decided_by": user()}, "of_inspection"),
        ({"sequence_no": 2}, "next_number"),
    ):
        with refused(rule):
            p.disposition(insp, by, **over)
    d = p.disposition(insp, by)
    with refused("uq_quality_disposition"):
        p.disposition(insp, by)
    with refused("ck_quality_grade_result_stage"):  # the decision is written already
        p.grade_result(insp, goods.grades["A"], 1, by, stage="FINAL")
    line = Q.QualityDispositionLine.objects.create(
        disposition=d, line_no=1, kind="RELEASED", source="UNDECIDED", quantity=3, grade=goods.grades["A+"]
    )
    with refused("ck_quality_disposition_released_has_record"):
        pass
    for over in ({"quantity": 2}, {"grade": goods.grades["A"]}, {"released_by": user()}):
        with refused("ck_quality_release_record_as_decided"):
            goods.record(line, **over)
    for over in ({"unit_id": "PAIR"}, {"qc_submission": alien}):
        with refused("ck_quality_release_record_batch"):
            goods.record(line, **over)
    goods.record(line)
    with refused("uq_quality_release_record_line"):
        goods.record(line)
    with refused("ck_quality_disposition_booked"):
        pass
    goods.tell(d, pack=False)
    _commit_checks()


def test_inv24_a_decision_is_taken_back_once_and_whole(goods: p.Goods) -> None:
    sub = goods.submission(10)
    d = goods.decide(
        goods.inspected(sub, 10),
        [("RELEASED", "UNDECIDED", 6, "A+", None), ("HOLD", "UNDECIDED", 4, None, None)],
    )
    later = goods.decide(goods.inspected(sub, 4), [("SCRAP", "HELD", 1, None, None)])
    with refused("reversal_held_decided"):
        p.reverse(d)
    p.reverse(later)

    def bare() -> q.QualityDispositionReversal:
        return Q.QualityDispositionReversal.objects.create(disposition=d, reason=f.NOTE, reversed_by=user())

    with refused("ck_quality_disposition_reversal_withdraws"):
        p.evidence(disposition_reversal=bare())
    p.withdraw(Q.QualityReleaseRecord.objects.get(disposition=d))
    with refused("ck_quality_disposition_reversal_evidence"):
        bare()
    r = bare()
    assert r.pk != d.pk  # its own id
    p.evidence(disposition_reversal=r)
    with refused("ck_quality_disposition_reversal_booked"):
        pass
    p.book(goods.order, lambda b: b.reverse_disposition(d.pk, r.pk, f.NOTE))
    _commit_checks()
    with refused("uq_quality_disposition_reversal_once"):
        p.reverse(later)
    again = goods.decide(goods.inspected(sub, 10), [("RELEASED", "UNDECIDED", 10, "A+", None)])
    assert again.sequence_no == 3


# ======================================================================================== release record
def test_inv17_the_content_of_a_release_never_changes(goods: p.Goods) -> None:
    rec = goods.released(4)
    for cols in ({"quantity": 5}, {"grade": goods.grades["A"]}, {"customer_return_id": uuid.uuid4()}):
        with refused("immutable_column"):
            _set(rec, **cols)
    with refused("ck_quality_release_record_step_columns"):
        _set(rec, withdrawn_by=user(), withdrawn_at=Now(), withdrawal_reason=f.NOTE)
    p.withdraw(rec)
    _commit_checks()
    with refused("terminal"):
        f.step(rec, user(), "ACTIVE")


def test_qc01_a_lower_grade_needs_the_permit_that_fits(goods: p.Goods) -> None:
    sub = goods.submission(6)
    insp = goods.inspected(sub, 6)
    now = datetime.now(UTC)
    other = p.Goods(grades=goods.grades)

    def release(grade: str, permit: Any, qty: int = 6) -> None:
        goods.decide(insp, [("RELEASED", "UNDECIDED", qty, grade, permit)])

    with refused("DEVIATION_PERMIT_NOT_NAMED"):
        release("A", None)
    draft = f.permit(goods.grades["A+"], goods.grades["A"], serial=goods.serial, spec_revision=goods.spec)
    revoked = goods.permit()
    f.step(revoked, user(), "REVOKED", revoked_by=user(), revoked_at=Now(), revoke_reason=f.NOTE)
    for permit in (
        draft,
        revoked,
        other.permit(),
        goods.permit("B"),  # another accepted grade: a grade between is not covered (DEC-019 Q6)
        goods.permit(valid_from=now + timedelta(days=1)),
        goods.permit(unit_id="PAIR"),
    ):
        with refused("ck_quality_release_record_permit_matches"):
            release("A", permit)
    with refused("DEVIATION_QUANTITY_EXCEEDED"):
        release("A", goods.permit(quantity=5))
    with refused("ck_quality_release_record_permit_not_needed"):
        release("A+", goods.permit())
    by_package = goods.permit(quantity=6, spec_revision=None, technical_package=goods.package)
    release("A", by_package)


def test_the_permit_is_compared_with_the_grade_the_order_requires_now(goods: p.Goods) -> None:
    lower = p.Goods("B", grades=goods.grades)
    lower.released(3, "A")  # higher than required: free (DEC-019 Q1)
    lower.released(3, "B")
    with refused("DEVIATION_PERMIT_NOT_NAMED"):
        lower.released(3, "C")
    assert CustomerOrder.objects.get(pk=lower.line.order_id).required_quality_requirement == "B"


def test_inv20_the_releases_of_a_permit_never_exceed_it(goods: p.Goods) -> None:
    dp = goods.permit(quantity=10)
    first = goods.released(7, "A", dp)
    with refused("DEVIATION_QUANTITY_EXCEEDED"):
        goods.released(4, "A", dp)
    goods.released(3, "A", dp)
    with refused("DEVIATION_QUANTITY_EXCEEDED"):
        goods.released(1, "A", dp)
    p.withdraw(first)  # gives the room back
    goods.released(7, "A", dp)


def test_a_correction_replaces_the_whole_quantity(goods: p.Goods) -> None:
    dp = goods.permit(quantity=10)
    rec = goods.released(6)
    with refused("ck_quality_release_record_correction_quantity"):  # still ACTIVE
        p.replacement(rec, goods.grades["A+"], 6)

    def correct(*parts: tuple[str, int, Any], files: bool = True, **over: Any) -> None:
        p.withdraw(rec)
        if files:
            p.evidence(release_record=rec)
        for code, qty, permit in parts:
            p.replacement(rec, goods.grades[code], qty, deviation_permit=permit, **over)

    with refused("ck_quality_release_record_correction_quantity"):
        correct(("A+", 4, None), ("A", 3, dp))
    with refused("ck_quality_release_record_correction_whole"):
        correct(("A", 5, dp))
    with refused("ck_quality_release_record_correction_evidence"):
        correct(("A", 6, dp), files=False)
    with refused("DEVIATION_PERMIT_NOT_NAMED"):
        correct(("A", 6, None))
    with refused("ck_quality_release_record_correction_same_goods"):
        correct(("A+", 6, None), qc_submission=goods.submission(2))
    assert rec.inspection.created_by is not None
    with refused("ck_quality_release_record_by_outsider"):
        correct(("A+", 6, None), by=rec.inspection.created_by)
    correct(("A+", 4, None), ("A", 2, dp))
    _commit_checks()
    new = Q.QualityReleaseRecord.objects.filter(replaces=rec)
    assert {r.disposition_id for r in new} == {rec.disposition_id}


def test_inv23_no_withdrawal_while_goods_are_received_or_a_return_holds_the_record(goods: p.Goods) -> None:
    rec = goods.released(6)
    receipt = goods.receive(rec, 4)
    with refused("ck_quality_release_record_in_use"):
        p.withdraw(rec)
    f9.unreceived_alone(goods, receipt)
    n = p.notice([rec], 4, receipt_id=receipt)
    with refused("ck_quality_release_record_in_use"):
        p.withdraw(rec)
    p.end_notice(n, "COUNT_ZERO")
    p.withdraw(rec)
    _commit_checks()


def test_a_record_is_on_hold_exactly_while_it_has_an_active_hold(goods: p.Goods) -> None:
    rec = goods.released(6)
    by = user()
    with refused("ck_quality_release_record_hold_matches"):
        f.step(rec, by, "ON_HOLD")
    with refused("ck_quality_release_record_hold_matches"):
        Q.QualityProductHold.objects.create(release_record=rec, reason=f.NOTE, applied_by=by)
    rec.refresh_from_db()
    h = p.hold(rec, by)
    with refused("uq_quality_product_hold_one_active"):
        Q.QualityProductHold.objects.create(release_record=rec, reason=f.NOTE, applied_by=by)
    with refused("ck_quality_product_hold_released_by_other"):
        p.lift(h, by)
    with refused("ck_quality_release_record_hold_matches"):
        f.step(h, user(), "RELEASED", released_by=user(), released_at=Now(), release_note=f.NOTE)
    h.refresh_from_db()
    with refused("ck_quality_product_hold_end_kind"):
        f.step(h, by, "RECORD_WITHDRAWN")
    h.refresh_from_db()
    p.lift(h)
    second = p.hold(rec)
    p.withdraw(rec)
    second.refresh_from_db()
    assert second.status == "RECORD_WITHDRAWN"
    with refused("ck_quality_product_hold_record_open"):
        Q.QualityProductHold.objects.create(release_record=rec, reason=f.NOTE, applied_by=by)


def test_a_wrong_grade_with_a_part_not_received_is_split(goods: p.Goods) -> None:
    """10 released, 6 received, the grade is wrong: 4 are closed and released again, 6 come back."""
    dp = goods.permit(quantity=10)
    rec = goods.released(10)
    goods.receive(rec, 6)
    with refused("ck_quality_release_record_closed_for_receipt"):  # not held
        p.close_for_receipt(rec, 4)
    h = p.hold(rec)
    with refused("ck_quality_release_record_closed_for_receipt"):
        p.close_for_receipt(rec, 5)
    with refused("ck_quality_release_record_correction_whole"):
        p.close_for_receipt(rec, 4)
    rec.refresh_from_db()
    p.close_for_receipt(rec, 4)
    with refused("ck_quality_release_record_correction_quantity"):
        p.replacement(rec, goods.grades["A"], 5, deviation_permit=dp)
    p.evidence(release_record=rec)
    rest = p.replacement(rec, goods.grades["A"], 4, deviation_permit=dp)
    _commit_checks()
    with refused("ck_quality_release_record_closed_for_receipt"):
        p.close_for_receipt(rec, 3)
    with refused("ck_quality_blocked_goods_disposition_quantity"):
        p.blocked(h, 7)
    back = goods.inspected(p.request(p.notice([rec], 6), 6, "GRADE_ERROR"), 6)
    goods.decide_return(back, [("RELEASED", 6, rec, "A", dp)])
    assert rest.disposition_id == rec.disposition_id
    new = Q.QualityReleaseRecord.objects.get(origin="CUSTOMER_RETURN")
    assert (new.disposition_id, new.qc_submission_id, new.work_batch_id) == (
        None,
        rec.qc_submission_id,
        rec.work_batch_id,
    )


# ======================================================================================== permit use
def test_a_permit_is_used_within_its_release_record(goods: p.Goods) -> None:
    dp = goods.permit(quantity=20)
    rec = goods.released(6, "A", dp)
    plain = goods.released(2)
    with refused("ck_quality_deviation_permit_use_named"):
        p.permit_entry(rec, 1, permit=goods.permit())
    with refused("ck_quality_deviation_permit_use_named"):
        p.permit_entry(plain, 1, permit=dp)
    line = uuid.uuid4()
    p.permit_entry(rec, 4, shipment_line_id=line)
    with refused("uq_quality_deviation_permit_use_line"):
        p.permit_entry(rec, 1, shipment_line_id=line)
    with refused("ck_quality_deviation_permit_use_quantity"):
        p.permit_entry(rec, 3)
    with refused("ck_quality_deviation_permit_use_reference"):
        p.permit_entry(rec, 1, shipment_line_id=None)
    h = p.hold(rec)
    with refused("ck_quality_deviation_permit_use_in_force"):
        p.permit_entry(rec, 1)
    p.lift(h)
    p.permit_entry(rec, 2)
    spare = goods.released(3, "A", dp)
    f.step(dp, user(), "REVOKED", revoked_by=user(), revoked_at=Now(), revoke_reason=f.NOTE)
    with refused("ck_quality_deviation_permit_use_in_force"):
        p.permit_entry(spare, 1)


def test_a_wrong_dispatch_gives_the_counted_pieces_back(goods: p.Goods) -> None:
    """Permit 10, released 10, shipped 10 by mistake, 7 counted: 7 given back, a new release of 7 fits."""
    dp = goods.permit(quantity=10)
    rec = goods.released(10, "A", dp)
    goods.receive(rec, 10)
    p.permit_entry(rec, 10)
    req = p.request(p.notice([rec], 10), 7, "DISPATCH_ENTRY_ERROR")
    insp = goods.inspected(req, 7)
    parts: list[Any] = [("RELEASED", 6, rec, "A", dp), ("SCRAP", 1, rec, None, None)]
    with refused("DEVIATION_QUANTITY_EXCEEDED"):
        goods.decide_return(insp, parts, give_back=False)
    with refused("ck_quality_return_disposition_gives_back"):
        goods.decide_return(insp, [("SCRAP", 7, rec, None, None)], give_back=False)
    with refused("ck_quality_deviation_permit_use_give_back"):  # no decision yet
        p.permit_entry(rec, 7, "GIVE_BACK", return_reinspection=req)
    goods.decide_return(insp, parts)
    with refused("DEVIATION_QUANTITY_EXCEEDED"):
        goods.released(2, "A", dp)
    goods.released(1, "A", dp)


def test_a_refused_delivery_gives_nothing_back(goods: p.Goods) -> None:
    dp = goods.permit(quantity=10)
    rec = goods.released(10, "A", dp)
    goods.receive(rec, 10)
    p.permit_entry(rec, 5)  # so that 4 more would fit: only the origin forbids the entry
    req = p.request(p.notice([rec], 4), 4, "REFUSED")
    insp = goods.inspected(req, 4)
    with refused("DEVIATION_QUANTITY_EXCEEDED"):
        goods.decide_return(insp, [("RELEASED", 4, rec, "A", dp)])

    def with_entry() -> None:
        goods.decide_return(insp, [("REWORK", 4, rec, None, None)])
        p.permit_entry(rec, 4, "GIVE_BACK", return_reinspection=req)

    with refused("ck_quality_deviation_permit_use_give_back:"):
        with_entry()
    goods.decide_return(insp, [("REWORK", 4, rec, None, None)])


# ======================================================================================== returns
def test_a_wrong_receipt_comes_back_under_the_original_decision(goods: p.Goods) -> None:
    dp = goods.permit(quantity=10)
    rec = goods.released(10, "A", dp)
    receipt = goods.receive(rec, 6)
    n = p.notice([rec], 7, receipt_id=receipt)
    with refused("ck_quality_return_reinspection_receipt"):  # not taken back yet
        p.request(n, 5, "RECEIPT_ENTRY_ERROR")
    f9.unreceived_alone(goods, receipt)
    with refused("ck_quality_return_reinspection_receipt"):
        p.request(n, 7, "RECEIPT_ENTRY_ERROR")
    req = p.request(n, 5, "RECEIPT_ENTRY_ERROR")
    insp = goods.inspected(req, 5)
    goods.decide_return(insp, [("RELEASED", 3, rec, "A", dp), ("REWORK", 2, rec, None, None)])
    new = Q.QualityReleaseRecord.objects.get(origin="CUSTOMER_RETURN")
    assert (new.disposition_id, new.qc_submission_id, new.customer_return_id) == (
        rec.disposition_id,
        rec.qc_submission_id,
        n.return_id,
    )
    with refused("ck_quality_release_record_named"):  # for ever after a wrong receipt (P08-INV-23)
        p.withdraw(rec)
    with refused("ck_quality_deviation_permit_use_quantity"):  # 5 of the 10 never left under this record
        p.permit_entry(rec, 6)
    p.permit_entry(rec, 5)
    goods.receive(new, 3)  # Production accepts the good part under the original decision


def test_a_request_repeats_its_notice(goods: p.Goods) -> None:
    rec, other = goods.released(5), goods.released(3)
    alien = p.Goods(grades=goods.grades).released(2)
    goods.receive(rec, 5)
    goods.receive(other, 3)
    with refused("ck_quality_return_notice_has_record"):
        Q.QualityReturnNotice.objects.create(
            return_id=uuid.uuid4(),
            serial=goods.serial,
            received_quantity=1,
            unit_id="PIECE",
            created_by=user(),
        )
    with refused("ck_quality_return_notice_record_fits"):
        p.notice([rec, alien], 2)
    n = p.notice([rec, other], 8)
    for over, rule in (
        ({"return_id": uuid.uuid4()}, "as_noticed"),
        ({"serial": alien.serial}, "as_noticed"),
        ({"unit_id": "PAIR"}, "as_noticed"),
        ({"shipment_line_id": None}, "ck_quality_return_reinspection_reference"),
        ({"shipped_quantities": None}, "ck_quality_return_reinspection_reference"),
        ({"shipped_quantities": [str(rec.pk)]}, "ck_quality_return_reinspection_shipped"),
        ({"shipped_quantities": {str(alien.pk): 4}}, "ck_quality_return_reinspection_shipped"),
        ({"shipped_quantities": {str(rec.pk): 0}}, "ck_quality_return_reinspection_shipped"),
        ({"shipped_quantities": {str(rec.pk): "four"}}, "ck_quality_return_reinspection_shipped"),
        ({"shipped_quantities": {str(rec.pk): rec.quantity + 1}}, "ck_quality_return_reinspection_shipped"),
        ({"shipped_quantities": {str(rec.pk): 3}}, "ck_quality_return_reinspection_shipped_sum"),
        ({"counted_quantity": 9}, "ck_quality_return_reinspection_noticed"),
        ({"origin": "GRADE_ERROR", "shipment_line_id": None, "graded_release_record": rec}, "grade_error"),
    ):
        with refused(rule):
            p.request(n, 4, **over)
    req = p.request(n, 4)
    with refused("shipped_quantities"):
        Q.QualityReturnReinspection.objects.filter(pk=req.pk).update(shipped_quantities={str(rec.pk): 5})
    with refused("uq_quality_return_reinspection"):
        p.request(n, 4)
    with refused("ck_quality_return_notice_record_before_request"):
        Q.QualityReturnNoticeRecord.objects.create(notice=n, release_record=goods.released(1))
    with refused("ck_quality_return_notice_count_zero"):
        p.end_notice(n, "COUNT_ZERO")
    with refused("ck_quality_return_notice_decided"):
        p.end_notice(n, "DECIDED")
    with refused("immutable_column"):
        _set(req, counted_quantity=3)
    with refused("grade_error"):  # the record is not held
        p.request(p.notice([rec], 2), 2, "GRADE_ERROR")
    empty = p.notice([rec], 2)
    p.end_notice(empty, "COUNT_ZERO")
    with refused("ck_quality_return_notice_ends_once"):
        p.end_notice(empty, "COUNT_ZERO")
    with refused("as_noticed"):
        p.request(empty, 1)


def test_a_part_of_a_return_stays_within_what_was_shipped(goods: p.Goods) -> None:
    a, b = goods.released(5), goods.released(5)
    for rec in (a, b):
        goods.receive(rec, 5)
    req = p.request(p.notice([a, b], 4), 4, shipped_quantities={str(a.pk): 1, str(b.pk): 3})
    insp = goods.inspected(req, 4)
    for parts in ([(a, 2), (b, 2)], [(b, 2), (b, 2)]):
        with refused("ck_quality_return_disposition_part_shipped"):
            goods.decide_return(insp, [("REWORK", n, rec, None, None) for rec, n in parts])
    goods.decide_return(insp, [("REWORK", 1, a, None, None), ("REWORK", 3, b, None, None)])


def test_rev1360_the_returns_of_one_shipment_line_for_every_writer(goods: p.Goods) -> None:
    a, b = goods.released(5), goods.released(5)
    for rec in (a, b):
        goods.receive(rec, 5)
    line, both = uuid.uuid4(), {str(a.pk): 3, str(b.pk): 2}

    def ask(n: int, of: dict[str, int]) -> Any:
        named = [r for r in (a, b) if str(r.pk) in of]
        return p.request(p.notice(named, n), n, shipment_line_id=line, shipped_quantities=of)

    def rework(*parts: tuple[q.QualityReleaseRecord, int]) -> Any:
        return [("REWORK", n, rec, None, None) for rec, n in parts]

    one = goods.inspected(ask(2, both), 2)
    for n, of, rule in (
        (4, both, "ck_quality_return_reinspection_line_sum"),
        (1, {str(b.pk): 1}, "ck_quality_return_reinspection_line_gross"),
        (3, {str(a.pk): 4}, "ck_quality_return_reinspection_line_gross"),
    ):
        with refused(rule):
            ask(n, of)
    two = goods.inspected(ask(2, {str(a.pk): 3}), 2)
    with refused("ck_quality_return_disposition_line_sum"):  # the open return needs two pieces of a
        goods.decide_return(one, rework((a, 2)))
    goods.decide_return(one, rework((a, 1), (b, 1)))
    goods.decide_return(two, rework((a, 2)))
    last = goods.inspected(ask(1, both), 1)
    with refused("ck_quality_return_disposition_part_shipped"):
        goods.decide_return(last, rework((a, 1)))
    goods.decide_return(last, rework((b, 1)))
    with refused("ck_quality_return_reinspection_line_sum"):
        ask(1, both)


def test_the_state_of_a_return_follows_its_inspection(goods: p.Goods) -> None:
    rec = goods.released(5)
    goods.receive(rec, 5)
    req = p.request(p.notice([rec], 5), 5)
    with refused("follows_inspection"):
        f.step(req, user(), "IN_INSPECTION")
    req.refresh_from_db()
    first = goods.inspection(req)
    with refused("follows_inspection"):
        p.cancel_inspection(first)
    first.refresh_from_db()
    with refused("ck_quality_inspection_quantity"):  # DEC-145: every counted piece
        p.submit_inspection(first, 4)
    p.cancel_inspection(first)
    f.step(req, user(), "REQUESTED")
    _commit_checks()
    goods.decide_return(goods.inspected(req, 5), [("REWORK", 5, rec, None, None)])
    with refused("terminal"):
        f.step(req, user(), "REQUESTED")
    with refused("ck_quality_inspection_serial"):  # decided once
        goods.inspection(req)


def test_inv21_the_parts_of_a_return_sum_to_the_counted_quantity(goods: p.Goods) -> None:
    rec, alien = goods.released(5), goods.released(5)
    goods.receive(rec, 5)
    insp = goods.inspected(p.request(p.notice([rec], 5), 5), 5)
    for parts, rule in (
        ([("REWORK", 4, rec, None, None)], "ck_quality_return_disposition_sum"),
        ([("REWORK", 5, alien, None, None)], "part_original"),
        ([("REWORK", 3, rec, None, None), ("SCRAP", 3, rec, None, None)], "part_of_record"),
        ([("RELEASED", 5, rec, None, None)], "part_grade"),
        ([("REWORK", 5, rec, "A+", None)], "part_grade"),
    ):
        with refused(rule):
            goods.decide_return(insp, parts)
    goods.decide_return(insp, [("RELEASED", 2, rec, "A+", None), ("SCRAP", 3, rec, None, None)])
    with refused("ck_quality_return_reinspection_counted"):  # all five came back already
        p.request(p.notice([rec], 1), 1)


def test_a_released_part_has_its_record_and_scrap_is_confirmed(goods: p.Goods) -> None:
    rec = goods.released(5)
    goods.receive(rec, 5)
    insp = goods.inspected(p.request(p.notice([rec], 5), 5), 5)

    def decide(**over: Any) -> q.QualityReturnDispositionPart:
        by = goods._final(insp, [("A+", 5)], None)
        d = Q.QualityReturnDisposition.objects.create(
            return_reinspection=insp.return_reinspection, inspection=insp, note=f.NOTE, decided_by=by
        )
        data: dict[str, Any] = {"outcome": "RELEASED", "grade": goods.grades["A+"], **over}
        part = Q.QualityReturnDispositionPart.objects.create(
            return_disposition=d, part_no=1, quantity=5, original_release_record=rec, **data
        )
        f.step(d.return_reinspection, by, "DECIDED")
        p.end_notice(d.return_reinspection.notice, "DECIDED", by)
        return part

    with refused("ck_quality_return_disposition_released_has_record"):
        decide()
    with refused("scrap_confirmed"):
        decide(outcome="SCRAP", grade=None)
    with refused("scrap_confirmed"):
        decide(scrap_confirmed=True)
    with refused("final_grade"):
        decide(grade=goods.grades["A"])
    with refused("ck_quality_release_record_as_decided"):  # a delivery that came back is no new production
        goods.return_record(decide(), disposition=rec.disposition)


# ======================================================================================== blocked goods
def test_inv25_blocked_goods_leave_only_under_the_hold(goods: p.Goods) -> None:
    rec, other = goods.released(6), goods.released(2)
    for r in (rec, other):
        goods.receive(r, r.quantity)
    h, alien = p.hold(rec), p.hold(other)
    with refused("ck_quality_blocked_goods_disposition_held"):
        p.blocked(alien, 1, release_record=rec)
    with refused("scrap_confirmed"):
        p.blocked(h, 1, scrap_confirmed=False)
    with refused("scrap_confirmed"):
        p.blocked(h, 1, "REWORK", scrap_confirmed=True)
    for bad in (f.defect(approved=False), f.defect(applies_to="MATERIAL")):  # N8-2, for products
        with refused("ck_quality_blocked_goods_disposition_defect"):
            p.blocked(h, 1, defect=bad)
    first = p.blocked(h, 4)
    with refused("ck_quality_blocked_goods_disposition_quantity"):
        p.blocked(h, 3, "REWORK")
    with refused("BLOCKED_GOODS_STILL_OPEN"):
        p.lift(h)
    h.refresh_from_db()
    with refused("ck_quality_release_record_in_use"):
        p.withdraw(rec)
    p.issue(first, 3)
    with refused("issued_grows"):
        p.issue(first, 2)
    for qty, state in ((4, "OPEN"), (3, "ISSUED"), (5, "ISSUED")):
        with refused("ck_quality_blocked_goods_disposition_issued"):
            _set(first, issued_quantity=qty, state=state)
    with refused("immutable_column"):
        _set(first, quantity=3)
    p.issue(first, 4)
    with refused("terminal"):
        _set(first, issued_quantity=3)
    p.lift(h)
    with refused("ck_quality_blocked_goods_disposition_held"):
        p.blocked(h, 1)


def test_rev1341_the_end_of_a_decision_on_blocked_goods(goods: p.Goods) -> None:
    rec = goods.released(6)
    goods.receive(rec, 6)
    h = p.hold(rec)
    b = p.issue(p.blocked(h, 6), 2)
    good: dict[str, Any] = {"state": "ENDED", "ended_by": user(), "ended_at": Now(), "end_reason": p.NOTE}
    for missing in ("ended_by", "ended_at", "end_reason"):
        with refused("ck_quality_blocked_goods_disposition_ended"):
            _set(b, **{**good, missing: None})
    with refused("ck_quality_blocked_goods_disposition_end_reason"):
        _set(b, **{**good, "end_reason": "x"})
    with refused("ck_quality_blocked_goods_disposition_ended"):
        _set(b, **{**good, "state": "OPEN"})
    with refused("ck_quality_blocked_goods_disposition_ended_by_other"):
        _set(b, **{**good, "ended_by": b.decided_by})
    with refused("ck_quality_blocked_goods_disposition_by_outsider"):
        _set(b, **{**good, "ended_by": rec.inspection.created_by})
    with refused("ck_quality_blocked_goods_disposition_ended_books_nothing"):
        _set(b, **{**good, "issued_quantity": 3})
    _set(b, **good)
    with refused("terminal"):
        _set(b, state="OPEN", ended_by=None, ended_at=None, end_reason=None)
    with refused("ck_quality_product_hold_released_by_ender"):
        p.lift(h, good["ended_by"])
    with refused("ck_quality_blocked_goods_disposition_quantity"):  # 2 of 6 are gone, 4 can be named again
        p.blocked(h, 5)
    p.lift(h)
