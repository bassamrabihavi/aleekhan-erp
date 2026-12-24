"""Form layouts and dynamic field values (PHASE_11 / 11.2, page 42; D8). Installed empty.

* ``FormLayout`` / ``FormLayoutRevision``  which fields a form shows, in which zone and order, and whether a
  field is mandatory. A layout can hide or narrow a field, never reveal one: access rights stay with the
  owning module (P11-INV-12). A mandatory field applies to records created from ``effective_from`` on; the
  database never re-validates an existing record (P11-INV-11).
* ``DynamicFieldValueSet``  one row per record; its ``row_version`` is the version of the whole set
  (contract ``DynamicFieldValueSet.row_version``) and its lock is the lock of the set.
* ``DynamicFieldRetirement``  request to retire a published field and its decision by a second person (1104).
* ``DynamicFieldValue``     canonical text of one published field; never deleted, NULL = cleared.

Only the scopes customer, product, style, order and serial can hold values or be published (D8); warehouse
and production forms (D9) need a later reviewed migration.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint

from platform_core.engineering.models import _audit_indexes, _fk, _json_array, _row_version, _user_fk
from platform_core.planning.common import status_check
from platform_core.product_identity.models import AuditColumns
from platform_core.rules.common import (
    ConfigRevision,
    ConfigRevisionStatus,
    pair_check,
    reason_check,
    revision_constraints,
    revision_indexes,
)
from platform_core.schema_common import ENTITY_TYPE_PATTERN, min_length, trimmed_nonempty

FORM_ENTITY_SCOPES = ("customer", "product", "style", "order", "serial")  # = phase11_entity_table (1102)


class FormLayout(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entity_scope = models.CharField(max_length=64)
    label_fa = models.CharField(max_length=200)

    class Meta:
        db_table = "platform_form_layout"
        constraints = [
            UniqueConstraint(fields=["entity_scope"], name="uq_form_layout_scope"),
            CheckConstraint(
                condition=Q(entity_scope__regex=ENTITY_TYPE_PATTERN), name="ck_form_layout_scope"
            ),
            CheckConstraint(condition=trimmed_nonempty("label_fa"), name="ck_form_layout_label"),
            _row_version("form_layout"),
        ]
        indexes = _audit_indexes("flay")

    def __str__(self) -> str:
        return self.entity_scope


class FormLayoutRevision(ConfigRevision):
    layout = _fk("platform_core.FormLayout")
    fields = models.JSONField(default=list)

    class Meta:
        db_table = "platform_form_layout_revision"
        constraints = [
            *revision_constraints("form_layout_revision", "layout"),
            UniqueConstraint(
                fields=["layout"],
                condition=Q(status=ConfigRevisionStatus.PUBLISHED),
                name="uq_form_layout_revision_one_published",
            ),
            CheckConstraint(condition=_json_array("fields"), name="ck_form_layout_revision_fields_array"),
        ]
        indexes = revision_indexes("flayrev")

    def __str__(self) -> str:
        return f"{self.layout_id} r{self.revision_no} [{self.status}]"


class DynamicFieldValueSet(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entity_scope = models.CharField(max_length=64)
    entity_id = models.UUIDField()  # existence is checked by trigger (one table per scope)

    class Meta:
        db_table = "platform_dynamic_field_value_set"
        constraints = [
            UniqueConstraint(fields=["entity_scope", "entity_id"], name="uq_dynamic_field_value_set_entity"),
            _row_version("dynamic_field_value_set"),
        ]
        indexes = _audit_indexes("dfvset")

    def __str__(self) -> str:
        return f"{self.entity_scope}:{self.entity_id}"


class DynamicFieldValue(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    value_set = _fk("platform_core.DynamicFieldValueSet")
    field = _fk("platform_core.DynamicFieldDefinition")
    value = models.CharField(max_length=2000, null=True, blank=True)

    class Meta:
        db_table = "platform_dynamic_field_value"
        constraints = [
            UniqueConstraint(fields=["value_set", "field"], name="uq_dynamic_field_value_field"),
            _row_version("dynamic_field_value"),
        ]
        indexes = [models.Index(fields=["field"], name="ix_dfval_field"), *_audit_indexes("dfval")]

    def __str__(self) -> str:
        return f"{self.value_set_id} {self.field_id}"


class RetirementStatus(models.TextChoices):
    PENDING = "PENDING", "Waiting for the second person; the field stays in use"
    APPROVED = "APPROVED", "Approved: the field is retired"
    REJECTED = "REJECTED", "Rejected: the field stays in use"
    WITHDRAWN = "WITHDRAWN", "Taken back by the person who asked"


class DynamicFieldRetirement(AuditColumns):
    """``created_by`` asked for it. Who decides is neither he nor an author of the field (1104 trigger
    ``phase11_two_people``; DEC-135 PROVISIONAL). A decided row never changes."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    field = _fk("platform_core.DynamicFieldDefinition")
    status = models.CharField(
        max_length=9, choices=RetirementStatus.choices, db_default=RetirementStatus.PENDING
    )
    reason = models.CharField(max_length=500)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_reason = models.CharField(max_length=500, null=True, blank=True)

    class Meta:
        db_table = "platform_dynamic_field_retirement"
        constraints = [
            status_check("dynamic_field_retirement", "status", RetirementStatus.values),
            reason_check("dynamic_field_retirement"),
            CheckConstraint(condition=Q(created_by__isnull=False), name="ck_dynamic_field_retirement_asker"),
            pair_check(
                "dynamic_field_retirement", "decided_pair", "decided_by", "decided_at", "decision_reason"
            ),
            CheckConstraint(
                condition=Q(decision_reason__isnull=True)
                | (trimmed_nonempty("decision_reason") & Q(min_length("decision_reason", 3))),
                name="ck_dynamic_field_retirement_decision_reason",
            ),
            CheckConstraint(
                condition=(Q(status=RetirementStatus.PENDING) & Q(decided_at__isnull=True))
                | (~Q(status=RetirementStatus.PENDING) & Q(decided_at__isnull=False)),
                name="ck_dynamic_field_retirement_decided",
            ),
            CheckConstraint(
                condition=~Q(status=RetirementStatus.WITHDRAWN) | Q(decided_by=F("created_by")),
                name="ck_dynamic_field_retirement_withdrawn_by_asker",
            ),
            UniqueConstraint(
                fields=["field"],
                condition=Q(status=RetirementStatus.PENDING),
                name="uq_dynamic_field_retirement_one_pending",
            ),
            _row_version("dynamic_field_retirement"),
        ]
        indexes = [
            models.Index(fields=["field", "-created_at"], name="ix_dfret_field"),
            models.Index(fields=["decided_by"], name="ix_dfret_decided_by"),
            *_audit_indexes("dfret"),
        ]

    def __str__(self) -> str:
        return f"{self.field_id} [{self.status}]"
