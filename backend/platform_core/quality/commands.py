"""How every PHASE_08 command runs (08.3). A service function collects its own arguments and hands the work
to :func:`run`, which always does the same steps in the same order:

1. permission through the existing policy (403 / 404, 401 without fresh MFA). Who holds which
   permission: the matrix migration (N8-1);
2. rule gate of the operation (409 ``RULE_NOT_APPROVED`` naming the decision);
3. one unit of work: audit chain lock first, then row locks, audit rows, outbox events, all or nothing;
4. idempotency on the **full** argument list: ``run`` receives ``locals()`` of the service function, so no
   argument can be forgotten. Same key and arguments = the stored answer, other arguments = 422. The claim and
   its answer are written in the same transaction as the work, so a refused command leaves no trace and the
   key can be used again. The key is stored under a derived id: the API layer keeps the same HTTP key for its
   own response, and both live in ``platform_idempotency_record`` (24 h, engine default);
5. ``If-Match``: :meth:`Command.versioned` locks the row and compares ``row_version`` (428 / 412).

Lock order: agreed with PHASE_07 / 09 as work order, work batch, QC release record, deviation permit, stock
balance (P08-INV-27); :data:`LOCK_RANK` keeps it, with the quality rows in one order (case before action,
header before revision), and refuses a step backwards as a programming error. :meth:`Command.goods` takes the
first two exactly as Production does, so a call into Production inside the command never waits for a lock out
of order.

Isolation is READ COMMITTED (project default): after a lock wait the newest committed row is read.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from decimal import Decimal
from functools import lru_cache
from typing import Any, Final

from django.db import IntegrityError, connection, models, transaction

from platform_core.authz.policy import Caller, RecordScope, require_permission
from platform_core.documents.service import ReceivedFile
from platform_core.engine.dbrules import db_rules
from platform_core.engine.errors import (
    EngineContractError,
    IdempotencyKeyRequired,
    PreconditionRequired,
)
from platform_core.engine.idempotency import StoredResponse, begin, complete, request_hash
from platform_core.engine.state import StateMachine
from platform_core.engine.uow import NothingToDo, UnitOfWork, unit_of_work_or_nothing
from platform_core.engineering.common import record
from platform_core.product_identity.usecase import authorize, check_version
from platform_core.product_identity.usecase import lock as lock_row
from platform_core.production.models import WorkBatch, WorkOrder

from . import gates, inputs
from .lot_models import QualityLotInspection
from .models import (
    QualityCapaAction,
    QualityDefect,
    QualityDefectReport,
    QualityDeviationPermit,
    QualityGrade,
    QualityNcr,
    QualitySamplePlan,
    QualitySamplePlanRevision,
    QualitySpec,
    QualitySpecRevision,
)
from .product_models import (
    QualityBlockedGoodsDisposition,
    QualityInspection,
    QualityProductHold,
    QualityReleaseRecord,
    QualityReturnNotice,
    QualityReturnReinspection,
)
from .refusals import R8, error, refuse

_KEY_NAMESPACE: Final = uuid.UUID("6f0a3a52-7a0e-5f0c-9d3b-08030803aa01")
_NOT_PAYLOAD: Final = ("caller", "idempotency_key", "request_id")
# operation (contract operationId) -> permission (contract x-aleekhan-permission)
PERMISSION: Final[Mapping[str, str]] = {
    "proposeQualityGrade": "quality.grade.manage",
    "approveQualityGrade": "quality.grade.approve",
    "retireQualityGrade": "quality.grade.approve",
    "createQualitySpec": "quality.spec.manage",
    "createQualitySpecRevision": "quality.spec.manage",
    "updateQualitySpecRevision": "quality.spec.manage",
    "submitQualitySpecRevision": "quality.spec.manage",
    "approveQualitySpecRevision": "quality.spec.approve",
    "rejectQualitySpecRevision": "quality.spec.approve",
    "retireQualitySpecRevision": "quality.spec.approve",
    "createSamplePlan": "quality.sample_plan.manage",
    "createSamplePlanRevision": "quality.sample_plan.manage",
    "updateSamplePlanRevision": "quality.sample_plan.manage",
    "submitSamplePlanRevision": "quality.sample_plan.manage",
    "approveSamplePlanRevision": "quality.sample_plan.approve",
    "rejectSamplePlanRevision": "quality.sample_plan.approve",
    "proposeDefectCode": "quality.defect.manage",
    "updateDefectCode": "quality.defect.manage",
    "approveDefectCode": "quality.defect.approve",
    "retireDefectCode": "quality.defect.approve",
    "createDefectReport": "quality.defect_report.create",
    "triageDefectReport": "quality.defect_report.triage",
    "createNcr": "quality.ncr.create",
    "updateNcr": "quality.ncr.manage",
    "containNcr": "quality.ncr.manage",
    "investigateNcr": "quality.ncr.manage",
    "approveNcrAction": "quality.ncr.approve_action",
    "verifyNcr": "quality.ncr.verify",
    "closeNcr": "quality.ncr.close",
    "createCapaAction": "quality.capa.manage",
    "updateCapaAction": "quality.capa.manage",
    "cancelCapaAction": "quality.capa.manage",
    "cancelApprovedCapaAction": "quality.ncr.approve_action",
    "completeCapaAction": "quality.capa.complete",
    "recordCapaEffectiveness": "quality.capa.verify_effectiveness",
    "createDeviationPermit": "quality.deviation.request",
    "updateDeviationPermit": "quality.deviation.request",
    "submitDeviationPermit": "quality.deviation.request",
    "approveDeviationPermit": "quality.deviation.approve",
    "rejectDeviationPermit": "quality.deviation.approve",
    "revokeDeviationPermit": "quality.deviation.revoke",
    # product part and material lots: matrix 8.1 (0808)
    "startProductInspection": "quality.inspection.record",
    "startReturnInspection": "quality.inspection.record",
    "startIncomingInspection": "quality.inspection.record",
    "recordInspectionMeasurement": "quality.inspection.record",
    "recordInspectionDefect": "quality.inspection.record",
    "attachInspectionEvidence": "quality.inspection.record",
    "submitInspection": "quality.inspection.record",
    "cancelInspection": "quality.inspection.record",
    "proposeActualGrades": "quality.actual_grade.propose",
    "decideQcDisposition": "quality.qc_disposition.decide",
    "reverseQcDisposition": "quality.qc_disposition.reverse",
    "withdrawReleaseRecord": "quality.release_record.withdraw",
    "correctReleaseRecord": "quality.release_record.correct",
    "applyProductHold": "quality.product_hold.apply",
    "releaseProductHold": "quality.product_hold.release",
    "decideReturnDisposition": "quality.qc_disposition.decide",
    "decideBlockedGoods": "quality.qc_disposition.decide",
    "endBlockedGoodsDisposition": "quality.qc_disposition.decide",
    "decideIncomingInspection": "quality.incoming_inspection.decide",
    # files of the own records (DEC-169)
    "uploadNcrFile": "quality.evidence.upload",
    "uploadDeviationPermitFile": "quality.evidence.upload",
    "uploadInspectionFile": "quality.evidence.upload",
    "uploadDispositionFile": "quality.evidence.upload",
    "uploadReleaseRecordFile": "quality.evidence.upload",
    "uploadProductHoldFile": "quality.evidence.upload",
}
LOCK_RANK: Final[Mapping[type[models.Model], int]] = {
    QualityGrade: 10,
    QualityDefect: 11,
    QualitySamplePlan: 12,
    QualitySamplePlanRevision: 13,
    QualitySpec: 14,
    QualitySpecRevision: 15,
    QualityNcr: 20,
    QualityCapaAction: 21,
    QualityDefectReport: 22,
    # after the hold and the lot of the warehouse, which its own functions lock
    QualityLotInspection: 23,
    # P08-INV-27: work order, all its batches, QC release record, deviation permit (then the stock of
    # PHASE_09). The rows of an inspection or a return stand between the batches and the release record.
    WorkOrder: 23,
    WorkBatch: 24,
    QualityReturnNotice: 25,
    QualityReturnReinspection: 26,
    QualityInspection: 27,
    QualityReleaseRecord: 28,
    QualityProductHold: 29,
    QualityDeviationPermit: 30,
    QualityBlockedGoodsDisposition: 31,
}
# rule name of the 08.2 guards -> reason; any other named rule goes through ``engine.dbrules``
_DB_RULES: Final[tuple[tuple[str, R8], ...]] = (
    ("uq_quality_grade_code", R8.CODE_ALREADY_EXISTS),
    ("uq_quality_defect_code", R8.CODE_ALREADY_EXISTS),
    ("uq_quality_sample_plan_code", R8.CODE_ALREADY_EXISTS),
    ("uq_quality_spec_code", R8.CODE_ALREADY_EXISTS),
    ("uq_quality_spec_product_scope", R8.SPEC_SCOPE_ALREADY_EXISTS),
    ("uq_quality_spec_material_scope", R8.SPEC_SCOPE_ALREADY_EXISTS),
    ("ex_quality_sample_plan_rule_range", R8.SAMPLE_RANGES_OVERLAP),
    ("ck_quality_spec_product_type", R8.SUBJECT_REFERENCE_MISMATCH),
    ("ck_quality_spec_customer_by_subject", R8.SUBJECT_REFERENCE_MISMATCH),
    ("ck_quality_spec_grade_criterion_grade_subject", R8.SUBJECT_REFERENCE_MISMATCH),
    ("ck_quality_spec_characteristic_limit_order", R8.LIMITS_NOT_ORDERED),
    ("ck_quality_spec_revision_one_level", R8.SPEC_LEVEL_CONFLICT),
    ("ck_quality_grade_decided_not_retired", R8.GRADE_IS_DECIDED),
    ("ck_quality_grade_not_in_use", R8.GRADE_IN_USE),
    ("ck_quality_spec_revision_sample_plan_approved", R8.SAMPLE_PLAN_NOT_APPROVED),
    ("ck_quality_spec_revision_grades_approved", R8.GRADE_NOT_APPROVED),
    ("ck_quality_ncr_defect_approved", R8.DEFECT_CODE_NOT_APPROVED),
    ("ck_quality_ncr_hold_active_same_lot", R8.LOT_HOLD_NOT_ACTIVE),
    ("_decided_by_editor", R8.APPROVER_IS_MAKER),
    ("ex_quality_spec_revision_in_force", R8.VALIDITY_WINDOW_INVALID),
    ("ck_quality_ncr_defect_subject", R8.SUBJECT_REFERENCE_MISMATCH),
    ("ck_quality_deviation_permit_standard_usable", R8.NO_APPROVED_SPEC),
    ("ck_quality_deviation_permit_window_open", R8.DEVIATION_NOT_VALID),
    ("ck_quality_deviation_permit_consent", R8.DEVIATION_CONSENT_MISSING),
    ("ck_quality_deviation_permit_two_approvers", R8.DEVIATION_APPROVAL_MISSING),
    ("ck_quality_deviation_permit_approval_two_people", R8.APPROVER_ALREADY_APPROVED),
    ("ck_quality_ncr_hold_released", R8.NCR_HOLD_STILL_ACTIVE),
    ("ck_quality_ncr_decided_by_outsider", R8.VERIFIER_WORKED_ON_CASE),
    ("ck_quality_capa_check_by_outsider", R8.VERIFIER_WORKED_ON_CASE),
    # product part (0805)
    ("uq_quality_inspection_one_open", R8.INSPECTION_ALREADY_OPEN),
    ("ck_quality_inspection_standard_in_force", R8.NO_APPROVED_SPEC),
    ("ck_quality_inspection_quantity", R8.INSPECTED_QUANTITY_INVALID),
    ("ck_quality_measurement_draft_only", R8.INSPECTION_NOT_DRAFT),
    ("ck_quality_inspection_defect_draft_only", R8.INSPECTION_NOT_DRAFT),
    ("ck_quality_product_evidence_draft_only", R8.INSPECTION_NOT_DRAFT),
    ("ck_quality_inspection_defect_code", R8.DEFECT_CODE_NOT_APPROVED),
    ("ck_quality_disposition_line_defect", R8.DEFECT_CODE_NOT_APPROVED),
    ("ck_quality_return_disposition_part_defect", R8.DEFECT_CODE_NOT_APPROVED),
    ("ck_quality_blocked_goods_disposition_defect", R8.DEFECT_CODE_NOT_APPROVED),
    ("ck_quality_grade_result_standard", R8.NO_APPROVED_SPEC),
    ("ck_quality_grade_result_values_complete", R8.MEASUREMENTS_INCOMPLETE),
    ("ck_quality_grade_result_conforming", R8.MEASUREMENT_OUTSIDE_LIMITS),
    ("ck_quality_grade_result_quantity", R8.QUANTITY_SUM_MISMATCH),
    ("ck_quality_grade_result_final_gate", R8.QUALITY_GATE_NOT_FINAL),
    ("ck_quality_disposition_line_case", R8.NCR_REQUIRED),
    ("ck_quality_return_disposition_case", R8.NCR_REQUIRED),
    ("ck_quality_return_disposition_part_case", R8.NCR_REQUIRED),
    ("ck_quality_blocked_goods_disposition_case", R8.NCR_REQUIRED),
    ("ck_quality_lot_inspection_case", R8.NCR_REQUIRED),
    ("ck_quality_disposition_line_quantity", R8.DISPOSITION_EXCEEDS_UNDECIDED),
    ("ck_quality_disposition_line_inspected", R8.DISPOSITION_EXCEEDS_UNDECIDED),
    ("uq_quality_disposition_reversal_once", R8.DISPOSITION_ALREADY_REVERSED),
    ("ck_quality_disposition_reversal_held_decided", R8.DISPOSITION_IN_USE),
    ("ck_quality_disposition_reversal_evidence", R8.NCR_EVIDENCE_MISSING),
    ("ck_quality_release_record_correction_evidence", R8.NCR_EVIDENCE_MISSING),
    ("ck_quality_release_record_in_use", R8.RELEASE_RECORD_IN_USE),
    ("ck_quality_release_record_named", R8.RELEASE_RECORD_IN_USE),
    ("ck_quality_release_record_receipt_unseen", R8.RELEASE_RECORD_IN_USE),
    ("ck_quality_release_record_closed_for_receipt", R8.RELEASE_RECORD_IN_USE),
    ("ck_quality_release_record_standard", R8.NO_APPROVED_SPEC),
    ("ck_quality_release_record_correction_not_higher", R8.CORRECTION_GRADE_HIGHER),
    ("ck_quality_release_record_correction_quantity", R8.QUANTITY_SUM_MISMATCH),
    ("ck_quality_release_record_correction_whole", R8.QUANTITY_SUM_MISMATCH),
    ("ck_quality_release_record_required_grade", R8.REQUIRED_GRADE_NOT_MAPPED),
    ("ck_quality_release_record_permit_named", R8.DEVIATION_PERMIT_NOT_NAMED),
    ("ck_quality_release_record_permit_matches", R8.DEVIATION_DOES_NOT_MATCH),
    ("ck_quality_release_record_permit_not_needed", R8.DEVIATION_DOES_NOT_MATCH),
    ("ck_quality_release_record_permit_quantity", R8.DEVIATION_QUANTITY_EXCEEDED),
    ("uq_quality_product_hold_one_active", R8.PRODUCT_ON_HOLD),
    ("ck_quality_product_hold_record_open", R8.RELEASE_RECORD_WITHDRAWN),
    ("ck_quality_product_hold_blocked_open", R8.BLOCKED_GOODS_STILL_OPEN),
    ("ck_quality_product_hold_graded_return_open", R8.GRADED_RETURN_STILL_OPEN),
    ("ck_quality_product_hold_released_by_ender", R8.APPROVER_IS_MAKER),
    ("ck_quality_blocked_goods_disposition_ended_by_other", R8.APPROVER_IS_MAKER),
    ("ck_quality_product_hold_released_by_other", R8.HOLD_RELEASED_BY_APPLIER),
    ("ck_quality_deviation_permit_use_in_force", R8.DEVIATION_NOT_VALID),
    ("ck_quality_deviation_permit_use_named", R8.DEVIATION_DOES_NOT_MATCH),
    ("ck_quality_deviation_permit_use_quantity", R8.DEVIATION_QUANTITY_EXCEEDED),
    ("ck_quality_return_reinspection_as_noticed", R8.RETURN_REQUEST_CONTENT_DIFFERS),
    ("ck_quality_return_reinspection_noticed", R8.RETURN_QUANTITY_EXCEEDED),
    ("ck_quality_return_reinspection_counted", R8.RETURN_QUANTITY_EXCEEDED),
    ("ck_quality_return_reinspection_receipt", R8.RETURN_QUANTITY_EXCEEDED),
    ("uq_quality_return_reinspection_receipt", R8.RETURN_ALREADY_DECIDED),
    ("ck_quality_return_reinspection_grade_error", R8.RELEASE_NOT_ON_HOLD),
    ("ck_quality_return_disposition_part_of_record", R8.RETURN_QUANTITY_EXCEEDED),
    ("ck_quality_return_disposition_part_shipped", R8.RETURN_QUANTITY_EXCEEDED),
    ("ck_quality_return_reinspection_line_gross", R8.RETURN_REQUEST_CONTENT_DIFFERS),
    ("ck_quality_return_reinspection_line_sum", R8.RETURN_QUANTITY_EXCEEDED),
    ("ck_quality_return_disposition_line_sum", R8.RETURN_QUANTITY_EXCEEDED),
    ("ck_quality_return_reinspection_shipped_sum", R8.RETURN_QUANTITY_EXCEEDED),
    ("ck_quality_return_reinspection_shipped", R8.RETURN_QUANTITY_EXCEEDED),
    ("ck_quality_return_disposition_part_original", R8.RELEASE_NOT_OF_RETURN),
    ("ck_quality_return_disposition_sum", R8.QUANTITY_SUM_MISMATCH),
    ("ck_quality_blocked_goods_disposition_quantity", R8.BLOCKED_GOODS_QUANTITY_EXCEEDED),
    ("ck_quality_blocked_goods_disposition_held", R8.RELEASE_NOT_ON_HOLD),
    # inspection of a lot (0807)
    ("uq_quality_lot_inspection_one_open", R8.INSPECTION_ALREADY_OPEN),
    ("ck_quality_lot_inspection_lot_held", R8.LOT_HOLD_NOT_ACTIVE),
    ("ck_quality_lot_inspection_hold", R8.LOT_HOLD_NOT_ACTIVE),
    ("ck_quality_lot_inspection_standard", R8.NO_APPROVED_SPEC),
    ("ck_quality_lot_inspection_quantity", R8.INSPECTED_QUANTITY_INVALID),
    ("ck_quality_lot_inspection_defect_quantity", R8.INSPECTED_QUANTITY_INVALID),
    ("ck_quality_lot_inspection_critical_stays", R8.CRITICAL_DEFECT_HOLDS_WORK),
    ("ck_quality_lot_measurement_draft_only", R8.INSPECTION_NOT_DRAFT),
    ("ck_quality_lot_defect_draft_only", R8.INSPECTION_NOT_DRAFT),
    ("ck_quality_lot_evidence_draft_only", R8.INSPECTION_NOT_DRAFT),
    ("ck_quality_lot_defect_code", R8.DEFECT_CODE_NOT_APPROVED),
    ("_by_outsider", R8.APPROVER_IS_MAKER),
)


@lru_cache(maxsize=1)
def _deferred_rules() -> str:
    with connection.cursor() as cur:
        cur.execute(
            "SELECT string_agg('public.' || quote_ident(tgname), ', ' ORDER BY tgname) FROM pg_trigger "
            "WHERE tgdeferrable AND NOT tgisinternal AND tgname LIKE 'trg\\_quality\\_%'"
        )
        return str(cur.fetchone()[0])


@contextmanager
def db_guard(*, field: str = "") -> Iterator[None]:
    """Run writes in a savepoint; a refusal by a database guard becomes its reason, never a 500."""
    try:
        with transaction.atomic():
            yield
    except IntegrityError as exc:
        text = str(exc)
        for rule, reason in _DB_RULES:
            if rule in text:
                raise error(reason, field=field, detail="refused by the database guard") from None
        with db_rules():  # generic mapping: 400 for a duplicate, 409 for any other named rule
            raise


# ------------------------------------------------------------------------------------------- answer
@dataclass(frozen=True)
class Outcome:
    """The stored answer of a command: ids, states and version, never a text, a code or a quantity."""

    id: uuid.UUID
    state: str
    row_version: int
    related: Mapping[str, str] = field(default_factory=dict)  # e.g. the state of the case of an action
    replayed: bool = False

    def as_body(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "state": self.state,
            "row_version": self.row_version,
            "related": dict(self.related),
        }

    @classmethod
    def of(cls, obj: Any, **related: str) -> Outcome:
        state = getattr(obj, "state", None) or getattr(obj, "status", "")  # a header has none
        return cls(obj.pk, str(state), int(obj.row_version), related)

    @classmethod
    def replay(cls, body: Mapping[str, Any]) -> Outcome:
        return cls(uuid.UUID(body["id"]), body["state"], body["row_version"], dict(body["related"]), True)


def canonical(value: Any) -> Any:
    """JSON form of an argument for the payload hash. A float is refused: quantities and limits are text."""
    if value is None or isinstance(value, bool | int):
        return value
    if isinstance(value, float):
        refuse(R8.INVALID, detail="a decimal number is given as text, never as a float")
    if isinstance(value, str):  # also every TextChoices / StrEnum member
        if not inputs.encodable(value):
            refuse(R8.INVALID, detail="the text is not valid Unicode")
        return str(value)
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dt.datetime):
        try:
            return value.astimezone(dt.UTC).isoformat() if value.tzinfo else value.isoformat()
        except OverflowError:
            refuse(R8.INVALID, detail="the time is out of range")
    if isinstance(value, ReceivedFile):
        return {"name": value.name, "sha256": value.sha256, "size": value.size_bytes}
    if isinstance(value, Mapping):
        return {canonical(str(k)): canonical(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [canonical(v) for v in value]
    refuse(R8.INVALID, detail="unsupported argument type")


# ------------------------------------------------------------------------------------------- command
class Command:
    """One running command: the caller, his unit of work and the locks taken so far."""

    def __init__(self, caller: Caller, uow: UnitOfWork, operation: str) -> None:
        self.caller, self.uow, self.operation = caller, uow, operation
        self._rank = 0

    @property
    def by(self) -> uuid.UUID:
        return self.caller.user_id

    # --- locks
    def lock[M: models.Model](self, model: type[M], pk: Any) -> M:
        """``SELECT ... FOR UPDATE`` in the fixed order; 404 when the row does not exist."""
        rank = LOCK_RANK[model]
        if rank < self._rank:
            raise EngineContractError(f"{self.operation}: {model.__name__} is locked too late (lock order)")
        self._rank = rank
        return lock_row(model, pk)

    def lock_all[M: models.Model](self, model: type[M], pks: Iterable[uuid.UUID]) -> dict[uuid.UUID, M]:
        """Several rows of one kind, ascending id."""
        return {pk: self.lock(model, pk) for pk in sorted(set(pks))}

    def goods(self, work_batch_ids: Iterable[uuid.UUID]) -> None:
        """The work orders of these batches, then **all** batches of these orders (``production.locks``)."""
        of = WorkBatch.objects.filter(pk__in=set(work_batch_ids)).values_list("work_order_id", flat=True)
        orders = set(of)
        self.lock_all(WorkOrder, orders)
        self.lock_all(
            WorkBatch, WorkBatch.objects.filter(work_order_id__in=orders).values_list("pk", flat=True)
        )

    def versioned[M: models.Model](self, model: type[M], pk: Any, expected: int | None) -> M:
        """Lock the row and compare the ``If-Match`` version."""
        if expected is None:
            raise PreconditionRequired("the row version (If-Match) is required")
        if isinstance(expected, bool) or not isinstance(expected, int):
            refuse(R8.INVALID, field="expected_version")
        obj = self.lock(model, pk)
        check_version(obj, expected)
        return obj

    # --- writes
    def create[M: models.Model](self, model: type[M], **values: Any) -> M:
        with db_guard():
            obj = model._default_manager.create(**values, created_by_id=self.by, updated_by_id=self.by)
        obj.refresh_from_db()
        return obj

    def add[M: models.Model](self, model: type[M], **values: Any) -> M:
        """A row of an append-only table: it has no version and names its person itself."""
        with db_guard():
            obj = model._default_manager.create(**values)
        return obj

    def settle(self) -> None:
        """The rules of quality that wait for the commit speak now, as a refusal and not as an error at
        COMMIT. The deferred rules of other phases are not judged early."""
        with db_guard(), connection.cursor() as cur:
            names = _deferred_rules()
            cur.execute(f"SET CONSTRAINTS {names} IMMEDIATE")
            cur.execute(f"SET CONSTRAINTS {names} DEFERRED")

    def update(self, obj: Any, **values: Any) -> None:
        """One UPDATE with the actor; the trigger raises ``row_version``."""
        with db_guard():
            type(obj)._default_manager.filter(pk=obj.pk).update(updated_by_id=self.by, **values)
        obj.refresh_from_db()

    def step(self, machine: StateMachine, obj: Any, target: str, **values: Any) -> None:
        """One state change with the columns of that step."""
        column = "state" if hasattr(obj, "state") else "status"
        edge(machine, getattr(obj, column), target, field=column)
        self.update(obj, **{column: target}, **values)

    def record(
        self,
        obj: Any,
        resource: str,
        verb: str,
        event: str,
        *,
        payload: Mapping[str, Any],
        reason: str = "",
        after: Mapping[str, Any] | None = None,
    ) -> None:
        """Audit row ``<resource>.<verb>`` and outbox event ``<resource>.<event>`` (ids and states only)."""
        record(
            self.uow,
            action=f"{resource}.{verb}",
            resource_type=resource,
            obj=obj,
            event=f"{resource}.{event}",
            payload=payload,
            after=after,
            reason=reason,
        )

    # --- separation of duty
    def not_author(self, obj: Any, *others: uuid.UUID | None, field: str = "") -> None:
        """The decider is not the author, not one of ``others`` (submitter, owner) and **nobody who edited the
        content** or its rows: ``content_editors`` is recorded by the database, which refuses the same."""
        if self.by in (*obj.content_editors, *others) or obj.created_by_id is None:
            refuse(
                R8.APPROVER_IS_MAKER,
                field=field,
                detail="who wrote or submitted a record never decides it (maker-checker)",
            )


def edge(machine: StateMachine, src: str, dst: str, *, field: str = "state") -> None:
    if not machine.can(src, dst):
        refuse(R8.STATE_NOT_ALLOWED, field=field, detail=f"{machine.name}: {src} -> {dst} is not allowed")


def run(
    operation: str,
    arguments: Mapping[str, Any],
    work: Callable[[Command], Outcome],
    *,
    record_scope: Callable[[], RecordScope] | None = None,
) -> Outcome:
    """Run one command (module docstring). ``arguments`` = ``dict(locals())`` of the service function, taken
    before anything else; ``record_scope`` names the owners of the record where a role may act on its own
    records only (an action is completed by its owner)."""
    caller: Caller = arguments["caller"]
    key: uuid.UUID | None = arguments["idempotency_key"]
    if record_scope is not None:
        require_permission(caller, PERMISSION[operation])  # 403 before the record is looked at
    authorize(caller, PERMISSION[operation], record=record_scope() if record_scope else RecordScope())
    gates.require_operation(operation)
    if key is None:
        raise IdempotencyKeyRequired()
    if not isinstance(key, uuid.UUID):
        refuse(R8.INVALID, field="idempotency_key")
    endpoint = f"quality:{operation}"
    payload = {k: canonical(v) for k, v in arguments.items() if k not in _NOT_PAYLOAD}
    outcome: Outcome | None = None
    with unit_of_work_or_nothing(caller.context(arguments["request_id"])) as uow:
        started = begin(
            actor_id=caller.user_id,
            key=uuid.uuid5(_KEY_NAMESPACE, str(key)),
            method="POST",
            endpoint=endpoint,
            req_hash=request_hash("POST", endpoint, payload),
        )
        if started.replay is not None:
            outcome = Outcome.replay(started.replay.body)
            raise NothingToDo
        assert started.claim is not None
        outcome = work(Command(caller, uow, operation))
        complete(started.claim, StoredResponse(200, outcome.as_body()))
    assert outcome is not None
    return outcome
