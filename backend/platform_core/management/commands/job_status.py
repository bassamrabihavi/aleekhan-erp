"""``manage.py job_status`` - read-only housekeeping job monitoring (PHASE_01 / 01.7).

See docs/ops/JOB_MONITORING.md.

Prints one line per housekeeping job type: newest run state, last success / failure, ``overdue`` (no success
within the TECHNICAL DEFAULT window, also when it never ran) and ``failing`` (newest finished run FAILED),
plus a verdict ``ok|warn``. 02.7: also the operator-run import applies of the applied sources (``imports``;
reason ``IMPORT_APPLY_FAILED`` when a batch's apply failed and it is still not APPLIED). 03.7: the DXF
extraction runner queue (``dxf_extraction``; reasons ``DXF_RUN_STALE`` / ``DXF_QUEUE_BACKLOG``). 04.7: the
legacy BOM dry-run reader (``bom_dry_run``; reasons ``BOM_DRY_RUN_STALE`` / ``BOM_DRY_RUN_RETRY_NEEDED``); the
Rahkaran item list import is one of the ``imports`` (``rahkaran_item_list_xlsx``). 05.6: the capacity
solver worker queue (``capacity_solve``; reasons ``CAPACITY_SOLVE_STALE`` / ``CAPACITY_SOLVE_BACKLOG``) and
the planning input consumer (``PLANNING_INPUT_LOST``; open repair needs are counted only). 06.7: the warehouse
input consumer and the Rahkaran stock import retries (``warehouse_inputs``; reasons ``WAREHOUSE_INPUT_LOST`` /
``WAREHOUSE_INPUT_BACKLOG`` / ``RAHKARAN_IMPORT_FAILED``; open input needs are counted only).
11.6: the console runners (``runners``; reasons ``RUNNER_NEVER_SEEN`` / ``RUNNER_SILENT`` / ``RUNNER_LOST`` /
``RUNNER_SLOW``), the queues of housekeeping, rule simulation and assistant (``queues``; reasons
``<QUEUE>_QUEUE_BACKLOG`` / ``_RUN_STALE`` / ``_RUN_SLOW``) and the assistant (``assistant``; reasons
``AI_GATEWAY_COST_STOP`` / ``AI_TEXTS_OVERDUE``).
``--json`` prints one JSON object; ``--fail-on warn`` exits 1 on ``warn`` (cron / systemd timer / monitoring
agent). Machine error codes only; no actor ids, hostnames or exception texts.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from platform_core.ops.assistant_health import assistant_health, assistant_line, assistant_verdict
from platform_core.ops.health import runner_status
from platform_core.ops.monitoring import (
    bom_dry_run_health,
    bom_dry_run_verdict,
    capacity_solve_health,
    capacity_solve_verdict,
    dxf_extraction_health,
    dxf_extraction_verdict,
    housekeeping_health,
    housekeeping_verdict,
    import_health,
    import_verdict,
    warehouse_inputs_health,
    warehouse_inputs_verdict,
)


class Command(BaseCommand):
    help = "Read-only housekeeping job monitoring (last run, overdue, failing, verdict)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--json", action="store_true", help="print one JSON object")
        parser.add_argument(
            "--fail-on", choices=["warn"], default=None, help="exit 1 when the verdict is warn"
        )
        parser.add_argument("--database", default="default")

    def handle(self, *args: Any, **options: Any) -> None:
        jobs = housekeeping_health(using=options["database"])
        verdict, reasons = housekeeping_verdict(jobs)
        imports = import_health(using=options["database"])  # 02.7: operator-run import applies are jobs too
        dxf = dxf_extraction_health(using=options["database"])  # 03.7: the DXF extraction runner
        bom_dry = bom_dry_run_health(using=options["database"])  # 04.7: the legacy BOM dry-run reader
        solve = capacity_solve_health(using=options["database"])  # 05.6: the capacity solver worker
        wh = warehouse_inputs_health(using=options["database"])  # 06.7: warehouse inputs + Rahkaran import
        runs, run_reasons = runner_status(using=options["database"])  # 11.6: runners and their queues
        assistant = assistant_health(using=options["database"])  # 11.6
        reasons = [
            *reasons,
            *import_verdict(imports),
            *dxf_extraction_verdict(dxf),
            *bom_dry_run_verdict(bom_dry),
            *capacity_solve_verdict(solve),
            *warehouse_inputs_verdict(wh),
            *run_reasons,
            *assistant_verdict(assistant),
        ]
        verdict = "warn" if reasons else verdict
        if options["json"]:
            body = {
                "verdict": verdict,
                "reasons": reasons,
                "jobs": [j.as_dict() for j in jobs],
                "imports": [i.as_dict() for i in imports],
                "dxf_extraction": dxf.as_dict(),
                "bom_dry_run": bom_dry.as_dict(),
                "capacity_solve": solve.as_dict(),
                "warehouse_inputs": wh.as_dict(),
                **runs,
                "assistant": assistant.as_dict(),
            }
            self.stdout.write(json.dumps(body, sort_keys=True))
        else:
            for j in jobs:
                d = j.as_dict()
                self.stdout.write(
                    f"{d['job_type']}: last_state={d['last_state']} "
                    f"last_succeeded_at={d['last_succeeded_at']} "
                    f"overdue={d['overdue']} failing={d['failing']}"
                    + (f" error_code={d['last_error_code']}" if d["last_error_code"] else "")
                )
            for i in imports:
                d = i.as_dict()
                self.stdout.write(
                    f"import {d['source_code']}: apply_failed={d['apply_failed']} "
                    f"awaiting_apply={d['awaiting_apply']} last_apply_failed_at={d['last_apply_failed_at']} "
                    f"last_applied_at={d['last_applied_at']}"
                )
            x = dxf.as_dict()
            self.stdout.write(
                f"dxf_extraction: queued={x['queued']} running={x['running']} "
                f"stale_running={x['stale_running']} "
                f"oldest_queued_age_seconds={x['oldest_queued_age_seconds']} "
                f"failed_24h={x['failed_24h']} awaiting_retry={x['awaiting_retry']}"
            )
            b = bom_dry.as_dict()
            self.stdout.write(
                f"bom_dry_run: staged={b['staged']} "
                f"oldest_staged_age_seconds={b['oldest_staged_age_seconds']} "
                f"running={b['running']} stale_running={b['stale_running']} retry_needed={b['retry_needed']} "
                f"failed_24h={sum(b['failed_24h'].values())} awaiting_decision={b['awaiting_decision']}"
            )
            c = solve.as_dict()
            self.stdout.write(
                f"capacity_solve: queued={c['queued']} running={c['running']} "
                f"stale_running={c['stale_running']} "
                f"oldest_queued_age_seconds={c['oldest_queued_age_seconds']} "
                f"failed_24h={sum(c['failed_24h'].values())} "
                f"planning_inputs_lost={c['planning_inputs_lost']} open_repair_needs={c['open_repair_needs']}"
            )
            h = wh.as_dict()
            self.stdout.write(
                f"warehouse_inputs: undelivered={h['undelivered']} retrying={h['retrying']} "
                f"max_attempts_retrying={h['max_attempts_retrying']} dead_letters={h['dead_letters']} "
                f"lost_inputs={h['lost_inputs']} "
                f"oldest_undelivered_age_seconds={h['oldest_undelivered_age_seconds']} "
                f"open_input_needs={h['open_input_needs']} "
                f"import_failures_since_success={h['import']['failures_since_success']} "
                f"import_failures_24h={sum(h['import']['failures_24h'].values())} "
                f"last_import_failed_attempts={h['import']['last_failed_attempts']}"
            )
            for key, r in runs["runners"].items():
                self.stdout.write(
                    f"runner {key}: state={r['state']} last_seen_at={r['last_seen_at']} "
                    f"reasons={','.join(r['reason_codes']) or '-'}"
                )
            for key, q in runs["queues"].items():
                self.stdout.write(
                    f"queue {key}: waiting={q['waiting']} running={q['running']} failed_24h={q['failed']} "
                    f"oldest_waiting_age_seconds={q['oldest_waiting_age_seconds']} "
                    f"reasons={','.join(q['reason_codes']) or '-'}"
                )
            self.stdout.write(assistant_line(assistant.as_dict()))
            self.stdout.write(f"verdict: {verdict} {' '.join(reasons)}".rstrip())
        if options["fail_on"] == "warn" and verdict == "warn":
            raise CommandError(f"housekeeping verdict {verdict} ({','.join(reasons)})", returncode=1)
