"""REV-0537 - the line scope of an absence / downtime write is checked again on the LOCKED row.

A line supervisor (ORG_UNIT grant of line L1's unit) passes the early scope check of the member / machine on
L1; before the engine locks the row, a second session moves the member / machine to L2 (another unit) and
commits. The write must then be refused ``NotFound`` (404, outside every grant) and nothing is written -
the early read alone is never trusted. Deterministic interleaving: the early ``authorize_line`` call is
wrapped and the move runs on its own connection (own committed transaction) right after it.

Synthetic data only; committed rows are removed by the transactional flush (``audit_cleanup``)."""

from __future__ import annotations

import datetime as dt
import threading
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from django.db import connections
from django.utils import timezone

from platform_core.devtools import phase01_factories as f1
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools.engine_fixtures import person, with_role
from platform_core.engine.errors import NotFound
from platform_core.maintenance import register
from platform_core.maintenance.models import Downtime
from platform_core.workforce import roster
from platform_core.workforce.models import PlannedAbsence

from .test_phase05_engine_races import phase05_race as phase05_race  # pytest fixture

H8 = dt.timedelta(hours=8)
LEAVE = "PLANNED_LEAVE"

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase05_race")]


def _move_on_other_connection(table: str, row_id: uuid.UUID, line_id: uuid.UUID) -> None:
    """A concurrent session moves the row to another line and commits (raw SQL, own connection)."""
    err: list[BaseException] = []

    def worker() -> None:
        try:
            with connections["default"].cursor() as cur:
                cur.execute(
                    f"UPDATE {table} SET home_line_id = %s WHERE id = %s",  # noqa: S608 - fixed table names
                    [line_id, row_id],
                )
        except BaseException as exc:  # re-raised below
            err.append(exc)
        finally:
            connections.close_all()

    t = threading.Thread(target=worker)
    t.start()
    t.join(timeout=15)
    assert not t.is_alive() and not err, err


def _interleave(
    monkeypatch: pytest.MonkeyPatch, module: Any, table: str, row_id: uuid.UUID, to_line: uuid.UUID
) -> list[str]:
    """Wrap ``module.authorize_line``: after the first (early, pre-lock) check passes, move the row."""
    original: Callable[..., Any] = module.authorize_line
    calls: list[str] = []

    def wrapped(caller: Any, action: str, line_id: Any) -> Any:
        out = original(caller, action, line_id)  # raises when outside the grant
        calls.append(action)
        if len(calls) == 1:
            _move_on_other_connection(table, row_id, to_line)
        return out

    monkeypatch.setattr(module, "authorize_line", wrapped)
    return calls


def _lines() -> tuple[Any, Any, Any]:
    unit = f1.org_unit()
    l1 = f5.line(org_unit=unit)
    l2 = f5.line(org_unit=f1.org_unit())
    return unit, l1, l2


def test_absence_record_is_refused_when_the_member_moves_line_before_the_lock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unit, l1, l2 = _lines()
    _u, lsup = with_role("line_supervisor", scope_kind="ORG_UNIT", scope_unit=unit)
    m = f5.member(home_line=l1)
    calls = _interleave(monkeypatch, roster, "workforce_member", m.pk, l2.pk)
    start = timezone.now().replace(microsecond=0) + dt.timedelta(days=3)
    with pytest.raises(NotFound):
        roster.record_absence(lsup, m.pk, start_at=start, end_at=start + H8, kind=LEAVE)
    assert len(calls) == 1  # the early check passed; the locked-row check refused
    assert not PlannedAbsence.objects.filter(member_id=m.pk).exists()


def test_absence_cancel_is_refused_when_the_member_moves_line_before_the_lock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unit, l1, l2 = _lines()
    _u, lsup = with_role("line_supervisor", scope_kind="ORG_UNIT", scope_unit=unit)
    m = f5.member(home_line=l1)
    start = timezone.now().replace(microsecond=0) + dt.timedelta(days=3)
    a = roster.record_absence(lsup, m.pk, start_at=start, end_at=start + H8, kind=LEAVE)
    calls = _interleave(monkeypatch, roster, "workforce_member", m.pk, l2.pk)
    with pytest.raises(NotFound):
        roster.cancel_absence(lsup, a.pk, expected_version=a.row_version)
    assert len(calls) == 1
    a.refresh_from_db()
    assert a.status == "RECORDED"


def test_downtime_record_is_refused_when_the_machine_moves_line_before_the_lock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unit, l1, l2 = _lines()
    _u, lsup = with_role("line_supervisor", scope_kind="ORG_UNIT", scope_unit=unit)
    mc = f5.machine(person(), home_line=l1)
    calls = _interleave(monkeypatch, register, "maintenance_machine", mc.pk, l2.pk)
    with pytest.raises(NotFound):
        register.record_downtime(
            lsup,
            machine_id=str(mc.pk),
            kind="BREAKDOWN",
            reason_text="خرابی ساختگی",
            start_at=timezone.now().replace(microsecond=0) - dt.timedelta(hours=1),
        )
    assert len(calls) == 1
    assert not Downtime.objects.filter(machine_id=mc.pk).exists()


def test_without_a_move_the_same_supervisor_records_both() -> None:
    """Control: the guard does not refuse an unchanged line (two checks, both pass)."""
    unit, l1, _l2 = _lines()
    _u, lsup = with_role("line_supervisor", scope_kind="ORG_UNIT", scope_unit=unit)
    m = f5.member(home_line=l1)
    mc = f5.machine(person(), home_line=l1)
    start = timezone.now().replace(microsecond=0) + dt.timedelta(days=3)
    a = roster.record_absence(lsup, m.pk, start_at=start, end_at=start + H8, kind=LEAVE)
    d = register.record_downtime(
        lsup,
        machine_id=str(mc.pk),
        kind="BREAKDOWN",
        reason_text="خرابی ساختگی",
        start_at=timezone.now().replace(microsecond=0) - dt.timedelta(hours=1),
    )
    assert a.status == "RECORDED" and d.status == "OPEN"
