"""Production sheet (PRD.Form) + cut list (listGH) issue (PHASE_04 / 04.3; C-106, C-134, INV-04-15).

Decision applied: DEC-079 (a) APPROVED (employer 2026-12-17): the sheet is a generated,
read-only snapshot. Planning (``engineering.production_sheet.issue``) issues it for one serial, only when the
serial's style revision has a RELEASED technical package; the BOM / OPC revisions are exactly the ones that
release pinned (REV-0431, migration 0044 - a newer approved revision needs a new release first;
``PACKAGE_NOT_RELEASED`` without a pin; the DB guard 0040/0044 holds the same rule). Nothing on a sheet is
edited:

* header from the serial's **latest** snapshot (order, line, product code, quantity, unit, due date);
* material rows from the pinned BOM of the released package (one per line, numbered label «خرجکار ۲» derived,
  never stored);
* cut rows from the PART nodes (pattern, die, skiving, print, cut quantity per unit, mirror, crop, mix);
* aggregate = the BOM-02 aggregate x the serial quantity (exact Decimal text);
* ``content_sha256`` = SHA-256 of the canonical JSON of all four (:func:`sheet_content_hash`), so the hash can
  be regenerated and compared at any time (:func:`verify_production_sheet`, INV-04-15).

Issuing again with the same content returns the current sheet (idempotent, no event). Different content (a new
snapshot, a newer BOM / package) supersedes the ISSUED sheet and creates ``sheet_revision + 1``; at most one
ISSUED sheet per serial (UNIQUE in the DB). The output unit of the BOM must equal the serial's order unit
(shoe PAIR vs PIECE, ``OUTPUT_UNIT_MISMATCH``, Gate d). The form code (``PRD.Form`` parameter value, C-133) is
taken from the caller - the parameter source is not decided here. The PDF is produced in 04.4.
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db.models import Max
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import unit_of_work
from platform_core.product_identity.models import Serial, SerialSnapshot, SerialStatus

from .bom import aggregate_rows, display_label
from .bom_models import BomLine, BomNode, BomRevision, NodeKind
from .common import authorize, lock, via_role
from .models import PackageStatus, TechnicalPackage
from .opc_models import OpcRevision
from .phase04_common import dec_text, decimal_text, next_number4, record4, sha256_of, text
from .phase04_refusals import R4, refuse
from .sheet_models import ProductionSheet, SheetStatus

ISSUE: Final = "engineering.production_sheet.issue"
READ: Final = "engineering.production_sheet.read"
RESOURCE: Final = "engineering.production_sheet"
HEADER_KEYS: Final = (
    "order_id",
    "order_no",
    "order_version",
    "line_id",
    "line_no",
    "product_code",
    "quantity",
    "uom",
    "requested_due_date",
)


def _id(value: Any) -> str | None:
    return None if value is None else str(value)


def sheet_content_hash(header: Any, material_rows: Any, cut_rows: Any, aggregate: Any) -> str:
    return sha256_of(
        {"header": header, "material_rows": material_rows, "cut_rows": cut_rows, "aggregate": aggregate}
    )


def _material_rows(bom: BomRevision) -> list[dict[str, Any]]:
    rows = []
    for ln in (
        BomLine.objects.filter(bom_revision=bom)
        .select_related("role", "material", "node")
        .order_by("node__sort_order", "node_id", "role__sort_order", "display_order", "id")
    ):
        rows.append(
            {
                "line_id": str(ln.pk),
                "node_id": str(ln.node_id),
                "node_name": ln.node.name_fa,
                "label": display_label(ln.role, ln.display_order),
                "role": ln.role.code,
                "material_id": _id(ln.material_id),
                "material_code": ln.material.code if ln.material else ln.material_code_snapshot,
                "material_name": ln.material.canonical_name_fa if ln.material else ln.material_text_raw,
                "colour_id": _id(ln.colour_id),
                "finish_id": _id(ln.finish_id),
                "print_type_id": _id(ln.print_type_id),
                "net_qty": dec_text(ln.net_qty),
                "qty_uom": ln.qty_uom_id,
                "waste_rate": dec_text(ln.waste_rate),
                "waste_source": ln.waste_source,
                "usage_location": ln.usage_location,
            }
        )
    return rows


def _cut_rows(bom: BomRevision) -> list[dict[str, Any]]:
    return [
        {
            "node_id": str(n.pk),
            "name": n.name_fa,
            "qty_per_parent": dec_text(n.qty_per_parent),
            "pattern_dxf_artifact_id": _id(n.pattern_dxf_artifact_id),
            "die_revision_id": _id(n.die_revision_id),
            "skiving_plan_id": _id(n.skiving_plan_id),
            "print_type_id": _id(n.print_type_id),
            "cut_qty_per_unit": n.cut_qty_per_unit,
            "mirror": n.mirror,
            "crop_direction": n.crop_direction,
            "cut_mix_label": n.cut_mix_label,
        }
        for n in BomNode.objects.filter(bom_revision=bom, node_kind=NodeKind.PART).order_by(
            "sort_order", "id"
        )
    ]


def build_sheet_content(
    serial: Serial, *, form_code: str
) -> tuple[dict[str, Any], TechnicalPackage, BomRevision, OpcRevision, SerialSnapshot]:
    """The four parts of a sheet + its sources; refuses an unreleased package or a unit mismatch."""
    package = (
        TechnicalPackage.objects.filter(
            style_revision_id=serial.style_revision_id, status=PackageStatus.RELEASED
        )
        .select_related("released_bom_revision", "released_opc_revision")
        .first()
    )
    # REV-0431: exactly the revisions the release pinned - never "whatever is APPROVED now"
    bom = package.released_bom_revision if package is not None else None
    opc = package.released_opc_revision if package is not None else None
    if package is None or bom is None or opc is None:
        refuse(
            R4.PACKAGE_NOT_RELEASED,
            field="serial_id",
            detail="a sheet needs a RELEASED package that pinned its BOM / OPC revisions (DEC-079, REV-0431)",
        )
    snap = SerialSnapshot.objects.filter(serial=serial).order_by("-version").first()
    if snap is None:  # pragma: no cover - a serial always has snapshot v1 (DB)
        raise NotFound()
    image = snap.snapshot
    if str(image.get("uom", "")) != bom.output_uom_id:
        refuse(
            R4.OUTPUT_UNIT_MISMATCH,
            field="serial_id",
            detail=f"the order unit {image.get('uom')} is not the BOM output unit {bom.output_uom_id}",
        )
    quantity = decimal_text(image.get("quantity"), field="quantity", positive=True, nullable=False)
    assert quantity is not None
    header = {k: image.get(k) for k in HEADER_KEYS}
    header.update(
        {
            "serial_id": str(serial.pk),
            "serial_number": serial.serial_number,
            "serial_snapshot_version": snap.version,
            "form_code": form_code,
            "technical_package_id": str(package.pk),
            "package_no": package.package_no,
            "bom_revision_id": str(bom.pk),
            "bom_no": bom.bom_no,
            "bom_revision_no": bom.revision_no,
            "opc_revision_id": str(opc.pk),
            "opc_no": opc.opc_no,
            "opc_revision_no": opc.revision_no,
        }
    )
    content = {
        "header": header,
        "material_rows": _material_rows(bom),
        "cut_rows": _cut_rows(bom),
        "aggregate": {"quantity": dec_text(quantity), "rows": aggregate_rows(bom, multiplier=quantity)},
    }
    return content, package, bom, opc, snap


def preview_production_sheet(caller: Caller, serial_id: uuid.UUID, *, form_code: str) -> dict[str, Any]:
    """Side-effect free: the content and hash an issue would store now."""
    authorize(caller, READ)
    serial = Serial.objects.filter(pk=serial_id).first()
    if serial is None:
        raise NotFound()
    content, *_ = build_sheet_content(
        serial, form_code=text(form_code, field="form_code", required=True, max_len=32)
    )
    return {**content, "content_sha256": sheet_content_hash(**content)}


def verify_production_sheet(sheet: ProductionSheet) -> bool:
    """INV-04-15: the stored hash equals the hash regenerated from the stored content."""
    return sheet.content_sha256 == sheet_content_hash(
        sheet.header, sheet.material_rows, sheet.cut_rows, sheet.aggregate
    )


def issue_production_sheet(
    caller: Caller,
    serial_id: uuid.UUID,
    *,
    form_code: str,
    request_id: uuid.UUID | None = None,
) -> tuple[ProductionSheet, bool]:
    """Issue (or re-issue) a serial's sheet. Returns ``(sheet, created)``; same content -> not created."""
    decision = authorize(caller, ISSUE)
    form = text(form_code, field="form_code", required=True, max_len=32)
    serial0 = Serial.objects.filter(pk=serial_id).first()
    if serial0 is None:
        raise NotFound()
    same = _same_issued(serial0, form)  # replay: the current sheet, no write (a write always audits)
    if same is not None:
        return same, False
    try:
        return _issue(caller, decision, serial_id, form, request_id), True
    except _AlreadyIssued as done:  # a concurrent identical issue won the serial lock
        return done.sheet, False


class _AlreadyIssued(Exception):
    def __init__(self, sheet: ProductionSheet) -> None:
        super().__init__("already issued")
        self.sheet = sheet


def _same_issued(serial: Serial, form: str) -> ProductionSheet | None:
    current = ProductionSheet.objects.filter(serial=serial, status=SheetStatus.ISSUED).first()
    if current is None:
        return None
    content, *_ = build_sheet_content(serial, form_code=form)
    return current if current.content_sha256 == sheet_content_hash(**content) else None


def _issue(
    caller: Caller, decision: Any, serial_id: uuid.UUID, form: str, request_id: uuid.UUID | None
) -> ProductionSheet:
    with unit_of_work(caller.context(request_id)) as uow:
        serial = lock(Serial, serial_id)
        if serial.status == SerialStatus.CANCELLED:
            refuse(R4.STATE_NOT_ALLOWED, field="serial_id", detail="a cancelled serial gets no sheet")
        content, package, bom, opc, snap = build_sheet_content(serial, form_code=form)
        digest = sheet_content_hash(**content)
        current = ProductionSheet.objects.filter(serial=serial, status=SheetStatus.ISSUED).first()
        if current is not None and current.content_sha256 == digest:
            raise _AlreadyIssued(current)
        if current is not None:
            ProductionSheet.objects.filter(pk=current.pk).update(
                status=SheetStatus.SUPERSEDED, superseded_at=Now()
            )
            current.refresh_from_db()
            record4(
                uow,
                resource=RESOURCE,
                verb="supersede",
                event="superseded",
                obj=current,
                payload={"id": str(current.pk), "sheet_no": current.sheet_no, "status": current.status},
                before={"status": SheetStatus.ISSUED},
            )
        last = ProductionSheet.objects.filter(serial=serial).aggregate(m=Max("sheet_revision"))["m"] or 0
        sheet = ProductionSheet.objects.create(
            sheet_no=next_number4("prod_sheet"),
            serial=serial,
            sheet_revision=last + 1,
            technical_package=package,
            bom_revision=bom,
            opc_revision=opc,
            serial_snapshot=snap,
            form_code=form,
            header=content["header"],
            material_rows=content["material_rows"],
            cut_rows=content["cut_rows"],
            aggregate=content["aggregate"],
            content_sha256=digest,
            issued_by_id=caller.user_id,
        )
        sheet.refresh_from_db()
        record4(
            uow,
            resource=RESOURCE,
            verb="issue",
            event="issued",
            obj=sheet,
            payload={
                "id": str(sheet.pk),
                "sheet_no": sheet.sheet_no,
                "serial_id": str(serial.pk),
                "sheet_revision": sheet.sheet_revision,
                "content_sha256": digest,
            },
            after={"status": sheet.status, "bom_revision_id": str(bom.pk), "opc_revision_id": str(opc.pk)},
            scope=via_role(decision),
        )
    return sheet
