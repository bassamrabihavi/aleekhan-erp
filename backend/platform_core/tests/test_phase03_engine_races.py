"""REV-0323 - real concurrency on PostgreSQL (two or more transactions on separate connections, threads
behind a
barrier): through the engine AND as raw inserts that bypass the engine checks (so the DB guards of 03.2 are
proven
on their own).

* two parallel receipts against one fabrication request never exceed the requested quantity;
* two parallel die-code issues for the same reuse key give exactly one code;
* supplier promise and tool movement sequences stay contiguous (1..n, no gap, no duplicate).

Synthetic data only; committed rows are removed by the transactional flush (``audit_cleanup``)."""

from __future__ import annotations

import datetime as dt
import uuid
from importlib import import_module
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from platform_core.devtools import phase03_factories as f3
from platform_core.devtools.engine_fixtures import ensure_catalogue
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.devtools.phase02_factories import ensure_phase02_catalogue, product, product_type
from platform_core.documents.models import UploadType
from platform_core.engine.errors import AleekhanError
from platform_core.engineering import die_codes, diecode, fabrication, tools
from platform_core.engineering.models import DieCode, DieCodeRuleRevision, ToolFabricationRequest
from platform_core.engineering.refusals import Reason
from platform_core.supply.models import SupplierPromise
from platform_core.tests.threads import run_concurrently
from platform_core.toolroom import services as toolroom
from platform_core.toolroom.models import ToolInstance, ToolMovement, ToolReceipt


@pytest.fixture
def phase03_race(audit_cleanup: None) -> None:
    ensure_catalogue()
    ensure_phase02_catalogue()
    f3.ensure_phase03_catalogue()
    seed = import_module("platform_core.migrations.0010_seed_phase01_catalogue")
    for ext, media, label, check in seed.UPLOAD_TYPES:  # the flush removed the 0010 upload types (dxf)
        UploadType.objects.get_or_create(
            extension=ext,
            defaults={
                "media_type": media,
                "label_fa": label,
                "content_check": check,
                "decision_id": "DEC-053",
            },
        )


pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("phase03_race")]


def _people() -> dict[str, Who]:
    return {
        "engo": holder("engineering_officer"),
        "enga": holder("engineering_approver"),
        "enga2": holder("engineering_approver"),
        "supo": holder("supply_officer"),
        "trk": holder("toolroom_keeper"),
    }


def _request_in_fabrication(p: dict[str, Who], quantity: int) -> ToolFabricationRequest:
    engo, enga, supo = p["engo"], p["enga"], p["supo"]
    d = tools.create_die(engo.caller, die_name="تیغه ساختگی رقابت", material="WOOD")
    art = f3.dxf_artifact(engo.user, purpose="DIE")
    r = tools.create_revision("die", engo.caller, d.pk, content={"dxf_artifact_id": art.pk})
    r = tools.submit_revision("die", engo.caller, r.pk, expected_version=r.row_version)
    r = tools.approve_revision("die", enga.caller, r.pk, expected_version=r.row_version)
    req, _ = fabrication.create_fabrication_request(
        engo.caller,
        tool_kind="die",
        revision_id=r.pk,
        need_type="NEW",
        quantity=quantity,
        idempotency_key=f3.key(),
    )
    req = fabrication.approve_fabrication_request(enga.caller, req.pk, expected_version=req.row_version)
    req = fabrication.accept_fabrication_request(supo.caller, req.pk, expected_version=req.row_version)
    return fabrication.start_fabrication(supo.caller, req.pk, expected_version=req.row_version)


def _code(exc: Any) -> str:
    return exc.errors[0].code if isinstance(exc, AleekhanError) else type(exc).__name__


# --------------------------------------------------------------------------------------------- receipts
def test_parallel_receipts_through_the_engine_never_exceed_the_request() -> None:
    p = _people()
    req = _request_in_fabrication(p, quantity=3)
    loc = f3.location()

    def receive(_i: int) -> Any:
        return toolroom.record_receipt(
            p["trk"].caller, req.pk, received_quantity=2, location_id=loc.pk, idempotency_key=uuid.uuid4()
        )

    results = run_concurrently(receive, 2)
    ok = [r for r in results if isinstance(r, tuple)]
    refused = [r for r in results if isinstance(r, BaseException)]
    assert len(ok) == 1 and len(refused) == 1, results
    assert _code(refused[0]) == Reason.RECEIPT_EXCEEDS_REQUEST
    total = sum(
        ToolReceipt.objects.filter(fabrication_request=req).values_list("received_quantity", flat=True)
    )
    assert total == 2 <= req.quantity
    assert ToolInstance.objects.filter(receipt__fabrication_request=req).count() == 2


def _raw_receipt(req: ToolFabricationRequest, loc: Any, user: Any, n: int) -> None:
    """Bypass the engine: receipt + copies + RECEIVE movements in one transaction (only the DB guards
    check)."""
    tool = {
        f: getattr(req, f)
        for f in ("tool_kind", "tool_id", "die_id", "cliche_id", "jig_id", "skiving_plan_id")
    }
    with transaction.atomic():
        receipt = ToolReceipt.objects.create(
            fabrication_request=req,
            received_quantity=n,
            location=loc,
            idempotency_key=uuid.uuid4(),
            received_by=user,
            **tool,
        )
        for _ in range(n):
            inst = ToolInstance.objects.create(
                receipt=receipt, received_condition="AVAILABLE", condition="AVAILABLE", location=loc, **tool
            )
            mv = ToolMovement.objects.create(
                instance=inst,
                seq=1,
                movement_kind="RECEIVE",
                to_condition="AVAILABLE",
                to_location=loc,
                idempotency_key=uuid.uuid4(),
                recorded_by=user,
            )
            ToolInstance.objects.filter(pk=inst.pk).update(last_movement=mv)


def test_parallel_raw_receipts_are_refused_by_the_db_guard() -> None:
    p = _people()
    req = _request_in_fabrication(p, quantity=3)
    loc = f3.location()
    results = run_concurrently(lambda _i: _raw_receipt(req, loc, p["trk"].user, 2), 2)
    errors = [r for r in results if isinstance(r, BaseException)]
    assert len(errors) == 1 and isinstance(errors[0], IntegrityError), results
    assert "ck_toolroom_receipt_within_request" in str(errors[0])
    assert ToolReceipt.objects.filter(fabrication_request=req).count() == 1


# -------------------------------------------------------------------------------------------- die codes
def _active_rule(p: dict[str, Who], t: Any) -> None:
    rule = die_codes.create_rule_revision(
        p["enga"].caller,
        prefix_segment=f3.SYN_PREFIX,
        seq_scope="PRODUCT",
        type_segments={t.pk: "07"},
        source_workbook_sha256=f3.SHA,
    )
    row = diecode.TrackerRow(
        f3.SYN_PREFIX, "07", "0001", "WOOD", "a", f"{f3.SYN_PREFIX}07000101" + "01", True
    )
    rule, _ = die_codes.record_golden_run(
        p["enga"].caller, rule.pk, rows=[row], expected_version=rule.row_version
    )
    die_codes.activate_rule_revision(p["enga2"].caller, rule.pk, expected_version=rule.row_version)


def test_parallel_issues_for_one_reuse_key_give_exactly_one_code() -> None:
    p = _people()
    t = product_type()
    _active_rule(p, t)
    prod = product(t, "0012")
    dies = [f3.die(p["engo"].user, die_name="تیغه رقابتی", product=prod) for _ in range(2)]

    def issue(i: int) -> Any:
        return die_codes.issue_die_code(p["enga"].caller, dies[i].pk, idempotency_key=uuid.uuid4())

    results = run_concurrently(issue, 2)
    ok = [r for r in results if isinstance(r, tuple)]
    refused = [r for r in results if isinstance(r, BaseException)]
    assert len(ok) == 1 and len(refused) == 1, results
    assert _code(refused[0]) == Reason.DIE_CODE_OF_OTHER_DIE
    assert DieCode.objects.filter(product=prod, status="RESERVED").count() == 1


def test_parallel_issues_with_one_idempotency_key_return_the_same_code() -> None:
    p = _people()
    t = product_type()
    _active_rule(p, t)
    d = f3.die(p["engo"].user, die_name="تیغه تکراری", product=product(t, "0013"))
    key = uuid.uuid4()
    results = run_concurrently(
        lambda _i: die_codes.issue_die_code(p["enga"].caller, d.pk, idempotency_key=key), 3
    )
    assert all(isinstance(r, tuple) for r in results), results
    assert len({r[0].pk for r in results}) == 1 and sum(1 for r in results if not r[1]) == 1
    assert DieCode.objects.filter(die=d).count() == 1


def test_parallel_raw_inserts_for_one_reuse_key_hit_the_unique_index() -> None:
    p = _people()
    t = product_type()
    _active_rule(p, t)
    prod = product(t, "0014")
    rule_id = DieCodeRuleRevision.objects.get(status="ACTIVE").pk
    dies = [f3.die(p["engo"].user, die_name="تیغه خام", product=prod) for _ in range(2)]

    def insert(i: int) -> Any:
        with transaction.atomic():
            return DieCode.objects.create(
                code=f"{f3.SYN_PREFIX}07001401" + f"{i + 1:02d}",
                die=dies[i],
                rule_revision_id=rule_id,
                product=prod,
                material="WOOD",
                name_key="تیغه خام",
                prefix_segment=f3.SYN_PREFIX,
                type_segment="07",
                product_segment="0014",
                material_segment="01",
                seq_segment=f"{i + 1:02d}",
                status="RESERVED",
                issue_idempotency_key=uuid.uuid4(),
                issued_by=p["enga"].user,
                issued_at=dt.datetime.now(dt.UTC),
            )

    results = run_concurrently(insert, 2)
    errors = [r for r in results if isinstance(r, BaseException)]
    assert len(errors) == 1 and isinstance(errors[0], IntegrityError), results
    assert "uq_engineering_die_code_reuse_key" in str(errors[0])
    assert DieCode.objects.filter(product=prod, name_key="تیغه خام").count() == 1


# ---------------------------------------------------------------------------------------------- sequences
def test_parallel_supplier_promises_get_a_contiguous_seq() -> None:
    p = _people()
    req = _request_in_fabrication(p, quantity=1)
    n = 4
    results = run_concurrently(
        lambda i: fabrication.add_supplier_promise(
            p["supo"].caller, req.pk, promised_date=dt.date(2030, 1, 1) + dt.timedelta(days=i)
        ),
        n,
    )
    assert not [r for r in results if isinstance(r, BaseException)], results
    seqs = sorted(SupplierPromise.objects.filter(fabrication_request=req).values_list("seq", flat=True))
    assert seqs == list(range(1, n + 1))


def test_raw_promise_with_a_gap_or_a_duplicate_seq_is_refused() -> None:
    p = _people()
    req = _request_in_fabrication(p, quantity=1)

    def insert(_i: int) -> Any:  # both compute "max + 1" before the guard locks the request: one must fail
        with transaction.atomic():
            return SupplierPromise.objects.create(
                fabrication_request=req, seq=1, promised_date=dt.date(2030, 1, 1), recorded_by=p["supo"].user
            )

    results = run_concurrently(insert, 2)
    errors = [r for r in results if isinstance(r, BaseException)]
    assert len(errors) == 1 and isinstance(errors[0], IntegrityError), results
    with pytest.raises(IntegrityError, match="ck_supply_promise_contiguous"), transaction.atomic():
        SupplierPromise.objects.create(
            fabrication_request=req, seq=5, promised_date=dt.date(2030, 1, 2), recorded_by=p["supo"].user
        )


def test_parallel_moves_of_one_copy_keep_a_contiguous_movement_seq() -> None:
    p = _people()
    req = _request_in_fabrication(p, quantity=1)
    home = f3.location()
    toolroom.record_receipt(
        p["trk"].caller, req.pk, received_quantity=1, location_id=home.pk, idempotency_key=f3.key()
    )
    inst = ToolInstance.objects.get(receipt__fabrication_request=req)
    places = [f3.location() for _ in range(4)]

    def move(i: int) -> Any:
        return toolroom.move_instance(
            p["trk"].caller,
            inst.pk,
            movement_kind="MOVE",
            to_location_id=places[i].pk,
            idempotency_key=uuid.uuid4(),
        )

    results = run_concurrently(move, len(places))
    assert not [r for r in results if isinstance(r, BaseException)], results
    seqs = list(ToolMovement.objects.filter(instance=inst).order_by("seq").values_list("seq", flat=True))
    assert seqs == list(range(1, len(places) + 2))
    inst.refresh_from_db()
    assert inst.last_movement.seq == len(places) + 1 and inst.location_id == inst.last_movement.to_location_id


def test_raw_parallel_movements_with_the_same_seq_are_refused() -> None:
    p = _people()
    req = _request_in_fabrication(p, quantity=1)
    home = f3.location()
    toolroom.record_receipt(
        p["trk"].caller, req.pk, received_quantity=1, location_id=home.pk, idempotency_key=f3.key()
    )
    inst = ToolInstance.objects.get(receipt__fabrication_request=req)
    targets = [f3.location() for _ in range(2)]

    def insert(i: int) -> Any:
        with transaction.atomic():
            return ToolMovement.objects.create(
                instance=inst,
                seq=2,
                movement_kind="MOVE",
                from_condition="AVAILABLE",
                to_condition="AVAILABLE",
                from_location=home,
                to_location=targets[i],
                idempotency_key=uuid.uuid4(),
                recorded_by=p["trk"].user,
            )

    results = run_concurrently(insert, 2)
    errors = [r for r in results if isinstance(r, BaseException)]
    assert len(errors) == 1 and isinstance(errors[0], IntegrityError), results
    assert ToolMovement.objects.filter(instance=inst).count() == 2
