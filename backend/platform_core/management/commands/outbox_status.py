"""``manage.py outbox_status`` - read-only outbox/job monitoring snapshot (00.7, docs/ops/JOB_MONITORING.md).

Prints counts per delivery state, due backlog, oldest pending age, stale DISPATCHED (lease expired), dead
letters, last dispatch/ack and open integration conflicts, plus a verdict ``ok|warn|critical``; since 01.6
also delivery lag / stale flag, aggregates blocked by a dead letter, held events and open compensation
records; since 02.7 the import apply health of the applied sources (``imports``: failed / awaiting apply,
reason ``IMPORT_APPLY_FAILED``) and undelivered / dead-letter counts per event family (``event_families``:
``identity``, ``commercial``, ``platform.integration``, ...); since 03.7 the DXF extraction queue
(``dxf_extraction``: queued / running / stale RUNNING / oldest queued age / failures; reasons
``DXF_RUN_STALE``, ``DXF_QUEUE_BACKLOG``) and the PHASE_03 event families (``engineering``, ``toolroom``,
``supply``); since 11.6 the state of the assistant (``assistant``; reasons ``AI_GATEWAY_COST_STOP``: the
system stopped it after an impossible cost report, ``AI_TEXTS_OVERDUE``: a text is older than its period).

``--json`` prints one JSON object (for scrapers). ``--fail-on warn|critical`` makes the exit code 1 when the
verdict is at least that level (for cron / systemd timers / a monitoring agent). No payloads, error texts,
actor ids or hostnames are printed.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from platform_core.ops.assistant_health import assistant_line
from platform_core.ops.monitoring import VERDICTS, outbox_snapshot


class Command(BaseCommand):
    help = "Read-only outbox/job monitoring snapshot (counts, backlog age, dead letters, verdict)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--json", action="store_true", help="print one JSON object")
        parser.add_argument(
            "--fail-on",
            choices=["warn", "critical"],
            default=None,
            help="exit with code 1 when the verdict is at least this level",
        )
        parser.add_argument("--database", default="default")

    def handle(self, *args: Any, **options: Any) -> None:
        snap = outbox_snapshot(using=options["database"])
        if options["json"]:
            self.stdout.write(json.dumps(snap.as_dict(), sort_keys=True))
        else:
            d = snap.as_dict()
            self.stdout.write(f"checked_at: {d['checked_at']}")
            self.stdout.write("counts: " + ", ".join(f"{k}={v}" for k, v in sorted(d["counts"].items())))
            for key in (
                "due_now",
                "oldest_due_age_seconds",
                "oldest_pending_age_seconds",
                "stale_dispatched",
                "dead_letters",
                "oldest_dead_letter_at",
                "last_dispatched_at",
                "last_acked_at",
                "open_conflicts",
                "lease_seconds",
            ):
                self.stdout.write(f"{key}: {d[key]}")
            integ = d.get("integration") or {}
            for key in ("lag_seconds", "stale", "blocked_aggregates", "held_events", "compensation_open"):
                self.stdout.write(f"integration.{key}: {integ.get(key)}")
            for imp in d["imports"]:  # 02.7: apply failures of the applied sources (counts only)
                self.stdout.write(
                    f"imports.{imp['source_code']}: apply_failed={imp['apply_failed']} "
                    f"awaiting_apply={imp['awaiting_apply']} open_conflicts={imp['open_conflicts']} "
                    f"last_apply_failed_at={imp['last_apply_failed_at']} "
                    f"last_applied_at={imp['last_applied_at']}"
                )
            for fam, n in d["event_families"].items():  # 02.7: PHASE_02 events next to the others
                self.stdout.write(
                    f"events.{fam}: undelivered={n['undelivered']} dead_letter={n['dead_letter']}"
                )
            dxf = (
                d.get("dxf_extraction") or {}
            )  # 03.7: the DXF extraction runner queue (counts and ages only)
            self.stdout.write(
                "dxf_extraction: "
                + " ".join(
                    f"{k}={dxf.get(k)}"
                    for k in (
                        "queued",
                        "running",
                        "stale_running",
                        "oldest_queued_age_seconds",
                        "failed_24h",
                        "awaiting_retry",
                        "last_succeeded_at",
                    )
                )
            )
            bom_dry = d.get("bom_dry_run") or {}  # 04.7: the legacy BOM dry-run reader (counts and ages only)
            self.stdout.write(
                "bom_dry_run: "
                + " ".join(
                    f"{k}={bom_dry.get(k)}"
                    for k in (
                        "staged",
                        "oldest_staged_age_seconds",
                        "running",
                        "stale_running",
                        "retry_needed",
                        "awaiting_decision",
                        "last_succeeded_at",
                    )
                )
            )
            self.stdout.write(assistant_line(d["assistant"]))
            self.stdout.write(f"verdict: {d['verdict']} {' '.join(d['reasons'])}".rstrip())
        fail_on = options["fail_on"]
        if fail_on is not None and VERDICTS.index(snap.verdict) >= VERDICTS.index(fail_on):
            raise CommandError(f"outbox verdict {snap.verdict} ({','.join(snap.reasons)})", returncode=1)
