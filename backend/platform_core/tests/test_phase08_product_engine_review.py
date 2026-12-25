"""PHASE_08 / slice 1 (WORK-AHEAD): the findings REV-1330 to REV-1338 of the engine review. Synthetic data."""

from __future__ import annotations

import uuid
from functools import partial
from typing import Any

import pytest
from django.db import connection, transaction

from platform_core.devtools import phase06_factories as f6
from platform_core.devtools import phase08_factories as f8
from platform_core.devtools.phase02_engine import Who
from platform_core.engine.context import db_now
from platform_core.engine.errors import AleekhanError
from platform_core.production import floor, ports
from platform_core.production.refusals import R7
from platform_core.production.start import Hold
from platform_core.quality import product_models as q
from platform_core.quality.models import QualityCapaAction, QualityNcr
from platform_core.quality.refusals import R8
from platform_core.quality.services import (
    blocked,
    capa,
    defects,
    dispositions,
    goods,
    holds,
    inspections,
    ncr,
    records,
    returns,
)

from .phase07_floor import as_owner
from .phase08_product_world import Plant, file_for, receive, unreceive, with_store
from .phase08_world import NOTE, World, refused, world
from .test_phase08_product_engine import Shop
from .test_phase08_product_engine_returns import Record, decide, part, shipped
from .test_phase08_schema import _catalogue as _catalogue  # pytest fixture (autouse)

pytestmark = pytest.mark.django_db


@pytest.fixture
def w() -> World:
    return world()


@pytest.fixture
def plant(w: World) -> Plant:
    return Plant(w)


def find(w: World, i: q.QualityInspection, severity: str = "CRITICAL", **kw: Any) -> str:
    out = w.call(
        inspections.record_defect, w.m, i, defect_id=f8.defect(severity=severity).pk, quantity=1, **kw
    )
    i.refresh_from_db()
    return out.related["inspection_defect_id"]


def submit(w: World, i: q.QualityInspection, qty: int, by: Who | None = None) -> None:
    w.call(inspections.submit_inspection, by or w.m, i, inspected_quantity=qty, note=NOTE)
    i.refresh_from_db()


# ================================================================================ REV-1330 the critical hold
def dirty(plant: Plant, qty: int = 5) -> tuple[Any, q.QualityInspection]:
    sub = plant.g.submission(qty)
    i = plant.start(sub)
    plant.answer(i)
    find(plant.w, i)
    submit(plant.w, i, qty)
    plant.open_case()  # compulsory: DEC-153
    return sub, i


def state(plant: Plant) -> Hold:
    return ports.batch_hold(plant.w.nobody.caller, plant.g.batch.pk)


def test_rev1330_an_empty_inspection_of_the_same_inspector_ends_no_hold(w: World, plant: Plant) -> None:
    sub, i = dirty(plant)
    plant.decide(i, ("SCRAP", "UNDECIDED", 1, None))
    empty = plant.start(sub)
    submit(w, empty, 4)
    assert not q.QualityMeasurement.objects.filter(inspection=empty).exists() and state(plant) == Hold.ON_HOLD
    w.call(inspections.cancel_inspection, w.m, empty, reason=NOTE)
    assert state(plant) == Hold.ON_HOLD
    plant.decide(plant.inspect(sub), ("RELEASED", "UNDECIDED", 4, "A+"))
    assert state(plant) == Hold.CLEAR


def test_rev1330_held_pieces_of_the_finding_keep_the_hold_until_they_are_decided(
    w: World, plant: Plant
) -> None:
    sub, i = dirty(plant)
    plant.decide(i, ("HOLD", "UNDECIDED", 3, None))
    clean = plant.inspect(sub)
    assert state(plant) == Hold.ON_HOLD
    plant.decide(clean, ("RELEASED", "UNDECIDED", 2, "A+"))
    assert goods.open_quantity(sub.pk) == (0, 3) and state(plant) == Hold.ON_HOLD
    plant.decide(plant.inspect(sub), ("RELEASED", "HELD", 2, "A+"))
    assert state(plant) == Hold.ON_HOLD
    plant.decide(plant.inspect(sub), ("SCRAP", "HELD", 1, None))
    assert state(plant) == Hold.CLEAR


def test_rev1330_a_replaced_entry_holds_until_the_manager_decided(w: World, plant: Plant) -> None:
    i = plant.start(plant.g.submission(3))
    plant.answer(i)
    wrong = find(w, i)
    find(w, i, "MINOR", supersedes_inspection_defect_id=wrong)
    assert state(plant) == Hold.ON_HOLD
    refused(lambda: w.call(inspections.cancel_inspection, w.m, i, reason=NOTE), R8.CRITICAL_DEFECT_HOLDS_WORK)
    submit(w, i, 3)
    assert state(plant) == Hold.ON_HOLD
    plant.open_case()
    plant.decide(i, ("RELEASED", "UNDECIDED", 2, "A+"))
    assert state(plant) == Hold.CLEAR


def test_rev1330_who_found_the_defect_ends_the_hold_with_no_other_inspection(w: World, plant: Plant) -> None:
    sub, i = dirty(plant)
    plant.decide(i, ("SCRAP", "UNDECIDED", 1, None))
    other = plant.inspect(sub, by=w.a2)
    line = ("RELEASED", "UNDECIDED", 4, "A+")
    refused(lambda: plant.decide(other, line, by=w.m), R8.APPROVER_IS_MAKER)
    plant.decide(other, line)


# ================================================================================ REV-1331 what was seen
def test_rev1331_a_return_is_decided_only_on_the_inspection_that_was_seen(w: World, plant: Plant) -> None:
    with with_store():
        rec = shipped(plant)
        back = open_return(w, plant, rec)
        i = q.QualityInspection.objects.get(return_reinspection=back)
        seen = {"expected_version": back.row_version, "inspection_version": i.row_version}
        plant.answer(i)
        find(w, i, "MAJOR")
        submit(w, i, 2)
        back.refresh_from_db()
        assert back.row_version == seen["expected_version"]  # the return itself did not change
        rows = [part(plant, "RELEASED", 2, rec)]
        act = partial(w.call, returns.decide_return, w.a, back, parts=rows, note=NOTE)
        refused(partial(act, **seen), code="VERSION_CONFLICT")
        refused(partial(act, inspection_version=None), code="PRECONDITION_REQUIRED")
        act()


def test_rev1331_blocked_goods_are_decided_only_on_the_decisions_that_were_seen(
    w: World, plant: Plant
) -> None:
    with with_store():
        h = plant.hold(shipped(plant))
        old = h.row_version
        act = partial(
            w.call, blocked.decide_blocked, product_hold_id=h.pk, kind="REWORK", quantity=2, reason=NOTE
        )
        act(w.a)
        refused(lambda: act(w.a2, expected_version=old), code="VERSION_CONFLICT")
        refused(lambda: act(w.a2, expected_version=None), code="PRECONDITION_REQUIRED")
        act(w.a2)


def test_rev1331_a_case_is_decided_only_on_the_actions_that_were_seen(w: World) -> None:
    """Every write of an action, and a report that is linked, raises the version of the case."""
    case = f8.ncr()
    for fn, kw in (
        (ncr.contain_ncr, {"containment_note": NOTE, "no_hold_reason": NOTE}),
        (ncr.investigate_ncr, {"root_cause_fa": NOTE}),
    ):
        w.call(fn, w.m, case, **kw)
        case.refresh_from_db()
    proof: dict[str, Any] = {"note": NOTE, "evidence_document_revision_ids": file_for(w.a)}

    def stale(fn: Any, change: Any, /, **kw: Any) -> Any:
        """``fn`` on the version before ``change`` is refused."""
        seen = QualityNcr.objects.get(pk=case.pk).row_version
        out = change()
        case.refresh_from_db()
        assert case.row_version > seen
        refused(lambda: w.call(fn, w.a, case, expected_version=seen, **kw), code="VERSION_CONFLICT")
        return out

    plan = {"kind": "CORRECTIVE", "description_fa": NOTE, "owner_user_id": w.op.pk}
    new = partial(w.call, capa.create_action, w.m, case.pk, **plan)
    approve: Any = partial(stale, ncr.approve_action_plan, note=NOTE)
    a = QualityCapaAction.objects.get(pk=approve(new).id)
    b = QualityCapaAction.objects.get(pk=approve(new).id)
    approve(lambda: w.call(capa.update_action, w.m, a, changes={"description_fa": NOTE + "2"}))
    approve(lambda: w.call(capa.cancel_action, w.m, b, reason=NOTE))
    w.call(ncr.approve_action_plan, w.a, case, note=NOTE)
    verify: Any = partial(stale, ncr.verify_ncr, **proof)
    a.refresh_from_db()
    verify(lambda: w.call(capa.complete_action, w.op, a, note=NOTE,
                          evidence_document_revision_ids=file_for(w.op)))  # fmt: skip
    a.refresh_from_db()
    verify(lambda: w.call(capa.check_effectiveness, w.a2, a, result="EFFECTIVE", note=NOTE,
                          evidence_document_revision_ids=file_for(w.a2)))  # fmt: skip
    rep = f8.defect_report(serial=case.serial)
    verify(lambda: w.call(defects.triage_defect_report, w.a2, rep, outcome="LINK_TO_NCR", ncr_id=case.pk,
                          note=NOTE))  # fmt: skip
    w.call(ncr.verify_ncr, w.a, case, **proof)
    case.refresh_from_db()
    w.call(ncr.close_ncr, w.a, case, verification_acknowledged=True, **proof)


# ================================================================================ REV-1332 the store
def test_rev1332_only_pieces_in_the_store_are_decided_as_blocked(w: World, plant: Plant) -> None:
    with with_store():
        rec = plant.released(6)
        assert rec.disposition is not None
        plant.g.tell(rec.disposition)
        h = plant.hold(rec)

        def cut(qty: int, held: Any = h) -> Any:
            return w.call(blocked.decide_blocked, w.a, product_hold_id=held.pk, kind="REWORK", quantity=qty,
                          reason=NOTE)  # fmt: skip

        refused(lambda: cut(1), R8.BLOCKED_GOODS_QUANTITY_EXCEEDED, at="quantity")
        w.call(holds.release_hold, w.a, h, note=NOTE)
        receipt = receive(rec, 1)
        unreceive(receipt)
        receive(rec, 2)
        rec.refresh_from_db()
        h2 = plant.hold(rec)
        refused(lambda: cut(3, h2), R8.BLOCKED_GOODS_QUANTITY_EXCEEDED, at="quantity")
        out = cut(2, h2)
        refused(lambda: cut(1, h2), R8.BLOCKED_GOODS_QUANTITY_EXCEEDED, at="quantity")
        with transaction.atomic():
            blocked.goods_issued(w.o.caller, blocked_goods_disposition_id=out.id, issued_quantity=2)
        h2.refresh_from_db()
        w.call(holds.release_hold, w.a2, h2, note=NOTE)
        receive(rec, 4)  # the good pieces are not stuck


# ================================================================================ REV-1333 returns
def open_return(w: World, plant: Plant, rec: Record, qty: int = 2) -> q.QualityReturnReinspection:
    """Counted, and its inspection started."""
    back = uuid.uuid4()
    with transaction.atomic():
        returns.announce(w.o.caller, return_id=back, release_record_ids=[rec.pk], received_quantity=qty)
        pk = returns.request_reinspection(
            w.o.caller, return_id=back, origin="REFUSED", counted_quantity=qty, reason=NOTE,
            received_at=db_now(), shipment_line_id=uuid.uuid4(), shipped_quantities=[(rec.pk, qty)],
        )  # fmt: skip
    spec = plant.g.spec
    assert spec is not None
    w.call(inspections.start_return_inspection, w.m, return_reinspection_id=pk, spec_revision_id=spec.pk)
    return q.QualityReturnReinspection.objects.get(pk=pk)


def test_rev1333_a_critical_finding_of_a_return_is_not_cancelled_away(w: World, plant: Plant) -> None:
    with with_store() as store:
        rec = shipped(plant)
        back = open_return(w, plant, rec)
        i = q.QualityInspection.objects.get(return_reinspection=back)
        plant.answer(i)
        find(w, i)
        for _status in ("DRAFT", "SUBMITTED"):
            for who in (w.m, w.a):
                refused(
                    partial(w.call, inspections.cancel_inspection, who, i, reason=NOTE),
                    R8.CRITICAL_DEFECT_HOLDS_WORK,
                )
            if i.status == "DRAFT":
                submit(w, i, 2)
        refused(lambda: decide(plant, back, part(plant, "RELEASED", 2, rec)), R8.CRITICAL_DEFECT_HOLDS_WORK)
        store.returns[back.return_id] = ports.CustomerReturn(back.return_id, plant.g.serial.pk, 2)
        plant.open_case()
        decide(plant, back, part(plant, "REWORK", 2, rec))


# ================================================================================ REV-1335 missing tests
def test_rev1335_blocked_goods_name_an_approved_defect_of_products(w: World, plant: Plant) -> None:
    with with_store():
        h = plant.hold(shipped(plant))
        for code, reason in (
            (f8.defect(approved=False), R8.DEFECT_CODE_NOT_APPROVED),
            (f8.defect(applies_to="MATERIAL"), R8.SUBJECT_REFERENCE_MISMATCH),
        ):
            refused(
                partial(w.call, blocked.decide_blocked, w.a, product_hold_id=h.pk, kind="REWORK", quantity=1,
                        reason=NOTE, defect_id=code.pk),
                reason, at="defect_id",
            )  # fmt: skip


def test_rev1335_a_decision_is_not_taken_back_without_a_file(w: World, plant: Plant) -> None:
    d = plant.released(3).disposition
    assert d is not None
    refused(
        lambda: w.call(dispositions.reverse, w.a, d, reason=NOTE, evidence_document_revision_ids=[],
                       expected_version=q.QualityInspection.objects.get(pk=d.inspection_id).row_version),
        R8.NCR_EVIDENCE_MISSING, at="evidence_document_revision_ids",
    )  # fmt: skip


def fix(w: World, plant: Plant, rec: Any, who: Who) -> Any:
    rows = [{"grade_id": plant.g.grades["A+"].pk, "quantity": rec.quantity}]
    return w.call(records.correct, who, rec, reason=NOTE, replacements=rows,
                  evidence_document_revision_ids=file_for(who))  # fmt: skip


def test_rev1335_who_inspected_does_not_correct(w: World, plant: Plant) -> None:
    rec = plant.released(3)
    said = refused(lambda: fix(w, plant, rec, w.m), R8.APPROVER_IS_MAKER)
    assert said.detail == "who inspected the goods does not decide on them"


# ================================================================================ REV-1336 the named case
def test_rev1336_a_case_of_another_serial_or_a_closed_one_is_not_named(w: World, plant: Plant) -> None:
    other, shut, right = f8.ncr(), f8.investigated(serial=plant.g.serial), f8.ncr(plant.g.serial)
    done = f8.action(shut)
    f8.approve_plan(shut)
    done.refresh_from_db()
    f8.check(f8.complete(done))
    f8.close(f8.verify(shut))
    assert other.serial_id != plant.g.serial.pk
    with with_store():
        rec = shipped(plant)
        h = plant.hold(rec)
        i = plant.inspect(plant.g.submission(2))
        row = {"kind": "HOLD", "source": "UNDECIDED", "quantity": 1}
        cut = partial(w.call, blocked.decide_blocked, w.a, product_hold_id=h.pk, kind="REWORK", quantity=1,
                      reason=NOTE)  # fmt: skip
        say = partial(w.call, dispositions.decide, w.a, i, note=NOTE)
        free = plant.released(1)
        stop = partial(w.call, holds.apply_hold, w.o, release_record_id=free.pk, reason=NOTE)
        for bad in (other.pk, shut.pk):
            for act, at in (
                (partial(cut, ncr_id=bad), "ncr_id"),
                (partial(stop, ncr_id=bad), "ncr_id"),
                (partial(say, lines=[{**row, "ncr_id": bad}]), "lines[0].ncr_id"),
            ):
                refused(act, R8.SUBJECT_REFERENCE_MISMATCH, at=at)
        stop(ncr_id=right.pk)
        cut(ncr_id=right.pk)
        say(lines=[{**row, "ncr_id": right.pk}])


# ================================================================================ REV-1337 who handed them in
def test_rev1337_who_submitted_the_pieces_decides_nothing_about_them_later(w: World, plant: Plant) -> None:
    with with_store():
        rec, fresh = shipped(plant), plant.released(2)
        with as_owner(), connection.cursor() as cur:
            for r in (rec, fresh):
                cur.execute("UPDATE production_posting SET recorded_by_id = %s WHERE id = %s",
                            [w.a.pk, r.qc_submission.transaction_id])  # fmt: skip
        h = plant.hold(rec)
        acts = {
            "withdraw": lambda: w.call(records.withdraw, w.a, fresh, reason=NOTE),
            "correct": lambda: fix(w, plant, fresh, w.a),
            "lift": lambda: w.call(holds.release_hold, w.a, h, note=NOTE),
            "block": lambda: w.call(blocked.decide_blocked, w.a, product_hold_id=h.pk, kind="REWORK",
                                    quantity=1, reason=NOTE),
        }  # fmt: skip
        for name, act in acts.items():
            said = refused(act, R8.APPROVER_IS_MAKER)
            assert said.detail == "who submitted the pieces does not decide on them", name
        w.call(holds.release_hold, w.a2, h, note=NOTE)
        back = plant.came_back([rec], 2)
        row = part(plant, "RELEASED", 2, rec)
        refused(lambda: decide(plant, back, row), R8.APPROVER_IS_MAKER)
        decide(plant, back, row, by=w.a2)


# ================================================================================ REV-1338 lots
def test_rev1338_the_state_of_a_lot_is_unknown_without_the_right_to_read_it(
    w: World, plant: Plant, monkeypatch: pytest.MonkeyPatch
) -> None:
    lot = f6.lot(f6.material()[0], w.m.user)
    assert holds.quality_hold_state(w.nobody.caller, material_lot_id=lot.pk) == "UNKNOWN"
    shop = Shop(plant)
    plant.released(2)
    with with_store() as store:
        shop.give(2)
        monkeypatch.setattr(store, "lots", lambda _batch: [lot.pk])
        with pytest.raises(AleekhanError) as exc:
            floor.start_operation(shop.packer, shop.op("pack").pk, idempotency_key=uuid.uuid4().hex)
        assert [e.code for e in exc.value.errors] == [str(R7.QUALITY_HOLD_UNKNOWN)]  # a reason, not 403


# ================================================================================ the port for PHASE_07
def test_production_reads_the_recorded_decision(w: World) -> None:
    plant = Plant(w, required="B")
    with with_store():
        rec = shipped(plant, code="A")
        h = plant.hold(rec)
        out = w.call(
            blocked.decide_blocked, w.a, product_hold_id=h.pk, kind="REWORK", quantity=2, reason=NOTE
        )
        common = {"serial_id": plant.g.serial.pk, "source_work_batch_id": rec.work_batch_id, "in_force": True}
        assert ports.goods_decision(out.id) == (
            ports.GoodsDecision(
                disposition_id=out.id, decided_by=w.a.pk, outcome="REWORK", qty=2, posted=0, **common
            ),
        )
        back = plant.came_back([rec], 4, "GRADE_ERROR")
        done = decide(
            plant, back, part(plant, "RELEASED", 1, rec, "B"), part(plant, "REWORK", 1, rec),
            part(plant, "REWORK", 1, rec), part(plant, "SCRAP", 1, rec, scrap_confirmed=True), by=w.a2,
        )  # fmt: skip
        pk = uuid.UUID(done.related["return_disposition_id"])
        rows = ports.goods_decision(pk)
        assert [(r.outcome, r.qty, r.decided_by) for r in rows] == [
            ("RELEASED", 1, w.a2.pk),
            ("REWORK", 2, w.a2.pk),
            ("SCRAP", 1, w.a2.pk),
        ]
        assert ports.goods_decision(uuid.uuid4()) == ()
        assert ports.quality_rights().hand_over == "quality.blocked_goods.hand_over"
