#!/usr/bin/env python3
"""Seed SYNTHETIC, clearly labelled rows for the backup/restore drill (ops/backup/drill.sh).

Refuses to run unless the connected database name starts with ``aleekhan_drill_`` or
``test_aleekhan_drill_`` and ``ALEEKHAN_ENV`` is ``dev`` or ``test`` - it can never write
into a real database.
Every row of the PHASE_00 part goes through the platform write
path (unit of work: audit + outbox; import batch -> staging -> validate; conflict queue), so the drill also
exercises triggers and constraints on restore.

PHASE_01 / 01.7: also one labelled row set in the PHASE_01 tables (migrations 0007-0018): a synthetic user
with a credential (random password, never printed or stored anywhere else), org unit + position +
holder, an ``employee`` role assignment, a work task, an approval request, a document with a stored object
and a revision
(metadata only, no bytes), job runs of two housekeeping jobs (lifecycle + audit integrity run) and one outbox
event in the 0018 state DISCARDED - so the drill proves those tables, their triggers and the audit hash chain
survive dump and restore.

PHASE_02 / 02.7: also a labelled PHASE_02 row set (migrations 0019-0028), written through the PHASE_02 engine
and the Planning import (synthetic people and catalogue from ``platform_core.devtools``, not the test package
since 02.8 REV-0275; «ساختگی» / ``9x`` segments): two confirmed orders (serials from the gapless counter,
serial snapshots, order versions), one released, one applied quantity change request (new version +
snapshot), customer / order / change-request
numbers (``platform_number_counter``), an APPLIED Planning import of a tiny synthetic workbook (staging rows,
legacy codes, conflict items) and one Planning batch whose apply FAILED (``batch_apply_failed``, still
VALIDATED) - so the drill proves the PHASE_02 tables, counters and the commit-time invariants survive dump and
restore (``ops/backup/drill_verify_phase02.py``). ``DRILL_SKIP_PHASE02=1`` leaves them out (the PHASE_01
rollback rehearsal down to 0010).

PHASE_03 / 03.7: also a labelled PHASE_03 row set (migrations 0030-0038), through the PHASE_03 engine and the
server-side readers (synthetic workbooks / drawings from ``platform_core.devtools``, written to a temporary
directory outside the repository and deleted at once): an APPLIED die-tracker import (register rows with row
number + formula flag, supply log, LEGACY code registry), a cliche book import with one conflicting code
(DISPUTED variants + one conflict), an ACTIVE die-code rule whose golden run read an APPLIED tracker batch
(0037), two DXF extraction runs executed by the job runner (one SUCCEEDED with candidates, one FAILED) and the
FAILED one re-queued as attempt 2 (DEC-073 (a), 0038) - so the drill proves the PHASE_03 tables, the attempt
chain and the all-or-nothing publication survive dump and restore (``ops/backup/drill_verify_phase03.py``).
``DRILL_SKIP_PHASE03=1`` leaves them out; ``DRILL_SKIP_PHASE03_RETRY=1`` leaves out only the attempt 2 (the
rollback rehearsal of 0038, which is refused BY DESIGN once a second attempt exists).

PHASE_04 / 04.7: also a labelled PHASE_04 row set (migrations 0039-0045), through the PHASE_04 engine
(``platform_core.devtools.phase04_engine.seed_phase04``; synthetic workbooks in a temporary directory outside
the repository, deleted at once): an APPLIED Rahkaran item list import (DEC-076 (a)), an APPROVED multilevel
BOM, an APPROVED OPC revision with dependencies, a time study with raw observations and a correction
(append-only), and a legacy BOM workbook read by the dry-run job (``bom_import_dry_run``) with a PROPOSED
column map - so the drill proves the PHASE_04 tables, the 0040 / 0043 / 0044 guards and the 0045 column map
survive dump and restore (``ops/backup/drill_verify_phase04.py``). ``DRILL_SKIP_PHASE04=1`` leaves them out
(scenarios A-F of the rollback rehearsal); ``DRILL_SKIP_PHASE04_MAP=1`` stages the legacy BOM workbook without
a dry run (no column map: the 0045 reverse is allowed) and ``DRILL_SKIP_PHASE04_V40_ROLES=1`` records the
observations as the study owner (``engineering_officer``) so no user holds a matrix v4.0 role - the rollback
rehearsal scenario H then stops BY DESIGN at 0043 (BOM / OPC / study numbers drawn from the 0043 counter
kinds).

PHASE_05 / 05.7: also a labelled PHASE_05 row set (migrations 0046-0050), through the PHASE_05 engine
(``platform_core.devtools.phase05_engine.seed_phase05``): a released synthetic order, an approved / released
OPC with published synthetic standards, a line with an APPROVED calendar, a roster entry with a shift
assignment and an approved skill, a machine, a program version with a forecast line, a COMMIT_CANDIDATE run
solved by the worker entry, approved by a second person and applied (COMMITTED schedule version, TENTATIVE
commitments), a planned absence, a planned service downtime, and the planning input signals + one OPEN
repair need of the 05.6 consumer (the outbox is drained). ``DRILL_SKIP_PHASE05=1`` leaves them out
(scenarios A-H of the rollback rehearsal); ``DRILL_SKIP_PHASE05_SIGNALS=1`` does not drain the outbox (the
0050 tables stay empty: the 0050 reverse is allowed) and ``DRILL_SKIP_PHASE05_V50_ROLES=1`` gives nobody a
role created by matrix v5.0 (the run is approved by ``owner_admin``): the rollback rehearsal scenario J then
reverses 0050 and 0049 and stops BY DESIGN at 0048 (PHASE_05 rows exist).

PHASE_06 / 06.7: also a labelled PHASE_06 row set (migrations 0051-0059,
``platform_core.devtools.phase06_engine.seed_phase06``): an APPLIED synthetic item import, an approved
import profile (maker != checker), a synthetic Rahkaran stock workbook imported through the 06.6 retry path
(VALIDATED batch, raw cells without the price column, staging rows, a STAGED snapshot, a conflict item), a
location tree created through the engine, two received lots, a move, a QA hold, a blind cycle count approved
by another person (COUNT_ADJUSTMENT entry) and the warehouse input signals of the 06.6 consumer (the outbox
is drained). ``DRILL_SKIP_PHASE06=1`` leaves them out (scenarios A-J of the rollback rehearsal);
``DRILL_SKIP_PHASE06_SIGNALS=1`` does not drain the outbox and ``DRILL_SKIP_PHASE06_V60_ROLES=1`` writes
builder rows only (no v6.0 role holder): scenario L then stops BY DESIGN at 0053 (PHASE_06 rows exist).
``DRILL_WAREHOUSE_CONSUMER=0`` drains the outbox of the PHASE_05 seed without the 06.6 warehouse consumer
(the rehearsal scenarios of PHASE_05 and older roll back below 0058, as on a system on which the PHASE_06
consumer never ran).

PHASE_09 / 09.7: also a labelled PHASE_09 row set (migrations 0900-0910,
``platform_core.devtools.phase09_factories.seed_phase09``) with the PHASE_07 / PHASE_08 rows under it (a QC
release needs production and an inspection): sales documents and shipments, receipts with a discrepancy,
moves, two approved counts, a serial delivered with refusals and returns until it is closed, and a serial
with pieces at the customer (masked name of the receiver) and pieces picked. **Builder rows, not the engine**:
nobody has a permission of PHASE_09 before the matrix, so no command can run here and these rows have no audit
and no outbox event. Every trigger and every check at commit runs. ``DRILL_SKIP_PHASE09=1`` leaves them out
(scenarios A-L of the rollback rehearsal), ``DRILL_SKIP_PHASE09_DELIVERY=1`` seeds only documents and stock
(scenario N).

Usage: python ops/backup/drill_seed.py [N]   (N = number of audit/outbox pairs and staging rows, default 200)
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
import uuid
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

BACKEND = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "aleekhan.settings")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.db import connection  # noqa: E402

from platform_core.engine.context import Actor, RequestContext  # noqa: E402
from platform_core.engine.uow import unit_of_work  # noqa: E402
from platform_core.integration import conflicts as cf  # noqa: E402
from platform_core.integration import imports as im  # noqa: E402
from platform_core.integration.models import IntegrationSource  # noqa: E402

LABEL = "synthetic_drill"


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    name = str(connection.settings_dict.get("NAME") or "")
    allowed = name.startswith(("aleekhan_drill_", "test_aleekhan_drill_"))
    if not allowed or settings.ALEEKHAN_ENV not in {"dev", "test"}:
        print(
            "drill_seed: refused (database must be [test_]aleekhan_drill_* and ALEEKHAN_ENV dev/test)",
            file=sys.stderr,
        )
        return 2
    ctx = RequestContext(Actor.system(), request_id=uuid.uuid4())
    for i in range(n):
        with unit_of_work(ctx) as uow:
            uow.audit(
                action="platform.ops.drill_seed", resource_type="platform.synthetic", resource_id=f"d{i}"
            )
            uow.emit(
                # 01.6: uncatalogued types are refused; dev/test accept only the synthetic namespace
                event_type="platform.synthetic.drill_seeded",
                aggregate_type="platform.synthetic",
                aggregate_id=f"d{i}",
                aggregate_version=1,
                payload={"label": LABEL, "i": i},
            )
    source = IntegrationSource.objects.create(
        code=f"{LABEL}_{uuid.uuid4().hex[:8]}",
        name_fa="منبع ساختگی تمرین بازیابی",
        kind="EXCEL_FILE",
        policy_decision_id="DEC-016",
        staleness_threshold=timedelta(hours=24),
    )
    batch = im.receive_file(
        ctx,
        source_code=source.code,
        content=f"SYNTHETIC drill file {uuid.uuid4()}".encode(),
        original_name="drill.xlsx",
    ).batch
    rows = [
        im.StagingInput(i + 1, {"label": LABEL, "row": i, "code": f"{i:014d}"}, "DRILL") for i in range(n)
    ]
    im.stage_rows(ctx, batch.id, rows)
    im.validate_batch(ctx, batch.id)
    cf.raise_conflict(
        ctx, source_code=source.code, kind="synthetic_drill", key="k1", details={"label": LABEL}
    )
    phase01 = seed_phase01()
    phase02 = 0 if os.environ.get("DRILL_SKIP_PHASE02", "") == "1" else seed_phase02()
    phase03 = 0 if os.environ.get("DRILL_SKIP_PHASE03", "") == "1" else seed_phase03()
    phase04 = {} if os.environ.get("DRILL_SKIP_PHASE04", "") == "1" else seed_phase04()
    with warehouse_consumer(os.environ.get("DRILL_WAREHOUSE_CONSUMER", "1") != "0"):
        phase05 = {} if os.environ.get("DRILL_SKIP_PHASE05", "") == "1" else seed_phase05()
    phase06 = {} if os.environ.get("DRILL_SKIP_PHASE06", "") == "1" else seed_phase06()
    phase09 = {} if os.environ.get("DRILL_SKIP_PHASE09", "") == "1" else seed_phase09()
    print(
        f"drill_seed: seeded n={n} source={source.code} phase01_rows={phase01} phase02_rows={phase02} "
        f"phase03_runs={phase03} phase04={json.dumps(phase04, sort_keys=True)} "
        f"phase05={json.dumps(phase05, sort_keys=True)} phase06={json.dumps(phase06, sort_keys=True)} "
        f"phase09={json.dumps(phase09, sort_keys=True)}"
    )
    return 0


def seed_phase01() -> int:
    """One labelled row set in the PHASE_01 tables (see the module docstring). Returns the rows written."""
    import hashlib
    import secrets

    from django.utils import timezone

    from platform_core.documents.models import Document, DocumentRevision, StoredObject
    from platform_core.identity.models import Credential, Role, RoleAssignment, User
    from platform_core.identity.passwords import hash_password
    from platform_core.jobs.service import run_job
    from platform_core.models import OutboxEvent
    from platform_core.org.models import OrgUnit, Position, PositionAssignment
    from platform_core.schema_common import SYNTHETIC_LABEL
    from platform_core.workflow.models import ApprovalRequest, WorkTask

    tag = uuid.uuid4().hex[:8]
    now = timezone.now()
    who = User.objects.create(
        username=f"syn.drill.{tag}",
        display_name=f"کاربر ساختگی تمرین ({SYNTHETIC_LABEL})",
        account_kind="PERSON",
        network_policy="ANY_WITH_MFA_OUTSIDE",
        provenance="SEED_SYNTHETIC",
    )
    Credential.objects.create(
        user=who,
        password_hash=hash_password(secrets.token_urlsafe(18) + "-Aa1!"),  # random, never printed
        set_at=now - timedelta(seconds=5),
        expires_at=now + timedelta(days=90),
    )
    unit = OrgUnit.objects.create(
        code=f"syn_drill_{tag}",
        name_fa=f"واحد ساختگی تمرین ({SYNTHETIC_LABEL})",
        unit_type_id="COMPANY",
        provenance="SEED_SYNTHETIC",
    )
    pos = Position.objects.create(
        unit=unit,
        code=f"syn_drill_pos_{tag}",
        title_fa=f"سمت ساختگی تمرین ({SYNTHETIC_LABEL})",
        provenance="SEED_SYNTHETIC",
    )
    PositionAssignment.objects.create(position=pos, user=who, kind="PRIMARY", reason=LABEL)
    RoleAssignment.objects.create(
        user=who,
        role=Role.objects.get(code="employee"),
        scope_kind="GLOBAL",
        status="ACTIVE",
        granted_by=who,  # self-grant of a BUSINESS role without business approval (synthetic drill row)
        granted_via="ADMIN",
        self_assignment=True,
        reason=LABEL,
    )
    WorkTask.objects.create(
        subject=f"کار ساختگی تمرین ({LABEL})", assignee_kind="USER", assignee_user=who, created_by=who
    )
    ApprovalRequest.objects.create(
        action_id="platform.document.approve",
        resource_type="document_revision",
        resource_id=str(uuid.uuid4()),
        resource_revision=1,
        requested_by=who,
        requested_at=now,
        expires_at=now + timedelta(days=30),
    )
    obj = StoredObject.objects.create(
        storage_key=secrets.token_urlsafe(32)[:43],
        volume="drill_volume",
        size_bytes=1024,
        sha256=hashlib.sha256(LABEL.encode()).hexdigest(),
        encryption_scheme="ENCRYPTED_VOLUME",
        key_ref="drill-key-1",
    )
    doc = Document.objects.create(
        document_type="syn_drawing", title_fa=f"سند ساختگی ({LABEL})", sensitivity="S1", created_by=who
    )
    DocumentRevision.objects.create(
        document=doc,
        revision_no=1,
        stored_object=obj,
        upload_type_id="pdf",
        sha256=obj.sha256,
        size_bytes=obj.size_bytes,
        original_name="drill.pdf",
        uploaded_by=who,
    )
    # DRILL_SKIP_JOB_RUNS=1 (rollback rehearsal scenario A): no housekeeping job runs - a run of a 0011 job
    # type blocks the reverse of 0011 by design (PROTECT FK, migration 0011 docstring item 3)
    skip_runs = os.environ.get("DRILL_SKIP_JOB_RUNS", "") == "1"
    runs = [] if skip_runs else [run_job("audit_integrity_check"), run_job("document_orphan_cleanup")]
    dead = OutboxEvent.objects.create(
        event_type="platform.synthetic.drill_seeded",
        aggregate_type="platform.synthetic",
        aggregate_id=f"drill-discard-{tag}",
        aggregate_version=1,
        actor_type="SYSTEM",
        payload={"label": f"{LABEL}_discarded"},
        delivery_status="DEAD_LETTER",
    )
    OutboxEvent.objects.filter(pk=dead.pk).update(delivery_status="DISCARDED", discarded_at=now)
    return 11 + len(runs)


def seed_phase02() -> int:
    """One labelled PHASE_02 row set (see the module docstring). Returns the number of serials allocated."""
    import tempfile

    from platform_core.devtools import phase02_engine as e
    from platform_core.devtools.planning_workbook import base_sheets, sha, write_workbook
    from platform_core.integration.imports import apply_batch_with_retry
    from platform_core.product_identity import planning_import as pi
    from platform_core.product_identity.master import create_customer
    from platform_core.product_identity.models import Serial

    p = e.people()
    # customers through the engine: their CU- numbers are drawn from platform_number_counter like SO- / CR-
    customers = [
        create_customer(p.co.caller, display_name_fa=f"مشتری ساختگی تمرین {i} ({LABEL})") for i in (1, 2)
    ]
    first = e.confirmed_order(p.co, p.po, lines=3, customer=customers[0])
    e.released_order(p.co, p.po2, lines=2, customer=customers[1])
    line = e.live_lines(first)[0]
    e.applied(p, first, "QTY_CHANGE", [{"line_id": str(line.pk), "quantity": 12}])
    with tempfile.TemporaryDirectory() as tmp:  # outside the repository; deleted at once
        wb = write_workbook(Path(tmp) / "synthetic-drill-planning.xlsm", base_sheets())
        pi.import_planning_workbook(wb, expected_sha256=sha(wb), layout=pi.Layout(codding_code_col="K"))
    ctx = RequestContext(Actor.system(), request_id=uuid.uuid4())
    failing = im.receive_file(
        ctx,
        source_code=pi.SOURCE_CODE,
        content=f"SYNTHETIC drill {uuid.uuid4()}".encode(),
        original_name="f.xlsm",
    ).batch
    im.stage_rows(ctx, failing.id, [im.StagingInput(1, {"part": "synthetic", "label": LABEL}, "SYN")])
    im.validate_batch(ctx, failing.id)

    def broken(uow: object, batch: object) -> im.ApplyOutcome:
        raise ValueError("synthetic drill apply failure")

    try:
        apply_batch_with_retry(ctx, failing.id, applier=broken, sleep=lambda _s: None)
    except ValueError:
        pass  # recorded as batch_apply_failed; the batch stays VALIDATED (rollback)
    return Serial.objects.count()


def seed_phase03() -> int:
    """One labelled PHASE_03 row set (see the module docstring). Returns the number of extraction runs."""
    import tempfile

    from platform_core.devtools import phase03_factories as f3
    from platform_core.devtools.phase02_engine import holder
    from platform_core.devtools.phase02_factories import product_type
    from platform_core.devtools.phase03_drawings import dxf_revision, loader_for, synthetic_drawing
    from platform_core.devtools.phase03_workbooks import RegisterRow, sha, write_cliche_book, write_tracker
    from platform_core.engineering import cliche_import, dxf, dxf_jobs, tracker_import
    from platform_core.engineering.models import DxfExtractionRun

    engo, enga, enga2 = (
        holder("engineering_officer"),
        holder("engineering_approver"),
        holder("engineering_approver"),
    )
    with tempfile.TemporaryDirectory() as tmp:  # outside the repository; deleted at once
        register = [
            RegisterRow(
                f"{p:04d}", f"تیغه ساختگی تمرین {p}-{s}", code=f"999991{p:04d}01{s:02d}", formula=s == 1
            )
            for p in (1, 2, 3)
            for s in (1, 2)
        ]
        supply = [{"کد": "0001", "نوع محصول": "کفش", "تامین کننده": "تامین ساختگی", "وضعیت": "ok"}]
        tracker = write_tracker(Path(tmp) / "drill-tracker.xlsx", register, supply=supply)
        assert (
            tracker_import.import_tracker_workbook(tracker, expected_sha256=sha(tracker)).status == "APPLIED"
        )
        book = write_cliche_book(
            Path(tmp) / "drill-cliche.xlsx",
            [
                {
                    "ردیف": 1,
                    "برند": f"برند ساختگی ({LABEL})",
                    "کد کلیشه": "SYN-DRILL-1",
                    "طول cm": 10,
                    "عرض cm": 5,
                },
                {
                    "ردیف": 2,
                    "برند": f"برند ساختگی ({LABEL})",
                    "کد کلیشه": "SYN-DRILL-2",
                    "طول cm": 10,
                    "عرض cm": 5,
                },
                {
                    "ردیف": 3,
                    "برند": f"برند ساختگی ({LABEL})",
                    "کد کلیشه": "SYN-DRILL-2",
                    "طول cm": 12,
                    "عرض cm": 5,
                },
            ],
        )
        assert cliche_import.import_cliche_workbook(book, expected_sha256=sha(book)).status == "APPLIED"
        f3.activate_golden_rule(enga.caller, enga2.caller, product_type(), "07", tmp)
    good, bad = synthetic_drawing(3), synthetic_drawing(1, seed=7)
    for data, name in ((good, "drill-ok.dxf"), (bad, "drill-failing.dxf")):
        art = dxf.register_dxf_artifact(
            engo.caller,
            document_revision_id=dxf_revision(engo.user, data, name=name).pk,
            purpose="DIE",
            loader=loader_for(data),
        )[0]
        dxf.start_extraction(engo.caller, art.pk)
    # the runner reads the "good" bytes for both: the second run fails SOURCE_HASH_MISMATCH
    # (nothing published)
    stats = dxf_jobs.run_queued(loader=loader_for(good), sleep=lambda _s: None)
    assert (stats.succeeded, stats.failed) == (1, 1), stats
    if os.environ.get("DRILL_SKIP_PHASE03_RETRY", "") != "1":
        failed = DxfExtractionRun.objects.get(state="FAILED")
        dxf.retry_extraction(enga.caller, failed.pk, expected_version=failed.row_version)
    return DxfExtractionRun.objects.count()


def seed_phase04() -> dict[str, int]:
    """One labelled PHASE_04 row set through the engine (see the module docstring). Returns counts only."""
    import tempfile

    from platform_core.devtools.phase04_engine import seed_phase04 as seed

    with tempfile.TemporaryDirectory() as tmp:  # outside the repository; deleted at once
        return seed(
            Path(tmp),
            column_map=os.environ.get("DRILL_SKIP_PHASE04_MAP", "") != "1",
            v40_roles=os.environ.get("DRILL_SKIP_PHASE04_V40_ROLES", "") != "1",
        )


def seed_phase05() -> dict[str, int]:
    """One labelled PHASE_05 row set through the engine (see the module docstring). Returns counts only."""
    from platform_core.devtools.phase05_engine import seed_phase05 as seed

    return seed(
        signals=os.environ.get("DRILL_SKIP_PHASE05_SIGNALS", "") != "1",
        v50_roles=os.environ.get("DRILL_SKIP_PHASE05_V50_ROLES", "") != "1",
    )


def seed_phase06() -> dict[str, int]:
    """One labelled PHASE_06 row set (see the module docstring). Returns counts only."""
    from platform_core.devtools.phase06_engine import seed_phase06 as seed

    return seed(
        signals=os.environ.get("DRILL_SKIP_PHASE06_SIGNALS", "") != "1",
        v60_roles=os.environ.get("DRILL_SKIP_PHASE06_V60_ROLES", "") != "1",
    )


def seed_phase09() -> dict[str, int]:
    """One labelled PHASE_09 row set (see the module docstring). Returns counts only."""
    from platform_core.devtools.phase09_factories import seed_phase09 as seed

    return seed(delivery=os.environ.get("DRILL_SKIP_PHASE09_DELIVERY", "") != "1")


@contextlib.contextmanager
def warehouse_consumer(enabled: bool) -> Iterator[None]:
    """``enabled=False``: the dispatcher registry of this seed process leaves out the 06.6 warehouse consumer
    (module docstring, ``DRILL_WAREHOUSE_CONSUMER=0``); the outbox rows are still acknowledged."""
    if enabled:
        yield
        return
    from platform_core.integration import dispatcher

    real = dispatcher.build_registry

    def without_warehouse() -> Any:
        from platform_core.engine.consumers import HandlerRegistry
        from platform_core.engineering.projection import HANDLER as TOOL_PROJECTION
        from platform_core.planning.integration import HANDLER as PLANNING_INPUTS

        registry = HandlerRegistry()
        registry.register(TOOL_PROJECTION)
        registry.register(PLANNING_INPUTS)
        return registry

    dispatcher.build_registry = without_warehouse  # type: ignore[assignment]
    try:
        yield
    finally:
        dispatcher.build_registry = real  # type: ignore[assignment]


if __name__ == "__main__":
    sys.exit(main())
