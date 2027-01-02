"""Synthetic PHASE_10 builders (10.2). Every value is SYNTHETIC: no real rate, price, pay, margin, quote,
person or metric (P10-D* are open; DEC-046). Amounts are arbitrary small test numbers.

The builders write rows directly; the 10.3 engine will own use cases, permissions, audit and outbox. Pay
values are encrypted with the synthetic test key (``identity.crypto``), associated data = the request id.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import date
from decimal import Decimal
from importlib import import_module
from typing import Any

from django.apps import apps
from django.db import connection, transaction
from django.db.models.functions import Now

from platform_core.analytics.models import Metric, MetricLineage, MetricRevision, MetricSnapshot
from platform_core.costing.models import (
    Estimate,
    EstimateLine,
    MaterialPriceRevision,
    Quote,
    QuoteRevision,
    RateCard,
    RateRevision,
)
from platform_core.engineering.bom_models import BomLine, BomRevision
from platform_core.engineering.opc_models import OpcRevision
from platform_core.hr.models import (
    LabourRateRun,
    LabourRateRunInput,
    PayChangeDecision,
    PayChangeRequest,
    PayRecord,
    SkillAssessment,
)
from platform_core.identity import crypto
from platform_core.identity.models import Permission, User
from platform_core.workforce.models import SkillValidity, WorkforceMember

from . import phase02_factories as f2
from . import phase04_factories as f4
from . import phase05_factories as f5
from .phase01_factories import SYN, user

__all__ = ["SYN"]

D0 = date(2020, 1, 1)  # synthetic calendar; past dates because a pay record is never written early


def _n() -> str:
    return secrets.token_hex(4)


def ensure_phase10_catalogue() -> None:
    """After a transactional flush: matrix v10.0 of 1004, v10.1 of 1005, v10.2 of 1007, v10.3 of 1010 and
    v10.4 of 1013, same frozen values (what 1004 withholds stays ungranted), and the job types of 1006. Call
    after ``ensure_phase06_catalogue`` (re-used roles -> 10.0)."""
    from platform_core.jobs.models import JobDefinition

    from .phase03_factories import _ensure_matrix_v30

    for job_type, name_fa in import_module("platform_core.migrations.1006_phase10_jobs").JOBS.items():
        JobDefinition.objects.get_or_create(
            job_type=job_type, defaults={"name_fa": name_fa, "cancellable": True, "protected": False}
        )
    v100 = import_module("platform_core.migrations.1004_phase10_matrix_v100")
    if not Permission.objects.filter(action__in=list(v100.PERMISSIONS)).exists():
        _ensure_matrix_v30(v100)  # generic: permissions, new roles, grants
        with connection.schema_editor(atomic=False) as editor:  # and v10.1, v10.2
            for later in ("1005_phase10_labour_overhead", "1007_phase10_owner_review"):
                import_module(f"platform_core.migrations.{later}").grant(apps, editor)
            for deputies in ("1010_phase10_pay_deputies", "1013_phase10_hr_deputy"):
                import_module(f"platform_core.migrations.{deputies}").seed(apps, editor)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


# ---------------------------------------------------------------------------------------- rates and prices
def rate_card(kind: str = "LABOUR", **over: Any) -> RateCard:
    unit = {
        "LABOUR": "PER_PERSON_MINUTE",
        "MACHINE": "PER_MACHINE_MINUTE",
        "OVERHEAD": "PER_OVERHEAD_DRIVER_UNIT",
    }[kind]
    data: dict[str, Any] = {"code": f"SYN-{_n().upper()}", "name_fa": SYN, "kind": kind, "rate_unit": unit}
    if kind == "OVERHEAD":
        data["overhead_driver"] = "synthetic driver"
    elif "resource_class" not in over:
        data["resource_class"] = f5.resource_class("SKILL" if kind == "LABOUR" else "MACHINE_CLASS")
    data.update(over)
    return RateCard.objects.create(**data)


def rate(card: RateCard, start: date = D0, no: int = 1, amount: str = "10", **over: Any) -> RateRevision:
    if card.kind == "LABOUR" and "labour_rate_run" not in over:
        over["labour_rate_run"] = labour_run(card.resource_class)
    data: dict[str, Any] = {
        "card": card,
        "revision_no": no,
        "amount_rial": Decimal(amount),
        "effective_from": start,
        "reason": "synthetic",
        "proposed_by": over.pop("by", None) or user(),
    }
    data.update(over)
    return RateRevision.objects.create(**data)


def price(
    line: BomLine, start: date = D0, no: int = 1, amount: str = "7", **over: Any
) -> MaterialPriceRevision:
    data: dict[str, Any] = {
        "material_id": line.material_id,
        "uom_id": line.qty_uom_id,
        "basis": "AGREED_STANDARD",
        "revision_no": no,
        "amount_rial": Decimal(amount),
        "effective_from": start,
        "reason": "synthetic",
        "proposed_by": user(),
    }
    data.update(over)
    return MaterialPriceRevision.objects.create(**data)


def decide(row: Any, by: User | None = None, status: str = "APPROVED") -> Any:
    type(row).objects.filter(pk=row.pk).update(
        status=status, decided_by=by or user(), decided_at=Now(), decision_note="synthetic decision"
    )
    row.refresh_from_db()
    return row


def supersede(row: Any, end: date) -> None:
    type(row).objects.filter(pk=row.pk).update(status="SUPERSEDED", effective_to=end)


# ---------------------------------------------------------------------------------------- estimates / quotes
def approved_inputs(
    more_lines: int = 0, operations: list[dict[str, Any]] | None = None, **more: Any
) -> tuple[BomRevision, OpcRevision, BomLine]:
    """One BOM line (returned) plus ``more_lines`` with the values ``more``; an OPC of ``operations``."""
    style_rev = f2.styled()[4]
    maker, approver = user(), user()
    bom, opc = f4.bom_revision(style_rev, maker), f4.opc_revision(style_rev, maker)
    unit = f4.uom("AREA")
    part = f4.node(f4.root(bom), unit)
    ln = f4.line(part, material=f4.material(unit), qty_uom=unit, net_qty=Decimal("1"), resolution="RESOLVED")
    for n in range(more_lines):
        f4.line(
            part, material=f4.material(unit), qty_uom=unit, net_qty=Decimal("1"), resolution="RESOLVED",
            display_order=n + 2, **more,
        )  # fmt: skip
    for n, op in enumerate(operations or [], 1):
        f4.operation(opc, str(n), **op)
    f4.decide(BomRevision, bom, maker, approver)
    f4.decide(OpcRevision, opc, maker, approver)
    return bom, opc, ln


def estimate(bom: BomRevision, opc: OpcRevision, as_of: date = D0, **over: Any) -> Estimate:
    data: dict[str, Any] = {
        "estimate_no": f"SYN-ES-{_n()}",
        "style_revision_id": bom.style_revision_id,
        "bom_revision": bom,
        "opc_revision": opc,
        "quantity": Decimal("3"),
        "as_of": as_of,
    }
    data.update(over)
    return Estimate.objects.create(**data)


def material_line(
    est: Estimate, src: BomLine | None, pr: MaterialPriceRevision | None, **over: Any
) -> EstimateLine:
    data: dict[str, Any] = {
        "estimate": est,
        "line_no": 1,
        "component": "MATERIAL",
        "source_kind": "BOM_LINE",
        "source_id": src.pk if src else None,
        "source_revision_no": 1,
        "input_qty": Decimal("3"),
        "input_unit": "syn-unit",
        "price_revision": pr,
        "amount_rial": Decimal("21"),
        "created_by": user(),
    }
    data.update(over)
    return EstimateLine.objects.create(**data)


def calculate(est: Estimate, total: str | None) -> None:
    Estimate.objects.filter(pk=est.pk).update(
        status="CALCULATED",
        completeness="INCOMPLETE" if total is None else "COMPLETE",
        total_amount_rial=None if total is None else Decimal(total),
        input_hash=sha("synthetic input"),
        rule_version="syn-1",
    )


def review(row: Any) -> None:
    type(row).objects.filter(pk=row.pk).update(
        status="REVIEWED", reviewed_by=user(), reviewed_at=Now(), review_note="synthetic review"
    )


def reviewed_estimate() -> Estimate:
    bom, opc, src = approved_inputs()
    est = estimate(bom, opc)
    material_line(est, src, decide(price(src)))
    calculate(est, "21")
    review(est)
    est.refresh_from_db()
    return est


def quote_revision(est: Estimate, q: Quote | None = None, no: int = 1, **over: Any) -> QuoteRevision:
    q = q or Quote.objects.create(quote_no=f"SYN-QT-{_n()}", customer=f2.customer())
    data: dict[str, Any] = {
        "quote": q,
        "revision_no": no,
        "estimate": est,
        "unit_price_rial": Decimal("5"),
        "margin_amount_rial": Decimal("-2"),
        "margin_basis": "synthetic basis",
        "created_by": user(),
    }
    data.update(over)
    return QuoteRevision.objects.create(**data)


def issue(rev: QuoteRevision, valid_until: date = date(2099, 1, 1), **over: Any) -> None:
    data: dict[str, Any] = {
        "status": "ISSUED",
        "issued_by": user(),
        "issued_at": Now(),
        "issue_note": "synthetic issue",
        "valid_until": valid_until,
    }
    data.update(over)
    QuoteRevision.objects.filter(pk=rev.pk).update(**data)


# ---------------------------------------------------------------------------------------- HR
def assessment(**over: Any) -> SkillAssessment:
    validity = over.pop("skill_validity", None) or SkillValidity.objects.create(
        member=f5.member(),
        resource_class=f5.resource_class("SKILL"),
        skill_status="LEARNER",
        valid_from=D0,
        proposed_by=user(),
    )
    data: dict[str, Any] = {
        "skill_validity": validity,
        "level": 3,
        "assessed_on": D0,
        "proposed_by": user(),
    }
    data.update(over)
    return SkillAssessment.objects.create(**data)


def pay_plain(value: str) -> bytes:
    """The fixed 32-byte plaintext of PHASE_10_TABLES.md, "Pay"."""
    return f"{Decimal(value):.4f}".rjust(32, "0").encode("ascii")


def pay_request(
    member: WorkforceMember | None = None, start: date = D0, value: str = "1", **over: Any
) -> PayChangeRequest:
    pk = uuid.uuid4()
    key_ref, blob = crypto.encrypt(pay_plain(value), aad=b"hr_pay:" + str(pk).encode())
    data: dict[str, Any] = {
        "id": pk,
        "request_no": f"SYN-PR-{_n()}",
        "member": member or f5.member(),
        "proposed_salary_value_encrypted": blob,
        "proposed_salary_value_key_ref": key_ref,
        "effective_from": start,
        "reason": "synthetic reason",
        "requested_by": user(),
    }
    data.update(over)
    return PayChangeRequest.objects.create(**data)


def submit_pay(req: PayChangeRequest) -> None:
    PayChangeRequest.objects.filter(pk=req.pk).update(stage="PERFORMANCE_REVIEW")


def pay_decision(req: PayChangeRequest, stage: str, by: User | None = None, **over: Any) -> PayChangeDecision:
    data: dict[str, Any] = {
        "request": req,
        "stage": stage,
        "decision": "APPROVE",
        "decided_by": by or user(),
        "note": "synthetic note",
    }
    data.update(over)
    return PayChangeDecision.objects.create(**data)


def approved_pay_request(
    member: WorkforceMember | None = None, start: date = D0, value: str = "1"
) -> PayChangeRequest:
    req = pay_request(member, start, value)
    submit_pay(req)
    for stage in ("PERFORMANCE_REVIEW", "HR_REVIEW", "MANAGEMENT_APPROVAL"):
        pay_decision(req, stage)
    req.refresh_from_db()
    return req


def pay_record(req: PayChangeRequest, **over: Any) -> PayRecord:
    data: dict[str, Any] = {
        "member_id": req.member_id,
        "salary_value_encrypted": bytes(req.proposed_salary_value_encrypted),
        "salary_value_key_ref": req.proposed_salary_value_key_ref,
        "effective_from": req.effective_from,
        "source_request": req,
        "created_by": user(),
    }
    data.update(over)
    return PayRecord.objects.create(**data)


def labour_run(
    resource_class: Any = None, records: list[PayRecord] | None = None, *, inputs: bool = True, **over: Any
) -> LabourRateRun:
    """A run of one minute per member; ``records=None`` = one new member with one new pay record."""
    records = [pay_record(approved_pay_request())] if records is None else records
    data: dict[str, Any] = {
        "resource_class": resource_class or f5.resource_class("SKILL"),
        "pay_as_of": D0,
        "member_count": len(records),
        "total_minutes": Decimal(len(records)),
        "rule_version": "syn-1",
        "input_hash": sha("synthetic run"),
        "small_group": len(records) == 1,
        "created_by": user(),
    }
    data.update(over)
    data.setdefault("reveals_pay", data["small_group"])
    with transaction.atomic():  # the count and the sum are checked at commit
        run = LabourRateRun.objects.create(**data)
        if inputs:
            for seq, rec in enumerate(records, 1):
                run_input(run, rec, seq)
    return run


def run_input(run: LabourRateRun, rec: PayRecord, seq: int = 1, **over: Any) -> LabourRateRunInput:
    data: dict[str, Any] = {
        "run": run,
        "seq": seq,
        "member_id": rec.member_id,
        "pay_record": rec,
        "minutes": Decimal("1"),
    }
    data.update(over)
    return LabourRateRunInput.objects.create(**data)


# ---------------------------------------------------------------------------------------- metrics
def metric_revision(metric: Metric | None = None, no: int = 1, **over: Any) -> MetricRevision:
    metric = metric or Metric.objects.create(code=f"syn_{_n()}", created_by=user())
    data: dict[str, Any] = {
        "metric": metric,
        "revision_no": no,
        "name_fa": SYN,
        "formula_key": "syn_count",
        "formula_text": "synthetic formula",
        "unit": "count",
        "required_sources": ["commercial_customer_order", "engineering_resource_class"],
        "allowed_dimensions": ["line"],
        "owner_unit": "synthetic unit",
        "proposed_by": user(),
    }
    data.update(over)
    return MetricRevision.objects.create(**data)


def publish(rev: MetricRevision) -> MetricRevision:
    decide(rev)
    MetricRevision.objects.filter(pk=rev.pk).update(
        status="PUBLISHED", published_by=user(), published_at=Now()
    )
    rev.refresh_from_db()
    return rev


def snapshot(rev: MetricRevision, sources: int = 1, **over: Any) -> MetricSnapshot:
    data: dict[str, Any] = {
        "metric_revision": rev,
        "dimensions": {"line": "SYN"},
        "period_from": D0,
        "period_to": D0,
        "value": Decimal("2"),
        "state": "OK",
        "coverage_known": 1,
        "coverage_total": 2,
        "input_hash": sha("synthetic metric"),
        "lineage_count": sources,
    }
    data.update(over)
    return MetricSnapshot.objects.create(**data)


def lineage(snap: MetricSnapshot, seq: int = 1, **over: Any) -> MetricLineage:
    data: dict[str, Any] = {
        "snapshot": snap,
        "seq": seq,
        "source_type": "engineering_resource_class",
        "contribution": Decimal("2"),
    }
    data.update(over)
    if "source_id" not in data:
        data["source_id"] = f5.resource_class("SKILL").pk
    return MetricLineage.objects.create(**data)


def flush_deferred() -> None:
    """Run the deferred checks now, as a commit would."""
    with connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute("SET CONSTRAINTS ALL DEFERRED")
