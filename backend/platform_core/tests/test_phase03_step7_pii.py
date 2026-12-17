"""PHASE_03 / 03.7: raw private content stays where it belongs (redaction / PII, R-38, DEC-028, DEC-060).

Same approach as the PHASE_02 PII test (``test_phase02_step7_pii``): a PHASE_03 run with synthetic markers,
then every row of every public table (``row_to_json``), every log record and every console output is searched.

The run: an ENCRYPTED synthetic die tracker (password only from ``ALEEKHAN_SRC_PASSWORD``) in a
private-looking directory outside the repository, imported through the console command (dry run, then
apply); a cliche book (two rows of one code -> a conflict); a DXF drawing registered and extracted by the
job runner; a second drawing whose run fails and is re-queued over HTTP (DEC-073 (a), with an idempotent
replay); reads of the candidate / tracker / cliche lists by a session.

Markers (random synthetic Persian words, R-38) and where they may appear:

* workbook password, the private directory name, the tracker's person column «چک کننده», its «توضیحات» notes
  and the cliche book's «تصویر» column (never read): **nowhere** (no row, no log, no output);
* the tracker die name: only the raw evidence - staging rows, tracker entries and the LEGACY code registry;
* the cliche brand: only the staging rows and the cliche row;
* the DXF text: only the extracted candidate (``extracted_text_raw`` and its normalised name);
* the DXF file name: only the document revision and the artifact (``original_name``); the workbook file name
  only on its import batch (basename provenance, PHASE_01 import framework);
* none of them in audit values, outbox payloads, idempotency records, job runs, conflict items, logs or the
  console output (counts only). The DXF parse summary (what the golden harness prints) is counts + hashes.
"""

from __future__ import annotations

import io
import json
import logging
import secrets
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.db import connection
from psycopg import sql as pgsql

from platform_core.devtools.phase02_engine import holder
from platform_core.devtools.phase03_drawings import dxf_revision, loader_for, synthetic_drawing
from platform_core.devtools.phase03_workbooks import RegisterRow, sha, write_cliche_book, write_tracker
from platform_core.engineering import dxf, dxf_jobs, dxf_parse
from platform_core.engineering.models import DieCandidate, DieTrackerEntry, DxfExtractionRun
from platform_core.models import AuditEvent, IdempotencyRecord, OutboxEvent

from . import openapi_contract as oc
from .phase01_api import get, idem, post, session_client

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
_LETTERS = "ابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهی"
NOWHERE = ("password", "private_dir", "checker", "notes", "image")
ALLOWED: dict[str, set[str]] = {
    "die_name": {"platform_import_staging_row", "engineering_die_tracker_entry", "engineering_die_code"},
    "brand": {"platform_import_staging_row", "engineering_cliche"},
    "dxf_text": {"engineering_die_candidate"},
    "dxf_file": {"platform_document_revision", "engineering_dxf_artifact"},
    "workbook_file": {"platform_import_batch"},
}
EVIDENCE_TABLES = (
    "platform_audit_event",
    "platform_outbox_event",
    "platform_idempotency_record",
    "platform_job_run",
    "platform_conflict_item",
    "engineering_cliche_conflict",
    "engineering_dxf_extraction_run",
)
FAST = dxf_jobs.RunnerPolicy()


def _word() -> str:
    return "".join(secrets.choice(_LETTERS) for _ in range(9))


def _tables() -> dict[str, str]:
    """Every row of every public table as JSON text, per table."""
    out: dict[str, str] = {}
    with connection.cursor() as cur:
        cur.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' "
            "AND table_type = 'BASE TABLE' ORDER BY table_name"
        )
        tables = [t for (t,) in cur.fetchall()]
        for t in tables:
            # table names come from information_schema (not user input); composed as quoted identifiers
            cur.execute(
                pgsql.SQL(
                    "SELECT coalesce(string_agg(row_to_json(x)::text, chr(10)), '') FROM public.{} x"
                ).format(pgsql.Identifier(t))
            )
            out[t] = cur.fetchone()[0]
    assert len(out) >= 90, len(out)
    return out


def test_raw_private_content_never_leaves_its_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: Any
) -> None:
    from msoffcrypto.format.ooxml import OOXMLFile

    caplog.set_level(logging.DEBUG)
    m = {k: _word() for k in (*NOWHERE, "die_name", "brand", "dxf_text", "dxf_file", "workbook_file")}
    private = tmp_path / f"private-{m['private_dir']}"
    private.mkdir()

    # 1. encrypted tracker through the console (password from the environment only), dry run then apply
    plain = write_tracker(
        private / "plain.xlsx",
        [RegisterRow("0001", f"تیغه {m['die_name']}", code="99999100010101", formula=True)],
        supply=[
            {"کد": "0001", "تامین کننده": "تامین ساختگی", "چک کننده": m["checker"], "توضیحات": m["notes"]}
        ],
    )
    tracker = private / f"tracker-{m['workbook_file']}.xlsx"
    with plain.open("rb") as src, tracker.open("wb") as sink:
        OOXMLFile(src).encrypt(m["password"], sink)
    plain.unlink()
    monkeypatch.setenv("ALEEKHAN_SRC_PASSWORD", m["password"])
    console = io.StringIO()
    call_command(
        "import_die_tracker", str(tracker), "--expected-sha256", sha(tracker), "--dry-run", stdout=console
    )
    call_command("import_die_tracker", str(tracker), "--expected-sha256", sha(tracker), stdout=console)
    assert DieTrackerEntry.objects.exists()

    # 2. cliche book: one code on two differing rows -> DISPUTED variants + one conflict
    book = write_cliche_book(
        private / "cliche.xlsx",
        [
            {
                "ردیف": i,
                "برند": f"برند {m['brand']}",
                "کد کلیشه": "SYN-PII-1",
                "تصویر": m["image"],
                "طول cm": i + 1,
            }
            for i in (1, 2)
        ],
    )
    call_command("import_cliche_book", str(book), "--expected-sha256", sha(book), stdout=console)

    # 3. DXF: one run succeeds (candidates), one fails and is re-queued over HTTP (idempotent replay)
    engo, enga = holder("engineering_officer"), holder("engineering_approver")
    data = synthetic_drawing(2, text=f"متن {m['dxf_text']}")
    art = dxf.register_dxf_artifact(
        engo.caller,
        document_revision_id=dxf_revision(engo.user, data, name=f"{m['dxf_file']}.dxf").pk,
        purpose="DIE",
        loader=loader_for(data),
    )[0]
    dxf.start_extraction(engo.caller, art.pk)
    other = synthetic_drawing(1, text=f"متن {m['dxf_text']}", seed=3)
    art2 = dxf.register_dxf_artifact(
        engo.caller,
        document_revision_id=dxf_revision(engo.user, other, name=f"{m['dxf_file']}-2.dxf").pk,
        purpose="DIE",
        loader=loader_for(other),
    )[0]
    failing = dxf.start_extraction(engo.caller, art2.pk)[0]
    stats = dxf_jobs.run_queued(loader=lambda rev: data, policy=FAST, sleep=lambda _s: None)
    assert (stats.succeeded, stats.failed) == (1, 1)  # the second run reads other bytes: hash mismatch
    assert DieCandidate.objects.filter(extracted_text_raw__icontains=m["dxf_text"]).count() == 2
    failing.refresh_from_db()
    assert failing.state == "FAILED"
    c_app = session_client(enga.user)
    retry = f"/engineering/extraction-runs/{failing.pk}/retry"
    key = idem(HTTP_IF_MATCH=f'"{failing.row_version}"')
    r = post(c_app, retry, {}, **key)
    assert r.status_code == 202, r.content[:300]
    oc.validate_response("/engineering/extraction-runs/{extraction_run_id}/retry", "post", r)
    assert post(c_app, retry, {}, **key)["Idempotent-Replayed"] == "true"
    assert DxfExtractionRun.objects.filter(retry_of=failing).count() == 1
    c_eng = session_client(engo.user)
    for path in ("/engineering/die-candidates", "/engineering/die-tracker-entries", "/engineering/cliches"):
        assert get(c_eng, path).status_code == 200, path
    call_command("run_dxf_extractions", "--status", stdout=console)
    call_command("outbox_status", stdout=console)
    call_command("job_status", stdout=console)

    # the evidence tables are populated, so the scan below is meaningful
    assert AuditEvent.objects.filter(action__startswith="engineering.").count() >= 4
    assert OutboxEvent.objects.filter(event_type__startswith="engineering.").count() >= 4
    assert IdempotencyRecord.objects.filter(endpoint__contains="extraction-runs").exists()

    tables = _tables()
    logs = "\n".join(f"{rec.getMessage()} {rec.__dict__}" for rec in caplog.records)
    out = console.getvalue()
    assert caplog.records and '"counts"' in out
    for name in m:
        value = m[name]
        found = {t for t, text in tables.items() if value in text}
        allowed = ALLOWED.get(name, set())
        assert found <= allowed, f"marker {name} found in {sorted(found - allowed)}"  # value never printed
        assert not found & set(EVIDENCE_TABLES), name
        assert value not in logs, f"marker {name} found in the log records"
        assert value not in out, f"marker {name} found in the console output"
        if name in ALLOWED:
            assert found, f"marker {name} was not stored at all (the scan would prove nothing)"
    # absolute paths never stored or printed (only the basename provenance of the import batch)
    for text in (*tables.values(), logs, out):
        assert str(private) not in text and str(tmp_path) not in text

    # what the golden harness prints for a drawing: counts and hashes only
    summary = json.dumps(dxf_parse.parse(data).summary(), ensure_ascii=False)
    assert m["dxf_text"] not in summary and m["dxf_file"] not in summary
    assert set(json.loads(summary)) == {
        "sha256",
        "rule_version",
        "parser_version",
        "dxf_version",
        "insunits_code",
        "source_unit",
        "entity_count",
        "red_seed_count",
        "candidate_count",
        "member_counts",
        "warnings",
        "candidate_warnings",
        "fingerprint",
    }
