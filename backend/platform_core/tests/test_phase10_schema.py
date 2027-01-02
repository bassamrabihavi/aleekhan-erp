"""PHASE_10 / 10.2 schema contract: tables, names, CHECK / UNIQUE / FK / exclusion / trigger guards, migrate
down and up, the empty seed and the refused rollback. Synthetic data only (``phase10_factories``): no real
rate, price, pay, margin, quote, person or metric.

Discovery docs/discovery/PHASE_10_DISCOVERY.md sections 5 to 7: FIN-01 (exact approved sources), HR-01 at DB
level (pay only as ciphertext in ``hr_pay_*``), INV-10-01 .. -08 and -12 .. -15.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from importlib import import_module
from itertools import pairwise
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from django.apps import apps
from django.conf import settings
from django.db import DataError, IntegrityError, connection, transaction
from django.db.models.functions import Now
from django.utils import timezone

from platform_core.analytics.models import Metric, MetricRevision, MetricSnapshot
from platform_core.costing.models import Estimate, EstimateLine, Quote, QuoteRevision, RateCard
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_factories import ensure_phase02_catalogue
from platform_core.engine.redaction import is_sensitive_key
from platform_core.engineering.bom_models import BomLine
from platform_core.engineering.models import RevisionStatus
from platform_core.engineering.opc_models import OpcOperation, OpcRevision
from platform_core.engineering.time_models import TimePolicy, TimeStandard
from platform_core.hr.models import (
    Certificate,
    LabourRateRun,
    PayAccessLog,
    PayChangeDecision,
    PayChangeRequest,
    PayRecord,
    SkillAssessment,
    TrainingRecord,
)
from platform_core.identity import crypto
from platform_core.models import OutboxEvent
from platform_core.tests.conftest import assert_throwaway_test_db
from platform_core.tests.migration_helpers import drop_all_added_kind_counters
from platform_core.tests.test_phase04_migrations import _applied, _catalogue, _leaf, _migrate, _snapshot
from platform_core.tests.test_phase04_migrations import phase04_tx as phase04_tx  # pytest fixture
from platform_core.tests.test_phase04_schema import _closed_study, _policy, _rows, _standard, refused
from platform_core.tests.test_phase05_db_races import _second_session_waits_for_first

GUARDS = import_module("platform_core.migrations.1002_phase10_db_guards")
ROLLBACK = import_module("platform_core.migrations.1003_phase10_rollback_guard")
MATRIX = import_module("platform_core.migrations.1004_phase10_matrix_v100")
V61 = import_module("platform_core.migrations.0060_dec015_matrix_v61")
V101 = import_module("platform_core.migrations.1005_phase10_labour_overhead")
OWNER_GUARDS = {
    "platform_role_permission_guard",
    "platform_role_kind_guard",
    "platform_permission_ba_guard",
}
CANCEL = import_module("platform_core.migrations.1012_phase10_pay_cancellation")
TABLES = [*GUARDS.PHASE10_TABLES, CANCEL.TABLE]
APP = "platform_core"
BEFORE = (APP, "0064_dec011_style_time_groups")  # head before PHASE_10
D = Decimal
D0 = f.D0
DAY = timedelta(days=1)
D1, D2 = date(2020, 7, 1), date(2021, 1, 1)
MODELS = [m for m in apps.get_app_config(APP).get_models() if m._meta.db_table in TABLES]

db = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _seeds(request: pytest.FixtureRequest) -> None:
    marker = request.node.get_closest_marker("django_db")
    if marker and not marker.kwargs.get("transaction"):
        request.getfixturevalue("db")
        ensure_catalogue()
        ensure_phase02_catalogue()
        f4.ensure_phase04_catalogue()


# ======================================================================================== structure
@db
def test_tables_exist_are_listed_everywhere_and_hold_no_row() -> None:
    tables = {r[0] for r in _rows("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}
    assert {t for t in tables if t.startswith(("costing_", "hr_", "analytics_"))} == set(TABLES)
    assert len(TABLES) == len(set(TABLES)) == len(MODELS) == 21
    assert set(ROLLBACK.DATA_TABLES) == set(TABLES) - {CANCEL.TABLE}  # 1012 refuses for its own rows
    for t in TABLES:
        assert _rows(f"SELECT count(*) FROM public.{t}") == [(0,)], t  # noqa: S608 - fixed table names
    # the roles of 1004 exist, and nobody holds one (DEC-003)
    assert not _rows(
        "SELECT 1 FROM platform_role_assignment a JOIN platform_role r ON r.id = a.role_id "
        "WHERE r.code = ANY(%s)",
        [list(MATRIX.ROLES)],
    )


@db
def test_names_follow_the_convention_and_functions_pin_their_search_path() -> None:
    prefix = {"c": "ck_", "f": "fk_", "u": "uq_", "x": "ex_", "t": "trg_"}
    bad = [
        (t, n)
        for n, t, k in _rows(
            "SELECT c.conname, t.relname, c.contype FROM pg_constraint c "
            "JOIN pg_class t ON t.oid = c.conrelid WHERE t.relname = ANY(%s)",
            [TABLES],
        )
        if not (str(n).endswith("_pkey") if k == "p" else str(n).startswith(prefix.get(str(k), "?")))
    ]
    bad += [
        (t, n)
        for t, n in _rows(
            "SELECT tablename, indexname FROM pg_indexes WHERE schemaname = 'public' AND tablename = ANY(%s)",
            [TABLES],
        )
        if not str(n).startswith(("ix_", "uq_", "ex_")) and not str(n).endswith("_pkey")
    ]
    assert bad == []
    funcs = _rows("SELECT proname, proconfig FROM pg_proc WHERE proname LIKE 'phase10%%'")
    assert funcs and all(c == ["search_path=pg_catalog, pg_temp"] for _n, c in funcs)


@db
def test_every_fk_is_indexed_and_never_cascades_and_no_float_exists() -> None:
    assert not _rows(
        "SELECT t.relname, c.conname FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE c.contype = 'f' AND t.relname = ANY(%s) AND NOT EXISTS ("
        "  SELECT 1 FROM pg_index i WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1])",
        [TABLES],
    )
    assert _rows(
        "SELECT DISTINCT c.confdeltype FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE c.contype = 'f' AND t.relname = ANY(%s)",
        [TABLES],
    ) == [("a",)]
    assert not _rows(
        "SELECT table_name, column_name FROM information_schema.columns WHERE table_name = ANY(%s) "
        "AND data_type IN ('real', 'double precision', 'money')",
        [TABLES],
    )
    assert _rows(
        "SELECT DISTINCT data_type FROM information_schema.columns WHERE table_name = ANY(%s) "
        "AND column_name LIKE '%%\\_at'",
        [TABLES],
    ) == [("timestamp with time zone",)]


@db
def test_money_and_pay_columns_are_known_to_the_redaction_guard_and_pay_is_only_ciphertext() -> None:
    cols = _rows(
        "SELECT table_name, column_name, data_type, numeric_precision, numeric_scale "
        "FROM information_schema.columns WHERE table_name = ANY(%s)",
        [TABLES],
    )
    money = [c for c in cols if c[2] == "numeric" and c[4] == 4]
    assert {(c[0], c[1]) for c in money} == {
        ("costing_rate_revision", "amount_rial"),
        ("costing_material_price_revision", "amount_rial"),
        ("costing_estimate", "total_amount_rial"),
        ("costing_estimate_line", "amount_rial"),
        ("costing_quote_revision", "unit_price_rial"),
        ("costing_quote_revision", "margin_amount_rial"),
    }
    assert all(c[3] == 24 and is_sensitive_key(c[1]) for c in money)
    # any other number has another scale and is a quantity, a figure of a metric, a counter or a level
    others = {c[1] for c in cols if c[2] == "numeric" and c[4] != 4}
    assert others == {"quantity", "input_qty", "value", "contribution", "minutes", "total_minutes"}
    words = re.compile(
        r"(^|_)(pay|salary|wage|payroll|income|earnings|bonus|compensation|rial|amount|cost)(_|$)"
    )
    named = {c[1] for c in cols if words.search(c[1])} - {
        "pay_change_request_id",
        "pay_record_id",
        "pay_as_of",
        "reveals_pay",
    }  # references, a date and a yes / no, no value
    assert all(is_sensitive_key(n) for n in named), named
    pay = {(c[0], c[1], c[2]) for c in cols if "salary" in c[1]}
    assert pay == {
        ("hr_pay_change_request", "proposed_salary_value_encrypted", "bytea"),
        ("hr_pay_change_request", "proposed_salary_value_key_ref", "character varying"),
        ("hr_pay_record", "salary_value_encrypted", "bytea"),
        ("hr_pay_record", "salary_value_key_ref", "character varying"),
    }
    # the only plain numbers in hr are the minutes of a labour run, no money
    assert {c[1] for c in cols if c[0].startswith("hr_") and c[2] == "numeric"} == {
        "minutes",
        "total_minutes",
    }
    # the period view shows no value; the PHASE_05 roster stays without pay columns (P10-C5)
    assert {r[0] for r in _rows(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'hr_pay_record_period_v'"
    )} == {"pay_record_id", "member_id", "effective_from", "effective_to"}  # fmt: skip


LATER_COLUMNS = {"costing_estimate": ["estimated_time"]}  # guarded by 1011 (test_phase10_estimated_time)


@db
def test_every_column_of_a_mutable_table_is_immutable_stamped_or_bookkeeping() -> None:
    assert set(GUARDS.IMMUTABLE) == set(GUARDS.MUTABLE)
    for m in MODELS:
        t = m._meta.db_table
        if t in GUARDS.APPEND_ONLY:
            continue
        if t == CANCEL.TABLE:
            own = [*CANCEL.IMMUTABLE, *CANCEL.STAMPED, *GUARDS.BOOKKEEPING, "status"]
            assert sorted(own) == sorted(str(fl.column) for fl in m._meta.concrete_fields)
            continue
        covered = [*GUARDS.IMMUTABLE[t], *GUARDS.FREE.get(t, ())]
        covered += [c for _s, cols in GUARDS.STAMPED.get(t, ()) for c in cols]
        covered += LATER_COLUMNS.get(t, [])
        covered += [*GUARDS.BOOKKEEPING, *([GUARDS.STATE[t]] if t in GUARDS.STATE else [])]
        assert sorted(covered) == sorted(str(fl.column) for fl in m._meta.concrete_fields), t


@db
def test_no_row_is_ever_deleted_and_append_only_rows_never_change() -> None:
    trig = {
        (r[1], r[0])
        for r in _rows(
            "SELECT g.tgname, c.relname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
            "WHERE NOT g.tgisinternal AND c.relname = ANY(%s)",
            [TABLES],
        )
    }
    for t in (*GUARDS.MUTABLE, CANCEL.TABLE):
        assert {(t, f"trg_{t}_no_delete"), (t, f"trg_{t}_touch"), (t, f"trg_{t}_b_immutable")} <= trig
    for t in GUARDS.APPEND_ONLY:
        assert (t, f"trg_{t}_append_only") in trig
    est = f.reviewed_estimate()
    rec = f.pay_record(f.approved_pay_request())
    log = PayAccessLog.objects.create(actor=user(), member_id=rec.member_id, purpose="synthetic purpose")
    run = f.labour_run(records=[rec])
    snap = f.snapshot(f.publish(f.metric_revision()), sources=1)
    f.lineage(snap)
    f.flush_deferred()
    rows = {
        "costing_estimate_line": est.pk,
        "hr_pay_change_decision": rec.source_request_id,
        "hr_pay_record": rec.pk,
        "hr_pay_access_log": log.pk,
        "hr_labour_rate_run": run.pk,
        "hr_labour_rate_run_input": run.pk,
        "analytics_metric": snap.metric_revision.metric_id,
        "analytics_metric_snapshot": snap.pk,
        "analytics_metric_lineage": snap.pk,
    }
    assert set(rows) == set(GUARDS.APPEND_ONLY)
    key = {
        "costing_estimate_line": "estimate_id",
        "hr_pay_change_decision": "request_id",
        "analytics_metric_lineage": "snapshot_id",
        "hr_labour_rate_run_input": "run_id",
    }
    for t, pk in rows.items():
        col = key.get(t, "id")
        assert _rows(f"SELECT count(*) > 0 FROM {t} WHERE {col} = %s", [pk]) == [(True,)]  # noqa: S608
        with refused("append-only"), connection.cursor() as cur:
            cur.execute(f"UPDATE {t} SET id = id WHERE {col} = %s", [pk])  # noqa: S608
        with refused("append-only"), connection.cursor() as cur:
            cur.execute(f"DELETE FROM {t} WHERE {col} = %s", [pk])  # noqa: S608
    with refused("append-only"), connection.cursor() as cur:
        cur.execute("DELETE FROM costing_quote WHERE id = %s", [f.quote_revision(est).quote_id])


# ======================================================================================== rates and prices
@db
def test_rate_card_kind_unit_and_resource_class_match() -> None:
    skill, machine = f5.resource_class("SKILL"), f5.resource_class("MACHINE_CLASS")
    with refused("ck_costing_rate_card_class_kind"):
        f.rate_card("LABOUR", resource_class=machine)
    with refused("ck_costing_rate_card_class_kind"):
        f.rate_card("MACHINE", resource_class=skill)
    with refused("ck_costing_rate_card_class_kind"):
        f.rate_card("MACHINE", resource_class=f5.resource_class("RACK"))
    shape = "ck_costing_rate_card_kind_shape"
    with refused(shape):
        f.rate_card("LABOUR", resource_class=skill, rate_unit="PER_MACHINE_MINUTE")
    with refused(shape):
        f.rate_card("OVERHEAD", overhead_driver=None)
    with refused(shape):
        f.rate_card("OVERHEAD", overhead_driver="")
    with refused(shape):
        f.rate_card("OVERHEAD", resource_class=skill)
    with refused(shape):
        f.rate_card("LABOUR", resource_class=skill, overhead_driver="x")
    card = f.rate_card("LABOUR", resource_class=skill)
    f.rate_card("MACHINE", resource_class=machine)
    f.rate_card("OVERHEAD")
    with refused("uq_costing_rate_card_class"):
        f.rate_card("LABOUR", resource_class=skill)
    with refused("uq_costing_rate_card_code"):
        f.rate_card("OVERHEAD", code=card.code)
    with refused("ck_costing_rate_card_code"):
        f.rate_card("OVERHEAD", code="bad code")
    with refused("immutable_column"):
        RateCard.objects.filter(pk=card.pk).update(resource_class=f5.resource_class("SKILL"))
    RateCard.objects.filter(pk=card.pk).update(name_fa="synthetic label")
    card.refresh_from_db()
    assert card.row_version == 2


@pytest.fixture(params=["rate", "price"])
def new_row(request: pytest.FixtureRequest, db: None, _seeds: None) -> Any:
    """Builder of revisions of one key: a rate card or one (material, unit, basis)."""
    if request.param == "rate":
        card = f.rate_card()
        return lambda no, start, **over: f.rate(card, start, no, **over)
    src = f.approved_inputs()[2]
    return lambda no, start, **over: f.price(src, start, no, **over)


@db
def test_proposer_never_decides_and_a_decision_is_complete(new_row: Any) -> None:
    by = user()
    row = new_row(1, D0, proposed_by=by)
    stem = f"ck_{row._meta.db_table}"
    model = type(row).objects.filter(pk=row.pk)
    with refused(f"{stem}_decided_by_other"):
        f.decide(row, by)
    with refused(f"{stem}_decided_by_other"):
        f.decide(row, by, "REJECTED")
    with refused(f"{stem}_decided_by_other"):
        model.update(status="APPROVED", decision_note="x")
    with refused(f"{stem}_decision_note"):
        model.update(status="APPROVED", decided_by=user(), decided_at=Now())
    with refused("_stamped"):  # no decider on an open proposal
        model.update(decided_by=user(), decided_at=Now())
    with refused(f"{stem}_undecided_empty"):
        new_row(2, D0, decided_by=user(), decided_at=timezone.now())
    with refused(f"{stem}_lifecycle"):
        new_row(2, D0, status="APPROVED", decided_by=user(), decided_at=timezone.now(), decision_note="x")
    with refused(f"{stem}_amount_nonneg"):
        new_row(2, D0, amount="-1")
    with refused(f"uq_{row._meta.db_table}_no"):
        new_row(1, D0)
    f.decide(row, status="REJECTED")
    with refused("terminal_immutable"):
        f.decide(row)


@db
def test_a_decided_amount_never_changes_and_a_revision_ends_exactly_once(new_row: Any) -> None:
    row = new_row(1, D0)
    model = type(row).objects.filter(pk=row.pk)
    with refused("immutable_column"):  # the amount decided is the amount proposed
        model.update(
            amount_rial=D(99), status="APPROVED", decided_by=user(), decided_at=Now(), decision_note="x"
        )
    f.decide(row)
    change: dict[str, Any]
    for change in (
        {"amount_rial": D(99)},
        {"effective_from": D1},
        {"reason": "other"},
        {"proposed_by": user()},
    ):
        with refused("immutable_column"):
            model.update(**change)
    with refused("_stamped"):
        model.update(decided_by=user())
    with refused("_ended_superseded"):
        f.supersede(row, None)  # type: ignore[arg-type]
    with refused("_stamped"):
        model.update(effective_to=D1)
    with refused("_interval"):
        f.supersede(row, D0)
    with refused("_successor"):  # nothing starts on the end date
        f.supersede(row, D1)
    nxt = new_row(2, D1)
    with refused("_successor"):  # proposed is not enough
        f.supersede(row, D1)
    f.supersede(row, D1)
    f.decide(nxt)
    f.flush_deferred()
    for change in ({"effective_to": D2}, {"status": "APPROVED", "effective_to": None}):
        with refused("terminal_immutable"):
            model.update(**change)


@db
def test_approved_and_superseded_periods_never_overlap(new_row: Any) -> None:
    first = f.decide(new_row(1, D0))
    ex = f"ex_{first._meta.db_table}_period"
    new_row(2, D1)  # a proposal may overlap
    with refused(ex):
        f.decide(new_row(3, D1))
    with refused(ex):
        f.decide(new_row(3, D0 - DAY))
    f.supersede(first, D1)
    second = f.decide(new_row(4, D1))
    f.flush_deferred()
    with refused(ex):  # a past date keeps its one row: SUPERSEDED rows count too
        f.supersede(second, D2)
        f.decide(new_row(5, D1 - DAY))
    table = first._meta.db_table
    for day, pk in ((D0, first.pk), (D1 - DAY, first.pk), (D1, second.pk)):
        assert _rows(
            f"SELECT id FROM {table} WHERE status IN ('APPROVED', 'SUPERSEDED') AND "  # noqa: S608
            "daterange(effective_from, effective_to, '[)') @> %s::date AND id = ANY(%s)",
            [day, [first.pk, second.pk]],
        ) == [(pk,)]


@db
def test_periods_of_another_key_are_independent() -> None:
    src = f.approved_inputs()[2]
    f.decide(f.rate(f.rate_card()))
    f.decide(f.rate(f.rate_card()))
    f.decide(f.price(src))
    f.decide(f.price(src, basis="LAST_PURCHASE"))
    f.decide(f.price(src, uom_id=f4.uom("LENGTH").pk))
    with refused("ck_costing_material_price_revision_valid_until"):
        f.price(src, no=9, valid_until=D0 - DAY)
    with refused("ck_costing_material_price_revision_basis"):
        f.price(src, no=9, basis="GUESS")


# ======================================================================================== estimates
@db
def test_an_estimate_uses_approved_revisions_of_its_style() -> None:
    bom, opc, _src = f.approved_inputs()
    other_bom, other_opc, _s = f.approved_inputs()
    rule = "ck_costing_estimate_approved_inputs"
    with refused(rule):
        f.estimate(bom, other_opc)
    with refused(rule):
        f.estimate(other_bom, opc)
    draft = f4.bom_revision(bom.style_revision, user(), revision_no=2, change_reason="synthetic")
    assert draft.status == RevisionStatus.DRAFT
    with refused(rule):
        f.estimate(draft, opc)
    with refused("ck_costing_estimate_quantity_pos"):
        f.estimate(bom, opc, quantity=D(0))
    est = f.estimate(bom, opc)
    with refused("immutable_column"):
        Estimate.objects.filter(pk=est.pk).update(quantity=D(9))
    with refused("uq_costing_estimate_no"):
        f.estimate(bom, opc, estimate_no=est.estimate_no)


@db
def test_total_is_null_exactly_when_incomplete_and_is_the_sum_of_the_lines() -> None:
    bom, opc, src = f.approved_inputs(more_lines=1)
    second = BomLine.objects.exclude(pk=src.pk).get(bom_revision=bom)
    est = f.estimate(bom, opc)
    one = Estimate.objects.filter(pk=est.pk)
    with refused("ck_costing_estimate_completeness"):  # no line at all
        f.calculate(est, "0")
    pr = f.decide(f.price(src))
    f.material_line(est, src, pr)
    pr2 = f.decide(f.price(second))
    f.material_line(est, second, pr2, line_no=2, amount_rial=D("0.0001"))
    with refused("ck_costing_estimate_completeness"):  # nothing is missing
        f.calculate(est, None)
    with refused("ck_costing_estimate_total_is_sum"):
        f.calculate(est, "21")
    with refused("ck_costing_estimate_total_iff_complete"):
        one.update(status="CALCULATED", completeness="COMPLETE", input_hash=f.sha("x"), rule_version="syn-1")
    with refused("ck_costing_estimate_calculated_inputs"):
        one.update(status="CALCULATED", completeness="COMPLETE", total_amount_rial=D("21.0001"))
    with refused("ck_costing_estimate_lifecycle"):
        f.review(est)
    f.calculate(est, "21.0001")
    with refused("_stamped"):
        one.update(total_amount_rial=D(1))
    with refused("ck_costing_estimate_line_draft_only"):
        f.material_line(est, src, pr, line_no=3)
    f.review(est)
    with refused("_stamped"):
        one.update(review_note="rewritten")

    gap = f.estimate(bom, opc)
    f.material_line(gap, src, pr)
    f.material_line(gap, second, None, line_no=2, amount_rial=None, problem="MATERIAL_PRICE_MISSING")
    with refused("ck_costing_estimate_completeness"):
        f.calculate(gap, "21")
    with refused("ck_costing_estimate_total_iff_complete"):
        Estimate.objects.filter(pk=gap.pk).update(
            status="CALCULATED", total_amount_rial=D(21), input_hash=f.sha("x"), rule_version="syn-1"
        )
    f.calculate(gap, None)
    with refused("ck_costing_estimate_reviewed_complete"):
        f.review(gap)


@db
def test_line_amount_is_null_exactly_when_a_problem_is_set_and_source_only_when_missing() -> None:
    bom, opc, src = f.approved_inputs()
    est = f.estimate(bom, opc)
    pr = f.decide(f.price(src))
    rule = "ck_costing_estimate_line_amount_iff_no_problem"
    with refused(rule):
        f.material_line(est, src, pr, amount_rial=None)
    with refused(rule):
        f.material_line(est, src, pr, problem="UOM_CONVERSION_MISSING")
    none = {"source_id": None, "source_revision_no": None}
    rule = "ck_costing_estimate_line_source"
    with refused(rule):  # an amount always names its source
        f.material_line(est, src, pr, **none)
    with refused(rule):  # the BOM line exists, only its price is missing
        f.material_line(est, src, None, amount_rial=None, problem="MATERIAL_PRICE_MISSING", **none)
    with refused(rule):  # half a source
        f.material_line(est, src, pr, source_revision_no=None)
    with refused(rule):
        f.material_line(est, src, pr, source_id=None)
    missing = {"amount_rial": None, "input_qty": None, **none}
    f.material_line(est, src, None, line_no=2, problem="BOM_INCOMPLETE", **missing)
    f.material_line(
        est, src, None, line_no=3, component="LABOUR", source_kind="TIME_STANDARD",
        problem="TIME_STANDARD_MISSING", **missing,
    )  # fmt: skip
    f.material_line(
        est, src, None, line_no=4, component="TOOLING", source_kind="COMPONENT_POLICY",
        problem="COMPONENT_POLICY_MISSING", **missing,
    )  # fmt: skip
    rule = "ck_costing_estimate_line_amount_inputs"
    with refused(rule):
        f.material_line(est, src, None)
    with refused(rule):
        f.material_line(est, src, pr, input_qty=None)
    with refused("ck_costing_estimate_line_component_source"):
        f.material_line(est, src, None, component="OVERHEAD", amount_rial=None, problem="RATE_MISSING")
    with refused("ck_costing_estimate_line_component_source"):
        f.material_line(
            est, src, None, source_kind="COMPONENT_POLICY", amount_rial=None, problem="MATERIAL_PRICE_MISSING"
        )
    with refused("ck_costing_estimate_line_problem_input"):
        f.material_line(est, src, pr, amount_rial=None, problem="MATERIAL_PRICE_MISSING")


@db
def test_material_line_names_an_existing_bom_line_and_a_valid_price_of_its_material() -> None:
    bom, opc, src = f.approved_inputs()
    other = f.approved_inputs()[2]
    est = f.estimate(bom, opc, as_of=D1)
    rule = "ck_costing_estimate_line_source_exists"
    pr = f.decide(f.price(src))
    with refused(rule):
        f.material_line(est, src, pr, source_id=uuid.uuid4())
    with refused(rule):
        f.material_line(est, other, pr)
    with refused(rule):
        f.material_line(est, src, pr, source_revision_no=2)
    with refused("ck_costing_estimate_line_price_material"):
        f.material_line(est, src, f.decide(f.price(other)))
    rule = "ck_costing_estimate_line_price_valid"
    with refused(rule):
        f.material_line(est, src, f.price(src, no=2))  # PROPOSED
    with refused(rule):
        f.material_line(est, src, f.decide(f.price(src, D2, basis="LAST_PURCHASE")))
    old = f.decide(f.price(src, basis="SUPPLIER_QUOTATION"))
    f.supersede(old, D1)
    f.decide(f.price(src, D1, 2, basis="SUPPLIER_QUOTATION"))
    f.flush_deferred()
    with refused(rule):  # ended on the estimate date (half-open)
        f.material_line(est, src, old)
    expired = f.decide(f.price(src, no=2, uom_id=f4.uom("LENGTH").pk, valid_until=D1 - DAY))
    rule = "ck_costing_estimate_line_price_expired"
    with refused(rule):
        f.material_line(est, src, expired)
    with refused(rule):
        f.material_line(est, src, pr, amount_rial=None, problem="MATERIAL_PRICE_EXPIRED")
    f.material_line(est, src, expired, amount_rial=None, problem="MATERIAL_PRICE_EXPIRED")


def _published(op: OpcOperation, study: Any, maker: Any, approver: Any, policy: Any) -> TimeStandard:
    std = _standard(op, study, maker)
    one = TimeStandard.objects.filter(pk=std.pk)
    one.update(status="UNDER_REVIEW", submitted_by=maker, submitted_at=Now())
    one.update(status="APPROVED", decided_by=approver, decided_at=Now(), policy_revision=policy)
    one.update(status="PUBLISHED", published_by=user(), published_at=Now(), effective_from_utc=Now())
    return std


def _timed_inputs() -> tuple[Any, OpcRevision, OpcOperation, TimeStandard]:
    """An empty approved BOM, an approved OPC and a published time standard of its first operation."""
    maker, approver = user(), user()
    op, study = _closed_study(maker)
    policy = TimePolicy.objects.filter(status="APPROVED").first()
    if policy is None:
        policy = _policy(
            maker,
            decision_id="DEC-011",
            centre_method="MEDIAN",
            rating_method="UNRATED",
            allowance_basis="PCT_OF_BASIC",
        )
        f4.decide(TimePolicy, policy, maker, approver)
    opc = f4.decide(OpcRevision, OpcRevision.objects.get(pk=op.opc_revision_id), maker, approver)
    bom = f4.bom_revision(opc.style_revision, maker)
    f4.root(bom)
    f4.decide(type(bom), bom, maker, approver)
    return bom, opc, op, _published(op, study, maker, approver, policy)


def _timed(est: Estimate, no: int, std: TimeStandard | None, rate: Any, **over: Any) -> EstimateLine:
    data: dict[str, Any] = {
        "line_no": no,
        "component": "LABOUR",
        "source_kind": "TIME_STANDARD",
        "source_id": std.pk if std else None,
        "input_unit": "person_minute",
        "rate_revision": rate,
    }
    return f.material_line(est, None, None, **{**data, **over})


@db
def test_a_labour_minute_is_never_priced_with_a_machine_rate_or_the_reverse() -> None:
    maker, approver, publisher = user(), user(), user()
    op, study = _closed_study(maker)
    policy = _policy(
        maker,
        decision_id="DEC-011",
        centre_method="MEDIAN",
        rating_method="UNRATED",
        allowance_basis="PCT_OF_BASIC",
    )
    f4.decide(TimePolicy, policy, maker, approver)
    opc = f4.decide(OpcRevision, OpcRevision.objects.get(pk=op.opc_revision_id), maker, approver)
    std = _standard(op, study, maker)
    bom = f4.bom_revision(opc.style_revision, maker)
    f4.root(bom)
    f4.decide(type(bom), bom, maker, approver)
    est = f.estimate(bom, opc)

    def timed(no: int, component: str, rate: Any, **over: Any) -> Any:
        data = {
            "line_no": no,
            "component": component,
            "source_kind": "TIME_STANDARD",
            "source_id": std.pk,
            "input_unit": "person_minute",
            "rate_revision": rate,
        }
        return f.material_line(est, None, None, **{**data, **over})

    labour = f.decide(f.rate(f.rate_card("LABOUR")))
    machine = f.decide(f.rate(f.rate_card("MACHINE")))
    with refused("ck_costing_estimate_line_source_exists"):  # a DRAFT standard is no source
        timed(1, "LABOUR", labour)
    one = TimeStandard.objects.filter(pk=std.pk)
    one.update(status="UNDER_REVIEW", submitted_by=maker, submitted_at=Now())
    one.update(status="APPROVED", decided_by=approver, decided_at=Now(), policy_revision=policy)
    one.update(status="PUBLISHED", published_by=publisher, published_at=Now(), effective_from_utc=Now())
    for no, (component, good, bad) in enumerate(
        [
            ("LABOUR", labour, machine),
            ("SETUP_LABOUR", labour, machine),
            ("MACHINE", machine, labour),
            ("SETUP_MACHINE", machine, labour),
        ],
        1,
    ):
        with refused("ck_costing_estimate_line_rate_kind"):
            timed(no, component, bad)
        timed(no, component, good)
    with refused("ck_costing_estimate_line_rate_valid"):
        timed(9, "LABOUR", f.rate(f.rate_card("LABOUR")))
    with refused("ck_costing_estimate_line_rate_valid"):
        timed(9, "LABOUR", f.decide(f.rate(f.rate_card("LABOUR"), D1)))
    overhead = f.decide(f.rate(f.rate_card("OVERHEAD")))
    driver = {"source_kind": "OVERHEAD_DRIVER", "source_id": overhead.card_id}
    with refused("ck_costing_estimate_line_rate_kind"):
        timed(9, "OVERHEAD", labour, **driver)
    with refused("ck_costing_estimate_line_overhead_source"):
        timed(9, "OVERHEAD", overhead, **{**driver, "source_id": uuid.uuid4()})
    timed(9, "OVERHEAD", overhead, **driver)
    src = f.approved_inputs()[2]
    with refused("ck_costing_estimate_line_component_input"):
        timed(10, "LABOUR", None, price_revision=f.decide(f.price(src)))


# ======================================================================================== quotes
@db
def test_only_a_reviewed_quote_on_a_reviewed_estimate_is_issued_and_never_by_its_author() -> None:
    est = f.reviewed_estimate()
    author = user()
    rev = f.quote_revision(est, created_by=author)
    assert rev.margin_amount_rial == D(-2)  # a loss is a valid margin
    with refused("ck_costing_quote_revision_lifecycle"):
        f.issue(rev)
    f.review(rev)
    with refused("ck_costing_quote_revision_issued_by_other"):
        f.issue(rev, issued_by=author)
    with refused("ck_costing_quote_revision_validity"):
        f.issue(rev, valid_until=None)  # type: ignore[arg-type]
    with refused("ck_costing_quote_revision_not_expired"):
        f.issue(rev, valid_until=D0)
    with refused("ck_costing_quote_revision_issue_note"):
        f.issue(rev, issue_note="")
    Estimate.objects.filter(pk=est.pk).update(status="SUPERSEDED")
    with refused("ck_costing_quote_revision_estimate_reviewed"):
        f.issue(rev)

    bom, opc, src = f.approved_inputs()
    calculated = f.estimate(bom, opc)
    with refused("ck_costing_quote_revision_margin_estimate"):  # no margin on an unknown cost
        f.quote_revision(calculated)
    unknown = f.quote_revision(calculated, margin_amount_rial=None)
    with refused("ck_costing_quote_revision_margin_known"):
        f.review(unknown)
    f.material_line(calculated, src, f.decide(f.price(src)))
    f.calculate(calculated, "21")
    rev2 = f.quote_revision(calculated)
    f.review(rev2)
    with refused("ck_costing_quote_revision_estimate_reviewed"):
        f.issue(rev2)


@db
def test_an_issued_quote_is_frozen_except_its_later_status_and_is_the_only_one() -> None:
    est = f.reviewed_estimate()
    rev = f.quote_revision(est)
    f.review(rev)
    f.issue(rev)
    one = QuoteRevision.objects.filter(pk=rev.pk)
    change: dict[str, Any]
    for change in (
        {"unit_price_rial": D(9)},
        {"margin_amount_rial": D(9)},
        {"margin_basis": "x"},
        {"estimate": f.reviewed_estimate()},
    ):
        with refused("immutable_column"):
            one.update(**change)
    for change in ({"valid_until": D2}, {"issued_by": user()}, {"review_note": "x"}, {"closed_at": Now()}):
        with refused("_stamped"):
            one.update(**change)
    with refused("ck_costing_quote_revision_lifecycle"):
        one.update(status="DRAFT")
    with refused("ck_costing_quote_revision_expired_after"):
        one.update(status="EXPIRED", closed_at=Now())
    with refused("ck_costing_quote_revision_withdraw_reason"):
        one.update(status="WITHDRAWN", closed_at=Now())
    second = f.quote_revision(est, Quote.objects.get(pk=rev.quote_id), 2)
    f.review(second)
    with refused("uq_costing_quote_revision_one_issued"):
        f.issue(second)
    one.update(status="REVISED", closed_at=Now())
    f.issue(second)
    with refused("terminal_immutable"):
        one.update(status="WITHDRAWN", close_reason="x")
    rev.refresh_from_db()
    assert (rev.unit_price_rial, rev.valid_until) == (D(5), date(2099, 1, 1))
    old = f.quote_revision(est)
    f.review(old)
    f.issue(old)
    with connection.cursor() as cur:  # a quote of long ago: no path of the application can write it
        cur.execute("SET LOCAL session_replication_role = replica")
        cur.execute("UPDATE costing_quote_revision SET valid_until = %s WHERE id = %s", [D2, old.pk])
        cur.execute("SET LOCAL session_replication_role = origin")
    QuoteRevision.objects.filter(pk=old.pk).update(status="EXPIRED", closed_at=Now())


# ======================================================================================== skills
@db
def test_skill_level_range_decider_and_one_approved_level_per_validity() -> None:
    for level in (0, 6):
        with refused("ck_hr_skill_assessment_level"):
            f.assessment(level=level)
    with refused("ck_hr_skill_assessment_review_due"):
        f.assessment(review_due=D0 - DAY)
    by = user()
    row = f.assessment(proposed_by=by)
    with refused("ck_hr_skill_assessment_decided_by_other"):
        f.decide(row, by)
    f.decide(row)
    with refused("immutable_column"):
        SkillAssessment.objects.filter(pk=row.pk).update(level=5)
    second = f.assessment(skill_validity=row.skill_validity, level=5)
    with refused("uq_hr_skill_assessment_one_approved"):
        f.decide(second)
    SkillAssessment.objects.filter(pk=row.pk).update(status="SUPERSEDED")
    f.decide(second)
    row.skill_validity.refresh_from_db()
    assert row.skill_validity.skill_status == "LEARNER"  # a level never changes schedulability (P10-C4)


@db
def test_certificate_and_training_dates_and_life_cycle() -> None:
    base: dict[str, Any] = {
        "member": f5.member(),
        "title": "synthetic",
        "resource_class": f5.resource_class(),
    }
    with refused("ck_hr_certificate_valid_until"):
        Certificate.objects.create(**base, issued_on=D1, valid_until=D0)
    old = Certificate.objects.create(**base, issued_on=D0, valid_until=D0)
    open_end = Certificate.objects.create(**base, issued_on=D0)
    future = Certificate.objects.create(**base, issued_on=D0, valid_until=date(2099, 1, 1))
    with refused("ck_hr_certificate_expired_has_date"):
        Certificate.objects.filter(pk=open_end.pk).update(status="EXPIRED")
    with refused("ck_hr_certificate_expired_after"):
        Certificate.objects.filter(pk=future.pk).update(status="EXPIRED")
    with refused("ck_hr_certificate_revoked_pair"):
        Certificate.objects.filter(pk=future.pk).update(status="REVOKED", revoke_reason="x")
    with refused("ck_hr_certificate_revoke_reason"):
        Certificate.objects.filter(pk=future.pk).update(status="REVOKED", revoked_by=user(), revoked_at=Now())
    with refused("immutable_column"):
        Certificate.objects.filter(pk=future.pk).update(valid_until=D2)
    Certificate.objects.filter(pk=old.pk).update(status="EXPIRED")
    with refused("terminal_immutable"):
        Certificate.objects.filter(pk=old.pk).update(status="VALID")

    base = {"member": base["member"], "title": "synthetic", "started_on": D1}
    with refused("ck_hr_training_record_ended_on"):
        TrainingRecord.objects.create(**base, ended_on=D0, result="PASSED")
    row = TrainingRecord.objects.create(**base, result="IN_PROGRESS")
    TrainingRecord.objects.filter(pk=row.pk).update(result="PASSED", ended_on=D1)
    with refused("terminal_immutable"):
        TrainingRecord.objects.filter(pk=row.pk).update(result="NOT_PASSED")


# ======================================================================================== pay
@db
def test_a_pay_value_is_stored_only_as_ciphertext_of_the_platform_format() -> None:
    req = f.pay_request(value="123456")
    raw = bytes(PayChangeRequest.objects.get(pk=req.pk).proposed_salary_value_encrypted)
    assert b"123456" not in raw
    aad = b"hr_pay:" + str(req.pk).encode()
    assert crypto.decrypt(raw, key_ref=req.proposed_salary_value_key_ref, aad=aad) == f.pay_plain("123456")
    for plain in (b"123456", b"1" * 40, b"AKE1123", b""):
        with refused("ck_hr_pay_change_request_ciphertext"):
            f.pay_request(proposed_salary_value_encrypted=plain)
    with refused("ck_hr_pay_change_request_key_ref"):
        f.pay_request(proposed_salary_value_key_ref="")
    with pytest.raises((IntegrityError, DataError)), transaction.atomic():
        f.pay_request(proposed_salary_value_encrypted=None)
    change: dict[str, Any]
    for change in ({"proposed_salary_value_encrypted": raw + b"0"}, {"effective_from": D1}, {"reason": "x"}):
        with refused("immutable_column"):
            PayChangeRequest.objects.filter(pk=req.pk).update(**change)


@db
def test_pay_stages_run_in_order_and_only_through_decisions() -> None:
    req = f.pay_request()
    one = PayChangeRequest.objects.filter(pk=req.pk)
    order = "ck_hr_pay_change_decision_stage_order"
    with refused(order):  # DRAFT: not submitted yet
        f.pay_decision(req, "PERFORMANCE_REVIEW")
    for stage in ("HR_REVIEW", "MANAGEMENT_APPROVAL", "APPROVED", "EFFECTIVE", "REJECTED"):
        with refused("ck_hr_pay_change_request_lifecycle"):
            one.update(stage=stage)
    with refused("ck_hr_pay_change_request_lifecycle"):
        f.pay_request(stage="APPROVED")
    f.submit_pay(req)
    with refused("ck_hr_pay_change_request_lifecycle"):
        one.update(stage="WITHDRAWN")
    stages = ["PERFORMANCE_REVIEW", "HR_REVIEW", "MANAGEMENT_APPROVAL", "APPROVED"]
    for now, nxt in pairwise(stages):
        for stage in set(stages[:3]) - {now}:
            with refused(order):
                f.pay_decision(req, stage)
        with refused("ck_hr_pay_change_request_by_decision"):
            one.update(stage=nxt)
        with refused("ck_hr_pay_change_request_by_decision"):
            one.update(stage="REJECTED")
        f.pay_decision(req, now)
        req.refresh_from_db()
        assert req.stage == nxt
    with refused("ck_hr_pay_change_request_effective_by_record"):
        one.update(stage="EFFECTIVE")
    with refused("ck_hr_pay_change_decision_stage"):
        f.pay_decision(req, "APPROVED")

    for n in range(3):  # a rejection at any review stage is final
        gone = f.pay_request()
        f.submit_pay(gone)
        for stage in stages[:n]:
            f.pay_decision(gone, stage)
        f.pay_decision(gone, stages[n], decision="REJECT")
        gone.refresh_from_db()
        assert gone.stage == "REJECTED"
        with refused("terminal_immutable"):
            f.submit_pay(gone)
        with refused(order):
            f.pay_decision(gone, stages[n])
    back = f.pay_request()
    PayChangeRequest.objects.filter(pk=back.pk).update(stage="WITHDRAWN")


@db
def test_nobody_decides_an_own_pay_request_or_two_stages() -> None:
    asker, writer, first = user(), user(), user()
    req = f.pay_request(requested_by=asker, created_by=writer)
    f.submit_pay(req)
    for by in (asker, writer):
        with refused("ck_hr_pay_change_decision_not_requester"):
            f.pay_decision(req, "PERFORMANCE_REVIEW", by)
    f.pay_decision(req, "PERFORMANCE_REVIEW", first)
    with refused("uq_hr_pay_change_decision_once"):
        f.pay_decision(req, "HR_REVIEW", first)
    with refused("ck_hr_pay_change_decision_not_requester"):
        f.pay_decision(req, "HR_REVIEW", asker)
    f.pay_decision(req, "HR_REVIEW")
    with refused("uq_hr_pay_change_decision_once"):
        f.pay_decision(req, "MANAGEMENT_APPROVAL", first)
    assert PayChangeDecision.objects.filter(request=req).count() == 2


@db
def test_a_pay_record_is_exactly_an_approved_request_of_the_member() -> None:
    events = OutboxEvent.objects.count()
    member = f5.member()
    rule = "ck_hr_pay_record_approved_request"
    open_req = f.pay_request(member)
    with refused(rule):
        f.pay_record(open_req)
    req = f.approved_pay_request(member)
    with refused(rule):
        f.pay_record(req, member_id=f5.member().pk)
    other = f.pay_request(member, value="2")
    rule = "ck_hr_pay_record_as_approved"
    with refused(rule):
        f.pay_record(req, salary_value_encrypted=bytes(other.proposed_salary_value_encrypted))
    with refused(rule):
        f.pay_record(req, effective_from=D1)
    rec = f.pay_record(req)
    req.refresh_from_db()
    assert req.stage == "EFFECTIVE"
    with refused("ck_hr_pay_record_approved_request"):
        f.pay_record(req)
    early = f.approved_pay_request(member, timezone.localdate() + timedelta(days=3))
    with refused("ck_hr_pay_record_not_early"):
        f.pay_record(early)
    with refused("append-only"):
        PayRecord.objects.filter(pk=rec.pk).update(effective_from=D1)
    assert OutboxEvent.objects.count() == events  # pay emits no event


@db
def test_pay_periods_of_a_member_never_overlap() -> None:
    member = f5.member()
    for start in (D0, D2):
        f.pay_record(f.approved_pay_request(member, start))
    rule = "ck_hr_pay_record_no_overlap"
    for start in (D0 - DAY, D0, D1, D2):
        req = f.approved_pay_request(member, start)
        with refused(rule):
            f.pay_record(req)
    f.pay_record(f.approved_pay_request(f5.member(), D0))
    assert _rows(
        "SELECT effective_from, effective_to FROM hr_pay_record_period_v WHERE member_id = %s ORDER BY 1",
        [member.pk],
    ) == [(D0, D2), (D2, None)]


@db
def test_pay_access_log_names_reader_member_and_purpose() -> None:
    req = f.pay_request()
    with refused("ck_hr_pay_access_log_purpose"):
        PayAccessLog.objects.create(actor=user(), member_id=req.member_id, purpose="")
    with refused("ck_hr_pay_access_log_member"):
        PayAccessLog.objects.create(actor=user(), member=f5.member(), pay_change_request=req, purpose="x")
    with refused("actor_id"):
        PayAccessLog.objects.create(member_id=req.member_id, purpose="x")
    PayAccessLog.objects.create(
        actor=user(), member_id=req.member_id, pay_change_request=req, purpose="x", request_id=uuid.uuid4()
    )


# ======================================================================================== labour rate runs
def _records(n: int, start: date = D0) -> list[PayRecord]:
    return [f.pay_record(f.approved_pay_request(f5.member(), start)) for _ in range(n)]


@db
def test_a_labour_rate_names_a_run_of_its_class_and_other_rates_name_none() -> None:
    card = f.rate_card("LABOUR")
    rule = "ck_costing_rate_revision_labour_run"
    with refused(rule):  # never typed in by hand (INV-10-16)
        f.rate(card, labour_rate_run=None)
    other = f.labour_run()
    with refused(rule):
        f.rate(card, labour_rate_run=other)
    own = f.labour_run(card.resource_class)
    row = f.rate(card, labour_rate_run=own)
    f.decide(row)
    for run in (None, other):
        with refused("immutable_column"):
            type(row).objects.filter(pk=row.pk).update(labour_rate_run=run)
    for kind in ("MACHINE", "OVERHEAD"):
        entered = f.rate_card(kind)
        with refused("ck_costing_rate_revision_no_run"):
            f.rate(entered, labour_rate_run=own)
        f.rate(entered)
    f.flush_deferred()


@db
def test_a_run_is_of_a_skill_class_and_one_member_is_always_a_small_group() -> None:
    recs = _records(2)
    for kind in ("MACHINE_CLASS", "TOOL_KIND"):
        with refused("ck_hr_labour_rate_run_class_kind"):
            f.labour_run(f5.resource_class(kind), recs)
    with refused("ck_hr_labour_rate_run_small_group"):
        f.labour_run(records=recs[:1], small_group=False)
    with refused("ck_hr_labour_rate_run_not_future"):
        f.labour_run(records=recs, pay_as_of=timezone.localdate() + timedelta(days=3))
    with refused("ck_hr_labour_rate_run_member_count"):
        f.labour_run(records=[], total_minutes=D(1))
    with refused("ck_hr_labour_rate_run_minutes_pos"):
        f.labour_run(records=recs, total_minutes=D(0))
    with refused("ck_hr_labour_rate_run_input_hash"):
        f.labour_run(records=recs, input_hash="x")
    with refused("ck_hr_labour_rate_run_rule_version"):
        f.labour_run(records=recs, rule_version="")
    # above one member the size of a small group is open (P10-D8): the database takes both
    f.labour_run(records=recs, small_group=True)
    f.labour_run(records=recs, small_group=False)
    f.flush_deferred()


@db
def test_run_inputs_are_complete_one_per_member_and_closed() -> None:
    a, b, c = _records(3)
    rule = "ck_hr_labour_rate_run_complete"
    with refused(rule):
        f.labour_run(records=[a, b], inputs=False)
    with refused(rule):
        f.labour_run(records=[a], member_count=2)
    with refused(rule):
        f.labour_run(records=[a, b], total_minutes=D(3))
    run = f.labour_run(records=[a, b])
    f.flush_deferred()
    with refused("ck_hr_labour_rate_run_input_closed"):
        f.run_input(run, c, 3)
    with refused("uq_hr_labour_rate_run_input_seq"):
        f.run_input(run, c, 2)
    with refused("uq_hr_labour_rate_run_input_member"):
        f.run_input(f.labour_run(records=[a, b], inputs=False), a)
        f.run_input(LabourRateRun.objects.latest("created_at"), a, 2)
    with refused("ck_hr_labour_rate_run_input_minutes_pos"):
        f.run_input(f.labour_run(records=[a], inputs=False), a, minutes=D(0))


@db
def test_a_run_input_is_the_members_own_pay_record_in_force_on_the_date() -> None:
    member = f5.member()
    old = f.pay_record(f.approved_pay_request(member, D0))
    new = f.pay_record(f.approved_pay_request(member, D2))
    (other,) = _records(1)
    rule = "ck_hr_labour_rate_run_input_in_force"
    for as_of, good, bad in ((D0, old, new), (D2 - DAY, old, new), (D2, new, old)):
        with refused(rule):
            f.labour_run(records=[bad], pay_as_of=as_of)
        f.labour_run(records=[good], pay_as_of=as_of)
    with refused(rule):  # no pay yet on that date
        f.labour_run(records=[old], pay_as_of=D0 - DAY)
    with refused(rule):
        f.run_input(f.labour_run(records=[old], inputs=False), other, member_id=member.pk)
    f.flush_deferred()


# ======================================================================================== metrics
@db
def test_a_metric_revision_is_decided_by_another_and_only_one_is_published() -> None:
    by = user()
    rev = f.metric_revision(proposed_by=by)
    one = MetricRevision.objects.filter(pk=rev.pk)
    with refused("ck_analytics_metric_revision_decided_by_other"):
        f.decide(rev, by)
    with refused("ck_analytics_metric_revision_lifecycle"):
        one.update(status="PUBLISHED")
    f.publish(rev)
    change: dict[str, Any]
    for change in (
        {"formula_text": "x"},
        {"allowed_dimensions": []},
        {"unit": "x"},
        {"formula_key": "other"},
    ):
        with refused("immutable_column"):
            one.update(**change)
    with refused("_stamped"):
        one.update(published_by=user())
    metric = Metric.objects.get(pk=rev.metric_id)
    second = f.metric_revision(metric, 2)
    with refused("uq_analytics_metric_revision_one_published"):
        f.publish(second)
    with refused("ck_analytics_metric_revision_retired_pair"):
        one.update(status="RETIRED")
    one.update(status="RETIRED", retired_by=user(), retired_at=Now())
    f.publish(second)
    with refused("terminal_immutable"):
        one.update(status="PUBLISHED", retired_by=None, retired_at=None)
    with refused("ck_analytics_metric_code"):
        Metric.objects.create(code="Bad Code", created_by=by)
    with refused("ck_analytics_metric_revision_arrays"):
        f.metric_revision(metric, 3, required_sources={"a": 1})
    with refused("ck_analytics_metric_revision_names"):
        f.metric_revision(metric, 3, allowed_dimensions=[1])


@db
def test_a_snapshot_has_a_value_exactly_when_ok_and_uses_the_published_definition() -> None:
    rule = "ck_analytics_metric_snapshot_published"
    draft = f.metric_revision()
    with refused(rule):
        f.snapshot(draft)
    rev = f.publish(draft)
    value = "ck_analytics_metric_snapshot_value_iff_ok"
    with refused(value):
        f.snapshot(rev, value=None)
    for state in ("STALE", "UNAVAILABLE", "NOT_APPROVED"):
        with refused(value):
            f.snapshot(rev, state=state)
        f.snapshot(rev, state=state, value=None, sources=0)
    with refused("ck_analytics_metric_snapshot_dimension_allowed"):
        f.snapshot(rev, dimensions={"person": "x"})
    with refused("ck_analytics_metric_snapshot_coverage"):
        f.snapshot(rev, coverage_known=3)
    with refused("ck_analytics_metric_snapshot_period"):
        f.snapshot(rev, period_to=D0 - DAY)
    snap = f.snapshot(rev)
    f.lineage(snap)
    MetricRevision.objects.filter(pk=rev.pk).update(status="RETIRED", retired_by=user(), retired_at=Now())
    with refused(rule):
        f.snapshot(rev)
    assert MetricSnapshot.objects.get(pk=snap.pk).metric_revision_id == rev.pk


@db
def test_lineage_is_complete_closed_and_never_a_pay_table() -> None:
    rev = f.publish(f.metric_revision())
    with refused("ck_analytics_metric_snapshot_lineage_complete"):
        f.lineage(f.snapshot(rev, sources=2))
    snap = f.snapshot(rev, sources=2)
    pay_tables = [t for t in TABLES if t.startswith("hr_pay")] + ["hr_pay_record_period_v"]
    pay_tables += ["hr_labour_rate_run", "hr_labour_rate_run_input"]
    assert len(pay_tables) == 8
    for source in pay_tables:
        with refused("ck_analytics_metric_lineage_no_pay"):
            f.lineage(snap, source_type=source)
    for source in ("public.hr_pay_record", "HR_PAY_RECORD", " hr_pay_record"):
        with refused("ck_analytics_metric_lineage_source_"):
            f.lineage(snap, source_type=source)
    with refused("ck_analytics_metric_lineage_source_table"):  # no alias of a table
        f.lineage(snap, source_type="member_income")
    for source in ("hr_pay_record", "public.hr_pay_record", "HR_PAY_RECORD", "hr_labour_rate_run_input"):
        with refused("ck_analytics_metric_revision_no_pay_source"):
            f.metric_revision(required_sources=["commercial_customer_order", source])
    f.lineage(snap, 1)
    f.lineage(snap, 2, contribution=D(-1))
    f.flush_deferred()
    with refused("ck_analytics_metric_lineage_closed"):
        f.lineage(snap, 3)
    with refused("uq_analytics_metric_lineage_seq"):
        f.lineage(snap, 2)


@db
def test_rev1025_lineage_is_an_existing_row_of_a_declared_ordinary_table() -> None:
    rev = f.publish(f.metric_revision())
    with refused("ck_analytics_metric_snapshot_ok_has_lineage"):
        f.snapshot(rev, sources=0)
    f.snapshot(rev, sources=0, state="UNAVAILABLE", value=None)
    snap = f.snapshot(rev)
    for relation in ("uq_engineering_resource_class_code", "ix_erescl_created_by", "no_such_table"):
        with refused("ck_analytics_metric_lineage_source_table"):
            f.lineage(snap, source_type=relation)
    views = _rows(
        "SELECT c.relname FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'id' "
        "WHERE c.relkind IN ('v', 'm') AND c.relnamespace = 'public'::regnamespace AND c.relname !~ '^hr_pay'"
    )
    for (view,) in views:
        with refused("ck_analytics_metric_lineage_source_table"):
            f.lineage(snap, source_type=view)
    with refused("ck_analytics_metric_lineage_source_declared"):
        f.lineage(snap, source_type="workforce_member", source_id=f5.member().pk)
    with refused("ck_analytics_metric_lineage_source_row"):
        f.lineage(snap, source_id=uuid.uuid4())
    banned = ("rate_revision", "estimate", "estimate_line", "quote", "quote_revision")
    for source in (f"costing_{t}" for t in banned):
        with refused("ck_analytics_metric_lineage_no_pay"):
            f.lineage(snap, source_type=source)
        with refused("ck_analytics_metric_revision_no_pay_source"):
            f.metric_revision(required_sources=[source])
    f.lineage(snap)
    f.flush_deferred()


# ======================================================================================== review 10.2
def _in_clear_sql(table: str, row: Any, **over: Any) -> None:
    """Insert a copy of ``row`` with other values by plain SQL, as a script beside the ORM would."""
    cols = [str(c.column) for c in row._meta.concrete_fields]
    data = {str(c.column): getattr(row, c.attname) for c in row._meta.concrete_fields}
    data.update(over, id=uuid.uuid4())
    marks = ", ".join(["%s"] * len(cols))
    with connection.cursor() as cur:
        cur.execute(
            f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({marks})",  # noqa: S608 - fixed names
            [data[c] for c in cols],
        )


@db
def test_rev1024_every_number_refuses_nan_and_infinity() -> None:
    cols = _rows(
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE table_name = ANY(%s) AND data_type = 'numeric'",
        [TABLES],
    )
    assert set(cols) == set(GUARDS.NUMERIC)
    checks = {
        r[0]: r[1]
        for r in _rows(
            "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint WHERE conname LIKE '%%_finite'"
        )
    }
    for t, c in GUARDS.NUMERIC:
        assert all(v in checks[f"ck_{t}_{c}_finite"] for v in ("NaN", "'Infinity'", "-Infinity")), (t, c)
    bom, opc, src = f.approved_inputs()
    est, rate_row, pr = f.estimate(bom, opc), f.rate(f.rate_card("MACHINE")), f.decide(f.price(src))
    run = f.labour_run()
    snap = f.snapshot(f.publish(f.metric_revision()))
    f.lineage(snap)
    line_row = EstimateLine(
        estimate=est, line_no=1, component="MATERIAL", source_kind="BOM_LINE", source_id=src.pk,
        source_revision_no=1, input_qty=D(1), input_unit="x", price_revision=pr, amount_rial=D(1),
        created_by=user(), created_at=timezone.now(),
    )  # fmt: skip
    quote_row = f.quote_revision(f.reviewed_estimate())
    for table, row, col, extra in (
        ("costing_rate_revision", rate_row, "amount_rial", {"revision_no": 2}),
        ("costing_material_price_revision", f.price(src, no=8), "amount_rial", {"revision_no": 9}),
        ("costing_estimate", est, "quantity", {"estimate_no": "SYN-NAN"}),
        ("costing_estimate_line", line_row, "amount_rial", {}),
        ("costing_estimate_line", line_row, "input_qty", {}),
        ("costing_quote_revision", quote_row, "unit_price_rial", {"revision_no": 2}),
        ("costing_quote_revision", quote_row, "margin_amount_rial", {"revision_no": 2}),
        ("hr_labour_rate_run", run, "total_minutes", {}),
        ("analytics_metric_snapshot", snap, "value", {"dimensions": "{}", "source_watermarks": "[]"}),
    ):
        with refused(f"ck_{table}_{col}_finite"):
            _in_clear_sql(table, row, **{**extra, col: "NaN"})
        with pytest.raises((IntegrityError, DataError)), transaction.atomic():
            _in_clear_sql(table, row, **{**extra, col: "Infinity"})


@db
def test_rev1021_every_time_stamp_is_the_clock_of_the_database() -> None:
    old = datetime(2020, 1, 1, tzinfo=UTC)
    future = datetime(2099, 1, 1, tzinfo=UTC)
    # every *_at column is written by a clock trigger (or the touch trigger): none is left to the caller
    stamped = {(t, c) for t, groups in GUARDS.STAMPED.items() for _s, cs in groups for c in cs}
    stamped.add((CANCEL.TABLE, "decided_at"))  # test_phase10_pay_cancellation
    at_insert = {
        (t, c)
        for t in TABLES
        for c in GUARDS.INSERT_CLOCK.get(
            t, ("created_at", "updated_at") if t in (*GUARDS.MUTABLE, CANCEL.TABLE) else ("created_at",)
        )
    }
    at = _rows(
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE table_name = ANY(%s) AND data_type = 'timestamp with time zone'",
        [TABLES],
    )
    assert {a for a in at if a not in stamped} == at_insert

    def fresh(row: Any, *names: str) -> None:
        row.refresh_from_db()
        for n in names:
            assert abs(timezone.now() - getattr(row, n)) < timedelta(minutes=5), (row, n)

    est = f.reviewed_estimate()
    rev = f.quote_revision(est, created_at=old, updated_at=future)
    fresh(rev, "created_at", "updated_at")
    f.review(rev)
    for lie in (old, future):  # the backdated issue of the review
        with refused("ck_costing_quote_revision_not_expired"):
            f.issue(rev, valid_until=date(2020, 1, 2), issued_at=lie)
    f.issue(rev, issued_at=old)
    fresh(rev, "issued_at", "reviewed_at")
    with refused("ck_costing_quote_revision_expired_after"):
        QuoteRevision.objects.filter(pk=rev.pk).update(status="EXPIRED", closed_at=future)
    QuoteRevision.objects.filter(pk=rev.pk).update(status="WITHDRAWN", closed_at=future, close_reason="x")
    fresh(rev, "closed_at")
    row = f.rate(f.rate_card("MACHINE"))
    type(row).objects.filter(pk=row.pk).update(
        status="APPROVED", decided_by=user(), decided_at=old, decision_note="x"
    )
    fresh(row, "decided_at")
    req = f.pay_request()
    f.submit_pay(req)
    fresh(f.pay_decision(req, "PERFORMANCE_REVIEW", decided_at=old), "decided_at")
    fresh(
        PayAccessLog.objects.create(actor=user(), member_id=req.member_id, purpose="x", accessed_at=old),
        "accessed_at",
    )
    snap = f.snapshot(f.publish(f.metric_revision()), computed_at=future)
    fresh(snap, "computed_at")
    f.lineage(snap)


@db
def test_rev1022_calculated_covers_every_bom_line_once() -> None:
    bom, opc, src = f.approved_inputs(more_lines=1)
    other = BomLine.objects.exclude(pk=src.pk).get(bom_revision=bom)
    est = f.estimate(bom, opc)
    pr = f.decide(f.price(src))
    f.material_line(est, src, pr)
    with refused("uq_costing_estimate_line_source"):
        f.material_line(est, src, pr, line_no=2)
    with refused("ck_costing_estimate_bom_covered"):
        f.calculate(est, "21")
    f.material_line(est, other, None, line_no=2, amount_rial=None, problem="MATERIAL_PRICE_MISSING")
    f.calculate(est, None)
    # alternatives: which one is used is open, none at all is refused
    bom, opc, src = f.approved_inputs(more_lines=2, alternative_set_label="SYN-A")
    est = f.estimate(bom, opc)
    f.material_line(est, src, f.decide(f.price(src)))
    with refused("ck_costing_estimate_bom_covered"):
        f.calculate(est, "21")
    alt = BomLine.objects.filter(bom_revision=bom, alternative_set_label="SYN-A").first()
    assert alt
    f.material_line(est, alt, f.decide(f.price(alt)), line_no=2)
    f.calculate(est, "42")


@db
def test_rev1022_calculated_covers_every_operation() -> None:
    bom, opc, _op, std = _timed_inputs()
    labour = f.decide(f.rate(f.rate_card("LABOUR")))
    machine = f.decide(f.rate(f.rate_card("MACHINE")))
    n_ops = OpcOperation.objects.filter(opc_revision=opc).count()
    assert n_ops == 1
    est = f.estimate(bom, opc)
    _timed(est, 1, std, machine, component="MACHINE", input_unit="machine_minute")
    with refused("ck_costing_estimate_opc_covered"):
        f.calculate(est, "21")
    _timed(est, 2, std, labour)
    f.calculate(est, "42")

    ops: list[dict[str, Any]] = [
        {},
        {"kind": "WAIT"},
        {"optional": True},
        {"alternative_group": "SYN-G"},
        {"alternative_group": "SYN-G"},
    ]
    bom, opc, src = f.approved_inputs(operations=ops)
    est = f.estimate(bom, opc)
    f.material_line(est, src, f.decide(f.price(src)))
    gap: dict[str, Any] = {
        "source_revision_no": None,
        "input_qty": None,
        "amount_rial": None,
        "problem": "TIME_STANDARD_MISSING",
    }
    for no in (2, 3):  # one plain operation and one group; waiting and optional work are not demanded
        with refused("ck_costing_estimate_opc_covered"):
            f.calculate(est, "21" if no == 2 else None)
        _timed(est, no, None, None, **gap)
    f.calculate(est, None)


@db
def test_rev1023_a_time_standard_of_another_style_or_opc_is_no_source() -> None:
    bom, opc, _op, own = _timed_inputs()
    foreign = _timed_inputs()[3]
    labour = f.decide(f.rate(f.rate_card("LABOUR")))
    est = f.estimate(bom, opc)
    with refused("ck_costing_estimate_line_source_exists"):
        _timed(est, 1, foreign, labour)
    maker, approver = user(), user()
    second = f4.opc_revision(opc.style_revision, maker, revision_no=2, change_reason="synthetic")
    OpcRevision.objects.filter(pk=opc.pk).update(status="SUPERSEDED")
    f4.decide(OpcRevision, second, maker, approver)
    with refused("ck_costing_estimate_line_source_exists"):  # same style, other OPC revision
        _timed(f.estimate(bom, second), 1, own, labour)
    _timed(est, 1, own, labour)


@db
def test_rev1026_the_ciphertext_length_does_not_show_the_number_of_digits() -> None:
    blobs = [
        bytes(f.pay_request(value=v).proposed_salary_value_encrypted) for v in ("1", "1234567", "9" * 20)
    ]
    assert {len(b) for b in blobs} == {64}
    for n in (39, 63, 65):
        with refused("ck_hr_pay_change_request_ciphertext"):
            f.pay_request(proposed_salary_value_encrypted=b"AKE1" + b"0" * (n - 4))
    defs = _rows(
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname LIKE 'ck_hr_pay%%ciphertext'"
    )
    assert len(defs) == 2 and all("= 64" in d[0] for d in defs)
    for ref in ("1234567", "12,500", "a b"):  # a value typed as key name
        with refused("ck_hr_pay_change_request_key_ref"):
            f.pay_request(proposed_salary_value_key_ref=ref)


@db
def test_rev1027_the_writer_of_a_row_never_decides_or_reviews_it() -> None:
    src = f.approved_inputs()[2]
    writer = user()
    for row in (
        f.rate(f.rate_card("MACHINE"), created_by=writer),
        f.price(src, created_by=writer),
        f.assessment(created_by=writer),
        f.metric_revision(created_by=writer),
    ):
        for status in ("APPROVED", "REJECTED"):
            with refused(f"ck_{row._meta.db_table}_decided_by_not_created"):
                f.decide(row, writer, status)
        f.decide(row)
    bom, opc, src = f.approved_inputs()
    est = f.estimate(bom, opc, created_by=writer)
    f.material_line(est, src, f.decide(f.price(src)))
    f.calculate(est, "21")
    rev = f.quote_revision(est, created_by=writer)
    reviewed: tuple[Any, ...] = (est, rev)
    for item in reviewed:
        with refused(f"ck_{item._meta.db_table}_reviewed_by_not_created"):
            type(item).objects.filter(pk=item.pk).update(
                status="REVIEWED", reviewed_by=writer, reviewed_at=Now(), review_note="x"
            )
        f.review(item)


@db
def test_rev1028_no_past_end_before_the_date_of_an_estimate_that_uses_it() -> None:
    bom, opc, src = f.approved_inputs()
    today = timezone.localdate(timezone=ZoneInfo("Asia/Tehran"))
    pr = f.decide(f.price(src))
    f.material_line(f.estimate(bom, opc, as_of=D1), src, pr)
    rule = "ck_costing_material_price_revision_backdated"
    for end in (D0 + DAY, D1):
        with refused(rule):
            f.supersede(pr, end)
    with refused("_successor"):  # a later end only needs its successor
        f.supersede(pr, D1 + DAY)
    std_bom, std_opc, _op, std = _timed_inputs()
    card = f.rate_card("LABOUR")
    row = f.decide(f.rate(card))
    _timed(f.estimate(std_bom, std_opc, as_of=today), 1, std, row)
    with refused("ck_costing_rate_revision_backdated"):
        f.supersede(row, today - DAY)
    f.supersede(row, today)
    f.decide(f.rate(card, today, 2))
    f.flush_deferred()


# ======================================================================================== concurrency
@pytest.fixture
def phase10_tx(phase04_tx: None) -> None:
    ensure_phase02_catalogue()
    f4.ensure_phase04_catalogue()


def _lost(result: Any, rule: str) -> None:
    assert isinstance(result, IntegrityError), result
    assert rule in str(result), str(result)


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase10_tx")
def test_two_people_decide_one_stage_at_once_and_the_second_waits_and_is_refused() -> None:
    req = f.pay_request()
    f.submit_pay(req)
    a, b = user(), user()
    result = _second_session_waits_for_first(
        lambda: f.pay_decision(req, "PERFORMANCE_REVIEW", b, decision="REJECT"),
        lambda: f.pay_decision(req, "PERFORMANCE_REVIEW", a),
    )
    _lost(result, "PAY_REQUEST_STAGE_ORDER")
    req.refresh_from_db()
    assert req.stage == "HR_REVIEW"


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase10_tx")
def test_two_pay_records_of_one_member_at_once_never_overlap() -> None:
    member = f5.member()
    late, early = f.approved_pay_request(member, D2), f.approved_pay_request(member, D0)
    result = _second_session_waits_for_first(lambda: f.pay_record(early), lambda: f.pay_record(late))
    _lost(result, "ck_hr_pay_record_no_overlap")
    assert PayRecord.objects.filter(member=member).count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase10_tx")
def test_no_line_slips_into_an_estimate_that_is_being_calculated() -> None:
    bom, opc, src = f.approved_inputs()
    est = f.estimate(bom, opc)
    pr = f.decide(f.price(src))
    f.material_line(est, src, pr)
    result = _second_session_waits_for_first(
        lambda: f.material_line(est, src, pr, line_no=2), lambda: f.calculate(est, "21")
    )
    _lost(result, "ck_costing_estimate_line_draft_only")
    est.refresh_from_db()
    assert (est.status, est.total_amount_rial) == ("CALCULATED", D(21))


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase10_tx")
def test_two_approvals_of_one_period_at_once_leave_one() -> None:
    card = f.rate_card()
    one, two = f.rate(card), f.rate(card, D1, 2)
    result = _second_session_waits_for_first(lambda: f.decide(two), lambda: f.decide(one))
    _lost(result, "ex_costing_rate_revision_period")


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase10_tx")
def test_a_run_waits_for_a_pay_record_written_at_the_same_time() -> None:
    member = f5.member()
    old = f.pay_record(f.approved_pay_request(member, D0))
    nxt = f.approved_pay_request(member, D1)
    skill = f5.resource_class("SKILL")
    result = _second_session_waits_for_first(
        lambda: f.labour_run(skill, [old], pay_as_of=D1), lambda: f.pay_record(nxt)
    )
    _lost(result, "ck_hr_labour_rate_run_input_in_force")


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase10_tx")
def test_a_line_and_a_backdated_end_of_its_price_never_both_succeed() -> None:
    bom, opc, src = f.approved_inputs()
    est = f.estimate(bom, opc, as_of=D2)
    pr = f.decide(f.price(src))
    result = _second_session_waits_for_first(
        lambda: f.supersede(pr, D1), lambda: f.material_line(est, src, pr)
    )
    _lost(result, "ck_costing_material_price_revision_backdated")


# ======================================================================================== migrations
V103 = import_module("platform_core.migrations.1010_phase10_pay_deputies")
V104 = import_module("platform_core.migrations.1013_phase10_hr_deputy")
# on tables of PHASE_01: 1008 (P10-D17) and 1010 (P10-D18)
LATER_TRIGGERS = {
    "trg_role_permission_pay_read",
    "trg_approval_request_pay_deputy",
    "trg_role_assignment_pay_deputy",  # 1015 (REV-1566)
}
P10 = {"1001_phase10_schema", "1002_phase10_db_guards", "1003_phase10_rollback_guard"}


def without_v100(catalogue: dict[str, list[tuple[Any, ...]]]) -> dict[str, list[tuple[Any, ...]]]:
    """The catalogue as the reverse of 1005 and 1004 leaves it."""
    return {
        "sources": catalogue["sources"],
        "permissions": [
            p
            for p in catalogue["permissions"]
            if p[0] not in {**MATRIX.PERMISSIONS, **V103.PERMISSIONS, **V104.PERMISSIONS}
        ],
        "roles": [
            (code, kind, status, {**V101.PREVIOUS_VERSIONS, **MATRIX.PREVIOUS_VERSIONS}.get(code, version))
            for code, kind, status, version in catalogue["roles"]
            if code not in {**MATRIX.ROLES, **V103.ROLES, **V104.ROLES}
        ],
    }


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase10_tx")
def test_migrate_down_and_up_restores_the_same_schema_and_touches_nothing_else() -> None:
    drop_all_added_kind_counters()
    full, catalogue = _snapshot(), _catalogue()
    try:
        _migrate(BEFORE)
        assert not {name for name in _applied() if name.startswith("1")}
        down = _snapshot()
        assert _catalogue() == without_v100(catalogue)
        # the owner guards are the bodies of 0060 again, byte-identical (0061 to 0064 change no guard)
        for name in OWNER_GUARDS:
            ((src,),) = _rows("SELECT prosrc FROM pg_proc WHERE proname = %s", [name])
            assert "'warehouse.opening.post'" in src and "hr.payroll" not in src, name
            assert src.strip() in V61.FORWARD_SQL, name
        views = _rows("SELECT viewname FROM pg_views WHERE schemaname = 'public' AND viewname ~ '^hr_'")
        assert views == []
    finally:
        _migrate(_leaf())
    assert _snapshot() == full  # empty schema diff
    assert _catalogue() == catalogue
    # the only difference to 0064 is the PHASE_10 objects and the list of the owner's approvals in three
    # functions (1005, DEC-022): no existing table, trigger or other function changed.
    # 1008 (P10-D17): the guard of role assignments; LATER_TRIGGERS
    own = {*TABLES, "hr_pay_record_period_v"}
    for part, rows in full.items():
        mine = {r[0] for r in rows} - {r[0] for r in down[part]}
        old = [r for r in rows if r[0] not in mine]
        if part == "functions":
            assert {a[0] for a, b in zip(old, down[part], strict=True) if a != b} == {
                *OWNER_GUARDS,
                "platform_role_assignment_guard",  # 1008, P10-D17
            }
        else:
            if part == "triggers":
                old = [r for r in old if r[1] not in LATER_TRIGGERS]
            assert old == down[part], part
        assert mine <= own if part != "functions" else all(n.startswith("phase10_") for n in mine), part


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase10_tx")
def test_rollback_is_refused_while_a_row_exists() -> None:
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    drop_all_added_kind_counters()
    metric = Metric.objects.create(code="syn_rollback", created_by=user())
    try:
        with pytest.raises(RuntimeError, match=r"PHASE10_ROLLBACK_REFUSED: .*analytics_metric"):
            _migrate(BEFORE)
        assert P10 <= _applied()  # 1005 and 1004 (nobody holds a role of it) went first, then 1003 refused
        assert Metric.objects.filter(pk=metric.pk).exists()
    finally:
        _migrate(_leaf())
