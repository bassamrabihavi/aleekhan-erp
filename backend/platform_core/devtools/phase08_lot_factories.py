"""Synthetic builders of the inspection of a material lot (PHASE_08 / 08.3c, DEC-151; WORK-AHEAD). Every value
is SYNTHETIC: no real criterion, limit, quantity or material.

:func:`cleared` is what tests of other phases need before they release a lot that lies in quarantine: an
inspection by a person who does nothing else, decided by another one. The rows are written directly,
the triggers of 0807 judge them."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db.models import Max
from django.db.models.functions import Now

from platform_core.identity.models import User
from platform_core.material.models import MaterialItem
from platform_core.quality.lot_models import QualityLotInspection, QualityLotMeasurement
from platform_core.quality.models import QualitySpecCharacteristic, QualitySpecRevision
from platform_core.warehouse.models import MaterialLot, QualityHold

from . import phase06_factories as f6
from . import phase08_factories as f8
from .phase01_factories import user


def hold(lt: MaterialLot, by: User | None = None, kind: str = "INCOMING_QUARANTINE") -> QualityHold:
    by = by or user()
    return QualityHold.objects.create(lot=lt, kind=kind, reason=f8.NOTE, applied_by=by, created_by=by)


def quarantined(qty: str = "10", **over: Any) -> tuple[MaterialLot, QualityHold]:
    """A received lot as PHASE_06 leaves it: QUARANTINE with its incoming hold."""
    lt, _where, _entry = f6.received_lot(qty, quality="QUARANTINE", **over)
    return lt, hold(lt)


def material_standard(material: MaterialItem) -> QualitySpecRevision:
    """The one approved standard of the material: one visual characteristic, made once."""
    of = {"spec__material": material, "spec__subject": "MATERIAL", "status": "APPROVED"}
    found = QualitySpecRevision.objects.filter(**of).first()
    if found is not None:
        return found
    rev = f8.spec_revision(f8.spec(subject="MATERIAL", material=material))
    f8.characteristic(rev)
    f8.approve_revision(f8.submit(rev))
    return rev


def draft(lt: MaterialLot, by: User | None = None, *, standard: bool = True, **over: Any) -> Any:
    last = QualityLotInspection.objects.filter(material_lot=lt).aggregate(n=Max("sequence_no"))["n"]
    data: dict[str, Any] = {
        "inspection_no": f"SYN-QM-{f8._n()}",
        "material_lot": lt,
        "sequence_no": (last or 0) + 1,
        "spec_revision": material_standard(lt.material) if standard else None,
        "created_by": by or user(),
    }
    data.update(over)
    return QualityLotInspection.objects.create(**data)


def measure(i: QualityLotInspection, *, result: str = "CONFORMING", **over: Any) -> None:
    for ch in QualitySpecCharacteristic.objects.filter(spec_revision_id=i.spec_revision_id):
        data: dict[str, Any] = {
            "inspection": i,
            "characteristic": ch,
            "sample_no": 1,
            "visual_result": result,
            "instrument_calibration": "NOT_REQUIRED",
            "judgement": "WITHIN" if result == "CONFORMING" else "OUTSIDE",
            "recorded_by": i.created_by,
        }
        data.update(over)
        QualityLotMeasurement.objects.create(**data)


def submit(i: QualityLotInspection, qty: str = "1") -> Any:
    by = i.created_by
    assert by is not None
    QualityLotInspection.objects.filter(pk=i.pk).update(inspected_quantity=Decimal(qty), updated_by=by)
    written = {} if i.spec_revision_id else {"written_result": f8.NOTE}  # DEC-156 (PROVISIONAL)
    return f8.step(i, by, "SUBMITTED", inspected_by=by, submitted_at=Now(), **written)


def inspected(lt: MaterialLot, by: User | None = None, **over: Any) -> Any:
    """Submitted and conforming, for the ACTIVE holds of the lot; it still waits for its decision. ``qty``:
    a very small part, so that it fits every lot."""
    i = draft(lt, by, **over)
    measure(i)
    return submit(i, "0.000001")


def cleared(lt: MaterialLot) -> Any:
    """Inspected and decided for its release, so that the hold page may lift the oldest ACTIVE hold of the lot
    in the same transaction. The page itself decides on no inspection (REV-1350)."""
    h = QualityHold.objects.filter(lot=lt, status="ACTIVE").order_by("created_at", "pk").first()
    assert h is not None
    return decide(inspected(lt), h, user())


def decide(
    i: QualityLotInspection, h: QualityHold, by: User, disposition: str = "RELEASE", **over: Any
) -> Any:
    return f8.step(
        i,
        by,
        "DECIDED",
        disposition=disposition,
        quality_hold=h,
        decision_note=f8.NOTE,
        decided_by=by,
        decided_at=Now(),
        **over,
    )


def case(lt: MaterialLot, **over: Any) -> Any:
    """An open case (NCR) of the lot."""
    return f8.ncr(subject_kind="MATERIAL_LOT", material_lot=lt, **over)


def lift(h: QualityHold, by: User, status: str = "RELEASED") -> Any:
    return f8.step(h, by, status, released_by=by, released_at=Now(), release_note=f8.NOTE)


def lot_status(lt: MaterialLot, by: User, status: str = "RELEASED") -> None:
    MaterialLot.objects.filter(pk=lt.pk).update(quality_status=status, updated_by=by)
    lt.refresh_from_db()


def seed_lot_inspection() -> dict[str, Any]:
    """The whole path once: received, inspected, decided by another person, released (also as the app role,
    ``ops/db/roles_check.sh``)."""
    lt, h = quarantined()
    by = user()
    i = inspected(lt)
    decide(i, h, by)
    lift(h, by)
    lot_status(lt, by)
    return {"inspection": i.status, "hold": h.status, "lot": lt.quality_status}
