"""PHASE_03 / 03.3 domain engine use cases on PostgreSQL (synthetic data only): DXF register / approve /
extraction (ENG-01, ENG-02, DEC-029), candidate triage + tracker links (DEC-007 C), die-code rule + issue
(DEC-008, ID-01), revisions (ENG-03), cliche conflicts (ENG-04, DEC-009) + artwork (C-88), ECR, packages
(DEC-063 lock), the six fabrication stages and the toolroom (ENG-05, DEC-064). Every write: audit + outbox."""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import logging
import tempfile
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from django.db.models.functions import Now
from ezdxf.filemanagement import new as new_dxf

from platform_core.devtools import phase03_factories as f3
from platform_core.devtools.phase01_factories import document, revision, stored_object
from platform_core.devtools.phase02_engine import Who, chain, holder
from platform_core.devtools.phase02_factories import product, product_type
from platform_core.devtools.phase03_workbooks import RegisterRow
from platform_core.documents.models import DocumentRevision
from platform_core.engine.context import Actor, RequestContext
from platform_core.engine.errors import AleekhanError, EngineContractError, ErrorCode
from platform_core.engineering import (
    candidates,
    changes,
    cliches,
    die_codes,
    dxf,
    fabrication,
    packages,
    tools,
)
from platform_core.engineering.models import (
    Cliche,
    ClicheRevision,
    DieCandidate,
    DieCode,
    DieRevision,
    DieTrackerEntry,
    DxfArtifact,
    DxfExtractionRun,
    PackageItem,
    TechnicalPackage,
)
from platform_core.engineering.refusals import PHASE_04_LOCK_FA, Reason
from platform_core.integration.models import StagingRow
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.toolroom import services as toolroom
from platform_core.toolroom.models import ToolInstance, ToolMovement

pytestmark = pytest.mark.django_db
logging.getLogger("ezdxf").setLevel(logging.WARNING)  # new_dxf() logs every default dictionary
SYS = RequestContext(Actor.system())


# ---------------------------------------------------------------------------------------------- helpers
def refused(fn: Callable[[], Any], code: str, reason: str | None = None) -> AleekhanError:
    with pytest.raises(AleekhanError) as exc:
        fn()
    assert str(exc.value.code) == code, (exc.value.code, getattr(exc.value, "errors", None))
    if reason is not None:
        assert reason in [e.code for e in exc.value.errors], exc.value.errors
    return exc.value


def drawing(groups: int = 2) -> bytes:
    doc = new_dxf("R2013")
    doc.header["$INSUNITS"] = 5
    msp = doc.modelspace()
    for g in range(groups):
        x = g * 100.0
        msp.add_lwpolyline([(x, 0), (x + 50, 0), (x + 50, 30), (x, 30)], close=True, dxfattribs={"color": 1})
        msp.add_text(f"تیغه ساختگی {g}", dxfattribs={"height": 2}).set_placement((x + 5, 5))
        msp.add_circle((x + 25, 15), 3)
    s = io.StringIO()
    doc.write(s)
    return s.getvalue().encode("utf-8")


def dxf_revision(uploader: Any, data: bytes, name: str = "syn_V2_05.06.07.dxf") -> DocumentRevision:
    sha = hashlib.sha256(data).hexdigest()
    rev = revision(
        document(uploader),
        uploader,
        obj=stored_object(sha256=sha, size=len(data)),
        upload_type_id="dxf",
        original_name=name,
    )
    DocumentRevision.objects.filter(pk=rev.pk).update(
        scan_status="CLEAN", scanned_at=Now(), scanner_version="syn"
    )
    rev.refresh_from_db()
    return rev


def loader_for(data: bytes) -> Callable[[DocumentRevision], bytes]:
    return lambda _rev: data


def wrote(action: str, event: str) -> None:
    assert AuditEvent.objects.filter(action=action).exists(), action
    assert OutboxEvent.objects.filter(event_type=event).exists(), event


@pytest.fixture
def eng() -> dict[str, Who]:
    return {
        "engo": holder("engineering_officer"),
        "engo2": holder("engineering_officer"),
        "enga": holder("engineering_approver"),
        "enga2": holder("engineering_approver"),
        "supo": holder("supply_officer"),
        "trk": holder("toolroom_keeper"),
        "cm": holder("commercial_manager"),
        "owner": holder("owner_admin"),
        "viewer": holder("management_viewer"),
    }


# -------------------------------------------------------------------------------------------------- DXF
def test_dxf_register_same_bytes_aliases_and_approve_by_registrant_supersedes(eng: dict[str, Who]) -> None:
    engo = eng["engo"]
    data = drawing()
    _style, sr = chain()
    rev = dxf_revision(engo.user, data)
    art, created = dxf.register_dxf_artifact(
        engo.caller,
        document_revision_id=rev.pk,
        purpose="PATTERN",
        style_revision_id=sr.pk,
        loader=loader_for(data),
    )
    assert created and art.status == "REGISTERED" and art.source_unit == "CM" and art.insunits_code == 5
    assert art.filename_version_hint == "V2 05.06.07"  # a hint only (DEC-029)
    wrote("engineering.dxf_artifact.register", "engineering.dxf_artifact.registered")
    # same bytes under another name -> the same artifact + alias (T06)
    rev2 = dxf_revision(engo.user, data, name="copy.dxf")
    again, created2 = dxf.register_dxf_artifact(
        engo.caller, document_revision_id=rev2.pk, loader=loader_for(data)
    )
    assert not created2 and again.pk == art.pk and again.aliases == ["copy.dxf"]
    # an officer has no approve permission
    refused(
        lambda: dxf.approve_dxf_artifact(engo.caller, art.pk, expected_version=again.row_version),
        "ACCESS_DENIED",
    )
    # DEC-029: the registrant may approve (here the approver registers and approves his own file)
    enga = eng["enga"]
    data2 = drawing(1)
    own = dxf.register_dxf_artifact(
        enga.caller,
        document_revision_id=dxf_revision(enga.user, data2).pk,
        purpose="PATTERN",
        style_revision_id=sr.pk,
        loader=loader_for(data2),
    )[0]
    first = dxf.approve_dxf_artifact(enga.caller, own.pk, expected_version=own.row_version)
    assert first.status == "CURRENT_APPROVED" and first.approved_by_id == enga.pk
    # a jig on the style revision becomes REVIEW_REQUIRED when the current pattern changes (6.5)
    j = f3.jig(sr, engo.user, status="DRAFT")
    jr = f3.approve_revision(
        tools.SPECS["jig"].rev_model,
        f3.jig_revision(
            j,
            engo.user,
            dxf_artifact=f3.dxf_artifact(engo.user, purpose="JIG"),
            pattern_dxf_artifact=f3.dxf_artifact(engo.user, purpose="PATTERN"),
        ),
        engo.user,
        enga.user,
    )
    type(j).objects.filter(pk=j.pk).update(current_revision=jr, status="ACTIVE")
    art.refresh_from_db()
    second = dxf.approve_dxf_artifact(enga.caller, art.pk, expected_version=art.row_version)
    assert second.status == "CURRENT_APPROVED"
    first.refresh_from_db()
    j.refresh_from_db()
    assert first.status == "SUPERSEDED" and j.status == "REVIEW_REQUIRED"
    wrote("engineering.dxf_artifact.supersede", "engineering.dxf_artifact.superseded")


def test_dxf_register_refuses_unclean_or_other_upload_types(eng: dict[str, Who]) -> None:
    engo = eng["engo"]
    data = drawing()
    rev = revision(document(engo.user), engo.user, obj=stored_object(sha256=hashlib.sha256(data).hexdigest()))
    DocumentRevision.objects.filter(pk=rev.pk).update(
        scan_status="CLEAN", scanned_at=Now(), scanner_version="syn"
    )
    refused(lambda: dxf.register_dxf_artifact(engo.caller, document_revision_id=rev.pk), "VALIDATION_FAILED")
    q = f3.dxf_document_revision(engo.user, clean=False)
    refused(
        lambda: dxf.register_dxf_artifact(engo.caller, document_revision_id=q.pk),
        "STATE_TRANSITION_NOT_ALLOWED",
        Reason.DOCUMENT_NOT_CLEAN,
    )


def test_extraction_run_publishes_candidates_only_on_success_and_never_a_code(eng: dict[str, Who]) -> None:
    engo = eng["engo"]
    data = drawing(2)
    art = dxf.register_dxf_artifact(
        engo.caller,
        document_revision_id=dxf_revision(engo.user, data).pk,
        purpose="DIE",
        loader=loader_for(data),
    )[0]
    run, existed = dxf.start_extraction(engo.caller, art.pk)
    assert not existed and run.state == "QUEUED"
    same, existed2 = dxf.start_extraction(engo.caller, art.pk)
    assert existed2 and same.pk == run.pk  # one run per (artifact, rule, parser)
    with pytest.raises(EngineContractError):  # the job runner (system actor) executes a run, never a user
        dxf.execute_extraction(engo.caller.context(None), run.pk, loader=loader_for(data))
    done = dxf.execute_extraction(SYS, run.pk, loader=loader_for(data))
    assert done.state == "SUCCEEDED" and done.candidate_count == 2 and done.entity_count == 6
    assert DieCandidate.objects.filter(extraction_run=done).count() == 2
    assert not DieCode.objects.exists()  # ENG-02: extraction never issues a code
    wrote("engineering.extraction_run.succeed", "engineering.die_candidate.extracted")
    # running again is a no-op (same result)
    assert dxf.execute_extraction(SYS, run.pk, loader=loader_for(data)).pk == done.pk


def test_extraction_fails_with_a_stable_code_on_other_bytes(eng: dict[str, Who]) -> None:
    engo = eng["engo"]
    data = drawing(1)
    art = dxf.register_dxf_artifact(
        engo.caller, document_revision_id=dxf_revision(engo.user, data).pk, loader=loader_for(data)
    )[0]
    run = dxf.start_extraction(engo.caller, art.pk)[0]
    failed = dxf.execute_extraction(SYS, run.pk, loader=loader_for(drawing(3)))
    assert failed.state == "FAILED" and failed.error_code == "SOURCE_HASH_MISMATCH"
    assert not DieCandidate.objects.filter(extraction_run=run).exists()


# ---------------------------------------------------------------------------------- candidates + tracker
def _candidates(engo: Who, n: int = 2) -> list[DieCandidate]:
    data = drawing(n)
    art = dxf.register_dxf_artifact(
        engo.caller,
        document_revision_id=dxf_revision(engo.user, data).pk,
        purpose="DIE",
        loader=loader_for(data),
    )[0]
    run = dxf.start_extraction(engo.caller, art.pk)[0]
    dxf.execute_extraction(SYS, run.pk, loader=loader_for(data))
    return list(DieCandidate.objects.filter(extraction_run=run).order_by("group_index"))


def test_triage_proposes_a_draft_die_without_code_and_registers_it(eng: dict[str, Who]) -> None:
    engo = eng["engo"]
    c1, c2 = _candidates(engo)
    t = product_type()
    p = product(t, "0012")
    c = candidates.triage_candidate(
        engo.caller,
        c1.pk,
        decision="PROPOSE_NEW",
        expected_version=c1.row_version,
        new_die={"material": "WOOD", "product_id": str(p.pk)},
    )
    assert c.status == "TRIAGED" and c.linked_die_id is not None
    assert not DieCode.objects.filter(die_id=c.linked_die_id).exists()
    refused(
        lambda: candidates.triage_candidate(
            engo.caller, c2.pk, decision="REJECT", expected_version=c2.row_version
        ),
        "VALIDATION_FAILED",
        Reason.REQUIRED,
    )
    r = candidates.register_candidate(engo.caller, c.pk, expected_version=c.row_version)
    assert r.status == "LINKED_TO_TRACKER"
    wrote("engineering.die_candidate.register", "engineering.die_candidate.status_changed")


def _tracker_entry(code: str | None, name: str, product_ref: str) -> DieTrackerEntry:
    from platform_core.devtools.phase02_factories import staging

    batch, row = staging("Sheet3")
    return DieTrackerEntry.objects.create(
        source_kind="CODE_REGISTER",
        die_code=code,  # type: ignore[misc]  # nullable Code14 (django-stubs types it as str)
        die_code_raw=code,
        code_validation="VALID" if code else "EMPTY",
        die_name_raw=name,
        product_ref_raw=product_ref,
        provenance_kind="LEG",
        import_batch=batch,
        staging_row=row,
    )


def test_tracker_links_suggest_confirm_one_per_row_and_revoke(eng: dict[str, Who]) -> None:
    engo, enga = eng["engo"], eng["enga"]
    t = product_type()
    p = product(t, "0042")
    d1 = f3.die(engo.user, die_name="تیغه الف ساختگی", product=p)
    d2 = f3.die(engo.user, die_name="تیغه ب ساختگی")
    entry = _tracker_entry(None, "تیغه  الف ساختگی", "0042")
    links = candidates.suggest_tracker_links(engo.caller, entry.pk)
    assert [(lnk.die_id, lnk.basis) for lnk in links] == [(d1.pk, "NAME_PRODUCT")]
    manual = candidates.suggest_tracker_link(engo.caller, entry.pk, die_id=d2.pk)
    ok = candidates.decide_tracker_link(
        engo.caller, links[0].pk, to="CONFIRMED", expected_version=links[0].row_version
    )
    assert ok.status == "CONFIRMED"
    refused(
        lambda: candidates.decide_tracker_link(engo.caller, manual.pk, to="CONFIRMED", expected_version=1),
        "STATE_TRANSITION_NOT_ALLOWED",
        Reason.TRACKER_ENTRY_ALREADY_LINKED,
    )
    gone = candidates.decide_tracker_link(
        enga.caller, ok.pk, to="REVOKED", expected_version=ok.row_version, reason="ردیف اشتباه"
    )
    assert gone.status == "REVOKED"
    refused(lambda: candidates.suggest_tracker_links(eng["viewer"].caller, entry.pk), "ACCESS_DENIED")


# ------------------------------------------------------------------------------------------- die codes
def _active_rule(eng: dict[str, Who], t: Any, scope: str = "PRODUCT", seg: str = "07") -> Any:
    import tempfile

    engA, engB = eng["enga"], eng["enga2"]
    with tempfile.TemporaryDirectory() as tmp:
        batch = f3.golden_tracker_batch(tmp, t.label_fa, seg)
    rule = die_codes.create_rule_revision(
        engA.caller,
        prefix_segment=f3.SYN_PREFIX,
        seq_scope=scope,
        type_segments={t.pk: seg},
        source_workbook_sha256=batch.file_sha256,
    )
    rule, result = die_codes.record_golden_run(
        engA.caller, rule.pk, batch_id=batch.pk, expected_version=rule.row_version
    )
    assert result.complete and (rule.golden_total, rule.golden_matched) == (2, 2)
    assert (rule.golden_formula_rows, rule.golden_invalid_code_rows, rule.golden_skipped) == (2, 0, 0)
    assert rule.golden_batch_id == batch.pk and rule.golden_source_sha256 == batch.file_sha256
    refused(
        lambda: die_codes.activate_rule_revision(engA.caller, rule.pk, expected_version=rule.row_version),
        "SELF_APPROVAL_FORBIDDEN",
        Reason.ACTIVATOR_IS_MAKER,
    )
    return die_codes.activate_rule_revision(engB.caller, rule.pk, expected_version=rule.row_version)


def test_die_code_without_active_rule_is_rule_not_approved(eng: dict[str, Who]) -> None:
    t = product_type()
    d = f3.die(eng["engo"].user, product=product(t, "0007"))
    exc = refused(
        lambda: die_codes.issue_die_code(eng["enga"].caller, d.pk, idempotency_key=uuid.uuid4()),
        "RULE_NOT_APPROVED",
        Reason.NO_ACTIVE_DIE_CODE_RULE,
    )
    assert exc.decision_id == "DEC-008"


def test_die_code_issue_is_idempotent_reuses_names_and_confirm_needs_another_approver(
    eng: dict[str, Who],
) -> None:
    t = product_type()
    _active_rule(eng, t)
    p = product(t, "0012")
    engo, enga, enga2 = eng["engo"], eng["enga"], eng["enga2"]
    d1 = f3.die(engo.user, die_name="تیغه اول", product=p)
    d2 = f3.die(engo.user, die_name="تیغه دوم", product=p, material="METAL")
    d3 = f3.die(engo.user, die_name="تیغه اول", product=p)  # same reuse key as d1 (exact text)
    d4 = f3.die(engo.user, die_name="تیغه  اول", product=p)  # extra space: ANOTHER key (Excel, REV-0333)
    refused(
        lambda: die_codes.issue_die_code(engo.caller, d1.pk, idempotency_key=uuid.uuid4()), "ACCESS_DENIED"
    )
    k1 = uuid.uuid4()
    c1, replayed = die_codes.issue_die_code(enga.caller, d1.pk, idempotency_key=k1)
    assert not replayed and c1.code == f"{f3.SYN_PREFIX}07001201" + "01" and c1.status == "RESERVED"
    again, replayed2 = die_codes.issue_die_code(enga.caller, d1.pk, idempotency_key=k1)
    assert replayed2 and again.pk == c1.pk
    refused(
        lambda: die_codes.issue_die_code(enga.caller, d2.pk, idempotency_key=k1),
        "IDEMPOTENCY_KEY_REUSED",
        Reason.IDEMPOTENCY_PAYLOAD_MISMATCH,
    )
    c2 = die_codes.issue_die_code(enga.caller, d2.pk, idempotency_key=uuid.uuid4())[0]
    assert c2.code == f"{f3.SYN_PREFIX}07001202" + "02"  # PRODUCT scope: 2nd distinct name, metal
    refused(
        lambda: die_codes.issue_die_code(enga.caller, d3.pk, idempotency_key=uuid.uuid4()),
        "STATE_TRANSITION_NOT_ALLOWED",
        Reason.DIE_CODE_OF_OTHER_DIE,
    )
    c4 = die_codes.issue_die_code(enga.caller, d4.pk, idempotency_key=uuid.uuid4())[0]
    assert c4.code == f"{f3.SYN_PREFIX}07001201" + "03"  # a new first occurrence of the product
    refused(
        lambda: die_codes.issue_die_code(enga.caller, d1.pk, idempotency_key=uuid.uuid4()),
        "STATE_TRANSITION_NOT_ALLOWED",
        Reason.DIE_CODE_ALREADY_ISSUED,
    )
    refused(
        lambda: die_codes.confirm_die_code(enga.caller, c1.pk, expected_version=c1.row_version),
        "SELF_APPROVAL_FORBIDDEN",
        Reason.CONFIRMER_IS_ISSUER,
    )
    ok = die_codes.confirm_die_code(enga2.caller, c1.pk, expected_version=c1.row_version)
    assert ok.status == "CONFIRMED" and isinstance(ok.code, str) and len(ok.code) == 14
    cancelled = die_codes.cancel_die_code(
        enga.caller, c2.pk, expected_version=c2.row_version, reason="لغو آزمایشی"
    )
    assert cancelled.status == "CANCELLED"
    wrote("engineering.die_code.issue", "engineering.die_code.reserved")


def test_die_code_unmapped_type_is_refused(eng: dict[str, Who]) -> None:
    _active_rule(eng, product_type())
    other = product_type()
    d = f3.die(eng["engo"].user, product=product(other, "0003"))
    refused(
        lambda: die_codes.issue_die_code(eng["enga"].caller, d.pk, idempotency_key=uuid.uuid4()),
        "RULE_NOT_APPROVED",
        Reason.TYPE_SEGMENT_NOT_MAPPED,
    )


def test_die_code_sequence_spans_product_types_and_counts_legacy_rows(eng: dict[str, Who]) -> None:
    """REV-0332: the live formula counts first occurrences per product NUMBER (any T, any material); an
    imported legacy code is a first occurrence; a key already in the register is never issued again."""
    from platform_core.devtools.phase02_factories import staging

    engo, enga, enga2 = eng["engo"], eng["enga"], eng["enga2"]
    t1, t2 = product_type(), product_type()
    with tempfile.TemporaryDirectory() as tmp:
        gb = f3.golden_tracker_batch(tmp, t1.label_fa, "07", [_reg(t1.label_fa, "07", "a", "01")])
    rule = die_codes.create_rule_revision(
        enga.caller,
        prefix_segment=f3.SYN_PREFIX,
        seq_scope="PRODUCT",
        type_segments={t1.pk: "07", t2.pk: "08"},
        source_workbook_sha256=gb.file_sha256,
    )
    rule, _res = die_codes.record_golden_run(
        enga.caller, rule.pk, batch_id=gb.pk, expected_version=rule.row_version
    )
    die_codes.activate_rule_revision(enga2.caller, rule.pk, expected_version=rule.row_version)
    batch, row = staging("Sheet3")
    legacy_code = f"{f3.SYN_PREFIX}07003101" + "09"
    DieCode.objects.create(
        code=legacy_code,
        provenance_kind="LEG",
        import_batch=batch,
        staging_row=row,
        status="LEGACY",
        source_raw_value=legacy_code,
        created_by=enga.user,
    )
    p1, p2 = product(t1, "0031"), product(t2, "0031")
    d1 = f3.die(engo.user, die_name="تیغه ایکس", product=p1)
    d2 = f3.die(engo.user, die_name="تیغه ایگرگ", product=p2, material="METAL")
    d3 = f3.die(engo.user, die_name="تیغه ایکس", product=p2)  # same (number, material, name) as d1
    c1 = die_codes.issue_die_code(enga.caller, d1.pk, idempotency_key=uuid.uuid4())[0]
    assert c1.code == f"{f3.SYN_PREFIX}07003101" + "02"  # 1 legacy first above -> 02 (a count, not 09 + 1)
    c2 = die_codes.issue_die_code(enga.caller, d2.pk, idempotency_key=uuid.uuid4())[0]
    assert c2.code == f"{f3.SYN_PREFIX}08003102" + "03"  # another T, same product number: the count goes on
    refused(
        lambda: die_codes.issue_die_code(enga.caller, d3.pk, idempotency_key=uuid.uuid4()),
        "STATE_TRANSITION_NOT_ALLOWED",
        Reason.DIE_CODE_IN_REGISTRY,
    )


def _reg(label: str, seg: str, name: str, seq: str, *, product: str = "0001", formula: bool = True) -> Any:
    return RegisterRow(
        product, name, ptype=label, code=f"{f3.SYN_PREFIX}{seg}{product}01{seq}", formula=formula
    )


def test_golden_incomplete_blocks_activation(eng: dict[str, Who]) -> None:
    t = product_type()
    with tempfile.TemporaryDirectory() as tmp:
        batch = f3.golden_tracker_batch(tmp, t.label_fa, "05", [_reg(t.label_fa, "05", "a", "09")])
    rule = die_codes.create_rule_revision(
        eng["enga"].caller,
        prefix_segment=f3.SYN_PREFIX,
        seq_scope="PRODUCT",
        type_segments={t.pk: "05"},
        source_workbook_sha256=batch.file_sha256,
    )
    rule, res = die_codes.record_golden_run(
        eng["enga"].caller, rule.pk, batch_id=batch.pk, expected_version=rule.row_version
    )
    assert not res.complete and rule.golden_matched == 0
    refused(
        lambda: die_codes.activate_rule_revision(
            eng["enga2"].caller, rule.pk, expected_version=rule.row_version
        ),
        "STATE_TRANSITION_NOT_ALLOWED",
        Reason.GOLDEN_RUN_INCOMPLETE,
    )


def test_golden_run_only_from_the_rules_own_applied_tracker_batch(eng: dict[str, Who]) -> None:
    """REV-0334: the golden rows come from the server-side reader of the workbook the rule names; another
    file's batch, an unapplied or non-tracker batch is refused, and activation needs the server run."""
    from platform_core.devtools.phase02_factories import staging

    t = product_type()
    with tempfile.TemporaryDirectory() as tmp:
        batch = f3.golden_tracker_batch(tmp, t.label_fa, "05")
    rule = die_codes.create_rule_revision(
        eng["enga"].caller,
        prefix_segment=f3.SYN_PREFIX,
        seq_scope="PRODUCT",
        type_segments={t.pk: "05"},
        source_workbook_sha256=f3.SHA,  # names another workbook
    )
    refused(
        lambda: die_codes.record_golden_run(
            eng["enga"].caller, rule.pk, batch_id=batch.pk, expected_version=rule.row_version
        ),
        "STATE_TRANSITION_NOT_ALLOWED",
        Reason.GOLDEN_SOURCE_MISMATCH,
    )
    other, _row = staging("Sheet3")
    refused(
        lambda: die_codes.record_golden_run(
            eng["enga"].caller, rule.pk, batch_id=other.pk, expected_version=rule.row_version
        ),
        "STATE_TRANSITION_NOT_ALLOWED",
        Reason.GOLDEN_BATCH_NOT_APPLIED,
    )
    refused(
        lambda: die_codes.activate_rule_revision(
            eng["enga2"].caller, rule.pk, expected_version=rule.row_version
        ),
        "STATE_TRANSITION_NOT_ALLOWED",
        Reason.GOLDEN_SOURCE_MISMATCH,
    )


# ---------------------------------------------------------------------------------------------- revisions
def _approved_die_revision(eng: dict[str, Who]) -> tuple[Any, DieRevision]:
    engo, enga = eng["engo"], eng["enga"]
    d = tools.create_die(engo.caller, die_name="تیغه ساختگی بازنگری", material="WOOD")
    art = f3.dxf_artifact(engo.user, purpose="DIE")
    r1 = tools.create_revision(
        "die", engo.caller, d.pk, content={"dxf_artifact_id": art.pk, "length_mm": "120.5"}
    )
    r1 = tools.submit_revision("die", engo.caller, r1.pk, expected_version=r1.row_version)
    refused(
        lambda: tools.approve_revision("die", engo.caller, r1.pk, expected_version=r1.row_version),
        "ACCESS_DENIED",
    )
    r1 = tools.approve_revision("die", enga.caller, r1.pk, expected_version=r1.row_version)
    d.refresh_from_db()
    assert r1.status == "APPROVED" and d.status == "ACTIVE" and d.current_revision_id == r1.pk
    return d, r1


def test_revision_approval_supersedes_and_keeps_the_old_revision_immutable(eng: dict[str, Who]) -> None:
    engo, enga = eng["engo"], eng["enga"]
    d, r1 = _approved_die_revision(eng)
    refused(
        lambda: tools.create_revision("die", engo.caller, d.pk, content={}),
        "VALIDATION_FAILED",
        Reason.REQUIRED,
    )
    art = f3.dxf_artifact(engo.user, purpose="DIE")
    r2 = tools.create_revision(
        "die", engo.caller, d.pk, change_reason="ابعاد اصلاح شد", content={"dxf_artifact_id": art.pk}
    )
    assert r2.parent_revision_id == r1.pk and r2.revision_no == 2
    r2 = tools.submit_revision("die", engo.caller, r2.pk, expected_version=r2.row_version)
    r2 = tools.approve_revision("die", enga.caller, r2.pk, expected_version=r2.row_version)
    r1.refresh_from_db()
    assert r1.status == "SUPERSEDED" and r1.length_mm == Decimal("120.500")  # content never changed (ENG-03)
    with pytest.raises(Exception):  # noqa: B017 - the DB guard refuses a content change after DRAFT
        DieRevision.objects.filter(pk=r1.pk).update(length_mm=Decimal("1"))


def test_revision_maker_cannot_approve_and_skiving_conversion_is_not_decided(eng: dict[str, Who]) -> None:
    enga = eng["enga"]
    _style, sr = chain()
    p = tools.create_skiving_plan(enga.caller, style_revision_id=sr.pk, piece_label="رویه")
    r = tools.create_revision(
        "skiving",
        enga.caller,
        p.pk,
        content={"regions": [{"width_mm": "12", "target_f_label": "F3"}]},
    )
    r = tools.submit_revision("skiving", enga.caller, r.pk, expected_version=r.row_version)
    refused(
        lambda: tools.approve_revision("skiving", enga.caller, r.pk, expected_version=r.row_version),
        "SELF_APPROVAL_FORBIDDEN",
        Reason.APPROVER_IS_MAKER,
    )
    exc = refused(
        lambda: tools.f_label_to_thickness("F3"), "RULE_NOT_APPROVED", Reason.SKIVING_F_CONVERSION_NOT_DECIDED
    )
    assert exc.decision_id == "DEC-065"


# ------------------------------------------------------------------------------------------------ cliches
def _imported_cliche(code: str, length: str) -> Cliche:
    from platform_core.devtools.phase02_factories import staging

    batch, row = staging("cliche")
    return Cliche.objects.create(
        cliche_code=code,
        brand_label="برند ساختگی",
        length_mm=Decimal(length) * 10,
        width_mm=Decimal("50"),
        source_dim_unit="CM",
        source_length=Decimal(length),
        source_width=Decimal("5"),
        status="IMPORTED_UNVERIFIED",
        provenance_kind="IMP",
        import_batch=batch,
        staging_row=row,
    )


def test_cliche_conflict_disputes_blocks_and_keep_as_separate_resolves(eng: dict[str, Who]) -> None:
    engo, enga = eng["engo"], eng["enga"]
    a = _imported_cliche("SYNC1", "10")
    b = _imported_cliche("SYNC1", "12")
    conflict = cliches.raise_cliche_conflict(engo.caller, "SYNC1")
    assert conflict is not None and conflict.differences == ["length"]
    a.refresh_from_db()
    b.refresh_from_db()
    assert a.status == b.status == "DISPUTED"
    refused(
        lambda: tools.create_cliche(engo.caller, cliche_code="SYNC1", brand_label="x"),
        "STATE_TRANSITION_NOT_ALLOWED",
        Reason.CLICHE_CODE_CONFLICT,
    )
    # a disputed cliche is never approved / packaged / fabricated
    rev = f3.cliche_revision(a, engo.user)
    ClicheRevision.objects.filter(pk=rev.pk).update(
        status="SUBMITTED", submitted_by=engo.user, submitted_at=Now()
    )
    rev.refresh_from_db()
    refused(
        lambda: tools.approve_revision("cliche", enga.caller, rev.pk, expected_version=rev.row_version),
        "STATE_TRANSITION_NOT_ALLOWED",
        Reason.CLICHE_DISPUTED,
    )
    exc = refused(
        lambda: cliches.resolve_cliche_conflict(
            enga.caller, conflict.pk, resolution="ONE_IS_CORRECT", expected_version=conflict.row_version
        ),
        "RULE_NOT_APPROVED",
        Reason.CLICHE_RESOLUTION_NOT_DECIDED,
    )
    assert exc.decision_id == "DEC-009"
    refused(
        lambda: cliches.resolve_cliche_conflict(
            engo.caller, conflict.pk, resolution="KEEP_AS_SEPARATE", expected_version=conflict.row_version
        ),
        "ACCESS_DENIED",
    )
    refused(
        lambda: cliches.resolve_cliche_conflict(
            enga.caller, conflict.pk, resolution="KEEP_AS_SEPARATE", expected_version=conflict.row_version
        ),
        "STATE_TRANSITION_NOT_ALLOWED",
        Reason.CLICHE_CONFLICT_CODES_REQUIRED,
    )
    done = cliches.resolve_cliche_conflict(
        enga.caller,
        conflict.pk,
        resolution="KEEP_AS_SEPARATE",
        expected_version=conflict.row_version,
        new_codes={str(b.pk): "SYNC1B"},
    )
    a.refresh_from_db()
    b.refresh_from_db()
    assert done.status == "RESOLVED" and (a.cliche_code, b.cliche_code) == ("SYNC1", "SYNC1B")
    assert a.status == b.status == "IMPORTED_UNVERIFIED"
    wrote("engineering.cliche_conflict.resolve", "engineering.cliche_conflict.resolved")


def _approved_cliche_revision(eng: dict[str, Who], *, artwork: bool = True) -> ClicheRevision:
    engo, enga, cm = eng["engo"], eng["enga"], eng["cm"]
    c = tools.create_cliche(engo.caller, cliche_code=f"SYN{uuid.uuid4().hex[:6].upper()}", brand_label="برند")
    r = tools.create_revision("cliche", engo.caller, c.pk, content={"length_cm": "10", "width_cm": "5"})
    r = tools.submit_revision("cliche", engo.caller, r.pk, expected_version=r.row_version)
    r = tools.approve_revision("cliche", enga.caller, r.pk, expected_version=r.row_version)
    assert r.customer_approval == "PENDING"
    if artwork:
        refused(
            lambda: cliches.decide_cliche_artwork(
                eng["owner"].caller, r.pk, approve=True, expected_version=r.row_version
            ),
            "ACCESS_DENIED",
        )  # DEC-062 amendment: the owner does not hold the artwork approval
        cliches.decide_cliche_artwork(cm.caller, r.pk, approve=True, expected_version=r.row_version)
        r.refresh_from_db()
        assert r.customer_approval == "APPROVED"
    assert isinstance(r, ClicheRevision)
    return r


def test_cliche_artwork_is_commercial_only(eng: dict[str, Who]) -> None:
    _approved_cliche_revision(eng)
    wrote("commercial.cliche_artwork.approve", "commercial.cliche_artwork.approved")


# --------------------------------------------------------------------------------------- ECR + packages
def test_package_flow_up_to_approved_and_release_is_locked(eng: dict[str, Who]) -> None:
    engo, enga = eng["engo"], eng["enga"]
    _style, sr = chain()
    data = drawing(1)
    art = dxf.register_dxf_artifact(
        engo.caller,
        document_revision_id=dxf_revision(engo.user, data).pk,
        purpose="PATTERN",
        style_revision_id=sr.pk,
        loader=loader_for(data),
    )[0]
    art = dxf.approve_dxf_artifact(enga.caller, art.pk, expected_version=art.row_version)
    _d, drev = _approved_die_revision(eng)
    crev = _approved_cliche_revision(eng)
    pkg = packages.create_package(engo.caller, style_revision_id=sr.pk)
    assert pkg.package_no.startswith("TP-") and PackageItem.objects.filter(package=pkg).count() == 4
    assert {i["code"] for i in packages.package_problems(pkg)} == {"PATTERN_DXF_MISSING", "NO_TOOL_REVISION"}
    refused(
        lambda: packages.submit_package(engo.caller, pkg.pk, expected_version=pkg.row_version),
        "STATE_TRANSITION_NOT_ALLOWED",
        Reason.PACKAGE_HAS_PROBLEMS,
    )
    for kind, ref in (("PATTERN_DXF", art.pk), ("DIE_REVISION", drev.pk), ("CLICHE_REVISION", crev.pk)):
        pkg.refresh_from_db()
        packages.add_package_item(
            engo.caller, pkg.pk, item_kind=kind, ref_id=ref, expected_version=pkg.row_version
        )
    pkg.refresh_from_db()
    pkg = packages.submit_package(engo.caller, pkg.pk, expected_version=pkg.row_version)
    refused(
        lambda: packages.decide_package(enga.caller, pkg.pk, approve=True, expected_version=0),
        "VERSION_CONFLICT",
    )
    pkg = packages.decide_package(enga.caller, pkg.pk, approve=True, expected_version=pkg.row_version)
    assert pkg.status == "APPROVED"
    refused(lambda: packages.release_package(eng["owner"].caller, pkg.pk), "ACCESS_DENIED")
    exc = refused(
        lambda: packages.release_package(enga.caller, pkg.pk),
        "RULE_NOT_APPROVED",
        Reason.PACKAGE_RELEASE_BLOCKED,
    )
    assert exc.decision_id == "DEC-063" and exc.errors[0].message_fa == PHASE_04_LOCK_FA
    assert TechnicalPackage.objects.get(pk=pkg.pk).status == "APPROVED"
    # ECR on the approved die revision: impact counts, at-risk left undecided (DEC-067)
    ecr = changes.create_change_request(
        engo.caller, target_kind="DIE_REVISION", target_id=drev.pk, reason="تغییر ابعاد ساختگی"
    )
    assert ecr.change_no.startswith("EC-")
    ecr = changes.submit_change_request(engo.caller, ecr.pk, expected_version=ecr.row_version)
    assert ecr.impact["packages"] == 1 and ecr.impact["material"] == "NOT_AVAILABLE_IN_PHASE_03"
    assert ecr.impact["at_risk"]["decision"] == "DEC-067"
    refused(lambda: changes.at_risk_count(ecr), "RULE_NOT_APPROVED", Reason.AT_RISK_NOT_DECIDED)
    refused(
        lambda: changes.decide_change_request(
            engo.caller, ecr.pk, approve=True, expected_version=ecr.row_version
        ),
        "ACCESS_DENIED",
    )
    ecr = changes.decide_change_request(enga.caller, ecr.pk, approve=True, expected_version=ecr.row_version)
    assert ecr.status == "APPROVED"


# --------------------------------------------------------------------------------- fabrication + toolroom
def fabrication_in_progress(eng: dict[str, Who], quantity: int = 3) -> Any:
    engo, enga, supo = eng["engo"], eng["enga"], eng["supo"]
    d, drev = _approved_die_revision(eng)
    key = uuid.uuid4()
    req, replayed = fabrication.create_fabrication_request(
        engo.caller,
        tool_kind="die",
        revision_id=drev.pk,
        need_type="NEW",
        quantity=quantity,
        idempotency_key=key,
    )
    assert not replayed and req.request_no.startswith("TF-") and req.status == "NEED_DRAFT"
    assert fabrication.create_fabrication_request(
        engo.caller,
        tool_kind="die",
        revision_id=drev.pk,
        need_type="NEW",
        quantity=quantity,
        idempotency_key=key,
    ) == (req, True)
    refused(
        lambda: fabrication.create_fabrication_request(
            engo.caller,
            tool_kind="die",
            revision_id=drev.pk,
            need_type="NEW",
            quantity=1,
            idempotency_key=uuid.uuid4(),
        ),
        "STATE_TRANSITION_NOT_ALLOWED",
        Reason.OPEN_FABRICATION_REQUEST_EXISTS,
    )
    refused(
        lambda: fabrication.approve_fabrication_request(
            engo.caller, req.pk, expected_version=req.row_version
        ),
        "ACCESS_DENIED",
    )
    req = fabrication.approve_fabrication_request(enga.caller, req.pk, expected_version=req.row_version)
    refused(
        lambda: fabrication.accept_fabrication_request(engo.caller, req.pk, expected_version=req.row_version),
        "ACCESS_DENIED",
    )
    req = fabrication.accept_fabrication_request(supo.caller, req.pk, expected_version=req.row_version)
    p1 = fabrication.add_supplier_promise(supo.caller, req.pk, promised_date=dt.date(2030, 1, 1))
    p2 = fabrication.add_supplier_promise(supo.caller, req.pk, promised_date=dt.date(2030, 1, 5))
    assert (p1.seq, p2.seq) == (1, 2)
    req.refresh_from_db()
    req = fabrication.start_fabrication(supo.caller, req.pk, expected_version=req.row_version)
    req = fabrication.announce_ready(supo.caller, req.pk, expected_version=req.row_version)
    assert req.status == "READY_ANNOUNCED" and req.received_quantity == 0  # a notice, not a receipt (SUP-03)
    return d, req


def test_six_stages_receipt_by_toolroom_only_and_fit(eng: dict[str, Who]) -> None:
    supo, trk, enga = eng["supo"], eng["trk"], eng["enga"]
    _d, req = fabrication_in_progress(eng, quantity=3)
    loc = f3.location()
    refused(
        lambda: toolroom.record_receipt(
            supo.caller, req.pk, received_quantity=1, location_id=loc.pk, idempotency_key=uuid.uuid4()
        ),
        "ACCESS_DENIED",
    )  # Supply never posts a physical receipt (DEC-064)
    k = uuid.uuid4()
    r1, rep = toolroom.record_receipt(
        trk.caller, req.pk, received_quantity=2, quarantined_quantity=1, location_id=loc.pk, idempotency_key=k
    )
    assert not rep
    assert toolroom.record_receipt(
        trk.caller, req.pk, received_quantity=2, quarantined_quantity=1, location_id=loc.pk, idempotency_key=k
    ) == (r1, True)
    req.refresh_from_db()
    assert (req.status, req.received_quantity, req.quarantined_quantity) == ("PARTIALLY_RECEIVED", 1, 1)
    refused(
        lambda: toolroom.record_receipt(
            trk.caller, req.pk, received_quantity=2, location_id=loc.pk, idempotency_key=uuid.uuid4()
        ),
        "STATE_TRANSITION_NOT_ALLOWED",
        Reason.RECEIPT_EXCEEDS_REQUEST,
    )
    toolroom.record_receipt(
        trk.caller, req.pk, received_quantity=1, location_id=loc.pk, idempotency_key=uuid.uuid4()
    )
    req.refresh_from_db()
    assert req.status == "RECEIVED"
    copies = list(ToolInstance.objects.filter(tool_id=req.tool_id).order_by("created_at", "id"))
    assert len(copies) == 3 and all(ToolMovement.objects.filter(instance=c, seq=1).exists() for c in copies)
    quarantined = next(c for c in copies if c.condition == "QUARANTINED")
    refused(
        lambda: fabrication.confirm_fit(
            enga.caller, req.pk, instance_id=quarantined.pk, expected_version=req.row_version
        ),
        "STATE_TRANSITION_NOT_ALLOWED",
        Reason.FIT_NOT_POSSIBLE,
    )
    available = next(c for c in copies if c.condition == "AVAILABLE")
    done = fabrication.confirm_fit(
        enga.caller, req.pk, instance_id=available.pk, expected_version=req.row_version
    )
    assert done.status == "READY_FOR_USE"
    wrote("toolroom.receipt.post", "toolroom.receipt.posted")
    wrote("engineering.tool.confirm_fit", "engineering.tool.fit_confirmed")


def test_toolroom_moves_and_inspection_are_the_only_way_out_of_quarantine(eng: dict[str, Who]) -> None:
    trk, engo = eng["trk"], eng["engo"]
    _d, req = fabrication_in_progress(eng, quantity=1)
    loc, loc2 = f3.location(), f3.location()
    toolroom.record_receipt(
        trk.caller,
        req.pk,
        received_quantity=1,
        quarantined_quantity=1,
        location_id=loc.pk,
        idempotency_key=uuid.uuid4(),
    )
    inst = ToolInstance.objects.get(tool_id=req.tool_id)
    refused(
        lambda: toolroom.move_instance(
            engo.caller, inst.pk, movement_kind="MOVE", to_location_id=loc2.pk, idempotency_key=uuid.uuid4()
        ),
        "ACCESS_DENIED",
    )  # Engineering never moves a copy
    k = uuid.uuid4()
    mv, rep = toolroom.move_instance(
        trk.caller, inst.pk, movement_kind="MOVE", to_location_id=loc2.pk, idempotency_key=k
    )
    assert not rep and mv.seq == 2 and mv.to_condition == "QUARANTINED"
    assert toolroom.move_instance(
        trk.caller, inst.pk, movement_kind="MOVE", to_location_id=loc2.pk, idempotency_key=k
    ) == (mv, True)
    refused(
        lambda: toolroom.move_instance(
            trk.caller, inst.pk, movement_kind="CONDITION", idempotency_key=uuid.uuid4()
        ),
        "VALIDATION_FAILED",
        Reason.MOVEMENT_KIND_INVALID,
    )
    toolroom.inspect_instance(
        trk.caller,
        inst.pk,
        result_condition="AVAILABLE",
        location_id=loc2.pk,
        reason="بازرسی سالم",
        idempotency_key=uuid.uuid4(),
    )
    inst.refresh_from_db()
    assert inst.condition == "AVAILABLE" and inst.last_movement.movement_kind == "INSPECTION"
    assert list(ToolMovement.objects.filter(instance=inst).order_by("seq").values_list("seq", flat=True)) == [
        1,
        2,
        3,
    ]
    from platform_core.engineering.models import ToolLocationProjection
    from platform_core.engineering.projection import CONSUMER
    from platform_core.integration import dispatcher
    from platform_core.models import InboxEvent

    assert not ToolLocationProjection.objects.filter(
        tool_id=req.tool_id
    ).exists()  # REV-0337: no direct write
    stats = dispatcher.drain()
    assert stats.dead_lettered == 0 and stats.delivered >= 3
    proj = ToolLocationProjection.objects.get(tool_kind="DIE", tool_id=req.tool_id)
    assert (proj.copies_total, proj.copies_available, proj.copies_quarantined) == (1, 1, 0)
    last = OutboxEvent.objects.filter(event_type="toolroom.instance.moved").order_by("-created_at", "-id")[0]
    assert proj.source_event_id is not None and proj.as_of is not None
    processed = InboxEvent.objects.filter(consumer=CONSUMER).count()
    assert processed == 3 and InboxEvent.objects.filter(consumer=CONSUMER, event_id=last.event_id).exists()
    # at-least-once delivery: the same event again changes nothing (inbox dedupe + state rebuild)
    from platform_core.engine.consumers import process_once
    from platform_core.engine.outbox import _envelope
    from platform_core.engineering.projection import HANDLER

    assert process_once(HANDLER, _envelope(last, 2)) is False
    assert InboxEvent.objects.filter(consumer=CONSUMER).count() == processed
    proj2 = ToolLocationProjection.objects.get(pk=proj.pk)
    assert (proj2.copies_total, proj2.copies_available) == (1, 1)


def test_fabrication_of_a_cliche_needs_customer_artwork(eng: dict[str, Who]) -> None:
    engo = eng["engo"]
    crev = _approved_cliche_revision(eng, artwork=False)
    refused(
        lambda: fabrication.create_fabrication_request(
            engo.caller,
            tool_kind="cliche",
            revision_id=crev.pk,
            need_type="NEW",
            quantity=1,
            idempotency_key=uuid.uuid4(),
        ),
        "STATE_TRANSITION_NOT_ALLOWED",
        Reason.CLICHE_CUSTOMER_NOT_APPROVED,
    )


def test_mfa_is_required_for_approvals(eng: dict[str, Who]) -> None:
    no_mfa = holder("engineering_approver", mfa=False)
    _d, drev = _approved_die_revision(eng)
    refused(
        lambda: die_codes.issue_die_code(no_mfa.caller, drev.die_id, idempotency_key=uuid.uuid4()),
        "MFA_REQUIRED",
    )


def test_staging_rows_untouched(eng: dict[str, Who]) -> None:
    """Sanity: the engine never writes the staging area (Excel evidence stays read-only)."""
    before = StagingRow.objects.count()
    _approved_die_revision(eng)
    assert StagingRow.objects.count() == before


_ = (DxfArtifact, DxfExtractionRun, ErrorCode)
