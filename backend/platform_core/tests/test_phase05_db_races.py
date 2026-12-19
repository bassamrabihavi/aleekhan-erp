"""REV-0522 - retire vs committed allocation on PostgreSQL, two transactions on separate connections.

The 0047 allocation guards read the machine row ``FOR SHARE`` (``phase05_allocation_resource_check``), the
retire is an ``UPDATE`` of that row (row lock) whose trigger looks for future committed allocations. Under
READ COMMITTED the two therefore serialise in both orders, deterministically (no sleep race): the second
session is proven to wait for the first (``pg_blocking_pids``) before the first commits.

* retire first: the allocation insert waits, re-reads the committed RETIRED row and is refused;
* allocation first: the retire waits, then sees the committed allocation and is refused
  (``MACHINE_IN_COMMITTED_SCHEDULE``).

Raw ORM inserts (no engine) so the DB guards are proven on their own. Synthetic data only; committed rows are
removed by the transactional flush (``audit_cleanup``)."""

from __future__ import annotations

import queue
import threading
import time
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, connections, transaction

from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase03_factories as f3
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools import phase05_factories as f
from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.devtools.phase01_factories import user
from platform_core.maintenance.models import Machine
from platform_core.planning.models import CommittedAllocation, OperationInstance, ScheduleVersion


@pytest.fixture
def phase05_race(audit_cleanup: None) -> None:
    ensure_catalogue()
    f2.ensure_phase02_catalogue()
    f3.ensure_phase03_catalogue()
    f4.ensure_phase04_catalogue()
    f.ensure_phase05_catalogue()


pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase05_race")]

WAIT_S = 15.0


def _committed_version() -> tuple[ScheduleVersion, OperationInstance, Any]:
    creator, approver, committer = user(), user(), user()
    cal = f.approved_calendar_revision(creator, approver)
    lines, _sty = f.confirmed_lines(1)
    ln = lines[0]
    op = f.opc_operation(ln.style_revision, creator)
    v = f.schedule_version(f.approved_committable_run(creator, approver, cal), committer)
    inst = OperationInstance.objects.create(
        schedule_version=v, order_line=ln, serial_id=uuid.UUID(str(ln.serial_id)), opc_operation=op,
        quantity=Decimal(ln.quantity), uom_id=ln.uom_id, start_at=f.at(0), end_at=f.at(2),
    )  # fmt: skip
    return v, inst, creator


def _allocate(v: ScheduleVersion, inst: OperationInstance, machine_id: uuid.UUID) -> CommittedAllocation:
    return CommittedAllocation.objects.create(
        schedule_version=v, operation_instance=inst, resource_kind="MACHINE", resource_id=machine_id,
        start_at=f.at(0), end_at=f.at(2),
    )  # fmt: skip


def _retire(machine_id: uuid.UUID) -> int:
    return Machine.objects.filter(pk=machine_id).update(status="RETIRED")


def _second_session_waits_for_first(fn: Callable[[], Any], first: Callable[[], Any]) -> Any:
    """Run ``first`` in an open transaction of this connection, then ``fn`` on a second connection; prove the
    second session waits for this one, commit, and return what ``fn`` returned or raised."""
    pids: queue.Queue[int] = queue.Queue()
    outcome: list[Any] = [None]

    def worker() -> None:
        try:
            with connections["default"].cursor() as cur:
                cur.execute("SELECT pg_backend_pid()")
                pids.put(cur.fetchone()[0])
            outcome[0] = fn()
        except BaseException as exc:  # asserted by the test
            outcome[0] = exc
        finally:
            connections.close_all()

    t = threading.Thread(target=worker)
    with transaction.atomic():
        first()
        with connection.cursor() as cur:
            cur.execute("SELECT pg_backend_pid()")
            me = cur.fetchone()[0]
            t.start()
            other = pids.get(timeout=WAIT_S)
            deadline = time.monotonic() + WAIT_S
            blocked = False
            while time.monotonic() < deadline:
                cur.execute("SELECT %s = ANY(pg_blocking_pids(%s))", [me, other])
                if cur.fetchone()[0]:
                    blocked = True
                    break
                if not t.is_alive():
                    break
                time.sleep(0.05)
        assert blocked, f"the second session did not wait for the first (finished with {outcome[0]!r})"
    t.join(timeout=WAIT_S)
    assert not t.is_alive(), "the second session did not finish after the first committed"
    return outcome[0]


def test_retire_first_then_committed_allocation_waits_and_is_refused() -> None:
    v, inst, creator = _committed_version()
    mach = f.machine(creator)
    result = _second_session_waits_for_first(lambda: _allocate(v, inst, mach.pk), lambda: _retire(mach.pk))
    assert isinstance(result, IntegrityError), result
    assert "ck_planning_committed_allocation_resource_exists" in str(result)
    assert Machine.objects.get(pk=mach.pk).status == "RETIRED"
    assert not CommittedAllocation.objects.filter(resource_id=mach.pk).exists()


def test_committed_allocation_first_then_retire_waits_and_is_refused() -> None:
    v, inst, creator = _committed_version()
    mach = f.machine(creator)
    result = _second_session_waits_for_first(lambda: _retire(mach.pk), lambda: _allocate(v, inst, mach.pk))
    assert isinstance(result, IntegrityError), result
    assert "ck_maintenance_machine_retire_unused" in str(result)
    assert Machine.objects.get(pk=mach.pk).status == "IN_SERVICE"
    assert CommittedAllocation.objects.filter(resource_id=mach.pk).count() == 1
