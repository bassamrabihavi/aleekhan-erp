"""DEC-011 signed time-study method sheet (1405/10/03; control/decisions/DECISION_LOG.md 2026-12-24 11:33
UTC), one test (or more) per item of the sheet:

1. 3 valid measurements from 3 different operators (study-local ``operator_no``, never an identity, DEC-080);
2. basic time = the median;
3. unrated: a rating other than UNRATED is refused;
4. allowance on basic time: seated 5 %, standing 7 %, heavy or hot 7 % (data of the approved policy);
5. engineering_approver approves, planning_manager publishes (matrix v6.3, migration 0062, reversible);
6. style-group reuse: ``test_phase04_style_time_groups.py`` (migration 0064, matrix v6.4);
7. an estimate «تخمین» is stored, never replaces a measured standard and never makes a FIRM commitment;
8. re-study on machine / tool, method, number of people, part shape - never on a material change alone; a new
   tool revision flags the standards measured with the old one.

Every value is SYNTHETIC."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from decimal import Decimal
from functools import partial
from importlib import import_module
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from platform_core.devtools import phase03_factories as f3
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase07_factories as f7
from platform_core.devtools.phase02_engine import Who, chain
from platform_core.engineering import opc, time_standards, time_study, tools
from platform_core.engineering.opc_models import OpcRevision
from platform_core.engineering.time_method import (
    ALLOWANCE,
    MIN_DISTINCT_OPERATORS,
    MIN_VALID_MEASUREMENTS,
    policy_mismatches,
    sampling_shortfall,
    sheet_policy_fields,
    with_allowance,
)
from platform_core.engineering.time_models import TimeObservation, TimePolicy, TimeStandard, TimeStudy
from platform_core.identity.models import RolePermission
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.tests.test_phase04_engine_services import (
    _approve_opc,
    _approved_policy,
    _fresh,
    _opc_with_ops,
    _rec,
    _study,
    refused,
)
from platform_core.tests.test_phase04_engine_services import ppl as ppl  # pytest fixture
from platform_core.tests.test_phase04_migrations import _applied, _leaf, _migrate, _snapshot
from platform_core.tests.test_phase04_migrations import phase04_tx as phase04_tx  # pytest fixture

pytestmark = pytest.mark.django_db
D = Decimal
APP = "platform_core"
V63 = import_module("platform_core.migrations.0062_dec011_matrix_v63")
M63 = import_module("platform_core.migrations.0063_dec011_time_method")
V64 = import_module("platform_core.migrations.0064_dec011_style_time_groups")
V70 = f7.migration("phase07_matrix_v70")
# the leaf: PHASE_07 (07.2) sits on top; it and 0064 (item 6) are reversed with them
HEAD = (APP, f7.migration_name("phase07_matrix_v70"))
BEFORE = (APP, "0061_dec017_matrix_v62")


# ---------------------------------------------------------------------------------------------- helpers
def _closed(
    ppl: dict[str, Who], secs: Sequence[tuple[str, int | None]], sr: Any | None = None
) -> tuple[Any, Any, Any]:
    """A study closed with one observation per ``(person seconds, operator_no)``."""
    r, op, st = _study(ppl, sr)
    for i, (sec, no) in enumerate(secs):
        _rec(ppl["tso"], st, minutes=i, person_active_seconds=[sec], operator_no=no)
    st = time_study.close_study(ppl["engo"].caller, st.pk, expected_version=_fresh(TimeStudy, st).row_version)
    return r, op, st


def _draft(ppl: dict[str, Who], st: Any, **kw: Any) -> TimeStandard:
    kw.setdefault("allowance_class", "SEATED")
    return time_standards.draft_standard(ppl["engo"].caller, study_id=st.pk, method_key="SYN", **kw)


def _approve(ppl: dict[str, Who], s: TimeStandard) -> TimeStandard:
    policy = _approved_policy(ppl["engo"].user, ppl["enga2"].user)
    s = time_standards.submit_standard(ppl["engo"].caller, s.pk, expected_version=s.row_version)
    return time_standards.decide_standard(
        ppl["enga"].caller, s.pk, approve=True, expected_version=s.row_version, policy_revision_id=policy.pk
    )


def _published(ppl: dict[str, Who], s: TimeStandard) -> TimeStandard:
    s = _approve(ppl, s)
    return time_standards.publish_standard(ppl["plm"].caller, s.pk, expected_version=s.row_version)


THREE = [("60", 1), ("50", 2), ("40", 3)]


# ---------------------------------------------------------------------------------------------- pure
def test_sheet_constants_are_the_signed_values() -> None:
    assert MIN_VALID_MEASUREMENTS == 3 and MIN_DISTINCT_OPERATORS == 3
    assert dict(ALLOWANCE) == {"SEATED": D("0.05"), "STANDING": D("0.07"), "HEAVY_OR_HOT": D("0.07")}
    assert policy_mismatches(**sheet_policy_fields()) == []


def test_sampling_shortfall_counts_measurements_and_distinct_operators() -> None:
    row = {"person_min_per_unit": D(1), "machine_min_per_unit": None}
    assert sampling_shortfall([row] * 3, [1, 2, 3]) == {}
    assert sampling_shortfall([row] * 3, [1, 1, 2]) == {
        "person_min_per_unit": {"measurements": 3, "operators": 2}
    }
    assert sampling_shortfall([row] * 2, [1, 2]) == {
        "person_min_per_unit": {"measurements": 2, "operators": 2}
    }
    # an observation without a number is a measurement but not an operator
    assert sampling_shortfall([row] * 4, [1, 2, None, None]) == {
        "person_min_per_unit": {"measurements": 4, "operators": 2}
    }
    # a wait has no people: only the count of measurements is needed
    wait = {"wait_calendar_min": D(5)}
    assert sampling_shortfall([wait] * 3, [None, None, None]) == {}


def test_with_allowance_applies_only_to_the_person_durations() -> None:
    basic = {
        "person_min_per_unit": D(1),
        "setup_person_min_per_batch": D(2),
        "machine_min_per_unit": D(3),
        "wait_calendar_min": None,
    }
    out = with_allowance(basic, D("0.07"))
    assert out == {
        "person_min_per_unit": D("1.07"),
        "setup_person_min_per_batch": D("2.14"),
        "machine_min_per_unit": D(3),
        "wait_calendar_min": None,
    }


# ---------------------------------------------------------------------------------------------- item 1
def test_item1_three_measurements_of_three_operators(ppl: dict[str, Who]) -> None:
    for secs in (
        [("60", 1), ("50", 1), ("40", 2)],
        [("60", 1), ("50", 2)],
        [("60", None), ("50", None), ("40", 1)],
    ):
        _r, _op, st = _closed(ppl, secs)
        ev = time_study.evaluate_study(ppl["engo"].caller, st.pk)
        assert ev["sampling_rule_met"] is False and ev["sampling_shortfall"]
        refused(partial(_draft, ppl, st), "SAMPLE_RULE_NOT_MET")
        # item 7: the same study may still give a stored estimate «تخمین»
        est = _draft(ppl, st, basis="ESTIMATE")
        assert est.basis == "ESTIMATE"
    _r, _op, st = _closed(ppl, THREE)
    ev = time_study.evaluate_study(ppl["engo"].caller, st.pk)
    assert (
        ev["sampling_rule_met"] is True and ev["distinct_operators"] == 3 and ev["sampling_shortfall"] == {}
    )
    assert _draft(ppl, st).basis == "MEASURED"


def test_item1_operator_no_is_a_small_study_local_number(ppl: dict[str, Who]) -> None:
    _r, _op, st = _study(ppl)
    for bad in (0, 100, True, "2"):
        refused(partial(_rec, ppl["tso"], st, operator_no=bad), "INVALID")
    o, _ = _rec(ppl["tso"], st, operator_no=7)
    assert o.operator_no == 7 and not hasattr(o, "operator_id")  # DEC-080: never an identity
    with pytest.raises(IntegrityError), transaction.atomic():
        TimeObservation.objects.filter(pk=o.pk).update(operator_no=0)


def test_item1_rule_is_checked_again_at_approval(ppl: dict[str, Who]) -> None:
    """Defence in depth: a draft whose basis says MEASURED while its sample misses the rule (a row changed
    outside the engine) is refused at approval."""
    _r, _op, st = _closed(ppl, [("60", 1), ("50", 1), ("40", 2)])
    s = _draft(ppl, st, basis="ESTIMATE")
    TimeStandard.objects.filter(pk=s.pk).update(basis="MEASURED")
    refused(lambda: _approve(ppl, _fresh(TimeStandard, s)), "SAMPLE_RULE_NOT_MET")


# ---------------------------------------------------------------------------------------------- items 2 + 4
@pytest.mark.parametrize(
    ("cls", "fraction"), [("STANDING", "0.07"), ("HEAVY_OR_HOT", "0.07"), ("SEATED", "0.05")]
)
def test_items2_4_median_of_an_even_sample_times_the_class_allowance(
    ppl: dict[str, Who], cls: str, fraction: str
) -> None:
    # 4 observations of 2 units: 60, 50, 40, 30 s -> median = (50 + 40) / 2 = 45 s / 2 units = 0.375 min
    _r, _op, st = _closed(ppl, [("60", 1), ("50", 2), ("40", 3), ("30", 4)])
    s = _draft(ppl, st, allowance_class=cls)
    assert s.statistics["person_min_per_unit"]["median"] == "0.3750"
    basic = D(45) / D(60) / D(2)
    assert s.std_person_min_per_unit == (basic * (1 + D(fraction))).quantize(D("0.0001"))
    assert s.allowance_class == cls and s.allowance_fraction == D(fraction)
    assert s.std_machine_min_per_unit == D("0.2500")  # machine: basic median, no allowance


def test_item4_allowance_class_is_required_and_checked_against_the_policy(ppl: dict[str, Who]) -> None:
    _r, _op, st = _closed(ppl, THREE)
    refused(lambda: _draft(ppl, st, allowance_class=""), "REQUIRED")
    refused(lambda: _draft(ppl, st, allowance_class="LYING"), "INVALID")
    refused(lambda: _draft(ppl, st, basis="GUESS"), "INVALID")
    s = _draft(ppl, st)
    _approved_policy(ppl["engo"].user, ppl["enga2"].user)
    s = time_standards.submit_standard(ppl["engo"].caller, s.pk, expected_version=s.row_version)
    # an APPROVED policy whose seated row differs from the signed sheet (factory row, never via the engine)
    TimePolicy.objects.filter(status="APPROVED").update(status="SUPERSEDED")
    fields = sheet_policy_fields()
    fields["allowance_rows"] = [
        {**r, "fraction": "0.06"} if r["condition"] == "SEATED" else r for r in fields["allowance_rows"]
    ]
    bad = f4.decide(
        TimePolicy,
        TimePolicy.objects.create(
            revision_no=TimePolicy.objects.count() + 1,
            created_by=ppl["engo"].user,
            change_reason="synthetic tampered row",
            **fields,
        ),
        ppl["engo"].user,
        ppl["enga2"].user,
    )
    refused(
        lambda: time_standards.decide_standard(
            ppl["enga"].caller, s.pk, approve=True, expected_version=s.row_version, policy_revision_id=bad.pk
        ),
        "TIME_METHOD_NOT_APPROVED",
    )
    TimePolicy.objects.filter(pk=bad.pk).update(status="SUPERSEDED")
    # both-or-none CHECK of the allowance columns
    with pytest.raises(IntegrityError), transaction.atomic():
        TimeStandard.objects.filter(pk=s.pk).update(allowance_fraction=None)


# ---------------------------------------------------------------------------------------------- item 3
def test_item3_a_rating_factor_is_refused(ppl: dict[str, Who]) -> None:
    for rating in ("WESTINGHOUSE", "PACE_110", "100"):
        refused(
            partial(
                time_standards.create_time_policy,
                ppl["engo"].caller,
                **{**sheet_policy_fields(), "rating_method": rating},
            ),
            "RATING_NOT_ALLOWED",
        )


# ---------------------------------------------------------------------------------------------- item 5
def test_item5_matrix_v63_approver_and_publisher() -> None:
    def holders(action: str) -> set[str]:
        return set(RolePermission.objects.filter(permission_id=action).values_list("role__code", flat=True))

    assert holders("engineering.time_standard.publish") == {"planning_manager"}
    assert "engineering_approver" in holders("engineering.time_standard.approve")
    assert "production_manager" not in holders("engineering.time_standard.approve")
    assert "planning_manager" in holders("engineering.time_standard.read")


def test_item5_publish_audit_and_outbox(ppl: dict[str, Who]) -> None:
    r, _op, st = _closed(ppl, THREE)
    s = _approve(ppl, _draft(ppl, st))
    _approve_opc(ppl, r)
    s = _fresh(TimeStandard, s)
    refused(
        lambda: time_standards.publish_standard(ppl["pm"].caller, s.pk, expected_version=s.row_version),
        code="ACCESS_DENIED",
    )
    s = time_standards.publish_standard(ppl["plm"].caller, s.pk, expected_version=s.row_version)
    assert s.status == "PUBLISHED" and s.published_by_id == ppl["plm"].user.pk
    a = AuditEvent.objects.filter(action="engineering.time_standard.publish", resource_id=str(s.pk)).get()
    assert a.scope["basis"] == "MEASURED"
    assert OutboxEvent.objects.filter(
        event_type="engineering.time_standard.published", payload__id=str(s.pk)
    ).exists()


# ---------------------------------------------------------------------------------------------- item 7
def test_item7_an_estimate_never_replaces_a_measured_standard(ppl: dict[str, Who]) -> None:
    _s, sr = chain()
    r, op, st = _study(ppl, sr)
    for i, (sec, no) in enumerate(THREE):
        _rec(ppl["tso"], st, minutes=i, person_active_seconds=[sec], operator_no=no)
    st = time_study.close_study(ppl["engo"].caller, st.pk, expected_version=_fresh(TimeStudy, st).row_version)
    _approve_opc(ppl, _fresh(OpcRevision, r))
    measured = _published(ppl, _draft(ppl, st))
    est = _approve(ppl, _draft(ppl, st, basis="ESTIMATE", change_reason="synthetic estimate"))
    refused(
        lambda: time_standards.publish_standard(ppl["plm"].caller, est.pk, expected_version=est.row_version),
        "ESTIMATE_CANNOT_REPLACE_MEASURED",
    )
    got = time_standards.resolve_time_standard(
        ppl["engo"].caller, style_revision_id=sr.pk, opc_operation_id=op.pk
    )
    assert got.standard_id == measured.pk and got.basis == "MEASURED"


# ---------------------------------------------------------------------------------------------- item 8
def test_item8_restudy_causes(ppl: dict[str, Who]) -> None:
    r, _op, st = _closed(ppl, THREE)
    _approve_opc(ppl, _fresh(OpcRevision, r))
    s = _published(ppl, _draft(ppl, st))

    def flag(cause: str) -> Any:
        return time_standards.flag_revalidation(
            ppl["enga"].caller,
            s.pk,
            reason="synthetic change",
            cause=cause,
            expected_version=_fresh(TimeStandard, s).row_version,
        )

    refused(lambda: flag("MATERIAL"), "MATERIAL_CHANGE_NEEDS_NO_RESTUDY")
    refused(lambda: flag(""), "REQUIRED")
    refused(lambda: flag("COLOUR"), "INVALID")
    s = flag("PART_SHAPE")
    assert s.revalidation_required and s.revalidation_cause == "PART_SHAPE"
    assert OutboxEvent.objects.filter(
        event_type="engineering.time_standard.revalidation_flagged", payload__id=str(s.pk)
    ).exists()
    with pytest.raises(IntegrityError), transaction.atomic():  # a cause only with the flag
        TimeStandard.objects.filter(pk=s.pk).update(revalidation_cause="MATERIAL")


def test_item8_a_new_die_revision_flags_the_standards_measured_with_the_old_one(ppl: dict[str, Who]) -> None:
    engo, enga = ppl["engo"], ppl["enga"]
    d = tools.create_die(engo.caller, die_name="تیغه ساختگی DEC-011", material="WOOD")
    r1 = tools.create_revision(
        "die", engo.caller, d.pk, content={"dxf_artifact_id": f3.dxf_artifact(engo.user, purpose="DIE").pk}
    )
    r1 = tools.submit_revision("die", engo.caller, r1.pk, expected_version=r1.row_version)
    r1 = tools.approve_revision("die", enga.caller, r1.pk, expected_version=r1.row_version)
    _s, sr = chain()
    r, (op, _b) = _opc_with_ops(ppl, sr)
    rc = opc.create_resource_class(
        engo.caller, kind="TOOL_KIND", code=f"SYN_DIE_{uuid.uuid4().hex[:6].upper()}", label_fa="قالب"
    )
    r = _fresh(OpcRevision, r)
    opc.add_resource_requirement(
        engo.caller,
        r.pk,
        expected_version=r.row_version,
        operation_id=op.pk,
        resource_class_id=rc.pk,
        die_revision_id=r1.pk,
    )
    st = time_study.create_study(
        engo.caller,
        opc_operation_id=op.pk,
        purpose="مطالعه ساختگی",
        observation_type="REPETITIVE_UNIT",
        observer_ids=[ppl["tso"].user.pk],
    )
    st = time_study.start_study(engo.caller, st.pk, expected_version=st.row_version)
    for i, (sec, no) in enumerate(THREE):
        _rec(ppl["tso"], st, minutes=i, person_active_seconds=[sec], operator_no=no)
    st = time_study.close_study(engo.caller, st.pk, expected_version=_fresh(TimeStudy, st).row_version)
    _approve_opc(ppl, _fresh(OpcRevision, r))
    s = _published(ppl, _draft(ppl, st))
    assert not s.revalidation_required
    r2 = tools.create_revision(
        "die",
        engo.caller,
        d.pk,
        change_reason="ابعاد ساختگی تغییر کرد",
        content={"dxf_artifact_id": f3.dxf_artifact(engo.user, purpose="DIE").pk},
    )
    r2 = tools.submit_revision("die", engo.caller, r2.pk, expected_version=r2.row_version)
    tools.approve_revision("die", enga.caller, r2.pk, expected_version=r2.row_version)
    s = _fresh(TimeStandard, s)
    assert s.revalidation_required and s.revalidation_cause == "MACHINE_OR_TOOL"
    a = AuditEvent.objects.filter(
        action="engineering.time_standard.flag_revalidation", resource_id=str(s.pk)
    ).get()
    assert a.scope["automatic"] is True and a.scope["cause"] == "MACHINE_OR_TOOL"


# ---------------------------------------------------------------------------------------------- gate
def test_the_dec011_gate_is_open_after_signature() -> None:
    from platform_core.engine import rules

    assert "DEC-011" in rules.APPROVED_RULE_DECISIONS
    assert rules.APPROVED_RULE_DECISIONS["DEC-011"].startswith("APPROVED option (a)")
    assert time_standards.method_sheet_signed()


# ---------------------------------------------------------------------------------------------- migrations
def _grants(action: str) -> set[str]:
    return set(RolePermission.objects.filter(permission_id=action).values_list("role__code", flat=True))


def _columns(table: str) -> set[str]:
    with connection.cursor() as cur:
        cur.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = %s",
            [table],
        )
        return {r[0] for r in cur.fetchall()}


NEW_STD_COLUMNS = {"basis", "allowance_class", "allowance_fraction", "revalidation_cause"}


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("phase04_tx")
def test_0062_0063_reverse_restores_v62_and_forward_restores_v63() -> None:
    from platform_core.identity.models import Role
    from platform_core.tests.migration_helpers import drop_all_added_kind_counters

    assert _leaf() == HEAD
    drop_all_added_kind_counters()
    schema_before = _snapshot()
    publish = "engineering.time_standard.publish"
    assert _grants(publish) == {"planning_manager"}
    try:
        _migrate(BEFORE)
        assert "0062_dec011_matrix_v63" not in _applied() and "0063_dec011_time_method" not in _applied()
        assert _grants(publish) == {"production_manager"}
        assert "planning_manager" not in _grants("engineering.time_standard.read")
        versions = dict(Role.objects.filter(code__in=list(V63.ROLES)).values_list("code", "matrix_version"))
        assert versions == dict(V63.PREVIOUS_VERSIONS)
        assert not NEW_STD_COLUMNS & _columns("engineering_time_standard")
        assert "operator_no" not in _columns("engineering_time_observation")
    finally:
        _migrate(_leaf())
    assert _snapshot() == schema_before
    assert _grants(publish) == {"planning_manager"}
    versions = dict(Role.objects.filter(code__in=list(V63.ROLES)).values_list("code", "matrix_version"))
    # 0064 (matrix v6.4) moved both roles on again, then v7.0
    assert versions == dict.fromkeys(V63.ROLES, V70.MATRIX_VERSION)
    assert {c: V70.PREVIOUS_VERSIONS[c] for c in V63.ROLES} == dict.fromkeys(V63.ROLES, "6.4")
    assert {c: V64.PREVIOUS_VERSIONS[c] for c in V63.ROLES} == dict.fromkeys(V63.ROLES, "6.3")
    assert NEW_STD_COLUMNS <= _columns("engineering_time_standard")
    assert (
        "revalidation_cause" in M63.FROZEN_FORWARD_SQL and "revalidation_cause" not in M63.FROZEN_REVERSE_SQL
    )


# ---------------------------------------------------------------------------------------------- PHASE_05
@pytest.fixture
def p5() -> dict[str, Who]:
    """The PHASE_05 world's people (as ``test_phase05_engine_services.p``)."""
    from platform_core.devtools import phase02_factories as f2
    from platform_core.devtools import phase05_factories as f5
    from platform_core.devtools.engine_fixtures import ensure_migration_seeds
    from platform_core.tests import phase05_world as w5

    ensure_migration_seeds()
    f2.ensure_phase02_catalogue()
    f3.ensure_phase03_catalogue()
    f4.ensure_phase04_catalogue()
    f5.ensure_phase05_catalogue()
    return w5.people()


@pytest.mark.parametrize("flag", ["ESTIMATE", "RESTUDY"])
def test_items7_8_planning_never_makes_an_estimate_or_a_flagged_standard_firm(
    p5: dict[str, Who], flag: str
) -> None:
    """The PHASE_05 snapshot uses an estimate «تخمین» or a standard flagged for re-study, labelled with a
    warning, and the serial is never FIRM-eligible; the apply checks the standards again."""
    from platform_core.planning import apply as apply_mod
    from platform_core.planning.models import ConstraintViolation
    from platform_core.tests import phase05_world as w5
    from platform_core.tests.test_phase05_engine_services import _run, _scenario

    w = w5.world(
        p5, [w5.OpSpec("10", skills=("K",), basis="ESTIMATE" if flag == "ESTIMATE" else "MEASURED")], n=1
    )
    w5.add_line(w, "L1")
    w5.add_member(w, "A", "L1", skills=("K",))
    std = w.standards["10"]
    if flag == "RESTUDY":
        assert apply_mod._standards_firm({str(std.pk)}) is True  # measured, not flagged
        TimeStandard.objects.filter(pk=std.pk).update(
            revalidation_required=True,
            revalidation_reason="synthetic method change",
            revalidation_cause="METHOD",
        )
    r = _run(w, _scenario(w))
    assert r.state == "SUCCEEDED"
    code = "TIME_STANDARD_IS_ESTIMATE" if flag == "ESTIMATE" else "TIME_STANDARD_RESTUDY_REQUIRED"
    vio = {(v.code, v.severity, v.ref_id) for v in ConstraintViolation.objects.filter(run=r)}
    assert (code, "WARNING", str(std.pk)) in vio
    assert r.input_snapshot["serials"][0]["firm_ok"] is False
    assert apply_mod._standards_firm({str(std.pk)}) is False
