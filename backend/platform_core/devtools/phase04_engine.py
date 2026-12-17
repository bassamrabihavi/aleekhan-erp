"""One labelled PHASE_04 row set written THROUGH THE ENGINE (04.7): used by the backup / restore drill
(``ops/backup/drill_seed.py``), the rollback rehearsal and the least-privilege role check
(``ops/db/roles_check.sh``, run as the app role). SYNTHETIC only («ساختگی», ``SYN-`` item codes, ``SYN_``
units); the workbooks are written to a caller-given temporary folder outside the repository.

:func:`seed_phase04` writes:

* an APPLIED Rahkaran item list import (DEC-076 (a)): three IMPORTED_UNVERIFIED items, units declared by the
  synthetic layout, staging rows, freshness;
* an APPROVED multilevel BOM (PRODUCT -> ASSEMBLY -> PART, two lines) of a synthetic style revision - maker
  ``engineering_officer``, approver ``engineering_approver`` (fresh MFA, maker != approver);
* an APPROVED OPC revision (three operations, two finish-to-start edges, graph validated);
* a RUNNING time study on the first operation with two raw observations (append-only, idempotency keys) and
  one correction (append-only evidence) - recorded by a ``time_study_observer`` listed on the study, or by the
  study owner (``engineering_officer``) when ``v40_roles`` is false (the rollback rehearsal of 0042 needs no
  holder of a matrix v4.0 role);
* a legacy BOM workbook staged and read by the dry-run job (``bom_import_dry_run``): VALIDATED, PROPOSED
  column map (``column_map=True``), or left STAGED with no dry run (``column_map=False``; the 0045 reverse
  refuses while a column map exists, by design).

Returns counts only.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import uuid
from pathlib import Path
from typing import Any

from platform_core.devtools import phase04_workbooks as wb
from platform_core.devtools.phase02_engine import Who, chain, holder

SYN = wb.SYN
T0 = dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.UTC)


def _fresh(model: Any, obj: Any) -> Any:
    return model.objects.get(pk=obj.pk)


def import_items(tmp: Path, *, label: str = "drill") -> dict[str, int]:
    """An APPLIED Rahkaran item list import of three synthetic items (text codes)."""
    from platform_core.devtools.phase03_workbooks import sha
    from platform_core.material import rahkaran_import as ri

    path = wb.write_item_list(
        tmp / f"{label}-items.xlsx",
        [
            wb.item(f"SYN-{label.upper()}-1", f"چرم {SYN} {label} یک", unit="فوت مربع ساختگی"),
            wb.item(f"SYN-{label.upper()}-2", f"آستر {SYN} {label}", unit="فوت مربع ساختگی"),
            wb.item(f"0{label.upper()}3", f"نخ {SYN} {label}", unit="متر ساختگی", kind="نخ ساختگی"),
        ],
    )
    report = ri.import_item_list(path, expected_sha256=sha(path), layout=ri.parse_layout(wb.ITEM_LAYOUT))
    assert report.status == "APPLIED", report.status
    return {"items_created": int(report.counts.get("items_created", 0))}


def approved_bom(engo: Who, enga: Who, style_revision_id: uuid.UUID, label: str) -> Any:
    from platform_core.engineering import bom
    from platform_core.engineering.bom_models import BomNode, BomRevision
    from platform_core.material.models import MaterialItem

    leather = MaterialItem.objects.get(code=f"SYN-{label.upper()}-1")
    lining = MaterialItem.objects.get(code=f"SYN-{label.upper()}-2")
    r = bom.create_bom_revision(engo.caller, style_revision_id=style_revision_id)
    root = BomNode.objects.get(bom_revision=r, parent_node__isnull=True)
    asm = bom.add_node(
        engo.caller,
        r.pk,
        expected_version=_fresh(BomRevision, r).row_version,
        parent_node_id=root.pk,
        node_kind="ASSEMBLY",
        name_fa=f"رویه {SYN}",
        qty_per_parent="2",
        qty_uom=leather.base_uom_id,
    )
    part = bom.add_node(
        engo.caller,
        r.pk,
        expected_version=_fresh(BomRevision, r).row_version,
        parent_node_id=asm.pk,
        node_kind="PART",
        name_fa=f"قطعه {SYN}",
        qty_per_parent="3",
        qty_uom=leather.base_uom_id,
        cut_qty_per_unit=2,
    )
    for role, m in (("MAIN_LEATHER", leather), ("LINING", lining)):
        bom.add_line(
            engo.caller,
            r.pk,
            expected_version=_fresh(BomRevision, r).row_version,
            node_id=part.pk,
            role_code=role,
            material_code=m.code,
            material_text=m.canonical_name_fa,
            net_qty="0.5",
            qty_uom=m.base_uom_id,
            waste_source="LINE",
            waste_rate="0.1",
            waste_reason=f"مقدار مهندس {SYN}",
        )
    r = bom.submit_bom_revision(engo.caller, r.pk, expected_version=_fresh(BomRevision, r).row_version)
    return bom.decide_bom_revision(enga.caller, r.pk, approve=True, expected_version=r.row_version)


def approved_opc(engo: Who, enga: Who, style_revision_id: uuid.UUID) -> tuple[Any, list[Any]]:
    from platform_core.engineering import opc
    from platform_core.engineering.opc_models import OpcRevision

    r = opc.create_opc_revision(engo.caller, style_revision_id=style_revision_id)
    ops = []
    for seq in ("10", "20", "30"):
        ops.append(
            opc.add_operation(
                engo.caller,
                r.pk,
                expected_version=_fresh(OpcRevision, r).row_version,
                seq_label=seq,
                title_fa=f"عملیات {SYN} {seq}",
                op_kind="MANUAL",
                min_persons=1,
                max_persons=2,
            )
        )
    for a, b in ((ops[0], ops[1]), (ops[1], ops[2])):
        opc.add_dependency(
            engo.caller,
            r.pk,
            predecessor_id=a.pk,
            successor_id=b.pk,
            expected_version=_fresh(OpcRevision, r).row_version,
        )
    graph = opc.validate_opc_graph(engo.caller, r.pk)
    assert not graph["problems"] and not graph["cycle"], graph
    r = opc.submit_opc_revision(engo.caller, r.pk, expected_version=_fresh(OpcRevision, r).row_version)
    r = opc.decide_opc_revision(
        enga.caller, r.pk, approve=True, expected_version=r.row_version, shoe_route_confirmed=True
    )
    return r, ops


def study_with_observations(owner: Who, observer: Who, operation: Any) -> Any:
    from platform_core.engineering import time_study

    st = time_study.create_study(
        owner.caller,
        opc_operation_id=operation.pk,
        purpose=f"مطالعه {SYN}",
        observation_type="REPETITIVE_UNIT",
        observer_ids=[observer.user.pk] if observer.user.pk != owner.user.pk else [],
    )
    st = time_study.start_study(owner.caller, st.pk, expected_version=st.row_version)
    first: Any = None
    for minute in (0, 5):
        o, _created = time_study.record_observation(
            observer.caller,
            st.pk,
            idempotency_key=uuid.uuid4(),
            observation_kind="REPETITIVE_UNIT",
            start_utc=T0 + dt.timedelta(minutes=minute),
            end_utc=T0 + dt.timedelta(minutes=minute, seconds=60),
            quantity_input="2",
            quantity_good="2",
            quantity_scrap="0",
            person_active_seconds=["50", "40"],
            machine_busy_seconds="30",
        )
        first = first or o
    corrected = time_study.effective_values(first).correctable()
    corrected["quantity_good"] = "1"
    corrected["quantity_scrap"] = "1"
    time_study.correct_observation(
        observer.caller,
        first.pk,
        idempotency_key=uuid.uuid4(),
        corrected=corrected,
        reason=f"اصلاح {SYN}",
    )
    return st


def dry_run_import(enga: Who, *, run: bool) -> dict[str, int]:
    """A legacy BOM workbook staged as a CLEAN document; ``run``: dry-run job -> VALIDATED + PROPOSED map."""
    from django.db.models.functions import Now

    from platform_core.devtools.phase01_factories import document, revision, stored_object
    from platform_core.documents.models import DocumentRevision
    from platform_core.engineering import bom_workbook_import, phase04_reference

    data = wb.bom_book()
    obj = stored_object(sha256=hashlib.sha256(data).hexdigest(), size=len(data))
    doc = revision(document(enga.user), enga.user, obj=obj, upload_type_id="xlsx")
    DocumentRevision.objects.filter(pk=doc.pk).update(
        scan_status="CLEAN", scanned_at=Now(), scanner_version="s"
    )
    imp, _created = phase04_reference.stage_bom_import(enga.caller, document_revision_id=doc.pk)
    if not run:
        return {"bom_imports_staged": 1, "column_maps": 0}
    r = bom_workbook_import.dry_run_bom_import(imp.pk, loader=lambda _rev: data, sleep=lambda _s: None)
    assert r.state == "VALIDATED" and r.column_map_id is not None, r
    return {"bom_imports_staged": 0, "column_maps": 1}


def seed_phase04(
    tmp: Path, *, column_map: bool = True, v40_roles: bool = True, label: str = "drill"
) -> dict[str, int]:
    """The labelled PHASE_04 row set (module docstring). Returns counts only."""
    engo, enga = holder("engineering_officer"), holder("engineering_approver")
    observer = holder("time_study_observer") if v40_roles else engo
    counts = import_items(tmp, label=label)
    _style, sr = chain()
    approved_bom(engo, enga, sr.pk, label)
    _opc, ops = approved_opc(engo, enga, sr.pk)
    study_with_observations(engo, observer, ops[0])
    counts.update(dry_run_import(enga, run=column_map))
    return counts
