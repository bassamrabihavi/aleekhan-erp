"""Event catalogue (PHASE_01 / 01.6): every outbox event type the platform may emit, with its payload schema.

Contract sources: handoff STATE_EVENT_AND_API_CONTRACT (event envelope, idempotent handlers, DLQ visible),
SOURCE_MAPPING_AND_IMPORT (provenance), ARCHITECTURE_OVERVIEW ("never write another module's tables" - modules
talk through these events). Human-readable copy: docs/integration/EVENT_CATALOGUE.md; golden:
``tests/golden/event_catalogue.golden.json`` (a changed catalogue is a reviewed change).

Rules enforced here:

* **Producer side** (:func:`check_emit`, called by ``UnitOfWork.emit``): the event type must be catalogued,
  the aggregate type must match, ``schema_version`` must be the catalogue's *current* version and the payload
  must match that version exactly (no unknown key, no missing required key, typed values). A violation raises
  :class:`~platform_core.engine.errors.EngineContractError` inside the transaction, so the business write is
  rolled back together with it (an undocumented event can never be published).
* **Consumer side** (:func:`admit`, called by ``RegistryPublisher``): a consumer accepts the current version
  *N* and the previous version *N-1* (upcast to *N* through the catalogue's upcaster) - backward compatible
  rolling deploys. Older versions or a payload that does not match its version are **permanent** failures
  (dead letter at once: retrying cannot help). A version newer than *N* is a **transient** failure (the event
  waits with backoff until the consumer is deployed in the newer version).
* **Sensitivity**: every PHASE_01 payload is S1 - identifiers, status codes and counts only. No names, no
  free text, no secrets, no personal data beyond surrogate ids (the sensitive-key filter of ``uow.emit`` still
  runs first).
* **Provenance** (phase rule "new data carries source provenance and commit/migration"): every outbox row
  records ``producer`` (owning module), ``build_commit`` (``settings.ALEEKHAN_BUILD_COMMIT``) and
  ``schema_migration`` (:data:`SCHEMA_MIGRATION_HEAD`, the newest platform_core migration this code expects;
  a test pins it to the migration graph's leaf).

Synthetic namespace: ALEEKHAN_ENV ``test`` / ``dev`` accept uncatalogued types under the reserved namespace
``platform.synthetic.`` (engine tests, the DB roles check, the backup drill seed; payload unchecked);
staging and prod never do (``settings.DEPLOYED``).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Final

from .errors import EngineContractError

SOURCE_SYSTEM: Final = "aleekhan-erp"
# Newest platform_core migration this code was written for (provenance of every outbox row). Pinned to the
# leaf of the migration graph by test_integration_events.py::test_schema_migration_head_is_the_graph_leaf.
SCHEMA_MIGRATION_HEAD: Final = "platform_core.0911_phase09_count_cancel"
SYNTHETIC_TEST_PREFIX: Final = "platform.synthetic."

_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_PATTERNS: Final[Mapping[str, re.Pattern[str]]] = MappingProxyType(
    {
        "uuid": _UUID_RE,
        # surrogate id of another resource (uuid or system key), never free text
        "ref": re.compile(r"^[A-Za-z0-9_.:-]{1,64}$"),
        # system key: parameter / field key, job type, source code, conflict kind, verb
        "key": re.compile(r"^[a-z][a-z0-9_]{0,99}$"),
        # dotted machine name: consumer, resource type
        "name": re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_-]*)*$"),
        # status / state / outcome code
        "code": re.compile(r"^[A-Z][A-Z0-9_]{0,39}$"),
        "sha256": re.compile(r"^[0-9a-f]{64}$"),
    }
)
KINDS: Final = frozenset({*_PATTERNS, "count", "bool"})
SENSITIVITY: Final = "S1"


@dataclass(frozen=True)
class F:
    """A payload field: ``kind`` in :data:`KINDS`; ``nullable`` allows null; ``required`` = key present."""

    kind: str
    required: bool = True
    nullable: bool = False

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unknown field kind {self.kind!r}")

    def as_json_schema(self) -> dict[str, Any]:
        if self.kind == "count":
            base: dict[str, Any] = {"type": "integer", "minimum": 0}
        elif self.kind == "bool":
            base = {"type": "boolean"}
        else:
            base = {"type": "string", "pattern": _PATTERNS[self.kind].pattern}
        if self.nullable:
            return {"oneOf": [base, {"type": "null"}]}
        return base


Upcaster = Callable[[Mapping[str, Any]], dict[str, Any]]


@dataclass(frozen=True)
class EventSpec:
    event_type: str
    producer: str
    aggregate_type: str
    description: str
    versions: Mapping[int, Mapping[str, F]]
    # upcasters[v] turns a version-v payload into a version v+1 payload (consumer accepts N and N-1)
    upcasters: Mapping[int, Upcaster] = field(default_factory=dict)
    sensitivity: str = SENSITIVITY

    def __post_init__(self) -> None:
        if not self.versions or min(self.versions) < 1:
            raise ValueError(f"{self.event_type}: versions start at 1")
        if sorted(self.versions) != list(range(1, max(self.versions) + 1)):
            raise ValueError(f"{self.event_type}: versions must be contiguous")
        for v in self.upcasters:
            if v + 1 not in self.versions:
                raise ValueError(f"{self.event_type}: upcaster {v}->{v + 1} without version {v + 1}")

    @property
    def current_version(self) -> int:
        return max(self.versions)

    @property
    def accepted_versions(self) -> frozenset[int]:
        n = self.current_version
        prev = n - 1
        return frozenset({n, prev} if prev in self.upcasters else {n})

    def as_dict(self) -> dict[str, Any]:
        return {
            "event_type": self.event_type,
            "producer": self.producer,
            "aggregate_type": self.aggregate_type,
            "description": self.description,
            "sensitivity": self.sensitivity,
            "current_version": self.current_version,
            "accepted_versions": sorted(self.accepted_versions),
            "versions": {str(v): json_schema(fields) for v, fields in sorted(self.versions.items())},
        }


def json_schema(fields: Mapping[str, F]) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": sorted(k for k, f in fields.items() if f.required),
        "properties": {k: f.as_json_schema() for k, f in sorted(fields.items())},
    }


def payload_errors(fields: Mapping[str, F], payload: Mapping[str, Any]) -> list[str]:
    """``["<field>:<CODE>", ...]`` - codes only (``UNKNOWN_FIELD``, ``MISSING``, ``TYPE``); never values."""
    errors = [f"{k}:UNKNOWN_FIELD" for k in sorted(set(payload) - set(fields))]
    for name, spec in sorted(fields.items()):
        if name not in payload:
            if spec.required:
                errors.append(f"{name}:MISSING")
            continue
        value = payload[name]
        if value is None:
            if not spec.nullable:
                errors.append(f"{name}:TYPE")
            continue
        if spec.kind == "count":
            ok = isinstance(value, int) and not isinstance(value, bool) and value >= 0
        elif spec.kind == "bool":
            ok = isinstance(value, bool)
        else:
            ok = isinstance(value, str) and bool(_PATTERNS[spec.kind].fullmatch(value))
        if not ok:
            errors.append(f"{name}:TYPE")
    return errors


# ------------------------------------------------------------------------------------------------ catalogue
U, REF, KEY, NAME, CODE, SHA, N = (
    F("uuid"),
    F("ref"),
    F("key"),
    F("name"),
    F("code"),
    F("sha256"),
    F("count"),
)
_ID_STATUS = {"id": U, "status": CODE}
_ID = {"id": U}

ID: Final = "platform_core.identity"
ORG: Final = "platform_core.org"
WF: Final = "platform_core.workflow"
DOC: Final = "platform_core.documents"
CFG: Final = "platform_core.params"
OPS: Final = "platform_core.jobs"
INT: Final = "platform_core.integration"
PID: Final = "platform_core.product_identity"
COM: Final = "platform_core.commercial"
ENG: Final = "platform_core.engineering"
SUP: Final = "platform_core.supply"
TRM: Final = "platform_core.toolroom"
MAT: Final = "platform_core.material"
_NU = F("uuid", nullable=True)


def _spec(
    event_type: str, producer: str, aggregate_type: str, description: str, fields: Mapping[str, F]
) -> EventSpec:
    return EventSpec(event_type, producer, aggregate_type, description, {1: MappingProxyType(dict(fields))})


_SPECS: tuple[EventSpec, ...] = (
    # identity: users (the payload never carries username / display name - ids and status only)
    _spec("platform.identity.user.created", ID, "platform.user", "user created in-app (DEC-003)", _ID_STATUS),
    _spec("platform.identity.user.updated", ID, "platform.user", "user profile fields changed", _ID_STATUS),
    _spec("platform.identity.user.password_reset", ID, "platform.user", "admin password reset", _ID_STATUS),
    _spec(
        "platform.identity.user.status_changed", ID, "platform.user", "lock/unlock/disable/enable", _ID_STATUS
    ),
    _spec(
        "platform.identity.user.mfa_reset",
        ID,
        "platform.user",
        "admin MFA reset (factors revoked, sessions ended)",
        {"id": U, "revoked_factors": N},
    ),
    _spec("platform.identity.owner.bootstrapped", ID, "platform.user", "console owner bootstrap", _ID_STATUS),
    _spec("platform.identity.owner.recovered", ID, "platform.user", "console owner recovery", _ID_STATUS),
    # identity: MFA factors
    _spec(
        "platform.identity.mfa.enrolment_started",
        ID,
        "platform.mfa_factor",
        "TOTP enrolment started",
        {"id": U, "user_id": U, "status": CODE},
    ),
    _spec(
        "platform.identity.mfa.enrolled",
        ID,
        "platform.mfa_factor",
        "TOTP factor confirmed",
        {"id": U, "user_id": U, "status": CODE},
    ),
    _spec("platform.identity.mfa.enrolment_failed", ID, "platform.mfa_factor", "wrong enrolment code", _ID),
    _spec(
        "platform.identity.mfa.revoked",
        ID,
        "platform.mfa_factor",
        "factor revoked",
        {"id": U, "user_id": U, "status": CODE},
    ),
    # identity: sessions
    *(
        _spec(
            f"platform.identity.session.{verb}",
            ID,
            "platform.session",
            f"session {verb.replace('_', ' ')}",
            {"id": U, "user_id": U, "state": CODE},
        )
        for verb in ("created", "activated", "expired", "logged_out", "revoked")
    ),
    _spec(
        "platform.identity.session.stepped_up",
        ID,
        "platform.session",
        "MFA step-up recorded on the session",
        {"id": U, "user_id": U},
    ),
    # identity: roles and assignments
    _spec(
        "platform.identity.role.changed",
        ID,
        "platform.role",
        "role created/changed/activated/retired",
        _ID_STATUS,
    ),
    _spec(
        "platform.identity.assignment.changed",
        ID,
        "platform.role_assignment",
        "role assignment granted/approved/revoked",
        _ID_STATUS,
    ),
    # org tree (DEC-043 / DEC-048)
    _spec("platform.org.unit.created", ORG, "platform.org_unit", "org unit created", _ID),
    _spec("platform.org.unit.updated", ORG, "platform.org_unit", "org unit renamed / changed", _ID),
    _spec("platform.org.unit.moved", ORG, "platform.org_unit", "org unit moved in the tree", _ID),
    _spec("platform.org.unit.deactivated", ORG, "platform.org_unit", "org unit deactivated", _ID),
    _spec("platform.org.position.created", ORG, "platform.position", "position created", _ID),
    _spec("platform.org.position.updated", ORG, "platform.position", "position changed", _ID),
    _spec(
        "platform.org.position_assignment.created",
        ORG,
        "platform.position_assignment",
        "person assigned to a position",
        _ID,
    ),
    _spec(
        "platform.org.position_assignment.ended",
        ORG,
        "platform.position_assignment",
        "position assignment ended",
        _ID,
    ),
    # workflow
    *(
        _spec(
            f"platform.workflow.approval.{verb}",
            WF,
            "platform.approval_request",
            f"approval request {verb} (DEC-032)",
            {"id": U, "status": CODE, "resource_type": NAME, "resource_id": REF},
        )
        for verb in ("raised", "approved", "rejected", "withdrawn", "superseded", "expired")
    ),
    _spec(
        "platform.workflow.instance.changed",
        WF,
        "platform.workflow_instance",
        "workflow instance started/advanced/finished",
        _ID_STATUS,
    ),
    _spec(
        "platform.workflow.task.changed",
        WF,
        "platform.work_task",
        "work task state changed (verb = transition)",
        {"id": U, "status": CODE, "verb": KEY},
    ),
    # documents (SEC-03)
    _spec("platform.document.created", DOC, "platform.document", "document registered", _ID),
    _spec("platform.document.updated", DOC, "platform.document", "document metadata changed", _ID),
    _spec(
        "platform.document.revision.changed",
        DOC,
        "platform.document_revision",
        "revision uploaded/scanned/submitted/approved/rejected/superseded",
        {"id": U, "document_id": U, "status": CODE, "scan_status": CODE},
    ),
    _spec(
        "platform.document.object.purged",
        DOC,
        "platform.stored_object",
        "bytes of a rejected upload purged (DEC-053); hash kept",
        {"sha256": SHA},
    ),
    # parameters / dynamic fields
    _spec(
        "platform.config.parameter.defined",
        CFG,
        "platform.parameter_definition",
        "parameter definition created",
        {"key": KEY},
    ),
    *(
        _spec(
            f"platform.config.parameter.{verb}",
            CFG,
            "platform.parameter_value",
            f"parameter value {verb}",
            {"id": U, "parameter_key": KEY, "status": CODE},
        )
        for verb in ("proposed", "published", "rejected")
    ),
    _spec(
        "platform.config.field.changed",
        CFG,
        "platform.dynamic_field",
        "dynamic field definition created/changed",
        {"key": KEY, "status": CODE},
    ),
    # jobs
    _spec(
        "platform.ops.job.changed",
        OPS,
        "platform.job_run",
        "job run queued/started/cancel requested/finished",
        {"id": U, "job_type": KEY, "state": CODE},
    ),
    # integration (PHASE_00 / 00.6 framework events)
    _spec(
        "platform.integration.batch_received",
        INT,
        "platform.import_batch",
        "file received (hash only, no content)",
        {"batch_id": U, "source_code": KEY, "sha256": SHA, "byte_size": N},
    ),
    _spec(
        "platform.integration.batch_staged",
        INT,
        "platform.import_batch",
        "rows staged",
        {"batch_id": U, "source_code": KEY, "row_count": N},
    ),
    _spec(
        "platform.integration.batch_validated",
        INT,
        "platform.import_batch",
        "rows validated",
        {"batch_id": U, "source_code": KEY, "row_count": N, "error_row_count": N},
    ),
    _spec(
        "platform.integration.batch_rejected",
        INT,
        "platform.import_batch",
        "batch rejected",
        {"batch_id": U, "source_code": KEY},
    ),
    # PHASE_02 / 02.6: apply of a source with a registered apply policy (imports.SOURCE_APPLY_POLICIES)
    _spec(
        "platform.integration.batch_applied",
        INT,
        "platform.import_batch",
        "batch applied by its owning module's use case in one transaction (counts only)",
        {"batch_id": U, "source_code": KEY, "applied_count": N, "conflict_count": N},
    ),
    _spec(
        "platform.integration.batch_apply_failed",
        INT,
        "platform.import_batch",
        "apply gave up (rolled back, batch stays VALIDATED with its staging rows); error code only",
        {"batch_id": U, "source_code": KEY, "attempts": N, "error_code": CODE},
    ),
    _spec(
        "platform.integration.conflict_raised",
        INT,
        "platform.conflict_item",
        "conflict queue item opened",
        {"conflict_id": U, "source_code": KEY, "kind": KEY, "batch_id": F("uuid", nullable=True)},
    ),
    _spec(
        "platform.integration.conflict_resolved",
        INT,
        "platform.conflict_item",
        "conflict queue item resolved / dismissed",
        {"conflict_id": U, "source_code": KEY, "status": CODE},
    ),
    _spec(
        "platform.integration.compensation_recorded",
        INT,
        "platform.compensation_record",
        "compensation recorded for a dead-lettered event",
        {"compensation_id": U, "event_id": U, "consumer": NAME, "outcome": CODE},
    ),
    # PHASE_02 / 02.2 Identity: serial allocation primitive (DEC-006; handoff catalogue name
    # "SerialAllocated").
    # Identifiers and versions only: no serial number, customer or code in the payload (consumers read the
    # API).
    _spec(
        "identity.serial.allocated",
        PID,
        "identity.serial",
        "serial allocated at order confirm with its snapshot v1 (gapless counter, DEC-006)",
        {"id": U, "status": CODE, "snapshot_version": N},
    ),
    # PHASE_02 / 02.3 domain engine. Identifiers, status codes, versions and counts only: no customer,
    # brand, product or representative name, no code value, no serial number (consumers read the API).
    *(
        _spec(
            f"identity.customer.{v}",
            PID,
            "identity.customer",
            f"customer {v} (in-app master data)",
            _ID_STATUS,
        )
        for v in ("created", "updated")
    ),
    *(
        _spec(
            f"identity.customer_brand.{v}",
            PID,
            "identity.customer_brand",
            f"brand of a customer {v} (DEC-058 B-A)",
            {"id": U, "customer_id": U, "status": CODE},
        )
        for v in ("created", "updated")
    ),
    _spec(
        "identity.product.created",
        PID,
        "identity.product",
        "product created; number = max of type + 1, or buckle + width for belts (DEC-005)",
        {"id": U, "product_type_id": U, "status": CODE},
    ),
    _spec(
        "identity.product.status_changed", PID, "identity.product", "product DRAFT/ACTIVE/RETIRED", _ID_STATUS
    ),
    _spec(
        "identity.style.created",
        PID,
        "identity.style",
        "style created; number = count of the product and category + 1 (DEC-005)",
        {"id": U, "product_id": U, "category_id": U, "status": CODE},
    ),
    _spec("identity.style.status_changed", PID, "identity.style", "style DRAFT/ACTIVE/RETIRED", _ID_STATUS),
    *(
        _spec(
            f"identity.style_revision.{v}",
            PID,
            "identity.style_revision",
            f"style revision {v.replace('_', ' ')}",
            {"id": U, "style_id": U, "revision_no": N, "status": CODE},
        )
        for v in ("created", "activated", "status_changed")
    ),
    *(
        _spec(
            f"identity.code_rule.{v}",
            PID,
            "identity.code_rule_revision",
            f"code rule revision {v.replace('_', ' ')} (DEC-005)",
            {"id": U, "revision_no": N, "status": CODE},
        )
        for v in (
            "created",
            "golden_cases_added",
            "submitted",
            "approved",
            "rejected",
            "activated",
            "retired",
        )
    ),
    _spec(
        "identity.product_code.reserved",
        PID,
        "identity.product_code",
        "14-digit code issued RESERVED / ERP_PENDING under the ACTIVE rule (DEC-005 B1)",
        {"id": U, "style_id": U, "rule_revision_id": U, "status": CODE, "erp_status": CODE},
    ),
    _spec(
        "identity.product_code.erp_matched",
        PID,
        "identity.product_code",
        "reserved code seen in the Rahkaran import -> ACTIVE / ERP_MATCHED (DEC-005 B1)",
        {"id": U, "status": CODE, "erp_status": CODE, "batch_id": U},
    ),
    # PHASE_02 / 02.6 Planning catalogue import (DEC-005 / DEC-058): identifiers and counts only, never a
    # type / category name or a code value
    _spec(
        "identity.product_class.imported",
        PID,
        "identity.product_class",
        "product type or category imported from the Planning Sorce sheet (IMP provenance)",
        {"id": U, "level_key": KEY, "status": CODE, "batch_id": U},
    ),
    _spec(
        "identity.product_code.legacy_registered",
        PID,
        "identity.legacy_code_import",
        "legacy 14-digit codes registered RESERVED / ERP_PENDING from the Planning workbook (LEG, B1)",
        {"batch_id": U, "registered": N, "linked": N, "unchanged": N},
    ),
    _spec(
        "identity.serial.cancelled",
        PID,
        "identity.serial",
        "serial cancelled with its line; the number is never re-used (DEC-059)",
        _ID_STATUS,
    ),
    _spec(
        "identity.serial.in_production",
        PID,
        "identity.serial",
        "production began on the serial (07.4, first start)",
        _ID_STATUS,
    ),
    _spec(
        "identity.serial.delivery_status_changed",
        PID,
        "identity.serial",
        "goods left, or are owed again: PARTIALLY_DELIVERED, DELIVERED, CLOSED; one event per step (09.6)",
        _ID_STATUS,
    ),
    _spec(
        "identity.serial.snapshot_added",
        PID,
        "identity.serial",
        "next serial snapshot written by an applied change request (DEC-059)",
        {"id": U, "snapshot_version": N, "order_version": N},
    ),
    *(
        _spec(
            f"commercial.order.{v}",
            COM,
            "commercial.customer_order",
            f"customer order {v.replace('_', ' ')}",
            {"id": U, "status": CODE, "version": N},
        )
        for v in ("drafted", "draft_changed", "validated", "reopened", "released", "cancelled")
    ),
    _spec(
        "commercial.order.confirmed",
        COM,
        "commercial.customer_order",
        "order confirmed; every line got its serial in the same transaction (DEC-006 L-A, DEC-057)",
        {"id": U, "status": CODE, "version": N, "line_count": N},
    ),
    _spec(
        "commercial.order.delivery_status_changed",
        COM,
        "commercial.customer_order",
        "the serials of the order make it PARTIAL_FULFILLED or FULFILLED; no new order version (09.6)",
        {"id": U, "status": CODE, "version": N},
    ),
    _spec(
        "commercial.order.changed",
        COM,
        "commercial.customer_order",
        "approved change request applied: new order version (DEC-059)",
        {"id": U, "status": CODE, "version": N, "change_request_id": U, "kind": CODE},
    ),
    *(
        _spec(
            f"commercial.change_request.{v}",
            COM,
            "commercial.change_request",
            f"order change request {v.replace('_', ' ')} (DEC-059)",
            {"id": U, "order_id": U, "kind": CODE, "status": CODE},
        )
        for v in (
            "created",
            "submitted",
            "withdrawn",
            "decided",
            "planning_approved",
            "planning_rejected",
            "applied",
            "expired",  # DEC-059 amendment 2026-11-17 (REV-0290)
        )
    ),
    # PHASE_02 / 02.4: external references (DEC-058; raw value never in the payload)
    *(
        _spec(
            f"identity.external_ref.{v}",
            PID,
            "identity.external_ref",
            f"external reference {v} (DEC-058; the value is not in the payload)",
            {"id": U, "target_type": KEY, "system": CODE},
        )
        for v in ("created", "ended")
    ),
)


# PHASE_03 / 03.3 domain engine (engineering, supply, toolroom; ids / codes / counts only - never geometry,
# names or free text). Die codes, cliche codes and technical numbers are ``ref`` (digits / letters / dashes).
_TOOL_KINDS = (("die", "die"), ("cliche", "cliche"), ("jig", "jig"), ("skiving_plan", "skiving"))
_FAB = {"id": U, "request_no": REF, "tool_kind": CODE, "tool_id": U, "status": CODE}
_PHASE03: tuple[EventSpec, ...] = (
    *(
        _spec(
            f"engineering.dxf_artifact.{v}",
            ENG,
            "engineering.dxf_artifact",
            f"DXF artifact {v.replace('_', ' ')} (DEC-029; identity = SHA-256)",
            {"id": U, "status": CODE, "purpose": CODE},
        )
        for v in ("registered", "alias_added", "approved", "superseded", "rejected")
    ),
    *(
        _spec(
            f"engineering.extraction_run.{v}",
            ENG,
            "engineering.extraction_run",
            f"read-only DXF extraction run {v} (ENG-01)",
            {"id": U, "dxf_artifact_id": U, "state": CODE},
        )
        for v in ("queued", "started", "failed")
    ),
    _spec(
        "engineering.extraction_run.requeued",
        ENG,
        "engineering.extraction_run",
        "FAILED DXF extraction run re-queued as a new attempt by engineering_approver (DEC-073 PROVISIONAL)",
        {"id": U, "dxf_artifact_id": U, "state": CODE, "attempt_no": N, "retry_of_id": U},
    ),
    _spec(
        "engineering.die_candidate.extracted",
        ENG,
        "engineering.extraction_run",
        "extraction run SUCCEEDED: candidates published in one transaction (ENG-01, T12); never a code",
        {
            "id": U,
            "dxf_artifact_id": U,
            "state": CODE,
            "entity_count": N,
            "candidate_count": N,
            "warning_count": N,
        },
    ),
    _spec(
        "engineering.die_candidate.status_changed",
        ENG,
        "engineering.die_candidate",
        "die candidate triaged / registered / mirrored from its die (STATE_TRANSITIONS 6.2)",
        {"id": U, "status": CODE, "die_id": _NU},
    ),
    *(
        _spec(
            f"engineering.{res}.{v}",
            ENG,
            f"engineering.{res}",
            f"{res.replace('_', ' ')} {v.replace('_', ' ')}",
            _ID_STATUS,
        )
        for res, _k in _TOOL_KINDS
        for v in ("created", "status_changed")
    ),
    *(
        _spec(
            f"engineering.{k}_revision.{v}",
            ENG,
            f"engineering.{k}_revision",
            f"{k} revision {v} (ENG-03: an approved revision is never changed)",
            {"id": U, "tool_id": U, "revision_no": N, "status": CODE},
        )
        for _r, k in _TOOL_KINDS
        for v in ("created", "submitted", "approved", "rejected", "superseded")
    ),
    *(
        _spec(
            f"engineering.die_compatibility.{v}",
            ENG,
            "engineering.die_compatibility",
            f"die-product compatibility {v}",
            {"id": U, "die_id": U, "product_id": U, "status": CODE},
        )
        for v in ("proposed", "approved", "rejected", "withdrawn")
    ),
    *(
        _spec(
            f"engineering.die_code_rule.{v}",
            ENG,
            "engineering.die_code_rule",
            f"die-code rule revision {v.replace('_', ' ')} (DEC-008)",
            {"id": U, "revision_no": N, "status": CODE},
        )
        for v in ("created", "golden_recorded", "activated", "retired")
    ),
    *(
        _spec(
            f"engineering.die_code.{v}",
            ENG,
            "engineering.die_code",
            f"die code {v} (DEC-008; only by engineering.die_code.issue)",
            {"id": U, "code": REF, "die_id": _NU, "status": CODE},
        )
        for v in ("reserved", "confirmed", "cancelled", "reissued")
    ),
    *(
        _spec(
            f"engineering.die_tracker_link.{v}",
            ENG,
            "engineering.die_tracker_link",
            f"legacy tracker row -> die link {v} (DEC-007 C)",
            {"id": U, "tracker_entry_id": U, "die_id": U, "status": CODE},
        )
        for v in ("suggested", "confirmed", "rejected", "revoked")
    ),
    *(
        _spec(
            f"engineering.cliche_conflict.{v}",
            ENG,
            "engineering.cliche_conflict",
            f"cliche code conflict {v} (ENG-04, DEC-009)",
            {"id": U, "cliche_code": REF, "status": CODE},
        )
        for v in ("raised", "resolved")
    ),
    *(
        _spec(
            f"commercial.cliche_artwork.{v}",
            COM,
            "commercial.cliche_artwork",
            f"customer artwork {v} by Commercial (C-88)",
            {"id": U, "cliche_revision_id": U, "decision": CODE},
        )
        for v in ("approved", "rejected")
    ),
    *(
        _spec(
            f"engineering.change.{v}",
            ENG,
            "engineering.change",
            f"engineering change request {v} (STATE_TRANSITIONS 6.6)",
            {"id": U, "change_no": REF, "target_kind": CODE, "status": CODE},
        )
        for v in ("created", "submitted", "withdrawn", "approved", "rejected", "implemented")
    ),
    *(
        _spec(
            f"engineering.package.{v}",
            ENG,
            "engineering.package",
            f"technical package {v.replace('_', ' ')} (release locked until PHASE_04, DEC-063)",
            {"id": U, "package_no": REF, "status": CODE},
        )
        for v in ("created", "item_added", "item_removed", "submitted", "approved", "rejected")
    ),
    *(
        _spec(
            f"engineering.tool_fabrication.{v}",
            prod,
            "engineering.tool_fabrication",
            f"tool fabrication request {v.replace('_', ' ')} (C-90, six stages)",
            _FAB,
        )
        for v, prod in (
            ("created", ENG),
            ("approved", ENG),
            ("cancelled", ENG),
            ("accepted", SUP),
            ("in_fabrication", SUP),
            ("ready_announced", SUP),
            ("received", TRM),
            ("ready_for_use", ENG),
        )
    ),
    _spec(
        "engineering.tool.fit_confirmed",
        ENG,
        "toolroom.instance",
        "engineering confirmed the fit of a received copy (stage 6)",
        {"id": U, "tool_kind": CODE, "tool_id": U},
    ),
    _spec(
        "supply.tool_fabrication.follow_up_added",
        SUP,
        "supply.follow_up",
        "supply follow-up note on a fabrication request (text not in the payload)",
        {"id": U, "fabrication_request_id": U, "kind": CODE},
    ),
    _spec(
        "supply.tool_fabrication.promise_recorded",
        SUP,
        "supply.promise",
        "dated supplier promise (contiguous seq, SUP-02)",
        {"id": U, "fabrication_request_id": U, "seq": N},
    ),
    _spec(
        "toolroom.receipt.posted",
        TRM,
        "toolroom.receipt",
        "physical receipt of tool copies by the toolroom (DEC-064, ENG-05)",
        {
            "id": U,
            "fabrication_request_id": U,
            "tool_kind": CODE,
            "tool_id": U,
            "received_quantity": N,
            "quarantined_quantity": N,
        },
    ),
    _spec(
        "toolroom.instance.moved",
        TRM,
        "toolroom.instance",
        "tool copy movement: move / issue / return / inspection (contiguous seq, ENG-05)",
        {"id": U, "tool_kind": CODE, "tool_id": U, "movement_kind": CODE, "seq": N, "condition": CODE},
    ),
)


class Catalogue:
    """Immutable event catalogue (tests build their own with synthetic specs; production uses
    :data:`CATALOGUE`)."""

    def __init__(self, specs: tuple[EventSpec, ...]) -> None:
        by_type: dict[str, EventSpec] = {}
        for s in specs:
            if s.event_type in by_type:
                raise ValueError(f"duplicate event type {s.event_type}")
            by_type[s.event_type] = s
        self._specs: Mapping[str, EventSpec] = MappingProxyType(by_type)

    def get(self, event_type: str) -> EventSpec | None:
        return self._specs.get(event_type)

    def __contains__(self, event_type: object) -> bool:
        return event_type in self._specs

    @property
    def event_types(self) -> list[str]:
        return sorted(self._specs)

    def as_dict(self) -> dict[str, Any]:
        return {t: self._specs[t].as_dict() for t in self.event_types}


# PHASE_04 / 04.3 domain engine (material master, BOM, OPC, time study / standards, release, production
# sheet; ids / codes / counts / hashes only - never names, quantities, times or free text). Technical numbers
# (BM- / OP- / TS- / ST- / PS-) are ``ref``.
_BOM = {"id": U, "bom_no": REF, "revision_no": N, "status": CODE}
_OPC = {"id": U, "opc_no": REF, "revision_no": N, "status": CODE}
_STD = {"id": U, "standard_no": REF, "opc_operation_id": U, "revision_no": N, "status": CODE}
_OBS = {"id": U, "time_study_id": U, "kind": CODE, "exclusion": CODE}
_PHASE04: tuple[EventSpec, ...] = (
    *(
        _spec(
            f"material.uom_conversion.{v}",
            MAT,
            "material.uom_conversion",
            f"unit conversion factor {v} (in-group or material-specific, never automatic; INV-04-08)",
            {"id": U, "status": CODE, "material_id": _NU},
        )
        for v in ("proposed", "approved", "rejected", "retired")
    ),
    *(
        _spec(
            f"material.alias.{v}",
            MAT,
            "material.alias",
            f"material alias {v} (steward-approved synonym, DEC-076 (a); C-127)",
            {"id": U, "material_id": U, "status": CODE},
        )
        for v in ("proposed", "approved", "rejected")
    ),
    _spec(
        "material.item.status_changed",
        MAT,
        "material.item",
        "material master item lifecycle step (IMPORTED_UNVERIFIED / ACTIVE / DISPUTED / RETIRED)",
        _ID_STATUS,
    ),
    *(
        _spec(
            f"engineering.bom_revision.{v}",
            ENG,
            "engineering.bom_revision",
            f"BOM revision {v.replace('_', ' ')} (DEC-078 (a); maker != approver)",
            _BOM,
        )
        for v in ("created", "submitted", "approved", "rejected", "superseded")
    ),
    _spec(
        "engineering.bom_revision.content_changed",
        ENG,
        "engineering.bom_revision",
        "draft BOM revision node / line added, changed or removed (change = NODE_* / LINE_*)",
        {**_BOM, "change": CODE, "ref_id": U},
    ),
    _spec(
        "engineering.resource_class.created",
        ENG,
        "engineering.resource_class",
        "OPC resource class created (machine / workstation / skill / tool class)",
        {"id": U, "kind": CODE, "status": CODE},
    ),
    *(
        _spec(
            f"engineering.opc_revision.{v}",
            ENG,
            "engineering.opc_revision",
            f"OPC (operation process chart) revision {v} (DEC-010 (a); acyclic, maker != approver)",
            _OPC,
        )
        for v in ("created", "submitted", "approved", "rejected", "superseded")
    ),
    _spec(
        "engineering.opc_revision.content_changed",
        ENG,
        "engineering.opc_revision",
        "draft OPC operation / dependency / resource requirement added or removed",
        {**_OPC, "change": CODE, "ref_id": U},
    ),
    *(
        _spec(
            f"engineering.time_study.{v}",
            ENG,
            "engineering.time_study",
            f"time study {v} (DEC-011 (a); no operator identity, DEC-080)",
            {"id": U, "study_no": REF, "status": CODE},
        )
        for v in ("created", "started", "closed", "cancelled")
    ),
    *(
        _spec(
            f"engineering.time_observation.{v}",
            ENG,
            "engineering.time_observation",
            f"raw time observation {v.replace('_', ' ')} (append-only; INV-04-10)",
            _OBS,
        )
        for v in ("recorded", "anomaly_flagged", "exclusion_requested", "exclusion_decided")
    ),
    _spec(
        "engineering.time_observation.corrected",
        ENG,
        "engineering.time_observation",
        "correction appended to a raw observation (the original row is never changed; INV-04-11)",
        {"id": U, "time_study_id": U, "sequence_no": N},
    ),
    *(
        _spec(
            f"engineering.time_policy.{v}",
            ENG,
            "engineering.time_policy",
            f"time policy (method sheet) revision {v} (approval needs DEC-011 implemented)",
            {"id": U, "revision_no": N, "status": CODE},
        )
        for v in ("created", "submitted", "approved", "rejected")
    ),
    *(
        _spec(
            f"engineering.time_standard.{v}",
            ENG,
            "engineering.time_standard",
            f"standard time revision {v.replace('_', ' ')} (draft -> approve -> publish, SoD; TIME-01)",
            _STD,
        )
        for v in (
            "drafted",
            "submitted",
            "approved",
            "rejected",
            "published",
            "superseded",
            "revalidation_flagged",
        )
    ),
    _spec(
        "engineering.package.released",
        ENG,
        "engineering.package",
        "technical package RELEASED under the N-2 rule set (DEC-075 (a); Gate a)",
        {"id": U, "package_no": REF, "status": CODE, "bom_revision_id": U, "opc_revision_id": U},
    ),
    _spec(
        "engineering.package.superseded",
        ENG,
        "engineering.package",
        "RELEASED technical package superseded by a newer release of its style revision",
        {"id": U, "package_no": REF, "status": CODE},
    ),
    _spec(
        "engineering.production_sheet.issued",
        ENG,
        "engineering.production_sheet",
        "production sheet + cut list issued as an immutable hashed snapshot (DEC-079 (a))",
        {"id": U, "sheet_no": REF, "serial_id": U, "sheet_revision": N, "content_sha256": SHA},
    ),
    _spec(
        "engineering.production_sheet.superseded",
        ENG,
        "engineering.production_sheet",
        "issued production sheet superseded by a newer issue of the same serial",
        {"id": U, "sheet_no": REF, "status": CODE},
    ),
    # PHASE_04 / 04.4: reference data and DRAFT edits behind the routed operations (phase04_reference.py)
    *(
        _spec(
            f"engineering.material_role.{v}",
            ENG,
            "engineering.material_role",
            f"BOM material role {v} (reference list, DEC-031 (a))",
            {"code": CODE, "status": CODE},
        )
        for v in ("created", "changed")
    ),
    *(
        _spec(
            f"engineering.bom_attribute.{v}",
            ENG,
            "engineering.bom_attribute",
            f"colour / finish / print list value {v} (DEC-031 (a) controlled lists)",
            {"id": U, "kind": CODE, "status": CODE},
        )
        for v in ("created", "changed")
    ),
    _spec(
        "engineering.resource_class.changed",
        ENG,
        "engineering.resource_class",
        "OPC resource class label / status changed",
        {"id": U, "kind": CODE, "status": CODE},
    ),
    *(
        _spec(
            f"engineering.operation_template.{v}",
            ENG,
            "engineering.operation_template",
            f"reference-route operation template revision {v} (never approved generically, DEC-010 (a))",
            {"id": U, "revision_no": N, "status": CODE},
        )
        for v in ("created", "changed")
    ),
    *(
        _spec(
            f"engineering.waste_rule.{v}",
            ENG,
            "engineering.waste_rule",
            f"waste-rule revision {v} (approval closed under DEC-031 (a))",
            {"id": U, "revision_no": N, "status": CODE},
        )
        for v in ("created", "submitted")
    ),
    _spec(
        "engineering.bom_import.staged",
        ENG,
        "engineering.bom_import",
        "legacy BOM workbook staged (file + hash only; nothing read before the DEC-031 column map)",
        {"id": U, "state": CODE, "source_sha256": SHA},
    ),
    # PHASE_04 / 04.6 (DEC-031 (a)): the dry run of a legacy BOM workbook and engineering's map decision
    _spec(
        "engineering.bom_import.validated",
        ENG,
        "engineering.bom_import",
        "legacy BOM workbook read on a dry run: rows staged, column map PROPOSED (no apply, DEC-031 (a))",
        {"id": U, "state": CODE, "column_map_id": U},
    ),
    _spec(
        "engineering.bom_import.failed",
        ENG,
        "engineering.bom_import",
        "legacy BOM workbook dry run failed permanently (stable code; nothing staged into a BOM)",
        {"id": U, "state": CODE, "failure_code": CODE},
    ),
    *(
        _spec(
            f"engineering.bom_column_map.{v}",
            ENG,
            "engineering.bom_column_map",
            f"proposed legacy BOM column map {v} by engineering (apply stays closed, DEC-031 (a))",
            {"id": U, "bom_import_id": U, "status": CODE},
        )
        for v in ("confirmed", "rejected")
    ),
    _spec(
        "engineering.time_study.changed",
        ENG,
        "engineering.time_study",
        "time study purpose / method / observer list changed (no operator identity, DEC-080)",
        {"id": U, "study_no": REF, "status": CODE},
    ),
)


# PHASE_05 / 05.3 domain engine (programs, forecast consumption, calendars, scenarios, solver runs, schedule
# versions, commitments, transfers, estimates, FastTrack; REV-0524). Ids / codes / counts / hashes only -
# never a person's label, a customer, a quantity, a time value or free text (S1).
PLN: Final = "platform_core.planning"
RES: Final = "platform_core.resources"
WRK: Final = "platform_core.workforce"
MNT: Final = "platform_core.maintenance"
_NC = F("code", nullable=True)
_PV = {"id": U, "program_id": U, "version_no": N, "status": CODE}
_CREV = {"id": U, "calendar_id": U, "revision_no": N, "status": CODE}
_SCN = {"id": U, "kind": CODE, "status": CODE}
_RUN = {"id": U, "scenario_id": U, "kind": CODE, "state": CODE, "solver_status": _NC, "approval_status": CODE}
_TRF = {"id": U, "scenario_id": U, "from_line_id": U, "to_line_id": U, "status": CODE}
_FTR = {"id": U, "serial_id": U, "status": CODE}
_PHASE05: tuple[EventSpec, ...] = (
    _spec(
        "planning.program.created",
        PLN,
        "planning.program",
        "planning program (season / month / week / campaign) created with explicit dates (DEC-090 (a))",
        {"id": U, "kind": CODE},
    ),
    *(
        _spec(
            f"planning.program_version.{v}",
            PLN,
            "planning.program_version",
            f"program version {v} (DEC-090 (a); approver != maker)",
            _PV,
        )
        for v in ("created", "submitted", "approved", "rejected", "superseded")
    ),
    _spec(
        "planning.program_version.forecast_changed",
        PLN,
        "planning.program_version",
        "draft program version forecast line added / changed / removed (change = LINE_*)",
        {**_PV, "change": CODE, "ref_id": U},
    ),
    _spec(
        "planning.program_version.consumption_applied",
        PLN,
        "planning.program_version",
        "forecast consumption applied from a preview with the same hash (DEC-089 (a), INV-05-01)",
        {**_PV, "consumed_lines": N, "preview_sha256": SHA, "rule_version": REF},
    ),
    _spec(
        "resource.calendar.created",
        RES,
        "resource.calendar",
        "working calendar created (no content seeded, DEC-013 (a))",
        {"id": U, "scope_kind": CODE},
    ),
    *(
        _spec(
            f"resource.calendar_revision.{v}",
            RES,
            "resource.calendar_revision",
            f"calendar revision {v} (DEC-013 / DEC-034 (a); approver != maker)",
            _CREV,
        )
        for v in ("created", "submitted", "approved", "rejected", "superseded")
    ),
    _spec(
        "resource.calendar_revision.content_changed",
        RES,
        "resource.calendar_revision",
        "draft calendar content changed (change = SHIFT_* / BREAK_* / WEEK_DAY_* / ROTATION_* / EXCEPTION_*)",
        {**_CREV, "change": CODE, "ref_id": U},
    ),
    *(
        _spec(
            f"planning.capacity_scenario.{v}",
            PLN,
            "planning.capacity_scenario",
            f"capacity scenario {v.replace('_', ' ')} (kind immutable; WHAT_IF never committed)",
            _SCN,
        )
        for v in ("created", "scope_changed", "archived")
    ),
    _spec(
        "planning.capacity_scenario.repair_started",
        PLN,
        "planning.capacity_scenario",
        "schedule repair scenario started from the COMMITTED version (trigger DOWNTIME / ABSENCE / ...)",
        {**_SCN, "base_schedule_version_id": U, "trigger": CODE},
    ),
    *(
        _spec(
            f"planning.scenario_run.{v}",
            PLN,
            "planning.scenario_run",
            f"solver run {v.replace('_', ' ')} (capacity_solve job; INV-05-06 / -16)",
            _RUN,
        )
        for v in (
            "queued",
            "started",
            "calculated",
            "cancel_requested",
            "cancelled",
            "failed",
            "approved",
            "rejected",
        )
    ),
    _spec(
        "planning.schedule_version.committed",
        PLN,
        "planning.schedule_version",
        "schedule version COMMITTED by applyScenarioRun (DEC-085 (a); one COMMITTED version)",
        {"id": U, "version_no": N, "source_run_id": U, "status": CODE, "operations": N, "commitments": N},
    ),
    _spec(
        "planning.schedule_version.superseded",
        PLN,
        "planning.schedule_version",
        "previous COMMITTED schedule version superseded in the same apply transaction",
        {"id": U, "version_no": N, "status": CODE},
    ),
    _spec(
        "planning.commitment.changed",
        PLN,
        "planning.commitment",
        "serial commitment version written by apply (FIRM / TENTATIVE) or superseded",
        {
            "id": U,
            "serial_id": U,
            "version_no": N,
            "firmness": CODE,
            "status": CODE,
            "schedule_version_id": U,
        },
    ),
    *(
        _spec(
            f"planning.resource_transfer.{v}",
            PLN,
            "planning.resource_transfer",
            f"resource transfer {v.replace('_', ' ')} (DEC-091 (a); donor line notified; scenario only)",
            _TRF,
        )
        for v in ("proposed", "effects_computed", "approved", "rejected", "removed")
    ),
    *(
        _spec(
            f"planning.estimate.{v}",
            PLN,
            "planning.estimate",
            f"planning estimate {v} (WHAT_IF_UNVERIFIED scenarios only; never a standard)",
            {"id": U, "scenario_id": U, "status": CODE},
        )
        for v in ("proposed", "approved", "rejected")
    ),
    *(
        _spec(
            f"planning.fasttrack_request.{v}",
            PLN,
            "planning.fasttrack_request",
            f"FastTrack request {v.replace('_', ' ')} (DEC-014 (a): approval closed until rule values exist)",
            _FTR,
        )
        for v in ("requested", "impact_recorded", "rejected", "withdrawn")
    ),
    # 05.4: line, roster and machine registers (DEC-086 / DEC-087 (a) APPROVED). Ids / codes only: never a
    # person's label, a crew, a date, a reason or a slot count of a source (S1).
    *(
        _spec(
            f"resource.line.{v}",
            RES,
            "resource.line",
            f"production line {v} (no capacity figure, C-154)",
            {"id": U, "status": CODE},
        )
        for v in ("created", "changed")
    ),
    *(
        _spec(
            f"workforce.member.{v}",
            WRK,
            "workforce.member",
            f"planning roster entry {v} (DEC-086 (a); no HR / contact field, never the label)",
            {"id": U, "status": CODE},
        )
        for v in ("created", "changed")
    ),
    *(
        _spec(
            f"workforce.skill.{v}",
            WRK,
            "workforce.skill",
            f"skill validity {v} (approver != proposer, DEC-086 (a))",
            {"id": U, "member_id": U, "resource_class_id": U, "status": CODE},
        )
        for v in ("proposed", "approved", "rejected", "revoked")
    ),
    *(
        _spec(
            f"workforce.absence.{v}",
            WRK,
            "workforce.absence",
            f"planned absence {v} (kind and interval stay in the row; no reason, S3)",
            {"id": U, "member_id": U, "status": CODE},
        )
        for v in ("recorded", "cancelled")
    ),
    *(
        _spec(
            f"workforce.shift_assignment.{v}",
            WRK,
            "workforce.shift_assignment",
            f"shift assignment {v} (member -> line / calendar)",
            {"id": U, "member_id": U, "line_id": U, "status": CODE},
        )
        for v in ("created", "ended")
    ),
    *(
        _spec(
            f"maintenance.machine.{v}",
            MNT,
            "maintenance.machine",
            f"machine {v.replace('_', ' ')} (DEC-087 (a); one physical machine = one resource)",
            {"id": U, "status": CODE},
        )
        for v in ("registered", "changed", "slots_approved", "retired")
    ),
    *(
        _spec(
            f"maintenance.downtime.{v}",
            MNT,
            "maintenance.downtime",
            f"machine downtime {v} (MachineUnavailable / MachineReleasedToProduction for planning repair)",
            {"id": U, "machine_id": U, "kind": CODE, "status": CODE},
        )
        for v in ("recorded", "changed", "released", "cancelled")
    ),
    # 05.6: repair-need queue of the committed schedule (compensation of the planning consumer: a need is
    # raised, the schedule is never repaired automatically). Ids / codes only.
    *(
        _spec(
            f"planning.repair_need.{v}",
            PLN,
            "planning.repair_need",
            f"schedule repair need {v} (an upstream change hit the COMMITTED version; never auto-repaired)",
            {
                "id": U,
                "schedule_version_id": U,
                "serial_id": _NU,
                "kind": CODE,
                "status": CODE,
                "resolution": _NC,
            },
        )
        for v in ("raised", "resolved", "dismissed")
    ),
)


# ------------------------------------------------------------------------------------------------ PHASE_06
# warehouse, Rahkaran snapshot import, reconciliation, requirement run (06.3). S1: ids / codes / counts only -
# never a quantity, an item / lot code, a name, a grade or a price (Gate (e)).
WH: Final = "platform_core.warehouse"
_LOC = {"id": U, "kind": CODE, "status": CODE}
_TX = {"id": U, "kind": CODE, "entry_count": N, "lot_count": N}
_CNT = {"id": U, "kind": CODE, "status": CODE}
_HOLD = {"id": U, "lot_id": U, "kind": CODE, "status": CODE}
_RSV = {"id": U, "separation_id": U, "lot_id": U, "state": CODE}
_SEP = {"id": U, "serial_id": U, "status": CODE, "line_count": N}
_GAP = {"id": U, "serial_id": U, "material_id": U, "state": CODE}
_LOT = {"id": U, "quality_status": CODE}
_SNP = {"id": U, "import_batch_id": U, "status": CODE, "line_count": N}
_PRF = {"id": U, "target": CODE, "status": CODE}
_PREV = {"id": U, "profile_id": U, "revision_no": N, "status": CODE}
_REC = {"id": U, "source_snapshot_id": U, "status": CODE}
_FND = {"id": U, "reconciliation_id": U, "status": CODE}

_PHASE06: tuple[EventSpec, ...] = (
    *(
        _spec(f"warehouse.location.{v}", WH, "warehouse.location", f"warehouse location {v}", _LOC)
        for v in ("created", "retired")
    ),
    *(
        _spec(
            f"warehouse.stock_transaction.{v}",
            WH,
            "warehouse.stock_transaction",
            f"stock ledger transaction ({v}); idempotent by key, one DB transaction (INV-06-14, WH-02)",
            _TX,
        )
        for v in ("received", "moved", "returned", "reversed", "issued", "count_adjusted", "opening_posted")
    ),
    _spec(
        "warehouse.receipt.posted",
        WH,
        "warehouse.receipt",
        "material receipt posted by Warehouse; lots in QUARANTINE (DEC-099 (a))",
        {"id": U, "receipt_no": REF, "transaction_id": U},
    ),
    *(
        _spec(f"warehouse.cycle_count.{v}", WH, "warehouse.cycle_count", f"cycle count {v}", _CNT)
        for v in (
            "started",
            "lot_registered",
            "line_recorded",
            "submitted",
            "approved",
            "rejected",
            "cancelled",
        )
    ),
    *(
        _spec(f"qa.material_hold.{v}", WH, "qa.material_hold", f"QA hold {v} (four-eyes on release)", _HOLD)
        for v in ("applied", "released", "lot_rejected")
    ),
    _spec(
        "warehouse.material_lot.status_changed",
        WH,
        "warehouse.material_lot",
        "lot quality status changed (QA hold / release / reject)",
        _LOT,
    ),
    _spec(
        "warehouse.material_lot.grade_set",
        WH,
        "warehouse.material_lot",
        "lot grade text set by QA (the grade itself is never in the payload)",
        _LOT,
    ),
    *(
        _spec(f"warehouse.reservation.{v}", WH, "warehouse.reservation", f"material reservation {v}", _RSV)
        for v in ("created", "suspended", "resumed", "released", "closed")
    ),
    *(
        _spec(f"warehouse.separation.{v}", WH, "warehouse.separation", f"separation (BOM-02) {v}", _SEP)
        for v in ("created", "cancelled", "closed")
    ),
    _spec(
        "warehouse.separation.reserved",
        WH,
        "warehouse.separation",
        "reservation run of a separation (no double reservation, WH-02)",
        {"id": U, "status": CODE, "reservation_count": N, "shortage_line_count": N},
    ),
    *(
        _spec(
            f"warehouse.gap_case.{v}",
            WH,
            "warehouse.gap_case",
            f"GAP case {v} (closed only by receipts, DEC-098)",
            _GAP,
        )
        for v in ("raised", "referred", "cancelled")
    ),
    # 06.8 GAP allocation (DEC-098 (a)): the allocation and the close name the receipt (v1 amended in place:
    # neither type had been emitted outside the test suite - no route allocated a receipt before 06.8)
    _spec(
        "warehouse.gap_case.receipt_allocated",
        WH,
        "warehouse.gap_case",
        "GAP case receipt_allocated (closed only by receipts, DEC-098)",
        {**_GAP, "receipt_id": U, "receipt_entry_id": U},
    ),
    _spec(
        "warehouse.gap_case.closed",
        WH,
        "warehouse.gap_case",
        "GAP case closed (closed only by receipts, DEC-098; automatically by the allocation that brought "
        "qty_open to 0 - receipt_id names it)",
        {**_GAP, "receipt_id": _NU},
    ),
    *(
        _spec(
            f"warehouse.source_snapshot.{v}",
            WH,
            "warehouse.source_snapshot",
            f"Rahkaran dated snapshot {v} (WH-01; accounting gated by DEC-016)",
            _SNP,
        )
        for v in ("staged", "accounted", "superseded", "rejected")
    ),
    *(
        _spec(
            f"integration.import_profile.{v}", INT, "integration.import_profile", f"import profile {v}", _PRF
        )
        for v in ("created", "activated")
    ),
    *(
        _spec(
            f"integration.import_profile_revision.{v}",
            INT,
            "integration.import_profile_revision",
            f"import profile revision {v} (approver != maker)",
            _PREV,
        )
        for v in ("proposed", "approved", "rejected", "retired")
    ),
    _spec(
        "platform.integration.source_cells_stored",
        INT,
        "platform.import_batch",
        "raw cells (value, formula text, cached value) of an import stored, sensitive columns never (WH-05)",
        {"batch_id": U, "cell_count": N, "formula_count": N},
    ),
    _spec(
        "integration.reconciliation.created",
        INT,
        "integration.reconciliation",
        "snapshot vs ledger reconciliation created; differences only, nothing adjusted (DEC-102 (a))",
        {**_REC, "finding_count": N},
    ),
    *(
        _spec(
            f"integration.reconciliation.{v}", INT, "integration.reconciliation", f"reconciliation {v}", _REC
        )
        for v in ("signed_off", "cancelled")
    ),
    _spec(
        "integration.reconciliation_finding.decided",
        INT,
        "integration.reconciliation_finding",
        "reconciliation finding decided (never adjusts stock)",
        _FND,
    ),
    _spec(
        "supply.requirement_run.computed",
        SUP,
        "supply.requirement_run",
        "net requirement run stored (gated by DEC-015 / DEC-017 / DEC-106)",
        {"id": U, "row_count": N},
    ),
    # 06.6: input-need queue of the warehouse consumer (an upstream change hit an OPEN separation / GAP case;
    # nothing is changed automatically) and the give-up record of a Rahkaran import retried with backoff
    *(
        _spec(
            f"warehouse.input_need.{v}",
            WH,
            "warehouse.input_need",
            f"warehouse input need {v} (an upstream change hit open warehouse work; never auto-changed)",
            {
                "id": U,
                "kind": CODE,
                "target_type": CODE,
                "separation_id": _NU,
                "gap_case_id": _NU,
                "serial_id": _NU,
                "status": CODE,
            },
        )
        for v in ("raised", "resolved", "dismissed")
    ),
    _spec(
        "platform.integration.import_failed",
        INT,
        "platform.integration_source",
        "Rahkaran import gave up after its retries (rolled back, nothing stored); hash and error code only",
        {"source_code": KEY, "sha256": SHA, "attempts": N, "error_code": CODE},
    ),
)


# ------------------------------------------------------------------------------------------------ PHASE_07
# production services (07.3 part B, work ahead). S1: ids and codes only - no quantity, person, serial
# number or reason text. Discovery PHASE_07 section 12.
PR: Final = "platform_core.production"
_RCP = {"receipt_id": U, "work_batch_id": U, "transaction_id": U}
# resource -> (what it is, payload, its events)
_FLOOR: Mapping[str, tuple[str, Mapping[str, F], tuple[str, ...]]] = {
    "production.work_order": (
        "work order of one serial",
        {"work_order_id": U, "serial_id": U},
        ("created", "released", "held", "resumed", "closed"),
    ),
    "production.batch": (
        "work batch of a work order",
        {"work_batch_id": U, "serial_id": U},
        ("created", "started", "line_assigned", "route_decided"),
    ),
    "production.line_split": (
        "request to run operations of one order on several lines",
        {"line_split_request_id": U, "work_order_id": U, "status": CODE},
        ("requested", "decided", "withdrawn"),
    ),
    "production.activity": (
        "work of people on one operation of a batch",
        {"activity_id": U, "batch_operation_id": U},
        ("started", "paused", "resumed", "closed"),
    ),
    "production.replacement": (
        "request to make scrapped units again",
        {"replacement_request_id": U, "serial_id": U},
        ("requested", "approved", "rejected", "cancelled"),
    ),
    "production.transfer": (
        "handover of a batch between lines",
        {"batch_transfer_id": U, "work_batch_id": U, "status": CODE},
        ("proposed", "received", "withdrawn", "sent_back"),
    ),
    "production.shift": (
        "shift of a line",
        {"shift_instance_id": U, "line_id": U},
        ("opened", "withdrawn", "target_revised", "presence_recorded", "supervisor_replaced"),
    ),
    "production.downtime": (
        "stop of a line or station",
        {"production_downtime_id": U, "line_id": U},
        ("started", "resolved", "cancelled"),
    ),
    "production.reason_code": (
        "reason in the list of the factory",
        {"reason_code_id": U, "kind": CODE},
        ("proposed", "approved", "retired"),
    ),
    "production.bundle": (
        "units of a batch that move together",
        {"bundle_id": U, "work_batch_id": U},
        ("created", "voided"),
    ),
    "production.station": ("station of a line", {"station_id": U, "line_id": U}, ("created", "updated")),
}
# 07.4, DEC-124 (a): page 51. No description, quantity, certificate or date.
_REPAIR: Mapping[str, tuple[str, Mapping[str, F], tuple[str, ...]]] = {
    "maintenance.order": (
        "repair or planned service of one machine",
        {"maintenance_order_id": U, "machine_id": U, "kind": CODE},
        ("opened", "completed", "cancelled"),
    ),
    "maintenance.spare_part_need": (
        "part needed for a maintenance order; no reservation and no purchase",
        {"spare_part_need_id": U, "maintenance_order_id": U},
        ("added",),
    ),
    "maintenance.instrument": ("measuring instrument", {"instrument_id": U}, ("registered",)),
    "maintenance.calibration": (
        "calibration of a measuring instrument",
        {"calibration_record_id": U, "instrument_id": U, "result": CODE},
        ("recorded",),
    ),
    "maintenance.calibration_certificate": (
        "certificate that came after its calibration; it counts once the virus scan passed",
        {"calibration_certificate_id": U, "calibration_record_id": U, "instrument_id": U},
        ("attached",),
    ),
}

_PHASE07: tuple[EventSpec, ...] = (
    _spec(
        "production.qc_submission.disposed",
        PR,
        "production.qc_submission",
        "a disposition of Quality was booked on the units of a submission",
        {"qc_submission_id": U, "work_batch_id": U, "disposition_id": U, "transaction_id": U},
    ),
    _spec(
        "production.quantity_ledger.reversed",
        PR,
        "production.quantity_ledger",
        "ledger entries were taken back by a new posting (QuantityLedgerReversed)",
        {"transaction_id": U, "reversed_transaction_id": U, "work_batch_id": U},
    ),
    _spec(
        "production.rework.opened",
        PR,
        "production.rework",
        "units were sent to rework at a station or by Quality",
        {"rework_order_id": U, "qc_submission_id": F("uuid", nullable=True)},
    ),
    _spec(
        "production.returned_goods.opened",
        PR,
        "production.returned_goods",
        "goods that came back opened a batch of their own (rework or scrap)",
        {
            "work_batch_id": U,
            "source_work_batch_id": U,
            "source_kind": CODE,
            "source_id": U,
            "rework_order_id": F("uuid", nullable=True),
        },
    ),
    *(
        _spec(
            f"production.fg_receipt.{v}",
            PR,
            "production.fg_receipt",
            f"receipt of finished goods {v} in Production (the receipt itself belongs to PHASE_09)",
            _RCP,
        )
        for v in ("booked", "reversed")
    ),
    *(
        _spec(f"{resource}.{v}", PR, resource, f"{what}: {v.replace('_', ' ')}", fields)
        for resource, (what, fields, verbs) in _FLOOR.items()
        for v in verbs
    ),
    *(
        _spec(f"{resource}.{v}", MNT, resource, f"{what}: {v}", fields)
        for resource, (what, fields, verbs) in _REPAIR.items()
        for v in verbs
    ),
    _spec(
        "production.batch.split",
        PR,
        "production.batch",
        "units of a batch went into a new batch",
        {"source_work_batch_id": U, "target_work_batch_id": U, "line_split_request_id": _NU},
    ),
    _spec(
        "production.batch.merged",
        PR,
        "production.batch",
        "a batch went into another one (one event per source)",
        {"source_work_batch_id": U, "target_work_batch_id": U},
    ),
    _spec(
        "production.operation.output_recorded",
        PR,
        "production.operation",
        "good units of an operation were counted (OperationAccepted, ProductionOperationCompleted)",
        {"transaction_id": U, "batch_operation_id": U, "work_batch_id": U},
    ),
    _spec(
        "production.scrap.recorded",
        PR,
        "production.scrap",
        "units of an operation were scrapped (ProductionScrapRecorded)",
        {"transaction_id": U, "batch_operation_id": U, "reason_code_id": U},
    ),
    *(
        _spec(
            f"production.rework.{v}",
            PR,
            "production.rework",
            f"rework of units: {v}",
            {"rework_order_id": U, "qc_submission_id": _NU},
        )
        for v in ("planned", "completed")
    ),
    _spec(
        "production.qc_submission.submitted",
        PR,
        "production.qc_submission",
        "units were given to Quality (ProductionQcSubmitted)",
        {"qc_submission_id": U, "work_batch_id": U, "submission_no": N},
    ),
    *(
        _spec(
            f"production.shift.{v}",
            PR,
            "production.shift",
            f"end of a shift: {v.replace('_', ' ')}",
            {"shift_instance_id": U, "handover_id": U, "status": CODE, "same_person": F("bool")},
        )
        for v in ("handover_submitted", "handed_over")
    ),
)


# --------------------------------------------------------------------- PHASE_08 / 08.3 (WORK-AHEAD, quality)
# Ids and states only: never a grade, a name, a defect, a quantity or a text.
QLT: Final = "platform_core.quality"


def _quality(resource: str, fields: Mapping[str, F], **events: str) -> tuple[EventSpec, ...]:
    aggregate = f"quality.{resource}"
    return tuple(_spec(f"{aggregate}.{v}", QLT, aggregate, text, fields) for v, text in events.items())


_PHASE08: Final[tuple[EventSpec, ...]] = (
    *_quality(
        "grade",
        {"id": U, "status": CODE},
        proposed="grade code proposed",
        approved="grade code approved by a second person",
        retired="grade code retired (final)",
    ),
    *_quality("spec", {"id": U}, created="quality standard of a customer created (header)"),
    *_quality(
        "spec_revision",
        {"id": U, "spec_id": U, "status": CODE},
        drafted="standard revision drafted",
        changed="draft of a standard revision changed",
        submitted="standard revision submitted for approval",
        approved="standard revision approved; the one before it stays in force until this one starts",
        superseded="standard revision replaced by a newer approved one",
        window_changed="end of an approved standard revision set or moved by its successor",
        rejected="standard revision rejected",
        retired="standard revision retired; in force until now, or never if it had not started",
    ),
    *_quality("sample_plan", {"id": U}, created="sampling plan created (header)"),
    *_quality(
        "sample_plan_revision",
        {"id": U, "sample_plan_id": U, "status": CODE},
        drafted="sampling plan revision drafted",
        changed="draft of a sampling plan revision changed",
        submitted="sampling plan revision submitted for approval",
        approved="sampling plan revision approved by a second person (N8-3)",
        superseded="sampling plan revision replaced by a newer approved one",
        rejected="sampling plan revision rejected",
    ),
    *_quality(
        "defect",
        {"id": U, "status": CODE},
        proposed="defect code proposed",
        changed="proposed defect code changed",
        approved="defect code approved (gated by N8-2)",
        retired="defect code retired (final)",
    ),
    *_quality(
        "defect_report",
        {"id": U, "status": CODE, "ncr_id": F("uuid", nullable=True)},
        created="defect reported from the shop floor (no QC result)",
        linked="defect report linked to a non-conformity case",
        dismissed="defect report dismissed with a note",
    ),
    *_quality(
        "ncr",
        {"id": U, "state": CODE},
        opened="non-conformity case opened",
        changed="open case changed",
        contained="case contained",
        investigated="root cause recorded",
        action_approved="action plan approved by a second person (N8-6)",
        plan_reopened="case back to analysis: an action failed or was cancelled after approval",
        verified="effect verified by the quality manager (N8-6)",
        closed="case closed with evidence (N8-6; final)",
    ),
    *_quality(
        "capa_action",
        {"id": U, "ncr_id": U, "state": CODE},
        planned="action planned",
        changed="planned action changed",
        approved="action approved with its plan",
        cancelled="action cancelled",
        done="action done, evidence attached",
        effective="action checked: effective",
        not_effective="action checked: not effective, needs an answer",
    ),
    *_quality(
        "deviation_permit",
        {"id": U, "serial_id": U, "state": CODE},
        created="deviation permit drafted",
        changed="draft of a deviation permit changed",
        submitted="deviation permit submitted for approval",
        approval_recorded="one of the needed approvals recorded (lower grade: DEC-019 Q6)",
        approved="deviation permit approved (lower grade: DEC-019 Q6; other kinds gated by N8-8)",
        rejected="deviation permit rejected",
        revoked="deviation permit revoked",
        expired="window of the permit is over (system)",
        use_booked="shipped pieces booked on the permit (PHASE_09 calls)",
    ),
    # product part (work-ahead, no route yet)
    *_quality(
        "inspection",
        {"id": U, "serial_id": U, "status": CODE},
        started="inspection of a submission or of a return started",
        measured="value recorded",
        defect_found="defect recorded",
        evidence_attached="file attached",
        submitted="inspection submitted, content frozen",
        grades_proposed="actual grades proposed",
        decided="inspection decided by another person",
        cancelled="inspection cancelled",
    ),
    *_quality(
        "lot_inspection",
        {"id": U, "material_lot_id": U, "status": CODE},
        started="inspection of a material lot started",
        measured="value recorded",
        defect_found="defect recorded",
        evidence_attached="file attached",
        submitted="inspection submitted, content frozen",
        decided="another person released, kept or rejected the lot (DEC-151)",
        cancelled="inspection cancelled",
    ),
    *_quality(
        "disposition",
        {"id": U, "inspection_id": U, "qc_submission_id": U},
        recorded="QC decision recorded and booked by production (QualityDispositionRecorded)",
        reversed="QC decision taken back whole, with its release records",
    ),
    *_quality(
        "release_record",
        {"id": U, "serial_id": U, "state": CODE},
        created="release record created",
        held="release record held",
        hold_released="hold of the release record lifted",
        withdrawn="release record withdrawn",
        part_closed="part that is not received closed for receipt, because its grade was wrong",
    ),
    *_quality(
        "product_hold",
        {"id": U, "release_record_id": U, "status": CODE},
        applied="product hold applied",
        released="product hold lifted by another person",
        ended_with_record="product hold ended with its release record",
    ),
    *_quality(
        "return_notice",
        {"id": U, "serial_id": U},
        announced="goods came back: their release records stay as they are",
        ended="nothing was counted, the notice ended",
    ),
    *_quality(
        "return_reinspection",
        {"id": U, "serial_id": U, "state": CODE},
        requested="counted goods of a return wait for their inspection",
        started="inspection of a return started",
        inspection_cancelled="inspection of a return cancelled, the request waits again",
        decided="return decided by the quality manager",
    ),
    *_quality(
        "blocked_goods_disposition",
        {"id": U, "release_record_id": U, "state": CODE},
        decided="blocked goods go to rework or scrap",
        issued="blocked goods posted out and handed to production",
        ended="the part that cannot be posted out ended by another person, nothing is booked",
    ),
)


# PHASE_09 / 09.3 part A (work-ahead): finished-goods locations, sales documents, shipment plans. S1: ids and
# states only - never a document number, a quantity, a name, an address or a price (INV-09-09). None of them
# moves stock.
DSP: Final = "platform_core.dispatch"
_DOCUMENT = {"id": U, "customer_id": U, "state": CODE}
_GOODS = {"id": U, "qc_release_id": U, "serial_id": U}
_PHASE09: tuple[EventSpec, ...] = (
    *(
        _spec(f"fg.location.{v}", DSP, "fg.location", f"finished-goods location {v}", _LOC)
        for v in ("created", "updated", "retired")
    ),
    *(
        _spec(
            f"dispatch.sales_document.{v}",
            DSP,
            "dispatch.sales_document",
            f"sales document {v}; evidence only, it never posts stock (FG-02)",
            _DOCUMENT,
        )
        for v in ("entered", "matched", "conflicted", "cancelled")
    ),
    *(
        _spec(
            f"dispatch.shipment.{v}",
            DSP,
            "dispatch.shipment",
            f"shipment plan {v.replace('_', ' ')}; nothing has left the factory",
            _DOCUMENT,
        )
        for v in ("created", "updated", "document_matched", "reopened", "cancelled")
    ),
    # 09.3 part B, the stock side. No quantity: a consumer reads the ledger with its own right
    *(
        _spec(f"fg.receipt.{v}", DSP, "fg.receipt", text, {**_GOODS, "work_batch_id": U})
        for v, text in (
            ("confirmed", "goods of a QC release counted into storage"),
            ("document_matched", "Rahkaran receipt number recorded; nothing waits for it"),
            ("reversed", "a receipt recorded by mistake sent back; its goods are counted again"),
        )
    ),
    *(
        _spec(f"fg.discrepancy.{v}", DSP, "fg.discrepancy", text, {**_GOODS, "state": CODE})
        for v, text in (
            ("opened", "fewer pieces counted than QC released"),
            ("resolved", "answered by a person who did not count"),
        )
    ),
    _spec(
        "fg.stock.moved",
        DSP,
        "fg.stock",
        "goods moved between two locations",
        {**_GOODS, "kind": CODE, "from_location_id": U, "to_location_id": U},
    ),
    _spec(
        "fg.stock.issued_blocked",
        DSP,
        "fg.stock",
        "blocked goods handed to rework or scrap; never a delivery",
        {**_GOODS, "kind": CODE, "qc_disposition_id": U, "from_location_id": U},
    ),
    _spec(
        "fg.stock.adjusted",
        DSP,
        "fg.stock",
        "differences of an approved count posted",
        {"id": U, "count_id": U, "location_id": U},
    ),
    *(
        _spec(
            f"fg.count.{v}",
            DSP,
            "fg.count",
            f"count of a location: {v.replace('_', ' ')}",
            {"id": U, "location_id": U, "state": CODE},
        )
        for v in ("started", "line_recorded", "submitted", "approved", "rejected", "cancelled")
    ),
    # 09.3 part B, the delivery side. No receiver, no quantity: a consumer reads the record with its own right
    *(
        _spec(f"dispatch.shipment.{v}", DSP, "dispatch.shipment", text, _DOCUMENT)
        for v, text in (
            ("picked", "goods picked; they are still in the store"),
            ("dispatched", "goods left the factory; the only event of a departure"),
            ("delivery_recorded", "what the customer received, refused or never got was recorded"),
            ("delivery_corrected", "a recorded delivery result was corrected by the warehouse manager"),
            ("customer_received", "the customer accepted every piece"),
            ("return_pending", "goods come back or were lost"),
            ("reconciled", "every piece is accounted for and no return is open"),
        )
    ),
    *(
        _spec(
            f"dispatch.return.{v}",
            DSP,
            "dispatch.return",
            text,
            {"id": U, "serial_id": U, "kind": CODE, "state": CODE},
        )
        for v, text in (
            ("authorized", "goods are expected back, or were taken out of the good stock"),
            ("received", "goods counted into quarantine, or nothing found"),
            ("reinspection_requested", "QC is asked to inspect the counted goods again"),
            ("closed", "the decision of QC posted, or nothing was found"),
            ("cancelled", "the return did not take place"),
        )
    ),
    *(
        _spec(f"dispatch.serial.{v}", DSP, "dispatch.serial", text, {"id": U, "closeout_id": U})
        for v, text in (
            ("delivered", "the full quantity has left the factory; it may still be on the way (DEC-020)"),
            ("closed", "nothing is outstanding and no return is open (INV-09-07)"),
            ("reopened", "goods are owed again, or a return is open"),
        )
    ),
)


CATALOGUE: Final = Catalogue(
    (*_SPECS, *_PHASE03, *_PHASE04, *_PHASE05, *_PHASE06, *_PHASE07, *_PHASE08, *_PHASE09)
)


def _synthetic_allowed(event_type: str) -> bool:
    from django.conf import settings

    return event_type.startswith(SYNTHETIC_TEST_PREFIX) and getattr(settings, "ALEEKHAN_ENV", "") in {
        "dev",
        "test",
    }


# ------------------------------------------------------------------------------------------- producer side
def check_emit(
    event_type: str,
    aggregate_type: str,
    schema_version: int,
    payload: Mapping[str, Any],
    *,
    catalogue: Catalogue = CATALOGUE,
) -> EventSpec | None:
    """Producer contract (see module doc). Returns the spec (None only for a synthetic test event)."""
    spec = catalogue.get(event_type)
    if spec is None:
        if _synthetic_allowed(event_type):
            return None
        raise EngineContractError(f"EVENT_NOT_IN_CATALOGUE: {event_type!r}")
    if aggregate_type != spec.aggregate_type:
        raise EngineContractError(f"EVENT_AGGREGATE_MISMATCH: {event_type} expects {spec.aggregate_type}")
    if schema_version != spec.current_version:
        raise EngineContractError(
            f"EVENT_SCHEMA_VERSION: {event_type} is emitted as v{spec.current_version}, not v{schema_version}"
        )
    errors = payload_errors(spec.versions[schema_version], payload)
    if errors:
        raise EngineContractError(f"EVENT_PAYLOAD_INVALID: {event_type} v{schema_version} {errors}")
    return spec


def provenance(producer: str) -> dict[str, str]:
    from django.conf import settings

    return {
        "producer": producer,
        "build_commit": str(getattr(settings, "ALEEKHAN_BUILD_COMMIT", "")),
        "schema_migration": SCHEMA_MIGRATION_HEAD,
    }


# ------------------------------------------------------------------------------------------- consumer side
class IncompatibleEvent(Exception):
    """A consumer cannot use an event. ``code`` is safe (stored in ``last_error``); ``permanent`` = dead
    letter at once."""

    def __init__(self, code: str, *, permanent: bool) -> None:
        super().__init__(code)
        self.code = code
        self.permanent = permanent


def admit(
    event_type: str,
    schema_version: int,
    payload: Mapping[str, Any],
    *,
    catalogue: Catalogue = CATALOGUE,
) -> tuple[int, dict[str, Any]]:
    """Consumer contract: returns ``(version, payload)`` in the *current* version (N-1 upcast to N).

    Uncatalogued types are passed through unchanged (PHASE_00 rows written outside ``uow.emit`` in tests);
    the producer side guarantees that production rows are catalogued.
    """
    spec = catalogue.get(event_type)
    body = dict(payload)
    if spec is None:
        return schema_version, body
    n = spec.current_version
    if schema_version > n:
        raise IncompatibleEvent(f"SCHEMA_VERSION_AHEAD:v{schema_version}>v{n}", permanent=False)
    if schema_version not in spec.accepted_versions:
        raise IncompatibleEvent(f"SCHEMA_VERSION_UNSUPPORTED:v{schema_version}", permanent=True)
    if payload_errors(spec.versions[schema_version], body):
        raise IncompatibleEvent(f"SCHEMA_INVALID:v{schema_version}", permanent=True)
    if schema_version < n:
        body = spec.upcasters[schema_version](body)
        if payload_errors(spec.versions[n], body):
            raise IncompatibleEvent(f"SCHEMA_UPCAST_INVALID:v{schema_version}", permanent=True)
    return n, body
