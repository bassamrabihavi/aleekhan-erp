"""Form layouts and dynamic field values (PHASE_11 / 11.2, page 42; D8). Installed empty.

* ``FormLayout`` / ``FormLayoutRevision``  which fields a form shows, in which zone and order, and whether a
  field is mandatory. A layout can hide or narrow a field, never reveal one: access rights stay with the
  owning module (P11-INV-12). A mandatory field applies to records created from ``effective_from`` on; the
  database never re-validates an existing record (P11-INV-11).
* ``DynamicFieldValueSet``  one row per record; its ``row_version`` is the version of the whole set
  (contract ``DynamicFieldValueSet.row_version``) and its lock is the lock of the set.
* ``DynamicFieldValue``     canonical text of one published field; never deleted, NULL = cleared.

Only the scopes customer, product, style, order and serial can hold values or be published (D8); warehouse
and production forms (D9) need a later reviewed migration.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, Q, UniqueConstraint

from platform_core.engineering.models import _audit_indexes, _fk, _json_array, _row_version
from platform_core.product_identity.models import AuditColumns
from platform_core.rules.common import (
    ConfigRevision,
    ConfigRevisionStatus,
    revision_constraints,
    revision_indexes,
)
from platform_core.schema_common import ENTITY_TYPE_PATTERN, trimmed_nonempty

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
