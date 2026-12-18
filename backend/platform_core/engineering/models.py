"""Engineering module tables (PHASE_03 / 03.2): DXF artifacts and extraction runs, die candidates, the legacy
die tracker evidence and its links, dies, the die-code rule and registry, die revisions and compatibility,
cliches (+ revisions, conflicts), jigs, skiving plans, engineering change requests, technical packages,
tool fabrication requests and the tool location read model.

Design: docs/discovery/DATA_TABLE.md (PHASE_03 additions + 03.2 result), STATE_TRANSITIONS.md section 6,
docs/db/ERD.md section 8. Decisions built in (control/decisions/DECISION_LOG.md, 2026-12-07):

* DEC-007 C (hybrid): new dies live only in the system. The legacy die tracker is imported read-only as
  evidence (``DieTrackerEntry``, provenance LEG: batch hash + sheet + row) and matched one by one to dies
  through ``DieTrackerLink`` (SUGGESTED -> CONFIRMED / REJECTED, CONFIRMED -> REVOKED). Inconsistencies go to
  the platform conflict queue (``platform_conflict_item``, source ``legacy_die_tracker_xlsx``). Nothing is
  written back to Excel.
* DEC-008 B: die code = P (4) + T (2, product type) + product number (4) + material (``01`` wood / ``02``
  metal) + sequence (2) = 14 digits; the same (product, die name, material) reuses its code.
  ``DieCodeRuleRevision`` (DRAFT -> ACTIVE -> RETIRED, activated by an approver who is not the maker, only
  after a complete golden run) holds P; ``DieCodeTypeSegment`` maps a product type to T. **No P or T value is
  seeded or in Git**: rule data are loaded on the server. ``DieCode`` is the registry (UNIQUE code; RESERVED
  -> CONFIRMED after the item exists in Rahkaran, or CANCELLED). Legacy codes are LEGACY rows, never
  corrected; codes that break the rule carry ``legacy_exception`` + reason. Malformed raw codes (13 digits, 4
  characters) stay text on the tracker entry (``die_code_raw`` + ``code_validation``); they never enter a
  Code14 column.
* DEC-009 A: every cliche row is imported; a code on several rows with different dimensions / brand becomes
  DISPUTED variants + one OPEN ``ClicheConflict``. UNIQUE code only among ACTIVE cliches. A DISPUTED cliche is
  refused in a technical package and a fabrication request (DB guard, 0031).
* DEC-029 A (no maker-checker): a DXF artifact is identified by its SHA-256 (UNIQUE); at most one
  CURRENT_APPROVED per (style revision, purpose); the registrant may approve his own file (no SoD CHECK here).
  The raw ``$INSUNITS`` code is stored as read and mapped to a source unit; geometry is never assumed to be
  mm.
* DEC-063 (REJECTED): a technical package goes up to APPROVED; RELEASED exists in the enum but the DB guard
  refuses it until PHASE_04 (BOM / OPC).
* DEC-065 (OPEN): skiving F label and thickness are separate nullable columns, no conversion, no FK.
* DEC-066 / DEC-067 (OPEN): no watched-folder table, no "at risk" column.

Units: DXF-derived numbers (bounding boxes) are in the file's own unit (``bbox_unit``); engineering dimensions
(die/jig/skiving revisions, cliches) are normalised to **millimetres** (``*_mm``, numeric). Cliche source
values in cm are kept next to the mm value with their unit, and a CHECK proves mm = cm x 10.

Triggers, deferred constraint triggers and FK renaming: migration 0031 (``0031_phase03_db_guards``).
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint
from django.db.models.functions import Coalesce, Concat, Now

from platform_core.code14 import Code14Field, code14_check_constraint
from platform_core.integration.models import _jsonb_typeof_is
from platform_core.models import _json_is_object
from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import (
    DECISION_ID_PATTERN,
    SHA256_PATTERN,
    ProvenanceKind,
    SourceProvenance,
    in_values,
    min_length,
    provenance_constraints,
    provenance_indexes,
    trimmed_nonempty,
)

DIE_CODE_NAMESPACE = "die_code"
TWO_DIGITS = r"^[0-9]{2}$"
FOUR_DIGITS = r"^[0-9]{4}$"
LEGACY_ACI1_RULE = "LEGACY_ACI1_V1"  # C-77: exact legacy grouping (entity colour ACI 1, group size > 2)


def _user_fk(*, null: bool = True) -> models.ForeignKey:  # type: ignore[type-arg]
    return models.ForeignKey(
        "platform_core.User",
        on_delete=models.PROTECT,
        null=null,
        blank=null,
        related_name="+",
        db_index=False,
    )


def _fk(to: str, *, null: bool = False) -> models.ForeignKey:  # type: ignore[type-arg]
    return models.ForeignKey(
        to, on_delete=models.PROTECT, null=null, blank=null, related_name="+", db_index=False
    )


def _row_version(stem: str) -> CheckConstraint:
    return CheckConstraint(condition=Q(row_version__gte=1), name=f"ck_{stem}_row_version_pos")


def _audit_indexes(short: str) -> list[models.Index]:
    return [
        models.Index(fields=["created_by"], name=f"ix_{short}_created_by"),
        models.Index(fields=["updated_by"], name=f"ix_{short}_updated_by"),
    ]


def _json_array(field: str) -> Q:
    return Q(_jsonb_typeof_is(field, "array"))


def _positive_or_null(field: str) -> Q:
    return Q(**{f"{field}__isnull": True}) | Q(**{f"{field}__gt": 0})


def _mm() -> models.DecimalField:  # type: ignore[type-arg]
    return models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)


# ===================================================================================== shared vocabularies
class SourceUnit(models.TextChoices):
    """DXF ``$INSUNITS`` mapped to a unit (C-103). Real samples carry 5 = cm (PHASE_03_SOURCE_FACTS C)."""

    UNITLESS = "UNITLESS", "Unitless (INSUNITS 0)"
    INCH = "INCH", "Inch (INSUNITS 1)"
    FOOT = "FOOT", "Foot (INSUNITS 2)"
    MM = "MM", "Millimetre (INSUNITS 4)"
    CM = "CM", "Centimetre (INSUNITS 5)"
    M = "M", "Metre (INSUNITS 6)"
    UNKNOWN = "UNKNOWN", "Header missing or another code (warning UNITS_UNKNOWN)"


# INSUNITS code -> unit. Anything else (incl. NULL) is UNKNOWN; the parser never assumes millimetres.
INSUNITS_MAP: dict[int, str] = {0: "UNITLESS", 1: "INCH", 2: "FOOT", 4: "MM", 5: "CM", 6: "M"}


class ToolKind(models.TextChoices):
    DIE = "DIE", "Die (تیغه)"
    CLICHE = "CLICHE", "Cliche (کلیشه)"
    JIG = "JIG", "Jig (مقر)"
    SKIVING = "SKIVING", "Skiving plan (لیویس)"


class RevisionStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    SUBMITTED = "SUBMITTED", "Submitted"
    APPROVED = "APPROVED", "Approved (immutable)"
    REJECTED = "REJECTED", "Rejected"
    SUPERSEDED = "SUPERSEDED", "Superseded by a newer approved revision"


class ToolRevision(AuditColumns):
    """Common revision pattern of every tool (C-94, STATE_TRANSITIONS 6.3). Maker != checker (DEC-032)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    revision_no = models.IntegerField()
    parent_revision = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="+", db_index=False
    )
    change_reason = models.TextField(blank=True, db_default="")
    status = models.CharField(max_length=12, choices=RevisionStatus.choices, db_default=RevisionStatus.DRAFT)
    submitted_by = _user_fk()
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.TextField(blank=True, db_default="")

    class Meta:
        abstract = True


def revision_constraints(stem: str, owner: str) -> list[models.BaseConstraint]:
    decided = [RevisionStatus.APPROVED, RevisionStatus.SUPERSEDED, RevisionStatus.REJECTED]
    return [
        UniqueConstraint(fields=[owner, "revision_no"], name=f"uq_{stem}_no"),
        UniqueConstraint(
            fields=[owner], condition=Q(status=RevisionStatus.APPROVED), name=f"uq_{stem}_one_approved"
        ),
        CheckConstraint(condition=Q(revision_no__gte=1), name=f"ck_{stem}_no_pos"),
        CheckConstraint(condition=in_values("status", RevisionStatus.values), name=f"ck_{stem}_status"),
        CheckConstraint(condition=~Q(parent_revision=F("id")), name=f"ck_{stem}_not_own_parent"),
        # a later revision states why it changes (>= 3 characters, STATE_TRANSITIONS 6.3)
        CheckConstraint(
            condition=Q(revision_no=1) | Q(min_length("change_reason", 3)), name=f"ck_{stem}_change_reason"
        ),
        CheckConstraint(
            condition=Q(status=RevisionStatus.DRAFT)
            | Q(submitted_by__isnull=False, submitted_at__isnull=False),
            name=f"ck_{stem}_submitted_pair",
        ),
        # maker-checker (DEC-032, INV-03-09): the decider is named and is not the maker
        CheckConstraint(
            condition=~Q(status__in=decided)
            | (
                Q(decided_by__isnull=False, decided_at__isnull=False, created_by__isnull=False)
                & ~Q(decided_by=F("created_by"))
            ),
            name=f"ck_{stem}_decided_by_other",
        ),
        CheckConstraint(
            condition=~Q(status=RevisionStatus.REJECTED) | Q(min_length("decision_reason", 3)),
            name=f"ck_{stem}_rejected_reason",
        ),
        _row_version(stem),
    ]


def revision_indexes(short: str) -> list[models.Index]:
    return [
        models.Index(fields=["parent_revision"], name=f"ix_{short}_parent"),
        models.Index(fields=["submitted_by"], name=f"ix_{short}_submitted_by"),
        models.Index(fields=["decided_by"], name=f"ix_{short}_decided_by"),
        *_audit_indexes(short),
    ]


class ToolRefColumns(models.Model):
    """Typed reference to one tool (real FKs, one per kind) + ``tool_id`` = the referenced id (CHECK), so a
    single partial UNIQUE / projection key can use (tool_kind, tool_id)."""

    tool_kind = models.CharField(max_length=8, choices=ToolKind.choices)
    tool_id = models.UUIDField()
    die = _fk("platform_core.Die", null=True)
    cliche = _fk("platform_core.Cliche", null=True)
    jig = _fk("platform_core.Jig", null=True)
    skiving_plan = _fk("platform_core.SkivingPlan", null=True)

    class Meta:
        abstract = True


def tool_ref_constraints(stem: str) -> list[CheckConstraint]:
    def one(kind: str, field: str) -> Q:
        others = {f"{o}__isnull": True for o in ("die", "cliche", "jig", "skiving_plan") if o != field}
        return Q(tool_kind=kind, **{f"{field}__isnull": False}, **others) & Q(tool_id=F(field))

    return [
        CheckConstraint(condition=in_values("tool_kind", ToolKind.values), name=f"ck_{stem}_tool_kind"),
        CheckConstraint(
            condition=one("DIE", "die")
            | one("CLICHE", "cliche")
            | one("JIG", "jig")
            | one("SKIVING", "skiving_plan"),
            name=f"ck_{stem}_tool_ref",
        ),
    ]


def tool_ref_indexes(short: str) -> list[models.Index]:
    return [
        models.Index(fields=["die"], name=f"ix_{short}_die"),
        models.Index(fields=["cliche"], name=f"ix_{short}_cliche"),
        models.Index(fields=["jig"], name=f"ix_{short}_jig"),
        models.Index(fields=["skiving_plan"], name=f"ix_{short}_skiving"),
        models.Index(fields=["tool_kind", "tool_id"], name=f"ix_{short}_tool"),
    ]


# ===================================================================================== DXF (DEC-029)
class DxfPurpose(models.TextChoices):
    PATTERN = "PATTERN", "Pattern (الگو)"
    DIE = "DIE", "Die layout"
    JIG = "JIG", "Jig (مقر)"
    SKIVING = "SKIVING", "Skiving (لیویس)"
    CLICHE_PLACEMENT = "CLICHE_PLACEMENT", "Cliche placement"
    OTHER = "OTHER", "Other / not classified yet"


# DEC-029: CURRENT_APPROVED exists per (style revision, purpose) for these four purposes only
APPROVABLE_PURPOSES = ["PATTERN", "DIE", "JIG", "SKIVING"]


class DxfArtifactStatus(models.TextChoices):
    REGISTERED = "REGISTERED", "Registered"
    CURRENT_APPROVED = "CURRENT_APPROVED", "Current approved revision (DEC-029)"
    SUPERSEDED = "SUPERSEDED", "Superseded by a newer approved file"
    REJECTED = "REJECTED", "Rejected"


class DxfArtifact(AuditColumns):
    """A DXF file that passed the PHASE_01 quarantined upload; identity = SHA-256 of the bytes (C-98, T06)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document_revision = _fk("platform_core.DocumentRevision")
    sha256 = models.CharField(max_length=64)
    original_name = models.CharField(max_length=255)
    aliases = models.JSONField(default=list)  # other file names of the same bytes (C-23 / C-98)
    purpose = models.CharField(max_length=20, choices=DxfPurpose.choices, db_default=DxfPurpose.OTHER)
    style_revision = _fk("platform_core.StyleRevision", null=True)
    filename_version_hint = models.CharField(max_length=64, blank=True, db_default="")  # shown only (DEC-029)
    dxf_version = models.CharField(max_length=16, blank=True, db_default="")  # $ACADVER, e.g. AC1027
    insunits_code = models.SmallIntegerField(null=True, blank=True)  # $INSUNITS exactly as read
    source_unit = models.CharField(max_length=8, choices=SourceUnit.choices, db_default=SourceUnit.UNKNOWN)
    status = models.CharField(
        max_length=16, choices=DxfArtifactStatus.choices, db_default=DxfArtifactStatus.REGISTERED
    )
    approved_by = _user_fk()  # DEC-029: may be the registrant (no maker-checker)
    approved_at = models.DateTimeField(null=True, blank=True)
    superseded_at = models.DateTimeField(null=True, blank=True)
    rejected_reason = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "engineering_dxf_artifact"
        constraints = [
            UniqueConstraint(fields=["sha256"], name="uq_engineering_dxf_artifact_sha256"),
            UniqueConstraint(
                fields=["style_revision", "purpose"],
                condition=Q(status=DxfArtifactStatus.CURRENT_APPROVED),
                name="uq_engineering_dxf_artifact_one_current",
            ),
            CheckConstraint(condition=Q(sha256__regex=SHA256_PATTERN), name="ck_engineering_dxf_sha256_fmt"),
            CheckConstraint(condition=trimmed_nonempty("original_name"), name="ck_engineering_dxf_name"),
            CheckConstraint(condition=_json_array("aliases"), name="ck_engineering_dxf_aliases_array"),
            CheckConstraint(
                condition=in_values("purpose", DxfPurpose.values), name="ck_engineering_dxf_purpose"
            ),
            CheckConstraint(
                condition=in_values("source_unit", SourceUnit.values), name="ck_engineering_dxf_unit"
            ),
            # the stored unit is exactly the mapping of the raw header code (never assumed)
            CheckConstraint(
                condition=(
                    Q(insunits_code__isnull=False)
                    & (
                        Q(insunits_code=0, source_unit="UNITLESS")
                        | Q(insunits_code=1, source_unit="INCH")
                        | Q(insunits_code=2, source_unit="FOOT")
                        | Q(insunits_code=4, source_unit="MM")
                        | Q(insunits_code=5, source_unit="CM")
                        | Q(insunits_code=6, source_unit="M")
                        | (Q(source_unit="UNKNOWN") & ~Q(insunits_code__in=list(INSUNITS_MAP)))
                    )
                )
                | Q(insunits_code__isnull=True, source_unit="UNKNOWN"),
                name="ck_engineering_dxf_unit_matches_insunits",
            ),
            CheckConstraint(
                condition=in_values("status", DxfArtifactStatus.values), name="ck_engineering_dxf_status"
            ),
            CheckConstraint(
                condition=~Q(status__in=["CURRENT_APPROVED", "SUPERSEDED"])
                | Q(
                    approved_by__isnull=False,
                    approved_at__isnull=False,
                    style_revision__isnull=False,
                    purpose__in=APPROVABLE_PURPOSES,
                ),
                name="ck_engineering_dxf_approved_scope",
            ),
            CheckConstraint(
                condition=~Q(status="SUPERSEDED") | Q(superseded_at__isnull=False),
                name="ck_engineering_dxf_superseded_ts",
            ),
            CheckConstraint(
                condition=~Q(status="REJECTED") | Q(min_length("rejected_reason", 3)),
                name="ck_engineering_dxf_rejected_reason",
            ),
            _row_version("engineering_dxf_artifact"),
        ]
        indexes = [
            models.Index(fields=["document_revision"], name="ix_edxa_doc_revision"),
            models.Index(fields=["style_revision", "purpose"], name="ix_edxa_style_purpose"),
            models.Index(fields=["approved_by"], name="ix_edxa_approved_by"),
            *_audit_indexes("edxa"),
        ]

    def __str__(self) -> str:
        return f"dxf {self.sha256[:12]} [{self.status}]"


class RunState(models.TextChoices):
    QUEUED = "QUEUED", "Queued"
    RUNNING = "RUNNING", "Running"
    SUCCEEDED = "SUCCEEDED", "Succeeded"
    FAILED = "FAILED", "Failed"
    CANCELLED = "CANCELLED", "Cancelled"


# DEC-073 (a) PROVISIONAL (DEC-068 default, 2026-12-16): at most 3 attempts per (artifact, rule, parser)
MAX_EXTRACTION_ATTEMPTS = 3


class DxfExtractionRun(AuditColumns):
    """Sandboxed read-only parse of one artifact (PHASE_01 job). Same (artifact, rule, parser) = same run."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dxf_artifact = _fk("platform_core.DxfArtifact")
    source_sha256 = models.CharField(max_length=64)  # = artifact sha256 (trigger)
    rule_version = models.CharField(max_length=32)
    parser_version = models.CharField(max_length=32)
    job_run = _fk("platform_core.JobRun", null=True)
    state = models.CharField(max_length=12, choices=RunState.choices, db_default=RunState.QUEUED)
    entity_count = models.IntegerField(null=True, blank=True)
    candidate_count = models.IntegerField(null=True, blank=True)
    warnings = models.JSONField(default=list)  # codes + counts only, never geometry
    coverage_note = models.TextField(blank=True, db_default="")
    error_code = models.CharField(max_length=64, blank=True, db_default="")
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    # 03.6, DEC-073 (a) PROVISIONAL: an engineering_approver re-queues a FAILED run as a NEW run (attempt n+1,
    # max MAX_EXTRACTION_ATTEMPTS); the failed run stays FAILED (terminal) and is referenced by ``retry_of``.
    attempt_no = models.SmallIntegerField(db_default=1)
    retry_of = _fk("platform_core.DxfExtractionRun", null=True)

    class Meta:
        db_table = "engineering_dxf_extraction_run"
        constraints = [
            UniqueConstraint(
                fields=["dxf_artifact", "rule_version", "parser_version", "attempt_no"],
                name="uq_engineering_dxf_run_input",
            ),
            UniqueConstraint(fields=["retry_of"], name="uq_engineering_dxf_run_retry_of"),
            CheckConstraint(
                condition=Q(attempt_no__gte=1, attempt_no__lte=MAX_EXTRACTION_ATTEMPTS),
                name="ck_engineering_dxf_run_attempt_range",
            ),
            CheckConstraint(
                condition=Q(attempt_no=1, retry_of__isnull=True)
                | Q(attempt_no__gt=1, retry_of__isnull=False),
                name="ck_engineering_dxf_run_attempt_chain",
            ),
            CheckConstraint(
                condition=Q(source_sha256__regex=SHA256_PATTERN), name="ck_engineering_dxf_run_sha256_fmt"
            ),
            CheckConstraint(
                condition=Q(rule_version__regex=r"^[A-Z][A-Z0-9_]{2,31}$"),
                name="ck_engineering_dxf_run_rule_fmt",
            ),
            CheckConstraint(
                condition=trimmed_nonempty("parser_version"), name="ck_engineering_dxf_run_parser"
            ),
            CheckConstraint(
                condition=in_values("state", RunState.values), name="ck_engineering_dxf_run_state"
            ),
            CheckConstraint(
                condition=(Q(entity_count__isnull=True) | Q(entity_count__gte=0))
                & (Q(candidate_count__isnull=True) | Q(candidate_count__gte=0)),
                name="ck_engineering_dxf_run_counts_nonneg",
            ),
            CheckConstraint(condition=_json_array("warnings"), name="ck_engineering_dxf_run_warnings_array"),
            CheckConstraint(
                condition=~Q(state="SUCCEEDED")
                | Q(entity_count__isnull=False, candidate_count__isnull=False, finished_at__isnull=False),
                name="ck_engineering_dxf_run_succeeded_counts",
            ),
            CheckConstraint(
                condition=~Q(state="FAILED") | (Q(finished_at__isnull=False) & ~Q(error_code="")),
                name="ck_engineering_dxf_run_failed_code",
            ),
            CheckConstraint(
                condition=Q(error_code="") | Q(error_code__regex=r"^[A-Z][A-Z0-9_]{2,63}$"),
                name="ck_engineering_dxf_run_error_fmt",
            ),
            _row_version("engineering_dxf_run"),
        ]
        indexes = [
            models.Index(fields=["job_run"], name="ix_edxr_job_run"),
            models.Index(fields=["state", "created_at"], name="ix_edxr_state"),
            *_audit_indexes("edxr"),
        ]

    def __str__(self) -> str:
        return f"run {self.id} [{self.state}]"


class CandidateStatus(models.TextChoices):
    EXTRACTED = "EXTRACTED", "Extracted"
    NEEDS_INFO = "NEEDS_INFO", "Needs information"
    REJECTED = "REJECTED", "Rejected"
    TRIAGED = "TRIAGED", "Triaged (matched or proposed)"
    LINKED_TO_TRACKER = "LINKED_TO_TRACKER", "Registered in the die register (DEC-007 C)"
    CODE_PENDING = "CODE_PENDING", "Code reserved, waiting for Rahkaran"
    ERP_MATCHED = "ERP_MATCHED", "Code confirmed in Rahkaran"
    ENGINEERING_APPROVED = "ENGINEERING_APPROVED", "Die revision approved"
    TOOL_READY = "TOOL_READY", "First copy available with fit confirmed"


class TriageDecision(models.TextChoices):
    REJECT = "REJECT", "Reject"
    NEEDS_INFO = "NEEDS_INFO", "Needs information"
    MATCH_EXISTING = "MATCH_EXISTING", "Matches an existing die"
    PROPOSE_NEW = "PROPOSE_NEW", "Propose a new die"


class DieCandidate(AuditColumns):
    """One legacy ``tighe`` group of a run (candidate != die, TARGET_CONTRACT l.26). Geometry never
    changes."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    extraction_run = _fk("platform_core.DxfExtractionRun")
    group_index = models.IntegerField()
    source_entity_handles = models.JSONField(default=list)
    source_aci_color = models.SmallIntegerField(null=True, blank=True)
    source_layer = models.CharField(max_length=255, blank=True, db_default="")
    geometry_types = models.JSONField(default=list)
    member_count = models.IntegerField()
    bbox_min_x = models.DecimalField(max_digits=18, decimal_places=6)
    bbox_min_y = models.DecimalField(max_digits=18, decimal_places=6)
    bbox_max_x = models.DecimalField(max_digits=18, decimal_places=6)
    bbox_max_y = models.DecimalField(max_digits=18, decimal_places=6)
    bbox_unit = models.CharField(
        max_length=8, choices=SourceUnit.choices
    )  # the artifact's unit, never assumed
    extracted_text_raw = models.JSONField(default=list)
    candidate_name_normalized = models.CharField(max_length=255, blank=True, db_default="")
    warnings = models.JSONField(default=list)
    status = models.CharField(
        max_length=20, choices=CandidateStatus.choices, db_default=CandidateStatus.EXTRACTED
    )
    triage_decision = models.CharField(max_length=16, choices=TriageDecision.choices, null=True, blank=True)
    linked_die = _fk("platform_core.Die", null=True)
    reviewed_by = _user_fk()
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_reason = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "engineering_die_candidate"
        constraints = [
            UniqueConstraint(fields=["extraction_run", "group_index"], name="uq_engineering_candidate_group"),
            CheckConstraint(condition=Q(group_index__gte=0), name="ck_engineering_candidate_group_nonneg"),
            CheckConstraint(condition=Q(member_count__gte=1), name="ck_engineering_candidate_members_pos"),
            CheckConstraint(
                condition=_json_array("source_entity_handles")
                & _json_array("geometry_types")
                & _json_array("extracted_text_raw")
                & _json_array("warnings"),
                name="ck_engineering_candidate_arrays",
            ),
            CheckConstraint(
                condition=Q(bbox_min_x__lte=F("bbox_max_x"), bbox_min_y__lte=F("bbox_max_y")),
                name="ck_engineering_candidate_bbox_order",
            ),
            CheckConstraint(
                condition=in_values("bbox_unit", SourceUnit.values), name="ck_engineering_candidate_unit"
            ),
            CheckConstraint(
                condition=Q(source_aci_color__isnull=True)
                | Q(source_aci_color__gte=0, source_aci_color__lte=257),
                name="ck_engineering_candidate_aci_range",
            ),
            CheckConstraint(
                condition=in_values("status", CandidateStatus.values), name="ck_engineering_candidate_status"
            ),
            CheckConstraint(
                condition=Q(triage_decision__isnull=True)
                | in_values("triage_decision", TriageDecision.values),
                name="ck_engineering_candidate_triage",
            ),
            CheckConstraint(
                condition=Q(status="EXTRACTED", triage_decision__isnull=True)
                | (~Q(status="EXTRACTED") & Q(triage_decision__isnull=False)),
                name="ck_engineering_candidate_triaged_has_decision",
            ),
            CheckConstraint(
                condition=~Q(triage_decision__in=["MATCH_EXISTING", "PROPOSE_NEW"])
                | Q(linked_die__isnull=False),
                name="ck_engineering_candidate_match_has_die",
            ),
            CheckConstraint(
                condition=Q(triage_decision__isnull=True)
                | (Q(reviewed_by__isnull=False, reviewed_at__isnull=False)),
                name="ck_engineering_candidate_reviewed_pair",
            ),
            CheckConstraint(
                condition=~Q(triage_decision__in=["REJECT", "NEEDS_INFO"])
                | Q(min_length("review_reason", 3)),
                name="ck_engineering_candidate_reason",
            ),
            _row_version("engineering_candidate"),
        ]
        indexes = [
            models.Index(fields=["linked_die"], name="ix_edca_linked_die"),
            models.Index(fields=["reviewed_by"], name="ix_edca_reviewed_by"),
            models.Index(fields=["status"], name="ix_edca_status"),
            *_audit_indexes("edca"),
        ]

    def __str__(self) -> str:
        return f"candidate {self.extraction_run_id}#{self.group_index}"


# ================================================================================ dies + codes (DEC-008)
class DieMaterial(models.TextChoices):
    WOOD = "WOOD", "Wood (code segment 01)"
    METAL = "METAL", "Metal (code segment 02)"


class DieStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    ACTIVE = "ACTIVE", "Active"
    RETIRED = "RETIRED", "Retired (never deleted)"
    DISPUTED = "DISPUTED", "Disputed (conflicting legacy rows)"


class Die(SourceProvenance, AuditColumns):
    """Technical die identity (not a physical copy, K-11). SYS dies become ACTIVE with an approved revision;
    a die confirmed from a legacy tracker row keeps provenance LEG and may be ACTIVE without a revision."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    die_name = models.CharField(max_length=200)  # «نام تیغه»
    material = models.CharField(max_length=8, choices=DieMaterial.choices, null=True, blank=True)
    product = _fk("platform_core.Product", null=True)
    product_ref_raw = models.CharField(max_length=64, blank=True, db_default="")  # legacy text, never parsed
    description_fa = models.TextField(blank=True, db_default="")
    description_original = models.TextField(blank=True, db_default="")
    current_revision = _fk("platform_core.DieRevision", null=True)
    status = models.CharField(max_length=8, choices=DieStatus.choices, db_default=DieStatus.DRAFT)

    class Meta:
        db_table = "engineering_die"
        constraints = [
            CheckConstraint(condition=trimmed_nonempty("die_name"), name="ck_engineering_die_name"),
            CheckConstraint(
                condition=Q(material__isnull=True) | in_values("material", DieMaterial.values),
                name="ck_engineering_die_material",
            ),
            CheckConstraint(
                condition=in_values("status", DieStatus.values), name="ck_engineering_die_status"
            ),
            CheckConstraint(
                condition=~Q(status="ACTIVE")
                | Q(current_revision__isnull=False)
                | ~Q(provenance_kind=ProvenanceKind.SYS),
                name="ck_engineering_die_active_has_revision",
            ),
            CheckConstraint(
                condition=~Q(provenance_kind=ProvenanceKind.SYS) | Q(material__isnull=False),
                name="ck_engineering_die_sys_material",
            ),
            *provenance_constraints("engineering_die"),
            _row_version("engineering_die"),
        ]
        indexes = [
            models.Index(fields=["product", "material"], name="ix_edie_product"),
            models.Index(fields=["current_revision"], name="ix_edie_current_rev"),
            models.Index(fields=["status"], name="ix_edie_status"),
            *provenance_indexes("edie"),
            *_audit_indexes("edie"),
        ]

    def __str__(self) -> str:
        return self.die_name


class DieRevision(ToolRevision):
    die = _fk("platform_core.Die")
    dxf_artifact = _fk("platform_core.DxfArtifact", null=True)
    geometry_fingerprint = models.CharField(max_length=64, blank=True, db_default="")
    length_mm = _mm()
    width_mm = _mm()
    tolerance_mm = _mm()  # NULL = not confirmed (K-12)

    class Meta:
        db_table = "engineering_die_revision"
        constraints = [
            *revision_constraints("engineering_die_revision", "die"),
            CheckConstraint(
                condition=Q(status="DRAFT") | Q(dxf_artifact__isnull=False),
                name="ck_engineering_die_revision_submit_has_dxf",
            ),
            CheckConstraint(
                condition=_positive_or_null("length_mm")
                & _positive_or_null("width_mm")
                & (Q(tolerance_mm__isnull=True) | Q(tolerance_mm__gte=0)),
                name="ck_engineering_die_revision_dims",
            ),
        ]
        indexes = [
            models.Index(fields=["dxf_artifact"], name="ix_edrv_dxf"),
            *revision_indexes("edrv"),
        ]

    def __str__(self) -> str:
        return f"die {self.die_id} r{self.revision_no}"


class CompatibilityStatus(models.TextChoices):
    PROPOSED = "PROPOSED", "Proposed"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    WITHDRAWN = "WITHDRAWN", "Withdrawn"


class DieCompatibility(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    die = _fk("platform_core.Die")
    product = _fk("platform_core.Product")
    style = _fk("platform_core.Style", null=True)
    style_revision = _fk("platform_core.StyleRevision", null=True)
    status = models.CharField(
        max_length=10, choices=CompatibilityStatus.choices, db_default=CompatibilityStatus.PROPOSED
    )
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    reason = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "engineering_die_compatibility"
        constraints = [
            UniqueConstraint(
                fields=["die", "product", "style", "style_revision"],
                condition=Q(status__in=["PROPOSED", "APPROVED"]),
                nulls_distinct=False,
                name="uq_engineering_die_compat_live",
            ),
            CheckConstraint(
                condition=in_values("status", CompatibilityStatus.values),
                name="ck_engineering_die_compat_status",
            ),
            CheckConstraint(
                condition=~Q(status__in=["APPROVED", "REJECTED"])
                | (
                    Q(decided_by__isnull=False, decided_at__isnull=False, created_by__isnull=False)
                    & ~Q(decided_by=F("created_by"))
                ),
                name="ck_engineering_die_compat_decided_by_other",
            ),
            _row_version("engineering_die_compat"),
        ]
        indexes = [
            models.Index(fields=["product"], name="ix_edcm_product"),
            models.Index(fields=["style"], name="ix_edcm_style"),
            models.Index(fields=["style_revision"], name="ix_edcm_style_rev"),
            models.Index(fields=["decided_by"], name="ix_edcm_decided_by"),
            *_audit_indexes("edcm"),
        ]

    def __str__(self) -> str:
        return f"compat {self.die_id}->{self.product_id} [{self.status}]"


class DieCodeRuleStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft (rule data loaded on the server)"
    ACTIVE = "ACTIVE", "Active (codes are proposed under it)"
    RETIRED = "RETIRED", "Retired"


class DieCodeRuleRevision(AuditColumns):
    """DEC-008 B: P + T + product (4) + material (2) + sequence (2). The literal prefix P lives in this row
    on the server only (never seeded, never in Git); activation needs a complete golden run and an approver
    who is not the maker (DEC-005 pattern)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code_namespace = models.CharField(max_length=16, db_default=DIE_CODE_NAMESPACE)
    revision_no = models.IntegerField()
    prefix_segment = models.CharField(max_length=4)
    rule_spec = models.JSONField(default=dict)
    source_workbook_sha256 = models.CharField(max_length=64)  # DEC-037 baseline (tracker hash)
    golden_total = models.IntegerField(db_default=0)  # formula-built tracker codes checked (server only)
    golden_matched = models.IntegerField(db_default=0)
    golden_checked_at = models.DateTimeField(null=True, blank=True)
    # 03.6 (REV-0334): the golden run is recorded ONLY by the server-side tracker reader from an APPLIED
    # import batch of ``legacy_die_tracker_xlsx``; the batch hash must equal ``source_workbook_sha256``
    # (activation CHECK). ``golden_formula_rows`` = every formula row with a product;
    # ``golden_invalid_code_rows`` = formula rows whose cell is not a 14-digit code (not a code, counted,
    # never checked); ``golden_skipped`` = formula-built codes that could not be checked (no T in this
    # revision, unknown material, no name).
    golden_batch = _fk("platform_core.ImportBatch", null=True)
    golden_source_sha256 = models.CharField(max_length=64, null=True, blank=True)
    golden_formula_rows = models.IntegerField(db_default=0)
    golden_invalid_code_rows = models.IntegerField(db_default=0)
    golden_skipped = models.IntegerField(db_default=0)
    status = models.CharField(
        max_length=8, choices=DieCodeRuleStatus.choices, db_default=DieCodeRuleStatus.DRAFT
    )
    decision_id = models.CharField(max_length=7, db_default="DEC-008")
    activated_by = _user_fk()
    activated_at = models.DateTimeField(null=True, blank=True)
    retired_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "engineering_die_code_rule_revision"
        constraints = [
            UniqueConstraint(fields=["code_namespace", "revision_no"], name="uq_engineering_die_rule_no"),
            UniqueConstraint(
                fields=["code_namespace"],
                condition=Q(status="ACTIVE"),
                name="uq_engineering_die_rule_one_active",
            ),
            CheckConstraint(
                condition=Q(code_namespace=DIE_CODE_NAMESPACE), name="ck_engineering_die_rule_namespace"
            ),
            CheckConstraint(condition=Q(revision_no__gte=1), name="ck_engineering_die_rule_no_pos"),
            CheckConstraint(
                condition=Q(prefix_segment__regex=FOUR_DIGITS), name="ck_engineering_die_rule_prefix"
            ),
            CheckConstraint(
                condition=_json_is_object("rule_spec"), name="ck_engineering_die_rule_spec_object"
            ),
            CheckConstraint(
                condition=Q(source_workbook_sha256__regex=SHA256_PATTERN),
                name="ck_engineering_die_rule_sha256",
            ),
            CheckConstraint(
                condition=Q(
                    golden_total__gte=0, golden_matched__gte=0, golden_matched__lte=F("golden_total")
                ),
                name="ck_engineering_die_rule_golden_range",
            ),
            CheckConstraint(
                condition=in_values("status", DieCodeRuleStatus.values), name="ck_engineering_die_rule_status"
            ),
            CheckConstraint(
                condition=Q(decision_id__regex=DECISION_ID_PATTERN), name="ck_engineering_die_rule_decision"
            ),
            # DEC-008: active only after the golden run reproduced EVERY formula-built code, by another user
            CheckConstraint(
                condition=~Q(status__in=["ACTIVE", "RETIRED"])
                | Q(status="RETIRED", activated_at__isnull=True)
                | (
                    Q(
                        activated_by__isnull=False,
                        activated_at__isnull=False,
                        created_by__isnull=False,
                        golden_checked_at__isnull=False,
                        golden_total__gt=0,
                        golden_matched=F("golden_total"),
                        golden_skipped=0,
                        golden_batch__isnull=False,
                        golden_source_sha256__isnull=False,
                        golden_source_sha256=F("source_workbook_sha256"),
                    )
                    & ~Q(activated_by=F("created_by"))
                ),
                name="ck_engineering_die_rule_activation",
            ),
            # 03.6 (REV-0334): a golden run names its tracker batch and that batch's hash together
            CheckConstraint(
                condition=Q(golden_batch__isnull=True, golden_source_sha256__isnull=True)
                | Q(
                    golden_batch__isnull=False,
                    golden_source_sha256__isnull=False,
                    golden_source_sha256__regex=SHA256_PATTERN,
                    golden_checked_at__isnull=False,
                ),
                name="ck_engineering_die_rule_golden_source",
            ),
            CheckConstraint(
                condition=Q(
                    golden_formula_rows__gte=0,
                    golden_invalid_code_rows__gte=0,
                    golden_skipped__gte=0,
                    golden_invalid_code_rows__lte=F("golden_formula_rows"),
                ),
                name="ck_engineering_die_rule_golden_counts",
            ),
            CheckConstraint(
                condition=~Q(status="RETIRED") | Q(retired_at__isnull=False),
                name="ck_engineering_die_rule_retired_ts",
            ),
            _row_version("engineering_die_rule"),
        ]
        indexes = [
            models.Index(fields=["activated_by"], name="ix_edcr_activated_by"),
            models.Index(fields=["golden_batch"], name="ix_edcr_golden_batch"),
            *_audit_indexes("edcr"),
        ]

    def __str__(self) -> str:
        return f"die_code r{self.revision_no} [{self.status}]"


class DieCodeTypeSegment(AuditColumns):
    """Product type -> segment T of a rule revision (DEC-008; the table comes from engineering, server
    only)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    rule_revision = _fk("platform_core.DieCodeRuleRevision")
    product_type = _fk("platform_core.ProductClass")
    type_segment = models.CharField(max_length=2)

    class Meta:
        db_table = "engineering_die_code_type_segment"
        constraints = [
            UniqueConstraint(
                fields=["rule_revision", "product_type"], name="uq_engineering_die_type_seg_type"
            ),
            CheckConstraint(
                condition=Q(type_segment__regex=TWO_DIGITS), name="ck_engineering_die_type_seg_fmt"
            ),
            _row_version("engineering_die_type_seg"),
        ]
        indexes = [
            models.Index(fields=["product_type"], name="ix_edts_product_type"),
            *_audit_indexes("edts"),
        ]

    def __str__(self) -> str:
        return f"{self.product_type_id}->{self.type_segment}"


class DieCodeStatus(models.TextChoices):
    RESERVED = "RESERVED", "Proposed and reserved by the system (DEC-008)"
    CONFIRMED = "CONFIRMED", "Confirmed by engineering after the item exists in Rahkaran"
    CANCELLED = "CANCELLED", "Reservation cancelled (the code is never re-used)"
    LEGACY = "LEGACY", "Legacy code from the tracker (evidence, read-only)"
    DISPUTED = "DISPUTED", "Legacy code with conflicting rows (review queue)"


class LegacyExceptionReason(models.TextChoices):
    TYPE_SEGMENT_00 = "TYPE_SEGMENT_00", "Material segment 00"
    PRODUCT_MISMATCH = "PRODUCT_MISMATCH", "Product digits differ from the product column"
    OTHER_PREFIX = "OTHER_PREFIX", "Another fixed prefix"
    TYPE_SEGMENT_UNMAPPED = "TYPE_SEGMENT_UNMAPPED", "Product-type segment not in the current table"
    SEQUENCE_IRREGULAR = "SEQUENCE_IRREGULAR", "Sequence with gaps / not starting at 01"
    OTHER = "OTHER", "Other deviation (see the note)"


class DieCode(SourceProvenance, AuditColumns):
    """Registry of the ``die_code`` namespace (ID-01: 14-digit text; never derived from the product code)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = Code14Field()
    code_namespace = models.CharField(max_length=16, db_default=DIE_CODE_NAMESPACE)
    die = _fk("platform_core.Die", null=True)
    rule_revision = _fk("platform_core.DieCodeRuleRevision", null=True)
    product = _fk("platform_core.Product", null=True)
    material = models.CharField(max_length=8, choices=DieMaterial.choices, null=True, blank=True)
    name_key = models.CharField(
        max_length=200, null=True, blank=True
    )  # die name as Excel COUNTIFS keys it (REV-0333)
    prefix_segment = models.CharField(max_length=4, null=True, blank=True)
    type_segment = models.CharField(max_length=2, null=True, blank=True)
    product_segment = models.CharField(max_length=4, null=True, blank=True)
    material_segment = models.CharField(max_length=2, null=True, blank=True)
    seq_segment = models.CharField(max_length=2, null=True, blank=True)
    status = models.CharField(max_length=10, choices=DieCodeStatus.choices)
    legacy_exception = models.BooleanField(db_default=False)
    legacy_exception_reason = models.CharField(
        max_length=24, choices=LegacyExceptionReason.choices, null=True, blank=True
    )
    legacy_exception_note = models.TextField(blank=True, db_default="")
    issue_idempotency_key = models.UUIDField(null=True, blank=True)
    issued_by = _user_fk()
    issued_at = models.DateTimeField(null=True, blank=True)
    confirmed_by = _user_fk()
    confirmed_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.TextField(blank=True, db_default="")
    # DEC-008 amendment 2026-12-08 (REV-0335): an explicit re-issue of a CANCELLED reservation by
    # engineering_approver (mandatory reason) is a new RESERVED row with the same code, linked to the
    # cancelled one
    reissue_of = models.OneToOneField(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="reissued_as"
    )
    reissue_reason = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "engineering_die_code"
        constraints = [
            # never a duplicate code: one non-cancelled row per code; a cancelled code comes back only as the
            # explicit re-issue row (``reissue_of``, DB guard 0035)
            UniqueConstraint(
                fields=["code_namespace", "code"],
                condition=~Q(status="CANCELLED"),
                name="uq_engineering_die_code_ns_code",
            ),
            CheckConstraint(
                condition=Q(reissue_of__isnull=True, reissue_reason="")
                | (Q(reissue_of__isnull=False, provenance_kind=ProvenanceKind.SYS) & ~Q(reissue_reason="")),
                name="ck_engineering_die_code_reissue",
            ),
            UniqueConstraint(fields=["issue_idempotency_key"], name="uq_engineering_die_code_issue_key"),
            # DEC-008: the same (product, die name, material) reuses its code -> one live SYS code per key
            UniqueConstraint(
                fields=["product", "material", "name_key"],
                condition=Q(status__in=["RESERVED", "CONFIRMED"]),
                name="uq_engineering_die_code_reuse_key",
            ),
            UniqueConstraint(
                fields=["die"],
                condition=Q(status__in=["RESERVED", "CONFIRMED"]),
                name="uq_engineering_die_code_one_live_per_die",
            ),
            code14_check_constraint("code", "ck_engineering_die_code_fmt"),
            CheckConstraint(
                condition=Q(code_namespace=DIE_CODE_NAMESPACE), name="ck_engineering_die_code_namespace"
            ),
            CheckConstraint(
                condition=in_values("status", DieCodeStatus.values), name="ck_engineering_die_code_status"
            ),
            CheckConstraint(
                condition=Q(material__isnull=True) | in_values("material", DieMaterial.values),
                name="ck_engineering_die_code_material",
            ),
            # a code issued by the system: rule, segments, issuer, key; code = P||T||product||material||seq
            CheckConstraint(
                condition=~Q(provenance_kind=ProvenanceKind.SYS)
                | (
                    Q(
                        status__in=["RESERVED", "CONFIRMED", "CANCELLED"],
                        rule_revision__isnull=False,
                        product__isnull=False,
                        material__isnull=False,
                        name_key__isnull=False,
                        issued_by__isnull=False,
                        issued_at__isnull=False,
                        issue_idempotency_key__isnull=False,
                        prefix_segment__isnull=False,
                        type_segment__isnull=False,
                        product_segment__isnull=False,
                        material_segment__isnull=False,
                        seq_segment__isnull=False,
                        prefix_segment__regex=FOUR_DIGITS,
                        type_segment__regex=TWO_DIGITS,
                        product_segment__regex=FOUR_DIGITS,
                        seq_segment__regex=TWO_DIGITS,
                        legacy_exception=False,
                    )
                    & ~Q(seq_segment="00")
                    & (Q(material="WOOD", material_segment="01") | Q(material="METAL", material_segment="02"))
                    & Q(
                        code=Concat(
                            F("prefix_segment"),
                            F("type_segment"),
                            F("product_segment"),
                            F("material_segment"),
                            F("seq_segment"),
                            output_field=models.CharField(),
                        )
                    )
                ),
                name="ck_engineering_die_code_sys_issued",
            ),
            CheckConstraint(
                condition=~Q(provenance_kind__in=[ProvenanceKind.IMP, ProvenanceKind.LEG])
                | Q(
                    status__in=["LEGACY", "DISPUTED"],
                    issued_by__isnull=True,
                    issue_idempotency_key__isnull=True,
                ),
                name="ck_engineering_die_code_legacy_status",
            ),
            CheckConstraint(
                condition=Q(legacy_exception=False, legacy_exception_reason__isnull=True)
                | Q(
                    legacy_exception=True,
                    legacy_exception_reason__isnull=False,
                    provenance_kind__in=[ProvenanceKind.IMP, ProvenanceKind.LEG],
                ),
                name="ck_engineering_die_code_legacy_exception",
            ),
            CheckConstraint(
                condition=Q(legacy_exception_reason__isnull=True)
                | in_values("legacy_exception_reason", LegacyExceptionReason.values),
                name="ck_engineering_die_code_exception_reason",
            ),
            CheckConstraint(
                condition=~Q(status="CONFIRMED") | Q(confirmed_by__isnull=False, confirmed_at__isnull=False),
                name="ck_engineering_die_code_confirmed_pair",
            ),
            CheckConstraint(
                condition=~Q(status="CANCELLED") | Q(min_length("cancel_reason", 3)),
                name="ck_engineering_die_code_cancel_reason",
            ),
            *provenance_constraints("engineering_die_code"),
            _row_version("engineering_die_code"),
        ]
        indexes = [
            models.Index(fields=["rule_revision"], name="ix_edco_rule"),
            models.Index(fields=["product", "material"], name="ix_edco_product"),
            models.Index(fields=["issued_by"], name="ix_edco_issued_by"),
            models.Index(fields=["confirmed_by"], name="ix_edco_confirmed_by"),
            models.Index(fields=["status"], name="ix_edco_status"),
            *provenance_indexes("edco"),
            *_audit_indexes("edco"),
        ]

    def __str__(self) -> str:
        return self.code


# ======================================================================= legacy die tracker (DEC-007 C)
class TrackerSourceKind(models.TextChoices):
    SUPPLY_LOG = "SUPPLY_LOG", "Sheet1 - supply log (send / receive)"
    CODE_REGISTER = "CODE_REGISTER", "Sheet3 - code register"
    RAHKARAN_EXPORT = "RAHKARAN_EXPORT", "Pasted Rahkaran export sheet (evidence only)"


class CodeValidation(models.TextChoices):
    VALID = "VALID", "14 ASCII digits"
    EMPTY = "EMPTY", "No code in the row"
    WRONG_LENGTH = "WRONG_LENGTH", "Digits, but not 14 (e.g. lost leading zero)"
    NOT_DIGITS = "NOT_DIGITS", "Contains other characters"


class DieTrackerEntry(SourceProvenance, AuditColumns):
    """A legacy tracker row, imported read-only as evidence (LEG). Raw values are kept exactly; only
    ``is_duplicate_code`` may change after insert (DB guard)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source_kind = models.CharField(max_length=16, choices=TrackerSourceKind.choices)
    code_namespace = models.CharField(max_length=16, db_default=DIE_CODE_NAMESPACE)
    die_code = Code14Field(null=True, blank=True)  # type: ignore[misc]  # only when the raw value is valid Code14
    die_code_raw = models.CharField(max_length=64, null=True, blank=True)
    code_validation = models.CharField(max_length=14, choices=CodeValidation.choices)
    legacy_exception = models.BooleanField(db_default=False)
    legacy_exception_reason = models.CharField(
        max_length=24, choices=LegacyExceptionReason.choices, null=True, blank=True
    )
    product_ref_raw = models.CharField(max_length=64, blank=True, db_default="")
    product_type_raw = models.CharField(max_length=100, blank=True, db_default="")
    die_name_raw = models.CharField(max_length=255, blank=True, db_default="")
    die_type_raw = models.CharField(max_length=64, blank=True, db_default="")
    file_name_raw = models.CharField(max_length=255, blank=True, db_default="")
    sent_on_raw = models.CharField(max_length=64, blank=True, db_default="")
    received_on_raw = models.CharField(max_length=64, blank=True, db_default="")
    supplier_raw = models.CharField(max_length=200, blank=True, db_default="")
    status_raw = models.CharField(max_length=100, blank=True, db_default="")
    aleekhan_description = models.TextField(blank=True, db_default="")
    rahkaran_description = models.TextField(blank=True, db_default="")
    is_duplicate_code = models.BooleanField(db_default=False)
    # 03.6 (REV-0336): the code register (Sheet3) as the live formula reads it, stored by the server-side
    # tracker reader: source row order, formula-built flag (the row carries the live ``M`` formula, else a
    # static legacy row) and the occurrence keys (4-digit product number text, WOOD / METAL, the die name
    # keyed
    # like Excel COUNTIFS, ``diecode.excel_name_key``). NULL on rows of the other sheets and on rows without
    # the value. The die-code sequence replays these rows in ``source_row_no`` order.
    source_row_no = models.IntegerField(null=True, blank=True)
    formula_built = models.BooleanField(null=True, blank=True)
    register_product_no = models.CharField(max_length=4, null=True, blank=True)
    register_material = models.CharField(max_length=8, choices=DieMaterial.choices, null=True, blank=True)
    register_name_key = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        db_table = "engineering_die_tracker_entry"
        constraints = [
            UniqueConstraint(fields=["staging_row"], name="uq_engineering_tracker_staging_row"),
            CheckConstraint(
                condition=Q(provenance_kind=ProvenanceKind.LEG), name="ck_engineering_tracker_is_legacy"
            ),
            CheckConstraint(
                condition=in_values("source_kind", TrackerSourceKind.values),
                name="ck_engineering_tracker_source",
            ),
            CheckConstraint(
                condition=Q(code_namespace=DIE_CODE_NAMESPACE), name="ck_engineering_tracker_namespace"
            ),
            code14_check_constraint("die_code", "ck_engineering_tracker_code_fmt"),
            CheckConstraint(
                condition=Q(code_validation="VALID", die_code__isnull=False, die_code_raw__isnull=False)
                | (
                    Q(code_validation="EMPTY", die_code__isnull=True)
                    & (Q(die_code_raw__isnull=True) | Q(die_code_raw=""))
                )
                | (
                    Q(
                        code_validation__in=["WRONG_LENGTH", "NOT_DIGITS"],
                        die_code__isnull=True,
                        die_code_raw__isnull=False,
                    )
                    & ~Q(die_code_raw="")
                ),
                name="ck_engineering_tracker_code_validation",
            ),
            CheckConstraint(
                condition=Q(legacy_exception=False, legacy_exception_reason__isnull=True)
                | Q(legacy_exception=True, legacy_exception_reason__isnull=False),
                name="ck_engineering_tracker_exception_pair",
            ),
            CheckConstraint(
                condition=Q(legacy_exception_reason__isnull=True)
                | in_values("legacy_exception_reason", LegacyExceptionReason.values),
                name="ck_engineering_tracker_exception_reason",
            ),
            CheckConstraint(
                condition=Q(source_row_no__isnull=True) | Q(source_row_no__gte=1),
                name="ck_engineering_tracker_row_no_pos",
            ),
            CheckConstraint(
                condition=Q(
                    formula_built__isnull=True,
                    register_product_no__isnull=True,
                    register_material__isnull=True,
                    register_name_key__isnull=True,
                )
                | Q(source_kind="CODE_REGISTER", source_row_no__isnull=False, formula_built__isnull=False),
                name="ck_engineering_tracker_register_keys",
            ),
            CheckConstraint(
                condition=Q(register_product_no__isnull=True) | Q(register_product_no__regex=FOUR_DIGITS),
                name="ck_engineering_tracker_register_product",
            ),
            CheckConstraint(
                condition=Q(register_material__isnull=True)
                | in_values("register_material", DieMaterial.values),
                name="ck_engineering_tracker_register_material",
            ),
            *provenance_constraints("engineering_tracker"),
            _row_version("engineering_tracker"),
        ]
        indexes = [
            models.Index(fields=["code_namespace", "die_code"], name="ix_edte_code"),  # non-unique (C-81)
            models.Index(fields=["source_kind", "code_validation"], name="ix_edte_kind"),
            models.Index(fields=["import_batch"], name="ix_edte_prov_batch"),
            models.Index(
                fields=["import_batch", "register_product_no", "source_row_no"], name="ix_edte_register"
            ),
            *_audit_indexes("edte"),
        ]

    def __str__(self) -> str:
        return f"tracker {self.source_kind} {self.source_cell_ref}"


class TrackerLinkStatus(models.TextChoices):
    SUGGESTED = "SUGGESTED", "Suggested (system or user)"
    CONFIRMED = "CONFIRMED", "Confirmed by engineering"
    REJECTED = "REJECTED", "Rejected"
    REVOKED = "REVOKED", "Confirmed, later revoked (reason)"


class TrackerLinkBasis(models.TextChoices):
    CODE_EXACT = "CODE_EXACT", "Same 14-digit code"
    NAME_PRODUCT = "NAME_PRODUCT", "Same die name + product"
    FILE_NAME = "FILE_NAME", "Same file name / date"
    MANUAL = "MANUAL", "Manual choice"


class DieTrackerLink(AuditColumns):
    """Tracker row <-> die, one by one: suggestion + engineering confirmation (DEC-007 C)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tracker_entry = _fk("platform_core.DieTrackerEntry")
    die = _fk("platform_core.Die")
    basis = models.CharField(max_length=14, choices=TrackerLinkBasis.choices)
    status = models.CharField(
        max_length=10, choices=TrackerLinkStatus.choices, db_default=TrackerLinkStatus.SUGGESTED
    )
    suggested_by_system = models.BooleanField(db_default=False)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    reason = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "engineering_die_tracker_link"
        constraints = [
            UniqueConstraint(
                fields=["tracker_entry"],
                condition=Q(status="CONFIRMED"),
                name="uq_engineering_tracker_link_one",
            ),
            UniqueConstraint(
                fields=["tracker_entry", "die"],
                condition=Q(status__in=["SUGGESTED", "CONFIRMED"]),
                name="uq_engineering_tracker_link_live_pair",
            ),
            CheckConstraint(
                condition=in_values("basis", TrackerLinkBasis.values),
                name="ck_engineering_tracker_link_basis",
            ),
            CheckConstraint(
                condition=in_values("status", TrackerLinkStatus.values),
                name="ck_engineering_tracker_link_status",
            ),
            CheckConstraint(
                condition=Q(status="SUGGESTED") | Q(decided_by__isnull=False, decided_at__isnull=False),
                name="ck_engineering_tracker_link_decided_pair",
            ),
            CheckConstraint(
                condition=~Q(status__in=["REJECTED", "REVOKED"]) | Q(min_length("reason", 3)),
                name="ck_engineering_tracker_link_reason",
            ),
            CheckConstraint(
                condition=Q(suggested_by_system=True) | Q(created_by__isnull=False),
                name="ck_engineering_tracker_link_suggester",
            ),
            _row_version("engineering_tracker_link"),
        ]
        indexes = [
            models.Index(fields=["die"], name="ix_edtl_die"),
            models.Index(fields=["decided_by"], name="ix_edtl_decided_by"),
            *_audit_indexes("edtl"),
        ]

    def __str__(self) -> str:
        return f"link {self.tracker_entry_id}->{self.die_id} [{self.status}]"


# ======================================================================================= cliche (DEC-009)
class ClicheStatus(models.TextChoices):
    IMPORTED_UNVERIFIED = "IMPORTED_UNVERIFIED", "Imported, not verified"
    DISPUTED = "DISPUTED", "Disputed (same code, different data) - not usable"
    DRAFT = "DRAFT", "Draft (created in the system)"
    ACTIVE = "ACTIVE", "Active (unique code)"
    RETIRED = "RETIRED", "Retired"


class DimUnit(models.TextChoices):
    CM = "CM", "Centimetre (cliche workbook)"
    MM = "MM", "Millimetre"


class Cliche(SourceProvenance, AuditColumns):
    """Cliche identity. Dimensions are normalised to mm; the source value and unit stay next to them (the
    workbook gives cm, PHASE_03_SOURCE_FACTS B.4), and a CHECK proves mm = source x 10 for cm."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cliche_code = models.CharField(max_length=32)  # alphanumeric, never Code14 (C-87)
    brand = _fk("platform_core.CustomerBrand", null=True)
    brand_label = models.CharField(max_length=200, blank=True, db_default="")  # raw brand text
    abbreviation = models.CharField(max_length=32, blank=True, db_default="")  # «علامت اختصاری»
    model_label = models.CharField(max_length=200, blank=True, db_default="")
    size_label = models.CharField(max_length=64, blank=True, db_default="")
    source_count = models.IntegerField(null=True, blank=True)  # «تعداد» as written (not a physical count)
    length_mm = _mm()
    width_mm = _mm()
    source_dim_unit = models.CharField(max_length=2, choices=DimUnit.choices, null=True, blank=True)
    source_length = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    source_width = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    current_revision = _fk("platform_core.ClicheRevision", null=True)
    status = models.CharField(max_length=20, choices=ClicheStatus.choices, db_default=ClicheStatus.DRAFT)

    class Meta:
        db_table = "engineering_cliche"
        constraints = [
            # DEC-009: ACTIVE codes are unique; imported duplicates stay as DISPUTED variants
            UniqueConstraint(
                fields=["cliche_code"], condition=Q(status="ACTIVE"), name="uq_engineering_cliche_active_code"
            ),
            CheckConstraint(condition=trimmed_nonempty("cliche_code"), name="ck_engineering_cliche_code"),
            CheckConstraint(
                condition=in_values("status", ClicheStatus.values), name="ck_engineering_cliche_status"
            ),
            CheckConstraint(
                condition=_positive_or_null("length_mm") & _positive_or_null("width_mm"),
                name="ck_engineering_cliche_dims_pos",
            ),
            CheckConstraint(
                condition=Q(source_count__isnull=True) | Q(source_count__gte=0),
                name="ck_engineering_cliche_count_nonneg",
            ),
            CheckConstraint(
                condition=Q(
                    source_dim_unit__isnull=True, source_length__isnull=True, source_width__isnull=True
                )
                | (
                    Q(source_length__isnull=False, source_width__isnull=False)
                    & Q(length_mm__isnull=False, width_mm__isnull=False)
                    & (
                        Q(
                            source_dim_unit="CM",
                            length_mm=F("source_length") * 10,
                            width_mm=F("source_width") * 10,
                        )
                        | Q(source_dim_unit="MM", length_mm=F("source_length"), width_mm=F("source_width"))
                    )
                ),
                name="ck_engineering_cliche_mm_from_source",
            ),
            CheckConstraint(
                condition=~Q(status="ACTIVE") | Q(current_revision__isnull=False),
                name="ck_engineering_cliche_active_has_revision",
            ),
            CheckConstraint(
                condition=~Q(status__in=["IMPORTED_UNVERIFIED", "DISPUTED"])
                | Q(provenance_kind__in=[ProvenanceKind.IMP, ProvenanceKind.LEG]),
                name="ck_engineering_cliche_imported_status",
            ),
            *provenance_constraints("engineering_cliche"),
            _row_version("engineering_cliche"),
        ]
        indexes = [
            models.Index(fields=["cliche_code"], name="ix_ecli_code"),
            models.Index(fields=["brand"], name="ix_ecli_brand"),
            models.Index(fields=["current_revision"], name="ix_ecli_current_rev"),
            models.Index(fields=["status"], name="ix_ecli_status"),
            *provenance_indexes("ecli"),
            *_audit_indexes("ecli"),
        ]

    def __str__(self) -> str:
        return self.cliche_code


class CustomerApproval(models.TextChoices):
    NOT_REQUESTED = "NOT_REQUESTED", "Not requested"
    PENDING = "PENDING", "Waiting for Commercial"
    APPROVED = "APPROVED", "Approved by Commercial (C-88)"
    REJECTED = "REJECTED", "Rejected by Commercial"


class ClicheRevision(ToolRevision):
    cliche = _fk("platform_core.Cliche")
    artwork_document_revision = _fk("platform_core.DocumentRevision", null=True)
    placement_dxf_artifact = _fk("platform_core.DxfArtifact", null=True)
    placement_note = models.TextField(blank=True, db_default="")
    print_colour_ref = models.CharField(max_length=100, blank=True, db_default="")  # text until PHASE_04
    length_mm = _mm()
    width_mm = _mm()
    customer_approval = models.CharField(
        max_length=14, choices=CustomerApproval.choices, db_default=CustomerApproval.NOT_REQUESTED
    )

    class Meta:
        db_table = "engineering_cliche_revision"
        constraints = [
            *revision_constraints("engineering_cliche_revision", "cliche"),
            CheckConstraint(
                condition=in_values("customer_approval", CustomerApproval.values),
                name="ck_engineering_cliche_revision_customer",
            ),
            # customer artwork approval only after engineering approval (STATE_TRANSITIONS 6.4)
            CheckConstraint(
                condition=Q(customer_approval="NOT_REQUESTED") | Q(status__in=["APPROVED", "SUPERSEDED"]),
                name="ck_engineering_cliche_revision_customer_after_eng",
            ),
            CheckConstraint(
                condition=_positive_or_null("length_mm") & _positive_or_null("width_mm"),
                name="ck_engineering_cliche_revision_dims",
            ),
        ]
        indexes = [
            models.Index(fields=["artwork_document_revision"], name="ix_eclr_artwork"),
            models.Index(fields=["placement_dxf_artifact"], name="ix_eclr_placement"),
            *revision_indexes("eclr"),
        ]

    def __str__(self) -> str:
        return f"cliche {self.cliche_id} r{self.revision_no}"


class ClicheConflictStatus(models.TextChoices):
    OPEN = "OPEN", "Open (cliche codes not usable)"
    RESOLVED = "RESOLVED", "Resolved"
    DISMISSED = "DISMISSED", "Dismissed"


class ClicheResolution(models.TextChoices):
    KEEP_AS_SEPARATE = "KEEP_AS_SEPARATE", "Both exist: the second gets a new distinct code (DEC-009)"
    ONE_IS_CORRECT = "ONE_IS_CORRECT", "One row is correct, the others are retired"
    DATA_ERROR = "DATA_ERROR", "Source data error, corrected by re-import"


class ClicheConflict(AuditColumns):
    """One conflict item per disputed code (DEC-009 A)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cliche_code = models.CharField(max_length=32)
    kind = models.CharField(max_length=20, db_default="DUPLICATE_CODE")
    differences = models.JSONField(default=list)  # field names that differ, e.g. ["length", "width"]
    status = models.CharField(
        max_length=10, choices=ClicheConflictStatus.choices, db_default=ClicheConflictStatus.OPEN
    )
    raised_by_system = models.BooleanField(db_default=True)
    import_batch = _fk("platform_core.ImportBatch", null=True)
    resolution = models.CharField(max_length=20, choices=ClicheResolution.choices, null=True, blank=True)
    resolution_note = models.TextField(blank=True, db_default="")
    resolved_by = _user_fk()
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "engineering_cliche_conflict"
        constraints = [
            UniqueConstraint(
                fields=["cliche_code", "kind"],
                condition=Q(status="OPEN"),
                name="uq_engineering_cliche_conflict_open",
            ),
            CheckConstraint(
                condition=trimmed_nonempty("cliche_code"), name="ck_engineering_cliche_conflict_code"
            ),
            CheckConstraint(condition=Q(kind="DUPLICATE_CODE"), name="ck_engineering_cliche_conflict_kind"),
            CheckConstraint(
                condition=_json_array("differences"), name="ck_engineering_cliche_conflict_diff_array"
            ),
            CheckConstraint(
                condition=in_values("status", ClicheConflictStatus.values),
                name="ck_engineering_cliche_conflict_status",
            ),
            CheckConstraint(
                condition=Q(resolution__isnull=True) | in_values("resolution", ClicheResolution.values),
                name="ck_engineering_cliche_conflict_resolution",
            ),
            CheckConstraint(
                condition=Q(status="OPEN", resolved_by__isnull=True, resolution__isnull=True)
                | Q(
                    status="RESOLVED",
                    resolved_by__isnull=False,
                    resolved_at__isnull=False,
                    resolution__isnull=False,
                )
                | (
                    Q(status="DISMISSED", resolved_by__isnull=False, resolved_at__isnull=False)
                    & Q(min_length("resolution_note", 3))
                ),
                name="ck_engineering_cliche_conflict_closed",
            ),
            # the resolver is not the user who raised it (DEC-032 pattern; a system-raised item has no maker)
            CheckConstraint(
                condition=Q(resolved_by__isnull=True)
                | Q(created_by__isnull=True)
                | ~Q(resolved_by=F("created_by")),
                name="ck_engineering_cliche_conflict_resolver_not_raiser",
            ),
            CheckConstraint(
                condition=Q(raised_by_system=True) | Q(created_by__isnull=False),
                name="ck_engineering_cliche_conflict_raiser",
            ),
            _row_version("engineering_cliche_conflict"),
        ]
        indexes = [
            models.Index(fields=["cliche_code"], name="ix_eclc_code"),
            models.Index(fields=["import_batch"], name="ix_eclc_batch"),
            models.Index(fields=["resolved_by"], name="ix_eclc_resolved_by"),
            *_audit_indexes("eclc"),
        ]

    def __str__(self) -> str:
        return f"cliche conflict {self.cliche_code} [{self.status}]"


class ClicheConflictVariant(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conflict = _fk("platform_core.ClicheConflict")
    cliche = _fk("platform_core.Cliche")
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "engineering_cliche_conflict_variant"
        constraints = [
            UniqueConstraint(fields=["conflict", "cliche"], name="uq_engineering_cliche_variant"),
        ]
        indexes = [models.Index(fields=["cliche"], name="ix_eclv_cliche")]

    def __str__(self) -> str:
        return f"variant {self.conflict_id}/{self.cliche_id}"


# ============================================================================================ jig / skiving
class ToolStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    ACTIVE = "ACTIVE", "Active"
    REVIEW_REQUIRED = "REVIEW_REQUIRED", "Review required (current pattern changed)"
    RETIRED = "RETIRED", "Retired"


class Jig(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    jig_type = models.CharField(max_length=64)  # text label (no approved list)
    name_fa = models.CharField(max_length=200)
    style_revision = _fk("platform_core.StyleRevision")
    current_revision = _fk("platform_core.JigRevision", null=True)
    status = models.CharField(max_length=16, choices=ToolStatus.choices, db_default=ToolStatus.DRAFT)
    review_reason = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "engineering_jig"
        constraints = [
            CheckConstraint(condition=trimmed_nonempty("jig_type"), name="ck_engineering_jig_type"),
            CheckConstraint(condition=trimmed_nonempty("name_fa"), name="ck_engineering_jig_name"),
            CheckConstraint(
                condition=in_values("status", ToolStatus.values), name="ck_engineering_jig_status"
            ),
            CheckConstraint(
                condition=~Q(status__in=["ACTIVE", "REVIEW_REQUIRED"]) | Q(current_revision__isnull=False),
                name="ck_engineering_jig_active_has_revision",
            ),
            _row_version("engineering_jig"),
        ]
        indexes = [
            models.Index(fields=["style_revision"], name="ix_ejig_style_rev"),
            models.Index(fields=["current_revision"], name="ix_ejig_current_rev"),
            *_audit_indexes("ejig"),
        ]

    def __str__(self) -> str:
        return self.name_fa


class JigRevision(ToolRevision):
    jig = _fk("platform_core.Jig")
    dxf_artifact = _fk("platform_core.DxfArtifact", null=True)
    pattern_dxf_artifact = _fk("platform_core.DxfArtifact", null=True)  # the PATTERN it was made for (C-93)

    class Meta:
        db_table = "engineering_jig_revision"
        constraints = [
            *revision_constraints("engineering_jig_revision", "jig"),
            CheckConstraint(
                condition=Q(status="DRAFT")
                | Q(dxf_artifact__isnull=False, pattern_dxf_artifact__isnull=False),
                name="ck_engineering_jig_revision_submit_has_dxf",
            ),
        ]
        indexes = [
            models.Index(fields=["dxf_artifact"], name="ix_ejgr_dxf"),
            models.Index(fields=["pattern_dxf_artifact"], name="ix_ejgr_pattern"),
            *revision_indexes("ejgr"),
        ]

    def __str__(self) -> str:
        return f"jig {self.jig_id} r{self.revision_no}"


class SkivingPlan(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    style_revision = _fk("platform_core.StyleRevision")
    piece_label = models.CharField(max_length=100)  # text until the PHASE_04 piece master (C-93)
    material_ref = models.CharField(max_length=100, blank=True, db_default="")
    current_revision = _fk("platform_core.SkivingRevision", null=True)
    status = models.CharField(max_length=16, choices=ToolStatus.choices, db_default=ToolStatus.DRAFT)
    review_reason = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "engineering_skiving_plan"
        constraints = [
            UniqueConstraint(
                fields=["style_revision", "piece_label"],
                condition=~Q(status="RETIRED"),
                name="uq_engineering_skiving_plan_piece",
            ),
            CheckConstraint(condition=trimmed_nonempty("piece_label"), name="ck_engineering_skiving_piece"),
            CheckConstraint(
                condition=in_values("status", ToolStatus.values), name="ck_engineering_skiving_plan_status"
            ),
            CheckConstraint(
                condition=~Q(status__in=["ACTIVE", "REVIEW_REQUIRED"]) | Q(current_revision__isnull=False),
                name="ck_engineering_skiving_plan_active_has_revision",
            ),
            _row_version("engineering_skiving_plan"),
        ]
        indexes = [
            models.Index(fields=["current_revision"], name="ix_eskp_current_rev"),
            *_audit_indexes("eskp"),
        ]

    def __str__(self) -> str:
        return self.piece_label


class SkivingRevision(ToolRevision):
    skiving_plan = _fk("platform_core.SkivingPlan")
    dxf_artifact = _fk("platform_core.DxfArtifact", null=True)

    class Meta:
        db_table = "engineering_skiving_revision"
        constraints = revision_constraints("engineering_skiving_revision", "skiving_plan")
        indexes = [
            models.Index(fields=["dxf_artifact"], name="ix_eskr_dxf"),
            *revision_indexes("eskr"),
        ]

    def __str__(self) -> str:
        return f"skiving {self.skiving_plan_id} r{self.revision_no}"


class SkivingRegion(models.Model):
    """A region of a skiving revision. F label and thickness are separate (DEC-065 OPEN: no conversion)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    revision = _fk("platform_core.SkivingRevision")
    seq = models.IntegerField()
    region_label = models.CharField(max_length=100, blank=True, db_default="")
    edge_ref = models.CharField(max_length=100, blank=True, db_default="")
    skiving_kind = models.CharField(max_length=64, blank=True, db_default="")
    target_f_label = models.CharField(max_length=16, null=True, blank=True)
    target_thickness_mm = models.DecimalField(max_digits=8, decimal_places=3, null=True, blank=True)
    width_mm = models.DecimalField(max_digits=8, decimal_places=3)
    machine_ref = models.CharField(max_length=100, blank=True, db_default="")
    direction = models.CharField(max_length=64, blank=True, db_default="")
    reason = models.TextField(blank=True, db_default="")
    created_at = models.DateTimeField(db_default=Now())
    created_by = _user_fk()

    class Meta:
        db_table = "engineering_skiving_region"
        constraints = [
            UniqueConstraint(fields=["revision", "seq"], name="uq_engineering_skiving_region_seq"),
            CheckConstraint(condition=Q(seq__gte=1), name="ck_engineering_skiving_region_seq_pos"),
            CheckConstraint(condition=Q(width_mm__gt=0), name="ck_engineering_skiving_region_width_pos"),
            CheckConstraint(
                condition=_positive_or_null("target_thickness_mm"),
                name="ck_engineering_skiving_region_thickness_pos",
            ),
            CheckConstraint(
                condition=Q(target_f_label__isnull=True) | trimmed_nonempty("target_f_label"),
                name="ck_engineering_skiving_region_f_label",
            ),
        ]
        indexes = [models.Index(fields=["created_by"], name="ix_eskg_created_by")]

    def __str__(self) -> str:
        return f"region {self.revision_id}#{self.seq}"


# ================================================================================ change request (C-94)
class EcrTargetKind(models.TextChoices):
    DIE_REVISION = "DIE_REVISION", "Die revision"
    CLICHE_REVISION = "CLICHE_REVISION", "Cliche revision"
    JIG_REVISION = "JIG_REVISION", "Jig revision"
    SKIVING_REVISION = "SKIVING_REVISION", "Skiving revision"
    TECHNICAL_PACKAGE = "TECHNICAL_PACKAGE", "Technical package"
    DXF_ARTIFACT = "DXF_ARTIFACT", "Current DXF artifact"


class EcrStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    SUBMITTED = "SUBMITTED", "Submitted"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    WITHDRAWN = "WITHDRAWN", "Withdrawn"
    IMPLEMENTED = "IMPLEMENTED", "Implemented by a new revision"


ECR_OPEN = ["DRAFT", "SUBMITTED", "APPROVED"]


class EngineeringChangeRequest(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    change_no = models.CharField(max_length=32)  # technical number (engine, platform_number_counter)
    target_kind = models.CharField(max_length=20, choices=EcrTargetKind.choices)
    target_id = models.UUIDField()
    reason = models.TextField()
    proposed_effectivity = models.TextField(blank=True, db_default="")  # text only (PHASE_05/07 decides)
    impact = models.JSONField(default=dict)
    status = models.CharField(max_length=12, choices=EcrStatus.choices, db_default=EcrStatus.DRAFT)
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.TextField(blank=True, db_default="")
    implemented_ref_id = models.UUIDField(null=True, blank=True)
    implemented_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "engineering_change_request"
        constraints = [
            UniqueConstraint(fields=["change_no"], name="uq_engineering_ecr_no"),
            UniqueConstraint(
                fields=["target_kind", "target_id"],
                condition=Q(status__in=ECR_OPEN),
                name="uq_engineering_ecr_one_open_per_target",
            ),
            CheckConstraint(condition=trimmed_nonempty("change_no"), name="ck_engineering_ecr_no"),
            CheckConstraint(
                condition=in_values("target_kind", EcrTargetKind.values),
                name="ck_engineering_ecr_target_kind",
            ),
            CheckConstraint(condition=Q(min_length("reason", 3)), name="ck_engineering_ecr_reason"),
            CheckConstraint(condition=_json_is_object("impact"), name="ck_engineering_ecr_impact_object"),
            CheckConstraint(
                condition=in_values("status", EcrStatus.values), name="ck_engineering_ecr_status"
            ),
            CheckConstraint(
                condition=Q(status__in=["DRAFT", "WITHDRAWN"]) | Q(submitted_at__isnull=False),
                name="ck_engineering_ecr_submitted_ts",
            ),
            CheckConstraint(
                condition=~Q(status__in=["APPROVED", "REJECTED", "IMPLEMENTED"])
                | (
                    Q(decided_by__isnull=False, decided_at__isnull=False, created_by__isnull=False)
                    & ~Q(decided_by=F("created_by"))
                ),
                name="ck_engineering_ecr_decided_by_other",
            ),
            CheckConstraint(
                condition=~Q(status="IMPLEMENTED")
                | Q(implemented_ref_id__isnull=False, implemented_at__isnull=False),
                name="ck_engineering_ecr_implemented_ref",
            ),
            CheckConstraint(
                condition=~Q(status__in=["REJECTED", "WITHDRAWN"]) | Q(min_length("decision_reason", 3)),
                name="ck_engineering_ecr_closed_reason",
            ),
            _row_version("engineering_ecr"),
        ]
        indexes = [
            models.Index(fields=["target_kind", "target_id"], name="ix_eecr_target"),
            models.Index(fields=["decided_by"], name="ix_eecr_decided_by"),
            *_audit_indexes("eecr"),
        ]

    def __str__(self) -> str:
        return self.change_no


# ================================================================================ technical package (p.17)
class PackageStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    UNDER_REVIEW = "UNDER_REVIEW", "Under review"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    RELEASED = "RELEASED", "Released (BLOCKED until PHASE_04, DEC-063)"
    SUPERSEDED = "SUPERSEDED", "Superseded"


class TechnicalPackage(AuditColumns):
    """Package per style revision (C-91). RELEASED under the DEC-075 rule set (0043) pins the released BOM /
    OPC revisions (0044, REV-0431)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    package_no = models.CharField(max_length=32)
    style_revision = _fk("platform_core.StyleRevision")
    revision_no = models.IntegerField()
    parent_package = _fk("platform_core.TechnicalPackage", null=True)
    status = models.CharField(max_length=12, choices=PackageStatus.choices, db_default=PackageStatus.DRAFT)
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.TextField(blank=True, db_default="")
    released_by = _user_fk()
    released_at = models.DateTimeField(null=True, blank=True)
    # REV-0431 (04.3 rework, migration 0044): the exact BOM / OPC revision the release check covered; set on
    # release, never changed afterwards (DB guard). A newer approved BOM / OPC needs a new release.
    released_bom_revision = _fk("platform_core.BomRevision", null=True)
    released_opc_revision = _fk("platform_core.OpcRevision", null=True)

    class Meta:
        db_table = "engineering_technical_package"
        constraints = [
            UniqueConstraint(fields=["package_no"], name="uq_engineering_package_no"),
            UniqueConstraint(
                fields=["style_revision", "revision_no"], name="uq_engineering_package_revision"
            ),
            UniqueConstraint(
                fields=["style_revision"],
                condition=Q(status="RELEASED"),
                name="uq_engineering_package_one_released",
            ),
            CheckConstraint(condition=trimmed_nonempty("package_no"), name="ck_engineering_package_no"),
            CheckConstraint(condition=Q(revision_no__gte=1), name="ck_engineering_package_revision_pos"),
            CheckConstraint(
                condition=in_values("status", PackageStatus.values), name="ck_engineering_package_status"
            ),
            CheckConstraint(
                condition=~Q(parent_package=F("id")), name="ck_engineering_package_not_own_parent"
            ),
            CheckConstraint(
                condition=Q(status="DRAFT") | Q(submitted_at__isnull=False),
                name="ck_engineering_package_submitted_ts",
            ),
            CheckConstraint(
                condition=~Q(status__in=["APPROVED", "REJECTED", "RELEASED", "SUPERSEDED"])
                | (
                    Q(decided_by__isnull=False, decided_at__isnull=False, created_by__isnull=False)
                    & ~Q(decided_by=F("created_by"))
                ),
                name="ck_engineering_package_decided_by_other",
            ),
            CheckConstraint(
                condition=~Q(status="REJECTED") | Q(min_length("decision_reason", 3)),
                name="ck_engineering_package_rejected_reason",
            ),
            CheckConstraint(
                condition=Q(released_by__isnull=True, released_at__isnull=True)
                | Q(released_by__isnull=False, released_at__isnull=False),
                name="ck_engineering_package_released_pair",
            ),
            CheckConstraint(
                condition=Q(released_bom_revision__isnull=True, released_opc_revision__isnull=True)
                | Q(released_bom_revision__isnull=False, released_opc_revision__isnull=False),
                name="ck_engineering_package_release_pin_pair",
            ),
            CheckConstraint(
                condition=Q(released_bom_revision__isnull=True) | Q(released_at__isnull=False),
                name="ck_engineering_package_release_pin_released",
            ),
            CheckConstraint(
                condition=~Q(status="RELEASED") | Q(released_bom_revision__isnull=False),
                name="ck_engineering_package_released_pinned",
            ),
            _row_version("engineering_package"),
        ]
        indexes = [
            models.Index(fields=["parent_package"], name="ix_etpk_parent"),
            models.Index(fields=["decided_by"], name="ix_etpk_decided_by"),
            models.Index(fields=["released_by"], name="ix_etpk_released_by"),
            models.Index(fields=["released_bom_revision"], name="ix_etpk_released_bom"),
            models.Index(fields=["released_opc_revision"], name="ix_etpk_released_opc"),
            *_audit_indexes("etpk"),
        ]

    def __str__(self) -> str:
        return self.package_no


class PackageItemKind(models.TextChoices):
    PATTERN_DXF = "PATTERN_DXF", "Pattern DXF (current approved)"
    DIE_REVISION = "DIE_REVISION", "Die revision"
    CLICHE_REVISION = "CLICHE_REVISION", "Cliche revision"
    JIG_REVISION = "JIG_REVISION", "Jig revision"
    SKIVING_REVISION = "SKIVING_REVISION", "Skiving revision"
    BOM = "BOM", "BOM (PHASE_04)"
    OPC = "OPC", "Operation card (PHASE_04)"
    QUALITY_SPEC = "QUALITY_SPEC", "Quality spec (later phase)"
    SAMPLE_APPROVAL = "SAMPLE_APPROVAL", "Sample approval (later phase)"


PLACEHOLDER_ITEM_KINDS = ["BOM", "OPC", "QUALITY_SPEC", "SAMPLE_APPROVAL"]


class PackageItemAvailability(models.TextChoices):
    REFERENCED = "REFERENCED", "References a revision"
    NOT_AVAILABLE_IN_PHASE_03 = "NOT_AVAILABLE_IN_PHASE_03", "Not available before its phase (C-92)"


class PackageItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    package = _fk("platform_core.TechnicalPackage")
    item_kind = models.CharField(max_length=20, choices=PackageItemKind.choices)
    ref_id = models.UUIDField(null=True, blank=True)  # = the typed FK below (CHECK)
    dxf_artifact = _fk("platform_core.DxfArtifact", null=True)
    die_revision = _fk("platform_core.DieRevision", null=True)
    cliche_revision = _fk("platform_core.ClicheRevision", null=True)
    jig_revision = _fk("platform_core.JigRevision", null=True)
    skiving_revision = _fk("platform_core.SkivingRevision", null=True)
    availability = models.CharField(max_length=28, choices=PackageItemAvailability.choices)
    created_at = models.DateTimeField(db_default=Now())
    created_by = _user_fk()

    class Meta:
        db_table = "engineering_package_item"
        constraints = [
            UniqueConstraint(
                fields=["package", "item_kind", "ref_id"],
                nulls_distinct=False,
                name="uq_engineering_package_item",
            ),
            CheckConstraint(
                condition=in_values("item_kind", PackageItemKind.values),
                name="ck_engineering_package_item_kind",
            ),
            CheckConstraint(
                condition=in_values("availability", PackageItemAvailability.values),
                name="ck_engineering_package_item_availability",
            ),
            CheckConstraint(
                condition=Q(
                    ref_id=Coalesce(
                        "dxf_artifact", "die_revision", "cliche_revision", "jig_revision", "skiving_revision"
                    )
                )
                | Q(
                    ref_id__isnull=True,
                    dxf_artifact__isnull=True,
                    die_revision__isnull=True,
                    cliche_revision__isnull=True,
                    jig_revision__isnull=True,
                    skiving_revision__isnull=True,
                ),
                name="ck_engineering_package_item_ref_id",
            ),
            CheckConstraint(
                condition=Q(
                    item_kind__in=PLACEHOLDER_ITEM_KINDS,
                    availability="NOT_AVAILABLE_IN_PHASE_03",
                    ref_id__isnull=True,
                    dxf_artifact__isnull=True,
                    die_revision__isnull=True,
                    cliche_revision__isnull=True,
                    jig_revision__isnull=True,
                    skiving_revision__isnull=True,
                )
                | Q(
                    item_kind="PATTERN_DXF",
                    availability="REFERENCED",
                    ref_id__isnull=False,
                    dxf_artifact__isnull=False,
                    die_revision__isnull=True,
                    cliche_revision__isnull=True,
                    jig_revision__isnull=True,
                    skiving_revision__isnull=True,
                )
                | Q(
                    item_kind="DIE_REVISION",
                    availability="REFERENCED",
                    ref_id__isnull=False,
                    dxf_artifact__isnull=True,
                    die_revision__isnull=False,
                    cliche_revision__isnull=True,
                    jig_revision__isnull=True,
                    skiving_revision__isnull=True,
                )
                | Q(
                    item_kind="CLICHE_REVISION",
                    availability="REFERENCED",
                    ref_id__isnull=False,
                    dxf_artifact__isnull=True,
                    die_revision__isnull=True,
                    cliche_revision__isnull=False,
                    jig_revision__isnull=True,
                    skiving_revision__isnull=True,
                )
                | Q(
                    item_kind="JIG_REVISION",
                    availability="REFERENCED",
                    ref_id__isnull=False,
                    dxf_artifact__isnull=True,
                    die_revision__isnull=True,
                    cliche_revision__isnull=True,
                    jig_revision__isnull=False,
                    skiving_revision__isnull=True,
                )
                | Q(
                    item_kind="SKIVING_REVISION",
                    availability="REFERENCED",
                    ref_id__isnull=False,
                    dxf_artifact__isnull=True,
                    die_revision__isnull=True,
                    cliche_revision__isnull=True,
                    jig_revision__isnull=True,
                    skiving_revision__isnull=False,
                ),
                name="ck_engineering_package_item_ref_by_kind",
            ),
        ]
        indexes = [
            models.Index(fields=["dxf_artifact"], name="ix_etpi_dxf"),
            models.Index(fields=["die_revision"], name="ix_etpi_die_rev"),
            models.Index(fields=["cliche_revision"], name="ix_etpi_cliche_rev"),
            models.Index(fields=["jig_revision"], name="ix_etpi_jig_rev"),
            models.Index(fields=["skiving_revision"], name="ix_etpi_skiving_rev"),
            models.Index(fields=["created_by"], name="ix_etpi_created_by"),
        ]

    def __str__(self) -> str:
        return f"item {self.package_id} {self.item_kind}"


# ======================================================================== tool fabrication (page 10, C-90)
class NeedType(models.TextChoices):
    NEW = "NEW", "New tool"
    ADDITIONAL_COPY = "ADDITIONAL_COPY", "Additional copy"
    REPAIR = "REPAIR", "Repair"


class FabricationStatus(models.TextChoices):
    NEED_DRAFT = "NEED_DRAFT", "Need drafted (Engineering)"
    NEED_APPROVED = "NEED_APPROVED", "Need approved (Engineering approver)"
    IN_SUPPLY = "IN_SUPPLY", "Accepted by Supply"
    IN_FABRICATION = "IN_FABRICATION", "In fabrication (Supply follow-up)"
    READY_ANNOUNCED = "READY_ANNOUNCED", "Ready announced (not a receipt, SUP-03)"
    PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED", "Partially received (toolroom)"
    RECEIVED = "RECEIVED", "Received (toolroom)"
    READY_FOR_USE = "READY_FOR_USE", "Fit confirmed, ready for use"
    CANCELLED = "CANCELLED", "Cancelled"


FABRICATION_CLOSED = ["READY_FOR_USE", "CANCELLED"]


class ToolFabricationRequest(ToolRefColumns, AuditColumns):
    """One aggregate with stage ownership (C-90): Engineering need/approval -> Supply follow-up -> toolroom
    receipt -> Engineering fit. Supplier = text until PHASE_06 (DEC-033)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request_no = models.CharField(max_length=32)
    die_revision = _fk("platform_core.DieRevision", null=True)
    cliche_revision = _fk("platform_core.ClicheRevision", null=True)
    jig_revision = _fk("platform_core.JigRevision", null=True)
    skiving_revision = _fk("platform_core.SkivingRevision", null=True)
    need_type = models.CharField(max_length=16, choices=NeedType.choices)
    quantity = models.IntegerField()
    needed_by = models.DateField(null=True, blank=True)
    similar_check_note = models.TextField(blank=True, db_default="")
    status = models.CharField(
        max_length=20, choices=FabricationStatus.choices, db_default=FabricationStatus.NEED_DRAFT
    )
    supplier_ref = models.CharField(max_length=200, blank=True, db_default="")
    received_quantity = models.IntegerField(db_default=0)
    quarantined_quantity = models.IntegerField(db_default=0)
    approved_by = _user_fk()
    approved_at = models.DateTimeField(null=True, blank=True)
    accepted_by = _user_fk()
    accepted_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.TextField(blank=True, db_default="")
    create_idempotency_key = models.UUIDField()

    class Meta:
        db_table = "engineering_tool_fabrication_request"
        constraints = [
            UniqueConstraint(fields=["request_no"], name="uq_engineering_fab_request_no"),
            UniqueConstraint(fields=["create_idempotency_key"], name="uq_engineering_fab_request_key"),
            # SUP-01: one open request per (tool, need type)
            UniqueConstraint(
                fields=["tool_kind", "tool_id", "need_type"],
                condition=~Q(status__in=FABRICATION_CLOSED),
                name="uq_engineering_fab_request_one_open",
            ),
            *tool_ref_constraints("engineering_fab_request"),
            CheckConstraint(
                condition=(
                    Q(tool_kind="DIE", die_revision__isnull=False)
                    & Q(
                        cliche_revision__isnull=True, jig_revision__isnull=True, skiving_revision__isnull=True
                    )
                )
                | (
                    Q(tool_kind="CLICHE", cliche_revision__isnull=False)
                    & Q(die_revision__isnull=True, jig_revision__isnull=True, skiving_revision__isnull=True)
                )
                | (
                    Q(tool_kind="JIG", jig_revision__isnull=False)
                    & Q(
                        die_revision__isnull=True, cliche_revision__isnull=True, skiving_revision__isnull=True
                    )
                )
                | (
                    Q(tool_kind="SKIVING", skiving_revision__isnull=False)
                    & Q(die_revision__isnull=True, cliche_revision__isnull=True, jig_revision__isnull=True)
                ),
                name="ck_engineering_fab_request_revision_ref",
            ),
            CheckConstraint(condition=trimmed_nonempty("request_no"), name="ck_engineering_fab_request_no"),
            CheckConstraint(
                condition=in_values("need_type", NeedType.values), name="ck_engineering_fab_request_need"
            ),
            CheckConstraint(condition=Q(quantity__gt=0), name="ck_engineering_fab_request_qty_pos"),
            CheckConstraint(
                condition=in_values("status", FabricationStatus.values),
                name="ck_engineering_fab_request_status",
            ),
            # SUP-04 / INV-03-08: never more received + quarantined than requested; never negative
            CheckConstraint(
                condition=Q(received_quantity__gte=0, quarantined_quantity__gte=0)
                & Q(quantity__gte=F("received_quantity") + F("quarantined_quantity")),
                name="ck_engineering_fab_request_received_le_qty",
            ),
            CheckConstraint(
                condition=Q(status__in=["NEED_DRAFT", "CANCELLED"])
                | (
                    Q(approved_by__isnull=False, approved_at__isnull=False, created_by__isnull=False)
                    & ~Q(approved_by=F("created_by"))
                ),
                name="ck_engineering_fab_request_approved_by_other",
            ),
            CheckConstraint(
                condition=Q(status__in=["NEED_DRAFT", "NEED_APPROVED", "CANCELLED"])
                | Q(accepted_by__isnull=False, accepted_at__isnull=False),
                name="ck_engineering_fab_request_accepted_pair",
            ),
            CheckConstraint(
                condition=~Q(status="CANCELLED") | Q(min_length("cancel_reason", 3)),
                name="ck_engineering_fab_request_cancel_reason",
            ),
            _row_version("engineering_fab_request"),
        ]
        indexes = [
            *tool_ref_indexes("etfr"),
            models.Index(fields=["die_revision"], name="ix_etfr_die_rev"),
            models.Index(fields=["cliche_revision"], name="ix_etfr_cliche_rev"),
            models.Index(fields=["jig_revision"], name="ix_etfr_jig_rev"),
            models.Index(fields=["skiving_revision"], name="ix_etfr_skiving_rev"),
            models.Index(fields=["status"], name="ix_etfr_status"),
            models.Index(fields=["approved_by"], name="ix_etfr_approved_by"),
            models.Index(fields=["accepted_by"], name="ix_etfr_accepted_by"),
            *_audit_indexes("etfr"),
        ]

    def __str__(self) -> str:
        return self.request_no


class ToolLocationProjection(models.Model):
    """Read model for Engineering (pages 9/12/13): copies per tool, rebuilt from toolroom outbox events."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tool_kind = models.CharField(max_length=8, choices=ToolKind.choices)
    tool_id = models.UUIDField()
    copies_total = models.IntegerField(db_default=0)
    copies_available = models.IntegerField(db_default=0)
    copies_quarantined = models.IntegerField(db_default=0)
    copies_issued = models.IntegerField(db_default=0)
    copies_under_repair = models.IntegerField(db_default=0)
    copies_missing = models.IntegerField(db_default=0)
    copies_scrapped = models.IntegerField(db_default=0)
    locations = models.JSONField(default=list)
    as_of = models.DateTimeField()
    source_event_id = models.UUIDField(null=True, blank=True)
    updated_at = models.DateTimeField(db_default=Now())
    row_version = models.BigIntegerField(db_default=1)

    class Meta:
        db_table = "engineering_tool_location_projection"
        constraints = [
            UniqueConstraint(fields=["tool_kind", "tool_id"], name="uq_engineering_tool_projection_tool"),
            CheckConstraint(
                condition=in_values("tool_kind", ToolKind.values), name="ck_engineering_tool_projection_kind"
            ),
            CheckConstraint(
                condition=Q(
                    copies_available__gte=0,
                    copies_quarantined__gte=0,
                    copies_issued__gte=0,
                    copies_under_repair__gte=0,
                    copies_missing__gte=0,
                    copies_scrapped__gte=0,
                )
                & Q(
                    copies_total=F("copies_available")
                    + F("copies_quarantined")
                    + F("copies_issued")
                    + F("copies_under_repair")
                    + F("copies_missing")
                    + F("copies_scrapped")
                ),
                name="ck_engineering_tool_projection_counts",
            ),
            CheckConstraint(
                condition=_json_array("locations"), name="ck_engineering_tool_projection_locations_array"
            ),
            _row_version("engineering_tool_projection"),
        ]

    def __str__(self) -> str:
        return f"{self.tool_kind}:{self.tool_id}"
