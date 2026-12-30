"""The operations of the contract that serve both kinds of inspection (08.4): of products (``inspections``)
and of a material lot (``lots``). The id tells which one; an id belongs to exactly one table.

Pieces are counted (integer), a lot is measured (decimal text in its own unit). So the contract has two fields
for a quantity, and the one of the other kind is refused by name. The permission is asked before the id is
looked at; everything else is the rule of the service that is called."""

from __future__ import annotations

from typing import Any, Final

from django.db.models import QuerySet

from platform_core.authz.policy import Caller, require_permission

from .. import inputs
from ..commands import PERMISSION, Outcome
from ..lot_models import QualityLotDefect, QualityLotInspection, QualityLotMeasurement
from ..product_models import (
    QualityInspection,
    QualityInspectionDefect,
    QualityMeasurement,
)
from ..refusals import R8, refuse
from . import inspections, lots, product_reads, returns

LOT: Final = "lot_inspection"
PRODUCT: Final = "inspection"


def _is_lot(caller: Caller, inspection_id: Any, operation: str) -> bool:
    require_permission(caller, PERMISSION[operation])
    return QualityLotInspection.objects.filter(pk=inputs.ident(inspection_id, "inspection_id")).exists()


def kind_of(caller: Caller, inspection_id: Any) -> str:
    """The kind of :data:`.reads.READS`; an unknown id is a product inspection that is not found."""
    require_permission(caller, product_reads.INSPECTION_READ)
    pk = inputs.ident(inspection_id, "inspection_id")
    return LOT if QualityLotInspection.objects.filter(pk=pk).exists() else PRODUCT


def measurements(caller: Caller, inspection_id: Any) -> QuerySet[Any]:
    lot = kind_of(caller, inspection_id) == LOT
    return (product_reads.lot_measurements if lot else product_reads.measurements)(caller, inspection_id)


def defects_found(caller: Caller, inspection_id: Any) -> QuerySet[Any]:
    lot = kind_of(caller, inspection_id) == LOT
    return (product_reads.lot_defects if lot else product_reads.defects_found)(caller, inspection_id)


# ------------------------------------------- what a command stored, for its answer; no permission of its own
def inspection(out: Outcome) -> QualityInspection | QualityLotInspection:
    lot = QualityLotInspection.objects.select_related("material_lot").filter(pk=out.id).first()
    return lot or QualityInspection.objects.get(pk=out.id)


def measurement(out: Outcome) -> QualityMeasurement | QualityLotMeasurement:
    pk = out.related["measurement_id"]
    of_lot = QualityLotMeasurement.objects.select_related("characteristic").filter(pk=pk).first()
    return of_lot or QualityMeasurement.objects.select_related("characteristic").get(pk=pk)


def defect(out: Outcome) -> QualityInspectionDefect | QualityLotDefect:
    of_lot = out.related.get("lot_defect_id")
    if of_lot is not None:
        return QualityLotDefect.objects.get(pk=of_lot)
    return QualityInspectionDefect.objects.get(pk=out.related["inspection_defect_id"])


# ------------------------------------------------------------------------------------------- commands
def _quantity(lot: bool, pieces: Any, measured: Any, field: str) -> Any:
    """The quantity in the form of this kind."""
    given, other = (measured, pieces) if lot else (pieces, measured)
    mine, wrong = (f"{field}_text", field) if lot else (field, f"{field}_text")
    if other is not None:
        what = "a lot has decimal text in its unit" if lot else "products are counted in whole pieces"
        refuse(R8.INVALID, field=wrong, detail=what)
    if given is None:
        refuse(R8.REQUIRED, field=mine)
    return given


def record_measurement(caller: Caller, inspection_id: Any, **values: Any) -> Outcome:
    lot = _is_lot(caller, inspection_id, "recordInspectionMeasurement")
    fn = lots.record_lot_measurement if lot else inspections.record_measurement
    return fn(caller, inspection_id, **values)


def record_defect(
    caller: Caller,
    inspection_id: Any,
    *,
    quantity: Any = None,
    quantity_text: Any = None,
    supersedes_inspection_defect_id: Any = None,
    **values: Any,
) -> Outcome:
    lot = _is_lot(caller, inspection_id, "recordInspectionDefect")
    values["quantity"] = _quantity(lot, quantity, quantity_text, "quantity")
    old = supersedes_inspection_defect_id
    if lot:
        return lots.record_lot_defect(caller, inspection_id, supersedes_lot_defect_id=old, **values)
    return inspections.record_defect(caller, inspection_id, supersedes_inspection_defect_id=old, **values)


def attach_evidence(caller: Caller, inspection_id: Any, **values: Any) -> Outcome:
    lot = _is_lot(caller, inspection_id, "attachInspectionEvidence")
    fn = lots.attach_lot_evidence if lot else inspections.attach_evidence
    return fn(caller, inspection_id, **values)


def submit_inspection(
    caller: Caller,
    inspection_id: Any,
    *,
    inspected_quantity: Any = None,
    inspected_quantity_text: Any = None,
    written_result: Any = None,
    **values: Any,
) -> Outcome:
    """``written_result``: only for a lot whose material has no approved standard (DEC-156, PROVISIONAL)."""
    lot = _is_lot(caller, inspection_id, "submitInspection")
    looked = _quantity(lot, inspected_quantity, inspected_quantity_text, "inspected_quantity")
    if lot:
        return lots.submit_lot_inspection(
            caller, inspection_id, inspected_quantity=looked, written_result=written_result, **values
        )
    if written_result is not None:
        refuse(R8.INVALID, field="written_result", detail="only for a lot without an approved standard")
    return inspections.submit_inspection(caller, inspection_id, inspected_quantity=looked, **values)


def cancel_inspection(caller: Caller, inspection_id: Any, **values: Any) -> Outcome:
    lot = _is_lot(caller, inspection_id, "cancelInspection")
    return (lots.cancel_lot_inspection if lot else inspections.cancel_inspection)(
        caller, inspection_id, **values
    )


def decide_return(caller: Caller, inspection_id: Any, **values: Any) -> Outcome:
    """``decideReturnDisposition``: its path names the inspection, the engine decides the return. A cancelled
    inspection is not decided: another inspection of the return may wait for its decision."""
    require_permission(caller, PERMISSION["decideReturnDisposition"])
    i = inputs.exists(QualityInspection, inputs.ident(inspection_id, "inspection_id"))
    if i.return_reinspection_id is None:
        refuse(R8.INVALID, field="inspection_id", detail="not the inspection of a return")
    if i.status == "CANCELLED":
        refuse(R8.INSPECTION_NOT_SUBMITTED, field="inspection_id")
    return returns.decide_return(caller, i.return_reinspection_id, **values)
