"""PHASE_06 / 06.4 HTTP flows against PostgreSQL (real sessions, committed rows, no DB mock). Synthetic data
only («محیط آزمایشی — داده ساختگی»: locations, lots, quantities, units, codes, workbook cells are invented
test inputs, never a factory value). Every response is validated against ``docs/api/openapi-draft.yaml``.

Covers: matrix v6.0 permissions (403; 401 without a session / without fresh MFA), the engine rule gates
through HTTP (409 ``RULE_NOT_APPROVED`` naming the closed decision; 06.8 final wiring: every PHASE_06 P0
decision is APPROVED and open in the registry - receipt, reservation, lot grade, GAP close / cancel, raw
cells, snapshot accounting and reconciliation run on the reviewed registry; a gate closes again only when its
line is removed, shown here by a monkeypatched registry), the WITHHELD permissions
(granted only on the throw-away test database by ``phase06_world.grant_withheld``), maker != checker (QA
release; a counter or a data officer without the approval permission is 403), ETag / If-Match 412 on real
records, idempotent replay (same response, ``Idempotent-Replayed``, one effect; another body under the same
key -> 422), validation 400, cursor pagination, raw-cell offset bounds, the stale banner of the snapshot
list, BOLA (unknown / foreign id -> 404), request id and the rate limit (429).
"""

from __future__ import annotations

import hashlib
import uuid
from typing import Any

import pytest
from django.db.models.functions import Now
from django.test import Client, override_settings

from platform_core.devtools import phase06_factories as f6
from platform_core.devtools.phase01_factories import document, revision, stored_object
from platform_core.devtools.phase02_engine import Who
from platform_core.documents.models import DocumentRevision
from platform_core.engine import rules
from platform_core.material.models import MaterialItem
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.warehouse import postings
from platform_core.warehouse.models import (
    GapReceiptAllocation,
    LotBalance,
    MaterialLot,
    StockLedgerEntry,
)

from . import openapi_contract as oc
from . import phase06_world as w
from .phase01_api import body, code, get, idem, if_match, post, session_client
from .phase06_world import People

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
WH, IN, QA = "/warehouse", "/integration", "/qa"


# ---------------------------------------------------------------------------------------------- helpers
@pytest.fixture
def p() -> People:
    w.catalogue()
    w.grant_withheld()
    return w.people()


def cl(who: Who, *, mfa: bool = True) -> Client:
    return session_client(who.user, mfa=mfa)


def ok(r: Any, tpl: str, method: str = "post", status: int = 200) -> dict[str, Any]:
    assert r.status_code == status, (method, tpl, r.status_code, r.content[:800])
    oc.validate_response(tpl, method, r)
    out: dict[str, Any] = body(r)
    return out


def refused(
    r: Any, tpl: str, method: str, status: int, top: str, reason: str | None = None
) -> dict[str, Any]:
    assert r.status_code == status and code(r) == top, (tpl, r.status_code, r.content[:800])
    out: dict[str, Any] = body(r)
    if reason is not None:
        assert reason in [e["code"] for e in out["errors"]], out
    oc.validate_response(tpl, method, r)
    return out


def gated(r: Any, tpl: str, method: str, decision: str) -> None:
    out = refused(r, tpl, method, 409, "RULE_NOT_APPROVED")
    assert out["decision_id"] == decision, out


def etag(r: Any) -> int:
    return int(r["ETag"].strip('"'))


def wrote(event: str) -> None:
    ev = OutboxEvent.objects.filter(event_type=event).order_by("-id").first()
    assert ev is not None, event
    assert AuditEvent.objects.filter(resource_type=ev.aggregate_type, resource_id=ev.aggregate_id).exists()


def counts() -> tuple[int, int, int]:
    return AuditEvent.objects.count(), OutboxEvent.objects.count(), StockLedgerEntry.objects.count()


def location_body(kind: str, parent: str | None) -> dict[str, Any]:
    return {
        "code": f"SYN-{kind[:2]}-{uuid.uuid4().hex[:6].upper()}",
        "name_fa": "مکان ساختگی",
        "kind": kind,
        "parent_id": parent,
    }


# ======================================================================== locations, pagination, replay
def test_locations_create_paginate_replay_and_validation(p: People) -> None:
    c = cl(p.who)
    L = f"{WH}/locations"
    h = idem()
    wh_body = location_body("WAREHOUSE", None)
    r = post(c, L, wh_body, **h)
    wh = ok(r, L, status=201)
    assert wh["kind"] == "WAREHOUSE" and etag(r) == wh["row_version"]
    wrote("warehouse.location.created")
    again = post(c, L, wh_body, **h)
    assert ok(again, L, status=201) == wh and again["Idempotent-Replayed"] == "true"
    refused(post(c, L, {**wh_body, "name_fa": "دیگر"}, **h), L, "post", 422, "IDEMPOTENCY_KEY_REUSED")
    # a ZONE needs its parent (engine: REQUIRED -> 400); a malformed body -> 400 before the engine
    refused(
        post(c, L, location_body("ZONE", None), **idem()), L, "post", 400, "VALIDATION_FAILED", "REQUIRED"
    )
    refused(post(c, L, {**wh_body, "kind": "SHELF"}, **idem()), L, "post", 400, "VALIDATION_FAILED")
    refused(post(c, L, {**wh_body, "extra": 1}, **idem()), L, "post", 400, "VALIDATION_FAILED")
    zone = ok(post(c, L, location_body("ZONE", wh["warehouse_location_id"]), **idem()), L, status=201)
    assert zone["parent_id"] == wh["warehouse_location_id"]
    # an unknown parent is 404 (never 500)
    refused(post(c, L, location_body("ZONE", str(uuid.uuid4())), **idem()), L, "post", 404, "NOT_FOUND")
    # cursor pagination over the two rows; a tampered cursor -> 400
    page = ok(get(c, L, {"page_size": 1}), L, "get")
    assert len(page["items"]) == 1 and page["page"]["next_cursor"]
    rest = ok(get(c, L, {"page_size": 1, "cursor": page["page"]["next_cursor"]}), L, "get")
    assert len(rest["items"]) == 1 and rest["page"]["next_cursor"] is None
    assert {page["items"][0]["warehouse_location_id"], rest["items"][0]["warehouse_location_id"]} == {
        wh["warehouse_location_id"],
        zone["warehouse_location_id"],
    }
    refused(get(c, L, {"cursor": "tampered"}), L, "get", 400, "VALIDATION_FAILED")
    # read-only holders cannot create; no session -> 401
    refused(post(cl(p.supo), L, wh_body, **idem()), L, "post", 403, "ACCESS_DENIED")
    refused(post(Client(), L, wh_body, **idem()), L, "post", 401, "AUTHENTICATION_REQUIRED")


# ======================================================================== receipt: gate, WITHHELD, replay
def receipt_body(mat: MaterialItem, loc: Any, lot_no: str) -> dict[str, Any]:
    return {
        "received_at": "2030-01-05T08:00:00Z",
        "external_ref": "SYN-REF-1",
        "note": "ورود ساختگی",
        "lines": [
            {
                "material_id": str(mat.pk),
                "lot_no": lot_no,
                "lot_kind": "ROLL",
                "qty": "4",
                "uom": mat.base_uom_id,
                "to_location_id": str(loc.pk),
                "owner_kind": "COMPANY",
                "nominal_qty": "4",
                "usable_qty": "3.5",
            }
        ],
    }


def test_receipt_is_gated_by_dec017_then_posts_once_and_only_by_warehouse(
    p: People, monkeypatch: pytest.MonkeyPatch
) -> None:
    R = f"{WH}/receipts"
    mat, _u = w.stock_material()
    loc = w.bin_()
    data = receipt_body(mat, loc, "SYN-L-API1")
    c = cl(p.who)
    before = counts()
    # 06.8 final wiring: DEC-015 (a) and DEC-017 (b) are APPROVED and open; without the DEC-017 line of the
    # reviewed registry the receipt is refused naming it, nothing written
    production = dict(rules.APPROVED_RULE_DECISIONS)
    assert {"DEC-015", "DEC-017"} <= set(production)
    w.open_rules(monkeypatch, *(d for d in production if d != "DEC-017"))
    gated(post(c, R, data, **idem()), R, "post", "DEC-017")
    assert counts() == before
    # Supply never posts a receipt (403 even with the rule open)
    w.open_rules(monkeypatch, *w.ALL_GATES)
    refused(post(cl(p.supo), R, data, **idem()), R, "post", 403, "ACCESS_DENIED")
    h = idem()
    r = post(c, R, data, **h)
    rc = ok(r, R, status=201)
    assert "ETag" not in r and rc["lots"][0]["lot_no"] == "SYN-L-API1"
    assert rc["lots"][0]["quality_status"] == "QUARANTINE"  # DEC-099 (a) recommended option
    wrote("warehouse.receipt.posted")
    mid = counts()
    again = post(c, R, data, **h)
    assert ok(again, R, status=201) == rc and again["Idempotent-Replayed"] == "true" and counts() == mid
    other = {**data, "lines": [{**data["lines"][0], "qty": "5"}]}
    refused(post(c, R, other, **h), R, "post", 422, "IDEMPOTENCY_KEY_REUSED")
    assert counts() == mid
    page = ok(get(c, R), R, "get")
    assert [x["receipt_id"] for x in page["items"]] == [rc["receipt_id"]]
    # the receipt's lot, its ledger and the availability (DEC-015 open: free quantity shown)
    lot_id = rc["lots"][0]["material_lot_id"]
    LT = f"{WH}/lots/{{material_lot_id}}"
    lt = ok(get(c, f"{WH}/lots/{lot_id}"), LT, "get")
    # DEC-015 open: the free quantity is shown; a QUARANTINE lot (DEC-099 (a)) is not available
    assert lt["on_hand_qty"] == "4" and lt["available_qty"] == "0"
    LG = f"{WH}/lots/{{material_lot_id}}/ledger"
    assert [e["kind"] for e in ok(get(c, f"{WH}/lots/{lot_id}/ledger"), LG, "get")["items"]] == ["RECEIPT"]
    A = f"{WH}/availability"
    av = ok(get(c, A, {"material_id": str(mat.pk)}), A, "get")
    assert av["material_id"] == str(mat.pk)
    refused(get(c, A, {"material_id": str(uuid.uuid4())}), A, "get", 404, "NOT_FOUND")
    refused(get(c, A), A, "get", 400, "VALIDATION_FAILED")


# ======================================================================== QA hold: four eyes + MFA
def test_quality_hold_release_needs_another_inspector_with_fresh_mfa(p: People) -> None:
    lt, _loc, _e = f6.received_lot("5", by=p.who.user)
    H = f"{QA}/material-holds"
    HR = f"{QA}/material-holds/{{quality_hold_id}}/release"
    HG = f"{QA}/material-holds/{{quality_hold_id}}"
    r = post(cl(p.qa), H, {"material_lot_id": str(lt.pk), "reason": "توقف ساختگی"}, **idem())
    hold = ok(r, H, status=201)
    assert MaterialLot.objects.get(pk=lt.pk).quality_status == "ON_HOLD"
    wrote("qa.material_hold.applied")
    url = f"{QA}/material-holds/{hold['quality_hold_id']}/release"
    data = {"disposition": "RELEASE", "note": "آزادسازی ساختگی"}
    # warehouse may not release (SoD); the applier may not release (four eyes)
    refused(post(cl(p.who), url, data, **if_match(hold["row_version"])), HR, "post", 403, "ACCESS_DENIED")
    refused(
        post(cl(p.qa), url, data, **if_match(hold["row_version"])),
        HR,
        "post",
        403,
        "SELF_APPROVAL_FORBIDDEN",
        "APPROVER_IS_MAKER",
    )
    # another inspector: fresh MFA, then the current version
    refused(
        post(cl(p.qa2, mfa=False), url, data, **if_match(hold["row_version"])),
        HR,
        "post",
        401,
        "MFA_REQUIRED",
    )
    refused(
        post(cl(p.qa2), url, data, **if_match(hold["row_version"] + 1)), HR, "post", 412, "VERSION_CONFLICT"
    )
    refused(post(cl(p.qa2), url, data, **idem()), HR, "post", 428, "PRECONDITION_REQUIRED")
    r = post(cl(p.qa2), url, data, **if_match(hold["row_version"]))
    out = ok(r, HR)
    assert out["status"] == "RELEASED" and etag(r) == out["row_version"]
    assert MaterialLot.objects.get(pk=lt.pk).quality_status == "RELEASED"
    wrote("qa.material_hold.released")
    g = get(cl(p.who), f"{QA}/material-holds/{hold['quality_hold_id']}")
    assert ok(g, HG, "get")["status"] == "RELEASED"
    # an unknown hold is 404
    refused(get(cl(p.who), f"{QA}/material-holds/{uuid.uuid4()}"), HG, "get", 404, "NOT_FOUND")
    # setting a grade: DEC-096 (a) APPROVED (06.8 final wiring) - a real call on the reviewed registry
    GR = f"{QA}/material-lots/{{material_lot_id}}/grade"
    lot_now = MaterialLot.objects.get(pk=lt.pk)
    graded = ok(
        post(
            cl(p.qa),
            f"{QA}/material-lots/{lt.pk}/grade",
            {"grade_text": "SYN-A"},
            **if_match(lot_now.row_version),
        ),
        GR,
    )
    assert graded["grade_text"] == "SYN-A"
    assert MaterialLot.objects.get(pk=lt.pk).grade_text == "SYN-A"


# ======================================================================== moves: idempotency, refusals
def test_move_is_idempotent_and_never_makes_a_location_negative(p: People) -> None:
    lt, a, _e = f6.received_lot("5", by=p.who.user)
    b = w.bin_()
    M = f"{WH}/moves"
    c = cl(p.who)
    data = {
        "material_lot_id": str(lt.pk),
        "qty": "2",
        "uom": lt.uom_id,
        "from_location_id": str(a.pk),
        "to_location_id": str(b.pk),
        "reason": "جابجایی ساختگی",
    }
    h = idem()
    res = ok(post(c, M, data, **h), M, status=201)
    assert [e["kind"] for e in res["entries"]] == ["MOVE"]
    before = counts()
    again = post(c, M, data, **h)
    assert ok(again, M, status=201) == res and again["Idempotent-Replayed"] == "true" and counts() == before
    refused(post(c, M, {**data, "qty": "3"}, **h), M, "post", 422, "IDEMPOTENCY_KEY_REUSED")
    refused(post(c, M, {**data, "qty": "2.1234567"}, **idem()), M, "post", 400, "VALIDATION_FAILED")
    r = post(c, M, {**data, "qty": "4"}, **idem())  # only 3 left at the source
    assert r.status_code == 409 and code(r) == "STATE_TRANSITION_NOT_ALLOWED", r.content
    oc.validate_response(M, "post", r)
    assert LotBalance.objects.get(lot=lt, location=a).on_hand_qty == 3
    assert LotBalance.objects.get(lot=lt, location=b).on_hand_qty == 2
    refused(post(cl(p.qa), M, data, **idem()), M, "post", 403, "ACCESS_DENIED")
    # the stock ledger lists the moves (cursor page) - an unknown lot filter is an empty page
    SL = f"{WH}/ledger"
    led = ok(get(c, SL, {"material_id": str(lt.material_id), "kind": "MOVE"}), SL, "get")
    assert [e["qty"] for e in led["items"]] == ["2"]
    assert ok(get(c, SL, {"material_id": str(uuid.uuid4())}), SL, "get")["items"] == []


# ======================================================================== cycle count: blind + approval
def test_blind_cycle_count_is_approved_by_a_manager_with_fresh_mfa(p: People) -> None:
    lt, loc, _e = f6.received_lot("5", by=p.who.user)
    CC = f"{WH}/cycle-counts"
    CG = f"{WH}/cycle-counts/{{cycle_count_id}}"
    c = cl(p.who)
    cc = ok(
        post(c, CC, {"kind": "CYCLE", "scope_location_id": str(loc.pk), "blind": True}, **idem()),
        CC,
        status=201,
    )
    cid = cc["cycle_count_id"]
    LN = f"{WH}/cycle-counts/{{cycle_count_id}}/lines"
    line = {
        "material_id": str(lt.material_id),
        "material_lot_id": str(lt.pk),
        "location_id": str(loc.pk),
        "counted_qty": "5",
        "uom": lt.uom_id,
    }
    r = post(c, f"{WH}/cycle-counts/{cid}/lines", line, **idem())
    counted = ok(r, LN, status=201)
    assert counted["lines"][0]["expected_qty"] is None  # blind for the counter
    SU = f"{WH}/cycle-counts/{{cycle_count_id}}/submit"
    refused(
        post(c, f"{WH}/cycle-counts/{cid}/submit", None, **idem()), SU, "post", 428, "PRECONDITION_REQUIRED"
    )
    r = post(c, f"{WH}/cycle-counts/{cid}/submit", None, **if_match(etag(r)))
    sub = ok(r, SU)
    assert sub["status"] == "SUBMITTED"
    mgr = ok(get(cl(p.whm), f"{WH}/cycle-counts/{cid}"), CG, "get")
    assert mgr["lines"][0]["expected_qty"] == "5" and mgr["lines"][0]["variance_qty"] == "0"
    assert ok(get(c, f"{WH}/cycle-counts/{cid}"), CG, "get")["lines"][0]["expected_qty"] is None
    AP = f"{WH}/cycle-counts/{{cycle_count_id}}/approve"
    url = f"{WH}/cycle-counts/{cid}/approve"
    refused(post(c, url, {}, **if_match(sub["row_version"])), AP, "post", 403, "ACCESS_DENIED")
    refused(
        post(cl(p.whm, mfa=False), url, {}, **if_match(sub["row_version"])), AP, "post", 401, "MFA_REQUIRED"
    )
    refused(post(cl(p.whm), url, {}, **if_match(sub["row_version"] + 5)), AP, "post", 412, "VERSION_CONFLICT")
    out = ok(post(cl(p.whm), url, {"note": "تأیید ساختگی"}, **if_match(sub["row_version"])), AP)
    assert out["status"] == "APPROVED" and out["approved_by"] == str(p.whm.user.pk)
    wrote("warehouse.cycle_count.approved")
    assert len(ok(get(c, CC, {"status": "APPROVED"}), CC, "get")["items"]) == 1


# ================================================================ import -> snapshot -> reconciliation
PRICE = "1234"  # the synthetic unit price of the stock workbook (column IGNORED_SENSITIVE)


def _leaf_values(obj: Any) -> set[str]:
    """Every scalar value of a JSON answer, as text (keys are not values)."""
    if isinstance(obj, dict):
        return set().union(*(_leaf_values(v) for v in obj.values())) if obj else set()
    if isinstance(obj, list):
        return set().union(*(_leaf_values(v) for v in obj)) if obj else set()
    return {str(obj)}


def test_rahkaran_import_snapshot_and_reconciliation_through_http(
    p: People, monkeypatch: pytest.MonkeyPatch
) -> None:
    from platform_core.api.phase06 import import_views

    known, unit = w.stock_material()
    dio, whm = cl(p.dio), cl(p.whm)
    PR = f"{IN}/import-profiles"
    prof = ok(
        post(dio, PR, {"code": "syn_api_stock", "name_fa": "پروفایل ساختگی",
                       "target": "RAHKARAN_STOCK_SNAPSHOT"}, **idem()),
        PR,
        status=201,
    )  # fmt: skip
    PRV = f"{IN}/import-profiles/{{import_profile_id}}/revisions"
    rev_body = {
        "sheet_name": w.SHEET,
        "header_row": 2,
        "header_mappings": w.mapping(),
        "unit_declarations": [{"source_label": w.UNIT_LABEL, "uom": unit.code}],
        "change_reason": "نگاشت ساختگی",
    }
    rev = ok(post(dio, f"{PR}/{prof['import_profile_id']}/revisions", rev_body, **idem()), PRV, status=201)
    rid = rev["import_profile_revision_id"]
    AP = f"{IN}/import-profile-revisions/{{import_profile_revision_id}}/approve"
    url = f"{IN}/import-profile-revisions/{rid}/approve"
    refused(post(dio, url, {}, **if_match(rev["row_version"])), AP, "post", 403, "ACCESS_DENIED")
    refused(
        post(cl(p.whm, mfa=False), url, {}, **if_match(rev["row_version"])), AP, "post", 401, "MFA_REQUIRED"
    )
    ok(post(whm, url, {}, **if_match(rev["row_version"])), AP)
    wrote("integration.import_profile_revision.approved")
    # a CLEAN synthetic xlsx document; the bytes come from the (monkeypatched) encrypted store
    content = w.synthetic_stock_workbook(
        [
            [known.code, "نام ساختگی یک", w.UNIT_LABEL, "SYN-ST", 5, 3, 2, ("=", 6), int(PRICE)],
            ["SYN-NOT-IN-MASTER", "نام ساختگی سه", w.UNIT_LABEL, "SYN-ST", 1, 0, 0, 1, 7],
        ]
    )
    sha = hashlib.sha256(content).hexdigest()
    obj = stored_object(sha256=sha, size=len(content))
    doc = revision(document(p.dio.user), p.dio.user, obj=obj, upload_type_id="xlsx", original_name="syn.xlsx")
    DocumentRevision.objects.filter(pk=doc.pk).update(
        scan_status="CLEAN", scanned_at=Now(), scanner_version="s"
    )
    monkeypatch.setattr(import_views, "load_document_bytes", lambda _rev: content)
    B = f"{IN}/import-batches"
    data = {
        "import_profile_revision_id": rid,
        "document_revision_id": str(doc.pk),
        "expected_sha256": sha,
        "source_as_of": "2030-01-05T06:00:00Z",
    }
    refused(
        post(dio, B, {**data, "expected_sha256": "0" * 64}, **idem()), B, "post", 400, "VALIDATION_FAILED"
    )
    refused(
        post(dio, B, {**data, "document_revision_id": str(uuid.uuid4())}, **idem()),
        B,
        "post",
        404,
        "NOT_FOUND",
    )
    refused(post(cl(p.who), B, data, **idem()), B, "post", 403, "ACCESS_DENIED")
    batch = ok(post(dio, B, data, **idem()), B, status=201)
    assert batch["status"] == "VALIDATED" and batch["source_snapshot_id"]
    # the price column (1234) is never stored: no value of the answer is that price (an exact match, not a
    # substring - a random id may contain "1234")
    assert PRICE not in _leaf_values(batch)
    same = ok(post(dio, B, data, **idem()), B, status=200)  # WH-01: the same file is the same batch
    assert same["import_batch_id"] == batch["import_batch_id"]
    bid = batch["import_batch_id"]
    BG = f"{IN}/import-batches/{{import_batch_id}}"
    assert ok(get(dio, f"{B}/{bid}"), BG, "get")["row_count"] == 2
    ok(get(dio, f"{B}/{bid}/findings"), f"{BG}/findings", "get")
    rows = ok(get(dio, f"{B}/{bid}/staging-rows"), f"{BG}/staging-rows", "get")
    assert len(rows["items"]) == 2
    for x in rows["items"]:
        assert set(x["mapped"]) <= set(w.TARGETS) - {"IGNORED_SENSITIVE"}  # the price column is not staged
        assert PRICE not in _leaf_values(x)
    # raw cells: DEC-101 (a) APPROVED (06.8 final wiring); without its registry line they are refused naming
    # it; then bounds 400 and an offset page
    RC = f"{BG}/raw-cells"
    production = dict(rules.APPROVED_RULE_DECISIONS)
    assert {"DEC-015", "DEC-016", "DEC-101"} <= set(production)
    w.open_rules(monkeypatch, *(d for d in production if d != "DEC-101"))
    gated(get(dio, f"{B}/{bid}/raw-cells"), RC, "get", "DEC-101")
    # 06.8: DEC-016 (c) is APPROVED and open in the reviewed registry; here its line is removed to show the
    # gate still closes (409 naming DEC-016), then the reviewed registry is used as is
    w.open_rules(monkeypatch, *(d for d in production if d != "DEC-016"))
    for bad in ({"limit": 0}, {"limit": 101}, {"offset": -1}, {"limit": "x"}):
        refused(get(dio, f"{B}/{bid}/raw-cells", bad), RC, "get", 400, "VALIDATION_FAILED")
    cells = ok(get(dio, f"{B}/{bid}/raw-cells", {"limit": 5, "offset": 2}), RC, "get")
    assert len(cells["items"]) == 5 and (cells["offset"], cells["limit"], cells["next_offset"]) == (2, 5, 7)
    refused(get(cl(p.who), f"{B}/{bid}/raw-cells"), RC, "get", 403, "ACCESS_DENIED")
    # snapshots: list with the stale banner; lines; accounting gated by DEC-016
    S = f"{WH}/source-snapshots"
    snaps = ok(get(cl(p.who), S), S, "get")
    banner = snaps["banner"]
    # the banner names the current ACCOUNTED snapshot: none yet (the new one is STAGED)
    assert banner["snapshot_id"] is None and banner["blocked_by_decisions"]
    assert banner["threshold_basis"] in ("TECHNICAL_DEFAULT", "PARAMETER", "OWNER_APPROVED", "UNKNOWN")
    assert isinstance(banner["flags"], list) and "threshold_hours" in banner
    sid = batch["source_snapshot_id"]
    SG = f"{WH}/source-snapshots/{{source_snapshot_id}}"
    snap = ok(get(cl(p.who), f"{S}/{sid}"), SG, "get")
    assert snap["status"] == "STAGED"
    lines = ok(get(cl(p.who), f"{S}/{sid}/lines"), f"{SG}/lines", "get")
    assert {ln["item_code_text"] for ln in lines["items"]} == {known.code, "SYN-NOT-IN-MASTER"}
    AC = f"{SG}/account"
    acc = f"{S}/{sid}/account"
    gated(post(whm, acc, None, **if_match(snap["row_version"])), AC, "post", "DEC-016")
    R = f"{IN}/reconciliations"
    gated(post(cl(p.who), R, {"source_snapshot_id": sid}, **idem()), R, "post", "DEC-016")
    w.open_rules(monkeypatch, *production)  # the reviewed registry: accounting + reconciliation are open
    refused(
        post(cl(p.whm, mfa=False), acc, None, **if_match(snap["row_version"])),
        AC,
        "post",
        401,
        "MFA_REQUIRED",
    )
    refused(post(cl(p.who), acc, None, **if_match(snap["row_version"])), AC, "post", 403, "ACCESS_DENIED")
    done = ok(post(whm, acc, None, **if_match(snap["row_version"])), AC)
    assert done["status"] == "ACCOUNTED"
    wrote("warehouse.source_snapshot.accounted")
    assert ok(get(cl(p.who), S), S, "get")["banner"]["snapshot_id"] == sid
    rec = ok(post(cl(p.who), R, {"source_snapshot_id": sid}, **idem()), R, status=201)
    wrote("integration.reconciliation.created")
    RF = f"{IN}/reconciliations/{{reconciliation_id}}/findings"
    ok(get(cl(p.who), f"{R}/{rec['reconciliation_id']}/findings"), RF, "get")
    assert ok(get(cl(p.whm), R), R, "get")["items"][0]["reconciliation_id"] == rec["reconciliation_id"]
    refused(
        get(cl(p.who), f"{R}/{uuid.uuid4()}"),
        f"{IN}/reconciliations/{{reconciliation_id}}",
        "get",
        404,
        "NOT_FOUND",
    )


# ======================================================================== separation / reservation / GAP
def test_reserve_is_gated_and_a_gap_can_be_raised_but_not_closed(
    p: People, monkeypatch: pytest.MonkeyPatch
) -> None:
    """06.8 final wiring: reserving (DEC-017 (b), DEC-096 (a), DEC-097 (a)) and closing / cancelling a GAP
    (DEC-098 (a)) are open; without stock the reservation leaves the line SHORTAGE, the GAP cannot close while
    qty_open > 0 (GAP_UNCONFIRMED_RECEIPT; only a warehouse receipt lowers it) and is cancelled with a reason
    by the warehouse manager only (matrix v6.2 ``warehouse.gap.cancel``: officer 403, no reason 400).
    Removing a registry line closes its gate again (409 naming it)."""
    mat, _u = w.stock_material()
    sep, line = f6.demand(mat, "10")
    c = cl(p.who)
    SG = f"{WH}/separations/{{separation_id}}"
    s = ok(get(c, f"{WH}/separations/{sep.pk}"), SG, "get")
    assert s["lines"][0]["separation_line_id"] == str(line.pk)
    RS = f"{SG}/reserve"
    sep.refresh_from_db()
    production = dict(rules.APPROVED_RULE_DECISIONS)
    w.open_rules(monkeypatch, *(d for d in production if d != "DEC-017"))
    gated(
        post(c, f"{WH}/separations/{sep.pk}/reserve", {}, **if_match(sep.row_version)), RS, "post", "DEC-017"
    )
    w.open_rules(monkeypatch, *production)  # the reviewed registry as is
    reserved = ok(post(c, f"{WH}/separations/{sep.pk}/reserve", {}, **if_match(sep.row_version)), RS)
    assert [ln["state"] for ln in reserved["lines"]] == ["SHORTAGE"]  # no stock: nothing reserved
    G = f"{WH}/gaps"
    gap_body = {
        "separation_line_id": str(line.pk),
        "serial_id": str(sep.serial_id),
        "material_id": str(mat.pk),
        "qty": "3",
        "uom": mat.base_uom_id,
        "note": "کمبود ساختگی",
    }
    refused(post(cl(p.po), G, gap_body, **idem()), G, "post", 403, "ACCESS_DENIED")
    gap = ok(post(c, G, gap_body, **idem()), G, status=201)
    wrote("warehouse.gap_case.raised")
    GG = f"{WH}/gaps/{{gap_case_id}}"
    assert ok(get(cl(p.supo), f"{G}/{gap['gap_case_id']}"), GG, "get")["gap_case_id"] == gap["gap_case_id"]
    close = f"{G}/{gap['gap_case_id']}/close"
    w.open_rules(monkeypatch, *(d for d in production if d != "DEC-098"))
    gated(
        post(c, close, {"note": "بستن ساختگی"}, **if_match(gap["row_version"])),
        f"{GG}/close",
        "post",
        "DEC-098",
    )
    w.open_rules(monkeypatch, *production)
    # DEC-098 (a): a GAP closes only when warehouse receipts covered it (qty_open = 0)
    refused(
        post(c, close, {"note": "بستن ساختگی"}, **if_match(gap["row_version"])),
        f"{GG}/close",
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "GAP_UNCONFIRMED_RECEIPT",
    )
    cancel = f"{G}/{gap['gap_case_id']}/cancel"
    refused(post(cl(p.supo), cancel, {"reason": "لغو ساختگی"}, **if_match(gap["row_version"])),
            f"{GG}/cancel", "post", 403, "ACCESS_DENIED")  # fmt: skip
    # DEC-098 (a), matrix v6.2: the officer closes but never cancels (warehouse.gap.cancel = manager only)
    refused(post(c, cancel, {"reason": "لغو ساختگی"}, **if_match(gap["row_version"])),
            f"{GG}/cancel", "post", 403, "ACCESS_DENIED")  # fmt: skip
    m = cl(p.whm)
    before = counts()  # (a 403 is itself audited as a denial; the 400s below write nothing)
    for no_reason in ({}, {"reason": ""}, {"reason": "ab"}):  # the manager without a reason: 400
        refused(post(m, cancel, no_reason, **if_match(gap["row_version"])),
                f"{GG}/cancel", "post", 400, "VALIDATION_FAILED")  # fmt: skip
    assert counts() == before  # nothing written by the validation refusals
    cancelled = ok(post(m, cancel, {"reason": "لغو ساختگی"}, **if_match(gap["row_version"])), f"{GG}/cancel")
    assert cancelled["state"] == "CANCELLED"
    wrote("warehouse.gap_case.cancelled")
    refused(get(c, f"{G}/{uuid.uuid4()}"), GG, "get", 404, "NOT_FOUND")
    RV = f"{WH}/reservations"
    assert ok(get(c, RV), RV, "get")["items"] == []
    refused(get(cl(p.qa), RV), RV, "get", 403, "ACCESS_DENIED")


# ======================================================================== GAP allocation (DEC-098 (a))
def _allocations(gap_id: str) -> int:
    return GapReceiptAllocation.objects.filter(gap_case_id=uuid.UUID(gap_id)).count()


def test_receipt_allocation_lowers_a_gap_and_closes_it_at_zero(p: People) -> None:
    """06.8 GAP allocation: ``allocateGapReceipt`` (``warehouse.receipt.post``: WHO / WHM) allocates part of a
    posted receipt entry to an open GAP; partial -> still open, the rest -> CLOSED automatically (audit +
    outbox naming the receipt). Never more than the GAP's open quantity or the entry's unallocated rest,
    same material / unit, idempotent replay (one allocation), 403 without the permission; the manual close
    answers 409 for the closed GAP."""
    mat, _u = w.stock_material()
    sep, _line = f6.demand(mat, "10")
    c = cl(p.who)
    G = f"{WH}/gaps"
    GG = f"{G}/{{gap_case_id}}"
    AL = f"{GG}/allocate-receipt"
    CA = f"{GG}/receipt-candidates"
    free = {"separation_line_id": None, "serial_id": str(sep.serial_id), "material_id": str(mat.pk),
            "qty": "5", "uom": mat.base_uom_id, "note": "کمبود ساختگی"}  # fmt: skip
    gap = ok(post(c, G, free, **idem()), G, status=201)
    gid = gap["gap_case_id"]
    url = f"{G}/{gid}/allocate-receipt"
    _l1, _w1, e1 = f6.received_lot("3", by=p.who.user, material=mat)
    _l2, _w2, e2 = f6.received_lot("4", by=p.who.user, material=mat)
    other, _u2 = w.stock_material()
    _l3, _w3, e3 = f6.received_lot("9", by=p.who.user, material=other)
    # the dialog's candidates: the two receipts of the GAP's material, newest first; never the other material
    cand = ok(get(c, f"{G}/{gid}/receipt-candidates"), CA, "get")
    assert {x["receipt_entry_id"] for x in cand["items"]} == {str(e1.pk), str(e2.pk)}
    assert all(x["refusal"] is None and x["uom"] == mat.base_uom_id for x in cand["items"])
    one = next(x for x in cand["items"] if x["receipt_entry_id"] == str(e1.pk))
    assert (one["qty_received"], one["qty_allocated"], one["qty_unallocated"]) == ("3", "0", "3")
    assert one["receipt_id"] == str(e1.receipt_id)
    refused(get(cl(p.qa), f"{G}/{gid}/receipt-candidates"), CA, "get", 403, "ACCESS_DENIED")
    refused(get(c, f"{G}/{uuid.uuid4()}/receipt-candidates"), CA, "get", 404, "NOT_FOUND")

    def alloc(entry: Any, q: str, version: int, **over: Any) -> dict[str, Any]:
        return {"receipt_entry_id": str(entry.pk), "qty": q, "uom": mat.base_uom_id, **over}

    v = gap["row_version"]
    # a role without warehouse.receipt.post: 403, nothing allocated
    for who in (p.supo, p.po, p.qa):
        refused(post(cl(who), url, alloc(e1, "2", v), **if_match(v)), AL, "post", 403, "ACCESS_DENIED")
    assert _allocations(gid) == 0
    before = counts()
    # wrong material, over the open quantity, wrong unit, bad body, stale version: refused, nothing written
    refused(post(c, url, alloc(e3, "1", v), **if_match(v)), AL, "post", 409,
            "STATE_TRANSITION_NOT_ALLOWED", "LOT_MATERIAL_MISMATCH")  # fmt: skip
    refused(post(c, url, alloc(e2, "6", v), **if_match(v)), AL, "post", 409,
            "STATE_TRANSITION_NOT_ALLOWED", "GAP_ALLOCATION_EXCEEDS")  # fmt: skip
    refused(
        post(c, url, alloc(e1, "4", v), **if_match(v)),
        AL,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "GAP_ALLOCATION_EXCEEDS",
    )  # fmt: skip  (> the receipt)
    refused(post(c, url, alloc(e1, "1", v, uom="SYN_OTHER"), **if_match(v)), AL, "post", 400,
            "VALIDATION_FAILED", "UOM_MISMATCH")  # fmt: skip
    refused(post(c, url, {"receipt_entry_id": str(e1.pk)}, **if_match(v)), AL, "post", 400,
            "VALIDATION_FAILED")  # fmt: skip
    refused(post(c, url, alloc(e1, "-1", v), **if_match(v)), AL, "post", 400, "VALIDATION_FAILED")
    refused(post(c, url, alloc(e1, "1", v), **if_match(v + 7)), AL, "post", 412, "VERSION_CONFLICT")
    assert _allocations(gid) == 0 and counts()[1:] == before[1:]  # no outbox event, no ledger entry
    # partial allocation: still open, qty_open 5 - 2 = 3, audit + outbox naming the receipt
    h = if_match(v)  # one Idempotency-Key + If-Match for the call and its replays
    r = post(c, url, alloc(e1, "2", v), **h)
    part = ok(r, AL)
    assert part["state"] == "OPEN" and part["qty_open"] == "3" and etag(r) == part["row_version"]
    assert part["receipt_allocations"] == [{"gap_case_id": gid, "receipt_id": str(e1.receipt_id), "qty": "2"}]
    ev = OutboxEvent.objects.get(event_type="warehouse.gap_case.receipt_allocated", aggregate_id=gid)
    assert ev.payload["receipt_id"] == str(e1.receipt_id) and ev.payload["receipt_entry_id"] == str(e1.pk)
    au = AuditEvent.objects.get(action="warehouse.gap_case.allocate_receipt", resource_id=gid)
    assert au.after is not None and au.after["receipt_id"] == str(e1.receipt_id) and au.after["qty"] == "2"
    mid = counts()
    # replay: the same response, nothing allocated again; another body under the same key: 422
    again = post(c, url, alloc(e1, "2", v), **h)
    assert ok(again, AL) == part and again["Idempotent-Replayed"] == "true"
    assert _allocations(gid) == 1 and counts() == mid
    refused(post(c, url, alloc(e1, "1", v), **h), AL, "post", 422, "IDEMPOTENCY_KEY_REUSED")
    assert _allocations(gid) == 1
    # the same entry again on this GAP is refused; its unallocated rest (1) shows on the candidates of another
    v = part["row_version"]
    refused(post(c, url, alloc(e1, "1", v), **if_match(v)), AL, "post", 409,
            "STATE_TRANSITION_NOT_ALLOWED", "STATE_NOT_ALLOWED")  # fmt: skip
    gap2 = ok(post(c, G, {**free, "qty": "2"}, **idem()), G, status=201)
    url2 = f"{G}/{gap2['gap_case_id']}/allocate-receipt"
    c2 = ok(get(c, f"{G}/{gap2['gap_case_id']}/receipt-candidates"), CA, "get")["items"]
    assert {x["receipt_entry_id"]: x["qty_unallocated"] for x in c2} == {str(e1.pk): "1", str(e2.pk): "4"}
    v2 = gap2["row_version"]
    refused(
        post(c, url2, alloc(e1, "2", v2), **if_match(v2)),
        AL,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "GAP_ALLOCATION_EXCEEDS",
    )  # fmt: skip  (rest of e1 = 1)
    # the rest of the first GAP by the manager: qty_open 0 -> CLOSED automatically, naming the receipt
    r = post(cl(p.whm), url, alloc(e2, "3", v), **if_match(v))
    done = ok(r, AL)
    assert done["state"] == "CLOSED" and done["qty_open"] == "0" and done["closed_by"] == str(p.whm.user.pk)
    assert done["closed_at"] is not None and e2.receipt.receipt_no in (done["close_reason"] or "")
    assert len(done["receipt_allocations"]) == 2
    closed = OutboxEvent.objects.get(event_type="warehouse.gap_case.closed", aggregate_id=gid)
    assert closed.payload == {"id": gid, "serial_id": str(sep.serial_id), "material_id": str(mat.pk),
                              "state": "CLOSED", "receipt_id": str(e2.receipt_id)}  # fmt: skip
    au = AuditEvent.objects.get(action="warehouse.gap_case.close", resource_id=gid)
    assert au.after is not None and au.after["receipt_id"] == str(e2.receipt_id)
    assert e2.receipt.receipt_no in au.reason
    assert (
        OutboxEvent.objects.filter(
            event_type="warehouse.gap_case.receipt_allocated", aggregate_id=gid
        ).count()
        == 2
    )
    # closed: no candidates, no further allocation, the (redundant) manual close is 409 GAP_ALREADY_CLOSED
    assert ok(get(c, f"{G}/{gid}/receipt-candidates"), CA, "get")["items"] == []
    vd = done["row_version"]
    refused(post(c, url, alloc(e2, "1", vd), **if_match(vd)), AL, "post", 409,
            "STATE_TRANSITION_NOT_ALLOWED", "GAP_ALREADY_CLOSED")  # fmt: skip
    refused(post(c, f"{G}/{gid}/close", {"note": "بستن ساختگی"}, **if_match(vd)), f"{GG}/close", "post", 409,
            "STATE_TRANSITION_NOT_ALLOWED", "GAP_ALREADY_CLOSED")  # fmt: skip
    assert _allocations(gid) == 2


def test_receipt_allocation_follows_the_dec096_exact_match_of_the_gap_demand(p: People) -> None:
    """DEC-096 (a): a GAP of a graded separation line takes only a receipt whose lot carries exactly that
    grade (an ungraded lot never); the candidates name the refusal."""
    mat, _u = w.stock_material()
    ser, pkg = f6.serial_with_package()
    sep = f6.separation(ser, pkg, p.who.user, required_grade_text="SYN-GRADE-A")
    line = f6.separation_line(sep, mat, "4")
    c = cl(p.who)
    G = f"{WH}/gaps"
    graded = {"separation_line_id": str(line.pk), "serial_id": str(ser.pk), "material_id": str(mat.pk),
              "qty": "2", "uom": mat.base_uom_id, "note": ""}  # fmt: skip
    gap = ok(post(c, G, graded, **idem()), G, status=201)
    gid, v = gap["gap_case_id"], gap["row_version"]
    _plain, _w1, e1 = f6.received_lot("3", by=p.who.user, material=mat)
    _graded, _w2, e2 = f6.received_lot("3", by=p.who.user, material=mat, grade_text="SYN-GRADE-A")
    CA = f"{G}/{{gap_case_id}}/receipt-candidates"
    cand = {
        x["receipt_entry_id"]: x["refusal"]
        for x in ok(get(c, f"{G}/{gid}/receipt-candidates"), CA, "get")["items"]
    }
    assert cand == {str(e1.pk): "LOT_GRADE_INELIGIBLE", str(e2.pk): None}
    AL = f"{G}/{{gap_case_id}}/allocate-receipt"
    url = f"{G}/{gid}/allocate-receipt"
    body_ = {"receipt_entry_id": str(e1.pk), "qty": "2", "uom": mat.base_uom_id}
    refused(post(c, url, body_, **if_match(v)), AL, "post", 409,
            "STATE_TRANSITION_NOT_ALLOWED", "LOT_GRADE_INELIGIBLE")  # fmt: skip
    assert _allocations(gid) == 0
    done = ok(post(c, url, {**body_, "receipt_entry_id": str(e2.pk)}, **if_match(v)), AL)
    assert done["state"] == "CLOSED"


# ================================================================ cross-cutting: rate limit, request id
@override_settings(
    ALEEKHAN_THROTTLE_RATES={
        "anon": "1000/min",
        "principal": "3/min",
        "health": "1000/min",
        "login_ip": "1000/min",
        "login_user": "1000/min",
    }
)
def test_rate_limit_and_request_id_on_a_phase06_read(p: People) -> None:
    c = cl(p.who)
    L = f"{WH}/lots"
    rid = str(uuid.uuid4())
    r = get(c, L, HTTP_X_REQUEST_ID=rid)
    assert r["X-Request-ID"] == rid and ok(r, L, "get")["items"] == []
    for _ in range(2):
        assert get(c, L).status_code == 200
    r = get(c, L)
    refused(r, L, "get", 429, "RATE_LIMITED")
    assert int(r["Retry-After"]) >= 1
    assert get(cl(p.whm), L).status_code == 200  # its own bucket


def test_unknown_lot_is_404_and_requirement_run_404(p: People) -> None:
    c = cl(p.supo)
    refused(get(c, f"{WH}/lots/{uuid.uuid4()}"), f"{WH}/lots/{{material_lot_id}}", "get", 404, "NOT_FOUND")
    RR = "/supply/requirement-runs/{requirement_run_id}"
    refused(get(c, f"/supply/requirement-runs/{uuid.uuid4()}"), RR, "get", 404, "NOT_FOUND")
    refused(get(cl(p.qa), f"/supply/requirement-runs/{uuid.uuid4()}"), RR, "get", 403, "ACCESS_DENIED")


# ================================================================ DEC-095 (c) opening through HTTP
def test_dec095c_unlotted_opening_then_a_group_count_replaces_it_through_http(p: People) -> None:
    """DEC-095 APPROVED option (c): the accounted (synthetic) Rahkaran total opens one UNLOTTED lot (fresh
    MFA, not the accountant, idempotent, once); an approved OPENING count of the material group then replaces
    it - the material's stock is exactly the counted quantity afterwards."""
    mat, _u = w.stock_material()
    snap = w.accounted_snapshot(
        [w.SnapLine(mat, "7", opening="7"), w.SnapLine(mat, "5", opening="2", inbound="3")],
        uploader=p.dio,
        accountant=p.whm,
    )
    root = w.warehouse_root()
    OB = f"{WH}/opening-balances"
    req = {
        "method": "SNAPSHOT_UNLOTTED",
        "source_snapshot_id": str(snap.pk),
        "location_id": str(root.pk),
        "reason": "افتتاحیه ساختگی از مانده راهکاران",
    }
    refused(post(cl(p.who), OB, req, **idem()), OB, "post", 403, "ACCESS_DENIED")
    refused(post(cl(p.whm2, mfa=False), OB, req, **idem()), OB, "post", 401, "MFA_REQUIRED")
    refused(
        post(cl(p.whm), OB, req, **idem()), OB, "post", 403, "SELF_APPROVAL_FORBIDDEN", "APPROVER_IS_MAKER"
    )
    refused(post(cl(p.whm2), OB, {**req, "location_id": str(w.bin_().pk)}, **idem()), OB, "post", 400,
            "VALIDATION_FAILED", "INVALID")  # fmt: skip
    m2 = cl(p.whm2)  # one session (a login writes its own audit rows)
    h = idem()
    r = post(m2, OB, req, **h)
    out = ok(r, OB, status=201)
    assert (out["entry_count"], out["lot_count"]) == (1, 1)
    (entry,) = out["entries"]
    assert (entry["kind"], entry["qty"], entry["source_snapshot_id"]) == ("OPENING", "12", str(snap.pk))
    (lot,) = out["lots"]
    assert (lot["lot_kind"], lot["quality_status"], lot["grade_text"]) == ("UNLOTTED", "QUARANTINE", None)
    wrote("warehouse.stock_transaction.opening_posted")
    again = post(m2, OB, req, **h)
    assert ok(again, OB, status=201) == out and again["Idempotent-Replayed"] == "true"
    refused(post(m2, OB, {**req, "reason": "دلیل دیگر ساختگی"}, **h), OB, "post", 422,
            "IDEMPOTENCY_KEY_REUSED")  # fmt: skip
    before = counts()
    refused(post(m2, OB, req, **idem()), OB, "post", 409, "STATE_TRANSITION_NOT_ALLOWED",
            "OPENING_BALANCE_EXISTS")  # fmt: skip
    assert counts() == before
    LG = f"{WH}/lots/{{material_lot_id}}"
    assert ok(get(cl(p.who), f"{WH}/lots/{lot['material_lot_id']}"), LG, "get")["lot_kind"] == "UNLOTTED"
    # wave: the approved OPENING count of the material group (no single place) replaces the unlotted lot
    a = w.bin_()
    c = postings.start_count(p.who.caller, kind="OPENING", scope_material_ids=[mat.pk])
    roll = postings.register_count_lot(
        p.who.caller, c.pk, material_id=mat.pk, lot_no="SYN-HTTP-R1", lot_kind="ROLL"
    )
    postings.record_count_line(
        p.who2.caller, c.pk, material_id=mat.pk, location_id=a.pk, counted_qty="9", uom=mat.base_uom_id,
        lot_id=roll.pk,
    )  # fmt: skip
    c.refresh_from_db()
    c = postings.submit_count(p.who.caller, c.pk, expected_version=c.row_version)
    c, _r = postings.approve_count(p.whm.caller, c.pk, expected_version=c.row_version)
    phys = {"method": "PHYSICAL_COUNT", "cycle_count_id": str(c.pk), "reason": "جایگزینی ساختگی"}
    refused(post(m2, OB, {**phys, "location_id": str(root.pk)}, **idem()), OB, "post", 400,
            "VALIDATION_FAILED", "INVALID")  # fmt: skip
    out2 = ok(post(m2, OB, phys, **idem()), OB, status=201)
    assert sorted((e["kind"], e["qty"]) for e in out2["entries"]) == [
        ("COUNT_ADJUSTMENT_OUT", "12"), ("OPENING", "9"),
    ]  # fmt: skip
    total = sum((b.on_hand_qty for b in LotBalance.objects.filter(lot__material=mat)), start=0)
    assert total == 9  # the counted quantity, never 12 unlotted + 9 counted
    assert MaterialLot.objects.filter(material=mat, lot_kind="UNLOTTED").count() == 1  # never deleted
