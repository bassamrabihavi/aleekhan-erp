"""06.6 (PHASE_08 thread): ``warehouse.reads.lot_quality_status`` - the public read other modules call
instead of reading ``MaterialLot`` / ``QualityHold`` directly. Synthetic data only."""

from __future__ import annotations

import uuid

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from platform_core.devtools import phase06_factories as f6
from platform_core.engine.errors import AccessDenied, AleekhanError, NotFound
from platform_core.warehouse import reads
from platform_core.warehouse.models import MaterialLot, QualityHold

from . import phase06_world as w
from .phase06_world import People

pytestmark = pytest.mark.django_db


@pytest.fixture
def p() -> People:
    w.catalogue()
    return w.people()


def test_lot_quality_status_reports_status_and_active_holds(p: People) -> None:
    mat, _u = w.stock_material()
    released = f6.lot(mat, p.who.user, quality="RELEASED")
    quarantined = f6.lot(mat, p.who.user, quality="QUARANTINE")
    QualityHold.objects.create(
        lot=quarantined, kind="INCOMING_QUARANTINE", reason="ورود ساختگی", applied_by=p.qa.user
    )
    held = f6.lot(mat, p.who.user, quality="RELEASED")
    MaterialLot.objects.filter(pk=held.pk).update(quality_status="ON_HOLD")
    QualityHold.objects.create(lot=held, kind="QUALITY_HOLD", reason="توقف ساختگی", applied_by=p.qa.user)

    # every role holding qa.material_hold.read may call it (QA, warehouse, supply, planning)
    for who in (p.qa, p.who, p.supo, p.po):
        r = reads.lot_quality_status(who.caller, material_lot_id=released.pk)
        assert (r.material_lot_id, r.quality_status, r.has_active_hold, r.active_hold_kinds) == (
            released.pk,
            "RELEASED",
            False,
            (),
        )
    q = reads.lot_quality_status(p.qa.caller, material_lot_id=str(quarantined.pk))
    assert (q.quality_status, q.has_active_hold, q.active_hold_kinds) == (
        "QUARANTINE",
        True,
        ("INCOMING_QUARANTINE",),
    )
    h = reads.lot_quality_status(p.qa.caller, material_lot_id=held.pk)
    assert (h.quality_status, h.has_active_hold, h.active_hold_kinds) == ("ON_HOLD", True, ("QUALITY_HOLD",))

    # read-only: no write statement is issued
    with CaptureQueriesContext(connection) as ctx:
        reads.lot_quality_status(p.qa.caller, material_lot_id=held.pk)
    assert all(q["sql"].lstrip().upper().startswith("SELECT") for q in ctx.captured_queries)


def test_lot_quality_status_needs_the_hold_read_permission_and_a_known_lot(p: People) -> None:
    mat, _u = w.stock_material()
    lt = f6.lot(mat, p.who.user, quality="RELEASED")
    with pytest.raises(AccessDenied):  # data_integration_officer has no qa.material_hold.read (matrix v6.0)
        reads.lot_quality_status(p.dio.caller, material_lot_id=lt.pk)
    with pytest.raises(AccessDenied):  # the permission is checked before the lot is looked up (no id oracle)
        reads.lot_quality_status(p.dio.caller, material_lot_id=uuid.uuid4())
    with pytest.raises(NotFound):
        reads.lot_quality_status(p.qa.caller, material_lot_id=uuid.uuid4())
    with pytest.raises(AleekhanError) as exc:
        reads.lot_quality_status(p.qa.caller, material_lot_id="not-a-uuid")
    assert exc.value.code.value == "VALIDATION_FAILED"
