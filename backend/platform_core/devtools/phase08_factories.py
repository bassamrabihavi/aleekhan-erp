"""Synthetic PHASE_08 builders (08.2, work-ahead). Every value here is SYNTHETIC and labelled «محیط آزمایشی
— داده ساختگی»: no real criterion, limit, defect, sample size, severity rule, lot or serial. The product
grade codes A+ > A > B > C are the decided ones (DEC-019 Q2); every other code starts with ``SYN``.

The builders write rows directly (use cases, permissions, audit and outbox are the 08.3 engine). They take
the steps in the order the triggers ask for: the case first, then its actions; evidence before the step that
needs it. :func:`seed_quality_core` runs the whole path once (also as the app role,
``ops/db/roles_check.sh``)."""

from __future__ import annotations

import hashlib
import secrets
import time
from datetime import UTC, datetime, timedelta
from importlib import import_module
from typing import Any

from django.apps import apps
from django.db import connection
from django.db.models.functions import Now

from platform_core.documents import storage
from platform_core.documents.models import DocumentRevision
from platform_core.identity.models import Permission, Role, RolePermission, User
from platform_core.product_identity.models import Serial
from platform_core.quality.models import (
    QualityCapaAction,
    QualityCapaCheck,
    QualityDefect,
    QualityDefectReport,
    QualityDeviationPermit,
    QualityDeviationPermitApproval,
    QualityGrade,
    QualityNcr,
    QualityNcrEvidence,
    QualityNcrTransition,
    QualitySamplePlan,
    QualitySamplePlanRevision,
    QualitySpec,
    QualitySpecCharacteristic,
    QualitySpecGradeCriterion,
    QualitySpecRevision,
)

from . import phase02_factories as f2
from . import phase05_factories as f5
from .phase01_factories import SYN, document, revision, stored_object, user

T0 = datetime(2030, 5, 1, 8, 0, tzinfo=UTC)  # synthetic clock, never a factory date
T1 = datetime(2030, 6, 1, 8, 0, tzinfo=UTC)
DECIDED_PRODUCT_GRADES = {"A+": 1, "A": 2, "B": 3, "C": 4}  # DEC-019 Q2 (employer, 2026-12-22 17:30 UTC)
NOTE = f"یادداشت ساختگی {SYN}"


def _n() -> str:
    return secrets.token_hex(4)


def ensure_phase08_catalogue() -> None:
    """After a transactional flush: the permission matrices of the quality core (frozen values). Call
    after ``ensure_phase06_catalogue`` (re-used roles move on from 6.0)."""
    from .phase03_factories import _ensure_matrix_v30

    matrix = import_module("platform_core.migrations.0803_phase08_matrix_v80")
    if not Permission.objects.filter(action__in=list(matrix.PERMISSIONS)).exists():
        _ensure_matrix_v30(matrix)
        with (
            connection.cursor() as cur
        ):  # test DB owner: the cells of earlier phases that this matrix changes
            cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
            try:
                for (code, action), cap in matrix.EXTRA_GRANTS.items():
                    RolePermission.objects.create(
                        role=Role.objects.get(code=code),
                        permission_id=action,
                        grant_mode="SCOPE",
                        max_sensitivity=cap,
                    )
                for code, action in matrix.TAKEN:
                    RolePermission.objects.filter(role__code=code, permission_id=action).delete()
                cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
            finally:
                cur.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    later = import_module("platform_core.migrations.0808_phase08_matrix_v81")
    if not Permission.objects.filter(action__in=list(later.PERMISSIONS)).exists():
        _ensure_matrix_v30(later)
    reads = import_module("platform_core.migrations.0811_phase08_matrix_v82")
    moved = Role.objects.filter(code__in=list(reads.PREVIOUS_VERSIONS))
    if moved.exclude(matrix_version=reads.MATRIX_VERSION).exists():
        with connection.schema_editor() as editor:
            reads.seed(apps, editor)


def step(obj: Any, by: User, state: str, **cols: Any) -> Any:
    """One transition as a single UPDATE (``state`` or ``status`` column, ``updated_by`` = the actor)."""
    model = type(obj)
    col = "state" if any(f.name == "state" for f in model._meta.fields) else "status"
    model.objects.filter(pk=obj.pk).update(**{col: state, "updated_by": by, **cols})
    obj.refresh_from_db()
    return obj


def clean_file(by: User, *, clean: bool = True, data: bytes | None = None, **doc: Any) -> DocumentRevision:
    """A synthetic PDF revision; CLEAN by the synthetic scanner unless ``clean=False`` (SEC-03). ``data``:
    bytes that are really stored (needs a storage root)."""
    if data is None:
        obj = stored_object(sha256=hashlib.sha256(secrets.token_bytes(16)).hexdigest())
    else:
        key = storage.new_storage_key()
        ref, digest = storage.write(key, data), hashlib.sha256(data).hexdigest()
        obj = stored_object(storage_key=key, key_ref=ref, size=len(data), sha256=digest)
    rev = revision(document(by, **doc), by, obj=obj)
    if clean:
        DocumentRevision.objects.filter(pk=rev.pk).update(
            scan_status="CLEAN", scanned_at=Now(), scanner_version="syn-scanner"
        )
        rev.refresh_from_db()
    return rev


def file_for(
    record: QualityNcr | QualityDeviationPermit, *, sensitivity: str = "S2", **kw: Any
) -> DocumentRevision:
    """A CLEAN file that somebody of the documents module registered for this record (REV-1280)."""
    kind = "quality_ncr" if isinstance(record, QualityNcr) else "quality_deviation_permit"
    return clean_file(
        user(), sensitivity=sensitivity, owner_entity_type=kind, owner_entity_id=str(record.pk), **kw
    )


# ------------------------------------------------------------------------------------------- catalogues
def grade(code: str | None = None, *, maker: User | None = None, **over: Any) -> QualityGrade:
    """A PROPOSED grade; a decided product code gets its decided rank."""
    code = code or f"SYN-{_n()}"
    data: dict[str, Any] = {
        "code": code,
        "name_fa": f"گرید ساختگی {SYN}",
        "applies_to": "PRODUCT",
        "created_by": maker or user(),
    }
    data.update(over)
    if data["applies_to"] == "PRODUCT":
        data.setdefault("rank", DECIDED_PRODUCT_GRADES.get(code))
    return QualityGrade.objects.create(**data)


def approve_code(obj: Any, by: User | None = None) -> Any:
    by = by or user()
    return step(obj, by, "APPROVED", approved_by=by, approved_at=Now())


def product_grades() -> dict[str, QualityGrade]:
    """The four decided product grades, each approved by a second person."""
    return {c: approve_code(grade(c)) for c in DECIDED_PRODUCT_GRADES}


def defect(*, approved: bool = True, **over: Any) -> QualityDefect:
    data: dict[str, Any] = {
        "code": f"SYN-{_n()}",
        "name_fa": f"عیب ساختگی {SYN}",
        "applies_to": "BOTH",
        "severity": "MINOR",
        "created_by": user(),
    }
    data.update(over)
    d = QualityDefect.objects.create(**data)
    return approve_code(d) if approved else d


# ------------------------------------------------------------------------------------------- standards
def spec(**over: Any) -> QualitySpec:
    data: dict[str, Any] = {
        "code": f"SYN-QS-{_n()}",
        "title_fa": f"استاندارد ساختگی {SYN}",
        "subject": "PRODUCT",
        "created_by": user(),
    }
    data.update(over)
    if "customer" not in data and data["subject"] == "PRODUCT":  # a material standard has none
        data["customer"] = f2.customer()
    return QualitySpec.objects.create(**data)


def spec_revision(sp: QualitySpec | None = None, no: int = 1, **over: Any) -> QualitySpecRevision:
    sp = sp or spec()
    data: dict[str, Any] = {
        "spec": sp,
        "revision_no": no,
        "change_reason": f"ساختگی {SYN}",
        "created_by": user(),
    }
    data.update(over)
    return QualitySpecRevision.objects.create(**data)


def characteristic(rev: QualitySpecRevision, no: int = 1, **over: Any) -> QualitySpecCharacteristic:
    data: dict[str, Any] = {
        "spec_revision": rev,
        "characteristic_no": no,
        "name_fa": f"مشخصه ساختگی {SYN}",
        "kind": "VISUAL",
        "created_by": rev.created_by,
    }
    data.update(over)
    return QualitySpecCharacteristic.objects.create(**data)


def criterion(
    rev: QualitySpecRevision, gr: QualityGrade, no: int = 1, **over: Any
) -> QualitySpecGradeCriterion:
    data: dict[str, Any] = {
        "spec_revision": rev,
        "criterion_no": no,
        "grade": gr,
        "criterion_fa": f"معیار ساختگی {SYN}",
        "created_by": rev.created_by,
    }
    data.update(over)
    return QualitySpecGradeCriterion.objects.create(**data)


def sample_plan_revision(plan: QualitySamplePlan | None = None, no: int = 1, **over: Any) -> Any:
    plan = plan or QualitySamplePlan.objects.create(
        code=f"SYN-SP-{_n()}", title_fa=f"طرح نمونه‌برداری ساختگی {SYN}", created_by=user()
    )
    data: dict[str, Any] = {
        "sample_plan": plan,
        "revision_no": no,
        "method": "TABLE",
        "source_reference_fa": f"ساختگی {SYN}",
        "change_reason": f"ساختگی {SYN}",
        "created_by": user(),
    }
    data.update(over)
    return QualitySamplePlanRevision.objects.create(**data)


def submit(rev: Any, by: User | None = None) -> Any:
    by = by or user()
    state = "SUBMITTED" if isinstance(rev, QualityDeviationPermit) else "IN_REVIEW"
    return step(rev, by, state, submitted_by=by, submitted_at=Now())


def approve_revision(rev: Any, by: User | None = None, **cols: Any) -> Any:
    """A standard is in force from now unless ``effective_from`` says otherwise."""
    by = by or user()
    if isinstance(rev, QualitySpecRevision):
        cols.setdefault("effective_from", Now())
    return step(rev, by, "APPROVED", decided_by=by, decided_at=Now(), **cols)


def end_revision(rev: Any, state: str, by: User | None = None) -> Any:
    """SUPERSEDED / RETIRED; the window of a standard ends now."""
    cols = {"effective_to": Now()} if isinstance(rev, QualitySpecRevision) else {}
    return step(rev, by or user(), state, **cols)


def usable_standard(serial: Serial) -> QualitySpecRevision:
    """The APPROVED standard of the customer of the serial (made once per customer)."""
    of_customer = {"spec__customer": serial.customer, "spec__subject": "PRODUCT", "status": "APPROVED"}
    found = QualitySpecRevision.objects.filter(**of_customer).first()
    return found or approve_revision(submit(spec_revision(spec(customer=serial.customer))))


# ------------------------------------------------------------------------------------------- NCR / CAPA
def a_serial(required: str | None = None) -> Serial:
    """``required``: the text of the grade that its order asks for."""
    lines, _style = f5.confirmed_lines(1, required_quality_requirement=required)
    ser: Serial = lines[0].serial
    return ser


def ncr(
    serial: Serial | None = None, *, by: User | None = None, no_subject: bool = False, **over: Any
) -> QualityNcr:
    data: dict[str, Any] = {
        "ncr_no": f"SYN-NCR-{_n()}",
        "subject_kind": "SERIAL",
        "severity": "MINOR",
        "title_fa": f"مورد ساختگی {SYN}",
        "description_fa": f"شرح ساختگی {SYN}",
        "created_by": by or user(),
    }
    data.update(over)
    if serial is not None:
        data["serial"] = serial
    elif data["subject_kind"] == "SERIAL" and not no_subject:
        data["serial"] = a_serial()
    return QualityNcr.objects.create(**data)


def contain(case: QualityNcr, by: User | None = None, **over: Any) -> QualityNcr:
    by = by or user()
    data: dict[str, Any] = {
        "containment_note": NOTE,
        "no_hold_reason": NOTE,
        "contained_by": by,
        "contained_at": Now(),
    }
    data.update(over)
    return step(case, by, "CONTAINED", **data)  # type: ignore[no-any-return]


def investigate(case: QualityNcr, by: User | None = None) -> QualityNcr:
    by = by or user()
    return step(  # type: ignore[no-any-return]
        case, by, "INVESTIGATED", root_cause_fa=NOTE, investigated_by=by, investigated_at=Now()
    )


def investigated(**over: Any) -> QualityNcr:
    return investigate(contain(ncr(**over)))


def action(
    case: QualityNcr, no: int = 1, *, owner: User | None = None, by: User | None = None, **over: Any
) -> QualityCapaAction:
    data: dict[str, Any] = {
        "ncr": case,
        "action_no": no,
        "kind": "CORRECTIVE",
        "description_fa": f"اقدام ساختگی {SYN}",
        "owner": owner or user(),
        "created_by": by or user(),
    }
    data.update(over)
    return QualityCapaAction.objects.create(**data)


def approve_plan(case: QualityNcr, by: User | None = None) -> QualityNcr:
    """The case first, then every PLANNED action, by the same person (one transaction)."""
    by = by or user()
    step(case, by, "ACTION_APPROVED", action_plan_approved_by=by, action_plan_approved_at=Now())
    for a in QualityCapaAction.objects.filter(ncr=case, state="PLANNED"):
        step(a, by, "APPROVED", approved_by=by, approved_at=Now())
    return case


def back_to_analysis(case: QualityNcr, by: User | None = None) -> QualityNcr:
    return step(  # type: ignore[no-any-return]
        case, by or user(), "INVESTIGATED", action_plan_approved_by=None, action_plan_approved_at=None
    )


def evidence(case: QualityNcr, stage: str = "GENERAL", **over: Any) -> QualityNcrEvidence:
    by = user()
    data: dict[str, Any] = {"ncr": case, "stage": stage, "added_by": by}
    data.update(over)
    if "document_revision" not in data:
        data["document_revision"] = clean_file(by)
    return QualityNcrEvidence.objects.create(**data)


def complete(act: QualityCapaAction, by: User | None = None) -> QualityCapaAction:
    by = by or act.owner
    evidence(act.ncr, "ACTION_COMPLETION", capa_action=act)
    return step(  # type: ignore[no-any-return]
        act, by, "DONE", completed_by=by, completed_at=Now(), completion_note=NOTE
    )


def check(act: QualityCapaAction, result: str = "EFFECTIVE", by: User | None = None) -> QualityCapaAction:
    by = by or user()
    chk = QualityCapaCheck.objects.create(capa_action=act, result=result, note=NOTE, checked_by=by)
    evidence(act.ncr, "EFFECTIVENESS", capa_check=chk)
    return step(act, by, result)  # type: ignore[no-any-return]


def cancel(act: QualityCapaAction, by: User | None = None) -> QualityCapaAction:
    by = by or user()
    return step(  # type: ignore[no-any-return]
        act, by, "CANCELLED", cancelled_by=by, cancelled_at=Now(), cancel_reason=NOTE
    )


def verify(case: QualityNcr, by: User | None = None, *, with_evidence: bool = True) -> QualityNcr:
    by = by or user()
    if with_evidence:
        evidence(case, "VERIFICATION")
    return step(  # type: ignore[no-any-return]
        case, by, "VERIFIED", verified_by=by, verified_at=Now(), verification_note=NOTE
    )


def close(case: QualityNcr, by: User | None = None, *, with_evidence: bool = True) -> QualityNcr:
    by = by or user()
    if with_evidence:
        evidence(case, "CLOSURE")
    return step(  # type: ignore[no-any-return]
        case, by, "CLOSED", closed_by=by, closed_at=Now(), closure_note=NOTE
    )


def defect_report(**over: Any) -> QualityDefectReport:
    data: dict[str, Any] = {"description_fa": f"گزارش ساختگی {SYN}", "created_by": user()}
    data.update(over)
    return QualityDefectReport.objects.create(**data)


# ------------------------------------------------------------------------------------------- permit
def permit(
    required: QualityGrade | None = None, accepted: QualityGrade | None = None, **over: Any
) -> QualityDeviationPermit:
    data: dict[str, Any] = {
        "permit_no": f"SYN-DP-{_n()}",
        "kind": "GRADE_DIFFERENCE" if required else "APPEARANCE_CHANGE",
        "required_grade": required,
        "accepted_grade": accepted,
        "quantity": 5,
        "unit_id": "PIECE",
        "valid_from": T0,
        "valid_to": T1,
        "justification_fa": f"دلیل ساختگی {SYN}",
        "created_by": user(),
    }
    data.update(over)
    if "serial" not in data:
        data["serial"] = a_serial(required.code if required else None)
    if required and "customer_consent_document_revision" not in data:
        data["customer_consent_document_revision"] = clean_file(data["created_by"])
    if "spec_revision" not in data and "technical_package" not in data:
        data["spec_revision"] = usable_standard(data["serial"])
    return QualityDeviationPermit.objects.create(**data)


def approval(
    dp: QualityDeviationPermit, capacity: str = "QA", by: User | None = None
) -> QualityDeviationPermitApproval:
    return QualityDeviationPermitApproval.objects.create(
        permit=dp, capacity=capacity, note=NOTE, approved_by=by or user()
    )


def permit_past_its_window(required: QualityGrade | None = None, accepted: QualityGrade | None = None) -> Any:
    """APPROVED inside its (very short) window, which is over when this returns."""
    now = datetime.now(UTC)
    dp = approve_permit(
        submit(
            permit(
                required, accepted, valid_from=now - timedelta(days=1), valid_to=now + timedelta(seconds=1.5)
            )
        )
    )
    time.sleep(max(0.0, (dp.valid_to - datetime.now(UTC)).total_seconds() + 0.05))
    return dp


def approve_permit(dp: QualityDeviationPermit) -> QualityDeviationPermit:
    """A lower grade needs quality and commercial, two people (DEC-019 Q6)."""
    by = approval(dp).approved_by
    if dp.kind == "GRADE_DIFFERENCE":
        by = approval(dp, "COMMERCIAL").approved_by
    return step(dp, by, "APPROVED", approved_at=Now())  # type: ignore[no-any-return]


def seed_quality_core() -> dict[str, int]:
    """The whole path once: grades, an approved sampling plan and standard, a case whose first action fails
    and is answered by a second one, a permit for a lower grade. Returns counts only."""
    grades = product_grades()
    plan = approve_revision(submit(sample_plan_revision()))
    rev = spec_revision(sample_plan_revision=plan)
    characteristic(rev)
    criterion(rev, grades["A+"])
    approve_revision(submit(rev))

    case = investigated()
    first = action(case)
    approve_plan(case)
    first.refresh_from_db()
    check(complete(first), "NOT_EFFECTIVE")
    back_to_analysis(case)
    second = action(case, 2, supersedes=first)
    approve_plan(case)
    second.refresh_from_db()
    check(complete(second))
    close(verify(case))

    approve_permit(submit(permit(grades["A+"], grades["A"])))
    return {
        "closed_cases": QualityNcr.objects.filter(state="CLOSED").count(),
        "history_rows": QualityNcrTransition.objects.filter(ncr=case).count(),
        "approved_permits": QualityDeviationPermit.objects.filter(state="APPROVED").count(),
    }
