"""Engineering time-study tables (PHASE_04 / 04.2): time policy (method sheet), time studies, raw observations
(append-only) with their corrections, and standard-time revisions.

Design: docs/discovery/DATA_TABLE.md "PHASE_04 / 04.1 additions" section 5; STATE_TRANSITIONS.md 7.5, 7.6;
docs/db/ERD.md section 9; time_capacity_v1 02 / 04 (PROPOSED spec); conflicts C-112 ... C-122, C-142, C-143.
Decision recommendations built in (OPEN, reversible):

* DEC-011 (a): recording now, approving / publishing later. ``TimePolicy`` is the employer's method sheet as
  data (no row is seeded; it is filled only from the signed answer). A standard reaches APPROVED only with an
  APPROVED policy revision (CHECK + trigger 0040), so no standard can be approved before the method sheet.
  Values come only from a CLOSED study (``study`` NOT NULL, trigger: C-112, no typed number); approver !=
  maker, publisher != approver != maker (INV-04-13); nothing is automatic (states start at DRAFT).
* TIME-02 / INV-04-10: person, machine, setup and wait durations are separate columns; there is no total.
* DEC-080 (N-7) recommendation: **no operator identity** in an observation - only ``operator_count`` and the
  per-person active seconds as an unnamed list (its length = ``operator_count``). The observer is the platform
  user who recorded (not the operator). No salary / cost field (C-143).
* INV-04-11: observations are append-only (only the anomaly / exclusion columns move, through their own
  actions); a correction is a new row with a reason, the original never changes.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, F, Func, Q, UniqueConstraint, Value
from django.db.models.functions import Now
from django.db.models.lookups import Exact

from platform_core.engineering.models import (
    ToolRevision,
    _audit_indexes,
    _fk,
    _json_array,
    _row_version,
    _user_fk,
    revision_constraints,
    revision_indexes,
)
from platform_core.integration.models import _jsonb_typeof_is
from platform_core.models import _json_is_object
from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import (
    DECISION_ID_PATTERN,
    SHA256_PATTERN,
    in_values,
    min_length,
    trimmed_nonempty,
)


def _seconds() -> models.DecimalField:  # type: ignore[type-arg]
    return models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)


def _minutes() -> models.DecimalField:  # type: ignore[type-arg]
    return models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)


def _qty() -> models.DecimalField:  # type: ignore[type-arg]
    return models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)


TIME_POLICY_CODE = "TIME_STUDY"


def _nonneg(*fields: str) -> Q:
    q = Q()
    for f in fields:
        q &= Q(**{f"{f}__isnull": True}) | Q(**{f"{f}__gte": 0})
    return q


# ===================================================================================== time policy (DEC-011)
class CentreMethod(models.TextChoices):
    MEDIAN = "MEDIAN", "Median"
    TRIMMED_MEAN = "TRIMMED_MEAN", "Trimmed mean"


class AllowanceBasis(models.TextChoices):
    PCT_OF_BASIC = "PCT_OF_BASIC", "% of basic time"
    PCT_OF_STANDARD = "PCT_OF_STANDARD", "% of standard time"


class AllowanceClass(models.TextChoices):
    """DEC-011 signed sheet item 4: the allowance row a standard applies (the % is the policy's data)."""

    SEATED = "SEATED", "نشسته"
    STANDING = "STANDING", "ایستاده"
    HEAVY_OR_HOT = "HEAVY_OR_HOT", "سنگین یا گرم"


class StandardBasis(models.TextChoices):
    """DEC-011 signed sheet items 1 and 7: MEASURED meets the sampling rule; an ESTIMATE is stored with the
    label «تخمین» and is never a delivery commitment (PHASE_05 never makes it FIRM)."""

    MEASURED = "MEASURED", "اندازه‌گیری‌شده"
    ESTIMATE = "ESTIMATE", "تخمین"


class RestudyCause(models.TextChoices):
    """DEC-011 signed sheet item 8: the changes that require a re-study (a material change alone does not)."""

    MACHINE_OR_TOOL = "MACHINE_OR_TOOL", "تغییر ماشین یا ابزار"
    METHOD = "METHOD", "تغییر روش"
    PERSON_COUNT = "PERSON_COUNT", "تغییر تعداد نفرات"
    PART_SHAPE = "PART_SHAPE", "تغییر شکل قطعه"


class TimePolicy(ToolRevision):
    """Versioned method sheet (sampling, centre, rating, allowance basis and rows, impact rules). A row exists
    only after the employer signs DEC-011; changing the basis needs a new revision (C-115)."""

    policy_code = models.CharField(max_length=32, db_default=TIME_POLICY_CODE)
    decision_id = models.CharField(max_length=7, blank=True, db_default="")
    sampling_rule = models.JSONField(default=dict)
    centre_method = models.CharField(max_length=16, choices=CentreMethod.choices, null=True, blank=True)
    rating_method = models.CharField(max_length=64, blank=True, db_default="")  # 'UNRATED' or a named method
    allowance_basis = models.CharField(max_length=16, choices=AllowanceBasis.choices, null=True, blank=True)
    allowance_rows = models.JSONField(default=list)
    impact_rules = models.JSONField(default=dict)

    class Meta:
        db_table = "engineering_time_policy"
        constraints = [
            *revision_constraints("engineering_time_policy", "policy_code"),
            CheckConstraint(
                condition=Q(policy_code=TIME_POLICY_CODE), name="ck_engineering_time_policy_code"
            ),
            CheckConstraint(
                condition=Q(centre_method__isnull=True) | in_values("centre_method", CentreMethod.values),
                name="ck_engineering_time_policy_centre",
            ),
            CheckConstraint(
                condition=Q(allowance_basis__isnull=True)
                | in_values("allowance_basis", AllowanceBasis.values),
                name="ck_engineering_time_policy_basis",
            ),
            CheckConstraint(
                condition=_json_is_object("sampling_rule"), name="ck_engineering_time_policy_sampling"
            ),
            CheckConstraint(
                condition=_json_array("allowance_rows"), name="ck_engineering_time_policy_allowance"
            ),
            CheckConstraint(
                condition=_json_is_object("impact_rules"), name="ck_engineering_time_policy_impact"
            ),
            # submitted / decided only as a complete sheet that cites the employer's decision
            CheckConstraint(
                condition=Q(status="DRAFT")
                | (
                    Q(decision_id__regex=DECISION_ID_PATTERN)
                    & Q(centre_method__isnull=False, allowance_basis__isnull=False)
                    & Q(trimmed_nonempty("rating_method"))
                ),
                name="ck_engineering_time_policy_complete",
            ),
        ]
        indexes = revision_indexes("etpol")


# ===================================================================================== study
class ObservationType(models.TextChoices):
    REPETITIVE_UNIT = "REPETITIVE_UNIT", "Repetitive unit"
    BATCH = "BATCH", "Batch"
    SETUP = "SETUP", "Setup"
    MANUAL = "MANUAL", "Manual"
    MACHINE_ACTIVE = "MACHINE_ACTIVE", "Machine active"
    WAIT = "WAIT", "Wait"


class StudyStatus(models.TextChoices):
    STUDY_PLANNED = "STUDY_PLANNED", "Planned"
    COLLECTING = "COLLECTING", "Collecting"
    CLOSED = "CLOSED", "Closed"
    CANCELLED = "CANCELLED", "Cancelled (observations kept)"


class TimeStudy(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    study_no = models.CharField(max_length=32)
    opc_operation = _fk("platform_core.OpcOperation")
    opc_revision = _fk("platform_core.OpcRevision")  # = the operation's revision (trigger 0040)
    style_revision = _fk("platform_core.StyleRevision")  # = the OPC revision's style revision (trigger)
    purpose = models.TextField()
    observation_type = models.CharField(max_length=16, choices=ObservationType.choices)
    method_text = models.TextField(blank=True, db_default="")
    output_uom = _fk("platform_core.MaterialUom", null=True)
    resource_config = models.JSONField(default=dict)  # persons, machine class, tool refs (no person identity)
    planned_sample_note = models.TextField(blank=True, db_default="")  # sampling rule: DEC-011 (note only)
    owner = _user_fk(null=False)
    observer_ids = models.JSONField(default=list)  # platform users who record (never operators, DEC-080)
    status = models.CharField(
        max_length=16, choices=StudyStatus.choices, db_default=StudyStatus.STUDY_PLANNED
    )
    closed_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "engineering_time_study"
        constraints = [
            UniqueConstraint(fields=["study_no"], name="uq_engineering_time_study_no"),
            CheckConstraint(condition=trimmed_nonempty("study_no"), name="ck_engineering_time_study_no"),
            CheckConstraint(condition=min_length("purpose", 3), name="ck_engineering_time_study_purpose"),
            CheckConstraint(
                condition=in_values("observation_type", ObservationType.values),
                name="ck_engineering_time_study_type",
            ),
            CheckConstraint(
                condition=_json_is_object("resource_config"), name="ck_engineering_time_study_config"
            ),
            CheckConstraint(
                condition=_json_array("observer_ids"), name="ck_engineering_time_study_observers"
            ),
            CheckConstraint(
                condition=in_values("status", StudyStatus.values), name="ck_engineering_time_study_status"
            ),
            CheckConstraint(
                condition=~Q(status=StudyStatus.CLOSED) | Q(closed_at__isnull=False),
                name="ck_engineering_time_study_closed_at",
            ),
            CheckConstraint(
                condition=~Q(status=StudyStatus.CANCELLED) | Q(min_length("cancel_reason", 3)),
                name="ck_engineering_time_study_cancel_reason",
            ),
            _row_version("engineering_time_study"),
        ]
        indexes = [
            models.Index(fields=["opc_operation"], name="ix_etstudy_operation"),
            models.Index(fields=["opc_revision"], name="ix_etstudy_opc_rev"),
            models.Index(fields=["style_revision"], name="ix_etstudy_style_rev"),
            models.Index(fields=["output_uom"], name="ix_etstudy_uom"),
            models.Index(fields=["owner"], name="ix_etstudy_owner"),
            models.Index(fields=["status"], name="ix_etstudy_status"),
            *_audit_indexes("etstudy"),
        ]


# ===================================================================================== raw observations
class ObservationKind(models.TextChoices):
    REPETITIVE_UNIT = "REPETITIVE_UNIT", "Repetitive unit"
    BATCH = "BATCH", "Batch"
    SETUP = "SETUP", "Setup"
    MANUAL = "MANUAL", "Manual"
    MACHINE_ACTIVE = "MACHINE_ACTIVE", "Machine active"
    WAIT = "WAIT", "Wait"
    REWORK = "REWORK", "Rework (reason code)"
    SCRAP = "SCRAP", "Scrap (reason code)"
    DOWNTIME = "DOWNTIME", "Downtime (reason code)"


class SkillStatus(models.TextChoices):
    UNKNOWN = "UNKNOWN", "Unknown"
    TRAINED = "TRAINED", "Trained"
    LEARNER = "LEARNER", "Learner"


class Exclusion(models.TextChoices):
    NONE = "NONE", "Included"
    REQUESTED = "REQUESTED", "Exclusion requested"
    APPROVED = "APPROVED", "Excluded (stays stored)"
    REJECTED = "REJECTED", "Exclusion rejected"


# '$[*] ? (@.type() != "number" || @ < 0)': every per-person value is a non-negative number
_BAD_PERSON_SECONDS = Func(
    F("person_active_seconds"),
    Value('$[*] ? (@.type() != "number" || @ < 0)'),
    function="jsonb_path_exists",
    output_field=models.BooleanField(),
)
_PERSON_COUNT = Func(
    F("person_active_seconds"), function="jsonb_array_length", output_field=models.IntegerField()
)


class TimeObservation(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    time_study = _fk("platform_core.TimeStudy")
    observation_kind = models.CharField(max_length=16, choices=ObservationKind.choices)
    reason_code = models.CharField(max_length=32, blank=True, db_default="")
    start_utc = models.DateTimeField()
    end_utc = models.DateTimeField()
    elapsed_seconds = models.DecimalField(max_digits=12, decimal_places=3)
    quantity_input = _qty()
    quantity_good = _qty()
    quantity_scrap = _qty()
    person_active_seconds = models.JSONField(default=list)  # one unnamed number per person (DEC-080)
    operator_count = models.SmallIntegerField()
    # DEC-011 item 1: the operator's number inside this study (1..99) - a study-local label, never a person's
    # identity (DEC-080); used only to count distinct operators of the sample
    operator_no = models.SmallIntegerField(null=True, blank=True)
    skill_status = models.CharField(max_length=8, choices=SkillStatus.choices, db_default=SkillStatus.UNKNOWN)
    machine_busy_seconds = _seconds()
    waiting_seconds = _seconds()
    setup_seconds = _seconds()
    batch_ref = models.CharField(max_length=64, blank=True, db_default="")
    batch_size = _qty()
    machine_ref = models.CharField(
        max_length=64, blank=True, db_default=""
    )  # machine / class, never a person
    condition_note = models.TextField(blank=True, db_default="")
    observer = _user_fk(null=False)  # the platform user who recorded (not the operator)
    recorded_at = models.DateTimeField(db_default=Now())
    source_hash = models.CharField(max_length=64, blank=True, db_default="")
    idempotency_key = models.UUIDField()
    # the only moving columns (own actions; STATE_TRANSITIONS 7.5)
    anomaly_flag = models.BooleanField(db_default=False)
    anomaly_reason = models.TextField(blank=True, db_default="")
    exclusion = models.CharField(max_length=10, choices=Exclusion.choices, db_default=Exclusion.NONE)
    exclusion_requested_by = _user_fk()
    exclusion_requested_at = models.DateTimeField(null=True, blank=True)
    exclusion_decided_by = _user_fk()
    exclusion_decided_at = models.DateTimeField(null=True, blank=True)
    exclusion_reason = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "engineering_time_observation"
        constraints = [
            UniqueConstraint(
                fields=["time_study", "idempotency_key"], name="uq_engineering_time_observation_key"
            ),
            CheckConstraint(
                condition=in_values("observation_kind", ObservationKind.values),
                name="ck_engineering_time_observation_kind",
            ),
            CheckConstraint(
                condition=~Q(observation_kind__in=["REWORK", "SCRAP", "DOWNTIME"])
                | Q(trimmed_nonempty("reason_code")),
                name="ck_engineering_time_observation_reason_code",
            ),
            CheckConstraint(
                condition=Q(end_utc__gt=F("start_utc")),
                name="ck_engineering_time_observation_end_after_start",
            ),
            CheckConstraint(
                condition=Q(elapsed_seconds__gte=0)
                & _nonneg("machine_busy_seconds", "waiting_seconds", "setup_seconds"),
                name="ck_engineering_time_observation_seconds",
            ),
            CheckConstraint(
                condition=_nonneg("quantity_input", "quantity_good", "quantity_scrap")
                & (
                    Q(quantity_input__isnull=True)
                    | Q(quantity_good__isnull=True)
                    | Q(quantity_scrap__isnull=True)
                    | Q(quantity_input__gte=F("quantity_good") + F("quantity_scrap"))
                ),
                name="ck_engineering_time_observation_quantities",
            ),
            CheckConstraint(
                condition=Q(batch_size__isnull=True) | Q(batch_size__gt=0),
                name="ck_engineering_time_observation_batch_size",
            ),
            CheckConstraint(
                condition=Q(_jsonb_typeof_is("person_active_seconds", "array"))
                & Q(Exact(_BAD_PERSON_SECONDS, False)),
                name="ck_engineering_time_observation_person_seconds",
            ),
            CheckConstraint(
                condition=Q(operator_count__gte=0) & Q(Exact(_PERSON_COUNT, F("operator_count"))),
                name="ck_engineering_time_observation_operator_count",
            ),
            CheckConstraint(
                condition=Q(operator_no__isnull=True) | Q(operator_no__gte=1, operator_no__lte=99),
                name="ck_engineering_time_observation_operator_no",
            ),
            CheckConstraint(
                condition=in_values("skill_status", SkillStatus.values),
                name="ck_engineering_time_observation_skill",
            ),
            CheckConstraint(
                condition=Q(source_hash="") | Q(source_hash__regex=SHA256_PATTERN),
                name="ck_engineering_time_observation_source_hash",
            ),
            CheckConstraint(
                condition=~Q(anomaly_flag=True) | Q(min_length("anomaly_reason", 3)),
                name="ck_engineering_time_observation_anomaly_reason",
            ),
            CheckConstraint(
                condition=in_values("exclusion", Exclusion.values),
                name="ck_engineering_time_observation_exclusion",
            ),
            CheckConstraint(
                condition=Q(exclusion=Exclusion.NONE)
                | Q(
                    anomaly_flag=True,
                    exclusion_requested_by__isnull=False,
                    exclusion_requested_at__isnull=False,
                ),
                name="ck_engineering_time_observation_exclusion_requested",
            ),
            # TC04: the exclusion is decided by someone other than the observer and the requester
            CheckConstraint(
                condition=~Q(exclusion__in=[Exclusion.APPROVED, Exclusion.REJECTED])
                | (
                    Q(exclusion_decided_by__isnull=False, exclusion_decided_at__isnull=False)
                    & ~Q(exclusion_decided_by=F("observer"))
                    & ~Q(exclusion_decided_by=F("exclusion_requested_by"))
                    & Q(min_length("exclusion_reason", 3))
                ),
                name="ck_engineering_time_observation_exclusion_decided",
            ),
            _row_version("engineering_time_observation"),
        ]
        indexes = [
            models.Index(fields=["time_study", "start_utc"], name="ix_etobs_study"),
            models.Index(fields=["observer"], name="ix_etobs_observer"),
            models.Index(fields=["exclusion_requested_by"], name="ix_etobs_excl_req_by"),
            models.Index(fields=["exclusion_decided_by"], name="ix_etobs_excl_dec_by"),
            *_audit_indexes("etobs"),
        ]


class TimeObservationCorrection(models.Model):
    """Append-only correction of one observation; the newest ``sequence_no`` is the effective value."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    observation = _fk("platform_core.TimeObservation")
    sequence_no = models.IntegerField()
    corrected_payload = models.JSONField()  # same field names as the observation (no identity, DEC-080)
    reason = models.TextField()
    idempotency_key = models.UUIDField()
    created_by = _user_fk(null=False)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "engineering_time_observation_correction"
        constraints = [
            UniqueConstraint(
                fields=["observation", "sequence_no"], name="uq_engineering_time_obs_correction_seq"
            ),
            UniqueConstraint(
                fields=["observation", "idempotency_key"], name="uq_engineering_time_obs_correction_key"
            ),
            CheckConstraint(condition=Q(sequence_no__gte=1), name="ck_engineering_time_obs_correction_seq"),
            CheckConstraint(
                condition=_json_is_object("corrected_payload"),
                name="ck_engineering_time_obs_correction_payload",
            ),
            CheckConstraint(
                condition=min_length("reason", 3), name="ck_engineering_time_obs_correction_reason"
            ),
        ]
        indexes = [models.Index(fields=["created_by"], name="ix_etcorr_created_by")]

    def __str__(self) -> str:
        return f"{self.observation_id} #{self.sequence_no}"


# ===================================================================================== standard time
class StandardStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft (never shown as approved)"
    UNDER_REVIEW = "UNDER_REVIEW", "Under review"
    APPROVED = "APPROVED", "Approved (DEC-011)"
    PUBLISHED = "PUBLISHED", "Published (= ACTIVE of STATE_EVENT)"
    SUPERSEDED = "SUPERSEDED", "Superseded"
    REJECTED = "REJECTED", "Rejected"


STANDARD_DECIDED = ["APPROVED", "PUBLISHED", "SUPERSEDED", "REJECTED"]
STANDARD_PUBLISHED = ["PUBLISHED", "SUPERSEDED"]
STANDARD_SCOPE = ["style_revision", "opc_operation", "method_key", "resource_config_hash"]


class TimeStandard(ToolRevision):
    """Standard-time revision of one exact scope (C-118: style revision + operation + method + resource
    configuration). ``parent_revision`` = the previous revision of the same scope."""

    status = models.CharField(max_length=12, choices=StandardStatus.choices, db_default=StandardStatus.DRAFT)
    standard_no = models.CharField(max_length=32)
    style_revision = _fk("platform_core.StyleRevision")
    opc_operation = _fk("platform_core.OpcOperation")
    method_key = models.CharField(max_length=64)
    resource_config_hash = models.CharField(max_length=64)
    equivalence_scope = models.JSONField(null=True, blank=True)  # explicit approved list only (DEC-011)
    output_uom = _fk("platform_core.MaterialUom", null=True)
    std_person_min_per_unit = _minutes()
    std_machine_min_per_unit = _minutes()
    setup_person_min_per_batch = _minutes()
    setup_machine_min_per_batch = _minutes()
    wait_calendar_min = _minutes()
    policy_revision = _fk("platform_core.TimePolicy", null=True)
    study = _fk("platform_core.TimeStudy")  # values only from observations (C-112)
    sample_set_hash = models.CharField(max_length=64, blank=True, db_default="")
    sample_count = models.IntegerField(db_default=0)
    statistics = models.JSONField(default=dict)  # count, median, min, max, dispersion per duration
    published_by = _user_fk()
    published_at = models.DateTimeField(null=True, blank=True)
    effective_from_utc = models.DateTimeField(null=True, blank=True)
    revalidation_required = models.BooleanField(db_default=False)
    revalidation_reason = models.TextField(blank=True, db_default="")
    # DEC-011 signed sheet (migration 0063): basis (MEASURED / ESTIMATE «تخمین»), the allowance row applied
    # to the person durations (basic time = the medians in ``statistics``), and the re-study cause of the flag
    basis = models.CharField(max_length=10, choices=StandardBasis.choices, db_default=StandardBasis.MEASURED)
    allowance_class = models.CharField(max_length=16, blank=True, db_default="")
    allowance_fraction = models.DecimalField(max_digits=6, decimal_places=4, null=True, blank=True)
    revalidation_cause = models.CharField(max_length=16, blank=True, db_default="")

    class Meta:
        db_table = "engineering_time_standard"
        constraints = [
            UniqueConstraint(fields=[*STANDARD_SCOPE, "revision_no"], name="uq_engineering_time_standard_no"),
            UniqueConstraint(
                fields=STANDARD_SCOPE,
                condition=Q(status=StandardStatus.PUBLISHED),
                name="uq_engineering_time_standard_one_published",
            ),
            UniqueConstraint(fields=["standard_no"], name="uq_engineering_time_standard_standard_no"),
            CheckConstraint(
                condition=trimmed_nonempty("standard_no"), name="ck_engineering_time_standard_standard_no"
            ),
            CheckConstraint(condition=Q(revision_no__gte=1), name="ck_engineering_time_standard_no_pos"),
            CheckConstraint(
                condition=in_values("status", StandardStatus.values),
                name="ck_engineering_time_standard_status",
            ),
            CheckConstraint(
                condition=~Q(parent_revision=F("id")), name="ck_engineering_time_standard_not_own_parent"
            ),
            CheckConstraint(
                condition=Q(revision_no=1) | Q(min_length("change_reason", 3)),
                name="ck_engineering_time_standard_change_reason",
            ),
            CheckConstraint(
                condition=trimmed_nonempty("method_key"), name="ck_engineering_time_standard_method"
            ),
            CheckConstraint(
                condition=Q(resource_config_hash__regex=SHA256_PATTERN),
                name="ck_engineering_time_standard_config_hash",
            ),
            CheckConstraint(
                condition=Q(sample_set_hash="") | Q(sample_set_hash__regex=SHA256_PATTERN),
                name="ck_engineering_time_standard_sample_hash",
            ),
            CheckConstraint(
                condition=_nonneg(
                    "std_person_min_per_unit",
                    "std_machine_min_per_unit",
                    "setup_person_min_per_batch",
                    "setup_machine_min_per_batch",
                    "wait_calendar_min",
                ),
                name="ck_engineering_time_standard_durations",
            ),
            CheckConstraint(
                condition=Q(sample_count__gte=0), name="ck_engineering_time_standard_sample_count"
            ),
            CheckConstraint(
                condition=_json_is_object("statistics"), name="ck_engineering_time_standard_statistics"
            ),
            CheckConstraint(
                condition=Q(equivalence_scope__isnull=True)
                | Q(_jsonb_typeof_is("equivalence_scope", "array")),
                name="ck_engineering_time_standard_equivalence",
            ),
            CheckConstraint(
                condition=Q(status=StandardStatus.DRAFT)
                | Q(submitted_by__isnull=False, submitted_at__isnull=False),
                name="ck_engineering_time_standard_submitted_pair",
            ),
            # INV-04-13: approver != maker; publisher != approver and != maker
            CheckConstraint(
                condition=~Q(status__in=STANDARD_DECIDED)
                | (
                    Q(decided_by__isnull=False, decided_at__isnull=False, created_by__isnull=False)
                    & ~Q(decided_by=F("created_by"))
                ),
                name="ck_engineering_time_standard_decided_by_other",
            ),
            CheckConstraint(
                condition=~Q(status=StandardStatus.REJECTED) | Q(min_length("decision_reason", 3)),
                name="ck_engineering_time_standard_rejected_reason",
            ),
            CheckConstraint(
                condition=(
                    Q(status__in=STANDARD_PUBLISHED)
                    & Q(
                        published_by__isnull=False,
                        published_at__isnull=False,
                        effective_from_utc__isnull=False,
                    )
                    & ~Q(published_by=F("decided_by"))
                    & ~Q(published_by=F("created_by"))
                )
                | (
                    ~Q(status__in=STANDARD_PUBLISHED)
                    & Q(published_by__isnull=True, published_at__isnull=True)
                ),
                name="ck_engineering_time_standard_published_by_other",
            ),
            # DEC-011 (a): no approval without an approved method sheet (the trigger checks it is APPROVED)
            CheckConstraint(
                condition=~Q(status__in=["APPROVED", "PUBLISHED", "SUPERSEDED"])
                | Q(policy_revision__isnull=False),
                name="ck_engineering_time_standard_policy",
            ),
            CheckConstraint(
                condition=Q(revalidation_required=False)
                | (Q(status__in=STANDARD_PUBLISHED) & Q(min_length("revalidation_reason", 3))),
                name="ck_engineering_time_standard_revalidation",
            ),
            CheckConstraint(
                condition=in_values("basis", StandardBasis.values), name="ck_engineering_time_standard_basis"
            ),
            CheckConstraint(
                condition=(Q(allowance_class="") & Q(allowance_fraction__isnull=True))
                | (
                    in_values("allowance_class", AllowanceClass.values)
                    & Q(allowance_fraction__gte=0, allowance_fraction__lt=1)
                ),
                name="ck_engineering_time_standard_allowance",
            ),
            # DEC-011 item 8: a cause only with the flag; MATERIAL is never a cause
            CheckConstraint(
                condition=(Q(revalidation_cause="") | Q(revalidation_required=True))
                & (Q(revalidation_cause="") | in_values("revalidation_cause", RestudyCause.values)),
                name="ck_engineering_time_standard_restudy_cause",
            ),
            _row_version("engineering_time_standard"),
        ]
        indexes = [
            models.Index(fields=["opc_operation", "status"], name="ix_etstd_operation"),
            models.Index(fields=["style_revision"], name="ix_etstd_style_rev"),
            models.Index(fields=["output_uom"], name="ix_etstd_uom"),
            models.Index(fields=["policy_revision"], name="ix_etstd_policy"),
            models.Index(fields=["study"], name="ix_etstd_study"),
            models.Index(fields=["published_by"], name="ix_etstd_published_by"),
            *revision_indexes("etstd"),
        ]


# ========================================================================== style time group (DEC-011 item 6)
STYLE_TIME_GROUP_CODE_PATTERN = r"^[A-Z][A-Z0-9_-]{1,31}$"


class StyleTimeGroup(ToolRevision):
    """DEC-011 signed sheet item 6 (migration 0064): "a time may be reused for other styles in groups
    approved by engineering". A revision of one group (``group_code``): engineering drafts it with its
    member styles, the head of engineering approves it (maker != approver, fresh MFA); a new revision
    supersedes the approved one. Only an APPROVED group lets a published standard of one member style
    stand for the same operation of another (``time_groups.find_reusable``)."""

    group_code = models.CharField(max_length=32)
    name_fa = models.CharField(max_length=200)

    class Meta:
        db_table = "engineering_style_time_group"
        constraints = [
            *revision_constraints("engineering_style_time_group", "group_code"),
            CheckConstraint(
                condition=Q(group_code__regex=STYLE_TIME_GROUP_CODE_PATTERN),
                name="ck_engineering_style_time_group_code",
            ),
            CheckConstraint(
                condition=trimmed_nonempty("name_fa"), name="ck_engineering_style_time_group_name"
            ),
        ]
        indexes = revision_indexes("estg")


class StyleTimeGroupMember(models.Model):
    """One member style of a group revision; inserted only while the group is DRAFT, append-only (0064)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    group = _fk("platform_core.StyleTimeGroup")
    style = _fk("platform_core.Style")
    created_by = _user_fk(null=False)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "engineering_style_time_group_member"
        constraints = [
            UniqueConstraint(fields=["group", "style"], name="uq_engineering_style_time_group_member"),
        ]
        indexes = [
            models.Index(fields=["style"], name="ix_estgm_style"),
            models.Index(fields=["created_by"], name="ix_estgm_created_by"),
        ]

    def __str__(self) -> str:
        return f"{self.group_id} / {self.style_id}"
