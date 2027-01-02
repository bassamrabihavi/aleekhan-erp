"""Costing tables (PHASE_10 / 10.2): rate cards and revisions, material prices, estimates and quotes.

Design: docs/discovery/PHASE_10_DISCOVERY.md sections 5 to 7, docs/db/PHASE_10_TABLES.md. DEC-021 (c),
employer 2026-12-22: a labour rate is computed inside HR from the real pay of a skill group and names its
run (``hr_labour_rate_run``, INV-10-16); machine and overhead rates are entered, overhead per minute of
labour. P10-D9 (a): pay is the full cost to the employer. Set-up, waiting, tooling, packaging and fixed
cost: ``policy``. OPEN: P10-D2 .. D4. The tables hold no rate, price, margin or validity and decide no
costing rule. The rate of a small group, or of one that differs little from another, reveals pay: hiding it
is P10-D8 (``policy``, ``access``).

Guards of migration 1002: resource class kind of a card, no overlapping APPROVED / SUPERSEDED period per key,
decided content frozen, estimate lines only while the estimate is DRAFT and their exact sources, the total is
the sum of the lines, an issued quote never changes (INV-10-01 .. -06).
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint

from platform_core.engineering.models import _audit_indexes, _fk, _row_version, _user_fk
from platform_core.planning.common import CODE_PATTERN, decided_by_other, interval_check, status_check
from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import SHA256_PATTERN, min_length, trimmed_nonempty

from .common import (
    CreatedColumns,
    last_day_check,
    money,
    not_by,
    quantity,
    set_exactly_in,
    text_required_in,
    undecided_is_empty,
)


# ---------------------------------------------------------------------------------------- rates and prices
class RateKind(models.TextChoices):
    LABOUR = "LABOUR", "Labour (SKILL class, person-minute)"
    MACHINE = "MACHINE", "Machine (MACHINE_CLASS, machine-minute)"
    OVERHEAD = "OVERHEAD", "Overhead (named driver)"


class RateUnit(models.TextChoices):
    PER_PERSON_MINUTE = "PER_PERSON_MINUTE", "Per person-minute"
    PER_MACHINE_MINUTE = "PER_MACHINE_MINUTE", "Per machine-minute"
    PER_OVERHEAD_DRIVER_UNIT = "PER_OVERHEAD_DRIVER_UNIT", "Per unit of the overhead driver"


class RateCard(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=32)
    name_fa = models.CharField(max_length=128)
    kind = models.CharField(max_length=8, choices=RateKind.choices)
    rate_unit = models.CharField(max_length=24, choices=RateUnit.choices)
    resource_class = _fk("platform_core.ResourceClass", null=True)  # kind checked by trigger (1002)
    overhead_driver = models.CharField(max_length=128, null=True, blank=True)  # noqa: DJ001 - NULL = not one

    class Meta:
        db_table = "costing_rate_card"
        constraints = [
            UniqueConstraint(fields=["code"], name="uq_costing_rate_card_code"),
            # one card per class: otherwise two rates would be valid for one class and date (INV-10-02)
            UniqueConstraint(
                fields=["resource_class"],
                condition=Q(resource_class__isnull=False),
                name="uq_costing_rate_card_class",
            ),
            UniqueConstraint(  # the same for the overhead
                fields=["overhead_driver"],
                condition=Q(overhead_driver__isnull=False),
                name="uq_costing_rate_card_driver",
            ),
            CheckConstraint(condition=Q(code__regex=CODE_PATTERN), name="ck_costing_rate_card_code"),
            CheckConstraint(condition=trimmed_nonempty("name_fa"), name="ck_costing_rate_card_name"),
            status_check("costing_rate_card", "kind", RateKind.values),
            # INV-10-01: a person-minute never has a machine rate or the reverse
            CheckConstraint(
                condition=(
                    Q(
                        kind=RateKind.LABOUR,
                        rate_unit=RateUnit.PER_PERSON_MINUTE,
                        resource_class__isnull=False,
                        overhead_driver__isnull=True,
                    )
                )
                | Q(
                    kind=RateKind.MACHINE,
                    rate_unit=RateUnit.PER_MACHINE_MINUTE,
                    resource_class__isnull=False,
                    overhead_driver__isnull=True,
                )
                | (
                    Q(
                        kind=RateKind.OVERHEAD,
                        rate_unit=RateUnit.PER_OVERHEAD_DRIVER_UNIT,
                        resource_class__isnull=True,
                        overhead_driver__isnull=False,
                    )
                    & trimmed_nonempty("overhead_driver")
                ),
                name="ck_costing_rate_card_kind_shape",
            ),
            _row_version("costing_rate_card"),
        ]
        indexes = _audit_indexes("cstcard")


class PeriodStatus(models.TextChoices):
    PROPOSED = "PROPOSED", "Proposed"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    SUPERSEDED = "SUPERSEDED", "Superseded (ended by the next approved revision)"


PERIOD_DECIDED = [PeriodStatus.APPROVED, PeriodStatus.REJECTED, PeriodStatus.SUPERSEDED]


class PeriodRevision(AuditColumns):
    """Proposed amount with a start date (discovery 6.1). The content never changes after the proposal; the
    superseding revision ends it once: ``effective_to`` is set exactly when the row is SUPERSEDED."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    revision_no = models.IntegerField()
    amount_rial = money()
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=PeriodStatus.choices, db_default=PeriodStatus.PROPOSED)
    reason = models.TextField()
    proposed_by = _user_fk(null=False)
    decided_by = _user_fk()
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True, db_default="")

    class Meta:
        abstract = True


def period_constraints(stem: str) -> list[models.BaseConstraint]:
    return [
        CheckConstraint(condition=Q(revision_no__gte=1), name=f"ck_{stem}_no_pos"),
        CheckConstraint(condition=Q(amount_rial__gte=0), name=f"ck_{stem}_amount_nonneg"),
        interval_check(stem, "effective_from", "effective_to", end_nullable=True),
        status_check(stem, "status", PeriodStatus.values),
        CheckConstraint(condition=Q(min_length("reason", 1)), name=f"ck_{stem}_reason"),
        decided_by_other(stem, PERIOD_DECIDED, maker="proposed_by"),
        not_by(stem, "decided_by", "created_by"),
        undecided_is_empty(stem, [PeriodStatus.PROPOSED]),
        text_required_in(stem, "decision_note", PERIOD_DECIDED, "decision_note"),
        set_exactly_in(stem, "ended_superseded", [PeriodStatus.SUPERSEDED], "effective_to"),
        _row_version(stem),
    ]


def period_indexes(short: str) -> list[models.Index]:
    return [
        models.Index(fields=["proposed_by"], name=f"ix_{short}_proposed_by"),
        models.Index(fields=["decided_by"], name=f"ix_{short}_decided_by"),
        *_audit_indexes(short),
    ]


class RateRevision(PeriodRevision):
    """``labour_rate_run``: a LABOUR revision names a run of the class of its card, the others none (1002)."""

    card = _fk("platform_core.RateCard")
    labour_rate_run = _fk("platform_core.LabourRateRun", null=True)

    class Meta:
        db_table = "costing_rate_revision"
        constraints = [
            UniqueConstraint(fields=["card", "revision_no"], name="uq_costing_rate_revision_no"),
            *period_constraints("costing_rate_revision"),
        ]
        indexes = [
            models.Index(fields=["labour_rate_run"], name="ix_cstrate_labour_run"),
            *period_indexes("cstrate"),
        ]


class PriceBasis(models.TextChoices):
    LAST_PURCHASE = "LAST_PURCHASE", "Last purchase"
    SUPPLIER_QUOTATION = "SUPPLIER_QUOTATION", "Supplier quotation"
    AGREED_STANDARD = "AGREED_STANDARD", "Agreed standard"


class MaterialPriceRevision(PeriodRevision):
    material = _fk("platform_core.MaterialItem")
    uom = _fk("platform_core.MaterialUom")
    basis = models.CharField(max_length=20, choices=PriceBasis.choices)
    valid_until = models.DateField(null=True, blank=True)  # last day the price may be used
    supplier = _fk("platform_core.Supplier", null=True)

    class Meta:
        db_table = "costing_material_price_revision"
        constraints = [
            UniqueConstraint(
                fields=["material", "uom", "basis", "revision_no"],
                name="uq_costing_material_price_revision_no",
            ),
            status_check("costing_material_price_revision", "basis", PriceBasis.values),
            last_day_check("costing_material_price_revision", "effective_from", "valid_until"),
            *period_constraints("costing_material_price_revision"),
        ]
        indexes = [
            models.Index(fields=["uom"], name="ix_cstprice_uom"),
            models.Index(fields=["supplier"], name="ix_cstprice_supplier"),
            *period_indexes("cstprice"),
        ]


# ---------------------------------------------------------------------------------------- standard cost
class EstimateStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft (lines being written)"
    CALCULATED = "CALCULATED", "Calculated (immutable)"
    REVIEWED = "REVIEWED", "Reviewed"
    SUPERSEDED = "SUPERSEDED", "Superseded"


class Completeness(models.TextChoices):
    COMPLETE = "COMPLETE", "Every input known"
    INCOMPLETE = "INCOMPLETE", "At least one input missing (no total)"


ESTIMATE_CALCULATED = [EstimateStatus.CALCULATED, EstimateStatus.REVIEWED, EstimateStatus.SUPERSEDED]
ESTIMATE_REVIEWED = [EstimateStatus.REVIEWED, EstimateStatus.SUPERSEDED]


class Estimate(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    estimate_no = models.CharField(max_length=32)
    style_revision = _fk("platform_core.StyleRevision")
    bom_revision = _fk("platform_core.BomRevision")
    opc_revision = _fk("platform_core.OpcRevision")
    quantity = quantity()
    as_of = models.DateField()
    status = models.CharField(max_length=10, choices=EstimateStatus.choices, db_default=EstimateStatus.DRAFT)
    completeness = models.CharField(
        max_length=10, choices=Completeness.choices, db_default=Completeness.INCOMPLETE
    )
    input_hash = models.CharField(max_length=64, null=True, blank=True)  # noqa: DJ001 - NULL while DRAFT
    rule_version = models.CharField(max_length=64, null=True, blank=True)  # noqa: DJ001 - NULL while DRAFT
    total_amount_rial = money(null=True)
    reviewed_by = _user_fk()
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True, db_default="")
    # DEC-011 item 7: a line rests on an estimated time; NULL = calculated before 1011. Set by the database
    estimated_time = models.BooleanField(null=True, blank=True)

    class Meta:
        db_table = "costing_estimate"
        constraints = [
            UniqueConstraint(fields=["estimate_no"], name="uq_costing_estimate_no"),
            CheckConstraint(condition=trimmed_nonempty("estimate_no"), name="ck_costing_estimate_no"),
            CheckConstraint(condition=Q(quantity__gt=0), name="ck_costing_estimate_quantity_pos"),
            status_check("costing_estimate", "status", EstimateStatus.values),
            status_check("costing_estimate", "completeness", Completeness.values),
            # INV-10-06: an incomplete estimate has no total, a complete one always has
            CheckConstraint(
                condition=Q(completeness=Completeness.INCOMPLETE, total_amount_rial__isnull=True)
                | Q(completeness=Completeness.COMPLETE, total_amount_rial__isnull=False),
                name="ck_costing_estimate_total_iff_complete",
            ),
            CheckConstraint(
                condition=Q(total_amount_rial__isnull=True) | Q(total_amount_rial__gte=0),
                name="ck_costing_estimate_total_nonneg",
            ),
            CheckConstraint(
                condition=~Q(status=EstimateStatus.DRAFT) | Q(completeness=Completeness.INCOMPLETE),
                name="ck_costing_estimate_draft_incomplete",
            ),
            set_exactly_in(
                "costing_estimate", "calculated_inputs", ESTIMATE_CALCULATED, "input_hash", "rule_version"
            ),
            CheckConstraint(
                condition=Q(input_hash__isnull=True) | Q(input_hash__regex=SHA256_PATTERN),
                name="ck_costing_estimate_input_hash",
            ),
            CheckConstraint(
                condition=Q(rule_version__isnull=True) | trimmed_nonempty("rule_version"),
                name="ck_costing_estimate_rule_version",
            ),
            CheckConstraint(
                condition=~Q(status__in=ESTIMATE_REVIEWED) | Q(completeness=Completeness.COMPLETE),
                name="ck_costing_estimate_reviewed_complete",
            ),
            set_exactly_in(
                "costing_estimate", "reviewed_pair", ESTIMATE_REVIEWED, "reviewed_by", "reviewed_at"
            ),
            not_by("costing_estimate", "reviewed_by", "created_by"),
            text_required_in("costing_estimate", "review_note", ESTIMATE_REVIEWED, "review_note"),
            _row_version("costing_estimate"),
        ]
        indexes = [
            models.Index(fields=["style_revision", "as_of"], name="ix_cstest_style"),
            models.Index(fields=["bom_revision"], name="ix_cstest_bom"),
            models.Index(fields=["opc_revision"], name="ix_cstest_opc"),
            models.Index(fields=["reviewed_by"], name="ix_cstest_reviewed_by"),
            *_audit_indexes("cstest"),
        ]


class CostComponent(models.TextChoices):
    MATERIAL = "MATERIAL", "Material (gross BOM consumption)"
    LABOUR = "LABOUR", "Labour"
    MACHINE = "MACHINE", "Machine"
    SETUP_LABOUR = "SETUP_LABOUR", "Set-up labour"
    SETUP_MACHINE = "SETUP_MACHINE", "Set-up machine"
    TOOLING = "TOOLING", "Tooling"
    PACKAGING = "PACKAGING", "Packaging outside the BOM"
    FIXED_ORDER = "FIXED_ORDER", "Fixed cost of the order"
    OVERHEAD = "OVERHEAD", "Overhead"


class LineSourceKind(models.TextChoices):
    BOM_LINE = "BOM_LINE", "BOM line"
    TIME_STANDARD = "TIME_STANDARD", "Published time standard"
    OVERHEAD_DRIVER = "OVERHEAD_DRIVER", "Overhead driver"
    COMPONENT_POLICY = "COMPONENT_POLICY", "Component policy (DEC-021)"


class EstimateProblem(models.TextChoices):
    MATERIAL_PRICE_MISSING = "MATERIAL_PRICE_MISSING", "No approved material price"
    MATERIAL_PRICE_EXPIRED = "MATERIAL_PRICE_EXPIRED", "Material price expired"
    RATE_MISSING = "RATE_MISSING", "No approved rate"
    UOM_CONVERSION_MISSING = "UOM_CONVERSION_MISSING", "No approved unit conversion"
    TIME_STANDARD_MISSING = "TIME_STANDARD_MISSING", "No published time standard"
    BOM_INCOMPLETE = "BOM_INCOMPLETE", "BOM incomplete"
    COMPONENT_POLICY_MISSING = "COMPONENT_POLICY_MISSING", "No approved policy for the component"


# the source itself does not exist: only then may a line name no source (contract EstimateLine, REV-1010)
SOURCE_MISSING = [
    EstimateProblem.TIME_STANDARD_MISSING,
    EstimateProblem.COMPONENT_POLICY_MISSING,
    EstimateProblem.BOM_INCOMPLETE,
]
TIMED = [
    CostComponent.LABOUR,
    CostComponent.MACHINE,
    CostComponent.SETUP_LABOUR,
    CostComponent.SETUP_MACHINE,
]
RATED = [*TIMED, CostComponent.OVERHEAD]


class EstimateLine(CreatedColumns):
    """Append-only while the estimate is DRAFT. ``source_id`` names a row of the table of ``source_kind``; for
    OVERHEAD_DRIVER it is the rate card, with the number of the rate revision (1005)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    estimate = _fk("platform_core.Estimate")
    line_no = models.IntegerField()
    component = models.CharField(max_length=16, choices=CostComponent.choices)
    source_kind = models.CharField(max_length=16, choices=LineSourceKind.choices)
    source_id = models.UUIDField(null=True, blank=True)
    source_revision_no = models.IntegerField(null=True, blank=True)
    input_qty = quantity(null=True)
    input_unit = models.CharField(max_length=32)
    rate_revision = _fk("platform_core.RateRevision", null=True)
    price_revision = _fk("platform_core.MaterialPriceRevision", null=True)
    amount_rial = money(null=True)
    problem = models.CharField(  # noqa: DJ001 - NULL = no problem (contract)
        max_length=24, choices=EstimateProblem.choices, null=True, blank=True
    )
    estimated_time = models.BooleanField(null=True, blank=True)  # as of the estimate
    # of the estimate's OPC, also when its time is that of another style or missing; NULL = no time line, or
    # written before 1014
    opc_operation = _fk("platform_core.OpcOperation", null=True)
    # the approved group that lets a standard of another style stand in (DEC-011, item 6)
    style_time_group = _fk("platform_core.StyleTimeGroup", null=True)

    class Meta:
        db_table = "costing_estimate_line"
        constraints = [
            UniqueConstraint(fields=["estimate", "line_no"], name="uq_costing_estimate_line_no"),
            # one line per source and component: a repeated line counts a cost twice (NULL = no source)
            UniqueConstraint(
                fields=["estimate", "component", "source_kind", "source_id"],
                condition=Q(opc_operation__isnull=True),
                name="uq_costing_estimate_line_source",
            ),
            # two operations may take their time from the same standard of another style
            UniqueConstraint(
                fields=["estimate", "component", "opc_operation"],
                condition=Q(opc_operation__isnull=False),
                name="uq_costing_estimate_line_operation",
            ),
            CheckConstraint(
                condition=(Q(opc_operation__isnull=True) | Q(source_kind=LineSourceKind.TIME_STANDARD))
                & (
                    Q(style_time_group__isnull=True) | Q(opc_operation__isnull=False, source_id__isnull=False)
                ),
                name="ck_costing_estimate_line_operation",
            ),
            CheckConstraint(condition=Q(line_no__gte=1), name="ck_costing_estimate_line_no_pos"),
            status_check("costing_estimate_line", "component", CostComponent.values),
            status_check("costing_estimate_line", "source_kind", LineSourceKind.values),
            CheckConstraint(
                condition=Q(problem__isnull=True) | Q(problem__in=EstimateProblem.values),
                name="ck_costing_estimate_line_problem",
            ),
            # INV-10-06
            CheckConstraint(
                condition=Q(amount_rial__isnull=True, problem__isnull=False)
                | Q(amount_rial__isnull=False, problem__isnull=True),
                name="ck_costing_estimate_line_amount_iff_no_problem",
            ),
            CheckConstraint(
                condition=Q(amount_rial__isnull=True) | Q(amount_rial__gte=0),
                name="ck_costing_estimate_line_amount_nonneg",
            ),
            CheckConstraint(
                condition=Q(
                    source_id__isnull=False, source_revision_no__isnull=False, source_revision_no__gte=1
                )
                | Q(
                    source_id__isnull=True,
                    source_revision_no__isnull=True,
                    problem__isnull=False,
                    problem__in=SOURCE_MISSING,
                )
                | Q(  # no overhead rate in force: there is no card revision to name
                    source_id__isnull=True,
                    source_revision_no__isnull=True,
                    source_kind=LineSourceKind.OVERHEAD_DRIVER,
                    problem__isnull=False,
                    problem=EstimateProblem.RATE_MISSING,
                ),
                name="ck_costing_estimate_line_source",
            ),
            CheckConstraint(
                condition=Q(input_qty__isnull=True) | Q(input_qty__gte=0),
                name="ck_costing_estimate_line_qty_nonneg",
            ),
            CheckConstraint(
                condition=~Q(component=CostComponent.MATERIAL)
                | Q(estimated_time__isnull=True)
                | Q(estimated_time=False),
                name="ck_costing_estimate_line_material_time",
            ),
            CheckConstraint(
                condition=trimmed_nonempty("input_unit"), name="ck_costing_estimate_line_input_unit"
            ),
            # INV-10-03: an amount names its quantity and exactly one rate or price revision
            CheckConstraint(
                condition=Q(amount_rial__isnull=True)
                | Q(input_qty__isnull=False, rate_revision__isnull=False, price_revision__isnull=True)
                | Q(input_qty__isnull=False, rate_revision__isnull=True, price_revision__isnull=False),
                name="ck_costing_estimate_line_amount_inputs",
            ),
            # INV-10-01: material has a price, never a rate; labour / machine / overhead the reverse
            CheckConstraint(
                condition=(~Q(component=CostComponent.MATERIAL) | Q(rate_revision__isnull=True))
                & (~Q(component__in=RATED) | Q(price_revision__isnull=True)),
                name="ck_costing_estimate_line_component_input",
            ),
            CheckConstraint(
                condition=(~Q(component=CostComponent.MATERIAL) | Q(source_kind=LineSourceKind.BOM_LINE))
                & (~Q(component__in=TIMED) | Q(source_kind=LineSourceKind.TIME_STANDARD))
                & (~Q(component=CostComponent.OVERHEAD) | Q(source_kind=LineSourceKind.OVERHEAD_DRIVER)),
                name="ck_costing_estimate_line_component_source",
            ),
            CheckConstraint(
                condition=Q(problem__isnull=True)
                | (
                    (~Q(problem=EstimateProblem.RATE_MISSING) | Q(rate_revision__isnull=True))
                    & (~Q(problem=EstimateProblem.MATERIAL_PRICE_MISSING) | Q(price_revision__isnull=True))
                    & (~Q(problem=EstimateProblem.MATERIAL_PRICE_EXPIRED) | Q(price_revision__isnull=False))
                ),
                name="ck_costing_estimate_line_problem_input",
            ),
        ]
        indexes = [
            models.Index(fields=["rate_revision"], name="ix_cstline_rate"),
            models.Index(fields=["price_revision"], name="ix_cstline_price"),
            models.Index(fields=["source_kind", "source_id"], name="ix_cstline_source"),
            models.Index(fields=["created_by"], name="ix_cstline_created_by"),
            models.Index(fields=["opc_operation"], name="ix_cstline_operation"),
            models.Index(fields=["style_time_group"], name="ix_cstline_time_group"),
        ]


# ---------------------------------------------------------------------------------------- quotes
class Quote(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quote_no = models.CharField(max_length=32)
    customer = _fk("platform_core.Customer")

    class Meta:
        db_table = "costing_quote"
        constraints = [
            UniqueConstraint(fields=["quote_no"], name="uq_costing_quote_no"),
            CheckConstraint(condition=trimmed_nonempty("quote_no"), name="ck_costing_quote_no"),
            _row_version("costing_quote"),
        ]
        indexes = [
            models.Index(fields=["customer"], name="ix_cstquote_customer"),
            *_audit_indexes("cstquote"),
        ]


class QuoteStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    REVIEWED = "REVIEWED", "Reviewed"
    ISSUED = "ISSUED", "Issued (immutable)"
    EXPIRED = "EXPIRED", "Expired"
    REVISED = "REVISED", "Replaced by a newer issued revision"
    WITHDRAWN = "WITHDRAWN", "Withdrawn"


QUOTE_CLOSED = [QuoteStatus.EXPIRED, QuoteStatus.REVISED, QuoteStatus.WITHDRAWN]
QUOTE_ISSUED = [QuoteStatus.ISSUED, *QUOTE_CLOSED]
QUOTE_REVIEWED = [QuoteStatus.REVIEWED, *QUOTE_ISSUED]


class QuoteRevision(AuditColumns):
    """``margin_amount_rial`` = price minus unit cost, may be negative; NULL while the cost is unknown.
    ``margin_basis`` and the notes are free text that may quote money: never put them in audit values."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quote = _fk("platform_core.Quote")
    revision_no = models.IntegerField()
    estimate = _fk("platform_core.Estimate")
    unit_price_rial = money()
    margin_amount_rial = money(null=True)
    margin_basis = models.TextField()
    valid_until = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=QuoteStatus.choices, db_default=QuoteStatus.DRAFT)
    created_by = _user_fk(null=False)
    reviewed_by = _user_fk()
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True, db_default="")
    issued_by = _user_fk()
    issued_at = models.DateTimeField(null=True, blank=True)
    issue_note = models.TextField(blank=True, db_default="")
    closed_at = models.DateTimeField(null=True, blank=True)
    close_reason = models.TextField(blank=True, db_default="")

    class Meta:
        db_table = "costing_quote_revision"
        constraints = [
            UniqueConstraint(fields=["quote", "revision_no"], name="uq_costing_quote_revision_no"),
            UniqueConstraint(
                fields=["quote"],
                condition=Q(status=QuoteStatus.ISSUED),
                name="uq_costing_quote_revision_one_issued",
            ),
            CheckConstraint(condition=Q(revision_no__gte=1), name="ck_costing_quote_revision_no_pos"),
            CheckConstraint(
                condition=Q(unit_price_rial__gte=0), name="ck_costing_quote_revision_price_nonneg"
            ),
            CheckConstraint(
                condition=Q(min_length("margin_basis", 1)), name="ck_costing_quote_revision_margin_basis"
            ),
            status_check("costing_quote_revision", "status", QuoteStatus.values),
            CheckConstraint(
                condition=Q(status=QuoteStatus.DRAFT) | Q(margin_amount_rial__isnull=False),
                name="ck_costing_quote_revision_margin_known",
            ),
            CheckConstraint(
                condition=~Q(status__in=QUOTE_ISSUED) | Q(valid_until__isnull=False),
                name="ck_costing_quote_revision_validity",
            ),
            set_exactly_in(
                "costing_quote_revision", "reviewed_pair", QUOTE_REVIEWED, "reviewed_by", "reviewed_at"
            ),
            set_exactly_in("costing_quote_revision", "issued_pair", QUOTE_ISSUED, "issued_by", "issued_at"),
            set_exactly_in("costing_quote_revision", "closed", QUOTE_CLOSED, "closed_at"),
            # maker != checker: the author never reviews or issues
            not_by("costing_quote_revision", "reviewed_by", "created_by"),
            CheckConstraint(
                condition=Q(issued_by__isnull=True) | ~Q(issued_by=F("created_by")),
                name="ck_costing_quote_revision_issued_by_other",
            ),
            text_required_in("costing_quote_revision", "issue_note", QUOTE_ISSUED, "issue_note"),
            text_required_in(
                "costing_quote_revision", "withdraw_reason", [QuoteStatus.WITHDRAWN], "close_reason"
            ),
            _row_version("costing_quote_revision"),
        ]
        indexes = [
            models.Index(fields=["estimate"], name="ix_cstqrev_estimate"),
            models.Index(fields=["reviewed_by"], name="ix_cstqrev_reviewed_by"),
            models.Index(fields=["issued_by"], name="ix_cstqrev_issued_by"),
            *_audit_indexes("cstqrev"),
        ]
