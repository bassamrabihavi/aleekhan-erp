"""Monitoring tables (PHASE_11 / 11.2, page 36; D2, D5).

* ``HealthSample``     append-only state of one subsystem at one moment (contract ``HealthSample``): a state
  word and reason codes, never a percentage, host name, address or message text.
* ``RunnerHeartbeat``  one row per console runner process: which runner, since when, last sign of life. It is
  operational state, not evidence; the monitoring code decides from its age whether a runner is alive.

Queue counts, last success times and dead letters are read from the existing queues; they have no table here.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models import CheckConstraint, F, Q, UniqueConstraint
from django.db.models.functions import Now

from platform_core.engineering.models import _fk, _json_array, _row_version
from platform_core.planning.common import status_check
from platform_core.schema_common import SYSTEM_KEY_PATTERN


class SubsystemState(models.TextChoices):
    UP = "UP", "Up"
    DEGRADED = "DEGRADED", "Degraded"
    DOWN = "DOWN", "Down"
    UNKNOWN = "UNKNOWN", "Not measured"


class HealthSample(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    subsystem_key = models.CharField(max_length=64)
    state = models.CharField(max_length=8, choices=SubsystemState.choices)
    reason_codes = models.JSONField(default=list)
    sampled_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "platform_health_sample"
        constraints = [
            UniqueConstraint(fields=["subsystem_key", "sampled_at"], name="uq_health_sample_moment"),
            CheckConstraint(
                condition=Q(subsystem_key__regex=SYSTEM_KEY_PATTERN), name="ck_health_sample_key"
            ),
            status_check("health_sample", "state", SubsystemState.values),
            CheckConstraint(condition=_json_array("reason_codes"), name="ck_health_sample_codes_array"),
        ]
        indexes = [models.Index(fields=["sampled_at"], name="ix_hsamp_sampled_at")]

    def __str__(self) -> str:
        return f"{self.subsystem_key} {self.state} {self.sampled_at}"


class RunnerHeartbeat(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)  # random per process
    runner_key = models.CharField(max_length=64)
    started_at = models.DateTimeField(db_default=Now())
    last_seen_at = models.DateTimeField(db_default=Now())
    stopped_at = models.DateTimeField(null=True, blank=True)
    current_job_run = _fk("platform_core.JobRun", null=True)
    created_at = models.DateTimeField(db_default=Now())
    updated_at = models.DateTimeField(db_default=Now())
    row_version = models.BigIntegerField(db_default=1)

    class Meta:
        db_table = "platform_runner_heartbeat"
        constraints = [
            CheckConstraint(
                condition=Q(runner_key__regex=SYSTEM_KEY_PATTERN), name="ck_runner_heartbeat_key"
            ),
            CheckConstraint(
                condition=Q(last_seen_at__gte=F("started_at")), name="ck_runner_heartbeat_seen_after_start"
            ),
            CheckConstraint(
                condition=Q(stopped_at__isnull=True)
                | Q(stopped_at__gte=F("started_at"), current_job_run__isnull=True),
                name="ck_runner_heartbeat_stopped",
            ),
            _row_version("runner_heartbeat"),
        ]
        indexes = [
            models.Index(fields=["runner_key", "last_seen_at"], name="ix_rhb_runner"),
            models.Index(fields=["current_job_run"], name="ix_rhb_job_run"),
        ]

    def __str__(self) -> str:
        return f"{self.runner_key} {self.id}"
