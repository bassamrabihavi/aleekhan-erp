"""PHASE_03 / 03.4 HTTP flows against PostgreSQL (real sessions, committed rows, no DB mock). Synthetic data
only: generated DXF drawings (ezdxf), ``SYN`` codes, synthetic people, products ``0xxx`` of synthetic types.

Covers the PHASE_03 pages through the HTTP layer with response-schema validation: the role matrix v3.0
(DEC-062) on the decisive writes including the owner exceptions (no die-code issue, no customer artwork, no
release), fresh MFA, maker != checker (SoD) from the engine, ETag / If-Match 412 on real records, idempotent
replay (same response, ``Idempotent-Replayed``, one effect; other body -> 422), pagination, rate limit,
request id, the stable refusal codes, the DEC-008 die-code guard, REV-0339 (near-duplicate warning, sequence
unchanged), the DEC-063 release lock, the DEC-067 at-risk marker and ENG-01..ENG-05.
"""

from __future__ import annotations

import hashlib
import io
import logging
import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.db.models.functions import Now
from django.test import Client, override_settings
from ezdxf.filemanagement import new as new_dxf

from platform_core.api.phase03.serializers import RELEASE_RULE_SET_FA
from platform_core.devtools import phase03_factories as f3
from platform_core.devtools.engine_fixtures import caller as engine_caller
from platform_core.devtools.engine_fixtures import give_role, person
from platform_core.devtools.phase01_factories import document, revision, stored_object
from platform_core.devtools.phase02_engine import chain
from platform_core.devtools.phase02_factories import product, product_type, staging
from platform_core.documents import storage
from platform_core.documents.models import DocumentRevision
from platform_core.engine.context import Actor, RequestContext
from platform_core.engineering import cliches, dxf
from platform_core.engineering.models import (
    Cliche,
    Die,
    DieCandidate,
    DieCode,
    DieRevision,
    DieTrackerEntry,
    DxfArtifact,
    ToolLocationProjection,
)
from platform_core.identity.models import User
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.toolroom.models import ToolInstance, ToolMovement, ToolReceipt

from . import openapi_contract as oc
from .phase01_api import API, body, code, get, idem, if_match, post, session_client
from .threads import run_concurrently

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
logging.getLogger("ezdxf").setLevel(logging.WARNING)
SYS = RequestContext(Actor.system())
E = "/engineering"


# ---------------------------------------------------------------------------------------------- helpers
def holder(*roles: str) -> User:
    u = person()
    for r in roles:
        give_role(u, r)
    return u


class Team:
    """One holder per matrix v3.0 role (two engineering approvers for maker != checker)."""

    def __init__(self) -> None:
        self.engo = holder("engineering_officer")
        self.enga = holder("engineering_approver")
        self.enga2 = holder("engineering_approver")
        self.supo = holder("supply_officer")
        self.trk = holder("toolroom_keeper")
        self.cm = holder("commercial_manager")
        self.owner = holder("owner_admin")
        self.viewer = holder("management_viewer")
        self.po = holder("planning_officer")
        self.employee = holder("employee")
        self.c: dict[str, Client] = {
            k: session_client(v) for k, v in vars(self).items() if isinstance(v, User)
        }


def fmt(tpl: str, ids: dict[str, Any] | None) -> str:
    return tpl.format(**{k: str(v) for k, v in (ids or {}).items()})


def call(
    c: Client, method: str, tpl: str, data: Any = None, *, ids: Any = None, params: Any = None, **h: Any
) -> Any:
    path = fmt(tpl, ids)
    if method == "get":
        return get(c, path, params, **h)
    return post(c, path, data, **h)


def ok(r: Any, tpl: str, method: str = "post", status: int = 200) -> dict[str, Any]:
    assert r.status_code == status, (method, tpl, r.status_code, r.content[:600])
    oc.validate_response(tpl, method, r)
    out: dict[str, Any] = body(r)
    return out


def refused(
    r: Any, tpl: str, method: str, status: int, top: str, reason: str | None = None
) -> dict[str, Any]:
    assert r.status_code == status and code(r) == top, (tpl, r.status_code, r.content[:600])
    if reason is not None:
        assert body(r)["errors"][0]["code"] == reason, body(r)
    oc.validate_response(tpl, method, r)
    out: dict[str, Any] = body(r)
    return out


def drawing(groups: int = 2, seed: str = "") -> bytes:
    doc = new_dxf("R2013")
    doc.header["$INSUNITS"] = 5
    msp = doc.modelspace()
    for g in range(groups):
        x = g * 100.0
        msp.add_lwpolyline([(x, 0), (x + 50, 0), (x + 50, 30), (x, 30)], close=True, dxfattribs={"color": 1})
        msp.add_text(f"تیغه ساختگی {g} {seed}", dxfattribs={"height": 2}).set_placement((x + 5, 5))
    s = io.StringIO()
    doc.write(s)
    return s.getvalue().encode("utf-8")


def stored_dxf(uploader: User, data: bytes, name: str = "syn_V2_05.06.07.dxf") -> DocumentRevision:
    """A CLEAN ``dxf`` document revision whose bytes really are in the (temporary) encrypted store."""
    key = storage.new_storage_key()
    key_ref = storage.write(key, data)
    obj = stored_object(
        sha256=hashlib.sha256(data).hexdigest(), size=len(data), storage_key=key, key_ref=key_ref
    )
    rev = revision(document(uploader), uploader, obj=obj, upload_type_id="dxf", original_name=name)
    DocumentRevision.objects.filter(pk=rev.pk).update(
        scan_status="CLEAN", scanned_at=Now(), scanner_version="syn"
    )
    rev.refresh_from_db()
    return rev


@pytest.fixture(autouse=True)
def phase03_counters() -> Any:
    """The EC- / TP- / TF- counter rows committed here survive the flush (the counter refuses DELETE and
    TRUNCATE) and would make later round trips below 0034 refuse; remove them like test_phase03_migrations."""
    yield
    from .test_phase03_migrations import _drop_synthetic_new_kind_counters

    _drop_synthetic_new_kind_counters()


@pytest.fixture
def store(settings: Any, tmp_path: Any) -> None:
    settings.ALEEKHAN_DOCUMENT_STORAGE_ROOT = str(tmp_path)


def wrote(action: str, event: str) -> None:
    assert AuditEvent.objects.filter(action=action).exists(), action
    assert OutboxEvent.objects.filter(event_type=event).exists(), event


def _caller(u: User) -> Any:
    return engine_caller(u, mfa=True)


def active_rule(t: Team, ptype: Any, seg: str = "07") -> None:
    """A synthetic die-code rule activated through the ENGINE from a synthetic tracker imported by the
    server-side reader (03.6, REV-0334)."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        f3.activate_golden_rule(_caller(t.enga), _caller(t.enga2), ptype, seg, tmp)


# ======================================================================================= page 7 (ENG-01)
@pytest.mark.usefixtures("store")
def test_dxf_register_same_bytes_approve_current_and_queue_extraction() -> None:
    t = Team()
    _style, sr = chain()
    data = drawing(2)
    rev1 = stored_dxf(t.engo, data, "syn_V1.dxf")
    L = f"{E}/dxf-artifacts"
    key = idem()
    a = ok(
        call(t.c["engo"], "post", L, {"document_revision_id": str(rev1.pk), "purpose": "DIE"}, **key),
        L,
        status=201,
    )
    assert a["status"] == "REGISTERED" and a["source_unit"] == "CM" and a["registered_by"] == str(t.engo.pk)
    # replay: same response, one artifact; another body under the key -> 422
    r = call(t.c["engo"], "post", L, {"document_revision_id": str(rev1.pk), "purpose": "DIE"}, **key)
    assert ok(r, L, status=201) == a and r["Idempotent-Replayed"] == "true"
    refused(
        call(t.c["engo"], "post", L, {"document_revision_id": str(rev1.pk), "purpose": "JIG"}, **key),
        L,
        "post",
        422,
        "IDEMPOTENCY_KEY_REUSED",
    )
    # C-23: the same bytes under another name -> the existing artifact (200) with the alias
    rev2 = stored_dxf(t.engo, data, "syn_copy.dxf")
    same = ok(call(t.c["engo"], "post", L, {"document_revision_id": str(rev2.pk)}, **idem()), L)
    assert same["dxf_artifact_id"] == a["dxf_artifact_id"] and same["aliases"] == ["syn_copy.dxf"]
    again = ok(call(t.c["engo"], "post", L, {"document_revision_id": str(rev2.pk)}, **idem()), L)
    assert again["row_version"] == same["row_version"]  # nothing to change: one audit row, no new version
    assert DxfArtifact.objects.count() == 1
    # a quarantined revision is never registered (SEC-03)
    dirty = f3.dxf_document_revision(t.engo, clean=False)
    refused(
        call(t.c["engo"], "post", L, {"document_revision_id": str(dirty.pk)}, **idem()),
        L,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "DOCUMENT_NOT_CLEAN",
    )
    # roles: viewer has no dxf.read; supply cannot import
    refused(call(t.c["viewer"], "get", L), L, "get", 403, "ACCESS_DENIED")
    refused(
        call(t.c["supo"], "post", L, {"document_revision_id": str(rev1.pk)}, **idem()),
        L,
        "post",
        403,
        "ACCESS_DENIED",
    )
    # approve CURRENT (DEC-029): officer 403; approver without fresh MFA 401; stale If-Match 412; owner may
    A = f"{L}/{{dxf_artifact_id}}/approve-current"
    ids = {"dxf_artifact_id": a["dxf_artifact_id"]}
    payload = {"purpose": "PATTERN", "style_revision_id": str(sr.pk)}
    refused(
        call(t.c["engo"], "post", A, payload, ids=ids, **if_match(same["row_version"])),
        A,
        "post",
        403,
        "ACCESS_DENIED",
    )
    no_mfa = session_client(t.enga, mfa=False)
    refused(
        call(no_mfa, "post", A, payload, ids=ids, **if_match(same["row_version"])),
        A,
        "post",
        401,
        "MFA_REQUIRED",
    )
    refused(
        call(t.c["owner"], "post", A, payload, ids=ids, **if_match(1)), A, "post", 412, "VERSION_CONFLICT"
    )
    cur = ok(call(t.c["owner"], "post", A, payload, ids=ids, **if_match(same["row_version"])), A)
    assert cur["status"] == "CURRENT_APPROVED" and cur["approved_by"] == str(t.owner.pk)
    G = f"{L}/{{dxf_artifact_id}}"
    got = call(t.c["engo"], "get", G, ids=ids)
    assert ok(got, G, "get")["status"] == "CURRENT_APPROVED" and got["ETag"] == f'"{cur["row_version"]}"'
    wrote("engineering.dxf_artifact.approve", "engineering.dxf_artifact.approved")
    # extraction: 202 QUEUED, the same run again; the parser never issues a code (ENG-02)
    X = f"{L}/{{dxf_artifact_id}}/extraction-runs"
    run = ok(call(t.c["engo"], "post", X, {}, ids=ids, **idem()), X, status=202)
    assert run["state"] == "QUEUED" and run["candidate_count"] is None
    assert (
        ok(call(t.c["engo"], "post", X, {}, ids=ids, **idem()), X, status=202)["extraction_run_id"]
        == run["extraction_run_id"]
    )
    dxf.execute_extraction(SYS, uuid.UUID(run["extraction_run_id"]))
    R = f"{E}/extraction-runs/{{extraction_run_id}}"
    done = ok(call(t.c["engo"], "get", R, ids={"extraction_run_id": run["extraction_run_id"]}), R, "get")
    assert done["state"] == "SUCCEEDED" and done["candidate_count"] == 2
    listed = ok(call(t.c["engo"], "get", X, ids=ids), X, "get")
    assert [x["extraction_run_id"] for x in listed["items"]] == [run["extraction_run_id"]]
    C = f"{E}/die-candidates"
    cands = ok(call(t.c["engo"], "get", C, params={"extraction_run_id": run["extraction_run_id"]}), C, "get")
    assert [x["group_index"] for x in cands["items"]] == [0, 1]
    assert all(x["linked_die_code"] is None and x["status"] == "EXTRACTED" for x in cands["items"])
    assert not DieCode.objects.exists()
    K = f"{L}/counts"
    counts = ok(call(t.c["engo"], "get", K, params={"dxf_artifact_id": a["dxf_artifact_id"]}), K, "get")
    assert counts["artifacts"]["total"] == 1 and counts["candidates"]["by_status"]["EXTRACTED"] == 2
    assert counts["die_codes_reserved"] == {"available": False, "count": None, "decision_id": "DEC-008"}
    # list filters + search
    found = ok(call(t.c["engo"], "get", L, params={"q": "syn_V1", "status": "CURRENT_APPROVED"}), L, "get")
    assert [x["dxf_artifact_id"] for x in found["items"]] == [a["dxf_artifact_id"]]
    refused(call(t.c["engo"], "get", L, params={"status": "NOPE"}), L, "get", 400, "VALIDATION_FAILED")


@pytest.mark.usefixtures("store")
def test_candidate_triage_proposes_a_draft_die_without_a_code_and_registers_it() -> None:
    """ENG-02: triage never issues a code; similar dies are a display hint only."""
    t = Team()
    data = drawing(2, seed="triage")
    art, _created = dxf.register_dxf_artifact(
        _caller(t.engo), document_revision_id=stored_dxf(t.engo, data).pk, purpose="DIE"
    )
    run, _ = dxf.start_extraction(_caller(t.engo), art.pk)
    dxf.execute_extraction(SYS, run.pk)
    c1, c2 = DieCandidate.objects.filter(extraction_run=run).order_by("group_index")
    existing = f3.die(t.engo, die_name=c1.candidate_name_normalized or "x")
    S = f"{E}/die-candidates/{{die_candidate_id}}/similar-dies"
    sim = ok(call(t.c["engo"], "get", S, ids={"die_candidate_id": c1.pk}), S, "get")
    assert [x["die_id"] for x in sim["items"]] == [str(existing.pk)] and sim["truncated"] is False
    T = f"{E}/die-candidates/{{die_candidate_id}}/triage"
    p = product(product_type(), "0012")
    refused(
        call(
            t.c["viewer"], "post", T, {"decision": "REJECT"}, ids={"die_candidate_id": c1.pk}, **if_match(1)
        ),
        T,
        "post",
        403,
        "ACCESS_DENIED",
    )
    refused(
        call(
            t.c["engo"],
            "post",
            T,
            {"decision": "REJECT"},
            ids={"die_candidate_id": c2.pk},
            **if_match(c2.row_version),
        ),
        T,
        "post",
        400,
        "VALIDATION_FAILED",
        "REQUIRED",
    )
    tri = ok(
        call(
            t.c["engo"],
            "post",
            T,
            {"decision": "PROPOSE_NEW", "new_die": {"material": "WOOD", "product_id": str(p.pk)}},
            ids={"die_candidate_id": c1.pk},
            **if_match(c1.row_version),
        ),
        T,
    )
    assert tri["status"] == "TRIAGED" and tri["linked_die_id"] and tri["linked_die_code"] is None
    assert not DieCode.objects.filter(die_id=tri["linked_die_id"]).exists()
    Rg = f"{E}/die-candidates/{{die_candidate_id}}/register"
    reg = ok(
        call(t.c["engo"], "post", Rg, {}, ids={"die_candidate_id": c1.pk}, **if_match(tri["row_version"])), Rg
    )
    assert reg["status"] == "LINKED_TO_TRACKER"
    D = f"{E}/dies/{{die_id}}"
    die = ok(call(t.c["viewer"], "get", D, ids={"die_id": tri["linked_die_id"]}), D, "get")
    assert die["status"] == "DRAFT" and die["code_status"] == "NONE" and die["die_code"] is None
    assert {x["section"] for x in die["unavailable"]} == {"serial_usage", "rahkaran_reconciliation"}


def _tracker_entry(code: str | None, name: str, product_ref: str) -> DieTrackerEntry:
    batch, row = staging("Sheet3")
    return DieTrackerEntry.objects.create(
        source_kind="CODE_REGISTER",
        die_code=code,  # type: ignore[misc]  # nullable Code14
        die_code_raw=code,
        code_validation="VALID" if code else "EMPTY",
        die_name_raw=name,
        product_ref_raw=product_ref,
        aleekhan_description="تیغه الف",
        rahkaran_description="تيغه الف",
        provenance_kind="LEG",
        import_batch=batch,
        staging_row=row,
    )


def test_tracker_links_are_suggested_confirmed_once_and_revoked() -> None:
    """DEC-007 C: the tracker is read-only evidence; a person confirms one link per row."""
    t = Team()
    p = product(product_type(), "0042")
    d1 = f3.die(t.engo, die_name="تیغه الف ساختگی", product=p)
    d2 = f3.die(t.engo, die_name="تیغه ب ساختگی")
    entry = _tracker_entry(None, "تیغه  الف ساختگی", "0042")
    ids = {"tracker_entry_id": entry.pk}
    G = f"{E}/die-tracker-entries/{{tracker_entry_id}}"
    row = ok(call(t.c["supo"], "get", G, ids=ids), G, "get")
    assert (
        row["match_status"] == "SAME"
        and row["die_code"] is None
        and row["provenance"]["provenance_kind"] == "LEG"
    )
    S = f"{E}/die-tracker-entries/{{tracker_entry_id}}/link-suggestions"
    refused(call(t.c["viewer"], "post", S, {}, ids=ids, **idem()), S, "post", 403, "ACCESS_DENIED")
    sug = ok(call(t.c["engo"], "post", S, {}, ids=ids, **idem()), S)
    assert [(x["die_id"], x["basis"], x["status"]) for x in sug["items"]] == [
        (str(d1.pk), "NAME_PRODUCT", "SUGGESTED")
    ]
    none = ok(call(t.c["engo"], "post", S, {}, ids=ids, **idem()), S)
    assert none["items"] == []  # nothing new: one audit row, no new link
    Ls = f"{E}/die-tracker-entries/{{tracker_entry_id}}/links"
    manual = ok(call(t.c["engo"], "post", Ls, {"die_id": str(d2.pk)}, ids=ids, **idem()), Ls, status=201)
    assert manual["basis"] == "MANUAL" and manual["suggested_by_system"] is False
    Dc = f"{E}/die-tracker-links/{{tracker_link_id}}/decide"
    first = sug["items"][0]
    conf = ok(
        call(
            t.c["engo"],
            "post",
            Dc,
            {"decision": "CONFIRMED"},
            ids={"tracker_link_id": first["tracker_link_id"]},
            **if_match(first["row_version"]),
        ),
        Dc,
    )
    assert conf["status"] == "CONFIRMED" and conf["decided_by"] == str(t.engo.pk)
    refused(
        call(
            t.c["engo"],
            "post",
            Dc,
            {"decision": "CONFIRMED"},
            ids={"tracker_link_id": manual["tracker_link_id"]},
            **if_match(manual["row_version"]),
        ),
        Dc,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "TRACKER_ENTRY_ALREADY_LINKED",
    )
    assert ok(call(t.c["engo"], "get", G, ids=ids), G, "get")["confirmed_die_id"] == str(d1.pk)
    gone = ok(
        call(
            t.c["enga"],
            "post",
            Dc,
            {"decision": "REVOKED", "reason": "ردیف اشتباه"},
            ids={"tracker_link_id": first["tracker_link_id"]},
            **if_match(conf["row_version"]),
        ),
        Dc,
    )
    assert gone["status"] == "REVOKED"
    links = ok(call(t.c["engo"], "get", Ls, ids=ids), Ls, "get")
    assert {x["status"] for x in links["items"]} == {"REVOKED", "SUGGESTED"}
    assert DieTrackerEntry.objects.get(pk=entry.pk).die_name_raw == "تیغه  الف ساختگی"  # evidence untouched


# ====================================================================================== die codes (DEC-008)
def test_die_code_reserve_guard_owner_exception_confirm_sod_and_near_duplicate_warning() -> None:
    t = Team()
    ptype = product_type()
    p = product(ptype, "0012")
    d1 = f3.die(t.engo, die_name="تیغه اول", product=p)
    d4 = f3.die(t.engo, die_name="تیغه  اول", product=p)  # extra space: another Excel key (REV-0333)
    d5 = f3.die(t.engo, die_name="تیغه دوم", product=p, material="METAL")
    R = f"{E}/dies/{{die_id}}/die-codes"
    # DEC-008 guard: no ACTIVE rule revision -> 409 RULE_NOT_APPROVED
    g = refused(
        call(t.c["enga"], "post", R, {}, ids={"die_id": d1.pk}, **idem()),
        R,
        "post",
        409,
        "RULE_NOT_APPROVED",
        "NO_ACTIVE_DIE_CODE_RULE",
    )
    assert g["decision_id"] == "DEC-008"
    active_rule(t, ptype)
    # DEC-062: engineering_approver only - not the officer, not the owner
    for who in ("engo", "owner", "viewer"):
        refused(
            call(t.c[who], "post", R, {}, ids={"die_id": d1.pk}, **idem()), R, "post", 403, "ACCESS_DENIED"
        )
    key = idem()
    r1 = call(t.c["enga"], "post", R, {}, ids={"die_id": d1.pk}, **key)
    c1 = ok(r1, R, status=201)
    assert c1["warnings"] == [] and c1["die_code"]["status"] == "RESERVED"
    code1 = c1["die_code"]["code"]
    assert isinstance(code1, str) and code1 == f"{f3.SYN_PREFIX}07001201" + "01"
    replay = call(t.c["enga"], "post", R, {}, ids={"die_id": d1.pk}, **key)
    assert ok(replay, R, status=201) == c1 and replay["Idempotent-Replayed"] == "true"
    assert DieCode.objects.filter(die_id=d1.pk).count() == 1
    refused(
        call(t.c["enga"], "post", R, {}, ids={"die_id": d1.pk}, **idem()),
        R,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "DIE_CODE_ALREADY_ISSUED",
    )
    # REV-0339: the near-duplicate name is reserved with its OWN formula number and a non-blocking warning
    c4 = ok(call(t.c["enga"], "post", R, {}, ids={"die_id": d4.pk}, **idem()), R, status=201)
    assert c4["die_code"]["code"] == f"{f3.SYN_PREFIX}07001201" + "02"
    assert [w["code"] for w in c4["warnings"]] == ["NEAR_DUPLICATE_DIE_NAME"]
    assert c4["warnings"][0]["die_code_ids"] == [c1["die_code"]["die_code_id"]]
    assert c4["warnings"][0]["codes"] == [code1]
    c5 = ok(call(t.c["enga"], "post", R, {}, ids={"die_id": d5.pk}, **idem()), R, status=201)
    assert c5["warnings"] == [] and c5["die_code"]["code"] == f"{f3.SYN_PREFIX}07001202" + "03"
    # confirm: issuer != confirmer (SoD), stale If-Match 412
    Cf = f"{E}/die-codes/{{die_code_id}}/confirm"
    cid = {"die_code_id": c1["die_code"]["die_code_id"]}
    v = c1["die_code"]["row_version"]
    refused(
        call(t.c["enga"], "post", Cf, {}, ids=cid, **if_match(v)),
        Cf,
        "post",
        403,
        "SELF_APPROVAL_FORBIDDEN",
        "CONFIRMER_IS_ISSUER",
    )
    refused(
        call(t.c["enga2"], "post", Cf, {}, ids=cid, **if_match(v + 5)), Cf, "post", 412, "VERSION_CONFLICT"
    )
    conf = ok(call(t.c["enga2"], "post", Cf, {}, ids=cid, **if_match(v)), Cf)
    assert conf["status"] == "CONFIRMED" and conf["confirmed_by"] == str(t.enga2.pk)
    Cn = f"{E}/die-codes/{{die_code_id}}/cancel"
    cid5 = {"die_code_id": c5["die_code"]["die_code_id"]}
    refused(
        call(t.c["enga"], "post", Cn, {"reason": "x"}, ids=cid5, **if_match(1)),
        Cn,
        "post",
        400,
        "VALIDATION_FAILED",
    )
    gone = ok(
        call(
            t.c["enga"],
            "post",
            Cn,
            {"reason": "لغو آزمایشی"},
            ids=cid5,
            **if_match(c5["die_code"]["row_version"]),
        ),
        Cn,
    )
    assert gone["status"] == "CANCELLED"
    # REV-0335: a plain reserve never re-issues a cancelled key (only reissueDieCode, see the next test)
    refused(
        call(t.c["enga"], "post", R, {}, ids={"die_id": d5.pk}, **idem()),
        R,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "DIE_CODE_IN_REGISTRY",
    )
    # read models: registry list / detail, validate (pure), rule list without prefix or type table
    L = f"{E}/die-codes"
    listed = ok(call(t.c["viewer"], "get", L, params={"die_id": str(d1.pk)}), L, "get")
    assert [x["code"] for x in listed["items"]] == [code1]
    V = f"{E}/die-codes/validate"
    before = AuditEvent.objects.count()
    val = ok(call(t.c["viewer"], "post", V, {"code": code1}), V)
    assert val == {
        "valid": True,
        "reasons": [],
        "in_registry": True,
        "registry_status": "CONFIRMED",
        "in_tracker": False,
    }
    bad = ok(call(t.c["viewer"], "post", V, {"code": "12345"}), V)
    assert bad["valid"] is False and bad["reasons"] == ["DIE_CODE_FORMAT"]
    assert AuditEvent.objects.count() == before  # side-effect free
    Ru = f"{E}/die-code-rules"
    rules = ok(call(t.c["viewer"], "get", Ru), Ru, "get")
    assert [x["status"] for x in rules["items"]] == ["ACTIVE"]
    assert "prefix_segment" not in rules["items"][0] and "rule_spec" not in rules["items"][0]
    D = f"{E}/dies/{{die_id}}"
    die = ok(call(t.c["viewer"], "get", D, ids={"die_id": d1.pk}), D, "get")
    assert (die["die_code"], die["code_status"], die["product_no"]) == (code1, "CONFIRMED", "0012")
    wrote("engineering.die_code.issue", "engineering.die_code.reserved")


def test_die_code_reissue_after_cancel_only_by_engineering_approver_with_reason() -> None:
    """DEC-008 amendment 2026-12-08 (REV-0335): the cancelled code of a die comes back only through the
    explicit re-issue (engineering_approver, MFA, mandatory reason; audit + outbox), with the same code."""
    t = Team()
    ptype = product_type()
    active_rule(t, ptype)
    p = product(ptype, "0013")
    d = f3.die(t.engo, die_name="تیغه بازصدور", product=p)
    d2 = f3.die(t.engo, die_name="تیغه دیگر", product=p)
    R = f"{E}/dies/{{die_id}}/die-codes"
    Cn = f"{E}/die-codes/{{die_code_id}}/cancel"
    RI = f"{E}/die-codes/{{die_code_id}}/reissue"
    Cf = f"{E}/die-codes/{{die_code_id}}/confirm"
    first = ok(call(t.c["enga"], "post", R, {}, ids={"die_id": d.pk}, **idem()), R, status=201)["die_code"]
    other = ok(call(t.c["enga"], "post", R, {}, ids={"die_id": d2.pk}, **idem()), R, status=201)["die_code"]
    code = first["code"]
    assert code == f"{f3.SYN_PREFIX}07001301" + "01"
    old = {"die_code_id": first["die_code_id"]}
    gone = ok(
        call(t.c["enga"], "post", Cn, {"reason": "لغو آزمایشی"}, ids=old, **if_match(first["row_version"])),
        Cn,
    )
    assert gone["status"] == "CANCELLED" and gone["reissue_of"] is None
    v = gone["row_version"]
    reason = {"reason": "تأیید رئیس مهندسی: بازصدور آزمایشی"}
    # never automatic: the plain reserve keeps refusing the cancelled key
    refused(
        call(t.c["enga"], "post", R, {}, ids={"die_id": d.pk}, **idem()),
        R,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "DIE_CODE_IN_REGISTRY",
    )
    # engineering_approver only (matrix v3.0): not the officer, not the owner, not the viewer, not planning
    for who in ("engo", "owner", "viewer", "po", "employee"):
        refused(
            call(t.c[who], "post", RI, reason, ids=old, **if_match(v)),
            RI,
            "post",
            403,
            "ACCESS_DENIED",
        )
    no_mfa = session_client(t.enga, mfa=False)
    refused(call(no_mfa, "post", RI, reason, ids=old, **if_match(v)), RI, "post", 401, "MFA_REQUIRED")
    # the reason is mandatory (at least 3 characters)
    for bad in ({}, {"reason": ""}, {"reason": "x"}):
        refused(
            call(t.c["enga"], "post", RI, bad, ids=old, **if_match(v)),
            RI,
            "post",
            400,
            "VALIDATION_FAILED",
        )
    refused(
        call(t.c["enga"], "post", RI, reason, ids=old, **if_match(v + 3)),
        RI,
        "post",
        412,
        "VERSION_CONFLICT",
    )
    refused(
        call(
            t.c["enga"],
            "post",
            RI,
            reason,
            ids={"die_code_id": other["die_code_id"]},
            **if_match(other["row_version"]),
        ),
        RI,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "DIE_CODE_NOT_CANCELLED",
    )
    assert DieCode.objects.filter(die_id=d.pk).count() == 1  # nothing written by the refusals
    key = if_match(v)  # one Idempotency-Key for the call and its replay
    r = call(t.c["enga"], "post", RI, reason, ids=old, **key)
    out = ok(r, RI, status=201)
    new = out["die_code"]
    assert (new["code"], new["status"], new["die_id"]) == (code, "RESERVED", str(d.pk))
    assert new["die_code_id"] != first["die_code_id"] and new["reissue_of"] == first["die_code_id"]
    assert new["reissue_reason"] == reason["reason"] and new["issued_by"] == str(t.enga.pk)
    replay = call(t.c["enga"], "post", RI, reason, ids=old, **key)
    assert ok(replay, RI, status=201) == out and replay["Idempotent-Replayed"] == "true"
    assert DieCode.objects.filter(die_id=d.pk).count() == 2
    assert DieCode.objects.get(pk=first["die_code_id"]).status == "CANCELLED"  # the cancelled row stays
    audit = AuditEvent.objects.get(action="engineering.die_code.reissue", resource_id=new["die_code_id"])
    assert audit.reason == reason["reason"] and audit.actor_id == t.enga.pk
    assert audit.scope["reissue_of"] == first["die_code_id"] and "REV-0335" in audit.scope["decided_by"]
    assert audit.before == {"status": "CANCELLED", "die_code_id": first["die_code_id"], "code": code}
    assert (
        OutboxEvent.objects.filter(
            event_type="engineering.die_code.reissued", aggregate_id=new["die_code_id"]
        ).count()
        == 1
    )
    # one re-issue per cancelled row
    refused(
        call(t.c["enga2"], "post", RI, reason, ids=old, **if_match(v)),
        RI,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "DIE_CODE_ALREADY_REISSUED",
    )
    # SoD kept: the re-issuer does not confirm the re-issued row
    nid = {"die_code_id": new["die_code_id"]}
    refused(
        call(t.c["enga"], "post", Cf, {}, ids=nid, **if_match(new["row_version"])),
        Cf,
        "post",
        403,
        "SELF_APPROVAL_FORBIDDEN",
        "CONFIRMER_IS_ISSUER",
    )
    conf = ok(call(t.c["enga2"], "post", Cf, {}, ids=nid, **if_match(new["row_version"])), Cf)
    assert conf["status"] == "CONFIRMED" and conf["code"] == code
    V = f"{E}/die-codes/validate"
    val = ok(call(t.c["viewer"], "post", V, {"code": code}), V)
    assert val["in_registry"] is True and val["registry_status"] == "CONFIRMED"
    D = f"{E}/dies/{{die_id}}"
    die = ok(call(t.c["viewer"], "get", D, ids={"die_id": d.pk}), D, "get")
    assert (die["die_code"], die["code_status"]) == (code, "CONFIRMED")


def test_die_code_list_pages_a_cancelled_and_reissued_pair_once_each() -> None:
    """REV-0341: a CANCELLED row and its re-issue share the code; the cursor order ("code", "id") is
    unique, so page_size=1 lists every row exactly once (no duplicate, no gap at the page boundary)."""
    t = Team()
    ptype = product_type()
    active_rule(t, ptype)
    p = product(ptype, "0014")
    d = f3.die(t.engo, die_name="تیغه صفحه‌بندی", product=p)
    d2 = f3.die(t.engo, die_name="تیغه صفحه‌بندی دوم", product=p)
    R = f"{E}/dies/{{die_id}}/die-codes"
    Cn = f"{E}/die-codes/{{die_code_id}}/cancel"
    RI = f"{E}/die-codes/{{die_code_id}}/reissue"
    first = ok(call(t.c["enga"], "post", R, {}, ids={"die_id": d.pk}, **idem()), R, status=201)["die_code"]
    ok(call(t.c["enga"], "post", R, {}, ids={"die_id": d2.pk}, **idem()), R, status=201)
    old = {"die_code_id": first["die_code_id"]}
    gone = ok(
        call(t.c["enga"], "post", Cn, {"reason": "لغو آزمایشی"}, ids=old, **if_match(first["row_version"])),
        Cn,
    )
    again = ok(
        call(
            t.c["enga"], "post", RI, {"reason": "بازصدور آزمایشی"}, ids=old, **if_match(gone["row_version"])
        ),
        RI,
        status=201,
    )["die_code"]
    assert again["code"] == first["code"] and again["die_code_id"] != first["die_code_id"]
    expected = set(DieCode.objects.values_list("id", flat=True))
    assert len(expected) == 5  # 3 engine rows + the 2 LEGACY codes of the synthetic golden tracker (03.6)
    L = f"{E}/die-codes"
    for _attempt in range(3):  # the order must not depend on the plan PostgreSQL picks
        seen: list[str] = []
        params: dict[str, str] = {"page_size": "1"}
        while True:
            page = ok(call(t.c["viewer"], "get", L, params=params), L, "get")
            seen += [x["die_code_id"] for x in page["items"]]
            if not page["page"]["next_cursor"]:
                break
            params = {"page_size": "1", "cursor": page["page"]["next_cursor"]}
        assert len(seen) == len(set(seen)) == 5 and set(seen) == {str(x) for x in expected}
        codes = [DieCode.objects.get(pk=x).code for x in seen]
        assert codes == sorted(codes)  # still ordered by code first


def test_near_duplicate_warning_ignores_cancelled_codes() -> None:
    """REV-0343: the NEAR_DUPLICATE_DIE_NAME hint lists only live codes; a cancelled near-duplicate is not a
    code the person must cancel."""
    t = Team()
    ptype = product_type()
    active_rule(t, ptype)
    p = product(ptype, "0015")
    d1 = f3.die(t.engo, die_name="تیغه نزدیک", product=p)
    d2 = f3.die(t.engo, die_name="تیغه  نزدیک", product=p)  # extra space: another Excel key
    d3 = f3.die(t.engo, die_name="تيغه نزدیک", product=p)  # Arabic yeh: a third key, same display name
    R = f"{E}/dies/{{die_id}}/die-codes"
    Cn = f"{E}/die-codes/{{die_code_id}}/cancel"
    c1 = ok(call(t.c["enga"], "post", R, {}, ids={"die_id": d1.pk}, **idem()), R, status=201)["die_code"]
    c1_id = {"die_code_id": c1["die_code_id"]}
    ok(call(t.c["enga"], "post", Cn, {"reason": "لغو آزمایشی"}, ids=c1_id, **if_match(c1["row_version"])), Cn)
    c2 = ok(call(t.c["enga"], "post", R, {}, ids={"die_id": d2.pk}, **idem()), R, status=201)
    assert c2["warnings"] == []  # the only near-duplicate is cancelled
    c3 = ok(call(t.c["enga"], "post", R, {}, ids={"die_id": d3.pk}, **idem()), R, status=201)
    assert [w["code"] for w in c3["warnings"]] == ["NEAR_DUPLICATE_DIE_NAME"]
    assert c3["warnings"][0]["die_code_ids"] == [c2["die_code"]["die_code_id"]]  # live one only


def test_concurrent_reservations_of_one_die_give_exactly_one_code() -> None:
    t = Team()
    ptype = product_type()
    active_rule(t, ptype)
    d = f3.die(t.engo, die_name="تیغه همزمان", product=product(ptype, "0077"))
    n = 5
    clients = [session_client(holder("engineering_approver")) for _ in range(n)]

    def reserve(i: int) -> int:
        r = clients[i].post(
            f"{API}{E}/dies/{d.pk}/die-codes", "{}", content_type="application/json", **idem()
        )
        return int(r.status_code)

    statuses = run_concurrently(reserve, n)
    assert statuses.count(201) == 1 and all(s in (201, 409) for s in statuses), statuses
    assert DieCode.objects.filter(die_id=d.pk).count() == 1


def test_die_list_search_over_name_and_text_description() -> None:
    """03.5 E2E finding: ``q`` on the die list searched a CharField (die_name) and TextField (description_fa)
    together and failed with a mixed-type FieldError (HTTP 500). Normalised contains over both, ي/ی folded."""
    t = Team()
    p = product(product_type(), "0031")
    d1 = f3.die(t.engo, die_name="تیغه جستجوی دسته", product=p)
    d2 = f3.die(t.engo, die_name="تیغه دیگر", product=p, description_fa="شرح با دسته")
    f3.die(t.engo, die_name="تیغه نامرتبط", product=p)
    L = f"{E}/dies"
    found = ok(call(t.c["viewer"], "get", L, params={"q": "دسته"}), L, "get")
    assert {x["die_id"] for x in found["items"]} == {str(d1.pk), str(d2.pk)}
    folded = ok(call(t.c["viewer"], "get", L, params={"q": "جستجوي"}), L, "get")
    assert [x["die_id"] for x in folded["items"]] == [str(d1.pk)]


# ================================================================================= revisions (ENG-03)
def test_die_revision_maker_checker_owner_exception_and_412() -> None:
    t = Team()
    L = f"{E}/dies"
    die = ok(
        call(t.c["engo"], "post", L, {"die_name": "تیغه بازنگری API", "material": "WOOD"}, **idem()),
        L,
        status=201,
    )
    refused(
        call(t.c["supo"], "post", L, {"die_name": "x", "material": "WOOD"}, **idem()),
        L,
        "post",
        403,
        "ACCESS_DENIED",
    )
    art = f3.dxf_artifact(t.engo, purpose="DIE")
    Rv = f"{E}/dies/{{die_id}}/revisions"
    ids = {"die_id": die["die_id"]}
    refused(
        call(t.c["engo"], "post", Rv, {"length_mm": 12.5}, ids=ids, **idem()),
        Rv,
        "post",
        400,
        "VALIDATION_FAILED",
    )
    rev = ok(
        call(
            t.c["engo"], "post", Rv, {"dxf_artifact_id": str(art.pk), "length_mm": "120.5"}, ids=ids, **idem()
        ),
        Rv,
        status=201,
    )
    assert rev["length_mm"] == "120.500" and rev["status"] == "DRAFT"
    Sb = f"{E}/die-revisions/{{die_revision_id}}/submit"
    Ap = f"{E}/die-revisions/{{die_revision_id}}/approve"
    rid = {"die_revision_id": rev["die_revision_id"]}
    sub = ok(call(t.c["engo"], "post", Sb, {}, ids=rid, **if_match(rev["row_version"])), Sb)
    refused(
        call(t.c["engo"], "post", Ap, {}, ids=rid, **if_match(sub["row_version"])),
        Ap,
        "post",
        403,
        "ACCESS_DENIED",
    )
    refused(
        call(t.c["owner"], "post", Ap, {}, ids=rid, **if_match(rev["row_version"])),
        Ap,
        "post",
        412,
        "VERSION_CONFLICT",
    )
    done = ok(
        call(t.c["owner"], "post", Ap, {"note": "تأیید مالک"}, ids=rid, **if_match(sub["row_version"])), Ap
    )
    assert done["status"] == "APPROVED" and done["decided_by"] == str(t.owner.pk)
    # the approver may not approve what he made (SoD from the engine)
    rev2 = ok(
        call(
            t.c["enga"],
            "post",
            Rv,
            {"dxf_artifact_id": str(art.pk), "change_reason": "اصلاح"},
            ids=ids,
            **idem(),
        ),
        Rv,
        status=201,
    )
    sub2 = ok(
        call(
            t.c["enga"],
            "post",
            Sb,
            {},
            ids={"die_revision_id": rev2["die_revision_id"]},
            **if_match(rev2["row_version"]),
        ),
        Sb,
    )
    refused(
        call(
            t.c["enga"],
            "post",
            Ap,
            {},
            ids={"die_revision_id": rev2["die_revision_id"]},
            **if_match(sub2["row_version"]),
        ),
        Ap,
        "post",
        403,
        "SELF_APPROVAL_FORBIDDEN",
        "APPROVER_IS_MAKER",
    )
    listed = ok(call(t.c["viewer"], "get", Rv, ids=ids), Rv, "get")
    assert [x["revision_no"] for x in listed["items"]] == [2, 1]
    D = f"{E}/dies/{{die_id}}"
    got = ok(call(t.c["viewer"], "get", D, ids=ids), D, "get")
    assert got["status"] == "ACTIVE" and got["current_revision_id"] == done["die_revision_id"]
    # compatibility: propose -> approve (other person)
    Cp = f"{E}/dies/{{die_id}}/compatibilities"
    p = product(product_type(), "0055")
    comp = ok(call(t.c["engo"], "post", Cp, {"product_id": str(p.pk)}, ids=ids, **idem()), Cp, status=201)
    CA = f"{E}/die-compatibilities/{{die_compatibility_id}}/approve"
    ok_c = ok(
        call(
            t.c["enga"],
            "post",
            CA,
            {},
            ids={"die_compatibility_id": comp["die_compatibility_id"]},
            **if_match(comp["row_version"]),
        ),
        CA,
    )
    assert ok_c["status"] == "APPROVED"


def test_skiving_revision_regions_are_text_and_f_label_is_not_converted() -> None:
    t = Team()
    _s, sr = chain()
    L = f"{E}/skiving-plans"
    plan = ok(
        call(t.c["engo"], "post", L, {"style_revision_id": str(sr.pk), "piece_label": "رویه"}, **idem()),
        L,
        status=201,
    )
    Rv = f"{E}/skiving-plans/{{skiving_plan_id}}/revisions"
    ids = {"skiving_plan_id": plan["skiving_plan_id"]}
    rev = ok(
        call(
            t.c["engo"],
            "post",
            Rv,
            {"regions": [{"width_mm": "12", "target_f_label": "F3"}]},
            ids=ids,
            **idem(),
        ),
        Rv,
        status=201,
    )
    assert rev["regions"][0]["target_f_label"] == "F3" and rev["regions"][0]["target_thickness_mm"] is None
    assert rev["regions"][0]["width_mm"] == "12.000"
    refused(
        call(t.c["engo"], "post", Rv, {"regions": []}, ids=ids, **idem()),
        Rv,
        "post",
        400,
        "VALIDATION_FAILED",
    )
    J = f"{E}/jigs"
    jig = ok(
        call(
            t.c["engo"],
            "post",
            J,
            {"style_revision_id": str(sr.pk), "jig_type": "syn", "name_fa": "مقر"},
            **idem(),
        ),
        J,
        status=201,
    )
    K = f"{E}/jigs/counts"
    counts = ok(call(t.c["viewer"], "get", K), K, "get")
    assert counts["jigs"]["total"] == 1 and counts["ready_for_line"] == 0 and jig["physical_summary"] is None


# ====================================================================================== cliches (ENG-04)
def _imported_cliche(code_: str, length: str) -> Cliche:
    batch, row = staging("cliche")
    return Cliche.objects.create(
        cliche_code=code_,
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


def test_cliche_conflict_keep_as_separate_and_customer_artwork_is_commercial_only() -> None:
    t = Team()
    a, b = _imported_cliche("SYNC1", "10"), _imported_cliche("SYNC1", "12")
    conflict = cliches.raise_cliche_conflict(_caller(t.engo), "SYNC1")
    assert conflict is not None
    L = f"{E}/cliches"
    refused(
        call(t.c["engo"], "post", L, {"cliche_code": "SYNC1", "brand_label": "x"}, **idem()),
        L,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "CLICHE_CODE_CONFLICT",
    )
    disputed = ok(call(t.c["viewer"], "get", L, params={"disputed": "true"}), L, "get")
    assert {x["cliche_id"] for x in disputed["items"]} == {str(a.pk), str(b.pk)}
    assert all(x["open_conflict_id"] == str(conflict.pk) for x in disputed["items"])
    K = f"{E}/cliches/counts"
    counts = ok(call(t.c["viewer"], "get", K), K, "get")
    assert (counts["duplicate_codes"], counts["open_conflicts"]) == (1, 1)
    Rs = f"{E}/cliche-conflicts/{{cliche_conflict_id}}/resolve"
    ids = {"cliche_conflict_id": conflict.pk}
    G = f"{E}/cliche-conflicts/{{cliche_conflict_id}}"
    detail = ok(call(t.c["engo"], "get", G, ids=ids), G, "get")
    assert len(detail["variants"]) == 2 and detail["differences"] == ["length"]
    v = detail["row_version"]
    g = refused(
        call(t.c["enga"], "post", Rs, {"resolution": "ONE_IS_CORRECT"}, ids=ids, **if_match(v)),
        Rs,
        "post",
        409,
        "RULE_NOT_APPROVED",
        "CLICHE_RESOLUTION_NOT_DECIDED",
    )
    assert g["decision_id"] == "DEC-009"
    refused(
        call(t.c["engo"], "post", Rs, {"resolution": "KEEP_AS_SEPARATE"}, ids=ids, **if_match(v)),
        Rs,
        "post",
        403,
        "ACCESS_DENIED",
    )
    done = ok(
        call(
            t.c["owner"],
            "post",
            Rs,
            {
                "resolution": "KEEP_AS_SEPARATE",
                "new_codes": [{"cliche_id": str(b.pk), "cliche_code": "SYNC1B"}],
            },
            ids=ids,
            **if_match(v),
        ),
        Rs,
    )
    assert done["status"] == "RESOLVED" and done["resolution"] == "KEEP_AS_SEPARATE"
    assert sorted(x["cliche_code"] for x in done["variants"]) == ["SYNC1", "SYNC1B"]
    # artwork (C-88): engineering approval first; commercial_manager only (not the owner, not engineering)
    c = ok(
        call(
            t.c["engo"],
            "post",
            L,
            {"cliche_code": "SYNART1", "brand_label": "برند", "length_cm": "10", "width_cm": "5"},
            **idem(),
        ),
        L,
        status=201,
    )
    assert c["length_mm"] == "100.000" and c["source_dim_unit"] == "CM"
    Rv = f"{E}/cliches/{{cliche_id}}/revisions"
    rev = ok(
        call(
            t.c["engo"],
            "post",
            Rv,
            {"length_cm": "10", "width_cm": "5"},
            ids={"cliche_id": c["cliche_id"]},
            **idem(),
        ),
        Rv,
        status=201,
    )
    rid = {"cliche_revision_id": rev["cliche_revision_id"]}
    Sb = f"{E}/cliche-revisions/{{cliche_revision_id}}/submit"
    Ap = f"{E}/cliche-revisions/{{cliche_revision_id}}/engineering-approve"
    Cu = f"{E}/cliche-revisions/{{cliche_revision_id}}/customer-approval"
    sub = ok(call(t.c["engo"], "post", Sb, {}, ids=rid, **if_match(rev["row_version"])), Sb)
    refused(
        call(t.c["cm"], "post", Cu, {"decision": "APPROVE"}, ids=rid, **if_match(sub["row_version"])),
        Cu,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
    )
    eng_ok = ok(call(t.c["enga"], "post", Ap, {}, ids=rid, **if_match(sub["row_version"])), Ap)
    assert eng_ok["customer_approval"] == "PENDING"
    for who in ("owner", "enga"):
        refused(
            call(t.c[who], "post", Cu, {"decision": "APPROVE"}, ids=rid, **if_match(eng_ok["row_version"])),
            Cu,
            "post",
            403,
            "ACCESS_DENIED",
        )
    art = ok(
        call(
            t.c["cm"],
            "post",
            Cu,
            {"decision": "APPROVE", "note": "تأیید مشتری"},
            ids=rid,
            **if_match(eng_ok["row_version"]),
        ),
        Cu,
    )
    assert art["customer_approval"] == "APPROVED" and art["last_artwork_decision"]["decision"] == "APPROVED"
    wrote("commercial.cliche_artwork.approve", "commercial.cliche_artwork.approved")


# ===================================================================== packages (DEC-063) + change (DEC-067)
def test_package_release_runs_the_release_rules_and_change_impact_marks_at_risk_undecided() -> None:
    t = Team()
    _s, sr = chain()
    art = f3.dxf_artifact(t.engo, purpose="PATTERN", style_revision=sr)
    art = dxf.approve_dxf_artifact(_caller(t.enga), art.pk, expected_version=art.row_version)
    d = f3.die(t.engo)
    drev = f3.approve_revision(
        DieRevision, f3.die_revision(d, t.engo, f3.dxf_artifact(t.engo, purpose="DIE")), t.engo, t.enga
    )
    L = f"{E}/technical-packages"
    pkg = ok(call(t.c["engo"], "post", L, {"style_revision_id": str(sr.pk)}, **idem()), L, status=201)
    # 04.4: the release follows the DEC-075 release rule set (the PHASE_03 lock is gone)
    assert pkg["release_lock"] == {
        "locked": False,
        "reason": "RELEASE_RULE_SET",
        "decision_id": "DEC-075",
        "message_fa": RELEASE_RULE_SET_FA,
    }
    assert {i["availability"] for i in pkg["items"]} == {"NOT_AVAILABLE_IN_PHASE_03"}
    ids = {"technical_package_id": pkg["technical_package_id"]}
    Ck = f"{L}/{{technical_package_id}}/compatibility-check"
    chk = ok(call(t.c["viewer"], "post", Ck, {}, ids=ids), Ck)
    assert chk["ready"] is False and {p["code"] for p in chk["problems"]} == {
        "PATTERN_DXF_MISSING",
        "NO_TOOL_REVISION",
    }
    It = f"{L}/{{technical_package_id}}/items"
    v = pkg["row_version"]
    for kind, ref in (("PATTERN_DXF", art.pk), ("DIE_REVISION", drev.pk)):
        pkg = ok(
            call(t.c["engo"], "post", It, {"item_kind": kind, "ref_id": str(ref)}, ids=ids, **if_match(v)),
            It,
            status=201,
        )
        v = pkg["row_version"]
    refused(
        call(
            t.c["engo"], "post", It, {"item_kind": "BOM", "ref_id": str(uuid.uuid4())}, ids=ids, **if_match(v)
        ),
        It,
        "post",
        400,
        "VALIDATION_FAILED",
    )
    Sb = f"{L}/{{technical_package_id}}/submit"
    Ap = f"{L}/{{technical_package_id}}/approve"
    Rl = f"{L}/{{technical_package_id}}/release"
    pkg = ok(call(t.c["engo"], "post", Sb, {}, ids=ids, **if_match(v)), Sb)
    pkg = ok(call(t.c["owner"], "post", Ap, {}, ids=ids, **if_match(pkg["row_version"])), Ap)
    assert pkg["status"] == "APPROVED"
    refused(
        call(t.c["owner"], "post", Rl, {}, ids=ids, **if_match(pkg["row_version"])),
        Rl,
        "post",
        403,
        "ACCESS_DENIED",
    )
    # 04.4: no APPROVED BOM / OPC revision yet -> the release rule set refuses and lists the problems
    lock = refused(
        call(t.c["enga"], "post", Rl, {}, ids=ids, **if_match(pkg["row_version"])),
        Rl,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "RELEASE_HAS_PROBLEMS",
    )
    assert {"NO_APPROVED_BOM", "NO_APPROVED_OPC"} <= {e["code"] for e in lock["errors"]}
    # ECR on the packaged die revision: counted impact, at-risk is a DEC-067 marker (never a number)
    C = f"{E}/change-requests"
    ecr = ok(
        call(
            t.c["po"],
            "post",
            C,
            {"target_kind": "DIE_REVISION", "target_id": str(drev.pk), "reason": "تغییر ابعاد"},
            **idem(),
        ),
        C,
        status=201,
    )
    eid = {"engineering_change_id": ecr["engineering_change_id"]}
    Es = f"{C}/{{engineering_change_id}}/submit"
    Ed = f"{C}/{{engineering_change_id}}/decide"
    ecr = ok(call(t.c["po"], "post", Es, {}, ids=eid, **if_match(ecr["row_version"])), Es)
    assert ecr["impact"]["packages"] == 1
    assert ecr["impact"]["at_risk"] == {"status": "RULE_NOT_APPROVED", "decision_id": "DEC-067"}
    refused(
        call(t.c["po"], "post", Ed, {"decision": "APPROVE"}, ids=eid, **if_match(ecr["row_version"])),
        Ed,
        "post",
        403,
        "ACCESS_DENIED",
    )
    dec = ok(
        call(t.c["owner"], "post", Ed, {"decision": "APPROVE"}, ids=eid, **if_match(ecr["row_version"])), Ed
    )
    assert dec["status"] == "APPROVED"


# =========================================================================== fabrication + toolroom (ENG-05)
def test_six_fabrication_stages_one_role_each_receipt_without_double_count() -> None:
    t = Team()
    d = f3.die(t.engo)
    drev = f3.approve_revision(
        DieRevision, f3.die_revision(d, t.engo, f3.dxf_artifact(t.engo, purpose="DIE")), t.engo, t.enga
    )
    Die.objects.filter(pk=d.pk).update(current_revision=drev, status="ACTIVE")
    C = f"{E}/tool-fabrication-requests"
    payload = {
        "tool_kind": "DIE",
        "revision_id": str(drev.pk),
        "need_type": "NEW",
        "quantity": 2,
        "similar_check_note": "مشابه ندارد",
    }
    refused(call(t.c["supo"], "post", C, payload, **idem()), C, "post", 403, "ACCESS_DENIED")
    key = idem()
    req = ok(call(t.c["engo"], "post", C, payload, **key), C, status=201)
    assert (
        ok(call(t.c["engo"], "post", C, payload, **key), C, status=201)["fabrication_request_id"]
        == req["fabrication_request_id"]
    )
    assert req["stage"] == 1 and req["at_risk"] == {"status": "RULE_NOT_APPROVED", "decision_id": "DEC-067"}
    ids = {"fabrication_request_id": req["fabrication_request_id"]}
    Ap = f"{C}/{{fabrication_request_id}}/approve"
    refused(
        call(t.c["engo"], "post", Ap, {}, ids=ids, **if_match(req["row_version"])),
        Ap,
        "post",
        403,
        "ACCESS_DENIED",
    )
    req = ok(
        call(t.c["owner"], "post", Ap, {}, ids=ids, **if_match(req["row_version"])), Ap
    )  # owner exception
    S = "/supply/tool-fabrication-requests"
    Ac, St, Rd = (
        f"{S}/{{fabrication_request_id}}/accept",
        f"{S}/{{fabrication_request_id}}/start",
        f"{S}/{{fabrication_request_id}}/announce-ready",
    )
    Pr, Fu = f"{S}/{{fabrication_request_id}}/supplier-promises", f"{S}/{{fabrication_request_id}}/follow-ups"
    refused(
        call(t.c["engo"], "post", Ac, {}, ids=ids, **if_match(req["row_version"])),
        Ac,
        "post",
        403,
        "ACCESS_DENIED",
    )
    req = ok(
        call(
            t.c["supo"],
            "post",
            Ac,
            {"supplier_ref": "تأمین‌کننده ساختگی"},
            ids=ids,
            **if_match(req["row_version"]),
        ),
        Ac,
    )
    assert req["stage"] == 3
    req = ok(
        call(t.c["supo"], "post", Pr, {"promised_date": "2030-01-05"}, ids=ids, **idem()), Pr, status=201
    )
    req = ok(call(t.c["supo"], "post", Fu, {"note": "پیگیری تلفنی"}, ids=ids, **idem()), Fu, status=201)
    req = ok(call(t.c["supo"], "post", St, {}, ids=ids, **if_match(req["row_version"])), St)
    req = ok(call(t.c["supo"], "post", Rd, {}, ids=ids, **if_match(req["row_version"])), Rd)
    assert req["status"] == "READY_ANNOUNCED" and req["received_quantity"] == 0  # a notice, never a receipt
    assert [p["promised_date"] for p in req["promises"]] == ["2030-01-05"] and len(req["follow_ups"]) >= 2
    assert {x["section"] for x in req["unavailable"]} == {"rahkaran_reconciliation", "supplier_master"}
    # page 10 read models: at-risk filter / KPI are DEC-067 markers
    refused(
        call(t.c["supo"], "get", S, params={"at_risk": "true"}),
        S,
        "get",
        409,
        "RULE_NOT_APPROVED",
        "AT_RISK_NOT_DECIDED",
    )
    K = f"{S}/counts"
    counts = ok(call(t.c["viewer"], "get", K), K, "get")
    assert counts["awaiting_receipt"] == 1 and counts["at_risk"]["decision_id"] == "DEC-067"
    opened = ok(call(t.c["engo"], "get", S, params={"open": "true", "tool_kind": "DIE"}), S, "get")
    assert [x["fabrication_request_id"] for x in opened["items"]] == [req["fabrication_request_id"]]
    # stage 5: toolroom keeper only (DEC-064); replay = one receipt; never above the request
    loc = f3.location()
    Rc = "/toolroom/tool-receipts"
    rbody = {
        "fabrication_request_id": req["fabrication_request_id"],
        "received_quantity": 1,
        "quarantined_quantity": 1,
        "location_id": str(loc.pk),
        "physical_tags": ["SYN-T1"],
    }
    refused(call(t.c["supo"], "post", Rc, rbody, **idem()), Rc, "post", 403, "ACCESS_DENIED")
    rkey = idem()
    rec = ok(call(t.c["trk"], "post", Rc, rbody, **rkey), Rc, status=201)
    again = call(t.c["trk"], "post", Rc, rbody, **rkey)
    assert ok(again, Rc, status=201) == rec and again["Idempotent-Replayed"] == "true"
    assert ToolReceipt.objects.count() == 1 and len(rec["tool_instance_ids"]) == 1
    refused(
        call(
            t.c["trk"],
            "post",
            Rc,
            {k: v for k, v in rbody.items() if k != "physical_tags"} | {"received_quantity": 2},
            **idem(),
        ),
        Rc,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "RECEIPT_EXCEEDS_REQUEST",
    )
    rec2 = ok(
        call(
            t.c["trk"],
            "post",
            Rc,
            {**rbody, "quarantined_quantity": 0, "physical_tags": ["SYN-T2"]},
            **idem(),
        ),
        Rc,
        status=201,
    )
    G = f"{S}/{{fabrication_request_id}}"
    full = ok(call(t.c["engo"], "get", G, ids=ids), G, "get")
    assert (full["status"], full["received_quantity"], full["quarantined_quantity"]) == ("RECEIVED", 1, 1)
    assert len(full["receipts"]) == 2
    # movements + inspection: keeper only, If-Match on the copy, idempotent on the key
    q_inst = ToolInstance.objects.get(pk=rec["tool_instance_ids"][0])
    a_inst = ToolInstance.objects.get(pk=rec2["tool_instance_ids"][0])
    loc2 = f3.location()
    Mv = "/toolroom/tool-instances/{tool_instance_id}/move"
    In = "/toolroom/tool-instances/{tool_instance_id}/inspect"
    qid = {"tool_instance_id": q_inst.pk}
    refused(
        call(
            t.c["engo"],
            "post",
            Mv,
            {"movement_kind": "MOVE", "to_location_id": str(loc2.pk)},
            ids=qid,
            **if_match(q_inst.row_version),
        ),
        Mv,
        "post",
        403,
        "ACCESS_DENIED",
    )
    refused(
        call(
            t.c["trk"],
            "post",
            Mv,
            {"movement_kind": "MOVE", "to_location_id": str(loc2.pk)},
            ids=qid,
            **if_match(q_inst.row_version + 3),
        ),
        Mv,
        "post",
        412,
        "VERSION_CONFLICT",
    )
    mkey = if_match(q_inst.row_version)
    moved = ok(
        call(
            t.c["trk"], "post", Mv, {"movement_kind": "MOVE", "to_location_id": str(loc2.pk)}, ids=qid, **mkey
        ),
        Mv,
    )
    assert (
        ok(
            call(
                t.c["trk"],
                "post",
                Mv,
                {"movement_kind": "MOVE", "to_location_id": str(loc2.pk)},
                ids=qid,
                **mkey,
            ),
            Mv,
        )
        == moved
    )
    assert moved["condition"] == "QUARANTINED" and moved["location_id"] == str(loc2.pk)
    assert (
        ToolMovement.objects.filter(instance=q_inst).count() == 2
    )  # receive + one move (replay: no new row)
    insp = ok(
        call(
            t.c["trk"],
            "post",
            In,
            {"result_condition": "AVAILABLE", "reason": "بازرسی سالم", "location_id": str(loc2.pk)},
            ids=qid,
            **if_match(moved["row_version"]),
        ),
        In,
    )
    assert insp["condition"] == "AVAILABLE" and insp["movements"][0]["movement_kind"] == "INSPECTION"
    # stage 6: engineering confirms the fit (If-Match of the request)
    Fit = f"{C}/{{fabrication_request_id}}/confirm-fit"
    refused(
        call(
            t.c["supo"],
            "post",
            Fit,
            {"tool_instance_id": str(a_inst.pk)},
            ids=ids,
            **if_match(full["row_version"]),
        ),
        Fit,
        "post",
        403,
        "ACCESS_DENIED",
    )
    fit = ok(
        call(
            t.c["engo"],
            "post",
            Fit,
            {"tool_instance_id": str(a_inst.pk)},
            ids=ids,
            **if_match(full["row_version"]),
        ),
        Fit,
    )
    assert fit["status"] == "READY_FOR_USE" and fit["stage"] == 6
    # engineering projection (rebuilt by its outbox consumer, 03.6 REV-0337) + toolroom read models
    from platform_core.integration import dispatcher

    assert not ToolLocationProjection.objects.filter(tool_id=d.pk).exists()  # no same-transaction write
    assert dispatcher.drain().dead_lettered == 0
    TL = f"{E}/tool-locations"
    proj = ok(call(t.c["viewer"], "get", TL, params={"tool_id": str(d.pk)}), TL, "get")
    assert proj["items"][0]["copies_total"] == 2 and proj["items"][0]["copies_available"] == 2
    assert ToolLocationProjection.objects.get(tool_id=d.pk).copies_quarantined == 0
    TI = "/toolroom/tool-instances"
    refused(
        call(t.c["engo"], "get", TI), TI, "get", 403, "ACCESS_DENIED"
    )  # engineering reads the projection only
    assert len(ok(call(t.c["trk"], "get", TI, params={"tool_id": str(d.pk)}), TI, "get")["items"]) == 2
    by_request = ok(
        call(t.c["trk"], "get", TI, params={"fabrication_request_id": ids["fabrication_request_id"]}),
        TI,
        "get",
    )
    assert {x["tool_instance_id"] for x in by_request["items"]} == {str(a_inst.pk), str(q_inst.pk)}
    other = ok(call(t.c["trk"], "get", TI, params={"fabrication_request_id": str(uuid.uuid4())}), TI, "get")
    assert other["items"] == []
    refused(  # the new filter does not widen access: engineering still reads the projection only
        call(t.c["engo"], "get", TI, params={"fabrication_request_id": ids["fabrication_request_id"]}),
        TI,
        "get",
        403,
        "ACCESS_DENIED",
    )
    TLoc = "/toolroom/locations"
    assert {x["code"] for x in ok(call(t.c["trk"], "get", TLoc), TLoc, "get")["items"]} >= {
        loc.code,
        loc2.code,
    }
    wrote("toolroom.receipt.post", "toolroom.receipt.posted")


# ======================================================================== runtime: pages, ids, limits, scope
def test_pagination_request_id_and_validation_errors() -> None:
    t = Team()
    for i in range(5):
        f3.die(t.engo, die_name=f"تیغه صفحه {i}")
    L = f"{E}/dies"
    p1 = ok(call(t.c["viewer"], "get", L, params={"page_size": 2}), L, "get")
    assert len(p1["items"]) == 2 and p1["page"]["next_cursor"]
    seen = {x["die_id"] for x in p1["items"]}
    cursor = p1["page"]["next_cursor"]
    while cursor:
        page = ok(call(t.c["viewer"], "get", L, params={"page_size": 2, "cursor": cursor}), L, "get")
        ids = {x["die_id"] for x in page["items"]}
        assert seen.isdisjoint(ids)
        seen |= ids
        cursor = page["page"]["next_cursor"]
    assert len(seen) == 5
    for params in (
        {"page_size": 0},
        {"page_size": 101},
        {"cursor": "tampered"},
        {"has_code": "maybe"},
        {"product_id": "x"},
    ):
        refused(call(t.c["viewer"], "get", L, params=params), L, "get", 400, "VALIDATION_FAILED")
    rid = str(uuid.uuid4())
    r = call(t.c["viewer"], "get", L, HTTP_X_REQUEST_ID=rid)
    assert r["X-Request-ID"] == rid
    r = call(
        t.c["engo"], "post", L, {"die_name": "", "material": "STONE", "x": 1}, **idem(HTTP_X_REQUEST_ID=rid)
    )
    refused(r, L, "post", 400, "VALIDATION_FAILED")
    assert body(r)["request_id"] == rid
    assert {e["code"] for e in body(r)["errors"]} >= {"UNKNOWN_FIELD"}
    assert all(set(e) <= {"field", "code", "message_fa"} for e in body(r)["errors"])


def test_rev0344_row_after_one_full_page_is_reachable_by_cursor_and_by_server_search() -> None:
    """REV-0344: more rows than one page (max page_size 100). The UI pager follows ``next_cursor`` and the
    pickers / filters send ``q`` / ``jig_type`` to the server, so row 101 is never cut off."""
    t = Team()
    for i in range(101):
        f3.die(t.engo, die_name=f"تیغه انبوه {i:03d}")
    L = f"{E}/dies"
    p1 = ok(call(t.c["viewer"], "get", L, params={"page_size": 100}), L, "get")
    assert len(p1["items"]) == 100 and p1["page"]["next_cursor"]
    p2 = ok(
        call(t.c["viewer"], "get", L, params={"page_size": 100, "cursor": p1["page"]["next_cursor"]}),
        L,
        "get",
    )
    assert len(p2["items"]) == 1 and p2["page"]["next_cursor"] is None
    first = p2["items"][0]["die_name"]
    assert first not in {x["die_name"] for x in p1["items"]}
    found = ok(call(t.c["viewer"], "get", L, params={"page_size": 100, "q": first}), L, "get")
    assert [x["die_name"] for x in found["items"]] == [first]
    # jigs: the type filter runs on the server; the counts list every stored type (the filter options)
    _s, sr = chain()
    for name, kind in (("مقر الف", "پرس"), ("مقر ب", "پرس"), ("مقر ج", "دوخت")):
        f3.jig(sr, t.engo, name_fa=name, jig_type=kind)
    J = f"{E}/jigs"
    only = ok(call(t.c["viewer"], "get", J, params={"jig_type": "دوخت"}), J, "get")
    assert [x["name_fa"] for x in only["items"]] == ["مقر ج"]
    K = f"{E}/jigs/counts"
    counts = ok(call(t.c["viewer"], "get", K), K, "get")
    assert counts["jigs"]["by_type"] == {"دوخت": 1, "پرس": 2}
    for bad in ("", "x" * 65):
        refused(call(t.c["viewer"], "get", J, params={"jig_type": bad}), J, "get", 400, "VALIDATION_FAILED")
    # permission behaviour unchanged: the new filter / the new counts key never open the list to a non-reader
    refused(call(t.c["employee"], "get", J, params={"jig_type": "دوخت"}), J, "get", 403, "ACCESS_DENIED")
    refused(call(t.c["employee"], "get", K), K, "get", 403, "ACCESS_DENIED")
    refused(call(t.c["employee"], "get", L, params={"q": first}), L, "get", 403, "ACCESS_DENIED")


@override_settings(
    ALEEKHAN_THROTTLE_RATES={
        "anon": "1000/min",
        "principal": "3/min",
        "health": "1000/min",
        "login_ip": "1000/min",
        "login_user": "1000/min",
    }
)
def test_rate_limit_per_principal_on_phase03_endpoints() -> None:
    t = Team()
    L = f"{E}/cliches"
    for _ in range(3):
        assert call(t.c["viewer"], "get", L).status_code == 200
    r = call(t.c["viewer"], "get", L)
    refused(r, L, "get", 429, "RATE_LIMITED")
    assert int(r["Retry-After"]) >= 1
    assert call(t.c["engo"], "get", L).status_code == 200  # another principal, its own bucket


def test_record_scope_outside_global_is_404_and_empty_lists() -> None:
    """BOLA: PHASE_03 grants are GLOBAL; an ORG_UNIT-scoped holder sees nothing (404 / empty), never 403."""
    from platform_core.devtools.phase01_factories import org_unit

    t = Team()
    d = f3.die(t.engo)
    scoped = person()
    give_role(scoped, "engineering_officer", scope_kind="ORG_UNIT", scope_unit=org_unit())
    c = session_client(scoped)
    D = f"{E}/dies/{{die_id}}"
    refused(call(c, "get", D, ids={"die_id": d.pk}), D, "get", 404, "NOT_FOUND")
    L = f"{E}/dies"
    assert ok(call(c, "get", L), L, "get")["items"] == []
    refused(call(t.c["employee"], "get", L), L, "get", 403, "ACCESS_DENIED")
