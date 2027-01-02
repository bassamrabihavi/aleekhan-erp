"""07.2 part B over HTTP: deliveries, the count, use and waste, returns, the use of a batch (DEC-122). The
warehouse works through its own services; every answer is checked against the contract."""

from __future__ import annotations

import uuid
from dataclasses import replace
from typing import Any

import pytest

from platform_core.devtools.engine_fixtures import with_role
from platform_core.models import AuditEvent
from platform_core.production import materials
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
    assert (d["count_status"], d["first_accepted_qty"], d["count_corrections"]) == ("WAITS", None, [])
    assert hall.sup.get(RECEIPTS, count_status="WAITS")["items"] == [d]
    hall.sup.get(RECEIPTS, 400, count_status="NO")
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
    assert (d["count_status"], d["first_accepted_qty"], d["count_corrected_by"]) == ("COUNTED", "11.5", None)
    assert hall.sup.get(RECEIPTS, count_status="WAITS")["items"] == []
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
    assert seen["complete"] is True and not any(x["went_back"] for x in seen["materials"])
    assert {x["material_lot_id"] for x in seen["materials"]} == {str(hall.p.lots[i].pk) for i in (0, 1)}
    assert {x["work_batch_id"] for x in seen["materials"]} == {str(hall.p.batch().pk)}

    hall.p.give_back("3", 1)  # the whole lot goes back: it stays in the list and is no trace
    seen = hall.sup.get(path)
    assert seen["complete"] is False
    assert {x["material_receipt_id"]: x["went_back"] for x in seen["materials"]} == {
        str(a.pk): False, str(b.pk): True}  # fmt: skip


def test_a_wrong_count_over_http(hall: People, monkeypatch: pytest.MonkeyPatch) -> None:
    """REV-2142. Switched off until the employer answers; then option (a)."""
    r = hall.p.issue(0, "12")
    path, want = f"{RECEIPTS}/{r.pk}/count-corrections", {"accepted_qty": "12", **REASON}
    d = hall.sup.do(f"{RECEIPTS}/{r.pk}/accept", hall.count(r, "2", difference_note=WHY), v=hall.one(r))
    for who in (hall.sup, hall.pm):
        who.refused(R7.MATERIAL_RULE_NOT_APPROVED, path, want, v=d)
    hall.other.do(path, want, v=d, status=404)
    monkeypatch.setattr(materials, "RULES", replace(materials.RULES, wrong_count_corrected=True))
    d = hall.one(r)
    assert d["count_corrected_by"] == "PRODUCTION_MANAGER"  # no shift was opened
    hall.sup.refused(R7.REVERSAL_WINDOW_CLOSED, path, want, v=d)
    hall.pm.do(path, {"accepted_qty": "12"}, v=d, status=400)
    d = hall.pm.whole(path, want, v=d, other=hall.other)
    assert (d["state"], d["accepted_qty"], d["first_accepted_qty"]) == ("ACCEPTED", "12", "2")
    (c,) = d["count_corrections"]
    assert (c["qty_before"], c["note_before"], c["qty_after"], c["reason"]) == ("2", WHY, "12", WHY)
    assert c["corrected_by_user_id"] == str(hall.p.pm.user_id)
    hall.sup.do(f"{RECEIPTS}/{r.pk}/consumptions", hall.use("5"))
    hall.pm.refused(R7.CONSUMPTION_EXCEEDS_ACCEPTED, path, {**want, "accepted_qty": "4"}, v=hall.one(r))


def test_an_item_that_is_not_measured_has_no_used_quantity(hall: People) -> None:
    """REV-2146: null, never 0; and what was recorded stays measured after the item left the list."""
    a, b = hall.p.issue(0, "12"), hall.p.issue(1, "3")
    hall.p.accept(a, "12")
    hall.p.accept(b, "3")
    d = hall.one(b)
    assert (d["use_basis"], d["consumed_qty"], d["waste_qty"], d["available_qty"]) == (
        "CALCULATED", None, None, "3")  # fmt: skip
    hall.p.use(a, "1")
    m.MeasuredMaterial.objects.update(status="RETIRED")
    d = hall.one(a)
    assert (d["use_basis"], d["material_group"], d["consumed_qty"]) == ("MEASURED", "LEATHER", "1")


def test_the_production_manager_keeps_the_list_of_measured_items(hall: People) -> None:
    path, item = "/production/measured-materials", hall.p.items[1]
    want = {"material_id": str(item.pk), "material_group": "LINING", **REASON}
    for nobody in (hall.sup, hall.op, hall.other, Person(with_role("warehouse_officer")[1])):
        nobody.do(path, want, status=403)
    hall.op.get(path, 403)
    for bad in ({"material_group": "HARDWARE"}, {"reason": ""}, {"material_id": "x"}):
        hall.pm.do(path, {**want, **bad}, status=400)
    x = hall.pm.whole(path, want)
    assert (x["material_code"], x["material_group"], x["status"]) == (item.code, "LINING", "ACTIVE")
    hall.pm.refused(R7.STATE_NOT_ALLOWED, path, want)
    assert x in hall.sup.get(path, status="ACTIVE")["items"]
    retire = f"{path}/{x['measured_material_id']}/retire"
    hall.sup.do(retire, REASON, v=x, status=403)
    hall.pm.do(f"{path}/{uuid.uuid4()}/retire", REASON, v=x, status=404)
    x = hall.pm.whole(retire, REASON, v=x)
    assert x["status"] == "RETIRED" and hall.sup.get(path, status="RETIRED")["items"] == [x]
    hall.pm.refused(R7.STATE_NOT_ALLOWED, retire, REASON, v=x)
    audit = AuditEvent.objects.filter(action__startswith="production.measured_material.")
    acts = audit.exclude(action__endswith="no_change").order_by("chain_seq").values_list("action", "reason")
    assert list(acts) == [
        ("production.measured_material.name", WHY), ("production.measured_material.retire", WHY)]  # fmt: skip


def test_a_request_is_joined_to_an_earlier_return(hall: People) -> None:
    r = hall.p.issue(0, "12")
    hall.p.accept(r, "12")
    e = hall.p.give_back("3")
    asked = {"qty": "3", "as_remnant": False, **REASON}
    q = hall.sup.do(f"{RECEIPTS}/{r.pk}/return-requests", asked)
    assert q["unanswered_return_entry_id"] == str(e.pk) and hall.one(r)["available_qty"] == "6"
    path = f"{RETURNS}/{q['return_request_id']}/join"
    wrong = {"stock_ledger_entry_id": str(r.stock_ledger_entry_id)}
    hall.sup.refused(R7.INVALID, path, wrong, v=q, status=400)
    hall.pm.do(path, {"stock_ledger_entry_id": str(e.pk)}, v=q, status=403)
    q = hall.sup.whole(path, {"stock_ledger_entry_id": str(e.pk)}, v=q, other=hall.other)
    assert (q["status"], q["posted_entry_id"], q["unanswered_return_entry_id"]) == ("POSTED", str(e.pk), None)
    assert hall.one(r)["available_qty"] == "9"


def test_a_later_delivery_warns_where_work_is_started(hall: People) -> None:
    for i, n in ((0, "12"), (1, "3")):
        hall.p.accept(hall.p.issue(i, n), n)
    order = f"/production/work-orders/{hall.p.order.pk}"
    ops = f"/production/batches/{hall.p.batch().pk}/operations"
    assert "MATERIAL_NOT_COUNTED" not in hall.sup.get(order)["warnings"]
    assert {tuple(o["start_warnings"]) for o in hall.sup.get(ops)["items"]} == {()}
    hall.p.more(0, "0.5")
    assert "MATERIAL_NOT_COUNTED" in hall.sup.get(order)["warnings"]
    cut = next(o for o in hall.sup.get(ops)["items"] if o["batch_operation_id"] == str(hall.p.op("cut").pk))
    assert cut["start_blockers"] == [] and cut["start_warnings"] == ["MATERIAL_NOT_COUNTED"]
    started = hall.op.do(f"/production/batch-operations/{hall.p.op('cut').pk}/activities", {"member_ids": []})
    assert "MATERIAL_NOT_COUNTED" in started["warnings"]


def test_an_unknown_batch_or_operation_is_not_told_apart_from_a_foreign_one(hall: People) -> None:
    r = hall.p.issue(0, "12")
    foreign = {"accepted_qty": "12", "work_batch_ids": [str(uuid.uuid4())]}
    hall.sup.refused(R7.INVALID, f"{RECEIPTS}/{r.pk}/accept", foreign, v=hall.one(r), status=400)
    assert m.ProductionMaterialReceipt.objects.get(pk=r.pk).state == "PENDING"
