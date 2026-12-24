"""Rule registry tables (PHASE_11 / 11.2, page 47; D10, D11). Installed empty.

* ``RuleDefinition``   a rule that has no home in another module (P11-C-01); always names its decision.
* ``RuleRevision``     content of a rule: scope, inputs, a **closed expression tree** (jsonb, checked node
  by node in trigger ``phase11_rule_revision_guard``; no SQL, script, template or function name can be
  stored), result type and unit. A published revision never changes. Which scope wins is
  DEC-144 (PROVISIONAL: the more specific one), decided in ``effective.py``, not in the database.
* ``RuleGoldenCase``   expected results; editable only while the revision is DRAFT.
* ``RuleSimulation``   result of an impact run; final once finished; pins the revision version it looked at.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, Q, UniqueConstraint
from django.db.models.functions import Now

from platform_core.engineering.models import (
    _audit_indexes,
    _fk,
    _json_array,
    _row_version,
    _user_fk,
)
from platform_core.models import _json_is_object
from platform_core.planning.common import status_check
from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import (
    DECISION_ID_PATTERN,
    ERROR_CODE_PATTERN,
    MODULE_PATTERN,
    SYSTEM_KEY_PATTERN,
    in_values,
    trimmed_nonempty,
)

from .common import UOM_MAX, ConfigRevision, ConfigRevisionStatus, revision_constraints, revision_indexes


class RuleGroup(models.TextChoices):
    PLANNING = "PLANNING", "Planning"
    QUALITY = "QUALITY", "Quality"
    SUPPLY = "SUPPLY", "Supply"
    WAREHOUSE = "WAREHOUSE", "Warehouse"
    PRODUCTION = "PRODUCTION", "Production"
    CODING = "CODING", "Coding"
    COSTING = "COSTING", "Costing"
    PLATFORM = "PLATFORM", "Platform"


class RuleDefinition(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    rule_key = models.CharField(max_length=64)
    group = models.CharField(max_length=10, choices=RuleGroup.choices, db_column="rule_group")
    label_fa = models.CharField(max_length=200)
    owner_module = models.CharField(max_length=32)
    decision_id = models.CharField(max_length=7)

    class Meta:
        db_table = "platform_rule_definition"
        constraints = [
            UniqueConstraint(fields=["rule_key"], name="uq_rule_definition_key"),
            CheckConstraint(condition=Q(rule_key__regex=SYSTEM_KEY_PATTERN), name="ck_rule_definition_key"),
            status_check("rule_definition", "group", RuleGroup.values),
            CheckConstraint(condition=trimmed_nonempty("label_fa"), name="ck_rule_definition_label"),
            CheckConstraint(
                condition=Q(owner_module__regex=MODULE_PATTERN), name="ck_rule_definition_module"
            ),
            CheckConstraint(
                condition=Q(decision_id__regex=DECISION_ID_PATTERN), name="ck_rule_definition_decision"
            ),
            _row_version("rule_definition"),
        ]
        indexes = [
            models.Index(fields=["group", "rule_key"], name="ix_ruledef_group"),
            *_audit_indexes("ruledef"),
        ]

    def __str__(self) -> str:
        return self.rule_key


class RuleScopeLevel(models.TextChoices):
    FACTORY = "FACTORY", "Factory"
    UNIT = "UNIT", "Organisation unit"
    LINE = "LINE", "Production line"
    PRODUCT = "PRODUCT", "Product"
    STYLE = "STYLE", "Style"


class RuleValueType(models.TextChoices):
    DECIMAL = "DECIMAL", "Decimal"
    INTEGER = "INTEGER", "Integer"
    BOOLEAN = "BOOLEAN", "Boolean"
    TEXT = "TEXT", "Text"
    ENUM = "ENUM", "Enum"
    DATE = "DATE", "Date"


SCOPE_COLUMNS = {
    RuleScopeLevel.UNIT: "scope_unit",
    RuleScopeLevel.LINE: "scope_line",
    RuleScopeLevel.PRODUCT: "scope_product",
    RuleScopeLevel.STYLE: "scope_style",
}


def _scope_shape() -> Q:
    """Exactly the column of ``scope_level`` is filled; none for FACTORY."""
    out = Q(scope_level=RuleScopeLevel.FACTORY, **{f"{c}__isnull": True for c in SCOPE_COLUMNS.values()})
    for level, col in SCOPE_COLUMNS.items():
        out |= Q(
            scope_level=level,
            **{f"{c}__isnull": c != col for c in SCOPE_COLUMNS.values()},
        )
    return out


class RuleRevision(ConfigRevision):
    rule = _fk("platform_core.RuleDefinition")
    scope_level = models.CharField(max_length=8, choices=RuleScopeLevel.choices)
    # contract ``scope.entity_id`` = the one filled column (real foreign keys instead of a loose id)
    scope_unit = _fk("platform_core.OrgUnit", null=True)
    scope_line = _fk("platform_core.LineInstance", null=True)
    scope_product = _fk("platform_core.Product", null=True)
    scope_style = _fk("platform_core.Style", null=True)
    inputs = models.JSONField(default=list)
    expression = models.JSONField()
    result_type = models.CharField(max_length=8, choices=RuleValueType.choices)
    result_uom = models.CharField(max_length=UOM_MAX, null=True, blank=True)
    # set together with the submission: every golden case passed in the engine at this moment
    golden_checked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "platform_rule_revision"
        constraints = [
            *revision_constraints("rule_revision", "rule"),
            UniqueConstraint(
                fields=[
                    "rule",
                    "scope_level",
                    "scope_unit",
                    "scope_line",
                    "scope_product",
                    "scope_style",
                ],
                condition=Q(status=ConfigRevisionStatus.PUBLISHED),
                nulls_distinct=False,
                name="uq_rule_revision_one_published",
            ),
            status_check("rule_revision", "scope_level", RuleScopeLevel.values),
            CheckConstraint(condition=_scope_shape(), name="ck_rule_revision_scope"),
            CheckConstraint(condition=_json_array("inputs"), name="ck_rule_revision_inputs_array"),
            CheckConstraint(condition=_json_is_object("expression"), name="ck_rule_revision_expr_object"),
            status_check("rule_revision", "result_type", RuleValueType.values),
            CheckConstraint(
                condition=Q(result_uom__isnull=True) | trimmed_nonempty("result_uom"),
                name="ck_rule_revision_result_uom",
            ),
            CheckConstraint(
                condition=(Q(status=ConfigRevisionStatus.DRAFT) & Q(golden_checked_at__isnull=True))
                | Q(restored_from__isnull=False)
                | (~Q(status=ConfigRevisionStatus.DRAFT) & Q(golden_checked_at__isnull=False)),
                name="ck_rule_revision_golden_checked",
            ),
        ]
        indexes = [
            models.Index(fields=["scope_unit"], name="ix_rulerev_unit"),
            models.Index(fields=["scope_line"], name="ix_rulerev_line"),
            models.Index(fields=["scope_product"], name="ix_rulerev_product"),
            models.Index(fields=["scope_style"], name="ix_rulerev_style"),
            *revision_indexes("rulerev"),
        ]

    def __str__(self) -> str:
        return f"{self.rule_id} r{self.revision_no} [{self.status}]"


class RuleGoldenCase(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    revision = _fk("platform_core.RuleRevision")
    case_no = models.IntegerField()
    inputs = models.JSONField(default=dict)
    expected = models.CharField(max_length=100, blank=True)
    source_ref = models.CharField(max_length=200)
    author_ids = models.JSONField(default=list)  # creator and every editor, trigger-maintained

    class Meta:
        db_table = "platform_rule_golden_case"
        constraints = [
            UniqueConstraint(fields=["revision", "case_no"], name="uq_rule_golden_case_no"),
            CheckConstraint(condition=Q(case_no__gte=1), name="ck_rule_golden_case_no_pos"),
            CheckConstraint(condition=_json_is_object("inputs"), name="ck_rule_golden_case_inputs_object"),
            CheckConstraint(condition=trimmed_nonempty("source_ref"), name="ck_rule_golden_case_source"),
            CheckConstraint(condition=Q(created_by__isnull=False), name="ck_rule_golden_case_author"),
            CheckConstraint(condition=_json_array("author_ids"), name="ck_rule_golden_case_author_ids"),
            _row_version("rule_golden_case"),
        ]
        indexes = _audit_indexes("rulegold")

    def __str__(self) -> str:
        return f"{self.revision_id} #{self.case_no}"


class SimulationState(models.TextChoices):
    QUEUED = "QUEUED", "Queued"
    RUNNING = "RUNNING", "Running"
    SUCCEEDED = "SUCCEEDED", "Succeeded"
    FAILED = "FAILED", "Failed"


_LIVE = [SimulationState.QUEUED, SimulationState.RUNNING]


class RuleSimulation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    revision = _fk("platform_core.RuleRevision")
    # row_version of the revision when the run was requested (trigger): a draft may change afterwards
    revision_version = models.BigIntegerField(db_default=1)
    state = models.CharField(
        max_length=10, choices=SimulationState.choices, db_default=SimulationState.QUEUED
    )
    started_by = _user_fk(null=False)
    job_run = _fk("platform_core.JobRun", null=True)
    golden_passed = models.BooleanField(null=True, blank=True)
    impacts = models.JSONField(default=list)
    error_code = models.CharField(max_length=64, blank=True, db_default="")
    created_at = models.DateTimeField(db_default=Now())
    updated_at = models.DateTimeField(db_default=Now())
    finished_at = models.DateTimeField(null=True, blank=True)
    row_version = models.BigIntegerField(db_default=1)

    class Meta:
        db_table = "platform_rule_simulation"
        constraints = [
            status_check("rule_simulation", "state", SimulationState.values),
            CheckConstraint(condition=_json_array("impacts"), name="ck_rule_simulation_impacts_array"),
            CheckConstraint(
                condition=(
                    in_values("state", _LIVE)
                    & Q(finished_at__isnull=True, golden_passed__isnull=True, impacts=[], error_code="")
                )
                | (
                    Q(state=SimulationState.SUCCEEDED)
                    & Q(finished_at__isnull=False, golden_passed__isnull=False, error_code="")
                )
                | (
                    Q(state=SimulationState.FAILED)
                    & Q(finished_at__isnull=False, impacts=[], error_code__regex=ERROR_CODE_PATTERN)
                ),
                name="ck_rule_simulation_result",
            ),
            _row_version("rule_simulation"),
        ]
        indexes = [
            models.Index(fields=["revision", "created_at"], name="ix_rulesim_revision"),
            models.Index(fields=["started_by"], name="ix_rulesim_started_by"),
            models.Index(fields=["job_run"], name="ix_rulesim_job_run"),
        ]

    def __str__(self) -> str:
        return f"{self.revision_id} [{self.state}]"
