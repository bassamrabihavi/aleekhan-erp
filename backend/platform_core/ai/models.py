"""AI gateway tables (PHASE_11 / 11.2, page 45; D15, D17a). One row is installed: the gateway, ``OFF``.

What the database guarantees (triggers: migration 1102, temporary name):

* the gateway is ON only with a named provider, a budget and the decisions that approve provider and
  retention; no question is accepted, reserved or started while it is not ON; stopping needs nothing;
* no endpoint address and no key is stored; texts are encrypted (``*_ciphertext`` + ``key_ref``), like the MFA
  secrets. **The cipher text holds the placeholder form**; that the text inside really has no name is
  checked by the filter before encryption (11.3), the database cannot look into it;
* trace rows (tool calls, sources) are append-only and hold names of fields, codes, counts and ids only;
* placeholders are random codes linked to the customer or brand row, never a copy of a name, and disappear
  with the text;
* nothing here can change business data: no other table refers to these tables, a suggestion is text with a
  page number, and the triggers write only ``platform_ai_*``.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint
from django.db.models.functions import Now

from platform_core.engineering.models import _fk, _json_array, _row_version, _user_fk
from platform_core.planning.common import status_check
from platform_core.rules.common import pair_check, reason_check
from platform_core.schema_common import (
    DECISION_ID_PATTERN,
    ERROR_CODE_PATTERN,
    PERMISSION_PATTERN,
    SYSTEM_KEY_PATTERN,
    in_values,
    trimmed_nonempty,
)

# module and table of a record the six approved tools read
SOURCE_TYPE_PATTERN = r"^(commercial|identity|material|planning|resource|warehouse)\.[a-z][a-z0-9_]{0,48}$"
SOURCE_REVISION_PATTERN = r"^[1-9][0-9]{0,8}$"  # a version number; a short landline number also fits
# a model name with an optional tag: no "/" or "@", no ":port"; a bare host name still fits
MODEL_REF_PATTERN = r"^(?!.*:[0-9]+$)[A-Za-z0-9][A-Za-z0-9_.-]{0,79}(:[A-Za-z0-9][A-Za-z0-9_.-]{0,38})?$"
PLACEHOLDER_PATTERN = r"^(CUSTOMER|BRAND)_[A-Z0-9]{8,32}$"
CURRENCY_PATTERN = r"^[A-Z]{3}$"


class AiTool(models.TextChoices):
    """Closed list of the contract (``AiToolKey``); every tool is a read."""

    ORDER_LOOKUP = "order_lookup", "Order"
    SERIAL_LOOKUP = "serial_lookup", "Serial"
    SERIAL_TRACKING = "serial_tracking", "Serial tracking"
    COMMITMENT_STATUS = "commitment_status", "Commitments"
    PLANNING_OVERVIEW = "planning_overview", "Planning overview"
    CAPACITY_AVAILABLE = "capacity_available", "Available capacity"
    MACHINE_DOWNTIME = "machine_downtime", "Machine downtime"
    STOCK_AVAILABILITY = "stock_availability", "Stock"
    MATERIAL_GAP_STATUS = "material_gap_status", "GAP cases"
    PRODUCTION_STATUS = "production_status", "Production status"


# DEC-110 (= N11-5, employer, 2026-12-22): orders, serials, plan and stock. The other four wait for N11-10.
APPROVED_TOOLS = [
    AiTool.ORDER_LOOKUP,
    AiTool.SERIAL_LOOKUP,
    AiTool.SERIAL_TRACKING,
    AiTool.COMMITMENT_STATUS,
    AiTool.PLANNING_OVERVIEW,
    AiTool.STOCK_AVAILABILITY,
]


def _money(*, null: bool = False) -> models.DecimalField:  # type: ignore[type-arg]
    """Contract amount: at most 18 integer and 6 fraction digits. Only the tariff of the AI provider."""
    return models.DecimalField(max_digits=24, decimal_places=6, null=null, blank=null)


def _all_null(*fields: str) -> Q:
    return Q(**{f"{f}__isnull": True for f in fields})


class GatewayState(models.TextChoices):
    OFF = "OFF", "Off (installed state)"
    ON = "ON", "On"
    SUSPENDED = "SUSPENDED", "Stopped"


class ProviderKind(models.TextChoices):
    NONE = "NONE", "None"
    LOCAL = "LOCAL", "Company server"
    EXTERNAL = "EXTERNAL", "External cloud service (DEC-023)"


class AiGateway(models.Model):
    """The single switch. Address and key are server configuration, never columns (P11-INV-14)."""

    id = models.SmallIntegerField(primary_key=True, default=1)
    state = models.CharField(max_length=10, choices=GatewayState.choices, db_default=GatewayState.OFF)
    provider_kind = models.CharField(max_length=8, choices=ProviderKind.choices, db_default=ProviderKind.NONE)
    provider_key = models.CharField(max_length=64, null=True, blank=True)
    provider_decision_id = models.CharField(max_length=7, null=True, blank=True)  # the DEC number of N11-9
    retention_decision_id = models.CharField(max_length=7, null=True, blank=True)  # the DEC number of N11-6
    text_retention_days = models.IntegerField(null=True, blank=True)  # employer value; 0 = with the session
    enabled_by = _user_fk()
    enabled_at = models.DateTimeField(null=True, blank=True)
    suspended_by = _user_fk()
    suspended_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(db_default=Now())
    updated_at = models.DateTimeField(db_default=Now())
    row_version = models.BigIntegerField(db_default=1)

    class Meta:
        db_table = "platform_ai_gateway"
        constraints = [
            CheckConstraint(condition=Q(id=1), name="ck_ai_gateway_singleton"),
            status_check("ai_gateway", "state", GatewayState.values),
            status_check("ai_gateway", "provider_kind", ProviderKind.values),
            CheckConstraint(
                condition=Q(provider_key__isnull=True) | Q(provider_key__regex=SYSTEM_KEY_PATTERN),
                name="ck_ai_gateway_provider_key",
            ),
            CheckConstraint(
                condition=(Q(provider_kind=ProviderKind.NONE) & Q(provider_key__isnull=True))
                | (~Q(provider_kind=ProviderKind.NONE) & Q(provider_key__isnull=False)),
                name="ck_ai_gateway_provider_pair",
            ),
            CheckConstraint(
                condition=(
                    Q(provider_decision_id__isnull=True) | Q(provider_decision_id__regex=DECISION_ID_PATTERN)
                )
                & (
                    Q(retention_decision_id__isnull=True)
                    | Q(retention_decision_id__regex=DECISION_ID_PATTERN)
                ),
                name="ck_ai_gateway_decision_fmt",
            ),
            CheckConstraint(
                condition=Q(text_retention_days__isnull=True) | Q(text_retention_days__gte=0),
                name="ck_ai_gateway_retention_nonneg",
            ),
            # P11-INV-08: every approved piece is there, or the switch does not move (budget: trigger)
            CheckConstraint(
                condition=~Q(state=GatewayState.ON)
                | Q(
                    provider_key__isnull=False,
                    provider_decision_id__isnull=False,
                    retention_decision_id__isnull=False,
                    text_retention_days__isnull=False,
                    enabled_by__isnull=False,
                    enabled_at__isnull=False,
                ),
                name="ck_ai_gateway_on_configured",
            ),
            pair_check("ai_gateway", "enabled_pair", "enabled_by", "enabled_at"),
            # no person: the system stopped it because of an impossible cost report
            CheckConstraint(
                condition=Q(suspended_by__isnull=True) | Q(suspended_at__isnull=False),
                name="ck_ai_gateway_suspended_by",
            ),
            CheckConstraint(
                condition=~Q(state=GatewayState.SUSPENDED) | Q(suspended_at__isnull=False),
                name="ck_ai_gateway_suspended",
            ),
            _row_version("ai_gateway"),
        ]
        indexes = [
            models.Index(fields=["enabled_by"], name="ix_aigw_enabled_by"),
            models.Index(fields=["suspended_by"], name="ix_aigw_suspended_by"),
        ]

    def __str__(self) -> str:
        return f"ai gateway [{self.state}]"


class BudgetPeriod(models.TextChoices):
    DAY = "DAY", "Day"
    MONTH = "MONTH", "Month"


class BudgetCalendar(models.TextChoices):
    GREGORIAN = "GREGORIAN", "Gregorian month"
    JALALI = "JALALI", "Jalali month"


class AiBudget(models.Model):
    """Insert-only versions; the highest ``version_no`` applies (contract ``row_version``)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    version_no = models.IntegerField()
    period = models.CharField(max_length=5, choices=BudgetPeriod.choices)
    month_calendar = models.CharField(max_length=9, choices=BudgetCalendar.choices, null=True, blank=True)
    ceiling_amount = _money()
    currency = models.CharField(max_length=3)
    input_price = _money()
    output_price = _money()
    tariff_unit_tokens = models.IntegerField()
    set_by = _user_fk(null=False)
    set_at = models.DateTimeField(db_default=Now())
    reason = models.CharField(max_length=500)

    class Meta:
        db_table = "platform_ai_budget"
        constraints = [
            UniqueConstraint(fields=["version_no"], name="uq_ai_budget_version"),
            CheckConstraint(condition=Q(version_no__gte=1), name="ck_ai_budget_version_pos"),
            status_check("ai_budget", "period", BudgetPeriod.values),
            CheckConstraint(
                condition=(Q(period=BudgetPeriod.DAY) & Q(month_calendar__isnull=True))
                | (
                    Q(period=BudgetPeriod.MONTH)
                    & Q(month_calendar__isnull=False)
                    & in_values("month_calendar", BudgetCalendar.values)
                ),
                name="ck_ai_budget_month_calendar",
            ),
            CheckConstraint(condition=Q(ceiling_amount__gt=0), name="ck_ai_budget_ceiling_pos"),
            CheckConstraint(condition=Q(currency__regex=CURRENCY_PATTERN), name="ck_ai_budget_currency"),
            CheckConstraint(
                condition=Q(input_price__gte=0, output_price__gte=0), name="ck_ai_budget_prices_nonneg"
            ),
            CheckConstraint(condition=Q(tariff_unit_tokens__gte=1), name="ck_ai_budget_unit_pos"),
            reason_check("ai_budget"),
        ]
        indexes = [models.Index(fields=["set_by"], name="ix_aibud_set_by")]

    def __str__(self) -> str:
        return f"ai budget v{self.version_no}"


class ConversationStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    ARCHIVED = "ARCHIVED", "Archived"


class AiConversation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = _user_fk(null=False)
    title_ciphertext = models.BinaryField(null=True, blank=True)  # typed by the user: treated as a text
    key_ref = models.CharField(max_length=64, blank=True, db_default="")
    status = models.CharField(
        max_length=8, choices=ConversationStatus.choices, db_default=ConversationStatus.ACTIVE
    )
    text_deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(db_default=Now())
    updated_at = models.DateTimeField(db_default=Now())
    row_version = models.BigIntegerField(db_default=1)

    class Meta:
        db_table = "platform_ai_conversation"
        constraints = [
            status_check("ai_conversation", "status", ConversationStatus.values),
            CheckConstraint(
                condition=(
                    Q(title_ciphertext__isnull=False) & Q(text_deleted_at__isnull=True) & ~Q(key_ref="")
                )
                | Q(title_ciphertext__isnull=True, text_deleted_at__isnull=False),
                name="ck_ai_conversation_title",
            ),
            _row_version("ai_conversation"),
        ]
        indexes = [models.Index(fields=["owner", "created_at"], name="ix_aiconv_owner")]

    def __str__(self) -> str:
        return str(self.id)


class AiRequestState(models.TextChoices):
    NEEDS_CONFIRMATION = "NEEDS_CONFIRMATION", "The user must confirm the changed text"
    QUEUED = "QUEUED", "Queued"
    RUNNING = "RUNNING", "Running"
    ANSWERED = "ANSWERED", "Answered"
    REFUSED = "REFUSED", "Refused"
    FAILED = "FAILED", "Failed (never sent again by itself)"
    CANCELLED = "CANCELLED", "Cancelled"


class AiRefusalReason(models.TextChoices):
    PROVIDER_DISABLED = "PROVIDER_DISABLED", "Gateway is not on"
    TOOL_DENIED = "TOOL_DENIED", "No right to the tool"
    DATA_CLASS_EXCLUDED = "DATA_CLASS_EXCLUDED", "Payroll, price, contact or other excluded data"
    INJECTION_SUSPECTED = "INJECTION_SUSPECTED", "Injection suspected"
    NO_SOURCE = "NO_SOURCE", "No source for the answer"
    OUTPUT_BLOCKED = "OUTPUT_BLOCKED", "Output blocked"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED", "Too many questions"
    BUDGET_REACHED = "BUDGET_REACHED", "No budget or ceiling reached"
    PERSONAL_DATA_IN_QUESTION = "PERSONAL_DATA_IN_QUESTION", "Personal data typed by the user"
    WRITE_NOT_SUPPORTED = "WRITE_NOT_SUPPORTED", "A change was asked for"


R = AiRequestState
AI_REQUEST_TERMINAL = [R.ANSWERED, R.REFUSED, R.FAILED, R.CANCELLED]
AI_TEXTS = (
    "question_ciphertext",
    "outbound_question_ciphertext",
    "references_ciphertext",
    "answer_ciphertext",
)


class AiRequest(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = _fk("platform_core.AiConversation")
    state = models.CharField(max_length=20, choices=AiRequestState.choices)
    question_ciphertext = models.BinaryField(null=True, blank=True)
    outbound_question_ciphertext = models.BinaryField(null=True, blank=True)  # exactly what is sent
    references_ciphertext = models.BinaryField(null=True, blank=True)  # typed codes and their lookup outcome
    answer_ciphertext = models.BinaryField(null=True, blank=True)
    key_ref = models.CharField(max_length=64, blank=True, db_default="")
    refusal_reason = models.CharField(max_length=32, choices=AiRefusalReason.choices, null=True, blank=True)
    error_code = models.CharField(max_length=64, null=True, blank=True)
    policy_version = models.CharField(max_length=64)
    provider_key = models.CharField(max_length=64, null=True, blank=True)
    model_ref = models.CharField(max_length=120, null=True, blank=True)
    # cost of this one call (settles the day row of platform_ai_usage, also after a crash)
    usage = _fk("platform_core.AiUsage", null=True)
    reserved_amount = _money(null=True)
    charged_amount = _money(null=True)
    input_tokens = models.BigIntegerField(null=True, blank=True)
    output_tokens = models.BigIntegerField(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    text_deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(db_default=Now())
    updated_at = models.DateTimeField(db_default=Now())
    row_version = models.BigIntegerField(db_default=1)

    class Meta:
        db_table = "platform_ai_request"
        constraints = [
            status_check("ai_request", "state", AiRequestState.values),
            CheckConstraint(
                condition=(
                    Q(state=R.REFUSED)
                    & Q(refusal_reason__isnull=False)
                    & in_values("refusal_reason", AiRefusalReason.values)
                )
                | (~Q(state=R.REFUSED) & Q(refusal_reason__isnull=True)),
                name="ck_ai_request_refusal_reason",
            ),
            CheckConstraint(
                condition=(
                    Q(state=R.FAILED) & Q(error_code__isnull=False) & Q(error_code__regex=ERROR_CODE_PATTERN)
                )
                | (~Q(state=R.FAILED) & Q(error_code__isnull=True)),
                name="ck_ai_request_error_code",
            ),
            CheckConstraint(
                condition=(in_values("state", AI_REQUEST_TERMINAL) & Q(finished_at__isnull=False))
                | (~in_values("state", AI_REQUEST_TERMINAL) & Q(finished_at__isnull=True)),
                name="ck_ai_request_finished",
            ),
            CheckConstraint(condition=trimmed_nonempty("policy_version"), name="ck_ai_request_policy"),
            CheckConstraint(
                condition=Q(provider_key__isnull=True) | Q(provider_key__regex=SYSTEM_KEY_PATTERN),
                name="ck_ai_request_provider_key",
            ),
            CheckConstraint(
                condition=Q(model_ref__isnull=True) | Q(model_ref__regex=MODEL_REF_PATTERN),
                name="ck_ai_request_model_ref",
            ),
            # P11-INV-17: the user has seen and confirmed the exact text of every question that is sent
            CheckConstraint(
                condition=~in_values("state", [R.QUEUED, R.RUNNING, R.ANSWERED])
                | Q(confirmed_at__isnull=False),
                name="ck_ai_request_confirmed_first",
            ),
            # P11-INV-18: nothing is sent without a provider, the exact text and a reserved upper bound
            CheckConstraint(
                condition=~in_values("state", [R.RUNNING, R.ANSWERED])
                | Q(
                    started_at__isnull=False,
                    provider_key__isnull=False,
                    usage__isnull=False,
                    reserved_amount__isnull=False,
                    reserved_amount__gt=0,
                ),
                name="ck_ai_request_started",
            ),
            CheckConstraint(
                condition=Q(text_deleted_at__isnull=False)
                | ~in_values("state", [R.NEEDS_CONFIRMATION, R.QUEUED, R.RUNNING, R.ANSWERED])
                | Q(question_ciphertext__isnull=False, outbound_question_ciphertext__isnull=False),
                name="ck_ai_request_question",
            ),
            CheckConstraint(
                condition=(
                    Q(state=R.ANSWERED)
                    & (Q(answer_ciphertext__isnull=False) | Q(text_deleted_at__isnull=False))
                )
                | (~Q(state=R.ANSWERED) & Q(answer_ciphertext__isnull=True)),
                name="ck_ai_request_answer",
            ),
            CheckConstraint(condition=_all_null(*AI_TEXTS) | ~Q(key_ref=""), name="ck_ai_request_key_ref"),
            CheckConstraint(
                condition=Q(text_deleted_at__isnull=True)
                | (_all_null(*AI_TEXTS) & in_values("state", AI_REQUEST_TERMINAL)),
                name="ck_ai_request_text_deleted",
            ),
            CheckConstraint(
                condition=(Q(reserved_amount__isnull=True) | Q(reserved_amount__gte=0))
                & (Q(charged_amount__isnull=True) | Q(charged_amount__gte=0))
                & (Q(input_tokens__isnull=True) | Q(input_tokens__gte=0))
                & (Q(output_tokens__isnull=True) | Q(output_tokens__gte=0)),
                name="ck_ai_request_cost_nonneg",
            ),
            _row_version("ai_request"),
        ]
        indexes = [
            models.Index(fields=["conversation", "created_at"], name="ix_aireq_conversation"),
            models.Index(fields=["state", "created_at"], name="ix_aireq_state"),
            models.Index(fields=["created_at"], name="ix_aireq_created_at"),
            models.Index(fields=["usage"], name="ix_aireq_usage"),
        ]

    def __str__(self) -> str:
        return f"{self.id} [{self.state}]"


class ToolOutcome(models.TextChoices):
    RETURNED = "RETURNED", "Returned"
    DENIED = "DENIED", "Denied"
    INVALID_ARGUMENTS = "INVALID_ARGUMENTS", "Invalid arguments"
    FAILED = "FAILED", "Failed"
    TIMEOUT = "TIMEOUT", "Timeout"


class AiToolCall(models.Model):
    """Append-only: which tool, which permission, how many records, which **field names** were sent."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request = _fk("platform_core.AiRequest")
    call_no = models.IntegerField()
    tool_key = models.CharField(max_length=32, choices=AiTool.choices)
    outcome = models.CharField(max_length=20, choices=ToolOutcome.choices)
    permission_checked = models.CharField(max_length=120)
    record_count = models.IntegerField(db_default=0)
    fields_sent = models.JSONField(default=list)
    pseudonym_count = models.IntegerField(db_default=0)
    fields_withheld = models.IntegerField(db_default=0)
    started_at = models.DateTimeField()
    duration_ms = models.IntegerField()

    class Meta:
        db_table = "platform_ai_tool_call"
        constraints = [
            UniqueConstraint(fields=["request", "call_no"], name="uq_ai_tool_call_no"),
            CheckConstraint(condition=Q(call_no__gte=1), name="ck_ai_tool_call_no_pos"),
            status_check("ai_tool_call", "tool_key", AiTool.values),
            status_check("ai_tool_call", "outcome", ToolOutcome.values),
            CheckConstraint(
                condition=Q(permission_checked__regex=PERMISSION_PATTERN), name="ck_ai_tool_call_permission"
            ),
            CheckConstraint(condition=_json_array("fields_sent"), name="ck_ai_tool_call_fields_array"),
            CheckConstraint(
                condition=Q(
                    record_count__gte=0, pseudonym_count__gte=0, fields_withheld__gte=0, duration_ms__gte=0
                ),
                name="ck_ai_tool_call_counts_nonneg",
            ),
            CheckConstraint(
                condition=Q(outcome=ToolOutcome.RETURNED)
                | Q(record_count=0, pseudonym_count=0, fields_sent=[]),
                name="ck_ai_tool_call_nothing_sent",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.request_id} #{self.call_no} {self.tool_key}"


class AiSourceReference(models.Model):
    """Append-only source of an answer: id and revision of a record that a tool of this request returned."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request = _fk("platform_core.AiRequest")
    source_no = models.IntegerField()
    tool_call = _fk("platform_core.AiToolCall")  # its tool_key is the contract ``tool_key``
    entity_type = models.CharField(max_length=64)
    entity_id = models.UUIDField()
    revision = models.CharField(max_length=64, null=True, blank=True)
    as_of = models.DateTimeField()
    stale = models.BooleanField()

    class Meta:
        db_table = "platform_ai_source_reference"
        constraints = [
            UniqueConstraint(fields=["request", "source_no"], name="uq_ai_source_reference_no"),
            CheckConstraint(condition=Q(source_no__gte=1), name="ck_ai_source_reference_no_pos"),
            CheckConstraint(
                condition=Q(entity_type__regex=SOURCE_TYPE_PATTERN), name="ck_ai_source_reference_type"
            ),
            CheckConstraint(
                condition=Q(revision__isnull=True) | Q(revision__regex=SOURCE_REVISION_PATTERN),
                name="ck_ai_source_reference_revision",
            ),
        ]
        indexes = [models.Index(fields=["tool_call"], name="ix_aisrc_tool_call")]

    def __str__(self) -> str:
        return f"{self.request_id} [{self.source_no}]"


class AiPseudonym(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request = _fk("platform_core.AiRequest")
    placeholder = models.CharField(max_length=41)
    customer = _fk("platform_core.Customer", null=True)
    brand = _fk("platform_core.CustomerBrand", null=True)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "platform_ai_pseudonym"
        constraints = [
            UniqueConstraint(fields=["request", "placeholder"], name="uq_ai_pseudonym_placeholder"),
            UniqueConstraint(
                fields=["request", "customer"],
                condition=Q(customer__isnull=False),
                name="uq_ai_pseudonym_customer",
            ),
            UniqueConstraint(
                fields=["request", "brand"], condition=Q(brand__isnull=False), name="uq_ai_pseudonym_brand"
            ),
            CheckConstraint(
                condition=Q(placeholder__regex=PLACEHOLDER_PATTERN), name="ck_ai_pseudonym_placeholder"
            ),
            CheckConstraint(
                condition=Q(placeholder__startswith="CUSTOMER_", customer__isnull=False, brand__isnull=True)
                | Q(placeholder__startswith="BRAND_", customer__isnull=True, brand__isnull=False),
                name="ck_ai_pseudonym_target",
            ),
        ]
        indexes = [
            models.Index(fields=["customer"], name="ix_aipsn_customer"),
            models.Index(fields=["brand"], name="ix_aipsn_brand"),
        ]

    def __str__(self) -> str:
        return self.placeholder


class ToolPermissionStatus(models.TextChoices):
    PROPOSED = "PROPOSED", "Proposed"
    ACTIVE = "ACTIVE", "Active"
    REJECTED = "REJECTED", "Rejected"
    REVOKED = "REVOKED", "Revoked"


T = ToolPermissionStatus


class AiToolPermission(models.Model):
    """Narrows only: the user still needs his own right to the source record. Installed empty."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tool_key = models.CharField(max_length=32, choices=AiTool.choices)
    role = _fk("platform_core.Role")
    max_security_class = models.CharField(max_length=2)
    status = models.CharField(max_length=8, choices=T.choices, db_default=T.PROPOSED)
    reason = models.CharField(max_length=500)
    proposed_by = _user_fk(null=False)
    proposed_at = models.DateTimeField(db_default=Now())
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    revoked_by = _user_fk()
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(db_default=Now())
    updated_at = models.DateTimeField(db_default=Now())
    row_version = models.BigIntegerField(db_default=1)

    class Meta:
        db_table = "platform_ai_tool_permission"
        constraints = [
            UniqueConstraint(
                fields=["tool_key", "role"], condition=Q(status=T.ACTIVE), name="uq_ai_tool_permission_active"
            ),
            status_check("ai_tool_permission", "tool_key", AiTool.values),
            status_check("ai_tool_permission", "status", T.values),
            # S3 (personal / financial) can never be granted (P11-INV-06)
            status_check("ai_tool_permission", "max_security_class", ["S0", "S1", "S2"]),
            CheckConstraint(
                condition=~Q(status=T.ACTIVE) | in_values("tool_key", APPROVED_TOOLS),
                name="ck_ai_tool_permission_approved_data",
            ),
            reason_check("ai_tool_permission"),
            pair_check("ai_tool_permission", "decided_pair", "decided_by", "decided_at"),
            pair_check("ai_tool_permission", "revoked_pair", "revoked_by", "revoked_at"),
            CheckConstraint(
                condition=(Q(status=T.PROPOSED) & Q(decided_at__isnull=True))
                | (~Q(status=T.PROPOSED) & Q(decided_at__isnull=False) & ~Q(decided_by=F("proposed_by"))),
                name="ck_ai_tool_permission_decided_by_other",
            ),
            CheckConstraint(
                condition=(Q(status=T.REVOKED) & Q(revoked_at__isnull=False))
                | (~Q(status=T.REVOKED) & Q(revoked_at__isnull=True)),
                name="ck_ai_tool_permission_revoked",
            ),
            _row_version("ai_tool_permission"),
        ]
        indexes = [
            models.Index(fields=["role"], name="ix_aitp_role"),
            models.Index(fields=["proposed_by"], name="ix_aitp_proposed_by"),
            models.Index(fields=["decided_by"], name="ix_aitp_decided_by"),
            models.Index(fields=["revoked_by"], name="ix_aitp_revoked_by"),
        ]

    def __str__(self) -> str:
        return f"{self.tool_key} {self.role_id} [{self.status}]"


class ProposalStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    DISMISSED = "DISMISSED", "Dismissed"


class AiActionProposal(models.Model):
    """A note for a person: a text and a page number. There is no target record, command or payload column."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request = _fk("platform_core.AiRequest")
    text_ciphertext = models.BinaryField(null=True, blank=True)
    key_ref = models.CharField(max_length=64, blank=True, db_default="")
    target_page = models.SmallIntegerField(null=True, blank=True)
    status = models.CharField(max_length=9, choices=ProposalStatus.choices, db_default=ProposalStatus.OPEN)
    text_deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(db_default=Now())
    updated_at = models.DateTimeField(db_default=Now())
    row_version = models.BigIntegerField(db_default=1)

    class Meta:
        db_table = "platform_ai_action_proposal"
        constraints = [
            status_check("ai_action_proposal", "status", ProposalStatus.values),
            CheckConstraint(
                condition=Q(target_page__isnull=True) | Q(target_page__gte=1, target_page__lte=52),
                name="ck_ai_action_proposal_page",
            ),
            CheckConstraint(
                condition=(
                    Q(text_ciphertext__isnull=False) & Q(text_deleted_at__isnull=True) & ~Q(key_ref="")
                )
                | Q(text_ciphertext__isnull=True, text_deleted_at__isnull=False),
                name="ck_ai_action_proposal_text",
            ),
            _row_version("ai_action_proposal"),
        ]
        indexes = [models.Index(fields=["request"], name="ix_aiprop_request")]

    def __str__(self) -> str:
        return f"{self.id} [{self.status}]"


class AiUsage(models.Model):
    """Use per day, provider and currency; a reservation above the ceiling is refused (trigger)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    day = models.DateField()
    provider_key = models.CharField(max_length=64)
    currency = models.CharField(max_length=3)
    budget = _fk("platform_core.AiBudget")  # the version applied last
    period_started_on = models.DateField()  # first day of the budget period this day belongs to
    request_count = models.IntegerField(db_default=0)
    refused_count = models.IntegerField(db_default=0)
    failed_count = models.IntegerField(db_default=0)
    unreported_count = models.IntegerField(db_default=0)
    input_tokens = models.BigIntegerField(db_default=0)
    output_tokens = models.BigIntegerField(db_default=0)
    reserved_amount = models.DecimalField(max_digits=24, decimal_places=6, db_default=0)
    spent_amount = models.DecimalField(max_digits=24, decimal_places=6, db_default=0)
    created_at = models.DateTimeField(db_default=Now())
    updated_at = models.DateTimeField(db_default=Now())
    row_version = models.BigIntegerField(db_default=1)

    class Meta:
        db_table = "platform_ai_usage"
        constraints = [
            UniqueConstraint(fields=["day", "provider_key", "currency"], name="uq_ai_usage_day"),
            CheckConstraint(condition=Q(provider_key__regex=SYSTEM_KEY_PATTERN), name="ck_ai_usage_provider"),
            CheckConstraint(condition=Q(currency__regex=CURRENCY_PATTERN), name="ck_ai_usage_currency"),
            CheckConstraint(condition=Q(period_started_on__lte=F("day")), name="ck_ai_usage_period_start"),
            CheckConstraint(
                condition=Q(
                    request_count__gte=0,
                    refused_count__gte=0,
                    failed_count__gte=0,
                    unreported_count__gte=0,
                    input_tokens__gte=0,
                    output_tokens__gte=0,
                    reserved_amount__gte=0,
                    spent_amount__gte=0,
                ),
                name="ck_ai_usage_nonneg",
            ),
            _row_version("ai_usage"),
        ]
        indexes = [models.Index(fields=["budget"], name="ix_aiuse_budget")]

    def __str__(self) -> str:
        return f"{self.day} {self.provider_key} {self.currency}"
