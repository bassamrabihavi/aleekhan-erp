"""Planning tables (PHASE_05 / 05.2): programs and versions, forecast lines, the forecast-consumption ledger,
capacity scenarios (+ demand scope), resource transfers, planning estimates, solver runs with their
allocations and
violations, committed schedule versions with operation instances and committed allocations, commitments and
FastTrack requests.

Design: docs/discovery/DATA_TABLE.md "PHASE_05 / 05.1 additions" sections 2 and 5 (INV-05-01 ... INV-05-20),
STATE_TRANSITIONS.md section 8, docs/db/ERD.md section 10. Decisions (applied as the DEC-068 default
2026-12-19, all APPROVED by the employer by 2026-12-24 08:23 UTC):
DEC-085 (= N5-2 (a)) firm-commit rule, DEC-088 (N5-5) rule set, DEC-089 (N5-6) consumption, DEC-090 (N5-7)
programs, DEC-091 (N5-8) transfers, DEC-014 (a) FastTrack, DEC-012 (b) no SWU in PHASE_05.

DB-level guards built here (CHECK) and in 0047 (triggers / EXCLUDE):

* WHAT_IF never becomes a schedule (INV-05-03): a run is applied only when its kind is COMMIT_CANDIDATE /
  REPAIR
  (CHECK on the run), a schedule version comes only from an APPROVED, SUCCEEDED, committable run with the same
  input hash (trigger), planning estimates exist only in WHAT_IF_UNVERIFIED scenarios and an allocation timed
  by an
  estimate only in a WHAT_IF_UNVERIFIED run (triggers).
* Solver honesty (INV-05-06, TC14): OPTIMAL only with stop reason COMPLETED; a time-limited FEASIBLE run
  stores its
  gap; a CANCELLED / FAILED run keeps no allocation (trigger).
* No double booking (INV-05-05, Gate a): EXCLUDE per run and per schedule version on
  (resource kind, resource id, slot, ``[start, end)``).
* Firm commit (DEC-085, INV-05-07): FIRM only from a ``firm_commit_eligible`` run, every operation instance of
  the
  serial timed by a PUBLISHED standard, a RELEASED package and approved calendars (trigger); every commitment
  lists
  the constraints PHASE_05 cannot verify (CHECK, INV-05-20).
* No SWU, cost, price or salary column anywhere (INV-05-14, DEC-012 (b)).
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import BaseConstraint, CheckConstraint, F, Q, UniqueConstraint
from django.db.models.functions import Now

from platform_core.engineering.models import _audit_indexes, _fk, _json_array, _row_version, _user_fk
from platform_core.models import _json_is_object
from platform_core.planning.common import (
    ALWAYS_UNVERIFIED_IN_PHASE05,
    CODE_PATTERN,
    PROGRAM_CODE_PATTERN,
    UNVERIFIED_CONSTRAINTS,
    decided_by_other,
    interval_check,
    minutes,
    nonneg_or_null,
    quantity,
    status_check,
)
from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import (
    ERROR_CODE_PATTERN,
    MODULE_PATTERN,
    SHA256_PATTERN,
    min_length,
    trimmed_nonempty,
)

ORDER_UNITS = ["PIECE", "PAIR"]  # DEC-058


def _uom() -> models.ForeignKey:  # type: ignore[type-arg]
    """Order unit (``uom_code`` text column, PIECE / PAIR, as on the PHASE_02 order line)."""
    return models.ForeignKey(
        "platform_core.UnitOfMeasure",
        on_delete=models.PROTECT,
        related_name="+",
        db_index=False,
        db_column="uom_code",
    )


def _unverified(stem: str, *, required: bool) -> list[CheckConstraint]:
    checks = [
        CheckConstraint(condition=_json_array("unverified_constraints"), name=f"ck_{stem}_unverified_array"),
        CheckConstraint(
            condition=Q(unverified_constraints__contained_by=UNVERIFIED_CONSTRAINTS),
            name=f"ck_{stem}_unverified_known",
        ),
    ]
    if required:
        checks.append(
            CheckConstraint(
                condition=Q(unverified_constraints__contains=ALWAYS_UNVERIFIED_IN_PHASE05),
                name=f"ck_{stem}_unverified_listed",
            )
        )
    return checks


# ============================================================================================ programs (N5-7)
class ProgramKind(models.TextChoices):
    SEASON = "SEASON", "Season"
    MONTH = "MONTH", "Month"
    WEEK = "WEEK", "Week"
    CAMPAIGN = "CAMPAIGN", "Campaign"


class PlanningProgram(AuditColumns):
    """Explicit start / end dates (Jalali labels in the UI); a child lies inside its parent (trigger 0047). No
    period generator (DEC-090 (a))."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=8, choices=ProgramKind.choices)
    code = models.CharField(max_length=16)
    title_fa = models.CharField(max_length=200)
    parent_program = _fk("platform_core.PlanningProgram", null=True)
    period_start = models.DateField()
    period_end = models.DateField()

    class Meta:
        db_table = "planning_program"
        constraints = [
            UniqueConstraint(fields=["code"], name="uq_planning_program_code"),
            CheckConstraint(condition=Q(code__regex=PROGRAM_CODE_PATTERN), name="ck_planning_program_code"),
            CheckConstraint(condition=trimmed_nonempty("title_fa"), name="ck_planning_program_title"),
            status_check("planning_program", "kind", ProgramKind.values),
            CheckConstraint(
                condition=Q(period_start__lte=F("period_end")), name="ck_planning_program_period"
            ),
            CheckConstraint(condition=~Q(parent_program=F("id")), name="ck_planning_program_not_own_parent"),
            _row_version("planning_program"),
        ]
        indexes = [
            models.Index(fields=["parent_program"], name="ix_pprg_parent"),
            models.Index(fields=["kind", "period_start"], name="ix_pprg_kind_period"),
            *_audit_indexes("pprg"),
        ]

    def __str__(self) -> str:
        return self.code


class ProgramVersionStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    SUBMITTED = "SUBMITTED", "Submitted"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    SUPERSEDED = "SUPERSEDED", "Superseded"
    CLOSED = "CLOSED", "Closed (period ended)"


PROGRAM_DECIDED = [
    ProgramVersionStatus.APPROVED,
    ProgramVersionStatus.REJECTED,
    ProgramVersionStatus.SUPERSEDED,
    ProgramVersionStatus.CLOSED,
]


class ProgramVersion(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    program = _fk("platform_core.PlanningProgram")
    version_no = models.IntegerField()
    based_on_version = _fk("platform_core.ProgramVersion", null=True)
    change_reason = models.TextField(blank=True, db_default="")
    status = models.CharField(
        max_length=10, choices=ProgramVersionStatus.choices, db_default=ProgramVersionStatus.DRAFT
    )
    submitted_by = _user_fk()
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "planning_program_version"
        constraints = [
            UniqueConstraint(fields=["program", "version_no"], name="uq_planning_program_version_no"),
            UniqueConstraint(
                fields=["program"],
                condition=Q(status=ProgramVersionStatus.APPROVED),
                name="uq_planning_program_version_one_approved",
            ),
            CheckConstraint(condition=Q(version_no__gte=1), name="ck_planning_program_version_no_pos"),
            status_check("planning_program_version", "status", ProgramVersionStatus.values),
            CheckConstraint(
                condition=~Q(based_on_version=F("id")), name="ck_planning_program_version_not_own_base"
            ),
            CheckConstraint(
                condition=Q(version_no=1) | Q(min_length("change_reason", 3)),
                name="ck_planning_program_version_change_reason",
            ),
            CheckConstraint(
                condition=Q(status=ProgramVersionStatus.DRAFT)
                | Q(submitted_by__isnull=False, submitted_at__isnull=False),
                name="ck_planning_program_version_submitted_pair",
            ),
            decided_by_other("planning_program_version", PROGRAM_DECIDED),
            CheckConstraint(
                condition=~Q(status=ProgramVersionStatus.REJECTED) | Q(min_length("decision_reason", 3)),
                name="ck_planning_program_version_rejected_reason",
            ),
            _row_version("planning_program_version"),
        ]
        indexes = [
            models.Index(fields=["based_on_version"], name="ix_ppv_based_on"),
            models.Index(fields=["submitted_by"], name="ix_ppv_submitted_by"),
            models.Index(fields=["decided_by"], name="ix_ppv_decided_by"),
            *_audit_indexes("ppv"),
        ]


class ForecastLine(AuditColumns):
    """Forecast quantity of a product (optionally one style / customer) in one period of the version's
    program; in
    the order unit of the product type (DEC-058, trigger 0047); frozen with its version."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    program_version = _fk("platform_core.ProgramVersion")
    customer = _fk("platform_core.Customer", null=True)  # NULL = any customer
    product = _fk("platform_core.Product")
    style = _fk("platform_core.Style", null=True)  # NULL = any style of the product
    quantity = quantity()
    uom = _uom()
    period_start = models.DateField()
    period_end = models.DateField()
    note = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "planning_forecast_line"
        constraints = [
            CheckConstraint(condition=Q(quantity__gt=0), name="ck_planning_forecast_line_quantity_pos"),
            CheckConstraint(condition=Q(uom__in=ORDER_UNITS), name="ck_planning_forecast_line_uom"),
            CheckConstraint(
                condition=Q(period_start__lte=F("period_end")), name="ck_planning_forecast_line_period"
            ),
            _row_version("planning_forecast_line"),
        ]
        indexes = [
            models.Index(fields=["program_version", "product", "period_start"], name="ix_pfl_version"),
            models.Index(fields=["customer"], name="ix_pfl_customer"),
            models.Index(fields=["product"], name="ix_pfl_product"),
            models.Index(fields=["style"], name="ix_pfl_style"),
            models.Index(fields=["uom"], name="ix_pfl_uom"),
            *_audit_indexes("pfl"),
        ]


class ForecastConsumption(models.Model):
    """Append-only ledger (INV-05-01, DEC-089 (a)): an order line consumes a forecast at most once per program
    version; the sum consumed never exceeds the forecast line (trigger 0047 under a row lock); same unit
    only."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    program_version = _fk("platform_core.ProgramVersion")
    forecast_line = _fk("platform_core.ForecastLine")
    order_line = _fk("platform_core.CustomerOrderLine")
    serial = _fk("platform_core.Serial", null=True)
    consumed_qty = quantity()
    uom = _uom()
    rule_version = models.CharField(max_length=32)
    preview_hash = models.CharField(max_length=64)
    consumed_at = models.DateTimeField(db_default=Now())
    created_by = _user_fk(null=False)

    class Meta:
        db_table = "planning_forecast_consumption"
        constraints = [
            UniqueConstraint(
                fields=["program_version", "order_line"], name="uq_planning_forecast_consumption_once"
            ),
            CheckConstraint(condition=Q(consumed_qty__gt=0), name="ck_planning_forecast_consumption_qty_pos"),
            CheckConstraint(condition=Q(uom__in=ORDER_UNITS), name="ck_planning_forecast_consumption_uom"),
            CheckConstraint(
                condition=trimmed_nonempty("rule_version"), name="ck_planning_forecast_consumption_rule"
            ),
            CheckConstraint(
                condition=Q(preview_hash__regex=SHA256_PATTERN), name="ck_planning_forecast_consumption_hash"
            ),
        ]
        indexes = [
            models.Index(fields=["forecast_line"], name="ix_pfc_forecast_line"),
            models.Index(fields=["order_line"], name="ix_pfc_order_line"),
            models.Index(fields=["serial"], name="ix_pfc_serial"),
            models.Index(fields=["uom"], name="ix_pfc_uom"),
            models.Index(fields=["created_by"], name="ix_pfc_created_by"),
        ]

    # ============================================================================================ scenarios

    def __str__(self) -> str:
        return f"{self.forecast_line_id} <- {self.order_line_id}"


class ScenarioKind(models.TextChoices):
    WHAT_IF = "WHAT_IF", "What-if (never committed)"
    WHAT_IF_UNVERIFIED = "WHAT_IF_UNVERIFIED", "What-if with planning estimates (never committed)"
    COMMIT_CANDIDATE = "COMMIT_CANDIDATE", "Commit candidate"
    REPAIR = "REPAIR", "Repair of the committed schedule"


COMMITTABLE = [ScenarioKind.COMMIT_CANDIDATE, ScenarioKind.REPAIR]


class ScenarioStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    ARCHIVED = "ARCHIVED", "Archived"


class RepairTrigger(models.TextChoices):
    DOWNTIME = "DOWNTIME", "Downtime"
    ABSENCE = "ABSENCE", "Absence"
    CALENDAR_CHANGE = "CALENDAR_CHANGE", "Calendar change"
    MANUAL = "MANUAL", "Manual"


class CapacityScenario(AuditColumns):
    """``kind`` never changes after insert (trigger 0047). A REPAIR scenario names its trigger and base
    version."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=32)
    title_fa = models.CharField(max_length=200)
    kind = models.CharField(max_length=20, choices=ScenarioKind.choices)
    status = models.CharField(max_length=8, choices=ScenarioStatus.choices, db_default=ScenarioStatus.DRAFT)
    horizon_from = models.DateTimeField()
    horizon_to = models.DateTimeField()
    program_version = _fk("platform_core.ProgramVersion", null=True)
    base_schedule_version = _fk("platform_core.ScheduleVersion", null=True)  # circular FK: AddField in 0046
    repair_trigger_kind = models.CharField(
        max_length=16, choices=RepairTrigger.choices, null=True, blank=True
    )
    repair_trigger_ref = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "planning_capacity_scenario"
        constraints = [
            UniqueConstraint(fields=["code"], name="uq_planning_capacity_scenario_code"),
            CheckConstraint(condition=Q(code__regex=CODE_PATTERN), name="ck_planning_capacity_scenario_code"),
            CheckConstraint(
                condition=trimmed_nonempty("title_fa"), name="ck_planning_capacity_scenario_title"
            ),
            status_check("planning_capacity_scenario", "kind", ScenarioKind.values),
            status_check("planning_capacity_scenario", "status", ScenarioStatus.values),
            interval_check("planning_capacity_scenario", "horizon_from", "horizon_to"),
            CheckConstraint(
                condition=Q(repair_trigger_kind__isnull=True)
                | Q(repair_trigger_kind__in=RepairTrigger.values),
                name="ck_planning_capacity_scenario_repair_kind",
            ),
            # a REPAIR scenario names its trigger and the committed version it repairs; no other kind does
            CheckConstraint(
                condition=(
                    Q(kind=ScenarioKind.REPAIR)
                    & Q(repair_trigger_kind__isnull=False, base_schedule_version__isnull=False)
                )
                | (
                    ~Q(kind=ScenarioKind.REPAIR)
                    & Q(repair_trigger_kind__isnull=True, repair_trigger_ref__isnull=True)
                ),
                name="ck_planning_capacity_scenario_repair",
            ),
            _row_version("planning_capacity_scenario"),
        ]
        indexes = [
            models.Index(fields=["base_schedule_version"], name="ix_pscn_base_version"),
            models.Index(fields=["kind", "status"], name="ix_pscn_kind"),
            models.Index(fields=["program_version"], name="ix_pscn_program_version"),
            *_audit_indexes("pscn"),
        ]

    def __str__(self) -> str:
        return self.code


class ScenarioOrderLine(models.Model):
    """Demand scope of a scenario (changes only while the scenario is DRAFT, trigger 0047)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    scenario = _fk("platform_core.CapacityScenario")
    order_line = _fk("platform_core.CustomerOrderLine")
    created_at = models.DateTimeField(db_default=Now())
    created_by = _user_fk()

    class Meta:
        db_table = "planning_scenario_order_line"
        constraints = [
            UniqueConstraint(fields=["scenario", "order_line"], name="uq_planning_scenario_order_line"),
        ]
        indexes = [
            models.Index(fields=["order_line"], name="ix_psol_order_line"),
            models.Index(fields=["created_by"], name="ix_psol_created_by"),
        ]

    def __str__(self) -> str:
        return f"{self.scenario_id} <- {self.order_line_id}"


class TransferStatus(models.TextChoices):
    PROPOSED = "PROPOSED", "Proposed"
    APPROVED = "APPROVED", "Approved (affects only its scenario)"
    REJECTED = "REJECTED", "Rejected"
    REMOVED = "REMOVED", "Removed"


class ResourceTransfer(AuditColumns):
    """PLAN-03 / Gate c (DEC-091 (a)): approved only with donor, receiver and net effect computed by a
    finished run
    of the same scenario (CHECK + trigger 0047), by someone other than the proposer."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    scenario = _fk("platform_core.CapacityScenario")
    from_line = _fk("platform_core.LineInstance")
    to_line = _fk("platform_core.LineInstance")
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    reason = models.CharField(max_length=500)
    status = models.CharField(
        max_length=8, choices=TransferStatus.choices, db_default=TransferStatus.PROPOSED
    )
    donor_effect = models.JSONField(null=True, blank=True)
    receiver_effect = models.JSONField(null=True, blank=True)
    net_effect = models.JSONField(null=True, blank=True)
    computed_by_run = _fk("platform_core.ScenarioRun", null=True)
    proposed_by = _user_fk(null=False)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "planning_resource_transfer"
        constraints = [
            CheckConstraint(condition=~Q(from_line=F("to_line")), name="ck_planning_resource_transfer_lines"),
            interval_check("planning_resource_transfer"),
            CheckConstraint(
                condition=Q(min_length("reason", 3)), name="ck_planning_resource_transfer_reason"
            ),
            status_check("planning_resource_transfer", "status", TransferStatus.values),
            decided_by_other(
                "planning_resource_transfer",
                [TransferStatus.APPROVED, TransferStatus.REJECTED],
                maker="proposed_by",
            ),
            CheckConstraint(
                condition=~Q(status=TransferStatus.APPROVED)
                | Q(
                    donor_effect__isnull=False,
                    receiver_effect__isnull=False,
                    net_effect__isnull=False,
                    computed_by_run__isnull=False,
                ),
                name="ck_planning_resource_transfer_effects",
            ),
            CheckConstraint(
                condition=~Q(status=TransferStatus.REJECTED) | Q(min_length("decision_reason", 3)),
                name="ck_planning_resource_transfer_rejected_reason",
            ),
            _row_version("planning_resource_transfer"),
        ]
        indexes = [
            models.Index(fields=["scenario", "status"], name="ix_ptr_scenario"),
            models.Index(fields=["from_line"], name="ix_ptr_from_line"),
            models.Index(fields=["to_line"], name="ix_ptr_to_line"),
            models.Index(fields=["computed_by_run"], name="ix_ptr_run"),
            models.Index(fields=["proposed_by"], name="ix_ptr_proposed_by"),
            models.Index(fields=["decided_by"], name="ix_ptr_decided_by"),
            *_audit_indexes("ptr"),
        ]


class ResourceTransferMember(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transfer = _fk("platform_core.ResourceTransfer")
    member = _fk("platform_core.WorkforceMember")

    class Meta:
        db_table = "planning_resource_transfer_member"
        constraints = [
            UniqueConstraint(fields=["transfer", "member"], name="uq_planning_resource_transfer_member"),
        ]
        indexes = [models.Index(fields=["member"], name="ix_ptrm_member")]

    def __str__(self) -> str:
        return f"{self.transfer_id} <- {self.member_id}"


class ResourceTransferMachine(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transfer = _fk("platform_core.ResourceTransfer")
    machine = _fk("platform_core.Machine")

    class Meta:
        db_table = "planning_resource_transfer_machine"
        constraints = [
            UniqueConstraint(fields=["transfer", "machine"], name="uq_planning_resource_transfer_machine"),
        ]
        indexes = [models.Index(fields=["machine"], name="ix_ptrx_machine")]

    def __str__(self) -> str:
        return f"{self.transfer_id} <- {self.machine_id}"


class EstimateConfidence(models.TextChoices):
    LOW = "LOW", "Low"
    MEDIUM = "MEDIUM", "Medium"
    HIGH = "HIGH", "High"


class EstimateStatus(models.TextChoices):
    PROPOSED = "PROPOSED", "Proposed"
    APPROVED = "APPROVED", "Approved (scenario only)"
    REJECTED = "REJECTED", "Rejected"


class PlanningEstimate(AuditColumns):
    """Scenario-only duration estimate (never a standard, never referenced by an engineering table); only in a
    WHAT_IF_UNVERIFIED scenario (trigger 0047). Four typed durations as the PHASE_04 ``DurationSet``
    (TIME-02)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    scenario = _fk("platform_core.CapacityScenario")
    opc_operation = _fk("platform_core.OpcOperation")
    style_revision = _fk("platform_core.StyleRevision")
    person_min_per_unit = minutes()
    machine_min_per_unit = minutes()
    setup_person_min_per_batch = minutes()
    setup_machine_min_per_batch = minutes()
    wait_calendar_min = minutes()
    confidence = models.CharField(max_length=8, choices=EstimateConfidence.choices)
    basis_text = models.CharField(max_length=1000)
    status = models.CharField(
        max_length=8, choices=EstimateStatus.choices, db_default=EstimateStatus.PROPOSED
    )
    proposed_by = _user_fk(null=False)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "planning_estimate"
        constraints = [
            UniqueConstraint(
                fields=["scenario", "opc_operation", "style_revision"], name="uq_planning_estimate_scope"
            ),
            CheckConstraint(
                condition=nonneg_or_null(
                    "person_min_per_unit",
                    "machine_min_per_unit",
                    "setup_person_min_per_batch",
                    "setup_machine_min_per_batch",
                    "wait_calendar_min",
                ),
                name="ck_planning_estimate_durations",
            ),
            status_check("planning_estimate", "confidence", EstimateConfidence.values),
            status_check("planning_estimate", "status", EstimateStatus.values),
            CheckConstraint(condition=Q(min_length("basis_text", 3)), name="ck_planning_estimate_basis"),
            decided_by_other(
                "planning_estimate", [EstimateStatus.APPROVED, EstimateStatus.REJECTED], maker="proposed_by"
            ),
            CheckConstraint(
                condition=~Q(status=EstimateStatus.REJECTED) | Q(min_length("decision_reason", 3)),
                name="ck_planning_estimate_rejected_reason",
            ),
            _row_version("planning_estimate"),
        ]
        indexes = [
            models.Index(fields=["opc_operation"], name="ix_pest_operation"),
            models.Index(fields=["style_revision"], name="ix_pest_style_rev"),
            models.Index(fields=["proposed_by"], name="ix_pest_proposed_by"),
            models.Index(fields=["decided_by"], name="ix_pest_decided_by"),
            *_audit_indexes("pest"),
        ]


# ============================================================================================ runs
class RunState(models.TextChoices):
    QUEUED = "QUEUED", "Queued"
    RUNNING = "RUNNING", "Running"
    CANCEL_REQUESTED = "CANCEL_REQUESTED", "Cancel requested"
    CANCELLED = "CANCELLED", "Cancelled"
    SUCCEEDED = "SUCCEEDED", "Succeeded"
    FAILED = "FAILED", "Failed"


RUN_ACTIVE = [RunState.QUEUED, RunState.RUNNING, RunState.CANCEL_REQUESTED]


class SolverStatus(models.TextChoices):
    OPTIMAL = "OPTIMAL", "Optimal (proven)"
    FEASIBLE = "FEASIBLE", "Feasible (gap shown)"
    INFEASIBLE = "INFEASIBLE", "Infeasible"
    UNKNOWN = "UNKNOWN", "Unknown (no solution within the limit)"
    MODEL_INVALID = "MODEL_INVALID", "Model invalid"


class StopReason(models.TextChoices):
    COMPLETED = "COMPLETED", "Completed"
    TIME_LIMIT = "TIME_LIMIT", "Time limit reached"
    CANCELLED = "CANCELLED", "Cancelled"
    ERROR = "ERROR", "Error"


class RuleSetStatus(models.TextChoices):
    APPROVED = "APPROVED", "Owner-approved rule set"
    TECHNICAL_DEFAULT = "TECHNICAL_DEFAULT", "Technical default (never committable, DEC-088)"


class RunApproval(models.TextChoices):
    NONE = "NONE", "Not decided"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"


class ScenarioRun(models.Model):
    """A solver run on a frozen input snapshot (TC05, INV-05-15). The PHASE_01 job run carries the worker
    state
    (page 36); this row carries the planning result. Inputs are immutable (trigger 0047)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    scenario = _fk("platform_core.CapacityScenario")
    scenario_kind = models.CharField(max_length=20, choices=ScenarioKind.choices)  # copied, = scenario.kind
    job_run = _fk("platform_core.JobRun", null=True)
    idempotency_key = models.UUIDField()
    state = models.CharField(max_length=16, choices=RunState.choices, db_default=RunState.QUEUED)
    solver_status = models.CharField(max_length=16, choices=SolverStatus.choices, null=True, blank=True)
    stop_reason = models.CharField(max_length=12, choices=StopReason.choices, null=True, blank=True)
    objective_value = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    best_bound = models.DecimalField(max_digits=24, decimal_places=6, null=True, blank=True)
    relative_gap = models.DecimalField(max_digits=12, decimal_places=8, null=True, blank=True)
    time_limit_seconds = models.IntegerField()
    input_hash = models.CharField(max_length=64)
    input_snapshot = models.JSONField()
    rule_set_version = models.CharField(max_length=32)
    rule_set_status = models.CharField(max_length=20, choices=RuleSetStatus.choices)
    calendar_revision_ids = models.JSONField(default=list)
    approval_status = models.CharField(max_length=8, choices=RunApproval.choices, db_default=RunApproval.NONE)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.TextField(blank=True, db_default="")
    applied_schedule_version = _fk(
        "platform_core.ScheduleVersion", null=True
    )  # circular FK: AddField in 0046
    firm_commit_eligible = models.BooleanField(db_default=False)
    firm_commit_blockers = models.JSONField(default=list)
    error_code = models.CharField(max_length=64, blank=True, db_default="")
    queued_at = models.DateTimeField(db_default=Now())
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    cancel_requested_by = _user_fk()
    cancel_requested_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=500, blank=True, db_default="")
    created_by = _user_fk(null=False)
    updated_at = models.DateTimeField(db_default=Now())
    updated_by = _user_fk()
    row_version = models.BigIntegerField(db_default=1)

    class Meta:
        db_table = "planning_scenario_run"
        constraints = [
            UniqueConstraint(fields=["idempotency_key"], name="uq_planning_scenario_run_key"),
            # INV-05-16: one active run per scenario
            UniqueConstraint(
                fields=["scenario"],
                condition=Q(state__in=RUN_ACTIVE),
                name="uq_planning_scenario_run_one_active",
            ),
            status_check("planning_scenario_run", "scenario_kind", ScenarioKind.values),
            status_check("planning_scenario_run", "state", RunState.values),
            CheckConstraint(
                condition=Q(solver_status__isnull=True) | Q(solver_status__in=SolverStatus.values),
                name="ck_planning_scenario_run_solver_status",
            ),
            CheckConstraint(
                condition=Q(stop_reason__isnull=True) | Q(stop_reason__in=StopReason.values),
                name="ck_planning_scenario_run_stop_reason",
            ),
            status_check("planning_scenario_run", "rule_set_status", RuleSetStatus.values),
            status_check("planning_scenario_run", "approval_status", RunApproval.values),
            CheckConstraint(
                condition=Q(time_limit_seconds__gt=0), name="ck_planning_scenario_run_time_limit"
            ),
            CheckConstraint(
                condition=Q(input_hash__regex=SHA256_PATTERN), name="ck_planning_scenario_run_hash"
            ),
            CheckConstraint(
                condition=_json_is_object("input_snapshot"), name="ck_planning_scenario_run_snapshot"
            ),
            CheckConstraint(
                condition=trimmed_nonempty("rule_set_version"), name="ck_planning_scenario_run_rule_set"
            ),
            CheckConstraint(
                condition=_json_array("calendar_revision_ids"), name="ck_planning_scenario_run_calendars"
            ),
            CheckConstraint(
                condition=_json_array("firm_commit_blockers"), name="ck_planning_scenario_run_blockers"
            ),
            CheckConstraint(
                condition=Q(relative_gap__isnull=True) | Q(relative_gap__gte=0),
                name="ck_planning_scenario_run_gap",
            ),
            CheckConstraint(
                condition=Q(error_code="") | Q(error_code__regex=ERROR_CODE_PATTERN),
                name="ck_planning_scenario_run_error_code",
            ),
            # TC14 / INV-05-06: a time limit never yields OPTIMAL; OPTIMAL means the search completed
            CheckConstraint(
                condition=~Q(solver_status=SolverStatus.OPTIMAL) | Q(stop_reason=StopReason.COMPLETED),
                name="ck_planning_scenario_run_optimal_completed",
            ),
            CheckConstraint(
                condition=~Q(solver_status=SolverStatus.FEASIBLE, stop_reason=StopReason.TIME_LIMIT)
                | Q(relative_gap__isnull=False),
                name="ck_planning_scenario_run_time_limit_gap",
            ),
            # result columns by state
            CheckConstraint(
                condition=~Q(state__in=RUN_ACTIVE)
                | Q(solver_status__isnull=True, stop_reason__isnull=True, finished_at__isnull=True),
                name="ck_planning_scenario_run_active_no_result",
            ),
            CheckConstraint(
                condition=~Q(state=RunState.SUCCEEDED)
                | Q(
                    solver_status__isnull=False,
                    stop_reason__in=[StopReason.COMPLETED, StopReason.TIME_LIMIT],
                    started_at__isnull=False,
                    finished_at__isnull=False,
                ),
                name="ck_planning_scenario_run_succeeded_result",
            ),
            CheckConstraint(
                condition=~Q(state=RunState.CANCELLED)
                | Q(stop_reason=StopReason.CANCELLED, finished_at__isnull=False),
                name="ck_planning_scenario_run_cancelled_reason",
            ),
            CheckConstraint(
                condition=~Q(state=RunState.FAILED)
                | (Q(stop_reason=StopReason.ERROR, finished_at__isnull=False) & ~Q(error_code="")),
                name="ck_planning_scenario_run_failed_code",
            ),
            CheckConstraint(
                condition=~Q(state__in=[RunState.CANCEL_REQUESTED, RunState.CANCELLED])
                | Q(cancel_requested_at__isnull=False) & Q(min_length("cancel_reason", 3)),
                name="ck_planning_scenario_run_cancel_reason",
            ),
            # approval (INV-05-13: approver != scenario creator, trigger 0047)
            CheckConstraint(
                condition=~Q(approval_status=RunApproval.APPROVED)
                | Q(
                    state=RunState.SUCCEEDED,
                    solver_status__in=[SolverStatus.OPTIMAL, SolverStatus.FEASIBLE],
                    decided_by__isnull=False,
                    decided_at__isnull=False,
                ),
                name="ck_planning_scenario_run_approved_result",
            ),
            CheckConstraint(
                condition=~Q(approval_status=RunApproval.REJECTED)
                | Q(decided_by__isnull=False, decided_at__isnull=False) & Q(min_length("decision_reason", 3)),
                name="ck_planning_scenario_run_rejected_reason",
            ),
            CheckConstraint(
                condition=~Q(approval_status=RunApproval.NONE)
                | Q(decided_by__isnull=True, decided_at__isnull=True),
                name="ck_planning_scenario_run_undecided",
            ),
            # INV-05-03: WHAT_IF / WHAT_IF_UNVERIFIED output never becomes a schedule
            CheckConstraint(
                condition=Q(applied_schedule_version__isnull=True)
                | Q(scenario_kind__in=COMMITTABLE, approval_status=RunApproval.APPROVED),
                name="ck_planning_scenario_run_applied_committable",
            ),
            # DEC-085 (a): eligibility for FIRM commitments - committable kind, approved rule set, no blocker
            CheckConstraint(
                condition=Q(firm_commit_eligible=False)
                | Q(
                    scenario_kind__in=COMMITTABLE,
                    rule_set_status=RuleSetStatus.APPROVED,
                    solver_status__in=[SolverStatus.OPTIMAL, SolverStatus.FEASIBLE],
                    firm_commit_blockers=[],
                ),
                name="ck_planning_scenario_run_firm_eligible",
            ),
            _row_version("planning_scenario_run"),
        ]
        indexes = [
            models.Index(fields=["scenario", "queued_at"], name="ix_prun_scenario"),
            models.Index(fields=["state"], name="ix_prun_state"),
            models.Index(fields=["job_run"], name="ix_prun_job_run"),
            models.Index(fields=["applied_schedule_version"], name="ix_prun_applied_version"),
            models.Index(fields=["decided_by"], name="ix_prun_decided_by"),
            models.Index(fields=["cancel_requested_by"], name="ix_prun_cancel_by"),
            models.Index(fields=["created_by"], name="ix_prun_created_by"),
            models.Index(fields=["updated_by"], name="ix_prun_updated_by"),
        ]

    def __str__(self) -> str:
        return f"{self.scenario_id} [{self.state}]"


class ResourceKind(models.TextChoices):
    PERSON = "PERSON", "Person (roster entry)"
    MACHINE = "MACHINE", "Machine (slot)"
    TOOL = "TOOL", "Tool copy"
    RACK = "RACK", "Rack place"


class TimeSource(models.TextChoices):
    PUBLISHED_STANDARD = "PUBLISHED_STANDARD", "Published standard"
    PLANNING_ESTIMATE = "PLANNING_ESTIMATE", "Planning estimate (WHAT_IF_UNVERIFIED only)"


def _allocation_constraints(stem: str) -> list[BaseConstraint]:
    return [
        status_check(stem, "resource_kind", ResourceKind.values),
        CheckConstraint(condition=Q(slot_no__gte=1), name=f"ck_{stem}_slot"),
        # only a machine has parallel slots (bounded by its approved slots in the 0047 guard, C-179);
        # a person, tool copy or rack place is one unit (INV-05-05, REV-0521)
        CheckConstraint(
            condition=Q(resource_kind=ResourceKind.MACHINE) | Q(slot_no=1),
            name=f"ck_{stem}_slot_machine_only",
        ),
        interval_check(stem),
        CheckConstraint(condition=nonneg_or_null("person_min", "machine_min"), name=f"ck_{stem}_minutes"),
    ]


class ResourceAllocation(models.Model):
    """Solver output of one run (append-only; discarded with a cancelled / failed run). EXCLUDE per run
    (0047): no
    resource slot holds two overlapping intervals, even in WHAT_IF output (Gate a)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = _fk("platform_core.ScenarioRun")
    order_line = _fk("platform_core.CustomerOrderLine")
    serial = _fk("platform_core.Serial")
    opc_operation = _fk("platform_core.OpcOperation")
    resource_kind = models.CharField(max_length=8, choices=ResourceKind.choices)
    resource_id = models.UUIDField()
    slot_no = models.SmallIntegerField(db_default=1)
    line = _fk("platform_core.LineInstance", null=True)
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    person_min = minutes()
    machine_min = minutes()
    time_source = models.CharField(max_length=20, choices=TimeSource.choices)
    fast_track = models.BooleanField(db_default=False)

    class Meta:
        db_table = "planning_resource_allocation"
        constraints = [
            *_allocation_constraints("planning_resource_allocation"),
            status_check("planning_resource_allocation", "time_source", TimeSource.values),
        ]
        indexes = [
            models.Index(fields=["run", "serial"], name="ix_palc_run"),
            models.Index(fields=["order_line"], name="ix_palc_order_line"),
            models.Index(fields=["serial"], name="ix_palc_serial"),
            models.Index(fields=["opc_operation"], name="ix_palc_operation"),
            models.Index(fields=["line"], name="ix_palc_line"),
        ]

    def __str__(self) -> str:
        return f"{self.run_id} {self.resource_kind} {self.resource_id}"


class Severity(models.TextChoices):
    HARD = "HARD", "Hard"
    SOFT = "SOFT", "Soft"
    WARNING = "WARNING", "Warning"


class ConstraintViolation(models.Model):
    """Append-only diagnostics of one run (constraint, owner module)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = _fk("platform_core.ScenarioRun")
    code = models.CharField(max_length=64)
    severity = models.CharField(max_length=8, choices=Severity.choices)
    ref_kind = models.CharField(max_length=64, null=True, blank=True)
    ref_id = models.CharField(max_length=64, null=True, blank=True)
    message_fa = models.CharField(max_length=500)
    owner_module = models.CharField(max_length=32, null=True, blank=True)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "planning_constraint_violation"
        constraints = [
            CheckConstraint(
                condition=Q(code__regex=ERROR_CODE_PATTERN), name="ck_planning_constraint_violation_code"
            ),
            status_check("planning_constraint_violation", "severity", Severity.values),
            CheckConstraint(
                condition=trimmed_nonempty("message_fa"), name="ck_planning_constraint_violation_message"
            ),
            CheckConstraint(
                condition=Q(owner_module__isnull=True) | Q(owner_module__regex=MODULE_PATTERN),
                name="ck_planning_constraint_violation_owner",
            ),
        ]
        indexes = [models.Index(fields=["run", "severity"], name="ix_pcv_run")]

    # ============================================================================================ schedule

    def __str__(self) -> str:
        return f"{self.run_id} {self.code}"


class ScheduleStatus(models.TextChoices):
    COMMITTED = "COMMITTED", "Committed"
    SUPERSEDED = "SUPERSEDED", "Superseded"


class ScheduleVersion(models.Model):
    """Written only by ``applyScenarioRun`` (INV-05-02): from an APPROVED, SUCCEEDED, committable run with the
    same
    input hash (trigger 0047). One COMMITTED version; immutable except COMMITTED -> SUPERSEDED and sealing.
    Its
    operation instances, committed allocations and commitments are inserted only while it is not ``sealed``
    (the
    apply transaction seals it last)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    version_no = models.IntegerField()
    status = models.CharField(
        max_length=10, choices=ScheduleStatus.choices, db_default=ScheduleStatus.COMMITTED
    )
    source_run = _fk("platform_core.ScenarioRun")
    solver_status = models.CharField(max_length=16, choices=SolverStatus.choices)
    relative_gap = models.DecimalField(max_digits=12, decimal_places=8, null=True, blank=True)
    horizon_from = models.DateTimeField()
    horizon_to = models.DateTimeField()
    input_hash = models.CharField(max_length=64)
    unverified_constraints = models.JSONField(default=list)
    approved_by = _user_fk(null=False)
    committed_by = _user_fk(null=False)
    committed_at = models.DateTimeField(db_default=Now())
    sealed = models.BooleanField(db_default=False)
    superseded_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(db_default=Now())
    row_version = models.BigIntegerField(db_default=1)

    class Meta:
        db_table = "planning_schedule_version"
        constraints = [
            UniqueConstraint(fields=["version_no"], name="uq_planning_schedule_version_no"),
            UniqueConstraint(fields=["source_run"], name="uq_planning_schedule_version_run"),
            UniqueConstraint(
                fields=["status"],
                condition=Q(status=ScheduleStatus.COMMITTED),
                name="uq_planning_schedule_version_one_committed",
            ),
            CheckConstraint(condition=Q(version_no__gte=1), name="ck_planning_schedule_version_no_pos"),
            status_check("planning_schedule_version", "status", ScheduleStatus.values),
            # only a proven or time-limited solution with a plan is ever committed (never UNKNOWN /
            # INFEASIBLE)
            CheckConstraint(
                condition=Q(solver_status__in=[SolverStatus.OPTIMAL, SolverStatus.FEASIBLE]),
                name="ck_planning_schedule_version_solver_status",
            ),
            interval_check("planning_schedule_version", "horizon_from", "horizon_to"),
            CheckConstraint(
                condition=Q(input_hash__regex=SHA256_PATTERN), name="ck_planning_schedule_version_hash"
            ),
            *_unverified("planning_schedule_version", required=False),
            CheckConstraint(
                condition=(Q(status=ScheduleStatus.COMMITTED) & Q(superseded_at__isnull=True))
                | (Q(status=ScheduleStatus.SUPERSEDED) & Q(superseded_at__isnull=False, sealed=True)),
                name="ck_planning_schedule_version_superseded",
            ),
            _row_version("planning_schedule_version"),
        ]
        indexes = [
            models.Index(fields=["approved_by"], name="ix_psv_approved_by"),
            models.Index(fields=["committed_by"], name="ix_psv_committed_by"),
        ]

    def __str__(self) -> str:
        return f"v{self.version_no} [{self.status}]"


class PriorityMode(models.TextChoices):
    NORMAL = "NORMAL", "Normal"
    FAST_TRACK = "FAST_TRACK", "FastTrack"


class OperationInstance(models.Model):
    """One scheduled operation of a serial in a committed version (copied from the run; frozen instances are
    carried
    over unchanged by the engine, ``FROZEN_OPERATION_MOVED``). Append-only."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    schedule_version = _fk("platform_core.ScheduleVersion")
    order_line = _fk("platform_core.CustomerOrderLine")
    serial = _fk("platform_core.Serial")
    opc_operation = _fk("platform_core.OpcOperation")
    quantity = quantity()
    uom = _uom()
    time_standard = _fk("platform_core.TimeStandard", null=True)
    line = _fk("platform_core.LineInstance", null=True)
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    frozen = models.BooleanField(db_default=False)
    priority_mode = models.CharField(
        max_length=10, choices=PriorityMode.choices, db_default=PriorityMode.NORMAL
    )

    class Meta:
        db_table = "planning_operation_instance"
        constraints = [
            UniqueConstraint(
                fields=["schedule_version", "serial", "opc_operation"],
                name="uq_planning_operation_instance_op",
            ),
            CheckConstraint(condition=Q(quantity__gt=0), name="ck_planning_operation_instance_qty_pos"),
            CheckConstraint(condition=Q(uom__in=ORDER_UNITS), name="ck_planning_operation_instance_uom"),
            interval_check("planning_operation_instance"),
            status_check("planning_operation_instance", "priority_mode", PriorityMode.values),
        ]
        indexes = [
            models.Index(fields=["order_line"], name="ix_popi_order_line"),
            models.Index(fields=["serial"], name="ix_popi_serial"),
            models.Index(fields=["opc_operation"], name="ix_popi_operation"),
            models.Index(fields=["uom"], name="ix_popi_uom"),
            models.Index(fields=["time_standard"], name="ix_popi_standard"),
            models.Index(fields=["line"], name="ix_popi_line"),
        ]

    def __str__(self) -> str:
        return f"v{self.schedule_version_id} {self.serial_id} {self.opc_operation_id}"


class CommittedAllocation(models.Model):
    """Resource use of an operation instance. EXCLUDE per schedule version (0047): no person, machine slot,
    tool
    copy or rack place is double-booked in a committed version (Gate a, PLAN-02, INV-05-05). Append-only."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    schedule_version = _fk("platform_core.ScheduleVersion")
    operation_instance = _fk("platform_core.OperationInstance")
    resource_kind = models.CharField(max_length=8, choices=ResourceKind.choices)
    resource_id = models.UUIDField()
    slot_no = models.SmallIntegerField(db_default=1)
    line = _fk("platform_core.LineInstance", null=True)
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    person_min = minutes()
    machine_min = minutes()

    class Meta:
        db_table = "planning_committed_allocation"
        constraints = _allocation_constraints("planning_committed_allocation")
        indexes = [
            models.Index(fields=["operation_instance"], name="ix_pcal_instance"),
            models.Index(fields=["resource_kind", "resource_id", "start_at"], name="ix_pcal_resource"),
            models.Index(fields=["line"], name="ix_pcal_line"),
        ]

    def __str__(self) -> str:
        return f"{self.schedule_version_id} {self.resource_kind} {self.resource_id}"


class Firmness(models.TextChoices):
    FIRM = "FIRM", "Firm"
    TENTATIVE = "TENTATIVE", "Tentative (never shown as firm)"


class CommitmentStatus(models.TextChoices):
    ON_TRACK = "ON_TRACK", "On track"
    AT_RISK = "AT_RISK", "At risk"
    LATE = "LATE", "Late"
    SUPERSEDED = "SUPERSEDED", "Superseded"


class Commitment(models.Model):
    """Versioned commitment of a serial; written only by apply (``schedule_version`` NOT NULL, unsealed
    version,
    trigger 0047). FIRM only under DEC-085 / INV-05-07 (trigger). One current commitment per serial."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    serial = _fk("platform_core.Serial")
    order_line = _fk("platform_core.CustomerOrderLine")
    version_no = models.IntegerField()
    committed_date = models.DateField()
    requested_due_date = models.DateField(null=True, blank=True)
    firmness = models.CharField(max_length=10, choices=Firmness.choices)
    schedule_version = _fk("platform_core.ScheduleVersion")
    status = models.CharField(
        max_length=10, choices=CommitmentStatus.choices, db_default=CommitmentStatus.ON_TRACK
    )
    unverified_constraints = models.JSONField(default=list)
    created_at = models.DateTimeField(db_default=Now())
    created_by = _user_fk(null=False)
    updated_at = models.DateTimeField(db_default=Now())
    row_version = models.BigIntegerField(db_default=1)

    class Meta:
        db_table = "planning_commitment"
        constraints = [
            UniqueConstraint(fields=["serial", "version_no"], name="uq_planning_commitment_version"),
            UniqueConstraint(
                fields=["serial"],
                condition=~Q(status=CommitmentStatus.SUPERSEDED),
                name="uq_planning_commitment_one_current",
            ),
            CheckConstraint(condition=Q(version_no__gte=1), name="ck_planning_commitment_version_pos"),
            status_check("planning_commitment", "firmness", Firmness.values),
            status_check("planning_commitment", "status", CommitmentStatus.values),
            *_unverified("planning_commitment", required=True),
            _row_version("planning_commitment"),
        ]
        indexes = [
            models.Index(fields=["order_line"], name="ix_pcmt_order_line"),
            models.Index(fields=["schedule_version"], name="ix_pcmt_schedule"),
            models.Index(fields=["created_by"], name="ix_pcmt_created_by"),
        ]

    def __str__(self) -> str:
        return f"{self.serial_id} v{self.version_no} {self.firmness}"


class FastTrackStatus(models.TextChoices):
    REQUESTED = "REQUESTED", "Requested"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    WITHDRAWN = "WITHDRAWN", "Withdrawn"
    EXPIRED = "EXPIRED", "Expired"


FASTTRACK_OPEN = [FastTrackStatus.REQUESTED, FastTrackStatus.APPROVED]


class FastTrackRequest(AuditColumns):
    """PLAN-04 / DEC-014 (a): approved only with a finished donor-impact run, by someone other than the
    requester;
    one open request per serial."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    serial = _fk("platform_core.Serial")
    order_line = _fk("platform_core.CustomerOrderLine")
    reason = models.CharField(max_length=500)
    valid_until = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=10, choices=FastTrackStatus.choices, db_default=FastTrackStatus.REQUESTED
    )
    donor_impact_run = _fk("platform_core.ScenarioRun", null=True)
    requested_by = _user_fk(null=False)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "planning_fasttrack_request"
        constraints = [
            UniqueConstraint(
                fields=["serial"],
                condition=Q(status__in=FASTTRACK_OPEN),
                name="uq_planning_fasttrack_request_open",
            ),
            CheckConstraint(
                condition=Q(min_length("reason", 3)), name="ck_planning_fasttrack_request_reason"
            ),
            status_check("planning_fasttrack_request", "status", FastTrackStatus.values),
            decided_by_other(
                "planning_fasttrack_request",
                [FastTrackStatus.APPROVED, FastTrackStatus.REJECTED, FastTrackStatus.EXPIRED],
                maker="requested_by",
            ),
            CheckConstraint(
                condition=~Q(status__in=[FastTrackStatus.APPROVED, FastTrackStatus.EXPIRED])
                | Q(donor_impact_run__isnull=False),
                name="ck_planning_fasttrack_request_impact_run",
            ),
            CheckConstraint(
                condition=~Q(status__in=[FastTrackStatus.REJECTED, FastTrackStatus.WITHDRAWN])
                | Q(min_length("decision_reason", 3)),
                name="ck_planning_fasttrack_request_closed_reason",
            ),
            _row_version("planning_fasttrack_request"),
        ]
        indexes = [
            models.Index(fields=["serial", "status"], name="ix_pftr_serial"),
            models.Index(fields=["order_line"], name="ix_pftr_order_line"),
            models.Index(fields=["donor_impact_run"], name="ix_pftr_impact_run"),
            models.Index(fields=["requested_by"], name="ix_pftr_requested_by"),
            models.Index(fields=["decided_by"], name="ix_pftr_decided_by"),
            *_audit_indexes("pftr"),
        ]
