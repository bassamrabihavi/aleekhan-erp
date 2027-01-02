"""07.2 part B over HTTP: deliveries, the count, use and waste, returns, the use of a batch (DEC-122). The
warehouse works through its own services; every answer is checked against the contract."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from platform_core.devtools.engine_fixtures import with_role
from platform_core.production import models as m
from platform_core.production.refusals import R7
from platform_core.warehouse.models import StockLedgerEntry

from .phase07_api import WHY, Person
from .phase07_floor import doubles, new_line, supervisor
from .phase07_material import MaterialPlant, floor, waste_reason

__all__ = ["doubles", "floor"]
pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
RECEIPTS, RETURNS = "/production/material-receipts", "/production/material-return-requests"
REASON = {"reason": WHY}


class People:
    def __init__(self, p: MaterialPlant) -> None:
        self.p, self.sup, self.pm, self.op = p, Person(p.sup), Person(p.pm), Person(p.operator)
        self.other = Person(supervisor(new_line()))

    def one(self, r: Any) -> Any:
        rows = self.sup.get(RECEIPTS, serial_id=str(self.p.serial.pk))["items"]
        return next(x for x in rows if x["material_receipt_id"] == str(r.pk))

    def count(self, r: Any, qty: str, **more: Any) -> dict[str, Any]:
        return {"accepted_qty": qty, "work_batch_ids": [str(self.p.batch().pk)], **more}

    def use(self, qty: str, kind: str = "USED", why: Any = None) -> dict[str, Any]:
        operation = str(self.p.op("cut").pk)
        return {"qty": qty, "kind": kind, "batch_operation_id": operation, "reason_code_id": why}


@pytest.fixture
def hall(floor: MaterialPlant) -> People:
    return People(floor)


def test_a_delivery_is_seen_and_counted_once(hall: People) -> None:
    r = hall.p.issue(0, "12")
    d = hall.one(r)
    assert (d["state"], d["issued_qty"], d["accepted_qty"], d["available_qty"]) == (
        "PENDING",
        "12",
        None,
        None,
    )
    assert (d["use_basis"], d["material_group"], d["lot_traceable"]) == ("MEASURED", "LEATHER", True)
    assert (d["material_code"], d["work_batch_ids"]) == (hall.p.items[0].code, [])
    assert hall.other.get(RECEIPTS)["items"] == []  # another line sees nothing and may not count it
    hall.op.get(RECEIPTS, 403)
    path = f"{RECEIPTS}/{r.pk}/accept"
    ledger = StockLedgerEntry.objects.count()
    for bad in ("-1", "1.2345678", 12, "x"):
        hall.sup.do(path, hall.count(r, bad), v=d, status=400)  # type: ignore[arg-type]
    d = hall.sup.whole(path, hall.count(r, "11.5", difference_note=WHY), v=d, other=hall.other)
    assert (d["state"], d["accepted_qty"], d["available_qty"]) == ("DISPUTED", "11.5", "11.5")
    assert d["difference_note"] == WHY and d["accepted_by"] == str(hall.p.sup.user_id)
    hall.sup.refused(R7.ISSUE_ALREADY_ACCEPTED, path, hall.count(r, "12"), v=d)
    assert hall.one(r) == d and StockLedgerEntry.objects.count() == ledger
    found = hall.sup.get(RECEIPTS, state="DISPUTED", work_batch_id=str(hall.p.batch().pk))["items"]
    assert found == [d] and hall.sup.get(RECEIPTS, state="PENDING")["items"] == []
    hall.sup.get(RECEIPTS, 400, state="NO")
    hall.sup.get(RECEIPTS, 400, work_batch_id="a\x00b")


def test_use_waste_and_correction(hall: People) -> None:
    a, b = hall.p.issue(0, "12"), hall.p.issue(1, "3")
    path = f"{RECEIPTS}/{a.pk}/consumptions"
    hall.sup.refused(R7.MATERIAL_NOT_ACCEPTED, path, hall.use("1"))
    for r, n in ((a, "12"), (b, "3")):
        hall.sup.do(f"{RECEIPTS}/{r.pk}/accept", hall.count(r, n), v=hall.one(r))
    hall.sup.refused(R7.MATERIAL_NOT_MEASURED, f"{RECEIPTS}/{b.pk}/consumptions", hall.use("1"))
    hall.sup.refused(R7.REASON_CODE_NOT_ACTIVE, path, hall.use("1", "WASTE"))
    hall.op.do(path, hall.use("1"), status=403)
    d = hall.sup.whole(path, hall.use("4.5"), other=hall.other)
    assert (d["consumed_qty"], d["waste_qty"], d["available_qty"]) == ("4.5", "0", "7.5")
    d = hall.sup.do(path, hall.use("0.5", "WASTE", str(waste_reason().pk)), status=201)
    assert (d["consumed_qty"], d["waste_qty"], d["available_qty"]) == ("5", "0.5", "7")
    hall.sup.refused(R7.CONSUMPTION_EXCEEDS_ACCEPTED, path, hall.use("7.000001"))

    use = f"/production/batches/{hall.p.batch().pk}/material-use"
    hall.other.get(use, 404)
    hall.op.get(use, 403)
    seen = hall.sup.get(use)
    items = {x["material_id"]: x for x in seen["items"]}
    leather, glue = (items[str(x.pk)] for x in hall.p.items)
    assert [leather[k] for k in ("use_basis", "calculated_qty", "used_qty", "waste_qty")] == [
        "MEASURED", "12", "4.5", "0.5"]  # fmt: skip
    assert [glue[k] for k in ("use_basis", "calculated_qty", "used_qty", "waste_qty")] == [
        "CALCULATED", "3", None, None]  # fmt: skip
    wrong = next(e for e in seen["entries"] if e["kind"] == "USED")
    assert wrong["reversed"] is False and wrong["corrected_by"] in ("LINE", "PRODUCTION_MANAGER")
    undo = f"/production/material-consumptions/{wrong['consumption_id']}/reversals"
    hall.other.do(undo, REASON, status=404)
    who = hall.sup if wrong["corrected_by"] == "LINE" else hall.pm
    d = who.whole(undo, REASON)
    assert (d["consumed_qty"], d["waste_qty"], d["available_qty"]) == ("0.5", "0.5", "11.5")
    who.refused(R7.ALREADY_REVERSED, undo, REASON)
    after = hall.sup.get(use)
    assert {e["kind"]: e["reversed"] for e in after["entries"]} == {"USED": True, "WASTE": False}
    assert next(x for x in after["items"] if x["material_id"] == leather["material_id"])["used_qty"] == "0"


def test_a_return_is_asked_for_and_posted_by_the_warehouse(hall: People) -> None:
    r = hall.p.issue(0, "12")
    hall.sup.do(f"{RECEIPTS}/{r.pk}/accept", hall.count(r, "12"), v=hall.one(r))
    path, want = f"{RECEIPTS}/{r.pk}/return-requests", {"qty": "2.5", "as_remnant": False, **REASON}
    q = hall.sup.whole(path, want, other=hall.other)
    assert (q["status"], q["qty"], q["posted_entry_id"], q["reason"]) == ("OPEN", "2.5", None, WHY)
    d = hall.one(r)
    assert (d["return_open_qty"], d["returned_qty"], d["available_qty"]) == ("2.5", "0", "9.5")
    hall.sup.refused(R7.CONSUMPTION_EXCEEDS_ACCEPTED, path, {**want, "qty": "9.6"})
    cancel = f"{RETURNS}/{q['return_request_id']}/cancel"
    q = hall.sup.whole(cancel, REASON, v=q, other=hall.other)
    assert q["status"] == "CANCELLED" and hall.one(r)["available_qty"] == "12"
    hall.sup.refused(R7.STATE_NOT_ALLOWED, cancel, REASON, v=q)

    q = hall.sup.do(path, want)
    warehouse = Person(with_role("warehouse_officer")[1])
    assert warehouse.get(RETURNS, status="OPEN")["items"] == [q]
    warehouse.do(path, want, status=403)  # the warehouse posts; it never asks itself
    entry = hall.p.give_back("2.5")
    (posted,) = warehouse.get(RETURNS, status="POSTED")["items"]
    assert posted["posted_entry_id"] == str(entry.pk) and hall.other.get(RETURNS)["items"] == []
    d = hall.one(r)
    assert (d["return_open_qty"], d["returned_qty"], d["available_qty"]) == ("0", "2.5", "9.5")
    hall.p.give_back("9.5")  # without a request
    d = hall.one(r)
    assert (d["returned_qty"], d["available_qty"], d["overdrawn_qty"]) == ("2.5", "0", "0")


def test_the_genealogy_names_the_lots_and_says_when_it_is_complete(hall: People) -> None:
    path = f"/production/work-orders/{hall.p.order.pk}/genealogy"
    assert hall.sup.get(path)["complete"] is False
    a, b = hall.p.issue(0, "12"), hall.p.issue(1, "3")
    hall.p.accept(a, "12")
    seen = hall.sup.get(path)
    assert seen["complete"] is False and [x["material_receipt_id"] for x in seen["materials"]] == [str(a.pk)]
    hall.p.accept(b, "3")
    seen = hall.sup.get(path)
    assert seen["complete"] is True
    assert {x["material_lot_id"] for x in seen["materials"]} == {str(hall.p.lots[i].pk) for i in (0, 1)}
    assert {x["work_batch_id"] for x in seen["materials"]} == {str(hall.p.batch().pk)}


def test_an_unknown_batch_or_operation_is_not_told_apart_from_a_foreign_one(hall: People) -> None:
    r = hall.p.issue(0, "12")
    foreign = {"accepted_qty": "12", "work_batch_ids": [str(uuid.uuid4())]}
    hall.sup.refused(R7.INVALID, f"{RECEIPTS}/{r.pk}/accept", foreign, v=hall.one(r), status=400)
    assert m.ProductionMaterialReceipt.objects.get(pk=r.pk).state == "PENDING"
