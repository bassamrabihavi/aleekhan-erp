"""Quality standards and their revisions (6.1, discovery 5.1).

DECIDED (DEC-019 Q3): a product standard belongs to one customer; there is no general or family standard and
no fallback. DECIDED (employer, card 2026-12-23 04:32 UTC): a material has one standard of the factory, the
same for all customers. A customer without an approved standard is not graded: :func:`approved_standard`
answers ``NO_APPROVED_SPEC``. A standard without grade criteria is never submitted nor approved.

Which revision an order that is already running uses is DEC-019 Q5 (open); ``approved_standard`` does not
answer that question, it returns the revision that is approved and in force now.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from typing import Any, Final

from django.db.models import Max, Q, QuerySet
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import AleekhanError
from platform_core.material.models import MaterialItem
from platform_core.product_identity.models import Customer, ProductClass, Serial
from platform_core.product_identity.usecase import authorize

from .. import inputs, machines
from ..commands import Command, Outcome, db_guard, run
from ..common import SubjectKind
from ..models import (
    CharacteristicKind,
    QualityGrade,
    QualitySamplePlanRevision,
    QualitySpec,
    QualitySpecCharacteristic,
    QualitySpecGradeCriterion,
    QualitySpecRevision,
)
from ..refusals import R8, refuse

RES: Final = "quality.spec"
REV: Final = "quality.spec_revision"
READ: Final = "quality.spec.read"
_CHARACTERISTIC: Final = (
    "characteristic_no",
    "name_fa",
    "method_fa",
    "kind",
    "target",
    "lower",
    "upper",
    "uom",
    "instrument_required",
)
_CRITERION: Final = ("grade_id", "characteristic_no", "criterion_fa")


def _record(
    c: Command, r: QualitySpecRevision, verb: str, event: str, reason: str = "", **after: Any
) -> Outcome:
    payload = {"id": str(r.pk), "spec_id": str(r.spec_id), "status": r.status}
    c.record(r, REV, verb, event, payload=payload, reason=reason, after=after or None)
    return Outcome.of(r)


# ------------------------------------------------------------------------------------------- content
def _characteristics(value: Any) -> list[dict[str, Any]]:
    out = []
    for row in inputs.rows(value, "characteristics", _CHARACTERISTIC):
        target, lower, upper = (
            inputs.decimal(row.get(k), f"characteristics.{k}") for k in ("target", "lower", "upper")
        )
        given = [v for v in (lower, target, upper) if v is not None]
        if given != sorted(given):
            refuse(R8.LIMITS_NOT_ORDERED, field="characteristics", detail="lower <= target <= upper")
        uom = inputs.optional_text(row.get("uom"), "characteristics.uom", 16)
        if given and uom is None:
            refuse(R8.REQUIRED, field="characteristics.uom", detail="a limit needs its unit")
        out.append(
            {
                "characteristic_no": inputs.integer(
                    row.get("characteristic_no"), "characteristics.characteristic_no"
                ),
                "name_fa": inputs.text(row.get("name_fa"), "characteristics.name_fa", 200),
                "method_fa": inputs.optional_text(row.get("method_fa"), "characteristics.method_fa", 500),
                "kind": inputs.choice(row.get("kind"), "characteristics.kind", CharacteristicKind.values),
                "target": target,
                "lower": lower,
                "upper": upper,
                "uom": uom,
                "instrument_required": inputs.boolean(
                    row.get("instrument_required", False), "characteristics.instrument_required"
                ),
            }
        )
    if len({r["characteristic_no"] for r in out}) != len(out):
        refuse(R8.INVALID, field="characteristics.characteristic_no", detail="a number is used twice")
    return out


def _criteria(value: Any) -> list[dict[str, Any]]:
    return [
        {
            "grade_id": inputs.ident(row.get("grade_id"), "grade_criteria.grade_id"),
            "characteristic_no": inputs.optional_integer(
                row.get("characteristic_no"), "grade_criteria.characteristic_no"
            ),
            "criterion_fa": inputs.text(row.get("criterion_fa"), "grade_criteria.criterion_fa", 1000),
        }
        for row in inputs.rows(value, "grade_criteria", _CRITERION)
    ]


def _stored_criteria(r: QualitySpecRevision) -> list[dict[str, Any]]:
    rows = QualitySpecGradeCriterion.objects.filter(spec_revision=r).order_by("criterion_no")
    return [
        {
            "grade_id": k.grade_id,
            "characteristic_no": k.characteristic.characteristic_no if k.characteristic else None,
            "criterion_fa": k.criterion_fa,
        }
        for k in rows.select_related("characteristic")
    ]


def _write_content(
    c: Command,
    r: QualitySpecRevision,
    characteristics: list[dict[str, Any]] | None,
    criteria: list[dict[str, Any]] | None,
) -> None:
    """Replace the given parts. Criteria point to characteristics by number, so they are written again when
    the characteristics are replaced."""
    if characteristics is None and criteria is None:
        return
    if criteria is None:
        criteria = _stored_criteria(r)
    who = {"created_by_id": c.by, "updated_by_id": c.by}
    for grade_id in {k["grade_id"] for k in criteria}:
        inputs.exists(QualityGrade, grade_id)
    with db_guard(field="grade_criteria"):
        QualitySpecGradeCriterion.objects.filter(spec_revision=r).delete()
        if characteristics is not None:
            QualitySpecCharacteristic.objects.filter(spec_revision=r).delete()
            for row in characteristics:
                QualitySpecCharacteristic.objects.create(spec_revision=r, **who, **row)
        by_no = {x.characteristic_no: x for x in QualitySpecCharacteristic.objects.filter(spec_revision=r)}
        for i, k in enumerate(criteria, start=1):
            number = k["characteristic_no"]
            if number is not None and number not in by_no:
                refuse(R8.INVALID, field="grade_criteria.characteristic_no", detail="no such characteristic")
            QualitySpecGradeCriterion.objects.create(
                spec_revision=r,
                criterion_no=i,
                grade_id=k["grade_id"],
                characteristic=by_no[number] if number is not None else None,
                criterion_fa=k["criterion_fa"],
                **who,
            )


def _references(caller: Caller, given: Mapping[str, Any]) -> dict[str, Any]:
    """The header fields of a revision that are present in ``given``."""
    out: dict[str, Any] = {}
    if "change_reason" in given:
        out["change_reason"] = inputs.reason(given["change_reason"], "change_reason")
    if "sample_plan_revision_id" in given:
        pk = inputs.optional_ident(given["sample_plan_revision_id"], "sample_plan_revision_id")
        if pk is not None:
            inputs.exists(QualitySamplePlanRevision, pk)
        out["sample_plan_revision_id"] = pk
    if "source_document_revision_id" in given:
        name = "source_document_revision_id"
        out[name] = None if given[name] is None else inputs.file_of(caller, given[name], name).pk
    return out


def _check_criteria(r: QualitySpecRevision) -> None:
    """A product standard says what a grade is. A material standard says what is accepted (one factory
    standard per material): its characteristics; the list of material grades is open (DEC-019 Q2), so a grade
    criterion cannot be demanded from it. That one characteristic is enough is INTERIM (notes, section 34)."""
    if r.spec.subject == SubjectKind.MATERIAL:
        if not QualitySpecCharacteristic.objects.filter(spec_revision=r).exists():
            refuse(
                R8.SPEC_WITHOUT_CRITERIA,
                field="characteristics",
                detail="a material standard without a characteristic accepts nothing",
            )
        return
    if not QualitySpecGradeCriterion.objects.filter(spec_revision=r).exists():
        refuse(
            R8.SPEC_WITHOUT_CRITERIA,
            field="grade_criteria",
            detail="a standard without grade criteria grades nothing",
        )


def _locked(c: Command, revision_id: Any, expected: int | None) -> QualitySpecRevision:
    """The standard first, then its revision: every change of one standard runs one after the other."""
    pk = inputs.ident(revision_id, "quality_spec_revision_id")
    c.lock(QualitySpec, inputs.exists(QualitySpecRevision, pk).spec_id)
    return c.versioned(QualitySpecRevision, pk, expected)


def _approved(spec_id: Any) -> list[QualitySpecRevision]:
    """APPROVED revisions of a locked standard: the one in force, and one that starts later."""
    rows = QualitySpecRevision.objects.select_for_update().filter(spec_id=spec_id, status="APPROVED")
    return list(rows.order_by("revision_no"))


def _make_room(c: Command, old: QualitySpecRevision, start: Any, now: Any) -> None:
    """End ``old`` so that a new revision may start at ``start``. Windows never overlap (database)."""
    assert old.effective_from is not None  # CHECK of the table
    if old.effective_to is not None and old.effective_to <= now:  # over since then; only the state was behind
        values = {}
    elif old.effective_from >= start:  # it never comes into force
        values = {"effective_to": old.effective_from}
    elif start <= now:
        values = {"effective_to": start}
    else:
        if old.effective_to is None or old.effective_to > start:
            c.update(old, effective_to=start)
            _record(c, old, "set_window", "window_changed")
        return
    c.step(machines.SPEC_REVISION, old, "SUPERSEDED", **values)
    _record(c, old, "supersede", "superseded")


def _run_on(c: Command, before: QualitySpecRevision) -> None:
    """The successor of ``before`` never applies: its own planned end counts again, or none, but not beyond
    the start of the next approved revision (REV-1260)."""
    ends = [r.effective_from for r in _approved(before.spec_id) if r.revision_no > before.revision_no]
    end = min((e for e in [*ends, before.planned_effective_to] if e is not None), default=None)
    if end != before.effective_to:
        try:
            c.update(before, effective_to=end)
        except AleekhanError as exc:
            if [e.code for e in exc.errors] != [R8.SPEC_LEVEL_CONFLICT.value]:
                raise
            refuse(  # REV-1283
                R8.SPEC_LEVEL_CONFLICT,
                field="quality_spec_revision_id",
                detail="the revision before this one would run on into the period of a standard of the other "
                "level (for all products / for one product type) of this customer. First give the "
                "revision before it an end (retire it with effective_to), or retire "
                "the standard of the other level",
            )
        _record(c, before, "set_window", "window_changed")


# ------------------------------------------------------------------------------------------- commands
def create_spec(
    caller: Caller,
    *,
    code: Any,
    title_fa: Any,
    subject: Any,
    customer_id: Any = None,
    product_class_id: Any = None,
    material_id: Any = None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        kind = inputs.choice(subject, "subject", SubjectKind.values)
        customer = None
        if kind == SubjectKind.PRODUCT:  # DEC-019 Q3
            customer = inputs.exists(Customer, inputs.ident(customer_id, "customer_id"))
        elif customer_id is not None:  # module docstring
            refuse(
                R8.SUBJECT_REFERENCE_MISMATCH,
                field="customer_id",
                detail="a material standard belongs to the factory, not to a customer",
            )
        product_class = inputs.optional_ident(product_class_id, "product_class_id")
        material = inputs.optional_ident(material_id, "material_id")
        if (kind == SubjectKind.MATERIAL) != (material is not None) or (
            kind == SubjectKind.MATERIAL and product_class is not None
        ):
            refuse(
                R8.SUBJECT_REFERENCE_MISMATCH,
                field="subject",
                detail="a material standard names its material, a product standard at most a product type",
            )
        if product_class is not None:
            inputs.exists(ProductClass, product_class)
        if material is not None:
            inputs.exists(MaterialItem, material)
        s = c.create(
            QualitySpec,
            code=inputs.text(code, "code", 64),
            title_fa=inputs.text(title_fa, "title_fa", 200),
            subject=kind,
            customer=customer,
            product_class_id=product_class,
            material_id=material,
        )
        c.record(s, RES, "create", "created", payload={"id": str(s.pk)})
        return Outcome.of(s)

    return run("createQualitySpec", arguments, work)


def create_spec_revision(
    caller: Caller,
    quality_spec_id: Any,
    *,
    characteristics: Any,
    grade_criteria: Any,
    change_reason: Any,
    sample_plan_revision_id: Any = None,
    source_document_revision_id: Any = None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        content = _characteristics(characteristics), _criteria(grade_criteria)
        values = _references(caller, arguments)
        s = c.lock(QualitySpec, inputs.ident(quality_spec_id, "quality_spec_id"))
        last = QualitySpecRevision.objects.filter(spec=s).aggregate(n=Max("revision_no"))["n"]
        r = c.create(QualitySpecRevision, spec=s, revision_no=(last or 0) + 1, **values)
        _write_content(c, r, *content)
        return _record(c, r, "create", "drafted")

    return run("createQualitySpecRevision", arguments, work)


def update_spec_revision(
    caller: Caller,
    quality_spec_revision_id: Any,
    *,
    changes: Mapping[str, Any],
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Only while DRAFT. A given list replaces the whole list."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        lists = ("characteristics", "grade_criteria")
        headers = ("change_reason", "sample_plan_revision_id", "source_document_revision_id")
        new = inputs.changes(changes, (*headers, *lists))
        r = _locked(c, quality_spec_revision_id, expected_version)
        if r.status != "DRAFT":
            refuse(R8.SPEC_REVISION_IMMUTABLE, field="status", detail="a change is a new revision")
        c.update(r, **_references(caller, new))  # first: the editor is known before a row is removed
        _write_content(
            c,
            r,
            _characteristics(new["characteristics"]) if "characteristics" in new else None,
            _criteria(new["grade_criteria"]) if "grade_criteria" in new else None,
        )
        return _record(c, r, "update", "changed", changed=sorted(new))

    return run("updateQualitySpecRevision", arguments, work)


def submit_spec_revision(
    caller: Caller,
    quality_spec_revision_id: Any,
    *,
    note: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.note(note)
        r = _locked(c, quality_spec_revision_id, expected_version)
        _check_criteria(r)
        c.step(machines.SPEC_REVISION, r, "IN_REVIEW", submitted_by_id=c.by, submitted_at=Now())
        return _record(c, r, "submit", "submitted", memo)

    return run("submitQualitySpecRevision", arguments, work)


def approve_spec_revision(
    caller: Caller,
    quality_spec_revision_id: Any,
    *,
    note: Any,
    effective_from: Any = None,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Open (DEC-019 Q3 is decided). In force from ``effective_from``, now if not given; a past time is
    refused (P08-INV-02: never backwards). No gap: the revision in force before it stays APPROVED
    and in force until that time. A start now ends it at once (SUPERSEDED)."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        memo = inputs.note(note)
        start = inputs.optional_moment(effective_from, "effective_from")
        r = _locked(c, quality_spec_revision_id, expected_version)
        c.not_author(r, r.submitted_by_id, field="quality_spec_revision_id")
        machine = machines.SPEC_REVISION
        if not machine.can(r.status, "APPROVED"):
            refuse(R8.STATE_NOT_ALLOWED, field="status", detail="only a revision in review is approved")
        _check_criteria(r)
        now = db_now()
        start = start or now
        if start < now:
            refuse(R8.INVALID, field="effective_from", detail="a standard never applies backwards")
        for old in _approved(r.spec_id):
            if old.revision_no > r.revision_no:
                refuse(R8.REVISION_OLDER_THAN_APPROVED, field="quality_spec_revision_id")
            _make_room(c, old, start, now)
        c.step(
            machine,
            r,
            "APPROVED",
            decided_by_id=c.by,
            decided_at=Now(),
            decision_reason=memo,
            effective_from=start,
        )
        return _record(c, r, "approve", "approved", memo)

    return run("approveQualitySpecRevision", arguments, work)


def reject_spec_revision(
    caller: Caller,
    quality_spec_revision_id: Any,
    *,
    reason: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        why = inputs.reason(reason)
        r = _locked(c, quality_spec_revision_id, expected_version)
        c.not_author(r, r.submitted_by_id, field="quality_spec_revision_id")
        c.step(
            machines.SPEC_REVISION, r, "REJECTED", decided_by_id=c.by, decided_at=Now(), decision_reason=why
        )
        return _record(c, r, "reject", "rejected", why)

    return run("rejectQualitySpecRevision", arguments, work)


def retire_spec_revision(
    caller: Caller,
    quality_spec_revision_id: Any,
    *,
    reason: Any,
    effective_to: Any = None,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """In force: it ends now, and the customer has no standard until a scheduled one starts, so his products
    are not graded. Not started yet: it never applies, and the revision before it keeps running.

    With a later ``effective_to`` it stays APPROVED and in force until then. So a customer moves from one
    standard for all products to one per product type (or back) without a gap (REV-1245): first the end of
    the old one, then the approval of the new ones with this time as their start."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        why = inputs.reason(reason)
        planned = inputs.optional_moment(effective_to, "effective_to")
        r = _locked(c, quality_spec_revision_id, expected_version)
        c.not_author(r, r.submitted_by_id, field="quality_spec_revision_id")
        now, end = db_now(), r.effective_to
        if r.status != "APPROVED" or r.effective_from is None:
            refuse(R8.STATE_NOT_ALLOWED, field="status", detail="an approved revision is retired")
        if planned is not None:
            if end is not None and end <= now:
                refuse(R8.STATE_NOT_ALLOWED, field="status", detail="the revision is over")
            if planned <= max(now, r.effective_from):
                refuse(R8.INVALID, field="effective_to", detail="a planned end lies ahead, after the start")
            c.update(r, effective_to=planned, planned_effective_to=planned)
            return _record(c, r, "set_window", "window_changed", why)
        if r.effective_from > now:
            last = r.effective_from
        else:
            last = end if end is not None and end < now else now
        c.step(machines.SPEC_REVISION, r, "RETIRED", effective_to=last)
        if r.effective_from > now:
            for before in _approved(r.spec_id):
                if before.effective_to == r.effective_from:
                    _run_on(c, before)
        return _record(c, r, "retire", "retired", why)

    return run("retireQualitySpecRevision", arguments, work)


# ------------------------------------------------------------------------------------------- read
def _in_force(*scope: Q, **of: Any) -> QuerySet[QualitySpecRevision]:
    now = db_now()
    return QualitySpecRevision.objects.filter(
        Q(effective_to__isnull=True) | Q(effective_to__gt=now),
        *scope,
        status="APPROVED",
        effective_from__lte=now,
        **of,
    )


def of_material(material_id: uuid.UUID) -> QualitySpecRevision | None:
    """The one factory standard of the material (employer, 2026-12-23 04:32 UTC) that is in force now. The
    database keeps one per material and one window at a time. No permission: for commands of this package."""
    return _in_force(spec__material_id=material_id, spec__subject=SubjectKind.MATERIAL).first()


def approved_material_standard(caller: Caller, *, material_id: Any) -> QualitySpecRevision:
    authorize(caller, READ)
    found = of_material(inputs.ident(material_id, "material_id"))
    if found is None:
        refuse(
            R8.NO_APPROVED_SPEC, field="material_id", detail="this material has no approved standard in force"
        )
    return found


def product_standard_in_force(serial: Serial) -> bool:
    """Has the customer of this serial an approved product standard for it now? Which revision a running order
    uses is DEC-019 Q5 (open), so this says only that there is one to name. No permission: for commands of
    this package."""
    kind = serial.style_revision.style.product.product_type_id
    scope = Q(spec__product_class__isnull=True) | Q(spec__product_class_id=kind)
    return _in_force(scope, spec__customer_id=serial.customer_id, spec__subject=SubjectKind.PRODUCT).exists()


def approved_standard(
    caller: Caller, *, customer_id: Any, product_class_id: Any = None
) -> QualitySpecRevision:
    """The approved product standard of this customer that is in force now: the one for all his products or
    the one of the given product type. Nothing else is ever used instead (DEC-019 Q3)."""
    authorize(caller, READ)
    customer = inputs.ident(customer_id, "customer_id")
    product_type = inputs.optional_ident(product_class_id, "product_class_id")
    scope = Q(spec__product_class__isnull=True)
    if product_type is not None:
        scope |= Q(spec__product_class_id=product_type)
    found = list(_in_force(scope, spec__customer_id=customer, spec__subject=SubjectKind.PRODUCT)[:2])
    if not found:
        refuse(
            R8.NO_APPROVED_SPEC,
            field="customer_id",
            detail="this customer has no approved standard for the product; there is no other one to use",
        )
    if len(found) > 1:
        refuse(R8.SPEC_AMBIGUOUS, field="customer_id")
    return found[0]
