#!/usr/bin/env bash
# Capacity solver worker pass (PHASE_05 / 05.6; scheduling of `manage.py run_capacity_solves`, 05.4 review).
# See docs/ops/JOB_MONITORING.md "05.6 additions".
#
# `startScenarioRun` (HTTP 202) only queues a run and its job run (job type `capacity_solve`, page 36). Until the
# Celery worker of ADR-001 D4 is wired, this script is the worker entry point for the systemd timer
# ops/systemd/aleekhan-capacity-solves.timer (or cron every minute):
#   1. one pass at a time on this host (flock -n: an overlapping start exits 0 at once, the running pass goes on);
#   2. the pass fails RUNNING runs whose lease expired (RUN_STALE: crashed worker), then executes up to
#      WorkerPolicy.batch_size QUEUED runs, oldest first (the CP-SAT search runs outside any transaction; the result
#      is written in one short transaction; cancel is honoured; a time limit is never reported as OPTIMAL);
#   3. stdout = one JSON line of counts (no ids, no labels) for the journal; exit code 1 when a run of this pass
#      ended FAILED (the timer / monitoring agent alerts; the run and its job keep the machine error code).
# Monitoring: `manage.py job_status --json --fail-on warn` (block `capacity_solve`; reasons CAPACITY_SOLVE_STALE,
# CAPACITY_SOLVE_BACKLOG, PLANNING_INPUT_LOST).
#
# Runs as the runtime DB role (least privilege, docs/ops/DB_ROLES.md); the connection comes from the service
# environment (never an argument, never printed).
#
# Usage: ops/jobs/run_capacity_solves.sh [--status | --stale-only]
# Env:   ALEEKHAN_APP_DIR (default: the repository root of this script), PYTHON (default <app>/.venv/bin/python),
#        ALEEKHAN_LOCK_DIR (default /run/lock or /tmp)
set -euo pipefail

APP_DIR="${ALEEKHAN_APP_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
PYTHON="${PYTHON:-$APP_DIR/.venv/bin/python}"
LOCK_DIR="${ALEEKHAN_LOCK_DIR:-$( [ -w /run/lock ] && echo /run/lock || echo /tmp )}"
LOCK="$LOCK_DIR/aleekhan-capacity-solves.lock"

case "${1:-}" in
  "" | --status | --stale-only) ;;
  *) echo "usage: run_capacity_solves.sh [--status | --stale-only]" >&2; exit 2 ;;
esac

cd "$APP_DIR/backend"
exec 9>"$LOCK"
if ! flock -n 9; then
  echo '{"skipped": "PASS_ALREADY_RUNNING"}'
  exit 0
fi
"$PYTHON" manage.py run_capacity_solves ${1:+"$1"}
