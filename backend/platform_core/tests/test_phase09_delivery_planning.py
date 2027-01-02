"""PHASE_09 / 09.6: what planning does with goods that have left, through the real path: a committed plan, a
real departure, a new run and its apply (REV-1942). SYNTHETIC values only («محیط آزمایشی — داده ساختگی»)."""

from __future__ import annotations

import datetime as dt
import itertools
import uuid
from typing import Any, cast

import pytest
from django.db import connection

from platform_core.commercial.models import CustomerOrder, CustomerOrderLine
from platform_core.devtools import phase02_engine as e
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase03_factories as f3
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.engine_fixtures import ensure_migration_seeds
from platform_core.devtools.phase01_factories import user
from platform_core.engine.context import db_now
from platform_core.engine.errors import AleekhanError
from platform_core.engineering.models import TechnicalPackage
from platform_core.engineering.opc_models import OpcOperation, OpcRevision
from platform_core.engineering.time_models import TimeStandard
from platform_core.planning import apply as apply_mod
from platform_core.planning import fasttrack, read_models, runs, scenarios, snapshot
from platform_core.planning.models import (
    Commitment,
    CommittedAllocation,
    ConstraintViolation,
    OperationInstance,
    ResourceAllocation,
    ScheduleVersion,
)
from platform_core.product_identity.models import Serial
from platform_core.resources.models import LineProductType

from . import phase05_world as w5
from .phase09_delivery_world import Depot, depot, ordered, second_goods, with_package
from .test_phase05_engine_services import _approve, _run

pytestmark = pytest.mark.django_db
CUT, GATE, PACK = "000", "001", "002"  # the route of phase08_product_factories.Goods


class Mill:
    """Two serials of one order, 10 pieces each, three operations of 60 minutes; all goods wait in the store.
    The plan is committed and the first operation of each serial is frozen."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.p = w5.people()
        self.first, self.second = ordered(2)
        self.depot: Depot = depot(ordered=with_package(self.first))
        self.rec2, self.loc2 = second_goods(self.depot, self.second)
        self.docs = {ln.pk: self.depot.document(ln, 10) for ln in (self.first, self.second)}
        policy = w5.approved_policy(user(), user())
        for ln in (self.first, self.second):
            assert ln.serial is not None
            rev = OpcRevision.objects.get(style_revision=ln.serial.style_revision_id)
            f4.decide(OpcRevision, rev, user(), user())
            for op in OpcOperation.objects.filter(opc_revision=rev):
                spec = w5.OpSpec(op.seq_label)
                w5._published(op, ln.serial.style_revision, spec, (user(), user(), user()), policy)
        w = w5.World(
            self.p,
            self.first.style,
            cast(Any, None),
            [self.first, self.second],
            [],
            cast(Any, None),
            cast(Any, None),
            {},
            {},
        )
        line = w5.add_line(w, "L1")
        LineProductType.objects.create(
            line=line, product_class_id=self.second.style.product.product_type_id, created_by=user()
        )
        for name in ("A", "B"):
            w5.add_member(w, name, "L1")
        self.world = w
        self.v1 = self.applied(self.run())
        starts = {
            no: list(
                self.instances(self.v1).filter(opc_operation__seq_label=no).values_list("start_at", flat=True)
            )
            for no in (CUT, GATE)
        }
        assert len(starts[CUT]) == 2 and max(starts[CUT]) < min(starts[GATE])
        minutes = int((max(starts[CUT]) - db_now()).total_seconds() // 60) + 5
        monkeypatch.setitem(snapshot.TECHNICAL_DEFAULT_RULE_SET, "freeze_minutes", minutes)

    def run(self, *scope: CustomerOrderLine, days_later: int = 0, kind: str = "COMMIT_CANDIDATE") -> Any:
        return self.solved(self.scenario(*scope, days_later=days_later, kind=kind))

    def scenario(self, *scope: CustomerOrderLine, days_later: int = 0, kind: str = "COMMIT_CANDIDATE") -> Any:
        who, h0 = self.p["plm"].caller, w5.H0 + dt.timedelta(days=days_later)
        sc = scenarios.create_scenario(
            who, code=f"SYN-SC-{uuid.uuid4().hex[:8].upper()}", title_fa="سناریوی ساختگی",
            kind=kind, horizon_from=h0, horizon_to=h0 + dt.timedelta(days=3),
        )  # fmt: skip
        if scope:
            ids = [ln.pk for ln in scope]
            sc = scenarios.set_scenario_scope(who, sc.pk, expected_version=sc.row_version, order_line_ids=ids)
        return sc

    def solved(self, sc: Any) -> Any:
        r = _run(self.world, sc)
        assert (r.state, r.solver_status) == ("SUCCEEDED", "OPTIMAL"), (r.error_code, r.input_snapshot)
        return r

    def applied(self, r: Any) -> ScheduleVersion:
        r = _approve(self.world, r)
        return apply_mod.apply_scenario_run(self.p["po"].caller, r.pk, expected_version=r.row_version)

    @staticmethod
    def instances(v: ScheduleVersion, ln: CustomerOrderLine | None = None) -> Any:
        rows = OperationInstance.objects.filter(schedule_version=v)
        return rows if ln is None else rows.filter(order_line=ln)

    def leave(self, ln: CustomerOrderLine, qty: int) -> None:
        w, goods = self.depot, (self.depot.rec, self.depot.a)
        if ln.pk == self.second.pk:
            goods = (self.rec2, self.loc2)
        w.depart(w.pick(w.plan(qty, self.docs[ln.pk], ln), (*goods, qty)))

    # --- what Engineering changes after the plan
    @staticmethod
    def withdraw_standard(ln: CustomerOrderLine, op: str) -> None:
        assert ln.serial is not None
        rows = TimeStandard.objects.filter(
            style_revision=ln.serial.style_revision_id, opc_operation__seq_label=op, status="PUBLISHED"
        )
        assert rows.update(status="SUPERSEDED") == 1

    @staticmethod
    def _past_the_package_guard(pkg: TechnicalPackage, **values: Any) -> None:
        """TEST-ONLY, like ``phase06_factories.released_package``: no release exists yet (DEC-063)."""
        with connection.cursor() as cur:
            cur.execute("SET session_replication_role = replica")
            try:
                TechnicalPackage.objects.filter(pk=pkg.pk).update(**values)
            finally:
                cur.execute("SET session_replication_role = DEFAULT")

    def withdraw_package(self, ln: CustomerOrderLine) -> TechnicalPackage:
        assert ln.serial is not None
        pkg = TechnicalPackage.objects.get(style_revision=ln.serial.style_revision_id, status="RELEASED")
        self._past_the_package_guard(pkg, status="SUPERSEDED")
        return pkg

    def new_route(
        self, ln: CustomerOrderLine, *names: str, persons: int = 1, per_piece: str = "6", wait: str = ""
    ) -> None:
        """A newer package with a route of these operations only, each timed by a standard. ``wait``: the name
        of one that only waits (30 minutes)."""
        old, maker, policy = self.withdraw_package(ln), user(), w5.approved_policy(user(), user())
        before = old.released_opc_revision
        assert before is not None and ln.serial is not None
        sr = ln.serial.style_revision
        OpcRevision.objects.filter(pk=before.pk).update(status="SUPERSEDED")
        rev = f4.opc_revision(sr, maker, revision_no=2, parent_revision=before, change_reason="synthetic")
        ops = [
            f4.operation(rev, n, "WAIT")
            if n == wait
            else f4.operation(rev, n, min_persons=persons, max_persons=persons)
            for n in names
        ]
        for a, b in itertools.pairwise(ops):
            f4.edge(a, b)
        f4.decide(OpcRevision, rev, maker, user())
        for op in ops:
            spec = w5.OpSpec(op.seq_label, person_min=per_piece)
            if op.seq_label == wait:
                spec = w5.OpSpec(op.seq_label, kind="WAIT", person_min=None, wait_min="30")
            w5._published(op, sr, spec, (user(), user(), user()), policy)
        new = TechnicalPackage.objects.create(
            package_no=f"SYN-PK-{uuid.uuid4().hex[:8]}", style_revision=sr, revision_no=2, created_by=maker
        )
        self._past_the_package_guard(
            new, status="RELEASED", submitted_at=old.submitted_at, decided_by=old.decided_by,
            decided_at=old.decided_at, released_by=old.released_by, released_at=old.released_at,
            released_bom_revision=old.released_bom_revision, released_opc_revision=rev,
        )  # fmt: skip

    def carried(self, v: ScheduleVersion, *lines: CustomerOrderLine) -> list[tuple[Any, ...]]:
        """Everything a version says about the cutting that was frozen in the first one."""
        ops = [
            i.opc_operation_id
            for ln in lines
            for i in self.instances(self.v1, ln).filter(opc_operation__seq_label=CUT)
        ]
        rows = CommittedAllocation.objects.filter(
            operation_instance__schedule_version=v, operation_instance__opc_operation__in=ops
        ).values_list(
            "operation_instance__serial", "operation_instance__opc_operation", "operation_instance__quantity",
            "operation_instance__time_standard", "operation_instance__line", "operation_instance__start_at",
            "operation_instance__end_at", "resource_kind", "resource_id", "slot_no", "person_min",
            "machine_min",
        )  # fmt: skip
        found = sorted(rows, key=str)
        assert len(found) == len(lines)
        return found

    @staticmethod
    def nobody_is_at_two_places(v: ScheduleVersion) -> None:
        rows = CommittedAllocation.objects.filter(schedule_version=v).order_by("resource_id", "start_at")
        for a, b in itertools.pairwise(rows):
            assert a.resource_id != b.resource_id or a.end_at <= b.start_at

    @staticmethod
    def problems(r: Any, *refs: Any) -> set[str]:
        ids = {str(x) for x in refs}
        return {v["code"] for v in r.input_snapshot["violations"] if v["ref_id"] in ids}

    # --- what a run and a version say about one serial
    @staticmethod
    def input_of(r: Any, ln: CustomerOrderLine) -> tuple[str, dict[str, tuple[str | None, str, bool]]]:
        """Owed quantity, and per operation: its quantity, its person minutes, frozen."""
        sid, snap = str(ln.serial_id), r.input_snapshot
        (s,) = [x for x in snap["serials"] if x["serial_id"] == sid]
        names = {str(o.pk): o.seq_label for o in OpcOperation.objects.all()}
        ops = {
            names[o["opc_operation_id"]]: (o.get("quantity"), o["person_minutes"], o["fixed"] is not None)
            for o in snap["operations"]
            if o["serial_id"] == sid
        }
        return s["quantity"], ops

    def planned(self, v: ScheduleVersion, ln: CustomerOrderLine) -> dict[str, tuple[int, int]]:
        """Operation -> (quantity, minutes) in the committed version."""
        return {
            i.opc_operation.seq_label: (int(i.quantity), int((i.end_at - i.start_at).total_seconds() // 60))
            for i in self.instances(v, ln).select_related("opc_operation")
        }

    @staticmethod
    def committed(ln: CustomerOrderLine) -> list[int]:
        """The versions of the plan in which the serial has a current commitment."""
        rows = Commitment.objects.filter(order_line=ln).exclude(status="SUPERSEDED")
        return list(rows.values_list("schedule_version__version_no", flat=True))


@pytest.fixture
def mill(monkeypatch: pytest.MonkeyPatch) -> Mill:
    ensure_migration_seeds()
    f2.ensure_phase02_catalogue()
    f3.ensure_phase03_catalogue()
    f4.ensure_phase04_catalogue()
    f5.ensure_phase05_catalogue()
    return Mill(monkeypatch)


WHOLE = {CUT: (10, 60), GATE: (10, 60), PACK: (10, 60)}
FROZEN = ("10", "60", True)


def test_planning_makes_only_what_is_still_owed(mill: Mill) -> None:
    """One serial has left altogether, 3 of 10 of the other. Before: 60 minutes each, for all pieces again,
    and a new commitment for goods that the customer has."""
    m, v1 = mill, mill.v1
    assert m.planned(v1, m.first) == m.planned(v1, m.second) == WHOLE
    assert m.committed(m.first) == m.committed(m.second) == [v1.version_no]
    before = list(
        m.instances(v1).filter(opc_operation__seq_label=CUT).values_list("serial", "start_at", "end_at")
    )
    m.leave(m.first, 10)
    m.leave(m.second, 3)
    assert Serial.objects.get(pk=str(m.first.serial_id)).status == "CLOSED"

    r = m.run()
    assert m.input_of(r, m.first) == ("0", {CUT: FROZEN})
    assert m.input_of(r, m.second) == (
        "7",
        {CUT: FROZEN, GATE: ("7", "42", False), PACK: ("7", "42", False)},
    )
    assert not [v for v in r.input_snapshot["violations"] if v["ref_id"] == str(m.first.serial_id)]
    v2 = m.applied(r)
    assert m.planned(v2, m.first) == {CUT: (10, 60)}
    assert m.planned(v2, m.second) == {CUT: (10, 60), GATE: (7, 42), PACK: (7, 42)}
    assert m.committed(m.first) == [] and m.committed(m.second) == [v2.version_no]
    after = m.instances(v2).filter(opc_operation__seq_label=CUT)
    assert sorted(after.values_list("serial", "start_at", "end_at")) == sorted(before)  # frozen: not moved
    assert set(after.values_list("frozen", flat=True)) == {True}
    minutes = CommittedAllocation.objects.filter(operation_instance__in=after)
    assert [int(x) for x in minutes.values_list("person_min", flat=True)] == [60, 60]

    # the rest leaves: the next plan keeps the frozen work and nothing else
    m.leave(m.second, 7)
    v3 = m.applied(m.run())
    assert m.planned(v3, m.first) == m.planned(v3, m.second) == {CUT: (10, 60)}
    assert m.committed(m.first) == m.committed(m.second) == []


def test_a_serial_outside_the_scope_of_the_scenario_is_planned_for_its_rest(mill: Mill) -> None:
    m = mill
    m.leave(m.first, 3)
    r = m.run(m.second)
    owed = {CUT: FROZEN, GATE: ("7", "42", False), PACK: ("7", "42", False)}
    assert m.input_of(r, m.first) == ("7", owed)
    assert m.input_of(r, m.second)[0] == "10"
    v2 = m.applied(r)
    assert m.planned(v2, m.first) == {CUT: (10, 60), GATE: (7, 42), PACK: (7, 42)}
    assert m.committed(m.first) == m.committed(m.second) == [v2.version_no]


def test_a_run_of_the_old_snapshot_version_is_not_applied(
    mill: Mill, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A run from before REV-1942 that is still queued is solved as before; it is refused cleanly at the
    apply, and a new run goes through."""
    m = mill
    add = snapshot.build_snapshot

    def old(*args: Any, **kw: Any) -> Any:
        snap = add(*args, **kw)
        for o in snap["operations"]:
            del o["quantity"]
        return {**snap, "snapshot_version": 1}

    with monkeypatch.context() as mp:
        mp.setattr(runs, "build_snapshot", old)
        r = m.run()
    assert r.input_snapshot["snapshot_version"] == 1
    with pytest.raises(AleekhanError) as exc:
        m.applied(r)
    assert [x.code for x in exc.value.errors] == ["INPUT_SNAPSHOT_STALE"]
    assert not ScheduleVersion.objects.filter(source_run=r).exists()
    assert m.committed(m.first) == m.committed(m.second) == [m.v1.version_no]
    assert m.applied(m.run()).version_no == m.v1.version_no + 1


def test_a_held_order_owes_its_rest_too(mill: Mill) -> None:
    """No demand while it is held; its frozen operation brings it in, as before, but with 7 pieces."""
    m = mill
    m.leave(m.first, 3)
    e.applied(e.people(), CustomerOrder.objects.get(pk=m.first.order_id), "HOLD")
    r = m.run()
    assert m.input_of(r, m.first)[0] == "7" and m.input_of(r, m.second)[0] == "10"


# ============================================================ frozen work that could not be planned again
def _open_operations(m: Mill, v: ScheduleVersion, ln: CustomerOrderLine) -> list[OperationInstance]:
    done = {row[1] for row in m.carried(v, ln)}
    return [i for i in m.instances(v, ln).order_by("start_at") if i.opc_operation_id not in done]


@pytest.mark.parametrize("cause", ["standard", "route"])
def test_frozen_work_is_carried_over_as_it_was_committed(mill: Mill, cause: str) -> None:
    """REV-1948. One serial is delivered, the other one is still in work; then the standard of the cutting is
    withdrawn, or a newer route without that cutting is released. Before: the cutting was not in the run any
    more and the whole plan was refused (FROZEN_OPERATION_MOVED)."""
    m = mill
    m.leave(m.first, 10)
    m.leave(m.second, 3)
    for ln in (m.first, m.second):
        if cause == "standard":
            m.withdraw_standard(ln, CUT)
        else:
            m.new_route(ln, "N1", "N2")
    r = m.run()
    assert not m.problems(r, m.first.serial_id, m.second.serial_id)
    assert "NO_APPROVED_STANDARD" not in {v["code"] for v in r.input_snapshot["violations"]}
    firm = {s["serial_id"]: s["firm_ok"] for s in r.input_snapshot["serials"]}
    assert set(firm.values()) == {cause == "route"}  # DEC-085 (a): never FIRM on a withdrawn standard
    v2 = m.applied(r)
    assert m.carried(v2, m.first, m.second) == m.carried(m.v1, m.first, m.second)
    m.nobody_is_at_two_places(v2)
    assert m.planned(v2, m.first) == {CUT: (10, 60)} and m.committed(m.first) == []
    rest = _open_operations(m, v2, m.second)
    assert [(i.opc_operation.seq_label, int(i.quantity)) for i in rest] == [
        (n, 7) for n in ((GATE, PACK) if cause == "standard" else ("N1", "N2"))
    ]
    assert m.carried(v2, m.second)[0][6] <= rest[0].start_at and rest[0].end_at <= rest[1].start_at
    assert m.committed(m.second) == [v2.version_no]
    # and it goes on like this in the version after it
    v3 = m.applied(m.run())
    assert m.carried(v3, m.first, m.second) == m.carried(m.v1, m.first, m.second)


@pytest.mark.parametrize("cause", ["standard", "package", "people"])
def test_open_work_that_cannot_be_planned_keeps_its_refusal(mill: Mill, cause: str) -> None:
    """The serial in work says why its rest is not planned and gets no commitment; its frozen cutting stays,
    and everybody else is planned."""
    m = mill
    if cause == "standard":
        m.withdraw_standard(m.second, GATE)
        code = "NO_APPROVED_STANDARD"
    elif cause == "package":
        m.withdraw_package(m.second)
        code = "OPC_NOT_RELEASED"
    else:
        m.new_route(m.second, "N1", persons=3)  # two people work on the line
        code = "SKILL_NOT_AVAILABLE"
    assert m.second.serial is not None
    ops = OpcOperation.objects.filter(opc_revision__style_revision=m.second.serial.style_revision_id)
    r = m.run()
    assert code in m.problems(r, m.second.serial_id, *ops.values_list("pk", flat=True))
    assert m.input_of(r, m.second) == ("10", {CUT: FROZEN})
    (row,) = [x for x in apply_mod.run_commitment_impact(r) if x["serial_id"] == str(m.second.serial_id)]
    assert row["unscheduled"] is True  # the end of the cutting is no date for the goods
    (row,) = [
        x for x in read_models.run_impact(r)["commitments"] if x["serial_id"] == str(m.second.serial_id)
    ]
    assert row["scenario_date"] is None
    v2 = m.applied(r)
    assert m.carried(v2, m.first, m.second) == m.carried(m.v1, m.first, m.second)
    m.nobody_is_at_two_places(v2)
    assert m.planned(v2, m.second) == {CUT: (10, 60)} and m.planned(v2, m.first) == WHOLE
    assert m.committed(m.second) == [] and m.committed(m.first) == [v2.version_no]


def test_a_scenario_does_not_drop_the_commitment_of_a_serial_outside_it_in_silence(mill: Mill) -> None:
    """REV-0532 holds for a serial that is there only with its frozen work; in the scenario it may go."""
    m = mill
    m.withdraw_standard(m.second, GATE)
    with pytest.raises(AleekhanError) as exc:
        m.applied(m.run(m.first))
    assert [x.code for x in exc.value.errors] == ["APPLY_SCOPE_INCOMPLETE"]
    assert m.committed(m.second) == [m.v1.version_no]
    v2 = m.applied(m.run(m.first, m.second))
    assert m.committed(m.second) == [] and m.committed(m.first) == [v2.version_no]


def test_frozen_work_stays_in_the_plan_when_it_is_long_past(mill: Mill) -> None:
    """REV-1949: nothing takes it out. A horizon a month later is planned all the same."""
    m = mill
    m.leave(m.first, 10)
    v2 = m.applied(m.run(days_later=30))
    assert m.carried(v2, m.first, m.second) == m.carried(m.v1, m.first, m.second)
    rest = _open_operations(m, v2, m.second)
    assert len(rest) == 2 and rest[0].start_at >= w5.H0 + dt.timedelta(days=30)


# ============================================================ work in progress that does not fit the horizon
def _too_long(m: Mill) -> None:
    """The rest of the second serial needs 2,000 minutes in one go, longer than any shift."""
    m.new_route(m.second, "N0", "N1", per_piece="200", wait="N0")


def _says_it_does_not_fit(r: Any, ln: CustomerOrderLine) -> bool:
    return ConstraintViolation.objects.filter(
        run=r, code="CAPACITY_INSUFFICIENT", severity="HARD", ref_kind="serial", ref_id=str(ln.serial_id)
    ).exists()


def test_open_work_that_does_not_fit_is_left_out_and_the_others_are_planned(mill: Mill) -> None:
    """REV-1952. Before: INFEASIBLE for everybody, because the cutting of the second serial is fixed."""
    m = mill
    _too_long(m)
    r = m.run()
    assert _says_it_does_not_fit(r, m.second) and not _says_it_does_not_fit(r, m.first)
    sid = str(m.second.serial_id)
    (row,) = [x for x in apply_mod.run_commitment_impact(r) if x["serial_id"] == sid]
    assert (row["unscheduled"], row["planned_date"]) == (True, None)
    (row,) = [x for x in read_models.run_impact(r)["commitments"] if x["serial_id"] == sid]
    assert row["scenario_date"] is None
    v2 = m.applied(r)
    # nothing of the rest, not even the waiting before it
    assert m.planned(v2, m.second) == {CUT: (10, 60)} and m.planned(v2, m.first) == WHOLE
    assert m.carried(v2, m.first, m.second) == m.carried(m.v1, m.first, m.second)
    m.nobody_is_at_two_places(v2)
    assert m.committed(m.second) == [] and m.committed(m.first) == [v2.version_no]
    # the same question again: the same input and the same answer
    again, third = m.run(), m.run()
    assert _says_it_does_not_fit(again, m.second)
    plans = [
        sorted(
            ResourceAllocation.objects.filter(run=x).values_list(
                "serial", "opc_operation", "resource_id", "start_at"
            ),
            key=str,
        )
        for x in (again, third)
    ]
    assert plans[0] == plans[1] and len(plans[0]) == 4


def test_a_serial_that_does_not_fit_keeps_its_commitment_outside_the_scenario(mill: Mill) -> None:
    """REV-0532, as for a serial whose open work cannot be planned at all."""
    m = mill
    _too_long(m)
    with pytest.raises(AleekhanError) as exc:
        m.applied(m.run(m.first))
    assert [x.code for x in exc.value.errors] == ["APPLY_SCOPE_INCOMPLETE"]
    assert m.committed(m.second) == [m.v1.version_no]
    v2 = m.applied(m.run(m.first, m.second))
    assert m.committed(m.second) == [] and m.committed(m.first) == [v2.version_no]


def test_transfers_and_fast_track_count_a_serial_that_does_not_fit(mill: Mill) -> None:
    """The simulation runs; the serial counts as not scheduled, its fixed cutting as work of the line."""
    m = mill
    _too_long(m)
    assert m.second.serial_id is not None
    ft = fasttrack.request_fasttrack(m.p["po"].caller, m.second.serial_id, reason="synthetic")
    other = w5.add_line(m.world, "L2")
    sc = m.scenario(kind="WHAT_IF")
    tr = scenarios.propose_resource_transfer(
        m.p["plm"].caller, sc.pk, from_line_id=m.world.lines["L1"].pk, to_line_id=other.pk,
        member_ids=[m.world.members["B"].pk], start_at=w5.H0 + dt.timedelta(days=1),
        end_at=w5.H0 + dt.timedelta(days=3), reason="synthetic transfer",
    )  # fmt: skip
    r = m.solved(sc)
    assert _says_it_does_not_fit(r, m.second)
    tr.refresh_from_db()
    assert tr.net_effect is not None and tr.net_effect["unscheduled_serials_total"] == 1
    ft = fasttrack.record_fasttrack_impact(
        m.p["po"].caller, ft.pk, run_id=r.pk, expected_version=ft.row_version
    )
    rows = fasttrack.fasttrack_impact(m.p["po"].caller, ft.pk)["commitments"]
    assert {x["serial_id"]: x["unscheduled"] for x in rows} == {
        str(m.first.serial_id): False,
        str(m.second.serial_id): True,
    }
