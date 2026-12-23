"""PHASE_06 / 06.7 Security & Ops regressions. Synthetic world only (``phase06_world``, «داده ساختگی»).

* REV-0661 (P2, 06.6 review): on the HTTP path the give-up record of the Rahkaran import retries (audit
  FAILED + ``platform.integration.import_failed``) survives the 503: it travels on the exception and is
  written by its own unit of work after the request transaction rolled back - exactly one committed failure
  row, the freshness queue shows ``IMPORT_FAILED`` and ``job_status`` ``RAHKARAN_IMPORT_FAILED``; a retry with
  the same Idempotency-Key after the cause is gone imports the file. A nested wrapper records it once; a
  permanent (non-transient) failure is recorded the same way and its original error propagates.
* REV-0662 (P3): inside an outer transaction a serialization failure (40001) gives up at once (no backoff, one
  attempt); at top level it is retried; a nested deadlock (40P01) is still retried in savepoints (06.6 test).
* Job monitoring (06.6 left open): the ``warehouse_inputs`` block of ``job_status`` - undelivered / retrying /
  dead-letter counts of the warehouse consumer's upstream events, lost inputs, open input needs, the Rahkaran
  import give-ups (since the last success, per error code in 24 h, attempts of the last one); reasons
  ``WAREHOUSE_INPUT_LOST`` / ``WAREHOUSE_INPUT_BACKLOG`` / ``RAHKARAN_IMPORT_FAILED``; counts, ages, attempts
  and machine codes only (no id, hash, item code or label).
* The ops scripts and grants cover migrations 0051-0059 (06.7: the 0058 tables were missing from
  ``grants.sql`` / ``roles_check.sh``).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import re
import uuid
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.db import OperationalError, transaction
from django.db.models.functions import Now

from platform_core.devtools.engine_fixtures import ensure_migration_seeds
from platform_core.devtools.phase01_factories import document, revision, stored_object
from platform_core.documents.models import DocumentRevision
from platform_core.engine.context import db_now
from platform_core.engine.errors import DependencyUnavailable
from platform_core.engine.outbox import OutboxPolicy
from platform_core.integration import dispatcher
from platform_core.integration import imports as im
from platform_core.integration import phase06_import as imp
from platform_core.integration.models import ImportBatch
from platform_core.integration.phase06_models import ImportProfileRevision
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.ops import monitoring
from platform_core.ops.monitoring import warehouse_inputs_health, warehouse_inputs_verdict
from platform_core.warehouse import integration as integ
from platform_core.warehouse.integration_models import WarehouseInputSignal

from . import openapi_contract as oc
from . import phase06_world as w
from .phase01_api import code, idem, post, session_client
from .phase06_world import People
from .test_phase06_integration import _approved_profile, _serial_cancelled, _transient, _workbook

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
REPO = Path(__file__).resolve().parents[3]
FAILED_EVENT = "platform.integration.import_failed"
FAILED_AUDIT = "platform.integration.import.failed"
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
SHA_RE = re.compile(r"[0-9a-f]{64}")


@pytest.fixture
def p() -> People:
    ensure_migration_seeds()  # an earlier transactional flush removed the seeded rows
    w.catalogue()
    return w.people()


class _Serialization(Exception):
    sqlstate = "40001"  # serialization_failure


def _serialization() -> OperationalError:
    exc = OperationalError("SYNTHETIC serialization failure")
    exc.__cause__ = _Serialization()
    return exc


def _failures() -> tuple[int, int]:
    return (
        OutboxEvent.objects.filter(event_type=FAILED_EVENT).count(),
        AuditEvent.objects.filter(action=FAILED_AUDIT, outcome="FAILED").count(),
    )


def _job_status() -> dict[str, Any]:
    out = io.StringIO()
    call_command("job_status", "--json", stdout=out)
    body: dict[str, Any] = json.loads(out.getvalue())
    return body


def _no_sleep(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The retry function's default ``sleep`` (bound at definition) replaced by a recorder."""
    slept: list[float] = []
    defaults = dict(imp.import_stock_workbook_with_retry.__kwdefaults__ or {})
    defaults["sleep"] = slept.append
    monkeypatch.setattr(imp.import_stock_workbook_with_retry, "__kwdefaults__", defaults)
    return slept


def _http_batch(p: People, monkeypatch: pytest.MonkeyPatch, content: bytes) -> dict[str, Any]:
    """A CLEAN synthetic xlsx document of the data officer and the createImportBatch body for it."""
    from platform_core.api.phase06 import import_views

    known_rev = ImportProfileRevision.objects.filter(status="APPROVED").order_by("-created_at").first()
    assert known_rev is not None
    sha = hashlib.sha256(content).hexdigest()
    doc = revision(
        document(p.dio.user),
        p.dio.user,
        obj=stored_object(sha256=sha, size=len(content)),
        upload_type_id="xlsx",
        original_name="syn.xlsx",
    )
    DocumentRevision.objects.filter(pk=doc.pk).update(
        scan_status="CLEAN", scanned_at=Now(), scanner_version="s"
    )
    monkeypatch.setattr(import_views, "load_document_bytes", lambda _rev: content)
    return {
        "import_profile_revision_id": str(known_rev.pk),
        "document_revision_id": str(doc.pk),
        "expected_sha256": sha,
        "source_as_of": "2030-01-05T06:00:00Z",
    }


# ------------------------------------------------------------------------------------------- REV-0661
def test_http_503_leaves_exactly_one_committed_import_failure_and_the_queue_shows_it(
    p: People, monkeypatch: pytest.MonkeyPatch
) -> None:
    known, unit = w.stock_material()
    _approved_profile(p, unit.code)
    data = _http_batch(p, monkeypatch, _workbook(known))
    slept = _no_sleep(monkeypatch)
    real = imp.import_stock_workbook
    calls = {"n": 0}

    def always(*_a: Any, **_k: Any) -> Any:
        calls["n"] += 1
        raise _transient()  # 40P01 on every attempt

    monkeypatch.setattr(imp, "import_stock_workbook", always)
    assert _failures() == (0, 0)
    B = "/integration/import-batches"
    key = idem()
    dio = session_client(p.dio.user)
    r = post(dio, B, data, **key)
    assert r.status_code == 503 and code(r) == "DEPENDENCY_UNAVAILABLE", (r.status_code, r.content[:300])
    oc.validate_response(B, "post", r)
    pol = im.APPLY_RETRY_POLICY
    assert calls["n"] == pol.max_attempts and len(slept) == pol.max_attempts - 1  # savepoint retries
    # exactly one committed failure row (audit FAILED + event), nothing of the import itself
    assert _failures() == (1, 1)
    (ev,) = OutboxEvent.objects.filter(event_type=FAILED_EVENT)
    assert ev.payload == {
        "source_code": "rahkaran_excel",
        "sha256": data["expected_sha256"],
        "attempts": pol.max_attempts,
        "error_code": "SQLSTATE_40P01",
    }
    assert ev.request_id is not None and ev.actor_id == p.dio.user.pk
    assert not ImportBatch.objects.filter(source__code="rahkaran_excel").exists()
    q = integ.rahkaran_queue()
    assert "IMPORT_FAILED" in q["attention"] and q["import"]["failures_since_success"] == 1
    status = _job_status()
    assert "RAHKARAN_IMPORT_FAILED" in status["reasons"] and status["verdict"] == "warn"
    block = status["warehouse_inputs"]["import"]
    assert block["failures_since_success"] == 1 and block["last_failed_attempts"] == pol.max_attempts
    assert block["failures_24h"] == {"SQLSTATE_40P01": 1}
    # the cause is gone: the client retries with the SAME key -> the file is imported, no new failure row
    monkeypatch.setattr(imp, "import_stock_workbook", real)
    r = post(dio, B, data, **key)
    assert r.status_code == 201, r.content[:300]
    assert _failures() == (1, 1)
    assert integ.rahkaran_queue()["import"]["failures_since_success"] == 0
    assert "RAHKARAN_IMPORT_FAILED" not in _job_status()["reasons"]


def test_a_nested_permanent_failure_is_recorded_once_after_the_rollback(
    p: People, monkeypatch: pytest.MonkeyPatch
) -> None:
    known, unit = w.stock_material()
    prof = _approved_profile(p, unit.code)

    def broken(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("SYNTHETIC permanent failure")

    monkeypatch.setattr(imp, "import_stock_workbook", broken)
    slept: list[float] = []
    with pytest.raises(RuntimeError, match="SYNTHETIC"), imp.import_failure_survives():
        with imp.import_failure_survives(), transaction.atomic():  # an inner wrapper: still nested
            imp.import_stock_workbook_with_retry(
                p.dio.caller, prof.pk, content=_workbook(known), original_name="s.xlsx", source_as_of=w.T0,
                sleep=slept.append,
            )  # fmt: skip
    assert slept == []  # a permanent error is never retried
    assert _failures() == (1, 1)
    (ev,) = OutboxEvent.objects.filter(event_type=FAILED_EVENT)
    assert (ev.payload["attempts"], ev.payload["error_code"]) == (1, "RUNTIME_ERROR")
    # outside any transaction the record is committed by the retry function itself (engine / job path)
    with pytest.raises(RuntimeError):
        imp.import_stock_workbook_with_retry(
            p.dio.caller, prof.pk, content=_workbook(known), original_name="s.xlsx", source_as_of=w.T0,
            sleep=slept.append,
        )  # fmt: skip
    assert _failures() == (2, 2)


def test_import_views_wrap_the_request_transaction() -> None:
    from platform_core.api.phase06 import import_views

    src = Path(import_views.__file__).read_text(encoding="utf-8")
    assert "with imp.import_failure_survives():\n            return write(self, run)" in src
    doc = imp.__doc__ or ""
    assert "REV-0661" in doc and "a separate unit of work records" not in doc


# ------------------------------------------------------------------------------------------- REV-0662
def test_a_serialization_failure_is_not_retried_inside_an_outer_transaction(
    p: People, monkeypatch: pytest.MonkeyPatch
) -> None:
    known, unit = w.stock_material()
    prof = _approved_profile(p, unit.code)
    calls = {"n": 0}

    def serial(*_a: Any, **_k: Any) -> Any:
        calls["n"] += 1
        raise _serialization()

    monkeypatch.setattr(imp, "import_stock_workbook", serial)
    slept: list[float] = []
    with pytest.raises(DependencyUnavailable) as exc, imp.import_failure_survives():
        with transaction.atomic():
            assert imp.in_outer_transaction()
            imp.import_stock_workbook_with_retry(
                p.dio.caller, prof.pk, content=_workbook(known), original_name="s.xlsx", source_as_of=w.T0,
                sleep=slept.append,
            )  # fmt: skip
    assert (calls["n"], slept) == (1, [])  # gave up at once: the outer snapshot cannot change
    assert imp.pending_import_failure(exc.value) is None  # recorded (and removed) by the wrapper
    (ev,) = OutboxEvent.objects.filter(event_type=FAILED_EVENT)
    assert (ev.payload["attempts"], ev.payload["error_code"]) == (1, "SQLSTATE_40001")
    # at top level (no outer transaction) the same failure IS retried with backoff
    calls["n"] = 0
    assert not imp.in_outer_transaction()
    with pytest.raises(DependencyUnavailable):
        imp.import_stock_workbook_with_retry(
            p.dio.caller, prof.pk, content=_workbook(known), original_name="s.xlsx", source_as_of=w.T0,
            sleep=slept.append,
        )  # fmt: skip
    pol = im.APPLY_RETRY_POLICY
    assert calls["n"] == pol.max_attempts and len(slept) == pol.max_attempts - 1
    assert imp.NOT_RETRIED_WHEN_NESTED == frozenset({"40001"})


# ----------------------------------------------------------------------------- job monitoring (06.6 gap)
WAREHOUSE_KEYS = {
    "consumer",
    "undelivered",
    "retrying",
    "max_attempts_retrying",
    "dead_letters",
    "lost_inputs",
    "oldest_undelivered_age_seconds",
    "backlog_warn_seconds",
    "open_input_needs",
    "delivery_failed_needs",
    "last_signal_at",
    "import",
}
IMPORT_KEYS = {
    "source_code",
    "failures_since_success",
    "failures_24h",
    "last_failed_at",
    "last_failed_attempts",
    "last_success_at",
    "retry_max_attempts",
}


def test_warehouse_inputs_block_reports_retries_dead_letters_and_lost_inputs(
    p: People, monkeypatch: pytest.MonkeyPatch
) -> None:
    idle = _job_status()
    assert set(idle["warehouse_inputs"]) == WAREHOUSE_KEYS
    assert set(idle["warehouse_inputs"]["import"]) == IMPORT_KEYS
    assert idle["warehouse_inputs"]["consumer"] == "warehouse.material_inputs"
    assert not {"WAREHOUSE_INPUT_LOST", "WAREHOUSE_INPUT_BACKLOG", "RAHKARAN_IMPORT_FAILED"} & set(
        idle["reasons"]
    )

    def boom(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("SYNTHETIC failure")

    monkeypatch.setattr(integ, "targets", boom)
    # a failing delivery with retries left: FAILED (will retry), attempts counted
    ev = _serial_cancelled(uuid.uuid4())
    retry = OutboxPolicy(max_attempts=5, base_delay=dt.timedelta(hours=1), max_delay=dt.timedelta(hours=2))
    dispatcher.drain(policy=retry)
    assert OutboxEvent.objects.get(event_id=ev).delivery_status == "FAILED"
    h = warehouse_inputs_health()
    assert (h.undelivered, h.retrying, h.max_attempts_retrying, h.dead_letters) == (1, 1, 1, 0)
    # the dispatcher stops: twenty minutes later the oldest undelivered input is a backlog
    later = db_now() + dt.timedelta(minutes=20)
    assert "WAREHOUSE_INPUT_BACKLOG" in warehouse_inputs_verdict(warehouse_inputs_health(now=later))
    assert "WAREHOUSE_INPUT_BACKLOG" not in warehouse_inputs_verdict(h)
    # the last attempt fails: dead letter, the compensation records the lost input + a GLOBAL need
    OutboxEvent.objects.filter(event_id=ev).update(next_attempt_at=Now())
    last = OutboxPolicy(
        max_attempts=2, base_delay=dt.timedelta(milliseconds=1), max_delay=dt.timedelta(seconds=1)
    )
    assert dispatcher.drain(policy=last).dead_lettered == 1
    h = warehouse_inputs_health()
    assert (h.retrying, h.dead_letters, h.lost_inputs, h.delivery_failed_needs) == (0, 1, 1, 1)
    assert WarehouseInputSignal.objects.filter(source_event_id=ev, delivery="DEAD_LETTERED").count() == 1
    status = _job_status()
    assert "WAREHOUSE_INPUT_LOST" in status["reasons"]
    block = status["warehouse_inputs"]
    assert (block["dead_letters"], block["lost_inputs"], block["open_input_needs"]) == (1, 1, 1)
    # counts, ages, attempts and codes only: no id, no hash, no label
    text = io.StringIO()
    call_command("job_status", stdout=text)
    line = next(x for x in text.getvalue().splitlines() if x.startswith("warehouse_inputs:"))
    assert "lost_inputs=1" in line and "dead_letters=1" in line
    blob = json.dumps(block) + line
    assert not UUID_RE.search(blob) and not SHA_RE.search(blob)


def test_warehouse_inputs_health_counts_on_the_given_database(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    real = integ.lost_inputs

    def spy(using: str = "default") -> int:
        seen.append(using)
        return real(using)

    monkeypatch.setattr(integ, "lost_inputs", spy)
    warehouse_inputs_health(using="default")
    assert seen == ["default"]
    src = Path(monitoring.__file__).read_text(encoding="utf-8")
    assert "lost_inputs=wi.lost_inputs(using)" in src
    body = src[src.index("def warehouse_inputs_health") : src.index("def warehouse_inputs_verdict")]
    assert ".objects.using(using)" in body and "objects.filter(" not in body.replace(
        ".using(using).filter(", ""
    )
    fam = monitoring.event_families()
    for family in ("warehouse", "qa", "supply", "platform.integration"):
        assert family in fam, family


# ----------------------------------------------------------------------------------- ops artefacts
def test_ops_scripts_cover_the_phase06_migrations() -> None:
    grants = (REPO / "ops" / "db" / "grants.sql").read_text(encoding="utf-8")
    assert re.search(r"REVOKE UPDATE, DELETE ON warehouse_input_signal FROM", grants)
    assert re.search(r"REVOKE DELETE ON warehouse_input_need FROM", grants)
    roles = (REPO / "ops" / "db" / "roles_check.sh").read_text(encoding="utf-8")
    assert "warehouse_input_need" in roles and "warehouse_input_signal" in roles
    assert "seed_phase06" in roles
    drill = (REPO / "ops" / "backup" / "drill.sh").read_text(encoding="utf-8")
    assert "drill_verify_phase06.py" in drill and "0051-0059" in drill
    rehearsal = (REPO / "ops" / "backup" / "rollback_rehearsal.sh").read_text(encoding="utf-8")
    for marker in (
        "scenario K",
        "scenario L",
        "PHASE06_INTEGRATION_ROLLBACK_REFUSED",
        "PHASE06_ROLLBACK_REFUSED",
    ):
        assert marker in rehearsal, marker
