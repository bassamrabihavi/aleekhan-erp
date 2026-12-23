"""07.4 over HTTP: work orders, batches, line splits and bundles (synthetic data, test doubles)."""

from __future__ import annotations

import uuid
from dataclasses import replace
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from platform_core.production import figures as fig
from platform_core.production import models as m
from platform_core.production.refusals import R7
from platform_core.production.route import OpFacts, RouteFacts
from platform_core.production.status import short_qty

from .phase07_api import WHY, Hall
from .phase07_floor import Doubles, doubles
from .test_phase07_floor_services import CHAIN
from .test_phase07_guards import LINE, ROOT

__all__ = ["doubles"]
pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
ORDERS = "/production/work-orders"
REASON = {"reason": WHY}


def pairs(check: dict[str, Any]) -> list[dict[str, str]]:
    names = ("first_operation_id", "second_operation_id")
    return [{k: q[k] for k in names} for q in check["separate_pairs_to_confirm"]]


def test_a_work_order_from_draft_to_hold(doubles: Doubles) -> None:
    h = Hall(replace(LINE, ops=tuple(replace(o, node=None) for o in LINE.ops)))  # the units are derived
    new = {"serial_id": str(h.p.serial.pk), "note": "ساختگی"}
    o = h.pm.whole(ORDERS, new)
    assert (o["status"], o["quantity"], o["batched_qty"], o["warnings"]) == ("DRAFT", 6, 0, [])
    assert o["opc_revision_id"] is None and o["technical_package_id"] is None
    h.pm.refused(R7.WORK_ORDER_EXISTS, ORDERS, new)
    path = f"{ORDERS}/{o['work_order_id']}"

    check = h.pm.get(f"{path}/route-check")
    assert check["refusal"] is None and check["all_choices_tried"] is True
    assert check["technical_package_id"] == str(h.p.package.pk)
    warned = {w["code"]: set(w["operation_ids"]) for w in check["warnings"]}
    assert warned["COUNTED_AS_ONE_UNIT"] == {str(h.p.ops[x].pk) for x in ("paint", "stamp")}
    assert {u["operation_id"] for u in check["derived_units"]} >= warned["COUNTED_AS_ONE_UNIT"]
    extra = [{"first_operation_id": str(uuid.uuid4()), "second_operation_id": str(uuid.uuid4())}]
    h.pm.refused(
        R7.SEPARATE_PIECES_NOT_CONFIRMED, f"{path}/release", {"confirmed_separate_pairs": extra}, v=o
    )
    o = h.pm.whole(f"{path}/release", {"confirmed_separate_pairs": pairs(check)}, v=o)
    assert (o["status"], o["warnings"]) == ("RELEASED", ["PLAN_NOT_COMMITTED", *warned])
    assert h.pm.get(path) == o and h.pm.last["ETag"] == f'"{o["row_version"]}"'
    assert h.pm.get(f"{path}/route-check") == check

    h.pm.refused(R7.STATE_NOT_ALLOWED, f"{path}/resume", REASON, v=o)
    o = h.pm.whole(f"{path}/hold", REASON, v=o)
    assert o["status"] == "ON_HOLD"
    o = h.pm.whole(f"{path}/resume", REASON, v=o)
    h.pm.refused(R7.STATE_NOT_ALLOWED, f"{path}/close", REASON, v=o)
    assert h.pm.get(path)["status"] == "RELEASED"

    # the supervisor sees the order when it has work on his line, and he may not release
    h.sup.get(path, 404)
    assert h.sup.get(ORDERS)["items"] == []
    h.sup.do(f"{path}/hold", REASON, v=o, status=403)
    h.pm.do(f"{path}/batches", {"planned_qty": 2, "line_id": str(h.line.pk)})
    assert h.sup.get(path)["batched_qty"] == 2
    h.other.get(path, 404)
    assert h.other.get(ORDERS)["items"] == []
    assert [x["work_order_id"] for x in h.pm.get(ORDERS, status="RELEASED")["items"]] == [o["work_order_id"]]
    assert h.pm.get(ORDERS, serial_id=str(uuid.uuid4()))["items"] == []
    assert h.pm.send("get", ORDERS, {"status": "NO"}).status_code == 400


def test_the_route_check_names_pairs_and_answers_a_refused_route(doubles: Doubles) -> None:
    two_starts = RouteFacts(
        (
            OpFacts("body", node="root"),
            OpFacts("strap", node="root"),
            OpFacts("gate", "QC", node="root", gate=True),
        ),
        (("body", "gate"), ("strap", "gate")),
        (ROOT,),
    )
    h = Hall(two_starts)
    o = h.pm.do(ORDERS, {"serial_id": str(h.p.serial.pk)})
    check = h.pm.get(f"{ORDERS}/{o['work_order_id']}/route-check")
    assert check["refusal"]["reason"] == "OPERATION_UNIT_UNCLEAR"
    assert set(check["refusal"]["operation_ids"]) == {str(h.p.ops[x].pk) for x in ("body", "strap")}
    assert h.pm.get(f"{ORDERS}/{o['work_order_id']}") == o


def test_batches_split_merge_lines_and_route(doubles: Doubles) -> None:
    h = Hall(LINE).running()
    make = f"{h.order}/batches"
    b = h.sup.whole(make, {"planned_qty": 4, "line_id": str(h.line.pk)}, other=h.other)
    path = f"/production/batches/{b['work_batch_id']}"
    assert (b["planned_qty"], b["status"], b["line_ids"]) == (4, "MATERIAL_READY", [str(h.line.pk)])
    assert (b["attainable_qty"], b["finished_qty"], b["receivable_qty"], b["open_wip"]) == (4, 0, 0, False)
    h.sup.refused(R7.BATCH_QTY_EXCEEDS_ORDER, make, {"planned_qty": 3, "line_id": str(h.line.pk)})
    skip = {"opc_operation_id": str(h.p.ops["polish"].pk), "decision": "SKIP", "reason": WHY}
    c = h.sup.do(make, {"planned_qty": 2, "line_id": str(h.line.pk), "route_decisions": [skip]})
    ops = {
        o["title_fa"]: o for o in h.sup.get(f"/production/batches/{c['work_batch_id']}/operations")["items"]
    }
    assert [o["state"] for o in ops.values()].count("SKIPPED") == 1

    rows = h.sup.get(f"{path}/operations")["items"]
    by_id = {o["batch_operation_id"]: o for o in rows}
    cut, paint, stamp = (by_id[str(h.p.op(x).pk)] for x in ("cut", "paint", "stamp"))
    assert cut["input_limit_qty"] == cut["wip_ready_qty"] == 4 and cut["start_blockers"] == []
    assert paint["start_blockers"] == ["OUTPUT_EXCEEDS_INPUT"]
    assert paint["parallel_operation_ids"] == [stamp["batch_operation_id"]]
    assert all(o["standard_state"] == "NOT_DECIDED" for o in rows)

    wrong = f"/production/batch-operations/{cut['batch_operation_id']}/route-decision"
    h.sup.refused(R7.OPERATION_NOT_OPTIONAL, wrong, {"decision": "SKIP", "reason": WHY}, v=cut)
    polish = by_id[str(h.p.op("polish").pk)]
    decide = f"/production/batch-operations/{polish['batch_operation_id']}/route-decision"
    out = h.sup.whole(decide, {"decision": "SKIP", "reason": WHY}, v=polish, other=h.other)
    assert out["state"] == "SKIPPED"

    # a second line needs the approval of another person
    b = h.sup.get(path)
    move = {"line_id": str(h.other_line.pk), "batch_operation_ids": [str(h.p.op("paint").pk)]}
    h.sup.do(f"{path}/assign-line", move, v=b, status=404)  # not his line
    h.other.do(f"{path}/assign-line", move, v=b, status=404)
    h.pm.refused(R7.PARALLEL_LINE_NEEDS_SPLIT_APPROVAL, f"{path}/assign-line", move, v=b)

    new = h.sup.whole(
        f"{path}/split", {"qty": 1, "completed_operation_ids": [], "reason": WHY}, v=b, other=h.other
    )
    assert new["planned_qty"] == 1 and h.sup.get(path)["planned_qty"] == 3
    b = h.sup.get(path)
    whole = {"qty": 3, "completed_operation_ids": [], "reason": WHY}
    h.sup.refused(R7.SPLIT_TAKES_WHOLE_BATCH, f"{path}/split", whole, v=b)
    merge = {"other_batch_ids": [new["work_batch_id"]], "reason": WHY}
    b = h.sup.whole(f"{path}/merge", merge, v=b, other=h.other)
    assert b["planned_qty"] == 4
    h.sup.refused(R7.STATE_NOT_ALLOWED, f"{path}/merge", merge, v=b)
    links = h.sup.get(f"{h.order}/genealogy")
    assert [x["kind"] for x in links["links"]] == ["SPLIT", "MERGE"]
    assert links["complete"] is False and links["materials"] == [] and len(links["batch_ids"]) == 3
    h.other.get(f"{h.order}/genealogy", 404)

    def found(**query: Any) -> set[str]:
        return {x["work_batch_id"] for x in h.pm.get("/production/batches", **query)["items"]}

    assert found(status="MERGED") == {new["work_batch_id"]}
    assert found(line_id=str(h.line.pk)) == set(links["batch_ids"])
    assert found(line_id=str(h.other_line.pk)) == found(batch_kind="RETURNED_GOODS") == set()
    assert found(work_order_id=str(h.p.order.pk)) == set(links["batch_ids"])
    assert h.other.get("/production/batches")["items"] == []


def test_one_order_on_two_lines(doubles: Doubles) -> None:
    h = Hall(CHAIN).running(6)
    planner = h.person("planning_manager")
    ask: dict[str, Any] = {
        "source_batch_id": None,
        "opc_operation_ids": [str(h.p.ops["cut"].pk)],
        "shares": [{"line_id": str(h.line.pk), "qty": 4}, {"line_id": str(h.other_line.pk), "qty": 2}],
        "reason": WHY,
    }
    path = f"{h.order}/line-split-requests"
    r = h.sup.whole(path, ask, other=h.other)
    at = f"/production/line-split-requests/{r['line_split_request_id']}"
    assert (r["status"], len(r["shares"])) == ("REQUESTED", 2)
    many = {**ask, "shares": [{**ask["shares"][0], "qty": 9}, ask["shares"][1]]}
    h.sup.refused(R7.BATCH_QTY_EXCEEDS_ORDER, path, many)
    h.sup.do(f"{at}/approve", REASON, v=r, status=403)
    r = planner.whole(f"{at}/approve", REASON, v=r)
    assert (r["status"], r["decision_reason"]) == ("APPROVED", WHY)
    planner.refused(R7.STATE_NOT_ALLOWED, f"{at}/reject", REASON, v=r)

    b = h.pm.get(h.batch())
    part = h.pm.do(
        f"{h.batch()}/split",
        {
            "qty": 2,
            "completed_operation_ids": [],
            "reason": WHY,
            "line_split_request_id": r["line_split_request_id"],
        },
        v=b,
    )
    new = m.WorkBatch.objects.get(pk=part["work_batch_id"])
    there = {"line_id": str(h.other_line.pk), "batch_operation_ids": [str(h.p.op("cut", new).pk)]}
    part = h.pm.whole(f"/production/batches/{new.pk}/assign-line", there, v=part)
    assert set(part["line_ids"]) == {str(h.line.pk), str(h.other_line.pk)}
    assert h.other.get("/production/batches")["items"][0]["work_batch_id"] == str(new.pk)

    second = h.sup.do(path, ask)
    at = f"/production/line-split-requests/{second['line_split_request_id']}"
    assert h.sup.whole(f"{at}/withdraw", REASON, v=second)["status"] == "WITHDRAWN"
    third = h.sup.do(path, ask)
    at = f"/production/line-split-requests/{third['line_split_request_id']}"
    assert planner.whole(f"{at}/reject", REASON, v=third)["status"] == "REJECTED"
    lists = "/production/line-split-requests"
    assert len(h.pm.get(lists)["items"]) == 3
    assert len(h.pm.get(lists, status="APPROVED", work_order_id=str(h.p.order.pk))["items"]) == 1


def test_bundles_hold_no_more_than_the_batch(doubles: Doubles) -> None:
    h = Hall(CHAIN).running(6)
    path = f"{h.batch()}/bundles"
    one = h.sup.whole(path, {"qty": 4}, other=h.other)
    assert (one["status"], one["qty"], one["label_revision"]) == ("ACTIVE", 4, 0)
    h.sup.refused(R7.STATE_NOT_ALLOWED, path, {"qty": 3})
    h.sup.do(path, {"qty": 2})
    void = f"/production/bundles/{one['bundle_id']}/void"
    out = h.sup.whole(void, REASON, v=one, other=h.other)
    assert out["status"] == "VOID"
    h.sup.refused(R7.STATE_NOT_ALLOWED, void, REASON, v=out)
    h.sup.do(path, {"qty": 4})
    assert [x["qty"] for x in h.sup.get(path)["items"]] == [4, 2, 4]
    h.other.get(path, 404)
    # the bundle names an output, the ledger holds the quantity
    a = h.start("cut")
    bundle = h.sup.get(path)["items"][0]["bundle_id"]
    r = h.op.do(f"/production/activities/{a['activity_id']}/outputs", {"good_qty": 2, "bundle_id": bundle})
    assert r["entries"][0]["bundle_id"] == bundle
    b = h.sup.get(h.batch())
    many = {"qty": 1, "completed_operation_ids": [], "reason": WHY}
    h.sup.do(f"{h.batch()}/split", many, v=b)


def test_progress_and_figures_are_those_of_the_engine(doubles: Doubles) -> None:
    h = Hall(LINE).running(4)
    a = h.start("cut")
    h.make(a, 3)
    path = f"/production/activities/{a['activity_id']}/scraps"
    h.op.do(path, {"qty": 1, "reason_code_id": str(h.p.reasons["SCRAP"].pk)})
    h.make(h.start("paint"), 2)
    got, book = h.sup.get(f"{h.order}/progress"), h.p.book
    assert got["short_qty"] == short_qty(book) == 3 and got["attainable_qty"] == 3  # 2 have no batch yet
    ops = {o["opc_operation_id"]: o for o in got["operations"]}
    b = book.batches[0]
    for name in ("cut", "paint", "stamp", "close", "gate", "pack"):
        o = h.p.ops[name].pk
        row = ops[str(o)]
        assert row["required_qty"] == 6
        assert row["out_qty"] == b.out(o)
        assert row["wip_ready_qty"] == b.input_limit(o) - b.intake(o)
    assert ops[str(h.p.ops["cut"].pk)]["scrap_qty"] == 1 and len(ops) == 7
    h.other.get(f"{h.order}/progress", 404)
    batch = h.sup.get(h.batch())
    assert (batch["complete_sets_qty"], batch["open_wip"], batch["attainable_qty"]) == (3, True, b.attainable)


def test_lists_cost_the_same_for_many_rows(doubles: Doubles) -> None:
    h = Hall(LINE, 6).running(1)
    paths = (ORDERS, "/production/batches", f"{h.batch()}/bundles", "/production/cutting-board")

    def cost() -> list[int]:
        out = []
        for path in paths:
            h.sup.get(path)
            with CaptureQueriesContext(
                connection,
            ) as q:
                h.sup.get(path)
            out.append(len(q))
        return out

    h.sup.do(f"{h.batch()}/bundles", {"qty": 1})
    few = cost()
    for _ in range(4):
        h.p.new_batch(1)
    assert len(h.sup.get("/production/batches")["items"]) == 5
    assert cost() == few and max(few) <= 40, few


def test_figures_of_a_page_equal_the_engine(doubles: Doubles) -> None:
    h = Hall(LINE).running(4, 2)
    a = h.start("cut")
    h.make(a, 4)
    h.make(h.start("stamp"), 1)
    b0, b1 = (h.p.batch(i) for i in (0, 1))
    seen, book = fig.operation_figures([b0.pk, b1.pk]), h.p.book
    engine = {b.planned: b for b in book.batches}
    for f in seen.values():
        b = engine[4 if f.work_batch_id == b0.pk else 2]
        o = f.opc_operation_id
        assert (f.limit, f.intake, f.out) == (b.input_limit(o), b.intake(o), b.out(o))
