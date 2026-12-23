"""Sampling plans and their revisions (6.1). The platform ships no table and derives no number; everything is
factory input. N8-3 (employer card, 2026-12-23): every product is inspected until the factory's own table is
registered here and approved by a second person."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from typing import Any, Final

from django.db.models import Max
from django.db.models.functions import Now

from platform_core.authz.policy import Caller

from .. import inputs, machines
from ..commands import Command, Outcome, db_guard, run
from ..common import DefectSeverity
from ..models import QualitySamplePlan, QualitySamplePlanRevision, QualitySamplePlanRule, SampleMethod
from ..refusals import R8, refuse

RES: Final = "quality.sample_plan"
REV: Final = "quality.sample_plan_revision"
_RULE_KEYS: Final = (
    "rule_no",
    "quantity_from",
    "quantity_to",
    "sample_size",
    "severity",
    "accept_max",
    "reject_min",
)


def _record(
    c: Command, r: QualitySamplePlanRevision, verb: str, event: str, reason: str = "", **after: Any
) -> Outcome:
    payload = {"id": str(r.pk), "sample_plan_id": str(r.sample_plan_id), "status": r.status}
    c.record(r, REV, verb, event, payload=payload, reason=reason, after=after or None)
    return Outcome.of(r)


def _rules(value: Any) -> list[dict[str, Any]]:
    out = []
    for row in inputs.rows(value, "rules", _RULE_KEYS):
        low = inputs.integer(row.get("quantity_from"), "rules.quantity_from")
        high = inputs.optional_integer(row.get("quantity_to"), "rules.quantity_to")
        accept = inputs.optional_integer(row.get("accept_max"), "rules.accept_max", low=0)
        reject = inputs.optional_integer(row.get("reject_min"), "rules.reject_min")
        if (high is not None and high < low) or (
            accept is not None and reject is not None and reject <= accept
        ):
            refuse(R8.LIMITS_NOT_ORDERED, field="rules")
        severity = row.get("severity")
        out.append(
            {
                "rule_no": inputs.integer(row.get("rule_no"), "rules.rule_no"),
                "quantity_from": low,
                "quantity_to": high,
                "sample_size": inputs.optional_integer(row.get("sample_size"), "rules.sample_size"),
                "severity": None
                if severity is None
                else inputs.choice(severity, "rules.severity", DefectSeverity.values),
                "accept_max": accept,
                "reject_min": reject,
            }
        )
    if len({r["rule_no"] for r in out}) != len(out):
        refuse(R8.INVALID, field="rules.rule_no", detail="a row number is used twice")
    return out


def _write_rules(c: Command, r: QualitySamplePlanRevision, rules: list[dict[str, Any]]) -> None:
    with db_guard(field="rules"):
        QualitySamplePlanRule.objects.filter(sample_plan_revision=r).delete()
        for row in rules:
            QualitySamplePlanRule.objects.create(
                sample_plan_revision=r, created_by_id=c.by, updated_by_id=c.by, **row
            )


def _locked(c: Command, revision_id: Any, expected: int | None) -> QualitySamplePlanRevision:
    """The plan first, then its revision: every change of one plan runs one after the other."""
    pk = inputs.ident(revision_id, "sample_plan_revision_id")
    c.lock(QualitySamplePlan, inputs.exists(QualitySamplePlanRevision, pk).sample_plan_id)
    return c.versioned(QualitySamplePlanRevision, pk, expected)


def _check_content(r: QualitySamplePlanRevision) -> None:
    if (
        r.method == SampleMethod.TABLE
        and not QualitySamplePlanRule.objects.filter(sample_plan_revision=r).exists()
    ):
        refuse(R8.SAMPLE_PLAN_EMPTY, field="rules", detail="a table without rows is no sampling plan")


_FIELDS: Final[Mapping[str, Callable[[Any], Any]]] = {
    "method": lambda v: inputs.choice(v, "method", SampleMethod.values),
    "source_reference_fa": lambda v: inputs.text(v, "source_reference_fa", 500),
    "change_reason": lambda v: inputs.reason(v, "change_reason"),
}


def create_sample_plan(
    caller: Caller,
    *,
    code: Any,
    title_fa: Any,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        plan = c.create(
            QualitySamplePlan,
            code=inputs.text(code, "code", 64),
            title_fa=inputs.text(title_fa, "title_fa", 200),
        )
        c.record(plan, RES, "create", "created", payload={"id": str(plan.pk)})
        return Outcome.of(plan)

    return run("createSamplePlan", arguments, work)


def create_sample_plan_revision(
    caller: Caller,
    sample_plan_id: Any,
    *,
    method: Any,
    rules: Any,
    source_reference_fa: Any,
    change_reason: Any,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        values = {k: check(arguments[k]) for k, check in _FIELDS.items()}
        table = _rules(rules)
        plan = c.lock(QualitySamplePlan, inputs.ident(sample_plan_id, "sample_plan_id"))
        last = QualitySamplePlanRevision.objects.filter(sample_plan=plan).aggregate(n=Max("revision_no"))["n"]
        r = c.create(QualitySamplePlanRevision, sample_plan=plan, revision_no=(last or 0) + 1, **values)
        _write_rules(c, r, table)
        return _record(c, r, "create", "drafted")

    return run("createSamplePlanRevision", arguments, work)


def update_sample_plan_revision(
    caller: Caller,
    sample_plan_revision_id: Any,
    *,
    changes: Mapping[str, Any],
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Only while DRAFT. ``rules`` replaces the whole table."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        new = inputs.changes(changes, (*_FIELDS, "rules"))
        r = _locked(c, sample_plan_revision_id, expected_version)
        if r.status != "DRAFT":
            refuse(R8.SPEC_REVISION_IMMUTABLE, field="status", detail="a change is a new revision")
        c.update(r, **{k: _FIELDS[k](v) for k, v in new.items() if k != "rules"})
        if "rules" in new:  # after the update: the editor is known before a row is removed
            _write_rules(c, r, _rules(new["rules"]))
        return _record(c, r, "update", "changed", changed=sorted(new))

    return run("updateSamplePlanRevision", arguments, work)


def submit_sample_plan_revision(
    caller: Caller,
    sample_plan_revision_id: Any,
    *,
    note: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.note(note)
        r = _locked(c, sample_plan_revision_id, expected_version)
        _check_content(r)
        c.step(machines.SAMPLE_REVISION, r, "IN_REVIEW", submitted_by_id=c.by, submitted_at=Now())
        return _record(c, r, "submit", "submitted", memo)

    return run("submitSamplePlanRevision", arguments, work)


def approve_sample_plan_revision(
    caller: Caller,
    sample_plan_revision_id: Any,
    *,
    note: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """By a second person (N8-3). The approved revision before it becomes SUPERSEDED."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.note(note)
        r = _locked(c, sample_plan_revision_id, expected_version)
        c.not_author(r, r.submitted_by_id, field="sample_plan_revision_id")
        machine = machines.SAMPLE_REVISION
        if not machine.can(r.status, "APPROVED"):
            refuse(R8.STATE_NOT_ALLOWED, field="status", detail="only a revision in review is approved")
        _check_content(r)
        for old in QualitySamplePlanRevision.objects.select_for_update().filter(
            sample_plan_id=r.sample_plan_id, status="APPROVED"
        ):
            if old.revision_no > r.revision_no:
                refuse(R8.REVISION_OLDER_THAN_APPROVED, field="sample_plan_revision_id")
            c.step(machine, old, "SUPERSEDED")
            _record(c, old, "supersede", "superseded")
        c.step(machine, r, "APPROVED", decided_by_id=c.by, decided_at=Now(), decision_reason=memo)
        return _record(c, r, "approve", "approved", memo)

    return run("approveSamplePlanRevision", arguments, work)


def reject_sample_plan_revision(
    caller: Caller,
    sample_plan_revision_id: Any,
    *,
    reason: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        why = inputs.reason(reason)
        r = _locked(c, sample_plan_revision_id, expected_version)
        c.not_author(r, r.submitted_by_id, field="sample_plan_revision_id")
        c.step(
            machines.SAMPLE_REVISION,
            r,
            "REJECTED",
            decided_by_id=c.by,
            decided_at=Now(),
            decision_reason=why,
        )
        return _record(c, r, "reject", "rejected", why)

    return run("rejectSamplePlanRevision", arguments, work)
