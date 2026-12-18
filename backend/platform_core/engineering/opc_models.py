"""Engineering OPC tables (PHASE_04 / 04.2): resource classes, operation templates, OPC revisions (per style
revision), operations, finish-to-start dependencies and resource requirements.

Design: docs/discovery/DATA_TABLE.md "PHASE_04 / 04.1 additions" section 4; STATE_TRANSITIONS.md 7.2;
docs/db/ERD.md section 9; conflicts C-109 ... C-111, C-120, C-123, C-138, C-139.

* The OPC is a DAG (OPC-01, INV-04-07). The database refuses a self edge (CHECK), an edge between operations
  of different revisions and an edge that closes a cycle (trigger with a per-revision advisory lock, 0040);
  the engine (04.3) validates the whole graph again on submit / approve (``OPC_DEPENDENCY_CYCLE``). Edge
  endpoints never change, so the trigger on INSERT is sufficient.
* Approval of OPC revisions and operation templates waits for DEC-010 (engine answers ``RULE_NOT_APPROVED``);
  the schema only carries the states. No line instance, machine instance or calendar here (C-111, C-123).
* Resource requirements name **classes** (skill, machine class, tool kind, rack) and, optionally, one APPROVED
  PHASE_03 die / jig / cliche revision.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint

from platform_core.engineering.models import (
    ToolRevision,
    _audit_indexes,
    _fk,
    _json_array,
    _row_version,
    revision_constraints,
    revision_indexes,
)
from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import in_values, trimmed_nonempty

CLASS_CODE_PATTERN = r"^[A-Z][A-Z0-9_]{1,31}$"
OPERATION_CODE_PATTERN = r"^[A-Z]{2,5}-[0-9]{3}$"  # e.g. BAG-030 (time_capacity_v1 ENGINE_CONTRACT.json)


class CatalogueStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    RETIRED = "RETIRED", "Retired"


class ResourceKind(models.TextChoices):
    SKILL = "SKILL", "Skill class"
    MACHINE_CLASS = "MACHINE_CLASS", "Machine class"
    TOOL_KIND = "TOOL_KIND", "Tool kind"
    RACK = "RACK", "Rack / dryer"


class ResourceClass(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=16, choices=ResourceKind.choices)
    code = models.CharField(max_length=32)
    label_fa = models.CharField(max_length=100)
    status = models.CharField(
        max_length=8, choices=CatalogueStatus.choices, db_default=CatalogueStatus.ACTIVE
    )

    class Meta:
        db_table = "engineering_resource_class"
        constraints = [
            UniqueConstraint(fields=["kind", "code"], name="uq_engineering_resource_class_code"),
            CheckConstraint(
                condition=in_values("kind", ResourceKind.values), name="ck_engineering_resource_class_kind"
            ),
            CheckConstraint(
                condition=Q(code__regex=CLASS_CODE_PATTERN), name="ck_engineering_resource_class_code"
            ),
            CheckConstraint(
                condition=trimmed_nonempty("label_fa"), name="ck_engineering_resource_class_label"
            ),
            CheckConstraint(
                condition=in_values("status", CatalogueStatus.values),
                name="ck_engineering_resource_class_status",
            ),
            _row_version("engineering_resource_class"),
        ]
        indexes = _audit_indexes("erescl")


class Family(models.TextChoices):
    """Families of the time spec (time_capacity_v1). ACCESSORY / SET: no template until DEC-010 (C-109)."""

    BAG = "BAG", "Bag"
    SHOE = "SHOE", "Shoe (route is a proposal, DEC-010)"
    BELT = "BELT", "Belt"
    POCKET = "POCKET", "Pocket item"


class OperationKind(models.TextChoices):
    MANUAL = "MANUAL", "Manual (person time)"
    MACHINE = "MACHINE", "Machine"
    WAIT = "WAIT", "Wait / cure (calendar time, no person)"
    QC = "QC", "Quality check"
    SETUP = "SETUP", "Setup (per batch)"


class TemplateProvenance(models.TextChoices):
    LEGACY_ROUTE = "LEGACY_ROUTE", "Legacy route"
    CONDITIONAL = "CONDITIONAL", "Conditional"
    PROPOSED = "PROPOSED", "Proposed (not approved)"


class OperationTemplate(ToolRevision):
    """Family reference operation; a starting point copied into a style OPC, never a standard (C-138)."""

    operation_code = models.CharField(max_length=16)
    family = models.CharField(max_length=8, choices=Family.choices)
    title_fa = models.CharField(max_length=200)
    route_stage = models.CharField(max_length=60, blank=True, db_default="")
    output_uom = _fk("platform_core.MaterialUom", null=True)
    op_kind = models.CharField(max_length=8, choices=OperationKind.choices)
    optional = models.BooleanField(db_default=False)
    provenance_tag = models.CharField(max_length=16, choices=TemplateProvenance.choices)
    legacy_aliases = models.JSONField(default=list)  # C-120: old station titles (mapped, not replaced)

    class Meta:
        db_table = "engineering_operation_template"
        constraints = [
            *revision_constraints("engineering_operation_template", "operation_code"),
            CheckConstraint(
                condition=Q(operation_code__regex=OPERATION_CODE_PATTERN),
                name="ck_engineering_operation_template_code",
            ),
            CheckConstraint(
                condition=in_values("family", Family.values), name="ck_engineering_operation_template_family"
            ),
            CheckConstraint(
                condition=trimmed_nonempty("title_fa"), name="ck_engineering_operation_template_title"
            ),
            CheckConstraint(
                condition=in_values("op_kind", OperationKind.values),
                name="ck_engineering_operation_template_kind",
            ),
            CheckConstraint(
                condition=in_values("provenance_tag", TemplateProvenance.values),
                name="ck_engineering_operation_template_provenance",
            ),
            CheckConstraint(
                condition=_json_array("legacy_aliases"), name="ck_engineering_operation_template_aliases"
            ),
        ]
        indexes = [
            models.Index(fields=["family", "operation_code"], name="ix_eoptpl_family"),
            models.Index(fields=["output_uom"], name="ix_eoptpl_uom"),
            *revision_indexes("eoptpl"),
        ]


class OpcRevision(ToolRevision):
    opc_no = models.CharField(max_length=32)  # technical number (engine)
    style_revision = _fk("platform_core.StyleRevision")
    output_uom = _fk("platform_core.UnitOfMeasure")  # PIECE / PAIR (DEC-058)
    copied_from_opc_revision = _fk("platform_core.OpcRevision", null=True)
    change_request = _fk("platform_core.EngineeringChangeRequest", null=True)
    note = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "engineering_opc_revision"
        constraints = [
            *revision_constraints("engineering_opc_revision", "style_revision"),
            UniqueConstraint(fields=["opc_no"], name="uq_engineering_opc_revision_opc_no"),
            CheckConstraint(condition=trimmed_nonempty("opc_no"), name="ck_engineering_opc_revision_opc_no"),
            CheckConstraint(
                condition=~Q(copied_from_opc_revision=F("id")),
                name="ck_engineering_opc_revision_not_own_copy",
            ),
        ]
        indexes = [
            models.Index(fields=["style_revision", "status"], name="ix_eopc_style_status"),
            models.Index(fields=["output_uom"], name="ix_eopc_output_uom"),
            models.Index(fields=["copied_from_opc_revision"], name="ix_eopc_copied_from"),
            models.Index(fields=["change_request"], name="ix_eopc_ecr"),
            *revision_indexes("eopc"),
        ]

    def __str__(self) -> str:
        return f"{self.opc_no} r{self.revision_no}"


class OpcOperation(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    opc_revision = _fk("platform_core.OpcRevision")
    seq_label = models.CharField(max_length=16)  # e.g. «۱۰» (text)
    template = _fk("platform_core.OperationTemplate", null=True)  # the template revision row (provenance)
    title_fa = models.CharField(max_length=200)
    op_kind = models.CharField(max_length=8, choices=OperationKind.choices)
    output_uom = _fk("platform_core.MaterialUom", null=True)
    optional = models.BooleanField(db_default=False)
    alternative_group = models.CharField(max_length=32, blank=True, db_default="")
    min_persons = models.SmallIntegerField(db_default=0)
    max_persons = models.SmallIntegerField(db_default=0)
    bom_node = _fk("platform_core.BomNode", null=True)
    quality_gate = models.BooleanField(db_default=False)

    class Meta:
        db_table = "engineering_opc_operation"
        constraints = [
            UniqueConstraint(fields=["opc_revision", "seq_label"], name="uq_engineering_opc_operation_seq"),
            CheckConstraint(condition=trimmed_nonempty("seq_label"), name="ck_engineering_opc_operation_seq"),
            CheckConstraint(
                condition=trimmed_nonempty("title_fa"), name="ck_engineering_opc_operation_title"
            ),
            CheckConstraint(
                condition=in_values("op_kind", OperationKind.values), name="ck_engineering_opc_operation_kind"
            ),
            CheckConstraint(
                condition=Q(min_persons__gte=0) & Q(max_persons__gte=F("min_persons")),
                name="ck_engineering_opc_operation_persons",
            ),
            _row_version("engineering_opc_operation"),
        ]
        indexes = [
            models.Index(fields=["template"], name="ix_eopop_template"),
            models.Index(fields=["output_uom"], name="ix_eopop_uom"),
            models.Index(fields=["bom_node"], name="ix_eopop_bom_node"),
            *_audit_indexes("eopop"),
        ]


class DependencyKind(models.TextChoices):
    FINISH_START = "FINISH_START", "Finish to start (other kinds: DEC-010)"


class OpcDependency(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    opc_revision = _fk("platform_core.OpcRevision")
    predecessor = _fk("platform_core.OpcOperation")
    successor = _fk("platform_core.OpcOperation")
    kind = models.CharField(
        max_length=16, choices=DependencyKind.choices, db_default=DependencyKind.FINISH_START
    )

    class Meta:
        db_table = "engineering_opc_dependency"
        constraints = [
            UniqueConstraint(fields=["predecessor", "successor"], name="uq_engineering_opc_dependency_edge"),
            # OPC-01: no self loop (cycles through other operations: trigger 0040)
            CheckConstraint(
                condition=~Q(predecessor=F("successor")), name="ck_engineering_opc_dependency_no_self"
            ),
            CheckConstraint(
                condition=in_values("kind", DependencyKind.values), name="ck_engineering_opc_dependency_kind"
            ),
            _row_version("engineering_opc_dependency"),
        ]
        indexes = [
            models.Index(fields=["opc_revision"], name="ix_eopdep_revision"),
            models.Index(fields=["successor"], name="ix_eopdep_successor"),
            *_audit_indexes("eopdep"),
        ]


class OpcResourceRequirement(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    opc_revision = _fk("platform_core.OpcRevision")  # = the operation's revision (trigger 0040)
    operation = _fk("platform_core.OpcOperation")
    resource_class = _fk("platform_core.ResourceClass")
    quantity = models.IntegerField(db_default=1)
    concurrent = models.BooleanField(db_default=False)
    die_revision = _fk("platform_core.DieRevision", null=True)
    jig_revision = _fk("platform_core.JigRevision", null=True)
    cliche_revision = _fk("platform_core.ClicheRevision", null=True)

    class Meta:
        db_table = "engineering_opc_resource_requirement"
        constraints = [
            UniqueConstraint(
                fields=["operation", "resource_class", "die_revision", "jig_revision", "cliche_revision"],
                nulls_distinct=False,
                name="uq_engineering_opc_resource_requirement_need",
            ),
            CheckConstraint(condition=Q(quantity__gte=1), name="ck_engineering_opc_resource_requirement_qty"),
            CheckConstraint(
                condition=Q(die_revision__isnull=True, jig_revision__isnull=True)
                | Q(die_revision__isnull=True, cliche_revision__isnull=True)
                | Q(jig_revision__isnull=True, cliche_revision__isnull=True),
                name="ck_engineering_opc_resource_requirement_one_tool",
            ),
            _row_version("engineering_opc_resource_requirement"),
        ]
        indexes = [
            models.Index(fields=["opc_revision"], name="ix_eopreq_revision"),
            models.Index(fields=["resource_class"], name="ix_eopreq_class"),
            models.Index(fields=["die_revision"], name="ix_eopreq_die_rev"),
            models.Index(fields=["jig_revision"], name="ix_eopreq_jig_rev"),
            models.Index(fields=["cliche_revision"], name="ix_eopreq_cliche_rev"),
            *_audit_indexes("eopreq"),
        ]
