"""PHASE_04 / 04.7: raw private content stays where it belongs (redaction / PII, R-38, DEC-028, DEC-060).

Same approach as the PHASE_02 / PHASE_03 PII tests: a PHASE_04 run with random synthetic markers, then every
row of every public table (``row_to_json``), every log record and every console output is searched.

The run: an ENCRYPTED synthetic Rahkaran item export (password only from ``ALEEKHAN_SRC_PASSWORD``) and the
operator's layout file in a private-looking directory outside the repository, imported through the console
command (dry run, then apply), with price / supplier / stock columns the import never reads and one code on
two rows with different names (conflict); a legacy BOM workbook staged as a CLEAN document and read by the
dry-run console command (one unmapped cell); a time study with raw observations; then ``job_status`` /
``outbox_status`` and the list reads of a session.

Markers and where they may appear:

* workbook password, the private directory, the layout file name, the price / supplier / stock cells:
  **nowhere** (no row, no log, no output);
* the item name and the item code: only the staging rows and the material master (``material_item``);
* the workbook file name: only its import batch (basename provenance, PHASE_01 import framework);
* the BOM cell text: only the staging rows and ``engineering_bom_import.unmapped_cells`` (DEC-031 (a));
* none of them in audit values, outbox payloads, idempotency records, job runs or conflict items (the conflict
  queue is value-free: cell references, row ids, counts), in a log record or in the console output.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.db.models.functions import Now

from platform_core.devtools import phase04_workbooks as wb
from platform_core.devtools.phase01_factories import document, revision, stored_object
from platform_core.devtools.phase02_engine import chain, holder
from platform_core.devtools.phase03_workbooks import sha
from platform_core.devtools.phase04_engine import approved_opc, study_with_observations
from platform_core.documents.models import DocumentRevision
from platform_core.engineering import dxf, phase04_reference
from platform_core.engineering.bom_models import BomImport
from platform_core.integration.models import ConflictItem
from platform_core.material.models import MaterialItem
from platform_core.models import AuditEvent, OutboxEvent

from .phase01_api import get, session_client
from .test_phase03_step7_pii import _tables, _word
from .test_phase04_integration import seed_phase04_integration

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
NOWHERE = ("password", "private_dir", "layout_file", "price", "supplier", "stock")
ALLOWED: dict[str, set[str]] = {
    "item_name": {"platform_import_staging_row", "material_item"},
    "item_code": {"platform_import_staging_row", "material_item"},
    "workbook_file": {"platform_import_batch"},
    "bom_cell": {"platform_import_staging_row", "engineering_bom_import"},
}
EVIDENCE_TABLES = (
    "platform_audit_event",
    "platform_outbox_event",
    "platform_idempotency_record",
    "platform_job_run",
    "platform_conflict_item",
    "engineering_bom_import_column_map",
)
EXTRA_HEADER = ("قیمت ساختگی", "تامین کننده ساختگی", "موجودی ساختگی")


def _export(path: Path, m: dict[str, str]) -> Path:
    """The synthetic item export with three columns the import never reads (price / supplier / stock)."""
    import openpyxl

    book = openpyxl.Workbook()
    ws = book.active
    assert ws is not None
    ws.title = "Items"
    ws.cell(row=1, column=1, value=f"فهرست کالا {wb.SYN}")
    header = (*wb.ITEM_HEADER, *EXTRA_HEADER)
    for i, h in enumerate(header, start=1):
        ws.cell(row=2, column=i, value=h)
    rows = [
        (f"SYN-{m['item_code']}", f"چرم {m['item_name']}"),
        (f"SYN-{m['item_code']}", f"چرم دیگر {m['item_name']}"),  # same code, another name -> conflict
        ("SYN-PII-2", f"آستر {wb.SYN}"),
    ]
    for r, (code, name) in enumerate(rows, start=3):
        values = (r - 2, code, name, "عدد ساختگی", "چرم ساختگی", m["price"], m["supplier"], m["stock"])
        for c, v in enumerate(values, start=1):
            ws.cell(row=r, column=c, value=v)
    book.save(path)
    return path


def test_raw_private_content_never_leaves_its_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    from msoffcrypto.format.ooxml import OOXMLFile

    seed_phase04_integration()
    caplog.set_level(logging.DEBUG)
    m = {k: _word() for k in (*NOWHERE, *ALLOWED)}
    private = tmp_path / f"private-{m['private_dir']}"
    private.mkdir()

    # 1. encrypted Rahkaran export + layout through the console (password from the environment only)
    plain = _export(private / "plain.xlsx", m)
    export = private / f"items-{m['workbook_file']}.xlsx"
    with plain.open("rb") as src, export.open("wb") as sink:
        OOXMLFile(src).encrypt(m["password"], sink)
    plain.unlink()
    layout = private / f"layout-{m['layout_file']}.json"
    layout.write_text(json.dumps(wb.ITEM_LAYOUT, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("ALEEKHAN_SRC_PASSWORD", m["password"])
    console = io.StringIO()
    args = (str(export), "--expected-sha256", sha(export), "--layout", str(layout))
    call_command("import_rahkaran_items", *args, "--dry-run", stdout=console)
    call_command("import_rahkaran_items", *args, stdout=console)
    assert MaterialItem.objects.filter(code=f"SYN-{m['item_code']}", status="DISPUTED").count() == 2
    assert ConflictItem.objects.filter(source__code="rahkaran_item_list_xlsx").exists()
    monkeypatch.delenv("ALEEKHAN_SRC_PASSWORD")

    # 2. legacy BOM workbook: staged as a CLEAN document, read by the dry-run console command
    enga = holder("engineering_approver")
    data = wb.bom_book_bytes(
        {
            "BOM": [
                ["قطعه ساختگی", "چرم اصلی", "ستون ناشناخته"],
                ["رویه", f"چرم {wb.SYN}", f"متن {m['bom_cell']}"],
            ]
        }
    )
    obj = stored_object(sha256=hashlib.sha256(data).hexdigest(), size=len(data))
    doc = revision(document(enga.user), enga.user, obj=obj, upload_type_id="xlsx")
    DocumentRevision.objects.filter(pk=doc.pk).update(
        scan_status="CLEAN", scanned_at=Now(), scanner_version="s"
    )
    imp, _created = phase04_reference.stage_bom_import(enga.caller, document_revision_id=doc.pk)
    monkeypatch.setattr(dxf, "stored_bytes", lambda _rev: data)  # the store is synthetic
    call_command("bom_import_dry_run", str(imp.pk), stdout=console)
    assert BomImport.objects.get(pk=imp.pk).state == "VALIDATED"

    # 3. a time study with raw observations + a correction (no operator identity exists to leak)
    engo = holder("engineering_officer")
    _s, sr = chain()
    _opc, ops = approved_opc(engo, enga, sr.pk)
    study_with_observations(engo, holder("time_study_observer"), ops[0])

    # 4. reads + monitoring output
    c = session_client(holder("engineering_officer").user)
    for path in ("/materials/items", "/engineering/bom-imports", "/engineering/time-studies"):
        assert get(c, path).status_code == 200, path
    call_command("job_status", stdout=console)
    call_command("outbox_status", stdout=console)

    # the evidence tables are populated, so the scan below is meaningful
    assert AuditEvent.objects.filter(action__startswith="material.").exists()
    assert AuditEvent.objects.filter(action__startswith="engineering.").count() >= 5
    assert OutboxEvent.objects.filter(event_type__startswith="engineering.bom_import").exists()

    tables = _tables()
    logs = "\n".join(f"{rec.getMessage()} {rec.__dict__}" for rec in caplog.records)
    out = console.getvalue()
    assert '"counts"' in out
    for name, value in m.items():
        found = {t for t, text in tables.items() if value in text}
        allowed = ALLOWED.get(name, set())
        assert found <= allowed, f"marker {name} found in {sorted(found - allowed)}"
        assert not found & set(EVIDENCE_TABLES), name
        assert value not in logs, f"marker {name} found in the log records"
        assert value not in out, f"marker {name} found in the console output"
        if name in ALLOWED:
            assert found, f"marker {name} was not stored at all (the scan would prove nothing)"
    # absolute paths never stored or printed (only the basename provenance of the import batch)
    for text in (*tables.values(), logs, out):
        assert str(private) not in text and str(tmp_path) not in text
