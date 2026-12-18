"""PHASE_04 / 04.6 Integration: the Rahkaran item list import (DEC-076 (a)), the legacy BOM dry run +
column-map decision (DEC-031 (a): apply stays closed), the Gate (b) extract check (DEC-077 (a)) and the
schema of migration 0045. Staging, idempotency, conflict queue, retries / backoff, compensation
(rollback), freshness, events.

Every workbook is SYNTHETIC (``devtools.phase04_workbooks``), written to a temporary folder outside the
repository; no private source is opened."""

from __future__ import annotations

import json
import threading
import uuid
from collections.abc import Callable
from datetime import timedelta
from functools import partial
from importlib import import_module
from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, OperationalError, connection, transaction
from django.db.models.functions import Now

from platform_core.devtools import phase04_workbooks as wb
from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.devtools.phase03_workbooks import sha
from platform_core.engine.context import db_now
from platform_core.engine.errors import AleekhanError
from platform_core.engineering import bom, bom_workbook_import, dxf, gate_b_extract, phase04_reference
from platform_core.engineering.bom_models import BomImport, BomImportColumnMap, BomRevision, MaterialRole
from platform_core.engineering.phase04_refusals import R4
from platform_core.integration import imports as im
from platform_core.integration.freshness import Freshness, freshness_of
from platform_core.integration.models import ConflictItem, ImportBatch, IntegrationSource, StagingRow
from platform_core.jobs.models import JobDefinition, JobRun
from platform_core.material import rahkaran_import as ri
from platform_core.material.models import MaterialItem, MaterialUom
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.ops.monitoring import import_health, import_verdict

pytestmark = pytest.mark.django_db
SEED41 = import_module("platform_core.migrations.0041_phase04_seed_catalogue")
M45 = import_module("platform_core.migrations.0045_phase04_integration")
FAST = im.ApplyRetryPolicy(max_attempts=3, base=timedelta(milliseconds=1), cap=timedelta(milliseconds=5))


def refused(fn: Callable[[], Any], code: str, reason: str | None = None) -> AleekhanError:
    with pytest.raises(AleekhanError) as exc:
        fn()
    assert str(exc.value.code) == code, (exc.value.code, getattr(exc.value, "errors", None))
    if reason is not None:
        assert reason in [e.code for e in exc.value.errors], exc.value.errors
    return exc.value


def seed_phase04_integration() -> None:
    """Idempotent re-seed (a transactional test elsewhere may have flushed the seeded rows): the two PHASE_04
    sources as 0041 + 0045 leave them (enabled), the role catalogue of 0041 and the 0045 job type."""
    for row in SEED41.SOURCES:
        IntegrationSource.objects.update_or_create(
            code=row["code"],
            defaults={
                **{k: v for k, v in row.items() if k != "code"},
                "direction": "READ_ONLY",
                "threshold_basis": "TECHNICAL_DEFAULT",
                "is_enabled": True,
            },
        )
    for code, label, prefix, order in SEED41.ROLES:
        MaterialRole.objects.get_or_create(
            code=code,
            defaults={
                "label_fa": label,
                "display_prefix_fa": prefix,
                "sort_order": order,
                "provenance": "MIGRATION_SEED",
            },
        )
    JobDefinition.objects.get_or_create(
        job_type=M45.JOB_TYPE, defaults={"name_fa": M45.JOB_NAME_FA, "cancellable": False, "protected": False}
    )


@pytest.fixture
def seeded() -> None:
    seed_phase04_integration()


LAYOUT = ri.parse_layout(wb.ITEM_LAYOUT)


def _items(tmp_path: Path, name: str, rows: list[dict[str, Any]]) -> Path:
    return wb.write_item_list(tmp_path / name, rows)


def _import(path: Path, **kw: Any) -> Any:
    return ri.import_item_list(path, expected_sha256=sha(path), layout=LAYOUT, retry=FAST, **kw)


def _first_file(tmp_path: Path) -> Path:
    S = wb.SYN
    return _items(
        tmp_path,
        "items1.xlsx",
        [
            wb.item("SYN-0001", f"چرم {S} یک"),
            wb.item("00012", f"نخ {S}", unit="متر ساختگی", kind="نخ ساختگی"),  # leading zeros kept (text)
            wb.item(12, f"عدد {S}"),  # numeric code cell: C-127 conflict, never imported
            wb.item("SYN-0003", f"کالا {S}", unit="کیلو ناشناخته"),  # unit not declared
            wb.item("SYN-0004", f"آستر {S} الف"),
            wb.item("SYN-0004", f"آستر {S} ب"),  # same code, another name in the same file
            wb.item("SYN-0001", f"چرم {S} یک"),  # identical row
            wb.item("SYN-0005", "", kind="گروه ناشناخته"),  # name missing (row error)
            wb.item("SYN-0006", f"یراق {S}", kind="گروه ناشناخته"),  # kind label not mapped -> OTHER
        ],
    )


# ============================================================================================ Rahkaran items
def test_item_list_dry_run_then_apply_staging_conflicts_freshness_and_idempotency(
    seeded: None, tmp_path: Path
) -> None:
    path = _first_file(tmp_path)
    source = IntegrationSource.objects.get(code=ri.SOURCE_CODE)
    assert source.is_enabled and source.direction == "READ_ONLY"
    preview = _import(path, dry_run=True)
    assert preview.dry_run and preview.status == "VALIDATED"
    assert preview.counts["item_rows"] == 9 and preview.counts["error_row_count"] == 2  # name missing + dup
    assert preview.counts["items_created"] == 3 and preview.counts["items_created_disputed"] == 2
    assert not MaterialItem.objects.exists() and not ConflictItem.objects.exists()  # rolled back
    assert not MaterialUom.objects.exists()
    source.refresh_from_db()
    assert freshness_of(source, db_now()).freshness == Freshness.NEVER  # validation alone never refreshes

    report = _import(path)
    assert report.status == "APPLIED" and report.batch_id == preview.batch_id and report.attempts == 1
    batch = ImportBatch.objects.get(pk=report.batch_id)
    rows = {(r.row_number, tuple(r.error_codes)) for r in StagingRow.objects.filter(batch=batch)}
    assert (10, ("NAME_MISSING",)) in rows and (9, ("DUPLICATE_PAYLOAD",)) in rows
    items = {(m.code, m.status) for m in MaterialItem.objects.all()}
    assert (
        items
        == {
            ("SYN-0001", "IMPORTED_UNVERIFIED"),
            ("00012", "IMPORTED_UNVERIFIED"),
            ("SYN-0004", "DISPUTED"),
            ("SYN-0006", "IMPORTED_UNVERIFIED"),
        }
        and MaterialItem.objects.filter(code="SYN-0004").count() == 2
    )
    m = MaterialItem.objects.get(code="00012")
    assert m.base_uom_id == "SYN_M" and m.material_kind == "THREAD" and m.provenance_kind == "IMP"
    assert m.import_batch_id == batch.pk and m.staging_row_id is not None and m.source_cell_ref == "B4"
    assert m.as_of == batch.source_as_of and m.transform_rule_version == ri.TRANSFORM_VERSION
    assert MaterialItem.objects.get(code="SYN-0006").material_kind == "OTHER"
    assert report.counts["kind_unclassified"] == 1 and report.counts["identical_rows_in_file"] == 1
    assert sorted(MaterialUom.objects.values_list("code", "unit_group")) == [
        ("SYN_M", "LENGTH"),
        ("SYN_PC", "COUNT"),
    ]
    kinds = sorted(ConflictItem.objects.filter(source=source).values_list("kind", flat=True))
    assert kinds == ["item_code_name_mismatch", "item_code_numeric", "item_unit_unknown"]
    unknown = ConflictItem.objects.get(kind="item_unit_unknown")
    assert unknown.details["row_count"] == 1 and unknown.details["unit_label"] == "کیلو ناشناخته"
    for c in ConflictItem.objects.all():  # value-free: no material name in any conflict
        assert wb.SYN not in json.dumps(c.details, ensure_ascii=False)
    assert AuditEvent.objects.filter(action="material.item.import").count() == 1
    assert OutboxEvent.objects.filter(
        event_type="platform.integration.batch_applied", aggregate_id=str(batch.pk)
    ).exists()
    source.refresh_from_db()
    assert source.last_success_batch_id == batch.pk
    assert freshness_of(source, db_now()).freshness == Freshness.FRESH

    again = _import(path)
    assert again.already_applied and MaterialItem.objects.count() == 5
    assert ConflictItem.objects.count() == 3


def test_a_newer_file_never_merges_or_overwrites_and_disputes_a_renamed_code(
    seeded: None, tmp_path: Path
) -> None:
    S = wb.SYN
    _import(_first_file(tmp_path))
    live = MaterialItem.objects.get(code="SYN-0001")
    second = _items(
        tmp_path,
        "items2.xlsx",
        [
            wb.item("SYN-0001", f"چرم {S}  یک"),  # same folded name: unchanged
            wb.item("00012", f"نخ {S} دیگر", unit="متر ساختگی"),  # renamed -> both DISPUTED
            wb.item("SYN-0006", f"یراق {S}", unit="فوت مربع ساختگی"),  # same name, other unit
            wb.item("SYN-0004", f"آستر {S} الف"),  # still disputed: nothing new
            wb.item("SYN-0007", f"چسب {S}", unit="فوت مربع ساختگی"),  # new
        ],
    )
    before = ConflictItem.objects.count()
    rep = _import(second)
    assert rep.status == "APPLIED"
    assert rep.counts["unchanged"] == 1 and rep.counts["still_disputed"] == 1
    assert rep.counts["live_items_disputed"] == 1 and rep.counts["items_created"] == 1
    live.refresh_from_db()
    assert live.status == "IMPORTED_UNVERIFIED" and live.import_batch_id != rep.batch_id
    assert sorted(MaterialItem.objects.filter(code="00012").values_list("status", flat=True)) == [
        "DISPUTED",
        "DISPUTED",
    ]
    assert MaterialItem.objects.get(code="SYN-0006").base_uom_id == "SYN_PC"  # never changed by an import
    new_kinds = sorted(ConflictItem.objects.order_by("id").values_list("kind", flat=True)[before:])
    assert new_kinds == ["item_code_name_mismatch", "item_code_unit_mismatch"]
    assert OutboxEvent.objects.filter(event_type="material.item.status_changed").count() == 1
    assert rep.counts["live_items_absent_from_file"] == 0
    # a third file without SYN-0007 only counts the absence (retiring is DEC-016, never automatic)
    third = _items(tmp_path, "items3.xlsx", [wb.item("SYN-0001", f"چرم {S} یک")])
    rep3 = _import(third)
    assert rep3.counts["live_items_absent_from_file"] == 2
    assert MaterialItem.objects.filter(code="SYN-0007", status="IMPORTED_UNVERIFIED").exists()


def test_apply_failure_rolls_back_is_recorded_and_the_same_batch_applies_later(
    seeded: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _first_file(tmp_path)

    def boom(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(ri, "_apply_code", boom)
    with pytest.raises(RuntimeError):
        _import(path)
    batch = ImportBatch.objects.get(source__code=ri.SOURCE_CODE)
    assert batch.status == "VALIDATED"  # compensation = rollback: no item, unit or conflict survives
    assert not MaterialItem.objects.exists() and not MaterialUom.objects.exists()
    assert not ConflictItem.objects.exists()
    failed = AuditEvent.objects.get(action="platform.integration.batch.apply_failed")
    assert failed.after is not None
    assert failed.after["error_code"] == "RUNTIME_ERROR" and failed.after["attempts"] == 1  # never retried
    assert OutboxEvent.objects.filter(event_type="platform.integration.batch_apply_failed").exists()
    assert IntegrationSource.objects.get(code=ri.SOURCE_CODE).last_success_at is None
    health = {h.source_code: h for h in import_health()}[ri.SOURCE_CODE]  # job_status: IMPORT_APPLY_FAILED
    assert health.apply_failed == 1 and import_verdict([health]) == ["IMPORT_APPLY_FAILED"]
    monkeypatch.undo()
    rep = _import(path)
    assert rep.status == "APPLIED" and rep.batch_id == batch.pk
    assert {h.source_code: h for h in import_health()}[ri.SOURCE_CODE].apply_failed == 0


def test_transient_db_failures_are_retried_with_backoff(
    seeded: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _first_file(tmp_path)
    real = ri.apply_item_batch
    calls: list[int] = []

    def flaky(uow: Any, batch: Any, *, layout: Any) -> Any:
        calls.append(1)
        if len(calls) < 3:
            exc = OperationalError("synthetic serialization failure")
            exc.pgcode = "40001"  # type: ignore[attr-defined]
            raise exc
        return real(uow, batch, layout=layout)

    monkeypatch.setattr(ri, "apply_item_batch", flaky)
    rep = _import(path)
    assert rep.status == "APPLIED" and rep.attempts == 3 and len(calls) == 3
    assert not AuditEvent.objects.filter(action="platform.integration.batch.apply_failed").exists()


def test_layout_is_strict_and_never_guessed(tmp_path: Path) -> None:
    good = dict(wb.ITEM_LAYOUT)
    for bad, field in (
        ({**good, "extra": 1}, "extra"),
        ({**good, "columns": {"code": "a", "name": "b"}}, "columns"),
        ({**good, "units": {}}, "units"),
        (
            {**good, "units": {"x": {"code": "bad code", "label_fa": "x", "unit_group": "COUNT"}}},
            "units.code",
        ),
        (
            {**good, "units": {"x": {"code": "SYN_X", "label_fa": "x", "unit_group": "MASS"}}},
            "units.unit_group",
        ),
        ({**good, "kinds": {"x": "WOOD"}}, "kinds"),
        ({**good, "header_row": 0}, "header_row"),
    ):
        err = refused(partial(ri.parse_layout, bad), "VALIDATION_FAILED", "LAYOUT_INVALID")
        assert err.errors[0].field == field
    inside = Path(__file__)
    refused(lambda: ri.load_layout(inside), "VALIDATION_FAILED", "PATH_INSIDE_REPOSITORY")
    lay = tmp_path / "layout.json"
    lay.write_text(json.dumps(good, ensure_ascii=False), encoding="utf-8")
    assert ri.load_layout(lay).units["متر ساختگی"].code == "SYN_M"


def test_file_guards_disabled_source_and_console_output_counts_only(seeded: None, tmp_path: Path) -> None:
    path = _first_file(tmp_path)
    refused(lambda: ri.import_item_list(path, expected_sha256="0" * 64, layout=LAYOUT), "VALIDATION_FAILED")
    lay = tmp_path / "layout.json"
    lay.write_text(json.dumps(wb.ITEM_LAYOUT, ensure_ascii=False), encoding="utf-8")
    IntegrationSource.objects.filter(code=ri.SOURCE_CODE).update(is_enabled=False)
    refused(lambda: _import(path), "SOURCE_DISABLED")
    IntegrationSource.objects.filter(code=ri.SOURCE_CODE).update(is_enabled=True)
    out = StringIO()
    call_command(
        "import_rahkaran_items", str(path), "--expected-sha256", sha(path), "--layout", str(lay), stdout=out
    )
    body = json.loads(out.getvalue())
    assert body["status"] == "APPLIED" and body["counts"]["items_created"] == 3
    assert wb.SYN not in out.getvalue()  # ids and counts only, never a name
    with pytest.raises(CommandError, match="LAYOUT_INVALID"):
        bad = tmp_path / "bad.json"
        bad.write_text("{}", encoding="utf-8")
        call_command("import_rahkaran_items", str(path), "--expected-sha256", sha(path), "--layout", str(bad))


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("audit_cleanup")
def test_two_concurrent_imports_with_the_same_codes_create_each_item_once(tmp_path: Path) -> None:
    ensure_catalogue()
    seed_phase04_integration()
    S = wb.SYN
    rows = [wb.item(f"SYN-1{i:03d}", f"کالا {S} {i}") for i in range(20)]
    a = _items(tmp_path, "a.xlsx", rows)
    b = _items(tmp_path, "b.xlsx", [*rows, wb.item("SYN-1999", f"کالا {S} آخر")])
    barrier = threading.Barrier(2)
    results: list[str] = []

    def worker(path: Path) -> None:
        from django.db import connections

        try:
            barrier.wait()
            results.append(_import(path).status)
        except Exception as exc:  # pragma: no cover - reported by the assertion
            results.append(type(exc).__name__)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=worker, args=(p,)) for p in (a, b)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results == ["APPLIED", "APPLIED"]
    assert MaterialItem.objects.count() == 21
    assert MaterialItem.objects.filter(status="IMPORTED_UNVERIFIED").count() == 21
    assert not ConflictItem.objects.exists()
    with connection.cursor() as cur:  # TEST-ONLY cleanup of the no-delete tables (throw-away test DB owner)
        for table in ("material_item", "material_uom"):
            cur.execute(f"ALTER TABLE {table} DISABLE TRIGGER trg_{table}_no_delete")
            try:
                cur.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed names
            finally:
                cur.execute(f"ALTER TABLE {table} ENABLE TRIGGER trg_{table}_no_delete")


# ============================================================================================ legacy BOM
@pytest.fixture
def eng() -> dict[str, Who]:
    seed_phase04_integration()
    return {"enga": holder("engineering_approver"), "enga2": holder("engineering_approver")}


def _staged(who: Who, data: bytes) -> BomImport:
    from platform_core.devtools.phase01_factories import document, revision, stored_object
    from platform_core.documents.models import DocumentRevision

    obj = stored_object(sha256=__import__("hashlib").sha256(data).hexdigest(), size=len(data))
    doc = revision(document(who.user), who.user, obj=obj, upload_type_id="xlsx")
    DocumentRevision.objects.filter(pk=doc.pk).update(
        scan_status="CLEAN", scanned_at=Now(), scanner_version="s"
    )
    imp, created = phase04_reference.stage_bom_import(who.caller, document_revision_id=doc.pk)
    assert created and imp.state == "STAGED"
    return imp


def _loader(data: bytes) -> Callable[[Any], bytes]:
    return lambda _rev: data


def test_bom_dry_run_stages_rows_proposes_a_map_and_apply_stays_closed(eng: dict[str, Who]) -> None:
    data = wb.bom_book()
    imp = _staged(eng["enga"], data)
    r = bom_workbook_import.dry_run_bom_import(imp.pk, loader=_loader(data), sleep=lambda _s: None)
    assert r.state == "VALIDATED" and not r.already and r.column_map_id is not None
    imp.refresh_from_db()
    assert (imp.rows_total, imp.rows_mapped, imp.rows_unmapped) == (3, 2, 1)
    cells = {(c["sheet"], c["address"]) for c in imp.unmapped_cells}
    assert cells == {("BOM", "A1"), ("BOM", "A4"), ("BOM", "G4"), ("BOM", "A5"), ("BOM", "G6")}
    assert r.column_map_id is not None
    cmap = BomImportColumnMap.objects.get(pk=r.column_map_id)
    assert cmap.status == "PROPOSED" and cmap.created_by_id is None
    (sheet,) = cmap.proposed_map["sheets"]
    assert sheet["header_row"] == 3
    proposed = {c["column"]: (c["target"], c["role_code"], c["display_order"]) for c in sheet["columns"]}
    assert proposed == {
        "A": (None, None, None),
        "B": ("role_material", "MAIN_LEATHER", 1),
        "C": ("role_material", "EXTRA_LEATHER", 1),
        "D": ("role_material", "EXTRA_LEATHER", 2),
        "E": ("role_material", "LINING", 1),
        "F": ("cut_qty_per_unit", None, None),
        "G": (None, None, None),
        "H": ("note", None, None),
    }
    batch = ImportBatch.objects.get(pk=cmap.import_batch_id)
    assert batch.source.code == "legacy_bom_xlsx" and batch.status == "VALIDATED"
    assert batch.file_sha256 == imp.source_sha256 and StagingRow.objects.filter(batch=batch).count() == 3
    assert OutboxEvent.objects.filter(event_type="engineering.bom_import.validated").exists()
    job = JobRun.objects.get(job_type_id="bom_import_dry_run")
    assert job.state == "SUCCEEDED"
    # apply stays closed: the engine operation and the integration batch both answer RULE_NOT_APPROVED
    refused(
        lambda: bom.apply_bom_import(eng["enga"].caller, imp.pk),
        "RULE_NOT_APPROVED",
        R4.BOM_IMPORT_MAPPING_NOT_APPROVED,
    )
    err = refused(lambda: im.apply_batch(bom_workbook_import._system(), batch.pk), "RULE_NOT_APPROVED")
    assert err.decision_id == "DEC-031"
    assert not BomRevision.objects.exists()
    again = bom_workbook_import.dry_run_bom_import(imp.pk, loader=_loader(data))
    assert again.already and again.column_map_id == cmap.pk
    assert BomImportColumnMap.objects.count() == 1 and JobRun.objects.count() == 1


def test_column_map_decision_maker_checker_final_and_still_no_apply(eng: dict[str, Who]) -> None:
    data = wb.bom_book()
    imp = _staged(eng["enga"], data)
    r = bom_workbook_import.dry_run_bom_import(imp.pk, loader=_loader(data))
    assert r.column_map_id is not None
    cmap = BomImportColumnMap.objects.get(pk=r.column_map_id)

    def decide(who: Who, decision: str = "CONFIRMED", reason: str = "نگاشت بررسی شد") -> Any:
        fresh = BomImportColumnMap.objects.get(pk=cmap.pk)
        return bom_workbook_import.decide_column_map(
            who.caller, cmap.pk, expected_version=fresh.row_version, decision=decision, reason=reason
        )

    refused(lambda: decide(eng["enga"]), "SELF_APPROVAL_FORBIDDEN", R4.DECIDER_IS_PROPOSER)
    refused(lambda: decide(holder("engineering_officer")), "ACCESS_DENIED")
    refused(lambda: decide(eng["enga2"], decision="APPLIED"), "VALIDATION_FAILED", R4.INVALID)
    refused(lambda: decide(eng["enga2"], reason="x"), "VALIDATION_FAILED")
    done = decide(eng["enga2"])
    assert done.status == "CONFIRMED" and done.decided_by_id == eng["enga2"].pk and done.decided_at
    assert OutboxEvent.objects.filter(event_type="engineering.bom_column_map.confirmed").exists()
    assert AuditEvent.objects.filter(action="engineering.bom_column_map.decide").exists()
    refused(lambda: decide(eng["enga2"], decision="REJECTED"), "STATE_TRANSITION_NOT_ALLOWED")
    refused(
        lambda: bom.apply_bom_import(eng["enga"].caller, imp.pk),
        "RULE_NOT_APPROVED",
        R4.BOM_IMPORT_MAPPING_NOT_APPROVED,
    )
    # the DB keeps the decision and the proposal final (terminal + immutable + no delete)
    for sql in (
        "UPDATE engineering_bom_import_column_map SET decision_reason = 'changed' WHERE id = %s",
        "DELETE FROM engineering_bom_import_column_map WHERE id = %s",
    ):
        with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as cur:
            cur.execute(sql, [cmap.pk])


def test_column_map_decision_is_refused_without_a_fresh_mfa(eng: dict[str, Who]) -> None:
    """REV-0462: ``decide_column_map`` is a business approval (``engineering.bom.approve``, MFA step-up): a
    missing and a stale MFA verification are refused with ``MFA_REQUIRED`` (outside the factory network, where
    the step-up always applies) and the map stays PROPOSED with no decision event; a fresh one decides."""
    from platform_core.authz.policy import Caller
    from platform_core.params.values import effective_minutes

    data = wb.bom_book()
    imp = _staged(eng["enga"], data)
    r = bom_workbook_import.dry_run_bom_import(imp.pk, loader=_loader(data))
    assert r.column_map_id is not None
    cmap = BomImportColumnMap.objects.get(pk=r.column_map_id)
    window = effective_minutes("mfa_step_up_window_minutes")
    decider = eng["enga2"]

    def decide(mfa_at: Any) -> Any:
        who = Caller(user_id=decider.pk, network_zone="EXTERNAL", mfa_verified_at=mfa_at)
        fresh = BomImportColumnMap.objects.get(pk=cmap.pk)
        return bom_workbook_import.decide_column_map(
            who, cmap.pk, expected_version=fresh.row_version, decision="CONFIRMED", reason="نگاشت بررسی شد"
        )

    for mfa_at in (None, db_now() - window - timedelta(minutes=1)):  # missing, stale
        refused(partial(decide, mfa_at), "MFA_REQUIRED")
        cmap.refresh_from_db()
        assert (cmap.status, cmap.decided_by_id, cmap.decided_at) == ("PROPOSED", None, None)
    assert not OutboxEvent.objects.filter(event_type="engineering.bom_column_map.confirmed").exists()
    done = decide(db_now())
    assert done.status == "CONFIRMED" and done.decided_by_id == decider.pk


def test_rejected_map_and_the_rejected_event(eng: dict[str, Who]) -> None:
    data = wb.bom_book()
    imp = _staged(eng["enga"], data)
    r = bom_workbook_import.dry_run_bom_import(imp.pk, loader=_loader(data))
    assert r.column_map_id is not None
    cmap = BomImportColumnMap.objects.get(pk=r.column_map_id)
    done = bom_workbook_import.decide_column_map(
        eng["enga2"].caller,
        cmap.pk,
        expected_version=cmap.row_version,
        decision="REJECTED",
        reason="ستون G باید نگاشت شود",
    )
    assert done.status == "REJECTED"
    assert OutboxEvent.objects.filter(event_type="engineering.bom_column_map.rejected").exists()
    with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as cur:
        cur.execute(
            "UPDATE engineering_bom_import_column_map SET proposed_map = '{\"sheets\": []}' WHERE id = %s",
            [cmap.pk],
        )


def test_bom_dry_run_failures_retries_and_compensation(eng: dict[str, Who]) -> None:
    data = wb.bom_book()
    # wrong bytes behind the document: permanent, import FAILED with a stable code, nothing staged
    imp = _staged(eng["enga"], data)
    r = bom_workbook_import.dry_run_bom_import(imp.pk, loader=_loader(b"other bytes"))
    assert (r.state, r.failure_code) == ("FAILED", "SOURCE_HASH_MISMATCH") and r.column_map_id is None
    assert OutboxEvent.objects.filter(event_type="engineering.bom_import.failed").exists()
    assert JobRun.objects.get(job_type_id="bom_import_dry_run").error_code == "SOURCE_HASH_MISMATCH"
    assert not ImportBatch.objects.filter(source__code="legacy_bom_xlsx").exists()
    # unreadable bytes with the right hash
    junk = b"not a workbook at all"
    imp2 = _staged(eng["enga"], junk)
    r2 = bom_workbook_import.dry_run_bom_import(imp2.pk, loader=_loader(junk))
    assert (r2.state, r2.failure_code) == ("FAILED", "WORKBOOK_UNREADABLE")
    # transient I/O: retried with backoff, then read
    other = wb.bom_book_bytes({"S": [["چرم اصلی", "آستر"], ["a", "b"]]})
    imp3 = _staged(eng["enga"], other)
    tries: list[int] = []
    sleeps: list[float] = []

    def flaky(_rev: Any) -> bytes:
        tries.append(1)
        if len(tries) < 3:
            raise OSError("synthetic transient")
        return other

    r3 = bom_workbook_import.dry_run_bom_import(imp3.pk, loader=flaky, sleep=sleeps.append)
    assert r3.state == "VALIDATED" and len(tries) == 3 and len(sleeps) == 2
    # transient beyond the retries: the import stays STAGED (nothing written), the job run FAILED
    single = wb.bom_book_bytes({"S": [["چرم اصلی", "آستر"], ["c", "d"]]})
    imp4 = _staged(eng["enga"], single)

    def down(_rev: Any) -> bytes:
        raise OSError("synthetic outage")

    with pytest.raises(OSError):
        bom_workbook_import.dry_run_bom_import(imp4.pk, loader=down, sleep=lambda _s: None)
    imp4.refresh_from_db()
    assert imp4.state == "STAGED" and not BomImportColumnMap.objects.filter(bom_import=imp4).exists()
    states = sorted(JobRun.objects.values_list("state", flat=True))
    assert states.count("FAILED") == 3 and states.count("SUCCEEDED") == 1
    later = bom_workbook_import.dry_run_bom_import(imp4.pk, loader=_loader(single))  # the next run reads it
    assert later.state == "VALIDATED"


def test_bom_dry_run_console_prints_counts_only(eng: dict[str, Who], monkeypatch: pytest.MonkeyPatch) -> None:
    data = wb.bom_book()
    imp = _staged(eng["enga"], data)
    monkeypatch.setattr(dxf, "stored_bytes", _loader(data))  # the store is synthetic
    out = StringIO()
    call_command("bom_import_dry_run", str(imp.pk), stdout=out)
    body = json.loads(out.getvalue())
    assert body["state"] == "VALIDATED" and body["counts"]["rows_total"] == 3
    assert wb.SYN not in out.getvalue()
    with pytest.raises(CommandError):
        call_command("bom_import_dry_run", "not-a-uuid")
    with pytest.raises(CommandError, match="NOT_FOUND"):
        call_command("bom_import_dry_run", str(uuid.uuid4()))


# ============================================================================================ Gate (b)
def _extract(**over: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "schema": gate_b_extract.SCHEMA,
        "sample": "SYN-0279",
        "sources": {"dxf_sha256": "a" * 64, "bom_sha256": "b" * 64},
        "bom_parts": [
            {"ref": "P1", "label": "رویه ساختگی", "cut_qty_per_unit": 2, "approved_die_count": 1},
            {"ref": "P2", "label": "زبانه ساختگی", "cut_qty_per_unit": None, "approved_die_count": 0},
        ],
        "dxf_pieces": [{"ref": "G1", "label": "رویه ساختگی"}, {"ref": "G2", "label": "زبانه ساختگی"}],
        "expected": {
            "verdict": "MATCH",
            "part_count": 2,
            "piece_count": 2,
            "discrepancy_codes": [],
            "signed_by": "syn_engineer",
            "signed_on": "2026-12-17",
        },
    }
    data.update(over)
    return data


def test_gate_b_extract_is_checked_strictly_and_feeds_the_comparator() -> None:
    from platform_core.engineering import reconciliation

    ex = gate_b_extract.parse_extract(_extract())
    res = reconciliation.reconcile(ex.parts, ex.pieces)
    assert res.verdict == ex.expected.verdict == "MATCH" and ex.expected.signed_by == "syn_engineer"
    good = _extract()
    bad_cases: list[tuple[dict[str, Any], str]] = [
        ({"schema": "other"}, "$.schema"),
        ({"sources": {"dxf_sha256": "x", "bom_sha256": "b" * 64}}, "$.sources.dxf_sha256"),
        ({"bom_parts": []}, "$.bom_parts"),
        ({"expected": {**good["expected"], "signed_by": ""}}, "$.expected.signed_by"),
        ({"expected": {**good["expected"], "signed_on": "yesterday"}}, "$.expected.signed_on"),
        (
            {"expected": {**good["expected"], "verdict": "MATCH", "discrepancy_codes": ["PART_NOT_IN_DXF"]}},
            "$.expected.discrepancy_codes",
        ),
        ({"expected": {**good["expected"], "part_count": 3}}, "$.expected.part_count"),
        ({"raw_cells": []}, "$.keys"),
    ]
    for over, path in bad_cases:
        with pytest.raises(gate_b_extract.ExtractInvalid) as exc:
            gate_b_extract.parse_extract(_extract(**over))
        assert str(exc.value) == path


# ============================================================================================ schema 0045
def _rows(sql: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return list(cur.fetchall())


def test_0045_table_names_triggers_and_sources() -> None:
    t = M45.TABLE
    cons = {
        r[0]: r[1]
        for r in _rows("SELECT conname, contype FROM pg_constraint WHERE conrelid = %s::regclass", [t])
    }
    prefix = {"c": "ck_", "f": "fk_", "u": "uq_", "p": ""}
    assert all(name.startswith(prefix[kind]) for name, kind in cons.items()), cons
    assert {k for k, v in cons.items() if v == "f"} == {
        f"fk_{t}__bom_import_id",
        f"fk_{t}__import_batch_id",
        f"fk_{t}__decided_by_id",
        f"fk_{t}__created_by_id",
        f"fk_{t}__updated_by_id",
    }
    trg = {
        r[0]
        for r in _rows("SELECT tgname FROM pg_trigger WHERE tgrelid = %s::regclass AND NOT tgisinternal", [t])
    }
    assert trg == {n.format(t=t) for n, *_ in M45._TRIGGERS}
    unindexed = _rows(
        "SELECT a.attname FROM pg_constraint c JOIN pg_attribute a ON a.attrelid = c.conrelid "
        "AND a.attnum = c.conkey[1] WHERE c.conrelid = %s::regclass AND c.contype = 'f' AND NOT EXISTS ("
        "SELECT 1 FROM pg_index i WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1])",
        [t],
    )
    assert unindexed == []
    seeded = dict(
        _rows(
            "SELECT code, is_enabled FROM platform_integration_source WHERE code = ANY(%s)",
            [list(M45.SOURCES)],
        )
    )
    assert seeded == {"rahkaran_item_list_xlsx": True, "legacy_bom_xlsx": True}
    assert set(im.SOURCE_APPLY_POLICIES) >= {"rahkaran_item_list_xlsx"}
    assert "legacy_bom_xlsx" not in im.SOURCE_APPLY_POLICIES  # DEC-031 (a): dry run only
