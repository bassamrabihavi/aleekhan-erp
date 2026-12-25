"""PHASE_04 / 04.4 HTTP flows against PostgreSQL (real sessions, committed rows, no DB mock). Synthetic data
only (``SYN`` units / materials, synthetic people, products of synthetic types). Covers every PHASE_04
page through the HTTP layer with response-schema validation: matrix v4.0 (DEC-074) on the decisive writes
(incl. ``time_study_observer`` and ``production_manager``), fresh MFA, maker != checker / SoD from the
engine, ETag / If-Match 412 on real records (child writes on the revision version), idempotent replay
(same response, ``Idempotent-Replayed``, one effect; another body -> 422), validation 400, pagination,
request id, rate limit, the operations the approved options keep closed (409 RULE_NOT_APPROVED with the
engine reason), TIME-01 / TIME-02 / TC01 / TC18 (no value without a PUBLISHED standard, separate
durations, append-only observations, no operator identity), the signed DEC-011 sheet over HTTP (sampling
verdict, allowance class, estimate «تخمین», the policy = the sheet, approval with the policy, planning
publishes, re-study cause), BOM-01 / BOM-02, the DEC-077 comparator, the DEC-075 release through the 03.4
endpoint and the DEC-079 production sheet (RELEASED package only).
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest
from django.db.models.functions import Now
from django.test import Client, override_settings

from platform_core.devtools import phase03_factories as f3
from platform_core.devtools import phase04_factories as f
from platform_core.devtools.engine_fixtures import caller as engine_caller
from platform_core.devtools.engine_fixtures import give_role, person
from platform_core.devtools.phase01_factories import document, revision, stored_object
from platform_core.devtools.phase02_engine import chain, confirmed_order
from platform_core.devtools.phase02_engine import holder as who
from platform_core.documents.models import DocumentRevision
from platform_core.engineering import bom, opc, packages
from platform_core.engineering.bom_models import BomNode, BomRevision
from platform_core.engineering.models import DxfArtifact, TechnicalPackage
from platform_core.engineering.opc_models import OpcRevision
from platform_core.engineering.time_method import sheet_policy_fields
from platform_core.engineering.time_models import TimeObservation, TimeObservationCorrection, TimePolicy
from platform_core.identity.models import User
from platform_core.material.models import MaterialAlias
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.product_identity.models import Serial

from . import openapi_contract as oc
from .phase01_api import body, code, get, idem, if_match, patch, post, session_client

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
E = "/engineering"
M = "/materials"
T0 = dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.UTC)


# ---------------------------------------------------------------------------------------------- helpers
def holder(*roles: str) -> User:
    u = person()
    for r in roles:
        give_role(u, r)
    return u


class Team:
    """One holder per matrix v4.0 role (two engineering approvers for maker != checker)."""

    def __init__(self) -> None:
        self.engo = holder("engineering_officer")
        self.enga = holder("engineering_approver")
        self.enga2 = holder("engineering_approver")
        self.tso = holder("time_study_observer")
        self.pm = holder("production_manager")
        self.plm = holder("planning_manager")  # matrix v6.3: publishes time standards (DEC-011 item 5)
        self.pds = holder("product_data_steward")
        self.po = holder("planning_officer")
        self.owner = holder("owner_admin")
        self.viewer = holder("management_viewer")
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
    if method == "patch":
        return patch(c, path, data, **h)
    return post(c, path, data, **h)


def ok(r: Any, tpl: str, method: str = "post", status: int = 200) -> dict[str, Any]:
    assert r.status_code == status, (method, tpl, r.status_code, r.content[:800])
    oc.validate_response(tpl, method, r)
    out: dict[str, Any] = body(r)
    return out


def refused(
    r: Any, tpl: str, method: str, status: int, top: str, reason: str | None = None
) -> dict[str, Any]:
    assert r.status_code == status and code(r) == top, (tpl, r.status_code, r.content[:800])
    if reason is not None:
        assert reason in [e["code"] for e in body(r)["errors"]], body(r)
    oc.validate_response(tpl, method, r)
    out: dict[str, Any] = body(r)
    return out


def etag(r: Any) -> int:
    return int(r["ETag"].strip('"'))


def wrote(action: str, event: str) -> None:
    assert AuditEvent.objects.filter(action=action).exists(), action
    assert OutboxEvent.objects.filter(event_type=event).exists(), event


def _caller(u: User) -> Any:
    return engine_caller(u, mfa=True)


# ======================================================================================= materials (page 14)
def test_material_master_match_aliases_and_conversions() -> None:
    t = Team()
    area = f.uom("AREA")
    m1 = f.material(area, canonical_name_fa="چرم ساختگی قهوه‌ای")
    for i in range(2):
        f.material(area, canonical_name_fa=f"آستر ساختگی {i}")
    L = f"{M}/items"
    p1 = ok(call(t.c["viewer"], "get", L, params={"page_size": 2}), L, "get")
    assert len(p1["items"]) == 2 and p1["page"]["next_cursor"]
    p2 = ok(
        call(t.c["viewer"], "get", L, params={"page_size": 2, "cursor": p1["page"]["next_cursor"]}), L, "get"
    )
    assert len(p2["items"]) == 1 and p2["page"]["next_cursor"] is None
    found = ok(call(t.c["pm"], "get", L, params={"q": "قهوه"}), L, "get")
    assert [x["material_id"] for x in found["items"]] == [str(m1.pk)]
    for bad in ({"page_size": 0}, {"cursor": "tampered"}, {"status": "NOPE"}):
        refused(call(t.c["viewer"], "get", L, params=bad), L, "get", 400, "VALIDATION_FAILED")
    G = f"{M}/items/{{material_id}}"
    r = call(t.c["viewer"], "get", G, ids={"material_id": m1.pk})
    item = ok(r, G, "get")
    assert item["code"] == m1.code and isinstance(item["code"], str) and etag(r) == item["row_version"]
    refused(call(t.c["viewer"], "get", G, ids={"material_id": uuid.uuid4()}), G, "get", 404, "NOT_FOUND")
    refused(call(t.c["employee"], "get", G, ids={"material_id": m1.pk}), G, "get", 403, "ACCESS_DENIED")
    # suggestions only (C-127): side-effect free POST, no Idempotency-Key, nothing written
    X = f"{M}/items/match"
    before = AuditEvent.objects.count()
    sug = ok(call(t.c["viewer"], "post", X, {"text": "چرم ساختگی قهوه‌ای", "limit": 3}), X)
    assert (
        sug["suggestions"][0]["material_id"] == str(m1.pk) and sug["suggestions"][0]["basis"] == "FOLDED_NAME"
    )
    assert sug["suggestions"][0]["score"] == "1.000" and AuditEvent.objects.count() == before
    refused(call(t.c["viewer"], "post", X, {"text": "", "limit": 50}), X, "post", 400, "VALIDATION_FAILED")
    # alias: proposer (steward) -> decider (approver, fresh MFA, != proposer)
    A = f"{M}/aliases"
    key = idem()
    data = {"alias_text_raw": "charm qahvei syn", "material_id": str(m1.pk), "reason": "نام قدیمی کارگاه"}
    al = ok(call(t.c["pds"], "post", A, data, **key), A, status=201)
    assert al["status"] == "PROPOSED" and al["proposed_by"] == str(t.pds.pk)
    r = call(t.c["pds"], "post", A, data, **key)
    assert ok(r, A, status=201) == al and r["Idempotent-Replayed"] == "true"
    refused(
        call(t.c["pds"], "post", A, {**data, "reason": "دلیل دیگر"}, **key),
        A,
        "post",
        422,
        "IDEMPOTENCY_KEY_REUSED",
    )
    assert MaterialAlias.objects.filter(material=m1).count() == 1
    refused(call(t.c["viewer"], "post", A, data, **idem()), A, "post", 403, "ACCESS_DENIED")
    refused(call(t.c["pds"], "post", A, {**data, "x": 1}, **idem()), A, "post", 400, "VALIDATION_FAILED")
    Ap = f"{M}/aliases/{{material_alias_id}}/approve"
    ids = {"material_alias_id": al["material_alias_id"]}
    refused(
        call(t.c["pds"], "post", Ap, {}, ids=ids, **if_match(al["row_version"])),
        Ap,
        "post",
        403,
        "ACCESS_DENIED",
    )
    nomfa = session_client(t.enga, mfa=False)
    r = call(nomfa, "post", Ap, {}, ids=ids, **if_match(al["row_version"]))
    assert r.status_code == 401 and code(r) == "MFA_REQUIRED"
    refused(call(t.c["enga"], "post", Ap, {}, ids=ids, **if_match(99)), Ap, "post", 412, "VERSION_CONFLICT")
    al2 = ok(call(t.c["enga"], "post", Ap, {"note": "تأیید"}, ids=ids, **if_match(al["row_version"])), Ap)
    assert al2["status"] == "APPROVED" and al2["decided_by"] == str(t.enga.pk)
    wrote("material.alias.approve", "material.alias.approved")
    al3 = ok(call(t.c["pds"], "post", A, {**data, "alias_text_raw": "syn other"}, **idem()), A, status=201)
    Rj = f"{M}/aliases/{{material_alias_id}}/reject"
    rj = ok(
        call(
            t.c["owner"],
            "post",
            Rj,
            {"reason": "نام دیگری است"},
            ids={"material_alias_id": al3["material_alias_id"]},
            **if_match(al3["row_version"]),
        ),
        Rj,
    )
    assert rj["status"] == "REJECTED"
    lst = ok(
        call(t.c["viewer"], "get", A, params={"material_id": str(m1.pk), "status": "APPROVED"}), A, "get"
    )
    assert [x["material_alias_id"] for x in lst["items"]] == [al["material_alias_id"]]
    # units and conversions (proposer != decider)
    U = f"{M}/uoms"
    assert area.code in {u["code"] for u in ok(call(t.c["viewer"], "get", U), U, "get")["items"]}
    length = f.uom("LENGTH")
    other = f.uom("AREA")
    C = f"{M}/uom-conversions"
    conv = ok(
        call(
            t.c["pds"],
            "post",
            C,
            {"from_uom": area.code, "to_uom": other.code, "factor": "100", "basis_note": "سند ساختگی"},
            **idem(),
        ),
        C,
        status=201,
    )
    assert conv["status"] == "PROPOSED" and conv["factor"] == "100"
    refused(
        call(
            t.c["pds"],
            "post",
            C,
            {"from_uom": area.code, "to_uom": length.code, "factor": "2", "basis_note": "گروه دیگر"},
            **idem(),
        ),
        C,
        "post",
        400,
        "VALIDATION_FAILED",
        "UOM_GROUP_MISMATCH",
    )
    Ca = f"{M}/uom-conversions/{{uom_conversion_id}}/approve"
    cid = {"uom_conversion_id": conv["uom_conversion_id"]}
    done = ok(call(t.c["enga"], "post", Ca, {}, ids=cid, **if_match(conv["row_version"])), Ca)
    assert done["status"] == "APPROVED"
    listed = ok(call(t.c["pm"], "get", C, params={"status": "APPROVED"}), C, "get")
    assert [x["uom_conversion_id"] for x in listed["items"]] == [conv["uom_conversion_id"]]


# ======================================================================================= reference lists
def test_reference_roles_attributes_resource_classes_and_templates() -> None:
    t = Team()
    R = f"{E}/material-roles"
    role = ok(
        call(
            t.c["pds"], "post", R, {"code": "SYN_ROLE", "label_fa": "نقش ساختگی", "sort_order": 5}, **idem()
        ),
        R,
        status=201,
    )
    assert role["display_prefix_fa"] == "" and role["status"] == "ACTIVE"
    refused(
        call(t.c["pds"], "post", R, {"code": "syn", "label_fa": "x"}, **idem()),
        R,
        "post",
        400,
        "VALIDATION_FAILED",
    )
    Rp = f"{E}/material-roles/{{material_role_code}}"
    rid = {"material_role_code": "SYN_ROLE"}
    refused(
        call(t.c["engo"], "patch", Rp, {"sort_order": 6}, ids=rid, **if_match(9)),
        Rp,
        "patch",
        412,
        "VERSION_CONFLICT",
    )
    role2 = ok(
        call(t.c["engo"], "patch", Rp, {"sort_order": 6}, ids=rid, **if_match(role["row_version"])),
        Rp,
        "patch",
    )
    assert role2["sort_order"] == 6 and role2["row_version"] > role["row_version"]
    refused(
        call(t.c["engo"], "patch", f"{E}/material-roles/NOPE_ROLE", {"sort_order": 1}, **if_match(1)),
        f"{E}/material-roles/{{material_role_code}}",
        "patch",
        404,
        "NOT_FOUND",
    )
    assert "SYN_ROLE" in {x["code"] for x in ok(call(t.c["viewer"], "get", R), R, "get")["items"]}
    B = f"{E}/bom-attributes"
    col = ok(
        call(
            t.c["pds"],
            "post",
            B,
            {"kind": "COLOUR", "label_fa": "قهوه‌ای ساختگی", "legacy_texts": ["قهوه ای"]},
            **idem(),
        ),
        B,
        status=201,
    )
    assert col["kind"] == "COLOUR" and col["legacy_texts"] == ["قهوه ای"]
    refused(call(t.c["viewer"], "get", B), B, "get", 400, "VALIDATION_FAILED")  # kind is required
    lst = ok(call(t.c["viewer"], "get", B, params={"kind": "COLOUR", "q": "قهوه"}), B, "get")
    assert [x["bom_attribute_id"] for x in lst["items"]] == [col["bom_attribute_id"]]
    Bp = f"{E}/bom-attributes/{{bom_attribute_id}}"
    ret = ok(
        call(
            t.c["pds"],
            "patch",
            Bp,
            {"status": "RETIRED"},
            ids={"bom_attribute_id": col["bom_attribute_id"]},
            **if_match(col["row_version"]),
        ),
        Bp,
        "patch",
    )
    assert ret["status"] == "RETIRED"
    # resource classes: same kind + code again = the existing row (200)
    C = f"{E}/resource-classes"
    rc_body = {"kind": "MACHINE_CLASS", "code": "SYN_PRESS", "label_fa": "پرس ساختگی"}
    rc = ok(call(t.c["engo"], "post", C, rc_body, **idem()), C, status=201)
    again = ok(call(t.c["engo"], "post", C, rc_body, **idem()), C, status=200)
    assert again["resource_class_id"] == rc["resource_class_id"]
    refused(call(t.c["pds"], "post", C, rc_body, **idem()), C, "post", 403, "ACCESS_DENIED")  # opc_reference
    Cp = f"{E}/resource-classes/{{resource_class_id}}"
    rc2 = ok(
        call(
            t.c["enga"],
            "patch",
            Cp,
            {"label_fa": "پرس ساختگی ۲"},
            ids={"resource_class_id": rc["resource_class_id"]},
            **if_match(rc["row_version"]),
        ),
        Cp,
        "patch",
    )
    assert rc2["label_fa"] == "پرس ساختگی ۲"
    assert ok(call(t.c["tso"], "get", C, params={"kind": "MACHINE_CLASS"}), C, "get")["items"]
    # operation templates: drafted / edited; approval closed (DEC-010 (a))
    O_ = f"{E}/operation-templates"
    tpl = ok(
        call(
            t.c["engo"],
            "post",
            O_,
            {
                "family": "SHOE",
                "operation_code": "SHO-010",
                "title_fa": "برش ساختگی",
                "op_kind": "MANUAL",
                "provenance": "PROPOSED",
                "change_reason": "الگوی ساختگی",
            },
            **idem(),
        ),
        O_,
        status=201,
    )
    assert tpl["output_uom"] == "PAIR" and tpl["status"] == "DRAFT"  # DEC-058: shoe = pair, derived
    Op = f"{E}/operation-templates/{{operation_template_id}}"
    tid = {"operation_template_id": tpl["operation_template_id"]}
    r = call(t.c["tso"], "get", Op, ids=tid)
    assert ok(r, Op, "get")["title_fa"] == "برش ساختگی" and etag(r) == tpl["row_version"]
    tpl2 = ok(
        call(t.c["engo"], "patch", Op, {"route_stage": "برش"}, ids=tid, **if_match(tpl["row_version"])),
        Op,
        "patch",
    )
    Oa = f"{E}/operation-templates/{{operation_template_id}}/approve"
    refused(call(t.c["enga"], "post", Oa, {}, ids=tid, **if_match(1)), Oa, "post", 412, "VERSION_CONFLICT")
    closed = refused(
        call(t.c["enga"], "post", Oa, {}, ids=tid, **if_match(tpl2["row_version"])),
        Oa,
        "post",
        409,
        "RULE_NOT_APPROVED",
        "TEMPLATE_APPROVAL_CLOSED",
    )
    assert closed["decision_id"] == "DEC-010"
    assert ok(call(t.c["viewer"], "get", O_, params={"family": "SHOE", "status": "DRAFT"}), O_, "get")[
        "items"
    ]


# ======================================================================================= BOM (page 15)
def _bom_setup(t: Team) -> tuple[Any, Any, Any]:
    _s, sr = chain()
    area = f.uom("AREA")
    m = f.material(area)
    return sr, area, m


def test_bom_tree_lines_validation_approval_and_reads() -> None:
    t = Team()
    sr, area, m = _bom_setup(t)
    L = f"{E}/boms"
    r0 = ok(
        call(
            t.c["engo"],
            "post",
            L,
            {"style_revision_id": str(sr.pk), "origin": "MANUAL", "note": "ساختگی"},
            **idem(),
        ),
        L,
        status=201,
    )
    assert r0["status"] == "DRAFT" and r0["line_count"] == 0
    refused(
        call(t.c["engo"], "post", L, {"style_revision_id": str(sr.pk), "origin": "COPY"}, **idem()),
        L,
        "post",
        400,
        "VALIDATION_FAILED",
    )
    refused(
        call(t.c["engo"], "post", L, {"style_revision_id": str(sr.pk), "origin": "MANUAL"}, **idem()),
        L,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "OPEN_REVISION_EXISTS",
    )
    refused(
        call(t.c["pm"], "post", L, {"style_revision_id": str(sr.pk), "origin": "MANUAL"}, **idem()),
        L,
        "post",
        403,
        "ACCESS_DENIED",
    )
    ids = {"bom_revision_id": r0["bom_revision_id"]}
    N = f"{E}/boms/{{bom_revision_id}}/nodes"
    r = call(t.c["viewer"], "get", N, ids=ids)
    nodes = ok(r, N, "get")["items"]
    assert len(nodes) == 1 and nodes[0]["node_kind"] == "PRODUCT" and etag(r) == r0["row_version"]
    root = nodes[0]["bom_node_id"]
    part_body = {
        "parent_node_id": root,
        "node_kind": "PART",
        "name_fa": "قطعه ساختگی",
        "qty_per_parent": "2",
        "qty_uom": area.code,
        "cut_qty_per_unit": 2,
    }
    r = call(t.c["engo"], "post", N, part_body, ids=ids, **idem())
    part = ok(r, N, status=201)
    v = etag(r)
    assert v > r0["row_version"] and part["qty_per_parent"] == "2"
    refused(
        call(t.c["engo"], "post", N, {**part_body, "qty_per_parent": 2}, ids=ids, **idem()),
        N,
        "post",
        400,
        "VALIDATION_FAILED",
    )
    # lines: by material id (RESOLVED) and by raw text (UNRESOLVED); BOM-01 several lines per role
    Ln = f"{E}/boms/{{bom_revision_id}}/lines"
    line_body = {
        "node_id": part["bom_node_id"],
        "role_code": "EXTRA_LEATHER",
        "material_id": str(m.pk),
        "net_qty": "0.5",
        "qty_uom": area.code,
        "waste_source": "LINE",
        "waste_rate": "0.1",
        "waste_reason": "مقدار ساختگی مهندس",
    }
    key = idem()
    r = call(t.c["engo"], "post", Ln, line_body, ids=ids, **key)
    l1 = ok(r, Ln, status=201)
    assert (
        l1["resolution"] == "RESOLVED" and l1["material_code_snapshot"] == m.code and l1["display_order"] == 1
    )
    r2 = call(t.c["engo"], "post", Ln, line_body, ids=ids, **key)
    assert ok(r2, Ln, status=201) == l1 and r2["Idempotent-Replayed"] == "true"
    l2 = ok(
        call(
            t.c["engo"],
            "post",
            Ln,
            {
                "node_id": part["bom_node_id"],
                "role_code": "EXTRA_LEATHER",
                "material_text_raw": "ماده ناشناخته",
                "waste_source": "UNKNOWN",
            },
            ids=ids,
            **idem(),
        ),
        Ln,
        status=201,
    )
    assert l2["resolution"] == "UNRESOLVED" and l2["net_qty"] is None and l2["display_order"] == 2
    lines = ok(call(t.c["viewer"], "get", Ln, ids=ids, params={"node_id": part["bom_node_id"]}), Ln, "get")[
        "items"
    ]
    assert [x["bom_line_id"] for x in lines] == [l1["bom_line_id"], l2["bom_line_id"]]
    # validation lists every unknown (side-effect free), never a 0
    V = f"{E}/boms/{{bom_revision_id}}/validate"
    val = ok(call(t.c["viewer"], "post", V, {}, ids=ids), V)
    codes = {p["code"] for p in val["problems"]}
    assert (
        not val["ready"] and {"BOM_LINE_UNRESOLVED", "BOM_QUANTITY_UNKNOWN", "WASTE_SOURCE_UNKNOWN"} <= codes
    )
    assert all(p["message_fa"] and p["ref_kind"] == "LINE" for p in val["problems"])
    # aggregate refused while incomplete
    Ag = f"{E}/boms/{{bom_revision_id}}/aggregate"
    refused(call(t.c["viewer"], "get", Ag, ids=ids), Ag, "get", 409, "STATE_TRANSITION_NOT_ALLOWED")
    # child writes on the revision version: stale -> 412
    v = BomRevision.objects.get(pk=ids["bom_revision_id"]).row_version
    Lp = f"{E}/bom-lines/{{bom_line_id}}"
    refused(
        call(
            t.c["engo"],
            "patch",
            Lp,
            {"net_qty": "1"},
            ids={"bom_line_id": l1["bom_line_id"]},
            **if_match(v - 1),
        ),
        Lp,
        "patch",
        412,
        "VERSION_CONFLICT",
    )
    r = call(
        t.c["engo"], "patch", Lp, {"net_qty": "0.75"}, ids={"bom_line_id": l1["bom_line_id"]}, **if_match(v)
    )
    l1b = ok(r, Lp, "patch")
    assert l1b["net_qty"] == "0.75" and l1b["material_id"] == str(m.pk) and l1b["waste_rate"] == "0.1"
    v = etag(r)
    Rm = f"{E}/bom-lines/{{bom_line_id}}/remove"
    rev = ok(call(t.c["engo"], "post", Rm, {}, ids={"bom_line_id": l2["bom_line_id"]}, **if_match(v)), Rm)
    assert rev["line_count"] == 1 and rev["unresolved_line_count"] == 0
    v = rev["row_version"]
    l3 = ok(call(t.c["engo"], "post", Ln, line_body, ids=ids, **idem()), Ln, status=201)
    v = BomRevision.objects.get(pk=ids["bom_revision_id"]).row_version
    O_ = f"{E}/boms/{{bom_revision_id}}/line-order"
    order = {
        "node_id": part["bom_node_id"],
        "role_code": "EXTRA_LEATHER",
        "bom_line_ids": [l3["bom_line_id"], l1["bom_line_id"]],
    }
    r = call(t.c["engo"], "post", O_, order, ids=ids, **if_match(v))
    re_ = ok(r, O_)["items"]
    assert [(x["bom_line_id"], x["display_order"]) for x in re_] == [
        (l3["bom_line_id"], 1),
        (l1["bom_line_id"], 2),
    ]
    v = etag(r)
    Np = f"{E}/bom-nodes/{{bom_node_id}}"
    r = call(
        t.c["engo"],
        "patch",
        Np,
        {"crop_direction": "طولی"},
        ids={"bom_node_id": part["bom_node_id"]},
        **if_match(v),
    )
    assert ok(r, Np, "patch")["crop_direction"] == "طولی"
    v = etag(r)
    asm = ok(
        call(
            t.c["engo"],
            "post",
            N,
            {
                "parent_node_id": root,
                "node_kind": "ASSEMBLY",
                "name_fa": "مونتاژ خالی",
                "qty_per_parent": "1",
                "qty_uom": area.code,
            },
            ids=ids,
            **idem(),
        ),
        N,
        status=201,
    )
    v = BomRevision.objects.get(pk=ids["bom_revision_id"]).row_version
    Nr = f"{E}/bom-nodes/{{bom_node_id}}/remove"
    rev = ok(call(t.c["engo"], "post", Nr, {}, ids={"bom_node_id": asm["bom_node_id"]}, **if_match(v)), Nr)
    Up = f"{E}/boms/{{bom_revision_id}}"
    rev = ok(
        call(t.c["engo"], "patch", Up, {"note": "یادداشت ساختگی ۲"}, ids=ids, **if_match(rev["row_version"])),
        Up,
        "patch",
    )
    assert rev["note"] == "یادداشت ساختگی ۲"
    assert ok(call(t.c["viewer"], "post", V, {}, ids=ids), V)["ready"] is True
    agg = ok(call(t.c["pm"], "get", Ag, ids=ids, params={"quantity": "10"}), Ag, "get")
    assert (
        agg["quantity"] == "10" and agg["rows"][0]["material_code"] == m.code and agg["rows"][0]["complete"]
    )
    assert agg["rows"][0]["line_count"] == 2
    refused(
        call(t.c["viewer"], "get", Ag, ids=ids, params={"quantity": "-1"}),
        Ag,
        "get",
        400,
        "VALIDATION_FAILED",
    )
    # submit -> approve (SoD: the maker never approves; approver with fresh MFA)
    S_ = f"{E}/boms/{{bom_revision_id}}/submit"
    rev = ok(call(t.c["engo"], "post", S_, {}, ids=ids, **if_match(rev["row_version"])), S_)
    Ap = f"{E}/boms/{{bom_revision_id}}/approve"
    maker_approver = holder("engineering_officer", "engineering_approver")
    refused(
        call(t.c["engo"], "post", Ap, {}, ids=ids, **if_match(rev["row_version"])),
        Ap,
        "post",
        403,
        "ACCESS_DENIED",
    )
    rev = ok(call(t.c["enga"], "post", Ap, {"note": "تأیید"}, ids=ids, **if_match(rev["row_version"])), Ap)
    assert rev["status"] == "APPROVED" and rev["decided_by"] == str(t.enga.pk)
    wrote("engineering.bom_revision.approve", "engineering.bom_revision.approved")
    # copy (DEC-078) + comparison + reject; the maker who approves his own copy is refused
    c = session_client(maker_approver)
    cp = ok(
        call(
            c,
            "post",
            L,
            {
                "style_revision_id": str(sr.pk),
                "origin": "COPY",
                "copy_from_bom_revision_id": rev["bom_revision_id"],
                "change_reason": "نسخه بعدی",
            },
            **idem(),
        ),
        L,
        status=201,
    )
    assert cp["copied_from_bom_revision_id"] == rev["bom_revision_id"] and cp["origin"] == "COPY"
    Cm = f"{E}/boms/{{bom_revision_id}}/comparison"
    cmp_ = ok(
        call(
            t.c["viewer"],
            "get",
            Cm,
            ids={"bom_revision_id": cp["bom_revision_id"]},
            params={"other_bom_revision_id": rev["bom_revision_id"]},
        ),
        Cm,
        "get",
    )
    assert cmp_["changes"] == []
    refused(call(t.c["viewer"], "get", Cm, ids=ids), Cm, "get", 400, "VALIDATION_FAILED")
    cids = {"bom_revision_id": cp["bom_revision_id"]}
    cp = ok(call(c, "post", S_, {}, ids=cids, **if_match(cp["row_version"])), S_)
    refused(
        call(c, "post", Ap, {}, ids=cids, **if_match(cp["row_version"])),
        Ap,
        "post",
        403,
        "SELF_APPROVAL_FORBIDDEN",
        "APPROVER_IS_MAKER",
    )
    Rj = f"{E}/boms/{{bom_revision_id}}/reject"
    refused(
        call(t.c["enga2"], "post", Rj, {"reason": ""}, ids=cids, **if_match(cp["row_version"])),
        Rj,
        "post",
        400,
        "VALIDATION_FAILED",
    )
    rej = ok(
        call(
            t.c["enga2"], "post", Rj, {"reason": "نیاز به بازبینی"}, ids=cids, **if_match(cp["row_version"])
        ),
        Rj,
    )
    assert rej["status"] == "REJECTED"
    # DEC-077 comparator: no approved pattern extraction yet -> NO_PATTERN_PIECES, never part of the release
    Dx = f"{E}/boms/{{bom_revision_id}}/dxf-reconciliation"
    rec = ok(call(t.c["viewer"], "get", Dx, ids=ids), Dx, "get")
    assert (
        rec["verdict"] == "NO_PATTERN_PIECES"
        and rec["part_of_release"] is False
        and rec["decision_id"] == "DEC-077"
    )
    assert rec["part_count"] == 1 and rec["parts_without_pattern"] == 1 and rec["piece_count"] is None
    listed = ok(
        call(t.c["viewer"], "get", L, params={"style_revision_id": str(sr.pk), "status": "APPROVED"}),
        L,
        "get",
    )
    assert [x["bom_revision_id"] for x in listed["items"]] == [rev["bom_revision_id"]]
    G = f"{E}/boms/{{bom_revision_id}}"
    r = call(t.c["po"], "get", G, ids=ids)
    assert ok(r, G, "get")["status"] == "APPROVED" and etag(r) == rev["row_version"]


def test_waste_rules_and_legacy_import_stay_closed_dec031() -> None:
    t = Team()
    W = f"{E}/waste-rules"
    w = ok(
        call(
            t.c["engo"],
            "post",
            W,
            {
                "scope_kind": "ROLE",
                "scope_ref": "EXTRA_LEATHER",
                "waste_rate": "0.08",
                "reason": "جدول ساختگی",
            },
            **idem(),
        ),
        W,
        status=201,
    )
    assert w["status"] == "DRAFT" and w["scope_ref"] == "EXTRA_LEATHER" and w["waste_rate"] == "0.08"
    wid = {"waste_rule_id": w["waste_rule_id"]}
    Ws = f"{E}/waste-rules/{{waste_rule_id}}/submit"
    w = ok(call(t.c["engo"], "post", Ws, {}, ids=wid, **if_match(w["row_version"])), Ws)
    assert w["status"] == "SUBMITTED"
    Wa = f"{E}/waste-rules/{{waste_rule_id}}/approve"
    refused(
        call(t.c["engo"], "post", Wa, {}, ids=wid, **if_match(w["row_version"])),
        Wa,
        "post",
        403,
        "ACCESS_DENIED",
    )
    closed = refused(
        call(t.c["enga"], "post", Wa, {}, ids=wid, **if_match(w["row_version"])),
        Wa,
        "post",
        409,
        "RULE_NOT_APPROVED",
        "WASTE_RULE_NOT_APPROVED",
    )
    assert closed["decision_id"] == "DEC-031"
    G = f"{E}/waste-rules/{{waste_rule_id}}"
    assert ok(call(t.c["viewer"], "get", G, ids=wid), G, "get")["status"] == "SUBMITTED"
    assert ok(call(t.c["viewer"], "get", W, params={"status": "SUBMITTED"}), W, "get")["items"]
    # legacy workbook: staged only (nothing read), apply closed
    doc = revision(
        document(t.engo), t.engo, obj=stored_object(), upload_type_id="xlsx", original_name="syn_bom.xlsx"
    )
    DocumentRevision.objects.filter(pk=doc.pk).update(
        scan_status="CLEAN", scanned_at=Now(), scanner_version="syn"
    )
    I_ = f"{E}/bom-imports"
    imp = ok(call(t.c["engo"], "post", I_, {"document_revision_id": str(doc.pk)}, **idem()), I_, status=201)
    assert imp["state"] == "STAGED" and imp["row_count"] == 0 and imp["layout_version"] == "UNCONFIRMED"
    again = ok(call(t.c["engo"], "post", I_, {"document_revision_id": str(doc.pk)}, **idem()), I_, status=200)
    assert again["bom_import_id"] == imp["bom_import_id"]
    iid = {"bom_import_id": imp["bom_import_id"]}
    Ia = f"{E}/bom-imports/{{bom_import_id}}/apply"
    _s, sr = chain()
    payload = {"target_style_revision_id": str(sr.pk), "change_reason": "اعمال ساختگی"}
    refused(
        call(t.c["engo"], "post", Ia, payload, ids=iid, **if_match(imp["row_version"] + 1)),
        Ia,
        "post",
        412,
        "VERSION_CONFLICT",
    )
    refused(
        call(t.c["engo"], "post", Ia, payload, ids=iid, **if_match(imp["row_version"])),
        Ia,
        "post",
        409,
        "RULE_NOT_APPROVED",
        "BOM_IMPORT_MAPPING_NOT_APPROVED",
    )
    Ig = f"{E}/bom-imports/{{bom_import_id}}"
    assert ok(call(t.c["viewer"], "get", Ig, ids=iid), Ig, "get")["state"] == "STAGED"
    assert ok(call(t.c["viewer"], "get", I_, params={"state": "STAGED"}), I_, "get")["items"]


# ======================================================================================= OPC (page 16)
def test_opc_graph_operations_resources_and_approval_dec010() -> None:
    t = Team()
    _s, sr = chain()
    O_ = f"{E}/operation-templates"
    tpl = ok(
        call(
            t.c["engo"],
            "post",
            O_,
            {
                "family": "BAG",
                "operation_code": "BAG-010",
                "title_fa": "برش",
                "op_kind": "MANUAL",
                "provenance": "LEGACY_ROUTE",
                "change_reason": "مسیر قدیم",
            },
            **idem(),
        ),
        O_,
        status=201,
    )
    L = f"{E}/opc"
    r0 = ok(
        call(
            t.c["engo"],
            "post",
            L,
            {"style_revision_id": str(sr.pk), "operation_template_ids": [tpl["operation_template_id"]]},
            **idem(),
        ),
        L,
        status=201,
    )
    assert r0["operation_count"] == 1 and r0["status"] == "DRAFT"
    ids = {"opc_revision_id": r0["opc_revision_id"]}
    Ops = f"{E}/opc/{{opc_revision_id}}/operations"
    ops = ok(call(t.c["tso"], "get", Ops, ids=ids), Ops, "get")["items"]
    assert ops[0]["seq_label"] == "10" and ops[0]["operation_template_id"] == tpl["operation_template_id"]
    assert ops[0]["standard"] == "NO_APPROVED_STANDARD"  # TIME-01: never 0
    unit = r0["output_uom"]
    wrong = "PAIR" if unit == "PIECE" else "PIECE"
    refused(
        call(
            t.c["engo"],
            "post",
            Ops,
            {"seq_label": "20", "title_fa": "دوخت", "op_kind": "MANUAL", "output_uom": wrong},
            ids=ids,
            **idem(),
        ),
        Ops,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "OUTPUT_UNIT_MISMATCH",
    )
    o2 = ok(
        call(
            t.c["engo"],
            "post",
            Ops,
            {"seq_label": "20", "title_fa": "دوخت", "op_kind": "MANUAL", "min_persons": 1, "max_persons": 2},
            ids=ids,
            **idem(),
        ),
        Ops,
        status=201,
    )
    o3 = ok(
        call(
            t.c["engo"],
            "post",
            Ops,
            {"seq_label": "30", "title_fa": "خشک شدن", "op_kind": "WAIT"},
            ids=ids,
            **idem(),
        ),
        Ops,
        status=201,
    )
    refused(
        call(
            t.c["engo"],
            "post",
            Ops,
            {"seq_label": "40", "title_fa": "انتظار", "op_kind": "WAIT", "max_persons": 1},
            ids=ids,
            **idem(),
        ),
        Ops,
        "post",
        400,
        "VALIDATION_FAILED",
        "WAIT_HAS_PERSONS",
    )
    D = f"{E}/opc/{{opc_revision_id}}/dependencies"
    first = ops[0]["opc_operation_id"]
    d1 = ok(
        call(
            t.c["engo"],
            "post",
            D,
            {"predecessor_id": first, "successor_id": o2["opc_operation_id"]},
            ids=ids,
            **idem(),
        ),
        D,
        status=201,
    )
    ok(
        call(
            t.c["engo"],
            "post",
            D,
            {"predecessor_id": first, "successor_id": o3["opc_operation_id"]},
            ids=ids,
            **idem(),
        ),
        D,
        status=201,
    )
    refused(
        call(
            t.c["engo"],
            "post",
            D,
            {"predecessor_id": o2["opc_operation_id"], "successor_id": first},
            ids=ids,
            **idem(),
        ),
        D,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "OPC_DEPENDENCY_CYCLE",
    )
    d3 = ok(
        call(
            t.c["engo"],
            "post",
            D,
            {"predecessor_id": o3["opc_operation_id"], "successor_id": o2["opc_operation_id"]},
            ids=ids,
            **idem(),
        ),
        D,
        status=201,
    )
    Vg = f"{E}/opc/{{opc_revision_id}}/validate"
    val = ok(call(t.c["viewer"], "post", Vg, {}, ids=ids), Vg)
    assert val["acyclic"] and val["parallel_levels"][1] == [o3["opc_operation_id"]]
    v = OpcRevision.objects.get(pk=ids["opc_revision_id"]).row_version
    Dr = f"{E}/opc-dependencies/{{opc_dependency_id}}/remove"
    refused(
        call(
            t.c["engo"], "post", Dr, {}, ids={"opc_dependency_id": d3["opc_dependency_id"]}, **if_match(v - 1)
        ),
        Dr,
        "post",
        412,
        "VERSION_CONFLICT",
    )
    rev = ok(
        call(t.c["engo"], "post", Dr, {}, ids={"opc_dependency_id": d3["opc_dependency_id"]}, **if_match(v)),
        Dr,
    )
    val = ok(call(t.c["viewer"], "post", Vg, {}, ids=ids), Vg)
    assert val["acyclic"] and val["ready"] and val["parallel_levels"][0] == [first]
    assert sorted(val["parallel_levels"][1]) == sorted([o2["opc_operation_id"], o3["opc_operation_id"]])
    # several resource requirements per operation
    C = f"{E}/resource-classes"
    rc = ok(
        call(t.c["engo"], "post", C, {"kind": "SKILL", "code": "SYN_SEW", "label_fa": "دوخت"}, **idem()),
        C,
        status=201,
    )
    Rq = f"{E}/opc-operations/{{opc_operation_id}}/resource-requirements"
    oid = {"opc_operation_id": o2["opc_operation_id"]}
    q = ok(
        call(
            t.c["engo"],
            "post",
            Rq,
            {"resource_class_id": rc["resource_class_id"], "quantity": 2},
            ids=oid,
            **idem(),
        ),
        Rq,
        status=201,
    )
    op_now = ok(call(t.c["viewer"], "get", Ops, ids=ids), Ops, "get")["items"]
    o2_now = next(x for x in op_now if x["opc_operation_id"] == o2["opc_operation_id"])
    assert o2_now["predecessor_ids"] == [first] and o2_now["resource_requirements"][0]["quantity"] == 2
    assert o2_now["dependencies"][0]["opc_dependency_id"] == d1["opc_dependency_id"]
    v = OpcRevision.objects.get(pk=ids["opc_revision_id"]).row_version
    Qr = f"{E}/opc-resource-requirements/{{resource_requirement_id}}/remove"
    rev = ok(
        call(
            t.c["engo"],
            "post",
            Qr,
            {},
            ids={"resource_requirement_id": q["resource_requirement_id"]},
            **if_match(v),
        ),
        Qr,
    )
    Up = f"{E}/opc-operations/{{opc_operation_id}}"
    r = call(
        t.c["engo"],
        "patch",
        Up,
        {"title_fa": "دوخت اصلی", "quality_gate": True},
        ids=oid,
        **if_match(rev["row_version"]),
    )
    assert ok(r, Up, "patch")["quality_gate"] is True
    v = etag(r)
    extra = ok(
        call(
            t.c["engo"],
            "post",
            Ops,
            {"seq_label": "90", "title_fa": "حذف‌شدنی", "op_kind": "QC"},
            ids=ids,
            **idem(),
        ),
        Ops,
        status=201,
    )
    v = OpcRevision.objects.get(pk=ids["opc_revision_id"]).row_version
    Or = f"{E}/opc-operations/{{opc_operation_id}}/remove"
    rev = ok(
        call(t.c["engo"], "post", Or, {}, ids={"opc_operation_id": extra["opc_operation_id"]}, **if_match(v)),
        Or,
    )
    assert rev["operation_count"] == 3
    S_ = f"{E}/opc/{{opc_revision_id}}/submit"
    rev = ok(call(t.c["engo"], "post", S_, {}, ids=ids, **if_match(rev["row_version"])), S_)
    Ap = f"{E}/opc/{{opc_revision_id}}/approve"
    refused(
        call(t.c["pm"], "post", Ap, {}, ids=ids, **if_match(rev["row_version"])),
        Ap,
        "post",
        403,
        "ACCESS_DENIED",
    )
    rev = ok(
        call(t.c["enga"], "post", Ap, {"note": "تأیید مسیر"}, ids=ids, **if_match(rev["row_version"])), Ap
    )
    assert rev["status"] == "APPROVED" and rev["decided_by"] == str(t.enga.pk)
    G = f"{E}/opc/{{opc_revision_id}}"
    assert ok(call(t.c["po"], "get", G, ids=ids), G, "get")["status"] == "APPROVED"
    assert ok(call(t.c["viewer"], "get", L, params={"style_revision_id": str(sr.pk)}), L, "get")["items"]
    # a second revision is rejected with a reason
    r2 = ok(
        call(
            t.c["engo"],
            "post",
            L,
            {
                "style_revision_id": str(sr.pk),
                "copy_from_opc_revision_id": rev["opc_revision_id"],
                "change_reason": "نسخه دوم",
            },
            **idem(),
        ),
        L,
        status=201,
    )
    i2 = {"opc_revision_id": r2["opc_revision_id"]}
    r2 = ok(call(t.c["engo"], "post", S_, {}, ids=i2, **if_match(r2["row_version"])), S_)
    Rj = f"{E}/opc/{{opc_revision_id}}/reject"
    assert (
        ok(
            call(
                t.c["owner"], "post", Rj, {"reason": "نیاز به اصلاح"}, ids=i2, **if_match(r2["row_version"])
            ),
            Rj,
        )["status"]
        == "REJECTED"
    )
    wrote("engineering.opc_revision.approve", "engineering.opc_revision.approved")


# ======================================================================================= time (pages 17 / 18)
def _obs(minutes: int, **over: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "observation_kind": "REPETITIVE_UNIT",
        "start_utc": (T0 + dt.timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z"),
        "end_utc": (T0 + dt.timedelta(minutes=minutes, seconds=60)).isoformat().replace("+00:00", "Z"),
        "quantity_input": "2",
        "quantity_good": "2",
        "quantity_scrap": "0",
        "person_active_seconds": ["50", "40"],
        "machine_busy_seconds": "30",
    }
    data.update(over)
    return data


def test_time_study_observations_standards_and_policy_dec011_dec080() -> None:
    t = Team()
    _s, sr = chain()
    r = opc.create_opc_revision(_caller(t.engo), style_revision_id=sr.pk)
    op = opc.add_operation(
        _caller(t.engo),
        r.pk,
        expected_version=r.row_version,
        seq_label="10",
        title_fa="دوخت",
        op_kind="MANUAL",
        max_persons=2,
    )
    S_ = f"{E}/time-studies"
    st_body = {
        "opc_operation_id": str(op.pk),
        "purpose": "مطالعه ساختگی",
        "observation_type": "REPETITIVE_UNIT",
        "observer_ids": [str(t.tso.pk)],
        "resource_config": {"persons": 2, "machine_class_id": None, "tool_refs": []},
    }
    refused(
        call(t.c["tso"], "post", S_, st_body, **idem()), S_, "post", 403, "ACCESS_DENIED"
    )  # observer never manages
    refused(
        call(
            t.c["engo"],
            "post",
            S_,
            {**st_body, "resource_config": {"persons": 2, "operator_name": "x"}},
            **idem(),
        ),
        S_,
        "post",
        400,
        "VALIDATION_FAILED",
    )
    st = ok(call(t.c["engo"], "post", S_, st_body, **idem()), S_, status=201)
    assert (
        st["status"] == "STUDY_PLANNED"
        and st["observer_ids"] == [str(t.tso.pk)]
        and st["resource_config"]["persons"] == 2
    )
    sid = {"time_study_id": st["time_study_id"]}
    Sp = f"{E}/time-studies/{{time_study_id}}"
    st = ok(
        call(
            t.c["engo"],
            "patch",
            Sp,
            {"planned_sample_note": "۲۰ نمونه"},
            ids=sid,
            **if_match(st["row_version"]),
        ),
        Sp,
        "patch",
    )
    Ss = f"{E}/time-studies/{{time_study_id}}/start"
    refused(
        call(t.c["engo"], "post", Ss, {}, ids=sid, **if_match(st["row_version"] - 1)),
        Ss,
        "post",
        412,
        "VERSION_CONFLICT",
    )
    st = ok(call(t.c["engo"], "post", Ss, {}, ids=sid, **if_match(st["row_version"])), Ss)
    assert st["status"] == "COLLECTING"
    # observations: append-only, the HTTP key is the observation key, only an observer of the study records
    Ob = f"{E}/time-studies/{{time_study_id}}/observations"
    key = idem()
    o1 = ok(call(t.c["tso"], "post", Ob, _obs(0), ids=sid, **key), Ob, status=201)
    assert o1["elapsed_seconds"] == "60" and o1["operator_count"] == 2 and o1["observer_id"] == str(t.tso.pk)
    r = call(t.c["tso"], "post", Ob, _obs(0), ids=sid, **key)
    assert ok(r, Ob, status=201) == o1 and r["Idempotent-Replayed"] == "true"
    refused(call(t.c["tso"], "post", Ob, _obs(5), ids=sid, **key), Ob, "post", 422, "IDEMPOTENCY_KEY_REUSED")
    assert TimeObservation.objects.filter(time_study_id=st["time_study_id"]).count() == 1
    other_observer = session_client(holder("time_study_observer"))  # not listed, not the study owner
    refused(
        call(other_observer, "post", Ob, _obs(2), ids=sid, **idem()),
        Ob,
        "post",
        403,
        "ACCESS_DENIED",
        "OBSERVER_NOT_OF_STUDY",
    )
    refused(call(t.c["pm"], "post", Ob, _obs(2), ids=sid, **idem()), Ob, "post", 403, "ACCESS_DENIED")
    bad = _obs(3, end_utc=_obs(3)["start_utc"])
    refused(
        call(t.c["tso"], "post", Ob, bad, ids=sid, **idem()),
        Ob,
        "post",
        400,
        "VALIDATION_FAILED",
        "OBSERVATION_INVALID_INTERVAL",
    )
    refused(
        call(t.c["tso"], "post", Ob, {**_obs(4), "operator_name": "x"}, ids=sid, **idem()),
        Ob,
        "post",
        400,
        "VALIDATION_FAILED",
    )
    o2 = ok(
        call(t.c["tso"], "post", Ob, _obs(10, person_active_seconds=["58", "45"]), ids=sid, **idem()),
        Ob,
        status=201,
    )
    o3 = ok(call(t.c["tso"], "post", Ob, _obs(20), ids=sid, **idem()), Ob, status=201)
    page = ok(call(t.c["viewer"], "get", Ob, ids=sid, params={"page_size": 2}), Ob, "get")
    assert len(page["items"]) == 2 and page["page"]["next_cursor"]
    # correction = a numbered row; the raw observation never changes
    Co = f"{E}/time-observations/{{time_observation_id}}/corrections"
    oid = {"time_observation_id": o2["time_observation_id"]}
    corr = ok(
        call(
            t.c["tso"],
            "post",
            Co,
            {"corrected": {"person_active_seconds": ["55", "45"]}, "reason": "خطای ثبت"},
            ids=oid,
            **idem(),
        ),
        Co,
        status=201,
    )
    assert corr["sequence_no"] == 1 and corr["corrected"]["person_active_seconds"] == ["55", "45"]
    assert TimeObservationCorrection.objects.filter(observation_id=o2["time_observation_id"]).count() == 1
    raw = ok(call(t.c["viewer"], "get", Ob, ids=sid), Ob, "get")["items"]
    o2_raw = next(x for x in raw if x["time_observation_id"] == o2["time_observation_id"])
    assert o2_raw["person_active_seconds"] == ["58", "45"] and o2_raw["corrected"] is True
    refused(
        call(
            t.c["tso"],
            "post",
            Co,
            {"corrected": {"observation_kind": "SCRAP"}, "reason": "x y z"},
            ids=oid,
            **idem(),
        ),
        Co,
        "post",
        400,
        "VALIDATION_FAILED",
    )
    # anomaly + exclusion: SoD, the reviewer is neither the observer nor the requester
    An = f"{E}/time-observations/{{time_observation_id}}/anomaly"
    o3id = {"time_observation_id": o3["time_observation_id"]}
    o3 = ok(
        call(
            t.c["tso"],
            "post",
            An,
            {"reason": "قطعی برق", "request_exclusion": True},
            ids=o3id,
            **if_match(o3["row_version"]),
        ),
        An,
    )
    assert o3["anomaly_flag"] is True and o3["exclusion"] == "REQUESTED"
    Ex = f"{E}/time-observations/{{time_observation_id}}/exclusion-decision"
    refused(
        call(
            t.c["tso"],
            "post",
            Ex,
            {"decision": "APPROVED", "reason": "تأیید"},
            ids=o3id,
            **if_match(o3["row_version"]),
        ),
        Ex,
        "post",
        403,
        "ACCESS_DENIED",
    )
    o3 = ok(
        call(
            t.c["pm"],
            "post",
            Ex,
            {"decision": "APPROVED", "reason": "رخداد خارجی"},
            ids=o3id,
            **if_match(o3["row_version"]),
        ),
        Ex,
    )
    assert o3["exclusion"] == "APPROVED"
    # evaluation: separate durations in minutes (TIME-02); DEC-011 signed sheet: the candidate is the basic
    # time (median) and the sampling verdict says why a measured standard is not yet possible (no operator
    # numbers were recorded: 2 valid measurements, 0 operators)
    Ev = f"{E}/time-studies/{{time_study_id}}/evaluation"
    ev = ok(call(t.c["pm"], "post", Ev, {}, ids=sid), Ev)
    assert ev["valid_count"] == 2 and ev["excluded_count"] == 1 and ev["observation_count"] == 3
    assert set(ev["candidate"]) == set(ev["statistics"])
    assert ev["candidate"]["person_min_per_unit"] == ev["statistics"]["person_min_per_unit"]["median"]
    assert ev["sampling_rule_met"] is False and ev["distinct_operators"] == 0
    assert {"duration": "person_min_per_unit", "measurements": 2, "operators": 0} in ev["sampling_shortfall"]
    assert set(ev["statistics"]) == {
        "person_min_per_unit",
        "machine_min_per_unit",
        "setup_person_min_per_batch",
        "setup_machine_min_per_batch",
        "wait_calendar_min",
    }
    Sc = f"{E}/time-studies/{{time_study_id}}/close"
    st = ok(call(t.c["engo"], "get", Sp, ids=sid), Sp, "get")
    st = ok(call(t.c["engo"], "post", Sc, {}, ids=sid, **if_match(st["row_version"])), Sc)
    assert st["status"] == "CLOSED" and st["observation_count"] == 3
    # standards: the allowance class is required; a MEASURED draft needs 3 measurements of 3 operators, an
    # estimate «تخمین» may be stored (DEC-011 items 1, 4, 7)
    TS = f"{E}/time-standards"
    draft = {"time_study_id": st["time_study_id"], "method_key": "SYN-METHOD", "change_reason": "پیش‌نویس"}
    refused(call(t.c["engo"], "post", TS, draft, **idem()), TS, "post", 400, "VALIDATION_FAILED")
    refused(
        call(t.c["engo"], "post", TS, {**draft, "allowance_class": "SEATED"}, **idem()),
        TS,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "SAMPLE_RULE_NOT_MET",
    )
    std = ok(
        call(t.c["engo"], "post", TS, {**draft, "allowance_class": "SEATED", "basis": "ESTIMATE"}, **idem()),
        TS,
        status=201,
    )
    assert (
        std["status"] == "DRAFT"
        and std["sample_count"] == 2
        and set(std["durations"]) == set(ev["statistics"])
        and std["basis"] == "ESTIMATE"
        and std["allowance_class"] == "SEATED"
        and std["allowance_fraction"] == "0.05"
        and std["revalidation_cause"] is None
    )
    tid = {"time_standard_id": std["time_standard_id"]}
    Tsb = f"{E}/time-standards/{{time_standard_id}}/submit"
    std = ok(call(t.c["engo"], "post", Tsb, {}, ids=tid, **if_match(std["row_version"])), Tsb)
    Tap = f"{E}/time-standards/{{time_standard_id}}/approve"
    refused(
        call(t.c["enga"], "post", Tap, {}, ids=tid, **if_match(std["row_version"] + 5)),
        Tap,
        "post",
        412,
        "VERSION_CONFLICT",
    )
    refused(  # the signed sheet is open, but the approval names no approved policy
        call(t.c["enga"], "post", Tap, {}, ids=tid, **if_match(std["row_version"])),
        Tap,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "TIME_POLICY_NOT_APPROVED",
    )
    # time policy = the signed sheet as data: a rating or any other value is refused at creation
    P = f"{E}/time-policies"
    sheet = {**sheet_policy_fields(), "change_reason": "برگه روش امضاشده"}
    refused(
        call(t.c["engo"], "post", P, {**sheet, "rating_method": "WESTINGHOUSE"}, **idem()),
        P,
        "post",
        400,
        "VALIDATION_FAILED",
        "RATING_NOT_ALLOWED",
    )
    refused(
        call(
            t.c["engo"],
            "post",
            P,
            {**sheet, "allowance_rows": [{"condition": "خستگی", "fraction": "0.05"}]},
            **idem(),
        ),
        P,
        "post",
        409,
        "RULE_NOT_APPROVED",
        "TIME_METHOD_NOT_APPROVED",
    )
    TimePolicy.objects.filter(status="APPROVED").update(status="SUPERSEDED")  # TEST-ONLY: a fresh sheet
    pol = ok(call(t.c["engo"], "post", P, sheet, **idem()), P, status=201)
    assert pol["status"] == "DRAFT" and pol["rating_method"] == "UNRATED"
    pid = {"time_policy_id": pol["time_policy_id"]}
    Ps = f"{E}/time-policies/{{time_policy_id}}/submit"
    pol = ok(call(t.c["engo"], "post", Ps, {}, ids=pid, **if_match(pol["row_version"])), Ps)
    assert pol["status"] == "SUBMITTED"
    Pa = f"{E}/time-policies/{{time_policy_id}}/approve"
    refused(
        call(t.c["tso"], "post", Pa, {}, ids=pid, **if_match(pol["row_version"])),
        Pa,
        "post",
        403,
        "ACCESS_DENIED",
    )
    pol = ok(call(t.c["enga2"], "post", Pa, {}, ids=pid, **if_match(pol["row_version"])), Pa)
    assert pol["status"] == "APPROVED"
    std = ok(
        call(
            t.c["enga"],
            "post",
            Tap,
            {"policy_revision_id": pol["time_policy_id"]},
            ids=tid,
            **if_match(std["row_version"]),
        ),
        Tap,
    )
    assert std["status"] == "APPROVED" and std["policy_revision_id"] == pol["time_policy_id"]
    # TIME-01 / TC01: no PUBLISHED standard -> NO_APPROVED_STANDARD, never 0
    Rs = f"{E}/time-standard-resolution"
    res = ok(
        call(t.c["po"], "get", Rs, params={"style_revision_id": str(sr.pk), "opc_operation_id": str(op.pk)}),
        Rs,
        "get",
    )
    assert (
        res["result"] == "NO_APPROVED_STANDARD"
        and res["durations"] is None
        and res["time_standard_id"] is None
        and res["basis"] is None
    )
    refused(
        call(t.c["po"], "get", Rs, params={"style_revision_id": str(sr.pk)}),
        Rs,
        "get",
        400,
        "VALIDATION_FAILED",
    )
    # publication: planning (matrix v6.3), never the approver nor the production manager (DEC-011 item 5)
    rid = op.opc_revision_id
    o = opc.submit_opc_revision(
        _caller(t.engo), rid, expected_version=OpcRevision.objects.get(pk=rid).row_version
    )
    opc.decide_opc_revision(_caller(t.enga2), o.pk, approve=True, expected_version=o.row_version)
    Tpb = f"{E}/time-standards/{{time_standard_id}}/publish"
    for name in ("enga", "pm"):
        refused(
            call(t.c[name], "post", Tpb, {}, ids=tid, **if_match(std["row_version"])),
            Tpb,
            "post",
            403,
            "ACCESS_DENIED",
        )
    std = ok(call(t.c["plm"], "post", Tpb, {}, ids=tid, **if_match(std["row_version"])), Tpb)
    assert std["status"] == "PUBLISHED" and std["published_by"] == str(t.plm.pk)
    res = ok(
        call(t.c["po"], "get", Rs, params={"style_revision_id": str(sr.pk), "opc_operation_id": str(op.pk)}),
        Rs,
        "get",
    )
    assert res["result"] == "MATCHED" and res["basis"] == "ESTIMATE"  # labelled «تخمین», never FIRM
    Tg = f"{E}/time-standards/{{time_standard_id}}"
    assert ok(call(t.c["tso"], "get", Tg, ids=tid), Tg, "get")["status"] == "PUBLISHED"
    assert ok(call(t.c["plm"], "get", TS, params={"style_revision_id": str(sr.pk)}), TS, "get")["items"]
    # re-study (DEC-011 item 8): a cause is required; material alone is refused
    Trv = f"{E}/time-standards/{{time_standard_id}}/revalidation"
    refused(
        call(t.c["enga"], "post", Trv, {"reason": "تغییر روش"}, ids=tid, **if_match(std["row_version"])),
        Trv,
        "post",
        400,
        "VALIDATION_FAILED",
    )
    refused(
        call(
            t.c["enga"],
            "post",
            Trv,
            {"reason": "چرم دیگر", "cause": "MATERIAL"},
            ids=tid,
            **if_match(std["row_version"]),
        ),
        Trv,
        "post",
        400,
        "VALIDATION_FAILED",
        "MATERIAL_CHANGE_NEEDS_NO_RESTUDY",
    )
    std = ok(
        call(
            t.c["enga"],
            "post",
            Trv,
            {"reason": "روش دوخت عوض شد", "cause": "METHOD"},
            ids=tid,
            **if_match(std["row_version"]),
        ),
        Trv,
    )
    assert std["revalidation_required"] is True and std["revalidation_cause"] == "METHOD"
    assert ok(call(t.c["viewer"], "get", P), P, "get")["items"][0]["time_policy_id"] == pol["time_policy_id"]
    assert ok(call(t.c["tso"], "get", S_, params={"status": "CLOSED"}), S_, "get")["items"]
    # cancel a second study (reason required)
    st2 = ok(call(t.c["engo"], "post", S_, st_body, **idem()), S_, status=201)
    Sx = f"{E}/time-studies/{{time_study_id}}/cancel"
    i2 = {"time_study_id": st2["time_study_id"]}
    refused(
        call(t.c["engo"], "post", Sx, {}, ids=i2, **if_match(st2["row_version"])),
        Sx,
        "post",
        400,
        "VALIDATION_FAILED",
    )
    assert (
        ok(
            call(t.c["engo"], "post", Sx, {"reason": "لغو ساختگی"}, ids=i2, **if_match(st2["row_version"])),
            Sx,
        )["status"]
        == "CANCELLED"
    )
    wrote("engineering.time_observation.record", "engineering.time_observation.recorded")


# ======================================================================================= release + sheet
def _released_inputs(t: Team, sr: Any) -> TechnicalPackage:
    """APPROVED package (maker engo, approver enga2) + APPROVED BOM + APPROVED OPC of ``sr`` (engine)."""
    engo, enga, enga2 = _caller(t.engo), _caller(t.enga), _caller(t.enga2)
    art = f3.dxf_artifact(t.engo, purpose="PATTERN", style_revision=sr)
    DxfArtifact.objects.filter(pk=art.pk).update(
        status="CURRENT_APPROVED", approved_by=t.enga2, approved_at=Now()
    )
    _d, drev = f3.approved_die(t.engo, t.enga2)
    pkg = packages.create_package(engo, style_revision_id=sr.pk)
    for kind, ref in (("PATTERN_DXF", art.pk), ("DIE_REVISION", drev.pk)):
        pkg = TechnicalPackage.objects.get(pk=pkg.pk)
        packages.add_package_item(engo, pkg.pk, item_kind=kind, ref_id=ref, expected_version=pkg.row_version)
    pkg = packages.submit_package(
        engo, pkg.pk, expected_version=TechnicalPackage.objects.get(pk=pkg.pk).row_version
    )
    pkg = packages.decide_package(enga2, pkg.pk, approve=True, expected_version=pkg.row_version)
    area = f.uom("AREA")
    m = f.material(area)
    b = bom.create_bom_revision(engo, style_revision_id=sr.pk)
    root = BomNode.objects.get(bom_revision=b, parent_node__isnull=True).pk
    b = BomRevision.objects.get(pk=b.pk)
    part = bom.add_node(
        engo,
        b.pk,
        expected_version=b.row_version,
        parent_node_id=root,
        node_kind="PART",
        name_fa="قطعه",
        qty_per_parent="1",
        qty_uom=area.code,
        cut_qty_per_unit=2,
    )
    b = BomRevision.objects.get(pk=b.pk)
    bom.add_line(
        engo,
        b.pk,
        expected_version=b.row_version,
        node_id=part.pk,
        role_code="EXTRA_LEATHER",
        material_code=m.code,
        material_text=m.canonical_name_fa,
        net_qty="0.5",
        qty_uom=area.code,
        waste_source="LINE",
        waste_rate="0.1",
        waste_reason="مقدار مهندس",
    )
    b = BomRevision.objects.get(pk=b.pk)
    b = bom.submit_bom_revision(engo, b.pk, expected_version=b.row_version)
    bom.decide_bom_revision(enga, b.pk, approve=True, expected_version=b.row_version)
    o = opc.create_opc_revision(engo, style_revision_id=sr.pk)
    opc.add_operation(
        engo,
        o.pk,
        expected_version=o.row_version,
        seq_label="10",
        title_fa="برش",
        op_kind="MANUAL",
        max_persons=1,
    )
    o = opc.submit_opc_revision(engo, o.pk, expected_version=OpcRevision.objects.get(pk=o.pk).row_version)
    opc.decide_opc_revision(enga, o.pk, approve=True, expected_version=o.row_version)
    return TechnicalPackage.objects.get(pk=pkg.pk)


def test_release_through_the_0304_endpoint_and_production_sheet_dec075_dec079() -> None:
    t = Team()
    order = confirmed_order(who("commercial_officer"), who("planning_officer"))
    serial = Serial.objects.filter(customer_id=order.customer_id).order_by("serial_value").first()
    assert serial is not None
    sr = serial.style_revision
    Pv = f"{E}/production-sheets/preview"
    L = f"{E}/production-sheets"
    pv = ok(call(t.c["po"], "post", Pv, {"serial_id": str(serial.pk), "form_code": "PRD-SYN"}), Pv)
    assert (
        pv["issuable"] is False
        and pv["header"] is None
        and pv["warnings"][0]["code"] == "PACKAGE_NOT_RELEASED"
    )
    refused(
        call(t.c["po"], "post", Pv, {"serial_id": str(uuid.uuid4()), "form_code": "PRD-SYN"}),
        Pv,
        "post",
        404,
        "NOT_FOUND",
    )
    refused(
        call(t.c["po"], "post", L, {"serial_id": str(serial.pk), "form_code": "PRD-SYN"}, **idem()),
        L,
        "post",
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "PACKAGE_NOT_RELEASED",
    )
    pkg = _released_inputs(t, sr)
    Rl = f"{E}/technical-packages/{{technical_package_id}}/release"
    pid = {"technical_package_id": pkg.pk}
    refused(
        call(t.c["owner"], "post", Rl, {}, ids=pid, **if_match(pkg.row_version)),
        Rl,
        "post",
        403,
        "ACCESS_DENIED",
    )
    refused(
        call(t.c["enga"], "post", Rl, {}, ids=pid, **if_match(pkg.row_version + 1)),
        Rl,
        "post",
        412,
        "VERSION_CONFLICT",
    )
    rel = ok(call(t.c["enga"], "post", Rl, {}, ids=pid, **if_match(pkg.row_version)), Rl)
    assert rel["status"] == "RELEASED" and rel["released_by"] == str(t.enga.pk)
    assert rel["release_lock"]["locked"] is False and rel["release_lock"]["decision_id"] == "DEC-075"
    wrote("engineering.package.release", "engineering.package.released")
    pv = ok(call(t.c["viewer"], "post", Pv, {"serial_id": str(serial.pk), "form_code": "PRD-SYN"}), Pv)
    assert (
        pv["issuable"] is True
        and pv["warnings"] == []
        and pv["header"]["serial_number"] == serial.serial_number
    )
    refused(
        call(t.c["engo"], "post", L, {"serial_id": str(serial.pk), "form_code": "PRD-SYN"}, **idem()),
        L,
        "post",
        403,
        "ACCESS_DENIED",
    )
    refused(
        call(t.c["po"], "post", L, {"serial_id": str(serial.pk)}, **idem()),
        L,
        "post",
        400,
        "VALIDATION_FAILED",
    )
    sh = ok(
        call(t.c["po"], "post", L, {"serial_id": str(serial.pk), "form_code": "PRD-SYN"}, **idem()),
        L,
        status=201,
    )
    assert (
        sh["sheet_revision"] == 1
        and sh["content_verified"] is True
        and sh["content_sha256"] == pv["content_sha256"]
    )
    assert sh["header"]["package_no"] == rel["package_no"] and sh["material_rows"] and sh["cut_rows"]
    same = ok(
        call(t.c["po"], "post", L, {"serial_id": str(serial.pk), "form_code": "PRD-SYN"}, **idem()),
        L,
        status=200,
    )
    assert same["production_sheet_id"] == sh["production_sheet_id"]
    nxt = ok(
        call(t.c["po"], "post", L, {"serial_id": str(serial.pk), "form_code": "PRD-SYN-2"}, **idem()),
        L,
        status=201,
    )
    assert nxt["sheet_revision"] == 2
    sid = {"production_sheet_id": sh["production_sheet_id"]}
    G = f"{E}/production-sheets/{{production_sheet_id}}"
    assert ok(call(t.c["pm"], "get", G, ids=sid), G, "get")["status"] == "SUPERSEDED"
    Cl = f"{E}/production-sheets/{{production_sheet_id}}/cut-list"
    cut = ok(call(t.c["viewer"], "get", Cl, ids=sid), Cl, "get")
    assert cut["cut_rows"][0]["cut_qty_per_unit"] == 2
    Pd = f"{E}/production-sheets/{{production_sheet_id}}/pdf"
    refused(call(t.c["viewer"], "get", Pd, ids=sid), Pd, "get", 404, "NOT_FOUND")
    refused(call(t.c["employee"], "get", G, ids=sid), G, "get", 403, "ACCESS_DENIED")
    lst = ok(
        call(t.c["viewer"], "get", L, params={"serial_id": str(serial.pk), "status": "ISSUED"}), L, "get"
    )
    assert [x["production_sheet_id"] for x in lst["items"]] == [nxt["production_sheet_id"]]
    wrote("engineering.production_sheet.issue", "engineering.production_sheet.issued")


# ======================================================================================= cross-cutting
def test_request_id_and_validation_shape_on_phase04_endpoints() -> None:
    t = Team()
    L = f"{E}/boms"
    rid = str(uuid.uuid4())
    r = call(t.c["viewer"], "get", L, HTTP_X_REQUEST_ID=rid)
    assert r["X-Request-ID"] == rid and ok(r, L, "get")["items"] == []
    r = call(t.c["engo"], "post", L, {"origin": "STONE", "x": 1}, **idem(HTTP_X_REQUEST_ID=rid))
    refused(r, L, "post", 400, "VALIDATION_FAILED")
    assert body(r)["request_id"] == rid
    assert {e["code"] for e in body(r)["errors"]} >= {"UNKNOWN_FIELD", "REQUIRED"}
    assert r.status_code == 400


@override_settings(
    ALEEKHAN_THROTTLE_RATES={
        "anon": "1000/min",
        "principal": "3/min",
        "health": "1000/min",
        "login_ip": "1000/min",
        "login_user": "1000/min",
    }
)
def test_rate_limit_per_principal_on_phase04_endpoints() -> None:
    t = Team()
    L = f"{M}/uoms"
    for _ in range(3):
        assert call(t.c["viewer"], "get", L).status_code == 200
    r = call(t.c["viewer"], "get", L)
    refused(r, L, "get", 429, "RATE_LIMITED")
    assert int(r["Retry-After"]) >= 1
    assert call(t.c["pm"], "get", L).status_code == 200  # another principal, its own bucket


def test_record_scope_outside_global_is_404_and_empty_lists() -> None:
    """BOLA: PHASE_04 grants are GLOBAL; an ORG_UNIT-scoped holder sees nothing (404 / empty), never 403."""
    from platform_core.devtools.phase01_factories import org_unit

    t = Team()
    _s, sr = chain()
    b = bom.create_bom_revision(_caller(t.engo), style_revision_id=sr.pk)
    scoped = person()
    give_role(scoped, "engineering_officer", scope_kind="ORG_UNIT", scope_unit=org_unit())
    c = session_client(scoped)
    G = f"{E}/boms/{{bom_revision_id}}"
    refused(call(c, "get", G, ids={"bom_revision_id": b.pk}), G, "get", 404, "NOT_FOUND")
    L = f"{E}/boms"
    assert ok(call(c, "get", L), L, "get")["items"] == []
    assert ok(call(t.c["viewer"], "get", L), L, "get")["items"]
