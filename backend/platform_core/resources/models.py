"""Resources tables (PHASE_05 / 05.2): line instances, working calendars and their revisions with shifts,
breaks,
week pattern, crew rotation and exceptions.

Design: docs/discovery/DATA_TABLE.md "PHASE_05 / 05.1 additions" section 3, STATE_TRANSITIONS.md 8.2,
docs/db/ERD.md
section 10. Decisions (DEC-068 default 2026-12-19, APPROVED by the employer): DEC-013 (a) / DEC-034 (a) -
the calendar is
approved data entered by the factory, N shifts and crew rotation as rows; **nothing is seeded** (no shift
time,
break, holiday, crew or line). A calendar revision is approved by a second person (CHECK + 0047); its content
is
frozen after DRAFT (trigger ``phase04_child_of_draft`` on every child). One APPROVED revision per calendar and
date
(EXCLUDE on ``daterange(valid_from, valid_to)``, 0047). No capacity column on a line (C-154).
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint
from django.db.models.functions import Now

from platform_core.engineering.models import (
    RevisionStatus,
    ToolRevision,
    _audit_indexes,
    _fk,
    _row_version,
    _user_fk,
    revision_indexes,
)
from platform_core.planning.common import (
    CODE_PATTERN,
    CREW_PATTERN,
    SHIFT_CODE_PATTERN,
    decided_by_other,
    interval_check,
    status_check,
)
from platform_core.product_identity.models import AuditColumns
from platform_core.schema_common import min_length, trimmed_nonempty

TEHRAN = "Asia/Tehran"


class LineStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    INACTIVE = "INACTIVE", "Inactive"


class LineInstance(AuditColumns):
    """A production line as a planning resource group. ``org_unit`` (optional, unit type LINE) is the record
    scope
    of the ``line_supervisor`` role (matrix v5.0, PHASE_01 ``ORG_UNIT`` scope)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=32)
    title_fa = models.CharField(max_length=200)
    calendar = _fk("platform_core.ResourceCalendar", null=True)
    org_unit = _fk("platform_core.OrgUnit", null=True)
    status = models.CharField(max_length=8, choices=LineStatus.choices, db_default=LineStatus.ACTIVE)

    class Meta:
        db_table = "resource_line"
        constraints = [
            UniqueConstraint(fields=["code"], name="uq_resource_line_code"),
            CheckConstraint(condition=Q(code__regex=CODE_PATTERN), name="ck_resource_line_code"),
            CheckConstraint(condition=trimmed_nonempty("title_fa"), name="ck_resource_line_title"),
            status_check("resource_line", "status", LineStatus.values),
            _row_version("resource_line"),
        ]
        indexes = [
            models.Index(fields=["calendar"], name="ix_rlin_calendar"),
            models.Index(fields=["org_unit"], name="ix_rlin_org_unit"),
            *_audit_indexes("rlin"),
        ]

    def __str__(self) -> str:
        return self.code


class LineProductType(models.Model):
    """Product classes (types) a line can make (link table, no capacity figure)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    line = _fk("platform_core.LineInstance")
    product_class = _fk("platform_core.ProductClass")
    created_at = models.DateTimeField(db_default=Now())
    created_by = _user_fk()

    class Meta:
        db_table = "resource_line_product_type"
        constraints = [
            UniqueConstraint(fields=["line", "product_class"], name="uq_resource_line_product_type"),
        ]
        indexes = [
            models.Index(fields=["product_class"], name="ix_rlpt_product_class"),
            models.Index(fields=["created_by"], name="ix_rlpt_created_by"),
        ]

    def __str__(self) -> str:
        return f"{self.line_id} -> {self.product_class_id}"


class CalendarScope(models.TextChoices):
    FACTORY = "FACTORY", "Factory"
    LINE = "LINE", "Line"
    CREW = "CREW", "Crew"


class ResourceCalendar(AuditColumns):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=32)
    title_fa = models.CharField(max_length=200)
    scope_kind = models.CharField(max_length=8, choices=CalendarScope.choices)

    class Meta:
        db_table = "resource_calendar"
        constraints = [
            UniqueConstraint(fields=["code"], name="uq_resource_calendar_code"),
            CheckConstraint(condition=Q(code__regex=CODE_PATTERN), name="ck_resource_calendar_code"),
            CheckConstraint(condition=trimmed_nonempty("title_fa"), name="ck_resource_calendar_title"),
            status_check("resource_calendar", "scope_kind", CalendarScope.values),
            _row_version("resource_calendar"),
        ]
        indexes = _audit_indexes("rcal")

    def __str__(self) -> str:
        return self.code


CALENDAR_DECIDED = [RevisionStatus.APPROVED, RevisionStatus.SUPERSEDED, RevisionStatus.REJECTED]


class CalendarRevision(ToolRevision):
    """One revision of a calendar's content, valid on ``[valid_from, valid_to)`` (``valid_to`` NULL =
    open)."""

    calendar = _fk("platform_core.ResourceCalendar")
    time_zone = models.CharField(max_length=32, db_default=TEHRAN)
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)
    rotation_cycle_days = models.SmallIntegerField(null=True, blank=True)  # NULL = shifts do not rotate

    class Meta:
        db_table = "resource_calendar_revision"
        constraints = [
            UniqueConstraint(fields=["calendar", "revision_no"], name="uq_resource_calendar_revision_no"),
            CheckConstraint(condition=Q(revision_no__gte=1), name="ck_resource_calendar_revision_no_pos"),
            status_check("resource_calendar_revision", "status", RevisionStatus.values),
            CheckConstraint(
                condition=~Q(parent_revision=F("id")), name="ck_resource_calendar_revision_not_own_parent"
            ),
            CheckConstraint(
                condition=Q(revision_no=1) | Q(min_length("change_reason", 3)),
                name="ck_resource_calendar_revision_change_reason",
            ),
            CheckConstraint(
                condition=Q(status=RevisionStatus.DRAFT)
                | Q(submitted_by__isnull=False, submitted_at__isnull=False),
                name="ck_resource_calendar_revision_submitted_pair",
            ),
            decided_by_other("resource_calendar_revision", CALENDAR_DECIDED),
            CheckConstraint(
                condition=~Q(status=RevisionStatus.REJECTED) | Q(min_length("decision_reason", 3)),
                name="ck_resource_calendar_revision_rejected_reason",
            ),
            # OpenAPI CalendarRevision.time_zone enum; local wall time is materialised to UTC with tzdata
            # (C-160)
            CheckConstraint(condition=Q(time_zone=TEHRAN), name="ck_resource_calendar_revision_time_zone"),
            interval_check("resource_calendar_revision", "valid_from", "valid_to", end_nullable=True),
            CheckConstraint(
                condition=Q(rotation_cycle_days__isnull=True)
                | Q(rotation_cycle_days__gte=1, rotation_cycle_days__lte=366),
                name="ck_resource_calendar_revision_cycle",
            ),
            _row_version("resource_calendar_revision"),
        ]
        indexes = [
            models.Index(fields=["calendar", "status"], name="ix_rcrev_calendar"),
            *revision_indexes("rcrev"),
        ]


class CalendarShift(AuditColumns):
    """A shift in local wall time; ``crosses_midnight`` = the shift ends on the next day."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    calendar_revision = _fk("platform_core.CalendarRevision")
    shift_code = models.CharField(max_length=16)
    title_fa = models.CharField(max_length=100)
    start_local = models.TimeField()
    end_local = models.TimeField()
    crosses_midnight = models.BooleanField(db_default=False)

    class Meta:
        db_table = "resource_calendar_shift"
        constraints = [
            UniqueConstraint(
                fields=["calendar_revision", "shift_code"], name="uq_resource_calendar_shift_code"
            ),
            CheckConstraint(
                condition=Q(shift_code__regex=SHIFT_CODE_PATTERN), name="ck_resource_calendar_shift_code"
            ),
            CheckConstraint(condition=trimmed_nonempty("title_fa"), name="ck_resource_calendar_shift_title"),
            # same-day shift: start < end; a shift crossing midnight ends earlier on the clock than it starts
            CheckConstraint(
                condition=Q(crosses_midnight=False, start_local__lt=F("end_local"))
                | Q(crosses_midnight=True, end_local__lt=F("start_local")),
                name="ck_resource_calendar_shift_window",
            ),
            _row_version("resource_calendar_shift"),
        ]
        indexes = _audit_indexes("rcsh")


class CalendarBreak(AuditColumns):
    """A break inside its shift (trigger 0047). ``counts_as_work`` NULL = not decided -> excluded
    (DEC-013)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    calendar_revision = _fk("platform_core.CalendarRevision")
    shift = _fk("platform_core.CalendarShift")
    start_local = models.TimeField()
    end_local = models.TimeField()
    counts_as_work = models.BooleanField(null=True, blank=True)

    class Meta:
        db_table = "resource_calendar_break"
        constraints = [
            UniqueConstraint(fields=["shift", "start_local"], name="uq_resource_calendar_break_start"),
            CheckConstraint(
                condition=~Q(start_local=F("end_local")), name="ck_resource_calendar_break_not_empty"
            ),
            _row_version("resource_calendar_break"),
        ]
        indexes = [
            models.Index(fields=["calendar_revision"], name="ix_rcbr_revision"),
            *_audit_indexes("rcbr"),
        ]


class CalendarWeekDay(AuditColumns):
    """ISO weekday -> shift (one row per worked shift; a weekday without rows is not worked)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    calendar_revision = _fk("platform_core.CalendarRevision")
    iso_weekday = models.SmallIntegerField()
    shift = _fk("platform_core.CalendarShift")

    class Meta:
        db_table = "resource_calendar_week_day"
        constraints = [
            UniqueConstraint(
                fields=["calendar_revision", "iso_weekday", "shift"], name="uq_resource_calendar_week_day"
            ),
            CheckConstraint(
                condition=Q(iso_weekday__gte=1, iso_weekday__lte=7), name="ck_resource_calendar_week_day_iso"
            ),
            _row_version("resource_calendar_week_day"),
        ]
        indexes = [
            models.Index(fields=["shift"], name="ix_rcwd_shift"),
            *_audit_indexes("rcwd"),
        ]


class CalendarRotationDay(AuditColumns):
    """Crew rotation (DEC-034 (a)): crew -> shift on cycle day n (``shift`` NULL = off)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    calendar_revision = _fk("platform_core.CalendarRevision")
    crew_code = models.CharField(max_length=16)
    cycle_day = models.SmallIntegerField()
    shift = _fk("platform_core.CalendarShift", null=True)

    class Meta:
        db_table = "resource_calendar_rotation_day"
        constraints = [
            UniqueConstraint(
                fields=["calendar_revision", "crew_code", "cycle_day"],
                name="uq_resource_calendar_rotation_day",
            ),
            CheckConstraint(
                condition=Q(crew_code__regex=CREW_PATTERN), name="ck_resource_calendar_rotation_crew"
            ),
            CheckConstraint(
                condition=Q(cycle_day__gte=1, cycle_day__lte=366), name="ck_resource_calendar_rotation_day_no"
            ),
            _row_version("resource_calendar_rotation_day"),
        ]
        indexes = [
            models.Index(fields=["shift"], name="ix_rcrot_shift"),
            *_audit_indexes("rcrot"),
        ]


class ExceptionKind(models.TextChoices):
    HOLIDAY = "HOLIDAY", "Holiday"
    CLOSURE = "CLOSURE", "Closure"
    SHORT_DAY = "SHORT_DAY", "Short day"
    EXTRA_DAY = "EXTRA_DAY", "Extra working day"


class CalendarException(AuditColumns):
    """A dated exception; ``shift`` NULL = the whole day. No holiday list is seeded (DEC-013 (a))."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    calendar_revision = _fk("platform_core.CalendarRevision")
    exception_date = models.DateField()
    kind = models.CharField(max_length=10, choices=ExceptionKind.choices)
    shift = _fk("platform_core.CalendarShift", null=True)
    note = models.CharField(max_length=500, blank=True, db_default="")

    class Meta:
        db_table = "resource_calendar_exception"
        constraints = [
            UniqueConstraint(
                fields=["calendar_revision", "exception_date", "shift"],
                name="uq_resource_calendar_exception_day",
                nulls_distinct=False,
            ),
            status_check("resource_calendar_exception", "kind", ExceptionKind.values),
            # an extra working day names the shift that is worked
            CheckConstraint(
                condition=~Q(kind=ExceptionKind.EXTRA_DAY) | Q(shift__isnull=False),
                name="ck_resource_calendar_exception_extra_shift",
            ),
            _row_version("resource_calendar_exception"),
        ]
        indexes = [
            models.Index(fields=["shift"], name="ix_rcexc_shift"),
            *_audit_indexes("rcexc"),
        ]
